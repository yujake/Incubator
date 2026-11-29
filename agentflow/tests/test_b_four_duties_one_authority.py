# -*- coding: utf-8 -*-
"""B 的四条义务：每条只剩一条权威表述（二阶段 / 签—收录 / E 两族 / 档位）。

## 这一组守什么（审计 `temp/audit-bef/REPORT.md` §1.2 的 TB-1 / TB-2+TB-3 / TB-4 / TB-5）

改前这四条义务在 B 的 boundary / policy / skills 三处各写 2–5 遍（审计逐字列了清单：
8 处 / 10 处 / 2 处 / 7 处），保守可省 3,000–4,500 字。2026-11-28 DEDUP4 把它们各并成
一条权威表述，留在 B 的 policy（system prompt 的稳定前缀）里；boundary / skills /
stance 只留一句指针 `见 policy 的「…」那一条`。

| # | 判据 | 反真空 / 负控 |
|---|---|---|
| a | 四组各自的权威表述只出现一处（现算：整份渲染面里 marker 计数 == 1，且在 ROLE_POLICY） | 把 marker 复制一行 ⇒ a 红 |
| b | boundary / skills 里没有第二遍义务叙述，只有指针 | 把旧句塞回 boundary ⇒ b 的红 |
| c | 四组原文的每一条规则仍读得到（对照表逐条打钩） | 删掉任一条 ⇒ c 红 |
| d | 把某一条权威表述整段删掉 ⇒ 对应「仍可读」判据红（e 的反真空） | —— |
| e | 每条指针都能落到同一份渲染面里的目标段 | 塞一条指向不存在标题的指针 ⇒ e 红 |
| f | B 的提示词总字数从开工基线 78,831 至少降 2,500 字（现算） | 把删掉的段加回去 ⇒ 超上限 |
| g | 只出现一次的规则没有被合并吞掉（`b-register@` / 收工门按签拦 / 无签 F 稿退回） | —— |
| h | 十份声明层的共享段副本仍逐字相同（本笔没动共享段；共享段里也没有这四条） | 只改一份副本 ⇒ 红 |

## 口径

- 零模型调用；Lean 档显式钉成「关」（R9：进 → 断 → 出），退出时还原成本套件进入时那一档（「开」）。
- 渲染走生产同一条路：`AP.system_prompt`；段文本再过 `AP._apply_no_lean_variant`。
- 不碰版本五件套：只读渲染文本与声明层，不写 `PROMPT_VERSION` / digest / golden。
"""
from __future__ import annotations

import os
import pathlib
import re

import pytest

from agentflow import agent_prompts as AP
from agentflow import shared_policy as SP
from agentflow import settings as SET
from agentflow.store import Store
from agentflow.tools import build_registry

#: 本路开工时（2026-11-28 17:2x）现算的 B 提示词总字数（`temp/fixbdedup/groups_before.txt`）。
BASELINE_CHARS = 78_831
#: 判据 f 要求的降幅。
MIN_SHRINK = 2_500

#: 四组：组名 → 权威表述标题 / marker（只该出现在权威条里）/
#: 只在 boundary+skills 里不许再出现的旧叙述锚点。
AUTHORITIES: dict[str, dict[str, object]] = {
    "二阶段": {
        "title": "二阶段（逐个优化）",
        "marker": "二阶段（逐个优化）：本岗主职，自驱、不必等 M 派",
        "old_dups": (
            "登记完一批 ⇒ 同一拍紧接着做这一批的第二阶段",
            "第二阶段（逐个优化）的三步",
            "机械录入（第一阶段）是快录",
            "一批录完的回执要点名第二阶段的欠账",
            "洗稿走完整链",
            "二阶段：登记完一批，逐个洗稿",
            "登记完一批之后紧接着做第二阶段",
            "第二阶段洗的是证明正文",
            "第二阶段（逐个优化）是你的主职",
        ),
    },
    "签—收录": {
        "title": "签—收录",
        "marker": "签—收录：改写之后先拿签，再入库",
        "old_dups": (
            "入库的是文献侧引入的定理/证明",
            "收录定理与证明时要改写成你能读懂的自然语言",
            "改后的正文先落成一份手稿",
            "已拿签的稿只读",
            "概念的良定义证明也走这条链",
        ),
    },
    "E 两族": {
        "title": "E 的手稿两族",
        "marker": "E 的手稿两族：`e-proof` 是签载体、`e-num` 不是",
        "old_dups": (
            "E 的手稿分两族",
            "绿色通道的边界",
            "交的是 E 的普通数值手稿",
        ),
    },
    "档位": {
        "title": "非平凡性档位",
        "marker": "非平凡性档位 T0–T4：这一条落在哪一档由你的秘书判",
        "old_dups": (
            "收录要有审美，也要判档位",
            "判档位的素材是「这份证明花了多大力气」，五项读数",
            "提交命题入库时要写清判档位要用的素材",
        ),
    },
}

