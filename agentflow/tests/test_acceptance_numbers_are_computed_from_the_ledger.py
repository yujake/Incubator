# -*- coding: utf-8 -*-
"""判据（R1，2026-12-02）：`ACCEPTANCE.md` 上的统计数字必须 == 台账现算。

## 缺口（真机 paper-rewrite-2，audit-readings R1）

表上写着"依赖边 86 条"（两处），盘上 `dependencies` 是 125 条；而
`acceptance_numbers_reading` 只认得 tex/pdf/数值实验三种形状 ⇒ 这张表一个数字都
认不出来，返回 `checked=False`。于是一个已知会错的数字从收工读数里溜过去。

## 判据

（a）表上那几格（依赖边 / 命题数 / 概念行 / 各表行数）与台账现算不一致 ⇒ 报 drift；
      `refresh_acceptance_numbers` 把表改成现算值，再读 ⇒ `drift == []`、`checked=True`
      （不是 `checked=False`）。
（b）机械比对必须真的在比：改台账 ⇒ `disk` 跟着变；把表写错 ⇒ 报 drift（不是永远绿）。
（c）三态：台账读不到 ⇒ `refresh` 在该格写"没查成"（不保留旧值），
      `reading` 把该格记 `unknown` —— 不是 drift，也不是一致。
（d）反真空：把 `acceptance_disk_numbers` 冻成常数 ⇒ 台账再变表也不动（(a) 必红）。
"""
from __future__ import annotations

from pathlib import Path

import pytest

from agentflow import closing as CL
from agentflow import schema as S
from agentflow.store import Store

import conftest

TABLE = """# 验收表（夹具）

| 名称 | 结论 | 读数 |
|---|---|---|
| R5 看 | 成立 | `analysis_reports` 一行：依赖边 86 条、命题级边 5 条 |
| R4 想 | 成立 | `kind=concept` 定义行 10 条 |
| P9 | 算或造 | 数值实验 2 条在册 |
| 附 | 论文包 | `main.tex` 111 B / `main.pdf` 222 B |

## 读数取数处

- 依赖边：`data/dependencies.json`（86 条，status 全 closed）
"""


def _ws(tmp_path: Path) -> Store:
    st = Store(tmp_path)
    st.init()
    pkg = tmp_path / "out" / "package"
    pkg.mkdir(parents=True, exist_ok=True)
    (pkg / "main.tex").write_bytes(b"x" * 111)
    (pkg / "main.pdf").write_bytes(b"y" * 222)
    (pkg / "ACCEPTANCE.md").write_text(TABLE, encoding="utf-8")
    # 125 条依赖边（真机 paper-rewrite-2 的现值）
    with st.tx("dependencies", actor="fixture") as tx:
        for i in range(125):
            tx.upsert("dependencies", {
                "dep_id": f"{i:06d}", "kind": "definition",
                "used_by": f"stmt:{i % 29:06d}", "status": "closed",
                "label": f"夹具 {i}", "source_stmt_id": f"{i % 29:06d}",
                "created_at": "2026-01-01T00:00:00+00:00"})
    # 29 条命题（10 概念 + 19 非概念）
    for i in range(29):
        conftest.seed_statement_row(
            st, stmt_id=f"{i:06d}",
            kind=("concept" if i < 10 else "lemma"), origin="own_result",
            statement_full=f"命题（{i:06d}）：夹具。", proof_text="")
    with st.tx("experiments", actor="fixture") as tx:
        for i in range(3):
            tx.upsert("experiments", S.Experiment(
                experiment_id=f"{i:06d}", claim="夹具", claim_key="fixture",
                method="numeric", evidence_kind="cross_check",
                result="supports", negation_kind="not_proved").to_dict())
    return st


def test_a_the_acceptance_numbers_are_the_ledger_numbers(tmp_path: Path) -> None:
    """（a）表上的 86/2 与盘上的 125/3 不一致 ⇒ drift；refresh 后 == 台账且 checked=True。"""
    st = _ws(tmp_path)
    read0 = CL.acceptance_numbers_reading(st)
    assert read0["checked"] is True, read0          # 不是旧形态的 checked=False
    cells = {d["cell"] for d in read0["drift"]}
    assert {"dependencies", "experiments"} <= cells, read0["drift"]
    assert read0["disk"]["dependencies"] == 125, read0["disk"]
    # 概念行 10 == 台账 10（这一格本来就对，不许被报成 drift）
    assert "statements_concept" in read0["compared"], read0["compared"]

    ref = CL.refresh_acceptance_numbers(st)
    assert ref["checked"] is True and ref["changed"] is True, ref
    text = (tmp_path / CL.ACCEPTANCE_HUMAN_REL).read_text(encoding="utf-8")
    assert "依赖边 125 条" in text, text
    assert "dependencies.json`（125 条" in text, text
    assert "数值实验 3 条" in text, text
    assert "依赖边 86 条" not in text, text

    read1 = CL.acceptance_numbers_reading(st)
    assert read1["checked"] is True and read1["drift"] == [], read1
    assert "dependencies" in read1["compared"], read1["compared"]


