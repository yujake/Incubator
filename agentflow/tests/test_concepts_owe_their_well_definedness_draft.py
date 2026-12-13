# -*- coding: utf-8 -*-
"""概念（非命题类）没有稿时，那一份欠优化算 B 自己的账。

## 业主口径（2026-12-05 逐字）

「概念的产出多是 B 侧从引文产出，通常首次提交时无法摘录到引文关于概念的良定性证明，
需在优化侧补齐。」

⇒ 概念的良定义稿与一般手稿同一条链，差别只在谁产出（裁定 甲：B 产出
`reports/b-proof-<号>.md`）。首次提交时摘不到良定性证明是「常态」，不是"没有稿"的错误：
那一份由优化侧开空白 b 稿、B 写完、V 签、B 收录。

## 改前（真机 `projects/task-flt-1`，137 条概念、0 条落地）

`optimization_bucket(who, has_manuscript=False)` 一律给 `unattributed`，其 docstring 逐字：

    候选没有原稿（has_manuscript=False）—— 它不欠优化，欠的是产出方的稿

于是 137 条概念永远不进 `pending`，B 的收工门 `complete=True`，一次都不会被点名；
盘上 137 个 concept 行 `proof_text` 全空（B 的 9 次 `open_polish_copy` 全指向命题）。

## 判据

a 概念行没有稿 ⇒ 欠优化算 B 的（`pending`）；
b 反真空：定理行没有稿 ⇒ 仍 `unattributed`（没有可归属的稿，不是 B 的账）；
c 反真空：有稿且是我提交的 ⇒ 仍 `pending`（原口径不变）；
d 反真空：别人的稿 ⇒ 仍 `not_mine`。
"""

from __future__ import annotations

import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from agentflow import agent_loop as AL  # noqa: E402

_MINE = {"mine": True, "attribution_known": True, "instance": "B1"}
_NOT_MINE = {"mine": False, "attribution_known": True, "instance": "B2"}
_UNKNOWN = {"mine": False, "attribution_known": False, "instance": ""}


def test_a_a_concept_without_a_draft_is_not_owed_by_kind_alone():
    """a：概念行没有稿 ⇒ 按归属判，不按 kind 一律算成 B 的账（业主：只管自己提交的）。"""
    assert AL.optimization_bucket(_UNKNOWN, has_manuscript=False, kind="concept") == "attribution_unknown"
    assert AL.optimization_bucket(_NOT_MINE, has_manuscript=False, kind="concept") == "not_mine"
    assert AL.optimization_bucket(_MINE, has_manuscript=False, kind="concept") == "pending"


def test_a2_the_statement_row_decides_who_submitted_a_draftless_concept():
    """a2：没有稿时按台账 created_by 判归属（实例标签 ⇒ 认，角色级 ⇒ 归属不明）。"""
    mine = AL._statement_submitter("agent-B-B1", instance="B1", actor="agent-B-B1")
    assert mine["mine"] is True and mine["attribution_known"] is True
    other = AL._statement_submitter("agent-B-B2", instance="B1", actor="agent-B-B1")
    assert other["mine"] is False and other["attribution_known"] is True
    no_label = AL._statement_submitter("secretary-B", instance="B1", actor="agent-B-B1")
    assert no_label["attribution_known"] is False and no_label["mine"] is False


def test_b_a_theorem_without_a_draft_is_still_unattributed():
    """b 反真空：定理行没有稿 ⇒ 仍 unattributed（欠的是产出方的稿）。"""
    assert AL.optimization_bucket(_UNKNOWN, has_manuscript=False, kind="theorem") == "unattributed"
    assert AL.optimization_bucket(_UNKNOWN, has_manuscript=False, kind="") == "unattributed"


def test_c_my_manuscript_is_pending_regardless_of_kind():
    """c 反真空：有稿且是我提交的 ⇒ 仍 pending。"""
    for kind in ("concept", "theorem", ""):
        assert AL.optimization_bucket(_MINE, has_manuscript=True, kind=kind) == "pending"


def test_d_someone_elses_manuscript_is_not_mine():
    """d 反真空：别人的稿 ⇒ 仍 not_mine。"""
    assert AL.optimization_bucket(_NOT_MINE, has_manuscript=True, kind="theorem") == "not_mine"


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
