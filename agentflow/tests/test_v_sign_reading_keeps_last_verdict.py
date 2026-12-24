# -*- coding: utf-8 -*-
"""V 判结果读数：3/3 签出后，最后一轮的 verdict 不许丢（2026-12-18 L1）。

## 现场（demo/my-research-6 的 000402#p2，正文 sha a7bddb8f…）

`verifications/000402.jsonl:1-3` 三行 `verdict` 都是「成立」，签文件 `out/vsigns/a7bddb8f….json`
的 `passes` 三票也都是「成立」；但 V 判结果的读模型 `vsigns.sign_reading()` 的
`evidence` 在 `state=signed` 时是：

    rows=3, covering=3, last_row={}, axis="", verdict="", last_call="253ff0cfaff9"

`delivery_reading()["verdict"]` 与 closing 的 `proofs[].verdict` / `last_verdict` 都抄这一格，
于是「前两轮 holding 时 verdict=成立，第 3 轮签出后反而为空串」。

## 根因（`vsigns.py`）

`sign_reading` 在签文件存在时提前 `return _reading_with_credential(...)`；该函数只在
signed 分支补了 `evidence.last_call`，`last_row / axis / verdict / fault_*` 从未填。
填这些格的代码只在 `_reading_from_rows`。修法：把填格抽成 `_fill_evidence`，凭据分支
提前也按 `covering[-1]` 填；无凭据分支照旧传 `stop` 行（fault / 未签成）—— 下面 b、c
两条正控盯住「不能把无凭据的 stop 语义改掉，也不能硬编码成立」。

| 编号 | 它要证明的事 | 改前读法 |
|---|---|---|
| a | 3 轮成立 signed 后，`sign_reading.evidence` 指向 v-000003、`verdict=成立`、`axis=clean`；F 的 `delivery_reading.verdict=成立` | 红：`last_row={}`、`verdict=""`、F 的 `verdict=""` |
| b | 只有 2 轮 clean（holding、无签文件）时，读数仍指向 v-000002 且 `verdict=成立` | 绿（守旧口径；把 a 的修法写成"一律填成立"会让 c 红） |
| c | 第 1 轮判 fault（rejected、无签文件）时，读数仍指向 fault 行且 `verdict=有毛病` | 绿（无凭据分支的 stop 语义不变） |
| d | 正本三处（`review_passes` / 台账行 / 签文件 passes）的 `verdict` 仍全是「成立」 | 绿（防写侧回退） |
"""
from __future__ import annotations

from agentflow import verifications as VR
from agentflow import vsigns as VS
from agentflow.agent_f import vsign as FVS

from test_v_one_submission_is_three_rounds import (
    CLEAN_JUDGE,
    PROOF,
    REL,
    SID,
    _agent,
    _put,
    _rows,
    _sign_doc,
    _submit,
    _ws,
)
from test_v_reviews_three_times_before_signing import (
    CLEAN_REPLY,
    _axis,
    _ReviewSeam,
    _Seam,
)
from agentflow import secretary as SEC


def _reading(st):
    return VS.sign_reading(st.root, statement_id=SID, proof_text=PROOF, proof_no=1,
                           manuscript_path=REL)


def test_a_signed_three_round_record_keeps_the_last_verdict(tmp_path):
    """a：3 轮 clean → signed；evidence.last_row / verdict / axis 不许是空初值。"""
    st = _ws(tmp_path)
    _put(st)
    review = _ReviewSeam([CLEAN_REPLY])
    sec_seam = _Seam({"v_reply_defect": [_axis(SEC.V_REPLY_CLEAN)],
                      "sign_issuance": [_axis(SEC.SIGN_ISSUE)]})
    with _submit():
        got = _agent(st, review, sec_seam).verify_proof(
            SID, proof_text=PROOF, proof_manuscript=REL)

    rows = _rows(st)
    doc = _sign_doc(st)
    assert len(rows) == 3 and len(doc["passes"]) == 3, (rows, doc["passes"])
    assert got["sign_issuance"]["issued"] is True, got["sign_issuance"]

    sr = _reading(st)
    ev = sr["evidence"]
    assert sr["state"] == "signed", sr
    assert (sr["votes"], sr["need"]) == (3, 3), sr
    assert sr["credential"]["got"] == 3, sr["credential"]
    assert (ev["rows"], ev["covering"]) == (3, 3), ev
    # 最后一轮：last_row 指到 v-000003（第 3 转），不是空 dict，也不是前两转。
    assert ev["last_row"]["verification_id"] == rows[-1]["verification_id"] == "v-000003", ev
    assert ev["last_row"]["review_pass"] == 3, ev["last_row"]
    assert ev["last_row"]["proof_sha256"] == VR.text_sha(PROOF), ev["last_row"]
    assert ev["verdict"] == "成立", ev
    assert ev["axis"] == "clean", ev
    assert ev["fault_at"] == rows[-1]["at"], ev
    assert ev["last_call"] == rows[-1]["review_call"], ev
    assert (ev["fault_kind"], ev["kind_source"], ev["void_rows"]) == ("", "row", 0), ev
    assert (ev["secretary_unjudged"], ev["secretary_fault"]) == (False, False), ev

    # 下游 F 的签读数同源：signed 且 verdict 必须带出来（原 bug：verdict=""）。
    dv = FVS.delivery_reading(st.root, statement_id=SID, proof_text=PROOF, proof_no=1,
                              manuscript_paths=[REL])
    assert dv["state"] == FVS.STATE_SIGNED and dv["delivered"] is True, dv
    assert dv["verdict"] == "成立", dv
    assert dv["verification_id"] == "v-000003", dv


