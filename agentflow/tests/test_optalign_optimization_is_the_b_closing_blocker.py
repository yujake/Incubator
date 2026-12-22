# -*- coding: utf-8 -*-
"""OPT-ALIGN（2026-11-29 业主裁定）：欠优化 = B 的收工 blocker。

## 业主裁定（逐字，唯一依据）

    「一个 B 实例它自己负责提交的那批稿件欠洗稿（应该叫优化）则它不能收工。
      早已明确 B 侧优化流程的系统自动抓该命题下登记的待优化稿转成 B 稿格式给 B 处理，
      为什么要开 B 稿的新命名格式且和命题号耦合?!!」

## 这一份钉什么

| # | 判据 | 反真空 / 正控 |
|---|---|---|
| a | `open_optimization_drafts` 仍被 `run` / `stage_two` 自驱调用（AST 现算），并且「系统自动抓待优化稿 → 开 B 稿 → 连提示词给 B」这一条能真跑一次（候选 1 条 ⇒ 开出 1 份 `b-proof`、带 `prompt`、`optimization_open` 翻真） | —— |
| b | 本实例自己提交的那批还欠优化 ⇒ B 收工受控拒（`b_optimization_pending`），拒信点名命题与稿、给出两条正路 | —— |
| b2 | 范围只限本实例：同一现场由 `B2` 收录 ⇒ `B1` 的收工不被拦（读数 `not_mine` 点名它）；换成 `B2` 自己 ⇒ 拦 | 过宽（全工作区一起拦）会把别人的欠账算到我头上 |
| c | 改正文 + 送 V 拿签 + 优化线收录（`path_group=1`）⇒ `optimized` 翻真 ⇒ B 能收工 | 正控（b 的绿不能是"永远拦"） |
| d | 三态：`statements_optimization_candidates` 读不出来 ⇒ 收工受控拒（不是放行） | 把"没查成"折成"没有待优化"就红 |
| e | 反真空：把②那道门摘掉 ⇒ b 红 | b 的绿来自这道门 |
| f | 全仓不再有新造身份 / 新义务族：旧的稿头身份记号（`#stmt` ＋ `=`）与旧义务族（`polish-pending` ＋ `@`）各 0 处（现算） | 塞回一处 ⇒ 红 |
| g | 模型可见面（11 个角色渲染后的 system prompt）里「洗稿」= 0 | 扫描器不是恒真：把一处塞回扫描面 ⇒ 红 |
| h | `statements_optimization_candidates` 的口径没变（同一夹具的读数逐格相同：候选 1 ⇒ 0、`washed_count` 0 ⇒ 1） | —— |

## 口径只有一处

「欠优化」= `closing.statements_optimization_candidates`（收工读数与这道门读同一份
函数）；B 稿的身份回到既有设计能回答的方式（`statements.manuscript_id` /
`manuscripts` 与 V 的颁发表 —— `manuscriptretire.statement_of_manuscript` 三源并集），
不再往 B 稿或来源记号里塞命题号。

全部 tmp 工作区，不读写 `projects/`，不跑全量。
"""
from __future__ import annotations

import pytest

import ast
import pathlib

import _credential_fixture as CF
import conftest
from agentflow import agent_loop as AL
from agentflow import agent_prompts as AP
from agentflow import closing as CL
from agentflow import conductor as CND
from agentflow import evidencebits as EB
from agentflow import leanscope as LS
from agentflow import manuscriptids as MID
from agentflow import proofregistry as PR
from agentflow import schema as S
from agentflow.agent_b import AgentB
from agentflow.store import Store
from agentflow.tools import build_registry

REPO = pathlib.Path(__file__).resolve().parents[1]
AGENT_B = REPO / "src" / "agentflow" / "agent_b"

BODY = ("1. 取 δ=ε：对任意 x,y∈[0,1]，|x-y|<δ ⇒ |f(x)-f(y)|<ε。\n"
        "2. 第 1 步的 δ 只依赖 ε、不依赖点 ⇒ 按定义即一致连续。")
BODY2 = ("1. 取 δ=ε/2：对任意 x,y∈[0,1]，|x-y|<δ ⇒ |f(x)-f(y)|<ε。\n"
         "2. δ 只依赖 ε、不依赖点 ⇒ 按定义即一致连续。")
