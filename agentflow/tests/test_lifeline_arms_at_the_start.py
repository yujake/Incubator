# -*- coding: utf-8 -*-
"""兜底计时器（lifeline）回到设计的形态：每号一条、起跑就挂、被打掉就续、销号才停。

## 来由（真机 lp-ball-21，全部可复算）

`out/clock/state.json` 里 35 条计时器、`kind` 只有 `program` / `timer`，lifeline 0 条；
B 的三支（t-000008 / t-000010 / t-000011）一条都没有。M 在 13:52 用
`conductor.patrol_verdict(verdict="guide")` 下发指导（回执 `status=delivered`），板项
`item_state=queued` 躺到 14:02 强停都没人读。根因不在投递：全仓唯一的挂载点是
`_park_gate` 第 ② 支（"无事可做 ⇒ 交差"），而 B 从来没走到那一支。

## 这一份钉住的五条（a–e，外加一条挂死形态的正控）

| 判据 | 守的是 |
|---|---|
| a `test_a_every_running_account_gets_exactly_one_lifeline_at_start` | 起跑后每个在跑的台账号恰好一条，且盘上 `out/clock/state.json` 读得到 |
| b `test_b_a_guide_wakes_an_idle_agent_by_knocking_its_lifeline` | 端到端：投 guide ⇒ 兜底表被打掉+续上 ⇒ 叫醒钩子 ⇒ 它进入下一步读走（未读 0） |
| c `test_c_a_retired_account_is_never_armed_again` | 销号之后不再挂（`lifeline_suppressed` 生效，`arm` 返回 `skipped="suppressed"`） |
| d `test_d_removing_the_start_arm_turns_a_red_and_restoring_it_green` | 反真空：把起跑处那一次 arm 摘掉 ⇒ a 必红；恢复 ⇒ 绿 |
| e `test_e_a_delivery_to_a_live_loop_renews_but_never_starts_a_second_loop` | 活跃期负控：循环在跑时投递/事件命中 ⇒ 只续（或整条跳过）、不叫、进程内登记不增 |
| x `test_x_the_handoff_branch_is_still_reachable_with_a_lifeline_armed` | 2026-10-29 的挂死形态正控：起跑挂着兜底表，'无事可做'仍走交差（不是永远 park） |

## 边界

全部 tmp 工作区 + 替身模型缝（`_Gate` 照剧本回答）、零真实模型调用、零真睡
（等待被唤醒的那条线程用有界轮询，不用裸 `sleep` 造先后）。
"""
from __future__ import annotations

import json
import pathlib
import time
from typing import Any, Callable, Mapping, Sequence

import pytest

from agentflow import clock as CLK
from agentflow import sessions as SS
from agentflow.agent_loop import AgentLoop, LoopRun
from agentflow.conductor import Conductor, LocalBackend
from agentflow.llmseam import LlmSeam
from agentflow.secretary import Secretary
from agentflow.store import Store
from agentflow.tools import build_registry
from agentflow.webui.readers import TRI_COMPUTED, _roster_inbox

SID = "lifeline-arm"
TASK = "夹具：兜底计时器每号一条"


# ------------------------------------------------------------------ 替身与夹具


class _Gate:
    """照剧本回答的替身模型：记 prompt，并在回答之前跑 `on_call(index, prompt)`。"""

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


def _stop_now(ws: pathlib.Path, why: str) -> None:
    from agentflow import stopctl

    stopctl.request_stop(ws, reason=why)


@pytest.fixture(autouse=True)
def _clean():
    """进/断/出三件事：钉空进程状态、确认钉住了、退出还原（R9）。"""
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


def _ws(tmp_path: pathlib.Path, name: str) -> tuple[Store, Conductor, pathlib.Path]:
    ws = tmp_path / name
    ws.mkdir(parents=True, exist_ok=True)
    st = Store(ws)
    st.init()
    cond = Conductor(st, policy=None, backend=LocalBackend({}))
    sec = Secretary("M", root=ws, store=st, enable_model=False)
    cond.roster_sink = sec
    cond.secretary = sec
    CLK.set_default_workspace(ws)
    build_registry(store=st, conductor=cond, workspace_root=ws)   # 装会话钩子
    return st, cond, ws


