# -*- coding: utf-8 -*-
"""判据：A/B 请求终结后，F 的子目标恢复可推进且绝不重发第二条请求（DECISIONS 4）。

## 这一条钉什么

- 旧实现 `pickable` 永久过滤 `in_flight`，`status` 却把已终结请求标成「已过期、
  再派一次 step 就推进」⇒ 决定性的死锁；只清 `in_flight` 又会重发第二条 `r-`/`p-`
  （`_deploy_a`/`_deploy_b` 无条件取号写入）。
- 现在：`step` 放行「`in_flight` + `status=in_progress` + 等待模板 + 请求 ended/unknown」
  的子目标；`_deploy_a`/`_deploy_b` 先查 `evidence_ids` 里的既有请求号：pending/unknown
  只回不重发，ended 转 `_reason_self` 消费回报（回报正文进 evidence digest）；
  B 的 `reprocess_requests` 进 digest/可引面，归约出的 B 新子目标继承 `relation_ids`。
  旧「等 A/B…」在恢复后由 `blocked_reason=""` 清掉。

## 反真空

- 把 `awaiting.resumable` 打桩成恒 False ⇒ 已终结请求的 step 回到 `sid is None`；
- 把 `awaiting.existing_request_round` 打桩成恒 None ⇒ 恢复轮造出第二条 `r-` 请求。
"""
from __future__ import annotations

import json
import pathlib

import pytest

from agentflow.agent_f import AgentF
from agentflow.agent_f import awaiting as AW
from agentflow.store import Store

_IDENT = {"task_id": "t-900001", "role": "F", "actor": "agent-F", "instance": "F1",
          "attributed": True, "instance_code": "t-900001", "instance_checked": True}


class FakeLLM:
    """最小模型缝：`complete(prompt) -> str`（`judge.judge_json` 的调用约定）。"""

    def __init__(self, *replies: str) -> None:
        self.replies = list(replies)
        self.prompts: list[str] = []

    def complete(self, prompt: str) -> str:
        self.prompts.append(prompt)
        if not self.replies:
            raise AssertionError("模型被调用的次数比剧本多")
        return self.replies.pop(0)


def _round(**fields) -> str:
    base = {"strategy": "小情形搜索找模式", "why_strategy": "先看小情形有没有模式"}
    base.update(fields)
    return json.dumps(base, ensure_ascii=False)


def _reduction(reason: str = "A 的回报落地后拆成一条新的检索") -> str:
    return _round(product="reduction", reason=reason,
                  new_subgoals=[{"goal": "检索新方向 X 是否已有文献",
                                 "testable": "能一句话判定 X 是否出现在在册文献里"}])


def _agent(tmp_path: pathlib.Path, llm=None) -> tuple[Store, AgentF]:
    root = tmp_path / "ws"
    root.mkdir(parents=True, exist_ok=True)
    st = Store(root)
    st.init()
    f = AgentF(st, config={"workspace_root": root}, llm=llm,
               actor="agent-F", identity=dict(_IDENT))
    return st, f


def _plan(f: AgentF, *, owner: str, key: str = "PK-RESUME", extra: dict | None = None) -> str:
    sg = {"sid": "s1", "text": "检索难题的已知结果", "owner": owner,
          "testable": "能一句话判定这条子目标是否成立"}
    sg.update(extra or {})
    return str(f.create_plan("难题：检索或重抽取后继续", key, subgoals=[sg])["plan_id"])


def _finish_search(st: Store, *, request_id: str, outcome: str = "ok",
                   result_lit_ids: list[str] | None = None,
                   last_error: str | None = None) -> None:
    with st.tx("search_requests", actor="A", note="fixture:finish") as tx:
        row = tx.find("search_requests", request_id=request_id)
        row["done"] = True
        row["outcome"] = outcome
        row["result_lit_ids"] = list(result_lit_ids if result_lit_ids is not None
                                     else (["0000"] if outcome == "ok" else []))
        row["last_error"] = last_error
        tx.upsert("search_requests", row, note="fixture:finish")


def _finish_reprocess(st: Store, *, reprocess_id: str) -> None:
    with st.tx("reprocess_requests", actor="B", note="fixture:finish") as tx:
        row = tx.find("reprocess_requests", reprocess_id=reprocess_id)
        row["status"] = "done"
        row["result"] = "found"
        row["result_note"] = "补到了原文语境"
        row["touched_relation_ids"] = ["0000"]
        tx.upsert("reprocess_requests", row, note="fixture:finish")


def _subgoal(st: Store, sid: str = "s1") -> dict:
    row = st.rows("attack_plans")[0]
    return next(dict(s) for s in row["subgoals"] if str(s.get("sid")) == sid)


def _requests_for(st: Store, table: str, note_key: str, sid: str) -> list[dict]:
    return [r for r in st.rows(table) if f"子目标 {sid}" in str(r.get(note_key) or "")]


# ============================================================ A：正控 + 幂等 + 状态清


