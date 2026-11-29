# -*- coding: utf-8 -*-
"""PROMPT-DEPS：定义也是依赖 —— F 用到的在册定义 / 概念必须写进依赖面。

## 为什么有这一条

业主 2026-11-26 逐字：「先立项后补证明的机制已经被下放到产出侧了，台账只接受完工的东西。
要求 F 将用到的定义写进依赖面（提示词激励）。」

真机现场（`projects/sunflower-digest-3`，只读取证）：F 的三份稿的 `## 依赖` 段逐字相同，
都是「这一份证明没有引用任何在册命题 —— 空表就是声明」；而三份正文都大量使用在册概念
（kind=concept 的 `stmt:` 行），F 把它们当本地记号写在正文里、不写进依赖段 ⇒ 全仓
41 条命题、6 条依赖，其中指向命题的 0 条（依赖深度恒为 0）。

旧教法只教「引用了在册命题（定理 / 引理）要写」，「用到的定义」不在义务里；「空表就是
声明」又被写成了可以随手用的出口 ⇒ 定义不进依赖面在提示词侧是一条无辜的默认路。

## 射程（只动教法）

- `specs/f.py`：一条 policy 写死义务（定义 / 概念也要写进 `## 依赖`、正文里当本地
  记号不算记账、空表只在真的没用到任何在册定义时成立、一行一个号 + 用在哪一步）。
- `specs/d.py`：D 派 F 之前 / 收 F 之后读那张表，漏登就往回派（一句话）。
- `agent_prompts.py` 的 F 段（`FACULTY_LOCAL[("F", "脑子")]`）：一句总纲
  「定义也是资产：用到的在册定义 / 概念也要记账」（与 `specs/f.py` 的
  `local_notes['脑子']` 逐字同一份）。
- `agent_skills.py` 的 F 手册：同一份义务的第二落点（手册全文随提示词渲染）。

不改任何读数 / 判据强度 / 写集；不碰可引池（概念能不能引是 `depsection` 那一侧的门槛）。

## 判据（八组，读的是渲染面）

| # | 判据 | 反真空 |
|---|---|---|
| a | F 的渲染面含「定义 / 概念也要写进依赖面」这一族义务（含粒度与保留的引用义务） | 逐句删 ⇒ 对应角色必红 |
| b | F 的渲染面含「正文里当本地记号不算记账」 | 同上 |
| c | F 的渲染面含「空表只在真的没用到任何在册定义时成立」与判据式自检句 | 同上 |
| d | D 的渲染面含「读 F 的依赖段」并核「正文里用到的定义是不是都登记」、漏登往回派 | 同上 |
| e | 反真空：正控先绿，再逐句删（a / b / c / d 的全部锚点） | 两端都判 |
| f | 政策里 0 个真机任务名 / 文件名（`specs/*.py` 与 `agent_prompts.py` 的字符串常量） | 塞一个 ⇒ 红；只在注释里 ⇒ 绿（R6） |
| g | `specs/*.py` 不超过 800 行；11 个角色的渲染面仍含停手规则与工具面 | 摘掉停手规则 ⇒ 11/11 红 |
| h | F 的提示词总字符不越既有上限（单角色 150,000 / 合计 1,000,000） | 量到的东西必须非空 |

另有一条：那句总纲必须真的住在 `agent_prompts.py` 的 F 段（不是只在 spec 里）。

规矩 R7：判据读的是渲染面（`AP.system_prompt(role)`），不是源文件里的字符串。
"""
from __future__ import annotations

import ast
import functools
import pathlib
import re

from agentflow import agent_prompts as AP
from agentflow import agent_skills as AS
from agentflow import schema as S
from agentflow.tools import build_registry

#: 渲染用的固定事实（与同族提示词判据同一套；判据必须是确定性的）。
TASK = "把这条链路走一遍"
ROOT = "D:/x"

#: 渲染过的角色：`schema.ROLES`（含 L，套件把 Lean 钉在开档）＋ 主控。
ALL_ROLES: tuple[str, ...] = tuple(S.ROLES) + (S.CONDUCTOR_ROLE,)

#: 项目根（`agentflow/`）：体量与源码扫描都从它算起。
PROJECT = pathlib.Path(__file__).resolve().parents[1]
PKG = PROJECT / "src" / "agentflow"
SPECS = tuple(sorted((PKG / "specs").glob("*.py")))

