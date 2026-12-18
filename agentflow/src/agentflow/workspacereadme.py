# -*- coding: utf-8 -*-
"""工作区根的 `README.md`：从系统清单现算，初始化时只在缺失时落一份。

## 它回答什么

用户第一次进一个 agentflow 工作区时，根上会出现一堆系统目录与文件（`data/`、
`library/`、`work/`、`.agentflow-workspace` …）。这一份说明书回答三件事：

1. 每个目录是干什么的；
2. 每个系统文件的名字、格式、谁写它、会不会被覆盖、能不能删；
3. 跑起来之后还会出现哪些文件与目录（不局限于初始化那一刻就有的那些）。

## 三条硬约束

- 系统清单的唯一来源是 `projects.system_paths()`：本模块不抄第二份文件名清单。
  清单里有的路径在本模块里没有文案 => :class:`DescriptionMissing`，调用方必须
  把它报成一条读数（不许静默漏一节）。
- 目录的可点击目录只用 Markdown 文内锚点（`- [data/](#data)` 指向 `## data/`）：
  不出现 `http(s)://` 外链，也不指向工作区里的别的文件。
- 只在 `README.md` 缺失时写。已存在就一个字节都不改（用户自己的 README 优先）。

## 为什么表名/列名/论文包文件名要现算

`data/*.json` 的表名与列、`manuscripts/` 的族与命名、`out/package/` 的文件名都
有各自的唯一真身（`schema.TABLES`、`manuscriptfamily.FAMILIES`、
`papermapping` / `papercompile` / `closing` 的常量）。这一份 README 里出现的这些
名字全部从真身取；:func:`check_references` 在写盘之前再按真身核一遍，核不过就
不写（于是"README 里写了一个不存在的表名"在初始化那一刻就被挡住）。
"""

from __future__ import annotations

import ast
import dataclasses
import inspect
import re
import sys
from pathlib import Path
from typing import Any, Mapping

from . import schema as S
from .workspacereadme_text import (
    DIR_INTROS,
    ROOT_FILE_NOTES,
    RUNTIME_ROWS,
    SYSTEM_NOTES,
    TABLE_PURPOSE,
    TABLE_WRITER,
    Entry,
    RuntimeRow,
)

__all__ = [
    "README_NAME",
    "DescriptionMissing",
    "ReadmeSelfCheckFailed",
    "Entry",
    "RuntimeRow",
    "anchor_of",
    "build",
    "check_references",
    "link_problems",
    "seed_and_report",
    "seed_workspace_readme",
]

#: 说明书文件名（工作区根）。
README_NAME = "README.md"

#: 根上不属于任何系统目录的那一段，在目录里的锚点/标题。
ROOT_SECTION = "根目录上的文件"


class DescriptionMissing(RuntimeError):
    """系统清单里有、描述表里没有的项（调用方要把它报成一条读数）。"""

    def __init__(self, names: list[str]) -> None:
        self.names = tuple(names)
        super().__init__(
            "README 描述表缺项（系统清单/布局表里有，文案表里没有）："
            + "、".join(self.names))


class ReadmeSelfCheckFailed(RuntimeError):
    """README 写盘之前按真身自检失败（名字对不上、锚点对不上）。"""

    def __init__(self, problems: list[str]) -> None:
        self.problems = tuple(problems)
        super().__init__("README 自检失败：" + "；".join(self.problems))


# ---------------------------------------------------------------- 小工具


def anchor_of(heading: str) -> str:
    """一个 Markdown 标题对应的文内锚点（GitHub 风格：小写、去标点、空格变连字符）。"""
    text = heading.strip().lower().replace("`", "")
    text = re.sub(r"[^\w\u4e00-\u9fff\s-]", "", text)
    return re.sub(r"\s+", "-", text).strip("-")


def _rel(path: Path, base: Path) -> str:
    """系统路径的工作区相对写法（与 `projects._rel` 同一口径）。"""
    try:
        return path.relative_to(base).as_posix()
    except ValueError:
        return path.as_posix()


def _table_index() -> dict[str, str]:
    """`data/<文件>` -> 表名（清单来自 `schema.TABLES`，不手抄）。"""
    return {f"data/{spec['file']}": table for table, spec in S.TABLES.items()}


def _keys_of(row_cls: Any) -> tuple[str, ...]:
    """行类型的字段名（dataclass 顺序，取前 8 个作为"关键键"）。"""
    return tuple(f.name for f in dataclasses.fields(row_cls))[:8]


