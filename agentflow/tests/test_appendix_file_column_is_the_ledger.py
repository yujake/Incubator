# -*- coding: utf-8 -*-
"""附录最后一列（File）：证明稿路径由台账给，模型写的 `main.tex` 不采用。

真机 `paper-rewrite-4`（2026-12-03）现场：`MAPPING.json` 22 行里 `file` 全写成了
`main.tex`，附录就整列指向论文自己 —— 而"这一条的证明在哪一份稿"是台账的事实
（`statements.manuscripts[证明号]`），与 `reviewed` 同一把尺：写侧现算，模型手写的
值不采用。

判据（业主 2026-12-03「表的最后一列为什么没指向稿文件」）：

a 台账记了稿 ⇒ 附录印那份稿的完整相对路径；
b 定义行（台账没有稿）⇒ 退回 `MAPPING.json` 的 `file`（不许编一个路径）；
c 台账读不成 ⇒ 也退回 `file`（三态：不是"没有稿"）；
d 反真空：把 `_ledger_proof_files` 打桩成空字典 ⇒ 附录整列回到 `main.tex`；
e 列宽合计仍是 0.90，且 Env 列宽到装得下 `definition`（0.13）。
"""

from __future__ import annotations

import json
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from agentflow import papermapping as PM  # noqa: E402


def _workspace(tmp_path: pathlib.Path, rows: list[dict]) -> pathlib.Path:
    (tmp_path / "data").mkdir(parents=True)
    (tmp_path / "data" / "statements.json").write_text(
        json.dumps({"rows": rows}, ensure_ascii=False), encoding="utf-8")
    pkg = tmp_path / "out" / "package"
    pkg.mkdir(parents=True)
    (pkg / "main.tex").write_text("\\documentclass{article}\n", encoding="utf-8")
    return tmp_path


def _row(ledger_id: str, file: str = "main.tex", **kw) -> PM.Row:
    return PM.Row(kind=kw.pop("kind", "lemma"), label=kw.pop("label", "lem:x"),
                  env_no=kw.pop("env_no", 1), ledger_id=ledger_id,
                  proof_no=kw.pop("proof_no", 1), file=file, **kw)


def test_a_the_ledger_path_wins_over_the_model_written_file(tmp_path):
    root = _workspace(tmp_path, [
        {"stmt_id": "000011", "manuscripts": {"1": "manuscripts/F/f-proof-000001.md"}},
    ])
    proof_files = PM._ledger_proof_files(root)
    assert proof_files == {"000011": "manuscripts/F/f-proof-000001.md"}
    cell = PM._appendix_file_cell(_row("stmt:000011"), proof_files)
    assert cell == "manuscripts/F/f-proof-000001.md", cell

    tex = PM.render_appendix([_row("stmt:000011")], project_root=root, language="en")
    assert "f-proof-000001" in tex, tex


def test_b_a_statement_without_a_manuscript_falls_back_to_file(tmp_path):
    root = _workspace(tmp_path, [
        {"stmt_id": "000000", "manuscripts": {}},
    ])
    proof_files = PM._ledger_proof_files(root)
    cell = PM._appendix_file_cell(_row("stmt:000000", kind="definition"), proof_files)
    assert cell == "main.tex", cell


def test_c_an_unreadable_ledger_falls_back_to_file(tmp_path):
    # 没有 data/statements.json：台账读不成（三态里的 unknown，不是"没有稿"）
    pkg = tmp_path / "out" / "package"
    pkg.mkdir(parents=True)
    proof_files = PM._ledger_proof_files(tmp_path)
    assert proof_files == {}
    assert PM._appendix_file_cell(_row("stmt:000011"), proof_files) == "main.tex"


def test_d_without_the_fill_the_column_is_back_to_the_model_value(tmp_path, monkeypatch):
    root = _workspace(tmp_path, [
        {"stmt_id": "000011", "manuscripts": {"1": "manuscripts/F/f-proof-000001.md"}},
    ])
    monkeypatch.setattr(PM, "_ledger_proof_files", lambda _root: {})
    tex = PM.render_appendix([_row("stmt:000011")], project_root=root, language="en")
    assert "f-proof-000001" not in tex, tex
    assert "main.tex" in tex, tex


def test_e_the_columns_still_fit_and_the_env_column_holds_definition():
    assert abs(sum(PM.APPENDIX_COLUMN_WIDTHS) - 0.90) < 1e-9, PM.APPENDIX_COLUMN_WIDTHS
    assert PM.APPENDIX_COLUMN_WIDTHS[0] >= 0.13, PM.APPENDIX_COLUMN_WIDTHS


def test_f_the_helpers_are_read_only(tmp_path):
    root = _workspace(tmp_path, [
        {"stmt_id": "000011", "manuscripts": {"1": "manuscripts/F/f-proof-000001.md"}},
    ])
    before = {p: p.stat().st_mtime_ns for p in root.rglob("*") if p.is_file()}
    PM._ledger_proof_files(root)
    PM.render_appendix([_row("stmt:000011")], project_root=root, language="en")
    after = {p: p.stat().st_mtime_ns for p in root.rglob("*") if p.is_file()}
    assert before == after


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
