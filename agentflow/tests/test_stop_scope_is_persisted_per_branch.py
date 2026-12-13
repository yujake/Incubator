# -*- coding: utf-8 -*-
"""A（2026-12-12）：停机开关的作用面必须落盘（多支并列），读侧按清单判每一支。

## 现场（真机 `projects/my-research-3`，只读取证见 `temp/myres3-failures/REPORT.md` §2）

15:21:27 M 写了 `.agentflow-stop`（`root_task_id=t-000003`，`by=M`，`reason=deadline`）；
16:30 又停了一支（`scope=t-000659`），而 `request_stop_detail` 当时是"先到先得"⇒
开关文件一个字节都没变。于是盘上留下两处互相矛盾的读数：开关说"只管 t-000003"，
任务行 detail 说"因只停 t-000659 那一支而终止"。D3 自己的 `notes` 反复写
"这把开关只管 t-000003 那一支，我不在那一支里"，而它那一行正是被 scope=t-000659
的 `dispose` 收掉的。

## 判据（正控 3 / 负控 1 / 反真空 1）

正控①：连续停两支 ⇒ 两次 scope 都读得出来（`root_task_ids` 两支都在、每支各有一条
        落盘留痕，第二支的 reason/by 是自己的）；
正控②：同一 scope 停两次 ⇒ 幂等（清单不新增一条、开关文件逐字节不变）；
正控③：旧格式负载（只有 `root_task_id` 一格、没有清单/留痕）仍读成"只管那一支" ——
        兼容读的是格式，不是"先到先得"的旧语义：读侧按清单判，
        `stop_hits` 对那一支里的循环给停、对别的支给不停。
负控①：清单里没有我这一支 ⇒ 不停（子树开关不许变成全停）。
反真空：把写入改回"先到先得"⇒ 正控① 红（第二支在盘上读不出来）。
"""
from __future__ import annotations

import json
import pathlib
from typing import Any

from agentflow import stopctl
from agentflow.agent_loop import AgentLoop, LoopRun
from agentflow.conductor import Conductor, LocalBackend
from agentflow.store import Store

SID = "stop-scope"


def _env(tmp_path: pathlib.Path):
    ws = tmp_path / "ws"
    st = Store(ws)
    st.init()
    cond = Conductor(st, policy=None, backend=LocalBackend({}))
    top = cond.open_top_level_run("M", "顶趟")
    return st, cond, ws, top


def _child(cond: Conductor, parent: str, *, role: str, key: str) -> str:
    return cond._write_new_row({
        "task_id": "", "role": role, "action": "run_once", "called_by": "M",
        "parent_task_id": parent, "depth": 2, "input_key": key, "status": "running",
        "outcome": None, "refusal_reason": None, "instance": "", "detail": "一个子代理",
        "error": None, "started_at": "2026-12-12T00:00:00+08:00", "ended_at": None,
        "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
    }, note="start:%s.run_once" % role)


def _loop(ws: pathlib.Path, cond: Conductor, *, task_id: str, role: str = "D",
          parent: str = "") -> AgentLoop:
    loop = AgentLoop(role=role, session_root=ws, registry=None, seam=None, conductor=cond,
                     sid=SID, store=None, max_steps=1, auto_secretary=False)
    loop.my_task_id = task_id
    loop.parent_task_id = parent
    return loop


def _stop_tool(cond: Conductor, *, scope: str, reason: str = "deadline") -> Any:
    from agentflow.tools import build_registry

    reg = build_registry(store=cond.store, conductor=cond).registry
    return reg.call("conductor.stop", role="M", reason=reason, notify=False,
                    drain_sec=0, root_task_id=scope)


def _two_branches(cond: Conductor, top: str) -> tuple[str, str]:
    d1 = _child(cond, top, role="D", key="scope@d1")
    e1 = _child(cond, d1, role="E", key="scope@e1")
    assert e1
    d3 = _child(cond, top, role="D", key="scope@d3")
    return d1, d3


# ------------------------------------------------------------------ 正控①


