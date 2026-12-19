"""表锁取用的埋点与退避重试：谁、等了多久、持有多久、写哪张表。

## 为什么有这个模块

真机 `projects/my-research-3` 的两条任务（`t-000263` / `t-000378`）被判死，错误串
逐字是「获取 tasks 的锁超时（30.0s）」。取证报告（`temp/myres3-failures/REPORT.md` §1）
在盘上否证了"有人连续持锁 30 秒"（两个窗口里 `tasks` 行 1–5 秒一次持续提交，整趟只有
一个进程）。于是最缺的一条读数是：那两个线程在锁反复空闲的情况下等的是谁、等了多久。
锁的获取与释放此前一条记录都没有 —— 这份模块就是那条记录，外加"等一次就判死"
改成有界退避重试的那一层。

## 落点

`<工作区>/data/.locks/locktrace.jsonl`（append-only，一行一条 JSON）。不落
`out/clock/`：那是五个固定文件的 A 类格，多一个名字就被命名规范判成"没有归属"；
而 `data/.locks` 在 `wellformed/naming.py` 里整条放行，锁文件本来也住这里。

## 记什么、不记什么（这是"不许显著拖慢"的那一半）

- 每一次取锁/放锁都进进程内聚合（次数、等待合计/最大、持有合计/最大、超时、重入）；
- 只有"值得看"的单条才落盘：等锁超过 `SLOW_WAIT_MS`、持锁超过 `SLOW_HOLD_MS`、
  超时、同线程重入、以及显式 `flush()` 时的汇总行 —— 普通的一笔事务不留行；
- `AGENTFLOW_LOCK_TRACE=full` 把所有单条都记下来（诊断用，别长期开）。

## 开关

`settings.lock_trace_enabled()`（梯子：环境变量 `AGENTFLOW_LOCK_TRACE` > 设置文件
`lock.trace` > 缺省开）。关掉之后连聚合都不做，`reading()` 如实报 `enabled=False`，
不会假装"没有异常等待"。

## 重试策略（`policy()`，判据可以 monkeypatch 这几个模块常量）

| 键 | 缺省 | 含义 |
|---|---|---|
| 尝试次数 | 5 | 预算关掉时的次数上限（含第一次）；`ATTEMPTS_AS_HARD_CAP=True` 时才是压过预算的硬上限 |
| 单次上限 | 10.0 秒 | 每次 `acquire` 自己最多等多久（再被 `tx` 的 `timeout` 与剩余预算夹住） |
| 退避基数 | 0.1 秒 | 第 k 次退避 = `基底 * 2**k`，夹在 `上限` 之内，再乘 0.5–1.5 的抖动 |
| 退避上限 | 4.0 秒 | 单次退避的天花板 |
| 总预算 | 90.0 秒 | 一张表累计等待的上界；超了就判死（不是"再多睡一觉"） |

退避走 `clock.await_io`（`kind="lock_retry"`）；框架内部的每一次等待都要进主时钟那本账（`out/clock/waits.json`），这里没有例外。
"""

from __future__ import annotations

import atexit
import json
import os
import random
import threading
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from filelock import Timeout

#: 开关的环境变量名（见模块头"开关"一节）。
ENV_SWITCH = "AGENTFLOW_LOCK_TRACE"

#: 落盘文件名（放在 `<工作区>/data/.locks/` 下，与锁文件同目录）。
TRACE_NAME = "locktrace.jsonl"

#: 关掉的取值。空串按"没设"处理（缺省开）。
_OFF_VALUES: frozenset[str] = frozenset({"0", "false", "off", "no", "none"})

#: 记全部单条的模式值。
_FULL_VALUE = "full"

#: 进程内强制开关（`None` = 按环境变量/设置文件判；判据用它钉"进/断/出"）。
_FORCE: bool | None = None

#: 设置文件那一档解析一次的结果：`(开着, 来源)`。热路径上不许每次读盘。
_RESOLVED: tuple[bool, str] | None = None

#: 单条落盘的两个阈值（毫秒）：低于它们的事件只进聚合。
SLOW_WAIT_MS = 5.0
SLOW_HOLD_MS = 50.0

#: 进程内保留的最近单条上限（`reading()` 读它；落盘的另算）。
KEEP_LAST = 500

#: 攒够多少条、隔多久落一次盘。
FLUSH_EVERY_RECORDS = 32
FLUSH_EVERY_S = 2.0

# ---- 重试策略（模块常量：每次取锁现读，判据可 monkeypatch） ----

