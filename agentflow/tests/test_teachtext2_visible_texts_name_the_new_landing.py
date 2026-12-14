# -*- coding: utf-8 -*-
"""TEACH-TEXT-2：`reports/` 那 26 处教法 —— 模型面全部改成新落点，非模型面逐条登记。

## 债（`temp/registertext/classify_runtime.py` 的最终扫描，2026-11-22）

全 `src/agentflow` 的 89 处运行期旧落点命中里，C 档「教模型写旧落点」26 处 / 13 文件
（`closing` 6、`depsection` 4、`optimize_prompts` / `bmanuscript` / `conceptrows` /
`secretary_evidence` / `v_sign_flip` 各 2，`agent_b/stage_two`、`agent_loop`、
`capabilities`、`manuscriptids`、`manuscriptopen`、`verify` 各 1）。
另有 `agent_skills.py` 2 处属 p318 冻结面、`tools/fs_tools.py` 9 处属 TOOLFACE 在飞，
都不在本路射程。

## 这一份钉什么

| 判据 | 造什么 | 期望 |
|---|---|---|
| a1 | 13 个文件的运行期字符串（AST 判 docstring、tokenize 判注释，其余按运行期） | 旧落点命中只剩 15 行，且逐条在 `_ALLOWED` 登记（含 3 处不进模型面 + 旧布局点名 + 别档的旧命中）；表里每一条都必须还在盘上（登记表不许空转） |
| a2 | 26 处逐条：改前片段 × 处数 / 改后片段 | 23 处改前 0 处、改后点名新落点；3 处不进模型面的原样保留 |
| a3 | 扫描器自测：种一行模型面 `reports/...`、一行注释、一行 docstring、一行白名单 | 只有模型面那一行被点出 |
| b | 渲 11 角色的 `system_prompt` + `tools_lines`，搜 26 处特征串 | 一处都搜不到；3 处「不进模型面」的判定因此有正面证据 |
| c | 反真空：把两处（一处字面量、一处派生）改回 `reports/` | a1 的扫描器当场点名 |

## 2026-12-14 的一处搬迁（仍是 26 处）

`aa637630` 把「签在、载体格空」那一档的下一步从「另落一份稿
（`manuscripts/F/f-proof-*.md`）」改成「按行上记着的载体读回」，新句子住在
`signcarrierrepair.carrier_cell_reason`。教法站点没有消失、是搬了家：a2 的清单里
`secretary_evidence` 那一行从 2 处降到 1 处，新家补 1 处（派生锚），总数仍是 26 ——
处数只写在 `_EDITS` 表里，a2 不另抄一个数字。

## 为什么 3 处"保留"不是漏

- `capabilities.py` 的那句在一张能力自检的说明表里，只在 `assert_capabilities` 的
  断言消息里出现（起不来才打印），模型读不到；
- `bmanuscript.read_rewrite` 在 `src/` 里没有产品调用方（只有判据直调），它的拒信
  不上任何工具面；
- `verify.py::_check_13` 只由 `verify_all` 调用，`verify_all` 只被 CLI 与 `table` 的
  自检调用 —— 那是人读的离线审计报告，不是模型面。

这三处的相邻代码都写了「读数条件（不是模型面）」的注释，c 档另有"调用方为空"的断言
（见 `test_b_*` 三条），所以"保留"本身是被判据盯住的，不是一句解释。
"""
from __future__ import annotations

import ast
import io
import pathlib
import re
import sys
import tokenize

import pytest

_ROOT = pathlib.Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import conftest  # noqa: E402,F401
from agentflow import agent_prompts as AP  # noqa: E402
from agentflow import schema as S  # noqa: E402
from agentflow.tools import build_registry  # noqa: E402

_F = _SRC / "agentflow"
_PATHS = {
    name: _F / name for name in (
        "agent_b/optimize_prompts.py", "agent_b/stage_two.py", "agent_loop.py",
        "bmanuscript.py", "capabilities.py", "closing.py", "conceptrows.py",
        "depsection.py", "manuscriptids.py", "manuscriptopen.py",
        "secretary_evidence.py", "v_sign_flip.py", "verify.py")
}

