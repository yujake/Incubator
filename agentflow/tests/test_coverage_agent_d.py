"""`AgentD.write_report`（等级 1 写盘）的判据测试。

## 2026-11-22 DEMORETIRE：这个文件只剩一半

改前它同时测 `demo.build_fixtures`（`run_demo` 的夹具生成器）。`agentflow/demo/`
整条线退场之后 `build_fixtures` / `run_demo` / `DOCS` 都不存在了 ⇒ 那五条判据的
对象没了（不是"不好测"，是"没有可测的东西"），随实现一起删除。本文件保留
`write_report` 的四条，一条断言都没有放宽。

## 保留下来的这四条守什么

`AgentD.write_report` 的两条关键判据："没做"与"做了但没结果"必须分开写 ——
报告里断言一个从未做过的查询没有结果就是"在报告里造假"（docstring 逐字点出这个坑，
且已修）。另外两条守"返回的路径真的可读"与"显式 `out_path` 被尊重"。
"""

from __future__ import annotations

from pathlib import Path

from agentflow import schema as S
from agentflow.agent_d import AgentD
from agentflow.store import Store

from conftest import TS, add_concept, add_literature, add_relation, entry_name, sync_counters


# ============================================================ 辅助


def _add_question(st: Store, qid: str, **kw) -> dict:
    """插入一条合法的 `research_questions` 行。

    `priority` 从 `schema.PRIORITIES` 取（§5.3：夹具不写死受控词表的取值）。
    """
    row = S.ResearchQuestion(
        question_id=qid,
        question=kw.get("question", "这是一个研究问题"),
        origin=kw.get("origin", "C:paths:0000:0000"),
        related_concept_ids=list(kw.get("related_concept_ids", [])),
        related_relation_ids=list(kw.get("related_relation_ids", [])),
        status=kw.get("status", S.QUESTION_STATUSES[0]),
        priority=kw.get("priority", S.PRIORITIES[1]),
        evidence_lit_ids=list(kw.get("evidence_lit_ids", [])),
        waiting_request_ids=list(kw.get("waiting_request_ids", [])),
        notes=kw.get("notes", ""),
        created_at=TS,
        updated_at=TS,
    )
    row.validate()
    with st.tx("research_questions", actor="test", note="fixture") as tx:
        tx.upsert("research_questions", row.to_dict())
    return row.to_dict()


def _graph(st: Store) -> None:
    """一条关系 + 两个概念，供 write_report 的溯源引用。"""
    add_literature(st, "0000", path=entry_name("s.txt", "溯源引用的文献原文"))
    add_concept(st, "0000", "group", related_concepts=["0001"])
    add_concept(st, "0001", "abelian group", related_concepts=["0000"])
    add_relation(st, "0000", ["0000", "0001"], "0000", quote="q", quote_verified=True)
    sync_counters(st)


# ============================================================ write_report


def test_write_report_writes_a_file_whose_path_is_the_return_value(tmp_path: Path):
    """正向：返回的路径真的存在，且内容是那份研究报告。

    断言打在判据上：不是"返回了一个字符串"，而是
    "返回的路径可读、且里面是 §4.5 结构的那份报告（含阅读须知与逐问题两节）"。
    只断言返回类型会让一个"算了半天但没落盘"的实现通过。
    """
    st = Store(tmp_path / "ws")
    st.init()
    _graph(st)
    _add_question(st, "0000", related_concept_ids=["0000", "0001"], related_relation_ids=["0000"])

    out = AgentD(st).write_report()

    p = Path(out)
    assert p.exists() and p.is_file(), out
    text = p.read_text(encoding="utf-8")
    assert text.startswith("# D 初步研究报告"), text[:80]
    assert "## 0. 阅读须知" in text and "## 1. 问题台账总览" in text
    assert "## 2. 逐个问题" in text
    assert "0000" in text


