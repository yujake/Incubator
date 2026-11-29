# -*- coding: utf-8 -*-
"""REGISTER-TEXT：`register_statement.py` / `vsigns.py` 的模型面文案只说新落点。

## 债（SRC-OLDLAYOUT 实测，2026-11-22）

落点口径（业主 2026-11-22 裁定）：正文 `manuscripts/<角色>/` · 草稿 `work/<角色>/` ·
交接账本 `work/handoffs.jsonl`；`reports/` 与 `documents/` 是旧布局（只许作"点名旧布局 /
不再支持"）。这两个文件里还剩 33 处运行期字符串（22 + 3 + 8）把 `reports/...` 当成
"当前该往哪写 / 去哪找"教给模型 —— 读数不会因此变错（落点逻辑早已在
`manuscriptfamily.DIR_OF`），但模型会照着旧路径去写、去送审（教法与实现两张嘴）。

## 这一份钉什么

| 判据 | 造什么 | 期望 |
|---|---|---|
| a1 | 扫两个文件里全部运行期字符串（AST 判 docstring、tokenize 判注释，其余按运行期） | 不再出现 `reports/`；只余三处旧盘只读兼容的代码字面量，且各自带「旧盘只读兼容」注释 |
| a2 | 33 处逐条：改前片段 × 处数 / 改后片段 × 处数 | 改前 0 处、改后处数相符（共 33） |
| a3 | 扫描器自测：种一行 `reports/...` 的模型面字符串、一行注释、一行 docstring、一行白名单 | 只有模型面那一行被点出来（反真空：扫描器坏掉时 a1 不会假绿） |
| b1 | 旧盘 `reports/b-proof-<号>.md` 在盘上 ⇒ `preview` | 读得到（`tier=legacy`、`proof_text` 值就是稿里的正文）；`apply` 受控拒 `manuscript_legacy_name` |
| b2 | 新盘 `manuscripts/B/b-proof-<号>.md` 在盘上 ⇒ `preview` | 读得到（`tier=family`、`outcome=filled`） |
| b3 | `_rewrite_reading_legacy` 对旧名 / 新名 | 旧名判「同一条命题的稿」（`canonical_name` / `b_proof_prefix`），新名判「按新路径处理」 |
| b4 | 旧盘那份在 ⇒ `_land_b_manuscript` | 复用旧名那个号（`legacy_path` 记旧名）、新稿写进 `manuscripts/B/`，旧文件不动 |
| c | 把一处教法改回 `reports/`（两份文件各一处） | a1 的扫描器必须当场点名 |

## 为什么 docstring 不在 a 的射程内

这一条守的是模型可见文案（运行期字符串：拒信 / 建议 / 回执）。docstring 与注释是
开发面，另一个判据守那一面（`tests/test_devcomment_landing_alignment.py` 的声明面）。
把两者混成一条，"模型会不会照错路径写"这个问题的读数就会被开发面的旧句子淹掉。
"""
from __future__ import annotations

import ast
import io
import pathlib
import sys
import tokenize

import pytest

_ROOT = pathlib.Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import conftest  # noqa: E402
from agentflow.agent_b import AgentB  # noqa: E402
from agentflow.store import Store  # noqa: E402

_REGISTER = _SRC / "agentflow" / "agent_b" / "register_statement.py"
_VSIGNS = _SRC / "agentflow" / "vsigns.py"

_PROOF = ("1. 取 G 的一个 Sylow p-子群 P（二阶 Sylow 定理）。\n"
          "2. |P| = p^a > 1 ⇒ 取 1 ≠ x ∈ P，由拉格朗日定理 ord(x) 是 p 的幂。")
_PROPOSITION = "对任意有限群 G，若 p 整除 |G|，则 G 有 p 阶元。"

