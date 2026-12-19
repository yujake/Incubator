# -*- coding: utf-8 -*-
"""继承概念按命题同一把审核尺：审过的才带走；未签的只在依赖面里保留并挂补证。"""
from __future__ import annotations

import pathlib
import sys

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import inherit_filter as F  # noqa: E402
from inherit_signs import make_concept_row, make_signed_row  # noqa: E402


def test_unsigned_concepts_only_inherit_when_they_are_needed_by_kept_propositions(tmp_path):
    root = tmp_path / "src"
    root.mkdir()
    good = make_concept_row("000001", label="好概念", reviewed=True)
    unrelated = make_concept_row("000002", label="无关未签概念", reviewed=False)
    dep_needed = make_concept_row("000003", label="依赖面概念甲", reviewed=False)
    derived_needed = make_concept_row("000004", label="derived_from 概念乙", reviewed=False)
    unsigned_proof = make_concept_row("000006", label="自报审过但证明未签", reviewed=True)
    unsigned_proof["proof_text"] = "这段良定义证明没有 V 签，也没有 manuscript 载体。"
    theorem = make_signed_row(root, stmt_id="000005", ms_id="000005",
                              kind="theorem", label="依赖它们的定理")
    theorem["derived_from"] = ["000004"]
    rows = [good, unrelated, dep_needed, derived_needed, theorem, unsigned_proof]
    tables = {
        "statements": rows,
        "dependencies": [
            {"dep_id": "000000", "used_by": "stmt:000005",
             "source_stmt_id": "000003", "kind": "definition"},
            {"dep_id": "000001", "used_by": "doc:000003", "source_stmt_id": None,
             "kind": "theorem"},
        ],
    }
    tri = F.statement_triage(root, rows, tables=tables)
    assert tri["checked"], tri["problems"]
    kept = set(tri["kept"])
    assert {"000001", "000003", "000004", "000005"} <= kept, kept
    assert "000002" not in kept, kept
    assert tri["by_reason"][F.KEPT_NON_PROPOSITION] == 1, tri["by_reason"]
    assert tri["by_reason"][F.KEPT_DEPENDENCY_CONCEPT] == 2, tri["by_reason"]
    assert tri["by_reason"][F.REJECT_CONCEPT_UNREVIEWED] == 1, tri["by_reason"]
    assert tri["by_reason"][F.REJECT_CONCEPT_PROOF_UNSIGNED] == 1, tri["by_reason"]
    need = {x["stmt_id"]: x for x in tri["needs_proof"]}
    assert set(need) == {"000003", "000004"}, need
    assert "dependencies.dep_id=000000" in need["000003"]["via"], need["000003"]
    assert "statements[000005].derived_from" in need["000004"]["via"], need["000004"]
    rej = next(x for x in tri["rejected"] if x["stmt_id"] == "000002")
    assert rej["reason"] == F.REJECT_CONCEPT_UNREVIEWED, rej
    rej_proof = next(x for x in tri["rejected"] if x["stmt_id"] == "000006")
    assert rej_proof["reason"] == F.REJECT_CONCEPT_PROOF_UNSIGNED, rej_proof

    filtered = F.filter_tables(tables, tri, root=root)
    assert len(filtered["tables"]["statements"]) == 4, filtered["tables"]["statements"]
    assert len(filtered["tables"]["dependencies"]) == 1, filtered["tables"]["dependencies"]
    assert [x["dep_id"] for x in filtered["tables"]["dependencies"]] == ["000000"]
    dropped = filtered["readings"]["dependencies"]["dropped"]
    assert dropped[0]["dep_id"] == "000001", dropped
    assert dropped[0]["reason"] == "consumer_not_a_statement", dropped
    assert tri["invariant"]["ok"] is True, tri["invariant"]


def test_self_reported_reviewed_but_unsigned_dependency_concept_is_kept_for_proof(tmp_path):
    """reviewed=true 但证明未签的概念若在依赖面 ⇒ 必须继承并挂 needs_proof（2026-12-20）。"""
    root = tmp_path / "src"
    root.mkdir()
    bad = make_concept_row("000007", label="自报审过但证明未签的依赖概念", reviewed=True)
    bad["proof_text"] = "这段良定义证明没有 V 签，也没有 manuscript 载体。"
    theorem = make_signed_row(root, stmt_id="000008", ms_id="000008",
                              kind="theorem", label="依赖它的定理")
    rows = [bad, theorem]
    tables = {"statements": rows,
              "dependencies": [{"dep_id": "000000", "used_by": "stmt:000008",
                                "source_stmt_id": "000007", "kind": "definition"}]}
    tri = F.statement_triage(root, rows, tables=tables)
    assert tri["checked"], tri["problems"]
    assert {"000007", "000008"} <= set(tri["kept"]), tri["kept"]
    assert tri["by_reason"][F.KEPT_DEPENDENCY_CONCEPT] == 1, tri["by_reason"]
    assert tri["by_reason"][F.REJECT_CONCEPT_PROOF_UNSIGNED] == 0, tri["by_reason"]
    need = {x["stmt_id"]: x for x in tri["needs_proof"]}
    assert "000007" in need and "dependencies.dep_id=000000" in need["000007"]["via"], need
    filtered = F.filter_tables(tables, tri, root=root)
    assert {r["stmt_id"] for r in filtered["tables"]["statements"]} == {"000007", "000008"}
