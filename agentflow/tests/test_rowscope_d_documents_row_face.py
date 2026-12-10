# -*- coding: utf-8 -*-
"""D-POLICY-ROW：`documents` 的行面登记补 D（D 与 G 各写各的行，D 碰别人的行仍拒）。

## 为什么这一格要动

`capabilities.WRITE_SETS["D"]` 自 `G-REVISE-CLOSE`（2026-11-22）起含 `documents`
（只写 `kind=research` 的那一行，经框架写口 `doc_tools.record_research_report`）。
但 `rowscope.ROW_DISJOINT_WRITERS` 里此前没有 `documents` 这一格 —— 改前取证见
`temp/dpolicyrow/before.json`：`documents` 那一格不存在，D / G 两侧的
`row_disjoint` 都是 `False`。任务单说的 `rowscope.py:64`
`ROW_DISJOINT_WRITERS["documents"] = {"G"}` 与盘上不符：那一行实际是
`OWNED_TABLES["documents"] = {"G"}`（产出台账，另一个问题，见判据 d 的注释）。
所以这一改不是"往已有的 `{"G"}` 里补 D"，而是把 `documents` 这一格第一次登记出来，
两边一起写（`_row_disjoint` 要求共享表的双方都在格子里）。

后果只是少并发、不会错：D×G 的共享写集只有 `documents`，按整表冲突分波时
同一份工作区里 D 写报告与 G 写稿要轮着来。

## 判据

| 条 | 判据 | 红了说明什么 |
|---|---|---|
| a | `documents` 那一格 = `{D, G}`，且 D×G 的共享表只有它 ⇒ `estimate_write_conflict("D", "G")` 为假 | 那一格没补上，或只补了单边（双方都在格子里才生效） |
| a2 | D 的唯一 `documents` 写口只落 `kind=research`；G 的 `build_document` 拒 research 档；G 的 `revise` / `refresh_markdown` 在写之前拒 research 行 | 两边其实会写同一批行（那 a 就是把冲突关掉了） |
| b | 行级归属：D 写自己那一行放行、写 G 那一行受控拒（`row_not_yours`）；G 写 D 那一行同样拒 | 这一格只在调度层放行，数据面没有行级互斥 |
| c | 反真空：把 D 从那一格摘掉 ⇒ D×G 退回整表冲突（分波），补回 ⇒ 又同波；摘掉 G 同理 | a 量的不是那一格，而是别的东西 |
| d | 正控：H 不进这一格，D×H / G×H 照旧冲突；登记的每一格都真有双方写点 | 这一改把整张表的冲突都关掉了，或登记是假的 |

## 三态

"那一格有 D"与"D 能改任意一行 documents"是两件事：本判据 a 只回答前者；
后者由 `rowscope.write_refusal` 回答（判据 b），两者分开断言 —— 把一格登记读成
"这张表对 D 放开了"，正是这类行面改动最容易犯的错。
"""
from __future__ import annotations

import ast
import pathlib
import sys

import pytest

SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
_AGENTFLOW = SRC / "agentflow"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from agentflow import capabilities as C  # noqa: E402
from agentflow import policy as P  # noqa: E402
from agentflow import rowscope as RS  # noqa: E402
from agentflow import scheduler as SC  # noqa: E402
from agentflow import schema as S  # noqa: E402
from agentflow.agent_g import revise_gates as RG  # noqa: E402
from agentflow.store import Store  # noqa: E402
from agentflow.tools import doc_tools as DT  # noqa: E402


def _top_function(path: pathlib.Path, name: str) -> ast.FunctionDef:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    raise AssertionError(f"{path.name} 里找不到顶层函数 {name!r}")


def _literal_tx_writes(node: ast.AST) -> set[str]:
    """函数体里 `tx.<写方法>("<字面量表>")` 的表名（与写点判据同一族口径）。"""
    out: set[str] = set()
    for sub in ast.walk(node):
        if not isinstance(sub, ast.Call):
            continue
        fn = sub.func
        if not (isinstance(fn, ast.Attribute) and fn.attr in {"upsert", "append", "insert_unique"}
                and isinstance(fn.value, ast.Name) and fn.value.id == "tx"):
            continue
        if sub.args and isinstance(sub.args[0], ast.Constant) and isinstance(sub.args[0].value, str):
            out.add(sub.args[0].value)
    return out


