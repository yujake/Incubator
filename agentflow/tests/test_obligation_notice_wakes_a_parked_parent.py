# -*- coding: utf-8 -*-
"""必须递交的义务通知（notice + expects=work）也是来信 —— 它要打掉兜底表。

## 现场（`temp/standby-unread/REPORT.md`，R1 只读取证）

真机 `projects/my-research-3` 的 D2（`t-000003`）12:00 那一屏：待机、未读 1。
那封未读是 E 的 `d-handoff@000012`（`t-000108`，`kind="notice"`、`expects="work"`、
`item_state="queued"`，11:55:55 落盘）：它是一份必须递交的义务，不是通报。
而"来信"判据 `conductor._is_incoming_board_item` 当时只认 `kind="message"`
与 `input_key` 以 `relay@` 开头的 notice ⇒ `unread_incoming_of("t-000003")` 空
⇒ `_sweep_lifelines` 不敲 `tm-000052` ⇒ 唤醒标记不落 ⇒ `_wait_for_children`
的 `_wake_pending()` 一直假 ⇒ 300 s 的等子片跑满，12:00:55 下一步才读到。

同族的另外两条（`b-register@` / `v-resubmit@`）走同一个判据、同一个后果。

## 判据（a / b / c）

| # | 判据 |
|---|---|
| a | `notice` + `expects="work"`（d-handoff@ / b-register@ / v-resubmit@ 各一条，参数化）落盘 ⇒ 一次 `_sweep_lifelines` 之后该号被敲（`triggered_by="inbox"`）、`wake.json` 有它的待消费标记、等子那一格在一片内以 `reason="wake"` 返回 |
| b | `notice` + `expects="ack"` 的通报（`notice@…` / `clock:…`，不是 relay@ 那一路）仍不算来信：不敲、不落唤醒标记 |
| c | 反真空：把 `expects=="work"` 那一支摘回改前的形状（只认 message 与 relay@）⇒ a 的三格读数同时红；装回去 ⇒ 同一个夹具立刻绿 |

## 边界

- 认的是 schema 的受控字段 `expects`（`ITEM_EXPECTS = ("ack", "work")`），不是
  "再加一串前缀"，也不是自由文本：`expects="please"` 这类取值不算来信。
- 本文件只钉"敲铃 / 唤醒标记 / 等子片退出"这三格；收件人下一步读到正文那一段
  由 `tests/test_lifeline_inbox_is_by_instance.py` 的 a1a / a2 守着。
- "在一片内退出"量的是等子那一格自己的 `waited_sec`：夹具的搭建耗时（注册表装配、
  推时钟那一路的构造）必须落在被量的窗口之外（`_pumper` 因此先建好再让父停住）。
  2026-12-12 全量里那一条红（`waited_sec=5.312`、`reason` 仍是 `wake`）就是搭建耗时
  挤进窗口：空载 0.5 s、8 路并行 4.8 s，产品侧检出延迟始终是一个轮询粒度（0.5 s）。
"""
from __future__ import annotations

import json
import pathlib
import threading
from typing import Any, Mapping, Sequence

import pytest

from agentflow import clock as CLK
from agentflow import clockwakes as CLKW
from agentflow import conductor as C
from agentflow.agent_loop import AgentLoop, LoopRun
from agentflow.conductor import Conductor, LocalBackend
from agentflow.llmseam import LlmSeam
from agentflow.store import Store
from agentflow.tools import build_registry
#: 子句柄替身（`SummonHandle` 的形状）：理由写在那个模块的 docstring 里。
from _summon_handle_fixture import RunningChild  # noqa: E402

SID = "obligation-wake"
TASK = "夹具：义务通知要打掉兜底计时器"
#: 三个"必须递交的义务"前缀各一条（同一判据、同一个后果）。
WORK_FAMILIES = ("d-handoff@000012", "b-register@000004", "v-resubmit@000003")


# ------------------------------------------------------------------ 进 / 断 / 出（R9）


@pytest.fixture(autouse=True)
def _clean():
    """钉空进程状态 → 确认钉住了 → 退出还原。"""
    CLK.reset()
    CLK.reset_waits()
    CLK.reset_parked()
    CLK.reset_observed_events()
    CLK.set_lifeline_wake_handler(None)
    for tid in CLK.live_loops():
        CLK.loop_ended(tid)
    assert CLK.live_loops() == [], CLK.live_loops()
    assert CLK._LIFELINE_WAKE_HANDLER is None, "叫醒钩子没钉空"
    try:
        yield
    finally:
        for tid in CLK.live_loops():
            CLK.loop_ended(tid)
        CLK.set_lifeline_wake_handler(None)
        CLK.reset()
        CLK.reset_waits()
        CLK.reset_parked()
        CLK.reset_observed_events()


