# -*- coding: utf-8 -*-
"""OPT-SCOPE（2026-11-30 彩排）：B 的「欠优化」收工门只对本实例自己提交的那批负责。

## 业主的要求（逐字）

    「请确认 B 优化时只对实例自己提交的那批稿负责，且这批优化不完不收工」

## 这一份钉什么（每一格都用真的 AgentLoop 实例，不是壳）

| # | 判据 | 反真空 / 正控 |
|---|---|---|
| a | 同一工作区里 `B1` 提交的稿未优化 ⇒ `B1` 收工受控拒（`b_optimization_pending`），拒信点名它自己那一条（stmt + 稿路径） | —— |
| b | `B2` 自己的那批已优化、`B1` 的那条还欠 ⇒ `B2` 收工放行，读数 `not_mine` 点名 `B1` 的那条 | 范围放宽成「全工作区」⇒ 这一条红（f） |
| c | `B1` 把 A 改正文 + 重签 + `path_group=1` 收录 ⇒ `optimized` 翻真 ⇒ `B1` 收工放行（优化前拒 / 优化后放行，两端都量） | 正控：c 的绿不能是「永远放行」 |
| d | 两条里只优化一条 ⇒ 仍受控拒，拒信只点名剩下那一条（不是「还欠两条」） | —— |
| e | `closing.statements_optimization_candidates` 读不出来 ⇒ 收工受控拒（`checked=False`） | 把「没查成」折成「没有待优化」就红 |
| f | 反真空：把范围放宽成「全工作区」（每个候选都算我的）⇒ b 红（B2 也拦） | 证明 a/b 的对比是承重的 |
| g | 反真空：把范围收窄成「一条都不管」⇒ a 红（B1 也放行） | 证明 a 的拒来自这道门 |
| h | 收编占用（`runs/manuscript-claims.json`）读不出来 ⇒ 受控拒（`checked=False`），不许折成「不是我提交的」 | 2026-11-30 修的那一格 |
| i | 这一趟的实例身份读不出来 ⇒ 受控拒，不许退到角色级 `agent-B` 去猜 | 2026-11-30 修的那一格 |

## 口径只有一处

「欠优化」= `closing.statements_optimization_candidates`（与收工读数同一份函数）。
「本实例提交的那批」= 逐条用 `agent_loop.optimization_submitter` 判：产物台账
（`ARTIFACTS.jsonl` 的 `producer` / `instance`）或收编占用（`manuscripts` 收编时写的
`intake:<rel>` holder）里与「我」的标签逐字相同。`tasks.artifacts` 的 `mss:` 记号
不是归属判据（它回答的是「这一条开过优化稿没有」，见 `opened_polish_sources`）。

全部 tmp 工作区；不读写 `projects/`；不跑全量。
"""
from __future__ import annotations

import pytest

import json
import pathlib

import _credential_fixture as CF
import conftest
from _same_statement_stub import wire_for_secretary
from agentflow import agent_loop as AL
from agentflow import closing as CL
from agentflow import conductor as CND
from agentflow import evidencebits as EB
from agentflow import manuscriptids as MID
from agentflow import proofregistry as PR
from agentflow import schema as S
from agentflow.agent_b import AgentB
from agentflow.store import Store

PROP = "设 f 在 [0,1] 上连续；则 f 在该区间上一致连续。"
PROP2 = "设 g 在 [0,1] 上连续；则 g 在该区间上取到最大值。"

BODY_A = ("1. 取 δ=ε：对任意 x,y∈[0,1]，|x-y|<δ ⇒ |f(x)-f(y)|<ε。\n"
          "2. 第 1 步的 δ 只依赖 ε、不依赖点 ⇒ 按定义即一致连续。")
BODY_A2 = ("1. 取 δ=ε/2：对任意 x,y∈[0,1]，|x-y|<δ ⇒ |f(x)-f(y)|<ε。\n"
           "2. δ 只依赖 ε、不依赖点 ⇒ 按定义即一致连续。")
