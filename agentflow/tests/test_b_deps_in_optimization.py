# -*- coding: utf-8 -*-
"""判据：B 在优化时会有意识地补/核对依赖面，但不强求依赖面非空（业主 2026-11-30）。

## 业主那句（逐字）

> 「请确认 B 会有意识地在优化时补充依赖面，但不强求依赖面非空」

## 这一份钉什么（六条，含反真空；读数在 `temp/rehearse-deps/REPORT.md`）

| # | 判据 | 反真空 |
|---|---|---|
| a | B 的渲染面（`AP.system_prompt("B")`）逐字读得到「优化时核对/补依赖面」那一句 | 从渲染文本里删掉那句 ⇒ 同一个读法必须红 |
| b | 同一份渲染面逐字读得到「形式要有、可为空」 | 删掉它 ⇒ 红 |
| c | `optimize_prompts` 三档（theorem / exhaustive / well_defined）都带「依赖面」这一项，且都写着「不强求非空」 | 从任一档摘掉这一项 ⇒ 红 |
| d | 正控：优化稿的 `## 依赖` 保持空表 ⇒ 收录成功、依赖行 0、不静默补 | —— |
| e | 负控：把 `## 依赖` 整节删掉（正文引了在册命题）⇒ 两端受控拒（收录 `dependency_section_missing`；V 的送审读稿闸同一个码），依赖行 0 | —— |
| f | 补了依赖之后 `dependencies` 表真有那一行，且与稿里 `## 依赖` 那一节逐条对得上（号 / 引用 / 路径组） | —— |

## 口径

- 零模型调用：形态闸用 `conftest.b_form_gate_ok`（与既有 B 测试同一取舍）；V 那一端只调它
  读稿的那一格（`_registered_manuscript_body`），不签、不判。
- 工作区全在 `tmp_path`；不读写 `projects/`。
- R9：渲染面那一组显式把 Lean 档钉成「关」，进 / 断 / 出（退出还原成进入时那一档）。
"""
from __future__ import annotations

import os
import pathlib

import pytest
from conftest import restore_lean_baseline


from agentflow import agent_prompts as AP
from agentflow import depsection as DS
from agentflow import manuscriptids as MID
from agentflow import proofregistry as PR
from agentflow import schema as S
from agentflow import settings as SET
from agentflow.agent_b import AgentB
from agentflow.agent_b import optimize_prompts as OP
from agentflow.agent_v.core import AgentV
from agentflow.store import Store
from agentflow.tools import build_registry

import _credential_fixture as CF
import conftest

#: a 的逐字锚点（渲染面那一句，见 `specs/b_ingest_policy.STAGE_TWO_AUTHORITY`）。
TEACH_ANCHOR = "洗的时候顺手核一遍 `## 依赖`"
#: b 的逐字锚点（`specs/b.py` 的证伪论证稿那一句，既有口径）。
EMPTY_ANCHOR = "可为空"
#: c 的逐字锚点（`optimize_prompts._DEPS_COMMON`）。
OPT_ANCHOR = "依赖面要尽力补"

PROP = "设 f 在 [0,1] 上连续；则 f 在该区间上一致连续。"
BODY1 = "由定义：任取 x,y ∈ [0,1]，按连续性展开即得。"
BODY2 = ("任取 ε>0，由连续性取 δ>0，使 |x-y|<δ 时 |f(x)-f(y)|<ε/2；"
         "于是对任意 x,y 有 |f(x)-f(y)|<ε，故 f 在 [0,1] 上一致连续。")
DEF_TERM = "一致可积"
DEF_TEXT = "定义：一族随机变量一致可积，当且仅当……（夹具定义正文）"
EMPTY_TABLE = ("## 依赖\n\n"
               "| 引用（F 的原话） | 命题号（stmt:NNNNNN） | 用在哪一步 |\n"
               "|---|---|---|\n"
               "（这一份证明没有引用任何在册命题 —— 空表就是声明。）\n")


# ---------------------------------------------------------------- 渲染面那三格

def _supplement_teach_problems(text: str) -> list[str]:
    """a 的读法：渲染面里能不能读到「优化时核对/补依赖面」。空列表 = 读得到。"""
    out: list[str] = []
    if TEACH_ANCHOR not in text:
        out.append("渲染面里没有「洗的时候顺手核一遍 `## 依赖`」这一句")
    for word in ("在册就补进那一节", "查这一步是你的义务"):
        if word not in text:
            out.append(f"渲染面里没有「{word}」")
    return out


def _empty_ok_problems(text: str) -> list[str]:
    """b 的读法：「可以为空 / 不强求非空」在不在。空列表 = 在。"""
    out: list[str] = []
    if EMPTY_ANCHOR not in text:
        out.append("渲染面里没有「形式要有、可为空」")
    if "尽力补是义务" not in text or "空是尽力之后的妥协" not in text:
        out.append("渲染面里没有「尽力补是义务 / 空是妥协」这两句")
    return out


