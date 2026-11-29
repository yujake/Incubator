# -*- coding: utf-8 -*-
"""DUPTOOLS 判据：四组重复工具的唯一主入口 + 动作面 ↔ 工具面的逐字重复。

## 来源（两条审计读数，先复算再动手）

- `temp/audit-cross/REPORT.md` §横切二：四组同功能重复 ——
  `table.count` ↔ `table.list`（G2）、`graph.build` ↔ `graph.stats`（G3）、
  `lit.overlap_check` ↔ `search.dedup_check`（G8）、
  `clock.alarm_start` ↔ `clock.timer_start`（G9）。
- `temp/audit-ghv/REPORT.md` §6 第 6 条：同一个工具在动作面与工具面各印一遍，
  difflib 公共块 G 536 / H 224 / V 171 字，合计 931。

## 本批处置：(b) —— 四组都保留两件、教法收成「只在 … 时用（走主入口）」

为什么不取 (a)（从 `for_role` 摘掉）：四组的从件都在 10–11 个角色的工具面上，
摘一件会把每个角色的件数、逐角色面清单、`reg.call(...)` 的既有调用点一起改掉
（`tests/test_tools_graph_trace.py` / `test_universal_tools_are_for_everyone.py` /
`test_tools_returns_declaration.py` 都直接调它们）。审计自己的建议也是
「保留 handler 与 CLI 入口，只改教法」。所以四组各留一个主入口：
从件的 `scenario`（工具面三段格式的第二段，逐角色渲染）只许写成
「只在 … 时用它（… 走主入口）」这一种形态。

`read_usage.RETIRED_FROM_MODEL_FACE` 留着 (a) 的登记位（今天只登记了
`review.scan_text_integrity` —— FIXLEFT 的摘件）：
判据同时抓「按 (a) 摘掉并登记」与「登记了又塞回 `for_role`」两个方向。

## 判据与反真空（逐条都能红）

| 条 | 判什么 | 反真空 |
|---|---|---|
| a | 四组各恰好一个主入口：从件在每个面上都带「只在 …（主入口）」 | 把那一句改成"任何时候都能用" ⇒ 红 |
| b | 从件若登记为已摘，就不许再出现在 `for_role` 上 | 把从件塞回 `for_role` ⇒ 红 |
| c | 两件都仍可调（内部调用点没被打断），真跑一次 | 摘掉任一件 ⇒ 调用变 `role_denied` |
| d | G/H/V 的动作面只剩指针：与工具面的公共块 0 字 | 把完整描述塞回动作面 ⇒ 红 |
| e | 动作面 ↔ 工具面的逐字重复 | 同 d（反向：legacy 形态必须被 d 抓到） |
| f | 三岗总字数 ≤ 改前 −900（现算 before/after） | 指针退回旧形态 ⇒ 差值不足 ⇒ 红 |

零模型调用、零网络。时钟那两件只写临时工作区的 `out/clock`。
"""
from __future__ import annotations

import difflib
import pathlib
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Iterator

import pytest

from agentflow import agent_prompts as AP
from agentflow import capabilities as C
from agentflow import leanscope as LS
from agentflow import read_usage as RU
from agentflow import schema as S
from agentflow.store import Store
from agentflow.tools import build_registry

REPO = pathlib.Path(__file__).resolve().parents[1]

#: 审计 §6 第 6 条点名的三岗（动作面与工具面逐字重复的读数只在这三岗）。
POINTER_ROLES: tuple[str, ...] = ("G", "H", "V")

#: 全部角色（含主控）。从 `schema` 现算：手抄名单会让新角色自动漏过。
ALL_ROLES: tuple[str, ...] = tuple(S.ROLES) + (S.CONDUCTOR_ROLE,)

#: 动作面的段首句（`agent_prompts` 里那一行逐字）。
ACTION_HEAD = "你对外可被调用的动作"

#: 「逐字重复」的口径与 `temp/audit-ghv/p15_dupe.py` 一致：difflib 公共块 ≥ 30 字。
SHARED_MIN = 30

#: 三岗总字数的收口目标（业主给的：改后 ≤ 改前 − 900）。
CHAR_SAVING_TARGET = 900


