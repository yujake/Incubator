# -*- coding: utf-8 -*-
"""续跑/继承对“优化中”的处理（2026-12-22 业主口径）。

- 续跑（自愈 S6）：台账“优化中”的 token —— 对应 B 仍在名册（未销号）⇒ 把义务送回给那个 B
  （开 b-optimize-resume@ 板项定向到实例，状态仍优化中）；B 已销号/不在名册 ⇒ token 复位
  state=unoptimized，状态回未优化，允许重新接单。
- 继承：目标不携带“优化中”；inherit 落盘时把任何 polish token 的 state 写回 unoptimized。
"""
from __future__ import annotations

import json
import pathlib

import pytest

from _same_statement_stub import wire_for_secretary
from agentflow import conductor as CND
from agentflow import open_polish_read as OPR
from agentflow import schema as S
from agentflow.tools.conductor_tools import conductor_for
import test_optimization_scope_is_the_instances_own_batch as T


def _scene(tmp_path, monkeypatch):
    wire_for_secretary(monkeypatch)
    st = T._ws(tmp_path)
    T._seed_task(st, "t-000001", instance="B1")
    a = T._register(st, actor="agent-B-B1", body=T.BODY_A, prop=T.PROP)
    with CND.calling_as("t-000001", "B", instance="B1"):
        cp = T._b(st, actor="agent-B-B1").open_polish_copy(statement_id=a["sid"])
    assert cp.get("ok") is True, cp
    # 上一趟结束（任务行已 done），token 仍记 state=optimizing —— 续跑自愈要处理这一档。
    with st.tx("tasks", actor="fixture") as tx:
        row = tx.find("tasks", task_id="t-000001")
        row["status"] = "done"; row["outcome"] = "ok"
        row["detail"] = "fixture: 上一趟已结束"; row["ended_at"] = S.now_iso()
        tx.upsert("tasks", row)
    roster_dir = pathlib.Path(st.root) / "out" / "roster"
    roster_dir.mkdir(parents=True, exist_ok=True)
    (roster_dir / "t-000001.jsonl").write_text(json.dumps({
        "at": S.now_iso(), "first": True, "kind": "add", "name": "B1",
        "owner": "t-000001", "role": "B", "seq": 1, "task_id": "t-000001",
        "task_text": "优化", "brief": "B1"}, ensure_ascii=False) + "\n", encoding="utf-8")
    return st, a, cp


def _tokens(st):
    return OPR._polish_tokens(st).get("tokens") or []


def test_a_resume_returns_the_obligation_to_the_live_b_instance(tmp_path, monkeypatch):
    st, a, cp = _scene(tmp_path, monkeypatch)
    cond = conductor_for(st)
    calls: list[tuple[str, dict]] = []

    def _runner(recipient, **kw):
        calls.append((recipient, dict(kw)))
        return {"started": True}

    cond.resume_runner = _runner
    rec = OPR._reconcile_optimizing_on_startup(st, cond, root=str(st.root), apply=True)
    assert rec.get("checked") is True, rec
    assert len(rec.get("returned") or []) == 1, rec
    item = rec["returned"][0]["item_id"]
    row = next(dict(r) for r in st.rows("tasks") if r.get("task_id") == item)
    key = f"b-optimize-resume@{a['sid']}@{cp['manuscript_id']}"
    assert row.get("input_key") == key, row
    assert row.get("role") == "B" and row.get("expects") == "work", row
    assert str(row.get("instance") or "") == "B1", row
    assert row.get("parent_task_id") == "t-000001", row
    assert calls and calls[0][0] == "t-000001", calls
    assert rec["returned"][0].get("wake", {}).get("started") is True, rec["returned"][0]
    prog = OPR.polish_progress(st, statement_id=a["sid"])
    assert prog.get("state") == "optimizing", prog
    assert item in (prog.get("active_tasks") or []), prog
    from agentflow import closing as CL
    cand = next(r for r in CL.statements_optimization_candidates(st)["rows"]
                if r["stmt_id"] == a["sid"])
    assert cand["optimization_open"]["state"] == "optimizing", cand["optimization_open"]


