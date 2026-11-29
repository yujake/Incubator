# -*- coding: utf-8 -*-
"""判据：三条跨角色逐字重复的政策上收成一处共用段（`SHARED_POLICY`），一条规则不丢。

## 改前是什么（读数都能复算，见 `temp/fixshared/REPORT.md` §1）

| 条目 | 改前逐字相同的角色 | 每份字数 |
|---|---|---:|
| 「要等就用时钟，别空转」 | 10（A/B/C/D/E/F/G/H/L/V） | 970 |
| 「你能监控自己的直接下级，但只看得见一层」 | 10（同上） | 303 |
| 「你能撤子代理的板项」 | 6（A/B/D/E/F/G） | 112 |

三条合计 13,402 个字符，其中 12,017 是冗余（每一条留一份就够）。改后：正文只在
`SHARED_POLICY` 这一段出现一次（`SECTION_ORDERS["SHARED_POLICY"] = 520`，紧跟
`ROLE_POLICY`），各角色原来的位置只留一句指针。

正文的真身仍在 `specs/*.py`（FC-27 禁改区，这一批没动那些声明）：`shared_policy`
按段首前缀把它从声明层现读出来印一次。于是本文件要钉两件事：

1. 规则一条不丢：原本有那一条的角色，渲染面里仍逐字读得到它（逐角色逐条，缺一条就红）；
2. 副本不许漂：10/10/6 份声明副本必须逐字相同、且与共用段里印的那一份相同 ——
   谁只改一份，模型读到的仍是共用段那一份，改的那份不进渲染面（那是静默漂移）。

## 判据清单（对应用户要求的 a / b / c / f / g / h）

- a `test_a_*`：11 个角色的渲染面里，三段的关键规则各自仍出现（逐角色 × 逐条，缺一条就红）；
- b `test_b_*`：11 个角色的提示词比改前至少少 8,000 字（改前那一侧现算：把三段按
  旧写法重新铺回每个角色的 policy、把伙伴行按旧写法重算，再与此刻的渲染面相减；
  理由见那一条的 docstring —— 这棵树上有二十几路在并发改提示词，冻结的绝对总数当不了基线）；
- c `test_c_*`：反真空 —— 把某一段从共用段删掉 ⇒ a 里对应的角色红；
- f `test_f_*`：指针可落地 —— 指针里引的每个标题都能在同一份渲染面的共用段里找到；
- g `test_g_*`：不许"意思差不多" —— 渲染出来的正文与声明层逐字相同，副本逐字一致，
  条目数与指针条数对得上；
- h `test_h_*`：11 个角色都渲染成功、段数不为零、没有重复段名。

## 档位（R9，2026-11-29 收口 F 补）

这一节判的是「开档那一份」渲染面（三条共用政策的正文逐字进渲染面）。档位因此必须由本文件
自己钉住，不能靠"套件基线恰好是开档"：

- 进：模块夹具把 `AGENTFLOW_LEAN_ENABLED` 拨到 `1` 并清 `agent_prompts` 的读数缓存；
- 断：立刻断言 `leanscope.lean_reading().enabled` 与渲染层读的 `AP._lean_switch()[0]`
  都是 `True` —— 两侧读同一个开关，必须同时为真，否则下面量的不是"开档那一份"；
- 出：夹具收尾把环境变量还原成进来那一档并再清一次缓存（不给下一个用例下毒）。

为什么必须钉：2026-11-28 的全量 #81 里这一格 11 条红，失败原文全是
「children 的整段正文没有逐字出现在渲染面里」。复算（`temp/closeF/probe_shared_leak.py`）
钉出的机制是「两个读数分家」，不是共用段被渲染了两次：

| 读数 | 读到 | 后果 |
|---|---|---|
| `leanscope.require_visible("L")`（现读设置） | 开档 | L 照常渲染，11 个角色都渲染成功 |
| `agent_prompts._apply_no_lean_variant`（读 `_lean_switch` 的 `lru_cache`） | 关档（分片里前一个用例拨过关档、还原环境变量时没清缓存） | 对共用段 `children` 那一条做 `NO_LEAN_REPLACEMENTS` |

于是 `SP.text_of(prefix) in rendered[role]` 对 10 个角色为假（clock / revoke 不受那条替换
影响，所以只有 children 红）。本文件钉住档位之后，上游谁漏了缓存都改不动这里的读数；
`test_g_2_*` 另外把"关档那一份长什么样"逐条钉住（被换掉的只有声明过的那一处，别的条目
逐字不动）—— 档位是判据的一个轴，不是被忽略的一格。
"""
from __future__ import annotations

