# -*- coding: utf-8 -*-
"""CLAIM-INTEGRITY ②：命题层缺陷没改过 ⇒ 改证明不能绕（重送闸）。

## 缺陷现场（真机 lp-ball-18 的 000060，只读数）

V 对 b-proof-000000（命题 000060）判「有毛病」，findings 给的是命题本身的反例：
n=2 时法向 (1,0) 的截面长度 2 是全局最小、导数为零 ⇒ 按定义是临界方向，但它不是主对角线
—— 于是「临界中心截面恰好是对角截面」不成立。B 没有改命题，而是把稿里的命题句改写成
一条更弱的命题（把 k=1 的坐标轴方向也算进「对角方向」），再拿改过的证明重送。
台账 000060 的 `statement_text` 仍是原命题，而 `contradictions` 那格只看
`dependencies.status` / `statements.status` / 稿件状态，不查「证明证明的是不是台账那一条」。

## 判据（本文件钉的就是这四条 + 一条结构读数）

| # | 造什么 | 期望 |
|---|---|---|
| a | V 判 `defect_scope=statement`，之后只改证明（新 sha）、命题一个字没动，重送 | 受控拒 `statement_scope_fault_unamended`；不问模型、不落台账行、签发不翻位 |
| b | 同一形状，但先 amend 命题（`amend_statement_meta` 改 `kind`）再重送 | 放行（模型真的被问、台账增长） |
| c | 反真空：把闸打桩成恒放行 | a 变绿（同一形状的重送照常走完） |
| d | 负控：V 判的是 `proof` 层，只改证明重送 | 照常放行（闸不误伤「改证明」这条路） |
| e | 撤回 / 降级：那条命题层判定之后，V 又判了一次 `proof` | 闸不开（结构读数，直调判据本体） |

判据本体是 `v_defect.statement_scope_gate`（纯读）；写行处是 `agent_v/core.py` 的
`verify_proof`。`defect_scope` 由 V 的秘书那一问给（`secretary_prompts` 的 ④），
落在台账行 `secretary_judge.defect_scope` 一格（与 `fault_kind` 同一格、不新增字段）。

## 这一层机器判不了什么（写在这里，别当成判据）

「稿里的命题句与台账那一句是不是同一条」不判（那要语义比对）。本闸只判结构：
命题层缺陷之后，台账那一行有没有被真改过（`_statement_amend_history` 的
`status` / `kind` / `statement_full` / `label` 之一）或 V 有没有把归类撤回。
`defect_scope` 判漏（秘书把命题层缺陷归成 `proof`）时闸不会响 —— 那一档的强度
取决于秘书那一问，不取决于这里。
"""
from __future__ import annotations

import json
import pathlib

import pytest

from agentflow import secretary as SEC
from agentflow import verifications as VR
from agentflow.agent_v import AgentV

import test_v_reviews_three_times_before_signing as T3
from test_v_reviews_three_times_before_signing import (
    CLEAN_REPLY,
    FAULT_REPLY,
    PROOF,
    REL,
    SID,
    WASHED,
    _axis,
    _put,
    _rows,
    _ReviewSeam,
    _Seam,
    _secretary,
    _ws,
)

#: 改稿之后的那一份正文（sha 必须变 —— 这正是「只改证明」这条路）。
PROOF_B = PROOF + "\n3. 补一条：把坐标轴方向也计入对角方向。"
#: 夹具把判定时刻钉在这里：判据比的是「判定之后」，不靠 `sleep` 造先后。
OLD_TS = "2026-01-01T00:00:00+08:00"


# ------------------------------------------------------------------ 夹具


def _judge(decision: str, *, scope: str = "", kind: str = "math") -> dict:
    """秘书那一问的判定（`v_reply_defect` 的返回形状）：decision + 类别 + 层。"""
    out = _axis(decision, defect_kind=kind)
    if scope:
        out["defect_scope"] = scope
    return out


def _agent(st, replies, judges, *, signs=None):
    review = _ReviewSeam(list(replies))
    seam = _Seam({
        "v_reply_defect": list(judges),
        "wash_v_reply": [{"text": WASHED, "step": 2,
                          "findings": [{"quote": "第 2 步的记号没有定义",
                                        "why": "记号没有定义就没法核这一步"}]}]
        * max(1, len(judges)),
        "sign_issuance": list(signs) if signs is not None
        else [_axis(SEC.SIGN_ISSUE)],
    })
    return AgentV(st, workspace_root=st.root, llm=review,
                  secretary=_secretary(st, seam)), review


