# -*- coding: utf-8 -*-
"""verify 对 `dependencies.source_stmt_id` 的两条审计读数：闭合要核在册、悬空要说对字段。

## 现场（orchestration 审计 #6 / #8）

- #6：`schema.Dependency.validate` 把 `source_stmt_id` 列为 `closed` 的第四种合法来源，
  写侧 `register_dependency` 也核它在册；但 `verify._check_5` 的 closed 分支此前只核
  `source_lit_id` / `source_experiment_id` / `source_doc_id(+claim)`，只有
  `source_stmt_id` 的行落到 `dep_ok += 1`，审计把它们读成 closed 且 0 条 error。
- #8：`dependency_use.used_by_reading` 把 `used_by`（counts）与 `source_stmt_id`
  （source_counts）分开数；`verify._check_dependency_use_points` 此前只写 counts，
  且把 source 悬空也拼成 "`used_by=...` 挂在一个不存在的使用点上" —— 读 checked
  的人看到 0 条悬空、读 warning 的人看到归错字段的一条。
"""
from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from conftest import TS, sync_counters  # noqa: E402
from agentflow import schema as S  # noqa: E402
from agentflow.store import Store  # noqa: E402
from agentflow.verify import verify_all  # noqa: E402


def _store(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


def _put(st: Store, table: str, row) -> None:
    row.validate()
    with st.tx(table, actor="test") as tx:
        tx.upsert(table, row.to_dict())
    sync_counters(st)


def _stmt(st: Store, stmt_id: str = "000000") -> None:
    _put(st, "statements", S.Statement(
        stmt_id=stmt_id, origin="own_result", kind="theorem", label="引理 A",
        statement_full="设 G 是有限群；则引理 A 成立。", proof_text="Proof. ...",
        quote_reason="夹具：自产结果", status="active", created_at=TS))


def _dep(st: Store, dep_id: str, *, status: str, source_stmt_id: str | None,
         used_by: str = "stmt:000000") -> None:
    row = S.Dependency(
        dep_id=dep_id, used_by=used_by, kind="prior_art", label="夹具依赖",
        status=status, source_stmt_id=source_stmt_id,
        status_reason=("夹具：未闭合" if status == "dangling" else ""),
        created_at=TS)
    _put(st, "dependencies", row)


# ============================================================ #6 closed 来源必须核在册

def test_a_closed_source_stmt_that_is_in_the_ledger_is_clean(tmp_path: pathlib.Path) -> None:
    """正控：closed 依赖的 source_stmt_id 在 statements 里 ⇒ 不报 dangling_dep。"""
    st = _store(tmp_path)
    _stmt(st)
    _dep(st, "000000", status="closed", source_stmt_id="000000")
    rep = verify_all(st)
    assert [i for i in rep.errors if i.code == "dangling_dep"] == [], [
        i.to_dict() for i in rep.issues]
    assert rep.checked["dependencies_closed"] == 1, rep.checked


def test_a_closed_source_stmt_missing_from_the_ledger_is_a_dangling_dep(
        tmp_path: pathlib.Path) -> None:
    """负控：closed 依赖只有 source_stmt_id 且它不在册 ⇒ error dangling_dep（不是只 warning）。"""
    st = _store(tmp_path)
    _stmt(st)
    _dep(st, "000000", status="closed", source_stmt_id="000042")
    rep = verify_all(st)
    hits = [i for i in rep.issues if i.code == "dangling_dep"]
    assert len(hits) == 1, [i.to_dict() for i in rep.issues]
    assert hits[0].level == "error" and hits[0].row_id == "000000", hits[0].to_dict()
    assert "source_stmt_id=000042" in hits[0].message, hits[0].message
    assert rep.checked["dependencies_closed"] == 0, rep.checked


# ============================================================ #8 source 悬空要说对字段、计入读数

def test_a_dangling_source_stmt_is_counted_and_named_as_source_not_used_by(
        tmp_path: pathlib.Path) -> None:
    """负控：used_by 在册、source_stmt_id 悬空 ⇒ warning 说 source_stmt_id，计数含这条悬空。"""
    st = _store(tmp_path)
    _stmt(st)
    _dep(st, "000000", status="dangling", source_stmt_id="000042",
         used_by="stmt:000000")
    rep = verify_all(st)
    hits = [i for i in rep.issues if i.code == "dangling_dependency_used_by"]
    assert len(hits) == 1, [i.to_dict() for i in rep.issues]
    msg = hits[0].message
    assert "source_stmt_id='000042'" in msg, msg
    assert "used_by='000042'" not in msg, msg
    assert "不存在的使用点" not in msg, msg
    # source 悬空与 used_by 都计入同一组读数：used_by（在册=1）+ source（悬空=1）。
    assert rep.checked["dependency_used_by_ok"] == 1, rep.checked
    assert rep.checked["dependency_used_by_dangling"] == 1, rep.checked


def test_the_used_by_side_still_says_used_by(tmp_path: pathlib.Path) -> None:
    """反真空：used_by 自己悬空时仍按 used_by 记（不能把两类混成一句）。"""
    st = _store(tmp_path)
    _stmt(st)
    _dep(st, "000000", status="dangling", source_stmt_id=None, used_by="stmt:9999")
    rep = verify_all(st)
    hits = [i for i in rep.issues if i.code == "dangling_dependency_used_by"]
    assert len(hits) == 1, [i.to_dict() for i in rep.issues]
    assert "used_by='stmt:9999'" in hits[0].message, hits[0].message
    assert rep.checked["dependency_used_by_dangling"] == 1, rep.checked
    assert rep.checked["dependency_used_by_ok"] == 0, rep.checked
