"""`charge` 回写的攒批（`tasks.tokens/usd` 的写回降频）。

## 为什么单独一个模块

`tasks.tokens/usd` 的回写曾经是"每一笔 charge 一笔事务"，而它是 `tasks` 这把锁上
最热的写者：真机 `my-research-3` 的两个 30 秒窗口里，窗口 A 的 13 次 `tasks` 提交
有 8 次是 `tokenmeter:* charge:writeback`（`temp/myres3-failures/REPORT.md` §1.4）。
把攒批这件事从 `tokenmeter` 里分出来，是为了让那份"记账口径"的文件继续守着体量门，
也让这一层的三件事各自站得住：

1. 账本行照样一笔一笔立刻落（攒的只有回写）。钱已经花了，账必须先记下来；
2. 观察点前一定先刷：读 `tasks` 的人（`Store.rows` / `Store.read` 的读钩子）、
   结算（`conductor._charge_and_settle`）、对账（`modelcost.reconcile_usage`）都会先调
   `flush_pending` ⇒ 读数不会看见"账本记了、任务行还差一截"的那个窗口；
3. 判据要能量到"合并前 / 合并后"：`merge_stats()` 给累计读数（攒了几笔、刷了几次、
   写了几行），`AGENTFLOW_CHARGE_MERGE=off` 关掉合并。

## 为什么不攒账本行

账本是权威账：一笔模型调用花掉的钱必须在那一刻落盘。攒它会换来"崩一次少一笔钱"
的窗口，那是比"任务行显示得慢一点"更坏的错误方向。所以这里攒的只有可重建的那一侧
（`tasks` 的两格，随时能按账本重算）。
"""

from __future__ import annotations

import os
import threading
import time
import weakref
from typing import Any

#: 关掉合并的环境变量（`0` / `false` / `off` / `no` / `none`）。
ENV_MERGE = "AGENTFLOW_CHARGE_MERGE"

#: 距上一次回写至少隔这么久才允许"立刻写"，否则攒着（秒）。
MERGE_INTERVAL_S = 8.0

#: 攒到这么多张任务行就刷一次。
MERGE_MAX_PENDING = 12

#: 单张任务行最多攒这么久（秒）：下一笔账进来时若已超龄，先刷。
MERGE_MAX_AGE_S = 20.0

#: 攒批的进程内状态。键是 Store 对象（弱引用：判据造的工作区不会因为这张表而活着）。
_PEND: "weakref.WeakKeyDictionary[Any, dict[str, dict]]" = weakref.WeakKeyDictionary()

#: 每个工作区上一次"回写落地"的时刻（`time.monotonic()`）。
_PEND_LAST: "weakref.WeakKeyDictionary[Any, float]" = weakref.WeakKeyDictionary()

_PEND_LOCK = threading.Lock()

#: 合并的累计读数（`merge_stats()` 读它；判据④的"合并前后各写了几次"从这里来）。
_MERGE_STATS: dict[str, int] = {"deferred": 0, "flushes": 0, "rows_written": 0,
                                "skipped_held": 0, "flush_failures": 0}


def merge_enabled() -> bool:
    """这一刻要不要合并回写（环境变量关掉时它就是普通的一笔一写）。"""
    raw = os.environ.get(ENV_MERGE)
    if raw is None:
        return True
    text = str(raw).strip().lower()
    return text not in ("0", "false", "off", "no", "none")


def merge_stats() -> dict:
    """合并的累计读数（三态：`enabled` 说这一刻开没开，`pending` 说还攒着几行）。"""
    with _PEND_LOCK:
        pending = sum(len(v) for v in _PEND.values())
        return {**_MERGE_STATS, "enabled": merge_enabled(), "pending": pending,
                "workspaces": len(_PEND),
                "interval_s": MERGE_INTERVAL_S, "max_pending": MERGE_MAX_PENDING,
                "max_age_s": MERGE_MAX_AGE_S}


def reset_merge_stats() -> None:
    """清空累计读数与攒批（判据之间的隔离点；不改盘、不改账本）。"""
    with _PEND_LOCK:
        _MERGE_STATS.update({k: 0 for k in _MERGE_STATS})
        _PEND.clear()
        _PEND_LAST.clear()


def ensure_read_hook(store: Any) -> None:
    """给这个工作区装一次"读 `tasks` 之前先刷回写"的钩子（已装过就不动）。

    钩子只对 `tasks` 生效：别的表与回写无关，一次字符串比较就返回。
    """
    hooks = getattr(store, "read_hooks", None)
    if hooks is None or getattr(store, "_writeback_hook", None) is not None:
        return

    def _hook(table: str) -> None:
        if table == "tasks":
            flush_pending(store)

    store.read_hooks.append(_hook)
    store._writeback_hook = _hook


