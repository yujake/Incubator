# -*- coding: utf-8 -*-
"""渲染后的 prompt 里「工具面」↔「这个角色真正拿得到的工具」：判据的共用扫描器。

## 这一层守什么

模型读到的工具名有两个来源：function-calling 的声明（与 `tools_lines` 同源）与
system prompt 里那段工具面。判据 `tests/test_the_rendered_prompt_names_only_its_own_tools.py`
问的是后者：「这一格渲染出来的工具面，点名的工具是不是恰好这个角色拿得到的那一组」。

## 判据形状（2026-11-23 PROMPT-SURFACE-DERIVE 改写：从注册表推导，零手工登记）

1. `expected = {spec.name for spec in build_registry(...).for_role(role)}`（真身，
   与生产同一个 `for_role`；带 `store` / `workspace_root` 的那一张注册表）；
2. 从 `AP.system_prompt(role)` 的「工具面段」（`TOOL_*` 的逐件声明 + `FACULTIES*`
   里那两行「可读 / 可改」清单）里抽 `组.动作` 形态的 dotted run；
3. 命注册工具名的 token 必须 ∈ `expected`；`expected` 里的每一件也必须在面上
   （少一件 = 模型不知道它拿得到）；
4. 面上一段 2 段的 dotted token 若不是真工具，必须能被「判据」解释成
   表.列 / 文件名 / 模块符号 / 返回字段路径 / `own.<动作>`；解释不了 ⇒ 红
   （那正是 `fs.reed` 一类错名的形态）。

旧机制（`EXEMPT` 77 条 + `temp/cl2/build_table.py::ANCHORS`）逐条登记「跨面提及」
（伙伴表引用 / 转述别人 / 否定句 / 命名空间），新增一处就要人肉找一句锚点。
本文件把那一层换掉：「工具面是提示词里唯一由 `for_role` 生成的那一块」，于是
「工具面点名的工具 ⊆ 真身」可以现算；伙伴表 / policy 里那些设计如此的跨角色引用
（"主控用 `conductor.closing`"、"由 G 用 `doc.build_document`"）不在这一块的射程
—— 它们不是「教本角色调它」，也不该逼出一张登记表。

## 「像工具名但不是工具」的判据（`_NON_TOOL_DOTTED_TOKENS` 的替代）

不是登记表，是逐类现算：

- 3 段及以上（`readings.acceptance.rows`）⇒ 路径 / 字段路径，不是工具；
- 头是 `schema.TABLES` 里的表名（`statements.proof_text`）⇒ 表.列；
- 末段是文件后缀（`.py` / `.json` / `.md` / `.tex` / `.pdf` / `.lean` / …）⇒ 文件名；
- 头是「能 import 到的模块」（`evidencebits` / `doc_tools` / `hashlib` /
  `agentflow.dispatchpolicy`）⇒ 模块符号，不是工具；
- 头是工具声明里出现过的返回 / 入参容器名（`meta` / `readings` / `stage_two` /
  `diff` / `refusal` / `self_assessment` …，从各工具的 `returns` / `params`、
  `capabilities` 的 action 返回声明、schema 类字段、`closing` 的 readings 键现算）
  ⇒ 返回字段路径；
- `own.<动作>` 且动作真的在动作表里 ⇒ 循环注册表里现装的那件工具。

「工具命名空间优先」：头是某个真工具的前缀时（`fs` / `conductor` / `review` /
`manuscripts` / `doc` / `table` …），模块 / 字段那几条不许兜底 —— 否则
`manuscripts.write` / `review.reprot` / `conductor.summonn` 会被当成模块函数放行。
这一条是「错名仍然红」的保证。
"""
from __future__ import annotations

import ast
import dataclasses
import functools
import importlib.util
import pathlib
import re
import sys
import warnings

from agentflow import agent_prompts as AP
from agentflow import capabilities as C
from agentflow import schema as S
from agentflow.promptkit import Scope

#: 一条 dotted run（2 段及以上；`/` 与 `-` 前不接，避免把路径片段切出来）。
#: 与旧 `TOOL_TOKEN` 的差别只在"整条吞下"：`readings.acceptance.rows` 现在是一整条
#: 3 段 token，于是「3 段 = 不是工具」这条判据才看得到它。
DOTTED_RUN = re.compile(
    r"(?<![A-Za-z0-9_./-])([a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)+)(?![A-Za-z0-9_])")

