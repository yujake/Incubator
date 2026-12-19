# -*- coding: utf-8 -*-
"""C1FIX-REMAINDER 判据：两处「还在跑」各自接上唯一判据 `boardrows.row_is_open`。

## 现场（真机 `projects/sylow-1`，`data/tasks.json` mtime `2026-11-23 14:35:26`）

77 行：19 条代理行全 `status=done`；58 条板项行 `status=pending`，其中 57 条
`item_state=done`（53 条 `item_close=acked`），真开着的只有 1 条。

| 读数点 | 改前 | 改后 |
|---|---|---|
| `verify.py:1353` 那一份副本（字面 `status == "running"`） | 0 | 转发唯一实现 |
| `boardrows.pending_reading().raw`（旧口径 `status ∈ 活档`） | 58 | 58（留着当反真空） |
| `verify.verify_all` 的 `task_still_running` | 0 | 1 = `pending_reading.total` |
| `capabilities` 的 `task_terminal_rewritten`（板项带 `ended_at`） | 误判 | 不误判 |

改前那一份副本连"58"都读不出来（它只数 `status == "running"`，板项行恒 `pending`
⇒ 整个板项类静默地不在审计里）；`raw` 才是"按 `status ∈ 活档` 数"会得到的数 ——
两条口径都要留读数，因为反真空打桩时回到的正是 `raw` 那一档。

## 判据

| 格 | 用例 | 它要证明的事 |
|---|---|---|
| a | `test_a_verify_all_reads_one_open_item_not_fifty_eight` | 同一份 sylow 形状，`verify_all` 的「还在跑」= 1（旧口径 58），且 = `pending_reading.total` |
| b | `test_b_a_closed_board_item_is_not_a_rewritten_end` | 已收口板项带 `ended_at` 不再被读成"终态被改写"；正控：代理行仍被读出来 |
| c | `test_c_a_parked_item_keeps_its_stop_time` | `stopctl.block_remaining_tasks` 写下的 `block` 行（schema 写明带 `ended_at`）不被读成"终态被改写"，而它作为"未收口的板项"仍被 `task_still_running` 点名 |
| d | `test_d_reverting_to_status_turns_a_and_b_red` | 反真空：把 `row_is_open` 打桩回"只读 `status`" ⇒ a 回到 58 条、b 必报 ⇒ 两条判据都有分辨力 |
"""
from __future__ import annotations

import json
import pathlib

import pytest

from agentflow import boardrows as BR
from agentflow import capabilities as C
from agentflow import stopctl as SC
from agentflow.conductor import Conductor, LocalBackend
from agentflow.secretary_vocab import LIVE_TASK_STATUSES
from agentflow.store import Store
from agentflow.verify import verify_all

#: 与真机 sylow-1 逐字同形：57 条已收口的板项 + 1 条还开着的。
N_CLOSED = 57
N_OPEN = 1


# ====================================================================== 夹具（真入口）


def _agent(box: Conductor, *, role: str, parent: str | None, depth: int,
           status: str, detail: str) -> str:
    row = {"role": role, "action": "run", "called_by": "M" if parent else "user",
           "parent_task_id": parent, "depth": depth,
           "input_key": f"c1fixrem:{role}:{detail}", "status": status,
           "outcome": "ok" if status == "done" else None,
           "refusal_reason": None, "instance": "", "detail": detail, "error": None,
           "started_at": "2026-11-23T13:00:00+08:00",
           "ended_at": "2026-11-23T13:05:00+08:00" if status == "done" else None,
           "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
           "kind": "", "expects": "", "item_state": "", "item_close": "",
           "seen_by": "", "seen_step": None, "keep_alive": False}
    return box._write_new_row(row, note=f"c1fixrem:agent:{role}")


def _workspace(tmp_path: pathlib.Path) -> tuple[Store, Conductor]:
    ws = tmp_path / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    st = Store(ws)
    st.init()
    return st, Conductor(st, policy=None, backend=LocalBackend({}))


