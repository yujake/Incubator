# -*- coding: utf-8 -*-
"""M 侧教法：用户说停时，第一动作是 conductor.stop（缺省优雅停），不是 closing/final。

2026-12-19 真机：用户插话“优雅停”后，M 只调了 conductor.closing / conductor.void_items，
没有调 conductor.stop；三次 final 被 final_refused 拒，进程 exit 5。M 的 14 条 skills
里 `conductor.stop` 出现 0 次、`优雅停` 只在“唤醒-逐条审批”里讲后果；而“收工-一份权威结论”
有 6381 字讲 closing/final。教法重心偏了 ⇒ 补一条显眼的「先叫停」手册，并让收工手册先排除它。
"""
from __future__ import annotations

import pathlib
import sys

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import agent_prompts as AP  # noqa: E402
from agentflow import agent_skills as AS  # noqa: E402
from agentflow import stop_reasons as SR  # noqa: E402
from agentflow.tools import build_registry  # noqa: E402


def test_m_skills_teach_user_stop_intent_goes_to_conductor_stop_first():
    skills = {s.slug: s for s in AS.skills_for("M")}
    assert "叫停-优雅停" in skills, sorted(skills)
    body = skills["叫停-优雅停"].body
    assert "先调conductor.stop" in body, body
    assert "stop_file→4" in body and "final_refused→5" in body, body
    assert "不要closing/final" in body, body
    # 教法的落地：M 渲染后的 system prompt 里就在 skills 段（不是只藏在政策段）
    text = AP.system_prompt("M", registry=build_registry().registry)
    assert "叫停-优雅停" in text
    assert "先调conductor.stop" in text
    assert text.index("叫停-优雅停") < text.index("收工-一份权威结论")


def test_mid_run_stop_exit_code_is_four_and_final_refused_is_five():
    """用户/父/预算叫停是 4；收工门拒 final 是 5（不要把两者混为 '优雅停'）。"""
    assert SR.STOP_REASONS["stop_file"][0] == 4
    assert SR.STOP_REASONS["force_stop"][0] == 4
    assert SR.STOP_REASONS["budget"][0] == 4
    assert SR.STOP_REASONS["interrupted_by_parent"][0] == 4
    assert SR.STOP_REASONS["final_refused"][0] == 5
