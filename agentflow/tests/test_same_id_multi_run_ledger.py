# -*- coding: utf-8 -*-
"""同号多趟：续跑的两趟各自的读数都在台账上，且没有残留 running（2026-12-11 审计 §4.1）。

## 口径

同号续跑（前一趟已经收口、后一趟接着用同一个 `task_id`）是合法的（业主 2026-10-29
「它的号还在就一直用」）；同号并发（两趟同时没收到 end）由 D1 的两道闸拦住
（`resume_refusal` / `open_run_of_task`），不在本文件的正控里。

台账上选的是"一行多段"：行仍是这份活的身份（`tasks` 的主键是 `task_id`，同号两行会被
`validate_table` 按重复 ID 拒掉），每一趟收口时写进 `runs[]`，认趟键是
`(task_id, started_at)`。顶层 `status/started_at/detail/...` 描述当前（或最近）那一趟。

## 四条判据

1. 正控 ①：同号续跑两趟先后收工 ⇒ 两趟读数都在、没有残留 running；
2. 正控 ②：同号并发 ⇒ 第二趟被 `duplicate_task_id` 拒（既有判据在
   `test_d1_a_stale_timer_does_not_resurrect_a_top_run.py::test_d_a_...`，本文件只做
   一行复核，防止这一改把它绕过去）；
3. 正控 ③：同号多趟里前一趟已终态、后一趟在飞 ⇒ `reconcile_dead_rows` 认得出
   活的是后一趟（不拿前一趟的旧 end 收它）；
4. 反真空 ④ 的机器形态：把认趟键摘掉（`finish` 只按 `task_id` 写）⇒ ①/③ 必须红。
   那一条按 R4 用"改回去再跑"的读数留在报告里（`temp/fix-same-id-multi-run/REPORT.md`），
   不写成一条永远绿的产品判据 —— 判据能绿是因为产品真的按 (号, 起点) 认，而不是因为
   这条测试自己把闸打桩掉了。
"""
from __future__ import annotations

import pathlib
import time

from agentflow import schema as S
from agentflow import sessions as SS
from agentflow import stopctl
from agentflow.conductor import Conductor
from agentflow.store import Store


R1 = "2026-12-11T09:00:00+08:00"
R1_END = "2026-12-11T09:30:00+08:00"
SID = "s-multirun"


class _RecordingBackend:
    """按顺序回固定 payload 的后端替身（`call` 的签名与真后端一致）。"""

    def __init__(self, delays: bool = False) -> None:
        self.calls: list[dict] = []
        self._release = None
        if delays:
            import threading

            self._release = threading.Event()

    def call(self, role, action, params, *, token=None, instance="", task_id=""):
        self.calls.append({"role": role, "task_id": task_id})
        if self._release is not None:
            self._release.wait(10.0)
        return {"status": "done", "outcome": "ok", "detail": "被叫起来之后干完了",
                "payload": None, "artifacts": [], "tokens": 0, "usd": 0.0}

    def release(self) -> None:
        if self._release is not None:
            self._release.set()


def _world(tmp_path: pathlib.Path, *, blocking: bool = False):
    ws = tmp_path / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    st = Store(ws)
    st.init()
    be = _RecordingBackend(delays=blocking)
    cond = Conductor(st, policy=None, backend=be)
    parent = cond.open_top_level_run("M", "顶趟这一趟")
    child = cond._write_new_row({
        "task_id": "", "role": "D", "action": "", "called_by": "M",
        "parent_task_id": parent, "depth": 2, "input_key": "@multi", "status": "running",
        "outcome": None, "refusal_reason": None, "instance": "",
        "detail": "第一趟在跑", "error": None, "started_at": R1, "ended_at": None,
        "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
    }, note="probe:multi")
    return st, ws, cond, be, parent, child


