"""② 判据：C 的分析报告在网页证据面上读得到（审计 `temp/audit-mabc/REPORT.md` §4.4 的 C-4）。

## 病是什么

`analysis_reports` 是 C 的主产出：每个 ok 的分析动作都会 `persist()` 一行
（`agent_c/core.py` 的 `_report` → `agent_c/_support.py` 的 `AnalysisReport.persist`）。
而网页证据面（`webui/readers.py::_EVIDENCE_TABLES`）此前一栏都没有它 —— 页面上只能
从「产物」那一面看到 `ARTIFACTS.jsonl` 里的文件名，看不到报告身份（报告号 / 种类 /
摘要 / 落在哪份稿上）。收工门与 CLI 读得到、网页读不到，这就是"做了却读不出"。

## 这一条判四件事

- a 正控：真 `persist()` 一份报告 ⇒ 证据面那一栏读得到它（`report_id` / `kind` /
  `summary` / `markdown_path`），且 `analysis_reports_tri` 是 `computed`；
- b 行形状：读出来的键集合 == `_TS_TYPES` 里 `AnalysisReportRow` 声明的键
  （类型面漏一个键，页面就会把那一格读成"没读到"；多一个键则是凭空声明）；
- c 反真空：把 `analysis_reports` 从 `_EVIDENCE_TABLES` 里摘掉 ⇒ 这一栏消失
  （证明 a 读到的就是这个接线，不是别的栏顺手带出来的）；
- d compact 档：首屏摘要档仍给报告号 / 种类 / 摘要，`payload` / `params` 被省掉且
  记进 `rows_omitted`（"省了"能被点名，不是"没有"）。

## 为什么用真 `persist()` 而不是手写一行

手写一行只能证明"这张表能被读"；这一栏存在的理由是"C 的产出能被读"。演示数据集的
10 概念 / 15 关系上 `AgentC.hottest()` 会走 `_report` 的产出即登记那一支
（业主 2026-10-12 裁定 CS-10 ②）⇒ 这条判据从写侧一路核到网页面。
"""

from __future__ import annotations

from pathlib import Path

import pytest

from agentflow import agent_c as _agent_c
from agentflow.store import Store
from agentflow.webui import readers as RD

from demo_dataset_helper import build_demo


@pytest.fixture
def demo(tmp_path: Path) -> Store:
    """演示数据集：10 概念 / 15 关系（`tests/demo_dataset_helper.py`）。"""
    return Store(build_demo(tmp_path / "demo"))


def _one_report(store: Store) -> dict:
    """真 `persist()` 一份 `hottest` 报告，返回那一行（分析器产出即登记）。"""
    rep = _agent_c.AgentC(store).hottest(top_n=3, request="统计最热门的 3 个概念")
    assert rep.report_id, (
        "C 的 ok 报告应当产出即登记（`agent_c/core.py` 的 `_report`）—— "
        "这一条判据的前提没成立")
    rows = [dict(r) for r in store.rows("analysis_reports")]
    assert [r["report_id"] for r in rows] == [rep.report_id], rows
    return rows[0]


def test_a_the_evidence_face_reads_the_report_c_really_landed(demo: Store) -> None:
    """②-a 正控：真落一份报告 ⇒ 证据面那一栏读得到它（身份格一个不少）。"""
    row = _one_report(demo)
    ev = RD.evidence_chain(demo.root)

    assert ev["analysis_reports_tri"] == RD.TRI_COMPUTED, (
        f"这一栏的三态是 {ev['analysis_reports_tri']!r} —— 表文件在盘上就该是 computed"
        f"（`not_applicable` 只用于'还没落过盘'）")
    rows = ev["analysis_reports"]
    assert len(rows) == 1, rows
    got = rows[0]
    assert got["report_id"] == row["report_id"], (got, row)
    assert got["kind"] == "hottest", got
    assert got["summary"] == row["summary"] and got["summary"].strip(), got
    # 「落在哪份稿上」是这一栏存在的理由之一（页面上只能从产物面看到文件名）。
    assert got["markdown_path"] == row["markdown_path"], (got, row)
    assert (demo.root / str(got["markdown_path"])).is_file(), got
    assert got["created_by"] == row["created_by"], (got, row)


def test_b_the_row_shape_is_declared_in_the_types(demo: Store) -> None:
    """②-b 行形状：读出来的键集合 == `_TS_TYPES` 里 `AnalysisReportRow` 的声明。"""
    _one_report(demo)
    ev = RD.evidence_chain(demo.root)
    got = set(ev["analysis_reports"][0])

    declared: set[str] | None = None
    for name, _source, fields in RD._TS_TYPES:
        if name == "AnalysisReportRow":
            declared = {str(f[0]).rstrip("?") for f in fields}
            assert not any(str(f[0]).endswith("?") for f in fields), (
                "行一级的类型里不该有可选键：后端对这一栏是原样给全的")
    assert declared is not None, (
        "`_TS_TYPES` 里没有 `AnalysisReportRow` —— 证据面加了一栏却没有类型声明，"
        "`types.ts` 与页面都读不到它的形状")
    assert got == declared, (
        f"行键与声明对不上：多 {sorted(got - declared)} / 少 {sorted(declared - got)}")

    # `EvidenceView` 也必须真的长出这一栏（页面按它取数组与三态）。
    view = next(fields for name, _s, fields in RD._TS_TYPES if name == "EvidenceView")
    keys = {str(f[0]) for f in view}
    assert {"analysis_reports", "analysis_reports_tri"} <= keys, sorted(keys)


def test_c_dropping_the_wiring_makes_the_column_disappear(
        demo: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    """②-c 反真空：摘掉接线 ⇒ 这一栏消失（不是"别的栏顺手带出来的"）。"""
    _one_report(demo)
    kept = tuple(t for t in RD._EVIDENCE_TABLES if t[0] != "analysis_reports")
    assert len(kept) == len(RD._EVIDENCE_TABLES) - 1, RD._EVIDENCE_TABLES
    monkeypatch.setattr(RD, "_EVIDENCE_TABLES", kept)

    ev = RD.evidence_chain(demo.root)
    assert "analysis_reports" not in ev, sorted(ev)[:20]
    assert "analysis_reports_tri" not in ev, sorted(ev)[:20]
    # 同一次读取里别的栏还在：这是"这一栏没了"，不是"整面没读成"。
    assert "statements_tri" in ev and ev["tri"] != RD.TRI_UNREADABLE, ev["tri"]


def test_d_the_compact_face_still_shows_the_identity_and_names_what_it_dropped(
        demo: Store) -> None:
    """②-d compact 档：报告号 / 种类 / 摘要仍在，`payload` 被省掉且记进 `rows_omitted`。"""
    _one_report(demo)
    ev = RD.evidence_chain(demo.root, compact=True)
    rows = ev["analysis_reports"]
    assert len(rows) == 1, rows
    got = rows[0]
    for key in ("report_id", "kind", "summary", "markdown_path", "created_by"):
        assert key in got, (key, sorted(got))
    # 大字段在首屏摘要档省掉 —— 省了要能被点名（"省了"不是"没有"）。
    assert "payload" not in got and "params" not in got, sorted(got)
    dropped = ev["rows_omitted"].get("analysis_reports") or []
    assert "payload" in dropped and "params" in dropped, ev["rows_omitted"]
    # 全字段档照旧给全（同一份读模型，`?full=1` 不是第二套读法）。
    full = RD.evidence_chain(demo.root, compact=False)
    assert "payload" in full["analysis_reports"][0], sorted(full["analysis_reports"][0])
