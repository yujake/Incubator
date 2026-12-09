# -*- coding: utf-8 -*-
"""V 的「稿上已签」短接要让两件事穿过去（2026-12-09，真机 069 被产品闸挡住）。

## 现场（`temp/paper-fix/REPORT.md` §3.1，逐字读数）

`verifications/000069.jsonl` 只有两行（v-000001 / v-000002，都判「有毛病」），而
`manuscripts/B/b-proof-000026.md` 的稿头签块写着「已签=true；连续=3/3；正文sha=ab82ef…」
（那一版的三票住在 `verifications/pending/ab82ef….jsonl` 的 u-000007/8/9，签文件
`out/vsigns/ab82ef….json` 也指回 pending 那一行）。于是：

- ① `verify_proof(statement_id="000069", …)` 在 `already_signed` 处直接返回
  （`verification_id=""`、`ledger=""`、台账零行）⇒ 编号台账永远拿不到"这一版 3/3"的行；
- ② B 收录被 `statement_scope_fault_unamended` 拒（v-000002 判 `defect_scope=statement`，
  之后没有任何 clean / proof / style 的行撤回它），而 V 侧唯一能写撤回行的入口
  `verify_proof(defect_scope="proof")` 被①挡在前面 ⇒ 不可达。

## 判据（本文件钉 a / b / c / d，每条都是改前红、改后绿）

| # | 造什么 | 期望 |
|---|---|---|
| a | 稿上已签（三票在 pending），而编号台账 0 行覆盖这一版 | 落一行编号台账、`reason != already_signed`、`verification_id` 非空；pending 那几行按号认领；`review_standing` 读 `signed` |
| b | a 之后同一份正文再送一次（编号台账已有覆盖行） | 仍 `already_signed`、不新增台账行、不再问模型（幂等，不许重复记账） |
| c | 已签 + 编号台账有覆盖行 + 台账上最后一次命题层 fault 之后，`defect_scope="proof"` 送审 | 仍落一行撤回归类（`defect_scope=proof`）；闸（B 收录时那个读法，`incoming_scope=""`）不再 block；稿上签块仍是 signed（撤回不是把签降级） |
| d | 反真空：把①的修摘掉（`_claim_signed_for_statement` 恒 None） | a 变红（仍 `already_signed`、编号台账仍 0 行） |

## 这些替身量的是什么

V 的审阅缝（`_ReviewSeam`）交预置回复并计数；秘书的缝（`_Seam`）按 note 回预置 JSON。
它们证明"这条链会不会自己再问一次、行落在哪"，不证明模型的判断质量。零真机模型。
"""
from __future__ import annotations

import json
import pathlib

import pytest

from agentflow import evidencebits as EB
from agentflow import secretary as SEC
from agentflow import verifications as VR
from agentflow import vsigns as VS
from agentflow.agent_b import AgentB
from agentflow.agent_v import AgentV

import test_v_reviews_three_times_before_signing as T3
from test_v_reviews_three_times_before_signing import (
    CLEAN_REPLY,
    FULL,
    PROOF,
    SID,
    TS,
    _ReviewSeam,
    _Seam,
    _axis,
    _put,
    _secretary,
    _ws,
)
from _proof_manuscript_fixture import write_proof_manuscript

#: 与 T3 同一个在册手稿路径（`_put` 写的就是它）。
REL = T3.REL
#: 另一版正文（sha 必须不同）：只用来造"最后一次判缺陷在命题层"那一行。
PROOF_OLD = PROOF + "\n3. 这一版是旧的：只用来造命题层 fault。"


# ------------------------------------------------------------------ 夹具


def _statement_row(proof_text: str = PROOF) -> dict:
    """与 `T3._put` 同一形状的在册行（但不重写手稿：签块要留着）。"""
    return {
        "stmt_id": SID, "origin": "own_result", "kind": "theorem",
        "label": "弦长函数非常值", "statement_full": FULL,
        "statement_text": "弦长函数不是常值", "proof_text": proof_text,
        "evidence_kind": "heuristic", "status": "active",
        "quote_verified": None, "quote_reason": "自产命题，没有外部引文要比对",
        "created_at": TS, "created_by": "test",
        "bits": EB.bits_of(proof=True, proof_process=proof_text, kind="theorem"),
    }


def _register_the_signed_body(st) -> None:
    """命题行落进 statements（手稿一个字不动：签块还盖着这一份正文）。"""
    with st.tx("statements", actor="test", note="fixture:signed_then_registered") as tx:
        tx.upsert("statements", _statement_row())


def _numbered_rows(st) -> list[dict]:
    """顶层编号台账 `verifications/<号>.jsonl` 的原始行（不含被并入的 pending）。"""
    path = pathlib.Path(st.root) / "verifications" / f"{SID}.jsonl"
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()]


