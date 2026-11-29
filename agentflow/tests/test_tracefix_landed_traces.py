# -*- coding: utf-8 -*-
"""TRACEFIX 判据：三类"该有落痕却没有"在写点落痕、在读侧逐条可核。

## 现场（真机 `projects/lp-ball-13/14/15` 的只读复算，见 `temp/tracefix/REPORT.md`）

- ① 签块落进手稿之后没有重登记 `ARTIFACTS.jsonl`：最后一条登记的 sha 与盘上不符，
  读侧只能把它猜成 info（38 条"签块晚于登记"）；
- ② 召唤级结算 `settle-*` 是一行 0 token 的账，「这一趟自报多少 / 账上实际多少 /
  差多少 / 为什么」没有任何落痕；`stop-acked` / `edge-released` 的边落痕"该有却没有"
  （lp-ball-15：38 个已终态子代理一条 `edge-released` 都没有）；`auto-void` 的原因
  是一句自由文本、调用方不给理由时还是空的；
- ③ MALFORM 的两类只有计数，没有逐行读数（relations 说回验通过却无 `quote_span`；
  `ARTIFACTS` 最后一条 sha 不符，`changed` 不分"签块晚于登记"与"真改过"）。

## 判据（每项 a–d；d 是反真空：把落痕那一处打桩掉 ⇒ 缺失必须复现）

| 项 | a 该有 ⇒ 有且逐字可核 | b 正控 | c 读不到 ⇒ unchecked | d 打桩 ⇒ 复现缺失 |
|---|---|---|---|---|
| ① | 签块落盘后多一条登记，最后一条 == 盘上现版 | 幂等第二次不重复登记 | 台账写不成 ⇒ 签块照旧 + `unchecked` 读数 | 打桩重登记 ⇒ 最后一条仍旧 ⇒ wellformed 报 `artifact_sha_changed` |
| ② | `settle-recon` 落痕带 自报/实际/Δ/why | 自报 == 实际 ⇒ Δ=0 | 自报文件读不到 ⇒ `reported=unread` | 打桩对账 ⇒ 行上没有落痕（改前形态） |
| ③ | `edge-ack` / `edge-release` / `void-trace` 落痕逐条读回 | 显式理由逐字用 | 台账读不到 ⇒ `checked=False` | 打桩写落痕 ⇒ 读侧复现"没有落痕" |
"""
from __future__ import annotations

import json
import pathlib
from typing import Any

import pytest

from agentflow import artifacts as A
from agentflow import conductor as CO
from agentflow import proofregistry as PR
from agentflow import schema as S
from agentflow import vsigns as VS
from agentflow import wellformed as WF
from agentflow.agent_loop import AgentLoop
from agentflow.store import Store
from agentflow.tokenmeter import Charge, TokenMeter

TS = "2026-11-21T12:00:00+08:00"


# ---------------------------------------------------------------- 夹具

def _ws(tmp_path: pathlib.Path) -> pathlib.Path:
    root = tmp_path / "ws"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _conductor(tmp_path: pathlib.Path) -> tuple[pathlib.Path, Store, CO.Conductor]:
    root = _ws(tmp_path)
    st = Store(root)
    st.init()
    return root, st, CO.Conductor(st, policy=None, backend=CO.LocalBackend({}))


def _agent(cond: CO.Conductor, *, role: str, parent: str | None, status: str = "running",
           detail: str = "") -> str:
    ended = None if status in ("pending", "running") else TS
    return cond._write_new_row({
        "role": role, "action": "run", "called_by": (parent and "M") or "user",
        "parent_task_id": parent, "depth": (1 if parent is None else 2),
        "input_key": f"test:{role}:{detail}", "status": status,
        "outcome": ("ok" if status == "done" else None), "refusal_reason": None,
        "instance": "", "detail": detail, "error": None,
        "started_at": TS, "ended_at": ended, "tokens": 0, "usd": 0.0,
        "artifacts": [], "inputs": [], "kind": "", "expects": "", "item_state": "",
        "item_close": "", "seen_by": "", "seen_step": None, "keep_alive": False,
    }, note=f"test:agent:{role}")


def _row(st: Store, task_id: str) -> dict[str, Any]:
    return next(dict(r) for r in st.rows("tasks") if str(r.get("task_id")) == str(task_id))