def test_two_stops_on_different_branches_are_both_on_disk(tmp_path: pathlib.Path):
    """正控①：连续停两支 ⇒ 两次 scope 都读得出来，且各有自己的留痕。

    这是"第二个停不许被静默吞掉"的正面：清单里两支都在，第二支的 reason 是
    它自己那一次请求的（不是第一次那份）。
    """
    _st, cond, ws, top = _env(tmp_path)
    d1, d3 = _two_branches(cond, top)

    first = _stop_tool(cond, scope=d1)
    assert first.ok is True, first.error
    state1 = stopctl.read_stop(ws)
    assert stopctl.stop_scopes(state1) == [d1], state1

    second = _stop_tool(cond, scope=d3, reason="budget")
    assert second.ok is True, second.error
    state2 = stopctl.read_stop(ws)
    assert stopctl.stop_scopes(state2) == [d1, d3], state2

    # 每一支都有自己的落盘留痕：第二支的 reason 是它自己那一次的，不是第一次那份。
    log = {e["root_task_id"]: e for e in state2["scope_log"]}
    assert set(log) == {d1, d3}, log
    assert log[d1]["reason"] == "deadline", log[d1]
    assert log[d3]["reason"] == "budget", log[d3]
    assert log[d3]["at"] and log[d3]["by"] == "M", log[d3]

    # 读侧：两支都"管我"，第三支（不在清单里）"不管我"。
    other = _child(cond, top, role="G", key="scope@g")
    hits_d3 = stopctl.stop_hits(state2, task_id=d3,
                                inside=lambda rid, tid: cond.inside_subtree(rid, tid))
    assert hits_d3["checked"] and hits_d3["applies"] and hits_d3["matched"] == d3, hits_d3
    hits_d1 = stopctl.stop_hits(state2, task_id=d1,
                                inside=lambda rid, tid: cond.inside_subtree(rid, tid))
    assert hits_d1["applies"] and hits_d1["matched"] == d1, hits_d1
    hits_other = stopctl.stop_hits(state2, task_id=other,
                                   inside=lambda rid, tid: cond.inside_subtree(rid, tid))
    assert hits_other["checked"] and not hits_other["applies"]
    assert hits_other["decided"] is True, hits_other

    # 两处读数不再互相矛盾：开关说管两支，两次 dispose 收的行分别属于这两支。
    closed = set((first.data or {}).get("disposed", {}).get("closed") or ())
    assert d1 in closed, closed
    closed2 = set((second.data or {}).get("disposed", {}).get("closed") or ())
    assert d3 in closed2, closed2


def test_the_second_scope_is_decided_by_its_own_reading(tmp_path: pathlib.Path):
    """正控①的读侧那一半：第二支的循环读到"我在里面"，不再读成"我不在那一支里"。"""
    _st, cond, ws, top = _env(tmp_path)
    d1, d3 = _two_branches(cond, top)
    assert _stop_tool(cond, scope=d1).ok is True
    assert _stop_tool(cond, scope=d3).ok is True

    run = LoopRun(role="D", task="t")
    assert _loop(ws, cond, task_id=d3, parent=top)._user_stop_reason(run) == "stop_file"
    assert not [n for n in run.notes if "我不在那一支里" in n], run.notes

    # 逐支撤：d3 那一支的根撤走自己那一支之后，d1 那一支仍在清单里（不许被连坐）。
    state = stopctl.read_stop(ws)
    assert stopctl.stop_scopes(state) == [d1], state
    hist = stopctl.stop_history(ws, limit=10)
    consumed = [h for h in hist if h.get("consumed_scope") == d3]
    assert consumed and consumed[-1]["deletion_state"] == "scope_consumed", consumed


# ------------------------------------------------------------------ 正控②


def test_the_same_scope_twice_changes_nothing(tmp_path: pathlib.Path):
    """正控②：同一 scope 停两次 ⇒ 幂等（清单不新增、文件逐字节不变）。"""
    _st, cond, ws, top = _env(tmp_path)
    d1, _d3 = _two_branches(cond, top)
    assert _stop_tool(cond, scope=d1).ok is True
    path = stopctl.stop_path(ws)
    before = path.read_bytes()
    state_before = stopctl.read_stop(ws)

    again = _stop_tool(cond, scope=d1)
    assert again.ok is True, again.error
    assert path.read_bytes() == before, "同一支再停一次不许改开关文件"
    after = stopctl.read_stop(ws)
    assert stopctl.stop_scopes(after) == [d1]
    assert len(after["scope_log"]) == len(state_before["scope_log"]) == 1


