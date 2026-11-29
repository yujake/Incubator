# -*- coding: utf-8 -*-
"""判据：命令有 docstring，文档写的命令真的存在（业主特别点的那一条：注释与文档）。

## 这一份守什么

三条都是"文档与实现同源"这件事的可执行形态：

| 判据 | 它钉的是 | 改坏之后的样子 |
|---|---|---|
| ① | parser 里每个子命令的 handler 都有 docstring，且那三段话齐（干什么 / 读写什么 / 实现方式） | 半年后没人说得清 `stats gates` 到底读不读台账 |
| ② | `docs/USER-GUIDE-CLI.md` 里出现的每个命令名都能在 parser（或四个入口）里找到 | 文档写了一条敲不通的命令（`draft/35` 把角色写成 `--role` 那次） |
| ④ | `docs/CLI-CONTRACT.md` 与 `docs/USER-GUIDE-CLI.md` 都在 `docs/INDEX.md` 里被点名 | 新写的文档没人找得到 |

> 2026-11-22 DOCS-CLEANUP（业主指令「内容过时就要归档」）：本文件原先的 ③ 两条
> （"USER-GUIDE 7.2 的 29 行新老对照表逐行可 `--help`"）随对象退役 ——
> 那份 `docs/USER-GUIDE.md` 已归档到 `draft/archive-docs/`（`INDEX.md` §3.2：它的网页清单
> 停在九页、缺 `错误动作` 页），而它的 7.2 表没有等价对象：CLI 册 §0.3 直接贴
> `--help-legacy` 的当次输出，不再维护第二份手抄表（"同一份数据抄两处"本来就是
> `DEVELOPMENT-SPEC.md` §0 点名的风险）。③ 守的"新旧逐字等价 / 对照表逐行可 `--help`"
> 两条不变式改由 `tests/test_cli_grouped_entry_points.py` 承担：它 ⑥ 逐行核
> `--help-legacy` 那张表（`test_every_row_of_the_legacy_table_is_executable`）、
> ② 核新旧落到同一个 `func`、③ 核 `canonical_argv` 折回（`test_every_new_path_folds_back_to_its_legacy_command`）。
> 只剩一条无承接者：原 ③ 的另一半"文档里那张表与 `--help-legacy` 是同一批行" ——
> 文档里那张表不存在了，这一条随对象消失，不另造第二份手抄表。
> 这不是放宽：② 的扫描面换成 CLI 册（2026-11-21 逐条实跑，命令名比旧册更多）。

## 为什么 ① 要"三段话"而不是"有 docstring 就行"

有 docstring 与"读完知道它读写哪张表"是两件事。这一轮的 docstring 规格是三条：
这条命令干什么 / 它读写了哪些表或文件 / 实现方式一句话。所以判据查的是里面有没有
`读写` 与 `实现` 这两个词 —— 那是三段话里的两段的记号（第三段由第一句承担）。
"有 docstring 就算过"只会让一句空的 TODO 也过。
"""
from __future__ import annotations

import argparse
import inspect
import io
import pathlib
import re
import shlex
from contextlib import redirect_stderr, redirect_stdout

import pytest

from agentflow import cli

DOCS = pathlib.Path(__file__).resolve().parents[1] / "docs"
USER_GUIDE = DOCS / "USER-GUIDE-CLI.md"
CONTRACT = DOCS / "CLI-CONTRACT.md"

#: 在文档里出现、但它不是一个命令的词（逐条给理由）。
#:
#: 三条，都是 CLI 册（`USER-GUIDE-CLI.md`，2026-11-21 逐条实跑）里真实出现的形态：
#: `workspace` 是工作区标记文件（`.agentflow-workspace`）的内容样本；`import` 来自代码块里的
#: `from agentflow import …`（正则把 `agentflow import` 读成了"agentflow 的子命令"）；
#: `run-digest` 是册子 §3.7 专门写「CLI 没有这条命令」那一节的反例词（"现算 29 条子命令里没有它"）。
NOT_A_COMMAND: frozenset[str] = frozenset({"workspace", "import", "run-digest"})


def _handlers() -> dict[str, object]:
    """26 个级联命令 + 二级子命令的 handler（键是"命令 [子命令]"）。"""
    parser = cli.build_parser()
    sub = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    out: dict[str, object] = {}
    for name, child in sub.choices.items():
        out[name] = child.get_default("func")
        nested = next((a for a in child._actions
                       if isinstance(a, argparse._SubParsersAction)), None)
        for inner, grand in (nested.choices.items() if nested is not None else ()):
            out[f"{name} {inner}"] = grand.get_default("func")
    return out


