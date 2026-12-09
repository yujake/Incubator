# -*- coding: utf-8 -*-
"""判据：同一 sha 的「签 + 更晚 fault」是病态 —— 三处读口统一拒认、显式报病态。

业主 2026-12-09 裁定：「sign then fault 是病态的」⇒ 这个共存状态本身不该存在。
本文件钉四件事（每条都带反真空）：

| # | 正控 | 反真空（摘掉那一改必须红） |
|---|---|---|
| a | B 收录（`bits_after_sign`）对病态行 `applied=False, state=sign_then_fault` | 把 `sign_then_fault_scar` 打成空 ⇒ 同一行又 `applied=True` |
| b | V 的三处读口（`sign_reading` / `manuscript_sign_standing` / `issued_sign_short_circuit`）都不报 signed | 同 a：把病态判据摘掉 ⇒ 三处又读成 signed |
| c | 交付侧（`review_standing` / `proof_review_gap`）不把病态签当背书 | 同 a：摘掉病态判据 ⇒ `proof_review_gap.ok=True` |
| d | 自动修复幂等：第一遍 `repaired=1`、第二遍 `repaired=0`，留痕只一行 | 把撤签摘掉 ⇒ 每一遍都 `failed`（病态仍在） |
| e | 数据侧扫描判红并给修复命令；修完之后 `unrepaired=0` | 没有签 / 没有 fault 的工作区 `state=clean`（不误伤） |

「病态：签+fault」是一档独立读数：既不是「已签」，也不是「未签」。读侧必须逐字
写出这句话（`why` 以它开头），并把这一对留在 `sign_then_fault_scars` 里。
"""
from __future__ import annotations

import json
import pathlib

from agentflow import papermapping as PM
from agentflow import proofregistry as PR
from agentflow import verifications as VR
from agentflow import vsigns as VS

from test_sign_fault_across_calls import _fault_row, _write_pending
from test_v_reviews_three_times_before_signing import PROOF as REG_PROOF
from test_v_reviews_three_times_before_signing import REL as REG_REL
from test_v_reviews_three_times_before_signing import SID
from test_v_sign_then_fault_is_revoked import _signed_registered, _unregistered_sign
from test_v_unregistered_manuscript_review import PROOF as UPROOF
from test_v_unregistered_manuscript_review import REL as UREL

#: 晚于签（夹具把签的 `at` 钉在 2026-12-09T14:00:00+08:00）。
LATE_AT = "2099-01-01T00:00:00+08:00"
PATHOLOGY = "病态：签+fault"


def _late_fault(root, *, sha: str, rel: str, vid: str = "u-900777",
                key: str = "f" * 64) -> None:
    """同 sha 更晚一条站得住的 fault（产品读侧的形状：pending 台账一行）。"""
    _write_pending(pathlib.Path(root), key, [
        _fault_row(vid=vid, at=LATE_AT, sha=sha, call="late-sibling", rel=rel)])


def _bits_of(st) -> dict:
    return dict(dict(st.rows("statements")[0]).get("bits") or {})


# ============================================================ a：B 收录拒认

def test_a_b_ingest_refuses_a_sign_then_fault_row(tmp_path):
    """同 sha 先签、后 fault ⇒ `bits_after_sign` 不写第 3 位（reviewed 保持假）。"""
    st = _signed_registered(tmp_path)
    sha = PR.proof_sha(REG_PROOF)
    _late_fault(st.root, sha=sha, rel=REG_REL)

    _new, got = VS.bits_after_sign(
        _bits_of(st), root=st.root, proof_text=REG_PROOF, statement_id=SID,
        proof_no=1, kind="theorem", store=st, manuscript_path=REG_REL)
    assert got.get("applied") is False, got
    assert got.get("state") == "sign_then_fault", got
    assert got.get("code") == "sign_then_fault", got
    assert PATHOLOGY in str(got.get("why") or ""), got


def test_a2_without_the_pathology_reading_b_would_ingest_it(tmp_path, monkeypatch):
    """反真空：把 `sign_then_fault_scar` 打成空 ⇒ 同一份签又被认成 `applied=True`。"""
    st = _signed_registered(tmp_path)
    sha = PR.proof_sha(REG_PROOF)
    monkeypatch.setattr(VR, "sign_then_fault_scar",
                        lambda *a, **kw: {"checked": True, "found": True,
                                          "blocker": "", "already_withdrawn": False,
                                          "why": "反真空：病态判据被摘掉"})
    _late_fault(st.root, sha=sha, rel=REG_REL)
    _new, got = VS.bits_after_sign(
        _bits_of(st), root=st.root, proof_text=REG_PROOF, statement_id=SID,
        proof_no=1, kind="theorem", store=st, manuscript_path=REG_REL)
    assert got.get("applied") is True, got


