# -*- coding: utf-8 -*-
"""判据（FIXGPOL，2026-11-29）：G 的 policy 压回 p333 的读数、义务一条不丢；
`papermapping.ledger_paper_coverage` 拆成 ≤200 行且三条读数逐字不变；读图那一行现算。

## 这一批只修路，不改口径

两条硬红（业主实测）：
1. G 的 policy 内联字符串 12,473 → 越过 p333（HEAD `d8c6002d`）的 11,808 字节；
2. 新增的 `papermapping.ledger_paper_coverage`（310 行）把 `src_functions_gt200_lines`
   从 102 推到 103（软基线 95 本来就红）。

修法：① 只压 G 的 policy 正文（合并同义反复、长句改短、重复义务收一处 + 指针），
不抬 `POLICY_BYTES_CEILING`；② 把那个函数拆成五个 `_coverage_*` helper，
行为等价（三条读数逐字相同）。两个基线都没抬。

## 判据（a–f，逐条带反真空）

| # | 判据 | 反真空 |
|---|---|---|
| a | G 的 policy 内联字节 ≤ 11,808（现算，口径与 `test_gprompt_soft_constraints._policy_bytes` 同一份） | e：把删掉的一段塞回去 ⇒ 现算越过线 |
| b | 27 条义务逐条仍可在渲染面读到（每条一个锚点，附对照表） | c：逐条删掉锚点 ⇒ b 红 |
| c | 反真空：删掉任意一条义务的锚点 ⇒ b 报出那一条（27 条各一遍） | —— |
| d | `ledger_paper_coverage` 与五个 helper 每个 ≤200 行（AST 现算）；四个场景的三条读数 == 拆分前快照的逐字摘要 | 少一个 helper / 少一行 ⇒ 丢；读数变了 ⇒ 摘要不符 |
| e | 反真空：把删掉的 `（实测：一串声明名连排 125.28pt，一个 64 位 sha256 185.70pt）` 塞回去 ⇒ a 红 | —— |
| f | `docs/READING-MAP.md` 的 `papermapping.py` 行 == 盘上现算行数 | 行不在 / 不在 §3 ⇒ 红 |

零模型调用、零网络；只读源码、渲染面与文档。

## 为什么摘要（而不是整份 JSON）当"逐字相同"

三条读数的 JSON 里有中文与键序；摘要取 `json.dumps(..., sort_keys=True)` 的 sha256，
把内容与键序一起钉住。基线来自拆分前的快照（`temp/fixgpol/before/*.json`，
拆分后重跑逐文件 SHA256 相同，见 `temp/fixgpol/REPORT.md` §6）。
"""
from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import os
import pathlib
import re
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
TESTS = ROOT / "tests"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import agentflow.specs.g as GSPEC                  # noqa: E402
from agentflow import agent_prompts as AP          # noqa: E402
from agentflow import papermapping as PM           # noqa: E402
from agentflow import settings as SET              # noqa: E402
from agentflow.tools import build_registry         # noqa: E402

GSPEC_PATH = pathlib.Path(GSPEC.__file__)

#: p333 的读数（业主定的绝对值；抬它要另开一笔并写清为什么）。
POLICY_BYTES_CEILING = 11808

#: 拆分前 policy 的内联字节与义务条数；条数随 2026-12-18 的 L6/L5 合并更新：
#: G 的旧「附录 A 是内部编号唯一落点」一条（O15）改成「计算证据只进 Appendix A」，
#: 并新增一条「AI / agentflow 声明由框架生成、G 不手写」（O28）—— 27 → 28。
POLICY_BYTES_BEFORE = 12473
POLICY_ENTRIES = 28

#: 被压掉的一段（e 的反真空：它比现在的余量长 ⇒ 塞回去必越线）。
REINSTATED = "（实测：一串声明名连排 125.28pt，一个 64 位 sha256 185.70pt）"

READING_MAP = ROOT / "docs" / "READING-MAP.md"

#: `check_doc_numbers.py::_SEC3_ROW` 的同一口径（`| \`模块\` | 行数 |`）。
SEC3_ROW = re.compile(r"^\|\s*`([A-Za-z0-9_/]+\.py)`\s*\|\s*([0-9]+)\s*\|", re.M)


