# -*- coding: utf-8 -*-
"""放弃的命题不再欠修复/重送义务（2026-12-17，my-research-7 真机收口）。"""
from __future__ import annotations

import json
import pathlib

from agentflow import obligations as OB


def _root(tmp_path: pathlib.Path, *, status: str, quote_reason: str = "") -> pathlib.Path:
    root = tmp_path / "ws"
    (root / "data").mkdir(parents=True)
    (root / "verifications").mkdir(parents=True)
    (root / "data" / "statements.json").write_text(json.dumps({
        "schema_version": 1,
        "rows": [{"stmt_id": "000001", "status": status,
                  "quote_reason": quote_reason}],
    }, ensure_ascii=False), encoding="utf-8")
    (root / "verifications" / "000001.jsonl").write_text(json.dumps({
        "verification_id": "v-000001", "statement_id": "000001",
        "proof_no": 1, "proof_sha256": "a" * 64, "verdict": "有毛病",
        "at": "2026-12-17T01:51:09+08:00",
    }, ensure_ascii=False) + "\n", encoding="utf-8")
    return root


def test_an_abandoned_statement_clears_its_resubmit_obligation(tmp_path):
    """正控：abandoned + 可解析放弃标记 ⇒ cleared=True（不是「没清」）。"""
    root = _root(tmp_path, status="abandoned",
                 quote_reason='abandoned@2026-12-17T07:34:00+08:00@{"abandon_kind":"math_error","abandon_basis":"x"}')
    got = OB.resubmit_cleared(root=root, label="000001#p1", proof_sha="a" * 64)
    assert got["checked"] is True, got
    assert got["cleared"] is True, got
    assert "放弃" in got["why"], got


def test_an_active_statement_is_not_cleared_by_a_bare_fault(tmp_path):
    """反真空：命题还 active，只有一条「有毛病」而没有更晚的成立 ⇒ 不得清。"""
    root = _root(tmp_path, status="active")
    got = OB.resubmit_cleared(root=root, label="000001#p1", proof_sha="a" * 64)
    assert got["checked"] is True, got
    assert got["cleared"] is False, got


def test_abandoned_without_a_parseable_reason_does_not_clear(tmp_path):
    """反真空：光写 abandoned、放弃标记读不出来 ⇒ 不算明确放弃，不得清。"""
    root = _root(tmp_path, status="abandoned", quote_reason="")
    got = OB.resubmit_cleared(root=root, label="000001#p1", proof_sha="a" * 64)
    assert got["checked"] is True, got
    assert got["cleared"] is False, got