#: 2026-12-14（aa637630）：「签在、载体格空」那一档的下一步不再教「另落一份稿」，
#: 改由 `signcarrierrepair.carrier_cell_reason` 按行上记着的载体现算。教法站点没有
#: 消失、是搬了家：a2 按站点登记（26 处仍是 26 处，处数从表里来，不另抄一个数字）。
_MOVED_PATHS = {"signcarrierrepair.py": _F / "signcarrierrepair.py"}


def _site_path(name: str) -> pathlib.Path:
    """一处教法站点所在的文件（搬迁后的站点不在那 13 份老债文件里）。"""
    return _PATHS[name] if name in _PATHS else _MOVED_PATHS[name]


#: 旧落点的四种形态（与 `temp/srcolayout/scan_oldlayout.py` 同一套判据）。
_PATTERNS = (
    ("R", re.compile(r"reports/|[\"']reports[\"']")),
    ("D", re.compile(r"documents/")),
    ("O", re.compile(r"out/(?:paper|review)\b")),
    ("F", re.compile(r"manuscripts/(?:[\"']\s*/\s*)?[\"']?[\w.\-]+\.md"
                     r"|(?:MANUSCRIPT_DIR|MANUSCRIPTS_DIR)\}\s*/\s*\{?[\w.\"']+"
                     r"|\"(?:manuscripts|MANUSCRIPTS_DIR)\"\s*/\s*\"[\w.\-]+\.md\"")),
)

#: 26 处逐条：(文件键, 改前片段, 改后片段（们）, 处数)。
#:
#: 「改后片段」对派生写法登记的是源码里的派生锚（`_MFAM.dir_of(...)` /
#: `_OBL.REGISTRATION_CARRIERS` / `out['path']`）—— 这样 `manuscriptfamily.DIR_OF`
#: 改一次，文案跟着改，不会再出现"两张嘴"。
_EDITS = (
    ("agent_b/optimize_prompts.py", "`reports/b-proof-<B稿号>.md`",
     ("`manuscripts/B/b-proof-<B稿号>.md`",), 1),
    # 2026-11-30（p352）：定义那一档的正文被重写成「`## 命题` 是定义正文（只读…」，
    # 落点那半句跟着变；这里登记的仍是同一个落点（B 侧优化稿目录），只把锚点对到现文。
    ("agent_b/optimize_prompts.py", "`reports/b-proof-<B稿号>.md`：`## 命题` 是定义正文",
     ("`manuscripts/B/b-proof-<B稿号>.md`：`## 命题` 是定义正文",), 1),
    ("agent_b/stage_two.py", "在 `reports/b-proof-*.md` 副本上",
     ("在 `manuscripts/B/b-proof-*.md` 副本上",), 1),
    ("agent_loop.py", "先补 `reports/e-num-", ("先补 `manuscripts/E/e-num-",), 1),
    ("bmanuscript.py", "`reports/b-proof-<号>.md` 已经是这一份正文的已签版",
     ("{out['path']}` 已经是这一份正文的已签版",), 1),
    ("closing.py", "② 盘上 `reports/{f,b,e}-proof-*.md`",
     ("② 盘上 `manuscripts/{F,B,E}/` 里 `{f,b,e}-proof-*.md`",), 1),
    ("closing.py", "（`documents/0000.md` 里只有框架生成的骨架与三条",
     ("（当时那份 `documents/0000.md`（旧布局）里只有框架生成的骨架与三条",), 1),
    ("closing.py", "`reports/` 里也没有签载体稿",
     ("`manuscripts/` 里也没有签载体稿",), 1),
    ("closing.py", "或让 C 的分析报告落进 `reports/<id>-<kind>.md` 与",
     ("或让 C 的分析报告落进 `manuscripts/C/c-analysis-<号>.md` 与",), 1),
    ("closing.py", "B 落 b-稿（`reports/b-proof-<号>.md`）→ 派 V 拿签",
     ("B 落 b-稿（`manuscripts/B/b-proof-<号>.md`）→ 派 V 拿签",), 1),
    ("closing.py", "有证明正文，而 `reports/` 里没有这一条命题的手稿",
     ("有证明正文，而 `manuscripts/` 里没有这一条命题的手稿",), 1),
    ("conceptrows.py", "按 V 的打回意见改 b-稿（`reports/b-proof-<号>.md`）",
     ("按 V 的打回意见改 b-稿（`manuscripts/B/b-proof-<号>.md`）",), 1),
    ("conceptrows.py", "B 落 b-稿（`reports/b-proof-<号>.md`）→ 派 V 拿签",
     ("B 落 b-稿（`manuscripts/B/b-proof-<号>.md`）→ 派 V 拿签",), 1),
    ("depsection.py", "任何一条按稿号命名的 `reports/f-proof-<稿号>.md`",
     ("{_MFAM.dir_of('f-proof')}/f-proof-<稿号>.md`",), 1),
    ("depsection.py", "已签的 `reports/e-proof-<实验号>.md`",
     ("{_MFAM.dir_of('e-proof')}/e-proof-<实验号>.md`",), 1),
    ("depsection.py", "（`reports/f-proof-<号>.md`；",
     ("（`{_MFAM.dir_of('f-proof')}/f-proof-<号>.md`；",), 1),
    ("depsection.py", "（`reports/f-proof-<号>.md`，",
     ("（`{_MFAM.dir_of('f-proof')}/f-proof-<号>.md`，",), 1),
    ("manuscriptids.py", "要么手工归档 `reports/` 里的旧稿",
     ("要么手工归档 `{_MFAM.MANUSCRIPT_DIR}/` 里的旧稿",), 1),
    ("manuscriptopen.py", "落成 `reports/{_MFAM.prefix_of(fam)}<六位号>.md`",
     ("落成 `{_MFAM.dir_of(fam)}/{_MFAM.prefix_of(fam)}<六位号>.md`",), 1),
    ("secretary_evidence.py", "（`reports/f-proof-*.md` / `notes/*.md`）",
     ("（`manuscripts/F/f-proof-*.md`）",), 1),
    # 2026-12-14（aa637630）：「签在、载体格空」那一档的下一步从「另落一份稿」改成
    # 「按行上记着的载体读回」，新句子住在 `signcarrierrepair.carrier_cell_reason`。
    # 搬迁的站点在这一格点名新家与派生锚（载体前缀只在那一行定）。
    ("signcarrierrepair.py", "（`reports/f-proof-*.md` / `notes/*.md`）",
     ('if op.startswith("manuscripts/") and op in hits:',), 1),
    ("v_sign_flip.py", "不是 `reports/{{f,b}}-proof-…` 那一类载体",
     ("不是 {carriers} 那一类载体",), 2),
)