# ============================================================ 小工具


def policy_bytes(src: str) -> int:
    """`AgentBrief(policy=(...))` 里内联字符串常量的总长（与 `test_gprompt` 同一口径）。

    只数 `policy=` 关键字下面写在该元组里的字符串常量；`WRITING_SCOPE` /
    `LEAN_FILE_ROW` 这类按名字引用的常量不计 —— 它们本来就只写一份。
    """
    total = 0
    found = False
    for node in ast.walk(ast.parse(src)):
        if not isinstance(node, ast.Call):
            continue
        for kw in node.keywords:
            if kw.arg != "policy":
                continue
            found = True
            total += sum(len(s.value) for s in ast.walk(kw.value)
                         if isinstance(s, ast.Constant) and isinstance(s.value, str))
    assert found, "源码里找不到 policy=(...) ⇒ 这条判据量的不是教法"
    return total


def render_g() -> str:
    """渲染 G 的 system_prompt（钉住 Lean 开档，R9：进 / 断 / 出）。"""
    saved = os.environ.get(SET.ENV_LEAN_ENABLED)
    os.environ[SET.ENV_LEAN_ENABLED] = "1"
    AP.reset_toolchain_readings()
    try:
        text = AP.system_prompt("G", registry=build_registry().registry)
        assert os.environ.get(SET.ENV_LEAN_ENABLED) == "1", "进档没生效 ⇒ 判的是运气"
        return text
    finally:
        AP.reset_toolchain_readings()
        if saved is None:
            os.environ.pop(SET.ENV_LEAN_ENABLED, None)
        else:
            os.environ[SET.ENV_LEAN_ENABLED] = saved


def _missing_obligations(text: str) -> list[str]:
    """渲染面里读不到哪几条义务（空 = 27 条都在）。"""
    return [oid for oid, _label, anchor in OBLIGATIONS if anchor not in str(text or "")]


#: 27 条义务（G 的 policy 每个元素一条；`id` 稳定、`锚点`取该条里最不容易被改写的一句）。
#: 改 policy 时如果这一条真的并进了别处，就改这里的锚点并写清并到哪一条 ——
#: 不许为了让它绿而删掉一行（删掉 = 那条义务从此没人判）。
OBLIGATIONS: tuple[tuple[str, str, str], ...] = (
    ("O01", "撤子代理的板项（conductor.void_items）", "**你能撤子代理的板项**"),
    ("O02", "方法学五步（compose_claim / 强度 / 结构 / 自检 / 登记）",
     "**方法学（一条断言怎么落成可审的稿）**"),
    ("O03", "写作落点与写口一一对应（四类落点）",
     "**写作落点与写口一一对应（只按这张表认）**"),
    ("O04", "论文只在成文阶段写", "**论文只在成文阶段写**"),
    ("O05", "稿件行归写它的那一支笔", "**稿件行归写它的那一支笔**"),
    ("O06", "论文体例与骨架顺序", "**论文是写给同行的数学文本，不是研究报告；成文阶段按这份体例写正文，骨架顺序固定**"),
    ("O07", "读者视角自检五条", "**落笔后按读者视角自检这五条（判据不是配额）**"),
    ("O08", "先读 C 的报告", "**先读 C 的报告**"),
    ("O09", "第 3 节的合格线", "**第 3 节的合格线"),
    ("O10", "正文结构以 B 台账登记的命题为准",
     "**正文的定理/引理/命题结构以 B 台账登记的命题为准**"),
    ("O11", "缺内容把缺口提给 D（只能召唤 C / D / H）",
     "**正文缺内容时，把缺口提给 D，一律走 D"),
    ("O12", "成文之前先派 C 拿依赖链",
     "**成文之前，先派 C 把每一条要用到的成果的依赖链拿来**"),
    ("O13", "改完稿必须送回 H 复审", "**改完稿必须送回 H 复审，未复审不许交差**"),
    ("O14", "正文里这六样一个都不许出现", "**正文里这六样一个都不许出现**"),
    ("O15", "计算证据只进 Appendix A（确有才写；内部编号在渲染表里）",
     "**计算证据只进 Appendix A（确有才写）**"),
    ("O16", "导言区是配方，语言是硬线", "**导言区是配方，语言是硬线**"),
    ("O17", "论文语言 = 正文语言", "**论文语言 = 正文语言，标题与页眉也是同一种语言**"),
    ("O18", "长路径 / 长哈希必须可断行", "**正文里出现长路径、长哈希时必须可断行**"),
    ("O19", "断言只能声称实验 result 支持的东西",
     "**断言只能声称它所引实验的 `result` 支持的东西**"),
    ("O20", "引用方向相反的实验行比不引更坏",
     "**引用一条与断言方向相反的实验行，比不引更坏**"),
    ("O21", "研究型手稿要引文献",
     "**研究型手稿要引它据以立论的那几篇文献（`lit:`）**"),
    ("O22", "引自己的命题用 stmt:<命题号>", "引我们自己的命题要用 `stmt:<命题号>`"),
    ("O23", "成稿是四步动作序列", "**成稿是四步动作序列，少一步都不算完**"),
    ("O24", "对应表那几格先调 doc.mapping_cells",
     "**对应表那几格先调 `doc.mapping_cells` 直接取，别自己拼**"),
    ("O25", "数值实验定理的证明栏有三块（作者是 E）",
     "**数值实验定理的证明栏有三块，作者是 E**"),
    ("O26", "监控直接下级只看得见一层", "**你能监控自己的直接下级，但只看得见一层**"),
    ("O27", "要等就用时钟，别空转", "**要等就用时钟，别空转**"),
    ("O28", "AI / agentflow 声明由框架自动生成、G 不手写",
     "**AI / agentflow 声明由框架自动生成，不要手写、不要与它矛盾**"),
)

