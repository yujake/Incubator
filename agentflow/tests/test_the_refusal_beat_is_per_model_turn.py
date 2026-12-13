# -*- coding: utf-8 -*-
"""同一拒因的连击按「模型回合」计，判停推到回合边界（ENVELOPE-R2，2026-12-02）。

## 病（真机读数，`agentflow/temp/forensic-r2/REPORT.md` §1.2 / §1.4）

`projects/paper-rewrite-3` 10:10:34 那一次 `llm_call` 给了 13 条 `conductor.patrol_verdict`
（模型把整个调用信封多包了一层 ⇒ 全被 `param_error` 拒）。`_refusal_beat` 在逐条执行的循环里被调用，于是一个模型回合 = 13 个连击步：

```text
idx 44=1  45=1  46=2  47=1  48=2  49=3（提醒档）  50=4  51=5 STOP
```

第 5 条（排在 13 条里的第 8 条）就 `break`，剩下的 5 条被结算成 `not_executed`；
而 `dead_loop_nudge=3` 那句提醒写进了第 6 条的结果里 —— 模型这一回合已经结束了，
它一次都没有机会读到。提醒档形同虚设，整趟死在一个回合内。

顺带：`dead` / `same_call` 全程恒 1（13 条的 `code` 各不相同），所以"原地打转"那一档
一次都没武装 —— 不是它在停。

## 改后的口径

1. 同一个 `turn_index` 只累加 1（`_refusal_beat(turn=…)`）；
2. 到上限时只写读数，`break` 推到回合边界（这一回合的条目全部执行完之后）；
3. 于是 `dead_loop_nudge` 的提醒一定进得去下一次模型调用的上下文。

## 判据

| # | 判据 | 改前红在哪 |
|---|---|---|
| c | 真机形态彩排：一回合 13 条 `patrol_verdict`（信封多包一层）⇒ 10 条落地 / 3 条按业务拒、不再 `param_error` 连坐 | 改前 13 条全 `param_error`，第 8 条判停，后 5 条 `not_executed` |
| d | 一回合 13 条同形错误 ⇒ 不判死，`refusal_streak == 1`、13 条都执行过 | 改前 `refusal_streak == 5` 就在这个回合内收工 |
| e | 连续 5 个回合同形错误 ⇒ 仍以 `no_progress_limit` 收工（`refusal_stopped=True`） | ——（这一条守"该停的还停"） |
| e-反真空 | 把判停整体摘掉（`_refusal_beat` 打桩）⇒ e 红 | 证明 e 的绿灯压在那一段上 |
| f | 提醒在下一回合可被读到，且模型确实换了做法 | 改前提醒写在一个读不到的位置 |
| i | `agent_run_end` 有两格 `refusal_stopped` / `dead_loop_stopped` | 改前 44 个键里一格都没有，盘上只能靠 `final` 那句中文反推 |

"""
from __future__ import annotations

import json
import pathlib
from typing import Any, Mapping, Sequence

import pytest

# 同目录的夹具模块（本仓测试之间互相 import 的既有做法，见
# `test_the_same_refusal_cannot_loop.py` 的 `import test_agent_loop as TAL`）。
import test_agent_loop as TAL  # noqa: E402
from agentflow import agent_loop as AL  # noqa: E402
from agentflow import sessions as SS  # noqa: E402
from agentflow.agent_loop import AgentLoop  # noqa: E402
from agentflow.llmseam import LlmSeam  # noqa: E402

SID = "beat"
TASK = "ENVELOPE-R2 判据夹具"
TS = "2026-12-02T10:00:00+08:00"

#: 判停阈值与提醒档（与产品同一处：本文件不新造数）。
N = AL.AgentLoop.max_dead_loop
NUDGE = AL.AgentLoop.dead_loop_nudge

