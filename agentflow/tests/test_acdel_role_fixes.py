# -*- coding: utf-8 -*-
"""role-acdel 审计剩余 7 条实现的判据（正控 + 反真空）。

每条都先钉住"缺陷路径不再发生"，再给一条对照，证明判据抓的是那条判据本身：

- F1：C 的图缓存按盘面三张表失效；摘掉失效令牌后旧图会复现。
- F2：L 的多段 namespace 一条 `end A.B` 关闭一层。
- F3：A 的 `run()` 汇总不丢 landing / cost / report / sources。
- F4：D 每轮裁决上限只数真正裁决的条数，不被 skipped 条目吃掉。
- F6：C 的 `edit_report` 先校验后写修订正文；校验拒绝不落文件。
- F8：E 的实验超时分支也 `close(job)`。
- F9：D 的 `max_c_pair_queries=0` 不再发一次 `relations_between`。
"""

from __future__ import annotations

import pathlib

from agentflow import jobobject as JO
from agentflow.agent_a import AgentA
from agentflow.agent_a._support import ARunResult
from agentflow.agent_c import AgentC
from agentflow.agent_c._support import AnalysisReport
from agentflow.agent_d import AgentD
from agentflow.agent_e import AgentE
from agentflow.agent_l.formalize import declaration_name_in
from agentflow.store import Store
from agentflow.tools import analysis_tools as AT

from conftest import add_concept, add_relation, sync_counters


# ============================================================ F1：C 图缓存


