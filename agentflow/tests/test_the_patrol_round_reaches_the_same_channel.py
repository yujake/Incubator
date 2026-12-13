# -*- coding: utf-8 -*-
"""轮查：一批一次 + 有读数 + 有界，且「漏号」与「死号」进同一条提醒/连击通道。

## 病（真机读数，`agentflow/temp/forensic-r2/REPORT.md` §问3.2 / §问3.3）

`projects/paper-rewrite-3` 的 47 步里 32 步是 `conductor.patrol_verdict`（74.5% 的步数），
而其中真正"合法 + 有内容"的只有 6 条 `guide`；8 条 `pass` 除了一行 append-only 什么都没改；
5 条打在已经 done 的号上（`data.refused="not_active"`）。三个判据缺口：

1. 一批一次做不到：SOP 要求"对每一个活跃子代理给结论"，13 个号 = 13 步；
2. "漏号"没有判据：SOP 逐字说「那一轮里漏掉任何一个活跃号都算没做完」，
   全仓只有 `clockpatrol.py` 那一句正文，没有任何代码在核；
3. 判据恰好拦错了那一头：对死号说 `pass` 被拒（`ok=True` + `data.refused`）
   不进同一拒因通道（连提醒都没有）；而格式写错（`ok=False` + `meta.kind`）
   进 —— 5 条就判死整趟。

## 改后的口径

- `conductor.patrol_verdict(codes=[…], verdict=…)`：一轮一条调用，回执里
  `verdicts`（逐号 status）/ `results`（逐号完整读数）/ `missing`（漏掉的活跃号）；
  单码形态 `code=…` 逐字兼容，`missing_checked=False`（那一趟没有"一轮"的概念）；
- 框架把 `verdicts`/`missing` 抬成 `agent_step.result.patrol_round`
  （`{"verdicts": …, "missing": […], "missing_checked": …}`）；
- `_refusal_key` 多两档：`patrol_round.missing` 非空 ⇒ `patrol_round_missing`；
  `data.status=="refused"` ⇒ `data.refused`（`not_active` 就在这一档）。

## 判据

| # | 判据 | 改前红在哪 |
|---|---|---|
| g | 13 个活跃号 ⇒ 一条调用、13 条结论、`missing=[]`；`patrol_round` 有读数 | 改前只能逐号 13 次调用，且没有任何"这一轮"的读数 |
| g2 | 只给 12 个号 ⇒ `missing` 点名漏掉的那一个，且这一轮记成 `incomplete` | 改前根本没有 `missing` 这一格 |
| g3 | 单码形态逐字兼容，且 `missing_checked=False`（"判不了"不许折成"没漏"） | —— |
| h | `missing` 与 `data.refused=not_active` 进同一条通道（`_refusal_key` / streak） | 改前这两档一格都不计 |
| h-反真空 | 把这两档摘掉（`_structured_refusal_code` 打桩）⇒ h 红 | 证明 h 的绿灯压在那一段上 |

"""
from __future__ import annotations

import json
import pathlib
from typing import Any, Mapping

import pytest

import test_agent_loop as TAL  # noqa: E402
import test_m_patrol_reads_every_active_child as PATROL  # noqa: E402
from agentflow import agent_loop as AL  # noqa: E402
from agentflow.agent_loop import AgentLoop  # noqa: E402
from agentflow.conductor import calling_as  # noqa: E402
from agentflow.llmseam import LlmSeam  # noqa: E402
from agentflow.tools import conductor_tools as CT  # noqa: E402

SID = "round"
TASK = "PATROL-ROUND 判据夹具"


# ---------------------------------------------------------------- 夹具


def _tree(root: pathlib.Path, name: str = "ws") -> dict[str, Any]:
    """一棵 13 个号的树：10 个活跃 + 3 个已经 done（真机那一轮的规模）。"""
    ws, st, cond, reg = PATROL._ws(root, name)
    top = cond.open_top_level_run("M", "轮查那一轮")
    actives = [PATROL._child(cond, top, "F", detail=f"活跃 {i}") for i in range(10)]
    deads = [PATROL._child(cond, top, "V", status="done", detail=f"已收工 {i}", ended_at=PATROL.TS)
             for i in range(3)]
    return {"ws": ws, "st": st, "cond": cond, "reg": reg, "top": top,
            "actives": actives, "deads": deads}


def _call(env: Mapping[str, Any], name: str, **params: Any) -> Any:
    """以顶趟那一行（M）的身份调一件工具（生产路径由 `_do_tool` 挂同一个身份）。"""
    with calling_as(str(env["top"]), "M", session_root=str(env["ws"]), sid=SID):
        return env["reg"].call(name, role="M", **params)


