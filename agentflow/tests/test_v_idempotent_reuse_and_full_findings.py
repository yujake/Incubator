# -*- coding: utf-8 -*-
"""A1 幂等短路 / A2 闸拒前置 / B 判词转达带全部 findings（2026-11-28，fixvidem）。

## 现场（`agentflow/temp/vcost`，ode-cdc 真机 da72ef78 + p340）

- A：132 次送审里 47 次被 `statement_scope_fault_unamended` 挡死（35%，26 趟整趟
  空跑、0 判词）；真判 85 次里 81 次首轮判定有 35 次是「同 sha 同判词」的重复
  （43%，29 次跨趟）。重复的两大成因不是模型乱来：送审入口没有「这份正文已经判过」
  的幂等键；闸在 V 真跑起来之后才判（每次白花一次模型调用）。
- B：`_v_rejection_detail` 只带第一条 finding 的正文，`t-000303` 的作者回话
  「那条判词经转达时被截断…不足以改稿」⇒ 同一份正文被判 3 次。

## 判据（a–h 对应任务单，i / j 是同一族的三态与边界）

| # | 造什么 | 期望 |
|---|---|---|
| a | 同一份正文（同 sha）连送两次，上一次是终局「有毛病」 | 第二次 `kind=reused_verdict`、`reason=already_judged`，0 次模型调用、0 行新台账，detail 写「复用…没有新输入」 |
| b | 改一个字（sha 变）再送 | 照旧真判（模型再被问、台账增长） |
| c | 上一次是「没查成」（`checked=False`） | 照旧真判（不许把「没查成」当「没有新输入」） |
| d | 调用方显式 `force_recheck=True` | 照旧真判（翻案通道） |
| e | 反真空：把短路摘掉（`_reused_verdict` 恒 None） | a 变红（第二次真的问了模型） |
| f | 派 V 时命题层闸已关 | 0 次模型调用 / 0 次派活 + 受控码 + 原拒信原文 |
| g | 判词有 3 条 findings | 转达文本里 3 条正文都读得到（或「共 3 条 + 后 N 条怎么取」） |
| h | 反真空：转达退回「只带第一条」 | g 变红 |
| i | 台账读不出来（坏行） | 不短路（三态：读不到 ⇒ 照旧真判） |
| j | 上一次是未签的 clean（可能只是三转里的第一转） | 不短路（`already_signed` 那一档先挡） |

## 这些替身量的是什么（别当成"真模型跑过"）

`_ReviewSeam` 逐个交出预置回复并计数；`_Seam` 按 `note` 回预置 JSON。它们证明
「这条链会不会自己再问一次、复用读数从哪来」，不证明模型的判断质量。彩排（真工作区）
的读数在 `agentflow/temp/fixvidem/REPORT.md`。
"""
from __future__ import annotations

import json
import pathlib

import pytest

from agentflow import agent_loop as AL
from agentflow import secretary as SEC
from agentflow import v_defect as VD
from agentflow import verifications as VR
from agentflow.agent_loop import AgentLoop
from agentflow.agent_v import AgentV

import test_v_reviews_three_times_before_signing as T3
from test_v_reviews_three_times_before_signing import (
    CLEAN_REPLY,
    FAULT_REPLY,
    FULL,
    PROOF,
    REL,
    SID,
    WASHED,
    _axis,
    _put,
    _secretary,
    _Seam,
    _ReviewSeam,
    _ws,
)
from test_claim_integrity_statement_scope_resubmit_gate import (
    _agent as _gated_agent,
    _judge,
    _pin_ledger_at,
)

#: 改一个字之后的正文（sha 必须变）。
PROOF_B = PROOF + "\n3. 补一条：把坐标轴方向也计入对角方向。"
#: 三条 findings 的负判回复（B 的转达判据要读到这三条）。
FAULT3_REPLY = json.dumps({
    "verdict": "有毛病",
    "defect_step": 7,
    "why": "第 7 步的 C¹ 连续性没证完。",
    "findings": [
        {"level": "error", "step": 7, "kind": "C¹ 连续性未证",
         "detail": "D7：第 7 步只证了逐点导数，没证联合连续。"},
        {"level": "error", "step": 9, "kind": "复合光滑性等级错误",
         "detail": "D9：C^k 映射与 C¹ 映射复合只能推出 C¹。"},
        {"level": "warning", "step": 11, "kind": "高阶展开缺依据",
         "detail": "D11：D^k 展开只是断言，没给归纳展开。"},
    ],
}, ensure_ascii=False)


# ------------------------------------------------------------------ 夹具


