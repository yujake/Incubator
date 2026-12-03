# -*- coding: utf-8 -*-
"""父代理已到终态时，把它名下「从没被领走」的子任务一并作废（唯一的机械实现）。

## 为什么需要（2026-12-03 真机 `paper-rewrite-4` 的收工门）

那一趟 `retire 不干净` 一直是 blocker，收工门因此恒 `can_close=false`，`final` 被拒到上限
（`final_refused`、`outcome=no_result`）。盘上的事实：626 条 `pending` 任务里 604 条的父行
已经是终态（`done` / `retired` / `voided`）。父代理（F/B）派完子任务就交 final 了，那些
子任务「再也没有任何执行者」：

- 派活只发给直接子代理，执行者就是那个父自己；父的 run 结束后没人再领；
- 它们留在 `tasks` 里是 `pending`，于是收工门按"名下还有未消项"判这一支不干净；
- 父已经销号，连"让父去 void 它们"这条路都不存在了。

## 口径（业主 2026-12-02「能现算就系统维护 + 告知」）

"这条子任务还能不能被领走"是「能现算」的事实（父已终态 ⇒ 领不走了），所以由框架在父落终态
那一刻一并处置，而不是等 M 事后逐条 void（那一趟 M 试过，量太大、来不及）。

## 落成什么形状（都按 `schema.Task.validate` 的受控词表）

`status` 的枚举里没有 `voided`，所以作废写成它真实的样子：

- `status="cancelled"` + `outcome="cancelled"`（`validate` 只允许这两格配 cancelled）+ `ended_at=<父落终态那一刻>`；
- `detail` 写清"父 <号> 以 <状态> 收尾时这一项还没被领走"；
- 板项那一轴（`kind` 非空的行）一并收口：`item_state="done"` + `item_close="expired"`
  （`ITEM_CLOSES` 的第三档就是"到期作废"，与 `conductor.void_items` 同词）；
- `inputs` 追加 `void:parent_terminal:<父号>@<父终态>`（事后能回答"谁作废的、为什么"）。

## 三态

- 父还在跑 ⇒ 什么都不做（`checked=True, voided=0`，这不是"查不成"）；
- `tasks` 读不成 ⇒ `checked=False`（读不成 ≠ 没在跑），「不写任何行」；
- 幂等：第二次调用不会再动任何行（它们已经不是 `pending`）。

## 留痕

回执 `{"checked","voided","ids","parent_status","why"}` 由调用方写进 `finish` 的会话事件
（`task_end.orphans_voided` / `orphan_ids`）。
"""

from __future__ import annotations

from typing import Any

#: 这些父状态意味着"它名下再也不会有人来领 pending 了"。
TERMINAL_PARENT_STATUSES: tuple[str, ...] = ("done", "retired", "voided", "failed", "cancelled")

#: 作废行的 `detail`：一句话说清谁走的时候留下了它。
VOID_DETAIL = "父 {parent} 以 {status} 收尾时这一项还没被领走（派活只发给直接子代理）⇒ 框架作废"


def void_orphan_children(tx: Any, *, task_id: str, parent_status: str,
                         at: str) -> dict[str, Any]:
    """把 `parent_task_id == task_id` 且仍是 `pending` 的子行作废（在父的同一事务里）。

    `tx` 是本仓库的 :class:`agentflow.store.Tx`（`rows` / `upsert` 两个口）。本函数只读
    一次 `tasks`、只写被作废的那几行；不做别的 I/O。
    """
    out: dict[str, Any] = {"checked": True, "voided": 0, "ids": [],
                           "parent_status": str(parent_status), "why": ""}
    if str(parent_status) not in TERMINAL_PARENT_STATUSES:
        # 父还在跑：它的子任务仍可能被领走 —— 这一档什么都不做，且不是"查不成"。
        return {**out, "why": f"父状态 {parent_status} 不是终态 ⇒ 子任务仍可能被领走"}
    try:
        rows = tx.rows("tasks")
    except Exception as exc:  # noqa: BLE001 —— 读不成 = 没查成（不写任何行）
        return {**out, "checked": False,
                "why": f"tasks 读不成（{type(exc).__name__}: {exc}）⇒ 没查成，不写任何行"}
    for row in rows:
        if str(row.get("parent_task_id") or "") != str(task_id):
            continue
        if str(row.get("status") or "") != "pending":
            continue
        updated = dict(row)
        updated["status"] = "cancelled"
        updated["outcome"] = "cancelled"
        updated["ended_at"] = str(at or "")
        updated["detail"] = VOID_DETAIL.format(parent=task_id, status=parent_status)
        # 板项那一轴：`kind` 非空的行才在板上；作废按"到期"收口（与 void_items 同词）。
        if str(updated.get("kind") or "").strip():
            updated["item_state"] = "done"
            updated["item_close"] = "expired"
        traces = list(updated.get("inputs") or [])
        trace = f"void:parent_terminal:{task_id}@{parent_status}"
        if trace not in traces:
            traces.append(trace)
        updated["inputs"] = traces
        tx.upsert("tasks", updated, note="void:parent_terminal")
        out["voided"] += 1
        out["ids"].append(str(row.get("task_id") or ""))
    return out
