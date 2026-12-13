# -*- coding: utf-8 -*-
"""判据：撤签必须留下三处一致、可反查的证据（台账 / 签文件 / 稿面）。

## 现场（真机 `projects/my-research-4`，2026-12-13T06:13:15）

V 判 `b-proof-000043` 第 9 步有毛病（`verifications/000169.jsonl#v-000003`）的同一秒，
产品把 `01f0cafa…` 那份签标成 `withdrawn`。盘上留下的是三句话互相矛盾：

- 台账那一行没有 `sign_withdrawal`（`v_ledger_write.py:444` 先 append、`:448` 才撤签，
  `row["sign_withdrawal"]` 只进内存字典）；
- 签文件里 `withdrawn_by_fault.ledger` 是空串（fault 行没有 `ledger` 键）；
- 稿面签块还是「已签=true；正文sha=b3a8cf4a…」（撤签不碰稿）。

## 这一组钉什么（每条都带反真空）

| # | 正控 | 反真空 |
|---|---|---|
| a | fault 落盘之后：台账末行有 `sign_withdrawal`，`verification_id` / `ledger` 都指得回那一行 | 把 `_withdraw_before_append` 摘成空转 ⇒ 台账末行没有这个键 |
| b | 签文件 `withdrawn_by_fault.ledger` 非空、在盘上打得开、`#v-…` 就是那一行 | 把台账锚点传空 ⇒ 签文件里是空串（反查不到） |
| c | 稿面签块改成「已撤（late_fault#v-…；时间=撤签时刻）」、`已签=false` | 把改稿面那一步摘成空转 ⇒ 稿上仍是「已签=true」 |
| d | 三处一致：同一个 verification_id + 同一个时刻 | —— |
"""
from __future__ import annotations

import json
import pathlib

from agentflow import proofregistry as PR
from agentflow import verifications as VR
from agentflow import vsigns as VS

SID = "000043"
REL = "manuscripts/B/b-proof-000043.md"
PROOF = "1. 取 ε>0。\n9. 由本命题第 (i) 款得邻域交不等式。"
SHA = PR.proof_sha(PROOF)