def _manuscript(root: pathlib.Path, rel: str = "manuscripts/F/f-proof-000000.md") -> tuple[str, str]:
    """一份合法的手稿：正文 sha 能过 `manuscript_body_matches`。返回 `(rel, proof_sha)`。"""
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "# 稿\n\n## 命题\n\n设 P。\n\n## 证明\n\n由定义可得结论。\n"
    path.write_text(text, encoding="utf-8")
    return rel, PR.proof_sha(VS.manuscript_proof_body(text))


def _sign(root: pathlib.Path, rel: str, sha: str, *, at: str = TS) -> dict[str, Any]:
    return VS.write_manuscript_sign(
        root, rel, proof_sha=sha, streak=3, need=3, signer="secretary:F", at=at,
        ledger="verifications/000000.jsonl#v-1", statement_id="000000")


# ====================================================================== ① 签块后重登记

def test_a1_the_sign_block_re_registers_the_last_artifact(tmp_path: pathlib.Path):
    """a：签块落盘后同一处重登记；最后一条 == 盘上现版（改前：最后一条停留在旧版）。"""
    root = _ws(tmp_path)
    rel, sha = _manuscript(root)
    A.record(root, path=rel, producer="agent-F-F1", kind="f-proof-manuscript",
             family="f-proof", at="2026-01-01T00:00:00+08:00")
    before = A.verify_entries(root)
    assert [x["status"] for x in before] == ["ok"], before

    out = _sign(root, rel, sha)

    assert out["state"] == "written", out
    art = dict(out.get("artifact") or {})
    assert art.get("registered") is True, art
    rows = A.verify_entries(root)
    assert len(rows) == 2, rows
    last = rows[-1]
    assert last["status"] == "ok", (last, "最后一条登记必须钉住签块落盘后的那一版")
    assert last["sha256"] == A.sha256_of(root / rel), (last, A.sha256_of(root / rel))
    # 判据只认一个落点：wellformed 的 artifacts 那一类不再报"sha 不符"。
    kind = WF.check_kind("artifacts", root)
    stale = [f for f in kind.findings if f.code == "artifact_sha_changed"]
    assert not stale, [(f.where, f.severity, f.detail) for f in stale]


def test_b1_a_second_identical_sign_does_not_register_again(tmp_path: pathlib.Path):
    """b 正控：签块本来就在（幂等）⇒ 不重写、不再追加登记。"""
    root = _ws(tmp_path)
    rel, sha = _manuscript(root)
    A.record(root, path=rel, producer="agent-F-F1", kind="f-proof-manuscript")
    first = _sign(root, rel, sha)
    assert first["state"] == "written"
    n_after_first = len(A.read_ledger(root)[0])

    again = _sign(root, rel, sha)

    assert again["written"] is True and again["idempotent"] is True, again
    assert len(A.read_ledger(root)[0]) == n_after_first, "幂等那一笔不该再多一条登记"


def test_c1_an_unwritable_ledger_is_unchecked_not_silent(tmp_path: pathlib.Path):
    """c：台账写不成 ⇒ 签块照旧落盘（不许把签带走），并留下 `unchecked` 读数。"""
    root = _ws(tmp_path)
    rel, sha = _manuscript(root)
    A.ledger_path(root).mkdir(parents=True)          # 台账路径被占成目录 ⇒ 写不成

    out = _sign(root, rel, sha)

    assert out["state"] == "written", out
    assert "V 签" in (root / rel).read_text(encoding="utf-8")
    art = dict(out.get("artifact") or {})
    assert art.get("registered") is False and art.get("why"), art
    from agentflow import sysguard as SG

    readings, _bad, state = SG.read_readings(root)
    assert state == "ok", (state, readings)
    assert any(r.get("state") == SG.UNCHECKED
               and r.get("code") == "artifact_reregister_failed" for r in readings), readings


