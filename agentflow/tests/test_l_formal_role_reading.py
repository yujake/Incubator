# -*- coding: utf-8 -*-
"""L 这一岗在 Lean 开关两档下的读数：开档活着，关档是「这一档里不存在」。

业主 2026-12-11 的裁定逐字：「L 是需要的，是在 Lean 开关开后实际工作的角色」。

这一份只钉两件此前没有机器读数的事：

1. 关档时 `machine_face()` 的 `formal_role` 必须说清「L 不是没干活，是这一趟
   Lean 关着」—— 只把 L 从角色表里摘掉、不给一句为什么，读的人会把它读成
   「L 从未被派」；
2. 开档时同一格必须说 L 存在，且它的工具面里真有三件 `formal.*`。

判据是成对的：开档正控、关档正控、以及反真空（把唯一判定入口
`leanscope.is_hidden` 钉成恒 False ⇒ 关档那一格必须跟着变成「存在」，于是关档
正控就红了）。没有第三条，第一条在一个恒 False 的桩上也会绿。
"""
from __future__ import annotations

import pathlib

import pytest

from agentflow import agent_prompts as AP
from agentflow import leanscope as LS
from agentflow import settings as SET
from agentflow.tools import build_registry
from agentflow.webui import readers

from conftest import restore_lean_baseline

#: L 的三件工具（`formal_tools.register` 的装配清单）。
FORMAL_TOOLS = ("formal.formalize", "formal.check_formal", "formal.record")

#: 页面必须读的那两格（`Machine.tsx` 的 `formal_role.hidden` / `.detail`）。
PAGE_NEEDLES = ("formal_role.hidden", "formal_role.detail")


def _page_problems(text: str) -> list[str]:
    """页面是否把 `formal_role` 的两格真读上屏（返回缺的那些）。"""
    return [needle for needle in PAGE_NEEDLES if needle not in text]


def _off_reading_problems(role: dict) -> list[str]:
    """关档正控：这一格必须说「不存在 + Lean 关着 + 不是从未被派 / 没干活」。"""
    problems: list[str] = []
    if role.get("hidden") is not True:
        problems.append(f"hidden 不是 True：{role.get('hidden')!r}")
    if role.get("state") != "hidden":
        problems.append(f"state 不是 hidden：{role.get('state')!r}")
    if role.get("reason") != "lean_off":
        problems.append(f"reason 不是 lean_off：{role.get('reason')!r}")
    detail = str(role.get("detail") or "")
    for needle in ("Lean", "关", "从未被派", "没干活"):
        if needle not in detail:
            problems.append(f"detail 里没有 {needle!r}：{detail!r}")
    return problems


def _face(monkeypatch: pytest.MonkeyPatch, on: bool) -> dict:
    """钉住开关档并现读一次本机面（进 / 断 / 出由调用方的 finally 负责）。"""
    monkeypatch.setenv(SET.ENV_LEAN_ENABLED, "1" if on else "0")
    AP.reset_toolchain_readings()
    return readers.machine_face("")


def test_on_l_exists_and_the_reading_says_so(monkeypatch: pytest.MonkeyPatch,
                                             tmp_path: pathlib.Path) -> None:
    """开档正控：L 渲染得出来、工具面 >0、`formal_role` 说「存在」。"""
    try:
        face = _face(monkeypatch, True)
        build = build_registry()
        tools = sorted(spec.name for spec in build.registry.for_role("L"))
        assert set(FORMAL_TOOLS) <= set(tools), tools
        text = AP.system_prompt("L", registry=build.registry,
                                task="形式化一条已登记的命题", workspace_root=str(tmp_path))
        assert len(text) > 20000, len(text)
        role = face["formal_role"]
        assert role["state"] == "present" and role["hidden"] is False, role
        assert role["reason"] == "lean_on", role
        assert "formal.formalize" in role["detail"], role["detail"]
        assert "L → C" in role["detail"] or "L 派 C" in role["detail"], role["detail"]
        page = (pathlib.Path(__file__).resolve().parents[1]
                / "ui" / "src" / "pages" / "Machine.tsx").read_text(encoding="utf-8")
        assert not _page_problems(page), _page_problems(page)
        # 负控：把页面读的那一格删掉 ⇒ 页面判据必须报出来（不是正则永不匹配）。
        assert _page_problems(page.replace("formal_role.detail", "detail")), \
            "页面不再读 formal_role.detail，判据却一声不吭"
    finally:
        restore_lean_baseline(monkeypatch)


def test_off_the_reading_names_the_switch_not_a_missing_dispatch(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """关档正控：L 是 RoleHidden，且读数逐字说「不是从未被派 / 没干活」。"""
    try:
        face = _face(monkeypatch, False)
        build = build_registry()
        assert build.registry.for_role("L") == [], "关档时 L 的工具面不是空的"
        with pytest.raises(LS.RoleHidden) as caught:
            AP.system_prompt("L", registry=build.registry, task="形式化一条命题")
        assert "lean_off" in str(caught.value), str(caught.value)
        role = face["formal_role"]
        assert _off_reading_problems(role) == [], _off_reading_problems(role)
    finally:
        restore_lean_baseline(monkeypatch)


def test_never_hiding_turns_the_off_reading_red(monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空：把 `is_hidden` 钉成恒 False ⇒ 关档那一格必须跟着变成「存在」。

    这一条证明 `formal_role` 真的读了唯一判定入口，而不是自己另判一遍
    `settings.lean_enabled`。钉完之后 `lean.reason` 仍是 `lean_off`，而 `state`
    变成 `present` —— 这正是「关档正控」要抓的那种自相矛盾。
    """
    try:
        assert _off_reading_problems(_face(monkeypatch, False)["formal_role"]) == []
        monkeypatch.setattr(LS, "is_hidden", lambda role: False)
        role = readers.machine_face("")["formal_role"]
        assert role["hidden"] is False and role["state"] == "present", role
        assert role["reason"] == "lean_off", role
        assert _off_reading_problems(role), (
            "把 is_hidden 钉成恒 False 之后关档判据仍然全绿 ⇒ 它是真空的")
        # 同一条反真空的另一半：关档时 L 的提示词本来该被 RoleHidden 拒掉；
        # 把判定摘掉之后它必须能渲出来 —— 这证明上一版关档正控不是"永远渲不出来"。
        text = AP.system_prompt("L", registry=build_registry().registry,
                                task="形式化一条已登记的命题")
        assert len(text) > 20000, len(text)
    finally:
        restore_lean_baseline(monkeypatch)