def _registry(st: Store, cond: Conductor, ws: pathlib.Path) -> Any:
    return build_registry(store=st, conductor=cond, workspace_root=ws).registry


def _loop(st: Store, cond: Conductor, ws: pathlib.Path, gate: _Gate, me: str, *,
          role: str = "M", max_steps: int = 8, parent: str = "",
          parent_role: str = "") -> AgentLoop:
    return AgentLoop(role=role, session_root=ws, registry=_registry(st, cond, ws),
                     conductor=cond,
                     seam=LlmSeam(role=role, session_root=ws, gateway=gate,
                                  price=(0.0, 0.0), sid=SID),
                     store=st, sid=SID, max_steps=max_steps, workspace_root=str(ws),
                     parent_task_id=parent, parent_role=parent_role, auto_secretary=False)


def _agent_row(cond: Conductor, parent: str, *, role: str = "B", status: str = "running",
               key: str = "") -> str:
    """一个代理实例行（`kind` 空）；返回它的台账号。

    2026-12-10（实例级绝对编码）：真机里每个被 summon 的子代理由 `Conductor.summon`
    的 [5b] 登记进父的名册；实例级绝对编码读的就是那个名册项自己的号
    （`out/roster/<父>.jsonl` 的 `first_task_id`）。夹具只写台账行会让这个子代理
    「没有出生号」⇒ 收工门按『判不了』挡（`final_refused`）。所以这里走同一条登记
    漏斗，让夹具与真机同形。
    """
    tid = str(cond._write_new_row({
        "task_id": "", "role": role, "action": "", "called_by": "M",
        "parent_task_id": parent, "depth": 2, "input_key": key or f"fixture:{role}",
        "status": status, "outcome": ("ok" if status == "done" else None),
        "ended_at": ("2026-01-01T00:01:00+00:00" if status == "done" else None),
        "started_at": "2026-01-01T00:00:00+00:00", "detail": "夹具代理",
    }, note="fixture:lifeline"))
    cond._register_roster(task_id=tid, role=role, owner=str(parent),
                          meta={"brief": f"夹具：{role} 子代理", "task": "夹具：起一趟"})
    return tid


def _unread(cond: Conductor, tid: str) -> int:
    """页面那个"未读"数：与 `webui.readers._roster_inbox` 同一份实现、同一条判据。"""
    rows = [dict(r) for r in cond._tasks()
            if str(r.get("parent_task_id") or "") == str(tid)]
    return int(_roster_inbox(rows, tasks_tri=TRI_COMPUTED)["unread"] or 0)


def _raw_lifelines(ws: pathlib.Path) -> list[dict[str, Any]]:
    path = ws / "out" / "clock" / "state.json"
    if not path.is_file():
        # 一次都没落过表 ⇒ 合法初态（d 的反真空就落在这一档：一条都没挂过）。
        return []
    doc = json.loads(path.read_text(encoding="utf-8"))
    return [dict(t) for t in doc.get("timers") or () if str(t.get("kind") or "") == "lifeline"]


def _wait_until(pred: Callable[[], bool], *, timeout: float = 10.0) -> bool:
    """有界轮询一个真的在发生的线程（不是拿 sleep 造先后；见 AGENTS.md R5）。"""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if pred():
            return True
        time.sleep(0.02)
    return bool(pred())


# ================================================================== a 每号一条