#: 旧盘只读兼容的三处代码字面量（不是模型可见文案）：它们只回答
#: "这个旧名算不算同一条命题的稿"，不产生新路径。逐行原样登记 —— 改错一个字
#: 就会让 `_visible_reports` 把它当文案点出来，于是"留了三处"这件事也是可复核的。
_LEGACY_CODE_LINES = {
    _REGISTER: (
        'if sid and rel == f"reports/{family}-proof-{sid}.md":',
        'return rel.startswith("reports/b-proof-"), "b_proof_prefix"',
        '_legacy = f"reports/b-proof-{str(statement_id or \'\').strip()}.md"',
    ),
}

#: 33 处逐条：(文件, 改前片段, 改后片段们, 处数, 改前 file:line)。
#:
#: 重复文案按"处数"断言（三处 `proof_manuscript=` 建议逐字相同、两处"稿没有落盘"
#: 逐字相同）：`sum(处数)` 必须正好 33，否则这张表自己就是真空。
_EDITS = (
    (_REGISTER, "如 F 的 `reports/f-proof-<稿号>.md`",
     ("DIR_OF['f-proof']}/f-proof-<稿号>.md",), 1, "458"),
    (_REGISTER, "B 的改写稿 `reports/b-proof-<命题号>.md`",
     ("B 的改写稿 `{_MFAM.DIR_OF['b-proof']}/b-proof-<B稿号>.md`",), 1, "459"),
    (_REGISTER, "落成 reports/b-proof-{sid_txt}.md",
     ("落成 `{_MFAM.DIR_OF['b-proof']}/b-proof-<B稿号>.md`",), 1, "591"),
    (_REGISTER, 'proof_manuscript="reports/b-proof-{sid_txt}.md") 审这一份',
     ('proof_manuscript="{_MFAM.DIR_OF[\'b-proof\']}/b-proof-<B稿号>.md") 审这一份',),
     3, "599/612/633"),
    (_REGISTER, 'proof_manuscript="reports/b-proof-{sid_txt}.md") 重审',
     ('proof_manuscript="{_MFAM.DIR_OF[\'b-proof\']}/b-proof-<B稿号>.md") 重审',),
     1, "623"),
    (_REGISTER, "（`reports/e-num-<实验号>.md`），而它读不成：",
     ("{_MFAM.DIR_OF['e-num']}/e-num-<实验号>.md`），",), 1, "3831"),
    (_REGISTER, "`reports/b-proof-<号>.md` → 派 V 拿签",
     ("{_MFAM.DIR_OF['b-proof']}/b-proof-<B稿号>.md` → 派 V 拿签",), 1, "3906"),
    (_REGISTER, "先落一份 `reports/f-proof-<稿号>.md`",
     ("先落一份 `{_MFAM.DIR_OF['f-proof']}/f-proof-<稿号>.md`",), 1, "4922"),
    (_REGISTER, "`reports/b-proof-<命题号>.md`），三节",
     ("{_MFAM.DIR_OF['b-proof']}/b-proof-<B稿号>.md`），三节",), 1, "4924"),
    (_REGISTER, '（`reports/b-proof-"',
     ("（`{_MFAM.DIR_OF['b-proof']}/` 下没有新增",), 2, "5130/5497"),
    (_REGISTER, "确认工作区 `reports/` 可写",
     ("确认工作区 `{_MFAM.DIR_OF['b-proof']}/` 可写",), 1, "5556"),
    (_REGISTER, "`reports/b-proof-{stmt_id_now}.md` 可写",
     ("`{_MFAM.DIR_OF['b-proof']}/b-proof-<B稿号>.md` 可写",), 1, "5575"),
    (_REGISTER, "（`reports/f-proof-<稿号>.md` —— 稿号由 F 自己发",
     ("{_MFAM.DIR_OF['f-proof']}/f-proof-<稿号>.md` —— 稿号由 F 自己发",), 1, "6734"),
    (_REGISTER, "（`reports/e-proof-<实验号>.md` / `reports/e-num-<实验号>.md` / ",
     ("{_MFAM.DIR_OF['e-proof']}/e-proof-<实验号>.md` / ",
      "{_MFAM.DIR_OF['e-num']}/e-num-<实验号>.md` / "), 1, "6760"),
    (_REGISTER, "`reports/f-proof-*.md`），再给命题号",
     ("{_MFAM.DIR_OF['f-proof']}/f-proof-*.md`），",), 1, "6761"),
    (_REGISTER, "规范名（`reports/<族>-<号>[-p<N>].md`）",
     ("（`{_MFAM.MANUSCRIPT_ROOT}/<角色>/<族>-<号>.md`）",), 1, "7117"),
    (_REGISTER, "E 的 `reports/e-proof-*` / ",
     ("{_MFAM.DIR_OF['e-proof']}/e-proof-*` / ",
      "{_MFAM.DIR_OF['e-num']}/e-num-*`，"), 1, "7136"),
    (_REGISTER, "F 的 `reports/f-proof-*`，B 的 `reports/b-proof-*`）",
     ("{_MFAM.DIR_OF['f-proof']}/f-proof-*`，",
      "{_MFAM.DIR_OF['b-proof']}/b-proof-*`）"), 1, "7137"),
    (_REGISTER, "只收 `reports/` 下的 ",
     ("{_MFAM.MANUSCRIPT_ROOT}/<角色>/` 下的 ",
      "{_MFAM.DIR_OF['e-num']}/` 下的 `e-num-*"), 1, "8470"),
    (_VSIGNS, "`reports/(f|b|e)-proof-<数字>.md` 上，B 收录时",
     ("MANUSCRIPT_ROOT}/<角色>/(f|b|e)-proof-<数字>.md` 上，",), 1, "2141"),
    (_VSIGNS, "（`reports/<稿>#V签`）",
     ("MANUSCRIPT_ROOT}/<角色>/<稿>#V签`）",), 1, "2156"),
    (_VSIGNS, "（`reports/(f|b|e)-proof-<数字>.md`），",
     ("MANUSCRIPT_ROOT}/<角色>/", "(f|b|e)-proof-<数字>.md`），"), 1, "2176"),
    (_VSIGNS, "`reports/(f|b|e)-proof-<数字>[-pN].md` 的真文件名字，",
     ("MANUSCRIPT_ROOT}/<角色>/", "(f|b|e)-proof-<数字>.md` 的真文件名字，"),
     1, "2184"),
    (_VSIGNS, "（`reports/… #V签`）",
     ("MANUSCRIPT_ROOT}/… #V签`）",), 1, "2274"),
    (_VSIGNS, "（稿名 `reports/f-proof-<裸稿号>.md`）",
     ("dir_of('f-proof')}/f-proof-<裸稿号>.md`），",), 1, "3681"),
    (_VSIGNS, "`reports/(f|b|e)-proof-<数字>[-pN].md` 的真文件名字，也不是",
     ("MANUSCRIPT_ROOT}/<角色>/(f|b|e)-proof-<数字>.md` 的真文件名字，也不是",),
     1, "4040"),
    (_VSIGNS, "或让 E 交 `reports/e-proof-<实验号>.md`",
     ("dir_of('e-proof')}/e-proof-<实验号>.md`。",), 1, "4044"),
)

