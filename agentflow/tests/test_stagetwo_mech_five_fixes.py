# -*- coding: utf-8 -*-
"""二阶段机械五条（R1/R2/R4/R5/R8）的判据（2026-11-29 修路批）。

承接 `temp/stagetwo/REPORT.md` 的根因表：本文件只钉"机械可修"的那五条，另加一条
最小工作区的端到端彩排。判据本体与现场读数逐条对应：

| # | 判据 | 反真空 |
|---|---|---|
| R1 | 闸-B 读召唤 `params.defect_scope`：给 `proof` ⇒ 放行，不给 ⇒ 照旧拦；只套在 `verify_proof` 对象里不算 | 嵌套那一档仍拦（`test_r1_nested...`） |
| R2 | `defect_ref` 的「现行正文」认判词点名的、仍归本命题的稿（含 B 的优化副本） | 别的命题的稿 / 副本后来改过 ⇒ 仍 `stale` |
| R4 | `superseded → active` 不撤销锁；之后改同一格仍受原锁约束 | 把重放收严摘掉（旧"见终态即解锁"）⇒ 闸放行 |
| R5 | 受控拒在 run 的 `summons_refused` 与既有台账 `out/secretary/refusals.jsonl` 两处可读、读数一致 | 把留痕写点打桩关掉 ⇒ 台账 0 行 |
| R8 | 拒信按发起角色给路：B / 其他角色的拒信不出现 `verify_proof`，且工具名 ⊆ 该角色动作面 | 把 B 的拒信换回 V 那一段 ⇒ 扫描抓到 `verify_proof` |
| 端到端 | 命题层 fault → B 建副本 → 送 V：给 `defect_scope=proof` 放行 / 不给仍拦；副本判词下 `abandon(math_error)` 不再 stale；证伪通道走得通 | 同上各条 |

铁律：不抬版本（`PROMPT_VERSION` 与摘要 / golden 一个字节不动）；本文件只改
`temp/st2mech/` 之外的判据与五处机械根因，不动 `projects/`。

现场读数的复算入口：`temp/st2mech/probe_st2mech.py before|after`
（`out_before.txt` / `out_after.txt`），与 `temp/stagetwo/out/repro_stagetwo.py`
（原探针，未改一个字节）的分岔见 `temp/st2mech/REPORT.md` §①。
"""
from __future__ import annotations

import json
import pathlib
from typing import Any

import pytest

import test_agent_loop as TAL

from agentflow import depsection as DS
from agentflow import proofregistry as PR
from agentflow import refusals as RF
from agentflow import refutation as RFU
from agentflow import statementabandon as SA
from agentflow import v_defect as VD
from agentflow import v_defect_prior as VDP
from agentflow.agent_loop import run_role
from agentflow.llmseam import LlmSeam
from agentflow.store import Store
from _credential_fixture import issue_credential

SID = "000039"
OTHER = "000002"
ORIG = "manuscripts/F/f-proof-000002.md"
COPY = "manuscripts/B/b-proof-000010.md"
FULL = "设 Ω 为非空开集，K⊂Ω 紧，记 ρ:=dist(K,∂Ω)>0，则存在 ε>0 使 K 的 ε-邻域含于 Ω。"
P1 = ("第 1 步：取 Ω 为非空开集、K⊂Ω 紧。\n"
      "第 2 步：由 K 紧与 ∂Ω 闭得 ρ=dist(K,∂Ω)>0。\n"
      "第 3 步：取 ε=ρ/2 即得结论。")
PC = ("第 1 步：取 Ω 为非空开集、K⊂Ω 紧。\n"
      "第 2 步：记 ρ:=dist(K,∂Ω)>0（沿用命题的记号）。\n"
      "第 3 步：K 的 ρ/2-邻域含于 Ω，取 ε=ρ/2。")
#: 真机 16:37:08 副本改成的那一版（用来造"判词之后副本又改过"）。
PC2 = ("第 1 步：取 Ω 为非空开集、K⊂Ω 紧。\n"
       "第 2 步：若 ∂Ω≠∅ 取 ρ=dist(K,∂Ω)，若 ∂Ω=∅ 改取 ρ=1。\n"
       "第 3 步：取 ε=ρ/2。")
