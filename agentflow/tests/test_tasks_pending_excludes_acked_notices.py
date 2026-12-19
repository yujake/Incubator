# -*- coding: utf-8 -*-
"""「pending 任务数」不许把已收口的 notice 算进来（C-1 缺陷 ②）。

## 现场（真机 `projects/sylow-1` / sid `2026-11-22e`）

`data/tasks.json` 77 行：

    54 条 kind=notice + 4 条 kind=message，status 全是 pending
    其中 57 条 item_state=done（53 条 notice 是 item_close=acked，另有 completed/acked 的）
    ⇒ 直接数 status：pending 58
    ⇒ 按生命周期数：真开着 1 条（一条 item_state=seen 的 notice）

C-1 引用的「pending 58 是假积压」就是这一格。根因是两处不同步，不是数错了：

- `conductor._item_row`（`conductor.py::Conductor._item_row`）建行时把 `status` 写成 `pending`；
- 板的状态机 `_set_item` 只写 `item_state` / `item_close`（`conductor.py:5935-5954`）；
- 于是盘上同形：`(status="pending", item_state="done", item_close="acked")`。

## 为什么修在读数侧（二选一的理由）

让 `status` 跟着 `item_state` 落定要过两道闸，任何一道都不是本路能过的：

1. `schema.Task.validate`：`status="done"` 必须有 `outcome` / `ended_at` / `detail`
   （`schema.py::Task.validate`），而板项行没有"结局"这一说；
2. 业主明令「不许改 `schema` 的 `status` 语义」—— 这条边界被
   `tests/test_a_board_item_shows_its_item_state.py` 的 e 条钉成可执行读数，
   而 `schema.py` 本身在 FC-27 的 `schema-migration` 区（只许人写）。

所以选另一条：pending 读数按生命周期那一轴数。判据只有一处
（`boardrows.row_is_open`：板项按 `item_state`、代理行按 `status`），两个消费者接上：

- `Conductor.stats()["pending"]`（`conductor.ledger(view="stats")` 的编排读数）；
- `Conductor.board_readings()["open_rows"]`（板上「还欠着活的」那一个数）。

`stats()["pending"]["raw"]` 仍给旧口径（直接数 `status`）—— 它是反真空读数：
两者之差 `gap` 就是"类型标记被当成状态"的量，读的人不必自己减。

## 判据

| 格 | 用例 | 它钉的是什么 |
|---|---|---|
| a | `test_a_closed_notice_is_not_pending` | 2 条已收口的 notice 不计入 pending；`raw` 也不再数它们；`gap` 0 |
| b | `test_b_board_readings_separates_rows_from_open` | `board_rows`（含已收口）与 `open_rows`（真欠活）两个量各自一个名 |
| c | `test_c_disk_status_is_untouched` | 盘上那格也真落 `status=done` / `outcome=ok` / `ended_at` |
| d | `test_d_anti_vacuum_status_axis_turns_it_red` | 反真空：改回 legacy 行仍由两轴挡住；打桩成只读 `status` ⇒ a 必红 |
"""
from __future__ import annotations

import pathlib

import pytest

from agentflow import boardrows as BR
from agentflow.conductor import Conductor, LocalBackend
from agentflow.secretary_vocab import LIVE_TASK_STATUSES
from agentflow.store import Store

#: 夹具：两条已收口 + 一条还开着的 notice。
N_CLOSED = 2
N_OPEN = 1


# ====================================================================== 夹具


def _ws(tmp_path: pathlib.Path) -> tuple[pathlib.Path, Conductor, dict[str, str]]:
    """M（根）→ D1（父）→ F1：F1 名下 3 条 notice，两条在渲染那一拍收口、一条还开着。"""
    ws = tmp_path / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    st = Store(ws)
    st.init()
    box = Conductor(st, policy=None, backend=LocalBackend({}))
    ids = {"M": _agent(box, role="M", parent=None, detail="顶趟")}
    ids["D1"] = _agent(box, role="D", parent=ids["M"], detail="D1")
    ids["F1"] = _agent(box, role="F", parent=ids["D1"], detail="F1")
    return ws, box, ids


