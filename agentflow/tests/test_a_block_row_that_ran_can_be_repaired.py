# -*- coding: utf-8 -*-
"""判据：`block` 是"真跑过"的终态，名册写口拒过的这一类号必须能被补名。

## 为什么要有这一条（真机 `my-research-1` 的形态）

`t-001032` 在派活时点名 `B-num47`，名册写口因 `reuse` / `want_name` 互斥受控拒；
派活照跑，它跑了 2h33m、烧了 4046049 tokens、留下产物，最后按阻塞类终态收：
`status="block"`、`outcome=null`、`ended_at` 非空。收口兜底（`roster_repair`）
对"被拒过的号"要求 `ran_but_unnamed`，而它的第一条件读 `RAN_STATUSES`
（改前 `done` / `failed` / `cancelled`）⇒ `block` 不在里面 ⇒ 永远修不到 0。

业主 2026-12-09 批：`block` 算"真跑过"（它确实跑过 steps / LLM、挂了时钟，
只是没做完），所以把它加进 `RAN_STATUSES`。

## 这一组守什么

1. 正控：一条 `block` 且被写口拒过的号 ⇒ `roster_repair` 补出新名字，三格留痕齐
   （`named_after_run` / `requested_name` / `refusal_code`），第二次幂等；
2. 反真空：把 `block` 从 `RAN_STATUSES` 摘掉 ⇒ 同一条号一行都补不出来
   —— 证明补名这一格数的就是 `block` 这个取值，不是夹具顺手写进去的。
"""
from __future__ import annotations

import json
import pathlib

import pytest

import agentflow.secretary_axis as AX
from agentflow.conductor import Conductor, LocalBackend
from agentflow.secretary import Secretary
from agentflow.store import Store

BR = "2026-12-09T07:16:45+08:00"


def _env(tmp_path: pathlib.Path) -> tuple[Conductor, str, pathlib.Path]:
    ws = tmp_path / "ws"
    st = Store(ws)
    st.init()
    cond = Conductor(st, policy=None, backend=LocalBackend({}))
    cond.secretary = Secretary("M", root=ws, store=st, enable_model=False)
    cond.roster_sink = cond.secretary
    top = cond.open_top_level_run("M", "判据夹具：block 也算跑过")
    return cond, str(top), ws


def _block_child(cond: Conductor, parent: str, tag: str) -> str:
    """一条阻塞类终态的行：跑过（有开始 / 结束时刻、有产物），但没做完。"""
    return str(cond._write_new_row({
        "role": "B", "action": "", "called_by": "D",
        "parent_task_id": parent, "depth": 2, "input_key": f"judge:{tag}",
        "status": "block", "outcome": None, "refusal_reason": None,
        "instance": "B#2", "detail": "判据夹具：跑过、没做完，按阻塞类终态收",
        "error": None, "started_at": BR, "ended_at": "2026-12-09T09:49:44+08:00",
        "tokens": 4046049, "usd": 0.08841,
        "artifacts": ["mss:000071#kind=polish"], "inputs": ["conductor:admitted"],
    }, note=f"judge:block:{tag}"))


def _refuse(cond: Conductor, owner: str, task_id: str) -> None:
    ok, why = cond.secretary.roster_refusal_note(
        owner=owner, task_id=task_id, name="B-num47",
        refusal_code="", problem="reuse、want_name 不能同时给")
    assert ok, why


def _adds(ws: pathlib.Path, owner: str) -> list[dict]:
    path = ws / "out" / "roster" / f"{owner}.jsonl"
    if not path.is_file():
        return []
    rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()
            if x.strip()]
    return [r for r in rows if str(r.get("kind") or "") == "add"]


def test_a_block_row_is_repaired_into_the_roster(tmp_path: pathlib.Path) -> None:
    """正控：`block` 的号被写口拒过 ⇒ 收口兜底补名，三格留痕齐，且幂等。"""
    cond, parent, ws = _env(tmp_path)
    child = _block_child(cond, parent, "t-001032")
    _refuse(cond, parent, child)

    # 无名那一格也要看得见它（与 roster_repair 共用同一个 ran_but_unnamed）。
    unnamed = cond.secretary.unnamed_children()
    assert unnamed.get("checked") is True, unnamed
    assert child in [str(r.get("task_id")) for r in (unnamed.get("rows") or [])], unnamed

    named: list[dict] = []
    fixed, why, skipped = cond.secretary.roster_repair(owner=parent, named=named)
    assert (fixed, why, skipped) == (1, "", []), (fixed, why, skipped, named)
    assert len(named) == 1 and named[0].get("task_id") == child, named
    assert named[0].get("named_after_run") is True, named
    assert named[0].get("requested_name") == "B-num47", named
    assert str(named[0].get("name") or "").startswith("B"), named

    rows = [r for r in _adds(ws, parent) if str(r.get("task_id")) == child]
    assert len(rows) == 1, rows
    assert rows[0].get("named_after_run") is True, rows
    assert rows[0].get("requested_name") == "B-num47", rows
    assert str(rows[0].get("name") or "") == str(named[0].get("name")), rows

    # 幂等：同一号不许补两次。
    assert cond.secretary.roster_repair(owner=parent) == (0, "", [])


def test_removing_block_from_ran_statuses_makes_it_unrepairable(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空：把 `block` 从 `RAN_STATUSES` 摘掉 ⇒ 同一条号一行都补不出来。"""
    cond, parent, ws = _env(tmp_path)
    child = _block_child(cond, parent, "t-001032")
    _refuse(cond, parent, child)

    monkeypatch.setattr(AX, "RAN_STATUSES",
                        tuple(s for s in AX.RAN_STATUSES if s != "block"))
    assert cond.secretary.roster_repair(owner=parent) == (0, "", [])
    assert [r for r in _adds(ws, parent) if str(r.get("task_id")) == child] == []
    assert cond.secretary.unnamed_children().get("count") == 0
