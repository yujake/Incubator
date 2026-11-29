# -*- coding: utf-8 -*-
"""判据：伙伴表每行只有三格（名字 / 一句职责 / 交付指针），交付正文搬进共用段。

## 改前是什么（读数见 `temp/fixshared/REPORT.md` §1 / §6）

11 份伙伴表合计 34,952 字，其中：

- 15,778 字是把各伙伴 `brief.deliverable` 整段抄进伙伴行（L 那一行的 C 一节就有 1,116 字，
  审计口径「L 的 1,625 字里 1,433 字是 C 的完整 brief」）；
- 8,118 字是把各伙伴 `brief.boundary` 的第一条整段抄进伙伴行。

同一份文本在每个看得到它的角色那里各印一遍 —— 而每个角色本来就有一份
`AGENT-PROFILES.md`（职责 / 交付物 / 边界 / 立场逐条），伙伴表抬头已经指着它。

## 改后

伙伴行只剩三格：`- <名字>：<一句职责>；它交付见下面「伙伴各自交付什么」那一段的 `<名字>` 一行。`
「交付什么 + 交给谁」搬到同一份渲染面里的共用段 `PARTNER_DELIVERABLES`
（`SECTION_ORDERS["PARTNER_DELIVERABLES"] = 4510`，紧跟伙伴表），每行仍从声明层现算。

## 判据清单（对应用户要求的 d / e / f / g）

- d `test_d_*`：每行只有三格，不含被抄的完整 brief（单行字数上限 + 不许出现另一角色的
  brief 正文/边界原话）；
- e `test_e_*`：反真空 —— 把完整 brief 塞回一行 ⇒ d 红；
- f `test_f_*`：指针可落地 —— 每行指针引的标题能在同一份渲染面的那一段里找到；
- g `test_g_*`：核对面 —— 每个角色原本从伙伴表里能读到的「对谁交付什么」仍读得到
  （每个伙伴的交付物 token 与「交给：」都在共用段那一行里；行数一个不少）。
"""
from __future__ import annotations

import re

import pytest

from agentflow import agent_prompts as AP
from agentflow import promptkit as PK
from agentflow import schema as S
from agentflow.promptkit import Scope
from agentflow.tools import ToolRegistry, build_registry

ROLES: tuple[str, ...] = ("M", "A", "B", "C", "D", "E", "F", "G", "H", "L", "V")

TASK = "把这条链路走一遍"
ROOT = "D:/x"

#: 改前的伙伴行数（基线读数：`temp/fixshared/_after.json` 的读数与改前一致 ——
#: 这一批没有增删任何一条伙伴边，只改每一行的写法）。
ROWS_BEFORE: dict[str, int] = {"M": 9, "A": 1, "B": 5, "C": 0, "D": 5, "E": 3,
                               "F": 5, "G": 3, "H": 2, "L": 1, "V": 0}

#: 伙伴行的字数上限。改前最长的一行是 1,116 字（L 看到的 C），改后最长 229（M 看到的 V，
#: 它自己的职责那一句就有 178 字）。260 这个上限的意思是：一句职责 + 一句指针，装不下 brief。
MAX_ROW_CHARS = 260
#: 「一句职责」那一格的上限（V 的职责 178 字是最长的那一句；它本来就是一句）。
MAX_DUTY_CHARS = 200

#: 伙伴行的形状（三格：名字 / 职责 / 指针）。`(?!…)` 那一族的检查在 `_row_problems` 里逐条做。
ROW_HEAD = re.compile(r"^- ([A-HLMV])：(?P<rest>.+)$")
POINTER = "；它交付见下面「{title}」那一段的 `{who}` 一行。"
POINTER_TITLE = AP.PARTNER_DELIVERY_TITLE
_BACKTITLED = re.compile(r"「([^」]+)」")

#: 判据 g 用：`brief.deliverable` 的「形态」里那些"表名 / 路径" —— 交付物的骨架。
_TABLES = set(S.TABLES) if isinstance(S.TABLES, dict) else {
    getattr(table, "name", table) for table in S.TABLES}


@pytest.fixture(scope="module")
def registry() -> ToolRegistry:
    return build_registry().registry


@pytest.fixture(scope="module")
def rendered(registry: ToolRegistry) -> dict[str, str]:
    return {role: AP.system_prompt(role, registry=registry, task=TASK, workspace_root=ROOT)
            for role in ROLES}


@pytest.fixture(scope="module")
def sections(registry: ToolRegistry) -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {}
    for role in ROLES:
        asm = AP.role_prompt_registry(role, registry=registry).assemble(Scope(role=role))
        texts: dict[str, str] = {}
        for section in asm.sections:
            raw = section.render(Scope(role=role))
            texts[section.name] = (
                PK._interpolate(raw, asm.variables, owner=section.name) if raw else "")
        out[role] = texts
    return out


