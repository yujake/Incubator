# -*- coding: utf-8 -*-
"""判据：`prompt_facts()` 的全部键都能喂给 `system_prompt`（含 selfheal），且 selfheal 不进 system。

2026-12-16 只读审计（prompt-efghvlm 第 6 条）：`prompt_facts` 返回 16 键（含 `selfheal`），
而 `role_prompt_registry` 只收 15 键 ⇒ 照文档 `system_prompt(..., **prompt_facts())` 会
TypeError；生产 `agent_loop` 靠手工剔除 selfheal 绕开。
"""
from __future__ import annotations

import pathlib
import sys

SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from agentflow import agent_prompts as AP      # noqa: E402
from agentflow.tools import build_registry    # noqa: E402


def test_all_prompt_facts_keys_are_accepted_by_system_prompt() -> None:
    reg = build_registry().registry
    facts = AP.prompt_facts()
    assert "selfheal" in facts
    rendered = AP.system_prompt("M", registry=reg, **facts)
    assert rendered


def test_selfheal_value_does_not_change_the_system_prompt() -> None:
    reg = build_registry().registry
    one = AP.system_prompt("M", registry=reg, **AP.prompt_facts(selfheal="甲"))
    two = AP.system_prompt("M", registry=reg, **AP.prompt_facts(selfheal="乙"))
    assert one == two
