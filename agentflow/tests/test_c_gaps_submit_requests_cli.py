# -*- coding: utf-8 -*-
"""决策 3：C 的 `gaps(submit_requests)` 保默认 False；显式 opt-in 落在真实调用面（CLI `analyze`）。

## 现场（2026-12-16 审计 7）

C 的提示词教「让派你的人开 `gaps` 的 `submit_requests=true`」，但：

- `LOOP_PROTOCOL` 的 `summon` 形状与 `_do_summon` 都不读 `action`（`summon` 只交代任务），
  M 的 `conductor.summon` 工具也没有 `action`；C 自己的工具面上没有 `gaps`；
- 旧真机 76 条 `action=gaps` 的 C 任务全是 `called_by=M` 且 `params=null`；真机
  `search_requests.submitted_by` 没有 `agent-C`；
- 生产里只有自检直接调 `gaps(submit_requests=True)`；CLI `analyze --kind gaps` 也没开关。

所以「在 M/D 提示词里教传 `submit_requests=true`」是模型面做不到的假教法；改默认 True 会把
只读分析器每次 `gaps` 变成往 `search_requests` 写（破 I3 负控与 C 只读默认）。

## 定案

- 默认仍 `False`；`AgentC.gaps` / `C.handle` / `graph.gaps` 都不改。
- 唯一新增的显式入口：`agentflow analyze --kind gaps --submit-requests`（CLI 透传给
  `c.gaps(submit_requests=True)`）；`--text` 与其他 `--kind` 不接受它（带 flag 直接 exit 2，
  不静默忽略）。
- C/M/D 提示词改真话：C 拧不动、被自由派活时没有 `gaps` 工具；M 的请求闭环段不再把 C.gaps
  当自动生产者；D 的缺口闭环走自己的 `submit_gaps`。

## 判据（正控 + 反真空）

1. 默认零写：同一份 `_kn_store` 不传 flag 跑 CLI ⇒ `search_requests.json` 逐字节不变，
   报告写「开关：关闭（默认）」。
2. 带 flag 正写：`analyze --kind gaps --submit-requests` ⇒ 新增 `search_requests` 行
   （`submitted_by=agent-C`），报告写「开关：开启」。
3. 不存在的用法显式拒：`--kind hottest --submit-requests` / `--text … --submit-requests`
   ⇒ exit 2 + stderr 点明只对 `--kind gaps` 生效（不许静默忽略）。
4. 边界不变：C 工具面仍无 `gaps`；`AgentC.register_tools` 的 `graph.gaps` 参数仍只有
   `limit`；`AgentC.gaps()` / `C.handle("…找结构洞")` 默认不写 `search_requests`。
5. 提示词：C 不再教「让这次派你的人开」、保留 `submit_requests=true`；M 去掉 C.gaps 自动
   生产者；D 写明 C 的开关不由它点、缺口闭环走 `submit_gaps`；回灌旧句 / 删新句必红。
"""
from __future__ import annotations

import json

from agentflow import agent_prompts as AP
from agentflow import cli
from agentflow.agent_c import AgentC
from agentflow.store import Store
from agentflow.tools import build_registry
from agentflow.tools.base import ToolRegistry

from conftest import add_concept, add_relation, sync_counters

_LONG_DESC = "这是一条足够长的关系描述，用来说明信息量不低"


def _gap_store(root) -> Store:
    """一张有结构洞的小图（4 概念 / 3 关系）——与 I3 用例同一形状，保证 gaps 有候选。"""
    st = Store(root)
    st.init()
    for i in range(4):
        add_concept(st, f"{i:04d}", f"概念{i}", definition="d", sync=False)
    add_relation(st, "0000", ["0000", "0001"], "0000", description=_LONG_DESC,
                 quote="q0", quote_verified=True, sync=False)
    add_relation(st, "0001", ["0000", "0002"], "0001", description=_LONG_DESC,
                 quote="q1", quote_verified=True, sync=False)
    add_relation(st, "0002", ["0001", "0003"], "0000", description=_LONG_DESC,
                 quote="q2", quote_verified=True, sync=False)
    sync_counters(st)
    return st


def _search_bytes(st: Store) -> bytes:
    return (st.root / "data" / "search_requests.json").read_bytes()


# ============================================================ 1/2. CLI 默认关 / 显式开

def test_default_analyze_gaps_writes_no_search_requests(tmp_path, capsys) -> None:
    """负控：不传 --submit-requests ⇒ 默认关，search_requests 逐字节不变。"""
    st = _gap_store(tmp_path / "ws")
    before = _search_bytes(st)
    rc = cli.main(["--root", str(st.root), "analyze", "--kind", "gaps"])
    out = capsys.readouterr()
    assert rc == 0, out.err
    assert _search_bytes(st) == before, "默认路径改了 search_requests（默认必须仍 False）"
    assert st.rows("search_requests") == [], st.rows("search_requests")
    assert "开关：**关闭（默认）**" in out.out, out.out[-1500:]
    rows = st.rows("analysis_reports")
    assert rows and rows[-1]["kind"] == "gaps", rows
    assert (rows[-1].get("payload") or {}).get("submitted_request_ids") == [], rows[-1]


