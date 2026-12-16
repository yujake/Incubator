# -*- coding: utf-8 -*-
"""继承基线 / 事务顺序 / 日志旋转判据的共享夹具。

最小真签源工作区：一条真 V 签命题（带一份稿与三票）＋一条概念行；`with_files=False`
时只放概念行（没有要搬的文件，适合"重置后再继承"这种不该撞文件的场景）。
"""
from __future__ import annotations

import json
from pathlib import Path

from agentflow import schema as S
from agentflow.store import Store
from inherit_signs import make_concept_row, make_signed_row


def dump_table(root: Path, table: str, rows: list[dict]) -> None:
    (root / "data").mkdir(parents=True, exist_ok=True)
    (root / "data" / f"{table}.json").write_text(
        json.dumps({"schema_version": S.SCHEMA_VERSION, "rows": rows},
                   ensure_ascii=False, indent=2, default=str) + "\n",
        encoding="utf-8", newline="\n")


def make_source(root: Path, *, with_files: bool = True) -> Path:
    """造一份最小源工作区：一条真签命题（with_files）＋一条概念行，5 张表齐。"""
    root.mkdir(parents=True, exist_ok=True)
    Store(root).init()
    (root / "data" / "events.jsonl").write_text("", encoding="utf-8")
    rows: list[dict] = []
    if with_files:
        rows.append(make_signed_row(
            root, stmt_id="000001", ms_id="000001", label="S1 真签定理",
            statement_text="S1：x + 0 = x。", body="S1 夹具正文。\n"))
    rows.append(make_concept_row("000002", label="S1 概念", full="0 是加法单位元。"))
    for table, data in (("statements", rows), ("dependencies", []),
                        ("literature", []), ("relations", []), ("experiments", [])):
        dump_table(root, table, data)
    return root


def make_inherited(tmp_path: Path, *, with_files: bool = True,
                   name: str = "case") -> tuple[Path, Path, dict]:
    """源 → 目标继承一次，返回 `(source, target, got)`。"""
    source = make_source(tmp_path / f"{name}-S", with_files=with_files)
    target = tmp_path / f"{name}-T"
    from agentflow import inherit as INH

    got = INH.inherit_workspace(source, target)
    assert got.get("checked"), got.get("problems")
    return source, target, got


def counters(root: Path) -> dict:
    path = root / "data" / "counters.json"
    return dict(json.loads(path.read_text(encoding="utf-8")).get("counters") or {})


def table_bytes(root: Path, tables: tuple[str, ...] = (
        "statements", "literature", "relations", "experiments", "dependencies")) -> dict:
    """5 张继承表 + counters 的原始字节（判"快照一个字节都没动"用）。"""
    out = {"counters": (root / "data" / "counters.json").read_bytes()
           if (root / "data" / "counters.json").is_file() else None}
    for table in tables:
        path = root / "data" / f"{table}.json"
        out[table] = path.read_bytes() if path.is_file() else None
    return out