def _tier_deps_problems(tiers: dict) -> list[str]:
    """c 的读法：三档都要有「依赖面」这一项、都要写着「不强求非空」。"""
    out: list[str] = []
    for cls in OP.PROMPT_CLASSES:
        one = dict(tiers.get(cls) or {})
        blob = "\n".join(str(one.get(k) or "")
                         for k in ("goal", "inputs", "prompt", "done_when", "deps"))
        if "依赖面" not in blob:
            out.append(f"{cls} 档没有「依赖面」这一项")
        if "尽力补是义务" not in blob:
            out.append(f"{cls} 档没有写「尽力补是义务」")
    return out


@pytest.fixture()
def b_face(tmp_path, monkeypatch):
    """B 的渲染面（生产同一条路：`AP.system_prompt`；Lean 钉关，退出还原）。"""
    entered = os.environ.get(SET.ENV_LEAN_ENABLED, "1")
    monkeypatch.setenv(SET.ENV_LEAN_ENABLED, "0")
    AP.reset_toolchain_readings()
    assert AP._lean_switch()[0] is False, "R9：Lean 档没钉住"
    ws = tmp_path / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    st = Store(ws)
    st.init()
    reg = build_registry(
        store=st, workspace_root=ws,
        roles=("A", "B", "C", "D", "E", "F", "G", "H", "L", "M", "V"),
        strict=True).registry
    try:
        yield AP.system_prompt("B", registry=reg, workspace_root=str(ws))
    finally:
        # 出（R9）：必须在 monkeypatch 撤销之前把读数收回套件基线 ——
        # 只 reset 不够（那一刻环境变量还是关档，清完缓存下一次渲染会把关档又算一遍）。
        restore_lean_baseline(monkeypatch)


def test_a_the_b_face_teaches_to_check_dependencies_while_optimizing(b_face) -> None:
    """a：渲染面读得到「优化时核对/补依赖面」；删掉 ⇒ 红。"""
    assert b_face, "B 的渲染面是空的 ⇒ 这一条没有落脚点"
    assert _supplement_teach_problems(b_face) == [], _supplement_teach_problems(b_face)

    broken = b_face.replace(TEACH_ANCHOR, "")
    assert broken != b_face, "反真空没摘到那一句"
    assert _supplement_teach_problems(broken), "删掉那句竟然还绿 ⇒ a 没在量它"


def test_b_the_b_face_still_allows_an_empty_dependency_table(b_face) -> None:
    """b：渲染面读得到「形式要有、可为空」；删掉 ⇒ 红。"""
    assert _empty_ok_problems(b_face) == [], _empty_ok_problems(b_face)

    broken = b_face.replace(EMPTY_ANCHOR, "")
    assert broken != b_face, "反真空没摘到「形式要有、可为空」"
    assert _empty_ok_problems(broken), "删掉它竟然还绿 ⇒ b 没在量它"


def test_c_all_three_optimization_tiers_carry_the_dependency_item() -> None:
    """c：三档都有「依赖面」这一项（含良定义档）；摘掉任一档 ⇒ 红。"""
    assert _tier_deps_problems(OP.PROMPTS) == [], _tier_deps_problems(OP.PROMPTS)
    # 三档都要真的把那条口径发出去（不是只放在注册表的旁枝里）
    for cls in OP.PROMPT_CLASSES:
        got = OP.optimization_prompt(cls)
        assert OPT_ANCHOR in str(got.get("prompt") or ""), f"{cls} 档的 prompt 里没有依赖面"
        assert OPT_ANCHOR in str(got.get("deps") or ""), f"{cls} 档没有 deps 项"

    stub = {k: dict(v) for k, v in OP.PROMPTS.items()}
    one = stub["exhaustive"]
    one["prompt"] = str(one.get("prompt") or "").replace(OP._DEPS_COMMON, "")
    one.pop("deps", None)
    problems = _tier_deps_problems(stub)
    assert any(p.startswith("exhaustive") for p in problems), problems


# ---------------------------------------------------------------- 真跑三格

def _manuscript(mid: str, body: str) -> str:
    sign = ("- V 签：已签=true；判词=成立；连续=3/3；"
            f"正文sha={PR.proof_sha(body)}；时间=2026-11-02T10:00:00+08:00；"
            "签名者=V；台账=verifications/000000.jsonl#v-000003；"
            f"命题号=stmt:；手稿号={mid}")
    return "\n".join([
        "# F 的证明手稿：夹具命题", "", sign,
        "- 依赖面洗稿：已洗=true；洗的人=secretary:F；补写=无", "",
        "## 命题", "", PROP, "", "## 证明", "", body, "",
        "## 依赖", "",
        "| 引用（F 的原话） | 命题号（stmt:NNNNNN） | 用在哪一步 |",
        "|---|---|---|",
        "（这一份证明没有引用任何在册命题 —— 空表就是声明。）", "",
    ])


