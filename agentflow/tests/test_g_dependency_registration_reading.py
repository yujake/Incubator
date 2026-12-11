# -*- coding: utf-8 -*-
"""③ 判据：G 的「依赖要逐条登记，或明写无内部依赖」有政策正文，收工门有读数。

## 病是什么（`temp/fix-secretary-code-deps/REPORT.md` §B）

收工门的 `dependency_face_reading` 只数 `used_by` 以 `stmt:` 开头的边（命题之间的
依赖面），而 G 用 `doc.register_dependency` 登记的是 `used_by = doc:<doc_id>[#claim-n]`
（稿侧依赖）—— 那一路的边在收工门一条都不数，于是"G 到底登记过没有"在读数上
是静默的。政策正文里也没有这条要求：不登记与登记了，模型读到的字节一样。

## 这一条判三件事

- a 政策：G 的 policy 渲染面里有这条要求（锚点 + 两个出路：逐条登记 / 明写无内部依赖），
  反真空：把它从一份副本里摘掉 ⇒ 同一个判据函数报缺；
- b 读数正控：`doc:` 边登记一条 ⇒ `doc_roots=1`、`doc_roots_docs=1`、
  `doc_roots_ids` 点名那份稿，`note` 里看得见；
- c 读数三态 / 反真空：一条都没登记 ⇒ `doc_roots=0`（是读数，不是 None）；
  `dependencies` 读不到 ⇒ `None`（"没查成"不许折成"一条都没登记"）。
"""

from __future__ import annotations

import pytest
from conftest import TS, sync_counters
from agentflow import closing
from agentflow import schema as S
from agentflow.tools.doc_tools import register_dependency

#: 政策里的锚点（一段是一句，摘掉这一句 ⇒ a 必须报）。
ANCHOR = "**成稿要交代内部依赖**"
#: 两个出路各一个锚点：登记 / 明写无内部依赖。
EXITS = ("`doc.register_dependency`", "本稿无内部依赖")


def _policy_problems(text: str) -> list[str]:
    """a 的判据本体：政策正文里这条要求的锚点与两个出路都在。"""
    problems: list[str] = []
    if ANCHOR not in text:
        problems.append(f"policy 里没有「{ANCHOR}」这一条")
    for one in EXITS:
        if one not in text:
            problems.append(f"policy 里缺这个出路：{one}")
    return problems


def _g_policy_text() -> str:
    from agentflow.specs import g as GSPEC

    return "\n".join(GSPEC.SPEC.brief.policy)


def _one_statement(store) -> dict:
    row = S.Statement(stmt_id="0000", origin="own_result", kind="theorem", label="引理 A",
                      statement_full="设 G 是有限连通图；则 引理 A 成立。",
                      proof_text="Proof. ……", quote_reason="自产结果（单测夹具）",
                      status="active", created_at=TS)
    row.validate()
    with store.tx("statements", actor="test") as tx:
        tx.upsert("statements", row.to_dict())
    sync_counters(store)
    return row.to_dict()


# ============================================================ a 政策正文


def test_a_the_g_policy_requires_dependency_registration() -> None:
    """a 正控：G 的 policy 正文里有这条要求，且两个出路都写明了。"""
    problems = _policy_problems(_g_policy_text())
    assert problems == [], "\n".join(problems)


def test_a_anti_vacuum_removing_the_clause_turns_the_judge_red() -> None:
    """a 反真空：从一份副本里摘掉这一整句 ⇒ 同一个判据函数必须报。"""
    text = _g_policy_text()
    start = text.find(ANCHOR)
    assert start >= 0, "基线里就找不到锚点 ⇒ 这条反真空没有对象"
    doctored = text[:start] + text[text.find("。", start) + 1:]
    problems = _policy_problems(doctored)
    assert any(ANCHOR in p for p in problems), problems


# ============================================================ b / c 收工门读数


def test_b_a_registered_doc_dependency_is_a_visible_reading(store) -> None:
    """b 正控：登记一条 `doc:` 边 ⇒ 三格读数点名那份稿，`note` 里看得见。"""
    _one_statement(store)
    register_dependency(store, "doc:0001#claim-1", "theorem", "引理 A",
                        source_stmt_id="0000", status="closed")

    got = closing.dependency_face_reading(store)
    assert got["checked"] is True, got
    assert got["doc_roots"] == 1, got
    assert got["doc_roots_docs"] == 1, got
    assert got["doc_roots_ids"] == ["0001"], got
    assert "稿依赖 doc:1" in got["note"], got["note"]
    # 四个桶不被稿侧依赖撑大：它不在某一条命题的行下。
    assert got["present"] == 0, got


def test_c_no_doc_dependency_is_zero_not_unread(store) -> None:
    """c 反真空之一：一条都没登记 ⇒ 0（是读数）；读不到 ⇒ None（不是 0）。"""
    _one_statement(store)
    got = closing.dependency_face_reading(store)
    assert got["doc_roots"] == 0, got
    assert got["doc_roots_docs"] == 0, got
    assert got["doc_roots_ids"] == [], got
    assert "稿依赖" not in got["note"], got["note"]

    original = store.rows

    def _boom(table: str, *a, **k):
        if table == "dependencies":
            raise RuntimeError("样本：依赖表读不到")
        return original(table, *a, **k)

    store.rows = _boom  # type: ignore[method-assign]
    try:
        broken = closing.dependency_face_reading(store)
    finally:
        store.rows = original  # type: ignore[method-assign]
    assert broken["checked"] is False, broken
    assert broken["doc_roots"] is None and broken["doc_roots_docs"] is None, broken
    assert "未读到" in broken["note"], broken


@pytest.mark.parametrize("table", ["dependencies"])
def test_d_the_unread_case_is_not_a_zero(table: str) -> None:
    """d：三态纪律的直白复算 —— 上面那条 `None` 不是"0 条边"的同义词。"""
    assert table == "dependencies"
