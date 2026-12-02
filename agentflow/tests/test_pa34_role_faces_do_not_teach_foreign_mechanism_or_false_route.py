# -*- coding: utf-8 -*-
"""PA34：规矩 3（不教模型根本无需关心的东西）+ 规矩 4（不教矛盾的协作关系）。

## 这一份守什么（逐条对 draft/192 那七条的 3 / 4）

规矩 3 的判据是"这段是我要做决定的事，还是别人的内部机制"。可机器核的那一半是
「归属」：某个机制 / 读数只属于一个角色（或一小撮拿得到它的角色），别的角色面里
不该出现它。今天钉住四组"越界知识"：

| 机制 | 真身（谁拿得到） | 改前从哪儿漏出去 |
|---|---|---|
| B 的自驱入口（`own.run_once` 回执 / `stage_two.unwashed` / 开副本 / 洗 / 替换） | 只有 B 的 policy / boundary | B 的 duty 里整段写着，而 duty 会被伙伴表逐字抄进 A / D / E / F / M 五个角色的提示词 |
| 发签的计数层（2026-12-02 起以口径句「框架从台账现数」为锚） | 只有 V 的 policy | V 的 duty 里写着，同样随伙伴表进了 B / E / F / M |
| 等级现算 / 反算的实现名（`SIGN_STREAK_NEED` / `derive_grade` / `kind_from_grade` / `judge_proposition_form` / `manuscriptfamily`） | 框架内部；模型只需要读数与状态名 | B 的 policy 直接把常量 / 函数名当教法 |
| B 的逐份优化字段（`optimized_by_proof` / `proof_history`） | 只有 B 面 | B 的 deliverable 里写着，随伙伴表进别人的面 |

规矩 4 可机器核的那一半是「派活边」：一句话如果教"你去派 X / 从 X 拿读数"，而
`ALLOWED_EDGES[你]` 里没有 X（`message_admission` 也不放行），那它就是一条矛盾的
协作关系 —— 模型照做只会拿到 `forbidden_edge` / 「没有协作边」。今天钉住两处：

| 谁 | 改前那句 | 真身 |
|---|---|---|
| M | 「你派 `F.status` 拿回来的 `attack.status`」 | `M→F` 没有边；`attack.status` 也不在 M 的工具面上（只有 F / D / G / H） |
| M | 「要派 `F.create_plan` 与 `F.step`」「立项之后同一轮里就要派 `F.step`」 | 同上：F 只能由 D 转达 |
| D | 「下游（E 做实验、G 写稿、H 审校）必须遵守的约束，用 message 发给对方」 | `D↔H` 没有协作边（`message_admission("D","H")` 拒绝）；G 可 message、H 只能走召唤者 |

## 判据（a–d）

| # | 判据 | 反真空 |
|---|---|---|
| a | 每个"归属某角色"的机制 token 只出现在拥有者的面里（别人的面里 0 次），且拥有者面里 ≥1 次 | 把 token 塞进别的角色面 ⇒ 同一检查函数必红 |
| b | 每条假派活句不在对应角色的面里；且它的前提（目标不在出边、`message_admission` 拒绝）现场成立 | 把假句塞回去 ⇒ 必红；若边表变了（前提不成立）⇒ 也红（逼人重判） |
| c | 同一事实一处真身：B / V 的 duty 不再写机制，机制在各自 policy 里；B 的 deliverable 不再抄逐份字段；D 面里"命题台账只读"只剩一处 | 把机制句塞回 duty ⇒ 必红 |
| d | 反真空总控：a / b / c 的检查函数都至少量到 ≥1 个对象（不是空集恒绿） | —— |

2026-11-29（SHAREDDEDUP 之后按现实现取数）：伙伴表三格化 —— 伙伴行只留「名字 / 一句职责 /
指针」，交付与"交给谁"搬进同一份渲染面里紧跟其后的 `伙伴各自交付什么` 那一段。于是 b 的续
（`test_b_the_partner_table_quotes_the_live_duty_and_boundary_count`）改成逐行核三格 + 指针
不悬空 + 两格正文与声明逐字 + 边界条数；反真空由
`test_b_a_live_declaration_change_moves_the_delivery_copy` 承担（改声明一格 ⇒ 共用段那一行
必须跟着动，否则"现算"是假话）。

零模型调用、零网络；只渲染提示词与读声明层。
"""
from __future__ import annotations

