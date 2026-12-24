# -*- coding: utf-8 -*-
"""回归：`--preserve-ids` 保留源号，避免签绑定正文里的旧引用被重编号错位（2026-12-21）。

现场：orientation-7→orientation-8 重编号 + 只保留 25 条，使旧证明正文里的
`stmt:000004`（原 K3-factor）落到新的 `000004 color class`；definitioncoverage 把它
当成真概念依赖，G 被迫写一条与主线无关的 Color class 定义 + Remark。
`preserve_ids=True`（仅空目标单源首次继承）保留全部源号/稿号，签绑定正文不再错位；
新实体从现有最大号之后续发。
"""
from __future__ import annotations

import json
import pathlib

import pytest

from agentflow import inherit as INH
from agentflow import inherit_land as LAND
from agentflow.store import Store

_SRC = pathlib.Path(__file__).resolve().parents[2] / "projects" / "ode-cdc-p346"
pytestmark = pytest.mark.skipif(not _SRC.is_dir(), reason="本地夹具 projects/ode-cdc-p346 不在盘上（projects/ 为本地、不入库；继承判据依赖该真机项目），本文件跳过（不计 pass）。")

from test_inherit_numbering import _mini_source


def test_preserve_ids_keeps_source_ids_and_advances_counters(tmp_path):
    source = _mini_source(tmp_path / "src")
    target = tmp_path / "ws"
    got = INH.inherit_workspace(source, target, preserve_ids=True)
    assert got["checked"], got["problems"]

    st = Store(target)
    stmts = {str(r["stmt_id"]): r for r in st.rows("statements")}
    assert set(stmts) == {"000500", "000700"}, sorted(stmts)
    # 引用保持源号（旧号就是新号），不会跳到另一条语义不同的行。
    assert "stmt:000500" in stmts["000700"]["statement_full"]
    assert "lit:000011" in stmts["000500"]["statement_full"]
    lit_ids = {str(r["lit_id"]) for r in st.rows("literature")}
    assert lit_ids == {"000011"}, lit_ids
    # 稿号/路径也保留。
    assert (target / "manuscripts/F/f-proof-000014.md").is_file()
    assert (target / "manuscripts/F/f-proof-000015.md").is_file()

    counters = json.loads((target / "data" / "counters.json").read_text(
        encoding="utf-8"))["counters"]
    assert counters["stmt"] >= 701, counters
    assert counters["lit"] >= 12, counters
    assert counters["manuscript"] >= 16, counters
    # 新号接着最大号之后发，绝不撞已保留的号。
    from agentflow import manuscriptids as MIDS
    assert MIDS.next_manuscript_id(target, family="f-proof") == "000016"


def test_default_still_renumbers_by_allocator(tmp_path):
    source = _mini_source(tmp_path / "src")
    target = tmp_path / "ws"
    got = INH.inherit_workspace(source, target)
    assert got["checked"], got["problems"]
    st = Store(target)
    ids = {str(r["stmt_id"]) for r in st.rows("statements")}
    assert ids == {"000000", "000001"}, ids


def test_stale_reference_collision_is_detected_but_identity_is_not():
    tables = {"statements": [{"stmt_id": "000700", "proof_text": "见 stmt:000004 的旧定义"}]}
    bad = LAND._stale_stmt_ref_collisions(tables, {"statements": {"000006": "000004"}})
    assert len(bad) == 1 and bad[0]["ref"] == "stmt:000004", bad
    assert bad[0]["stmt_id"] == "000700" and bad[0]["new_owner"] == "000006", bad
    ok = LAND._stale_stmt_ref_collisions(tables, {"statements": {"000006": "000006"}})
    assert ok == [], ok