#: 2 段形状的工具名（给只需要「拼写查一下」的调用方；3 段路径不进射程）。
TOOL_TOKEN = re.compile(
    r"(?<![A-Za-z0-9_])([a-z][a-z0-9_]*\.[a-z][a-z0-9_]*)(?![A-Za-z0-9_])")

#: 「像工具名」的段数：工具名一律 `组.动作` 两段（`test_prompt_surface_is_derived_*`
#: 里逐件现算断言）；3 段及以上是路径 / 字段，不进射程。
TOOL_NAME_SEGMENTS = 2

#: 文件名后缀（末段命中即文件名，不是工具名）。`org` 收的是 `arxiv.org` 那一类域名。
FILE_EXTENSIONS: frozenset[str] = frozenset({
    "py", "pyi", "json", "jsonl", "md", "tex", "pdf", "lean", "org", "txt", "yml",
    "yaml", "html", "csv", "tsv", "log", "sh", "toml", "cfg", "ini", "bib", "png",
    "jpg", "svg", "zip", "gz",
})

#: 工具面段：`TOOL_00` … 逐件声明；`FACULTIES` / `FACULTIES_02` … 那两行
#: 「可读 N 件 / 可改 N 件」也是从 `for_role` 现算的同一组名字。
_FACE_SECTION = re.compile(r"^(?:TOOL_\d+|FACULTIES(?:_\d+)?)$")

_IDENT = re.compile(r"[a-z_][a-z0-9_]*")


@dataclasses.dataclass(frozen=True)
class Sources:
    """判据的全部"真身"来源（一次算齐，逐 token 判时只查表）。"""

    #: 产品里存在的全部工具名（`build_registry(...).names()`）。
    known_tools: frozenset[str]
    #: 工具命名空间的前缀集合（`fs` / `conductor` / `doc` …，由 `known_tools` 现算）。
    namespaces: frozenset[str]
    #: `schema.TABLES`（表.列 判据）。
    tables: frozenset[str]
    #: 返回 / 入参容器名（字段路径判据）。
    containers: frozenset[str]
    #: 能 import 到的模块名（模块符号判据）。
    module_stems: frozenset[str]
    #: 全部角色声明过的动作名（`own.<动作>` 判据）。
    actions: frozenset[str]


def surface(registry: object, role: str) -> set[str]:
    """该角色的工具面（`for_role` 是工具面的唯一读法）。"""
    return {str(spec.name) for spec in registry.for_role(role)}  # type: ignore[attr-defined]


def all_roles() -> tuple[str, ...]:
    """判据覆盖的角色：`schema.ROLES` + 主控（Lean 开档时含 L）。"""
    return tuple(S.ROLES) + (S.CONDUCTOR_ROLE,)


# ============================================================ 真身来源（现算）

def _package_files() -> list[pathlib.Path]:
    root = pathlib.Path(AP.__file__).resolve().parent
    return sorted(root.rglob("*.py"))


@functools.lru_cache(maxsize=1)
def _package_facts() -> tuple[frozenset[str], frozenset[str], frozenset[str]]:
    """扫一遍包：`(模块名, class 体字段名, readings 键)`。

    - 模块名：每个 `.py` 的 stem + 每个子包名 + 标准库顶层模块名（`hashlib` 那一类）；
    - class 体字段名：`AnnAssign` 的名字（dataclass 的 `stage_two` / `meta` …）；
    - readings 键：`X.readings["key"]` 形态的字符串键（`closing` 的读数结构真身）。
    """
    stems: set[str] = set(sys.stdlib_module_names)
    fields: set[str] = set()
    readings: set[str] = set()
    root = pathlib.Path(AP.__file__).resolve().parent
    stems.add(root.name)
    for p in root.iterdir():
        if p.is_dir() and (p / "__init__.py").exists():
            stems.add(p.name)
    for path in _package_files():
        stems.add(path.stem)
        try:
            # 源码里有一些合法的正则字面量带 `\d` 一类转义，`ast.parse` 会对它们发
            # `DeprecationWarning` —— 那是「别人的正文」，不是这一层的问题，这里只读 AST。
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", DeprecationWarning)
                tree = ast.parse(path.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError):
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                for stmt in node.body:
                    if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                        fields.add(stmt.target.id)
            if isinstance(node, ast.Subscript):
                base = node.value
                if (isinstance(base, ast.Attribute) and base.attr == "readings"
                        and isinstance(node.slice, ast.Constant)
                        and isinstance(node.slice.value, str)):
                    readings.add(node.slice.value)
    return frozenset(stems), frozenset(fields), frozenset(readings)


