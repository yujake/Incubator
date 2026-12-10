# -*- coding: utf-8 -*-
"""顶层叫角色级动作：39 条出口 / 反真空 / 子代理正控 / `--drive` 提示。

## 现场（2026-12-09，GAP-GREVISE 的同族）

`own.*` 只注入给"被 M 派活的子代理"（`agent_loop._own_actions_to_expose` 读
`capabilities._KNOWN_UNMATCHED_ACTIONS`）。顶层 `run-agent <角色>` 用的是装配注册表，
没有注入点 ⇒ 顶层照手册喊 `<角色>.<动作>` 只会拿 `unknown_tool`，而 `unknown_tool`
的并列候选会把它往无关工具上引。G 的三件先由 `389a21a0` 开了出口；这一组补齐其余
39 条角色级动作。

| 条 | 判据 | 反真空 / 正控 |
|---|---|---|
| a | 39 条全部登记出口；每条含"走 M 派活"、可照抄的 `conductor.summon(target_role=…)` 与 `own.<动作>` | 摘掉任一条 ⇒ 该条变红（b） |
| b | 把 `B.register_statement` 的出口摘掉 ⇒ 同一条 a 的断言当场红，退回 `unknown_tool` | 证明 a 的绿来自产品拒信，不是夹具自己写的 |
| c | 空动作派活的子 E 仍拿得到 `own.run_script_experiment` 并真调通；六个角色的 39 条都仍在注入清单里 | 子代理那一侧不受影响（正控） |
| d | `--drive D.consider` 在顶层 D 的 stderr 给出"只对 llm_conductor 的 loops 生效 / 顶层请走 M 派活" | 别的角色的 `--drive` 不提示（负控） |
| e | 出口里写到的直接正路（`search.literature` / `search.shelf` / `graph.stats` / `trace.*` / `research.*` / `verify.run_experiment`）都是该角色工具面上真有的工具 | 防止把"正路"写成不存在的工具 |

零网络、零真实模型：替身模型只回剧本。
"""

from __future__ import annotations

import json
import pathlib
import sys
from argparse import Namespace

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import agent_loop as AL
from agentflow import capabilities as C
from agentflow import cli
from agentflow.conductor import Conductor, LocalBackend
from agentflow.llmseam import LlmSeam
from agentflow.secretary import Secretary
from agentflow.store import Store
from agentflow.tools import build_registry
from agentflow.tools.conductor_tools import reset_cache


#: `389a21a0` 已开的 G 三件不在这一批；这里只钉本轮补齐的 39 条。
NEW_EXIT_KEYS: tuple[str, ...] = (
    "A.run", "A.run_once", "A.search_literature", "A.shelf_search",
    "B.run", "B.run_once", "B.reprocess_once", "B.run_reprocess",
    "B.decide_structural_duplicate", "B.resolve_structural_duplicate",
    "B.register_statement", "B.land_manuscript", "B.ingest_manuscript",
    "B.open_polish_copy", "B.refute_by_sign",
    "C.hottest", "C.paths", "C.cold", "C.gaps", "C.contradictions",
    "C.structural_duplicates", "C.handle", "C.proof_chain",
    "D.probe_c", "D.ingest", "D.ingest_detailed", "D.trace_question",
    "D.trace_l3", "D.assess", "D.submit_gaps", "D.consider", "D.poll",
    "D.adjudicate", "D.research", "D.run_round", "D.write_report",
    "D.propose_question",
    "E.run_script_experiment",
    "H.judge_quote_semantics",
)

#: 顶层样本：六个角色各一条（A/B/C/D/E/H）。B 与 H 没有直接工具正路，其余各有一条。
ROLE_SAMPLES: tuple[tuple[str, str, dict], ...] = (
    ("A", "A.shelf_search", {"query": "cube slicing"}),
    ("B", "B.register_statement", {
        "statement_full": "设 G 是有限连通图；则距离的标准化收敛到正态。",
        "origin": "external_lit", "source_lit_id": "000000",
        "page_range": {"start": 1, "end": 2},
    }),
    ("C", "C.hottest", {"top_n": 3}),
    ("D", "D.trace_l3", {"lit_ids": ["000001"]}),
    ("E", "E.run_script_experiment", {
        "claim": "R(3,4)=9", "claim_key": "ramsey-r34",
        "script_path": "code/exp/ramsey.py", "method": "exhaustive_search",
    }),
    ("H", "H.judge_quote_semantics", {"quote": "同一句话", "span": "同一句话。"}),
)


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


def _run_role(role: str, st: Store, cond: Conductor, reg, gw: _Scripted,
              replies: list[str]) -> AL.LoopRun:
    gw.replies = list(replies)
    return AL.run_role(role, "夹具任务", store=st, registry=reg, conductor=cond,
                       gateway=gw, session_root=st.root, sid="t", from_env=False,
                       max_steps=4)


