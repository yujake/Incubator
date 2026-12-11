# -*- coding: utf-8 -*-
"""「这是你第 N 次猜一个不存在的脚本名」：N 从会话事件里现算。

## 为什么要有它（2026-12-11，真机 my-research-1 的 12 条 E 侧拒信）

拒信已经列出程序目录里真实的名字（`pathhints.disk_hint`），但一次拒信只教一次：
模型换一个名字再猜，拒信与上一次逐字同形，它读不出自己已经在同一个坑里第 N 次。
这一格把 N 从盘上的会话事件里现算出来，写进拒信。

## 口径

- 「同类拒信」= `agent_step` 事件 `result.error` 里同时出现 `跑脚本之前就拒` 与
  `脚本不存在`。两个记号与 `run_experiment` 抛出的那一句同源（`PREFLIGHT_REFUSAL`
  与拒信正文），本模块只读这几个字，不重写一套判据。
- N 是「当前这一次」的序号：已落盘的同类拒信条数 + 1（当前这一条还没落盘）。
- 三态，不许折平：会话目录不存在 = 查过了、0 条（N = 1）；工作区不存在、
  一个会话文件都读不明白、或存在坏行 = 读不出（返回 `None`，调用方不写这一句）。
  坏行也算读不出：坏的那一行可能正是上一条同类拒信，按剩下的行数报会报小。
"""
from __future__ import annotations

from typing import Any

#: 跑前拒的稳定记号（`agent_e.run_experiment.PREFLIGHT_REFUSAL` 的正文）。
PREFLIGHT_MARK = "跑脚本之前就拒"

#: 脚本名不存在那一档的稳定记号（`run_experiment` 的拒信正文）。
MISSING_SCRIPT_MARK = "脚本不存在"


def prior_guesses(root: Any) -> int | None:
    """这个工作区里已经落盘的同类拒信条数；读不出 ⇒ `None`（三态）。"""
    from .. import sessions as SS

    try:
        records, reading = SS.read_all_sessions(root)
    except Exception:  # noqa: BLE001 - 读不出的任何形态都归"没查成"
        return None
    if not isinstance(reading, dict) or not reading.get("checked"):
        return None
    if reading.get("bad_lines") or reading.get("unreadable_files"):
        return None
    seen = 0
    for event in records:
        if not isinstance(event, dict) or event.get("kind") != "agent_step":
            continue
        result = event.get("result")
        if not isinstance(result, dict):
            continue
        text = str(result.get("error") or result.get("detail") or "")
        if PREFLIGHT_MARK in text and MISSING_SCRIPT_MARK in text:
            seen += 1
    return seen


def guess_note(root: Any) -> str:
    """拒信里那半句「这是你第 N 次…」；读不出 ⇒ 空串（不写这一句）。"""
    prior = prior_guesses(root)
    if prior is None:
        return ""
    return f"这是你第 {prior + 1} 次猜一个不存在的脚本名。"