def thread_holds_any() -> bool:
    """本线程是否持着任意表锁（读侧 flush 的通用重入闸；只读 locktrace 的线程簿）。"""
    from . import locktrace as LT

    with LT._LOCK:
        return bool(LT._HELD.get(threading.get_ident()))


def defer_now(store: Any) -> bool:
    """这一笔账的回写要不要攒着（`False` = 立刻在记账那笔事务里写）。"""
    if not merge_enabled():
        return False
    ensure_read_hook(store)
    now = time.monotonic()
    with _PEND_LOCK:
        pend = _PEND.get(store) or {}
        last = float(_PEND_LAST.get(store) or 0.0)
        if not pend and (now - last) >= MERGE_INTERVAL_S:
            # 上一次回写已经过去够久 ⇒ 这一笔立刻写，同时把"合并窗口"重新起算。
            _PEND_LAST[store] = now
            return False
    return True


def note_deferred(store: Any, task_id: Any) -> None:
    """记下"这张任务行的回写还欠着"（叠加计数；刷的时候按账本重算，不按差值累加）。"""
    tid = str(task_id or "").strip()
    if not tid:
        return
    with _PEND_LOCK:
        pend = _PEND.get(store)
        if pend is None:
            pend = {}
            _PEND[store] = pend
        ent = pend.setdefault(tid, {"count": 0, "since": time.monotonic()})
        ent["count"] = int(ent["count"]) + 1
        _MERGE_STATS["deferred"] += 1


def flush_due(store: Any) -> bool:
    """攒批到点什么程度了（行数够多、或有一行超龄）。"""
    now = time.monotonic()
    with _PEND_LOCK:
        pend = _PEND.get(store) or {}
        if len(pend) >= MERGE_MAX_PENDING:
            return True
        return any((now - float(e.get("since") or now)) >= MERGE_MAX_AGE_S
                   for e in pend.values())


def writeback_now(store: Any, task_id: Any, *, role: str = "",
                  scope: str = "") -> dict:
    """立刻把一张任务行抄成账本汇总（单独一笔事务，不攒批）。

    只给恢复路径用（判重那一支："账已落、`tasks` 还没抄过去"）。正常记账走
    `flush_pending` 的攒批：那条路上的 `tasks` 锁是热锁，而这里每次都要抢它。
    """
    tid = str(task_id or "").strip()
    if not tid:
        return {"written": False, "reason": "no_task_id"}
    from .tokenmeter import TokenMeter

    meter = TokenMeter(store)
    with store.tx("tasks", "usage_ledger", actor=f"tokenmeter:{role or 'unknown'}",
                  note=f"charge:writeback:repair:{scope or 'charge'}") as tx:
        return meter._sync_task_usage(tx, tid)


def observe_terminal(store: Any, task_id: Any, *, role: str = "",
                     scope: str = "summon") -> dict:
    """任务刚落终态：把账本上该号的汇总补回 `tasks`（终态也是回写的观察点）。

    为什么要这一格（真机 `my-research-3` 的 `t-000685` / `t-000686`）：
    这两行 `tasks.tokens/usd` 是 0，而账本上各有 8 行 / 4 行钱。判决是
    "行上没回写"，不是"账上多记" —— 事件流里 `charge:writeback` 一路把
    `t-000685` 抄到 400,949，然后 `conductor` 的 `finish:done` 用调用方
    声明的 0 把两格盖了回去（`t-000686` 是 dispose 收口，连结算都没有）。
    改前回写只发生在"记账那一刻"与"读 `tasks` 之前"，于是终态行一旦被盖，
    就一直停在 0 直到有人读它。

    这里先无锁读一次账本合计与该行，不同才开事务（常见路径一次锁都不抢）。
    不抛：失败如实回 `reason`，由调用方记日志 —— 终态已成事实，观察点不许翻转它。
    """
    tid = str(task_id or "").strip()
    if not tid:
        return {"written": False, "reason": "no_task_id"}
    from .tokenmeter import TokenMeter

    meter = TokenMeter(store)
    try:
        tokens = int(meter.tokens_for(tid))
        usd = float(meter.usd_for(tid))
    except Exception as exc:  # noqa: BLE001 —— 读不出来就如实说，不假装"已同步"
        return {"written": False, "reason": f"账本读不出来：{type(exc).__name__}: {exc}"}
    row = next((r for r in store.rows("tasks")
                if str(r.get("task_id") or "") == tid), None)
    if row is None:
        return {"written": False, "reason": "task_not_in_tasks", "task_id": tid}
    if (int(row.get("tokens") or 0) == tokens
            and round(float(row.get("usd") or 0.0), 6) == round(usd, 6)):
        return {"written": False, "reason": "already_in_sync",
                "tokens": tokens, "usd": usd}
    try:
        return writeback_now(store, tid, role=role, scope=scope)
    except Exception as exc:  # noqa: BLE001 —— 见 docstring：不抛
        return {"written": False, "task_id": tid,
                "reason": f"回写失败：{type(exc).__name__}: {exc}"}


