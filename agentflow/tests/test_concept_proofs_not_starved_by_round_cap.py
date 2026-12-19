# -*- coding: utf-8 -*-
"""概念良定性证明的饥饿根因：轮预算被已开稿占满 + 下一步先讲定理洗稿。

现场（2026-12-19，projects/orientation 只读）：154 concept 中 91 条早期已按
difficulty 放弃，63 条 active 里 5 条已签；58 条 active 未签概念全在候选面，
但只有 18 条开过空白 b 稿，40 条从未开。stage_two 回执反复：
`blank 15 / debt 15 / opened [] / skip_open 20` —— open_optimization_drafts
先用 `rows[:20]` 切候选、再 skip 已开的 18 条低号概念，轮预算被占满，新概念
永远轮不到。已开的 15 条概念稿则在 next_action 里排在「还有 N 条没洗」之后，
15 小时无人写。

本判据钉三件事：
1. cap 只数这一轮新开的稿，已开的只记账不占名额；
2. stage_two 在已开概念占头部时仍能开到后面的新概念空白稿；
3. next_action 把已开概念良定义欠账排在定理洗稿之前（先写已开稿的四件）。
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
from agentflow.agent_b.open_polish_copy import opened_polish_sources  # noqa: E402
from agentflow.store import Store  # noqa: E402

TASK_ID = "t-000001"


def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    (pathlib.Path(st.root) / "manuscripts" / "B").mkdir(parents=True, exist_ok=True)
    with st.tx("tasks", actor="fixture") as tx:
        tx.upsert("tasks", S.Task(
            task_id=TASK_ID, role="B", action="run", called_by="user",
            status="running", input_key="B.run",
            detail="夹具：概念良定义轮预算饥饿", started_at=conftest.TS).to_dict())
    return st


def _concept(st: Store, sid: str, n: int) -> None:
    conftest.seed_statement_row(
        st, stmt_id=sid, kind="concept", origin="own_result",
        label=f"夹具概念 {n}",
        statement_full=f"定义（夹具 {n}）：设 X 是一个有限集合，若它满足条件 P{n}，"
                       f"则称 X 为夹具概念 {n}。")


def _agent(st: Store) -> AgentB:
    return conftest.b_form_gate_ok(
        AgentB(st, extractor=None, extract_text=None, config={}))


def _files(st: Store) -> list[str]:
    return sorted(p.name for p in
                  (pathlib.Path(st.root) / "manuscripts" / "B").glob("b-proof-*.md"))


def test_round_cap_counts_new_drafts_not_already_open_ones(tmp_path) -> None:
    st = _ws(tmp_path)
    for i in range(20):
        _concept(st, f"{i:06d}", i)
    with CND.calling_as(TASK_ID, "B"):
        first = _agent(st).open_optimization_drafts(limit=0)
    assert first.get("count") == 20, first
    assert len(_files(st)) == 20

    # 后 25 条概念（高号）还没开；已开的 20 条低号仍在候选表头部。
    for i in range(20, 45):
        _concept(st, f"{i:06d}", i)
    with CND.calling_as(TASK_ID, "B"):
        second = _agent(st).open_optimization_drafts()
        third = _agent(st).open_optimization_drafts()
        fourth = _agent(st).open_optimization_drafts()

    assert second.get("count") == 20, (
        "轮预算被已开稿占满：新概念一条都没开", second)
    assert [x["stmt_id"] for x in second.get("opened") or []] == [
        f"{i:06d}" for i in range(20, 40)]
    assert len(second.get("skipped_open") or []) == 20, second.get("skipped_open")
    assert third.get("count") == 5, third
    assert [x["stmt_id"] for x in third.get("opened") or []] == [
        f"{i:06d}" for i in range(40, 45)]
    assert fourth.get("count") == 0, fourth
    assert len(fourth.get("skipped_open") or []) == 45, fourth.get("skipped_open")
    assert len(_files(st)) == 45
    opened = opened_polish_sources(st)
    assert opened.get("checked") is True and opened.get("count") == 45, opened


def test_stage_two_opens_new_concepts_behind_an_already_open_head(tmp_path) -> None:
    st = _ws(tmp_path)
    for i in range(20):
        _concept(st, f"{i:06d}", i)
    with CND.calling_as(TASK_ID, "B"):
        stage1 = dict(_agent(st)._stage_two_self_drive())
    assert stage1.get("blank_open_count") == 20, stage1

    # 第二批概念进来后，旧概念已占据候选表头部；二阶段仍必须能开出新稿。
    for i in range(20, 45):
        _concept(st, f"{i:06d}", i)
    with CND.calling_as(TASK_ID, "B"):
        stage2 = dict(_agent(st)._stage_two_self_drive())
    assert stage2.get("checked") is True, stage2
    assert [x.get("stmt_id") for x in (stage2.get("opened") or []) if x.get("ok")] == [
        f"{i:06d}" for i in range(20, 40)], stage2.get("opened")
    # blank_count 是这一拍开稿前的快照（25 条未开）；本拍开 20 后剩 5 条债务。
    assert stage2.get("blank_count") == 25, stage2
    assert stage2.get("debt_count") == 5, stage2
    assert stage2.get("blank_open_count") == 40, stage2
    act = str(stage2.get("next_action") or "")
    assert "概念/定义的良定义证明没完成" in act, act[:400]
    assert "还没开 b 稿" in act, act[:600]


def test_next_action_puts_opened_concept_proofs_before_unwashed_theorems(
        tmp_path) -> None:
    st = _ws(tmp_path)
    _concept(st, "000000", 0)
    conftest.seed_statement_row(
        st, stmt_id="000001", kind="theorem", origin="own_result",
        statement_full="命题（夹具）：若 n≥3，则夹具结论成立。",
        proof_text="1. 显然。\n2. 由定义得证。")
    with CND.calling_as(TASK_ID, "B"):
        stage = dict(_agent(st)._stage_two_self_drive())
    assert stage.get("blank_open_count") == 1, stage
    assert stage.get("unwashed_count") == 1, stage
    act = str(stage.get("next_action") or "")
    i_concept = act.find("良定义证明没完成")
    i_theorem = act.find("条没洗")
    assert i_concept >= 0 and i_theorem >= 0, act
    assert i_concept < i_theorem, (
        "已开概念稿仍是第二优先：B 会先做定理洗稿，概念良定义永久挨饿", act)
