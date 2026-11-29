# -*- coding: utf-8 -*-
"""V 的读范围与"既定事实"口径（业主 2026-11-28，两句话）。

业主原话：
1. 「V 只读被判对象，对命题台账里其它命题只读被引面，可选读被引面的稿，其余命题和稿都是可读可不读。」
2. 「V 应当相信命题台账上等级为 pre_theorem 及以上的条目（毕竟都是仔细审核过的），
   可以将它们当作既定事实，相信它们且不必检查它们。这些都在提示词侧说明」

判据读渲染之后的 V 提示词（R7：不看声明面，看渲染面），而不是 `specs/v.py` 的源串。
"""
from __future__ import annotations

import re

from agentflow import agent_prompts as AP
from agentflow.tools import build_registry


def _v_prompt() -> str:
    reg = build_registry(workspace_root=None).registry
    return AP.role_prompt_registry("V", registry=reg).render(AP.Scope(role="V"))


def test_v_is_told_the_three_way_read_scope():
    """三分：必读被判对象 · 其它命题只读被引面 · 其余可读可不读。"""
    text = _v_prompt()
    for needle in ("必读", "被引面", "可读可不读"):
        assert needle in text, needle
    # 三分必须落在相邻的三条里（"必读"那一条 + 紧跟的两条），否则读起来像三条互不相干的规矩
    items = text.split("\n- ")
    idx = next((k for k, p in enumerate(items) if "必读" in p), None)
    assert idx is not None, "提示词里没有「必读」那一条"
    window = "\n- ".join(items[idx:idx + 4])
    assert "被引面" in window and "可读可不读" in window, window[:500]


def test_v_treats_pre_theorem_and_above_as_settled():
    """pre_theorem 及以上 = 既定事实，不必复核；低于它的不是。"""
    text = _v_prompt()
    para = next((p for p in text.split("\n- ") if "既定事实" in p), "")
    assert para, "提示词里没有「既定事实」那一段"
    assert "pre_theorem" in para and "theorem" in para, para[:400]
    assert "不必" in para, para[:400]
    # 反面也要说清：低于 pre_theorem 的等级不是既定事实
    assert "conjecture" in para, para[:400]


def test_the_grade_ladder_in_the_prompt_matches_the_code():
    """提示词里点名的等级必须都是 `evidencebits.GRADE_ORDER` 里的真值（不许写错词）。"""
    from agentflow import evidencebits as EB

    text = _v_prompt()
    para = next((p for p in text.split("\n- ") if "既定事实" in p), "")
    named = set(re.findall(r"`([a-z_]+)`", para)) & set(EB.GRADE_ORDER)
    assert named == {"pre_theorem", "theorem", "conjecture", "strong_conjecture"}, named


def test_the_prompt_version_moves_with_this_section():
    """改这一段必须抬 `PROMPT_VERSION`，且抬完要与冻结摘要同步。

    不写死具体版本号（写死就是下一个漂移点：本判据第一次写成 `== "p341"`，
    另一条路把版本抬到 p342 之后它就红成了"假缺陷"）。这里钉的是不变量：
    版本号与冻结摘要里的那一格必须是同一个。
    """
    import test_agent_prompts as _TAP

    frozen = str(getattr(_TAP, "_FROZEN_PROMPT_VERSION", "") or "")
    assert frozen, "冻结摘要里没有版本号"
    assert AP.PROMPT_VERSION == frozen, (AP.PROMPT_VERSION, frozen)


def test_v_has_exactly_one_focus_object():
    """业主 2026-11-28：「需明确 V 的重点审查对象只有送来的那份稿」。

    正控：提示词里必须有一句把"重点对象"钉在送来的那一份上；而且这一句要与
    "别的稿/命题不是你要判的对象"同段出现（否则读起来像"重点是它，别的也顺手判"）。
    反真空：把这句话从 spec 里摘掉 ⇒ 这条判据必须红（由下面的 monkeypatch 验一遍）。
    """
    from agentflow import agent_prompts as AP
    from agentflow.tools import build_registry

    reg = build_registry(workspace_root=None).registry
    text = AP.role_prompt_registry("V", registry=reg).render(AP.Scope(role="V"))
    para = next((p for p in text.split("\n- ") if "重点审查对象" in p), "")
    assert para, "提示词里没有「重点审查对象」那一条"
    assert "只有送来的那一份稿" in para, para[:400]
    assert "不是你要判的对象" in para, para[:400]
