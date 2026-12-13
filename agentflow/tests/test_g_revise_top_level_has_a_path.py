# -*- coding: utf-8 -*-
"""顶层 G 调 `G.revise`：受控拒 + 走 M 派活，且被派活的子 G 不受影响。

## 现场（只读取数，`temp/paper-fix/REPORT.md` §4）

`own.*` 只注入给"被 M 派活的子代理"（`agent_loop._registry_with_own_action`，R105 的
设计：那一趟被派的活才包成 `own.<动作>`）。顶层 `run-agent G` 用的是装配注册表
（`cli._exec_role` 把 `wiring["registry"]` 交给 `run_role`），没有注入点 ⇒ 顶层 G 照
手册喊 `G.revise` 只会拿 `unknown_tool`；而 `unknown_tool` 的并列候选还会把它往
`ledger.resolve` / `search.register` 一类无关工具上引。

这一组不改工具面，只把那条"名字不存在"换成一条带出口的受控拒。三条判据：

| 条 | 判据 | 反真空 / 正控 |
|---|---|---|
| a | 顶层 G 喊 `G.revise` / `revise` / `own.revise` ⇒ `ok=False`、kind 不是 `unknown_tool`、拒信含"走 M 派活"与可照抄的 `conductor.summon(target_role="G", …)` | 把拒信里的指路摘掉 ⇒ a 红（b） |
| b | 摘掉指路后同一条 a 必须红 | 证明 a 的绿来自产品拒信，不是夹具自己写的 |
| c | 被 M 派活的子 G 仍然拿得到 `own.revise` 并真调通 | 子代理那一侧不受影响（正控） |

零网络、零真实模型：替身模型只回剧本。
"""

from __future__ import annotations

import json
import pathlib
import sys

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import agent_loop as AL
from agentflow import capabilities as C
from agentflow.conductor import Conductor, LocalBackend
from agentflow.llmseam import LlmSeam
from agentflow.store import Store
from agentflow.tools import build_registry

ROLE = "G"
TASK = "把这条 claim 补进 documents"


class _Scripted:
    """照剧本回答的替身模型：每次取一条，取完重复最后一条。"""

    spec = type("Spec", (), {"model": "scripted", "api_key": "fake"})()

    def __init__(self, replies: list[str]) -> None:
        self.replies = list(replies)
        self.prompts: list[str] = []

    def complete(self, prompt: str, *, scope: str = "", system: str | None = None, **kw):
        self.prompts.append(prompt)
        text = self.replies[min(len(self.prompts) - 1, len(self.replies) - 1)]
        return type("Reply", (), {"ok": True, "text": text, "tokens_in": 10,
                                  "tokens_out": 10, "error_detail": "",
                                  "error_kind": ""})()


def _tool(name: str, args: dict) -> str:
    return json.dumps({"tool": name, "args": args, "why": "夹具这一步"},
                      ensure_ascii=False)


def _final(text: str) -> str:
    return json.dumps({"final": text, "evidence": []}, ensure_ascii=False)


def _world(tmp_path: pathlib.Path):
    ws = tmp_path / "ws"
    st = Store(ws)
    st.init()
    gw = _Scripted([])
    cond = Conductor(st, policy=None, backend=None)
    reg = build_registry(store=st, conductor=cond, workspace_root=str(ws)).registry
    return st, cond, reg, gw


def _run_top_level_g(st: Store, cond: Conductor, reg, gw: _Scripted,
                     replies: list[str]) -> AL.LoopRun:
    gw.replies = list(replies)
    return AL.run_role(ROLE, TASK, store=st, registry=reg, conductor=cond,
                       gateway=gw, session_root=st.root, sid="t", from_env=False,
                       max_steps=4)


def _first_tool(run: AL.LoopRun) -> dict:
    steps = [s for s in run.steps if s.shape == "tool"]
    assert steps, [(s.shape, s.result) for s in run.steps]
    return dict(steps[0].result)


def _assert_refusal(run: AL.LoopRun) -> dict:
    """a 的全部读数：受控拒 + 走 M 派活 + 可照抄形态。b 直接复用本函数。"""
    got = _first_tool(run)
    assert got.get("ok") is False, f"顶层 G 竟然把 G.revise 调通了：{got}"
    assert (got.get("meta") or {}).get("kind") == C.TOP_LEVEL_ACTION_REFUSAL_KIND, (
        f"顶层 G 拿到的不是受控拒（kind 不对）：{got}")
    blob = json.dumps(got, ensure_ascii=False)
    text = str(got.get("error") or "")
    assert "unknown_tool" not in blob, f"仍旧落回 unknown_tool：{blob}"
    assert "走 M 派活" in text, f"拒信没有指路：{text}"
    assert 'conductor.summon(target_role="G"' in text, (
        f"拒信没有可照抄的 conductor.summon 形态：{text}")
    assert "own.revise" in text, f"拒信没有点名子 G 的正路：{text}"
    return got


# ---------------------------------------------------------------- a：受控拒 + 正路