#: 预算关掉/旧口径下最多试几次（含第一次）。
RETRY_ATTEMPTS = 5
#: True = 旧口径（attempts 到上限就判死，不看预算）；缺省 False = 总预算为主。
ATTEMPTS_AS_HARD_CAP = False
#: 单次 `acquire` 的等待上限（秒）。再被 `tx(timeout=...)` 与剩余预算夹住。
ATTEMPT_CAP_S = 10.0
#: 第一次退避的秒数（之后翻倍）。
BACKOFF_BASE_S = 0.1
#: 单次退避的上限（秒）。
BACKOFF_CAP_S = 4.0
#: 一张表累计等待的上界（秒）；超过就判死。
BUDGET_S = 90.0
#: 抖动的下界（实际退避 = 上限 * [JITTER_LOW, JITTER_HIGH]）。
JITTER_LOW = 0.5
JITTER_HIGH = 1.5


class LockAcquireFailed(Exception):
    """一张表的锁在策略用尽后仍然拿不到（`store.tx` 把它翻成 `StoreError`）。

    字段就是判死时要写进错误串的那几个数：试了几次、一共等了多久、每等多久、
    本进程内此刻谁持着、上一次是谁放的、是不是同线程重入。
    """

    def __init__(self, table: str, *, attempts: int, waited_s: float,
                 waits: list[float], timeout_s: float, budget_s: float,
                 holders: list[dict], last_writer: dict | None,
                 reentrant: bool = False, where: str = "") -> None:
        self.table = table
        self.attempts = int(attempts)
        self.waited_s = float(waited_s)
        self.waits = list(waits)
        self.timeout_s = float(timeout_s)
        self.budget_s = float(budget_s)
        self.holders = list(holders)
        self.last_writer = last_writer
        self.reentrant = bool(reentrant)
        self.where = str(where)
        super().__init__(f"{table}: 试了 {self.attempts} 次、共等 {self.waited_s:.3f} 秒")


class LockReentrant(LockAcquireFailed):
    """同一线程对同一张表第二次取锁（`filelock` 会等满 timeout 然后判死）。

    这一档单独一个类型：它不是"别人占着"，而是"我自己占着、又来要"。
    判死的错误串必须把这件事说成重入，否则读账的人会照着"另一个智能体持锁"
    去查一个不存在的对手（真机那两条错误串正是这样误导的）。
    """


# ---- 进程内状态 -------------------------------------------------------------

_LOCK = threading.Lock()

#: 每张表的聚合读数。键 = 表名；值见 `_blank_row`。
_AGG: dict[str, dict[str, Any]] = {}

#: 线程 -> {表名: 持有记录}。重入判据与"此刻谁持着"都读它。
_HELD: dict[int, dict[str, dict[str, Any]]] = {}

#: 每张表最近一次"放锁"的记录（`last_writer` 读它）。
_LAST_WRITER: dict[str, dict[str, Any]] = {}

#: 值得看的那部分单条（进程内环形，最新的在末尾）。
_LAST: list[dict[str, Any]] = []

#: 待落盘的单条。
_PENDING: list[dict[str, Any]] = []

#: 上次落盘的时刻（`time.monotonic()`）。
_LAST_FLUSH = 0.0

#: 每个工作区写过几次、失败几次（`reading()` 读它，三态不折叠）。
_WRITTEN = 0
_WRITE_FAILURES = 0
_LAST_ERROR = ""

#: 见过的工作区（`.locks` 目录）。进程退出时各写一条汇总 —— 否则"整趟没有慢事件"
#: 的那一次在盘上一条记录都没有，读的人分不清"没人争锁"与"埋点没开"。
_WORKSPACES: set[str] = set()
_ATEXIT_ARMED = False


def _blank_row() -> dict[str, Any]:
    """一张表的聚合行（首次见到这张表时建一份）。"""
    return {"acquires": 0, "wait_ms": 0.0, "max_wait_ms": 0.0,
            "held_ms": 0.0, "max_held_ms": 0.0,
            "timeouts": 0, "reentrant": 0, "deferred_flush": 0}


def _resolve() -> tuple[bool, str]:
    """解析一次开关（设置文件要读盘，所以只解析一次；来源与值一起留着）。

    设置读不成时不打断取锁：按缺省"开"走，并把来源写成 `"unreadable"` ——
    那是三态里的第三档，读数里看得见（不是"没有异常等待"）。
    """
    global _RESOLVED
    if _RESOLVED is None:
        try:
            from . import settings as ST

            _RESOLVED = ST.lock_trace_enabled()
        except Exception:  # noqa: BLE001 - 见 docstring：设置坏了不该让取锁失败
            _RESOLVED = (True, "unreadable")
    return _RESOLVED


