# -*- coding: utf-8 -*-
"""O7 t-000189 根因回归：无主稿通知按角色地址，不挂在顶趟 M 名下。

`_open_orphan_obligation` 旧实现把 `parent_task_id` 设成唯一活 M 顶趟（t-000001）。
而 `Conductor._item_authority` 明确：顶趟行名下的项只许人处置，M 不能撤自己名下的项
（两个顶趟之间不是父子/代理关系）。于是无主稿通知一旦没被同族实例 adopt，就永远
pending、M 无权 void（O7 closing 时只剩 t-000189）。无主稿通知是"等同族接手"的
待派通知，应挂空父、按角色地址，让同族实例读得到，也让 M 能在明确不再需要时
按三档证据撤销。
"""
from __future__ import annotations

import pathlib

from agentflow import manuscripthandover as MH
from agentflow.conductor import Conductor
from agentflow.store import Store
from agentflow.tools.conductor_tools import conductor_for


def _top_m(cond, tk: Conductor) -> str:
    tid = Conductor._write_new_row(cond, {
        "task_id": "", "role": "M", "action": "run", "called_by": "user",
        "parent_task_id": None, "depth": 1, "input_key": "top:M:0",
        "status": "running", "outcome": None, "refusal_reason": None,
        "instance": "M1", "detail": "夹具顶趟", "error": None,
        "started_at": "2026-12-20T14:42:00+08:00", "ended_at": None,
        "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
    }, note="probe:agent")
    return str(tid)


def test_orphan_notice_has_no_top_parent_and_top_m_can_void_it(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    st = Store(tmp_path / "ws")
    st.init()
    cond = conductor_for(st)
    top = _top_m(cond, Conductor)
    monkeypatch.setattr(MH, "_unique_live_top", lambda store: {"task_id": top})
    rel = "manuscripts/F/f-proof-000017.md"
    (pathlib.Path(st.root) / rel).parent.mkdir(parents=True, exist_ok=True)
    (pathlib.Path(st.root) / rel).write_text("# 手稿\n\n## 命题\n\nP\n\n## 证明\n\n1. P。\n",
                                            encoding="utf-8")
    got = MH._open_orphan_obligation(
        cond, store=st, rel=rel, family="f-proof",
        prev={"owner": "agent-F-F1", "instance_code": "t-000076", "task_id": "t-000076"},
        reason="没有同族的活实例")
    item = str(got.get("item_id") or "")
    assert item, got
    row = next(dict(r) for r in st.rows("tasks") if r.get("task_id") == item)
    assert row.get("role") == "F" and row.get("expects") == "work", row
    assert not str(row.get("parent_task_id") or ""), (
        "无主稿通知仍挂在顶趟 M 名下 ⇒ M 按 _item_authority 无权撤它，会永远 pending", row)
    assert not str(row.get("instance") or ""), row

    # 明确不再需要时的合法出口：M 按三档证据 void，不再被"顶趟项"挡死。
    voided = cond.void_items(
        [item], by_task_id=top, revoke=True,
        why="[不再需要] withdrawn=manuscript-orphan@manuscripts/F/f-proof-000017.md :: "
            "同族实例已接手并收工；旧稿已废弃，不再需要接手")
    assert item in (voided.get("voided") or []), voided
    row2 = next(dict(r) for r in st.rows("tasks") if r.get("task_id") == item)
    assert str(row2.get("item_state") or "") == "done", row2
    assert str(row2.get("item_close") or "") == "expired", row2
