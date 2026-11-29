# -*- coding: utf-8 -*-
"""经验继承（资产清点读数）：逐族的 `on_disk / cited / signed / uncited`。

读数是给 M 的 `conductor.state` 用的，不是收工门；三态：读不到给 null，不折成 0。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

from . import manuscriptfamily as MF
from . import statementledger as SL
from .inherit_closure import PATH_CELLS, _as_rel
from .store import Store


# ---------------------------------------------------------------- 资产清点读数


def _is_manuscript_rel(rel: str) -> bool:
    """这份路径是不是"手稿"（`manuscripts/` 下的正文，或旧落点的 e-num 稿）。"""
    return (rel.startswith("manuscripts/")
            or rel.startswith(MF.LEGACY_E_NUM_DIR + "/e-num-"))


def cited_manuscript_paths(tables: Mapping[str, list[dict]]) -> set[str]:
    """七张表里被路径格点到的手稿（与 :func:`cited_closure` 同一个引用面）。"""
    cited: set[str] = set()
    for table in ("statements", "experiments", "documents", "analysis_reports"):
        extractor = PATH_CELLS.get(table)
        if extractor is None:
            continue
        for row in tables.get(table) or []:
            for raw, _why in extractor(row):
                rel = _as_rel(raw)
                if _is_manuscript_rel(rel):
                    cited.add(rel)
    return cited


def _family_files(root: Path, family: str) -> tuple[list[str] | None, str]:
    """某一族目录下的正文稿（读不到 ⇒ `(None, why)`；目录不存在 ⇒ `([], "")`）。"""
    folder = MF.dir_of(family)
    if not folder:
        return [], ""
    base = root / folder
    if not base.exists():
        return [], ""
    try:
        names = sorted(child.relative_to(root).as_posix()
                       for child in base.rglob("*.md") if child.is_file())
    except OSError as exc:
        return None, f"{folder} 读不出来（{type(exc).__name__}: {exc}）"
    return ([rel for rel in names
             if MF.classify_manuscript(rel).get("tier") == MF.TIER_FAMILY
             and MF.classify_manuscript(rel).get("family") == family], "")


def manuscript_assets(root: str | Path, store: Any = None) -> dict[str, Any]:
    """手稿资产清点：逐族给 `on_disk / cited / signed / uncited`（逐份点名）。

    ## 为什么需要这一格

    `conductor.state.tables` 给的是表的行数（385 命题 / 2 文献 / 3 实验），
    `ledger_assets` 给的是"行上有没有稿、签没签"；两者都回答不了「盘上有几份稿」。
    继承之后"新工作区没有会话记录但有一批资产"恰好差的就是这一格。

    ## 三态

    某个族目录 / 某份稿读不出来 ⇒ `checked=false`，该族 `on_disk`（或 `signed`）为
    null，不折成 0；表读不出来 ⇒ `cited=null`、`uncited=null`。`0` 与"没查成"
    是两件事。它不进 `closing.DEFAULT_CHECKS`：`uncited > 0` 在继承来的工作区里
    是正常形态，不是收工门。
    """
    root_p = Path(root).expanduser().resolve()
    problems: list[str] = []
    tables: dict[str, list[dict]] = {}
    if store is None:
        try:
            store = Store(root_p)
        except Exception as exc:  # noqa: BLE001 —— 读不成 = 没查成
            problems.append(f"工作区读不出来（{type(exc).__name__}: {exc}）")
    if store is not None:
        # statements 走唯一查口（`statementledger.rows_of`）：读数侧也不许自己扫
        # statements 全表 —— 那会长出第二条取数路（判据
        # `test_the_statement_ledger_has_two_ways_to_be_asked` 的 n 盯的就是这件事）。
        stmt_rows, stmt_problem, _stmt_error = SL.rows_of(store)
        if stmt_problem:
            problems.append(stmt_problem)
        else:
            tables["statements"] = stmt_rows or []
        for table in ("experiments", "documents", "analysis_reports"):
            try:
                tables[table] = [dict(row) for row in store.rows(table)]
            except Exception as exc:  # noqa: BLE001
                problems.append(f"{table} 表读不出来（{type(exc).__name__}: {exc}）")
    cited: set[str] | None = None
    if not problems:
        cited = cited_manuscript_paths(tables)
    from . import vsigns as _VS

    rows: list[dict[str, Any]] = []
    for family in MF.FAMILY_ORDER:
        files, why = _family_files(root_p, family)
        if why:
            problems.append(why)
        signed: int | None = None
        uncited: list[str] | None = None
        if files is not None:
            if cited is not None:
                uncited = [rel for rel in files if rel not in cited]
            signed = 0
            for rel in files:
                try:
                    text = (root_p / rel).read_text(encoding="utf-8")
                except (OSError, UnicodeDecodeError) as exc:
                    problems.append(f"{rel} 读不出来（{type(exc).__name__}: {exc}）")
                    signed = None
                    break
                reading = _VS.manuscript_sign_reading(text, manuscript_path=rel)
                if (reading.get("signed")
                        and str(reading.get("identity_state") or "") in ("resolved", "legacy")):
                    signed += 1
        rows.append({
            "family": family,
            "dir": MF.dir_of(family),
            "on_disk": None if files is None else len(files),
            "cited": None if (files is None or cited is None)
            else sum(1 for rel in files if rel in cited),
            "signed": signed,
            "uncited": uncited,
            "files": files if files is not None else None,
        })

    def _total(key: str) -> int | None:
        values = [row[key] for row in rows]
        if any(value is None for value in values):
            return None
        if key == "uncited":
            return sum(len(value) for value in values)
        return sum(int(value) for value in values)

    out = {"checked": not problems, "why": "；".join(problems),
           "by_family": rows,
           "totals": {"on_disk": _total("on_disk"), "cited": _total("cited"),
                      "signed": _total("signed"),
                      "uncited": _total("uncited")},
           "problems": problems}
    return out
