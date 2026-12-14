# -*- coding: utf-8 -*-
"""判据：一次被唤醒的回合是"执行回合"还是"监控回合"，按那条投递要不要它干活判。

## 现场（2026-12-14 真机 `projects/my-research-4`，只读取证）

G7（台账号 `t-000559`）正在把两条上界定理写进论文正文（会话 `sessions/2026-12-14.jsonl`
第 1717 行，那一步的调用就是 `fs.edit`）。M 在监控回合里用 `conductor.guide` 沿链下发
一条指导（板项 `t-000560`：`kind=notice` / `expects=ack`，正文「处置写死：… 先把两条
上界定理写进 main.tex → `doc.paper_compile` 重编 → 再落这一行 documents → 最后跑
`doc.write_mapping`」）。那条投递在第 1716 行进板面，随后 `wk-000300`
（`triggered_by="inbox"`、`timer_id=tm-000469`）把它叫醒。

改前「被唤醒」就是回合类型的唯一判据 ⇒ 第 20 步被开成监控回合，非 M 的出口只放
补派 / final / note ⇒ `fs.edit` / `doc.paper_compile` / `doc.build_document` /
`doc.write_mapping` 四件全被 `monitor_turn_restricted` 拒掉，四件交付 0/4
（`runs/G-20261214-124525-001.json` 的 final 原话）。

## 判据（正控 / 负控 / 反真空，成对）

1. 正控：一条要它干活的投递（`input_key=relay@…`，正文是执行要求）落地并叫醒它
   ⇒ 那一回合是执行回合：`monitor_turns` 不增、且一个写工具（`clock.timer_start`）
   真的被执行（不是被拒）；
2. 负控：纯通报（到点通知：`expects=ack` / `input_key=clock:…`）叫醒它
   ⇒ 仍是监控回合：同一个写工具被 `monitor_turn_restricted` 拒掉；
3. 反真空：把"按投递判"那一步摘掉（`workdemand.incoming_item_evidence` 恒回空串
   = 回到"被唤醒即监控"）⇒ 1 红（同一个场景变成监控回合、写工具被拒）；
4. 口径不折平：`expects=work` 的 `kind=delegation` 项在 `workdemand` 里算"要它干活"，
   而在 `conductor._is_incoming_board_item` 里不算"来信" —— 两个问题不许合成一个谓词。

## 零真模型

模型调用是照剧本回答的替身（`_Gate`），时钟是 `FakeClock`；不联网、不花钱。
"""
from __future__ import annotations

import json
import pathlib
from typing import Any, Callable, Sequence

import pytest

from agentflow import agent_loop as AL
from agentflow import clock as CLK
from agentflow import schema as S
from agentflow import sessions as SS
from agentflow import workdemand as WD
from agentflow.agent_loop import AgentLoop
from agentflow.conductor import Conductor, LocalBackend
from agentflow.llmseam import LlmSeam
from agentflow.store import Store
from agentflow.tools import build_registry
from _d68_board_fixture import children_clean_their_boards  # noqa: E402 - D-68 夹具助手

SID = "workdemand"
TASK = "把这两条上界定理写进论文正文（workdemand 判据夹具）"

#: 真机 `t-000560` 的正文要点（逐字取"处置写死"那一段；不是这一份判据要考的文章，
#: 只用来当"正文明确要求执行"的那一条投递）。
GUIDE = ("处置写死：做法是由你自己新建一行 documents(kind=paper)，标题写这篇论文。"
         "顺序仍是：先把两条上界定理写进 main.tex 并引到各自在册命题号 → "
         "`doc.paper_compile` 重编 → 再落这一行 documents → 最后跑 `doc.write_mapping`。"
         "回执给：新版 main.tex 的 sha256 与字节数、回执里的 tex_sha256 与 pages。")

#: 收工那一句（M 免 `notify`；本判据用停机开关收尾，用不到它）。
FINAL = json.dumps({"final": "收工", "evidence": []}, ensure_ascii=False)


class _Gate:
    """照剧本回答的替身：记 prompt，`on_call(i)` 在这次调用返回之前跑。"""

    spec = type("Spec", (), {"model": "stub", "api_key": "x"})()

    def __init__(self, replies: Sequence[str],
                 on_call: Callable[[int], None] | None = None) -> None:
        self.replies = list(replies)
        self.on_call = on_call
        self.prompts: list[str] = []

    def complete(self, prompt: str, *, scope: str = "", system: str | None = None,
                 **kw: Any) -> Any:
        index = len(self.prompts)
        self.prompts.append(prompt)
        if self.on_call is not None:
            self.on_call(index)
        text = self.replies[min(index, len(self.replies) - 1)]
        return type("Reply", (), {"ok": True, "text": text, "tokens_in": 10,
                                  "tokens_out": 10, "error_detail": "",
                                  "error_kind": ""})()


