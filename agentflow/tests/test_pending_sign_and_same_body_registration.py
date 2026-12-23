# -*- coding: utf-8 -*-
"""判据（2026-12-23，真机 triangle 的两条 delivery_risk 根因）：

- A（pending 签）：先签后收录那一档，签行还在 `verifications/pending/` 且
  `statement_id` 为空；`proof_text_manuscript_sign_gate` 只在 `list_verifications`
  （只并入已认领的 pending 行）里数 covers ⇒ 读成 0 ⇒ 拒「一次都没有被 V 签过」，
  哪怕 `sign_reading` 已按凭据复算判 `signed`、稿路径与正文 sha 都对上。
- B（同正文已登记）：同一段被签正文可以由另一份稿收进在册行（F 稿
  `f-proof-000007` 的 `e391…` 实际登记在 `000001#p4` 的 B 稿 `b-proof-000094` 上）。
  `obligations.registration_gap` 按稿认不到行就回落到同号 concept，把已签已收读成
  「还没入库」；`vsigns.registered_proof_slot_of_body` 按正文 sha 找唯一登记槽。
- C（写侧保全）：填/换 canonical 时逐条 `reviewed_by_proof` / `reviewed_sha_by_proof`
  只按这一号覆盖，不整表替换（否则会把别的路径的签冲掉）。
- D（认领接线）：`own.register_statement` 的已存在命题支（upgraded / merged /
  duplicate）成功且该槽 reviewed 落盘后，调唯一写口 `vsigns.bind_pending_claim`。

反真空：把 pending 补行摘掉（gate 打桩成旧行为）、把正文 sha 换成另一版、把签名
记到另一份稿、把同 sha 做成两行命中、把登记槽的 reviewed 摘掉 —— 必须分别拒/不认。
"""
from __future__ import annotations

import hashlib
import json
import pathlib

import pytest

from agentflow import closing as CL
from agentflow import depsection as DS
from agentflow import evidencebits as EB
from agentflow import obligations as OBL
from agentflow import proofregistry as PR
from agentflow import secretary as SEC
from agentflow import secretary_evidence as SE
from agentflow import verifications as VR
from agentflow import vsigns as VS
from agentflow.agent_b import AgentB
from agentflow.agent_b.register_statement import _bits_after_canonical_write
from agentflow.store import Store

FULL = "设 f 在 [0,1] 上连续；则 f 在该区间上一致连续。"
PROOF = ("1. 取 δ=ε：对任意 x,y∈[0,1]，|x-y|<δ ⇒ |f(x)-f(y)|<ε。\n"
         "2. 第 1 步的 δ 只依赖 ε、不依赖点 ⇒ 按定义即一致连续。")
PROOF_2 = "1. 按紧性：连续函数在紧集上一致连续。"
MANUSCRIPT = ("# F 的证明手稿：一致连续\n\n- 计划：0000 · 子目标：s1\n\n"
              "## 命题\n\n" + FULL + "\n\n## 证明\n\n" + PROOF + "\n\n"
              + DS.render_dependency_section([]))
REL = "manuscripts/F/f-proof-000001.md"
REL_OTHER = "manuscripts/F/f-proof-000009.md"
SID = "000001"
CLEAN = {"checked": True, "axis": "clean", "decision": "没问题", "reason": "夹具：秘书判 clean"}


def _put(root: pathlib.Path, rel: str, text: str) -> pathlib.Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def _ws(tmp_path: pathlib.Path, *, proof: str = PROOF,
        statement_full: str = FULL, rel: str = REL) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    root = pathlib.Path(st.root)
    _put(root, rel, MANUSCRIPT.replace(PROOF, proof))
    row = {"stmt_id": SID, "origin": "own_result", "kind": "theorem",
           "label": "一致连续", "statement_full": statement_full,
           "statement_text": statement_full, "proof_text": "",
           "manuscripts": {}, "manuscript_id": "",
           "evidence_kind": "heuristic", "status": "active", "quote_verified": None,
           "quote_reason": "夹具：自产命题", "line_range": {"start": 1, "end": 1},
           "created_at": "2026-12-23T00:00:00+08:00", "created_by": "secretary-B",
           "bits": EB.bits_of(proof=False, kind="theorem")}
    with st.tx("statements") as tx:
        tx.upsert("statements", row, note="fixture:pending-gate")
    return st


