# -*- coding: utf-8 -*-
"""插话叫不醒挂机 —— 修在「兜底表被打掉」那条路上，不是给插话开特例。

## 现场（draft/202 第六节 + `temp/probe-fallback-timer/REPORT.md`）

真机 `projects/paper-rewrite-1`：两条用户插话 21:51:53 / 21:54:54 落成 M 名下的
`kind="message"` 板项（投递成功、HTTP 200），而 M 正卡在 `_wait_for_children` 的
300 s 片里（`wait_reason=slice`）⇒ 6 分 32 秒之后模型才第一次念到。两根可复算的读数：

- `out/clock/state.json` 的 `fired triggered_by`：`inbox` 0 条；
- `out/clock/wake.json`：`events` 0 条。

⇒ `sweep_lifelines` 一次 knock 都没发生。不是"敲了没叫醒"，是"活循环被整条剔掉"。

## 业主的裁定（2026-11-30，本判据钉的就是它）

「插话叫不醒是病态」＋「应该用 lifeline 被打掉去触发唤醒」：
「收件箱有未读 ⇒ 兜底表就要打掉」；"收件人循环还活着"这件事只决定要不要另起一趟
跑，不决定要不要叫醒它。于是 `interject` / `open_item` 一个字都不用改。

## 判据（a–h，每条都能指到上面那两根读数之一）

| # | 判据 |
|---|---|
| a | 收件人在跑 + 收件箱有未读 ⇒ 扫一次之后就出现 `wk-…`；`wake.json` 读得到它，`reason` 含"收件箱"、`triggered_by=="inbox"` |
| b | 挂机中的父在数秒内醒（不必等 300 s 片 / 20 分钟轮查），且没有起第二趟跑（runner 0 次、M 行 1 行、`agent_run_start` 1 条） |
| c | 账是"打掉一条、续一条"：旧 `tm` 变 `fired`、新 `tm` 出现、同一号仍恰好 1 条 pending |
| d | 收件人不在跑 ⇒ 既有行为不变：照旧敲、照旧交给叫醒钩子起一趟（`woke` 非空、runner 被调） |
| e | 反真空：把"活循环也敲"这一格摘掉（还原改前的 `not loop_is_live` 过滤）⇒ a 的 `wk` 不出现 |
| f | 反真空：让敲铃顺带起第二趟跑（把 `loop_is_live` 两道闸都打桩成假）⇒ b 的"没有第二趟跑"红 |
| g | 同一次来信只敲一次：已有未消费的 `wk` 时再扫 ⇒ 不再换表、不再记第二条 |
| h | 不依赖 `is_stop` / `INTERJECTION_STOP_MARKERS`：本文件不 import、不读这两格 |

## 边界（不假装比实际更强）

- "醒"的那一格是 `_wait_for_children`（真机卡住 M 的地方，每 0.5 s 读 `_wake_pending`）；
  纯挂机片 `_park_sleep_once` 的 horizon 不读 `wake.json`，那条路仍受片长（≤300 s）约束。
- 本判据不声称"跨进程也能叫"：`loop_is_live` 是进程内登记（与 `_renew_lifeline` 同一份）。
"""
from __future__ import annotations

import json
import pathlib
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
from agentflow import userio as U
#: 子句柄替身（`SummonHandle` 的形状）：与 `tests/_d68_board_fixture.py` 同一种放法 ——
#: 一次性的替身不进判据正文，因为 `task_id` 那一格是产品的 `getattr` 契约，而本文件
#: 聊的是 lifeline；替身自己与秘书无关，理由写在那个模块的 docstring 里（2026-12-01）。
from _summon_handle_fixture import RunningChild  # noqa: E402

SID = "ijwake"
TASK = "夹具：兜底表被打掉要叫醒在跑的收件人"
BODY = "请派多头攻坚：这条插话必须把挂机中的主控打断"


# ------------------------------------------------------------------ 进 / 断 / 出（R9）


