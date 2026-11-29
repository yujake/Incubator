# -*- coding: utf-8 -*-
"""PROMPT-LADDER：被判到高档（T3 / T4）之后该怎么「造梯子」—— 四条提示词纪律。

## 为什么有这条

业主 2026-11-25 逐字：「自发搭脚手架这块先做提示词激励，其它真问题修。」

诊断在 `agentflow/temp/nontriviality/REPORT.md` §二/§三：档位 T0–T4 判的是这份证明
花的力气（`agent_skills.py:1365-1404`，五项机器读数明写"不是判据"）；收工门对高档只有
一条不拦门的读数（`closing.py` 的 `high_tier_without_ladder`，`level="warning"`）；
真机里唯一一条 T3 到收工仍是 T3、没人造梯子，门照过。⇒ 激励只停在读数上，提示词侧
没有任何一条可执行的次序。

## 射程（只动提示词/手册/教法）

- `specs/m.py`：高档 ⇒ 先派「造梯子」；派活理由写明攻的是梯子的哪一层。
- `specs/d.py`：派 F 的那一段邻近 —— F 攻坚到高档时交付必须带「梯子清单」。
- `specs/f.py`：攻坚产物优先是「可签的中间层」；停手时 `best_partial` 里的梯子要能对 id。
- `specs/b.py`：判到高档时 `basis` 要写这条要造哪几层梯子（不是复述分数）。
- `agent_skills.py` 的档位手册：把「写得长不等于难」从说明变成可执行的教法
  （复述 / 注水不算梯子，梯子必须是能独立签的新命题）。

不碰 `closing.py`、不改判据强度、不动 D 的 `difficulty` / `abandon` 那几格、
不动 F 的四键预算与 `best_partial` 的必填口径。

## 判据

| # | 判据 | 反真空 |
|---|---|---|
| a | M / D / F / B 的渲染面（`AP.system_prompt(role)`）各自含新写的语义锚点 | 删任一锚点 ⇒ 对应角色必红 |
| b | 四处都含反向纪律：「篇幅不是档位/梯子」＋「注水」＋「能独立签的新命题」 | 删任一格 ⇒ 必红 |
| c | 反真空：正控先绿；删任一句 ⇒ 对应角色的同一个读法必红 | 两端都判（正控 + 删除端） |
| d | `specs/*.py` 与 `agent_prompts.py` 的字符串常量里没有本仓真机名（R6） | 塞一个进去必红；只在注释里不红 |
| e | 四条教法都不引用八格门 / 阈值，且都写着"不改读数或判据的强度"；`closing.py` 那一格仍是 warning、且不含这些教法 | 塞一个门名/阈值 ⇒ 必红；`closing.py` 被改成拦门 ⇒ 必红 |
| f | 体量：`specs/*.py` ≤800 行；四条新句各有上界；提示词总量有上限；11 个角色的渲染面仍含停手规则与工具面 | 删掉停手规则 ⇒ 必红 |

为什么只判渲染面：规矩 R7 —— 声明面（源码字符串）不等于渲染面（`system_prompt`
渲染后的那一行）；判据读的是模型真正读到的那一行。
"""
from __future__ import annotations

import ast
import functools
import pathlib
import re

from agentflow import agent_prompts as AP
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
#: M：先派「造梯子」、派活理由点名攻的是哪一层。
_M_DISPATCH = "先派「造梯子」"
_M_LAYER = "这一条攻的是梯子的哪一层"
_M_MIDDLE = "独立签的中间层"

#: D：收回来先看「梯子清单」，逐条说能不能独立签、缺哪一层。
_D_LIST = "梯子清单"
_D_BEARING = "承重引理"
_D_MISSING = "缺哪一层"
_D_NO_LIST = "没有清单的「已攻坚」不算交回"

#: F：攻坚的产物优先是可签的中间层；`best_partial` 里的梯子对得上 id。
_F_MIDDLE = "可签的中间层"
_F_IDS = "逐条对得上 id"
_F_NONE = "这一轮没造出梯子"

