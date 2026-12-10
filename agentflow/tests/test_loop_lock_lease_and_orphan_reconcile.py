# -*- coding: utf-8 -*-
"""判据：循环锁要有租约（卡住的活进程不再永久挡住下一趟）· 孤儿行要有产品正路收口。

## 现场（2026-12-09，`projects/my-research-1`）

- 19:21 的 M（pid 25744）活着但卡在唤醒趟：CPU 800 秒、5 分钟没有读写，而
  `loop_already_running` 一直拿 `alive(pid)` 当真 —— 活着的进程不是"还在推进"的证据；
  停掉它才能起下一趟 M。推进的读数是每一步都会追加的 `out/steps/<台账号>.jsonl`。
- 三条 M 行（`t-001089` / `t-001098` / `t-001104`）进程已不在、行还 `running`。
  下一趟 M 起跑时的 `_sweep_stale_top_running` 会顺手把它们写成 failed，但同一条扫
  也会把正在跑的那一趟标死；收口要有自己的正路（`agentflow reconcile-orphans`）。

## 这一份钉四件事

- 正控（租约）：步心跳超出租约 ⇒ `loop_conflict_reading` 不再拒下一趟；
- 负控：步心跳新鲜 ⇒ 仍然拒（租约没有把"真在跑"的那一趟放过去）；
- 反真空（租约）：把租约判定摘掉（`_lease_problem` 恒空）⇒ 同一个卡住的进程又永久挡住；
- 正控（孤儿行）：会话里有 start、没有 end、也没有活进程 ⇒ 收成 failed；
  还有活进程（步心跳新鲜）⇒ 保留 running；反真空：把进程面摘掉 ⇒ 活行也被收（红）。
"""
from __future__ import annotations

import os
import pathlib
import time
from typing import Any

import pytest

from agentflow import agent_loop as AL
from agentflow import sessions as SS
from agentflow import stopctl
from agentflow.conductor import Conductor, LocalBackend
from agentflow.store import Store

SID = "lease"


def _ws(tmp_path: pathlib.Path, name: str) -> tuple[pathlib.Path, Store, Conductor]:
    ws = tmp_path / name
    st = Store(ws)
    st.init()
    cond = Conductor(st, policy=None, backend=LocalBackend({}))
    return ws, st, cond


def _start(ws: pathlib.Path, tid: str, *, sid: str = SID) -> None:
    SS.append(ws, {"kind": "agent_run_start", "role": "M", "task_id": tid,
                   "task": "等谁回来", "ts": "2026-12-09T19:21:00+08:00"}, sid=sid)


def _step_heartbeat(ws: pathlib.Path, tid: str, *, age_sec: float) -> pathlib.Path:
    path = ws / "out" / "steps" / f"{tid}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('{"step": 7}\n', encoding="utf-8", newline="\n")
    when = time.time() - float(age_sec)
    os.utime(path, (when, when))
    return path


@pytest.fixture()
def lease_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv(stopctl.LOOP_LEASE_ENV, "0.05")
    yield
    monkeypatch.delenv(stopctl.LOOP_LEASE_ENV, raising=False)


# ------------------------------------------------------------------ 租约
def test_a_stale_heartbeat_does_not_hold_the_loop_lock(
        tmp_path: pathlib.Path, lease_env) -> None:
    ws, _st, _cond = _ws(tmp_path, "stale")
    _start(ws, "t-lease")
    stopctl.register_pid(ws, "M", SID, pid=os.getpid(), task_id="t-lease")
    _step_heartbeat(ws, "t-lease", age_sec=60.0)

    got = AL.loop_conflict_reading(ws, role="M", sid=SID)
    reading = stopctl.live_loop_reading(ws, role="M", sid=SID)
    assert reading["answer"] == "没有", reading
    assert reading["live"] == [], reading
    assert any("步心跳" in str(x.get("why") or "") for x in reading["stale"]), reading["stale"]
    assert got["refuse"] is False, got


def test_a_fresh_heartbeat_still_holds_the_loop_lock(
        tmp_path: pathlib.Path, lease_env) -> None:
    ws, _st, _cond = _ws(tmp_path, "fresh")
    _start(ws, "t-lease")
    stopctl.register_pid(ws, "M", SID, pid=os.getpid(), task_id="t-lease")
    _step_heartbeat(ws, "t-lease", age_sec=0.0)

    got = AL.loop_conflict_reading(ws, role="M", sid=SID)
    assert got["refuse"] is True, got
    assert got["live"], got
    assert str(os.getpid()) in str(got.get("why") or ""), got["why"]


def test_without_the_lease_the_stuck_process_blocks_forever(
        tmp_path: pathlib.Path, lease_env, monkeypatch: pytest.MonkeyPatch) -> None:
    ws, _st, _cond = _ws(tmp_path, "vacuum-lease")
    _start(ws, "t-lease")
    stopctl.register_pid(ws, "M", SID, pid=os.getpid(), task_id="t-lease")
    _step_heartbeat(ws, "t-lease", age_sec=60.0)
    monkeypatch.setattr(stopctl, "_lease_problem", lambda *a, **k: "")

    got = AL.loop_conflict_reading(ws, role="M", sid=SID)
    assert got["refuse"] is True, ("摘掉租约之后同一个卡住的进程又挡住下一趟", got)


# ------------------------------------------------------------------ 孤儿行
def test_a_running_row_without_a_process_is_reconciled(tmp_path: pathlib.Path) -> None:
    ws, st, cond = _ws(tmp_path, "orphan")
    tid = cond.open_top_level_run("M", "收口")
    _start(ws, tid)

    got = stopctl.reconcile_dead_rows(st, role="M")
    assert got["checked"] is True, got
    assert [one["task_id"] for one in got["reconciled"]] == [tid], got
    assert got["reconciled"][0]["by"] == "process_gone", got
    row = next(r for r in st.rows("tasks") if str(r.get("task_id")) == tid)
    assert str(row.get("status")) == "failed", row
    assert str(row.get("outcome")) == "failed", row
    assert "reconcile-orphans" in str(row.get("detail") or ""), row
    assert str(row.get("ended_at") or ""), row


def test_a_live_row_is_kept_and_the_liveness_check_is_load_bearing(
        tmp_path: pathlib.Path, lease_env, monkeypatch: pytest.MonkeyPatch) -> None:
    ws, st, cond = _ws(tmp_path, "live")
    tid = cond.open_top_level_run("M", "还在跑")
    _start(ws, tid)
    stopctl.register_pid(ws, "M", SID, pid=os.getpid(), task_id=tid)
    _step_heartbeat(ws, tid, age_sec=0.0)

    kept = stopctl.reconcile_dead_rows(st, role="M")
    assert kept["reconciled"] == [], kept
    assert [one["task_id"] for one in kept["kept"]] == [tid], kept
    row = next(r for r in st.rows("tasks") if str(r.get("task_id")) == tid)
    assert str(row.get("status")) == "running", row

    # 反真空：把进程面摘掉（等于"不查进程还在不在"）⇒ 同一个活行会被收成 failed。
    monkeypatch.setattr(stopctl, "_registered_pids", lambda root: [])
    blown = stopctl.reconcile_dead_rows(st, role="M")
    assert [one["task_id"] for one in blown["reconciled"]] == [tid], (
        "摘掉进程面之后活行仍然保留 ⇒ 这条判据没有钉住『进程还在』", blown)
    row2 = next(r for r in st.rows("tasks") if str(r.get("task_id")) == tid)
    assert str(row2.get("status")) == "failed", row2
