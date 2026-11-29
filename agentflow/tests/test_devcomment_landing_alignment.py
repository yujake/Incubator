# -*- coding: utf-8 -*-
"""DEVCOMMENT-ALIGN：开发面（注释 / docstring / README）不再把退役落点当现行落点。

## 口径（2026-11-22 业主裁定的落点）

| 面 | 落点 |
|---|---|
| 正文 | `manuscripts/<角色>/` |
| 草稿 | `work/<角色>/` |
| 交接账本 | `work/handoffs.jsonl` |
| 论文包 | `out/package` |
| 审校报告 | `out/report` |
| 实验日志 | `out/exp-logs` |

对应的旧落点只有两个：`reports/…`（2026-11-22 退役）与 `out/paper/`（同日挪到
`out/package/`）。C 的报告旧名是 `reports/<rid>-<kind>.md`，真身 `work/C/`；
F 的攻坚台账旧名是 `reports/attack-<plan_id>.md`，真身 `work/F/`。

## 这一份守什么

扫「本路认领的开发面文件集」里的注释与 docstring（README 按整段），逐段判：
段里出现旧落点、又没有任何「历史 / 退役 / 旧盘 / 真机证据」的记号 ⇒ 红。
它守的是 B4-APPLY 报告 §6 点名的那一类：教法的渲染面已经 11/11 对齐，但读文档的人
（下一个改这条链的人）照着开发面注释做，仍会写出旧落点。

## 为什么判据只扫这一集，不是全仓 0

三条硬约束让「全仓开发面 0 处旧落点」在本路不可达，而不可达的判据只会被绕过：

1. `specs/*` / `agent_prompts.py` / `agent_skills.py` 是 p317 冻结面，`closing.py` /
   `agent_loop.py` 是 AGENTLOOP-PATCH 的持有面，`webui/**` / `docs/**` / `projects/**`
   不在本路 —— 它们的注释里仍有 `reports/`（其中多数已标「退役 / 旧布局」，少数待持有方改）；
2. 还有一批旧落点活在代码字符串里（`fs.write` 的拒信、错误文案、`_B_POLISH_RE` 这类
   老盘兼容正则）—— 那是行为面，不是注释面，改它要另一条路；
3. 本路的改法明确限定「只改注释 / docstring / README 文本」，不改字符串常量。

所以判据的范围就是本路实际对齐过的那一集；扫描面的大小由下面的反真空断言守住
（`mentions` 必须够多，否则「0 处问题」只说明没扫到东西）。

## 反真空（两条）

- 把一处改回旧落点 ⇒ 同一个 `_scan()` 必须点出来（`test_reverting_one_spot_goes_red`，
  逐族一处：C 报告 / F 稿 / F 台账 / D 研究稿 / 论文包）；
- 新落点本身也要真的读得到（`test_the_new_landing_is_actually_written`）—— 只删旧句子
  不写新落点同样过不了。
"""
from __future__ import annotations

import ast
import io
import pathlib
import re
import tokenize

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]

#: 本路认领的开发面文件（B4-APPLY §6 点名的四处 + 两份 role README +
#: 与 C 的落点判决同源的 `tests/test_agent_c.py` docstring）。`agent_f/*.py` 由目录现取。
DEV_FACE: tuple[str, ...] = (
    "src/agentflow/agent_c/README.md",
    "src/agentflow/agent_c/__init__.py",
    "src/agentflow/agent_c/__main__.py",
    "src/agentflow/agent_d/README.md",
    "src/agentflow/wellformed/README.md",
    "src/agentflow/pipeline.py",
    "src/agentflow/tools/fs_tools.py",
    "tests/test_agent_c.py",
)
DEV_FACE_DIR = "src/agentflow/agent_f"

#: 退役落点（2026-11-22）。
OLD_LANDING = re.compile(r"reports/|out/paper")

#: 「这一处旧落点是历史 / 兼容读数，不是现行教法」的记号。段内出现一个就放过。
#: 刻意把「真机 / 现场 / 日期」也算进来：真机原文里的旧路径是证据（逐字引用），
#: 改写它反而会让取证不可复算 —— 这条判据与 R1「先取现场证据」同一个方向。
RETIRED_MARK = re.compile(
    r"改前|退役|旧|老盘|历史|曾经|不再|兼容|真机|现场|被停掉|当时|已停用|20\d\d-\d\d-\d\d"
)


def _dev_face_relpaths() -> tuple[str, ...]:
    """本路认领的开发面文件（相对 `agentflow/` 的路径；存在性由调用方断言）。"""
    d = ROOT / DEV_FACE_DIR
    extra = tuple(f"{DEV_FACE_DIR}/{p.name}" for p in sorted(d.glob("*.py")))
    return DEV_FACE + extra