T0 = "2026-11-29T16:32:55+08:00"
T1 = "2026-11-29T17:53:54+08:00"
T2 = "2026-11-29T18:05:18+08:00"
MATH_BASIS = "第 2 步：ρ:=dist(K,∂Ω) 在 Ω=R^n 时不是有限正数。"


# ------------------------------------------------------------------ 夹具


def _ws(path: pathlib.Path) -> Store:
    st = Store(path)
    st.init()
    return st


def _seed(st: Store, sid: str = SID, *, manuscripts: dict | None = None,
          history: list | None = None, full: str = FULL,
          proof: str = P1) -> dict:
    row = {
        "stmt_id": sid, "origin": "own_result", "kind": "theorem",
        "label": f"探针命题 {sid}", "statement_text": full, "statement_full": full,
        "proof_text": proof,
        "manuscript_id": "000002" if sid == SID else sid,
        "manuscripts": manuscripts if manuscripts is not None else (
            {"1": ORIG} if sid == SID else {}),
        "manuscript_family": "f-proof", "proof_no": 1,
        "status": "active", "created_at": "2026-11-29T16:11:27+08:00",
        "created_by": "secretary-B", "quote_reason": "夹具：与真机 stmt:000039 同形",
        "bits": {},
    }
    if history:
        row["_statement_amend_history"] = history
    with st.tx("statements", actor="secretary-B") as tx:
        tx.upsert("statements", row)
    return dict(row)


def _write_manuscript(root: pathlib.Path, rel: str, proof: str, *,
                      full: str = FULL) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(f"# 探针手稿\n\n## 命题\n\n{full}\n\n## 证明\n\n{proof}\n",
                 encoding="utf-8")


def _write_verdict(root: pathlib.Path, *, statement_id: str = SID, proof: str = PC,
                   manuscript: str = "", scope: str = "statement",
                   at: str = T0, vid: str = "v-000004") -> dict:
    p = root / "verifications" / f"{statement_id}.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    row = {
        "at": at, "statement_id": statement_id, "stmt_id": statement_id,
        "verification_id": vid, "proof_no": 1,
        "proof_sha256": PR.proof_sha(proof), "defect_step": 2, "verdict": "有毛病",
        "secretary_judge": {
            "axis": "fault", "checked": True, "decision": "", "defect_scope": scope,
            "fault_cause": "", "fault_kind": "math",
            "reason": "夹具：与真机 v-000004 同形的判词", "report_gap": "",
        },
    }
    if manuscript:
        row["manuscript"] = manuscript
        row["object_path"] = manuscript
    with p.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


def _gate_fixture(path: pathlib.Path, *, history: list | None = None,
                  proof: str = P1) -> tuple[Store, dict]:
    st = _ws(path)
    _seed(st, history=history)
    _write_manuscript(st.root, ORIG, P1)
    _write_verdict(st.root, proof=PC)
    return st, VD.statement_scope_gate(st.root, statement_id=SID, store=st)


def _copy_fixture(path: pathlib.Path, *, other_owns_copy: bool = False,
                  copy_proof: str = PC) -> tuple[Store, pathlib.Path]:
    st = _ws(path)
    _seed(st)
    if other_owns_copy:
        _seed(st, OTHER, manuscripts={"1": COPY})
    _write_manuscript(st.root, ORIG, P1)
    _write_manuscript(st.root, COPY, copy_proof)
    _write_verdict(st.root, proof=PC, manuscript=COPY)
    return st, st.root


# ------------------------------------------------------------------ R1 撤回信号


def _say(obj: dict[str, Any]) -> str:
    return json.dumps(obj, ensure_ascii=False)


def _run_b_summons_v(path: pathlib.Path, *, with_scope: bool) -> tuple[Any, Store]:
    """真跑一趟 B：模型第一步召唤 V，`params` 里带不带 `defect_scope` 由调用方定。"""
    scripts = {
        "B": [_say({"summon": {"role": "V", "task": f"审 stmt:{SID} 的副本",
                               "params": {"statement_id": SID,
                                          "proof_manuscript": COPY,
                                          "proof_sha256": PR.proof_sha(PC),
                                          **({"defect_scope": "proof"}
                                             if with_scope else {})}}}),
              _say({"final": "收工"})],
        "V": [_say({"final": "看过了"})],
    }
    st, cond, reg, gw, ws = TAL._wired(path, scripts)
    _seed(st)
    _write_manuscript(st.root, COPY, PC)
    _write_verdict(st.root, proof=PC, manuscript=COPY)
    seam = LlmSeam(role="B", session_root=ws, gateway=gw["B"],
                   price=(0.0, 0.0), sid="test-run")
    run = run_role("B", "把副本送 V", store=st, registry=reg, conductor=cond, seam=seam,
                   workspace_root=str(ws), sid="test-run", from_env=False)
    return run, st


