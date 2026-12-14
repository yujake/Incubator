# -*- coding: utf-8 -*-
"""表锁：结构埋点 / 退避重试 —— 三条判据（成对，真跑）+ 两个边界。

## 现场（`temp/myres3-failures/REPORT.md` §1，只读取证）

真机 `my-research-3` 的 `t-000263` / `t-000378` 被判死，错误串逐字是
「获取 tasks 的锁超时（30.0s）」。盘上否证了"有谁连续持锁 30 秒"：
两个 30 秒窗口里 `tasks` 行一直在提交（窗口 A 13 次 / 最大间隔 5 秒，
窗口 B 17 次 / 最大间隔 4 秒），整趟只有一个进程。
于是缺的读数是"那两个线程在等谁、等了多久"—— 锁的获取与释放此前一条记录都没有；
而修法的方向是"等一次就把整条任务判死"这件事本身。

## 判据

| # | 判据 | 这一条测什么 |
|---|---|---|
| ① | 短写者高频写 + 一个长读者 ⇒ 读者重试后成功 | 退避重试真的把"一次等锁"从判死降级成重试 |
| ② | 埋点里读得到"谁持锁多久、谁等了多久" | 那个缺失的读数真的落在盘上（不是只在内存里） |
| ③ | 把重试摘掉（次数改回硬上限 1）⇒ ① 必红 | ① 的绿来自重试那一步，不是"锁本来就抢得到" |

判据里的耗时不用裸 `sleep` 造先后（规矩 R5）：写者"持锁一段时间"用
`_busy_wait`（忙等到真的过线），读者"等过"由它自己的读数判。
"""
from __future__ import annotations

import threading
import time

import pytest

from agentflow import locktrace as LT
from agentflow.store import Store, StoreError

#: 写者每笔事务持锁多久（秒）—— 比读者一次 acquire 的耐心长，比它的总预算短。
HOLD_S = 0.35
#: 写者一共跑多久（秒）。
RUN_S = 1.2
#: 读者一次 acquire 最多等多久（秒）。
READER_TIMEOUT_S = 0.2


def _busy_wait(seconds: float) -> None:
    """忙等到真的过线（不睡：`time.sleep` 会早醒，见规矩 R5）。"""
    deadline = time.perf_counter() + float(seconds)
    while time.perf_counter() < deadline:
        pass


class _Writer:
    """一个"短写者"：反复开 `tasks` 的事务、每笔持锁 `hold_s`。"""

    def __init__(self, store: Store, *, hold_s: float = HOLD_S, run_s: float = RUN_S,
                 actor: str = "short-writer") -> None:
        self.store = store
        self.hold_s = hold_s
        self.run_s = run_s
        self.actor = actor
        self.started = threading.Event()
        self.stop = threading.Event()
        self.holds = 0
        self.errors: list[str] = []
        self.thread = threading.Thread(target=self._run, name="short-writer",
                                       daemon=True)

    def _run(self) -> None:
        deadline = time.monotonic() + self.run_s
        while time.monotonic() < deadline and not self.stop.is_set():
            try:
                with self.store.tx("tasks", actor=self.actor, note="短写者：慢写") as tx:
                    tx.rows("tasks")
                    self.holds += 1
                    self.started.set()
                    _busy_wait(self.hold_s)
            except Exception as exc:  # noqa: BLE001 - 写者自己的失败要如实带进读数
                self.errors.append(f"{type(exc).__name__}: {exc}")
                return

    def start(self) -> "_Writer":
        self.thread.start()
        return self


def _reader_once(store: Store, *, timeout: float = READER_TIMEOUT_S) -> dict:
    """一次"长读者"：开一笔 `tasks` 事务读一行；等不到就抛 `StoreError`。"""
    started = time.monotonic()
    with store.tx("tasks", actor="reader", note="长读者", timeout=timeout) as tx:
        rows = tx.rows("tasks")
    return {"elapsed": time.monotonic() - started, "rows": len(rows)}


