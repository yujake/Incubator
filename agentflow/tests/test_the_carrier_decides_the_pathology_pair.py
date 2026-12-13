# -*- coding: utf-8 -*-
"""判据：病态判据按载体配对 —— 同一份正文、不同稿，不算同一条「签后 fault」。

## 现场（真机 `projects/my-research-4`，2026-12-13）

06:08:37 B 的一次被受控拒收的登记把 `manuscripts/F/f-proof-000010.md` 的 `## 证明` 正文
（sha `01f0cafa…`）写进了 `manuscripts/B/b-proof-000043.md`；06:13:15 V 对 B 那份稿
判「有毛病」，产品按 sha 把 F 那份稿的签撤了，收工门又按"签的时刻 < fault 的时刻"
读成「先签后判」。签钉的是文件（`artifact_path`），fault 钉的是它审的那份稿。

## 两组判据

| # | 正控 | 反真空 |
|---|---|---|
| a | F 稿的签 + B 稿的 fault（同 sha、fault 更晚）⇒ `sign_then_fault_scar.blocker` 为空、`pairing=different`、那条 fault 进 `other_carrier_faults`；`sign_pathology` 不判病态；收工门不拦 | 同一份稿上的签 + fault ⇒ 仍必须判病态并拦（b） |
| b | 同一份稿先签后判 fault ⇒ `blocker=sign_then_fault`、`sign_pathology.state=sign_then_fault`、收工门拦住 | 把 `v_carrier.pairing` 打成恒 `same` ⇒ a 又变回病态 |
| c | 撤签按载体收手：`withdraw_sign_for_fault` 对"另一份稿上的 fault"返回 `carrier_mismatch` 且不写签文件 | 把配对摘掉 ⇒ 同一笔会真的撤掉那份 F 签 |
| d | 短路口与病态口读同一判据：把 `v_carrier.pairing` 打成恒 `same` ⇒ 两处同时改口 | —— |
"""
from __future__ import annotations

import json
import pathlib

from agentflow import v_carrier as VC
from agentflow import verifications as VR
from agentflow import vsigns as VS

from test_closing_gate import _gate, _good
from test_sign_fault_across_calls import _fault_row, _write_pending

SHA = "f" * 64
F_REL = "manuscripts/F/f-proof-000010.md"
B_REL = "manuscripts/B/b-proof-000043.md"
SIGN_AT = "2026-12-12T12:21:27+08:00"
FAULT_AT = "2026-12-13T06:13:15+08:00"


def _ws(tmp_path: pathlib.Path) -> pathlib.Path:
    root = tmp_path / "ws"
    (root / "out" / "vsigns").mkdir(parents=True)
    (root / "verifications" / "pending").mkdir(parents=True)
    return root


def _sign(root: pathlib.Path, *, rel: str = F_REL, sha: str = SHA) -> None:
    doc = {"artifact_sha": sha, "artifact_path": rel, "verdict": "成立",
           "at": SIGN_AT, "streak": 3, "need": 3,
           "ledger": f"verifications/pending/{sha}.jsonl#u-000001",
           "passes": [{"verification_id": "u-000001", "at": SIGN_AT,
                       "proof_sha256": sha, "review_call": "clean-sibling",
                       "review_pass": 1}]}
    path = VS.sign_path(root, sha)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, ensure_ascii=False, sort_keys=True) + "\n",
                    encoding="utf-8", newline="\n")


def _fault(root: pathlib.Path, *, rel: str = B_REL, sha: str = SHA,
           vid: str = "u-900777") -> dict:
    row = _fault_row(vid=vid, at=FAULT_AT, sha=sha, call="resign-43", rel=rel,
                     defect_step=9, sid="000169")
    _write_pending(root, sha, [row])
    return row


# ============================================================ a：不同稿 ⇒ 不配对
def test_a_a_fault_on_another_carrier_is_not_this_signs_pathology(tmp_path):
    """正控：F 稿的签 + B 稿的 fault（同 sha）⇒ 不算同一条病态。"""
    root = _ws(tmp_path)
    _sign(root, rel=F_REL)
    _fault(root, rel=B_REL)

    got = VR.sign_then_fault_scar(root, SHA)
    assert got.get("checked") is True, got
    assert got.get("found") is True, got
    assert not got.get("blocker"), got
    assert got.get("pairing") == VC.CARRIER_DIFFERENT, got
    assert got.get("carrier") == F_REL, got
    one = (got.get("other_carrier_faults") or [{}])[0]
    assert one.get("carrier") == B_REL, one
    assert one.get("verification_id") == "u-900777", one
    assert "另一份稿" in str(got.get("why") or ""), got

    patho = VS.sign_pathology(root, SHA)
    assert patho.get("pathological") is False, patho
    assert patho.get("state") == "clean", patho


def test_a2_pairing_the_same_carrier_brings_the_pathology_back(tmp_path, monkeypatch):
    """反真空：把 `v_carrier.pairing` 打成恒 `same` ⇒ 同一份夹具又变回病态。"""
    root = _ws(tmp_path)
    _sign(root, rel=F_REL)
    _fault(root, rel=B_REL)
    monkeypatch.setattr(VC, "pairing",
                        lambda **kw: {"state": VC.CARRIER_SAME, "sign": "",
                                      "row": "", "paired": True, "why": "反真空"})

    got = VR.sign_then_fault_scar(root, SHA)
    assert got.get("blocker") == "sign_then_fault", got
    assert VS.sign_pathology(root, SHA).get("pathological") is True