import os
import re

import pytest

from agentflow import agent_prompts as AP
from agentflow import leanscope as LEANSCOPE
from conftest import restore_lean_baseline
from agentflow import promptkit as PK
from agentflow import settings as SET
from agentflow import shared_policy as SP
from agentflow.promptkit import Scope
from agentflow.tools import ToolRegistry, build_registry

#: 11 个角色（`schema.ROLES` 的十个加主控）。
ROLES: tuple[str, ...] = ("M", "A", "B", "C", "D", "E", "F", "G", "H", "L", "V")

#: 与 `tests/test_agent_prompts.py` 同一套夹具（判据必须确定性）。
TASK = "把这条链路走一遍"
ROOT = "D:/x"

#: 三段的 key / 段首前缀 / 粗体标题（冻结一份：反真空里会 monkeypatch `SP.SHARED_ENTRIES`，
#: 判据自己用的那几样必须是改前那三样，不能跟着被改掉）。
KEYS: tuple[str, ...] = ("clock", "children", "revoke")
PREFIX: dict[str, str] = {key: prefix for key, _title, prefix in SP.SHARED_ENTRIES}
TITLE: dict[str, str] = {key: title for key, title, _prefix in SP.SHARED_ENTRIES}

#: 改前逐字有这一条的角色（从改前的渲染面逐个核出来的，见报告 §4 的 11×3 表）。
#: 这三张表是基线读数，不是"应该有什么"的设计：判据用它回答"这个角色原本有没有"。
ROLES_WITH: dict[str, tuple[str, ...]] = {
    "clock": ("A", "B", "C", "D", "E", "F", "G", "H", "L", "V"),
    "children": ("A", "B", "C", "D", "E", "F", "G", "H", "L", "V"),
    "revoke": ("A", "B", "D", "E", "F", "G"),
}

#: 每一段里"少了它就等于丢了这条规则"的关键短语（不从正文里切，独立写一份）。
#: 一条都不许少：`g` 另外钉"整段逐字相同"，这里的短语是给人看的失败读数。
KEY_PHRASES: dict[str, tuple[str, ...]] = {
    "clock": (
        "**要等就用时钟，别空转**",
        "clock.timer_start(after_sec=<秒>, reason=<目的>)",
        "wait_for=<名册名 / 绝对编号 / task:编号>",
        "purpose_missing=true",
        "clock.timer_purpose(entry_id=<同一个编号>, purpose=<目的>)",
        "clock.periodic_start(every_sec=<秒>, purpose=<目的>)",
        "clock.periodic_stop(periodic_id=…)",
        "every_sec=1200",
        "clock.now",
        "clock.timer_list",
        "clock.wait_any(purpose=<目的>)",
        "no_timers_to_wait",
        "**计时只有时钟这一处**",
    ),
    "children": (
        "**你能监控自己的直接下级，但只看得见一层**",
        "`trace.children`",
        "subtask_refusals",
        "recent_steps",
        "products",
        "last_handoff",
        "`depth` 大于 1 也只给一层",
        "conductor.escalate",
        "沿绝对编号链逐级由秘书转发",
        "不是原始全树数据",
    ),
    "revoke": (
        "**你能撤子代理的板项**",
        "conductor.void_items(item_ids=[…], why=…)",
        "你是它的直接父就够",
        "`why` 必填",
    ),
}

#: 改前 11 格提示词的总字数（`temp/fixshared/probe_totals.py --tag before`，同一套夹具）。
#: 判据 b 用它回答"到底少了多少"：改前 754,039 → 至少要少 8,000 ⇒ 上限 746,039。
BEFORE_TOTAL_CHARS = 754_039
#: 用户要求的减字下限。
MIN_REDUCTION = 8_000

#: 指针那一行的段首（`agent_prompts._shared_pointer_line` 生成的）。
POINTER_PREFIX = "- 共用政策："
#: 「…」里的标题（指针引用的那几样）。
_BACKTITLED = re.compile(r"「([^」]+)」")


