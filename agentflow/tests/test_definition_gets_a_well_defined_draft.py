# -*- coding: utf-8 -*-
"""判据：非命题类（concept / definition）没有源稿时，优化轮真的给一份空白 b 稿。

## 业主那句（逐字）

> 「定义类至少在优化轮会给良定性证明」

2026-11-30 的裁定：这句话不能只停在 `well_defined` 档的提示词上 —— 真机 `statements`
台账里 366 条 `kind=concept` 全部 `proof_text` 空、`manuscript_id` 空，优化轮的候选面
把它们读成 `draft.available=false`，批量开稿口走进 `skipped_no_draft`。于是"会给"在
链上没有发生。这一份钉的就是"真的给"：

1. 没有源稿的非命题类 ⇒ 系统按 `manuscriptform.render_proof_manuscript` 渲染一份
   空白 b 稿（`## 命题` 逐字取台账原文、`## 证明` 只放待写占位），并带
   `well_defined` 档提示词（`status="ready"`，四件逐条在）；
2. 定理类没有源稿 ⇒ 仍然受控拒（`no_source_draft` / `skipped_no_draft`），不许拿
   空白稿糊弄；
3. 有源稿的非命题类 ⇒ 仍走"复制源稿"那条老路，不被新窄门改道；
4. 幂等、候选面 `next_step` / 开稿回执都能读出"这一条拿到了 well_defined 空白稿"。

## 判据表（每条都能单独红）

| # | 判据 | 反真空 |
|---|---|---|
| a | concept（无源稿）⇒ 批量开稿口 / `run_once` 自驱拍都开出一份 b 稿：`## 命题` = 台账原文、`## 证明` = 占位、`prompt_class=well_defined` | 摘掉窄门 ⇒ 候选面退回 `source="none"`、开稿口退回 `skipped_no_draft`（g1） |
| b | definition（无源稿）⇒ 同上 | 同上（g1） |
| c | theorem（无源稿）⇒ 批量口 `skipped_no_draft`、单条口 `no_source_draft`，盘上零新增 | 把窄门放宽到定理类 ⇒ 定理被开出一份空白稿（g2） |
| d | 有源稿的概念（行上正文 / 盘上手稿）⇒ `source_kind` 仍是 `statement_proof_text` / `unsigned_manuscript`，副本是源正文、不是占位 | 副本里出现占位句 ⇒ 红 |
| e | 幂等：同一轮再跑 / 再打一拍 ⇒ `opened=0`、盘上不增；摘掉来源记录 ⇒ 又开一份 | 摘掉来源记录 ⇒ 第二份（e2） |
| f | 候选面 `next_step` 与开稿回执都读得出 `well_defined` + `prompt_status=ready` + `draft_source="blank"` | 窄门摘掉后 `next_step` 不再说 `prompt_status=ready`（g1） |
| g1 | 窄门摘掉 ⇒ a/b 红（候选面 `source="none"`、开稿口 `skipped_no_draft`、盘上零新增） | —— |
| g2 | 窄门放宽到定理类 ⇒ c 红（定理被开空白稿） | —— |
| h | 空白稿的 `## 命题` 与台账逐字相同 | 改一个字 ⇒ `_proposition_problems` 非空 |

全部 tmp 工作区、零模型调用；不读写 `projects/`（真机工作区只读），不跑全量。
"""
from __future__ import annotations

import pathlib
import sys

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import conftest  # noqa: E402

from agentflow import closing as CL  # noqa: E402
from agentflow import depsection as DS  # noqa: E402
from agentflow import schema as S  # noqa: E402
from agentflow.agent_b import AgentB  # noqa: E402
from agentflow.agent_b import optimize_prompts as OP  # noqa: E402
from agentflow.agent_b import open_polish_copy as OPC  # noqa: E402
from agentflow.conductor import calling_as  # noqa: E402
from agentflow.store import Store  # noqa: E402

TASK_ID = "t-000001"
CONCEPT = ("定义（夹具）：设 K 是图 G 的一个顶点子集；若 K 中任意两点之间的线段全为"
           "红色，则称 K 为红色互连集。")
DEFINITION = "定义（夹具）：一族随机变量一致可积，当且仅当……（夹具定义正文）。"
THEOREM = "命题（夹具）：这一条还没有证明稿。"
SOURCE_BODY = "良定义性论证（夹具）：范围非空、与代表元无关、无循环。"
PLACEHOLDER = CL.BLANK_WELL_DEFINED_PLACEHOLDER


