# -*- coding: utf-8 -*-
"""判据：「送达收据 / 自报回声」不许起一趟消费跑（2026-11-25 真机 `projects/web-mini-3`）。

## 现场（会话 `2026-11-25y`，读数都在 `agentflow/temp/inboxnorun/REPORT.md`）

同一秒里两条 `agent_run_start` / 两条 `agent_run_end`：

```text
11:53:54 agent_run_start M t-000001 task="证明：若有限群 G 的阶为 p^2…"
11:59:46 agent_run_start M t-000001 summoned_by=user
         task="M：这一趟「没有点动作、也没写清是什么活」（…）"
11:59:46 agent_run_end   final=…第 5 步之后收工…      ← 真那一趟
11:59:46 agent_run_end   final=…第 0 步之后收工…      ← 假交付：0 步
```

根因（`data/events.jsonl` 可复算）：seq=532 `finish:cancelled`（另一路把这个号收成终态）
⇒ seq=559 `item:notice` t-000034（`AgentLoop._emit_settlement` 落的"已收工"通报，挂在自己名下）
⇒ seq=561 那一条 `resume:notice:t-000034`（`Conductor._ensure_consumer` ⑥：终态未销号 ⇒
`resume_runner`）⇒ 同号起第二趟，而 `resume_dispatched` 传给后端的 `task` 是空串
⇒ `_task_text` 只能填「没有点动作、也没写清是什么活」⇒ 被停机开关在第 0 步收工
⇒ 页面上第二条同名交付。

所以判据钉两件事，且两头都要能判：

1. 正控（a）：M 在跑时投一条用户插话 ⇒ `agent_run_start` / `agent_run_end` 零新增，
   收件箱那一条照样在、`inbox_state=delivered`；
2. 反真空（b）：把修复摘掉（`_wake_refusal` 打桩成旧行为）⇒ 同一场景必须出现第二趟，
   且它的 `final` 就是「第 0 步之后收工」；
3. 保留档（c）：给一个闲着的收件人开一条真要它办的板项（同伴留言 / 计时器到点）
   ⇒ 仍然会起一趟（没把"静默的唤醒"那条路掐死）；
4. 零假交付（d）：`agent_run_end` 里不许有「第 0 步之后收工」这一档（或该趟不许落 run_end）。

## 为什么不拿裸 `sleep` 造先后（AGENTS.md R5）

"零新增"是一个否定断言：只能给后台线程一个真过线的窗口，再用忙等读盘。
`_quiet_window` 就是那个窗口（`time.perf_counter()` 到点为止，期间反复读会话），
不是 `sleep(0.05)` 猜一下。
"""
from __future__ import annotations

import json
import pathlib
import time
from typing import Any

from agentflow import schema as S
from agentflow import sessions as SS
from agentflow import stopctl
from agentflow.agent_loop import LlmBackend, run_role, send_interjection
from agentflow.conductor import Conductor, LocalBackend
from agentflow.llmseam import LlmSeam
from agentflow.secretary import Secretary
from agentflow.store import Store
from agentflow.tools import build_registry

SID = "nr-2026-11-25"


# ---------------------------------------------------------------- 替身与夹具


class _Scripted:
    """模型替身：按顺序吐三条答复（两条工具 + 一句 final）。"""

    spec = type("Spec", (), {"model": "scripted", "api_key": "fake"})()

    def __init__(self, replies: list[dict[str, Any]]) -> None:
        self.replies = replies
        self.prompts: list[str] = []

    def complete(self, prompt: str, *, scope: str = "", system: str | None = None,
                 **kw: Any) -> Any:
        self.prompts.append(prompt)
        got = self.replies[min(len(self.prompts) - 1, len(self.replies) - 1)]
        return type("Reply", (), {"ok": True, "text": json.dumps(got, ensure_ascii=False),
                                  "tokens_in": 10, "tokens_out": 10,
                                  "error_detail": "", "error_kind": ""})()