def _receipt_keys() -> tuple[str, ...]:
    """`papercompile` 的编译回执键：从 `compile_paper` 源码里的 `receipt = {...}` 现取。"""
    from . import papercompile as PC

    tree = ast.parse(inspect.getsource(PC.compile_paper))
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign):
            continue
        if not any(isinstance(t, ast.Name) and t.id == "receipt" for t in node.targets):
            continue
        if isinstance(node.value, ast.Dict):
            keys = tuple(str(k.value) for k in node.value.keys
                         if isinstance(k, ast.Constant) and isinstance(k.value, str))
            if keys:
                return keys
    raise DescriptionMissing(["papercompile.compile_paper 里的 receipt 键（AST 里找不到）"])


def _session_rows() -> tuple[RuntimeRow, ...]:
    """`sessions/` 的预期文件：会话事件流的 kind 常量从真身现取。"""
    from . import clockbase as CB
    from . import sessions as SS
    from . import userio as U

    bus = " / ".join(f"`{k}`" for k in CB.EVENT_KINDS)
    work = " / ".join(f"`{k}`" for k in CB.WORK_EVENT_KINDS)
    named = " / ".join(f"`{k}`" for k in (SS.QUESTION_EVENT_KIND,
                                           SS.ANSWER_EVENT_KIND,
                                           U.DELIVERY_EVENT_KIND))
    return (RuntimeRow(
        shape="`sessions/<会话号>.jsonl`",
        format="JSONL：一行一个事件，必带 `kind` 与 `ts`，常带 `role` / `task_id` / "
               "`payload` / `ok` / `usd`；kind 由各写点给，带常量的是 "
               f"{named}（sessions / userio）与 {work}（clockbase.WORK_EVENT_KINDS）。"
               f"时钟事件总线另有自己的 clockbase.EVENT_KINDS（{bus}），"
               "那是喂时钟观测窗的事件，不是会话行",
        writer="sessions.append（agent_loop / conductor / userio 等写点）",
        lifecycle="只追加；进程中断后仍可逐行读，坏行单独报出"),)


def _manuscript_rows() -> tuple[RuntimeRow, ...]:
    """`manuscripts/` 的预期文件：从 `manuscriptfamily.FAMILIES` 逐族现算。"""
    from . import manuscriptfamily as MF

    rows: list[RuntimeRow] = []
    for family in MF.FAMILY_ORDER:
        spec = MF.FAMILIES[family]
        if not spec.directories:
            continue
        example = MF.relpath(family, "000006")
        sign = "要 V 签" if spec.needs_sign else "不参与 V 签"
        role = family.split("-")[0].upper()
        rows.append(RuntimeRow(
            shape=f"`{example}`",
            format=f"Markdown 手稿（族 `{family}`，前缀 `{spec.prefix}`，号 4-6 位；"
                   f"{sign}）",
            writer=f"{role} 的手稿写口（族名到目录由 manuscriptfamily 定）",
            lifecycle="稿号只增不复用；签名后的稿不覆盖"))
    rows.append(RuntimeRow(
        shape=f"`{MF.RESEARCH_DIR}/RESEARCH.md` 与 `{MF.RESEARCH_DIR}/<问题号>-research.md`",
        format="Markdown 研究稿（D 的跨趟报告与逐问题报告）",
        writer="D 的研究循环",
        lifecycle="新报告另起名字；同名由写口拦"))
    return tuple(rows)