#: B：判到高档时 `basis` 写这条要造哪几层梯子。
_B_LAYERS = "这条要造哪几层梯子"
_B_HIGH = "判到高档（T3 / T4）时"
_B_MISSING = "缺哪一层"

#: 每个角色的锚点表（a / c 逐条判）。
_ROLE_ANCHORS: dict[str, tuple[str, ...]] = {
    "M": (_M_DISPATCH, _M_LAYER, _M_MIDDLE),
    "D": (_D_LIST, _D_BEARING, _D_MISSING, _D_NO_LIST),
    "F": (_F_MIDDLE, _F_IDS, _F_NONE),
    "B": (_B_LAYERS, _B_HIGH, _B_MISSING),
}

#: 反向纪律：四处都必须有的三格语义（b）。
_NO_PAD = re.compile(r"篇幅不是(档位|梯子)")
_NO_WATER = "注水"
_SIGNABLE = "能独立签的新命题"

#: 教法不许引用的八格门 / 阈值记号（e）。刻意不列 "T3" / "T4" —— 那是触发档位，
#: 不是门。列的只是"门 / 阈值"这一族的名字与写法。
_GATE_TOKENS: tuple[str, ...] = (
    "收工门", "八格", "8 格", "machine_pass", "high_tier_without_ladder",
    "阈值", "threshold", "≥ 3", ">= 3", ">=3",
)

#: "这一改不改门"要能从教法里读出来（四处都写这一句）。
_NOT_A_GATE = "不改任何读数或判据的强度"

#: 本仓真机名（d 的射程）：`lp-ball` 家族、真机 sylow 系列、`p^2` 这一档写法、
#: 以及那一趟的命题号。政策正文里一个都不许有。
_FORBIDDEN_TASK_NAMES: tuple[str, ...] = ("lp-ball", "sylow", "p^2", "000112")

#: 被判的两处源码面（d）：政策真身 ＋ 提示词装配面。
SCANNED_SOURCES: tuple[pathlib.Path, ...] = SPECS + (PKG / "agent_prompts.py",)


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


# ============================================================ a / c：四条纪律在渲染面上
def _role_problems(role: str, text: str) -> list[str]:
    """`text`（该角色的渲染面）缺了哪几句（空列表 = 齐）。纯函数，反真空拿删过的副本喂它。"""
    out: list[str] = []
    for needle in _ROLE_ANCHORS[role]:
        if needle not in text:
            out.append(f"{role} 的渲染面读不到「{needle}」")
    return out


def test_a_each_role_carries_its_ladder_discipline() -> None:
    """a：M / D / F / B 的渲染面各自含新写的那一句（锚点逐条在）。"""
    problems: list[str] = []
    for role in _ROLE_ANCHORS:
        problems += _role_problems(role, _prompt(role))
    assert problems == [], "\n".join(problems)
    # 每一句都要落在同一条 policy bullet 上（不是被拆散在两行、也不是只在手册里）。
    for role, anchors in _ROLE_ANCHORS.items():
        line = _policy_line(_prompt(role), anchors[0])
        assert line.startswith("- "), f"{role}：{anchors[0]!r} 那一句不在一条 bullet 上"
        for needle in anchors:
            assert needle in line, f"{role}：{needle!r} 不在那一条教法里：{line[:120]}"


def test_c_deleting_any_ladder_sentence_turns_its_role_red() -> None:
    """c：删掉任一句 ⇒ 对应角色的同一个读法必红（不是"本来就查不到"）。"""
    live = {role: _prompt(role) for role in _ROLE_ANCHORS}
    # 正控：原样渲染面上这个读法必须绿 —— 否则下面的反真空没有意义。
    for role, text in live.items():
        assert _role_problems(role, text) == [], (
            f"正控不成立：{role} 的原样渲染面就报红 ⇒ 反真空证明不了什么")
    for role, anchors in _ROLE_ANCHORS.items():
        for needle in anchors:
            stripped = live[role].replace(needle, "")
            assert stripped != live[role], f"删 {needle!r} 没改变 {role} 的渲染面"
            assert _role_problems(role, stripped), (
                f"从 {role} 的渲染面删掉 {needle!r} 之后仍然绿 ⇒ 这条判据是橡皮图章")


