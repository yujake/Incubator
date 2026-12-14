# -*- coding: utf-8 -*-
"""表锁：总预算为主（attempts 不再在预算还有剩时先判死）。

现场（只读副本 temp/lock-budget/，真机 projects/my-research-4）：
t-000713 的 V 任务在 2026-12-14T22:42:27 判死，错误串是
「试了 5 次、共等 50.332 秒（总预算 90.0 秒；位置 store.tx）」；同一份
locktrace.jsonl 里 22:42:27.803 同一线程已经拿到 tasks（等 416ms）。
旧口径把 attempts=5 当硬上限，预算还剩 39.668 秒就把整条任务判死了。

## 判据

| # | 判据 | 这一条测什么 |
|---|---|---|
| ① | 短写者反复持锁 + 读者，预算 90 未用尽 | 读者在 5 次之后仍继续，最终成功 |
| ② | 预算真的用完（同一短写者一直持锁） | 仍判死，错误串给次数、等待、持锁者读数 |
| ③ | 把 attempts 改回硬上限 5、预算仍 90 | ① 的场景必红（反真空） |

耗时不用裸 sleep 造先后（规矩 R5）：持锁与运行时长都是忙等到真的过线。
"""
from __future__ import annotations

import re
import threading
import time

import pytest

from agentflow import locktrace as LT
from agentflow.store import Store, StoreError

#: 短写者每笔事务持锁多久（秒）。
HOLD_S = 0.4
#: 短写者一共跑多久（秒）。
RUN_S = 0.8
#: 读者一次 acquire 的耐心（秒）；比 HOLD_S 短，所以第一轮之后一定会超时。
READER_TIMEOUT_S = 1.0
#: 收窄后的单次等待上限（秒）。
ATTEMPT_CAP_S = 0.02
#: 收窄后的退避（秒）：够让读者多次重试，又不让整条判据变慢。
BACKOFF_BASE_S = 0.002
BACKOFF_CAP_S = 0.008


def _busy_wait(seconds: float) -> None:
    """忙等到真的过线；每圈 sleep(0) 只让出调度权，不按墙钟定时（规矩 R5）。"""
    deadline = time.perf_counter() + float(seconds)
    while time.perf_counter() < deadline:
        time.sleep(0)


class _ShortWriter:
    """一个短写者：反复开 tasks 事务，每笔持锁 HOLD_S。"""

    def __init__(self, store: Store, *, hold_s: float = HOLD_S,
                 run_s: float = RUN_S) -> None:
        self.store = store
        self.hold_s = hold_s
        self.run_s = run_s
        self.started = threading.Event()
        self.stop = threading.Event()
        self.holds = 0
        self.errors: list[str] = []
        self.thread = threading.Thread(target=self._run, name="budget-writer",
                                       daemon=True)

    def _run(self) -> None:
        deadline = time.monotonic() + self.run_s
        while time.monotonic() < deadline and not self.stop.is_set():
            try:
                with self.store.tx("tasks", actor="short-writer", note="短写者") as tx:
                    tx.rows("tasks")
                    self.holds += 1
                    self.started.set()
                    _busy_wait(self.hold_s)
            except Exception as exc:  # noqa: BLE001 - 写者失败要如实带回主线程
                self.errors.append(f"{type(exc).__name__}: {exc}")
                return

    def start(self) -> "_ShortWriter":
        self.thread.start()
        return self

    def stop_and_join(self) -> None:
        self.stop.set()
        self.thread.join(10)


def _pin_small(constants: pytest.MonkeyPatch) -> None:
    """把策略缩到秒级以下（真跑锁竞争，但每次尝试不睡十秒）。"""
    constants.setattr(LT, "ATTEMPT_CAP_S", ATTEMPT_CAP_S, raising=True)
    constants.setattr(LT, "BACKOFF_BASE_S", BACKOFF_BASE_S, raising=True)
    constants.setattr(LT, "BACKOFF_CAP_S", BACKOFF_CAP_S, raising=True)


def _run_reader(store: Store, *, timeout: float = READER_TIMEOUT_S) -> dict:
    """在一条线程里开一次 tasks 事务，把结果或异常带回来。"""
    got: dict = {}

    def _body() -> None:
        started = time.monotonic()
        try:
            with store.tx("tasks", actor="reader", note="读者", timeout=timeout) as tx:
                rows = tx.rows("tasks")
            got["elapsed"] = time.monotonic() - started
            got["rows"] = len(rows)
        except BaseException as exc:  # noqa: BLE001 - 被测异常要带回主线程断言
            got["error"] = exc

    th = threading.Thread(target=_body, name="budget-reader", daemon=True)
    th.start()
    th.join(30)
    got["alive"] = th.is_alive()
    return got


