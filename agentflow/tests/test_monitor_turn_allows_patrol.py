# -*- coding: utf-8 -*-
"""判据：监控回合放行 conductor.patrol / conductor.patrol_verdict（O7 15:13 真机）。

O7 15:13 M 在监控回合调 conductor.patrol：MONITOR_TURN_TOOLS 只有 watch/guide，
被 monitor_turn_restricted 拒；轮查 SOP 第①步就是 conductor.patrol、第②步是
patrol_verdict，因此那条路上轮查 SOP 走不通。两件都是 M 自己的监控/指导动作，
不是"开新研究方向"；放行这两件，watch/guide/补派/收口/note 原样。
"""
from __future__ import annotations

from agentflow import agent_loop as AL
from agentflow import schema as S


class _FakeLoop:
    def __init__(self, role: str) -> None:
        self.role = role
        self._monitor_turn_step = 0
        self._monitor_refusals = 0


def _refusal(role: str, name: str) -> str:
    return AL.AgentLoop._monitor_refusal(
        _FakeLoop(role), "tool", {"name": name}, step=0)


def test_patrol_tools_are_allowed_in_a_monitor_turn() -> None:
    for name in ("conductor.patrol", "conductor.patrol_verdict"):
        assert _refusal(S.CONDUCTOR_ROLE, name) == "", (name, _refusal(S.CONDUCTOR_ROLE, name))
    # 反真空：别的工具仍被拒；watch/guide 也仍放行。
    assert _refusal(S.CONDUCTOR_ROLE, "fs.read")
    for name in ("conductor.watch", "conductor.guide"):
        assert _refusal(S.CONDUCTOR_ROLE, name) == "", name


def test_monitor_actions_text_for_m_lists_patrol_but_non_m_does_not() -> None:
    text = AL.monitor_actions_text(S.CONDUCTOR_ROLE)
    for name in ("conductor.patrol", "conductor.patrol_verdict"):
        assert name in text, text
    other = AL.monitor_actions_text("E")
    assert "conductor.patrol" not in other and "conductor.watch" not in other, other