#: 四组原文的规则清单（审计 §1.2 的"合并改写建议"里逐条点过的那些）。
#: 键是组名；值是 `(规则号, 渲染面里必须读到的短语)`。
RULES: dict[str, tuple[tuple[str, str], ...]] = {
    "二阶段": (
        ("1", "第一阶段是机械录入（快录）"),
        ("2", "自己分析引文落稿"),
        ("3", "洗的是**证明正文**（不是命题措辞）"),
        ("4", "表述精炼 / 统一术语 / 与相邻命题去重"),
        ("5", "`stage_two.unwashed`"),
        ("6", "`own.open_polish_copy`"),
        ("7", "「本委托只做快录」不是停下理由"),
        ("8", "不要攒到最后"),
        ("9", "`statements_unoptimized`"),
        ("10", "`not_recorded`"),
        ("11", "洗过的必然有 V 签"),
        ("12", "`optimized_blocked=no_sign`"),
        ("13", "洗稿 → 重拿 V 签 → 精准替换"),
        ("14", "`stage_two.opened`"),
        ("15", "完整句、步骤间有衔接词"),
        ("16", "conflict=\"overwrite\""),
        ("17", "`proof_history`"),
        ("18", "washed_count"),
        ("19", "「这一批看过了」不算处置"),
        ("20", "「这一批录完了」不等于这一批的活完了"),
    ),
    "签—收录": (
        ("1", "签—收录：改写之后先拿签，再入库"),
        ("2", "原签不算数"),
        ("3", "对不上"),
        ("4", "只指第二遍改写"),
        ("5", "例外：引用侧第一遍摘录可以先落"),
        ("6", "`quote_carrier=first`"),
        ("7", "`cited_placeholder`"),
        ("8", "不欠真签"),
        ("9", "`own.land_manuscript`"),
        ("10", "`## 命题` / `## 证明` / `## 依赖`"),
        ("11", "已拿签的源稿只读"),
        ("12", "`V.verify_proof`"),
        ("13", "在册也给稿"),
        ("14", "签块由收方秘书"),
        ("15", "`cells=[\"proof_text\"]`"),
        ("16", "第 3 位翻真"),
        ("17", "`sha_mismatch`"),
        ("18", "不许「先换了再补签」"),
        ("19", "`pre_theorem`"),
        ("20", "F 产的证明天生带 V 签字"),
        ("21", "原样入库时认这份签"),
        ("22", "改写是正确动作"),
        ("23", "请重新拿 V 签"),
        ("24", "概念的良定义证明也走这条链"),
        ("25", "`not_applicable`"),
        ("26", "`b-register@<命题号>@<被签正文的 sha>`"),
        ("27", "`expects=work`"),
        ("28", "`#p2` 不借 `#p1` 的光"),
        ("29", "收工门按签拦"),
        ("30", "`via=ingested_to_ledger`"),
        ("31", "收到没有 V 签的 F 证明"),
        ("32", "不润色、整笔退回"),
    ),
    "E 两族": (
        ("1", "`e-proof` 是签载体、`e-num` 不是"),
        ("2", "`manuscripts/E/e-proof-<实验号>.md`"),
        ("3", "`## 证明` 那一节的穷举论证"),
        ("4", "`code_path`"),
        ("5", "`observations[\"design\"]`"),
        ("6", "`proof_needs_third_party_signature`"),
        ("7", "`work/E/e-num-<实验号>.md`"),
        ("8", "只从 `## 命题` 取命题"),
        ("9", "`statement_full` 会被它覆盖"),
        ("10", "`## 数值结果` 与别的节一个字都不录"),
        ("11", "`evidence_kind` 落 `cross_check`"),
        ("12", "`strong_conjecture`"),
        ("13", "不过 V（绿色通道）"),
        ("14", "不收 `doc_id` / `line_range`"),
        ("15", "`kind` 写 `conjecture`"),
        ("16", "绿色通道只认 E 的 `e-num-*`"),
        ("17", "`proposition_form_refused`"),
        ("18", "仍是 **family**"),
        ("19", "不是正文手稿、也不是签载体"),
        ("20", "读数进 `experiments` 表"),
        ("21", "D 提交「有数值实验支持的强猜想」走的就是它"),
        ("22", "手稿名是五档读数"),
    ),
    "档位": (
        ("1", "非平凡性档位 T0–T4"),
        ("2", "这不是拒绝，是分档"),
        ("3", "「未判」"),
        ("4", "没有第六种说法"),
        ("5", "这份证明花了多大力气"),
        ("6", "体量 / 步骤 / 引理 / 跨度 / 绕路"),
        ("7", "后面哪一步会用到它"),
        ("8", "不作判据"),
        ("9", "入库前你的秘书会替你把这一关"),
        ("10", "`tier=T0`"),
        ("11", "`downgraded=true`"),
        ("12", "`nontriviality` 台账"),
        ("13", "`unjudged`"),
        ("14", "没有档位"),
        ("15", "哪一项力气读数缺"),
        ("16", "判到高档（T3 / T4）时"),
        ("17", "这条要造哪几层梯子"),
        ("18", "缺哪一层"),
        ("19", "篇幅不是档位"),
        ("20", "能独立签的新命题"),
        ("21", "注水"),
        ("22", "审美的对象是档位，不是引文对不对"),
        ("23", "同一个命题 + 同一份证明原样再交"),
        ("24", "不改任何读数或判据的强度"),
        ("25", "天才般的洞察力"),
        ("26", "有一定价值的非平凡结论"),
        ("27", "基础定理或初步结论"),
        ("28", "写得长不等于难"),
        ("29", "参考读数"),
        ("30", "text_truncated"),
    ),
}