def test_a_finished_search_resumes_the_subgoal_without_resubmitting(
        tmp_path: pathlib.Path) -> None:
    """A 的检索终结（ok）⇒ 下一次 step 消费回报、不空转、不造第二条 r-。"""
    llm = FakeLLM(_reduction())
    st, f = _agent(tmp_path, llm)
    pid = _plan(f, owner="A", extra={"topic": "spectrum of K(m)"})
    first = f.step(pid)
    assert first["action"] == "submit_search_request" and first["sid"] == "s1", first
    reqs = st.rows("search_requests")
    assert len(reqs) == 1
    rid = str(reqs[0]["request_id"])
    _finish_search(st, request_id=rid, outcome="ok")

    before = f.status(pid)
    assert [x["sid"] for x in before["stale_blocked"]] == ["s1"], before["stale_blocked"]

    second = f.step(pid)
    assert second["sid"] == "s1", second
    assert second["action"] == "reduction", second
    assert len(st.rows("search_requests")) == 1, "恢复轮重发了第二条 r- 请求"
    assert len(_requests_for(st, "search_requests", "submit_note", "s1")) == 1

    s1 = _subgoal(st)
    assert s1["status"] == "in_progress" and s1["in_flight"] is False, s1
    assert s1["blocked_reason"] == "", "旧的「等 A…」没清掉"
    assert s1["evidence_ids"] == [rid], s1["evidence_ids"]
    s2 = _subgoal(st, "s2")
    assert s2["owner"] == "A" and s2["status"] == "todo", s2
    history = st.rows("attack_plans")[0]["history"]
    assert "已终结" in str(history[-1]["detail"]), history[-1]
    assert rid in list(history[-1].get("evidence") or []), history[-1]
    assert f.status(pid)["stale_blocked"] == [], "恢复后还挂着陈话卡点"
    assert rid in llm.prompts[0] and "outcome=ok" in llm.prompts[0], llm.prompts[0]


def test_a_failed_search_is_still_ended_and_resumes(tmp_path: pathlib.Path) -> None:
    """失败档（search_failed）也算终结：否则失败请求会把子目标永久封死。"""
    llm = FakeLLM(_reduction("检索失败后换一条路"))
    st, f = _agent(tmp_path, llm)
    pid = _plan(f, owner="A", key="PK-FAIL")
    f.step(pid)
    rid = str(st.rows("search_requests")[0]["request_id"])
    _finish_search(st, request_id=rid, outcome="search_failed",
                   last_error="下载不到：源全部冷却")

    out = f.step(pid)
    assert out["action"] == "reduction" and out["sid"] == "s1", out
    assert len(st.rows("search_requests")) == 1
    assert "last_error=" in llm.prompts[0] and "search_failed" in llm.prompts[0]
    s1 = _subgoal(st)
    assert s1["in_flight"] is False and s1["blocked_reason"] == "", s1


def test_a_pending_search_is_not_selected_and_the_guard_refuses_resubmit(
        tmp_path: pathlib.Path) -> None:
    """在途请求：正常不被选；即使把 in_flight 手改掉，`_deploy_a` 也只回不重发。"""
    llm = FakeLLM()  # 这一条不该花模型调用
    st, f = _agent(tmp_path, llm)
    pid = _plan(f, owner="A", key="PK-PENDING")
    f.step(pid)
    rid = str(st.rows("search_requests")[0]["request_id"])

    idle = f.step(pid)
    assert idle["sid"] is None and idle["action"] == "stop", idle
    assert len(st.rows("search_requests")) == 1 and llm.prompts == []

    # 手改 in_flight 让 step 选上它：幂等闸仍不产生第二条，且把 in_flight 放回去。
    row = st.rows("attack_plans")[0]
    sgs = [dict(s) for s in row["subgoals"]]
    sgs[0]["in_flight"] = False
    row["subgoals"] = sgs
    with st.tx("attack_plans", actor="agent-F", note="fixture:clear-in-flight") as tx:
        tx.upsert("attack_plans", row, note="fixture")
    forced = f.step(pid)
    assert forced["sid"] == "s1" and forced["action"] == "no_change", forced
    assert len(st.rows("search_requests")) == 1, "在途请求被重发了"
    s1 = _subgoal(st)
    assert s1["in_flight"] is True and rid in str(s1["blocked_reason"]), s1
    assert llm.prompts == [], "在途请求不该进模型推理"


# ============================================================ B：恢复 + reprocess 读面 + relation_ids 继承