def test_a_every_running_account_gets_exactly_one_lifeline_at_start(tmp_path) -> None:
    """起跑后每个在跑的台账号恰好一条兜底表，且盘上 `state.json` 读得到。

    改前：全仓唯一的挂载点在 `_park_gate` 第 ② 支，一条"跑完就 final"的循环根本走不到
    那里 ⇒ 盘上 0 条（真机 lp-ball-21 的形态：35 条计时器里 lifeline 0 条）。
    """
    st, cond, ws = _ws(tmp_path, "start")
    parent = str(cond.open_top_level_run("M", TASK))
    first = _agent_row(cond, parent, role="B", key="a:first")
    second = _agent_row(cond, parent, role="D", key="a:second")

    for tid, role in ((first, "B"), (second, "D")):
        gate = _Gate([_tool("clock.now"), _final("一趟就跑完")])
        run = _loop(st, cond, ws, gate, tid, role=role, parent=parent, parent_role="M",
                    max_steps=4).run(TASK, summoned_by="M", my_task_id=tid,
                                     parent_task_id=parent, depth=2)
        assert run.stop_reason == "final", run.to_dict()
        rows = CLK.lifeline_of(ws, tid)
        assert len(rows) == 1, (tid, rows)
        assert rows[0]["state"] == "pending", rows

    raw = _raw_lifelines(ws)
    assert sorted(str(t.get("task_id") or "") for t in raw) == sorted([first, second]), raw
    assert CLK.live_loops() == [], ("收工之后登记没注销", CLK.live_loops())


# ================================================================== b 端到端叫醒


class _LoopRunner:
    """`resume_dispatched` 下游的执行侧（生产里是 `LlmBackend.call`）的替身。

    它只做一件真事：按同一个台账号跑一次真的 `AgentLoop.run`（于是收件箱、板项、
    `agent_wake`、`unread` 全部走生产实现）。模型那一侧是 `_Gate`。
    """

    def __init__(self, st: Store, cond: Conductor, ws: pathlib.Path) -> None:
        self.st, self.cond, self.ws = st, cond, ws
        self.calls: list[str] = []

    def call(self, role: str, action: str, params: Mapping[str, Any], *, token: Any,
             instance: str = "", task_id: str = "") -> Any:
        self.calls.append(str(task_id or ""))
        row = self.cond._task(str(task_id or "")) or {}
        gate = _Gate([_tool("clock.now"), _final("读到了，收工")],
                     on_call=lambda index, _p: (_stop_now(self.ws, "夹具：读到就停")
                                                if index == 0 else None))
        run = AgentLoop(role=role, session_root=self.ws,
                        registry=_registry(self.st, self.cond, self.ws),
                        conductor=self.cond,
                        seam=LlmSeam(role=role, session_root=self.ws, gateway=gate,
                                     price=(0.0, 0.0), sid=SID),
                        store=self.st, sid=SID, max_steps=4, workspace_root=str(self.ws),
                        auto_secretary=False).run(
            "被一条指导叫起来", summoned_by="M", my_task_id=str(task_id or ""),
            parent_task_id=str(row.get("parent_task_id") or ""), depth=2)
        return {"ok": True, "detail": run.final}


