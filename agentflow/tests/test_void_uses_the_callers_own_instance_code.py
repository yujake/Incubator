# -*- coding: utf-8 -*-
"""判据：撤销写口拿「调用者自己的实例码」判归属，且这一条不许放宽。

## 现场（2026-12-12，`temp/void-ownership/REPORT.md`）

真机 `projects/my-research-3` 整趟 `verify.void_experiment` 调用 17 次、落库 0 次：
11 次 `row_not_yours`、6 次缺 `why`。8 个模型自己判过"不算证据"的实验号至今 active。

根因（盘上可复算，`temp/void-ownership/REPORT.md` §2）：判据本体
`rowscope.write_refusal` 比的是「行上的 `owner_instance_code` == 调用者的实例级绝对
编码」；而 `agent_e.void_experiment` 调它时只传了 `role` / `task_id` / `instance`，
漏了 `code=`。于是调用者那一侧永远是空串 ⇒ 任何带身份格的行（包括自己刚写的
那一行）都落进"你这一趟没有实例级绝对编码"那一支，受控拒 `row_not_yours`。
行上的码与调用者的码其实逐字相同（副本上复算：都是 `t-000006`）。

## 这一组（成对）

| # | 造什么 | 期望 |
|---|---|---|
| a | E 在自己第二趟（同一名册项复用）撤自己写的那一行 | 落库；`voided_by_instance_code` = 出生号、`voided_by_task` = 本趟台账号 |
| b | 另一个 E 实例来撤同一行 | 仍受控拒 `row_not_yours`（这条判据是防"改别人的行"的，不许放宽） |
| c | 反真空：把写侧改回写本趟台账号，再让同一实例撤 | ① 变红（`row_not_yours`），行保持 active |
"""
from __future__ import annotations

import pathlib
import sys
from typing import Any

import pytest

SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from agentflow import conductor as CON                  # noqa: E402
from agentflow import identity as ID                    # noqa: E402
from agentflow import schema as S                       # noqa: E402
from agentflow import secretary as SEC                  # noqa: E402
from agentflow.agent_e import AgentE                    # noqa: E402
from agentflow.agent_e import run_experiment as RE      # noqa: E402
from agentflow.store import Store                       # noqa: E402
from agentflow.tools import build_registry              # noqa: E402

PARENT = "t-000001"
BIRTH = "t-000010"
LATER = "t-000020"
OTHER = "t-000030"
SCRIPT = """\
import json
print("REPRO_RESULT: " + json.dumps({"result": "supports", "evidence_kind": "cross_check",
                                     "observations": {"checked": 3}}))
"""
WHY = "这一趟没跑成：脚本在停机开关处被终止，exit_code=None"


def _task(st: Store, task_id: str, role: str, parent: str | None) -> None:
    with st.tx("tasks", actor="test") as tx:
        tx.upsert("tasks", {
            "task_id": task_id, "role": role, "action": "",
            "called_by": "M" if parent is None else "D",
            "parent_task_id": parent, "depth": 1 if parent is None else 2,
            "input_key": task_id, "status": "running", "outcome": None,
            "started_at": S.now_iso(), "ended_at": None, "detail": "跑着",
            "instance": "",
        })


def _ws(tmp_path: pathlib.Path) -> tuple[Store, pathlib.Path]:
    """E1 两趟（BIRTH 出生 / LATER 复用）+ 另一个实例 E2（OTHER 出生）。"""
    root = tmp_path / "ws"
    st = Store(root)
    st.init()
    _task(st, PARENT, "D", None)
    for tid in (BIRTH, LATER, OTHER):
        _task(st, tid, "E", PARENT)
    sec = SEC.Secretary("D", root=st.root, store=st)
    made = sec.roster_add(owner=PARENT, role="E", task_id=BIRTH, brief="第一件活",
                          want_name="E1")
    assert made.get("problem") == "", made
    again = sec.roster_add(owner=PARENT, role="E", task_id=LATER, brief="第二件活",
                           reuse="E1")
    assert str(again.get("name") or "") == "E1", again
    other = sec.roster_add(owner=PARENT, role="E", task_id=OTHER, brief="另一位的活",
                           want_name="E2")
    assert other.get("problem") == "", other
    (root / "code").mkdir(parents=True, exist_ok=True)
    (root / "code" / "probe.py").write_text(SCRIPT, encoding="utf-8", newline="\n")
    return st, root


