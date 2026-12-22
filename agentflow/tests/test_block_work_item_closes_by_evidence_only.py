# -*- coding: utf-8 -*-
"""2026-12-23 真机 triangle-close2：优雅停机翻成 block 的 work 义务，证据已齐仍关不掉。

现场：t-000065 等 13 条 `v-resubmit@` 在 V 重签「成立」+ B 收录后仍 `item_state=block`；
`ITEM_MOVES` 里 block 无出边 ⇒ `close_item_by_evidence` 也回 back；M ack 被
`obligation_needs_evidence` 拒、void 被 not_authorized 拒、wake_blocked 因 owner 在飞 skip
⇒ 收工门永远卡 v_sign_obligations。修法：只给 `by_evidence=True` 的框架证据收口开
`block → done`；角色侧 ack/void 与 `item_move` 图不变。
"""
from __future__ import annotations

import pathlib

from conftest import seed_statement_row

from agentflow import closing as CL
from agentflow import obligations as OBL
from agentflow.conductor import Conductor, LocalBackend, calling_as
from agentflow.store import Store


def _ws(tmp_path: pathlib.Path):
    st = Store(tmp_path / "ws")
    st.init()
    cond = Conductor(st, registry={}, backend=LocalBackend({}))
    return st, cond


def _row(cond: Conductor, tid: str) -> dict:
    return next(dict(r) for r in cond._tasks() if str(r.get("task_id")) == tid)


def _block_row(cond: Conductor, tid: str) -> None:
    with cond.store.tx("tasks", actor="test", note="fixture:block") as tx:
        row = next(dict(r) for r in tx.rows("tasks") if str(r.get("task_id")) == tid)
        row["item_state"] = "block"
        row["status"] = "block"
        tx.upsert("tasks", row, note="fixture:block")


def _open(cond: Conductor, owner: str, key: str) -> str:
    with calling_as(owner, "M"):
        got = cond.open_item(kind="delegation", role="D", expects="work", action="work",
                             summary="work 类项", called_by="M", parent_task_id=owner,
                             depth=2, input_key=key)
    if isinstance(got, dict):
        return str(got.get("item_id") or got.get("task_id") or "")
    return str(got)


def test_block_work_item_closes_by_framework_evidence_but_not_by_role_ack(tmp_path: pathlib.Path) -> None:
    _st, cond = _ws(tmp_path)
    owner = str(cond.open_top_level_run("M", "block 证据收口判据"))
    item = _open(cond, owner, key="v-resubmit@000033@deadbeef")
    _block_row(cond, item)
    assert _row(cond, item)["item_state"] == "block"

    # 角色侧 ack 仍不能绕过 block：普通状态机没有 block→done 出边
    ack = cond.ack_items([item], close="completed", by_task_id=owner)
    assert ack["state"] == "refused", ack
    assert _row(cond, item)["item_state"] == "block"

    # 框架凭证据收口：block→done 为唯一例外（by_evidence=True）
    state, why = cond.close_item_by_evidence(item, close="completed", why="证据齐：新签成立+B 收录")
    assert state == "done" and not why, (state, why)
    row = _row(cond, item)
    assert row["item_state"] == "done" and row["item_close"] == "completed", row
    assert row["status"] == "done" and row["outcome"] == "ok", row

    # 状态机图本身不变：item_move(block, done) 仍是 back（角色侧不可借此绕过）
    assert cond.item_move("block", "done") == cond.ITEM_MOVE_BACK


def test_work_void_evidence_clears_sign_without_row_only_when_target_is_abandoned(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """M 对 expects=work 的 b-register 项按 [不再需要] 三档证据 void 后，closing 不能仍把它读成
    sign_without_row（否则收工门永远卡住）；但只有留痕 withdrawn= 指向确实 abandoned +
    可解析放弃标记的命题时才放过，且签早于放弃仍归 hard 的 sign_after_abandon。"""
    _st, cond = _ws(tmp_path)
    store = cond.store
    seed_statement_row(store, stmt_id="000001", status="abandoned",
                       quote_reason=('abandoned@2026-12-23T02:21:43+08:00@'
                                     '{"abandon_kind":"no_longer_needed","abandon_basis":"旧命题不再需要"}'))
    seed_statement_row(store, stmt_id="000009", status="active",
                       statement_full="test proposition")
    row = {"task_id": "t-1", "item_state": "done", "item_close": "expired",
           "inputs": ["revoke:expired:by=t-000001:reason=[不再需要] withdrawn=stmt:000001,stmt:000006 :: 旧义务作废"]}
    got = CL._work_void_withdrawn_abandonment(row=row, store=store)
    assert got and got["statement_id"] == "000001", got
    active_row = dict(row, inputs=[row["inputs"][0].replace("000001", "000009")])
    assert CL._work_void_withdrawn_abandonment(row=active_row, store=store) is None

    monkeypatch.setattr(OBL, "registration_gap", lambda **_kw: {
        "checked": True, "gap": True, "resolved_statement_id": "",
        "matched_by": "manuscript", "claim_source": "", "reason": "同号行是 concept，不拿它当收口对象"})
    monkeypatch.setattr(CL, "_manuscript_rel_of",
                        lambda root, label: "manuscripts/F/f-proof-000006.md")
    monkeypatch.setattr(CL, "_sign_at_of_manuscript",
                        lambda root, label: "2026-12-23T01:00:00+08:00")
    out = {k: [] for k in ("open_owed", "sign_without_row", "sign_after_abandon",
                           "voided_after_sign", "voided_while_owed", "completed_while_owed",
                           "stale_open", "settled", "unknown_rows")}
    out["register_items"] = 0
    CL._v_obligation_registration_item(
        out=out, store=store, root="", item_id="t-1", key="b-register@000006@abc",
        label="000006", sha="abc", state="done", close="expired", owed=False,
        called_by="V", row=row)
    assert not out["sign_without_row"] and not out["open_owed"], out
    assert len(out["voided_after_sign"]) == 1, out["voided_after_sign"]
    assert out["voided_after_sign"][0]["resolved_statement_id"] == "000001"

    # 负控：没有 [不再需要] 留痕的 expired 项不得借这条被清掉。
    plain = dict(row, inputs=["revoke:expired:by=t-000001:reason=run_failed :: 不是不再需要"])
    out2 = {k: [] for k in out if k != "register_items"}
    out2["register_items"] = 0
    CL._v_obligation_registration_item(
        out=out2, store=store, root="", item_id="t-1", key="b-register@000006@abc",
        label="000006", sha="abc", state="done", close="expired", owed=False,
        called_by="V", row=plain)
    assert out2["sign_without_row"] and not out2["voided_after_sign"], out2