#: 3 处「不进模型面」：原样保留（不是教法面）。特征串用来在渲染面 b 里搜"确实没有"。
_HOLD = (
    ("capabilities.py", "而两份口径漂开的那一天"),
    ("bmanuscript.py", "不是 B 的改写手稿形态"),
    ("verify.py", "B 落 `reports/b-proof-<号>.md` → V 三转签"),
)

#: 判据 a1 的放行清单（改完后剩 15 行运行期旧命中）：逐条给"为什么它不算教模型"。
_ALLOWED: dict[str, tuple[tuple[str, str], ...]] = {
    "agent_loop.py": (
        ("reports/*proof-N", "行尾注释（稿名形态说明），扫描器按运行期记；开发面"),
        ("(?:reports/)?", "旧盘稿名的正则（读兼容：老盘的 `reports/` 前缀照样认）"),
        ("out/paper/{name}", "退役目录探针（`retired_paper_package`）：只报不读"),
        ("out/paper/{Path(checks_rel).name}", "退役目录读数：只说「旧目录有、新落点没有」"),
    ),
    "bmanuscript.py": (
        ('f"{MANUSCRIPT_DIR}/{PREFIX}{_mid_now}.md"',
         "F 类扁平拼法（`manuscripts/<名>.md`）—— 不属本路 C 档，留给落点路"),
        ('legacy_rel = f"{MANUSCRIPT_DIR}/{PREFIX}{sid}.md"',
         "F 类扁平拼法（老盘按命题号拼名）—— 不属本路 C 档"),
        ("不是 B 的改写手稿形态", "读数条件：`read_rewrite` 在 src 里无产品调用方（见 b2）"),
    ),
    "capabilities.py": (
        ("而两份口径漂开的那一天", "读数条件：只在 `assert_capabilities` 的断言消息里（见 b1）"),
    ),
    "closing.py": (
        ("`out/reports/` 与写者自己用的那个",
         "读数条件：`report_files` 的落位取并集（`out/reports/` 是历史残留目录）"),
        ("`documents/0000.md`（旧布局）",
         "历史现场引用（T5 p8g 那份空壳稿）—— 只作旧布局点名，不教落点"),
    ),
    "depsection.py": (
        ('D_REPORT_DIRS_LEGACY: tuple[str, ...] = (D_REPORT_DIR_LEGACY, "reports")',
         "旧盘只读兼容：两代旧落点只报不读"),
        ('return [f"{MANUSCRIPT_DIR}/{name}" for name in names]',
         "F 类扁平拼法（按计划名的手稿）—— 不属本路 C 档"),
        ("又按证明正文比过 {compared} 份", "F 类扁平拼法（按正文比对那一段）"),
        ("旧布局不再支持（`manuscripts/G/` 与 `reports/` 都不再读",
         "旧布局点名（`legacy_note`）：点名之后叫模型挪走"),
    ),
    "verify.py": (
        ("B 落 `reports/b-proof-<号>.md` → V 三转签",
         "读数条件：`_check_13` 只进 `verify_all` 的离线审计报告（见 b3）"),
    ),
}


