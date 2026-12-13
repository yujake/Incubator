# -*- coding: utf-8 -*-
"""③ 判据：D 的两张自写表在网页证据面上读得到，收工门那两格与行数同源。

## 病是什么（审计 `temp/audit-de/REPORT.md` §1.4 / §5 第 2 条）

`research_questions` 与 `search_requests` 是 D 唯一的两张自写台账（立题与提交缺口都落
在这里），可它们此前：

- 不在网页证据面（`webui/readers.py::_EVIDENCE_TABLES` 只有那几张）；
- 收工门只数行数（`research_question_rows`），而 D 的 brief 把
  `research_questions.status` / `waiting_request_ids` 写成「可核字段 / 算做完」
  （`specs/d.py`）—— 盘上有这两格，页面上与收工门上却都读不到。

于是「D 交没交、问题停在哪个状态、等待集对不对」在读数面上一句都答不出来（"做了却读
不出"）。

## 这一条判五件事

- a 正控：两张表各真写一行 ⇒ 证据面那两栏读得到（身份格与交差格一个不少），
  两栏的 `tri` 都是 `computed`；
- b 行形状：读出来的键集合 == `_TS_TYPES` 里 `ResearchQuestionRow` / `SearchRequestRow`
  的声明（类型面漏一个键，页面就把那一格读成"没读到"）；
- c 反真空：把 `research_questions` 从 `_EVIDENCE_TABLES` 摘掉 ⇒ 那一栏消失
  （证明 a 读到的就是这根接线，不是别的栏顺手带出来的）；
- d compact 档：首屏摘要仍给题面 / 状态 / 类别 / 在等哪几条，长字段（`related_*_ids` /
  `closest_snippets`）被省掉且记进 `rows_omitted`（"省了"能被点名，不是"没有"）；
- e 同源：收工门 `research_question_rows` 的条数 == 证据面 `research_questions` 的行数，
  `retrieval_attempts` 的 `rows`（表行数）== 证据面 `search_requests` 的行数，而它的
  `got` 只数 `done=True` 的那个子集（两个数不许互相顶替）。
"""

from __future__ import annotations

import pathlib

import pytest

from agentflow import closing as CL
from agentflow import schema as S
from agentflow.store import Store
from agentflow.webui import readers as RD

TS = "2026-12-11T00:00:00+08:00"


