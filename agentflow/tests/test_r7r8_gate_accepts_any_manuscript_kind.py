# -*- coding: utf-8 -*-
"""R7 / 收工门：稿是谁的不影响「台账行有稿」这一格。

业主口径（本轮逐字）：「收工门不区分谁的稿，只要台账有条目有稿就行」。

现场：`closing.own_result_manuscript_links` 是收工门「造」那一环的判据口
（`_construct_leg_unmet` 的 ②）。它按台账行上记着的稿路径取候选（`manuscripts` /
`line_range.label` /（族, 稿号）），三处证据任一命中即算 —— 不按族过滤。
这一组钉：

- g 正控：台账行指向一份「B 的稿」（`manuscripts/B/b-proof-000001.md`，签块是真的）
  ⇒ `with_signed_manuscript == 1`、`unlinked_ids` 为空；
- g 反真空：把候选路径过滤成"只认 F 稿" ⇒ 同一行变成 `unlinked` ⇒ 红。
"""
from __future__ import annotations

import json
import pathlib

import pytest

from agentflow import closing
from agentflow import schema as S
from agentflow import vsigns as VS
from agentflow.store import Store

REL = "manuscripts/B/b-proof-000001.md"
SID = "000001"


def _manuscript_text() -> str:
    return ("# B 的证明手稿（夹具）\n\n"
            "## 命题\n\n主结论的陈述。\n\n"
            "## 证明\n\n设 $\\alpha>0$，由定义直接计算得结论。\n")


def _seed(root: pathlib.Path) -> Store:
    st = Store(root)
    st.init()
    row = {"stmt_id": SID, "origin": "own_result", "kind": "theorem",
           "label": "thm:main", "statement_text": "主结论", "statement_full": "主结论的完整陈述",
           "proof_text": "设 α>0，由定义直接计算得结论。", "evidence_kind": "proof",
           "status": "active", "created_at": "2026-12-01T00:00:00+08:00",
           # 台账行上记着的那一份稿 —— B 的族，不是 F 的。
           "manuscripts": {"1": REL}}
    path = pathlib.Path(root) / "data" / str(S.TABLES["statements"]["file"])
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["rows"] = [row]
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")
    target = pathlib.Path(root) / REL
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(_manuscript_text(), encoding="utf-8")
    body = VS.manuscript_proof_body(_manuscript_text())
    got = VS.write_manuscript_sign(
        root, REL, proof_sha=VS._sign_sha(body), streak=3, need=3,
        verdict="成立", signer="V", ledger="verifications/000001.jsonl",
        statement_id=SID)
    assert got.get("written") is True, got
    return st


def _links(st: Store, root: pathlib.Path) -> dict:
    return closing.own_result_manuscript_links(st, root)


def test_g_the_gate_counts_a_b_manuscript_with_a_real_sign(tmp_path: pathlib.Path) -> None:
    """g：台账行有稿（B 的稿 + 真签块）即算 —— 不因"不是 F 稿"而拒。"""
    st = _seed(tmp_path / "ws")
    got = _links(st, tmp_path / "ws")
    assert got["checked"] is True, got
    assert got["own_result"] == 1, got
    assert got["with_signed_manuscript"] == 1, got
    assert SID in [str(x) for x in got["linked_ids"]], got
    assert got["unlinked_ids"] == [], got
    assert got["linked"][0]["basis"] == "sign-block", got
    assert REL in str(got["linked"][0]["where"]), got


def test_g_negative_control_requiring_an_f_manuscript_turns_it_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """g 的反真空：把候选路径过滤成"只认 F 稿" ⇒ 同一行变成没有稿 ⇒ 红。

    模拟的是一条「不该加」的规则（"必须 F 稿"）：台账行还指着 B 的稿，签也还在，
    只是收工门的候选面被收窄 —— 判据必须当场变红，而不是静默放过。
    """
    real = closing._manuscript_paths_for

    def _f_only(statement_id, row=None):
        return [rel for rel in real(statement_id, row)
                if str(rel).startswith("manuscripts/F/")]

    st = _seed(tmp_path / "ws")
    monkeypatch.setattr(closing, "_manuscript_paths_for", _f_only, raising=True)
    got = _links(st, tmp_path / "ws")
    assert got["checked"] is True, got
    assert got["with_signed_manuscript"] == 0, got
    assert SID in [str(x) for x in got["unlinked_ids"]], got
    # 收尾：换回真身 ⇒ 又绿（红只能是"必须 F 稿"那条规则造成的）
    monkeypatch.setattr(closing, "_manuscript_paths_for", real, raising=True)
    assert _links(st, tmp_path / "ws")["with_signed_manuscript"] == 1