def _agent(box: Conductor, *, role: str, parent: str | None, detail: str) -> str:
    """一个已经收工的代理行（`status=done`）—— 夹具只让板项那一轴有未收口的行。"""
    return box._write_new_row({
        "role": role, "action": "run", "called_by": (parent and "M") or "user",
        "parent_task_id": parent, "depth": (1 if parent is None else 2),
        "input_key": f"c1rootfix:{role}:{detail}", "status": "done", "outcome": "ok",
        "refusal_reason": None, "instance": "", "detail": detail, "error": None,
        "started_at": "2026-11-23T13:00:00+08:00", "ended_at": "2026-11-23T13:05:00+08:00",
        "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
        "kind": "", "expects": "", "item_state": "", "item_close": "",
        "seen_by": "", "seen_step": None, "keep_alive": False,
    }, note=f"c1rootfix:agent:{role}")


def _notices(box: Conductor, ids: dict[str, str]) -> tuple[list[str], list[str]]:
    """`(已收口的那几条, 还开着的那一条)` —— 收口一律走真入口（渲染即收口）。"""
    closed: list[str] = []
    for i in range(N_CLOSED):
        item = box.open_item(kind="notice", role="F", expects="ack", action="notice",
                             summary=f"可收录通知 {i}（已 ack）", called_by="clock",
                             parent_task_id=ids["F1"], depth=2,
                             input_key=f"c1rootfix:notice:closed:{i}")
        state, why = box.mark_item_seen(item, by_task_id=ids["F1"], step=1 + i)
        assert state == "done", (state, why)
        closed.append(item)
    still_open = box.open_item(kind="notice", role="F", expects="ack", action="notice",
                               summary="还没消的那一条", called_by="clock",
                               parent_task_id=ids["F1"], depth=2,
                               input_key="c1rootfix:notice:open")
    return closed, [still_open]


def _disk(box: Conductor, item_id: str) -> dict:
    return next(dict(r) for r in box._tasks()
                if str(r.get("task_id") or "") == str(item_id))


def _assert_pending_is_lifecycle(box: Conductor) -> dict:
    """a / d 共用的断言体：pending 只数"还欠着活的"那些行。"""
    pend = dict(box.stats().get("pending") or {})
    assert pend.get("checked") is True, pend
    assert pend["total"] == N_OPEN, (
        f"pending 的 total 应当是 {N_OPEN}（真开着的那几条），实得 {pend['total']}：{pend}")
    assert pend["items"] == N_OPEN and pend["agents"] == 0, pend
    assert pend["by_kind"] == {"notice": N_OPEN}, pend
    # 2026-12-19 治本：盘上 status 也真落 done ⇒ raw 与 total 一致，不再有假积压。
    assert pend["raw"] == N_OPEN, pend
    assert pend["gap"] == 0, pend
    return pend


# ====================================================================== a 已收口不算


def test_a_a_closed_notice_is_not_pending(tmp_path: pathlib.Path) -> None:
    """a. `item_state=done` 的 notice 不再计入 pending；计数两轴分开。"""
    _ws_path, box, ids = _ws(tmp_path)
    closed, _open_items = _notices(box, ids)
    pend = _assert_pending_is_lifecycle(box)
    assert pend["open_ids"] == sorted(_open_items), pend
    for item in closed:
        assert item not in pend["open_ids"], (item, pend)
    # 同一条读数经工具面读出来也是同一个数（`conductor.ledger(view="stats")`）。
    from agentflow.tools import build_for_role

    reg = build_for_role("M", store=box.store, workspace_root=box.store.root).registry
    reg.bound_role = "M"
    got = reg.call("conductor.ledger", view="stats")
    assert got.ok, got.error
    assert int(got.unwrap()["stats"]["pending"]["total"]) == N_OPEN, got.unwrap()["stats"]


