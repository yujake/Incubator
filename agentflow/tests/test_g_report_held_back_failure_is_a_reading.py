# -*- coding: utf-8 -*-
"""G 的承重上报失败不许把已提交的修订按失败上报（role-fghv #6）。

`report_held_back` 的契约是三态：判不出召唤者 / 消息通道不可用 / 写盘失败 ⇒
`sent=False` 且 `why` 带原因。改前 `_parent_inbox`（内部 `store.rows("tasks")`）与
`send_message` 都没有护栏：`revise` 在事务提交之后调用它，一抛异常就变成「修订失败」，
而盘上那一行已经改了。
"""
from __future__ import annotations

import pathlib

from agentflow import agent_loop as AL
from agentflow import schema as S
from agentflow.agent_g import hard_to_prove as HP
from agentflow.conductor import calling_as

from test_g_hard_to_prove_is_never_written_as_a_theorem import (
    _agent, _clean_claim, _cites, _main_claim, _store, _stored_claims, HARD_STMT,
)

SID = "session-role-fghv"


def _settled_row() -> dict:
    return {"index": 1, "kind": "定理", "statement_ids": ["000001"], "paths": []}


def test_parent_inbox_exception_returns_sent_false(tmp_path: pathlib.Path, monkeypatch) -> None:
    st = _store(tmp_path)

    def boom(store):
        raise RuntimeError("探针：召唤者读不出来")

    monkeypatch.setattr(HP, "_parent_inbox", boom)
    got = HP.report_held_back(st, {"readings": {"checked": True},
                                   "held_back": [_settled_row()]})
    assert got.get("checked") is False, got
    assert got.get("sent") is False, got
    assert "探针：召唤者读不出来" in str(got.get("why")), got


def test_send_exception_returns_sent_false(tmp_path: pathlib.Path, monkeypatch) -> None:
    st = _store(tmp_path)
    monkeypatch.setattr(HP, "_parent_inbox", lambda store: ("M", tmp_path, "", ""))

    def boom(*a, **kw):
        raise RuntimeError("探针：消息写不进去")

    monkeypatch.setattr(AL, "send_message", boom)
    got = HP.report_held_back(st, {"readings": {"checked": True},
                                   "held_back": [_settled_row()]})
    assert got.get("checked") is True, got
    assert got.get("sent") is False, got
    assert "消息通道发送失败" in str(got.get("why")), got
    assert "探针：消息写不进去" in str(got.get("why")), got


def test_revise_keeps_its_committed_row_when_the_report_cannot_find_a_parent(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """反真空（关键）：通知失败时 `revise` 仍返回、且修订已落库（不是「修订失败」）。"""
    st = _store(tmp_path)
    g = _agent(st)
    with calling_as(S.format_id(2), "G", parent_task_id=S.format_id(1), parent_role="M",
                    session_root=str(st.root), sid=SID):
        doc = g.build_document("paper", "先有一稿", claims=[_clean_claim(g)])

    def boom(store):
        raise RuntimeError("探针：召唤者读不出来")

    monkeypatch.setattr(HP, "_parent_inbox", boom)
    with calling_as(S.format_id(2), "G", parent_task_id=S.format_id(1), parent_role="M",
                    session_root=str(st.root), sid=SID):
        out = g.revise(str(doc["doc_id"]), new_claims=[_main_claim(g)], note="报告失败不改已提交结论")
    assert out.get("doc_id") == str(doc["doc_id"]), out
    assert out.get("review_rounds", 0) >= 1, out
    assert out.get("hard_to_prove", {}).get("report", {}).get("sent") is False, out
    assert "探针：召唤者读不出来" in str(
        out.get("hard_to_prove", {}).get("report", {}).get("why")), out
    claims = _stored_claims(st)
    assert [c for c in claims if _cites(c, HARD_STMT)] == [], claims