# ---------------------------------------------------------------- ① handler docstring


def test_every_subcommand_handler_has_a_three_part_docstring() -> None:
    """① 每个 handler 都有 docstring，且里面写着"读写"与"实现"两段。"""
    handlers = _handlers()
    assert len(handlers) >= 30, sorted(handlers)  # 反真空：扫描面真的读到子命令
    missing: list[str] = []
    thin: list[str] = []
    for path, func in sorted(handlers.items()):
        doc = inspect.getdoc(func) if func is not None else None
        if not doc:
            missing.append(path)
            continue
        if "读写" not in doc or "实现" not in doc:
            thin.append(path)
    assert not missing, f"这些子命令的 handler 没有 docstring：{missing}"
    assert not thin, f"这些 handler 的 docstring 缺『读写』或『实现』那一段：{thin}"


def test_every_subcommand_handler_is_a_named_function() -> None:
    """① 的反面：handler 不许是 lambda / 匿名可调用（否则它没有可写的 docstring）。

    为什么要有这一条：`set_defaults(func=lambda args: 0)` 也能跑，但它没法带注释 ——
    而"这条命令读写哪张表"正是靠注释活下来的。
    """
    for path, func in sorted(_handlers().items()):
        assert callable(func), path
        assert getattr(func, "__name__", "") not in ("", "<lambda>"), path


# ---------------------------------------------------------------- ② 文档里的命令名都真实存在


def _known_names() -> set[str]:
    names = set(cli.LEGACY_COMMANDS) | set(cli.GROUP_NAMES)
    return names


def test_every_command_named_in_the_user_guide_really_exists() -> None:
    """② CLI 册里出现的每个 `agentflow <词>` 都必须是真的命令或入口组。"""
    text = USER_GUIDE.read_text(encoding="utf-8")
    found = [(m.group(1), m.start()) for m in re.finditer(r"agentflow\s+([a-z][a-z0-9-]*)", text)]
    assert len(found) >= 20, f"扫描面只读到 {len(found)} 处命令名（判据失去对象）"
    known = _known_names()
    bad = sorted({word for word, _pos in found
                  if word not in known and word not in NOT_A_COMMAND})
    assert not bad, f"USER-GUIDE-CLI.md 里写了不存在的命令：{bad}"


# ---------------------------------------------------------------- ③ 对照表逐行可执行（已随对象退役）
#
# 2026-11-22 DOCS-CLEANUP：这一节原有的两条判据（`test_every_row_of_the_mapping_table_is_executable`
# 与 `test_the_mapping_table_matches_the_help_legacy_page`）读的是 `docs/USER-GUIDE.md` §7.2 那张
# 29 行新老对照表。那份文档已于 2026-11-22 归档到 `draft/archive-docs/`（`INDEX.md` §3.2），
# 表本身没有等价对象（CLI 册 §0.3 直接贴 `--help-legacy` 的当次输出，刻意不再手抄第二份）。
# 两条都按业主口径「删该断言」处置，不是 skip / xfail / 放宽：
#   · "新旧折回同一 argv" ⇒ 由 `tests/test_cli_grouped_entry_points.py::test_every_new_path_folds_back_to_its_legacy_command` 承担；
#   · "对照表逐行可 `--help`" ⇒ 由同文件 `test_every_row_of_the_legacy_table_is_executable` 承担（对象是 `--help-legacy` 那一份表本身）；
#   · "文档里那张表与 `--help-legacy` 同一批行" ⇒ 无承接者（文档表已不存在）。


# ---------------------------------------------------------------- ④ 文档索引


def test_the_new_and_updated_docs_are_indexed() -> None:
    """④ `docs/INDEX.md` 点名了 CLI 册与 CLI-CONTRACT（否则没人找得到它们）。"""
    index = (DOCS / "INDEX.md").read_text(encoding="utf-8")
    assert "USER-GUIDE-CLI.md" in index, "INDEX.md 里没有 USER-GUIDE-CLI.md"
    assert "CLI-CONTRACT.md" in index, (
        "INDEX.md 里没有 CLI-CONTRACT.md —— 新增的契约文档要在索引里有一行")