def _registry_containers(registry: object) -> set[str]:
    """各工具 `returns` / `params` 与各动作 `returns` 里声明过的名字（现算）。"""
    out: set[str] = set()
    for name in registry.names():  # type: ignore[attr-defined]
        spec = registry.get(name)  # type: ignore[attr-defined]
        out |= set(_IDENT.findall(str(getattr(spec, "returns", "") or "")))
        params = getattr(spec, "params", None) or {}
        props = params.get("properties") if isinstance(params, dict) else None
        if isinstance(props, dict):
            out |= {str(k) for k in props}
    for role in all_roles():
        try:
            actions = C.actions_for(role)
        except Exception:  # Lean 关档时 L 不存在（`RoleHidden` 挂在 ValueError 下）
            continue
        for spec in actions:
            out |= set(_IDENT.findall(str(getattr(spec, "returns", "") or "")))
    return out


def _all_actions() -> set[str]:
    out: set[str] = set()
    for role in all_roles():
        try:
            out |= {str(a.action) for a in C.actions_for(role)}
        except Exception:
            continue
    return out


@functools.lru_cache(maxsize=32)
def _sources_cached(names: tuple[str, ...], containers: frozenset[str],
                    actions: frozenset[str]) -> Sources:
    stems, fields, readings = _package_facts()
    return Sources(
        known_tools=frozenset(names),
        namespaces=frozenset(n.split(".", 1)[0] for n in names),
        tables=frozenset(str(t) for t in S.TABLES),
        containers=frozenset(containers | fields | readings),
        module_stems=stems,
        actions=frozenset(actions),
    )


def sources(registry: object) -> Sources:
    """一份注册表对应的判据来源（`returns` / `params` 只与工具名集合有关，故按名字缓存）。"""
    names = tuple(sorted(str(n) for n in registry.names()))  # type: ignore[attr-defined]
    containers = frozenset(_registry_containers(registry))
    actions = frozenset(_all_actions())
    return _sources_cached(names, containers, actions)


@functools.lru_cache(maxsize=4096)
def _importable(token: str) -> bool:
    try:
        return importlib.util.find_spec(token) is not None
    except (ImportError, ModuleNotFoundError, ValueError, AttributeError):
        return False


# ============================================================ token 的判据分类

def dotted_runs(text: str) -> list[str]:
    """文本里全部 dotted run（保序、含重复；调用方自己去重）。"""
    return DOTTED_RUN.findall(text)


def token_kind(token: str, src: Sources) -> str:
    """这一条 dotted token 是什么（判据逐类现算，不是登记）。

    取值：`tool` / `own_action` / `table_field` / `file_name` / `module_symbol` /
    `module_path` / `field_path` / `path`（3 段及以上）/ `unresolved_tool`（长得像
    工具名、但上面每一条都不成立 —— 这正是要红的那一档）。
    """
    if token in src.known_tools:
        return "tool"
    parts = token.split(".")
    if len(parts) > TOOL_NAME_SEGMENTS:
        return "path"
    head, tail = parts
    if head == "own":
        return "own_action" if tail in src.actions else "unresolved_tool"
    if head in src.tables:
        return "table_field"
    if tail in FILE_EXTENSIONS:
        return "file_name"
    # 工具命名空间优先：`manuscripts.write` / `review.reprot` 不许被"模块/字段"兜底。
    if head in src.namespaces:
        return "unresolved_tool"
    if head in src.module_stems:
        return "module_symbol"
    if _importable(token):
        return "module_path"
    if head in src.containers:
        return "field_path"
    return "unresolved_tool"