# ============================================================ g 一批一次


def test_g_one_call_gives_every_active_child_a_verdict(tmp_path: pathlib.Path) -> None:
    """g：13 个活跃号 ⇒ 一条 `codes=[…]` 调用、13 条结论、`missing=[]`。"""
    env = _tree(tmp_path)
    codes = [str(c) for c in env["actives"]] + [str(c) for c in env["deads"]]
    res = _call(env, "conductor.patrol_verdict", codes=codes, verdict="pass")
    assert res.ok, res.to_dict()
    data = dict(res.data)

    assert data["checked"] is True, data
    assert data["codes"] == codes, data["codes"]
    assert data["verdicts"] == {**{str(c): "passed" for c in env["actives"]},
                                **{str(c): "refused" for c in env["deads"]}}, data["verdicts"]
    assert len(data["results"]) == 13, len(data["results"])
    assert data["missing"] == [], data["missing"]
    assert data["missing_checked"] is True, data
    # 聚合 status：有业务拒绝 ⇒ refused（不是"部分成功"）。
    assert data["status"] == "refused", data["status"]
    assert data["refused"] == "not_active", data
    # 每个号各落一行痕迹（批量 ≠ 少写）。
    rows = [r for r in PATROL._verdict_rows(env["ws"])]
    assert len(rows) == 10, [r.get("code") for r in rows]


def test_g2_a_missing_code_is_named_and_the_round_is_incomplete(
        tmp_path: pathlib.Path) -> None:
    """g2：只给 12 个号 ⇒ `missing` 点名漏掉的那一个，且这一轮记成 `incomplete`。"""
    env = _tree(tmp_path)
    actives = [str(c) for c in env["actives"]]
    given = actives[:-1]
    res = _call(env, "conductor.patrol_verdict", codes=given, verdict="pass")
    assert res.ok, res.to_dict()
    data = dict(res.data)

    assert data["missing"] == [actives[-1]], data["missing"]
    assert data["status"] == "incomplete", data["status"]
    assert data["ok"] is False, "漏号的一轮不许算办完"
    assert actives[-1] in data["reason"], data["reason"]
    assert data["verdicts"] == {c: "passed" for c in given}, data["verdicts"]


def test_g3_the_single_code_form_still_works_and_says_what_it_cannot_judge(
        tmp_path: pathlib.Path) -> None:
    """g3：单码形态逐字兼容，且 `missing_checked=False`（"判不了"不许折成"没漏"）。"""
    env = _tree(tmp_path)
    one = str(env["actives"][0])
    res = _call(env, "conductor.patrol_verdict", code=one, verdict="pass")
    assert res.ok, res.to_dict()
    data = dict(res.data)

    assert data["status"] == "passed" and data["ok"] is True, data
    assert data["code"] == one, data["code"]
    assert data["verdicts"] == {one: "passed"}, data["verdicts"]
    assert data["missing"] == [] and data["missing_checked"] is False, (
        "单码形态没有『一轮』可判：`missing=[]` 必须配 `missing_checked=false`", data)
    # 两种形态同时给 ⇒ 受控拒（不猜）。
    both = _call(env, "conductor.patrol_verdict", code=one, codes=[one], verdict="pass")
    assert dict(both.data)["refused"] == "bad_code", dict(both.data)
    # 一个号都不给 ⇒ 也是受控拒（不是崩溃）。
    none = _call(env, "conductor.patrol_verdict", verdict="pass")
    assert dict(none.data)["refused"] == "bad_code", dict(none.data)


# ============================================================ 框架抬 patrol_round


class _Gate:
    """按剧本回原生 `tool_calls` 的替身模型。"""

    spec = type("Spec", (), {"model": "stub", "api_key": "x"})()

    def __init__(self, script: list[dict[str, Any]]) -> None:
        self.script = list(script)
        self.prompts: list[str] = []

    def complete(self, prompt: str, *, scope: str = "", system: str | None = None,
                 **kw: Any) -> Any:
        self.prompts.append(prompt)
        item = self.script.pop(0) if self.script else {"tool_calls": []}
        return type("Reply", (), {
            "ok": True, "text": str(item.get("text") or ""),
            "tool_calls": tuple(item.get("tool_calls") or ()),
            "tokens_in": 10, "tokens_out": 10,
            "error_detail": "", "error_kind": ""})()


def _batch_call(codes: list[str], cid: str = "c0") -> dict[str, Any]:
    return {"id": cid, "name": "conductor_patrol_verdict",
            "arguments": json.dumps({"codes": codes, "verdict": "pass"}, ensure_ascii=False)}