def _run_reader(store: Store, *, timeout: float = READER_TIMEOUT_S) -> dict:
    """在一条线程里跑一次读者，把结果或异常带回来（线程里抛不会穿透主线程）。"""
    got: dict = {}

    def _body() -> None:
        try:
            got.update(_reader_once(store, timeout=timeout))
        except BaseException as exc:  # noqa: BLE001 - 被测异常要带回主线程断言
            got["error"] = exc

    th = threading.Thread(target=_body, name="reader", daemon=True)
    th.start()
    th.join(30)
    got["alive"] = th.is_alive()
    return got


def _writer_then_reader(store: Store) -> dict:
    """起一个短写者，等它真的持上锁之后再起读者。"""
    writer = _Writer(store).start()
    try:
        assert writer.started.wait(10), "短写者没有在 10 秒内持上锁（夹具坏了，不是产品红）"
        got = _run_reader(store)
    finally:
        writer.stop.set()
        writer.thread.join(10)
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
def test_a_reader_that_retries_survives_short_writers(store: Store, trace_on) -> None:
    """① 正控：短写者高频写（每笔持锁 0.35 秒）+ 一个长读者 ⇒ 读者重试后成功。

    改前红在哪：`tx` 一次 `acquire(timeout=…)` 拿不到就抛 `StoreError`，而
    调用方（`conductor` 开项）把那个异常读成"这条任务做不成"⇒ 整条判死。
    这里读者的第一次 acquire 一定落在写者持锁的那一段里（写者 0.35 秒 / 读者
    一次只等 0.2 秒），所以如果没有重试就必然红（见下一条反真空）。
    """
    got = _writer_then_reader(store)

    assert got.get("error") is None, (
        f"读者重试之后仍然失败：{got.get('error')!r}；写者持锁 "
        f"{got['writer'].holds} 次、自身错误 {got['writer'].errors}")
    assert got["alive"] is False, "读者线程没有在 30 秒内结束"
    assert got["elapsed"] >= READER_TIMEOUT_S * 0.8, (
        f"读者只等了 {got['elapsed']:.3f} 秒就拿到锁 —— 说明它没撞上写者，"
        "这条判据没有测到『重试』那一格")
    reading = LT.reading()["rows"].get("tasks") or {}
    assert int(reading.get("timeouts") or 0) >= 1, (
        f"这一次真的该有失败的 acquire（写者持锁 0.35 秒、读者只等 0.2 秒）：{reading}")
    assert int(reading.get("acquires") or 0) >= 1, reading


# ===================================================================== ② 埋点可读
def test_the_trace_says_who_waited_and_who_held_the_lock(store: Store, trace_on) -> None:
    """② 正控：埋点里读得到"谁持锁多久、谁等了多久"（落盘的那一份，不是内存）。

    真机那两条任务缺的就是这条读数：证据报告 §1.6 的"缺的读数 (a)"逐字写着
    "锁的获取/释放没有埋点"。这里要求三件事同时成立：
    超时那一条有 `waited_ms`，放锁那一条有 `held_ms`，两条都带 actor 与线程名。
    """
    got = _writer_then_reader(store)
    assert got.get("error") is None, (
        f"这一条的前提（读者重试成功）没成立：{got.get('error')!r}")
    records = LT.read_records(store.root)
    assert records, f"埋点文件里一条记录都没有（{store.locks}）"

    timeouts = [r for r in records
                if r.get("event") == "timeout" and r.get("table") == "tasks"]
    assert timeouts, f"没有 tasks 的超时记录：{[r.get('event') for r in records]}"
    one = timeouts[0]
    assert float(one.get("waited_ms") or 0) > 0, one
    assert one.get("actor") == "reader", one
    assert one.get("thread"), one
    assert float(one.get("timeout_s") or 0) > 0, one
    # 第 2 次及以后的尝试会多一条 `attempt` > 1 的记录（重试的痕迹）
    assert any(int(r.get("attempt") or 1) > 1 for r in timeouts), (
        f"没有一条『第 2 次尝试』的记录 ⇒ 重试没有发生：{timeouts}")

    released = [r for r in records
                if r.get("event") == "release" and r.get("table") == "tasks"
                and r.get("actor") == "short-writer"]
    assert released, (
        "没有写者的放锁记录（他每笔持锁 0.35 秒，早该超过 50ms 的落点阈值）："
        f"{[(r.get('event'), r.get('actor'), r.get('held_ms')) for r in records]}")
    assert max(float(r.get("held_ms") or 0) for r in released) >= 100, released

    aggregate = LT.reading()["rows"]["tasks"]
    assert aggregate["timeouts"] >= 1 and aggregate["max_held_ms"] >= 100, aggregate
    assert aggregate["max_wait_ms"] > 0, aggregate


