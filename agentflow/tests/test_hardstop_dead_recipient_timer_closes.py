# -*- coding: utf-8 -*-
"""硬断点⑤：收件人已死 / 不存在时，等它的 `task:` 计时器按 target_closed 收口。

## 这一份钉的是哪一件事

`_deferred_to_its_owner` 对 `task:` 计时器一律"留给收件人自己那一拍"；收件人
（等待的父）进程没了、行已收成终态或已销号时，那一拍永远不会来，别的循环推时钟
只会继续 deferred，pending 永久挂着。2026-12-11 审计 §5-7。

修法两半：
- `_deferred_to_its_owner` 先读收件人那一行的三态；closed（含"台账里没有这一行"）
  ⇒ 不再推迟，交给到点动作；
- `clock_tools._deliver_due` 在解析收件人之前判 closed / retired ⇒ 返回
  `triggered_by=target_closed`，不开板项、不记唤醒，计时器照常 fired。

## 两条判据

- a 正控：收件人已收工 ⇒ 到点那一拍 `state=fired` / `triggered_by=target_closed`，
  没有 `clock:<timer_id>` 板项。
- b 反真空：收件人还在跑、而这条表是别的循环替它推的 ⇒ 计时器保持 pending
  （`deferred` 读数在），证明 a 不是"所有 task: 表都直接投"。

边界：tmp 工作区、真 `_deliver_due`、真 `target_state` 探针，零模型调用；
时间先后用忙等真的过线（R5），不拿小睡当准时。
"""
from __future__ import annotations

import pathlib
import time
from typing import Any

import pytest

from agentflow import clock as C
from agentflow.conductor import Conductor, calling_as
from agentflow.policy import Policy
from agentflow.store import Store
from agentflow.tools import clock_tools as CT


@pytest.fixture()
def clock_io():
    """把到点动作与"等谁"读口接到真实现上，退出时还原（R9 的进出两件事）。"""
    C.reset()
    prev_due = C.set_due_handler(CT._deliver_due)
    prev_probe = C.set_target_probe(CT._target_probe)
    try:
        yield
    finally:
        C.set_due_handler(prev_due)
        C.set_target_probe(prev_probe)
        C.reset()


def _env(tmp_path: pathlib.Path) -> tuple[Store, Conductor, pathlib.Path]:
    ws = tmp_path / "ws"
    st = Store(ws)
    st.init()
    cond = Conductor(st, policy=Policy())
    CT.bind_workspace(ws, st, cond)
    return st, cond, ws


def _past_cap(seconds: float = 0.03) -> None:
    """忙等到真的过线（R5：不许拿 `sleep(小数字)` 当"会准时发生"）。"""
    deadline = time.monotonic() + float(seconds)
    while time.monotonic() < deadline:
        pass


def _board_rows(st: Store, timer_id: str) -> list[dict[str, Any]]:
    return [dict(r) for r in st.rows("tasks")
            if str(r.get("input_key") or "") == f"clock:{timer_id}"]


def test_a_a_dead_recipients_timer_closes_as_target_closed(
        tmp_path: pathlib.Path, clock_io: None) -> None:
    """a 正控：收件人已收工 ⇒ 到点计时器 fired + target_closed + 无板项。"""
    st, cond, ws = _env(tmp_path)
    kid = str(cond.open_top_level_run("C", "被等的子"))
    dead = str(cond.open_top_level_run("M", "已收工的父"))
    cond.finish(dead, status="done", outcome="ok", detail="收工（判据夹具）")
    other = str(cond.open_top_level_run("D", "另一个推钟的人"))
    timer = C.start_timer(ws, reason="等子交差", wait_for=f"task:{kid}",
                          max_wait_sec=0.001, task_id=dead, role="M")
    _past_cap()
    with calling_as(other, "M"):
        report = C.fire_due(ws)
    got = C.book(ws).get(timer.timer_id)
    assert got is not None, "计时器不见了"
    assert str(got.state) == "fired", (got.state, report)
    assert str(got.triggered_by) == "target_closed", got.triggered_by
    assert "target_closed" in str(got.note or ""), got.note
    assert _board_rows(st, timer.timer_id) == [], _board_rows(st, timer.timer_id)


def test_b_a_live_recipients_timer_stays_deferred(
        tmp_path: pathlib.Path, clock_io: None) -> None:
    """b 反真空：收件人还在跑 ⇒ 别的循环推的到点项保持 pending（留给它自己那一拍）。"""
    _st, cond, ws = _env(tmp_path)
    kid = str(cond.open_top_level_run("C", "被等的子"))
    live = str(cond.open_top_level_run("M", "还在跑的父"))
    other = str(cond.open_top_level_run("D", "另一个推钟的人"))
    timer = C.start_timer(ws, reason="等子交差", wait_for=f"task:{kid}",
                          max_wait_sec=0.001, task_id=live, role="M")
    _past_cap()
    with calling_as(other, "M"):
        report = C.fire_due(ws)
    got = C.book(ws).get(timer.timer_id)
    assert got is not None and str(got.state) == "pending", (
        got.state if got is not None else "计时器不见了", report)
    deferred = [str(x.get("timer_id") or "") for x in report.get("deferred") or ()]
    assert timer.timer_id in deferred, report
