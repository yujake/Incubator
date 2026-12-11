# -*- coding: utf-8 -*-
"""D3 + D9：停滞 / 在飞按「这一趟」判，最后活动取 max(step, llm_call)，三态不许并存矛盾。

## 判据（成对）

| # | 形态 | 断言 |
|---|---|---|
| ① 正控 | 同一实例两件活：先一件 `running` 且久未动，后一件 `done` | 节点 `run_task_id` = 后一件、`status=done`、`state=silent`、`stalled=False`；“疑似停滞”不许盖在同名实例上 |
| ② 正控 | 当前 bind 的那一趟仍 `running`，最后 step 76 分钟前、最后 llm_call 74.5 分钟前 | `stalled=True`；`stalled_sec` 从 llm_call 起算（4470，不是 4560）；`last_activity_kind=llm_call`；理由里点名 llm_call |
| ③ 反真空 | 把「按当前 bind」换回「名下最久没动的那一件」 | ① 的断言必须变红（节点又显示停滞） |
| ④ 正控 + 反真空 | 同一节点 `state=flying` 与 `status=done` 不许并存 | 正控：真读数没有这一对；反真空：把 status 换回 `tasks[-1]` 的旧口径、state 仍按另一趟 ⇒ 判据响 |
| ⑤ D9 | 宿主 pid 活着、这一趟的步心跳超过租约 | `unclosed_inactive=1`、`unclosed_running=0`；行 `loop_state=inactive`、`stale_loop=False`（它不是“已不在跑”，也不是“仍在跑”） |
| ⑥ D9 反真空 | 把心跳改回租约内 | `loop_state=running`、`unclosed_inactive=0` |
| ⑦ D9 另一头 | 登记的宿主 pid 不在 | `loop_state=stale`、`unclosed_stale=1`（只有这一档说“已不在跑”） |

页面那一半：`ui/src/pages/Live.tsx` 必须把 `unclosed_inactive` 上屏、行尾按 `loop_state`
分档；`rosterTree.stalledTag` 必须读 `last_activity_kind`（两者差 90 秒时看得见是 llm_call）。

真机取证（只读）：`temp/v1-stall/REPORT.md`。夹具只造读数需要的盘上事实，不跑模型。
"""
from __future__ import annotations

import json
import os
import pathlib
import time
from typing import Any

import pytest

from agentflow import schema as S
from agentflow import sessions as SS
from agentflow import stopctl as SC
from agentflow.store import Store
from agentflow.webui import readers as R

#: 冻结的读数时刻（与真机报告复核那一拍一致：21:26:43 是 4953 秒那一拍；
#: 这里用 21:20:10 让 ① 的 76 分钟与 ② 的 74.5 分钟都可复算）。
NOW = "2026-12-10T21:20:10+08:00"

OWNER = "t-000041"
BIRTH = "t-000042"
LATER = "t-000043"
SID = "2026-12-10"

STEP_BIRTH = "2026-12-10T20:04:10+08:00"
LLM_BIRTH = "2026-12-10T20:05:40+08:00"
STEP_LATER = "2026-12-10T20:10:44+08:00"
LLM_LATER = "2026-12-10T20:11:17+08:00"

REPO = pathlib.Path(__file__).resolve().parents[1]
LIVE_TSX = REPO / "ui" / "src" / "pages" / "Live.tsx"
LIVE_LOOPS_TS = REPO / "ui" / "src" / "liveLoops.ts"
ROSTER_TREE = REPO / "ui" / "src" / "rosterTree.ts"


# ====================================================================== 冻结时钟
@pytest.fixture
def frozen(monkeypatch: pytest.MonkeyPatch) -> None:
    """钉死读数那一刻（`conductor` / `readers` 都走 `schema.now_iso`）。"""
    monkeypatch.setattr(S, "now_iso", lambda: NOW)


# ====================================================================== 夹具体
def _task(root: pathlib.Path, tid: str, role: str, status: str, *,
          parent: str = OWNER, started: str = "2026-12-10T19:56:57+08:00",
          ended: str | None = None) -> None:
    """写一行 `tasks` 台账（代理行；`running` 不带终态时间）。"""
    with Store(root).tx("tasks", actor="fixture", note="judge:d3-d9") as tx:
        tx.upsert("tasks", S.Task(
            task_id=tid, role=role, action="run",
            called_by="user" if not parent else "M",
            parent_task_id=(parent or None),
            depth=1 if not parent else 2, status=status,
            outcome=("ok" if status == "done" else None),
            detail=f"夹具：{tid} 的这一趟",
            input_key=f"{role}.run", started_at=started,
            ended_at=(ended if ended is not None
                      else (started if status == "done" else None)),
        ).to_dict())