def enabled() -> bool:
    """埋点这一刻开着吗（`_FORCE` > 环境变量 > 设置文件 > 缺省开）。"""
    if _FORCE is not None:
        return bool(_FORCE)
    raw = os.environ.get(ENV_SWITCH)
    if raw is None or not str(raw).strip():
        return bool(_resolve()[0])
    text = str(raw).strip().lower()
    if text == _FULL_VALUE:
        return True
    return text not in _OFF_VALUES


def full_mode() -> bool:
    """要不要把每一条取/放锁都落盘（`AGENTFLOW_LOCK_TRACE=full`）。"""
    return str(os.environ.get(ENV_SWITCH) or "").strip().lower() == _FULL_VALUE


def switch() -> dict:
    """开关的当前读数：`{enabled, source, full}`（`source` 说这个值是哪一档给的）。"""
    if _FORCE is not None:
        return {"enabled": bool(_FORCE), "source": "forced", "full": full_mode()}
    raw = os.environ.get(ENV_SWITCH)
    if raw is not None and str(raw).strip():
        return {"enabled": enabled(), "source": "env", "full": full_mode()}
    value, source = _resolve()
    return {"enabled": bool(value), "source": source or "default", "full": full_mode()}


def set_enabled(value: bool | None) -> None:
    """进程内强制开/关（`None` = 回到按环境变量/设置文件判）。"""
    global _FORCE
    _FORCE = value


def reset_switch() -> None:
    """丢掉缓存的那一次解析（判据改过环境变量/设置文件之后要它；别处不用调）。"""
    global _RESOLVED
    _RESOLVED = None


def policy() -> dict[str, Any]:
    """这一刻的重试策略（每次取锁现读模块常量，于是判据能改它们）。"""
    return {"attempts": max(1, int(RETRY_ATTEMPTS)),
            "attempts_hard_cap": bool(ATTEMPTS_AS_HARD_CAP),
            "attempt_cap_s": max(0.0, float(ATTEMPT_CAP_S)),
            "backoff_base_s": max(0.0, float(BACKOFF_BASE_S)),
            "backoff_cap_s": max(0.0, float(BACKOFF_CAP_S)),
            "budget_s": max(0.0, float(BUDGET_S))}


def _now_iso() -> str:
    """本地时间的 ISO 串（与 store 的 `_now` 同一形态：带偏移）。"""
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="milliseconds")


def _stack(limit: int = 3) -> list[str]:
    """调用点摘要（`文件:行 函数`）。只在"值得看"的事件上取，不在热路径上。"""
    out: list[str] = []
    for frame in traceback.extract_stack()[:-2][-limit:]:
        out.append(f"{Path(frame.filename).name}:{frame.lineno} {frame.name}")
    return out


def _row(table: str) -> dict[str, Any]:
    """取（必要时新建）一张表的聚合行。调用方必须已持 `_LOCK`。"""
    row = _AGG.get(table)
    if row is None:
        row = _blank_row()
        _AGG[table] = row
    return row


def _park(record: dict[str, Any], *, slow: bool) -> None:
    """把一条事件放进进程内环形；慢的/异常的按需进待落盘队列。"""
    global _PENDING
    _LAST.append(record)
    if len(_LAST) > KEEP_LAST:
        del _LAST[: len(_LAST) - KEEP_LAST]
    if slow or full_mode():
        _PENDING.append(record)


def _maybe_flush(store: Any) -> None:
    """待落盘攒够了就落（调用方已持 `_LOCK`）。"""
    global _LAST_FLUSH, _PENDING
    now = time.monotonic()
    enough = len(_PENDING) >= FLUSH_EVERY_RECORDS
    stale = bool(_PENDING) and (now - _LAST_FLUSH) >= FLUSH_EVERY_S
    if not (enough or stale):
        return
    _LAST_FLUSH = now
    rows = list(_PENDING)
    _PENDING = []
    _write(store, rows)


def _wait_trace_path(store: Any) -> Path | None:
    """落盘路径：`<工作区>/data/.locks/locktrace.jsonl`；没有工作区就返回 `None`。

    `store` 可以是 Store（读它的 `.locks`）、`.locks` 目录本身（字符串/Path，
    退出时的汇总走这一档），或者 `None`。
    """
    if store is None:
        return None
    locks = getattr(store, "locks", None)
    if locks:
        return Path(locks) / TRACE_NAME
    if isinstance(store, (str, Path)) and str(store):
        return Path(store) / TRACE_NAME
    return None