#: 同形错误的那一条：对一个不在台账里的号下结论 ⇒ `not_in_roster`（`ok=True` 的业务拒绝，
#: 不写盘、不写 relay，可以反复撞）。
#:
#: 为什么用 `conductor.patrol_verdict` 而不是 `table.update`：本仓的 `table.update` 不在 M
#: 的广告面上（原生调用那一侧先过 `judge_unknown_tool`），而真机那一趟撞的正是
#: `patrol_verdict`。拒信逐字相同这一件事由 `code` 固定 + `text` 变动来造：
#: `text` 进 `_call_key`（于是 `dead` 恒 1、不触发"原地打转"那一档），但它不进拒信
#: （`pass` 那一支在碰到正文之前就返回了）—— 这正是真机那一档的读数形态。
DENIED_TOOL = "conductor_patrol_verdict"
DENIED_CODE = "t-999999"
DENIED_REFUSED = "not_in_roster"


# ---------------------------------------------------------------- 夹具


class _Gate:
    """按剧本回原生 `tool_calls` 的替身模型（一次可给多条 = 一个模型回合）。"""

    spec = type("Spec", (), {"model": "stub", "api_key": "x"})()

    def __init__(self, script: Sequence[dict[str, Any]]) -> None:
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


def _call(name: str, args: Mapping[str, Any], cid: str) -> dict[str, Any]:
    return {"id": cid, "name": name, "arguments": json.dumps(dict(args), ensure_ascii=False)}


def _turn(*calls: dict[str, Any]) -> dict[str, Any]:
    return {"tool_calls": list(calls)}


def _final(text: str = "收工") -> dict[str, Any]:
    return _turn(_call("framework_final", {"final": text, "evidence": []}, "cf"))


def _child(cond: Any, parent: str, role: str, *, status: str = "running",
           detail: str = "") -> str:
    """建一条子代理实例行（与 `summon` 建的那种同形；本文件只借它的台账状态）。"""
    prow = cond._task(parent) or {}
    terminal = status in ("done", "cancelled", "failed")
    return cond._write_new_row({
        "task_id": "", "role": role, "action": "write_report", "called_by": "M",
        "parent_task_id": parent, "depth": int(prow.get("depth") or 1) + 1,
        "input_key": f"beat:{role}:{detail[:16]}", "status": status,
        "outcome": "ok" if terminal else None, "refusal_reason": None,
        "instance": "", "detail": detail or f"{role} 这一趟的活", "error": None,
        "started_at": TS, "ended_at": TS if terminal else None,
        "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
    }, note="start:beat")


def _loop(tmp_path: pathlib.Path, script: Sequence[dict[str, Any]], *,
          roster: bool = False) -> tuple[Any, _Gate, pathlib.Path, dict[str, Any]]:
    """跑一趟的接线（与 `test_the_same_refusal_cannot_loop` 同一条）。

    `roster=True` 时建一棵 10 活跃 + 3 已收工的树（真机那一轮的 13 个号）。
    """
    st, cond, registry, _gw, root = TAL._wired(tmp_path, {"M": ["{}"]}, max_steps=40)
    env: dict[str, Any] = {"st": st, "cond": cond, "reg": registry, "root": root}
    # 台账号要真的落在台账里：没有它，结构性收工闸会把任何 `final` 挡回去
    # （"这一趟没有台账 ⇒ 名下那棵树查不成"），于是判据量到的就不是本单的事。
    top = cond.open_top_level_run("M", "轮查彩排")
    env["top"] = top
    if roster:
        env["actives"] = [_child(cond, top, "F", detail=f"活跃 {i}") for i in range(10)]
        env["deads"] = [_child(cond, top, "V", status="done", detail=f"已收工 {i}")
                        for i in range(3)]
    gate = _Gate(script)
    loop = AgentLoop(role="M", session_root=root, registry=registry, conductor=cond,
                     seam=LlmSeam(role="M", session_root=root, gateway=gate, price=(0.0, 0.0),
                                  sid=SID),
                     workspace_root=str(root), sid=SID, store=st)
    return loop, gate, root, env


