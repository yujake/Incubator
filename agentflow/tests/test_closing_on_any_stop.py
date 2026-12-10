# -*- coding: utf-8 -*-
"""停手也跑收工门（P1 / G25）与「够票未落签」单列（P2 / G15）的判据。

## 病（真机读数，`temp/audit-gates/REPORT.md` P1 / P2）

- 「P1」：`_final_gate_reading` 唯一调用点是 `agent_loop.py::AgentLoop.run`（`shape == "final"`）。
  真机 `projects/paper-rewrite-3` 第二趟 M：88 分 07 秒 / 47 步 / `conductor.closing`
  「0 次」 / `stop_reason=no_progress_limit`，`agent_run_end` 的 44 个键里 9 个收工键
  「全部 ABSENT」 ⇒ 这一趟"没交东西"没有任何读数说。
- 「P2」：真机现盘 10 条 `statements_unsigned` 里 「8 条」是 `class=unissued`
  （V 的票 3/3 干净、`out/vsigns/<sha>.json` 没写盘），已悬 21 小时；而收工摘要只念
  "10 条无签"，读的人只会当"B 欠活"。

## 判据

| # | 造什么 | 期望 | 反真空 / 正控 |
|---|---|---|---|
| P1-a | 5 个回合同形业务拒 ⇒ `no_progress_limit` 收工，全程不调 `conductor.closing` | `agent_run_end.closing_on_stop` 有八格逐格结论 + blocker/warning 条数 + `can_close` | —— |
| P1-b | 同上，但把 `_closing_on_stop_reading` 摘掉 | `closing_on_stop` 不出现（这一条在旧代码上红） | 反真空 |
| P1-c | `final` 收工（门那一支已经跑过） | `state=already_ran`，且 `closing.check_closing` 「一次都没被调」 | 不重跑 |
| P1-d | 没有 store / 不在触发族 | `state=unknown` 且带理由；不在这族 ⇒ `{}` | 三态不静默 |
| P2-a | 3 条 3/3 干净、签文件缺 + 1 条从未送审 | `unissued_count=3`（逐号）/ `never_submitted_count=1`，两栏不混 | —— |
| P2-b | 同上，跑真门 | `rep.summary()` 有「够票未落签 3 条（逐号）」；`_final_gate_reading` 的 `closing_summary` 同号 | —— |
| P2-c | 同上，但把拆栏摘掉（回执里没有那四格） | 摘要里没有「够票未落签」、那条 warning 也不在（旧代码上红） | 反真空 |
| P2-d | 只有 1 条从未送审 | `unissued=0` / `never_submitted=1`；摘要不喊"够票未落签" | 正控 |

全部 tmp 工作区、零真模型调用；不读写 `projects/`。
"""
from __future__ import annotations

import json
import pathlib
from types import SimpleNamespace
from typing import Any

import pytest

# 同目录夹具模块（本仓既有做法；见 `test_the_refusal_beat_is_per_model_turn.py`）。
import test_the_refusal_beat_is_per_model_turn as BEAT  # noqa: E402
from agentflow import agent_loop as AL  # noqa: E402
from agentflow import closing as CL  # noqa: E402
from agentflow import conductor as CND  # noqa: E402
from agentflow import sessions as SS  # noqa: E402
from agentflow import verifications as VR  # noqa: E402
from agentflow.store import Store  # noqa: E402

TS = "2026-12-02T15:00:00+08:00"
PROOF = "取 δ=ε，逐点验证：|x-y|<δ ⇒ |f(x)-f(y)|<ε。"


# ---------------------------------------------------------------- P1 夹具


def _deny_turns(n: int) -> list[dict[str, Any]]:
    """n 个回合、每回合一条同形业务拒（`not_in_roster`）⇒ `no_progress_limit`。

    用真机同一件工具（`conductor.patrol_verdict`）与同一种拒：同一拒因连着
    `max_dead_loop` 个模型回合就判停（`_refusal_beat` 的唯一判据）。
    """
    return [BEAT._turn(BEAT._call("conductor_patrol_verdict",
                                  {"code": "t-999999", "verdict": "pass"}, f"c{i}"))
            for i in range(n)]


def _events(root: pathlib.Path) -> list[dict[str, Any]]:
    events, problems = SS.read_session(root, sid=BEAT.SID)
    assert not problems, problems
    return events