def _write(store: Any, rows: list[dict[str, Any]]) -> None:
    """把一批单条追加进那份 jsonl（写不成只记账，绝不打穿产品路径）。"""
    global _WRITTEN, _WRITE_FAILURES, _LAST_ERROR
    if not rows:
        return
    path = _wait_trace_path(store)
    if path is None:
        _WRITE_FAILURES += 1
        _LAST_ERROR = "没有锁目录（store.locks 为空）⇒ 这一批埋点没落盘"
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8", newline="\n") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
        _WRITTEN += len(rows)
    except OSError as exc:
        # 埋点写不成不许打断业务：它只记一笔失败，读数里看得见（`write_failures`）。
        _WRITE_FAILURES += 1
        _LAST_ERROR = f"{type(exc).__name__}: {exc}"


def _summary_rows() -> list[dict[str, Any]]:
    """把聚合折成"汇总"行（一次 `flush()` 写一条，带每张表的数）。"""
    stamp = _now_iso()
    out: list[dict[str, Any]] = []
    for table, row in sorted(_AGG.items()):
        out.append({"ts": stamp, "pid": os.getpid(), "event": "summary",
                    "table": table, **row})
    return out


# ---- 取锁/放锁 -------------------------------------------------------------


def _register_hold(table: str, record: dict[str, Any]) -> None:
    """登记"本线程持着这张表"（重入判据与"此刻谁持着"的唯一来源）。"""
    tid = threading.get_ident()
    _HELD.setdefault(tid, {})[table] = record


def _drop_hold(table: str) -> dict[str, Any] | None:
    """清掉本线程对这张表的持有登记，返回那一份（放锁时用它算持有时间）。"""
    tid = threading.get_ident()
    mine = _HELD.get(tid)
    if not mine:
        return None
    held = mine.pop(table, None)
    if not mine:
        _HELD.pop(tid, None)
    return held


def holders(table: str) -> list[dict[str, Any]]:
    """本进程内此刻持着 `table` 的那些线程（不含别的进程，读数里写明）。"""
    out: list[dict[str, Any]] = []
    with _LOCK:
        for tid, mine in _HELD.items():
            rec = mine.get(table)
            if rec is None:
                continue
            out.append({"thread": rec.get("thread"), "tid": tid,
                        "actor": rec.get("actor"), "note": rec.get("note"),
                        "task_id": rec.get("task_id"),
                        "held_ms": round((time.perf_counter() - float(rec["t0"])) * 1000.0, 3)})
    return out


def last_writer(table: str) -> dict[str, Any] | None:
    """本进程内这张表最近一次放锁的记录（"最后是谁在写"的那一格）。

    记录里存的是放锁那一刻的 wall 时间（`at_wall`，浮点秒），出口乘成 ISO 串：
    `_now_iso()` 在热路径上每次约两微秒，而这条记录只在读数与错误串里被人看。
    """
    with _LOCK:
        rec = _LAST_WRITER.get(table)
        if not rec:
            return None
        out = dict(rec)
    out["at"] = _iso_of(out.pop("at_wall", None))
    return out


def _iso_of(wall: Any) -> str:
    """浮点 wall 秒 ⇒ 本地 ISO 串（没有值就空串）。"""
    if not isinstance(wall, (int, float)):
        return ""
    return datetime.fromtimestamp(float(wall), tz=timezone.utc).astimezone() \
        .isoformat(timespec="milliseconds")


def thread_holds(table: str) -> bool:
    """当前线程是不是已经持着这张表（读侧刷新前的重入闸用它）。"""
    with _LOCK:
        return table in _HELD.get(threading.get_ident(), {})


def thread_holds_any() -> bool:
    """当前线程是不是持着任意一张表的写锁。

    读侧 hook（`tasks` 的攒批回写刷盘）必须在**任何**外层事务里闭嘴：只查
    `tasks` 会漏掉持着 `counters` / `experiments` / `conjectures` 的事务，而
    charge 的第二个事务又要拿 `counters` ⇒ 同线程重入 + 锁车队。真机
    projects/orientation 2026-12-19：E 的 run_experiment 持 counters 等三张表
    43 分钟，期间的 tasks 读 hook 反复进 charge 重试，把全进程拖死。
    """
    with _LOCK:
        return bool(_HELD.get(threading.get_ident()))