def _signed_pending(root: pathlib.Path, *, proof: str = PROOF,
                    rel: str = REL, call: str = "call-1") -> str:
    """未认领的 pending 签：三行同 call + 一份可复算的签文件（statement_id=""）。"""
    raw = (root / rel).read_text(encoding="utf-8")
    obj_sha = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    made = []
    for i in range(int(VR.SIGN_STREAK_NEED)):
        made.append(VR.record_pending_sign(
            str(root), proof_text=proof,
            verdict={"verdict": "成立", "findings": [], "why": "夹具"},
            verifier="agent-V", object_sha256=obj_sha, object_path=rel,
            manuscript=rel, secretary_judge=CLEAN,
            review_call=call, review_pass=i + 1,
            at=f"2026-12-23T00:0{i + 1}:00+08:00"))
    sha = PR.proof_sha(proof)
    passes = [{"verification_id": str(one.get("verification_id")),
               "at": str(one.get("at") or ""), "proof_sha256": sha,
               "verdict": "成立", "axis": "clean", "review_call": call,
               "review_pass": i + 1, "object_path": rel,
               "object_sha256": obj_sha}
              for i, one in enumerate(made)]
    issued = VS.issue(str(root), artifact_sha=sha, streak=int(VR.SIGN_STREAK_NEED),
                      need=int(VR.SIGN_STREAK_NEED), artifact_path=rel,
                      ledger=(f"verifications/pending/{sha}.jsonl#"
                              f"{made[-1]['verification_id']}"),
                      statement_id="", proof_no=1, passes=passes, by="")
    assert issued.get("written") is True or issued.get("idempotent") is True, (
        issued.get("code"), issued.get("reason"), issued.get("refused_below_need"))
    return sha


def _pending_rows(st: Store, sha: str) -> list[dict]:
    path = pathlib.Path(st.root) / "verifications" / "pending" / f"{sha}.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()]


# ============================================================ A  pending 签过闸
def test_a_an_unclaimed_pending_sign_opens_the_intake_gate_on_an_existing_statement(
        tmp_path):
    """正控：已存在命题 + 未认领 pending 签（statement_id=""）⇒ gate 收，covering 是那三行。"""
    st = _ws(tmp_path)
    sha = _signed_pending(pathlib.Path(st.root))
    gate = SE.proof_text_manuscript_sign_gate(
        st, proof_text=PROOF, statement_id=SID, proof_no=1,
        origin="own_result", manuscript_path=REL)
    assert gate.get("ok") is True, gate
    assert str(gate.get("refused") or "") == "", gate
    assert str(gate.get("sha256") or "") == sha, gate
    covering = list(gate.get("covering") or [])
    assert [c["verification_id"] for c in covering] == ["u-000001", "u-000002", "u-000003"], covering
    assert all(c.get("pending") is True and c["manuscript"] == REL for c in covering), covering
    # 反真空：pending 签还没落到盘上（只删签文件与 pending 台账，正文原样）⇒ 同一笔拒。
    # 这一格量的是"pending 的签被补进 covers"，不是 gate 恒放行。
    pend = pathlib.Path(st.root) / "verifications" / "pending" / f"{sha}.jsonl"
    pend.unlink()
    sign = pathlib.Path(st.root) / "out" / "vsigns" / f"{sha}.json"
    sign.unlink()
    missed = SE.proof_text_manuscript_sign_gate(
        st, proof_text=PROOF, statement_id=SID, proof_no=1,
        origin="own_result", manuscript_path=REL)
    assert missed.get("ok") is False, missed
    assert missed.get("refused") == SE.PROOF_TEXT_NEEDS_MANUSCRIPT_SIGN, missed


