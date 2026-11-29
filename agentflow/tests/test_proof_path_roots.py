# -*- coding: utf-8 -*-
"""CPATH 判据 ②：四档根逐档可区分，且每一格都承重（穷举实验那一档是补的第四档）。

判据（题面 f + 反真空）：
- f：一条路径的 `roots` 能出现四档（定义 / 引文成果 / 穷举实验 / 自足证明），
  且 `kind` 逐档不同；
- 穷举那一档的行级四格，漏任何一格 ⇒ 不是根，且 `why` 点名缺哪一格（不许折成
  「不是根」一句话）；
- 概念的定义没到 ⇒ 不是根（pending_definition，不是「缺证明」）；
- 文献不在册 ⇒ 不是根；
- 死索引回归：9 行 experiments 必须建出 9 个键（旧写法读 `exp_id` 只建出 1 条空键）。
"""
from __future__ import annotations

import copy
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from _proof_path_fixture import EX4, plan_of                          # noqa: E402
from agentflow.agent_c import proof_path as PP                        # noqa: E402
from agentflow.agent_c.proof_chain import _DepGraph                   # noqa: E402


def test_f_all_four_root_tiers_appear_and_are_distinguishable() -> None:
    """f：四档根在同一条路径上出现，逐档可区分（含穷举实验）。"""
    plan = plan_of(EX4)
    assert plan["checked"] is True, plan["missing"]
    tiers = [root["kind"] for root in plan["roots"]]
    assert tiers == ["experiment", "literature", "definition",
                     "self_contained_proof"], tiers
    assert set(tiers) == {"definition", "literature", "experiment",
                          "self_contained_proof"}, tiers
    # 每一档必须落在预期的节点上（不是四档名字凑齐就算数）
    by_tier = {root["kind"]: root["node"] for root in plan["roots"]}
    assert by_tier["experiment"] == "exp:000002", by_tier
    assert by_tier["literature"] == "lit:000009", by_tier
    assert by_tier["definition"] == "stmt:000001", by_tier
    assert by_tier["self_contained_proof"] == "stmt:000020", by_tier


@pytest.mark.parametrize("field,value,needle", [
    ("method", "numeric", "exhaustive_search"),
    ("result", "inconclusive", "supports"),
    ("certificate", {"kind": "witness"}, "enumeration_bound"),
    ("search_bound", {}, "search_bound"),
    ("code_path", None, "code_path"),
    ("code_hash", "", "code_hash"),
    ("exit_code", None, "exit_code"),
    ("exit_code", 3, "不是 0"),
    ("status", "voided", "撤销"),
])
def test_experiment_root_needs_every_row_level_fact(field, value, needle) -> None:
    """反真空：穷举实验那一档的每一格都承重 —— 抽掉哪一格，`why` 就点名哪一格。"""
    row = copy.deepcopy(EX4["experiments"][0])
    row[field] = value
    got = PP.experiment_root_reading(row)
    assert got["root"] is False, (field, got)
    assert needle in got["why"], (field, got["why"])


def test_experiment_root_positive_reading() -> None:
    """正控：四格齐的穷举行是根，且档位是 `experiment`（不是别的档）。"""
    got = PP.experiment_root_reading(EX4["experiments"][0])
    assert got["root"] is True and got["tier"] == "experiment", got
    assert "exhaustive_search" in got["why"], got["why"]


def test_concept_without_definition_is_not_a_root() -> None:
    """概念的定义还没到 ⇒ 不是根，理由是 pending_definition（不是「缺证明」）。"""
    ex = copy.deepcopy(EX4)
    for row in ex["statements"]:
        if row["stmt_id"] == "000001":
            row["statement_full"] = ""
            row["proof_text"] = ""
    got = PP.plan_path(["000010"], statements=ex["statements"],
                       dependencies=ex["dependencies"],
                       experiments=ex["experiments"], literature=ex["literature"])
    assert got["checked"] is False, got
    why = "；".join(item["why"] for item in got["missing"])
    assert "pending_definition" in why, why
    assert "定义还没到" in why, why


def test_literature_not_on_the_shelf_is_not_a_root() -> None:
    """引文成果不在册 ⇒ 不是根（`文献不在册`），且整条路 checked=False。"""
    ex = copy.deepcopy(EX4)
    ex["literature"] = []
    got = PP.plan_path(["000010"], statements=ex["statements"],
                       dependencies=ex["dependencies"],
                       experiments=ex["experiments"], literature=[])
    assert got["checked"] is False, got
    why = "；".join(item["why"] for item in got["missing"])
    assert "文献不在册" in why, why


def test_experiment_index_uses_experiment_id_not_exp_id() -> None:
    """死索引回归：9 行 experiments 必须建出 9 个键（旧写法 `exp_id` 只建出 1 条空键）。"""
    rows = []
    for i in range(1, 10):
        row = copy.deepcopy(EX4["experiments"][0])
        row["experiment_id"] = f"{i:06d}"
        rows.append(row)
    graph = _DepGraph(stmts=[], deps=[], exps=rows, lits=[], root=None)
    assert len(graph.exps) == 9, sorted(graph.exps)
    assert "000001" in graph.exps and "" not in graph.exps, sorted(graph.exps)
    ok, why = graph.is_root("exp:000001")
    assert ok, why
    assert graph.is_root("exp:000009")[0] is True