import dataclasses

import pytest

from agentflow import agent_loop as AL
from agentflow import agent_prompts as AP
from agentflow import capabilities as C
from agentflow import schema as S
from agentflow.tools import ToolRegistry, build_registry

#: 与 `test_agent_prompts.ALL_ROLES` 同一份口径：可召唤的 A–H / V / L 加主控 M。
ALL_ROLES: tuple[str, ...] = tuple(S.ROLES) + (S.CONDUCTOR_ROLE,)

#: 机制 token ⇒ 唯一拿得到它的角色（`OWNER` 自己面里必须 ≥1 次；别人面里必须 0 次）。
#: `attack.status` 是四格共用的读数（工具角色表 `_READ_ROLES = F/D/G/H`），所以它的
#: 拥有者是四个角色；判据按"每个拥有者都要有、且非拥有者都要没有"逐格量。
MECHANISM_OWNERS: dict[str, frozenset[str]] = {
    # B 的自驱入口（只该出现在 B 的 policy / boundary 里）
    "own.run_once": frozenset({"B"}),
    "stage_two.unwashed": frozenset({"B"}),
    "own.open_polish_copy": frozenset({"B"}),
    "own.ingest_manuscript": frozenset({"B"}),
    # B 的逐份优化字段（只有 B 面要读 / 写它）
    "optimized_by_proof": frozenset({"B"}),
    "proof_history": frozenset({"B"}),
    # 发签的计数层：V 只读"门槛由框架现数"，不数次数（计数实现在 V 自己的 policy 里指路）。
    # 2026-12-02（p362「模型面去实现名」）：模块名 `sign_counting` 从 V 的 policy / 手册里
    # 撤掉，同一层意思改由这句口径承载 —— 锚点跟着有意的现文重钉，强度不变：
    # 仍要求"这一层只在拥有者 V 的面里读得到，别人 0 次"。
    "框架从台账现数": frozenset({"V"}),
    # 攻坚计划的读数：只有 F / D / G / H 拿得到 `attack.status`
    "attack.status": frozenset({"D", "F", "G", "H"}),
}

#: 一根都不许在任何模型可见面里出现的实现符号（常量 / 私有函数 / 模块函数名）。
#: 它们不是"读数在哪"，是"哪个函数怎么算"—— 模型照着念只会得到 `unknown_action`。
FORBIDDEN_EVERYWHERE: tuple[str, ...] = (
    "SIGN_STREAK_NEED",
    "derive_grade",
    "kind_from_grade",
    "judge_proposition_form",
    "manuscriptfamily",
    "classify_manuscript",
)

#: 假派活句 ⇒ (角色, 目标角色, 为什么假)。每句都必须不在那个角色的面里；判据同时核
#: "前提仍成立"：目标不在出边、`message_admission` 也拒绝 —— 若哪天边被接上，这一条会红，
#: 逼人重判这句话（而不是让它悄悄从"假话"变成"过时判据"）。
FALSE_ROUTES: tuple[tuple[str, str, str, str], ...] = (
    ("M", "F", "你派 `F.status` 拿回来的",
     "`M→F` 没有边，`attack.status` 也不在 M 的工具面上"),
    ("M", "F", "要派 `F.create_plan` 与 `F.step`",
     "`M→F` 没有边：F 只能由 D 转达"),
    ("M", "F", "立项之后同一轮里就要派 `F.step`",
     "`M→F` 没有边：F 只能由 D 转达"),
    ("D", "H", "下游（E 做实验、G 写稿、H 审校）",
     "`D↔H` 没有协作边：message 会被拒，H 只能经召唤者"),
)

#: 同一事实一处真身的三格（`(角色, 字段, 不许出现的 token)`）：字段里若写着机制，
#: 而字段会被伙伴表逐字引用，就等于"同一段机制在五个角色面里各抄一份"。
ONE_PLACE: tuple[tuple[str, str, str], ...] = (
    ("B", "duty", "own."),
    ("B", "duty", "stage_two."),
    ("B", "deliverable", "optimized_by_proof"),
    ("B", "deliverable", "optimized_blocked"),
    ("V", "duty", "框架从台账现数"),
)


