# -*- coding: utf-8 -*-
"""判据 ②③：`task_still_running` 与 `poke_generation` 的「还在跑」按生命周期那一轴数。

## 现场（真机 `projects/sylow-1`，快照 sha256 `20c950d460e63efa`）

`data/tasks.json` 77 行：19 条代理行全 `status=done`；58 条板项行 `status=pending`，
其中 57 条 `item_state=done`（53 条 `item_close=acked`），真开着的只有 1 条。

- `capabilities.audit_task_ledger` 改前直接数 `status in ("pending","running")` ⇒
  `task_still_running` 58 条（`Conductor.verify_tasks` 同一条判据）；
- `Conductor.poke_generation` 的世代里那格「在飞数」也数 `status` ⇒ 同一批已收口的
  板项永远坐着，真机读数 `77:58:…`，改后 `77:1:…`。

## 根因（两处，同一个判据缺口）

板项行的 `status` 是类型标记（`conductor._item_row` 建行写死 `pending`；板的状态机
`_set_item` 只改 `item_state` / `item_close`）—— 拿 `status` 当活性，就把"已经收口的
通知"读成"还堆着的待办"。判据只有一处：`boardrows.row_is_open`（板项按 `item_state`、
代理行按 `status`），`boardrows.pending_reading` 与 `secretary_axis` 早就在用它。

## 判据

| 格 | 用例 | 它要证明的事 |
|---|---|---|
| a | `test_a_closed_board_items_are_not_reported_as_still_running` | 57 条已收口 + 1 条还开着 ⇒ 「还在跑」只有那 1 条 |
| b | `test_b_an_open_agent_row_is_still_reported` | 正控：代理行按 `status`，`pending` 仍报；在飞集合里的仍不报 |
| c | `test_c_reverting_to_status_turns_the_criterion_red` | 反真空：把 `row_is_open` 打桩回只读 `status` ⇒ 58 条回来，a 的判据必红 |
| d | `test_d_poke_generation_counts_only_open_rows` | 世代里那格在飞数：改后 1、收口后 0、打桩回 status ⇒ 58 |
| e | `test_e_verify_tasks_does_not_name_closed_items` | 同一条判据经 `Conductor.verify_tasks()`（产品入口）读出来也是同一个数 |

夹具用真入口建板项（`open_item` + `mark_item_seen`），不手写盘上行。
"""
from __future__ import annotations

import pathlib

import pytest

from agentflow import boardrows as BR
from agentflow import capabilities as C
from agentflow.conductor import Conductor, LocalBackend
from agentflow.secretary_vocab import LIVE_TASK_STATUSES
from agentflow.store import Store

#: 与真机 sylow-1 逐字同形：57 条已收口的板项 + 1 条还开着的。
N_CLOSED = 57
N_OPEN = 1


# ====================================================================== 判据本体


def _still_running(box: Conductor) -> list[str]:
    """`task_still_running` 那几条的编号（走产品的那个入口，不直接读内部表）。"""
    return sorted(i.task_id for i in box.task_issues() if i.code == "task_still_running")


def _problem(ids: list[str], *, expect: set[str]) -> str:
    """「还在跑」这一格读对了吗？返回问题串（空串 = 通过）。"""
    if len(ids) != len(expect) or set(ids) != set(expect):
        return (f"『还在跑』应当恰是 {sorted(expect)} 这 {len(expect)} 条，"
                f"实得 {len(ids)} 条：{ids}")
    return ""


def _status_only(row) -> bool:
    """改前那一口径（只读 `status`）—— 反真空用。"""
    return str(row.get("status") or "") in LIVE_TASK_STATUSES


# ====================================================================== 夹具