def acquire_lock(make_lock: Callable[[], Any], *, store: Any, table: str,
                 actor: str, note: str, timeout: float, where: str) -> tuple[Any, dict]:
    """按策略取一张表的锁；拿不到就抛 `LockAcquireFailed`。

    关掉埋点只关"记录"这一半：重入判据与持有登记照旧（它们是行为，不是读数 ——
    正是它们让"同一线程第二次要同一张表"不必等满那一次的上限）。
    返回 `(锁实例, 持有凭据)`：凭据交给 :func:`release_lock`。
    """
    pol = policy()
    where = str(where or "")
    traced = enabled()
    if traced:
        _mark_workspace(store)
    # 先看重入：同一线程第二次要同一张表，等是等不来的（filelock 会等满 timeout）。
    outer: dict[str, Any] | None = None
    with _LOCK:
        mine = _HELD.get(threading.get_ident(), {}).get(table)
        if mine is not None:
            outer = {"thread": mine.get("thread"), "actor": mine.get("actor"),
                     "note": mine.get("note"), "task_id": mine.get("task_id"),
                     "held_ms": round((time.perf_counter() - float(mine["t0"])) * 1000.0, 3),
                     "where": mine.get("where"), "stack": mine.get("stack")}
            if traced:
                _row(table)["reentrant"] += 1
                record = {"ts": _now_iso(), "pid": os.getpid(), "event": "reentrant",
                          "table": table, "actor": actor, "note": note,
                          "task_id": _ambient_task_id(),
                          "thread": threading.current_thread().name,
                          "where": where, "held_ms": outer["held_ms"],
                          "outer": outer, "stack": _stack()}
                _park(record, slow=True)
            last = _last_writer_locked(table)
    if outer is not None:
        # 重入是"这一次要判死"的那一档：先把它落盘（现场不能只停在内存里），再抛。
        if traced:
            flush(store)
        raise LockReentrant(
            table, attempts=1, waited_s=outer["held_ms"] / 1000.0, waits=[],
            timeout_s=float(timeout), budget_s=pol["budget_s"],
            holders=[outer], last_writer=last,
            reentrant=True, where=where)
    lk = make_lock()
    attempts = 0
    waited = 0.0
    waits: list[float] = []
    while True:
        cap = float(timeout)
        if pol["attempt_cap_s"] > 0:
            cap = min(cap, pol["attempt_cap_s"])
        if pol["budget_s"] > 0:
            cap = min(cap, max(0.0, pol["budget_s"] - waited))
        attempts += 1
        t0 = time.perf_counter()
        try:
            lk.acquire(timeout=cap)
        except Timeout as exc:
            spent = time.perf_counter() - t0
            waited += spent
            waits.append(round(spent, 3))
            if traced:
                with _LOCK:
                    row = _row(table)
                    row["timeouts"] += 1
                    row["wait_ms"] = round(float(row["wait_ms"]) + spent * 1000.0, 3)
                    row["max_wait_ms"] = round(max(float(row["max_wait_ms"]),
                                                   spent * 1000.0), 3)
                    record = {"ts": _now_iso(), "pid": os.getpid(), "event": "timeout",
                              "table": table, "actor": actor, "note": note,
                              "task_id": _ambient_task_id(),
                              "thread": threading.current_thread().name,
                              "where": where, "attempt": attempts,
                              "waited_ms": round(spent * 1000.0, 3),
                              "timeout_s": round(cap, 3),
                              "total_waited_s": round(waited, 3),
                              "holders": _holders_locked(table), "stack": _stack()}
                    _park(record, slow=True)
            budget_primary = pol["budget_s"] > 0 and not pol["attempts_hard_cap"] and cap > 0
            gave_up = attempts >= pol["attempts"] and not budget_primary
            delay = min(pol["backoff_cap_s"], pol["backoff_base_s"] * (2 ** (attempts - 1)))
            delay *= random.uniform(JITTER_LOW, JITTER_HIGH)
            over_budget = pol["budget_s"] > 0 and waited + delay > pol["budget_s"]
            if gave_up or over_budget:
                if traced:
                    # 判死这一档先把现场落盘（同上面重入那一条理由）。
                    flush(store)
                raise LockAcquireFailed(
                    table, attempts=attempts, waited_s=waited, waits=waits,
                    timeout_s=cap, budget_s=pol["budget_s"],
                    holders=holders(table), last_writer=last_writer(table),
                    where=where) from exc
            _sleep_backoff(delay, table=table, actor=actor, attempt=attempts)
            continue
        spent = time.perf_counter() - t0
        waited += spent
        rec = {"table": table, "t0": time.perf_counter(), "actor": actor,
               "note": note, "task_id": _ambient_task_id(), "where": where,
               "thread": threading.current_thread().name, "traced": traced,
               "waited_ms": round(spent * 1000.0, 3), "attempts": attempts,
               "timeout_s": round(cap, 3), "store": store}
        with _LOCK:
            if traced:
                row = _row(table)
                row["acquires"] += 1
                row["wait_ms"] = round(float(row["wait_ms"]) + spent * 1000.0, 3)
                row["max_wait_ms"] = round(max(float(row["max_wait_ms"]),
                                               spent * 1000.0), 3)
                slow_wait = attempts > 1 or spent * 1000.0 >= SLOW_WAIT_MS
                if slow_wait or full_mode():
                    got = {"ts": _now_iso(), "pid": os.getpid(), "event": "acquire",
                           "table": table, "actor": actor, "note": note,
                           "task_id": rec["task_id"], "thread": rec["thread"],
                           "where": where, "attempt": attempts,
                           "waited_ms": rec["waited_ms"], "stack": _stack()}
                    _park(got, slow=slow_wait)
            _register_hold(table, rec)
            if traced:
                _maybe_flush(store)
        return lk, rec


