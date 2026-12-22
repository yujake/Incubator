# -*- coding: utf-8 -*-
"""B 子任务收工/被停后，已有优化副本不得被自动二阶段再开第二份（triangle 真机根因）。

2026-12-22 triangle：t-000015（B）开过 20 份 concept 优化副本后任务结束，polish_progress 回到
unoptimized；t-000011 的 own.run_once 里 stage_two 把“已有副本”当“还没开”，又开 000063..000082
并把 statements 改指新空白副本。判据钉住：
- 有副本（optimization_open.found）⇒ 批量不新开（skipped_open）；
- stage_two 不再把它算 debt/blank 待开，而是 opened；
- 直接点名 open_polish_copy 看到既有副本 ⇒ 复用既有副本，不发新号；
- 反真空：没有副本的源仍自动开 1 份。
"""
from __future__ import annotations

import pathlib

import pytest

from _same_statement_stub import wire_for_secretary
from agentflow import closing as CL
from agentflow import conductor as CND
from agentflow import open_polish_read as OPR
from agentflow import schema as S
import test_optimization_scope_is_the_instances_own_batch as T


@pytest.fixture(autouse=True)
def _auto_required_for_this_file(monkeypatch):
    """本文件测「有副本后的幂等」；真签自产稿的免自动另见 targeted_policy 文件。"""
    monkeypatch.setattr(CL, "_optimization_auto_required", lambda *a, **k: True)


def _open_and_end_owner(tmp_path, monkeypatch):
    wire_for_secretary(monkeypatch)
    st = T._ws(tmp_path)
    T._seed_task(st, "t-000001", instance="B1")
    a = T._register(st, actor="agent-B-B1", body=T.BODY_A, prop=T.PROP)
    with CND.calling_as("t-000001", "B", instance="B1"):
        cp = T._b(st, actor="agent-B-B1").open_polish_copy(statement_id=a["sid"])
    assert cp.get("ok") is True, cp
    # 承接 B 的任务结束（真机 t-000015 的 19:19:40）：state 由优化中读回未优化。
    with st.tx("tasks", actor="fixture") as tx:
        row = tx.find("tasks", task_id="t-000001")
        row["status"] = "done"; row["outcome"] = "ok"
        row["detail"] = "fixture: 承接 B 已收工"; row["ended_at"] = S.now_iso()
        tx.upsert("tasks", row)
    return st, a, cp


def _tokens(st):
    return OPR._polish_tokens(st).get("tokens") or []


def test_a_owner_ended_existing_copy_is_not_reopened_by_batch_or_stage_two(tmp_path, monkeypatch):
    st, a, cp = _open_and_end_owner(tmp_path, monkeypatch)
    b = T._b(st, actor="agent-B-B1")
    assert OPR.polish_progress(st, statement_id=a["sid"]).get("state") == "unoptimized"

    got = b.open_optimization_drafts()
    assert got.get("checked") is True, got
    assert got.get("opened") == [], got.get("opened")
    skipped = {str(x.get("stmt_id")): x for x in (got.get("skipped_open") or [])}
    assert a["sid"] in skipped, got
    assert cp["manuscript_id"] in skipped[a["sid"]].get("copies", []), skipped[a["sid"]]

    with CND.calling_as("t-000001", "B", instance="B1"):
        sd = b._stage_two_self_drive()
    assert sd.get("checked") is True, sd
    rows = {str(x.get("stmt_id")): x for x in (sd.get("unwashed") or [])}
    assert rows.get(a["sid"], {}).get("opened") is True, sd
    assert [x.get("stmt_id") for x in (sd.get("debt") or [])] == [], sd.get("debt")
    assert len(_tokens(st)) == 1, _tokens(st)
    # 旧副本仍在盘、没有被新号顶替
    assert (pathlib.Path(st.root) / str(cp["path"])).is_file()
    assert [p.name for p in (pathlib.Path(st.root) / "manuscripts" / "B").glob("b-proof-*.md")] == [
        pathlib.Path(str(cp["path"])).name]


def test_b_direct_named_optimization_reuses_the_existing_copy(tmp_path, monkeypatch):
    st, a, cp = _open_and_end_owner(tmp_path, monkeypatch)
    b = T._b(st, actor="agent-B-B1")
    with CND.calling_as("t-000001", "B", instance="B1"):
        again = b.open_polish_copy(statement_id=a["sid"])
    assert again.get("ok") is True and again.get("existing") is True, again
    assert again.get("manuscript_id") == cp["manuscript_id"], again
    assert again.get("path") == cp["path"], again
    assert len(_tokens(st)) == 1, _tokens(st)
    # 即使 token 被续跑/继承复位成 unoptimized，仍继续既有副本，不再开新号
    res = OPR._reset_inherited_optimization_state(st)
    assert res.get("checked") is True, res
    with CND.calling_as("t-000001", "B", instance="B1"):
        again2 = b.open_polish_copy(statement_id=a["sid"])
    assert again2.get("ok") is True and again2.get("existing") is True, again2
    assert len(_tokens(st)) == 1, _tokens(st)


def test_c_no_existing_copy_still_auto_opens_one(tmp_path, monkeypatch):
    """反真空：没有副本的源，自动二阶段照旧开 1 份（不是一刀切禁止开稿）。"""
    wire_for_secretary(monkeypatch)
    st = T._ws(tmp_path)
    T._seed_task(st, "t-000001", instance="B1")
    a = T._register(st, actor="agent-B-B1", body=T.BODY_A, prop=T.PROP)
    b = T._b(st, actor="agent-B-B1")
    with CND.calling_as("t-000001", "B", instance="B1"):
        got = b.open_optimization_drafts()
    assert got.get("checked") is True, got
    assert len(got.get("opened") or []) == 1, got
    assert (got["opened"][0].get("stmt_id")) == a["sid"], got["opened"]
    assert len(_tokens(st)) == 1, _tokens(st)