def test_b_holding_two_rounds_still_reads_the_second_verdict(tmp_path):
    """b：只有 2 轮 clean（还没有签文件）⇒ holding，仍指向 v-000002、verdict=成立。"""
    st = _ws(tmp_path)
    _put(st)
    for n in (1, 2):
        VR.record_verification(
            st.root, statement_id=SID, proof_text=PROOF,
            verdict={"verdict": "成立", "why": "夹具：一轮 clean", "findings": []},
            verifier="agent-V", proof_no=1, store=st, flip=False,
            secretary_judge=CLEAN_JUDGE, review_pass=n, review_call="call-l1-holding",
            manuscript=REL, object_sha256="a" * 64, object_path=REL,
            review_plan=None, submission_round=1)

    sr = _reading(st)
    ev = sr["evidence"]
    assert (sr["state"], sr["votes"]) == ("holding", 2), sr
    assert sr["credential"]["found"] is False, sr["credential"]
    assert ev["last_row"]["verification_id"] == "v-000002", ev
    assert ev["last_row"]["review_pass"] == 2, ev
    assert ev["verdict"] == "成立", ev
    assert ev["last_call"] == "call-l1-holding", ev


def test_c_fault_row_is_still_the_last_row_and_says_defective(tmp_path):
    """c：第 1 轮 fault（无签文件）⇒ rejected，读数仍钉住 fault 行、verdict=有毛病。

    这里直接落一行「有毛病」台账（与 `test_f_delivery_needs_v_sign.py::test_c_a_rejected_block_reads_as_not_passed` 同形）：
    秘书判 fault 但 V 字的 verdict 仍写「成立」的那一档不算这条；本判据量的是
    `evidence.verdict` 来自 `last_row`、不是被硬编码成「成立」。
    """
    st = _ws(tmp_path)
    _put(st)
    VR.record_verification(
        st.root, statement_id=SID, proof_text=PROOF,
        verdict={"verdict": "有毛病", "defect_step": 2,
                 "findings": [{"level": "error", "step": 2, "kind": "无依据的步骤",
                               "detail": "夹具：第 2 步直接用了结论"}]},
        verifier="agent-V", proof_no=1, store=st, flip=False,
        secretary_judge={"axis": "fault", "checked": True, "reason": "夹具：判 fault"},
        review_pass=1, review_call="call-l1-fault", manuscript=REL,
        object_sha256="b" * 64, object_path=REL,
        review_plan=None, submission_round=1)

    rows = _rows(st)
    assert len(rows) == 1, rows
    sr = _reading(st)
    ev = sr["evidence"]
    assert sr["state"] == "rejected", sr
    assert sr["credential"]["found"] is False, sr["credential"]
    assert ev["last_row"]["verification_id"] == rows[-1]["verification_id"], ev
    assert ev["last_row"]["review_pass"] == 1, ev
    assert ev["verdict"] == "有毛病", ev
    assert ev["axis"] == "fault", ev
    assert ev["fault_kind"] == "math", ev
    assert ev["secretary_fault"] is True, ev


def test_d_the_source_records_keep_three_holds(tmp_path):
    """d：正本三处（review_passes / 台账 / 签文件 passes）的 verdict 仍全是成立。"""
    st = _ws(tmp_path)
    _put(st)
    review = _ReviewSeam([CLEAN_REPLY])
    sec_seam = _Seam({"v_reply_defect": [_axis(SEC.V_REPLY_CLEAN)],
                      "sign_issuance": [_axis(SEC.SIGN_ISSUE)]})
    with _submit():
        got = _agent(st, review, sec_seam).verify_proof(
            SID, proof_text=PROOF, proof_manuscript=REL)

    rows = _rows(st)
    doc = _sign_doc(st)
    assert [p["verdict"] for p in got["review_passes"]] == ["成立", "成立", "成立"], got
    assert [r["verdict"] for r in rows] == ["成立", "成立", "成立"], rows
    assert [p["verdict"] for p in doc["passes"]] == ["成立", "成立", "成立"], doc