def _pin_ledger_at(st, at: str = OLD_TS) -> None:
    """夹具：把台账各行的 `at` 钉成一个旧时刻（不靠 sleep 造「之后」）。"""
    path = pathlib.Path(st.root) / "verifications" / f"{SID}.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()]
    for row in rows:
        row["at"] = at
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                    encoding="utf-8")


def _revise(st, proof_text: str = PROOF_B) -> None:
    """只改证明（命题那一行除了证明栏之外一个字不动），稿也换成新正文。"""
    from _proof_manuscript_fixture import write_proof_manuscript

    row = dict(st.rows("statements")[0])
    row["proof_text"] = proof_text
    with st.tx("statements", actor="test") as tx:
        tx.upsert("statements", row)
    write_proof_manuscript(st.root, SID, proof_text, statement_full=T3.FULL)


def _refused(statement: str) -> bool:
    """受控码（产出点是 `agent_v/core.py` 的那个字面量；判据本体里另有同名常量）。"""
    return str(statement) == "statement_scope_fault_unamended"


# ------------------------------------------------------------------ a / b / c / d


def test_a_statement_scope_fault_blocks_resubmission_without_amend(
        tmp_path: pathlib.Path) -> None:
    """未 amend 就重送 ⇒ 受控拒（码 + 出路），且零模型、零台账行。"""
    st = _ws(tmp_path)
    _put(st)
    agent, review = _agent(st, [FAULT_REPLY],
                           [_judge(SEC.V_REPLY_FAULT, scope="statement")])
    first = agent.verify_proof(statement_id=SID, proof_text=PROOF,
                              proof_manuscript=REL, proof_no=1)
    assert first["checked"] is True, first
    rows = _rows(st)
    assert len(rows) == 1, rows
    #: 写侧必须把这一格落盘（与 fault_kind 同一格，不新增字段）。
    assert rows[0]["secretary_judge"]["defect_scope"] == "statement", rows[0]
    assert VR.defect_scope_of(rows[0]) == "statement"
    _pin_ledger_at(st)
    assert review.asked() == 1

    _revise(st)
    second = agent.verify_proof(statement_id=SID, proof_text=PROOF_B,
                               proof_manuscript=REL, proof_no=1)

    assert second["checked"] is False, second
    assert _refused(second["reason"]), second["reason"]
    gate = dict(second["statement_scope_gate"] or {})
    assert gate.get("blocked") is True and gate.get("checked") is True, gate
    assert gate["trigger"]["verification_id"] == rows[0]["verification_id"], gate
    #: 出路写在 detail 里（模型只看返回值）。
    assert "amend" in second["detail"] or "改命题" in second["detail"], second["detail"]
    #: 零模型、零台账行（这一趟什么都没发生）。
    assert review.asked() == 1
    assert len(_rows(st)) == 1


def test_b_amend_then_resubmit_is_allowed(tmp_path: pathlib.Path) -> None:
    """先 amend 命题（`status=superseded`）再重送 ⇒ 放行：模型真的被问、台账真的增长。"""
    st = _ws(tmp_path)
    _put(st)
    agent, review = _agent(st, [FAULT_REPLY],
                           [_judge(SEC.V_REPLY_FAULT, scope="statement")])
    agent.verify_proof(statement_id=SID, proof_text=PROOF,
                       proof_manuscript=REL, proof_no=1)
    _pin_ledger_at(st)
    sec = SEC.Secretary("B", root=str(st.root), store=st, seam=None, enable_model=False)
    got = sec.amend_statement_meta(SID, {"status": "superseded"}, role="B", task_id="t-1")
    assert got["checked"] is True and got["amended"] is True, got
    assert got["changes"] == ["status"], got

    _revise(st)
    agent2, review2 = _agent(st, [CLEAN_REPLY] * 3, [_judge(SEC.V_REPLY_CLEAN)] * 3)
    third = agent2.verify_proof(statement_id=SID, proof_text=PROOF_B,
                                proof_manuscript=REL, proof_no=1)

    assert third["reason"] != VR.REFUSED_STATEMENT_SCOPE, third
    assert review2.asked() >= 1
    assert len(_rows(st)) > 1


