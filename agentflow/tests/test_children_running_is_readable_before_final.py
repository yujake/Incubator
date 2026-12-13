# -*- coding: utf-8 -*-
"""判据：模型在调 `final` 之前就能读到「名下还有 N 个孩子」。

## 这一份钉的是哪一件事

`refusal-table` 把 9 条 `children_running` 归成「收工前没有名下还有 N 个孩子的读数」，
并注明 `7eab141a` 只把 `agent_children` 的并发读数放进 webui 事件白名单、没进模型面。
真机复核（只读）否掉了这条归类：`projects/my-research-1/sessions/2026-12-08.jsonl`
里 M（t-000001）在 03:22:20 的 `agent_mailbox` 已经有
「【子代理还在跑】名下还有 3 项没回来：t-000118、t-000154、t-000155」，
而它 03:51:29 的 `final` 才被拒、点名的是同三个号 —— 读数早就在模型面上了，
只是事件分类当时只看了 `agent_children` 的字段。

所以这一份不新增产品行为：它把「收工之前的返场投递必须带上这一句」钉住，
并给一个反真空（把返场投递摘成空文本 ⇒ 那一句必须消失），让这条读数不能被
静默删掉。

来源：`agent_loop._children_round_trip` 的 `【子代理还在跑】` 那一段（p201 起就在），
投递点是 `_deliver_mailbox`（与板项 / 留言同一个增量）。
"""
from __future__ import annotations

import pathlib

import pytest

from agentflow import agent_loop as AL

from test_summon_is_preemptible import (
    FINAL, LOOK, MANY, _BlockingBackend, _Gate, _loop, _run, _setup)

_READING = "【子代理还在跑】"


def _prompt_seen_before_second_call(gate: _Gate, backend: _BlockingBackend,
                                    seen: dict, st=None, me: str = "") -> None:
    """第二次模型调用之前的那一拍：孩子还在跑，把那一刻的提示词抄下来再放行。"""

    def on_call(index: int) -> None:
        if index == 1:
            seen["prompt"] = gate.prompts[1]
            seen["in_flight"] = backend.entered()
            if st is not None:
                seen["kids"] = [str(r.get("task_id")) for r in st.rows("tasks")
                                if str(r.get("parent_task_id") or "") == me
                                and str(r.get("status") or "") == "running"
                                and not str(r.get("kind") or "")]
            backend.release()
        if index == 2:
            #: 调 `final` 的那一次提示词（第 3 次调用）：返场那一段即使不再新投，
            #: 上一拍的正文也已经在对话历史里 —— 它必须在。
            seen["prompt_before_final"] = gate.prompts[2]

    gate.on_call = on_call


def test_the_running_children_reading_is_in_the_prompt_before_final(tmp_path):
    """正题：派 3 个长任务 ⇒ 第二次提示词里就有「名下还有 3 项没回来」与三个号。"""
    ws, st, backend, cond, me = _setup(tmp_path)
    seen: dict = {}
    gate = _Gate([MANY, LOOK, FINAL, FINAL])
    _prompt_seen_before_second_call(gate, backend, seen, st=st, me=me)
    loop = _loop(st, ws, cond, gate, me)
    run = _run(loop, me)
    assert run.stop_reason == "final", run.to_dict()

    prompt = str(seen.get("prompt") or "")
    assert seen.get("in_flight") == 3, ("孩子没在跑 ⇒ 这一条没有对象", seen)
    assert _READING in prompt, (
        "收工之前的返场投递没有「子代理还在跑」那一段 ⇒ 模型只能等 final 被拒才知道",
        prompt[-1200:])
    assert "名下还有 3 项没回来" in prompt, prompt[-1200:]
    kids = list(seen.get("kids") or [])
    assert len(kids) == 3, kids
    for tid in kids:
        assert tid in prompt, (f"那一段没有点名 {tid}", prompt[-1200:])
    # 调 `final` 的那一次提示词里也仍然读得到这一句（它已在对话历史里）——
    # 这一格才是「收工之前，而不是收工被拒之后，模型就知道」。
    before_final = str(seen.get("prompt_before_final") or "")
    assert _READING in before_final, (
        "调 final 的那一次提示词里读不到「子代理还在跑」⇒ 模型只能等 final 被拒才知道",
        before_final[-1200:])


def test_anti_vacuum_without_the_return_delivery_the_reading_disappears(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空：把返场投递摘成空文本 ⇒ 上面那一句必须消失（正题量的就是它）。"""
    ws, st, backend, cond, me = _setup(tmp_path)
    seen: dict = {}

    def _empty(self, *, step, run, wait, skip_reason=""):  # noqa: ANN001 —— 与真身同形
        return {"text": "", "settled": [], "running": [], "checked": True,
                "wait": {"reason": str(skip_reason or "none"), "waited_sec": 0.0}}

    monkeypatch.setattr(AL.AgentLoop, "_children_round_trip", _empty)
    gate = _Gate([MANY, LOOK, FINAL, FINAL])
    _prompt_seen_before_second_call(gate, backend, seen)
    loop = _loop(st, ws, cond, gate, me)
    run = _run(loop, me)

    prompt = str(seen.get("prompt") or "")
    assert seen.get("in_flight") == 3, ("反真空没有对象：孩子没在跑", seen)
    assert _READING not in prompt, (
        "返场投递被摘成空文本，提示词里却仍有那一句 ⇒ 正题量的不是它",
        prompt[-1200:])
    # 返场投递摘掉了，但收工门自己仍会拒（两条闸不互相替代）—— 这条不是正题要钉的，
    # 只用来证明这一趟真的走到了 final。
    assert any(str(s.shape) == "final" for s in run.steps), [s.shape for s in run.steps]
