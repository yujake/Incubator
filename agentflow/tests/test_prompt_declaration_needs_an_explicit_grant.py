# -*- coding: utf-8 -*-
"""PROMPT-DECL（2026-11-26）：点名 ≠ 授权 —— 声明只在用户明确授权时才写。

## 为什么有这条

业主 2026-11-26 逐字：「做提示词侧明确，不要乱改代码。」以及
「就应该拦能不能入库，入库就当信任为参考文献了。」

现场读数（只读取证，`agentflow/temp/incident2/REPORT.md` §①）：用户原话只说
「参考这份材料的思路，给出完整详细的证明」——没有一个字授权它当参考文献；
M 却把「用户提到了这份 PDF」写成声明 `{"paths": [...], "verbatim": "…参考它的思路…"}`，
A 照单收编进 `literature`，之后成文时它成了唯一被引的来源。

既有教法的洞（改前逐字，`specs/m.py`）：「只有用户提示词里明确点名的
（「a.pdf 是可靠参考文献」「b/ 里都是」这类）才算可靠参考文献、才可入库」——
「点名」与「授权」在这句里是同一个词。`verbatim` 只被要求「是用户那句话的原文，
别改写」，没有要求原话里真有授权，于是「留痕」读起来像是「证据」。

## 射程（只动教法，不动代码）

- `specs/m.py`：M 的两情形（明确授权 ⇒ 可写声明 / 只是点名一份要消化的材料 ⇒
  不得写声明）+「不得替用户授权 + 拿不准就 pending」。
- `specs/a.py`：A 读声明时核 `paths` ↔ `verbatim` 是否互相对得上；对不上 ⇒ 按
  「声明不成立」处理、只当可读材料、收件 / 回执如实写。
- `agent_prompts.py` 的共用段：那句总纲「点名 ≠ 授权」（渲染在未收编材料的读数旁）。

不碰任何写口、门、阈值；`specs/*.py` 的权限面（动作表 / 边 / 写集）一个字没动。

## 判据（a–h 为任务书八条，i / j 是补强）

| # | 判据 | 反真空 |
|---|---|---|
| a | M 的渲染面含「点名 ≠ 授权」与两种情形（逐字关键词） | 删任一句 ⇒ M 必红 |
| b | M 的渲染面含「不得替用户授权」与「拿不准就 pending」 | 删任一句 ⇒ M 必红 |
| c | A 的渲染面含「声明不成立 ⇒ 只当可读材料、如实写」 | 删任一句 ⇒ A 必红 |
| d | 反真空总闸：正控先绿；删任一锚点 ⇒ 对应角色的同一读法必红 | 两端都判 |
| e | 政策正文 0 个本仓真机名（R6） | 塞名字必红；只在 `#` 注释里绿 |
| f | 教法里没有「两种身份 / 可引与不可引」这类已作废口径 | 塞一句 ⇒ 必红 |
| g | `specs/*.py` ≤800 行；11 个角色的渲染面仍含停手规则与工具面 | 删停手规则 ⇒ 必红 |
| h | 体量：两条教法有上界、11 格渲染面不越既有上限 | 量不到 ⇒ 也红 |
| i | 共用段那句总纲真的渲染在「未收编的本地材料」读数里 | 删总纲 ⇒ 必红 |
| j | 旧口径「点名即可入库」不许回来 | 塞回旧句 ⇒ 必红 |

为什么只判渲染面：规矩 R7 —— 声明面（源码字符串）不等于渲染面
（`AP.system_prompt(role)` 渲染后的那一行）；判据读的是模型真正读到的那一行。
"""
from __future__ import annotations

import ast
import functools
import json
import pathlib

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

# ============================================================ 两条教法各自的锚点
#: M 那一条 policy 的认领词（渲染产物里按它取整行）。
_M_HEAD = "工作区里有参考材料时"

#: a：两种情形与「点名 ≠ 授权」本身（逐字，别断言整段）。
_M_SITUATIONS: tuple[str, ...] = (
    "点名 ≠ 授权",
    "用户明确授权当参考文献",
    "只是点名一份要消化的材料",
    "「参考它的思路」「重写它」「给出证明」这类",
    "**不得**写声明",
    "那份材料只当可读材料用",
)

#: a 的第二半：明确授权那一档的判据（原话里真有授权才可写声明）。
_M_GRANT: tuple[str, ...] = (
    "只有用户原话里**明确授权**",
    "才可写声明、才可入库",
    "`verbatim` 必须是你抄下来的用户原话",
    "那句话里**真有授权**",
    "用户的措辞里没有授权 ⇒ `paths` 写空列表",
)

