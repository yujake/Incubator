# -*- coding: utf-8 -*-
"""R8：C 真的被派，且证明链报告真的落进 `analysis_reports`。

现场（`temp/forensic-deps/REPORT.md` Q7）：`analysis_reports` 0 行、`tasks` 734 行里
`role=C` 0 行、8359 条事件里 C 0 条、163 条派活里 C 0 条。缺的不是"C 做不出来"，
是「没有人派」：整趟没有任何一个角色被要求把「引理 → 主定理」的链读一遍并落报告。

这一组钉两件事：

- d（教法）：M 的成文/收工任务里逐字有「证明链要 C 核一遍」，并写明读数
  （`analysis_reports` 里没有 `proof_chain` / `proof_path` 那一行 = 没派）。反真空：
  把这一条从 `SPEC.policy` 里删掉 ⇒ 判据红。
- e（真跑）：最小工作区真跑 M→D→C —— `tasks` 里有 C（`called_by=D`）、
  `analysis_reports` 里有 `kind=proof_chain` 那一行。反真空：把 `D→C` 那条边摘掉 ⇒
  召唤被 `forbidden_edge` 拒、C 的任务与报告都不出现 ⇒ 红。
"""
from __future__ import annotations

import dataclasses
import json
import pathlib

import pytest

from agentflow import agent_prompts as AP
from agentflow import capabilities as CAP
from agentflow import papermapping as PM
from agentflow.agent_loop import LlmBackend, run_role
from agentflow.conductor import Conductor, LocalBackend
from agentflow.llmseam import LlmSeam
from agentflow.specs import m as MSPEC
from agentflow.store import Store
from agentflow.tools import build_registry

#: 这一组要的逐字锚点（模型面上的那一句；R6：一般化的习惯，不带任务名）。
ANCHOR = "证明链要 C 核一遍"

#: 读数里的报告名（与 `papermapping.PROOF_CHAIN_REPORT_KINDS` 同源：2026-12-01
#: S7 起只有 `proof_chain` 一档 —— `proof_path` 没有写者，读侧不再认它）。
CHAIN_KINDS = tuple(PM.PROOF_CHAIN_REPORT_KINDS)


# ============================================================ d 教法里的逐字锚点


def _m_policy_items() -> tuple[str, ...]:
    """M 的 policy 正文（每次现读 `SPEC.brief.policy`；反真空要能把它换掉）。"""
    return tuple(str(x) for x in (MSPEC.SPEC.brief.policy or ()))


def _assert_the_writing_task_names_the_c_check() -> None:
    """判据本体：M 的政策里必须有一条逐字写着「证明链要 C 核一遍」并带读数。"""
    items = _m_policy_items()
    hits = [x for x in items if ANCHOR in x]
    assert len(hits) == 1, (
        f"M 的 policy 里写着「{ANCHOR}」的条目应当恰好 1 条，实际 {len(hits)} 条")
    text = hits[0]
    for needle in ("analysis.register_report", "proof_chain", "analysis_reports"):
        assert needle in text, (
            f"「{ANCHOR}」那一条里没有 {needle!r} —— 教了动作却没给读数/落点：{text}")


def test_d_m_s_writing_task_says_the_proof_chain_must_be_checked_by_c() -> None:
    """d：M 的成文/收工任务里逐字有「证明链要 C 核一遍」（不是只有 G 的教法有）。"""
    _assert_the_writing_task_names_the_c_check()
    prompt = AP.system_prompt("M", registry=build_registry().registry,
                              task="把研究整理成论文", workspace_root="D:/x")
    assert ANCHOR in prompt, (
        "这一句没有进 M 的渲染面 —— 写在 policy 里不等于模型看得到")
    assert "analysis.register_report" in prompt and "proof_chain" in prompt