def _go(loop: Any, env: Mapping[str, Any]) -> Any:
    """跑这一趟（带台账号：结构性收工闸要读它名下那棵树）。"""
    return loop.run(TASK, summoned_by="user", my_task_id=str(env["top"]))


def _run_end(root: pathlib.Path) -> dict[str, Any]:
    events, problems = SS.read_session(root, sid=SID)
    assert not problems, problems
    ends = [e for e in events if str(e.get("kind") or "") == "agent_run_end"]
    assert len(ends) == 1, [e.get("kind") for e in events]
    return dict(ends[0])


# ---------------------------------------------------------------- c 真机形态彩排


def _wrapped(name: str, args: Mapping[str, Any]) -> dict[str, Any]:
    """真机那一份形状：整个调用信封被又包进 `args` 一层（内层是这件工具真正的实参）。"""
    return {"name": name, "args": dict(args)}


def _rehearsal(tmp_path: pathlib.Path) -> tuple[Any, _Gate, dict[str, Any], list[dict]]:
    """13 个号（10 活跃 + 3 已收工）、一个回合 13 条 `patrol_verdict`，全部多包一层。"""
    loop, gate, _root, env = _loop(tmp_path, [], roster=True)
    codes = [str(c) for c in env["actives"]] + [str(c) for c in env["deads"]]
    calls = [_call("conductor_patrol_verdict",
                   _wrapped("conductor.patrol_verdict", {"code": code, "verdict": "pass"}),
                   f"c{i}") for i, code in enumerate(codes)]
    # 剧本要在知道 13 个号之后才能写（`_Gate.script` 是可变的一份，与它的 `prompts` 并存）。
    gate.script = [_turn(*calls), _final()]
    run = _go(loop, env)
    env["codes"] = codes
    return run, gate, env, calls


def test_c_one_turn_of_thirteen_verdicts_lands_ten_and_refuses_three_by_business(
        tmp_path: pathlib.Path) -> None:
    """c：一回合 13 条 `patrol_verdict`（信封多包一层）⇒ 10 落地 / 3 按业务拒、不再连坐。"""
    run, gate, env, _calls = _rehearsal(tmp_path)
    steps = [s for s in run.steps if s.shape == "tool"]
    assert len(steps) == 13, (
        f"13 条调用该有 13 步（改前第 8 条就 break，后 5 条 `not_executed`）："
        f"{len(steps)} 步 / 步总数 {len(run.steps)}")

    # 一个 `param_error` 都不许有：信封已经被拆开了。
    kinds = [str(s.result.get("kind") or "") for s in steps]
    assert "param_error" not in kinds, kinds
    unwrapped = [s.result.get("unwrapped") for s in steps]
    assert unwrapped == [True] * 13, f"13 条都该带 `unwrapped=True`：{unwrapped}"

    data = [dict(s.result.get("data") or {}) for s in steps]
    statuses = [str(d.get("status") or "") for d in data]
    assert statuses.count("passed") == 10, statuses
    assert statuses.count("refused") == 3, statuses
    refused = sorted(str(d.get("refused") or "") for d in data if d.get("status") == "refused")
    assert refused == ["not_active"] * 3, refused
    # 3 条业务拒绝打的正是那 3 个已收工的号（不是别的号）。
    hit = sorted(str(d.get("code") or "") for d in data if d.get("status") == "refused")
    assert hit == sorted(str(c) for c in env["deads"]), (hit, env["deads"])
    # 这一趟不是"同一拒因"停的（13 条同一个回合最多算 1 次）。
    #
    # `stop_reason` 刻意不断言 `final`：这一棵树上 10 个子还在跑，结构性收工闸会把
    # `final` 挡回去（"还有子代理在飞"），而剧本用完之后的空回复走夹具的逃生口
    # （`bad_json_limit`，与 `test_the_same_refusal_cannot_loop` 同一条约定）。
    assert run.stop_reason != "no_progress_limit", run.to_dict().get("stop_reason")
    assert run.refusal_stopped is False, run.to_dict()