def _pending_rows(st) -> list[dict]:
    base = pathlib.Path(st.root) / "verifications" / "pending"
    if not base.is_dir():
        return []
    return [json.loads(line) for p in sorted(base.glob("*.jsonl"))
            for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


def _signed_then_registered(tmp_path: pathlib.Path):
    """造 069 的形状：先由未在册那条路签出 3/3（pending 三票 + 签块 + 签文件），
    再把命题行登记进来（编号台账仍是 0 行）。"""
    st = _ws(tmp_path)
    rel = write_proof_manuscript(st.root, SID, PROOF, statement_full=FULL)
    assert rel == REL, rel
    review = _ReviewSeam([CLEAN_REPLY])
    sec_seam = _Seam({"v_reply_defect": [_axis(SEC.V_REPLY_CLEAN)],
                      "sign_issuance": [_axis(SEC.SIGN_ISSUE)]})
    agent = AgentV(st, workspace_root=st.root, llm=review,
                   secretary=_secretary(st, sec_seam))
    with T3._as_submitter():
        signed = agent.verify_proof(proof_manuscript=rel)
    assert signed.get("kind") == "proof_unregistered_signed", signed
    assert len(_pending_rows(st)) == int(VR.SIGN_STREAK_NEED), _pending_rows(st)
    assert _numbered_rows(st) == [], _numbered_rows(st)
    _register_the_signed_body(st)
    return st, agent, review, rel


def _manuscript_text(st) -> str:
    return (pathlib.Path(st.root) / REL).read_text(encoding="utf-8")


def _sign_block(st) -> dict:
    return dict(VS.manuscript_sign_standing(
        _manuscript_text(st), proof_sha=VR.text_sha(PROOF),
        manuscript_path=REL, root=st.root))


def _append_statement_scope_fault(st) -> dict:
    """往编号台账追加一行「命题层 fault」（sha 是另一版，不碰现行这一版的签）。"""
    return dict(VR.record_verification(
        st.root, statement_id=SID, proof_text=PROOF_OLD,
        verdict={"verdict": "有毛病", "defect_step": 3,
                 "why": "夹具：第 3 步靠的是命题原文那一句。",
                 "findings": [{"level": "error", "step": 3, "kind": "夹具",
                               "detail": "夹具：命题层缺陷"}]},
        secretary_judge={"checked": True, "axis": "fault", "decision": "有缺陷要指出",
                         "reason": "夹具：缺陷落在命题层",
                         "defect_scope": "statement", "fault_kind": "math",
                         "fault_cause": "", "report_gap": ""},
        store=None))


# ------------------------------------------------------------------ a 正控


def test_a_a_signed_body_without_a_numbered_row_is_claimed(tmp_path: pathlib.Path) -> None:
    """a：稿上已签 + 编号台账无覆盖行 ⇒ 按那一签的每一票记一行（3/3），不再报 already_signed。

    为什么是 3 行而不是 1 行：编号台账的读者口径是"这一版有几票"
    （`review_standing` 的 `_hold_runs` / `sign_counting.count_ledger_file`）。只记一行、
    轮号写 3 会让同一趟缺 1/2 轮 ⇒ 计数 `missing_pass`、连续数只有 1/3，一份真签在
    编号台账上读成 `holding`。所以按签文件那三张票各记一行（同一趟、同一轮号）。
    """
    st, agent, review, rel = _signed_then_registered(tmp_path)
    asked_before = review.asked()
    assert asked_before == int(VR.SIGN_STREAK_NEED), review.prompts

    got = agent.verify_proof(statement_id=SID, proof_manuscript=rel)

    assert got.get("checked") is True, got
    assert got.get("reason") != "already_signed", got
    assert str(got.get("verification_id") or "").startswith("v-"), got
    rows = _numbered_rows(st)
    assert len(rows) == int(VR.SIGN_STREAK_NEED), rows
    assert [r.get("review_pass") for r in rows] == list(
        range(1, int(VR.SIGN_STREAK_NEED) + 1)), rows
    assert len({str(r.get("review_call") or "") for r in rows}) == 1, rows
    for row in rows:
        assert str(row.get("statement_id")) == SID, row
        assert str(row.get("proof_sha256")) == VR.text_sha(PROOF), row
        assert row.get("verdict") == "成立", row
        assert dict(row.get("secretary_judge") or {}).get("axis") == "clean", row
    # 这几行是"按号记账"，不是又判了一轮：模型一次都没再问。
    assert review.asked() == asked_before, (
        f"记账那一趟又问了 {review.asked() - asked_before} 次模型")
    # pending 那几票按号认领（同一份正文只认领一次的那把锁）。
    pending = _pending_rows(st)
    assert {str(r.get("statement_id") or "") for r in pending} == {SID}, pending
    assert {str(r.get("stmt_id") or "") for r in pending} == {SID}, pending
    # 读侧：这一版在编号台账上 3/3 成立（同一趟同一轮号，重放不重复计）。
    standing = VR.review_standing(st.root, statement_id=SID, proof_text=PROOF, proof_no=1)
    assert standing.get("state") == "signed", standing
    assert int(standing.get("streak") or 0) >= int(VR.SIGN_STREAK_NEED), standing


# ------------------------------------------------------------------ b 幂等


def test_b_a_second_call_stays_already_signed_and_adds_no_row(
        tmp_path: pathlib.Path) -> None:
    """b：编号台账已有覆盖行 ⇒ 仍 already_signed、不新增行（不许重复记账）。"""
    st, agent, review, rel = _signed_then_registered(tmp_path)
    first = agent.verify_proof(statement_id=SID, proof_manuscript=rel)
    assert first.get("reason") != "already_signed", first
    numbered_before = _numbered_rows(st)
    pending_before = _pending_rows(st)
    asked_before = review.asked()

    again = agent.verify_proof(statement_id=SID, proof_manuscript=rel)

    assert again.get("checked") is True, again
    assert again.get("reason") == "already_signed", again
    assert str(again.get("verification_id") or ""), again
    assert _numbered_rows(st) == numbered_before, "第二趟又记了一行（重复记账）"
    assert _pending_rows(st) == pending_before, "第二趟又改了 pending 行"
    assert review.asked() == asked_before, "第二趟又问模型了"


# ------------------------------------------------------------------ c 闸的 2b 可达


def test_c_defect_scope_proof_writes_the_retraction_even_when_signed(
        tmp_path: pathlib.Path) -> None:
    """c：稿上已签时 `defect_scope="proof"` 仍落撤回行；B 收录不再被那道码拒。"""
    st = _ws(tmp_path)
    _put(st)
    review = _ReviewSeam([CLEAN_REPLY])
    sec_seam = _Seam({"v_reply_defect": [_axis(SEC.V_REPLY_CLEAN)],
                      "sign_issuance": [_axis(SEC.SIGN_ISSUE)]})
    agent = AgentV(st, workspace_root=st.root, llm=review,
                   secretary=_secretary(st, sec_seam))
    with T3._as_submitter():
        signed = agent.verify_proof(SID, proof_text=PROOF, proof_manuscript=REL)
    assert signed.get("sign_issuance", {}).get("issued") is True, signed
    _append_statement_scope_fault(st)
    blocked = VR.statement_scope_gate(st.root, statement_id=SID, store=st)
    assert blocked.get("blocked") is True, blocked
    assert str(blocked.get("refused") or "") == VR.REFUSED_STATEMENT_SCOPE, blocked
    rows_before = _numbered_rows(st)
    asked_before = review.asked()

    got = agent.verify_proof(SID, proof_manuscript=REL, defect_scope="proof")

    assert got.get("checked") is True, got
    assert got.get("reason") != "already_signed", got
    assert str(got.get("verification_id") or "").startswith("v-"), got
    rows = _numbered_rows(st)
    assert len(rows) == len(rows_before) + 1, (len(rows_before), rows)
    retraction = rows[-1]
    assert str(retraction.get("statement_id")) == SID, retraction
    assert dict(retraction.get("secretary_judge") or {}).get("defect_scope") == "proof", (
        retraction)
    # 这是撤回声明，不是又买了一轮判定。
    assert review.asked() == asked_before, "撤回那一趟又问模型了"
    # B 收录那条读法（`register_statement._attach_proofs`：incoming_scope=""）不再 block。
    after = VR.statement_scope_gate(st.root, statement_id=SID, store=st)
    assert after.get("checked") is True, after
    assert after.get("blocked") is False, after
    # 撤回不是把签降级：稿上的签块仍 signed。
    assert _sign_block(st).get("state") == "signed", _sign_block(st)
    # 真走一次 B 的收录入口：不许再被这道码拒。
    b = AgentB(st, extractor=None, extract_text=None)
    ing = b.ingest_manuscript(manuscript=REL, target_stmt_id=SID,
                              cells=["proof_text"], mode="apply",
                              conflict="overwrite")
    assert ing.get("kind") != VR.REFUSED_STATEMENT_SCOPE, ing
    assert (ing.get("statement_scope_gate") or {}).get("blocked") is not True, ing


# ------------------------------------------------------------------ d 反真空


def test_d_without_the_claim_a_goes_red(tmp_path: pathlib.Path,
                                        monkeypatch: pytest.MonkeyPatch) -> None:
    """d：把①的修摘掉 ⇒ a 的形态回来（仍 already_signed、编号台账仍 0 行）。"""
    st, agent, review, rel = _signed_then_registered(tmp_path)
    monkeypatch.setattr(AgentV, "_claim_signed_for_statement",
                        lambda *a, **k: None)

    got = agent.verify_proof(statement_id=SID, proof_manuscript=rel)

    assert got.get("reason") == "already_signed", got
    assert str(got.get("verification_id") or "") == "", got
    assert _numbered_rows(st) == [], "摘掉修之后仍落了编号台账行 ⇒ 反真空没接上①"
    assert review.asked() == int(VR.SIGN_STREAK_NEED), "短接那一趟问了模型"