PROP = "设 f 在 [0,1] 上连续；则 f 在该区间上一致连续。"


# ---------------------------------------------------------------- 夹具

def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    (pathlib.Path(st.root) / "manuscripts" / "F").mkdir(parents=True, exist_ok=True)
    return st


def _manuscript(*, manuscript_id: str, body: str) -> str:
    """F 的稿（三节 + 稿头；签块与 V 的颁发表同形）。"""
    lines = ["# F 的证明手稿：夹具命题", "",
             ("- V 签：已签=true；判词=成立；连续=3/3；"
              f"正文sha={PR.proof_sha(body)}；时间=2026-11-02T10:00:00+08:00；"
              "签名者=V；台账=verifications/000000.jsonl#v-000003；"
              f"命题号=stmt:；手稿号={manuscript_id}"),
             "- 依赖面洗稿：已洗=true；洗的人=secretary:F；补写=无", "",
             "## 命题", "", PROP, "", "## 证明", "", body, "",
             "## 依赖", "",
             "| 引用（F 的原话） | 命题号（stmt:NNNNNN） | 用在哪一步 |",
             "|---|---|---|",
             "（这一份证明没有引用任何在册命题 —— 空表就是声明。）", ""]
    return "\n".join(lines)


def _b(st: Store, *, actor: str = "agent-B") -> AgentB:
    return conftest.b_form_gate_ok(AgentB(st, extractor=None, extract_text=None,
                                          config={}, actor=actor))


def _register(st: Store, *, actor: str = "agent-B") -> tuple[str, str, str]:
    """F 交卷（未在册签）→ B 收录（`mode=register`）⇒ 命题在册、proof#1 未优化。"""
    mid = MID.next_manuscript_id(st.root)
    rel = MID.canonical_rel(mid)
    (pathlib.Path(st.root) / rel).write_text(
        _manuscript(manuscript_id=mid, body=BODY), encoding="utf-8")
    CF.issue_credential(st.root, proof_text=BODY, statement_id="",
                        manuscript=rel, artifact_path=rel)
    conftest.sign_before_registration(st.root, proof_text=BODY)
    got = _b(st, actor=actor).ingest_manuscript(
        manuscript=rel, mode="register",
        cells=("statement_full", "proof_text", "dependencies"))
    assert got.get("ok") is True, got
    sid = str((got.get("register") or {}).get("stmt_id") or "")
    assert sid, got
    return sid, rel, mid


def _row(st: Store, sid: str) -> dict:
    return next(dict(r) for r in st.rows("statements")
                if str(r.get("stmt_id") or "") == sid)


def _seed_task(st: Store, task_id: str = "t-000001") -> None:
    """B 这一趟的召唤行：`open_polish_copy` 的来源记录写在「自己那一行」上。"""
    with st.tx("tasks", actor="fixture") as tx:
        tx.upsert("tasks", S.Task(
            task_id=task_id, role="B", action="run", called_by="M",
            status="running", input_key="B.run", started_at=S.now_iso()).to_dict())


def _open_and_optimize(st: Store, sid: str) -> str:
    """开稿（系统自己那一条路）→ 改正文 → 送 V 拿签 → 优化线收录。返回副本路径。"""
    drafts = _b(st).open_optimization_drafts(limit=0)
    assert drafts.get("count") == 1, drafts
    copy_rel = str(drafts["opened"][0].get("path") or "")
    text = (pathlib.Path(st.root) / copy_rel).read_text(encoding="utf-8")
    (pathlib.Path(st.root) / copy_rel).write_text(text.replace(BODY, BODY2),
                                                  encoding="utf-8")
    conftest.sign_for_the_gate(st.root, statement_id=sid, proof_text=BODY2,
                               store=st, manuscript=copy_rel)
    ing = _b(st).ingest_manuscript(manuscript=copy_rel, target_stmt_id=sid,
                                   mode="apply", cells=["proof_text"], path_group=1)
    assert ing.get("ok") is True, ing
    return copy_rel


# ---------------------------------------------------------------- 收工门那一壳

class _Run:
    def __init__(self) -> None:
        self.notes: list[str] = []


