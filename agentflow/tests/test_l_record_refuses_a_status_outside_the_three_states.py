# -*- coding: utf-8 -*-
"""判据：`formal.record` 的 `status` 只收三态或「没声称」，词表外受控拒 `bad_status`。

## 这一条钉什么（DECISIONS 6）

`status` 是调用方口述的读数（`verified` / `failed` / `unknown`），只用于对账；
但入口此前不校验它。`status="verifyed"` 会原样写进 `observations.status`，同时
把一行明明现跑 verified 的记录降成 `heuristic`/`inconclusive`（上游拼错一次，
台账既坏又被降档）。三态纪律下 `unknown` 是「没查成」的结论，不是非法值的垃圾桶：
词表外 ⇒ 入口受控拒（`recorded=False`、`refused=True`、`refusal_reason=invalid_params`、
`reason=bad_status`），不起检查器、不写行。

## 反真空

把校验函数 `_status_refusal` 打桩成「永远合法」⇒ 同一个 `status="verifyed"` 必须
恢复成「写进去一行」并留下 `observations.status="verifyed"`（复现旧缺陷）。
"""
from __future__ import annotations

import pathlib

import pytest

from agentflow import schema as S
from agentflow.agent_l import AgentL
from agentflow.agent_l import record as REC
from agentflow.store import Store

_REL = "code/formal/plain.lean"


def _fresh_reading(*, status: str, verified: bool) -> dict:
    """检查器现跑的一份读数（三态之一；`_finalize` 保证只可能是这三档）。"""
    return {
        "checked": True, "verified": verified, "claim": "theorem t : True",
        "reason": status, "detail": "ok", "verifier_output": "ok",
        "missing_imports": [], "verifier_status": status,
        "exit_code": 0 if status == "verified" else 1,
        "status": status, "problems": [],
        "lean": {"version": "4.7.0", "lean_path": "lean"},
        "lean_path": "lean",
    }


def _env(tmp_path: pathlib.Path, *, fresh: dict):
    """最小工作区 + 一条在册命题 + 一个 `.lean` 产物；`check_formal` 打桩成 `fresh`。"""
    tmp_path.mkdir(parents=True, exist_ok=True)
    st = Store(tmp_path)
    st.init()
    (tmp_path / "code" / "formal").mkdir(parents=True, exist_ok=True)
    (tmp_path / _REL).write_text("theorem t : True := trivial\n", encoding="utf-8")
    with st.tx("statements", actor="probe") as tx:
        tx.upsert("statements", S.Statement(
            stmt_id="000001", origin="own_result", kind="theorem", label="t",
            statement_full="theorem t : True", proof_text="1. trivial",
            status="active", created_at=S.now_iso(),
            quote_reason="自产结果：不适用引文回验",
        ).to_dict(), note="seed")
    agent = AgentL(st, workspace_root=tmp_path)
    calls = {"n": 0}

    def _check(*_a, **_kw):
        calls["n"] += 1
        return dict(fresh)

    agent.check_formal = _check
    return st, agent, calls


def test_bad_status_is_refused_before_any_side_effect(tmp_path: pathlib.Path) -> None:
    """负控：拼错的 status ⇒ `bad_status` 受控拒；不读检查器、不写 experiments。"""
    st, agent, calls = _env(tmp_path, fresh=_fresh_reading(status="verified", verified=True))
    out = agent.record("000001", _REL, status="verifyed")
    assert out["recorded"] is False, out
    assert out["refused"] is True and out["refusal_reason"] == "invalid_params", out
    assert out["reason"] == "bad_status", out
    detail = str(out["detail"])
    assert "verifyed" in detail and "verified" in detail and "unknown" in detail, detail
    assert st.rows("experiments") == [], "被拒的那一次居然写了行"
    assert calls["n"] == 0, "词表外的 status 不该走到检查器（入口先收口）"

    # 空白/近义写法同样不合法：不 strip、不猜近义词。
    for bad in (" verified ", "ok", "TRUE"):
        other = agent.record("000001", _REL, status=bad)
        assert other["recorded"] is False and other["reason"] == "bad_status", (bad, other)
    assert calls["n"] == 0 and st.rows("experiments") == []