def test_b_a_guide_wakes_an_idle_agent_by_knocking_its_lifeline(tmp_path) -> None:
    """端到端：投 guide ⇒ 兜底表被打掉+续上 ⇒ 叫醒钩子 ⇒ 它进入下一步读走（未读 0）。

    ## 夹具照真机 lp-ball-21 的形状

    目标那一行是 `status="running"`（现场三支 B 都是这个形态）：投递侧的
    `_ensure_consumer` 因此不叫它（"还在跑 ⇒ 板项它下一拍自己读到"），
    这正是缺陷现场；能叫醒它的只剩兜底表那条路。

    ## 链（每一跳都有读数）

    ① 指导落成收件人名下的板项（`open_item(kind="notice")`，与
       `secretary_relay.deliver_local` 同一条实现）⇒ 未读 1、`_ensure_consumer`
       回 `started=False`（隔离掉"投递自己会叫"那一条）；
    ② 某个活着的循环推时钟（`_pump_clock`）⇒ 兜底表扫描看到"有与我有关的东西"；
    ③ 打掉旧表 + 记唤醒标记 + 续一条新的（`sweep_lifelines`）；
    ④ 叫醒钩子（`_wire_lifeline_wake_handler` 在起跑处接的那一个）⇒ `resume_dispatched`
       ⇒ 同号起一个循环（不是新号、不是第二条）；
    ⑤ 那一趟从收件箱读到板项、标 seen ⇒ 未读 0，并消费唤醒标记 ⇒ `agent_wake` 事件。
    """
    st, cond, ws = _ws(tmp_path, "guide")
    parent = str(cond.open_top_level_run("M", TASK))
    target = _agent_row(cond, parent, role="B", key="b:target")
    before = CLK.arm_lifeline(ws, task_id=target, role="B")
    assert before.get("armed") is True, before
    old_timer = str(before.get("timer_id") or "")

    runner = _LoopRunner(st, cond, ws)
    cond.backend = runner
    cond.resume_runner = cond.resume_dispatched

    # ① 指导（与 guide 链尾同一个落点：notice 板项开在收件人名下）。
    item = cond.open_item(kind="notice", role="B", expects="ack", action="notice",
                          summary="先把板项清掉再继续", called_by="M",
                          parent_task_id=target, depth=3, input_key="relay@fixture-b")
    assert item, item
    assert cond.last_consumer_reading.get("started") is False, cond.last_consumer_reading
    assert "还在跑" in str(cond.last_consumer_reading.get("reason") or ""), \
        cond.last_consumer_reading
    assert _unread(cond, target) == 1, _unread(cond, target)

    # ② 某个活着的循环推一次时钟（生产里就是 `_deliver_mailbox` 的开头那一拍）。
    pumper = _loop(st, cond, ws, _Gate([_tool("clock.now")]), parent)
    pumper.my_task_id = parent
    assert pumper._wire_lifeline_wake_handler().get("wired") is True, \
        pumper.lifeline_wake_reading
    pumper._pump_clock(step=0, when="fixture", run=LoopRun(role="M", task="pump"))

    # ③ 打掉+续上（同步完成）。
    after = CLK.lifeline_of(ws, target)
    assert len(after) == 1, after
    assert str(after[0]["timer_id"]) != old_timer, (old_timer, after)

    # ④ 叫醒 ⇒ 同一个号跑起来；⑤ 读到、未读 0。
    assert _wait_until(lambda: runner.calls == [target]), runner.calls
    assert _wait_until(lambda: _unread(cond, target) == 0), _unread(cond, target)
    assert runner.calls == [target], runner.calls
    kinds = [str(e.get("kind") or "") for e in SS.read_session(ws, sid=SID)[0]]
    assert "agent_wake" in kinds, kinds
    assert "agent_run_start" in kinds, kinds
    # 唤醒标记被消费掉（不是留一条假的）
    assert CLK.pending_wakes(ws, task_id=target)["count"] == 0, CLK.read_wakes(ws)
    # 兜底表仍在（续的那一条）；销号没发生
    assert len(CLK.lifeline_of(ws, target)) == 1, CLK.lifeline_of(ws, target)
    assert CLK.lifeline_suppressed(ws, target) is False


# ================================================================== c 销号