#: 33 处的总数（22 处 register 文案 + 3 处旧盘只读兼容 + 8 处 vsigns 文案）。
_TOTAL_SITES = 33


# ---------------------------------------------------------------- 扫描器


def _comment_lines(text: str) -> set[int]:
    """注释行号（`tokenize`）：注释里的旧名是开发面，不是 a 的射程。"""
    out: set[int] = set()
    try:
        for tok in tokenize.generate_tokens(io.StringIO(text).readline):
            if tok.type == tokenize.COMMENT:
                out.add(tok.start[0])
    except tokenize.TokenError:  # pragma: no cover —— 读不下去时宁可少判注释
        return out
    return out


def _docstring_lines(tree: ast.AST) -> set[int]:
    """docstring 覆盖的行号（模块 / 类 / 函数体的第一句字符串）。"""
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
    """全部字符串常量覆盖的行号（docstring 之外的都是运行期）。"""
    out: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            end = int(getattr(node, "end_lineno", node.lineno))
            out.update(range(node.lineno, end + 1))
    return out


def _visible_reports(text: str, legacy_lines: tuple[str, ...] = ()) -> list[tuple[int, str]]:
    """模型可见文案里还写 `reports/` 的行（旧盘只读兼容的代码行按原样放行）。"""
    tree = ast.parse(text)
    comments = _comment_lines(text)
    docs = _docstring_lines(tree)
    strings = _string_lines(tree)
    legacy = {line.strip() for line in legacy_lines}
    hits: list[tuple[int, str]] = []
    for number, line in enumerate(text.split("\n"), 1):
        if "reports/" not in line:
            continue
        if line.lstrip().startswith("#") or number in comments:
            continue          # 注释：开发面
        if number in docs:
            continue          # docstring：开发面
        if line.strip() in legacy:
            continue          # 旧盘只读兼容（逐行登记）
        hits.append((number, line.strip()))
    return hits


