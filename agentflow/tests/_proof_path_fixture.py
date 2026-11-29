# -*- coding: utf-8 -*-
"""CPATH 判据共用夹具：业主的三个例子 + 四档根，行是内存 dict（另附真 `Store` 造法）。

为什么行不先过 `schema`：`proof_path.plan_path` 是纯函数（只吃行）。schema 的合法性由
`test_proof_path_roundtrip.py` 那一族用真 `Store` 造行时负责 —— 这里刻意让纯函数判据
不被 schema 的其它硬约束牵连。

例 1：A←概念1；B←概念1,A；C←概念2,A；D←A,B；E←概念1,B,D
例 2：实验a←概念1；A←实验a；B←概念1；C 路径一←A、路径二←B；D←概念1,C
例 3：A←概念1,3；B←概念2,3；C←概念1,A；D←B,C；E←C
例 4（本路加的四档根夹具）：T ← 概念1 / 文献 / 穷举实验 / 自足证明
"""
from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from agentflow import schema as S          # noqa: E402
from agentflow.agent_c import proof_path as PP   # noqa: E402
from agentflow.store import Store          # noqa: E402

TS = "2026-11-26T00:00:00+08:00"


def _stmt(sid: str, label: str, kind: str, *, full: str = "", proof: str = "",
          evidence: str = "heuristic") -> dict:
    return {"stmt_id": sid, "kind": kind, "label": label,
            "statement_full": full or f"{label} 的陈述（夹具）",
            "proof_text": proof, "evidence_kind": evidence,
            "origin": "own_result", "status": "active"}


def _dep(did: str, used_by: str, *, stmt: str = "", exp: str = "", lit: str = "",
         group: int = 1, kind: str = "theorem") -> dict:
    return {"dep_id": did, "used_by": f"stmt:{used_by}", "kind": kind,
            "path_group": group, "status": "closed", "status_reason": "",
            "source_stmt_id": stmt or None, "source_experiment_id": exp or None,
            "source_lit_id": lit or None, "source_doc_id": None}


def _experiment(eid: str, claim: str, **over) -> dict:
    row = {"experiment_id": eid, "claim": claim, "claim_key": f"fixture:{eid}",
           "method": "exhaustive_search", "result": "supports",
           "negation_kind": "not_proved", "status": "active",
           "certificate": {"kind": "enumeration_bound", "data": {"bound": "n<=10"}},
           "search_bound": {"bound": "n<=10"}, "code_path": f"code/enum_{eid}.py",
           "code_hash": "a" * 64, "exit_code": 0, "evidence_kind": "cross_check"}
    row.update(over)
    return row


EX1: dict = {
    "statements": [
        _stmt("000001", "概念1", "concept", full="概念1 的定义"),
        _stmt("000002", "概念2", "concept", full="概念2 的定义"),
        _stmt("000010", "A", "lemma"), _stmt("000011", "B", "lemma"),
        _stmt("000012", "C", "lemma"), _stmt("000013", "D", "lemma"),
        _stmt("000014", "E", "theorem"),
    ],
    "dependencies": [
        _dep("000001", "000010", stmt="000001"),
        _dep("000002", "000011", stmt="000001"),
        _dep("000003", "000011", stmt="000010"),
        _dep("000004", "000012", stmt="000002"),
        _dep("000005", "000012", stmt="000010"),
        _dep("000006", "000013", stmt="000010"),
        _dep("000007", "000013", stmt="000011"),
        _dep("000008", "000014", stmt="000001"),
        _dep("000009", "000014", stmt="000011"),
        _dep("000010", "000014", stmt="000013"),
    ],
    "experiments": [], "literature": [],
    "targets": ["000014"],
    "expected": ["概念1", "A", "B", "D", "E"],
}

EX2: dict = {
    "statements": [
        _stmt("000001", "概念1", "concept", full="概念1 的定义"),
        _stmt("000010", "A", "lemma"), _stmt("000011", "B", "lemma"),
        _stmt("000012", "C", "lemma"), _stmt("000013", "D", "theorem"),
    ],
    "dependencies": [
        _dep("000001", "000010", exp="000001", kind="experiment"),
        _dep("000002", "000011", stmt="000001"),
        _dep("000003", "000012", stmt="000010", group=1),
        _dep("000004", "000012", stmt="000011", group=2),
        _dep("000005", "000013", stmt="000001"),
        _dep("000006", "000013", stmt="000012"),
    ],
    "experiments": [_experiment("000001", "实验a")],
    "literature": [],
    "targets": ["000013"],
    "expected": ["概念1", "B", "C", "D"],
}

