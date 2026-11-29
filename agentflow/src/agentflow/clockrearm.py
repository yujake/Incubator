# -*- coding: utf-8 -*-
"""延后重挂：全表对账里"到点了但没投成"的那几条，清完热表之后再放回热表。

## 这个模块为什么存在

2026-11-29 收口 I：上一路 `close-h-clock` 给 `clockfire.fire_due` 的全表对账
收尾补了一句"被推迟的那几条要重新进热表"，`clockfire.py` 因此 789 → 825 行，
越过 800 行软基线（业主口径：不许抬基线，只拆）。`_rearm_deferred` 与"到点那一
整层"只共享一个簿记方法 `TimerBook.mark_hot`，不碰 `_DUE_HANDLER` / `_FIRE_LOCK`
这类进程级可变量 ⇒ 整段搬得出来。

## 装了什么

`_rearm_deferred`（一条循环：逐条 `bucket.mark_hot(timer)`）。`clockfire` 在导入处
按名字回引（`from .clockrearm import _rearm_deferred`），`fire_due` 里的调用点
一个字没改，`dir(clockfire)` 的公开面不变。

## 依赖与可变量

只向下 import `clocktimer`（`Timer` / `TimerBook` 的定义处）；本模块没有模块级
可变量。依赖方向单向：`clockfire` → 本模块 → `clocktimer`，不成环。
"""

from __future__ import annotations

from typing import Iterable
from .clocktimer import Timer
from .clocktimer import TimerBook


def _rearm_deferred(bucket: TimerBook, timers: Iterable[Timer]) -> None:
    """全表对账里"到点了但没投成"的那几条，清完热表之后再放回热表。

    ## 为什么必须有这一句（2026-11-29 实测的盲区，不是推测）

    全表对账的收尾是 `clear_hot()`：对账把每一条都判过一遍，热表（"判过、还没投"）
    就没意义了。可是没投成的那几条仍然是到点的（"谁的谁投"挡下、没有到点动作、
    到点动作推迟、到点动作抛了）—— 堆路径在这件事上是对的：`pop_due` 之后没投成
    就 `mark_hot`（`fire_due` 里那两处），下一拍只按热表投，O(候选数)。

    全表对账这一支此前漏了同一句，于是被推迟的那一条同时不在热表、也不在堆里
    （纯 `task:<号>` 的等待没有钟点，`due_epoch` 为 None ⇒ 它根本不进堆，
    `heap_size=0`），下一拍 `can_early_exit` 只看见"下次对账还有 30 秒" ⇒ 早退 ⇒
    那一条要等下一次补偿对账才再被看见。

    ## 现场读数（`temp/closeH/REPORT.md`，探针 `temp/closeH/probe_gate.py`）

    - 现场：`test_a_child_waiter_is_only_delivered_by_its_owner_pump`，
      同一进程连跑 4 趟红 1 趟（全量 #82 那次红的就是这一趟）；
    - 红的形态：第一拍（别人的步进点）正确判 `deferred`，第二拍（收件人自己）
      报 `fired=[]`、`deferred=[]`、`hot_count=0`、`heap_size=0`、`early=true`；
    - 为什么是"偶发"：`needs_full_scan` 有一条"这一拍与上一次判定之间单调计数没走动
      ⇒ 照旧全扫"。Windows 的 `time.monotonic()` 实测分辨率 15.6ms ⇒ 两拍落在同一个
      tick 里就退化成全扫（盲区被绕过、看起来绿），跨过 tick 就走非全表路径（红）。
      真实进程里两拍相隔以秒计 ⇒ 这个盲区在真机上必然出现，红只是把它抓了出来。
    """
    for timer in timers:
        bucket.mark_hot(timer)
