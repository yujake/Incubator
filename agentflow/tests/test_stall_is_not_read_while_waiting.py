# -*- coding: utf-8 -*-
"""判据（停滞只在"该跑而没跑"那一档）：挂着钟等（待机）不许被标成疑似停滞。

## 事故形态（真机 my-research-1，08:2x）

`t-001032` 的最后一步是 `clock.timer_start`（理由逐字：「V 那一趟还在跑，按规矩挂
时钟等它收口，不重派也不空转」）。它的 `out/steps/t-001032.jsonl` 最后一行停在
08:08:33，而 `out/clock/state.json` 里 `tm-001151` 仍是 `pending`、`wait_for=task:t-001075`
⇒ 它在等子代理，不是在空转。同一页另一条 `t-001075` 的"停滞 15 分钟"更露骨：
它最后一条 step 是 08:06:30，但之后 `llm_call` 还落在 08:08:17 / 08:09:45 / 08:12:51
—— 它在等模型（且每一步都被秘书打回重来），不是死了。

## 这一条钉什么

停滞读数（`agent_state` 的 `stalled` / `stalled_sec`）只在 `flying` 档给：
同一份旧步进落痕下，挂着钟（`park_state=parked`）⇒ `standby` 且
`stalled=False` / `stalled_sec=None`。待机是"在等"，不是"该跑而没跑"。

## 反真空（两端）

把那条挂钟摘掉、同一份旧步进落痕 ⇒ 它必须回到 `flying` + `stalled=True`
（`stalled_sec` 仍读得出）。只剩前一半的判据是真空的：一个恒 `stalled=False`
的读数也能让正题全绿。
"""
from __future__ import annotations

from agentflow.conductor import AGENT_STATE_FLYING, AGENT_STATE_STANDBY, agent_state

STALL = {"task_id": "t-1", "step": 3, "at": "2026-12-09T08:06:30+08:00", "sec": 1000.0}


def _clock(*, rows: list[dict[str, str]]) -> dict[str, object]:
    return {
        "checked": True,
        "rows": rows,
        "stall": dict(STALL),
        "stall_checked": True,
        "stall_threshold_sec": 600.0,
        "pending_total": len(rows),
    }


def test_waiting_on_a_clock_is_standby_and_never_called_stalled() -> None:
    row = {"task_id": "t-1", "status": "running"}

    # 正题：挂着钟等 ⇒ 待机；旧步进落痕（1000s > 600s）不许把它标成停滞。
    parked = agent_state(
        row=row,
        wait=_clock(rows=[{"id": "tm-001151", "kind": "timer", "park_state": "parked"}]))
    assert parked["state"] == AGENT_STATE_STANDBY, parked
    assert parked["stalled"] is False, parked
    assert parked["stalled_sec"] is None, parked
    assert parked["stalled_reason"] == "", parked

    # 反真空：把那条挂钟摘掉 ⇒ 同一份旧步进落痕必须读成 flying + stalled。
    bare = agent_state(row=row, wait=_clock(rows=[]))
    assert bare["state"] == AGENT_STATE_FLYING, bare
    assert bare["stalled"] is True, bare
    assert isinstance(bare["stalled_sec"], float) and bare["stalled_sec"] > 600, bare
