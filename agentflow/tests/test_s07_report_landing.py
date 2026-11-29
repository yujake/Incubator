# -*- coding: utf-8 -*-
"""S-07 的判据：D 的 `write_report` 的落点 —— 有调用、台账里有没有那一行，必须看得见。

## 2026-11-22 `A-0c-2` CONTRACT-DRESEARCH 之后（本文件改写）

改前的裁定是 `44 J-01`「只加读数、不改硬契约」：`schema.REPORT_KINDS` 全是 C 的分析器
档位、`WRITE_SETS["D"]` 里也没有 `analysis_reports` ⇒ 读数只能结构性地说 `landed=0`。
业主授权"改硬契约先斩后奏"之后，落点落在 `documents`：`kind=research`
（词表真身 `schema.DOC_KINDS` / `schema.RESEARCH_DOC_KIND`，写侧
`agent_d.write_report` → `doc_tools.record_research_report`）。

于是这一格从"结构性为 0"变成真的去数：

| # | 判据 |
|---|---|
| a | 造 N 条 D/`write_report` 终态行 + 0 份 `documents` 研究稿 ⇒ `calls=N`、`landed=0`（红） |
| b | 再加一份 `kind=research` 的 `documents` 行 ⇒ `landed=1`、`landing_tables=["documents"]`（绿） |
| c | 反真空：把 `schema.DOC_KINDS` 里的那一档摘掉 ⇒ `kind_writable=False`、`landing_tables=[]`、note 逐字说「没有落点」（判据真的在读词表，不是照抄一句 True） |
| d | 三态：`tasks` / `documents` 读不出来 ⇒ `checked=False` + 理由（"没查成"不折成 0） |
| e | 口径必须印在读数里（`caliber`：数的是 `tasks` 台帐行、权威读数是事件重放） |

判据 b 的"绿"不是"程序没报错"，而是"台账里真的多了那一行"—— 所以夹具直接往
`documents` 里写一行（写侧的那条路由 `tests/test_d_report_has_a_ledger_row.py` 钉）。
"""
from __future__ import annotations

import pathlib

import pytest

from agentflow import schema as S
from agentflow.agent_d._support import report_landing_reading
from agentflow.store import Store


def _store(tmp_path: pathlib.Path, *, d_calls: int = 0,
           reports: int = 0) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    for i in range(d_calls):
        with st.tx("tasks", actor="test", note="s07") as tx:
            tx.upsert("tasks", {
                "task_id": f"t-{i + 1:04d}", "role": "D", "action": "write_report",
                "called_by": "M", "parent_task_id": None, "depth": 2, "input_key": f"k{i}",
                "status": "done", "outcome": "ok", "refusal_reason": None, "instance": "",
                "detail": "写了报告", "error": None,
                "started_at": "2026-01-01T00:00:00+00:00",
                "ended_at": "2026-01-01T00:00:01+00:00", "tokens": 0, "usd": 0.0,
                "artifacts": ["manuscripts/D/t-0001.md"], "inputs": [],
            }, note="s07")
    for i in range(reports):
        with st.tx("documents", actor="test", note="s07") as tx:
            tx.upsert("documents", {
                "doc_id": f"{i:06d}", "kind": S.RESEARCH_DOC_KIND,
                "title": "D 初步研究报告", "markdown_path": f"manuscripts/D/{i:06d}-research.md",
                "sections": [], "claims": [], "open_problems": ["夹具：本轮未进入研究步骤"],
                "status": "draft", "revision": 1, "created_by": "agent-D",
                "created_at": "2026-01-01T00:00:00+00:00",
                "updated_at": "2026-01-01T00:00:00+00:00",
            }, note="s07")
    return st


# ============================================================ a 有调用、没有落点
def test_a_a_call_without_a_ledger_row_is_visible_and_red(tmp_path: pathlib.Path):
    """a：3 次调用、0 份研究稿 ⇒ `calls=3` / `landed=0` / 词表允许落（`kind_writable=True`）。

    与改前那个版本的差别就是最后一条：落点不再是"结构上没有"，而是"这一趟真的没落行"
    —— 一个是说不了话，一个是说了话（`有产物无台账`），两者不许折平。
    """
    st = _store(tmp_path, d_calls=3)
    got = report_landing_reading(st)
    assert got["checked"] is True, got
    assert got["calls"] == 3, got
    assert got["landed"] == 0 and got["landed_rows"] == 0, got
    assert got["kind_writable"] is True, got
    assert got["landing_tables"] == ["documents"], got
    assert got["task_ids"] == ["t-0001", "t-0002", "t-0003"], got
    assert "现在有落点" in got["note"], got["note"]
    # 没有落点不是"没写报告"：调用数 > 0 而落点数 0，两件事分得开
    assert got["calls"] > got["landed"], got


