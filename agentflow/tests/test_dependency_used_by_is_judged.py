# -*- coding: utf-8 -*-
"""判据：`dependencies.used_by` / `source_stmt_id` 的使用点在不在册（R5 / 读数审计 R16）。

## 现场（2026-12-02 读数审计 R16，本路复算）

审计读数说"388 条边里 8 条 `used_by` 指向不存在的命题号"（lp-ball-9 5、lp-ball-10 2、
p9 1）。逐条复算后，那 8 条全是 `doc:` 命名空间的使用点（`doc:000000`），各自指向
在册的 `documents` 行 —— 审计的 `bare()` 只剥 `stmt:` 前缀（探针 `temp/audit-readings/probe_links.py` 第 68-74 行；该探针不入库），
于是把 `doc:` 当成了命题号。本路因此按 `schema.Dependency` 的字段注释
（`"doc:0001#claim-3" / "relation:0007" / "experiment:0002"`）按命名空间解析：
`doc:` 核 `documents`，`stmt:` / 裸号核 `statements`，判不了的一律 `unparsed`
（既不报悬空、也不冒充通过）。

## 这一份钉什么

| 判据 | 红端（反真空） |
|---|---|
| a 悬空 `stmt:` 使用点逐条点名 + 一条只报不拦的 warning | 把 `dangling_dependency_used_by` 恒置空 ⇒ 红 |
| b `doc:` 使用点解析到 `documents`（不是悬空） | 把 `doc:` 当命题号 ⇒ 8 条假悬空回来 ⇒ 红 |
| c 旧写法（`paper/main.tex#…`）记 `unparsed`，不折成悬空/通过 | 把它折进 `ok` 或 `dangling` ⇒ 红 |
| d `dependencies` 读不成 ⇒ 计数 `None`（不是 0 条） | 折成 0 ⇒ 红 |
| e 目标表读不成 ⇒ 那一行 `unknown`（不是悬空） | 折成悬空 ⇒ 红 |
| f `source_stmt_id` 与 `used_by` 分开数（两个使用点，不是一件事） | 并成一个数 ⇒ 红 |
"""

from __future__ import annotations

import pathlib

from conftest import TS, sync_counters
from agentflow import dependency_use as DU
from agentflow import schema as S
from agentflow.store import Store
from agentflow.verify import verify_all


