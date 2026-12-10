# -*- coding: utf-8 -*-
"""「按号记账」那一支的判据问的是编号台账，不是合并视图（2026-12-10，真机 063 被拒）。

## 现场（`temp/reanchor063/REPORT.md` §6 根因 2，逐字读数）

`projects/my-research-2` 的 `stmt:000063`：

- `verifications/000063.jsonl` 只有两行：v-000001（sha 619d3be2…，fault/proof）、
  v-000002（sha 699e7131…，fault/statement）；
- 现行正文 `ab82ef…` 的三票住在 `verifications/pending/ab82ef….jsonl`
  （u-000007/8/9，2026-12-08 审出，已签 3/3），并且在 2026-12-10T14:33:31
  被 `fix-inherited-drift` 认领给了 000063（行上 `statement_id` / `stmt_id` / `claimed_at`）；
- 于是「认领有了、编号台账没有」：`_ledger_row_for_sha`（合并视图）读得到 u-000009，
  `signed_id` 非空 ⇒ `verify_proof` 的「按号记账」那一支被跳过 ⇒ 编号台账永远没有
  v-000003/4/5 ⇒ B 的 `statement_scope_gate` 看到 v-000002 仍 blocked ⇒ 收录被拒。

## 判据（a / b / c，每条都是改前红、改后绿；c 是反真空）

| # | 造什么 | 期望 |
|---|---|---|
| a | pending 三票已认领给本条命题，而编号台账 0 行覆盖这一版正文 | 仍走「记账」支：编号台账落 3 行（同一趟、轮号 1..3）、`reason != already_signed`、`verification_id` 以 `v-` 开头；模型一次都没再问 |
| b | a 之后再送一次（编号台账已有覆盖行） | 仍 `already_signed`、编号台账不增行、pending 行不改（反真空：不许每次送审都重复记账） |
| c | 把判据改回合并视图（`numbered_ledger_row_for_sha` 换回 `_ledger_row_for_sha`） | a 的形态回来：`already_signed`、`verification_id` 是 `u-` 前缀、编号台账仍 0 行 |

## 这些替身量的是什么

V 的审阅缝（`_ReviewSeam`）交预置回复并计数；秘书的缝（`_Seam`）按 note 回预置 JSON。
它们证明"这条链会不会自己再问一次、行落在哪"，不证明模型的判断质量。零真机模型。
"""
from __future__ import annotations

import json
import pathlib

import pytest

from agentflow import verifications as VR
from agentflow import vsigns as VS
from agentflow.agent_v import core as VC

import test_v_reviews_three_times_before_signing as T3
from test_v_reviews_three_times_before_signing import (
    CLEAN_REPLY,
    REL,
    SID,
    _ReviewSeam,
    _Seam,
    _axis,
    _secretary,
    _ws,
)
from test_v_signed_claim_and_scope_retraction import (
    _numbered_rows,
    _pending_rows,
    _register_the_signed_body,
    _signed_then_registered,
)
from _proof_manuscript_fixture import write_proof_manuscript

from agentflow import secretary as SEC
from agentflow.agent_v import AgentV


# ------------------------------------------------------------------ 夹具


def _sha_of_current_body() -> str:
    """这一版正文的 sha（与 `_signed_then_registered` 签的那一份同一个）。"""
    from test_v_reviews_three_times_before_signing import PROOF

    return VR.text_sha(PROOF)


def _claim_without_numbering(st) -> dict:
    """把 pending 那一签认领给本命题，编号台账仍然 0 行（063 的半状态）。

    认领走唯一写口 `vsigns.bind_pending_claim`（B 收录时用的也是它）：只回写
    `statement_id` / `stmt_id` / `claimed_at`，不往编号台账落任何行。
    """
    sha = _sha_of_current_body()
    got = VR.pending_sign(st.root, proof_shas=(sha,))
    assert got.get("found") is True, got
    claim = {
        "ledger": str(got.get("ledger") or ""),
        "verification_id": str(dict(got.get("row") or {}).get("verification_id") or ""),
        "proof_sha256": sha,
        "object_sha256": str(dict(got.get("row") or {}).get("object_sha256") or ""),
        "manuscript": REL,
    }
    bound = VS.bind_pending_claim(st.root, claim=claim, statement_id=SID,
                                  manuscript_path=REL)
    assert bound.get("checked") is True and bound.get("bound") is True, bound
    # 半状态成立：pending 已认领、编号台账仍是 0 行。
    pending = _pending_rows(st)
    assert {str(r.get("statement_id") or "") for r in pending} == {SID}, pending
    assert _numbered_rows(st) == [], _numbered_rows(st)
    return claim