@pytest.fixture()
def real_clock():
    """判据前后都把时钟换回真时钟（`clock.use` 是进程级的，串了会污染别的判据）。"""
    CLK.reset()
    try:
        yield CLK
    finally:
        CLK.reset()


def _ws(tmp_path: pathlib.Path) -> tuple[Store, Conductor, pathlib.Path]:
    ws = tmp_path / "ws"
    st = Store(ws)
    st.init()
    cond = Conductor(st, policy=None, backend=LocalBackend({}))
    children_clean_their_boards(cond)
    return st, cond, ws


def _me(cond: Conductor) -> str:
    return cond.open_top_level_run("M", TASK)


def _child(cond: Conductor, parent: str, *, key: str) -> str:
    """一行"还在飞"的子代理 —— 监控回合存在的前提（也是"父手上并非无事可做"）。"""
    return cond._write_new_row({
        "task_id": "", "role": "D", "action": "run_once", "called_by": "M",
        "parent_task_id": parent, "depth": 2, "input_key": key,
        "status": "running", "outcome": None, "refusal_reason": None, "instance": "",
        "detail": "一个子代理", "error": None,
        "started_at": "2026-12-14T12:30:00+08:00", "ended_at": None,
        "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
    }, note="start:D.run_once")


def _deliver_guide(cond: Conductor, me: str, *, key: str, detail: str) -> str:
    """开一条沿链下发的指导（`input_key=relay@…`，`expects=ack`）——真机 t-000560 的形状。"""
    item = cond.open_item(kind="notice", role="M", expects="ack", action="notice",
                          summary=detail[:120], called_by="M", parent_task_id=me,
                          depth=2, input_key=key)
    cond.set_item_detail(item, detail)
    return item


def _run(cond: Conductor, st: Store, ws: pathlib.Path, gate: _Gate, me: str) -> Any:
    reg = build_registry(store=st, conductor=cond, workspace_root=ws).registry
    loop = AgentLoop(role="M", session_root=ws, registry=reg, conductor=cond,
                     seam=LlmSeam(role="M", session_root=ws, gateway=gate,
                                  price=(0.0, 0.0), sid=SID),
                     store=st, sid=SID, max_steps=6, workspace_root=str(ws))
    return loop.run(TASK, summoned_by="user", my_task_id=me, depth=1)


def _events(ws: pathlib.Path, kind: str) -> list[dict[str, Any]]:
    events, problems = SS.read_session(ws, sid=SID)
    assert not problems, problems
    return [e for e in events if e.get("kind") == kind]


def _second_step(run: Any) -> dict[str, Any]:
    """第 1 步（唤醒那一拍）的调用结果 —— 本判据要问"那个写工具到底执行了没有"。"""
    assert len(run.steps) >= 2, run.to_dict()
    return dict(run.steps[1].result or {})


# ============================================================ 1 正控：要它干活 ⇒ 执行回合