def test_a2_wrong_body_or_wrong_manuscript_path_still_refuses(tmp_path):
    """负控：正文换一版（sha 不符）/ 签记在另一份稿上（signed_other_copy）⇒ 仍拒。"""
    st = _ws(tmp_path)
    _signed_pending(pathlib.Path(st.root))
    wrong_body = SE.proof_text_manuscript_sign_gate(
        st, proof_text=PROOF + "\n3. 改写一行。", statement_id=SID, proof_no=1,
        origin="own_result", manuscript_path=REL)
    assert wrong_body.get("ok") is False, wrong_body
    assert wrong_body.get("refused") == SE.PROOF_TEXT_NEEDS_MANUSCRIPT_SIGN, wrong_body
    # 同一段正文的另一份稿：签的稿路径是 REL，这一笔点 REL_OTHER ⇒ signed_other_copy
    _put(pathlib.Path(st.root), REL_OTHER, MANUSCRIPT)
    other = SE.proof_text_manuscript_sign_gate(
        st, proof_text=PROOF, statement_id=SID, proof_no=1,
        origin="own_result", manuscript_path=REL_OTHER)
    assert other.get("ok") is False, other
    assert str((other.get("sign") or {}).get("state")) == "signed_other_copy", other
    assert other.get("covering") == [], other


def test_a3_ingest_binds_the_pending_rows_to_the_existing_statement(tmp_path):
    """端到端：pending 签 + 已存在命题 ⇒ B.ingest_manuscript 落成后 pending 行被认领。"""
    st = _ws(tmp_path)
    sha = _signed_pending(pathlib.Path(st.root))
    b = AgentB(st, extractor=None, extract_text=None)
    got = b.ingest_manuscript(
        manuscript=REL, target_stmt_id=SID, cells=["proof_text"], mode="apply",
        conflict="append", reason="判据：pending 签收录")
    assert got.get("ok") is True, got
    assert str(got.get("refused") or "") == "", got
    pending_claim = dict(got.get("pending_claim") or {})
    assert pending_claim.get("bound") is True, pending_claim
    assert pending_claim.get("statement_id") == SID, pending_claim
    rows = _pending_rows(st, sha)
    assert [r.get("statement_id") for r in rows] == [SID, SID, SID], rows
    assert [r.get("stmt_id") for r in rows] == [SID, SID, SID], rows
    row = next(dict(r) for r in st.rows("statements") if str(r.get("stmt_id")) == SID)
    assert row.get("proof_text") == PROOF, row
    assert bool((row.get("bits") or {}).get("reviewed")) is True, row.get("bits")


def test_a4_register_statement_on_an_existing_row_binds_the_pending_claim(
        tmp_path, monkeypatch):
    """`own.register_statement` 的已存在命题支：成功且 reviewed 落盘 ⇒ pending_claim.bound。"""
    real = SEC.Secretary.judge

    def _judge(self, kind, context, **kw):
        if kind == "proof_kind":
            return {"checked": True, "decision": "different", "same_path": 0,
                    "reason": "夹具：不同种", "basis": [], "cost": {}}
        if kind == "proposition_duplicate":
            return {"checked": True, "decision": "same",
                    "candidates": [{"stmt_id": SID}],
                    "reason": "夹具：同一条", "seam_source": "fixture"}
        return real(self, kind, context, **kw)

    monkeypatch.setattr(SEC.Secretary, "judge", _judge)
    st = _ws(tmp_path)
    sha = _signed_pending(pathlib.Path(st.root))
    b = AgentB(st, extractor=None, extract_text=None)
    got = b.register_statement(
        statement_full=FULL, proof_manuscript=REL, origin="own_result",
        kind="conjecture", label="一致连续", statement_text=FULL,
        evidence_kind="heuristic", line_range={"label": f"stmt:{SID}"})
    assert got.get("ok") is True, got
    assert got.get("stmt_id") == SID and got.get("new_row") is False, got
    pending_claim = dict(got.get("pending_claim") or {})
    assert pending_claim.get("bound") is True, pending_claim
    assert pending_claim.get("statement_id") == SID, pending_claim
    rows = _pending_rows(st, sha)
    assert [r.get("statement_id") for r in rows] == [SID, SID, SID], rows
    assert (got.get("v_sign") or {}).get("claim", {}).get("bound") is True, got.get("v_sign")


