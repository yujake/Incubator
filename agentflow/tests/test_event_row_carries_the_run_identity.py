# -*- coding: utf-8 -*-
"""判据：事件的「属于哪一趟 / 这一趟怎么收的」必须读得到（2026-12-11 读数白名单审计）。

| # | 读哪一格 | 这一条钉什么 |
|---|---|---|
| ① | `readers._EVENT_FIELDS` | `task_id` 与收工四个读数（`stop_reason` / `steps` / `spend` / `final_gaps_reading`）都放行 |
| ② | 反真空 | 只把 `task_id` 从白名单里摘掉 ⇒ 那一列消失，而四个收工读数仍在（红的是那一格，不是整表） |
| ③ | `EventRow.stopped` | 声明有、生产者没有的那一格已从两处一起删掉 |

夹具的键逐字取自 `agent_loop.run()` 收尾时写 `agent_run_end` 的那一段（`task_id` /
`stop_reason` / `steps` / `spend` / `final_gaps_reading` 同名同形），不是为了让判据变绿编的。
"""
from __future__ import annotations

import pathlib

import pytest

from agentflow import sessions as SS
from agentflow.webui import readers as R

SID = "s-run"
RUN_ID = "t-000123"
TS = "2026-12-11T08:00:00+08:00"


def _workspace(tmp_path: pathlib.Path) -> pathlib.Path:
    """一段最小会话：开场 → 一步 → 收工，收工那一行带四个读数。"""
    root = tmp_path / "ws"
    root.mkdir()
    SS.append(root, {"kind": "agent_run_start", "role": "A", "task_id": RUN_ID,
                     "instance": "A1", "ts": TS}, sid=SID)
    SS.append(root, {"kind": "agent_step", "role": "A", "task_id": RUN_ID,
                     "index": 0, "shape": "tool", "ts": TS}, sid=SID)
    SS.append(root, {"kind": "agent_run_end", "role": "A", "task_id": RUN_ID,
                     "stop_reason": "final", "steps": 7,
                     "spend": {"calls": 3, "tokens_in": 10, "tokens_out": 20,
                               "usd": 0.5, "unknown_usd_calls": 0},
                     "final_gaps_reading": {"checked": True, "total": 2,
                                            "unsigned": 1, "stmt_ids": ["000007"]},
                     "ts": TS}, sid=SID)
    return root


def _event_row_fields() -> list[str]:
    """白名单里的键名（`_EVENT_FIELDS` 是 (键, TS 类型) 二元组的一串）。"""
    return [key for key, _ts in R._EVENT_FIELDS]


def test_the_run_end_row_carries_the_run_id_and_the_four_closing_readings(
        tmp_path: pathlib.Path) -> None:
    """正控：收工那一行上五个读数都在，且声明面（`EventRow`）同步。"""
    root = _workspace(tmp_path)
    rows = R.run_events(root, SID)["events"]
    end = rows[-1]
    assert end["task_id"] == RUN_ID, end
    assert end["stop_reason"] == "final", end
    assert end["steps"] == 7, end
    assert end["spend"]["usd"] == 0.5, end
    assert end["final_gaps_reading"]["unsigned"] == 1, end
    # 声明面同步：读得出来的键必须是 `EventRow` 声明过的子集（C 契约同一条口径）。
    declared = set(R.ts_fields()["EventRow"])
    assert {"task_id", "stop_reason", "steps", "spend",
            "final_gaps_reading"} <= declared, sorted(declared)
    # 与趟次那一栏同源：同一趟的 `task_id` 在两个读口上是同一个号。
    assert R.run_view(root, SID)["runs"][0]["task_id"] == RUN_ID


def test_dropping_task_id_takes_that_column_away_and_leaves_the_rest(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空：只摘 `task_id` ⇒ 那一列消失；四个收工读数照旧在（断言盯的是那一格）。"""
    root = _workspace(tmp_path)
    monkeypatch.setattr(R, "_EVENT_FIELDS", tuple(
        (key, ts) for key, ts in R._EVENT_FIELDS if key != "task_id"))
    end = R.run_events(root, SID)["events"][-1]
    assert "task_id" not in end, end
    assert (end["stop_reason"], end["steps"]) == ("final", 7), end
    assert end["final_gaps_reading"]["unsigned"] == 1, end
    assert end["spend"]["calls"] == 3, end


def test_the_declared_stopped_cell_is_gone_because_nothing_writes_it(
        tmp_path: pathlib.Path) -> None:
    """`stopped` 声明过、生产者为零：两处一起删，而且它不再是会被读出来的读数。"""
    assert "stopped" not in _event_row_fields(), _event_row_fields()
    assert "stopped" not in set(R.ts_fields()["EventRow"])
    root = tmp_path / "ws"
    root.mkdir()
    # 真塞一个 `stopped` 进事件行：它不白名单里了 ⇒ 不出现（删的是"读侧声明"，不是"盘上历史"）。
    SS.append(root, {"kind": "agent_step", "role": "A", "stopped": True, "ts": TS},
              sid=SID)
    row = R.run_events(root, SID)["events"][0]
    assert "stopped" not in row, row


def test_the_generated_types_carry_the_five_cells_and_not_stopped() -> None:
    """生成物同一次对齐：`ui/src/types.ts` 的 `EventRow` 有那五格、没有 `stopped`。

    这一步不重写生成物（生成器是 `agentflow/web/emit_types.py`），只核它现在与
    `_TS_TYPES` 一致 —— 声明改了而生成物没重生成时，这条与契约 C 一起红。
    """
    path = pathlib.Path(__file__).resolve().parents[1] / "ui" / "src" / "types.ts"
    text = path.read_text(encoding="utf-8")
    start = text.index("export interface EventRow {")
    body = text[start:text.index("}", start)]
    for cell in ("task_id?", "stop_reason?", "steps?", "spend?",
                 "final_gaps_reading?"):
        assert cell in body, (cell, body)
    assert "stopped" not in body, body
