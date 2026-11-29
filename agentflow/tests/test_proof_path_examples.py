# -*- coding: utf-8 -*-
"""CPATH 判据 ①：三个验收例子逐位相等（业主 2026-11-26 的设计原样）。

判据（题面 a/b/c/d/e + 去重 + 反真空 h）：
- a/b/c：例 1/2/3 的 `order` 与设计逐位相等（序列相等，不是包含）；
- d：例 1 的 `excluded` 里有 C 与 概念2，且原因分别是「不是任何目标的前提」与
  「只服务 C」；
- e：例 2 的 C 走 B 路径，`choices` 的候选读数能复算「A 路径多引入 1 个本文别处用不到
  的根（exp:000001）」；
- 去重：序里没有重复节点；
- 反真空 h：把「按首用位置排」换成任意定序（逆序）⇒ 三个例子里至少两个红。
"""
from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from _proof_path_fixture import EX1, EX2, EX3, labels_of, nodes_of, plan_of  # noqa: E402
from agentflow.agent_c import proof_path as PP                             # noqa: E402


def test_a_example1_order_is_definition_a_b_d_e() -> None:
    """a：例 1 写 E ⇒ `概念1 → A → B → D → E`（C 与 概念2 不出现）。"""
    got = labels_of(plan_of(EX1))
    assert got == EX1["expected"], got
    assert "C" not in got and "概念2" not in got, got


def test_b_example2_order_takes_the_b_path() -> None:
    """b：例 2 写 D ⇒ `概念1 → B → C → D`（C 选 B 那条路径）。"""
    got = labels_of(plan_of(EX2))
    assert got == EX2["expected"], got
    assert "A" not in got and "实验a" not in got, got


def test_c_example3_order_interleaves_d_and_e_by_closure_size() -> None:
    """c：例 3 写 D 与 E ⇒ 8 位序逐位相等（概念2 落在第 6 位，不是第 2 位）。"""
    got = labels_of(plan_of(EX3))
    assert got == EX3["expected"], got


def test_d_example1_explains_why_c_and_concept2_are_out() -> None:
    """d：例 1 的 `excluded` 含 C 与 概念2，原因正确（不是只列名字）。"""
    plan = plan_of(EX1)
    reasons = {item["label"]: item["why"] for item in plan["excluded"]}
    assert "C" in reasons and "概念2" in reasons, reasons
    assert "不是任何目标的前提" in reasons["C"], reasons["C"]
    assert "只服务 C" in reasons["概念2"], reasons["概念2"]
    assert "C 不在路径上" in reasons["概念2"], reasons["概念2"]


def test_e_example2_choice_reason_is_recomputable() -> None:
    """e：例 2 的 `choices` 选第 2 组（B），逐候选给新增根——可照着复算。"""
    plan = plan_of(EX2)
    assert len(plan["choices"]) == 1, plan["choices"]
    choice = plan["choices"][0]
    assert choice["node"] == "stmt:000012" and choice["label"] == "C", choice
    assert choice["chosen"] == {"proof_no": 1, "path_group": 2}, choice["chosen"]
    by_key = {(c["proof_no"], c["path_group"]): c for c in choice["candidates"]}
    a_path = by_key[(1, 1)]
    b_path = by_key[(1, 2)]
    assert a_path["new_roots"] == 1 and a_path["new_root_nodes"] == ["exp:000001"], a_path
    assert b_path["new_roots"] == 0 and b_path["new_root_nodes"] == [], b_path
    assert "多引入 1 个本文别处用不到的根" in choice["why"], choice["why"]
    assert "exp:000001" in choice["why"], choice["why"]
    assert a_path["chosen"] is False and b_path["chosen"] is True, choice["candidates"]


def test_f_orders_are_deduped() -> None:
    """去重：三个例子的序里没有重复节点（`len(order) == len(set(order))`）。"""
    for ex in (EX1, EX2, EX3):
        nodes = nodes_of(plan_of(ex))
        assert len(nodes) == len(set(nodes)), nodes


def test_h_removing_first_use_order_breaks_at_least_two_examples(monkeypatch) -> None:
    """反真空 h：把「按首用位置排」换成任意定序（逆序）⇒ 至少两个例子红。

    这一刀证明 a/b/c 的绿来自那条排序规则本身，不是「怎么排都能过」。
    """
    def _arbitrary_order(snapshot, walker):
        return [{"node": node, "kind": snapshot.kind(node),
                 "label": snapshot.label(node), "why": "任意定序（反真空）"}
                for node in reversed(walker.emitted)]

    monkeypatch.setattr(PP, "_order_items", _arbitrary_order)
    broken = [name for name, ex in (("ex1", EX1), ("ex2", EX2), ("ex3", EX3))
              if labels_of(plan_of(ex)) != ex["expected"]]
    assert len(broken) >= 2, f"任意定序竟然还能逐位等于设计：{broken}"
