# -*- coding: utf-8 -*-
"""点名优化 vs 自动二阶段的政策判据（2026-12-22 业主口径）。

- 自动二阶段：只对「没有真 V 签」的稿（未签 / V 签占位稿 / 缺良定义证明的概念空白稿）；
  已有真 V 签的自产稿不再自动进入二阶段，也不拦 B 收工。
- 点名优化：G/C→D→B 指名要优化的 stmt，「只看未优化」（已优化才跳过）；不再看 V 签/归属。
- 良定义义务保留：概念/定义没有真 V 签的良定义证明时仍在自动范围内。
"""
from __future__ import annotations

import pathlib

import pytest

import _same_statement_stub  # noqa: F401
import conftest
import test_b_stage_two_is_not_locked_out as ST
import test_definition_gets_a_well_defined_draft as DEF
import test_optimization_scope_is_the_instances_own_batch as T
from _same_statement_stub import wire_for_secretary
from agentflow import closing as CL
from agentflow import conductor as CND
from agentflow import evidencebits as EB


def _wire(monkeypatch) -> None:
    wire_for_secretary(monkeypatch)


def _cand_row(st, sid: str) -> dict:
    cand = CL.statements_optimization_candidates(st)
    return next(r for r in cand["rows"] if r.get("stmt_id") == sid)


def test_a_real_v_signed_own_proof_is_not_auto_required_but_can_be_named(
        tmp_path, monkeypatch) -> None:
    """真 V 签自产稿：不自动二阶段、不拦收工；被点名时只看未优化。"""
    _wire(monkeypatch)
    st = T._ws(tmp_path)
    T._seed_task(st, "t-000001", instance="B1")
    T._seed_task(st, "t-000002", instance="B2")
    a = T._register(st, actor="agent-B-B1", body=T.BODY_A, prop=T.PROP)
    row = _cand_row(st, a["sid"])
    assert row["proof_source"] == "own" and row["optimized_state"] == "false", row
    assert row["optimization_required"] is False, row
    assert row["optimization_obligation"] == "targeted_only", row
    b2 = T._b(st, actor="agent-B-B2")
    with CND.calling_as("t-000002", "B", instance="B2"):
        batch = b2.open_optimization_drafts()
    assert batch.get("count") == 0 and not batch.get("opened"), batch
    assert a["sid"] in [x.get("stmt_id") for x in batch.get("skipped_not_required") or []], batch
    # 点名优化：只看未优化 —— 别的 B 被点名也能开，不必是提交者/真签。
    with CND.calling_as("t-000002", "B", instance="B2"):
        named = b2.open_polish_copy(statement_id=a["sid"])
    assert named.get("ok") is True, named
    with CND.calling_as("t-000002", "B", instance="B2"):
        again = b2.open_polish_copy(statement_id=a["sid"])
    assert again.get("refused") == "optimization_in_progress", again
    gate = T._reading(st, instance="B1", task_id="t-000001")["final_gate"]
    assert gate.get("code") in (None, ""), gate


def test_b_no_real_v_sign_still_auto_optimizes_and_blocks(
        tmp_path, monkeypatch) -> None:
    """没有真 V 签（占位签/未签）：保留自动二阶段 + B 收工义务。"""
    _wire(monkeypatch)
    monkeypatch.setattr(EB, "reviewed_by_proof", lambda row: {})
    st = T._ws(tmp_path)
    T._seed_task(st, "t-000001", instance="B1")
    a = T._register(st, actor="agent-B-B1", body=T.BODY_A, prop=T.PROP)
    row = _cand_row(st, a["sid"])
    assert row["optimization_required"] is True, row
    assert row["optimization_obligation"] == "unsigned_v", row
    reading = T._reading(st, instance="B1", task_id="t-000001")
    gate = reading["final_gate"]
    assert gate.get("code") == "b_optimization_pending", gate
    assert reading["optimization"].get("pending_count") == 1, reading["optimization"]
    with CND.calling_as("t-000001", "B", instance="B1"):
        batch = T._b(st, actor="agent-B-B1").open_optimization_drafts()
    assert batch.get("count") == 1, batch
    assert batch["opened"][0]["stmt_id"] == a["sid"], batch["opened"][0]


def test_c_auto_required_follows_real_v_sign_not_proof_source() -> None:
    """`_optimization_auto_required`：看真 V 签；无真签（含占位）→ True；真签→ False。"""
    assert CL._optimization_auto_required({}, [1], real_signed={}) is True
    assert CL._optimization_auto_required({}, [1], real_signed={1: False}) is True
    assert CL._optimization_auto_required({}, [1], real_signed={1: True}) is False
    assert CL._optimization_auto_required({}, [], real_signed={}) is True


def test_d_well_defined_obligation_remains_for_concepts(tmp_path, monkeypatch) -> None:
    """良定义义务保留：没有真 V 签的概念空白稿仍必须自动二阶段。"""
    _wire(monkeypatch)
    st = DEF._ws(tmp_path, concept=True, definition=False, theorem=False)
    rows = CL.statements_optimization_candidates(st)["rows"]
    concept = next(r for r in rows if r["kind"] == "concept")
    assert concept["optimization_required"] is True, concept
    assert concept["optimization_obligation"] == "well_defined", concept
    assert concept["prompt_class"] == "well_defined", concept


def test_e_targeted_optimization_skips_an_already_optimized_statement(
        tmp_path) -> None:
    """点名优化也只看未优化：已优化（optimized=true）的稿再点名被 `already_optimized` 跳过。"""
    st = ST._ws(tmp_path)
    sid, _rel = ST._ingest_theorem(st)
    with CND.calling_as("t-000001", "B"):
        cp = ST._b(st).open_polish_copy(statement_id=sid)
    assert cp.get("ok") is True, cp
    copy_rel = str(cp.get("path") or "")
    landed = ST._b(st).land_manuscript(statement_id=sid, proof_text=ST.BODY_WASHED)
    assert landed.get("ok") is True, landed
    conftest.sign_for_the_gate(st.root, statement_id=sid, proof_text=ST.BODY_WASHED,
                               store=st, manuscript=copy_rel)
    ing = ST._b(st).ingest_manuscript(
        manuscript=copy_rel, target_stmt_id=sid, mode="apply",
        cells=["proof_text"], path_group=1)
    assert ing.get("ok") is True, ing
    assert EB.optimized_state(ST._row(st, sid), 1) == "true", ST._row(st, sid).get("bits")
    with CND.calling_as("t-000001", "B"):
        again = ST._b(st).open_polish_copy(statement_id=sid)
    assert again.get("ok") is False and again.get("refused") == "already_optimized", again
