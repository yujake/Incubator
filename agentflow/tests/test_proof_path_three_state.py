# -*- coding: utf-8 -*-
"""CPATH 判据 ③：三态 —— 读不到 / 不可判 ⇒ `checked=False`，绝不折成「没有依赖」。

判据（题面 g）：
- 目标找不到 ⇒ checked=False 且 missing 说「找不到」；
- 依赖没写（无边界、又不是根）⇒ checked=False 且说「依赖没写」；
- 悬空边 / 环 / 超规划深度 ⇒ 各自 checked=False 且理由各是各的；
- 反真空：`statements` 为空时不是「这些目标没有依赖」，而是「找不到」；
- 别名与逗号串两种写法都认（同一个目标解析成同一个号）。
"""
from __future__ import annotations

import copy
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from _proof_path_fixture import EX1, EX2, EX3, _dep, _stmt, plan_of   # noqa: E402
from agentflow.agent_c import proof_path as PP                        # noqa: E402


def _plan(*, statements, dependencies, targets, **kw) -> dict:
    return PP.plan_path(targets, statements=statements, dependencies=dependencies, **kw)


def test_g_unresolved_target_is_checked_false() -> None:
    """目标找不到 ⇒ checked=False，理由说「号与别名都试过」。"""
    got = _plan(statements=EX1["statements"], dependencies=[],
                targets=["不存在的引理"])
    assert got["checked"] is False, got
    assert got["order"] == [] and got["roots"] == [], got
    why = "；".join(item["why"] for item in got["missing"])
    assert "号与别名都试过" in why, why


def test_g_missing_dependency_is_never_a_root() -> None:
    """无边界、又不是根 ⇒ 「依赖没写」（不是「到根了」）。"""
    stmts = [_stmt("000010", "T", "theorem")]
    got = _plan(statements=stmts, dependencies=[], targets=["000010"])
    assert got["checked"] is False, got
    assert got["roots"] == [], got
    why = "；".join(item["why"] for item in got["missing"])
    assert "依赖没写" in why, why


def test_g_dangling_edge_is_checked_false_with_its_own_reason() -> None:
    """悬空边 ⇒ checked=False，理由是「这条边悬空」（与「依赖没写」分开）。"""
    stmts = [_stmt("000010", "T", "theorem")]
    dep = _dep("000001", "000010")
    dep["status"] = "dangling"
    dep["status_reason"] = "来源还没定"
    got = _plan(statements=stmts, dependencies=[dep], targets=["000010"])
    assert got["checked"] is False, got
    why = "；".join(item["why"] for item in got["missing"])
    assert "来源还没定" in why or "悬空" in why, why


def test_g_cycle_is_checked_false_with_its_own_reason() -> None:
    """环 ⇒ checked=False，理由说「依赖里出现环」。"""
    stmts = [_stmt("000010", "A", "theorem"), _stmt("000011", "B", "theorem")]
    deps = [_dep("000001", "000010", stmt="000011"),
            _dep("000002", "000011", stmt="000010")]
    got = _plan(statements=stmts, dependencies=deps, targets=["000010"])
    assert got["checked"] is False, got
    why = "；".join(item["why"] for item in got["missing"])
    assert "环" in why, why


def test_g_depth_limit_is_checked_false_not_a_root() -> None:
    """超规划深度 ⇒ checked=False，理由是「超过规划深度上限」。"""
    got = plan_of(EX1, max_depth=1)
    assert got["checked"] is False, got
    why = "；".join(item["why"] for item in got["missing"])
    assert "超过规划深度上限" in why, why


def test_g_empty_statements_is_not_empty_dependencies() -> None:
    """反真空：一张空 statements 表 ⇒ 不是「没有依赖」，是「找不到目标」。"""
    got = _plan(statements=[], dependencies=[], targets=["000014"])
    assert got["checked"] is False, got
    assert got["note"] and "没查成" in got["note"], got["note"]
    why = "；".join(item["why"] for item in got["missing"])
    assert "找不到" in why, why


def test_targets_accept_alias_and_comma_string() -> None:
    """别名命中的是同一行；逗号串与列表两种写法给出同一条序。"""
    stmts = copy.deepcopy(EX2["statements"])
    for row in stmts:
        if row["stmt_id"] == "000013":
            row["aliases"] = ["定理 D"]
    by_list = PP.plan_path(["定理 D"], statements=stmts,
                           dependencies=EX2["dependencies"],
                           experiments=EX2["experiments"])
    by_text = PP.plan_path("定理 D", statements=stmts,
                           dependencies=EX2["dependencies"],
                           experiments=EX2["experiments"])
    assert by_list["checked"] is True, by_list["missing"]
    assert by_list["targets"][0]["matched_by"] == "alias", by_list["targets"]
    assert [i["node"] for i in by_list["order"]] == [i["node"] for i in by_text["order"]]


def test_comma_string_targets_plan_the_same_order() -> None:
    """逗号串一次给两个目标 ⇒ 与列表写法同一条序（例 3 的 D 与 E）。"""
    by_list = plan_of(EX3)
    by_text = PP.plan_path("000013，000014", statements=EX3["statements"],
                           dependencies=EX3["dependencies"])
    assert [i["node"] for i in by_text["order"]] == [i["node"] for i in by_list["order"]]