# ============================================================ b：反向纪律（四处）
def _reverse_problems(role: str, text: str) -> list[str]:
    """反向纪律的三格语义缺了哪一格（空列表 = 齐）。纯函数，反真空复用。"""
    out: list[str] = []
    if not _NO_PAD.search(text):
        out.append(f"{role}：读不到「篇幅不是档位 / 篇幅不是梯子」")
    if _NO_WATER not in text:
        out.append(f"{role}：读不到「注水」这一档")
    if _SIGNABLE not in text:
        out.append(f"{role}：读不到「能独立签的新命题」（梯子的定义那一句）")
    return out


def test_b_all_four_roles_forbid_padding_as_a_ladder() -> None:
    """b：M / D / F / B 四处都含「篇幅不算梯子 / 不许注水升档」这档语义。"""
    problems: list[str] = []
    for role in _ROLE_ANCHORS:
        problems += _reverse_problems(role, _prompt(role))
    assert problems == [], "反向纪律没有落到每一处：\n" + "\n".join(problems)


def test_b_deleting_the_reverse_discipline_turns_the_role_red() -> None:
    """b 的反真空：逐格摘掉反向纪律 ⇒ 同一个读法必红（三格各自都判）。"""
    for role in _ROLE_ANCHORS:
        live = _prompt(role)
        assert _reverse_problems(role, live) == [], (
            f"正控不成立：{role} 的渲染面本来就不含反向纪律")
        for needle in ("篇幅不是", _NO_WATER, "能独立签"):
            broken = live.replace(needle, "")
            assert broken != live, f"夹具没摘到 {needle!r}（{role}）"
            assert _reverse_problems(role, broken), (
                f"从 {role} 摘掉 {needle!r} 之后仍然绿 ⇒ b 是橡皮图章")


# ============================================================ d：政策里不许有真机名
def _source_task_names(source_text: str,
                       names: tuple[str, ...] = _FORBIDDEN_TASK_NAMES) -> list[str]:
    """这一段源码的字符串常量里出现的真机名（注释与 docstring 之外的字面量）。

    为什么要过 AST：R6 允许注释里留取证现场（"真机 lp-ball-22 那一趟"），
    而政策 / 提示词正文不许写。直接扫原文会把两层混在一起 —— 于是判据要么逼人删注释，
    要么对真正文失效。这里只取 `ast.Constant` 的字符串值，注释天然不在内。
    """
    try:
        tree = ast.parse(source_text)
    except (SyntaxError, ValueError):
        raise AssertionError("没查成：被判源码解析不了（一个坏掉的抽取器不许看起来像干净）")
    hits: list[str] = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Constant) and isinstance(node.value, str)):
            continue
        low = node.value.lower()
        for name in names:
            if name.lower() in low:
                hits.append(f"第 {node.lineno} 行的字符串常量里出现了真机名 {name!r}")
    return hits


def test_d_ladder_policies_carry_no_task_name() -> None:
    """d：`specs/*.py` 与 `agent_prompts.py` 的字符串常量里没有本仓真机名（R6）。"""
    assert SCANNED_SOURCES, "扫描面是空的 ⇒ 这条判据是真空的"
    problems: list[str] = []
    for path in SCANNED_SOURCES:
        problems += [f"{path.name}: {one}"
                     for one in _source_task_names(path.read_text(encoding="utf-8"))]
    assert problems == [], "政策 / 提示词正文里出现了本仓真机名（规矩 R6）：\n" + "\n".join(problems)


