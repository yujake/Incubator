# -*- coding: utf-8 -*-
"""取消信号的作用面与终点（2026-11-28，ode-cdc 14:21:23–14:36 现场）。

## 现场（可复算）

`conductor.stop(root_task_id=t-000002, drain_sec=20)` 在盘上写的是 subtree
开关（`stopctl.stop_scope`），而工具体内无条件 `c.cancel(...)` 置的是全局
token（`conductor.py` 的共享 signal），并且 `dispose()` 把 M 自己的行
`t-000001` 也收成 cancelled。后果（`temp/fwin/REPORT.md` §1 / `temp/fmc/REPORT.md` R1）：

- 14:24:01 停机开关已被消费撤走（`runs/stop-history.jsonl` `removed=true`），
  而 token 永不失效 ⇒ 14:24:40 / 14:26:09 / 14:34:53 三次派活全被
  「取消信号已置位」拒（`summoned=[]`，handoff 000053–57 落盘、活没派出去）；
- 置位后 M 的循环又跑了 73 步（含 12 retire / 10 void / 14 timer_cancel），
  因为守卫只挡 summon、不挡主循环。

## 这一组判据（正控 / 负控 / 反真空）

| # | 判据 |
|---|---|
| a | 子树停 ⇒ 那一支里的派活被拒、别的支照常（真跑派活路径） |
| b | 窗口到点（或开关被撤走）⇒ 同一支再派活能成功，读数写"已到点失效" |
| c | 反真空：摘掉到期逻辑 ⇒ b 红（回到"永久拒绝"） |
| d | 取消置位 ⇒ 主循环在当前步结束时收工（真跑一次，计步数） |
| e | 置位后不再产生新的 void / retire（真跑，板项状态不变） |
| f | 反真空：摘掉"停机后收工" ⇒ d/e 红（循环照跑） |
| g | 读数：取消状态（置位时刻 / 到期时刻 / 是否已失效）+ 三格现场读数在工具返回里 |
| + | 子树停不 dispose 调用者自己（M 的行不许被收掉）、开关撤走时 token 一起释放 |
"""
from __future__ import annotations

import json
import pathlib
import time
from typing import Any

import pytest

from agentflow import stopctl
from agentflow.agent_loop import AgentLoop, LoopRun, run_role
from agentflow.cancellation import CancelToken
from agentflow.conductor import Conductor
from agentflow.store import Store
from agentflow.tools import build_registry
from agentflow.tools.base import ToolRegistry, ToolSpec
from rehearsal_contract import scripted_seam

SID = "fixcancel"
#: R5：判"过了多久"不许拿裸 sleep 当准时 —— 忙等到真的过线。
def _wait_past(monotonic_deadline: float) -> None:
    while time.monotonic() < monotonic_deadline:
        pass


class _ProbeBackend:
    """真派活路径的替身后端：记下每一次调用，返回 ok（不伪造"没派出去"）。"""

    name = "probe"

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def call(self, role: str, action: str, params: Any, *, token: Any,
             instance: str = "", task_id: str = "") -> Any:
        self.calls.append({"role": role, "task_id": str(task_id)})
        return {"outcome": "ok", "detail": "probe 跑完了", "payload": {"ok": True}}


def _env(tmp_path: pathlib.Path) -> dict[str, Any]:
    ws = tmp_path / "ws"
    ws.mkdir(parents=True)
    st = Store(ws)
    st.init()
    backend = _ProbeBackend()
    cond = Conductor(st, policy=None, backend=backend)
    top = cond.open_top_level_run("M", "顶趟")
    d = _child(cond, top, role="D", key="fc@d")
    e = _child(cond, top, role="E", key="fc@e")
    g = _child(cond, d, role="G", key="fc@g")
    return {"ws": ws, "st": st, "cond": cond, "backend": backend,
            "top": top, "d": d, "e": e, "g": g}


def _child(cond: Conductor, parent: str, *, role: str, key: str) -> str:
    return cond._write_new_row({
        "task_id": "", "role": role, "action": "run_once", "called_by": "M",
        "parent_task_id": parent, "depth": 2, "input_key": key, "status": "running",
        "outcome": None, "refusal_reason": None, "instance": "", "detail": "一个子代理",
        "error": None, "started_at": "2026-11-28T00:00:00+08:00", "ended_at": None,
        "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
    }, note="start:%s.run_once" % role)