def test_a_top_level_g_revise_is_refused_with_the_m_dispatch_path(tmp_path):
    """a：顶层 G 的三种写法都拿到同一条受控拒（真机那一趟写的是 `G.revise`）。"""
    for index, raw in enumerate(("G.revise", "revise", "own.revise")):
        st, cond, reg, gw = _world(tmp_path / f"case-{index}")
        run = _run_top_level_g(st, cond, reg, gw, [
            _tool(raw, {"doc_id": "000000",
                        "new_claims": [{"text": "补的一条 claim",
                                        "citations": ["stmt:000001"]}]}),
            _final("被拒了，按纪律停下"),
        ])
        assert run.stop_reason == "final", run
        got = _assert_refusal(run)
        assert got.get("tool") == "G.revise", got
        assert st.rows("documents") == [], (
            "被拒的那一笔居然改了 documents："
            + json.dumps(st.rows("documents"), ensure_ascii=False)[:300])


# ---------------------------------------------------------------- b：反真空

def test_b_without_the_pointer_the_same_criterion_is_red(tmp_path, monkeypatch):
    """b：把拒信里的指路摘掉 ⇒ a 必须红。

    摘掉的是产品那一侧的覆盖条目（不是夹具自己的断言）；a 用的同一个
    `_assert_refusal` 在 `pytest.raises` 里当场红 —— 证明 a 的"走 M 派活"是
    产品拒信带来的，不是测试文件自己写死的。
    """
    monkeypatch.setitem(C.UNMATCHED_ACTION_EXITS, "G.revise",
                        "顶层 G 的工具面上没有 revise。")
    st, cond, reg, gw = _world(tmp_path / "no-pointer")
    run = _run_top_level_g(st, cond, reg, gw, [
        _tool("G.revise", {"doc_id": "000000"}),
        _final("被拒了"),
    ])
    with pytest.raises(AssertionError):
        _assert_refusal(run)


# ---------------------------------------------------------------- c：子代理正控

class _StubG:
    """G 的确定性替身：只实现 revise（这一组要的是"子代理那条路通不通"）。"""

    def __init__(self, store: Store) -> None:
        self.store = store

    def revise(self, **params) -> dict:
        return {"ok": True, "status": "revised",
                "doc_id": str(params.get("doc_id") or ""),
                "new_claims": len(list(params.get("new_claims") or []))}


def _child_world(tmp_path: pathlib.Path):
    """一个工作区 + 一条"G 被 M 派活"的台账行（空动作，S2 口径）。"""
    ws = tmp_path / "child"
    st = Store(ws)
    st.init()
    gw = _Scripted([])
    inner = LocalBackend({"G": ("object", _StubG(st))})
    inner.store = st
    backend = AL.LlmBackend(
        inner=inner, loops={("G", ""): {"max_steps": 4}}, session_root=ws, store=st,
        sid="t", workspace_root=str(ws),
        registry=build_registry(store=st, workspace_root=ws).registry,
        seam_factory=lambda role: LlmSeam(role=role, session_root=ws, gateway=gw,
                                          price=(0.0, 0.0), sid="t"))
    cond = Conductor(st, policy=None, backend=backend)
    backend.conductor = cond
    backend.registry = build_registry(store=st, conductor=cond,
                                      workspace_root=str(ws)).registry
    child = cond._write_new_row({
        "task_id": "", "role": "G", "action": "", "called_by": "M",
        "parent_task_id": "t-parent", "depth": 2, "input_key": "own@child",
        "status": "running", "outcome": None, "refusal_reason": None,
        "instance": "", "detail": "被 M 派活的子 G", "error": None,
        "started_at": "2026-12-09T00:00:00+08:00", "ended_at": None,
        "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
    }, note="start:G")
    return st, cond, backend, gw, child


def _steps(res: dict) -> list[dict]:
    path = str(res.get("llm_run_path") or "")
    if path and pathlib.Path(path).is_file():
        return list(json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
                    .get("steps") or [])
    return list((res.get("llm_run") or {}).get("steps") or [])


def test_c_a_summoned_child_g_still_gets_own_revise(tmp_path):
    """c（正控）：空动作派活时子 G 仍注入 `own.revise`，且真调通。

    这一条挡的是"为了让顶层拿到受控拒，把 own.* 从子代理那一侧也拿掉"那种修法：
    `_KNOWN_UNMATCHED_ACTIONS` 里的 G.revise 必须还在（子代理注入判据就是它）。
    """
    st, cond, backend, gw, child = _child_world(tmp_path)
    assert "revise" in backend._own_actions_to_expose(ROLE, action=""), (
        "子 G 的 own 动作清单里没有 revise —— 顶层那一改把子代理的路也堵了")
    gw.replies = [
        _tool("own.revise", {"doc_id": "000000",
                             "new_claims": [{"text": "补的一条 claim",
                                             "citations": ["stmt:000001"]}]}),
        _final("已改稿"),
    ]
    res = backend.call(ROLE, "", {}, token=None, instance="", task_id=child)
    assert res["stop_reason"] == "final", res
    first = next(s for s in _steps(res) if s.get("shape") == "tool")
    got = dict(first.get("result") or {})
    assert got.get("ok") is True, got
    assert got.get("tool") == "own.revise", got
    assert C.TOP_LEVEL_ACTION_REFUSAL_KIND not in json.dumps(got, ensure_ascii=False)
