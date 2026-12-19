# -*- coding: utf-8 -*-
"""旧板项按盘上事实收口：证据够才关，raw status 不动，规范读数下降。

现场（2026-12-19，projects/orientation 只读）：912 条 status=pending 里 831 条
item_state=done；规范口径 boardrows.pending_reading 报 items=81。81 条中：
orphan 稿已签 25、命题已 abandoned 的 v-verdict 12、b-register 已满足 3 等。
本判据钉住新 sweep 的边界：有证据才收口；active/unowned 不误关；第二遍幂等；
不把板项 status 改成 done（schema 语义不动）；OBL.reconcile 真调用它。
"""
from __future__ import annotations

import pathlib

from agentflow import boardrows as BR
from agentflow import evidencebits as EB
from agentflow import obligations as OBL
from agentflow import staleboard as SB
from agentflow.conductor import Conductor, LocalBackend
from agentflow.store import Store
from conftest import seed_statement_row


def _reviewed_bits() -> dict:
    return EB.bits_of(
        proof=True,
        proof_process="夹具：有限证明步骤",
        reviewed=True,
        reviewed_by={
            "verifier": "V", "verdict": "成立",
            "verification_id": "v-000001",
            "evidence": "verifications/x.jsonl",
            "findings": [], "proof_sha256": "x",
        },
        origin="own_result",
        kind="theorem",
    )


def _ws(tmp_path: pathlib.Path):
    ws = tmp_path / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    st = Store(ws)
    st.init()
    box = Conductor(st, policy=None, backend=LocalBackend({}))
    seed_statement_row(
        st, stmt_id="000030", kind="theorem", status="active",
        statement_full="夹具：已签命题 30", proof_text="夹具证明",
        manuscripts={"1": "manuscripts/F/f-proof-000000.md"},
        bits=_reviewed_bits(),
    )
    seed_statement_row(
        st, stmt_id="000094", kind="theorem", status="abandoned",
        statement_full="夹具：已放弃命题 94",
        quote_reason="abandoned@2026-12-19T12:00:00+08:00@夹具放弃",
        bits={},
    )
    seed_statement_row(
        st, stmt_id="000166", kind="theorem", status="active",
        statement_full="夹具：在办命题 166", proof_text="夹具证明",
        manuscripts={"1": "manuscripts/E/e-proof-000004.md"},
        bits=_reviewed_bits(),
    )
    seed_statement_row(
        st, stmt_id="000092", kind="theorem", status="active",
        statement_full="夹具：在办命题 92", proof_text="夹具证明",
        manuscripts={"1": "manuscripts/B/b-proof-000052.md"},
        bits=_reviewed_bits(),
    )
    return ws, st, box


def _openit(box: Conductor, key: str, *, expects: str, role: str = "F",
            detail: str = "") -> str:
    tid = box.open_item(
        kind="notice", role=role, expects=expects, action="notice",
        summary=key,
        called_by="handover" if key.startswith("manuscript-orphan") else "V",
        input_key=key, parent_task_id=None, depth=1,
    )
    if detail:
        box.set_item_detail(tid, detail)
    return tid


def _seed_items(box: Conductor) -> dict[str, str]:
    return {
        "orphan_done": _openit(
            box, "manuscript-orphan@manuscripts/F/f-proof-000000.md",
            expects="work"),
        "orphan_left": _openit(
            box, "manuscript-orphan@manuscripts/F/f-proof-999999.md",
            expects="work"),
        "verdict_dead": _openit(
            box, "v-verdict@000094#p1@v-000001@t-000454", expects="ack"),
        "verdict_live": _openit(
            box, "v-verdict@000166#p2@v-000001@t-000454", expects="ack"),
        "breg_done": _openit(
            box, "b-register@000052@f300b579", expects="work", role="B",
            detail="`manuscripts/B/b-proof-000052.md` 上有成立的 V 签（命题 000092#p1）"),
        "breg_left": _openit(
            box, "b-register@000058@6f6d08bb", expects="work", role="B"),
        # 键里的 000094 只是稿号，不能因此错配到同号的 abandoned 命题 000094。
        "breg_number_only": _openit(
            box, "b-register@000094@deadbeef", expects="work", role="B",
            detail="`manuscripts/B/b-proof-000094.md` 上有成立的 V 签（稿号 000094，未找到归属命题）"),
        "fix_dead": _openit(
            box, "fix-defect@000094@abc", expects="work"),
        "fix_live": _openit(
            box, "fix-defect@000166@abc", expects="work"),
        "resubmit_dead": _openit(
            box, "v-resubmit@000094@abc", expects="work"),
    }


