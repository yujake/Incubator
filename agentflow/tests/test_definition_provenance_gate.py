# -*- coding: utf-8 -*-
"""判据：MAPPING 的定义出处读侧门（2026-12-23，DEFINITION-PROVENANCE）。

现场（`projects/triangle`）：`out/package/MAPPING.json` 里 `def:oriented → stmt:000002`、
`def:regular → stmt:000053`；两条 concept 先后在 00:46 / 03:09 被 abandoned，论文与
MAPPING 没改。`write_package` 写前门会查 `definitioncoverage`，但
`papermapping.mapping_reading`（closing 的 mapping 格读的那一份）不查 ⇒ MAPPING 在
被放弃之后变 stale，closing 的 mapping 读数没有 definition 的 blocker。

本文件守四件：

1. 被映射的 active 概念在 MAPPING 落盘之后被 abandoned ⇒ `mapping_reading` 必须
   `state="fail"`，problem kind 是 `mapping_definition_invalid_row`（与写口同一份
   `definitioncoverage` 判据），closing 的 `_check_mapping` 必须报 blocker；
2. 反真空：把 `definitioncoverage.ledger_definition_coverage` 打桩成「四类缺口全空」
   ⇒ 同一条 blocker 必须消失、读数回到 pass（红不是别的原因碰巧带的）；把概念保持
   active ⇒ 正控 pass；
3. 另外三档缺口也从读侧出得来：证明引用的非 active 概念（`blocked_referenced`）、
   active 概念被引用而无 definition 行（`uncovered`）、定义节写成散文
   （`definitions_not_envs`）；
4. 放弃之前那一问的 helper：`abandon_reference_guard` 认 MAPPING / path_order /
   正文 / 现行在册证明的引用；三态（没查成 ≠ 没引用）。

夹具复用 `test_gmap_order_follows_the_path` 那份干净工作区（两 concept 两 theorem，
定义行已映射、概念 active）；全部在 `tmp_path` 下自建，零模型调用。
"""
from __future__ import annotations

import hashlib
import json
import pathlib

import pytest

from agentflow import closing as CL
from agentflow import definitioncoverage as DC
from agentflow import papermapping as PM
from agentflow.agent_h import mapping_judge as MJ
from agentflow.store import Store

from test_gmap_order_follows_the_path import (
    D1,
    D2,
    MANUSCRIPT,
    MANUSCRIPT_TEMPLATE,
    PATH_ORDER,
    T1,
    T2,
    TEX_CLEAN,
    _rows,
    _workspace,
)


def _reading(root: pathlib.Path) -> dict:
    return PM.mapping_reading(root, workspace_root=root)


def _kinds(reading: dict) -> list[str]:
    return [str(p.get("kind") or "") for p in (reading.get("problems") or ())]


