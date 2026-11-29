# -*- coding: utf-8 -*-
"""C1FIX-TIME 判据 ①：park / wake / clock 三类事件必须带可读的 `payload`。

## 现场（真机 `projects/sylow-1` / sid `2026-11-22e`，只读）

29 条 `agent_park` / 19 条 `agent_wake` / 18 条 `agent_clock`。盘上这三类事件有顶层读数
（park 的 `decision` / `woke_reason` / `waited_sec` / `waiters` / `reason` / `timers`，
wake 的 `wake_ids` / `reasons` / `mailbox_item_ids`，clock 的 `fired` / `deferred` / `errors`），
但 Web UI 的逐条事件读模型（`webui/readers._event_row` 的 `_EVENT_FIELDS`）只放行
`payload` / `result` / `text` / `shape` / `ok` / `usd` / `tokens_*` —— 这三类事件一个都不沾
⇒ 事件面板上它们只剩 `kind` / `ts` / `role`，"谁在等、等多久、为什么"从那一面读不出来。

## 修法与这一份判据

修法是加法：给三类事件补一个 `payload` 字典（顶层字段一个不搬，判定一个字不改）。
判据分三向：

| # | 判据 | 反真空 |
|---|---|---|
| a | 构造一次真 park（真跑循环 + 假时钟替身缝）⇒ `agent_park` 有 `payload`，且 `reason` / `waiting_on` / `waited_sec` / `trigger` / `timer_id` 至少三类，`waiting_on` 点得到那条计时器 | 把 `payload` 摘成 `{}` / 删掉 ⇒ 检查函数必红 |
| b | 构造一次真到点唤醒（起表 → 拨假时钟 → 消费）⇒ `agent_clock` 与 `agent_wake` 各有三类以上，`timer_id` 就是起的那条表 | 同上（两类事件都喂一遍） |
| c | 检查函数本身不是"永远红"：原样那份必须报空 | —— |

零真实模型调用：park 那一路用 `test_park_is_a_real_stop` 的替身缝（`_park_slice` 拨假时钟），
唤醒那一路用 `test_mailbox_delivers_mid_run_and_wakes_the_parent` 的夹具（真到点、假时钟）。
"""
from __future__ import annotations

import json
from typing import Any, Mapping

import pytest

from agentflow import agent_loop as AL
from agentflow import clock as CLK
from agentflow import sessions as SS

#: 夹具与替身缝都复用既有判据文件（同一份造法，不另写第二份）。
from test_park_is_a_real_stop import (SID as PARK_SID, _Gate as ParkGate, _child,
                                      _loop as park_loop, _ws as park_ws, bench)
from test_mailbox_delivers_mid_run_and_wakes_the_parent import (  # noqa: F401 - real_clock 是 fixture
    FINAL, SID as MAIL_SID, _Gate as MailGate, _child as mail_child, _events, _me,
    _run, _ws as mail_ws, real_clock)

TASK = "C1FIX-TIME：这一拍谁在等、等多久、为什么"

#: 一条 payload 要能回答的问题（单一来源：`agent_loop.EVENT_PAYLOAD_FIELDS`，
#: 免得判据与生产各写一份键表、漂了也没人报）。
READABLE_FIELDS: tuple[str, ...] = tuple(AL.EVENT_PAYLOAD_FIELDS)


def _payload_problems(event: Mapping[str, Any], *, expect: tuple[str, ...] = ()) -> list[str]:
    """这一条事件的 payload 缺什么（空清单 = 答得出"谁在等 / 等多久 / 为什么"）。

    纯函数：反真空就是拿"把 payload 摘掉的那一份"再喂它一次。
    """
    payload = event.get("payload")
    if not isinstance(payload, Mapping):
        return [f"payload 不是字典（读模型只放行字典）：{type(payload).__name__}"]
    present = [k for k in READABLE_FIELDS if k in payload]
    problems: list[str] = []
    if len(present) < 3:
        problems.append(f"payload 只有 {len(present)} 类可读字段（要 >= 3）：{sorted(payload)}")
    for key in expect:
        if payload.get(key) in (None, "", [], {}):
            problems.append(f"payload[{key!r}] 是空的 ⇒ 这一格答不出「{key}」")
    return problems


def _assert_vacuum_is_red(event: Mapping[str, Any], *, expect: tuple[str, ...] = ()) -> None:
    """两端都判：原样必须报空（否则下面"摘掉就红"什么也证明不了）。"""
    assert _payload_problems(event, expect=expect) == [], (
        "正控不成立：原样这条事件就报红 ⇒ 反真空没有意义", dict(event).get("payload"))
    for broken in ({**dict(event), "payload": {}},
                   {k: v for k, v in dict(event).items() if k != "payload"}):
        assert _payload_problems(broken, expect=expect), (
            "把 payload 摘成 {} / 删掉之后检查函数仍然报空 ⇒ 它没在量这一格", broken)