# ============================================================ b：同一稿 ⇒ 仍拦
def test_b_a_fault_on_the_same_carrier_is_still_a_pathology(tmp_path):
    """反真空（不许误放）：同一份稿先签、后判 fault ⇒ 仍判病态。"""
    root = _ws(tmp_path)
    _sign(root, rel=B_REL)
    _fault(root, rel=B_REL)

    got = VR.sign_then_fault_scar(root, SHA)
    assert got.get("blocker") == "sign_then_fault", got
    assert got.get("pairing") == VC.CARRIER_SAME, got
    patho = VS.sign_pathology(root, SHA)
    assert patho.get("pathological") is True, patho
    assert patho.get("state") == "sign_then_fault", patho


# ============================================================ c：撤签按载体收手
def test_c_withdrawal_refuses_a_fault_on_another_carrier(tmp_path):
    """正控：另一份稿上的 fault 不许撤这一签（`carrier_mismatch`，签文件一个字节不动）。"""
    root = _ws(tmp_path)
    _sign(root, rel=F_REL)
    row = _fault(root, rel=B_REL)
    before = VS.sign_path(root, SHA).read_bytes()

    got = VS.withdraw_sign_for_fault(root, proof_sha=SHA, fault=row)
    assert got.get("found") is True, got
    assert got.get("written") is False, got
    assert got.get("state") == "carrier_mismatch", got
    assert VS.sign_path(root, SHA).read_bytes() == before
    doc = json.loads(before.decode("utf-8"))
    assert not doc.get("withdrawn"), doc


def test_c2_without_the_pairing_the_f_sign_would_be_withdrawn(tmp_path, monkeypatch):
    """反真空：把 `v_carrier.pairing` 打成恒 `same` ⇒ 同一笔真的撤掉那份签。"""
    root = _ws(tmp_path)
    _sign(root, rel=F_REL)
    row = _fault(root, rel=B_REL)
    monkeypatch.setattr(VC, "pairing",
                        lambda **kw: {"state": VC.CARRIER_SAME, "sign": "",
                                      "row": "", "paired": True, "why": "反真空"})

    got = VS.withdraw_sign_for_fault(root, proof_sha=SHA, fault=row)
    assert got.get("written") is True, got
    doc = json.loads(VS.sign_path(root, SHA).read_text(encoding="utf-8"))
    assert doc.get("withdrawn") is True, doc
    # 撤签证据里记着那条 fault 审的是哪份稿（可反查"撤的是不是同一份"）。
    cell = dict(doc.get("withdrawn_by_fault") or {})
    assert cell.get("manuscript") == B_REL, cell


# ============================================================ d：两处读同一判据
def test_d_the_short_circuit_reads_the_same_pairing(tmp_path, monkeypatch):
    """短路口与病态口共用 `v_carrier.pairing`：改一处判据，两处同时改口。

    不桩时：那条 fault 盖在另一份稿上 ⇒ 病态口不拦（`state=clean`），短路口按
    "签盖不到这一份稿"读（`covers_manuscript=False`，照常判）。
    桩成恒 `same` 时：病态口立刻拦，短路口也立刻改口成 `sign_then_fault`
    （同一个 `sign_pathology` ⇒ 同一份判据）。
    """
    root = _ws(tmp_path)
    _sign(root, rel=F_REL)
    _fault(root, rel=B_REL)

    short = VR.issued_sign_short_circuit(root, sha=SHA, manuscript_rel=B_REL)
    assert short.get("found") is False, short
    assert short.get("covers_manuscript") is False, short
    assert short.get("state") != "sign_then_fault", short
    assert VS.sign_pathology(root, SHA).get("state") == "clean"

    monkeypatch.setattr(VC, "pairing",
                        lambda **kw: {"state": VC.CARRIER_SAME, "sign": "",
                                      "row": "", "paired": True, "why": "反真空"})
    both = VR.issued_sign_short_circuit(root, sha=SHA, manuscript_rel=B_REL)
    assert both.get("found") is False, both
    assert both.get("state") == "sign_then_fault", both
    assert VR.sign_then_fault_scar(root, SHA).get("blocker") == "sign_then_fault"


# ============================================================ e：收工门那一格
def test_e_the_closing_gate_does_not_block_a_cross_carrier_pair(tmp_path):
    """收工门：F 签 + B 稿 fault ⇒ 没有 sign_then_fault blocker；B 稿的缺陷按「待修」读。

    这一条同时钉住两件事：病态对被正确拆开（不再拿 F 的签当病态），而 B 稿上那条真的
    缺陷仍然看得见 —— 它是「待修」（`blocked_pending_fix` + `pending_fix.unopened`），
    不是被这一次配对改动顺手抹掉了。
    """
    st, report = _good(tmp_path)
    root = pathlib.Path(st.root)
    _sign(root, rel=F_REL)
    _fault(root, rel=B_REL)

    rep = _gate(st, report)
    codes = [f.code for f in rep.findings]
    assert "sign_then_fault" not in codes, codes
    got = dict(rep.readings.get("sign_then_fault") or {})
    assert got.get("count") == 0, got
    assert rep.status.get("acceptance") == "blocked_pending_fix", rep.status
    pending = dict(rep.readings.get("pending_fix") or {})
    assert [str(x.get("manuscript") or "") for x in (pending.get("unopened") or [])] \
        == [B_REL], pending
