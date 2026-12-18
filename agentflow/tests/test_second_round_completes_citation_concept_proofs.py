# -*- coding: utf-8 -*-
"""引文类概念（external_lit concept）必须在第二轮优化补全良定义证明稿。

## 现场（2026-12-18 orientation 真机，停机后取证）

- A 的文献抽取经 B 的 `own.run_once`（t-000009）批量登记了 30 条 external_lit concept：
  `proof_text` 全空、`bits.reviewed` 全 False、`created_by=t-000009`；
- 二阶段自驱 `open_optimization_drafts()` 一轮开了 20 份空白 b 稿，`## 证明` 全是
  「待写：良定性证明（存在 / 与选择无关 / 范围与类型 / 无循环）」；
- 旧 `stage_two` 只把「还没开过」的 blank 放 `blank` / `debt`；开过的概念既没有旧正文
  （不进 `unwashed`），又已 opened（不进 `blank` / `debt`）⇒ 从三处全掉出去，
  `next_action` 只点 `unwashed` 的 3 条命题、不点任何概念；第二次拍 `next_action == ""`、
  why 说「没有欠洗的证明」；
- `closing._optimization_next_step` 对已开稿、但行上尚无正文的引文概念只输出
  「文献术语：补 quote_span / page_range … 没有可复制的原稿」，不指向已开的 b 稿；
  `OPTIMIZATION_ORIGIN_COLUMNS` 又把 external_lit 一概写成「不算欠优化、不是洗稿」。

## 判据（零真实模型调用；tmp_path 工作区）

| # | 判据 | 反真空 |
|---|---|---|
| a | external_lit concept 的 run_once 自驱拍：自动开空白 b 稿后，同一回执 `blank_open_count=1`、逐条点名 stmt + `manuscripts/B/b-proof-000000.md`；`next_action` 含 概念/良定义/四件/`fs.edit`/`V.verify_proof`/`ingest_manuscript`/`path_group` | 旧代码 `blank_open` 不存在 ⇒ a 红 |
| b | 第二次拍（稿已开、未写/未签）：`blank_open_count=1`、`next_action` 仍非空且指向同一份 b 稿；不能再是「没有欠洗的证明」 | 旧代码第二次 `next_action == ""` ⇒ b 红 |
| c | `stage_two.blank_open` 逐条的 `next_step`：指向已开 b 稿 + well_defined 四件 + V + 优化线收录，并保留 external_lit 的 quote_span / page_range 来源提示；不是「没有可复制的原稿」 | 旧代码只留 blank、没有 blank_open ⇒ c 红 |
| d | 000020 同形（已开稿、行上无正文）：`_StageTwoSelfDrive._opened_concept_next_step` 仍给已开 b 稿四件/送 V/收录路径，并保留 quote_span；反真空：没有 path 时也不退回「文献术语补 quote_span」那条 | 旧代码 opened 不参与 ⇒ d 红 |
"""
from __future__ import annotations

import pathlib
import sys

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import conftest  # noqa: E402
from agentflow import conductor as CND  # noqa: E402
from agentflow import schema as S  # noqa: E402
from agentflow.agent_b import AgentB  # noqa: E402
from agentflow.agent_b.stage_two import _StageTwoSelfDrive  # noqa: E402
from agentflow.store import Store  # noqa: E402

TASK_ID = "t-000001"
CONCEPT = ("定义（H-factor，夹具）：若图 G 的顶点集能分成 n/h 个两两不交的 h 点集、"
           "每个点集都同构于 H，则称 G 含 H-factor。")
PLACEHOLDER = "待写：良定性证明（存在 / 与选择无关 / 范围与类型 / 无循环）"


def _ws(tmp_path: pathlib.Path) -> Store:
    """一条 external_lit 概念（无 proof_text、无源稿）+ B 自己的任务行。"""
    st = Store(tmp_path / "ws")
    st.init()
    (pathlib.Path(st.root) / "manuscripts" / "B").mkdir(parents=True, exist_ok=True)
    conftest.seed_statement_row(
        st, stmt_id="000000", kind="concept", origin="external_lit",
        label="H-factor", statement_full=CONCEPT, status="active",
        source_lit_id="000000")
    with st.tx("tasks", actor="fixture") as tx:
        tx.upsert("tasks", S.Task(
            task_id=TASK_ID, role="B", action="run_once", called_by="user",
            status="running", input_key="B.run_once",
            detail="夹具：引文类概念的二阶段优化", started_at=conftest.TS).to_dict())
    return st


