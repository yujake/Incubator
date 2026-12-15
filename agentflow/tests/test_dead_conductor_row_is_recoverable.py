# -*- coding: utf-8 -*-
"""判据：死了的主控进程留下的 running 行，不能再把 `start` / `--resume` 卡死。

## 现场（2026-12-15，`projects/my-research-4` 只读取证）

17:41:07 那一趟写盘之后，进程就没了（pid 7384 不在 Windows 的 python 列表里），
既没有 `agent_run_end` 也没有 Traceback；`data/tasks.json` 里 M `t-000001` 与 G
`t-000768` 仍是 `running`。之后：

- `start --resume --sid 2026-12-15` 走 `startup.speak` 的 "主控正在跑" 那一支，
  以退出码 2 拒绝；
- `start`（不带 `--resume`）走 `send_interjection`，把话投进一个没有进程来读的
  收件箱。

根因在 `startup.conductor_running`：它只看 `tasks.status == running`，不看
`runs/*.pid` 里那个登记进程还在不在。修法：`_conductor_state` 在 "status=running"
之后补一层进程面探活（`stopctl.alive`，与 `live_loop_reading` 同源）。

## 这一份钉四件事

- 正控：running 行 + 登记 pid 已死 ⇒ `start` 起一趟（不投死收件箱），`--resume`
  也不再被 "主控正在跑" 拒；
- 负控：登记 pid 还活着 ⇒ `start` 仍投递、`--resume` 仍拒绝（保留原行为）；
- 反真空：把 pid 存活判据摘掉（`stopctl.alive` 恒真）⇒ 正控翻面（`--resume` 又拒）；
- 没有登记的那一档仍是 "说不清 ⇒ 不抢跑"（由 `test_cli_speaks_to_conductor` 的
  b 判据钉着：只在台账里种一行 running、没有 pid 登记）。
"""
from __future__ import annotations

import io
import os
import subprocess
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import pytest

from agentflow import cli
from agentflow import projects as P
from agentflow import sessions as SS
from agentflow import startup as SU
from agentflow import stopctl
from agentflow.store import Store

TASK = "把论文交付走完：修手稿并送审"
TID = "t-000001"
SID = "dead-row"


def _ws(tmp_path: Path) -> Path:
    ws = tmp_path / "ws"
    P.ensure_initialized(ws)
    return ws


def _seed_running_m(ws: Path) -> None:
    with Store(ws).tx("tasks", actor="user", note="seed:dead-row") as tx:
        tx.upsert("tasks", {"task_id": TID, "role": "M", "action": "run",
                            "status": "running", "task": TASK, "depth": 1,
                            "parent_task_id": None, "called_by": "user",
                            "started_at": "2026-12-15T17:26:41+08:00"},
                  note="seed:dead-row")


def _dead_pid() -> int:
    """拿一个真的死掉的 pid（起一个立刻退出的进程，等它收尸）。"""
    proc = subprocess.Popen([sys.executable, "-c", "pass"])
    proc.wait(timeout=30)
    assert not stopctl.alive(proc.pid), proc.pid
    return int(proc.pid)


def _run(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    try:
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main(argv)
    except SystemExit as exc:
        code = int(exc.code or 0)
    return int(code or 0), out.getvalue(), err.getvalue()


def _stub_run_spec(monkeypatch: pytest.MonkeyPatch, calls: list[str]) -> None:
    def _fake(spec, args):
        calls.append(str(spec.task))
        return 0

    monkeypatch.setattr(cli, "_run_spec", _fake)


def _interjections(ws: Path, sid: str) -> list[dict]:
    events, _problem = SS.read_session(ws, sid=sid)
    return [e for e in events if e.get("kind") == "agent_interjection"]


def _start_args(ws: Path, *extra: str, sid: str = SID) -> list[str]:
    return ["--root", str(ws), "start", "--task", TASK, "--sid", sid,
            "--max-steps", "3", *extra]


# ------------------------------------------------------------------ 正控
def test_a_dead_pid_running_row_is_recovered_by_start_and_resume(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ws = _ws(tmp_path)
    _seed_running_m(ws)
    dead = _dead_pid()
    stopctl.register_pid(ws, "M", SID, pid=dead, task_id=TID)

    state = SU._conductor_state(ws)
    assert state["checked"] is True, state
    assert state["owner"] == "", state
    assert state["running"] == [TID], state
    stale = state["stale"]
    assert [one["task_id"] for one in stale] == [TID], state
    assert [one["pids"] for one in stale] == [[dead]], state
    assert SU.conductor_running(ws) == "", state

    started: list[str] = []
    _stub_run_spec(monkeypatch, started)

    # ① `start`（不带 --resume）：改起一趟，不投死收件箱。
    code, out, err = _run(_start_args(ws))
    assert code == 0, (code, out[-1200:], err[-1200:])
    assert started == [TASK], ("死行仍然没有恢复成「起一趟」，见 started=%r" % (started,))
    assert _interjections(ws, SID) == [], "死行把话投进了没有进程来读的收件箱"
    assert "死行恢复" in out, out
    assert TID in out and str(dead) in out, out

    # ② `--resume`：不再以"主控正在跑"拒绝（照常把续跑交给执行体）。
    started.clear()
    code, out, err = _run(_start_args(ws, "--resume"))
    assert code == 0, (code, out[-1200:], err[-1200:])
    assert "主控正在跑" not in err, err
    assert started == [TASK], started


# ------------------------------------------------------------------ 负控
def test_a_live_pid_running_row_still_blocks_resume_and_takes_interjection(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ws = _ws(tmp_path)
    _seed_running_m(ws)
    stopctl.register_pid(ws, "M", SID, pid=os.getpid(), task_id=TID)

    state = SU._conductor_state(ws)
    assert state["owner"] == TID, state
    assert state["stale"] == [], state

    started: list[str] = []
    _stub_run_spec(monkeypatch, started)

    # 原行为：M 真在跑 ⇒ `start` 投递、不另起。
    code, out, err = _run(_start_args(ws))
    assert code == 0, (code, out[-1200:], err[-1200:])
    assert started == [], started
    assert len(_interjections(ws, SID)) == 1, _interjections(ws, SID)

    # 原行为：M 真在跑 ⇒ `--resume` 仍拒绝。
    code, out, err = _run(_start_args(ws, "--resume"))
    assert code == 2, (code, out[-1200:], err[-1200:])
    assert "主控正在跑" in err, err
    assert started == [], started


# ------------------------------------------------------------------ 反真空
def test_without_the_pid_liveness_check_the_dead_row_blocks_resume_again(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ws = _ws(tmp_path)
    _seed_running_m(ws)
    dead = _dead_pid()
    stopctl.register_pid(ws, "M", SID, pid=dead, task_id=TID)
    # 把"pid 存活"判据摘掉：死 pid 被判成活 ⇒ 死行又成了"主控正在跑"。
    monkeypatch.setattr(stopctl, "alive", lambda pid: True)

    state = SU._conductor_state(ws)
    assert state["owner"] == TID, ("摘掉进程面探活之后死行又算在跑", state)
    assert state["stale"] == [], state

    started: list[str] = []
    _stub_run_spec(monkeypatch, started)
    code, out, err = _run(_start_args(ws, "--resume"))
    assert code == 2, ("摘掉 pid 存活判据之后 --resume 没被拒 ⇒ 正控的绿不靠这条判据",
                       code, out[-800:], err[-800:])
    assert "主控正在跑" in err, err
    assert started == [], started