def test_valid_three_states_and_absent_status_keep_the_old_behavior(
        tmp_path: pathlib.Path) -> None:
    """正控：None/空、verified、unknown、failed 四条合法路径逐条保持原口径。"""
    # ① 不传 status ⇒ 采检查器现跑（verified ⇒ proof）
    st, agent, _calls = _env(tmp_path / "a", fresh=_fresh_reading(status="verified", verified=True))
    got = agent.record("000001", _REL)
    assert got["recorded"] is True and got["status"] == "verified", got
    assert got["verified"] is True and got["evidence_kind"] == "proof", got
    row = st.rows("experiments")[0]
    assert row["observations"]["status"] == "verified", row["observations"]

    # ② 空串 = 没声称（与不传同义）
    st2, agent2, _c = _env(tmp_path / "b", fresh=_fresh_reading(status="verified", verified=True))
    got2 = agent2.record("000001", _REL, status="")
    assert got2["recorded"] is True and got2["status"] == "verified", got2
    assert st2.rows("experiments")[0]["observations"]["status"] == "verified"

    # ③ 显式 unknown 是合法的「降档」：允许，落 heuristic/inconclusive
    st3, agent3, _c3 = _env(tmp_path / "c", fresh=_fresh_reading(status="verified", verified=True))
    got3 = agent3.record("000001", _REL, status="unknown")
    assert got3["recorded"] is True and got3["status"] == "unknown", got3
    assert got3["verified"] is False and got3["evidence_kind"] == "heuristic", got3
    row3 = st3.rows("experiments")[0]
    assert row3["observations"]["status"] == "unknown", row3["observations"]
    assert row3["result"] == "inconclusive", row3

    # ④ 现跑 failed 时显式说 failed：不是 mismatch，照记 failed
    st4, agent4, _c4 = _env(tmp_path / "d", fresh=_fresh_reading(status="failed", verified=False))
    got4 = agent4.record("000001", _REL, status="failed")
    assert got4["recorded"] is True and got4["status"] == "failed", got4
    assert st4.rows("experiments")[0]["observations"]["status"] == "failed"


def test_removing_the_status_gate_lets_the_bad_status_through(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空：把 `_status_refusal` 打桩成「永远合法」⇒ 同一个输入写坏一行（旧缺陷）。"""
    st, agent, calls = _env(tmp_path, fresh=_fresh_reading(status="verified", verified=True))
    monkeypatch.setattr(REC, "_status_refusal", lambda _status: "")
    out = agent.record("000001", _REL, status="verifyed")
    assert out["recorded"] is True, out
    assert out["status"] == "verifyed", out
    row = st.rows("experiments")[0]
    assert row["observations"]["status"] == "verifyed", row["observations"]
    assert row["evidence_kind"] == "heuristic" and row["result"] == "inconclusive", row
    assert calls["n"] == 1, "反真空下这次才真的起了检查器"


def test_the_reason_code_is_in_the_one_vocabulary() -> None:
    """计数/词表：`bad_status` 是 README 词表的第 9 个 record 拒信码，且不是 returns 键。"""
    from agentflow.agent_l._support import FORMAL_REASONS, FORMAL_REASONS_L, RECORD_REASONS

    assert RECORD_REASONS == (
        "statement_not_found", "statement_body_empty", "reading_mismatch",
        "artifact_not_lean", "proof_path_not_found", "proof_path_unspecified",
        "proof_path_artifact_mismatch", "bad_path_source", "bad_status",
    ), RECORD_REASONS
    assert set(FORMAL_REASONS) <= set(FORMAL_REASONS_L)
    assert len(RECORD_REASONS) == 9 and len(FORMAL_REASONS_L) == 30