def _partner_rows(role: str, lines: list[str]) -> dict[str, str]:
    """伙伴表里的描述行（`- <字母>：…`）：`{伙伴: 那一行}`。

    接线态那一栏（`- <字母>：wired`）也长这样，但它不在 system 里（`PARTNER_AVAILABILITY`
    已换成一句指路语），且它的值只有 `wired` 一类词 ⇒ 这里按"伙伴表那一段"取，不猜。
    """
    out: dict[str, str] = {}
    for line in lines:
        match = ROW_HEAD.match(line)
        if match and "；它交付" in line:
            out[match.group(1)] = line
    return out


def _deliverable_tokens(other: str) -> list[str]:
    """这个伙伴的交付物里"交付什么"那几个骨架 token（表名 / 路径）。"""
    deliverable = str(AP.ROLE_BRIEFS[other].deliverable)
    form = AP._segment_of(deliverable, "形态：")
    found = re.findall(r"`([^`]+)`", form)
    return [token for token in found if token in _TABLES or "/" in token]


def _row_problems(who: str, line: str) -> list[str]:
    """这一行作为"三格伙伴行"有哪些问题（空清单 = 合规）。d 与 e 共用这一个判据函数。"""
    problems: list[str] = []
    if len(line) > MAX_ROW_CHARS:
        problems.append(f"这一行 {len(line)} 字（上限 {MAX_ROW_CHARS}）")
    match = ROW_HEAD.match(line)
    if not match:
        return problems + [f"不是一个 `- <字母>：` 行：{line[:80]}"]
    assert match.group(1) == who
    tail = POINTER.format(title=POINTER_TITLE, who=who)
    if not line.endswith(tail):
        problems.append(f"行尾不是那三格的指针（应当以 {tail!r} 结尾）")
    duty = line[:-len(tail)] if line.endswith(tail) else line
    duty = duty[len(f"- {who}："):]
    if len(duty) > MAX_DUTY_CHARS:
        problems.append(f"「一句职责」那一格 {len(duty)} 字（上限 {MAX_DUTY_CHARS}）")
    if line.count("它交付") != 1:
        problems.append(f"行里出现 {line.count('它交付')} 处「它交付」（应当只有指针那一处）")
    brief = AP.ROLE_BRIEFS[who]
    deliverable = str(brief.deliverable)
    if deliverable and deliverable in line:
        problems.append("被抄进来的交付物正文（`brief.deliverable`）还在行里")
    if deliverable and deliverable[:40] in line:
        problems.append("被抄进来的交付物首句还在行里")
    first_boundary = next((str(x) for x in brief.boundary if str(x).strip()), "")
    if first_boundary and first_boundary in line:
        problems.append("被抄进来的边界原话还在行里")
    if "；它自己的边界（原话）" in line:
        problems.append("行里还留着「它自己的边界（原话）」那一格")
    if "交付状态 —— 交给谁" in line:
        problems.append("行里还留着交付物正文的骨架")
    return problems


# ============================================================ d 三格、无被抄 brief
@pytest.mark.parametrize("role", ROLES)
def test_d_every_partner_row_has_exactly_three_cells(role: str,
                                                     sections: dict[str, dict[str, str]]) -> None:
    """d：伙伴表每行只有三格（名字 / 一句职责 / 交付指针），且不含被抄的完整 brief。"""
    partners = sections[role].get("PARTNERS", "")
    lines = [line for line in partners.splitlines() if line.startswith("- ")]
    rows = _partner_rows(role, lines)
    expected = set(AP.visible_partners(role))
    assert set(rows) == expected, (
        f"{role} 的伙伴行与「看得见的那些」不一致：多出 {set(rows) - expected}，"
        f"少了 {expected - set(rows)}")
    problems: list[str] = []
    for who, line in rows.items():
        problems += [f"{who}：{problem}" for problem in _row_problems(who, line)]
    assert problems == [], f"{role} 的伙伴行不合格：\n  - " + "\n  - ".join(problems)


def test_d_the_old_long_rows_are_really_gone(sections: dict[str, dict[str, str]]) -> None:
    """d（反面读数）：改前最长那一行是 L 看到的 C（1,116 字），现在它必须很短。

    同时留一条"这不是空表"的下限：M 的伙伴表仍有 9 行、且每行都指向共用段。
    """
    lines = [line for line in sections["L"].get("PARTNERS", "").splitlines()
             if line.startswith("- ")]
    rows = _partner_rows("L", lines)
    assert set(rows) == {"C"}, rows
    assert len(rows["C"]) <= MAX_ROW_CHARS, len(rows["C"])
    m_rows = _partner_rows("M", [line for line in
                                 sections["M"].get("PARTNERS", "").splitlines()
                                 if line.startswith("- ")])
    assert len(m_rows) == ROWS_BEFORE["M"], f"M 的伙伴行从 {ROWS_BEFORE['M']} 变成 {len(m_rows)}"
    for who, line in m_rows.items():
        assert POINTER.format(title=POINTER_TITLE, who=who) in line


