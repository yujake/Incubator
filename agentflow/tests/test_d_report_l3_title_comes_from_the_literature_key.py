"""D 报告里 L3 那一行的书名：按 `trace.literature` 的真身取，取不到就明说"无题名"。

## 缺陷（TRACE-L3-FIX 实测，真机探针读数 `top_level_title=null`）

`agent_d/write_report.py` 渲染 L3 行时读的是条目顶层 `title`：

```text
f"- L3 下钻 `L{t.get('lit_id')}`《{_digest(t.get('title'), 80)}》："
                                    ^^^^^^^^^^^^^^^^ 顶层键：永远没有
```

而 `tools/trace_tools.py::_literature_brief` 把元数据塞在嵌套的 `literature`
里（`{"lit_id", "in_table", "title", "year", …}`）⇒ 外部工具成功时书名恒为空，
渲染成 `《》`。`《》` 不是"诚实的空"：读者会把它读成"这本书没有名字"，而真相是
"这一格没取到"。

## 判据（先红后绿 + 反真空）

| # | 夹具 | 要求 | 改前读数 |
|---|---|---|---|
| a | 真文献行（`title="Cube Slicing in R^n"`）+ 真 `trace_l3` + 真 `write_report` | L3 那一行含 `《Cube Slicing in R^n》` | `《》`（红） |
| b1 | 文献表里没有这条（真生产者，`found=False`） | 那一行含 `（无题名：` 且不含 `《》` | `《》`（红） |
| b2 | `trace.literature` 的 null 契约那一格：`literature.title=None` | 同上（"title 为空"那一档） | `《》`（红） |
| b3 | 条目连 `found` 都没有（工具没跑成，只有 `lit_id`/`source`） | 同上，且 `why` 说"没有取到文献元数据" | `《》`（红） |
| c | 反真空：把取法改回顶层 `title`（= 缺陷原文那一行） | a 的同一条断言必红 | — |

`_l3_title` 仍然认降级替身的顶层 `title`（`_local_literature` 只有那一格）：
两套真身形态不同，只认一种就是另一种上的静默空书名。
"""

from __future__ import annotations

from pathlib import Path

import pytest

from agentflow import schema as S
from agentflow.agent_d import AgentD, write_report as WR
from agentflow.agent_d._support import _digest
from agentflow.store import Store

from conftest import TS, add_concept, add_literature, add_relation, sync_counters

TITLE = "Cube Slicing in R^n"


# ============================================================ 夹具（全走生产路径）


def _add_question(st: Store, qid: str = "0000") -> None:
    """插入一条合法的 `research_questions` 行（与 `test_coverage_agent_d` 同一形态）。"""
    row = S.ResearchQuestion(
        question_id=qid,
        question="这是一个研究问题",
        origin="C:paths:0000:0000",
        related_concept_ids=["0000", "0001"],
        related_relation_ids=["0000"],
        status=S.QUESTION_STATUSES[0],
        priority=S.PRIORITIES[1],
        evidence_lit_ids=[],
        waiting_request_ids=[],
        notes="",
        created_at=TS,
        updated_at=TS,
    )
    row.validate()
    with st.tx("research_questions", actor="test", note="fixture") as tx:
        tx.upsert("research_questions", row.to_dict())


def _workspace(root: Path, *, with_literature: bool) -> Store:
    """一条关系 + 两个概念 +（可选）一条有题名的文献行。"""
    st = Store(root / "ws")
    st.init()
    if with_literature:
        add_literature(st, "0000", title=TITLE, path=None)
    add_concept(st, "0000", "group")
    add_concept(st, "0001", "abelian group")
    add_relation(st, "0000", ["0000", "0001"], "0000", quote="q", quote_verified=True)
    sync_counters(st)
    _add_question(st)
    return st


def _researched(st: Store) -> tuple[AgentD, dict]:
    """跑真 `research()` 再把 L3 交给真 `trace_l3`（外部 `trace.literature`）。"""
    d = AgentD(st)
    d.research("0000")
    ev = d.last_research["0000"]["evidence"]
    assert isinstance(ev, dict), "research() 没登记证据包 ⇒ 夹具不成立"
    return d, ev


def _l3_line(report: str, lit_id: str) -> str:
    hits = [ln for ln in report.splitlines() if "L3 下钻" in ln and f"`L{lit_id}`" in ln]
    assert len(hits) == 1, f"L3 行应恰好一条，实得 {len(hits)}：{hits}"
    return hits[0]


def _report(d: AgentD, root: Path, name: str) -> str:
    return Path(d.write_report(out_path=root / "ws" / f"{name}.md")).read_text(encoding="utf-8")


# ============================================================ a：有题名