@pytest.fixture(scope="module", autouse=True)
def lean_on_tier():
    """把这一格钉在「开档」（R9：进 / 断 / 出）—— 理由见模块 docstring 的「档位」一节。

    不清 `agent_prompts` 的读数缓存，`_apply_no_lean_variant` 就可能读着上一档的
    `_lean_switch`：那样渲染面里 `children` 那一条会被换成 `NO_LEAN_REPLACEMENTS`
    的关档写法，而 `SP.text_of` 仍是开档正文 ⇒ 逐字比对假红（#81 的现场）。
    """
    entered = os.environ.get(SET.ENV_LEAN_ENABLED)
    os.environ[SET.ENV_LEAN_ENABLED] = "1"
    AP.reset_toolchain_readings()
    # 断：两个读数必须同时说"开档"，否则下面判的不是这一档。
    assert LEANSCOPE.lean_reading().enabled is True, (
        "进档没生效：leanscope 读到的是关档 ⇒ 下面量的不是开档那一份渲染面")
    assert AP._lean_switch()[0] is True, (
        "进档没生效：渲染层的 `_lean_switch` 读到的是关档（缓存没清？）⇒ 共用段会被替换")
    try:
        yield
    finally:
        if entered is None:
            os.environ.pop(SET.ENV_LEAN_ENABLED, None)
        else:
            os.environ[SET.ENV_LEAN_ENABLED] = entered
        AP.reset_toolchain_readings()


@pytest.fixture(scope="module")
def registry() -> ToolRegistry:
    """一张不带工作区的注册表：与 `tests/test_agent_prompts.py` 同一套夹具。"""
    return build_registry().registry


@pytest.fixture(scope="module")
def rendered(registry: ToolRegistry, lean_on_tier) -> dict[str, str]:
    """11 个角色这一次真的会读到的 system prompt（纯函数，零模型调用）。"""
    return {role: AP.system_prompt(role, registry=registry, task=TASK, workspace_root=ROOT)
            for role in ROLES}


@pytest.fixture(scope="module")
def sections(registry: ToolRegistry, lean_on_tier) -> dict[str, dict[str, str]]:
    """逐角色取"段名 → 段正文"（共用段与政策段按名字取，不靠字符串猜）。"""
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


def _declared(role: str) -> list[str]:
    """这个角色的声明层 policy（`specs/<role>.py`，改前改后都在那儿）。"""
    return [str(item) for item in AP.ROLE_BRIEFS[role].policy]


def _policy_bullets(text: str) -> list[str]:
    """政策段里的条目正文（去掉 `- ` 那个 bullet 前缀）。"""
    return [line[2:] for line in text.splitlines() if line.startswith("- ")]


def _pointer_line(policy_text: str) -> str:
    hits = [ln for ln in policy_text.splitlines() if ln.startswith(POINTER_PREFIX)]
    assert len(hits) == 1, f"共用政策的指针应当恰好一行，实际 {len(hits)} 行：{hits}"
    return hits[0]


#: 这一岗"应当有几份"的基线：有那一条的角色 1 份，没有的角色 0 份（M 三条都没有）。
WANT_COUNT: dict[str, dict[str, int]] = {
    role: {key: (1 if role in ROLES_WITH[key] else 0) for key in KEYS}
    for role in ROLES
}


def _block_counts(text: str) -> dict[str, int]:
    """这一段渲染面里三条共用政策各出现几次（纯函数：反真空拿"印两遍"的渲染面喂它）。"""
    return {key: text.count(SP.text_of(PREFIX[key])) for key in KEYS}


def _count_problems(rows: dict[str, dict[str, int]]) -> list[str]:
    """逐角色 × 逐段的次数与基线对不上之处（空列表 = 都对）。纯函数，供反真空复用。"""
    out: list[str] = []
    for role in ROLES:
        for key in KEYS:
            got, want = rows[role][key], WANT_COUNT[role][key]
            if got != want:
                out.append(f"{role} × {key}：渲染面里出现 {got} 次（应为 {want} 次）")
    return out


def _count_table(rows: dict[str, dict[str, int]]) -> str:
    """逐角色对照表（报告与失败读数共用同一张）。"""
    head = "    角色 | " + " | ".join(KEYS)
    lines = [head, "    " + "-" * len(head)]
    for role in ROLES:
        lines.append(f"    {role:>4} | " + " | ".join(f"{rows[role][k]:>2}" for k in KEYS))
    return "\n".join(lines)


# ============================================================ a 逐角色逐条不丢
@pytest.mark.parametrize("role", ROLES)
def test_a_every_role_still_reads_the_rules_it_had(
        role: str, rendered: dict[str, str]) -> None:
    """a：这个角色改前有哪几条共用政策，改后的渲染面里就仍逐字读得到哪几条。

    两半都判：① 关键短语一个不少（缺一条就红，逐条列出来）；② 整段正文逐字仍在
    （与共用段里那一份 `==`，不是"意思差不多"）。
    """
    text = rendered[role]
    problems: list[str] = []
    for key in KEYS:
        if role not in ROLES_WITH[key]:
            continue
        for phrase in KEY_PHRASES[key]:
            if phrase not in text:
                problems.append(f"读不到 {key} 的「{phrase}」")
        if SP.text_of(PREFIX[key]) not in text:
            problems.append(f"{key} 的整段正文没有逐字出现在渲染面里")
    assert problems == [], f"{role} 丢了它原本有的规则：\n  - " + "\n  - ".join(problems)


