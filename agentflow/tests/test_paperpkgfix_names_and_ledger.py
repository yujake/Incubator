# -*- coding: utf-8 -*-
"""PAPER-PKG-FIX 的四条判据（`draft/201` A-2）：编译日志 · 验收目标表 · 空台账 · 附录片段。

每条判据都按"先红后绿 + 反真空"写：正控证明修完之后读数对；反真空证明把修法退回旧形态
时同一条读数会红（否则"判据绿"与"判据没接上"在输出上完全一样）。

口径来源：`temp/paperpkg/REPORT.md` 的 M1 / M10 / M11 / B2；业主 2026-11-22 的口径是
治本：旧名不兼容、不双读；论文包必须建立在工作区台账上；附录只写片段。
"""
from __future__ import annotations

import json
import pathlib

import pytest

import paperfixture as FX
from agentflow import closing as CL
from agentflow import papercompile as PC
from agentflow import papermapping as PM
from agentflow import researchbase as RB
from agentflow import wellformed as WF
from agentflow.wellformed import paperpackage as WPP
from agentflow.conductor import calling_as
from agentflow.store import Store
from agentflow.tools import build_registry

BODY_TEX = ("\\documentclass{article}\n"
            "\\begin{document}\nTheorem 1.5 states that the walk converges.\n"
            "\\end{document}\n")


# ============================================================ a：一次编译一份日志

def _log_problems(log: pathlib.Path) -> list[str]:
    """读一份编译日志：`pass 1` 只能出现一次，末行必须与盘上产物一致。"""
    if not log.is_file():
        return [f"日志不在盘上：{log}"]
    lines = log.read_text(encoding="utf-8").splitlines()
    problems: list[str] = []
    if sum(1 for line in lines if "pass 1" in line) != 1:
        problems.append("`pass 1` 不是恰好一次 ⇒ 这份日志不是「一次编译」")
    if any("pass 3" in line for line in lines):
        problems.append("出现了 `pass 3` ⇒ 日志被多次编译拼接")
    if not lines or not lines[-1].startswith("result: "):
        problems.append("末行不是 `result: {...}` ⇒ 读的人拿不到与产物一致的结论")
        return problems
    payload = json.loads(lines[-1][len("result: "):])
    if payload.get("pdf_fresh"):
        pdf = log.parent / str(payload["pdf"])
        if not pdf.is_file():
            problems.append("末行说 pdf_fresh=true 而盘上没有 main.pdf")
        else:
            if payload.get("pdf_bytes") != pdf.stat().st_size:
                problems.append("末行的 pdf_bytes 与盘上 main.pdf 不一致")
            if payload.get("pages") != PC._page_count(pdf):  # noqa: SLF001
                problems.append("末行的 pages 与盘上 main.pdf 不一致")
    elif payload.get("pages") is not None or payload.get("pdf_bytes") is not None:
        problems.append("末行说没编出 PDF，却给了页数/字节数")
    return problems


def test_a_a_single_compile_writes_one_log_that_matches_the_pdf(tmp_path: pathlib.Path):
    """正控：一次编译 ⇒ 一份 `compile-<ts>.log`（含两遍 pass），末行与 main.pdf 一致。"""
    root = tmp_path / "projects" / "p1"
    got = FX.compiled_project(root)
    assert got["tri"] == "computed", got
    log = pathlib.Path(got["compile_log"])
    assert log.is_file() and log.name.startswith(PC.LOG_PREFIX), got["compile_log"]
    assert _log_problems(log) == [], _log_problems(log)
    # 第二遍编译另起一份：第一份不被追加（旧 `compile.log` 的形态正是追加）。
    first = log.read_text(encoding="utf-8")
    got2 = FX.compiled_project(root)
    second = pathlib.Path(got2["compile_log"])
    assert second != log, "第二次编译复用了同一份日志（仍是「历次拼接」）"
    assert log.read_text(encoding="utf-8") == first, "第二次编译改写了第一份日志"


def test_a_the_old_append_shape_would_be_red(tmp_path: pathlib.Path):
    """反真空：把两次编译追加进同一个 `compile.log` ⇒ 同一条读数必红。"""
    legacy = tmp_path / "compile.log"
    body = ("===== pdflatex pass 1 =====\nlog\n===== pdflatex pass 2 =====\nlog\n"
            "result: " + json.dumps({"pdf_fresh": False, "pages": None,
                                     "pdf_bytes": None, "pdf": "main.pdf"}) + "\n")
    legacy.write_text(body + body, encoding="utf-8")
    problems = _log_problems(legacy)
    assert any("pass 1" in problem for problem in problems), problems


