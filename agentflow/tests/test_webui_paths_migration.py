# -*- coding: utf-8 -*-
"""WEBUI-PATHS-2 判据：网页出口的落点全部走真身，旧布局有明确的读数。

## 这一份判的是哪件事

落点迁移（2026-11-22）把三处目录改了口径 —— `out/package`（原 `out/paper`）、
`out/report`（原 `out/review`）。写侧搬完了，网页读口还各算一份旧缺省：
`/api/package` 的 `report_shape` 读退役目录、回放页的交付说明读退役目录、
产物页的论文包读退役目录、`agent_loop` 的 `paper_package` 也读退役目录。
后果是同一份盘在 CLI 说"通过"、在网页说"报告没写 / 论文包空" —— 两个出口分家。

这份判据钉三件：

- a：`/api/package`（`readers.package_face`）在"只有 `out/report/REPORT.md`"的
  工作区上缺省就认它（`report_shape=pass`，出处也指它）；`_read_report`
  （回放页）读同一个真身。
- b：`_paper_facts` 认 `out/package/main.tex`；只有 `out/paper/main.tex` ⇒
  `exists=false` 且 `reason` 逐字「旧布局不再支持」（不是静默空）。
  `agent_loop.closing_gate_requirement` 的 `paper_package` 同理。
- c（反真空）：把三处真身分别改回旧值 ⇒ a / b 必红（打桩打在真身上，
  实现里另写一个字面量就打不中）。
- d：`webui/**.py` 的运行期字符串里没有旧落点（AST；docstring 不算），
  正控是同一批文件里新落点字面量条数 —— 不许"什么都没扫到"也算绿。

## 为什么把"网页读口"与"门"分开判

门的真身在 `closing` / `cli`（GATE-SOURCE-FIX 已改）；网页这一层是另一个出口，
它自己算缺省就会与门分家。所以这一份只判网页（与 `agent_loop` 那一个信号），
门那一侧由 `tests/test_gate_source_fix.py` 判 —— 两边各钉各的出口，不互相顶替。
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

from agentflow import agent_loop as AL
from agentflow import cli as CLI
from agentflow import closing as CL
from agentflow import papercompile as PC
from agentflow.store import Store
from agentflow.webui import readers as R
from agentflow.webui import state as W

#: 退役落点（运行期代码里不许再出现）。
_OLD = ("out/paper", "out/review")
#: 新落点（正控：扫描面里必须真的在用）。
_NEW = ("out/package", "out/report")
_WEBUI = _SRC / "agentflow" / "webui"


# ---------------------------------------------------------------- 夹具


def _workspace(tmp_path: pathlib.Path) -> pathlib.Path:
    root = tmp_path / "ws"
    root.mkdir(parents=True)
    Store(root).init()
    return root


def _write_report(root: pathlib.Path, text: str = "# 交付说明\n夹具样本。\n") -> pathlib.Path:
    """按真身落一份交付说明（不抄路径）。"""
    path = root / str(CLI.DEFAULT_REPORT_REL)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _gate_cell(pkg: dict, name: str) -> dict:
    return {c["name"]: c for c in pkg["closing"]["gates"]["cells"]}[name]


# ---------------------------------------------------------------- a 报告缺省


def test_a_the_package_face_recognizes_the_new_report_landing(
        tmp_path: pathlib.Path) -> None:
    """a：只有 `out/report/REPORT.md` 的工作区 ⇒ `/api/package` 的 `report_shape` 通过。

    改前必红：`package_face` 自算的缺省是 `out/review/REPORT.md` ⇒ 这一格记
    `fail` + `report_not_written`（门读错目录）。
    """
    root = _workspace(tmp_path)
    report = _write_report(root)
    assert not (root / "out" / "review").exists(), "夹具里不许先造旧目录（否则这条是真空的）"

    pkg = R.package_face(root, project_dir=".")
    cell = _gate_cell(pkg, "report_shape")
    assert cell["status"] == "pass", (cell, pkg["closing"].get("reason"))
    # 出处也指新落点（页面点开原文的入参就是这一格）
    assert cell["source"]["path"] == str(CLI.DEFAULT_REPORT_REL), cell["source"]
    assert report.is_file()


def test_a_the_report_file_and_directory_sources_agree() -> None:
    """a'''：报告文件的缺省（`cli`）与报告目录（`review_tools`，写侧）是同一个目录。

    两个真身各管一件事（文件 / 目录），各写一份就会在迁移时只搬一半 —— 这一条把
    "两处同源"变成机器读数（网页的状态报告面与体例面吃的是目录那一份）。
    """
    from agentflow.tools.review_tools import DEFAULT_REPORT_SUBDIR

    got = pathlib.Path(CLI.DEFAULT_REPORT_REL).parent.as_posix()
    assert got == str(DEFAULT_REPORT_SUBDIR), (got, DEFAULT_REPORT_SUBDIR)


def test_a_the_run_view_reads_the_same_report(tmp_path: pathlib.Path) -> None:
    """a'：回放页的交付说明（`state._read_report` / `REPORT_REL`）与门同一份缺省。"""
    root = _workspace(tmp_path)
    _write_report(root, "# 交付说明\n夹具样本：回放页要读到这一份。\n")

    assert W.REPORT_REL == tuple(pathlib.Path(CLI.DEFAULT_REPORT_REL).parts), W.REPORT_REL
    status, text = W._read_report(root)
    assert status == "ok", (status, text)
    assert "回放页要读到这一份" in text


def test_a_the_old_default_is_what_the_red_looked_like(
        tmp_path: pathlib.Path) -> None:
    """a 的改前形态（负控）：同一份盘、旧缺省 = `out/review/REPORT.md` ⇒ 那一格拦住。

    这一条复算的就是改前 `package_face` 的自算缺省（把它换成显式入参）：
    同一个工作区、同一份报告，旧缺省读不到 ⇒ `report_not_written`。它红过，a 才有意义。
    """
    root = _workspace(tmp_path)
    _write_report(root)
    pkg = R.package_face(root, project_dir=".", report_path="out/review/REPORT.md")
    assert _gate_cell(pkg, "report_shape")["status"] == "fail", pkg["closing"]["gates"]


def test_a_an_old_report_path_is_still_honored_when_explicitly_given(
        tmp_path: pathlib.Path) -> None:
    """a''：显式给旧路径不是"静默改读新落点"—— 读到哪份就报哪份（调用方自己点名）。"""
    root = _workspace(tmp_path)
    _write_report(root)
    old = root / "out" / "review" / "REPORT.md"
    old.parent.mkdir(parents=True)
    old.write_text("# 旧目录那一份\n", encoding="utf-8")

    pkg = R.package_face(root, project_dir=".", report_path="out/review/REPORT.md")
    cell = _gate_cell(pkg, "report_shape")
    assert cell["status"] == "pass", cell
    # 缺省那一份没被动过：两条路各读各的（不替调用方改路径）
    assert (root / str(CLI.DEFAULT_REPORT_REL)).read_text(encoding="utf-8").startswith("# 交付说明")


# ---------------------------------------------------------------- b 论文包


def test_b_the_paper_facts_read_the_new_package(tmp_path: pathlib.Path) -> None:
    """b：正文落在 `out/package/main.tex` ⇒ `_paper_facts` 认它。"""
    root = _workspace(tmp_path)
    pkg = PC.package_dir(root)
    pkg.mkdir(parents=True)
    (pkg / PC.TEX_NAME).write_text(
        "\\section{夹具}\n\\begin{theorem}夹具定理。\\end{theorem}\n", encoding="utf-8")

    got = R._paper_facts(str(root))
    assert got["exists"] is True, got
    assert got["tex_path"] == "/".join([*PC.PACKAGE_REL, PC.TEX_NAME]), got
    assert got["lines"] == 2, got


def test_b_a_paper_only_in_the_retired_directory_is_named_not_silent(
        tmp_path: pathlib.Path) -> None:
    """b'：只有 `out/paper/main.tex` ⇒ 不读它，且 `reason` 逐字「旧布局不再支持」。"""
    root = _workspace(tmp_path)
    old = root / "out" / "paper"
    old.mkdir(parents=True)
    (old / "main.tex").write_text("\\section{旧}\n", encoding="utf-8")

    got = R._paper_facts(str(root))
    assert got["exists"] is False, ("旧目录被读成正文了（迁移只做了一半）", got)
    assert "旧布局不再支持" in got["reason"], got
    assert str(PC.PACKAGE_REL[1]) in got["reason"], got


def test_b_the_old_landing_is_what_the_red_looked_like(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """b 的改前形态（负控）：落点退回 `out/paper` ⇒ 新落点上的正文被读成"没有"。"""
    root = _workspace(tmp_path)
    pkg = PC.package_dir(root)
    pkg.mkdir(parents=True)
    (pkg / PC.TEX_NAME).write_text("\\section{夹具}\n", encoding="utf-8")

    monkeypatch.setattr(PC, "PACKAGE_REL", ("out", "paper"))
    got = R._paper_facts(str(root))
    assert got["exists"] is False, ("旧落点下新正文仍被读到 ⇒ b 判的不是这个落点", got)
    assert "旧布局不再支持" in got["reason"], got


def test_b_the_gate_requirement_reads_the_new_paper_package(tmp_path: pathlib.Path) -> None:
    """b''：`closing_gate_requirement` 的 `paper_package` 认 `out/package`（第三个信号）。"""
    root = _workspace(tmp_path)
    loop = type("L", (), {"store": Store(root), "workspace_root": root})()

    pkg = PC.package_dir(root)
    pkg.mkdir(parents=True)
    (pkg / PC.TEX_NAME).write_text("\\section{夹具}\n", encoding="utf-8")
    got = AL.closing_gate_requirement(loop)
    assert got["paper_package"] is True, got
    assert got["required"] is True, got

    (pkg / PC.TEX_NAME).unlink()
    old = root / "out" / "paper"
    old.mkdir(parents=True)
    (old / "main.tex").write_text("\\section{旧}\n", encoding="utf-8")
    got = AL.closing_gate_requirement(loop)
    assert got["paper_package"] is False, ("退役目录又变成「有论文包」了", got)
    assert got["required"] is False, got


# ---------------------------------------------------------------- c 反真空


def test_c_reverting_the_report_default_turns_a_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """c：把 `cli.DEFAULT_REPORT_REL` 打回旧值 ⇒ a 必红（证明 a 判的是那个常量）。"""
    root = _workspace(tmp_path)
    _write_report(root)
    assert _gate_cell(R.package_face(root, project_dir="."), "report_shape")["status"] == "pass"

    monkeypatch.setattr(CLI, "DEFAULT_REPORT_REL", "out/review/REPORT.md")
    cell = _gate_cell(R.package_face(root, project_dir="."), "report_shape")
    assert cell["status"] != "pass", ("打回旧缺省之后仍然通过 ⇒ a 判的不是这个缺省", cell)


def test_c_reverting_the_state_constant_turns_a_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """c'：把回放页的 `REPORT_REL` 打回旧值 ⇒ a' 必红。"""
    root = _workspace(tmp_path)
    _write_report(root)
    assert W._read_report(root)[0] == "ok"

    monkeypatch.setattr(W, "REPORT_REL", ("out", "review", "REPORT.md"))
    assert W._read_report(root)[0] == "missing"


def test_c_reverting_the_package_constant_turns_b_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """c''：把 `papercompile.PACKAGE_REL` 打回旧值 ⇒ b 的正控与负控都红。"""
    root = _workspace(tmp_path)
    pkg = PC.package_dir(root)
    pkg.mkdir(parents=True)
    (pkg / PC.TEX_NAME).write_text("\\section{夹具}\n", encoding="utf-8")
    old = root / "out" / "paper"
    old.mkdir(parents=True)
    (old / PC.TEX_NAME).write_text("\\section{旧}\n", encoding="utf-8")
    assert R._paper_facts(str(root))["exists"] is True

    monkeypatch.setattr(PC, "PACKAGE_REL", ("out", "paper"))
    got = R._paper_facts(str(root))
    assert got["exists"] is True and "旧" in (root / got["tex_path"]).read_text(
        encoding="utf-8"), ("打回旧落点之后读的不是旧目录 ⇒ b 判的不是这个常量", got)


# ---------------------------------------------------------------- d 字面量扫描


def _norm(text: str) -> str:
    return text.replace("\\", "/").lower()


def _docstrings(tree: ast.AST) -> set[int]:
    out: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = getattr(node, "body", [])
            if body and isinstance(body[0], ast.Expr) \
                    and isinstance(body[0].value, ast.Constant) \
                    and isinstance(body[0].value.value, str):
                out.add(id(body[0].value))
    return out


def _div_tail(node: ast.AST) -> list[str]:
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


def _runtime_path_literals(source: str) -> list[tuple[int, str, str]]:
    """运行期字符串里的落点（docstring 不算；与 `test_migration_leftover_landings` 同一套）。"""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        tree = ast.parse(source)
    docs = _docstrings(tree)
    hits: list[tuple[int, str, str]] = []

    def _match(text: str) -> str:
        low = _norm(text)
        return next((old for old in _OLD if old in low), "")

    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if id(node) in docs:
                continue
            if _match(node.value):
                hits.append((node.lineno, node.value[:100], "string"))
        elif isinstance(node, ast.JoinedStr):
            joined = "".join(v.value for v in node.values
                             if isinstance(v, ast.Constant) and isinstance(v.value, str))
            if _match(joined):
                hits.append((node.lineno, joined[:100], "fstring"))
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
            tail = [_norm(p) for p in _div_tail(node)]
            for i in range(len(tail) - 1):
                if f"{tail[i]}/{tail[i + 1]}" in _OLD:
                    hits.append((node.lineno, f"{tail[i]}/{tail[i + 1]}", "path-div"))
                    break
        if isinstance(node, (ast.Tuple, ast.List)):
            elts = node.elts
            for a, b in zip(elts, elts[1:]):
                if isinstance(a, ast.Constant) and isinstance(b, ast.Constant) \
                        and isinstance(a.value, str) and isinstance(b.value, str):
                    if f"{_norm(a.value)}/{_norm(b.value)}" in _OLD:
                        hits.append((node.lineno, f"{_norm(a.value)}/{_norm(b.value)}",
                                     "adjacent"))
                        break
    return hits


def test_d_the_webui_has_no_runtime_old_landing_literals() -> None:
    """d：`webui/**.py` 的运行期字符串里旧落点 0 条；正控：新落点 >= 5 条。"""
    files = sorted(_WEBUI.glob("*.py"))
    assert len(files) >= 10, f"扫描面只有 {len(files)} 个文件 ⇒ 根写错了，不能算绿"
    bad: list[str] = []
    new = 0
    for path in files:
        source = path.read_text(encoding="utf-8")
        for lineno, text, kind in _runtime_path_literals(source):
            bad.append(f"{path.name}:{lineno} [{kind}] {text!r}")
        tree = ast.parse(source)
        docs = _docstrings(tree)
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) \
                    and id(node) not in docs and any(n in _norm(node.value) for n in _NEW):
                new += 1
    assert not bad, ("网页读口里还有退役落点字面量（迁移只做了一半）：\n" + "\n".join(bad))
    assert new >= 5, f"新落点字面量只有 {new} 条 ⇒ 这条判据是真空的（扫不到东西也会绿）"


def test_d_the_scanner_is_live_on_the_old_shape(tmp_path: pathlib.Path) -> None:
    """d 的负控：同一份扫描器喂旧形态 ⇒ 必报（否则 d 的 0 条是"扫不到"）。"""
    bad = tmp_path / "bad.py"
    bad.write_text('PAPER = ("out", "paper")\nREPORT = "out/review/REPORT.md"\n',
                   encoding="utf-8")
    assert _runtime_path_literals(bad.read_text(encoding="utf-8")), "扫描器对旧形态不报"
    good = tmp_path / "good.py"
    good.write_text('PAPER = ("out", "package")\nREPORT = "out/report/REPORT.md"\n',
                    encoding="utf-8")
    assert not _runtime_path_literals(good.read_text(encoding="utf-8"))
