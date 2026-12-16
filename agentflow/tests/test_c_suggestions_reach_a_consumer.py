# -*- coding: utf-8 -*-
"""决策 2：C 报告的 `payload.suggestions` 只读可见 + 由 M/D 判断立项；不塞进 `D.ingest`。

## 现场（2026-12-16 审计 6）

C 的提示词/手册教「把 suggestions 结构化放报告 payload，G/D 能直接拿去立项」，但
`agent_d/core.py::_candidates_from` 没有 suggestions 分支、G/D 提示词也没人读它；真跑
`D.ingest` 只带 `payload.suggestions` 的 C 报告 ⇒ 0 候选。取证样本：1844 条 C 报告里
229 条带 `payload.suggestions`（226 `proof_chain` / 3 `gaps`；去重 7 条真实建议），
0 条 `research_questions` 提到它们。

## 定案

- 只读可见：`papermapping.proof_chain_report_reading` 顺手把 `proof_chain` 报告的
  suggestions 读成摘要 → `conductor.state.proof_chain_report.suggestions`（M 是真实派 C
  的一方，且它没有表/文件工具，只能从 state 看）；M policy 非空时不得静默收工、把报告号
  交 D。只读、零新写、零新门。
- 判断立项：D 的 policy/手册教它读 `payload.suggestions`，采纳则 `D.propose_question`
  或把方向交给 F（计划由 F `create_plan` 立）；不采纳写理由。`D.ingest` 仍只吃结构化
  候选——不把 suggestions 自动变成研究问题（没有 concept/relation 代号，硬塞会撞
  `_content_key`、`probe_c` 无料可查；「立项」是 F.create_plan/propose_question 不是 ingest）。
- G 退出承诺：C 手册/注释去掉「G / D 能直接拿去立项」，G 加守卫「suggestions 是未登记
  提议，不是台账行/证据，不许写进正文」。

## 判据（正控 + 反真空）

A. 读口三态：有建议 / 无建议 / payload 读不成（非对象或 suggestions 非列表）分开。
B. `conductor.state` 真的把 suggestions 带给 M（不是只藏在 papermapping 里）。
C. 零行为变化：带 suggestions 的 C 报告喂 `D.ingest` ⇒ `research_questions` 不增、返回空；
   `last_ingest` / `ingest_detailed` 有只读 suggestions；`skipped` 不再说「没有可识别」而
   把建议藏掉；反真空：suggestions 去掉 ⇒ 读数为空。
D. 提示词：C 不再有旧承诺、D 有读法、M 有「非空不静默/交 D」、G 有守卫；逐句回灌旧句 /
   删掉新句 ⇒ 同一检查必红。
"""
from __future__ import annotations

import json
import pathlib

from agentflow import agent_prompts as AP
from agentflow import papermapping as PM
from agentflow import schema as S
from agentflow.agent_d import AgentD
from agentflow.conductor import Conductor, LocalBackend
from agentflow.store import Store
from agentflow.tools import build_registry

_SUGGESTIONS = [
    {"kind": "detour", "proposed_statement": "在册一条更短的桥引理",
     "replaces": "000022 那一段", "readings": "绕行 3 步", "why": "补了之后短两步"},
    {"kind": "too_hard", "proposed_statement": "把主定理拆成两条脚手架命题",
     "replaces": "主定理第 3 步", "readings": ["非平凡度 T3", {"缺": "引理"}], "why": "先签小命题"},
]


def _write_reports(root: pathlib.Path, rows: list[dict]) -> Store:
    st = Store(root)
    st.init()
    (root / "data" / "analysis_reports.json").write_text(
        json.dumps({"schema_version": S.SCHEMA_VERSION, "rows": rows}, ensure_ascii=False),
        encoding="utf-8")
    return st


def _report_row(*, report_id: str = "000003", payload: dict | None = None) -> dict:
    return {
        "report_id": report_id, "kind": "proof_chain", "summary": "证明链核过",
        "request": "核证明链", "params": {}, "payload": payload or {},
        "markdown_path": "manuscripts/C/c-analysis-000003.md", "created_at": "",
        "created_by": "agent-C",
    }


# ============================================================ A. 读口三态