def _visible_text(text: str) -> str:
    """只留模型可见的行（去掉注释与 docstring），并把 f-string 的 `\\"` 归一成 `"`。

    a2 逐处核的是"模型读到的字符串里"的片段：docstring / 注释是开发面，不在射程内。
    """
    tree = ast.parse(text)
    comments = _comment_lines(text)
    docs = _docstring_lines(tree)
    kept = [line for number, line in enumerate(text.split("\n"), 1)
            if not (line.lstrip().startswith("#") or number in comments
                    or number in docs)]
    return "\n".join(kept).replace('\\"', '"')


# ---------------------------------------------------------------- a：教法已改


@pytest.mark.parametrize("path", (_REGISTER, _VSIGNS), ids=lambda p: p.name)
def test_a1_no_model_visible_string_names_reports_any_more(path: pathlib.Path) -> None:
    """a1：这两个文件的运行期字符串里不再把 `reports/` 当当前落点。

    只放行逐行登记的三处旧盘只读兼容代码字面量（`_LEGACY_CODE_LINES`）：它们不是
    给模型看的句子，只回答"这个旧名算不算同一条命题的稿"。`vsigns.py` 一处都不许留。
    """
    text = path.read_text(encoding="utf-8")
    tree = ast.parse(text)
    assert len(_string_lines(tree)) > 300, (
        "这个文件的字符串行数少得不像它 ⇒ 扫描器坏了，a1 的绿是真空")
    legacy = _LEGACY_CODE_LINES.get(path, ())
    hits = _visible_reports(text, legacy)
    assert hits == [], ("模型面文案还在教旧落点：", hits[:6])
    lines = text.split("\n")
    for line in legacy:
        assert line in text, ("登记的旧盘只读兼容行不见了（登记表自己漂了）", line)
        number = next(i for i, raw in enumerate(lines, 1) if raw.strip() == line)
        above = "\n".join(lines[max(0, number - 7):number - 1])
        assert "旧盘只读兼容" in above, (
            f"{path.name}:{number} 的旧盘只读兼容没有注释说明为什么保留：{line!r}")


def test_a2_all_33_sites_are_changed_one_by_one() -> None:
    """a2：33 处逐条 —— 改前片段 0 处、改后片段都在；两批同文各按处数核。"""
    legacy_total = sum(len(lines) for lines in _LEGACY_CODE_LINES.values())
    assert sum(row[3] for row in _EDITS) + legacy_total == _TOTAL_SITES, (
        "逐处表的处数加不到 33 ⇒ 表里有漏项或重复计")
    for path, before, after, _count, where in _EDITS:
        text = _visible_text(path.read_text(encoding="utf-8"))
        assert text.count(before) == 0, (
            f"{path.name} 改前那一句还在模型面文案里（原 :{where}）：{before!r}")
        for want in after:
            assert text.count(want) >= 1, (
                f"{path.name} 改后片段不在模型面文案里（原 :{where}）：{want!r}")
    register = _visible_text(_REGISTER.read_text(encoding="utf-8"))
    assert register.count(
        'proof_manuscript="{_MFAM.DIR_OF[\'b-proof\']}/b-proof-<B稿号>.md")') == 4, (
        "四处 V 送审建议（:599/:612/:623/:633）都该改成新落点")
    assert register.count("（`{_MFAM.DIR_OF['b-proof']}/` 下没有新增") == 2, (
        "两处「稿没有落盘」的拒信（:5130/:5497）都该指向新落点")


