# -*- coding: utf-8 -*-
"""判据 ③：`search.providers` 到点就停（C1FIX-TOOLS，2026-11-23）。

## 现场（真机 C-1，`projects/sylow-1`，sid `2026-11-22e`）

`sessions/2026-11-22e.jsonl` 的那一条侧信道读数逐字是：

    {"kind":"tool_timeout","ts":"2026-11-23T13:36:17+08:00","role":"A",
     "tool":"search.providers","state":"deadline_passed_unobserved",
     "code":"PROVIDERS_TIMEOUT","timeout_ms":30000.0,"elapsed_ms":39328.0,
     "note":"search.providers 到点了但没有看截止（PROVIDERS_TIMEOUT after 30000ms，
             实际用了 39328ms）：这一件还没接检查点 ⇒ 结果照收，如实记下'没拦住'"}

表里声明了 30 秒，处理函数一次都没看那口钟 ⇒ 四个源依次探测把这一步拖到 39.3 秒，
结果照收。声明了截止却不看，比没有截止更糟：侧信道上写着"30 秒"，读的人
（模型与编排）却得到一份"这一件限过时"的假象。

## 改法（一处）

`_h_providers` 在每一个源探测之前问一次截止（`raise_if_timed_out()`），到点抛
`ToolTimedOut(PROVIDERS_TIMEOUT)`；`tool_timeout.TIMEOUT_TABLE` 的那一格从 `pending`
改成 `handler`。为什么检查点在"每个源之前"而不是函数开头：这一件的耗时是逐源叠加的
（每个源一次网络探测），开头那一处只能挡住"整件没开始"。

## 三格

| 格 | 用例 | 它要证明的事 |
|---|---|---|
| a | `test_a_a_slow_provider_stops_at_the_deadline` | 处理函数停在第 2 个源之前；读数 `observed`；循环的替换判据为真 |
| b | `test_b_the_model_visible_result_is_the_timeout_result` | 真跑 A 一拍：模型看到的是 DSH 形状的超时结果，不再"照收" |
| c | `test_c_without_the_checkpoint_the_same_fixture_does_not_stop` | 反真空：把检查点摘掉 ⇒ 三个源全探完、读数回到 `deadline_passed_unobserved` |

判据本体只有一个：`_problems(...)`（a/b 必须为空列表，c 必须非空）。
"慢的假 provider"就是判据自己的夹具：每个源 0.06 秒，截止 0.05 秒 —— 于是
"停在第 2 个源之前"这句话才有分辨力（真探 3 个源要 0.18 秒）。
"""
from __future__ import annotations

import json
import pathlib
import time
from typing import Any, Callable, Mapping

import pytest

from agentflow import sessions as SS
from agentflow import tool_timeout as TT
from agentflow.agent_loop import run_role
from agentflow.conductor import Conductor
from agentflow.llmseam import LlmSeam
from agentflow.store import Store
from agentflow.tools import build_registry
from agentflow.tools import search_tools as ST

#: 判据自己的钟（0.05 秒）与每个假源的耗时（0.06 秒）：三源真探完要 0.18 秒。
DEADLINE_SEC = 0.05
PER_PROBE_SEC = 0.06
#: 假源名单（三个）：第 1 个探完就过了截止，于是检查点必须在第 2 个之前停下来。
FAKE_PROVIDERS = ("fake-a", "fake-b", "fake-c")


# ====================================================================== 夹具


def _sleep_at_least(seconds: float) -> None:
    """睡够 `seconds` —— 本机的 `time.sleep(0.06)` 实测会早醒到 0.047 秒。

    为什么夹具必须自己兜住：这里量的是「每个源真的花掉 0.06 秒」这件事。Windows 的
    定时器粒度会把 0.06 睡成 0.047（`time.sleep(0.06)` 连测 15 次的最小值就是 0.047），
    于是第 1 个源根本没跨过 0.05 秒的截止 ⇒ 第 2 个源之前的检查点合法地放行，
    判据就会把"夹具早醒"读成"检查点没生效"（B-2 #5 实测读数：`calls=['fake-a','fake-b']`，
    而检查点就在 `search_tools.py` 的循环里、每个源之前一次）。
    夹具先睡到点、再按小片补齐到 `seconds`：声称 0.06 就真的花掉至少 0.06。
    """
    end = time.monotonic() + float(seconds)
    while True:
        left = end - time.monotonic()
        if left <= 0.0:
            return
        time.sleep(min(left, 0.01))


