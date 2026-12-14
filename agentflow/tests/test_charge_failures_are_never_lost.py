# -*- coding: utf-8 -*-
"""记账失败不许丢：待补行 / 补齐 / `unbalanced` —— 四条判据（成对，真跑）。

## 现场（`temp/myres3-anomalies/REPORT.md` §1 与 §9，只读取证）

真机 `my-research-3` 有 32 笔 `llm_call`（`$0.056788` / `1,617,937 tokens`）
只在会话流上、账本一行也没有，会话事件里写的是
`ledger.reason="charge_failed"`。捕获那个异常的是 `llmseam._charge_ledger`
的 `except`：它回一句读数就返回，钱只剩在会话流里。
同一趟还有两行（`t-000685` / `t-000686`）账本上有钱、`tasks` 上是 0：
判决是"行上没回写"，所以终态写入也不许把它们盖回 0。

## 判据

| # | 判据 | 这一条测什么 |
|---|---|---|
| ① | 造 `counters` 锁竞争 ⇒ 该笔最终仍进账、`unbalanced == 0` | 锁重试那条路真的把这一笔救了回来（而且没用到待补） |
| ② | 造"直到进程结束都补不上" ⇒ 账本有待补行、`unbalanced > 0` 且点名 | 补不上时不是静默 |
| ③ | 把重试与补写一起摘掉 ⇒ ① 红 | ① 的绿来自这两步，不是"账本来就会记上" |
| ④ | 只摘重试、留着补写 ⇒ 补写把这一笔补回来 | 次选路径（待补行 + 下一次 flush）自己站得住 |
| ⑤ | 终态写入不降两格；终态行按账本补回来 | 两行差的判决与修法 |

规矩 R5：判据里的先后一律用忙等（`_busy_wait`），不用裸 `time.sleep`。
"""
from __future__ import annotations

import threading
import time

import pytest

from agentflow import chargebatch as CB
from agentflow import chargefallback as CF
from agentflow import llmseam as LS
from agentflow import locktrace as LT
from agentflow import modelcost as MC
from agentflow import schema as S
from agentflow import tokenmeter as TM
from agentflow.conductor import Conductor, LocalBackend
from agentflow.store import Store, StoreError

#: 一次 acquire 的上限（秒）：把它压小，才测得到"等不到 ⇒ 退避重试"这一格。
ATTEMPT_CAP_S = 0.05


def _busy_wait(seconds: float) -> None:
    """忙等到真的过线（不睡：`time.sleep` 会早醒，见规矩 R5）。"""
    deadline = time.perf_counter() + float(seconds)
    while time.perf_counter() < deadline:
        pass


class _CounterHolder:
    """一个占住 `tasks` + `counters` 的写者（`tx` 永远会带上 `counters`）。

    它自己决定什么时候放锁：等到埋点里出现"counters 有一次 acquire 超时"才放
    （规矩 R5：先后不靠睡，靠读数）。于是判据里没有"写者恰好还在持锁"这种
    时间假设 —— 被测的那一笔一定撞上过这把锁。
    """

    def __init__(self, store: Store, *, max_hold_s: float = 20.0) -> None:
        self.store = store
        self.max_hold_s = max_hold_s
        self.started = threading.Event()
        self.hit = threading.Event()
        self.errors: list[str] = []
        self.holds = 0
        self.thread = threading.Thread(target=self._run, name="counter-holder",
                                       daemon=True)

    def _timeouts(self) -> int:
        rows = LT.reading().get("rows") or {}
        return int((rows.get("counters") or {}).get("timeouts") or 0)

    def _run(self) -> None:
        try:
            with self.store.tx("tasks", actor="holder", note="占 counters") as tx:
                tx.rows("tasks")
                self.holds += 1
                self.started.set()
                deadline = time.perf_counter() + self.max_hold_s
                while time.perf_counter() < deadline and not self.hit.is_set():
                    if self._timeouts() >= 1:
                        self.hit.set()
                        _busy_wait(0.05)   # 让这一枪的判死落定再放锁
                        break
                    _busy_wait(0.005)
        except Exception as exc:  # noqa: BLE001 - 写者自己的失败要带进读数
            self.errors.append(f"{type(exc).__name__}: {exc}")

    def start(self) -> "_CounterHolder":
        self.thread.start()
        return self

    def finish(self) -> "_CounterHolder":
        self.thread.join(30)
        return self


