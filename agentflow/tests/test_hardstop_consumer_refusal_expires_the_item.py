# -*- coding: utf-8 -*-
"""硬断点④：收件侧自己拒（started=False）时，板项收成 expired，不留永久 queued。

## 这一份钉的是哪一件事

`_ensure_consumer` 改前只有第 ⑤' 支（`resume_refusal` 拒）会 `expire_item`；
执行侧返回 `started=False` 那一支只写读数 ⇒ 板项永久 `queued`，而"名下还有未消的
板项"是 `retire` / 收工门的拒因。2026-12-11 审计 §5-5。

修法：`started=False` 且执行侧明确说了"拒"（`refused=True` 或带受控 `code`）⇒
`expire_item`；执行侧崩了（没有 refused/code，例如行读不到 / 改不回 running）
是另一档，板项留着下次还能投，不许收掉。

## 三条判据

- a 正控：执行侧返回 `started=False, refused=True, code=target_closed`
  ⇒ 板项 `item_state=done` / `item_close=expired`、`last_consumer_reading.expired` 有读数。
- b 反真空：把 `expire_item` 打桩成空实现 ⇒ 同一现场板项仍是 `queued`
  （证明 a 真的在读那一步）。
- c 负控：执行侧崩了（`started=False` 但没有 refused/code）⇒ 板项仍是 `queued`
  （不许把"暂时投不出去"当成"永远不会被处理"）。
"""
from __future__ import annotations

import pathlib
from typing import Any

import pytest

from agentflow.conductor import Conductor
from agentflow.policy import Policy
from agentflow.store import Store


def _env(tmp_path: pathlib.Path) -> tuple[Store, Conductor, str]:
    ws = tmp_path / "ws"
    st = Store(ws)
    st.init()
    cond = Conductor(st, policy=Policy())
    target = str(cond.open_top_level_run("M", "硬断点④：收件侧拒"))
    cond.finish(target, status="done", outcome="ok", detail="收工（判据夹具）")
    return st, cond, target


def _open(cond: Conductor, target: str, key: str) -> str:
    return cond.open_item(kind="message", role="M", expects="ack", action="message",
                          summary="同伴的一条留言", called_by="D",
                          parent_task_id=target, depth=1, input_key=key)


def _refused_runner(task_id: str, **_: Any) -> dict[str, Any]:
    return {"started": False, "refused": True, "code": "target_closed",
            "task_id": task_id, "reason": "同号续跑被拒（判据夹具）"}


def test_a_a_refused_execution_side_expires_the_item(tmp_path: pathlib.Path) -> None:
    """a 正控：执行侧自己拒 ⇒ 板项收成 expired。"""
    _st, cond, target = _env(tmp_path)
    cond.resume_runner = _refused_runner
    item = _open(cond, target, "message@D:hs4a")
    reading = dict(getattr(cond, "last_consumer_reading", {}) or {})
    assert reading.get("started") is False, reading
    assert reading.get("refused") is True, reading
    assert (reading.get("expired") or {}).get("closed") is True, reading
    row = dict(cond._task(item) or {})
    assert str(row.get("item_state")) == "done", row
    assert str(row.get("item_close")) == "expired", row
    assert str(row.get("status")) == "done", row


def test_b_without_expire_item_the_item_stays_queued(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """b 反真空：收口那一步被打桩成空 ⇒ 同一现场板项仍然是 queued（a 不是空跑）。"""
    _st, cond, target = _env(tmp_path)
    cond.resume_runner = _refused_runner

    def _no_expire(self: Conductor, item_id: str, **kw: Any) -> dict[str, Any]:
        return {"state": "", "closed": False, "why": "判据：把收口打桩成空"}

    monkeypatch.setattr(Conductor, "expire_item", _no_expire)
    item = _open(cond, target, "message@D:hs4b")
    row = dict(cond._task(item) or {})
    assert str(row.get("item_state")) == "queued", row
    assert not str(row.get("item_close") or ""), row
    reading = dict(getattr(cond, "last_consumer_reading", {}) or {})
    assert (reading.get("expired") or {}).get("closed") is False, reading


def test_c_a_crashed_execution_side_leaves_the_item_queued(
        tmp_path: pathlib.Path) -> None:
    """c 负控：执行侧崩了（没有 refused/code）⇒ 板项留着，下一拍/人工还能投。"""
    _st, cond, target = _env(tmp_path)

    def _crashed(task_id: str, **_: Any) -> dict[str, Any]:
        return {"started": False, "task_id": task_id,
                "reason": "台账那一行改不回 running（判据夹具）"}

    cond.resume_runner = _crashed
    item = _open(cond, target, "message@D:hs4c")
    row = dict(cond._task(item) or {})
    assert str(row.get("item_state")) == "queued", row
    reading = dict(getattr(cond, "last_consumer_reading", {}) or {})
    assert reading.get("started") is False, reading
    assert not reading.get("refused"), reading
    assert not reading.get("expired"), reading