# ============================================================ B  同正文已登记
SHA3 = "3" * 64
SHA4 = "4" * 64
REL7 = "manuscripts/F/f-proof-000007.md"


def _reviewed_by(sha: str, no: int = 1) -> dict:
    """能过 schema 的「真签」凭据形状（reviewed=true 必须带凭据）。"""
    return {"verifier": "V", "verification_id": "v-000001",
            "verdict": "成立", "evidence": "verifications/000001.jsonl#v-000001",
            "proof_no": int(no), "proof_sha256": sha}


def _body_ws(tmp_path: pathlib.Path, *, status: str = "active",
             duplicate_other: bool = False) -> Store:
    """一条在册命题：proofs #3/#4 都有正文且 reviewed；#4 的正文是 SHA4（b-稿收的）。"""
    st = Store(tmp_path / "ws")
    st.init()
    root = pathlib.Path(st.root)
    _put(root, REL7, "# F 的手稿\n\n## 命题\n\n一条命题。\n\n## 证明\n\n" + PROOF_2 + "\n")
    bits = EB.bits_of(proof=True, proof_process=PROOF_2, kind="conjecture",
                      reviewed=True, reviewed_by=_reviewed_by(SHA4, 4))
    bits["evidence"]["reviewed_by_proof"] = {"3": True, "4": True}
    bits["evidence"]["reviewed_sha_by_proof"] = {"3": SHA3, "4": SHA4}
    bits = EB.normalize_raw(bits, origin="own_result", kind="conjecture")
    row = {"stmt_id": SID, "origin": "own_result", "kind": "conjecture",
           "label": "e-atlas", "statement_full": "一条命题。",
           "statement_text": "e-atlas", "proof_text": "",
           "proof_no": 4,
           "manuscripts": {"3": "manuscripts/B/b-proof-000093.md",
                           "4": "manuscripts/B/b-proof-000094.md"},
           "manuscript_id": "000094", "proofs": [
               {"proof_no": 3, "text": "第三号槽正文（SHA3 版）。"},
               {"proof_no": 4, "text": "第四号槽正文（SHA4 版）。"}],
           "proof_sha256": SHA4,
           "evidence_kind": "cross_check", "status": status,
           "quote_verified": None,
           "quote_reason": ("abandoned@2026-12-23T02:21:43+08:00@"
                            '{"abandon_kind":"no_longer_needed","abandon_basis":"旧"}')
           if status == "abandoned" else "夹具：自产",
           "line_range": {"start": 1, "end": 1},
           "created_at": "2026-12-23T00:00:00+08:00",
           "created_by": "secretary-B", "bits": bits}
    rows = [row]
    if duplicate_other:
        other = dict(row, stmt_id="000002", label="另一条", proof_no=1,
                     manuscripts={"1": "manuscripts/B/b-proof-000002.md"},
                     proofs=[{"proof_no": 1, "text": "第四号槽正文（SHA4 版）。"}])
        obits = EB.bits_of(proof=True, proof_process="x", kind="conjecture",
                           reviewed=True, reviewed_by=_reviewed_by(SHA4, 1))
        obits["evidence"]["reviewed_by_proof"] = {"1": True}
        obits["evidence"]["reviewed_sha_by_proof"] = {"1": SHA4}
        other["bits"] = EB.normalize_raw(obits, origin="own_result", kind="conjecture")
        rows.append(other)
    with st.tx("statements") as tx:
        for r in rows:
            tx.upsert("statements", r, note="fixture:same-body")
    return st


