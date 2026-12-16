# -*- coding: utf-8 -*-
"""判据：role-b-registration 审计 8 条修复（task-6）。

每条都是「改前红、改后绿」的双侧判据：正控守住既有合法路径，负控守住这次收掉的
误判；有打桩面的条目另带反真空（把判据本体摘掉，负控必须变红）。
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import types

import pytest

from agentflow import evidencebits as EB
from agentflow import exhaustionreport as ER
from agentflow import numericproof as NP
from agentflow import v_sign_flip as VSF
from agentflow import verifications as VR
from agentflow.agent_b import AgentB
from agentflow.agent_b.register_statement import _bits_after_canonical_write
from agentflow.agent_v.core import AgentV
from agentflow.secretary import Secretary
from agentflow.store import Store
from conftest import seed_statement_row

CLEAN = {"checked": True, "axis": "clean", "decision": "没问题", "reason": "夹具：clean"}
FULL = "设 f 在 [0,1] 上连续；则 f 在该区间上一致连续。"
PROOF = "1. 取 δ=ε：对任意 x,y∈[0,1]，|x-y|<δ ⇒ |f(x)-f(y)|<ε。\n2. 按定义即一致连续。"
P1 = "证明一：一行一小步。\n末行。"
P2 = "证明二：完全不同的证法。\n末行。"


def _store(base: pathlib.Path) -> Store:
    st = Store(base / "ws")
    st.init()
    return st


def _ledger_row(sid: str, *, vid: str = "v-000001", no: int = 1,
                text: str = PROOF, verdict: str = "成立",
                judge: dict | None = None, **extra) -> dict:
    row = {"verification_id": vid, "statement_id": sid, "stmt_id": sid,
           "proof_no": no, "verdict": verdict, "why": "夹具",
           "proof_sha256": VR.text_sha(text),
           "at": "2026-12-16T00:00:00+08:00", "findings": [],
           "unresolved_errors": 0, "citation_checks": []}
    if judge is not None:
        row["secretary_judge"] = judge
    row.update(extra)
    return row


def _write_ledger(root: str | pathlib.Path, sid: str, rows: list[dict]) -> None:
    path = pathlib.Path(str(root)) / VR.VERIFICATIONS_DIR / f"{sid}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
                    encoding="utf-8")


def _pending(root: str | pathlib.Path, text: str = PROOF, *, judge: dict | None = None,
             object_sha256: str = "", object_path: str = "", **extra) -> dict:
    return VR.record_pending_sign(
        root, proof_text=text, verdict={"verdict": "成立", "findings": []},
        object_sha256=object_sha256, object_path=object_path,
        secretary_judge=(CLEAN if judge is None else judge),
        manuscript="", legacy_inline=True, **extra)


# ------------------------------------------------------------------ 1 signable
def test_third_party_problems_requires_a_signable_ledger_row(tmp_path, monkeypatch):
    st = _store(tmp_path)
    row = seed_statement_row(st, proof_text=PROOF, statement_full=FULL,
                             kind="conjecture", label="探针：一致连续")
    sid = str(row["stmt_id"])
    # 无秘书轴的「成立」行：latest_third_party_sign 认到了，但 row_signable=False。
    _write_ledger(st.root, sid, [_ledger_row(sid)])
    assert NP.latest_third_party_sign(st.root, proof_text=PROOF,
                                      statement_id=sid)["signable"] is False
    probs = NP.third_party_problems(PROOF, root=str(st.root), statement_id=sid)
    assert probs and ("签不住" in probs[0] or "未解决的 error" in probs[0]), probs

    # 正控：同一行补上秘书 clean 轴 ⇒ 放行。
    _write_ledger(st.root, sid, [_ledger_row(sid, judge=CLEAN)])
    assert NP.third_party_problems(PROOF, root=str(st.root), statement_id=sid) == []

    # 反真空：把门面读出来的那一签改写成「signable 恒真」⇒ 无秘书轴的行又会被放行。
    # 为什么打 `latest_third_party_sign` 的 `signable` 而不是 `VR.row_signable`：
    # `row_signable` 在十几个 v_* 模块里是裸名直读（门面打桩到不了那里，
    # `test_v_facade_patch_reaches_every_read_point` 会红）；这一条测的是
    # `third_party_problems` 对 `signable` 那一格的反应。
    _orig_latest = NP.latest_third_party_sign

    def _all_signable(*args, **kwargs):
        reading = dict(_orig_latest(*args, **kwargs))
        reading["signable"] = True
        return reading

    _write_ledger(st.root, sid, [_ledger_row(sid)])
    monkeypatch.setattr(NP, "latest_third_party_sign", _all_signable)
    assert NP.third_party_problems(PROOF, root=str(st.root), statement_id=sid) == []


# ------------------------------------------------------------------ 2 K6
def _k6_case(base: pathlib.Path):
    st = _store(base)
    root = pathlib.Path(st.root)
    rel = "manuscripts/F/f-proof-000001.md"
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "# F 的证明手稿：夹具\n\n## 命题\n\n" + FULL +
        "\n\n## 证明\n\n" + PROOF + "\n\n## 依赖\n\n（空表）\n", encoding="utf-8")
    rows = [_pending(root, object_path=rel, review_call="call-k6", review_pass=n)
            for n in (1, 2, 3)]
    sha = VR.text_sha(PROOF)
    key = str(rows[0].get("object_sha256") or rows[0].get("proof_sha256") or "")
    ledger = f"verifications/pending/{key}.jsonl#{rows[-1]['verification_id']}"
    passes = [{"verification_id": r["verification_id"], "at": r["at"],
               "proof_sha256": r["proof_sha256"]} for r in rows]
    agent = AgentV(st, secretary=types.SimpleNamespace(actor_label=""))
    return st, root, rel, path, sha, ledger, passes, agent


def test_k6_unreadable_manuscript_is_not_treated_as_unchanged(tmp_path, monkeypatch):
    st, root, rel, path, sha, ledger, passes, agent = _k6_case(tmp_path)
    path.unlink()
    block: dict = {}
    got_block, issued, _landed = agent._issue_and_land_unregistered(
        rel=rel, sha=sha, streak=3, need=3, passes=passes,
        at="2026-12-16T00:00:00+08:00", block_write=block, ledger=ledger)
    sign_path = root / "out" / "vsigns" / f"{sha}.json"
    assert got_block.get("code") == VR.PROOF_CHANGED_SINCE_DISPATCH, got_block
    assert issued == {} and not sign_path.is_file()

    # 正控：同稿在盘上、未变 ⇒ 仍可签。
    path.write_text(
        "# F 的证明手稿：夹具\n\n## 命题\n\n" + FULL +
        "\n\n## 证明\n\n" + PROOF + "\n\n## 依赖\n\n（空表）\n", encoding="utf-8")
    block2: dict = {}
    _gb2, issued2, _l2 = agent._issue_and_land_unregistered(
        rel=rel, sha=sha, streak=3, need=3, passes=passes,
        at="2026-12-16T00:00:00+08:00", block_write=block2, ledger=ledger)
    assert issued2.get("written") is True, issued2
    assert sign_path.is_file()

    # 反真空：把新鲜度判定打桩成恒「同版」⇒ 稿缺失时又会发签。
    sign_path.unlink()
    path.unlink()
    monkeypatch.setattr(VSF, "_proof_freshness_problem", lambda *a, **k: {})
    block3: dict = {}
    _gb3, issued3, _l3 = agent._issue_and_land_unregistered(
        rel=rel, sha=sha, streak=3, need=3, passes=passes,
        at="2026-12-16T00:00:00+08:00", block_write=block3, ledger=ledger)
    assert issued3.get("written") is True, issued3
    assert sign_path.is_file()


# ------------------------------------------------------------------ 3 secretary kind
def _kind_body(bits: dict) -> dict:
    return {"kind": "theorem", "evidence_kind": "proof_review",
            "proof_text": PROOF, "statement_full": FULL,
            "source_lit_id": "", "origin": "own_result", "bits": bits}


def _claim_pending(root: str, sid: str, text: str = PROOF) -> None:
    path = VR.pending_ledger_path(root, VR.text_sha(text))
    rows, problems = VR.JF.read_jsonl(path)
    assert problems == []
    for row in rows:
        row["statement_id"] = sid
        row["stmt_id"] = sid
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                    encoding="utf-8")


def test_secretary_kind_upgrade_does_not_accept_unclaimed_pending(tmp_path):
    st = _store(tmp_path)
    bits = EB.bits_of(origin="own_result", source_lit_id="", quote_verified=False,
                      proof=True, proof_process=PROOF)
    row = seed_statement_row(st, proof_text=PROOF, statement_full=FULL,
                             kind="conjecture", label="探针：一致连续",
                             origin="own_result", bits=bits, quote_verified=False,
                             quote_reason="夹具")
    sid = str(row["stmt_id"])
    for n in (1, 2, 3):
        _pending(st.root, review_call="call-u", review_pass=n)
    sec = Secretary("B", root=st.root, store=st)
    body = _kind_body(bits)
    got = sec._upgrade_evidence_kind(row, body)
    assert got.get("upgraded") is False, got
    # 正控：认领给本条命题（三票 clean）之后，同一笔才允许升。
    _claim_pending(st.root, sid)
    claimed = sec._upgrade_evidence_kind(row, body)
    assert claimed.get("upgraded") is True, claimed
    assert (claimed.get("row") or {}).get("kind") == "theorem", claimed


# ------------------------------------------------------------------ 4 _v_signature_for
def test_v_signature_for_pending_needs_server_judge_and_errors(tmp_path, monkeypatch):
    st = _store(tmp_path)
    row = seed_statement_row(st, proof_text=PROOF, statement_full=FULL,
                             kind="conjecture", label="探针：一致连续")
    sid = str(row["stmt_id"])
    b = AgentB(st, extractor=None, extract_text=None)
    VR.record_pending_sign(
        st.root, proof_text=PROOF,
        verdict={"verdict": "成立", "findings": []},
        secretary_judge=None, manuscript="", legacy_inline=True)  # 没有秘书轴 ⇒ 未判成
    got = b._v_signature_for(statement_full=FULL, proof_text=PROOF)
    assert got.get("signed") is False and got.get("state") != "signed", got

    # 反真空：唯一读口被打桩成 signed ⇒ 提前闸照旧要放行（证明判据从这里走）。
    with monkeypatch.context() as patch:
        patch.setattr(VR, "proof_review_gap",
                      lambda *a, **k: {"checked": True, "ok": True,
                                       "state": "signed", "ledger": "打桩",
                                       "verification_id": "u-打桩"})
        forced = b._v_signature_for(statement_full=FULL, proof_text=PROOF)
        assert forced.get("signed") is True, forced

    # 正控（另起工作区）：有 clean 秘书轴的 pending 仍可放行。
    st2 = _store(tmp_path / "clean")
    seed_statement_row(st2, proof_text=PROOF, statement_full=FULL,
                       kind="conjecture", label="探针：一致连续")
    _pending(st2.root, judge=CLEAN)
    b2 = AgentB(st2, extractor=None, extract_text=None)
    good = b2._v_signature_for(statement_full=FULL, proof_text=PROOF)
    assert good.get("signed") is True, good
    # 另一条工作区用带 error 的行做负控（避免与上一条正控互相覆盖）。
    st3 = _store(tmp_path / "errors")
    seed_statement_row(st3, proof_text=PROOF, statement_full=FULL,
                       kind="conjecture", label="探针：一致连续")
    VR.record_pending_sign(
        st3.root, proof_text=PROOF,
        verdict={"verdict": "成立",
                 "findings": [{"level": "error", "step": 1, "kind": "缝",
                               "detail": "这一步没有依据"}]},
        secretary_judge=CLEAN, manuscript="", legacy_inline=True)
    b3 = AgentB(st3, extractor=None, extract_text=None)
    bad = b3._v_signature_for(statement_full=FULL, proof_text=PROOF)
    assert bad.get("signed") is False, bad


# ------------------------------------------------------------------ 5 latest sign by proof
def test_latest_third_party_sign_is_scoped_to_the_proof_being_queried(tmp_path):
    st = _store(tmp_path)
    sid = "000001"
    _write_ledger(st.root, sid, [
        _ledger_row(sid, vid="v-000001", no=1, text=P1, judge=CLEAN),
        _ledger_row(sid, vid="v-000002", no=2, text=P2, judge=CLEAN),
    ])
    sig = NP.latest_third_party_sign(st.root, proof_text=P1, statement_id=sid)
    assert sig["found"] is True and sig["row"].get("proof_no") == 1, sig
    assert NP.third_party_problems(P1, root=str(st.root), statement_id=sid) == []

    # 负控：同一份 P1 后判「有毛病」仍必须压过早先的成立（同 sha 的后行生效）。
    _write_ledger(st.root, sid, [
        _ledger_row(sid, vid="v-000001", no=1, text=P1, judge=CLEAN),
        _ledger_row(sid, vid="v-000002", no=2, text=P2, judge=CLEAN),
        _ledger_row(sid, vid="v-000003", no=1, text=P1, verdict="有毛病",
                    judge={"checked": True, "axis": "fault", "decision": "有毛病",
                           "reason": "夹具"}),
    ])
    probs = NP.third_party_problems(P1, root=str(st.root), statement_id=sid)
    assert probs and "有毛病" in probs[0], probs


# ------------------------------------------------------------------ 6 exhaustion V backing
def _exhaustion_experiment(root: pathlib.Path, *, report: bool) -> dict:
    script = "code/enum_probe.py"
    enum = "逐个枚举 n<=40 的偶数并检查 n^2+2 mod 3，覆盖全部，没有遗漏。"
    obs = {
        "enumeration": enum, "design": "design",
        "e_signature": {"signed_by": "", "proof_authors": ["E"],
                        "proof_reason": "exhaustion",
                        "proof_text": enum, "enumeration": enum},
    }
    exp = {"experiment_id": "000001", "claim": FULL, "claim_key": "probe",
           "method": "numeric", "evidence_kind": "proof", "result": "supports",
           "code_path": script, "code_hash": "0" * 64, "params": {},
           "observations": obs, "artifact_paths": [],
           "search_bound": {"exhaustive": True}}
    if report:
        report_rel = f"out/experiments/000001/{ER.REPORT_NAME}"
        text = ER.compose_report(
            experiment_id="000001", claim=FULL, claim_key="probe",
            script_path=script, design="design", enumeration=enum,
            search_space={"n": 40}, environment="python", result="supports",
            evidence_kind="proof")
        target = root / report_rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        data = target.read_bytes()
        obs[ER.REPORT_KEY] = {"path": report_rel, "sha256": hashlib.sha256(data).hexdigest(),
                              "bytes": len(data)}
    return exp


class _ExpStore:
    def __init__(self, root: pathlib.Path, exp: dict) -> None:
        self.root = str(root)
        self._exp = exp

    def rows(self, table: str):
        if table == "experiments":
            return [self._exp]
        return []


def test_exhaustion_exemption_requires_an_actual_v_sign(tmp_path):
    root = tmp_path / "k6-exp"
    root.mkdir()
    exp = _exhaustion_experiment(root, report=True)
    b = AgentB(_ExpStore(root, exp), extractor=None, extract_text=None)
    enum = exp["observations"]["enumeration"]
    assert NP.find_signed_exhaustion_for_column([exp], enum) is not None
    # 结构上是 E 的穷举行，但 V 的台账没有任何签 ⇒ 不能当「V 已签」。
    assert b._e_signed_exhaustion(enum) is None
    gate = b._self_authored_gate(origin="own_result", kind="theorem", lit_id="",
                                 statement_full=FULL, proof_text=enum)
    assert gate.get("needs_v") is True and gate.get("refused"), gate
    assert (gate.get("reading") or {}).get("signed") is False, gate

    # 正控：V 对那份报告落了 clean pending 签 ⇒ 真签读口 backed=True，例外放行。
    report = exp["observations"][ER.REPORT_KEY]
    VR.record_pending_sign(
        root, proof_text=enum, verdict={"verdict": "成立", "findings": []},
        object_sha256=report["sha256"], object_path=report["path"],
        secretary_judge=CLEAN, manuscript="", legacy_inline=True)
    assert NP.exhaustion_backing(exp, root=str(root), statements=())[
        "backed"] is True
    assert b._e_signed_exhaustion(enum) is not None
    good = b._self_authored_gate(origin="own_result", kind="theorem", lit_id="",
                                 statement_full=FULL, proof_text=enum)
    assert good.get("needs_v") is False and (good.get("reading") or {}).get(
        "signed") is True, good


# ------------------------------------------------------------------ 7 reviewed_source
def test_canonical_replacement_carries_reviewed_source(tmp_path):
    old = EB.bits_of(origin="external_lit", source_lit_id="000001",
                     quote_verified=True, proof=True, proof_process=PROOF)
    old["reviewed"] = True
    old["evidence"]["reviewed_source"] = EB.REVIEWED_SOURCE_CITATION
    old = EB.normalize_raw(old, origin="external_lit", kind="theorem")
    fresh = EB.bits_of(origin="external_lit", source_lit_id="000001",
                       quote_verified=True, proof=True, proof_process=PROOF,
                       reviewed=True, kind="theorem")
    fresh = EB.normalize_raw(fresh, origin="external_lit", kind="theorem")
    row = {"origin": "external_lit", "kind": "theorem", "proof_text": PROOF,
           "bits": old}
    got = _bits_after_canonical_write(row, fresh)
    assert got["evidence"].get("reviewed_source") == EB.REVIEWED_SOURCE_V

    # 负控：没有带 reviewed_source 的 fresh 不许把旧 citation 抹成别的。
    fresh_no_src = EB.normalize_raw(
        {**fresh, "evidence": {k: v for k, v in fresh["evidence"].items()
                               if k != "reviewed_source"}},
        origin="external_lit", kind="theorem")
    kept = _bits_after_canonical_write(row, fresh_no_src)
    assert kept["evidence"].get("reviewed_source") == EB.REVIEWED_SOURCE_CITATION


# ------------------------------------------------------------------ 8 exact #pN already
def test_append_proof_entries_treats_whitespace_only_change_as_a_change(tmp_path):
    st = _store(tmp_path)
    b = AgentB(st, extractor=None, extract_text=None)
    bits = EB.bits_of(origin="own_result", source_lit_id="", quote_verified=False,
                      proof=True, proof_process="1. a")
    row = {"stmt_id": "000001", "proofs": [{"proof_no": 2, "text": "1. a"}],
           "bits": bits}
    out = {"attached": [], "already": [], "replaced": [], "canonical_history": [],
           "optimized": [], "optimized_blocked": ""}
    got = b._append_proof_entries(
        row, out, [{"proof_no": 2, "text": "1. a\n"}], {1: "canon", 2: "1. a"},
        bits=bits, replace_existing=False)
    assert got["refused"] == "proof_no_taken", got
    assert out["already"] == [], out

    # 正控：逐字相同的重交仍是 already，不是改写。
    out2 = {"attached": [], "already": [], "replaced": [], "canonical_history": [],
            "optimized": [], "optimized_blocked": ""}
    got2 = b._append_proof_entries(
        row, out2, [{"proof_no": 2, "text": "1. a"}], {1: "canon", 2: "1. a"},
        bits=bits, replace_existing=False)
    assert got2["refused"] == "", got2
    assert out2["already"] == [2], out2
