# -*- coding: utf-8 -*-
"""判据（D1）：过期计时器不许复活已终态的顶趟；同号不许并发；登记槽按台账号分开。

## 现场（2026-12-10 真机 `projects/my-research-2`，取证 `temp/two-m-unrostered/REPORT.md`）

`t-000001`（15:52:10 起的 M 顶趟）16:03:03 以 `done` 收工；它在 16:00:19 挂下的轮查
计时器 `tm-000007`（due 16:20:19）没随收工消失。19:37:50 新顶趟 `t-000008` 的第一步
泵时钟，把这条过期计时器推响 ⇒ 板项按 `timer.task_id` 落在 `t-000001` 名下
⇒ `_ensure_consumer` ⑥ → `resume_dispatched` 把已终态的行翻回 `running`、起第二趟
循环（题面是空动作渲染出来的兜底句）⇒ 同一号两次 `agent_run_start` / 两次 `task_end`，
台账只有一行（`started_at` 还是第一趟的、`tokens` 两趟相加）。

## 五条判据（成对）

1. `test_a_*`（正控，要修的那一条）：过期计时器指向已终态顶趟 ⇒ 不复活、
   无新 `agent_run_start`、计时器以 `target_closed` 收口、不开板项；
2. `test_b1_*`（正控）：收件人还在跑 ⇒ 到点项照常落板（不叫醒、不动行）；
   `test_b2_*`（正控）：终态顶趟、同角色没有别的顶趟在跑 ⇒ 合法唤醒照样起一趟
   （2026-10-29 业主「它的号还在就一直用」没被这道闸掐死）；
3. `test_c_*`（反真空）：把 `Conductor.resume_refusal` 摘掉（永远说"不拒"）⇒ ① 的
   场景里第二趟必须起来（同一夹具，只差这一格）；
4. `test_d_*`（正控）：同一个号上已有一趟没收口 ⇒ 第二次 `agent_run_start` 被拒并留痕；
5. `test_e_*`（正控 + 反真空）：两个循环各登记各的 pid 槽，先收工的那个不删另一个；
   摘掉键改动（不给 `task_id`）⇒ 两条路径逐字相同（旧行为当场复现）。

时间先后不用裸 `sleep`（AGENTS.md R5）：到点由假时钟换挡 + `fire_due(workspace)` 造，
"该起来"那一侧用忙等读盘。
"""
from __future__ import annotations

import os
import pathlib
import time
from typing import Any

import pytest

from agentflow import clock as CLK
from agentflow import sessions as SS
from agentflow import stopctl
from agentflow import schema as S
from agentflow.agent_loop import LlmBackend, open_run_of_task
from agentflow.conductor import Conductor, LocalBackend
from agentflow.llmseam import LlmSeam
from agentflow.store import Store
from agentflow.tools import build_registry

SID = "d1-2026-12-10"
#: 起跑那一刻与到点那一刻（照现场的 UTC+08 书写；假时钟只认绝对时刻）。
T0 = "2026-12-10T15:52:10+08:00"
T_LATE = "2026-12-10T19:37:50+08:00"


# ---------------------------------------------------------------- 替身与夹具


class _Scripted:
    """模型替身：永远回一句收工（判据只看"起没起一趟"，不看它干了什么）。"""

    spec = type("Spec", (), {"model": "scripted", "api_key": "fake"})()

    def __init__(self) -> None:
        self.prompts: list[str] = []

    def complete(self, prompt: str, *, scope: str = "", system: str | None = None,
                 **kw: Any) -> Any:
        self.prompts.append(prompt)
        return type("Reply", (), {
            "ok": True, "text": '{"final": "收工（判据替身）"}',
            "tokens_in": 1, "tokens_out": 1, "error_detail": "", "error_kind": ""})()


class _Recorder:
    """把"执行侧被叫起来了吗"记下来，再原样交给真后端（真循环会写 run_start）。"""

    def __init__(self, inner: Any) -> None:
        self.inner = inner
        self.calls: list[dict[str, Any]] = []

    def call(self, role, action, params, *, token=None, instance="", task_id=""):
        self.calls.append({"role": role, "action": action, "task_id": task_id})
        return self.inner.call(role, action, params, token=token, instance=instance,
                               task_id=task_id)

    def known_roles(self) -> list[str]:
        return self.inner.known_roles()


