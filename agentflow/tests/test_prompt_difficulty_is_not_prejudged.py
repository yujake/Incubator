# -*- coding: utf-8 -*-
"""PROMPT-DIFFICULTY：难点的派活与「不得预判」必须在渲染面上读得到。

## 为什么有这条

业主 2026-11-25 逐字：「要靠提示词侧激励，将重难点都能派下来，不要试都没试就认为做不了。」
诊断（`agentflow/temp/fear/REPORT.md`）把它定位成激励结构而不是模型性格：每个角色都有一条
零成本的合规出口（D 交缺口清单 / F 写未推进 / M 把不足写进交付），收工门只核背书与降档
⇒ 最优点变成"先挑能出结果的、把难的降成 conjecture"。M 那条旧选题指导逐字是
「先窄后宽：优先派能一次给出可判定结果的角色」—— 本判据的 e 钉的就是它不再在。

## 射程（2026-11-25 业主/lead 收窄后的边界）

只改提示词侧：`specs/m.py` 两处（窄化暗示 + 「难点必须派下去」「禁止预判」两条）、
共用段一条一般化规则、以及 `agent_prompts.py` 里那张从 `capabilities.ALLOWED_EDGES`
现算的「出边各自擅长什么」表（业主口径：「任何角色都知道它的出边的几个角色是哪方面大佬」）。
不碰收工门；也不改 D 的 `difficulty` 口径（业主 2026-11-15 明规则：`difficulty`
不指任何引理也可以）与 F 的预算四键 / `best_partial`（它们本来就不是便宜出口）。
所以本文件没有 "D/F 先试再判"那一条判据 —— 原计划里的 b 已由 lead 依证据撤回。

## 判据

| # | 判据 | 反真空 |
|---|---|---|
| a | `AP.system_prompt("M")` 的渲染面含「难点必须派下去」与「禁止预判」（逐字） | 删任一句 ⇒ `_m_anchor_problems` 必红 |
| c | 删掉任一条新句子 ⇒ a / e 必红；把旧句塞回去 ⇒ e 必红 | 两端都判（删掉一端正控 + 塞回一端负控） |
| d | `specs/*.py` 与 `agent_prompts.py` 的字符串常量里没有本仓真机名（`lp-ball` / `Sylow` / `p^2`） | 塞一条进同一套读法 ⇒ 必红；注释里有它 ⇒ 不红 |
| e | 旧句「优先派能一次给出可判定结果的角色」不在；「可判定是一步的性质，不是整题的准入」＋「优先派能把不确定性降低的角色」在 | 把旧句塞回去 ⇒ 必红 |
| f | 派活面：M 的提示词把「攻的是核心命题的哪一步」写进派活理由，且点名的理由字段是形状里真有的 `why`（不新造字段） | 删掉那一句 ⇒ 必红；`conductor.summon` 的工具参数里确实没有 `reason` |
| g | 跨角色：一般化的「难点不得预判」在每个角色的渲染面都读得到（共用段），带「试过哪几条路、每条卡在哪」 | 从共用段删掉 ⇒ 全部角色的检查必红 |
| h | 出边表恰好等于 `ALLOWED_EDGES[role]`（每个角色一份「我的出边各自擅长什么」表，从边表现算） | 删一条出边行 ⇒ 必红；多塞一条不存在的边 ⇒ 必红 |
| i | 每个出边一条非空专长 ＋ 一句机制；机制符号在盘上真有；没有出边的角色（C / V）读到「你没有出边」且不许出现「你的下级」 | 专长删成空 ⇒ 必红；摘掉机制 ⇒ 必红 |
| j | 那张表是从边表现算的（改 `ALLOWED_EDGES`，渲染面跟着变 —— 不是手抄的第二份名单）；加法没有把别的约束挤掉（共用停手规则、工具面、`specs/*.py` ≤800 行） | 把 A 的出边改成 B/D ⇒ 表必须跟着变；清空 ⇒ 必须变成「你没有出边」 |

为什么没有 b（D/F 的"先试再判"）：lead 2026-11-25 依四条证据撤回 ——
F 的预算四键是立项预算（`specs/f.py` 的 `max_rounds` 等）、F 停下必须交 `best_partial`
且下一轮拿它当种子、D 的四档放弃全有硬判据、业主 2026-11-15 已明定 `difficulty`
不指任何引理也可以。给 D 加"至少试过三条路径"会违背那条裁定，所以不加。

## 为什么 d 扫「字符串常量」而不是扫源码文本（规矩 R6 / R7）

源码的注释里留着取证现场（`# ... 真机 lp-ball-14 ...`），R6 明确允许那里写读数；
R7 要求判据看渲染后的那一行、而不是源码里的一段字。所以 d 用 AST 取字符串常量
（注释天然不在内）—— 若直接扫原始文本，这条判据会去逼人删掉取证注释，
而它要守的是「政策 / 提示词正文里不许写这一次的任务名」。负控两侧都判：
塞进一条字符串常量必红；同一句写在注释里不红（那正是 R6 允许的形态）。
"""
from __future__ import annotations