def flush_pending(store: Any) -> dict:
    """把攒着的 `tasks.tokens/usd` 回写一次刷完（一张 `tasks` 锁、一笔事务）。

    返回 `{flushed, rows_written, task_ids, per_task, reason, settle}`。它不抛：读路径与
    记账路径都会调它（读路径的钩子不允许把一次读变成失败），失败如实回 `reason`
    并把这一批放回去等下一次。`settle` 是这一次顺带补掉的"待补"读数
    （`chargefallback.settle_pending` 的返回；攒批与待补在同一个观察点上收口）。

    重入闸：本线程正持着**任意**表锁时不刷（`locktrace.thread_holds_any`）——
    只查 `tasks` 会漏掉持着 `counters` / `experiments` / `conjectures` 的外层
    事务；E 的 `run_experiment` 正是持着这三张表时读 `tasks`，读 hook 把
    `flush_pending` / `settle_pending` 又叫回 charge，charge 再要 `counters`
    ⇒ 同线程重入与 43 分钟锁车队（2026-12-19 真机）。
    """
    from . import locktrace as LT

    if thread_holds_any():
        with _PEND_LOCK:
            held_keys = sorted(_PEND.get(store) or {})
            _MERGE_STATS["skipped_held"] += 1
        return {"flushed": 0, "rows_written": 0, "task_ids": held_keys,
                "per_task": {},
                "reason": "本线程此刻持着 store 表锁 ⇒ 这次不刷（在锁内再开一笔就是重入）",
                "settle": {}}
    # ---- 观察点先补"待补"（记账失败兜底）：攒批与待补是两件事，
    # 但它们在同一个观察点上收口（读 `tasks` 的人 / 结算 / 对账都会走到这里）。
    # `settle_pending` 自己不抛；它补齐之后 `_PEND` 里可能又多出几行，所以放在最前面。
    from .chargefallback import settle_pending

    settled = settle_pending(store)
    with _PEND_LOCK:
        pend = _PEND.pop(store, None) or {}
        _PEND_LAST[store] = time.monotonic()
    if not pend:
        return {"flushed": 0, "rows_written": 0, "task_ids": [], "per_task": {},
                "reason": "", "settle": settled}
    if LT.thread_holds("tasks"):
        with _PEND_LOCK:
            _PEND.setdefault(store, {}).update(pend)
            _MERGE_STATS["skipped_held"] += 1
        return {"flushed": 0, "rows_written": 0, "task_ids": sorted(pend),
                "per_task": {},
                "reason": "本线程此刻持着 tasks 的锁 ⇒ 这次不刷（在锁内再开一笔就是重入）",
                "settle": settled}
    # 延迟导入：`tokenmeter` 在模块级引本模块，反向在顶层引会成环。
    from .tokenmeter import TokenMeter

    meter = TokenMeter(store)
    per_task: dict[str, dict] = {}
    written = 0
    try:
        with store.tx("tasks", "usage_ledger", actor="tokenmeter:writeback",
                      note="charge:writeback:batch") as tx:
            for tid in sorted(pend):
                got = meter._sync_task_usage(tx, tid)
                per_task[tid] = (dict(got) if isinstance(got, dict)
                                 else {"written": bool(got)})
                if per_task[tid].get("written"):
                    written += 1
    except Exception as exc:  # noqa: BLE001 - 见 docstring：刷失败不许打穿调用方
        with _PEND_LOCK:
            back = _PEND.setdefault(store, {})
            for tid, ent in pend.items():
                old = back.setdefault(tid, {"count": 0, "since": ent.get("since")})
                old["count"] = int(old["count"]) + int(ent.get("count") or 0)
            _MERGE_STATS["flush_failures"] += 1
        return {"flushed": 0, "rows_written": 0, "task_ids": sorted(pend),
                "per_task": per_task,
                "reason": f"刷回写失败（已放回攒批里等下一次）：{type(exc).__name__}: {exc}",
                "settle": settled}
    with _PEND_LOCK:
        _MERGE_STATS["flushes"] += 1
        _MERGE_STATS["rows_written"] += int(written)
    return {"flushed": len(pend), "rows_written": int(written),
            "task_ids": sorted(pend), "per_task": per_task, "reason": "",
            "settle": settled}
