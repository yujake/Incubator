# -*- coding: utf-8 -*-
"""O7 t-000002 根因回归：M 不能直接召 F ⇒ 修复义务要经 D 派 F。

现场（O7 startup selfheal 14:42:18）：台账里有一条继承来的 fault（v-000020 @11:50，
000005#p1 数学错）→ `ensure_fix_defect` 开 `fix-defect@000005@…`（role=F）。同一秒
B 的 fix（t-000003）直接召到 B（M→B 有边，t-000004 `fix-awake` 行），F 的没有
`fix-awake` 行：`specs/m.py` 的边表里 M 没有 F 出边（`M→D→F`），`_wake_for_role`
直召 F 被拒后只落一个没人读的 wake=error/skipped；t2 从 14:42 挂到 15:28 用户插话。

修法：`_wake_for_role(role="F")` 直召被拒/跑不了时走 `_wake_fixer_via_dispatcher`：
无活 D 且执行侧能召 ⇒ 召一趟 D（同一个 fix-wake 键，幂等），正文带义务号与原修复正文；
有活 D ⇒ 给 D 开 message 通知。此测试打桩 `summon_begin`：F 返回 forbidden_edge 拒信，
D 写一行 running 台账并返回句柄；断言 wake 走 D、不落 F。
"""
from __future__ import annotations

import pathlib
from types import SimpleNamespace

from agentflow import conductor as CND
from agentflow import obligations as OBL
from agentflow.store import Store
from agentflow.tools.conductor_tools import conductor_for, reset_cache


def test_fix_wake_uses_d_when_m_has_no_f_edge(tmp_path: pathlib.Path) -> None:
    reset_cache()
    st = Store(tmp_path / "ws")
    st.init()
    cond = conductor_for(st)
    cond.backend = SimpleNamespace(loops={})  # 执行侧跑得动空动作召唤
    calls: list[str] = []

    def _summon_begin(role, action, payload, **kw):
        calls.append(str(role))
        if role == "F":
            return SimpleNamespace(refusal=SimpleNamespace(
                status="refused", refusal_reason="forbidden_edge",
                detail="M 没有到 F 的直接边"), task_id="")
        assert role == "D", role
        d_id = CND.Conductor._write_new_row(cond, {
            "task_id": "", "role": "D", "action": "", "called_by": "M",
            "parent_task_id": None, "depth": 1,
            "input_key": str(kw.get("input_key") or ""),
            "status": "running", "outcome": None, "refusal_reason": None,
            "instance": "D1", "detail": str((payload or {}).get("task") or "")[:200],
            "error": None, "started_at": "2026-12-20T14:42:18+08:00",
            "ended_at": None, "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
        }, note="probe:agent")
        return SimpleNamespace(refusal=None, task_id=d_id)

    cond.summon_begin = _summon_begin  # type: ignore[method-assign]
    cond.start_summon = lambda started: None  # type: ignore[method-assign]
    key = "fix-wake@000005@" + "a" * 64
    got = OBL._wake_for_role(store=st, conductor=cond, role="F",
                             key=key, text="修 000005 第 1 步记号混用", item_id="t-000002")
    assert calls == ["F", "D"], calls
    assert got.get("state") == "summoned_dispatch", got
    assert got.get("role") == "D" and got.get("via") == "dispatcher", got
    assert str(got.get("task_id") or ""), got
    rows = [dict(r) for r in st.rows("tasks")]
    d_rows = [r for r in rows if str(r.get("role") or "") == "D"]
    assert len(d_rows) == 1 and d_rows[0].get("task_id") == got.get("task_id"), d_rows
    assert str(d_rows[0].get("input_key") or "") == key, d_rows[0]
    text = str(d_rows[0].get("detail") or "")
    assert "t-000002" in text or "义务板项" in text, text
    assert not [r for r in rows if str(r.get("role") or "") == "F"], "竟召起了 F"