def _fake_probe_factory(calls: list[str]) -> Callable[..., dict]:
    """一个"会慢的假 provider"：每次探测至少睡 `PER_PROBE_SEC`，记下探过谁。"""

    def _fake(ctx: Any, name: str) -> dict:
        calls.append(str(name))
        _sleep_at_least(PER_PROBE_SEC)
        return {"name": str(name), "available": True, "status": "probed_ok",
                "reason": "判据的假源", "latency_s": PER_PROBE_SEC, "evidence": ""}

    return _fake


def _wire(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch,
          calls: list[str]) -> tuple[Store, Conductor, Any, pathlib.Path]:
    """一个空工作区 + 主控 + 工具层，并把三个源换成"会慢的假 provider"。"""
    root = tmp_path / "ws"
    store = Store(root)
    store.init()
    cond = Conductor(store, policy=None, backend=None)
    built = build_registry(store=store, conductor=cond, workspace_root=str(root),
                           session_root=str(root), sid="test-run")
    monkeypatch.setattr(ST, "_known_names", lambda ctx: list(FAKE_PROVIDERS))
    monkeypatch.setattr(ST, "_probe_provider", _fake_probe_factory(calls))
    # 判据装一格短钟（真表里是 30 秒；这里 monkeypatch 会自动撤掉）。
    monkeypatch.setitem(TT.TIMEOUT_TABLE, "search.providers",
                        TT.TimeoutDecl(DEADLINE_SEC, "PROVIDERS_TIMEOUT", "handler",
                                       "判据装的一格（真表的 30 秒见 tool_timeout.py）"))
    return store, cond, built.registry, root


def _problems(*, state: str, observed_timed_out: bool, probes: int,
              elapsed_sec: float, expected: str) -> list[str]:
    """判据本体（唯一一份）：这一件到底有没有停在截止上。

    `expected` 是 `"stops"`（a/b 的期望）或 `"does_not_stop"`（c 的期望）。
    """
    bad: list[str] = []
    if expected == "stops":
        if state != TT.OBSERVED:
            bad.append(f"侧信道读数不是 observed，而是 {state!r} ⇒ 工具没看那口钟")
        if not observed_timed_out:
            bad.append("循环的替换判据 `observed_timed_out` 是 False ⇒ 结果仍会被照收")
        if probes >= len(FAKE_PROVIDERS):
            bad.append(f"{probes} 个源全探完了（截止 {DEADLINE_SEC}s、每源 "
                       f"{PER_PROBE_SEC}s）⇒ 检查点没在源之间生效")
        if elapsed_sec >= PER_PROBE_SEC * len(FAKE_PROVIDERS):
            bad.append(f"耗时 {elapsed_sec:.2f}s ≥ 全部探完的 "
                       f"{PER_PROBE_SEC * len(FAKE_PROVIDERS):.2f}s ⇒ 它没有提前停")
    else:
        if state != TT.UNOBSERVED:
            bad.append(f"摘掉检查点之后读数应当回到 deadline_passed_unobserved，"
                       f"实际是 {state!r} ⇒ 这一格不是那条检查点在管")
        if probes < len(FAKE_PROVIDERS):
            bad.append(f"摘掉检查点之后只探了 {probes}/{len(FAKE_PROVIDERS)} 个源 ⇒ "
                       "反真空没到位（还有别的东西在拦）")
    return bad


# ====================================================================== a 处理函数停住


