# -*- coding: utf-8 -*-
"""判据：唤醒趟无事可做 ⇒ 受控收口；不许一拍接一拍地空转（2026-12-09 真机）。

## 现场（`projects/my-research-1`）

19:21 的 M（pid 25744）卡在唤醒趟：CPU 800 秒、5 分钟没有读写，却一直占着
`loop_already_running` 那把循环锁 —— 停掉它才能起下一趟 M。盘上的形态是
"每一步都消费到一条『等谁』的唤醒、而这一拍没有新投递 / 未消项 / 计时器 / 在跑的子"
⇒ `_park_gate` 第 ③ 支按设计"这一拍不调模型、下一拍再问"，于是一拍接一拍地跳过，
既不出结果也不收口。

## 这一份钉两件事

- 正控：连续第 `IDLE_WAKE_LIMIT` 拍仍然无事可做 ⇒ 以 `final` 受控收口，
  模型一次都不问，顶趟那一行不是 `running`；
- 反真空：把上限抬到无穷（等于摘掉收口）⇒ 同一个剧本在收口之前就被判据自己的
  拍数上限拦下（"没有收口"当场红）。

边界：tmp 工作区、假时钟、替身缝；零真实模型调用。
"""
from __future__ import annotations

import pathlib
from typing import Any

import pytest

from agentflow import agent_loop as AL
from agentflow import clock as CLK
from agentflow.conductor import Conductor, LocalBackend
from agentflow.llmseam import LlmSeam
from agentflow.store import Store
from agentflow.tools import build_registry

SID = "mwake"
TASK = "M：这一趟只做一件事，做完就交 final"


class _Idle:
    """一次都不该被叫到的替身模型（被叫到就记一笔）。"""

    spec = type("Spec", (), {"model": "idle", "api_key": "x"})()

    def __init__(self) -> None:
        self.calls = 0

    def complete(self, *a: Any, **kw: Any) -> Any:
        self.calls += 1
        return type("Reply", (), {"ok": True, "text": '{"final": "不该跑到这里"}',
                                  "tokens_in": 0, "tokens_out": 0,
                                  "error_detail": "", "error_kind": ""})()


@pytest.fixture()
def bench():
    """假时钟 + 清空进程内簿记（挂机/唤醒视图是进程级的，串了会污染别的判据）。"""
    CLK.reset()
    CLK.reset_waits()
    CLK.reset_parked()
    CLK.reset_observed_events()
    CLK.use(CLK.FakeClock(wall="2026-12-09T19:21:00+08:00", monotonic=1000.0))
    try:
        yield
    finally:
        CLK.reset()
        CLK.reset_parked()


def _env(tmp_path: pathlib.Path, name: str):
    ws = tmp_path / name
    st = Store(ws)
    st.init()
    cond = Conductor(st, policy=None, backend=LocalBackend({}))
    reg = build_registry(store=st, conductor=cond, workspace_root=ws).registry
    return ws, st, cond, reg


def _fake_wake(monkeypatch: pytest.MonkeyPatch) -> None:
    """每一拍都让 `_take_wakes` 交回一条"等谁"的唤醒（真机那个"一直有唤醒"的形态）。"""
    event = {"wake_id": "wk-000001", "task_id": "", "role": "M",
             "reason": "等谁（判据替身）", "wait_for": "task:t-999999",
             "woke_reason": "event", "triggered_by": "target_closed",
             "mailbox_item_id": "", "due_at": "", "fired_at": ""}

    def take(self: Any, *, step: int, run: Any) -> dict[str, Any]:
        row = dict(event)
        row["task_id"] = str(getattr(self, "my_task_id", "") or "")
        run.wakes += 1
        run.wake_ids.append("wk-000001")
        return {"checked": True, "consumed": [row], "count": 1, "reason": ""}

    def readings(self: Any, wake_ids: Any) -> dict[str, Any]:
        return {"checked": True, "count": 1,
                "park": [{"wake_id": "wk-000001", "wait_for": "task:t-999999",
                          "woke_reason": "event", "purpose": ""}],
                "timed": [], "reason": ""}

    monkeypatch.setattr(AL.AgentLoop, "_take_wakes", take)
    monkeypatch.setattr(AL.AgentLoop, "_wake_readings", readings)


def test_a_wake_round_with_nothing_to_do_closes_in_a_bounded_number_of_beats(
        tmp_path: pathlib.Path, bench, monkeypatch: pytest.MonkeyPatch) -> None:
    """正控：三拍都只有唤醒、没有别的事 ⇒ 受控收口，模型 0 次，顶趟行不是 running。"""
    ws, st, cond, reg = _env(tmp_path, "bounded")
    _fake_wake(monkeypatch)
    gw = _Idle()
    run = AL.run_role(
        "M", TASK, store=st, registry=reg, conductor=cond,
        seam=LlmSeam(role="M", session_root=ws, gateway=gw, price=(0.0, 0.0), sid=SID),
        session_root=ws, workspace_root=str(ws), sid=SID, max_steps=12, from_env=False)

    assert gw.calls == 0, f"收口之前问了模型 {gw.calls} 次（这一档本来就不该问）"
    assert run.stop_reason == "final", run.to_dict()
    assert "受控收口" in str(run.final), run.final
    assert run.park.get("idle_wake_exit") is True, run.park
    assert int(run.park.get("idle_wake_streak") or 0) == AL.IDLE_WAKE_LIMIT, run.park
    # 收口落在第 IDLE_WAKE_LIMIT 拍上（不是"跑到别处才停"）
    assert len(run.steps) == 0, [getattr(s, "shape", "") for s in run.steps]
    rows = [dict(r) for r in st.rows("tasks")]
    top = [r for r in rows if str(r.get("input_key") or "").startswith("top:")]
    assert top, "没有开顶趟行（夹具塌了）"
    assert str(top[-1].get("status") or "") != "running", top[-1]
    assert str(top[-1].get("ended_at") or ""), top[-1]


def test_without_the_idle_exit_the_same_scenario_spins(
        tmp_path: pathlib.Path, bench, monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空：把上限抬到无穷（等于摘掉收口）⇒ 同一个剧本没有收口，被拍数上限拦下。"""
    ws, st, cond, reg = _env(tmp_path, "vacuum")
    _fake_wake(monkeypatch)
    original_limit = int(AL.IDLE_WAKE_LIMIT)
    monkeypatch.setattr(AL, "IDLE_WAKE_LIMIT", 10 ** 9)
    beats = {"n": 0}
    original = AL.AgentLoop._deliver_mailbox

    def counted(self: Any, **kw: Any) -> Any:
        beats["n"] += 1
        if beats["n"] > 8:
            raise RuntimeError("vacuum：没有收口，一直在唤醒拍上转")
        return original(self, **kw)

    monkeypatch.setattr(AL.AgentLoop, "_deliver_mailbox", counted)
    gw = _Idle()
    with pytest.raises(RuntimeError, match="vacuum"):
        AL.run_role(
            "M", TASK, store=st, registry=reg, conductor=cond,
            seam=LlmSeam(role="M", session_root=ws, gateway=gw, price=(0.0, 0.0), sid=SID),
            session_root=ws, workspace_root=str(ws), sid=SID, max_steps=12, from_env=False)
    assert beats["n"] > original_limit, (beats, original_limit)
    assert gw.calls == 0, gw.calls
