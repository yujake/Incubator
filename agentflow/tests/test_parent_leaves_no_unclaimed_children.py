# -*- coding: utf-8 -*-
"""父代理落终态时，名下「从没被领走」的子任务由框架一并作废（`retire 不干净` 的根因）。

2026-12-03 真机 `paper-rewrite-4`：626 条 `pending` 里 604 条的父行已是终态
（`done` / `retired` / `voided`）。派活只发给直接子代理、执行者就是那个父，父一交 final
那些子任务「再没有执行者」；它们留在 `tasks` 里是 `pending`，于是收工门永远报
`retire 不干净`，`final` 被拒到上限（`final_refused`、`outcome=no_result`）。

判据：

a 父落终态 ⇒ 它名下 `pending` 的子行变 `voided`，带 `voided_why=parent_terminal:<父>@<状态>` 与 `voided_at`；
b 父「还在跑」（`status="running"`）⇒ 一条都不动（那不是"查不成"，是"还能被领走"）；
c 别人的子行 / 非 `pending` 的子行（`running` / `done`）一条都不动；
d 幂等：同一父再落一次终态（`finish` 的幂等分支）⇒ 零变更；
e `tasks` 读不成 ⇒ `checked=False`，「一行都不写」；
f 真 `Conductor.finish` 走通：父行 `done` 之后子行是 `voided`（不只是单测 helper）；
g 反真空：把 `void_orphan_children` 摘掉（打桩成空回执）⇒ f 红。
"""

from __future__ import annotations

import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from agentflow import conductor as CO  # noqa: E402
from agentflow import orphanclaims as OC  # noqa: E402
from agentflow import store as ST  # noqa: E402


class _FakeTx:
    """只实现 `rows` / `upsert` 的事务替身（orphanclaims 只读这两个口）。"""

    def __init__(self, rows: list[dict], *, unreadable: bool = False):
        self._rows = [dict(r) for r in rows]
        self._unreadable = unreadable
        self.written: list[dict] = []

    def rows(self, table: str) -> list[dict]:
        if self._unreadable:
            raise RuntimeError("tasks 读不成（夹具）")
        assert table == "tasks"
        return self._rows

    def upsert(self, table: str, row: dict, note: str = "") -> None:
        assert table == "tasks"
        self.written.append(dict(row))
        for i, r in enumerate(self._rows):
            if r.get("task_id") == row.get("task_id"):
                self._rows[i] = dict(row)


def _ws(tmp_path: pathlib.Path) -> ST.Store:
    st = ST.Store(tmp_path / "ws")
    st.init()
    return st


def _task(store: ST.Store, task_id: str, *, status: str, parent: str = "", role: str = "F") -> None:
    row = {"task_id": task_id, "role": role, "status": status, "action": "write_proof",
           "parent_task_id": parent, "depth": 2 if parent else 1}
    with store.tx("tasks", actor="test", note="fixture") as tx:
        tx.upsert("tasks", row)


def test_a_pending_children_are_voided_with_a_reason(tmp_path):
    st = _ws(tmp_path)
    with st.tx("tasks", actor="test", note="fixture") as tx:
        tx.upsert("tasks", {"task_id": "t-000001", "role": "M", "status": "running", "action": "run", "depth": 1,
                            "started_at": "2026-12-03T00:00:00+08:00"})
        tx.upsert("tasks", {"task_id": "t-000002", "role": "F", "status": "running", "action": "write_proof",
                            "parent_task_id": "t-000001", "depth": 2,
                            "started_at": "2026-12-03T00:00:00+08:00"})
        tx.upsert("tasks", {"task_id": "t-000003", "role": "F", "status": "pending", "action": "write_proof",
                            "parent_task_id": "t-000002", "depth": 3})
        tx.upsert("tasks", {"task_id": "t-000004", "role": "F", "status": "pending", "action": "write_proof",
                            "parent_task_id": "t-000002", "depth": 3})
        got = OC.void_orphan_children(tx, task_id="t-000002", parent_status="done", at="2026-12-03T00:00:00+08:00")
    assert got["checked"] is True and got["voided"] == 2, got
    rows = {r["task_id"]: r for r in st.rows("tasks")}
    for tid in ("t-000003", "t-000004"):
        assert rows[tid]["status"] == "cancelled", rows[tid]
        assert rows[tid]["outcome"] == "cancelled", rows[tid]
        assert rows[tid]["ended_at"] == "2026-12-03T00:00:00+08:00", rows[tid]
        assert "void:parent_terminal:t-000002@done" in (rows[tid].get("inputs") or []), rows[tid]


def test_b_a_running_parent_keeps_its_children(tmp_path):
    st = _ws(tmp_path)
    with st.tx("tasks", actor="test", note="fixture") as tx:
        tx.upsert("tasks", {"task_id": "t-000002", "role": "F", "status": "running", "action": "write_proof", "depth": 1,
                            "started_at": "2026-12-03T00:00:00+08:00"})
        tx.upsert("tasks", {"task_id": "t-000003", "role": "F", "status": "pending", "action": "write_proof",
                            "parent_task_id": "t-000002", "depth": 2})
        got = OC.void_orphan_children(tx, task_id="t-000002", parent_status="running", at="x")
    assert got["checked"] is True and got["voided"] == 0, got
    assert next(r for r in st.rows("tasks") if r["task_id"] == "t-000003")["status"] == "pending"