# ============================================================ 锚点（逐字对应正文）
#: a：义务本体 —— 用到的定义 / 概念也一样写进那一步的 `cites`（2026-11-28：从
#: 「写进 `## 依赖` 段」改成「写进 `cites`」；判据仍要求同一句里给全）。
_F_OBLIGATION = "用到的定义 / 概念也一样写进 `cites`"
_F_CONCEPT_ROW = "定义 / 概念都是依赖"
_F_ONE_PER_ROW = "那一步的 `cites`"
_F_STEP = "那一步"
#: a（保留原来的义务）：引用了在册命题（定理 / 引理 / 猜想）也要写。
_F_KEEP_CITING = "引用的义务照旧"
_F_WHICH_KINDS = "定理 / 引理 / 猜想"
#: b：正文里当本地记号不算记账。
_F_LOCAL = "正文里当本地记号不算记账"
#: c：空表只在正文无 `stmt:` 时成立 ＋ 判据式自检句（2026-11-28：与
#: `depsection` 的「正文一条 `stmt:` 都没点」对齐，不再窄化成「在册定义」）。
_F_EMPTY = "空表只在正文无 `stmt:` 时成立"
_F_SELFCHECK = "要么是本稿第一次定义"
_F_SELFCHECK_WHICH = "要么是台账里某条 `stmt:` 概念"
#: 总纲（`agent_prompts.py` 的 F 段）。
_GENERAL = "定义也是资产"

#: d：D 的核对义务。
_D_READ = "读 F 的依赖段"
_D_CHECK = "正文里用到的定义是不是都登记"
_D_SEND_BACK = "发回 F 补登"

#: 每个角色的锚点表（a / b / c / d / e 逐条判）。
_F_ANCHORS: tuple[str, ...] = (
    _F_OBLIGATION, _F_CONCEPT_ROW, _F_ONE_PER_ROW, _F_STEP,
    _F_KEEP_CITING, _F_WHICH_KINDS, _F_LOCAL, _F_EMPTY,
    _F_SELFCHECK, _F_SELFCHECK_WHICH, _GENERAL,
)
_D_ANCHORS: tuple[str, ...] = (_D_READ, _D_CHECK, _D_SEND_BACK)
_ROLE_ANCHORS: dict[str, tuple[str, ...]] = {
    "F": _F_ANCHORS,
    "D": _D_ANCHORS,
}

#: f：本仓真机名的射程 —— 那一趟的任务名、稿名、命题号，以及同族的旧真机名。
#: 政策正文（`ast.Constant` 的字符串值）里一个都不许有。
_FORBIDDEN_TASK_NAMES: tuple[str, ...] = (
    "sunflower", "digest-3", "lp-ball", "sylow", "f-proof-000000", "000112", "p^2",
)

#: 被判的两处源码面（f）：政策真身 ＋ 提示词装配面。
SCANNED_SOURCES: tuple[pathlib.Path, ...] = SPECS + (PKG / "agent_prompts.py",)

#: g：停手规则那一句（共用段 `PARENT_STOP`）与工具面那几行（`tools_lines`）。
_STOP_RULE = "花销预算耗尽时你必须收工"

#: h：既有上限（与 `test_prompt_ladder.py` 的 f 同一口径）。
_ROLE_PROMPT_CAP = 150_000
_TOTAL_PROMPT_CAP = 1_000_000
#: 反真空：F 的渲染面必须真的长（不是被删空的假绿）。
_F_PROMPT_FLOOR = 50_000


@functools.lru_cache(maxsize=None)
def _prompt(role: str) -> str:
    """渲染某角色这一刻真正读到的提示词（判据只读渲染面，不读源码文本）。"""
    return AP.system_prompt(role, registry=build_registry().registry,
                            task=TASK, workspace_root=ROOT)


def _policy_line(text: str, anchor: str) -> str:
    """渲染文本里含 `anchor` 的那一条 bullet 行（空串 = 读不到）。"""
    for line in text.splitlines():
        if anchor in line:
            return line
    return ""


# ============================================================ a / b / c / d：锚点在渲染面上
def _role_problems(role: str, text: str) -> list[str]:
    """`text`（该角色的渲染面）缺了哪几句（空列表 = 齐）。纯函数，反真空拿删过的副本喂它。"""
    return [f"{role} 的渲染面读不到「{needle}」"
            for needle in _ROLE_ANCHORS[role] if needle not in text]


