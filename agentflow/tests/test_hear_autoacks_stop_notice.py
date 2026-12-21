# -*- coding: utf-8 -*-
"""回归：step-tail（`_hear`）读到停止通知也要自动 ack 并写边落痕（2026-12-21）。

现场：V1（t-000035）第 9 步通过 `_hear` 的「新消息」读到 t-000045，只被标 seen；
这一趟随即 stop_file 结束，于是通知停在 seen，后来由另一个 V 用 conductor.ack
关掉，留下「item_close=acked 而父行无痕」。本判据钉 `_hear` 与 mailbox 同一规则：
停止通知读到即 `_ack_stop_notice`，父行出现 stop-acked / edge-ack，note_edge_release 可过。
"""
from __future__ import annotations

from types import SimpleNamespace

from agentflow import conductor as CO

from test_tracefix_landed_traces import _edge_env, _loop, _row


def test_step_tail_stop_notice_is_auto_acked_and_released(tmp_path):
    env = _edge_env(tmp_path)
    cond, top, child, item = env["cond"], env["top"], env["child"], env["item"]
    loop = _loop(env["root"], cond, task_id=child, parent=top)
    run = SimpleNamespace(notes=[], mailbox_items=[], mailbox_msgs=[])
    heard = loop._hear(step=1, run=run)
    assert heard, "板项应被渲染进 step-tail 的新消息"
    assert any("停止通知" in x for x in run.notes), (heard, run.notes)

    traces = CO.edge_ack_trace_of(_row(env["st"], top))
    assert len(traces) == 1, traces
    assert traces[0]["child"] == child and traces[0]["item"] == item, traces
    assert any(str(x).startswith(f"{CO.Conductor._STOP_ACKED_PREFIX}{child}@")
               for x in (_row(env["st"], top).get("inputs") or [])), _row(env["st"], top).get("inputs")

    cond.finish(child, status="done", outcome="ok", detail="交差")
    mark, why = cond.note_edge_release(top, child_task_id=child)
    assert mark == f"edge-released:{child}#1" and why == "", (mark, why)