def test_r1_b_declared_scope_in_params_unblocks_the_dispatch(tmp_path: pathlib.Path):
    """R1 两端（真循环）：`params.defect_scope="proof"` ⇒ 派得出去；不给 ⇒ 受控拒。

    改前两向都拒（`dispatch_precheck` 只读命题号）；第三向 `test_r1_nested...` 钉
    "只有顶层那一格算数"。
    """
    blocked_run, blocked_st = _run_b_summons_v(tmp_path / "no_scope", with_scope=False)
    assert blocked_run.summons == [], blocked_run.summons
    refused = blocked_run.summons_refused
    assert len(refused) == 1, refused
    assert refused[0]["refused"] == "statement_scope_fault_unamended", refused
    recs = RF.refusal_records(str(blocked_st.root))
    assert [r["kind"] for r in recs] == ["statement_scope_fault_unamended"], recs

    open_run, _ = _run_b_summons_v(tmp_path / "with_scope", with_scope=True)
    assert open_run.summons == ["V"], (open_run.summons, open_run.summons_refused)
    assert open_run.summons_refused == [], open_run.summons_refused


def test_r1_nested_verify_proof_scope_is_not_a_declaration(tmp_path: pathlib.Path):
    """R1 反真空：只把 `defect_scope` 套在 `params["verify_proof"]` 里 ⇒ 仍拦。

    真机第 3 次就是这么套的（`verify_proof:{"defect_scope":"proof"}`）；闸只认本层
    声明的顶层键，不替调用方从别的工具的参数字典里猜。
    """
    st, _ = _copy_fixture(tmp_path / "ws")
    nested = VDP.dispatch_precheck(
        str(st.root), role="V",
        params={"statement_id": SID, "proof_manuscript": COPY,
                "verify_proof": {"defect_scope": "proof"}},
        task=f"审 {COPY}", store=st, caller="B")
    assert nested["blocked"] is True, nested
    assert nested["gate"]["incoming_scope"] == "", nested["gate"]

    bogus = VDP.dispatch_precheck(
        str(st.root), role="V",
        params={"statement_id": SID, "defect_scope": "看起来像证明层"},
        task=f"审 {COPY}", store=st, caller="B")
    assert bogus["blocked"] is True, bogus
    assert bogus["gate"]["incoming_scope"] == "", bogus["gate"]

    top = VDP.dispatch_precheck(
        str(st.root), role="V",
        params={"statement_id": SID, "defect_scope": "proof"},
        task=f"审 {COPY}", store=st, caller="B")
    assert top["blocked"] is False, top
    assert top["gate"]["incoming_scope"] == "proof", top["gate"]


# ------------------------------------------------------------------ R2 现行正文认副本


def test_r2_abandon_accepts_the_copy_the_verdict_was_written_on(
        tmp_path: pathlib.Path):
    """R2 正控：v-000004 盖的是 B 的副本（不是命题行 #p1）⇒ `abandon(math_error)` 不再 stale。

    真机读数：v-000004.proof_sha256=`c013168b…`（副本），stmt:000039 #p1=`b66b68d2…`。
    副本经唯一反查口 `manuscriptretire.statement_of_manuscript` 仍归 000039 ⇒ 以副本的
    现行正文为准。
    """
    st, root = _copy_fixture(tmp_path / "ws")
    got = SA.check_abandon_reason(
        st, kind="math_error", basis=MATH_BASIS,
        defect_ref=f"verifications/{SID}.jsonl#v-000004",
        statement_id=SID, root=str(root))
    assert got["checked"] is True, got
    assert got["refused"] == "", got
    detail = dict(got.get("detail") or {})
    assert detail["defect_manuscript"] == COPY, detail
    assert detail["manuscript_owner"] == SID, detail
    assert detail["manuscript_proof_sha256"] == PR.proof_sha(PC), detail

    #: 真走写口也真的落成（不是只有判据本体放行）。
    applied = SA.apply_abandonment(
        st, statement_id=SID, reason="理由", at="2026-11-29T21:00:00+08:00",
        abandon_kind="math_error", abandon_basis=MATH_BASIS,
        defect_ref=f"verifications/{SID}.jsonl#v-000004")
    assert applied["checked"] is True and applied["abandoned"] is True, applied
    row = next(dict(r) for r in st.rows("statements") if str(r.get("stmt_id")) == SID)
    assert row["status"] == "abandoned", row["status"]