def _sylow_shaped(tmp_path: pathlib.Path) -> tuple[Store, Conductor, dict[str, str]]:
    """57 条已收口板项 + 1 条还开着 + 3 条已收工代理行（建行全走产品入口）。"""
    st, box = _workspace(tmp_path)
    ids = {"M": _agent(box, role="M", parent=None, depth=1, status="done", detail="顶趟")}
    ids["D1"] = _agent(box, role="D", parent=ids["M"], depth=2, status="done", detail="D1")
    ids["F1"] = _agent(box, role="F", parent=ids["D1"], depth=3, status="done", detail="F1")
    for i in range(N_CLOSED):
        item = box.open_item(kind="notice", role="F", expects="ack", action="notice",
                             summary=f"已 ack 的通知 {i}", called_by="clock",
                             parent_task_id=ids["F1"], depth=4,
                             input_key=f"c1fixrem:notice:closed:{i}")
        state, why = box.mark_item_seen(item, by_task_id=ids["F1"], step=1 + i)
        assert state == "done", (i, state, why)
    ids["open_item"] = box.open_item(
        kind="notice", role="F", expects="ack", action="notice",
        summary="还没消的那一条", called_by="clock",
        parent_task_id=ids["F1"], depth=4, input_key="c1fixrem:notice:open")
    return st, box, ids


def _inject_raw_rows(st: Store, payloads: list[dict]) -> None:
    """塞几行 schema 会拒的（只能从校验器外面进来）—— 与 `test_conductor` 同一手法。"""
    path = st.data / "tasks.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["rows"].extend(payloads)
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _codes(box: Conductor, code: str) -> list[str]:
    return sorted(i.task_id for i in box.task_issues() if i.code == code)


def _verify_all_tasks(store: Store, code: str) -> list[str]:
    return sorted(str(i.row_id) for i in verify_all(store).issues if i.code == code)


# ====================================================================== a 58 → 1


def test_a_verify_all_reads_one_open_item_not_fifty_eight(tmp_path: pathlib.Path) -> None:
    """a：同一份 sylow 形状，`verify_all` 的「还在跑」= 1（旧口径 58）= `pending_reading.total`。"""
    st, _box, ids = _sylow_shaped(tmp_path)
    rows = st.rows("tasks")
    pending = BR.pending_reading(rows)
    # 2026-12-19 治本：读即收口同拍落 status=done ⇒ raw 与 total 一致（都不再数 57 条已收口）。
    assert pending["raw"] == N_OPEN, pending
    assert pending["gap"] == 0, pending
    assert pending["total"] == N_OPEN, pending

    got = _verify_all_tasks(st, "task_still_running")
    assert got == [ids["open_item"]], (
        f"`verify_all` 的『还在跑』应当恰是那 1 条（旧口径 {pending['raw']} 条），"
        f"实得 {len(got)} 条：{got}")
    assert len(got) == pending["total"], (got, pending)
    # 改前那一份副本的字面读数（只数 status == "running"）—— 板项类整类静默地不在审计里。
    old_literal = sum(1 for r in rows if str(r.get("status")) == "running")
    assert old_literal == 0, f"夹具里不许有 running 代理行（那是别的判据的面）：{old_literal}"


# ====================================================================== b 已收口板项


def test_b_a_closed_board_item_is_not_a_rewritten_end(tmp_path: pathlib.Path) -> None:
    """b：已收口板项带 `ended_at` 不算"终态被改写"；正控：未终态的代理行仍算。"""
    st, box = _workspace(tmp_path)
    now = "2026-11-23T13:00:00+08:00"
    base = {
        "role": "C", "action": "cold", "called_by": "M", "parent_task_id": None, "depth": 1,
        "input_key": "k", "outcome": None, "refusal_reason": None, "detail": "d",
        "error": None, "started_at": now, "ended_at": now, "tokens": 0, "usd": 0.0,
        "artifacts": [], "inputs": [],
    }
    _inject_raw_rows(st, [
        # 已收口的板项：status 仍写着类型标记 pending，item_state 已 done。
        # `schema.Task.validate` 会拒这一行（pending 不许带 ended_at）⇒ 只能从校验器外面进来，
        # 与 `test_conductor` 造 `task_terminal_rewritten` 那几行的前提一样。
        {**base, "task_id": "t-000901", "status": "pending", "kind": "notice",
         "expects": "ack", "item_state": "done", "item_close": "acked"},
        # 正控：未终态的代理行带 ended_at ⇒ 这一条必须仍然报出来（判据没被改宽）。
        {**base, "task_id": "t-000902", "status": "running", "kind": "",
         "item_state": "", "item_close": ""},
    ])
    codes = _codes(box, "task_terminal_rewritten")
    assert codes == ["t-000902"], (
        "已收口的板项不许被读成『终态被改写』，而未终态的代理行必须仍被读出来；"
        f"实得 {codes}")
    # 一条板项都没被这一码点名 ⇒ 也不许借别的码把它说成"终态被改写"
    assert "t-000901" not in codes


