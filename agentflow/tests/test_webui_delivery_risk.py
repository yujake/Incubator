# -*- coding: utf-8 -*-
"""网页 `/api/state` 的 `delivery_risk`：三态不折平，读数只有一个判据。

现场（`temp/audit-silent/REPORT.md` 的 B1）：`delivery_risk` 只写进收工门的
`readings`，全仓 0 读者 —— 页面上「这一趟会不会零交付」没有答案，读的人只能等
final 闸连拒三次才知道。这一格现在进 `/api/state` 的 `snapshot()`，值逐字取自
`autoretire.delivery_risk`（与 final 闸、收工门同一处判据），本判据钉三态：

1. 最小工作区里有「待机 + timer」节点 ⇒ `would_refuse` 且 `named` 逐号点名；
2. 把那条 timer 清掉 ⇒ `ok`（不是「还没查」）；
3. 台账读不出来 ⇒ `unknown`（不是 `ok`，也不是 `would_refuse`）。

反真空：把 `snapshot()` 里那一格摘掉 ⇒ `_cell_problems()` 必须红。
"""
from __future__ import annotations

import pathlib
from typing import Any

import pytest

from agentflow import clock as CLK
from agentflow.store import Store
from agentflow.webui import readers as RD
from agentflow.webui import state as ST


def _workspace(tmp_path: pathlib.Path) -> tuple[pathlib.Path, str]:
    """最小工作区：根 M + 一个已落终态的子 D（`t-000002`）。"""
    root = tmp_path / "ws"
    root.mkdir(parents=True)
    store = Store(root)
    store.init()
    with store.tx("tasks") as tx:
        tx.upsert("tasks", {
            "task_id": "t-000001", "role": "M", "action": "run",
            "called_by": "user", "status": "running",
            "started_at": "2026-12-02T00:00:00+08:00"})
        tx.upsert("tasks", {
            "task_id": "t-000002", "role": "D", "action": "research",
            "called_by": "M", "parent_task_id": "t-000001",
            "status": "done", "outcome": "ok", "detail": "夹具：已收工",
            "started_at": "2026-12-02T00:00:01+08:00",
            "ended_at": "2026-12-02T00:00:02+08:00"})
    return root, "t-000002"


def _cell(root: pathlib.Path) -> dict[str, Any]:
    """走 `/api/state` 的读模型（`state_face` 的 snapshot 就是端点回的那份）。"""
    face = RD.state_face(root)
    assert isinstance(face.get("snapshot"), dict), face
    return face["snapshot"].get("delivery_risk") or {}


def _cell_problems(cell: object, *, expect: str) -> list[str]:
    """这一格够不够钉住某一态（空 = 通过）。反真空也复用它。"""
    problems: list[str] = []
    if not isinstance(cell, dict) or not cell:
        return ["快照里没有 delivery_risk 这一格"]
    if cell.get("state") != expect:
        problems.append(f"state 期望 {expect!r}，读到 {cell.get('state')!r}")
    if expect == "would_refuse" and not cell.get("named"):
        problems.append("would_refuse 必须逐号点名 named")
    if expect == "ok" and cell.get("would_refuse"):
        problems.append("ok 却带着 would_refuse=True")
    if expect == "unknown" and cell.get("checked"):
        problems.append("unknown 却声称 checked=True")
    for key in ("checked", "complete", "would_refuse", "named", "reason"):
        if key not in cell:
            problems.append(f"缺键 {key}")
    return problems


def test_a_idle_node_with_a_timer_is_would_refuse_and_named(
        tmp_path: pathlib.Path) -> None:
    """正控（a）：待机 + timer ⇒ would_refuse，且把号的原文点出来。"""
    root, tid = _workspace(tmp_path)
    timer = CLK.start_timer(root, after_sec=3600, task_id=tid, to="self",
                            reason="夹具：待机等计时器")
    cell = _cell(root)
    assert _cell_problems(cell, expect="would_refuse") == [], cell
    assert cell.get("named") == [tid], cell
    assert timer.timer_id in str(cell.get("reason") or ""), cell


def test_b_clearing_the_timer_is_ok(tmp_path: pathlib.Path) -> None:
    """正控（b）：清掉那条 timer ⇒ ok（"查过了、会收"，不是"还没查"）。"""
    root, tid = _workspace(tmp_path)
    timer = CLK.start_timer(root, after_sec=3600, task_id=tid, to="self",
                            reason="夹具：待机等计时器")
    assert _cell(root).get("state") == "would_refuse"
    _timer, state = CLK.cancel_timer(root, timer.timer_id)
    assert state == "cancelled", state
    cell = _cell(root)
    assert _cell_problems(cell, expect="ok") == [], cell
    assert cell.get("named") == [], cell


def test_c_an_unreadable_ledger_is_unknown_not_ok(tmp_path: pathlib.Path) -> None:
    """正控（c）：台账读不出来 ⇒ unknown（不是 ok，也不是 would_refuse）。"""
    root, _tid = _workspace(tmp_path)
    (root / "data" / "tasks.json").write_text("{not json", encoding="utf-8")
    cell = _cell(root)
    assert _cell_problems(cell, expect="unknown") == [], cell
    assert cell.get("state") != "ok"
    # 反真空：同一格在修好的台账上是 ok —— 证明 unknown 不是恒真。
    assert _cell_problems(_cell((_workspace(tmp_path / "ok")[0])),
                          expect="ok") == []


def test_d_removing_the_cell_turns_the_check_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空（d）：把快照里那一格摘掉 ⇒ 判据必须红。"""
    root, _tid = _workspace(tmp_path)
    assert _cell_problems(_cell(root), expect="ok") == []
    blank = dict(ST.snapshot(root))
    blank.pop("delivery_risk", None)
    assert _cell_problems(blank.get("delivery_risk"), expect="ok"), (
        "把 delivery_risk 那一格摘掉之后判据仍然绿 ⇒ 反真空失效")