def _b(st: Store) -> AgentB:
    return conftest.b_form_gate_ok(AgentB(st, extractor=None, extract_text=None,
                                          config={}, actor="agent-B"))


def _seed_task(st: Store, task_id: str = "t-000001") -> None:
    with st.tx("tasks", actor="fixture") as tx:
        tx.upsert("tasks", S.Task(
            task_id=task_id, role="B", action="run", called_by="M",
            status="running", input_key="B.run", started_at=S.now_iso()).to_dict())


def _setup(ws: pathlib.Path):
    """在册一条定义（定义类条目，可进依赖面）+ 登记一条待优化命题。

    次序：先登记待优化命题、后铺定义行。这样 B 号从 000000 起正好等于待优化命题
    行上的 `manuscript_id`（F 那族的 000000）；否则 2026-11-30 的空白稿窄门会先给
    定义类开走 B-000000，待优化的副本变成 B-000001，而 V 的在册身份闸只认"稿号 ==
    行上稿号"这一条（`agent_v/core.py::_decide_registered_manuscript_identity`）——
    本文件量的是依赖面，不该被那个与题无关的号序差打红。
    """
    st = Store(ws)
    st.init()
    (ws / "manuscripts" / "F").mkdir(parents=True, exist_ok=True)
    mid = MID.next_manuscript_id(st.root)
    rel = MID.canonical_rel(mid)
    (ws / rel).write_text(_manuscript(mid, BODY1), encoding="utf-8")
    CF.issue_credential(st.root, proof_text=BODY1, statement_id="",
                        manuscript=rel, artifact_path=rel)
    conftest.sign_before_registration(st.root, proof_text=BODY1)
    got = _b(st).ingest_manuscript(
        manuscript=rel, mode="register",
        cells=("statement_full", "proof_text", "dependencies"))
    assert got.get("ok") is True, got
    sid = str((got.get("register") or {}).get("stmt_id") or "")
    assert sid, got
    definition = conftest.seed_statement_row(
        st, kind="definition", statement_full=DEF_TEXT, label=DEF_TERM,
        origin="own_result")
    _seed_task(st)
    return st, sid, str(definition["stmt_id"])


def _drafts(st: Store, sid: str) -> dict:
    """开这一轮，取回「待优化那条命题」的那一份回执。

    夹具里还有一条定义类条目（`_setup` 的在册定义）没有源稿：2026-11-30 的窄门会
    同时给它开一份空白 b 稿（`kind=definition` ⇒ `well_defined`），所以这一轮是 2 份。
    这里按命题号取回待优化的那一份，不拿"第一份"当它（顺序不是这条判据的对象）。
    """
    got = _b(st).open_optimization_drafts(limit=0)
    assert got.get("count") == 2, got
    opened = {str(r.get("stmt_id")): dict(r) for r in (got.get("opened") or [])}
    assert sid in opened, opened
    return opened[sid]


def _rewrite(st: Store, rel: str, *, body: str, deps_block: str) -> None:
    p = pathlib.Path(st.root) / rel
    text = p.read_text(encoding="utf-8")
    assert "## 依赖" in text, "夹具：稿里没有 `## 依赖`"
    head, _sep, _tail = text.partition("## 依赖")
    p.write_text(head.replace(BODY1, body) + deps_block, encoding="utf-8", newline="\n")


def _ingest(st: Store, rel: str, sid: str) -> dict:
    return _b(st).ingest_manuscript(
        manuscript=rel, target_stmt_id=sid, mode="apply",
        cells=["proof_text", "dependencies"], path_group=1)


def _dep_rows(st: Store, sid: str) -> list[dict]:
    return [dict(r) for r in st.rows("dependencies")
            if str(r.get("used_by") or "").startswith(f"stmt:{sid}")]


def test_d_an_empty_dependency_table_still_ingests(tmp_path) -> None:
    """d 正控：空表是合法声明 —— 收录成功、0 行、不静默补。"""
    st, sid, _def_id = _setup(tmp_path / "ws")
    rec = _drafts(st, sid)
    rel = str(rec.get("path") or "")
    # 开稿时发出去的那条提示词，三档共用的依赖面项也在里面（与 c 的注册表读数闭环）
    assert OPT_ANCHOR in str((rec.get("prompt") or {}).get("deps") or ""), rec.get("prompt")

    _rewrite(st, rel, body=BODY2, deps_block=EMPTY_TABLE)
    conftest.sign_for_the_gate(st.root, statement_id=sid, proof_text=BODY2,
                               store=st, manuscript=rel)
    ing = _ingest(st, rel, sid)

    assert ing.get("ok") is True, ing
    cell = dict((ing.get("cells") or {}).get("dependencies") or {})
    assert cell.get("outcome") == "unchanged", cell
    assert int(cell.get("rows_written") or 0) == 0, cell
    assert "空表" in str(cell.get("reason") or ""), cell
    # 不静默补：扫了、确实没有可补的，一个字节都没写
    supp = dict(cell.get("definition_supplement") or {})
    assert supp.get("outcome") != "supplemented", supp
    assert _dep_rows(st, sid) == [], _dep_rows(st, sid)