def _run_end(events: list[dict[str, Any]]) -> dict[str, Any]:
    ends = [e for e in events if str(e.get("kind") or "") == "agent_run_end"]
    assert len(ends) == 1, [e.get("kind") for e in events]
    return dict(ends[0])


def _closing_tool_calls(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [e for e in events if str(e.get("kind") or "") == "agent_step_call"
            and str(e.get("tool") or "") == "conductor.closing"]


def _stubborn_run(tmp_path: pathlib.Path) -> tuple[Any, list[dict[str, Any]]]:
    """跑一趟"不调 closing、直接判停收工"的最小跑（真机第二趟 M 的形态）。"""
    n = int(AL.AgentLoop.max_dead_loop) + 2
    loop, _gate, root, env = BEAT._loop(tmp_path, _deny_turns(n))
    run = BEAT._go(loop, env)
    return run, _events(root)


# ---------------------------------------------------------------- P1-a


def test_p1_a_a_stop_without_closing_still_records_the_eight_cells(
        tmp_path: pathlib.Path) -> None:
    """P1-a：不调 `conductor.closing` 直接 `no_progress_limit` 收工 ⇒ 八格读数在盘上。"""
    run, events = _stubborn_run(tmp_path)
    assert run.stop_reason == "no_progress_limit", run.to_dict()
    # 前提：这一趟真的没问过门（不是"问了、没过"）。
    assert _closing_tool_calls(events) == [], "判据前提被破坏：这一趟调过 conductor.closing"
    end = _run_end(events)
    assert end["stop_reason"] == "no_progress_limit"
    reading = end.get("closing_on_stop")
    assert isinstance(reading, dict), f"agent_run_end 没有 closing_on_stop：{sorted(end)}"
    assert reading.get("state") == "checked", reading
    assert reading.get("checked") is True
    cells = list(reading.get("cells") or ())
    assert len(cells) == len(CL.DEFAULT_CHECKS), cells
    assert {str(c.get("check") or "") for c in cells} == set(CL.DEFAULT_CHECKS)
    assert all(str(c.get("status") or "") in ("pass", "fail", "unknown", "na")
               for c in cells), cells
    assert isinstance(reading.get("blocker_count"), int), reading
    assert isinstance(reading.get("warning_count"), int), reading
    assert reading.get("can_close") in (True, False, None), reading
    assert "counts" in reading and set(reading["counts"]) == {
        "pass", "fail", "unknown", "na"}, reading
    # 这一格是读数：停手原因一个字都不改。
    assert end["stop_reason"] == run.stop_reason == "no_progress_limit"


# ---------------------------------------------------------------- P1-b 反真空


def test_p1_b_without_the_stop_time_run_the_reading_is_gone(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """P1-b（反真空）：把停手那一跑摘掉 ⇒ `closing_on_stop` 不出现（旧代码就是这样）。"""
    monkeypatch.setattr(AL.AgentLoop, "_closing_on_stop_reading",
                        lambda self, run=None: {})
    run, events = _stubborn_run(tmp_path)
    assert run.stop_reason == "no_progress_limit"
    end = _run_end(events)
    assert "closing_on_stop" not in end, (
        "摘掉 `_closing_on_stop_reading` 之后这一格还在 ⇒ P1-a 压不在那一跑上")


# ---------------------------------------------------------------- P1-c final 不重跑


def test_p1_c_final_does_not_run_the_closing_gate_a_second_time(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """P1-c：final 那一支已经跑过门 ⇒ `already_ran`，且 `check_closing` 一次都没被调。"""
    calls: list[int] = []
    real = CL.check_closing

    def _spy(*args: Any, **kwargs: Any) -> Any:
        calls.append(1)
        return real(*args, **kwargs)

    monkeypatch.setattr(CL, "check_closing", _spy)
    loop, _gate, root, env = BEAT._loop(tmp_path, [BEAT._final()])
    run = BEAT._go(loop, env)
    assert run.stop_reason == "final", run.to_dict()
    end = _run_end(_events(root))
    reading = end.get("closing_on_stop") or {}
    assert isinstance(reading, dict), sorted(end)
    assert reading.get("state") == "already_ran", reading
    assert reading.get("checked") is False or reading.get("checked") is True
    assert calls == [], f"final 那一支多跑了一次 check_closing：{len(calls)} 次"


# ---------------------------------------------------------------- P1-d 三态


def test_p1_d_a_missing_store_is_unknown_not_silent() -> None:
    """P1-d：读不成 ⇒ 三态 `unknown` 带理由；不在触发族 ⇒ 这一格根本不出现。"""
    shell = SimpleNamespace(store=None)
    got = AL.AgentLoop._closing_on_stop_reading(
        shell, SimpleNamespace(stop_reason="no_progress_limit"))
    assert got["state"] == "unknown", got
    assert got["checked"] is False
    assert got["reason"], "读不成必须给理由（不许静默）"
    assert got["cells"] == [] and got["can_close"] is None
    # 不在触发族里的停手理由：不落这一格（不是空读数）。
    assert AL.AgentLoop._closing_on_stop_reading(
        shell, SimpleNamespace(stop_reason="bad_json_limit")) == {}
    assert AL.AgentLoop._closing_on_stop_reading(
        SimpleNamespace(store=None), SimpleNamespace(stop_reason="final")
    ).get("state") == "already_ran"


# ---------------------------------------------------------------- P2 夹具


def _put_statement(st: Store, sid: str, *, proof: str = PROOF) -> None:
    row = {"stmt_id": sid, "origin": "own_result", "kind": "theorem",
           "label": f"探针命题 {sid}", "statement_full": "设 f 连续，则 f 一致连续。",
           "statement_text": "设 f 连续，则 f 一致连续。", "proof_text": proof,
           "evidence_kind": "heuristic", "status": "active", "quote_verified": None,
           "quote_reason": "夹具：自产命题", "created_at": TS, "created_by": "test",
           "bits": {}}
    with st.tx("statements", actor="test") as tx:
        tx.upsert("statements", row)


def _three_clean_votes(st: Store, sid: str) -> None:
    """三票同源 clean、`flip=False` ⇒ 台账有 3/3、`out/vsigns/` 里没有签文件。"""
    for n in (1, 2, 3):
        VR.record_verification(
            st.root, statement_id=sid, proof_text=PROOF,
            verdict={"verdict": "成立", "findings": []},
            secretary_judge={"axis": "clean", "checked": True, "reason": "夹具"},
            flip=False, review_call="call-1", review_pass=n,
            manuscript=f"manuscripts/F/f-proof-{sid}.md")


def _store_with_unissued(tmp_path: pathlib.Path, *, unissued: int = 3,
                         never: int = 1) -> Store:
    """3 条 `unissued`（够票、签文件缺）+ 1 条 `never_submitted`（一次没送过）。"""
    st = Store(tmp_path / "ws")
    st.init()
    for i in range(1, unissued + 1):
        sid = f"{i:06d}"
        _put_statement(st, sid)
        _three_clean_votes(st, sid)
    for i in range(1, never + 1):
        _put_statement(st, f"{i + 8:06d}")   # 000009 / 000010 …
    return st


def _m_loop(st: Store, tmp_path: pathlib.Path) -> Any:
    cond = CND.Conductor(st, policy=None, backend=None)
    loop = AL.AgentLoop(role="M", session_root=tmp_path / "ws", registry=None,
                        seam=None, conductor=cond, sid="p2", store=st,
                        max_steps=1, auto_secretary=False)
    loop.my_task_id = cond.open_top_level_run("M", "P2 判据")
    return loop


# ---------------------------------------------------------------- P2-a 拆栏


def test_p2_a_unissued_and_never_submitted_are_two_columns(
        tmp_path: pathlib.Path) -> None:
    """P2-a：3 条 3/3 干净未落签 + 1 条从未送审 ⇒ 两栏各点各的名、互不混。"""
    st = _store_with_unissued(tmp_path)
    got = CL.statements_unsigned_reading(st)
    assert got["checked"] is True, got
    assert got["count"] == 4, got
    assert got["by_class"] == {"unissued": 3, "never_submitted": 1}, got["by_class"]
    assert got["unissued_count"] == 3
    assert [str(r.get("stmt_id")) for r in got["unissued"]] == [
        "000001", "000002", "000003"]
    assert got["never_submitted_count"] == 1
    assert [str(r.get("stmt_id")) for r in got["never_submitted"]] == ["000009"]
    # 两栏不混：同一条不会同时出现在两边。
    _un = {str(r.get("stmt_id")) for r in got["unissued"]}
    _ns = {str(r.get("stmt_id")) for r in got["never_submitted"]}
    assert not (_un & _ns), (_un & _ns)
    # reason 也要各说一句（读数面，不只多两个键）。
    assert "够票未落签" in str(got.get("reason")), got.get("reason")
    assert "一次都没送过 V" in str(got.get("reason")), got.get("reason")


# ---------------------------------------------------------------- P2-b 摘要


def test_p2_b_m_final_summary_names_the_unissued_ids(tmp_path: pathlib.Path) -> None:
    """P2-b：真门摘要与 `_final_gate_reading` 的 `closing_summary` 都点名 3 条。"""
    st = _store_with_unissued(tmp_path)
    rep = CL.check_closing(st)
    summary = rep.summary()
    assert "够票未落签" in summary, summary
    assert "3 条" in summary, summary
    for sid in ("000001", "000002", "000003"):
        assert sid in summary, (sid, summary)
    # 单列的 warning（框架事故），不是 blocker（门强度不变）。
    fault = [f for f in rep.findings
             if str(f.code) == "statements_unissued_framework_fault"]
    assert len(fault) == 1, [f.code for f in rep.findings]
    assert fault[0].level == "warning", fault[0].level
    assert "框架事故" in str(fault[0].detail), fault[0].detail
    assert "不用重送审" in str(fault[0].detail), fault[0].detail
    # M 的 final 摘要那一格：同一份回执喂给 `_final_gate_reading`。
    loop = _m_loop(st, tmp_path)
    digest = AL.unsigned_split_reading(
        {"statements_unsigned": rep.readings.get("statements_unsigned") or {}})
    loop._closing_gate_readings = [{"verdict": {"verdict": "unknown"},
                                    "unsigned": digest}]
    reading = loop._final_gate_reading()
    summary_cell = dict(reading.get("closing_summary") or {})
    assert summary_cell.get("checked") is True, summary_cell
    assert summary_cell.get("unissued_count") == 3, summary_cell
    assert summary_cell.get("unissued_ids") == ["000001", "000002", "000003"]
    assert summary_cell.get("never_submitted_count") == 1, summary_cell
    assert "够票未落签" in str(summary_cell.get("line") or "")


# ---------------------------------------------------------------- P2-c 反真空


def test_p2_c_without_the_split_the_summary_loses_unissued(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """P2-c（反真空）：回执里没有拆栏那四格（= 改前那一版）⇒ 摘要与 warning 都不出现。"""
    st = _store_with_unissued(tmp_path)
    real = CL.statements_unsigned_reading

    def _old_style(store: Any, **kwargs: Any) -> dict[str, Any]:
        got = real(store, **kwargs)
        for key in ("unissued", "unissued_count",
                    "never_submitted", "never_submitted_count"):
            got.pop(key, None)
        return got

    monkeypatch.setattr(CL, "statements_unsigned_reading", _old_style)
    rep = CL.check_closing(st)
    assert "够票未落签" not in rep.summary(), (
        "拆栏摘掉之后摘要还念「够票未落签」⇒ P2-b 压不在拆栏上")
    assert not [f for f in rep.findings
                if str(f.code) == "statements_unissued_framework_fault"]


# ---------------------------------------------------------------- P2-d 正控


def test_p2_d_never_submitted_is_untouched(tmp_path: pathlib.Path) -> None:
    """P2-d（正控）：只有一条从未送审 ⇒ `unissued=0`、不喊"够票未落签"。"""
    st = _store_with_unissued(tmp_path, unissued=0, never=1)
    got = CL.statements_unsigned_reading(st)
    assert got["checked"] is True, got
    assert got["unissued_count"] == 0, got
    assert got["never_submitted_count"] == 1, got
    assert [str(r.get("stmt_id")) for r in got["never_submitted"]] == ["000009"]
    rep = CL.check_closing(st)
    assert "够票未落签" not in rep.summary(), rep.summary()
    assert not [f for f in rep.findings
                if str(f.code) == "statements_unissued_framework_fault"]
    # 从未送审那一档本身仍要被点名（不是"没查成"）。
    assert "000009" in str(got.get("reason")), got.get("reason")
