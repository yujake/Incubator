# -*- coding: utf-8 -*-
"""判据：没有进程登记的会话面残留不许永久占着循环锁。

## 现场（2026-12-16 真机）

`stop --force` 之后 `runs/*.pid` 全部被清掉（registered 为空），会话里 M 那一趟
只有 `agent_run_start`、没有 `agent_run_end`。旧口径
`sid_dead = bool(registered) and not alive_pids` ⇒ `sid_dead=False` ⇒ 只有会话面
证据的那一行被当成 live，`loop_conflict_reading` 永远拒下一趟
（`stop_reason=loop_already_running`）。

## 这一份钉五件事

- ① 正控：会话面有 start 无 end + 没有任何 pid 登记 + 步心跳超出租约 ⇒ stale，
  `loop_conflict_reading` 不拒；
- ② 负控：有活 pid 登记（步心跳新鲜）⇒ 仍 live、仍拒；
- ③ 负控：有 pid 登记但 pid 已死 ⇒ 仍 stale（原行为）；
- ④ 反真空：把租约判据摘掉（`_lease_problem` 恒空，等于回到"无登记就 live"）⇒
  同一份①的读数变成 live/拒；
- ⑤ 负控（不许过拦）：没有 pid 登记但步心跳新鲜 ⇒ 仍 live、仍拒（真在跑但
  没登记不许被误判成 stale）；老形态（没有 `task_id`）同样按 start 时刻的租约
  判 stale。
"""
from __future__ import annotations

import datetime
import os
import pathlib
import time

import pytest

from agentflow import agent_loop as AL
from agentflow import sessions as SS
from agentflow import stopctl

SID = "residue"
TID = "t-000001"


def _ws(tmp_path: pathlib.Path, name: str) -> pathlib.Path:
    ws = tmp_path / name
    (ws / "data").mkdir(parents=True)
    return ws


def _iso_ago(seconds: float) -> str:
    when = datetime.datetime.now().astimezone() - datetime.timedelta(seconds=seconds)
    return when.replace(microsecond=0).isoformat()


def _start(ws: pathlib.Path, *, task_id: str = TID, ago_sec: float = 3600.0) -> None:
    SS.append(ws, {"kind": "agent_run_start", "role": "M", "task_id": task_id,
                   "task": "收口", "ts": _iso_ago(ago_sec)}, sid=SID)


def _step_heartbeat(ws: pathlib.Path, task_id: str = TID, *, age_sec: float = 0.0):
    path = ws / "out" / "steps" / f"{task_id}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('{"step": 1}\n', encoding="utf-8", newline="\n")
    when = time.time() - float(age_sec)
    os.utime(path, (when, when))
    return path


def _positive_problems(reading: dict, conflict: dict) -> list[str]:
    problems: list[str] = []
    if reading["live"]:
        problems.append(f"live 不为空：{reading['live']}")
    if reading["answer"] != "没有":
        problems.append(f"answer={reading['answer']!r}")
    if not reading["stale"]:
        problems.append("stale 为空：会话面残留没有被判成 stale")
    if conflict["refuse"]:
        problems.append(f"refuse=True：{conflict.get('why')}")
    if not conflict["checked"]:
        problems.append("checked=False")
    return problems


@pytest.fixture()
def lease_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv(stopctl.LOOP_LEASE_ENV, "60")
    yield
    monkeypatch.delenv(stopctl.LOOP_LEASE_ENV, raising=False)


def test_a_session_residue_without_any_registration_is_stale(
        tmp_path: pathlib.Path, lease_env) -> None:
    """① 正控：registered 为空 + 会话面 start 无 end + 超出租约 ⇒ 不拒下一趟。"""
    ws = _ws(tmp_path, "positive")
    _start(ws)
    assert stopctl._registered_pids(ws) == []

    reading = stopctl.live_loop_reading(ws, role="M", sid=SID)
    conflict = AL.loop_conflict_reading(ws, role="M", sid=SID)
    problems = _positive_problems(reading, conflict)
    assert problems == [], "\n".join(problems)
    assert any("没有活着的进程登记" in str(x.get("why") or "")
               for x in reading["stale"]), reading["stale"]