class _Loop:
    """角色循环替身（同 `test_a_message_wakes_the_silent_agent._Loop`）：被叫起来就把
    收件箱里那几条读掉，然后回一个终态 payload。"""

    def __init__(self) -> None:
        self.cond: Conductor | None = None
        self.calls: list[dict[str, Any]] = []
        self.drained: list[str] = []

    def call(self, role, action, params, *, token=None, instance="", task_id=""):
        self.calls.append({"role": role, "action": action, "task_id": task_id})
        assert self.cond is not None
        try:
            items = [str(x.get("task_id") or "") for x in self.cond.open_items_of(task_id)
                     if str(x.get("item_state") or "") == "queued"]
        except Exception:  # noqa: BLE001 —— 读不到就当没读（与既有替身同形）
            items = []
        for item_id in items:
            try:
                self.cond.mark_item_seen(item_id, by_task_id=task_id, step=1)
                self.cond.close_item(item_id, close="acked", by_task_id=task_id)
                self.drained.append(item_id)
            except Exception:  # noqa: BLE001
                pass
        return {"status": "done", "outcome": "ok", "detail": "被一条来信叫起来，读掉了收件箱里那几条",
                "payload": None, "artifacts": [], "tokens": 0, "usd": 0.0}


def _events(ws: pathlib.Path) -> list[dict[str, Any]]:
    got, _bad = SS.read_session(ws, sid=SID)
    return got


def _run_starts(ws: pathlib.Path) -> list[dict[str, Any]]:
    return [e for e in _events(ws) if str(e.get("kind") or "") == "agent_run_start"]


def _run_ends(ws: pathlib.Path) -> list[dict[str, Any]]:
    return [e for e in _events(ws) if str(e.get("kind") or "") == "agent_run_end"]


def _quiet_window(ws: pathlib.Path, *, seconds: float = 1.5) -> None:
    """忙等到真的过线（R5）：期间反复读盘，若多出第二趟就提前返回（由调用方判红）。"""
    deadline = time.perf_counter() + float(seconds)
    base = len(_run_ends(ws))
    while time.perf_counter() < deadline:
        if len(_run_ends(ws)) > base:
            return


def _wait_until(pred, *, seconds: float = 10.0) -> bool:
    """等一件事发生（只用于"它该起来"那一侧；否定断言走 `_quiet_window`）。"""
    deadline = time.perf_counter() + float(seconds)
    while time.perf_counter() < deadline:
        if pred():
            return True
    return False


def _world(tmp_path: pathlib.Path) -> dict[str, Any]:
    """一个 M 顶趟的世界：真循环 + 真 `_ensure_consumer` + 真 `resume_dispatched`。"""
    ws = tmp_path / "ws"
    (ws / "data").mkdir(parents=True, exist_ok=True)
    st = Store(ws)
    st.init()
    gw = _Scripted([
        {"tool": "table.list", "args": {"table": "tasks"}, "why": "先看一眼"},
        {"tool": "table.list", "args": {"table": "documents"}, "why": "再看一眼"},
        {"final": "收工：这一趟只做了两件读的事"},
    ])
    backend = LlmBackend(inner=LocalBackend({}), loops={}, session_root=ws,
                         seam_factory=lambda r: LlmSeam(role=r, session_root=ws, gateway=gw,
                                                        price=(0.0, 0.0), sid=SID),
                         max_steps=6, store=st, sid=SID)
    cond = Conductor(st, backend=backend)
    backend.conductor = cond
    # 生产装配就是这么接的（`host.wired_conductor` / `host.run_agent` 两处）：
    cond.resume_runner = cond.resume_dispatched
    reg = build_registry(store=st, conductor=cond, workspace_root=str(ws)).registry
    backend.registry = reg
    return {"ws": ws, "st": st, "cond": cond, "backend": backend, "reg": reg,
            "gw": gw, "seen": {}, "run": None}


