"""记账失败的兜底：已经花掉的钱不许丢（待补行 + 账外日志）。

## 现场（`temp/myres3-anomalies/REPORT.md` §1 与 §9，只读取证）

真机 `my-research-3` 有 32 笔 `llm_call` 只在会话流上（`$0.056788` /
`1,617,937 tokens`），账本一行也没有。会话事件里它们是
`ledger.reason="charge_failed"`、`note="入账失败：StoreError: 获取 counters
的锁超时（30.0s）…"`。捕获那个异常的是 `llmseam._charge_ledger` 的
`except`：它把 `TokenMeter.charge_once` 的失败折成一句读数就返回 ——
读数说得清"这一笔没入账"，但钱从此只剩在会话流里，账本与预算都看不见它。

## 三层，顺序就是优先级

1. 重试：`charge_once` 走的是 `store.tx`，而取锁已经有 5 次退避 / 90 秒上界
   （`locktrace.acquire_lock`）。这一层不在本模块重写第二份；本模块只负责
   "重试也用尽之后"的那一步。
2. 待补行：重试仍失败 ⇒ 立刻在 `usage_ledger` 落一行带 `pending_writeback`
   记号的账（金额是这一笔真实的金额）。钱当场进账本，`tasks` 那一侧先不抄
   —— 于是"账上有、行上还没有"是一个看得见的格（`reconcile_usage` 的
   `pending_writeback` 与 `unbalanced`），下一次 flush 把行抄过去、再把记号摘掉。
3. 账外日志：连那一行都写不进去（锁 / 权限 / 盘满）⇒ 追加一行 JSONL 到
   `data/usage_pending.jsonl`。它自带一把私有锁（不进 `LOCK_ORDER`），不碰任何表；
   下一次 flush 走 `charge_once` 补记，用的是同一个 `idem_key` ——
   所以"补记"与"原本那一笔真的落了账"不会重复扣费。

## 为什么不用"重试次数加大"当唯一修法

重试是有限上界（90 秒），上界之外仍会失败。失败之后把这一笔丢掉，
等于把"这一次失败"折成"这一笔钱不存在"—— 三态纪律里最忌的那一折。
所以兜底的那一层必须存在，而且必须落在盘上（只在内存里记一笔"待补"
会随进程退出一起消失，那与丢掉没有区别）。

## 读数只有一个出口

`unsettled_reading(store)` 点名两份：账外还没进账本的（`open`）与进了账本、还带记号的
（`promoted`）。`modelcost.reconcile_usage` 把它们折成 `unrecorded` /
`pending_writeback` / `unbalanced` 三格，`unbalanced` 是"有没有没进账的钱"
那一格的唯一数字。
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any

from filelock import FileLock

from . import schema as S

__all__ = [
    "JOURNAL_NAME",
    "PENDING_MARK",
    "journal_path",
    "pending_entries",
    "unsettled_reading",
    "record_pending",
    "settle_pending",
]

#: 账本行 `note` 里的待补记号（按 `NOTE_SEP` 切出来的一个 token，不是子串）。
PENDING_MARK = "pending_writeback"

#: 账外日志的文件名（住在 `data/` 下、已登记进 `wellformed.naming.DATA_LEDGERS`）。
JOURNAL_NAME = "usage_pending.jsonl"

#: 私有锁的名字：以 `_` 开头，于是不会被当成某张表（`tx` 只按 `LOCK_ORDER` 拼名字）。
_LOCK_NAME = "_usage_pending.lock"

#: 账外日志的追加序号（只用于 `pending_id` 的可读性）。
_SEQ = 0
_SEQ_LOCK = threading.Lock()

#: 本线程正在补齐（防重入：补齐里再记账会又调回 flush）。
_SETTLING = threading.local()

#: 记号的拆分口径与 `tokenmeter.NOTE_SEP` 逐字同一份（惰性取，避免成环）。
def _note_sep() -> str:
    from .tokenmeter import NOTE_SEP

    return NOTE_SEP


def _note_tokens(note: Any) -> list[str]:
    """把 `note` 拆成 token（与 `tokenmeter.note_tokens` 同一口径）。"""
    return [t.strip() for t in str(note or "").split(_note_sep()) if t.strip()]


def journal_path(store: Any) -> Path:
    """账外日志的路径：`<工作区>/data/usage_pending.jsonl`。"""
    return Path(getattr(store, "data", Path(str(store)) / "data")) / JOURNAL_NAME


def _journal_lock(store: Any) -> FileLock:
    """账外日志自己的锁（与表锁无关：日志必须能在表锁全被占着时写进去）。"""
    locks = Path(getattr(store, "locks", Path(str(store)) / "data" / ".locks"))
    locks.mkdir(parents=True, exist_ok=True)
    return FileLock(str(locks / _LOCK_NAME), timeout=5.0)


def _next_pending_id() -> str:
    """一个可读的待补号：`pw-<pid>-<序号>`（跨进程不撞、按写入顺序可比）。"""
    global _SEQ
    with _SEQ_LOCK:
        _SEQ += 1
        return f"pw-{os.getpid()}-{_SEQ}"


def _append(store: Any, record: dict) -> None:
    """往账外日志追一行（`newline="\\n"` 是写盘纪律；fsync 之后才算落盘）。"""
    path = journal_path(store)
    path.parent.mkdir(parents=True, exist_ok=True)
    with _journal_lock(store):
        with open(path, "a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
            fh.flush()
            os.fsync(fh.fileno())


def _records(store: Any) -> list[dict]:
    """读账外日志（坏行跳过并计数：读侧不许因为一行坏了就整份读不出来）。"""
    path = journal_path(store)
    if not path.exists():
        return []
    out: list[dict] = []
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                text = line.strip()
                if not text:
                    continue
                try:
                    got = json.loads(text)
                except (json.JSONDecodeError, UnicodeDecodeError):
                    continue
                if isinstance(got, dict) and str(got.get("pending_id") or ""):
                    out.append(got)
    except OSError:
        return out
    return out


def pending_entries(store: Any) -> list[dict]:
    """还没补齐的待补条目（按 `pending_id` 折叠：最后一条状态说了算）。

    两份状态各有各的意思，合并成一份就是三态折叠：

    - `open`     —— 只落在账外日志里（账本里没有这一行）；
    - `promoted` —— 已经有账本行（带 `pending_writeback` 记号），只剩 `tasks` 那一侧没抄。

    `settled` 的不再返回。
    """
    first: dict[str, dict] = {}
    last: dict[str, dict] = {}
    for rec in _records(store):
        pid = str(rec.get("pending_id") or "")
        if not pid:
            continue
        first.setdefault(pid, rec)
        last[pid] = rec
    out: list[dict] = []
    for pid, head in first.items():
        state = str(last[pid].get("state") or "open")
        if state == "settled":
            continue
        merged = dict(head)
        merged["state"] = state
        usage_id = str(last[pid].get("usage_id") or head.get("usage_id") or "")
        if usage_id:
            merged["usage_id"] = usage_id
        out.append(merged)
    out.sort(key=lambda r: str(r.get("at") or ""))
    return out


def _charge_of(entry: dict) -> Any:
    """按待补条目重建那一笔 `Charge`（金额、归口、幂等身份都照原样）。"""
    from .tokenmeter import Charge

    return Charge(
        role=str(entry.get("role") or "unknown"),
        scope=str(entry.get("scope") or "reason"),
        tokens_in=int(entry.get("tokens_in") or 0),
        tokens_out=int(entry.get("tokens_out") or 0),
        usd=float(entry.get("usd") or 0.0),
        attempts=int(entry.get("attempts") or 1),
        task_id=(str(entry.get("task_id")) if entry.get("task_id") else None),
        note=str(entry.get("note") or ""),
    )


def _promote(store: Any, entry: dict) -> dict:
    """把待补条目落成一条账本行（带 `pending_writeback` 记号，不抄 `tasks`）。

    只声明 `usage_ledger`（+ `tx` 自己总会带的 `counters`）：这一笔要的只是
    "钱进账本"，而 `tasks` 那一侧正是下一次 flush 要补的东西。
    """
    from .tokenmeter import NOTE_SEP, TokenMeter

    key = str(entry.get("idem_key") or "")
    charge = _charge_of(entry)
    note = TokenMeter._note_for(charge)
    note = (note + (NOTE_SEP if note else "") + PENDING_MARK
            + NOTE_SEP + str(entry.get("pending_id") or "")
            + (NOTE_SEP + key if key else ""))
    at = str(entry.get("at") or S.now_iso())
    role = str(entry.get("role") or "unknown")
    with store.tx("usage_ledger", actor=f"chargefallback:{role}",
                  note="charge:pending") as tx:
        uid = tx.alloc_id("usage")
        row = TokenMeter._row_for(charge, uid=uid, at=at, note=note, idem_key=key)
        row.validate()
        tx.upsert("usage_ledger", row.to_dict(), note="charge:pending")
    return {"written": True, "usage_id": str(uid)}


def record_pending(store: Any, charge: Any, *, idem_key: str, note: str,
                   error: str) -> dict:
    """把一笔没入成账的花销记成"待补"（先账外日志、再账本行）。

    顺序不能颠倒：账本行可能正因为锁被占着才写不进去，而账外日志只抢一把私有锁
    —— 所以先把这一笔落进日志（崩了也还在），再去试账本那一行。
    返回 `{"pending_id", "journaled", "promoted", "in_ledger", "usage_id", "reason"}`。
    """
    entry = {
        "pending_id": _next_pending_id(),
        "at": S.now_iso(),
        "role": str(getattr(charge, "role", "") or "unknown"),
        "scope": str(getattr(charge, "scope", "") or "reason"),
        "task_id": (str(charge.task_id) if getattr(charge, "task_id", None) else None),
        "tokens_in": int(getattr(charge, "tokens_in", 0) or 0),
        "tokens_out": int(getattr(charge, "tokens_out", 0) or 0),
        "usd": round(float(getattr(charge, "usd_total", 0.0) or 0.0), 6),
        "attempts": int(getattr(charge, "attempts", 1) or 1),
        "idem_key": str(idem_key or ""),
        "note": str(note or ""),
        "error": str(error or ""),
        "state": "open",
    }
    out = {"pending_id": entry["pending_id"], "journaled": False, "promoted": False,
           "in_ledger": False, "usage_id": "", "reason": ""}
    if store is None:
        out["reason"] = "没有工作区可用 ⇒ 待补落不了盘（这一笔只剩会话流上的读数）"
        return out
    try:
        _append(store, entry)
        out["journaled"] = True
    except Exception as exc:  # noqa: BLE001 —— 账外日志也写不进去：如实说，不假装
        out["reason"] = (f"账外日志也写不进去（{type(exc).__name__}: {exc}）"
                         "⇒ 这一笔只剩会话流上的读数")
    try:
        promoted = _promote(store, entry)
    except Exception as exc:  # noqa: BLE001 —— 账本行写不进去是预期的一档（锁还在）
        out["reason"] = out["reason"] or (
            f"待补行没落成账本（{type(exc).__name__}: {exc}）⇒ 这一笔在账外日志里等下一次 flush")
        return out
    out["promoted"] = True
    out["in_ledger"] = True
    out["usage_id"] = str(promoted.get("usage_id") or "")
    try:
        _append(store, {"pending_id": entry["pending_id"], "state": "promoted",
                        "usage_id": out["usage_id"], "at": S.now_iso()})
    except Exception:  # noqa: BLE001 —— 日志那一行没了不影响账本这一行（读侧按账本记号兜）
        pass
    out["reason"] = "已落待补行（账本有、tasks 那一侧等下一次 flush 抄）"
    return out


def _clear_mark(store: Any, *, usage_id: str, pending_id: str) -> dict:
    """把账本行上的待补记号摘掉（只摘记号，金额与幂等键一个字不动）。"""
    mark = str(pending_id or "")
    with store.tx("usage_ledger", actor="chargefallback:settle",
                  note="charge:pending:settled") as tx:
        row = tx.find("usage_ledger", usage_id=str(usage_id))
        if row is None:
            return {"cleared": False, "reason": "row_not_found"}
        kept = [t for t in _note_tokens(row.get("note")) if t not in (PENDING_MARK, mark)]
        row["note"] = _note_sep().join(kept)
        tx.upsert("usage_ledger", row, note="charge:pending:settled")
    return {"cleared": True}


def _settle_one(store: Any, entry: dict) -> dict:
    """补齐一条：进了账本的就抄 `tasks` + 摘记号；只在日志里的就 `charge_once` 补记。"""
    from .chargebatch import writeback_now
    from .tokenmeter import TokenMeter

    tid = str(entry.get("task_id") or "")
    role = str(entry.get("role") or "")
    scope = str(entry.get("scope") or "reason")
    if str(entry.get("state") or "") == "promoted":
        uid = str(entry.get("usage_id") or "")
        if tid:
            writeback_now(store, tid, role=role, scope=scope)
        cleared = _clear_mark(store, usage_id=uid, pending_id=str(entry.get("pending_id")))
        if not cleared.get("cleared"):
            # 账本行不见了：钱已经不在账上 ⇒ 退回"账外"那一档，下一次 flush 重记。
            _append(store, {"pending_id": entry.get("pending_id"), "state": "open",
                            "at": S.now_iso(), "reason": cleared.get("reason")})
            raise RuntimeError(f"待补行的账本行不见了（usage_id={uid}）："
                               f"{cleared.get('reason')}")
        _append(store, {"pending_id": entry.get("pending_id"), "state": "settled",
                        "usage_id": uid, "at": S.now_iso()})
        return {"settled": True, "state": "promoted", "usage_id": uid}
    key = str(entry.get("idem_key") or "")
    got = TokenMeter(store).charge_once(_charge_of(entry), idem_key=key)
    uid = str(got.get("usage_id") or "")
    if tid:
        writeback_now(store, tid, role=role, scope=scope)
    # 这一档还有一种形态：账本行其实已经由 `_promote` 写下了，只是"已 promote"
    # 那条日志没落成（进程崩在两次追加之间）。`charge_once` 按同一个键判成
    # duplicate，钱一分不差，但记号还在那一行上 —— 这里顺手摘掉，
    # 否则 `pending_marks` 会永远多一行（读数不静默，但没人会去清）。
    row = next((r for r in store.rows("usage_ledger")
                if str(r.get("usage_id") or "") == uid), None)
    if row is not None and PENDING_MARK in _note_tokens(row.get("note")):
        _clear_mark(store, usage_id=uid, pending_id=str(entry.get("pending_id")))
    _append(store, {"pending_id": entry.get("pending_id"), "state": "settled",
                    "usage_id": uid, "at": S.now_iso()})
    return {"settled": True, "state": "open", "usage_id": uid}


def settle_pending(store: Any) -> dict:
    """把待补条目补齐（下一次 flush 的观察点调它；不抛，失败如实回读数）。

    重入闸：本线程已经持着任意表锁时不补（补齐要开事务，在锁里再开一笔就是
    同线程重入；只查 tasks/usage_ledger 会漏掉 E 的 experiments/conjectures/
    counters 外层事务 ⇒ 读 hook 触发 charge 重入 —— 2026-12-19 真机）。
    返回 `{"settled", "still_open", "skipped", "errors"}`。
    """
    out = {"settled": 0, "still_open": 0, "skipped": "", "errors": []}
    if getattr(_SETTLING, "on", False):
        out["skipped"] = "本线程正在补齐（防重入）"
        return out
    try:
        from .chargebatch import thread_holds_any

        if thread_holds_any():
            out["skipped"] = "本线程持着 store 表锁 ⇒ 这次不补（在锁内再开一笔就是重入）"
            return out
    except Exception:  # noqa: BLE001 —— 锁读数是可选的；读不到不改变"要不要补"
        pass
    entries = pending_entries(store)
    if not entries:
        return out
    _SETTLING.on = True
    try:
        for entry in entries:
            try:
                _settle_one(store, entry)
                out["settled"] += 1
            except Exception as exc:  # noqa: BLE001 —— 一条补不上不许拖垮其余的
                out["errors"].append(
                    f"{entry.get('pending_id')}: {type(exc).__name__}: {exc}")
        out["still_open"] = len(pending_entries(store))
    finally:
        _SETTLING.on = False
    return out


def _marked_rows(store: Any) -> list[dict]:
    """账本里还带 `pending_writeback` 记号的行（读侧点名用；对账不是热路径）。"""
    out = []
    for row in store.rows("usage_ledger"):
        if PENDING_MARK in _note_tokens(row.get("note")):
            out.append(row)
    return out


def _bucket(items: list[dict], *, usd: float, tokens: int) -> dict:
    """一份点名的读数：行数 / 钱 / token / 逐条。"""
    return {"rows": len(items), "usd": round(float(usd), 6), "tokens": int(tokens),
            "items": items}


def unsettled_reading(store: Any) -> dict:
    """待补的读数（不抛：读不出来记进 `problems`，不折成 0）。

    `open` 与 `promoted` 是两份（三态不折叠）：前者连账本行都没有，
    后者钱已经在账本上、只欠 `tasks` 那一侧。`marked` 是账本里带记号的行
    （`promoted` 那一批都在里面；多出来的说明日志与账本不一致）。
    """
    out: dict[str, Any] = {"journal_path": str(journal_path(store)), "problems": []}
    try:
        entries = pending_entries(store)
    except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"
        out["problems"].append(f"待补日志读不出来：{type(exc).__name__}: {exc}")
        entries = []
    opened = [e for e in entries if str(e.get("state") or "open") == "open"]
    promoted = [e for e in entries if str(e.get("state") or "") == "promoted"]

    def _items(rows: list[dict]) -> list[dict]:
        return [{"pending_id": str(e.get("pending_id") or ""),
                 "task_id": str(e.get("task_id") or ""),
                 "role": str(e.get("role") or ""),
                 "usd": round(float(e.get("usd") or 0.0), 6),
                 "tokens": int(e.get("tokens_in") or 0) + int(e.get("tokens_out") or 0),
                 "usage_id": str(e.get("usage_id") or ""),
                 "error": str(e.get("error") or "")} for e in rows]

    out["open"] = _bucket(_items(opened),
                          usd=sum(float(e.get("usd") or 0.0) for e in opened),
                          tokens=sum(int(e.get("tokens_in") or 0)
                                     + int(e.get("tokens_out") or 0) for e in opened))
    out["promoted"] = _bucket(_items(promoted),
                              usd=sum(float(e.get("usd") or 0.0) for e in promoted),
                              tokens=sum(int(e.get("tokens_in") or 0)
                                         + int(e.get("tokens_out") or 0) for e in promoted))
    try:
        marked = _marked_rows(store)
    except Exception as exc:  # noqa: BLE001 —— 同上：如实记，不折成"没有记号"
        out["problems"].append(f"账本记号读不出来：{type(exc).__name__}: {exc}")
        marked = []
    out["marked"] = _bucket(
        [{"usage_id": str(r.get("usage_id") or ""), "task_id": str(r.get("task_id") or ""),
          "role": str(r.get("role") or ""), "usd": round(float(r.get("usd") or 0.0), 6),
          "tokens": int(r.get("tokens_total") or 0)} for r in marked],
        usd=sum(float(r.get("usd") or 0.0) for r in marked),
        tokens=sum(int(r.get("tokens_total") or 0) for r in marked))
    out["task_ids"] = sorted({str(e.get("task_id") or "") for e in entries} - {""})
    return out
