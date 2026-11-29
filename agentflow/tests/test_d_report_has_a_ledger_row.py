# -*- coding: utf-8 -*-
"""`A-0c-2` CONTRACT-DRESEARCH 的判据：D 的研究稿在台账里有那一行。

## 缺口（真机 `MANUSCRIPTRETIRE-4TH` 实测）

`agent_d.write_report` 落 `manuscripts/D/RESEARCH.md` 与 `manuscripts/D/<qid>-research.md`
（真机 45 次 `write_report`），而台账里 0 行 ⇒ `manuscriptretire` 的四源都回指不到它，
`refvocab` / `closing` 也读不到"D 交了什么"。业主授权"改硬契约先斩后奏"（`draft/201`
A-0c-2）：给它一行 `documents`，`kind=research`（词表 `schema.DOC_KINDS`）——
D 的研究稿是交付正文（G 的论文要引它），`documents` 已有 body/claims/sections 机制。

## 判据（先红后绿 + 反真空）

| # | 判据 |
|---|---|
| a | 调一次 `write_report` ⇒ `documents` 多一行（`kind=research`），`markdown_path` 指向盘上真文件，`revision=1`、`content_sha256` 是这一行的 |
| a2 | 连调两次同一路径 ⇒ 还是一行（一个稿号=一份文件），`revision` 推进 |
| a3 | 有研究记录时那一行的 `claims` 带真代号（`rel:` / `lit:`）、`evidence_kind=heuristic`；没研究 ⇒ 不编断言，写进 `open_problems` |
| b | 只有文件没有行 ⇒ `manuscriptretire` 逐字说「没有台账行」（不是静默"本判据对它不说话"） |
| c | 有行 ⇒ 第五源点名 `doc:<号>`，且明说"它不属于任何命题"；`retire_reading` 不把它读成退休 |
| d | `refvocab` 的 `doc:<号>` 改前 `missing`、改后 `ok`（反真空：写侧不落行 ⇒ 回到 `missing`） |
| e | `closing` 的 `document_rows` 数到它（读数天然覆盖：交付物那一格不再只有 G 的稿） |
| f | 反真空①：摘掉写侧的落行 ⇒ a 必红（文件还在、行没了） |
| g | 反真空②：`kind=research` 的"空断言 + 空 open_problems"仍被 `Document.validate` 拒收（不许拿"研究稿"当白纸的口子） |
"""
from __future__ import annotations

import json
import pathlib

import pytest

from agentflow import closing as CL
from agentflow import manuscriptretire as MR
from agentflow import refvocab as RV
from agentflow import schema as S
from agentflow.agent_d import AgentD
from agentflow.agent_d import write_report as WR
from agentflow.store import Store


def _ws(tmp_path: pathlib.Path, *, question: str = "当 n 增大时计数 A(n) 是否单调？"
        ) -> tuple[Store, AgentD, str]:
    st = Store(tmp_path / "ws")
    st.init()
    d = AgentD(st)
    got = d.propose_question(question=question, kind="gap")
    assert got.get("ok") is True, got
    return st, d, str(got.get("question_id") or "")


def _rel(st: Store, out: object) -> str:
    written = pathlib.Path(str(out)).resolve()
    return written.relative_to(pathlib.Path(st.root).resolve()).as_posix()


def _docs(st: Store) -> list[dict]:
    return [dict(r) for r in st.rows("documents")]


