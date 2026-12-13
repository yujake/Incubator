# -*- coding: utf-8 -*-
"""硬断点②：父退场先受控处置在跑的子，迟到的花销仍写回台账。

## 这一份钉的是哪一件事

`_settle_children_at_exit` 改前只 `finish(cut_off_by_parent)`，不碰执行：
台账说"被父掐断"，子线程继续跑完、继续花钱；而它的终态被父先占了
（`finish` 幂等先到先得），后续花销只能走"迟到终态"那条路才写得回
`tasks.tokens`。2026-12-11 审计 §5-2。

修法两半：
- 退场先 `_cancel_children_at_exit`（只切那一支的 `cancel_scope`，不是全局），
  再最多等 `child_exit_cancel_sec`；
- `finish` 的幂等分支把调用方声明的 tokens/usd 交给 `_charge_and_settle` 的
  "迟到终态"分支按差额补账 —— 花销继续写回，且不双记。

## 两条判据

- a 正控：子尊重取消信号 ⇒ 它自己收成 `cancelled`、花销写回（`tasks.tokens`
  与账本同为 1000），父的退场读数点名"切了取消信号"。
- b 反真空：这一趟没有取消信号（`token=None`）⇒ 读数说"没有被处置"，
  子被父写成 `cut_off_by_parent`；放行后它的迟到花销仍然写回 1000。

两条都断"账本与台账同值"：花销只进账、不写回，正是 `verify` 的
`usage_task_total_mismatch` 那一档。
"""
from __future__ import annotations

import pathlib
import threading
import time
from typing import Any, Mapping

import pytest

from agentflow.agent_loop import AgentLoop, LoopRun
from agentflow.conductor import Conductor
from agentflow.llmseam import LlmSeam
from agentflow.policy import Policy
from agentflow.store import Store
from agentflow.tokenmeter import Charge
from agentflow.tools import build_registry


class _ChildBackend:
    """子线程的后半：尊重取消信号就自己收；不认信号就等父放行。

    钱记在账本上（与 `llmseam` 的真实路径同形：每一笔调用直接进 `usage_ledger`），
    这样"迟到的花销有没有写回"与"有没有双记"才都看得见。
    """

    name = "coop"

    def __init__(self) -> None:
        self.cond: Any = None
        self.gate = threading.Event()

    def known_roles(self) -> list[str]:
        return ["C"]

    def resolve(self, role: str, instance: str = "") -> Any:  # pragma: no cover - 接口
        return self

    def _spend(self, role: str, task_id: str) -> None:
        self.cond.meter.charge(Charge(
            role=role, scope="reason", tokens_out=1000, usd=0.5,
            task_id=str(task_id or ""), note="判据：子这一趟的真实花销"))

    def call(self, role: str, action: str, params: Mapping[str, Any], *, token: Any,
             instance: str = "", task_id: str = "") -> Any:
        cancelled_for = getattr(token, "cancelled_for", None)
        if callable(cancelled_for):
            for _ in range(2000):        # 最多 10 秒（10ms 一片）
                if cancelled_for(str(task_id or "")):
                    self._spend(role, str(task_id or ""))
                    return {"status": "cancelled", "outcome": "cancelled",
                            "detail": "父退场切了取消信号"}
                time.sleep(0.005)
        self.gate.wait(timeout=20.0)
        self._spend(role, str(task_id or ""))
        return {"outcome": "ok", "detail": "放行之后跑完"}


class _NoSignal:
    """一个没有取消口的 token 替身：子线程只认"父放行"，不认取消。"""


def _env(tmp_path: pathlib.Path) -> tuple[Store, Conductor, AgentLoop, _ChildBackend, str]:
    ws = tmp_path / "ws"
    st = Store(ws)
    st.init()
    backend = _ChildBackend()
    cond = Conductor(st, policy=Policy(), backend=backend)
    backend.cond = cond
    parent = str(cond.open_top_level_run("M", "硬断点②：父退场"))
    reg = build_registry(store=st, conductor=cond, workspace_root=ws).registry
    loop = AgentLoop(role="M", session_root=ws, registry=reg, conductor=cond,
                     seam=LlmSeam(role="M", session_root=ws, gateway=None,
                                  price=(0.0, 0.0), sid="hs2"),
                     store=st, sid="hs2", workspace_root=str(ws))
    loop.my_task_id = parent
    return st, cond, loop, backend, parent


def _wait(predicate: Any, *, timeout: float = 10.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()


def test_a_exit_cancels_the_child_and_keeps_its_spend(
        tmp_path: pathlib.Path) -> None:
    """a 正控：子被取消信号收住 ⇒ 它自己的档 + 花销写回，父不把它标成 cut_off。"""
    st, cond, loop, backend, parent = _env(tmp_path)
    loop.token = cond.token
    loop.child_exit_drain_sec = 0.0
    loop.child_exit_cancel_sec = 2.0
    handle = cond.summon_preemptible("C", "", {"task": "长活"}, by="M",
                                     parent_task_id=parent, input_key="hs2a")
    tid = str(handle.task_id or "")
    loop._register_child_handle(handle, kind="summon", calls=[])
    run = LoopRun(role="M", task="硬断点②")
    loop._settle_children_at_exit(run=run)

    assert handle.wait(5.0), handle.describe()
    row = dict(cond._task(tid) or {})
    assert str(row.get("status")) == "cancelled", row
    assert str(row.get("outcome")) == "cancelled", row
    assert int(row.get("tokens") or 0) == 1000, row
    assert int(cond.meter.tokens_for(tid)) == 1000, cond.meter.tokens_for(tid)
    assert tid not in list(run.cut_off_children), run.cut_off_children
    assert any("切了取消信号" in str(n) for n in run.notes), run.notes
    backend.gate.set()


def test_b_without_a_cancel_signal_the_child_is_cut_off_and_its_late_spend_lands(
        tmp_path: pathlib.Path) -> None:
    """b 反真空：没有取消信号 ⇒ 读数说没处置、父写 cut_off；放行后花销仍写回。"""
    st, cond, loop, backend, parent = _env(tmp_path)
    loop.token = None
    loop.child_exit_drain_sec = 0.0
    loop.child_exit_cancel_sec = 0.05
    handle = cond.summon_preemptible("C", "", {"task": "长活"}, by="M",
                                     parent_task_id=parent, input_key="hs2b",
                                     token=_NoSignal())
    tid = str(handle.task_id or "")
    loop._register_child_handle(handle, kind="summon", calls=[])
    run = LoopRun(role="M", task="硬断点②反真空")
    loop._settle_children_at_exit(run=run)

    row0 = dict(cond._task(tid) or {})
    assert str(row0.get("outcome")) == "cut_off_by_parent", row0
    assert tid in list(run.cut_off_children), run.cut_off_children
    assert any("没有可用的取消信号" in str(n) for n in run.notes), run.notes
    backend.gate.set()
    assert _wait(lambda: handle.done()), handle.describe()
    row1 = dict(cond._task(tid) or {})
    assert str(row1.get("outcome")) == "cut_off_by_parent", row1
    assert int(row1.get("tokens") or 0) == 1000, row1
    assert int(cond.meter.tokens_for(tid)) == 1000, cond.meter.tokens_for(tid)