#: b：不得替用户授权 + 拿不准就 pending。
_M_GUARD: tuple[str, ...] = (
    "**你不得替用户授权**",
    "拿不准原话里有没有授权时**不写声明**",
    "「待用户确认」的 pending 项",
    "**不许先写声明再补依据**",
)

#: A 那一条 policy 的认领词。
_A_HEAD = "是你入库的唯一白名单"

#: c：A 读声明时核成立性，对不上就如实写「声明不成立」。
_A_DECL: tuple[str, ...] = (
    "`paths` 与 `verbatim` 必须互相对得上",
    "那句话里必须**真有授权**",
    "`paths` 不许超出那句话点名的范围",
    "按「声明不成立」处理",
    "只当可读材料用",
    "如实写「**声明不成立：原话未授权**」",
)

#: 每个角色的锚点表（a / b / c / d 逐条判）。
_ROLE_ANCHORS: dict[str, tuple[str, ...]] = {
    "M": _M_SITUATIONS + _M_GRANT + _M_GUARD,
    "A": _A_DECL,
}

#: 每条锚点必须落在同一条 bullet 上（不是被拆散在几行里、也不是只在手册里）。
_ROLE_HEAD: dict[str, str] = {"M": _M_HEAD, "A": _A_HEAD}


@functools.lru_cache(maxsize=None)
def _prompt(role: str) -> str:
    """渲染某角色这一刻真正读到的提示词（判据只读渲染面，不读源码文本）。"""
    return AP.system_prompt(role, registry=build_registry().registry,
                            task=TASK, workspace_root=ROOT)


def _policy_line(text: str, anchor: str) -> str:
    """渲染文本里含 `anchor` 的那一条 bullet 行（空串 = 读不到）。"""
    for line in text.splitlines():
        if line.startswith("- ") and anchor in line:
            return line
    return ""


def _problems(role: str, text: str) -> list[str]:
    """`text`（该角色的渲染面）缺了哪几句（空列表 = 齐）。纯函数，反真空拿删过的副本喂它。"""
    return [f"{role} 的渲染面读不到「{needle}」"
            for needle in _ROLE_ANCHORS[role] if needle not in text]


# ============================================================ a / b / c
def test_a_m_prompt_states_the_two_situations_and_pointing_is_not_a_grant() -> None:
    """a：M 的渲染面含「点名 ≠ 授权」与两种情形（逐字关键词，不读源码）。"""
    text = _prompt("M")
    problems = [f"M 的渲染面读不到「{needle}」"
                for needle in _M_SITUATIONS + _M_GRANT if needle not in text]
    assert problems == [], "\n".join(problems)
    line = _policy_line(text, _M_HEAD)
    assert line, f"M 的渲染面里没有「{_M_HEAD}」这一条 —— 那两种情形没有落脚点"
    missing_on_line = [n for n in _M_SITUATIONS + _M_GRANT if n not in line]
    assert missing_on_line == [], (
        "那两种情形没有长在同一条教法上（被拆散了读者就分不清）："
        f"{missing_on_line}\n{line[:160]}")


def test_b_m_prompt_forbids_speaking_for_the_user_and_says_pending_when_unsure() -> None:
    """b：M 的渲染面含「不得替用户授权」与「拿不准就 pending」。"""
    text = _prompt("M")
    problems = [f"M 的渲染面读不到「{needle}」" for needle in _M_GUARD if needle not in text]
    assert problems == [], "\n".join(problems)
    line = _policy_line(text, _M_HEAD)
    assert line, f"M 的渲染面里没有「{_M_HEAD}」这一条 —— b 无处可判"
    assert all(needle in line for needle in _M_GUARD), line[:160]


def test_c_a_prompt_treats_a_broken_declaration_as_read_only_and_says_so() -> None:
    """c：A 的渲染面含「声明不成立 ⇒ 只当可读材料、如实写」。"""
    text = _prompt("A")
    problems = [f"A 的渲染面读不到「{needle}」" for needle in _A_DECL if needle not in text]
    assert problems == [], "\n".join(problems)
    line = _policy_line(text, _A_HEAD)
    assert line, f"A 的渲染面里没有「{_A_HEAD}」这一条 —— c 无处可判"
    assert all(needle in line for needle in _A_DECL), line[:160]