def _ws(tmp_path: pathlib.Path) -> dict[str, Any]:
    """一个 M 顶趟的世界：真循环 + 真 `_ensure_consumer` + 真 `resume_dispatched`。"""
    ws = tmp_path / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    st = Store(ws)
    st.init()
    gw = _Scripted()
    backend = LlmBackend(inner=LocalBackend({}), loops={}, session_root=ws,
                         seam_factory=lambda r: LlmSeam(role=r, session_root=ws, gateway=gw,
                                                        price=(0.0, 0.0), sid=SID),
                         max_steps=3, store=st, sid=SID)
    cond = Conductor(st, backend=backend)
    backend.conductor = cond
    cond.resume_runner = cond.resume_dispatched
    reg = build_registry(store=st, conductor=cond, workspace_root=str(ws)).registry
    backend.registry = reg
    # 执行侧那一笔要看得见：`resume_dispatched` 读的是 `cond.backend`。
    rec = _Recorder(backend)
    cond.backend = rec
    return {"ws": ws, "st": st, "cond": cond, "backend": backend, "gw": gw,
            "recorder": rec}


def _events(ws: pathlib.Path) -> list[dict[str, Any]]:
    got, _bad = SS.read_session(ws, sid=SID)
    return got


def _starts_of(ws: pathlib.Path, task_id: str) -> list[dict[str, Any]]:
    return [e for e in _events(ws) if str(e.get("kind") or "") == "agent_run_start"
            and str(e.get("task_id") or "") == task_id]


def _wait_until(pred, *, seconds: float = 20.0) -> bool:
    """忙等到真的发生（R5：不拿 `sleep(小数字)` 当"会准时发生"）。"""
    deadline = time.perf_counter() + float(seconds)
    while time.perf_counter() < deadline:
        if pred():
            return True
    return False


def _clock_board_rows(st: Store, timer_id: str) -> list[dict[str, Any]]:
    return [dict(r) for r in st.rows("tasks")
            if str(r.get("input_key") or "") == f"clock:{timer_id}"]


def _two_top_runs(world: dict[str, Any]) -> tuple[str, str, Any]:
    """照现场造两行：t1 已收工（15:52 起、16:03 done）、t2 在跑（19:37 起）。"""
    cond = world["cond"]
    t1 = str(cond.open_top_level_run("M", "顶趟一：派 B 一次", input_key="top:M:af9aedad"))
    cond.finish(t1, status="done", outcome="ok", detail="第一趟收工（判据夹具）")
    # 过期计时器：起 t1 那一趟里挂下的轮查（due = 起表后 20 分钟）
    fake = CLK.use(CLK.FakeClock(wall=T0, monotonic=1000.0))
    timer = CLK.start_timer(world["ws"], reason="轮查", after_sec=1200,
                            task_id=t1, role="M")
    t2 = str(cond.open_top_level_run("M", "顶趟二：在既有成果上继续", input_key="top:M:b2a29687"))
    # 时钟被拨到 19:37:50：计时器过期 3 小时 17 分（正是现场那条）
    CLK.use(CLK.FakeClock(wall=T_LATE, monotonic=99999.0))
    return t1, t2, timer


# ============================================================ ① 正控：不复活