def test_a3_the_scanner_flags_a_planted_teaching_line() -> None:
    """a3（扫描器自测）：种一行模型面 `reports/` ⇒ 必被点出；注释 / docstring / 白名单不点。"""
    planted = (
        '"""模块 docstring：reports/x.md 不算模型面。"""\n'
        "# 注释里的 reports/x.md 也不算\n"
        'X = "reports/b-proof-000001.md"\n'
    )
    hits = _visible_reports(planted)
    assert hits == [(3, 'X = "reports/b-proof-000001.md"')], hits
    allow = ('Y = f"reports/{family}-proof-{sid}.md"\n')
    assert _visible_reports(allow, (allow.strip(),)) == []
    assert _visible_reports(allow) == [(1, allow.strip())]


# ---------------------------------------------------------------- b：旧盘 / 新盘都读得到


def _ws(tmp_path: pathlib.Path) -> tuple[Store, AgentB]:
    """一个空工作区 + 装配好的 B（形态闸钉成"已过"，其余走真秘书）。"""
    st = Store(tmp_path / "ws")
    st.init()
    return st, conftest.b_form_gate_ok(
        AgentB(st, extractor=None, extract_text=None, config={}))


def _manuscript() -> str:
    """一份三节齐全的 b-稿（b-族不需要 `## 数值结果`）。"""
    return ("- 命题类型：conjecture\n\n## 命题\n\n" + _PROPOSITION
            + "\n\n## 证明\n\n" + _PROOF + "\n\n## 依赖\n\n"
            "| 引用（F 的原话） | 命题号（stmt:NNNNNN） | 用在哪一步 | 路径号（第几条证明） |\n"
            "|---|---|---|---|\n")


def _write(st: Store, rel: str) -> pathlib.Path:
    """在工作区里落一份手稿（目录按需建）。"""
    path = pathlib.Path(st.root) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_manuscript(), encoding="utf-8")
    return path


def _seed(st: Store) -> None:
    """铺一行在册命题（preview 要一个"录到哪"的位置）。"""
    conftest.seed_statement_row(st, stmt_id="000042", statement_full=_PROPOSITION,
                                kind="conjecture", proof_text="")


def test_b1_the_old_reports_manuscript_is_still_readable(
        tmp_path: pathlib.Path) -> None:
    """b1：旧盘 `reports/b-proof-<号>.md` 在盘上 ⇒ preview 读得到（只读兼容没丢）。"""
    st, b = _ws(tmp_path)
    _seed(st)
    _write(st, "reports/b-proof-000042.md")
    got = b.ingest_manuscript(manuscript="reports/b-proof-000042.md",
                              target_stmt_id="000042", cells=["proof_text"],
                              mode="preview")
    assert got["ok"] is True, got
    assert got["manuscript"]["tier"] == "legacy", got["manuscript"]
    cell = got["cells"]["proof_text"]
    assert cell["outcome"] == "not_applicable", cell
    assert cell["value"] == _PROOF, cell
    applied = b.ingest_manuscript(manuscript="reports/b-proof-000042.md",
                                  target_stmt_id="000042", cells=["proof_text"],
                                  mode="apply")
    assert applied["ok"] is False, applied
    assert applied["refused"] == "manuscript_legacy_name", applied


