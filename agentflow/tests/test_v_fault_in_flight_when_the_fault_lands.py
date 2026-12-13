# -*- coding: utf-8 -*-
"""判据：fault 在某一转已经在飞时落盘，返回里要能说清「不是 fault 之后又起转」。

## 现场（`temp/probe-v-rounds` §4.1，`5634271d`）

同一份正文的并发 sibling 在 22:36:46 落了一条 fault；另一趟的第 3 转在 22:36:31
就已起跑、22:37:43 才跑完。这一转跑完才在 `vsigns.issue` 被
`sign_blocked_by_fault` 拦住（没有错签），代价是多花了一转（$0.009955）。

两件事必须分得开：

- fault 在起跑之前就到 ⇒ 第一转就停（后两转本来就不该花）；
- fault 在某一转已经在飞时到 ⇒ 那一转不能取消，只能在发签闸拦住。

改前 `blocked_by_fault` 两档都只报「同一份正文在发签前已被判过有毛病」，
读的人分不出是「漏洞」还是「在飞不可取消」。这一份钉的是：`review_passes[-1]`
多一格 `fault_in_flight`（时序读数），返回的 `reason` 在在飞那一档点名
「起跑 / fault / 跑完」三个时刻。

两条用例在同一文件里：

1. 正题：第 3 转在飞时写入 fault ⇒ `in_flight=True`，`reason` 说「已经在飞」，
   仍然 `terminal="rejected"`、不签发。
2. 反真空：fault 在第一转起跑之前就在盘上 ⇒ 同一格读成 `in_flight=False`，
   `reason` 不许说「已经在飞」；两档不折平，这一格才真的在量时序。
"""
from __future__ import annotations

import pathlib

from agentflow import proofregistry as PR
from agentflow import schema as S
from agentflow import secretary as SEC

from test_sign_fault_across_calls import _fault_row, _write_pending
from test_v_one_submission_is_three_rounds import _agent, _submit
from test_v_reviews_three_times_before_signing import (
    CLEAN_REPLY, PROOF, REL, SID, _ReviewSeam, _Seam, _axis, _put, _ws)

#: 在第三转的模型调用里写一条 fault（它的 `at` 落在这一转起跑之后、落行之前）。
FAULT_VID = "u-900001"


class _FaultOnThirdPass(_ReviewSeam):
    """第 3 次审阅调用（0 基下标 2）返回之前，把并发 sibling 的 fault 落到 pending 台账。"""

    def __init__(self, replies: list[str], on_third) -> None:
        super().__init__(replies)
        self._on_third = on_third

    def ask(self, prompt: str = "", **kw):  # noqa: ANN003 —— 与 _ReviewSeam 同形
        if len(self.prompts) == 2:
            self._on_third()
        return super().ask(prompt, **kw)


def _seam() -> _Seam:
    return _Seam({"v_reply_defect": [_axis(SEC.V_REPLY_CLEAN)] * 3})


def test_a_fault_landing_while_the_third_pass_is_in_flight_is_readable(tmp_path):
    """正题：fault 在第 3 转在飞时落盘 ⇒ 返回点名三个时刻，仍然不发签、不出签文件。"""
    st = _ws(tmp_path)
    _put(st)
    sha = PR.proof_sha(PROOF)
    review = _FaultOnThirdPass(
        [CLEAN_REPLY, CLEAN_REPLY, CLEAN_REPLY],
        lambda: _write_pending(st.root, "a" * 64, [
            _fault_row(vid=FAULT_VID, at=S.now_iso(), sha=sha,
                       call="concurrent-sibling", rel=REL)]))
    with _submit():
        got = _agent(st, review, _seam()).verify_proof(
            SID, proof_text=PROOF, proof_manuscript=REL)

    passes = list(got.get("review_passes") or [])
    assert review.asked() == 3, (
        f"这一趟只问了 {review.asked()} 次：fault 把后两转提前拦掉了 ⇒ 正题没造出来")
    assert len(passes) == 3, passes
    last = passes[-1]
    assert last.get("terminal") == "rejected", last
    reading = dict(last.get("fault_in_flight") or {})
    assert reading.get("in_flight") is True, (
        "第 3 转在 fault 落盘时已经在飞，`fault_in_flight` 却没读成真", reading)
    assert int(reading.get("pass") or 0) == 3, reading
    assert reading.get("pass_started_at") and reading.get("fault_at"), reading
    assert str(reading.get("pass_started_at")) <= str(reading.get("fault_at")), reading

    issuance = dict(got.get("sign_issuance") or {})
    assert issuance.get("issue") is False, issuance
    assert dict(issuance.get("blocked_by_fault") or {}).get("verification_id") == FAULT_VID, \
        issuance
    reason = str(got.get("reason") or "")
    assert "已经在飞" in reason, reason
    assert str(reading.get("fault_at")) in reason, reason
    assert "不是 fault 之后又起转" in reason, reason
    assert not (st.root / "out" / "vsigns" / f"{sha}.json").is_file(), \
        "被 fault 拦住的这一份正文写出了签文件"


def test_b_a_fault_that_landed_before_the_first_pass_does_not_claim_in_flight(tmp_path):
    """反真空：fault 在第一转起跑前就在盘上 ⇒ 同一格读成假，且不许说「已经在飞」。"""
    st = _ws(tmp_path)
    _put(st)
    sha = PR.proof_sha(PROOF)
    #: 一条远早于这一趟起跑时刻的 fault（真实时间在 2026-12-09 之后）。
    #: 落到另一条命题号下：它要拦的是同一份正文的发签（签名单位 = 稿路径 + 正文 sha），
    #: 而不是这条命题自己的「同一份正文已有终局判词 ⇒ 复用」短路 —— 后者会让这一趟
    #: 一次模型调用都不发，反真空就没有对象了。
    _write_pending(st.root, "b" * 64, [
        _fault_row(vid="u-900002", at="2026-11-28T13:58:40+08:00", sha=sha,
                   call="older-call", rel=REL, sid="000070")])
    review = _ReviewSeam([CLEAN_REPLY, CLEAN_REPLY, CLEAN_REPLY])
    with _submit():
        got = _agent(st, review, _seam()).verify_proof(
            SID, proof_text=PROOF, proof_manuscript=REL)

    passes = list(got.get("review_passes") or [])
    assert review.asked() == 1, (
        f"盘上早就有 fault，这一趟却问了 {review.asked()} 转 ⇒ 反真空没造出来")
    assert passes and passes[-1].get("terminal") == "rejected", passes
    reading = dict(passes[-1].get("fault_in_flight") or {})
    assert reading.get("in_flight") is False, (
        "fault 在起跑之前就在盘上，却被读成「在飞」⇒ 这一格量的不是时序", reading)
    reason = str(got.get("reason") or "")
    assert "已经在飞" not in reason, reason