def _writer_then_reader(store: Store) -> dict:
    """起一个短写者，等它真的持上锁之后再起读者。"""
    writer = _ShortWriter(store).start()
    try:
        assert writer.started.wait(10), "短写者没有在 10 秒内持上锁（夹具坏了，不是产品红）"
        got = _run_reader(store)
    finally:
        writer.stop_and_join()
        LT.flush(store)
    got["writer"] = writer
    return got


@pytest.fixture()
def trace_on(store: Store):
    """埋点开着的档（规矩 R9：进/断/出）。"""
    LT.reset(drop_file=True, workspace=store.root)
    LT.set_enabled(True)
    assert LT.enabled() is True, "进的时候没把埋点钉成开 —— 这条判据测的是运气"
    try:
        yield
    finally:
        LT.set_enabled(None)


# ===================================================================== ① 正控
def test_a_reader_keeps_retrying_while_budget_remains(store: Store, trace_on,
                                                      monkeypatch) -> None:
    """① 正控：5 次之后预算还剩很多 ⇒ 读者必须继续并最终成功。

    旧口径把 RETRY_ATTEMPTS=5 当硬上限：读者会在大约 0.12 秒（5 次 ×
    0.02 秒 + 退避）抛出 StoreError，而此时 BUDGET_S=90 几乎没用。
    """
    monkeypatch.setattr(LT, "BUDGET_S", 90.0, raising=True)
    _pin_small(monkeypatch)
    got = _writer_then_reader(store)

    exc = got.get("error")
    assert exc is None, (
        f"预算 90 秒还有剩，读者却在 {got.get('elapsed')} 秒时判死：{exc!r}；"
        f"写者持锁 {got['writer'].holds} 次、自身错误 {got['writer'].errors}")
    assert got["alive"] is False, "读者线程没有在 30 秒内结束"
    reading = LT.reading()["rows"].get("tasks") or {}
    assert int(reading.get("timeouts") or 0) >= 6, (
        "读者没有在第 5 次之后继续："
        f"{reading}（至少该有 6 次超时，证明不是 5 次就收手）")


# ===================================================================== ② 负控
def test_the_reader_still_dies_when_the_budget_really_runs_out(store: Store,
                                                               trace_on,
                                                               monkeypatch) -> None:
    """② 负控：总预算真用完 ⇒ 仍判死，错误串仍给次数/等待/持锁者读数。"""
    monkeypatch.setattr(LT, "BUDGET_S", 0.1, raising=True)
    _pin_small(monkeypatch)
    got = _writer_then_reader(store)
    exc = got.get("error")
    assert isinstance(exc, StoreError), (
        f"预算用完（0.1 秒）仍然成功拿到锁，这不是预算为主：{got!r}")
    message = str(exc)
    assert "试了" in message and "共等" in message, message
    assert "总预算 0.1 秒" in message, message
    assert "本进程内此刻持着它的是" in message, message
    assert "budget-writer" in message, message
    match = re.search(r"共等 ([0-9.]+) 秒", message)
    assert match and float(match.group(1)) >= 0.09, message
    reading = LT.reading()["rows"].get("tasks") or {}
    assert int(reading.get("timeouts") or 0) >= 1, reading


# ===================================================================== ③ 反真空
def test_when_attempts_is_hard_capped_again_the_same_scenario_dies(store: Store,
                                                                   trace_on,
                                                                   monkeypatch) -> None:
    """③ 反真空：把 attempts=5 改回硬上限（预算仍 90）⇒ 同一场景必红。

    这一条证明 ① 的绿来自「预算为主」这一改：旧口径下第 5 次就判死。
    """
    monkeypatch.setattr(LT, "BUDGET_S", 90.0, raising=True)
    monkeypatch.setattr(LT, "RETRY_ATTEMPTS", 5, raising=True)
    monkeypatch.setattr(LT, "ATTEMPTS_AS_HARD_CAP", True, raising=True)
    _pin_small(monkeypatch)
    got = _writer_then_reader(store)
    exc = got.get("error")
    assert isinstance(exc, StoreError), (
        f"改回硬上限 5 之后读者居然成功了（{got!r}）⇒ ① 的绿不是来自预算为主")
    message = str(exc)
    assert "试了 5 次" in message, message
    assert "总预算 90.0 秒" in message, message
    match = re.search(r"共等 ([0-9.]+) 秒", message)
    assert match and float(match.group(1)) < 90.0, (
        f"反真空的前提不成立：判死时预算已经耗尽：{message}")