#: 「看着重复其实不重复」的三条（只出现一次、不许被合并吞掉）。
UNIQUE_RULES: tuple[tuple[str, str], ...] = (
    ("b-register 义务项", "`b-register@<命题号>@<被签正文的 sha>` 的「必须收录」义务项"),
    ("收工门按签拦", "收工门按签拦"),
    ("无签 F 稿整笔退回", "收到没有 V 签的 F 证明 ⇒ 不润色、整笔退回"),
)


def _norm(text: str) -> str:
    return " ".join(str(text).split())


# ---------------------------------------------------------------- 渲染夹具

@pytest.fixture()
def rendered(monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path):
    """`(full, sections)`：生产同一条路的 B 渲染面（Lean 关），退出时还原成进入那一档。"""
    entered = os.environ.get(SET.ENV_LEAN_ENABLED, "1")
    monkeypatch.setenv(SET.ENV_LEAN_ENABLED, "0")
    AP.reset_toolchain_readings()
    # 断：钉完立刻确认真的生效（否则测的是"套件基线恰好是关档"）。
    assert AP._lean_switch()[0] is False, "R9：Lean 档没钉住"
    ws = tmp_path / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    st = Store(ws)
    st.init()
    reg = build_registry(store=st, workspace_root=ws,
                         roles=("A", "B", "C", "D", "E", "F", "G", "H", "L", "M", "V"),
                         strict=True).registry
    asm = AP.role_prompt_registry("B", registry=reg,
                                  workspace_root=str(ws)).assemble(AP.Scope(role="B"))
    sections = {sec.name: AP._apply_no_lean_variant(sec.render(asm.scope))
                for sec in asm.sections}
    full = AP.system_prompt("B", registry=reg, workspace_root=str(ws))
    assert full, "B 的渲染面是空的 ⇒ 这一组判据没有落脚点"
    try:
        yield full, sections, reg
    finally:
        # 出：还原成进来那一档（不是无条件写 1）。
        monkeypatch.setenv(SET.ENV_LEAN_ENABLED, entered)
        AP.reset_toolchain_readings()


# ---------------------------------------------------------------- 纯函数（正控与反真空共用）

