# -*- coding: utf-8 -*-
"""判据：L 的两件产物（`.lean` + `.steps.jsonl`）都登记在 formal 那一行。

## 为什么有这一条

`formal.record` 原来只把 `.lean` 写进 `code_path` / `artifact_paths`；`formalize`
同一笔落的 `out/formal-logs/formal-<6位号>.steps.jsonl`（逐步对照表）在盘上有、台账里
没有指针，读侧只能凭命名约定去猜。本判据钉住"两件都登记"：

| # | 判据 | 反真空 |
|---|---|---|
| a | 正控：`record` 之后那一行的 `observations.steps_path` / `params.steps_path` 等于 `formalize` 的 `steps_path`，`steps_sha256` 等于盘上字节；`evidencebits.formal_ledger_reading` 的 `payload` 也带这一格 | 去掉这一步写盘 ⇒ a 红 |
| b | 盘上没有对照表时那一行不声称有（空串），而 `.lean` 与 formal 行照旧成立 | 把 `_steps_artifact` 打成恒返回路径 ⇒ b 红 |
| c | 反真空（读侧）：把那一行的 `method` 改成别的值 ⇒ `closing.proof_experiment_rows` 与 `formal_ledger_reading` 当场读不到 | 不改 method 时两条读数都在（正控 a） |

## 零模型

全程只调 `AgentL` / 工具面，不构造模型；真 Lean 用本机绝对路径，没有则如实 skip。
工作区在 pytest 的 `tmp_path` 下。
"""
from __future__ import annotations

import hashlib
import json
import pathlib

import pytest

from conftest import lean_path

LEAN = lean_path()
HAVE_LEAN = LEAN.is_file()

SID = "000001"
CLAIM = "forall n : Nat, n + 0 = n"
STEPS = 12
PROOF = "\n\n".join(f"第 {k} 步：把第 {k - 1} 步的结论代入一次并化简。"
                    for k in range(1, STEPS + 1))
SOURCE = "\n".join([
    "import Init.Data.Nat.Basic",
    "",
    "namespace LProbe",
    "",
    "/-- 加零不改变自然数。 -/",
    "theorem add_zero_probe (n : Nat) : n + 0 = n := by",
    "  rfl",
] + [f"-- step {k}" for k in range(1, STEPS + 1)] + ["", "end LProbe", ""])


def _lean_on(monkeypatch: pytest.MonkeyPatch) -> None:
    from agentflow import agent_prompts as AP
    from agentflow import leantoolchain as LT

    monkeypatch.setenv("AGENTFLOW_LEAN_ENABLED", "1")
    if HAVE_LEAN:
        monkeypatch.setenv("AGENTFLOW_LEAN_BIN", str(LEAN))
    LT.reset_reading_cache()
    AP.reset_toolchain_readings()


def _skip_unless_usable(ws: pathlib.Path) -> None:
    from agentflow import leantoolchain as LT

    if not HAVE_LEAN:
        pytest.skip(f"本机没有 {LEAN} ⇒ 这一条要真跑检查器")
    if str(LT.lean_selfcheck_reading(root=ws).get("state")) != "usable":
        pytest.skip("Lean 自检不是 usable ⇒ 这一条要真跑检查器")


def _workspace(tmp_path: pathlib.Path):
    from agentflow.store import Store

    ws = tmp_path / "ws"
    st = Store(ws)
    st.init()
    with st.tx("statements", actor="agent-B") as tx:
        tx.upsert("statements", {
            "stmt_id": SID, "label": "加零不改变自然数",
            "statement": CLAIM, "statement_full": CLAIM, "proof_text": PROOF,
            "evidence_kind": "heuristic", "status": "active", "origin": "own_result",
            "quote_reason": "自产命题（判据不涉及外部原文）",
        }, note="test:statement")
    return st, ws


def _tools(st, ws):
    from agentflow.agent_l import install_l_tools

    return install_l_tools(st, workspace_root=ws)


def _call(reg, name: str, **params) -> dict:
    res = reg.call(name, **params)
    assert res.ok is True, (name, res.error)
    return dict(res.data or {})


def _recorded(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch):
    _lean_on(monkeypatch)
    st, ws = _workspace(tmp_path)
    _skip_unless_usable(ws)
    reg = _tools(st, ws)
    made = _call(reg, "formal.formalize", claim=CLAIM, source=SOURCE,
                 declaration_name="add_zero_probe", statement_id=SID)
    rec = _call(reg, "formal.record", statement_id=SID,
                code_path=str(made["path"]), declaration_name="add_zero_probe")
    return st, ws, made, rec