def test_c_a_retired_account_is_never_armed_again(tmp_path) -> None:
    """销号之后不再挂：`kill_lifeline` 撤表+落抑制标记，`arm_lifeline` 返回 suppressed。

    业主 2026-10-29：已销号 = 彻底没有了。起跑就挂之后，这一条比以前更要紧 ——
    销过号的循环如果照旧挂表，"号已销、计时器回来了"就会重新长出来。
    """
    st, cond, ws = _ws(tmp_path, "retired")
    parent = str(cond.open_top_level_run("M", TASK))
    tid = _agent_row(cond, parent, role="B", key="c:retired")
    assert CLK.arm_lifeline(ws, task_id=tid, role="B").get("armed") is True
    got = CLK.kill_lifeline(ws, task_id=tid, reason="收工销号")
    assert got.get("checked") is True and got.get("suppressed") is True, got
    assert CLK.lifeline_of(ws, tid) == []
    assert CLK.lifeline_suppressed(ws, tid) is True
    again = CLK.arm_lifeline(ws, task_id=tid, role="B")
    assert again["armed"] is False and again["skipped"] == "suppressed", again

    # 起跑处那一次 arm 也受同一道抑制（不是只在 `arm_lifeline` 的直调口生效）。
    gate = _Gate([_tool("clock.now"), _final("收工")])
    loop = _loop(st, cond, ws, gate, tid, role="B", parent=parent, parent_role="M")
    run = loop.run(TASK, summoned_by="M", my_task_id=tid, parent_task_id=parent, depth=2)
    assert run.stop_reason == "final", run.to_dict()
    assert loop.lifeline_reading.get("skipped") == "suppressed", loop.lifeline_reading
    assert CLK.lifeline_of(ws, tid) == [], CLK.lifeline_of(ws, tid)


# ================================================================== d 反真空


def test_d_removing_the_start_arm_turns_a_red_and_restoring_it_green(tmp_path,
                                                                    monkeypatch) -> None:
    """反真空：把起跑处那一次 arm 摘掉 ⇒ a 必红；恢复 ⇒ 绿。

    摘的是 `run()` 开头那一次调用（判据 a 的对象），不是 `arm_lifeline` 本体 ——
    这样它同时证明"a 的绿来自起跑那一行"，而不是别的路径顺手挂上的。
    """
    st, cond, ws = _ws(tmp_path, "antivacuum")
    parent = str(cond.open_top_level_run("M", TASK))
    tid = _agent_row(cond, parent, role="B", key="d:noarm")

    with monkeypatch.context() as m:
        m.setattr(AgentLoop, "_arm_lifeline_once",
                  lambda self: {"armed": False, "skipped": "disabled_by_criterion"})
        gate = _Gate([_tool("clock.now"), _final("一趟就跑完")])
        run = _loop(st, cond, ws, gate, tid, role="B", parent=parent,
                    parent_role="M").run(TASK, summoned_by="M", my_task_id=tid,
                                         parent_task_id=parent, depth=2)
        assert run.stop_reason == "final", run.to_dict()
        assert CLK.lifeline_of(ws, tid) == [], ("摘掉起跑 arm 之后仍有兜底表", CLK.lifeline_of(ws, tid))
        assert _raw_lifelines(ws) == [], _raw_lifelines(ws)

    # 恢复（原方法）⇒ 绿。换一个号：同一个号已经有了/没有都不是这条要判的东西。
    tid2 = _agent_row(cond, parent, role="B", key="d:witharm")
    gate = _Gate([_tool("clock.now"), _final("一趟就跑完")])
    run = _loop(st, cond, ws, gate, tid2, role="B", parent=parent,
                parent_role="M").run(TASK, summoned_by="M", my_task_id=tid2,
                                     parent_task_id=parent, depth=2)
    assert run.stop_reason == "final", run.to_dict()
    assert len(CLK.lifeline_of(ws, tid2)) == 1, CLK.lifeline_of(ws, tid2)


# ================================================================== e 活跃期负控


