# -*- coding: utf-8 -*-
"""假 pending 自愈 + 标 done 连锁 + 自己 pending 可见性（2026-12-20）。

- a：`item_state=done` 但 status 仍 pending/block 的旧行 ⇒ `pendingheal.heal_done_task_rows`
  自动收成 status=done（outcome ok / expired→voided），未消项不动；
- b：`stopctl.block_remaining_tasks` 先自愈再翻 block，不把已完成行翻 block；
- c：`board_digest` 并入 `open_items_for(role, instance)` ⇒ B 能看到 role 地址的已 seen 项；
- d：`conductor.patrol` 的 own_pending 读到 M 自己的 pending（旧读数只有 live 子代理）。
"""
from __future__ import annotations

import pathlib
from typing import Any, Mapping

from agentflow import agent_loop as AL
from agentflow import pendingheal as PH
from agentflow import stopctl as SC
from agentflow.conductor import Conductor, LocalBackend
from agentflow.store import Store
from agentflow.tools.conductor_tools import _patrol_reading


def _agent(box: Conductor, *, role: str, parent: str | None, detail: str) -> str:
    return box._write_new_row({
        "role": role, "action": "run", "called_by": (parent and "M") or "user",
        "parent_task_id": parent, "depth": (1 if parent is None else 2),
        "input_key": f"pendingheal:{role}:{detail}", "status": "running", "outcome": None,
        "refusal_reason": None, "instance": "", "detail": detail, "error": None,
        "started_at": "2026-12-20T08:00:00+08:00", "ended_at": None,
        "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
        "kind": "", "expects": "", "item_state": "", "item_close": "",
        "seen_by": "", "seen_step": None, "keep_alive": False,
    }, note=f"pendingheal:agent:{role}")


def _ws(tmp_path: pathlib.Path) -> tuple[pathlib.Path, Store, Conductor, dict[str, str]]:
    ws = tmp_path / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    st = Store(ws)
    st.init()
    box = Conductor(st, policy=None, backend=LocalBackend({}))
    ids = {"M": _agent(box, role="M", parent=None, detail="顶趟")}
    ids["B1"] = _agent(box, role="B", parent=ids["M"], detail="B1")
    return ws, st, box, ids


def _item(box: Conductor, ids: Mapping[str, str], *, expects: str = "ack",
          key: str = "one", role: str = "B") -> str:
    return box.open_item(kind="notice", role=role, expects=expects, action="notice",
                         summary=f"测试项 {key}", called_by="user",
                         parent_task_id=ids["M"], depth=1, input_key=f"pendingheal:{key}")


def _legacy_done(st: Store, sid: str, *, status: str, close: str = "acked") -> None:
    """把一行改成旧盘那种「item_state=done 而 status 未 done」的半状态。"""
    with st.tx("tasks", actor="test", note="test:legacy") as tx:
        row = next(dict(r) for r in tx.rows("tasks") if str(r.get("task_id")) == sid)
        row["item_state"] = "done"
        row["item_close"] = close
        row["status"] = status
        row["outcome"] = None
        row["ended_at"] = None if status == "pending" else "2026-12-20T08:01:00+08:00"
        tx.upsert("tasks", row, note="test:legacy")


def test_a_heal_turns_false_pending_and_false_block_done_rows_into_done(tmp_path):
    ws, st, box, ids = _ws(tmp_path)
    a = _item(box, ids, key="ack")
    w = _item(box, ids, expects="work", key="work")
    open_ = _item(box, ids, key="open")
    _legacy_done(st, a, status="pending")
    _legacy_done(st, w, status="block", close="completed")
    got = PH.heal_done_task_rows(st)
    assert got["checked"] and got["healed"] == 2, got
    rows = {str(r["task_id"]): r for r in st.rows("tasks")}
    assert rows[a]["status"] == "done" and rows[a]["outcome"] == "ok", rows[a]
    assert rows[a]["ended_at"], rows[a]
    assert rows[w]["status"] == "done" and rows[w]["outcome"] == "ok", rows[w]
    assert rows[open_]["status"] == "pending" and rows[open_]["item_state"] != "done", rows[open_]
    again = PH.heal_done_task_rows(st)
    assert again["checked"] and again["healed"] == 0, again


def test_b_stopctl_blocks_only_open_items_and_heals_done_rows_first(tmp_path):
    ws, st, box, ids = _ws(tmp_path)
    a = _item(box, ids, key="ack2")
    w = _item(box, ids, expects="work", key="work2")
    o = _item(box, ids, key="open2")
    _legacy_done(st, a, status="pending")
    _legacy_done(st, w, status="block", close="completed")
    got = SC.block_remaining_tasks(st, task_id=ids["M"], why="user", all_runs=True)
    assert got["checked"], got
    rows = {str(r["task_id"]): r for r in st.rows("tasks")}
    assert rows[a]["status"] == "done" and rows[a]["item_state"] == "done", rows[a]
    assert rows[w]["status"] == "done" and rows[w]["item_state"] == "done", rows[w]
    assert rows[o]["status"] == "block" and rows[o]["item_state"] == "block", rows[o]
    assert o in got["blocked_items"], got
    assert a not in got["blocked_items"] and w not in got["blocked_items"], got


class _Board:
    """board_digest 的最小替身：owned 与 addressed 分开给。"""

    def __init__(self, owned: list[dict[str, Any]], addressed: list[dict[str, Any]]) -> None:
        self._owned = owned
        self._addressed = addressed

    def open_items_of(self, tid: str) -> list[dict[str, Any]]:
        return list(self._owned)

    def open_items_for(self, role: str, instance: str) -> list[dict[str, Any]]:
        return list(self._addressed)


def test_c_board_digest_includes_role_addressed_items():
    owned = {"task_id": "t-000001", "kind": "notice", "expects": "work",
             "item_state": "seen", "detail": "own 项", "called_by": "M"}
    added = {"task_id": "t-000002", "kind": "notice", "expects": "work",
             "item_state": "seen", "detail": "role 地址项", "called_by": "handover"}
    box = _Board([owned], [added])
    text_old, _ids, _p = AL.board_digest(box, my_task_id="t-000100")
    assert "role 地址项" not in text_old, "旧口径只读 owned"
    text, _ids, _p = AL.board_digest(box, my_task_id="t-000100", role="B", instance="B1")
    assert "role 地址项" in text and "own 项" in text, text


def test_d_patrol_own_pending_reads_m_own_items(tmp_path):
    ws, st, box, ids = _ws(tmp_path)
    mine = _item(box, ids, key="m-own", role="M")
    got = _patrol_reading(box, here=ids["M"])
    assert got["checked"], got
    op = got["own_pending"]
    assert op["checked"], op
    assert [x["id"] for x in op["items"]] == [mine], op
    assert not any(x.get("code") == ids["M"] for x in got["items"]), "M 不是自己的子代理"