def _drive(world: dict[str, Any]) -> dict[str, Any]:
    """照真机那一趟的形状驱动：① 在跑时投插话；② 收尾前这个号已被另一路收成终态。

    ② 为什么要这么造（而不是等它自然发生）：`_emit_settlement` 跑在 `loop.run()` 的收尾里，
    而顶趟那一行是由 `run_role` 在 `loop.run()` 返回之后才收的 —— 顺序天然错开。
    真机上把它收成终态的是另一个进程的 `Conductor.dispose`
    （`conductor.py`：`detail=f"{text}（dispose 时该任务仍在 {row.get('status')}，结果未知）"`，
    盘上 seq=532）。夹具用同一个写口（`Conductor.finish`）落同一行、同一句 detail。
    """
    ws, cond, gw = world["ws"], world["cond"], world["gw"]
    seen: dict[str, Any] = {}

    def on_call(n: int) -> None:
        if n == 1:
            iid, problem = send_interjection(ws, sender="用户", subject="派活",
                                             body="改做另一件事：先把台账里的活派下去。",
                                             sid=SID)
            seen["iid"] = iid
            seen["problem"] = problem
            out = [e for e in _events(ws) if str(e.get("kind") or "") == "agent_interjection"]
            seen["inbox_state"] = str(out[-1].get("inbox_state")) if out else ""
            seen["runs_at_interjection"] = len(_run_starts(ws))
            receipt = [r for r in world["st"].rows("tasks")
                       if str(r.get("kind") or "") == "message"]
            seen["receipt"] = receipt[-1] if receipt else {}
            # 投递那一刻的读数（`last_consumer_reading` 会被后面那声回声覆盖）
            seen["reading"] = dict(getattr(cond, "last_consumer_reading", {}) or {})
        if n == 2:
            # 真机那一笔：停机开关落下（`conductor.stop` 的 public 部分）+ 另一路收行
            stopctl.request_stop(ws, reason="user", by="M")
            row = next(r for r in world["st"].rows("tasks")
                       if str(r.get("role") or "") == S.CONDUCTOR_ROLE)
            seen["top"] = str(row.get("task_id") or "")
            got = S.child_ending(stop_code="dispose")
            cond.finish(seen["top"], status=got["status"], outcome=got["outcome"],
                        detail="优雅停止（主控 M）（dispose 时该任务仍在 running，结果未知）")
            seen["terminal_status"] = str(got["status"])

    original = gw.complete

    def wrapped(prompt, **kw):
        on_call(len(gw.prompts) + 1)
        return original(prompt, **kw)

    gw.complete = wrapped  # type: ignore[assignment]
    world["run"] = run_role(
        "M", "顶趟：证明 p^2 阶群可交换", store=world["st"], registry=world["reg"],
        conductor=cond, seam=LlmSeam(role="M", session_root=ws, gateway=gw,
                                     price=(0.0, 0.0), sid=SID),
        session_root=ws, workspace_root=str(ws), sid=SID, max_steps=6, from_env=False)
    world["seen"] = seen
    return seen


# ============================================================ (a) 正控：零新增


def test_a_an_interjection_while_m_runs_adds_no_run(tmp_path):
    """正控：M 在跑时投一条用户插话 ⇒ 会话里 `agent_run_start`/`agent_run_end` 零新增，
    收件箱那一条照样在、`inbox_state=delivered`。

    这一条的"零新增"是一个否定断言 ⇒ 用 `_quiet_window` 忙等到真过线（R5），
    不是 `sleep` 一下就当"没发生"。
    """
    world = _world(tmp_path)
    seen = _drive(world)
    ws = world["ws"]
    assert seen.get("problem") == "", seen
    assert seen.get("inbox_state") == "delivered", seen
    # 起跑之前那一刻恰好一趟在跑，投递之后也没多出第二趟
    assert seen.get("runs_at_interjection") == 1, seen
    _quiet_window(ws)            # 给后台线程一个真过线的窗口
    starts, ends = _run_starts(ws), _run_ends(ws)
    assert len(starts) == 1, [e.get("task") for e in starts]
    assert len(ends) == 1, [e.get("final") for e in ends]
    # 收件箱那一条照样在（它是送达收据，不是要被"跑掉"的活）
    receipt = seen.get("receipt") or {}
    assert str(receipt.get("input_key") or "").startswith("message@用户:"), receipt
    assert str(receipt.get("called_by") or "") == "用户", receipt
    assert str(receipt.get("parent_task_id") or "") == str(seen.get("top") or ""), receipt
    still = [r for r in world["st"].rows("tasks")
             if str(r.get("task_id") or "") == str(receipt.get("task_id") or "")]
    assert still, "收件箱那一条被跑没了（它该留在板上等收件人自己 ack）"
    # 它自己收工那声回声（`_emit_settlement` 落的通报）：不算来信、不叫醒自己
    last = dict(getattr(world["cond"], "last_consumer_reading", {}) or {})
    assert last.get("attempted") is False, last
    assert last.get("started") is False, last
    assert "回声" in str(last.get("reason") or ""), last