def test_d_negative_control_deleting_that_policy_item_turns_it_red(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """d 的反真空：把那一句从 `SPEC.policy` 删掉 ⇒ 同一份判据必须红；放回 ⇒ 又绿。"""
    live = MSPEC.SPEC
    trimmed = dataclasses.replace(
        live, brief=dataclasses.replace(
            live.brief,
            policy=tuple(x for x in (live.brief.policy or ()) if ANCHOR not in x)))
    monkeypatch.setattr(MSPEC, "SPEC", trimmed, raising=True)
    with pytest.raises(AssertionError) as exc:
        _assert_the_writing_task_names_the_c_check()
    assert ANCHOR in str(exc.value), str(exc.value)
    monkeypatch.setattr(MSPEC, "SPEC", live, raising=True)
    _assert_the_writing_task_names_the_c_check()


# ============================================================ e 最小工作区真跑 M→D→C


class _Scripted:
    """照剧本回答的替身模型（与 `test_d_summons_c_and_c_reports_back.py` 同款）。"""

    spec = type("Spec", (), {"model": "scripted", "api_key": "fake"})()

    def __init__(self, replies: list) -> None:
        self.replies = list(replies)
        self.prompts: list[str] = []

    def complete(self, prompt: str, *, scope: str = "", system: str | None = None, **kw):
        self.prompts.append(prompt)
        reply = self.replies[min(len(self.prompts) - 1, len(self.replies) - 1)]
        text = reply(prompt) if callable(reply) else str(reply)
        return type("Reply", (), {"ok": True, "text": text, "tokens_in": 10,
                                  "tokens_out": 10, "error_detail": "",
                                  "error_kind": ""})()


CHAIN_SUMMARY = "L1→L3→主定理 3 跳、无循环；承重的是 L3"
CHAIN_MARKDOWN = ("# 证明链\n\n- L1 → L3（L3 的证明第 2 步）\n"
                  "- L3 → 主定理（主定理的证明第 1 步）\n- 没有循环依赖\n")


def _c_report(_prompt: str) -> str:
    return json.dumps({"tool": "analysis.register_report",
                       "args": {"kind": "proof_chain", "summary": CHAIN_SUMMARY,
                                "markdown": CHAIN_MARKDOWN},
                       "why": "派我的人要的是证明链的读数"}, ensure_ascii=False)


def _notify_final(text: str) -> str:
    return json.dumps({"final": text, "evidence": [],
                       "notify": {"to": "M", "summary": f"收工：{text}",
                                  "body": "## 结论\n见 final。\n## 依据\n（见这一趟的步骤）\n"}},
                      ensure_ascii=False)


SCRIPTS: dict[str, list] = {
    "M": [
        json.dumps({"summon": {"role": "D", "task": "把研究底稿交上来，证明链要能追",
                               "params": {}, "why": "先要研究底稿"},
                    "why": "派 D"}, ensure_ascii=False),
        _notify_final("已让 D 交底稿"),
    ],
    "D": [
        json.dumps({"summon": {
            "role": "C",
            "task": ("把 L1→主定理的证明链核一遍：断在哪、哪一条承重、有没有循环依赖；"
                     "用 proof_chain 读链，并用 analysis.register_report 登记"
                     " kind=proof_chain 的报告"),
            "params": {}, "why": "成文前要 C 的链读数"}, "why": "派 C"},
            ensure_ascii=False),
        _notify_final("已拿到 C 的证明链报告"),
    ],
    "C": [_c_report, json.dumps({"final": "证明链报告已登记", "evidence": []},
                                 ensure_ascii=False)],
}

LOOPS: dict[tuple[str, str], dict] = {("M", ""): {}, ("D", ""): {}, ("C", ""): {}}


def _world(root: pathlib.Path):
    """最小真接线：store + 三个角色各跑真循环 + 真工具面。"""
    st = Store(root)
    st.init()
    gateways = {role: _Scripted(replies) for role, replies in SCRIPTS.items()}
    backend = LlmBackend(
        inner=LocalBackend({}), loops=LOOPS, session_root=st.root,
        seam_factory=lambda role: LlmSeam(role=role, session_root=st.root,
                                          gateway=gateways[role],
                                          price=(0.0, 0.0), sid="t"),
        max_steps=6, store=st, sid="t")
    cond = Conductor(st, policy=None, backend=backend)
    backend.conductor = cond
    built = build_registry(store=st, conductor=cond, workspace_root=str(st.root))
    backend.registry = built.registry
    return st, cond, built.registry, gateways


def _run_m(st, cond, registry, gateways) -> object:
    return run_role("M", "把研究整理成论文并收工", store=st, registry=registry,
                    conductor=cond,
                    seam=LlmSeam(role="M", session_root=st.root, gateway=gateways["M"],
                                 price=(0.0, 0.0), sid="t"),
                    workspace_root=str(st.root), sid="t", from_env=False, max_steps=6)


def _assert_c_was_dispatched_and_reported(root: pathlib.Path) -> None:
    """判据本体：`tasks` 里有 C（父是 D）、`analysis_reports` 里有证明链报告。"""
    st = Store(root)
    tasks = [dict(r) for r in st.rows("tasks")]
    c_rows = [r for r in tasks if str(r.get("role") or "") == "C"]
    assert len(c_rows) == 1, (
        f"这一趟该恰好一行 C 任务，读到 {[(r.get('task_id'), r.get('role'), r.get('called_by')) for r in tasks]}")
    assert str(c_rows[0].get("called_by") or "") == "D", c_rows[0]
    assert str(c_rows[0].get("status") or "") not in ("", "pending"), c_rows[0]
    reading = PM.proof_chain_report_reading(root)
    assert reading["checked"] is True, reading
    assert reading["state"] == "present" and reading["proof_chain"] >= 1, (
        f"`analysis_reports` 里没有证明链报告 ⇒ C 没被派（或派了没产出）：{reading}；"
        f"实际行：{[dict(r) for r in st.rows('analysis_reports')]}")
    assert reading["report_ids"], reading
    row = next((r for r in st.rows("analysis_reports")
                if str(r.get("report_id") or "") == reading["report_ids"][0]), {})
    assert str(row.get("kind") or "") in CHAIN_KINDS, row
    assert str(row.get("summary") or "") == CHAIN_SUMMARY, row


def test_e_a_real_m_d_c_run_dispatches_c_and_lands_a_proof_chain_report(
        tmp_path: pathlib.Path) -> None:
    """e：最小工作区真跑 M→D→C ⇒ C 有任务、`analysis_reports` 有证明链那一行。"""
    st, cond, registry, gateways = _world(tmp_path / "ws")
    run = _run_m(st, cond, registry, gateways)
    assert run.stop_reason == "final", run.to_dict()
    _assert_c_was_dispatched_and_reported(st.root)
    # C 的报告是它在自己的循环里登记的（不是父代填的）：C 的第二步提示词里读得到自己那一步的落点
    assert any("proof_chain" in p for p in gateways["C"].prompts), gateways["C"].prompts[-1:]


def test_e_negative_control_without_the_d_to_c_edge_nothing_is_dispatched(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """e 的反真空：把 `D→C` 那条边摘掉 ⇒ 召唤被拒、C 0 行、报告 0 行（同一份判据红）。

    改的是「边表读口」（`capabilities.edges_for`，`policy.check_edge` 的唯一来源），
    不是测试夹具的剧本：剧本照旧派 C，拒信由框架发出。
    """
    real_edges_for = CAP.edges_for

    def _without_d_to_c(role: str, *, registry=None):
        got = set(real_edges_for(role, registry=registry))
        if str(role) == "D":
            got.discard("C")
        return frozenset(got)

    monkeypatch.setattr(CAP, "edges_for", _without_d_to_c, raising=True)
    st, cond, registry, gateways = _world(tmp_path / "ws2")
    run = _run_m(st, cond, registry, gateways)
    # 派活被拒是合法终局；关键是 C 没有被派、也没有报告
    assert run.stop_reason in ("final", "escalated", "final_refused"), run.to_dict()
    with pytest.raises(AssertionError) as exc:
        _assert_c_was_dispatched_and_reported(st.root)
    assert "C 任务" in str(exc.value) or "证明链报告" in str(exc.value), str(exc.value)
    assert not [r for r in st.rows("analysis_reports")], st.rows("analysis_reports")
