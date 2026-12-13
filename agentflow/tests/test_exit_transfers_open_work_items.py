# -*- coding: utf-8 -*-
"""判据：退场时把名下未收口的 work 项转交出去（③ 治本，2026-12-13）。

## 现场（`agentflow/temp/retire-dirty/REPORT.md` §5 R2）

`t-000230` 06:15:06 收工，名下的 `t-000242`（`v-resubmit@000169…`，`expects=work`，
`item_state=seen`）仍挂在它的台账号上。`_settle_children_at_exit` 只结算"还在跑的
子代理"，一个字节都不看板项；`_auto_retire_ready` 对 `expects=work` 一条都不许作废
⇒ 只能 `kept`，收工门判 retire 不干净。

## 判据

| # | 造什么 | 期望 |
|---|---|---|
| a | 正控：子收工、父在册 | 两条 work 项 `parent_task_id` 改成父；原任务名下按父计数 = 0；父收到一条 message 点名它们 |
| b | 负控：摘掉转交 | a 的"原任务名下 = 0"必红（项仍挂在死号上） |
| c | 只转 work，不转 ack | ack 项留在原子名下；父自己名下的 work 项不动 |
| d | 同实例还有在飞的一趟 | 转给那一趟（不是父），且不额外开 message |
| e | 留痕 | 每一条转交的 `inputs` 里有 `reparent:<旧父>->:<新父>`，journal 记 `item:reparent` |
"""
from __future__ import annotations

import json
import pathlib
from typing import Any

from agentflow import agent_loop as AL
from agentflow.conductor import Conductor, LocalBackend
from agentflow.store import Store


def _ws(tmp_path: pathlib.Path) -> tuple[Store, Conductor]:
    st = Store(tmp_path / "ws")
    st.init()
    return st, Conductor(st, policy=None, backend=LocalBackend({}))


def _task(cond: Conductor, *, role: str, parent: str = "", status: str = "running",
          instance: str = "") -> str:
    terminal = status in ("done", "cancelled", "failed")
    with cond.store.tx("tasks", actor="test", note="fixture") as tx:
        return cond._row_with_id(tx, {
            "role": role, "action": "", "called_by": "D",
            "parent_task_id": (parent or None), "depth": 3 if parent else 1,
            "status": status, "instance": instance,
            "outcome": ("no_result" if status == "done" else None),
            "detail": ("执行完成" if status == "done" else ""),
            "started_at": "2026-12-13T06:07:17+08:00",
            "ended_at": ("2026-12-13T06:15:06+08:00" if terminal else None),
            "artifacts": [], "inputs": []}, note="fixture")


def _item(cond: Conductor, *, owner: str, expects: str, key: str,
          role: str = "B") -> str:
    return cond.open_item(kind="delegation", role=role, expects=expects,
                          action="run_once", summary=f"夹具 {key}",
                          called_by="D", parent_task_id=owner, depth=4,
                          input_key=key)


def _row(st: Store, tid: str) -> dict[str, Any]:
    return next(dict(r) for r in st.rows("tasks") if str(r.get("task_id")) == tid)


def _open_by_parent(cond: Conductor, tid: str) -> list[dict]:
    return [dict(r) for r in cond.open_items_by_parent().get(tid, ())]


def test_a_the_exit_transfers_work_items_to_the_parent(tmp_path: pathlib.Path) -> None:
    """a（正控）：work 项转给父；原任务名下按父计数 = 0；父收到 message。"""
    st, cond = _ws(tmp_path)
    parent = _task(cond, role="D")
    child = _task(cond, role="B", parent=parent, status="running")
    w1 = _item(cond, owner=child, expects="work", key="v-resubmit@1")
    w2 = _item(cond, owner=child, expects="work", key="tier@1")
    own = _item(cond, owner=parent, expects="work", key="parent-own")

    got = AL.transfer_open_work_items(
        cond, role="B", task_id=child, parent_task_id=parent, instance_code="")

    assert got.get("checked") is True, got
    assert sorted(got.get("transferred") or []) == sorted([w1, w2]), got
    assert not _open_by_parent(cond, child), _open_by_parent(cond, child)
    assert str(_row(st, w1)["parent_task_id"]) == parent, _row(st, w1)
    assert str(_row(st, w2)["parent_task_id"]) == parent, _row(st, w2)
    assert str(_row(st, own)["parent_task_id"]) == parent, "父自己的项不该被动"
    assert got.get("message_item"), "转给父时必须开一条 message 点名这些项"
    msg = str(_row(st, got["message_item"]).get("detail") or "")
    assert w1 in msg and w2 in msg, msg


