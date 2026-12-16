# -*- coding: utf-8 -*-
"""子树停机作用面：只杀有主、无主只报不杀；全工作区仍清野（决策 8）。

判据分三层：
1. `stop_programs(task_ids=...)` 只对 `running`（有主在跑）动刀，`unowned` 逐项报在
   `programs`/notice 里、不调刀；空集 = 空子树；`task_ids=None` 保持全工作区。
2. `kill_registered(task_ids=...)` 同口径：登记体没有 `task_id` 的旧登记也不杀。
3. `conductor.stop(force=True, root_task_id=A)` 把子树编号集合传给两处（不再全工作区杀）。
"""
from __future__ import annotations

import pathlib
import types

from agentflow import stopctl
from agentflow.conductor import Conductor
from agentflow.store import Store
from agentflow.tools import build_registry


ROW_A = {"timer_id": "tm-000001", "program": "pA", "pid": 111, "state": "pending",
         "task_id": "t-A", "alive": True, "owner": "t-A"}
ROW_B = {"timer_id": "tm-000002", "program": "pB", "pid": 222, "state": "pending",
         "task_id": "", "alive": True, "owner": ""}


def _fake_programs_of(_root, *, task_ids=None):
    scope = None if task_ids is None else {str(t) for t in task_ids if str(t)}
    running = [dict(ROW_A)] if (scope is None or "t-A" in scope) else []
    unowned = [dict(ROW_B)]
    return {"checked": True, "reason": "", "rows": [dict(ROW_A), dict(ROW_B)],
            "running": running, "unowned": unowned, "unowned_count": 1,
            "running_count": len(running),
            "orphans": {"no_timer": [], "finished_but_alive": [], "pid_reused": []},
            "orphan_count": 0, "no_pid": [], "scope": sorted(scope) if scope else []}


def _wire_stop_programs(monkeypatch):
    knifed: list[tuple[int, bool]] = []
    monkeypatch.setattr(stopctl, "_programs_of", _fake_programs_of)
    monkeypatch.setattr(stopctl, "_program_knife",
                        lambda pid, *, force: (knifed.append((pid, force)) or
                                               {"via": "probe", "sent": True, "why": ""}))
    monkeypatch.setattr(stopctl, "_wait_gone_many", lambda pids, seconds, *, purpose: 0.0)
    monkeypatch.setattr(stopctl, "alive", lambda pid: False)
    monkeypatch.setattr(stopctl, "_finish_killed", lambda _root, timer_id, *, note: (
        types.SimpleNamespace(exit_code=0), "probe-finished", {"woken": 0, "watching": 0}))
    return knifed