def test_a_the_section_goes_exactly_to_the_roles_that_had_it(sections) -> None:
    """a 的反面：原本没有这三条的角色（M 只有另一套写法的挂机/全树条）不许凭空多出这一段。

    这不是洁癖：M 的挂机条与巡视条是另一种写法（它看全树、用 `conductor.watch`），
    把这三条塞给它是"教一个它没有的对象"。同时它也是 a 的覆盖面：这条绿说明
    a 里"要读得到"的那一半不是靠"所有人都拿到了"来蒙对。
    """
    for role in ROLES:
        declared = _declared(role)
        want = any(SP.is_shared_policy(item) for item in declared)
        has = "SHARED_POLICY" in sections[role]
        assert has == want, (
            f"{role}：声明里{'有' if want else '没有'}这三条，渲染面里"
            f"{'有' if has else '没有'}共用段")
    assert "SHARED_POLICY" not in sections["M"], (
        "M 拿到了共用段 —— 它的挂机条与全树巡视条是另一套写法，不该被这三条替换")


def test_a_the_eleven_roles_each_read_each_shared_block_exactly_once(
        rendered: dict[str, str]) -> None:
    """a（逐角色对照表）：11 个角色 × 3 段，每段"出现几次"逐格对上基线。

    基线是"改前谁有这一条"（`ROLES_WITH`，从改前渲染面逐个核出来的），不是"人人都有"：
    M 三条都没有（它的挂机条 / 全树巡视条是另一套写法，见上一条），所以 M 那三格是 0；
    其余有那一条的角色必须恰好 1 次 —— 0 次是"上收之后丢了"，2 次是"共用段与政策段
    各印了一份"。这张表就是收口报告里那张逐角色对照表的机器读数。

    它与 `test_a_every_role_still_reads_the_rules_it_had` 分工不同：那一条判"读得到",
    这一条判"只读得到一份"，且把 11×3 格一次全算出来（少一格也红）。
    """
    rows = {role: _block_counts(rendered[role]) for role in ROLES}
    problems = _count_problems(rows)
    assert problems == [], (
        "逐角色 × 逐段次数与基线对不上：\n  - " + "\n  - ".join(problems)
        + "\n" + _count_table(rows))


def test_a_rendering_a_shared_block_twice_turns_the_count_reading_red(
        registry: ToolRegistry, monkeypatch: pytest.MonkeyPatch) -> None:
    """a 的反真空：故意把每段渲染两次 ⇒ 上一张表必须逐格报红（不是"本来就 ≤1"）。

    走的是真的渲染路径：把 `shared_policy.render_block` 换成"标题 + 每条各印两遍"，
    再按 `_block_counts` 读数。每个原本有那一条的角色都应读到 2，`_count_problems` 必须
    逐角色点名；M 没有这一段，不受影响（它连 `SHARED_POLICY` 段都不注册）。
    """
    original = SP.render_block

    def twice(entries):
        block = original(entries)
        if not entries:
            return block
        return block + "\n" + "\n".join(f"- {text}" for _key, _title, text in entries)

    monkeypatch.setattr(SP, "render_block", twice)
    texts = {role: AP.system_prompt(role, registry=registry, task=TASK, workspace_root=ROOT)
             for role in ROLES}
    rows = {role: _block_counts(texts[role]) for role in ROLES}
    assert _count_problems(rows), (
        "把每段印成两份之后，次数表仍然全绿 ⇒ 那张表咬不住「重复渲染」"
        "\n" + _count_table(rows))
    victims = [role for role in ROLES if any(rows[role][key] == 2 for key in KEYS)]
    assert victims == [role for role in ROLES
                       if any(role in ROLES_WITH[key] for key in KEYS)], (
        f"印两遍之后被点出来的角色不对：{victims}\n" + _count_table(rows))