#: 拆分前的三条读数摘要（`json.dumps(..., ensure_ascii=False, sort_keys=True)` 的 sha256）。
#: 基线与 `temp/fixgpol/before/*.json` 同源；四个场景覆盖三条读数的非零档。
COVERAGE_BEFORE: dict[str, tuple[str, tuple[int, int, int]]] = {
    "base": ("62394c856f5bac82e575779201d72c2f2f5b31c5d4fd406a023de8a536430904", (0, 1, 0)),
    "unsigned": ("03e9c84915e5631cd5aaaa52fbe22d0f5f22e7eb1708d4fe655381cfd5380227", (0, 1, 1)),
    "ghost": ("df2390376687707618d209120891088cd524b39e5b7c97e117c58ba07c671b74", (1, 1, 0)),
    "lit_only": ("c08bb71cb1f57b323dee5fa53d49ad6170beafba8a19ee9b0d7154d8867b3d34", (1, 1, 0)),
}

_READINGS = (PM.IN_PAPER_NOT_IN_LEDGER, PM.IN_LEDGER_NOT_IN_PAPER,
             PM.IN_PAPER_NOT_BACKED)


def canonical_digest(reading: dict) -> str:
    """一份读数的规范摘要（内容 + 键序一起钉住）。"""
    canon = json.dumps(reading, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


def bearing_fixture():
    """夹具与 `tests/test_g_bearing_judgement_is_the_writers.py` 共用一份（不抄第二份）。

    只取那一个文件里的 `_workspace` / `_statement` / `_row` 等构造器；导入不跑用例。
    """
    path = TESTS / "test_g_bearing_judgement_is_the_writers.py"
    spec = importlib.util.spec_from_file_location("_fixgpol_bearing_fixture", path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ============================================================ a / e 教法总量


def test_a_the_g_policy_is_back_under_the_p333_reading() -> None:
    """a：G 的 policy 内联字节 ≤ 11,808（现算）。"""
    src = GSPEC_PATH.read_text(encoding="utf-8")
    got = policy_bytes(src)
    assert got <= POLICY_BYTES_CEILING, (
        f"G 的 policy 有 {got} 字节，越过 p333 的 {POLICY_BYTES_CEILING} 字节 —— "
        "先精简旧句，不许直接抬这条线")
    # 反真空的一半：压到只剩骨架也不算过（这条判据量的必须仍是一份真的 policy）。
    assert got > 8000, f"policy 只剩 {got} 字节 ⇒ 这一批把规则删掉了，不是压缩"
    assert got < POLICY_BYTES_BEFORE, (
        f"policy 仍是 {got} 字节（开工读数是 {POLICY_BYTES_BEFORE}）⇒ 这一条没被压过")
    assert len(GSPEC.SPEC.brief.policy) == POLICY_ENTRIES, (
        f"policy 元组从 {POLICY_ENTRIES} 条变成 {len(GSPEC.SPEC.brief.policy)} 条 ⇒ "
        "有元素被整条删/加（合并不是删）")


def test_e_putting_a_cut_segment_back_turns_a_red() -> None:
    """e（反真空）：把压掉的那一段塞回源码 ⇒ 同一量法现算越过 11,808。"""
    src = GSPEC_PATH.read_text(encoding="utf-8")
    anchor = "整串排进正文就会把一行撑出页宽。"
    assert anchor in src, "找不到被压那一段的落点（锚点被改写了）⇒ 这一条没有落脚点"
    doctored = src.replace(anchor, "整串排进正文就会把一行撑出页宽" + REINSTATED + "。", 1)
    assert doctored != src, "没塞进去 ⇒ 这一条测的不是总量"
    grown = policy_bytes(doctored)
    assert grown > POLICY_BYTES_CEILING, (
        f"塞回 {len(REINSTATED)} 字之后现算只有 {grown} 字节，仍未越过 {POLICY_BYTES_CEILING} "
        "⇒ a 那条判据对「再长一段」没有分辨力")
    # 余量必须比被压掉的这一段小：否则"塞回去必红"只是这次巧合。
    margin = POLICY_BYTES_CEILING - policy_bytes(src)
    assert margin < len(REINSTATED), (
        f"余量 {margin} 字节 ≥ 被压掉的 {len(REINSTATED)} 字节 ⇒ e 的反真空是空转")


# ============================================================ b / c 义务一条不丢


def test_b_every_obligation_is_still_readable() -> None:
    """b：27 条义务逐条在渲染面里读得到（对照表见模块 docstring 的编号）。"""
    text = render_g()
    assert len(text) > 10000, f"G 的渲染面只有 {len(text)} 字 ⇒ 这一条没有落脚点"
    assert len(OBLIGATIONS) == POLICY_ENTRIES, (
        f"义务清单有 {len(OBLIGATIONS)} 条、policy 有 {POLICY_ENTRIES} 条 —— 两边必须一一对应")
    anchors = [anchor for _oid, _label, anchor in OBLIGATIONS]
    assert len(set(anchors)) == len(anchors), "义务清单里有重复锚点 ⇒ 会漏判一条"
    policy_text = "\n".join(GSPEC.SPEC.brief.policy)
    not_in_policy = [oid for oid, _label, anchor in OBLIGATIONS if anchor not in policy_text]
    assert not not_in_policy, (
        f"这些义务的锚点不在 G 的 policy 里（清单与正文分家了）：{not_in_policy}")
    missing = _missing_obligations(text)
    assert missing == [], f"渲染面读不到这些义务：{missing}"
    assert all(len(anchor) >= 8 for _oid, _label, anchor in OBLIGATIONS), (
        "有锚点短于 8 字 ⇒ 它在别处也会命中，这条判据分不清是谁在撑着")


def test_c_deleting_any_obligation_turns_b_red() -> None:
    """c（反真空）：逐条删掉锚点 ⇒ b 必须报出那一条（27 条各一遍）。"""
    text = render_g()
    assert _missing_obligations(text) == [], "基线就不是绿的，反真空测的是别的东西"
    for oid, label, anchor in OBLIGATIONS:
        assert text.count(anchor) == 1, (
            f"{oid}「{label}」的锚点在渲染面出现 {text.count(anchor)} 次 ⇒ "
            "删一次删不干净（锚点不唯一）")
        broken = text.replace(anchor, "（删掉）", 1)
        assert broken != text, f"没删掉 {oid}"
        assert oid in _missing_obligations(broken), (
            f"删掉 {oid}「{label}」的锚点之后仍然绿 ⇒ 这条义务没有被真正判到")


# ============================================================ d 拆分与三条读数


def _coverage_function_spans(src: str) -> dict[str, int]:
    """`ledger_paper_coverage` 与它的 `_coverage_*` helper 的源码跨度（AST）。"""
    spans: dict[str, int] = {}
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name == "ledger_paper_coverage" or node.name.startswith("_coverage_"):
                spans[node.name] = (node.end_lineno or node.lineno) - node.lineno + 1
    return spans


def test_d_the_coverage_reading_is_split_and_byte_identical() -> None:
    """d：拆成 ≤200 行/函数，且四个场景的三条读数 == 拆分前的逐字摘要。"""
    src = pathlib.Path(PM.__file__).read_text(encoding="utf-8")
    spans = _coverage_function_spans(src)
    assert "ledger_paper_coverage" in spans, "读不到入口函数 ⇒ 这一条没有对象"
    helpers = sorted(name for name in spans if name.startswith("_coverage_"))
    assert len(helpers) >= 5, (
        f"只找到 {len(helpers)} 个 `_coverage_*` helper（{helpers}）⇒ "
        "那条 310 行的函数没有被拆开")
    over = {name: lines for name, lines in spans.items() if lines > 200}
    assert not over, f"这些函数仍越过 200 行：{over}"
    assert spans["ledger_paper_coverage"] <= 200, (
        f"入口函数仍有 {spans['ledger_paper_coverage']} 行")

    bearing = bearing_fixture()
    scenarios = {
        "base": {},
        "unsigned": {"signed": False},
        "ghost": {"ghost": True},
        "lit_only": {"lit_only_claim": True},
    }
    import tempfile
    base = pathlib.Path(tempfile.mkdtemp(prefix="fixgpol-d-"))
    try:
        for name, kwargs in scenarios.items():
            root = bearing._workspace(base / name, **kwargs)
            reading = PM.ledger_paper_coverage(root, workspace_root=root)
            digest, counts = COVERAGE_BEFORE[name]
            got_counts = tuple(int(reading[key]["count"]) for key in _READINGS)
            assert got_counts == counts, (
                f"{name} 的三条读数变了：现算 {got_counts} vs 拆分前 {counts}")
            assert canonical_digest(reading) == digest, (
                f"{name} 的读数与拆分前不是逐字相同（内容或键序变了）")
            assert all(reading[key]["checked"] is True for key in _READINGS), (
                f"{name} 有一条读数没查成（checked=False）")
    finally:
        import shutil
        shutil.rmtree(base, ignore_errors=True)


# ============================================================ f 读图那一行


def test_f_the_reading_map_row_equals_the_live_count() -> None:
    """f：`READING-MAP.md` 里 `papermapping.py` 那一行的行数 == 盘上现算。"""
    live = len(pathlib.Path(PM.__file__).read_text(encoding="utf-8").splitlines())
    assert live > 800, f"`papermapping.py` 只有 {live} 行 ⇒ 它不该在「大文件」那张表里"
    text = READING_MAP.read_text(encoding="utf-8")
    head = text.find("## §3")
    assert head >= 0, "读图里找不到 §3（大文件表）⇒ 这一条没有落脚点"
    rows = [(rel, int(n), m.start()) for m, (rel, n) in
            ((m, m.groups()) for m in SEC3_ROW.finditer(text))]
    hits = [row for row in rows if row[0] == "papermapping.py"]
    assert len(hits) == 1, (
        f"`papermapping.py` 在行数表里出现 {len(hits)} 次（要恰好 1 次）：{hits}")
    _rel, doc_lines, at = hits[0]
    assert at > head, "那一行不在 §3 那张表里 ⇒ 改错了地方"
    assert doc_lines == live, (
        f"读图写 {doc_lines} 行、盘上现算 {live} 行 —— 只改那一行的数字，别改判据")
