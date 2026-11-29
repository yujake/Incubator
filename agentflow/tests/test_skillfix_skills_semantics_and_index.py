# -*- coding: utf-8 -*-
"""判据（SKILLFIX，2026-11-21）：skills 侧四处语义错 + 删/合并之后的索引面。

## 这一份钉什么

`temp/pa5/REPORT.md` 是审计，`temp/pa5/apply_patch.py` 是落盘补丁；这一份把"补丁真的
落对了、而且落的是那件事"钉成机器判据。四格（a / b / c / d）与 SKILLFIX 交付的编号一致：

| 格 | 钉什么 | 反真空 |
|---|---|---|
| a | 四处语义错的改前句不在、改后句在（逐个锚点） | 把某一处改前句塞回正文/摘要，`fix_problems` 必须报出来 |
| b | 删/合并的两条不在任何角色的目录与索引里；索引行集合 == `skills_for(role)` | 索引行集合与目录集合分开算，任一侧多/少一行都报 |
| c | 删手册不删能力（`B.reprocess_once` / `H.judge_quote_semantics` 仍在动作表）；`M/唤醒` 的空 `actions` 不是漏绑 | 拿一个不存在的动作名去查，`find_action` 必须给 None |
| d | 反真空总控：四处改前句逐处塞回，四处都必须报 | 见 a 的反真空 |

## 为什么不做"读次数"判据

"哪条 skill 被真机读过"是外部读数（`projects/*/sessions`），不属于产品行为，也不可能
在 CI 里复算；它属于报告的证据（`temp/skillfix/reads_live.json` 与逐条处置表）。
这一份只钉"盘上的文案与索引面"，也就是能从源码复算的那一半。
"""
from __future__ import annotations

import pathlib
import re
import sys

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import conftest  # noqa: E402,F401  - 钉环境（Lean 开 / 设置文件 / 机器事实）

from agentflow import agent_prompts as AP  # noqa: E402
from agentflow import agent_skills as AS  # noqa: E402
from agentflow import capabilities as C  # noqa: E402
from agentflow import leanscope  # noqa: E402
from agentflow.tools import build_registry  # noqa: E402

#: 四处语义错：`(编号, 角色, slug, 改前逐字, 改后逐字, 读哪一格)`。
#:
#: 改前句取自 PA5 报告 P1-P4 的"改前（逐字）"；改后句是落盘后那一段的特征串。
#: 只取特征串而不是整段：整段会被下一次合理改写碰到，而"这一件事有没有被换掉"不会。
FIXES: tuple[tuple[str, str, str, str, str, str], ...] = (
    ("P1", "C", "结构-先定位再下钻",
     "C 的**产出登记口只有 `analysis.register_report` 一处**",
     "C 的**产出登记口有两处，落的是同一张表**",
     "body"),
    ("P2", "V", "自足-核的是那一行字面",
     "三轴的结论写进这一次复核的 `detail`",
     "三轴的结论写成这一次复核的 `findings`",
     "body"),
    ("P3", "D", "一轮-有界地串起消化到研究",
     "你的十五个动作没有一个建计划",
     "你的动作表里没有一个建计划",
     "body"),
    ("P4", "B", "审美-太平凡的不收",
     "判据是这份证明花的力气",
     "档位由你按五句语义定义判",
     "summary"),
)

#: 零读取那一批里"触发点改过"的三条：`(角色, slug, 改前特征, 改后特征)`。
#: 与 a 那四处分开：这三处不是"教错"，是"场景在、手册没进视线"。
TRIGGER_FIXES: tuple[tuple[str, str, str, str], ...] = (
    ("M", "唤醒-逐条审批而不是一键全醒",
     "板上有 `item_state=block` 的行（优雅停止停下来的活）、或者收工门点名",
     "每趟收工之前都读一遍"),
    ("B", "优化-登记完一批就逐个洗",
     "的回执里 `stage_two.unwashed` 非空的时候",
     "逐拍检查"),
    ("shared", "取数-编号一律从台账读",
     "准备调一个**需要编号**的动作",
     "或刚拿到一次调用被拒"),
)