import ast
import functools
import pathlib
import re

import pytest

from agentflow import agent_prompts as AP
from agentflow import capabilities as C
from agentflow import schema as S
from agentflow.tools import build_registry

#: 渲染用的固定事实（与同族提示词判据同一套；判据必须是确定性的）。
TASK = "把这条链路走一遍"
ROOT = "D:/x"

#: 渲染过的角色：`schema.ROLES`（含 L，套件把 Lean 钉在开档）＋ 主控。
ALL_ROLES: tuple[str, ...] = tuple(S.ROLES) + (S.CONDUCTOR_ROLE,)

#: 要逐字读到的几句（与 `specs/m.py` / `agent_prompts.py` 的正文逐字对应）。
_DISPATCH = "难点必须派下去"                 # M 的 policy（a）
_NO_PREJUDGE = "禁止预判"                    # M 的 policy（a）
_NEW_ORDER = "可判定是一步的性质，不是整题的准入"   # M 的 policy（e）
_NEW_PICK = "优先派能把不确定性降低的角色"     # M 的 policy（e）
_OLD_PICK = "优先派能一次给出可判定结果的角色"  # 改前那半句（e 的负控）
_CORE_STEP = "攻的是核心命题的哪一步"         # 派活理由要写的那一格（f）
_REASON_FIELD = "`why`"                      # 形状面里真有的派活理由字段（f）
_TRIED_PATHS = "试过哪几条路、每条卡在哪"      # 路径清单（g / a 的配套）
_GENERAL = "「难」和「做不了」都不能预判"      # 共用段那条一般化规则（g）

#: 本仓真机名（d 的射程）：`lp-ball` 家族、真机 sylow 系列、`p^2` 这一档写法。
_FORBIDDEN_TASK_NAMES: tuple[str, ...] = ("lp-ball", "sylow", "p^2")

#: 被判的两处源码面（d）。
PKG = pathlib.Path(__file__).resolve().parents[1] / "src" / "agentflow"
SCANNED_SOURCES: tuple[pathlib.Path, ...] = (
    tuple(sorted((PKG / "specs").glob("*.py"))) + (PKG / "agent_prompts.py",)
)


@functools.lru_cache(maxsize=None)
def _prompt(role: str) -> str:
    """渲染某角色这一刻真正读到的提示词（判据只读渲染面，不读源码文本）。"""
    return AP.system_prompt(role, registry=build_registry().registry,
                            task=TASK, workspace_root=ROOT)


def _m_prompt() -> str:
    return _prompt(S.CONDUCTOR_ROLE)


def _policy_line(text: str, anchor: str) -> str:
    """渲染文本里含 `anchor` 的那一条 bullet 行（空串 = 读不到）。"""
    for line in text.splitlines():
        if anchor in line:
            return line
    return ""


