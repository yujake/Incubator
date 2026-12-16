# -*- coding: utf-8 -*-
"""`verify._id_contiguity` / `_band_contiguity` 的缺号清单必须是真缺号（多空洞不误报）。

orchestration 审计 #9：旧实现按 `zip(range(lo, lo + len(ids)), ids)`（或逐位 `int(ids[i]) != i`）
比较实际排序号与期望号；前面一旦有一个空洞，后面每个现有号都被顶成"缺号"。
例：0000,0002,0003 实际只缺 0001，旧实现却报缺 0001、0002；band 500001,500002（lo=500000）
旧实现报缺 500000、500001（真实 500001 在册）。
"""
from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from agentflow import verify as V  # noqa: E402


def _rows(*ids: str) -> list[dict]:
    return [{"x": i} for i in ids]


def test_a_hole_in_the_middle_does_not_turn_later_existing_ids_into_gaps() -> None:
    """多空洞：0000,0002,0003 只缺 0001（不是缺 0001、0002）。"""
    got = V._id_contiguity(_rows("0000", "0002", "0003"), "x")
    assert got == (False, ["000001"], 3), got


def test_a_clean_range_has_no_gap() -> None:
    """正控：连续 0000..0002 不报缺号。"""
    assert V._id_contiguity(_rows("0000", "0001", "0002"), "x") == (True, [], 2)


def test_a_band_starting_with_a_hole_reports_only_the_real_hole() -> None:
    """分段（实验 E/L 两段）：lo=500000，500001,500002 只缺 500000。"""
    got = V._band_contiguity(_rows("500001", "500002"), "x", 500000)
    assert got == (False, ["500000"]), got


def test_a_clean_band_has_no_gap() -> None:
    assert V._band_contiguity(_rows("500000", "500001"), "x", 500000) == (True, [])
