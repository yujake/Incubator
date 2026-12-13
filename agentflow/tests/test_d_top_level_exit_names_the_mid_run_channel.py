# -*- coding: utf-8 -*-
"""① 判据：顶层 D 那 8 条没有直路的动作，出口必须点名 mid-run 上行通道。

## 病是什么（审计 `temp/audit-de/REPORT.md` §三④-2）

顶层 `run-agent D` 用的是装配注册表，没有 `own.*` 注入点 ⇒ D 的 14 条动作在顶层
只有受控拒 + 出口（`capabilities.UNMATCHED_ACTION_EXITS`）。其中 6 条在出口里给了
"本回合就能做的部分正路"（`probe_c` / `trace_question` / `trace_l3` / `submit_gaps` /
`consider` / `poll`），另外 8 条没有（`ingest` / `ingest_detailed` / `assess` /
`adjudicate` / `research` / `run_round` / `write_report` / `propose_question`）——
出口只说"把这一句交给 M 照抄"。

可 M 的派活发生在「这一趟结束之后」：顶层 D 想在回合中途请 M 现在就把这条动作派下去，
出口里没有一个字告诉它走哪条路。这不是"模型记不住"，是「出口没给路」：拒信是它那一
刻唯一的读数，出口里没有的通道等于不存在。

## 为什么点名的是 `message` / `framework_message`，不是 `conductor.message`

本仓 mid-run 上行的真身是「循环形状 `message`」（`agent_loop.SHAPES` 含 `"message"`，
准入判据 `agent_loop.message_admission`），原生函数面上广告名是 `framework_message`
（`llmseam.META_FUNCTIONS` 那一行 `("framework_message", "message", {...})`）。
`conductor.message` 从来不存在（全仓 `git grep` 0 命中）：写进出口就是让模型去调
一件不存在的工具、白走一步 —— 正是本仓"出口里点名的直路必须是真的工具"那条纪律
（`tests/test_unmatched_action_exits.py::test_e_...`）要防的形态。顺带点名
`conductor.escalate` 是终态（`stop_reason=escalated` ⇒ 退出码 5），别拿它当通道。

## 这一条判四件事

- a 正控：`message` 在形状表里、`framework_message` 在原生面里、`escalated` 真的归 5；
- b 八条出口：每一条都点名 `message 形状` / `framework_message` / 可照抄形态 /
  `conductor.escalate` / `退出码 5`，且出口里出现的每个工具名都在装配出来的工具面上
  （`own.<动作>` 除外 —— 那一份只注入给被召唤的子代理）；
- c 反真空 ①：把这 8 条出口里那句上行通道摘掉 ⇒ b 的那条判据当场红；
- d 反真空 ②：把 `framework_message` 从 `META_FUNCTIONS` 摘掉 ⇒ 同一个纯函数报红
  （证明它真的在读那张表，而不是把名字写死在判据里）。
"""

from __future__ import annotations

import re

import pytest

from agentflow import agent_loop as AL
from agentflow import capabilities as C
from agentflow import cli
from agentflow import llmseam as LS
from agentflow.store import Store
from agentflow.tools import build_registry

#: 顶层没有可用直路的那 8 条（判据表的依据：出口里原来只有"交给 M 照抄"这一段）。
D_EIGHT_NO_DIRECT: tuple[str, ...] = (
    "D.ingest",
    "D.ingest_detailed",
    "D.assess",
    "D.adjudicate",
    "D.research",
    "D.run_round",
    "D.write_report",
    "D.propose_question",
)

#: 工具真名的形状（点号两段、全小写）：`manuscripts/D/*.md` 这类路径与
#: `stop_reason=escalated` 这类键值都不会被它当成工具名。
TOOL_TOKEN = re.compile(
    r"(?<![A-Za-z0-9_.])([a-z][a-z0-9_]*\.[a-z][a-z0-9_]*)(?![A-Za-z0-9_])")

#: 出口里必须出现的五样：正路的名字、它怎么来、可照抄的形态、以及"别走那条终态"。
MUST_NAME: tuple[tuple[str, str], ...] = (
    ("message 形状", "没点名 mid-run 上行的形状名（`message`）"),
    ("framework_message", "没点名原生工具面上的广告名（`framework_message`）"),
    ('{"message": {"to": "M"', "没给可照抄的 message 形态"),
    ("conductor.escalate", "没点名那条终态通道（`conductor.escalate`）"),
    ("退出码 5", "没写清 escalate 是终态（`stop_reason=escalated` ⇒ 退出码 5）"),
)


@pytest.fixture(scope="module")
def tool_surface(tmp_path_factory: pytest.TempPathFactory) -> set[str]:
    """装配出来的工具面（真注册表，默认角色表）。"""
    ws = tmp_path_factory.mktemp("exit-mid-run")
    st = Store(ws)
    st.init()
    return set(build_registry(store=st, workspace_root=ws).registry.names())


def _meta_names(meta: object) -> set[str]:
    """`META_FUNCTIONS` 里广告出去的那些函数名（`(广告名, 目标形状, schema)`）。"""
    return {str(row[0]) for row in meta or () if isinstance(row, (tuple, list)) and row}


