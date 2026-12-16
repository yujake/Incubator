# -*- coding: utf-8 -*-
"""判据：按手稿收录过的在册命题，原样再登记一次必须把第 4 位（formal）同步进来。

## 现场（只读 projects/my-research-6，2026-12-16，stmt:000165）

L 的 `formal.record` 落 `exp:500000`（method="formal"，verified）、V 复命成立，B 收到
「把那一行原样再调一次 register_statement」的指令，三次原样再登记（09:01:34 带
proof_manuscript+proof_text、09:05:42 带 proof_text、09:06:30 带 proofs）全部返回
`ok=true / new_row=false`，note 是「收方读稿登记：命题行不动（这条命题已经在册）」——
`bits.formal` 仍 `pending`、grade 仍 `pre_theorem`。

根因：`_register_statement_impl` 的「收方读稿登记」早退支路（`carries_write` 为假时）
在 `_attach_proofs` 之前就 `return`，`_bits_with_formal` 根本没有机会跑。于是
「按手稿收录」（F/E 手稿那条主路）的在册命题，形式化验过之后第 4 位永远进不了台账。

修：该支路只有在「第 4 位没有要同步的」时才早退；`_bits_with_formal` 说 changed 时
交给下面的 duplicate 路（它会走到 `_attach_proofs` 同步第 4 位）。

## 判据（先红后绿）

- 正控：手稿登记（在册已有正文）→ 落一行 `method="formal"` 的 verified 实验 →
  原样再登记一次（照 09:05:42 那一笔的形状：不给 evidence_kind、不给
  proof_manuscript，把那一行现有的内容照抄）⇒ `bits.formal == {"1": "verified"}`、
  grade 到 `theorem`；正文 / kind 一个字不动；
- 反真空（同一条判据的另一端）：把 formal 实验撤掉（不落那一行）⇒ 原样再登记之后
  `bits.formal` 仍是 `pending`（"翻了"确是因为那条实验，不是顺手写死）。
"""

from __future__ import annotations

import pathlib
import sys

SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from agentflow import schema as S  # noqa: E402
from agentflow import verifications as VR  # noqa: E402

from test_b_register_collects_the_proof_bit import (  # noqa: E402
    FULL, PROOF, SID, _env, _register, _row, _sign,
)


def _formal_experiment(store, *, verified: bool = True) -> dict:
    obs = {"status": "verified" if verified else "unknown",
           "checker_status": "verified" if verified else "not_checked",
           "verified": verified, "checker_verified": verified,
           "checker": "lean 4.7.0", "statement_id": SID,
           "tri_state": "verified" if verified else "not_checked",
           "proof_no": 1, "path_id": "p1g1",
           "proof_sha256": VR.text_sha(PROOF), "path_source": "L"}
    row = S.Experiment(
        experiment_id="500000", claim=FULL, claim_key=f"stmt:{SID}", method="formal",
        evidence_kind="proof" if verified else "heuristic",
        result="supports" if verified else "inconclusive",
        negation_kind="not_proved",
        code_path="code/formal/probe.lean", code_hash="b" * 64,
        exit_code=0 if verified else None,
        verifier_output="no goals" if verified else "",
        verifier_subject_key=f"stmt:{SID}", created_at=S.now_iso(),
        created_by="agent-L", observations=obs,
        params={"checker": "lean 4.7.0", "statement_id": SID, "proof_no": 1,
                "path_id": "p1g1", "proof_sha256": obs["proof_sha256"],
                "path_source": "L"},
    )
    row.validate()
    with store.tx("experiments", actor="test", note="probe:formal") as tx:
        tx.upsert("experiments", row.to_dict(), note="probe:formal")
    return row.to_dict()


def _reregister_like_the_live_attempt(env: dict, row: dict) -> dict:
    """照真机 09:01:34 那一笔的形状：带那份稿的路径 + 同一份 proof_text，
    不给 evidence_kind，把那一行现有的内容原样照抄再交（`line_range` 照盘上那一格）。"""
    return env["b"].register_statement(
        kind=str(row.get("kind") or "lemma"),
        label=str(row.get("label") or ""),
        statement_full=str(row.get("statement_full") or ""),
        statement_text=str(row.get("statement_text") or row.get("label") or ""),
        proof_text=str(row.get("proof_text") or ""),
        proof_manuscript=str(env.get("rel") or ""),
        origin=str(row.get("origin") or "own_result"),
        evidence_kind=str(row.get("evidence_kind") or ""),
        line_range=dict(row.get("line_range") or {"start": 1}),
        quote_reason=str(row.get("quote_reason") or "原样再登记（幂等）"),
    )


def test_re_register_syncs_the_formal_bit_of_a_manuscript_registered_statement(
        tmp_path: pathlib.Path) -> None:
    env = _env(tmp_path)
    _sign(env)
    first = _register(env)
    assert first.get("ok") is True, first
    before = _row(env)
    assert (before.get("bits") or {}).get("formal") == "pending", before.get("bits")
    _formal_experiment(env["store"])
    again = _reregister_like_the_live_attempt(env, before)   # 原样再登记一次
    assert again.get("ok") is True, again
    after = _row(env)
    bits = after.get("bits") or {}
    assert bits.get("formal") == {"1": "verified"}, (
        "原样再登记之后第 4 位还是 %r（note=%r, new_row=%r）—— 收方读稿登记早退支路"
        "没走到 _attach_proofs" % (bits.get("formal"), again.get("note"), again.get("new_row")))
    assert bits.get("grade") == "theorem", bits.get("grade")
    for key in ("statement_full", "proof_text", "kind"):
        assert after.get(key) == before.get(key), key


def test_without_the_formal_experiment_the_bit_stays_pending(tmp_path: pathlib.Path) -> None:
    env = _env(tmp_path)
    _sign(env)
    assert _register(env).get("ok") is True
    before = _row(env)
    _reregister_like_the_live_attempt(env, before)   # 原样再登记（没有任何 formal 实验可同步）
    bits = (_row(env).get("bits") or {})
    assert bits.get("formal") == "pending", bits.get("formal")