# ============================================================ b：验收目标表

def _seed_research_question(root: pathlib.Path) -> None:
    """一行 `research_questions`：让"缺验收表"这一档按研究型项目判。"""
    path = root / "data" / "research_questions.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["rows"] = [{"rq_id": "000000", "question": "夹具问题"}]
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")


def _checks_json(rows: list[dict]) -> str:
    return json.dumps({"checks": rows}, ensure_ascii=False)


def test_b_the_gate_reads_only_the_targets_name_and_rows_show_state(tmp_path: pathlib.Path):
    """正控：门只读 `ACCEPTANCE-TARGETS.json`；读数行自带 `got` / `state`。

    旧名那份同时留在盘上（且内容是坏的）⇒ 门不看它：不双读、不留旧名兜底。
    """
    root = pathlib.Path(tmp_path) / "ws"
    st = Store(root)
    st.init()
    _seed_research_question(root)
    pkg = root / "out" / "package"
    pkg.mkdir(parents=True)
    (pkg / "ACCEPTANCE-CHECKS.json").write_text(
        _checks_json([{"id": "OLD", "kind": "不存在的档", "min": 1}]), encoding="utf-8")
    (pkg / "ACCEPTANCE-TARGETS.json").write_text(
        _checks_json([{"id": "P1", "kind": "research_question_rows", "min": 1}]), encoding="utf-8")

    rep = CL.check_closing(st, project_dir=".", checks=("acceptance",))
    reading = rep.readings["acceptance"]
    assert reading["checks_file"].replace("\\", "/").endswith("ACCEPTANCE-TARGETS.json"), reading
    rows = reading["rows"]
    assert rows and all("got" in row and "state" in row for row in rows), rows
    # 整格可能因研究链覆盖面不全而 fail（这里只造了一行）；关键读数是「旧名那份坏行
    # 没有被读」——`acceptance_unknown_kind` 一条都不许出现。
    assert not [f for f in rep.findings if f.code == "acceptance_unknown_kind"], rep.findings


def test_b_reverting_the_name_makes_the_old_file_readable_again(tmp_path, monkeypatch):
    """反真空：把落点常量改回旧名 ⇒ 旧文件被读、新文件不被读（正控随之红）。"""
    root = pathlib.Path(tmp_path) / "ws"
    st = Store(root)
    st.init()
    _seed_research_question(root)
    pkg = root / "out" / "package"
    pkg.mkdir(parents=True)
    (pkg / "ACCEPTANCE-CHECKS.json").write_text(
        _checks_json([{"id": "OLD", "kind": "不存在的档", "min": 1}]), encoding="utf-8")
    (pkg / "ACCEPTANCE-TARGETS.json").write_text(
        _checks_json([{"id": "P1", "kind": "research_question_rows", "min": 1}]), encoding="utf-8")
    monkeypatch.setattr(CL, "ACCEPTANCE_TARGETS_NAME", "out/package/ACCEPTANCE-CHECKS.json")
    rep = CL.check_closing(st, project_dir=".", checks=("acceptance",))
    reading = rep.readings["acceptance"]
    assert reading["checks_file"].replace("\\", "/").endswith("ACCEPTANCE-CHECKS.json"), reading
    assert "acceptance_unknown_kind" in {f.code for f in rep.findings}, rep.findings


# ============================================================ c：空台账不许出稿

def _registry(st: Store):
    return build_registry(store=st, workspace_root=st.root).registry


def test_c_an_empty_ledger_refuses_the_paper_and_names_the_empty_tables(tmp_path: pathlib.Path):
    """正控：空台账 ⇒ `fs.write(out/package/main.tex)` 受控拒，拒信逐张点名空表。"""
    root = pathlib.Path(tmp_path) / "ws"
    st = Store(root)
    st.init()
    reg = _registry(st)
    with calling_as("t-paperpkg", "G"):
        res = reg.call("fs.write", role="G", path="out/package/main.tex", content=BODY_TEX)
    assert res.ok is False and res.meta.get("kind") == "no_evidence_chain", (res.error, res.meta)
    msg = str(res.error or "")
    assert "台账全空" in msg, msg
    assert "statements" in msg and "documents" in msg and "events.jsonl" in msg, msg
    assert not (root / "out" / "package" / "main.tex").exists(), "拒了却落了稿"