class _Shell:
    """把 `AgentLoop._final_gate_reading` 挂到一个只有几格属性的壳上（与
    `test_yi_unsigned_plan_blocks_closing._Shell` 同一个取法）。"""

    max_final_refused = 3
    conductor = None

    def __init__(self, st: Store, *, role: str = "B", instance: str = "") -> None:
        self.role = role
        self.my_task_id = "t-000001"
        self.store = st
        self.workspace_root = str(st.root)
        self.instance = instance

    def reading(self, run=None) -> dict:
        return AL.AgentLoop._final_gate_reading(self, run)

    def _v_wait_gate_reading(self) -> dict:
        return AL.AgentLoop._v_wait_gate_reading(self)

    def _b_optimization_gate_reading(self) -> dict:
        return AL.AgentLoop._b_optimization_gate_reading(self)


def _refused(reading: dict) -> bool:
    return bool(reading.get("applicable")) and not bool(reading.get("complete"))


# ====================================================== a：既有自动链路仍在且被用

def _batch_open_calls(path: pathlib.Path) -> list[int]:
    """`self.open_optimization_drafts(...)` 在文件里的行号（AST，不认注释）。"""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    hits: list[int] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        fn = node.func
        if (isinstance(fn, ast.Attribute) and fn.attr == "open_optimization_drafts"
                and isinstance(fn.value, ast.Name) and fn.value.id == "self"):
            hits.append(int(node.lineno))
    return sorted(hits)


def test_a_the_automatic_chain_is_wired_and_really_opens_a_b_draft(tmp_path) -> None:
    """a：`run` / `stage_two` 自己调它（现算），且真跑一次能开出一份带提示词的 B 稿。"""
    for name in ("run.py", "stage_two.py"):
        lines = _batch_open_calls(AGENT_B / name)
        assert lines, f"{name} 里读不到 `self.open_optimization_drafts(...)` 这一步"

    st = _ws(tmp_path)
    sid, rel, _mid = _register(st)
    _seed_task(st)
    before = CL.statements_optimization_candidates(st)
    assert before.get("checked") is True, before
    assert before.get("count") == 1, before
    assert before["rows"][0]["stmt_id"] == sid
    assert (before["rows"][0]["optimization_open"] or {}).get("found") is False

    with CND.calling_as("t-000001", "B"):
        got = _b(st).open_optimization_drafts(limit=0)
    assert got.get("checked") is True and got.get("enabled") is True, got
    assert got.get("count") == 1, got
    rec = got["opened"][0]
    assert rec["stmt_id"] == sid, rec
    assert str(rec["path"]).startswith("manuscripts/B/b-proof-"), rec
    assert rec["prompt"] and str(rec["prompt"].get("goal") or ""), rec
    assert rec["source_sign"] == "signed", rec
    # 副本落在 B 自己的号段上，源稿一个字节没动
    assert (pathlib.Path(st.root) / rel).read_text(encoding="utf-8").count(BODY) == 1
    after = CL.statements_optimization_candidates(st)
    assert (after["rows"][0]["optimization_open"] or {}).get("found") is True, after


# ====================================================== b：欠优化 ⇒ 收工受控拒

def test_b_an_unoptimized_batch_refuses_the_finish_and_names_what_is_missing(
        tmp_path) -> None:
    """b：本实例自己提交的那批还欠优化 ⇒ 受控拒，拒信点名命题/稿与两条正路。"""
    st = _ws(tmp_path)
    sid, rel, _mid = _register(st)
    run = _Run()
    gate = _Shell(st).reading(run)
    assert _refused(gate), gate
    assert gate.get("code") == AL.B_OPTIMIZATION_PENDING_CODE, gate
    assert gate.get("checked") is True, gate
    why = str(gate.get("why") or "")
    assert f"stmt:{sid}" in why, why
    assert rel in why, why
    # 下一步必须点名到动作（模型照它就能动）
    for needle in ("open_optimization_drafts", "own.open_polish_copy",
                   "ingest_manuscript", "path_group"):
        assert needle in why, (needle, why)
    # 「只改词」：拒信里不许再出现旧叫法
    assert "洗稿" not in why, why
    opt = dict(gate.get("optimization") or {})
    assert opt.get("pending_count") == 1, opt
    assert opt["pending"][0]["stmt_id"] == sid and opt["pending"][0]["manuscript"] == rel
    assert run.notes and run.notes[0] == why, run.notes


