# -*- coding: utf-8 -*-
"""B（2026-12-12）：`conductor.stop` 在 `dispose` 之前先做一次受控结算。

## 现场（真机 `projects/my-research-3`，只读取证见 `temp/myres3-failures/REPORT.md` §3）

被停的两支里有 3 条"已产出未入账"：`exp:000160`（跑一半、仍 active / `exit_code=None`）、
`exp:000161`（E 记"被叫停终止"）、`t-000006` 的签 `e-proof-000061`（`tasks.artifacts`
写着 `via=sign_issued`，而 V 的颁发表里对不上那一份正文 sha）。
`dispose` 只写任务行终态，产出留在盘上、收口读数丢了 —— "停了"与"产出了什么"在账上分家。

## 判据（正控 3 / 反真空 2）

正控①：停一支带产出未入账的分支 ⇒ 停完产出在台账里有归宿：
        跑一半的实验行按 `run_failed` 撤销（五格留痕齐、`voided_by=停它的那个人`）；
        盘上有稿而产物台账没有它的行 ⇒ 补一条归属登记（`task_id` = 那一趟）；
        自称签过的记号对不上颁发表 ⇒ 记 `mismatch`（不改签、不抹掉）。
正控②：拿不到证据的不猜 —— 行上没有 `code_hash` 的实验行不撤，记 `unknown` + 理由。
正控③：结算在 `dispose` 之前 —— 同一笔里任务行已收成终态，而实验行的 `owner_task`
        仍然指得到那一支（顺序在读数里读得出）。
反真空①：无产出 ⇒ 不产生空行（实验表一行不多、`ARTIFACTS.jsonl` 不出现、
        `runs/stop-settlement.jsonl` 不出现）。
反真空②：把结算那一步摘掉 ⇒ 正控① 红（实验行仍 active、产物台账仍没有那一行）。
"""
from __future__ import annotations

import json
import pathlib
from typing import Any

from agentflow import schema as S
from agentflow import stopsurvey
from agentflow.conductor import Conductor, LocalBackend
from agentflow.store import Store

SID = "stop-settle"
CODE = "a" * 64


def _env(tmp_path: pathlib.Path):
    ws = tmp_path / "ws"
    st = Store(ws)
    st.init()
    cond = Conductor(st, policy=None, backend=LocalBackend({}))
    top = cond.open_top_level_run("M", "顶趟")
    return st, cond, ws, top


def _child(cond: Conductor, parent: str, *, role: str, key: str) -> str:
    return cond._write_new_row({
        "task_id": "", "role": role, "action": "run_once", "called_by": "M",
        "parent_task_id": parent, "depth": 2, "input_key": key, "status": "running",
        "outcome": None, "refusal_reason": None, "instance": "", "detail": "一个子代理",
        "error": None, "started_at": "2026-12-12T00:00:00+08:00", "ended_at": None,
        "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
    }, note="start:%s.run_once" % role)


def _experiment(store: Store, *, eid: str, owner: str, code_hash: str) -> dict[str, Any]:
    """在 `experiments` 里落一行"跑一半"的实验（`exit_code=None` / `status=active`）。"""
    row = {
        "experiment_id": eid, "claim": "某个数值命题", "claim_key": f"c@{eid}",
        "method": "numeric", "evidence_kind": "cross_check", "result": "inconclusive",
        "negation_kind": "not_proved",
        "code_path": "code/exp/e.py" if code_hash else None,
        "code_hash": code_hash, "exit_code": None, "status": "active",
        "owner_task": owner, "created_by": "agent-E",
        "created_at": "2026-12-12T15:21:29+08:00",
    }
    S.row_from_dict("experiments", row).validate()
    with store.tx("experiments", actor="agent-E", note="fixture") as tx:
        tx.upsert("experiments", row, note="fixture")
    return row


def _manuscript(ws: pathlib.Path, store: Store, task_id: str, *,
                rel: str = "manuscripts/E/e-proof-000061.md", sign_issued: bool = True) -> str:
    """盘上落一份稿 + 在任务行留一条 `mss:` 记号（产物台账里刻意不登记它）。"""
    path = ws / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# 证明\n正文\n", encoding="utf-8", newline="\n")
    token = (f"mss:e-proof-000061#path={rel}#body_sha={'b' * 64}"
             f"#sign_sha={'c' * 64}#via={'sign_issued' if sign_issued else ''}")
    with store.tx("tasks", actor="E", note="fixture") as tx:
        cur = dict(tx.find("tasks", task_id=task_id) or {})
        cur["artifacts"] = S.sorted_unique(list(cur.get("artifacts") or []) + [token])
        tx.upsert("tasks", cur, note="fixture:mss")
    return token


def _stop(cond: Conductor, *, scope: str, reason: str = "deadline") -> Any:
    from agentflow.tools import build_registry

    reg = build_registry(store=cond.store, conductor=cond).registry
    return reg.call("conductor.stop", role="M", reason=reason, notify=False,
                    drain_sec=0, root_task_id=scope)


def _settlement(ws: pathlib.Path) -> list[dict[str, Any]]:
    path = ws / "runs" / stopsurvey.LEDGER_NAME
    if not path.is_file():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def _artifacts(ws: pathlib.Path) -> list[dict[str, Any]]:
    path = ws / "ARTIFACTS.jsonl"
    if not path.is_file():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


# ------------------------------------------------------------------ 正控①


