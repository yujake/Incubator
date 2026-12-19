# -*- coding: utf-8 -*-
"""孤儿计划接管：原属主任务已终态后，同角色 F 实例不应永远 plan_not_yours。

硬证据（2026-12-19 projects/orientation）：
- `data/attack_plans.json` 15 条计划的 `created_by_task` 全部对应 `status=done` 的
  任务（t-000006/7/8/9/455/...），其中 14 条仍 `attacking`；
- 新 F 实例在 00:54、08:37、09:04、11:48、12:33、13:09、13:45、14:39 共 8 次
  `plan_not_yours`（看/推/放弃旧计划都被拒）——旧属主已退场，没有任何 transfer 口，
  计划既推不动也关不掉。

修法（最小、保留原归属）：`_require_own_plan` 只在原属主任务**确实在册且已离开
pending/running** 时放行同角色 F 接管（读不到任务行 / 任务仍活 / 无 created_by_task
一律仍拒）；`list_plans` 同时把这些孤儿计划列给同角色 F 看。原“非属主不能推/放弃”
的活属主判据不变（已有 20 条 ownership 判据继续钉）。
"""
from __future__ import annotations

import pathlib
import sys

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import agent_f as AF  # noqa: E402
from agentflow import schema as S  # noqa: E402
from agentflow.store import Store  # noqa: E402

BUDGET = {"max_rounds": 3, "max_parallel_subgoals": 2,
          "max_persist_attempts": 2, "max_depth": 2}
OWNER = "agent-F-F1"
OTHER = "agent-F-F2"
INST_OWNER = "t-000101"
INST_OTHER = "t-000102"
TASK_OWNER = "t-000201"
TASK_OTHER = "t-000202"
TS = "2026-12-19T14:00:00+08:00"


def _f(store: Store, actor: str, instance_code: str, task_id: str) -> AF.AgentF:
    ident = {"task_id": task_id, "role": "F", "actor": actor,
             "instance": actor.rsplit("-", 1)[-1], "attributed": True,
             "instance_code": instance_code, "instance_checked": True}
    return AF.AgentF(store, config={"workspace_root": store.root}, actor=actor,
                     identity=ident)


def _sg() -> dict:
    return {"sid": "s1", "text": "子目标一：把界算出来", "owner": "F", "status": "todo",
            "evidence_ids": [], "experiment_ids": [], "proof_experiment_ids": [],
            "blocked_reason": "", "attempts": 0, "negation_kind": None,
            "testable": "能判：算出常数"}


def _task(store: Store, task_id: str, status: str) -> None:
    with store.tx("tasks", actor="fixture") as tx:
        tx.upsert("tasks", S.Task(
            task_id=task_id, role="F", action="run", called_by="D",
            status=status, outcome=("ok" if status == "done" else None),
            detail="夹具：计划属主任务", input_key=f"F.run:{task_id}",
            started_at=TS, ended_at=(TS if status == "done" else None),
        ).to_dict())


def _seed_plan(store: Store, *, key: str = "PK-ORPHAN") -> str:
    with store.tx("attack_plans", actor="test") as tx:
        pid = tx.alloc_id("plan")
        tx.upsert("attack_plans", {
            "plan_id": pid, "problem": f"难题 {key}", "problem_key": key,
            "status": "open", "rounds": 0, "budget": dict(BUDGET),
            "subgoals": [_sg()], "history": [], "depth": 0, "best_partial": "",
            "created_by": OWNER, "instance_code": INST_OWNER,
            "created_by_task": TASK_OWNER,
        })
    return pid


def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


def test_orphaned_plan_visible_and_pushable_by_same_role_f(tmp_path) -> None:
    st = _ws(tmp_path)
    _task(st, TASK_OWNER, "done")
    pid = _seed_plan(st)
    f2 = _f(st, OTHER, INST_OTHER, TASK_OTHER)

    listed = f2.list_plans()
    assert [str(x["plan_id"]) for x in listed["plans"]] == [pid], listed
    view = f2.status(pid)
    assert view.get("checked") is True and str(view.get("plan_id")) == pid, view
    out = f2.step(pid)
    assert str(out.get("plan_id") or "") == pid, out
    row = next(dict(r) for r in st.rows("attack_plans") if str(r["plan_id"]) == pid)
    assert int(row["rounds"]) >= 1, row


def test_a_live_owner_task_still_refuses_foreign_takeover(tmp_path) -> None:
    st = _ws(tmp_path)
    _task(st, TASK_OWNER, "running")
    pid = _seed_plan(st)
    f2 = _f(st, OTHER, INST_OTHER, TASK_OTHER)
    assert f2.list_plans()["plans"] == []
    with pytest.raises(AF.PlanError) as ei:
        f2.step(pid)
    assert "plan_not_yours" in str(ei.value), str(ei.value)
    with pytest.raises(AF.PlanError) as ei2:
        f2.status(pid)
    assert "plan_not_yours" in str(ei2.value), str(ei2.value)


def test_no_task_row_or_empty_created_by_task_still_unknown_and_refused(tmp_path) -> None:
    st = _ws(tmp_path)
    pid = _seed_plan(st)
    f2 = _f(st, OTHER, INST_OTHER, TASK_OTHER)
    with pytest.raises(AF.PlanError) as ei:
        f2.status(pid)
    assert "plan_not_yours" in str(ei.value), str(ei.value)

    st2 = _ws(tmp_path / "b")
    _task(st2, TASK_OWNER, "done")
    with st2.tx("attack_plans", actor="test") as tx:
        pid2 = tx.alloc_id("plan")
        tx.upsert("attack_plans", {
            "plan_id": pid2, "problem": "无归属记录任务", "problem_key": "PK-NOTASK",
            "status": "open", "rounds": 0, "budget": dict(BUDGET),
            "subgoals": [_sg()], "history": [], "depth": 0, "best_partial": "",
            "created_by": OWNER, "instance_code": INST_OWNER, "created_by_task": "",
        })
    f2b = _f(st2, OTHER, INST_OTHER, TASK_OTHER)
    with pytest.raises(AF.PlanError) as ei2:
        f2b.status(pid2)
    assert "plan_not_yours" in str(ei2.value), str(ei2.value)