def test_b2_an_amend_that_does_not_touch_the_claim_does_not_unlock(
        tmp_path: pathlib.Path) -> None:
    """负控：只改 `kind`（换个类名）不算 amend —— 命题那句话一个字没动，闸不许据此放行。

    这一条钉的是 `_amend_cells` 的边界：`amend_statement_meta` 的白名单里 `kind` 最好写，
    拿它解锁等于把闸变成"改一格不痛不痒的就能过"。
    """
    st = _ws(tmp_path)
    _put(st)
    agent, review = _agent(st, [FAULT_REPLY],
                           [_judge(SEC.V_REPLY_FAULT, scope="statement")])
    agent.verify_proof(statement_id=SID, proof_text=PROOF,
                       proof_manuscript=REL, proof_no=1)
    _pin_ledger_at(st)
    sec = SEC.Secretary("B", root=str(st.root), store=st, seam=None, enable_model=False)
    got = sec.amend_statement_meta(SID, {"kind": "lemma"}, role="B", task_id="t-1")
    assert got["checked"] is True and got["amended"] is True, got

    _revise(st)
    second = agent.verify_proof(statement_id=SID, proof_text=PROOF_B,
                                proof_manuscript=REL, proof_no=1)
    assert second["checked"] is False, second
    assert _refused(second["reason"]), second["reason"]
    assert review.asked() == 1


def test_c_anti_vacuum_without_the_gate_a_goes_green(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空：把重送闸打桩成恒放行 ⇒ a 那一种重送照常走完（不再受控拒）。"""
    st = _ws(tmp_path)
    _put(st)
    agent, review = _agent(st, [FAULT_REPLY],
                           [_judge(SEC.V_REPLY_FAULT, scope="statement")])
    agent.verify_proof(statement_id=SID, proof_text=PROOF,
                       proof_manuscript=REL, proof_no=1)
    _pin_ledger_at(st)

    monkeypatch.setattr(
        VR, "statement_scope_gate",
        lambda *a, **k: {"checked": True, "blocked": False, "refused": "",
                         "why": "反真空：把闸摘掉", "trigger": {}})
    _revise(st)
    agent2, review2 = _agent(st, [CLEAN_REPLY] * 3, [_judge(SEC.V_REPLY_CLEAN)] * 3)
    got = agent2.verify_proof(statement_id=SID, proof_text=PROOF_B,
                              proof_manuscript=REL, proof_no=1)

    assert got["reason"] != VR.REFUSED_STATEMENT_SCOPE, got
    assert review2.asked() >= 1, "闸摘掉之后模型应该被问"


def test_d_proof_scope_does_not_block_a_revised_proof(tmp_path: pathlib.Path) -> None:
    """负控：V 判的是证明层 ⇒ 只改证明重送照常放行（闸不许误伤正常的改稿）。"""
    st = _ws(tmp_path)
    _put(st)
    agent, review = _agent(st, [FAULT_REPLY],
                           [_judge(SEC.V_REPLY_FAULT, scope="proof")])
    agent.verify_proof(statement_id=SID, proof_text=PROOF,
                       proof_manuscript=REL, proof_no=1)
    _pin_ledger_at(st)

    _revise(st)
    agent2, review2 = _agent(st, [CLEAN_REPLY] * 3, [_judge(SEC.V_REPLY_CLEAN)] * 3)
    got = agent2.verify_proof(statement_id=SID, proof_text=PROOF_B,
                              proof_manuscript=REL, proof_no=1)

    assert got["reason"] != VR.REFUSED_STATEMENT_SCOPE, got
    assert review2.asked() >= 1


# ------------------------------------------------------------------ e 撤回 / 降级


def test_e_a_later_proof_scope_verdict_retracts_the_statement_scope(
        tmp_path: pathlib.Path) -> None:
    """结构读数：命题层判定之后 V 又判了 proof ⇒ 闸不开（撤回 / 降级）。"""
    st = _ws(tmp_path)
    _put(st)
    for scope in ("statement", "proof"):
        VR.record_verification(
            st.root, statement_id=SID, proof_text=PROOF,
            verdict={"verdict": "有毛病", "defect_step": 2,
                     "why": "夹具：第 2 步靠命题本身的表述",
                     "findings": [{"level": "error", "step": 2, "kind": "夹具",
                                   "detail": "夹具：命题为假"}]},
            secretary_judge={"axis": "fault", "checked": True, "decision": "夹具",
                             "defect_scope": scope, "fault_kind": "math",
                             "fault_cause": "", "report_gap": ""},
            store=None)
    gate = VR.statement_scope_gate(st.root, statement_id=SID, store=st)
    assert gate["checked"] is True, gate
    assert gate["blocked"] is False, gate
    assert gate["retraction"]["defect_scope"] == "proof", gate