# ============================================================ a 有行了
def test_a_a_write_report_call_leaves_one_ledger_row(tmp_path: pathlib.Path) -> None:
    """a：调一次 `write_report` ⇒ `documents` 多一行，`markdown_path` 指向盘上真文件。"""
    st, d, qid = _ws(tmp_path)
    assert _docs(st) == [], "夹具前提：一开始台账里没有 documents 行"
    out = d.write_report()
    rel = _rel(st, out)
    docs = _docs(st)
    assert len(docs) == 1, docs
    row = docs[0]
    assert row["kind"] == S.RESEARCH_DOC_KIND, row["kind"]
    assert row["markdown_path"] == rel, (row["markdown_path"], rel)
    assert rel.startswith("manuscripts/D/"), rel
    on_disk = pathlib.Path(st.root) / rel
    assert on_disk.is_file(), on_disk
    # 台账行与盘上那份是同一份正文（不是"有行、文件早被换了"）
    assert on_disk.read_text(encoding="utf-8").startswith("# D 初步研究报告"), \
        on_disk.read_text(encoding="utf-8")[:80]
    assert row["revision"] == 1, row["revision"]
    sha = str(row["content_sha256"])
    assert len(sha) == 64 and all(c in "0123456789abcdef" for c in sha), sha
    assert row["status"] == "draft", row["status"]
    # 题名不是空、也不是"覆盖了 0 个问题"的假话
    assert "研究问题" in row["title"], row["title"]
    # 盘上产的 `markdown_path` 与 `artifacts` 台账指的是同一个相对路径
    assert (pathlib.Path(st.root) / str(row.get("markdown_path"))).is_file()
    # 一行对应的问题就是这一条（`sections` 的标题带问题号）
    assert any(str(s.get("heading", "")).startswith(qid) for s in row["sections"]), row["sections"]


def test_a2_rewriting_the_same_path_advances_the_revision_not_the_row_count(
        tmp_path: pathlib.Path) -> None:
    """a2：同一路径再调一次 ⇒ 仍是一行（一个稿号=一份文件），`revision` 推进。"""
    st, d, _qid = _ws(tmp_path)
    first = _rel(st, d.write_report())
    second = _rel(st, d.write_report())
    assert first == second, (first, second)
    docs = _docs(st)
    assert len(docs) == 1, docs
    assert docs[0]["revision"] == 2, docs[0]["revision"]


def test_a3_claims_carry_real_codes_and_a_researched_question_is_not_faked(
        tmp_path: pathlib.Path) -> None:
    """a3：有研究记录 ⇒ `claims` 带 `rel:` / `lit:` 代号；没研究 ⇒ 不编断言、写进 open_problems。"""
    st, d, qid = _ws(tmp_path)
    # 没研究过的形态：零断言 + 逐条 open_problems（三态：那是"没做"，不是"查过没证据"）
    d.write_report()
    row = _docs(st)[0]
    assert row["claims"] == [], row["claims"]
    assert row["open_problems"] and all(str(x).strip() for x in row["open_problems"]), row[
        "open_problems"]
    assert any(qid in str(x) and "未进入研究步骤" in str(x) for x in row["open_problems"]), \
        row["open_problems"]

    # 有研究记录的形态：结论 + 溯源代号 ⇒ 一条带引用的断言
    d.last_research = {qid: {
        "confidence": "low", "analysis": "由关系链看，单调性未定。", "conclusion": "暂不成立。",
        "suggestions": ["补实验"],
        "evidence": {"chain_ids": ["000003"],
                     "claims": [{"relation_id": "000003"}, {"relation_id": "000004"}],
                     "l2": [], "l3": [{"lit_id": "000002"}]},
    }}
    d.write_report()
    row = _docs(st)[0]
    assert len(row["claims"]) == 1, row["claims"]
    claim = row["claims"][0]
    assert claim["evidence_kind"] == "heuristic", claim
    assert claim["citations"] == ["rel:000003", "rel:000004", "lit:000002"], claim
    assert "暂不成立" in claim["text"], claim
    assert row["open_problems"] == [], row["open_problems"]


