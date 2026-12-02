# -*- coding: utf-8 -*-
"""`out/package/LIT.md` 的唯一生产者：从 `literature` 台账逐行现算。

## 为什么需要这个文件（R2，2026-12-02）

改前 `LIT.md` 没有任何生产者：`specs/m.py` 只教 M“你自己写”，而真机旧包里
7 份 `out/paper/LIT.md` 逐行是 `sha256=` / `status=None`（94/94 行全空）——
因为模型按行顶层猜字段，而台账里那两个值在 `literature.download.{sha256,status,bytes}`。
一份“没人生成、却被要求交付”的文件，最后一定由模型手抄，抄错也没有任何判据会红。

处置选“给真生产者”（而不是删约定）：文献清单是交付包里唯一给人读的文献索引，
`literature` 台账已经有全部字段；渲染一次比让 M 再抄一遍便宜，也消掉“第二个副本”。

## 口径（唯一来源）

| 栏 | 来源 | 缺失时印什么 |
|---|---|---|
| 题名 / 年份 / 作者 / 类型 | `literature.title` / `year` / `authors` / `type` | 空就不印 |
| DOI | `literature.doi` | 不印（标题也不承诺“含 DOI”） |
| 路径 | `literature.path`（相对 `library/`） | `没有落盘路径` |
| 落盘哈希 / 状态 / 字节 | `literature.download.{sha256,status,bytes}` | `没有落盘哈希` / `没有落盘状态` |
| 页码 | `literature.pages` | 不印 |

行顶层没有 `sha256` / `status`，`provider` 根本不存在（旧包把它们印成
`sha256=` / `status=None` / `provider=None`）—— 本模块只读 `download.*`，不猜、不兜底。

## 三态

`literature` 读不出来 ⇒ `checked=False`、一个字节都不写（“没查成”不是“没有文献”）；
`literature` 0 行 ⇒ `checked=True, written=False`（不落一份空文件冒充清单）；
`out/package` 不在盘上 ⇒ `checked=True, written=False`（论文包还没落，不替它造目录）。
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Mapping, Sequence

#: 落点（工作区/项目根相对；旧落点 `out/paper/` 已退役）。
LIT_MD_REL = "out/package/LIT.md"


def _rows(store: Any) -> tuple[list[dict[str, Any]] | None, str]:
    try:
        return [dict(r) for r in store.rows("literature")], ""
    except Exception as exc:  # noqa: BLE001 —— 读不到要说出来
        return None, f"`literature` 读不出来（{type(exc).__name__}: {exc}）"


def _one(row: Mapping[str, Any]) -> str:
    """渲染一行（只取台账字段；缺的不印）。"""
    tid = str(row.get("lit_id") or "").strip()
    title = str(row.get("title") or "").strip()
    bits: list[str] = [f"`lit:{tid}` {title}" if title else f"`lit:{tid}`"]
    year = row.get("year")
    if year not in (None, ""):
        bits[-1] += f"（{year}）"
    authors = [str(a) for a in (row.get("authors") or ()) if str(a).strip()]
    if authors:
        bits.append("作者：" + "、".join(authors))
    typ = str(row.get("type") or "").strip()
    if typ:
        bits.append(f"类型：{typ}")
    doi = str(row.get("doi") or "").strip()
    if doi:
        bits.append(f"DOI `{doi}`")
    path = str(row.get("path") or "").strip()
    if path:
        bits.append(f"path `{path}`")
    else:
        bits.append("没有落盘路径")
    dl = row.get("download")
    dl = dict(dl) if isinstance(dl, Mapping) else {}
    sha = str(dl.get("sha256") or "").strip()
    bits.append(f"sha256 `{sha}`" if sha else "没有落盘哈希")
    status = str(dl.get("status") or "").strip()
    bits.append(f"status `{status}`" if status else "没有落盘状态")
    size = dl.get("bytes")
    if size not in (None, ""):
        bits.append(f"bytes {size}")
    pages = str(row.get("pages") or "").strip()
    if pages:
        bits.append(f"页码 {pages}")
    return "- " + " · ".join(bits)


def render_lit_md(rows: Sequence[Mapping[str, Any]]) -> str:
    """把 `literature` 行渲染成 `LIT.md` 的正文（纯函数，不读盘、不写盘）。"""
    ordered = sorted((dict(r) for r in rows),
                     key=lambda r: str(r.get("lit_id") or ""))
    with_sha = sum(1 for r in ordered
                   if str((r.get("download") or {}).get("sha256") or "").strip())
    with_doi = sum(1 for r in ordered if str(r.get("doi") or "").strip())
    head = [
        "# 文献清单（框架从 `literature` 台账逐行现算）",
        "",
        ("> 本文件由框架在落论文包时（`doc.write_mapping`）从 `literature` 台账渲染，"
         "不要手写。"),
        (f"> 共 {len(ordered)} 行；其中落盘哈希 {with_sha} 行、有 DOI {with_doi} 行。"
         "标题只说它真装的东西：有 DOI 才写「含 DOI」；落盘哈希按行给，没有的行"
         "写「没有落盘哈希」——不把空串印成「含落盘哈希」。"),
        "",
    ]
    if not ordered:
        head.append("（`literature` 表 0 行：这一趟没有登记任何文献。）")
    return "\n".join(head + [_one(r) for r in ordered]) + "\n"


def lit_md_reading(store: Any, project_root: str | Path) -> dict[str, Any]:
    """盘上那份 `LIT.md` 与台账现渲染的比对（三态；只读）。"""
    out: dict[str, Any] = {"checked": False, "path": "", "state": "unknown",
                           "rows": 0, "why": ""}
    rows, why = _rows(store)
    path = Path(project_root) / LIT_MD_REL
    out["path"] = str(path)
    if rows is None:
        out["why"] = why + " ⇒ 没查成（不是「没有文献」）"
        return out
    out["rows"] = len(rows)
    if not path.is_file():
        out.update(checked=True, state="missing",
                   why=f"`{LIT_MD_REL}` 不在盘上（不是「与台账一致」）")
        return out
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        out["why"] = f"`{LIT_MD_REL}` 读不出来（{type(exc).__name__}: {exc}）⇒ 没查成"
        return out
    want = render_lit_md(rows)
    out.update(checked=True, state=("present" if text == want else "drifted"))
    out["why"] = ("查过了：盘上与台账现渲染逐字一致" if text == want
                  else "盘上与台账现渲染不一致（改台账/手工改文件都会这样）")
    return out


def write_lit_md(store: Any, project_root: str | Path) -> dict[str, Any]:
    """从 `literature` 台账渲染并落 `out/package/LIT.md`（唯一写口；三态）。

    `checked=False` ⇒ 台账读不出来，一个字节都不写。
    `checked=True, written=False` ⇒ 没有可写的（0 行 / `out/package` 不在盘上），
    理由在 `why` 里 —— “没写”与“写了但一样”分得开。
    """
    out: dict[str, Any] = {"checked": False, "written": False, "path": "",
                           "rows": 0, "changed": False, "why": ""}
    rows, why = _rows(store)
    base = Path(project_root)
    path = base / LIT_MD_REL
    out["path"] = str(path)
    if rows is None:
        out["why"] = why + " ⇒ 不写（拿读不到的台账渲染就是把清单写坏）"
        return out
    out["rows"] = len(rows)
    if not rows:
        out.update(checked=True,
                   why="`literature` 0 行 ⇒ 没有可列的文献（不落空文件冒充清单）")
        return out
    if not (base / "out" / "package").is_dir():
        out.update(checked=True,
                   why="`out/package` 不在盘上 ⇒ 论文包还没落，不替它造目录")
        return out
    text = render_lit_md(rows)
    old = ""
    try:
        old = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        old = ""
    out["changed"] = old != text
    if not out["changed"]:
        out.update(checked=True, why="查过了：盘上那份已经是台账现渲染（一个字节没改）")
        return out
    tmp = path.with_suffix(path.suffix + ".tmp")
    try:
        tmp.write_text(text, encoding="utf-8", newline="\n")
        os.replace(tmp, path)
    except OSError as exc:
        out["why"] = f"`{LIT_MD_REL}` 没写成（{type(exc).__name__}: {exc}）⇒ 还是旧的那一版"
        return out
    out.update(checked=True, written=True,
               why=f"查过了：从 `literature` {len(rows)} 行现渲染并落盘（唯一写口）")
    return out


__all__ = ["LIT_MD_REL", "render_lit_md", "lit_md_reading", "write_lit_md"]
