# -*- coding: utf-8 -*-
"""判据：收工通道的作用面 —— `stop(root_task_id=X)` 只收 X 那一支，不收调用者。

> 2026-11-28 口径变更（业主裁定，`temp/fmc/REPORT.md` R1 与 lead 复核）：
> 这一份的前一版要求"调用者自己那一行也必须是终态"。那条口径与"子树停只停
> 那一支"直接冲突，而且正是真机 `ode-cdc` 14:21:23 的根因之一：M 只想停
> D1 那一支，`disposed.closed` 里却含 `t-000001`（M 自己），于是 M 的循环
> 在下一个步边界被自己的终态行停掉，连"停完 D1 再派一个 D"都做不到。
> 现在改成两端：
>
> - 子树停：X 及 X 子树里的行落终态；调用者（不在 X 里）不写、
>   它的循环不停（step 之外的角色还能派活，见
>   `test_fix_cancel_scope_is_not_a_one_way_latch.py::test_a_...`）；
> - 全局停：调用者自己那一行仍然立刻落终态（老行为，这一支不变）。
"""
from __future__ import annotations

import pathlib

import pytest

from agentflow import agent_loop as AL
from agentflow.conductor import Conductor, LocalBackend, calling_as
from agentflow.store import Store
from agentflow.tools import build_registry

SID = "fixfinal"
TERMINAL = ("done", "cancelled", "failed")


def _row(cond: Conductor, *, role: str, parent: str, key: str) -> str:
    return cond._write_new_row({
        "task_id": "", "role": role, "action": "run", "called_by": "M",
        "parent_task_id": parent, "depth": 2, "input_key": key, "status": "running",
        "outcome": None, "refusal_reason": None, "instance": "", "detail": f"{role} 的一支",
        "error": None, "started_at": "2026-11-28T14:20:00+08:00", "ended_at": None,
        "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
    }, note=f"start:{role}")


def _env(tmp_path: pathlib.Path):
    """真台账 + 真 Conductor：调用者（M 顶趟）→ D 那一支 → D 的孙。"""
    ws = tmp_path / "ws"
    st = Store(ws)
    st.init()
    cond = Conductor(st, policy=None, backend=LocalBackend({}))
    top = cond.open_top_level_run("M", "收口：把论文包交了")
    child = _row(cond, role="D", parent=top, key="fixfinal@d")
    grand = _row(cond, role="G", parent=child, key="fixfinal@g")
    reg = build_registry(store=st, conductor=cond).registry
    return ws, st, cond, top, child, grand, reg


def _rows(st: Store) -> dict[str, dict]:
    return {str(r["task_id"]): r for r in st.rows("tasks")}


def _scope_problems(ws, st, cond, top, child, grand, reg) -> list[str]:
    """子树停的本体：X 那一支落终态；调用者不写、循环不停。"""
    with calling_as(top, "M", session_root=str(ws), sid=SID):
        out = reg.call("conductor.stop", role="M", reason="user", drain_sec=0.0,
                       notify=False, root_task_id=child)
    problems: list[str] = []
    if not out.ok:
        problems.append(f"`conductor.stop` 没成功（{out.error}）")
    rows = _rows(st)
    for tid, label in ((child, "X 那一行"), (grand, "X 的子树里的那一行")):
        row = rows.get(tid) or {}
        if str(row.get("status")) not in TERMINAL:
            problems.append(f"{label}（{tid}）不是终态：status={row.get('status')!r}")
        if not str(row.get("ended_at") or ""):
            problems.append(f"{label}（{tid}）没有 ended_at")
    caller = rows.get(top) or {}
    if str(caller.get("status")) in TERMINAL:
        problems.append(
            f"调用者自己那一行被子树停收掉了：status={caller.get('status')!r}"
            "（子树停只该停 X 那一支）")
    closed = (out.data.get("disposed") or {}).get("closed") or []
    if top in closed:
        problems.append(f"`disposed.closed` 里含调用者 {top}（子树停不许写它）")
    # 调用者的循环不许因为"子树停"停下（它的行还是 running）
    loop = AL.AgentLoop(role="M", session_root=ws, registry=None, seam=None,
                        conductor=cond, sid=SID, store=st, max_steps=1,
                        auto_secretary=False)
    loop.my_task_id = top
    run = AL.LoopRun(role="M", task="收口：把论文包交了")
    got = loop._user_stop_reason(run)
    if got:
        problems.append(f"调用者的循环被子树停停了（stop_reason={got!r}）")
    return problems


# ------------------------------------------------------------------ 子树停
def test_d_a_subtree_stop_closes_only_that_branch(tmp_path: pathlib.Path) -> None:
    """d（真跑）：`stop(root_task_id=X)` ⇒ X 与子树终态、调用者不动。"""
    ws, st, cond, top, child, grand, reg = _env(tmp_path)
    assert _scope_problems(ws, st, cond, top, child, grand, reg) == []
    rows = _rows(st)
    assert rows[child]["status"] in TERMINAL, rows[child]
    assert rows[child]["ended_at"], rows[child]
    assert rows[top]["status"] == "running", rows[top]


def test_d_the_unscoped_stop_still_lands_the_caller(tmp_path: pathlib.Path) -> None:
    """全局停的另一端：不给 `root_task_id` 时，调用者那一行仍然立刻是终态。"""
    ws, st, cond, top, child, grand, reg = _env(tmp_path)
    with calling_as(top, "M", session_root=str(ws), sid=SID):
        out = reg.call("conductor.stop", role="M", reason="user", drain_sec=0.0,
                       notify=False)
    assert out.ok, out
    row = _rows(st)[top]
    assert row["status"] in TERMINAL and row["ended_at"], row


def test_d_dispose_without_a_caller_does_not_guess(tmp_path: pathlib.Path) -> None:
    """d 的负控：不是某一趟循环发起的 dispose（没有台账号）⇒ 不写、也不假装写了。"""
    _ws, _st, cond, _top, child, _grand, _reg = _env(tmp_path)
    out = cond.dispose(scope_task_id=child)
    caller = dict(out.get("caller") or {})
    assert caller.get("checked") is False, caller
    assert caller.get("closed") is False, caller
    assert "没有台账号" in str(caller.get("why") or ""), caller


# ------------------------------------------------------------------ 反真空
def test_e_anti_vacuum_old_behavior_closing_the_caller_turns_d_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """e：把"调用者在作用面外就不写"摘掉（旧行为：也收调用者）⇒ d 必须红。"""
    ws, st, cond, top, child, grand, reg = _env(tmp_path)
    assert _scope_problems(ws, st, cond, top, child, grand, reg) == []
    ws2, st2, cond2, top2, child2, grand2, reg2 = _env(tmp_path / "again")

    def _closes_caller_too(self, scope, inside, text):  # noqa: ANN001
        # 旧行为：不管调用者在不在作用面里，都把它写成终态。
        from agentflow.conductor import current_task_id

        tid = str(current_task_id() or "")
        self.finish(tid, status="cancelled", outcome="cancelled",
                    detail=f"{text}（夹具：旧行为，把调用者也收掉）")
        return {"checked": True, "task_id": tid, "closed": True, "status": "cancelled",
                "ended_at": "", "why": "夹具：旧行为"}

    monkeypatch.setattr(Conductor, "_dispose_caller", _closes_caller_too)
    problems = _scope_problems(ws2, st2, cond2, top2, child2, grand2, reg2)
    assert problems, "摘掉作用面之后 d 仍然绿 ⇒ 这条判据没钉住『调用者不许被收』"
    assert any("调用者自己那一行被子树停收掉了" in p for p in problems), problems