#: 删（场景不存在）与合并（与 `V/复核` 重复）的两条。
DEFUNCT: tuple[tuple[str, str], ...] = (
    ("B", "重抽取-什么时候提、怎么给依据"),
    ("V", "假设轴-前提是否真被满足"),
)

#: 2026-11-22（skills 在系统内）：正文随提示词渲染，归属/名字写在每一节的三行头里。
_INDEX_ROW = re.compile(r"- 名字：`([^`]+)`（属于 `([^`]+)`）")


def _skill(role: str, slug: str) -> AS.Skill:
    """按角色 + slug 取一条 skill；取不到就让判据红（不是跳过）。"""
    for s in AS.skills_for(role):
        if s.slug == slug:
            return s
    raise AssertionError(f"取不到 skill {role}/{slug} —— 判据失去对象")


def _field(role: str, slug: str, kind: str) -> str:
    return str(getattr(_skill(role, slug), kind))


def fix_problems(fields: dict[tuple[str, str, str], str],
                 fixes: tuple[tuple[str, str, str, str, str, str], ...] = FIXES) -> list[str]:
    """逐处判"改前句不在、改后句在"；返回问题清单（空 = 四处都对）。

    `fields` 的键是 `(角色, slug, 格名)`，值是那一格的全文。做成入参而不是直接读模块，
    是为了让反真空能把一处改前句塞回一份副本、证明这条判据真的会红。
    """
    out: list[str] = []
    for pid, role, slug, before, after, kind in fixes:
        text = fields[(role, slug, kind)]
        if before in text:
            out.append(f"{pid} 改前句还在 {role}/{slug}.{kind}：{before!r}")
        if after not in text:
            out.append(f"{pid} 改后句不在 {role}/{slug}.{kind}：{after!r}")
    return out


def _fields() -> dict[tuple[str, str, str], str]:
    return {(role, slug, kind): _field(role, slug, kind)
            for _pid, role, slug, _b, _a, kind in FIXES}


def test_a_the_four_wrong_teachings_are_gone_and_replaced() -> None:
    """a：四处语义错的改前句不在、改后句在（逐处锚点）。"""
    problems = fix_problems(_fields())
    assert not problems, problems


@pytest.mark.parametrize("index", range(len(FIXES)))
def test_d_reverse_vacuum_each_before_sentence_turns_the_judge_red(index: int) -> None:
    """d：把某一处改前句塞回该格 => 同一条判据必须红，且红在那一处。

    反真空要的是"判据对改前句有牙"，不是"判据会红"：所以逐处做，并断言问题清单里
    点的就是那一处的编号。
    """
    pid, role, slug, before, after, kind = FIXES[index]
    fields = _fields()
    fields[(role, slug, kind)] = fields[(role, slug, kind)].replace(after, before)
    assert after not in fields[(role, slug, kind)], "夹具没塞进去：改后句还在"
    problems = fix_problems(fields)
    assert problems, f"把 {pid} 的改前句塞回去之后判据仍是绿的 —— 反真空失效"
    assert any(p.startswith(f"{pid} ") for p in problems), problems


def test_zero_read_trigger_fixes_are_on_disk() -> None:
    """三条"场景在、手册没进视线"的触发点已经改成了动作（改前特征不在、改后特征在）。"""
    problems: list[str] = []
    for role, slug, before, after in TRIGGER_FIXES:
        text = _field(role, slug, "when")
        if before in text:
            problems.append(f"{role}/{slug}: 改前 when 还在")
        if after not in text:
            problems.append(f"{role}/{slug}: 改后 when 不在")
    assert not problems, problems


@pytest.mark.parametrize("index", range(len(TRIGGER_FIXES)))
def test_zero_read_trigger_reverse_vacuum(index: int) -> None:
    """反真空：把某一条的改前 when 片段塞回副本 => 同一组检查必须报出来。"""
    role, slug, before, after = TRIGGER_FIXES[index]
    text = _field(role, slug, "when").replace(after, before)
    problems = []
    if before in text or after not in text:
        problems.append(f"{role}/{slug}: 改前 when 还在 / 改后 when 不在")
    assert problems, "把改前 when 片段塞回之后同一组检查仍是绿的 —— 反真空失效"