def test_a_f_prompt_requires_used_definitions_and_concepts() -> None:
    """a：F 的渲染面含「定义 / 概念也一样写进 `cites`」这一族义务（含粒度与保留的引用义务）。"""
    text = _prompt("F")
    problems: list[str] = []
    for needle in (_F_OBLIGATION, _F_CONCEPT_ROW, _F_ONE_PER_ROW, _F_STEP,
                   _F_KEEP_CITING, _F_WHICH_KINDS):
        if needle not in text:
            problems.append(f"F 的渲染面读不到「{needle}」")
    assert problems == [], "\n".join(problems)
    # 义务要落在同一条 policy bullet 上（不是被拆散在几行、也不是只在手册里）。
    line = _policy_line(text, _F_OBLIGATION)
    assert line.startswith("- "), f"{_F_OBLIGATION!r} 那一句不在一条 bullet 上：{line[:80]}"
    for needle in (_F_CONCEPT_ROW, _F_ONE_PER_ROW, _F_STEP, _F_KEEP_CITING, _F_WHICH_KINDS):
        assert needle in line, f"{needle!r} 不在那一条教法里：{line[:120]}"


def test_a_the_general_sentence_lives_in_the_f_segment() -> None:
    """a（总纲）：那句「定义也是资产」住在 `agent_prompts.py` 的 F 段，并且真的渲染到 F 面上。

    为什么判两处：只在 `specs/f.py` 里写一句也算「渲染到 F 面上」，但任务书要的是一句
    总纲落在装配面（`agent_prompts.py` 的 F 段）；反过来，只改装配面而 spec 的
    `local_notes` 不跟，会被 `test_agent_spec_reconciliation` 判红 —— 两处逐字同一份。
    """
    assert _GENERAL in _prompt("F"), f"F 的渲染面读不到总纲「{_GENERAL}」"
    local = AP.FACULTY_LOCAL.get(("F", "脑子"), "")
    assert _GENERAL in local, (
        "`agent_prompts.FACULTY_LOCAL[('F', '脑子')]` 里没有那句总纲 ⇒ 它不在装配面上")
    # 反真空：这一格真的是 core（会被 `faculties_text` 渲染），不是被摘掉的那一档。
    assert AP.FACULTY_EMPHASIS["F"]["脑子"] == "core", AP.FACULTY_EMPHASIS["F"]
    # 手册里也有同一份义务（第二落点；手册全文随提示词渲染）。
    manual = AS.index_block("F")
    assert _F_OBLIGATION in manual and _F_LOCAL in manual, (
        "F 的手册正文里没有同一份义务（第二落点）")


def test_b_f_prompt_says_local_notation_is_not_accounting() -> None:
    """b：F 的渲染面含「正文里当本地记号不算记账」这一句。"""
    text = _prompt("F")
    assert _F_LOCAL in text, f"F 的渲染面读不到「{_F_LOCAL}」"
    line = _policy_line(text, _F_LOCAL)
    assert _F_LOCAL in line and line.startswith("- "), line[:120]


def test_c_f_prompt_limits_the_empty_table() -> None:
    """c：F 的渲染面含「空表只在正文无 `stmt:` 时成立」与判据式自检句。"""
    text = _prompt("F")
    for needle in (_F_EMPTY, _F_SELFCHECK, _F_SELFCHECK_WHICH):
        assert needle in text, f"F 的渲染面读不到「{needle}」"
    line = _policy_line(text, _F_EMPTY)
    assert _F_EMPTY in line and line.startswith("- "), line[:120]
    # 「空表」那一格必须与自检句同一条（不能把判据留在另一处、出口留在这一处）。
    assert _F_SELFCHECK in line, f"自检句不在空表那一条教法里：{line[:120]}"


def test_d_d_prompt_reads_f_dependency_section_and_sends_it_back() -> None:
    """d：D 的渲染面含「读 F 的依赖段」并核「正文里用到的定义是不是都登记」、漏登往回派。"""
    text = _prompt("D")
    for needle in _D_ANCHORS:
        assert needle in text, f"D 的渲染面读不到「{needle}」"
    line = _policy_line(text, _D_READ)
    assert line.startswith("- "), f"{_D_READ!r} 那一句不在一条 bullet 上：{line[:80]}"
    for needle in _D_ANCHORS:
        assert needle in line, f"{needle!r} 不在那一条教法里：{line[:120]}"
    # 一句话风格：它不该长成流程表（不出现编号步骤的形态）。
    assert not re.search(r"[①②③④⑤]", line), (
        f"D 的核对义务被写成了流程表（出现编号）：{line[:160]}")