def advertised_tools(text: str, src: Sources) -> set[str]:
    """这段文本里点名的「真工具」（注册表里存在的工具名）。"""
    return {tok for tok in dotted_runs(text) if tok in src.known_tools}


def foreign_tools(text: str, src: Sources, role: str, registry: object) -> list[str]:
    """这段文本点名了、而该角色工具面上没有的真工具（排序去重）。"""
    have = surface(registry, role)
    return sorted(advertised_tools(text, src) - have)


def unknown_tool_like_tokens(text: str, src: Sources) -> list[str]:
    """这段文本里"长得像工具名、却不是任何东西"的 token（排序去重）。

    3 段及以上、表.列、文件名、模块符号、返回字段路径、`own.<动作>` 都不在内 ——
    它们不是工具，模型照着写不会拿到 `unknown_action`。
    """
    out = {tok for tok in dotted_runs(text)
           if token_kind(tok, src) == "unresolved_tool"}
    return sorted(out)


def non_tool_tokens(text: str, src: Sources) -> dict[str, list[str]]:
    """按判据分类的"非工具" dotted token（读数用；空列表 = 这一类这次没出现）。"""
    rows: dict[str, set[str]] = {}
    for tok in dotted_runs(text):
        kind = token_kind(tok, src)
        if kind == "tool":
            continue
        rows.setdefault(kind, set()).add(tok)
    return {kind: sorted(toks) for kind, toks in sorted(rows.items())}


# ============================================================ 渲染面的工具面

def _assembled(role: str, registry: object, **kw: object):
    return AP.role_prompt_registry(role, registry=registry, **kw).assemble(Scope(role=role))


def tool_face_text(role: str, registry: object, *, full_text: str | None = None,
                   **kw: object) -> str:
    """这一格渲染面里的「工具面」：`TOOL_*` 逐件声明 + `FACULTIES*` 的可读 / 可改行。

    `full_text` 给了就逐段核对"这一段真的在整份渲染文本里"（防止有人改段名后，
    这里还在扫一段不存在于提示词里的旧文本 —— 那会让判据变成空转）。
    """
    asm = _assembled(role, registry, **kw)
    parts: list[str] = []
    for section in asm.sections:
        if not _FACE_SECTION.match(section.name):
            continue
        # Lean 关档时 `system_prompt` 末尾会把整份文本过一遍 `_apply_no_lean_variant`
        # （开档时它是恒等变换）；每一段也过同一道，否则关档那几段核不上整份文本。
        body = AP._apply_no_lean_variant(section.render(asm.scope))
        if not body:
            continue
        if full_text is not None and body not in full_text:
            raise AssertionError(
                f"{role}: 工具面段 {section.name} 的正文不在整份渲染文本里 "
                "⇒ 提示词装配与判据的扫描面分家了")
        parts.append(body)
    return "\n\n".join(parts)


def face_readings(role: str, registry: object, text: str, src: Sources) -> dict[str, object]:
    """这一格工具面的读数（给判据打印，也给报告逐角色列）。"""
    expected = surface(registry, role)
    advertised = advertised_tools(text, src)
    return {
        "role": role,
        "expected": len(expected),
        "advertised": len(advertised),
        "missing": sorted(expected - advertised),
        "cross_face": sorted(advertised - expected),
        "face_chars": len(text),
        "non_tool": non_tool_tokens(text, src),
    }


def scan_tool_face(role: str, text: str, registry: object, src: Sources | None = None) -> list[str]:
    """扫这一格工具面，返回逐条问题（空列表 = 全在真身里、且没有错名）。"""
    facts = sources(registry) if src is None else src
    expected = surface(registry, role)
    advertised = advertised_tools(text, facts)
    out: list[str] = []
    for tok in sorted(advertised - expected):
        out.append(f"{role}: {tok}（工具面点名了该角色拿不到的工具）")
    for tok in sorted(expected - advertised):
        out.append(f"{role}: {tok}（工具面上读不到它 —— 模型不知道这一件拿得到）")
    for tok in unknown_tool_like_tokens(text, facts):
        out.append(f"{role}: {tok}（长得像工具名，但注册表里没有、也不是路径/字段/模块名）")
    return out
