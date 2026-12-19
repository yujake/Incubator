# -*- coding: utf-8 -*-
"""假 pending / 假 block 的自愈：`item_state="done"` 的板项行必须同时是 `status="done"`。

2026-12-20 orientation-2 实盘：tasks 里 384 行 `item_state=done` 而 `status=pending`
（ack 340 / work 44）；旧 `stopctl.block_remaining_tasks` 只看 `status`，把这批已完成
行也翻了 `status=block`（423 行 block，其中 384 行 item_state=done）。读 status 的人
把它们当未终态，`conductor.patrol`/监控/收口计数都被污染。

本模块只做两件事（同一判据，写侧与自愈共用）：
- :func:`done_row_patch`：给一行 `item_state=done` 而 status 未 done 的板项算出终态补丁；
- :func:`heal_done_task_rows`：一次事务把盘上这类行收成 status=done（幂等；无行则零写）。
写入值是 schema 既有词表：`outcome=voided`（item_close=expired）/`ok`（其余）；
`ended_at` 原有则保留；expired 且 expects 非空的按 void 口径清空并记 `expects_was`。
"""
from __future__ import annotations

from typing import Any, Mapping

from . import schema as S


def done_row_patch(row: Mapping[str, Any], *, at: str = "") -> dict[str, Any] | None:
    """`item_state=done` 且 status 未 done ⇒ 返回补丁后的整行（只补终态列）；否则 None。"""
    if str(row.get("item_state") or "") != "done":
        return None
    if str(row.get("status") or "") == "done":
        return None
    new = dict(row)
    new["status"] = "done"
    if not str(new.get("ended_at") or ""):
        new["ended_at"] = str(at or S.now_iso())
    if not str(new.get("outcome") or ""):
        new["outcome"] = "voided" if str(new.get("item_close") or "") == "expired" else "ok"
    if str(new.get("item_close") or "") == "expired" and str(new.get("expects") or ""):
        new["expects_was"] = str(new.get("expects") or "")
        new["expects"] = ""
    return new


def heal_done_task_rows(store: Any, *, actor: str = "framework",
                        note: str = "heal:done-cascade") -> dict[str, Any]:
    """自动把盘上 `item_state=done` 而 status 未 done 的板项行收成 `status=done`。

    三态：`checked=True, healed=N`（0 也是查过的结论）；`checked=False` + reason。
    只改终态列，不碰 item_state / item_close / expects（expired 清 expects 的除外）。
    """
    out: dict[str, Any] = {"checked": False, "healed": 0, "ids": [], "reason": ""}
    if store is None:
        out["reason"] = "没有 store ⇒ 假 pending 没查"
        return out
    try:
        rows = [dict(r) for r in store.rows("tasks")]
    except Exception as exc:  # noqa: BLE001 —— 读不到就如实报没查成
        out["reason"] = f"tasks 读不到（{type(exc).__name__}: {exc}）"
        return out
    at = S.now_iso()
    plan = []
    for r in rows:
        p = done_row_patch(r, at=at)
        if p is not None:
            plan.append(p)
    if not plan:
        out.update(checked=True, healed=0, ids=[])
        return out
    ids: list[str] = []
    try:
        with store.tx("tasks", actor=actor, note=note) as tx:
            cur = {str(r.get("task_id") or ""): dict(r) for r in tx.rows("tasks")}
            for p in plan:
                tid = str(p.get("task_id") or "")
                have = cur.get(tid)
                if have is None or str(have.get("item_state") or "") != "done" \
                        or str(have.get("status") or "") == "done":
                    continue
                fresh = done_row_patch(have, at=at)
                if fresh is None:
                    continue
                task = S.Task(**{k: v for k, v in fresh.items()
                                 if k in S.Task.__dataclass_fields__})
                task.validate()
                tx.upsert("tasks", task.to_dict(), note=note)
                ids.append(tid)
    except Exception as exc:  # noqa: BLE001 —— 写不成如实报，不冒充已收
        out.update(checked=False, healed=0, ids=[],
                   reason=f"假 pending 自愈没写成（{type(exc).__name__}: {exc}）")
        return out
    out.update(checked=True, healed=len(ids), ids=ids)
    return out