# ------------------------------------------------------------------ 夹具

def _ws(tmp_path: pathlib.Path, *, concept: bool = True,
        definition: bool = True, theorem: bool = True) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    (pathlib.Path(st.root) / "manuscripts" / "B").mkdir(parents=True, exist_ok=True)
    if concept:
        conftest.seed_statement_row(
            st, stmt_id="000000", kind="concept", origin="own_result",
            statement_full=CONCEPT, label="红色互连集")
    if definition:
        conftest.seed_statement_row(
            st, stmt_id="000001", kind="definition", origin="own_result",
            statement_full=DEFINITION, label="一致可积")
    if theorem:
        conftest.seed_statement_row(
            st, stmt_id="000002", kind="theorem", origin="own_result",
            statement_full=THEOREM)
    with st.tx("tasks", actor="fixture") as tx:
        tx.upsert("tasks", S.Task(
            task_id=TASK_ID, role="B", action="run", called_by="user",
            status="running", input_key="B.run",
            detail="夹具：非命题类空白 b 稿判据的 B 任务行",
            started_at=conftest.TS).to_dict())
    return st


def _b(st: Store) -> AgentB:
    return conftest.b_form_gate_ok(AgentB(st, extractor=None, extract_text=None,
                                          config={}))


def _round(st: Store) -> dict:
    with calling_as(TASK_ID, "B"):
        return _b(st).open_optimization_drafts(limit=0)


def _beat(st: Store) -> dict:
    """产品自己那一拍（`run_once` 的 `_finish` ⇒ 二阶段自驱）。"""
    with calling_as(TASK_ID, "B"):
        res = _b(st).run_once()
    return dict(getattr(res, "stage_two", {}) or {})


def _cand(st: Store, sid: str) -> dict:
    got = CL.statements_optimization_candidates(st)
    return next(dict(r) for r in (got.get("rows") or [])
                if str(r.get("stmt_id") or "") == sid)


def _opened(got: dict, sid: str) -> dict:
    hits = [dict(r) for r in (got.get("opened") or [])
            if str(r.get("stmt_id") or "") == sid]
    assert len(hits) == 1, (sid, got)
    return hits[0]


def _copy_text(st: Store, rec: dict) -> tuple[str, str]:
    rel = str(rec.get("path") or "")
    assert rel, rec
    return rel, (pathlib.Path(st.root) / rel).read_text(encoding="utf-8")


def _files(st: Store) -> list[str]:
    return sorted(p.name for p in
                  (pathlib.Path(st.root) / "manuscripts" / "B").glob("*.md"))


def _proposition_problems(copy_text: str, ledger_text: str) -> list[str]:
    """h 的尺子：`## 命题` 与台账原文逐字相同（绿 = 空列表）。"""
    got = DS.statement_body(copy_text).strip()
    want = str(ledger_text or "").strip()
    if got != want:
        return [f"`## 命题` 与台账原文不同：{got!r} != {want!r}"]
    return []


def _manifest_problems(st: Store, rec: dict) -> list[str]:
    """d 的尺子：有源稿的副本是源正文，不是占位句。"""
    _rel, text = _copy_text(st, rec)
    problems: list[str] = []
    if str(rec.get("source_kind") or "") == "blank":
        problems.append(f"有源稿的概念被新窄门改道成空白稿：{rec.get('source_kind')!r}")
    if PLACEHOLDER in text:
        problems.append("副本里出现了空白稿占位句 ⇒ 它没有复制源正文")
    if SOURCE_BODY not in text:
        problems.append("副本里没有源正文")
    return problems


# ================================================================ a concept

