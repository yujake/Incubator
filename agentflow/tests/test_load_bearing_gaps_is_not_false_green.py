# -*- coding: utf-8 -*-
"""承重命题「稿与签」那张表：读不到工作区时不许假绿（2026-11-28，缺陷 ④）。

真机读数（`projects/sunflower-digest-3`）：调用方只传 `project_root`、没传
`workspace_root`，而那一趟的台账不在 `project_root` 下 ⇒ `load_bearing_gaps` 给出
`checked=True` / `rows=0` / `gaps=0`，读起来就是"这篇论文的承重命题一条都不缺稿"。
业主口径（2026-11-26）：「承重命题必须有证明稿」，而这一格假绿的代价正是"该派 D 补材料的那几条
永远不会被派"。

判据两向：读不到 ⇒ `checked=False`（并在 why 里说清为什么）；读得到 ⇒ `checked=True`
且 `workspace_root_source` 如实记"explicit / default"。
"""
from __future__ import annotations

import pathlib

from agentflow import papermapping as PM


def _tex(root: pathlib.Path) -> None:
    package = root / "out" / "package"
    package.mkdir(parents=True, exist_ok=True)
    (package / PM.PC.TEX_NAME).write_text(
        "\\begin{document}\n\\begin{theorem}\\label{thm:a}某条定理。\\end{theorem}\n"
        "\\end{document}\n", encoding="utf-8")


def test_a_wrong_project_root_is_not_a_clean_sheet(tmp_path):
    """负控：没有任何台账、正文也读不到 ⇒ checked=False（不是"没有缺口"）。"""
    empty = tmp_path / "not-a-workspace"
    empty.mkdir()
    got = PM.load_bearing_gaps(empty)
    assert got["checked"] is False, got
    assert "没查成" in str(got["why"]), got["why"]
    assert got["gaps"] == [], got


def test_a_defaulted_workspace_root_is_named_in_the_reading(tmp_path):
    """读数要能回答"这一份是怎么找到台账的"：没给 workspace_root 时如实记 default。"""
    root = tmp_path / "ws"
    root.mkdir()
    _tex(root)
    got = PM.load_bearing_gaps(root)
    assert got.get("workspace_root_source") in ("default", "explicit"), got
    assert got["workspace_root_source"] == "default", got


def test_an_explicit_workspace_root_is_named_too(tmp_path):
    """正控：显式给了 workspace_root ⇒ 读数记 explicit（且这一趟 checked 由内容决定）。"""
    project = tmp_path / "proj"
    ws = tmp_path / "ws"
    project.mkdir()
    ws.mkdir()
    _tex(project)
    got = PM.load_bearing_gaps(project, workspace_root=ws)
    assert got["workspace_root_source"] == "explicit", got
    # 正文里有环境、台账读不到 ⇒ 这一条要进 unreadable（不是被静默丢掉）
    assert got["checked"] is True, got
    assert got["unreadable"], got


def test_the_early_return_is_what_keeps_the_reading_honest(tmp_path, monkeypatch):
    """反真空：把"两处都读不到"的早退摘掉 ⇒ 又回到 checked=True / rows=0 的假绿。"""
    empty = tmp_path / "not-a-workspace"
    empty.mkdir()
    assert PM.load_bearing_gaps(empty)["checked"] is False

    real = PM._judge_load_bearing
    monkeypatch.setattr(PM, "_judge_load_bearing",
                        lambda cand, known, workspace: {"rows": 0, "items": [],
                                                        "gaps": [], "complete": 0,
                                                        "unreadable": [], "mismatches": [],
                                                        "checked_rows": 0})
    # 早退仍在 ⇒ 仍然不是假绿
    assert PM.load_bearing_gaps(empty)["checked"] is False
    monkeypatch.setattr(PM, "_judge_load_bearing", real)
