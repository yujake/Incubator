# -*- coding: utf-8 -*-
"""判据：证明里实际引用的台账定义，必须在论文对应表里有 definition 行（O7 G 成文取证后）。

O7 现场：G 的 12 行 MAPPING 全是 theorem/lemma；正文 sec:def 全是手写散文，没有
`definition` 环境。台账 4 条 concept 里，000006/7/8 从未被任何在册证明引用；
000004 K3-factor 被现行 B 稿 b-proof-000066（表里 stmt:000027#p2 的证明）引用，
但它是 abandoned（p23 有毛病）且 G 没写定义行。旧写口只核"定理类环境↔行"，定义
写成散文就没有缺口，mapping 报 pass。

这里钉两件事：
1. `definitioncoverage.coverage`：被证明引用的概念未映射 ⇒ `uncovered`；active 但
   既未用也未映射 ⇒ `unused_active`；active 未用的读数必须点名；补 definition 行后
   `uncovered` 清空，status=abandoned 的进 `abandoned_mapped`。
2. `papermapping.write_package`：有 uncovered 时在任何字节落盘前抛
   `DefinitionCoverageError`（G 的 doc.write_mapping 用 OSError 通道把它变成受控 fail）。
"""
from __future__ import annotations

import pathlib

import pytest

from agentflow import definitioncoverage as DC
from agentflow import papermapping as PM
from agentflow.store import Store

from conftest import seed_statement_row

SID = "000027"
CID = "000004"
UNUSED = "000006"


def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    seed_statement_row(st, stmt_id=CID, kind="concept", label="K3-factor", statement_full="K3-factor 定义。",
                       proof_text="", status="abandoned",
                       quote_reason="abandoned@2026-12-20T16:48:54+08:00@夹具：p23 有毛病被放弃",
                       bits={"numeric": "na", "proof": False, "reviewed": False,
                             "formal": "na", "audited": False, "origin": "own_result",
                             "evidence": {"numeric_reason": "概念无数字",
                                          "formal_reason": "概念无形式化"}})
    seed_statement_row(st, stmt_id=UNUSED, kind="concept", label="color class", statement_full="color class 定义。",
                       proof_text="", status="active",
                       bits={"numeric": "na", "proof": False, "reviewed": False,
                             "formal": "na", "audited": False, "origin": "own_result",
                             "evidence": {"numeric_reason": "概念无数字",
                                          "formal_reason": "概念无形式化"}})
    seed_statement_row(st, stmt_id=SID, kind="theorem", statement_full="一条定理。",
                       proof_text="1. 由 stmt:000004 的 K3-factor 定义与 stmt:000027 自身展开。",
                       proof_no=1, bits={}, status="active")
    return st


def _rows(*, with_def: bool = False) -> list[dict]:
    rows = [{"kind": "theorem", "label": "thm:main", "env_no": 1,
             "ledger_id": f"stmt:{SID}", "proof_no": 1, "file": "main.tex",
             "citation_loc_reason": "自产定理"}]
    if with_def:
        rows.insert(0, {"kind": "definition", "label": "def:k3", "env_no": 1,
                        "ledger_id": f"stmt:{CID}", "proof_no": 1,
                        "citation_loc_reason": "自产定义（台账概念；只沿用术语）"})
    return rows


def test_uncovered_definition_is_named_and_unused_active_is_counted(tmp_path):
    st = _ws(tmp_path)
    cov = DC.ledger_definition_coverage(store=st, rows=_rows())
    assert cov["checked"] is True, cov
    assert [x["stmt_id"] for x in cov["uncovered"]] == [CID], cov
    one = cov["uncovered"][0]
    assert one["status"] == "abandoned" and one["label"] == "K3-factor", one
    assert one["referenced_by"] == [f"stmt:{SID}"], one
    assert [x["stmt_id"] for x in cov["unused_active"]] == [UNUSED], cov
    msg = DC.uncovered_message(cov)
    assert "stmt:000004" in msg and "stmt:000027" in msg and "definition" in msg, msg


def test_definition_row_closes_the_gap_and_abandoned_is_disclosed(tmp_path):
    st = _ws(tmp_path)
    cov = DC.ledger_definition_coverage(store=st, rows=_rows(with_def=True))
    assert cov["checked"] is True and cov["uncovered"] == [], cov
    assert [x["stmt_id"] for x in cov["abandoned_mapped"]] == [CID], cov
    assert [x["stmt_id"] for x in cov["unused_active"]] == [UNUSED], cov
    warns = DC.warnings(cov)
    assert any("active 概念未被" in w and "stmt:000006" in w for w in warns), warns
    assert any("已放弃概念 stmt:000004" in w for w in warns), warns


def test_write_package_refuses_before_writing_when_definition_uncovered(tmp_path):
    st = _ws(tmp_path)
    pkg = tmp_path / "pkg"
    with pytest.raises(PM.DefinitionCoverageError) as exc:
        PM.write_package(pkg, _rows(), workspace_root=st.root)
    text = str(exc.value)
    assert "stmt:000004" in text and "definition" in text, text
    assert not (pkg / "out" / "package" / "MAPPING.json").exists(), "拒信之前已经写盘了"
    assert not (pkg / "MAPPING.json").exists(), "拒信之前已经写盘了"