def _paper_rows() -> tuple[RuntimeRow, ...]:
    """`out/` 的预期文件：论文包的名字与回执键从真身现取。"""
    from . import closing as CL
    from . import papercompile as PC
    from . import papermapping as PM

    receipt = _receipt_keys()
    rows = [
        RuntimeRow(
            shape=f"`{PC.PACKAGE_REL[0]}/{PC.PACKAGE_REL[1]}/{PC.TEX_NAME}`",
            format="TeX 正文主件（G 一段段写；框架不代写）",
            writer="G 的成文写口",
            lifecycle="定稿前可改；编 PDF 读它"),
        RuntimeRow(
            shape=f"`{PC.PACKAGE_REL[0]}/{PC.PACKAGE_REL[1]}/{PC.PDF_NAME}`",
            format="编译出来的 PDF（与回执里的 `pdf_sha256` 对得上才算这一版）",
            writer="papercompile.compile_paper",
            lifecycle="每次编译整体重写"),
        RuntimeRow(
            shape=f"`{PC.PACKAGE_REL[0]}/{PC.PACKAGE_REL[1]}/{PC.RECEIPT_NAME}`",
            format="JSON 编译回执，键 " + " / ".join(f"`{k}`" for k in receipt),
            writer="papercompile.compile_paper",
            lifecycle="每次编译整体重写（旧回执不保留）"),
        RuntimeRow(
            shape=f"`{PC.PACKAGE_REL[0]}/{PC.PACKAGE_REL[1]}/{PM.MAPPING_JSON_NAME}`",
            format="JSON 产出对应表：一行一条「正文里的哪个断言由哪条台账证据支撑」",
            writer="G 的 doc.write_mapping",
            lifecycle="由 G 显式重写；下游的 md / 附录由它现算"),
        RuntimeRow(
            shape=f"`{PC.PACKAGE_REL[0]}/{PC.PACKAGE_REL[1]}/{PM.MAPPING_MD_NAME}`",
            format="Markdown：MAPPING.json 的人读版",
            writer="papermapping 的渲染",
            lifecycle="由 MAPPING.json 现算，手改会被覆盖"),
        RuntimeRow(
            shape=f"`{PC.PACKAGE_REL[0]}/{PC.PACKAGE_REL[1]}/{PM.APPENDIX_FILE_NAME}`",
            format="TeX 附录：把产出对应表排进正文",
            writer="papermapping.render_appendix",
            lifecycle="由 MAPPING.json 现算，手改会被覆盖"),
        RuntimeRow(
            shape=f"`{PC.PACKAGE_REL[0]}/{PC.PACKAGE_REL[1]}/{PM.AI_DISCLOSURE_FILE_NAME}`",
            format="TeX 固定声明：AI / agentflow 使用声明（论文末尾，`main.tex` 以 `\\input{ai-disclosure}` 引入）",
            writer="papermapping.render_ai_disclosure",
            lifecycle="固定文字，由 write_appendix 重写；手改会被覆盖"),
        RuntimeRow(
            shape=f"`{CL.ACCEPTANCE_TARGETS_NAME}`",
            format="JSON 验收目标：每行 `id` / `kind` / `min` 或 `max` 或 `na` / `note`；"
                   "收工门按它逐行现算",
            writer="G（机器可判的那一份由收工门读）",
            lifecycle="定稿时重写；名字不许改"),
        RuntimeRow(
            shape=f"`{CL.ACCEPTANCE_HUMAN_REL}`",
            format="Markdown：验收目标的人读版",
            writer="G",
            lifecycle="定稿时重写；名字不许改"),
    ]
    return tuple(rows)


def _out_subsystems_row() -> RuntimeRow:
    """`out/<子系统>/` 的一行：子目录名从 `wellformed.naming.OUT_DIRS` 现取。"""
    from .wellformed import naming as NAM

    names = " / ".join(f"`out/{n}/`" for n in NAM.OUT_DIRS)
    return RuntimeRow(
        shape=names,
        format="各子系统的固定落点（每个子目录只装它自己那一族产物，文件格式由该子系统定）",
        writer="各子系统（clock / report / package / roster / secretary …）",
        lifecycle="各写口按固定名字落；不要改名或搬目录")


def _runtime_rows(dirname: str) -> tuple[RuntimeRow, ...]:
    """一个顶层目录的"跑起来之后会出现的文件"；缺项 => DescriptionMissing。"""
    if dirname == "manuscripts":
        return _manuscript_rows()
    if dirname == "sessions":
        return _session_rows()
    if dirname == "out":
        return _paper_rows() + (_out_subsystems_row(),)
    rows = RUNTIME_ROWS.get(dirname)
    if not rows:
        raise DescriptionMissing([f"{dirname}/ 的运行期文件表（RUNTIME_ROWS）"])
    return rows


