# -*- coding: utf-8 -*-
"""硬断点③：零计时器 / 零等谁 / 零待办 / 零下级的空场 ⇒ 受控收口，不逐拍烧模型。

## 这一份钉的是哪一件事

`_park_gate` 五支没有一支覆盖"零计时器 + 零 wait_any 意图 + 零待办"：
① 要 wait_any+计时器、② 要 wait_any、③ 要"等谁"的唤醒、④ 要 parked、⑤ 是"有活"
⇒ 落到"照常问模型"；而 `max_steps` 不是硬闸。M 的空转因此是一拍接一拍地
烧模型调用。2026-12-11 审计 §5-3。

修法：第 ⑥ 支 `_empty_scene_reading` + `decision="idle"`（与 `IDLE_WAKE_LIMIT`
同族），由 `run()` 以 `final` 收口。坏 JSON 与收工被拒那两档各有一拍形状排除
（`invalid` / `final`），不许被这一支抢先改写结论。

## 两条判据

- a 正控：同一套空场剧本（模型只会写 `note`：不落台账、不派活、不投递、不结束）
  ⇒ 第三拍后 `stop_reason=final`、`final` 点名"空场收口"、模型调用 3 次（第三拍不再问）。
- b 反真空：把空场判据打桩成"永远不空" ⇒ 同一剧本不会收口，靠停机开关才停，
  且 `empty_scene_exit` 不存在。

边界：tmp 工作区、假模型（`_Gate` 照剧本回答）、零真实模型调用。

## 为什么剧本是 `note` 而不是某个工具（2026-12-11 收窄）

旧版这一条用 `clock.now`（工具）当"空场"剧本。全量实测暴露了那个口径的后果：
`tool` / `summon` 的一拍可能正是这一步的全部工作（读一份材料、退一个子代理、调
`conductor.closing`），而"世界此刻没有待办"推不出"模型没有下一步" —— 旧口径会
在第 3 拍截断仍在正常走脚本的运行（13 条循环判据 + 20 条 A/F 彩排 + 15 条
C9/C10 彩排因此变红；C10 的 M 在调收工门之前就被截成 `final`）。所以收窄成
"只有 `note` 才计数"：它是唯一一个"什么都没发生"的形状。动作连击仍由
`no_progress_limit` / 拒绝连击收（`test_loop_liveness.py` /
`test_the_tool_timeouts_are_cooperative.py` 钉着）。
"""
from __future__ import annotations

import pathlib
from typing import Any, Callable, Sequence

import pytest

from agentflow import agent_loop as AL
from agentflow import stopctl
from agentflow.agent_loop import AgentLoop
from agentflow.conductor import Conductor, LocalBackend
from agentflow.llmseam import LlmSeam
from agentflow.store import Store
from agentflow.tools import build_registry

SID = "hs3"
TASK = "硬断点③：空场收口"


class _Gate:
    """照剧本回答的替身模型（不联网、不花钱）。`on_call(i)` 在第 i 次调用之前跑。"""

    spec = type("Spec", (), {"model": "stub", "api_key": "x"})()

    def __init__(self, replies: Sequence[str],
                 on_call: Callable[[int], None] | None = None) -> None:
        self.replies = list(replies)
        self.on_call = on_call
        self.prompts: list[str] = []

    def complete(self, prompt: str, *, scope: str = "", system: str | None = None,
                 **kw: Any) -> Any:
        index = len(self.prompts)
        self.prompts.append(prompt)
        if self.on_call is not None:
            self.on_call(index)
        text = self.replies[min(index, len(self.replies) - 1)]
        return type("Reply", (), {"ok": True, "text": text, "tokens_in": 1,
                                  "tokens_out": 1, "error_detail": "",
                                  "error_kind": ""})()


def _run(tmp_path: pathlib.Path, gate: _Gate, *, name: str) -> tuple[Any, AgentLoop]:
    ws = tmp_path / name
    st = Store(ws)
    st.init()
    cond = Conductor(st, policy=None, backend=LocalBackend({}))
    me = str(cond.open_top_level_run("C", TASK))
    reg = build_registry(store=st, conductor=cond, workspace_root=ws).registry
    seam = LlmSeam(role="C", session_root=ws, gateway=gate, price=(0.0, 0.0), sid=SID)
    loop = AgentLoop(role="C", session_root=ws, registry=reg, conductor=cond, seam=seam,
                     store=st, sid=SID, max_steps=20, workspace_root=str(ws))
    return loop.run(TASK, summoned_by="M", my_task_id=me, depth=2), loop


def test_a_an_empty_scene_closes_out_after_the_limit(tmp_path: pathlib.Path) -> None:
    """a 正控：空场剧本 ⇒ 第三拍之后以 final 收口，不再问模型。"""
    gate = _Gate(['{"note": "再看看"}'] * 20)
    run, _loop = _run(tmp_path, gate, name="empty")
    assert run.stop_reason == "final", run.to_dict()
    assert "空场收口" in str(run.final or ""), run.final
    assert run.park.get("empty_scene_exit") is True, run.park
    assert int(run.park.get("empty_scene_streak") or 0) == AL.EMPTY_SCENE_LIMIT, run.park
    # 第一拍之前没有步（不算空场），第二、三拍各问一次，第四拍才收口。
    assert len(gate.prompts) == AL.EMPTY_SCENE_LIMIT, gate.prompts
    assert len(run.steps) == AL.EMPTY_SCENE_LIMIT, len(run.steps)


def test_b_without_the_empty_scene_branch_it_keeps_asking(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """b 反真空：空场判据被打桩成空 ⇒ 同一剧本靠停机开关才停（证明 a 读的是那一支）。"""
    def _never_empty(self: AgentLoop, **kw: Any) -> dict[str, Any]:
        return {"checked": True, "empty": False, "children": [],
                "why": "判据：把空场判据打桩成空"}

    monkeypatch.setattr(AgentLoop, "_empty_scene_reading", _never_empty)
    ws_probe: dict[str, pathlib.Path] = {}

    def _on_call(index: int) -> None:
        if index == 3:
            stopctl.request_stop(ws_probe["ws"], reason="判据：看够 4 个回合了")

    gate = _Gate(['{"note": "再看看"}'] * 20, on_call=_on_call)

    # `_run` 在内部建 ws；这里先建一次拿路径（`_run` 自己再建同一个路径）。
    ws = tmp_path / "novacuum"
    ws_probe["ws"] = ws
    run, _loop = _run(tmp_path, gate, name="novacuum")
    assert run.stop_reason == "stop_file", run.to_dict()
    assert len(gate.prompts) >= 4, gate.prompts
    assert not run.park.get("empty_scene_exit"), run.park