BODY_B = ("1. 取 δ=ε/3：对任意 x,y∈[0,1]，|x-y|<δ ⇒ |g(x)-g(y)|<ε。\n"
          "2. δ 只依赖 ε ⇒ 连续。3. 闭区间连续 ⇒ 取到最大值。")

BODY_A_OPT = BODY_A + "\n3. 全程只用到 ε>0 这一条。"
BODY_A2_OPT = BODY_A2 + "\n3. 每步只用一个 ε，全程有限。"
BODY_B_OPT = BODY_B + "\n4. 极值点由紧性给出，不构造。"


# ---------------------------------------------------------------- 夹具
def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    (pathlib.Path(st.root) / "manuscripts" / "F").mkdir(parents=True, exist_ok=True)
    return st


def _manuscript(*, manuscript_id: str, body: str, prop: str) -> str:
    lines = ["# F 的证明手稿：彩排夹具", "",
             ("- V 签：已签=true；判词=成立；连续=3/3；"
              f"正文sha={PR.proof_sha(body)}；时间=2026-11-02T10:00:00+08:00；"
              "签名者=V；台账=verifications/000000.jsonl#v-000003；"
              f"命题号=stmt:；手稿号={manuscript_id}"),
             "- 依赖面洗稿：已洗=true；洗的人=secretary:F；补写=无", "",
             "## 命题", "", prop, "", "## 证明", "", body, "",
             "## 依赖", "",
             "| 引用（F 的原话） | 命题号（stmt:NNNNNN） | 用在哪一步 |",
             "|---|---|---|",
             "（这一份证明没有引用任何在册命题 —— 空表就是声明。）", ""]
    return "\n".join(lines)


def _b(st: Store, *, actor: str) -> AgentB:
    return conftest.b_form_gate_ok(AgentB(st, extractor=None, extract_text=None,
                                          config={}, actor=actor))


def _seed_task(st: Store, task_id: str, *, instance: str) -> None:
    with st.tx("tasks", actor="fixture") as tx:
        tx.upsert("tasks", S.Task(
            task_id=task_id, role="B", action="run", called_by="M",
            status="running", input_key="B.run", started_at=S.now_iso(),
            instance=instance).to_dict())


def _register(st: Store, *, actor: str, body: str, prop: str) -> dict:
    """F 交卷（未在册签）→ 该 B 实例收录（`mode=register`）⇒ 命题在册、proof#1 未优化。"""
    mid = MID.next_manuscript_id(st.root)
    rel = MID.canonical_rel(mid)
    (pathlib.Path(st.root) / rel).write_text(
        _manuscript(manuscript_id=mid, body=body, prop=prop), encoding="utf-8")
    CF.issue_credential(st.root, proof_text=body, statement_id="",
                        manuscript=rel, artifact_path=rel)
    conftest.sign_before_registration(st.root, proof_text=body)
    got = _b(st, actor=actor).ingest_manuscript(
        manuscript=rel, mode="register",
        cells=("statement_full", "proof_text", "dependencies"))
    sid = str((got.get("register") or {}).get("stmt_id") or "")
    assert got.get("ok") is True and sid, got
    return {"sid": sid, "rel": rel, "mid": mid}


def _optimize(st: Store, *, actor: str, sid: str, old: str, new: str,
              task_id: str) -> str:
    """开优化稿 → 改正文 → 重签 → `path_group=1` 收录（既有正控 c 的同一条路）。"""
    b = _b(st, actor=actor)
    with CND.calling_as(task_id, "B", instance=actor.rsplit("-", 1)[-1]):
        opened = b.open_polish_copy(statement_id=sid)
    assert opened.get("ok") is True, opened
    copy_rel = str(opened.get("path") or "")
    p = pathlib.Path(st.root) / copy_rel
    text = p.read_text(encoding="utf-8")
    assert old in text, (copy_rel, text[:400])
    p.write_text(text.replace(old, new), encoding="utf-8")
    conftest.sign_for_the_gate(st.root, statement_id=sid, proof_text=new,
                               store=st, manuscript=copy_rel)
    ing = _b(st, actor=actor).ingest_manuscript(
        manuscript=copy_rel, target_stmt_id=sid, mode="apply",
        cells=["proof_text"], path_group=1)
    assert ing.get("ok") is True, ing
    return copy_rel