def _root_rows(system_rels: set[str]) -> tuple[RuntimeRow, ...]:
    """根上的运行期文件：名单来自 `naming.ROOT_FILES`，去掉 system_paths 已覆盖的。"""
    from .wellformed import naming as NAM

    rows: list[RuntimeRow] = []
    missing: list[str] = []
    for name in NAM.ROOT_FILES:
        if name in system_rels or name == README_NAME:
            # `.agentflow-workspace` 在系统路径那一节；`README.md` 就是本文件，
            # 开头已经说明它自己在"不要手改"里可改、初始化只补缺。
            continue
        note = ROOT_FILE_NOTES.get(name)
        if note is None:
            missing.append(f"{name}（ROOT_FILE_NOTES）")
            continue
        rows.append(RuntimeRow(
            shape=f"`{name}`",
            format=note.what,
            writer=note.writer,
            lifecycle=f"覆盖：{note.overwritten}；删除：{note.deletable}"))
    if missing:
        raise DescriptionMissing(missing)
    return tuple(rows)


def _system_entry(rel: str, table_by_file: Mapping[str, str]) -> Entry:
    """一个系统路径的文案：表文件现算，其余读 SYSTEM_NOTES。"""
    table = table_by_file.get(rel)
    if table is not None:
        spec = S.TABLES[table]
        purpose = TABLE_PURPOSE.get(table)
        writer = TABLE_WRITER.get(table)
        missing = []
        if purpose is None:
            missing.append(f"表 `{table}`（TABLE_PURPOSE）")
        if writer is None:
            missing.append(f"表 `{table}`（TABLE_WRITER）")
        if missing:
            raise DescriptionMissing(missing)
        row_cls = spec["row"]
        keys = "、".join(f"`{k}`" for k in _keys_of(row_cls))
        what = (
            f"{purpose}。格式：JSON 行表（`{{\"schema_version\": {S.SCHEMA_VERSION}, "
            f"\"rows\": [...]}}`，一行一个对象）；表名 `{table}`，行类型 "
            f"`{row_cls.__name__}`，主键 `{spec['id_field']}`；关键键：{keys}")
        return Entry(
            what=what,
            overwritten="初始化只补缺（已有不动），`init --force` 会清空重写",
            deletable="整表可删（等于丢这张表的历史，下次初始化补一张空表）",
            writer=str(writer))
    note = SYSTEM_NOTES.get(rel)
    if note is None:
        raise DescriptionMissing([f"{rel}（SYSTEM_NOTES）"])
    return note


# ---------------------------------------------------------------- 渲染


def _bullet(rel: str, entry: Entry, *, is_dir: bool) -> str:
    """一条系统路径的列表项（路径用反引号原样写出，便于逐条对拍）。"""
    suffix = "（目录）" if is_dir else ""
    return (f"- `{rel}`{suffix} — {entry.what}。"
            f"覆盖：{entry.overwritten}；删除：{entry.deletable}；写者：{entry.writer}。")


def _render_runtime_table(rows: tuple[RuntimeRow, ...]) -> list[str]:
    """运行期文件表（表格行；不与系统路径的列表项混在一起）。"""
    out = ["| 文件形态 | 格式 | 谁写它 | 追加/覆盖 |", "|---|---|---|---|"]
    for row in rows:
        out.append(f"| {row.shape} | {row.format} | {row.writer} | {row.lifecycle} |")
    return out