def test_r2_abandon_still_stale_for_another_statements_manuscript(
        tmp_path: pathlib.Path):
    """R2 反真空：判词点名的稿按台账归另一条命题 ⇒ 仍 `stale` 拒。

    不拿"别的命题的稿"当"这一条证明有数学错误"的证据。
    """
    st, root = _copy_fixture(tmp_path / "ws", other_owns_copy=True)
    got = SA.check_abandon_reason(
        st, kind="math_error", basis=MATH_BASIS,
        defect_ref=f"verifications/{SID}.jsonl#v-000004",
        statement_id=SID, root=str(root))
    assert got["checked"] is False, got
    assert got["refused"] == "abandon_defect_ref_stale", got
    detail = dict(got.get("detail") or {})
    assert detail["defect_manuscript"] == COPY, detail
    assert detail["manuscript_owner"] == OTHER, detail
    assert OTHER in str(got.get("why") or ""), got["why"]


def test_r2_abandon_still_stale_when_the_copy_changed_after_the_verdict(
        tmp_path: pathlib.Path):
    """R2 反真空（另一向）：判词盖的副本后来又被改过 ⇒ 仍 `stale`。

    这一档是"判词对旧稿"的原义（真机 16:37:08 副本改到 `024d4655…` 之后，v-000004
    盖的 `c013168b…` 就该 stale）；放宽只针对"副本没改、判词就是它"那一档。
    """
    st, root = _copy_fixture(tmp_path / "ws")
    _write_manuscript(root, COPY, PC2)
    got = SA.check_abandon_reason(
        st, kind="math_error", basis=MATH_BASIS,
        defect_ref=f"verifications/{SID}.jsonl#v-000004",
        statement_id=SID, root=str(root))
    assert got["checked"] is False, got
    assert got["refused"] == "abandon_defect_ref_stale", got
    assert "又改过" in str(got.get("why") or ""), got["why"]


# ------------------------------------------------------------------ R4 amend 解锁


def test_r4_superseded_then_active_still_blocks(tmp_path: pathlib.Path):
    """R4：17:53:54 superseded → 18:05:18 active ⇒ 闸仍锁（翻烧饼不撤销锁）。

    改前 `blocked=False`（真机现场读数）：只要历史上出现过终态就算解锁。
    """
    st, gate = _gate_fixture(
        tmp_path / "ws",
        history=[
            {"at": T1, "by": "secretary-B", "task_id": "t-000427",
             "changes": {"status": {"from": "active", "to": "superseded"}}},
            {"at": T2, "by": "secretary-B", "task_id": "t-000427",
             "changes": {"status": {"from": "superseded", "to": "active"}}},
        ])
    assert gate["checked"] is True, gate
    assert gate["blocked"] is True, gate
    assert gate["refused"] == "statement_scope_fault_unamended", gate
    assert gate["amend"]["after"] == [], gate["amend"]
    assert len(gate["amend"]["revoked"]) == 1, gate["amend"]
    assert "翻回去不撤销锁" in gate["why"], gate["why"]

    #: "改回 active 之后再改同一格"（status active → active）也不解锁。
    _seed_extra_history = [
        {"at": T1, "by": "secretary-B", "task_id": "t-000427",
         "changes": {"status": {"from": "active", "to": "superseded"}}},
        {"at": T2, "by": "secretary-B", "task_id": "t-000427",
         "changes": {"status": {"from": "superseded", "to": "active"}}},
        {"at": "2026-11-29T18:10:00+08:00", "by": "secretary-B", "task_id": "t-000427",
         "changes": {"quote_reason": {"from": "旧", "to": "新"}}},
    ]
    st2, gate2 = _gate_fixture(tmp_path / "ws2", history=_seed_extra_history)
    assert gate2["blocked"] is True, gate2


