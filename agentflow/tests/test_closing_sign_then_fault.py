# -*- coding: utf-8 -*-
"""判据：收工门逐 sha 拦「签之后同 sha 又落了站得住的 fault」（FC-27，2026-12-09）。

提案见 `temp/probe-signfix/FC27_PROPOSAL.md`；材料在
`verifications.sign_then_fault_scars`（非 FC-27）。

两条：
- 正控：好工作区先绿；plant 一份签 + 同 sha 更晚的一条站得住 fault ⇒
  `machine_pass` 变假、`readings["sign_then_fault"]` 有逐条风险、blocker 点名
  sha / 签时刻 / fault 时刻 / defect_step；
- 反真空：把 `_check_sign_then_fault` 摘成空函数 ⇒ 同一个夹具又绿，
  `readings` 里不再有这一格。只证明"绿是这一格给的"，不证明别的格。
"""
from __future__ import annotations

import json
import pathlib

from agentflow import closing as CL
from agentflow import vsigns as VS

from test_closing_gate import _gate, _good
from test_sign_fault_across_calls import _fault_row, _write_pending

#: 与真机同形：签先落、fault 后到。
SIGN_SHA = "c" * 64
REL = "manuscripts/F/f-proof-000001.md"
SIGN_AT = "2026-12-09T11:00:00+08:00"
FAULT_AT = "2026-12-09T12:00:00+08:00"


def _plant_sign_then_fault(st) -> None:
    """一份正式的签文件 + 同 sha 更晚的一条 fault（两条都按产品读侧的形状落盘）。"""
    root = pathlib.Path(st.root)
    doc = {
        "artifact_sha": SIGN_SHA,
        "artifact_path": REL,
        "verdict": "成立",
        "at": SIGN_AT,
        "streak": 3,
        "need": 3,
        "ledger": f"verifications/pending/{SIGN_SHA}.jsonl#u-000001",
        "passes": [
            {"verification_id": "u-000001", "at": SIGN_AT,
             "proof_sha256": SIGN_SHA, "review_call": "clean-sibling",
             "review_pass": 1},
        ],
    }
    path = VS.sign_path(root, SIGN_SHA)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, ensure_ascii=False, sort_keys=True) + "\n",
                    encoding="utf-8", newline="\n")
    _write_pending(root, SIGN_SHA, [
        _fault_row(vid="u-900001", at=FAULT_AT, sha=SIGN_SHA,
                   call="late-sibling", rel=REL)])


def test_a_sign_then_fault_turns_the_gate_red_with_the_risk_list(tmp_path):
    """正控：签 + fault ⇒ 门不绿，风险清单逐条给 sha / 两个时刻 / 步号。"""
    st, report = _good(tmp_path)
    base = _gate(st, report)
    assert base.machine_pass is True, base.to_dict()

    _plant_sign_then_fault(st)
    rep = _gate(st, report)
    assert rep.machine_pass is False, rep.to_dict()
    codes = [f.code for f in rep.blockers]
    assert "sign_then_fault" in codes, [f.to_dict() for f in rep.findings]

    got = dict(rep.readings.get("sign_then_fault") or {})
    assert got.get("checked") is True, got
    assert got.get("count") == 1, got
    one = dict((got.get("blockers") or [])[0])
    assert one.get("sha") == SIGN_SHA, one
    assert str(one.get("sign_at")) < str(one.get("last_fault_at")), one
    fault = dict(one.get("fault") or {})
    assert fault.get("defect_step") == 7, fault

    detail = next(str(f.detail) for f in rep.blockers if f.code == "sign_then_fault")
    assert SIGN_SHA[:12] in detail, detail
    assert SIGN_AT in detail and FAULT_AT in detail, detail
    assert "defect_step=7" in detail, detail


def test_b_closing_repairs_the_pair_and_is_idempotent(tmp_path):
    """收工这一格先自动撤签：`repaired=1` + 留痕；第二次收工 `repaired=0`。"""
    st, report = _good(tmp_path)
    _plant_sign_then_fault(st)

    rep = _gate(st, report)
    got = dict(rep.readings.get("sign_then_fault") or {})
    assert got.get("repaired") == 1, got
    repair = dict(got.get("repair") or {})
    assert repair.get("repaired") == 1 and repair.get("failed") == 0, repair
    doc = json.loads(VS.sign_path(pathlib.Path(st.root), SIGN_SHA)
                     .read_text(encoding="utf-8"))
    assert doc.get("withdrawn") is True, doc
    assert doc.get("contested") is True, doc
    assert str(doc.get("withdrawn_reason") or "").startswith("late_fault#"), doc
    assert any(f.code == "sign_then_fault_repaired" for f in rep.findings), \
        [f.to_dict() for f in rep.findings]
    # 病态仍在风险清单里（已撤的签仍进 blockers），交付仍不绿。
    assert rep.machine_pass is False, rep.to_dict()
    assert got.get("unrepaired") == 0, got

    again = _gate(st, report)
    got2 = dict(again.readings.get("sign_then_fault") or {})
    assert got2.get("repaired") == 0, got2
    assert int(dict(got2.get("repair") or {}).get("already") or 0) == 1, got2
    assert got2.get("count") == 1, got2


def test_a2_without_the_check_the_same_fixture_is_green_again(tmp_path, monkeypatch):
    """反真空：把这一格摘成空函数 ⇒ 同一个夹具又绿，读数里也没有这一格。"""
    st, report = _good(tmp_path)
    _plant_sign_then_fault(st)
    monkeypatch.setattr(CL, "_check_sign_then_fault", lambda *a, **kw: None)
    rep = _gate(st, report)
    assert rep.machine_pass is True, rep.to_dict()
    assert "sign_then_fault" not in rep.readings, sorted(rep.readings)
    assert "sign_then_fault" not in [f.code for f in rep.findings], \
        [f.to_dict() for f in rep.findings]