def _claimed_then_registered(tmp_path: pathlib.Path):
    """063 的形状：先签出 3/3（pending 三票）、再登记命题行、再把那三票认领给它。"""
    st, agent, review, rel = _signed_then_registered(tmp_path)
    claim = _claim_without_numbering(st)
    return st, agent, review, rel, claim


# ------------------------------------------------------------------ a 正控


def test_a_claimed_pending_with_no_numbered_row_is_still_put_on_the_ledger(
        tmp_path: pathlib.Path) -> None:
    """a：已认领 + 编号台账无覆盖行 ⇒ 仍走「记账」支，编号台账落 3 行。"""
    st, agent, review, rel, _claim = _claimed_then_registered(tmp_path)
    asked_before = review.asked()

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
        assert str(row.get("proof_sha256")) == _sha_of_current_body(), row
        assert row.get("review_scope") == "claimed_pending", row
        assert dict(row.get("secretary_judge") or {}).get("axis") == "clean", row
    # 记账不是重判：模型一次都没再问。
    assert review.asked() == asked_before, (
        f"记账那一趟又问了 {review.asked() - asked_before} 次模型")
    # 编号台账上这一版读成 signed 3/3。
    from test_v_reviews_three_times_before_signing import PROOF

    standing = VR.review_standing(st.root, statement_id=SID, proof_text=PROOF, proof_no=1)
    assert standing.get("state") == "signed", standing


# ------------------------------------------------------------------ b 幂等


def test_b_a_numbered_cover_row_keeps_already_signed_and_adds_nothing(
        tmp_path: pathlib.Path) -> None:
    """b：编号台账已有覆盖行 ⇒ 仍 already_signed、不重复记账。"""
    st, agent, review, rel, _claim = _claimed_then_registered(tmp_path)
    first = agent.verify_proof(statement_id=SID, proof_manuscript=rel)
    assert first.get("reason") != "already_signed", first
    numbered_before = _numbered_rows(st)
    pending_before = _pending_rows(st)
    asked_before = review.asked()

    again = agent.verify_proof(statement_id=SID, proof_manuscript=rel)

    assert again.get("checked") is True, again
    assert again.get("reason") == "already_signed", again
    assert str(again.get("verification_id") or "").startswith("v-"), again
    assert _numbered_rows(st) == numbered_before, "第二趟又记了行（重复记账）"
    assert _pending_rows(st) == pending_before, "第二趟又改了 pending 行"
    assert review.asked() == asked_before, "第二趟又问模型了"


# ------------------------------------------------------------------ c 反真空


def test_c_reverting_to_the_merged_view_turns_a_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """c：把判据改回合并视图（`_ledger_row_for_sha`）⇒ a 的形态回来、a 必红。"""
    st, agent, review, rel, _claim = _claimed_then_registered(tmp_path)
    monkeypatch.setattr(
        VR, "numbered_ledger_row_for_sha",
        lambda root, sid, sha: VC._ledger_row_for_sha(root, sid, sha))

    got = agent.verify_proof(statement_id=SID, proof_manuscript=rel)

    assert got.get("reason") == "already_signed", got
    assert str(got.get("verification_id") or "").startswith("u-"), got
    assert _numbered_rows(st) == [], (
        "合并视图那一版判据仍落了编号台账行 ⇒ 反真空没接上（这一支本来就该被跳过）")
    assert review.asked() == int(VR.SIGN_STREAK_NEED), "短接那一趟问了模型"