# ============================================================ a：M 的两句（逐字）
def _m_anchor_problems(text: str) -> list[str]:
    """M 的渲染面缺了哪几句（空列表 = 都读得到）。纯函数：反真空拿删过的副本再喂它。"""
    out: list[str] = []
    for label, needle in (("派下去", _DISPATCH),
                          ("禁止预判", _NO_PREJUDGE),
                          ("新窄化口径（性质那一半）", _NEW_ORDER),
                          ("新窄化口径（派谁那一半）", _NEW_PICK)):
        if needle not in text:
            out.append(f"M 的渲染面读不到「{label}」：{needle!r}")
    if _OLD_PICK in text:
        out.append(f"M 的渲染面仍然教着旧窄化口径：{_OLD_PICK!r}")
    return out


def test_a_m_prompt_carries_difficulty_dispatch_and_no_prejudgment() -> None:
    """a：M 的渲染面（不是源码字符串）含「难点必须派下去」与「禁止预判」两句。"""
    text = _m_prompt()
    assert _m_anchor_problems(text) == [], "\n".join(_m_anchor_problems(text))
    # 两句各落在一条 policy bullet 上（不是被拆散在两行、也不是只在手册里）。
    dispatch = _policy_line(text, _DISPATCH)
    no_pre = _policy_line(text, _NO_PREJUDGE)
    assert dispatch.startswith("- ") and _DISPATCH in dispatch, dispatch
    assert no_pre.startswith("- ") and _NO_PREJUDGE in no_pre, no_pre
    # 禁止预判那一句要同时说清"谁才许判"与"带什么"：路径清单与试过之后。
    assert "路径清单" in no_pre, no_pre
    assert "试了哪几条、每条卡在哪" in no_pre, no_pre
    assert "试过具体路径之后" in no_pre, no_pre


# ============================================================ e：旧句不在、新句在
def test_e_the_narrowing_hint_no_longer_teaches_pick_what_pays_off() -> None:
    """e：旧句「优先派能一次给出可判定结果的角色」已不在；新口径两句都在。"""
    text = _m_prompt()
    assert _OLD_PICK not in text, (
        f"改前的窄化暗示还在渲染面里：{_OLD_PICK!r} —— 它把「可判定」读成整题的准入")
    assert _NEW_ORDER in text, f"读不到新的那一半：{_NEW_ORDER!r}"
    assert _NEW_PICK in text, f"读不到新的那一半：{_NEW_PICK!r}"
    line = _policy_line(text, _NEW_ORDER)
    assert "可判定是一步的性质" in line and _NEW_PICK in line, line


# ============================================================ c：反真空（两端）
def test_c_deleting_any_new_sentence_turns_the_check_red() -> None:
    """c：删掉任一条新句子 ⇒ 同一个检查函数必红；把旧句塞回去 ⇒ e 那一端也红。"""
    live = _m_prompt()
    assert _m_anchor_problems(live) == [], (
        "正控不成立：原样渲染面上这个检查函数就报红 ⇒ 下面的反真空没有意义")
    for needle in (_DISPATCH, _NO_PREJUDGE, _NEW_ORDER, _NEW_PICK):
        stripped = live.replace(needle, "")
        assert stripped != live, f"删 {needle!r} 没改变渲染面"
        problems = _m_anchor_problems(stripped)
        assert problems, f"删掉 {needle!r} 之后检查函数仍然绿 ⇒ 这条判据是橡皮图章"
    # 另一端：旧句塞回渲染面 ⇒ e 的那个读法必须点出来（不是"本来就查不到旧句"）。
    poisoned = live + "\n" + f"- {_OLD_PICK}；\n"
    assert _m_anchor_problems(poisoned), (
        f"把 {_OLD_PICK!r} 塞回渲染面，检查函数却一声不吭 ⇒ 它分不出「改好了」与「本来就没这句」")


