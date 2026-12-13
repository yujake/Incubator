# -*- coding: utf-8 -*-
"""判据：继承不许把源盘已判 fault 的签洗成有效签（目标是「待修」而不是 signed）。

## 现场（真机 `projects/my-research-4`）

`4575b47a2f5f…` 在源工作区 2026-12-12T12:30:54 发签、13:07:07 被判「有毛病」
（`verifications/000171.jsonl#v-000004`，defect_step=3）并撤签；21:44:53 继承仍把它
整份搬进目标，06:24 起成为目标收工门的 blocker。签文件与台账是两张表上的东西：
台账按"命题有没有继承"摘，签文件不摘 ⇒ 目标里出现一份"看起来已签、其实源盘已判缺陷"的签。

## 这一组钉什么

| # | 正控 | 反真空 |
|---|---|---|
| a | `inherit_land._stage_sign_credentials` 搬这一份签时：目标签文件带 `known_defect`（状态「待修」+ 判词指针 + 载体）、`withdrawn=true`，读数 `sign_faulted` 逐条列出 | 把 `scan_sign_faults` 摘成空转（= 改回整份搬）⇒ 目标签文件没有标记、`sign_faulted` 空 |
| b | 这一份签进了目标之后读成「待修」：`sign_pathology` 判病态、`known_defects` 列得出、`sign_reading` 不是 signed | 摘掉扫描 ⇒ 同一份签在目标里读成「有效签」（signed） |
| c | 修复义务从 `known_defect` 标记补开出来（目标里那条 fault 台账可能压根没继承） | 摘掉扫描 ⇒ 一条义务都不开（待修没人接） |

夹具按真机的形态显式做出"目标里没有那条 fault 台账"：把目标 pending 里那几行删掉
（`verifications/pending/*` 按"命题有没有继承"被摘，签文件不摘）。
"""
from __future__ import annotations

import json
import pathlib

import pytest

from agentflow import inherit_land as IL
from agentflow import inherit_vsigns as IV
from agentflow import obligations as OBL
from agentflow import vsigns as VS
from agentflow.store import Store
from agentflow.tools.conductor_tools import conductor_for

import inherit_signs as IS
from test_sign_fault_across_calls import _fault_row

SID = "000001"
MS_ID = "000001"
FAULT_AT = "2026-12-12T13:07:07+08:00"
BLOCKED = "blocked_pending_fix"


def _prepare(tmp_path: pathlib.Path):
    """源工作区：一条真签过的命题 + 同一份正文上更晚的一条站得住 fault（源盘已撤签）。"""
    from test_inherit_carries_the_tier_ledger import _dump, _workspace

    src = tmp_path / "source"
    src.mkdir()
    _workspace(src)
    row = IS.make_signed_row(src, stmt_id=SID, ms_id=MS_ID, kind="theorem",
                             label="夹具引理：同一律",
                             statement_text="夹具命题：对任意实数 x，x = x。",
                             body="夹具正文：由等词的自反性直接得到。\n")
    row["derived_from"] = []
    for table, data in (("statements", [row]), ("dependencies", []),
                        ("literature", []), ("relations", []), ("experiments", []),
                        ("documents", []), ("analysis_reports", [])):
        _dump(src, table, data)
    sha = next(p.stem for p in (src / "out" / "vsigns").glob("*.json")
               if p.name != "issued.json")
    rel = str(row["manuscripts"]["1"])
    path = src / "verifications" / "pending" / f"{sha}.jsonl"
    rows = [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln]
    rows.append(_fault_row(vid="u-900777", at=FAULT_AT, sha=sha, call="resign-3",
                           rel=rel, defect_step=3, sid=SID))
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                    encoding="utf-8", newline="\n")
    # 源盘自己先承认这是一条病态（真机形态：fault 落地时同秒撤签）。
    VS.withdraw_sign_for_fault(src, proof_sha=sha, fault=rows[-1])
    return src, sha, rel


def _signer_reading() -> dict:
    return {"source": "source-workspace:source", "at": FAULT_AT,
            "signs": 0, "rows": 0, "cells": 0, "skipped_signs": 0,
            "skipped_ledgers": 0, "fault_scanned": 0, "sign_faulted": [],
            "fault_unreadable": []}