def _row(st: Store, tid: str) -> dict:
    return next(r for r in st.rows("tasks") if r.get("task_id") == tid)


def test_evidence_backed_items_close_and_active_ones_stay_open(tmp_path) -> None:
    _ws_path, st, box = _ws(tmp_path)
    ids = _seed_items(box)

    got = SB.reconcile_resolved_board_items(store=st, conductor=box)

    assert got["checked"] is True
    assert got["scanned"] == 10
    assert set(got["closed"]) == {ids["orphan_done"], ids["breg_done"]}
    assert set(got["expired"]) == {
        ids["verdict_dead"], ids["fix_dead"], ids["resubmit_dead"],
    }
    assert got["left"] == 5
    assert got["problems"] == []
    for key in ("orphan_done", "breg_done"):
        row = _row(st, ids[key])
        assert (row["item_state"], row["item_close"]) == ("done", "completed")
        assert (row["status"], row["outcome"]) == ("done", "ok"), row
    for key in ("verdict_dead", "fix_dead", "resubmit_dead"):
        row = _row(st, ids[key])
        assert (row["item_state"], row["item_close"]) == ("done", "expired")
        assert (row["status"], row["outcome"]) == ("done", "voided"), row
    for key in ("orphan_left", "verdict_live", "breg_left", "breg_number_only",
                "fix_live"):
        row = _row(st, ids[key])
        assert row["item_state"] != "done", key
        assert row["item_close"] == "", key
        assert (row["status"], row["outcome"]) == ("pending", None), row
    # 2026-12-19 治本：收口后 status 也落终态 ⇒ raw 与规范计数一致，不再有假积压。
    for tid in ids.values():
        assert _row(st, tid)["status"] == ("pending" if tid in {
            ids["orphan_left"], ids["verdict_live"], ids["breg_left"],
            ids["breg_number_only"], ids["fix_live"]} else "done")
    reading = BR.pending_reading(st.rows("tasks"))
    assert reading["items"] == 5
    assert reading["raw"] == 5
    assert reading["gap"] == 0


def test_dry_run_plans_without_writing_and_second_run_is_idempotent(tmp_path) -> None:
    _ws_path, st, box = _ws(tmp_path)
    ids = _seed_items(box)

    dry = SB.reconcile_resolved_board_items(
        store=st, conductor=box, apply=False)
    assert dry["checked"] is True
    assert len(dry["planned"]) == 5
    assert dry["closed"] == [] and dry["expired"] == []
    for tid in ids.values():
        assert _row(st, tid)["item_state"] != "done"

    first = SB.reconcile_resolved_board_items(store=st, conductor=box)
    second = SB.reconcile_resolved_board_items(store=st, conductor=box)
    assert len(first["closed"]) + len(first["expired"]) == 5
    assert second["scanned"] == 5
    assert second["closed"] == [] and second["expired"] == []
    assert second["left"] == 5
    assert second["problems"] == []


def test_no_existing_conductor_is_unchecked_not_nothing(tmp_path) -> None:
    ws = tmp_path / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    st = Store(ws)
    st.init()
    box = Conductor(st, policy=None, backend=LocalBackend({}))
    tid = _openit(
        box, "manuscript-orphan@manuscripts/F/f-proof-000000.md",
        expects="work")
    # 不走 cached_conductor：本层没有已存在的主控 ⇒ 必须报没查成，不折成没有。
    got = SB.reconcile_resolved_board_items(store=st)
    assert got["checked"] is False
    assert "没有已存在的主控" in got["reason"]
    assert _row(st, tid)["item_state"] != "done"


def test_obligations_reconcile_runs_the_stale_board_sweep(tmp_path, monkeypatch) -> None:
    ws = tmp_path / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    st = Store(ws)
    st.init()
    sentinel = {
        "checked": True, "scanned": 0, "closed": [], "expired": [],
        "planned": [], "left": 0, "problems": [], "by_rule": {},
        "reason": "sentinel-from-test",
    }
    monkeypatch.setattr(
        SB, "reconcile_resolved_board_items", lambda **kw: sentinel)
    got = OBL.reconcile(store=st, root=ws)
    assert got["stale_board"] is sentinel