# ---------------------------------------------------------------- 语料抽取


def _units_from_lines(lines: list[str], spans: list[tuple[int, int]]) -> list[tuple[int, str]]:
    """把若干行区间切成「段」（空行断段）⇒ `[(起始行号, 段文本)]`。"""
    units: list[tuple[int, str]] = []
    for a, b in spans:
        block: list[tuple[int, str]] = []
        for i in range(a, b + 1):
            ln = lines[i - 1] if i - 1 < len(lines) else ""
            if ln.strip():
                block.append((i, ln))
            elif block:
                units.append((block[0][0], "\n".join(text for _n, text in block)))
                block = []
        if block:
            units.append((block[0][0], "\n".join(text for _n, text in block)))
    return units


def _docstring_spans(tree: ast.AST) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef,
                                 ast.AsyncFunctionDef)):
            continue
        body = getattr(node, "body", None) or []
        if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                and isinstance(body[0].value.value, str):
            d = body[0]
            spans.append((d.lineno, getattr(d, "end_lineno", d.lineno)))
    return spans


def _py_units(text: str) -> list[tuple[int, str]]:
    """Python 文件的注释块 + docstring 段（代码行与字符串常量都不进语料）。

    连续几行注释算一个上下文单元：本仓库的 `#:` 契约注释常常一句跨两行
    （第一行说事实、第二行说"改前/退役"），按单行切会把同一句拆成两半。
    """
    lines = text.splitlines()
    units: list[tuple[int, str]] = []
    comments: list[tuple[int, str]] = []
    try:
        for tok in tokenize.generate_tokens(io.StringIO(text).readline):
            if tok.type == tokenize.COMMENT:
                comments.append((tok.start[0], tok.string))
    except (tokenize.TokenError, IndentationError) as exc:  # pragma: no cover
        pytest.fail(f"tokenize 跑不动（判据的语料面坏了）：{exc}")
    block: list[tuple[int, str]] = []
    for lineno, text_of_line in comments:
        if block and lineno != block[-1][0] + 1:
            units.append((block[0][0], "\n".join(t for _n, t in block)))
            block = []
        block.append((lineno, text_of_line))
    if block:
        units.append((block[0][0], "\n".join(t for _n, t in block)))
    tree = ast.parse(text)
    units.extend(_units_from_lines(lines, _docstring_spans(tree)))
    return units


def _md_units(text: str) -> list[tuple[int, str]]:
    """Markdown 的段（空行断段）；README 的每一段算一个上下文单元。"""
    lines = text.splitlines()
    return _units_from_lines(lines, [(1, len(lines))])


# ---------------------------------------------------------------- 判据本体


def _problems(rel: str, units: list[tuple[int, str]]) -> list[str]:
    """这一份文件的语料里，哪些段把旧落点当现行落点（没有退役/历史记号）。"""
    out: list[str] = []
    for lineno, unit in units:
        if not OLD_LANDING.search(unit):
            continue
        if RETIRED_MARK.search(unit):
            continue
        first = unit.strip().splitlines()[0] if unit.strip() else ""
        out.append(f"{rel}:{lineno} {first[:120]}")
    return out


def _scan(sources: dict[str, str] | None = None) -> tuple[list[str], int]:
    """扫开发面 ⇒ `(问题清单, 旧落点提及数)`。

    `sources` 给一份合成语料（键 = 相对路径）就只扫它 —— 反真空测试走这一条，
    被检验的仍是同一个 `_problems()`，不是另写一份实现。
    """
    if sources is None:
        sources = {rel: (ROOT / rel).read_text(encoding="utf-8")
                   for rel in _dev_face_relpaths()}
    problems: list[str] = []
    mentions = 0
    for rel, text in sources.items():
        units = _md_units(text) if rel.endswith(".md") else _py_units(text)
        for _lineno, unit in units:
            mentions += len(OLD_LANDING.findall(unit))
        problems.extend(_problems(rel, units))
    return problems, mentions


def test_the_dev_face_files_exist() -> None:
    """判据的语料面不能是空的（文件被搬走 / 改名 ⇒ 红，不是「没问题」）。"""
    rels = _dev_face_relpaths()
    assert len(rels) >= 20, f"开发面文件集只剩 {len(rels)} 个 —— 扫描面被削了：{rels}"
    missing = [rel for rel in rels if not (ROOT / rel).is_file()]
    assert not missing, f"这些开发面文件不在了（判据失去对象）：{missing}"