# ============================================================ d：政策里不许有真机名
def _source_task_names(source_text: str,
                       names: tuple[str, ...] = _FORBIDDEN_TASK_NAMES) -> list[str]:
    """这一段源码的字符串常量里出现的真机名（注释与 docstring 之外的字面量）。

    为什么要过 AST：R6 允许注释里留取证现场（"真机 lp-ball-14 ..."），
    而政策 / 提示词正文不许写。直接扫原文会把两层混在一起 —— 于是判据要么逼人删注释，
    要么对真正文失效。这里只取 `ast.Constant` 的字符串值，注释天然不在内。
    """
    try:
        tree = ast.parse(source_text)
    except (SyntaxError, ValueError):
        # 解析不了不是"干净"：交给调用方当"没查成"处理。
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


def test_d_policies_and_prompts_carry_no_task_name() -> None:
    """d：`specs/*.py` 与 `agent_prompts.py` 的字符串常量里没有本仓真机名。"""
    assert SCANNED_SOURCES, "扫描面是空的 ⇒ 这条判据是真空的"
    problems: list[str] = []
    for path in SCANNED_SOURCES:
        problems += [f"{path.name}: {one}"
                     for one in _source_task_names(path.read_text(encoding="utf-8"))]
    assert problems == [], "政策 / 提示词正文里出现了本仓真机名（规矩 R6）：\n" + "\n".join(problems)


def test_d_a_planted_task_name_is_red_and_a_comment_is_not() -> None:
    """d 的两端反真空：塞进字符串常量必红；同一句只写在注释里不红（R6 允许）。"""
    planted = 'POLICY = ("先做一次真机 lp-ball-22 的复算",)\n'
    assert _source_task_names(planted), (
        "往字符串常量里塞真机名，同一个读法却一声不吭 ⇒ 这条判据咬不住政策正文")
    # 逐条都要能被这一套读法抓住（不是只抓 `lp-ball` 一个）。
    for name in _FORBIDDEN_TASK_NAMES:
        one = f'POLICY = ("真机 {name} 那一趟",)\n'
        assert _source_task_names(one), f"塞进 {name!r} 却抓不住 ⇒ 射程缺了这一档"
    comment_only = '# 真机 lp-ball-22（只是注释：R6 允许留现场）\nPOLICY = ("一般化的习惯",)\n'
    assert _source_task_names(comment_only) == [], (
        "注释里的取证现场被当成政策正文 ⇒ 这条判据会逼人删掉 R6 明确允许留下的读数")


# ============================================================ f：派活理由要写攻哪一步
def _core_step_problems(line: str) -> list[str]:
    """这一条派活理由的教法缺了哪几格（空列表 = 齐）。纯函数，供反真空复用。"""
    out: list[str] = []
    if _CORE_STEP not in line:
        out.append(f"派活理由没有要求写「{_CORE_STEP}」")
    if _REASON_FIELD not in line:
        out.append("没有点名派活理由落在哪一格（形状里真是 `why`）")
    return out


def test_f_the_dispatch_reason_must_name_the_core_step() -> None:
    """f：M 的提示词要求把「攻的是核心命题的哪一步」写进派活理由，且字段是 `why`。"""
    line = _policy_line(_m_prompt(), _DISPATCH)
    assert line, f"渲染面里没有「{_DISPATCH}」那一条，f 无处可判"
    assert _core_step_problems(line) == [], "；".join(_core_step_problems(line))
    # 不新造字段：`conductor.summon` 的工具参数里没有 `reason`；`why` 只在形状面上。
    spec = build_registry().registry.get("conductor.summon")
    props = dict(spec.params.get("properties") or {})
    assert "reason" not in props, (
        f"conductor.summon 的工具参数里出现了 reason：{sorted(props)} ⇒ "
        "提示词要求写进一个不存在的字段，模型照写只会被 schema 拒")
    assert "why" in AP.LOOP_PROTOCOL, (
        "形状骨架里也没有 `why` ⇒ 提示词点名的派活理由字段不真实")
    # 反真空：把那两格分别摘掉 ⇒ 同一个读法必红（不是"本来就查不到"）。
    for needle in (_CORE_STEP, _REASON_FIELD):
        broken = line.replace(needle, "")
        assert broken != line, f"夹具没摘到 {needle!r}"
        assert _core_step_problems(broken), (
            f"从派活理由那一句里摘掉 {needle!r} 之后仍然绿 ⇒ f 是橡皮图章")