@pytest.fixture(scope="module")
def env(tmp_path_factory: pytest.TempPathFactory) -> Iterator[dict[str, Any]]:
    """生产装配 + 空工作区（`strict=True`，与 `host.py` 那条装配同形）。

    Lean 必须开着（L 只在开档存在；`S.ROLES` 含 L，关档时那几个面的读数会真空）。
    """
    assert LS.lean_on() is True, (
        "这一套判据要 Lean 开着（L 只在开档存在）；套件基线见 conftest.py 导入期那行")
    root = tmp_path_factory.mktemp("duptools") / "ws"
    store = Store(root)
    store.init()
    build = build_registry(store=store, workspace_root=root, strict=True)
    yield {"root": root, "store": store, "registry": build.registry}


# ============================================================ 读数（现算，不缓存）
#
# 反真空要在 monkeypatch 之后重新渲染，所以这里刻意不缓存任何一份提示词 ——
# 缓存会让反真空读到改之前的那一份，判据就永远不会红。


def _face(reg: Any, role: str) -> set[str]:
    """某个角色实测的工具面（`for_role` 现算，不读声明）。"""
    return {str(spec.name) for spec in reg.for_role(role)}


def _render(env: dict[str, Any], role: str) -> str:
    """这个角色这一趟的整份渲染面（与生产同一个 `system_prompt` 口）。"""
    return AP.system_prompt(
        role, registry=env["registry"],
        toolchain_facts=AP.toolchain_facts_text(),
        toolchain_formal=AP.toolchain_formal_text(),
    )


def _tool_line(text: str, name: str) -> str:
    """工具面上那一行（空串 = 这一行不在）。"""
    prefix = f"- {name}："
    for line in text.splitlines():
        if line.startswith(prefix):
            return line
    return ""