def test_explicit_submit_requests_lands_search_requests(tmp_path, capsys) -> None:
    """正控：显式 --submit-requests ⇒ 落 search_requests（agent-C），报告写开启。"""
    st = _gap_store(tmp_path / "ws")
    before = _search_bytes(st)
    rc = cli.main(["--root", str(st.root), "analyze", "--kind", "gaps", "--submit-requests"])
    out = capsys.readouterr()
    assert rc == 0, out.err
    assert _search_bytes(st) != before, "带了 --submit-requests 却一条请求都没写"
    reqs = st.rows("search_requests")
    assert reqs, "search_requests 空"
    assert all(str(r.get("submitted_by") or "") == "agent-C" for r in reqs), reqs
    assert "开关：**开启**" in out.out, out.out[-1500:]
    rows = st.rows("analysis_reports")
    assert rows and rows[-1]["kind"] == "gaps", rows
    payload = rows[-1].get("payload") or {}
    assert payload.get("request_submission", {}).get("enabled") is True, payload


def test_submit_requests_flag_is_refused_where_it_cannot_apply(tmp_path, capsys) -> None:
    """反真空（不静默忽略）：hottest / --text 带这个 flag ⇒ exit 2 + 点名适用面。"""
    st = _gap_store(tmp_path / "ws")
    before = _search_bytes(st)
    for argv in (
        ["--root", str(st.root), "analyze", "--kind", "hottest", "--submit-requests"],
        ["--root", str(st.root), "analyze", "--text", "完善关系图", "--submit-requests"],
    ):
        rc = cli.main(argv)
        out = capsys.readouterr()
        assert rc == 2, (argv, rc, out)
        assert "--kind gaps" in out.err and "--submit-requests" in out.err, out.err
        assert _search_bytes(st) == before, f"{argv} 被拒却动了 search_requests"
        assert st.rows("analysis_reports") == [], f"{argv} 被拒却写了报告"


# ============================================================ 3. 边界不变

def test_c_tool_face_and_graph_gaps_do_not_expose_the_switch(tmp_path) -> None:
    """C 的工具面仍没有 gaps；`graph.gaps` 不暴露 submit_requests；默认调用零写。"""
    st = _gap_store(tmp_path / "ws")
    reg = build_registry(store=st, workspace_root=tmp_path / "ws").registry
    names = {s.name for s in reg.for_role("C")}
    assert "gaps" not in names and "graph.gaps" not in names, sorted(names & {"gaps", "graph.gaps"})
    tool_reg = ToolRegistry(name="decision3")
    AgentC(st).register_tools(tool_reg)
    gaps_spec = tool_reg.get("graph.gaps")
    assert gaps_spec is not None, "register_tools 不再注册 graph.gaps"
    props = ((gaps_spec.params or {}).get("properties") or {})
    assert "submit_requests" not in props, props
    # 默认调用（不传开关）不写 search_requests；handle 的 gaps 分派同理。
    before = _search_bytes(st)
    assert AgentC(st).gaps().payload.get("request_submission", {}).get("enabled") is False
    assert _search_bytes(st) == before
    assert AgentC(st).handle("完善关系图，找结构洞").kind == "gaps"
    assert _search_bytes(st) == before


# ============================================================ 4. 提示词（正控 + 反真空）

_C_REQUIRED = (
    "调用方显式开 `gaps` 的 `submit_requests=true`",
    "你被自由派活时工具面上没有 `gaps`",
    "CLI/编排层",
)
_C_BANNED = ("让这次派你的人开",)
_M_REQUIRED = (
    "C 的 `gaps(submit_requests=true)` 需调用方在 CLI/编排层显式开才落",
    "模型派活开不了",
)
_M_BANNED = ("C 的缺口、D 的关系缺口都会用",)
_D_REQUIRED = (
    "C 的 `gaps(submit_requests)` 开关不由你点",
    "走你自己的 `submit_gaps`",
)


def _c_problems(text: str) -> list[str]:
    out = [f"C 还教做不到的事：{x}" for x in _C_BANNED if x in text]
    out += [f"C 缺真话：{x}" for x in _C_REQUIRED if x not in text]
    return out


def _m_problems(text: str) -> list[str]:
    out = [f"M 还把 C.gaps 当自动生产者：{x}" for x in _M_BANNED if x in text]
    out += [f"M 缺约束：{x}" for x in _M_REQUIRED if x not in text]
    return out


def _d_problems(text: str) -> list[str]:
    return [f"D 缺闭环口径：{x}" for x in _D_REQUIRED if x not in text]


def test_prompts_stop_claiming_a_model_can_flip_the_switch() -> None:
    """正控 + 反真空：C/M/D 的渲染面按决策改真话；回灌旧句 / 删新句必红。"""
    reg = build_registry().registry
    text = {r: AP.system_prompt(r, registry=reg, task="核一遍缺口", workspace_root="D:/x")
            for r in ("C", "M", "D")}
    problems = _c_problems(text["C"]) + _m_problems(text["M"]) + _d_problems(text["D"])
    assert problems == [], "提示词还没改真话：\n  - " + "\n  - ".join(problems)
    # 反真空：回灌旧句 / 删新句 ⇒ 同一检查必须点名。
    assert _c_problems(text["C"] + " 让这次派你的人开。"), "回灌 C 旧句仍绿"
    assert _c_problems(text["C"].replace("你被自由派活时工具面上没有 `gaps`", "让派你的人开")), \
        "删 C 新句仍绿"
    assert _m_problems(text["M"] + " C 的缺口、D 的关系缺口都会用 submit_search_request。"), \
        "回灌 M 旧句仍绿"
    assert _m_problems(text["M"].replace("模型派活开不了", "可以派")), "删 M 新句仍绿"
    assert _d_problems(text["D"].replace("走你自己的 `submit_gaps`", "另说")), "删 D 新句仍绿"