# ---------------------------------------------------------------- 扫描器（与 srcolayout 同口径）


def _comment_lines(text: str) -> set[int]:
    out: set[int] = set()
    try:
        for tok in tokenize.generate_tokens(io.StringIO(text).readline):
            if tok.type == tokenize.COMMENT:
                out.add(tok.start[0])
    except tokenize.TokenError:  # pragma: no cover
        return out
    return out


def _docstring_lines(tree: ast.AST) -> set[int]:
    out: set[int] = set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef,
                                 ast.AsyncFunctionDef)):
            continue
        body = getattr(node, "body", None)
        if not body:
            continue
        first = body[0]
        if (isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant)
                and isinstance(first.value.value, str)):
            end = int(getattr(first.value, "end_lineno", first.value.lineno))
            out.update(range(first.value.lineno, end + 1))
    return out


def _string_lines(tree: ast.AST) -> set[int]:
    out: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            end = int(getattr(node, "end_lineno", node.lineno))
            out.update(range(node.lineno, end + 1))
    return out


def _runtime_hits(text: str) -> list[tuple[int, str, str]]:
    """运行期命中 `(行号, 类别, 行文本)` —— 注释 / docstring 不算。"""
    tree = ast.parse(text)
    comments = _comment_lines(text)
    docs = _docstring_lines(tree)
    strings = _string_lines(tree)
    out: list[tuple[int, str, str]] = []
    for number, line in enumerate(text.split("\n"), 1):
        cats = [cat for cat, pat in _PATTERNS if pat.search(line)]
        if not cats:
            continue
        if number in comments and line.lstrip().startswith("#"):
            continue
        if number in docs:
            continue
        if number in strings:
            out.append((number, "+".join(cats), line.strip()))
        elif line.lstrip().startswith("#"):
            continue
        else:
            out.append((number, "+".join(cats), line.strip()))
    return out


def _visible_text(text: str) -> str:
    """模型可见那一面：去掉注释行 / docstring 行，f-string 的转义引号归一。"""
    tree = ast.parse(text)
    comments = _comment_lines(text)
    docs = _docstring_lines(tree)
    kept = [line for number, line in enumerate(text.split("\n"), 1)
            if not (line.lstrip().startswith("#") or number in comments
                    or number in docs)]
    return "\n".join(kept).replace('\\"', '"')


def _unallowed(text: str, allowed: tuple[tuple[str, str], ...]) -> list[str]:
    """`reports/` 类运行期命中里，没有一条放行条目接住的行。"""
    needles = [needle for needle, _why in allowed]
    return [f":{n} {line[:80]}" for n, _cat, line in _runtime_hits(text)
            if not any(needle in line for needle in needles)]


# ---------------------------------------------------------------- a：教法已改


@pytest.mark.parametrize("name", sorted(_PATHS), ids=lambda n: n)
def test_a1_only_registered_old_hits_survive(name: str) -> None:
    """a1：13 个文件里剩下的运行期旧落点命中，逐条在放行清单上；清单不许空转。"""
    path = _PATHS[name]
    text = path.read_text(encoding="utf-8")
    tree = ast.parse(text)
    assert len(_string_lines(tree)) > 100, (
        f"{name} 的字符串行少得不像它 ⇒ 扫描器坏了，a1 的绿是真空")
    allowed = _ALLOWED.get(name, ())
    leftover = _unallowed(text, allowed)
    assert leftover == [], (f"{name} 还有没登记的旧落点运行期命中：", leftover[:6])
    lines = [line for _n, _c, line in _runtime_hits(text)]
    for needle, why in allowed:
        assert sum(needle in line for line in lines) >= 1, (
            f"{name} 的放行条目在盘上一条都接不住（登记表自己漂了）：{needle!r}（{why}）")