def _first_tool(run: AL.LoopRun) -> dict:
    steps = [s for s in run.steps if s.shape == "tool"]
    assert steps, [(s.shape, s.result) for s in run.steps]
    return dict(steps[0].result)


def _assert_controlled_refusal(got: dict, role: str, action: str) -> None:
    assert got.get("ok") is False, f"顶层 {role} 竟然把 {action} 调通了：{got}"
    assert got.get("tool") == f"{role}.{action}", got
    assert (got.get("meta") or {}).get("kind") == C.TOP_LEVEL_ACTION_REFUSAL_KIND, (
        f"顶层 {role} 拿到的不是受控拒（kind 不对）：{got}")
    blob = json.dumps(got, ensure_ascii=False)
    text = str(got.get("error") or "")
    assert "unknown_tool" not in blob, f"仍旧落回 unknown_tool：{blob}"
    assert "走 M 派活" in text, f"拒信没有指路：{text}"
    assert f'conductor.summon(target_role="{role}"' in text, (
        f"拒信没有可照抄的 conductor.summon 形态：{text}")
    assert f"own.{action}" in text, f"拒信没有点名子角色的正路：{text}"


# ---------------------------------------------------------------- a：39 条逐条


def test_a_all_39_new_actions_have_the_same_exit_shape():
    """a：39 条全在表里，每条都能给出受控拒那段出口（含 M 派活与可照抄形态）。"""
    assert len(NEW_EXIT_KEYS) == 39, len(NEW_EXIT_KEYS)
    assert len(set(NEW_EXIT_KEYS)) == 39, "样本里有重复键"
    g_keys = {"G.revise", "G.refresh_markdown", "G.render"}
    assert set(C.UNMATCHED_ACTION_EXITS) == set(NEW_EXIT_KEYS) | g_keys, (
        "出口表多出或缺少条目："
        f"多 {sorted(set(C.UNMATCHED_ACTION_EXITS) - set(NEW_EXIT_KEYS) - g_keys)}；"
        f"少 {sorted((set(NEW_EXIT_KEYS) | g_keys) - set(C.UNMATCHED_ACTION_EXITS))}")
    for key in NEW_EXIT_KEYS:
        role, _, action = key.partition(".")
        assert key in C._KNOWN_UNMATCHED_ACTIONS, f"{key} 不在 _KNOWN_UNMATCHED_ACTIONS 里"
        text = C.own_action_exit(role, action)
        assert text, f"{key} 没有出口"
        assert "走 M 派活" in text, f"{key} 的出口没有指路：{text}"
        assert f'conductor.summon(target_role="{role}"' in text, (
            f"{key} 的出口没有可照抄形态：{text}")
        assert f"own.{action}" in text, f"{key} 的出口没有点名 own.{action}：{text}"


# ---------------------------------------------------------------- e：正路是真工具


def test_e_every_direct_path_named_in_an_exit_is_a_real_tool(tmp_path):
    """e：出口里写的"直接正路"必须在该角色的顶层工具面上，不能是编的。"""
    st, _cond, reg, _gw = _world(tmp_path)
    pairs: tuple[tuple[str, str, str], ...] = (
        ("A.search_literature", "search.literature", "A"),
        ("A.shelf_search", "search.shelf", "A"),
        ("A.shelf_search", "search.local", "A"),
        ("C.hottest", "graph.stats", "C"),
        ("C.paths", "graph.relations_between", "C"),
        ("C.cold", "graph.stats", "C"),
        ("C.gaps", "graph.stats", "C"),
        ("C.gaps", "graph.neighbors", "C"),
        ("C.gaps", "graph.relations_between", "C"),
        ("C.handle", "analysis.register_report", "C"),
        ("C.handle", "graph.stats", "C"),
        ("C.handle", "ledger.resolve", "C"),
        ("C.handle", "ledger.expand", "C"),
        ("C.handle", "trace.chain", "C"),
        ("C.proof_chain", "ledger.resolve", "C"),
        ("C.proof_chain", "ledger.expand", "C"),
        ("C.proof_chain", "trace.chain", "C"),
        ("D.probe_c", "graph.neighbors", "D"),
        ("D.probe_c", "graph.relations_between", "D"),
        ("D.trace_question", "trace.relation", "D"),
        ("D.trace_question", "trace.concept", "D"),
        ("D.trace_question", "trace.chain", "D"),
        ("D.trace_question", "trace.literature", "D"),
        ("D.trace_l3", "trace.literature", "D"),
        ("D.submit_gaps", "research.submit_gap", "D"),
        ("D.consider", "research.set_status", "D"),
        ("D.consider", "research.submit_gap", "D"),
        ("D.poll", "research.poll_waiting", "D"),
        ("E.run_script_experiment", "verify.run_experiment", "E"),
    )
    for key, tool, role in pairs:
        who, _, action = key.partition(".")
        text = C.own_action_exit(who, action)
        assert tool in text, f"{key} 的出口没写 {tool}：{text}"
        spec = reg._specs.get(tool)
        assert spec is not None, f"{tool} 不在装配出来的工具面上"
        assert role in (spec.roles or ()), f"{tool} 的工具面里没有角色 {role}"


