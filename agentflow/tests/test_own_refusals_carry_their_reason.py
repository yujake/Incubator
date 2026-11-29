# -*- coding: utf-8 -*-
"""空心拒信（2026-11-28，真机异常）：动作级拒绝必须把理由送到模型眼前。

真机读数（`projects/sunflower-digest-3` / `-2` / `sylow-4` / `lp-ball-22`）：
`own.land_manuscript` 被拒 32 次，模型每次只看到

    {"kind": "refused", "reason": "被拒", "refusal_reason": ""}

根因：B 的 `land_manuscript` 把理由写 `why`、受控码写 `refused` 两格，而 `agent_loop`
的 own.* 拒信链只读 `reason` / `error` / `detail` —— 两格都在白名单外，于是整条理由被吞掉。
后果不是"报错"，是模型照着空拒信重试（sd2 三分钟内连试 12 次）。
"""
from __future__ import annotations

from agentflow import agent_loop as AL
from agentflow.tools.base import ToolRegistry


class _FakeInner:
    """内层后端：`known_roles` 说 B 在，`call` 直接吐出夹具的拒绝返回值。"""

    def __init__(self, got: dict) -> None:
        self.got = got
        self.calls: list[dict] = []

    def known_roles(self):
        return {"B"}

    def call(self, role, action, params, **kw):
        self.calls.append({"role": role, "action": action, "params": dict(params or {})})
        return dict(self.got)


def _own_refusal(**got) -> dict:
    """走一遍 `own.<动作>` 的拒信链（真注册表 + 假内层），返回模型看到的那个 dict。"""
    backend = object.__new__(AL.LlmBackend)
    backend.inner = _FakeInner({"ok": False, **got})
    registry = backend._registry_with_own_action(
        ToolRegistry(name="fixture"), role="B", action="land_manuscript")
    spec = registry.get("own.land_manuscript")
    return spec.handler()


def test_a_refusal_that_says_why_is_shown_to_the_model():
    """正控：`why` 与 `refused` 两格都要进理由与受控码。"""
    got = _own_refusal(why="证明稿的路径组对不上（要 p1，给的是 p2）", refused="bad_path_group")
    assert got["ok"] is False
    assert got["kind"] == "bad_path_group", got
    assert "路径组对不上" in got["reason"], got
    assert got["refusal_reason"] == "bad_path_group", got


def test_the_two_reading_keys_are_in_the_whitelist():
    """白名单里必须有这两格 —— 没有的话模型连"动作说了什么"都读不到。"""
    assert "why" in AL._OWN_REFUSAL_READING_KEYS
    assert "refused" in AL._OWN_REFUSAL_READING_KEYS


def test_a_refusal_without_any_reason_still_says_it_was_refused():
    """三态：动作什么都没说时，至少不许崩、也不许折成成功。"""
    got = _own_refusal()
    assert got["ok"] is False
    assert got["reason"], got