def _fault_agent(st, replies=None):
    review = _ReviewSeam(list(replies or [FAULT3_REPLY]))
    seam = _Seam({
        "v_reply_defect": [_axis(SEC.V_REPLY_FAULT, defect_kind="math")],
        "wash_v_reply": [{"text": WASHED, "step": 7,
                          "findings": [{"quote": "第 7 步的记号没有定义",
                                        "why": "记号没有定义就没法核这一步"}]}],
        "sign_issuance": [_axis(SEC.SIGN_ISSUE)],
    })
    agent = AgentV(st, workspace_root=st.root, llm=review,
                   secretary=_secretary(st, seam))
    return agent, review


def _pending_rows(st) -> list[dict]:
    stacks, _bad = VR.pending_stacks(st.root)
    return [dict(r) for _path, rows in stacks for r in rows]


def _first_pending_file(st) -> pathlib.Path:
    stacks, _bad = VR.pending_stacks(st.root)
    assert stacks, "夹具没有 pending 台账"
    return pathlib.Path(stacks[0][0])


def _append_pending(st, row: dict) -> None:
    stacks, _bad = VR.pending_stacks(st.root)
    if stacks:
        path = pathlib.Path(stacks[0][0])
    else:
        path = VR.pending_ledger_path(st.root, str(row.get("proof_sha256") or ""))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("", encoding="utf-8")
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def _submit_unregistered(agent, *, proof_text: str = ""):
    with T3._as_submitter():
        return agent.verify_proof(proof_text=proof_text, proof_manuscript=REL)


# ------------------------------------------------------------------ a / b / c / d / e


def test_a_same_sha_same_verdict_reuses_without_asking_the_model(tmp_path):
    """a：同一份正文连送两次 ⇒ 第二次复用判词（0 次模型调用、0 行新台账）。"""
    st = _ws(tmp_path)
    _put(st)
    agent, review = _fault_agent(st)
    first = _submit_unregistered(agent)
    assert first["checked"] is True, first
    assert first["verdict"] == "有毛病", first
    assert first["kind"] == "proof_unregistered_rejected", first
    assert review.asked() == 1, review.prompts
    rows_before = _pending_rows(st)
    assert len(rows_before) == 1, rows_before

    again = _submit_unregistered(agent)
    assert again["checked"] is True, again
    assert again["kind"] == "reused_verdict", again
    assert again["reason"] == "already_judged", again
    assert again["verification_id"] == first["verification_id"], again
    assert again["verdict"] == first["verdict"], again
    # 同一条判词的全部 findings 原样带回（不是只第一条）。
    assert len(again["findings"]) == 3, again["findings"]
    assert review.asked() == 1, (
        f"复用那一趟又问了模型 {review.asked()} 次 ⇒ A1 短路没生效")
    assert len(_pending_rows(st)) == len(rows_before), "复用那一趟落了新台账行"
    assert "复用" in again["detail"] and "没有新输入" in again["detail"], again["detail"]


def test_b_a_changed_body_is_judged_again(tmp_path):
    """b：正文 sha 变了 ⇒ 照旧真判（不许短路）。"""
    st = _ws(tmp_path)
    _put(st)
    agent, review = _fault_agent(st, [FAULT3_REPLY, FAULT3_REPLY])
    _submit_unregistered(agent)
    assert review.asked() == 1
    _put(st, proof_text=PROOF_B)   # 稿与命题行都换成新正文
    again = _submit_unregistered(agent)
    assert again["kind"] != "reused_verdict", again
    assert again["proof_sha256"] != VR.text_sha(PROOF), again
    assert review.asked() == 2, "正文变了却没真判"
    assert len(_pending_rows(st)) == 2, _pending_rows(st)


def test_c_a_previous_not_checked_row_is_judged_again(tmp_path):
    """c：上一次是「没查成」⇒ 照旧真判（三态：没查成 ≠ 没有新输入）。"""
    st = _ws(tmp_path)
    _put(st)
    agent, review = _fault_agent(st, [FAULT3_REPLY, FAULT3_REPLY])
    first = _submit_unregistered(agent)
    _append_pending(st, {
        "verification_id": "u-9999",
        "statement_id": "",
        "proof_no": 1,
        "proof_sha256": VR.text_sha(PROOF),
        "verdict": "",
        "checked": False,
        "unresolved_errors": 0,
        "at": "2099-01-01T00:00:00+08:00",
        "secretary_judge": {"checked": False, "axis": "", "decision": "",
                            "reason": "夹具：这一趟没查成"},
    })
    again = _submit_unregistered(agent)
    assert again["kind"] != "reused_verdict", again
    assert again["reason"] != "already_judged", again
    assert review.asked() == 2, "上一次「没查成」却被短路了"
    assert again["verification_id"] != first["verification_id"], again