# ============================================================ b 字数
def test_b_the_eleven_prompts_shrank_by_at_least_eight_thousand(
        sections: dict[str, dict[str, str]]) -> None:
    """b：11 格提示词比改前少 8,000 字以上 —— 改前那一侧现算（与并发改动无关）。

    为什么不拿一个冻结的"改前总字数"当基线：这一棵树上同时有二十几路在改提示词，
    本路取证期间实测 11 格合计从 767,150 涨到 785,831（别人加的），一个冻结的总数
    会把这些增量记到本路头上。所以基线现算，全部用此刻的声明层：

    - 改前那三段在每个角色 policy 里各一份 ⇒ Σ(len(声明层那一条))；
    - 改后 = Σ(共用段) + Σ(政策段里的指针行)；
    - 改前伙伴行 = 旧写法（职责 + `brief.deliverable` 整段 + 边界原话）逐行重算；
    - 改后 = 现在渲染出来的伙伴行 + `PARTNER_DELIVERABLES` 那一段。

    别人的改动会同时进两边，差不变；这也正是用户要的那个读数（"比改前少多少"）。
    报告里另外贴了两个绝对读数（可用于交叉核对，不参与本判据）：开工那一刻实测
    `BEFORE_TOTAL_CHARS` = 754,039（2026-11-28T16:29），那一刻改后是 743,505 ⇒ -10,534；
    配对彩排（同一进程里两遍渲染）是 -14,000。
    """
    # 改前：三段各角色各一份
    blocks_before = sum(len(str(item)) for role in ROLES
                        for item in AP.ROLE_BRIEFS[role].policy
                        if SP.is_shared_policy(item))
    # 改后：共用段 + 指针
    shared_after = sum(len(sections[role].get("SHARED_POLICY", "")) for role in ROLES)
    pointer_after = sum(len(line) for role in ROLES
                        for line in sections[role].get("ROLE_POLICY", "").splitlines()
                        if line.startswith(POINTER_PREFIX))
    # 改前：伙伴行按旧写法重算
    rows_before = 0
    for role in ROLES:
        for other in AP.visible_partners(role):
            brief = AP.ROLE_BRIEFS[other]
            first = next((str(x) for x in brief.boundary if str(x).strip()), "")
            rows_before += len(f"- {other}：{AP._duty_of(other)}；它交付：{brief.deliverable}"
                               + (f"；它自己的边界（原话）：「{first}」"
                                  f"（它的边界共 {len(brief.boundary)} 条）" if first else ""))
    rows_after = sum(len(line) for role in ROLES
                     for line in sections[role].get("PARTNERS", "").splitlines()
                     if line.startswith("- ") and "它交付见" in line)
    delivery_after = sum(len(sections[role].get("PARTNER_DELIVERABLES", "")) for role in ROLES)

    before = blocks_before + rows_before
    after = shared_after + pointer_after + rows_after + delivery_after
    saved = before - after
    assert saved >= MIN_REDUCTION, (
        f"同一时刻：改前写法 {before} 字 → 改后 {after} 字，只少了 {saved}（要求 ≥ {MIN_REDUCTION}）\n"
        f"  ① 三段 {blocks_before} → 共用段 {shared_after} + 指针 {pointer_after}\n"
        f"  ② 伙伴行 {rows_before} → {rows_after} + 交付段 {delivery_after}\n"
        f"  （开工那一刻实测：改前 {BEFORE_TOTAL_CHARS}、改后 743,505 ⇒ -10,534）")
    # 拆开看也合理：② 必须是大头（① 是"上收成一处"，不是减字手段）
    assert rows_before - rows_after - delivery_after >= MIN_REDUCTION, (
        f"② 净减 {rows_before - rows_after - delivery_after} 字（要求 ≥ {MIN_REDUCTION}）")
    # ① 的上收本身只该带来很小的开销（共用段标题 + 每角色一行指针），不许"上收之后更长"
    overhead = shared_after + pointer_after - blocks_before
    assert overhead <= 2_500, (
        f"① 那三条上收之后多了 {overhead} 字（标题 + 指针），远超预期 ⇒ "
        "共用段被写胖了，或者指针被写成了第二份正文")


