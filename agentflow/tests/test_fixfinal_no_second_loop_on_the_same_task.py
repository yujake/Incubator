# -*- coding: utf-8 -*-
"""判据：收工通道③ —— 同一个 task 不许两个循环并发（f / g）。

现场（`temp/fmc/REPORT.md` R5）：`projects/ode-cdc` 14:24:11 又起了一个 M 循环
（`summoned_by=user`），与 09:11:08 那一趟同一个 `task_id`、步序逐拍交错
（一条 idx=103 一条 idx=0，……），2 条 `agent_run_start`、1 条 `agent_run_end`、
两次 `task_end`。而台账里那一行在 14:21:44 就被 dispose 写成 `cancelled` 了 ——
"台账是终态"不能当"没有循环在跑"的判据。

两条判据：

- f 真跑：第一趟循环还在跑的时候再起同一 (角色, 会话) 的第二趟 ⇒ 受控拒
  （`stop_reason=loop_already_running`），拒信点名已有循环的 `sid` / `pid` / 起始时刻；
- g 反真空：把③摘掉（`loop_conflict_reading` 打成"没有人跑"）⇒ f 必须红。
"""
from __future__ import annotations

import json
import os
import pathlib
from typing import Any

import pytest

from agentflow import agent_loop as AL
from agentflow.conductor import Conductor, LocalBackend
from agentflow.llmseam import LlmSeam
from agentflow.store import Store
from agentflow.tools import build_registry

SID = "fixfinal"


class _Scripted:
    """脚本化模型：按次序回那几条（与 `test_stop_end_to_end` 同一形态）。"""

    spec = type("Spec", (), {"model": "scripted", "api_key": "fake"})()

    def __init__(self, replies: list[str], *, on_first: Any = None) -> None:
        self.replies = list(replies)
        self.prompts: list[str] = []
        self.on_first = on_first
        self.fired = False

    def complete(self, prompt: str, *, scope: str = "", system: str | None = None,
                 **kw: Any) -> Any:
        self.prompts.append(prompt)
        if self.on_first is not None and not self.fired:
            self.fired = True
            fn, self.on_first = self.on_first, None
            fn()
        text = self.replies[min(len(self.prompts) - 1, len(self.replies) - 1)]
        return type("Reply", (), {"ok": True, "text": text, "tokens_in": 10,
                                  "tokens_out": 10, "error_detail": "",
                                  "error_kind": ""})()


def _final(text: str) -> str:
    return json.dumps({"final": text, "evidence": []}, ensure_ascii=False)


def _env(tmp_path: pathlib.Path):
    ws = tmp_path / "ws"
    (ws / "data").mkdir(parents=True)
    st = Store(ws)
    st.init()
    cond = Conductor(st, policy=None, backend=LocalBackend({}))
    reg = build_registry(store=st, conductor=cond).registry
    return ws, st, cond, reg


def _run(ws, st, cond, reg, gw, *, task: str = "收口：把论文包交了", max_steps: int = 3):
    return AL.run_role(
        "M", task, store=st, registry=reg, conductor=cond,
        seam=LlmSeam(role="M", session_root=ws, gateway=gw, price=(0.0, 0.0), sid=SID),
        session_root=ws, workspace_root=str(ws), sid=SID, max_steps=max_steps,
        from_env=False)


def _f_problems(*, refused_run, session_events: list[dict]) -> list[str]:
    """判据 f 的本体：第二趟必须被受控拒，且拒信点名已有循环的三格。"""
    problems: list[str] = []
    if refused_run is None:
        return ["第二趟没有跑起来（夹具塌了：拿不到它的返回值）"]
    if str(refused_run.stop_reason or "") != AL.LOOP_ALREADY_RUNNING_STOP:
        problems.append(f"第二趟没有被拒（stop_reason={refused_run.stop_reason!r}）")
    if refused_run.steps:
        problems.append(f"第二趟竟然跑了 {len(refused_run.steps)} 步（受控拒必须一步不跑）")
    final = str(refused_run.final or "")
    if SID not in final:
        problems.append("拒信没有点名已有循环的 sid")
    if str(os.getpid()) not in final:
        problems.append("拒信没有点名已有循环的 pid")
    since = next((str(e.get("ts") or "") for e in session_events
                  if e.get("kind") == "agent_run_start"
                  and not e.get("resume_refused")), "")
    if not since or since not in final:
        problems.append(f"拒信没有点名已有循环的起始时刻（会话里是 {since!r}）")
    return problems


def _session_events(ws: pathlib.Path) -> list[dict]:
    from agentflow import sessions as SS

    events, problems = SS.read_session(ws, SID)
    assert not problems, problems
    return events