# ============================================================ g：跨角色的一般化规则
def _general_rule_problems(text: str) -> list[str]:
    """这段渲染面缺了那条一般化规则吗（空列表 = 读得到）。纯函数，供反真空复用。"""
    out: list[str] = []
    if _GENERAL not in text:
        out.append(f"读不到一般化规则：{_GENERAL!r}")
    if _TRIED_PATHS not in text:
        out.append(f"读不到路径清单那一格：{_TRIED_PATHS!r}")
    return out


def test_g_every_role_reads_the_general_no_prejudgment_rule() -> None:
    """g：每个角色的渲染面都读得到那条一般化规则（它住在共用段里）。"""
    assert _GENERAL in AP.PARENT_STOP_TEXT, (
        "那条一般化规则不在共用段 `PARENT_STOP` 里 ⇒ 它只会到 M 一个人手上")
    problems: list[str] = []
    for role in ALL_ROLES:
        problems += [f"{role}: {one}" for one in _general_rule_problems(_prompt(role))]
    assert problems == [], "不是每个角色都读得到这条规则：\n" + "\n".join(problems)


def test_g_deleting_the_general_rule_turns_every_role_red() -> None:
    """g 反真空：把共用段里那一句删掉 ⇒ 全部角色的检查函数必红。"""
    stripped = AP.PARENT_STOP_TEXT.replace(_GENERAL, "")
    assert stripped != AP.PARENT_STOP_TEXT, "夹具没在共用段里删到那一句"
    assert _general_rule_problems(stripped), (
        "从共用段删掉那条规则之后检查函数仍然绿 ⇒ 这条判据是橡皮图章")
    for role in ALL_ROLES:
        assert _general_rule_problems(_prompt(role).replace(_GENERAL, "")), (
            f"{role}：从渲染面删掉那一句之后仍然绿")


# ============================================================ 出边专长表（g' / h' / i / j）
#: 表头那一句（渲染面里逐字）。出边清单不在任何角色声明里：它由
#: `agent_prompts.out_edge_experts_text` 从 `capabilities.ALLOWED_EDGES` 现算。
_EDGE_HEADER = "你派活的对象（出边）与它们各自擅长什么"
#: 没有出边的角色（C / V）读到的那一句。
_NO_EDGE = "你没有出边"
#: 边表加了角色、专长表还没补时的那一句（出现即红：那是"编不出来"的占位）。
_PLACEHOLDER = "这一格还没有专长描述"