def test_01_a_delivery_that_asks_for_work_makes_an_execution_turn(
        tmp_path: pathlib.Path, real_clock) -> None:
    """01（正控）：`input_key=relay@…` 的执行要求落地并叫醒它 ⇒ 那一回合是执行回合。

    改前红在哪：唤醒本身就把回合判成监控回合，`clock.timer_start`（`side_effect=write_local`）
    会被 `monitor_turn_restricted` 拒掉 —— 真机上被拒的是同一族的 `fs.edit` /
    `doc.paper_compile` / `doc.build_document` / `doc.write_mapping`。
    """
    st, cond, ws = _ws(tmp_path)
    me = _me(cond)
    _child(cond, me, key="keep@1")
    fake = CLK.use(CLK.FakeClock(wall="2026-12-14T12:44:00+00:00"))
    CLK.reset_books()
    seen: dict[str, Any] = {}

    def on_call(i: int) -> None:
        if i == 0:
            seen["item"] = _deliver_guide(cond, me, key="relay@R-000028", detail=GUIDE)
            # 下一拍叫醒它（到点通知本身是纯通报；要它干活的是上面那条指导）。
            CLK.start_timer(ws, after_sec=1, reason="到点了，看一眼", task_id=me, role="M")
            fake.advance(5)
        if i == 1:
            from agentflow import stopctl
            stopctl.request_stop(ws, reason="判据：唤醒那一拍看完了")

    gate = _Gate([json.dumps({"tool": "clock.now", "args": {}}, ensure_ascii=False),
                  json.dumps({"tool": "clock.timer_start",
                              "args": {"after_sec": 600, "reason": "判据：执行回合里的写"}},
                             ensure_ascii=False),
                  FINAL], on_call=on_call)
    run = _run(cond, st, ws, gate, me)
    assert run.stop_reason == "stop_file", run.to_dict()
    # ① 那一回合不是监控回合。
    assert int(getattr(run, "monitor_turns", 0)) == 0, run.to_dict()
    assert int(getattr(run, "wakes", 0)) >= 1, ("唤醒没被消费，这一条就没有对象", run.to_dict())
    # ② 写工具真的执行了（"能做成一件事"，不是"没被拒"而已）。
    result = _second_step(run)
    assert not result.get("refused"), result
    data = dict(result.get("data") or {})
    assert str(data.get("timer_id") or "").startswith("tm-"), result
    # ③ 读数里留下"为什么这一回合没收窄"。
    assert any("执行回合" in n and "出口不收窄" in n for n in run.notes), run.notes
    # ④ 会话里没有任何一条 monitor_turn_restricted。
    refused = [e for e in _events(ws, "agent_step_call")
               if str(e.get("reason") or "") == "monitor_turn_restricted"]
    assert not refused, refused


# ============================================================ 2 负控：纯通报仍收窄

def test_02_a_pure_clock_notice_still_makes_a_monitor_turn(
        tmp_path: pathlib.Path, real_clock) -> None:
    """02（负控）：只有到点通知（`expects=ack` / `input_key=clock:…`）⇒ 仍是监控回合。

    这一条守的是 D-53 的业主口径（监控回合不许拿来开研究方向）：纯通报叫醒的那一回合，
    写工具必须照旧被框架拒。
    """
    st, cond, ws = _ws(tmp_path)
    me = _me(cond)
    _child(cond, me, key="keep@2")
    fake = CLK.use(CLK.FakeClock(wall="2026-12-14T12:00:00+00:00"))
    CLK.reset_books()

    def on_call(i: int) -> None:
        if i == 0:
            CLK.start_timer(ws, after_sec=1, reason="到点了，看一眼", task_id=me, role="M")
            fake.advance(5)
        if i == 1:
            from agentflow import stopctl
            stopctl.request_stop(ws, reason="判据：被拒那一拍看完了")

    gate = _Gate([json.dumps({"tool": "clock.now", "args": {}}, ensure_ascii=False),
                  json.dumps({"tool": "clock.timer_start",
                              "args": {"after_sec": 600, "reason": "判据：监控回合里的写"}},
                             ensure_ascii=False),
                  FINAL], on_call=on_call)
    run = _run(cond, st, ws, gate, me)
    assert run.stop_reason == "stop_file", run.to_dict()
    assert int(getattr(run, "monitor_turns", 0)) == 1, run.to_dict()
    result = _second_step(run)
    assert result.get("refused") == "monitor_turn_restricted", result
    assert "conductor.watch" in str(result.get("error") or ""), result
    # 提示词里那一段仍在（改前的文字一个字没动）。
    assert "本回合是监控回合" in gate.prompts[1], gate.prompts[1][-1200:]


# ============================================================ 3 反真空

def test_03_removing_the_delivery_judgement_turns_01_red(
        tmp_path: pathlib.Path, real_clock,
        monkeypatch: pytest.MonkeyPatch) -> None:
    """03（反真空）：把"按投递判"摘掉（回到"被唤醒即监控"）⇒ 01 必红。

    摘法是 `workdemand.incoming_item_evidence` 恒回空串：那正是改前"只看有没有唤醒"
    那一档。此时同一个场景必须变成监控回合、写工具必须被拒 —— 若它仍然绿，
    说明 01 不是靠这一格判的。
    """
    monkeypatch.setattr(WD, "incoming_item_evidence", lambda row: "")
    st, cond, ws = _ws(tmp_path)
    me = _me(cond)
    _child(cond, me, key="keep@3")
    fake = CLK.use(CLK.FakeClock(wall="2026-12-14T12:44:00+00:00"))
    CLK.reset_books()

    def on_call(i: int) -> None:
        if i == 0:
            _deliver_guide(cond, me, key="relay@R-000028", detail=GUIDE)
            CLK.start_timer(ws, after_sec=1, reason="到点了，看一眼", task_id=me, role="M")
            fake.advance(5)
        if i == 1:
            from agentflow import stopctl
            stopctl.request_stop(ws, reason="判据：改前那一档看完了")

    gate = _Gate([json.dumps({"tool": "clock.now", "args": {}}, ensure_ascii=False),
                  json.dumps({"tool": "clock.timer_start",
                              "args": {"after_sec": 600, "reason": "判据：改前那一档"}},
                             ensure_ascii=False),
                  FINAL], on_call=on_call)
    run = _run(cond, st, ws, gate, me)
    assert int(getattr(run, "monitor_turns", 0)) == 1, (
        "把按投递判摘掉之后仍然是执行回合 ⇒ 01 不是靠那一格判的", run.to_dict())
    assert _second_step(run).get("refused") == "monitor_turn_restricted", _second_step(run)