def test_a_scoped_stop_kills_only_owned_programs_and_reports_unowned(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    knifed = _wire_stop_programs(monkeypatch)
    got = stopctl.stop_programs(tmp_path, force=True, why="测试子树停", task_ids={"t-A"})
    assert knifed == [(111, True)], knifed
    assert got["killed"] == 1 and got["running"] == 1, got
    assert got["out_of_scope"] == 1 and got["scoped"] is True, got
    skipped = [e for e in got["programs"] if e["status"] == "out_of_scope"]
    assert [str(e["timer_id"]) for e in skipped] == ["tm-000002"], got["programs"]
    assert skipped[0]["pid"] == 222 and skipped[0]["task_id"] == "", skipped
    assert "无主" in str(got["notice"]) and "未动" in str(got["notice"]), got["notice"]
    assert "全工作区停机" in str(got["notice"]), got["notice"]


def test_an_empty_subtree_stops_nothing(tmp_path: pathlib.Path, monkeypatch) -> None:
    knifed = _wire_stop_programs(monkeypatch)
    got = stopctl.stop_programs(tmp_path, force=True, why="测试空子树", task_ids=set())
    assert knifed == [], knifed
    assert got["killed"] == 0 and got["running"] == 0, got
    assert got["out_of_scope"] == 1, got
    assert "无主" in str(got["notice"]) and "未动" in str(got["notice"]), got["notice"]
    assert "强停杀了" not in str(got["notice"]), got["notice"]


def test_the_whole_workspace_stop_still_kills_unowned(tmp_path: pathlib.Path,
                                                      monkeypatch) -> None:
    knifed = _wire_stop_programs(monkeypatch)
    got = stopctl.stop_programs(tmp_path, force=True, why="测试全停")
    assert knifed == [(111, True), (222, True)], knifed
    assert got["killed"] == 2 and got["out_of_scope"] == 0, got
    assert got["scoped"] is False, got
    assert "强停杀了 2 个程序" in str(got["notice"]), got["notice"]
    # 反真空：把桶过滤改回去时会有 `out_of_scope` 条目 ⇒ 上面 `task_ids={"t-A"}` 那条必红。
    # 全工作区这一条同时钉住"清野能力还在"。


def test_kill_registered_scopes_to_task_ids_and_skips_unowned(tmp_path: pathlib.Path,
                                                               monkeypatch) -> None:
    stopctl.register_pid(tmp_path, "E", "a", pid=111, task_id="t-A")
    stopctl.register_pid(tmp_path, "E", "b", pid=222, task_id="t-B")
    stopctl.register_pid(tmp_path, "E", "u", pid=333)       # 旧登记：没有 task_id
    live = {111, 222, 333}
    monkeypatch.setattr(stopctl, "alive", lambda pid: int(pid) in live)
    killed: list[int] = []
    monkeypatch.setattr(stopctl, "kill_tree",
                        lambda pid, timeout=60: (killed.append(int(pid)) or
                                                 {"pid": int(pid), "killed": True,
                                                  "via": "taskkill", "detail": "ok"}))
    got = stopctl.kill_registered(tmp_path, task_ids={"t-A"}, prefer_job=False)
    assert killed == [111], killed
    assert got["requested"] == [111] and got["killed"] == 1, got
    assert got["out_of_scope_count"] == 2, got
    assert sorted(int(x["pid"]) for x in got["out_of_scope"]) == [222, 333], got
    # A 的登记被注销；B 与无主的登记还在（kill 没碰它们）。
    assert not stopctl.pid_path(tmp_path, "E", "a", task_id="t-A").is_file()
    assert stopctl.pid_path(tmp_path, "E", "b", task_id="t-B").is_file()
    assert stopctl.pid_path(tmp_path, "E", "u").is_file()


def test_kill_registered_without_scope_still_takes_everything(tmp_path: pathlib.Path,
                                                                monkeypatch) -> None:
    stopctl.register_pid(tmp_path, "E", "a", pid=111, task_id="t-A")
    stopctl.register_pid(tmp_path, "E", "b", pid=222, task_id="t-B")
    stopctl.register_pid(tmp_path, "E", "u", pid=333)
    monkeypatch.setattr(stopctl, "alive", lambda pid: int(pid) in {111, 222, 333})
    monkeypatch.setattr(stopctl, "kill_tree",
                        lambda pid, timeout=60: {"pid": int(pid), "killed": True,
                                                 "via": "taskkill", "detail": "ok"})
    got = stopctl.kill_registered(tmp_path, prefer_job=False)
    assert got["requested"] == [111, 222, 333], got
    assert got["out_of_scope_count"] == 0, got


def _wired(tmp_path: pathlib.Path):
    ws = tmp_path / "ws"
    (ws / "data").mkdir(parents=True)
    st = Store(ws)
    st.init()
    c = Conductor(st)
    reg = build_registry(store=st, conductor=c).registry
    return ws, st, c, reg


def _child(cond: Conductor, parent: str, *, role: str, key: str) -> str:
    return cond._write_new_row({
        "task_id": "", "role": role, "action": "run_once", "called_by": "M",
        "parent_task_id": parent, "depth": 2, "input_key": key,
        "status": "running", "outcome": None, "refusal_reason": None,
        "instance": "", "detail": "一个子代理", "error": None,
        "started_at": "2026-10-09T00:00:00+08:00", "ended_at": None,
        "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
    }, note="start:%s.run_once" % role)


def test_force_subtree_stop_passes_the_subtree_scope_to_both_killers(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    ws, _st, c, reg = _wired(tmp_path)
    top = c.open_top_level_run("M", "顶趟")
    a = _child(c, top, role="D", key="scope@a")
    b = _child(c, top, role="D", key="scope@b")
    a_child = _child(c, a, role="G", key="scope@a-child")
    seen: dict[str, tuple[str, dict]] = {}

    def fake_kill(root, **kw):
        seen["kill"] = (str(root), dict(kw))
        return {"requested": [], "results": [], "killed": 0, "kept": [],
                "failed": [], "excluded": kw.get("exclude_pid"),
                "out_of_scope": [], "out_of_scope_count": 0}

    def fake_programs(root, **kw):
        seen["programs"] = (str(root), dict(kw))
        return {"checked": True, "programs": [], "notice": ""}

    monkeypatch.setattr(stopctl, "kill_registered", fake_kill)
    monkeypatch.setattr(stopctl, "stop_programs", fake_programs)
    res = reg.call("conductor.stop", role="M", reason="user", force=True,
                   root_task_id=a)
    assert res.ok, res.error or res.data
    expected = {a, a_child}
    assert seen["kill"][1].get("task_ids") == expected, seen["kill"]
    assert seen["programs"][1].get("task_ids") == expected, seen["programs"]
    assert seen["kill"][1].get("exclude_pid") is not None, seen["kill"]
    assert b not in expected