# ============================================================ e：反真空（逐句删）
def test_e_deleting_any_sentence_turns_its_role_red() -> None:
    """e：删掉任一句 ⇒ 对应角色的同一个读法必红（不是"本来就查不到"）。"""
    live = {role: _prompt(role) for role in _ROLE_ANCHORS}
    # 正控：原样渲染面上这个读法必须绿 —— 否则下面的反真空没有意义。
    for role, text in live.items():
        assert _role_problems(role, text) == [], (
            f"正控不成立：{role} 的原样渲染面就报红 ⇒ 反真空证明不了什么")
    deleted = 0
    for role, anchors in _ROLE_ANCHORS.items():
        for needle in anchors:
            stripped = live[role].replace(needle, "")
            assert stripped != live[role], f"删 {needle!r} 没改变 {role} 的渲染面"
            assert _role_problems(role, stripped), (
                f"从 {role} 的渲染面删掉 {needle!r} 之后仍然绿 ⇒ 这条判据是橡皮图章")
            deleted += 1
    # 反真空的体量：真的把每一条都删过一遍。
    assert deleted == len(_F_ANCHORS) + len(_D_ANCHORS), deleted


def test_e_deleting_the_general_sentence_turns_the_general_check_red() -> None:
    """e（总纲那一句）：摘掉「定义也是资产」⇒ 同一个读法必红。"""
    text = _prompt("F")
    assert _GENERAL in text, "正控不成立：F 的渲染面本来就没有那句总纲"
    broken = text.replace(_GENERAL, "")
    assert broken != text
    assert _GENERAL not in broken
    local = AP.FACULTY_LOCAL.get(("F", "脑子"), "")
    assert _GENERAL in local and _GENERAL not in local.replace(_GENERAL, "")


# ============================================================ f：政策里不许有真机名
def _source_task_names(source_text: str,
                       names: tuple[str, ...] = _FORBIDDEN_TASK_NAMES) -> list[str]:
    """这一段源码的字符串常量里出现的真机名（注释与 docstring 之外的字面量）。

    为什么要过 AST：R6 允许注释里留取证现场，而政策 / 提示词正文不许写。直接扫原文会把
    两层混在一起 —— 于是判据要么逼人删注释，要么对真正文失效。这里只取 `ast.Constant`
    的字符串值，注释天然不在内（docstring 也含在常量里，所以再排除四种作用域的首条）。
    """
    try:
        tree = ast.parse(source_text)
    except (SyntaxError, ValueError):
        raise AssertionError("没查成：被判源码解析不了（一个坏掉的抽取器不许看起来像干净）")
    skip = {id(node.body[0].value) for node in ast.walk(tree)
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef,
                                 ast.AsyncFunctionDef))
            and getattr(node, "body", None)
            and isinstance(node.body[0], ast.Expr)
            and isinstance(node.body[0].value, ast.Constant)
            and isinstance(node.body[0].value.value, str)}
    hits: list[str] = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Constant) and isinstance(node.value, str)):
            continue
        if id(node) in skip:
            continue
        low = node.value.lower()
        for name in names:
            if name.lower() in low:
                hits.append(f"第 {node.lineno} 行的字符串常量里出现了真机名 {name!r}")
    return hits


def test_f_policies_carry_no_real_task_name() -> None:
    """f：`specs/*.py` 与 `agent_prompts.py` 的字符串常量里没有本仓真机名（R6）。"""
    assert SCANNED_SOURCES, "扫描面是空的 ⇒ 这条判据是真空的"
    problems: list[str] = []
    for path in SCANNED_SOURCES:
        problems += [f"{path.name}: {one}"
                     for one in _source_task_names(path.read_text(encoding="utf-8"))]
    assert problems == [], "政策 / 提示词正文里出现了本仓真机名（规矩 R6）：\n" + "\n".join(problems)


