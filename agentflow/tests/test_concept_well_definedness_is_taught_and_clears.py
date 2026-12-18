# -*- coding: utf-8 -*-
"""B 侧概念/定义的良定义证明：教法 + 空白稿 + 四件 + 拿签收录 + 收口清账。

## 现场（2026-12-18，对照 demo/my-research-6 历史数据）

- 概念行 376 条；`manuscripts/B` 里概念稿 79 份，其中 78 份 `## 证明` 只有占位
  「待写：良定性证明（存在 / 与选择无关 / 范围与类型 / 无循环）」，1 份写了正文
  （H-tiling）但 0 份有 V 签、0 份被收录；全仓 B 的 `own.land_manuscript` 调用
  686 次里 0 次落在 concept/definition 上；B 的主题提示词只 2 次出现「良定义」，
  四件只在 `stage_two.opened[].prompt` 里；`open_optimization_drafts` 的 opened
  记录缺 `path_group`。
- 更硬的一处：概念没有"先有一份旧证明再洗"的前史，第一份已签良定义证明收录后
  `_concept_evidence_replay` 用 `concept_bits` 重算 bits，把 `optimized_by_proof`
  冲掉 / 从不写 ⇒ `optimized_state=not_recorded`、候选面永远留着这一条；自己
  登记的自产概念（`created_by` 是 B 的实例码）收工门 `b_optimization_pending`
  永远清不掉。

## 这一份钉什么

| # | 判据 | 反真空 |
|---|---|---|
| a | B 的渲染提示词含新手册标题与四件 / 占位句 / 工具名；四个 B 动作行都挂这本手册的指针；`validate()` 干净 | 把手册或指针删掉 ⇒ 断言红 |
| b | `optimize_prompts` 的 `well_defined` 档写明四件 + 占位句 + 实际落笔工具 + `path_group`（不是只写"改完送 V"） | 删掉工具名/占位句 ⇒ 断言红 |
| c | `open_optimization_drafts` / `open_polish_copy` 对 concept 开空白 b 稿：`prompt_class=well_defined`、`path_group` 在 opened 记录里、占位句在稿里 | 摘掉 `path_group` 字段 ⇒ 红 |
| d | 优化线全链：自产概念登记 → 开空白稿 → 按四件替换占位 → V 签 → 带 `path_group` 收录 ⇒ `well_definedness=signed`、`optimized_state=true`、候选面 0 条 | 不写证明 / 不签就收录 ⇒ 受控拒、候选仍 ≥1 |
| e | 直接线：登记 → `land_manuscript(proof_text=四件)` → V 签 → 收录 ⇒ 同样 `optimized_state=true`、候选 0 条（概念第一份已签良定义证明就是完成态） | 把 `_concept_evidence_replay` 的 optimized 记账摘掉 ⇒ 候选仍 1（旧行为） |

零真实模型调用；工作区全在 tmp_path；签由 `_credential_fixture.issue_credential` 真写口造。
"""
from __future__ import annotations

import pathlib
import sys

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))
_TESTS = pathlib.Path(__file__).resolve().parent
if str(_TESTS) not in sys.path:
    sys.path.insert(0, str(_TESTS))

import conftest  # noqa: E402
from _credential_fixture import issue_credential  # noqa: E402
from agentflow import agent_loop as AL  # noqa: E402
from agentflow import agent_prompts as AP  # noqa: E402
from agentflow import agent_skills as AS  # noqa: E402
from agentflow import closing as CL  # noqa: E402
from agentflow import conductor as CND  # noqa: E402
from agentflow import evidencebits as EB  # noqa: E402
from agentflow import schema as S  # noqa: E402
from agentflow.agent_b import AgentB  # noqa: E402
from agentflow.agent_b import optimize_prompts as OP  # noqa: E402
from agentflow.agent_b import open_polish_copy as OPC  # noqa: E402
from agentflow.extract import extract_text  # noqa: E402
from agentflow.secretary import Secretary  # noqa: E402
from agentflow.store import Store  # noqa: E402
from agentflow.tools import build_registry  # noqa: E402

TITLE = "概念/定义：先写完整定义，再交良定义证明"
SLUG = "定义-良定义证明四件"
FOUR = ("存在", "与选择无关", "范围与类型", "无循环")
PLACEHOLDER = "待写：良定性证明（存在 / 与选择无关 / 范围与类型 / 无循环）"
TOOLS = ("own.land_manuscript", "own.open_polish_copy", "V.verify_proof",
         "own.ingest_manuscript", "path_group", "fs.edit")

