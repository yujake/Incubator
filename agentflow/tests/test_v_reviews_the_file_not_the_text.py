# -*- coding: utf-8 -*-
"""V 审的是盘上那份稿文件，不是内存里的字符串（业主 2026-12-06 裁定 ③）。

业主逐字：「V 审接收稿文件而非文本」。

## 改前面临的缺口

在册那一支 2026-11-04 起就要求 `proof_manuscript`（`_manuscript_gate`），正文也以稿里
`## 证明` 那一节为准（`_registered_manuscript_body`），参数给的 `proof_text` 只作核对。
未在册那一支没有这一道：只给 `proof_text` 也会去审，花掉一次模型调用，再落一行
判词（`verifications/pending/`）—— 而那一份正文没有任何稿文件承载，签无从落块。

真机里"签与稿分家"的形状就是这样长出来的：签说 sha=… 在某份稿里，而那份稿的正文
是另一段（洗前），因为签所依据的那一次审根本没有读过那份文件。

## 判据形状

* 正控（未在册）：只给 `proof_text` ⇒ `checked=False`、`reason` 是受控拒、
  `out/vsigns/` 与 `verifications/pending/` 里一个文件都没有；
* 正控（在册）：同一档，同样零写入；
* 负控：在册 + 稿文件里的正文与参数给的正文不同 ⇒ `proof_text_mismatch`（保留既有受控码）；
* 反真空：在册 + 稿文件里的正文与参数给的正文一致 ⇒ 不许报 `proof_text_mismatch`
  （否则"拒不一致"会退化成"一律拒"）。
"""
from __future__ import annotations

import pathlib

from agentflow import vsigns as _VS
from agentflow.agent_v import AgentV
from agentflow.store import Store

from _proof_manuscript_fixture import write_proof_manuscript

SID = "000001"
REL = "manuscripts/F/f-proof-000001.md"
BODY = "1. 由定义直接得到。\n2. 由 1 得结论。"
OTHER = "1. 另一段正文（与稿里那份不同）。\n2. 结论。"


def _ws(tmp_path: pathlib.Path) -> Store:
    store = Store(tmp_path / "ws")
    store.init()
    return store


def _v(store: Store) -> AgentV:
    return AgentV(store, workspace_root=str(store.root))


def _nothing_written(store: Store) -> tuple[list[str], list[str]]:
    root = pathlib.Path(str(store.root))
    vsigns = sorted(p.name for p in (root / "out" / "vsigns").glob("*.json")) \
        if (root / "out" / "vsigns").is_dir() else []
    pending = sorted(p.name for p in (root / "verifications" / "pending").glob("*.jsonl")) \
        if (root / "verifications" / "pending").is_dir() else []
    return vsigns, pending


def test_positive_an_unregistered_inline_review_is_refused_with_zero_writes(
        tmp_path: pathlib.Path) -> None:
    """正控：未在册、只给内联正文 ⇒ 受控拒，零模型调用、零台账行、零签。"""
    store = _ws(tmp_path)

    got = _v(store).verify_proof(proof_text=BODY)

    assert got["checked"] is False, got
    assert got.get("kind") == "proof_manuscript_required", got
    assert not str(got.get("verdict") or "").strip(), got
    assert _nothing_written(store) == ([], []), _nothing_written(store)


def test_positive_a_registered_inline_review_is_refused(tmp_path: pathlib.Path) -> None:
    """正控（在册）：同样只给正文 ⇒ 受控拒（这一档 2026-11-04 起就是如此）。"""
    store = _ws(tmp_path)

    got = _v(store).verify_proof(statement_id=SID, proof_text=BODY)

    assert got["checked"] is False, got
    assert got.get("kind") == "proof_manuscript_required", got
    assert _nothing_written(store) == ([], []), _nothing_written(store)


def test_negative_control_a_body_that_is_not_the_file_is_refused(
        tmp_path: pathlib.Path) -> None:
    """负控：稿文件里的正文与参数给的不是同一份 ⇒ `proof_text_mismatch`。"""
    store = _ws(tmp_path)
    write_proof_manuscript(store.root, SID, BODY)

    got = _v(store).verify_proof(statement_id=SID, proof_text=OTHER, proof_manuscript=REL)

    assert got.get("reason") == "proof_text_mismatch", got
    assert _nothing_written(store) == ([], []), _nothing_written(store)


def test_anti_vacuum_a_matching_body_is_not_refused_for_mismatch(
        tmp_path: pathlib.Path) -> None:
    """反真空：正文与稿里那份一致 ⇒ 不许报 `proof_text_mismatch`（不然就成了"一律拒"）。"""
    store = _ws(tmp_path)
    write_proof_manuscript(store.root, SID, BODY)

    got = _v(store).verify_proof(statement_id=SID, proof_text=BODY, proof_manuscript=REL)

    assert got.get("reason") != "proof_text_mismatch", got
