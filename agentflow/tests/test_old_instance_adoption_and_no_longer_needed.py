# -*- coding: utf-8 -*-
"""2026-12-23 真机 triangle：老实例的稿先接责任面，再按「不再需要」放弃。

钉四件事：
- E adopt 老 e-proof ⇒ 对应 experiments 行可读/可 void（no_longer_needed），未 adopt 仍 row_not_yours；
- B 的 concept/definition 行走结构化 no_longer_needed 时由框架自动拼 quote_reason 标记
  （旧实现豁免 concept 退回 {}，导致 schema 拒「没有 abandoned@ 标记」）；
- B/F 接手老 b-proof/f-proof 后 claim 归自己（可写），F 的孤儿 plan 可按「不再需要」放弃。
"""
from __future__ import annotations

import hashlib
import pathlib
import sys

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import manuscriptids as MID  # noqa: E402
from agentflow import manuscriptclaims as MC  # noqa: E402
from agentflow import rowscope as RS  # noqa: E402
from agentflow import schema as S  # noqa: E402
from agentflow import statementabandon as SA  # noqa: E402
from agentflow.agent_e import AgentE  # noqa: E402
from agentflow.agent_f import AgentF  # noqa: E402
from agentflow.conductor import calling_as  # noqa: E402
from agentflow.store import Store  # noqa: E402
from agentflow.tools import table_tools  # noqa: E402
from agentflow.tools.base import ToolRegistry  # noqa: E402
from conftest import seed_statement_row  # noqa: E402


def _task(st: Store, tid: str, *, role: str, status: str, inst: str = "") -> None:
    with st.tx("tasks", actor="test", note="fixture") as tx:
        tx.upsert("tasks", S.Task(
            task_id=tid, role=role, action="run", called_by="M",
            parent_task_id=None, depth=2, status=status,
            outcome=("ok" if status == "done" else None),
            ended_at=("2026-12-22T22:00:00+08:00" if status == "done" else None),
            instance=inst, started_at="2026-12-22T20:00:00+08:00",
            artifacts=[], inputs=[], detail="fixture").to_dict(), note="fixture")


def _manuscript(st: Store, rel: str, body: str = "夹具正文。\n") -> pathlib.Path:
    p = pathlib.Path(st.root) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("# 手稿\n\n## 命题\n\n夹具\n\n## 证明\n\n" + body, encoding="utf-8", newline="\n")
    return p


def _old_then_new_owner(st: Store, *, role: str, rel: str, old_tid: str, new_tid: str) -> None:
    _task(st, old_tid, role=role, status="done", inst=f"{role}1")
    _task(st, new_tid, role=role, status="running", inst=f"{role}2")
    _manuscript(st, rel)
    got = MID.claim_for_write(st.root, rel, owner=f"agent-{role}-{role}1", role=role,
                              task_id=old_tid, instance=f"{role}1",
                              instance_code=old_tid, store=st)
    assert got.get("state") in ("free", "mine"), got


def _adopt(st: Store, *, role: str, rel: str, old_tid: str, new_tid: str) -> dict:
    got = MID.adopt_claim(st.root, rel, owner=f"agent-{role}-{role}2", task_id=new_tid,
                          role=role, why="原主已终态，我来接手这一份",
                          instance_code=new_tid, instance=f"{role}2", store=st)
    assert got.get("ok") is True, got
    return got


