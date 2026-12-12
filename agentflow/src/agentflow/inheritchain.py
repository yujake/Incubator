# -*- coding: utf-8 -*-
"""继承链：从一个工作区按 `data/inherit-ledger.json` 走出它的祖先工作区。

## 为什么要有单独一处

`data/inherit-ledger.json` 的 `sources` 只记「这一趟继承时从哪个工作区拷了什么」，
一次继承只看得见上一代。而历史行的撤销事件、任务台账可能落在更早的一代：
`projects/my-research-4` 的 27 条 voided 行是 `-1 ← -2 ← -3` 三代继承搬过来的，
它们的 `voided_at` 在 2026-12-08 / 09 / 10，而 `my-research-3` 的 `events.jsonl`
起点是 2026-12-12T10:52:13 —— 那一代的撤销记录在 `my-research-1` / `my-research-2` 里。

所以「按 voided_at 找那一次撤销」这件事必须先回答「去哪一份盘上找」。链的走法只有
这一处实现：沿 `sources` 的键往上走，遇到没有 `data/events.jsonl` 的就不再往上
（没有事件日志的一代判不了，不是「这一代没有撤销」）。

读侧只读：本模块不写任何文件，也不改任何表。
"""
from __future__ import annotations

import json
from pathlib import Path

#: 继承台账的落点。
LEDGER_REL = "data/inherit-ledger.json"
#: 往上走的最大代数（防环，也给「链有多长」一个上界；实测这条链是 3 代）。
MAX_HOPS = 6


def sources_of(root: str | Path) -> list[Path]:
    """这一份工作区继承自哪几份（`inherit-ledger.json` 的 `sources` 键；读不到 ⇒ []）。

    只回目录存在的源：台账里记着一个已删的源，是「那一代的盘不在了」——
    调用方据此写「判不了」，而不是当成「没有源」。
    """
    ledger = Path(root).expanduser() / LEDGER_REL
    if not ledger.is_file():
        return []
    try:
        data = json.loads(ledger.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    out: list[Path] = []
    for key in (data.get("sources") or {}):
        path = Path(str(key)).expanduser()
        if path.is_dir():
            out.append(path)
    return out


def chain(root: str | Path, *, source: str | Path = "") -> list[Path]:
    """`[本工作区, 上一代, 再上一代, …]`（最近的在先；只收盘还在的那几代）。

    给了 `source` 就把那一份插在本工作区后面当第一代（`--from` 点名的源优先，
    不再按台账猜）；那一份不在盘上 ⇒ 只回本工作区（调用方据此说「源没读到」）。
    """
    start = Path(root).expanduser().resolve()
    first = Path(str(source)).expanduser().resolve() if str(source or "").strip() else None
    out = [start]
    if first is not None and first != start:
        if not first.is_dir():
            return out
        out.append(first)
    seen = {str(p).lower() for p in out}
    for _ in range(MAX_HOPS):
        nxt = None
        for candidate in sources_of(out[-1]):
            resolved = candidate.resolve()
            if str(resolved).lower() in seen:
                continue
            if not (resolved / "data" / "events.jsonl").is_file():
                continue
            nxt = resolved
            break
        if nxt is None:
            break
        seen.add(str(nxt).lower())
        out.append(nxt)
    return out


def has_events(root: str | Path) -> bool:
    """这一代有没有可复算的事件日志（没有 ⇒ 撤销那一刻查不到，不是「没有撤销」）。"""
    return (Path(root).expanduser() / "data" / "events.jsonl").is_file()
