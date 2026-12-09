# -*- coding: utf-8 -*-
"""判据：B 收录时把「作者的绝对编码」也记下来（2026-12-09 业主口径）。

业主口径（逐字）：「凡是要识别产物归属哪个实例的地方都要用绝对编码」。

`proof_authors` 是角色名（numericproof 按它判通道，不能改语义）；「是哪一条 task
写的这份证明」由稿的写者登记（`runs/manuscript-claims.json` 的 task_id）回答，
落在 `statements.proof_author_codes`。读不到登记 ⇒ 不写这一格，不拿角色名顶替。
"""
from __future__ import annotations

import pathlib

from agentflow import manuscriptids as MID
from agentflow import secretary as SEC

PROOF_TEXT = ("1. 取 G = C_n：它是 2-正则、围长为 n。\n"
              "2. 由第 1 步直接得到结论。")


def _payload(rel: str) -> dict:
    from agentflow import evidencebits as EB

    return dict(
        origin="own_result", kind="conjecture", label="探针引理",
        statement_full="若 n ≥ 3 则弦长函数不是常值。",
        statement_text="弦长函数不是常值",
        proof_text=PROOF_TEXT,
        manuscript_path=rel,
        line_range={"start": 1, "end": 2, "label": rel},
        evidence_kind="heuristic",
        quote_verified=None, quote_reason="自产命题：没有第二份文本可比对",
        bits=EB.bits_of(origin="own_result", proof=True,
                        proof_process=PROOF_TEXT,
                        quote_verified=None, kind="conjecture"),
    )


def test_the_author_code_comes_from_the_manuscript_writer(store, tmp_path) -> None:
    """稿的写者登记里 task_id=t-000901 ⇒ 收录行的 `proof_author_codes` 就是它。"""
    rel = "manuscripts/F/f-proof-000090.md"
    path = pathlib.Path(store.root) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# 稿\n\n## 证明\n\n" + PROOF_TEXT + "\n", encoding="utf-8",
                    newline="\n")
    MID.claim_for_write(store.root, rel, owner="agent-F-F2", task_id="t-000901",
                        instance="F2",
                        identity={"instance": "F2", "attributed": True, "conflict": ""})

    sec = SEC.Secretary("B", root=store.root, store=store, enable_model=False)
    got = sec.record_statement(_payload(rel), role="B", force_new=True)
    assert got.get("created") is True, got
    row = next(dict(r) for r in store.rows("statements")
               if str(r.get("stmt_id")) == str(got["stmt_id"]))
    assert row.get("proof_authors") == ["F"], row.get("proof_authors")
    assert row.get("proof_author_codes") == ["t-000901"], row.get("proof_author_codes")