@pytest.fixture(autouse=True)
def _clean():
    """钉空进程状态 → 确认钉住了 → 退出还原（R9 的三件事）。"""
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
    """照剧本回答的替身模型（记 prompt 与每次调用的时刻）。"""

    spec = type("Spec", (), {"model": "stub", "api_key": "x"})()

    def __init__(self, replies: Sequence[str],
                 on_call: Callable[[int, str], None] | None = None) -> None:
        self.replies = list(replies)
        self.on_call = on_call
        self.prompts: list[str] = []
        self.at: list[float] = []

    def complete(self, prompt: str, *, scope: str = "", system: str | None = None,
                 **kw: Any) -> Any:
        index = len(self.prompts)
        self.prompts.append(prompt)
        self.at.append(time.monotonic())
        if self.on_call is not None:
            self.on_call(index, prompt)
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
    build_registry(store=st, conductor=cond, workspace_root=ws)   # 装会话钩子
    return st, cond, ws


def _registry(st: Store, cond: Conductor, ws: pathlib.Path) -> Any:
    return build_registry(store=st, conductor=cond, workspace_root=ws).registry


def _agent_row(cond: Conductor, parent: str, *, role: str = "B", status: str = "running",
               key: str = "") -> str:
    """一个代理实例行（`kind` 空）；返回它的台账号。"""
    return str(cond._write_new_row({
        "task_id": "", "role": role, "action": "run_once", "called_by": "M",
        "parent_task_id": parent, "depth": 2, "input_key": key or f"fixture:{role}",
        "status": status, "outcome": ("ok" if status == "done" else None),
        "ended_at": ("2026-01-01T00:01:00+00:00" if status == "done" else None),
        "started_at": "2026-01-01T00:00:00+00:00", "detail": "夹具代理",
    }, note="fixture:ijwake"))


def _notice(cond: Conductor, owner: str, *, key: str, detail: str,
            role: str = "B") -> str:
    """一条发给 `owner` 的来信板项（`relay@` 那一族：`_sweep_lifelines` 认的"来信"）。"""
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
    """只用来"替别人推一次时钟"的循环（生产里就是另一个角色的步进点）。"""
    loop = _loop(st, cond, ws, _Gate([_tool("clock.now")]), me)
    loop.my_task_id = str(me)
    return loop


def _pump(loop: AgentLoop, *, step: int) -> dict[str, Any]:
    """推一次时钟并只取兜底表那一段读数。"""
    report = loop._pump_clock(step=int(step), when="fixture",
                              run=LoopRun(role=str(loop.role), task="pump"))
    return dict(report.get("lifeline_sweep") or {})


def _tasks(cond: Conductor) -> list[dict[str, Any]]:
    return [dict(r) for r in cond._tasks()]


def _events(ws: pathlib.Path, kind: str) -> list[dict[str, Any]]:
    rows, problems = SS.read_session(ws, sid=SID)
    assert not problems, problems
    return [e for e in rows if e.get("kind") == kind]


def _wait_until(pred: Callable[[], bool], *, timeout: float = 20.0) -> bool:
    """有界轮询一个真的在发生的线程（R5：不用裸 sleep 造先后）。"""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if pred():
            return True
        time.sleep(0.02)
    return bool(pred())


def _second_run_problems(calls: Sequence[str], rows: Sequence[Mapping[str, Any]],
                         *, me: str) -> list[str]:
    """"有没有起第二趟跑"的机器判据（b 的检查点；f 用它证明它有两头）。

    只看代理实例行（`kind` 空的那一族）：插话收据的板项 `role` 也是 `M`，但它是
    板上的一条信、不是第二个主控。
    """
    problems: list[str] = []
    if list(calls):
        problems.append(f"叫醒钩子把 {list(calls)} 另起了一趟跑（live 循环不该被另起）")
    mine = [r for r in rows
            if str(r.get("role") or "") == "M" and not str(r.get("kind") or "")]
    if len(mine) != 1:
        problems.append(f"台账里 M 的代理行有 {len(mine)} 条（同名交付的第二趟）")
    if str((mine[0] if mine else {}).get("task_id") or "") != me:
        problems.append(f"M 的代理行不是原来那一号：{[r.get('task_id') for r in mine]}")
    return problems


# ================================================================== a + c + g