def test_d1_stubbing_the_reregister_reproduces_the_stale_entry(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch):
    """d 反真空：把重登记打桩掉 ⇒ 最后一条仍是旧版，wellformed 报 `artifact_sha_changed`。"""
    root = _ws(tmp_path)
    rel, sha = _manuscript(root)
    A.record(root, path=rel, producer="agent-F-F1", kind="f-proof-manuscript",
             at="2026-01-01T00:00:00+08:00")
    monkeypatch.setattr(VS, "reregister_manuscript",
                        lambda *a, **k: {"checked": True, "registered": False,
                                         "why": "打桩：不重登记"})
    out = _sign(root, rel, sha)
    assert out["state"] == "written", out

    kind = WF.check_kind("artifacts", root)
    stale = [f for f in kind.findings if f.code == "artifact_sha_changed"]
    assert len(stale) == 1, [(f.where, f.detail) for f in kind.findings]
    assert "签块是登记之后落的" in stale[0].detail, stale[0].detail
    # 读侧的第三根轴：`changed` 不是一个布尔，这一条被分类成"签块晚于登记"。
    got = A.verify_entries(root)
    assert got[-1]["status"] == "changed" and got[-1]["reason"] == "signed_after_registration", got


def test_d1b_a_real_rewrite_is_not_explained_away(tmp_path: pathlib.Path):
    """d 的另一半（反真空）：登记之后真改过 ⇒ 不能落到"可解释"那一档。"""
    root = _ws(tmp_path)
    rel, _sha = _manuscript(root)
    A.record(root, path=rel, producer="agent-F-F1", kind="f-proof-manuscript")
    (root / rel).write_text("# 有人换了内容\n", encoding="utf-8")
    got = A.verify_entries(root)
    assert got[0]["status"] == "changed", got
    assert got[0]["reason"] == "rewritten_after_registration", got
    assert got[0]["explained"] is False, got


# ====================================================================== ② 结算残差

def _settle(tmp_path: pathlib.Path, *, reported_usd: float, run_path: str = "runs/V-x.json",
            calls: int = 1) -> tuple[CO.Conductor, Store, dict[str, Any], dict[str, Any]]:
    root, st, cond = _conductor(tmp_path)
    tid = _agent(cond, role="V", parent=None, status="done", detail="结算探针")
    meter = TokenMeter(st)
    meter.charge(Charge(role="V", scope="reason", tokens_out=100, usd=0.02,
                        task_id=tid, note="调用 1"))
    meter.charge(Charge(role="secretary:V", scope="reason", tokens_out=80, usd=0.01,
                        task_id=tid, note="调用 2"))
    (root / "runs").mkdir(parents=True, exist_ok=True)
    (root / "runs" / "V-x.json").write_text(json.dumps({
        "task_id": tid, "spend": {"usd": reported_usd, "calls": calls},
    }), encoding="utf-8")
    res = CO.SummonResult(task_id=tid, role="V", status="done", outcome="ok",
                          tokens=0, usd=0.0,
                          payload={"llm_run_path": run_path})
    cond._charge_and_settle(res, role="V")
    return cond, st, _row(st, tid), {"task_id": tid}


def test_a2_the_settle_trace_says_self_report_actual_and_why(tmp_path: pathlib.Path):
    """a：每趟一条 `settle-recon` 落痕，逐字带 自报 / 实际 / Δ / why / 分解。"""
    cond, st, row, info = _settle(tmp_path, reported_usd=0.02, calls=1)
    traces = [str(x) for x in (row.get("inputs") or [])
              if str(x).startswith(CO.SETTLE_RECON_PREFIX)]
    assert len(traces) == 1, row.get("inputs")
    got = CO.settle_trace_of(row)
    assert got["reported_usd"] == "0.020000", got
    assert got["reported_calls"] == "1", got
    assert got["actual_usd"] == "0.030000", got
    assert got["actual_rows"] == "2", got
    assert got["delta_usd"] == "0.010000", got
    assert got["delta_calls"] == "1", got
    assert "secretary:V" in got["by_role"], got
    assert "没被各趟自报认领" not in got["why"] and got["why"], got
    lt = cond.landed_traces()
    assert lt["checked"] is True
    assert [x["task_id"] for x in lt["settle"]] == [info["task_id"]], lt["settle"]
    assert lt["settle"][0]["source"] == "trace"


def test_b2_equal_self_report_is_a_zero_delta(tmp_path: pathlib.Path):
    """b 正控：自报 == 账上 reason 之和 ⇒ Δ=0，且 why 说的是"逐分相等"。"""
    cond, st, row, _info = _settle(tmp_path, reported_usd=0.03, calls=2)
    got = CO.settle_trace_of(row)
    assert got["delta_usd"] == "0.000000", got
    assert got["why"] == "自报与账上逐分相等（这一趟的缝数到了每一笔）", got


