# -*- coding: utf-8 -*-
"""回归：论文体例/结构写前门（2026-12-21 成文复盘）。

钉住四类真机缺陷：定义晚于定理、未使用引理、重复证明步骤、台账元话语。
这些是 H 会放过、但读者一眼能看到的论文质量问题；写口在落任何映射字节前拒绝。
"""
from __future__ import annotations

import pathlib

import pytest

from agentflow import papermapping as PM


CLEAN = r"""
\section{Definitions}
\begin{definition}[A]\label{def:a} A is a thing.\end{definition}
\begin{theorem}\label{thm:main} Every thing works.\end{theorem}
\begin{proof}
(1) By Definition~\ref{def:a}, the thing exists.
(2) Checking the two cases (i) and (ii) separately gives the conclusion.
\end{proof}
"""


def _bad() -> str:
    return (
        "\\section{Intro}\n"
        "This result was registered elsewhere in this project.\n"
        "\\begin{theorem}\\label{thm:x} If $A$ then $B$.\\end{theorem}\n"
        "\\begin{proof}\n"
        "(1) " + "Assume the hypothesis and expand the definition carefully. " * 4 + "\n"
        "(2) " + "Assume the hypothesis and expand the definition carefully. " * 4 + "\n"
        "\\end{proof}\n"
        "\\begin{lemma}\\label{lem:unused} This lemma is not invoked in the proofs below.\\end{lemma}\n"
        "\\begin{proof}\n(1) It is immediate.\n\\end{proof}\n"
        "\\begin{theorem}\\label{thm:y} A second main result.\\end{theorem}\n"
        "\\begin{proof}\n(1) It follows from Theorem~\\ref{thm:x}.\n\\end{proof}\n"
        "\\begin{definition}[Late]\\label{def:late} Defined after a theorem.\\end{definition}\n"
    )


def test_clean_paper_has_no_quality_problems():
    assert PM.paper_quality_problems(CLEAN) == []


def test_bad_paper_names_each_quality_defect():
    got = "\n".join(PM.paper_quality_problems(_bad()))
    assert "def:late" in got and "排在第一个定理类环境之后" in got, got
    assert "lem:unused" in got and "从未被任何 \\ref 引用" in got, got
    assert "几乎重复" in got, got
    assert "registered elsewhere in this project" in got, got
    assert "is not invoked in the proofs" in got, got


def test_write_package_refuses_before_any_mapping_bytes(tmp_path, monkeypatch):
    root = tmp_path / "ws"
    pkg = root / "out" / "package"
    pkg.mkdir(parents=True)
    (pkg / "main.tex").write_text(_bad(), encoding="utf-8")
    monkeypatch.setattr(PM, "synthesize_experiment_rows", lambda *a, **k: [])
    with pytest.raises(PM.PaperQualityError) as exc:
        PM.write_package(root, [])
    assert "论文体例/结构红线未过" in str(exc.value)
    assert not (pkg / PM.MAPPING_JSON_NAME).exists()
    assert not (pkg / PM.MAPPING_MD_NAME).exists()