def test_b2_the_absolute_readings_are_only_a_cross_check(
        sections: dict[str, dict[str, str]]) -> None:
    """b2：绝对总字数为什么不能当基线 —— 把它与配对读数并排摆出来（三态里的第三格）。

    本路取证期间同一套夹具的 11 格合计实测走过三个数：开工那一刻 754,039
    （`BEFORE_TOTAL_CHARS`）→ 17:00 的 743,505（那时本路已省 10,534）→ 17:5x 的 750,129
    （别的路把 A / B / D 几格写长了 6,600 余字）。所以绝对总数在这棵树上每分钟都在动；
    `test_b_*` 的"改前"那一侧因此现算。

    这一条只断言"配对读数与算式自洽"（两处读同一个数，免得出现两套口径），
    不拿绝对总数当门槛 —— 那是别人能改写、而本路管不到的量。
    """
    parts = _saving_parts(sections)
    total = (parts["blocks_before"] + parts["rows_before"]) - (
        parts["shared_after"] + parts["pointer_after"]
        + parts["rows_after"] + parts["delivery_after"])
    assert total == parts["saved"], (
        f"配对算式与 `test_b_*` 读到的数对不上：{total} vs {parts['saved']}")
    assert parts["saved"] == (parts["rows_before"] - parts["rows_after"]
                              - parts["delivery_after"]
                              - parts["overhead_from_shared"]), (
        "① 与 ② 的净变化之和应当等于总净变化（这是同一笔账的两种拆法）；"
        f"① 开销 {parts['overhead_from_shared']}、② 净减 "
        f"{parts['rows_before'] - parts['rows_after'] - parts['delivery_after']}、"
        f"合计 {parts['saved']}")


def _saving_parts(sections: dict[str, dict[str, str]]) -> dict[str, int]:
    """`test_b_*` 那条算式的分项（两处读同一个数，免得两套口径）。"""
    blocks_before = sum(len(str(item)) for role in ROLES
                        for item in AP.ROLE_BRIEFS[role].policy
                        if SP.is_shared_policy(item))
    shared_after = sum(len(sections[role].get("SHARED_POLICY", "")) for role in ROLES)
    pointer_after = sum(len(line) for role in ROLES
                        for line in sections[role].get("ROLE_POLICY", "").splitlines()
                        if line.startswith(POINTER_PREFIX))
    rows_before = 0
    for role in ROLES:
        for other in AP.visible_partners(role):
            brief = AP.ROLE_BRIEFS[other]
            first = next((str(x) for x in brief.boundary if str(x).strip()), "")
            rows_before += len(f"- {other}：{AP._duty_of(other)}；它交付：{brief.deliverable}"
                               + (f"；它自己的边界（原话）：「{first}」"
                                  f"（它的边界共 {len(brief.boundary)} 条）" if first else ""))
    rows_after = sum(len(line) for role in ROLES
                     for line in sections[role].get("PARTNERS", "").splitlines()
                     if line.startswith("- ") and "它交付见" in line)
    delivery_after = sum(len(sections[role].get("PARTNER_DELIVERABLES", "")) for role in ROLES)
    return {
        "blocks_before": blocks_before, "shared_after": shared_after,
        "pointer_after": pointer_after, "rows_before": rows_before,
        "rows_after": rows_after, "delivery_after": delivery_after,
        "saved": (blocks_before + rows_before) - (
            shared_after + pointer_after + rows_after + delivery_after),
        "overhead_from_shared": shared_after + pointer_after - blocks_before,
    }


# ============================================================ c 反真空
@pytest.mark.parametrize("key", KEYS)
def test_c_dropping_one_entry_from_the_shared_section_turns_its_roles_red(
        key: str, registry: ToolRegistry, monkeypatch: pytest.MonkeyPatch) -> None:
    """c：把某一条从共用段删掉 ⇒ a 里对应的角色必须红（证明共用段真的在承重）。

    负控必须走到真的渲染路径（不是只读常量）：删的入口是 `shared_policy.SHARED_ENTRIES`
    —— 渲染层每次渲染都从它挑条目，所以删掉之后 `ROLE_POLICY` 里那一行指针也跟着不再提它
    （指针与共用段同源，两处一起变，这正是"一处正文"的意思）。
    """
    survivors = tuple(entry for entry in SP.SHARED_ENTRIES if entry[0] != key)
    assert len(survivors) == len(SP.SHARED_ENTRIES) - 1, "夹具前提：那一条真的在表里"
    monkeypatch.setattr(SP, "SHARED_ENTRIES", survivors)
    victims = ROLES_WITH[key]
    assert victims, f"夹具前提：{key} 这一条原本至少有一个角色有它"
    body = SP.text_of(PREFIX[key])
    for role in victims:
        text = AP.system_prompt(role, registry=registry, task=TASK, workspace_root=ROOT)
        assert body not in text, (
            f"把 {key} 从共用段删掉之后，{role} 的渲染面里仍有那一段 ⇒ "
            "它根本不是从共用段读到的（a 在打空气）")
        assert PREFIX[key] not in text, (
            f"把 {key} 从共用段删掉之后，{role} 的渲染面里仍有它的段首 —— "
            "说明政策段里还留着一份副本（那 a 就是在数副本，不是在数共用段）")


