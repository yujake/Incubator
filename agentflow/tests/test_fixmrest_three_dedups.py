# -*- coding: utf-8 -*-
"""判据：M 的「何时成文 / 何时派 G」「叫停三入口」与 D 的「放弃四档」三处去重。

这一版动的三处（审计 `temp/audit-mad/REPORT.md` §1.1 M2/M3、§1.7 第 3/4/6 条、
§3.1 D6、§4 V6；落地报告 `temp/fixmrest/REPORT.md`）：

- M3：旧 L21「全部研究落定、可以写论文时，才进入成文阶段」与旧 L68「两阶段的分工」
  讲同一条相位规则 ⇒ 合成一条（L21 为唯一权威，L68 退化成指针）。
- M2：旧 L34「用户表达出停意就调 conductor.stop」与旧 L45「叫停有三个入口」讲同一件事，
  旧 L45 的 ① 还把 stop 的内部五步又抄了一遍 ⇒ 三个入口并进 L34；旧 L45 尾巴上
  「判数学有没有往前走」那三问迁到「先窄后宽」那一条（它属"这一轮算不算进展"）。
  M19 防回归：`conductor.cancel` 的唯一教就在新的 ③ 里。
- D6：`specs/d.py` 的「命题不能悬着」与手册「换号时把理由给清：四档」各把四档的
  填法写了一遍 ⇒ 政策只留接口（两条路 / 四档名字 / 每档必给哪一格 / 拒信码），
  逐档"那几格要填成什么才算数"归手册那一节，政策给指针。

## 判据（与施工单的 a–h 逐条对应）

| # | 判据 | 用例 |
|---|---|---|
| a | M3：成文阶段在政策里只出现一处；审计点名的那句逐字在；指针落地 | `test_a_*` |
| b | 反真空：把「不派 G」那句删掉 ⇒ a 红 | `test_b_*` |
| c | M2：三个叫停入口的名字在同一段（正控），且那一条是唯一一条 | `test_c_*` |
| d | M19：`conductor.cancel` 的教仍 ≥1（现算：政策/手册正文的行数，不是工具清单行） | `test_d_*` |
| e | 反真空：把 cancel 那半句删掉 ⇒ d 红 | `test_e_*` |
| f | D6：四档填法的权威只在手册一处；四档各自仍可读（逐档一个用例） | `test_f_*` |
| g | 反真空：把手册那一节摘掉 ⇒ f 红 | `test_g_*` |
| h | 字数：M 与 D 各自下降（政策段与整份提示词两档都量） | `test_h_*` |

「字数」口径与审计一致：去掉全部空白后的字符数（`_flat`）。改前那一档的读数写在
`_BEFORE` 里（`temp/fixmrest/REPORT.md` 的 §5 是同一批读数）。
"""
from __future__ import annotations

import dataclasses
import re
import tempfile
from pathlib import Path

import pytest

from agentflow import agent_prompts as AP
from agentflow import settings as SET
from agentflow.conductor import Conductor
from agentflow.promptkit import Scope
from agentflow.store import Store
from agentflow.tools import build_registry

ROLE_POLICY = "ROLE_POLICY"
SKILLS_INDEX = "SKILLS_INDEX"

#: 改前的读数（2026-11-28，HEAD 026a68f3 之后、本改之前；见 `temp/fixmrest/REPORT.md` §5）。
#: 两档都记：政策段是定值（Lean 开/关逐字相同），整份提示词是两档之差。
#:
#: Lean 开档那一列不是直接量到的（改前只渲了关档），它是同一份渲染面复算出来的：
#: `before(lean off) + [after(lean on) − after(lean off)]`，前提是本改那几条在 Lean
#: 两档里逐字相同 —— `temp/fixmrest/lean_pair.txt` 逐行比过，相同。
_BEFORE = {
    # Lean 关（产品缺省）
    "M_policy": 26_885,
    "M_prompt_off": 111_168,
    "D_policy": 12_208,
    "D_prompt_off": 83_202,
    # Lean 开（套件基线；`conftest.py` 钉的那一档）＝上列 + 两档之差（M +1_082 / D +65）
    "M_prompt_on": 112_250,
    "D_prompt_on": 83_267,
    # 条目级：M 的叫停组（旧 L34+L45 = 320+480）与 D 的四档那一条（旧 L18）
    "M_stop_group": 800,
    "D_abandon_item": 1_375,
}