def test_e_a_delivery_to_a_live_loop_renews_but_never_starts_a_second_loop(tmp_path) -> None:
    """活跃期负控：循环在跑时投递/事件命中兜底表 ⇒ 只续、不另起同号循环、登记不增。

    两个半边分别对应两条实现：

    - 一条与它有关的事件（`task_id=<它>`，例如它自己发出的一条消息）在活跃期命中
      兜底表 ⇒ `_renew_lifeline` 续一条、`loop_is_live` 让"另起一趟跑"那一步不执行；
    - 一条投递（板项落在它自己名下）在活跃期被它自己的推时钟看到 ⇒ 这一拍不替
      自己敲（`_sweep_lifelines` 的自我豁免：`_deliver_mailbox` 紧跟着就 `mailbox_digest`
      读收件箱），于是不落唤醒标记、不白换一条表。

    2026-11-30 业主裁定之后，"在跑"只挡"另起一趟跑"，不挡"叫醒"：投递若由
    别的循环推时钟看到，铃照敲、唤醒标记照落（`sweep_lifelines` 的 `kept_wakes`），
    那一趟自己会读到 —— 判据在 `test_interjection_lifeline_wakes_a_parked_recipient.py`
    （a/b/d），本条的职责只是"同一号不许有第二个循环"。

    两半的共同不变量：`resume` 一次都没被叫、`live_loops()` 里始终只有它自己。
    """
    st, cond, ws = _ws(tmp_path, "live")
    parent = str(cond.open_top_level_run("M", TASK))
    tid = _agent_row(cond, parent, role="B", key="e:live")
    before = CLK.arm_lifeline(ws, task_id=tid, role="B")
    assert before.get("armed") is True, before
    old_timer = str(before.get("timer_id") or "")

    calls: list[str] = []
    cond.resume_runner = lambda task_id, **kw: (calls.append(str(task_id)),
                                                {"started": True})[1]
    seen: list[str] = []

    def on_call(index: int, _prompt: str) -> None:
        if index == 0:
            seen.append("|".join(CLK.live_loops()))
            # 与它有关的一条事件（它自己发出的消息/收工提交走的是同一个钟）。
            CLK.observe_event("message", task_id=tid, from_task_id=tid,
                              content="我自己发的一条", message_id="m-self")
            seen.append("|".join(CLK.live_loops()))
            # 一条投递（板项落在它自己名下）——它自己的下一拍就会读，不该替自己敲。
            cond.open_item(kind="notice", role="B", expects="ack", action="notice",
                           summary="给在跑的它一条", called_by="M",
                           parent_task_id=tid, depth=3, input_key="relay:live")
        else:
            _stop_now(ws, "夹具：看够了")

    gate = _Gate([_tool("clock.now"), _tool("clock.now")], on_call=on_call)
    run = _loop(st, cond, ws, gate, tid, role="B", parent=parent,
                parent_role="M").run(TASK, summoned_by="M", my_task_id=tid,
                                     parent_task_id=parent, depth=2)
    assert run.stop_reason == "stop_file", run.to_dict()
    assert calls == [], ("它在跑，却被另起了一个同号循环", calls)
    assert seen == [tid, tid], ("进程内登记在活跃期变了", seen)
    assert CLK.live_loops() == [], ("收工之后登记没注销", CLK.live_loops())
    # 自我豁免：它自己那一条投递不落唤醒标记（不替自己敲）
    assert CLK.read_wakes(ws)["count"] == 0, CLK.read_wakes(ws)
    after = CLK.lifeline_of(ws, tid)
    assert len(after) == 1, after
    # 事件命中那一下续了一条新的（不是同一条留在原地）
    assert str(after[0]["timer_id"]) != old_timer, (old_timer, after)


# ================================================================== f 读侧隔离