def _seed_running_task(store: Store, task_id: str = "t-000001") -> None:
    """造一行 running 的 `tasks`（`_sync_task_usage` 要它才回写）。"""
    row = S.Task(task_id=task_id, role="E", action="run_experiment", called_by="judge",
                 parent_task_id=None, depth=1, input_key=f"charge-{task_id}",
                 status="running", outcome=None, refusal_reason=None, instance="",
                 detail="还没跑完", error=None, started_at=S.now_iso(), ended_at=None,
                 tokens=0, usd=0.0, artifacts=[], inputs=[])
    with store.tx("tasks", actor="judge", note="running 行") as tx:
        tx.upsert("tasks", row.to_dict(), note="running 行")


def _seam(store: Store) -> LS.LlmSeam:
    """一条接着账本的模型缝（判据直接调它的 `_charge_ledger`）。"""
    return LS.LlmSeam(role="E", session_root=store.root, gateway=None,
                      meter=TM.TokenMeter(store), sid="judge")


def _call(usd: float = 0.001, tokens_in: int = 100, tokens_out: int = 10) -> LS.SeamCall:
    """一次"模型真的回了话"的调用（`ok=True`，不是调用失败）。"""
    return LS.SeamCall(ok=True, tokens_in=tokens_in, tokens_out=tokens_out, usd=usd)


def _task(store: Store, task_id: str = "t-000001") -> dict:
    for row in store.rows("tasks"):
        if str(row.get("task_id")) == task_id:
            return row
    raise AssertionError(f"tasks 里没有 {task_id}")


@pytest.fixture()
def trace_on(store: Store):
    """埋点开着的档（规矩 R9：进 / 断 / 出）。"""
    LT.reset(drop_file=True, workspace=store.root)
    LT.set_enabled(True)
    assert LT.enabled() is True, "进的时候没把埋点钉成开 —— 这条判据测的是运气"
    try:
        yield
    finally:
        LT.set_enabled(None)
        LT.reset()


# ===================================================================== ① 正控
def test_a_locked_counter_ends_with_the_charge_in_the_ledger(store: Store,
                                                             trace_on,
                                                             monkeypatch) -> None:
    """① 正控：造 `counters` 锁竞争 ⇒ 该笔最终仍进账，`unbalanced == 0`。

    改前红在哪：`tx` 一次 `acquire(timeout=30)` 拿不到就抛，而
    `llmseam._charge_ledger` 接住之后只回一句 `charge_failed` ⇒ 这一笔钱
    只剩会话流上的读数（真机那 32 笔）。这里把一次 acquire 的上限压到 50ms、
    写者每笔持锁 0.3 秒 ⇒ 第一枪必失败，只有"退避重试"能把它救回来。
    """
    _seed_running_task(store)
    monkeypatch.setattr(LT, "ATTEMPT_CAP_S", ATTEMPT_CAP_S, raising=True)
    # 让这一笔走"攒批"那一支：它于是只声明 usage_ledger + counters，
    # 被判死的那把锁就正好是 counters（真机那 32 笔里有 13 笔是这个串）。
    assert CB.defer_now(store) is False, "夹具坏了：这一笔本该立刻写（攒批还没起窗口）"
    holder = _CounterHolder(store).start()
    try:
        assert holder.started.wait(10), "写者没有在 10 秒内持上锁（夹具坏了，不是产品红）"
        ledger = _seam(store)._charge_ledger(_call(), task_id="t-000001")
    finally:
        holder.finish()

    assert holder.errors == [], f"写者自己失败了（夹具坏了，不是产品红）：{holder.errors}"
    assert holder.hit.is_set(), (
        "这一笔根本没撞上 counters 的锁 ⇒ 判据没测到『重试』那一格")
    assert ledger["reason"] == "charged", (
        f"撞锁之后这一笔没进账本：{ledger}；写者持锁 {holder.holds} 次、"
        f"自身错误 {holder.errors}")
    assert ledger["charged"] is True, ledger
    reading = MC.reconcile_usage(store)
    assert reading["ledger_usd"] == pytest.approx(0.001, abs=1e-9), reading["ledger_usd"]
    assert reading["unbalanced"] == 0, f"钱进了账，读数却说不平：{reading}"
    assert reading["unbalanced_items"] == [], reading["unbalanced_items"]
    assert CF.pending_entries(store) == [], (
        "这一笔是重试救回来的，不该留下待补条目："
        f"{CF.pending_entries(store)}")
    # 真的撞过锁（否则这一条没测到"重试"那一格）
    counters = (LT.reading()["rows"].get("counters") or {})
    assert int(counters.get("timeouts") or 0) >= 1, (
        f"这一次没有撞上 counters 的锁 ⇒ 判据没测到重试：{counters}")