def _agent(box: Conductor, *, role: str, parent: str | None, depth: int,
           status: str, detail: str) -> str:
    row = {"role": role, "action": "run", "called_by": "M" if parent else "user",
           "parent_task_id": parent, "depth": depth,
           "input_key": f"c1fixdead:{role}:{detail}", "status": status,
           "outcome": "ok" if status == "done" else None,
           "refusal_reason": None, "instance": "", "detail": detail, "error": None,
           "started_at": "2026-11-23T13:00:00+08:00",
           "ended_at": "2026-11-23T13:05:00+08:00" if status == "done" else None,
           "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
           "kind": "", "expects": "", "item_state": "", "item_close": "",
           "seen_by": "", "seen_step": None, "keep_alive": False}
    return box._write_new_row(row, note=f"c1fixdead:agent:{role}")


def _sylow_shaped_workspace(tmp_path: pathlib.Path) -> tuple[Conductor, dict[str, str]]:
    """一个与 sylow-1 同形的台账：57 条已收口板项 + 1 条还开着的 + 3 条已收工代理行。"""
    ws = tmp_path / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    st = Store(ws)
    st.init()
    box = Conductor(st, policy=None, backend=LocalBackend({}))
    ids = {"M": _agent(box, role="M", parent=None, depth=1, status="done", detail="顶趟")}
    ids["D1"] = _agent(box, role="D", parent=ids["M"], depth=2, status="done", detail="D1")
    ids["F1"] = _agent(box, role="F", parent=ids["D1"], depth=3, status="done", detail="F1")
    for i in range(N_CLOSED):
        item = box.open_item(kind="notice", role="F", expects="ack", action="notice",
                             summary=f"已 ack 的通知 {i}", called_by="clock",
                             parent_task_id=ids["F1"], depth=4,
                             input_key=f"c1fixdead:notice:closed:{i}")
        state, why = box.mark_item_seen(item, by_task_id=ids["F1"], step=1 + i)
        assert state == "done", (i, state, why)
    open_item = box.open_item(kind="notice", role="F", expects="ack", action="notice",
                              summary="还没消的那一条", called_by="clock",
                              parent_task_id=ids["F1"], depth=4,
                              input_key="c1fixdead:notice:open")
    ids["open_item"] = open_item
    return box, ids


# ====================================================================== a 已收口不算


def test_a_closed_board_items_are_not_reported_as_still_running(
        tmp_path: pathlib.Path) -> None:
    """a：57 条已收口 + 1 条还开着 ⇒ `task_still_running` 只有那 1 条（改前 58）。"""
    box, ids = _sylow_shaped_workspace(tmp_path)
    ids_now = _still_running(box)
    assert _problem(ids_now, expect={ids["open_item"]}) == "", _problem(
        ids_now, expect={ids["open_item"]})
    # 读数里要能看出"这是一条板项、它未收口"（不是一句 status=pending 的假话）。
    issue = next(i for i in box.task_issues()
                 if i.code == "task_still_running" and i.task_id == ids["open_item"])
    assert BR.BOARD_ITEM_STATUS_MARK in issue.message, issue.message
    assert "未收口" in issue.message, issue.message


# ====================================================================== b 正控


def test_b_an_open_agent_row_is_still_reported(tmp_path: pathlib.Path) -> None:
    """b（正控）：代理行按 `status` 数 —— `pending`/`running` 仍报，在飞集合里的不报。

    这一条防的是"把判据改成恒 False 也能让 a 全绿"（真空）。
    """
    ws = tmp_path / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    st = Store(ws)
    st.init()
    box = Conductor(st, policy=None, backend=LocalBackend({}))
    root = _agent(box, role="M", parent=None, depth=1, status="done", detail="顶趟")
    zombie = _agent(box, role="F", parent=root, depth=2, status="pending", detail="卡住")
    live = _agent(box, role="G", parent=root, depth=2, status="running", detail="在飞")
    # 在飞集合里有它 ⇒ 不算"没有 worker 对应"。
    box._running.add(live)
    got = _still_running(box)
    assert _problem(got, expect={zombie}) == "", _problem(got, expect={zombie})
    box._running.discard(live)


# ====================================================================== c 反真空