# ============================================================ b：V 的三处读口

def test_b_the_three_v_readers_say_pathological_not_signed(tmp_path, monkeypatch):
    """签 + 同 sha 更晚 fault ⇒ 三处读口都不报「已签」，逐字报「病态：签+fault」。"""
    st, signed_text, _sign_bytes = _unregistered_sign(tmp_path)
    sha = PR.proof_sha(UPROOF)
    _late_fault(st.root, sha=sha, rel=UREL)

    reading = VS.sign_reading(st.root, proof_text=UPROOF, manuscript_path=UREL)
    assert reading.get("state") == "sign_then_fault", reading
    assert reading.get("checked") is True, reading
    assert PATHOLOGY in str(reading.get("why") or ""), reading

    standing = VS.manuscript_sign_standing(
        signed_text, proof_sha=sha, manuscript_path=UREL, root=st.root)
    assert standing.get("state") == "sign_then_fault", standing
    assert PATHOLOGY in str(standing.get("why") or ""), standing

    short = VR.issued_sign_short_circuit(st.root, sha=sha, manuscript_rel=UREL)
    assert short.get("found") is False, short
    assert short.get("state") == "sign_then_fault", short
    assert PATHOLOGY in str(short.get("why") or ""), short


def test_b2_without_the_pathology_reading_the_three_readers_say_signed(
        tmp_path, monkeypatch):
    """反真空：三处读口的「不报 signed」是病态判据给的。"""
    st, signed_text, _sign_bytes = _unregistered_sign(tmp_path)
    sha = PR.proof_sha(UPROOF)
    monkeypatch.setattr(VR, "sign_then_fault_scar",
                        lambda *a, **kw: {"checked": True, "found": True,
                                          "blocker": "", "already_withdrawn": False,
                                          "why": "反真空：病态判据被摘掉"})
    _late_fault(st.root, sha=sha, rel=UREL)

    assert VS.sign_reading(st.root, proof_text=UPROOF, manuscript_path=UREL).get(
        "state") == "signed"
    assert VS.manuscript_sign_standing(
        signed_text, proof_sha=sha, manuscript_path=UREL, root=st.root).get(
        "state") == "signed"
    assert VR.issued_sign_short_circuit(
        st.root, sha=sha, manuscript_rel=UREL).get("found") is True


# ============================================================ c：交付侧不背书

def test_c_delivery_readers_do_not_treat_a_pathological_sign_as_backing(tmp_path):
    """`review_standing` / `proof_review_gap` 都不把病态签当背书。"""
    st = _signed_registered(tmp_path)
    sha = PR.proof_sha(REG_PROOF)
    _late_fault(st.root, sha=sha, rel=REG_REL)

    standing = VR.review_standing(st.root, statement_id=SID, proof_text=REG_PROOF)
    assert standing.get("state") == "sign_then_fault", standing
    assert standing.get("ok") is False, standing

    row = dict(st.rows("statements")[0])
    gap = VR.proof_review_gap(st.root, row)
    assert gap.get("ok") is False, gap
    assert gap.get("state") == "sign_then_fault", gap
    assert gap.get("blocker") == "sign_then_fault", gap
    assert PATHOLOGY in str(gap.get("why") or ""), gap


def test_c2_without_the_pathology_reading_the_delivery_reader_says_signed(
        tmp_path, monkeypatch):
    """反真空：把病态判据摘掉 ⇒ `proof_review_gap` 又回到有凭据。"""
    st = _signed_registered(tmp_path)
    sha = PR.proof_sha(REG_PROOF)
    monkeypatch.setattr(VR, "sign_then_fault_scar",
                        lambda *a, **kw: {"checked": True, "found": True,
                                          "blocker": "", "already_withdrawn": False,
                                          "why": "反真空：病态判据被摘掉"})
    _late_fault(st.root, sha=sha, rel=REG_REL)
    row = dict(st.rows("statements")[0])
    gap = VR.proof_review_gap(st.root, row)
    assert gap.get("ok") is True, gap
    assert not gap.get("blocker"), gap