def test_a_a_concept_without_a_source_gets_a_blank_well_defined_draft(tmp_path) -> None:
    """a：概念（无源稿）⇒ 真的开出一份 b 稿，`## 命题` 台账原文、`## 证明` 占位。"""
    st = _ws(tmp_path, concept=True, definition=False, theorem=False)
    got = _round(st)
    assert got.get("checked") is True and got.get("count") == 1, got
    rec = _opened(got, "000000")
    assert rec.get("path") == "manuscripts/B/b-proof-000000.md", rec
    assert rec.get("source_kind") == "blank", rec
    assert rec.get("source_sign") == "none", rec
    assert rec.get("prompt_class") == "well_defined", rec
    assert rec.get("prompt_status") == "ready", rec
    assert rec.get("draft_source") == "blank", rec
    assert (pathlib.Path(st.root) / str(rec["path"])).is_file(), rec
    _rel, text = _copy_text(st, rec)
    assert _proposition_problems(text, CONCEPT) == [], _proposition_problems(text, CONCEPT)
    assert DS.proof_body(text).strip() == PLACEHOLDER, DS.proof_body(text)
    assert "- V 签：" not in text, text.split("\n")[:5]
    prompt = dict(rec.get("prompt") or {})
    assert prompt.get("status") == "ready", prompt
    for word in ("存在", "与选择无关", "范围", "无循环"):
        assert word in str(prompt.get("prompt") or ""), (word, prompt.get("prompt"))
    # 台账行没有被开稿改掉（空白稿不是收录，行上不应凭空多出正文 / 稿号）
    row = next(dict(r) for r in st.rows("statements") if r.get("stmt_id") == "000000")
    assert str(row.get("proof_text") or "") == "", row
    assert str(row.get("manuscript_id") or "") == "", row


def test_a_the_run_once_beat_opens_the_blank_draft_too(tmp_path) -> None:
    """a 的第二端：优化轮不只在 `run` 开头开，`run_once` 的自驱拍也开。"""
    st = _ws(tmp_path, concept=True, definition=False, theorem=False)
    stage = _beat(st)
    assert stage.get("checked") is True, stage
    assert stage.get("blank_count") == 1, stage
    opened = {str(r.get("stmt_id")): dict(r) for r in (stage.get("opened") or [])}
    assert "000000" in opened, stage
    rec = opened["000000"]
    assert rec.get("path") == "manuscripts/B/b-proof-000000.md", rec
    assert rec.get("prompt_class") == "well_defined", rec
    assert rec.get("prompt_status") == "ready", rec
    assert rec.get("draft_source") == "blank", rec
    _rel, text = _copy_text(st, rec)
    assert _proposition_problems(text, CONCEPT) == [], _proposition_problems(text, CONCEPT)
    assert DS.proof_body(text).strip() == PLACEHOLDER


# ================================================================ b definition

def test_b_a_definition_without_a_source_gets_the_same_blank_draft(tmp_path) -> None:
    """b：`kind="definition"`（受控词表里的另一档非命题）同理。"""
    st = _ws(tmp_path, concept=False, definition=True, theorem=False)
    got = _round(st)
    assert got.get("count") == 1, got
    rec = _opened(got, "000001")
    assert rec.get("prompt_class") == "well_defined", rec
    assert rec.get("source_kind") == "blank", rec
    assert rec.get("prompt_status") == "ready", rec
    assert rec.get("draft_source") == "blank", rec
    _rel, text = _copy_text(st, rec)
    assert _proposition_problems(text, DEFINITION) == [], _proposition_problems(
        text, DEFINITION)
    assert DS.proof_body(text).strip() == PLACEHOLDER
    assert "良定义性证明的四件" in str((rec.get("prompt") or {}).get("done_when") or "") \
        or "四件" in str((rec.get("prompt") or {}).get("done_when") or "")


# ================================================================ c theorem

def test_c_a_theorem_without_a_source_is_still_refused_at_both_ends(tmp_path) -> None:
    """c：定理类没有源稿 ⇒ 两端都拒（批量 `skipped_no_draft`、单条 `no_source_draft`）。"""
    st = _ws(tmp_path, concept=False, definition=False, theorem=True)
    got = _round(st)
    assert got.get("count") == 0, got
    skipped = {str(r.get("stmt_id")): dict(r) for r in (got.get("skipped_no_draft") or [])}
    assert set(skipped) == {"000002"}, skipped
    assert "没有可复制的原稿" in str(skipped["000002"].get("why") or ""), skipped
    assert _files(st) == [], _files(st)

    before = _files(st)
    with calling_as(TASK_ID, "B"):
        single = _b(st).open_polish_copy(statement_id="000002")
    assert single.get("ok") is False, single
    assert single.get("refused") == "no_source_draft", single
    assert single.get("path") == "", single
    assert _files(st) == before, (_files(st), before)