def test_the_l3_line_carries_the_title_the_tool_really_returns(tmp_path: Path):
    """a：真文献行 + 真 `trace_l3` ⇒ L3 那一行真的带出书名。

    先说清"真身是什么"（这是本判据的前提，不是断言的一部分）：条目顶层没有
    `title`，题名在 `literature.title` 里 —— 实测那条读数为
    `top_level_title=None`、`literature.title='Cube Slicing in R^n'`。
    """
    st = _workspace(tmp_path, with_literature=True)
    d, ev = _researched(st)
    d.trace_l3(ev, ["0000"])

    entry, = ev["l3"]
    assert entry.get("title") is None, (
        f"夹具前提变了：`trace.literature` 的条目顶层居然有 title={entry.get('title')!r}"
        " —— 若工具真的补了顶层 title，本判据与 `_l3_title` 的取舍要一起重看")
    assert (entry.get("literature") or {}).get("title") == TITLE, entry.get("literature")

    line = _l3_line(_report(d, tmp_path, "a"), "0000")
    assert f"《{TITLE}》" in line, f"L3 那一行没带出书名（这就是缺陷）：{line}"
    assert "《》" not in line, f"空书名还在：{line}"
    assert "（无题名" not in line, f"题名取到了却仍说无题名：{line}"


# ============================================================ b：无题名（三态）


def test_a_literature_missing_from_the_table_says_why_instead_of_empty_brackets(tmp_path: Path):
    """b1：文献表里没有这条 ⇒ 明说"文献表里没有这条"，不是 `《》`、不是空。

    这一档是真机可达的（`lit_id` 拼错 / 文献被删）：外部工具 `not_found` ⇒
    `_trace_one` 返回 `None` ⇒ 降级替身也查不到 ⇒ 条目只有 `{"found": False, ...}`。
    """
    st = _workspace(tmp_path, with_literature=False)
    d, ev = _researched(st)
    d.trace_l3(ev, ["7777"])

    entry, = ev["l3"]
    assert entry.get("literature") is None and entry.get("found") is False, entry

    line = _l3_line(_report(d, tmp_path, "b1"), "7777")
    assert "《》" not in line, f"空书名还在：{line}"
    assert "（无题名：" in line, f"没取到题名时必须有明确措辞：{line}"
    assert "文献表里没有这条" in line, f"三态里「查了、表里没有」那一档没说出来：{line}"


def test_an_entry_whose_title_is_null_says_the_title_is_empty():
    """b2：`literature.title=None`（工具 null 契约允许的行）⇒ 说"title 为空"，不是 `《》`。

    为什么不用真 Store 造这一档：`schema.Literature.validate()` 拒空 `title`
    （"title 不能为空"），所以盘上今天造不出这一行。但 `_literature_brief` 读的是
    `row.get("title")`，脏行给出的就是 `None` —— 渲染侧不许把这个 `None` 折成
    "这本书没有名字"。
    """
    got = WR._l3_title({"literature": {"lit_id": "0000", "in_table": True, "title": None},
                        "source": "external"})
    assert got.startswith("（无题名："), got
    assert "`title` 为空" in got, got
    assert "source=external" in got, got
    assert "《》" not in got, got


def test_an_entry_without_any_metadata_says_the_tool_did_not_get_it():
    """b3：条目连 `found` 都没有（工具没跑成）⇒ `why` 说"没有取到文献元数据"。

    三态纪律："没做"不许折成"做了但没结果"。这一档与 b1（"查了，表里没有"）
    必须读得出差别 —— 把两档写成同一句话，读者就无法判断这次该不该再去查一遍。
    """
    got = WR._l3_title({"lit_id": "0000", "source": "fallback"})
    assert got.startswith("（无题名："), got
    assert "没有取到文献元数据" in got, got
    assert "source=fallback" in got, got


def test_the_fallback_shape_with_a_top_level_title_still_renders():
    """负控（防误伤）：降级替身只有顶层 `title`（`_local_literature`）⇒ 照样渲染书名。

    只认嵌套那一格会把降级路径改瞎：它的数据形状与外部工具不同，而两种都是真身。
    """
    got = WR._l3_title({"lit_id": "0000", "found": True, "title": TITLE, "source": "fallback"})
    assert got == f"《{TITLE}》", got


# ============================================================ c：反真空


def test_reading_the_top_level_title_again_makes_the_title_assertion_red(tmp_path: Path):
    """c：反真空 —— 把取法改回顶层 `title`（缺陷原文那一行）⇒ a 的同一条断言必红。

    不复制一份旧实现：缺陷就是一句话，这里把它逐字放回去当替换实现
    （`《{_digest(t.get('title'), 80)}》`），判据体原样再跑一遍。
    """
    st = _workspace(tmp_path, with_literature=True)
    d, ev = _researched(st)
    d.trace_l3(ev, ["0000"])

    def _before_fix(t):  # noqa: ANN001 - 缺陷原文那一行的表达式，逐字
        return f"《{_digest(t.get('title'), 80)}》"

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(WR, "_l3_title", _before_fix)
    try:
        line = _l3_line(_report(d, tmp_path, "c"), "0000")
    finally:
        monkeypatch.undo()

    assert f"《{TITLE}》" not in line, (
        "把取法改回顶层 title 之后书名还在 ⇒ 判据 a 不是因为这一改才绿的")
    assert "《》" in line, f"反真空没复现出缺陷形态（应为空书名）：{line}"