@pytest.fixture(scope="module")
def registry() -> ToolRegistry:
    """与 `test_agent_prompts.py` 同一份夹具口径（基座注册表；skills 索引照常渲染）。"""
    return build_registry().registry


def _prompt(role: str, registry: ToolRegistry) -> str:
    return AP.system_prompt(role, registry=registry, task="把这条链路走一遍",
                            workspace_root="D:/x")


@pytest.fixture(scope="module")
def prompts(registry: ToolRegistry) -> dict[str, str]:
    return {role: _prompt(role, registry) for role in ALL_ROLES}


# ============================================================ a 规矩 3：机制归属
def _mechanism_problems(texts: dict[str, str],
                        owners: dict[str, frozenset[str]] | None = None) -> list[str]:
    """每个机制 token 只许出现在拥有者的面里；拥有者面里必须真的出现（反真空）。"""
    table = MECHANISM_OWNERS if owners is None else owners
    out: list[str] = []
    for token, allowed in table.items():
        for role, text in texts.items():
            got = str(text).count(token)
            if role in allowed and got == 0:
                out.append(f"{role} 的提示词里没有它自己的机制 {token!r} ⇒ 这条判据失去对象")
            elif role not in allowed and got:
                out.append(f"{role} 的提示词里出现了别人（{sorted(allowed)}）的内部机制 "
                           f"{token!r}（{got} 次）—— 它没有对应动作/读数")
    return out


def test_a_a_mechanism_only_appears_in_the_face_that_can_use_it(prompts: dict[str, str]) -> None:
    """a（规矩 3）：B 的自驱入口 / V 的计数层 / F 的攻坚读数不越界到别人的面里。"""
    problems = _mechanism_problems(prompts)
    assert problems == [], "越界知识：\n  - " + "\n  - ".join(problems)


def test_a_putting_a_foreign_mechanism_into_another_face_turns_it_red(
        prompts: dict[str, str]) -> None:
    """a 的反真空：把 B 的自驱入口塞进 A 的面、把「框架从台账现数」塞进 B 的面 ⇒ 必红。"""
    assert _mechanism_problems(prompts) == []
    for role, token in (("A", "stage_two.unwashed"), ("B", "框架从台账现数"),
                        ("C", "attack.status")):
        poisoned = dict(prompts)
        poisoned[role] = poisoned[role] + f"\n（探针）{token}\n"
        assert _mechanism_problems(poisoned), (
            f"把 {token!r} 塞进 {role} 的面之后判据仍然绿 ⇒ a 量的不是归属")


def _symbol_problems(texts: dict[str, str]) -> list[str]:
    """任何模型可见面里的实现符号（常量 / 私有函数 / 模块函数名）。"""
    out: list[str] = []
    for role, text in texts.items():
        for tok in FORBIDDEN_EVERYWHERE:
            if tok in str(text):
                out.append(f"{role} 的面里写着框架实现名 {tok!r}（模型照着念只会拿到 "
                           "`unknown_action`，它需要的是读数与状态名）")
    return out


def test_a_no_implementation_symbol_is_taught_anywhere(prompts: dict[str, str]) -> None:
    """a 的续：常量名 / 私有函数名不是"读数在哪"，任何模型可见面里都不该出现。"""
    problems = _symbol_problems(prompts)
    assert problems == [], "越界知识（实现名）：\n  - " + "\n  - ".join(problems)
    # 反真空：塞一个进去 ⇒ 同一个检查函数必红。
    poisoned = dict(prompts)
    poisoned["B"] = poisoned["B"] + "\n（探针）门槛叫 `SIGN_STREAK_NEED`。\n"
    assert _symbol_problems(poisoned), (
        "塞进 `SIGN_STREAK_NEED` 之后判据仍然绿 ⇒ 这一条量的不是实现名")