def test_f_a_planted_task_name_is_red_and_a_comment_is_not() -> None:
    """f 的两端反真空：塞进字符串常量必红；同一句只在注释里不红（R6 允许）。"""
    planted = 'POLICY = ("先复算一遍 sunflower-digest-3 那一趟",)\n'
    assert _source_task_names(planted), "往字符串常量里塞真机名，同一个读法却一声不吭"
    for name in _FORBIDDEN_TASK_NAMES:
        one = f'POLICY = ("真机 {name} 那一趟",)\n'
        assert _source_task_names(one), f"塞进 {name!r} 却抓不住 ⇒ 射程缺了这一档"
    comment_only = ('# 真机 sunflower-digest-3 / lp-ball-22 / f-proof-000000（注释：R6 允许留现场）\n'
                    'POLICY = ("一般化的习惯",)\n')
    assert _source_task_names(comment_only) == [], (
        "注释里的取证现场被当成政策正文 ⇒ 这条判据会逼人删掉 R6 允许留下的读数")
    # 空源码 ⇒ 空结论（没有可比对象不等于"一致"，这一格只证明抽取器不会把它读成命中）。
    assert _source_task_names("POLICY = ('定义也要记账',)\n") == []


# ============================================================ g：体量与"没挤掉别的约束"
def _constraint_problems(role: str, text: str) -> list[str]:
    """这个角色的渲染面还读得到停手规则与工具面吗（空列表 = 都在）。纯函数，反真空复用。"""
    out: list[str] = []
    if _STOP_RULE not in text:
        out.append(f"{role}: 共用停手规则被挤掉了")
    if "可读" not in text:
        out.append(f"{role}: 工具面那一行被挤掉了")
    if "可改" not in text and "只读" not in text:
        out.append(f"{role}: 工具面的可改 / 只读那一行被挤掉了")
    return out


def test_g_specs_size_and_every_role_keeps_its_constraints() -> None:
    """g：`specs/*.py` 不超过 800 行；11 个角色的渲染面仍含停手规则与工具面。"""
    problems: list[str] = []
    for path in SPECS:
        lines = len(path.read_text(encoding="utf-8").splitlines())
        if lines > 800:
            problems.append(f"{path.name} 有 {lines} 行 ⇒ 越过了本仓 800 行软基线")
    for role in ALL_ROLES:
        text = _prompt(role)
        if len(text) < 800:
            problems.append(f"{role} 的渲染面只有 {len(text)} 字符 ⇒ 这一格是空的")
        problems += _constraint_problems(role, text)
    assert problems == [], "体量越线 / 别的约束被挤掉了：\n" + "\n".join(problems)


def test_g_deleting_the_stop_rule_turns_the_check_red() -> None:
    """g 的反真空：从任一角色的渲染面摘掉停手规则 ⇒ 同一个读法必红（11/11）。"""
    red = 0
    for role in ALL_ROLES:
        text = _prompt(role)
        assert _constraint_problems(role, text) == [], (
            f"正控不成立：{role} 的渲染面本来就缺停手规则 / 工具面")
        broken = text.replace(_STOP_RULE, "")
        assert broken != text, f"夹具没摘到 {role} 的停手规则"
        assert _constraint_problems(role, broken), (
            f"摘掉 {role} 的停手规则之后仍然绿 ⇒ g 的这一格不可达")
        red += 1
    assert red == len(ALL_ROLES), red


# ============================================================ h：F 的提示词总量不越既有上限
def test_h_f_prompt_total_chars_do_not_cross_the_existing_cap() -> None:
    """h：F 的提示词总字符不越既有上限（单角色 150,000 / 合计 1,000,000）。"""
    sizes = {role: len(_prompt(role)) for role in ALL_ROLES}
    total = sum(sizes.values())
    assert sizes["F"] >= _F_PROMPT_FLOOR, (
        f"F 的渲染面只有 {sizes['F']} 字符 ⇒ 这不是'不越线'，是这一格被删空了")
    assert sizes["F"] <= _ROLE_PROMPT_CAP, (
        f"F 的渲染面 {sizes['F']} 字符，越过既有上限 {_ROLE_PROMPT_CAP}")
    assert max(sizes.values()) <= _ROLE_PROMPT_CAP, sizes
    assert total <= _TOTAL_PROMPT_CAP, f"十一格合计 {total} 字符，越过 {_TOTAL_PROMPT_CAP}"