# ============================================================ d：反真空
def test_d_deleting_any_anchor_turns_its_role_red() -> None:
    """d：删掉任一锚点 ⇒ 对应角色的同一个读法必红（不是"本来就查不到"）。"""
    live = {role: _prompt(role) for role in _ROLE_ANCHORS}
    # 正控：原样渲染面上这个读法必须绿 —— 否则下面的反真空没有意义。
    for role, text in live.items():
        assert _problems(role, text) == [], (
            f"正控不成立：{role} 的原样渲染面就报红 ⇒ 反真空证明不了什么")
    for role, anchors in _ROLE_ANCHORS.items():
        for needle in anchors:
            stripped = live[role].replace(needle, "")
            assert stripped != live[role], f"删 {needle!r} 没改变 {role} 的渲染面"
            assert _problems(role, stripped), (
                f"从 {role} 的渲染面删掉 {needle!r} 之后仍然绿 ⇒ 这条判据是橡皮图章")
    # 反真空的另一端：两个角色不是同一个读法（A 没有 M 的授权口令，M 没有 A 的成立性口径）。
    assert "声明不成立" not in live["M"], "A 的声明成立性口径被抄进了 M（两条教法分不开）"
    assert "**你不得替用户授权**" not in live["A"], (
        "M 的授权口令被抄进了 A（两条教法分不开）")


# ============================================================ e：政策里不许有真机名
#: 本仓真机名（e 的射程）：只认这两串 —— 它们出现在政策正文里就是 R6 违规。
_FORBIDDEN_TASK_NAMES: tuple[str, ...] = ("sunflower-digest-2", "an-exponential-bound")

#: 被判的两处源码面（e）：政策真身 ＋ 提示词装配面 ＋ 手册。
SCANNED_SOURCES: tuple[pathlib.Path, ...] = SPECS + (
    PKG / "agent_prompts.py", PKG / "agent_skills.py")


