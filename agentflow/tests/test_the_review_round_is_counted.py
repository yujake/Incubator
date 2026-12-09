# -*- coding: utf-8 -*-
"""B1 判据：同一份稿的第 N 次送审必须数得出来、留得下来（只加读数，不改判定）。

## 这一组守什么

1. 计数实现（`sign_counting.submission_rounds`）：同一份稿 + 同一份正文 sha 的第 3 次
   送审必须数成 3，且逐轮性质（`fault_kind`）留在 `items` 里；换 sha / 换稿都重新起算。
   改前红（逐字）：盘上只有 `review_pass` / `review_call`（这一趟的第几轮），没有任何
   一处回答"这是同一份正文的第几次送审"——`submission_rounds` 这个名字在旧树上不存在。
2. F 的 `step`：这一轮送审的读数必须落进 history 与返回值（`review_rounds`），
   于是"为什么还在送"不必靠人数台账行。
3. 反真空：把计数打桩成恒 1（或"没查成"）⇒ 同一份盘面不再触发任何按轮数的行为，
   第 2 条的绿只可能来自这一次真读数。
"""
from __future__ import annotations

import json
import pathlib
import sys
from typing import Any

import pytest

_ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(_ROOT / "src"))

from agentflow import agent_f as AF
from agentflow import sign_counting as SC
from agentflow import verifications as VR
from agentflow.store import Store

BUDGET = {"max_rounds": 6, "max_parallel_subgoals": 2,
          "max_persist_attempts": 2, "max_depth": 2}
A = "agent-F-F1"
MS = "manuscripts/B/b-proof-000900.md"
SHA = "a" * 64


def _sg(sid: str = "s1") -> dict[str, Any]:
    return {
        "sid": sid, "text": "子目标一：把界算出来", "owner": "F", "status": "todo",
        "evidence_ids": [], "experiment_ids": [], "proof_experiment_ids": [],
        "blocked_reason": "", "attempts": 0, "negation_kind": None,
        "testable": "能判：算出常数",
    }


def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


def _verification_rows(ws: pathlib.Path, *, n: int, kinds: list[str] | None = None,
                       advisory: str = "", axis: str = "fault") -> None:
    """直接落 n 行验证台账（不跑模型）：同一份稿、同一份正文 sha、每趟一个 review_call。

    `kinds` 给每一轮的 `fault_kind`（axis=fault 时）；axis=clean 时 `fault_kind` 恒空、
    建议的性质走 `advisory_kind`（B3 的那条口径）。
    """
    kinds = list(kinds or ["math"] * n)
    rows = []
    for i in range(1, n + 1):
        kind = str(kinds[i - 1]) if axis == "fault" else ""
        rows.append({
            "verification_id": f"v-{i:06d}",
            "statement_id": "000900", "stmt_id": "000900",
            "verifier": "agent-V-V1", "verdict": ("有毛病" if axis == "fault" else "成立"),
            "defect_step": (3 if axis == "fault" else None),
            "quote": "",
            "why": "判据夹具：这一轮的意见",
            "findings": ([{"step": 3, "level": "warning", "detail": "夹具：一条建议"}]
                         if axis == "fault" else []),
            "unresolved_errors": 0,
            "citation_checks": [],
            "proof_sha256": SHA, "proof_chars": 128,
            "round": i,
            "review_pass": 1, "review_call": f"call{i:02d}",
            "manuscript": MS,
            "at": f"2026-12-09T09:{i:02d}:00+08:00",
            "secretary_judge": {
                "axis": axis, "checked": True, "decision": "",
                "fault_kind": kind, "fault_cause": "", "report_gap": "",
                "advisory_kind": (advisory if axis == "clean" else ""),
            },
        })
    path = ws / "verifications" / "000900.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
                    encoding="utf-8", newline="\n")


def _seed_plan(store: Store, *, history: list[dict[str, Any]] | None = None,
               rounds: int = 0, status: str = "attacking") -> str:
    hist = [dict(h) for h in (history or [])]
    with store.tx("attack_plans", actor="test", note="judge:seed") as tx:
        pid = tx.alloc_id("plan")
        tx.upsert("attack_plans", {
            "plan_id": pid, "problem": "判据夹具：同一份稿反复送审", "problem_key": "PK-B1",
            "status": status, "rounds": int(rounds), "budget": dict(BUDGET),
            "subgoals": [_sg()], "history": hist, "depth": 0,
            "best_partial": "", "created_by": A,
        })
    return pid


def _row(store: Store, pid: str) -> dict[str, Any]:
    return next(dict(r) for r in store.rows("attack_plans")
                if str(r.get("plan_id")) == str(pid))


def _proof_history(round_no: int = 1) -> dict[str, Any]:
    return {
        "round": round_no, "sid": "s1", "action": "proof", "outcome": "progress",
        "detail": "判据夹具：这一轮落了稿", "evidence": [],
        "at": "2026-12-09T08:50:00+08:00",
        "manuscript_path": MS, "proof_sha256": SHA,
    }