def test_a_a_slow_provider_stops_at_the_deadline(tmp_path: pathlib.Path,
                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    """a：三个慢源之下，处理函数停在第 2 个源之前，侧信道读数是 `observed`。"""
    calls: list[str] = []
    _store, _cond, registry, _root = _wire(tmp_path, monkeypatch, calls)
    t0 = time.monotonic()
    with TT.tool_deadline("search.providers") as scope:
        res = registry.call("search.providers", role="A")
    elapsed = time.monotonic() - t0
    assert res.ok is False, (
        "到点了却返回了成功结果（'照收'那一档又回来了）", res.error, calls)
    assert "PROVIDERS_TIMEOUT" in str(res.error), res.error
    assert _problems(state=scope.state, observed_timed_out=scope.observed_timed_out,
                     probes=len(calls), elapsed_sec=elapsed, expected="stops") == []
    assert calls == [FAKE_PROVIDERS[0]], (
        f"应当在第 2 个源之前停下，实际探了 {calls}")


def test_b_the_model_visible_result_is_the_timeout_result(tmp_path: pathlib.Path,
                                                          monkeypatch: pytest.MonkeyPatch) -> None:
    """b：真跑 A 一拍 —— 模型可见的结果是超时结果（不是一份探完的源清单）。

    `registry.call` 会把处理函数的异常翻成 `ok=False` 的结果；`agent_loop` 再按
    `observed_timed_out` 把它换成 DSH 形状的超时结果（逐字节相同，裁定 12-E）。
    这一条读的就是模型那一侧拿到的东西。
    """
    calls: list[str] = []
    store, cond, registry, root = _wire(tmp_path, monkeypatch, calls)
    seam = LlmSeam(role="A", session_root=root,
                   gateway=_scripted([_reply({"tool": "search.providers", "args": {}}),
                                      _reply({"final": "收工"})]),
                   price=(0.0, 0.0), sid="test-run")
    run = run_role("A", "看一眼今天哪个源能用", store=store, registry=registry,
                   conductor=cond, seam=seam, session_root=root,
                   workspace_root=str(root), sid="test-run", from_env=False)
    step = next(s for s in run.steps if s.shape == "tool")
    assert step.result["ok"] is False, step.result
    assert step.result["error"] == f"Error: tool call timed out after {DEADLINE_SEC * 1000:g}ms", (
        step.result, calls)
    assert step.result["meta"]["error_code"] == TT.TOOL_TIMEOUT, step.result["meta"]
    assert "providers" not in step.result.get("data", {}) or not step.result["data"], (
        "超时结果里还带着'探完了的源清单' ⇒ 结果仍被照收", step.result)
    events, problems = SS.read_session(root, sid="test-run")
    assert not problems, problems
    timeouts = [e for e in events if e.get("kind") == "tool_timeout"]
    assert len(timeouts) == 1, timeouts
    ev = timeouts[0]
    assert (ev["tool"], ev["code"], ev["state"]) == (
        "search.providers", "PROVIDERS_TIMEOUT", TT.OBSERVED), ev
    assert float(ev["elapsed_ms"]) < PER_PROBE_SEC * len(FAKE_PROVIDERS) * 1000, ev
    assert len(calls) < len(FAKE_PROVIDERS), calls


# ====================================================================== c 反真空


def test_c_without_the_checkpoint_the_same_fixture_does_not_stop(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """c（反真空）：把检查点摘掉 ⇒ 同一夹具三个源全探完、读数回到"没拦住"。

    摘的是 `tool_timeout.raise_if_timed_out`（处理函数每次调用时按模块属性取它）——
    这正是改前那一档：表里声明了 30 秒，处理函数一次都不问。
    """
    calls: list[str] = []
    _store, _cond, registry, _root = _wire(tmp_path, monkeypatch, calls)
    monkeypatch.setattr(TT, "raise_if_timed_out", lambda: None)
    t0 = time.monotonic()
    with TT.tool_deadline("search.providers") as scope:
        res = registry.call("search.providers", role="A")
    elapsed = time.monotonic() - t0
    assert res.ok is True, (
        "摘掉检查点之后仍然没探完 ⇒ 这一条反真空没有咬住处理函数", res.error, calls)
    assert len(calls) == len(FAKE_PROVIDERS), calls
    bad = _problems(state=scope.state, observed_timed_out=scope.observed_timed_out,
                    probes=len(calls), elapsed_sec=elapsed, expected="stops")
    assert bad, (f"摘掉检查点之后判据仍然全绿（夹具没有分辨力）：state={scope.state!r}、"
                 f"probes={calls}")


# ====================================================================== 声明那一半


def test_d_the_table_declares_a_handler_checkpoint() -> None:
    """d：表里那一格必须写着 `handler`，且读数里它落在"已接检查点"那一栏。

    为什么单列一条：`checkpoint` 是"这个处理函数现在到底会不会看信号"的唯一登记格；
    它若停在 `pending` 而代码里其实接了检查点（或反过来），侧信道读数就会与实现分家
    —— 而没有任何东西会红（这正是 C-1 现场的形态）。
    """
    decl = TT.lookup("search.providers")
    assert decl is not None, "`search.providers` 不在 TIMEOUT_TABLE 里"
    assert decl.checkpoint == "handler", decl.checkpoint
    assert decl.code == "PROVIDERS_TIMEOUT", decl.code
    reading = TT.table_reading()
    assert "search.providers" in reading["with_checkpoint"], reading
    src = pathlib.Path(ST.__file__).read_text(encoding="utf-8")
    assert "raise_if_timed_out()" in src, "检查点没写进处理函数"


# ====================================================================== 小工具


def _reply(obj: Mapping[str, Any]) -> str:
    return json.dumps(obj, ensure_ascii=False)


def _scripted(replies: list[str]) -> Any:
    import test_agent_loop as TAL

    return TAL.ScriptedGateway(replies)
