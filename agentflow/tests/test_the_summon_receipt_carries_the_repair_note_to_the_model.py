# -*- coding: utf-8 -*-
"""判据：兜底自愈补出来的名字（补名那句）必须回到模型面，不许只活在句柄里。

## 这条判据钉的是哪一根因

名册写口撞名时是受控拒绝（`name_taken`），而收口/下一次成功召唤会跑兜底自愈，
给被拒过的真跑过的号补一个新名字。补名这件事由 `Conductor._register_roster` 算成
一句 `note`（`补名：t-…（它点名的 X 被拒：name_taken）⇒ 补成 Y`），并且已经挂在
`SummonHandle.roster_reading()["roster_note"]` 与 `SummonResult.roster_note` 上。
但模型面（`agent_loop._carry_roster_reading` 与 `conductor_tools._summon_dict`）
改前只交回 `roster_name` / `roster_problem`，把这句丢了。

后果是确定的：父只从回执里学"这一趟叫 V8"，不知道同一趟里自愈已经把 V9 用掉，
于是它下一次按序号点名 V9 —— 撞 `name_taken`，那个子代理直到收口前都没有名册行。
本组不测"父会不会犯错"，只测"父拿不拿得到那一句"。

## 两端都测

1. 可抢占派活那一支（真机上绝大多数，也是这次现场的那一支）：
   `_do_summon` 的返回值必须带 `roster_note`，且里面点名被拒的旧名与补成的新名；
2. 主控工具面：`_summon_dict` 的返回值与 `conductor.summon` 的 `returns=` 声明
   都必须有 `roster_note`（B 拿得到、M 拿不到等于半个修）；
3. 反真空：把句柄那一格摘空 ⇒ 回执不带这句，判据当场红（不是靠别处顺手给）。

为什么断言写在"模型面的那个 dict"上而不是句柄上：句柄一直有这一格（改前就有，
`conductor.SummonHandle.roster_reading`），丢的是两次投影 —— 判据必须量投影。
"""
from __future__ import annotations

import pathlib
import threading
import types
from typing import Any

import pytest

from agentflow.agent_loop import AgentLoop
from agentflow.conductor import Conductor, LocalBackend, SummonHandle
from agentflow.llmseam import LlmSeam
from agentflow.store import Store
from agentflow.tools import build_registry
from agentflow.tools.conductor_tools import _summon_dict

SID = "s-receipt-carries-the-note"
BR = "2026-12-08T21:00:00+08:00"


class _BlockingBackend:
    """进来就卡住的后端：把句柄钉在 `running`（可抢占那一支的早返）。"""

    def __init__(self) -> None:
        self.entered = threading.Event()
        self.release = threading.Event()
        self.store: Any = None

    def call(self, role, action, params, *, token, instance="", task_id=""):
        self.entered.set()
        self.release.wait(timeout=10.0)
        return {"outcome": "ok", "detail": "判据夹具：跑完了", "checked": True}


class _Gate:
    spec = type("Spec", (), {"model": "stub", "api_key": "x"})()

    def complete(self, prompt: str, *, scope: str = "", system: str | None = None,
                 **kw: Any) -> Any:
        return type("Reply", (), {"ok": True, "text": "{}", "tool_calls": (),
                                  "tokens_in": 1, "tokens_out": 1,
                                  "error_detail": "", "error_kind": ""})()


def _env(tmp_path: pathlib.Path) -> tuple[AgentLoop, Conductor, str, _BlockingBackend]:
    ws = tmp_path / "ws"
    st = Store(ws)
    st.init()
    backend = _BlockingBackend()
    cond = Conductor(st, policy=None, backend=backend)
    reg = build_registry(store=st, conductor=cond).registry
    top = str(cond.open_top_level_run("M", "回执带补名那一句的顶趟"))
    loop = AgentLoop(role="M", session_root=ws, registry=reg, conductor=cond,
                     seam=LlmSeam(role="M", session_root=ws, gateway=_Gate(),
                                  price=(0.0, 0.0), sid=SID),
                     store=st, sid=SID, max_steps=2, child_step_wait_sec=0.0)
    loop.my_task_id = top
    assert loop.secretary is not None, "这一组要的是『名册在手上』那一档"
    return loop, cond, top, backend


def _row(cond: Conductor, parent: str, *, key: str) -> str:
    return str(cond._write_new_row({
        "task_id": "", "role": "E", "action": "", "called_by": "M",
        "parent_task_id": parent, "depth": 2, "input_key": key,
        "status": "done", "outcome": "ok", "refusal_reason": None,
        "instance": "", "detail": "判据夹具：一条已经收口的子行", "error": None,
        "started_at": BR, "ended_at": BR, "tokens": 0, "usd": 0.0,
        "artifacts": [], "inputs": [],
    }, note=f"judge:row:{key}"))