#: 判据用的上限。整份提示词取Lean 开那一档的改前值：那是两档里较大的一个，
#: 于是同一条断言在两档下都成立（关档的读数更小，不会因为换档而假红）。
_LIMIT = {
    "M_policy": 26_885,     # 改后 26_822（两档同值）
    "M_prompt": 112_250,    # 改后 112_180（Lean 开）/ 111_098（Lean 关）
    "D_policy": 12_208,     # 改后 11_671（两档同值）
    "D_prompt": 83_267,     # 改后 82_691（Lean 开）/ 82_626（Lean 关）
    "M_stop_group": 560,    # 改后实测 506（改前两条合计 800）
    "D_abandon_item": 900,  # 改后实测 838（改前 1_375）
}

#: M3 的点名措辞（审计 §1.7 第 3 条：删掉它必须让 a 红）。
M3_NO_G = "题面没说「整理成论文 / 交付论文 / 稿件」时**不要**派 G"

#: M2 的三个入口名（正控：同一段里都得在）。
STOP_NAMES: tuple[str, ...] = (
    "conductor.stop", "conductor.stop(force=True)", "conductor.cancel", "三个入口",
)

#: D6：政策里不该再出现的「逐档填法」指纹（改前都在政策里，见报告 §4 的逐条表）。
D_FILL_FINGERPRINTS: tuple[tuple[str, str], ...] = (
    ("defect_ref 的形状", "形如 `verifications/<号>.jsonl#v-00000N`"),
    ("defect_ref 指的那一行", "指着这条命题自己那一行判词「有毛病」"),
    ("salvaged 的五条件", "引理要在册、`status=active`、`kind=lemma`、有正文有证明有经手人"),
    ("晚注册不是问题", "比被放弃的那条晚注册不是问题"),
    ("space 的读数源", "取 `numericproof._space_reading` 认的字段"),
    ("quote_reason 的拼装", "标记与时间戳由系统按这几格拼进"),
    ("有稿无签的字段清单", "逐份列「有稿无签」清单"),
    ("放弃后看板", "放弃之后回头看一眼板"),
    ("2026-11-15 的语义", "放弃之后按正常流程注册新命题"),
)

#: D6：四档各自「在政策里读得到接口 / 在手册里读得到填法」的针脚。
#: 每一项 = (档名, 政策里必须有的几串, 手册那一节里必须有的几串)。
TIERS: tuple[tuple[str, tuple[str, ...], tuple[str, ...]], ...] = (
    ("math_error",
     ("`math_error`", "`defect_ref`"),
     ("错在第几步、错的是什么", "defect_ref", "defect_step")),
    ("difficulty",
     ("`difficulty`", "不指任何引理也可以"),
     ("缺哪条引理 / 哪一步的界对不上 / 哪条假设用不上", "salvaged")),
    ("counterexample",
     ("`counterexample`", "`experiment_id`"),
     ('result="refutes"', "带非空反例", "experiment_id")),
    ("space_too_large",
     ("`space_too_large`", "`space`"),
     ("枚举参数与规模", "合理成本内做不到")),
)

#: 手册那一节的标题（指针要落到它上面；剪掉它 = 反真空 g）。
MANUAL_HEADING = "### 换号时把理由给清：四档"

#: 三个受控码（审计 V6：四档名字与拒信码在一次渲染里仍各有 ≥1 处命中）。
ABANDON_CODES: tuple[str, ...] = (
    "abandon_reason_missing",
    "abandon_difficulty_not_genuine",
    "abandon_salvaged_not_reviewable",
)


# ====================================================================== 小工具
def flat(text: str) -> int:
    """字数口径（与审计一致）：去掉全部空白后的字符数。"""
    return len(re.sub(r"\s+", "", str(text or "")))


def _items(role: str) -> list[str]:
    """该角色的政策条目（真身：`ROLE_BRIEFS`，不经渲染）。"""
    return [str(x) for x in AP.ROLE_BRIEFS[role].policy]


def _assembled(role: str, registry: object):
    return AP.role_prompt_registry(role, registry=registry).assemble(Scope(role=role))


def _sections(role: str, registry: object) -> dict[str, str]:
    """逐段渲染后的正文（同一段只留第一份；Lean 关档的整行替换与产品同一道）。"""
    asm = _assembled(role, registry)
    out: dict[str, str] = {}
    for section in asm.sections:
        if section.name in out:
            continue
        out[section.name] = AP._apply_no_lean_variant(section.render(asm.scope))
    return out


def _policy_text(role: str, registry: object) -> str:
    return _sections(role, registry)[ROLE_POLICY]


def _manual_section(text: str) -> str:
    """D 的手册里「换号时把理由给清：四档」那一节（找不到就是空串）。"""
    at = text.find(MANUAL_HEADING)
    if at < 0:
        return ""
    end = text.find("\n## ", at + 1)
    return text[at:end if end > 0 else len(text)]