def _prompts() -> dict[str, str]:
    """渲染每个角色的前置提示词；Lean 关着时 L 按产品规则抛 RoleHidden，记成缺席。"""
    reg = build_registry().registry
    out: dict[str, str] = {}
    for role in ("M", "A", "B", "C", "D", "E", "F", "G", "H", "V", "L"):
        try:
            out[role] = AP.system_prompt(role, registry=reg)
        except leanscope.RoleHidden:
            continue
    return out


def test_b_defunct_books_are_absent_from_catalog_and_every_index() -> None:
    """b：删/合并的两条不在目录、也不在任何角色的索引里（索引不许指向已删条目）。"""
    live = {(owner, s.slug) for owner, ss in AS.CATALOG.items() for s in ss}
    for pair in DEFUNCT:
        assert pair not in live, f"{pair} 还在 CATALOG 里"
    prompts = _prompts()
    assert prompts, "一个角色提示词都没渲染出来 —— 判据在扫空集"
    problems = [f"{role} 的索引里还有 {slug}"
                for role, text in prompts.items()
                for _owner, slug in DEFUNCT if f"/{slug}.md" in text]
    assert not problems, problems


def test_b_index_rows_equal_skills_for_each_role() -> None:
    """b：技能段里的 (归属, slug) 集合 == 该角色读得到的 skills（多一条/少一条都报）。"""
    prompts = _prompts()
    assert len(prompts) >= 10, f"渲染出来的角色只有 {sorted(prompts)} —— 判据在扫空集"
    shared = set(AS.CATALOG.get(AS.SHARED, ()))
    problems: list[str] = []
    for role, text in prompts.items():
        got = {(owner, slug) for slug, owner in _INDEX_ROW.findall(text)}
        want = {(AS.SHARED if s in shared else role, s.slug) for s in AS.skills_for(role)}
        if got != want:
            problems.append(f"{role}: 索引多 {sorted(got - want)} / 少 {sorted(want - got)}")
    assert not problems, problems


def test_c_deleting_a_book_does_not_delete_the_capability() -> None:
    """c：删的是手册，不是能力与判据；合并的那三问已经进了 `V/复核`。"""
    for role, action in (("B", "reprocess_once"), ("B", "run_reprocess"),
                         ("H", "judge_quote_semantics")):
        assert C.find_action(role, action) is not None, (
            f"删 B/重抽取 时把 {role}.{action} 一起删掉了 —— 手册没了不等于能力没了")
    b_register = _field("B", "登记-三件式与证据三态", "body")
    assert "这一档至今一条请求都没有发生过，手册先不单列" in b_register, \
        "B/登记 里那条指路不见了：重抽取这一档彻底没有入口"
    v_review = _field("V", "复核-两态并指到那一步", "body")
    for anchor in ("①**条件被偷偷加强**", "②**量词顺序**", "③**退化/边界情形**",
                   "`inadmissible`"):
        assert anchor in v_review, f"V/复核 里缺少从 V/假设轴 并进来的那一问：{anchor}"


def test_c_wake_book_binds_the_tool_not_a_phantom_action() -> None:
    """c：`M/唤醒` 的空 `actions` 不是漏绑 —— M 这一岗没有动作，执行口是工具。

    读法（可复算）：`CAPABILITIES["M"]` 是空元组（M 只派活、不产出领域对象）；
    这一档真正要调的是 `conductor.wake_blocked`，它已经绑在 `tools` 里。
    给它硬塞一个动作会让 `validate()` 的"动作存在且够得到"那一闸红。
    """
    wake = _skill("M", "唤醒-逐条审批而不是一键全醒")
    assert tuple(C.CAPABILITIES["M"]) == (), "M 有了动作 —— 这条判据的前提变了，要重读"
    assert wake.actions == (), f"M/唤醒 绑了动作 {wake.actions} —— M 的动作表里没有这些"
    assert "conductor.wake_blocked" in wake.tools, "wake_blocked 没绑在 tools 里"
    assert AS.validate() == [], AS.validate()
