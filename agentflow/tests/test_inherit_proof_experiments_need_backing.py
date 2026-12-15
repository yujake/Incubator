# -*- coding: utf-8 -*-
"""判据：继承实验行时「只继承好的东西」（业主 2026-12-15）。

业主原话：「那继承时不是只继承好的东西吗？半吊子的为什么继承？」
命题层早就有真 V 签筛（`statement_triage`）；实验层此前整表复制（取证报告
`temp/inherit-halfbaked/REPORT.md`：178 行全进、59 条无 V 签的 proof 行也进）。
这一组钉住补上的实验筛：

- 非 formal 的 `evidence_kind=proof` 只认 `numericproof.exhaustion_backing(...).state
  == "signed"`；formal proof 按 `verifier_output` 非空；`cross_check` / `heuristic`
  照旧继承；`status=voided` 不再作为证据（先判）；
- 留存的 signed proof 行，它的 V 凭据（`exhaustion_backing.ledger`）显式进闭包，
  不靠"碰巧被某条命题引到"；
- 被丢实验号的悬空引用：非签绑定字段裁掉，V 签绑定的 `proof_text` 原字节保留并
  在 `dangling_exp_refs` / `closure.dangling` 里点名（不静默）。

夹具全部在 `tmp_path` 自建（真 Store / 真 AgentE / 真 AgentV），不读真机
`projects/`；反真空部分把判据打桩成"恒签 / 恒没签 / 读自述 / 读报告存在 /
读 status / 按 evidence_kind 一刀切"，每条都必须让正控红。
"""
from __future__ import annotations

import pathlib
import shutil
import sys
from typing import Any
from unittest.mock import patch

import pytest

from conftest import (add_literature, e_form_gate_ok, sign_before_registration,
                      sign_for_the_gate)
from _proof_manuscript_fixture import write_proof_manuscript
from _same_statement_stub import SameStatementStub
from test_t3_backing_requires_a_third_party_signature import (
    DEFECTIVE_PROBE,
    EXHAUSTIVE_PROBE,
    _e_manuscript,
    _land_and_resign,
    _store,
    _v,
    _write,
)

from agentflow import closing as CL
from agentflow import exhaustionreport as ER
from agentflow import inherit as INH
from agentflow import inherit_filter as F
from agentflow import numericproof as NP
from agentflow import schema as S
from agentflow.agent_b import AgentB
from agentflow.agent_e import AgentE
from agentflow.store import Store

_REPO = pathlib.Path(__file__).resolve().parents[1]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))


def _probe(base: str, tag: str) -> str:
    """给每个 E 实验一份不同的穷举论证正文（否则 V 只能找到一条同文的实验行）。"""
    return base.replace("枚举 K_9 全部 2^36 个二染色",
                        f"枚举（{tag}）K_9 全部 2^36 个二染色")


def _run(st: Store, rel: str, probe: str, tag: str) -> dict:
    """E 真跑一次穷举实验，并把 ②③ 落盘（真 AgentE 写口）。"""
    _write(st, rel, probe)
    out = e_form_gate_ok(AgentE(st, config={}, workspace_root=st.root)).run_experiment(
        f"R(3,4)=9（{tag}）", f"ramsey34-{tag}", rel, method="numeric")
    row = [r for r in st.rows("experiments")
           if r["experiment_id"] == out["experiment_id"]][0]
    return _land_and_resign(st, row)


def _reg(st: Store, proof_text: str, body: str, label: str, *,
         manuscript_rel: str | None = None,
         quote_reason: str = "own_result：我方推导，没有第二份文本可比对",
         line_label: str = "") -> tuple[str, str]:
    """登记一条命题（真 B 写口）；载体与预置签都按生产形态落盘。"""
    if manuscript_rel is None:
        manuscript_rel = write_proof_manuscript(
            st.root, f"{abs(hash(body)) % 900000 + 100000:06d}",
            proof_text, statement_full=body)
    sign_before_registration(st.root, proof_text=proof_text, times=1,
                             object_path=manuscript_rel)
    filed = AgentB(st, extractor=None, extract_text=None).register_statement(
        origin="own_result", derived_from=["999999"], kind="conjecture", label=label,
        statement_full=body, statement_text=body[:40], proof_text=proof_text,
        evidence_kind="cross_check", doc_id=S.format_id(0),
        line_range={"start": 1, **({"label": line_label} if line_label else {})},
        quote_verified=False, quote_reason=quote_reason,
        proof_manuscript=manuscript_rel)
    assert filed.get("ok"), filed
    return str(filed["stmt_id"]), manuscript_rel


