# -*- coding: utf-8 -*-
"""判据：未处理文献上已经有关系，是「源拿到了、还没处理」的正常状态（业主 2026-12-12 裁定）。

## 裁定的原话

「显然这是源拿到文献未处理的情况，应当正确保留未处理，且新工作区可视情况单派 B 处理」

于是判据分三段，缺一段这条口径就是假的：

1. 正控：来自合法写路（B 的预算停止 / 候选期抽读）的未处理文献，关系可以留着 ——
   `verify.lit_not_processed` 报 warning（不是 error），读数 `unprocessed_literature`
   点名它是哪一篇、它属于哪条写路、游标抽到哪、关系什么时候建的。
2. 反真空：两条机器证据都没有（关系写在读之前）仍然报 error —— 放宽判据不等于
   把闸整个拆掉。
3. 正控（处理路是通的）：同一篇续抽完成之后 `processed` 翻真、读数里消失。
   第二条与第三条都用了真的产品路径（B 的 `run_once` + `LLMExtractor`，模型客户端
   是夹具替身），不是手写 `processed=true`。

## 为什么只认机器证据

`unprocessed_reason` 是自由文本：它可以写得很像证据，但证明不了「读过」。判据只认
两样机器写下的东西 —— `literature.extract_resume`（预算停止支的续跑游标，由
`agent_b.budgeted_extract.mark_unfinished` 写）与 `download.note` 里的候选期抽读回执
（`tools/search_tools._mark_read_fulltext` 写）。
"""
from __future__ import annotations

import json
import re

from agentflow import extractbudget as EB
from agentflow.agent_b import AgentB
from agentflow.extract import DocumentText
from agentflow.llm import LLMExtractor
from agentflow.tools.conductor_tools import _queue_backlog
from agentflow.verify import verify_all

from conftest import add_literature, sync_counters

LIT = "000000"

#: 把一页撑到「一块正好一页」（`LLMExtractor` 的 `chunk_chars` 下限是 1000）。
_FILL = "".join(f"第{k}句填充文本，用来让这一页占满一个抽取块。" for k in range(26))


def _quote(page: int) -> str:
    """第 `page` 页那句逐字引文（关系的 `quote` 必须能在原文里找到）。"""
    return f"第 {page} 页的截面 volume 与中心截面有关。"


def _page(page: int) -> str:
    return f"第 {page} 页：本节给出中心截面的一个术语。{_quote(page)}{_FILL}"


def _pages(count: int = 3) -> list[str]:
    return [_page(i) for i in range(1, count + 1)]


class _Clock:
    """假钟：判据把时间推过去，而不是睡过去（R5）。"""

    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t

    def advance(self, sec: float) -> None:
        self.t += float(sec)


class _Client:
    """一次 `complete` = 一次模型调用：拨钟 60 秒，回该页的 payload。"""

    def __init__(self, clock: _Clock) -> None:
        self.clock = clock
        self.calls: list[int] = []

    def complete(self, prompt: str) -> str:
        got_body = re.search(r"--- BEGIN DOCUMENT ---(.*?)--- END DOCUMENT ---",
                             prompt or "", re.S)
        body = got_body.group(1) if got_body else (prompt or "")
        got = re.search(r"<<<PAGE (\d+)>>>", body)
        page = int(got.group(1)) if got else 0
        self.calls.append(page)
        self.clock.advance(60.0)
        return json.dumps(
            {
                "concepts": [
                    {"name": f"section-{page}",
                     "definition": f"概念（section-{page}）：第 {page} 页的术语。",
                     "page": page},
                    {"name": "section",
                     "definition": f"概念（section）：第 {page} 页给出的定义。",
                     "page": page},
                ],
                "relations": [
                    {"concept_names": [f"section-{page}", "section"],
                     "quote": _quote(page),
                     "description": f"第 {page} 页把 section 与 section-{page} 连起来。",
                     "page_range": {"start": page, "end": page}},
                ],
            },
            ensure_ascii=False,
        )


def _workspace(store, pages: list[str]) -> None:
    text = "\n".join(pages)
    path = store.library / "paper.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    add_literature(store, LIT, title="Unprocessed probe paper", path="paper.txt",
                   download={"status": "ok", "http_status": 200, "bytes": len(text),
                             "sha256": None, "error": None, "url": "local",
                             "fulltext": "ok"})
    sync_counters(store)


def _agent(store, pages: list[str], *, clock: _Clock, client: _Client,
           budget_sec: float) -> AgentB:
    """一个真的 `AgentB`：真抽取器（`LLMExtractor`）+ 假钟 + 假模型客户端。"""
    extractor = LLMExtractor(client, chunk_chars=1_000)

    def fake_extract(path, max_pages=None):        # noqa: ANN001 - 抽取面的替身
        keep = list(pages) if not max_pages else list(pages[:int(max_pages)])
        return DocumentText(text="\n".join(keep), pages=keep, source_kind="pdf")

    b = AgentB(store, extractor=extractor, extract_text=fake_extract,
               config={"lease_seconds": 900, "max_attempts": 3,
                       "extract_pages_per_call": 0},
               auto_secretary=False)

    def factory(lit_id):            # noqa: ANN001 - 夹具注入口（见 `_budget_factory`）
        return EB.Budget(budget_sec, clock=clock,
                         on_tick=EB.progress_sink(store.root, lit_id), tick_sec=30.0)

    b._budget_factory = factory
    return b


