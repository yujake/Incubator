# -*- coding: utf-8 -*-
"""路径类拒信共用的一件小事：把「盘上这一层现在有什么」写成可照抄的一行。

## 为什么需要它

真机 `projects/my-research-1`（2026-12-08 18:49 至 12-09 07:30）里，路径类拒信
共 41 条：E 有 12 次拿没写过的脚本名去 `fs.read` / `fs.search`，B / V / D 有 18 次
把命题号、文献号或族目录当路径。拒信只写「不存在」时，下一拍往往还是同一个猜法
—— 模型手上没有任何一处写着「这一层实际有哪几个名字」。

这里只做一件事：找到最近的、盘上真的存在的祖先，把它下面真实的条目名列出来，
并把 `fs.list` 的调用写成可以直接照抄的一行。它不判对错，也不改任何闸的宽严。

## 口径

- 只列名字，不列绝对路径（绝对路径泄露机器布局，且让同样的调用在不同机器上读数不同）。
- 目录带尾 `/`，一眼分得清文件与目录。
- 按修改时间从新到旧取前 `_LIMIT`（默认 12）个：真机里程序目录是 `exp-000001.py`
  这样的六位号，按名字取前几个会让模型看不到最新落下的那一份（2026-12-11 的诊断）；
  最新改的那一份通常就是「这一次该跑的那份」。截断时写清「只列最近改动的几项」。
- 总数永远写出来（`共 N 项`），否则「只列了 12 个」会被读成「这一层只有 12 个」。
- 找不到任何存在的祖先（连工作区根都不在）⇒ 返回空串，由调用方保留原拒信。
"""
from __future__ import annotations

import re
from pathlib import Path, PurePosixPath

#: 拒信里最多列几个真实条目名。
#:
#: 12（原为 6）：程序目录里六位号排到 20 份是常态，按名字取前 6 时最新那一份
#: 永远不在窗口里；12 仍能把候选压在同一屏内。
_LIMIT = 12

#: 看着像「号」而不是「路径名」的那一档：纯十进制号，或 `lit-000001` / `stmt:000001`
#: 这类前缀加号。命中它时拒信会多说一句「这是编号不是路径」。
_ID_LIKE = re.compile(
    r"^(?:[0-9]{3,8}|(?:lit|stmt|exp|conj|q|t|r|u|v|doc|handoff)[-_:]?[0-9]{3,8})$",
    re.IGNORECASE,
)


def looks_like_an_id(raw: object) -> bool:
    """这一个名字是不是「号」的形态（判据只影响拒信多不多说一句话）。"""
    name = PurePosixPath(str(raw or "").replace("\\", "/")).name
    return bool(name) and bool(_ID_LIKE.match(name))


def _rel_to(root: Path, path: Path) -> str:
    try:
        return path.relative_to(root).as_posix() or "."
    except ValueError:
        return path.as_posix()


def _entry_names(directory: Path, limit: int) -> tuple[list[str], int]:
    """`directory` 下的条目名（目录带 `/`），按修改时间从新到旧取前 `limit` 个。

    `__pycache__` 跳过：它是解释器产物，占掉一两个名额却从不回答「盘上有哪几份稿」。

    同一 mtime 时按名字排（大小写不敏感）：mtime 只到秒级粗粒度时，读数仍要可复算，
    不能靠目录返回顺序。mtime 读不出来的条目排在最后（不让一个坏条目挤掉可读的），
    但它仍计入总数 —— 总数是「这一层有几项」，不是「有几项量得出来」。
    """
    try:
        entries = [p for p in directory.iterdir() if p.name != "__pycache__"]
    except OSError:
        return [], 0

    def _recency(entry: Path) -> tuple[float, str]:
        try:
            stamp = entry.stat().st_mtime
        except OSError:
            stamp = float("-inf")
        return (-stamp, entry.name.casefold())

    ordered = sorted(entries, key=_recency)
    names: list[str] = []
    for entry in ordered[:max(0, int(limit))]:
        try:
            is_dir = entry.is_dir()
        except OSError:
            is_dir = False
        names.append(entry.name + "/" if is_dir else entry.name)
    return names, len(entries)


def disk_hint(root: Path | str, target: Path | str, *, limit: int = _LIMIT) -> str:
    """给「这个路径不存在」那一类拒信补一句「这一层现在有什么 + 可照抄的 fs.list」。

    返回一句以 `；` 连接的短句（末尾带句号）；`target` 真的在盘上时不说话（空串），
    因为那不是「不存在」这一档，列目录只会误导。
    """
    root_path = Path(root)
    hit = Path(target)
    if hit.exists():
        return ""
    anchor = hit
    while not anchor.exists():
        if anchor.parent == anchor:
            return ""
        anchor = anchor.parent
    rel = _rel_to(root_path, anchor)
    names, total = _entry_names(anchor, limit)
    id_note = (f"`{hit.name}` 看着是编号，不是路径名 —— " if looks_like_an_id(hit.name) else "")
    next_line = (f"可照抄：fs.list(path=\"{rel}\") 看全量，再按上面那个真实名字重交。")
    if not names:
        return (f"{id_note}最近的上一层 `{rel}` 在盘上但是空的 ⇒ "
                f"先 fs.list(path=\"{rel}\") 确认，再按真实名字重交。")
    shown = "、".join(names)
    more = f"…（这里只列最近改动的 {len(names)} 项）" if total > len(names) else ""
    where = "工作区根" if rel == "." else "这一层"
    return (f"{id_note}{where} `{rel}` 下现在有（按修改时间从新到旧，共 {total} 项）："
            f"{shown}{more}；{next_line}")
