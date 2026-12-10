# -*- coding: utf-8 -*-
"""判据：B 收录时把「作者的实例级绝对编码」记下来（2026-12-10 业主口径）。

业主口径（逐字）：「口径中所有说绝对编码的地方都不是任务号，而应该是实例级绝对编码」。

`proof_authors` 是角色名（numericproof 按它判通道，不能改语义）；「是哪一份稿、
哪个写者实例写的这份证明」由稿的写者登记（`runs/manuscript-claims.json` 的
`instance_code`，名册项出生号）回答，落在 `statements.proof_author_codes`。
登记只有台账号（老行）⇒ 这一格不写，不拿角色名 / 动作号顶替。
"""
from __future__ import annotations

import json
import pathlib

from agentflow import manuscriptids as MID
from agentflow import secretary as SEC

#: 写者的实例级绝对编码（名册项出生号）与这一份登记的动作号：刻意不同值 ——
#: 两格同值时「记的是码还是动作号」这一条断言量不出来。
CODE_W = "t-000101"
TASK_W = "t-000901"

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


def _draft(store, rel: str) -> str:
    path = pathlib.Path(store.root) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# 稿\n\n## 证明\n\n" + PROOF_TEXT + "\n", encoding="utf-8",
                    newline="\n")
    return rel


def _record(store, rel: str) -> dict:
    sec = SEC.Secretary("B", root=store.root, store=store, enable_model=False)
    got = sec.record_statement(_payload(rel), role="B", force_new=True)
    assert got.get("created") is True, got
    return next(dict(r) for r in store.rows("statements")
                if str(r.get("stmt_id")) == str(got["stmt_id"]))


def test_the_author_code_comes_from_the_manuscript_writer(store, tmp_path) -> None:
    """写者登记里 instance_code=t-000101、task_id=t-000901 ⇒ 记的是前者。"""
    rel = _draft(store, "manuscripts/F/f-proof-000090.md")
    MID.claim_for_write(store.root, rel, owner="agent-F-F2", task_id=TASK_W,
                        instance="F2", instance_code=CODE_W,
                        identity={"instance": "F2", "attributed": True,
                                  "conflict": ""})

    row = _record(store, rel)
    assert row.get("proof_authors") == ["F"], row.get("proof_authors")
    assert row.get("proof_author_codes") == [CODE_W], row.get("proof_author_codes")
    # 动作号只是记录格：它不许冒充作者的身份。
    assert row.get("proof_author_codes") != [TASK_W], row.get("proof_author_codes")


def test_an_old_row_without_the_code_writes_no_author_code(store, tmp_path) -> None:
    """老行只带 task_id、没有实例码 ⇒ 不写 `proof_author_codes`（unknown，不兜底）。"""
    rel = _draft(store, "manuscripts/F/f-proof-000091.md")
    claims = MID.claims_path(store.root)
    claims.parent.mkdir(parents=True, exist_ok=True)
    payload = {"schema_version": 1,
               "claims": {rel: {"owner": "agent-F-F2", "task_id": TASK_W,
                                "instance": "F2",
                                "at": "2026-12-01T09:00:00+08:00"}}}
    with open(claims, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")

    row = _record(store, rel)
    assert row.get("proof_authors") == ["F"], row.get("proof_authors")
    assert "proof_author_codes" not in row, row.get("proof_author_codes")
