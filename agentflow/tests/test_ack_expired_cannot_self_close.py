# -*- coding: utf-8 -*-
"""收件人自报 `ack(close="expired")` ⇒ 受控拒 `bad_close`、零写入（决策 9）。

同时钉住：
- `close` 与 `expects` 的两向配对（`completed` + `expects=ack` 必须被配对闸拒，
  而不是半笔落盘后抛 ValueError —— 原 `worked` 笔误）；
- 已作废项（有六格留痕）与历史死行（done/expired 无留痕）的既有诊断不被新门改坏；
- `conductor.ack` 的工具声明只广告 `acked` / `completed`。
"""
from __future__ import annotations

import pathlib

from agentflow.conductor import Conductor, LocalBackend, calling_as
from agentflow.store import Store
from agentflow.tools import build_registry


def _ws(tmp_path: pathlib.Path):
    st = Store(tmp_path / "ws")
    st.init()
    cond = Conductor(st, registry={}, backend=LocalBackend({}))
    return st, cond


def _id(x) -> str:
    return str(x.get("item_id") or x.get("task_id") or "") if isinstance(x, dict) else str(x)


def _row(cond: Conductor, tid: str) -> dict:
    return next(dict(r) for r in cond._tasks() if str(r.get("task_id")) == tid)


def _open(cond: Conductor, owner: str, *, expects: str, key: str,
          role: str = "M") -> str:
    with calling_as(owner, role):
        # ack 项用 `notice` + `stop-notice@` 前缀：mark_item_seen 不会把它自动收口
        #（"信息型渲染即收口"不适用于要模型自己 ack 的那一族）。
        got = cond.open_item(kind="delegation" if expects == "work" else "notice",
                             role="D", expects=expects,
                             action="work" if expects == "work" else "notice",
                             summary=f"{expects} 类项", called_by="M",
                             parent_task_id=owner, depth=2, input_key=key)
    return _id(got)


def test_a_recipient_cannot_self_close_ack_or_work_with_expired(tmp_path: pathlib.Path) -> None:
    _st, cond = _ws(tmp_path)
    owner = str(cond.open_top_level_run("M", "ack expired 判据"))
    ack_item = _open(cond, owner, expects="ack", key="expired@ack")
    work_item = _open(cond, owner, expects="work", key="expired@work")
    before = {tid: _row(cond, tid) for tid in (ack_item, work_item)}

    for tid in (ack_item, work_item):
        out = cond.ack_items([tid], close="expired", by_task_id=owner)
        assert out["state"] == "refused", out
        assert "bad_close" in (out.get("refusal_codes") or []), out
        assert out["acked"] == [], out
        after = _row(cond, tid)
        assert after == before[tid], (tid, before[tid], after)

    # 正控：收件人该报的两档照常落成（拒绝 expired 没有误伤合法收口）。
    good_ack = cond.ack_items([ack_item], close="acked", by_task_id=owner)
    assert good_ack["state"] == "acked", good_ack
    assert _row(cond, ack_item)["item_close"] == "acked"
    good_work = cond.ack_items([work_item], close="completed", by_task_id=owner)
    assert good_work["state"] == "acked", good_work
    assert _row(cond, work_item)["item_close"] == "completed"


def test_completed_close_cannot_close_an_ack_item(tmp_path: pathlib.Path) -> None:
    """`completed` 只配 `expects=work`：给 ack 项必须被配对闸零写入拒（原 `worked` 笔误）。"""
    _st, cond = _ws(tmp_path)
    owner = str(cond.open_top_level_run("M", "ack 配对判据"))
    item = _open(cond, owner, expects="ack", key="pair@completed-ack")
    before = _row(cond, item)
    out = cond.ack_items([item], close="completed", by_task_id=owner)
    assert out["state"] == "refused", out
    assert "bad_close" in (out.get("refusal_codes") or []), out
    assert _row(cond, item) == before, (before, _row(cond, item))


def test_close_item_is_defensive_against_expired_too(tmp_path: pathlib.Path) -> None:
    """`close_item` 的 docstring 只写 acked/completed；直调 expired 也必须零写入。"""
    _st, cond = _ws(tmp_path)
    owner = str(cond.open_top_level_run("M", "close_item 闭集"))
    item = _open(cond, owner, expects="ack", key="close-item@expired")
    before = _row(cond, item)
    state, why = cond.close_item(item, close="expired", by_task_id=owner)
    assert state == "" and "expired" in why, (state, why)
    assert _row(cond, item) == before, (before, _row(cond, item))


def test_voided_and_legacy_dead_rows_keep_their_existing_diagnostics(
        tmp_path: pathlib.Path) -> None:
    """已作废项仍走 `already_settled_by_void`；历史 done/expired 无痕仍回 `state_error`。"""
    _st, cond = _ws(tmp_path)
    m = str(cond.open_top_level_run("M", "顶趟"))
    d = str(cond.open_top_level_run("D", "收件人"))
    # 已作废（有六格留痕）：M 是 D 的直接父/主控，可作废 D 名下项。
    voided = _open(cond, d, expects="ack", key="diagnostic@voided", role="D")
    res = cond.void_items([voided], by_task_id=m, why="测试：不再需要", revoke=True)
    assert res["voided"] == [voided], res
    out = cond.ack_items([voided], close="expired", by_task_id=d)
    assert out["state"] == "acked", out
    assert voided in (out.get("already_done") or []), out
    assert any(str(r.get("code")) == "already_settled_by_void"
               for r in (out.get("results") or [])), out["results"]

    # 历史死行：直接造 done/expired 无留痕（旧 ack 路径形态）⇒ 仍报 state_error，不改成 bad_close。
    dead = _open(cond, d, expects="ack", key="stop-notice@diagnostic-dead", role="D")
    assert cond.mark_item_seen(dead, by_task_id=d, step=1)[0] == "seen"
    state, why = cond.close_item_by_evidence(dead, close="expired", why="夹具：旧死行")
    assert state == "done" and not why, (state, why)
    dead_before = _row(cond, dead)
    out2 = cond.ack_items([dead], close="expired", by_task_id=d)
    assert out2["state"] == "refused", out2
    assert "state_error" in (out2.get("refusal_codes") or []), out2
    assert _row(cond, dead) == dead_before, (_row(cond, dead), dead_before)


def test_the_ack_tool_only_advertises_the_two_legal_closes(tmp_path: pathlib.Path) -> None:
    st, cond = _ws(tmp_path)
    reg = build_registry(store=st, conductor=cond).registry
    spec = next(t for t in reg.for_role("M") if t.name == "conductor.ack")
    props = (spec.params or {}).get("properties") or {}
    assert props["close"]["enum"] == ["acked", "completed"], props["close"]