# ---------------------------------------------------------------- E：接手 → 可读/可 void
def test_e_adopts_old_eproof_and_then_voids_experiment_no_longer_needed(tmp_path: pathlib.Path) -> None:
    st = Store(tmp_path / "ws")
    st.init()
    rel = "manuscripts/E/e-proof-000000.md"
    _old_then_new_owner(st, role="E", rel=rel, old_tid="t-000180", new_tid="t-000500")
    msha = hashlib.sha256((pathlib.Path(st.root) / rel).read_bytes()).hexdigest()
    row = S.Experiment(
        experiment_id="000001", claim="夹具命题", claim_key="k-old", method="numeric",
        result="supports", evidence_kind="heuristic", negation_kind="not_proved",
        code_path="code/exp/x.py", code_hash="a" * 64,
        created_at="2026-12-22T20:00:00+08:00", created_by="agent-E-E1",
        owner_task="t-000180", owner_instance="E1", owner_instance_code="t-000180",
        manuscript=rel, manuscript_sha256=msha).to_dict()
    with st.tx("experiments", actor="test", note="fixture") as tx:
        tx.upsert("experiments", row, note="fixture")
    with calling_as("t-000500", "E"):
        # 没接手：读不到、void 被 row_not_yours 拒（不能替老实例收工）
        who = RS.write_identity(st, "E")
        assert RS.visible("experiments", row, role="E", code=who.get("code") or "",
                          task_id=who.get("task_id") or "", instance=who.get("instance") or "",
                          store=st) is False
        with pytest.raises(Exception) as caught:
            AgentE(st, workspace_root=st.root).void_experiment(
                "000001", "不再需要这条旧证据", reason_code="no_longer_needed")
        assert "row_not_yours" in str(caught.value), caught.value

        # 先 manuscripts.adopt_claim 接责任面，再 void ⇒ 可读、可改、可作废
        adopted = _adopt(st, role="E", rel=rel, old_tid="t-000180", new_tid="t-000500")
        assert adopted.get("ok") is True
        assert RS.visible("experiments", row, role="E", code=who.get("code") or "",
                          task_id=who.get("task_id") or "", instance=who.get("instance") or "",
                          store=st) is True
        # D2：责任面只放行读/改/作废，不许改归属格（否则释放后仍永久拥有该行）
        from agentflow.tools import build_registry

        reg = build_registry(store=st, workspace_root=st.root).registry
        reown = reg.call("table.update", role="E", table="experiments", id="000001",
                         patch={"owner_instance_code": "t-000500"})
        assert reown.ok is False, (reown.error, reown.data)
        assert dict(reown.meta or {}).get("kind") == "row_owner_readonly", reown.meta
        # D1：接手后同一脚本改 hash 的自动撤销也认责任面（same_writer）
        from agentflow.agent_e.run_experiment import _void_superseded_rows

        _writer = {"role": "E", "task_id": "t-000500", "instance": "E2", "code": "t-000500"}
        _v, _u = _void_superseded_rows(
            [dict(row)], code_path="code/exp/x.py", code_hash="b" * 64,
            actor="agent-E-E2", at=S.now_iso(), writer=_writer, store=st)
        assert len(_v) == 1 and _u == [], (_v, _u)
        _v0, _u0 = _void_superseded_rows(
            [dict(row)], code_path="code/exp/x.py", code_hash="b" * 64,
            actor="agent-E-E2", at=S.now_iso(), writer=_writer)
        assert _v0 == [] and len(_u0) == 1, (_v0, _u0)
        got = AgentE(st, workspace_root=st.root).void_experiment(
            "000001", "旧小 n 穷举已被新行取代、论文未引用，不再需要",
            reason_code="no_longer_needed")
        assert got.get("status") == "voided" and got.get("void_reason_code") == "no_longer_needed", got
    fresh = next(dict(r) for r in st.rows("experiments") if r["experiment_id"] == "000001")
    assert fresh["status"] == "voided", fresh
    assert fresh["void_reason_code"] == S.VOID_REASON_CODE_NO_LONGER_NEEDED, fresh
    assert "不再需要" in str(fresh["void_reason_note"]), fresh

    # 占用一旦释放（当前实例收工），责任面不再放行（不是永久所有权）
    released = MC.release_claims_for(st.root, instance_code="t-000500", task_id="t-000500",
                                     role="E", reason="fixture 收工", by="test", store=st)
    assert released.get("ok") is not False, released
    assert RS.visible("experiments", fresh, role="E", code="t-000500",
                      task_id="t-000500", instance="E2", store=st) is False


# ---------------------------------------------------------------- B：concept + 结构化不再需要
def _b_registry(st: Store) -> ToolRegistry:
    reg = ToolRegistry(name="tables")
    reg.bound_role = "B"
    table_tools.register(reg, store=st)
    return reg