# ============================================================ b 规矩 4：派活边
def _route_problems(texts: dict[str, str]) -> list[str]:
    """假派活句不得出现在对应角色的面里，且它的前提（边不存在）必须仍成立。"""
    out: list[str] = []
    for role, target, phrase, why in FALSE_ROUTES:
        if phrase in str(texts.get(role) or ""):
            out.append(f"{role} 的面里还教着一条派不动的协作：{phrase!r}（{why}）")
        if target in set(C.ALLOWED_EDGES.get(role) or ()):
            out.append(f"{role}→{target} 这条边已经被接上 ⇒ {phrase!r} 的前提变了，重判这句话")
        if not AL.message_admission(role, target):
            out.append(f"{role} 与 {target} 现在可以私聊 ⇒ {phrase!r} 的前提变了，重判这句话")
    return out


def test_b_every_taught_route_is_on_the_edge_table(prompts: dict[str, str]) -> None:
    """b（规矩 4）：M 不派 F、D 不 message H —— 两句都与边表现算一致。"""
    problems = _route_problems(prompts)
    assert problems == [], "矛盾的协作关系：\n  - " + "\n  - ".join(problems)


def test_b_putting_a_false_route_back_turns_it_red(prompts: dict[str, str]) -> None:
    """b 的反真空：把每条假派活句塞回对应角色的面 ⇒ 同一个检查函数必红。"""
    assert _route_problems(prompts) == []
    for role, _target, phrase, _why in FALSE_ROUTES:
        poisoned = dict(prompts)
        poisoned[role] = poisoned[role] + f"\n（改前口径）{phrase}。\n"
        assert _route_problems(poisoned), (
            f"把 {phrase!r} 塞回 {role} 的面之后判据仍然绿 ⇒ b 量的不是那句话")


def test_b_the_true_routes_are_still_taught(prompts: dict[str, str]) -> None:
    """b 的正控：堵掉假路之后，真路还在（否则判据会退化成"凡是派活都红"）。"""
    m = prompts["M"]
    assert "派 D" in m and "由 D" in m, m[:300]
    assert "data/attack_plans.json" in m, m[:300]
    assert "名册名" in m or "绝对编号" in m


#: 声明层 `deliverable` 的固定骨架（「交付状态 —— 交给谁：…；形态：…；可核字段：…；
#: 算做完：…」）。判据自己按它切两格，不复用 `agent_prompts._delivery_segments` ——
#: 判据与产品用同一个切分函数，"声明变了、表没变"就测不出来（恒真）。
_DELIVERY_HEAD = "交付状态 —— 交给谁："
_DELIVERY_MID = "；形态："
_DELIVERY_STOP = "；可核字段："


def _flat(text: str) -> str:
    """只折叠排版：空白与括注。

    共用段那一行会 (a) 把 `+` 两侧的空白规范化、(b) 删掉提到"该角色自己的动作名"的
    括注（`agent_prompts._partner_row` 上面那段注释）。判据只折叠这两样 —— 括注之外的
    正文一个字都不许少；所以这不是"宽松比对"，是把排版差与登记过的删括注排除掉。
    """
    out: list[str] = []
    depth = 0
    for ch in str(text):
        if ch == "（":
            depth += 1
            continue
        if ch == "）" and depth:
            depth -= 1
            continue
        if depth == 0 and not ch.isspace():
            out.append(ch)
    return "".join(out)


def _delivery_cells(deliverable: str) -> tuple[str, str]:
    """按声明层骨架独立切出（交给谁, 形态）两格；骨架缺一格 ⇒ 返回两个空串。"""
    at = deliverable.find(_DELIVERY_HEAD)
    mid = deliverable.find(_DELIVERY_MID, at + len(_DELIVERY_HEAD)) if at >= 0 else -1
    stop = deliverable.find(_DELIVERY_STOP, mid + len(_DELIVERY_MID)) if mid >= 0 else -1
    if at < 0 or mid < 0 or stop < 0:
        return "", ""
    return (deliverable[at + len(_DELIVERY_HEAD):mid],
            deliverable[mid + len(_DELIVERY_MID):stop])


def _delivery_rows(role: str) -> dict[str, str]:
    """共用段 `伙伴各自交付什么` 的逐行（`- 交付 `<名字>`：…`），按名字索引。"""
    out: dict[str, str] = {}
    for line in AP.partner_delivery_lines(role):
        if line.startswith("- 交付 `") and line.count("`") >= 2:
            out[line.split("`")[1]] = line
    return out