def _mid_run_problems(exits: dict[str, str], *, shapes: set[str],
                      meta_names: set[str], tools: set[str]) -> list[str]:
    """纯函数（可负控）：8 条出口是否点名了那条真的 mid-run 通道。

    三处都从"传进来的读数"判，不把名字写死：形状表、原生面那张表、装配出来的工具面。
    """
    problems: list[str] = []
    if "message" not in shapes:
        problems.append("`agent_loop.SHAPES` 里没有 message 形状 —— 出口教的那条路不存在")
    if "framework_message" not in meta_names:
        problems.append("`llmseam.META_FUNCTIONS` 里没有 framework_message —— "
                        "出口点的名字在原生工具面上不存在")
    for key in D_EIGHT_NO_DIRECT:
        text = str(exits.get(key) or "")
        if not text:
            problems.append(f"{key} 没有出口（顶层叫它只会落回 unknown_tool）")
            continue
        for needle, why in MUST_NAME:
            if needle not in text:
                problems.append(f"{key} 的出口{why}")
        # 负控①：不许点名一件不存在的工具（`conductor.message` 全仓 0 命中）。
        if "conductor.message" in text:
            problems.append(f"{key} 的出口点名了不存在的工具 conductor.message")
        # 负控②：出口里出现的每个工具名都要在工具面上。`own.<动作>` 不算 ——
        # 那一份只注入给被召唤的子代理，顶层本来就没有它（这正是这条出口在解释的事）。
        for token in sorted(set(TOOL_TOKEN.findall(text))):
            if token.startswith("own."):
                continue
            if token not in tools:
                problems.append(f"{key} 的出口点名了工具面上没有的 {token}")
    return problems


def _real_exits() -> dict[str, str]:
    return {key: C.own_action_exit(*key.split(".")) for key in D_EIGHT_NO_DIRECT}


def test_a_the_mid_run_channel_really_exists() -> None:
    """a 正控：`message` 形状 / `framework_message` 广告名 / `escalated` 归 5，都真的在。"""
    assert "message" in AL.SHAPES, AL.SHAPES
    pairs = {str(row[0]): str(row[1]) for row in LS.META_FUNCTIONS}
    assert pairs.get("framework_message") == "message", (
        "原生工具面上没有把 framework_message 翻成 message 形状 ⇒ 出口教的名字调不通："
        f"{sorted(pairs)}")
    # `escalate` 是终态：走通它的那一趟以 `stop_reason=escalated` 收工，退出码 5。
    assert cli.EXIT_CODE_BY_STOP.get("escalated") == 5, cli.EXIT_CODE_BY_STOP
    # 顶层 D → M 的留言在准入面上是放行的（`partners_out` 那一支）：
    assert AL.message_admission("D", "M") == "", AL.message_admission("D", "M")


def test_b_the_eight_exits_name_it_and_every_name_resolves(tool_surface: set[str]) -> None:
    """b 正控：8 条出口逐条点名那条路，且出口里的工具名一个都不是编的。"""
    assert all(f"D.{k.split('.', 1)[1]}" in C.UNMATCHED_ACTION_EXITS
               for k in D_EIGHT_NO_DIRECT), sorted(C.UNMATCHED_ACTION_EXITS)
    problems = _mid_run_problems(_real_exits(), shapes=set(AL.SHAPES),
                                 meta_names=_meta_names(LS.META_FUNCTIONS),
                                 tools=tool_surface)
    assert problems == [], problems


def test_c_dropping_the_sentence_makes_the_same_criterion_red(
        tool_surface: set[str]) -> None:
    """c 反真空：把这 8 条出口里那句上行通道摘掉 ⇒ b 的判据当场红。"""
    doctored = {key: text.replace(C.MID_RUN_UP_CHANNEL, "")
                for key, text in _real_exits().items()}
    assert doctored != _real_exits(), "摘掉之后文本没变 —— 这句不是出口的一部分"
    problems = _mid_run_problems(doctored, shapes=set(AL.SHAPES),
                                 meta_names=_meta_names(LS.META_FUNCTIONS),
                                 tools=tool_surface)
    keys = {key for key in D_EIGHT_NO_DIRECT
            if any(p.startswith(key) for p in problems)}
    assert keys == set(D_EIGHT_NO_DIRECT), (
        f"摘掉那句之后只有这些出口报红：{sorted(keys)} —— 判据没钉住全部 8 条")


def test_d_dropping_the_native_name_from_the_meta_table_is_red(
        tool_surface: set[str]) -> None:
    """d 反真空：`framework_message` 不在那张表里 ⇒ 同一个纯函数报红（不是写死的名字）。"""
    kept = tuple(row for row in LS.META_FUNCTIONS if str(row[0]) != "framework_message")
    assert len(kept) == len(LS.META_FUNCTIONS) - 1, (
        "`META_FUNCTIONS` 里没有 framework_message 那一行 —— 前置不成立")
    problems = _mid_run_problems(_real_exits(), shapes=set(AL.SHAPES),
                                 meta_names=_meta_names(kept),
                                 tools=tool_surface)
    assert any("framework_message" in p for p in problems), problems
