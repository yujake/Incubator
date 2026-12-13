# -*- coding: utf-8 -*-
"""受控词表 `side_effect` 现在有四档：四处文档与 `tools/base.py` 的 docstring 必须与
`agentspec.SIDE_EFFECTS` 一致（2026-12-11，`write_own` 落进词表之后）。

## 为什么要有这一份

`write_own`（2026-12-11，p374）加进 `agentspec.SIDE_EFFECTS` / `tools.base.SIDE_EFFECTS`
之后，五处还在写「三取值 / 只有三个取值」：`ROLE-SPECS.md` 的受控词表那一段、
`ROLE-SPECS-APPENDIX.md` 的历史读数注记、`DESIGN-BASELINE.md` 的 B20、
`DEVELOPMENT-SPEC.md` 的两行（装配期校验与 P7 的「声明成真实的取值」）、
`tools/base.py` 开头的设计说明（`none` / `read` 才不需要审批，漏了 `write_own`）。

这类文档谎有一个特征：词表加一档「不会」让任何一条行为判据变红（没有工具用
`write_own`，审批也不由它触发）—— 于是文档能长期与现盘相反。这一份把「五处逐条等于
现盘词表」写成判据，期望值从 `agentspec.SIDE_EFFECTS` 现算：词表再加一档，这里照样红。

## 判据

| # | 判什么 |
|---|---|
| a | 真身：`agentspec.SIDE_EFFECTS` 与 `tools.base.SIDE_EFFECTS` 是同一个四档词表 |
| b | 正控：四处文档 + `tools/base.py` 的那一句，都逐字列出 `agentspec.SIDE_EFFECTS` 的全部取值 |
| c | 正控：这五份文件里没有「少了 `write_own`」的旧三取值写法 |
| d | 反真空：把 `write_own` 从任一处删掉 ⇒ 那一处点名红 |
| e | 反真空：词表再加一档而文档没跟 ⇒ 五处全红（期望值不是手抄的） |
"""
from __future__ import annotations

import pathlib

import pytest

from agentflow import agentspec
from agentflow.tools import base as TB

ROOT = pathlib.Path(__file__).resolve().parents[1]

#: (相对路径, 定位那一句的锚, 那一句要用哪一种形态列全取值)。
#: 形态：`tuple` = ("a","b",…)、`brace` = {a,b,…}、`slash` = a/b/…、
#: `words` = 整段里每个取值都带反引号出现。
SPOTS: tuple[tuple[str, str, str], ...] = (
    ("docs/ROLE-SPECS.md", "`side_effect` 的受控词表", "tuple"),
    ("docs/ROLE-SPECS-APPENDIX.md", "agentspec.EFFECT ==", "tuple"),
    ("docs/DESIGN-BASELINE.md", "`side_effect ∈ (", "tuple"),
    ("docs/DEVELOPMENT-SPEC.md", "`side_effect ∈ SIDE_EFFECTS`（", "slash"),
    ("docs/DEVELOPMENT-SPEC.md", "`effect ∈ {", "brace"),
    ("src/agentflow/tools/base.py", "两根轴都是一等公民", "words"),
)


def _forms(values: tuple[str, ...]) -> dict[str, str]:
    """四种形态的期望串（全部由词表现算，不手抄）。"""
    return {"tuple": "(" + ",".join(f'"{v}"' for v in values) + ")",
            "brace": "{" + ",".join(values) + "}",
            "slash": "/".join(values)}


def _stale_forms(values: tuple[str, ...]) -> list[str]:
    """少了 `write_own` 的旧三取值写法（判据 c 用；词表里没有它时这一档不成立）。"""
    if "write_own" not in values:
        return []
    rest = [v for v in values if v != "write_own"]
    return ["(" + ",".join(f'"{v}"' for v in rest) + ")",
            "{" + ",".join(rest) + "}",
            "/".join(rest)]


def _paragraph(lines: list[str], anchor: str) -> str | None:
    """锚所在的那一段（到下一个空行为止）；找不到锚 ⇒ None。"""
    for index, line in enumerate(lines):
        if anchor not in line:
            continue
        block: list[str] = []
        for nxt in lines[index:]:
            if not nxt.strip():
                break
            block.append(nxt)
        return "\n".join(block)
    return None


