# -*- coding: utf-8 -*-
"""判据夹具：`SummonHandle` 的替身 —— 一个"永远不落定"的子句柄。

## 它替什么

`AgentLoop._child_handles` 里每一笔记账的形状是
`{"kind": "summon", "handle": <句柄>, "wait": <可调用>, ...}`，而 `_children_running()`
按 `kind` 分两路认编号：

- `summon_many` ⇒ `handle.running()`（一批的集合）；
- 其余（`summon`）⇒ `getattr(handle, "task_id", None)` 且 `not handle.done()`
  （`agent_loop.py::_children_running`）。

所以这个替身必须提供 `task_id` / `done()` / `running()` / `wait()` / `result()` 五格 ——
其中 `task_id` 是产品契约（`getattr` 读的），不是"某个类恰好叫这个名字"。

## 为什么住在单独一个模块里

有一条判据钉的是「`task_id` 的裸赋值只许出现在秘书的绑定点」。它的预筛面按
"这份源码提到秘书"取（ASCII 那三个词：类名 / 小写名 / 那个构造函数的入口名）——
近似前提是"只有提到秘书的模块才可能持有秘书"。用到本替身的两份判据都在聊
lifeline / 收件箱那一套，因此它们会提到秘书；替身本身却与秘书无关
（它只被 `_children_running` 通过 `getattr` 读一格编号）。把它留在那两份判据里，
等于让预筛把"一个句柄替身"当成"一个秘书的裸赋值"。

本模块不持有、也不构造任何秘书对象，只定义这一个句柄替身 —— 于是它落在预筛面之外，
判据一个字没动（口径仍是"提到秘书的模块里不许有 `task_id` 裸赋值"）。

## 它没替代什么

只替代"一个还在跑、永远不落定的子"。`done()` 永远假、`result()` 抛 —— 那是刻意的：
它要造的就是"父一直留在等子那一格"这个现场。
"""
from __future__ import annotations

import threading
from typing import Any


class RunningChild:
    """一个永远不落定的子句柄（现场：父因此留在 `_wait_for_children` / 挂机里）。

    `entered` 给了就在第一次 `wait()` 时置位：有的判据靠它确认"父真的进到了等子那一格"
    （`_wait_for_children` 是那个判据打了桩的落点），不给就只是等。
    """

    def __init__(self, task_id: str, entered: threading.Event | None = None) -> None:
        self.task_id = str(task_id)
        self._entered = entered
        self._done = threading.Event()

    def done(self) -> bool:
        """永远不落定：这个子就是"父要一直等"的那个现场。"""
        return self._done.is_set()

    def running(self) -> list[str]:
        """`summon_many` 那一路读的口（单个句柄用不到，同形保留）。"""
        return [] if self._done.is_set() else [self.task_id]

    def wait(self, timeout: float) -> bool:
        if self._entered is not None:
            self._entered.set()
        return self._done.wait(max(0.0, float(timeout)))

    def result(self) -> Any:
        raise RuntimeError("夹具：这个子不会落定（它就在造「父一直在等」）")
