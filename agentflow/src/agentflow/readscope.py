# -*- coding: utf-8 -*-
"""一次调用内的读快照（同一次读里，全工作区级的扫描只做一遍）。

## 为什么需要它

`researchpending.pending_reading` 每拍都要问「哪些稿已登记、V 签还没到」。
那一格复用 `agent_f.pending.unsubmitted_reading`，而它逐份稿调
`lifecycle.state_of_manuscript` —— 后者会调 `vsigns.signed_table` 与
`v_pending_read.pending_rows`。这两个读口都是全工作区扫描：

- `pending_rows` 读 `verifications/pending/*.jsonl` 里的每一份；
- `signed_table` 读 `out/vsigns/*.json` 里的每一份，并对每一份问一次
  `sign_pathology`（它会重算 `verifications/` 的指纹，逐个 `stat`）。

真机 `projects/my-research-1` 的读数（2026-12-09）：230 份稿、86 份 pending 台账、
29 份签 —— 于是每一拍的读量是 `230 × (86 + 29 × 100)` 量级的文件读取/`stat`；
单拍实测 > 5 分钟（CPU 800 秒、5 分钟无会话写入的那个现场）。这不是死循环，
而是"每拍都把全工作区重读一遍"的平方级放大。

## 口径

这一层只提供一次调用内的记忆：`scope()` 开一个快照，`remember(key, factory)`
在同一个快照里只执行一次 `factory`。快照退出即整体丢弃 —— 不做跨拍缓存，
于是"盘上刚写了什么、下一拍就读不到"这类陈旧读数不会出现。

三态：没有快照时 `remember` 直接执行 `factory`（改前的行为一个字不变）；
快照里 `factory` 抛异常时不记忆（下次还会重试），异常原样上抛。

## 不做的事

- 不碰任何写路径，也不决定"什么算新鲜"；
- 不跨进程：同一进程里各线程各开各的快照（`ContextVar` 是线程/协程隔离的）。
"""
from __future__ import annotations

from contextvars import ContextVar
from typing import Any, Callable, Iterator
from contextlib import contextmanager

#: 当前线程/协程里正在用的快照；`None` = 没有快照（逐次执行）。
_SCOPE: ContextVar["_Scope | None"] = ContextVar("agentflow_read_scope", default=None)


class _Scope:
    """一个快照：键 → 已经算好的值。只在 :func:`scope` 的生命期内存在。"""

    __slots__ = ("memo",)

    def __init__(self) -> None:
        self.memo: dict[Any, Any] = {}


def current() -> _Scope | None:
    """当前的快照（没有就 `None`）。判据用它确认"这一层确实进过快照"。"""
    return _SCOPE.get()


@contextmanager
def scope() -> Iterator[_Scope]:
    """开一个读快照；已经在快照里就复用外层那一个（嵌套不另起）。

    为什么嵌套要复用：`unsubmitted_reading` 可能在另一个已经开了快照的读口里被调
    （例如收工门的同一个读数）。另起一个会让外层的记忆全部作废，等于没开。
    """
    existing = _SCOPE.get()
    if existing is not None:
        yield existing
        return
    fresh = _Scope()
    token = _SCOPE.set(fresh)
    try:
        yield fresh
    finally:
        _SCOPE.reset(token)


def remember(key: Any, factory: Callable[[], Any]) -> Any:
    """在快照里只算一次 `factory()`；没有快照就直接算（改前行为）。

    `factory` 抛异常时不记忆：异常是"这次没查成"，下一次同一快照里再问同一个键
    仍会重试 —— 把失败记住会把一次瞬时 IO 错折成整拍的"读不到"。
    """
    snap = _SCOPE.get()
    if snap is None:
        return factory()
    if key not in snap.memo:
        snap.memo[key] = factory()
    return snap.memo[key]