def _store(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


def _dep(store: Store, dep_id: str, *, used_by: str,
         source_stmt_id: str | None = None) -> dict:
    row = S.Dependency(
        dep_id=dep_id, used_by=used_by, kind="prior_art", label="判据夹具",
        status="external_unavailable", status_reason="夹具：拿不到这本书",
        source_stmt_id=source_stmt_id, created_at=TS)
    row.validate()
    with store.tx("dependencies", actor="test") as tx:
        tx.upsert("dependencies", row.to_dict())
    sync_counters(store)
    return row.to_dict()


# ============================================================ a 悬空逐条点名 + 只报不拦
def test_a_dangling_statement_use_point_is_named_and_only_warned(
        tmp_path: pathlib.Path) -> None:
    """a：`stmt:9999` 指不到在册命题 ⇒ 一条 warning（不拦），并在 `checked` 里计数。"""
    st = _store(tmp_path)
    _dep(st, "0000", used_by="stmt:9999")
    rep = verify_all(st)
    hits = [i for i in rep.issues if i.code == "dangling_dependency_used_by"]
    assert len(hits) == 1, [i.to_dict() for i in rep.issues]
    assert hits[0].level == "warning", hits[0].to_dict()
    assert hits[0].row_id == "0000", hits[0].to_dict()
    assert "stmt:9999" in hits[0].message, hits[0].message
    assert rep.checked["dependency_used_by_dangling"] == 1, rep.checked
    assert rep.checked["dependency_used_by_ok"] == 0, rep.checked
    # 只报不拦：它不是 error。
    assert [i for i in rep.errors if i.code == "dangling_dependency_used_by"] == []


def test_a_statement_use_point_that_is_in_the_register_is_clean(
        tmp_path: pathlib.Path) -> None:
    """正控：使用点在册 ⇒ 0 悬空、0 warning（判据不是"见谁都报"）。"""
    st = _store(tmp_path)
    row = S.Statement(stmt_id="0000", origin="own_result", kind="theorem",
                      label="引理 A", statement_full="设 G 是有限群；则引理 A 成立。",
                      proof_text="Proof. ……", quote_reason="夹具：自产结果",
                      status="active", created_at=TS)
    row.validate()
    with st.tx("statements", actor="test") as tx:
        tx.upsert("statements", row.to_dict())
    _dep(st, "0000", used_by="stmt:0000")
    rep = verify_all(st)
    assert [i for i in rep.issues if i.code == "dangling_dependency_used_by"] == []
    assert rep.checked["dependency_used_by_ok"] == 1, rep.checked
    assert rep.checked["dependency_used_by_dangling"] == 0, rep.checked


# ============================================================ b `doc:` 是另一个命名空间
def test_b_a_document_use_point_resolves_to_the_document_not_to_a_statement() -> None:
    """b：`doc:0000#lem:ergodic` 核 `documents`（含 claim），不是命题号。"""
    reading = DU.used_by_reading(
        [{"dep_id": "0000", "used_by": "doc:0000#lem:ergodic"}],
        statements=[{"stmt_id": "000001"}],
        documents=[{"doc_id": "0000", "claims": [{"claim_id": "lem:ergodic"}]}],
        experiments=[], relations=[])
    assert reading["checked"] is True, reading
    assert reading["counts"] == {"ok": 1, "dangling": 0, "unknown": 0, "unparsed": 0}, reading
    assert reading["dangling"] == [], reading

    # 反真空：documents 空（不核那个命名空间）⇒ 这条变成悬空。
    # 只有真去核 `documents` 才会 `ok`：把两个命名空间混起来就会假红。
    strict = DU.used_by_reading(
        [{"dep_id": "0000", "used_by": "doc:0000#lem:ergodic"}],
        statements=[{"stmt_id": "000001"}], documents=[], experiments=[], relations=[])
    assert strict["counts"]["dangling"] == 1, strict


def test_b_2_a_document_use_point_with_a_missing_claim_is_dangling() -> None:
    """b2：稿件在册、claim 不在 ⇒ 悬空（半截引用也要点名）。"""
    reading = DU.used_by_reading(
        [{"dep_id": "0000", "used_by": "doc:0000#claim-9"}],
        statements=[], documents=[{"doc_id": "0000", "claims": [{"claim_id": "claim-1"}]}],
        experiments=[], relations=[])
    assert reading["counts"]["dangling"] == 1, reading
    assert "claim-9" in reading["dangling"][0]["why"], reading["dangling"]


# ============================================================ c 旧写法 = 判不了
def test_c_a_legacy_paper_reference_is_unparsed_not_dangling_and_not_ok() -> None:
    """c：`paper/main.tex#prop:step`（2026-09 旧写法）⇒ `unparsed`（判不了）。"""
    reading = DU.used_by_reading(
        [{"dep_id": "0000", "used_by": "paper/main.tex#prop:step"}],
        statements=[{"stmt_id": "0000"}], documents=[], experiments=[], relations=[])
    assert reading["counts"]["unparsed"] == 1, reading
    assert reading["counts"]["dangling"] == 0, reading
    assert reading["counts"]["ok"] == 0, reading
    assert reading["unparsed"][0]["used_by"] == "paper/main.tex#prop:step"


def test_c_2_verify_reports_unparsed_as_one_named_warning(tmp_path: pathlib.Path) -> None:
    """c2：旧写法进 `verify_all` ⇒ 一条 `unparsed_dependency_used_by`（不是 15 条噪音）。"""
    st = _store(tmp_path)
    for i, used in enumerate(("paper/main.tex#a", "paper/main.tex#b")):
        _dep(st, f"{i:04d}", used_by=used)
    rep = verify_all(st)
    hits = [i for i in rep.issues if i.code == "unparsed_dependency_used_by"]
    assert len(hits) == 1, [i.to_dict() for i in rep.issues]
    assert "2 条" in hits[0].message, hits[0].message
    assert rep.checked["dependency_used_by_unparsed"] == 2, rep.checked
    assert rep.checked["dependency_used_by_dangling"] == 0, rep.checked


# ============================================================ d/e 三态
def test_d_unreadable_dependencies_is_unknown_not_zero() -> None:
    """d：`dependencies` 读不成 ⇒ 四个计数都是 `None`（不是 0 条）。"""
    reading = DU.used_by_reading(None, statements=[], documents=[],
                                 experiments=[], relations=[])
    assert reading["checked"] is False, reading
    assert reading["rows"] is None, reading
    for key, value in reading["counts"].items():
        assert value is None, (key, value, reading)
    assert reading["reason"], reading


def test_e_unreadable_target_table_is_unknown_not_dangling() -> None:
    """e：`statements` 表读不成 ⇒ 指到它的行记 `unknown`（不是悬空，也不是 0）。"""
    reading = DU.used_by_reading(
        [{"dep_id": "0000", "used_by": "stmt:0000"}],
        statements=None, documents=[], experiments=[], relations=[])
    assert reading["checked"] is True, reading
    assert reading["complete"] is False, reading
    assert reading["counts"]["unknown"] == 1, reading
    assert reading["counts"]["dangling"] == 0, reading
    assert reading["unknown"][0]["why"].startswith("statements"), reading["unknown"]


# ============================================================ f source_stmt_id 另数
def test_f_source_stmt_id_is_counted_separately_from_used_by() -> None:
    """f：`used_by` 与 `source_stmt_id` 是两个使用点（一个使用点、一个来源）。"""
    reading = DU.used_by_reading(
        [{"dep_id": "0000", "used_by": "doc:0000", "source_stmt_id": "9999"}],
        statements=[{"stmt_id": "0000"}], documents=[{"doc_id": "0000"}],
        experiments=[], relations=[])
    assert reading["counts"] == {"ok": 1, "dangling": 0, "unknown": 0, "unparsed": 0}, reading
    assert reading["source_counts"]["dangling"] == 1, reading
    assert reading["dangling"][0]["source"] is True, reading["dangling"]
