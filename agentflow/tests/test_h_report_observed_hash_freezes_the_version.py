# -*- coding: utf-8 -*-
"""② `review.report` 接上 `observed_hash` ⇒ G11 从"永远 unknown"变成可判。

## 现场（`temp/audit-hvls/REPORT.md` §1.3 断点 B / §5①）

`review_report` 建 `GateContext` 时从不传 `observed_hash`，而 G11 的 pass 条件是
`observed_hash == revision_hash` ⇒ G11 真机 119/119 unknown，`gate_verdict` 里
有任何 unknown 就不是 `accepted` ⇒ 真机报告 0 次 accepted。`review.report` 这一路
因此只能把稿件判成「有毛病」，不能判成「成立」。

## 口径（不现算，不折叠三态）

`observed_hash` 是调用方的输入（上一轮报告里钉住的 `revision_hash`）。本文件钉：

| # | 判据 | 反真空 |
|---|---|---|
| a | 同一版再报（observed_hash == 本轮 revision_hash）⇒ G11 `pass` | 不传 `observed_hash` ⇒ 仍 `unknown`（不许拿本轮 hash 回填成通过） |
| b | 版本变了（observed_hash 是旧版）⇒ G11 `fail`，证据里点名两个 sha | 两 sha 少一个都不算"点名" |
| c | 工具面真的收这个参数（`review.report` 的 schema 里有它，不是绕过工具直调函数） | 不在 schema 里 ⇒ 模型传不进来（`additionalProperties: false`） |
"""

from __future__ import annotations

import pytest

from agentflow import claimanatomy as CA
from agentflow import schema as S
from agentflow.agent_h import AgentH
from agentflow.store import Store
from agentflow.tools import review_tools as RV

from conftest import write_paper

DOC = "0000"
TS = "2026-01-01T00:00:00+00:00"


def _seed(store: Store) -> str:
    write_paper(store)
    row = S.Document(
        doc_id=DOC, kind="paper", title="G11 observed_hash 探针稿", markdown_path=None,
        claims=[{
            "claim_id": "claim-1", "section": "主要结果", "text": "谱落在区间内。",
            "evidence_kind": "heuristic", "citations": ["lit:0000"],
            "is_negative": False, "negation_kind": None,
        }],
        status="draft", review_rounds=0, created_at=TS, updated_at=TS,
    ).to_dict()
    with store.tx("documents", actor="fixture", note="fixture") as tx:
        tx.upsert("documents", row)
    return CA.revision_hash(store.rows("documents")[0])


def _report(store: Store, **kw) -> dict:
    return RV.review_report(
        store, DOC, own_errors=[], workspace_root=store.root, actor="agent-H", **kw)


def _g11_row(markdown: str) -> str:
    """报告第 1 节那张表里的 G11 那一行（读的就是 H 交出去的那份 markdown）。"""
    for line in markdown.splitlines():
        if line.startswith("| G11 |"):
            return line
    raise AssertionError(f"报告里没有 G11 那一行：\n{markdown[:800]}")


# ============================================================ a 正控：同一版 ⇒ pass

def test_a_reporting_the_same_version_again_makes_g11_pass(store: Store):
    """同一版再报（observed_hash 就是这一版的 revision_hash）⇒ G11 pass。"""
    current = _seed(store)
    rep = _report(store, observed_hash=current)
    row = _g11_row(rep["markdown"])
    assert "`pass`" in row, (row, rep["markdown"][:1200])
    assert rep["observed_hash"] == current, rep
    assert rep["revision_hash"] == current, rep


# ============================================================ a 反真空：不传 ⇒ unknown

def test_a_anti_vacuum_without_observed_hash_g11_stays_unknown(store: Store):
    """反真空：不传 observed_hash ⇒ G11 仍 unknown（不许拿本轮 hash 回填成通过）。"""
    _seed(store)
    rep = _report(store)
    row = _g11_row(rep["markdown"])
    assert "`unknown`" in row, (row, rep["markdown"][:1200])
    assert rep["observed_hash"] == "", rep


# ============================================================ b 版本变了 ⇒ fail 且点名两 sha

def test_b_a_changed_version_fails_g11_and_names_both_shas(store: Store):
    """版本变了 ⇒ G11 fail；报告里必须同时出现旧 sha 与新 sha。"""
    old = _seed(store)
    with store.tx("documents", actor="fixture", note="改稿") as tx:
        live = tx.find("documents", doc_id=DOC)
        live["title"] = "G11 observed_hash 探针稿（改过）"
        tx.upsert("documents", live)
    new = CA.revision_hash(store.rows("documents")[0])
    assert new != old, (old, new)

    rep = _report(store, observed_hash=old)
    row = _g11_row(rep["markdown"])
    assert "`fail`" in row, (row, rep["markdown"][:1200])
    assert old in rep["markdown"], "报告里没点名旧 sha"
    assert new in rep["markdown"], "报告里没点名新 sha"
    assert old in row or old in rep["markdown"], rep["markdown"][:1500]
    assert "G11" in rep["failed_gates"], rep["failed_gates"]


# ============================================================ c 工具面真的收这个参数

def test_c_the_tool_schema_accepts_observed_hash(store: Store):
    """工具面（不是函数直调）也收 `observed_hash`：`additionalProperties: false` 下它必须在册。"""
    current = _seed(store)
    spec = AgentH(store).writers.get("review.report")
    assert spec is not None
    assert "observed_hash" in (spec.params.get("properties") or {}), spec.params
    res = AgentH(store).writers.call(
        "review.report", role="H", doc_id=DOC, own_errors=[], observed_hash=current)
    assert res.ok is True, res.error
    assert "`pass`" in _g11_row(str(res.data.get("markdown") or "")), res.data
