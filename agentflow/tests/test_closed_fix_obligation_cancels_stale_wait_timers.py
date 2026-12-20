# -*- coding: utf-8 -*-
"""O7 根因回归：修复义务被旁路满足后，旧修复链的等待计时器要被取消。

现场（orientation-7）：t-000002（fix-defect@000005@7b0d5c97…，role=F，seen_by=t-000076）
在 15:33:13 因另一条路径出现干净「成立」而被 `reconcile_fixes` 收口；D t-000069 的
tm-000072（reason 写着板项 t-000002）与 tm-000077（wait_for=t-000076）仍 pending，
D/F 旧链一直跑到 17:05，又开了 F t-000188 / V t-000198。

修法：`Conductor.close_item_by_evidence` 把一条 `expects="work"` 的板项收口后，取消
与它相关的 pending 计时器：reason 点名该板项，或 wait_for 指向它的 seen_by 任务
（t-000076）及其子任务。取消后 wait_any 的 pending 为空，等的人会被唤醒重读盘面。
无关计时器不许被误伤。
"""
from __future__ import annotations

import pathlib

from agentflow import clock as CLK
from agentflow import obligations as OBL
from agentflow import conductor as CND
from agentflow.store import Store
from agentflow.tools.conductor_tools import conductor_for, reset_cache


def _agent(cond, tk, *, role: str, parent: str | None, key: str, instance: str = "X1") -> str:
    return str(CND.Conductor._write_new_row(cond, {
        "task_id": "", "role": role, "action": "", "called_by": "M",
        "parent_task_id": parent, "depth": 2 if parent else 1,
        "input_key": key, "status": "running", "outcome": None,
        "refusal_reason": None, "instance": instance, "detail": "夹具", "error": None,
        "started_at": "2026-12-20T15:32:00+08:00", "ended_at": None,
        "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
    }, note="probe:agent"))


def test_closed_fix_obligation_cancels_its_stale_waiters_but_not_other_timers(
        tmp_path: pathlib.Path) -> None:
    reset_cache()
    st = Store(tmp_path / "ws")
    st.init()
    cond = conductor_for(st)
    m = _agent(cond, CND.Conductor, role="M", parent=None, key="top:M:0", instance="M1")
    d = _agent(cond, CND.Conductor, role="D", parent=m, key="d:000005", instance="D1")
    f = _agent(cond, CND.Conductor, role="F", parent=d, key="f:000005", instance="F1")
    item = cond.open_item(
        kind="notice", role="F", expects="work", action="notice",
        summary="修 000005 记号混用", called_by="V", depth=1,
        input_key="fix-defect@000005@" + "a" * 64)
    state, why, changed = cond._set_item(item, state="seen", by_task_id=f, step=0)
    assert state == "seen" and changed, (state, why, changed)
    row = next(dict(r) for r in st.rows("tasks") if r.get("task_id") == item)
    assert row.get("seen_by") == f, row

    # D 的两条旧等待：一条 reason 点名义务，一条 wait_for 正是 seen_by 的 F 任务。
    t_reason = CLK.start_timer(str(st.root), task_id=d, role="D", after_sec=3600,
                               reason=f"修命题 000005 的第 1 步；板项 {item}（role=F）")
    t_wait = CLK.start_timer(str(st.root), task_id=d, role="D", wait_for=f,
                             reason="等 F1 交回 000005 改稿")
    t_other = CLK.start_timer(str(st.root), task_id=d, role="D", after_sec=3600,
                              reason="别的研究事项的例行检查")
    assert all(t.state == "pending" for t in (t_reason, t_wait, t_other))

    state, why = OBL._close_by_evidence(cond, item, close="completed",
                                           why="缺陷已修：更新的干净成立")
    assert state == "done" and not why, (state, why)
    by_id = {t.timer_id: t for t in CLK.book(str(st.root)).all()}
    assert by_id[t_reason.timer_id].state == "cancelled", by_id[t_reason.timer_id]
    assert by_id[t_wait.timer_id].state == "cancelled", by_id[t_wait.timer_id]
    assert by_id[t_other.timer_id].state == "pending", (
        "无关计时器被误伤", by_id[t_other.timer_id])
    # 旧修复链上正在干活的 F（seen_by）收到只停当前一轮的中断信号；D 不被整趟叫停。
    from agentflow import stopctl as SC
    sig = SC.read_interrupt(str(st.root), f)
    assert sig is not None, "旧 seen_by 的 F 没有被叫停 ⇒ 旧链仍可继续改旧稿"
    assert sig.get("task_id") == f or sig.get("target_task_id") == f, sig
    assert SC.read_interrupt(str(st.root), d) is None, "祖先 D 的整趟被误停（应只停 seen_by 的当前轮）"

    # 幂等：已 done 的项再收一次不报错、不再动别的计时器。
    state2, why2 = OBL._close_by_evidence(cond, item, close="completed", why="重复")
    assert state2 == "done" and not why2, (state2, why2)
    by_id2 = {t.timer_id: t for t in CLK.book(str(st.root)).all()}
    assert by_id2[t_other.timer_id].state == "pending", by_id2[t_other.timer_id]
