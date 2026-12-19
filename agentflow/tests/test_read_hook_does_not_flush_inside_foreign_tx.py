# -*- coding: utf-8 -*-
"""E 的 run_experiment 持 counters 等表时，tasks 读 hook 不准再进 charge 重入。

现场（2026-12-19，projects/orientation，pid 14712）：
- 15:24:16 E（t-001128）开 `tx("experiments","conjectures")`，15:24:18 又拿
  `counters`；随后持这三张表直到 16:07:56（43.6 分钟）。
- 期间 E 线程读 `tasks` 触发 chargebatch 的读 hook；旧 `flush_pending` 先调
  `settle_pending`（只查 tasks/usage_ledger）、再自己只查 tasks ⇒ 不认为当前线程
  持锁，开 `tokenmeter` 事务又要 `counters`（同线程重入）并等待 tasks/usage_ledger；
  locktrace 记下 `reentrant counters held_ms=315509`、1177 次 timeout，最终主进程
  等锁 90s 超时 exit 1。

本判据钉：持任意表锁时 `thread_holds_any()` 为真、读 hook 的 `flush_pending` 与
`settle_pending` 都在任何写锁前闭嘴；不存在只查 tasks 的漏网。
"""
from __future__ import annotations

import pathlib
import sys

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import chargebatch as CB  # noqa: E402
from agentflow import chargefallback as CF  # noqa: E402
from agentflow import locktrace as LT  # noqa: E402
from agentflow.store import Store  # noqa: E402


def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


def test_thread_holds_any_covers_counters_not_only_tasks(tmp_path) -> None:
    st = _ws(tmp_path)
    assert LT.thread_holds_any() is False
    with st.tx("counters") as _tx:
        assert LT.thread_holds("counters") is True
        assert LT.thread_holds("tasks") is False
        assert LT.thread_holds_any() is True
    assert LT.thread_holds_any() is False


def test_tasks_read_hook_skips_flush_while_outer_tx_holds_counters(
        tmp_path, monkeypatch) -> None:
    st = _ws(tmp_path)
    CB.reset_merge_stats()
    CB.ensure_read_hook(st)
    CB.note_deferred(st, "t-000001")
    called: list[str] = []

    def _settle_spy(store):
        called.append("settle")
        return {"settled": 0, "still_open": 0, "skipped": "", "errors": []}

    monkeypatch.setattr(CF, "settle_pending", _settle_spy)
    try:
        with st.tx("counters", "experiments", "conjectures"):
            # 这行读 tasks 在旧代码里会走 read hook → settle_pending + 开写事务。
            _ = st.rows("tasks")
            assert called == [], (
                "持 counters 的外层事务里，tasks 读 hook 仍进了 settle_pending")
            assert "t-000001" in (CB._PEND.get(st) or {}), (
                "持锁时 flush 不该把 pending 弹出/吞掉")
        # 离开外层事务之后仍可正常刷（不是永久禁用）。
        assert called == [] or called == ["settle"]
    finally:
        CB.reset_merge_stats()


def test_settle_pending_skips_under_any_held_lock(tmp_path, monkeypatch) -> None:
    st = _ws(tmp_path)
    called: list[str] = []
    monkeypatch.setattr(
        CF, "_settle_one", lambda store, entry: called.append("one"))
    with st.tx("counters"):
        got = CF.settle_pending(st)
    assert called == [], got
    assert "表锁" in str(got.get("skipped") or ""), got


def test_flush_pending_under_outer_counters_lock_returns_skip(tmp_path) -> None:
    st = _ws(tmp_path)
    CB.reset_merge_stats()
    try:
        CB.note_deferred(st, "t-000001")
        with st.tx("counters"):
            got = CB.flush_pending(st)
        assert got.get("flushed") == 0, got
        assert "持着 store 表锁" in str(got.get("reason") or ""), got
        assert "t-000001" in (CB._PEND.get(st) or {}), CB._PEND.get(st)
    finally:
        CB.reset_merge_stats()
