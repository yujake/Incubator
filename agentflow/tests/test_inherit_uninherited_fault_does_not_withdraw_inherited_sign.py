# -*- coding: utf-8 -*-
"""O7 根因回归：未继承稿上的旧 fault 不许把继承后的签判成 sign_then_fault。

现场（orientation-7）：O3 的旧签 15a5d19e… 盖在 `b-proof-000037.md`，之后同正文
在**另一份稿** `b-proof-000039.md` 上落过一条站得住的 fault（O3 自己的配对判为
different，不是病态）。O7 继承时把签的稿重编号为 `b-proof-000028.md`（在拷贝集里），
而 fault 的稿 `b-proof-000039.md` 不在拷贝集：`_rewrite_verification` 把后者指针
置空、只留 `inherit_source_path`。旧 `v_carrier.pairing` 见 pointer 为空就按
「unknown → 同 sha 继续配对」fail-closed，把这 5 份历史签判成 sign_then_fault；
closing 自动撤签后仍列 5 条 blocker。
修法：`inherit_reading=manuscript_not_inherited` 的行，其源稿不在拷贝集，而签的
载体来自拷贝集 ⇒ 两者必不是同一份稿；即使 manuscript 指针被置空，也判 different。
"""
from __future__ import annotations

import json
import pathlib

from agentflow import inherit_land as IL
from agentflow import v_carrier as VC
from agentflow import verifications as VR

SHA = "a" * 64
REL_SIGN = "manuscripts/B/b-proof-000028.md"
REL_OLD = "manuscripts/B/b-proof-000039.md"


def test_uninherited_fault_carrier_is_different_even_when_pointer_was_blanked():
    sign = {"artifact_path": REL_SIGN}
    row = {"manuscript": "", "object_path": "",
           "inherit_reading": "manuscript_not_inherited",
           "inherit_source_path": REL_OLD}
    got = VC.pairing(sign=sign, row=row)
    assert got["paired"] is False, got
    assert got["state"] == VC.CARRIER_DIFFERENT, got
    assert REL_OLD in str(got.get("row") or ""), got
    assert "inherit_source_path" in str(got.get("why") or ""), got
    # 正控：同一份继承后的稿（指针在）仍按 same 配对。
    same = VC.pairing(sign=sign, row={"manuscript": REL_SIGN})
    assert same["paired"] is True and same["state"] == VC.CARRIER_SAME, same
    # 没有 inherit 标记的普通空指针行仍保留旧 fail-closed 口径（不许放宽成一律 different）。
    unknown = VC.pairing(sign=sign, row={"manuscript": "", "object_path": ""})
    assert unknown["paired"] is True and unknown["state"] == VC.CARRIER_UNKNOWN, unknown


def test_rewrite_verification_keeps_uninherited_carrier_provenance(
        tmp_path: pathlib.Path) -> None:
    src = tmp_path / "verifications"; src.mkdir()
    path = src / "000000.jsonl"
    row = {"verification_id": "v-000035", "statement_id": "000000", "proof_no": 15,
           "proof_sha256": SHA, "verdict": "有毛病", "defect_step": 1,
           "manuscript": REL_OLD, "object_path": REL_OLD,
           "at": "2026-12-20T04:02:51+08:00"}
    path.write_text(json.dumps(row, ensure_ascii=False) + "\n", encoding="utf-8")
    rows = IL._rewrite_verification(path, {}, {}, {}, [], proof_rows=None,
                                   statement_hint="000000")
    got = rows[0]
    assert got["inherit_reading"] == "manuscript_not_inherited", got
    assert got["inherit_source_path"] == REL_OLD, got
    assert not str(got.get("manuscript") or "") and not str(got.get("object_path") or ""), got
    # 得到的那一行 + 继承后的签：pairing 必须是 different（而不是 unknown → paired）。
    pair = VC.pairing(sign={"artifact_path": REL_SIGN}, row=got)
    assert pair["paired"] is False and pair["state"] == VC.CARRIER_DIFFERENT, pair
    assert got["proof_sha256"] == SHA and str(got.get("verdict")) == "有毛病", got


def test_rewrite_pending_records_the_same_carrier_provenance(tmp_path: pathlib.Path) -> None:
    src = tmp_path / "verifications" / "pending"; src.mkdir(parents=True)
    path = src / f"{SHA}.jsonl"
    row = {"verification_id": "u-000150", "proof_no": 1, "proof_sha256": SHA,
           "verdict": "有毛病", "manuscript": REL_OLD, "object_path": REL_OLD,
           "at": "2026-12-20T16:31:42+08:00"}
    path.write_text(json.dumps(row, ensure_ascii=False) + "\n", encoding="utf-8")
    rows = IL._rewrite_pending(path, {}, {}, {}, [], proof_rows=None)
    got = rows[0]
    assert got["inherit_reading"] == "manuscript_not_inherited", got
    assert got["inherit_source_path"] == REL_OLD, got
    assert not str(got.get("manuscript") or "") and not str(got.get("object_path") or ""), got
    pair = VC.pairing(sign={"artifact_path": REL_SIGN}, row=got)
    assert pair["paired"] is False, pair