def test_e_b_register_statement_does_not_invent_a_b_register_tool():
    """e（负控）：`B.register_statement` 没有 `b.register` 这件工具，出口不许瞎指。"""
    text = C.own_action_exit("B", "register_statement")
    assert "b.register" not in text, text
    st_text = C.own_action_exit("B", "register_statement")
    assert "table.create(table='statements')" in st_text, (
        "出口没有点名那条会绕过五道预检的替代路："
        + st_text)


# ---------------------------------------------------------------- b：顶层受控拒


@pytest.mark.parametrize("role,raw,args", ROLE_SAMPLES)
def test_b_top_level_role_gets_a_controlled_refusal_with_the_path(
        tmp_path, role, raw, args):
    """b：六个角色各抽一条，顶层叫它 ⇒ 受控拒 + 正路 + 不落 unknown_tool。"""
    st, cond, reg, gw = _world(tmp_path)
    run = _run_role(role, st, cond, reg, gw, [_tool(raw, args), _final("被拒了")])
    assert run.stop_reason == "final", run
    got = _first_tool(run)
    _assert_controlled_refusal(got, role, raw.split(".", 1)[1])
    # 受控拒真的没让动作写下去：两条最容易被通用写口替代的动作各查一张表。
    if role == "B":
        assert st.rows("statements") == [], "被拒的登记居然写了 statements"
    if role == "E":
        assert st.rows("experiments") == [], "被拒的实验居然写了 experiments"


def test_b_bare_run_is_not_aliased_to_ocr(tmp_path):
    """e（正控）：顶层 B 的裸 `run` 不能被后缀别名派成 `ocr.run`，要给 B.run 的出口。"""
    st, cond, reg, gw = _world(tmp_path)
    run = _run_role("B", st, cond, reg, gw, [
        _tool("run", {"max_docs": 2}),
        _final("被拒了"),
    ])
    got = _first_tool(run)
    _assert_controlled_refusal(got, "B", "run")
    assert got.get("tool") != "ocr.run", got


def test_b_without_the_exit_the_same_criterion_is_red(tmp_path, monkeypatch):
    """b（反真空）：摘掉 `B.register_statement` 的出口 ⇒ 同一条断言当场红。"""
    monkeypatch.delitem(C.UNMATCHED_ACTION_EXITS, "B.register_statement")
    st, cond, reg, gw = _world(tmp_path)
    run = _run_role("B", st, cond, reg, gw, [
        _tool("B.register_statement", {"statement_full": "x"}),
        _final("被拒了"),
    ])
    got = _first_tool(run)
    assert (got.get("meta") or {}).get("kind") == "unknown_tool", got
    assert "走 M 派活" not in str(got.get("error") or ""), got
    with pytest.raises(AssertionError):
        _assert_controlled_refusal(got, "B", "register_statement")


# ---------------------------------------------------------------- c：子代理正控


class _StubE:
    """E 的确定性替身：只实现 `run_script_experiment`（这一组要的是子代理那条路）。"""

    def __init__(self, store: Store) -> None:
        self.store = store

    def run_script_experiment(self, **params) -> dict:
        return {"ok": True, "status": "ran", "claim": str(params.get("claim") or ""),
                "method": str(params.get("method") or "")}


def _child_world(tmp_path: pathlib.Path):
    ws = tmp_path / "child"
    st = Store(ws)
    st.init()
    gw = _Scripted([])
    inner = LocalBackend({"E": ("object", _StubE(st))})
    inner.store = st
    backend = AL.LlmBackend(
        inner=inner, loops={("E", ""): {"max_steps": 4}}, session_root=ws, store=st,
        sid="t", workspace_root=str(ws),
        registry=build_registry(store=st, workspace_root=ws).registry,
        seam_factory=lambda role: LlmSeam(role=role, session_root=ws, gateway=gw,
                                          price=(0.0, 0.0), sid="t"))
    cond = Conductor(st, policy=None, backend=backend)
    backend.conductor = cond
    backend.registry = build_registry(store=st, conductor=cond,
                                      workspace_root=str(ws)).registry
    # 2026-12-10（实例级绝对编码）：真机里子代理由 `Conductor.summon` 的 [5b] 登记进
    # 父的名册，收工门读的「我名下」就是这个名册项自己的号。夹具只写台账行会让这个
    # 子 E「没有出生号」⇒ 收工门按『判不了』挡（`final_refused`）。这里走同一条漏斗。
    sec = Secretary("M", root=ws, store=st, enable_model=False)
    cond.roster_sink = sec
    child = cond._write_new_row({
        "task_id": "", "role": "E", "action": "", "called_by": "M",
        "parent_task_id": "t-parent", "depth": 2, "input_key": "own@child",
        "status": "running", "outcome": None, "refusal_reason": None,
        "instance": "", "detail": "被 M 派活的子 E", "error": None,
        "started_at": "2026-12-09T00:00:00+08:00", "ended_at": None,
        "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
    }, note="start:E")
    cond._register_roster(task_id=child, role="E", owner="t-parent",
                          meta={"brief": "夹具：E 子代理", "task": "夹具：跑一次实验"})
    return st, cond, backend, gw, child


