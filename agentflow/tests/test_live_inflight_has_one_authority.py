# -*- coding: utf-8 -*-
"""读数审计 ①（在飞）：同一面不许既说「在飞 1」又说「没有」而不解释。

## 这一条钉什么

`live_face` 上两个口的单位不同：

- 权威口：`answer` + 每行 `loop_state`（宿主 pid 探活 + 会话面）——「现在有没有人在跑」；
- 派生口：`tasks_running`（`tasks` 台账 `status=running` 的行数）——「台账里有几行没收尾」。

真机形态（`projects/my-research-2` 一类）：宿主进程已退出、`tasks` 行没落终态
⇒ 台账口读 1、权威口读「没有」，页面上两个数并存而没有任何一格解释。改后：

1. `tasks_running` 带 `tasks_running_basis`，明确是派生读数；
2. 两个口不一致 ⇒ `conflicts` 逐条点名（面级一条 + 台账行与 `loop_state` 对不上的逐行一条），
   权威口赢（`answer` / `loop_state` 不改回台账口径）。

## 成对

正控：台账 1 行 running + 顶趟已收尾、没有活进程 ⇒ `answer="没有"`、`conflicts` 非空。
反真空：把那一行改成 `pending`（台账口 0）⇒ 同一份盘上事实下 `conflicts` 必须为空
（证明这一格不是"永远报冲突"）。
"""
from __future__ import annotations

import pathlib

from agentflow import schema as S
from agentflow import sessions as SS
from agentflow.store import Store
from agentflow.webui import readers as R

SID = "s-inflight-authority"
TS = "2026-12-11T00:00:00+08:00"


def _task(root: pathlib.Path, tid: str, role: str, status: str, *,
          parent: str = "", started: str = TS, ended: str | None = None) -> None:
    with Store(root).tx("tasks", actor="fixture", note="judge:inflight") as tx:
        tx.upsert("tasks", S.Task(
            task_id=tid, role=role, action="run",
            called_by="user" if not parent else "M",
            parent_task_id=(parent or None), depth=1 if not parent else 2,
            status=status, outcome=("ok" if status == "done" else None),
            detail=f"夹具：{tid}", input_key=f"{role}.run", started_at=started,
            ended_at=(ended if ended is not None
                      else (started if status == "done" else None)),
        ).to_dict())


def _event(root: pathlib.Path, **event: object) -> None:
    event.setdefault("ts", TS)
    SS.append(root, event, sid=SID)


def _workspace(tmp_path: pathlib.Path, child_status: str) -> pathlib.Path:
    """顶趟已收尾、子循环没收到 end；子那一行台账的状态由参数定。"""
    root = tmp_path / f"ws-{child_status}"
    Store(root).init()
    _task(root, "t-000001", "M", "done", started="2026-12-11T00:00:00+08:00",
          ended="2026-12-11T00:05:00+08:00")
    _task(root, "t-000002", "D", child_status, parent="t-000001")
    _event(root, kind="agent_run_start", role="M", task_id="t-000001")
    _event(root, kind="agent_run_start", role="D", task_id="t-000002",
           ts="2026-12-11T00:01:00+08:00")
    _event(root, kind="agent_run_end", role="M", task_id="t-000001",
           stop_reason="final", ts="2026-12-11T00:05:00+08:00")
    return root


# ====================================================================== 正控
def test_ledger_running_without_a_host_is_a_named_conflict(
        tmp_path: pathlib.Path) -> None:
    """正控：台账 1 行 running / 权威口「没有」⇒ 冲突被点名，权威口不改口。"""
    face = R.live_face(_workspace(tmp_path, "running"))
    assert face["tasks_running"] == 1, face["tasks_running"]
    assert face["answer"] == "没有", face["answer"]
    assert face["conflict"] is True, face
    kinds = {one["kind"] for one in face["conflicts"]}
    assert "ledger_running_without_host" in kinds, face["conflicts"]
    assert "ledger_status_running_loop_stale" in kinds, face["conflicts"]
    row_level = [one for one in face["conflicts"]
                 if one["kind"] == "ledger_status_running_loop_stale"]
    assert [one["task_id"] for one in row_level] == ["t-000002"], row_level
    assert row_level[0]["loop_state"] == "stale", row_level
    # 派生读数必须自报是派生读数（权威口是 answer + loop_state）。
    assert "派生读数" in face["tasks_running_basis"], face["tasks_running_basis"]
    assert "loop_state" in face["inflight_authority"], face["inflight_authority"]
    # 权威口赢：行上的判决仍是 stale（没有被台账行数改回 running）。
    assert [row["loop_state"] for row in face["running"]] == ["stale"], face["running"]
    assert face["unclosed_stale"] == 1 and face["unclosed_unknown"] == 0, face


# ====================================================================== 反真空
def test_a_pending_ledger_row_does_not_fake_a_conflict(
        tmp_path: pathlib.Path) -> None:
    """反真空：同一份会话、台账那一行是 pending（0 行 running）⇒ 不许报冲突。"""
    face = R.live_face(_workspace(tmp_path, "pending"))
    assert face["tasks_running"] == 0, face["tasks_running"]
    assert face["answer"] == "没有", face["answer"]
    assert face["conflicts"] == [], face["conflicts"]
    assert face["conflict"] is False, face
    assert [row["loop_state"] for row in face["running"]] == ["stale"], face["running"]


def test_the_roster_state_is_marked_as_a_derived_reading(
        tmp_path: pathlib.Path) -> None:
    """名册那一格的 `state` 是派生读数：必须带 `state_basis` 指回权威口。"""
    root = _workspace(tmp_path, "running")
    face = R.roster_face(root)
    for node in face.get("nodes") or []:
        basis = str(node.get("state_basis") or "")
        assert "派生读数" in basis, node
        assert "loop_state" in basis, node