# ============================================================ f：论文引用那一格

def test_f_the_paper_column_does_not_call_a_pathological_sign_signed(tmp_path):
    """论文对应表的「V 签」那一格：病态签落「未通过」，不许印成「已签」。"""
    st = _signed_registered(tmp_path)
    sha = PR.proof_sha(REG_PROOF)
    _late_fault(st.root, sha=sha, rel=REG_REL)
    row = dict(st.rows("statements")[0])
    standing = VR.review_standing(st.root, statement_id=SID, proof_text=REG_PROOF)
    assert standing.get("state") == "sign_then_fault", standing
    cell = PM.reviewed_cell(row, 1, review_ledger=PM.REVIEW_LEDGER_PRESENT,
                            standing=standing)
    assert cell == PM.REVIEWED_NOT_PASSED, cell


def test_f2_without_the_pathology_reading_the_paper_column_says_signed(
        tmp_path, monkeypatch):
    """反真空：病态判据被摘掉 ⇒ 同一行又印成「已签（判决：成立）」。"""
    st = _signed_registered(tmp_path)
    sha = PR.proof_sha(REG_PROOF)
    monkeypatch.setattr(VR, "sign_then_fault_scar",
                        lambda *a, **kw: {"checked": True, "found": True,
                                          "blocker": "", "already_withdrawn": False,
                                          "why": "反真空：病态判据被摘掉"})
    _late_fault(st.root, sha=sha, rel=REG_REL)
    row = dict(st.rows("statements")[0])
    standing = VR.review_standing(st.root, statement_id=SID, proof_text=REG_PROOF)
    cell = PM.reviewed_cell(row, 1, review_ledger=PM.REVIEW_LEDGER_PRESENT,
                            standing=standing)
    assert cell.startswith(PM.REVIEWED_SIGNED), cell


# ============================================================ d：自动修复幂等
def test_d_repair_withdraws_once_and_leaves_one_trace(tmp_path):
    """第一遍撤签 + 留痕；第二遍幂等（`repaired=0`），留痕只有一行。"""
    st = _signed_registered(tmp_path)
    sha = PR.proof_sha(REG_PROOF)
    _late_fault(st.root, sha=sha, rel=REG_REL)

    first = VS.repair_sign_then_faults(st.root)
    assert first.get("checked") is True, first
    assert first.get("scanned") == 1, first
    assert first.get("repaired") == 1, first
    assert first.get("failed") == 0, first
    doc = json.loads(VS.sign_path(st.root, sha).read_text(encoding="utf-8"))
    assert doc.get("withdrawn") is True, doc
    assert doc.get("contested") is True, doc
    assert str(doc.get("withdrawn_reason") or "").startswith("late_fault#"), doc
    trace = pathlib.Path(st.root) / "out" / "vsigns" / VS.REPAIRS_NAME
    assert trace.is_file(), "撤签没有留痕"
    assert len(trace.read_text(encoding="utf-8").splitlines()) == 1

    second = VS.repair_sign_then_faults(st.root)
    assert second.get("repaired") == 0, second
    assert second.get("already") == 1, second
    assert second.get("failed") == 0, second
    assert len(trace.read_text(encoding="utf-8").splitlines()) == 1, "重复留痕"


# ============================================================ e：数据侧扫描

def test_e_the_data_side_scan_is_red_and_gives_the_repair_command(tmp_path):
    """任何工作区出现共存对 ⇒ 扫描判红 + 给修复命令；修完 `unrepaired` 清零。"""
    st = _signed_registered(tmp_path)
    sha = PR.proof_sha(REG_PROOF)
    _late_fault(st.root, sha=sha, rel=REG_REL)

    scan = VR.sign_then_fault_scars(st.root)
    assert scan.get("checked") is True, scan
    assert scan.get("state") == "sign_then_fault", scan
    assert scan.get("count") == 1, scan
    assert scan.get("unrepaired") == 1, scan
    command = str(scan.get("repair_command") or "")
    assert "repair_sign_then_faults" in command, scan
    assert str(st.root) in command or pathlib.Path(st.root).as_posix() in command, scan

    repaired = VS.repair_sign_then_faults(st.root)
    assert repaired.get("repaired") == 1, repaired
    after = VR.sign_then_fault_scars(st.root)
    assert after.get("unrepaired") == 0, after
    assert after.get("count") == 1, after
    assert after.get("state") == "sign_then_fault", after