class _Run:
    def __init__(self) -> None:
        self.notes: list[str] = []


def _reading(st: Store, *, instance: str, task_id: str) -> dict:
    """真 `AgentLoop` 的收工读数（只把 role/instance/task/store 钉上）。"""
    run = _Run()
    loop = AL.AgentLoop(role="B", session_root=pathlib.Path(st.root), registry=None,
                        seam=None, store=st, workspace_root=str(st.root),
                        my_task_id=task_id, instance=instance,
                        auto_secretary=False)
    got = loop._final_gate_reading(run)
    return {"final_gate": got, "run_notes": list(run.notes),
            "optimization": dict(got.get("optimization") or {})}


def _refused(reading: dict) -> bool:
    return bool(reading["final_gate"].get("applicable")) and not bool(
        reading["final_gate"].get("complete"))


def _row(st: Store, sid: str) -> dict:
    return next(dict(r) for r in st.rows("statements")
                if str(r.get("stmt_id") or "") == sid)


# ====================================================== a：欠优化 ⇒ 受控拒
def test_a_my_own_unoptimized_batch_refuses_and_names_my_drafts(
        tmp_path, monkeypatch) -> None:
    wire_for_secretary(monkeypatch)
    st = _ws(tmp_path)
    _seed_task(st, "t-000001", instance="B1")
    a = _register(st, actor="agent-B-B1", body=BODY_A, prop=PROP)

    got = _reading(st, instance="B1", task_id="t-000001")
    assert _refused(got), got["final_gate"]
    gate = got["final_gate"]
    assert gate.get("code") == AL.B_OPTIMIZATION_PENDING_CODE, gate
    assert gate.get("checked") is True, gate
    why = str(gate.get("why") or "")
    assert f"stmt:{a['sid']}" in why, why
    assert a["rel"] in why, why
    opt = got["optimization"]
    assert opt.get("pending_count") == 1, opt
    assert opt["pending"][0]["stmt_id"] == a["sid"], opt
    assert opt["pending"][0]["manuscript"] == a["rel"], opt
    # 拒信给出两条正路（模型照它就能动）
    for needle in ("open_optimization_drafts", "own.open_polish_copy",
                   "ingest_manuscript", "path_group"):
        assert needle in why, (needle, why)
    assert got["run_notes"] and got["run_notes"][0] == why, got["run_notes"]


