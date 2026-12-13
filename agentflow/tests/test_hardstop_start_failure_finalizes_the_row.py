# -*- coding: utf-8 -*-
"""硬断点①：起线程抛异常时，留下的是终态行与归还的占位，不是永久 running。

## 这一份钉的是哪一件事

`summon_begin` 在写 `running` 行（[5]）与把占位放进 `self._running` 之后，
`start_summon` 直接 `th.start()`。`Thread.start()` 抛（线程资源耗尽）时改前没有
任何分支收尾：行永久 `running`，并发占位永不归还（`discard` 只在 `summon_run`
的 finally 里），而子行没有自动清扫者。2026-12-11 审计 §5-1。

修法：`start_summon` 用 try / finally 包住 `start()`；异常经句柄的兜底终态写手
（`Conductor._fail_row_of_handle`）把行写成 failed，finally 无论如何归还占位，
日志留一条原话。

## 两条判据

- a 正控：起线程抛 ⇒ 行是 `failed/failed`、`task_id` 不在 `_running`、
  `terminal_reading.start_failed` 为真、`result()` 是 failed。
- b 反真空：把兜底写手换成"什么都不写"的同形函数 ⇒ 同一现场行留在 `running`
  （证明 a 真的在读那个写手；占位仍归还 —— 那是 finally 的事，与写手无关）。

## 边界

tmp 工作区、零真实线程、零模型调用；`Thread.start` 由 pytest 的 monkeypatch
钉成抛异常并在用例结束时还原。
"""
from __future__ import annotations

import pathlib
import threading

import pytest

from agentflow.conductor import Conductor
from agentflow.policy import Policy
from agentflow.store import Store


def _env(tmp_path: pathlib.Path) -> tuple[Store, Conductor, str]:
    ws = tmp_path / "ws"
    st = Store(ws)
    st.init()
    cond = Conductor(st, policy=Policy())
    parent = str(cond.open_top_level_run("M", "硬断点①：起线程失败"))
    return st, cond, parent


def _boom(self: threading.Thread) -> None:
    raise RuntimeError("起不了新线程（判据替身）")


def test_a_thread_start_failure_finalizes_the_row_and_releases_the_slot(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """a 正控：起线程抛 ⇒ 无永久 running、占位归还、读数与结果都是 failed。"""
    _st, cond, parent = _env(tmp_path)
    monkeypatch.setattr(threading.Thread, "start", _boom)
    handle = cond.summon_preemptible("C", "", {"task": "长活"}, by="M",
                                     parent_task_id=parent, input_key="hs1")
    tid = str(handle.task_id or "")
    assert tid, handle.describe()
    row = dict(cond._task(tid) or {})
    # 一、行落了终态，且失败原因带得起线程的原话。
    assert str(row.get("status")) == "failed", row
    assert str(row.get("outcome")) == "failed", row
    assert "起不了新线程" in str(row.get("error") or ""), row
    assert str(row.get("ended_at") or ""), row
    # 二、并发占位归还（不在 `_running` 里）。
    assert tid not in set(cond._running), sorted(cond._running)
    # 三、句柄落定，且留痕读数点名"起线程失败"。
    assert handle.done() is True, handle.describe()
    assert handle.terminal_reading.get("start_failed") is True, handle.terminal_reading
    assert handle.terminal_reading.get("written") is True, handle.terminal_reading
    result = handle.result()
    assert result.status == "failed" and result.outcome == "failed", result.to_dict()


def test_b_without_the_terminal_writer_the_row_stays_running(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """b 反真空：兜底写手被换成空实现 ⇒ 同一现场行留在 running（a 不是空跑）。"""
    _st, cond, parent = _env(tmp_path)

    def _no_writer(self: Conductor, handle: object,
                   error: BaseException) -> dict[str, object]:
        return {"written": False, "outcome": "", "reason": "判据：把写手打桩成空"}

    monkeypatch.setattr(Conductor, "_fail_row_of_handle", _no_writer)
    monkeypatch.setattr(threading.Thread, "start", _boom)
    handle = cond.summon_preemptible("C", "", {"task": "长活"}, by="M",
                                     parent_task_id=parent, input_key="hs1b")
    tid = str(handle.task_id or "")
    row = dict(cond._task(tid) or {})
    # 这一档要红：行仍是 running（没有写手），占位仍归还（finally 的值）。
    assert str(row.get("status")) == "running", row
    assert handle.terminal_reading.get("written") is False, handle.terminal_reading
    assert tid not in set(cond._running), sorted(cond._running)