def test_no_dev_face_comment_presents_a_retired_landing_as_current() -> None:
    """正控：本路认领的开发面里，没有一段把 `reports/` / `out/paper` 当现行落点。"""
    problems, mentions = _scan()
    # 反真空：扫描面真的读到旧落点（它们只应出现在「改前 / 退役 / 真机」的上下文里）。
    assert mentions >= 15, (
        f"扫描面只读到 {mentions} 处旧落点 —— 语料面失去对象，判据会退化成同义反复")
    assert problems == [], (
        "这些开发面注释仍把退役落点当现行落点（改新落点，或写清它是历史/兼容）：\n"
        + "\n".join(problems))


#: 改前那几处原文（逐字，只取一句）。反真空逐族一处。
OLD_TEXTS: dict[str, str] = {
    "src/agentflow/agent_c/README.md": (
        "C 的报告落 `<ws>/reports/<report_id>-<kind>.md` 与 `analysis_reports` 一行；"
        "它不写\n`statements` / `literature` —— 那是 B 与 A 的表。\n"),
    "src/agentflow/agent_f/manuscript.py": (
        '"""F 的证明手稿。\n\n'
        "稿名只按 F 自己的稿号（`reports/f-proof-<稿号>.md`；一个稿号 = 一份文件 = 一份证明）。\n"
        '"""\n'),
    "src/agentflow/agent_f/core.py": (
        '"""F 的攻坚台账。\n\n'
        "每推进一条引理就写进 `reports/attack-<plan_id>.md`。\n"
        '"""\n'),
    "src/agentflow/agent_d/README.md": (
        "- 跨趟交付物是 `reports/RESEARCH.md`（七节：成果概述 / 定义与已知）。\n"),
    "src/agentflow/wellformed/README.md": (
        "| `acceptance.py` | 验收行（`out/paper/ACCEPTANCE-CHECKS.json`）的形状 |\n"),
    "src/agentflow/tools/fs_tools.py": (
        "# 框架证明稿不许手写（`reports/` 只是推荐落点，名字才是判据）。\nX = 1\n"),
}


@pytest.mark.parametrize("rel", sorted(OLD_TEXTS))
def test_reverting_one_spot_goes_red(rel: str) -> None:
    """反真空：把改前那一句塞回同一个读法 ⇒ 必红（每一族至少一处）。"""
    problems, _mentions = _scan({rel: OLD_TEXTS[rel]})
    assert problems, (
        f"把 {rel} 的旧落点塞回去，判据却一声不吭 ⇒ 这一条是橡皮图章")


#: 每一族的新落点里，至少有一处必须真的写在开发面上（只删旧句、不写新句不算改）。
REQUIRED_NEW: tuple[tuple[str, str, str], ...] = (
    ("C 报告", "src/agentflow/agent_c/README.md", "<ws>/work/C/<report_id>-<kind>.md"),
    ("C 报告", "src/agentflow/agent_c/__init__.py", "`work/C/<report_id>-<kind>.md`"),
    ("C 自检", "src/agentflow/agent_c/__main__.py", "persist()"),
    ("C 判据", "tests/test_agent_c.py", "`manuscripts/C/c-analysis-<号>.md`"),
    ("F 稿", "src/agentflow/agent_f/manuscript.py", "`manuscripts/F/f-proof-<稿号>.md`"),
    ("F 稿", "src/agentflow/agent_f/core.py", "`manuscripts/F/f-proof-<稿号>.md`"),
    ("F 台账", "src/agentflow/agent_f/core.py", "`work/F/attack-<plan_id>.md`"),
    ("F 待签", "src/agentflow/agent_f/pending.py", "`manuscripts/F|B|E/`"),
    ("F 提交单", "src/agentflow/agent_f/submission.py", "`manuscripts/F/`"),
    ("D 研究稿", "src/agentflow/agent_d/README.md", "`manuscripts/D/RESEARCH.md`"),
    ("D 入路", "src/agentflow/pipeline.py", "`manuscripts/D`"),
    ("论文包", "src/agentflow/wellformed/README.md", "`out/package/ACCEPTANCE-TARGETS.json`"),
)


@pytest.mark.parametrize("family,rel,needle", REQUIRED_NEW)
def test_the_new_landing_is_actually_written(family: str, rel: str, needle: str) -> None:
    """正控：每一族的新落点都要真的出现在开发面上 —— 删掉旧句不算改，要写出新句。"""
    text = (ROOT / rel).read_text(encoding="utf-8")
    assert needle in text, f"{family}：{rel} 里读不到新落点 {needle!r}（旧句删了、新句没写）"