def test_r4_a_real_terminal_after_the_revival_still_unlocks(tmp_path: pathlib.Path):
    """R4 正控（别收严过头）：翻回 active 之后又真的判成 refuted ⇒ 放行。"""
    st, gate = _gate_fixture(
        tmp_path / "ws",
        history=[
            {"at": T1, "by": "secretary-B", "task_id": "t-000427",
             "changes": {"status": {"from": "active", "to": "superseded"}}},
            {"at": T2, "by": "secretary-B", "task_id": "t-000427",
             "changes": {"status": {"from": "superseded", "to": "active"}}},
            {"at": "2026-11-29T18:30:00+08:00", "by": "secretary-B",
             "task_id": "t-000427",
             "changes": {"status": {"from": "active", "to": "refuted"}}},
        ])
    assert gate["blocked"] is False, gate
    assert gate["amend"]["after"], gate["amend"]
    assert "refuted" in "/".join(gate["amend"]["after"][0]["cells"]), gate["amend"]


def test_r4_anti_vacuum_the_old_scan_would_unlock(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch):
    """R4 反真空：把收严摘掉（旧"见终态即解锁"）⇒ 同一现场立刻放行。"""

    def _old_scan(history, trigger_at):
        out = []
        for entry in history:
            if not isinstance(entry, dict):
                continue
            if not VD._iso_after(entry.get("at"), trigger_at):
                continue
            cells = VD._amend_cells(entry)
            if cells:
                out.append({"at": str(entry.get("at") or ""),
                            "by": str(entry.get("by") or ""), "cells": cells})
        return out, []

    monkeypatch.setattr(VD, "_amend_unlock_entries", _old_scan)
    _st, gate = _gate_fixture(
        tmp_path / "ws",
        history=[
            {"at": T1, "by": "secretary-B", "task_id": "t-000427",
             "changes": {"status": {"from": "active", "to": "superseded"}}},
            {"at": T2, "by": "secretary-B", "task_id": "t-000427",
             "changes": {"status": {"from": "superseded", "to": "active"}}},
        ])
    assert gate["blocked"] is False, (
        "把重放收严摘掉之后闸仍锁着 ⇒ 这一条判据没在量那处收严", gate)


# ------------------------------------------------------------------ R5 受控拒留痕


def test_r5_controlled_refusal_is_readable_in_the_run_and_the_ledger(
        tmp_path: pathlib.Path):
    """R5：同一次派活前的受控拒在 run 的 `summons_refused` 与台账两处可读、读数一致。

    台账行的键按 `refusals.record_refusal` 的六格 + 本闸补的三格：
    `kind`（拒信码）/ `why`（拒信原文）/ `role`（谁被拒，发起方）/ `task_id` /
    `where`（哪道闸）/ `statement_id` / `manuscript` / `refused_to`。
    """
    run, st = _run_b_summons_v(tmp_path / "ws", with_scope=False)
    refused = run.summons_refused
    assert len(refused) == 1, refused
    recs = RF.refusal_records(str(st.root))
    assert len(recs) == 1, recs
    rec = recs[0]
    assert rec["kind"] == refused[0]["refused"] == "statement_scope_fault_unamended", (
        rec, refused)
    assert rec["why"] in refused[0]["error"], (rec["why"], refused[0]["error"])
    assert rec["role"] == "B", rec
    assert rec["refused_to"] == "V", rec
    assert rec["statement_id"] == SID, rec
    assert rec["manuscript"] == COPY, rec
    assert rec["task_id"], rec
    assert rec["where"] == "v_defect_prior.dispatch_precheck", rec
    assert rec["gate"] == "statement_scope_gate", rec


def test_r5_anti_vacuum_without_the_record_nothing_is_readable(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch):
    """R5 反真空：把留痕写点打桩关掉 ⇒ 同一笔拒信在台账里 0 行（但拒照样发生）。"""
    monkeypatch.setattr(RF, "record_refusal", lambda *a, **k: None)
    st, _ = _copy_fixture(tmp_path / "ws")
    pre = VDP.dispatch_precheck(
        str(st.root), role="V",
        params={"statement_id": SID, "proof_manuscript": COPY},
        task=f"审 {COPY}", store=st, caller="B", task_id="t-1")
    assert pre["blocked"] is True, pre
    assert pre["refusal_record"] is None, pre
    assert RF.refusal_records(str(st.root)) == [], RF.refusal_records(str(st.root))