def _stage(src: pathlib.Path, sha: str, rel: str) -> tuple[dict, dict]:
    """按继承的搬签口搬这一份签（只算字节，不写盘）。"""
    import hashlib

    sign_rel = f"out/vsigns/{sha}.json"
    staged: dict[str, bytes] = {}
    audits: list[dict] = []
    reading = _signer_reading()
    data = (src / rel).read_bytes()
    IL._stage_sign_credentials(
        files={sign_rel: "cited"}, prior={}, source=src,
        copied_source={}, rel_map={}, id_maps={},
        copied_sha={rel: hashlib.sha256(data).hexdigest()},
        copied_sizes={rel: len(data)}, audits=audits, staged=staged,
        signer_reading=reading, at="2026-12-12T21:44:53+08:00")
    return json.loads(staged[sign_rel].decode("utf-8")), reading


def _target(tmp_path: pathlib.Path, doc: dict, *, sha: str, rel: str,
            src: pathlib.Path) -> Store:
    """把搬好的签与稿落进一个目标工作区（模拟继承的落盘；不给它那条 fault 台账）。

    给的是"目标这一侧能看到的证据"：签文件 + 稿 + 那几行干净的票（`passes` 指回的
    pending 台账），没有那条 fault 行 —— 真机上它按"命题有没有继承"被摘掉了。
    于是"这一份算不算有效签"只能由继承时那一笔扫描（`known_defect` 标记）回答。
    """
    root = tmp_path / "target"
    st = Store(root)
    st.init()
    conductor_for(st)
    path = root / "out" / "vsigns" / f"{sha}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, ensure_ascii=False, sort_keys=True) + "\n",
                    encoding="utf-8", newline="\n")
    (root / rel).parent.mkdir(parents=True, exist_ok=True)
    (root / rel).write_bytes((src / rel).read_bytes())
    src_ledger = src / "verifications" / "pending" / f"{sha}.jsonl"
    if src_ledger.is_file():
        rows = [json.loads(ln) for ln in
                src_ledger.read_text(encoding="utf-8").splitlines() if ln.strip()]
        kept = [r for r in rows
                if not (str(r.get("verdict") or "") == "有毛病")]
        dst = root / "verifications" / "pending" / f"{sha}.jsonl"
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in kept),
                       encoding="utf-8", newline="\n")
    return st


# ============================================================ a：搬签口写标记
def test_a_the_inherited_sign_carries_a_known_defect_marker(tmp_path):
    """正控：搬签时把源盘的 fault 记成「已知缺陷（待修）」，不是整份搬。"""
    src, sha, rel = _prepare(tmp_path)
    doc, reading = _stage(src, sha, rel)

    marker = dict(doc.get("known_defect") or {})
    assert marker, ["目标签文件没有 known_defect", sorted(doc)]
    assert marker.get("state") == "待修", marker
    assert str(marker.get("verification_id") or "") == "u-900777", marker
    assert str(marker.get("ledger") or "").startswith("verifications/pending/"), marker
    assert marker.get("defect_step") == 3, marker
    assert marker.get("manuscript") == rel, marker
    assert doc.get("withdrawn") is True and doc.get("contested") is True, doc
    # 源盘已经撤过签时保留它原来的理由码（证据先生效）；源盘漏撤的那一档才由继承
    # 自己写 `inherited_known_defect#…`。
    reason = str(doc.get("withdrawn_reason") or "")
    assert reason.startswith(("late_fault#", "inherited_known_defect#")), doc
    assert "u-900777" in reason, doc

    faulted = list(reading.get("sign_faulted") or [])
    assert len(faulted) == 1, reading
    assert faulted[0].get("sha") == sha, faulted
    assert faulted[0].get("verification_id") == "u-900777", faulted
    assert reading.get("fault_scanned") == 1, reading
    assert [a for a in (reading.get("fault_unreadable") or [])] == [], reading


def test_a2_a_plain_copy_carries_no_marker(tmp_path, monkeypatch):
    """反真空：把 `scan_sign_faults` 摘成空转（改回整份搬）⇒ 目标签文件没有标记。"""
    src, sha, rel = _prepare(tmp_path)
    monkeypatch.setattr(IV, "scan_sign_faults",
                        lambda **kw: {"checked": True, "faulted": False,
                                      "marker": {}, "why": "反真空：整份搬"})
    doc, reading = _stage(src, sha, rel)
    assert not doc.get("known_defect"), doc
    assert reading.get("sign_faulted") == [], reading