def _agent(st: Store) -> AgentB:
    return conftest.b_form_gate_ok(AgentB(st, extractor=None, extract_text=None, config={}))


def _once(st: Store):
    with CND.calling_as(TASK_ID, "B"):
        return _agent(st).run_once()


def test_a_the_open_blank_concept_is_named_in_blank_open_and_next_action(
        tmp_path: pathlib.Path) -> None:
    st = _ws(tmp_path)
    got = _once(st)
    stage = dict(got.stage_two or {})
    assert stage.get("checked") is True and stage.get("enabled") is True, stage
    assert stage.get("unwashed_count") == 0, stage
    assert stage.get("blank_open_count") == 1, stage
    items = list(stage.get("blank_open") or [])
    assert [str(x.get("stmt_id")) for x in items] == ["000000"], items
    one = dict(items[0])
    assert one.get("prompt_class") == "well_defined", one
    assert one.get("paths") == ["manuscripts/B/b-proof-000000.md"], one
    assert one.get("copies") == ["000000"], one
    act = str(stage.get("next_action") or "")
    for word in ("概念", "良定义", "存在", "与选择无关", "范围与类型", "无循环",
                 "manuscripts/B/b-proof-000000.md", "fs.edit", "V.verify_proof",
                 "ingest_manuscript", "path_group"):
        assert word in act, (word, act)
    why = str(stage.get("why") or "")
    assert "blank_open" in why, why
    assert "没有欠洗的证明" not in why, why


def test_b_second_beat_keeps_the_opened_concept_as_a_debt_and_action(
        tmp_path: pathlib.Path) -> None:
    st = _ws(tmp_path)
    _once(st)
    second = _once(st)
    stage = dict(second.stage_two or {})
    # 稿已经开过：blank/debt 不再重复开；但它仍欠四件，blank_open 必须继续点名。
    assert stage.get("blank_count") == 0, stage
    assert stage.get("debt_count") == 0, stage
    assert stage.get("unwashed_count") == 0, stage
    assert stage.get("blank_open_count") == 1, stage
    assert [str(x.get("stmt_id")) for x in (stage.get("blank_open") or [])] == ["000000"]
    act = str(stage.get("next_action") or "")
    assert act and "manuscripts/B/b-proof-000000.md" in act, act
    assert "V.verify_proof" in act and "ingest_manuscript" in act, act
    assert "没有欠洗的证明" not in str(stage.get("why") or ""), stage


def test_c_blank_open_items_carry_the_opened_b_draft_next_step(
        tmp_path: pathlib.Path) -> None:
    st = _ws(tmp_path)
    got = _once(st)
    stage = dict(got.stage_two or {})
    one = dict((stage.get("blank_open") or [])[0])
    step = str(one.get("next_step") or "")
    for word in ("已开 b 稿", "manuscripts/B/b-proof-000000.md", "well_defined",
                 "存在", "与选择无关", "范围与类型", "无循环",
                 "V.verify_proof", "ingest_manuscript", "quote_span", "page_range"):
        assert word in step, (word, step)
    assert "没有可复制的原稿" not in step, step


def test_d_opened_concept_with_no_row_draft_still_points_to_the_b_draft() -> None:
    """000020 同形：已开稿，但行上没有 proof_text / draft.available=False。"""
    step = _StageTwoSelfDrive._opened_concept_next_step({
        "stmt_id": "000020", "kind": "concept", "origin": "external_lit",
        "paths": ["manuscripts/B/b-proof-000020.md"], "copies": ["000020"]})
    for word in ("已开 b 稿", "manuscripts/B/b-proof-000020.md", "well_defined",
                 "存在", "与选择无关", "范围与类型", "无循环",
                 "V.verify_proof", "ingest_manuscript", "quote_span", "page_range"):
        assert word in step, (word, step)
    assert "没有可复制的原稿" not in step, step
    # 反真空：即便来源路径没解析出来，也不能改口说「不是洗稿/没有可复制原稿」。
    bare = _StageTwoSelfDrive._opened_concept_next_step({"stmt_id": "000020"})
    assert "已开 b 稿" in bare and "well_defined" in bare, bare
