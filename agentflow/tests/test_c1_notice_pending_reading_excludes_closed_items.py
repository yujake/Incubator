# -*- coding: utf-8 -*-
"""判据 ②：notice 已收口之后，「pending 读数」不许再把它算成待办（C1FIX-TOOLS，2026-11-23）。

## 现场（真机 C-1，`projects/sylow-1/data/tasks.json`，2026-11-23 14:35 快照）

    77 行 = 19 条实例行（全 done）+ 54 条 notice + 4 条 message
    status=pending 的行：58
    其中 item_state=done 的板项：57（53 条 item_close=acked / 3 条 completed / 1 条还开着 seen）
    ⇒ 「pending 58」里 57 条是早已收口的通知，真要有人处理的只有 1 条
    （B 的任务 t-000032 名下 27 条全是这一档）。

   ## 2026-12-19 治本：读即收口的东西真的收口
   
   业主最新口令：「这个读数要治本，读即收口的东西要真的读即收口」。收口时
   `_set_item(done)` 现在同拍落 `status=done` + `outcome` + `ended_at`；`pending_reading`
   的 `raw`（直接数 status）与规范 `total` 因此一致。仍保留两轴判据 `boardrows.row_is_open`
   作为旧工作区/legacy 行的兜底（c 格把一行改回旧形态来反真空）。

## 三格

| 格 | 用例 | 它要证明的事 |
|---|---|---|
   | a | `test_a_an_acked_notice_leaves_the_pending_reading` | 收口之后：`pending_reading.total` 0、`raw` 0、`gap` 0；`board_readings.open_rows` 0；`dispose.board_items_left` 0；盘上 `status=done` / `outcome=ok` / `ended_at` 有值 |
| b | `test_b_an_open_notice_is_still_pending` | 负控：还开着的通知照旧算待办（这一批不许把读数改成恒 0） |
   | c | `test_c_removing_the_two_axis_predicate_brings_the_fake_backlog_back` | 反真空：把一行改回 legacy（status=pending 而 item_state=done）⇒ 两轴读数 total 0/raw 1；把 `row_is_open` 打桩成只看 status ⇒ 假积压回到 total 1 |

判据本体只有 `_problems(...)`：a/b 必须为空，c 必须非空。
"""
from __future__ import annotations

import json
import pathlib
from typing import Any, Mapping

import pytest

from agentflow import boardrows as BR
from agentflow import secretary_vocab as SV
from agentflow.conductor import Conductor, LocalBackend
from agentflow.store import Store


# ====================================================================== 夹具


def _ws(tmp_path: pathlib.Path) -> tuple[Store, Conductor]:
    root = tmp_path / "ws"
    root.mkdir(parents=True, exist_ok=True)
    st = Store(root)
    st.init()
    return st, Conductor(st, policy=None, backend=LocalBackend({}))


def _top_run(box: Conductor) -> str:
    return box.open_top_level_run("M", "顶层那一趟")


def _finish_top(box: Conductor, owner: str) -> None:
    """把顶趟行写成终态：于是台账里"还开着"的只剩被测的那条板项。

    为什么不留着它 `running`：`pending_reading` 的代理轴会把在跑的顶趟行算成"还开着"
    （那是它的正当语义），而这一条要分辨的是板项那一轴。
    """
    box.finish(owner, status="done", outcome="ok", detail="夹具：顶趟已收工")


def _notice(box: Conductor, *, owner: str | None, key: str) -> str:
    """一条信息型通知（`kind="notice"`、`expects="ack"`）—— 与 `_emit_settlement` 同形。"""
    return box.open_item(kind="notice", role="F", expects="ack", action="notice",
                         summary=f"到点通知（{key}）", called_by="clock",
                         parent_task_id=owner, depth=2 if owner else 1,
                         input_key=f"pending-reading:{key}")


def _disk_row(st: Store, item_id: str) -> dict[str, Any]:
    return next(dict(r) for r in st.rows("tasks") if str(r.get("task_id")) == item_id)


def _readings(box: Conductor) -> dict[str, Any]:
    """本判据读的三处口径（都从盘上现算，不缓存）。"""
    rows = [dict(r) for r in box.store.rows("tasks")]
    return {
        "pending": BR.pending_reading(rows),
        "board": box.board_readings(),
        "dispose": box.dispose(),
    }