def _mentions(node: ast.AST, needle: str) -> bool:
    return any((isinstance(sub, ast.Attribute) and sub.attr == needle)
               or (isinstance(sub, ast.Name) and sub.id == needle)
               for sub in ast.walk(node))


def _doc_row(*, created_by: str, task: str, instance: str) -> dict:
    return {
        "doc_id": "doc:000001",
        "kind": "note",
        "created_by": created_by,
        RS.OWNER_TASK: task,
        RS.OWNER_INSTANCE: instance,
        RS.OWNER_CODE: task,
    }


# ============================================================ a 那一格与 D×G 同波
def test_a_the_documents_cell_names_both_d_and_g() -> None:
    """a：`documents` 登记了 D 与 G；表级交集仍在，但整张落在行面上 ⇒ 同波。"""
    assert "documents" in RS.ROW_DISJOINT_WRITERS, (
        "`documents` 没有行面登记 ⇒ D 与 G 只能按整表冲突分波")
    assert RS.ROW_DISJOINT_WRITERS["documents"] == frozenset({"D", "G"}), (
        f"这一格应当恰好是 D 与 G，实际 {sorted(RS.ROW_DISJOINT_WRITERS['documents'])}")
    # 两半一起断：表级交集非空（不许靠改小写集变绿），而它整张登记了双方。
    shared = P._write_set("D") & P._write_set("G")
    assert shared == frozenset({"documents"}), (
        f"这条判据的对象变了：D 与 G 的共享写集是 {sorted(shared)}")
    assert RS.row_disjoint("documents", "D") is True
    assert RS.row_disjoint("documents", "G") is True
    assert P.estimate_write_conflict("D", "G") is False


# ============================================================ a2 两条写路的证据
def test_a2_the_disjointness_rests_on_the_two_write_ports() -> None:
    """a2：D 只落 research 行；G 的两条写路都拒 research 行（不是"看起来各写各的"）。"""
    # D 的写口：`record_research_report` 的唯一直接写点是 documents，且 kind 读
    # `RESEARCH_DOC_KIND`（同一个常量决定 readers 数哪一行）。
    port = _top_function(_AGENTFLOW / "tools" / "doc_tools.py", "record_research_report")
    assert _literal_tx_writes(port) == {"documents"}, (
        f"record_research_report 的直接写点应当只有 documents，实际 {sorted(_literal_tx_writes(port))}")
    assert _mentions(port, "RESEARCH_DOC_KIND"), "D 那一行的 kind 不再是 RESEARCH_DOC_KIND"
    # D 的调用点：`agent_d/write_report.py` 真的调它（文件级判据看不见这条跨模块跳）。
    # 调用写成 `from ..tools.doc_tools import record_research_report` 后的裸名调用，
    # 所以两种形态都认（`doc_tools.record_research_report(...)` 或 `record_research_report(...)`）。
    caller_tree = ast.parse(
        (_AGENTFLOW / "agent_d" / "write_report.py").read_text(encoding="utf-8"))
    callers = [
        node for node in ast.walk(caller_tree)
        if isinstance(node, ast.Call)
        and ((isinstance(node.func, ast.Attribute)
              and node.func.attr == "record_research_report")
             or (isinstance(node.func, ast.Name)
                 and node.func.id == "record_research_report"))
    ]
    assert callers, "agent_d/write_report.py 没有调用 record_research_report ⇒ D 的那一行来路变了"
    # G 的造行口：`build_document` 对 research 档当场拒（一个字节都不写）。
    with pytest.raises(ValueError) as refused:
        DT.build_document(Store.__new__(Store), kind=S.RESEARCH_DOC_KIND, title="x", claims=[])
    assert "只由 D" in str(refused.value), refused.value
    # G 的改稿口：revise / refresh_markdown 共用的闸对 research 行在写之前就拒。
    with pytest.raises(RG.DocumentError) as not_g:
        RG.ensure_not_research_row(
            doc_id="doc:000001",
            doc={"kind": S.RESEARCH_DOC_KIND,
                 "markdown_path": "manuscripts/D/q1-research.md",
                 "title": "t", "revision": 1, "claims": []},
            action="revise")
    assert RG.RESEARCH_ROW_NOT_G_WRITABLE in str(not_g.value), not_g.value


