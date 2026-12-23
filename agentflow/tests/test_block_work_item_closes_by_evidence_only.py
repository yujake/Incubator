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


def _open_ack(cond: Conductor, owner: str, key: str) -> str:
    """在 `owner` 名下开一条 `expects="ack"` 的到点通知类板项（`clock:<timer>` 形态）。"""
    with calling_as(owner, "M"):
        got = cond.open_item(kind="notice", role="M", expects="ack", action="notice",
                             summary="clock 到点通知（夹具）", called_by="clock",
                             parent_task_id=owner, depth=1, input_key=key)
    if isinstance(got, dict):
        return str(got.get("item_id") or got.get("task_id") or "")
    return str(got)


def test_blocked_ack_item_closes_by_its_recipient_ack(tmp_path: pathlib.Path) -> None:
    """2026-12-23 真机 triangle：优雅停机压成 block 的 `expects=ack` 项
    （t-000349/t-000350 = `clock:tm-000007` / `clock:tm-000012`）由收件人 ack 收口。

    停机把"到点通知"也一并翻成 block；这类项唯一的收口语义是"收件人看到了"，
    没有别的事实可等。`_set_item` 只对 `expects="ack"` + `close="acked"` 开这一条
    窄口，`item_move("block","done")` 仍是 back。
    """
    _st, cond = _ws(tmp_path)
    owner = str(cond.open_top_level_run("M", "block ack 收口判据"))
    first = _open_ack(cond, owner, "clock:tm-000007")
    second = _open_ack(cond, owner, "clock:tm-000012")
    for tid in (first, second):
        _block_row(cond, tid)
        row = _row(cond, tid)
        assert row["expects"] == "ack" and row["item_state"] == "block", row
        assert row["status"] == "block", row

    # 收件人走 ack 工具（ack_items → _set_item）：block → done / acked
    ack = cond.ack_items([first], close="acked", by_task_id=owner)
    assert ack["state"] == "acked", ack
    assert ack["acked"] == [first] and ack["refused"] == [], ack
    row = _row(cond, first)
    assert row["item_state"] == "done" and row["item_close"] == "acked", row
    assert row["status"] == "done" and row["outcome"] == "ok", row
    assert row["ended_at"], row

    # close_item(close="acked") 同一条窄口（自动读停止通知那一拍也走它）
    state, why = cond.close_item(second, close="acked", by_task_id=owner)
    assert state == "done" and not why, (state, why)
    row2 = _row(cond, second)
    assert row2["item_state"] == "done" and row2["item_close"] == "acked", row2

    # 幂等重 ack：已在 done ⇒ already_done，不写第二笔
    again = cond.ack_items([first], close="acked", by_task_id=owner)
    assert again["state"] == "acked" and first in again["already_done"], again

    # 状态机图本身不变（角色侧不能拿它当"从 block 随便出"的许可证）
    assert cond.item_move("block", "done") == cond.ITEM_MOVE_BACK


def test_blocked_work_item_is_not_self_completed_by_recipient_ack(tmp_path: pathlib.Path) -> None:
    """负控：block 的 `expects=work` 项（d-handoff / b-register …）不许被收件人自报完成。

    只对 ack 类项开的窄口不能扩散到 work 义务；`by_evidence=True` 的框架证据收口仍可用。
    """
    _st, cond = _ws(tmp_path)
    owner = str(cond.open_top_level_run("M", "block work 负控"))
    item = _open(cond, owner, key="d-handoff@000007")
    _block_row(cond, item)
    assert _row(cond, item)["item_state"] == "block"

    # close 与 expects 不配对 ⇒ 更早的 bad_close 闸
    paired = cond.ack_items([item], close="acked", by_task_id=owner)
    assert paired["state"] == "refused", paired
    assert "bad_close" in paired["refusal_codes"], paired
    assert _row(cond, item)["item_state"] == "block"

    # 配对成 completed 也不行：从 block 自报 completed 撞回状态机（state_error）
    self_report = cond.ack_items([item], close="completed", by_task_id=owner)
    assert self_report["state"] == "refused", self_report
    assert "state_error" in self_report["refusal_codes"], self_report
    assert _row(cond, item)["item_state"] == "block"

    # close_item 直呼：completed / acked 两种都不许把 work 从 block 自报成 done
    for close in ("completed", "acked"):
        state, why = cond.close_item(item, close=close, by_task_id=owner)
        assert state == "" and why, (close, state, why)
        assert _row(cond, item)["item_state"] == "block"

    # 义务前缀的 work 项自报 completed 仍先吃 obligation_needs_evidence
    oblig = _open(cond, owner, key="b-register@000006@deadbeef")
    _block_row(cond, oblig)
    refused = cond.ack_items([oblig], close="completed", by_task_id=owner)
    assert refused["state"] == "refused", refused
    assert "obligation_needs_evidence" in refused["refusal_codes"], refused
    assert _row(cond, oblig)["item_state"] == "block"

    # 框架凭证据收口那一条窄口仍在（block → done / completed）
    state, why = cond.close_item_by_evidence(item, close="completed", why="证据齐：新签成立")
    assert state == "done" and not why, (state, why)
    row = _row(cond, item)
    assert row["item_state"] == "done" and row["item_close"] == "completed", row
    assert row["status"] == "done" and row["outcome"] == "ok", row

    # 图不变：by_evidence 的例外没有写进 item_move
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