def test_c2_an_unreadable_self_report_is_unread_not_zero(tmp_path: pathlib.Path):
    """c：自报那一份 `runs/*.json` 读不到 ⇒ `reported=unread`（不是 0）。"""
    cond, st, row, _info = _settle(tmp_path, reported_usd=0.02,
                                   run_path="runs/不存在.json")
    got = CO.settle_trace_of(row)
    assert got["reported_usd"] == "unread", got
    assert got["checked"] is False, got
    assert "没查成" in got["why"], got


def test_d2_stubbing_the_recon_reproduces_the_missing_trace(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch):
    """d 反真空：把对账打桩成空落痕 ⇒ 行上没有 `settle-recon`（改前形态），读侧读不到。"""
    monkeypatch.setattr(CO.Conductor, "_settle_recon_reading",
                        lambda self, res, *, role: {"mark": ""})
    cond, st, row, _info = _settle(tmp_path, reported_usd=0.02)
    assert not [x for x in (row.get("inputs") or [])
                if str(x).startswith(CO.SETTLE_RECON_PREFIX)], row.get("inputs")
    assert cond.landed_traces()["settle"] == []
    # 结算本身照旧：_SETTLED_MARK 与账上的数字一个不少。
    assert CO._SETTLED_MARK in (row.get("inputs") or []), row.get("inputs")
    assert row.get("usd") == 0.03, row


# ====================================================================== ③ 边 / 作废

def _edge_env(tmp_path: pathlib.Path) -> dict[str, Any]:
    """M → D 一条边 + 一条沿边下发的停止通知（真生产者写 `stop-notified`）。"""
    root, st, cond = _conductor(tmp_path)
    top = cond.open_top_level_run("M", "顶趟")
    child = _agent(cond, role="D", parent=top, status="running", detail="子")
    got = cond.notify_children_of_stop(top, reason="user", by="M")
    assert got["checked"] is True and len(got["notified"]) == 1, got
    return {"root": root, "st": st, "cond": cond, "top": top, "child": child,
            "item": str(got["notified"][0]["item_id"])}


def _loop(root: pathlib.Path, cond: CO.Conductor, *, task_id: str, parent: str) -> AgentLoop:
    loop = AgentLoop(role="D", session_root=root, registry=None, seam=None,
                     conductor=cond, sid="tracefix", store=None, max_steps=1,
                     auto_secretary=False)
    loop.my_task_id = task_id
    loop.parent_task_id = parent
    return loop


def _ack(env: dict[str, Any]) -> None:
    """按生产次序：读成 seen → 替它 ack（落 `stop-acked:` + `edge-ack` 落痕）。"""
    cond, item, child = env["cond"], env["item"], env["child"]
    state, why = cond.mark_item_seen(item, by_task_id=child, step=1)
    assert (state, why) == ("seen", ""), (state, why)
    note = _loop(env["root"], cond, task_id=child, parent=env["top"])._ack_stop_notice(item, 1)
    assert note != "", note


def test_a3_the_ack_and_release_traces_name_the_edge_and_the_acker(tmp_path: pathlib.Path):
    """a：`edge-ack` / `edge-release` 落痕逐条带 哪条边、哪条通知、谁 ack 的。"""
    env = _edge_env(tmp_path)
    cond, top, child, item = env["cond"], env["top"], env["child"], env["item"]
    _ack(env)
    ack_trace = CO.edge_ack_trace_of(_row(env["st"], top))
    assert len(ack_trace) == 1, ack_trace
    assert ack_trace[0]["child"] == child and ack_trace[0]["item"] == item, ack_trace
    assert ack_trace[0]["by"] == child, ack_trace

    cond.finish(child, status="done", outcome="ok", detail="交差")
    mark, why = cond.note_edge_release(top, child_task_id=child)
    assert mark == f"edge-released:{child}#1" and why == "", (mark, why)
    rel = CO.edge_release_trace_of(_row(env["st"], top))
    assert len(rel) == 1, rel
    assert rel[0]["child"] == child and rel[0]["item"] == item, rel
    assert rel[0]["ack_by"] == child and rel[0]["acked_at"], rel

    lt = cond.landed_traces()
    assert lt["checked"] is True
    edge = next(e for e in lt["edges"] if e["child"] == child)
    assert edge["released"] is True and edge["ack_by"] == child, edge
    assert edge["release_trace"].get("item") == item, edge