# ============================================================ b 落了一行
def test_b_a_ledger_row_shows_up_in_the_reading(tmp_path: pathlib.Path):
    """b：`documents` 里有一份 `kind=research` 的行 ⇒ `landed=1` 且点名那个路径。"""
    st = _store(tmp_path, d_calls=1, reports=2)
    got = report_landing_reading(st)
    assert got["checked"] is True and got["calls"] == 1, got
    assert got["landed"] == 2 and got["landed_rows"] == 2, got
    assert got["paths"] == ["manuscripts/D/000000-research.md",
                           "manuscripts/D/000001-research.md"], got
    assert got["landing_tables"] == ["documents"] and got["kind_writable"] is True, got


def test_b2_a_non_research_document_does_not_count_as_the_reports_landing(
        tmp_path: pathlib.Path):
    """b2（反混算）：G 的 `note`/`paper` 稿件不算 D 的报告落点。"""
    st = _store(tmp_path, d_calls=2)
    with st.tx("documents", actor="test", note="s07") as tx:
        tx.upsert("documents", {
            "doc_id": "000009", "kind": "note", "title": "G 的便条",
            "markdown_path": "manuscripts/G/000009.md",
            "sections": [],
            # `kind=note` 仍要断言（"没有断言的稿件不是稿件"对 G 一个字都不放宽）
            "claims": [{"claim_id": "c-1", "section": "s", "text": "便条里的一句话",
                        "evidence_kind": "heuristic", "citations": ["rel:000001"]}],
            "open_problems": [],
            "status": "draft", "revision": 1, "created_by": "agent-G",
            "created_at": "2026-01-01T00:00:00+00:00",
            "updated_at": "2026-01-01T00:00:00+00:00",
        }, note="s07")
    got = report_landing_reading(st)
    assert got["landed"] == 0, got
    assert got["checked"] is True, got


# ============================================================ c 反真空
def test_c_removing_the_kind_from_the_vocabulary_turns_the_reading_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch):
    """c（反真空）：把 `research` 从 `schema.DOC_KINDS` 摘掉 ⇒ 落点结构性不存在。

    这是"这一格真的在读词表"的唯一证据：只把常量改成一句写死的 `True`，这条必红。
    """
    st = _store(tmp_path, d_calls=1, reports=1)
    assert report_landing_reading(st)["kind_writable"] is True          # 先绿
    monkeypatch.setattr(S, "DOC_KINDS", ("survey", "paper", "note"))
    got = report_landing_reading(st)
    assert got["kind_writable"] is False, got
    assert got["landing_tables"] == [], got
    assert "没有落点" in got["note"], got["note"]
    # `documents` 里那一行还在（这一条判据只改"能不能落"的读数，不改盘上数据）
    assert got["landed"] == 1, got


# ============================================================ d 三态
def test_d_the_reading_admits_when_it_could_not_be_taken(tmp_path: pathlib.Path):
    """d：表读不出来 ⇒ `checked=False` + 理由（"没查成"不许折成"没有调用 / 没有落点"）。"""
    class _Broken:
        def rows(self, table):
            raise OSError("表读不出来")

    got = report_landing_reading(_Broken())
    assert got["checked"] is False and "读不出来" in got["reason"], got
    assert got["calls"] == 0 and got["landed"] == 0, got

    class _DocsBroken:
        def rows(self, table):
            if table == "documents":
                raise OSError("documents 表坏了")
            return []

    got2 = report_landing_reading(_DocsBroken())
    assert got2["checked"] is False and "documents 表坏了" in got2["reason"], got2


# ============================================================ e 口径
def test_e_the_reading_carries_its_own_caliber(tmp_path: pathlib.Path):
    """e：口径必须印在读数里（2026-10-02 主控现场更正）。

    这条读数数的是 `tasks` 台账的落盘行，而权威读数是 `sessions/*.jsonl` 的
    `events` 重放 —— 两个口径的数差得很远（实测某工作区 `tasks.json` 2 行、
    同目录 `events.jsonl` 1161 行）。没有口径的数字必然被拿去互相比，那是错的用法。
    """
    got = report_landing_reading(_store(tmp_path, d_calls=1))
    assert "caliber" in got, "读数没带口径 ⇒ 读的人只能猜它数的是什么"
    caliber = got["caliber"]
    assert "tasks" in caliber and "events" in caliber, caliber
    assert "重放" in caliber and "不许互相比" in caliber, caliber

    class _Broken:
        def rows(self, table):
            raise OSError("表读不出来")

    assert "caliber" in report_landing_reading(_Broken()), "读不成的那一格也要带口径"