def _set_status(root: pathlib.Path, sid: str, status: str) -> None:
    """在盘上改一条 statements 行的 status（模拟 MAPPING 落盘之后台账被改）。"""
    path = root / "data" / "statements.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    for row in doc["rows"]:
        if str(row.get("stmt_id") or "") == sid:
            row["status"] = status
            if status == "abandoned":
                row["quote_reason"] = (
                    "abandoned@2026-12-23T00:00:00+08:00@夹具：MAPPING 落盘之后放弃该概念")
    path.write_bytes((json.dumps(doc, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def _repoint_proof_to(root: pathlib.Path, body: str) -> None:
    """把 T1 的现行证明（台账 proof_text + 稿 + 签 sha）改成引用 `stmt:` 的正文。"""
    sha = hashlib.sha256(body.strip().encode("utf-8")).hexdigest()
    path = root / "data" / "statements.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    for row in doc["rows"]:
        if str(row.get("stmt_id") or "") != T1:
            continue
        row["proof_text"] = body
        row["proof_sha256"] = sha
        ev = row.setdefault("bits", {}).setdefault("evidence", {})
        ev["reviewed_sha_by_proof"] = {"1": sha}
        ev["reviewed_by"] = {"verifier": "V", "verdict": "成立",
                             "proof_no": 1, "proof_sha256": sha}
    path.write_bytes((json.dumps(doc, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    ms = root / MANUSCRIPT[T1]
    ms.write_text(MANUSCRIPT_TEMPLATE.format(body=body), encoding="utf-8")


def _rows_now(root: pathlib.Path) -> tuple[list[PM.Row], list[str]]:
    json_path = PM.mapping_paths(root)[0]
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    rows = [PM.Row(**dict(one)) for one in payload.get("rows") or ()]
    return rows, [str(x) for x in (payload.get("path_order") or ())]


def _closing(rep: CL.ClosingReport, root: pathlib.Path) -> None:
    CL._check_mapping(rep, ".", Store(root))


def test_definition_kind_names_are_the_registered_ones() -> None:
    """四个 kind 的字符串逐字钉住（`ALL_PROBLEM_KINDS` / H 的分档靠它）。"""
    assert PM.DEFINITION_UNCOVERED == "mapping_definition_uncovered"
    assert PM.DEFINITION_BLOCKED_REFERENCED == "mapping_definition_blocked_referenced"
    assert PM.DEFINITION_INVALID_ROW == "mapping_definition_invalid_row"
    assert PM.DEFINITION_NOT_ENVS == "mapping_definitions_not_envs"
    assert tuple(PM.DEFINITION_KINDS) == (
        "mapping_definition_uncovered", "mapping_definition_blocked_referenced",
        "mapping_definition_invalid_row", "mapping_definitions_not_envs",
    )


# ============================================================ 正控
def test_active_mapped_definitions_pass_reading_and_closing(
        tmp_path: pathlib.Path) -> None:
    """正控：两条 definition 行都指向 active 概念 ⇒ 读侧 pass、closing 无 blocker。"""
    root = _workspace(tmp_path / "ws")
    got = _reading(root)
    assert got["state"] == "pass", got["reason"]
    cov = got["definition_coverage"]
    assert cov["checked"] is True, cov
    assert cov["invalid_definition_rows"] == [], cov
    assert cov["blocked_referenced"] == [] and cov["uncovered"] == [], cov
    assert not [k for k in _kinds(got) if k.startswith("mapping_definition_")], got["problems"]
    assert MJ.DEFINITION_OBJECTIVE_KINDS == PM.DEFINITION_KINDS
    assert set(PM.DEFINITION_KINDS) <= set(MJ.BLOCKING_KINDS)

    rep = CL.ClosingReport()
    _closing(rep, root)
    assert rep.readings["mapping"]["state"] == "pass", rep.readings["mapping"]["reason"]
    assert [f for f in rep.findings if f.check == "mapping"] == []
    assert rep.blockers == []


# ============================================================ 红端 1：abandoned 的 definition 行
def test_abandoned_mapped_definition_fails_mapping_reading(tmp_path: pathlib.Path) -> None:
    """MAPPING 落盘之后被映射的概念被 abandoned ⇒ 读侧必须红（改前 pass）。"""
    root = _workspace(tmp_path / "ws")
    assert _reading(root)["state"] == "pass"
    _set_status(root, D1, "abandoned")

    got = _reading(root)
    assert got["state"] == "fail", got["reason"]
    bad = [p for p in got["problems"]
           if p.get("kind") == PM.DEFINITION_INVALID_ROW]
    assert len(bad) == 1, got["problems"]
    assert bad[0]["label"] == "definition:1.1", bad[0]
    assert f"stmt:{D1}" in bad[0]["detail"] and "abandoned" in bad[0]["detail"], bad[0]

    cov = got["definition_coverage"]
    assert cov["checked"] is True, cov
    assert [x["stmt_id"] for x in cov["invalid_definition_rows"]] == [D1], cov
    assert [x["stmt_id"] for x in cov["abandoned_mapped"]] == [D1], cov
    # 这个夹具的证明正文没有 `stmt:` 引用 ⇒ 只有「无效行」这一档；别把另一档也带出来。
    assert PM.DEFINITION_BLOCKED_REFERENCED not in _kinds(got), got["problems"]
    # 判据就是 `definitioncoverage.blocking` 的那一份（同一个对象，不另判）。
    assert DC.blocking(cov) is True


def test_abandoned_mapped_definition_is_a_closing_blocker(tmp_path: pathlib.Path) -> None:
    """closing 的 mapping 格：stale 定义行必须落 blocker（改前 blockers=0）。"""
    root = _workspace(tmp_path / "ws")
    _set_status(root, D2, "abandoned")

    rep = CL.ClosingReport()
    _closing(rep, root)
    got = rep.readings["mapping"]
    assert got["state"] == "fail", got
    assert int(got["blockers"]) >= 1, got
    blockers = [f for f in rep.findings if f.check == "mapping" and f.level == "blocker"]
    assert any(f.code == PM.DEFINITION_INVALID_ROW for f in blockers), blockers
    assert any(f"stmt:{D2}" in f.detail and "abandoned" in f.detail for f in blockers), blockers
    assert rep.blockers, "closing 的 blockers 必须非空"
    assert f"stmt:{D2}" in str(got.get("reason") or ""), got.get("reason")


# ============================================================ 反真空：红必须来自这一处判据
def test_the_blocker_is_the_definitioncoverage_criterion_not_a_coincidence(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """把 definitioncoverage 打桩成「查过、四类缺口全空」⇒ blocker 必须跟着消失。"""
    root = _workspace(tmp_path / "ws")
    _set_status(root, D1, "abandoned")
    assert _reading(root)["state"] == "fail"

    calls: list[dict] = []

    def _clean(*, ledger=None, rows=(), paper_text="", store=None):
        calls.append({"ledger": ledger is not None, "rows": len(list(rows or ()))})
        return {"checked": True, "rows": len(list(rows or ())), "concepts": [],
                "uncovered": [], "blocked_referenced": [],
                "invalid_definition_rows": [], "definitions_not_envs": [],
                "unused_active": [], "abandoned_mapped": [],
                "definition_section": {}, "reason": "stub: 查过了、四类缺口全空"}

    monkeypatch.setattr(DC, "ledger_definition_coverage", _clean)
    got = _reading(root)
    assert calls and calls[0]["ledger"] is True, calls
    assert got["state"] == "pass", got["reason"]
    assert not [k for k in _kinds(got) if k.startswith("mapping_definition_")], got["problems"]

    rep = CL.ClosingReport()
    _closing(rep, root)
    assert rep.readings["mapping"]["state"] == "pass", rep.readings["mapping"]["reason"]
    assert [f for f in rep.findings if f.check == "mapping"] == []
    assert rep.blockers == []


# ============================================================ 红端 2：被证明引用的非 active 概念
def test_proof_referencing_an_abandoned_concept_is_flagged_as_blocked_referenced(
        tmp_path: pathlib.Path) -> None:
    """证明引用了 abandoned 概念（映射行还在）⇒ blocked_referenced + invalid_row。"""
    root = _workspace(tmp_path / "ws")
    _repoint_proof_to(root, f"由 stmt:{D1} 的定义一直接可得。")
    _set_status(root, D1, "abandoned")

    got = _reading(root)
    kinds = _kinds(got)
    assert PM.DEFINITION_BLOCKED_REFERENCED in kinds, got["problems"]
    assert PM.DEFINITION_INVALID_ROW in kinds, got["problems"]
    cov = got["definition_coverage"]
    blocked = cov["blocked_referenced"]
    assert [x["stmt_id"] for x in blocked] == [D1], blocked
    assert blocked[0]["referenced_by"] == [f"stmt:{T1}"], blocked[0]
    item = [p for p in got["problems"]
            if p.get("kind") == PM.DEFINITION_BLOCKED_REFERENCED][0]
    assert f"stmt:{D1}" in item["detail"] and f"stmt:{T1}" in item["detail"], item
    assert got["state"] == "fail"


# ============================================================ 红端 3：active 被引用但没 definition 行
def test_referenced_active_concept_without_a_definition_row_is_uncovered_from_the_read_side(
        tmp_path: pathlib.Path) -> None:
    """证明引用了 active 概念而表里没有 definition 行 ⇒ `mapping_definition_uncovered`。

    用 `write_mapping` + `write_appendix` 绕过写前门（写口本来就拒；这里要造的是
    「读侧也要看得出」的现场），并核对同一份缺口在写口是 `DefinitionCoverageError`。
    """
    root = _workspace(tmp_path / "ws")
    _repoint_proof_to(root, f"由 stmt:{D1} 的定义一直接可得。")
    rows, path_order = _rows_now(root)
    kept = [r for r in rows
            if not (r.kind == "definition" and r.label == "definition:1.1")]
    # 写口必须拒（同一个 coverage 判据），然后才走纯写口造读侧现场。
    with pytest.raises(PM.DefinitionCoverageError):
        PM.write_package(root, kept, workspace_root=root, path_order=path_order)
    PM.write_mapping(root, kept, workspace_root=root, path_order=path_order)
    PM.write_appendix(root)

    got = _reading(root)
    kinds = _kinds(got)
    assert PM.DEFINITION_UNCOVERED in kinds, got["problems"]
    cov = got["definition_coverage"]
    assert [x["stmt_id"] for x in cov["uncovered"]] == [D1], cov
    assert cov["uncovered"][0]["referenced_by"] == [f"stmt:{T1}"], cov
    item = [p for p in got["problems"] if p.get("kind") == PM.DEFINITION_UNCOVERED][0]
    assert f"stmt:{D1}" in item["detail"] and f"stmt:{T1}" in item["detail"], item

    rep = CL.ClosingReport()
    _closing(rep, root)
    blockers = [f for f in rep.findings if f.check == "mapping" and f.level == "blocker"]
    assert any(f.code == PM.DEFINITION_UNCOVERED for f in blockers), blockers


# ============================================================ 红端 4：定义节写成散文
def test_a_prose_definition_section_is_flagged_from_the_read_side(
        tmp_path: pathlib.Path) -> None:
    """定义节里 0 个 `\\begin{definition}` ⇒ `mapping_definitions_not_envs`（读侧也拦）。"""
    prose = (
        "\\section{Definitions and notation}\n"
        "A graph is called regular when all its vertices have the same degree.\n"
    )
    old_block = (
        "\\section{Preliminaries}\n"
        "\\begin{definition}\\label{definition:1.1}\n"
        "定义一。\n"
        "\\end{definition}\n"
        "\\begin{definition}\\label{definition:1.2}\n"
        "定义二。\n"
        "\\end{definition}\n"
    )
    assert old_block in TEX_CLEAN
    tex = TEX_CLEAN.replace(old_block, prose)
    root = _workspace(tmp_path / "ws", tex=tex, write=False)
    theorems = [PM.Row(**dict(r)) for r in _rows() if r["kind"] == "theorem"]
    PM.write_mapping(root, theorems, workspace_root=root, path_order=[])
    PM.write_appendix(root)

    got = _reading(root)
    kinds = _kinds(got)
    assert PM.DEFINITION_NOT_ENVS in kinds, got["problems"]
    cov = got["definition_coverage"]
    assert len(cov["definitions_not_envs"]) == 1, cov
    assert cov["definition_section"]["title"] == "Definitions and notation", cov
    assert cov["definition_section"]["env_count"] == 0, cov
    assert cov["uncovered"] == [] and cov["blocked_referenced"] == [], cov

    rep = CL.ClosingReport()
    _closing(rep, root)
    blockers = [f for f in rep.findings if f.check == "mapping" and f.level == "blocker"]
    assert any(f.code == PM.DEFINITION_NOT_ENVS for f in blockers), blockers


# ============================================================ 放弃之前的 guard（helper）
class _FakeStore:
    """只给 guard 用：`root` + `rows("statements")` 两个口。"""

    def __init__(self, root: pathlib.Path, statements: list[dict]) -> None:
        self.root = root
        self._statements = [dict(r) for r in statements]

    def rows(self, table: str) -> list[dict]:
        return [dict(r) for r in self._statements] if table == "statements" else []


def _guard_workspace(tmp_path: pathlib.Path) -> tuple[pathlib.Path, _FakeStore]:
    root = tmp_path / "ws"
    pkg = root / "out" / "package"
    pkg.mkdir(parents=True, exist_ok=True)
    (pkg / "MAPPING.json").write_text(json.dumps({
        "rows": [
            {"kind": "definition", "label": "def:regular", "env_no": 1,
             "ledger_id": "stmt:000053", "proof_no": 1},
            {"kind": "theorem", "label": "thm:main", "env_no": 1,
             "ledger_id": "stmt:000066", "proof_no": 1, "file": "main.tex"},
        ],
        "path_order": ["stmt:000053", "stmt:000066"],
    }, ensure_ascii=False), encoding="utf-8")
    (pkg / "main.tex").write_text(
        "Body mentions stmt:000053 as the definition in use.\n", encoding="utf-8")
    statements = [
        {"stmt_id": "000053", "kind": "concept", "status": "active",
         "label": "regular graph", "proof_text": ""},
        {"stmt_id": "000066", "kind": "theorem", "status": "active",
         "label": "main theorem", "proof_text": "由 stmt:000053 的定义直接可得。"},
    ]
    return root, _FakeStore(root, statements)


def test_abandon_guard_refuses_a_statement_still_referenced_by_the_current_mapping(
        tmp_path: pathlib.Path) -> None:
    """仍被 definition 行 / path_order / 正文 / 现行证明引用的 concept ⇒ blocked。"""
    root, store = _guard_workspace(tmp_path)
    got = DC.abandon_reference_guard("000053", store=store)
    assert got["checked"] is True and got["blocked"] is True, got
    assert got["code"] == "abandon_while_mapped", got
    refs = got["refs"]
    assert refs["definition_rows"] == ["def:regular"], refs
    assert refs["mapping_rows"] == ["def:regular"], refs
    assert refs["in_path_order"] is True and refs["in_paper_body"] is True, refs
    assert refs["referenced_by"] == ["stmt:000066"], refs
    assert "def:regular" in got["reason"] and "path_order" in got["reason"], got["reason"]
    assert "definitioncoverage" in got["reason"], got["reason"]


def test_abandon_guard_allows_a_statement_not_referenced_anywhere(
        tmp_path: pathlib.Path) -> None:
    """没有任何一处引用 ⇒ checked=True, blocked=False（正控）。"""
    root, store = _guard_workspace(tmp_path)
    got = DC.abandon_reference_guard("000099", store=store)
    assert got["checked"] is True and got["blocked"] is False, got
    assert got["refs"]["referenced"] is False, got
    assert "可以放弃" in got["reason"], got["reason"]


def test_abandon_guard_uses_the_given_rows_and_does_not_read_a_paper(
        tmp_path: pathlib.Path) -> None:
    """rows 直接给（无盘）时也判；引用的轴去掉之后同一号必须不再 blocked（反真空）。"""
    rows = [{"kind": "definition", "label": "def:g", "ledger_id": "stmt:000010"}]
    got = DC.statement_mapping_references("000010", rows=rows)
    assert got["definition_rows"] == ["def:g"] and got["referenced"] is True, got
    gone = DC.statement_mapping_references("000010", rows=[])
    assert gone["referenced"] is False and gone["mapping_rows"] == [], gone
    # 只被 path_order / 正文提到，也各自算引用。
    assert DC.statement_mapping_references(
        "000010", path_order=["stmt:000010"])["in_path_order"] is True
    assert DC.statement_mapping_references(
        "000010", paper_text="see stmt:000010")["in_paper_body"] is True
    assert DC.statement_mapping_references(
        "000010", paper_text="see stmt:0000100")["in_paper_body"] is False


def test_abandon_guard_unreadable_mapping_is_not_checked_not_allowed(
        tmp_path: pathlib.Path) -> None:
    """MAPPING 读不出来 ⇒ checked=False（没查成），调用方按不放行读；不是「没引用」。"""
    root = tmp_path / "ws"
    pkg = root / "out" / "package"
    pkg.mkdir(parents=True, exist_ok=True)
    (pkg / "MAPPING.json").write_text("{not json", encoding="utf-8")
    got = DC.abandon_reference_guard("000053", project_root=root)
    assert got["checked"] is False and got["blocked"] is False, got
    assert got["code"] == "mapping_ref_guard_unreadable", got
    assert "没查成" in got["reason"], got["reason"]


def test_abandon_guard_without_a_mapping_file_is_allowed(
        tmp_path: pathlib.Path) -> None:
    """还没有 MAPPING（论文包没产出）⇒ checked=True, blocked=False（没有可 stale 的表）。"""
    root = tmp_path / "ws"
    root.mkdir(parents=True, exist_ok=True)
    got = DC.abandon_reference_guard("000053", project_root=root)
    assert got["checked"] is True and got["blocked"] is False, got
    assert got["refs"]["referenced"] is False, got


if __name__ == "__main__":          # pragma: no cover - 手工跑这一份时用
    raise SystemExit(pytest.main([__file__, "-q"]))