def test_a2_a_receipt_cannot_wake_even_a_finished_recipient(tmp_path):
    """同一格的另一半（收件人不在跑时）：送达收据仍然不是来信。

    为什么单列一条：`_deliver_interjection_to_inbox` 只投给正在跑的主控，所以"投递那一刻
    它一定在跑"是调用方的不变式；而 `open_item` 与 `_ensure_consumer` 是两次读台账，
    中间可能被另一路收成终态（真机就是 `Conductor.dispose` 在另一个进程里收的）。
    那一刻判定会落到 ⑥「终态未销号 ⇒ 该跑起来」—— 这条判据钉的就是"不许"。
    """
    ws = tmp_path / "ws"
    st = Store(ws)
    st.init()
    cond = Conductor(st, policy=None, backend=LocalBackend({}))
    top = str(cond.open_top_level_run("M", "顶趟这一趟"))
    calls: list[str] = []
    cond.resume_runner = lambda tid, **kw: calls.append(tid)
    # 收件人已经收工（终态、未销号）—— 正是⑥那一档
    cond.finish(top, status="cancelled", outcome="cancelled", detail="另一路收的行")
    item = cond.open_item(kind="message", role="M", expects="ack", action="message",
                          summary="用户插话 i-000001：派活", called_by="用户",
                          parent_task_id=top, depth=1,
                          input_key=f"message@用户:i-000001->{top}")
    got = dict(getattr(cond, "last_consumer_reading", {}) or {})
    assert got.get("attempted") is False, got
    assert got.get("started") is False, got
    assert "送达收据" in str(got.get("reason") or ""), got
    assert calls == [], f"送达收据把收件人叫起来了：{calls}"
    assert str(getattr(cond, "last_consumer_reading", {}).get("item_id") or "") == item


# ============================================================ (b) 反真空：摘掉修复 ⇒ 红


def test_b_without_the_fix_the_same_scenario_starts_a_second_run(tmp_path, monkeypatch):
    """反真空：把判定摘掉（打桩回旧行为）⇒ (a) 的那几条必须红。

    摘的方式就是"这个谓词永远说'该叫'"：`_wake_refusal` 返回空串 = 修复前那一版
    `_ensure_consumer`（④ 之后直接进 ⑤/⑥）。同一个夹具、同一段驱动，只差这一格。

    ## 为什么还要摘另外两道（D1 之后补的，2026-12-10）

    改后拦"同一号第二趟"的不止 ④' 一道：`resume_dispatched` 的 ⑤'
    （`Conductor.resume_refusal`：终态顶趟 + 同角色已有顶趟在跑）与循环入口的
    同号并发闸（`agent_loop.open_run_of_task`）各自也会把这一趟挡在门外。
    本夹具的现场是"第一趟还在跑、行已被另一路收成终态"—— 正是同号并发，
    只摘 ④' 已经复现不出改前那一版。反真空要的是"回到改前"，所以三道一起摘；
    只摘一道的读数（第二趟起不来）留给专门的 D1 判据去钉。
    """
    from agentflow import agent_loop as AL

    monkeypatch.setattr(Conductor, "_wake_refusal", lambda self, **kw: "")
    monkeypatch.setattr(Conductor, "resume_refusal",
                        lambda self, task_id, row=None: {"checked": True, "refused": False,
                                                         "code": "", "reason": "",
                                                         "task_id": str(task_id),
                                                         "conflict_task_id": ""})
    monkeypatch.setattr(AL, "open_run_of_task",
                        lambda *a, **kw: {"checked": True, "open": False, "task_id": "",
                                          "role": "", "since": "", "reason": ""})
    world = _world(tmp_path)
    _drive(world)
    ws = world["ws"]
    assert _wait_until(lambda: len(_run_ends(ws)) >= 2), "旧行为下第二趟没起来（反真空失效）"
    starts, ends = _run_starts(ws), _run_ends(ws)
    assert len(starts) == 2, [e.get("task") for e in starts]
    assert len(ends) == 2, [e.get("final") for e in ends]
    fake = starts[-1]
    # 第二趟就是那条"没有点动作"的同号空跑（`resume_dispatched` 传的 `task` 是空串）
    assert str(fake.get("summoned_by") or "") == "user", fake
    assert "没有点动作、也没写清是什么活" in str(fake.get("task") or ""), fake
    assert str(fake.get("task_id") or "") == str(starts[0].get("task_id") or ""), starts
    # 而它的交付就是假交付：0 步（两条 run_end 的先后不判 —— 它俩是两条线程写的）
    zero = [e for e in ends if int(e.get("steps") or 0) == 0]
    assert len(zero) == 1, [(e.get("steps"), str(e.get("final"))[:40]) for e in ends]
    assert "第 0 步之后收工" in str(zero[0].get("final") or ""), zero[0]
    real = [e for e in ends if int(e.get("steps") or 0) >= 1]
    assert len(real) == 1, [(e.get("steps"), str(e.get("final"))[:40]) for e in ends]