def _authority_problems(policy: str, boundary: str, skills: str,
                        full: str) -> list[str]:
    """a / b 的判据本体：每组一条权威表述，且 boundary / skills 只剩指针。"""
    out: list[str] = []
    for group, spec in AUTHORITIES.items():
        marker = str(spec["marker"])
        title = str(spec["title"])
        count = full.count(marker)
        if count != 1:
            out.append(f"{group}：权威表述 marker 在渲染面出现 {count} 次（应当 1 次）")
        if marker not in policy:
            out.append(f"{group}：权威表述不在 ROLE_POLICY 里")
        for where, text in (("ROLE_BOUNDARY", boundary), ("SKILLS_INDEX", skills)):
            if marker in text:
                out.append(f"{group}：{where} 里又写了一遍权威表述")
            for old in spec["old_dups"]:
                if str(old) in text:
                    out.append(f"{group}：{where} 还留着旧叙述「{old}」")
        if f"见 policy 的「{title}」那一条" not in (boundary + skills):
            out.append(f"{group}：boundary / skills 里没有落到「{title}」的指针")
    return out


def _rule_gaps(full: str, group: str | None = None) -> list[str]:
    """c 的判据本体：四组原文的规则在渲染面里缺了哪几条。"""
    text = _norm(full)
    groups = [group] if group else list(RULES)
    out: list[str] = []
    for name in groups:
        for rule_no, needle in RULES[name]:
            if _norm(needle) not in text:
                out.append(f"{name}#{rule_no}：读不到「{needle}」")
    return out


def _pointer_problems(policy: str, elsewhere: str) -> list[str]:
    """e 的判据本体：每条 `见 policy 的「…」那一条` 都要落到 policy 里真有的段。"""
    out: list[str] = []
    targets = re.findall(r"见 policy 的「([^」]+)」那一条", str(elsewhere))
    if not targets:
        out.append("boundary / skills 里一条指针都没抽到 ⇒ 扫描面坏了")
    for target in targets:
        if target not in policy:
            out.append(f"指针指向「{target}」，而 ROLE_POLICY 里没有这个目标段")
    return out


def _drop_lines_with(text: str, needle: str) -> str:
    kept = [line for line in str(text).splitlines() if needle not in line]
    return "\n".join(kept)


# ---------------------------------------------------------------- a / b：一条权威表述

def test_a_one_authority_per_duty(rendered) -> None:
    """a：四组各自只有一条权威表述，且住在 ROLE_POLICY。"""
    full, sections, _reg = rendered
    got = _authority_problems(sections["ROLE_POLICY"], sections["ROLE_BOUNDARY"],
                              sections["SKILLS_INDEX"], full)
    assert got == [], "\n".join(got)


def test_b_duplicating_an_authority_is_caught(rendered) -> None:
    """a 的反真空：把权威表述复制一行 ⇒ 同一个判据必须报「出现 2 次」。"""
    full, sections, _reg = rendered
    marker = str(AUTHORITIES["档位"]["marker"])
    line = next(ln for ln in full.splitlines() if marker in ln)
    twice = full.replace(line, line + "\n" + line, 1)
    got = _authority_problems(sections["ROLE_POLICY"], sections["ROLE_BOUNDARY"],
                              sections["SKILLS_INDEX"] + "\n" + line,
                              twice)
    assert any("出现 2 次" in p for p in got), got
    assert any("档位" in p for p in got), got


def test_c_old_duplicate_sentences_do_not_come_back(rendered) -> None:
    """b 的反真空：把一条旧叙述塞回 boundary ⇒ 同一个判据必须报。"""
    full, sections, _reg = rendered
    old = str(AUTHORITIES["二阶段"]["old_dups"][0])
    poisoned = sections["ROLE_BOUNDARY"] + "\n" + old
    got = _authority_problems(sections["ROLE_POLICY"], poisoned,
                              sections["SKILLS_INDEX"], full)
    assert any("还留着旧叙述" in p for p in got), got


# ---------------------------------------------------------------- c / d：规则一条不丢

def test_d_every_original_rule_is_still_readable(rendered) -> None:
    """c：四组原文的每一条规则都还能在渲染面里读到（对照表逐条打钩）。"""
    full, _sections, _reg = rendered
    assert _rule_gaps(full) == [], "\n".join(_rule_gaps(full))