# ================================================================ a 真 park
def test_a_a_park_event_says_who_waits_how_long_and_why(
        tmp_path, bench, monkeypatch: pytest.MonkeyPatch) -> None:
    """a：真跑一次 park ⇒ 事件里有 payload，且三类以上可读字段点得到那条计时器。"""
    st, cond, ws = park_ws(tmp_path, "ws")
    me = cond.open_top_level_run("M", TASK)
    child = _child(cond, me)
    timer = CLK.start_timer(ws, reason="等 D 交回结论（判据：谁在等那一格必须读得到）",
                            wait_for=f"task:{child}", task_id=me, role="M")

    def park_slice(self_: AL.AgentLoop, *, seconds: float, purpose: str) -> dict[str, Any]:
        bench.advance(seconds)
        from agentflow import stopctl

        stopctl.request_stop(ws, reason="判据：挂了一拍就收工")
        return {"checked": True, "asked_sec": seconds}

    monkeypatch.setattr(AL.AgentLoop, "_park_slice", park_slice)
    gate = ParkGate([json.dumps({"tool": "clock.now", "args": {}}, ensure_ascii=False)])
    run = park_loop(st, cond, ws, gate, me).run(
        TASK, summoned_by="user", my_task_id=me, depth=1)
    assert run.stop_reason == "stop_file", run.to_dict()
    assert run.park.get("decision") == "park", run.park

    events, problems = SS.read_session(ws, sid=PARK_SID)
    assert not problems, problems
    parked = [e for e in events if e.get("kind") == AL.PARK_EVENT]
    assert parked, ("挂了机却没有 agent_park 事件 ⇒ 这一条没有对象", run.park)
    event = parked[0]
    # 顶层既有键一个字不动（加法，不是搬家）：既有读者照旧读得到。
    assert event.get("decision") == "park" and event.get("waiters") == [timer.timer_id], event
    _assert_vacuum_is_red(event, expect=("reason", "timer_id", "waiting_on", "waited_sec"))
    payload = event["payload"]
    assert payload["trigger"] == "park", payload
    assert payload["timer_id"] == timer.timer_id, payload
    assert float(payload["waited_sec"]) > 0.0, payload
    assert str(timer.timer_id) in {str(w.get("timer_id") or "")
                                   for w in payload["waiting_on"]}, payload
    assert payload["waiting_on"][0]["wait_for"] == f"task:{child}", payload


# ================================================================ b 真到点唤醒
def test_b_clock_and_wake_events_say_which_timer_and_how_long(
        tmp_path, real_clock) -> None:
    """b：真到点那一拍 ⇒ agent_clock / agent_wake 各有三类以上，timer_id 是起的那条表。"""
    st, cond, ws = mail_ws(tmp_path)
    me = _me(cond)
    for key in ("wake@a", "wake@b"):
        mail_child(cond, me, status="running", key=key)
    fake = CLK.use(CLK.FakeClock(wall="2026-10-24T17:40:00+00:00"))
    CLK.reset_books()
    reason = "判据：到点要读得出是哪条表、等了多久"
    timer = CLK.start_timer(ws, after_sec=60, reason=reason, task_id=me, role="M")
    fake.advance(90)

    def stop_after_first(index: int) -> None:
        from agentflow import stopctl

        if index == 0:
            stopctl.request_stop(ws, reason="判据：看完这一回合就收工")

    gate = MailGate([json.dumps({"tool": "fs.list", "args": {"path": "."}},
                                 ensure_ascii=False), FINAL],
                    on_call=stop_after_first)
    run = _run(cond, st, ws, gate, me)
    assert run.stop_reason == "stop_file", run.to_dict()

    clocks = _events(ws, "agent_clock")
    wakes = _events(ws, "agent_wake")
    assert clocks, ("到点了却没有 agent_clock 事件 ⇒ 这一条没有对象", run.to_dict())
    assert wakes, ("到点唤醒被消费了却没有 agent_wake 事件 ⇒ 这一条没有对象", run.to_dict())

    for event, kind in ((clocks[0], "agent_clock"), (wakes[0], "agent_wake")):
        assert event.get("kind") == kind, event
        _assert_vacuum_is_red(event, expect=("trigger", "timer_id", "waited_sec"))
        assert event["payload"]["timer_id"] == timer.timer_id, (kind, event["payload"])
        assert float(event["payload"]["waited_sec"]) > 0.0, (kind, event["payload"])

    assert clocks[0]["payload"]["trigger"] == "timer_due", clocks[0]["payload"]
    assert wakes[0]["payload"]["wake_ids"] == ["wk-000001"], wakes[0]["payload"]
    assert wakes[0]["payload"]["reasons"][0] == reason, wakes[0]["payload"]