def test_j_only_the_submitting_instance_opens_and_optimizes_its_own_draft(
        tmp_path, monkeypatch) -> None:
    """2026-12-22：开优化稿也按提交者 B 归属；别人的源稿不替它开（直接开也拒）。"""
    wire_for_secretary(monkeypatch)
    st = _ws(tmp_path)
    _seed_task(st, "t-000001", instance="B1")
    _seed_task(st, "t-000002", instance="B2")
    a = _register(st, actor="agent-B-B1", body=BODY_A, prop=PROP)
    b2 = _b(st, actor="agent-B-B2")
    with CND.calling_as("t-000002", "B", instance="B2"):
        got2 = b2.open_optimization_drafts()
    assert got2.get("count") == 0 and not got2.get("opened"), got2
    assert a["sid"] in [str(x.get("stmt_id")) for x in (got2.get("skipped_not_mine") or [])], got2
    b1 = _b(st, actor="agent-B-B1")
    with CND.calling_as("t-000001", "B", instance="B1"):
        got1 = b1.open_optimization_drafts()
        again = b1.open_optimization_drafts()
        again_direct = b1.open_polish_copy(statement_id=a["sid"])
    with CND.calling_as("t-000002", "B", instance="B2"):
        direct2 = b2.open_polish_copy(statement_id=a["sid"])
    assert got1.get("count") == 1, got1
    assert got1["opened"][0]["stmt_id"] == a["sid"], got1["opened"][0]
    assert again.get("count") == 0 and again.get("skipped_open"), again
    assert again_direct.get("refused") == "optimization_in_progress", again_direct
    assert direct2.get("refused") == "optimization_in_progress", direct2
    # 承接优化义务的 B1 已收工、稿仍未洗 ⇒ 状态回到“未优化”；B2 可接单，
    # 但已有副本（B1 开的）继续既有副本，不再自动/点名开第二份（2026-12-22 triangle 根因）。
    with st.tx("tasks", actor="fixture") as tx:
        trow = tx.find("tasks", task_id="t-000001")
        trow["status"] = "done"
        trow["outcome"] = "ok"
        trow["detail"] = "fixture: B1 收工，稿仍未优化"
        trow["ended_at"] = S.now_iso()
        tx.upsert("tasks", trow)
    cand = CL.statements_optimization_candidates(st)
    one = next(r for r in (cand.get("rows") or []) if r.get("stmt_id") == a["sid"])
    assert one["optimization_open"]["state"] == "unoptimized", one["optimization_open"]
    assert one["optimization_open"]["state_label"] == "未优化", one["optimization_open"]
    with CND.calling_as("t-000002", "B", instance="B2"):
        got2b = b2.open_optimization_drafts()
        b2_direct = b2.open_polish_copy(statement_id=a["sid"])
    assert got2b.get("count") == 0 and got2b.get("opened") == [], got2b
    assert a["sid"] in [str(x.get("stmt_id")) for x in (got2b.get("skipped_open") or [])], got2b
    assert b2_direct.get("ok") is True and b2_direct.get("existing") is True, b2_direct
    assert b2_direct.get("manuscript_id") == got1["opened"][0]["manuscript_id"], b2_direct


# ====================================================== b：别人的不拦我
def test_b_another_instances_pending_does_not_block_me(tmp_path, monkeypatch) -> None:
    wire_for_secretary(monkeypatch)
    st = _ws(tmp_path)
    _seed_task(st, "t-000001", instance="B1")
    _seed_task(st, "t-000002", instance="B2")
    a = _register(st, actor="agent-B-B1", body=BODY_A, prop=PROP)
    b = _register(st, actor="agent-B-B2", body=BODY_B, prop=PROP2)
    _optimize(st, actor="agent-B-B2", sid=b["sid"], old=BODY_B, new=BODY_B_OPT,
              task_id="t-000002")

    mine = _reading(st, instance="B1", task_id="t-000001")
    assert _refused(mine), mine["final_gate"]
    # 同一条候选，B2 读成「别人的」⇒ 放行
    other = _reading(st, instance="B2", task_id="t-000002")
    assert not _refused(other), other["final_gate"]
    opt = other["optimization"]
    assert opt.get("checked") is True and opt.get("pending_count") == 0, opt
    assert [(one["stmt_id"], one["owner_instance"])
            for one in opt.get("not_mine") or []] == [(a["sid"], "B1")], opt
    assert other["final_gate"].get("reason") == (
        "不是主控那一趟 ⇒ 名下没有整棵树可销（这道闸对它没有对象）"), other["final_gate"]


# ====================================================== c：优化完 ⇒ 放行（两端都量）
def test_c_after_my_batch_is_optimized_i_can_finish(tmp_path, monkeypatch) -> None:
    wire_for_secretary(monkeypatch)
    st = _ws(tmp_path)
    _seed_task(st, "t-000001", instance="B1")
    a = _register(st, actor="agent-B-B1", body=BODY_A, prop=PROP)

    before = _reading(st, instance="B1", task_id="t-000001")
    assert _refused(before), "夹具前提：优化之前一定被拦"

    copy_rel = _optimize(st, actor="agent-B-B1", sid=a["sid"], old=BODY_A,
                         new=BODY_A_OPT, task_id="t-000001")
    row = _row(st, a["sid"])
    assert EB.optimized_state(row, 1) == "true", row.get("bits")
    assert (pathlib.Path(st.root) / copy_rel).is_file()

    run = _Run()
    loop = AL.AgentLoop(role="B", session_root=pathlib.Path(st.root), registry=None,
                        seam=None, store=st, workspace_root=str(st.root),
                        my_task_id="t-000001", instance="B1", auto_secretary=False)
    after = loop._final_gate_reading(run)
    assert not (bool(after.get("applicable")) and not bool(after.get("complete"))), after
    assert after.get("code") in (None, ""), after
    assert (after.get("optimization") or {}).get("complete") is True, after
    assert CL.statements_optimization_candidates(st).get("count") == 0
    assert run.notes == [], run.notes