def test_e_deleting_an_authority_turns_its_rules_red(rendered) -> None:
    """d（反真空）：把某一条权威表述整段删掉 ⇒ 对应「仍可读」判据必须红。"""
    full, _sections, _reg = rendered
    for group in AUTHORITIES:
        marker = str(AUTHORITIES[group]["marker"])
        stripped = _drop_lines_with(full, marker)
        assert stripped != full, f"夹具没摘到 {group} 的权威条"
        gaps = _rule_gaps(stripped)
        assert gaps, f"删掉 {group} 的权威条之后「规则仍可读」仍绿 ⇒ 它没钉住那条权威表述"
        assert any(g.startswith(group) for g in gaps), gaps


def test_f_deleting_one_rule_phrase_turns_it_red(rendered) -> None:
    """c 的反真空：从渲染面里删掉一条规则短语 ⇒ 同一个读法必须点名它。"""
    full, _sections, _reg = rendered
    needle = "`optimized_blocked=no_sign`"
    broken = full.replace(needle, "")
    assert broken != full, "夹具没摘到那条规则短语"
    gaps = _rule_gaps(broken)
    assert any(needle in g for g in gaps), gaps


# ---------------------------------------------------------------- e：指针可落地

def test_g_every_pointer_lands_in_the_policy(rendered) -> None:
    """e：boundary / skills / stance 里每条指针都落到 ROLE_POLICY 的真段。"""
    _full, sections, _reg = rendered
    elsewhere = "\n".join(sections[n] for n in ("ROLE_BOUNDARY", "SKILLS_INDEX", "STANCE"))
    got = _pointer_problems(sections["ROLE_POLICY"], elsewhere)
    assert got == [], "\n".join(got)


def test_h_a_pointer_to_a_missing_section_is_caught(rendered) -> None:
    """e 的反真空：塞一条指向不存在标题的指针 ⇒ 同一个判据必须报。"""
    _full, sections, _reg = rendered
    fake = "见 policy 的「不存在的段」那一条"
    got = _pointer_problems(sections["ROLE_POLICY"], fake)
    assert any("不存在的段" in p for p in got), got


# ---------------------------------------------------------------- f：字数

def test_i_prompt_shrank_by_at_least_2500_chars(rendered) -> None:
    """f：B 的提示词总字数从开工基线至少降 2,500 字（现算，不是手抄）。"""
    full, _sections, _reg = rendered
    shrunk = BASELINE_CHARS - len(full)
    assert shrunk >= MIN_SHRINK, (
        f"B 的提示词只降了 {shrunk} 字（{BASELINE_CHARS} → {len(full)}），"
        f"不够 {MIN_SHRINK} 字")


# ---------------------------------------------------------------- g：只出现一次的规则

def test_j_rules_that_only_appeared_once_are_not_swallowed(rendered) -> None:
    """g：只出现一次的规则仍读得到（它们不是重复，不许被合并吞掉）。"""
    full, _sections, _reg = rendered
    text = _norm(full)
    missing = [f"{name}：{needle}" for name, needle in UNIQUE_RULES
               if _norm(needle) not in text]
    assert missing == [], "这些只在原文出现过一次的规则被合并吞掉了：\n" + "\n".join(missing)


# ---------------------------------------------------------------- h：共享段

def test_k_shared_policy_copies_are_still_verbatim(rendered) -> None:
    """h：十份声明层的共享段副本仍逐字相同，且本批四条不在共享段里。"""
    _full, sections, _reg = rendered
    problems: list[str] = []
    for _key, _title, prefix in SP.SHARED_ENTRIES:
        copies = SP.copies(prefix)
        assert len(copies) >= 6, f"{prefix!r} 的副本只剩 {len(copies)} 份"
        canonical = SP.text_of(prefix)
        for role, text in copies:
            if text != canonical:
                problems.append(f"{role} 的共享段副本与规范份不一致：{prefix!r}")
    assert problems == [], "\n".join(problems)
    shared_text = sections.get("SHARED_POLICY", "")
    for group, spec in AUTHORITIES.items():
        assert str(spec["title"]) not in shared_text, (
            f"{group} 的权威表述跑进了共用段 —— 共用段是十份声明层的同一份文本，"
            "不许在这里加角色专属义务")
