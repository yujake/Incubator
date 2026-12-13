# -*- coding: utf-8 -*-
"""父侧监控要读得到「待机子代理在等哪条计时器」（业主 2026-12-04 点名的那一格）。

## 现场（`projects/task-eda-rank-1`，收工门读数逐字）

```text
retire 不干净：t-000182（t-000182现在是待机：读不到它在等什么：state=standby，
  而 waiters / waiting_for / busy_roots / wait_any 四格全空（state_re…）
盘上时钟簿记：t-000182 名下唯一还没回来的是 tm-000573
  （kind=lifeline、to=self、purpose=「保活：等与你有关的东西（框架自带，代理不用管它）」）
```

⇒ 四格全空是对的（它没在等任何"事"，只挂着一条保活钟），但父侧读不到"它挂着什么"，
   于是销号门只能说"读不到"。

## 判据

a `activity_snapshot().by_task[tid]` 带 `timers`（复用同一次 `clock_waiters` 的 light 行）；
b `retire_refusal` 在四格全空时「先」逐条点名计时器（编号 / 种类 / 目的），不再说"读不到"；
c 反真空：没有 `timers` 的同一份读数（老形状）仍然说"读不到"，不许折成"没有挡路的"；
d 三态：`timers` 是空表（时钟读不成 / 确实没有）⇒ 仍走原来那一句。
"""

from __future__ import annotations

import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from agentflow import conductor as C  # noqa: E402
from agentflow import store as ST  # noqa: E402


def _reading(**kw):
    base = {"state": C.AGENT_STATE_STANDBY, "state_label": "待机",
            "state_reason": "它只挂着计时器", "waiters": [], "waiting_for": [],
            "busy_roots": [], "wait_any": {}}
    base.update(kw)
    return base


def test_b_a_standby_agent_with_only_timers_is_named_not_unreadable():
    got = C.retire_refusal(_reading(timers=[
        {"timer_id": "tm-000573", "kind": "lifeline", "purpose": "保活：等与你有关的东西",
         "to": "self", "park_state": ""}]))
    why = str(got["why"])
    assert "tm-000573" in why and "lifeline" in why, why
    assert "保活" in why, why
    assert "读不到它在等什么" not in why, why
    assert got["blocking"] and got["missing"], got


def test_c_without_timers_the_old_unreadable_wording_survives():
    got = C.retire_refusal(_reading())
    why = str(got["why"])
    assert "读不到它在等什么" in why, why
    assert got["blocking"] and got["missing"], got


def test_d_an_empty_timers_list_is_not_a_verdict_about_waiting():
    got = C.retire_refusal(_reading(timers=[]))
    assert "读不到它在等什么" in str(got["why"]), got["why"]


def test_a_activity_snapshot_carries_the_timers_cell(tmp_path, monkeypatch):
    st = ST.Store(tmp_path / "ws")
    st.init()
    c = C.Conductor(st)
    row = {"task_id": "t-000182", "role": "B", "kind": "", "status": "running",
           "action": "step", "parent_task_id": "", "instance": "B1",
           "error": "", "outcome": None}
    monkeypatch.setattr(c, "_tasks", lambda: [dict(row)])
    monkeypatch.setattr(C, "clock_waiters", lambda _root: {
        "checked": True, "count": 1, "reason": "", "rows": [{"id": "tm-000573"}],
        "wait_any_checked": True, "wait_any_by_task": {},
        "handoff_checked": True, "handoff_by_task": {},
        "stall_checked": True, "stall_by_task": {},
        "by_task": {"t-000182": [{"id": "tm-000573", "kind": "lifeline",
                                  "purpose": "保活：等与你有关的东西",
                                  "to": "self", "park_state": ""}]}})
    snap = c.activity_snapshot()
    cell = (snap.get("by_task") or {}).get("t-000182") or {}
    timers = cell.get("timers") or []
    assert [t["timer_id"] for t in timers] == ["tm-000573"], cell
    assert timers[0]["purpose"].startswith("保活"), timers


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