def _last_writer_locked(table: str) -> dict[str, Any] | None:
    """`last_writer` 的无锁版本（调用方已持 `_LOCK`）。"""
    rec = _LAST_WRITER.get(table)
    return dict(rec) if rec else None


def _holders_locked(table: str) -> list[dict[str, Any]]:
    """`holders` 的无锁版本（调用方已持 `_LOCK`）。"""
    out: list[dict[str, Any]] = []
    for tid, mine in _HELD.items():
        rec = mine.get(table)
        if rec is None:
            continue
        out.append({"thread": rec.get("thread"), "tid": tid,
                    "actor": rec.get("actor"), "note": rec.get("note"),
                    "task_id": rec.get("task_id"),
                    "held_ms": round((time.perf_counter() - float(rec["t0"])) * 1000.0, 3)})
    return out


def _sleep_backoff(delay: float, *, table: str, actor: str, attempt: int) -> None:
    """让出 CPU 等下一轮（走主时钟的 `await_io`，于是这次等待也进 waits.json）。

    为什么不用裸 `time.sleep`：本仓的等待普查（`clockwaits.raw_wait_census`）把
    "框架内部的等待"一律要求记进主时钟那本账，这里没有例外。
    """
    from . import clock as CLK

    CLK.await_io(delay, f"表锁退避重试（第 {attempt} 次退避：{table} 被别人占着）",
                 kind="lock_retry", where="store.tx", waited_for=table)


def release_lock(lk: Any, grant: dict[str, Any]) -> dict[str, Any]:
    """放锁、量持有时间、落点。释放失败绝不向上抛（`finally` 里抛会盖掉真正的原因）。

    返回这一笔的读数（`held_ms` / `waited_ms` / `table` / `actor`），给调用方与判据用。
    """
    held_ms = round((time.perf_counter() - float(grant.get("t0") or 0.0)) * 1000.0, 3)
    try:
        lk.release()
    except Exception as exc:  # noqa: BLE001 - 见上面：盖掉原始异常才是更糟的那种
        held_ms = held_ms if held_ms >= 0 else 0.0
        _note_release_failure(exc)
    table = str(grant.get("table") or "")
    traced = bool(grant.get("traced"))
    out = {"table": table, "actor": grant.get("actor"), "note": grant.get("note"),
           "held_ms": held_ms, "waited_ms": grant.get("waited_ms"), "traced": traced}
    with _LOCK:
        _drop_hold(table)
        if traced and table:
            # 聚合与"最后一位写者"都只在埋点开着时维护：关掉之后连读数都不留，
            # 于是 `flush()` 写不出汇总行（"关掉"就是真的什么都不写）。
            row = _row(table)
            row["held_ms"] = round(float(row["held_ms"]) + held_ms, 3)
            row["max_held_ms"] = round(max(float(row["max_held_ms"]), held_ms), 3)
            rec = {"thread": grant.get("thread"), "actor": grant.get("actor"),
                   "note": grant.get("note"), "task_id": grant.get("task_id"),
                   "held_ms": held_ms, "at_wall": time.time()}
            _LAST_WRITER[table] = rec
            if held_ms >= SLOW_HOLD_MS or full_mode():
                record = {"ts": _now_iso(), "pid": os.getpid(), "event": "release",
                          "table": table, "actor": grant.get("actor"),
                          "note": grant.get("note"), "task_id": grant.get("task_id"),
                          "thread": grant.get("thread"), "where": grant.get("where"),
                          "held_ms": held_ms, "waited_ms": grant.get("waited_ms"),
                          "attempts": grant.get("attempts")}
                _park(record, slow=held_ms >= SLOW_HOLD_MS)
        if traced:
            _maybe_flush(store_of_grant(grant))
    return out


