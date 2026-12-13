# -*- coding: utf-8 -*-
"""① 手工发现生成后四键全在：`axis` / `verbatim_quote` / `suggestion` / `line`。

## 现场（`temp/audit-hvls/REPORT.md` §5①，只读审计）

- `my-research-1` 的 15 条不合格式发现全部是手工判词（`[manual]`），12 条空引文、
  2 条空轴、1 条空修法；全盘手工 263 行里 69 空引文 / 4 空轴 / 6 空修法 / 9 无行号无理由；
- 根因在产出侧：`review.record_finding` 把四格写成可选、实现只补 `maths`
  （`review_tools.py` 的 `record_finding`），引文 >20 词还会被
  `schema.ReviewFinding.validate()` 硬拒（真机 12 次）；H 的工具面没有修补口
  （无 `table.update`、无 `fs.*`）⇒ 缺格永久无法补。

## 修法与判据（成对）

修在产出侧，G10 的判据一个字不动：四格走 `_manual_gate_cells`（`axis` / 最小修法按
kind 读 `_FOUR_GATE_KEYS_OF_KIND`，引文截断并加 `…`，行号从被审正文现定位）。
本文件钉三件事：

| # | 判据 | 反真空 |
|---|---|---|
| a | 只给必填五键 + 一条 >20 词的引文 ⇒ 四格全在、引文截到 ≤20 词且带 `…`、G10 pass | 把 `_manual_gate_cells` 换回旧行为（只补 maths）⇒ 同一批产出的缺口计数回来、G10 红 |
| b | 正文里找不到引文 ⇒ `line=None` + 非空理由（三态第三态），不留空 | 把理由摘掉（写空串）⇒ G10 把行号读成"缺字段"并红 |
| c | 没有正文 ⇒ `line=None` + "没读到正文"的理由（不是空串、也不是假行号） | 同上 |
"""

from __future__ import annotations

import pytest

from agentflow import gates as G
from agentflow import schema as S
from agentflow.store import Store
from agentflow.tools import review_tools as RV

from conftest import TS, write_paper

DOC = "0000"

#: 22 词、且逐字出现在正文第 3 行 —— 用来同时判"截断"与"行号现定位"。
LONG_QUOTE = ("alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi "
              "omicron pi rho sigma tau upsilon phi chi")

BODY = (
    "\\documentclass{article}\n"
    "\\begin{document}\n"
    f"{LONG_QUOTE}\n"
    "\\end{document}\n"
)


def _seed(store: Store, *, body: str | None = BODY) -> None:
    if body is not None:
        write_paper(store, body)
    row = S.Document(
        doc_id=DOC, kind="paper", title="手工四键探针稿", markdown_path=None,
        claims=[{
            "claim_id": "claim-1", "section": "主要结果", "text": "谱落在区间内。",
            "evidence_kind": "heuristic", "citations": ["lit:0000"],
            "is_negative": False, "negation_kind": None,
        }],
        status="draft", review_rounds=0, created_at=TS, updated_at=TS,
    ).to_dict()
    with store.tx("documents", actor="fixture", note="fixture") as tx:
        tx.upsert("documents", row)


def _record(store: Store, **over: object) -> dict:
    args = {
        "doc_id": DOC,
        "kind": "scope_drift",
        "target": "section:2",
        "message": "越出命题范围：这一节写了台账里的内部工序",
        "evidence": "正文第 3 行逐字：alpha beta gamma …",
        "verbatim_quote": LONG_QUOTE,
    }
    args.update(over)
    return RV.record_finding(store, **args)


def _row(store: Store, finding_id: str) -> dict:
    return next(dict(r) for r in store.rows("review_findings")
                if str(r["finding_id"]) == finding_id)


def _g10(rows: list[dict]):
    return G.gate_g10(G.GateContext.build(None, findings=list(rows)))


# ============================================================ a 正控：四格全在

def test_a_only_five_required_keys_still_produce_all_four_gate_cells(store: Store):
    """只给必填五键 + 一条超长引文 ⇒ axis / 引文 / 最小修法 / 行号全在，G10 pass。"""
    _seed(store)
    out = _record(store)                 # 没有 axis / suggestion / line
    row = _row(store, out["finding_id"])

    default_axis, _maths, default_suggestion = RV._FOUR_GATE_KEYS_OF_KIND["scope_drift"]
    assert row["axis"] == default_axis, row
    assert row["suggestion"] == default_suggestion, row
    # 引文：>20 词不再硬拒，截到 ≤20 词且以 … 标记（标记 = 省略号，不重写不概括）
    assert row["verbatim_quote"].endswith("…"), row["verbatim_quote"]
    assert G._quote_word_count(row["verbatim_quote"]) <= 20, row["verbatim_quote"]
    assert row["verbatim_quote"].startswith("alpha beta gamma"), row["verbatim_quote"]
    # 行号：正文第 3 行逐字命中（引文被截过，`_locate_quote` 去掉 … 后仍找得到）
    assert row["line"] == 3, row
    assert row["line_unavailable_reason"] == "", row

    got = _g10([row])
    assert got.verdict == "pass", (got.verdict, got.reason, got.counts)
    assert got.counts["不合格式"] == 0, got.counts