def test_b_concept_abandon_no_longer_needed_builds_the_marker(tmp_path: pathlib.Path) -> None:
    st = Store(tmp_path / "ws")
    st.init()
    row = seed_statement_row(st, kind="concept", label="测试概念",
                             statement_full="设 X 是一个测试概念。", proof_text="",
                             quote_reason="概念不参与等级链（夹具）")
    reg = _b_registry(st)
    with calling_as("t-b", "B"):
        res = reg.call("table.update", table="statements", id=row["stmt_id"],
                       patch={"status": "abandoned"},
                       abandon_kind="no_longer_needed",
                       abandon_basis="与核心理论成果无关的边角概念，已不再需要")
    assert res.ok is True, (res.error, res.data)
    fresh = next(dict(r) for r in st.rows("statements") if r["stmt_id"] == row["stmt_id"])
    assert fresh["status"] == "abandoned", fresh
    parsed = SA.parse_abandon_reason(fresh["quote_reason"])
    assert parsed.get("structured") is True and parsed.get("complete") is True, parsed
    assert parsed.get("abandon_kind") == "no_longer_needed", parsed
    assert "不再需要" in str(parsed.get("abandon_basis")), parsed


# ---------------------------------------------------------------- B/F：接老稿后 claim 归自己；F 孤儿 plan 可放弃
def test_b_and_f_adopt_old_drafts_and_f_orphan_plan_uses_no_longer_needed(tmp_path: pathlib.Path) -> None:
    st = Store(tmp_path / "ws")
    st.init()
    for role, rel, old_tid, new_tid in (
            ("B", "manuscripts/B/b-proof-000043.md", "t-000600", "t-000601"),
            ("F", "manuscripts/F/f-proof-000010.md", "t-000602", "t-000603")):
        _old_then_new_owner(st, role=role, rel=rel, old_tid=old_tid, new_tid=new_tid)
        _adopt(st, role=role, rel=rel, old_tid=old_tid, new_tid=new_tid)
        mine = MID.claim_for_write(st.root, rel, owner=f"agent-{role}-{role}2", role=role,
                                   task_id=new_tid, instance_code=new_tid, store=st)
        assert mine.get("state") == "mine", mine

    # F 的孤儿 plan（created_by_task 已终态）按「不再需要」放弃：同角色活实例可接手
    _task(st, "t-000602", role="F", status="done", inst="F1")
    _task(st, "t-000603", role="F", status="running", inst="F2")
    import copy
    with st.tx("attack_plans", actor="test", note="fixture") as tx:
        pid = tx.alloc_id("plan")
        tx.upsert("attack_plans", {
            "plan_id": pid, "problem": "旧计划", "problem_key": "ORPHAN-NO-NEED",
            "status": "open", "rounds": 0,
            "budget": {"max_rounds": 3, "max_parallel_subgoals": 2,
                       "max_persist_attempts": 2, "max_depth": 2},
            "subgoals": [], "history": [], "best_partial": "",
            "created_by": "agent-F-F1", "created_by_task": "t-000602",
            "instance_code": "t-000602",
        }, note="fixture")
    with calling_as("t-000603", "F"):
        f = AgentF(st, config={"workspace_root": str(st.root)})
        out = f.abandon_plan(pid, reason="不再需要", basis="旧计划对核心理论成果已不再需要")
    assert out.get("ok") is True and out.get("status") == "abandoned", out
    fresh = next(dict(r) for r in st.rows("attack_plans") if r["plan_id"] == pid)
    assert fresh["status"] == "abandoned", fresh
    assert fresh["history"][-1]["abandon_kind"] == "不再需要", fresh["history"][-1]

    # T1 负控：原属主任务还在跑（不是孤儿）⇒ 同角色新实例不能替它放弃（plan_not_yours）
    _task(st, "t-000604", role="F", status="running", inst="F3")
    with st.tx("attack_plans", actor="test", note="fixture") as tx:
        pid2 = tx.alloc_id("plan")
        tx.upsert("attack_plans", {
            "plan_id": pid2, "problem": "活主计划", "problem_key": "ORPHAN-LIVE",
            "status": "open", "rounds": 0,
            "budget": {"max_rounds": 3, "max_parallel_subgoals": 2,
                       "max_persist_attempts": 2, "max_depth": 2},
            "subgoals": [], "history": [], "best_partial": "",
            "created_by": "agent-F-F3", "created_by_task": "t-000604",
            "instance_code": "t-000604",
        }, note="fixture")
    with calling_as("t-000603", "F"):
        with pytest.raises(Exception) as caught2:
            AgentF(st, config={"workspace_root": str(st.root)}).abandon_plan(
                pid2, reason="不再需要", basis="不应放行")
    assert "plan_not_yours" in str(caught2.value), caught2.value
