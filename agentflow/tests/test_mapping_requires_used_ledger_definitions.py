# -*- coding: utf-8 -*-
"""判据：G 的定义必须来自台账；缺定义让 D 去生产（O7 G 成文取证后）。

O7 现场：G 的 12 行 MAPPING 全是 theorem/lemma；正文 sec:def 全是手写散文，没有
`definition` 环境。台账 4 条 concept 里，000006/7/8 从未被任何在册证明引用；
000004 K3-factor 被现行 B 稿 b-proof-000066（表里 stmt:000027#p2 的证明）引用，
但它是 abandoned（p23 有毛病）且 G 没写定义行。旧写口只核"定理类环境↔行"，
定义写成散文就没有缺口，mapping 报 pass。

用户口径（2026-12-20）：「G 需保证定义也均来自台账；缺定义时 G 应当让 D 去生产。」
本文件钉四件：
1. 证明引用的 active 概念没有 definition 行 ⇒ `uncovered`（拦），拒信让 G 用
   `conductor.summon` 召 D 去生产 active 定义、不得自己写定义；
2. 补了指向 active 概念的 definition 行 ⇒ 清空；active 未用概念进 `unused_active` 读数；
3. 引用 abandoned 概念 / definition 行挂到 abandoned 概念 ⇒ `blocked_referenced` /
   `invalid_definition_rows`（拦），不能靠补一行就把已放弃概念当本文定义；
4. 有定义节（标题含 definition/定义）但节内 0 个 `\\begin{definition}` 环境 ⇒
   `definitions_not_envs`（拦）；`write_package` 在任何字节落盘前抛
   `DefinitionCoverageError`。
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


def _ws(tmp_path: pathlib.Path, *, cid_status: str = "active") -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    extra = {"quote_reason": "abandoned@2026-12-20T16:48:54+08:00@夹具：p23 有毛病被放弃"} \
        if cid_status == "abandoned" else {}
    seed_statement_row(st, stmt_id=CID, kind="concept", label="K3-factor",
                       statement_full="K3-factor 定义。", proof_text="",
                       status=cid_status, **extra,
                       bits={"numeric": "na", "proof": False, "reviewed": False,
                             "formal": "na", "audited": False, "origin": "own_result",
                             "evidence": {"numeric_reason": "概念无数字",
                                          "formal_reason": "概念无形式化"}})
    seed_statement_row(st, stmt_id=UNUSED, kind="concept", label="color class",
                       statement_full="color class 定义。", proof_text="", status="active",
                       bits={"numeric": "na", "proof": False, "reviewed": False,
                             "formal": "na", "audited": False, "origin": "own_result",
                             "evidence": {"numeric_reason": "概念无数字",
                                          "formal_reason": "概念无形式化"}})
    seed_statement_row(st, stmt_id=SID, kind="theorem", statement_full="一条定理。",
                       proof_text="1. 由 stmt:000004 的 K3-factor 定义与 stmt:000027 自身展开。",
                       proof_no=1, bits={}, status="active")
    return st


def _rows(*, with_def: bool = True, def_cid: str = CID) -> list[dict]:
    rows = [{"kind": "theorem", "label": "thm:main", "env_no": 1,
             "ledger_id": f"stmt:{SID}", "proof_no": 1, "file": "main.tex",
             "citation_loc_reason": "自产定理"}]
    if with_def:
        rows.insert(0, {"kind": "definition", "label": "def:k3", "env_no": 1,
                        "ledger_id": f"stmt:{def_cid}", "proof_no": 1,
                        "citation_loc_reason": "自产定义"})
    return rows


def test_active_concept_referenced_without_definition_row_is_blocked_and_asks_d(
        tmp_path):
    st = _ws(tmp_path, cid_status="active")
    cov = DC.ledger_definition_coverage(store=st, rows=_rows(with_def=False))
    assert cov["checked"] is True, cov
    assert [x["stmt_id"] for x in cov["uncovered"]] == [CID], cov
    one = cov["uncovered"][0]
    assert one["status"] == "active" and one["label"] == "K3-factor", one
    assert one["referenced_by"] == [f"stmt:{SID}"], one
    assert [x["stmt_id"] for x in cov["unused_active"]] == [UNUSED], cov
    assert DC.blocking(cov) is True
    msg = DC.uncovered_message(cov)
    assert "stmt:000004" in msg and "stmt:000027" in msg, msg
    assert "conductor.summon" in msg and "召 D" in msg and "active" in msg, msg
    assert "不得自己写定义" in msg, msg


def test_definition_row_to_active_concept_closes_gap_and_unused_is_named(tmp_path):
    st = _ws(tmp_path, cid_status="active")
    cov = DC.ledger_definition_coverage(store=st, rows=_rows(with_def=True))
    assert cov["checked"] is True and cov["uncovered"] == [], cov
    assert cov["blocked_referenced"] == [] and cov["invalid_definition_rows"] == [], cov
    assert DC.blocking(cov) is False
    assert [x["stmt_id"] for x in cov["unused_active"]] == [UNUSED], cov
    warns = DC.warnings(cov)
    assert any("active 概念未被" in w and "stmt:000006" in w for w in warns), warns


def test_abandoned_concept_cannot_be_used_as_definition_even_with_a_row(tmp_path):
    st = _ws(tmp_path, cid_status="abandoned")
    # 不补行：被引用的已放弃概念进 blocked_referenced；补行也不行（invalid_definition_rows）。
    bare = DC.ledger_definition_coverage(store=st, rows=_rows(with_def=False))
    assert [x["stmt_id"] for x in bare["blocked_referenced"]] == [CID], bare
    assert bare["uncovered"] == [], bare
    assert DC.blocking(bare) is True
    mapped = DC.ledger_definition_coverage(store=st, rows=_rows(with_def=True))
    assert mapped["blocked_referenced"] and mapped["invalid_definition_rows"], mapped
    assert "abandoned" in mapped["invalid_definition_rows"][0]["why"], mapped
    assert mapped["abandoned_mapped"], mapped
    assert DC.blocking(mapped) is True
    msg = DC.uncovered_message(mapped)
    assert "abandoned" in msg and "conductor.summon" in msg and "召 D" in msg, msg


def test_definitions_section_with_prose_instead_of_definition_envs_is_blocked(tmp_path):
    st = _ws(tmp_path, cid_status="active")
    prose = ("\\section{Definitions and notation}\\label{sec:def}\n"
             "Let $G$ be a graph. A $K_3$-factor is defined here by hand.\n"
             "\\section{Main results}\n")
    cov = DC.ledger_definition_coverage(store=st, rows=_rows(with_def=True), paper_text=prose)
    assert cov["definition_section"]["found"] is True, cov
    assert cov["definition_section"]["env_count"] == 0, cov
    assert len(cov["definitions_not_envs"]) == 1, cov
    assert DC.blocking(cov) is True
    msg = DC.uncovered_message(cov)
    assert "definition" in msg and "召 D" in msg and "不得自己写定义" in msg, msg
    good = ("\\section{Definitions and notation}\\label{sec:def}\n"
            "\\begin{definition}\\label{def:k3}\nA $K_3$-factor is a family of disjoint triangles covering $V$.\n"
            "\\end{definition}\n\\section{Main results}\n")
    ok = DC.ledger_definition_coverage(store=st, rows=_rows(with_def=True), paper_text=good)
    assert ok["definition_section"]["env_count"] == 1, ok
    assert ok["definitions_not_envs"] == [], ok
    assert DC.blocking(ok) is False, ok


def test_write_package_refuses_before_writing_when_definition_uncovered(tmp_path):
    st = _ws(tmp_path, cid_status="active")
    pkg = tmp_path / "pkg"
    with pytest.raises(PM.DefinitionCoverageError) as exc:
        PM.write_package(pkg, _rows(with_def=False), workspace_root=st.root)
    text = str(exc.value)
    assert "stmt:000004" in text and "conductor.summon" in text and "D" in text, text
    assert not (pkg / "out" / "package" / "MAPPING.json").exists(), "拒信之前已经写盘了"
    assert not (pkg / "MAPPING.json").exists(), "拒信之前已经写盘了"