def test_a_stopped_branch_books_its_unfinished_outputs(tmp_path: pathlib.Path):
    """正控①：停一支带产出未入账的分支 ⇒ 停完产出在台账里有归宿。"""
    st, cond, ws, top = _env(tmp_path)
    d = _child(cond, top, role="D", key="settle@d")
    e = _child(cond, d, role="E", key="settle@e")
    _experiment(st, eid="000160", owner=e, code_hash=CODE)
    _manuscript(ws, st, e)

    out = _stop(cond, scope=d)
    assert out.ok is True, out.error
    settled = (out.data or {}).get("stop_switch", {}).get("settlement") or {}
    assert settled.get("checked") is True, settled
    assert settled.get("scope") == d, settled

    # 实验行：撤销（run_failed）+ 五格留痕齐，不是删除、不是"失败"。
    row = next(r for r in st.rows("experiments") if r["experiment_id"] == "000160")
    assert row["status"] == S.EXPERIMENT_VOIDED, row
    assert row["void_reason_code"] == S.VOID_REASON_CODE_RUN_FAILED, row
    assert row["voided_by"] == "M" and row["voided_at"], row
    assert row["voided_code_to"] == CODE, row
    assert "停机结算" in str(row["void_reason"]), row

    # 稿：产物台账里补了一条归属登记（task_id = 那一趟，producer = 那一行的角色）。
    led = [x for x in _artifacts(ws) if x.get("path") == "manuscripts/E/e-proof-000061.md"]
    assert len(led) == 1, led
    assert led[0]["task_id"] == e and led[0]["producer"] == "E", led
    assert led[0]["kind"] == "e-proof-manuscript", led

    # 签：记号自称 sign_issued、颁发表里没有这一份正文的签 ⇒ 记 mismatch（不改不抹）。
    assert settled["signs"]["mismatch"] == 1, settled["signs"]
    assert settled["signs"]["rows"][0]["sign_state"] == "unsigned", settled["signs"]

    # 落盘的结算审计只有这一笔，条数与读数对得上。
    lines = _settlement(ws)
    assert len(lines) == 1, lines
    assert len(lines[0]["experiments"]["voided"]) == 1, lines[0]["experiments"]
    assert lines[0]["manuscripts"]["registered"] == 1, lines[0]["manuscripts"]

    # 正控③：结算排在 `dispose` 之前 —— 行已收终态，而实验行的归属仍指得到那一支。
    assert {r["task_id"]: r["status"] for r in st.rows("tasks")}[e] == "cancelled"
    assert settled["branch"] == [d, e], settled["branch"]


# ------------------------------------------------------------------ 正控②


def test_a_row_without_evidence_is_unknown_not_guessed(tmp_path: pathlib.Path):
    """正控②：判不了的写 `unknown` 并留理由（不替它下"没跑成"的结论）。"""
    st, cond, ws, top = _env(tmp_path)
    d = _child(cond, top, role="D", key="settle@d")
    e = _child(cond, d, role="E", key="settle@e")
    _experiment(st, eid="000161", owner=e, code_hash="")

    out = _stop(cond, scope=d)
    assert out.ok is True, out.error
    settled = (out.data or {})["stop_switch"]["settlement"]
    assert len(settled["experiments"]["unknown"]) == 1, settled["experiments"]
    unknown = settled["experiments"]["unknown"][0]
    assert unknown["experiment_id"] == "000161", unknown
    assert "code_hash" in unknown["why"], unknown

    row = next(r for r in st.rows("experiments") if r["experiment_id"] == "000161")
    assert row["status"] == S.EXPERIMENT_ACTIVE, "拿不到证据就不许替它撤销"
    assert not row.get("voided_at") and not row.get("void_reason_code"), row

    lines = _settlement(ws)
    assert len(lines) == 1, "unknown 也是读数，要落盘"
    assert lines[0]["experiments"]["unknown"][0]["experiment_id"] == "000161"


# ------------------------------------------------------------------ 反真空①


def test_no_output_means_no_empty_rows(tmp_path: pathlib.Path):
    """反真空①：这一支一件产出都没有 ⇒ 一个字节都不写（不造空行）。"""
    st, cond, ws, top = _env(tmp_path)
    d = _child(cond, top, role="D", key="settle@d")
    _child(cond, d, role="E", key="settle@e")

    out = _stop(cond, scope=d)
    assert out.ok is True, out.error
    settled = (out.data or {})["stop_switch"]["settlement"]
    assert settled["checked"] is True, settled
    assert not settled["experiments"]["voided"], settled["experiments"]
    assert not settled["experiments"]["unknown"], settled["experiments"]
    assert not settled["manuscripts"]["registered"], settled["manuscripts"]
    assert settled["wrote"] is False, settled
    assert not _settlement(ws), "没有可结算的条目就不许写结算审计"
    assert not _artifacts(ws), "没有稿就不许动产物台账"
    assert list(st.rows("experiments")) == [], "没有产出就不许往实验表写行"


# ------------------------------------------------------------------ 反真空②


def test_without_the_settlement_step_the_positive_control_goes_red(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """反真空②：把结算那一步摘掉 ⇒ 正控① 红（实验仍 active、产物台账仍没有那一行）。"""
    st, cond, ws, top = _env(tmp_path)
    d = _child(cond, top, role="D", key="settle@d")
    e = _child(cond, d, role="E", key="settle@e")
    _experiment(st, eid="000160", owner=e, code_hash=CODE)
    _manuscript(ws, st, e)

    monkeypatch.setattr(stopsurvey, "settle_before_stop",
                        lambda *_a, **_k: {"checked": False, "why": "摘掉了"})
    out = _stop(cond, scope=d)
    assert out.ok is True, out.error

    row = next(r for r in st.rows("experiments") if r["experiment_id"] == "000160")
    assert row["status"] == S.EXPERIMENT_ACTIVE, "摘掉结算之后，实验行必须仍停在 active"
    assert not [x for x in _artifacts(ws)
                if x.get("path") == "manuscripts/E/e-proof-000061.md"]
    assert not _settlement(ws)