def test_a_an_expired_timer_does_not_resurrect_a_finished_top_run(
        tmp_path: pathlib.Path) -> None:
    """① 过期计时器指向已终态顶趟 ⇒ 不复活、无新 run_start、计时器 target_closed。"""
    world = _ws(tmp_path)
    st, ws, cond = world["st"], world["ws"], world["cond"]
    try:
        t1, t2, timer = _two_top_runs(world)
        before = dict(cond._task(t1) or {})
        assert str(before.get("status")) == "done", before
        # 到点：现场是 t2 的第一步泵响的；这里等价地由工作区泵一次
        fired = CLK.fire_due(ws)
        # 计时器收口：fired，且"为什么"记的是目标已收口（不是 deadline）
        book = CLK.book(ws)
        got = book.get(timer.timer_id)
        assert got is not None, "计时器不见了"
        assert str(got.state) == "fired", got.state
        assert str(got.triggered_by) == "target_closed", got.triggered_by
        assert "target_closed" in str(got.note or ""), got.note
        assert [e["timer_id"] for e in fired.get("fired") or []] == [timer.timer_id], fired
        # 不复活：行一格都没动（status / ended_at / outcome 三格是"这一趟的终态"）
        after = dict(cond._task(t1) or {})
        assert str(after.get("status")) == "done", after
        assert str(after.get("ended_at")) == str(before.get("ended_at")), (after, before)
        assert after.get("outcome") == before.get("outcome"), (after, before)
        assert str(after.get("started_at")) == str(before.get("started_at")), (after, before)
        # 无新 agent_run_start、执行侧没被叫
        assert _starts_of(ws, t1) == [], _starts_of(ws, t1)
        assert world["recorder"].calls == [], world["recorder"].calls
        # 不投件：没有 `clock:<timer_id>` 的板项（开了也永远没人读）
        assert _clock_board_rows(st, timer.timer_id) == [], _clock_board_rows(st, timer.timer_id)
        # t2 一行不动（它才是还在跑的那一趟）
        assert str((cond._task(t2) or {}).get("status")) == "running", cond._task(t2)
    finally:
        CLK.reset()


# ============================================================ ② 正控：合法唤醒


def test_a2_a_peer_message_to_a_closed_top_run_is_expired(
        tmp_path: pathlib.Path) -> None:
    """① 的另一半（来信那条路）：板项已经落下了 ⇒ 不叫醒，收成 expired。

    时钟那条路在 `_deliver_due` 里就判了（不开板项）；而同伴留言走的是
    `open_item` → `_ensure_consumer`，行已经写下去 —— 那时收成 expired
    （`item_state=done` / `item_close=expired` / `expects` 清空、原值进 `expects_was`），
    不许留一条永远没人读的待办。
    """
    world = _ws(tmp_path)
    st, cond = world["st"], world["cond"]
    t1 = str(cond.open_top_level_run("M", "顶趟一"))
    cond.finish(t1, status="done", outcome="ok", detail="收工（判据夹具）")
    t2 = str(cond.open_top_level_run("M", "顶趟二"))
    item = cond.open_item(kind="message", role="M", expects="ack", action="message",
                          summary="同伴的一条留言", called_by="D",
                          parent_task_id=t1, depth=1, input_key=f"message@D:->{t1}")
    got = dict(getattr(cond, "last_consumer_reading", {}) or {})
    assert got.get("started") is False, got
    assert got.get("refused") is True and got.get("code") == "target_closed", got
    row = dict(cond._task(item) or {})
    assert str(row.get("item_state")) == "done", row
    assert str(row.get("item_close")) == "expired", row
    assert str(row.get("expects")) == "" and str(row.get("expects_was")) == "ack", row
    assert str(row.get("status")) == "done" and str(row.get("outcome")) == "voided", row
    assert world["recorder"].calls == [], world["recorder"].calls
    assert str((cond._task(t1) or {}).get("status")) == "done", cond._task(t1)
    assert str((cond._task(t2) or {}).get("status")) == "running", cond._task(t2)
    del st


def test_b1_a_running_top_run_still_gets_the_notice(tmp_path: pathlib.Path) -> None:
    """②-a 收件人还在跑 ⇒ 到点项照常落板（不动它、不叫醒、不另起循环）。"""
    world = _ws(tmp_path)
    st, ws, cond = world["st"], world["ws"], world["cond"]
    try:
        fake = CLK.use(CLK.FakeClock(wall=T0, monotonic=1000.0))
        me = str(cond.open_top_level_run("M", "顶趟在跑"))
        timer = CLK.start_timer(ws, reason="轮查", after_sec=1200, task_id=me, role="M")
        CLK.use(CLK.FakeClock(wall=T_LATE, monotonic=99999.0))
        del fake
        CLK.fire_due(ws)
        rows = _clock_board_rows(st, timer.timer_id)
        assert len(rows) == 1, rows
        assert str(rows[0].get("item_state")) == "queued", rows[0]
        assert str(rows[0].get("parent_task_id")) == me, rows[0]
        assert str((cond._task(me) or {}).get("status")) == "running", cond._task(me)
        assert _starts_of(ws, me) == [], "在跑的那一趟被另起了一趟"
    finally:
        CLK.reset()