def _loop(tmp_path: pathlib.Path, script: list[dict[str, Any]], *,
          codes: list[str] | None = None) -> tuple[Any, _Gate, dict[str, Any]]:
    """带一棵 13 个号的树的循环（一批一次要读"这一轮"的活跃号，所以必须有树）。"""
    st, cond, registry, _gw, root = TAL._wired(tmp_path, {"M": ["{}"]}, max_steps=40)
    top = cond.open_top_level_run("M", TASK)
    actives = [PATROL._child(cond, top, "F", detail=f"活跃 {i}") for i in range(10)]
    deads = [PATROL._child(cond, top, "V", status="done", detail=f"已收工 {i}", ended_at=PATROL.TS)
             for i in range(3)]
    _ = codes
    gate = _Gate(script)
    loop = AgentLoop(role="M", session_root=root, registry=registry, conductor=cond,
                     seam=LlmSeam(role="M", session_root=root, gateway=gate, price=(0.0, 0.0),
                                  sid=SID),
                     workspace_root=str(root), sid=SID, store=st)
    env = {"st": st, "cond": cond, "reg": registry, "root": root, "top": top,
           "actives": actives, "deads": deads, "gate": gate}
    return loop, gate, env


def _go(loop: Any, env: Mapping[str, Any]) -> Any:
    return loop.run(TASK, summoned_by="user", my_task_id=str(env["top"]))


def test_g4_the_framework_lands_patrol_round_on_the_step_result(
        tmp_path: pathlib.Path) -> None:
    """g4：一条 `codes=[…]` 调用 = 一步，`agent_step.result.patrol_round` 有读数。"""
    env0 = _tree(tmp_path, "probe")
    codes = [str(c) for c in env0["actives"]]
    final = {"tool_calls": [{"id": "cf", "name": "framework_final",
                             "arguments": json.dumps({"final": "收工", "evidence": []},
                                                     ensure_ascii=False)}]}
    loop, gate, env = _loop(tmp_path / "run", [{"tool_calls": [_batch_call(codes)]}, final])
    run = _go(loop, env)

    steps = [s for s in run.steps if s.shape == "tool"]
    assert len(steps) == 1, f"13 个号该是 1 步（改前 13 步）：{len(steps)}"
    rr = dict(steps[0].result.get("patrol_round") or {})
    assert rr, f"这一步的结果里没有 `patrol_round`：{sorted(steps[0].result)}"
    assert set(rr["verdicts"]) == set(codes), rr["verdicts"]
    assert all(v == "passed" for v in rr["verdicts"].values()), rr["verdicts"]
    assert rr["missing"] == [] and rr["missing_checked"] is True, rr


# ============================================================ h 同一通道


def test_h_missing_enters_the_same_refusal_channel(tmp_path: pathlib.Path) -> None:
    """h（缺号那一半）：`missing` 非空 ⇒ `_refusal_key` 认得它，streak 跟着走。"""
    env0 = _tree(tmp_path, "probe")
    actives = [str(c) for c in env0["actives"]]
    given = actives[:-1]
    final = {"tool_calls": [{"id": "cf", "name": "framework_final",
                             "arguments": json.dumps({"final": "收工", "evidence": []},
                                                     ensure_ascii=False)}]}
    loop, _gate, env = _loop(tmp_path / "run",
                             [{"tool_calls": [_batch_call(given)]}, final])
    run = _go(loop, env)
    steps = [s for s in run.steps if s.shape == "tool"]
    assert len(steps) == 1, len(steps)
    assert str(AL._refusal_key(steps[0].result)) == "patrol_round_missing", steps[0].result
    assert str(run.refusal_key) == "patrol_round_missing", run.refusal_key
    assert int(run.refusal_streak) >= 1, run.to_dict()


def test_h2_not_active_enters_the_same_refusal_channel(tmp_path: pathlib.Path) -> None:
    """h（死号那一半）：`data.refused="not_active"` ⇒ 进同一通道（改前它一格都不计）。"""
    env0 = _tree(tmp_path, "probe")
    codes = [str(c) for c in env0["actives"]] + [str(c) for c in env0["deads"]]
    final = {"tool_calls": [{"id": "cf", "name": "framework_final",
                             "arguments": json.dumps({"final": "收工", "evidence": []},
                                                     ensure_ascii=False)}]}
    loop, _gate, env = _loop(tmp_path / "run",
                             [{"tool_calls": [_batch_call(codes)]}, final])
    run = _go(loop, env)
    steps = [s for s in run.steps if s.shape == "tool"]
    assert len(steps) == 1, len(steps)
    assert str(AL._refusal_key(steps[0].result)) == "not_active", steps[0].result
    assert str(run.refusal_key) == "not_active", run.refusal_key


