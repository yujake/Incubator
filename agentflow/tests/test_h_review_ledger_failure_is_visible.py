# -*- coding: utf-8 -*-
"""H 的逐轮审校台账 / h-resubmit 义务写失败必须如实报出来（role-fghv #4）。

改前 `review_document` / `verify_fixes` 把 `hreviews.record_round`（本身用
`checked=False` 回报写失败，不抛）与 `obligations.record_h_verdict` 整体包在
`try/except Exception: pass` 里，且不读 `record_round` 的返回值 ⇒ 台账没写成或义务
没落成，在返回值与 `reason` 里一个字都不出现。这里钉正控（失败进 reason）+ 反真空
（成功时不许乱报）。
"""
from __future__ import annotations

import pathlib

from agentflow import hreviews as HR
from agentflow import obligations as OBL
from agentflow.tools import review_tools as RV

from test_h_review_loop_is_f_pair import _store


def test_record_round_false_is_reported_in_the_review_reason(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    st = _store(tmp_path, verdict="")
    monkeypatch.setattr(
        HR, "record_round",
        lambda *a, **kw: {"checked": False, "path": "out/report/h-review-ledger.jsonl",
                          "reason": "探针：台账父目录被占"})
    out = RV.review_document(st, "0001", dependencies=[], actor="agent-H")
    assert out.get("checked") is True, out
    assert "逐轮审校台账没写成" in str(out.get("reason")), out
    assert "探针：台账父目录被占" in str(out.get("reason")), out


def test_record_round_exception_is_reported_in_the_verify_fixes_reason(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    st = _store(tmp_path, verdict="")

    def boom(*a, **kw):
        raise RuntimeError("探针：hreviews 读不出来")

    monkeypatch.setattr(HR, "record_round", boom)
    out = RV.verify_fixes(st, "0001", round_no=2, dependencies=[])
    assert "逐轮审校台账没跑成" in str(out.get("reason")), out
    assert "探针：hreviews 读不出来" in str(out.get("reason")), out


def test_obligation_failure_is_reported_in_the_review_reason(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    st = _store(tmp_path, verdict="")

    def boom(*a, **kw):
        raise RuntimeError("探针：义务写不进去")

    monkeypatch.setattr(OBL, "record_h_verdict", boom)
    out = RV.review_document(st, "0001", dependencies=[], actor="agent-H")
    assert "h-resubmit 义务没落成" in str(out.get("reason")), out
    assert "探针：义务写不进去" in str(out.get("reason")), out


def test_successful_review_does_not_claim_a_ledger_failure(tmp_path: pathlib.Path) -> None:
    """正控：正常路径既落台账行，也不出现「没写成 / 没落成」的告警（反真空另一半）。"""
    st = _store(tmp_path, verdict="")
    out = RV.review_document(st, "0001", dependencies=[], actor="agent-H")
    assert "逐轮审校台账没写成" not in str(out.get("reason")), out
    assert "逐轮审校台账没跑成" not in str(out.get("reason")), out
    assert "h-resubmit 义务没落成" not in str(out.get("reason")), out
    assert any(int(r.get("round") or 0) == int(out.get("round") or 0)
               for r in (HR.read_rounds(st.root).get("rows") or [])), out
