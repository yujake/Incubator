# -*- coding: utf-8 -*-
"""参考文献只能来自"依赖闭包里真用到的文献"，不是从 `literature` 表里挑。

## 现场（2026-12-03 真机 `paper-rewrite-4`）

G 写参考文献时看的是 `literature` 表（6 行），挑了 3 条写进 `\\bibitem`；而那一趟
「126 条依赖边里没有一条指向文献」（`source_lit_id` 全空），122 条命题行各自带
`source_lit_id`。所以"这条定理用到哪篇文献"根本追不到，G 挑的那 3 条与正文没有依赖关系。

业主 2026-12-03：「G 写参考文献时是否是追那些所用命题的依赖追到的参考文献？如果 G 追起来麻烦，
请让 C 给证明链时写明依赖的文献，且标注哪条命题引了谁，方便 G 成文时写明」。

判据：

a 闭包里命中一条带 `source_lit_id` 的命题 ⇒ 该文献进 `rows`，`cited_by` 逐条点名；
b `via` 是从目标到那条命题的路径（首元素是目标）—— G 靠它在正文相应位置放 `\\cite`；
c 闭包里没有带 `source_lit_id` 的命题 ⇒ `checked=True, rows=[]`（不是"没查成"）；
d 读数读不成（dependencies 抛）⇒ `checked=False`，不许折成"没有文献"；
e C 的 `proof_chain` 报告里带 `literature_citations` 这一格；
f 渲染面：C 与 G 的提示词都必须写着 `literature_citations` 与 `cited_by`。

夹具的行从真机工作区借模板（只改号），免得每次 schema 一改就红在夹具上。
"""

from __future__ import annotations

import json
import os
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from agentflow import litrefs as LR  # noqa: E402
from agentflow import store as ST  # noqa: E402

_REAL = pathlib.Path(os.environ.get("AGENTFLOW_REAL_WS", r"D:\Incubator\projects\paper-rewrite-4"))


def _template(table: str) -> dict:
    path = _REAL / "data" / f"{table}.json"
    if not path.is_file():
        pytest.skip(f"没有模板工作区：{path}")
    return dict(json.loads(path.read_text(encoding="utf-8"))["rows"][0])


def _lit_template() -> dict:
    path = _REAL / "data" / "literature.json"
    if not path.is_file():
        pytest.skip(f"没有模板工作区：{path}")
    return dict(json.loads(path.read_text(encoding="utf-8"))["rows"][0])


def _ws(tmp_path: pathlib.Path):
    st = ST.Store(tmp_path / "ws")
    st.init()
    lit = _lit_template()
    lit.update(lit_id="000001", title="A Paper", year=2021, authors="X and Y")
    with st.tx("literature", actor="test", note="fixture") as tx:
        tx.upsert("literature", lit)

    base_stmt = _template("statements")

    def _stmt(sid: str, kind: str, *, lit_id: str = "", label: str = "") -> dict:
        row = dict(base_stmt)
        row.update(stmt_id=sid, kind=kind, label=label or f"{kind}:{sid}",
                   status="active", statement_full=f"{kind} 夹具 {sid}",
                   source_lit_id=lit_id, quote_verified=bool(lit_id),
                   quote_reason="夹具", origin="external_lit" if lit_id else "own_result",
                   manuscripts={}, proof_text="", proof_sha256="")
        for derived in ("bits", "_grade_recomputed", "_proposition_adjudication"):
            row.pop(derived, None)
        if not lit_id:
            # `source_lit_id` 要么是 6 位号、要么该键根本不出现（空串会被 schema 拒）
            row.pop("source_lit_id", None)
        return row

    with st.tx("statements", actor="test", note="fixture") as tx:
        tx.upsert("statements", _stmt("000010", "concept", lit_id="000001", label="def:a"))
        tx.upsert("statements", _stmt("000020", "lemma", label="lem:b"))
        tx.upsert("statements", _stmt("000030", "theorem", label="thm:c"))
        tx.upsert("statements", _stmt("000040", "lemma", label="lem:alone"))

    base_dep = _template("dependencies")

    def _dep(dep_id: str, used_by: str, src: str, kind: str) -> dict:
        row = dict(base_dep)
        row.update(dep_id=dep_id, used_by=used_by, source_stmt_id=src, kind=kind,
                   status="closed", label=f"{kind}:{src}")
        return row

    with st.tx("dependencies", actor="test", note="fixture") as tx:
        tx.upsert("dependencies", _dep("000001", "000030", "000020", "lemma"))
        tx.upsert("dependencies", _dep("000002", "000020", "000010", "definition"))
    return st