def test_a_both_artifacts_are_registered_on_the_formal_row(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """a：逐格核 `observations` / `params` / 台账派生读数三处的对照表指针与 sha。"""
    from agentflow import evidencebits as EB

    st, ws, made, rec = _recorded(tmp_path, monkeypatch)
    assert rec["recorded"] is True, rec
    assert str(made.get("steps_path") or "").endswith(".steps.jsonl"), made
    steps = ws / str(made["steps_path"])
    assert steps.is_file(), f"formalize 说落了对照表，盘上没有：{steps}"
    digest = hashlib.sha256(steps.read_bytes()).hexdigest()

    row = dict(st.rows("experiments")[0])
    obs = dict(row.get("observations") or {})
    params = dict(row.get("params") or {})
    assert str(obs.get("steps_path") or "") == str(made["steps_path"]), obs
    assert str(params.get("steps_path") or "") == str(made["steps_path"]), params
    assert str(obs.get("steps_sha256") or "") == digest, obs
    assert str(params.get("steps_sha256") or "") == digest, params

    stmt = next(dict(r) for r in st.rows("statements") if str(r.get("stmt_id")) == SID)
    reading = EB.formal_ledger_reading(stmt, [row])
    assert reading[1]["state"] == "verified", reading
    assert reading[1]["payload"]["steps_path"] == str(made["steps_path"]), reading
    assert reading[1]["payload"]["steps_sha256"] == digest, reading


def test_b_without_the_steps_file_the_row_claims_none(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """b：盘上没有对照表 ⇒ 这一格是空串（不拿命名约定猜一个）；formal 行照旧成立。"""
    _lean_on(monkeypatch)
    st, ws = _workspace(tmp_path)
    _skip_unless_usable(ws)
    from agentflow import evidencebits as EB

    reg = _tools(st, ws)
    made = _call(reg, "formal.formalize", claim=CLAIM, source=SOURCE,
                 declaration_name="add_zero_probe", statement_id=SID)
    (ws / str(made["steps_path"])).unlink()
    rec = _call(reg, "formal.record", statement_id=SID,
                code_path=str(made["path"]), declaration_name="add_zero_probe")
    assert rec["recorded"] is True, rec
    row = dict(st.rows("experiments")[0])
    obs = dict(row.get("observations") or {})
    params = dict(row.get("params") or {})
    assert str(obs.get("steps_path") or "") == "", obs
    assert str(params.get("steps_path") or "") == "", params
    assert row.get("method") == "formal" and row.get("evidence_kind") == "proof", row
    stmt = next(dict(r) for r in st.rows("statements") if str(r.get("stmt_id")) == SID)
    assert EB.formal_ledger_reading(stmt, [row])[1]["payload"]["steps_path"] == ""


def test_d_stubbing_the_lookup_makes_the_positive_reading_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """d：把 `_steps_artifact` 打成恒返回空串 ⇒ a 的那条断言当场变红（不是恒真）。"""
    from agentflow.agent_l.record import _Record

    monkeypatch.setattr(_Record, "_steps_artifact",
                        lambda self, rel, proof_no: ("", ""))
    _lean_on(monkeypatch)
    st, ws = _workspace(tmp_path)
    _skip_unless_usable(ws)
    reg = _tools(st, ws)
    made = _call(reg, "formal.formalize", claim=CLAIM, source=SOURCE,
                 declaration_name="add_zero_probe", statement_id=SID)
    rec = _call(reg, "formal.record", statement_id=SID,
                code_path=str(made["path"]), declaration_name="add_zero_probe")
    assert rec["recorded"] is True, rec
    row = dict(st.rows("experiments")[0])
    obs = dict(row.get("observations") or {})
    assert str(obs.get("steps_path") or "") == "", obs
    # a 的那一句在打桩之后必然不成立 —— 它红了，才说明 a 的绿来自这一段接线。
    assert str(obs.get("steps_path") or "") != str(made.get("steps_path") or ""), obs


def test_c_changing_the_method_makes_the_formal_readings_disappear(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """c：把那一行的 `method` 改成 numeric ⇒ 收工门的 formal 计数与 formal 读表都读不到。"""
    from agentflow import closing as CL
    from agentflow import evidencebits as EB
    from agentflow import numericproof as NP
    from agentflow import schema as S
    from agentflow.store import Store

    st, ws, _made, rec = _recorded(tmp_path, monkeypatch)
    assert CL._leg_reading(st, "proof_experiment_rows", ws)[0] == 1
    path = ws / "data" / S.TABLES["experiments"]["file"]
    doc = json.loads(path.read_text(encoding="utf-8"))
    for row in doc["rows"]:
        if str(row.get("experiment_id")) == str(rec["experiment_id"]):
            row.update({"method": "numeric", "evidence_kind": "cross_check",
                        "result": "supports", "negation_kind": "not_proved"})
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(doc, ensure_ascii=False, indent=2) + "\n")

    vac = Store(ws)
    rows = [dict(r) for r in vac.rows("experiments")]
    stmt = next(dict(r) for r in vac.rows("statements") if str(r.get("stmt_id")) == SID)
    assert CL._leg_reading(vac, "proof_experiment_rows", ws)[0] == 0
    assert EB.formal_ledger_reading(stmt, rows) == {}
    assert NP.proof_channel(stmt, rows) == ""