DEF = ("定义（全局三角定向，夹具）。给定有限简单图 G：若 G 的每条边都恰指定一个方向、"
       "且每个顶点都落在某个有向 3-圈里，则称这个定向为 G 的一个全局三角定向。")
WELLDEF = ("良定义性证明：\n"
           "1. 存在：有限简单图的每条边恰有两个方向可选，有限次选择给出定向；每个顶点的"
           "有向 3-圈按定义存在。\n"
           "2. 与选择无关：判定只依赖定向后的边方向与顶点所在的有向 3-圈，与枚举顺序无关。\n"
           "3. 范围与类型：G 取有限简单图（顶点集有限、无自环无重边），有向 3-圈取长度 3 的"
           "有向圈，量词遍历全部顶点。\n"
           "4. 无循环：只用到简单图、边方向、有向圈三个已给概念，不引用被定义项自身。")


def _ws(tmp_path: pathlib.Path) -> tuple[Store, AgentB]:
    st = Store(tmp_path / "ws")
    st.init()
    return st, AgentB(st, extractor=None, extract_text=extract_text, config={})


def _register(b: AgentB) -> str:
    got = dict(b.register_statement(
        kind="concept", label="全局三角定向", origin="own_result",
        statement_full=DEF, self_authored=True,
        line_range={"label": "self-defined: 从零定义的新概念"},
        quote_reason="自产概念：定义正文在本工作区从零写，没有外部引文面"))
    assert got.get("ok") is True, got
    sid = str(got.get("stmt_id") or "")
    assert sid
    return sid


def _row(st: Store, sid: str) -> dict:
    return next(dict(r) for r in st.rows("statements")
                if str(r.get("stmt_id") or "") == sid)


def _candidates(st: Store) -> dict:
    return CL.statements_optimization_candidates(st)


def _sign(st: Store, *, sid: str, rel: str, text: str) -> None:
    issue_credential(st.root, proof_text=text, statement_id=sid,
                     manuscript=rel, proof_no=1)


# ================================================================ a 教法面
def test_a_the_skill_and_action_pointers_are_in_the_rendered_b_prompt() -> None:
    reg = build_registry().registry
    prompt = AP.system_prompt("B", registry=reg)
    for needle in (TITLE, PLACEHOLDER, *FOUR, *TOOLS):
        assert needle in prompt, needle
    # 四个动作行上都要有这本手册的指针（不是只在 SKILLS_INDEX 里躺着）
    lines = AP.actions_lines("B", reg)
    for action in ("register_statement", "land_manuscript", "open_polish_copy",
                   "ingest_manuscript"):
        line = next((one for one in lines if one.startswith(f"- {action}：")), "")
        assert f"《{TITLE}》" in line, (action, line[-160:])
        assert f"《{SLUG}》" not in line, "指针只写 title，不写 slug"
    # 指针表可校验：假绑定 / 不存在 slug 由 validate() 报；当前表必须干净
    assert AS.validate() == []
    assert AS.ACTION_SKILL_POINTERS.get("B.register_statement")
    assert SLUG in AS.ACTION_SKILL_POINTERS["B.register_statement"]


# ================================================================ b 提示词
def test_b_the_well_defined_prompt_names_the_actual_write_and_sign_steps() -> None:
    got = OP.optimization_prompt("well_defined")
    assert got.get("status") == "ready"
    text = str(got.get("prompt") or "")
    for needle in ("存在", "与选择无关", "范围与类型", "无循环", PLACEHOLDER,
                   "fs.read", "fs.edit", "own.land_manuscript", "V.verify_proof",
                   "own.ingest_manuscript", "path_group", "没有 V 签"):
        assert needle in text, needle
    # 反真空：把占位句说明摘掉，这里必须能看见（证明这些锚点是这一档的关键内容）
    assert "空白稿" in text and "占位" in text