def test_c_other_children_and_non_pending_rows_are_untouched(tmp_path):
    st = _ws(tmp_path)
    with st.tx("tasks", actor="test", note="fixture") as tx:
        for tid, parent, status in (("t-000002", "t-000001", "done"),
                                    ("t-000003", "t-000002", "pending"),
                                    ("t-000004", "t-000002", "running"),
                                    ("t-000005", "t-000002", "done"),
                                    ("t-000006", "t-000009", "pending")):
            row = {"task_id": tid, "role": "F", "status": status, "action": "write_proof",
                   "parent_task_id": parent, "depth": 2}
            if status == "done":
                row.update(outcome="ok", detail="夹具", ended_at="2026-12-03T00:00:00+08:00",
                           started_at="2026-12-03T00:00:00+08:00")
            if status == "running":
                row["started_at"] = "2026-12-03T00:00:00+08:00"
            tx.upsert("tasks", row)
        got = OC.void_orphan_children(tx, task_id="t-000002", parent_status="done", at="x")
    assert got["ids"] == ["t-000003"], got
    rows = {r["task_id"]: r["status"] for r in st.rows("tasks")}
    assert rows["t-000004"] == "running" and rows["t-000005"] == "done" and rows["t-000006"] == "pending"


def test_d_second_call_changes_nothing(tmp_path):
    st = _ws(tmp_path)
    with st.tx("tasks", actor="test", note="fixture") as tx:
        tx.upsert("tasks", {"task_id": "t-000002", "role": "F", "status": "running", "action": "write_proof", "depth": 1,
                            "started_at": "2026-12-03T00:00:00+08:00"})
        tx.upsert("tasks", {"task_id": "t-000003", "role": "F", "status": "pending", "action": "write_proof",
                            "parent_task_id": "t-000002", "depth": 2})
        OC.void_orphan_children(tx, task_id="t-000002", parent_status="done", at="x")
        again = OC.void_orphan_children(tx, task_id="t-000002", parent_status="done", at="x")
    assert again["voided"] == 0, again


def test_e_an_unreadable_table_writes_nothing():
    tx = _FakeTx([{"task_id": "t-000003", "parent_task_id": "t-000002", "status": "pending"}], unreadable=True)
    got = OC.void_orphan_children(tx, task_id="t-000002", parent_status="done", at="x")
    assert got["checked"] is False and got["voided"] == 0 and tx.written == [], got


def test_f_conductor_finish_voids_the_children(tmp_path):
    st = _ws(tmp_path)
    with st.tx("tasks", actor="test", note="fixture") as tx:
        tx.upsert("tasks", {"task_id": "t-000001", "role": "M", "status": "running", "action": "run", "depth": 1,
                            "started_at": "2026-12-03T00:00:00+08:00"})
        tx.upsert("tasks", {"task_id": "t-000002", "role": "F", "status": "running", "action": "write_proof",
                            "parent_task_id": "t-000001", "depth": 2,
                            "started_at": "2026-12-03T00:00:00+08:00"})
        tx.upsert("tasks", {"task_id": "t-000003", "role": "F", "status": "pending", "action": "write_proof",
                            "parent_task_id": "t-000002", "depth": 3})
    cond = CO.Conductor(st, policy=None, backend=None)
    cond.finish("t-000002", status="done", outcome="ok", detail="夹具：父收工")
    row = next(r for r in st.rows("tasks") if r["task_id"] == "t-000003")
    assert row["status"] == "cancelled", row
    assert "void:parent_terminal:t-000002@done" in (row.get("inputs") or []), row


def test_g_without_the_cleanup_the_child_stays_pending(tmp_path, monkeypatch):
    st = _ws(tmp_path)
    with st.tx("tasks", actor="test", note="fixture") as tx:
        tx.upsert("tasks", {"task_id": "t-000001", "role": "M", "status": "running", "action": "run", "depth": 1,
                            "started_at": "2026-12-03T00:00:00+08:00"})
        tx.upsert("tasks", {"task_id": "t-000002", "role": "F", "status": "running", "action": "write_proof",
                            "parent_task_id": "t-000001", "depth": 2,
                            "started_at": "2026-12-03T00:00:00+08:00"})
        tx.upsert("tasks", {"task_id": "t-000003", "role": "F", "status": "pending", "action": "write_proof",
                            "parent_task_id": "t-000002", "depth": 3})
    monkeypatch.setattr(OC, "void_orphan_children",
                        lambda *a, **k: {"checked": True, "voided": 0, "ids": [], "parent_status": "done", "why": ""})
    cond = CO.Conductor(st, policy=None, backend=None)
    cond.finish("t-000002", status="done", outcome="ok", detail="反真空")
    row = next(r for r in st.rows("tasks") if r["task_id"] == "t-000003")
    assert row["status"] == "pending", row


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