# ===================================================================== ② 正控（补不上）
def test_when_the_backfill_never_succeeds_the_reading_names_it(store: Store,
                                                               monkeypatch) -> None:
    """② 正控：造"直到进程结束都补不上" ⇒ 账本有待补行 + `unbalanced > 0` 且点名。

    两段注入：入账那一枪必失败（模拟 90 秒重试也用尽）；补齐那一枪也必失败
    （模拟 `tasks` 的锁一直被占着到进程结束）。要求三件事同时成立：
    账本里有一行带 `pending_writeback` 记号、`unbalanced > 0`、点名点到这一行。
    """
    _seed_running_task(store)

    def _charge_never(self, charge, *, idem_key, now=None):
        raise StoreError("获取 counters 的锁超时（30.0s）—— 判据注入：重试也用尽")

    def _writeback_never(*args, **kwargs):
        raise StoreError("获取 tasks 的锁超时（30.0s）—— 判据注入：直到进程结束")

    monkeypatch.setattr(TM.TokenMeter, "charge_once", _charge_never, raising=True)
    monkeypatch.setattr(CB, "writeback_now", _writeback_never, raising=True)

    ledger = _seam(store)._charge_ledger(_call(), task_id="t-000001")
    assert ledger["reason"] == "charge_pending", ledger
    assert ledger["pending_in_ledger"] is True, (
        f"待补没有落成账本行：{ledger}")

    reading = MC.reconcile_usage(store)
    marks = reading["pending_marks"]
    assert marks["rows"] == 1, f"账本里没有带 pending_writeback 记号的行：{marks}"
    assert marks["usd"] == pytest.approx(0.001, abs=1e-9), marks
    assert reading["unbalanced"] > 0, f"补不上时读数居然说平：{reading}"
    named = [x for x in reading["unbalanced_items"] if x.get("task_id") == "t-000001"]
    assert named, f"`unbalanced` 非零却没有点名：{reading['unbalanced_items']}"
    assert named[0]["kind"] == "writeback_pending", named[0]
    assert named[0]["usage_ids"] == [marks["items"][0]["usage_id"]], named[0]
    assert CF.pending_entries(store), "账外日志也丢了这一条（应当留着等下一次 flush）"


# ===================================================================== ③ 反真空
def test_without_the_retry_and_the_fallback_the_money_is_gone(store: Store,
                                                              trace_on,
                                                              monkeypatch) -> None:
    """③ 反真空：把重试与补写一起摘掉（回到丢账）⇒ ① 必红。

    注入的是改前的两档：`RETRY_ATTEMPTS=1`（一次等不到就判死）+
    `record_pending` 退化成"什么都没做"。同一个场景、同一个写者节奏 ——
    这一笔必须不在账本里，而且 `unbalanced` 是 0（这正是最坏的形态：
    钱丢了而读数说平）。① 的三个断言在这里逐条是反的。
    """
    _seed_running_task(store)
    monkeypatch.setattr(LT, "ATTEMPT_CAP_S", ATTEMPT_CAP_S, raising=True)
    # 2026-12-14：`attempts` 已不再是硬上限（预算优先）——要真的"摘掉重试"，必须同时把硬上限打开。
    monkeypatch.setattr(LT, "ATTEMPTS_AS_HARD_CAP", True, raising=True)
    monkeypatch.setattr(LT, "RETRY_ATTEMPTS", 1, raising=True)
    monkeypatch.setattr(CF, "record_pending",
                        lambda *a, **k: {"pending_id": "", "journaled": False,
                                         "promoted": False, "in_ledger": False,
                                         "usage_id": "", "reason": "反真空：待补被摘掉"},
                        raising=True)
    CB.defer_now(store)   # 同上：让这一笔只声明 usage_ledger + counters
    holder = _CounterHolder(store).start()
    try:
        assert holder.started.wait(10), "写者没有在 10 秒内持上锁（夹具坏了，不是产品红）"
        ledger = _seam(store)._charge_ledger(_call(), task_id="t-000001")
    finally:
        holder.finish()

    assert holder.errors == [], f"写者自己失败了（夹具坏了，不是产品红）：{holder.errors}"
    assert holder.hit.is_set(), "这一笔根本没撞上 counters 的锁 ⇒ 反真空没有测到它该测的东西"
    assert ledger["reason"] == "charge_lost", (
        f"摘掉重试与补写之后这一笔居然还有归宿（{ledger}）⇒ ① 的绿不是来自这两步")
    reading = MC.reconcile_usage(store)
    assert reading["ledger_usd"] == 0.0, (
        f"这一笔居然进了账：{reading['ledger_usd']}")
    assert reading["unbalanced"] == 0, (
        "反真空要求的是改前那个最坏形态：钱丢了、读数说平（"
        f"{reading['unbalanced']}）")


