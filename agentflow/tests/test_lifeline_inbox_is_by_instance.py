# -*- coding: utf-8 -*-
"""兜底表的 knock 源收成"按号查本实例收件箱"；来信只结束待机 / 唤醒，不中止当前步。

## 业主口径（2026-11-30 两次纠正，逐字）

1. 「收件人是"我"明确成收件箱有来信，不要抓公共数据，就看本实例相关」
2. 「被等的是"我"属于其它人的事，应当看不见也不必管」
3. 「你说的 "message 打断父"有歧义，应是打断父的待机，唤醒父。不是打断父手上在做的事。」

## 判据（a1 / a2 / b / c / d / e / g 在这里；f / h / i 见同任务的探针与 lint）

| # | 判据 |
|---|---|
| a1a | 收件人等子挂机（`_wait_for_children`）⇒ 来信到达 ⇒ 数秒内以 `wake` 退出，贴 `wk` 号与 reasons |
| a1b | 收件人等计时器挂机（`_park_sleep_once`）⇒ 来信到达 ⇒ 这一片以 `woke` 退出（不读收件箱，下一拍才读） |
| a2 | 收件人正在做一步（模型调用在飞）⇒ 来信到达 ⇒ 当前这一步不被中止：调用照常返回、工具照常执行、正文只在下一次提示词里出现 |
| a3 | 反真空：把"不抢占当前步"破坏掉（敲铃顺带另起一趟跑）⇒ a2 的检测器红 |
| b | 同一条来信投给别的实例 ⇒ 本实例 lifeline 不动（两个方向各量一次） |
| c | 收工汇报 `notice@…` / `clock:<timer>` / progress ⇒ 逐档都不敲 |
| d | `_sweep_lifelines` 走 `Conductor.unread_incoming_of(号)`，不再调 `_tasks()`（反真空：全表扫会被同一个探针拦下） |
| e | target/join 语义的事件不打断；把"被等的是我"塞回去 ⇒ 红 |
| g | 旧行 `to="ALL"` / `#public` 仍读得出（反真空：摘掉 `_legacy_all` ⇒ 红） |

## 边界

- 全部 tmp 工作区 + 替身模型缝；零真实模型调用。a1b 的"睡"用 `CLK.await_io` 的替身
  缝（R5：不拿裸 sleep 造先后）。
- 本文件不声称"纯挂机片 0.5 s 醒"：纯挂机片的上限仍是 `PARK_STOP_POLL_SEC`（5 s）
  一片，a1b 量的就是"这一片读到唤醒标记就退出"。
"""
from __future__ import annotations

import ast
import inspect
import json
import pathlib
import textwrap
import threading
import time
from typing import Any, Callable, Mapping, Sequence

import pytest

from agentflow import agent_loop as AL
from agentflow import clock as CLK
from agentflow import clockwakes as CLKW
from agentflow import sessions as SS
from agentflow.agent_loop import AgentLoop, LoopRun
from agentflow.conductor import Conductor, LocalBackend
from agentflow.llmseam import LlmSeam
from agentflow.store import Store
from agentflow.tools import build_registry
#: 子句柄替身（`SummonHandle` 的形状）：与 `tests/_d68_board_fixture.py` 同一种放法 ——
#: `task_id` 那一格是产品的 `getattr` 契约，而本文件聊的是 lifeline；替身自己与秘书
#: 无关，理由写在那个模块的 docstring 里（2026-12-01）。
from _summon_handle_fixture import RunningChild  # noqa: E402

SID = "lifeline-inbox"
TASK = "夹具：兜底表按号查本实例收件箱"
BODY = "MIDSTEP-来信正文：只该在下一个步边界读到"


# ------------------------------------------------------------------ 进 / 断 / 出（R9）