def test_c2_the_thirteen_calls_really_share_one_turn(tmp_path: pathlib.Path) -> None:
    """c 的前提（判据的可判性）：13 条真的属于同一个 `turn_index`。"""
    run, _gate, _env, _calls = _rehearsal(tmp_path)
    turns = {int((s.result.get("multi_call") or {}).get("turn_index", -1))
             for s in run.steps if s.shape == "tool"}
    assert len(turns) == 1, f"13 条不属于一个回合 ⇒ 这条判据测的不是本单的现场：{turns}"
    idx = [int((s.result.get("multi_call") or {}).get("call_index", -1))
           for s in run.steps if s.shape == "tool"]
    assert idx == list(range(13)), idx


# ---------------------------------------------------------------- d 一回合 13 条同形错误


def _one_turn_of_errors(n: int = 13, *, turn: int = 0) -> dict[str, Any]:
    """一个回合里的 n 条同形错误（`text` 各不相同，拒信逐字相同）。"""
    return _turn(*[_call(DENIED_TOOL,
                         {"code": DENIED_CODE, "verdict": "pass",
                          "text": f"第 {turn} 回合第 {i} 条"},
                         f"e{turn}-{i}") for i in range(n)])


def test_d_thirteen_same_shape_errors_in_one_turn_do_not_stop_the_run(
        tmp_path: pathlib.Path) -> None:
    """d：一回合 13 条同形错误 ⇒ 不判死，`refusal_streak == 1`，13 条都执行过。"""
    loop, gate, root, env = _loop(tmp_path, [_one_turn_of_errors(), _final()])
    run = _go(loop, env)

    assert run.stop_reason != "no_progress_limit", (
        f"一个回合里的 13 条同形错误不该判停：stop_reason={run.stop_reason!r}、"
        f"模型调用 {len(gate.prompts)} 次、步数 {len(run.steps)}")
    assert run.refusal_stopped is False, run.to_dict()
    assert int(run.refusal_streak) == 1, (
        f"同一回合只该累加 1（改前是 5）：streak={run.refusal_streak!r}")
    steps = [s for s in run.steps if s.shape == "tool"]
    assert len(steps) == 13, f"13 条都该执行（改前后 5 条是 `not_executed`）：{len(steps)}"
    refused = [str((s.result.get("data") or {}).get("refused") or "") for s in steps]
    assert refused == [DENIED_REFUSED] * 13, refused
    # 逐条都真的记了账（`multi_call.call_index` 连续）。
    idx = [int((s.result.get("multi_call") or {}).get("call_index", -1)) for s in steps]
    assert idx == list(range(13)), idx
    # "原地打转"那一档一次都不该武装（13 条调用各不相同）。
    assert int(run.dead_loop_max) == 1, run.dead_loop_max


# ---------------------------------------------------------------- e 5 个回合 ⇒ 仍停


def _five_turns_of_errors(n: int = N) -> list[dict[str, Any]]:
    """n 个回合、每个回合一条同形错误，且拒信逐字相同（连击才会累加）。

    走文本协议 + `table.update`：`row_id` 每次不同（于是 `_call_key` 不同、`dead` 恒 1），
    而 `role_denied` 那句拒信里没有 `row_id`（于是 `refusal_reading` 逐字相同）。
    原生协议做不成这一格：`conductor.patrol_verdict` 的回执把实参原样回显，
    改哪个参数都会改读数。这正是真机那一档的形态 —— 13 个 `code` 不同，拒信一字不差。
    """
    return [{"text": json.dumps(
        {"tool": "table.update",
         "args": {"table": "tasks", "row_id": f"nope-{t}", "values": {}}},
        ensure_ascii=False)} for t in range(n)]