def _wait_until(pred, timeout: float = 5.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if pred():
            return True
        time.sleep(0.01)
    return bool(pred())


def _row(cond: Conductor, tid: str) -> dict:
    return dict(cond._task(tid) or {})


def _starts(ws: pathlib.Path, tid: str) -> list[dict]:
    events, _problems = SS.read_session(ws, sid=SID)
    return [e for e in events
            if str(e.get("kind") or "") == "agent_run_start"
            and str(e.get("task_id") or "") == tid]


# ============================================================ ① 正控：两趟读数都在


def test_a_legit_continuation_keeps_both_runs_and_leaves_no_running(
        tmp_path: pathlib.Path) -> None:
    """① 第一趟收口、同号续跑第二趟；两趟先后收工 ⇒ 两段都在、无残留 running。"""
    st, _ws, cond, be, _parent, child = _world(tmp_path, blocking=True)
    try:
        # 第一趟自己收工（生产里是 summon_run；这里直接走同一条 finish）。
        cond.finish(child, status="done", outcome="ok", detail="第一趟交差：A 已入库",
                    run_started_at=R1)
        row1 = _row(cond, child)
        assert [x["started_at"] for x in row1.get("runs") or []] == [R1], row1
        assert row1["detail"].startswith("第一趟交差"), row1

        got = cond.resume_dispatched(child, role="D", item_id="t-000099", kind="message",
                                     previous_status="done")
        assert got.get("started") is True, got
        r2 = str(got.get("run_started_at") or "")
        row2 = _row(cond, child)
        assert r2 and r2 != R1, (r2, R1)
        assert row2["status"] == "running", row2
        assert row2["started_at"] == r2, (row2.get("started_at"), r2)
        assert row2["ended_at"] is None and row2["outcome"] is None, row2
        # 第一趟的读数已经落进 runs[]，第二趟的 running 没有把它盖掉
        assert [x["started_at"] for x in row2.get("runs") or []] == [R1], row2
        assert str((row2["runs"][0]).get("detail") or "").startswith("第一趟交差"), row2["runs"][0]

        # 第一趟的线程晚一步才收工（父的退场结算 / 取消晚了那一支）：这一笔属于 R1，
        # 不许把正在跑的 R2 写成终态，也不许改写 R1 已经写好的读数。这就是
        # "finish 只收自己那一趟"的正面判据 —— 只按 task_id 认时它会盖掉 R2。
        late = cond.finish(child, status="done", outcome="ok",
                           detail="第一趟迟到的终态（不许盖掉正在跑的第二趟）",
                           run_started_at=R1)
        row_late = _row(cond, child)
        assert row_late["status"] == "running" and row_late["started_at"] == r2, row_late
        assert str(row_late.get("detail") or "") == "", row_late
        assert str((row_late["runs"][0]).get("detail") or "").startswith("第一趟交差"), row_late["runs"][0]
        assert getattr(late, "_late_terminal", False) is True, late
    finally:
        be.release()
    # 第二趟收工（后台线程走的是同一条 `_end_from_payload(run_started_at=…)`）
    assert _wait_until(lambda: _row(cond, child).get("status") != "running"), _row(cond, child)
    row3 = _row(cond, child)
    runs = row3.get("runs") or []
    assert [x["started_at"] for x in runs] == [R1, r2], runs
    assert runs[0]["outcome"] == "ok" and "第一趟交差" in runs[0]["detail"], runs[0]
    assert runs[1]["status"] == "done" and runs[1]["outcome"] == "ok", runs[1]
    assert str(row3.get("status")) == "done", row3
    # 没有残留 running（同号多趟的旧结局：永远有一个 running 留着）
    assert [r["task_id"] for r in st.rows("tasks")
            if r["status"] == "running" and r["task_id"] == child] == []
    # 后台那一趟真的调过后端（不是"没跑也算收工"）
    assert [c["task_id"] for c in be.calls] == [child], be.calls


# ============================================================ ② 同号并发：既有闸


def test_b_a_concurrent_second_run_is_still_refused(tmp_path: pathlib.Path) -> None:
    """② 同号并发 ⇒ `duplicate_task_id`（这一改不许把 D1 的闸绕过去）。"""
    from agentflow.agent_loop import DUPLICATE_RUN_START, open_run_of_task

    st, ws, cond, _be, _parent, child = _world(tmp_path)
    # 这个号上已经有一趟没收到 end
    SS.append(ws, {"kind": "agent_run_start", "role": "D", "task_id": child,
                   "task": "第一趟还在跑", "ts": R1, "run_started_at": R1}, sid=SID)
    gate = open_run_of_task(ws, role="D", task_id=child, sid=SID)
    assert gate.get("open") is True, gate
    assert gate.get("since") == R1, gate
    assert DUPLICATE_RUN_START == "duplicate_task_id"
    # 台账仍是那一趟，本文件的改动没有在写侧凭空允许第二行/第二段
    assert _row(cond, child)["status"] == "running"
    assert _row(cond, child).get("runs") == []
    del st


# ============================================================ ③ 正控：reconcile 认活的


def test_c_reconcile_keeps_the_live_later_run_not_the_old_end(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """③ 前一趟已终态、后一趟在飞 ⇒ reconcile 认得出活的是后一趟（不误收）。"""
    monkeypatch.setenv(stopctl.LOOP_LEASE_ENV, "86400")
    st, ws, cond, be, _parent, child = _world(tmp_path, blocking=True)
    try:
        # 第一趟：有 start、有 end（会话面），台账已收口 —— 收口读数在 runs[] 里。
        SS.append(ws, {"kind": "agent_run_start", "role": "D", "task_id": child,
                       "task": "第一趟", "ts": R1, "run_started_at": R1}, sid=SID)
        SS.append(ws, {"kind": "agent_run_end", "role": "D", "task_id": child,
                       "stop_reason": "final", "ts": R1_END}, sid=SID)
        cond.finish(child, status="done", outcome="ok", detail="第一趟交差",
                    run_started_at=R1)
        # 第二趟：真的走续跑（台账换新起点），后台线程被替身挡在"在飞"。
        got = cond.resume_dispatched(child, role="D", item_id="t-000099",
                                     kind="message", previous_status="done")
        assert got.get("started") is True, got
        r2 = str(_row(cond, child).get("started_at") or "")
        assert r2 and r2 != R1, (r2, _row(cond, child))
        # 会话里第二趟的 start：`ts` 故意与台账起点差一小时 —— 读侧必须用
        # `run_started_at`（台账写的认趟键），而不是 `ts`（秒级、续跑时会差）。
        SS.append(ws, {"kind": "agent_run_start", "role": "D", "task_id": child,
                       "task": "第二趟（被唤醒）", "ts": "2026-12-11T10:00:00+08:00",
                       "run_started_at": r2}, sid=SID)
        # 进程还活着（台账号 = 这一行）
        stopctl.register_pid(ws, "D", SID, instance="", task_id=child)
        try:
            reading = stopctl.reconcile_dead_rows(st, dry_run=True)
        finally:
            stopctl.unregister_pid(ws, "D", SID, instance="", task_id=child)
        assert reading.get("checked") is True, reading
        # 正控：认出来的是"后一趟还在跑" ⇒ 不动它（kept），不是拿旧 end 收掉
        assert [x["task_id"] for x in reading.get("kept") or []] == [child], reading
        assert [x["task_id"] for x in reading.get("reconciled") or []] == [], reading
        assert not any("认不出" in str(x.get("why") or "")
                       for x in reading.get("skipped") or []), reading
        # 台账仍然 running（reconcile 没有替它收工）
        still = _row(cond, child)
        assert still["status"] == "running" and still["started_at"] == r2, still
        assert [x["started_at"] for x in still.get("runs") or []] == [R1], still
    finally:
        be.release()
        assert _wait_until(lambda: _row(cond, child).get("status") != "running")