def test_b_same_body_registered_slot_satisfies_the_obligation(tmp_path):
    """正控：F 稿路径认不到行 ⇒ 按 sha 找到 000001#p4，body+reviewed 真 ⇒ gap=False。"""
    st = _body_ws(tmp_path)
    slot = VS.registered_proof_slot_of_body(st.root, SHA4, store=st)
    assert slot.get("checked") is True and slot.get("found") is True, slot
    assert (slot.get("statement_id"), slot.get("proof_no")) == (SID, 4), slot

    gap = OBL.registration_gap(store=st, label="000007#p1", proof_sha=SHA4,
                               root=st.root, manuscript=REL7)
    assert gap.get("checked") is True, gap
    assert gap.get("gap") is False, gap
    assert gap.get("abandoned") is False, gap
    assert gap.get("resolved_statement_id") == SID, gap
    assert gap.get("proof_no") == 4, gap
    assert gap.get("body") is True and gap.get("reviewed") is True, gap
    assert gap.get("matched_by") == "same_body_registered", gap
    # 同一条只给 sha（closing 的 reconcile 那一档，未给稿路径）也认到同一槽。
    by_sha = OBL.registration_gap(store=st, label="000007#p1", proof_sha=SHA4,
                                  root=st.root)
    assert by_sha.get("gap") is False and by_sha.get("resolved_statement_id") == SID, by_sha

    # 反真空 ①：把 #4 的 reviewed 摘掉 ⇒ 同一槽不再是"已收"，gap 仍真（不是恒清）。
    with st.tx("statements") as tx:
        row = next(dict(r) for r in st.rows("statements") if r["stmt_id"] == SID)
        row["bits"]["evidence"]["reviewed_by_proof"] = {"3": True, "4": False}
        tx.upsert("statements", row, note="fixture:unreview")
    unreviewed = OBL.registration_gap(store=st, label="000007#p1", proof_sha=SHA4,
                                      root=st.root, manuscript=REL7)
    assert unreviewed.get("gap") is True, unreviewed
    assert unreviewed.get("resolved_statement_id") == SID, unreviewed
    assert unreviewed.get("proof_no") == 4, unreviewed
    assert unreviewed.get("body") is True and unreviewed.get("reviewed") is False, unreviewed


def test_b2_ambiguous_or_unknown_body_never_clears_the_gap(tmp_path):
    """多个登记槽 / 没有登记槽 ⇒ fail-closed（不猜哪一个槽清义务）。"""
    st = _body_ws(tmp_path, duplicate_other=True)
    slot = VS.registered_proof_slot_of_body(st.root, SHA4, store=st)
    assert slot.get("checked") is False and slot.get("found") is False, slot
    assert len(slot.get("candidates") or []) == 2, slot
    gap = OBL.registration_gap(store=st, label="000007#p1", proof_sha=SHA4,
                               root=st.root, manuscript=REL7)
    assert gap.get("checked") is False, gap
    assert gap.get("gap") is None, gap
    assert "没查成" in str(gap.get("reason") or ""), gap

    st2 = _body_ws(tmp_path / "none")
    none_slot = VS.registered_proof_slot_of_body(st2.root, "f" * 64, store=st2)
    assert none_slot.get("checked") is True and none_slot.get("found") is False, none_slot
    gap2 = OBL.registration_gap(store=st2, label="000007#p1", proof_sha="f" * 64,
                                root=st2.root, manuscript=REL7)
    assert gap2.get("gap") is True and gap2.get("resolved_statement_id") == "", gap2


def _closing_item(*, st: Store, row: dict) -> dict:
    out = {k: [] for k in ("open_owed", "sign_without_row", "sign_after_abandon",
                           "voided_after_sign", "voided_while_owed",
                           "completed_while_owed", "stale_open", "settled",
                           "unknown_rows")}
    out["register_items"] = 0
    CL._v_obligation_registration_item(
        out=out, store=st, root=str(st.root), item_id="t-000784",
        key=f"b-register@000007@{SHA4}", label="000007", sha=SHA4,
        state="done", close="expired", owed=False, called_by="V", row=row)
    return out


