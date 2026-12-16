# -*- coding: utf-8 -*-
"""判据：A 的委托报告返回的 rel_path 必须是盘上真存在的那一份（manuscripts/A/a-report-*）。

2026-12-16 只读审计（prompt-abcd 第 1 条）：write_report / _write_report_snapshot 的
`rel_path` 仍按旧目录拼 `work/A/<name>` —— 实测 `(root / rel_path).is_file()` 为 False，
而 `path` 指向 `manuscripts/A/a-report-000000.md`。提示词与 lit.admit_all 示例也照旧教
`work/A/lit-<rid>.md`。
"""
from __future__ import annotations

import pathlib
import sys

SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from agentflow import litstage as LS  # noqa: E402
from agentflow.store import Store     # noqa: E402


def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


def test_write_report_draft_and_final_rel_path_is_the_real_file(tmp_path: pathlib.Path) -> None:
    st = _ws(tmp_path)
    for phase in ("draft", "final"):
        got = LS.write_report(st, "r-000001", phase=phase)
        rel = str(got.get("rel_path") or "")
        assert rel.startswith("manuscripts/A/a-report-"), (phase, got)
        assert (st.root / rel).is_file(), (phase, rel)


def test_write_report_submitted_snapshot_rel_path_is_the_real_file(tmp_path: pathlib.Path) -> None:
    st = _ws(tmp_path)
    got = LS.write_report(st, "r-000001", phase="submitted")
    rel = str(got.get("rel_path") or "")
    assert rel.startswith("manuscripts/A/a-report-") and rel.endswith(".submitted.md"), got
    assert (st.root / rel).is_file(), rel
