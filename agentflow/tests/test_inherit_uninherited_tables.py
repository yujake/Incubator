# -*- coding: utf-8 -*-
"""继承读数：按设计不继承的表逐表显形（三态，`temp/forensic-inherit/REPORT.md:402`）。

`conjectures` / `attack_plans` / `review_findings` 这些表按设计不继承，但此前没有
任何一条读数说「源里这 N 行被判不进闭包」—— 读的人会把目标的「归零」误读成
「上一趟没做」。这份判据钉三件事：

1. `inherit_closure.uninherited_table_reading()` 逐表给出
   `table / tri / source_rows / skipped_rows / why`；
2. 三态不许折平：源里没有那张表 ⇒ `absent` 且 `skipped_rows is None`
   （不是「跳了 0 行」）；文件在但读不出来 ⇒ `unreadable` 且两个数都是 `None`；
3. 读数进得了 `--json`（返回值逐字在 `got["uninherited"]` 与
   `got["readings"]["uninherited"]` 里）与文本输出（`cli._print_inherit_reading`
   读的是同一份），并随继承落进 `data/inherit-ledger.json` 的该来源段。

反真空（d）：把 `_build_closure` 里那一行 `"uninherited": …` 的产出换成空表 ⇒
`_reading_problems()` 必须报出问题（不是"没有读数就当成没问题"）。
"""
from __future__ import annotations

import json
import pathlib

import pytest

from agentflow import inherit as INH
from agentflow import inherit_closure as IC
from agentflow import schema as S
from agentflow.store import Store

#: 三个被点名的表（与 `temp/forensic-inherit/REPORT.md:402` 同一批）。
NAMED = ("conjectures", "attack_plans", "review_findings")


def _write_table(root: pathlib.Path, table: str, count: int) -> None:
    """把一张运行时表写成 `count` 行（读数只数 `rows[]`，不校验业务字段）。"""
    spec = S.TABLES[table]
    row_key = str(spec["id_field"])
    doc = {"schema_version": S.SCHEMA_VERSION,
           "rows": [{row_key: f"fixture-{index:06d}"} for index in range(count)]}
    (root / "data" / str(spec["file"])).write_text(
        json.dumps(doc, ensure_ascii=False) + "\n", encoding="utf-8")


def _source_workspace(tmp_path: pathlib.Path) -> pathlib.Path:
    """一份最小源工作区：七张可继承表在盘上，运行时表按三种态造齐。"""
    root = tmp_path / "source"
    root.mkdir()
    Store(root).init()
    _write_table(root, "conjectures", 48)
    _write_table(root, "attack_plans", 18)
    _write_table(root, "review_findings", 12)
    # absent：源里没有这张表（合法初态，不是「跳了 0 行」）。
    (root / "data" / str(S.TABLES["lit_candidates"]["file"])).unlink()
    # unreadable：文件在、读不出来（不是「空表」）。
    (root / "data" / str(S.TABLES["reprocess_requests"]["file"])).write_text(
        "{not json", encoding="utf-8")
    return root


def _reading_problems(reading: object) -> list[str]:
    """读数够不够钉住三件事（空 = 通过）。反真空也复用它。"""
    problems: list[str] = []
    if not isinstance(reading, dict) or not reading:
        return ["没有「按设计不继承的表」这一格读数"]
    tables = reading.get("tables")
    if not isinstance(tables, list):
        return [f"uninherited.tables 不是列表：{type(tables).__name__}"]
    by_table = {str(one.get("table") or ""): one for one in tables
                if isinstance(one, dict)}
    for table in IC.RUNTIME_TABLES:
        if table not in by_table:
            problems.append(f"逐表读数里缺 {table}")
    for table in NAMED:
        one = by_table.get(table) or {}
        if one.get("tri") != "present":
            problems.append(f"{table} 应是 present，读到 {one.get('tri')!r}")
        if one.get("source_rows") != one.get("skipped_rows"):
            problems.append(f"{table} 的源行数与跳过行数不一致：{one}")
    absent = by_table.get("lit_candidates") or {}
    if absent.get("tri") != "absent":
        problems.append(f"absent 那一档读成了 {absent.get('tri')!r}")
    if absent.get("skipped_rows") is not None:
        problems.append("absent 必须 skipped_rows=None（不是「跳了 0 行」）")
    unreadable = by_table.get("reprocess_requests") or {}
    if unreadable.get("tri") != "unreadable":
        problems.append(f"unreadable 那一档读成了 {unreadable.get('tri')!r}")
    if unreadable.get("source_rows") is not None or unreadable.get("skipped_rows") is not None:
        problems.append("unreadable 的两个行数都必须是 None（不是 0）")
    if int(reading.get("source_rows") or 0) != 78:
        problems.append(f"源里应有 78 行（48+18+12），读到 {reading.get('source_rows')}")
    if int(reading.get("skipped_rows") or 0) != 78:
        problems.append(f"应跳过 78 行，读到 {reading.get('skipped_rows')}")
    return problems


def test_a_uninherited_tables_are_listed_with_three_states(
        tmp_path: pathlib.Path) -> None:
    """正控（a）：逐表行数 + 三态；读数能进 `--json`（可序列化）。"""
    closure = INH.cited_closure(_source_workspace(tmp_path))
    assert closure["checked"], closure.get("problems")
    reading = (closure.get("readings") or {}).get("uninherited") or {}
    assert _reading_problems(reading) == [], _reading_problems(reading)
    # `--json` 打的就是这个返回值：它必须能逐字序列化。
    assert json.loads(json.dumps(reading, ensure_ascii=False))["skipped_rows"] == 78
    # 反真空的对照：把三个被点名的表改成 absent，读数必须跟着变（证明它真在读源）。
    source = tmp_path / "source"
    for table in NAMED:
        (source / "data" / str(S.TABLES[table]["file"])).unlink()
    again = IC.uninherited_table_reading(source)
    by_table = {one["table"]: one for one in again["tables"]}
    for table in NAMED:
        assert by_table[table]["tri"] == "absent", by_table[table]
        assert by_table[table]["skipped_rows"] is None


def test_b_the_reading_is_persisted_in_the_inherit_ledger(
        tmp_path: pathlib.Path) -> None:
    """正控（b）：继承一次之后，`--json` 与 `inherit-ledger.json` 里是同一份读数。"""
    source = _source_workspace(tmp_path)
    target = tmp_path / "target"
    got = INH.inherit_workspace(source, target)
    assert got["checked"], got.get("problems")
    top = got.get("uninherited") or {}
    assert top.get("skipped_rows") == 78, top
    assert got["readings"]["uninherited"] == top
    ledger = json.loads((target / INH.LEDGER_REL).read_text(encoding="utf-8"))
    section = (ledger.get("sources") or {}).get(str(source.resolve())) or {}
    assert section.get("uninherited_tables") == top


def test_d_removing_the_segment_turns_the_reading_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空（d）：把 `_build_closure` 里那一格的产出摘掉 ⇒ 判据必须红。"""
    source = _source_workspace(tmp_path)
    assert _reading_problems(
        (INH.cited_closure(source).get("readings") or {}).get("uninherited") or {}) == []
    # 模拟「把读数里『不继承』那一段删掉」：产出空表，而不是改判据。
    monkeypatch.setattr(IC, "uninherited_table_reading", lambda _root: {})
    blank = (INH.cited_closure(source).get("readings") or {}).get("uninherited") or {}
    assert _reading_problems(blank), "读数段被摘掉之后判据仍然绿 ⇒ 反真空失效"