def test_c_reverting_to_status_turns_the_criterion_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """c（反真空）：把 `row_is_open` 打桩回"只读 status" ⇒ 58 条假积压回来，a 必红。"""
    box, ids = _sylow_shaped_workspace(tmp_path)
    # 模拟旧工作区 legacy：把 57 条已收口板项的 status 改回 pending（item_state 仍 done）。
    with box.store.tx("tasks", actor="test") as tx:
        for r in box._tasks():
            if str(r.get("kind") or "") and str(r.get("item_state") or "") == "done":
                rr = dict(r)
                rr.update({"status": "pending", "outcome": None, "ended_at": None})
                tx.upsert("tasks", rr, note="test:legacy-status")
    assert _still_running(box) == [ids["open_item"]]
    monkeypatch.setattr(C, "row_is_open", _status_only)
    got = _still_running(box)
    assert len(got) == N_CLOSED + N_OPEN, (
        "打桩之后『还在跑』仍不是旧口径的数 ⇒ 打桩没接上：", got)
    assert _problem(got, expect={ids["open_item"]}), "打桩之后判据仍然全绿（没有分辨力）"


# ====================================================================== d 世代


def test_d_poke_generation_counts_only_open_rows(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """d：世代里那格在飞数按 `row_is_open` 数 —— 改后 1、收口后 0、打桩回 status ⇒ 58。

    世代是"读数期间台账变了吗"的比较点：它把已收口的板项一直算在 `running` 里，
    "这孩子还在跑"与"它早交差了"就落在同一代（`settlement_reading` 的 `retried` 失效）。
    """
    box, ids = _sylow_shaped_workspace(tmp_path)

    def in_flight(gen: str) -> int:
        # 格式是 `<行数>:<在飞数>:<最晚结束时刻>`；时刻里有冒号 ⇒ 只切两刀。
        parts = gen.split(":", 2)
        assert len(parts) == 3, gen
        return int(parts[1])

    gen = box.poke_generation()
    assert gen and in_flight(gen) == N_OPEN, (gen, in_flight(gen))

    # 反真空：模拟 legacy 行（status=pending、item_state=done）后打桩回只读 status ⇒
    # 57 条已收口的又回来了；两轴判据在 legacy 上仍只数 1 条。
    with box.store.tx("tasks", actor="test") as tx:
        for r in box._tasks():
            if str(r.get("kind") or "") and str(r.get("item_state") or "") == "done":
                rr = dict(r)
                rr.update({"status": "pending", "outcome": None, "ended_at": None})
                tx.upsert("tasks", rr, note="test:legacy-status")
    assert in_flight(box.poke_generation()) == N_OPEN
    monkeypatch.setattr(BR, "row_is_open", _status_only)
    old = box.poke_generation()
    assert in_flight(old) == N_CLOSED + N_OPEN, (old, in_flight(old))
    monkeypatch.undo()

    # 最后一条开着的板项收口 ⇒ 在飞数落 0，世代必须变（否则"孩子们都回来了"会过期）。
    state, why = box.mark_item_seen(ids["open_item"], by_task_id=ids["F1"], step=99)
    assert state == "done", (state, why)
    closed = box.poke_generation()
    assert in_flight(closed) == 0, (closed, in_flight(closed))
    assert closed != gen, (gen, closed)


# ====================================================================== e 产品入口


def test_e_verify_tasks_does_not_name_closed_items(tmp_path: pathlib.Path) -> None:
    """e：同一条判据经 `Conductor.verify_tasks()`（产品入口）读出来也是同一个结论。"""
    box, ids = _sylow_shaped_workspace(tmp_path)
    lines = [ln for ln in box.verify_tasks() if "[task_still_running]" in ln]
    assert len(lines) == N_OPEN, lines
    assert ids["open_item"] in lines[0], lines
    closed_ids = {str(r.get("task_id")) for r in box._tasks()
                  if str(r.get("kind") or "") and str(r.get("item_state") or "") == "done"}
    assert len(closed_ids) == N_CLOSED, len(closed_ids)
    for tid in closed_ids:
        assert tid not in lines[0], (tid, lines)