# ============================================================ 4 口径：两件事不许折平

def test_04_work_expect_evidence_and_the_inbox_predicate_are_two_questions() -> None:
    """04：`expects=work` 的 delegation 在 `workdemand` 里是"要它干活"，在来信判据里不是。

    为什么必须钉这一条：把两者折成一个谓词，要么让兜底表开始为"派活"敲铃（多叫一轮），
    要么让派活落地的那一回合仍然被收窄（本缺陷）。两件事都真实存在，所以两份谓词共存。
    """
    row = {"task_id": "t-000900", "kind": "delegation", "expects": "work",
           "input_key": "post_task@x", "item_state": "queued"}
    assert WD.incoming_item_evidence(row) == "expects=work"
    assert WD.is_work_demand_item(row) is True
    from agentflow.conductor import _is_incoming_board_item
    assert _is_incoming_board_item(row) is False, (
        "来信判据认了 delegation/work ⇒ 兜底表会为派活敲铃（那是另一条行为）")


def test_05_the_expect_vocabulary_is_the_schema_one() -> None:
    """05：`workdemand.WORK_EXPECT` 必须是 `schema.ITEM_EXPECTS` 里的那一档。"""
    assert WD.WORK_EXPECT in S.ITEM_EXPECTS, (WD.WORK_EXPECT, S.ITEM_EXPECTS)


# ============================================================ 6 新鲜度与三态

def _verdict(**kw: Any) -> dict[str, Any]:
    base = {"wakes": [{"wake_id": "wk-000300", "reason": "收件箱里有未读的来信",
                       "triggered_by": "inbox", "timer_id": "tm-000469"}],
            "monitor_of": "", "rows": (), "items": (), "step": 19}
    base.update(kw)
    return WD.monitor_turn_verdict(**base)


def test_06_only_fresh_deliveries_count() -> None:
    """06：板上旧义务不算"这一拍投给我的"（否则每一次轮查都会被掀成执行回合）。"""
    old = {"task_id": "t-000324", "kind": "notice", "expects": "work",
           "input_key": "handover@x", "seen_step": 3}
    got = _verdict(rows=[old], step=19)
    assert got["woke"] is True and got["monitor"] is True, got
    fresh = dict(old, seen_step=18)
    got = _verdict(rows=[fresh], step=19)
    assert got["monitor"] is False and got["demand_ids"] == ["t-000324"], got


def test_07_an_unreadable_board_falls_back_to_the_monitor_turn() -> None:
    """07（三态）：板上未消项读不成 ⇒ 回到改前那一档（监控回合），并把 checked 报成假。"""
    got = _verdict(rows=(), rows_checked=False)
    assert got["monitor"] is True, got
    assert got["checked"] is False, got


def test_08_no_wake_is_never_a_monitor_turn() -> None:
    """08：没有唤醒、也没有 `monitor_of` ⇒ 普通回合（改前行为一个字不变）。"""
    got = WD.monitor_turn_verdict()
    assert got["woke"] is False and got["monitor"] is False, got


def test_09_a_relay_guide_alone_is_enough_even_with_expects_ack() -> None:
    """09：真机 t-000560 的形状（`expects=ack` + `relay@`）也必须判成"要它干活"。"""
    row = {"task_id": "t-000560", "kind": "notice", "expects": "ack",
           "input_key": "relay@R-000028", "seen_step": 18, "item_state": "seen"}
    got = _verdict(rows=[row], items=[], step=19)
    assert got["monitor"] is False, got
    assert "relay@" in got["demand"], got