def test_b2_a_terminal_top_run_without_a_conflict_is_still_woken(
        tmp_path: pathlib.Path) -> None:
    """②-b 终态顶趟、同角色没有别的顶趟在跑 ⇒ 合法唤醒，照样起一趟（不掐死正路）。"""
    world = _ws(tmp_path)
    st, ws, cond = world["st"], world["ws"], world["cond"]
    try:
        fake = CLK.use(CLK.FakeClock(wall=T0, monotonic=1000.0))
        t1 = str(cond.open_top_level_run("M", "顶趟一"))
        cond.finish(t1, status="done", outcome="ok", detail="第一趟收工（判据夹具）")
        timer = CLK.start_timer(ws, reason="轮查", after_sec=1200, task_id=t1, role="M")
        CLK.use(CLK.FakeClock(wall=T_LATE, monotonic=99999.0))
        del fake
        CLK.fire_due(ws)
        assert len(_clock_board_rows(st, timer.timer_id)) == 1, "到点项没落板"
        assert _wait_until(lambda: bool(_starts_of(ws, t1))), \
            "合法唤醒没起一趟（这一档不许被 ① 的闸掐死）"
        assert _wait_until(
            lambda: str((cond._task(t1) or {}).get("status")) != "running"), cond._task(t1)
    finally:
        CLK.reset()


# ============================================================ ③ 反真空：摘掉判 ⇒ 红


def test_c_without_the_gate_the_second_run_is_back(tmp_path: pathlib.Path,
                                                   monkeypatch: pytest.MonkeyPatch) -> None:
    """③ 把 `Conductor.resume_refusal` 摘掉（永远"不拒"）⇒ ① 的场景里第二趟必须起来。"""
    monkeypatch.setattr(Conductor, "resume_refusal",
                        lambda self, task_id, row=None: {
                            "checked": True, "refused": False, "code": "", "reason": "",
                            "task_id": str(task_id), "conflict_task_id": ""})
    world = _ws(tmp_path)
    ws, cond = world["ws"], world["cond"]
    try:
        t1, _t2, timer = _two_top_runs(world)
        CLK.fire_due(ws)
        assert _wait_until(lambda: bool(_starts_of(ws, t1))), \
            "摘掉闸之后第二趟没起来 ⇒ 这条反真空失效（① 钉不住它）"
        assert len(_clock_board_rows(world["st"], timer.timer_id)) == 1
        assert world["recorder"].calls and world["recorder"].calls[0]["task_id"] == t1, \
            world["recorder"].calls
    finally:
        CLK.reset()


# ============================================================ ④ 同号不许并发


def test_d_a_second_run_start_on_an_open_number_is_refused_and_logged(
        tmp_path: pathlib.Path) -> None:
    """④ 同一个号上已有一趟没收口 ⇒ 第二次 start 被拒、留痕、不产生第二条 start。"""
    world = _ws(tmp_path)
    st, ws = world["st"], world["ws"]
    backend = world["backend"]
    # 会话里已经有一趟开了没关（改前那种同号并发形态）
    SS.append(ws, {"kind": "agent_run_start", "role": "M", "task_id": "t-000001",
                   "task": "第一趟：还在跑", "ts": "2026-12-10T15:52:10+08:00"}, sid=SID)
    try:
        gate = open_run_of_task(ws, role="M", task_id="t-000001", sid=SID)
        assert gate.get("open") is True, gate
        got = backend.call("M", "", {}, token=None, task_id="t-000001")
        assert got.get("status") == "refused", got
        assert got.get("outcome") == "refused", got
        assert got.get("refusal_reason") == "invalid_params", got
        assert got.get("code") == "duplicate_task_id", got
        assert "已经有一趟没收口" in str(got.get("detail") or ""), got
        # 留痕：一条 `agent_note`，带受控码（不是一条假的 run_start —— 它一步都没跑）
        notes = [e for e in _events(ws) if str(e.get("kind") or "") == "agent_note"
                 and str(e.get("code") or "") == "duplicate_task_id"]
        assert notes, _events(ws)
        assert str(notes[-1].get("task_id")) == "t-000001", notes[-1]
        # 会话里仍然只有那一条 start（拒绝不写第二趟）
        assert len(_starts_of(ws, "t-000001")) == 1, _starts_of(ws, "t-000001")
        # 那一趟收口之后就放行（同号续跑是业主 2026-10-29 的正路，不在闸的命中面上）
        SS.append(ws, {"kind": "agent_run_end", "role": "M", "task_id": "t-000001",
                       "stop_reason": "final", "ts": "2026-12-10T16:03:03+08:00"}, sid=SID)
        again = open_run_of_task(ws, role="M", task_id="t-000001", sid=SID)
        assert again.get("checked") is True and again.get("open") is False, again
    finally:
        del st