def test_b_the_partner_table_quotes_the_live_duty_and_boundary_count() -> None:
    """b 的续：伙伴行是「名字 / 一句职责 / 交付指针」三格，交付与交给谁现算在共用段。

    2026-11-29（SHAREDDEDUP 之后按现实现取数）：交付物不再逐字抄进伙伴行，而是搬到同一份
    渲染面里紧跟其后的 `伙伴各自交付什么` 那一段（`AP.PARTNER_DELIVERY_TITLE`），伙伴行只留
    指针。判据逐行核四件事：

    ① 三格：名字 / 当前 duty / 指向共用段那一行的指针；且 deliverable 整段不许抄回行里
      （抄回来就是第二份要同步的文本 —— 这正是三格化要去掉的形态）；
    ② 指针不悬空：共用段里真有 `- 交付 `<名字>`：…` 这一行；
    ③ 「交给谁」「形态」两格与声明层 `deliverable` 逐字（只折叠排版与"点名自己动作"的括注）；
    ④ 边界条数与声明层 `len(brief.boundary)` 相等。

    强度不降：改前比"整段 deliverable 在行里"，现在比"指针 + 两格正文 + 条数 + 不悬空"，
    并多一条"整段不许抄回"。
    """
    checked = 0
    for role in ALL_ROLES:
        rows = _delivery_rows(role)
        for line in AP.partners_lines(role):
            if not line.startswith("- "):
                continue
            other = line[2:].split("：", 1)[0]
            brief = AP.ROLE_BRIEFS.get(other)
            assert brief is not None, f"{role} 的伙伴表里有未登记的角色 {other!r}"
            checked += 1
            assert AP._duty_of(other) in line, (
                f"{role} 的伙伴表里 {other} 那一行不是它当前的 duty（手抄会过期）")
            pointer = (f"它交付见下面「{AP.PARTNER_DELIVERY_TITLE}」那一段的 "
                       f"`{other}` 一行")
            assert pointer in line, (
                f"{role} 的伙伴表里 {other} 那一行的交付指针不是现实现那一句：{line!r}")
            assert str(brief.deliverable) not in line, (
                f"{role} 的伙伴表里 {other} 那一行又把 deliverable 整段抄回来了")
            assert other in rows, (
                f"{role} 的伙伴表指向 `{other}` 的交付，但共用段里没有这一行（指针悬空）")
            row = rows[other]
            to, form = _delivery_cells(str(brief.deliverable))
            assert to and form, (
                f"{other} 的 deliverable 骨架不完整（切不出「交给谁」/「形态」两格）"
                " ⇒ 这一条判据失去对象，先按声明层补骨架")
            assert _flat(to) in _flat(row), (
                f"{role} 的共用段里 {other} 的「交给谁」不是它当前的声明：{row!r}")
            assert _flat(form) in _flat(row), (
                f"{role} 的共用段里 {other} 的「形态」不是它当前的声明：{row!r}")
            assert f"它自己的边界共 {len(brief.boundary)} 条" in row, (
                f"{role} 的共用段里 {other} 的边界条数与声明对不上")
    assert checked >= 20, (
        f"只量到 {checked} 行伙伴 ⇒ 这一条接近空转（今天边表给的是 33 行）")


def test_b_a_live_declaration_change_moves_the_delivery_copy(monkeypatch) -> None:
    """b 的反真空（2026-11-29）：改声明层的 `deliverable` 一格 ⇒ 共用段那一行必须跟着变。

    三格化之后"现算"这件事不能只靠"今天恰好对得上"—— 一份手抄的抄本今天也能对得上。
    改一格声明、同一个取数必须立刻读出它：这是"取数来自声明"的机器形态。
    """
    role, other = "A", "B"
    assert other in _delivery_rows(role), "夹具前提：A 的共用段里应有 B 这一行"
    brief = AP.ROLE_BRIEFS[other]
    drift = dataclasses.replace(
        brief, deliverable=str(brief.deliverable).replace(
            _DELIVERY_MID, "；形态：（探针）`P1`", 1))
    assert drift.deliverable != brief.deliverable, (
        "声明层里找不到「；形态：」⇒ 这一刀打空了")
    monkeypatch.setitem(AP.ROLE_BRIEFS, other, drift)
    row = _delivery_rows(role)[other]
    assert "（探针）`P1`" in row, (
        "改了声明的「形态」那一格，共用段那一行没跟着变 ⇒ 它不是从声明层现算的")
    to, form = _delivery_cells(str(drift.deliverable))
    assert _flat(to) in _flat(row) and _flat(form) in _flat(row), row