def test_d_a_planted_task_name_is_red_and_a_comment_is_not() -> None:
    """d 的两端反真空：塞进字符串常量必红；同一句只在注释里不红（R6 允许）。"""
    planted = 'POLICY = ("先复算一遍 lp-ball-22 那一趟",)\n'
    assert _source_task_names(planted), "往字符串常量里塞真机名，同一个读法却一声不吭"
    for name in _FORBIDDEN_TASK_NAMES:
        one = f'POLICY = ("真机 {name} 那一趟",)\n'
        assert _source_task_names(one), f"塞进 {name!r} 却抓不住 ⇒ 射程缺了这一档"
    comment_only = '# 真机 lp-ball-22、sylow-1、p^2 与 000112（注释：R6 允许留现场）\nPOLICY = ("一般化的习惯",)\n'
    assert _source_task_names(comment_only) == [], (
        "注释里的取证现场被当成政策正文 ⇒ 这条判据会逼人删掉 R6 允许留下的读数")


# ============================================================ e：教法不引门 / 阈值
def _gate_problems(role: str, line: str) -> list[str]:
    """那一条教法引用了门 / 阈值吗（空列表 = 干净）。纯函数，反真空复用。"""
    out: list[str] = []
    for token in _GATE_TOKENS:
        if token in line:
            out.append(f"{role} 的教法引用了门 / 阈值记号 {token!r}")
    if _NOT_A_GATE not in line:
        out.append(f"{role} 的教法没有写「{_NOT_A_GATE}」⇒ 读不出这一改不动门")
    return out


def test_e_the_teaching_names_no_gate_and_no_threshold() -> None:
    """e：四条教法都不引八格门 / 阈值，且都写着"不改读数或判据的强度"。"""
    problems: list[str] = []
    for role, anchors in _ROLE_ANCHORS.items():
        line = _policy_line(_prompt(role), anchors[0])
        assert line, f"{role}：渲染面里没有 {anchors[0]!r} 那一条，e 无处可判"
        problems += _gate_problems(role, line)
    assert problems == [], "教法把门 / 阈值写进来了（这一批只动教法）：\n" + "\n".join(problems)


def test_e_planting_a_gate_token_turns_the_teaching_red() -> None:
    """e 的反真空：往教法里塞一个门名 / 一个阈值写法 ⇒ 同一个读法必红。"""
    for role, anchors in _ROLE_ANCHORS.items():
        line = _policy_line(_prompt(role), anchors[0])
        for token in ("收工门", "阈值", ">=3"):
            assert _gate_problems(role, line + token), (
                f"往 {role} 的教法里塞 {token!r} 之后仍然绿 ⇒ e 咬不住")
        # 另一端：把"不改门"那一句摘掉 ⇒ 也要红（不是"本来就查不到"）。
        stripped = line.replace(_NOT_A_GATE, "")
        assert stripped != line, f"夹具没在 {role} 的教法里摘到「{_NOT_A_GATE}」"
        assert _gate_problems(role, stripped), (
            f"从 {role} 的教法里摘掉「{_NOT_A_GATE}」之后仍然绿")


def test_e_the_closing_gate_side_is_untouched() -> None:
    """e（门那一半）：`high_tier_without_ladder` 仍是 warning，且不含这些教法。

    为什么读 `closing.py` 的源码：业主口径是「只改提示词/手册/教法，不改 `closing.py`、
    不改判据强度」。这一条把"不改门"钉在盘上 —— 那一格若被升成拦门、或把教法抄进了
    收工读数，这里当场红。
    """
    src = (PKG / "closing.py").read_text(encoding="utf-8")
    assert re.search(r'"high_tier_without_ladder",\s*"warning"', src), (
        "`high_tier_without_ladder` 不再是 warning 档 ⇒ 有人把门升成了拦门（这一批不许动它）")
    assert "这一格不拦门" in src, "`high_tier_without_ladder` 的文案不再明写「不拦门」"
    for needle in (_M_DISPATCH, _D_NO_LIST, _F_MIDDLE, _B_LAYERS):
        assert needle not in src, (
            f"提示词侧的教法 {needle!r} 被抄进了 `closing.py` ⇒ 教法与门混成了一处")