def _e_problems(tmp_path: pathlib.Path) -> list[str]:
    """e 的判据本体（抽成函数：反真空复用同一套断言，不另写一份更松的）。"""
    loop, gate, root, env = _loop(tmp_path, _five_turns_of_errors() + [_final()])
    run = _go(loop, env)
    problems: list[str] = []
    if run.stop_reason != "no_progress_limit":
        problems.append(f"5 个回合各撞一次同一道闸 ⇒ 该停（no_progress_limit），"
                        f"实际 {run.stop_reason!r}；模型调用 {len(gate.prompts)} 次")
    if run.refusal_stopped is not True:
        problems.append(f"`refusal_stopped` 该是 True，实际 {run.refusal_stopped!r}")
    if int(run.refusal_streak) != N or int(run.refusal_max) != N:
        problems.append(f"连击读数该是 {N}/{N}，实际 streak={run.refusal_streak!r} "
                        f"max={run.refusal_max!r}")
    if run.dead_loop_stopped:
        problems.append("`dead_loop_stopped` 也成了 True：两档的收工读数混了")
    if len(gate.prompts) > N:
        problems.append(f"模型调用该至多 {N} 次（第 {N} 个回合边界就停），"
                        f"实际 {len(gate.prompts)} 次")
    if any("回合边界" not in str(n) for n in run.notes if "同一拒因" in str(n)):
        problems.append("收工那一行的 notes 没写「判停推到回合边界」：" + str(list(run.notes)[-3:]))
    return problems


def test_e_five_turns_of_the_same_error_still_stop_the_run(tmp_path: pathlib.Path) -> None:
    """e：连续 5 个回合同形错误 ⇒ 仍以 `no_progress_limit` 收工（该停的还停）。"""
    problems = _e_problems(tmp_path)
    assert not problems, "；".join(problems)


def test_e_reverse_vacuum_stubbing_the_beat_away_makes_e_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """e-反真空：把判停整体摘掉 ⇒ e 必红（否则 e 可能只是被别的上限满足的）。"""
    monkeypatch.setattr(AgentLoop, "_refusal_beat",
                        lambda self, run, result, *, step, brief, turn=None: {})
    problems = _e_problems(tmp_path)
    assert problems, "把判停打桩掉之后 e 照样绿 ⇒ 它测的不是这一处"
    assert any("该停" in p for p in problems), problems


# ---------------------------------------------------------------- f 提醒在下一回合可读


def test_f_the_nudge_is_readable_in_the_next_turn_and_the_model_changes_its_move(
        tmp_path: pathlib.Path) -> None:
    """f：`dead_loop_nudge` 的提醒进得了下一次模型调用的上下文，且模型换了做法。

    三个回合各撞一次同一道闸（streak 到 3 ⇒ 提醒档），第 4 个回合看不到就说明
    提醒写在一个读不到的位置 —— 那正是改前那一趟的形态（提示写进第 6 条，
    而这个回合随第 8 条的判停一起结束）。
    """
    script = (_five_turns_of_errors(NUDGE)
              + [{"text": json.dumps({"tool": "conductor.state", "args": {}},
                                     ensure_ascii=False)}]
              + [_final()])
    loop, gate, _root, env = _loop(tmp_path, script)
    run = _go(loop, env)

    assert len(gate.prompts) >= NUDGE + 2, len(gate.prompts)
    # 提醒落在第 NUDGE 个回合的那一步结果里。
    nudged = [s for s in run.steps
              if s.shape == "tool" and str(s.result.get("框架提醒") or "")]
    assert len(nudged) == 1, [str(s.result.get("框架提醒") or "") for s in run.steps]
    text = str(nudged[0].result.get("框架提醒") or "")
    assert "同一个拒因" in text and f"第 {NUDGE} 次" in text, text[:200]
    # ① 提醒真的进了下一回合的提示词（这是"可被读到"的唯一机器判据）。
    assert "同一个拒因" in gate.prompts[NUDGE] and f"第 {NUDGE} 次" in gate.prompts[NUDGE], (
        f"第 {NUDGE + 1} 次模型调用的上下文里没有那句提醒 ⇒ 它读不到。\n"
        f"提示词尾部：{gate.prompts[NUDGE][-400:]}")
    # ①的反面（同一份材料上的两支）：第 NUDGE 次调用的上下文里没有它 ——
    # 提醒是这一步才产生的，不是早就写过。少了这一支，"提示词里有那句话"可能来自别处。
    assert "同一个拒因" not in gate.prompts[NUDGE - 1], (
        f"第 {NUDGE} 次调用（提醒之前那一回合）就已经有这句话了 ⇒ 这一条量的不是这一步的提醒")
    # ② 模型确实换了做法：第 4 个回合用的是另一件工具，而且它成功了。
    turn4 = [s for s in run.steps if s.shape == "tool"][NUDGE]
    assert str((turn4.payload or {}).get("name") or "") == "conductor.state", turn4.payload
    assert turn4.result.get("ok") is True, turn4.result
    # ③ 这一趟没被拒因档收工（提醒起了作用 = 一路走到 final）。
    assert run.stop_reason == "final", run.to_dict().get("stop_reason")
    assert run.refusal_stopped is False, run.to_dict()


