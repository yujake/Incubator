# -*- coding: utf-8 -*-
"""`agent_state` 的 wait_any 判据：行为按 2026-10-29 口径（意图在账上即待机），死代码别回流。

orchestration 审计 #10：实现早已只要 `wait_any.requested` 就判待机（测试
`test_purpose_lands_and_wait_any_is_standby.test_e` 钉着"意图还在、表全到点"仍是待机），
但函数里还留着算完不用的 `still_pending`，以及一条要求"意图在账上且还有表没回来"的
待机分支与"零表 ⇒ 静默"的不可达分支，docstring 也写着旧口径。
"""
from __future__ import annotations

import inspect
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from agentflow import conductor as COND  # noqa: E402


def _wait(*, requested: bool, rows: list[dict]) -> dict:
    return {"checked": True, "rows": rows, "pending_total": len(rows),
            "wait_any_checked": True, "handoff_checked": True,
            "wait_any": {"checked": True, "requested": requested,
                         "wait_id": "wa-000001" if requested else "",
                         "purpose": "等任意计时器返回" if requested else "",
                         "pending": [r.get("id") for r in rows],
                         "pending_total": len(rows)}}


def _row() -> dict:
    return {"task_id": "t-1", "status": "done"}


def test_wait_any_intent_without_timers_is_still_standby() -> None:
    """正控（2026-10-29 口径）：意图还在、而计时器一条都没有 ⇒ 待机，不是静默。"""
    cell = COND.agent_state(
        row=_row(), item=None, wait=_wait(requested=True, rows=[]),
        waiting_for=(), ledger_checked=True, roster_checked=True)
    assert cell["state"] == COND.AGENT_STATE_STANDBY, cell
    assert "等任意计时器" in cell["reason"], cell["reason"]


def test_wait_any_intent_with_a_timer_is_standby_too() -> None:
    cell = COND.agent_state(
        row=_row(), item=None,
        wait=_wait(requested=True, rows=[{"id": "tm-000001", "task_id": "t-1"}]),
        waiting_for=(), ledger_checked=True, roster_checked=True)
    assert cell["state"] == COND.AGENT_STATE_STANDBY, cell


def test_the_dead_still_pending_gate_and_old_branch_are_gone() -> None:
    """反真空：死变量/不可达分支不许回流（回流会让 10-29 口径再次与注释分家）。"""
    src = inspect.getsource(COND.agent_state)
    assert "still_pending" not in src
    assert "要求过等任意计时器返回，而时钟上一条计时器都没有" not in src