def _lit_row(store) -> dict:
    return next(r for r in store.rows("literature") if r["lit_id"] == LIT)


def _patch_lit(store, patch: dict) -> dict:
    """改 clean_store 里那一条文献行（不在本用例里另造一份盘）。"""
    with store.tx("literature", actor="test") as tx:
        row = dict(tx.find("literature", lit_id="0000"))
        row.update(patch)
        tx.upsert("literature", row)
    return row


def _by_code(rep, code: str) -> list:
    return [i for i in rep.issues if i.code == code]


# ---------------------------------------------------------------- 正控：预算停止


def test_a_budget_stopped_paper_keeps_its_relations_as_a_warning(store) -> None:
    """预算停止支：已落的关系不是错误；warning 带证据，读数点名这一篇。"""
    pages = _pages(3)
    _workspace(store, pages)
    clock = _Clock()
    res = _agent(store, pages, clock=clock, client=_Client(clock),
                 budget_sec=90.0).run_once()

    assert res.stopped_budget is True, res.to_dict()
    row = _lit_row(store)
    assert row["processed"] is False, row
    assert row["extract_resume"]["chunks_done"] == 2, row["extract_resume"]

    rep = verify_all(store)
    issues = _by_code(rep, "lit_not_processed")
    assert issues, [(i.level, i.code) for i in rep.issues]
    assert {i.level for i in issues} == {"warning"}, [i.to_dict() for i in issues]
    message = issues[0].message
    assert "预算停止" in message, message
    assert "chunks_done=2/chunks_usable=3" in message, message
    assert "关系建立时刻=" in message, message
    assert "单派 B" in message, message

    reading = rep.to_dict()["unprocessed_literature"]
    assert reading["checked"] is True, reading
    assert reading["count"] == 1, reading
    assert reading["ids"] == [LIT], reading
    assert reading["with_relations"] == [LIT], reading
    assert reading["rows"][0]["write_path"] == "budget_stop", reading["rows"]
    assert "单派 B" in reading["note"], reading["note"]

    # 同一份读数也落在 M 的开局读数面（`conductor.state` 的 queues 那一格）。
    queue = _queue_backlog(store)["unprocessed_literature"]
    assert queue["count"] == 1 and queue["ids"] == [LIT], queue
    assert queue["with_relations"] == [LIT], queue


# ---------------------------------------------------------------- 正控：候选期抽读


def test_a_candidate_period_relation_is_a_warning_not_an_error(clean_store) -> None:
    """候选期抽读：`download.note` 有机器回执 ⇒ warning（全文还没抽完也合法）。"""
    _patch_lit(clean_store, {
        "processed": False,
        "download": {"status": "ok", "fulltext": "ok",
                     "note": "候选期已抽读：30698 字（指纹 e154b21c3635）"},
    })
    rep = verify_all(clean_store)
    issues = _by_code(rep, "lit_not_processed")
    assert issues, [(i.level, i.code) for i in rep.issues]
    assert {i.level for i in issues} == {"warning"}, [i.to_dict() for i in issues]
    assert "候选期抽读" in issues[0].message, issues[0].message

    reading = rep.to_dict()["unprocessed_literature"]
    assert reading["with_relations"] == ["0000"], reading
    assert reading["rows"][0]["write_path"] == "candidate_read", reading["rows"]


# ---------------------------------------------------------------- 反真空：无读证据


def test_a_relation_without_any_read_evidence_is_still_an_error(clean_store) -> None:
    """两条机器证据都没有 ⇒ 关系写在读之前，仍报 error（别把闸整个放掉）。"""
    _patch_lit(clean_store, {"processed": False,
                             "download": {"status": "ok", "fulltext": "ok"}})
    rep = verify_all(clean_store)
    issues = _by_code(rep, "lit_not_processed")
    assert issues, [(i.level, i.code) for i in rep.issues]
    assert {i.level for i in issues} == {"error"}, [i.to_dict() for i in issues]
    assert "写在读之前" in issues[0].message, issues[0].message

    reading = rep.to_dict()["unprocessed_literature"]
    assert reading["with_relations"] == ["0000"], reading
    assert reading["rows"][0]["write_path"] == "unexplained", reading["rows"]


# ---------------------------------------------------------------- 正控：处理路是通的


def test_resuming_the_extraction_finishes_the_paper_and_clears_the_reading(store) -> None:
    """同一篇续抽完成 ⇒ `processed=true`、游标清掉、读数里消失（不是卡死）。"""
    pages = _pages(3)
    _workspace(store, pages)
    clock = _Clock()
    first = _agent(store, pages, clock=clock, client=_Client(clock),
                   budget_sec=90.0).run_once()
    assert first.stopped_budget is True, first.to_dict()
    before = verify_all(store).to_dict()["unprocessed_literature"]
    assert before["ids"] == [LIT], before

    clock2 = _Clock()
    second = _agent(store, pages, clock=clock2, client=_Client(clock2),
                    budget_sec=10_000.0).run_once()
    assert second.stopped_budget is False, second.to_dict()
    assert second.processed == 1, second.to_dict()
    row = _lit_row(store)
    assert row["processed"] is True, row
    assert "extract_resume" not in row, row

    rep = verify_all(store)
    assert _by_code(rep, "lit_not_processed") == [], [i.to_dict() for i in rep.issues]
    after = rep.to_dict()["unprocessed_literature"]
    assert after["count"] == 0 and after["ids"] == [], after
    assert after["with_relations"] == [], after