# ============================================================ f：体量与"没挤掉别的约束"
#: 四条新句各自的上界（字符）：一条 policy 的教法不该长到变成第二份读数表。
_ONE_LINE_CAP = 900
#: 四条新句合计上界。
_TOTAL_ADDED_CAP = 3000
#: 单个角色渲染面的上限（今天实测最大一格 ≈ 11.3 万字符；留出同类扩写的余量）。
_ROLE_PROMPT_CAP = 150_000
#: 十一个角色渲染面合计的上限（今天实测 ≈ 74 万字符）。
_TOTAL_PROMPT_CAP = 1_000_000
#: 停手规则那一句（共用段 `PARENT_STOP`）与工具面那两行（`tools_lines`）。
_STOP_RULE = "花销预算耗尽时你必须收工"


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


def test_f_the_additions_are_bounded_and_nothing_is_squeezed_out() -> None:
    """f：体量有上界、`specs/*.py` ≤800 行、11 个角色的停手规则与工具面都还在。"""
    problems: list[str] = []
    # ---- 体量 ①：`specs/*.py` 不越 800 行（本仓软基线）。
    for path in SPECS:
        lines = len(path.read_text(encoding="utf-8").splitlines())
        if lines > 800:
            problems.append(f"{path.name} 有 {lines} 行 ⇒ 越过了本仓 800 行软基线")
    # ---- 体量 ②：四条新句各自与合计都有上界。
    lengths = {}
    for role, anchors in _ROLE_ANCHORS.items():
        line = _policy_line(_prompt(role), anchors[0])
        lengths[role] = len(line)
        if len(line) > _ONE_LINE_CAP:
            problems.append(f"{role} 的那一条教法 {len(line)} 字，越过 {_ONE_LINE_CAP} 字上限")
    if sum(lengths.values()) > _TOTAL_ADDED_CAP:
        problems.append(f"四条教法合计 {sum(lengths.values())} 字，越过 {_TOTAL_ADDED_CAP} 字上限")
    # ---- 体量 ③：提示词总量不越既有上限（逐角色 + 合计）。
    total = 0
    for role in ALL_ROLES:
        text = _prompt(role)
        total += len(text)
        if len(text) > _ROLE_PROMPT_CAP:
            problems.append(f"{role} 的渲染面 {len(text)} 字符，越过 {_ROLE_PROMPT_CAP} 上限")
    if total > _TOTAL_PROMPT_CAP:
        problems.append(f"十一个角色的渲染面合计 {total} 字符，越过 {_TOTAL_PROMPT_CAP} 上限")
    # ---- 没挤掉别的约束：每个角色仍读得到停手规则与工具面。
    for role in ALL_ROLES:
        problems += _constraint_problems(role, _prompt(role))
    assert problems == [], "加法把别的约束挤掉了 / 体量越线：\n" + "\n".join(problems)
    # 反真空：真的量到了东西（没有读数的"不越线"什么也证明不了）。
    assert len(lengths) == 4, lengths
    assert min(lengths.values()) > 100, lengths


def test_f_deleting_the_stop_rule_turns_the_check_red() -> None:
    """f 的反真空：从任一角色的渲染面摘掉停手规则 ⇒ 同一个读法必红。"""
    for role in ALL_ROLES:
        text = _prompt(role)
        assert _constraint_problems(role, text) == [], (
            f"正控不成立：{role} 的渲染面本来就缺停手规则 / 工具面")
        broken = text.replace(_STOP_RULE, "")
        assert broken != text, f"夹具没摘到 {role} 的停手规则"
        assert _constraint_problems(role, broken), (
            f"摘掉 {role} 的停手规则之后仍然绿 ⇒ f 的这一格不可达")