# ============================================================ f 指针可落地
@pytest.mark.parametrize("role", [r for r in ROLES
                                  if any(r in ROLES_WITH[key] for key in KEYS)])
def test_f_every_pointer_title_lands_in_the_same_rendered_surface(
        role: str, sections: dict[str, dict[str, str]]) -> None:
    """f：指针里「…」引的每个标题，都能在同一份渲染面的那段里找到（现算，不抄标题）。

    判法是机械的：段标题 ⇒ 共用段第一行以它开头；条目标题 ⇒ 共用段里有 `- ` 后接粗体标题的那一行。
    """
    policy = sections[role].get("ROLE_POLICY", "")
    pointer = _pointer_line(policy)
    titles = _BACKTITLED.findall(pointer)
    assert SP.TITLE in titles, f"{role} 的指针没有引用段标题 {SP.TITLE!r}：{pointer}"
    shared = sections[role].get("SHARED_POLICY", "")
    assert shared, f"{role} 有指针，却没有共用段"
    head = shared.splitlines()[0]
    assert head.startswith(SP.TITLE), f"共用段第一行不以段标题开头：{head}"
    missing = [title for title in titles
               if title != SP.TITLE and f"- **{title}**" not in shared]
    assert missing == [], (
        f"{role} 的指针引了这些标题，共用段里却没有对应条目：{missing}\n共用段：{shared[:200]}")


def test_f_dropping_the_shared_table_makes_the_section_disappear(
        registry: ToolRegistry, monkeypatch: pytest.MonkeyPatch) -> None:
    """f 的反真空：共用表空了 ⇒ 渲染面里没有这一段（指针也就落不到了）。"""
    monkeypatch.setattr(SP, "SHARED_ENTRIES", ())
    text = AP.system_prompt("A", registry=registry, task=TASK, workspace_root=ROOT)
    assert SP.TITLE + "（下面这几条" not in text, (
        "共用表空了，渲染面里却还有那一段 ⇒ f 判的不是共用段")


# ============================================================ g 逐字映射（不许"意思差不多"）
@pytest.mark.parametrize("key", KEYS)
def test_g_every_declaration_copy_is_identical_and_matches_the_rendered_one(
        key: str, rendered: dict[str, str]) -> None:
    """g：三段的"总数不减少"用一条更强的判据钉住 —— 副本逐字相同、且与渲染的那份相同。

    改前：那一条在 10/10/6 份声明里各存一份；改后：仍存着（FC-27 没动声明），但渲染只印
    共用段里那一份。若哪天有人只改其中一份，模型读到的仍是共用段那一份（改的那份不会
    进渲染面）—— 这条判据会当场点名是哪两份不一致。
    """
    copies = SP.copies(PREFIX[key])
    assert tuple(role for role, _text in copies) == ROLES_WITH[key], (
        f"{key} 的副本在声明层的角色集合变了：{tuple(r for r, _t in copies)}"
        f"（基线 {ROLES_WITH[key]}）")
    texts = {text for _role, text in copies}
    assert len(texts) == 1, f"{key} 的声明副本不再逐字相同：{len(texts)} 种写法"
    body = texts.pop()
    assert body == SP.text_of(PREFIX[key]), f"{key}：共用段那份与声明副本不是同一段文本"
    for role in ROLES_WITH[key]:
        assert body in rendered[role], f"{key}：{role} 的渲染面里读不到那一段原文"


@pytest.mark.parametrize("role", ROLES)
def test_g_the_policy_section_keeps_every_entry_and_loses_exactly_the_moved_ones(
        role: str, sections: dict[str, dict[str, str]]) -> None:
    """g（条目数守恒）：政策段条目数 = 声明条目数 − 被上收的条数 + 1 行指针。

    这条钉的是"没有顺手删掉别的政策"：只要有人多删一条、或者把指针写丢，条目数就对不上。
    改前条目数从声明层现读（`ROLE_BRIEFS[role].policy`），不写死。
    """
    declaration = _declared(role)
    moved = [item for item in declaration if SP.is_shared_policy(item)]
    expected = len(declaration) - len(moved) + (1 if moved else 0)
    bullets = _policy_bullets(sections[role].get("ROLE_POLICY", ""))
    assert len(bullets) == expected, (
        f"{role} 的政策条目数对不上：声明 {len(declaration)} 条、上收 {len(moved)} 条、"
        f"渲染出来 {len(bullets)} 行（应为 {expected}）")
    policy_text = sections[role].get("ROLE_POLICY", "")
    for item in moved:
        assert item not in policy_text, (
            f"{role} 的政策段里还留着被上收的那一条（等于多印一遍）")