def test_e_a_missing_dependency_section_is_refused_at_both_ends(tmp_path) -> None:
    """e 负控：整节删掉（正文引了在册命题）⇒ 收录拒 + V 送审拒，两端同一个码。"""
    st, sid, def_id = _setup(tmp_path / "ws")
    rel = str(_drafts(st, sid).get("path") or "")
    body = BODY2 + f"（依据：stmt:{def_id}）"
    _rewrite(st, rel, body=body, deps_block="")
    assert "## 依赖" not in (pathlib.Path(st.root) / rel).read_text(encoding="utf-8")
    conftest.sign_for_the_gate(st.root, statement_id=sid, proof_text=body,
                               store=st, manuscript=rel)

    # 端一：B 的收录
    ing = _ingest(st, rel, sid)
    assert ing.get("ok") is False, ing
    assert ing.get("refused") == "dependency_section_missing", ing
    assert "`## 依赖`" in str(ing.get("reason") or ""), ing
    cell = dict((ing.get("cells") or {}).get("dependencies") or {})
    assert cell.get("outcome") == "refused", cell
    assert cell.get("code") == "dependency_section_missing", cell
    assert _dep_rows(st, sid) == [], _dep_rows(st, sid)

    # 端二：V 送审时的读稿闸（同一个码；不签、不判）
    v = AgentV(st)._registered_manuscript_body(
        text=(pathlib.Path(st.root) / rel).read_text(encoding="utf-8"),
        manuscript=rel, statement_id=sid)
    assert v.get("failed") is True, v
    assert v.get("reason") == "dependency_section_missing", v
    assert "空表是声明，缺节不是" in str(v.get("detail") or ""), v


def test_f_the_supplemented_dependency_lands_in_the_ledger_and_matches_the_section(
        tmp_path) -> None:
    """f：补一条真实依赖 ⇒ `dependencies` 真有那一行，且与稿里那一节逐条对得上。"""
    st, sid, def_id = _setup(tmp_path / "ws")
    rel = str(_drafts(st, sid).get("path") or "")
    quote = f"由{DEF_TERM}的定义，族中的量都受同一 ε 控制"
    table = ("## 依赖\n\n"
             "| 引用（F 的原话） | 命题号（stmt:NNNNNN） | 用在哪一步 |\n"
             "|---|---|---|\n"
             f"| {quote} | stmt:{def_id} | 第 1 步 |\n")
    _rewrite(st, rel, body=BODY2, deps_block=table)
    conftest.sign_for_the_gate(st.root, statement_id=sid, proof_text=BODY2,
                               store=st, manuscript=rel)
    ing = _ingest(st, rel, sid)

    assert ing.get("ok") is True, ing
    cell = dict((ing.get("cells") or {}).get("dependencies") or {})
    assert cell.get("outcome") == "filled", cell
    assert int(cell.get("rows_written") or 0) == 1, cell

    rows = _dep_rows(st, sid)
    assert len(rows) == 1, rows
    row = rows[0]
    assert row.get("used_by") == f"stmt:{sid}", row
    assert row.get("source_stmt_id") == def_id, row
    assert row.get("kind") == "definition", row
    assert row.get("path_group") == 1, row
    assert row.get("quote") == quote, row

    # 与稿里那一节逐条对得上（解析回来的那一行是同一件事）
    text = (pathlib.Path(st.root) / rel).read_text(encoding="utf-8")
    section = DS.parse_dependency_section(text)
    assert section.get("present") is True and not section.get("problems"), section
    got_rows = [dict(x) for x in (section.get("rows") or [])]
    assert len(got_rows) == 1, got_rows
    assert got_rows[0].get("stmt_id") == row.get("source_stmt_id"), got_rows
    assert got_rows[0].get("quote") == row.get("quote"), got_rows

@pytest.fixture(autouse=True)
def _auto_obligation_fixture_has_no_real_v_sign(monkeypatch):
    """2026-12-22 新口径：自动二阶段只保留给「无真 V 签」的稿（占位签/未签/概念）；
    本文件原有自动路径判据的夹具都按无真签读，真 V 签自产稿的免自动判据见
    tests/test_optimization_targeted_policy.py。"""
    import agentflow.closing as _CL
    monkeypatch.setattr(_CL, "_optimization_auto_required", lambda *a, **k: True)