def test_d_force_recheck_always_judges_again(tmp_path):
    """d：调用方显式 `force_recheck=True` ⇒ 真判（翻案通道）。"""
    st = _ws(tmp_path)
    _put(st)
    agent, review = _fault_agent(st, [FAULT3_REPLY, FAULT3_REPLY])
    _submit_unregistered(agent)
    assert review.asked() == 1
    with T3._as_submitter():
        again = agent.verify_proof(proof_text="", proof_manuscript=REL,
                                   force_recheck=True)
    assert again["kind"] != "reused_verdict", again
    assert review.asked() == 2, "显式 force_recheck 没有真判"


def test_e_anti_vacuum_without_the_short_circuit_a_goes_red(
        tmp_path, monkeypatch: pytest.MonkeyPatch):
    """e：反真空 —— 把 `_reused_verdict` 摘掉 ⇒ 第二次真的问模型（a 的形态变红）。"""
    st = _ws(tmp_path)
    _put(st)
    agent, review = _fault_agent(st)
    _submit_unregistered(agent)
    assert review.asked() == 1
    monkeypatch.setattr(AgentV, "_reused_verdict", lambda *a, **k: None)
    again = _submit_unregistered(agent)

    assert again["kind"] != "reused_verdict", again
    assert review.asked() == 2, (
        "把短路摘掉之后第二次仍然没问模型 —— a 的判据没有钉住短路本身")


# ------------------------------------------------------------------ f：闸拒前置


class _CountingConductor:
    """派活替身：真被调用就算红（闸拒后不许派）。"""

    def __init__(self) -> None:
        self.calls = 0

    def summon(self, *args, **kwargs):
        self.calls += 1
        raise AssertionError("闸拒之后不许派 V")

    def summon_preemptible(self, *args, **kwargs):
        self.calls += 1
        raise AssertionError("闸拒之后不许派 V")

    def _owner_task_id(self) -> str:
        return "t-f-000001"


def test_f_a_blocked_statement_is_refused_before_any_model_call(tmp_path):
    """f：派 V 前先判命题层闸 ⇒ 0 次派活 / 0 次模型调用 + 原拒信原文含该码。

    闸要按「发起这次派活的人」算（`dispatch_precheck` 传 `caller`），因为拒信里出现的
    工具名必须 ⊆ 收件人的动作面：F 的动作面没有 `own.refute_by_sign`，把 B 的两条正路
    原样丢给 F 就是教它做做不到的动作。这与 `v_defect.statement_scope_gate` 的
    `audience` 分叉是同一条口径（2026-11-30 lead 裁定：保留分叉，不退回缺省 B 尾）。
    """
    st = _ws(tmp_path)
    _put(st)
    # 先造一条「缺陷在命题层」的判定（真走 verify_proof，秘书给 defect_scope=statement）。
    agent, _review = _gated_agent(
        st, [FAULT_REPLY], [_judge(SEC.V_REPLY_FAULT, scope="statement")])
    agent.verify_proof(statement_id=SID, proof_text=PROOF,
                       proof_manuscript=REL, proof_no=1)
    _pin_ledger_at(st)
    # 闸的拒信按收件人分叉（`v_defect.refusal_tail`）：派活预判传的收件人是发起方 F
    # （`v_defect_prior.dispatch_precheck` 的 `audience=str(caller or "B")`），所以这里
    # 按同一个收件人算闸，才能逐字比对"原拒信原文进了 detail"。
    gate = VR.statement_scope_gate(st.root, statement_id=SID, store=st,
                                   audience="F")
    assert gate["blocked"] is True, gate

    cond = _CountingConductor()
    loop = AgentLoop(role="F", session_root=st.root, registry=None,
                     conductor=cond, seam=None, store=st, sid="s-f",
                     auto_secretary=False)
    loop.my_task_id = "t-f-000001"
    out = loop._do_summon({
        "role": "V",
        "task": f"审 manuscripts/F/f-proof-{SID}.md 那一条证明（stmt:{SID}）",
    })

    assert out.get("ok") is False, out
    assert str(out.get("refusal_reason")) == "statement_scope_fault_unamended", out
    assert out.get("prechecked") is True, out
    # 原拒信原文（闸的 why）逐字在 detail 里。
    assert str(gate["why"]) in str(out.get("detail") or ""), out.get("detail")
    assert "statement_scope_fault_unamended" in str(out.get("error") or ""), out
    # 0 次派活 = 那个子任务根本没起跑（0 次模型调用）。
    assert cond.calls == 0, cond.calls
    assert not [r for r in st.rows("tasks") if str(r.get("role")) == "V"], (
        "闸拒后仍然落了 V 的任务行")


