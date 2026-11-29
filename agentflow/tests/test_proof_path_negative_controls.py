# -*- coding: utf-8 -*-
"""CPATH 判据 ④：反真空三刀（去重 / 选路键 / 第四档）。

每一刀都必须让某一格变红 —— 否则那一格是空的（怎么改都绿）：
- 刀 i：摘掉去重 ⇒ 序里出现重复节点；
- 刀 j1：把选路键换回旧的 `(length, proof_no, group)` ⇒ 例 2 的 C 翻成 A 路径
  （业主口径 ③：第四档补上之后，旧排序键会选错；新键靠「新增根」把它接住）；
- 刀 j2：把第四档还原成旧三档 ⇒ 例 2 的 A 路径不可行、整条链 checked=False。

> 收窄一条（复核勘察的纠正）：题面 j 写的是「还原旧三档 ⇒ 例 2 翻成 A 路径」。
> 实测方向相反 —— 旧三档让 A 路径不可行（实验a 没有边、又不是根 ⇒ 依赖没写），
> 链仍会选 B；真正会翻成 A 的是「补了第四档却沿用旧排序键」（j1）。两端都做成判据。
"""
from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from _proof_path_fixture import EX1, EX2, EX3, labels_of, nodes_of, plan_of  # noqa: E402
from agentflow.agent_c import proof_path as PP                              # noqa: E402


def test_i_removing_dedupe_repeats_nodes(monkeypatch) -> None:
    """刀 i：摘掉去重（同一节点落多次）⇒ 例 1/3 的序里出现重复节点。"""
    def _no_dedupe(self, plan):
        for ref in plan.get("order") or []:
            self.emitted.append(ref)
            self.emitted_set.add(ref)
        for ref, reading in (plan.get("roots") or {}).items():
            self.root_of.setdefault(ref, reading)
        self.edges.extend(dict(edge) for edge in plan.get("edges") or [])
        self.choices.extend(dict(choice) for choice in plan.get("choices") or [])

    monkeypatch.setattr(PP._Walker, "_commit", _no_dedupe)
    broken: list[str] = []
    for name, ex in (("ex1", EX1), ("ex3", EX3)):
        nodes = nodes_of(plan_of(ex))
        if len(nodes) > len(set(nodes)):
            broken.append(name)
    assert set(broken) == {"ex1", "ex3"}, broken


def test_j1_old_ranking_key_flips_example2_to_the_a_path(monkeypatch) -> None:
    """刀 j1：选路键换回旧的三元组 ⇒ 例 2 的 C 选 A 路径（而设计要 B）。"""
    def _old_key(rows):
        return min(rows, key=lambda r: (r["length"], r["proof_no"], r["path_group"]))

    monkeypatch.setattr(PP, "_pick_candidate", _old_key)
    plan = plan_of(EX2)
    labels = labels_of(plan)
    assert labels != EX2["expected"], labels
    assert "A" in labels and "实验a" in labels, labels
    choice = plan["choices"][0]
    assert choice["chosen"] == {"proof_no": 1, "path_group": 1}, choice["chosen"]


def test_j2_old_three_tiers_make_the_a_path_unreachable(monkeypatch) -> None:
    """刀 j2：还原旧三档（exp 不是根）⇒ A 路径不可行、A 的链 checked=False。"""
    def _old_three_tiers(row):
        return {"root": False, "tier": "", "proof_grade": False,
                "why": "exp 不是可走到根的节点（手稿不入链）",
                "missing": ["exp 不是可走到根的节点"]}

    monkeypatch.setattr(PP, "experiment_root_reading", _old_three_tiers)
    a_plan = plan_of(EX2, targets=["000010"])          # A ← 实验a
    assert a_plan["checked"] is False, a_plan
    why = "；".join(item["why"] for item in a_plan["missing"])
    assert "手稿不入链" in why, why
    # 例 2 的 C 两条候选：A 路径从「可行」变「不可行」
    plan = plan_of(EX2)
    by_key = {(c["proof_no"], c["path_group"]): c
              for c in plan["choices"][0]["candidates"]}
    assert by_key[(1, 1)]["viable"] is False, by_key[(1, 1)]
    assert by_key[(1, 2)]["viable"] is True, by_key[(1, 2)]
