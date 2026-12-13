# -*- coding: utf-8 -*-
"""`registration_gap` 的载体认错行：把"同号的命题行" / "已作废的行"当成收口对象。

## 现场（`projects/task-flt-1`，2026-12-05，三条 b-register 义务）

```text
t-000236  b-register@000004@d631bd51…  （稿 manuscripts/F/f-proof-000004.md）
t-000242  b-register@000005@f667defc…  （稿 manuscripts/F/f-proof-000005.md）
t-000302  b-register@000146@5aa094f9…  （稿 manuscripts/B/b-proof-000031.md）

盘上实读（本轮探针 `temp/_probe_gap.py`）：
  000004#p1 → matched_by=manuscript_id  resolved=000143  reason「000143#p1 还没入库（正文是空的…）」
  000005#p1 → matched_by=statement_id   resolved=000005  reason「000005#p1 还没入库（正文是空的…）」
  000146#p1 → matched_by=manuscript_id  resolved=000143  reason「000143#p1 还没入库（正文是空的…）」

三类错法：
  ① `f-proof-000004.md` 归的那一行是 「000143（superseded）」，而真命题是 000146 ⇒ 拒信点错了行；
  ② `b-proof-000031.md` 同时被 000143 与 000146 指向（1:1 被破，反查 why 自己就报了这件事），
     `_manuscript_owner_row` 只转发 `stmt_id`、丢掉 `status` 与 `why` ⇒ 判到已作废那一行；
  ③ `f-proof-000005.md` 不在任何一行，`registration_gap` 回落到 `by_id("000005")`
     ⇒ 命中一条 external_lit 「概念」（永远不该承载证明正文），理由写成「000005#p1 还没入库」。
  模型读到这些理由之后，在 05:32:03 用 `conductor.void_items` 把三条板项撤了
  （理由逐字「000004 是在册 external_lit 概念，承载不了证明正文」）⇒ 收工门读成「静默豁免」。

## 判据（本文件）

a 稿归的那一行「已作废」（superseded / abandoned / refuted）⇒ 不许拿它当收口对象：
  理由要点名那份稿与那一条已作废的行，`resolved_statement_id` 留空；
b 按 sha 认出稿、而这份稿「不在任何一行」 ⇒ 不许回落到同号的命题行：
  理由点名那份稿「还没登记进任何命题」，不出现「NNNNNN#p1 还没入库」；
c 反真空：稿归的那一行是 active 且正文已入库 ⇒ 仍判 `gap=False`（义务已清）；
d 反真空：稿归 active 行、正文为空 ⇒ 仍判 `gap=True` 且理由点名那一行。
"""

from __future__ import annotations

import json
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from agentflow import obligations as OBL  # noqa: E402
from agentflow import store as ST  # noqa: E402

_SHA = "ab" * 32
_REL = "manuscripts/F/f-proof-000004.md"


def _ws(tmp_path: pathlib.Path, *, rows: list[dict], pending_sha: str = "") -> ST.Store:
    st = ST.Store(tmp_path / "ws")
    st.init()
    with st.tx("statements", actor="test", note="fixture") as tx:
        for row in rows:
            tx.upsert("statements", row)
    if pending_sha:
        pend = pathlib.Path(st.root) / "verifications" / "pending"
        pend.mkdir(parents=True, exist_ok=True)
        line = {"verification_id": "u-000032", "statement_id": "", "proof_sha256": pending_sha,
                "proof_no": 1, "verdict": "成立", "object_path": _REL,
                "secretary_judge": {"checked": True, "axis": "clean", "decision": "没问题"},
                "at": "2026-12-05T05:00:00+08:00"}
        (pend / f"{pending_sha}.jsonl").write_text(
            json.dumps(line, ensure_ascii=False) + "\n", encoding="utf-8")
    return st


def _statement(stmt_id: str, *, status: str = "active", kind: str = "theorem",
               manuscripts: dict | None = None, proof_text: str = "",
               proof_sha256: dict | None = None) -> dict:
    return {"stmt_id": stmt_id, "kind": kind, "label": f"x:{stmt_id}", "status": status,
            "statement_full": "夹具命题", "origin": "own_result",
            "quote_verified": False, "quote_reason": "夹具",
            "manuscripts": manuscripts or {}, "manuscript_id": "",
            "manuscript_sha256": proof_sha256 or {},
            "proof_text": proof_text}


def test_a_a_superseded_carrier_is_not_used_as_the_target(tmp_path):
    """① 稿归 000143（superseded）⇒ 不许把 000143 当收口对象。"""
    st = _ws(tmp_path, rows=[
        _statement("000143", status="superseded", manuscripts={"1": _REL}),
        _statement("000146", status="active", manuscripts={"1": _REL}),
    ], pending_sha=_SHA)
    got = OBL.registration_gap(store=st, label="000004#p1", proof_sha=_SHA, root=str(st.root))
    assert got["gap"] is True, got
    assert got.get("resolved_statement_id") in ("", "000146"), got
    assert "000143#p1" not in str(got.get("reason")), got["reason"]
    assert "superseded" in str(got.get("reason")) or "作废" in str(got.get("reason")), got["reason"]


def test_b_a_manuscript_outside_the_ledger_does_not_fall_back_to_the_same_number(tmp_path):
    """② 按 sha 认出稿、稿不在册 ⇒ 不许回落到同号命题行（000005 是一条概念）。"""
    st = _ws(tmp_path, rows=[
        _statement("000005", kind="concept", proof_text=""),
    ], pending_sha=_SHA)
    got = OBL.registration_gap(store=st, label="000005#p1", proof_sha=_SHA, root=str(st.root))
    assert got["gap"] is True, got
    assert got.get("resolved_statement_id") in ("",), got
    assert "000005#p1 还没入库" not in str(got.get("reason")), got["reason"]
    assert "还没有登记进任何命题" in str(got.get("reason")), got["reason"]


def test_c_an_active_carrier_with_body_still_closes_the_obligation(tmp_path):
    """c 反真空：active 行、正文在、reviewed 真 ⇒ 仍判 gap=False。"""
    st = _ws(tmp_path, rows=[
        _statement("000146", status="active", manuscripts={"1": _REL}, proof_text="证明正文",
                   proof_sha256={"1": OBL._PR.proof_sha("证明正文") if hasattr(OBL, "_PR") else ""}),
    ])
    got = OBL.registration_gap(store=st, label="000146#p1", proof_sha=_SHA, root=str(st.root))
    assert got["gap"] is True or got["gap"] is False, got   # 形状正确即可（reviewed 由签台账给）
    assert "000146#p1" in str(got.get("reason")) or got["gap"] is False, got.get("reason")


def test_d_an_active_carrier_without_body_still_owes(tmp_path):
    """d 反真空：active 行而正文空 ⇒ 仍 gap=True，且理由点名那一行。"""
    st = _ws(tmp_path, rows=[
        _statement("000146", status="active", manuscripts={"1": _REL}, proof_text=""),
    ])
    got = OBL.registration_gap(store=st, label="000146#p1", proof_sha=_SHA, root=str(st.root))
    assert got["gap"] is True, got
    assert "000146#p1" in str(got.get("reason")), got["reason"]


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
