# -*- coding: utf-8 -*-
"""读数审计 ③-2：`stale_loop` 必须有第三态（判不了），不许折成 `false`。

## 现场

`_stale_loops_of` 的兜底档：宿主登记读不成（`host_alive=None`）时退回会话面；
会话有坏行 / 读盘抛异常时，改前直接填 `stale_by_sid[sid] = False`
（`webui/readers.py`）—— 页面看到的是一个确定的布尔读数「不是死的」，而事实是
判不了（"判不了"与"确实不是死的"同值，就是三态折平）。

## 改后

`stale_loop=None` + `loop_state="unknown"`，原因进 `problems`。四档
（`running` / `inactive` / `stale` / `unknown`）由 `_LOOP_STATES` 一处登记。

同一条口径也落在 `/api/state` 的 `runs[]` 与 `/api/run/{sid}` 的 `runs[]` 上：
`webui.state.mark_stale_loops` 拿到"会话有坏行"时，未收尾的那些行留 `None`
（已收尾的行仍有 `False`：它自己有 end，不依赖会话读没读成）。

## 成对

正控：会话读盘抛异常 ⇒ `stale_loop is None`、`loop_state="unknown"`、原因里点名 judge。
反真空：把打桩摘掉、换成一份读得成的会话：
- 顶趟还在跑 ⇒ `stale_loop is False` / `loop_state="running"`（不是 None）；
- 顶趟已收尾 ⇒ `stale_loop is True` / `loop_state="stale"`（不是 None）。
若有人把第三态改回 `False`，正控红；若有人把所有档都填 `None`，反真空红。
"""
from __future__ import annotations

import pathlib

from agentflow import schema as S
from agentflow import sessions as SS
from agentflow.store import Store
from agentflow.webui import readers as R
from agentflow.webui import state as W

SID = "s-stale-third-state"
TS = "2026-12-11T00:00:00+08:00"


def _task(root: pathlib.Path, tid: str, status: str) -> None:
    with Store(root).tx("tasks", actor="fixture", note="judge:stale-three") as tx:
        tx.upsert("tasks", S.Task(
            task_id=tid, role="M", action="run", called_by="user",
            status=status, outcome=("ok" if status == "done" else None),
            detail=f"夹具：{tid}", input_key="M.run", started_at=TS,
            ended_at=(TS if status == "done" else None),
        ).to_dict())


def _workspace(tmp_path: pathlib.Path, *, close_top: bool) -> pathlib.Path:
    """一场会话：顶趟 `t-000001` 起跑（可选收尾），另一条 `t-000002` 没收到 end。"""
    root = tmp_path / f"ws-{'closed' if close_top else 'open'}"
    Store(root).init()
    _task(root, "t-000001", "done" if close_top else "running")
    _task(root, "t-000002", "running")
    SS.append(root, {"kind": "agent_run_start", "role": "M", "task_id": "t-000001",
                     "ts": TS}, sid=SID)
    SS.append(root, {"kind": "agent_run_start", "role": "D", "task_id": "t-000002",
                     "ts": "2026-12-11T00:01:00+08:00"}, sid=SID)
    if close_top:
        SS.append(root, {"kind": "agent_run_end", "role": "M", "task_id": "t-000001",
                         "stop_reason": "final",
                         "ts": "2026-12-11T00:05:00+08:00"}, sid=SID)
    return root


def _rows(root: pathlib.Path) -> tuple[list[dict], list[str], str]:
    running = [{"sid": SID, "task_id": "t-000001", "role": "M"},
               {"sid": SID, "task_id": "t-000002", "role": "D"}]
    problems, note = R._stale_loops_of(root, running)
    return running, problems, note


