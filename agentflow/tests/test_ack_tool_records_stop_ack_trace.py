# -*- coding: utf-8 -*-
"""回归：conductor.ack（模型手动 ack）必须写 stop-acked / edge-ack 落痕（2026-12-21）。

现场：orientation-8 的 V1 用 conductor.ack 收掉停止通知 t-000045 / t-000171，板项变成
item_close=acked，但父行没有 stop-acked / edge-ack 落痕；note_edge_release 与销号级联
因此永远判“还没被确认”，7 个节点留在册，final 被结构完整性闸拒（exit 5）。
根因：自动读通知的 `_ack_stop_notice` 调了 note_stop_ack，而模型正路 `ack_items`
只把板项推到 done，不写边落痕；幂等重试 already_done 也不补。
"""
from __future__ import annotations

from typing import Any

import pytest

from agentflow import conductor as CO
from agentflow.store import Store

TS = "2026-12-21T12:00:00+08:00"


def _env(tmp_path) -> dict[str, Any]:
    root = tmp_path / "ws"
    root.mkdir(parents=True, exist_ok=True)
    st = Store(root)
    st.init()
    cond = CO.Conductor(st, policy=None, backend=CO.LocalBackend({}))
    top = cond.open_top_level_run("M", "顶趟")
    child = cond._write_new_row({
        "role": "V", "action": "run", "called_by": "M",
        "parent_task_id": top, "depth": 1,
        "input_key": "test:V:子", "status": "running", "outcome": None,
        "refusal_reason": None, "instance": "", "detail": "子", "error": None,
        "started_at": TS, "ended_at": None, "tokens": 0, "usd": 0.0,
        "artifacts": [], "inputs": [], "kind": "", "expects": "",
        "item_state": "", "item_close": "", "seen_by": "", "seen_step": None,
        "keep_alive": False,
    }, note="test:agent:V")
    got = cond.notify_children_of_stop(top, reason="user", by="M")
    assert got["checked"] is True and len(got["notified"]) == 1, got
    item = str(got["notified"][0]["item_id"])
    state, why = cond.mark_item_seen(item, by_task_id=child, step=1)
    assert (state, why) == ("seen", ""), (state, why)
    return {"root": root, "st": st, "cond": cond, "top": top,
            "child": child, "item": item}


def _row(st: Store, task_id: str) -> dict[str, Any]:
    return next(dict(r) for r in st.rows("tasks") if str(r.get("task_id")) == str(task_id))


def test_explicit_ack_writes_edge_trace_and_unblocks_release(tmp_path):
    env = _env(tmp_path)
    cond, st, top, child, item = env["cond"], env["st"], env["top"], env["child"], env["item"]

    out = cond.ack_items([item], close="acked", by_task_id=child, note="收悉")
    assert out["state"] == "acked", out
    assert _row(st, item)["item_close"] == "acked"

    traces = CO.edge_ack_trace_of(_row(st, top))
    assert len(traces) == 1, traces
    assert traces[0]["child"] == child and traces[0]["item"] == item, traces
    assert traces[0]["by"] == child and traces[0]["at"], traces
    assert any(str(x).startswith(f"{CO.Conductor._STOP_ACKED_PREFIX}{child}@")
               for x in (_row(st, top).get("inputs") or [])), _row(st, top).get("inputs")

    settled = CO.ack_obligation_state(_row(st, item), acked=True)
    assert settled["state"] == "settled" and settled["how"] == "acked", settled

    cond.finish(child, status="done", outcome="ok", detail="交差")
    mark, why = cond.note_edge_release(top, child_task_id=child)
    assert mark == f"edge-released:{child}#1" and why == "", (mark, why)
    rel = CO.edge_release_trace_of(_row(st, top))
    assert len(rel) == 1 and rel[0]["ack_by"] == child and rel[0]["acked_at"], rel
    assert rel[0]["settled_by"] == "acked", rel


def test_retry_on_already_done_repairs_a_legacy_missing_trace(tmp_path):
    env = _env(tmp_path)
    cond, st, top, child, item = env["cond"], env["st"], env["top"], env["child"], env["item"]

    # 模拟改前形态：板项 done/acked，但父行没有任何 stop-acked / edge-ack 落痕。
    state, _why, changed = cond._set_item(item, state="done", close="acked",
                                          by_task_id=child, note="旧 bug 只写 done")
    assert state == "done" and changed is True
    assert not CO.edge_ack_trace_of(_row(st, top))

    # 幂等重试 ack：already_done 也要把落痕补齐，否则销号级联永远过不去。
    out = cond.ack_items([item], close="acked", by_task_id=child, note="补 ack 落痕")
    assert out["state"] in ("acked", "partial"), out
    assert item in out["already_done"], out
    assert len(CO.edge_ack_trace_of(_row(st, top))) == 1, _row(st, top).get("inputs")

    cond.finish(child, status="done", outcome="ok", detail="交差")
    mark, why = cond.note_edge_release(top, child_task_id=child)
    assert mark == f"edge-released:{child}#1" and why == "", (mark, why)


def test_ordinary_notice_is_not_given_an_edge_trace(tmp_path):
    env = _env(tmp_path)
    cond, st = env["cond"], env["st"]
    row = {"task_id": "t-nope", "input_key": "notice@x", "parent_task_id": env["child"]}
    assert cond._record_stop_ack_for_item(row, {env["child"]: _row(st, env["child"])}) == ("", "")
    assert not CO.edge_ack_trace_of(_row(st, env["top"]))
