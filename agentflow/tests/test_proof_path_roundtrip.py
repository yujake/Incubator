# -*- coding: utf-8 -*-
"""CPATH 判据 ⑤：通路是真的 —— 真 `Store` → 产品入口 → `analysis_reports` → G 侧读回。

判据（题面 3 的"落库与通路"）：
- `C.proof_chain(target, targets=[…])` 真跑出报告，payload 顶层就是四格
  （order / roots / excluded / choices），`kind` 仍是 `proof_chain`；
- 登记行在 `analysis_reports` 里、正文落到 `work/C/<id>-proof_chain.md` 且可从盘上读回；
- G 侧 `table.list` 真读得到那一行（不是靠读声明）；
- `analysis.register_report`（C 的工具面）也能把四格登记成一条可查的报告；
- 失败（checked=False）不登记：`report_id` 为空、行数不变；
- 第四档经产品图的读口同样成立（`_DepGraph.is_root("exp:…")`）。
"""
from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from _proof_path_fixture import EX1, EX2, build_store               # noqa: E402
from agentflow import tools as T                                     # noqa: E402
from agentflow.agent_c import AgentC                                 # noqa: E402
from agentflow.agent_c.proof_chain import _DepGraph                  # noqa: E402


def _rows(store, table: str) -> list[dict]:
    return [dict(row) for row in store.rows(table)]


def _g_rows(store) -> list[dict]:
    got = T.build_for_role("G", store=store, workspace_root=store.root)
    result = got.registry.call("table.list",
                               {"table": "analysis_reports", "limit": 20}, role="G")
    data = getattr(result, "data", result) or {}
    return [dict(row) for row in (data.get("rows") or [])]


def test_the_plan_lands_in_analysis_reports_and_g_can_read_it(tmp_path) -> None:
    """产品入口真跑：四格进 payload，登记行与正文都落盘，G 从工具面读得到。"""
    store = build_store(tmp_path / "ws", EX1)
    report = AgentC(store=store, actor="agent-C").proof_chain(
        "000014", targets=["000014"])
    assert report.ok is True, report.error
    assert report.report_id, report.to_dict()
    payload = report.payload
    for key in ("order", "roots", "excluded", "choices"):
        assert key in payload, sorted(payload)
    assert [item["label"] for item in payload["order"]] == ["概念1", "A", "B", "D", "E"]
    row = [r for r in _rows(store, "analysis_reports")
           if str(r.get("report_id")) == str(report.report_id)]
    assert len(row) == 1, row
    assert row[0]["kind"] == "proof_chain", row[0]
    path = store.root / str(row[0]["markdown_path"])
    assert path.is_file(), path
    text = path.read_text(encoding="utf-8")
    assert "## 路径" in text and "## 根（四档逐档可区分）" in text, text[:400]
    seen = [r for r in _g_rows(store) if str(r.get("report_id")) == str(report.report_id)]
    assert len(seen) == 1, seen
    assert "order" in (seen[0].get("payload") or {}), seen[0].get("payload")


def test_register_report_carries_the_four_cells_through_c_tool_face(tmp_path) -> None:
    """`analysis.register_report` 也能登记四格（既有通道，不新造表）。"""
    store = build_store(tmp_path / "ws", EX2)
    c = T.build_for_role("C", store=store, workspace_root=store.root)
    plan = AgentC(store=store).proof_chain("000013", targets=["000013"]).payload
    result = c.registry.call("analysis.register_report", {
        "kind": "proof_chain",
        "summary": "例 2：概念1 → B → C → D（C 选 B 路径）",
        "markdown": "# 计划\n\n" + "\n".join(
            f"{i}. {item['label']}" for i, item in enumerate(plan["order"], start=1)),
        "request": "判据：经 analysis.register_report 登记四格",
        "payload": {k: plan.get(k) for k in ("order", "roots", "excluded", "choices")},
    }, role="C")
    assert getattr(result, "ok", None) is True, getattr(result, "data", result)
    data = getattr(result, "data", result) or {}
    assert data.get("kind") == "proof_chain" and data.get("report_id"), data
    row = [r for r in _rows(store, "analysis_reports")
           if str(r.get("report_id")) == str(data["report_id"])]
    assert len(row) == 1, row
    stored = row[0].get("payload") or {}
    assert [item.get("label") for item in stored.get("order") or []] == \
        ["概念1", "B", "C", "D"], stored.get("order")
    assert [item.get("kind") for item in stored.get("roots") or []] == ["definition"]
    assert seen_by_g(store, data["report_id"]) == 1


def seen_by_g(store, report_id) -> int:
    """G 侧按号数这一行（0/1；0 与「读到别的行」分得开）。"""
    return sum(1 for r in _g_rows(store) if str(r.get("report_id")) == str(report_id))


def test_a_failed_plan_is_not_registered(tmp_path) -> None:
    """三态：规划没算成 ⇒ 报告 ok=False、不落库（行数不变）。"""
    store = build_store(tmp_path / "ws", EX1)
    before = len(_rows(store, "analysis_reports"))
    report = AgentC(store=store).proof_chain("不存在的引理", targets=["不存在的引理"])
    assert report.ok is False, report.to_dict()
    assert report.report_id is None, report.report_id
    assert len(_rows(store, "analysis_reports")) == before


def test_the_exhaustive_experiment_is_a_root_through_the_product_graph(tmp_path) -> None:
    """第四档经产品图的读口成立：`is_root("exp:…")` 与 `proof_chain` 都认它。"""
    store = build_store(tmp_path / "ws", EX2)
    graph = _DepGraph(stmts=_rows(store, "statements"),
                      deps=_rows(store, "dependencies"),
                      exps=_rows(store, "experiments"),
                      lits=_rows(store, "literature"), root=store.root)
    ok, why = graph.is_root("exp:000001")
    assert ok, why
    report = AgentC(store=store).proof_chain("000010")     # A ← 实验a
    assert report.payload["closed"] is True, report.payload
    assert any("exp:000001" in str(h.get("node"))
               for group in report.payload["groups"] for h in group["hops"]), \
        report.payload["groups"]