def test_a_a_live_recipient_gets_knocked_and_one_wake_says_inbox(tmp_path) -> None:
    """a（+c 的账 + g 的不重复敲）：在跑的收件人也要被敲，wake 说"收件箱"。

    改前红：`_sweep_lifelines` 的 `wanted` 先剔掉 `loop_is_live` 的号 ⇒ `knocked=[]`、
    `wake.json` 的 `events` 0 条（真机那两根读数就是它）。
    """
    st, cond, ws = _ws(tmp_path, "live")
    me = str(cond.open_top_level_run("M", TASK))
    target = _agent_row(cond, me, role="B", key="a:live")
    old = CLK.arm_lifeline(ws, task_id=target, role="B")
    assert old.get("armed") is True, old
    old_timer = str(old.get("timer_id") or "")
    CLK.loop_started(target)                 # = `run()` 起跑处那一笔登记
    assert CLK.loop_is_live(target) is True
    item = _notice(cond, target, key="relay@a:live", detail="一封在挂机期间到的来信")

    sweep = _pump(_pumper(st, cond, ws, me), step=0)

    # ① knock 发生了（改前这里是 []）
    assert sweep.get("checked") is True, sweep
    assert [k.get("task_id") for k in sweep.get("knocked") or ()] == [target], sweep
    # ② wake 落盘了，而且说的是"收件箱里有未读的来信"
    wakes = CLK.read_wakes(ws)
    assert wakes["checked"] is True and wakes["count"] == 1, wakes
    wake = dict(wakes["events"][0])
    assert str(wake.get("wake_id") or "") == "wk-000001", wake
    assert str(wake.get("task_id") or "") == target, wake
    assert str(wake.get("triggered_by") or "") == "inbox", wake
    assert CLKW.INBOX_WAKE_REASON in str(wake.get("reason") or ""), wake
    assert "收件箱" in str(wake.get("reason") or ""), wake
    assert str(wake.get("state") or "") == "pending", wake
    # 这一条是"给在跑的循环留的"，不是"起了第二趟跑"
    assert [k.get("task_id") for k in sweep.get("kept_wakes") or ()] == [target], sweep
    assert sweep.get("woke") == [], sweep
    assert item     # 那封来信还在（收件人自己下一步会读到）

    # ③ c：打掉一条、续一条（旧表 fired、新表 pending、同一号仍恰好一条）
    renewed = list(sweep.get("renewed") or ())
    assert len(renewed) == 1, sweep
    new_timer = str(renewed[0].get("timer_id") or "")
    assert new_timer and new_timer != old_timer, (old_timer, renewed)
    pending = CLK.lifeline_of(ws, target)
    assert len(pending) == 1 and str(pending[0]["timer_id"]) == new_timer, pending
    rows = CLK.book(ws).all()
    fired = [t for t in rows if str(t.timer_id) == old_timer]
    assert fired and str(fired[0].state) == "fired", [(t.timer_id, t.state) for t in rows]
    assert str(fired[0].triggered_by) == "inbox", fired[0].to_dict()

    # ④ g：铃还在响 ⇒ 再扫一次不再换表、不再记第二条
    again = _pump(_pumper(st, cond, ws, me), step=0)
    assert [k.get("why") for k in again.get("skipped") or ()] == ["already_woken"], again
    assert again.get("knocked") == [], again
    assert CLK.read_wakes(ws)["count"] == 1, CLK.read_wakes(ws)
    assert str(CLK.lifeline_of(ws, target)[0]["timer_id"]) == new_timer


# ================================================================== b 端到端


