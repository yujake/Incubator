# -*- coding: utf-8 -*-
"""A-3 判据：一条 `running` 的代理行落终态时，当场补两侧名册。

判据（业主 A 补丁，产品落点 `Conductor._repair_roster_at_finish`，随 `919cd5d3` 落盘）：
一条代理行落终态时，若它的父名下还没有它、或它自己名下还有没落名册的子，必须当场
触发 `roster_repair` —— 不等父的下一次成功召唤，也不等谁被销号。顺序是先父后自己。

两端（同一份文件两条用例，各自独立可跑）：

1. 正控：`p`（running，父 `top`）落终态时，`top` 名下的 `p` 与 `p` 名下的 `c`
   都必须在这一次 `finish` 里被补进名册；触发顺序 = 先父后自己。
2. 反真空：把 `_repair_roster_at_finish` 打桩成 no-op，同样三行落下之后两个名册
   都必须还是空的 —— 正控的绿只可能来自那一次触发，不是夹具顺手写进去的。

为什么这条判据必须在这里（不是只在 temp 的补丁树上跑）：`tests/` 才是 CI 会跑的面；
临时树上的绿证明不了当前 HEAD 上的绿。
"""
from __future__ import annotations

import json
import pathlib

import pytest

from agentflow.conductor import Conductor, LocalBackend
from agentflow.secretary import Secretary
from agentflow.store import Store

BR = "2026-12-09T08:13:00+08:00"


def _env(tmp_path: pathlib.Path) -> tuple[Conductor, str, pathlib.Path]:
    ws = tmp_path / "ws"
    st = Store(ws)
    st.init()
    cond = Conductor(st, policy=None, backend=LocalBackend({}))
    cond.secretary = Secretary("M", root=ws, store=st, enable_model=False)
    cond.roster_sink = cond.secretary
    top = cond.open_top_level_run("M", "判据夹具：顶趟")
    return cond, str(top), ws


def _row(cond: Conductor, parent: str, *, role: str, status: str, tag: str,
         ended: bool) -> str:
    return str(cond._write_new_row({
        "role": role, "action": "", "called_by": "M",
        "parent_task_id": parent, "depth": 2, "input_key": f"judge:{tag}",
        "status": status, "outcome": ("ok" if ended else None),
        "refusal_reason": None, "instance": f"{role}#{tag}",
        "detail": "判据夹具：一条还没收口的代理行" if not ended else "判据夹具：一条已收口的代理行",
        "error": None, "started_at": BR, "ended_at": (BR if ended else None),
        "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": ["conductor:admitted"],
    }, note=f"judge:{tag}"))


def _named(ws: pathlib.Path, owner: str) -> list[str]:
    path = ws / "out" / "roster" / f"{owner}.jsonl"
    if not path.is_file():
        return []
    rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
    return [str(r.get("task_id")) for r in rows
            if str(r.get("kind") or "") == "add" and r.get("task_id")]


def _spy(cond: Conductor) -> list[str]:
    calls: list[str] = []
    real = cond.secretary.roster_repair

    def spy(*, owner: str, named=None):
        calls.append(owner)
        return real(owner=owner, named=named)

    cond.secretary.roster_repair = spy
    return calls


def test_a_row_landing_terminal_repairs_its_owner_and_its_children(
        tmp_path: pathlib.Path) -> None:
    """正控：落终态那一刻补进「父名下的它」与「它名下的子」，顺序先父后自己。"""
    cond, top, ws = _env(tmp_path)
    p = _row(cond, top, role="D", status="running", tag="P", ended=False)
    c = _row(cond, p, role="F", status="done", tag="C", ended=True)
    assert _named(ws, top) == [] and _named(ws, p) == [], "夹具前提：两个名册都还没写过"

    calls = _spy(cond)
    cond.finish(p, status="done", outcome="no_result", detail="判据夹具：落终态")

    assert calls == [top, p], (
        "落终态没有按「先父、后自己」补名册；实际调用 = "
        f"{calls}（摘掉触发时这里是空表）", calls)
    assert p in _named(ws, top), (
        "父名下没补上这一行：它自己结束了，父不会再成功召唤它", _named(ws, top))
    assert c in _named(ws, p), (
        "它名下没补上这个子：它一落终态，这个子再也不会等来下一次召唤", _named(ws, p))


def test_anti_vacuum_without_the_repair_both_rosters_stay_empty(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空：把触发摘成 no-op ⇒ 同样三行落下之后，两个名册都必须还是空的。

    这一条是「正控量的就是这一次触发」的机器证明：夹具自己不会顺手写名册，
    名册里的行只可能来自 `_repair_roster_at_finish`。
    """
    cond, top, ws = _env(tmp_path)
    p = _row(cond, top, role="D", status="running", tag="P2", ended=False)
    _row(cond, p, role="F", status="done", tag="C2", ended=True)
    monkeypatch.setattr(Conductor, "_repair_roster_at_finish",
                        lambda self, row: None, raising=False)
    calls = _spy(cond)
    cond.finish(p, status="done", outcome="no_result", detail="判据夹具：落终态")

    assert calls == [], ("触发摘掉后仍有人调 roster_repair", calls)
    assert _named(ws, top) == [] and _named(ws, p) == [], (
        "反真空不成立：触发摘掉之后名册里还是有行，正控量的不是这次触发",
        _named(ws, top), _named(ws, p))