def test_a2_all_26_sites_are_accounted_for() -> None:
    """a2：26 处逐条 —— 23 处改前 0 / 改后点名新落点；3 处原样保留（非模型面）。"""
    assert sum(row[3] for row in _EDITS) + len(_HOLD) == 26, (
        "逐处表加不到 26 ⇒ 表里有漏项或重复计")
    for name, before, after, count in _EDITS:
        text = _visible_text(_site_path(name).read_text(encoding="utf-8"))
        assert text.count(before) == 0, (
            f"{name} 改前那一句还在模型面文案里：{before!r}")
        for want in after:
            assert text.count(want) >= count, (
                f"{name} 改后片段不足 {count} 处：{want!r}（现 {text.count(want)}）")
    for name, kept in _HOLD:
        text = _visible_text(_PATHS[name].read_text(encoding="utf-8"))
        assert text.count(kept) == 1, (
            f"{name} 的「不进模型面」那一条不见了或被改成了别的：{kept!r}")
    # 两批同文按处数核（别把"改了一处"当成"改了这一批"）：处数从表里取 ——
    # 上面 `>= count` 只管"够不够"，这里按登记值核"正好几处"，数字只写在表里。
    for name, _before, afters, count in _EDITS:
        if count < 2:
            continue
        text = _visible_text(_site_path(name).read_text(encoding="utf-8"))
        for want in afters:
            assert text.count(want) == count, (
                f"{name} 的 {want!r} 实际 {text.count(want)} 处 ≠ 登记的 {count} 处")


def test_a3_scanner_flags_a_planted_line() -> None:
    """a3（扫描器自测）：模型面一行 ⇒ 点出；注释 / docstring / 放行条目不点。"""
    planted = (
        '"""模块 docstring：reports/x.md 不算模型面。"""\n'
        "# 注释里的 reports/x.md 也不算\n"
        'X = "reports/b-proof-000001.md"\n'
    )
    hits = _runtime_hits(planted)
    assert [(n, line) for n, _c, line in hits] == [(3, 'X = "reports/b-proof-000001.md"')], hits
    allow = ('Y = f"manuscripts/B/b-proof-{mid}.md"\n', "never")
    assert _unallowed(allow[0], (("manuscripts/B/b-proof-", "新落点"),)) == []
    assert _unallowed('Y = "reports/b-proof-000001.md"\n', (("manuscripts/B/b-proof-", "新落点"),))


# ---------------------------------------------------------------- b：3 处"不进模型面"的证据

_ROLES = tuple(S.ROLES) + (S.CONDUCTOR_ROLE,)


def _render_faces() -> str:
    reg = build_registry().registry
    parts = [AP.system_prompt(role, registry=reg, task="走一遍链路",
                              workspace_root="D:/x") for role in _ROLES]
    parts += ["\n".join(map(str, AP.tools_lines(role, reg))) for role in _ROLES]
    return "\n".join(parts)


def test_b0_none_of_the_26_old_fragments_is_rendered() -> None:
    """b0（正面证据）：26 处旧文案在 11 角色的提示词 + 工具段里一处都搜不到。"""
    face = _render_faces()
    assert len(face) > 500_000, "渲染面小得不像 11 个角色的提示词 ⇒ 没渲出来"
    needles: list[str] = []
    for _name, frag, _after, count in _EDITS:
        needles += [frag] * count
    needles += [frag for _name, frag in _HOLD]
    assert len(needles) == 26
    hits = [n for n in needles if n in face]
    assert hits == [], ("这些旧文案进了提示词/工具段渲染面（p319 未冻 ⇒ 停手）：", hits)


def _enclosing(path: pathlib.Path, line: int) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            end = int(getattr(node, "end_lineno", node.lineno))
            if node.lineno <= line <= end:
                out.append((end - node.lineno, node.name))
    return [name for _span, name in sorted(out)]