#: 每个伙伴的专长必须能指到的机制：`伙伴 → ((相对 `agentflow/` 的文件, 符号名), …)`。
#: 与 `agent_prompts.OUT_EDGE_SPECIALTIES` 的每一行一一对应（j 逐条扫符号名真的存在）。
_SPECIALTY_MECHANISMS: dict[str, tuple[tuple[str, str], ...]] = {
    "A": (("src/agentflow/providers.py", "_plan_mode"),
          ("src/agentflow/tools/search_tools.py", "_TOOL_FUNCTIONS"),
          ("src/agentflow/quoteverify.py", "check_quote")),
    "B": (("src/agentflow/secretary_statement.py", "record_statement"),
          ("src/agentflow/vsigns.py", "sign_reading")),
    "C": (("src/agentflow/tools/graph_tools.py", "_TOOL_FUNCTIONS"),
          ("src/agentflow/tools/ledger_tools.py", "_TOOL_FUNCTIONS")),
    "D": (("src/agentflow/tools/research_tools.py", "LEGAL_TRANSITIONS"),
          ("src/agentflow/capabilities.py", "ALLOWED_EDGES")),
    "E": (("src/agentflow/agent_e/run_experiment.py", "run_experiment"),
          ("src/agentflow/schema.py", "EXPERIMENT_METHODS")),
    "F": (("src/agentflow/tools/attack_tools.py", "_REQUIRED_BUDGET_KEYS"),
          ("src/agentflow/attackround.py", "best_partial"),
          ("src/agentflow/verify.py", "stalled_without_partial")),
    "G": (("src/agentflow/tools/doc_tools.py", "_TOOL_FUNCTIONS"),
          ("src/agentflow/papermapping.py", "fill_evidence_cells"),
          ("src/agentflow/papercompile.py", "package_dir")),
    "H": (("src/agentflow/tools/review_tools.py", "_READ_TOOL_FUNCTIONS"),
          ("src/agentflow/tools/review_tools.py", "scan_document")),
    "L": (("src/agentflow/tools/formal_tools.py", "_TOOL_FUNCTIONS"),
          ("src/agentflow/tools/verify_tools.py", "detect_verifier")),
    "V": (("src/agentflow/verifications.py", "record_verification"),
          ("src/agentflow/vsigns.py", "sign_reading")),
}

#: 项目根（`agentflow/`）：机制路径从它算起。
PROJECT = PKG.parents[1]


def _edge_rows(text: str) -> dict[str, str]:
    """渲染面里那张出边专长表的逐行（`{角色: 那一行}`；空表 = 没有这一块）。"""
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines) if line.startswith(_EDGE_HEADER)), None)
    if start is None:
        return {}
    rows: dict[str, str] = {}
    for line in lines[start + 1:]:
        hit = re.match(r"^- ([A-Z])：", line)
        if hit is None:
            break
        rows[hit.group(1)] = line
    return rows


def _edge_set_problems(text: str, role: str,
                       want: frozenset[str] | None = None) -> list[str]:
    """g' 的纯读法：这一岗表里的角色集合必须恰好等于边表里它的出边。

    空列表 = 相等；多一个、少一个都算问题（这正是"以后加边不会漏"的承重点）。
    纯函数：反真空拿删过一行 / 多塞一行的副本再喂它。
    """
    expected = frozenset(C.ALLOWED_EDGES.get(role) or ()) if want is None else frozenset(want)
    got = frozenset(_edge_rows(text))
    if got == expected:
        return []
    missing = sorted(expected - got)
    extra = sorted(got - expected)
    return [f"{role}：出边表与 ALLOWED_EDGES 不等（缺 {missing} / 多 {extra}）"]


def _specialty_problems(text: str, role: str) -> list[str]:
    """h' 的纯读法：每个出边一条非空专长（带机制），没有出边就是那一句。"""
    expected = frozenset(C.ALLOWED_EDGES.get(role) or ())
    rows = _edge_rows(text)
    out: list[str] = []
    if not expected:
        if _NO_EDGE not in text:
            out.append(f"{role}：没有出边，却读不到「{_NO_EDGE}」那一句")
        return out
    for name in sorted(expected):
        line = rows.get(name, "")
        if not line:
            out.append(f"{role}：出边 {name} 没有专长那一行")
            continue
        body = line.split("：", 1)[1].strip() if "：" in line else ""
        if not body or _PLACEHOLDER in line:
            out.append(f"{role}：出边 {name} 的专长是空的 / 占位")
            continue
        if "（机制：" not in line:
            out.append(f"{role}：出边 {name} 的专长没有给机制（一句一机制）")
    return out