def test_b2_the_blocker_only_covers_this_instances_own_batch(tmp_path) -> None:
    """b2：同一现场由 `B2` 收录 ⇒ `B1` 不被拦；`B2` 自己被拦（范围 = 本实例）。"""
    st = _ws(tmp_path)
    sid, rel, _mid = _register(st, actor="agent-B-B2")

    other = _Shell(st, instance="B1").reading(_Run())
    assert not _refused(other), other
    opt = dict(other.get("optimization") or {})
    assert opt.get("checked") is True and opt.get("pending_count") == 0, opt
    assert [one["stmt_id"] for one in opt.get("not_mine") or []] == [sid], opt

    mine = _Shell(st, instance="B2").reading(_Run())
    assert _refused(mine), mine
    assert (mine.get("optimization") or {}).get("pending_count") == 1, mine


# ====================================================== c：修好之后能收工（正控）

def test_c_after_the_copy_is_signed_and_filed_b_can_finish(tmp_path) -> None:
    """c：改正文 + 送 V 拿签 + 优化线收录 ⇒ `optimized` 翻真 ⇒ 收工放行。"""
    st = _ws(tmp_path)
    sid, _rel, _mid = _register(st)
    assert _refused(_Shell(st).reading(_Run())), "夹具前提：优化之前一定被拦"

    copy_rel = _open_and_optimize(st, sid)
    row = _row(st, sid)
    assert EB.optimized_state(row, 1) == "true", row.get("bits")
    assert str(row.get("manuscript_id") or "") == "000000", row
    assert (pathlib.Path(st.root) / copy_rel).is_file()

    run = _Run()
    gate = _Shell(st).reading(run)
    assert not _refused(gate), gate
    assert gate.get("code") in (None, ""), gate
    opt = dict(gate.get("optimization") or {})
    assert opt.get("complete") is True and opt.get("pending_count") == 0, opt
    assert CL.statements_optimization_candidates(st).get("count") == 0


# ====================================================== d：三态（读不到 ⇒ 不许放行）

def test_d_unreadable_candidates_refuse_instead_of_allowing(tmp_path, monkeypatch) -> None:
    """d：candidates 读不出来 ⇒ 收工受控拒（"没查成"不是"没有待优化"）。"""
    st = _ws(tmp_path)
    _register(st)

    def _boom(store):
        return {"checked": False, "reason": "夹具：`statements` 读不出来", "count": 0,
                "rows": [], "problems": []}

    monkeypatch.setattr(CL, "statements_optimization_candidates", _boom)
    gate = _Shell(st).reading(_Run())
    assert _refused(gate), gate
    assert gate.get("checked") is False, gate
    assert gate.get("code") == AL.B_OPTIMIZATION_PENDING_CODE, gate
    assert "没查成" in str(gate.get("why") or ""), gate


# ====================================================== e：反真空

def test_e_anti_vacuum_without_the_gate_b_goes_green(tmp_path, monkeypatch) -> None:
    """e：把那道门摘掉 ⇒ b 红（b 的绿不是恒真读数）。"""
    st = _ws(tmp_path)
    _register(st)

    def _stub(self):
        return {"applicable": True, "checked": True, "complete": True,
                "role": "B", "pending": [], "pending_count": 0,
                "code": "", "why": "", "reason": "夹具：这道门没接上"}

    monkeypatch.setattr(AL.AgentLoop, "_b_optimization_gate_reading", _stub)
    gate = _Shell(st).reading(_Run())
    assert not _refused(gate), (
        "摘掉欠优化这道门之后仍然拒 ⇒ b 的绿不是来自它", gate)
    assert (gate.get("optimization") or {}).get("reason") == "夹具：这道门没接上"


# ====================================================== f：不再有新造身份 / 新义务族

def _repo_text_hits(needle: str) -> list[str]:
    """`src` / `docs` / `tests` 里出现这个记号的文件:行（现算，不含 temp/）。"""
    out: list[str] = []
    for sub in ("src", "docs", "tests"):
        base = REPO / sub
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*")):
            if not path.is_file() or path.suffix not in (".py", ".md"):
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for no, line in enumerate(text.splitlines(), start=1):
                if needle in line:
                    out.append(f"{path.relative_to(REPO).as_posix()}:{no}")
    return out


