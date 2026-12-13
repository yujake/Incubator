# -*- coding: utf-8 -*-
"""判据：开板排序与读数诚实（④ 治本，2026-12-13）。

## 现场 A（`agentflow/temp/retire-dirty/REPORT.md` §5 R4）

`t-000318` 的 `open_items_of` 有 65 项，按 `(started_at="", task_id)` 排序，
`t-000242`（`v-resubmit@000169…`，有父、`expects=work`）排第 64/65——前面 63 条
全是 `parent=None` 的角色广播项（11 条 `b-register@` + 52 条 `tier@`）。
开板窗口 8 条 ⇒ 起跑永远看不到它。

## 现场 B（同报告 §4.4）

`_final_gate_reading` 在 `machine.refuse` 那一支提前 return，`count` 保持初值 0；
`final_refusal_beats_text` 拿 0 比 0 ⇒ 收尾语写"在册节点已清空"（真机 07:32 是
57 个在册、t-000230 从未销号）。

## 判据

| # | 造什么 | 期望 |
|---|---|---|
| a | 63 条无父广播 + 2 条有父 work，window=8 | 两条 work 都进前 8（正控） |
| b | 用老排序键取前 8 | 两条 work 都不在（反真空：a 的绿来自排序改写） |
| c | `count=None` | 收尾语不说"已清空"，且明说"没读到" |
| d | `count=0`（对照） | 仍说"已清空"（证明 c 不是把整句删了） |
| e | `_final_gate_reading` 的 machine 拒支 | `count` 是 `None`，不是初值 0 |
"""
from __future__ import annotations

import pathlib
from typing import Any

from agentflow import agent_loop as AL
from agentflow import schema as S
from agentflow.conductor import Conductor, LocalBackend
from agentflow.store import Store


def _ws(tmp_path: pathlib.Path) -> tuple[Store, Conductor]:
    st = Store(tmp_path / "ws")
    st.init()
    return st, Conductor(st, policy=None, backend=LocalBackend({}))


def _my_task(cond: Conductor) -> str:
    with cond.store.tx("tasks", actor="test", note="fixture") as tx:
        return cond._row_with_id(tx, {
            "role": "M", "action": "", "called_by": "user", "depth": 1,
            "status": "running", "instance": "M1",
            "started_at": "2026-12-13T07:17:19+08:00",
            "artifacts": [], "inputs": []}, note="fixture")


def _board(cond: Conductor, me: str) -> tuple[list[str], list[str]]:
    """63 条无父广播 + 2 条有父 work（与真机同一形态）。"""
    specs: list[dict[str, Any]] = []
    details: list[str] = []
    for i in range(63):
        specs.append({"kind": "notice", "role": "M", "expects": "work",
                      "action": "notice", "summary": f"广播 {i}",
                      "called_by": "D", "parent_task_id": None,
                      "depth": 2, "input_key": f"tier@{i}",
                      "recipient_instance": "M1"})
        details.append(f"广播项 {i}")
    for i in range(2):
        specs.append({"kind": "notice", "role": "M", "expects": "work",
                      "action": "notice", "summary": f"挂我名下 {i}",
                      "called_by": "V", "parent_task_id": me,
                      "depth": 2, "input_key": f"v-resubmit@{i}",
                      "recipient_instance": "M1"})
        details.append(f"要给 V 重送的活 {i}")
    return cond.open_items_many(specs, details=details), details


def test_a_owned_work_items_enter_the_first_window(tmp_path: pathlib.Path) -> None:
    """a（正控）：65 项里两条有父 work 都进 window=8。"""
    st, cond = _ws(tmp_path)
    me = _my_task(cond)
    items, _ = _board(cond, me)
    owned = items[-2:]

    text, ids, problems = AL.board_digest(cond, my_task_id=me, window=8)

    assert not problems, problems
    assert set(owned) <= set(ids), (
        "有父的 work 项被广播项挤出了前 8："
        f"owned={owned} ids={ids}\n{text}")


def test_b_with_the_old_sort_the_owned_items_fall_out(tmp_path: pathlib.Path) -> None:
    """b（反真空）：用老键 `(started_at, task_id)` 取前 8 ⇒ 两条 work 都不在。"""
    st, cond = _ws(tmp_path)
    me = _my_task(cond)
    items, _ = _board(cond, me)
    owned = items[-2:]
    rows = list(cond.open_items_of(me))
    rows.sort(key=lambda r: (str(r.get("started_at") or ""),
                             str(r.get("task_id") or "")))
    old_pick = [str(r["task_id"]) for r in rows[:8]]
    assert not (set(owned) & set(old_pick)), (
        "老排序下这两条居然也在前 8 ⇒ a 的绿证明不了排序改写在承重", old_pick)
    # 新键：两条都进前 8。
    rows.sort(key=AL.board_item_sort_key)
    new_pick = [str(r["task_id"]) for r in rows[:8]]
    assert set(owned) <= set(new_pick), (owned, new_pick)


def test_c_a_none_count_never_claims_the_ledger_is_empty() -> None:
    """c：`count=None` ⇒ 不许说"已清空"，要明说"没读到"。"""
    seen = AL.final_refusal_beats_text(
        {"checked": True, "count": None},
        {"checked": True, "count": None, "reason": "machine"})
    assert "已清空" not in seen, seen
    assert "没读到" in seen and "count=None" in seen, seen


def test_d_zero_still_says_empty_so_c_is_not_a_deletion() -> None:
    """d（对照）：`count=0` 仍走"已清空"那一档（c 只是把 None 分出来）。"""
    seen = AL.final_refusal_beats_text(
        {"checked": True, "count": 0},
        {"checked": True, "count": 0})
    assert "已清空" in seen, seen


class _Run:
    def __init__(self) -> None:
        self.notes: list[str] = []


class _Shell:
    role = S.CONDUCTOR_ROLE
    my_task_id = "t-000001"

    def __init__(self) -> None:
        self.conductor = None


def test_e_the_machine_refusal_branch_sets_count_none(monkeypatch) -> None:
    """e：machine 拒支提前 return 时 `count` 必须是 None（不是初值 0）。"""
    monkeypatch.setattr(AL, "closing_readings_summary", lambda self: {})
    monkeypatch.setattr(AL, "closing_gate_requirement",
                        lambda self: {"required": False, "checked": True,
                                      "root": "", "why": ""})
    monkeypatch.setattr(AL, "closing_gate_consulted",
                        lambda self: {"consulted": True})
    monkeypatch.setattr(AL, "no_gate_declaration",
                        lambda root: {"declared": False, "path": "", "reason": ""})
    monkeypatch.setattr(AL, "closing_final_authority",
                        lambda self, **kw: {"refuse": False})
    monkeypatch.setattr(AL, "closing_machine_gate",
                        lambda self, **kw: {"refuse": True, "code": "machine_fail",
                                            "why": "夹具：门 fail",
                                            "how_to_fix": "夹具"})

    reading = AL.AgentLoop._final_gate_reading(_Shell(), _Run())

    assert reading.get("count") is None, reading
    assert reading.get("checked") is True and reading.get("complete") is False, reading
