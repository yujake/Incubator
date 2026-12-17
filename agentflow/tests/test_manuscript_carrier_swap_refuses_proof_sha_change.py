# -*- coding: utf-8 -*-
"""换载体不得把 V 签对错（2026-12-17 my-research-7 真机回归）。

现场：B 的 `own.land_manuscript` 在 stmt:000368 上把 `manuscripts["1"]` 从
b-proof-000060（正文 sha 5cdd…）换到 b-proof-000055 → b-proof-000059（正文 sha cc3e…），
但 `proof_sha256` 与 `reviewed_by_proof` / `reviewed_sha_by_proof` 原样保留
（全钉在 5cdd）⇒ H 连续追 000009/000010/000012/000018「签/稿/正文 sha 对不上」。

本判据钉：`_record_landed_manuscript` 在「已有路径换载体」时，若这一行已有非空
`proof_sha256`、候选稿的 `## 证明` 正文 sha 与它不同、且候选路径本来已经记在
`manuscripts` 的别号上（000059 原在 p3，被拿来顶 p1）⇒ 受控拒
`manuscript_pointer_proof_sha_mismatch`，指针 / manuscript_id 一个字不改；
同一份正文的另一份副本（sha 相同）仍可换载体（正控）；新稿号的第二份证明
（候选路径不在 manuscripts 里）不拦（反真空，钉 test_close_c a3 那条回归）。
"""
from __future__ import annotations

import pathlib
import sys

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import proofregistry as PR  # noqa: E402
from agentflow.agent_b import AgentB  # noqa: E402
from agentflow.store import Store  # noqa: E402


class _FakeSec:
    def __init__(self, row):
        self.row = dict(row)

    def land_statement(self, stmt_id, transition, **kw):
        got = transition(dict(self.row)) or {}
        res = dict(got.get("result") or {})
        if got.get("write") and got.get("row") is not None:
            self.row = dict(got["row"])
        return {"checked": True, "result": res}


def _md(claim, proof):
    return "# 稿\n\n## 命题\n\n" + claim + "\n\n## 证明\n\n" + proof + "\n"


def _setup(tmp_path):
    root = tmp_path / "ws"
    (root / "manuscripts" / "B").mkdir(parents=True)
    old_txt = _md("设 n ≥ 3。则 P(n) 成立。", "1. 老证明。\n2. 结论。")
    new_txt = _md("设 n ≥ 3。则 P(n) 成立。", "1. 另一个证明。\n2. 不同的结论路径。")
    copy_txt = _md("设 n ≥ 3。则 P(n) 成立。", "1. 老证明。\n2. 结论。")
    (root / "manuscripts/B/b-proof-000060.md").write_text(old_txt, encoding="utf-8")
    (root / "manuscripts/B/b-proof-000059.md").write_text(new_txt, encoding="utf-8")
    (root / "manuscripts/B/b-proof-000061.md").write_text(copy_txt, encoding="utf-8")
    old_sha = PR.proof_sha(old_txt)
    assert old_sha == PR.proof_sha(copy_txt) and old_sha != PR.proof_sha(new_txt)
    row = {
        "stmt_id": "000368", "kind": "theorem", "status": "active",
        "proof_no": 1, "proof_sha256": old_sha,
        "manuscripts": {"1": "manuscripts/B/b-proof-000060.md",
                        "3": "manuscripts/B/b-proof-000059.md"},
        "manuscript_id": "000060", "manuscript_family": "b-proof",
        "bits": {"proof": True, "reviewed": True,
                 "evidence": {"reviewed_by_proof": {"1": True},
                              "reviewed_sha_by_proof": {"1": old_sha}}},
    }
    st = Store(root)
    st.init()
    agent = AgentB(st, extractor=None, extract_text=None, config={})
    sec = _FakeSec(row)
    agent._statement_secretary = lambda: sec
    return agent, sec, old_sha


def test_swapping_in_a_different_proof_is_refused_and_leaves_the_row_alone(tmp_path):
    agent, sec, old_sha = _setup(tmp_path)
    got = agent._record_landed_manuscript(
        "000368", "manuscripts/B/b-proof-000059.md", path_group=0, proof_no=1)
    assert got.get("written") is False, got
    assert got.get("refused") == "manuscript_pointer_proof_sha_mismatch", got
    assert sec.row["manuscripts"]["1"] == "manuscripts/B/b-proof-000060.md"
    assert sec.row["proof_sha256"] == old_sha
    assert sec.row["bits"]["evidence"]["reviewed_sha_by_proof"]["1"] == old_sha


def test_swapping_in_another_copy_of_the_same_proof_is_still_allowed(tmp_path):
    agent, sec, old_sha = _setup(tmp_path)
    got = agent._record_landed_manuscript(
        "000368", "manuscripts/B/b-proof-000061.md", path_group=0, proof_no=1)
    assert got.get("written") is True, got
    assert sec.row["manuscripts"]["1"] == "manuscripts/B/b-proof-000061.md"
    assert sec.row["proof_sha256"] == old_sha


def test_a_brand_new_second_proof_path_is_not_blocked(tmp_path):
    """反真空：候选是新稿号（尚未记在 manuscripts 上）⇒ 这是第二份证明，不许拒。"""
    agent, sec, old_sha = _setup(tmp_path)
    fresh = "manuscripts/B/b-proof-000070.md"
    (tmp_path / "ws" / fresh).write_text(
        _md("设 n ≥ 3。则 P(n) 成立。", "1. 第三种证明路径。\n2. 结论。"), encoding="utf-8")
    got = agent._record_landed_manuscript("000368", fresh, path_group=0, proof_no=1)
    assert got.get("written") is True, got
    assert got.get("refused") != "manuscript_pointer_proof_sha_mismatch", got