# ====================================================== d：只优化一半 ⇒ 仍拒
def test_d_half_of_my_batch_still_refuses_and_names_the_rest(
        tmp_path, monkeypatch) -> None:
    wire_for_secretary(monkeypatch)
    st = _ws(tmp_path)
    _seed_task(st, "t-000001", instance="B1")
    first = _register(st, actor="agent-B-B1", body=BODY_A, prop=PROP)
    second = _register(st, actor="agent-B-B1", body=BODY_A2, prop=PROP2)

    whole = _reading(st, instance="B1", task_id="t-000001")
    assert _refused(whole) and whole["optimization"]["pending_count"] == 2, whole

    _optimize(st, actor="agent-B-B1", sid=first["sid"], old=BODY_A,
              new=BODY_A_OPT, task_id="t-000001")
    half = _reading(st, instance="B1", task_id="t-000001")
    assert _refused(half), half["final_gate"]
    opt = half["optimization"]
    assert opt.get("pending_count") == 1, opt
    assert opt["pending"][0]["stmt_id"] == second["sid"], opt
    why = str(half["final_gate"].get("why") or "")
    assert f"stmt:{second['sid']}" in why, why
    assert f"stmt:{first['sid']}" not in why, why

    _optimize(st, actor="agent-B-B1", sid=second["sid"], old=BODY_A2,
              new=BODY_A2_OPT, task_id="t-000001")
    done = _reading(st, instance="B1", task_id="t-000001")
    assert not _refused(done), done["final_gate"]


# ====================================================== e：三态
def test_e_unreadable_candidates_refuse_instead_of_allowing(
        tmp_path, monkeypatch) -> None:
    wire_for_secretary(monkeypatch)
    st = _ws(tmp_path)
    _seed_task(st, "t-000001", instance="B1")
    _register(st, actor="agent-B-B1", body=BODY_A, prop=PROP)

    def _boom(store):
        return {"checked": False, "reason": "夹具：`statements` 读不出来",
                "count": 0, "rows": [], "problems": []}

    monkeypatch.setattr(CL, "statements_optimization_candidates", _boom)
    got = _reading(st, instance="B1", task_id="t-000001")
    assert _refused(got), got["final_gate"]
    assert got["final_gate"].get("checked") is False, got["final_gate"]
    assert got["final_gate"].get("code") == AL.B_OPTIMIZATION_PENDING_CODE
    assert "没查成" in str(got["final_gate"].get("why") or ""), got["final_gate"]


# ====================================================== f：反真空（放宽范围）
def test_f_widening_the_scope_to_the_whole_workspace_makes_b_red(
        tmp_path, monkeypatch) -> None:
    wire_for_secretary(monkeypatch)
    st = _ws(tmp_path)
    _seed_task(st, "t-000001", instance="B1")
    _seed_task(st, "t-000002", instance="B2")
    _register(st, actor="agent-B-B1", body=BODY_A, prop=PROP)
    b = _register(st, actor="agent-B-B2", body=BODY_B, prop=PROP2)
    _optimize(st, actor="agent-B-B2", sid=b["sid"], old=BODY_B, new=BODY_B_OPT,
              task_id="t-000002")
    assert not _refused(_reading(st, instance="B2", task_id="t-000002")), (
        "夹具前提：收窄范围下 B2 必须放行")

    orig = AL.optimization_submitter

    def _all_mine(root, rel, *, instance="", actor=""):
        got = dict(orig(root, rel, instance=instance, actor=actor))
        got.update(checked=True, mine=True, source="anti_vacuum_all_mine")
        return got

    monkeypatch.setattr(AL, "optimization_submitter", _all_mine)
    widened = _reading(st, instance="B2", task_id="t-000002")
    assert _refused(widened), (
        "把范围放宽成「全工作区」之后 B2 仍然放行 ⇒ b 的对比不承重", widened["final_gate"])
    assert widened["optimization"].get("pending_count") == 1, widened["optimization"]