# ============================================================ ⑤ pid 槽

def test_e_two_loops_register_two_pid_slots(tmp_path: pathlib.Path) -> None:
    """⑤ 两个循环各登记各的槽：先收工的那个不删另一个（D1 的副作用）。"""
    root = tmp_path / "ws"
    root.mkdir()
    first = stopctl.register_pid(root, "M", SID, instance="", task_id="t-000001")
    second = stopctl.register_pid(root, "M", SID, instance="", task_id="t-000008")
    assert first != second, "同角色同会话的两趟循环算了同一个登记文件"
    assert first.is_file() and second.is_file(), (first, second)
    assert {p["task_id"] for p in stopctl.live_pids(root)} == {"t-000001", "t-000008"}
    # 先收工的那一趟只删自己那一条
    assert stopctl.unregister_pid(root, "M", SID, instance="", task_id="t-000001") is True
    assert not first.is_file(), "先收工的那一趟把自己的登记留着"
    assert second.is_file(), "先收工的那一趟把仍在跑的那趟登记删了（D1 的副作用）"
    assert [p["task_id"] for p in stopctl.live_pids(root)] == ["t-000008"]
    # 反真空：摘掉键改动（不给 task_id）⇒ 两条路径逐字相同，后写的盖前一条
    old_a = stopctl.pid_path(root, "M", SID, instance="")
    old_b = stopctl.pid_path(root, "M", SID, instance="")
    assert old_a == old_b, "改前的键已经能分开两趟了 —— 这条反真空失效"
    # 同一条路径写两次（改前的形态）：只剩一条登记，后写的盖掉前一条
    stopctl.register_pid(root, "M", "other", instance="", task_id="", pid=os.getpid() + 1)
    stopctl.register_pid(root, "M", "other", instance="", task_id="", pid=os.getpid() + 2)
    assert len(list((root / "runs").glob("*-other.pid"))) == 1
    # 不许删别人的：登记体里的 pid 不是自己 ⇒ 不删
    other = stopctl.pid_path(root, "M", "other", instance="")
    assert stopctl.unregister_pid(root, "M", "other", instance="") is False
    assert other.is_file(), "删了别人的登记"


# ============================================================ ⑥ reconcile 按 (号, 起跑时刻) 配平


def _row(cond: Conductor, *, started_at: str) -> str:
    """建一行 running 的 M 顶趟（号由台账发，与生产同一条取号路）。"""
    tid = cond._write_new_row({
        "task_id": "", "role": "M", "action": "run", "called_by": "user",
        "parent_task_id": None, "depth": 1, "input_key": "top:M:orphan",
        "status": "running", "outcome": None, "refusal_reason": None, "instance": "",
        "detail": "孤儿行（判据夹具）", "error": None,
        "started_at": started_at, "ended_at": None, "tokens": 0, "usd": 0.0,
        "artifacts": [], "inputs": [],
    }, note="fixture:orphan")
    return str(tid)


def _iso_ago(**delta: float) -> str:
    """相对"现在"的一个时刻（UTC，带偏移）。

    旧事实 → 新事实：这一组原先写死 `2026-12-10` 的日历时刻，而 ⑥ 的判据要
    `reconcile_dead_rows` 拿墙钟去比 `stopctl.LOOP_LEASE_ENV=86400` 的租约 ——
    跑到第二天，夹具里"半小时前起的第二趟"就成了"一天多没动步的卡死活循环"，
    判据自己过期（2026-12-11 22:45 全量实测：`t-000001` 被 `process_gone` 配平）。
    夹具改成相对 now 构造，判据测的才是"同号两趟的配对"，不是"夹具是哪一天写的"。
    """
    from datetime import datetime, timedelta, timezone

    return (datetime.now(timezone.utc) + timedelta(**delta)).isoformat(timespec="seconds")