def test_h_every_roles_edge_table_equals_the_allowed_edges() -> None:
    """g'：每个角色的渲染面里，出边表恰好等于 `capabilities.ALLOWED_EDGES[role]`。"""
    problems: list[str] = []
    for role in ALL_ROLES:
        text = _prompt(role)
        problems += _edge_set_problems(text, role)
        if _EDGE_HEADER not in text:
            problems.append(f"{role}：渲染面里没有出边专长那一块")
    assert problems == [], "出边表与边表分家了：\n" + "\n".join(problems)
    # 反真空 ①：删掉某个角色的一条出边行 ⇒ 同一个读法必红（缺一条）。
    live = _prompt("M")
    rows = _edge_rows(live)
    assert rows, "夹具前提：M 的表读得到"
    victim = sorted(rows)[0]
    stripped = "\n".join(line for line in live.splitlines()
                         if not line.startswith(f"- {victim}："))
    assert _edge_set_problems(stripped, "M"), "删掉一条出边行之后仍然绿 ⇒ g' 是橡皮图章"
    # 反真空 ②：多塞一条不存在的边 ⇒ 必红（多一条）。必须塞进那张表里 ——
    # 塞在整份提示词末尾的话，表外的一行本来就不该被这张表读到（那是另一件事）。
    lines = live.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith(_EDGE_HEADER))
    poisoned = "\n".join(lines[:start + 1] + ["- Z：编出来的专长 —— 这一行不该在"]
                         + lines[start + 1:])
    assert _edge_set_problems(poisoned, "M"), "塞进一条不存在的边之后仍然绿 ⇒ g' 是橡皮图章"


def test_h_each_edge_has_a_specialty_and_mechanisms_are_real() -> None:
    """h'：每个出边一条非空专长（带机制）；每条机制在盘上真的有那个符号。"""
    # 专长表与边表覆盖的角色集合必须一致：有边没专长、或有专长没边，都红。
    edge_owners = {r for edges in C.ALLOWED_EDGES.values() for r in edges}
    assert set(AP.OUT_EDGE_SPECIALTIES) == edge_owners, (
        f"专长表与边表的角色集合不一致：缺 {sorted(edge_owners - set(AP.OUT_EDGE_SPECIALTIES))}"
        f" / 多 {sorted(set(AP.OUT_EDGE_SPECIALTIES) - edge_owners)}")
    problems: list[str] = []
    for role in ALL_ROLES:
        problems += _specialty_problems(_prompt(role), role)
    assert problems == [], "有出边读不到专长：\n" + "\n".join(problems)
    # 一句一机制：每个伙伴的机制符号真的在盘上。
    checked = 0
    for partner, mechanisms in _SPECIALTY_MECHANISMS.items():
        for rel, symbol in mechanisms:
            checked += 1
            path = PROJECT / rel
            if not path.is_file():
                problems.append(f"{partner}: 机制文件不存在：{rel}")
                continue
            if symbol not in path.read_text(encoding="utf-8"):
                problems.append(f"{partner}: {rel} 里读不到符号 {symbol!r}")
    assert checked >= 20, f"只核了 {checked} 条机制 ⇒ 映射表太小"
    assert problems == [], "能力暗示的机制指不到盘上的东西：\n" + "\n".join(problems)
    # 反真空 ①：把某条专长删成空 ⇒ h' 必红。
    live = _prompt("D")
    victim = sorted(_edge_rows(live))[0]
    hollow = "\n".join(
        (f"- {victim}：" if line.startswith(f"- {victim}：") else line)
        for line in live.splitlines())
    assert _specialty_problems(hollow, "D"), "专长删成空之后仍然绿 ⇒ h' 是橡皮图章"
    # 反真空 ②：把机制那一段摘掉 ⇒ h' 必红。
    no_mech = "\n".join(line.replace("（机制：", "（") if line.startswith("- ") else line
                        for line in live.splitlines())
    assert _specialty_problems(no_mech, "D"), "摘掉机制之后仍然绿 ⇒ h' 是橡皮图章"