# ------------------------------------------------------------------ 正控③（兼容读）


def test_an_old_payload_still_means_that_one_branch(tmp_path: pathlib.Path):
    """正控③：旧格式负载（只有 `root_task_id`）仍是"只管那一支"，但读法不是先到先得。

    兼容的是格式，不是旧语义：`stop_scopes` 把它补成一条清单、`stop_hits` 按那一支判。
    """
    _st, cond, ws, top = _env(tmp_path)
    d1, d3 = _two_branches(cond, top)
    legacy = {"reason": "deadline", "by": "M", "force": False,
              "at": "2026-12-12T15:21:27+08:00", "sid": SID,
              "path": str(stopctl.stop_path(ws)), "root_task_id": d1}
    stopctl.stop_path(ws).write_text(
        json.dumps(legacy, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8", newline="\n")

    state = stopctl.read_stop(ws)
    assert state is not None
    scope = stopctl.stop_scope(state)
    assert scope["scope"] == "subtree" and scope["root_task_id"] == d1, scope
    assert scope["root_task_ids"] == [d1], scope
    inside = lambda rid, tid: cond.inside_subtree(rid, tid)  # noqa: E731
    assert stopctl.stop_hits(state, task_id=d1, inside=inside)["applies"] is True
    assert stopctl.stop_hits(state, task_id=d3, inside=inside)["applies"] is False

    # 逐支撤之后文件真的没了（只剩这一支 ⇒ 老路：删文件 + 墓碑），历史带 root_task_id。
    run = LoopRun(role="D", task="t")
    assert _loop(ws, cond, task_id=d1, parent=top)._user_stop_reason(run) == "stop_file"
    assert stopctl.read_stop(ws) is None
    assert [h.get("root_task_id") for h in stopctl.stop_history(ws, limit=5)] == [d1]


# ------------------------------------------------------------------ 负控①


def test_a_scope_outside_the_list_does_not_stop_me(tmp_path: pathlib.Path):
    """负控①：清单里没有我这一支 ⇒ 不停（子树开关不许变成全停）。"""
    _st, cond, ws, top = _env(tmp_path)
    d1, _d3 = _two_branches(cond, top)
    other = _child(cond, top, role="G", key="scope@g")
    assert _stop_tool(cond, scope=d1).ok is True
    run = LoopRun(role="G", task="t")
    assert _loop(ws, cond, task_id=other, parent=top, role="G")._user_stop_reason(run) == ""
    assert run.notes and "不在那一支里" in run.notes[-1], run.notes
    assert stopctl.read_stop(ws) is not None


# ------------------------------------------------------------------ 反真空


def test_first_wins_would_swallow_the_second_scope(tmp_path: pathlib.Path,
                                                   monkeypatch) -> None:
    """反真空：把写入改回"先到先得" ⇒ 正控① 的红（第二支在盘上读不出来）。

    这不是"模拟用户操作"：它把 `request_stop_detail` 换成改前那一份实现
    （已有开关就原样返回），于是第二次停一个字节都不写 —— 正控① 的断言必须红。
    """
    _st, cond, ws, top = _env(tmp_path)
    d1, d3 = _two_branches(cond, top)

    def _first_wins(root, *, reason=stopctl.DEFAULT_REASON, by="user", force=False,
                    sid=None, explicit=None, root_task_id=""):
        state = stopctl.read_stop(root, explicit=explicit)
        if state is not None:
            return state, "existing"
        payload = {"reason": str(reason or stopctl.DEFAULT_REASON), "by": str(by or "user"),
                   "force": bool(force), "at": "2026-12-12T15:21:27+08:00",
                   "sid": str(sid or ""), "path": str(stopctl.stop_path(root, explicit))}
        if str(root_task_id or ""):
            payload["root_task_id"] = str(root_task_id)
        path = stopctl.stop_path(root, explicit)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8", newline="\n")
        return payload, "created"

    monkeypatch.setattr(stopctl, "request_stop_detail", _first_wins)
    assert _stop_tool(cond, scope=d1).ok is True
    assert _stop_tool(cond, scope=d3).ok is True

    state = stopctl.read_stop(ws)
    assert stopctl.stop_scopes(state) == [d1], "改回先到先得之后，第二支必须读不出来"
    assert stopctl.stop_scopes(state) != [d1, d3]