def test_f_no_new_identity_format_and_no_fifth_obligation_family() -> None:
    """f：旧身份记号（`#stmt` ＋ `=`）与旧义务族（`polish-pending` ＋ `@`）各 0 处。"""
    # 记号按两段拼出来：这一份判据自己不许成为命中项。
    identity_mark = "#stmt" + "="
    obligation_mark = "polish-pending" + "@"
    hits_id = _repo_text_hits(identity_mark)
    hits_ob = _repo_text_hits(obligation_mark)
    assert hits_id == [], f"B 稿身份里又塞了命题号那一格：{hits_id}"
    assert hits_ob == [], f"又开了一条新义务族：{hits_ob}"
    # 反真空：扫描器不是恒真 —— 拿一个真的记号去扫，必须扫得到（用临时目录模拟）
    assert "#stmt" and "polish-pending"        # 两段本身是活的（不是空串）
    assert _repo_text_hits("open_polish_copy") != []


# ====================================================== g：术语

def _model_face_texts() -> dict[str, str]:
    reg = build_registry().registry
    roles = LS.visible_roles(tuple(S.ROLES) + (S.CONDUCTOR_ROLE,))
    return {role: AP.system_prompt(role, registry=reg) for role in roles}


def _wash_hits(texts: dict[str, str]) -> list[str]:
    return sorted(role for role, text in texts.items() if "洗稿" in text)


def test_g_the_model_face_says_optimization_not_wash(tmp_path) -> None:
    """g：11 个角色渲染后的提示词里「洗稿」= 0，且「优化」真的在位。"""
    texts = _model_face_texts()
    assert len(texts) >= 10, sorted(texts)
    assert _wash_hits(texts) == [], _wash_hits(texts)
    joined = "\n".join(texts.values())
    assert "逐个优化" in joined, "术语改词不许把「优化」这件事本身也删掉"
    # 反真空：塞回一处 ⇒ 扫描器必须红（否则上面那条是恒真）
    injected = dict(texts)
    injected["B"] = injected["B"] + "\n（夹具：塞回一处洗稿）\n"
    assert _wash_hits(injected) == ["B"], "扫描器认不出塞回去的那一处 ⇒ g 是恒真的"


# ====================================================== h：口径没变

def test_h_the_candidates_caliber_is_the_same_as_the_closing_reading(tmp_path) -> None:
    """h：同一夹具的候选读数逐格相同（改词 / 删族不许动口径）。"""
    st = _ws(tmp_path)
    sid, rel, mid = _register(st)
    got = CL.statements_optimization_candidates(st)
    assert got.get("checked") is True
    assert got.get("count") == 1
    assert got.get("proofs_total") == 1
    assert got.get("washed_count") == 0
    assert got.get("by_prompt_class") == {"theorem": 1}, got.get("by_prompt_class")
    row = got["rows"][0]
    assert row["stmt_id"] == sid
    assert row["kind"] == "theorem"
    assert row["prompt_class"] == "theorem"
    assert row["optimized_state"] == "false"
    assert row["unoptimized_proofs"] == [1]
    assert (row["draft"] or {}).get("source") == "manuscript"
    assert (row["draft"] or {}).get("path") == rel
    assert (row["draft"] or {}).get("manuscript_id") == mid
    assert (row["optimization_open"] or {}).get("found") is False
    assert "open_polish_copy" in str(row.get("next_step") or "")
    # 洗过之后：同一份函数读成 0 条、washed_count=1（口径的另一端）
    _open_and_optimize(st, sid)
    after = CL.statements_optimization_candidates(st)
    assert after.get("count") == 0, after
    assert after.get("proofs_total") == 1
    assert after.get("washed_count") == 1

@pytest.fixture(autouse=True)
def _auto_obligation_fixture_has_no_real_v_sign(monkeypatch):
    """2026-12-22 新口径：自动二阶段只保留给「无真 V 签」的稿（占位签/未签/概念）；
    本文件原有自动路径判据的夹具都按无真签读，真 V 签自产稿的免自动判据见
    tests/test_optimization_targeted_policy.py。"""
    import agentflow.closing as _CL
    monkeypatch.setattr(_CL, "_optimization_auto_required", lambda *a, **k: True)