# ====================================================== g：反真空（收窄成一条都不管）
def test_g_narrowing_the_scope_to_nothing_makes_a_red(tmp_path, monkeypatch) -> None:
    wire_for_secretary(monkeypatch)
    st = _ws(tmp_path)
    _seed_task(st, "t-000001", instance="B1")
    _register(st, actor="agent-B-B1", body=BODY_A, prop=PROP)
    assert _refused(_reading(st, instance="B1", task_id="t-000001")), (
        "夹具前提：收窄范围下 B1 必须被拦")

    orig = AL.optimization_submitter

    def _none_mine(root, rel, *, instance="", actor=""):
        got = dict(orig(root, rel, instance=instance, actor=actor))
        got.update(checked=True, mine=False, source="anti_vacuum_none_mine")
        return got

    monkeypatch.setattr(AL, "optimization_submitter", _none_mine)
    narrowed = _reading(st, instance="B1", task_id="t-000001")
    assert not _refused(narrowed), (
        "把范围收窄成「一条都不管」之后 B1 仍被拦 ⇒ a 的拒不是来自这道门",
        narrowed["final_gate"])


# ====================================================== h：占用登记读不出来 ⇒ 拒
def test_h_unreadable_intake_claims_refuse_instead_of_not_mine(
        tmp_path, monkeypatch) -> None:
    wire_for_secretary(monkeypatch)
    st = _ws(tmp_path)
    _seed_task(st, "t-000001", instance="B1")
    a = _register(st, actor="agent-B-B1", body=BODY_A, prop=PROP)
    assert _refused(_reading(st, instance="B1", task_id="t-000001"))

    (pathlib.Path(st.root) / MID.CLAIMS_REL).write_text("{not json", encoding="utf-8")
    got = _reading(st, instance="B1", task_id="t-000001")
    assert _refused(got), got["final_gate"]
    assert got["final_gate"].get("checked") is False, got["final_gate"]
    assert "没查成" in str(got["final_gate"].get("why") or ""), got["final_gate"]
    sub = AL.optimization_submitter(str(st.root), a["rel"],
                                    instance="B1", actor="agent-B-B1")
    assert sub.get("checked") is False, sub


# ====================================================== i：实例身份读不出来 ⇒ 拒
def test_i_unreadable_instance_identity_refuses(tmp_path, monkeypatch) -> None:
    wire_for_secretary(monkeypatch)
    st = _ws(tmp_path)
    _seed_task(st, "t-000001", instance="B1")
    _register(st, actor="agent-B-B1", body=BODY_A, prop=PROP)

    monkeypatch.setattr(AL, "loop_instance", lambda loop: {
        "checked": False, "instance": "", "source": "", "actor": "",
        "why": "夹具：实例身份读不出来"})
    got = _reading(st, instance="B1", task_id="t-000001")
    assert _refused(got), got["final_gate"]
    assert got["final_gate"].get("checked") is False, got["final_gate"]
    assert "实例身份" in str(got["final_gate"].get("why") or ""), got["final_gate"]

@pytest.fixture(autouse=True)
def _auto_obligation_fixture_has_no_real_v_sign(monkeypatch):
    """2026-12-22 新口径：自动二阶段只保留给「无真 V 签」的稿（占位签/未签/概念）；
    本文件原有自动路径判据的夹具都按无真签读，真 V 签自产稿的免自动判据见
    tests/test_optimization_targeted_policy.py。"""
    import agentflow.closing as _CL
    monkeypatch.setattr(_CL, "_optimization_auto_required", lambda *a, **k: True)