def store_of_grant(grant: dict[str, Any]) -> Any:
    """凭据里存着的那个 Store（放锁时落盘要用它找 `.locks`；一个进程可开多个工作区）。"""
    return grant.get("store")


def _note_release_failure(exc: BaseException) -> None:
    """记一次"放锁失败"（不抛、不刷屏：只留最后一次的原文）。"""
    global _LAST_ERROR
    with _LOCK:
        _LAST_ERROR = f"放锁失败：{type(exc).__name__}: {exc}"


def describe_failure(exc: LockAcquireFailed, *, timeout: float) -> str:
    """把失败折成一句能照着查的中文：试了几次、共等多久、本进程内谁在持/谁最后放。

    还要点明"别的进程看不见"这条边界，别让读账的人以为这里已经是全部。
    """
    waits = "、".join(f"{w:.2f}s" for w in exc.waits) or "无"
    head = (f"获取 {exc.table} 的锁失败：试了 {exc.attempts} 次、共等 {exc.waited_s:.3f} 秒"
            f"（每试一次上限 {exc.timeout_s:.1f} 秒；每次等 {waits}；"
            f"总预算 {exc.budget_s:.1f} 秒；位置 {exc.where or '（未记）'}）。")
    if exc.reentrant:
        outer = exc.holders[0] if exc.holders else {}
        return (head + f"同一线程已经持着这张表（{_who(outer)}）⇒ 这是重入，"
                "不是另一个智能体在写：等下去只会等满那一次的上限。"
                "处置：把内层那次取锁挪到外层事务之外，或让外层把这张表一起声明。")
    live = exc.holders
    if live:
        who = "；".join(_who(h) for h in live)
        body = f"本进程内此刻持着它的是：{who}。"
    else:
        body = "本进程内此刻没有线程持着它 ⇒ 要么持有者是另一个进程（本埋点只看本进程），要么锁在本次等待期间刚被释放又被别人抢走。"
    last = exc.last_writer
    tail = (f"本进程内上一次放锁的是：{_who(last)}。" if last
            else "本进程内还没有放过这张表的锁的记录。")
    return (head + body + tail
            + "若持有者进程已死，锁文件可安全删除（filelock 用 OS 锁，不含内容）；"
            "若它还活着，先看 `data/.locks/locktrace.jsonl` 里那张表的 held_ms。")


def _who(rec: dict | None) -> str:
    """一个持有/放锁记录的短描述（`describe_failure` 的零件）。"""
    if not rec:
        return "（没有记录）"
    held = rec.get("held_ms")
    held_txt = f"，已持有 {float(held) / 1000.0:.3f} 秒" if held is not None else ""
    task = rec.get("task_id")
    task_txt = f"，任务 {task}" if task else ""
    return (f"线程 {rec.get('thread') or '?'}（actor={rec.get('actor') or '?'}，"
            f"note={rec.get('note') or '（空）'}{task_txt}{held_txt}）")


#: 取"当前台账号"的那一个函数（第一次解析后缓存：热路径上不该每次走一遍 import 机制）。
_TASK_ID_FN: "Callable[[], Any] | None" = None


def _ambient_task_id() -> str:
    """当前上下文里的台账号（没有就空串；埋点有用、业务不依赖它）。"""
    global _TASK_ID_FN
    if _TASK_ID_FN is None:
        try:
            from .conductor import current_task_id

            _TASK_ID_FN = current_task_id
        except Exception:  # noqa: BLE001 - 拿不到就退化成"没有台账号"，不打断取锁
            _TASK_ID_FN = _no_task_id
    try:
        return str(_TASK_ID_FN() or "")
    except Exception:  # noqa: BLE001 - 同上：埋点取不到号不该让取锁失败
        return ""


def _no_task_id() -> str:
    """`_ambient_task_id` 的兜底（conductor 不可用时）。"""
    return ""


# ---- 读数与收尾 -------------------------------------------------------------