def test_c_a_concept_with_a_recorded_but_missing_manuscript_is_not_blanked(
        tmp_path) -> None:
    """c 的边界：行上记了稿号、但那份稿不在盘上 ⇒ 仍按"有源稿但读不到"拒。

    不许拿空白稿把一份缺失的稿糊过去：空白窄门只接"行上连稿号 / 逐路径记录都没有"。
    """
    st = _ws(tmp_path, concept=False, definition=False, theorem=False)
    conftest.seed_statement_row(
        st, stmt_id="000000", kind="concept", origin="own_result",
        statement_full=CONCEPT, manuscript_id="000000")
    got = _round(st)
    assert got.get("count") == 0, got
    assert [str(r.get("stmt_id")) for r in (got.get("skipped_no_draft") or [])] == ["000000"]
    assert _files(st) == [], _files(st)


# ================================================================ d old path

def test_d_a_concept_with_its_own_proof_text_still_copies_the_source(tmp_path) -> None:
    """d：有源稿的概念仍走"复制源稿"，不被新窄门改道。"""
    st = _ws(tmp_path, concept=False, definition=False, theorem=False)
    conftest.seed_statement_row(
        st, stmt_id="000000", kind="concept", origin="own_result",
        statement_full=CONCEPT, proof_text=SOURCE_BODY)
    row = _cand(st, "000000")
    assert str((row.get("draft") or {}).get("source") or "") != "blank", row
    assert (row.get("draft") or {}).get("available") is True, row

    got = _round(st)
    rec = _opened(got, "000000")
    assert rec.get("source_kind") == "statement_proof_text", rec
    assert rec.get("matched_by") == "statement_proof_text", rec
    assert _manifest_problems(st, rec) == [], _manifest_problems(st, rec)


def test_d_a_concept_with_a_manuscript_file_still_copies_the_file(tmp_path) -> None:
    """d 的第二端：行上有逐路径稿记录 ⇒ 复制那份文件（`unsigned_manuscript`）。"""
    st = _ws(tmp_path, concept=False, definition=False, theorem=False)
    rel = "manuscripts/F/f-proof-000000.md"
    target = pathlib.Path(st.root) / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        "# F 的证明手稿：夹具概念\n\n## 命题\n\n" + CONCEPT + "\n\n## 证明\n\n"
        + SOURCE_BODY + "\n\n## 依赖\n\n"
        "| 引用（F 的原话） | 命题号（stmt:NNNNNN） | 用在哪一步 |\n"
        "|---|---|---|\n（这一份证明没有引用任何在册命题 —— 空表就是声明。）\n",
        encoding="utf-8")
    conftest.seed_statement_row(
        st, stmt_id="000000", kind="concept", origin="own_result",
        statement_full=CONCEPT, proof_text=SOURCE_BODY,
        manuscript_id="000000", manuscripts={"1": rel})
    got = _round(st)
    rec = _opened(got, "000000")
    assert rec.get("source_kind") == "unsigned_manuscript", rec
    assert rec.get("matched_by") == "statement_manuscript_id", rec
    assert _manifest_problems(st, rec) == [], _manifest_problems(st, rec)


# ================================================================ e idempotency

def test_e_repeated_rounds_do_not_open_a_second_blank_copy(tmp_path) -> None:
    """e：同一轮跑两次 / 再打一拍 ⇒ 空白稿不重复开。"""
    st = _ws(tmp_path, concept=True, definition=True, theorem=False)
    first = _round(st)
    assert first.get("count") == 2, first
    files_after = _files(st)
    assert files_after == ["b-proof-000000.md", "b-proof-000001.md"], files_after

    second = _round(st)
    assert second.get("count") == 0, second
    assert {str(r.get("stmt_id")) for r in (second.get("skipped_open") or [])} == {
        "000000", "000001"}, second
    assert _files(st) == files_after, (_files(st), files_after)

    stage = _beat(st)
    assert stage.get("opened") == [], stage
    assert _files(st) == files_after, (_files(st), files_after)