# ====================================================================== b 两个量两个名


def test_b_board_readings_separates_rows_from_open(tmp_path: pathlib.Path) -> None:
    """b. `board_rows`（含已收口）与 `open_rows`（真欠活）不混。"""
    _ws_path, box, ids = _ws(tmp_path)
    closed, open_items = _notices(box, ids)
    rd = dict(box.board_readings())
    assert rd["checked"] is True, rd
    assert rd["board_rows"] == N_CLOSED + N_OPEN, rd
    assert rd["open_rows"] == N_OPEN, rd
    assert rd["by_state"]["done"] == N_CLOSED, rd
    assert rd["by_state"]["queued"] == N_OPEN, rd
    assert all(_disk(box, i)["item_state"] == "done" for i in closed)
    assert all(_disk(box, i)["item_state"] == "queued" for i in open_items)
    # 看板那个"还挂着什么"的视图与 open_rows 同一个结论。
    view = dict(box.board_view())
    assert view["board_open_count"] == N_OPEN, view


# ====================================================================== c 盘上那格没动


def test_c_disk_status_is_untouched(tmp_path: pathlib.Path) -> None:
    """c. 盘上 `status` 仍是 `pending`（类型标记），收口只在 `item_state` 那一轴。

    这一条同时钉"为什么修在读数侧"：把盘上那格改成 `done` 需要给板项编一个 `outcome`
    与 `ended_at`，而那是改 `schema` 的语义（业主明令不许，见模块 docstring）。
    """
    _ws_path, box, ids = _ws(tmp_path)
    closed, _open_items = _notices(box, ids)
    for item in closed:
        row = _disk(box, item)
        assert row["status"] == "done", row
        assert row["outcome"] == "ok", row
        assert str(row.get("ended_at") or ""), row
        assert (row["item_state"], row["item_close"]) == ("done", "acked"), row
    for item in _open_items:
        row = _disk(box, item)
        assert (row["status"], row["outcome"], row["ended_at"]) == ("pending", None, None), row


# ====================================================================== d 反真空


def test_d_anti_vacuum_status_axis_turns_it_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """d. 反真空：把 `row_is_open` 打桩成"只读 status" ⇒ a 的断言必须红。

    打桩只摘"哪一根轴"这一处（`boardrows.row_is_open`），候选行、收口入口、读表全走
    真路径 —— 于是这一条证明 a 靠的是那一处判定，不是"数出来恰好等于 1"。
    """
    _ws_path, box, ids = _ws(tmp_path)
    closed, _open_items = _notices(box, ids)
    # 治本后真实收口 status 已 done；反真空用 legacy 行（status 未同步）：
    # 两轴判据仍把它挡在 total 外，只有把 row_is_open 打桩成只看 status 才回到假积压。
    legacy = dict(_disk(box, closed[0]))
    legacy.update({"status": "pending", "outcome": None, "ended_at": None})
    with box.store.tx("tasks", actor="test") as tx:
        tx.upsert("tasks", legacy, note="test:legacy-status")
    two_axis = dict(box.stats().get("pending") or {})
    assert two_axis["total"] == N_OPEN, two_axis
    assert two_axis["raw"] == N_OPEN + 1, two_axis
    assert two_axis["gap"] == 1, two_axis

    def _status_only(row) -> bool:
        return str(row.get("status") or "") in LIVE_TASK_STATUSES

    monkeypatch.setattr(BR, "row_is_open", _status_only)
    pend = dict(box.stats().get("pending") or {})
    assert pend["total"] == N_OPEN + 1, (
        "打桩之后 pending 仍不是旧口径的数 ⇒ 打桩没接上：", pend)
    with pytest.raises(AssertionError):
        _assert_pending_is_lifecycle(box)