def test_reading_extracts_suggestions_and_distinguishes_none_from_not_checked(
        tmp_path: pathlib.Path) -> None:
    """正控：带两条 suggestions 的 proof_chain 报告 ⇒ 摘要读出、checked=True。"""
    _write_reports(tmp_path / "ws", [
        _report_row(payload={"suggestions": _SUGGESTIONS}),
        _report_row(report_id="000004", payload={"order": ["000001"]}),
    ])
    got = PM.proof_chain_report_reading(tmp_path / "ws")
    assert got["state"] == "present" and got["proof_chain"] == 2, got
    assert got["suggestions_checked"] is True, got
    assert got["suggestions_note"] == "", got
    assert [x["kind"] for x in got["suggestions"]] == ["detour", "too_hard"], got
    assert got["suggestions"][0]["report_id"] == "000003"
    assert "更短的桥引理" in got["suggestions"][0]["proposed_statement"]
    assert "000022" in got["suggestions"][0]["replaces"]
    assert "短两步" in got["suggestions"][0]["why"]
    # readings 形状各异（串/列表）不进 state 摘要，原文回报告读。
    assert "readings" not in got["suggestions"][0]
    # 反真空：没有 suggestions 的报告不编读数。
    _write_reports(tmp_path / "ws2", [_report_row(payload={"order": []})])
    none = PM.proof_chain_report_reading(tmp_path / "ws2")
    assert none["suggestions"] == [] and none["suggestions_checked"] is True, none


def test_reading_marks_bad_payload_as_not_checked_not_as_no_suggestions(
        tmp_path: pathlib.Path) -> None:
    """三态：payload 非对象 / suggestions 非列表 / 有一条非对象 ⇒ checked=False + note。"""
    _write_reports(tmp_path / "ws1", [_report_row(payload={"suggestions": "不是列表"})])
    one = PM.proof_chain_report_reading(tmp_path / "ws1")
    assert one["suggestions_checked"] is False and one["suggestions"] == [], one
    assert "没读成" in one["suggestions_note"] or "不是列表" in one["suggestions_note"], one

    _write_reports(tmp_path / "ws2", [_report_row(payload={"suggestions": ["不是对象"]})])
    two = PM.proof_chain_report_reading(tmp_path / "ws2")
    assert two["suggestions_checked"] is False, two
    assert two["suggestions"] == [] and two["suggestions_note"], two


# ============================================================ B. 进 M 的 state

def test_conductor_state_carries_suggestions_to_m(tmp_path: pathlib.Path) -> None:
    """正控：真调 `conductor.state`（M 的唯一读数面）⇒ proof_chain_report.suggestions 有值。"""
    root = tmp_path / "ws"
    st = _write_reports(root, [_report_row(payload={"suggestions": _SUGGESTIONS})])
    cond = Conductor(st, policy=None, backend=LocalBackend({}))
    reg = build_registry(store=st, conductor=cond, workspace_root=str(root)).registry
    res = reg.call("conductor.state", {}, role="M")
    assert res.ok, res
    got = dict((res.data or {}).get("proof_chain_report") or {})
    assert got.get("checked") is True and got.get("state") == "present", got
    assert len(got.get("suggestions") or []) == 2, got
    assert got["suggestions"][0]["report_id"] == "000003", got
    # 反真空：没有 suggestions 的工作区 state 里是空列表 + checked。
    _write_reports(tmp_path / "ws2", [_report_row(payload={})])
    st2 = Store(tmp_path / "ws2")
    cond2 = Conductor(st2, policy=None, backend=LocalBackend({}))
    reg2 = build_registry(store=st2, conductor=cond2, workspace_root=str(tmp_path / "ws2")).registry
    res2 = reg2.call("conductor.state", {}, role="M")
    got2 = dict((res2.data or {}).get("proof_chain_report") or {})
    assert got2.get("suggestions") == [] and got2.get("suggestions_checked") is True, got2


# ============================================================ C. D.ingest 零行为变化

