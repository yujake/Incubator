# -*- coding: utf-8 -*-
"""MIGRATION-LEFTOVER 判据：旧落点字面量在运行期代码里归零，落点全部走真身。

## 这一份判的是哪件事

落点迁移（2026-11-22）把三处目录改了口径 —— `out/package`（原 `out/paper`）、
`out/report`（原 `out/review`）、`out/exp-logs`（原 experiments 日志）。迁移做了一半时，
写者已经按新落点落盘，而读口/写闸还盯着旧目录：新落点上「门不生效」、旧目录里
「读数恒空」，两边都不会报错。这份判据钉的就是这一半：

- a：运行期代码里的 `out/paper` / `out/review` 字面量为 0（注释与 docstring 不算，
  它们记的是历史对照）；正控是同一批文件里新落点字面量的条数（不许靠"什么都没扫到"变绿）。
- b：五处落点各一条功能读数 —— `fs.write` 的论文层判定、`out/package` 这个论文包落点
  （2026-12-01 起不再有人往那里铺副本，所以这一格改钉"落点真身 + 建项目不再凭空造正文"）、
  M 的报告/状态报告缺省路径、`wellformed` 的验收表读口、`texaudit` 的缺省正文。
- c：反真空 —— 把任一处落点真身改回旧值，a / b 必红。

## 不在这一份里的三块（各有其主，别在这里补）

- `agent_prompts.py` / `agent_skills.py` / `specs/*`：p316 冻结的教法面，仍按旧口径
  教（`temp/fixpaper/REPORT.md` §4 已点名），归 B4 / p317。
- `webui/**`：页面读数（TAIL2）。
- `agent_loop.py` 的 `paper_package` 与 `_ensure_status_report` 的旧目录 glob：该文件
  归 GATE-SOURCE-FIX(102)，本路只出 patch 文本（见 `temp/migleftover/REPORT.md` §4）。
  所以静态扫描把它们排除；受控拒绝/退役读数那几句由下面 a 的第二、三条单独钉住。
"""

from __future__ import annotations

import ast
import pathlib
import sys
import warnings

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import papercompile as PC
from agentflow import projects as P
from agentflow import statusreport as SR
from agentflow import texaudit as TEX
from agentflow import wellformed as WF
from agentflow.conductor import calling_as
from agentflow.store import Store
from agentflow.tools import build_registry
from agentflow.tools import fs_tools as FT
from agentflow.tools import review_tools as RT

#: 运行期扫描面：`src/agentflow/**.py` 去掉冻结教法面与页面面（理由见模块 docstring）。
_SCAN_ROOT = _SRC / "agentflow"
_SKIP_FILES = {"agent_prompts.py", "agent_skills.py", "eguard.py", "manuscripts.py",
               # 归 GATE-SOURCE-FIX(102)：本路只出 patch，不落盘（见模块 docstring）。
               "cli.py", "agent_loop.py"}
_SKIP_DIRS = {"specs", "webui", "__pycache__"}

#: 退役落点（运行期代码里不许再出现）。
_OLD = ("out/paper", "out/review")
#: 新落点（正控：扫描面里必须真的在用）。
_NEW = ("out/package", "out/report")


# ---------------------------------------------------------------- a 的扫描器


def _norm(text: str) -> str:
    """路径归一：反斜杠折成正斜杠、统一小写（三种换写在这里一次抹平）。"""
    return text.replace("\\", "/").lower()


def _docstring_nodes(tree: ast.AST) -> set[int]:
    """模块 / 类 / 函数的第一条语句是字符串 ⇒ 那是 docstring，不是运行期字符串。"""
    out: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = getattr(node, "body", [])
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                    and isinstance(body[0].value.value, str):
                out.add(id(body[0].value))
    return out


def _div_tail(node: ast.AST) -> list[str]:
    """`base / "out" / "paper"` ⇒ `["out", "paper"]`（从右往左摊平，遇到非常量停）。"""
    parts: list[str] = []
    cur = node
    while isinstance(cur, ast.BinOp) and isinstance(cur.op, ast.Div):
        if isinstance(cur.right, ast.Constant) and isinstance(cur.right.value, str):
            parts.append(cur.right.value)
            cur = cur.left
        else:
            break
    parts.reverse()
    return parts


