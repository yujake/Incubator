# -*- coding: utf-8 -*-
"""判据（2026-12-23，真机 triangle 的 stmt:000001）：`no_longer_needed` 不能丢掉
已有有效 V 签证明的命题。

现场：000001 有两条 V 签过「成立」的证明路径（v-000013/14/15；`reviewed_by_proof[3]/[4]`
为真），却被按 `no_longer_needed` 放弃；随后 `b-register@000006@…` / `b-register@000007@…`
被 `[不再需要] withdrawn=stmt:000001,…` 作废（closing 记 `voided_after_sign` 两条
交付风险）。挡板只限 `no_longer_needed`：`math_error` / 证伪通道 / 其他档不受影响；
签的读数没查成 ⇒ fail-closed（没查成不是"没有签"）。

没有有效 V 签证明的命题类，`no_longer_needed` 也不再只凭非空 `abandon_basis` 放行：
它要过独立于主人的语义必要性判定（`abandonnecessity` /
`Secretary.judge_abandon_necessity`）。本文件只守 signed-proof 挡板；必要性闸的
正负控在 `test_no_longer_needed_requires_independent_necessity.py`。
"""
from __future__ import annotations

import hashlib
import json
import pathlib

from agentflow import depsection as DS
from agentflow import evidencebits as EB
from agentflow import proofregistry as PR
from agentflow import schema as S
from agentflow import secretary as SEC
from agentflow import statementabandon as SA
from agentflow import verifications as VR
from agentflow import vsigns as VS
from agentflow.store import Store

from conftest import seed_statement_row

FULL = "设 f 在 [0,1] 上连续；则 f 在该区间上一致连续。"
PROOF = ("1. 取 δ=ε：对任意 x,y∈[0,1]，|x-y|<δ ⇒ |f(x)-f(y)|<ε。\n"
         "2. 第 1 步的 δ 只依赖 ε ⇒ 按定义即一致连续。")
MANUSCRIPT = ("# F 的证明手稿：一致连续\n\n## 命题\n\n" + FULL
              + "\n\n## 证明\n\n" + PROOF + "\n\n" + DS.render_dependency_section([]))
REL = "manuscripts/F/f-proof-000001.md"
SID = "000001"
CLEAN = {"checked": True, "axis": "clean", "decision": "没问题", "reason": "夹具：clean"}


def _signed_ws(tmp_path: pathlib.Path, *, signed: bool = True) -> Store:
    """一条 active 命题：proof_text=PROOF 且（signed=True 时）有可复算的 V 签。"""
    st = Store(tmp_path / "ws")
    st.init()
    root = pathlib.Path(st.root)
    path = root / REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(MANUSCRIPT, encoding="utf-8", newline="\n")
    sha = PR.proof_sha(PROOF)
    bits = EB.bits_of(proof=True, proof_process=PROOF, kind="conjecture")
    if signed:
        bits = EB.bits_of(
            proof=True, proof_process=PROOF, kind="conjecture", reviewed=True,
            reviewed_by={"verifier": "V", "verification_id": "v-000001",
                         "verdict": "成立",
                         "evidence": "verifications/000001.jsonl#v-000001",
                         "proof_no": 1, "proof_sha256": sha})
        raw = path.read_text(encoding="utf-8")
        obj_sha = hashlib.sha256(raw.encode("utf-8")).hexdigest()
        made = []
        for i in range(int(VR.SIGN_STREAK_NEED)):
            made.append(VR.record_pending_sign(
                str(root), proof_text=PROOF,
                verdict={"verdict": "成立", "findings": [], "why": "夹具"},
                verifier="agent-V", object_sha256=obj_sha, object_path=REL,
                manuscript=REL, secretary_judge=CLEAN,
                review_call="call-1", review_pass=i + 1,
                at=f"2026-12-23T00:0{i + 1}:00+08:00"))
        passes = [{"verification_id": str(one.get("verification_id")),
                   "at": str(one.get("at") or ""), "proof_sha256": sha,
                   "verdict": "成立", "axis": "clean", "review_call": "call-1",
                   "review_pass": i + 1, "object_path": REL,
                   "object_sha256": obj_sha}
                  for i, one in enumerate(made)]
        issued = VS.issue(str(root), artifact_sha=sha,
                          streak=int(VR.SIGN_STREAK_NEED), need=int(VR.SIGN_STREAK_NEED),
                          artifact_path=REL,
                          ledger=(f"verifications/pending/{sha}.jsonl#"
                                  f"{made[-1]['verification_id']}"),
                          statement_id="", proof_no=1, passes=passes, by="")
        assert issued.get("written") is True or issued.get("idempotent") is True, issued
        bits["evidence"]["reviewed_by_proof"] = {"1": True}
        bits["evidence"]["reviewed_sha_by_proof"] = {"1": sha}
    bits = EB.normalize_raw(bits, origin="own_result", kind="conjecture")
    seed_statement_row(
        st, stmt_id=SID, kind="conjecture", statement_full=FULL,
        statement_text="e-atlas", label="e-atlas", proof_text=PROOF,
        manuscript_id="000001", manuscripts={"1": REL}, proof_no=1,
        proof_sha256=sha, bits=bits, quote_reason="夹具：自产命题", status="active")
    return st