# ------------------------------------------------------------------ R8 拒信按角色给路


def _role_surface(role: str, root: pathlib.Path) -> set[str]:
    """该角色的动作面（capabilities 的动作名 + 工具面名字；`own.` 前缀折成动作名）。"""
    from agentflow import capabilities as C
    from agentflow.tools import ROLES, build_registry

    st = Store(root)
    st.init()
    reg = build_registry(store=st, workspace_root=st.root,
                         roles=tuple(ROLES), strict=True).registry
    names = {a.action for a in C.CAPABILITIES[role]}
    names |= {s.name for s in reg.for_role(role)}
    return names


#: 拒信里可能点到的工具 / 动作名（逐条都要 ⊆ 收件人的动作面）。
_SCANNED_NAMES: tuple[str, ...] = (
    "verify_proof", "verify.read_proof", "table.update", "table.create",
    "own.refute_by_sign", "refute_by_sign", "attack.abandon_plan", "abandon_plan",
)


def _scanned(text: str) -> list[str]:
    return [name for name in _SCANNED_NAMES if name in text]


def _surface_has(surface: set[str], name: str) -> bool:
    return name in surface or name.replace("own.", "") in surface


@pytest.mark.parametrize("audience", ["B", "E", "F", "V"])
def test_r8_every_dispatch_refusal_tool_name_is_in_the_role_surface(
        tmp_path: pathlib.Path, audience: str):
    """R8 负控：逐角色扫拒信里的工具名 ⇒ 必须 ⊆ 该角色动作面（V 只认自己的原话）。"""
    st, _ = _copy_fixture(tmp_path / f"ws_{audience}")
    pre = VDP.dispatch_precheck(
        str(st.root), role="V",
        params={"statement_id": SID, "proof_manuscript": COPY},
        task=f"审 {COPY}", store=st, caller=audience)
    assert pre["blocked"] is True, pre
    text = str(pre["why"] or "")
    surface = _role_surface(audience, tmp_path / f"surface_{audience}")
    found = _scanned(text)
    outside = [name for name in found if not _surface_has(surface, name)]
    assert outside == [], (audience, outside, found, text)


def test_r8_b_refusal_names_paths_b_can_walk(tmp_path: pathlib.Path):
    """R8 正控：B 的拒信给出两条它真走得到的路，且不出现 `verify_proof`。"""
    st, _ = _copy_fixture(tmp_path / "ws")
    pre = VDP.dispatch_precheck(
        str(st.root), role="V",
        params={"statement_id": SID, "proof_manuscript": COPY},
        task=f"审 {COPY}", store=st, caller="B")
    text = str(pre["why"] or "")
    assert "verify_proof" not in text, text
    assert "own.refute_by_sign" in text, text
    assert "abandon_kind=\"math_error\"" in text, text
    assert "defect_ref" in text and "abandon_basis" in text, text
    assert "改述后的命题是另一条命题" in text, text


def test_r8_v_refusal_keeps_the_original_wording(tmp_path: pathlib.Path):
    """R8 两端之一：V 的拒信保留原话（`verify_proof(defect_scope=…)` 是它的入口）。"""
    v_tail = VD.refusal_tail("V")
    assert "`verify_proof` 里显式给 `defect_scope=\"proof\"`" in v_tail, v_tail
    assert "own.refute_by_sign" not in v_tail, v_tail
    b_tail = VD.refusal_tail("B")
    assert "verify_proof" not in b_tail, b_tail


def test_r8_anti_vacuum_b_would_scan_verify_proof_from_v_tail(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch):
    """R8 反真空：把 B 的拒信换回 V 那一段 ⇒ 逐角色扫描当场抓到 `verify_proof`。"""
    monkeypatch.setattr(VD, "refusal_tail", lambda audience="": VD._TAIL_FOR_V)
    st, _ = _copy_fixture(tmp_path / "ws")
    pre = VDP.dispatch_precheck(
        str(st.root), role="V",
        params={"statement_id": SID, "proof_manuscript": COPY},
        task=f"审 {COPY}", store=st, caller="B")
    text = str(pre["why"] or "")
    surface = _role_surface("B", tmp_path / "surface")
    outside = [n for n in _scanned(text) if not _surface_has(surface, n)]
    assert "verify_proof" in outside, (outside, text)


# ------------------------------------------------------------------ 端到端彩排