def test_b_the_compare_really_follows_the_ledger(tmp_path: Path) -> None:
    """（b）机械比对真的在比：台账变了 ⇒ disk 变；表又写错 ⇒ 立刻报 drift。"""
    st = _ws(tmp_path)
    assert CL.refresh_acceptance_numbers(st)["changed"] is True
    before = CL.acceptance_numbers_reading(st)["disk"]["dependencies"]
    with st.tx("dependencies", actor="fixture") as tx:
        tx.upsert("dependencies", {
            "dep_id": "999999", "kind": "definition", "used_by": "stmt:000009",
            "status": "closed", "label": "新增", "source_stmt_id": "000009", "created_at": "2026-01-01T00:00:00+00:00"})
    read = CL.acceptance_numbers_reading(st)
    assert read["disk"]["dependencies"] == before + 1, read["disk"]
    assert {d["cell"] for d in read["drift"]} == {"dependencies"}, read["drift"]
    # 再对齐 ⇒ 绿
    assert CL.refresh_acceptance_numbers(st)["changed"] is True
    assert CL.acceptance_numbers_reading(st)["drift"] == []


def test_c_an_unreadable_ledger_writes_unknown_not_the_old_number(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """（c）三态：`dependencies` 读不到 ⇒ 表上那格写"没查成"，不保留 86。"""
    st = _ws(tmp_path)
    path = tmp_path / CL.ACCEPTANCE_HUMAN_REL
    real_rows = st.rows

    def _rows(table: str):
        if table == "dependencies":
            raise RuntimeError("夹具：依赖表读不出来")
        return real_rows(table)

    monkeypatch.setattr(st, "rows", _rows)
    ref = CL.refresh_acceptance_numbers(st)
    assert ref["checked"] is True, ref
    assert "dependencies" in ref["unknown_cells"], ref
    text = path.read_text(encoding="utf-8")
    assert "依赖边 没查成 条" in text, text
    assert "依赖边 86 条" not in text, "台账读不到却把旧值留在表上 —— 正是三态要防的假"
    read = CL.acceptance_numbers_reading(st)
    assert "dependencies" in read["unknown"], read
    assert all(d["cell"] != "dependencies" for d in read["drift"]), read["drift"]
    # 恢复台账 ⇒ 再对齐，变回真数字
    monkeypatch.setattr(st, "rows", real_rows)
    assert CL.refresh_acceptance_numbers(st)["changed"] is True
    read2 = CL.acceptance_numbers_reading(st)
    assert read2["drift"] == [] and read2["unknown"] == [], read2
    assert read2["disk"]["dependencies"] == 125, read2["disk"]


def test_e_the_write_port_refreshes_the_table_at_landing_time(tmp_path: Path) -> None:
    """（e）「落表时」的落点：写 `out/package/ACCEPTANCE.md` 的写口收口会按台账改数字。

    `fs.write` / `fs.edit` 写完调用 `_refresh_acceptance_table`；非验收表路径
    一个字节都不动。这里直接调那个收口（不经过 fs 的成文门），证明"落表时"有真实现。
    """
    from agentflow.tools import fs_tools as FT

    st = _ws(tmp_path)
    path = tmp_path / CL.ACCEPTANCE_HUMAN_REL
    path.write_text(TABLE, encoding="utf-8")
    ctx = FT.FsContext(root=tmp_path, store=st)
    FT._refresh_acceptance_table(ctx, "out/package/ACCEPTANCE.md")
    text = path.read_text(encoding="utf-8")
    assert "依赖边 125 条" in text and "数值实验 3 条" in text, text
    assert "依赖边 86 条" not in text, text
    # 非验收表路径：一个字节都不动（收口只认这一份）
    other = tmp_path / "notes" / "x.md"
    other.parent.mkdir(parents=True, exist_ok=True)
    other.write_text(TABLE, encoding="utf-8")
    before = other.read_text(encoding="utf-8")
    FT._refresh_acceptance_table(ctx, "notes/x.md")
    assert other.read_text(encoding="utf-8") == before


def test_d_anti_vacuum_freezing_the_source_keeps_old_numbers(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """（d）反真空：把 `acceptance_disk_numbers` 冻成常数 ⇒ 台账再变，表也不动。"""
    st = _ws(tmp_path)
    frozen = CL.acceptance_disk_numbers(st)
    monkeypatch.setattr(CL, "acceptance_disk_numbers", lambda *a, **kw: dict(frozen))
    assert CL.refresh_acceptance_numbers(st)["changed"] is True   # 先对齐到冻结读数
    with st.tx("dependencies", actor="fixture") as tx:
        tx.upsert("dependencies", {
            "dep_id": "999999", "kind": "definition", "used_by": "stmt:000009",
            "status": "closed", "label": "新增", "source_stmt_id": "000009", "created_at": "2026-01-01T00:00:00+00:00"})
    got = CL.refresh_acceptance_numbers(st)
    assert got["changed"] is False, got
    text = (tmp_path / CL.ACCEPTANCE_HUMAN_REL).read_text(encoding="utf-8")
    assert "依赖边 126 条" not in text, "写死的读数跟着台账动了 ⇒ 反真空失败"