def _ws(tmp_path: pathlib.Path) -> pathlib.Path:
    root = tmp_path / "ws"
    (root / "out" / "vsigns").mkdir(parents=True)
    (root / "verifications").mkdir(parents=True)
    path = root / REL
    path.parent.mkdir(parents=True, exist_ok=True)
    text = (f"# 稿\n\n## 命题\n\n夹具命题\n\n## 证明\n\n{PROOF}\n")
    text = VS.stamp_manuscript_sign(
        text, proof_sha=SHA, streak=3, need=3, verdict="成立", signer="secretary:B",
        at="2026-12-12T13:54:46+08:00", ledger=f"verifications/{SID}.jsonl#v-000002",
        manuscript_id="000043", signed=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    doc = {"artifact_sha": SHA, "artifact_path": REL, "verdict": "成立",
           "at": "2026-12-12T13:54:46+08:00", "streak": 3, "need": 3,
           "ledger": f"verifications/{SID}.jsonl#v-000002",
           "passes": [{"verification_id": "v-000002", "at": "2026-12-12T13:54:46+08:00",
                       "proof_sha256": SHA, "review_call": "c-1", "review_pass": 1}]}
    VS.sign_path(root, SHA).write_text(
        json.dumps(doc, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8", newline="\n")
    return root


def _land_fault(root: pathlib.Path) -> dict:
    """按产品的写口落一条站得住的 fault（不绕过 `record_verification`）。"""
    return VR.record_verification(
        root, statement_id=SID, proof_text=PROOF,
        verdict={"verdict": "有毛病", "defect_step": 9, "why": "第 9 步自我引用",
                 "findings": [{"level": "error", "step": 9, "kind": "自我引用",
                               "detail": "第 9 步把本命题第 (i) 款当邻域交不等式"}]},
        verifier="agent-V-V-resign-43", proof_no=1, manuscript=REL,
        secretary_judge={"axis": "fault", "checked": True, "fault_kind": "math",
                         "fault_cause": "", "decision": "",
                         "reason": "夹具：第 9 步自我引用"})


def _last_ledger_row(root: pathlib.Path) -> dict:
    path = root / "verifications" / f"{SID}.jsonl"
    rows = [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln]
    return rows[-1]


def _sign_doc(root: pathlib.Path) -> dict:
    return json.loads(VS.sign_path(root, SHA).read_text(encoding="utf-8"))


def _block(root: pathlib.Path) -> dict:
    text = (root / REL).read_text(encoding="utf-8")
    return dict(VS.manuscript_sign_reading(text, manuscript_path=REL))


# ============================================================ a/b/c/d：三处一致
def test_a_withdrawal_is_an_evidence_chain_across_three_places(tmp_path):
    """正控：台账 / 签文件 / 稿面三处一致，且都能反查到同一行。"""
    root = _ws(tmp_path)
    row = _land_fault(root)

    # ① 台账：这一行自己有 sign_withdrawal，指针指得回自己。
    last = _last_ledger_row(root)
    withdrawal = dict(last.get("sign_withdrawal") or {})
    assert withdrawal, ["台账末行没有 sign_withdrawal", sorted(last)]
    assert withdrawal.get("found") is True, withdrawal
    assert withdrawal.get("written") is True, withdrawal
    vid = str(last.get("verification_id") or "")
    assert withdrawal.get("fault", {}).get("verification_id") == vid, withdrawal
    assert str(withdrawal.get("fault", {}).get("ledger") or "") == \
        f"verifications/{SID}.jsonl#{vid}", withdrawal

    # ② 签文件：withdrawn 的证据指得回那一行，而且那个锚点在盘上打得开。
    doc = _sign_doc(root)
    assert doc.get("withdrawn") is True, doc
    cell = dict(doc.get("withdrawn_by_fault") or {})
    ledger = str(cell.get("ledger") or "")
    assert ledger == f"verifications/{SID}.jsonl#{vid}", cell
    file_part = ledger.split("#", 1)[0]
    assert (root / file_part).is_file(), ledger
    assert cell.get("manuscript") == REL, cell

    # ③ 稿面：签块改成「已撤（原因 + 时刻）」。
    block = _block(root)
    assert block.get("signed") is False, block
    verdict = str(block.get("verdict") or "")
    assert verdict.startswith("已撤（") and vid in verdict, block
    assert block.get("at") == str(doc.get("withdrawn_at") or ""), block
    assert block.get("proof_sha256") == SHA, block

    # ④ 三处同一个编号、同一个时刻（撤签时刻 = 签文件记的那一个；签文件里那条 fault
    #    的时刻就是台账那一行的 `at` —— 它们证明的是同一件事的两端）。
    stamp = str(doc.get("withdrawn_at") or "")
    assert stamp, doc
    assert str(withdrawal.get("at") or "") == stamp, (withdrawal, doc)
    assert str(cell.get("at") or "") == str(last.get("at") or ""), (cell, last)
    assert str(cell.get("verification_id") or "") == vid, cell


def test_a2_without_the_pre_append_step_the_ledger_has_no_withdrawal(tmp_path,
                                                                    monkeypatch):
    """反真空（漏台账那一处）：摘掉落盘前的撤签 ⇒ 台账末行没有 `sign_withdrawal`。"""
    from agentflow import v_ledger_write as VLW

    root = _ws(tmp_path)
    monkeypatch.setattr(VLW, "_withdraw_before_append", lambda *a, **kw: None)
    _land_fault(root)
    last = _last_ledger_row(root)
    assert not last.get("sign_withdrawal"), sorted(last)


def test_b2_without_the_ledger_pointer_the_sign_file_cannot_trace_back(
        tmp_path, monkeypatch):
    """反真空（漏签文件那一处）：台账锚点传空 ⇒ 签文件里是空串、反查不到。"""
    from agentflow import v_ledger_write as VLW

    root = _ws(tmp_path)
    monkeypatch.setattr(VLW, "_fault_ledger_ref", lambda *a, **kw: "")
    _land_fault(root)
    cell = dict(_sign_doc(root).get("withdrawn_by_fault") or {})
    assert cell.get("ledger") == "", cell
    assert cell.get("verification_id"), cell


def test_c2_without_the_block_step_the_manuscript_does_not_say_withdrawn(
        tmp_path, monkeypatch):
    """反真空（漏稿面那一处）：不改签块 ⇒ 稿上读不到「已撤（原因 + 时刻）」。

    注意它挡住的是什么：`refresh_manuscript_sign`（缺陷 A 那一笔）本来就会把块降成
    「已签=false；判词=有毛病」，所以"块不再算签"不是这一笔的功劳 —— 这一笔给的
    是「已撤（原因 + 时刻）」这句话（原因码 + 撤签时刻），读稿的人因此知道
    "它是被撤的、什么时候撤的"，而不是"它被判过有毛病"。
    """
    from agentflow import vsigns as _VS

    root = _ws(tmp_path)
    monkeypatch.setattr(_VS, "_stamp_withdrawn_sign_block",
                        lambda *a, **kw: {"checked": True, "state": "skipped"})
    _land_fault(root)
    block = _block(root)
    assert not str(block.get("verdict") or "").startswith("已撤（"), block
    assert block.get("verdict") == "有毛病", block