def test_a2_no_quote_falls_back_to_the_target_locator_not_a_blank(store: Store):
    """连引文都没给（只给必填五键）⇒ 引文退到 target 定位符，四格仍然全在。"""
    _seed(store)
    out = RV.record_finding(
        store, doc_id=DOC, kind="scope_drift", target="section:2",
        message="越出命题范围：这一节写了台账里的内部工序",
        evidence="正文第 3 节与命题不符",
    )
    row = _row(store, out["finding_id"])
    assert row["verbatim_quote"] == "section:2", row["verbatim_quote"]
    assert row["axis"] and row["suggestion"], row
    assert row["line"] is None and row["line_unavailable_reason"], row
    got = _g10([row])
    assert got.verdict == "pass", (got.verdict, got.reason, got.counts)


def test_a_anti_vacuum_removing_the_fill_brings_the_gap_count_back(
    store: Store, monkeypatch: pytest.MonkeyPatch,
):
    """反真空：把 `_manual_gate_cells` 换回旧行为（只补 maths）⇒ 缺口计数回来、G10 红。"""
    _seed(store)

    def _old_cells(kind, **kw):
        return {
            "axis": "",
            "suggestion": "",
            "verbatim_quote": str(kw.get("verbatim_quote") or ""),
            "line": None,
            "line_unavailable_reason": "",
        }

    monkeypatch.setattr(RV, "_manual_gate_cells", _old_cells)
    # 旧行为对 >20 词是硬拒（那是另一条缺口，判在 a 正控里）；这条反真空要复现的是
    # "另外三格空着" ⇒ 用一条合法长度的引文，别让 schema 的硬拒先把它拦掉。
    out = _record(store, verbatim_quote="alpha beta gamma")
    row = _row(store, out["finding_id"])
    assert not row["axis"] and not row["suggestion"] and row["line"] is None, row

    got = _g10([row])
    assert got.verdict == "fail", (got.verdict, got.reason, got.counts)
    assert got.counts["不合格式"] >= 1, got.counts
    evidence = "".join(str(f.get("evidence")) for f in got.findings)
    for cell in ("轴(axis)", "行号(line)", "最小修法(suggestion"):
        assert cell in evidence, (cell, evidence)


# ============================================================ b 正文在但引文不在

def test_b_a_quote_not_in_the_body_gets_a_non_empty_reason_not_a_blank(
    store: Store,
):
    """读到正文、但引文逐字找不到 ⇒ `line=None` + 非空理由（不猜一个数字）。"""
    _seed(store, body=(
        "\\documentclass{article}\n\\begin{document}\n"
        "这一份正文里没有那句引文。\n\\end{document}\n"
    ))
    out = _record(store, verbatim_quote="这句引文不在正文里")
    row = _row(store, out["finding_id"])
    assert row["line"] is None, row
    assert str(row["line_unavailable_reason"]).strip(), row
    assert "定位不到" in row["line_unavailable_reason"], row["line_unavailable_reason"]
    # 三态里的"拿不到 + 有理由"在 G10 里算有东西（不是"缺行号"）
    got = _g10([row])
    assert got.verdict == "pass", (got.verdict, got.reason, got.counts)


# ============================================================ c 没有正文

def test_c_no_body_writes_the_read_failure_reason_not_a_blank(store: Store):
    """没有正文 ⇒ `line=None` + "没读到正文"的理由（空串会被 G10 读成产出方漏写）。"""
    _seed(store, body=None)
    out = _record(store, verbatim_quote="这一句话没有正文可定位")
    row = _row(store, out["finding_id"])
    assert row["line"] is None, row
    assert str(row["line_unavailable_reason"]).strip(), row
    assert "没有可审的论文" in row["line_unavailable_reason"], row["line_unavailable_reason"]
    got = _g10([row])
    assert got.verdict == "pass", (got.verdict, got.reason, got.counts)


# ============================================================ d 反真空：理由被摘掉

def test_d_anti_vacuum_a_blank_reason_is_read_as_a_missing_line_cell(
    store: Store, monkeypatch: pytest.MonkeyPatch,
):
    """反真空：把行号理由也摘成空串 ⇒ G10 必须把行号读成"缺字段"并红。"""
    _seed(store, body=None)

    def _no_reason(kind, **kw):
        return {
            "axis": RV._FOUR_GATE_KEYS_OF_KIND["scope_drift"][0],
            "suggestion": RV._FOUR_GATE_KEYS_OF_KIND["scope_drift"][2],
            "verbatim_quote": "这一句话没有正文可定位",
            "line": None,
            "line_unavailable_reason": "",
        }

    monkeypatch.setattr(RV, "_manual_gate_cells", _no_reason)
    out = _record(store, verbatim_quote="这一句话没有正文可定位")
    row = _row(store, out["finding_id"])
    got = _g10([row])
    assert got.verdict == "fail", (got.verdict, got.reason, got.counts)
    assert any("行号(line)" in str(f.get("evidence")) for f in got.findings), got.findings