def m3_problems(policy_text: str) -> list[str]:
    """a 的读法：这段政策文本离「成文阶段只一处 + 点名措辞在 + 指针落地」还差什么。"""
    out: list[str] = []
    got = policy_text.count("成文阶段")
    if got != 1:
        out.append(f"「成文阶段」出现 {got} 次（应恰好 1 次：两处讲同一条相位规则）")
    for label, needle in (
        ("点名措辞（题面没说不派 G）", M3_NO_G),
        ("每落实一条就写一稿（既有判据的针脚）", "每落实一条就写一稿"),
        ("两阶段的分工（既有判据的针脚）", "两阶段的分工"),
        ("成文阶段所有角色都可能有任务", "所有角色都可能有任务"),
        ("指针", "见「全部研究落定、可以写论文时」那一条"),
    ):
        if needle not in policy_text:
            out.append(f"读不到 {label}：{needle!r}")
    return out


def stop_items(policy_text: str) -> list[str]:
    """政策里含 `conductor.cancel` 的条目（M2 合并后应恰好一条）。"""
    return [ln for ln in policy_text.splitlines() if "conductor.cancel" in ln]


def cancel_teach_lines(sections: dict[str, str]) -> list[str]:
    """`conductor.cancel` 在正文里被教的那些行（工具面行不计）。

    口径：`TOOL_*` 是逐件声明、`FACULTIES*` 是那两行「可读 N 件 / 可改 N 件」的清单 ——
    它们都是工具面（`tests/_prompt_surface.py` 的 `_FACE_SECTION` 就是这么分的），
    数进去等于"只要这件工具在面上就算被教过"，M19 要防的正是那种假绿。
    所以这里只数政策 / 边界 / 交付物 / 手册之外的那几段（手册由 `SKILLS_INDEX` 单列）。
    """
    out: list[str] = []
    for name, body in sections.items():
        if name.startswith("TOOL_") or name in ("TOOLS", SKILLS_INDEX):
            continue
        if re.match(r"^FACULTIES(?:_\d+)?$", name):
            continue
        for line in body.splitlines():
            if "conductor.cancel" not in line:
                continue
            out.append(f"{name}: {line.strip()[:120]}")
    return out


def abandon_fill_problems(policy_text: str, skills_text: str) -> list[str]:
    """f1 的读法：填法的权威只在手册一处（政策里不许再有逐档填法，手册那一节必须在）。"""
    out: list[str] = []
    for label, needle in D_FILL_FINGERPRINTS:
        if needle in policy_text:
            out.append(f"政策里还留着逐档填法（{label}）：{needle!r}")
    if not _manual_section(skills_text):
        out.append(f"手册里找不到那一节 {MANUAL_HEADING!r} ⇒ 指针落不到地方")
    if skills_text.count(MANUAL_HEADING) != 1:
        out.append(f"手册那一节的标题出现 {skills_text.count(MANUAL_HEADING)} 次（应 1 次）")
    return out


def tier_problems(tier: str, policy_text: str, skills_text: str) -> list[str]:
    """某一档：政策里读得到接口、手册里读得到填法（空列表 = 这一档两侧都在）。"""
    row = next(r for r in TIERS if r[0] == tier)
    _name, pol, man = row
    manual = _manual_section(skills_text)
    out = [f"政策里读不到 {n!r}" for n in pol if n not in policy_text]
    out += [f"手册那一节里读不到 {n!r}" for n in man if n not in manual]
    return out


def cut_manual_section(text: str) -> str:
    """把手册那一节整段剪掉（反真空 g 的刀）。"""
    section = _manual_section(text)
    if not section:
        return text
    return text.replace(section, "")


@dataclasses.dataclass(frozen=True)
class Render:
    """一次渲染的读数（M / D 两侧）。"""

    registry: object
    m_sections: dict[str, str]
    d_sections: dict[str, str]
    m_prompt: str
    d_prompt: str

    @property
    def m_policy(self) -> str:
        return self.m_sections[ROLE_POLICY]

    @property
    def d_policy(self) -> str:
        return self.d_sections[ROLE_POLICY]

    @property
    def d_skills(self) -> str:
        return self.d_sections[SKILLS_INDEX]


@pytest.fixture(scope="module")
def render() -> Render:
    """真装配一张注册表（带工作区，工具面与生产同一套），渲染 M 与 D。"""
    ws = Path(tempfile.mkdtemp(prefix="fixmrest_"))
    store = Store(ws)
    store.init()
    conductor = Conductor(store, policy=None, backend=None)
    registry = build_registry(store=store, conductor=conductor, workspace_root=ws).registry
    return Render(
        registry=registry,
        m_sections=_sections("M", registry),
        d_sections=_sections("D", registry),
        m_prompt=AP.system_prompt("M", registry=registry),
        d_prompt=AP.system_prompt("D", registry=registry),
    )