# ====================================================================== c 停表不是终态


def test_c_a_parked_item_keeps_its_stop_time(tmp_path: pathlib.Path) -> None:
    """c：优雅停止写下的 `block` 行（schema 写明带 `ended_at`）不是"终态被改写"。"""
    st, box = _workspace(tmp_path)
    root = _agent(box, role="M", parent=None, depth=1, status="done", detail="顶趟")
    item = box.open_item(kind="notice", role="F", expects="ack", action="notice",
                         summary="还没消的那一条", called_by="clock",
                         parent_task_id=root, depth=2, input_key="c1fixrem:notice:park")
    got = SC.block_remaining_tasks(st, task_id=root, why="budget")
    assert item in got["blocked_items"], got
    row = next(r for r in st.rows("tasks") if str(r.get("task_id")) == item)
    # 这一行的形状是 schema 写明的那一种：停在这里、有时间、status 与 item_state 一起翻。
    assert row["status"] == "block" and row["item_state"] == "block", row
    assert str(row["ended_at"] or "").strip(), row
    assert _codes(box, "task_terminal_rewritten") == [], (
        "`block` 行的 `ended_at` 是停表时间（`schema.py` 的 `TASK_STATUSES` 注释逐字写明），"
        "不是被改写的终态")
    # 它仍然是一条"还欠着活"的板项 —— 这一档由 `task_still_running` 说，不折进上面那一码。
    assert _codes(box, "task_still_running") == [item], _codes(box, "task_still_running")


# ====================================================================== d 反真空


def _status_only(row) -> bool:
    """改前那一口径（只读 `status`）。"""
    return str(row.get("status") or "") in LIVE_TASK_STATUSES


def test_d_reverting_to_status_turns_a_and_b_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """d（反真空）：把 `row_is_open` 打桩回"只读 status" ⇒ a 回到 58 条、b 必报。"""
    st, box, ids = _sylow_shaped(tmp_path)
    # 模拟旧工作区 legacy：把 57 条已收口板项的 status 改回 pending（item_state 仍 done）。
    with box.store.tx("tasks", actor="test") as tx:
        for r in box._tasks():
            if str(r.get("kind") or "") and str(r.get("item_state") or "") == "done":
                rr = dict(r)
                rr.update({"status": "pending", "outcome": None, "ended_at": None})
                tx.upsert("tasks", rr, note="test:legacy-status")
    legacy = BR.pending_reading(st.rows("tasks"))
    assert legacy["raw"] == N_CLOSED + N_OPEN, legacy
    assert legacy["total"] == N_OPEN, legacy
    assert _verify_all_tasks(st, "task_still_running") == [ids["open_item"]]
    monkeypatch.setattr(C, "row_is_open", _status_only)
    got = _verify_all_tasks(st, "task_still_running")
    assert len(got) == N_CLOSED + N_OPEN, (
        f"打桩之后 `verify_all` 的『还在跑』仍不是旧口径的 {N_CLOSED + N_OPEN} 条 ⇒ "
        f"打桩没接上：{len(got)}")
    assert ids["open_item"] in got
    monkeypatch.undo()

    # b 的反真空：同一份夹具（已收口板项 + 未终态代理行）在旧口径下会把两条都报出来。
    st2, box2 = _workspace(tmp_path / "b")
    now = "2026-11-23T13:00:00+08:00"
    base = {
        "role": "C", "action": "cold", "called_by": "M", "parent_task_id": None, "depth": 1,
        "input_key": "k", "outcome": None, "refusal_reason": None, "detail": "d",
        "error": None, "started_at": now, "ended_at": now, "tokens": 0, "usd": 0.0,
        "artifacts": [], "inputs": [],
    }
    _inject_raw_rows(st2, [
        {**base, "task_id": "t-000901", "status": "pending", "kind": "notice",
         "expects": "ack", "item_state": "done", "item_close": "acked"},
        {**base, "task_id": "t-000902", "status": "running", "kind": "",
         "item_state": "", "item_close": ""},
    ])
    monkeypatch.setattr(C, "row_is_open", _status_only)
    codes = _codes(box2, "task_terminal_rewritten")
    assert "t-000901" in codes, (
        "打桩回到 status 口径之后，已收口的板项仍没被报出来 ⇒ b 的判据没有分辨力："
        f"{codes}")