# ------------------------------------------------------------------ 替身与夹具


class _Gate:
    spec = type("Spec", (), {"model": "stub", "api_key": "x"})()

    def __init__(self, replies: Sequence[str]) -> None:
        self.replies = list(replies)
        self.prompts: list[str] = []

    def complete(self, prompt: str, *, scope: str = "", system: str | None = None,
                 **kw: Any) -> Any:
        index = len(self.prompts)
        self.prompts.append(prompt)
        text = self.replies[min(index, len(self.replies) - 1)]
        return type("Reply", (), {"ok": True, "text": text, "tokens_in": 10,
                                  "tokens_out": 10, "error_detail": "",
                                  "error_kind": ""})()


def _tool(name: str, **args: Any) -> str:
    return json.dumps({"tool": name, "args": args}, ensure_ascii=False)


def _ws(tmp_path: pathlib.Path, name: str) -> tuple[Store, Conductor, pathlib.Path]:
    ws = tmp_path / name
    st = Store(ws)
    st.init()
    cond = Conductor(st, policy=None, backend=LocalBackend({}))
    CLK.set_default_workspace(ws)
    build_registry(store=st, conductor=cond, workspace_root=ws)
    return st, cond, ws


def _registry(st: Store, cond: Conductor, ws: pathlib.Path) -> Any:
    return build_registry(store=st, conductor=cond, workspace_root=ws).registry


def _agent_row(cond: Conductor, parent: str, *, role: str = "D",
               key: str = "") -> str:
    """一个代理实例行（`kind` 空）；返回它的台账号。"""
    return str(cond._write_new_row({
        "task_id": "", "role": role, "action": "run_once", "called_by": "M",
        "parent_task_id": parent, "depth": 2, "input_key": key or f"fixture:{role}",
        "status": "running", "started_at": "2026-01-01T00:00:00+00:00",
        "detail": "夹具代理",
    }, note="fixture:obligation-wake"))


def _item(cond: Conductor, owner: str, *, kind: str, expects: str, key: str,
          detail: str, role: str = "D") -> str:
    item = cond.open_item(kind=kind, role=role, expects=expects, action=kind,
                          summary=detail[:120], called_by="E",
                          parent_task_id=owner, depth=3, input_key=key)
    cond.set_item_detail(item, detail)
    return item


def _obligation(cond: Conductor, owner: str, *, key: str) -> str:
    """必须递交的义务：notice + expects=work（d-handoff@ / b-register@ / v-resubmit@）。"""
    return _item(cond, owner, kind="notice", expects="work", key=key,
                 detail="这是一条必须递交的义务，不是通知")


def _loop(st: Store, cond: Conductor, ws: pathlib.Path, gate: _Gate, me: str, *,
          role: str = "D") -> AgentLoop:
    return AgentLoop(role=role, session_root=ws, registry=_registry(st, cond, ws),
                     conductor=cond,
                     seam=LlmSeam(role=role, session_root=ws, gateway=gate,
                                  price=(0.0, 0.0), sid=SID),
                     store=st, sid=SID, max_steps=2, workspace_root=str(ws),
                     auto_secretary=False)


def _pumper(st: Store, cond: Conductor, ws: pathlib.Path, me: str) -> AgentLoop:
    """只用来"替别人推一次时钟"的循环（生产里就是另一个角色的步进点）。"""
    loop = _loop(st, cond, ws, _Gate([_tool("clock.now")]), me, role="M")
    loop.my_task_id = str(me)
    assert loop._wire_lifeline_wake_handler().get("wired") is True, loop.lifeline_wake_reading
    return loop


def _pump(loop: AgentLoop, *, step: int = 0) -> dict[str, Any]:
    report = loop._pump_clock(step=int(step), when="fixture",
                              run=LoopRun(role=str(loop.role), task="pump"))
    return dict(report.get("lifeline_sweep") or {})


def _knocked(sweep: Mapping[str, Any]) -> list[str]:
    return [str(k.get("task_id") or "") for k in sweep.get("knocked") or ()]


def _wakes_of(ws: pathlib.Path, task_id: str) -> list[dict[str, Any]]:
    return [dict(e) for e in CLK.read_wakes(ws).get("events") or ()
            if str(e.get("task_id") or "") == str(task_id)]


