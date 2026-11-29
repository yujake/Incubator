# -*- coding: utf-8 -*-
"""概念行的"定义在第几页"：写侧把页码接上去，读侧才判得了出处。

## 为什么这一组判据存在

审稿验收的 `statements_have_assumptions_and_source` 对 `external_lit` 的每一行
（概念行也一样）要 `page_range`，而真机 sylow-3 的收工门现场读数里 54 条概念行
全部缺页码、`page_range_missing_by_kind` 的 `by_kind` 只有 `concept` 一栏。
同一批抽取写出的关系行却带着回验过的页码（同一事务里两个写口：关系行落
`relations.page_range`，概念行走 `conceptrows.concept_statement`）。

根因不在读侧的门（概念行不该豁免，见 `reviewaccept.statement_source_problem`
的 docstring），而在写侧少了一段接线：抽取器给的 `concepts[].page` 在
`llm._build_concepts` 就被丢掉，`ConceptDraft` 没有这一格；
`conceptrows.concept_statement` 也没有 `page_range` 参数。于是"页码就在手里、
只是没人接"。

## 判据（每条配一处负控 / 反真空）

① 抽取路径：概念草稿带 `page` ⇒ 落盘的概念行带它；只在关系行里出现过的概念
   ⇒ 继承该关系行的页码；反真空：把两处归一函数打桩成"永远没有页码" ⇒ 同一份
   场景必须落成空 `page_range`，且 `statement_source_problem` 逐条点名。
② 构造口：`concept_statement(page_range=...)` 把页码落到 `Statement` 上；
   不传就是"不知道"（与读侧判据同一把尺）。
③ 过渡同步：旧行（空页码）在同步时补一次；已填过的不覆盖（更准的草稿页
   不许被后到的关系页顶掉）。
④ 抽取器解析：`concepts[].page` 保留成 `ConceptDraft.page`；越界/缺失 ⇒ 0
   （"没给"），不按第 1 页兜底。
"""
from __future__ import annotations

import pytest

from agentflow import conceptrows as CR
from agentflow import reviewaccept as RA
from agentflow import schema as S
from agentflow.agent_b import AgentB
from agentflow.extract import DocumentText
from agentflow.llm import ConceptDraft, LLMExtractor, RelationDraft
from agentflow.store import Store

from conftest import add_literature, land_entry

QUOTE = "An abelian group is a group in which the commutative law holds."
PAGE1 = "第一章：群的定义。" + QUOTE
PAGE2 = "第二章：中间一段与这一条无关的正文。"
PAGE3 = "第三章：结论。"
DOC_TEXT = "\n".join((PAGE1, PAGE2, PAGE3))


class _StubExtractor:
    """确定性抽取器替身：交回预设的概念草稿与关系草稿（不调模型、不读 PDF）。"""

    def __init__(self, concepts=(), relations=()):
        self._concepts = list(concepts)
        self._relations = list(relations)

    def extract(self, doc, lit_id, meta):
        return list(self._concepts), list(self._relations)


class _NeverCalledClient:
    """只为了让 `LLMExtractor` 能构造出来：这一组用例一个模型调用都不该发。"""

    def complete(self, prompt: str) -> str:  # pragma: no cover - 走到就是判据错了
        raise AssertionError("这一组判据不该调模型")


def _fake_extract_text(_path):
    """三页正文的文本视图：页码 3 是真实存在的页（不是越界值）。"""
    return DocumentText(text=DOC_TEXT, pages=[PAGE1, PAGE2, PAGE3], source_kind="txt")


def _agent_b(store: Store, extractor) -> AgentB:
    return AgentB(store, extractor=extractor, extract_text=_fake_extract_text,
                  config={"lease_seconds": 900, "max_attempts": 3})


def _one_paper(store: Store, lit_id: str = "0000") -> None:
    landing = land_entry(store, DOC_TEXT, name="a.txt")
    add_literature(store, lit_id, title="A", path=landing)


def _concept_row(store: Store, label: str) -> dict:
    rows = [dict(r) for r in store.rows("statements")
            if str(r.get("kind") or "") == "concept"
            and str(r.get("label") or "") == label]
    assert len(rows) == 1, rows
    return rows[0]


def _page(row: dict) -> dict:
    return dict(row.get("page_range") or {})


# ============================================================ ① 抽取路径


def test_a_concept_row_carries_the_definition_page_from_the_extraction(store):
    """① 正控：草稿的 `page` 落成概念行的页码；只在关系里出现的概念继承关系行的页。"""
    _one_paper(store)
    concepts = [
        ConceptDraft(name="群", definition="一个集合配一个二元运算。",
                     aliases=[], source_lit_id="0000", page=3),
        # 这条草稿没有页码（模型没给 `page`）—— 它的页码只能从关系行来。
        ConceptDraft(name="阿贝尔群", definition="交换律成立的群。",
                     aliases=[], source_lit_id="0000"),
    ]
    relations = [RelationDraft(concept_names=["群", "阿贝尔群"],
                               description="阿贝尔群是交换律成立的群。",
                               quote=QUOTE, page_range=S.PageRange(1, 1, "p. 1"))]
    res = _agent_b(store, _StubExtractor(concepts=concepts, relations=relations)).run_once()
    assert res.concepts_created == 2, res.to_dict()
    assert res.concepts_page_missing == 0, res.to_dict()   # 关系行把"阿贝尔群"的页补上了

    draft_row = _concept_row(store, "群")
    assert _page(draft_row).get("start") == 3, draft_row.get("page_range")
    assert _page(draft_row).get("label") == "p. 3", draft_row.get("page_range")
    assert RA.statement_source_problem(draft_row) == "", draft_row

    relation_row = _concept_row(store, "阿贝尔群")
    assert _page(relation_row).get("start") == 1, relation_row.get("page_range")
    assert RA.statement_source_problem(relation_row) == "", relation_row