def _put_refutation_case(st: Store) -> tuple[str, str]:
    """造一份 B 的证伪论证稿 + V 对那份正文的签（与 `test_refutation_channel` 同形）。"""
    P = "000001"
    Q = "000002"
    _seed(st, P, full="设 f 在 [0,1] 上连续，则 f 一致连续。",
          proof="取 δ=ε，逐点验证。", manuscripts={"1": "manuscripts/B/b-proof-000001.md"})
    _seed(st, Q, full="命题 000001 不成立：存在反例。", proof="（待写）")
    rel = "manuscripts/B/b-proof-000001.md"
    body = ("第 1 步：取 f 在 1/2 处跳跃，它不连续。\n"
            "第 2 步：因此 000001 的一致性断言在这个反例下不成立。\n"
            "第 3 步：命题 000001 是错的。")
    path = pathlib.Path(str(st.root)) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    text = ("# B 的证伪论证稿\n\n## 命题\n\n命题 000001 不成立。\n\n"
            f"## 证明\n\n{body}\n\n"
            + DS.render_dependency_section([]))
    path.write_text(text, encoding="utf-8")
    from agentflow import vsigns as VS

    normalized = VS.manuscript_proof_body(text)
    issue_credential(str(st.root), proof_text=normalized, statement_id=Q,
                     manuscript=rel, artifact_path=rel, call="call-refute")
    return P, rel


def test_e2e_statement_fault_copy_dispatch_abandon_and_refute(tmp_path: pathlib.Path):
    """端到端：命题层 fault → B 建副本 → 送 V；三条出路都在修后可走。

    逐格：
    ① 送 V 不给 `defect_scope` ⇒ 拦（run 的 `summons_refused` + 台账一致）；
    ② 送 V 给 `defect_scope="proof"` ⇒ 放行（`summons == ["V"]`）；
    ③ 副本判词下 `abandon(math_error)` 不再 stale（真写口落成 `abandoned`）；
    ④ `refute`（证伪通道）走得通：`refutation.refute_by_sign` 写成 `refuted`，
       并且闸随后放行（命题行真的被改过）。
    """
    # ①② 闸-B 两端
    blocked_run, blocked_st = _run_b_summons_v(tmp_path / "e2e_blocked", with_scope=False)
    assert blocked_run.summons == [], blocked_run.summons
    assert blocked_run.summons_refused[0]["refused"] == "statement_scope_fault_unamended"
    assert [r["kind"] for r in RF.refusal_records(str(blocked_st.root))] == [
        "statement_scope_fault_unamended"]

    open_run, _ = _run_b_summons_v(tmp_path / "e2e_open", with_scope=True)
    assert open_run.summons == ["V"], (open_run.summons, open_run.summons_refused)

    # ③ 副本判词 → abandon(math_error) 真的写得成
    st, root = _copy_fixture(tmp_path / "e2e_abandon")
    got = SA.apply_abandonment(
        st, statement_id=SID, reason="理由", at="2026-11-29T21:00:00+08:00",
        abandon_kind="math_error", abandon_basis=MATH_BASIS,
        defect_ref=f"verifications/{SID}.jsonl#v-000004")
    assert got["checked"] is True and got["abandoned"] is True, got
    row = next(dict(r) for r in st.rows("statements") if str(r.get("stmt_id")) == SID)
    assert row["status"] == "abandoned", row["status"]

    # ④ 证伪通道：P 在册 + 证伪论证稿 + V 对那份正文的签 ⇒ 落成 refuted
    st2 = _ws(tmp_path / "e2e_refute")
    P, rel = _put_refutation_case(st2)
    out = RFU.refute_by_sign(st2, statement_id=P, manuscript=rel)
    assert out["checked"] is True and out["wrote"] is True, out
    assert out["grade"] == "错误", out
    row2 = next(dict(r) for r in st2.rows("statements") if str(r.get("stmt_id")) == P)
    assert row2["status"] == "refuted", row2["status"]
    assert (row2.get("bits", {}).get("evidence") or {}).get("refutation_sign"), row2["bits"]
    #: 这一笔在命题行上留了 amend 记录 ⇒ 闸不再锁（证伪通道是"真改过"的一条）。
    gate = VD.statement_scope_gate(st2.root, statement_id=P, store=st2)
    assert gate["blocked"] is False, gate