# ============================================================ b 只有文件没有行
def test_b_a_file_without_a_row_is_named_as_having_no_ledger_row(
        tmp_path: pathlib.Path) -> None:
    """b：盘上有 `manuscripts/D/*-research.md`、台账里没有行 ⇒ 逐字说「没有台账行」。"""
    st, _d, _qid = _ws(tmp_path)
    rel = "manuscripts/D/000001-research.md"
    path = pathlib.Path(st.root) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# 老文件：只有盘上没有台账行\n", encoding="utf-8")
    got = MR.research_report_reading(st, rel)
    assert got["checked"] is True and got["found"] is False, got
    assert got["applies"] is True, got
    assert "没有台账行" in got["why"], got["why"]
    assert "不按文件名反推" in got["why"], got["why"]
    # 同一个结论必须能从"四源并集"那个入口读到（不是在旁边另开一句）
    four = MR.statement_of_manuscript(st, rel=rel)
    assert four["checked"] is True and four["found"] is False, four
    assert "没有台账行" in four["why"], four["why"]
    assert four["doc_checked"] is True and four["doc_id"] == "", four


# ============================================================ c 第五源
def test_c_the_fifth_source_points_at_the_document_row(tmp_path: pathlib.Path) -> None:
    """c：有行 ⇒ 第五源点名 `doc:<号>`，并明说"它不属于任何命题"。"""
    st, d, _qid = _ws(tmp_path)
    rel = _rel(st, d.write_report())
    row = _docs(st)[0]
    got = MR.statement_of_manuscript(st, rel=rel)
    assert got["checked"] is True and got["found"] is False, got
    assert got["doc_id"] == str(row["doc_id"]), got
    assert got["doc_kind"] == S.RESEARCH_DOC_KIND, got
    assert f"doc:{row['doc_id']}" in got["why"], got["why"]
    assert "不属于任何命题" in got["why"], got["why"]
    # 退休那一档也不许把它读成"该作废的命题稿"
    retire = MR.retire_reading(st, rel)
    assert retire["checked"] is True and retire["retired"] is False, retire


def test_c2_a_proposition_manuscript_is_not_claimed_by_the_fifth_source(
        tmp_path: pathlib.Path) -> None:
    """c2（反混算）：三族证明稿的路径不该被第五源当成 D 的研究稿。"""
    st, d, _qid = _ws(tmp_path)
    d.write_report()
    rel = "manuscripts/F/f-proof-000000.md"
    path = pathlib.Path(st.root) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# F 的证明手稿\n", encoding="utf-8")
    got = MR.research_report_reading(st, rel)
    assert got["applies"] is False and got["found"] is False, got
    assert "第五源对它不说话" in got["why"], got["why"]


# ============================================================ d refvocab
def test_d_refvocab_resolves_the_doc_reference_only_after_the_row_exists(
        tmp_path: pathlib.Path) -> None:
    """d：`doc:<号>` 改前 `missing`、改后 `ok`（`documents` 那一行的索引天然认它）。"""
    st, d, _qid = _ws(tmp_path)
    root = str(st.root)
    before = RV.ref_reading("doc:000000", root=root)
    assert before["state"] == RV.STATE_MISSING, before
    d.write_report()
    row = _docs(st)[0]
    after = RV.ref_reading(f"doc:{row['doc_id']}", root=root)
    assert after["state"] == RV.STATE_OK, after
    assert str(after.get("target")) == str(row["doc_id"]), after


# ============================================================ e closing 读数
def test_e_the_closing_document_rows_reading_covers_it(tmp_path: pathlib.Path) -> None:
    """e：`closing` 的 `document_rows` 数到它（这就是"交付物在不在"那一格）。"""
    st, d, _qid = _ws(tmp_path)
    before, _detail_before = CL._leg_reading(st, "document_rows", pathlib.Path(st.root))
    assert before == 0, before
    d.write_report()
    after, detail = CL._leg_reading(st, "document_rows", pathlib.Path(st.root))
    assert after == 1, detail
    assert S.RESEARCH_DOC_KIND in (detail.get("kinds") or []), detail