def test_a_a_reached_literature_row_is_named_with_its_citer(tmp_path):
    got = LR.citation_chain(_ws(tmp_path), ["000030"])
    assert got["checked"] is True, got
    assert [r["lit_id"] for r in got["rows"]] == ["000001"], got
    assert got["rows"][0]["cited_by"] == ["000010"], got


def test_b_the_via_path_starts_at_the_target(tmp_path):
    via = LR.citation_chain(_ws(tmp_path), ["000030"])["rows"][0]["via"][0]
    assert via[0] == "000030" and via[-1] == "000010", via


def test_c_a_closure_without_literature_is_an_empty_result_not_an_error(tmp_path):
    got = LR.citation_chain(_ws(tmp_path), ["000040"])
    assert got["checked"] is True and got["rows"] == [], got


class _Broken:
    def rows(self, table: str):
        if table == "dependencies":
            raise RuntimeError("dependencies 读不成（夹具）")
        return []


def test_d_an_unreadable_table_is_not_an_empty_result():
    got = LR.citation_chain(_Broken(), ["000030"])
    assert got["checked"] is False and got["rows"] == [] and got["why"], got


def test_e_the_proof_chain_report_carries_literature_citations(tmp_path):
    from agentflow.agent_c.core import AgentC

    rep = AgentC(_ws(tmp_path)).proof_chain("000030")
    payload = (rep.to_dict() if hasattr(rep, "to_dict") else dict(rep)).get("payload") or {}
    assert "literature_citations" in payload, sorted(payload.keys())
    assert payload["literature_citations"]["checked"] is True, payload["literature_citations"]


def test_h_a_numeric_proof_and_a_definition_are_reported(tmp_path):
    """数值证明（exp 边）与定义（concept 节点）都要按类别出现，并带 `cited_by`。"""
    from agentflow import store as ST1

    st = _ws(tmp_path)
    base_exp = _template("experiments")
    for gone in ("voided_by", "voided_at", "void_reason", "void_reason_code", "voided_code_to"):
        base_exp.pop(gone, None)
    base_exp.update(exp_id="000001", claim="夹具：数值证据", status="active")
    with st.tx("experiments", actor="test", note="fixture") as tx:
        tx.upsert("experiments", base_exp)
    base_dep = _template("dependencies")
    with st.tx("dependencies", actor="test", note="fixture") as tx:
        row = dict(base_dep)
        row.update(dep_id="000003", used_by="000030", source_experiment_id="000001",
                   kind="experiment", status="closed", label="exp:000001")
        row.pop("source_stmt_id", None)
        tx.upsert("dependencies", row)
    got = LR_provenance(st, ["000030"])
    assert got["checked"] is True, got
    assert [e["exp_id"] for e in got["experiments"]] == ["000001"], got["experiments"]
    assert got["experiments"][0]["cited_by"] == ["000030"], got["experiments"]
    assert "000010" in [d["stmt_id"] for d in got["definitions"]], got["definitions"]


def LR_provenance(store, targets):
    from agentflow import litrefs as LR

    return LR.provenance_chain(store, targets)


def test_f_both_faces_say_where_the_references_come_from():
    from agentflow import agent_prompts as AP
    from agentflow.tools import build_registry

    reg = build_registry().registry
    for role in ("C", "G"):
        text = AP.system_prompt(role, registry=reg)
        assert "literature_citations" in text, role
        assert "dependency_provenance" in text, role
        assert "cited_by" in text, role


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