@pytest.fixture(scope="module")
def source(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """一套源工作区：signed / defective / unsigned / cross_check / 无引用 signed / voided。"""
    base = tmp_path_factory.mktemp("inherit-proof-source")
    stub = SameStatementStub()
    with patch.object(__import__("agentflow.llmseam", fromlist=["LlmSeam"]).LlmSeam,
                      "for_secretary", classmethod(lambda cls, **kw: stub)):
        st = _store(base)
        add_literature(st, S.format_id(0))
        ok = _run(st, "code/ok.py", _probe(EXHAUSTIVE_PROBE, "ok"), "ok")
        bad = _run(st, "code/bad.py", _probe(DEFECTIVE_PROBE, "bad"), "bad")
        uns = _run(st, "code/uns.py", _probe(EXHAUSTIVE_PROBE, "uns"), "uns")
        cross = _run(st, "code/cross.py", _probe(EXHAUSTIVE_PROBE, "cross"), "cross")
        unref = _run(st, "code/unref.py", _probe(EXHAUSTIVE_PROBE, "unref"), "unref")
        voided = _run(st, "code/voided.py", _probe(EXHAUSTIVE_PROBE, "voided"), "voided")
        with st.tx("experiments", actor="test") as tx:
            tx.upsert("experiments", dict(cross, evidence_kind="cross_check"))
            tx.upsert("experiments", dict(voided, evidence_kind="cross_check",
                                         status="voided", voided_by="test",
                                         voided_at="2026-12-15T20:00:00+08:00",
                                         void_reason_code="run_failed",
                                         void_reason="夹具：作废的 cross_check 照旧继承",
                                         voided_code_to=str(voided.get("code_hash") or "0" * 64)))

        ok_col, bad_col = NP.proof_column(ok), NP.proof_column(bad)
        unref_col = NP.proof_column(unref)
        # ① signed：登记命题 + V 真会审「成立」，报告签住；再给命题签满
        e_ok = _e_manuscript(st, ok, ok_col)
        sid_ok, _rel_ok = _reg(st, ok_col, "夹具-ok：对任意正整数 n，R(3,4)=9。",
                              "夹具-ok 命题", manuscript_rel=e_ok)
        got_ok = _v(st).verify_proof(sid_ok, proof_text=ok_col, proof_manuscript=e_ok)
        assert got_ok.get("verdict") == "成立", got_ok
        sign_for_the_gate(st.root, statement_id=sid_ok, proof_text=ok_col, times=3,
                          store=st, manuscript=e_ok)
        # ② defective：同一份能力，用真 V 判「有毛病」（defect_step=4）
        e_bad = _e_manuscript(st, bad, bad_col)
        sid_bad, _rel_bad = _reg(st, bad_col, "夹具-bad：对任意正整数 n，R(3,4)=9。",
                                "夹具-bad 命题", manuscript_rel=e_bad)
        got_bad = _v(st).verify_proof(sid_bad, proof_text=bad_col, proof_manuscript=e_bad)
        assert got_bad.get("verdict") == "有毛病" and got_bad.get("defect_step") == 4, got_bad
        # ③ unsigned：不派 V；④ cross_check；⑤ 无引用 signed：V 未在册签落 pending
        got_unref = _v(st).verify_proof(
            "", proof_text=unref_col,
            proof_manuscript=_e_manuscript(st, unref, unref_col))
        assert got_unref.get("checked") is True, got_unref
        # ⑥ 一条 V 签命题：proof_text 引到被丢的 bad 实验，quote_reason/label 也引
        ref_col = ok_col + f"\n\n（沿用 exp:{bad['experiment_id']} 的读数）"
        sid_ref, rel_ref = _reg(
            st, ref_col, "夹具-ref：对任意正整数 n，R(3,4)=9。", "夹具-ref 命题",
            quote_reason=f"own_result：依据 exp:{bad['experiment_id']} 的实验，无文献",
            line_label=f"exp:{bad['experiment_id']}")
        sign_for_the_gate(st.root, statement_id=sid_ref, proof_text=ref_col, times=3,
                          store=st, manuscript=rel_ref)
    return {"root": pathlib.Path(st.root), "ok": str(ok["experiment_id"]),
            "bad": str(bad["experiment_id"]), "uns": str(uns["experiment_id"]),
            "cross": str(cross["experiment_id"]),
            "unref": str(unref["experiment_id"]), "voided": str(voided["experiment_id"]),
            "sid_ref": sid_ref}


def _backing_payload(row: dict, state: str) -> dict:
    """签读口的桩形状（与 `numericproof.exhaustion_backing` 同键）。"""
    return {"checked": True, "state": state, "backed": state == NP.EXHAUSTION_BACKING_SIGNED,
            "experiment_id": str(row.get("experiment_id") or ""),
            "statement_id": "", "report_path": "", "report_sha256": "0" * 64,
            "recorded_report_sha256": "", "verdict": "成立" if state == "signed" else "",
            "defect_step": None, "ledger": "", "why": "（桩）", "problems": []}


def _copy_workspace(source: dict, tmp_path: pathlib.Path, name: str) -> pathlib.Path:
    dest = tmp_path / name
    shutil.copytree(source["root"], dest)
    return dest


def _positive_invariants(got: dict, source: dict, target: pathlib.Path) -> None:
    """正控的核心读数（负控 / 反真空每一条都必须让这里抛 AssertionError）。"""
    assert got.get("checked"), got.get("problems")
    exp_map = (got.get("plan") or {}).get("by_table", {}).get("experiments") or {}
    stmt_map = (got.get("plan") or {}).get("by_table", {}).get("statements") or {}
    store = Store(target)
    exps, stmts = store.rows("experiments"), store.rows("statements")
    assert all(source[k] in exp_map for k in ("ok", "cross", "unref", "voided")), exp_map
    want = {exp_map[source[k]] for k in ("ok", "cross", "unref", "voided")}
    assert {r["experiment_id"] for r in exps} == want, (
        "目标实验行应只有 signed proof + cross_check（含作废的 cross_check）")
    for key in ("bad", "uns"):
        assert source[key] not in exp_map, f"{key} 被继承了：{exp_map.get(source[key])}"

    for key in ("ok", "unref"):
        row = next(r for r in exps if r["experiment_id"] == exp_map[source[key]])
        got_b = NP.exhaustion_backing(row, root=target, statements=stmts)
        assert got_b["state"] == NP.EXHAUSTION_BACKING_SIGNED, (key, got_b)
        ledger = str(got_b.get("ledger") or "").split("#", 1)[0]
        assert ledger and (target / ledger).is_file(), (key, ledger)

    reading = NP.suspect_self_signed(exps, root=target, statements=stmts)
    assert reading["total"] == 0, reading["suspects"]
    assert reading["states"]["signed"] == 2, reading["states"]
    for field in ("owed_to_v", "owed_to_producer", "repair_cell", "retired"):
        assert int(reading["account"].get(field) or 0) == 0, reading["account"]
    assert reading["account"]["measured"] == 2, reading["account"]

    rep = CL.check_closing(Store(target), checks=("load_bearing",),
                           project_dir="", report_path="")
    assert rep.status["load_bearing"] == "na", rep.to_dict()
    assert "suspect_self_signed" not in {f.code for f in rep.findings}

    tri = (got.get("triage") or {}).get("experiments") or {}
    assert tri.get("scanned") == 6, tri
    assert len(tri.get("kept") or []) == 4, tri
    assert len(tri.get("rejected") or []) == 2, tri
    by = tri.get("by_reason") or {}
    assert by.get("inherit_proof_signed") == 2, by
    assert by.get("inherit_non_proof") == 2, by
    assert by.get("reject_proof_defective") == 1, by
    assert by.get("reject_proof_unsigned") == 1, by
    voided = tri.get("voided") or {}
    assert voided.get("scanned") == 1 and voided.get("decision") == "sign_rule_only", voided
    assert source["voided"] in (voided.get("inherited") or []), voided

    # V 签绑定的 proof_text 不改：源与目标逐字节相同；旧 exp 号仍在正文里
    src_ref = next(r for r in Store(source["root"]).rows("statements")
                   if r["stmt_id"] == source["sid_ref"])
    tgt_ref = next(r for r in stmts
                   if r["stmt_id"] == stmt_map.get(source["sid_ref"]))
    assert tgt_ref["proof_text"] == src_ref["proof_text"]
    assert tgt_ref.get("proof_sha256") == src_ref.get("proof_sha256")
    assert f"exp:{source['bad']}" in str(tgt_ref["proof_text"])
    assert "exp:" not in str(tgt_ref.get("quote_reason") or "")
    assert "exp:" not in str((tgt_ref.get("line_range") or {}).get("label") or "")
    records = tri.get("dangling_exp_refs") or []
    assert any(r.get("action") == "kept" and r.get("field") == "proof_text"
               and source["bad"] in (r.get("exp_ids") or []) for r in records), records
    assert any(r.get("action") == "trimmed" and r.get("field") == "quote_reason"
               for r in records), records
    dangling = (((got.get("closure") or {}).get("readings") or {}).get("closure")
                or {}).get("dangling") or []
    assert any(str(d.get("id")) == source["bad"] for d in dangling), dangling


def _inherit(source: dict, tmp_path: pathlib.Path, name: str) -> tuple[dict, pathlib.Path]:
    target = tmp_path / name
    return INH.inherit_workspace(source["root"], target), target


def test_positive_control_only_signed_proofs_and_cross_check_are_inherited(
        source: dict, tmp_path: pathlib.Path) -> None:
    """正控：signed proof / cross_check 保留，defective / unsigned / voided 丢弃。"""
    got, target = _inherit(source, tmp_path, "positive")
    _positive_invariants(got, source, target)


def test_formal_proof_uses_verifier_output_not_a_v_sign(tmp_path: pathlib.Path) -> None:
    """formal 那一支按 `verifier_output` 非空收；缺它才拒（不要求 V 签）。"""
    rows = [
        {"experiment_id": "000000", "method": "formal", "evidence_kind": "proof",
         "status": "active", "verifier_output": "Lean: no goals"},
        {"experiment_id": "000001", "method": "formal", "evidence_kind": "proof",
         "status": "active", "verifier_output": "   "},
    ]
    tri = F.experiment_triage(tmp_path, rows, statements=())
    assert tri["kept"] == ["000000"], tri
    assert tri["by_reason"]["inherit_proof_formal"] == 1
    assert tri["by_reason"]["reject_proof_no_verifier_output"] == 1
    assert [r["experiment_id"] for r in tri["rejected"]] == ["000001"]


def test_negative_removing_the_filter_brings_back_owed_to_v_and_fail(
        source: dict, tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """负控 N1：摘掉实验筛（旧行为）⇒ 目标重新出现 owed_to_v 与 load_bearing fail。"""

    def _keep_all(root, rows, *, statements=(), backing_reader=None):
        rows = list(rows)
        ids = [str(r.get("experiment_id") or "") for r in rows]
        return {"checked": True, "problems": [], "scanned": len(rows),
                "kept": ids, "kept_rows": {str(r.get("experiment_id") or ""): r
                                           for r in rows},
                "rejected": [], "by_reason": {}, "unknown": [], "states": {},
                "formal": 0, "dangling_exp_refs": [],
                "invariant": {"kept": len(ids), "rejected": 0, "scanned": len(rows),
                              "ok": True}}

    monkeypatch.setattr(F, "experiment_triage", _keep_all)
    got, target = _inherit(source, tmp_path, "no-filter")
    store = Store(target)
    reading = NP.suspect_self_signed(store.rows("experiments"), root=target,
                                     statements=store.rows("statements"))
    assert reading["total"] == 2, reading["states"]
    assert reading["account"]["owed_to_v"] == 2, reading["account"]
    assert reading["account"]["retired"] == 0, reading["account"]
    rep = CL.check_closing(Store(target), checks=("load_bearing",),
                           project_dir="", report_path="")
    assert rep.status["load_bearing"] == "fail", rep.to_dict()
    with pytest.raises(AssertionError):
        _positive_invariants(got, source, target)


def test_negative_self_reported_signed_by_is_not_a_credential(
        source: dict, tmp_path: pathlib.Path,
        monkeypatch: pytest.MonkeyPatch) -> None:
    """负控 N2：把行上自述 `signed_by="V"` 当凭据 ⇒ bad / uns 也被收 ⇒ 正控红。"""
    dest = _copy_workspace(source, tmp_path, "self-report-src")
    st = Store(dest)
    with st.tx("experiments", actor="test") as tx:
        for row in st.rows("experiments"):
            if row.get("evidence_kind") != "proof":
                continue
            obs = dict(row.get("observations") or {})
            sig = dict(obs.get("e_signature") or {})
            sig["signed_by"] = "V"
            obs["e_signature"] = sig
            tx.upsert("experiments", dict(row, observations=obs))

    def _fake(row, *, root=None, statements=(), statement_id=""):
        state = ("signed" if NP.signature_of(row).get("signed_by") == "V"
                 else "unsigned")
        return _backing_payload(row, state)

    monkeypatch.setattr(NP, "exhaustion_backing", _fake)
    got, target = _inherit(dict(source, root=dest), tmp_path, "self-report")
    exp_map = (got.get("plan") or {}).get("by_table", {}).get("experiments") or {}
    assert source["bad"] in exp_map and source["uns"] in exp_map
    with pytest.raises(AssertionError):
        _positive_invariants(got, source, target)


def test_negative_report_file_existing_is_not_a_credential(
        source: dict, tmp_path: pathlib.Path,
        monkeypatch: pytest.MonkeyPatch) -> None:
    """负控 N3：把「报告文件存在」当签 ⇒ bad / uns 都有报告 ⇒ 全收 ⇒ 正控红。"""

    def _fake(row, *, root=None, statements=(), statement_id=""):
        facts = ER.report_facts(row)
        rel = str(facts.get("path") or "")
        exists = bool(rel and root and (pathlib.Path(root) / rel).is_file())
        return _backing_payload(row, "signed" if exists else "unsigned")

    monkeypatch.setattr(NP, "exhaustion_backing", _fake)
    got, target = _inherit(source, tmp_path, "report-exists")
    exp_map = (got.get("plan") or {}).get("by_table", {}).get("experiments") or {}
    assert source["bad"] in exp_map and source["uns"] in exp_map
    with pytest.raises(AssertionError):
        _positive_invariants(got, source, target)


def test_negative_status_not_voided_is_not_a_credential(
        source: dict, tmp_path: pathlib.Path,
        monkeypatch: pytest.MonkeyPatch) -> None:
    """负控 N4：把「status != voided」当签 ⇒ 活着的 bad / uns 仍收 ⇒ 正控红。"""

    def _fake(row, *, root=None, statements=(), statement_id=""):
        state = ("signed" if str(row.get("status") or "") != "voided"
                 else "unsigned")
        return _backing_payload(row, state)

    monkeypatch.setattr(NP, "exhaustion_backing", _fake)
    got, target = _inherit(source, tmp_path, "status-active")
    exp_map = (got.get("plan") or {}).get("by_table", {}).get("experiments") or {}
    assert source["bad"] in exp_map and source["uns"] in exp_map
    with pytest.raises(AssertionError):
        _positive_invariants(got, source, target)


def test_negative_evidence_kind_cut_drops_cross_check(
        source: dict, tmp_path: pathlib.Path,
        monkeypatch: pytest.MonkeyPatch) -> None:
    """负控 N5：按 evidence_kind 一刀切（只留 proof，连 cross_check 也丢）⇒ 正控红。"""
    real = F.experiment_triage

    def _proof_only(root, rows, *, statements=(), backing_reader=None):
        got = real(root, rows, statements=statements, backing_reader=backing_reader)
        by_id = {str(r.get("experiment_id") or ""): r for r in rows}
        kept = [eid for eid in (got.get("kept") or [])
                if str((by_id.get(eid) or {}).get("evidence_kind") or "") == "proof"]
        out = dict(got)
        out["kept"] = kept
        out["invariant"] = {"kept": len(kept), "rejected": len(got.get("rejected") or []),
                            "scanned": got.get("scanned"), "ok": True}
        return out

    monkeypatch.setattr(F, "experiment_triage", _proof_only)
    got, target = _inherit(source, tmp_path, "proof-only")
    exp_map = (got.get("plan") or {}).get("by_table", {}).get("experiments") or {}
    assert source["cross"] not in exp_map
    assert source["ok"] in exp_map
    with pytest.raises(AssertionError):
        _positive_invariants(got, source, target)


def test_anti_vacuum_stub_always_signed_makes_negative_green(
        source: dict, tmp_path: pathlib.Path,
        monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空 V1：打桩恒 signed ⇒ bad / uns 通过筛选 ⇒ 正控红。"""

    def _fake(row, *, root=None, statements=(), statement_id=""):
        return _backing_payload(row, "signed")

    monkeypatch.setattr(NP, "exhaustion_backing", _fake)
    got, target = _inherit(source, tmp_path, "always-signed")
    exp_map = (got.get("plan") or {}).get("by_table", {}).get("experiments") or {}
    assert source["bad"] in exp_map and source["uns"] in exp_map
    with pytest.raises(AssertionError):
        _positive_invariants(got, source, target)


def test_anti_vacuum_stub_always_unsigned_drops_signed(
        source: dict, tmp_path: pathlib.Path,
        monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空 V2：打桩恒 unsigned ⇒ signed 也丢 ⇒ 正控红（不是"全部拒绝也绿"）。"""

    def _fake(row, *, root=None, statements=(), statement_id=""):
        return _backing_payload(row, "unsigned")

    monkeypatch.setattr(NP, "exhaustion_backing", _fake)
    got, target = _inherit(source, tmp_path, "always-unsigned")
    exp_map = (got.get("plan") or {}).get("by_table", {}).get("experiments") or {}
    assert source["ok"] not in exp_map and source["unref"] not in exp_map
    with pytest.raises(AssertionError):
        _positive_invariants(got, source, target)


def test_anti_vacuum_changing_report_bytes_makes_it_stale(
        source: dict, tmp_path: pathlib.Path) -> None:
    """反真空 V3：改报告字节 ⇒ stale 拒（签的是旧版）；改回 ⇒ signed 又能继承。"""
    dest = _copy_workspace(source, tmp_path, "stale-src")
    st = Store(dest)
    ok_row = next(r for r in st.rows("experiments")
                  if r["experiment_id"] == source["ok"])
    report_rel = str(ER.report_facts(ok_row).get("path") or "")
    assert report_rel, ok_row
    report = dest / report_rel
    original = report.read_bytes()
    report.write_bytes(original + b"\n")
    tri = F.experiment_triage(dest, st.rows("experiments"),
                              statements=st.rows("statements"))
    assert tri["states"]["stale"] == 1, tri["states"]
    assert any(r["experiment_id"] == source["ok"]
               and r["reason"] == F.REJECT_PROOF_STALE for r in tri["rejected"]), tri
    assert source["ok"] not in tri["kept"]
    report.write_bytes(original)
    tri2 = F.experiment_triage(dest, st.rows("experiments"),
                               statements=st.rows("statements"))
    assert source["ok"] in tri2["kept"]
    assert tri2["states"]["signed"] == 2, tri2["states"]