@pytest.fixture(autouse=True)
def _clean():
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

    def __init__(self, replies: Sequence[str],
                 on_call: Callable[[int, str], None] | None = None) -> None:
        self.replies = list(replies)
        self.on_call = on_call
        self.prompts: list[str] = []

    def complete(self, prompt: str, *, scope: str = "", system: str | None = None,
                 **kw: Any) -> Any:
        index = len(self.prompts)
        self.prompts.append(prompt)
        if self.on_call is not None:
            self.on_call(index, prompt)
        text = self.replies[min(index, len(self.replies) - 1)]
        return type("Reply", (), {"ok": True, "text": text, "tokens_in": 10,
                                  "tokens_out": 10, "error_detail": "",
                                  "error_kind": ""})()


def _tool(name: str, **args: Any) -> str:
    return json.dumps({"tool": name, "args": args}, ensure_ascii=False)


def _final(text: str = "收工") -> str:
    return json.dumps({"final": text, "evidence": []}, ensure_ascii=False)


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


def _agent_row(cond: Conductor, parent: str, *, role: str = "B", status: str = "running",
               key: str = "", instance: str = "") -> str:
    return str(cond._write_new_row({
        "task_id": "", "role": role, "action": "run_once", "called_by": "M",
        "parent_task_id": parent, "depth": 2, "input_key": key or f"fixture:{role}",
        "status": status, "outcome": ("ok" if status == "done" else None),
        "ended_at": ("2026-01-01T00:01:00+00:00" if status == "done" else None),
        "started_at": "2026-01-01T00:00:00+00:00", "detail": "夹具代理",
        "instance": str(instance or ""),
    }, note="fixture:lifeline-inbox"))


def _message(cond: Conductor, owner: str, *, key: str, detail: str = BODY,
             role: str = "B", instance: str = "") -> str:
    item = cond.open_item(kind="message", role=role, expects="ack", action="message",
                          summary=detail[:120], called_by="M",
                          parent_task_id=owner or None, depth=3, input_key=key,
                          recipient_instance=instance)
    cond.set_item_detail(item, detail)
    return item


def _notice(cond: Conductor, owner: str, *, key: str, detail: str,
            role: str = "B") -> str:
    item = cond.open_item(kind="notice", role=role, expects="ack", action="notice",
                          summary=detail[:120], called_by="M",
                          parent_task_id=owner, depth=3, input_key=key)
    cond.set_item_detail(item, detail)
    return item


def _loop(st: Store, cond: Conductor, ws: pathlib.Path, gate: _Gate, me: str, *,
          role: str = "M", max_steps: int = 6) -> AgentLoop:
    return AgentLoop(role=role, session_root=ws, registry=_registry(st, cond, ws),
                     conductor=cond,
                     seam=LlmSeam(role=role, session_root=ws, gateway=gate,
                                  price=(0.0, 0.0), sid=SID),
                     store=st, sid=SID, max_steps=max_steps, workspace_root=str(ws),
                     auto_secretary=False)


def _pumper(st: Store, cond: Conductor, ws: pathlib.Path, me: str) -> AgentLoop:
    loop = _loop(st, cond, ws, _Gate([_tool("clock.now")]), me)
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