# ===================================================================== ④ 次选路径
def test_the_pending_row_alone_brings_the_charge_back(store: Store, trace_on,
                                                      monkeypatch) -> None:
    """④ 次选：只摘重试、留着补写 ⇒ 待补行 + 下一次 flush 把这一笔补回来。"""
    _seed_running_task(store)
    monkeypatch.setattr(LT, "ATTEMPT_CAP_S", ATTEMPT_CAP_S, raising=True)
    # 2026-12-14：`attempts` 已不再是硬上限（预算优先）——要真的"摘掉重试"，必须同时把硬上限打开。
    monkeypatch.setattr(LT, "ATTEMPTS_AS_HARD_CAP", True, raising=True)
    monkeypatch.setattr(LT, "RETRY_ATTEMPTS", 1, raising=True)
    CB.defer_now(store)   # 同上：让这一笔只声明 usage_ledger + counters
    holder = _CounterHolder(store).start()
    try:
        assert holder.started.wait(10), "写者没有在 10 秒内持上锁（夹具坏了，不是产品红）"
        ledger = _seam(store)._charge_ledger(_call(), task_id="t-000001")
    finally:
        holder.finish()

    assert holder.errors == [], f"写者自己失败了（夹具坏了，不是产品红）：{holder.errors}"
    assert holder.hit.is_set(), "这一笔根本没撞上 counters 的锁 ⇒ 判据没测到它该测的东西"
    assert ledger["reason"] == "charge_pending", (
        f"只摘重试时应当落待补（而不是丢账）：{ledger}")
    # 锁放开之后的一次读 = 下一次 flush（`flush_pending` 的观察点）
    reading = MC.reconcile_usage(store)
    assert reading["ledger_usd"] == pytest.approx(0.001, abs=1e-9), reading["ledger_usd"]
    assert reading["unbalanced"] == 0, reading
    assert _task(store)["usd"] == pytest.approx(0.001, abs=1e-9), _task(store)
    assert CF.pending_entries(store) == [], CF.pending_entries(store)


# ===================================================================== ⑤ 两行差
def test_the_terminal_write_keeps_the_ledger_totals_and_repairs_a_stale_row(
        tmp_path, monkeypatch) -> None:
    """⑤ 终态写入不许把账本派生的两格降下去；终态行按账本补回来。

    现场判决（`temp/myres3-anomalies/REPORT.md` §1）：`t-000685`/`t-000686`
    是"行上 tokens/usd 没回写"，不是"账上多记" —— 两条 `finish` 事件
    用调用方声明的 0 把两格盖了回去，而随后的回写没有再跑。
    """
    monkeypatch.setenv(CB.ENV_MERGE, "off")   # 这一条判的是终态那一笔，不测攒批
    ws = tmp_path / "ws"
    st = Store(ws)
    st.init()
    _seed_running_task(st)
    TM.TokenMeter(st).charge(TM.Charge(role="E", scope="reason", tokens_in=200,
                                       tokens_out=20, usd=0.002, attempts=1,
                                       task_id="t-000001", note="判据：两笔调用"))
    before = _task(st)
    assert before["tokens"] == 220 and before["usd"] == pytest.approx(0.002), before

    cond = Conductor(st, policy=None, backend=LocalBackend({}))
    # 调用方声明 0（真机那两条就是这样）：终态写入不许把账本派生值盖掉。
    cond.finish("t-000001", status="done", outcome="ok", detail="判据：落终态")
    after = _task(st)
    assert after["status"] == "done", after
    assert after["tokens"] == 220 and after["usd"] == pytest.approx(0.002), (
        f"终态写入把账本派生的两格盖掉了：{after}")
    assert after["runs"][-1]["tokens"] == 220, (
        f"收口那一段的读数被写成 0：{after['runs'][-1]}")

    # 造改前那一笔：终态行被直接写成 0 之后，终态观察点要能按账本补回来。
    with st.tx("tasks", actor="judge", note="judge:clobber") as tx:
        stale = tx.find("tasks", task_id="t-000001")
        stale["tokens"] = 0
        stale["usd"] = 0.0
        tx.upsert("tasks", stale, note="judge:clobber")
    assert _task(st)["tokens"] == 0, "夹具坏了：这一行没被写成 0"
    got = CB.observe_terminal(st, "t-000001", role="E")
    assert got.get("written") is True, got
    fixed = _task(st)
    assert fixed["tokens"] == 220 and fixed["usd"] == pytest.approx(0.002), fixed
    reading = MC.reconcile_usage(st)
    assert reading["unbalanced"] == 0 and reading["equal"] is True, reading
