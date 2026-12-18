# -*- coding: utf-8 -*-
"""判据（2026-12-18，L3 排版/展示）：G 的排版规范 + H 的文本美观度维度只在提示词里。

## 这一份钉什么

业主点名的四类排版问题（转写不是照抄 / 过长小节分段 / 重要长公式整行展示 / PDF 越界）
与 H 的「文本美观度」维度，是给 G/H 读的规范，不是机械门：

- a：G 的渲染面与 G 手册都有「排版与展示」六锚点（`转写不是照抄` / `每个独立步骤另起一段` /
  `空行分段` / `整行展示` / `越出版心` / `不设字数/句数阈值`），并保留 D-47 的 6 个针脚
  （`长路径` / `可断行` / `\\path{` / `\\allowbreak` / `整串` / `20pt`）—— 旧 D-47 那一节被
  整节替换，针脚一个都不能丢；
- b：H 的渲染面与 H 手册都有「文本美观度」六锚点（`文本美观度` / `由你读完自行分析` /
  `不设字数/行数/句数阈值` / `不做机械扫描` / `不用禁用词表` / `不新增门号`）与四条小标题
  （`过长模块能否分段` / `重要长公式` / `独立证明步骤` / `PDF 越界`）；
- c：反真空 —— 逐条从渲染文本里删掉（替换成占位符）每个锚点 ⇒ 同一个 `_missing` 必报它；
- d：H 的「文本美观度」那一节里没有数字阈值（`不得超过/不超过/至多/至少 + 数字 + 字/句/行/段/词`）、
  没有 `banned_words`；`GATES` 仍是 15 个、`FINDING_KINDS` 一个没增（不新增门/词表）；
  反真空：往副本塞一句“不得超过 80 字” / 把 `GATES` 数成 16 / `FINDING_KINDS` 多一个 ⇒ 同一检查必红。

## 为什么这样判

- 只测“提示词里有没有教到”，不测“段落 > N 字就是错/行内公式 > M 字就是错” —— 业主明确要
  H 读完自行判断、不做机械判据、不用禁用词表、不新增门；
- 手册来自 `agent_skills.index_block(role)`（渲染面同一份），提示词来自
  `agent_prompts.system_prompt(role, registry=…)`（真渲染口径）。
"""
from __future__ import annotations

import pathlib
import re
import sys

import pytest

SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from agentflow import agent_prompts as AP       # noqa: E402
from agentflow import agent_skills as AS        # noqa: E402
from agentflow import gates as GATES_MOD        # noqa: E402
from agentflow import schema as S               # noqa: E402
from agentflow.tools import build_registry      # noqa: E402

ROLES = ("G", "H")

#: G 的「排版与展示」六锚点（L3 §4.2 第 1 条）。
G_ANCHORS = (
    "转写不是照抄",
    "每个独立步骤另起一段",
    "空行分段",
    "整行展示",
    "越出版心",
    "不设字数/句数阈值",
)

#: 旧 D-47 的 6 个针脚（`test_d47_long_paths_break_in_the_body.py` 钉着，替换那一节时不许丢）。
G_D47_ANCHORS = ("长路径", "可断行", "\\path{", "\\allowbreak", "整串", "20pt")

#: H 的「文本美观度」六锚点 + 四条小标题（L3 §4.2 第 2 条）。
H_ANCHORS = (
    "文本美观度",
    "由你读完自行分析",
    "不设字数/行数/句数阈值",
    "不做机械扫描",
    "不用禁用词表",
    "不新增门号",
)
H_SUBHEADS = ("过长模块能否分段", "重要长公式", "独立证明步骤", "PDF 越界")

#: H 新段里不许出现的数字阈值形态（只扫这一节，不扫 G 的 D-47 的 20pt 等既有读数）。
THRESHOLD_RE = re.compile(r"(不得超过|不超过|至多|至少)\s*\d+\s*(字|句|行|段|词)")

#: 今天的两张词表；本笔不许新增门 / 新增 finding kind（L3 §4.2 第 4 条）。
GATE_COUNT = 15
FINDING_KINDS = (
    "unsupported_claim", "dangling_dep", "overclaim", "missing_negation_kind",
    "scope_drift", "garbled", "inconsistent_number",
)


@pytest.fixture(scope="module")
def surfaces() -> dict[str, dict[str, str]]:
    """真渲染：`prompt[role]` = 整份 system prompt；`manual[role]` = 手册渲染面。"""
    reg = build_registry().registry
    return {
        "prompt": {role: AP.system_prompt(role, registry=reg) for role in ROLES},
        "manual": {role: AS.index_block(role) for role in ROLES},
    }


def _missing(text: str, anchors: tuple[str, ...]) -> list[str]:
    """缺的锚点（空列表 = 全在）。反真空用它：把锚点删掉 / 换掉 ⇒ 必须非空。"""
    return [anchor for anchor in anchors if anchor not in text]


def _layout_problems(text: str, *, gates_count: int = GATE_COUNT,
                     finding_kinds: tuple[str, ...] = FINDING_KINDS) -> list[str]:
    """L3 §4.2 第 4 条的禁形：数字阈值 / 禁用词表变量 / 新增门 / 新增 finding kind。"""
    out: list[str] = []
    hit = THRESHOLD_RE.search(text)
    if hit:
        out.append(f"文本美观度里出现数字阈值：{hit.group(0)!r}")
    if "banned_words" in text:
        out.append("文本美观度里出现 `banned_words`（禁用词表变量）")
    if int(gates_count) != GATE_COUNT:
        out.append(f"GATES 变成 {gates_count} 个（应保持 {GATE_COUNT}）")
    if tuple(finding_kinds) != FINDING_KINDS:
        out.append("FINDING_KINDS 变了（本笔不新增 finding kind）")
    return out