def test_a_live_registration_still_holds_the_loop_lock(
        tmp_path: pathlib.Path, lease_env) -> None:
    """② 负控：有活 pid 登记 + 步心跳新鲜 ⇒ 仍 live、仍拒。"""
    ws = _ws(tmp_path, "live")
    _start(ws)
    stopctl.register_pid(ws, "M", SID, pid=os.getpid(), task_id=TID)
    _step_heartbeat(ws, TID, age_sec=0.0)

    reading = stopctl.live_loop_reading(ws, role="M", sid=SID)
    conflict = AL.loop_conflict_reading(ws, role="M", sid=SID)
    assert reading["answer"] == "有", reading
    assert [one.get("pid") for one in reading["live"]] == [os.getpid()], reading["live"]
    assert conflict["refuse"] is True, conflict
    assert str(os.getpid()) in str(conflict.get("why") or ""), conflict["why"]


def test_a_dead_registration_is_still_stale(tmp_path: pathlib.Path, lease_env) -> None:
    """③ 负控：有 pid 登记但 pid 已死 ⇒ 仍 stale（原有行为不改回去）。"""
    ws = _ws(tmp_path, "dead")
    _start(ws)
    stopctl.register_pid(ws, "M", SID, pid=999_999, task_id=TID)

    reading = stopctl.live_loop_reading(ws, role="M", sid=SID)
    conflict = AL.loop_conflict_reading(ws, role="M", sid=SID)
    assert reading["live"] == [], reading
    assert any("登记的进程已经不在了" in str(x.get("why") or "")
               for x in reading["stale"]), reading["stale"]
    assert conflict["refuse"] is False, conflict


def test_without_the_lease_the_unregistered_residue_blocks_again(
        tmp_path: pathlib.Path, lease_env, monkeypatch: pytest.MonkeyPatch) -> None:
    """④ 反真空：摘掉租约判据（等于回到"无登记就 live"）⇒ ① 的读数必须红。"""
    ws = _ws(tmp_path, "vacuum")
    _start(ws)
    monkeypatch.setattr(stopctl, "_lease_problem", lambda *a, **k: "")

    reading = stopctl.live_loop_reading(ws, role="M", sid=SID)
    conflict = AL.loop_conflict_reading(ws, role="M", sid=SID)
    problems = _positive_problems(reading, conflict)
    assert problems, "摘掉租约后①的读数仍然通过 ⇒ 新判据没有钉住这个残留"
    assert reading["answer"] == "有", reading
    assert conflict["refuse"] is True, conflict


def test_a_true_run_without_registration_keeps_a_fresh_heartbeat_live(
        tmp_path: pathlib.Path, lease_env) -> None:
    """⑤ 负控：没写 pid 登记、但步心跳还新鲜 ⇒ 不许误判成 stale（不抢跑）。"""
    ws = _ws(tmp_path, "unregistered-but-running")
    _start(ws)
    _step_heartbeat(ws, TID, age_sec=0.0)
    assert stopctl._registered_pids(ws) == []

    reading = stopctl.live_loop_reading(ws, role="M", sid=SID)
    conflict = AL.loop_conflict_reading(ws, role="M", sid=SID)
    assert reading["answer"] == "有", reading
    assert reading["live"], reading
    assert conflict["refuse"] is True, conflict


def test_a_just_started_run_without_registration_keeps_the_start_grace(
        tmp_path: pathlib.Path, lease_env) -> None:
    """⑤ 负控：刚起跑、还没落第一拍步、也没有 pid 登记 ⇒ start 宽限内仍算在飞。"""
    ws = _ws(tmp_path, "just-started")
    _start(ws, ago_sec=0.0)
    assert stopctl._registered_pids(ws) == []

    reading = stopctl.live_loop_reading(ws, role="M", sid=SID)
    conflict = AL.loop_conflict_reading(ws, role="M", sid=SID)
    assert reading["answer"] == "有", reading
    assert reading["live"], reading
    assert conflict["refuse"] is True, conflict


def test_a_legacy_session_row_also_follows_the_start_lease(
        tmp_path: pathlib.Path, lease_env) -> None:
    """老形态（start 没有 task_id）没有步心跳可读，按 start 时刻的租约同样判 stale。"""
    ws = _ws(tmp_path, "legacy")
    SS.append(ws, {"kind": "agent_run_start", "role": "M", "task": "老形态",
                   "ts": _iso_ago(3600.0)}, sid=SID)

    reading = stopctl.live_loop_reading(ws, role="M", sid=SID)
    conflict = AL.loop_conflict_reading(ws, role="M", sid=SID)
    assert reading["live"] == [], reading
    assert reading["stale"], reading
    assert reading["answer"] == "没有", reading
    assert conflict["refuse"] is False, conflict