# ====================================================================== a / b
def test_a_the_paper_phase_is_written_once(render: Render) -> None:
    """a：M 的政策里「成文阶段」只出现一处，点名措辞与指针都在。"""
    problems = m3_problems(render.m_policy)
    assert problems == [], "M3 没并干净：\n  - " + "\n  - ".join(problems)
    # 指针必须落在同一段里真实存在的那一条上（不是指着一段不存在的话）：
    authority = [ln for ln in render.m_policy.splitlines() if "进入成文阶段" in ln]
    assert len(authority) == 1, f"带「进入成文阶段」的条目有 {len(authority)} 条（应 1 条）"
    assert "全部研究落定、可以写论文时" in authority[0], authority[0][:120]


def test_b_deleting_the_no_g_sentence_turns_a_red(render: Render) -> None:
    """b 反真空：把「题面没说 … 不要派 G」那句删掉 ⇒ a 的读法必须红。"""
    assert m3_problems(render.m_policy) == [], "夹具有问题：基线就红 ⇒ 反真空没有意义"
    doctored = render.m_policy.replace(M3_NO_G, "")
    assert doctored != render.m_policy, "政策里根本没有那句 ⇒ 这一刀打空了"
    assert m3_problems(doctored), (
        "删掉「题面没说整理成论文就不派 G」之后 a 仍然绿 ⇒ a 量的不是这句话\n"
        f"（删后的政策里还剩 {doctored.count('成文阶段')} 处「成文阶段」）")


# ====================================================================== c / d / e
def test_c_the_three_stop_entries_live_in_one_item(render: Render) -> None:
    """c：三个叫停入口的名字在同一段里（正控），且讲叫停的条目只剩一条。"""
    group = [ln for ln in render.m_policy.splitlines()
             if ("用户表达出停意" in ln or "叫停有三个入口" in ln)]
    assert len(group) == 1, (
        f"讲叫停的条目有 {len(group)} 条（应恰好 1 条 —— 旧 L34 与旧 L45 讲的是同一件事）：\n"
        + "\n".join(x[:160] for x in group))
    hits = stop_items(render.m_policy)
    assert len(hits) == 1, (
        f"含 `conductor.cancel` 的条目有 {len(hits)} 条（应恰好 1 条 —— 三个入口要同段）：\n"
        + "\n".join(x[:160] for x in hits))
    item = hits[0]
    missing = [name for name in STOP_NAMES if name not in item]
    assert not missing, f"同一条里读不到这几个名字：{missing}"
    assert "force=true" in item, "同一条里没有 `force=true`（force 的边界就读不到了）"
    assert "它内部依次做掉" in item, "同一条里没写 stop 的内部步骤（既有判据钉着这一串）"
    assert "开关 → 广播" in item, "同一条里没写 `开关 → 广播`（既有判据钉着这一串）"
    # 叫停那一条里不许再留「就是上面那一条」这种指路（旧 L45 靠它指着旧 L34；
    # 两条并成一条之后，那句话指向的"上面"就是它自己）。
    assert "就是上面那一条" not in item, "叫停那一条里还留着指向自己的指路语"


def test_d_the_cancel_teaching_is_still_there(render: Render) -> None:
    """d：M19 现算 —— `conductor.cancel` 在正文（政策/手册/边界）里仍被教 ≥1 次。"""
    lines = cancel_teach_lines(render.m_sections)
    assert lines, "M 的正文里一次都没教 conductor.cancel（它成了只在工具清单里出现的无教件）"
    policies = [ln for ln in lines if ln.startswith(ROLE_POLICY + ":")]
    assert policies, f"教它的地方不在政策里：{lines}"


def test_e_deleting_the_cancel_half_sentence_turns_d_red(render: Render) -> None:
    """e 反真空：把 ③（cancel 那半句）删掉 ⇒ d 的读法必须红。"""
    assert cancel_teach_lines(render.m_sections), "夹具有问题：基线就没有教它"
    item = stop_items(render.m_policy)[0]
    at = item.find("③ `conductor.cancel`")
    assert at > 0, f"那一条里找不到 ③ 的起点：{item[:160]}"
    doctored_item = item[:at] + "③（这一档被删掉了）"
    doctored = dict(render.m_sections)
    doctored[ROLE_POLICY] = render.m_policy.replace(item, doctored_item)
    assert not cancel_teach_lines(doctored), (
        "删掉 ③ 之后 `conductor.cancel` 仍被教 ⇒ d 的绿不是 ③ 给的（别处还有一份教）")