def _steps(res: dict) -> list[dict]:
    path = str(res.get("llm_run_path") or "")
    if path and pathlib.Path(path).is_file():
        return list(json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
                    .get("steps") or [])
    return list((res.get("llm_run") or {}).get("steps") or [])


def test_c_a_summoned_child_still_gets_own_actions(tmp_path):
    """c（正控）：空动作派活的子 E 仍注入 `own.run_script_experiment` 并真调通。"""
    st, cond, backend, gw, child = _child_world(tmp_path)
    exposed = backend._own_actions_to_expose("E", action="")
    assert "run_script_experiment" in exposed, (
        "子 E 的 own 动作清单里没有 run_script_experiment —— 出口那一改把子代理也堵了")
    for role in "ABCDEH":
        expected = {k.split(".", 1)[1] for k in NEW_EXIT_KEYS if k.startswith(role + ".")}
        got = set(backend._own_actions_to_expose(role, action=""))
        assert expected <= got, f"{role} 少了这些 own 动作：{sorted(expected - got)}"
    gw.replies = [
        _tool("own.run_script_experiment", {
            "claim": "R(3,4)=9", "claim_key": "ramsey-r34",
            "script_path": "code/exp/ramsey.py", "method": "exhaustive_search",
        }),
        _final("已跑"),
    ]
    res = backend.call("E", "", {}, token=None, instance="", task_id=child)
    assert res["stop_reason"] == "final", res
    first = next(s for s in _steps(res) if s.get("shape") == "tool")
    got = dict(first.get("result") or {})
    assert got.get("ok") is True, got
    assert got.get("tool") == "own.run_script_experiment", got
    assert C.TOP_LEVEL_ACTION_REFUSAL_KIND not in json.dumps(got, ensure_ascii=False)


# ---------------------------------------------------------------- d：--drive 提示


def test_d_drive_top_level_hint_is_only_for_the_top_level_role():
    """d（正控 + 负控）：`--drive D.consider` 只提示顶层 D，不提示别的角色。"""
    hint = cli._drive_top_level_hint("D", {("D", "consider"): {}})
    assert "该开关只对 llm_conductor 的 loops 生效" in hint, hint
    assert "顶层请走 M 派活" in hint, hint
    assert 'conductor.summon(target_role="D"' in hint, hint
    assert cli._drive_top_level_hint("M", {("D", "consider"): {}}) == ""
    assert cli._drive_top_level_hint("D", {}) == ""


def _args(tmp_path: pathlib.Path, **kw) -> Namespace:
    base = dict(root=str(tmp_path / "ws"), sid="t", json=False, budget_usd=None,
                dispatch=False, provider=None, config=None, wall_clock_sec=None,
                no_ask=True, resume=False, stop_file=None, user_wait_sec=None,
                semantic_review=False, experiment_reasoning=False, subagents=False,
                allow_foreign_entries=False, lean=None, project=None, mode=None)
    base.update(kw)
    return Namespace(**base)


def _fake_seam_factory(role: str, *, root: pathlib.Path, sid: str | None,
                       usd_budget: float | None, store=None):
    return LlmSeam(role=role, session_root=root, gateway=_Scripted(
        [_final("完")]), price=(0.0, 0.0), sid=sid, usd_budget=usd_budget)


def test_d_top_level_cli_prints_the_drive_hint_on_stderr(tmp_path, monkeypatch,
                                                         capsys):
    """d（正控）：`run-agent D --drive D.consider` 真的把提示打到 stderr。"""
    monkeypatch.setattr(cli, "_agent_seam_factory", _fake_seam_factory)
    reset_cache()
    rc = cli.cmd_run_agent(_args(tmp_path, role="D", task="夹具任务",
                                 drive=["D.consider"], max_steps=2, rounds=1,
                                 report_every=1))
    err = capsys.readouterr().err
    assert rc == 0, err
    assert "该开关只对 llm_conductor 的 loops 生效" in err, err
    assert "顶层请走 M 派活" in err, err
    assert 'conductor.summon(target_role="D"' in err, err