def test_b1_capabilities_site_is_only_an_assert_message() -> None:
    """b1：`capabilities.py` 那句只被断言读（`assert _tool in _NO_WRITE_SET_SOURCE`）。"""
    path = _PATHS["capabilities.py"]
    text = path.read_text(encoding="utf-8")
    tree = ast.parse(text)
    parents: dict[ast.AST, ast.AST] = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[child] = node
    loads = [n for n in ast.walk(tree)
             if isinstance(n, ast.Name) and n.id == "_NO_WRITE_SET_SOURCE"
             and isinstance(n.ctx, ast.Load)]
    assert loads, "`_NO_WRITE_SET_SOURCE` 的读取点一个都没有 ⇒ b1 是真空"
    for node in loads:
        cur: ast.AST | None = node
        in_assert = False
        while cur is not None:
            if isinstance(cur, ast.Assert):
                in_assert = True
                break
            cur = parents.get(cur)
        assert in_assert, (
            f"`_NO_WRITE_SET_SOURCE` 在 :{node.lineno} 被断言之外的地方读了 ⇒ 可能上模型面")


def test_b2_read_rewrite_has_no_product_caller() -> None:
    """b2：`bmanuscript.read_rewrite` 在 `src/` 里没有调用方 ⇒ 拒信不上工具面。"""
    calls: list[str] = []
    for path in _SRC.rglob("*.py"):
        if path.name == "bmanuscript.py":
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").split("\n"), 1):
            if re.search(r"\bread_rewrite\s*\(", line):
                calls.append(f"{path.relative_to(_SRC).as_posix()}:{number}")
    assert calls == [], ("`read_rewrite` 有了产品调用方 ⇒ 那两句不再是读数条件：", calls)


def test_b3_check_13_only_feeds_the_offline_audit() -> None:
    """b3：`_check_13` 只由 `verify_all` 调用；`verify_all` 只在人读面（CLI / 自检）上。"""
    verify_text = _PATHS["verify.py"].read_text(encoding="utf-8")
    verify_calls = [n for n in ast.walk(ast.parse(verify_text))
                    if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                    and n.func.id == "_check_13"]
    assert len(verify_calls) == 1, (
        f"`_check_13` 的调用点不止一个（{len(verify_calls)}）⇒ 它可能被接到模型面")
    allowed = {
        ("agentflow/cli.py", "cmd_verify"),
        ("agentflow/agent_g/core.py", "_selftest"),
        ("agentflow/tools/table_tools.py", "_selftest"),
    }
    callers: set[tuple[str, str]] = set()
    for path in _SRC.rglob("*.py"):
        if path.name == "verify.py":
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").split("\n"), 1):
            if re.search(r"\bverify_all\s*\(", line):
                rel = path.relative_to(_SRC).as_posix()
                callers.add((rel, (_enclosing(path, number) or [""])[-1]))
    assert callers, "`verify_all` 一个调用点都没有 ⇒ b3 是真空"
    assert callers <= allowed, (
        "`verify_all` 有了 CLI / 离线自检之外的调用方 ⇒ _check_13 的两句可能上模型面：",
        sorted(callers - allowed))


# ---------------------------------------------------------------- c：反真空


def test_c_anti_vacuum_two_mutations_are_flagged() -> None:
    """c：把一处字面量、一处派生的落点改回 `reports/` ⇒ a1 的扫描器当场点名。"""
    closing = _PATHS["closing.py"].read_text(encoding="utf-8")
    literal = closing.replace("manuscripts/B/b-proof-<号>.md", "reports/b-proof-<号>.md", 1)
    assert literal != closing
    assert _unallowed(literal, _ALLOWED["closing.py"]), "字面量回退没有被点出来"
    depsection = _PATHS["depsection.py"].read_text(encoding="utf-8")
    derived = depsection.replace("{_MFAM.dir_of('f-proof')}/f-proof-<号>.md",
                                 "reports/f-proof-<号>.md", 1)
    assert derived != depsection
    assert _unallowed(derived, _ALLOWED["depsection.py"]), "派生回退没有被点出来"
    # 反方向：现盘这两处都必须是干净的（否则 c 的绿只是"扫描器放过了"）。
    assert _unallowed(closing, _ALLOWED["closing.py"]) == []
    assert _unallowed(depsection, _ALLOWED["depsection.py"]) == []