# ================================================================ c 开稿形状
def test_c_blank_concept_draft_carries_well_defined_prompt_and_path_group(
        tmp_path: pathlib.Path) -> None:
    st, b = _ws(tmp_path)
    sid = _register(b)
    got = dict(b.open_polish_copy(statement_id=sid))
    assert got.get("ok") is True, got
    rel = str(got.get("path") or "")
    assert rel.startswith("manuscripts/B/b-proof-"), rel
    assert got.get("source_kind") == "blank", got
    assert int(got.get("path_group") or 0) >= 1, got
    assert got.get("prompt_class") == "well_defined", got
    text = (pathlib.Path(st.root) / rel).read_text(encoding="utf-8")
    assert PLACEHOLDER in text, text
    assert "## 命题" in text and "## 证明" in text

    # 批量口 opened 记录必须把 path_group 一并交给 B（否则 closing 拒信说的
    # `path_group=<这条路径的号>` 在回执里查不到）
    st2, b2 = _ws(tmp_path / "bulk")
    sid2 = _register(b2)
    bulk = dict(b2.open_optimization_drafts(limit=0))
    hits = [dict(one) for one in bulk.get("opened") or []
            if str(one.get("stmt_id") or "") == sid2]
    assert len(hits) == 1, bulk
    rec = hits[0]
    assert rec.get("prompt_class") == "well_defined", rec
    assert int(rec.get("path_group") or 0) >= 1, rec
    assert "fs.edit" in str((rec.get("prompt") or {}).get("prompt") or "")


# ================================================================ d 优化线全链
def test_d_the_optimization_line_turns_a_signed_concept_proof_into_done(
        tmp_path: pathlib.Path) -> None:
    st, b = _ws(tmp_path)
    sid = _register(b)
    assert _candidates(st).get("count") == 1, "夹具前提：刚登记的概念欠着良定义证明"
    got = dict(b.open_polish_copy(statement_id=sid))
    assert got.get("ok") is True, got
    rel = str(got.get("path") or "")
    pg = int(got.get("path_group") or 0)
    p = pathlib.Path(st.root) / rel
    text = p.read_text(encoding="utf-8")
    assert PLACEHOLDER in text
    p.write_text(text.replace(PLACEHOLDER, WELLDEF), encoding="utf-8")
    _sign(st, sid=sid, rel=rel, text=WELLDEF)
    ing = dict(b.ingest_manuscript(manuscript=rel, target_stmt_id=sid,
                                   cells=["proof_text"], mode="apply",
                                   path_group=pg))
    assert ing.get("ok") is True, ing
    assert (ing.get("well_definedness") or {}).get("state") == "signed", ing
    row = _row(st, sid)
    assert str(row.get("proof_text") or "").strip() == WELLDEF.strip()
    assert EB.optimized_state(row, 1) == "true", row.get("bits", {}).get("evidence", {}).get("optimized_by_proof")
    assert _candidates(st).get("count") == 0, _candidates(st).get("rows")


# ================================================================ e 直接线
def test_e_a_signed_well_defined_proof_landed_directly_also_clears_the_debt(
        tmp_path: pathlib.Path) -> None:
    st, b = _ws(tmp_path)
    sid = _register(b)
    landed = dict(b.land_manuscript(statement_id=sid, proof_text=WELLDEF))
    assert landed.get("ok") is True, landed
    rel = str(landed.get("path") or "")
    _sign(st, sid=sid, rel=rel, text=WELLDEF)
    ing = dict(b.ingest_manuscript(manuscript=rel, target_stmt_id=sid,
                                   cells=["proof_text"], mode="apply"))
    assert ing.get("ok") is True, ing
    assert (ing.get("well_definedness") or {}).get("state") == "signed", ing
    row = _row(st, sid)
    assert EB.optimized_state(row, 1) == "true", row.get("bits")
    assert _candidates(st).get("count") == 0


# ================================================================ f 反真空
def test_f_without_a_signed_proof_the_debt_stays(tmp_path: pathlib.Path) -> None:
    st, b = _ws(tmp_path)
    sid = _register(b)
    assert _candidates(st).get("count") == 1
    # 只开稿、不写证明也不签：候选仍在地，不能因为"系统开了空白稿"就算做完
    got = dict(b.open_polish_copy(statement_id=sid))
    assert got.get("ok") is True
    assert _candidates(st).get("count") == 1
    # 未签的正文想直接收录：受控拒，候选不变
    rel = str(got.get("path") or "")
    p = pathlib.Path(st.root) / rel
    p.write_text(p.read_text(encoding="utf-8").replace(PLACEHOLDER, WELLDEF), encoding="utf-8")
    bad = dict(b.ingest_manuscript(manuscript=rel, target_stmt_id=sid,
                                   cells=["proof_text"], mode="apply",
                                   path_group=int(got.get("path_group") or 0)))
    assert bad.get("ok") is False, bad
    assert _candidates(st).get("count") == 1