def test_h_reverse_vacuum_dropping_the_structured_refusals_turns_h_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """h-反真空：把这两档摘掉（`_structured_refusal_code` 恒空）⇒ h 两半都必红。"""
    monkeypatch.setattr(AL, "_structured_refusal_code", lambda result: "")
    env0 = _tree(tmp_path, "probe")
    actives = [str(c) for c in env0["actives"]]

    # 死号那一半：批量里带 3 个已收工的号。
    codes = actives + [str(c) for c in env0["deads"]]
    res = _call({"ws": env0["ws"], "reg": env0["reg"], "top": env0["top"]},
                "conductor.patrol_verdict", codes=codes, verdict="pass")
    wrapped = {"tool": "conductor.patrol_verdict", "ok": True, "data": dict(res.data)}
    assert dict(res.data)["refused"] == "not_active", dict(res.data)
    assert AL._refusal_key(wrapped) == "", (
        "打桩之后 `not_active` 仍进了通道 ⇒ h2 的绿灯不是压在那一段上")

    # 缺号那一半：一个都没给全。
    wrapped_missing = {"tool": "conductor.patrol_verdict", "ok": True,
                       "data": {"status": "incomplete", "missing": [actives[-1]],
                                "verdicts": {}},
                       "patrol_round": {"verdicts": {}, "missing": [actives[-1]],
                                        "missing_checked": True}}
    assert AL._refusal_key(wrapped_missing) == "", (
        "打桩之后 `missing` 仍进了通道 ⇒ h 的绿灯不是压在那一段上")


def test_h_the_control_the_two_codes_are_distinct(tmp_path: pathlib.Path) -> None:
    """h 的负控邻格：两档的键不同（`patrol_round_missing` ≠ `not_active`），不许折平成一格。"""
    env0 = _tree(tmp_path, "probe")
    actives = [str(c) for c in env0["actives"]]
    missing = AL._refusal_key({"patrol_round": {"missing": [actives[-1]],
                                                "verdicts": {}, "missing_checked": True}})
    counted = AL._refusal_key({"data": {"status": "refused", "refused": "not_active"}})
    assert missing == "patrol_round_missing" and counted == "not_active", (missing, counted)
    assert missing != counted
    # 三态：`data.status="passed"` 与 `missing_checked=false` 都不是拒因。
    assert AL._refusal_key({"data": {"status": "passed", "verdicts": {"t-1": "passed"}}}) == ""
    assert AL._refusal_key({"patrol_round": {"missing": [], "missing_checked": False}}) == ""


def test_g_reverse_vacuum_without_the_codes_branch_the_batch_degrades(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """g-反真空：把 `codes` 那一支摘掉（`_patrol_codes` 恒 `None`）⇒ 批量的两条都必红。

    没有这一条，g 有可能只是被"`codes` 恰好落在 `additionalProperties` 之外"满足的 ——
    而真正让一批一次成立的是 `_patrol_codes` 把名单读出来再逐号跑同一套 `_one`。
    """
    monkeypatch.setattr(CT, "_patrol_codes", lambda codes: None)
    env = _tree(tmp_path)
    codes = [str(c) for c in env["actives"]] + [str(c) for c in env["deads"]]
    res = _call(env, "conductor.patrol_verdict", codes=codes, verdict="pass")
    data = dict(res.data)
    # 摘掉之后：`codes` 不被读 ⇒ 一个号都没有 ⇒ 受控拒，`verdicts` 空、`missing` 判不了。
    assert data["refused"] == "bad_code", data
    assert data["verdicts"] == {}, data["verdicts"]
    assert data["missing_checked"] is False, data
    # 而正控（不摘）在同一份夹具上是绿的 —— 两条断言打在同一件事上。
    monkeypatch.undo()
    good = dict(_call(env, "conductor.patrol_verdict", codes=codes, verdict="pass").data)
    assert len(good["verdicts"]) == 13 and good["missing_checked"] is True, good


def test_the_tool_is_still_one_of_ms_twenty_four(tmp_path: pathlib.Path) -> None:
    """工具面没多一件（这一单改的是 schema 与读数，不是册子）。"""
    env = _tree(tmp_path)
    assert "conductor.patrol_verdict" in env["reg"].names()
    spec = env["reg"].get("conductor.patrol_verdict")
    props = sorted((spec.params or {}).get("properties") or {})
    assert props == ["code", "codes", "text", "verdict"], props
    assert (spec.params or {}).get("required") == ["verdict"], spec.params.get("required")
    assert (spec.params or {}).get("additionalProperties") is False
    _ = CT.PATROL_VERDICTS