def test_b3_an_edge_that_was_not_acked_is_named_missing(tmp_path: pathlib.Path):
    """b：通知过却没 ack ⇒ 消边照旧被拒，而读侧逐条点名"该有落痕却没有"。"""
    env = _edge_env(tmp_path)
    cond, top, child = env["cond"], env["top"], env["child"]
    cond.finish(child, status="done", outcome="ok", detail="没读通知就收工")
    mark, why = cond.note_edge_release(top, child_task_id=child)
    assert mark == "" and "还没被确认" in why, (mark, why)
    lt = cond.landed_traces()
    missing = [m for m in lt["missing"] if m["kind"] == "stop-acked"]
    assert [m["child"] for m in missing] == [child], lt["missing"]
    assert "永远不许消边" in missing[0]["why"], missing[0]


def test_c3_an_unreadable_ledger_is_unchecked(tmp_path: pathlib.Path):
    """c：台账读不到 ⇒ `landed_traces.checked=False`（不折成"没有缺落痕"）。"""
    class _Broken:
        root = str(tmp_path)

        def rows(self, name: str):  # noqa: ARG002 - 只实现这一个读口
            raise RuntimeError("台账读不出来（探针）")

    cond = CO.Conductor(_Broken(), backend="local")
    got = cond.landed_traces()
    assert got["checked"] is False, got
    assert "读不成" in got["reason"], got


def test_d3_stubbing_the_trace_writer_reproduces_the_missing_traces(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch):
    """d 反真空：把落痕的拼装打桩成空 ⇒ 行上只剩旧那一格，读侧复现缺失。"""
    env = _edge_env(tmp_path)
    cond, top, child = env["cond"], env["top"], env["child"]
    real = CO._trace_line
    monkeypatch.setattr(CO, "_trace_line",
                        lambda prefix, fields: "" if prefix in (
                            CO.EDGE_ACK_TRACE_PREFIX, CO.EDGE_RELEASE_TRACE_PREFIX) else real(prefix, fields))
    _ack(env)
    assert CO.edge_ack_trace_of(_row(env["st"], top)) == [], _row(env["st"], top)["inputs"]
    cond.finish(child, status="done", outcome="ok", detail="交差")
    mark, why = cond.note_edge_release(top, child_task_id=child)
    assert mark and why == "", (mark, why)
    assert CO.edge_release_trace_of(_row(env["st"], top)) == []


def test_a3b_the_void_trace_carries_the_reason_into_the_board_item(tmp_path: pathlib.Path):
    """a（作废那一半）：`void-trace` 把 谁作的 / 为什么 落进板项；不给理由时写点补一句。"""
    root, st, cond = _conductor(tmp_path)
    top = cond.open_top_level_run("M", "顶层 M")
    owner = _agent(cond, role="D", parent=top, status="done", detail="D1")
    item = cond.open_item(kind="notice", role="D", expects="ack", action="notice",
                          summary="一条待处置通知", called_by="test",
                          parent_task_id=owner, depth=2, input_key="tracefix:notice")
    got = cond.void_items([item], by_task_id=top, why="", revoke=True)
    assert got["checked"] is True and got["voided"] == [item], got
    trace = CO.void_trace_of(_row(st, item))
    assert trace["mode"] == "revoke" and trace["by"] == top, trace
    assert trace["reason"].strip(), trace
    assert "调用方没给理由" in trace["reason"], trace
    lt = cond.landed_traces()
    assert [x["item_id"] for x in lt["voids"]] == [item], lt["voids"]
    from agentflow import sysguard as SG

    readings, _bad, _state = SG.read_readings(root)
    assert any(r.get("code") == "void_reason_derived" and r.get("state") == SG.DERIVED
               for r in readings), readings