# ================================================================ g 义务在 B
def test_g_the_concept_debt_is_the_b_instances_own_and_blocks_its_closing(
        tmp_path: pathlib.Path) -> None:
    """生产形态（子 B1 经 D 派、名册有出生号、`LocalBackend` 挂 ContextVar）：
    `own.register_statement` 的 `created_by` 必须是实例级出生号（不是 `secretary-B` /
    `agent-B-B1`）；B1 自产概念未写良定义证明 ⇒ 真 AgentLoop 收工读数被
    `b_optimization_pending` 拦；写完四件 + V 签 + 收录 ⇒ 同一道门放行。"""
    root = tmp_path / "ws"
    st = Store(root)
    st.init()
    with st.tx("tasks", actor="fixture") as tx:
        tx.upsert("tasks", S.Task(
            task_id="t-000002", role="D", action="run", called_by="M",
            status="running", input_key="B.run", started_at=S.now_iso(),
            instance="D1").to_dict())
        tx.upsert("tasks", S.Task(
            task_id="t-000003", role="B", action="run", called_by="D",
            parent_task_id="t-000002", status="running", input_key="B.run",
            started_at=S.now_iso(), instance="B1").to_dict())
    roster = Secretary("M", root=st.root, store=st).roster_add(
        owner="t-000002", role="B", task_id="t-000003",
        brief="从零定义一个概念并写良定义证明", want_name="B1")
    assert not roster.get("problem"), roster
    b = conftest.b_form_gate_ok(AgentB(
        st, extractor=None, extract_text=extract_text, config={},
        actor="agent-B-B1"))
    with CND.calling_as("t-000003", "B", instance="B1"):
        got = dict(b.register_statement(
            kind="concept", label="全局三角定向", origin="own_result",
            statement_full=DEF, self_authored=True,
            line_range={"label": "self-defined: 从零定义的新概念"},
            quote_reason="自产概念：定义正文在本工作区从零写，没有外部引文面"))
    assert got.get("ok") is True, got
    sid = str(got.get("stmt_id") or "")
    row = _row(st, sid)
    assert row.get("created_by") == "t-000003", row.get("created_by")

    def reading() -> dict:
        run = type("Run", (), {"notes": []})()
        loop = AL.AgentLoop(
            role="B", session_root=pathlib.Path(st.root), registry=None, seam=None,
            store=st, workspace_root=str(st.root), my_task_id="t-000003",
            instance="B1", auto_secretary=False)
        final = loop._final_gate_reading(run)
        return {"final": final, "optimization": dict(final.get("optimization") or {})}

    before = reading()
    assert before["final"].get("code") == AL.B_OPTIMIZATION_PENDING_CODE, before["final"]
    assert before["final"].get("complete") is False, before["final"]
    opt = before["optimization"]
    assert opt.get("pending_count") == 1, opt
    assert opt["pending"][0]["stmt_id"] == sid, opt
    assert opt["pending"][0]["kind"] == "concept", opt

    with CND.calling_as("t-000003", "B", instance="B1"):
        landed = dict(b.land_manuscript(statement_id=sid, proof_text=WELLDEF))
        assert landed.get("ok") is True, landed
        rel = str(landed.get("path") or "")
    _sign(st, sid=sid, rel=rel, text=WELLDEF)
    with CND.calling_as("t-000003", "B", instance="B1"):
        ing = dict(b.ingest_manuscript(manuscript=rel, target_stmt_id=sid,
                                       cells=["proof_text"], mode="apply"))
    assert ing.get("ok") is True, ing
    assert EB.optimized_state(_row(st, sid), 1) == "true"

    after = reading()
    assert after["optimization"].get("complete") is True, after["optimization"]
    assert after["optimization"].get("pending_count") == 0, after["optimization"]
    assert after["final"].get("code") != AL.B_OPTIMIZATION_PENDING_CODE, after["final"]
    assert _candidates(st).get("count") == 0
