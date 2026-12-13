# -*- coding: utf-8 -*-
"""判据（G5，2026-12-02）：`documents.status` 由事实推，不由模型填。

## 缺口（audit-gates G62 / 业主 `finish` 范例）

改前 `status` 是 H 在 `_set_doc_status` 里自己选一个值写下去的：模型说“通过”就
`accepted`、说“还在审”就 `in_review`。真机 paper-rewrite-2 因此出现“同一份论文两行
互相否定”。`finish` 的样板是：只读事实（`out/vsigns/`），系统算，状态落。

## 判据

（a）有未关闭的 error finding ⇒ 推 `in_review`；即使写口被传 `target="accepted"`
      也不许落 accepted（反真空：改回“模型填什么写什么” ⇒ 本测试红）。
（b）当前正文版本有签名且没有未关闭 error ⇒ 推 `accepted`。
（c）被明确放弃 ⇒ `state=abandoned`、落盘 `unresolved_review`（产品词表里“放弃、交人复核”
      的那一档；不新造 `abandoned` 列）。
（d）盘上旧状态与事实不符 ⇒ `closing` 读数逐份点名，并进 M 的收工摘要（告知）。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from agentflow import closing as CL
from agentflow import docstatus as DS
from agentflow import signatures as SIG
from agentflow.agent_h import AgentH
from agentflow.store import Store
from agentflow.tools import review_tools as RV

from conftest import add_concept, add_literature, add_relation, sync_counters, write_paper

TS = "2026-01-01T00:00:00+00:00"
DISCLAIMER = "数值交叉验证，不构成证明"


def _store(tmp_path: Path) -> Store:
    st = Store(tmp_path)
    st.init()
    write_paper(st, "\n".join([
        r"\documentclass{article}",
        r"\begin{document}",
        "谱落在区间内。",
        r"\end{document}",
        "",
    ]))
    add_literature(st, "0000", title="某文献", path=None, processed=True, sync=False)
    add_concept(st, "0000", "谱", definition="d", sync=False)
    add_concept(st, "0001", "区间", definition="d", sync=False)
    add_relation(st, "0000", ["0000", "0001"], "0000", quote="q",
                 quote_verified=True, sync=False)
    sync_counters(st)
    return st


def _claim() -> dict:
    return {"claim_id": "c1", "text": "谱落在区间内。",
            "section": "主要结果",
            "citations": ["rel:0000", "lit:0000"], "evidence_kind": "cross_check",
            "disclaimer": DISCLAIMER, "is_negative": False, "negation_kind": None}


def _doc(st: Store, *, status: str = "draft") -> dict:
    row: dict[str, Any] = {"doc_id": "0000", "kind": "paper", "title": "稿",
                           "sections": [], "claims": [_claim()], "open_problems": [],
                           "status": status, "created_at": TS, "updated_at": TS}
    row["content_sha256"] = SIG.content_sha256_of(row)
    with st.tx("documents", actor="fixture") as tx:
        tx.upsert("documents", row)
    return row


def _doc_now(st: Store) -> dict:
    return next(dict(r) for r in st.rows("documents") if str(r.get("doc_id")) == "0000")


def _open_error(st: Store) -> None:
    with st.tx("review_findings", actor="fixture") as tx:
        tx.upsert("review_findings", {
            "finding_id": "000000", "doc_id": "0000", "status": "open",
            "level": "error", "kind": "unsupported_claim", "target": "claim-1",
            "evidence": "citations=[]", "message": "夹具：一条 open error",
            "round": 1})


def test_a_open_error_findings_make_in_review_even_if_the_writer_says_accepted(
        tmp_path: Path) -> None:
    """（a）有 open error ⇒ in_review；直接传 target=accepted 也不许落 accepted。"""
    st = _store(tmp_path)
    _doc(st)
    res = AgentH(st).review("0000", dependencies=[])
    assert res["status"] == "accepted", res           # 前提：先有一份签齐的 accepted
    _open_error(st)
    got = DS.derive_document_status(st, "0000")
    assert got["checked"] is True, got
    assert got["status"] == "in_review", got
    assert got["state"] == "open_findings", got
    assert got["facts"]["open_errors"] == 1, got["facts"]
    # 反真空：写口被明确传 target="accepted"（旧形态会照抄），事实必须赢。
    ok, err, now, basis = RV._set_doc_status(
        st, "0000", "accepted", actor="agent-H",
        review_checked=False, review_reason="夹具：这一轮没判裁决")
    assert ok and err is None, (ok, err)
    assert now == "in_review", (now, basis)
    assert _doc_now(st)["status"] == "in_review", "写口把模型自填的 accepted 落了盘"
    # 事实恢复（finding 关掉）⇒ 推回 accepted（签还在）
    with st.tx("review_findings", actor="fixture") as tx:
        row = dict(next(r for r in st.rows("review_findings")
                        if str(r.get("finding_id")) == "000000"))
        row["status"] = "fixed"
        tx.upsert("review_findings", row)
    assert DS.derive_document_status(st, "0000")["status"] == "accepted"


def test_b_signed_and_clean_is_accepted(tmp_path: Path) -> None:
    """（b）签齐（当前正文版本）+ 没有 open error ⇒ accepted。"""
    st = _store(tmp_path)
    _doc(st)
    res = AgentH(st).review("0000", dependencies=[])
    assert res["status"] == "accepted", res
    got = DS.derive_document_status(st, "0000")
    assert got["status"] == "accepted", got
    assert got["state"] == "signed", got
    assert got["facts"]["signed"] is True and got["facts"]["signed_checked"] is True


def test_c_abandoned_is_unresolved_review(tmp_path: Path) -> None:
    """（c）被明确放弃 ⇒ state=abandoned / 落盘 unresolved_review（不新造列）。"""
    st = _store(tmp_path)
    _doc(st)
    ok, err, now, basis = RV._set_doc_status(
        st, "0000", "unresolved_review", actor="agent-H",
        review_checked=False, review_reason="夹具：H 停手",
        abandon_reason="H 显式收尾：交人复核")
    assert ok and err is None, (ok, err)
    assert now == "unresolved_review", (now, basis)
    got = DS.derive_document_status(st, "0000")
    assert got["state"] == "abandoned", got
    assert got["status"] == "unresolved_review", got
    assert "abandoned" not in DS.STATES or "unresolved_review" in got["status"], got
    row = _doc_now(st)
    assert row.get(DS.ABANDONED_AT) and row.get(DS.ABANDONED_REASON), row


def test_d_the_reading_and_the_closing_summary_report_the_mismatch(
        tmp_path: Path) -> None:
    """（d）盘上 accepted 而无签 ⇒ 读数点名 + 收工摘要带一句（告知受影响的人）。"""
    st = _store(tmp_path)
    _doc(st, status="accepted")       # 旧盘形态：accepted 但没有签名
    read = CL.document_status_reading(st)
    assert read["checked"] is True, read
    assert [x["doc_id"] for x in read["changed"]] == ["0000"], read
    assert read["changed"][0]["stored"] == "accepted", read["changed"]
    assert read["changed"][0]["derived"] == "in_review", read["changed"]
    rep = CL.check_closing(st, project_dir=str(tmp_path))
    got = rep.readings.get("document_status") or {}
    assert got.get("checked") is True and got.get("changed"), got
    summary = rep.summary()
    assert "稿件状态与事实不符" in summary, summary