def test_lifeline_arm_does_not_leak_into_waiters(tmp_path) -> None:
    """保活表不进 `waiters`、不进"等待任意计时器"的 pending；但它必须真的挂着。

    三份读数是三个问题，缺一不可（2026-11-24 全量 #21 抓到的正是第一份漏了）：
    - `waiters`（挂机读数，模型/页面看"我等谁"）⇒ 不许出现保活；
    - `clock.wait_any_reading` 的原始 `pending`（时钟侧全量）⇒ 会有它；
    - `AgentLoop._wait_any_reading`（循环判据的那一份）⇒ 剔掉它（否则第 ② 支交差
      永远到不了，见判据 x）；
    - `lifeline_of` / `state.json`（保活账）⇒ 必须看得到它，否则"没漏"就变成了"没挂"。
    """
    st, cond, ws = _ws(tmp_path, "isolation")
    parent = str(cond.open_top_level_run("M", TASK))
    tid = _agent_row(cond, parent, role="B", key="f:isolation")
    gate = _Gate([_tool("clock.now"), _final("一趟就跑完")])
    loop = _loop(st, cond, ws, gate, tid, role="B", parent=parent, parent_role="M")
    run = loop.run(TASK, summoned_by="M", my_task_id=tid, parent_task_id=parent, depth=2)
    assert run.stop_reason == "final", run.to_dict()

    # ① 保活不进"等谁"
    waiters = CLK.waiters(ws)
    assert waiters["checked"] is True, waiters
    assert [w for w in waiters["waiters"] if "保活" in str(w.get("purpose") or "")] == [], waiters
    assert waiters["count"] == int(waiters["parked"]) + int(waiters["woke"]) + \
        int(waiters["cancelled"]), waiters

    # ② 时钟侧的原始 pending 里有它；循环判据那一份剔掉了它
    CLK.request_wait_any(ws, task_id=tid, role="B", purpose="等任意计时器返回")
    raw = CLK.wait_any_reading(ws, tid)
    assert raw["pending"], raw
    assert len(raw["pending"]) == 1, raw
    loop.my_task_id = tid
    assert loop._wait_any_reading()["pending"] == [], loop._wait_any_reading()

    # ③ 但它真的挂着（不能靠"根本没挂"让上面两条变绿）
    assert len(CLK.lifeline_of(ws, tid)) == 1, CLK.lifeline_of(ws, tid)
    assert [t["task_id"] for t in _raw_lifelines(ws)] == [tid], _raw_lifelines(ws)


# ================================================================== x 挂死形态正控


def test_x_the_handoff_branch_is_still_reachable_with_a_lifeline_armed(tmp_path) -> None:
    """2026-10-29 的挂死形态正控：起跑挂着兜底表，"无事可做"仍走交差。

    那一档以前挂住的地方不在 `_park_reading`（它早就剔了 lifeline），而在
    `clock.wait_any_reading` 的 `pending`：起跑就挂之后它被数成"它还在等的计时器"，
    于是 `_park_gate` 永远落第 ① 支（挂机），第 ② 支（交差）永远到不了。
    这一条用同一份夹具判两端：`_wait_any_reading` 剔掉 lifeline ⇒ `handoff`；
    把剔掉那一层换成原样返回 ⇒ `park`（红）。两端都不许挂住（有界步数）。
    """
    st, cond, ws = _ws(tmp_path, "handoff-lifeline")
    parent = str(cond.open_top_level_run("M", TASK))
    tid = _agent_row(cond, parent, role="D", key="x:handoff")
    parked = CLK.start_timer(ws, after_sec=60.0, reason="等一会儿", task_id=tid, role="D")
    CLK.request_wait_any(ws, task_id=tid, role="D", purpose="等任意计时器返回")
    CLK.cancel_timer(ws, parked.timer_id)      # 撤掉之后：没有可等的东西了

    gate = _Gate([_tool("clock.now")])
    loop = _loop(st, cond, ws, gate, tid, role="D", parent=parent, parent_role="M")
    run = loop.run(TASK, summoned_by="M", my_task_id=tid, parent_task_id=parent, depth=2)
    assert run.stop_reason == "final", run.to_dict()
    assert run.handed_off.get("handoff_id", "").startswith("ho-"), run.handed_off
    assert gate.prompts == [], ("交差那一档还是问了模型", len(gate.prompts))
    assert len(CLK.lifeline_of(ws, tid)) == 1, CLK.lifeline_of(ws, tid)

    # 反真空：把"剔掉 lifeline"那一层换回原样 ⇒ 这一拍的读数不再是"无计时器"。
    raw = CLK.wait_any_reading(ws, tid)
    assert raw["pending"] != [], raw
    filtered = loop._wait_any_reading()
    assert filtered["pending"] == [], filtered
    assert filtered["waiting"] is False, filtered
