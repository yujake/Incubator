# -*- coding: utf-8 -*-
"""B 改写手稿的「来源稿与依赖面」纯读侧（`bmanuscript.py` 拆出）。

2026-12-01（SPLIT4）：`bmanuscript.py` 到 872 行，越过 800 行软基线（业主铁律：
体量基线一格不许抬 ⇒ 只能拆）。把读侧那一族整块搬到本模块：`source_manuscript`
的四种读数与它的唯一解析口、`## 依赖` 段与 `dependencies` 形参的行解析、页头
元信息读数、以及只判形状的路径谓词 —— 函数、常量与 docstring 逐字未动；宿主末尾
按名字回引，`bmanuscript.<名字>` 仍取得到（落稿与读稿那两条写/读路径一个字没改）。

本模块只读：不写盘、不碰工具面、不改一行台账；`_DS` / `_MF` 是两族共用的既有
实现（依赖段与手稿格式），这里不另写第二份。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping, Sequence

from . import depsection as _DS
from . import manuscriptform as _MF


#: `source_manuscript` 这一格的四种读数（`source_manuscript_reading` 的 `kind`）。
#:
#: 为什么要有这一格：改前 `_dependency_rows` 把 `source_manuscript` 一律当正文
#: 去 `parse_dependency_section`，而线上口径是路径（`specs/b.py` 的 ActionSpec
#: 逐字「可选：来源稿路径（页头元信息从它读…）」；真机
#: `projects/paper-rewrite-2` 28 次 `own.land_manuscript` 里 19 次填的是路径）
#: ⇒ 一个路径串里没有 `## 依赖`，于是恒返回 `[]`，B 稿的依赖段被第二次抹成空表
#: （29 份 B 稿里 28 份是空表）。"错的那一侧"必须不再静默：路径读不到要报
#: `unreadable`，而不是当成"空表就是声明"。
SOURCE_ABSENT = "absent"
SOURCE_PATH = "path"
SOURCE_BODY = "body"
SOURCE_UNREADABLE = "unreadable"

#: 一份稿的正文里必然带的节标题（`manuscriptform` 的三节）。
_SECTION_MARKS: tuple[str, ...] = ("## 命题", "## 证明", "## 依赖")


def looks_like_manuscript_path(value: Any) -> bool:
    """这一串字是不是「一份稿的路径」（只判形状，不判它不在盘上）。

    判据：单行、以 `.md` 结尾、带 `/`、不以 `/` 开头、没有盘符、不含 `..`，
    且文件名落在族表里（`manuscriptids.family_of_rel` 认得 `f-proof` / `b-proof` /
    `e-proof` / `e-num`，老盘 `reports/b-proof-<号>.md` 也认得）。
    认不出族的那一串不当路径 —— 它是正文（或一段标题），不当路径就没有"读不到"。
    """
    from . import manuscriptids as _MID

    text = str(value or "").strip().replace("\\", "/")
    if not text or "\n" in text or "\r" in text:
        return False
    if not text.casefold().endswith(".md") or "/" not in text:
        return False
    if text.startswith("/") or ":" in text:
        return False
    parts = [p for p in text.split("/") if p not in ("", ".")]
    if len(parts) < 2 or any(p == ".." for p in parts):
        return False
    return bool(_MID.family_of_rel(text))


def _root_text(root: Any) -> str:
    """`root` 是工作区路径 / `Path` / 带 `.root` 的 `Store` ⇒ 工作区根的字符串。

    为什么不能直接 `getattr(root, "root", root)`：`pathlib.Path.root` 是路径锚点
    （`"\\"` / `"/"`）—— 传 `Path` 进来会被读成盘符根，于是"来源稿读不到"（同一个
    坑在 `manuscriptids._root_of` 里已经写过一次，这里用同一条判据）。
    """
    if root is None:
        return ""
    if isinstance(root, (str, bytes, Path)):
        return str(root)
    return str(getattr(root, "root", "") or "")


def source_manuscript_reading(root: Any, source_manuscript: Any) -> dict[str, Any]:
    """把 `source_manuscript` 这一格解析成一份稿的正文（唯一实现，一处定死）。

    ## 口径（一处定死）

    线上口径（`specs/b.py` 的 ActionSpec）= 工作区相对路径。进程内调用方
    （`register_statement` 的预览 / 登记入口、测试夹具）历史上传过正文
    —— 两种解释都在盘上存在，所以解析只有这一处，并且它必须说清自己按哪一种读的：

    - 空 ⇒ `absent`（没有来源稿，不是"读不到"）；
    - 形状像一份稿的路径（`looks_like_manuscript_path`）⇒ 按路径读盘：
      读得到 ⇒ `path`，读不到 / `root` 不可用 ⇒ `unreadable`（不许静默成空表）；
    - 其余 ⇒ 按正文（`body`）。

    ## 三态

    `checked=False` 只出现在 `unreadable` 那一档。调用方对它的处置是受控拒
    （`source_manuscript_unreadable` / `source_manuscript_unreadable`），不许把它读成
    "来源稿的依赖面是空的"——"没读到"与"读到了、确实是空表"是两件事。

    返回 `{checked, kind, path, text, why}`。`path` 只在 `kind=path` 时非空。
    """
    text = str(source_manuscript or "")
    out: dict[str, Any] = {"checked": True, "kind": SOURCE_ABSENT, "path": "",
                           "text": "", "why": ""}
    if not text.strip():
        out["why"] = "没有给来源稿 ⇒ 页头与依赖段按入参渲染（不是「读不到」）"
        return out
    if not bmanuscript.looks_like_manuscript_path(text):
        out.update(kind=SOURCE_BODY, text=text,
                   why="这一格不是路径形状 ⇒ 按正文读（进程内调用方的既有口径）")
        return out
    rel = text.strip().replace("\\", "/")
    out.update(kind=SOURCE_PATH, path=rel)
    root_text = _root_text(root).strip()
    if not root_text:
        out.update(checked=False, kind=SOURCE_UNREADABLE,
                   why=(f"来源稿是按路径给的（`{rel}`），而这一笔没有工作区根 ⇒ "
                        "读不到它（不是「它的依赖面是空的」）"))
        return out
    try:
        out["text"] = (Path(root_text) / rel).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        out.update(checked=False, kind=SOURCE_UNREADABLE, text="",
                   why=(f"来源稿是按路径给的（`{rel}`），而这份稿读不到"
                        f"（{type(exc).__name__}: {exc}）⇒ 不按「空表就是声明」放行。"
                        "下一步只有两条：把 `source_manuscript` 改成盘上真有的路径"
                        "（工作区相对；先用 `fs.list` 确认它在），或者干脆不传这一格 —— "
                        "不传就按你这次给的入参渲染页头与依赖段"))
        return out
    out["why"] = f"来源稿按路径读：`{rel}`"
    return out


def dependency_rows(source_manuscript: Any) -> list[dict[str, Any]]:
    """从一份稿的正文抄下 `## 依赖` 那一节的数据行（没有 ⇒ 空列表）。

    这一格只吃正文（不判路径、不读盘）：路径 ⇒ 正文的解析只有一处
    （:func:`source_manuscript_reading`）。参数名从 `_dependency_rows(source_manuscript)`
    改成 `dependency_rows(text)` 是为了让"它吃的是正文"在调用点上看得见 ——
    改前那一格吃的也是正文，但参数名叫 `source_manuscript`，于是路径被当成正文
    静默解析成 0 行。
    """
    text = str(source_manuscript or "")
    if not text.strip():
        return []
    section = _DS.parse_dependency_section(text)
    if section.get("present") and not section.get("refused"):
        return [dict(r) for r in (section.get("rows") or [])]
    return []


def dependency_rows_param(value: Any) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """`dependencies` 形参 ⇒ `(行, 读数)`。

    接受四种写法（都是幂等纯读）：

    - `None` / 空串 / 空序列 ⇒ 0 行（"这一笔没带依赖面"）；
    - 一串行（`[{"stmt_id": …, "quote": …, "step": …}, …]`）；
    - 一段 `## 依赖` 表（字符串；带不带节标题都行 —— 按 `## 依赖` 节的既有解析口）；
    - `cells` 那本登记的形状（`{"value": [...], "outcome": ...}`，见
      `agent_b.ingest_manuscript` 的 `cells["dependencies"]`）。

    读数 `{checked, source, rows}`：`source` 说明这份行是从哪一种写法来的
    （`none` / `rows` / `section_text` / `cells`），于是回执能回答"这些行是谁给的"。
    """
    out: dict[str, Any] = {"checked": True, "source": "none", "rows": 0, "why": ""}
    if value is None:
        return [], out
    if isinstance(value, Mapping):
        one = dict(value)
        inner = one.get("value")
        if inner is None and any(k in one for k in ("stmt_id", "命题号")):
            inner = [one]
        if inner is None:
            out.update(checked=False,
                       why="`dependencies` 给了映射，却没有 `value` / 单行的号 ⇒ 读不出行")
            return [], out
        rows, sub = dependency_rows_param(inner)
        out.update(rows=len(rows), source="cells", why=str(sub.get("why") or ""))
        return rows, out
    if isinstance(value, str):
        text = value
        if not text.strip():
            return [], out
        if "## 依赖" not in text:
            text = "## 依赖\n\n" + text
        rows = dependency_rows(text)
        out.update(rows=len(rows), source="section_text",
                   why="`dependencies` 给的是 `## 依赖` 表" if rows
                   else "`dependencies` 给的表一行都没读出来")
        return rows, out
    if isinstance(value, Sequence):
        rows = [dict(x) for x in value if isinstance(x, Mapping)]
        dropped = len([x for x in value if not isinstance(x, Mapping)])
        out.update(rows=len(rows), source="rows",
                   why=(f"`dependencies` 给了 {len(rows)} 行"
                        + (f"（另有 {dropped} 条不是映射，已略过）" if dropped else "")))
        return rows, out
    out.update(checked=False, why=f"`dependencies` 的形态读不出行（收到 {type(value).__name__}）")
    return [], out


def header_reading(text: Any) -> dict[str, Any]:
    """读一份稿的页头元信息（纯读；B 的改写稿据此与来源稿同骨架）。

    ## 为什么需要它

    B 的改写稿与 F 的证明手稿必须"除前缀与角色名外逐字相同"，而页头那几行不是渲染
    函数自己能猜出来的：`- 计划：` / 洗稿行 / `- 标签：` / 标题那一段都只活在来源稿
    里。运行期必须由调用点把它们读出来传全，否则 b-稿会缺 `- 计划：`、缺洗稿行，
    或凭 `label` 多出一行 `- 标签：`。

    返回 `{checked, title, plan_id, sid, label, wash_actor, wash_filled}`：
    读不出来的格子回空串（不猜）；`checked=False` = 这一份没有页头可读（空稿）。

    稿里没有命题号（业主 2026-11-13）⇒ 改前那一格 `statement_id` 随稿头那一行删除。
    """
    raw = str(text or "").replace("\r\n", "\n")
    out: dict[str, Any] = {
        "checked": bool(raw.strip()), "title": "",
        "plan_id": "", "sid": "", "label": "", "wash_actor": "", "wash_filled": ""}
    if not raw.strip():
        return out
    lines = raw.split("\n")
    for line in lines[:16]:
        stripped = line.strip()
        if stripped.startswith("#") and not out["title"]:
            # `# <族> 的证明手稿：<标题>`：取最后一个全角冒号之后那一段（标题里允许有冒号）。
            head, sep, tail = stripped.rpartition("：")
            out["title"] = tail.strip() if sep else stripped.lstrip("# ").strip()
            continue
        if stripped.startswith(_MF.PLAN_MARK):
            body = stripped[len(_MF.PLAN_MARK):].strip()
            parts = [p.strip() for p in body.split("·")]
            for part in parts:
                if part.startswith("子目标："):
                    out["sid"] = part[len("子目标："):].strip()
                elif part:
                    out["plan_id"] = part
            continue
        if stripped.startswith(_MF.LABEL_MARK):
            out["label"] = stripped[len(_MF.LABEL_MARK):].strip()
            continue
    wash = _DS.manuscript_wash_reading(raw)
    out["wash_actor"] = str(wash.get("actor") or "")
    out["wash_filled"] = str(wash.get("filled") or "")
    return out


# 门面：looks_like_manuscript_path 是可能被打桩的名字，读经宿主取（调用那一刻才查）。
from . import bmanuscript  # noqa: F401 — 门面（被打桩的名字经它取）