# ============================================================ (c) 保留档：该叫的照样叫


def _idle_world(tmp_path: pathlib.Path) -> tuple[Conductor, str, str, _Loop]:
    """一个闲着的收件人（D，已终态）+ 真 `resume_dispatched` + 循环替身。"""
    ws = tmp_path / "ws"
    st = Store(ws)
    st.init()
    be = _Loop()
    cond = Conductor(st, policy=None, backend=be)
    be.cond = cond
    cond.secretary = Secretary("M", root=ws, store=st)
    cond.roster_sink = cond.secretary
    parent = str(cond.open_top_level_run("M", "顶趟这一趟"))
    child = cond._write_new_row({
        "task_id": "", "role": "D", "action": "", "called_by": "M",
        "parent_task_id": parent, "depth": 2, "input_key": "@x", "status": "done",
        "outcome": "ok", "refusal_reason": None, "instance": "route-center",
        "detail": "研究包已交回", "error": None,
        "started_at": "2026-11-25T11:00:00+08:00", "ended_at": "2026-11-25T11:10:00+08:00",
        "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": ["conductor:admitted"],
    }, note="probe:child")
    cond.resume_runner = cond.resume_dispatched
    return cond, parent, str(child), be


def test_c_a_real_board_item_still_wakes_an_idle_recipient(tmp_path):
    """保留档（反-误杀）：闲着的收件人名下真有该办的东西 ⇒ 仍然会起一趟。

    两条正是真机 11:58:19/11:58:20 叫醒 D/F 的那两种形状（`resume:notice:t-000019` 等）：
    ① 同伴的一条留言（`_deliver_to_instance` 的形状：`called_by=<发信角色>`、
       `input_key="message@<角色>:<发件号>-><收件号>"`）；
    ② 计时器到点（`clock:<timer_id>`、`called_by="clock"`）。
    修复只收"用户插话收据 / 自己那声回声"，这两条一个字都不该动。
    """
    cond, parent, child, be = _idle_world(tmp_path)
    first = cond.open_item(kind="message", role="D", expects="ack", action="message",
                          summary="把这一节的证明补完", called_by="M",
                          parent_task_id=child, depth=3,
                          input_key=f"message@M:{parent}->{child}")
    got = dict(getattr(cond, "last_consumer_reading", {}) or {})
    assert got.get("started") is True, (got, first)
    assert _wait_until(lambda: be.calls == [{"role": "D", "action": "",
                                             "task_id": child}]), be.calls
    assert _wait_until(lambda: first in be.drained), (first, be.drained)
    # 第二趟要等第一趟真的跑完（后台线程把终态写回去）—— 否则它读到 running，
    # 那是 ⑤「还在跑」在挡，不是保留档那条路在不在。等"行回到终态"，不是 sleep。
    assert _wait_until(lambda: str((cond._task(child) or {}).get("status") or "") != "running"), \
        cond._task(child)

    second = cond.open_item(kind="notice", role="D", expects="ack", action="notice",
                           summary="时间到：把搜索结果交回来", called_by="clock",
                           parent_task_id=child, depth=3, input_key="clock:tm-000001")
    got2 = dict(getattr(cond, "last_consumer_reading", {}) or {})
    assert got2.get("started") is True, (got2, second)
    assert _wait_until(lambda: len(be.calls) == 2), be.calls
    assert _wait_until(lambda: second in be.drained), (second, be.drained)


# ============================================================ (d) 零假交付


def test_d_no_zero_step_delivery_in_the_session(tmp_path):
    """零假交付：`agent_run_end` 里不许出现「第 0 步之后收工」（或那一趟不许落 run_end）。

    真机上第二条 `agent_run_end` 的 `final` 就是「…第 0 步之后收工…」——
    页面上它长得像一次交付，实际一步没干。反真空在 (b)：摘掉修复之后这一条必须红。
    """
    world = _world(tmp_path)
    _drive(world)
    ws = world["ws"]
    _quiet_window(ws)
    ends = _run_ends(ws)
    assert ends, "这一趟连 run_end 都没有（判不了）"
    for e in ends:
        final = str(e.get("final") or "")
        assert "第 0 步之后收工" not in final, e
        assert int(e.get("steps") or 0) >= 1, e