def _write_jsonl(path: pathlib.Path, lines: list[dict[str, Any]]) -> None:
    """按项目纪律写 JSONL（`newline="\\n"`；不靠平台默认换行）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    body = "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n"
                   for row in lines)
    path.write_text(body, encoding="utf-8", newline="\n")


def _roster(root: pathlib.Path, *, second_bind: bool = True) -> None:
    """B5 名下的 V1：出生号 `t-000042`，可选第二条 bind（`t-000043`）。"""
    _write_jsonl(root / "out" / "roster" / f"{OWNER}.jsonl", [{
        "at": "2026-12-10T19:56:57+08:00", "kind": "add", "name": "V1", "role": "V",
        "owner": OWNER, "first_task_id": BIRTH, "task_id": BIRTH, "seq": 1,
    }])
    binds = [{"at": "2026-12-10T19:56:57+08:00", "first": True, "kind": "bind",
              "name": "V1", "owner": OWNER, "role": "V", "task_id": BIRTH, "seq": 1}]
    if second_bind:
        binds.append({"at": "2026-12-10T20:07:59+08:00", "kind": "bind",
                      "name": "V1", "owner": OWNER, "role": "V",
                      "task_id": LATER, "seq": 2})
    _write_jsonl(root / "out" / "roster" / f"{OWNER}-index.jsonl", binds)


def _steps(root: pathlib.Path, tid: str, stamps: list[tuple[int, str]]) -> None:
    """一个台账号的步落痕（一行一步；读侧取最后一行）。"""
    _write_jsonl(root / "out" / "steps" / f"{tid}.jsonl", [
        {"at": at, "role": "V", "sid": SID, "step": step, "task_id": tid}
        for step, at in stamps])


def _llm(root: pathlib.Path, tid: str, at: str) -> None:
    """会话里最后一条 `llm_call`（它可能没有对应的 step 行 —— D3 的第二半）。"""
    SS.append(root, {"kind": "llm_call", "role": "V", "task_id": tid, "ts": at,
                     "note": "fixture:llm"}, sid=SID)


def _two_runs(root: pathlib.Path) -> pathlib.Path:
    """① 的形态：同一个 V1 先接了 `t-000042`（停住、仍 running），后接 `t-000043`（已 done）。"""
    Store(root).init()
    _task(root, OWNER, "B", "done", parent="",
          started="2026-12-10T19:37:50+08:00", ended="2026-12-10T20:12:30+08:00")
    _task(root, BIRTH, "V", "running", started="2026-12-10T19:56:57+08:00")
    _task(root, LATER, "V", "done", started="2026-12-10T20:07:17+08:00",
          ended="2026-12-10T20:11:17+08:00")
    _roster(root, second_bind=True)
    _steps(root, BIRTH, [(9, "2026-12-10T20:03:04+08:00"), (10, STEP_BIRTH)])
    _steps(root, LATER, [(8, "2026-12-10T20:10:18+08:00"), (9, STEP_LATER)])
    _llm(root, BIRTH, LLM_BIRTH)
    _llm(root, LATER, LLM_LATER)
    return root


def _one_run(root: pathlib.Path) -> pathlib.Path:
    """② 的形态：V1 当前 bind 的那一趟仍是 `running`，最后活动在 74.5 分钟前。"""
    Store(root).init()
    _task(root, OWNER, "B", "done", parent="",
          started="2026-12-10T19:37:50+08:00", ended="2026-12-10T20:12:30+08:00")
    _task(root, BIRTH, "V", "running", started="2026-12-10T19:56:57+08:00")
    _roster(root, second_bind=False)
    _steps(root, BIRTH, [(9, "2026-12-10T20:03:04+08:00"), (10, STEP_BIRTH)])
    _llm(root, BIRTH, LLM_BIRTH)
    return root


def _node(face: dict[str, Any], code: str) -> dict[str, Any]:
    """名册面里编码为 `code` 的那个节点（找不到 ⇒ 判据当场说清）。"""
    for node in face.get("nodes") or []:
        if str(node.get("code") or "") == code:
            return dict(node)
    raise AssertionError(f"名册面里没有编码 {code} 的节点："
                         f"{[n.get('code') for n in face.get('nodes') or []]}")


def _problems_one(face: dict[str, Any]) -> list[str]:
    """① 的判据本体：同一个实例两件活、后一件在跑 ⇒ 节点不许显示「停滞 / 在飞」。"""
    node = _node(face, BIRTH)
    problems: list[str] = []
    if node.get("run_task_id") != LATER:
        problems.append(f"「这一趟」不是当前 bind 的 {LATER}：{node.get('run_task_id')!r}")
    if node.get("status") != "done":
        problems.append(f"status 不是这一趟的 done：{node.get('status')!r}")
    if node.get("state") != "silent":
        problems.append(f"这一趟已收工 ⇒ state 该是 silent：{node.get('state')!r}")
    if node.get("stalled") is not False:
        problems.append(f"后一件活刚收工，节点却标了停滞：{node.get('stalled')!r}")
    return problems


def _problems_no_contradiction(face: dict[str, Any]) -> list[str]:
    """④ 的判据本体：`state=flying` 与 `status=done` 不许出现在同一节点上。"""
    problems: list[str] = []
    for node in face.get("nodes") or []:
        state = str(node.get("state") or "")
        status = str(node.get("status") or "")
        if state == "flying" and status in ("done", "cancelled", "failed"):
            problems.append(f"{node.get('code')} 同时印 state={state} / status={status}"
                            "（说的是两件不同的活）")
    return problems


# ====================================================================== ① 正控
def test_one_instance_two_runs_the_later_one_owns_the_reading(
        tmp_path: pathlib.Path, frozen: None) -> None:
    """① 正控（要修的）：后一件在跑 ⇒ 节点不许显示停滞，state 与 status 指同一件活。"""
    face = R.roster_face(_two_runs(tmp_path / "ws"))
    assert _problems_one(face) == [], _problems_one(face)
    assert _problems_no_contradiction(face) == [], _problems_no_contradiction(face)


# ====================================================================== ③ 反真空
def test_the_old_max_over_runs_turns_criterion_one_red(
        tmp_path: pathlib.Path, frozen: None, monkeypatch: pytest.MonkeyPatch) -> None:
    """③ 反真空：把「按当前 bind」换回「名下最久没动的那一件」⇒ ① 必须红。"""
    root = _two_runs(tmp_path / "ws")
    assert _problems_one(R.roster_face(root)) == [], "前提：真读口是绿的"

    # 改前那一份：节点取「名下 stalled_sec 最大的那一件」（这里就是先停住的 BIRTH）。
    monkeypatch.setattr(R, "_roster_this_run",
                        lambda task_ids, **kw: (BIRTH, R.ROSTER_RUN_ADDRESS))
    face = R.roster_face(root)
    problems = _problems_one(face)
    assert problems, "把这一趟换回最久没动的那一件之后，① 判据没响"
    assert any("停滞" in one for one in problems), problems


# ====================================================================== ④ 反真空
def test_state_and_status_from_two_different_runs_is_reported(
        tmp_path: pathlib.Path, frozen: None, monkeypatch: pytest.MonkeyPatch) -> None:
    """④ 反真空：state 按另一趟、status 换回 `tasks[-1]` ⇒ 矛盾必须被点名。

    这正是改前的形状（`readers.py` 节点聚合：state 取最活跃、status 取 tasks[-1]）。
    """
    root = _two_runs(tmp_path / "ws")
    assert _problems_no_contradiction(R.roster_face(root)) == [], "前提：真读口是绿的"

    monkeypatch.setattr(R, "_roster_this_run",
                        lambda task_ids, **kw: (BIRTH, R.ROSTER_RUN_ADDRESS))
    monkeypatch.setattr(R, "_roster_current_reading",
                        lambda readings, run_id: (readings[-1] if readings else {}))
    problems = _problems_no_contradiction(R.roster_face(root))
    assert problems, "state 与 status 来自两趟活时，④ 判据没响"
    assert any("state=flying" in one and "status=done" in one for one in problems), problems


# ====================================================================== ② 正控
def test_the_stall_seconds_start_at_the_last_activity(
        tmp_path: pathlib.Path, frozen: None) -> None:
    """② 正控：这一趟无活动 ⇒ 显示停滞，秒数从最后活动（llm_call）起算，并点名它。"""
    face = R.roster_face(_one_run(tmp_path / "ws"))
    node = _node(face, BIRTH)
    assert node["state"] == "flying", node
    assert node["stalled"] is True, node
    # 21:20:10 − 20:05:40 = 4470 秒（74.5 分钟）；若从步落痕 20:04:10 起算会是 4560。
    assert node["stalled_sec"] == pytest.approx(4470.0, abs=1.0), node
    assert node["last_activity_kind"] == "llm_call", node
    assert node["last_activity_at"] == LLM_BIRTH, node
    reason = str(node["stalled_reason"])
    for token in ("最近一步在", "llm_call", "20:05:40", "分钟没有新步"):
        assert token in reason, (token, reason)


# ====================================================================== ⑤⑥⑦ D9
def _loop_workspace(tmp_path: pathlib.Path, *, heartbeat_age: float | None,
                    host_pid: int | None) -> pathlib.Path:
    """一个「有 start 没 end」的循环；`host_pid` 给了就登记（活进程）。"""
    root = tmp_path / "ws"
    Store(root).init()
    SS.append(root, {"kind": "agent_run_start", "role": "D", "task": "子循环",
                     "task_id": "t-000002", "ts": "2026-12-10T19:56:57+08:00"}, sid=SID)
    path = root / "out" / "steps" / "t-000002.jsonl"
    _write_jsonl(path, [{"at": "2026-12-10T20:04:10+08:00", "role": "D", "sid": SID,
                         "step": 3, "task_id": "t-000002"}])
    if heartbeat_age is not None:
        stamp = time.time() - float(heartbeat_age)
        os.utime(path, (stamp, stamp))
    if host_pid is not None:
        SC.register_pid(root, "D", SID, pid=host_pid, task_id="t-000002")
    return root


def _loop_problems(live: dict[str, Any]) -> list[str]:
    """D9 的判据本体：三档不许折平，总数 = 三档之和。"""
    problems: list[str] = []
    running = live.get("unclosed_running")
    inactive = live.get("unclosed_inactive")
    stale = live.get("unclosed_stale")
    total = live.get("unclosed_loops")
    if None in (running, inactive, stale, total):
        return [f"三档或总数有一格是 None：{running}/{inactive}/{stale}/{total}"]
    if total != running + inactive + stale:
        problems.append(f"总数 != 三档之和：{total} != {running}+{inactive}+{stale}")
    for row in live.get("running") or []:
        if str(row.get("loop_state") or "") not in {"running", "inactive"}:
            problems.append(f"running 行的 loop_state 不是 running/inactive：{row!r}")
        if row.get("loop_state") == "inactive" and row.get("stale_loop") is not False:
            problems.append(f"未收口的行被标成已不在跑：{row!r}")
    return problems


def test_a_live_host_with_a_silent_loop_is_unclosed_not_flying(
        tmp_path: pathlib.Path) -> None:
    """⑤ 正控：宿主 pid 活着、这一趟心跳超过租约 ⇒ 未收口（既不是“已退出”，也不是“仍在跑”）。"""
    live = R.live_face(_loop_workspace(tmp_path, heartbeat_age=3600.0,
                                       host_pid=os.getpid()))
    row = next((dict(r) for r in live["running"]
                if str(r.get("task_id")) == "t-000002"), {})
    assert row, live
    assert row["host_alive"] is True, row
    assert row["stale_loop"] is False, row
    assert row["loop_state"] == R.LOOP_STATE_INACTIVE, row
    assert live["unclosed_inactive"] == 1, live
    assert live["unclosed_running"] == 0, live
    assert live["unclosed_loops"] == 1, live
    assert _loop_problems(live) == [], _loop_problems(live)


def test_a_fresh_heartbeat_is_still_running(tmp_path: pathlib.Path) -> None:
    """⑥ 反真空：把心跳改回租约内 ⇒ 同一行必须回到「仍在跑」，未收口归零。"""
    live = R.live_face(_loop_workspace(tmp_path, heartbeat_age=30.0,
                                       host_pid=os.getpid()))
    row = next((dict(r) for r in live["running"]
                if str(r.get("task_id")) == "t-000002"), {})
    assert row["loop_state"] == R.LOOP_STATE_RUNNING, row
    assert live["unclosed_inactive"] == 0, live
    assert live["unclosed_running"] == 1, live


def test_a_dead_host_is_the_only_stale_bucket(tmp_path: pathlib.Path) -> None:
    """⑦ 另一头：登记的宿主 pid 不在 ⇒ 只有这一档说“已不在跑”。"""
    live = R.live_face(_loop_workspace(tmp_path, heartbeat_age=3600.0,
                                       host_pid=999_999_999))
    row = next((dict(r) for r in live["stale_rows"]
                if str(r.get("task_id")) == "t-000002"), {})
    assert row, live
    assert row["stale_loop"] is True and row["loop_state"] == R.LOOP_STATE_STALE, row
    assert live["unclosed_stale"] == 1, live
    assert live["unclosed_inactive"] == 0, live
    assert live["answer"] == "没有", live


# ====================================================================== 页面口径
def test_the_page_shows_the_third_bucket_and_the_activity_kind() -> None:
    """页面那一半：D9 的第三档上屏；停滞悬停读最后活动是哪一种。"""
    live = LIVE_TSX.read_text(encoding="utf-8")
    loops = LIVE_LOOPS_TS.read_text(encoding="utf-8")
    assert "unclosed_inactive" in live, "「在飞」页没读 `unclosed_inactive`"
    assert "未收口（进程在但这一趟已无活动）" in loops, loops
    assert "loop_state" in loops, "行尾没有按 loop_state 分档（未收口的行会被画成在飞）"
    tree = ROSTER_TREE.read_text(encoding="utf-8")
    assert "last_activity_kind" in tree, "停滞悬停没读最后活动是哪一种（step / llm_call）"
    assert "llm_call" in tree, "停滞悬停没点名 llm_call 这一种活动"