def test_removing_the_page_wiring_brings_the_missing_page_back(tmp_path, monkeypatch):
    """① 反真空：把两处页码归一都打桩成 `None` ⇒ 同一份场景落成空页码、读侧点名。

    打桩的是"页码接上来"这件事本身（`run_once._page_range_of` /
    `_page_range_of_page`），不是某个判断分支 —— 所以上面的绿只能由接线带来。
    """
    import agentflow.agent_b.run_once as RO

    monkeypatch.setattr(RO, "_page_range_of", lambda _v: None)
    monkeypatch.setattr(RO, "_page_range_of_page", lambda _v: None)

    store = Store(tmp_path / "ws")
    store.init()
    _one_paper(store)
    concepts = [
        ConceptDraft(name="群", definition="一个集合配一个二元运算。",
                     aliases=[], source_lit_id="0000", page=3),
        # 这条草稿没有页码（模型没给 `page`）—— 它的页码只能从关系行来。
        ConceptDraft(name="阿贝尔群", definition="交换律成立的群。",
                     aliases=[], source_lit_id="0000"),
    ]
    relations = [RelationDraft(concept_names=["群", "阿贝尔群"],
                               description="阿贝尔群是交换律成立的群。",
                               quote=QUOTE, page_range=S.PageRange(1, 1, "p. 1"))]
    res = _agent_b(store, _StubExtractor(concepts=concepts, relations=relations)).run_once()
    assert res.concepts_created == 2, res.to_dict()

    for label in ("群", "阿贝尔群"):
        row = _concept_row(store, label)
        assert not _page(row).get("start"), row.get("page_range")
        problem = RA.statement_source_problem(row)
        assert "page_range" in problem, (label, problem)
    assert res.concepts_page_missing == 2, res.to_dict()


# ============================================================ ② 构造口


def test_concept_statement_lands_the_page_range_the_read_side_asks_for():
    """② 构造口：`page_range` 落到 `Statement` 上；不传 = 不知道（不是第 1 页）。"""
    row = CR.concept_statement(
        stmt_id="000001", label="电导", definition="边上权重的倒数。",
        source_lit_id="0000",
        page_range={"start": 3, "end": 3, "label": "p. 3"})
    assert _page(row.to_dict()).get("start") == 3, row.page_range
    assert RA.statement_source_problem(row.to_dict()) == ""

    bare = CR.concept_statement(stmt_id="000002", label="电导",
                                definition="边上权重的倒数。", source_lit_id="0000")
    assert bare.page_range.start is None, bare.page_range
    assert "page_range" in RA.statement_source_problem(bare.to_dict())


# ============================================================ ③ 过渡同步


def test_a_legacy_sync_fills_an_empty_page_but_never_overwrites(store):
    """③ 旧行同步：空页码补一次；已填过的不被后到的关系页顶掉。"""
    legacy = {"concept_id": "0000", "name": "群", "definition": "一个集合配一个二元运算。"}
    with store.tx(*CR.tables_for_concept_write(), actor="agent-B") as tx:
        CR.upsert_legacy_shaped(tx, legacy, actor="agent-B",
                                page_range=S.PageRange(5, 5, "p. 5"))
    row = _concept_row(store, "群")
    assert _page(row).get("start") == 5, row.get("page_range")

    with store.tx(*CR.tables_for_concept_write(), actor="agent-B") as tx:
        CR.upsert_legacy_shaped(tx, legacy, actor="agent-B",
                                page_range=S.PageRange(9, 9, "p. 9"))
    row = _concept_row(store, "群")
    assert _page(row).get("start") == 5, row.get("page_range")


# ============================================================ ④ 抽取器解析


def test_the_extraction_parser_keeps_the_concept_page_and_drops_a_bad_one():
    """④ `concepts[].page` 保留成 `ConceptDraft.page`；越界 / 缺失 ⇒ 0（不兜底）。"""
    ex = LLMExtractor(_NeverCalledClient())
    doc = DocumentText(text=DOC_TEXT, pages=[PAGE1, PAGE2, PAGE3], source_kind="txt")
    got = ex._build_concepts(
        {"concepts": [
            {"name": "群", "definition": "d", "page": 3},
            {"name": "环", "definition": "d", "page": 99},
            {"name": "域", "definition": "d"},
        ]}, "0000", doc)
    assert {d.name: d.page for d in got} == {"群": 3, "环": 0, "域": 0}, got

    merged = LLMExtractor._merge_concepts([
        ConceptDraft(name="群", definition="d1", aliases=[], source_lit_id="0000"),
        ConceptDraft(name="群", definition="d2", aliases=[], source_lit_id="0000", page=3),
    ])
    assert [d.page for d in merged] == [3], merged