def _store(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


def _question(i: int, *, status: str = "open", waiting: list[str] | None = None) -> dict:
    return S.ResearchQuestion(
        question_id=f"{i:06d}", question=f"第 {i} 个研究问题（判据夹具）",
        related_concept_ids=[], related_relation_ids=[], evidence_lit_ids=[],
        waiting_request_ids=list(waiting or []), contradiction_relation_ids=[],
        contradiction_request_ids=[], relation_chain=[], status=status,
        kind="gap", gap_reason="夹具：缺口理由", notes="夹具", priority="medium",
        created_at=TS, updated_at=TS,
    ).to_dict()


def _request(i: int, *, done: bool = False, outcome: str | None = None,
             result_lit_ids: list[str] | None = None) -> dict:
    return S.SearchRequest(
        request_id=f"r-{i:06d}", timestamp=TS, topic=f"第 {i} 个检索题面",
        mode="topical", content_description="夹具：要什么", done=done, outcome=outcome,
        submitted_by="D", result_lit_ids=list(result_lit_ids or []), providers=["arxiv"],
        for_question_id="000001", priority="medium",
    ).to_dict()


def _write(st: Store, rows: list[dict], table: str) -> None:
    with st.tx(table, actor="test", note="d-tables") as tx:
        for row in rows:
            tx.upsert(table, row)


@pytest.fixture
def ws(tmp_path: pathlib.Path) -> Store:
    st = _store(tmp_path)
    _write(st, [
        _question(1, status="researching", waiting=["r-000001"]),
        _question(2, status="answered"),
        _question(3, status="dropped"),
    ], "research_questions")
    _write(st, [
        _request(1), _request(2, done=True, outcome="ok", result_lit_ids=["000001"]),
        _request(3, done=True, outcome="all_rejected"),
    ], "search_requests")
    return st


def test_a_the_evidence_face_reads_both_tables(ws: Store) -> None:
    """a 正控：两张表各真写一行 ⇒ 证据面两栏读得到（交差格一个不少）。"""
    ev = RD.evidence_chain(ws.root)
    for column in ("research_questions", "search_requests"):
        assert ev[f"{column}_tri"] == RD.TRI_COMPUTED, (
            f"{column} 的三态是 {ev[f'{column}_tri']!r} —— 表文件在盘上就该是 computed"
            f"（not_applicable 只用于'还没落过盘'）")
        assert len(ev[column]) == 3, (column, ev[column])

    questions = {row["question_id"]: row for row in ev["research_questions"]}
    assert questions["000001"]["status"] == "researching", questions["000001"]
    assert questions["000001"]["status_word"] == "研究中", questions["000001"]
    assert questions["000001"]["waiting_request_ids"] == ["r-000001"], questions["000001"]
    assert questions["000001"]["gap_reason"], questions["000001"]

    requests = {row["request_id"]: row for row in ev["search_requests"]}
    assert requests["r-000002"]["done"] is True and requests["r-000002"]["outcome"] == "ok"
    assert requests["r-000001"]["done"] is False, requests["r-000001"]
    assert requests["r-000001"]["topic"] and requests["r-000001"]["mode"], requests["r-000001"]
    # 分页读数也要把这两栏算进去（页面按 rows_total 说"一共几行"）。
    assert ev["rows_total"]["research_questions"] == 3, ev["rows_total"]
    assert ev["rows_total"]["search_requests"] == 3, ev["rows_total"]


@pytest.mark.parametrize("name", ("ResearchQuestionRow", "SearchRequestRow"))
def test_b_the_row_shape_is_declared_in_the_types(ws: Store, name: str) -> None:
    """b 行形状：读出来的键集合 == `_TS_TYPES` 声明（漏一个键 = 页面读成"没读到"）。"""
    ev = RD.evidence_chain(ws.root)
    column = {"ResearchQuestionRow": "research_questions",
              "SearchRequestRow": "search_requests"}[name]
    got = set(ev[column][0])

    declared: set[str] | None = None
    for type_name, _source, fields in RD._TS_TYPES:
        if type_name == name:
            declared = {str(f[0]).rstrip("?") for f in fields}
            assert not any(str(f[0]).endswith("?") for f in fields), (
                "行一级的类型里不该有可选键：后端对这一栏是原样给全的")
    assert declared is not None, f"`_TS_TYPES` 里没有 {name}"
    assert got == declared, (
        f"{name} 的行键与声明对不上：多 {sorted(got - declared)} / "
        f"少 {sorted(declared - got)}")

    view = next(fields for type_name, _s, fields in RD._TS_TYPES
                if type_name == "EvidenceView")
    keys = {str(f[0]) for f in view}
    assert {column, f"{column}_tri"} <= keys, sorted(keys)


def test_c_dropping_the_wiring_makes_the_column_disappear(
        ws: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    """c 反真空：摘掉接线 ⇒ 那一栏消失（不是"别的栏顺手带出来的"）。"""
    kept = tuple(t for t in RD._EVIDENCE_TABLES if t[0] != "research_questions")
    assert len(kept) == len(RD._EVIDENCE_TABLES) - 1, RD._EVIDENCE_TABLES
    monkeypatch.setattr(RD, "_EVIDENCE_TABLES", kept)

    ev = RD.evidence_chain(ws.root)
    assert "research_questions" not in ev and "research_questions_tri" not in ev
    # 同一趟里另一栏还在：这是"这一栏没了"，不是"整面没读成"。
    assert "search_requests_tri" in ev and ev["tri"] != RD.TRI_UNREADABLE, ev["tri"]


def test_d_the_compact_face_names_what_it_dropped(ws: Store) -> None:
    """d compact 档：交差格仍在，长字段被省掉且记进 `rows_omitted`。"""
    ev = RD.evidence_chain(ws.root, compact=True)
    q = ev["research_questions"][0]
    for key in ("question_id", "question", "status", "status_word", "kind",
                "waiting_request_ids", "gap_reason"):
        assert key in q, (key, sorted(q))
    dropped_q = ev["rows_omitted"].get("research_questions") or []
    assert "related_concept_ids" in dropped_q, ev["rows_omitted"]

    r = ev["search_requests"][0]
    for key in ("request_id", "topic", "mode", "done", "outcome", "attempts",
                "result_lit_ids", "located", "refutation"):
        assert key in r, (key, sorted(r))
    dropped_r = ev["rows_omitted"].get("search_requests") or []
    assert "closest_snippets" in dropped_r, ev["rows_omitted"]

    # 全字段档照旧给全（同一份读模型，`?full=1` 不是第二套读法）。
    full = RD.evidence_chain(ws.root, compact=False)
    assert "related_concept_ids" in full["research_questions"][0]
    assert "closest_snippets" in full["search_requests"][0]


def test_e_the_closing_cells_share_the_row_count(ws: Store) -> None:
    """e 同源：收工门那两格的数与证据面同一张表的行数是同一个数。"""
    ev = RD.evidence_chain(ws.root)
    rows = {"research_questions": len(ev["research_questions"]),
            "search_requests": len(ev["search_requests"])}
    assert rows == {"research_questions": 3, "search_requests": 3}, rows

    got_q, detail_q = CL._leg_reading(ws, "research_question_rows", ws.root)
    assert got_q == rows["research_questions"], (got_q, detail_q)
    assert detail_q["rows"] == rows["research_questions"], detail_q
    assert detail_q["source"] == 'store.rows("research_questions")', detail_q
    # D 的 brief 说的那两格「可核」：状态分布与在等哪几条，现在都在明细里。
    assert detail_q["status_counts"] == {"researching": 1, "answered": 1,
                                         "dropped": 1}, detail_q
    assert detail_q["finished_rows"] == 2, detail_q
    assert detail_q["waiting_rows"] == 1, detail_q
    assert detail_q["waiting"][0]["waiting_request_ids"] == ["r-000001"], detail_q

    got_a, detail_a = CL._leg_reading(ws, "retrieval_attempts", ws.root)
    # 分子只数做过的（`done=True`）；表行数是另一个数，两者不许互相顶替。
    assert got_a == 2, (got_a, detail_a)
    assert detail_a["rows"] == rows["search_requests"], detail_a
    assert detail_a["source"] == 'store.rows("search_requests")', detail_a
