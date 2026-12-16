# -*- coding: utf-8 -*-
"""判据：V 签下的穷举证明把第 1 位落 verified（凭据指 `method="exhaustive_search"` 的实验）
不是「拿另一类证据冒充」，`bits_evidence_method_mismatch` 不许点它。

现场（2026-12-16 projects/my-research-6 的 stmt:000166）：`_grade_recomputed.channel=
"exhaustion"`、`bits.numeric="verified"`、`bits.evidence.numeric.experiment_id="000092"`
（实验 000092 的 method 是 `exhaustive_search`）⇒ verify 报 1 条
`bits_evidence_method_mismatch`。按 `v_sign_flip` 的穷举通道，这条就是这一位的
规定凭据（业主 2026-11-05「穷举证书相当于 Lean 形式化」），所以是假 warning。

- a 正控：证明栏与那条 `exhaustive_search` 实验的穷举论证（枚举段）逐字对上 ⇒ 不报；
- b 反真空：证明栏对不上（那条实验不是这条命题的穷举证明）⇒ 照旧报；
- c 旧形态不受影响：numeric 位指着 `method="formal"` 的实验 ⇒ 仍报。
"""
from __future__ import annotations

import pathlib
import sys

SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from agentflow import evidencebits as EB  # noqa: E402

_ENUM = "穷举论证：枚举 10 顶点 6-正则简单图的每个同构类，逐个检查 p(G)=3 是否成立。"


def _exhaustion_exp(enum: str = _ENUM) -> dict:
    return {
        "experiment_id": "000092", "method": "exhaustive_search",
        "evidence_kind": "proof", "result": "supports",
        "observations": {
            "enumeration": enum,
            "e_signature": {"proof_authors": ["E"], "proof_reason": "exhaustion"},
        },
    }


def _statement(proof_text: str, *, eid: str = "000092") -> dict:
    return {
        "stmt_id": "000166", "kind": "theorem", "proof_text": proof_text,
        "evidence_kind": "proof",
        "bits": {
            "numeric": "verified", "proof": True, "reviewed": True,
            "formal": "pending",
            "evidence": {"numeric": {"experiment_id": eid}},
        },
    }


def test_a_signed_exhaustion_backing_the_numeric_bit_is_not_a_mismatch() -> None:
    gaps = EB.bit_evidence_gaps(_statement(_ENUM), experiments=[_exhaustion_exp()])
    assert [g["code"] for g in gaps] == [], gaps


def test_b_a_proof_column_that_is_not_that_experiment_s_still_warns() -> None:
    other = _statement("穷举论证：另一条命题的证明栏（枚举的是别的搜索空间）。")
    gaps = EB.bit_evidence_gaps(other, experiments=[_exhaustion_exp()])
    assert [g["code"] for g in gaps] == ["bits_evidence_method_mismatch"], gaps


def test_c_a_formal_experiment_backing_the_numeric_bit_still_warns() -> None:
    exp = _exhaustion_exp()
    exp["method"] = "formal"
    gaps = EB.bit_evidence_gaps(_statement(_ENUM), experiments=[exp])
    assert [g["code"] for g in gaps] == ["bits_evidence_method_mismatch"], gaps