# ============================================================ e 反真空
def test_e_stuffing_a_full_brief_back_into_a_row_turns_d_red(
        registry: ToolRegistry, monkeypatch: pytest.MonkeyPatch) -> None:
    """e：把完整 brief 塞回一行 ⇒ d 那套检查必须红（证明 d 不是橡皮图章）。"""
    def _old_row(other: str, mark: str) -> str:
        brief = AP.ROLE_BRIEFS[other]
        first = next((str(x) for x in brief.boundary if str(x).strip()), "")
        extra = (f"；它交付：{brief.deliverable}"
                 + (f"；它自己的边界（原话）：「{first}」"
                    f"（它的边界共 {len(brief.boundary)} 条）" if first else ""))
        return f"- {other}：{AP._duty_of(other)}{mark}{extra}"

    monkeypatch.setattr(AP, "_partner_row", _old_row)
    text = AP.system_prompt("M", registry=registry, task=TASK, workspace_root=ROOT)
    lines = [line for line in text.splitlines() if line.startswith("- ")]
    rows = _partner_rows("M", lines)
    assert rows, "夹具前提：M 的伙伴行还在"
    red = {who: _row_problems(who, line) for who, line in rows.items()}
    assert any(red.values()), f"把完整 brief 塞回去之后 d 仍然全绿 ⇒ d 判的是别的东西：{rows}"
    # 红的原因必须是"被抄的 brief 回来了"，不是别的（否则 e 只是证明了另一件事）
    joined = "\n".join(sum(red.values(), []))
    assert "交付物正文" in joined or "字数" in joined, joined


# ============================================================ f 指针可落地
@pytest.mark.parametrize("role", [r for r in ROLES if ROWS_BEFORE[r]])
def test_f_every_partner_pointer_lands_in_the_same_rendered_surface(
        role: str, sections: dict[str, dict[str, str]]) -> None:
    """f：伙伴行的指针引的段标题 + 那一格，都能在同一份渲染面里找到（现算）。"""
    lines = [line for line in sections[role].get("PARTNERS", "").splitlines()
             if line.startswith("- ")]
    rows = _partner_rows(role, lines)
    shared = sections[role].get("PARTNER_DELIVERABLES", "")
    assert shared, f"{role} 有伙伴行，却没有「{POINTER_TITLE}」那一段"
    assert shared.splitlines()[0].startswith(POINTER_TITLE), shared[:120]
    problems: list[str] = []
    for who, line in rows.items():
        titles = _BACKTITLED.findall(line)
        assert POINTER_TITLE in titles, f"{who} 那一行的指针没引段标题：{line}"
        if f"- 交付 `{who}`：" not in shared:
            problems.append(f"{who}：那一段里没有它的交付格")
    assert problems == [], f"{role}：" + "；".join(problems)


# ============================================================ g 核对面：对谁交付什么仍读得到
@pytest.mark.parametrize("role", ROLES)
def test_g_every_partner_still_says_what_it_delivers_and_to_whom(
        role: str, sections: dict[str, dict[str, str]]) -> None:
    """g：原本从伙伴行读到的「对谁交付什么」，改造后在共用段那一行里仍读得到。

    判法是机械的：这一行的交付物骨架 token（表名 / 路径，从 `brief.deliverable` 的「形态」
    现取）一个不少，且「交给：」那一格在。行数也不许少（一个伙伴都不许被静默丢掉）。
    """
    lines = [line for line in sections[role].get("PARTNERS", "").splitlines()
             if line.startswith("- ")]
    rows = _partner_rows(role, lines)
    assert len(rows) == ROWS_BEFORE[role], (
        f"{role} 的伙伴行数从 {ROWS_BEFORE[role]} 变成 {len(rows)}")
    shared = sections[role].get("PARTNER_DELIVERABLES", "")
    shared_lines = [line for line in shared.splitlines() if line.startswith("- 交付 `")]
    assert len(shared_lines) == len(rows), (
        f"{role}：伙伴 {len(rows)} 行，交付格 {len(shared_lines)} 行")
    problems: list[str] = []
    for who in rows:
        hits = [line for line in shared_lines if line.startswith(f"- 交付 `{who}`：")]
        if len(hits) != 1:
            problems.append(f"{who}：交付格 {len(hits)} 行（应当 1 行）")
            continue
        cell = hits[0]
        if "交给：" not in cell:
            problems.append(f"{who}：交付格里没有「交给：」")
        for token in _deliverable_tokens(who):
            if f"`{token}`" not in cell:
                problems.append(f"{who}：交付格里漏了交付物 `{token}`")
    assert problems == [], f"{role}：" + "\n  - ".join(["", *problems])


def test_g_the_delivery_section_covers_exactly_the_visible_partners(
        sections: dict[str, dict[str, str]]) -> None:
    """g（覆盖面）：共用段里的伙伴 == 这个角色看得见的伙伴（不多不少），且 C/V 没有这一段。"""
    for role in ROLES:
        shared = sections[role].get("PARTNER_DELIVERABLES", "")
        listed = {line.split("`")[1] for line in shared.splitlines()
                  if line.startswith("- 交付 `")}
        assert listed == set(AP.visible_partners(role)), (
            f"{role} 的交付格与「看得见的伙伴」不一致：{sorted(listed)}")
    for role in ("C", "V"):
        assert "PARTNER_DELIVERABLES" not in sections[role], (
            f"{role} 没有可唤起的伙伴，却拿到了交付那一段")