# ============================================================ b：目标里读成待修
def test_b_in_the_target_it_reads_as_pending_fix_not_signed(tmp_path):
    """正控：这一份签进了目标之后是「待修」，不是 signed。"""
    src, sha, rel = _prepare(tmp_path)
    doc, _reading = _stage(src, sha, rel)
    st = _target(tmp_path, doc, sha=sha, rel=rel, src=src)

    assert [str(x.get("sha") or "") for x in VS.known_defects(st.root)] == [sha]
    patho = VS.sign_pathology(st.root, sha)
    assert patho.get("state") == "sign_then_fault", patho
    assert patho.get("pathological") is True, patho
    assert patho.get("known_defect"), patho
    assert "待修" in str(patho.get("why") or ""), patho

    text = (pathlib.Path(st.root) / rel).read_text(encoding="utf-8")
    assert VS.sign_reading(st.root, proof_text=text,
                           manuscript_path=rel).get("state") != "signed"


def test_b2_a_plain_copy_would_wash_it_into_a_valid_sign(tmp_path, monkeypatch):
    """反真空：摘掉扫描（整份搬）⇒ 同一份签在目标里读成有效签。"""
    src, sha, rel = _prepare(tmp_path)
    monkeypatch.setattr(IV, "scan_sign_faults",
                        lambda **kw: {"checked": True, "faulted": False,
                                      "marker": {}, "why": "反真空：整份搬"})
    doc, _reading = _stage(src, sha, rel)
    # 整份搬意味着目标里也没有那条 fault 台账（真机形态：它按命题继承与否被摘掉）。
    doc.pop("withdrawn", None)
    doc.pop("contested", None)
    doc.pop("withdrawn_reason", None)
    doc.pop("withdrawn_by", None)
    st = _target(tmp_path, doc, sha=sha, rel=rel, src=src)

    assert VS.known_defects(st.root) == []
    assert VS.sign_pathology(st.root, sha).get("state") == "clean"
    text = (pathlib.Path(st.root) / rel).read_text(encoding="utf-8")
    reading = VS.sign_reading(st.root, proof_text=text, manuscript_path=rel)
    assert reading.get("state") == "signed", reading


# ============================================================ c：义务由标记开出来
def test_c_the_marker_opens_the_fix_obligation(tmp_path):
    """正控：`sweep_fixes` 从 `known_defect` 标记补开修复义务（不必有那条 fault 台账）。"""
    src, sha, rel = _prepare(tmp_path)
    doc, _reading = _stage(src, sha, rel)
    st = _target(tmp_path, doc, sha=sha, rel=rel, src=src)

    sweep = OBL.sweep_fixes(store=st, root=st.root)
    assert sweep.get("checked") is True, sweep
    assert [str(x.get("via") or "") for x in (sweep.get("opened") or [])] == ["known_defect"], \
        sweep
    items = [dict(r) for r in st.rows("tasks")
             if str(r.get("input_key") or "").startswith(OBL.FIX_PREFIX)]
    assert len(items) == 1, items
    assert str(items[0].get("role") or "") == "F", items    # 夹具的 fault_kind=math
    assert "第 3 步" in str(items[0].get("detail") or ""), items[0]
    assert OBL.fix_reading(store=st, root=st.root).get("state") == BLOCKED


def test_c2_without_the_marker_no_obligation_is_opened(tmp_path, monkeypatch):
    """反真空：摘掉扫描 ⇒ 盘上没有 `known_defect` ⇒ 一条义务都开不出来。"""
    src, sha, rel = _prepare(tmp_path)
    monkeypatch.setattr(IV, "scan_sign_faults",
                        lambda **kw: {"checked": True, "faulted": False,
                                      "marker": {}, "why": "反真空：整份搬"})
    doc, _reading = _stage(src, sha, rel)
    st = _target(tmp_path, doc, sha=sha, rel=rel, src=src)

    sweep = OBL.sweep_fixes(store=st, root=st.root)
    assert sweep.get("opened") == [], sweep
    assert [r for r in st.rows("tasks")
            if str(r.get("input_key") or "").startswith(OBL.FIX_PREFIX)] == []


pytestmark = pytest.mark.filterwarnings("ignore::DeprecationWarning")
