# -*- coding: utf-8 -*-
"""C1FIX-TIME 判据 ②：`conductor.state` 必须给得出墙钟余量与预算余量。

## 现场（真机 `projects/sylow-1` / sid `2026-11-22e`，只读）

M 第 1 步（13:30:43）`conductor.state` 的 `data` 键只有
`conjectures / programs / queues / registration_refusals / root / states / tables / tasks` ——
没有一格回答"这一趟还剩多少墙钟 / 还剩多少预算"。于是 M 无法给"成文"预留时间：
它 14:34:15 才派 G，而墙钟 14:30:41 已过，`summon` 回来 `取消[deadline] …
wall_clock_sec=3600.0`；这一趟 `agent_run_end` 是 `stop=final_refused`、
`elapsed_sec=3885.3`。

## 判据（只读读数，不改判定）

| # | 判据 | 反真空 |
|---|---|---|
| a | `conductor.state` 的 data 有 `wall_clock`（elapsed / remaining / 上限 / 到点）与 `budget`（已花 / 上限 / 还剩）两块，数值与 `policy` + `meter` 现算一致 | 摘掉任一块（或清空成 `{}`）⇒ 检查函数必红 |
| b | 三态：墙钟不限 / 预算未设 ⇒ `remaining_*` 是 `null`（不是 0、不是"已经用完"）；墙钟到点 ⇒ `deadline_hit=true` 且 `remaining_sec=0.0` | —— |

判定一个字不动：本文件只调 `conductor.state`（只读工具），断言的是读数，不碰
`policy.check` / `budget_note` 的拒信。
"""
from __future__ import annotations

import time
from typing import Any, Mapping

from agentflow.conductor import Conductor, LocalBackend
from agentflow.policy import Policy
from agentflow.store import Store
from agentflow.tools import build_registry
from agentflow.tools import conductor_tools as CT

TASK = "C1FIX-TIME：这一趟还剩多少墙钟、多少预算"

#: 两块读数各自必须答得出的格（键名与 `conductor.state` 的声明同一套）。
WALL_KEYS: tuple[str, ...] = ("checked", "limited", "wall_clock_sec", "elapsed_sec",
                              "remaining_sec", "deadline_hit", "reason")
BUDGET_KEYS: tuple[str, ...] = ("checked", "spent_usd", "usd_budget", "remaining_usd",
                                "over_budget", "reason")


def _margin_problems(data: Mapping[str, Any]) -> list[str]:
    """`conductor.state` 的两块余量读数缺什么（空清单 = 答得出"还剩多少"）。

    纯函数：反真空就是拿"摘掉那一块 / 清空那一块"的副本再喂它一次。
    """
    problems: list[str] = []
    wall = data.get("wall_clock")
    if not isinstance(wall, Mapping):
        problems.append(f"没有 wall_clock 这一块（读到的是 {type(wall).__name__}）")
    else:
        missing = [k for k in WALL_KEYS if k not in wall]
        if missing:
            problems.append(f"wall_clock 缺格：{missing}")
        if wall.get("checked") is not True:
            problems.append("wall_clock.checked 不是 true ⇒ 读不到与「不限」分不开")
        if wall.get("limited") is True and wall.get("remaining_sec") is None:
            problems.append("limited=true 却没有 remaining_sec")
    budget = data.get("budget")
    if not isinstance(budget, Mapping):
        problems.append(f"没有 budget 这一块（读到的是 {type(budget).__name__}）")
    else:
        missing = [k for k in BUDGET_KEYS if k not in budget]
        if missing:
            problems.append(f"budget 缺格：{missing}")
        if budget.get("checked") is not True:
            problems.append("budget.checked 不是 true ⇒ 读不到与「没花钱」分不开")
        if budget.get("usd_budget") is not None and budget.get("remaining_usd") is None:
            problems.append("有上限却没有 remaining_usd")
    return problems


