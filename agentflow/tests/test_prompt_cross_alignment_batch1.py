# -*- coding: utf-8 -*-
"""提示词交叉对齐（2026-12-16 批次）：提示词/手册/动作声明与产品真身逐处对上。

每条都同时给正控（新真名读得到）与反真空（旧错句回灌必红由各自既有判据守）：
- F：没有 `F → B` 这条边（specs/f 与 F 手册不再教「直接派 B 入库」）；
- D：V 的入边是 B / E / F，不是「只能由 F 派」；
- M/G/H：论文那一格在 `readings["delivery"]["bodies"]["paper"]`，顶层没有 `readings["paper"]`；
- A：报告真身 `manuscripts/A/a-report-<号>.md`（旧 `work/A/lit-*.md` 不该再出现在提示词里）；
- 工具面「可改」只收 write_local / write_own；纯计算工具单独一句；
- READ_USAGE 段头不再承诺只说只读件；V 的坏稿名两支都在。
"""
from __future__ import annotations

import pathlib
import sys

SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from agentflow import agent_prompts as AP      # noqa: E402
from agentflow import capabilities as CAP      # noqa: E402
from agentflow.tools import build_registry    # noqa: E402


def _prompt(role: str) -> str:
    return AP.system_prompt(role, registry=build_registry().registry)


def test_f_has_no_f_to_b_edge_claim() -> None:
    assert "B" not in CAP.ALLOWED_EDGES["F"], CAP.ALLOWED_EDGES["F"]
    text = _prompt("F")
    assert "若你直接派 B 入库" not in text
    assert "`F → B` 是直接边" not in text
    assert "你没有到 B 的边" in text


def test_d_knows_v_in_edges_and_default_report_path() -> None:
    text = _prompt("D")
    assert "V 只能由" not in text
    assert "V 的入边是 B / E / F" in text
    assert "`F → B` 都是直接边" not in text
    assert "<qid>-research.md" not in text
    assert "d-research-<号>.md" in text


def test_mgh_point_at_the_retired_delivery_reading() -> None:
    for role in ("M", "G", "H"):
        text = _prompt(role)
        assert 'readings["delivery"]["bodies"]["paper"]' in text, role
        assert "receipt_matches_tex" in text, role
        assert '`readings["paper"]`' not in text, role
        assert 'verdict="drifted"' not in text, role


def test_a_prompt_names_the_real_report_path() -> None:
    text = _prompt("A")
    assert "work/A/lit-" not in text
    assert "manuscripts/A/a-report-" in text


def test_tool_rows_do_not_count_none_side_effects_as_writable() -> None:
    text = _prompt("D")
    assert "纯计算/自查" in text
    assert "attack.check_budget" in text
    assert "只读不落库" not in text
    assert "读数/自查/写口入口" in text


def test_v_prompt_owns_both_bad_manuscript_codes() -> None:
    text = _prompt("V")
    assert "bad_manuscript_path" in text
    assert "bad_manuscript_name" in text