# ===================================================================== ③ 反真空
def test_without_the_retry_the_same_scenario_dies(store: Store, trace_on,
                                                  monkeypatch) -> None:
    """③ 反真空：把重试摘掉（回到"一次 acquire 拿不到就判死"）⇒ ① 必红。

    注入的是旧口径本身：`ATTEMPTS_AS_HARD_CAP = True` 加 `RETRY_ATTEMPTS = 1`
    （次数是硬上限、只试一次、不睡退避）。同一个场景、同一个写者节奏 ——
    读者必须抛 `StoreError`，而且那句错误串要写清
    "试了几次、共等多久、最后是谁在写"（真机那两条只有一句"可能有另一个智能体
    持有该锁"，读账的人照着它去查了一个不存在的对手）。
    """
    monkeypatch.setattr(LT, "ATTEMPTS_AS_HARD_CAP", True, raising=True)
    monkeypatch.setattr(LT, "RETRY_ATTEMPTS", 1, raising=True)
    got = _writer_then_reader(store)

    exc = got.get("error")
    assert isinstance(exc, StoreError), (
        f"摘掉重试之后读者居然成功了（{got}）⇒ ① 的绿不是来自重试，这条正控不成立")
    message = str(exc)
    assert "试了 1 次" in message, message
    assert "共等" in message, message
    assert "本进程内" in message, message


# ===================================================================== 开关与边界
def test_the_trace_can_be_switched_off_and_says_so(store: Store, monkeypatch) -> None:
    """埋点必须可关：关掉之后不落盘、读数如实说"关掉"（不伪装成"没有异常等待"）。"""
    monkeypatch.setenv(LT.ENV_SWITCH, "off")
    LT.reset(drop_file=True, workspace=store.root)
    assert LT.enabled() is False, "环境变量 off 没有把埋点关掉"
    with store.tx("tasks", actor="quiet", note="安静的一笔") as tx:
        tx.rows("tasks")
    LT.flush(store)
    assert LT.read_records(store.root) == [], "关掉之后仍然写了埋点文件"
    reading = LT.reading()
    assert reading["enabled"] is False and reading["rows"] == {}, reading
    assert "关掉" in reading["reason"], reading


def test_the_second_acquire_on_the_same_thread_names_the_reentry(store: Store,
                                                                 trace_on) -> None:
    """同线程对同一张表第二次取锁：立刻报"重入"，不许等满那一次的上限。

    这一档是证据报告 §1.6 里"形态相同、读数相反"的那条假设的处置：真机那两次
    满额 30.0 秒只有同线程重入与真的长持有两种形态能造出来。等下去没有意义
    （等的是自己），所以这里要求它立刻红，并且错误串里出现"重入"。
    """
    started = time.monotonic()
    with pytest.raises(StoreError) as caught:
        with store.tx("tasks", actor="outer", note="外层") as tx:
            tx.rows("tasks")
            with store.tx("tasks", actor="inner", note="内层"):
                pass
    elapsed = time.monotonic() - started
    message = str(caught.value)
    assert "重入" in message, message
    assert elapsed < 5.0, f"同线程重入等了 {elapsed:.3f} 秒才报（应当立刻报）"
    records = LT.read_records(store.root)
    assert any(r.get("event") == "reentrant" for r in records), (
        f"重入没有落进埋点：{[r.get('event') for r in records]}")