# ====================================================================== 正控
def test_an_unreadable_session_is_not_folded_into_a_false(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """正控：会话读盘抛异常 ⇒ `stale_loop=None` / `loop_state=unknown`（判不了）。"""
    root = _workspace(tmp_path, close_top=False)
    real = R.SS.read_session

    def _boom(*_a, **_k):
        raise OSError("judge: 会话读盘失败")

    monkeypatch.setattr(R.SS, "read_session", _boom)
    try:
        rows, problems, _note = _rows(root)
    finally:
        monkeypatch.setattr(R.SS, "read_session", real)
    for row in rows:
        assert row["stale_loop"] is None, row
        assert row["loop_state"] == "unknown", row
        assert row["host_alive"] is None, row
    assert problems and "判不了" in problems[0], problems


# ====================================================================== 反真空（两端）
def test_a_running_top_is_false_not_unknown(tmp_path: pathlib.Path) -> None:
    """反真空①：读得成的会话、顶趟还在跑 ⇒ `stale_loop=False` / `running`。"""
    rows, problems, _note = _rows(_workspace(tmp_path, close_top=False))
    assert problems == [], problems
    for row in rows:
        assert row["stale_loop"] is False, row
        assert row["loop_state"] == "running", row


def test_a_closed_top_is_stale_not_unknown(tmp_path: pathlib.Path) -> None:
    """反真空②：顶趟已收尾 ⇒ `stale_loop=True` / `stale`。"""
    rows, _problems, _note = _rows(_workspace(tmp_path, close_top=True))
    for row in rows:
        assert row["stale_loop"] is True, row
        assert row["loop_state"] == "stale", row


def test_the_four_loop_states_are_registered_once() -> None:
    """四档只登记一处；`unknown` 那一档在名单里（页面数词现算它）。"""
    assert R._LOOP_STATES == ("running", "inactive", "stale", "unknown"), R._LOOP_STATES
    assert set(R._LOOP_STATES) == {R.LOOP_STATE_RUNNING, R.LOOP_STATE_INACTIVE,
                                   R.LOOP_STATE_STALE, R.LOOP_STATE_UNKNOWN}


# ====================================================================== 另外两个读口
#: 坏行逐字（`read_session` 会把它收成一条坏行说明，不是整段丢掉）。
BAD_LINE = "{这一行不是合法 JSON"


def _append_bad_line(root: pathlib.Path) -> None:
    """往会话文件末尾追加一条坏行（走盘上那个真实落点，不手拼整份文件）。"""
    path = SS.session_path(root, SID)
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        f.write(BAD_LINE + "\n")


def test_the_snapshot_and_run_view_keep_the_third_state(tmp_path: pathlib.Path) -> None:
    """正控：`/api/state` 与 `/api/run` 的 `runs[]` 也认第三态（不只是 live 那一口）。

    顶趟已收尾、子循环没收到 end，而会话有坏行、又没有宿主 pid 登记 ⇒ 子循环那一行
    是 `None`（判不了）；顶趟那一行仍是 `False`（它自己有 end）。
    """
    root = _workspace(tmp_path, close_top=True)
    _append_bad_line(root)
    snap = W.snapshot(root)
    state_runs = {str(r.get("task_id")): r.get("stale_loop") for r in snap["runs"]}
    assert state_runs == {"t-000001": False, "t-000002": None}, state_runs
    view = R.run_view(root, SID)
    view_runs = {str(r.get("task_id")): r.get("stale_loop") for r in view["runs"]}
    assert view_runs == state_runs, (view_runs, state_runs)


def test_a_readable_session_is_still_judged_not_left_unknown(
        tmp_path: pathlib.Path) -> None:
    """反真空：读得成的会话照常判（顶趟已收尾 ⇒ 子循环 `True`，不是 `None`）。"""
    root = _workspace(tmp_path, close_top=True)
    snap = W.snapshot(root)
    state_runs = {str(r.get("task_id")): r.get("stale_loop") for r in snap["runs"]}
    assert state_runs == {"t-000001": False, "t-000002": True}, state_runs
    view = R.run_view(root, SID)
    view_runs = {str(r.get("task_id")): r.get("stale_loop") for r in view["runs"]}
    assert view_runs == state_runs, (view_runs, state_runs)