def build(root: Path | str) -> str:
    """现算一份 README 全文。缺文案 => DescriptionMissing；自检不过 => ReadmeSelfCheckFailed。"""
    from . import projects as P
    from .wellformed import naming as NAM

    base = Path(root).resolve()
    rels = [_rel(p, base) for p in P.system_paths(base)]
    table_by_file = _table_index()
    system_rels = set(rels)

    # ---- 先把所有文案要齐：缺任何一项都在写盘之前报出来（不写半份 README）。
    entries = {rel: _system_entry(rel, table_by_file) for rel in rels}
    missing_dirs = [f"{name}/（DIR_INTROS）" for name in NAM.A_TOP_DIRS
                    if name not in DIR_INTROS]
    if missing_dirs:
        raise DescriptionMissing(missing_dirs)
    runtime: dict[str, tuple[RuntimeRow, ...]] = {}
    for name in NAM.A_TOP_DIRS:
        runtime[name] = _runtime_rows(name)
    root_rows = _root_rows(system_rels)

    # ---- 目录（按布局规范的顺序）+ 根文件一段。
    sections = list(NAM.A_TOP_DIRS) + [ROOT_SECTION]
    toc: list[str] = []
    for name in sections:
        heading = ROOT_SECTION if name == ROOT_SECTION else f"{name}/"
        intro = ("工作区根上的固定文件：一份工作区标记（初始化时落），"
                 "以及几份运行中按需出现的文件。" if name == ROOT_SECTION
                 else DIR_INTROS[name])
        toc.append(f"- [{heading}](#{anchor_of(heading)}) — {intro}")

    lines: list[str] = [
        "# 这是一个 agentflow 工作区",
        "",
        "本目录是一个 agentflow 工作区（面向数学研究的多智能体协同框架）。"
        "根上的这份 `README.md` 由系统初始化时生成，介绍工作区里会出现的系统文件与目录。",
        "",
        "怎么读：先看下面的目录，点一下跳到对应小节；每一节先说这个目录是干什么的，"
        "再列「初始化就会有的文件」与「跑起来之后会出现的文件」，每条写清名字、格式、"
        "谁写它、会不会被覆盖、能不能删。",
        "",
        "不要手改：`data/` 下的 JSON 表、`data/counters.json`、`data/events.jsonl` 与 "
        "`.agentflow-workspace` 是系统台账与戳记，手改会让历史读数与台账对不上；"
        "要清空重来请用 `agentflow init --force`（那会覆盖表）。这份 `README.md` "
        "自己可以改：初始化只在它缺失时补一份，已有就一个字节都不动。",
        "",
        "## 目录",
        "",
        *toc,
        "",
    ]

    for name in sections:
        heading = ROOT_SECTION if name == ROOT_SECTION else f"{name}/"
        lines += [f"## {heading}", ""]
        if name == ROOT_SECTION:
            lines += ["工作区根上的固定文件：一份工作区标记（初始化时落），"
                      "以及几份运行中按需出现的文件。", ""]
            group_rels = [rel for rel in rels
                          if rel not in NAM.A_TOP_DIRS and "/" not in rel]
        else:
            lines += [DIR_INTROS[name], ""]
            group_rels = [rel for rel in rels
                          if rel != ROOT_SECTION and rel.split("/")[0] == name]

        if group_rels:
            lines += ["### 初始化就会有的文件", ""]
            for rel in group_rels:
                lines.append(_bullet(rel, entries[rel],
                                     is_dir=(base / rel).is_dir()))
            lines.append("")
        elif name != ROOT_SECTION:
            lines += ["### 初始化就会有的文件", "",
                      "这个目录初始化时不建：第一次用到它时才会出现。", ""]

        lines += ["### 跑起来之后会出现的文件与格式", ""]
        rows = root_rows if name == ROOT_SECTION else runtime[name]
        if name == ROOT_SECTION:
            lines += ["根上还有这几份固定文件（初始化时不建，运行中按需出现）：", ""]
        lines += _render_runtime_table(rows)
        lines.append("")

    text = "\n".join(lines).rstrip("\n") + "\n"
    problems = link_problems(text) + check_references(text)
    if problems:
        raise ReadmeSelfCheckFailed(problems)
    return text


# ---------------------------------------------------------------- 写盘