# ---------------------------------------------------------------- i 两档落盘可分辨


def _flag_problems(end: Mapping[str, Any]) -> list[str]:
    """i 的判据本体：`agent_run_end` 上两格都在、且值是布尔。

    抽成函数是为了让反真空（把键从一份拷贝里删掉）复用同一套断言。
    """
    problems: list[str] = []
    for key in ("refusal_stopped", "dead_loop_stopped"):
        if key not in end:
            problems.append(f"`agent_run_end` 没有 `{key}` —— 盘上分不出是哪一档停的")
        elif not isinstance(end.get(key), bool):
            problems.append(f"`{key}` 不是布尔（{end.get(key)!r}）⇒ 读的人还得猜")
    if "refusal_stopped" in end and "dead_loop_stopped" in end:
        if end["refusal_stopped"] is True and end["dead_loop_stopped"] is True:
            problems.append("两档同时说是自己停的 ⇒ 读数互相冒充")
    return problems


def test_i_the_run_end_carries_both_stop_flags(tmp_path: pathlib.Path) -> None:
    """i：拒因档收工的那一趟，`agent_run_end` 上 `refusal_stopped=True` / `dead_loop_stopped=False`。"""
    loop, _gate, root, env = _loop(tmp_path, _five_turns_of_errors() + [_final()])
    run = _go(loop, env)
    assert run.stop_reason == "no_progress_limit", run.to_dict().get("stop_reason")
    end = _run_end(root)

    assert _flag_problems(end) == [], _flag_problems(end)
    assert end["refusal_stopped"] is True, end.get("refusal_stopped")
    assert end["dead_loop_stopped"] is False, end.get("dead_loop_stopped")
    # 两档同写 `no_progress_limit`，靠这两格分得开 —— 这就是这一条的用处。
    assert str(end.get("stop_reason") or "") == "no_progress_limit", end.get("stop_reason")


def test_i_reverse_vacuum_a_run_end_without_the_flags_turns_i_red(
        tmp_path: pathlib.Path) -> None:
    """i-反真空：把两格从一份拷贝里删掉（= 改前"只写在 `LoopRun` 里"）⇒ 同一条判据必红。"""
    loop, _gate, root, env = _loop(tmp_path, _five_turns_of_errors() + [_final()])
    _go(loop, env)
    end = _run_end(root)
    assert _flag_problems(end) == []

    stripped = {k: v for k, v in end.items()
                if k not in ("refusal_stopped", "dead_loop_stopped")}
    problems = _flag_problems(stripped)
    assert problems, "删掉两格之后判据照样绿 ⇒ 它测的不是那两格"
    assert all("没有" in p for p in problems), problems