def _source_task_names(source_text: str,
                       names: tuple[str, ...] = _FORBIDDEN_TASK_NAMES) -> list[str]:
    """这一段源码的字符串常量里出现的真机名（注释与 docstring 之外的字面量）。

    为什么要过 AST：R6 允许注释里留取证现场（"某次真机的读数"），而政策 / 提示词正文
    不许写。直接扫原文会把两层混在一起 —— 于是判据要么逼人删注释，要么对真正文失效。
    这里只取 `ast.Constant` 的字符串值，注释天然不在内。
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


def test_e_declaration_policies_carry_no_task_name() -> None:
    """e：政策 / 提示词正文里 0 个本仓真机名（R6）。"""
    assert SCANNED_SOURCES, "扫描面是空的 ⇒ 这条判据是真空的"
    problems: list[str] = []
    for path in SCANNED_SOURCES:
        problems += [f"{path.name}: {one}"
                     for one in _source_task_names(path.read_text(encoding="utf-8"))]
    assert problems == [], "政策 / 提示词正文里出现了本仓真机名（规矩 R6）：\n" + "\n".join(problems)
    # 渲染面也扫一遍：真机名若经由 `_RELIABLE_REFS_SHAPE` 一类拼接进了模型面，同样算违规。
    for role in ("M", "A"):
        low = _prompt(role).lower()
        planted = [name for name in _FORBIDDEN_TASK_NAMES if name.lower() in low]
        assert planted == [], f"{role} 的渲染面里出现了真机名 {planted}"


def test_e_a_planted_task_name_is_red_and_a_comment_is_not() -> None:
    """e 的两端反真空：塞进字符串常量必红；同一句只在注释里绿（R6 允许）。"""
    for name in _FORBIDDEN_TASK_NAMES:
        planted = f'POLICY = ("先复算一遍 {name} 那一趟",)\n'
        assert _source_task_names(planted), f"塞进 {name!r} 却抓不住 ⇒ 射程缺了这一档"
    comment_only = (
        f'# 真机 {_FORBIDDEN_TASK_NAMES[0]} / {_FORBIDDEN_TASK_NAMES[1]}（注释：R6 允许留现场）\n'
        'POLICY = ("一般化的习惯",)\n')
    assert _source_task_names(comment_only) == [], (
        "注释里的取证现场被当成政策正文 ⇒ 这条判据会逼人删掉 R6 允许留下的读数")


# ============================================================ f：已作废的两种身份
#: 业主 2026-11-26 作废的那一版口径：给文献分「可引 / 不可引」两种身份。
_DEPRECATED_IDENTITY: tuple[str, ...] = (
    "两种身份", "可引与不可引", "可引用与不可引用", "可引 / 不可引",
    "role=reference", 'as": "reference', "身份是 reference", "input 身份",
    "reference 身份",
)


def _identity_problems(text: str) -> list[str]:
    """这段教法里出现了已作废的「两种身份」口径吗（空列表 = 干净）。纯函数，反真空复用。"""
    return [f"教法里出现了已作废的「两种身份 / 可引与不可引」口径：{token!r}"
            for token in _DEPRECATED_IDENTITY if token in text]


def test_f_the_teaching_carries_no_deprecated_two_identity_framing() -> None:
    """f：教法里不许出现「两种身份 / 可引与不可引」这类已被业主作废的口径。"""
    problems: list[str] = []
    for role in _ROLE_ANCHORS:
        text = _prompt(role)
        problems += _identity_problems(text)
        line = _policy_line(text, _ROLE_HEAD[role])
        assert line, f"{role}：渲染面里没有「{_ROLE_HEAD[role]}」那一条，f 无处可判"
        problems += _identity_problems(line)
    assert problems == [], "\n".join(problems)


def test_f_planting_the_deprecated_framing_turns_the_teaching_red() -> None:
    """f 的反真空：往教法里塞一句已作废的口径 ⇒ 同一个读法必红。"""
    for role in _ROLE_ANCHORS:
        line = _policy_line(_prompt(role), _ROLE_HEAD[role])
        for token in ("两种身份", "可引与不可引", "role=reference"):
            assert _identity_problems(line + token), (
                f"往 {role} 的教法里塞 {token!r} 之后仍然绿 ⇒ f 咬不住")


# ============================================================ j：旧口径不许回来
#: 改前那两句把「点名」当「授权」的原话（一出现就说明这一改被回退或绕过了）。
_OLD_FRAMING: tuple[tuple[str, str], ...] = (
    ("M", "才算可靠参考文献、才可入库"),
    ("M", "没点名的一律只能当研究参考"),
    ("A", "只有用户点名的才可入库"),
    ("A", "M 会把用户提示词里点名的文件/目录逐字记进"),
)


def _old_framing_problems(role: str, text: str) -> list[str]:
    """旧口径「点名即可入库」的残留（空列表 = 干净）。纯函数，反真空复用。"""
    return [f"{role} 的教法里还留着旧口径：{old!r}"
            for who, old in _OLD_FRAMING if who == role and old in text]


def test_j_the_old_pointing_equals_grant_wording_is_gone() -> None:
    """j：M / A 的教法里不许再有「点名 = 可入库」的原话。"""
    problems: list[str] = []
    for role in _ROLE_ANCHORS:
        problems += _old_framing_problems(role, _prompt(role))
    assert problems == [], "\n".join(problems)


def test_j_planting_the_old_wording_turns_it_red() -> None:
    """j 的反真空：把旧句塞回去 ⇒ 同一个读法必红。"""
    for role in _ROLE_ANCHORS:
        line = _policy_line(_prompt(role), _ROLE_HEAD[role])
        for who, old in _OLD_FRAMING:
            if who != role:
                continue
            assert _old_framing_problems(role, line + old), (
                f"把 {old!r} 塞回 {role} 的教法里仍然绿 ⇒ j 咬不住")


# ============================================================ g：体量与"没挤掉别的约束"
#: `specs/*.py` 的行数软基线（本仓既有）。
_SPEC_LINE_CAP = 800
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


def test_g_specs_stay_below_800_lines_and_no_constraint_is_squeezed_out() -> None:
    """g：`specs/*.py` ≤800 行；11 个角色仍读得到停手规则与工具面。"""
    problems: list[str] = []
    for path in SPECS:
        lines = len(path.read_text(encoding="utf-8").splitlines())
        if lines > _SPEC_LINE_CAP:
            problems.append(f"{path.name} 有 {lines} 行 ⇒ 越过了本仓 {_SPEC_LINE_CAP} 行软基线")
    for role in ALL_ROLES:
        problems += _constraint_problems(role, _prompt(role))
    assert problems == [], "加法把别的约束挤掉了 / 体量越线：\n" + "\n".join(problems)


def test_g_deleting_the_stop_rule_turns_the_check_red() -> None:
    """g 的反真空：从任一角色的渲染面摘掉停手规则 ⇒ 同一个读法必红。"""
    for role in ALL_ROLES:
        text = _prompt(role)
        assert _constraint_problems(role, text) == [], (
            f"正控不成立：{role} 的渲染面本来就缺停手规则 / 工具面")
        broken = text.replace(_STOP_RULE, "")
        assert broken != text, f"夹具没摘到 {role} 的停手规则"
        assert _constraint_problems(role, broken), (
            f"摘掉 {role} 的停手规则之后仍然绿 ⇒ g 的这一格不可达")


# ============================================================ h：体量上限
#: 两条教法各自的上界（字符）：一条 policy 的教法不该长到变成第二份读数表。
_ONE_LINE_CAP = 1_800
#: 单个角色渲染面的上限（既有口径：今天实测最大一格 ≈ 11.4 万字符）。
_ROLE_PROMPT_CAP = 150_000
#: 十一个角色渲染面合计的上限（既有口径：今天实测 ≈ 74 万字符）。
_TOTAL_PROMPT_CAP = 1_000_000


def test_h_the_teaching_is_bounded_and_the_prompt_total_does_not_grow_past_its_cap() -> None:
    """h：两条教法有上界；11 格渲染面与合计都不越既有上限。"""
    problems: list[str] = []
    lengths: dict[str, int] = {}
    for role in _ROLE_ANCHORS:
        line = _policy_line(_prompt(role), _ROLE_HEAD[role])
        assert line, f"{role}：渲染面里没有「{_ROLE_HEAD[role]}」那一条，h 无处可量"
        lengths[role] = len(line)
        if len(line) > _ONE_LINE_CAP:
            problems.append(f"{role} 的那一条教法 {len(line)} 字，越过 {_ONE_LINE_CAP} 字上限")
    total = 0
    for role in ALL_ROLES:
        text = _prompt(role)
        total += len(text)
        if len(text) > _ROLE_PROMPT_CAP:
            problems.append(f"{role} 的渲染面 {len(text)} 字符，越过 {_ROLE_PROMPT_CAP} 上限")
    if total > _TOTAL_PROMPT_CAP:
        problems.append(f"十一个角色的渲染面合计 {total} 字符，越过 {_TOTAL_PROMPT_CAP} 上限")
    # 反真空：真的量到了东西（没有读数的"不越线"什么也证明不了）。
    assert len(lengths) == len(_ROLE_ANCHORS), lengths
    assert min(lengths.values()) > 400, lengths
    assert total > 700_000, f"合计只有 {total} 字符 ⇒ 渲染面不对，这一条在量空气"
    assert problems == [], "体量越线：\n" + "\n".join(problems)


# ============================================================ i：共用段那句总纲
def _shared_note(tmp_path: pathlib.Path) -> str:
    """造一个"有未收编材料"的最小工作区，取共用段渲染出来的那一条读数。"""
    ws = tmp_path / "ws"
    (ws / "library").mkdir(parents=True)
    (ws / "data").mkdir(parents=True)
    (ws / "library" / "input.pdf").write_bytes(b"%PDF-1.4 probe")
    (ws / "data" / "literature.json").write_text(json.dumps({"rows": []}), encoding="utf-8")
    (ws / "RELIABLE-REFERENCES.json").write_text(
        json.dumps({"paths": [], "verbatim": "参考它的思路，给出证明"}, ensure_ascii=False),
        encoding="utf-8")
    return AP._pending_local_materials(str(ws), role="M")


def _note_problems(note: str) -> list[str]:
    """共用段总纲缺了哪一句（空列表 = 齐）。纯函数，反真空复用。"""
    out: list[str] = []
    for needle in ("点名 ≠ 授权", "明确授权", "只是被点名来消化的材料不是授权"):
        if needle not in note:
            out.append(f"共用段的本地材料读数里读不到「{needle}」")
    if "只有用户点名的才可入库" in note:
        out.append("共用段的本地材料读数里还留着旧口径「只有用户点名的才可入库」")
    return out


def test_i_the_shared_fact_note_says_pointing_is_not_a_grant(tmp_path: pathlib.Path) -> None:
    """i：共用段（渲染在「未收编的本地材料」读数旁）的一句总纲写着「点名 ≠ 授权」。"""
    note = _shared_note(tmp_path)
    assert "未收编的本地材料" in note, "夹具没渲染出本地材料那一条 ⇒ i 在量空气"
    problems = _note_problems(note)
    assert problems == [], "\n".join(problems)


def test_i_deleting_the_general_line_turns_the_note_red(tmp_path: pathlib.Path) -> None:
    """i 的反真空：把总纲那一句从渲染出来的读数里摘掉 ⇒ 同一个读法必红。"""
    note = _shared_note(tmp_path)
    assert _note_problems(note) == [], "正控不成立：夹具渲染出来的读数本来就缺总纲"
    broken = note.replace("点名 ≠ 授权", "")
    assert broken != note, "夹具没摘到总纲那一句"
    assert _note_problems(broken), "摘掉「点名 ≠ 授权」之后仍然绿 ⇒ i 是橡皮图章"
    # 另一端：旧口径塞回去（m.py 的 M 正文不许再出现它，共用段同理）。
    assert _note_problems(note + "只有用户点名的才可入库"), (
        "把旧口径塞回共用段之后仍然绿 ⇒ i 咬不住回退")