# ============================================================ c 同一事实一处真身
def _one_place_problems(fields: dict[tuple[str, str], str]) -> list[str]:
    """`(角色, 字段)` 里不许再写机制；机制的真身留在 policy / boundary / 自家手册里。"""
    out: list[str] = []
    for role, field, token in ONE_PLACE:
        text = str(fields.get((role, field)) or "")
        if token in text:
            out.append(f"{role}.{field} 里还写着机制 {token!r} —— 这一段会被伙伴表逐字抄进"
                       f"别的角色面里；真身只该留一处（policy / 手册），别处指路")
    return out


def _brief_fields() -> dict[tuple[str, str], str]:
    out: dict[tuple[str, str], str] = {}
    for role in ALL_ROLES:
        brief = AP.ROLE_BRIEFS.get(role)
        if brief is None:
            continue
        for field in ("duty", "deliverable", "signature_error"):
            out[(role, field)] = str(getattr(brief, field) or "")
    return out


def test_c_a_mechanism_lives_in_one_place_only(prompts: dict[str, str]) -> None:
    """c：B / V 的 duty 只写"这一岗做什么"，机制收在各自 policy / 手册里。"""
    fields = _brief_fields()
    problems = _one_place_problems(fields)
    assert problems == [], "同一事实多份抄本：\n  - " + "\n  - ".join(problems)
    # 反真空①：机制确实还在拥有者自己的面里（不是"删光了"）。
    assert "own.run_once" in prompts["B"] and "stage_two.unwashed" in prompts["B"]
    assert "框架从台账现数" in prompts["V"]
    # 反真空②：把机制塞回 duty ⇒ 同一个检查函数必红。
    poisoned = dict(fields)
    poisoned[("B", "duty")] = poisoned[("B", "duty")] + "`own.run_once` 的回执"
    assert _one_place_problems(poisoned), "把机制塞回 B 的 duty 之后判据仍然绿"


def test_c_the_d_read_only_fact_is_stated_once(prompts: dict[str, str]) -> None:
    """c 的续：D 面里"命题台账只读"只剩一处真身，别处指路（改前同一句 3 份）。"""
    text = prompts["D"]
    got = text.count("只有只读权限")
    assert got == 1, (
        f"D 的面里「只有只读权限」出现 {got} 次（应当 1 处真身 + 其余只指路）")
    assert "命题台账由 B 写、D 只读" in text
    # 反真空：塞回第二份抄本 ⇒ 计数变 2。
    assert (text + "\n你对命题台账只有只读权限。").count("只有只读权限") == 2


# ============================================================ d 反真空总控
def test_d_the_checks_have_objects_and_can_go_red(prompts: dict[str, str]) -> None:
    """d：三组检查都至少量到 ≥1 个对象；各自都有"塞回去就红"的对照。"""
    assert len(MECHANISM_OWNERS) >= 8, "机制表缩水 ⇒ a 退化成只看一处"
    assert len(FORBIDDEN_EVERYWHERE) >= 5
    assert len(FALSE_ROUTES) >= 3, "假派活表缩水 ⇒ b 退化成只看一句"
    assert len(ONE_PLACE) >= 4
    # 量到的对象数（不是空集）：
    measured = {role: sum(text.count(tok) for tok in MECHANISM_OWNERS)
                for role, text in prompts.items()}
    assert sum(measured.values()) >= 10, measured
    # 归属表里每个 token 至少有一个拥有者，且每个拥有者的面里都读得到。
    for token, owners in MECHANISM_OWNERS.items():
        assert owners, f"{token!r} 没有拥有者 ⇒ 这一格无法判归属"
        missing = [role for role in owners if prompts[role].count(token) == 0]
        assert not missing, (
            f"{token!r} 在拥有者 {missing} 的面里是 0 次 ⇒ 归属判据是空转")