EX3: dict = {
    "statements": [
        _stmt("000001", "概念1", "concept", full="概念1 的定义"),
        _stmt("000002", "概念2", "concept", full="概念2 的定义"),
        _stmt("000003", "概念3", "concept", full="概念3 的定义"),
        _stmt("000010", "A", "lemma"), _stmt("000011", "B", "lemma"),
        _stmt("000012", "C", "lemma"), _stmt("000013", "D", "theorem"),
        _stmt("000014", "E", "theorem"),
    ],
    "dependencies": [
        _dep("000001", "000010", stmt="000001"),
        _dep("000002", "000010", stmt="000003"),
        _dep("000003", "000011", stmt="000002"),
        _dep("000004", "000011", stmt="000003"),
        _dep("000005", "000012", stmt="000001"),
        _dep("000006", "000012", stmt="000010"),
        _dep("000007", "000013", stmt="000011"),
        _dep("000008", "000013", stmt="000012"),
        _dep("000009", "000014", stmt="000012"),
    ],
    "experiments": [], "literature": [],
    "targets": ["000013", "000014"],
    "expected": ["概念1", "概念3", "A", "C", "E", "概念2", "B", "D"],
}

EX4: dict = {
    "statements": [
        _stmt("000001", "概念1", "concept", full="概念1 的定义"),
        _stmt("000010", "T", "theorem"),
        _stmt("000020", "S", "theorem", proof="S 的证明（自足）", evidence="proof"),
    ],
    "dependencies": [
        _dep("000001", "000010", stmt="000001", kind="definition"),
        _dep("000002", "000010", lit="000009", kind="prior_art"),
        _dep("000003", "000010", exp="000002", kind="experiment"),
        _dep("000004", "000010", stmt="000020"),
    ],
    "experiments": [_experiment("000002", "实验b")],
    "literature": [{"lit_id": "000009", "title": "文献 000009"}],
    "targets": ["000010"],
    "expected": ["实验b", "文献 000009", "概念1", "S", "T"],
}


def plan_of(ex: dict, *, targets=None, **kw) -> dict:
    """拿一个夹具跑 `plan_path`（纯函数）。"""
    return PP.plan_path(targets if targets is not None else ex["targets"],
                        statements=ex["statements"],
                        dependencies=ex["dependencies"],
                        experiments=ex["experiments"],
                        literature=ex["literature"], **kw)


def labels_of(plan: dict) -> list[str]:
    """计划序的标签（逐位比较用；节点号另有一列 `nodes`）。"""
    return [str(item.get("label")) for item in plan.get("order") or []]


def nodes_of(plan: dict) -> list[str]:
    return [str(item.get("node")) for item in plan.get("order") or []]


# ------------------------------------------------------------------ 真 Store 造法


def build_store(ws: pathlib.Path, ex: dict) -> Store:
    """把同一个夹具落成真工作区（真 `Store` / 真事务 / schema 校验过）。"""
    import shutil

    if ws.exists():
        shutil.rmtree(ws)
    st = Store(ws)
    stmts = []
    for row in ex["statements"]:
        stmts.append(S.Statement(
            stmt_id=row["stmt_id"], origin="own_result", kind=row["kind"],
            label=row["label"], statement_text=f"{row['label']}（短版）",
            statement_full=row["statement_full"], proof_text=row["proof_text"],
            quote_verified=None,
            quote_reason="夹具：手工构造，没有引文可核（不是「查过且通过」）",
            evidence_kind=row["evidence_kind"], status="active", created_at=TS,
        ).to_dict())
    exps = []
    for row in ex["experiments"]:
        got = S.Experiment(
            experiment_id=row["experiment_id"], claim=row["claim"],
            claim_key=row["claim_key"], method=row["method"], result=row["result"],
            negation_kind=row["negation_kind"], evidence_kind=row["evidence_kind"],
            status="active", certificate=row["certificate"],
            search_bound=row["search_bound"], code_path=row["code_path"],
            code_hash=row["code_hash"], exit_code=row["exit_code"],
        )
        got.validate()
        exps.append(got.to_dict())
    lits = [S.Literature(lit_id=row["lit_id"], title=row["title"], type="J",
                         summary="夹具文献", path=None, added_at=TS).to_dict()
            for row in ex["literature"]]
    for table, rows in (("statements", stmts), ("experiments", exps),
                        ("literature", lits)):
        if not rows:
            continue
        with st.tx(table, actor="test", note="fixture") as tx:
            for row in rows:
                tx.upsert(table, row, note="fixture")
    deps = [S.Dependency(
        dep_id=row["dep_id"], used_by=row["used_by"], kind=row["kind"],
        label=row["used_by"], status="closed", status_reason="",
        source_stmt_id=row["source_stmt_id"],
        source_experiment_id=row["source_experiment_id"],
        source_lit_id=row["source_lit_id"], path_group=row["path_group"],
        created_at=TS) for row in ex["dependencies"]]
    with st.tx("dependencies", actor="test", note="fixture") as tx:
        for row in deps:
            row.validate()
            tx.upsert("dependencies", row.to_dict(), note="fixture")
    return st