# ============================================================ f 反真空
def test_f_removing_the_ledger_write_turns_a_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """f（反真空，对 a）：摘掉写侧的落行 ⇒ 文件还在、`documents` 一行都没有 ⇒ a 必红。"""
    st, d, _qid = _ws(tmp_path)
    monkeypatch.setattr(WR._WriteReport, "_record_report_document",
                        lambda self, rel, text, **kw: {})
    out = d.write_report()
    assert pathlib.Path(str(out)).is_file(), "文件本身仍应写盘（那不是这一条判据要钉的）"
    assert _docs(st) == [], "写侧被摘掉之后台账里不该有行（否则 a 是空的）"
    rel = _rel(st, out)
    got = MR.research_report_reading(st, rel)
    assert got["found"] is False and "没有台账行" in got["why"], got


def test_f2_removing_the_kind_from_the_vocabulary_turns_the_write_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """f2（反真空，对词表）：`DOC_KINDS` 里没有 `research` ⇒ 写侧必须当场失败。

    这一条钉的是"词表是唯一来源"：把那一档摘掉之后，写侧不许静默落一行"词表外的 kind"。
    """
    monkeypatch.setattr(S, "DOC_KINDS", ("survey", "paper", "note"))
    st, d, _qid = _ws(tmp_path)
    with pytest.raises(Exception) as excinfo:
        d.write_report()
    assert "kind 必须" in str(excinfo.value) or "kind" in str(excinfo.value), excinfo.value
    assert _docs(st) == [], "词表拒收之后不该留下行"


# ============================================================ h 行与文件同一笔事务
def test_h_a_failed_file_write_leaves_no_row(tmp_path: pathlib.Path) -> None:
    """h：文件写失败 ⇒ 行也不许留下（同一笔事务；不留"有行没文件"的悬空指针）。

    做法：把 `manuscripts/D` 这个目录名先占成一个普通文件 ⇒
    `record_research_report` 的 `mkdir(parents=True)` 当场失败 ⇒ 它抛、事务回滚。
    这条判据钉的是"先 upsert 行再写文件"那个顺序真的被事务兜住了 —— 改前 `write_report`
    是先写文件、没有任何事务，于是"写了行、文件没了"在结构上是通的。
    """
    st, _d, _qid = _ws(tmp_path)
    blocker = pathlib.Path(st.root) / "manuscripts" / "D"
    blocker.parent.mkdir(parents=True, exist_ok=True)
    blocker.write_text("我是文件，不是目录", encoding="utf-8")
    from agentflow.tools import doc_tools

    with pytest.raises(Exception) as excinfo:
        doc_tools.record_research_report(
            st, rel="manuscripts/D/000000-research.md", text="# D 的初步研究报告\n",
            title="D 初步研究报告", open_problems=["夹具：本轮没有研究问题"])
    assert "写研究稿失败" in str(excinfo.value) or "D" in str(excinfo.value), excinfo.value
    assert _docs(st) == [], "文件没写成，行却在 ⇒ 事务没有兜住（悬空指针）"


# ============================================================ g 白纸仍被拒
def test_g_an_empty_research_document_is_still_refused() -> None:
    """g（反真空，对校验）：研究稿也不是"白纸的口子" —— 空断言 + 空 open_problems 仍拒。"""
    doc = S.Document(doc_id="000000", kind=S.RESEARCH_DOC_KIND, title="D 初步研究报告",
                     markdown_path="manuscripts/D/000000-research.md")
    with pytest.raises(ValueError) as excinfo:
        doc.validate()
    assert "claims 不能为空" in str(excinfo.value), excinfo.value
    # 给了 open_problems 才放行（三态：说清"为什么没有断言"）
    doc.open_problems = ["本轮没有研究问题（`research_questions` 0 行）"]
    doc.validate()
    # 别的 kind 一个字都不放宽
    other = S.Document(doc_id="000001", kind="note", title="G 的便条",
                       open_problems=["随便写一条"])
    with pytest.raises(ValueError) as excinfo2:
        other.validate()
    assert "claims 不能为空" in str(excinfo2.value), excinfo2.value


if __name__ == "__main__":          # pragma: no cover - 手工跑这一份时用
    raise SystemExit(pytest.main([__file__, "-q"]))