def _c_store(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    add_concept(st, "0000", "概念甲", sync=False)
    add_concept(st, "0001", "概念乙", sync=False)
    add_relation(st, "0000", ["0000", "0001"], "0000",
                 description="关系一", quote="q", quote_verified=True, sync=False)
    sync_counters(st)
    return st


def test_c_graph_cache_is_invalidated_when_graph_tables_change(tmp_path: pathlib.Path):
    """正控：同一 AgentC 在别人写入后必须看到新图；写 analysis_reports 不触发白重建。"""
    st = _c_store(tmp_path)
    c = AgentC(st)
    g1 = c._g()
    assert c._g() is g1, "盘面没变时不该重建"

    add_concept(st, "0002", "概念丙", sync=False)
    add_relation(st, "0001", ["0001", "0002"], "0001",
                 description="关系二", quote="q2", quote_verified=True, sync=False)
    sync_counters(st)

    g2 = c._g()
    assert g2 is not g1, "盘面变了，旧图必须失效"
    assert len(g2.relations) == 2, g2.relations
    assert "0002" in g2.concept_by_id, g2.concept_by_id

    # C 自己产出报告会写 analysis_reports；那不是建图输入，不该让图白重建。
    c.hottest(top_n=5)
    assert c._g() is g2, "产出报告不该把图缓存清掉"


def test_c_graph_cache_removal_reproduces_the_stale_graph(tmp_path: pathlib.Path, monkeypatch):
    """反真空：把盘面身份摘掉（令牌恒定）⇒ 旧图复现，上面的正控就会红。"""
    st = _c_store(tmp_path)
    monkeypatch.setattr(AgentC, "_graph_source_token", lambda self: ("frozen",))
    c = AgentC(st)
    g1 = c._g()
    add_concept(st, "0002", "概念丙", sync=False)
    add_relation(st, "0001", ["0001", "0002"], "0001",
                 description="关系二", quote="q2", quote_verified=True, sync=False)
    sync_counters(st)

    g2 = c._g()
    assert g2 is g1, "令牌被摘掉后应当命中旧缓存"
    assert len(g2.relations) == 1 and "0002" not in g2.concept_by_id


# ============================================================ F2：L namespace


def test_l_declaration_name_in_closes_a_multipart_namespace_in_one_end():
    """`namespace A.B ... end A.B` 后第一条声明回到文件作用域，不带残留的 `A.`。"""
    src = (
        "namespace A.B\n\n"
        "theorem t : True := trivial\n\n"
        "end A.B\n\n"
        "theorem u : True := trivial\n"
    )
    only_u = src.replace("theorem t : True := trivial", "")
    assert declaration_name_in(src) == "A.B.t", "第一条仍在多段命名空间里"
    assert declaration_name_in(only_u) == "u", "end A.B 之后不该残留 A."
    assert declaration_name_in("namespace LProbe\n\ntheorem x : True := trivial\n\n"
                               "end LProbe\n\ntheorem y : True := trivial\n") == "LProbe.x"


# ============================================================ F3：A.run 汇总


class _StubA(AgentA):
    def __init__(self, rounds: list[ARunResult]):
        self._rounds = list(rounds)
        self._i = 0

    def run_once(self, **kw):
        r = self._rounds[self._i]
        self._i += 1
        return r


def _run_round(request_id: str, **kw) -> ARunResult:
    return ARunResult(processed=1, request_id=request_id, **kw)


def test_a_run_aggregates_landing_cost_report_and_source_readings():
    r1 = _run_round(
        "r-0001", landing_refused=2, landing_refused_items=[{"slot": "s1"}],
        landing_reused=1, report_path="reports/a.md", report_admitted=1,
        report_not_admitted=0, report_error="",
        cost={"provider_calls": 3, "elapsed_s": 0.5},
        sources=[{"name": "crossref", "status": "ok"}],
        role_providers=["crossref"], providers_requested=["crossref"],
    )
    r2 = _run_round(
        "r-0002", landing_refused=1, landing_refused_items=[{"slot": "s2"}],
        landing_reused=2, report_path="reports/b.md", report_admitted=0,
        report_not_admitted=1, report_error="write failed",
        cost={"provider_calls": 1, "elapsed_s": 0.25},
        sources=[{"name": "openalex", "status": "ok"}],
        role_providers=["openalex"], providers_requested=["openalex"],
    )
    out = _StubA([r1, r2]).run(max_requests=2)

    assert out["landing_refused"] == 3
    assert out["landing_refused_items"] == [{"slot": "s1"}, {"slot": "s2"}]
    assert out["landing_reused"] == 3
    assert out["cost"] == {"provider_calls": 4, "elapsed_s": 0.75}
    assert out["report_path"] == "reports/b.md"
    assert out["report_admitted"] == 0
    assert out["report_not_admitted"] == 1
    assert out["report_error"] == "write failed"
    assert out["sources"] == [{"name": "openalex", "status": "ok"}]
    assert out["role_providers"] == ["openalex"]
    assert out["providers_requested"] == ["openalex"]


def test_a_run_early_exit_does_not_wipe_the_last_processed_readings():
    r1 = _run_round(
        "r-0001", landing_refused=1, report_path="reports/a.md",
        cost={"provider_calls": 2, "elapsed_s": 0.4},
        sources=[{"name": "crossref"}], role_providers=["crossref"],
        providers_requested=["crossref"],
    )
    r2 = ARunResult(skipped_reason="no_pending_request")
    out = _StubA([r1, r2]).run(max_requests=5)

    assert out["processed"] == 1 and out["skipped_reason"] == "no_pending_request"
    assert out["report_path"] == "reports/a.md"
    assert out["sources"] == [{"name": "crossref"}]
    assert out["cost"] == {"provider_calls": 2, "elapsed_s": 0.4}
    assert out["landing_refused"] == 1


# ============================================================ F4：D 裁决上限


class _FakeStore:
    def __init__(self, qrows: list[dict], reqs: list[dict]):
        self.qrows, self.reqs = qrows, reqs

    def rows(self, table: str) -> list[dict]:
        if table == "research_questions":
            return [dict(r) for r in self.qrows]
        if table == "search_requests":
            return [dict(r) for r in self.reqs]
        raise AssertionError(f"unexpected table {table}")


def _contradiction(qid: str, waiting: list[str] | None = None) -> dict:
    return {"question_id": qid, "kind": "contradiction", "status": "needs_evidence",
            "waiting_request_ids": list(waiting or []), "contradiction_verdict": None}


def _d_for_adjudication(qrows: list[dict], reqs: list[dict], max_round: int):
    d = AgentD.__new__(AgentD)
    d.store = _FakeStore(qrows, reqs)
    d.max_adjudications_per_round = max_round
    d.last_tool_errors = []
    d.last_adjudications = []
    d.calls = []

    def fake_adjudicate(qid: str) -> dict:
        d.calls.append(qid)
        return {"question_id": qid, "checked": True, "action": "asked"}

    d.adjudicate = fake_adjudicate
    return d


def test_d_adjudication_cap_counts_only_real_adjudications():
    """等待中的 skipped 条目不占裁决配额，后面的可裁决问题必须被裁决。"""
    qrows = [_contradiction("0001", ["r-0001"]), _contradiction("0002", ["r-0002"]),
             _contradiction("0003")]
    reqs = [{"request_id": "r-0001", "done": False, "outcome": None},
            {"request_id": "r-0002", "done": False, "outcome": None}]
    d = _d_for_adjudication(qrows, reqs, max_round=2)
    out = d._adjudicate_ready_contradictions()

    assert d.calls == ["0003"], d.calls
    assert [(o["question_id"], o.get("action")) for o in out] == [
        ("0001", "skipped"), ("0002", "skipped"), ("0003", "asked")]


def test_d_adjudication_cap_still_bounds_actual_adjudications():
    d = _d_for_adjudication([_contradiction(f"000{i}") for i in range(1, 5)], [],
                            max_round=2)
    d._adjudicate_ready_contradictions()
    assert d.calls == ["0001", "0002"], d.calls
    assert any("上限" in str(e.get("error") or "") for e in d.last_tool_errors)


# ============================================================ F6：edit_report 先校验后写


def _analysis_report(store: Store) -> tuple[str, str]:
    rep = AnalysisReport(kind="hottest", summary="旧结论", markdown="# 旧正文\n", payload={})
    settled = rep.persist(store, actor="agent-C")
    return str(settled["report_id"]), str(settled["markdown_path"])


def _report_files(store: Store) -> list[str]:
    return sorted(p.name for p in (store.root / "manuscripts" / "C").glob("*.md"))


def test_c_edit_report_validates_before_writing_the_revision_file(tmp_path: pathlib.Path):
    """校验失败时：整笔不写，盘上不能多出没人指向的 .r1 正文。"""
    store = Store(tmp_path / "ws")
    store.init()
    rid, rel = _analysis_report(store)
    before = _report_files(store)

    bad = AT.edit_report(
        store, actor="agent-C", report_id=rid, reason="判据探针：校验失败",
        summary="", markdown="# 新正文\n")
    assert bad["refused"] == "validation" and bad["checked"] is False and bad["edited"] is False
    assert _report_files(store) == before, "校验拒绝却落了一份修订文件"
    row = next(r for r in store.rows("analysis_reports") if r["report_id"] == rid)
    assert row["summary"] == "旧结论" and row["markdown_path"] == rel

    # 正控：合法修改仍然写 r1 并更新行。
    good = AT.edit_report(
        store, actor="agent-C", report_id=rid, reason="判据探针：合法修改",
        summary="新结论", markdown="# 新正文\n")
    assert good["checked"] is True and good["edited"] is True
    assert good["revision"] == 1
    assert (store.root / good["markdown_path"]).is_file()
    assert _report_files(store) != before


# ============================================================ F8：E 超时关作业句柄


def test_e_timeout_closes_the_job_object_handle(tmp_path: pathlib.Path, monkeypatch):
    ws = tmp_path / "ws"
    ws.mkdir()
    store = Store(ws)
    store.init()
    script = ws / "slow.py"
    script.write_text("import time\ntime.sleep(5)\n", encoding="utf-8")
    e = AgentE(store, workspace_root=ws)

    events = {"created": 0, "grace": 0, "closed": 0}

    class FakeJob:
        handle = 1
        closed = False

    def fake_create(name=""):
        events["created"] += 1
        return FakeJob()

    def fake_assign(job, pid):
        return {"assigned": [pid], "failed": []}

    def fake_grace(job, **kw):
        events["grace"] += 1
        return {"killed": True}

    def fake_close(job):
        events["closed"] += 1

    monkeypatch.setattr(JO, "available", lambda: True)
    monkeypatch.setattr(JO, "create_job", fake_create)
    monkeypatch.setattr(JO, "assign_tree", fake_assign)
    monkeypatch.setattr(JO, "grace_then_kill", fake_grace)
    monkeypatch.setattr(JO, "close", fake_close)

    got = e._run_script(script, timeout=1)
    assert got.get("timed_out") is True
    assert events["created"] == 1 and events["grace"] == 1
    assert events["closed"] == 1, "超时分支漏了 close(job)"


# ============================================================ F9：D pair limit=0


def _probe_c_calls(tmp_path: pathlib.Path, limit: int) -> list[str]:
    store = Store(tmp_path / "ws")
    store.init()
    d = AgentD(store, config={"max_c_pair_queries": limit}, c=None)
    calls: list[str] = []

    def fake_c_call(api, **params):
        calls.append(api)
        return {"checked": True}

    d._c_call = fake_c_call
    d._c_record = lambda api, params, res: {"api": api, "params": params}
    d.probe_c("0001", qrow={"related_concept_ids": ["0000", "0001"],
                            "related_relation_ids": []})
    return calls


def test_d_probe_c_pair_limit_zero_sends_no_pair_query(tmp_path: pathlib.Path):
    assert "relations_between" not in _probe_c_calls(tmp_path, 0)
    # 正控：limit=1 仍然发一条（不是把整个点菜路径关掉）。
    assert _probe_c_calls(tmp_path, 1).count("relations_between") == 1