def vocabulary_problems(texts: dict[str, str],
                        values: tuple[str, ...] | None = None) -> list[str]:
    """五处文档与词表的逐条对账读数（空列表 = 都对得上）。"""
    values = tuple(agentspec.SIDE_EFFECTS if values is None else values)
    forms = _forms(values)
    problems: list[str] = []
    for rel, anchor, form in SPOTS:
        text = texts.get(rel)
        if text is None:
            problems.append(f"{rel}：这份文件读不到（判据失去对象）")
            continue
        lines = text.splitlines()
        if form == "words":
            hit = _paragraph(lines, anchor)
            if hit is None:
                problems.append(f"{rel}：找不到锚 `{anchor}`（判据失去对象）")
                continue
            missing = [v for v in values if f"`{v}`" not in hit]
            if missing:
                problems.append(f"{rel}：那一句没列出 {missing}（词表 {values}）")
            if "不需要审批" not in hit:
                problems.append(f"{rel}：那一句没说清哪些取值不需要审批")
            continue
        hit = next((line for line in lines if anchor in line), None)
        if hit is None:
            problems.append(f"{rel}：找不到锚 `{anchor}`（判据失去对象）")
            continue
        if forms[form] not in hit:
            problems.append(f"{rel}：那一句没逐字写出 {forms[form]}")
    stale = _stale_forms(values)
    for rel in sorted({rel for rel, _anchor, _form in SPOTS}):
        text = texts.get(rel) or ""
        for old in stale:
            if old in text:
                problems.append(f"{rel}：还留着旧的三取值写法 `{old}`（现盘是 {values}）")
    return problems


def _texts() -> dict[str, str]:
    return {rel: (ROOT / rel).read_text(encoding="utf-8")
            for rel, _anchor, _form in SPOTS}


# ------------------------------------------------------------------ a 真身


def test_a_the_live_vocabulary_is_four_values() -> None:
    """a：词表真身是四档，且工具层那一份与它逐字相同。"""
    assert tuple(agentspec.SIDE_EFFECTS) == ("none", "read", "write_own", "write_local")
    assert tuple(TB.SIDE_EFFECTS) == tuple(agentspec.SIDE_EFFECTS)


# ------------------------------------------------------------------ b/c 正控


def test_b_every_doc_spot_lists_the_live_vocabulary() -> None:
    """b：五处都逐字列出全部取值（正控）。"""
    problems = vocabulary_problems(_texts())
    assert problems == [], "文档与现盘词表不一致：\n" + "\n".join(problems)


# ------------------------------------------------------------------ d 反真空


@pytest.mark.parametrize("rel", sorted({r for r, _a, _f in SPOTS}))
def test_d_dropping_write_own_makes_that_spot_red(rel: str) -> None:
    """d：把 `write_own` 从任一处删掉 ⇒ 那一处被点名（正控不是橡皮图章）。"""
    texts = _texts()
    texts[rel] = texts[rel].replace("write_own", "")
    problems = vocabulary_problems(texts)
    assert any(rel in problem for problem in problems), (
        f"删掉 `{rel}` 里的 `write_own` 之后判据没红 ⇒ 正控是橡皮图章：{problems}")


# ------------------------------------------------------------------ e 反真空


def test_e_a_fifth_value_makes_all_five_files_red() -> None:
    """e：词表再加一档而文档没跟 ⇒ 五份文件全红（期望值不是手抄的）。"""
    texts = _texts()
    problems = vocabulary_problems(texts, values=(*agentspec.SIDE_EFFECTS, "write_remote"))
    assert problems, "词表多一档、文档没跟，判据却没有红 ⇒ 期望值是手抄的"
    files = {rel for rel, _anchor, _form in SPOTS}
    hit = {rel for rel in files if any(problem.startswith(rel) for problem in problems)}
    assert hit == files, f"这几份没有跟词表一起红：{sorted(files - hit)}"