# ====================================================================== f / g
def test_f_the_abandon_fill_rules_have_one_authority(render: Render) -> None:
    """f1：逐档填法只在手册那一节（政策里没有），那一节在手册里恰好一处。"""
    problems = abandon_fill_problems(render.d_policy, render.d_skills)
    assert problems == [], "D6 没并干净：\n  - " + "\n  - ".join(problems)


@pytest.mark.parametrize("tier", [row[0] for row in TIERS])
def test_f_each_tier_is_still_readable(render: Render, tier: str) -> None:
    """f2–f5：四档逐档打钩（政策给接口、手册给填法）。"""
    problems = tier_problems(tier, render.d_policy, render.d_skills)
    assert problems == [], f"{tier} 这一档读不全：\n  - " + "\n  - ".join(problems)


@pytest.mark.parametrize("code", ABANDON_CODES)
def test_f_each_refusal_code_is_still_on_the_model_face(render: Render, code: str) -> None:
    """f6：三个受控码各仍能在 D 的渲染面里命中（审计 V6 的正控）。"""
    hit = code in render.d_prompt
    assert hit, f"`{code}` 在 D 的渲染面里读不到了 ⇒ 模型不知道这一档会被拒"


def test_g_cutting_the_handbook_section_turns_f_red(render: Render) -> None:
    """g 反真空：把手册那一节整段剪掉 ⇒ 四档的「填法」当场读不到。"""
    assert not abandon_fill_problems(render.d_policy, render.d_skills), "夹具有问题：基线就红"
    doctored = cut_manual_section(render.d_skills)
    assert doctored != render.d_skills, "手册里没有那一节 ⇒ 这一刀打空了"
    assert abandon_fill_problems(render.d_policy, doctored), (
        "剪掉权威那一节之后 f1 仍然绿 ⇒ f1 量的不是它")
    for row in TIERS:
        assert tier_problems(row[0], render.d_policy, doctored), (
            f"剪掉权威那一节之后 {row[0]} 这一档仍然「读得全」 ⇒ 那一档的填法不在手册里")


# ====================================================================== h
def test_h_the_word_counts_dropped(render: Render) -> None:
    """h：M 与 D 各自的总字数相对改前下降（政策段与整份提示词两档都量）。"""
    stop = stop_items(render.m_policy)
    assert len(stop) == 1, f"含 `conductor.cancel` 的条目有 {len(stop)} 条"
    d_item = [ln for ln in render.d_policy.splitlines() if "命题不能悬着" in ln]
    assert len(d_item) == 1, f"D 的「命题不能悬着」条目有 {len(d_item)} 条"
    readings = {
        "M_policy": flat(render.m_policy),
        "M_prompt": len(render.m_prompt),
        "D_policy": flat(render.d_policy),
        "D_prompt": len(render.d_prompt),
        "M_stop_group": flat(stop[0]),
        "D_abandon_item": flat(d_item[0]),
    }
    # 反真空：读数不能是空的（否则"下降"在空集上成立）
    assert readings["M_policy"] > 20_000 and readings["D_policy"] > 10_000, readings
    assert readings["D_abandon_item"] > 0 and readings["M_stop_group"] > 0, readings
    over = [f"{key}: {readings[key]} > 上限 {_LIMIT[key]}" for key in readings
            if readings[key] > _LIMIT[key]]
    assert not over, "字数没降下来：\n  - " + "\\n  - ".join(over)
    # 「下降」本身再判一次（上限里带缓冲，这一条不带）。整份提示词按当前 Lean 档
    # 取改前值：政策段两档同值，提示词两档差 M +1_082 / D +65（见 `_BEFORE` 的注释）。
    lean = bool(SET.lean_enabled())
    before = dict(_BEFORE)
    before["M_prompt"] = _BEFORE["M_prompt_on"] if lean else _BEFORE["M_prompt_off"]
    before["D_prompt"] = _BEFORE["D_prompt_on"] if lean else _BEFORE["D_prompt_off"]
    bigger = [f"{key}: 改后 {readings[key]} / 改前 {before[key]}（lean={'开' if lean else '关'}）"
              for key in ("M_policy", "M_prompt", "D_policy", "D_prompt")
              if readings[key] >= before[key]]
    bigger += [f"{key}: 改后 {readings[key]} / 改前 {_BEFORE[key]}"
               for key in ("M_stop_group", "D_abandon_item")
               if readings[key] >= _BEFORE[key]]
    assert not bigger, "这几项没有下降：\n  - " + "\\n  - ".join(bigger)