def test_b_finished_reprocess_resumes_with_its_report_in_the_digest(
        tmp_path: pathlib.Path) -> None:
    """B 的 p- 终结 ⇒ 回报进 digest/可引面、不重发；归约新子目标继承 relation_ids 再发新 p-。"""
    llm = FakeLLM(_reduction("B 的回报落地后继续补一次上下文"))
    st, f = _agent(tmp_path, llm)
    pid = _plan(f, owner="B", key="PK-B",
                extra={"relation_ids": ["0000"], "reason": "need_context"})
    first = f.step(pid)
    assert first["action"] == "submit_reprocess_request", first
    rid = str(st.rows("reprocess_requests")[0]["reprocess_id"])
    _finish_reprocess(st, reprocess_id=rid)

    before = f.status(pid)
    assert [x["sid"] for x in before["stale_blocked"]] == ["s1"], before["stale_blocked"]

    second = f.step(pid)
    assert second["sid"] == "s1" and second["action"] == "reduction", second
    assert len(st.rows("reprocess_requests")) == 1, "恢复轮重发了第二条 p- 请求"
    assert len(_requests_for(st, "reprocess_requests", "detail", "s1")) == 1
    s1 = _subgoal(st)
    assert s1["in_flight"] is False and s1["blocked_reason"] == "", s1
    s2 = _subgoal(st, "s2")
    assert s2["owner"] == "B" and s2["relation_ids"] == ["0000"], s2
    assert rid in llm.prompts[0] and "reprocess_requests" in llm.prompts[0], llm.prompts[0]
    assert "result=found" in llm.prompts[0] and "result_note=" in llm.prompts[0]

    # 继承来的 relation_ids 让新 B 子目标能真的发出下一条 p-（而不是永久 no-op）。
    third = f.step(pid)
    assert third["sid"] == "s2" and third["action"] == "submit_reprocess_request", third
    assert len(st.rows("reprocess_requests")) == 2
    assert len(_requests_for(st, "reprocess_requests", "detail", "s2")) == 1


def test_b_pending_reprocess_stays_waiting_and_does_not_resubmit(
        tmp_path: pathlib.Path) -> None:
    """在途的 B 请求：不被选、不重发；`_deploy_b` 的既有请求分支同样挡住。"""
    llm = FakeLLM()
    st, f = _agent(tmp_path, llm)
    pid = _plan(f, owner="B", key="PK-B-PENDING",
                extra={"relation_ids": ["0000"]})
    f.step(pid)
    idle = f.step(pid)
    assert idle["sid"] is None and idle["action"] == "stop", idle
    assert len(st.rows("reprocess_requests")) == 1 and llm.prompts == []


# ============================================================ unknown：不当作已终结、也不重发


def test_an_unreadable_or_missing_report_is_not_treated_as_ended(
        tmp_path: pathlib.Path) -> None:
    """请求行查不到 ⇒ 放行重查但不消费、不重发；「没查成」要如实点名。"""
    llm = FakeLLM()  # 不该进模型推理（没回报可消费）
    st, f = _agent(tmp_path, llm)
    pid = _plan(f, owner="A", key="PK-UNKNOWN")
    f.step(pid)
    original = str(st.rows("search_requests")[0]["request_id"])
    assert original.startswith("r-")
    row = st.rows("attack_plans")[0]
    sgs = [dict(s) for s in row["subgoals"]]
    ghost = "r-999999"
    sgs[0]["blocked_reason"] = AW.wait_template(AW.SEARCH, ghost)
    sgs[0]["evidence_ids"] = [ghost]
    sgs[0]["in_flight"] = True
    sgs[0]["status"] = "in_progress"
    row["subgoals"] = sgs
    with st.tx("attack_plans", actor="agent-F", note="fixture:ghost") as tx:
        tx.upsert("attack_plans", row, note="fixture")

    out = f.step(pid)
    assert out["sid"] == "s1" and out["action"] == "no_change", out
    assert "没查成" in str(out["reason"]), out["reason"]
    assert len(st.rows("search_requests")) == 1, "unknown 被当成可重发/已终结了"
    assert llm.prompts == []
    s1 = _subgoal(st)
    assert s1["in_flight"] is True, s1
    assert s1["blocked_reason"].startswith("等 A 完成检索请求 r-999999"), s1["blocked_reason"]


# ============================================================ 反真空


def test_without_the_resume_filter_the_finished_request_would_spin(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空①：把 `awaiting.resumable` 打桩成恒 False ⇒ step 回到 `sid is None`。"""
    st, f = _agent(tmp_path, FakeLLM())
    pid = _plan(f, owner="A", key="PK-ANTI-1")
    f.step(pid)
    rid = str(st.rows("search_requests")[0]["request_id"])
    _finish_search(st, request_id=rid)
    monkeypatch.setattr(AW, "resumable", lambda _sg, _tables: False)
    out = f.step(pid)
    assert out["sid"] is None and out["action"] == "stop", out
    assert len(st.rows("search_requests")) == 1


def test_without_the_idempotency_guard_a_second_request_is_submitted(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空②：把 `awaiting.existing_request_round` 打桩成恒 None ⇒ 恢复轮造出第二条 r-。"""
    st, f = _agent(tmp_path, FakeLLM(_reduction()))
    pid = _plan(f, owner="A", key="PK-ANTI-2")
    f.step(pid)
    rid = str(st.rows("search_requests")[0]["request_id"])
    _finish_search(st, request_id=rid)
    monkeypatch.setattr(AW, "existing_request_round",
                        lambda _agent, _sg, *, plan, kind: None)
    out = f.step(pid)
    assert out["action"] == "submit_search_request", out
    assert len(st.rows("search_requests")) == 2, "反真空失效：摘掉护栏竟然没重发"