def _parked_with_child(loop: AgentLoop, child_id: str,
                       timeout: float) -> tuple[threading.Event, dict[str, Any],
                                               threading.Thread]:
    """让 loop 进到等子那一格（`_wait_for_children`），返回 (进入信号, 读数, 线程)。"""
    entered = threading.Event()
    child = RunningChild(child_id, entered)
    loop._child_handles = [{"kind": "summon", "handle": child, "calls": [],
                            "step": -1, "wait": child.wait, "taken": False}]
    got: dict[str, Any] = {}
    thread = threading.Thread(
        target=lambda: got.update(loop._wait_for_children(timeout=timeout)),
        daemon=True)
    thread.start()
    assert entered.wait(5), "父没进到等子那一格（夹具没造出现场）"
    return entered, got, thread


# ================================================================== 判据 c 的纯函数面


def test_criterion_truth_table_work_is_incoming_and_ack_is_not() -> None:
    """判据本体：work 那一档认作来信；ack 档的通报仍不认；不认自由文本。"""
    def row(**kw: Any) -> dict[str, Any]:
        base = {"kind": "notice", "input_key": "notice@E:t-000087", "expects": "ack"}
        base.update(kw)
        return base

    # 来信：message / relay@ / 三族 notice+work
    assert C._is_incoming_board_item(row(kind="message", expects="ack")) is True
    assert C._is_incoming_board_item(row(input_key="relay@R-000007", expects="ack")) is True
    for key in WORK_FAMILIES:
        assert C._is_incoming_board_item(row(input_key=key, expects="work")) is True, key
    # 不是来信：ack 档的通报与到点通知
    for key in ("notice@B:t-000087", "clock:tm-000999", "progress@x"):
        assert C._is_incoming_board_item(row(input_key=key, expects="ack")) is False, key
    # 受控字段：自由文本不算那一档
    assert C._is_incoming_board_item(row(input_key="d-handoff@000012",
                                         expects="please")) is False
    # 非 notice / message 的 kind 一条都不认
    for kind in ("delegation", "report", ""):
        assert C._is_incoming_board_item(row(kind=kind, expects="work")) is False, kind


# ================================================================== a 正控（三族参数化）


@pytest.mark.parametrize("input_key", WORK_FAMILIES)
def test_a_an_obligation_notice_wakes_a_parked_parent(tmp_path,
                                                      input_key: str) -> None:
    """a：notice + expects=work 落盘 ⇒ 敲铃 + 唤醒标记 + 等子片一片内以 wake 退出。"""
    st, cond, ws = _ws(tmp_path, "a")
    me = str(cond.open_top_level_run("M", TASK))
    target = _agent_row(cond, me, key=f"a:{input_key}")
    assert CLK.arm_lifeline(ws, task_id=target, role="D").get("armed") is True
    CLK.loop_started(target)

    loop = _loop(st, cond, ws, _Gate([_tool("clock.now")]), target)
    loop.my_task_id = target
    # 推时钟的那一路先建好（2026-12-12）：`_pumper` 是夹具装置、不是被测对象，
    # 而它要装一整份注册表。建在"停好之后"就把这笔搭建耗时记进 `waited_sec` ——
    # 空载实测 0.48–0.56 s，全量 8 路并行时涨到 4.8 s 上下，于是"在一片内以 wake
    # 退出"这条读数被 5.0 的门限误判成"没在一片内"（实测 waited_sec=5.312、reason
    # 仍是 wake）。搭建与被量的窗口分开之后，同一台机器 48 个忙等进程压着跑，
    # `waited_sec` 仍读 0.50–0.53 s（检出延迟恒为一个轮询粒度）。
    pumper = _pumper(st, cond, ws, me)
    _entered, got, thread = _parked_with_child(loop, "t-999999", 20.0)

    item = _obligation(cond, target, key=input_key)
    assert cond.unread_incoming_of(target), (
        "义务通知没进 unread_incoming_of（来信判据没认它）", input_key)
    sweep = _pump(pumper)

    thread.join(timeout=10)
    assert not thread.is_alive(), got

    # ① 敲铃（改前这里是 []）
    assert sweep.get("checked") is True, sweep
    assert _knocked(sweep) == [target], sweep
    assert [k.get("task_id") for k in sweep.get("kept_wakes") or ()] == [target], sweep
    # ② 唤醒标记落盘，说的是"收件箱里有未读的来信"
    wakes = _wakes_of(ws, target)
    assert len(wakes) == 1, wakes
    wake = wakes[0]
    assert str(wake.get("wake_id") or "").startswith("wk-"), wake
    assert str(wake.get("triggered_by") or "") == "inbox", wake
    assert str(wake.get("reason") or "") == CLKW.INBOX_WAKE_REASON, wake
    assert str(wake.get("state") or "") == "pending", wake
    # ③ 等子那一格在一片内以 wake 退出（不是 300 s 的 slice）
    assert str(got.get("reason") or "") == "wake", got
    assert float(got.get("waited_sec") or 0.0) < 5.0, got
    # 打掉一条、续一条：同一号仍恰好一条 pending 的兜底表
    pending = CLK.lifeline_of(ws, target)
    assert len(pending) == 1 and str(pending[0]["timer_id"]) != \
        str((sweep.get("knocked") or [{}])[0].get("timer_id") or ""), pending
    assert item, "那封义务通知还在收件箱里（下一步由它自己读）"


