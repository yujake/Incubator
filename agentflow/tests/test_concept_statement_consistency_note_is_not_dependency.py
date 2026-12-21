# -*- coding: utf-8 -*-
"""回归：concept/definition 的 statement_full 一致性说明不算依赖（2026-12-21）。

现场：B 登记 K_min^强 定义时 statement_full 写「…（与 stmt:000022 一致）」；
`_scan_proof_deps` 把 statement_full + proof_text 一起扫 ⇒ 生成反向边
000022→000035，C 的 path_order 把定义排在引用它的定理之后，G 照排后
def:kminstrong 落在 thm:kminstrong 后面。概念只应从 proof_text 扫依赖；
命题类仍扫 statement_full + proof_text（正控）。
"""
from __future__ import annotations

from agentflow.secretary_deps import DepsMixin


def test_concept_consistency_note_is_not_scanned_as_dependency():
    body = {
        "kind": "concept",
        "statement_full": "记 K_min^强(n) := …（与 stmt:000022 一致，论文正文记作 F_n）。",
        "proof_text": "",
    }
    got = DepsMixin()._scan_proof_deps(body)
    assert got["refs"] == 0 and got["groups"] == [], got


def test_theorem_statement_full_is_still_scanned():
    body = {
        "kind": "theorem",
        "statement_full": "承 stmt:000022 的记号，另见 lit:000011。",
        "proof_text": "",
    }
    got = DepsMixin()._scan_proof_deps(body)
    assert got["refs"] == 2, got
    labels = [step["label"] for group in got["groups"] for step in group]
    assert "stmt:000022" in labels and "lit:000011" in labels, labels