def _land(st: Store, root: pathlib.Path) -> str:
    """E1 在第二趟落一行自己的实验，返回实验号。"""
    with CON.calling_as(LATER, "E", instance="E1"):
        agent = AgentE(st, workspace_root=root, actor="agent-E-E1",
                       config={"max_downloads_per_request": 1})
        agent.run_experiment("撤自己写的那一行", "KEY-CALLER-OWN-CODE",
                             "code/probe.py")
    return str(st.rows("experiments")[-1]["experiment_id"])


def _row(st: Store, eid: str) -> dict:
    return {str(r.get("experiment_id")): dict(r) for r in st.rows("experiments")}[eid]


def _void(st: Store, root: pathlib.Path, task: str, instance: str, eid: str):
    """经工具面撤一行（与生产同一条路：`calling_as` 挂身份，工具层现算 actor）。"""
    reg = build_registry(store=st, workspace_root=root).registry
    with CON.calling_as(task, "E", instance=instance):
        return reg.call("verify.void_experiment", role="E", experiment_id=eid,
                        why=WHY, reason_code="run_failed")


# ---------------------------------------------------------------- a：正控
def test_a_the_owner_voids_its_own_row_and_the_trail_carries_the_birth_code(
        tmp_path: pathlib.Path) -> None:
    """a：自己写的那一行撤得掉；撤销者的身份格是出生号、记录格是本趟台账号。"""
    st, root = _ws(tmp_path)
    eid = _land(st, root)
    assert _row(st, eid)["owner_instance_code"] == BIRTH, _row(st, eid)

    res = _void(st, root, LATER, "E1", eid)
    assert res.ok, res.error
    row = _row(st, eid)
    assert row["status"] == S.EXPERIMENT_VOIDED, row
    assert row["void_reason_code"] == "run_failed", row
    assert row["voided_by_instance_code"] == BIRTH, row
    assert row["voided_by_task"] == LATER, row
    assert row["voided_by"] == "agent-E-E1", row


# ---------------------------------------------------------------- b：别的实例仍拒
def test_b_another_instance_is_still_refused_as_row_not_yours(
        tmp_path: pathlib.Path) -> None:
    """b：另一个 E 实例来撤 ⇒ 仍 `row_not_yours`；行一格不动（判据不许放宽）。"""
    st, root = _ws(tmp_path)
    eid = _land(st, root)

    res = _void(st, root, OTHER, "E2", eid)
    assert not res.ok, res
    assert "row_not_yours" in str(res.error), res.error
    row = _row(st, eid)
    assert row["status"] == "active", row
    assert row["voided_by"] == "" and row["voided_at"] == "", row


# ---------------------------------------------------------------- c：反真空
def test_c_anti_vacuum_a_task_id_in_the_identity_cell_turns_a_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """c：写侧退回写本趟台账号 ⇒ 同一实例撤自己那一行也变成 `row_not_yours`。"""
    st, root = _ws(tmp_path)
    original = RE._RunExperiment._writer

    def _as_task(self: Any) -> dict[str, str]:
        got = dict(original(self))
        got["code"] = str(got.get("task_id") or "")
        got["instance_code"] = str(got.get("task_id") or "")
        return got

    with monkeypatch.context() as patch:
        patch.setattr(RE._RunExperiment, "_writer", _as_task)
        eid = _land(st, root)
    row = _row(st, eid)
    assert row["owner_instance_code"] == LATER, row      # 写进去的就是台账号
    # 调用者自己的码没有变（仍是出生号）⇒ 拒信点的必须是"行上那一格是台账号"。
    assert ID.absolute_identity(st, "E", task_id=LATER)["code"] == BIRTH

    res = _void(st, root, LATER, "E1", eid)
    assert not res.ok, res
    assert "row_not_yours" in str(res.error), res.error
    assert LATER in str(res.error), res.error
    assert _row(st, eid)["status"] == "active", _row(st, eid)
    with pytest.raises(AssertionError):
        assert _row(st, eid)["status"] == S.EXPERIMENT_VOIDED