def test_e_without_the_source_record_the_second_round_opens_again(
        tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """e 反真空：摘掉来源记录 ⇒ 第二轮又开一份（幂等靠那枚 `tasks.artifacts` 记号）。"""
    st = _ws(tmp_path, concept=True, definition=False, theorem=False)
    assert _round(st).get("count") == 1
    assert len(_files(st)) == 1
    monkeypatch.setattr(OPC, "opened_polish_sources",
                        lambda store: {"checked": True, "by_source": {},
                                       "count": 0, "why": ""})
    again = _round(st)
    assert again.get("count") == 1, again
    assert len(_files(st)) == 2, _files(st)


# ================================================================ f readings

def test_f_candidate_and_receipt_read_out_the_well_defined_blank_draft(tmp_path) -> None:
    """f：候选面 `next_step` 与开稿回执都读得出"拿到了 well_defined 空白稿"。"""
    st = _ws(tmp_path, concept=True, definition=True, theorem=False)
    for sid in ("000000", "000001"):
        cand = _cand(st, sid)
        draft = dict(cand.get("draft") or {})
        assert draft.get("available") is True, cand
        assert str(draft.get("source") or "") == "blank", cand
        step = str(cand.get("next_step") or "")
        assert "well_defined" in step, step
        assert "prompt_status=ready" in step, step
        assert "空白 b 稿" in step, step
        assert "ingest_manuscript" in step, step

    got = _round(st)
    for sid in ("000000", "000001"):
        rec = _opened(got, sid)
        assert rec.get("prompt_class") == "well_defined", rec
        assert rec.get("prompt_status") == "ready", rec
        assert rec.get("draft_source") == "blank", rec
        assert dict(rec.get("prompt") or {}).get("status") == "ready", rec


# ================================================================ g anti-vacuum

def test_g1_removing_the_narrow_gate_turns_a_and_b_red(
        tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """g1 反真空：把窄门摘掉 ⇒ 概念 / 定义都退回"没有原稿"，a / b 的读数必红。"""
    monkeypatch.setattr(CL, "_blank_draft_enabled", lambda: False)
    st = _ws(tmp_path, concept=True, definition=True, theorem=False)
    for sid in ("000000", "000001"):
        cand = _cand(st, sid)
        draft = dict(cand.get("draft") or {})
        assert draft.get("available") is False, cand
        assert str(draft.get("source") or "") == "none", cand
        assert "prompt_status=ready" not in str(cand.get("next_step") or ""), cand

    got = _round(st)
    assert got.get("count") == 0, got
    assert {str(r.get("stmt_id")) for r in (got.get("skipped_no_draft") or [])} == {
        "000000", "000001"}, got
    assert _files(st) == [], _files(st)


def test_g2_widening_the_narrow_gate_to_theorems_turns_c_red(
        tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """g2 反真空：把窄门的 kind 放宽到定理类 ⇒ 定理也被开出一份空白稿，c 必红。"""
    monkeypatch.setattr(CL, "_blank_draft_kinds",
                        lambda: tuple(S.STATEMENT_KINDS))
    st = _ws(tmp_path, concept=False, definition=False, theorem=True)
    got = _round(st)
    assert got.get("count") == 1, got
    rec = _opened(got, "000002")
    assert rec.get("source_kind") == "blank", rec
    assert (pathlib.Path(st.root) / str(rec["path"])).is_file(), rec
    assert "000002" not in {str(r.get("stmt_id"))
                            for r in (got.get("skipped_no_draft") or [])}, got


# ================================================================ h verbatim

def test_h_the_blank_proposition_is_the_ledger_text_verbatim(tmp_path) -> None:
    """h：空白稿的 `## 命题` 与台账逐字相同；改一个字 ⇒ 同一把尺子红。"""
    st = _ws(tmp_path, concept=False, definition=False, theorem=False)
    conftest.seed_statement_row(
        st, stmt_id="000000", kind="concept", origin="own_result",
        statement_full=CONCEPT)
    got = _round(st)
    rec = _opened(got, "000000")
    _rel, text = _copy_text(st, rec)
    assert _proposition_problems(text, CONCEPT) == [], _proposition_problems(text, CONCEPT)
    # 反真空：只改一个字，尺子必须非空（绿不是"读了任何一段正文都算"）
    mutated = text.replace("红色互连集", "红色互连集合")
    assert mutated != text, "反真空没改到 `## 命题` 里的字"
    assert _proposition_problems(mutated, CONCEPT), (
        "改了一个字竟然还绿 ⇒ h 没在量「逐字」")
