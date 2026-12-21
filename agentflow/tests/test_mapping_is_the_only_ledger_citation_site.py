# -*- coding: utf-8 -*-
"""2026-12-21 口径统一：台账引用只在 MAPPING。

正文（main.tex 及其 `\\input` 的可达分节，含 `%` 注释）出现 stmt:/exp:/rel:/
lit:/eval:/doc: ⇒ `body_citations` 非空（closing 判红）；mapping-appendix.tex /
MAPPING.json / MAPPING.md 是唯一落点，记在 `mapping_citations`。
"""
from __future__ import annotations

import json

from agentflow import closing as CL
from agentflow import papermapping as PM


def _pkg(tmp_path, main_text, files=None):
    pkg = tmp_path / "out" / "package"
    pkg.mkdir(parents=True)
    (pkg / "main.tex").write_text(main_text, encoding="utf-8")
    for name, text in (files or {}).items():
        (pkg / name).write_text(text, encoding="utf-8")
    return tmp_path


def test_body_citations_include_inputs_comments_and_visible_ledger_rows(tmp_path):
    main = ("% Ledger anchors: stmt:000019\n"
            "\\documentclass{article}\n\\begin{document}\n"
            "\\input{sec2}\n\\appendix\n\\input{mapping-appendix}\n\\end{document}\n")
    sec2 = ("% not a citation here\n"
            "\\section{Results}\n"
            "\\noindent\\textit{Ledger rows of this section: \\texttt{exp:000001}}\n")
    mapping = "% MAPPING appendix\n\\section{Mapping}\nstmt:000001 exp:000001\n"
    root = _pkg(tmp_path, main, {"sec2.tex": sec2, "mapping-appendix.tex": mapping})
    got = CL.paper_body_ledger_reading(root)
    assert got["checked"] is True, got
    assert got["body_files"] == ["main.tex", "sec2.tex"], got
    assert "mapping-appendix.tex" in got["mapping_files"], got
    assert got["body_citations"] == ["stmt:000019", "exp:000001"], got
    assert got["mapping_citations"] == ["stmt:000001", "exp:000001"], got


def test_clean_body_with_mapping_only_citations_reads_as_ok(tmp_path):
    main = ("\\documentclass{article}\n\\begin{document}\n"
            "\\section{Results}\n结果见正文散文。\n"
            "\\appendix\n\\input{mapping-appendix}\n\\end{document}\n")
    mapping = "stmt:000019, exp:000001, lit:000017, rel:000001\n"
    root = _pkg(tmp_path, main, {"mapping-appendix.tex": mapping})
    got = CL.paper_body_ledger_reading(root)
    assert got["checked"] is True, got
    assert got["body_citations"] == [], got
    assert got["mapping_citations"] == ["stmt:000019", "exp:000001", "lit:000017", "rel:000001"], got
    # MAPPING.json 里的引用也算 MAPPING 落点（不在正文）。
    (tmp_path / "out" / "package" / "MAPPING.json").write_text(
        '{"rows": [{"stmt": "stmt:000042"}]}', encoding="utf-8")
    got2 = CL.paper_body_ledger_reading(root)
    assert "MAPPING.json" in got2["mapping_files"], got2
    assert "stmt:000042" in got2["mapping_citations"], got2
    assert got2["body_citations"] == [], got2


def test_paper_citations_take_mapping_rows_as_the_ledger_site(tmp_path):
    """G 的 mapping 判据：MAPPING 行本身就是"这篇论文引了台账"的声明，正文零记号不再算 orphan。"""
    main = ("\\documentclass{article}\n\\begin{document}\n"
            "\\section{Results}\n正文散文，不含内部编号。\n\\end{document}\n")
    root = _pkg(tmp_path, main, {})
    row = {"kind": "definition", "label": "def:k3factor", "env_no": 1,
           "ledger_id": "stmt:000028", "proof_no": 1, "file": "",
           "citation_loc_reason": "internal definition; ledger row is a registered concept"}
    (tmp_path / "out" / "package" / "MAPPING.json").write_text(
        json.dumps({"rows": [row]}), encoding="utf-8")
    cites = PM.paper_citations(root, include_mapping=True)
    got = [(c["prefix"], c["code"], c["source"]) for c in cites]
    assert ("stmt", "000028", "mapping") in got, got
    rows, bad = PM.parse_rows(json.loads(
        (tmp_path / "out" / "package" / "MAPPING.json").read_text(encoding="utf-8")))
    assert not bad, bad
    problems = PM._paper_citation_problems(
        rows, cites, {"statements": [{"stmt_id": "000028"}], "experiments": []},
        root, [])
    assert problems == [], problems
