# -*- coding: utf-8 -*-
"""③ 手工复核按去重键认：`(kind, target)` 是身份，`message` 只作读数。

## 现场（`temp/audit-hvls/REPORT.md` §5⑥，只读审计）

手工判词离场只有一条路：`record_finding` 的 `evidence` 以 `复核 fixed：` /
`复核 wontfix：` 开头。旧判据要求 H 逐字重打同一条 message（去重键含 message），
于是措辞一改就认不出：真机 69 次复核失败里有 45 次是"同一处只有一条手工判词、只是
措辞被改写"，另有 13 次是同一 `(kind, target)` 下有多条判词。

## 口径（`_recheck_target`）

依次认：逐字 message → message 点名 finding 号 → 同 `(kind, target)` 唯一 → 多条时按
要点相似度（要求最像的足够像且明显甩开第二名，否则受控拒绝）。换 target ⇒ 不认：
那是另一处，不是这一条。

本文件钉三件事：

| # | 判据 | 反真空 |
|---|---|---|
| a | 措辞完全不同、同一 `(kind, target)` ⇒ 认（fixed），原 message 一个字不改 | — |
| b | 换 target ⇒ 不认（受控拒绝，不写库） | — |
| c | 同 `(kind, target)` 多条：message 点名 finding 号 ⇒ 只关那一条；点不准 ⇒ 拒绝而不是乱关 |
"""

from __future__ import annotations

import pytest

from agentflow import schema as S
from agentflow.store import Store
from agentflow.tools import review_tools as RV

from conftest import TS, write_paper

DOC = "0000"


def _seed(store: Store) -> None:
    write_paper(store)
    row = S.Document(
        doc_id=DOC, kind="paper", title="复核去重键探针稿", markdown_path=None,
        claims=[{
            "claim_id": "claim-1", "section": "主要结果", "text": "谱落在区间内。",
            "evidence_kind": "heuristic", "citations": ["lit:0000"],
            "is_negative": False, "negation_kind": None,
        }],
        status="draft", review_rounds=0, created_at=TS, updated_at=TS,
    ).to_dict()
    with store.tx("documents", actor="fixture", note="fixture") as tx:
        tx.upsert("documents", row)


def _record(store: Store, *, target: str = "claim-1", message: str,
            evidence: str | None = None, kind: str = "overclaim") -> dict:
    return RV.record_finding(
        store, doc_id=DOC, kind=kind, target=target, message=message,
        evidence=evidence or f"正文逐字：'{message}'（夹具）", round_no=1,
        verbatim_quote="谱落在区间内",
    )


def _row(store: Store, finding_id: str) -> dict:
    return next(dict(r) for r in store.rows("review_findings")
                if str(r["finding_id"]) == finding_id)


# ============================================================ a 措辞不同也认

def test_a_a_reworded_recheck_closes_the_same_kind_and_target(store: Store):
    """同一 `(kind, target)`、message 整句重写 ⇒ 认（fixed），原 message 不被改写。"""
    _seed(store)
    original = _record(store, message="这句把交叉验证说成了证明（第 10 行）")
    out = RV.record_finding(
        store, doc_id=DOC, kind="overclaim", target="claim-1",
        message="复核：第 10 行已改成 numerically supported，不再声称已证明",
        evidence=f"{RV.RECHECK_FIXED_PREFIX}第 10 行已改成 'numerically supported'",
        round_no=2,
    )
    assert out["created"] is False and out["status"] == "fixed", out
    assert out["finding_id"] == original["finding_id"], out
    assert out["matched_by"] == "kind+target", out
    row = _row(store, original["finding_id"])
    # message 只作读数：台账上仍是当初那条判词的原话
    assert row["message"] == "这句把交叉验证说成了证明（第 10 行）", row
    assert RV.MANUAL_RECHECK_MARK in row["resolution_note"], row["resolution_note"]


# ============================================================ b 换 target 不认

def test_b_changing_the_target_is_not_the_same_finding(store: Store):
    """反真空：换 target ⇒ 不认（受控拒绝），也不许新落一条发现。"""
    _seed(store)
    original = _record(store, target="claim-1", message="claim-1 这句太满")
    with pytest.raises(ValueError, match="不存在"):
        RV.record_finding(
            store, doc_id=DOC, kind="overclaim", target="claim-2",
            message="复核：claim-1 那句已经改小",
            evidence=f"{RV.RECHECK_FIXED_PREFIX}第 10 行已改",
            round_no=2,
        )
    rows = [dict(r) for r in store.rows("review_findings")]
    assert len(rows) == 1, rows
    assert _row(store, original["finding_id"])["status"] == "open", rows


# ============================================================ c 多条候选：点名 + 拒绝

def test_c_two_candidates_on_one_target_are_told_apart_by_the_named_finding_id(
    store: Store,
):
    """同 target 两条手工判词：message 点名 finding 号 ⇒ 只关那一条。"""
    _seed(store)
    first = _record(store, target="claim-1", message="第一条：把交叉验证说成证明")
    second = _record(store, target="claim-1", message="第二条：数值例被写成一般性结论")
    out = RV.record_finding(
        store, doc_id=DOC, kind="overclaim", target="claim-1",
        message=f"复核 {first['finding_id']}：那条已改，措辞见正文",
        evidence=f"{RV.RECHECK_FIXED_PREFIX}第一条已改",
        round_no=2,
    )
    assert out["finding_id"] == first["finding_id"], out
    assert out["matched_by"] == "finding_id_in_message", out
    assert _row(store, first["finding_id"])["status"] == "fixed"
    assert _row(store, second["finding_id"])["status"] == "open"


def test_c_an_ambiguous_recheck_refuses_instead_of_closing_the_wrong_one(
    store: Store,
):
    """同 target 两条、message 对不上任何一条 ⇒ 受控拒绝（认错比不认更坏）。"""
    _seed(store)
    first = _record(store, target="claim-1", message="第一条：把交叉验证说成证明")
    second = _record(store, target="claim-1", message="第二条：数值例被写成一般性结论")
    with pytest.raises(ValueError, match="要点判不准"):
        RV.record_finding(
            store, doc_id=DOC, kind="overclaim", target="claim-1",
            message="复核：都改好了",
            evidence=f"{RV.RECHECK_FIXED_PREFIX}改好了",
            round_no=2,
        )
    assert _row(store, first["finding_id"])["status"] == "open"
    assert _row(store, second["finding_id"])["status"] == "open"