def test_b_retired_b_resets_optimizing_to_unoptimized(tmp_path, monkeypatch):
    st, a, _cp = _scene(tmp_path, monkeypatch)
    cond = conductor_for(st)
    first = OPR._reconcile_optimizing_on_startup(st, cond, root=str(st.root), apply=True)
    assert len(first.get("returned") or []) == 1, first
    # B1 销号：写 retired 名单；再跑一次自愈 ⇒ 优化中复位为未优化。
    roster_dir = pathlib.Path(st.root) / "out" / "roster"
    (roster_dir / "t-000001-retired.jsonl").write_text(json.dumps({
        "at": S.now_iso(), "branch": "fixture", "name": "B1", "owner": "t-000001",
        "reason": "fixture: B1 销号", "role": "B", "seq": 2,
        "task_id": "t-000001"}, ensure_ascii=False) + "\n", encoding="utf-8")
    rec = OPR._reconcile_optimizing_on_startup(st, cond, root=str(st.root), apply=True)
    assert rec.get("checked") is True and rec.get("reset"), rec
    # B 销号后，旧续跑板项一并收成 expired，不许留在板上冒充待办。
    old_item = first["returned"][0]["item_id"]
    old_row = next(dict(r) for r in st.rows("tasks") if r.get("task_id") == old_item)
    assert old_row.get("item_state") == "done" and old_row.get("item_close") == "expired", old_row
    assert any(x.get("item_id") == old_item for x in (rec.get("expired_resume") or [])), rec
    toks = _tokens(st)
    assert all(t.get("state") == "unoptimized" for t in toks), toks
    prog = OPR.polish_progress(st, statement_id=a["sid"])
    assert prog.get("state") == "unoptimized" and prog.get("label") == "未优化", prog
    from agentflow import closing as CL
    cand = next(r for r in CL.statements_optimization_candidates(st)["rows"]
                if r["stmt_id"] == a["sid"])
    assert cand["optimization_open"]["state"] == "unoptimized", cand["optimization_open"]
    # 旧 resume 板项不再算“优化中”（B 已销号）
    assert prog.get("active_tasks") == [], prog


def test_c_inherit_resets_any_optimizing_token_to_unoptimized(tmp_path, monkeypatch):
    """inherit 落盘调用 _reset_inherited_optimization_state：继承不携带“优化中”。"""
    st, a, cp = _scene(tmp_path, monkeypatch)
    toks = _tokens(st)
    assert toks and toks[0].get("state") == "optimizing", toks
    res = OPR._reset_inherited_optimization_state(st)
    assert res.get("checked") is True and res.get("reset"), res
    toks = _tokens(st)
    assert all(t.get("state") == "unoptimized" for t in toks), toks
    prog = OPR.polish_progress(st, statement_id=a["sid"])
    assert prog.get("state") == "unoptimized", prog
    from agentflow import closing as CL
    cand = next(r for r in CL.statements_optimization_candidates(st)["rows"]
                if r["stmt_id"] == a["sid"])
    assert cand["optimization_open"]["state"] == "unoptimized", cand["optimization_open"]
    assert pathlib.Path(st.root, str(cp.get("path") or "")).is_file()


def test_d_resume_reset_handles_multiple_tokens_in_the_same_task(tmp_path, monkeypatch):
    """自愈 S6 复位：同一 task 多条 polish token 必须全部复位（不能后写覆盖前写）。"""
    wire_for_secretary(monkeypatch)
    st = T._ws(tmp_path)
    T._seed_task(st, "t-000001", instance="B1")
    a = T._register(st, actor="agent-B-B1", body=T.BODY_A, prop=T.PROP)
    with CND.calling_as("t-000001", "B", instance="B1"):
        cp = T._b(st, actor="agent-B-B1").open_polish_copy(statement_id=a["sid"])
    assert cp.get("ok") is True, cp
    # 同一 task 再挂一条 polish token（模拟一份稿多个副本/多源同 task）；无 roster ⇒ B 不在册。
    with st.tx("tasks", actor="fixture") as tx:
        row = tx.find("tasks", task_id="t-000001")
        arts = list(row.get("artifacts") or ())
        arts.append("mss:000099#kind=polish#source=stmt:000099#state=optimizing"
                    "#source_sign=none#path=manuscripts/B/b-proof-000099.md"
                    "#at=2026-12-22T18:54:10+08:00")
        row["artifacts"] = arts
        row["status"] = "done"; row["outcome"] = "ok"
        row["detail"] = "fixture: 承接 B 收工"; row["ended_at"] = S.now_iso()
        tx.upsert("tasks", row)
    cond = conductor_for(st)
    rec = OPR._reconcile_optimizing_on_startup(st, cond, root=str(st.root), apply=True)
    assert rec.get("checked") is True, rec
    assert len(rec.get("reset") or []) == 2, rec
    toks = _tokens(st)
    assert len(toks) == 2 and all(t.get("state") == "unoptimized" for t in toks), toks
    assert OPR.polish_progress(st, statement_id=a["sid"]).get("state") == "unoptimized"
