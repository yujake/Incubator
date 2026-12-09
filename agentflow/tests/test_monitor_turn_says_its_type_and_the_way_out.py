# -*- coding: utf-8 -*-
"""判据：监控回合的提示块要写明「本回合是监控回合 + 四类可用动作」，
拒信要写明「先 finish 再被派」。

## 现场

2026-12-09 的 refusal-table：`monitor_turn_restricted` 20 条，6 个角色各撞一次。
多数不是明知故犯：提示块只写「出口只许这几类」，没有一句话把「本回合是监控回合」
与「要别的动作先 final 再被派」同时写给模型，于是模型要撞一次拒信才知道。

## 判据（正控 4 / 反真空 3）

1. 正控：M 的监控回合提示块含「本回合是监控回合」与四类可用动作；
2. 正控：非 M 的监控回合提示块按它的工具面写（补派 / 收口 / note，不写 watch / guide）；
3. 正控：被拒动作的拒信含「本回合可用：」清单与「先 finish 再被派」；
4. 反真空：把提示块里那一句摘掉（换成空串）⇒ 1 红；
5. 反真空：把提示块换回改前那一句 ⇒ 1 红（改前的写法确实不满足这一条）；
6. 反真空：把拒信的补正句摘掉 ⇒ 3 红。

## 零模型

两处都是纯字符串渲染（树形读数用桩替掉），不调模型、不读盘。
"""
from __future__ import annotations

import pytest

from agentflow import agent_loop as AL
from agentflow import schema as S

#: 改前那一句（有动作清单、没有「本回合是监控回合」与「先 final 再被派」）。
_OLD_EXIT = ("这一回合的出口只许这四类：`conductor.watch`（看全树）/ "
             "`conductor.guide`（给指导）/ 补派（`summon` 一个或 `summon_many` 一批）/ "
             "收口（`final`）。")

_WAKES = {"consumed": [{"wake_id": "w-1", "reason": "时钟到点",
                        "due_at": "2026-12-09T00:00", "mailbox_item_id": "t-9"}]}


class _FakeLoop:
    """`_monitor_block` / `_monitor_refusal` 只读这几个属性（树形读数用桩）。"""

    def __init__(self, role: str) -> None:
        self.role = role
        self.monitor_of = ""
        self._monitor_turn_step = 0
        self._monitor_refusals = 0

    def _tree_reading(self) -> str:
        return "- [t-1] D·running（判据夹具）"


def _monitor_prompt(role: str) -> str:
    return AL.AgentLoop._monitor_block(_FakeLoop(role), wakes=_WAKES, step=0)


def _refusal(role: str) -> str:
    return AL.AgentLoop._monitor_refusal(
        _FakeLoop(role), "tool", {"name": "fs.read"}, step=0)


def _prompt_is_explicit(text: str) -> bool:
    """提示块是否同时说了「本回合是监控回合」与四类可用动作。"""
    return ("本回合是监控回合" in text
            and all(x in text for x in ("conductor.watch", "conductor.guide",
                                        "补派", "`final`")))


# ============================================================ 1 提示块：类型 + 四类
def test_01_the_monitor_prompt_names_the_turn_type_and_the_four_actions() -> None:
    """01（正控）：M 的监控回合提示块把类型与四类可用动作写在同一处。"""
    text = _monitor_prompt(S.CONDUCTOR_ROLE)
    assert "本回合是监控回合" in text, text[-800:]
    assert _prompt_is_explicit(text), text[-800:]


@pytest.mark.parametrize("role", ["B", "D", "E", "F", "G", "H", "V"])
def test_02_non_m_prompt_lists_only_its_own_actions(role: str) -> None:
    """02（正控）：非 M 的提示块写它真有的出口，不写 watch / guide。"""
    text = _monitor_prompt(role)
    assert "本回合是监控回合" in text, text[-800:]
    for needle in ("补派", "`final`", "`note`"):
        assert needle in text, f"{role} 的监控回合读不到「{needle}」：{text[-800:]}"
    assert "conductor.watch" not in text and "conductor.guide" not in text, text[-800:]


def test_03_the_refusal_says_what_is_allowed_and_the_way_out() -> None:
    """03（正控）：被拒动作的拒信给「本回合可用」清单与「先 finish 再被派」。"""
    text = _refusal(S.CONDUCTOR_ROLE)
    assert "本回合可用：" in text, text
    assert "`fs.read`" in text, text
    assert "先 finish 再被派" in text, text


def test_04_non_m_refusal_lists_only_its_own_actions() -> None:
    """04（正控）：非 M 的拒信按它的工具面列可用动作，不把它没有的 watch 写给它是出路。"""
    text = _refusal("E")
    assert "本回合可用：" in text, text
    assert "`note`" in text, text
    assert "conductor.watch" not in text and "conductor.guide" not in text, text


# ============================================================ 5 反真空
def test_05_removing_the_sentence_from_the_prompt_block_turns_01_red(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """05（反真空）：把提示块里那一句摘掉（换成空串）⇒ 01 必红。"""
    monkeypatch.setattr(AL, "monitor_exit_text", lambda role: "")
    text = _monitor_prompt(S.CONDUCTOR_ROLE)
    assert "本回合是监控回合" not in text, text[-800:]
    assert not _prompt_is_explicit(text), (
        "提示块里那一句摘掉之后判据 01 仍然绿 ⇒ 它没有在看那一句")


def test_06_the_pre_change_wording_was_red(monkeypatch: pytest.MonkeyPatch) -> None:
    """06（反真空）：把提示块换回改前那一句 ⇒ 01 必红（那条路真的不满足判据）。"""
    monkeypatch.setattr(AL, "monitor_exit_text", lambda role: _OLD_EXIT)
    text = _monitor_prompt(S.CONDUCTOR_ROLE)
    assert "本回合是监控回合" not in text, text[-800:]
    assert not _prompt_is_explicit(text), (
        "改前那一段只写「出口只许这几类」，判据 01 却仍然绿 ⇒ 它分不出类型面")


def test_07_removing_the_redo_sentence_turns_03_red(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """07（反真空）：把拒信的补正句摘掉（换成空串）⇒ 03 必红。"""
    monkeypatch.setattr(AL, "monitor_redo_text", lambda role, rejected: "")
    text = _refusal(S.CONDUCTOR_ROLE)
    assert "先 finish 再被派" not in text, text
    assert "本回合可用：" not in text, text