def test_g_each_block_is_rendered_at_most_once_in_every_prompt(rendered: dict[str, str]) -> None:
    """g（一份，不是零份也不是两份）：每个角色的渲染面里，每段正文至多出现一次。"""
    for role in ROLES:
        for key in KEYS:
            count = rendered[role].count(SP.text_of(PREFIX[key]))
            assert count <= 1, f"{role} 的渲染面里 {key} 那一段出现了 {count} 次（应当 ≤ 1）"


def test_g_2_the_off_tier_changes_only_the_declared_replacement(
        registry: ToolRegistry, monkeypatch: pytest.MonkeyPatch) -> None:
    """档位的另一档：关档只换掉 `NO_LEAN_REPLACEMENTS` 声明过的那一处，别的条目逐字不动。

    为什么这一条必须在这里：`NO_LEAN_REPLACEMENTS`（2026-11-29 FIX27）是产品真行为 ——
    关档时 `L` 不存在，`children` 那一条的举例里不能出现「L 的父正常是 B」。判据若只说
    "开档要逐字、别的一概不管"，就分不清"关档换掉的是声明过的那一处"与"关档整段丢了"。
    这一条把两端接起来（进 / 断 / 出 见模块夹具）：

    ① 声明过的那处替换必须真的出现在关档渲染面里（否则那张替换表没生效）；
    ② 没声明过的两条（clock / revoke）逐字不动（上收的是正文，不是"关档重写一遍"）；
    ③ 开档正文不在关档渲染面里（否则上面那条"替换生效"是碰巧）。
    """
    with monkeypatch.context() as m:
        m.setenv(SET.ENV_LEAN_ENABLED, "0")
        AP.reset_toolchain_readings()
        assert LEANSCOPE.lean_reading().enabled is False, "进档没生效：关档没钉住"
        assert AP._lean_switch()[0] is False, "进档没生效：渲染层仍读着开档"
        roles = tuple(role for role in ROLES if role != "L")  # 关档时 L 不存在
        texts = {role: AP.system_prompt(role, registry=registry, task=TASK, workspace_root=ROOT)
                 for role in roles}
        children = SP.text_of(PREFIX["children"])
        for role in ROLES_WITH["children"]:
            if role == "L":
                continue
            assert children not in texts[role], (
                f"{role}：关档渲染面里仍是开档正文 ⇒ 那条替换表没生效（或共用段绕过了它）")
            for old, new in SP.NO_LEAN_REPLACEMENTS:
                assert old not in texts[role], f"{role}：关档仍读得到开档那一句：{old!r}"
                assert new in texts[role], f"{role}：关档读不到声明过的那一句：{new!r}"
        for key in ("clock", "revoke"):
            body = SP.text_of(PREFIX[key])
            for role in ROLES_WITH[key]:
                if role == "L":
                    continue
                assert body in texts[role], (
                    f"{role}：关档把没声明过替换的 {key} 那一条也动了（上收的正文不该随档变）")
        # 出（R9 的"出"）：在 monkeypatch 撤销之前就把读数收回套件基线 ——
        # 只调 `reset_toolchain_readings()` 不够：那一刻环境变量仍是关档，
        # 清完缓存下一次渲染会把关档又算一遍、并把它缓存下来。
        restore_lean_baseline(m)
    # 再兜一次：万一上面中途异常，模块级缓存也不许停在关档。
    AP.reset_toolchain_readings()


# ============================================================ h 渲染仍然成功
def test_h_all_eleven_roles_render_with_sections_and_no_duplicate_names(
        sections: dict[str, dict[str, str]], registry: ToolRegistry) -> None:
    """h：11 个角色都渲染成功、每格段数不为零、段名不重复（指针没有把段搞坏）。"""
    for role in ROLES:
        names = list(sections[role])
        assert names, f"{role} 一段都没有渲染出来"
        assert len(set(names)) == len(names), (
            f"{role} 的段名重复了：{[n for n in set(names) if names.count(n) > 1]}")
        assert any(sections[role].values()), f"{role} 的段全是空的"
        audit = AP.prompt_audit(role, registry=registry, task=TASK, workspace_root=ROOT)
        assert audit["sections"] == names, f"{role} 的段清单与这次装配对不上"
        assert audit["prompt_chars"] > 1000, f"{role} 的渲染面只有 {audit['prompt_chars']} 字"