# ------------------------------------------------------------------ f
def test_f_a_second_loop_on_the_same_task_is_refused(tmp_path: pathlib.Path) -> None:
    """f（真跑）：第一趟还在跑时起第二趟 ⇒ 受控拒，拒信点名 sid / pid / 起始时刻。"""
    ws, st, cond, reg = _env(tmp_path)
    box: dict[str, Any] = {}

    def _second() -> None:
        gw2 = _Scripted([_final("第二个循环（这一趟不该跑起来）")])
        box["run"] = _run(ws, st, cond, reg, gw2, task="第二个循环", max_steps=2)
        box["prompts"] = list(gw2.prompts)

    gw = _Scripted([_final("第一个循环收工")], on_first=_second)
    first = _run(ws, st, cond, reg, gw, max_steps=2)
    assert first is not None
    second = box.get("run")
    problems = _f_problems(refused_run=second, session_events=_session_events(ws))
    assert problems == [], "\n".join(problems)
    # 第二个循环一步模型调用都没有发生（不是"跑了 0 步然后收工"）
    assert box.get("prompts") == [], box.get("prompts")
    # 拒因留痕：会话里有一条 resume_refused 的 start（一步都没跑），以及一句人话
    events = _session_events(ws)
    refused_starts = [e for e in events
                      if e.get("kind") == "agent_run_start" and e.get("resume_refused")]
    assert refused_starts, "受控拒没有在会话里留痕"
    assert refused_starts[-1]["resume_refused"] == AL.LOOP_ALREADY_RUNNING_STOP, refused_starts
    notes = " ".join(str(e.get("note") or "") for e in events
                     if e.get("kind") == "agent_note")
    assert "已经有一个在跑的循环" in notes, notes[-800:]
    # 停因码在退出码表里（归 2：连跑都没开始）
    from agentflow.stop_reasons import STOP_REASONS

    assert STOP_REASONS[AL.LOOP_ALREADY_RUNNING_STOP][0] == 2, STOP_REASONS


def test_f_after_the_first_loop_ends_the_next_one_is_allowed(tmp_path: pathlib.Path) -> None:
    """f 的负控（不许过拦）：上一趟收了工，下一趟必须照常跑起来。"""
    ws, st, cond, reg = _env(tmp_path)
    first = _run(ws, st, cond, reg, _Scripted([_final("第一趟收工")]), max_steps=2)
    assert str(first.stop_reason or "") != AL.LOOP_ALREADY_RUNNING_STOP, first.stop_reason
    second = _run(ws, st, cond, reg, _Scripted([_final("第二趟收工")]),
                  task="再起一趟", max_steps=2)
    assert str(second.stop_reason or "") != AL.LOOP_ALREADY_RUNNING_STOP, second.stop_reason
    assert second.steps, "负控塌了：第二趟一步都没跑"


def test_f_when_the_session_cannot_be_read_it_does_not_refuse(tmp_path: pathlib.Path) -> None:
    """f 的另一端（三态）：会话读不成、又没有活着的进程登记 ⇒ 不拒，但写明"没查成"。"""
    ws = tmp_path / "ws"
    (ws / "sessions").mkdir(parents=True)
    (ws / "sessions" / "broken.jsonl").write_text("{这不是 JSON\n", encoding="utf-8")
    got = AL.loop_conflict_reading(ws, role="M", sid="broken")
    assert got["checked"] is False, got
    assert got["refuse"] is False, got
    assert got["reason"], got


# ------------------------------------------------------------------ g 反真空
def test_g_anti_vacuum_without_the_conflict_check_f_goes_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """g：把③摘掉（冲突读数打成"没有人跑"）⇒ f 必须红（第二趟真的跑起来）。"""
    ws, st, cond, reg = _env(tmp_path)
    box: dict[str, Any] = {}

    def _second() -> None:
        gw2 = _Scripted([_final("第二个循环真的跑起来了")])
        box["run"] = _run(ws, st, cond, reg, gw2, task="第二个循环", max_steps=2)
        box["prompts"] = list(gw2.prompts)

    monkeypatch.setattr(AL, "loop_conflict_reading",
                        lambda *a, **k: {"checked": True, "refuse": False,
                                         "role": "M", "sid": SID, "task_id": "",
                                         "live": [], "reason": "", "why": ""})
    gw = _Scripted([_final("第一个循环收工")], on_first=_second)
    _run(ws, st, cond, reg, gw, max_steps=2)
    second = box.get("run")
    problems = _f_problems(refused_run=second, session_events=_session_events(ws))
    assert problems, "摘掉③之后 f 仍然绿 ⇒ 这条判据没钉住『第二个循环』"
    assert box.get("prompts"), "摘掉③之后第二个循环竟然一步都没跑（夹具没生效）"