# ================================================================== b 负控（ack 通报）


@pytest.mark.parametrize("input_key", ("notice@E:t-000087", "clock:tm-000999"))
def test_b_an_ack_notice_still_does_not_knock(tmp_path, input_key: str) -> None:
    """b：expects=ack 的通报（不是 relay@ 那一路）仍不算来信：不敲、不落标记。"""
    st, cond, ws = _ws(tmp_path, "b")
    me = str(cond.open_top_level_run("M", TASK))
    target = _agent_row(cond, me, key=f"b:{input_key}")
    assert CLK.arm_lifeline(ws, task_id=target, role="D").get("armed") is True
    CLK.loop_started(target)

    _item(cond, target, kind="notice", expects="ack", key=input_key,
          detail="收工汇报 / 到点通知：这不是来信")
    assert cond.unread_incoming_of(target) == [], cond.unread_incoming_of(target)
    sweep = _pump(_pumper(st, cond, ws, me))

    assert sweep.get("checked") is True, sweep
    assert _knocked(sweep) == [], sweep
    assert _wakes_of(ws, target) == [], _wakes_of(ws, target)
    assert CLK.read_wakes(ws).get("count") == 0, CLK.read_wakes(ws)
    assert CLK.lifeline_of(ws, target), "兜底表不该被这条通报打掉"


# ================================================================== c 反真空


def _pre_fix_is_incoming(row: Mapping[str, Any]) -> bool:
    """改前的形状：只认 message 与 relay@ 的 notice（d-handoff@ 这类被判成"不是来信"）。"""
    kind = str(row.get("kind") or "")
    if kind == "message":
        return True
    if kind == "notice":
        return str(row.get("input_key") or "").startswith("relay@")
    return False


def test_c_dropping_the_work_branch_turns_the_criterion_red(
        tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """c：摘掉 expects=="work" 那一支 ⇒ a 的三格读数同时红；装回去 ⇒ 同夹具立刻绿。"""
    st, cond, ws = _ws(tmp_path, "c")
    me = str(cond.open_top_level_run("M", TASK))
    target = _agent_row(cond, me, key="c:target")
    assert CLK.arm_lifeline(ws, task_id=target, role="D").get("armed") is True
    CLK.loop_started(target)

    loop = _loop(st, cond, ws, _Gate([_tool("clock.now")]), target)
    loop.my_task_id = target
    _entered, got, thread = _parked_with_child(loop, "t-999999", 1.0)

    _obligation(cond, target, key="d-handoff@000012")
    monkeypatch.setattr(C, "_is_incoming_board_item", _pre_fix_is_incoming)
    assert cond.unread_incoming_of(target) == [], "反真空没摘掉那一支（判据还在认它）"
    red = _pump(_pumper(st, cond, ws, me))

    thread.join(timeout=10)
    assert not thread.is_alive(), got
    # ① 的三格同时红：不敲、没有唤醒标记、等子片跑满（slice）
    assert _knocked(red) == [], red
    assert _wakes_of(ws, target) == [], _wakes_of(ws, target)
    assert str(got.get("reason") or "") == "slice", got

    # 正控：把那一支装回去 ⇒ 同一个夹具（同一号、同一封信）立刻绿
    monkeypatch.undo()
    ok = _pump(_pumper(st, cond, ws, me), step=1)
    assert _knocked(ok) == [target], ok
    assert len(_wakes_of(ws, target)) == 1, _wakes_of(ws, target)