def test_b2_the_new_landing_manuscript_is_readable_too(
        tmp_path: pathlib.Path) -> None:
    """b2：新盘 `manuscripts/B/b-proof-<号>.md` 在盘上 ⇒ preview 读得到（正控）。"""
    st, b = _ws(tmp_path)
    _seed(st)
    _write(st, "manuscripts/B/b-proof-000043.md")
    got = b.ingest_manuscript(manuscript="manuscripts/B/b-proof-000043.md",
                              target_stmt_id="000042", cells=["proof_text"],
                              mode="preview")
    assert got["ok"] is True, got
    assert got["manuscript"]["tier"] == "family", got["manuscript"]
    cell = got["cells"]["proof_text"]
    assert cell["outcome"] == "filled", cell
    assert cell["value"] == _PROOF, cell


def test_b3_the_legacy_same_proof_reading_still_answers(
        tmp_path: pathlib.Path) -> None:
    """b3：`_rewrite_reading_legacy` 仍把旧名认成"同一条命题的稿"，新名按新路径处理。"""
    _st, b = _ws(tmp_path)
    assert b._rewrite_reading_legacy(
        stmt_id="000042", row={}, rel="reports/b-proof-000042.md", rows=[]
    ) == (True, "canonical_name")
    assert b._rewrite_reading_legacy(
        stmt_id="", row={}, rel="reports/b-proof-000099.md", rows=[]
    ) == (True, "b_proof_prefix")
    assert b._rewrite_reading_legacy(
        stmt_id="", row={}, rel="manuscripts/B/b-proof-000099.md", rows=[]
    ) == (False, "b_proof_prefix")


def test_b4_the_old_number_is_reused_and_the_new_landing_gets_the_file(
        tmp_path: pathlib.Path) -> None:
    """b4：旧盘那份在 ⇒ `_land_b_manuscript` 复用它那个号，新稿写进 `manuscripts/B/`。

    旧文件不动：这一步是"同一份证明不要在盘上变成两份"，不是"把旧文件搬走"。
    """
    st, b = _ws(tmp_path)
    _seed(st)
    legacy = _write(st, "reports/b-proof-000042.md")
    got = b._land_b_manuscript(statement_id="000042", statement_full=_PROPOSITION,
                               proof_text=_PROOF, label="夹具")
    assert got.get("ok") is True, got
    assert got.get("legacy_path") == "reports/b-proof-000042.md", got
    assert got.get("manuscript_id") == "000042", got
    assert (pathlib.Path(st.root) / "manuscripts/B/b-proof-000042.md").is_file(), (
        "新落点没有写成", got.get("path"))
    assert legacy.is_file(), "旧盘那份被这一步动了（它只该被读、被复用号）"


# ---------------------------------------------------------------- c：反真空


def test_c_flipping_one_teaching_line_back_turns_a1_red() -> None:
    """c（反真空）：把一处教法改回 `reports/` ⇒ a1 的扫描器必须点名（两份文件各一处）。"""
    pairs = (
        (_REGISTER,
         "{_MFAM.DIR_OF['b-proof']}/b-proof-<B稿号>.md",
         "reports/b-proof-<B稿号>.md"),
        (_VSIGNS,
         "{_MFAM.MANUSCRIPT_ROOT}/<角色>/(f|b|e)-proof-<数字>.md",
         "reports/(f|b|e)-proof-<数字>.md"),
    )
    for path, now, back in pairs:
        text = path.read_text(encoding="utf-8")
        assert now in text, (path.name, "要反真空的那一处已经不在了", now)
        mutated = text.replace(now, back, 1)
        assert mutated != text
        hits = _visible_reports(mutated, _LEGACY_CODE_LINES.get(path, ()))
        assert hits, (
            f"{path.name} 把一处教法改回 `reports/` 之后 a1 竟然还是绿的"
            "（扫描器或白名单把它放过了）")
        assert any("reports/" in line for _n, line in hits), hits