# ------------------------------------------------------------------ g / h：判词转达


def _ledger_with_three_findings(st) -> dict:
    """写一行带 3 条 findings 的负判台账（形状 = V 真落的那种）。"""
    shown = json.loads(FAULT3_REPLY)
    row = VR.record_verification(
        st.root, statement_id=SID, proof_text=PROOF,
        verdict={"verdict": "有毛病", "defect_step": 7, "why": shown["why"],
                 "findings": shown["findings"]},
        secretary_judge={"axis": "fault", "checked": True,
                         "decision": SEC.V_REPLY_FAULT,
                         "reason": "夹具：回复指出了缺陷",
                         "defect_scope": "proof", "fault_kind": "math",
                         "fault_cause": "", "report_gap": ""},
        store=None)
    assert row.get("checked") is not False, row
    return dict(row)


def test_g_all_findings_reach_the_relay_text(tmp_path):
    """g：3 条 findings ⇒ 转达文本里 3 条正文都读得到（不是只第一条）。"""
    st = _ws(tmp_path)
    _put(st)
    _ledger_with_three_findings(st)
    text, details, problems = AL.v_rejections_digest(st.root, [T3._stmt_row(st)])
    assert problems == [], problems
    assert details, details
    detail = details[0]
    assert len(detail["findings"]) == 3, detail
    assert detail["findings_total"] == 3, detail
    # 三条都在（step + 每条自己的正文）；`D7/D9/D11` 只出现在 findings 正文里。
    for needle in ("第 7 步", "第 9 步", "第 11 步", "D7", "D9", "D11"):
        assert needle in text, f"转达文本里读不到 {needle}：\n{text[:1200]}"
    assert "共 3 条" in text, text[:800]


def test_h_anti_vacuum_first_finding_only_makes_g_red(
        tmp_path, monkeypatch: pytest.MonkeyPatch):
    """h：反真空 —— 把「带全部 findings」退回「只带第一条」⇒ g 的读数变红。"""
    st = _ws(tmp_path)
    _put(st)
    _ledger_with_three_findings(st)
    real = AL._v_rejection_detail

    def _first_only(sid, e, sign, via):
        got = real(sid, e, sign, via)
        got["findings"] = list(got.get("findings") or [])[:1]
        got["findings_total"] = len(got["findings"])
        return got

    monkeypatch.setattr(AL, "_v_rejection_detail", _first_only)
    text, _details, _problems = AL.v_rejections_digest(
        st.root, [T3._stmt_row(st)])
    assert "D7" in text
    assert "D9" not in text and "D11" not in text, (
        "只带第一条时转达里仍读得到后两条 —— g 的判据没有钉住「全部 findings」")


# ------------------------------------------------------------------ i / j：三态与边界


def test_i_an_unreadable_ledger_does_not_short_circuit(tmp_path):
    """i：台账读不出来（坏行）⇒ 不短路（读不到 ≠ 没有新输入）。"""
    st = _ws(tmp_path)
    _put(st)
    agent, review = _fault_agent(st, [FAULT3_REPLY, FAULT3_REPLY])
    _submit_unregistered(agent)
    _first_pending_file(st).open("a", encoding="utf-8").write("{坏行\n")
    again = _submit_unregistered(agent)
    assert again["kind"] != "reused_verdict", again
    assert review.asked() == 2, "台账坏行仍被当成「没有新输入」短路了"


def test_j_an_unsigned_clean_row_does_not_short_circuit(tmp_path):
    """j：未签的 clean 可能只是三转里的第一转 ⇒ 不短路（已签那一档由 already_signed 先挡）。"""
    st = _ws(tmp_path)
    _put(st)
    # 手工造一条没有签的 clean 行（秘书判 clean，但三转没走完）。
    _append_pending(st, {
        "verification_id": "u-8888",
        "statement_id": "",
        "proof_no": 1,
        "proof_sha256": VR.text_sha(PROOF),
        "verdict": "成立",
        "checked": True,
        "unresolved_errors": 0,
        "at": "2026-01-01T00:00:00+08:00",
        "secretary_judge": {"checked": True, "axis": "clean", "decision": "没问题",
                            "reason": "夹具：clean 但未签"},
    })
    agent, review = _fault_agent(st, [FAULT3_REPLY])
    got = _submit_unregistered(agent)
    assert got["kind"] != "reused_verdict", got
    assert review.asked() == 1, "未签的 clean 被当成终局判词短路了"