def _state(tmp_path, *, wall_clock_sec: float | None, usd_budget: float | None,
           spent_usd: float | None = None, elapsed_sec: float = 0.0) -> dict[str, Any]:
    """造一个主控工作区，按给定策略/账/已过时间读一次 `conductor.state`。"""
    ws = tmp_path / "ws"
    st = Store(ws)
    st.init()
    if spent_usd is not None:
        with st.tx("usage_ledger", actor="test") as tx:
            tx.upsert("usage_ledger", {
                "usage_id": "000001", "scope": "summon", "role": "F",
                "task_id": "t-f-000001", "tokens_in": 10, "tokens_out": 20,
                "tokens_total": 100, "usd": float(spent_usd), "attempts": 1,
                "at": "2026-11-23T00:00:00+08:00"})
    cond = Conductor(st, policy=Policy(wall_clock_sec=wall_clock_sec,
                                       usd_budget=usd_budget),
                     backend=LocalBackend({}))
    # 已过时间：直接后拨墙钟起点（`_start` 是 monotonic 起点，读侧只看它）。
    if elapsed_sec:
        cond._start = time.monotonic() - float(elapsed_sec)  # noqa: SLF001 - 判据拨钟
        if cond.deadline is not None:
            cond.deadline = cond._start + float(wall_clock_sec or 0.0)
    reg = build_registry(store=st, conductor=cond, workspace_root=ws).registry
    res = reg.call("conductor.state", {}, role="M")
    assert res.ok, res
    return dict(res.data)


# ================================================================ a 两块都在
def test_a_the_state_names_both_margins(tmp_path) -> None:
    """a：有上限、有花销、已跑一段 ⇒ 两块余量的数都对得上。"""
    data = _state(tmp_path, wall_clock_sec=3600.0, usd_budget=10.0,
                  spent_usd=2.5, elapsed_sec=100.0)
    assert _margin_problems(data) == [], _margin_problems(data)

    wall = dict(data["wall_clock"])
    assert wall["limited"] is True and wall["deadline_hit"] is False, wall
    assert float(wall["wall_clock_sec"]) == 3600.0, wall
    assert float(wall["elapsed_sec"]) >= 100.0, wall
    assert 0.0 < float(wall["remaining_sec"]) <= 3505.0, wall

    budget = dict(data["budget"])
    assert float(budget["spent_usd"]) == 2.5, budget
    assert float(budget["usd_budget"]) == 10.0, budget
    assert float(budget["remaining_usd"]) == 7.5, budget
    assert budget["over_budget"] is False, budget


# ================================================================ b 反真空 + 三态
def test_b_removing_either_margin_turns_the_check_red(tmp_path) -> None:
    """b：摘掉 / 清空任一块 ⇒ 同一个检查函数必红；原样那份必须报空（两端都判）。"""
    data = _state(tmp_path, wall_clock_sec=3600.0, usd_budget=10.0,
                  spent_usd=1.0, elapsed_sec=10.0)
    assert _margin_problems(data) == [], _margin_problems(data)
    for broken in ({k: v for k, v in data.items() if k != "wall_clock"},
                   {k: v for k, v in data.items() if k != "budget"},
                   {**data, "wall_clock": {}}, {**data, "budget": {}}):
        assert _margin_problems(broken), (
            "摘掉一块之后检查函数仍然报空 ⇒ 它没在量这一格", sorted(broken))


def test_b2_unlimited_wall_and_unset_budget_are_null_not_zero(tmp_path) -> None:
    """b2：墙钟不限 / 预算未设 ⇒ `null`；墙钟到点 ⇒ `deadline_hit=true` 且余量 0.0。"""
    free = _state(tmp_path / "free", wall_clock_sec=None, usd_budget=None)
    wall = dict(free["wall_clock"])
    assert wall["limited"] is False and wall["wall_clock_sec"] is None, wall
    assert wall["remaining_sec"] is None, ("「不限」被折成 0 或已用完", wall)
    budget = dict(free["budget"])
    assert budget["usd_budget"] is None and budget["remaining_usd"] is None, budget

    hit = _state(tmp_path / "hit", wall_clock_sec=60.0, usd_budget=5.0,
                 spent_usd=5.5, elapsed_sec=90.0)
    wall = dict(hit["wall_clock"])
    assert wall["deadline_hit"] is True, wall
    assert float(wall["remaining_sec"]) == 0.0, wall
    budget = dict(hit["budget"])
    assert budget["over_budget"] is True and float(budget["remaining_usd"]) == 0.0, budget


def test_the_state_is_still_one_read_only_call(tmp_path) -> None:
    """只读：读一次 `conductor.state` 不许写台账（读数不是动作）。"""
    ws = tmp_path / "ws"
    st = Store(ws)
    st.init()
    cond = Conductor(st, policy=Policy(wall_clock_sec=60.0, usd_budget=1.0),
                     backend=LocalBackend({}))
    reg = build_registry(store=st, conductor=cond, workspace_root=ws).registry
    before = len(st.rows("tasks"))
    res = reg.call("conductor.state", {}, role="M")
    assert res.ok, res
    assert len(st.rows("tasks")) == before, "只读视图写了台账"
    assert CT.conductor_state.__tool_spec__.returns, "returns= 声明被摘空了"