def _summon(loop: AgentLoop, task: str) -> dict[str, Any]:
    return loop._do_summon({"role": "E", "task": task, "brief": "判据：一件活"})


def _finish(loop: AgentLoop, backend: _BlockingBackend) -> None:
    backend.release.set()
    loop._wait_for_children(timeout=10.0)


def _assert_the_note_is_on_the_receipt(out: dict[str, Any], *, old: str, new: str) -> None:
    """判据本体：补名那句必须在模型面上，且点名"被拒的旧名"与"补成的新名"。"""
    note = str(out.get("roster_note") or "")
    assert note, ("登记回执把兜底自愈那句丢了 ⇒ 父不知道哪个名字已经被用掉", out)
    assert "补名" in note, note
    assert old in note and new in note, note


def _named_repair(loop: AgentLoop, cond: Conductor, top: str) -> None:
    """造一次真现场：先占掉 E1；再让一条真跑过的子行因复用一个名册里没有的名字被拒
    （`not_in_roster`，撞名今天已经当场更名、不再留成"跑过却没名"的形态）；
    然后一次成功召唤触发兜底自愈（它会补掉被拒的那一条）。"""
    taken = _row(cond, top, key="taken")
    made = loop.secretary.roster_add(owner=top, role="E", task_id=taken,
                                     brief="占掉 E1", task="占名")
    assert made.get("problem") == "" and made.get("name") == "E1", made
    stale = _row(cond, top, key="stale")
    rec = cond._register_roster(task_id=stale, role="E", owner=top,
                                meta={"reuse": "E9", "brief": "被拒的那一件",
                                      "task": "接着做"})
    assert str(rec.get("refusal_code") or "") == "not_in_roster", rec


def test_the_preemptible_receipt_carries_the_repair_note(
        tmp_path: pathlib.Path) -> None:
    """正题：一次成功召唤触发兜底自愈 ⇒ 模型面回执必须带"补名：E1 被拒 ⇒ 补成 E3"。"""
    loop, cond, top, backend = _env(tmp_path)
    _named_repair(loop, cond, top)
    out = _summon(loop, "自愈之后的一件活")
    assert out.get("status") == "running", out
    assert str(out.get("roster_name") or "") == "E2", out
    _assert_the_note_is_on_the_receipt(out, old="E9", new="E3")
    _finish(loop, backend)


def test_the_summon_tool_receipt_and_its_declaration_name_the_note(
        tmp_path: pathlib.Path) -> None:
    """正题（M 的工具面）：`_summon_dict` 交回这一格，`returns=` 也声明它。"""
    res = types.SimpleNamespace(
        task_id="t-000999", role="E", action="", status="running", outcome=None,
        refusal_reason=None, detail="判据夹具", error="", tokens=0, usd=0.0,
        depth=2, elapsed_sec=0.0, children=(), checked=True, payload={},
        artifacts=[], roster_name="E2", roster_problem="", roster_considered=True,
        roster_note="补名：t-000998（它点名的 E1 被拒：name_taken）⇒ 补成 E3")
    out = _summon_dict(res)
    assert out["roster_note"].startswith("补名："), out
    # 声明面：模型读声明才知道这一格存在（returns 那一格是声明，不是实现）
    ws = tmp_path / "decl"
    st = Store(ws)
    st.init()
    cond = Conductor(st, policy=None, backend=LocalBackend({}))
    reg = build_registry(store=st, conductor=cond).registry
    declared = str(reg.get("conductor.summon").returns or "")
    assert "roster_note" in declared, (
        "returns= 里没点名 roster_note ⇒ 模型不知道这一格存在", declared)


def test_an_emptied_handle_note_makes_the_criterion_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空：把句柄的 `roster_note` 摘空 ⇒ 模型面回执不带这句，判据必红。"""
    loop, cond, top, backend = _env(tmp_path)
    _named_repair(loop, cond, top)
    monkeypatch.setattr(SummonHandle, "roster_reading",
                        lambda self: {"roster_name": "", "roster_problem": "",
                                      "roster_state": "", "roster_note": "",
                                      "roster_considered": False})
    out = _summon(loop, "打桩之后的一件活")
    assert out.get("status") == "running", out
    assert not str(out.get("roster_note") or ""), (
        "句柄这一格被摘空之后回执仍然有 note ⇒ 判据没量在投影那一段上", out)
    with pytest.raises(AssertionError):
        _assert_the_note_is_on_the_receipt(out, old="E9", new="E3")
    _finish(loop, backend)