def seed_workspace_readme(root: Path | str) -> dict[str, Any]:
    """在工作区根上补一份 README（只补缺）。

    返回读数：`written` / `reason` / `path` / `duplicates`。已有 README 时
    `written=False, reason="exists"`，一个字节都不改（sha 由调用方现算）。
    描述表缺项时不写盘，`reason="missing_descriptions"`，`missing` 逐条点名。
    """
    base = Path(root).resolve()
    path = base / README_NAME
    if path.exists():
        return {"written": False, "reason": "exists", "path": str(path),
                "missing": []}
    try:
        text = build(base)
    except DescriptionMissing as exc:
        return {"written": False, "reason": "missing_descriptions",
                "path": str(path), "missing": list(exc.names)}
    try:
        with path.open("x", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
    except FileExistsError:
        # 另一个进程刚好先写了：按"已有就一个字节都不改"处理。
        return {"written": False, "reason": "exists", "path": str(path),
                "missing": []}
    except OSError as exc:
        return {"written": False, "reason": "write_failed", "path": str(path),
                "missing": [], "error": f"{type(exc).__name__}: {exc}"}
    return {"written": True, "reason": "created", "path": str(path),
            "missing": [], "bytes": len(text.encode("utf-8"))}


def seed_and_report(root: Path | str, *, cmd: str = "readme") -> dict[str, Any]:
    """补一份 README，并把"描述表缺项"印成一条点名读数（初始化入口共用）。"""
    got = seed_workspace_readme(root)
    missing = list(got.get("missing") or [])
    if missing:
        print(f"[{cmd}] {README_NAME} 没生成：系统清单/布局表里有 "
              f"{len(missing)} 项没有描述文案：" + "、".join(missing),
              file=sys.stderr)
    return got


# ---------------------------------------------------------------- 自检（也用做判据）


_BULLET_RE = re.compile(r"^- `(?P<rel>[^`]+)`(?:（目录）)? — ", re.MULTILINE)
_TABLE_LINE_RE = re.compile(
    r"^- `(?P<file>data/[^`]+\.json)` — .*?表名 `(?P<table>[a-z_]+)`，"
    r"行类型 `(?P<row>[A-Za-z_]+)`，主键 `(?P<id>[a-z_]+)`；"
    r"关键键：(?P<keys>[^。]+)。")


def _mentions(text: str, name: str) -> bool:
    """`name` 有没有出现在某个反引号代码跨度里（可以是全路径的一部分）。"""
    return re.search(r"`[^`]*" + re.escape(name) + r"[^`]*`", text) is not None


def entries_in(text: str) -> list[str]:
    """README 里逐条列出的系统路径（`- `路径`` 开头的那些，按出现顺序）。"""
    return [m.group("rel") for m in _BULLET_RE.finditer(text)]


def link_problems(text: str) -> list[str]:
    """检查所有 Markdown 链接：目标只能是本文件里的 `#锚点`，且锚点真有对应标题。"""
    headings = set()
    for line in text.splitlines():
        m = re.match(r"^#{1,6} +(.*?)\s*$", line)
        if m:
            headings.add(anchor_of(m.group(1)))
    problems: list[str] = []
    for m in re.finditer(r"\]\(([^)]*)\)", text):
        target = m.group(1).strip()
        if not target.startswith("#"):
            problems.append(f"链接目标不是文内锚点：{target!r}")
        elif target[1:] not in headings:
            problems.append(f"锚点在本文件里找不到对应标题：{target!r}")
    return problems


def check_references(text: str) -> list[str]:
    """按真身核对 README 里出现的表名/列名/论文包文件名（对不上就返回问题）。"""
    from . import closing as CL
    from . import papercompile as PC
    from . import papermapping as PM

    problems: list[str] = []
    found_tables: list[str] = []
    for line in text.splitlines():
        m = _TABLE_LINE_RE.match(line)
        if not m:
            continue
        table = m.group("table")
        found_tables.append(table)
        spec = S.TABLES.get(table)
        if spec is None:
            problems.append(f"README 写了不存在的表名：{table!r}")
            continue
        if m.group("file") != f"data/{spec['file']}":
            problems.append(
                f"表 {table} 的文件对不上：README 写 {m.group('file')!r}，"
                f"真身是 data/{spec['file']!r}")
        if m.group("row") != spec["row"].__name__:
            problems.append(
                f"表 {table} 的行类型对不上：README 写 {m.group('row')!r}，"
                f"真身是 {spec['row'].__name__!r}")
        if m.group("id") != spec["id_field"]:
            problems.append(
                f"表 {table} 的主键对不上：README 写 {m.group('id')!r}，"
                f"真身是 {spec['id_field']!r}")
        allowed = {f.name for f in dataclasses.fields(spec["row"])}
        for key in re.findall(r"`([^`]+)`", m.group("keys")):
            if key not in allowed:
                problems.append(f"表 {table} 写了不存在的列：{key!r}")
    if sorted(found_tables) != sorted(S.TABLES):
        problems.append(
            "README 的台账表条目与 schema.TABLES 不一致："
            f"缺 {sorted(set(S.TABLES) - set(found_tables))}，"
            f"多 {sorted(set(found_tables) - set(S.TABLES))}")

    receipt = _receipt_keys()
    must = [PC.TEX_NAME, PC.PDF_NAME, PC.RECEIPT_NAME,
            PM.MAPPING_JSON_NAME, PM.MAPPING_MD_NAME, PM.APPENDIX_FILE_NAME,
            PM.AI_DISCLOSURE_FILE_NAME,
            str(CL.ACCEPTANCE_TARGETS_NAME).rsplit("/", 1)[-1],
            str(CL.ACCEPTANCE_HUMAN_REL).rsplit("/", 1)[-1],
            *receipt]
    for name in must:
        if not _mentions(text, name):
            problems.append(f"README 里缺论文包的权威名字：{name!r}")
    return problems