def test_ingest_does_not_create_questions_from_suggestions_but_reads_them(
        tmp_path: pathlib.Path) -> None:
    """零行为变化：suggestions 不进 `_candidates_from`；只读读数进 last_ingest/ingest_detailed。"""
    st = Store(tmp_path / "ws")
    st.init()
    d = AgentD(st)
    report = _report_row(payload={"suggestions": _SUGGESTIONS})
    created = d.ingest(report)
    assert created == [], created
    assert st.rows("research_questions") == [], st.rows("research_questions")
    info = dict(d.last_ingest)
    assert len(info.get("suggestions") or []) == 2, info
    assert info.get("suggestions_checked") is True, info
    assert any("suggestions" in str(x) for x in info.get("skipped") or []), info["skipped"]
    assert any("提议" in str(x) for x in info.get("skipped") or []), info["skipped"]
    detailed = d.ingest_detailed(report)
    assert detailed["created"] == [], detailed
    assert len(detailed.get("suggestions") or []) == 2, detailed
    assert detailed.get("suggestions_checked") is True, detailed
    # 反真空：同一报告把 suggestions 拿掉 ⇒ 只读读数为空，仍不建题。
    bare = _report_row(report_id="000009", payload={"entries": []})
    d2 = AgentD(st)
    assert d2.ingest(bare) == []
    info2 = dict(d2.last_ingest)
    assert info2.get("suggestions") == [] and info2.get("suggestions_checked") is True, info2
    assert not any("提议" in str(x) for x in info2.get("skipped") or []), info2["skipped"]


# ============================================================ D. 提示词（正控 + 反真空）

_C_REQUIRED = (
    "D 读报告 payload",
    "M 的 `conductor.state`",
    "submit_requests=true",
    "你被自由派活时工具面上没有 `gaps`",
)
_C_BANNED = ("让这次派你的人开", "G / D 能直接拿去立项")
_D_REQUIRED = ("payload 里的 `suggestions`", "D.propose_question", "submit_gaps",
               "gaps(submit_requests)")
_G_REQUIRED = ("未登记提议", "不许", "写进正文")
_M_REQUIRED = ("`suggestions` 非空", "报告号交 D", "suggestions_checked=false",
               "gaps(submit_requests=true)", "模型派活开不了")


def _c_problems(text: str) -> list[str]:
    out = [f"C 还留着旧承诺：{x}" for x in _C_BANNED if x in text]
    out += [f"C 缺真话：{x}" for x in _C_REQUIRED if x not in text]
    return out


def _d_problems(text: str) -> list[str]:
    return [f"D 缺读法/闭环：{x}" for x in _D_REQUIRED if x not in text]


def _g_problems(text: str) -> list[str]:
    return [f"G 缺守卫：{x}" for x in _G_REQUIRED if x not in text]


def _m_problems(text: str) -> list[str]:
    out = [f"M 缺 suggestions 处理：{x}" for x in _M_REQUIRED if x not in text]
    if "C 的缺口、D 的关系缺口都会用" in text:
        out.append("M 的请求闭环段仍把 C 的 gaps 当自动生产者")
    return out


def test_prompts_say_the_truth_about_suggestions_and_turn_red_when_old_claims_return() -> None:
    """正控 + 反真空：四个角色的渲染面都按决策改真话；回灌旧句/删新句必红。"""
    reg = build_registry().registry
    text = {r: AP.system_prompt(r, registry=reg, task="核证明链", workspace_root="D:/x")
            for r in ("C", "D", "G", "M")}
    problems = (_c_problems(text["C"]) + _d_problems(text["D"])
                + _g_problems(text["G"]) + _m_problems(text["M"]))
    assert problems == [], "提示词还没改真话：\n  - " + "\n  - ".join(problems)

    # 反真空①：回灌旧承诺 / 删掉新句 ⇒ 同一检查必须点名。
    assert _c_problems(text["C"] + " 让这次派你的人开。"), "回灌 C 旧句仍绿"
    assert _c_problems(text["C"].replace("D 读报告 payload", "D 看着办")), "删 C 新句仍绿"
    assert _c_problems(text["C"] + " G / D 能直接拿去立项。"), "回灌 G/D 承诺仍绿"
    assert _d_problems(text["D"].replace("payload 里的 `suggestions`", "另说")), "删 D 读法仍绿"
    assert _g_problems(text["G"].replace("未登记提议", "建议")), "删 G 守卫仍绿"
    assert _m_problems(text["M"].replace("报告号交 D", "放着")), "删 M 交 D 仍绿"
    assert _m_problems(text["M"] + " C 的缺口、D 的关系缺口都会用 submit_search_request。"), \
        "回灌 M 的 C.gaps 自动生产者仍绿"