def _h_aesthetics_section(h_manual: str) -> str:
    """H 手册里的「文本美观度」那一节（从它的 `##` 起，到下一个 `###` 边界止）。"""
    start = h_manual.find("## 文本美观度")
    assert start >= 0, "H 手册里找不到「## 文本美观度」⇒ 判据没有落脚点"
    nxt = h_manual.find("\n### ", start + 1)
    return h_manual[start: nxt if nxt >= 0 else len(h_manual)]


# ============================================================ a：G
def test_a_g_layout_and_d47_anchors_are_on_both_prompt_and_manual(
    surfaces: dict[str, dict[str, str]],
) -> None:
    """a：G 的渲染面和 G 手册都含排版六锚点 + D-47 六针脚。"""
    for kind in ("prompt", "manual"):
        text = surfaces[kind]["G"]
        missing = _missing(text, G_ANCHORS + G_D47_ANCHORS)
        assert not missing, f"G 的 {kind} 缺锚点：{missing}"


# ============================================================ b：H
def test_b_h_aesthetics_anchors_and_subheads_are_on_both_prompt_and_manual(
    surfaces: dict[str, dict[str, str]],
) -> None:
    """b：H 的渲染面和 H 手册都含文本美观度六锚点 + 四条小标题。"""
    for kind in ("prompt", "manual"):
        text = surfaces[kind]["H"]
        missing = _missing(text, H_ANCHORS + H_SUBHEADS)
        assert not missing, f"H 的 {kind} 缺锚点：{missing}"


# ============================================================ c：反真空
@pytest.mark.parametrize("role,anchors", [
    ("G", G_ANCHORS),
    ("G", G_D47_ANCHORS),
    ("H", H_ANCHORS),
    ("H", H_SUBHEADS),
])
def test_c_removing_any_anchor_turns_the_detector_red(
    surfaces: dict[str, dict[str, str]],
    role: str, anchors: tuple[str, ...],
) -> None:
    """c：逐条删掉锚点（换成一个没有它的占位符）⇒ `_missing` 必须点出它。"""
    assert anchors, "锚点表是空的 ⇒ 判据在扫空集"
    for kind in ("prompt", "manual"):
        text = surfaces[kind][role]
        for anchor in anchors:
            assert anchor in text, f"装置前提不成立：{role} 的 {kind} 本来就没有 {anchor!r}"
            broken = text.replace(anchor, "〔删〕")
            missing = _missing(broken, anchors)
            assert anchor in missing, (
                f"从 {role} 的 {kind} 删掉 {anchor!r} 之后 `_missing` 没报它 ⇒ 反真空失效")


# ============================================================ d：不新增门/词表/数字阈值
def test_d_h_aesthetics_has_no_mechanical_threshold_no_vocab_no_new_gate(
    surfaces: dict[str, dict[str, str]],
) -> None:
    """d：H 新段里没有数字阈值 / 禁用词表变量；GATES=15、FINDING_KINDS 不变。"""
    section = _h_aesthetics_section(surfaces["manual"]["H"])
    assert "文本美观度" in section and "由你读完自行分析" in section, "取到的不是那一节"
    assert len(GATES_MOD.GATES) == GATE_COUNT, f"GATES 变成 {len(GATES_MOD.GATES)} 个"
    assert tuple(S.FINDING_KINDS) == FINDING_KINDS, f"FINDING_KINDS 变了：{S.FINDING_KINDS}"
    assert _layout_problems(section, gates_count=len(GATES_MOD.GATES),
                            finding_kinds=tuple(S.FINDING_KINDS)) == []

    # 反真空：塞一句“不得超过 80 字” / 多一个 gate / 多一个 finding kind / banned_words ⇒ 必须红。
    assert _layout_problems(section + "\n不得超过 80 字。"), "塞入数字阈值后没报 —— 禁形判据失效"
    assert _layout_problems(section + "\nbanned_words", gates_count=GATE_COUNT), "塞入 banned_words 后没报"
    assert _layout_problems(section, gates_count=GATE_COUNT + 1), "GATES 数变多后没报"
    assert _layout_problems(section, finding_kinds=FINDING_KINDS + ("text_layout",)), (
        "FINDING_KINDS 多出一个后没报")


def test_e_g_layout_is_not_a_new_gate_or_finding_kind(
    surfaces: dict[str, dict[str, str]],
) -> None:
    """e：G 的排版规范同样没有新增门/词表（与 H 同一套词表检查的显式断言）。"""
    assert len(GATES_MOD.GATES) == GATE_COUNT
    assert tuple(S.FINDING_KINDS) == FINDING_KINDS
    # G 那一节若被塞进数字阈值，这条禁形同一口径也抓得到（H 的检查函数是纯函数，副本可复用）。
    g_text = surfaces["manual"]["G"]
    assert _layout_problems(g_text) == [], "G 手册出现禁形：" + "；".join(_layout_problems(g_text))
