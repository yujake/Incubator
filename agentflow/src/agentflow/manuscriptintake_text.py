# -*- coding: utf-8 -*-
"""手稿切节的纯函数（从 `manuscriptintake.py` 逐字搬出；入口在原位按名字回引）。

为什么单独成文件：`manuscriptintake.py` 顶在 800 行软基线上，业主口径是「不许抬
体量软基线」⇒ 把「入参归一 / 取某一节 / 稿头那一段 / 行号区间 / 文本 sha」这五件
纯函数搬出来。它们只依赖 `depsection` 与 `hashlib`：不碰盘、不碰台账、不读模型。

搬的是字节：五件的函数体与 docstring 一个字没改（`temp/closeE/probe_equiv.py`
按 AST 逐名对拍，行号归一后 dump 相同）。
"""

from __future__ import annotations

import hashlib
from typing import Any, Sequence

from . import depsection as _DS


def _normalise(text: Any) -> tuple[str | None, str]:
    """入参 ⇒ `(规范化后的文本 或 None, 为什么读不出)`。

    三态纪律：`None` / bytes / 非字符串不是"空文本"，是 unreadable。空串是合法的
    "稿里什么都没有"，会走 `absent` 那一支（每一节都不在）。
    """
    if text is None:
        return None, "没有稿正文（None）⇒ 这一格没读到，不是「稿里没有这一节」"
    if isinstance(text, (bytes, bytearray)):
        return None, "稿正文是字节串而不是文本 ⇒ 这一格没读到（不猜编码）"
    if not isinstance(text, str):
        return None, (f"稿正文是 {type(text).__name__} 而不是文本 ⇒ "
                      "这一格没读到（不把它读成空稿）")
    return text.replace("\r\n", "\n").replace("\r", "\n"), ""


def _section(text: str, heading: str) -> tuple[list[tuple[int, str]], int]:
    """取某一节的正文行 ⇒ `([(行号, 原文)], 标题所在行号)`；没有这一节 ⇒ `([], 0)`。

    唯一实现是 :func:`depsection.section_lines`。
    标题行必须逐字以 `heading` 开头（后面可以跟括号说明或空白）；节从标题下一行开始、
    到下一个同级或更高级的标题或文末为止，`### ` 及更深的小标题算节内内容。
    入参已由 :func:`_normalise` 规范过换行，所以这里直接交给它。
    """
    body, start = _DS.section_lines(text, heading)
    return list(body), start


def _head_lines(text: str) -> list[tuple[int, str]]:
    """第一个二级标题（`## 小节`）之前的行（稿头元信息只在那一小段里认）。

    为什么不是"第一个 `#`"：e-num 稿以一级标题 `# E 的数值实验手稿：…` 开头，稿头
    元信息在它下面、`## 命题` 上面；按"任何 `#`"停会把标题下面那一段整段漏掉。
    """
    out: list[tuple[int, str]] = []
    for index, line in enumerate(text.split("\n"), 1):
        if line.strip().startswith("##"):
            break
        out.append((index, line))
    return out


def _span(heading_line: int, body: Sequence[tuple[int, str]]) -> list[int]:
    """一节在稿里的行号区间（闭区间）；空节 ⇒ 只有标题那一行。"""
    return [int(heading_line), int(body[-1][0]) if body else int(heading_line)]


def _sha(text: Any) -> str:
    """文本的 sha256（与 `verifications.text_sha` 同一把尺：不 strip、不加换行）。"""
    return hashlib.sha256(str(text or "").encode("utf-8")).hexdigest()