# ====================================================================== 1：计数
def test_the_third_submission_of_the_same_text_is_counted(tmp_path: pathlib.Path) -> None:
    """同一份稿 + 同一份正文的第 3 次送审必须数成 3，逐轮性质逐条在。

    改前红（逐字）：旧树没有 `submission_rounds` 这个名字；盘上只有"这一趟的第几轮"
    （`review_pass`），"同一份正文第几次送审"没有任何一处回答。
    """
    ws = tmp_path / "ws"
    ws.mkdir(parents=True)
    _verification_rows(ws, n=3, kinds=["math", "style", "style"])

    got = SC.submission_rounds(ws, manuscript=MS, proof_sha256=SHA)
    assert got["checked"] is True, got
    assert got["submissions"] == 3, ("第 3 次送审没有数成 3", got)
    assert got["rounds"] == 3, got
    assert [one["fault_kind"] for one in got["items"]] == ["math", "style", "style"], got
    assert got["kinds"] == {"math": 1, "style": 2}, got

    # 换 sha / 换稿都必须重新起算（计数单位是「稿路径 + 正文 sha」）。
    other_sha = SC.submission_rounds(ws, manuscript=MS, proof_sha256="b" * 64)
    assert other_sha["checked"] is True and other_sha["submissions"] == 0, other_sha
    other_ms = SC.submission_rounds(ws, manuscript="manuscripts/B/b-proof-000901.md",
                                    proof_sha256=SHA)
    assert other_ms["checked"] is True and other_ms["submissions"] == 0, other_ms


# ============================================================ 2：F 的 step 留痕
def test_the_round_reading_lands_in_the_plan_history_and_return(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """送到第 N 次时，`step` 的 history 与返回值都要带 `review_rounds`（读数留痕）。

    改前红（逐字）：`step` 的 history 行只有 `v_sign` 的四档，没有"这是同一份正文的
    第几次送审"，也没有"前几轮是 math 还是 style"。
    """
    need = int(VR.SIGN_STREAK_NEED)
    store = _ws(tmp_path)
    _verification_rows(store.root, n=need, kinds=["math"] * need)   # 恰好在门槛上
    pid = _seed_plan(store, history=[_proof_history()], rounds=1)
    monkeypatch.setattr(AF.AgentF, "_finish_gate",
                        lambda self, row: {"checked": True, "finished": False,
                                           "why": "夹具：稿没签"})
    f = AF.AgentF(store, config={"workspace_root": store.root}, actor=A)

    out = f.step(pid)
    assert out.get("review_rounds", {}).get("checked") is True, out
    assert out["review_rounds"]["submissions"] == need, (
        f"第 {need} 次送审的读数没随返回值出去", out.get("review_rounds"))
    assert out["review_rounds"]["kinds"] == {"math": need}, out["review_rounds"]
    hist = list(_row(store, pid).get("history") or [])
    assert hist and hist[-1].get("review_rounds", {}).get("submissions") == need, (
        "这一轮的送审读数没落进 history", hist[-1] if hist else None)


# ================================================== 3：超过门槛 ⇒ 受控停机、留痕
def test_more_than_the_threshold_stops_the_plan_and_leaves_the_reading(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """同一份正文送审超过 `SIGN_STREAK_NEED` 次、稿还没签 ⇒ stalled + 「请人裁定」。

    门槛不另造常数：`VR.SIGN_STREAK_NEED`（settings.sign_streak_need / 缺省 3）。
    改前红（逐字）：同一份盘面下 `step` 照常推进（稿没签 ⇒ 两条停止判据都被
    `_finish_gate` 短路），永久送下去。
    """
    need = int(VR.SIGN_STREAK_NEED)
    store = _ws(tmp_path)
    _verification_rows(store.root, n=need + 1, kinds=["style"] * (need + 1))
    pid = _seed_plan(store, history=[_proof_history()], rounds=1)
    monkeypatch.setattr(AF.AgentF, "_finish_gate",
                        lambda self, row: {"checked": True, "finished": False,
                                           "why": "夹具：稿没签"})
    f = AF.AgentF(store, config={"workspace_root": store.root}, actor=A)

    out = f.step(pid)
    row = _row(store, pid)
    assert out.get("unconverged") is True, out
    assert out.get("status") == "stalled", out
    assert "未收敛，请人裁定" in str(out.get("reason") or ""), out.get("reason")
    assert row.get("status") == "stalled", row.get("status")
    assert out.get("review_rounds", {}).get("submissions") == need + 1, out.get("review_rounds")
    hist = list(row.get("history") or [])
    assert hist and str(hist[-1].get("action") or "") == "stop", hist[-1] if hist else None
    assert hist[-1].get("review_rounds", {}).get("submissions") == need + 1, hist[-1]
    assert "未收敛，请人裁定" in str(row.get("best_partial") or ""), row.get("best_partial")


# ============================================================== 4：反真空（摘掉计数）
def test_stubbing_the_count_removes_the_stop(tmp_path: pathlib.Path,
                                             monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空：把计数实现打桩成恒 1 ⇒ 同一份盘面不再受控停机。

    没有这一条，第 3 条的绿可能来自别处顺手判停（例如轮数用尽），而不是"同一份正文
    送审次数超过门槛"这一次读数。
    """
    need = int(VR.SIGN_STREAK_NEED)
    store = _ws(tmp_path)
    _verification_rows(store.root, n=need + 1, kinds=["style"] * (need + 1))
    pid = _seed_plan(store, history=[_proof_history()], rounds=1)
    monkeypatch.setattr(AF.AgentF, "_finish_gate",
                        lambda self, row: {"checked": True, "finished": False,
                                           "why": "夹具：稿没签"})
    monkeypatch.setattr(
        SC, "submission_rounds",
        lambda root, *, manuscript, proof_sha256: {
            "checked": True, "manuscript": str(manuscript),
            "proof_sha256": str(proof_sha256), "submissions": 1, "rounds": 1,
            "items": [], "kinds": {"style": 1}, "why": "反真空：计数被打桩成 1"})
    f = AF.AgentF(store, config={"workspace_root": store.root}, actor=A)

    out = f.step(pid)
    assert not out.get("unconverged"), ("计数摘掉了还在按轮数停", out)
    assert _row(store, pid).get("status") != "stalled", _row(store, pid).get("status")


if __name__ == "__main__":          # pragma: no cover - 手工跑这一份时用
    raise SystemExit(pytest.main([__file__, "-q"]))