def test_b_without_the_transfer_the_dead_owner_keeps_the_items(
        tmp_path: pathlib.Path) -> None:
    """b（负控）：不做转交 ⇒ 项仍挂在原子名下（a 的读数不是空转）。"""
    st, cond = _ws(tmp_path)
    parent = _task(cond, role="D")
    child = _task(cond, role="B", parent=parent, status="running")
    w1 = _item(cond, owner=child, expects="work", key="v-resubmit@1")

    assert [str(r["task_id"]) for r in _open_by_parent(cond, child)] == [w1]
    # 摘掉转交那一步：什么都不调用，项仍然挂在死号上。
    assert str(_row(st, w1)["parent_task_id"]) == child, _row(st, w1)


def test_c_an_ack_item_is_not_transferred(tmp_path: pathlib.Path) -> None:
    """c：只转 `expects=work`；ack 项留在原子名下（它是收件人读完就完的通报）。"""
    st, cond = _ws(tmp_path)
    parent = _task(cond, role="D")
    child = _task(cond, role="B", parent=parent)
    ack = _item(cond, owner=child, expects="ack", key="notice@only")

    got = AL.transfer_open_work_items(
        cond, role="B", task_id=child, parent_task_id=parent, instance_code="")

    assert got.get("items") == [], got
    assert str(_row(st, ack)["parent_task_id"]) == child, _row(st, ack)


def test_d_a_live_same_instance_takes_the_items(tmp_path: pathlib.Path) -> None:
    """d：同实例还有在飞的一趟 ⇒ 转给那一趟，不转给父、不另开 message。"""
    st, cond = _ws(tmp_path)
    parent = _task(cond, role="D")
    child = _task(cond, role="B", parent=parent, status="done", instance="B1")
    live = _task(cond, role="B", parent=parent, status="running", instance="B1")
    # 名册：同一个 B1 项的出生号 = child；live 是这一实例的下一次 summon。
    roster = pathlib.Path(st.root) / "out" / "roster" / f"{parent}.jsonl"
    roster.parent.mkdir(parents=True, exist_ok=True)
    roster.write_text("\n".join([
        json.dumps({"kind": "add", "owner": parent, "name": "B1", "role": "B",
                    "task_id": child, "first_task_id": child,
                    "at": "2026-12-13T06:07:18+08:00"}, ensure_ascii=False),
        json.dumps({"kind": "bind", "owner": parent, "name": "B1", "role": "B",
                    "task_id": live, "at": "2026-12-13T06:20:00+08:00"},
                   ensure_ascii=False),
    ]) + "\n", encoding="utf-8", newline="\n")
    w1 = _item(cond, owner=child, expects="work", key="v-resubmit@1")

    got = AL.transfer_open_work_items(
        cond, role="B", task_id=child, parent_task_id=parent,
        instance_code=child)

    assert got.get("target_kind") == "same_instance", got
    assert got.get("target") == live, got
    assert str(_row(st, w1)["parent_task_id"]) == live, _row(st, w1)
    assert not got.get("message_item"), "同实例转交不开 message（板项本身就看得见）"


def test_e_the_transfer_leaves_a_reparent_mark(tmp_path: pathlib.Path) -> None:
    """e：留痕 —— `inputs` 有 `reparent:<旧父>->:<新父>`，journal 有 `item:reparent`。"""
    st, cond = _ws(tmp_path)
    parent = _task(cond, role="D")
    child = _task(cond, role="B", parent=parent)
    w1 = _item(cond, owner=child, expects="work", key="v-resubmit@1")

    AL.transfer_open_work_items(
        cond, role="B", task_id=child, parent_task_id=parent, instance_code="")

    marks = [str(x) for x in (_row(st, w1).get("inputs") or [])]
    assert any(x.startswith("reparent:") and f"->:{parent}" in x for x in marks), marks
    events = pathlib.Path(st.root) / "data" / "events.jsonl"
    text = events.read_text(encoding="utf-8")
    assert "item:reparent" in text, "转交没有在 journal 上留下 item:reparent"
