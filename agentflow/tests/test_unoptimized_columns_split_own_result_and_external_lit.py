# -*- coding: utf-8 -*-
"""判据（G3，2026-12-02）：把“欠优化”拆成两栏并对齐 —— own_result vs external_lit。

## 缺口（audit-gates G17/G35）

真机 `projects/paper-rewrite-3`：候选面 163 条，`statements_unoptimized` 是 14
（证明份口径）。163 里有 139 条是 `external_lit`（文献抽来的）—— 它们不该算“欠优化”
（那是 B 对自己产出的义务），于是“一个数”让继承工作区上的 B 撞上一坨不属于它的欠账。

## 判据

（a）候选面按来源拆两栏：`columns.own_result` / `columns.external_lit`，
      两栏之和 == `count`；`pending_own_result` == own_result 那一栏。
（b）真机现值：`paper-rewrite-3` 上 24 + 139 == 163（只读；工作区不在 ⇒ 这一格没对象）。
（c）作业面（证明份）也按来源拆：14 份 own_result、0 份 external_lit，且
      `proofs_total == washed_count + count + hard_to_prove_count`（口径能对上）。
（d）反真空：把 `_optimization_columns` 打桩成“只给一个总数” ⇒ 拆栏判据必红。
"""
from __future__ import annotations

import pathlib
import sys

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import conftest  # noqa: E402

from agentflow import closing as CL  # noqa: E402
from agentflow.store import Store  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[2]
STOCK = ROOT / "projects" / "paper-rewrite-3"


def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    conftest.add_literature(st, "000004", title="夹具文献")
    return st


def _put(st: Store, *, sid: str, origin: str, kind: str = "concept",
         proof_text: str = "") -> dict:
    extra: dict = {}
    if origin == "external_lit":
        extra["source_lit_id"] = "000004"
    return conftest.seed_statement_row(
        st, stmt_id=sid, kind=kind, origin=origin,
        statement_full=f"命题（{sid}）：夹具。", proof_text=proof_text, **extra)


def _column_problems(reading: dict) -> list[str]:
    """拆栏判据：两栏存在、各自数得清、和 == 总数、own 栏 == pending_own_result。"""
    problems: list[str] = []
    columns = dict(reading.get("columns") or {})
    own = dict(columns.get("own_result") or {})
    ext = dict(columns.get("external_lit") or {})
    if not own or not ext:
        problems.append(f"没有拆出 own_result / external_lit 两栏：{sorted(columns)}")
        return problems
    for key, one in (("own_result", own), ("external_lit", ext)):
        if not isinstance(one.get("count"), int):
            problems.append(f"{key} 栏没有 count：{one!r}")
        if "what" not in one or not str(one.get("what") or "").strip():
            problems.append(f"{key} 栏没说明它数什么：{one!r}")
    total = sum(int(dict(v).get("count") or 0) for v in columns.values())
    if total != int(reading.get("count") or 0):
        problems.append(f"两栏之和 {total} != 候选总数 {reading.get('count')}：{columns}")
    by_origin = dict(reading.get("by_origin") or {})
    if int(own.get("count") or 0) != int(by_origin.get("own_result") or 0):
        problems.append(f"own_result 栏 {own.get('count')} != by_origin "
                        f"{by_origin.get('own_result')}")
    if int(own.get("count") or 0) != int(reading.get("pending_own_result") or 0):
        problems.append("pending_own_result 不等于 own_result 栏（口径又分家了）")
    if own.get("should_optimize") is not True or ext.get("should_optimize") is not False:
        problems.append("两栏的 should_optimize 不对（own 该优化 / external 不该算欠优化）")
    return problems


def test_a_candidates_are_split_into_two_origin_columns(tmp_path: pathlib.Path) -> None:
    """（a）1 条 own_result + 1 条 external_lit ⇒ 两栏各 1、和 == 2。"""
    st = _ws(tmp_path)
    _put(st, sid="000001", origin="own_result")
    _put(st, sid="000002", origin="external_lit")
    got = CL.statements_optimization_candidates(st)
    assert _column_problems(got) == [], "\n".join(_column_problems(got))
    assert (got["columns"]["own_result"]["count"],
            got["columns"]["external_lit"]["count"]) == (1, 1), got["columns"]
    assert got["pending_own_result"] == 1, got
    assert "不算欠优化" in got["reason"], got["reason"]


def test_b_the_stock_workspace_reads_24_plus_139_equals_163() -> None:
    """（b）真机现值：paper-rewrite-3 候选 163 = own_result 24 + external_lit 139。"""
    if not STOCK.is_dir():
        pytest.skip("存量工作区不在本机 ⇒ 这一格没查成（不是「数字对了」）")
    st = Store(STOCK)
    got = CL.statements_optimization_candidates(st)
    assert got["checked"] is True, got
    assert got["count"] == 163, got
    assert got["columns"]["own_result"]["count"] == 24, got["columns"]
    assert got["columns"]["external_lit"]["count"] == 139, got["columns"]
    assert _column_problems(got) == [], "\n".join(_column_problems(got))
    # 两栏之和 == 总数（现场求值，不是拿常量拼的）
    assert (got["columns"]["own_result"]["count"]
            + got["columns"]["external_lit"]["count"]
            + got["columns"]["unattributed"]["count"]) == got["count"]


def test_c_the_proof_face_splits_by_origin_and_reconciles(tmp_path: pathlib.Path) -> None:
    """（c）作业面：own_result 的一份没洗进 own 栏；`proofs_total` 能与洗过数对上。"""
    st = _ws(tmp_path)
    _put(st, sid="000001", origin="own_result", kind="theorem",
         proof_text="1. 由定义直接得到。\n2. 由 1 得结论。")
    _put(st, sid="000002", origin="external_lit", kind="concept")
    got = CL.statements_unoptimized_reading(st)
    assert got["checked"] is True, got
    assert got["count"] == 1, got
    assert got["columns"]["own_result"]["count"] == 1, got["columns"]
    assert got["columns"]["external_lit"]["count"] == 0, got["columns"]
    assert (int(got["proofs_total"])
            == int(got["washed_count"]) + int(got["count"])
            + int(got["hard_to_prove_count"])), got
    assert "另一个分母" in got["reason"], got["reason"]


def test_d_anti_vacuum_folding_back_to_one_number_goes_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """（d）反真空：把拆栏改成“只给一个总数” ⇒ 拆栏判据必红。"""
    st = _ws(tmp_path)
    _put(st, sid="000001", origin="own_result")
    _put(st, sid="000002", origin="external_lit")

    def _one_number(by_origin):  # noqa: ANN001
        return {"total": {"count": sum(int(v or 0) for v in by_origin.values()),
                          "what": "只给一个总数", "should_optimize": False}}

    monkeypatch.setattr(CL, "_optimization_columns", _one_number)
    got = CL.statements_optimization_candidates(st)
    assert _column_problems(got), "拆栏被折回一个数，判据仍绿 ⇒ 它是真空的"