# ============================================================ b 写别人的行仍拒
def test_b_another_roles_row_is_still_refused() -> None:
    """b：这一格只把"各写各的行"登记出来；替别人改那一行照旧受控拒。"""
    mine = _doc_row(created_by="agent-D-D1", task="t-000009", instance="d1")
    theirs = _doc_row(created_by="agent-G-G1", task="t-000001", instance="g1")
    # D 自己那一行：放行（同一支笔）。
    assert RS.write_refusal("documents", mine, op="update", role="D",
                            task_id="t-000009", instance="d1",
                            code="t-000009") is None
    # D 改 G 那一行：受控拒，理由码是行级归属。
    refused = RS.write_refusal("documents", theirs, op="update", role="D",
                               task_id="t-000009", instance="d1",
                               code="t-000009")
    assert refused is not None and refused[0] == RS.ROW_NOT_YOURS, refused
    # 反方向同样拒（这一格不是"G 放开了"）。
    reverse = RS.write_refusal("documents", mine, op="delete", role="G",
                               task_id="t-000001", instance="g1",
                               code="t-000001")
    assert reverse is not None and reverse[0] == RS.ROW_NOT_YOURS, reverse
    # 造行判据与行面登记是两个问题：D 的 documents 行走框架写口，
    # 通用造行口仍认 G 是产出方；`producers` 管的是 `create_refusal`，不是"谁写这张表"的全集。
    assert RS.owned("documents") is True
    assert RS.producers("documents") == frozenset({"G"}), sorted(RS.producers("documents"))


# ============================================================ c 反真空
def test_c_removing_either_side_restores_the_table_level_conflict(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """c：把 D（或 G）从那一格摘掉 ⇒ D×G 退回整表冲突；补回 ⇒ 又同波。"""
    calls = [SC.TaskCall(role="D", action="", params={"task": "写研究报告"}, instance="d1"),
             SC.TaskCall(role="G", action="", params={"task": "写稿"}, instance="g1")]
    assert P.waves_of(calls, limit=None) == [[0, 1]], "改后 D 与 G 的写报告/写稿应当同波"

    # 摘掉 D（= 改前那一格只有 G 的形态）⇒ 那一对退回整表冲突，分两波。
    monkeypatch.setitem(RS.ROW_DISJOINT_WRITERS, "documents", frozenset({"G"}))
    assert RS.row_disjoint("documents", "D") is False
    assert P.estimate_write_conflict("D", "G") is True
    assert P.waves_of(calls, limit=None) == [[0], [1]], (
        "摘掉 D 之后仍然同波 ⇒ 判据 a 量的不是那一格")
    monkeypatch.undo()

    # 摘掉 G（另一侧）⇒ 同样退回整表冲突：双方都在格子里才生效。
    monkeypatch.setitem(RS.ROW_DISJOINT_WRITERS, "documents", frozenset({"D"}))
    assert RS.row_disjoint("documents", "G") is False
    assert P.estimate_write_conflict("D", "G") is True
    monkeypatch.undo()

    # 补回 ⇒ 正控重新同波（红不是来自别处）。
    assert P.waves_of(calls, limit=None) == [[0, 1]]


# ============================================================ d 正控与登记自查
def test_d_h_stays_table_level_and_every_cell_is_real() -> None:
    """d：H 不在这一格（它写的不是"自己那一行"）；每一格登记都真有双方写点。"""
    assert "H" not in RS.ROW_DISJOINT_WRITERS["documents"]
    assert P.estimate_write_conflict("D", "H") is True, (
        "D×H 也被放行了 ⇒ 这一改把 H 的审校写入也当成了'各写各的行'")
    assert P.estimate_write_conflict("G", "H") is True, "G×H 同上"
    for table, roles in RS.ROW_DISJOINT_WRITERS.items():
        assert table in S.TABLES, f"登记了不存在的表 {table!r}"
        assert roles, f"{table!r} 这一格是空的"
        for role in roles:
            assert role in S.ROLES, f"{table!r} 这一格登记了不存在的角色 {role!r}"
            assert table in (C.WRITE_SETS.get(role) or frozenset()), (
                f"假登记：{role} 的写集里没有 {table} ⇒ 这一格不回答任何真实冲突")


if __name__ == "__main__":          # pragma: no cover - 手工跑这一份时用
    raise SystemExit(pytest.main([__file__, "-q"]))