def _wait_until(pred: Callable[[], bool], *, timeout: float = 10.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if pred():
            return True
        time.sleep(0.02)
    return bool(pred())


def _events(ws: pathlib.Path, kind: str) -> list[dict[str, Any]]:
    rows, problems = SS.read_session(ws, sid=SID)
    assert not problems, problems
    return [e for e in rows if e.get("kind") == kind]


# ================================================================== a1a 等子挂机


def test_a1a_a_message_ends_a_wait_for_children_park(tmp_path) -> None:
    """收件人卡在 `_wait_for_children` ⇒ 来信 ⇒ 数秒内以 `wake` 退出，`wk` 与 reasons 落盘。"""
    st, cond, ws = _ws(tmp_path, "a1a")
    me = str(cond.open_top_level_run("M", TASK))
    target = _agent_row(cond, me, role="B", key="a1a:target")
    assert CLK.arm_lifeline(ws, task_id=target, role="B").get("armed") is True
    CLK.loop_started(target)

    loop = _loop(st, cond, ws, _Gate([_tool("clock.now")]), target, role="B")
    loop.my_task_id = target
    entered = threading.Event()
    child = RunningChild("t-999999", entered)
    loop._child_handles = [{"kind": "summon", "handle": child, "calls": [],
                            "step": -1, "wait": child.wait, "taken": False}]
    got: dict[str, Any] = {}
    t = threading.Thread(target=lambda: got.update(loop._wait_for_children(timeout=20.0)),
                         daemon=True)
    t.start()
    assert entered.wait(5), "父没进到等子那一格（夹具没造出现场）"

    _message(cond, target, key="message@M:a1a")
    sweep = _pump(_pumper(st, cond, ws, me))

    t.join(timeout=10)
    assert not t.is_alive(), got
    assert str(got.get("reason") or "") == "wake", got
    assert float(got.get("waited_sec") or 0.0) < 5.0, got
    # 打掉 + 续 + 唤醒标记（贴 wk 号与 reasons）
    assert _knocked(sweep) == [target], sweep
    assert [k.get("task_id") for k in sweep.get("kept_wakes") or ()] == [target], sweep
    wakes = _wakes_of(ws, target)
    assert len(wakes) == 1, wakes
    wake = wakes[0]
    assert str(wake.get("wake_id") or "").startswith("wk-"), wake
    assert str(wake.get("triggered_by") or "") == "inbox", wake
    assert CLKW.INBOX_WAKE_REASON in str(wake.get("reason") or ""), wake
    assert CLK.read_wakes(ws).get("count") == 1, CLK.read_wakes(ws)


# ================================================================== a1b 等计时器挂机


def test_a1b_a_message_ends_a_timer_park_piece(tmp_path,
                                               monkeypatch: pytest.MonkeyPatch) -> None:
    """纯挂机（等计时器）⇒ 来信 ⇒ 这一片读到唤醒标记就退出（`woke=True`，不读收件箱）。"""
    st, cond, ws = _ws(tmp_path, "a1b")
    me = str(cond.open_top_level_run("M", TASK))
    target = _agent_row(cond, me, role="B", key="a1b:target")
    assert CLK.arm_lifeline(ws, task_id=target, role="B").get("armed") is True
    CLK.loop_started(target)

    loop = _loop(st, cond, ws, _Gate([_tool("clock.now")]), target, role="B")
    loop.my_task_id = target
    run = LoopRun(role="B", task="park")
    run.park["slice_sec"] = 1.0
    entered = threading.Event()
    release = threading.Event()

    def fake_await(seconds: float, purpose: str, **kw: Any) -> dict[str, Any]:
        # R5：不拿裸 sleep 造先后 —— 这一片由夹具放行，放行前先投信。
        entered.set()
        assert release.wait(5), "夹具没放行挂机片"
        return {"skipped": True, "asked_sec": seconds}

    monkeypatch.setattr(AL.CLK, "await_io", fake_await)
    got: dict[str, Any] = {}
    t = threading.Thread(target=lambda: got.update(
        loop._park_sleep_once(run=run, parked={"waiters": []})), daemon=True)
    t.start()
    assert entered.wait(5), "挂机片没进到 await_io"
    _message(cond, target, key="message@M:a1b")
    sweep = _pump(_pumper(st, cond, ws, me))
    release.set()
    t.join(timeout=10)

    assert not t.is_alive(), got
    assert got.get("woke") is True, got
    assert float(got.get("waited_sec") or 0.0) == pytest.approx(1.0), got
    assert int(run.park.get("woke_in_park") or 0) == 1, run.park
    assert _knocked(sweep) == [target], sweep
    # 退出的是待机，不是"在片里读了收件箱"：正文还没进过任何提示词（这一拍没有模型调用）。
    assert _wakes_of(ws, target), "唤醒标记没落盘"


def test_a1c_antivacuum_without_the_wake_check_the_park_does_not_end(
        tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空：把 `_wake_pending` 打桩成恒假（摘掉"结束待机"那一格）⇒ a1b 红。"""
    st, cond, ws = _ws(tmp_path, "a1c")
    me = str(cond.open_top_level_run("M", TASK))
    target = _agent_row(cond, me, role="B", key="a1c:target")
    assert CLK.arm_lifeline(ws, task_id=target, role="B").get("armed") is True
    CLK.loop_started(target)

    loop = _loop(st, cond, ws, _Gate([_tool("clock.now")]), target, role="B")
    loop.my_task_id = target
    run = LoopRun(role="B", task="park")
    run.park["slice_sec"] = 1.0
    entered = threading.Event()
    release = threading.Event()

    def fake_await(seconds: float, purpose: str, **kw: Any) -> dict[str, Any]:
        entered.set()
        assert release.wait(5), "夹具没放行挂机片"
        return {"skipped": True, "asked_sec": seconds}

    monkeypatch.setattr(AL.CLK, "await_io", fake_await)
    monkeypatch.setattr(AL.AgentLoop, "_wake_pending", lambda self: False)
    got: dict[str, Any] = {}
    t = threading.Thread(target=lambda: got.update(
        loop._park_sleep_once(run=run, parked={"waiters": []})), daemon=True)
    t.start()
    assert entered.wait(5)
    _message(cond, target, key="message@M:a1c")
    sweep = _pump(_pumper(st, cond, ws, me))
    release.set()
    t.join(timeout=10)

    # 铃照样敲了（说明不是"没来信"），但摘掉 wake 检查之后这一片没退出。
    assert _knocked(sweep) == [target], sweep
    assert got.get("woke") is False, got
    assert int(run.park.get("woke_in_park") or 0) == 0, run.park
    assert _wakes_of(ws, target), "唤醒标记本身仍落盘（红只落在'没有结束待机'这一格）"


# ================================================================== a2 不打断当前步


def _step_interrupted_problems(gate: _Gate, run: Any, calls: Sequence[str],
                               *, body: str = BODY) -> list[str]:
    """a2 的检查点：当前步照常做完；正文只在下一个步边界被读到；没有第二趟跑。"""
    problems: list[str] = []
    steps = list(getattr(run, "steps", ()) or ())
    if not steps or str(getattr(steps[0], "shape", "")) != "tool":
        problems.append(f"第 0 步没照常做成一个工具调用：{[s.shape for s in steps]}")
    if not gate.prompts:
        problems.append("模型一次都没被问过")
    else:
        if body in gate.prompts[0]:
            problems.append("来信正文出现在第 0 步的提示词里 ⇒ 当前步被插入了")
        if len(gate.prompts) < 2 or body not in gate.prompts[-1]:
            problems.append("来信正文没有在下一个步边界被读到")
    if list(calls):
        problems.append(f"敲铃顺带另起了一趟跑（当前步会被抢占）：{list(calls)}")
    return problems


def _run_midstep(monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path, *,
                 second_run: bool) -> dict[str, Any]:
    st, cond, ws = _ws(tmp_path, "midstep2" if second_run else "midstep")
    me = str(cond.open_top_level_run("M", TASK))
    target = _agent_row(cond, me, role="B", key="a2:target")
    assert CLK.arm_lifeline(ws, task_id=target, role="B").get("armed") is True
    calls: list[str] = []
    cond.resume_runner = lambda task_id, **kw: (calls.append(str(task_id)),
                                                {"started": True})[1]
    pumper = _pumper(st, cond, ws, me)

    delivered: dict[str, Any] = {}

    def deliver(index: int, _prompt: str) -> None:
        if index != 0:
            return
        _message(cond, target, key="message@M:a2")
        delivered["sweep"] = _pump(pumper)
        delivered["wakes"] = CLK.read_wakes(ws)

    gate = _Gate([_tool("clock.now"), _final("收工")], on_call=deliver)
    loop = _loop(st, cond, ws, gate, target, role="B")
    if second_run:
        # 反真空：让敲铃顺带另起一趟跑（这正是业主禁止的"抢占当前步"的形状）。
        monkeypatch.setattr(CLKW, "loop_is_live", lambda _tid: False)
        monkeypatch.setattr(CLK, "loop_is_live", lambda _tid: False)
    run = loop.run(TASK, summoned_by="M", my_task_id=target, parent_task_id=me, depth=2)
    return {"ws": ws, "target": target, "gate": gate, "run": run,
            "calls": calls, "delivered": delivered, "sweep": delivered.get("sweep") or {}}


def test_a2_a_message_arriving_mid_step_does_not_interrupt_the_current_call(
        tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """收件人正在做一步（模型调用在飞）⇒ 来信 ⇒ 当前步照常做完，正文只在下一次读到。"""
    env = _run_midstep(monkeypatch, tmp_path, second_run=False)
    gate, run, calls = env["gate"], env["run"], env["calls"]
    assert env["sweep"].get("checked") is True, env["sweep"]
    assert _knocked(env["sweep"]) == [env["target"]], env["sweep"]
    problems = _step_interrupted_problems(gate, run, calls)
    assert problems == [], (problems, run.to_dict())
    # 当前这一步的调用链没被中止：第 0 步的工具结果在盘上（tool 形状 + 无 problem）。
    assert str(run.steps[0].shape) == "tool", [s.shape for s in run.steps]
    assert not str(getattr(run.steps[0], "problem", "") or ""), run.steps[0].to_dict()
    # 正文只在下一个步边界被读到（第 0 步的提示词没有它，最后一次有）。
    assert BODY not in gate.prompts[0], gate.prompts[0][-500:]
    assert BODY in gate.prompts[-1], gate.prompts[-1][-1200:]
    # 唤醒是在下一个步边界消费的，不是第 0 步中途。
    wakes_ev = [e for e in SS.read_session(env["ws"], sid=SID)[0]
                if e.get("kind") == "agent_wake"]
    assert [int(e.get("step") or -1) for e in wakes_ev] == [1], wakes_ev
    assert list(calls) == [], calls
    starts = [e for e in SS.read_session(env["ws"], sid=SID)[0]
              if e.get("kind") == "agent_run_start"
              and str(e.get("task_id") or "") == env["target"]]
    assert len(starts) == 1, starts


def test_a3_antivacuum_a_second_run_makes_the_midstep_detector_red(
        tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空：敲铃顺带另起一趟跑（抢占当前步）⇒ a2 的检查器必须报红。"""
    env = _run_midstep(monkeypatch, tmp_path, second_run=True)
    calls = env["calls"]
    assert list(calls) == [env["target"]], ("打桩没让钩子跑起来 ⇒ 这条反真空没有对象", calls)
    problems = _step_interrupted_problems(env["gate"], env["run"], calls)
    assert problems, ("起了第二趟跑，a2 的检查器却报空 ⇒ 它没在量这一格", calls, env["sweep"])


# ================================================================== b 别的实例


def test_b_a_message_to_another_instance_leaves_this_one_untouched(tmp_path) -> None:
    """同一条来信投给别的实例 ⇒ 本实例 lifeline 不动；两个方向各量一次。"""
    st, cond, ws = _ws(tmp_path, "b")
    me = str(cond.open_top_level_run("M", TASK))
    b1 = _agent_row(cond, me, role="B", key="b:one", instance="B1")
    b2 = _agent_row(cond, me, role="B", key="b:two", instance="B2")
    for tid in (b1, b2):
        assert CLK.arm_lifeline(ws, task_id=tid, role="B").get("armed") is True
        CLK.loop_started(tid)
    pumper = _pumper(st, cond, ws, me)

    # ① 投给 B2 ⇒ B2 被打掉、B1 不动
    item2 = _message(cond, b2, key="message@M:b2")
    sweep = _pump(pumper)
    assert _knocked(sweep) == [b2], sweep
    assert len(_wakes_of(ws, b2)) == 1, _wakes_of(ws, b2)
    assert _wakes_of(ws, b1) == [], _wakes_of(ws, b1)
    # 收件人把信读掉（`seen` 不在 unread 那一档），再消费唤醒 —— 否则下一拍会为同一条再敲。
    cond.mark_item_seen(item2, by_task_id=b2, step=0)
    CLK.consume_wakes(ws, b2)

    # ② 反过来投给 B1 ⇒ B1 被打掉、B2 不动
    item1 = _message(cond, b1, key="message@M:b1")
    sweep2 = _pump(pumper, step=1)
    assert _knocked(sweep2) == [b1], sweep2
    assert len(_wakes_of(ws, b1)) == 1, _wakes_of(ws, b1)
    assert _wakes_of(ws, b2) == [], _wakes_of(ws, b2)

    # ③ K9 定向投递（父号为空、instance=B2）也只敲 B2
    cond.mark_item_seen(item1, by_task_id=b1, step=0)
    CLK.consume_wakes(ws, b1)
    _message(cond, "", key="message@M:b2-instance", instance="B2")
    assert [r["task_id"] for r in cond.unread_incoming_of(b2)], cond.unread_incoming_of(b2)
    assert cond.unread_incoming_of(b1) == [], cond.unread_incoming_of(b1)
    sweep3 = _pump(pumper, step=2)
    assert _knocked(sweep3) == [b2], sweep3
    assert _wakes_of(ws, b1) == [], _wakes_of(ws, b1)


# ================================================================== c 三档不算来信


def test_c_closure_notices_clock_notices_and_progress_never_knock(tmp_path) -> None:
    """收工汇报 `notice@…` / `clock:<timer>` / progress 逐档各一条 ⇒ 都不敲。"""
    st, cond, ws = _ws(tmp_path, "c")
    me = str(cond.open_top_level_run("M", TASK))
    t_notice = _agent_row(cond, me, role="B", key="c:notice")
    t_clock = _agent_row(cond, me, role="B", key="c:clock")
    t_prog = _agent_row(cond, me, role="B", key="c:progress")
    for tid in (t_notice, t_clock, t_prog):
        assert CLK.arm_lifeline(ws, task_id=tid, role="B").get("armed") is True
    before = len(cond._board_rows())

    _notice(cond, t_notice, key="notice@B:t-000010", detail="第 3 步收工：这一轮做完了")
    _notice(cond, t_clock, key="clock:tm-000999", detail="时间到：轮查")
    AL.send_message(ws, sender="B", to="M", subject="进度", body="还在跑",
                    sid=SID, extra={"progress": True})

    for tid in (t_notice, t_clock, t_prog):
        assert cond.unread_incoming_of(tid) == [], (tid, cond.unread_incoming_of(tid))
    sweep = _pump(_pumper(st, cond, ws, me))
    assert _knocked(sweep) == [], sweep
    assert CLK.read_wakes(ws).get("count") == 0, CLK.read_wakes(ws)
    # progress 不是板项（它走会话事件那一路）——板上只多了两条 notice。
    assert len(cond._board_rows()) == before + 2, len(cond._board_rows())


# ================================================================== d 扫描面


def test_d_the_sweep_asks_by_number_and_never_reads_the_whole_table(
        tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """`_sweep_lifelines` 走 `unread_incoming_of(号)`；`_tasks()` 全表读被探针拦下也照常工作。"""
    st, cond, ws = _ws(tmp_path, "d")
    me = str(cond.open_top_level_run("M", TASK))
    target = _agent_row(cond, me, role="B", key="d:target")
    assert CLK.arm_lifeline(ws, task_id=target, role="B").get("armed") is True
    _message(cond, target, key="message@M:d")

    asked: list[str] = []
    real = Conductor.unread_incoming_of

    def spy(self: Conductor, task_id: str) -> list[dict]:
        asked.append(str(task_id))
        return real(self, task_id)

    monkeypatch.setattr(Conductor, "unread_incoming_of", spy)
    monkeypatch.setattr(Conductor, "_tasks",
                        lambda self: (_ for _ in ()).throw(
                            RuntimeError("探针：_sweep_lifelines 又读整张表了")))
    sweep = _pump(_pumper(st, cond, ws, me))

    assert _knocked(sweep) == [target], sweep
    assert target in asked, asked
    source = inspect.getsource(AL.AgentLoop._sweep_lifelines)
    tree = ast.parse(textwrap.dedent(source))
    func = tree.body[0]
    if func.body and isinstance(func.body[0], ast.Expr) \
            and isinstance(func.body[0].value, ast.Constant) \
            and isinstance(func.body[0].value.value, str):
        func.body = func.body[1:]          # 去掉 docstring：它里面写着改前的 `_tasks()`
    code = ast.unparse(func)
    assert "_tasks" not in code, "扫描面回到了全表读"
    assert "unread_incoming_of" in code, "没走按号查询"

    # 反真空：同一只探针拦得住"改回全表扫"那一支。
    def old_style() -> Any:
        return cond._tasks()

    with pytest.raises(RuntimeError, match="又读整张表"):
        old_style()


# ================================================================== e target/join


def test_e_target_join_events_never_knock_and_implementing_them_turns_red(
        tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """target/join 语义的事件不打断；把"被等的是我"塞回去 ⇒ 同一夹具立刻敲铃（红端）。"""
    st, cond, ws = _ws(tmp_path, "e")
    me = str(cond.open_top_level_run("M", TASK))
    target = _agent_row(cond, me, role="B", key="e:target")
    assert CLK.arm_lifeline(ws, task_id=target, role="B").get("armed") is True
    CLK.loop_started(target)
    # 一条典型的"被等的是我"事件：自己产生、自己也是收件人（target/join 语义）。
    CLK.observe_event("message", task_id=target, from_task_id=target,
                      to_task_id=target, content="这条是 target/join，不是来信")
    pumper = _pumper(st, cond, ws, me)
    sweep = pumper._sweep_lifelines(step=0)
    assert sweep.get("knocked") == [], sweep
    assert CLK.read_wakes(ws).get("count") == 0, CLK.read_wakes(ws)

    # 反真空：把"被等的是我"塞进按号查询 ⇒ 同一夹具、同一扫描立刻敲铃。
    monkeypatch.setattr(Conductor, "unread_incoming_of",
                        lambda self, tid: ([{"task_id": "fake", "kind": "message"}]
                                           if str(tid) == target else []))
    bad = pumper._sweep_lifelines(step=1)
    assert _knocked(bad) == [target], bad
    assert CLK.read_wakes(ws).get("count") == 1, CLK.read_wakes(ws)


# ================================================================== g 读旧数据


def test_g_legacy_all_rows_are_still_read_and_folding_is_load_bearing(tmp_path,
                                                                     monkeypatch) -> None:
    """旧行 `to="ALL"` / `#public` 仍读得出；摘掉 `_legacy_all` 的折算 ⇒ 红。"""
    st, cond, ws = _ws(tmp_path, "g")
    me = str(cond.open_top_level_run("M", TASK))
    child = _agent_row(cond, me, role="D", key="g:child")
    SS.append(ws, {"kind": "agent_message", "msg_id": "m000001", "from": "M",
                   "to": "#public", "subject": "旧广播", "body": "正文",
                   "channel": "public"}, sid=SID)
    got, problems = AL.read_messages(ws, "D", sid=SID,
                                     parent_task_id=child, parent_role="M")
    assert not problems, problems
    row = next(m for m in got if m.get("msg_id") == "m000001")
    assert row.get("to") == AL.ALL, row          # 折算照旧
    assert AL.message_source(row)["kind"] == "broadcast", row

    monkeypatch.setattr(AL, "_legacy_all", lambda token: str(token or "").strip())
    again, _ = AL.read_messages(ws, "D", sid=SID,
                                parent_task_id=child, parent_role="M")
    # 摘掉折算 ⇒ 同一行读不出来了（`#public` 既不是 `ALL` 也不是角色）—— 这就是红端。
    assert not [m for m in again if m.get("msg_id") == "m000001"], (
        "摘掉折算后旧行仍然读得出 ⇒ g 没量到那一层", again)