def test_write_report_marks_evidence_as_backfilled_only_when_research_was_not_run(
    tmp_path: Path,
):
    """判据："没做"与"做了但没结果"必须分开写（docstring 逐字记的坑）。

    ## 实测到的两个可区分态（这是本断言的事实基础）

    `research()` 生产路径总是把 `evidence` 放进取值结果的（`agent_d/research.py::_Research.research`），所以"研究过了但 `evidence` 是 `None`"不是一个可达的状态。可达的两态是：

    - 态 A = 没做：`last_research` 里没有这个问题 ⇒ `write_report` 就地补取一次溯源，并必须写明"本问题本轮未进入研究步骤 + 报告期补取"；
    - 态 B = 做了有结果：`last_research` 里有它（由真实 `research()` 写入）⇒ 报告用那份记录里的证据，不得出现"报告期补取"这个标记。

    只断言"文件里有 0000"会让"两态写成同一句话"的实现照样通过 —— 而那正是被修掉的那个缺陷，也正是 `DEVELOPMENT.md` §3 纪律 1 的形态。"""
    st = Store(tmp_path / "ws")
    st.init()
    _graph(st)
    _add_question(st, "0000", related_concept_ids=["0000", "0001"],
                  related_relation_ids=["0000"], waiting_request_ids=[])

    # 态 B 先做：走真实的 research()，于是 last_research 由生产路径填充。
    d = AgentD(st)
    d.research("0000")
    assert "0000" in getattr(d, "last_research", {}), "research() 没登记取值结果 ⇒ 态 B 造不出来"
    done = Path(d.write_report(out_path=tmp_path / "ws" / "done.md")).read_text(encoding="utf-8")

    # 态 A：换一个干净的 AgentD（last_research 为空 = 没做过研究）。
    fresh = AgentD(st)
    assert not getattr(fresh, "last_research", {}), "新建的 AgentD 不该带研究记录"
    not_done = Path(fresh.write_report(out_path=tmp_path / "ws" / "not_done.md")
                    ).read_text(encoding="utf-8")

    assert not_done != done, "两态写出了逐字相同的报告 ⇒ 没做/做了有结果被折叠了"
    assert "（报告期补取）" in not_done, (
        "态 A（本轮没做过研究）的结论区没有标注『报告期补取』⇒ 读者会把补取的证据"
        "误读成本轮的研究结论"
    )
    assert "（报告期补取）" not in done, "态 B（本轮真的研究过）不该标注补取"
    # 态 A 还必须说明这一轮没做过研究，而不是只留一个标记 ——
    # "没做"必须有一句话解释它为什么没有结论（`DEVELOPMENT.md` §3 纪律 1）。
    assert "还没进入研究步骤" in not_done, not_done[-1500:]
    assert "还没进入研究步骤" not in done, "态 B 有研究记录，不该说它没进入研究步骤"


def test_write_report_on_empty_store_still_writes_and_says_no_conclusions(tmp_path: Path):
    """三态纪律（第 3 态 = 做了有结果的反面）：零问题时也要落盘并如实说没有结论。

    零问题是合法的"做了、结论是空"——它不许被折叠成"没做"（抛异常/不写文件），
    也不许伪装成"研究了但没有发现"。
    """
    st = Store(tmp_path / "ws")
    st.init()
    out = AgentD(st).write_report(out_path=(tmp_path / "ws" / "empty.md"))
    text = Path(out).read_text(encoding="utf-8")
    assert "问题总数：0" in text, text[:400]
    assert "本轮尚未形成任何结论" in text, text[:400]


def test_write_report_honours_explicit_out_path_and_creates_parent_dirs(tmp_path: Path):
    """负控（防误伤）：显式 `out_path` 必须被尊重，且父目录会被创建。

    为什么是负控：默认路径依赖 `_reports_dir()`。若实现把 `out_path` 吞掉
    （例如总是写默认位置），人给的路径会被静默忽略 —— 而"调用方以为文件在 A、
    实际在 B"是典型的静默失败。深一层的父目录顺便测了 `mkdir(parents=True)`。

    `out_path` 必须在「工作区内」（`draft/37` §118）：相对路径按工作区根解析，
    跳到工作区外的绝对路径一律拒 —— 后者的判据在
    `tests/test_write_report_path.py`（T2 第 1 趟的泄漏就是那么发生的）。
    """
    st = Store(tmp_path / "ws")
    st.init()
    _graph(st)
    target = tmp_path / "ws" / "deep" / "nested" / "r.md"
    out = AgentD(st).write_report(out_path=target)
    assert Path(out) == target.resolve()
    assert target.exists()