def test_i_no_edge_roles_do_not_get_a_fake_subordinate() -> None:
    """i：没有出边的角色（`ALLOWED_EDGES` 里是空集）读到那一句，且不许出现「你的下级」。"""
    empty = [role for role in ALL_ROLES if not (C.ALLOWED_EDGES.get(role) or ())]
    assert empty, "边表里一个空出边角色都没有 ⇒ 这条判据没有对象（边表变了？）"
    for role in empty:
        text = _prompt(role)
        assert _NO_EDGE in text, f"{role}：没有出边，却读不到「{_NO_EDGE}」那一句"
        assert not _edge_rows(text), f"{role}：没有出边，表里却列出了角色"
        assert "你的下级" not in text, (
            f"{role}：没有出边，提示词里却出现了「你的下级」⇒ 编了一段不存在的下级")
    # 反真空：给一个空出边角色塞一行"下级" ⇒ 同一个读法必红。
    victim = empty[0]
    poisoned = _prompt(victim) + "\n你的下级会替你把这件事做完。\n"
    assert "你的下级" in poisoned, "夹具没塞进去"
    assert "你的下级" not in _prompt(victim), "正控前提不成立：原渲染面里就有「你的下级」"


def test_j_the_table_is_derived_from_the_edge_table_not_hand_copied(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """j：出边清单是现算的 —— 改边表，表跟着变（证明它不是另一份手写名单）。"""
    _prompt.cache_clear()
    baseline = _edge_rows(_prompt("A"))
    assert set(baseline) == set(C.ALLOWED_EDGES["A"]), baseline
    monkeypatch.setitem(C.ALLOWED_EDGES, "A", frozenset({"B", "D"}))
    widened = _edge_rows(AP.system_prompt("A", registry=build_registry().registry,
                                          task=TASK, workspace_root=ROOT))
    assert set(widened) == {"B", "D"}, (
        f"把 A 的出边改成 B/D 之后表没跟着变（{sorted(widened)}）⇒ 它是手抄的第二份名单")
    monkeypatch.setitem(C.ALLOWED_EDGES, "A", frozenset())
    emptied = AP.system_prompt("A", registry=build_registry().registry,
                               task=TASK, workspace_root=ROOT)
    assert _NO_EDGE in emptied and not _edge_rows(emptied), (
        "把 A 的出边清空之后表里还在列人 ⇒ 它不是从边表现算的")
    _prompt.cache_clear()


def test_j_the_additions_do_not_squeeze_out_other_constraints() -> None:
    """j（续）：加了这块之后别的约束还在 —— 共用停手规则、工具面、`specs/*.py` ≤800 行。"""
    problems: list[str] = []
    for role in ALL_ROLES:
        path = PROJECT / "src" / "agentflow" / "specs" / f"{role.lower()}.py"
        if path.is_file():
            lines = len(path.read_text(encoding="utf-8").splitlines())
            if lines > 800:
                problems.append(f"{path.name} 有 {lines} 行 ⇒ 越过了本仓 800 行体量软基线")
        text = _prompt(role)
        if "花销预算耗尽时你必须收工" not in text:
            problems.append(f"{role}: 共用停手规则被挤掉了")
        if "可读" not in text:
            problems.append(f"{role}: 工具面那一行被挤掉了")
        if "可改" not in text and "只读" not in text:
            problems.append(f"{role}: 工具面的可改 / 只读那一行被挤掉了")
    assert problems == [], "加法把别的约束挤掉了：\n" + "\n".join(problems)


def test_h_d_abandon_rule_is_untouched() -> None:
    """h（附）：D 的 difficulty / abandon 口径一字未动（lead 2026-11-25 撤回"至少试过三条"）。"""
    text = _prompt("D")
    assert "至少试过三条" not in text, (
        "D 的提示词里出现了「至少试过三条路径」那一档 ⇒ 越界改动了 `difficulty` 口径")
    for fragment in ("说清难在哪，**不指任何引理也可以**",
                     "`counterexample`**：给 `experiment_id`",
                     "`space_too_large`**：给 `space`",
                     "abandon_difficulty_not_genuine"):
        assert fragment in text, (
            f"D 的放弃口径原文读不到了：{fragment!r} ⇒ 这一改动到了不该动的那几格")