def _tool_lines(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in text.splitlines():
        m = re.match(r"- ([a-z]+\.[a-z_]+)：", line)
        if m:
            out[m.group(1)] = line
    return out


def _action_lines(text: str) -> list[str]:
    """动作面的逐行（段首那句之后、第一个空行之前）。"""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if ACTION_HEAD in line:
            out: list[str] = []
            for nxt in lines[i + 1:]:
                if not nxt.strip():
                    break
                out.append(nxt)
            return out
    return []


def _shared_chars(a: str, b: str) -> int:
    """两行的逐字公共块字数（≥ `SHARED_MIN` 的块才计；同 p15 探针）。"""
    matcher = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return sum(block.size for block in matcher.get_matching_blocks()
               if block.size >= SHARED_MIN)


# ============================================================ a：每组只剩一个主入口


def _a_problems(env: dict[str, Any]) -> tuple[list[str], int]:
    """判据 a 的读数：`(问题清单, 逐 (组, 角色) 对数)`。"""
    problems: list[str] = []
    checked = 0
    groups = tuple(RU.AUDIT_GROUPS)
    secondaries = {secondary for _primary, secondary in groups}
    primaries = {primary for primary, _secondary in groups}
    for primary, secondary in groups:
        if primary == secondary:
            problems.append(f"{primary}：一组里主入口与从件是同一件")
        if primary in secondaries:
            problems.append(f"{primary}：主入口同时又是另一组的从件（每组不止一个入口）")
        if secondary in primaries:
            problems.append(f"{secondary}：从件同时又是另一组的主入口（每组不止一个入口）")
        retired = secondary in RU.RETIRED_FROM_MODEL_FACE
        seen = False
        for role in ALL_ROLES:
            face = _face(env["registry"], role)
            has_primary = primary in face
            has_secondary = secondary in face
            if not has_primary and not has_secondary:
                continue
            seen = True
            checked += 1
            if has_secondary and not has_primary:
                problems.append(
                    f"{role}：从件 {secondary} 在面上，而主入口 {primary} 不在 —— "
                    "模型只读得到从件，就没有「唯一主入口」可言")
                continue
            if not has_secondary:
                continue
            if retired:
                problems.append(
                    f"{role}：{secondary} 已登记在 RETIRED_FROM_MODEL_FACE 里，"
                    f"却仍出现在 for_role 上（登记了又塞回面上）")
                continue
            line = _tool_line(_render(env, role), secondary)
            if not line:
                problems.append(f"{role}/{secondary}：工具面上没有这一行")
                continue
            if "只在" not in line:
                problems.append(
                    f"{role}/{secondary}：教法里没有「只在 … 时用」（{line[:80]!r}）")
            if primary not in line:
                problems.append(
                    f"{role}/{secondary}：限定句没有点名主入口 {primary}（{line[:80]!r}）")
        if not seen:
            problems.append(
                f"{primary}/{secondary}：在 {len(ALL_ROLES)} 个角色面上都读不到 ⇒ 判据在空集上跑")
    return problems, checked


def test_a_each_group_leaves_exactly_one_main_entry(env: dict[str, Any]) -> None:
    """a：四组各只剩一个主入口（`for_role` 现算 + 工具面教法里那句「何时才用」）。"""
    problems, checked = _a_problems(env)
    assert checked >= 20, f"只数出 {checked} 个 (组, 角色) 对 ⇒ 判据在空集上跑（真空）"
    assert not problems, "四组没有各留一个主入口：\n" + "\n".join(problems)


def test_a2_every_group_member_is_declared_in_the_audit_table() -> None:
    """a2：四组就是审计点名的四组（主入口 / 从件逐对现读，不是抄一份名单）。"""
    expected = {
        ("table.list", "table.count"),
        ("graph.stats", "graph.build"),
        ("clock.timer_start", "clock.alarm_start"),
        ("search.dedup_check", "lit.overlap_check"),
    }
    assert set(RU.AUDIT_GROUPS) == expected, (
        f"审计 §横切二 的四组与产品声明不一致：{sorted(set(RU.AUDIT_GROUPS) ^ expected)}")


# ============================================================ b：反真空（两个方向）


def test_b1_anti_vacuum_broadening_the_secondary_turns_a_red(
    env: dict[str, Any], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """b1：把从件的「只在 …」换成"任何时候都能用" ⇒ a 必须红（否则 a 读的不是这一句）。"""
    secondary = "table.count"
    spec = env["registry"].get(secondary)
    import dataclasses

    monkeypatch.setitem(
        env["registry"]._specs, secondary,
        dataclasses.replace(spec, scenario="任何时候都能用它来数行。"))
    problems, _checked = _a_problems(env)
    assert any(secondary in p for p in problems), (
        "把 table.count 的限定句改成「任何时候都能用」之后 a 仍是绿的 ⇒ a 是真空通过")


def test_b2_anti_vacuum_putting_a_retired_tool_back_on_the_face_turns_a_red(
    env: dict[str, Any], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """b（原文）：把「已摘的那件」塞回 `for_role` ⇒ a 必须红。

    本批四组都取 (b)，没有一件真被摘；所以这里把从件登记成已摘（模拟 (a)），
    但它仍然在 `for_role` 上 —— 这正是"摘了又塞回去"的形态，必须被 a 抓到。
    """
    secondary = "graph.build"
    monkeypatch.setattr(RU, "RETIRED_FROM_MODEL_FACE",
                        frozenset(set(RU.RETIRED_FROM_MODEL_FACE) | {secondary}))
    problems, _checked = _a_problems(env)
    assert any("塞回" in p or "RETIRED_FROM_MODEL_FACE" in p for p in problems), (
        "登记为已摘、却仍在 for_role 上，a 仍绿 ⇒ b 没有守住「摘掉就真的不在面上」")


def test_b3_anti_vacuum_promoting_the_secondary_turns_a_red(
    env: dict[str, Any], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """b3：把从件当主入口（主从对调）⇒ a 必须红。"""
    swapped = tuple((secondary, primary) for primary, secondary in RU.AUDIT_GROUPS)
    monkeypatch.setattr(RU, "AUDIT_GROUPS", swapped)
    problems, _checked = _a_problems(env)
    assert problems, "主入口与从件对调之后 a 仍绿 ⇒ a 没有在判「谁是主入口」"


# ============================================================ c：内部调用不被打断


def test_c_group_members_are_still_callable_and_agree(env: dict[str, Any]) -> None:
    """c：四组的两件都仍可调（没有 `role_denied`），且主入口与从件给出同一件事。"""
    reg = env["registry"]

    counted = reg.call("table.count", role="C", table="statements")
    listed = reg.call("table.list", role="C", table="statements", limit=5)
    assert counted.ok and listed.ok, (counted.error, listed.error)
    assert counted.data == listed.data["total"], (
        f"table.count={counted.data} 与 table.list 的 total={listed.data['total']} 分家了")

    stats = reg.call("graph.stats", role="C", top_n=3)
    built = reg.call("graph.build", role="C")
    assert stats.ok and built.ok, (stats.error, built.error)
    # 两件的规模读数必须一致（审计 §横切二 G3：返回键 90% 相同）；差别只在
    # `stats` 多 `hot`、`build` 多 `built_from` —— 不是"两个口径"，是同一份摘要的两个投影。
    shared = set(built.data) & set(stats.data)
    assert {"concept_count", "relation_count", "isolated_concepts"} <= shared
    for key in sorted(shared):
        assert built.data[key] == stats.data[key], f"graph.build / graph.stats 的 {key} 分家了"
    assert "hot" in stats.data and "built_from" in built.data

    # 时钟两件要有台账号才叫得醒人（`to="self"` 从调用上下文取）；开一条顶层行当身份。
    from agentflow.conductor import Conductor, calling_as

    task_id = Conductor(env["store"]).open_top_level_run("C", "彩排")
    at = (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat()
    with calling_as(task_id, "C"):
        timer = reg.call("clock.timer_start", role="C", after_sec=60, reason="彩排")
        alarm = reg.call("clock.alarm_start", role="C", at=at, reason="彩排")
    assert timer.ok and alarm.ok, (timer.error, alarm.error)

    dedup = reg.call("search.dedup_check", role="A", title="彩排用的题名", doi="10.0000/dup")
    overlap = reg.call("lit.overlap_check", role="A", title="彩排用的题名", doi="10.0000/dup")
    assert dedup.ok and overlap.ok, (dedup.error, overlap.error)
    assert dedup.data["checked"] is True and overlap.data["checked"] is True


def test_c2_the_internal_caller_of_graph_build_still_works(env: dict[str, Any]) -> None:
    """c2：`agent_c/__main__.py` 那条内部调用点（`reg.call('graph.build')`）仍能跑。

    这条路径的形态是：`ToolRegistry(bound_role="C")` + `graph_tools.register(store=...)`
    + `reg.call("graph.build")`（`src/agentflow/agent_c/__main__.py:164-176`）。
    如实复制这条路真跑一次 —— 摘件若打断了内部调用，这里会拿到 `role_denied`。
    """
    src = (REPO / "src" / "agentflow" / "agent_c" / "__main__.py").read_text(encoding="utf-8")
    assert "reg.call('graph.build')" in src, (
        "agent_c 的自检里不再调 graph.build —— 内部调用点变了，这条判据要跟着改")

    from agentflow.tools import ToolRegistry
    from agentflow.tools import graph_tools

    reg = ToolRegistry(name="duptools-internal-caller")
    reg.bound_role = "C"  # 与 `agent_c/__main__.py:168` 同一条绑定
    graph_tools.register(reg, store=env["store"])
    out = reg.call("graph.build")
    assert out.ok, out.error
    assert "concept_count" in out.data


# ============================================================ d：动作面只剩指针


def _d_problems(env: dict[str, Any]) -> tuple[list[str], dict[str, int]]:
    """判据 d 的读数：`(问题清单, {角色: 动作面与工具面的逐字公共字数})`。"""
    problems: list[str] = []
    shared_by_role: dict[str, int] = {}
    for role in POINTER_ROLES:
        text = _render(env, role)
        tool_lines = _tool_lines(text)
        actions = _action_lines(text)
        declared = {spec.action for spec in C.actions_for(role)}
        seen = {line[2:].split("：", 1)[0] for line in actions}
        if seen != declared:
            problems.append(f"{role}：动作面漏了 {sorted(declared - seen)}、多了 {sorted(seen - declared)}")
        pointer_shared = 0
        total_shared = 0
        for line in actions:
            m = re.match(r"- ([a-z_]+)：(.*)$", line)
            if not m:
                problems.append(f"{role}：动作面有一行不是「- 短名：…」的形态：{line[:60]!r}")
                continue
            action, body = m.group(1), m.group(2)
            tool = AP.action_tool_name(role, action, env["registry"])
            if tool:
                if AP.ACTION_POINTER_MARK not in line:
                    problems.append(
                        f"{role}.{action}：工具面上有对应的一件 {tool!r}，动作面却不是指针：{line[:80]!r}")
                if "（必填" in line:
                    problems.append(
                        f"{role}.{action}：动作面还在印参数表（正文应当只在工具面）：{line[:80]!r}")
                target = tool_lines.get(tool)
                if not target:
                    problems.append(f"{role}.{action}：指针点到的 {tool!r} 不在工具面上")
                    continue
                shared = _shared_chars(target, line)
                pointer_shared += shared
                total_shared += shared
                if shared:
                    problems.append(
                        f"{role}.{action}：与工具面 {tool} 有 {shared} 字逐字重复（应当 0）")
                continue
            # 工具面上没有第二份（例如 G.render）：这一行是它唯一的描述，必须保留参数；
            # 但它的能力描述不许同时在工具面出现（那才是"同一段描述印两遍"）。
            cap = body.split("（必填")[0].strip()
            joined = "\n".join(tool_lines.values())
            if cap and cap in joined:
                problems.append(f"{role}.{action}：能力描述在别处（工具面）也印了一遍")
            if "（必填" not in line:
                problems.append(f"{role}.{action}：没有工具面那一份，本行又没写参数 —— 参数无处可读")
            total_shared += sum(_shared_chars(other, line) for other in tool_lines.values())
        shared_by_role[role] = total_shared
        if pointer_shared:
            problems.append(f"{role}：指针行与工具面还有 {pointer_shared} 字逐字重复")
        # 无工具件（今天只有 G.render）的参数键与某件工具的参数键碰巧同形，按同一条
        # ≥30 字口径最多只该剩这一处；多出来就说明有工具件的正文又抄回动作面了。
        if total_shared > SHARED_MIN:
            problems.append(
                f"{role}：动作面与工具面共有 {total_shared} 字逐字重复（上限 {SHARED_MIN}，"
                "只留给无工具件的参数同形巧合）")
    return problems, shared_by_role


@pytest.mark.parametrize("role", POINTER_ROLES)
def test_d_action_face_carries_no_duplicate_description(
    env: dict[str, Any], role: str,
) -> None:
    """d：G/H/V 逐岗 —— 动作面只剩「短名 + 同名工具即上表那件」，与工具面 0 字逐字重复。"""
    problems, shared = _d_problems(env)
    assert role in shared, f"{role} 没有读数 ⇒ 判据在空集上跑"
    assert not problems, "\n".join(problems)


def test_d2_action_pointer_names_resolve_on_the_same_face(env: dict[str, Any]) -> None:
    """d2：指针点到的工具名必须真的在同一份渲染面的工具面上（不是凭空写的）。"""
    problems: list[str] = []
    for role in POINTER_ROLES:
        text = _render(env, role)
        names = set(_tool_lines(text))
        for line in _action_lines(text):
            action = line[2:].split("：", 1)[0]
            tool = AP.action_tool_name(role, action, env["registry"])
            if tool and tool not in names:
                problems.append(f"{role}.{action}：指针点到的 {tool} 不在工具面上")
            if tool and (role, action) in AP.ACTION_TOOL_RENAMES and tool not in line:
                problems.append(f"{role}.{action}：短名不同，指针里却没点名 {tool}")
    assert not problems, "\n".join(problems)


# ============================================================ e：反真空（把正文塞回去）


def _legacy_actions_lines(role: str, registry: Any = None) -> list[str]:
    """改前的动作面形态（逐字复刻 `agent_prompts.actions_lines` 的旧实现）。"""
    out: list[str] = []
    for spec in C.actions_for(role):
        returns = f"；产出：{spec.returns}" if spec.returns else ""
        seams = tuple(p for (r, a, p) in C.PARAM_SEAMS if (r, a) == (role, spec.action))
        out.append(f"- {spec.action}：{spec.summary}"
                   f"{AP._params_hint(spec, drop=seams)}；"
                   f"副作用 {spec.side_effect}{returns}")
    return out


def test_e_anti_vacuum_putting_the_full_description_back_turns_d_red(
    env: dict[str, Any], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """e：把完整描述塞回动作面（= 改前的 `actions_lines`）⇒ d 必须红。"""
    monkeypatch.setattr(AP, "actions_lines", _legacy_actions_lines)
    problems, _shared = _d_problems(env)
    assert any("逐字重复" in p or "不是指针" in p for p in problems), (
        "把改前的完整描述塞回动作面之后 d 仍是绿的 ⇒ d 是真空通过")


# ============================================================ f：字数表


def _three_role_chars(env: dict[str, Any]) -> dict[str, int]:
    return {role: len(_render(env, role)) for role in POINTER_ROLES}


def test_f_three_roles_shrink_by_at_least_900_chars(
    env: dict[str, Any], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """f：三岗总字数 ≤ 改前 − 900（现算 before/after，不在测试里抄死数字）。"""
    after = _three_role_chars(env)
    monkeypatch.setattr(AP, "actions_lines", _legacy_actions_lines)
    before = _three_role_chars(env)
    monkeypatch.undo()
    saved = sum(before.values()) - sum(after.values())
    assert saved >= CHAR_SAVING_TARGET, (
        f"三岗合计只省了 {saved} 字（要求 ≥ {CHAR_SAVING_TARGET}）："
        f"before={before} after={after}")


# ============================================================ g / h：声明层


def test_g_the_secondary_scenario_is_the_pinned_only_when_sentence(env: dict[str, Any]) -> None:
    """g：四组的从件在声明层的 `scenario` 就是「只在 …（主入口）」那一句。

    与 a 的分工：a 读渲染面（真的到了模型眼前），这一条读声明（改的人改的是这里）。
    """
    problems: list[str] = []
    for primary, secondary in RU.AUDIT_GROUPS:
        spec = env["registry"].get(secondary)
        scenario = str(getattr(spec, "scenario", "") or "")
        if "只在" not in scenario:
            problems.append(f"{secondary}：scenario 没有「只在」（{scenario!r}）")
        if primary not in scenario:
            problems.append(f"{secondary}：scenario 没点名主入口 {primary}（{scenario!r}）")
    assert not problems, "\n".join(problems)


def test_h_retired_set_is_honoured_on_every_face(env: dict[str, Any]) -> None:
    """h：`RETIRED_FROM_MODEL_FACE` 里的名字不许出现在任何角色的 `for_role` 上。

    今天这张表是空集（四组都取 (b)）⇒ 这一条是给 (a) 留的守卫；b2 是它的反真空。
    """
    leaked: list[str] = []
    for name in sorted(RU.RETIRED_FROM_MODEL_FACE):
        for role in ALL_ROLES:
            if name in _face(env["registry"], role):
                leaked.append(f"{role}/{name}")
    assert not leaked, f"这些已登记从模型面摘掉的件还在 for_role 上：{leaked}"


def test_i_read_usage_qualifiers_still_name_the_primary_for_overlapping_groups() -> None:
    """i：`read_usage.GROUPS` 里与本批四组重合的那三组，限定句仍点名主入口。

    第四组（clock）不在 `READ_USAGE`（它有 400 字预算，D/F/H 已 383–396 字），
    教法落在工具面的 `scenario`（见 a / g）。
    """
    groups = {(primary, secondary): qual for primary, secondary, qual in RU.GROUPS}
    problems: list[str] = []
    for primary, secondary in RU.AUDIT_GROUPS:
        qual = groups.get((primary, secondary))
        if qual is None:
            continue
        if "只在" not in qual:
            problems.append(f"{secondary}：READ_USAGE 的限定句没有「只在」")
        if primary not in qual:
            problems.append(f"{secondary}：READ_USAGE 的限定句没点名 {primary}")
    assert not problems, "\n".join(problems)