def reading() -> dict[str, Any]:
    """进程内聚合读数（判据 ② 读它：每张表等多久、持多久、谁在等）。

    三态不折叠：`enabled=False` 时 `rows` 是空的，且 `reason` 写明"埋点被关掉了"，
    不会伪装成"没有异常等待"。
    """
    with _LOCK:
        rows = {table: dict(row) for table, row in sorted(_AGG.items())}
        last = [dict(r) for r in _LAST]
        writers = {table: {**dict(rec), "at": _iso_of(rec.get("at_wall"))}
                   for table, rec in _LAST_WRITER.items()}
        written, failures, last_error = _WRITTEN, _WRITE_FAILURES, _LAST_ERROR
        live = {table: _holders_locked(table) for table in _AGG}
    if not enabled():
        return {"enabled": False, "rows": {}, "last": [], "writers": {},
                "holders": {}, "written": written, "write_failures": failures,
                "reason": "埋点被关掉了（AGENTFLOW_LOCK_TRACE）⇒ 这里没有读数"}
    return {"enabled": True, "rows": rows, "last": last, "writers": writers,
            "holders": live, "written": written, "write_failures": failures,
            "last_error": last_error, "reason": ""}


def _mark_workspace(store: Any) -> None:
    """记住这个工作区（第一次见到时登记一次，并装一个进程退出时写汇总的钩子）。"""
    global _ATEXIT_ARMED
    if getattr(store, "_locktrace_marked", False):
        return
    path = _wait_trace_path(store)
    if path is None:
        return
    try:
        store._locktrace_marked = True
    except Exception:  # noqa: BLE001 - 挂不上标记（例如 __slots__ 的替身）就每趟重算，不抛
        pass
    with _LOCK:
        _WORKSPACES.add(str(path.parent))
        armed = _ATEXIT_ARMED
        _ATEXIT_ARMED = True
    if not armed:
        atexit.register(_flush_at_exit)


def _flush_at_exit() -> None:
    """进程退出时给每个见过的工作区写一条汇总（失败只吞，不改退出码）。"""
    with _LOCK:
        parents = list(_WORKSPACES)
    for parent in parents:
        try:
            flush(parent, summary=True)
        except Exception:  # noqa: BLE001 - 退出路径上写不成不许把退出变成异常
            continue


def flush(store: Any, *, summary: bool = True) -> dict[str, Any]:
    """把待落盘的单条与一条汇总落盘（`store` 给的是工作区 Store 或它的 `.locks` 父）。

    失败路径上调它（真机 2026-12-09 那次教训：崩溃前的埋点停在上一批里），
    所以它自己绝不抛：写不成就记 `write_failures`。
    """
    global _PENDING, _LAST_FLUSH
    with _LOCK:
        rows = list(_PENDING)
        _PENDING = []
        if summary:
            rows.extend(_summary_rows())
        _LAST_FLUSH = time.monotonic()
    _write(store, rows)
    return reading()


def read_records(workspace: str | Path) -> list[dict[str, Any]]:
    """读回这份 jsonl（判据与取证探针用；坏行跳过、不抛）。

    返回的每一条都是原始字典；`event=summary` 的那些是聚合快照。
    """
    path = Path(workspace)
    if path.name != ".locks":
        path = path / "data" / ".locks"
    trace = path / TRACE_NAME
    out: list[dict[str, Any]] = []
    if not trace.is_file():
        return out
    with open(trace, "r", encoding="utf-8") as f:
        for line in f:
            text = line.strip()
            if not text:
                continue
            try:
                row = json.loads(text)
            except json.JSONDecodeError:
                # 半行（崩在追加中途）：跳过它，别让一条坏行吞掉整份读数。
                continue
            if isinstance(row, dict):
                out.append(row)
    return out


def reset(*, drop_file: bool = False, workspace: str | Path | None = None) -> None:
    """清空进程内状态（判据之间的隔离点）；`drop_file=True` 时连那份 jsonl 一起删。"""
    global _PENDING, _LAST_FLUSH, _WRITTEN, _WRITE_FAILURES, _LAST_ERROR
    with _LOCK:
        _AGG.clear()
        _HELD.clear()
        _LAST_WRITER.clear()
        _LAST.clear()
        _PENDING = []
        _WORKSPACES.clear()
        _LAST_FLUSH = time.monotonic()
        _WRITTEN = 0
        _WRITE_FAILURES = 0
        _LAST_ERROR = ""
    if drop_file and workspace is not None:
        path = Path(workspace)
        if path.name != ".locks":
            path = path / "data" / ".locks"
        trace = path / TRACE_NAME
        if trace.is_file():
            try:
                trace.unlink()
            except OSError:
                # 删不掉也不该让判据红：这一条只是隔离，不是判据。
                pass
