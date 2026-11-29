# -*- coding: utf-8 -*-
"""把写好的正文编成 PDF：`agentflow.papercompile` + `doc.paper_compile`（批 R72）。

## 这一条判的是什么（旧路退场之后）

业主 2026-10-13 裁定逐字：「paper_package 里那些东西都是古早废案了，我们要智能体写文章」，并选定范围 A（整条 `paper_package` 路退场：一个动作 + 五件工具 + 收工门一格 +
三个模块）。现在只剩一件事：正文由智能体自己写进 `out/package/main.tex`，框架把它编成 `main.pdf`并留一份回执（`.docstring` 与逐条理由见 `draft/117`）。判据分四组：

1. 三态不许折平：`not_applicable`（还没写正文）/ `unknown`（没引擎、超时、
这一次没编出 PDF）/ `computed`（这一趟拿到 PDF）；
2. 两栏不互相冒充：本机 MiKTeX 会写完 PDF 却以 `0xC0000409` 退出 ⇒ 产物
（`pages` / `pdf_bytes` / `pdf_fresh`）与引擎退出码分开读；
3. 回执是"这份 PDF 是不是盘上这份正文编的"的唯一读数：改了正文不重编 ⇒
`receipt_matches_tex()` 回 `False`（那不是"没编过"，也不是"没查成"）；
4. 失败要带着为什么：引擎自己说的话（stdout / stderr 尾巴）随读数回来 ——
旧路 `G.paper_package` 失败时只回一句"脚本不在盘上"，那一课不随旧路退场而失效（`draft/116` §4）。

夹具（假引擎 + 造正文）只有一处：`tests/paperfixture.py`。它不碰 `main.tex`（真机血案：生成器整份重写正文，把 G 改的那一段抹掉，`draft/37` §1.1）。
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import shutil

import pytest

import paperfixture as FX
from agentflow import papercompile as PC
from agentflow.tools import build_registry

ALL_ENGINES_MISSING = not any(shutil.which(e) for e in PC.ENGINES)


# ============================================================ 一、三态（模块层）


def test_the_public_helpers_read_what_they_say(tmp_path: pathlib.Path):
    """`package_dir` / `file_digest` / `read_receipt` 三个公开函数各有直接判据。

    为什么单列这一条：发布门的 `coverage` 子门按"这个函数名在 `tests/` 里出现过"读
    "有没有直接测试"（`tools/coverage_zero_test.py` 的口径）—— 少了它，这三个会被读成
    "零直接测试"，于是要么去豁免表里加一行、要么这条门红。直接判它们本身更省事，也更真。
    """
    root = tmp_path / "projects/p1"
    tex = FX.write_paper(root)
    assert PC.package_dir(root) == root / "out" / "package", PC.package_dir(root)
    assert PC.file_digest(tex) == hashlib.sha256(tex.read_bytes()).hexdigest()
    # 读不到的文件不编哈希（空串就是"读不到"）
    assert PC.file_digest(root / "nope.tex") == ""
    receipt, why = PC.read_receipt(root)
    assert receipt is None and PC.RECEIPT_NAME in why, (receipt, why)


def test_a_project_without_tex_is_not_applicable(tmp_path: pathlib.Path):
    """还没写正文 ⇒ `not_applicable`（合法初态），不是失败、也不是"没查成"。"""
    got = PC.compile_paper(tmp_path / "projects/p1")
    assert got["tri"] == "not_applicable" and got["ok"] is False, got
    assert got["runs"] == 0 and got["exit_codes"] == [], got
    assert "还没有可编的正文" in got["reason"], got["reason"]


def test_a_compile_writes_a_receipt_that_matches_the_tex(tmp_path: pathlib.Path):
    """正控：假引擎编一遍 ⇒ `computed`，回执在盘上且对得上盘上这份正文。"""
    got = FX.compiled_project(tmp_path / "projects/p1")
    assert got["tri"] == "computed" and got["ok"] is True, got
    assert got["pdf_fresh"] is True, got
    assert got["exit_codes"] == [0, 0], got  # 两遍（LaTeX 的交叉引用要跑两遍）
    receipt = json.loads(pathlib.Path(got["receipt_path"]).read_text(encoding="utf-8"))
    assert receipt["tex_sha256"] == hashlib.sha256(
        (PC.package_dir(tmp_path / "projects/p1") / PC.TEX_NAME).read_bytes()).hexdigest(), receipt
    assert receipt["written_by"].startswith("agentflow.papercompile"), receipt
    assert PC.receipt_matches_tex(tmp_path / "projects/p1")[0] is True


def test_editing_the_tex_makes_the_pdf_stale(tmp_path: pathlib.Path):
    """改了正文不重编 ⇒ 回执说的还是旧那一份正文（`False`，不是 `None`）。

    这一条是整条退场的落点：收工门那一格判的就是它（"这份 PDF 是盘上这份正文编的吗"）。
    """
    root = tmp_path / "projects/p1"
    FX.compiled_project(root)
    FX.write_paper(root, FX.MINIMAL_TEX + "\nExtra paragraph the PDF does not know about.\n")
    fresh, why = PC.receipt_matches_tex(root)
    assert fresh is False, (fresh, why)
    assert "旧" in why and "重编" in why, why


def test_a_missing_receipt_is_unknown_not_stale(tmp_path: pathlib.Path):
    """回执读不到 ⇒ `None`（判不了）。"没查成"不许折成"漂了"，也不许折成"对得上"。"""
    root = tmp_path / "projects/p1"
    FX.compiled_project(root)
    (PC.package_dir(root) / PC.RECEIPT_NAME).unlink()
    fresh, why = PC.receipt_matches_tex(root)
    assert fresh is None and PC.RECEIPT_NAME in why, (fresh, why)


def test_a_corrupt_receipt_is_unknown(tmp_path: pathlib.Path):
    """回执坏了（不是 JSON）同样判 `None`：坏文件不是"漂了"的证据。"""
    root = tmp_path / "projects/p1"
    FX.compiled_project(root)
    (PC.package_dir(root) / PC.RECEIPT_NAME).write_text("{ 不是 JSON", encoding="utf-8")
    fresh, why = PC.receipt_matches_tex(root)
    assert fresh is None and "读不出来" in why, (fresh, why)


# ============================================================ 二、两栏（产物 / 退出码）


def test_a_nonzero_exit_that_still_wrote_the_pdf_is_computed(tmp_path: pathlib.Path):
    """引擎非 0 退出但写完了 PDF（本机 MiKTeX 的真实形态）⇒ `computed`，两栏都如实带上。

    这就是第二次 T2 的 `exit_codes=[3221226505, 3221226505]` + `pages=3` 那一档：
    判据是产物，不是退出码；但退出码也不许被抹掉。
    """
    root = tmp_path / "projects/p1"
    FX.write_paper(root)
    engine = FX.fake_engine(root / "_engine", exit_code=1, stderr="MiKTeX: post-mortem crash\n")
    with FX.use_engine(engine):
        got = PC.compile_paper(root)
    assert got["tri"] == "computed" and got["ok"] is True, got
    assert got["exit_codes"] == [1, 1], got
    assert got["pdf_fresh"] is True and got["pdf_bytes"], got
    assert "退出码 1" in got["reason"], got["reason"]


def test_an_engine_that_writes_nothing_is_unknown_and_keeps_the_old_pdf(tmp_path: pathlib.Path):
    """引擎这次什么都没产 ⇒ `unknown` + `pdf_fresh=False`。

    盘上那份上一次编的 PDF 不许当成本次读数（旧路的口径含糊处：只看文件在不在）。
    同时不删旧 PDF（编译失败不该顺手毁掉上一份能看的稿子）。
    """
    root = tmp_path / "projects/p1"
    first = FX.compiled_project(root)
    old_pdf = pathlib.Path(first["pdf"])
    assert old_pdf.is_file()
    engine = FX.fake_engine(root / "_engine2", exit_code=2, writes_pdf=False,
                            stdout="", stderr="! LaTeX Error: something is wrong\n")
    with FX.use_engine(engine):
        got = PC.compile_paper(root)
    assert got["tri"] == "unknown" and got["ok"] is False, got
    assert got["pdf_fresh"] is False, got
    assert got["pages"] is None and got["pdf_bytes"] is None, got
    assert old_pdf.is_file(), "失败的那一次不许把上一份 PDF 删掉"


def test_a_missing_engine_is_unknown_not_a_crash(tmp_path: pathlib.Path):
    """引擎名字不存在 ⇒ `unknown`（不是异常逃出去，也不是 `computed`）。"""
    root = tmp_path / "projects/p1"
    FX.write_paper(root)
    with FX.use_engine(root / "_nope" / "no-such-engine"):
        got = PC.compile_paper(root)
    assert got["tri"] == "unknown" and got["ok"] is False, got
    assert got["exit_codes"] == [-1], got
    assert "no-such-engine" in got["reason"] or "FileNotFoundError" in got["reason"], got["reason"]


# ============================================================ 三、失败要带着为什么


def test_the_engine_tail_is_carried_when_the_compile_fails(tmp_path: pathlib.Path):
    """编不过时读数里带着引擎自己说的话（stdout / stderr 尾巴）。

    这一条是旧路那一课的延续：`t3e` 那趟 `G.paper_package` 只回一句"脚本不在盘上"，
    而脚本的 stderr 当时就在手边（`draft/116` §4）。LaTeX 把错误印在 stdout 上
    （`.log` 的转录），所以两栏都留。
    """
    root = tmp_path / "projects/p1"
    FX.write_paper(root)
    engine = FX.fake_engine(root / "_engine", exit_code=1, writes_pdf=False,
                            stdout="! Undefined control sequence.\n", stderr="engine: giving up\n")
    with FX.use_engine(engine):
        got = PC.compile_paper(root)
    assert got["tri"] == "unknown", got
    assert "Undefined control sequence" in got["engine_stdout_tail"], got["engine_stdout_tail"]
    assert "giving up" in got["engine_stderr_tail"], got["engine_stderr_tail"]


def test_the_receipt_on_disk_carries_the_engine_tail(tmp_path: pathlib.Path):
    """回执也留一份引擎的话：事后读盘的人（H / 收工门 / 人）不必重跑才能知道为什么。"""
    root = tmp_path / "projects/p1"
    FX.write_paper(root)
    engine = FX.fake_engine(root / "_engine", exit_code=3, writes_pdf=False,
                            stderr="engine: out of memory\n")
    with FX.use_engine(engine):
        PC.compile_paper(root)
    receipt = json.loads((PC.package_dir(root) / PC.RECEIPT_NAME).read_text(encoding="utf-8"))
    assert "out of memory" in receipt["stderr_tail"], receipt
    assert receipt["pdf_fresh"] is False and receipt["exit_codes"] == [3, 3], receipt


# ============================================================ 四、工具面与权限面


def _seed_a_document(workspace: pathlib.Path) -> None:
    """给这一份论文落一行 `documents`（`doc.paper_compile` 的门，2026-11-04 裁定）。"""
    import json as _json

    from agentflow import schema as _S

    row = {"doc_id": "000000", "kind": "note", "title": "论文正文的稿件行",
           "markdown_path": "documents/000000.md",
           "sections": [{"heading": "结论", "body": "正文结论。"}],
           "claims": [{"claim_id": "claim-1", "text": "正文结论。",
                       "citations": ["stmt:000000"], "evidence_kind": "heuristic",
                       "section": "结论"}],
           "open_problems": [], "status": "accepted", "review_rounds": 0,
           "review_verdict": "成立", "created_at": "2026-11-04T15:00:00+08:00",
           "created_by": "agent-G"}
    path = workspace / "data" / str(_S.TABLES["documents"]["file"])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_json.dumps({"schema_version": 2, "rows": [row]}, ensure_ascii=False),
                    encoding="utf-8")


def _seed_a_document(workspace: pathlib.Path) -> None:
    """给这一份论文落一行 `documents`（`doc.paper_compile` 的门，2026-11-04 裁定）。"""
    import json as _json

    from agentflow import schema as _S

    row = {"doc_id": "000000", "kind": "note", "title": "论文正文的稿件行",
           "markdown_path": "documents/000000.md",
           "sections": [{"heading": "结论", "body": "正文结论。"}],
           "claims": [{"claim_id": "claim-1", "text": "正文结论。",
                       "citations": ["stmt:000000"], "evidence_kind": "heuristic",
                       "section": "结论"}],
           "open_problems": [], "status": "accepted", "review_rounds": 0,
           "review_verdict": "成立", "created_at": "2026-11-04T15:00:00+08:00",
           "created_by": "agent-G"}
    path = workspace / "data" / str(_S.TABLES["documents"]["file"])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_json.dumps({"schema_version": 2, "rows": [row]}, ensure_ascii=False),
                    encoding="utf-8")


def _registry(tmp_path: pathlib.Path):
    return build_registry(workspace_root=str(tmp_path)).registry


def test_only_g_gets_the_compile_tool(tmp_path: pathlib.Path):
    """权限面：只有 G 拿得到 `doc.paper_compile`（写盘 + 起子进程那一档）；M / H 没有。"""
    reg = _registry(tmp_path)
    assert "doc.paper_compile" in [s.name for s in reg.for_role("G")], "G 的工具面上没有它"
    for role in ("M", "H"):
        names = [s.name for s in reg.for_role(role)]
        assert "doc.paper_compile" not in names, f"{role} 不该拿到编译工具：{names}"
    spec = reg.get("doc.paper_compile")
    assert spec.side_effect == "write_local" and spec.declared_external == "exec", (
        spec.side_effect, spec.declared_external)
    # 旧路的四条工具一个都不许残留在任何角色的工具面上
    gone = {"doc.paper_render", "doc.paper_build", "doc.paper_anchor", "doc.paper_state"}
    for role in ("G", "H", "M"):
        assert not (gone & {s.name for s in reg.for_role(role)}), role


def test_the_tool_separates_no_source_from_compile_failed(tmp_path: pathlib.Path):
    """工具层三态：没正文 ⇒ `paper_no_source`；编不出来 ⇒ `paper_compile_failed`。"""
    reg = _registry(tmp_path)
    project = tmp_path / "projects/p1"
    project.mkdir(parents=True)
    res = reg.call("doc.paper_compile", role="G", project="projects/p1")
    assert not res.ok and res.meta.get("kind") == "paper_no_source", (res.error, res.meta)
    assert res.meta.get("tri") == "not_applicable", res.meta

    FX.write_paper(project)
    _seed_a_document(tmp_path)
    engine = FX.fake_engine(project / "_engine", exit_code=1, writes_pdf=False,
                            stderr="boom\n")
    with FX.use_engine(engine):
        res2 = reg.call("doc.paper_compile", role="G", project="projects/p1")
    assert not res2.ok and res2.meta.get("kind") == "paper_compile_failed", (res2.error, res2.meta)
    assert "boom" in str(res2.meta.get("engine_stderr_tail")), res2.meta


def test_the_tool_compiles_a_written_paper(tmp_path: pathlib.Path):
    """工具层正控：正文写好、假引擎在 ⇒ `ok=True`，回执落盘且对得上。"""
    reg = _registry(tmp_path)
    project = tmp_path / "projects/p1"
    FX.write_paper(project)
    _seed_a_document(tmp_path)
    engine = FX.fake_engine(project / "_engine")
    with FX.use_engine(engine):
        res = reg.call("doc.paper_compile", role="G", project="projects/p1")
    assert res.ok, (res.error, res.meta)
    assert res.data["tri"] == "computed" and res.data["pdf_fresh"] is True, res.data
    assert PC.receipt_matches_tex(project)[0] is True


def test_the_tool_refuses_a_project_outside_the_workspace(tmp_path: pathlib.Path):
    """越界的 `project` 一律拒（工具层要起子进程、还把 cwd 设成它 ⇒ 不许放宽）。"""
    reg = _registry(tmp_path)
    for bad in ("../elsewhere", str(tmp_path), "projects/not-on-disk"):
        res = reg.call("doc.paper_compile", role="G", project=bad)
        assert not res.ok and res.meta.get("kind") == "bad_project", (bad, res.error, res.meta)


# ============================================================ 五、编译日志里的警告进读数面
#
# 2026-11-26（GTOOL-HARD）：真论文的 `main.log` 里有 21 处 Overfull（正文 1 处 7.47pt、
# 渲染出来的附录表 20 处、最宽 18.93pt），而 `doc.paper_compile` 的 `problems` 是空的 ——
# 它只记框架自己的故障，一个字都没读过 `main.log`。读者看得见的问题不许只躺在日志里。

_LOG_WITH_WARNINGS = r"""This is pdfTeX, Version 3.141592653
(./main.tex
LaTeX Font Info:    External font `cmex10' loaded
Overfull \hbox (7.47093pt too wide) in paragraph at lines 283--285
[]\OT1/cmr/m/it/10.95 if ev-ery co-or-di-nate is ad-mis-si-ble
[1] [2] (mapping-appendix.tex
Underfull \hbox (badness 10000) in paragraph at lines 11--11
[]
Overfull \hbox (11.5979pt too wide) in paragraph at lines 11--11
[]\OT1/cmr/m/n/10 Exhaustion
Overfull \hbox (18.92888pt too wide) in paragraph at lines 18--18
[]\OT1/cmr/m/n/10 Experiment
)
LaTeX Warning: Reference `ghost' on page 2 undefined on input line 42.
Output written on main.pdf (10 pages, 300133 bytes).
"""


def _write_log(project_root: pathlib.Path, text: str) -> pathlib.Path:
    path = PC.package_dir(project_root) / "main.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def test_read_tex_warnings_folds_the_log_into_file_and_line(tmp_path: pathlib.Path) -> None:
    """日志 ⇒ `[{kind, file, line, detail}]`：Overfull 归到它当时在读的那份 `.tex`。"""
    pkg = tmp_path / "out" / "package"
    pkg.mkdir(parents=True, exist_ok=True)
    (pkg / "main.log").write_text(_LOG_WITH_WARNINGS, encoding="utf-8", newline="\n")
    entries, why = PC.read_tex_warnings(pkg)
    assert why == "", why
    by_kind: dict[str, list[dict]] = {}
    for item in entries:
        by_kind.setdefault(item["kind"], []).append(item)
    assert [x["file"] for x in by_kind["overfull"]] == [
        "main.tex", "mapping-appendix.tex", "mapping-appendix.tex"], by_kind["overfull"]
    assert [x["line"] for x in by_kind["overfull"]] == [283, 11, 18]
    # `(mapping-appendix.tex` 之后的 `)` 把"当前文件"还给 main.tex ⇒ 悬空引用归 main.tex
    assert by_kind["undefined_reference"][0]["file"] == "main.tex"
    assert by_kind["undefined_reference"][0]["line"] == 42


def test_an_overfull_box_in_the_log_lands_in_problems_with_file_and_line(
        tmp_path: pathlib.Path) -> None:
    """正控：编完之后 `problems` 里必须有 `out/package/<file>:<line>` 的 Overfull 读数。"""
    root = tmp_path / "projects/p1"
    _write_log(root, _LOG_WITH_WARNINGS)
    got = FX.compiled_project(root)
    assert got["tri"] == "computed" and got["ok"] is True, got
    joined = "\n".join(got["problems"])
    assert "out/package/main.tex:283" in joined, joined
    assert "mapping-appendix.tex" in joined and "18.93pt" in joined, joined
    assert "undefined_reference" in joined and "main.tex:42" in joined, joined
    assert "underfull" in joined, joined


def test_a_clean_log_leaves_problems_empty(tmp_path: pathlib.Path) -> None:
    """负控：日志里一条警告都没有 ⇒ `problems` 必须是空的（不许把"零命中"报成问题）。"""
    root = tmp_path / "projects/p1"
    _write_log(root, "(./main.tex\n[1]\nOutput written on main.pdf (1 page).\n)\n")
    got = FX.compiled_project(root)
    assert got["problems"] == [], got["problems"]


def test_a_missing_log_is_not_folded_into_no_warnings(tmp_path: pathlib.Path) -> None:
    """三态：`main.log` 读不到 ⇒ `problems` 里必须说"这一档没查成"（不是"没有警告"）。"""
    root = tmp_path / "projects/p1"
    got = FX.compiled_project(root)  # 假引擎不写 main.log
    assert any("没查成" in p and "main.log" in p for p in got["problems"]), got["problems"]


def test_negative_control_dropping_the_warning_vocabulary_silences_the_log(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空：把 `LOG_WARNING_KINDS` 摘空 ⇒ 同一份带警告的日志必须回绿。"""
    pkg = tmp_path / "out" / "package"
    pkg.mkdir(parents=True, exist_ok=True)
    (pkg / "main.log").write_text(_LOG_WITH_WARNINGS, encoding="utf-8", newline="\n")
    assert PC.read_tex_warnings(pkg)[0], "夹具前提：没摘词表时读得出来"
    monkeypatch.setattr(PC, "LOG_WARNING_KINDS", ())
    assert PC.read_tex_warnings(pkg)[0] == [], (
        "把警告词表摘空之后仍然读出了警告 ⇒ 这条判据测的不是词表")


# ============================================================ 六、真引擎（有就编一遍）


@pytest.mark.skipif(ALL_ENGINES_MISSING, reason="本机 PATH 上没有 LaTeX 引擎")
def test_a_real_engine_compiles_the_minimal_paper(tmp_path: pathlib.Path,
                                                  monkeypatch: pytest.MonkeyPatch):
    """真引擎冒烟：装了 LaTeX 就真编一份出来（假引擎那一组判不了"框架内置编译真的能跑"）。

    页数 >= 1 是产物的读数；退出码单列（MiKTeX 收尾崩溃那一档在本机真实存在）。
    """
    monkeypatch.delenv(PC.ENGINE_ENV, raising=False)
    root = tmp_path / "projects/p1"
    FX.write_paper(root)
    got = PC.compile_paper(root, timeout_sec=300.0)
    assert got["tri"] == "computed" and got["ok"] is True, got
    assert (got["pages"] or 0) >= 1, got
    assert PC.receipt_matches_tex(root)[0] is True, got


# ============================================================ 六、产物归属（ARTIFACTS.jsonl）

def test_the_compiled_pdf_is_registered_as_an_owned_artifact(tmp_path: pathlib.Path):
    """编出来的 PDF 是构建产物 ⇒ 台账里有一条，sha 与盘上（与回执里的）一致。"""
    from agentflow import artifacts as A

    project = tmp_path / "projects/p1"
    FX.write_paper(project)
    _seed_a_document(tmp_path)
    engine = FX.fake_engine(project / "_engine")
    with FX.use_engine(engine):
        got = PC.compile_paper(project)
    assert got["tri"] == "computed" and got["pdf_fresh"] is True, got
    rel = "out/package/main.pdf"
    rows = [r for r in A.read_ledger(project)[0] if r.get("path") == rel]
    assert rows, f"{rel} 没有进产物台账（unowned）"
    assert rows[-1]["sha256"] == A.sha256_of(project / rel)
    assert int(rows[-1]["bytes"] or 0) == int(got.get("pdf_bytes") or 0), (rows[-1], got)
    assert rows[-1]["kind"] == "paper-pdf"
    assert rows[-1]["producer"] == "agentflow.papercompile"
    receipt = PC.read_receipt(project)[0] or {}
    assert receipt.get("pdf_sha256") == rows[-1]["sha256"], (receipt.get("pdf_sha256"),
                                                             rows[-1]["sha256"])


def test_the_old_pdf_is_not_registered_as_this_rounds_product(tmp_path: pathlib.Path):
    """盘上那份旧 PDF 不是这一趟写的 ⇒ 不许登记成"这一趟的产物"（与 `pdf_fresh` 同一纪律）。"""
    from agentflow import artifacts as A

    project = tmp_path / "projects/p1"
    FX.write_paper(project)
    (PC.package_dir(project)).mkdir(parents=True, exist_ok=True)
    (PC.package_dir(project) / PC.PDF_NAME).write_bytes(b"%PDF-1.4 old\n")
    engine = FX.fake_engine(project / "_engine", writes_pdf=False, exit_code=1,
                            stderr="boom\n")
    with FX.use_engine(engine):
        got = PC.compile_paper(project)
    assert got["pdf_fresh"] is False, got
    assert [r for r in A.read_ledger(project)[0] if r.get("path") == "out/package/main.pdf"] == []


def test_stubbing_the_recorder_makes_the_pdf_registration_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch):
    """反真空：`artifacts.record` 不写 ⇒ 同一条读不到归属；PDF 本身照样编出来。"""
    from agentflow import artifacts as A

    project = tmp_path / "projects/p1"
    FX.write_paper(project)
    _seed_a_document(tmp_path)
    engine = FX.fake_engine(project / "_engine")
    monkeypatch.setattr(A, "record", lambda *a, **k: {})
    with FX.use_engine(engine):
        got = PC.compile_paper(project)
    assert got["pdf_fresh"] is True and (project / "out/package/main.pdf").is_file(), got
    assert [r for r in A.read_ledger(project)[0] if r.get("path") == "out/package/main.pdf"] == []