def test_b_a_parked_parent_wakes_within_seconds_and_no_second_run(
        tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """b：父挂机等子 ⇒ 用户插话落盘 ⇒ 子推一次时钟 ⇒ 父在数秒内醒，且没有第二趟跑。

    造法（全部走生产路径）：
    ① M 行 running + 一个还在跑的子行；M 名下一条兜底表（`run()` 起跑会挂）；
    ② 给 M 装一个"永远不落定"的子句柄 ⇒ 它的 `_deliver_mailbox` 会进
       `_wait_for_children`（真机卡住 M 的那一格）；
    ③ 线程等在"父进了等子那一格"之后：`send_interjection`（生产入口）落一条插话，
       再让"子"推一次时钟 —— 这就是真机上别人的步进点；
    ④ 量三件事：wake 文件立刻出现、`_wait_for_children` 在数秒内返回 `wake`、
       父的下一次模型调用在数秒内发生；跑完再量"没有第二趟跑"。
    """
    st, cond, ws = _ws(tmp_path, "park")
    me = str(cond.open_top_level_run("M", TASK))
    child = _agent_row(cond, me, role="D", key="b:child")
    calls: list[str] = []
    cond.resume_runner = lambda task_id, **kw: (
        calls.append(str(task_id)), {"started": True})[1]

    entered = threading.Event()
    real_wait = AL.AgentLoop._wait_for_children
    wait_reasons: list[dict[str, Any]] = []

    def spy(self: Any, *, timeout: float) -> dict[str, Any]:
        entered.set()
        got = real_wait(self, timeout=timeout)
        wait_reasons.append(dict(got))
        return got

    monkeypatch.setattr(AL.AgentLoop, "_wait_for_children", spy)

    gate = _Gate([_tool("clock.now"), _tool("clock.now")])

    def stop_after_reading(index: int, _prompt: str) -> None:
        from agentflow import stopctl

        if index == 1:
            # 第 1 次调用就是"消费唤醒 + 读到插话"的那一拍；看完就停，
            # 不再进下一次 300 s 的等子（判据要的东西已经全在盘上了）。
            stopctl.request_stop(ws, reason="夹具：叫醒与读到都量完了")

    gate.on_call = stop_after_reading
    loop = _loop(st, cond, ws, gate, me)
    # 生产缺省是 300 s（真机就是它把 M 压了 5 分钟）；夹具压到 20 s：叫醒坏掉时
    # 红得快，而"数秒内醒"量的是同一个读数（`wait_reasons[0]` 的 reason/waited_sec）。
    loop.child_return_wait_sec = 20.0
    handle = RunningChild(child)
    loop._child_handles = [{"kind": "summon", "handle": handle, "calls": [],
                            "step": -1, "wait": handle.wait, "taken": False}]
    sent: dict[str, Any] = {}
    pumper = _pumper(st, cond, ws, child)

    def user_then_child() -> None:
        if not entered.wait(30):
            sent["error"] = "父没进到等子那一格（夹具没造出现场）"
            return
        assert CLK.loop_is_live(me) is True, "父的循环没登记（那就量不到'在跑'那一档）"
        before = _tasks(cond)
        sent["t_send"] = time.monotonic()
        iid, problem = AL.send_interjection(ws, sender=U.USER, subject="请派多头攻坚",
                                            body=BODY, sid=SID)
        sent["iid"] = iid
        sent["problem"] = problem
        assert iid, ("插话没落成", problem)
        sweep = _pump(pumper, step=0)
        sent["read_at"] = time.monotonic()
        sent["sweep"] = sweep
        sent["wakes"] = CLK.read_wakes(ws)
        sent["rows_after"] = _tasks(cond)
        sent["rows_before"] = before

    helper = threading.Thread(target=user_then_child, name="fixture-user", daemon=True)
    helper.start()
    run = loop.run(TASK, summoned_by="user", my_task_id=me, depth=1)
    helper.join(timeout=30)
    assert not helper.is_alive(), sent
    assert not sent.get("error"), sent

    # ① wake 立刻出现（子推时钟那一刻就落盘；父还没消费它）
    wakes = dict(sent["wakes"])
    assert wakes.get("checked") is True and wakes.get("count") == 1, wakes
    wake = dict((wakes.get("events") or [{}])[0])
    wk = str(wake.get("wake_id") or "")
    assert wk, wake
    assert str(wake.get("triggered_by") or "") == "inbox", wake
    assert "收件箱" in str(wake.get("reason") or ""), wake
    assert [k.get("task_id") for k in sent["sweep"].get("kept_wakes") or ()] == [me], \
        sent["sweep"]

    # ② 父真的被叫醒了：等子那一格在数秒内以 "wake" 返回（不是 300 s 的片）
    assert wait_reasons, ("父压根没进过等子那一格 ⇒ b 没有对象", wait_reasons)
    first_wait = dict(wait_reasons[0])
    assert str(first_wait.get("reason") or "") == "wake", wait_reasons
    assert float(first_wait.get("waited_sec") or 0.0) < 10.0, first_wait
    # ③ 父的下一次模型调用在数秒内发生（不必等轮查）
    assert gate.at, ("插话到了、父醒了，却没有下一次模型调用", run.to_dict())
    dt_call = float(gate.at[0]) - float(sent["t_send"])
    assert dt_call < 10.0, f"插话→下一次模型调用 {dt_call:.2f}s（要 < 10 s）"
    # ④ 父读到了：下一步的提示词里逐字出现插话正文
    bodies = [i for i, p in enumerate(gate.prompts) if BODY in p]
    assert bodies, ("插话没进任何一次提示词（醒了也没读它）", gate.prompts[-1][-1200:])

    # ⑤ 没有起第二趟跑：hook 0 次、M 只有一行、run_start 只有一条
    assert list(calls) == [], ("knock 顺带另起了一趟跑（2026-11-29 的第二条同名交付）", calls)
    rows = _tasks(cond)
    assert _second_run_problems(calls, rows, me=me) == [], _second_run_problems(
        calls, rows, me=me)
    starts = [e for e in _events(ws, "agent_run_start")
              if str(e.get("task_id") or "") == me]
    assert len(starts) == 1, starts

    # ⑥ 消费那一拍：agent_wake 的 reasons / triggered_by 说的是"收件箱"
    wakes_ev = _events(ws, "agent_wake")
    assert wakes_ev, ("唤醒了却没有 agent_wake 事件", run.to_dict())
    consumed = wakes_ev[0]
    assert (consumed.get("wake_ids") or [""])[0] == wk, consumed
    assert "收件箱" in str((consumed.get("reasons") or [""])[0]), consumed
    assert list(consumed.get("triggered_by") or ()) == ["inbox"], consumed
    assert list((consumed.get("payload") or {}).get("triggered_by") or ()) == ["inbox"], \
        consumed.get("payload")
    assert int(getattr(run, "wakes", 0)) >= 1, run.to_dict()

    # ⑦ b 的"新行只有插话那一条板项、running 数不变"
    before_rows = list(sent["rows_before"])
    after_rows = list(sent["rows_after"])
    new_ids = {str(r.get("task_id") or "") for r in after_rows} - \
              {str(r.get("task_id") or "") for r in before_rows}
    receipt = _interjection_item(cond, me)
    assert receipt, ("插话收据的板项没在台账里", [r.get("task_id") for r in after_rows])
    assert new_ids == {receipt}, ("插话之外还多了新行", new_ids, receipt)
    assert sum(1 for r in before_rows if str(r.get("status") or "") == "running") == \
        sum(1 for r in after_rows if str(r.get("status") or "") == "running"), (
        [r.get("task_id") for r in before_rows], [r.get("task_id") for r in after_rows])
    assert run.stop_reason == "stop_file", run.to_dict()


def _interjection_item(cond: Conductor, owner: str) -> str:
    """那一条插话收据的板项编号（`input_key` 以 `message@用户:` 开头、挂给 owner）。"""
    for row in cond._tasks():
        if str(row.get("parent_task_id") or "") != owner:
            continue
        if str(row.get("input_key") or "").startswith("message@用户:"):
            return str(row.get("task_id") or "")
    return ""


# ================================================================== d 不在跑那一端


def test_d_a_dead_recipient_keeps_the_old_path_it_starts_a_run(tmp_path) -> None:
    """d：收件人不在跑 ⇒ 既有行为不变（照旧敲、照旧交给叫醒钩子起一趟）。

    两端都要量：a/b 那一端是"只落标记、不另起跑"；这一端是"标记 + 起一趟"。
    """
    st, cond, ws = _ws(tmp_path, "dead")
    me = str(cond.open_top_level_run("M", TASK))
    target = _agent_row(cond, me, role="B", key="d:dead")
    assert CLK.arm_lifeline(ws, task_id=target, role="B").get("armed") is True
    assert CLK.loop_is_live(target) is False
    _notice(cond, target, key="relay@d:dead", detail="它不在跑的时候到的来信")
    calls: list[str] = []
    cond.resume_runner = lambda task_id, kind="", **kw: (
        calls.append(str(task_id)), {"started": True})[1]
    pumper = _pumper(st, cond, ws, me)
    assert pumper._wire_lifeline_wake_handler().get("wired") is True, \
        pumper.lifeline_wake_reading

    sweep = _pump(pumper, step=0)

    assert [k.get("task_id") for k in sweep.get("knocked") or ()] == [target], sweep
    assert [k.get("task_id") for k in sweep.get("woke") or ()] == [target], sweep
    assert sweep.get("kept_wakes") == [], sweep
    assert list(calls) == [target], calls
    # 起跑那一趟会把标记消费掉（生产里就是新循环的 `_take_wakes`）；这里只钉"它
    # 交给钩子就撤不撤"这件事已经在 `sweep_lifelines` 里按"起没起"分了两档。
    assert CLK.read_wakes(ws)["count"] == 1, CLK.read_wakes(ws)


# ================================================================== e 反真空（活循环不敲）


def test_e_dropping_the_live_knock_turns_the_wake_red(tmp_path,
                                                      monkeypatch: pytest.MonkeyPatch) -> None:
    """e：还原改前的 `not loop_is_live` 过滤 ⇒ a 的 `wk` 不出现（红端）。

    摘的是"活循环也敲"这一格（`_sweep_lifelines` 的 `wanted` 过滤），不是
    `sweep_lifelines` 本体 —— 于是"a 的绿来自那一行"这件事是被单独证明的。
    同一个洞也是 b 的前提：父压根不会被叫醒（不在这里真睡 300 s 去等它红）。
    """
    st, cond, ws = _ws(tmp_path, "pre-fix")
    me = str(cond.open_top_level_run("M", TASK))
    target = _agent_row(cond, me, role="B", key="e:live")
    assert CLK.arm_lifeline(ws, task_id=target, role="B").get("armed") is True
    CLK.loop_started(target)
    _notice(cond, target, key="relay@e:live", detail="改前那一次来信")
    real = CLKW.sweep_lifelines

    def pre_fix(workspace, *, unread):
        """改前的形状：`wanted` 先剔掉活循环 ⇒ 这些号连 knock 都进不去。"""
        return real(workspace, unread={k: v for k, v in dict(unread or {}).items()
                                       if not CLK.loop_is_live(str(k))})

    monkeypatch.setattr(CLKW, "sweep_lifelines", pre_fix)
    sweep = _pump(_pumper(st, cond, ws, me), step=0)

    assert sweep.get("knocked") == [], sweep
    assert CLK.read_wakes(ws)["count"] == 0, CLK.read_wakes(ws)
    # 正控：把那一格装回去 ⇒ 同一个夹具立刻有 wk（否则上面那条"红"什么都没证明）
    monkeypatch.undo()
    ok = _pump(_pumper(st, cond, ws, me), step=0)
    assert [k.get("task_id") for k in ok.get("knocked") or ()] == [target], ok
    assert CLK.read_wakes(ws)["count"] == 1, CLK.read_wakes(ws)


# ================================================================== f 反真空（第二趟跑）


def test_f_a_knock_that_starts_a_second_run_turns_b_red(tmp_path,
                                                        monkeypatch: pytest.MonkeyPatch) -> None:
    """f：让敲铃顺带起第二趟跑 ⇒ b 的检查点红。

    把 `loop_is_live` 打桩成假（`clockwakes` 与 `clock` 两个引用都打，因为两处的
    `loop_is_live` 是同一个函数的两个名字）⇒ `_renew_lifeline` 走到叫醒钩子 ⇒
    `_lifeline_wake_with` 再问一次也是假 ⇒ `resume_runner` 被调。b 的
    `_second_run_problems` 必须报红（它在 b 里报空，两头都量）。
    """
    st, cond, ws = _ws(tmp_path, "second-run")
    me = str(cond.open_top_level_run("M", TASK))
    target = _agent_row(cond, me, role="B", key="f:live")
    assert CLK.arm_lifeline(ws, task_id=target, role="B").get("armed") is True
    CLK.loop_started(target)
    _notice(cond, target, key="relay@f:live", detail="这一封会叫起第二趟")
    calls: list[str] = []
    cond.resume_runner = lambda task_id, kind="", **kw: (
        calls.append(str(task_id)), {"started": True})[1]
    pumper = _pumper(st, cond, ws, me)
    assert pumper._wire_lifeline_wake_handler().get("wired") is True

    # 先量绿端：正常那一拍，"有没有第二趟跑"报空。
    assert _second_run_problems(calls, _tasks(cond), me=me) == []
    monkeypatch.setattr(CLKW, "loop_is_live", lambda _tid: False)
    monkeypatch.setattr(CLK, "loop_is_live", lambda _tid: False)

    sweep = _pump(pumper, step=0)

    # 起第二趟跑这件事真的发生了（没有它，下面那条"红"是假的）
    assert list(calls) == [target], ("打桩没让钩子跑起来 ⇒ f 没有对象", calls, sweep)
    assert [k.get("task_id") for k in sweep.get("woke") or ()] == [target], sweep
    assert sweep.get("kept_wakes") == [], sweep
    problems = _second_run_problems(calls, _tasks(cond), me=me)
    assert problems, ("起了第二趟跑，b 的检查点却报空 ⇒ 它没在量这一格", calls, sweep)


# ================================================================== h 不依赖 is_stop


def test_h_any_wording_wakes_and_the_sweep_never_reads_the_stop_table(tmp_path) -> None:
    """h：任何插话都叫（不看措辞），且修法里没有"叫停类 / 普通类"那一族名字。

    业主同日裁定：「用词表触发是错误的！！应该 M 自己分析用户语义」——
    兜底表那条路根本拿不到插话正文（`sweep_lifelines(unread={号: 条数})` 只收计数），
    所以"叫不叫"在结构上不可能按措辞分档。这里用两种措辞各叫一次当读数，
    并直接量两个被改文件的源码里那一族名字出现 0 次。
    """
    st, cond, ws = _ws(tmp_path, "wording")
    me = str(cond.open_top_level_run("M", TASK))
    child = _agent_row(cond, me, role="B", key="h:child")
    # 收件人只能是 M（插话只送主控，`send_interjection` 的准入就写死了这一条）；
    # 推时钟的是"另一个还在跑的循环"（那个子）。
    assert CLK.arm_lifeline(ws, task_id=me, role="M").get("armed") is True
    CLK.loop_started(me)
    pumper = _pumper(st, cond, ws, child)

    for i, (subject, body) in enumerate((
            ("请停止当前方向", "叫停味的那一句"),
            ("请派多头攻坚", BODY))):
        iid, problem = AL.send_interjection(ws, sender=U.USER, subject=subject,
                                            body=body, sid=SID)
        assert iid, (problem, subject)
        sweep = _pump(pumper, step=i)
        assert [k.get("task_id") for k in sweep.get("knocked") or ()] == [me], (
            f"第 {i + 1} 种措辞（{subject}）没敲铃", sweep)
        wakes = CLK.read_wakes(ws)
        assert wakes["count"] == 1, (subject, wakes)
        assert str(wakes["events"][0].get("reason") or "") == CLKW.INBOX_WAKE_REASON, wakes
        CLK.consume_wakes(ws, me)         # 收件人读到这一条（下一封信还在收件箱里）

    # 源码：两个被改的文件里，那一族名字 0 次（插话事件自身那几行不在本次改动面里，
    # 且不在兜底表那一段）。
    src = pathlib.Path(__file__).resolve().parents[1] / "src" / "agentflow"
    for name in ("is_stop", "INTERJECTION_STOP_MARKERS"):
        assert name not in (src / "clockwakes.py").read_text(encoding="utf-8"), name
        pump = (src / "agent_loop.py").read_text(encoding="utf-8")
        block = pump[pump.index("def _sweep_lifelines"):pump.index("def _clock_root")]
        assert name not in block, (name, "兜底表扫描那一段")
    # 唤醒的形状不读"叫停"：整条 wake 事件里没有那一格
    wakes = CLK.read_wakes(ws)
    for wake in wakes["events"]:
        assert "is_stop" not in wake, wake
        assert "stop" not in str(wake.get("reason") or ""), wake