def _row(st: Store) -> dict:
    return next(dict(r) for r in st.rows("statements") if str(r.get("stmt_id")) == SID)


def _check(st: Store, *, kind: str = "no_longer_needed", **kw) -> dict:
    return SA.check_abandon_reason(
        st, kind=kind, basis=kw.pop("basis", "边角项，对核心成果不再需要"),
        statement_id=SID, statement=_row(st), root=str(st.root), **kw)


def _map_ref(st: Store, sid: str = SID) -> None:
    """现行论文包把这一条当 definition 行 + path_order 引用（MAPPING.json 最小形状）。"""
    pkg = pathlib.Path(st.root) / "out" / "package"
    pkg.mkdir(parents=True, exist_ok=True)
    (pkg / "MAPPING.json").write_text(json.dumps({
        "rows": [{"ledger_id": f"stmt:{sid}", "label": "定义行",
                  "kind": "definition", "proof_no": 1}],
        "path_order": [f"stmt:{sid}"]}, ensure_ascii=False), encoding="utf-8")


# ============================================================ a 挡板
def test_a_no_longer_needed_refuses_a_statement_with_a_valid_signed_proof(tmp_path):
    st = _signed_ws(tmp_path)
    got = _check(st)
    assert got.get("checked") is False, got
    assert got.get("refused") == SA.ABANDON_SIGNED_PROOF_PRESENT, got
    why = str(got.get("why") or "")
    assert "#1" in why and "signed" in why, why
    assert "math_error" in why and "superseded" in why, why
    assert (got.get("detail") or {}).get("signed_proofs", {}).get("signed") is True, got


def test_a2_amend_statement_meta_refuses_and_writes_nothing(tmp_path):
    st = _signed_ws(tmp_path)
    before = _row(st)
    sec = SEC.Secretary("B", root=st.root, store=st)
    got = sec.amend_statement_meta(
        SID, {"status": "abandoned", "abandon_kind": "no_longer_needed",
              "abandon_basis": "边角项，对核心成果不再需要"}, role="B")
    assert got.get("checked") is False, got
    assert got.get("refused") == SA.ABANDON_SIGNED_PROOF_PRESENT, got
    after = _row(st)
    assert after.get("status") == "active", after
    assert after.get("quote_reason") == before.get("quote_reason"), after
    assert "abandoned@" not in str(after.get("quote_reason") or ""), after


def test_b_a_statement_without_any_signed_proof_still_needs_the_necessity_judge(tmp_path):
    """反真空（不误报 signed-proof）：只有未签正文 / 没有证明槽，拒因是必要性未判，
    不是 `abandon_signed_proof_present`；没有判定面时仍按受控拒、一个字节不写。"""
    st = _signed_ws(tmp_path, signed=False)
    got = _check(st)
    assert got.get("checked") is False, got
    assert got.get("refused") == SA.ABANDON_NECESSITY_NOT_JUDGED, got
    assert got.get("refused") != SA.ABANDON_SIGNED_PROOF_PRESENT, got
    assert (got.get("detail") or {}).get("signed_proofs", {}).get("signed") is False, got
    sec = SEC.Secretary("B", root=st.root, store=st)
    wrote = sec.amend_statement_meta(
        SID, {"status": "abandoned", "abandon_kind": "no_longer_needed",
              "abandon_basis": "边角项，对核心成果不再需要"}, role="B")
    assert wrote.get("checked") is False, wrote
    assert wrote.get("refused") == SA.ABANDON_NECESSITY_NOT_JUDGED, wrote
    row = _row(st)
    assert row.get("status") == "active", row


def test_c_other_tiers_are_not_blocked_by_the_signed_proof_guard(tmp_path):
    """只限 no_longer_needed：math_error / difficulty 仍走到自己的闸，不会拿到新拒码。"""
    st = _signed_ws(tmp_path)
    math = _check(st, kind="math_error", defect_ref="")
    assert math.get("refused") == "abandon_defect_ref_required", math
    assert math.get("refused") != SA.ABANDON_SIGNED_PROOF_PRESENT, math
    diff = _check(st, kind="difficulty", difficulty="")
    assert diff.get("refused") == SA.ABANDON_DIFFICULTY_REQUIRED, diff
    assert diff.get("refused") != SA.ABANDON_SIGNED_PROOF_PRESENT, diff