def test_b3_closing_settles_t000784_when_the_statement_is_active(tmp_path):
    """closing 的桶：000001 active + 同正文 #p4 已 review ⇒ settled（不再 voided_after_sign）。"""
    st = _body_ws(tmp_path, status="active")
    got = _closing_item(st=st, row={})
    assert [e["task_id"] for e in got.get("settled") or []] == ["t-000784"], got
    assert not (got.get("voided_after_sign") or []), got
    assert not (got.get("sign_without_row") or []), got
    # 仍是 abandoned 时（未修复的现场）：归 voided_after_sign 是如实读数，不是 settled。
    stale = _body_ws(tmp_path / "ab", status="abandoned")
    old = _closing_item(st=stale, row={})
    assert not (old.get("settled") or []), old
    assert [e["task_id"] for e in old.get("voided_after_sign") or []] == ["t-000784"], old


# ============================================================ C  canonical 写保全
def test_c_filling_canonical_keeps_the_other_slots_review_records(tmp_path):
    """填/换 canonical 只覆盖这一笔认到的号：别的路径的 reviewed_by_proof 不许被冲掉。"""
    old = EB.bits_of(proof=True, proof_process=PROOF_2, kind="conjecture",
                     reviewed=True, reviewed_by=_reviewed_by(SHA4, 4))
    old["evidence"]["reviewed_by_proof"] = {"3": True, "4": True}
    old["evidence"]["reviewed_sha_by_proof"] = {"3": SHA3, "4": SHA4}
    old = EB.normalize_raw(old, origin="own_result", kind="conjecture")
    fresh = EB.bits_of(proof=True, proof_process=PROOF, kind="conjecture",
                       reviewed=True, reviewed_by=_reviewed_by("1" * 64, 1))
    fresh["evidence"]["reviewed_by_proof"] = {"1": True}
    fresh["evidence"]["reviewed_sha_by_proof"] = {"1": "1" * 64}
    fresh = EB.normalize_raw(fresh, origin="own_result", kind="conjecture")
    row = {"origin": "own_result", "kind": "conjecture",
           "proof_text": PROOF_2, "bits": old}
    got = _bits_after_canonical_write(row, fresh)
    per = EB.reviewed_by_proof(got)
    sha_per = EB.reviewed_sha_by_proof(got)
    assert per.get(1) is True and per.get(3) is True and per.get(4) is True, got
    assert sha_per.get(1) == "1" * 64 and sha_per.get(4) == SHA4, sha_per


# ============================================================ D  写侧交接旁证
def test_d_binding_is_skipped_when_reviewed_is_not_on_the_row(tmp_path, monkeypatch):
    """反真空：reviewed 没落盘时不回写 pending 行（不许白占一份还能用的签）。"""
    st = _ws(tmp_path)
    sha = _signed_pending(pathlib.Path(st.root))
    b = AgentB(st, extractor=None, extract_text=None)
    written = []

    def _fake_bind(root, *, claim, statement_id, manuscript_path=""):
        written.append((statement_id, dict(claim)))
        return {"checked": True, "bound": True, "statement_id": statement_id,
                "ledger": claim.get("ledger"), "bound_files": [], "why": "stub"}

    monkeypatch.setattr(VS, "bind_pending_claim", _fake_bind)
    claim = {"ledger": f"verifications/pending/{sha}.jsonl#u-000003",
             "verification_id": "u-000003", "proof_sha256": sha}
    out: dict = {}
    b._bind_pending_claim_after_existing_write(
        out, stmt_id=SID, v_sign={"claim": claim}, proof_no=1,
        manuscript_path=REL)
    assert written == [], ("reviewed 没落盘却回写了 pending 行", written)
    reading = dict(out.get("pending_claim") or {})
    assert reading.get("bound") is False, reading
    assert "reviewed" in str(reading.get("why") or ""), reading
    assert [r.get("statement_id") for r in _pending_rows(st, sha)] == ["", "", ""]