def _stop_tool(cond: Conductor, **args: Any) -> Any:
    reg = build_registry(store=cond.store, conductor=cond).registry
    return reg.call("conductor.stop", role="M", **args)


def _dispatch(env: dict[str, Any], role: str, parent: str, task: str = "一件活",
              *, by: str = "M") -> Any:
    return env["cond"].summon(role, "", {"task": task}, by=by, parent_task_id=parent)


# ============================================================ a 作用面
def test_a_subtree_stop_only_blocks_that_branch(tmp_path: pathlib.Path) -> None:
    """正控 a（业主 2026-11-28 的硬要求）：停 X 之后，X 子树外派活必须成功。"""
    env = _env(tmp_path)
    cond, top, d, e = env["cond"], env["top"], env["d"], env["e"]
    cond.cancel_subtree(d, "user", detail="只停 D1 那一支", by="M", ttl_sec=60.0)

    inside = _dispatch(env, "F", d, "D 支里的活", by="D")
    assert inside.status == "cancelled" and inside.task_id is None, inside
    assert "未启动" in inside.detail and "取消[user]" in inside.detail, inside.detail

    # 别的支（E 名下）照常；M 自己派新 D 也照常 —— 这正是真机被挡掉的三次
    outside = _dispatch(env, "B", e, "E 支里的活", by="E")
    assert outside.status == "done" and outside.outcome == "ok", outside
    new_d = _dispatch(env, "D", top, "重开一个 D", by="M")
    assert new_d.status == "done" and new_d.task_id, new_d
    assert cond.token.cancelled is False, "子树停不许置全局取消（那是真机 14:21:23 的根因）"


# ============================================================ b 到点失效
def test_b_after_the_window_the_branch_dispatches_again(tmp_path: pathlib.Path) -> None:
    """判据 b：窗口到点 ⇒ 同一支再派活能成功，且读数写"已到点失效"（真跑派活路径）。"""
    env = _env(tmp_path)
    cond, d = env["cond"], env["d"]
    out = _stop_tool(cond, reason="user", drain_sec=1.0, root_task_id=d, notify=False)
    assert out.ok is True, out
    # 把开关按"那一支的根消费掉"撤走（真机上 14:24:01 就是这样：removed=true）。
    stopctl.consume_stop(env["ws"], sid=None, level="user", remove=True)

    during = _dispatch(env, "F", d, "窗口内", by="D")
    assert during.status == "cancelled" and during.task_id is None, during
    assert "取消[user]" in during.detail, during.detail

    _wait_past(time.monotonic() + 1.1)
    after = _dispatch(env, "F", d, "窗口后", by="D")
    assert after.status == "done" and after.task_id, (
        "窗口到点后仍然被拒 ⇒ 取消信号还是单向闩", after)
    state = cond.token.cancel_state(d)
    slot = state.get("for_scope") or {}
    assert slot.get("expired") is True, state
    assert "drain 窗口到期" in str(slot.get("expire_why") or ""), slot
    assert slot.get("expires_at"), "读数里必须有到期时刻（判据 g）"