def test_d_unreadable_sign_reading_is_fail_closed(tmp_path, monkeypatch):
    """三态：签的读数没查成 ⇒ 不能把「没查成」当成「没有签」放行 no_longer_needed。"""
    st = _signed_ws(tmp_path)
    monkeypatch.setattr(
        SA, "signed_proofs_of_statement",
        lambda *a, **k: {"checked": False, "signed": False, "proofs": [],
                         "unread": [], "why": "夹具：签的读数没查成"})
    got = _check(st)
    assert got.get("checked") is False, got
    assert got.get("refused") == SA.ABANDON_SIGNED_PROOF_UNREADABLE, got
    assert "没查成" in str(got.get("why") or ""), got


def test_e_reader_names_signed_other_copy_as_a_signed_proof(tmp_path):
    """同正文的另一份稿有签（signed_other_copy）也算"有有效签"：不许借路径不同绕过挡板。"""
    st = _signed_ws(tmp_path)
    with st.tx("statements") as tx:
        row = _row(st)
        row["manuscripts"] = {"1": "manuscripts/F/f-proof-000099.md"}
        tx.upsert("statements", row, note="fixture:other-copy")
    got = SA.signed_proofs_of_statement(st, _row(st), root=str(st.root))
    assert got.get("checked") is True and got.get("signed") is True, got
    assert got["proofs"][0].get("state") == "signed_other_copy", got["proofs"]
    blocked = _check(st)
    assert blocked.get("refused") == SA.ABANDON_SIGNED_PROOF_PRESENT, blocked


# ============================================================ f  mapping 引用挡板（definition lane）
def test_f_mapped_statement_cannot_be_abandoned_even_as_no_longer_needed(tmp_path):
    """仍被 MAPPING / path_order 引用 ⇒ 两种入口都受控拒 `abandon_while_mapped`，一行不动。"""
    st = _signed_ws(tmp_path, signed=False)
    _map_ref(st)
    sec = SEC.Secretary("B", root=st.root, store=st)
    got = sec.amend_statement_meta(
        SID, {"status": "abandoned", "abandon_kind": "no_longer_needed",
              "abandon_basis": "边角项，对核心成果不再需要"}, role="B")
    assert got.get("checked") is False, got
    assert got.get("refused") == "abandon_while_mapped", got
    why = str(got.get("reason") or "")
    assert "MAPPING" in why and "stmt:000001" in why, why
    assert _row(st).get("status") == "active", _row(st)
    # 低层写口同样拦（不只 amend 那一条路）
    low = SA.apply_abandonment(
        st, statement_id=SID, reason="边角", abandon_kind="no_longer_needed",
        abandon_basis="边角项，对核心成果不再需要")
    assert low.get("checked") is False and low.get("refused") == "abandon_while_mapped", low
    assert _row(st).get("status") == "active", _row(st)


def test_f2_math_error_is_not_blocked_by_the_signed_proof_guard_but_mapping_blocks_it(tmp_path):
    """math_error 不走 signed-proof 挡（它有自己的 defect_ref 判据），但 mapping 引用先拦它。"""
    st = _signed_ws(tmp_path, signed=True)
    _map_ref(st)
    got = SA.apply_abandonment(
        st, statement_id=SID, reason="有错", abandon_kind="math_error",
        abandon_basis="第 2 步有错", defect_ref="")
    assert got.get("refused") == "abandon_while_mapped", got
    assert got.get("refused") != SA.ABANDON_SIGNED_PROOF_PRESENT, got
    assert _row(st).get("status") == "active", _row(st)


def test_f3_unreadable_mapping_is_fail_closed(tmp_path):
    """MAPPING 读不出来 ⇒ 不能当成「没有引用」放行；受控拒且不写。"""
    st = _signed_ws(tmp_path, signed=False)
    pkg = pathlib.Path(st.root) / "out" / "package"
    pkg.mkdir(parents=True, exist_ok=True)
    (pkg / "MAPPING.json").write_text("{not json", encoding="utf-8")
    sec = SEC.Secretary("B", root=st.root, store=st)
    got = sec.amend_statement_meta(
        SID, {"status": "abandoned", "abandon_kind": "no_longer_needed",
              "abandon_basis": "边角项，对核心成果不再需要"}, role="B")
    assert got.get("checked") is False, got
    assert got.get("refused") == "mapping_ref_guard_unreadable", got
    assert "没查成" in str(got.get("reason") or ""), got
    assert _row(st).get("status") == "active", _row(st)