T1 = _iso_ago(hours=-4)
T1_END = _iso_ago(hours=-4, minutes=+11)
T2 = _iso_ago(minutes=-30)


def _two_runs_session(ws: pathlib.Path, tid: str) -> None:
    """同一个号的两趟：T1 起、T1+11 分钟 end；T2 又起一趟（没有 end）。"""
    SS.append(ws, {"kind": "agent_run_start", "role": "M", "task_id": tid,
                   "task": "第一趟", "ts": T1}, sid=SID)
    SS.append(ws, {"kind": "agent_run_end", "role": "M", "task_id": tid,
                   "stop_reason": "final", "ts": T1_END}, sid=SID)
    SS.append(ws, {"kind": "agent_run_start", "role": "M", "task_id": tid,
                   "task": "第二趟（被唤醒）", "ts": T2}, sid=SID)


def test_f_reconcile_pairs_by_task_id_and_start_time(tmp_path: pathlib.Path,
                                                     monkeypatch: pytest.MonkeyPatch) -> None:
    """⑥ 同号两趟：旧 end 不许把仍在跑的那一趟（或认不出的那一趟）收成 failed。"""
    monkeypatch.setenv(stopctl.LOOP_LEASE_ENV, "86400")
    ws = tmp_path / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    st = Store(ws)
    st.init()
    cond = Conductor(st, backend=LocalBackend({}))
    # (a) 台账行认得出是第二趟（起跑时刻 = T2）⇒ 它没 end、进程还活着 ⇒ 不动
    tid = _row(cond, started_at=T2)
    _two_runs_session(ws, tid)
    stopctl.register_pid(ws, "M", SID, instance="", task_id=tid)
    try:
        got = stopctl.reconcile_dead_rows(st, dry_run=True)
        assert got.get("checked") is True, got
        assert [x["task_id"] for x in got.get("reconciled") or []] == [], got
        assert [x["task_id"] for x in got.get("kept") or []] == [tid], got
    finally:
        stopctl.unregister_pid(ws, "M", SID, instance="", task_id=tid)
    # (b) D1 的台账形态：行还写着第一趟的起点（T1，已 end），而会话里后面还有一趟
    #     没收口 ⇒ 认不出在跑的是哪一趟，跳过（改前会拿 16:03 的旧 end 写 failed）
    ws2 = tmp_path / "ws2"
    ws2.mkdir(parents=True, exist_ok=True)
    st2 = Store(ws2)
    st2.init()
    cond2 = Conductor(st2, backend=LocalBackend({}))
    tid2 = _row(cond2, started_at=T1)
    _two_runs_session(ws2, tid2)
    got2 = stopctl.reconcile_dead_rows(st2, dry_run=True)
    assert [x["task_id"] for x in got2.get("reconciled") or []] == [], got2
    assert any("认不出" in str(x.get("why") or "") for x in got2.get("skipped") or []), got2
    # (c) 正控：只有一趟、且它已收口 ⇒ 照旧收（配对没把"真孤儿"一起跳过）
    ws3 = tmp_path / "ws3"
    ws3.mkdir(parents=True, exist_ok=True)
    st3 = Store(ws3)
    st3.init()
    cond3 = Conductor(st3, backend=LocalBackend({}))
    tid3 = _row(cond3, started_at=T1)
    SS.append(ws3, {"kind": "agent_run_start", "role": "M", "task_id": tid3,
                    "task": "唯一一趟", "ts": T1}, sid=SID)
    SS.append(ws3, {"kind": "agent_run_end", "role": "M", "task_id": tid3,
                    "stop_reason": "final", "ts": T1_END}, sid=SID)
    got3 = stopctl.reconcile_dead_rows(st3, dry_run=True)
    rows3 = got3.get("reconciled") or []
    assert [x["task_id"] for x in rows3] == [tid3], got3
    assert rows3[0]["by"] == "session_end", rows3
