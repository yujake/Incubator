# -*- coding: utf-8 -*-
"""判据 ②：notice 已收口之后，「pending 读数」不许再把它算成待办（C1FIX-TOOLS，2026-11-23）。

## 现场（真机 C-1，`projects/sylow-1/data/tasks.json`，2026-11-23 14:35 快照）

    77 行 = 19 条实例行（全 done）+ 54 条 notice + 4 条 message
    status=pending 的行：58
    其中 item_state=done 的板项：57（53 条 item_close=acked / 3 条 completed / 1 条还开着 seen）
    ⇒ 「pending 58」里 57 条是早已收口的通知，真要有人处理的只有 1 条
    （B 的任务 t-000032 名下 27 条全是这一档）。

## 为什么选「读数排除」而不是「收口时把 `status` 同步落定」

两条路都治本，本路选的是一条、理由是另一条会撞业主的硬边界：

- 板项行的 `status` 是类型标记（`conductor._item_row` 建行写死 `pending`，板的状态机
  `_set_item` 只改 `item_state`）。把它在收口时改成 `done` 会让同一行看起来像"一次跑完的
  召唤"：`schema.Task.validate` 要求 `status=done` 必须带 `outcome` / `ended_at` /
  `detail`，而板项不是一次调用、没有结局这一说 —— 于是要么给它编一个 outcome（改
  schema 语义），要么让它不合法。业主 D12 明令不许改 `status` 语义，判据
  `tests/test_a_board_item_shows_its_item_state.py` 的 c/e 两格把这条边界钉成了机器读数
  （盘上那一格仍是 `pending`、改成 `done` 会被 schema 拒）。
- 所以判据放在读数面：问"还欠着活吗"时，板项按 `item_state`、代理行按 `status` ——
  唯一实现是 `boardrows.row_is_open`（`pending_reading` 是它的汇总口径）。

## 三格

| 格 | 用例 | 它要证明的事 |
|---|---|---|
| a | `test_a_an_acked_notice_leaves_the_pending_reading` | 收口之后：`pending_reading.total` 0、`raw` 仍 1、`gap` 1；`board_readings.open_rows` 0；`dispose.board_items_left` 0；盘上 `status` 仍是 `pending`（D12 边界不动） |
| b | `test_b_an_open_notice_is_still_pending` | 负控：还开着的通知照旧算待办（这一批不许把读数改成恒 0） |
| c | `test_c_removing_the_two_axis_predicate_brings_the_fake_backlog_back` | 反真空：把 `row_is_open` 打桩成"只看 status"（改前口径）⇒ 同一夹具的读数回到 58 式的假积压 |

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
              expect_closed: bool) -> list[str]:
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
        if int(pend.get("raw") or 0) != 1:
            bad.append(f"pending_reading.raw={pend.get('raw')} ⇒ 旧口径读数丢了"
                       "（它是反真空那一半，必须还在）")
        if int(pend.get("gap") or 0) != 1:
            bad.append(f"pending_reading.gap={pend.get('gap')} ⇒ 两个口径没有分开")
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
    # D12 边界（两条都要在）：盘上那一格是类型标记，不由收口改写。
    if str(disk_row.get("status") or "") != "pending":
        bad.append(f"盘上 status={disk_row.get('status')!r} ⇒ 板项的 status 被同步落定了，"
                   "那是另一条路（要改 schema 的 status 语义，业主 D12 明令不许）")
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
    """c（反真空）：把两轴判据打桩成改前的「只看 status」⇒ 假积压回来，判据必红。

    打的是 `boardrows.row_is_open`：它是"还欠着活吗"的唯一实现，`pending_reading`、
    `board_readings` 与 `dispose` 三处都只经它（打桩之后三处一起回到旧口径 —— 这也是
    "同一处口径"的证据：若哪一处自己另写了一份判据，它不会跟着变）。
    """
    st, box = _ws(tmp_path)
    owner = _top_run(box)
    item = _notice(box, owner=owner, key="acked")
    assert box.mark_item_seen(item, by_task_id=owner, step=1)[0] == "done"
    _finish_top(box, owner)
    row = _disk_row(st, item)

    def _old_reading(r: Mapping[str, Any]) -> bool:
        """改前口径：只问 `status`（板项行的 status 恒 pending ⇒ 全被算成待办）。"""
        return str(r.get("status") or "") in SV.LIVE_TASK_STATUSES

    monkeypatch.setattr(BR, "row_is_open", _old_reading)
    readings = _readings(box)
    assert int(readings["pending"].get("total") or 0) == 1, readings["pending"]
    assert int(readings["pending"].get("gap") or 0) == 0, readings["pending"]
    assert int(readings["dispose"].get("board_items_left") or 0) == 1, readings["dispose"]
    bad = _problems(readings=readings, disk_row=row, expect_closed=True)
    assert bad, ("把两轴判据摘掉之后判据仍然全绿（夹具没有分辨力）："
                 + json.dumps(readings["pending"], ensure_ascii=False))