def test_c_an_old_paper_with_empty_ledger_is_named_by_the_wellformed_reading(
        tmp_path: pathlib.Path):
    """盘上已经躺着的旧包：有台账渲染物而台账全空 ⇒ `paper_without_ledger`（点名，不静默）。"""
    root = pathlib.Path(tmp_path) / "ws"
    Store(root).init()
    pkg = root / "out" / "package"
    (pkg / "tables").mkdir(parents=True)
    (pkg / "tables" / "negation.tex").write_text("表\n", encoding="utf-8")
    (pkg / PC.TEX_NAME).write_text(BODY_TEX, encoding="utf-8")
    got = WF.check_kind("paper_package", root)
    assert got.state == WF.MALFORMED, (got.state, got.findings)
    assert "paper_without_ledger" in {f.code for f in got.findings}, got.findings


def test_c_without_the_empty_ledger_reading_the_refusal_loses_its_diagnosis(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch):
    """反真空：把空台账读数打桩成"非空" ⇒ 拒信不再点名哪几张表是空的。"""
    root = pathlib.Path(tmp_path) / "ws"
    st = Store(root)
    st.init()
    monkeypatch.setattr(RB, "empty_ledger_reading",
                        lambda _store: {"checked": True, "is_empty": False, "counts": {},
                                        "empty_tables": [], "events_bytes": 0,
                                        "unreadable": [], "reason": ""})
    gate = RB.writing_gate(st)
    assert gate["refuse"] is True, gate
    assert "台账全空" not in str(gate["reason"]), gate["reason"]


# ============================================================ d：附录只写片段

def test_d_a_standalone_appendix_is_malformed_and_a_fragment_passes(tmp_path: pathlib.Path):
    """正控：整篇 `appendix.tex` ⇒ malformed（两条 code）；片段 + `\\input` ⇒ ok。"""
    root = pathlib.Path(tmp_path) / "ws"
    Store(root).init()
    pkg = root / "out" / "package"
    pkg.mkdir(parents=True)
    (pkg / PC.TEX_NAME).write_text(
        "\\documentclass{article}\n\\begin{document}\n\\input{appendix}\n\\end{document}\n",
        encoding="utf-8")
    (pkg / "appendix.tex").write_text(
        "\\documentclass{ctexart}\n\\begin{document}\n整篇附录\n\\end{document}\n",
        encoding="utf-8")
    bad = WF.check_kind("paper_package", root)
    assert bad.state == WF.MALFORMED, (bad.state, bad.findings)
    assert "appendix_is_standalone" in {f.code for f in bad.findings}, bad.findings
    # 改成片段（且正文里仍有 `\input{appendix}`）⇒ 这一条不再命中。
    (pkg / "appendix.tex").write_text("\\section{附录}\n片段。\n", encoding="utf-8")
    ok = WF.check_kind("paper_package", root)
    assert "appendix_is_standalone" not in {f.code for f in ok.findings}, ok.findings
    assert "appendix_not_input" not in {f.code for f in ok.findings}, ok.findings


def test_d_without_the_documentclass_needle_the_standalone_appendix_slips_through(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch):
    """反真空：把"整篇文档"的判据串打桩成永不命中 ⇒ 同一份整篇附录不再被点名。"""
    root = pathlib.Path(tmp_path) / "ws"
    Store(root).init()
    pkg = root / "out" / "package"
    pkg.mkdir(parents=True)
    (pkg / PC.TEX_NAME).write_text(
        "\\documentclass{article}\n\\begin{document}\n\\input{appendix}\n\\end{document}\n",
        encoding="utf-8")
    (pkg / "appendix.tex").write_text(
        "\\documentclass{ctexart}\n\\begin{document}\n整篇附录\n\\end{document}\n",
        encoding="utf-8")
    monkeypatch.setattr(WPP, "DOCUMENTCLASS", "@@never-in-this-file@@")
    got = WF.check_kind("paper_package", root)
    assert "appendix_is_standalone" not in {f.code for f in got.findings}, got.findings


def test_d_the_producer_refuses_to_write_a_whole_document_as_the_appendix(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch):
    """生产者硬不变量：渲染器若回了整篇文档，`write_appendix` 在落盘前就拒（不写半个字节）。"""
    root = pathlib.Path(tmp_path) / "ws"
    (root / "out" / "package").mkdir(parents=True)
    json_path, _md = PM.mapping_paths(root)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text('{"rows": []}\n', encoding="utf-8")
    monkeypatch.setattr(PM, "render_appendix",
                        lambda *_a, **_k: "\\documentclass{ctexart}\n整篇\n")
    with pytest.raises(ValueError, match="documentclass"):
        PM.write_appendix(root)
    assert not PM.appendix_path(root).exists(), "拒了却把整篇文档写成了附录"