# ============================================================ c 反真空
def test_c_anti_vacuum_without_expiry_the_branch_stays_blocked(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空 c：把"到点失效"摘掉（ttl 不落）⇒ b 必须红（回到永久拒绝）。"""
    orig = CancelToken.cancel_scope

    def _no_ttl(self: CancelToken, scope_task_id: str, reason: str = "user", **kw: Any):
        kw.pop("ttl_sec", None)
        return orig(self, scope_task_id, reason, ttl_sec=None, **kw)

    monkeypatch.setattr(CancelToken, "cancel_scope", _no_ttl)
    env = _env(tmp_path)
    cond, d = env["cond"], env["d"]
    out = _stop_tool(cond, reason="user", drain_sec=0.05, root_task_id=d, notify=False)
    assert out.ok is True, out
    stopctl.consume_stop(env["ws"], sid=None, level="user", remove=True)
    _wait_past(time.monotonic() + 0.12)
    after = _dispatch(env, "F", d, "窗口后（反真空）", by="D")
    assert after.status == "cancelled" and after.task_id is None, (
        "摘掉到期逻辑之后仍然能派活 —— 反真空不成立", after)
    assert (cond.token.cancel_state(d).get("for_scope") or {}).get("expired") is False


# ============================================================ d/e 主循环收工
def _loop_registry(cond: Conductor, *, marker: pathlib.Path) -> ToolRegistry:
    reg = build_registry(store=cond.store, conductor=cond).registry
    if reg.bound_role is None:
        reg.bound_role = "M"
    reg.register(ToolSpec(
        name="probe.after_stop",
        summary="要是循环在取消之后还跑，它就会写下这个标记（判据 d/e 的观测点）",
        params={"type": "object", "properties": {}, "additionalProperties": False},
        handler=lambda **kw: {"ok": True, "wrote": bool(
            (marker.write_text("after stop", encoding="utf-8") or True))},
        side_effect="write_local", roles=("M",),
        returns="{'ok','wrote'}",
    ))
    return reg


def _run_scripted_stop(tmp_path: pathlib.Path, script: list[dict[str, Any]]):
    env = _env(tmp_path)
    cond = env["cond"]
    marker = tmp_path / "after-stop.txt"
    reg = _loop_registry(cond, marker=marker)
    seam = scripted_seam("M", [json.dumps(s, ensure_ascii=False) for s in script],
                         env["st"], root=env["ws"], sid=SID)
    run = run_role("M", "跑一趟，中途取消", store=env["st"], registry=reg,
                   conductor=cond, seam=seam, workspace_root=str(env["ws"]),
                   sid=SID, max_steps=6, token=cond.token, from_env=False)
    return env, run, seam, marker


def test_d_a_cancelled_loop_stops_at_the_end_of_its_current_step(
        tmp_path: pathlib.Path) -> None:
    """判据 d（真跑）：第 0 步取消 ⇒ 后续步骤数 ≤ 0，第 1 步的标记不许出现。"""
    env, run, seam, marker = _run_scripted_stop(tmp_path, [
        {"tool": "conductor.cancel", "args": {"reason": "user", "detail": "probe 取消"}},
        {"tool": "probe.after_stop", "args": {}},
        {"final": "收工"},
    ])
    assert len(run.steps) == 1, [s.shape for s in run.steps]
    assert len(seam.gateway.prompts) == 1, "取消之后模型又被问了（循环没停）"
    assert marker.exists() is False, "取消之后第 1 步仍执行了"
    assert run.stop_reason == "stop_file", run.stop_reason
    assert env["cond"].token.cancelled is True


def test_e_no_new_void_or_retire_after_the_stop(tmp_path: pathlib.Path) -> None:
    """判据 e（真跑）：置位后不再产生新的 void / retire（板项状态一个字都不动）。"""
    env = _env(tmp_path)
    cond, top = env["cond"], env["top"]
    item = cond._write_new_row({
        "task_id": "", "role": "D", "action": "", "called_by": "M",
        "parent_task_id": top, "depth": 2, "input_key": "fc@item", "status": "pending",
        "outcome": None, "refusal_reason": None, "instance": "",
        "detail": "一条还没消的板项", "error": None,
        "started_at": "2026-11-28T00:00:00+08:00", "ended_at": None,
        "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
        "kind": "notice", "item_state": "queued", "expects": "ack",
    }, note="item")
    marker = tmp_path / "after-stop.txt"
    reg = _loop_registry(cond, marker=marker)
    seam = scripted_seam("M", [json.dumps(x, ensure_ascii=False) for x in [
        {"tool": "conductor.cancel", "args": {"reason": "user", "detail": "probe 取消"}},
        {"tool": "conductor.void_items", "args": {"item_ids": [item], "why": "停机后不该执行"}},
        {"tool": "conductor.retire_child", "args": {"child_name": "D1", "why": "停机后不该执行"}},
        {"final": "收工"},
    ]], env["st"], root=env["ws"], sid=SID)
    run = run_role("M", "跑一趟，中途取消", store=env["st"], registry=reg,
                   conductor=cond, seam=seam, workspace_root=str(env["ws"]),
                   sid=SID, max_steps=6, token=cond.token, from_env=False)
    assert len(run.steps) == 1, [s.shape for s in run.steps]
    row = [r for r in env["st"].rows("tasks") if r["task_id"] == item][0]
    assert row["item_state"] == "queued", row
    assert row["item_close"] in ("", None), row
    assert row["status"] == "pending", row


# ============================================================ f 反真空
def test_f_anti_vacuum_without_the_loop_stop_it_keeps_running(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空 f：把"停机后收工"摘掉 ⇒ d/e 必须红（循环照跑、标记出现）。"""
    monkeypatch.setattr(AgentLoop, "_cancel_stop_reason", lambda self: "")
    env, run, seam, marker = _run_scripted_stop(tmp_path, [
        {"tool": "conductor.cancel", "args": {"reason": "user", "detail": "probe 取消"}},
        {"tool": "probe.after_stop", "args": {}},
        {"final": "收工"},
    ])
    assert len(run.steps) >= 2, "摘掉收工之后循环还停了 —— 反真空不成立"
    assert len(seam.gateway.prompts) >= 2, seam.gateway.prompts
    assert marker.exists() is True, "摘掉收工之后第 1 步也没执行"


# ============================================================ g 读数
def test_g_the_stop_receipt_carries_the_cancel_state_and_three_readings(
        tmp_path: pathlib.Path) -> None:
    """判据 g：工具返回里读得到取消状态三格 + 停时的三格现场读数。"""
    env = _env(tmp_path)
    cond, d = env["cond"], env["d"]
    out = _stop_tool(cond, reason="user", drain_sec=1.0, root_task_id=d, notify=False)
    assert out.ok is True, out
    switch = out.data["stop_switch"]
    sig = switch["cancel_signal"]
    slot = sig.get("for_scope") or {}
    assert sig["cancelled"] is False, sig
    assert slot["scope"] == d and slot["cancelled"] is True, slot
    assert slot["set_at"], slot
    assert slot["expires_at"], slot
    assert slot["expired"] is False, slot
    readings = switch["readings"]
    assert set(readings) >= {"budget_remaining_usd", "inflight_count", "board_open_items"}, readings
    assert readings["board_checked"] is True
    assert isinstance(readings["board_open_items"], int)
    # 停之前先记一次，用来证明"只停一支"：M 行不许被 dispose
    assert d in (out.data["disposed"].get("closed") or [])
    assert env["top"] not in (out.data["disposed"].get("closed") or []), out.data["disposed"]


# ============================================================ 开关撤走 = token 一起失效
def test_the_switch_being_removed_releases_the_scope(tmp_path: pathlib.Path) -> None:
    """判据（fmc R1）：开关被那一支的根消费 `removed=true` ⇒ 作用域取消一起释放。

    真机 14:24:01 开关已撤，循环 B 却被告知"取消信号已置位" —— "开关没了、闩还在"。
    """
    env = _env(tmp_path)
    cond, d, top = env["cond"], env["d"], env["top"]
    cond.cancel_subtree(d, "user", detail="只停那一支", by="M", ttl_sec=60.0)
    stopctl.request_stop(env["ws"], reason="user", by="M", root_task_id=d)
    loop = AgentLoop(role="D", session_root=env["ws"], registry=None, seam=None,
                     conductor=cond, sid=SID, store=None, max_steps=1)
    loop.my_task_id = d
    loop.parent_task_id = top
    run = LoopRun(role="D", task="t")
    assert loop._user_stop_reason(run) == "stop_file", run
    assert stopctl.read_stop(env["ws"]) is None, "开关应被那一支的根撤走"
    slot = cond.token.cancel_state(d).get("for_scope") or {}
    assert slot.get("released_at"), slot
    assert slot.get("released_by") == "D", slot
    assert cond.token.cancelled_for(d) is False, slot
    # 另一支本来就不受影响
    assert cond.token.cancelled_for(env["e"]) is False
