# -*- coding: utf-8 -*-
"""通知类板项的层级：子任务深度 = 父任务深度 + 1（唯一实现）。

2026-12-22（O10 根因）：V 的判词/签落通知（`vreviews._deliver`）、H 的审校判词通知
（`hreviews`）与稿转交叫醒（`manuscripthandover._wake_handover`）都把
`parent_task_id` 指向「当前父任务」（可能是 depth 2/3 的 F/B 子任务），却把
`depth` 写死成调用方默认的 1 ⇒ `verify_all` 报 `task_depth_discontinuous`（O9 52 条、
O10 29 条）。深度只能从父任务行现读，不能由通知方猜。
"""
from __future__ import annotations

from typing import Any


def child_depth(conductor: Any, parent_task_id: Any, *, fallback: Any = 1) -> int:
    """父任务行存在 ⇒ `max(1, 父.depth) + 1`；读不到 ⇒ 原 fallback（不猜）。"""
    pid = str(parent_task_id or "").strip()
    base = max(1, int(fallback or 1))
    if not pid or conductor is None:
        return base
    try:
        rows = conductor._tasks()
    except Exception:  # noqa: BLE001 —— 读不到父行不带走通知（退回旧值）
        return base
    for row in rows or ():
        if str((row or {}).get("task_id") or "") == pid:
            try:
                return max(1, int((row or {}).get("depth") or 1)) + 1
            except (TypeError, ValueError):
                return base
    return base