def _old_hits_in_source(source: str) -> list[tuple[int, str, str]]:
    """一段源码里的旧落点代码字符串：`[(行号, 原文, 形态)]`。

    四种形态都认（迁移可能以任一种形式回归）：整串字面量（含 f-string 片段）、
    相邻两个字符串（`("out", "paper")`）、路径除法链（`root / "out" / "paper"`）。
    docstring 不算 —— 注释与说明书里的旧路径是历史对照，不是落点。
    """
    with warnings.catch_warnings():
        # 被扫的源码里可能有 `"\d"` 这类旧式转义：那是被扫对象的写法，不是本判据的问题。
        warnings.simplefilter("ignore", DeprecationWarning)
        tree = ast.parse(source)
    docs = _docstring_nodes(tree)
    hits: list[tuple[int, str, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            low = _norm(node.value)
            for old in _OLD:
                if old in low and id(node) not in docs:
                    hits.append((node.lineno, node.value[:120], "string"))
                    break
        elif isinstance(node, ast.JoinedStr):
            joined = "".join(v.value for v in node.values
                             if isinstance(v, ast.Constant) and isinstance(v.value, str))
            low = _norm(joined)
            for old in _OLD:
                if old in low:
                    hits.append((node.lineno, joined[:120], "fstring"))
                    break
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
            tail = [_norm(p) for p in _div_tail(node)]
            for i in range(len(tail) - 1):
                pair = f"{tail[i]}/{tail[i + 1]}"
                if pair in _OLD:
                    hits.append((node.lineno, pair, "path-div"))
                    break
        if isinstance(node, (ast.Tuple, ast.List)):
            elts = node.elts
            for a, b in zip(elts, elts[1:]):
                if isinstance(a, ast.Constant) and isinstance(b, ast.Constant) \
                        and isinstance(a.value, str) and isinstance(b.value, str):
                    pair = f"{_norm(a.value)}/{_norm(b.value)}"
                    if pair in _OLD:
                        hits.append((node.lineno, pair, "adjacent"))
    return hits


def _scan_face_files() -> list[pathlib.Path]:
    out: list[pathlib.Path] = []
    for p in sorted(_SCAN_ROOT.rglob("*.py")):
        if p.name in _SKIP_FILES or any(part in _SKIP_DIRS for part in p.parts):
            continue
        out.append(p)
    return out


def _new_literal_count(files: list[pathlib.Path]) -> int:
    """代码字符串里新落点的条数（docstring 不算）。"""
    n = 0
    for p in files:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", DeprecationWarning)
                tree = ast.parse(p.read_text(encoding="utf-8"))
        except (OSError, SyntaxError, UnicodeDecodeError):
            continue
        docs = _docstring_nodes(tree)
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) \
                    and id(node) not in docs:
                low = _norm(node.value)
                if any(new in low for new in _NEW):
                    n += 1
    return n


# ---------------------------------------------------------------- 夹具


def _ws(tmp_path: pathlib.Path) -> tuple[Store, object, pathlib.Path]:
    """空工作区（零命题 / 零签）+ 按真机方式装配的工具面。"""
    root = tmp_path / "ws"
    st = Store(root)
    st.init()
    reg = build_registry(store=st, workspace_root=root).registry
    return st, reg, root


def _call(reg, role: str, tool: str, **params):
    with calling_as("t-migleftover", role):
        return reg.call(tool, role=role, **params)


# ---------------------------------------------------------------- a


def test_a_runtime_old_landing_literals_are_zero_and_the_new_one_is_positive():
    """a：扫描面里旧落点代码字符串 0 条；正控：新落点 >= 20 条（不是"没扫到"）。"""
    files = _scan_face_files()
    assert len(files) >= 100, f"扫描面只有 {len(files)} 个文件 ⇒ 根写错了，不能算绿"
    bad: list[str] = []
    for p in files:
        try:
            source = p.read_text(encoding="utf-8")
        except OSError:  # pragma: no cover - 读不到要如实红，不是跳过
            bad.append(f"{p}: 读不出来")
            continue
        for lineno, text, kind in _old_hits_in_source(source):
            bad.append(f"{p.relative_to(_SRC).as_posix()}:{lineno}  [{kind}] {text!r}")
    assert not bad, ("运行期代码里还有退役落点字面量（迁移只做了一半）：\n" + "\n".join(bad))
    new = _new_literal_count(files)
    assert new >= 20, f"新落点字面量只有 {new} 条 ⇒ 这条判据是真空的（扫不到东西也会绿）"


def test_a_the_retired_report_path_is_named_and_refused():
    """a：`out/review` 只作为"受控拒绝"出现 —— 缺省是 `out/report`，旧路径被认出来。"""
    from agentflow import cli

    assert cli.DEFAULT_REPORT_REL == "out/report/REPORT.md", cli.DEFAULT_REPORT_REL
    assert cli._is_retired_report_path("out/review/REPORT.md") is True
    assert cli._is_retired_report_path("out/report/REPORT.md") is False
    # 旧布局的相邻写法也算：反斜杠与重复分隔符不许漏判
    assert cli._is_retired_report_path("out\\review\\REPORT.md") is True
    assert cli._is_retired_report_path("out/review-notes/x.md") is False


def test_a_the_closing_gate_reads_acceptance_checks_from_the_new_landing(tmp_path):
    """a：`agent_loop.closing_gate_requirement` 的验收表信号读 `out/package`；
    旧目录只剩"退役读数"（`retired_acceptance_checks`），不许冒充"有表"。"""
    from agentflow import agent_loop as AL

    root = tmp_path / "ws"
    Store(root).init()
    loop = type("L", (), {"store": Store(root), "workspace_root": root})()

    (root / "out" / "package").mkdir(parents=True)
    (root / "out" / "package" / "ACCEPTANCE-TARGETS.json").write_text(
        '{"checks": []}\n', encoding="utf-8", newline="\n")
    got = AL.closing_gate_requirement(loop)
    assert got["acceptance_checks"] is True, got
    assert got["required"] is True, got
    assert got["retired_acceptance_checks"] is False, got

    (root / "out" / "package" / "ACCEPTANCE-TARGETS.json").unlink()
    (root / "out" / "paper").mkdir(parents=True)
    (root / "out" / "paper" / "ACCEPTANCE-TARGETS.json").write_text(
        '{"checks": []}\n', encoding="utf-8", newline="\n")
    got = AL.closing_gate_requirement(loop)
    assert got["acceptance_checks"] is False, got
    assert got["retired_acceptance_checks"] is True, got
    assert "旧目录有验收表" in got.get("retired_note", ""), got


# ---------------------------------------------------------------- b


def test_b_fs_write_guards_the_paper_body_at_the_new_landing(tmp_path):
    """b：零签 / 零地基 ⇒ 写 `out/package/main.tex` 受控拒；机器产物豁免；旧目录不再是论文层。"""
    _st, reg, root = _ws(tmp_path)
    body = "\\documentclass{article}\n\\begin{document}\n零签正文\n\\end{document}\n"

    refused = _call(reg, "G", "fs.write", path="out/package/main.tex", content=body)
    assert refused.ok is False, ("新落点上成文门不生效（旧字面量还没搬）", refused.to_dict())
    assert refused.meta.get("kind") == "no_evidence_chain", refused.meta
    assert not (root / "out" / "package" / "main.tex").exists(), "受控拒之后盘上不许有字节"

    checks = _call(reg, "M", "fs.write", path="out/package/ACCEPTANCE-TARGETS.json",
                   content='{"checks": []}')
    assert checks.ok is True, ("验收表不属于正文，不许被成文门挡住", checks.error)

    note = _call(reg, "G", "fs.write", path="notes/x.md", content="# 随手记\n")
    assert note.ok is True, note.error

    # 旧目录已经不是"论文层"：成文门不再按它判（它连落点都不是了，只作退役证据读）
    assert FT._is_paper_artifact("out/package/main.tex") is True
    assert FT._is_paper_artifact("out/paper/main.tex") is False


def test_b_creating_a_project_does_not_seed_a_manuscript(tmp_path):
    """b：论文包的落点真身仍是 `out/package`，但"建项目时顺手铺一份可改副本"这条路没了。

    2026-12-01 拆「审阅型项目」特化之前，这一格钉的是那条铺副本的入口把可改正文落在
    `out/package/main.tex`（不是退役的 `out/paper`）。铺副本这条路已按裁定删除 ⇒ 今天钉两端：
    ① 落点真身仍由 `papercompile.PACKAGE_REL` 算（`out/package`）；② 建一个工作区不会凭空
    出现正文（没有 `source/` 基线，也没有 `out/package/main.tex` 副本），用户丢进来的文件
    一个字节都不动。
    """
    proj = tmp_path / "proj"
    proj.mkdir()
    (proj / "用户丢进来的.pdf").write_bytes(b"%PDF-1.4 user dropped\n")
    before = (proj / "用户丢进来的.pdf").read_bytes()

    got = P.adopt_landing(proj, name="proj")

    assert got["created"] is True, got
    assert PC.package_dir(proj) == proj / "out" / "package", PC.package_dir(proj)
    assert not (proj / "out" / "package" / "main.tex").exists(), "建项目不再铺可改副本"
    assert not (proj / "out" / "paper").exists(), "旧落点不该被建出来"
    assert not (proj / "source").exists(), "只读基线随这套特化一起没了"
    assert (proj / "用户丢进来的.pdf").read_bytes() == before, "用户的文件一个字节都不许动"


def test_b_the_status_report_default_lands_in_out_report(tmp_path):
    """b：M 的报告缺省落点 `out/report`（状态报告的两个文件同目录），旧 `out/review` 不写。"""
    root = tmp_path / "ws"
    Store(root).init()
    md, js = SR.status_report_paths(root, stamp="20261122-1800")
    assert md.parent == root / "out" / "report", md
    assert js.parent == root / "out" / "report", js
    assert md.name == "STATUS-20261122-1800.md" and js.suffix == ".json"

    _report, md2, js2 = SR.write_status_report(Store(root), root, stamp="20261122-1801")
    assert md2.is_file() and js2.is_file()
    assert md2.parent == root / "out" / "report"
    assert not (root / "out" / "review").exists(), "旧报告目录不该再被写出来"


def test_b_wellformed_acceptance_reads_the_new_landing(tmp_path):
    """b：`wellformed --kind acceptance` 读 `out/package`；同一份畸形放旧目录不再被看见。"""
    def _write(root: pathlib.Path, sub: str) -> None:
        """把一份缺 id 的验收表写进 `sub`（`out/package` 或退役的 `out/paper`）。"""
        d = root / sub
        d.mkdir(parents=True, exist_ok=True)
        (d / "ACCEPTANCE-TARGETS.json").write_text(
            '{"checks": [{"name": "缺 id 的行", "kind": "statement_rows", "min": 1}]}\n',
            encoding="utf-8", newline="\n")

    new_root = tmp_path / "new"
    Store(new_root).init()
    _write(new_root, "out/package")
    got = WF.check_kind("acceptance", new_root)
    assert got.state == WF.MALFORMED, (got.state, got.reasons)
    assert [f.code for f in got.findings] == ["acceptance_row_shape"], got.findings

    old_root = tmp_path / "old"
    Store(old_root).init()
    _write(old_root, "out/paper")
    got = WF.check_kind("acceptance", old_root)
    assert got.state == WF.OK, (got.state, got.reasons)
    assert not got.findings, "旧目录里那份不许被读成「验收表」"


def test_b_texaudit_default_reads_the_new_paper_body(tmp_path):
    """b：`texaudit.scan_tex` 不传 files 时读 `out/package/main.tex`；旧目录不再被读。"""
    new_root = tmp_path / "new"
    Store(new_root).init()
    pkg = new_root / "out" / "package"
    pkg.mkdir(parents=True)
    (pkg / "main.tex").write_text("\\cite{lit:000000}\n", encoding="utf-8", newline="\n")
    got = TEX.scan_tex(new_root, kinds=["cites"], project=new_root)
    assert got["scanned"] == ["out/package/main.tex"], got["scanned"]

    old_root = tmp_path / "old"
    Store(old_root).init()
    old = old_root / "out" / "paper"
    old.mkdir(parents=True)
    (old / "main.tex").write_text("\\cite{lit:000000}\n", encoding="utf-8", newline="\n")
    got = TEX.scan_tex(old_root, kinds=["cites"], project=old_root)
    assert got["scanned"] == [], got["scanned"]


# ---------------------------------------------------------------- c 反真空


def test_c_the_scanner_is_live_on_the_real_file_shape(tmp_path):
    """c：把一处改回旧字面量 ⇒ a 的扫描器必红（同一份扫描器，真文件走一遍）。"""
    bad = tmp_path / "bad.py"
    bad.write_text('PAPER_DIR_PARTS = ("out", "paper")\n', encoding="utf-8", newline="\n")
    hits = _old_hits_in_source(bad.read_text(encoding="utf-8"))
    assert hits, "扫描器对 (\"out\", \"paper\") 不报 ⇒ a 是真空的"

    reverted = tmp_path / "reverted.py"
    reverted.write_text(
        "from pathlib import Path\n"
        "def pkg(root):\n"
        "    return Path(root) / \"out\" / \"paper\"\n",
        encoding="utf-8", newline="\n")
    assert _old_hits_in_source(reverted.read_text(encoding="utf-8")), "路径除法链那条也漏了"

    good = tmp_path / "good.py"
    good.write_text('PAPER_DIR_PARTS = ("out", "package")\n', encoding="utf-8", newline="\n")
    assert not _old_hits_in_source(good.read_text(encoding="utf-8"))


def test_c_reverting_the_paper_dir_constant_lets_the_body_through(tmp_path, monkeypatch):
    """c：`ft.PAPER_DIR_PARTS` 打回 `("out","paper")` ⇒ 新落点上又写得进去（b 必红）。"""
    _st, reg, root = _ws(tmp_path)
    body = "\\documentclass{article}\n\\begin{document}\n零签正文\n\\end{document}\n"
    monkeypatch.setattr(FT, "PAPER_DIR_PARTS", ("out", "paper"))
    res = _call(reg, "G", "fs.write", path="out/package/main.tex", content=body)
    assert res.ok is True, ("打回旧值之后这道门仍然拒 ⇒ b 判的不是这个常量", res.to_dict())
    assert (root / "out" / "package" / "main.tex").is_file()


def test_c_the_package_dir_constant_is_the_single_source(tmp_path, monkeypatch):
    """c：`PC.PACKAGE_REL` 打回 `("out","paper")` ⇒ 读者跟着回旧目录（b 必红）。

    铺副本那条路拆掉之后，`out/package` 这个落点仍由 `papercompile` 的两个消费者
    （`package_dir` → `read_receipt` / `receipt_matches_tex`）真的读。所以这一格的反真空
    改成：把常量打回旧值，读者就看不见落在 `out/package` 的那一份 —— 谁在别处把
    `out/package` 写死，这条就会抓住它。
    """
    proj = tmp_path / "proj"
    pkg = PC.package_dir(proj)
    pkg.mkdir(parents=True)
    (pkg / PC.RECEIPT_NAME).write_text('{"tex_sha256": "00"}\n', encoding="utf-8")
    receipt, why = PC.read_receipt(proj)
    assert receipt is not None, why

    monkeypatch.setattr(PC, "PACKAGE_REL", ("out", "paper"))
    moved, why2 = PC.read_receipt(proj)
    assert moved is None, "落点常量打回旧值之后读者还能看见 ⇒ 有人把 out/package 写死了"
    assert "paper" in why2 and "out" in why2, why2


def test_c_reverting_the_report_constant_moves_the_status_report(tmp_path, monkeypatch):
    """c：`review_tools.DEFAULT_REPORT_SUBDIR` 打回 `out/review` ⇒ 缺省落点跟着回旧目录。"""
    root = tmp_path / "ws"
    Store(root).init()
    monkeypatch.setattr(RT, "DEFAULT_REPORT_SUBDIR", "out/review")
    md, _js = SR.status_report_paths(root, stamp="20261122-1802")
    assert md.parent == root / "out" / "review", md


def test_c_reverting_the_acceptance_reading_misses_the_new_file(tmp_path, monkeypatch):
    """c：把 `_SPECS["acceptance"]` 打回旧落点 ⇒ 新目录里那份畸形又读不到（b 必红）。"""
    root = tmp_path / "ws"
    Store(root).init()
    pkg = root / "out" / "package"
    pkg.mkdir(parents=True)
    (pkg / "ACCEPTANCE-TARGETS.json").write_text(
        '{"checks": [{"name": "缺 id 的行", "kind": "statement_rows", "min": 1}]}\n',
        encoding="utf-8", newline="\n")
    assert WF.check_kind("acceptance", root).state == WF.MALFORMED

    old_spec = WF.reader._Spec("out/paper/ACCEPTANCE-TARGETS.json", "json-rows",
                               label="验收表", rows_key="checks", version=False)
    monkeypatch.setitem(WF.reader._SPECS, "acceptance", old_spec)
    got = WF.check_kind("acceptance", root)
    assert got.state == WF.OK, ("打回旧落点之后仍然读出畸形 ⇒ b 判的不是这个落点", got.state)
