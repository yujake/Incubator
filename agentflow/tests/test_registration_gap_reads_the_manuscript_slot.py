# -*- coding: utf-8 -*-
"""O7 真机根因回归：收录义务按稿认到行之后，必须读这一份稿在台账里的真实证明槽。

现场（orientation-7，t-000008 / `b-register@000046@…`）：
`sweep_registrations` 的 label 是「稿号#p1」；`b-proof-000046.md` 被收在 `stmt:000019`
的 **第 3 号槽**（`manuscripts[3]`），`reviewed_by_proof[3]=true` 且
`reviewed_sha_by_proof[3]` 就是这版正文 sha。旧 `registration_gap` 按稿认到 000019
之后仍拿 label 的 `#p1` 去查 `reviewed_by_proof[1]` ⇒ 读成「还没入库」⇒ 反复开
b-register，closing 的 `obligations.sweep` 甚至在收尾时新唤醒一个 B（t-000008）。
"""
from __future__ import annotations

import pathlib

from agentflow import obligations as OBL
from agentflow.store import Store

from conftest import seed_statement_row

SID = "000019"
MID_NEW = "000046"
MID_OLD = "000027"
REL_NEW = f"manuscripts/B/b-proof-{MID_NEW}.md"
REL_OLD = f"manuscripts/B/b-proof-{MID_OLD}.md"
SHA_NEW = "9" * 64
SHA_OLD = "a" * 64


def _bits(reviewed: dict[str, bool]) -> dict:
    """一条能过 schema 的 reviewed 行；逐份表按传入的槽位铺。"""
    return {
        "proof": True, "reviewed": True, "numeric": "pending",
        "formal": "pending", "audited": False, "origin": "own_result",
        "evidence": {
            "proof_source": "own", "proof_process": "1. 夹具证明。",
            "reviewed_by": {"evidence": "V:夹具"}, "reviewed_source": "v",
            "reviewed_by_proof": dict(reviewed),
            "reviewed_sha_by_proof": {"2": SHA_OLD, "3": SHA_NEW},
        },
    }


def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    bits = _bits({"2": True, "3": True})
    seed_statement_row(
        st, stmt_id=SID, kind="theorem", statement_full="一条定理。",
        proof_text="", proof_no=3, proof_sha256=SHA_NEW,
        manuscript_id=MID_NEW,
        manuscripts={"1": REL_OLD, "2": REL_OLD, "3": REL_NEW},
        proofs=[{"proof_no": 2, "text": "第二号槽的证明正文。"},
                {"proof_no": 3, "text": "第三号槽的证明正文。"}],
        bits=bits, created_by="secretary-B",
    )
    return st


def test_by_manuscript_label_reads_the_real_slot_not_the_filename_default(
        tmp_path: pathlib.Path) -> None:
    st = _ws(tmp_path)
    got = OBL.registration_gap(store=st, root=st.root, label=f"{MID_NEW}#p1",
                               manuscript=REL_NEW, proof_sha=SHA_NEW)
    assert got["checked"] is True, got
    assert got["gap"] is False, got
    assert got["resolved_statement_id"] == SID, got
    assert got["matched_by"] == "manuscript_id", got
    assert got["proof_no"] == 3, got
    assert got["proof_no_label"] == 1, got
    assert got["body"] is True and got["reviewed"] is True, got


def test_same_path_in_two_slots_uses_the_slot_matching_the_signed_sha(
        tmp_path: pathlib.Path) -> None:
    st = _ws(tmp_path)
    # 同一份旧稿挂在 1、2 两号槽；已签的只有 2 号（reviewed_sha 对上 dddd…）。
    got = OBL.registration_gap(store=st, root=st.root, label=f"{MID_OLD}#p1",
                               manuscript=REL_OLD, proof_sha=SHA_OLD)
    assert got["checked"] is True and got["gap"] is False, got
    assert got["proof_no"] == 2, got
    assert got["proof_no_label"] == 1, got
    assert got["reviewed"] is True, got


def test_an_unreviewed_slot_is_still_a_real_gap(tmp_path: pathlib.Path) -> None:
    st = Store(tmp_path / "ws2")
    st.init()
    bits = _bits({"2": True, "3": False})
    seed_statement_row(
        st, stmt_id=SID, kind="theorem", statement_full="一条定理。",
        proof_text="", proof_no=3, proof_sha256=SHA_NEW,
        manuscript_id=MID_NEW,
        manuscripts={"2": REL_OLD, "3": REL_NEW},
        proofs=[{"proof_no": 2, "text": "第二号槽的证明正文。"},
                {"proof_no": 3, "text": "第三号槽的证明正文。"}],
        bits=bits, created_by="secretary-B",
    )
    got = OBL.registration_gap(store=st, root=st.root, label=f"{MID_NEW}#p1",
                               manuscript=REL_NEW, proof_sha=SHA_NEW)
    assert got["checked"] is True, got
    assert got["gap"] is True, got
    assert got["proof_no"] == 3 and got["reviewed"] is False, got
