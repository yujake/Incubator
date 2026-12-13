# -*- coding: utf-8 -*-
"""读数审计 ③-4：名册「这一趟」的回退路径必须显式标出来，`status` 不许取别的活。

## 现场

`_roster_current_reading(task_readings, run_id)` 找不到「这一趟」时退回
`task_readings[-1]`。节点上 `state` 按 `run_id` 取、`status` 却取回退那条 ——
同一节点同时印 `state=flying` / `status=done`，而 `run_source` 仍写着 address /
code，读的人看不出 `status` 来自另一件活（改前 `_roster_current_reading` 的 docstring
把这条说成"宁可显示旧读数"）。

## 改后

`roster_face` 先算「这一趟」是否真的在本节点接过的活里：
不在 ⇒ `run_source="fallback"`、`run_source_detail` 记原档位、`run_fallback=true`、
`status=""`（配 `status_reason` 说为什么留空）；`state` 仍按 `run_id`（那是被寻址的
那一趟，不是别的活）。

## 成对

正控：`_roster_this_run` 指到一件不在本节点 `tasks[]` 里的活 ⇒ 回退标记齐全、
`status` 为空、`state` 取被寻址那一趟。
反真空：同一份盘、不指出去 ⇒ `run_source="address"`、`run_fallback=false`、
`status` 取这一趟自己的 done（证明标记不是恒为 fallback）。
"""
from __future__ import annotations

import json
import pathlib

from agentflow import schema as S
from agentflow.store import Store
from agentflow.webui import readers as R

OWNER = "t-000041"
BIRTH = "t-000042"
OTHER = "t-000099"
TS = "2026-12-11T00:00:00+08:00"


def _write_jsonl(path: pathlib.Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    body = "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n"
                   for row in rows)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(body)


def _task(root: pathlib.Path, tid: str, role: str, status: str, *,
          parent: str = "", started: str = TS, ended: str | None = None) -> None:
    with Store(root).tx("tasks", actor="fixture", note="judge:roster-fallback") as tx:
        tx.upsert("tasks", S.Task(
            task_id=tid, role=role, action="run",
            called_by="user" if not parent else "M",
            parent_task_id=(parent or None), depth=1 if not parent else 2,
            status=status, outcome=("ok" if status == "done" else None),
            detail=f"夹具：{tid}", input_key=f"{role}.run", started_at=started,
            ended_at=(ended if ended is not None
                      else (started if status == "done" else None)),
        ).to_dict())


def _workspace(tmp_path: pathlib.Path) -> pathlib.Path:
    """名册项 V1 的出生号是 `BIRTH`；台账里另有一件 `OTHER`（不在它的 tasks[] 里）。"""
    root = tmp_path / "ws"
    Store(root).init()
    _task(root, OWNER, "B", "done", started="2026-12-11T00:00:00+08:00",
          ended="2026-12-11T00:10:00+08:00")
    _task(root, BIRTH, "V", "done", parent=OWNER,
          started="2026-12-11T00:01:00+08:00", ended="2026-12-11T00:02:00+08:00")
    _task(root, OTHER, "V", "running", parent=OWNER,
          started="2026-12-11T00:03:00+08:00")
    _write_jsonl(root / "out" / "roster" / f"{OWNER}.jsonl", [{
        "at": TS, "kind": "add", "name": "V1", "role": "V", "owner": OWNER,
        "first_task_id": BIRTH, "task_id": BIRTH, "seq": 1}])
    _write_jsonl(root / "out" / "roster" / f"{OWNER}-index.jsonl", [{
        "at": TS, "first": True, "kind": "bind", "name": "V1", "owner": OWNER,
        "role": "V", "task_id": BIRTH, "seq": 1}])
    return root


def _node(face: dict) -> dict:
    for node in face.get("nodes") or []:
        if str(node.get("code") or "") == BIRTH:
            return dict(node)
    raise AssertionError(f"名册面里没有 {BIRTH}："
                         f"{[n.get('code') for n in face.get('nodes') or []]}")


# ====================================================================== 正控
def test_a_target_outside_this_node_is_named_fallback(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """正控：寻址到本节点 tasks[] 之外的活 ⇒ fallback 标记齐全、status 留空。"""
    root = _workspace(tmp_path)
    monkeypatch.setattr(R, "_roster_this_run",
                        lambda task_ids, **kw: (OTHER, R.ROSTER_RUN_ADDRESS))
    node = _node(R.roster_face(root))
    assert node["run_task_id"] == OTHER, node
    assert node["run_fallback"] is True, node
    assert node["run_source"] == R.ROSTER_RUN_FALLBACK, node
    assert node["run_source_detail"] == R.ROSTER_RUN_ADDRESS, node
    assert node["status"] == "", node
    assert node["status_reason"], node
    # state 仍按被寻址的那一趟（它确实在跑），不是回退那条 done。
    assert node["state"] == "flying", node


# ====================================================================== 反真空
def test_the_normal_path_is_not_marked_fallback(tmp_path: pathlib.Path) -> None:
    """反真空：不指出去 ⇒ 正常的 address 档、status 取这一趟自己的 done。"""
    node = _node(R.roster_face(_workspace(tmp_path)))
    assert node["run_task_id"] == BIRTH, node
    assert node["run_fallback"] is False, node
    assert node["run_source"] == R.ROSTER_RUN_ADDRESS, node
    assert node["status"] == "done", node
    assert node["status_reason"] == "", node