def test_b3b_an_explicit_reason_is_used_verbatim(tmp_path: pathlib.Path):
    """b 正控：给了理由 ⇒ 逐字用，不补值、不落 `void_reason_derived`。"""
    root, st, cond = _conductor(tmp_path)
    top = cond.open_top_level_run("M", "顶层 M")
    owner = _agent(cond, role="D", parent=top, status="done", detail="D1")
    item = cond.open_item(kind="notice", role="D", expects="ack", action="notice",
                          summary="一条待处置通知", called_by="test",
                          parent_task_id=owner, depth=2, input_key="tracefix:notice2")
    why = "主控审计：这一条不再需要做"
    got = cond.void_items([item], by_task_id=top, why=why, revoke=True)
    assert got["voided"] == [item], got
    trace = CO.void_trace_of(_row(st, item))
    assert trace["reason"] == why, trace
    from agentflow import sysguard as SG

    readings, _bad, _state = SG.read_readings(root)
    assert not [r for r in readings if r.get("code") == "void_reason_derived"], readings


def test_d3b_stubbing_the_reason_derivation_reproduces_the_empty_reason(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch):
    """d 反真空：把补值打桩成空串 ⇒ 板项上那句"为什么"就空了（改前形态）。"""
    monkeypatch.setattr(CO, "void_reason_or_derived", lambda *a, **k: "")
    root, st, cond = _conductor(tmp_path)
    top = cond.open_top_level_run("M", "顶层 M")
    owner = _agent(cond, role="D", parent=top, status="done", detail="D1")
    item = cond.open_item(kind="notice", role="D", expects="ack", action="notice",
                          summary="一条待处置通知", called_by="test",
                          parent_task_id=owner, depth=2, input_key="tracefix:notice3")
    got = cond.void_items([item], by_task_id=top, why="", revoke=True)
    assert got["voided"] == [item], got
    trace = CO.void_trace_of(_row(st, item))
    assert trace["source"] == "void-trace" and trace["reason"] == "", trace


# ====================================================================== ③ 逐行读数接线

RECON_PATH = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "recon_b.py"


def _recon_module():
    """按文件路径加载 `scripts/recon_b.py`（`scripts/` 不是包）。"""
    import importlib.util

    spec = importlib.util.spec_from_file_location("tracefix_recon_b", RECON_PATH)
    assert spec and spec.loader, f"加载不了 {RECON_PATH}"
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.bootstrap_product()
    return mod


def test_a4_the_two_malformed_classes_are_read_row_by_row(tmp_path: pathlib.Path):
    """③ 的读数面：`recon_b.per_row_readings` 逐行给 文件 · 行号/id · 逐字值 · 判定。"""
    root = _ws(tmp_path)
    (root / "data").mkdir(parents=True, exist_ok=True)
    (root / "data" / "relations.json").write_text(json.dumps({
        "schema_version": S.SCHEMA_VERSION,
        "rows": [{"relation_id": "000001", "quote_verified": True,
                  "quote_span": "", "quote_mode": "verbatim", "status": "active",
                  "concept_ids": ["c1", "c2"], "dedup_key": "k1"},
                 {"relation_id": "000002", "quote_verified": True,
                  "quote_span": "p2:norm[15:93]", "quote_mode": "verbatim",
                  "status": "active", "concept_ids": ["c1", "c3"], "dedup_key": "k2"}],
    }, ensure_ascii=False), encoding="utf-8")
    rel, sha = _manuscript(root)
    A.record(root, path=rel, producer="agent-F-F1", kind="f-proof-manuscript",
             at="2026-01-01T00:00:00+08:00")
    _sign(root, rel, sha)
    (root / rel).write_text((root / rel).read_text(encoding="utf-8")
                            + "\n手改一句话\n", encoding="utf-8")

    mod = _recon_module()
    got = mod.per_row_readings(root)

    assert got["checked"] is True, got
    quotes = got["quote_no_evidence"]
    assert len(quotes) == 1, quotes
    one = quotes[0]
    assert one["where"] == "data/relations.json#第1条", one
    assert one["id"] == "000001" and one["quote_span"] == "", one
    assert one["verdict"] == "no_evidence", one
    changed = got["artifact_sha_changed"]
    assert len(changed) == 1, changed
    assert changed[0]["file"] == "ARTIFACTS.jsonl" and changed[0]["line"] >= 1, changed
    assert changed[0]["registered_sha256"] and changed[0]["on_disk_sha256"], changed
    assert changed[0]["verdict"] in A.CHANGE_REASONS, changed
    lines = mod._per_row_lines(got)
    assert any("data/relations.json#第1条" in x for x in lines), lines
    assert any("ARTIFACTS.jsonl#第" in x for x in lines), lines