def _problems(*, readings: Mapping[str, Any], disk_row: Mapping[str, Any],
              expect_closed: bool, legacy_row: bool = False) -> list[str]:
    """判据本体（唯一一份）：这一条已收口的通知在 pending 读数里算不算待办。

    `expect_closed=True`：它已收口 ⇒ 读数必须排除它（a 格）；
    `expect_closed=False`：它还开着 / 或者被改回旧口径 ⇒ 读数必须把它算进来（b、c 格）。
    """
    bad: list[str] = []
    pend = dict(readings["pending"])
    board = dict(readings["board"])
    left = int(dict(readings["dispose"]).get("board_items_left") or 0)
    if expect_closed:
        if int(pend.get("total") or 0) != 0:
            bad.append(f"pending_reading.total={pend.get('total')} ⇒ 已收口的通知仍被算成待办")
        if int(pend.get("raw") or 0) != 0:
            bad.append(f"pending_reading.raw={pend.get('raw')} ⇒ 盘上 status 没真落 done")
        if int(pend.get("gap") or 0) != 0:
            bad.append(f"pending_reading.gap={pend.get('gap')} ⇒ 两根轴读数还不一致")
        if int(board.get("open_rows") or 0) != 0:
            bad.append(f"board_readings.open_rows={board.get('open_rows')} ⇒ 板上还有没消的")
        if int(board.get("board_rows") or 0) != 1:
            bad.append(f"board_readings.board_rows={board.get('board_rows')} ⇒ 行数读数丢了")
        if left != 0:
            bad.append(f"dispose.board_items_left={left} ⇒ 收工读数还在报「还剩几条没消」")
    else:
        if int(pend.get("total") or 0) != 1:
            bad.append(f"pending_reading.total={pend.get('total')} ⇒ 开着的通知没有被算成待办"
                       "（读数塌成恒 0 与假积压是同一族的病）")
        if left != 1:
            bad.append(f"dispose.board_items_left={left} ⇒ 开着的通知没有被算成未消")
    if not legacy_row:
        want = "done" if expect_closed else "pending"
        if str(disk_row.get("status") or "") != want:
            bad.append(f"盘上 status={disk_row.get('status')!r} ⇒ 应为 {want!r}")
    return bad


# ====================================================================== a 已收口


def test_a_an_acked_notice_leaves_the_pending_reading(tmp_path: pathlib.Path) -> None:
    """a：走真收口入口（信息型通知渲染即收口）之后，pending 读数不再算它。"""
    st, box = _ws(tmp_path)
    owner = _top_run(box)
    item = _notice(box, owner=owner, key="acked")
    state, note = box.mark_item_seen(item, by_task_id=owner, step=1)
    assert state == "done", (state, note)
    _finish_top(box, owner)
    row = _disk_row(st, item)
    assert (row["item_state"], row["item_close"]) == ("done", "acked"), row
    assert (row["status"], row["outcome"]) == ("done", "ok"), row
    assert str(row.get("ended_at") or ""), row
    readings = _readings(box)
    assert _problems(readings=readings, disk_row=row, expect_closed=True) == [], (
        json.dumps({"pending": readings["pending"], "board": readings["board"],
                    "dispose": readings["dispose"], "row": row},
                   ensure_ascii=False, default=str))


# ====================================================================== b 还开着


def test_b_an_open_notice_is_still_pending(tmp_path: pathlib.Path) -> None:
    """b（负控）：还开着的通知照旧算待办 —— 这一批不许把读数改成恒 0。"""
    st, box = _ws(tmp_path)
    owner = _top_run(box)
    item = _notice(box, owner=owner, key="open")
    _finish_top(box, owner)
    row = _disk_row(st, item)
    assert (row["item_state"], row["item_close"]) == ("queued", ""), row
    readings = _readings(box)
    assert _problems(readings=readings, disk_row=row, expect_closed=False) == [], (
        json.dumps({"pending": readings["pending"], "dispose": readings["dispose"]},
                   ensure_ascii=False, default=str))


# ====================================================================== c 反真空


def test_c_removing_the_two_axis_predicate_brings_the_fake_backlog_back(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """c（反真空）：把一行改回 legacy（status=pending、item_state=done）⇒ 两轴读数不数它；
    再把 `boardrows.row_is_open` 打桩成只看 status ⇒ 假积压回来，判据必红。
    """
    st, box = _ws(tmp_path)
    owner = _top_run(box)
    item = _notice(box, owner=owner, key="acked")
    assert box.mark_item_seen(item, by_task_id=owner, step=1)[0] == "done"
    _finish_top(box, owner)
    # 模拟旧工作区 legacy 行：收口后 status 没同步（item_state 仍 done/acked）。
    legacy = dict(_disk_row(st, item))
    legacy.update({"status": "pending", "outcome": None, "ended_at": None})
    with st.tx("tasks", actor="test") as tx:
        tx.upsert("tasks", legacy, note="test:legacy-status")
    row = _disk_row(st, item)
    two_axis = _readings(box)
    assert int(two_axis["pending"].get("total") or 0) == 0, two_axis["pending"]
    assert int(two_axis["pending"].get("raw") or 0) == 1, two_axis["pending"]
    assert int(two_axis["pending"].get("gap") or 0) == 1, two_axis["pending"]
    assert int(two_axis["dispose"].get("board_items_left") or 0) == 0, two_axis["dispose"]

    def _old_reading(r: Mapping[str, Any]) -> bool:
        """改前口径：只问 `status`（板项行的 status 恒 pending ⇒ 全被算成待办）。"""
        return str(r.get("status") or "") in SV.LIVE_TASK_STATUSES

    monkeypatch.setattr(BR, "row_is_open", _old_reading)
    readings = _readings(box)
    assert int(readings["pending"].get("total") or 0) == 1, readings["pending"]
    assert int(readings["pending"].get("gap") or 0) == 0, readings["pending"]
    assert int(readings["dispose"].get("board_items_left") or 0) == 1, readings["dispose"]
    bad = _problems(readings=readings, disk_row=row, expect_closed=True,
        legacy_row=True)
    assert bad, ("把两轴判据摘掉之后判据仍然全绿（夹具没有分辨力）："
              + json.dumps(readings["pending"], ensure_ascii=False))
