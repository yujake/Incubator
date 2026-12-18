# -*- coding: utf-8 -*-
"""判据（2026-12-18，L4）：常用动作的渲染行上挂着“先看哪本手册”的指针。

## 这一份钉什么

根因（L4 调查）：`Skill.actions` 只是 `validate()` 的核对表，`index_block` 不印它；
动作表 / 工具行 / 动作返回都没有“这个动作对应哪本手册”。所以常用动作执行时，模型
只能从 25% 体量的 `SKILLS_INDEX` 里自己想起哪一本。

本笔加 `agent_skills.ACTION_SKILL_POINTERS` + `pointers_for_action()`（显式表，≤3 本/动作），
`agent_prompts.actions_lines` / `_action_pointer_line` 把 title 挂到动作行上；这里钉：

- a：表里每一条（动作 → 手册）都真的出现在该角色渲染出的动作行里（`《title》`）；
- b：常用动作保底有指针（`B.register_statement` / `B.ingest_manuscript` / `F.step` /
  `E.run_experiment` / `G.build_document` / `G.write_mapping` / `G.revise` / `H.review` /
  `V.verify_proof` 等），且不含 `.md` / `skills/` 这种路径（指针只写 title，正文在 SKILLS_INDEX）；
- c：未知动作 / 别的角色的动作不产生指针（不猜）；
- d：`validate()` 绿；往表里塞假 slug / 动作不写在那本手册 actions 里的 slug / 不存在的动作 ⇒
  `validate()` 必须报出来（表不能写假绑定）；
- e：反真空 —— 从 `ACTION_SKILL_POINTERS` 删掉一条 ⇒ 那行上的 `《title》` 消失。

指针是在渲染时从表里读的（不是把 title 硬编码进 summary），所以 e 用 monkeypatch 表
即可证明“表在、指针在；表不在、指针不在”。
"""
from __future__ import annotations

import pathlib
import sys

import pytest

SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from agentflow import agent_prompts as AP       # noqa: E402
from agentflow import agent_skills as AS        # noqa: E402
from agentflow import capabilities as C         # noqa: E402
from agentflow.tools import build_registry      # noqa: E402

#: 现在有指针的常用动作（L4 §3.2 A1 的常用动作面；少了哪条，判据要先把表补上）。
HOT_ACTIONS: tuple[str, ...] = (
    "A.search_literature",
    "B.register_statement",
    "B.ingest_manuscript",
    "B.land_manuscript",
    "B.open_polish_copy",
    "C.gaps",
    "C.proof_chain",
    "D.propose_question",
    "D.assess",
    "E.run_experiment",
    "F.create_plan",
    "F.step",
    "G.build_document",
    "G.write_mapping",
    "G.revise",
    "H.review",
    "V.verify_proof",
)


def _action_line(lines: list[str], action: str) -> str:
    """动作面里 `- <action>：…` 那一行（空串 = 这一行不在）。"""
    prefix = f"- {action}："
    for line in lines:
        if line.startswith(prefix):
            return line
    return ""


def _titles(role: str, action: str) -> tuple[str, ...]:
    return tuple(s.title for s in AS.pointers_for_action(role, action))


@pytest.fixture(scope="module")
def registry():
    return build_registry().registry


@pytest.fixture(scope="module")
def prompts(registry) -> dict[str, str]:
    roles = sorted({key.split(".", 1)[0] for key in AS.ACTION_SKILL_POINTERS})
    return {role: AP.system_prompt(role, registry=registry) for role in roles}


# ============================================================ a：表 → 渲染行
def test_a_every_pointer_is_on_the_rendered_action_line(
    registry, prompts: dict[str, str],
) -> None:
    """a：`ACTION_SKILL_POINTERS` 每条都落在该角色的动作行与整份渲染面上。"""
    assert AS.ACTION_SKILL_POINTERS, "指针表是空的 —— 判据在扫空集"
    problems: list[str] = []
    for key, slugs in AS.ACTION_SKILL_POINTERS.items():
        role, _, action = key.partition(".")
        assert slugs, f"{key} 没有指到任何手册"
        line = _action_line(AP.actions_lines(role, registry), action)
        if not line:
            problems.append(f"{role}.{action}：动作面里找不到这一行")
            continue
        for skill in AS.pointers_for_action(role, action):
            title = skill.title
            if f"《{title}》" not in line:
                problems.append(f"{role}.{action}：动作行上没有手册《{title}》的指针")
            if f"《{title}》" not in prompts.get(role, ""):
                problems.append(f"{role}.{action}：整份提示词里没有手册《{title}》的指针")
        pointer = line.split("；手册：", 1)[1] if "；手册：" in line else ""
        if ".md" in pointer or "skills/" in pointer:
            problems.append(f"{role}.{action}：指针里带了路径（只允许 title）：{pointer!r}")
        if "；手册：" not in line:
            problems.append(f"{role}.{action}：动作行上没有「；手册：」这一格")
    assert not problems, "\n".join(problems)


# ============================================================ b：常用动作保底
def test_b_hot_actions_have_at_least_one_pointer(registry) -> None:
    """b：常用动作保底有指针；而且每一条 title 都真属于这一岗可读的手册。"""
    problems: list[str] = []
    for key in HOT_ACTIONS:
        role, _, action = key.partition(".")
        assert role and action, key
        assert C.find_action(role, action) is not None, f"{key} 不是真动作 —— 表要跟着动作表改"
        skills = AS.pointers_for_action(role, action)
        if not skills:
            problems.append(f"{key}：没有指针（常用动作必须挂上相关手册）")
            continue
        readable = {s.slug for s in AS.skills_for(role)}
        for s in skills:
            if s.slug not in readable:
                problems.append(f"{key}：指针指到 {s.slug!r}，它不在 {role} 可读的手册里")
            if key not in s.actions:
                problems.append(f"{key}：{s.slug!r} 的 actions 没登记这个动作（假绑定）")
        line = _action_line(AP.actions_lines(role, registry), action)
        for s in skills:
            if f"《{s.title}》" not in line:
                problems.append(f"{key}：动作行缺《{s.title}》")
    assert not problems, "\n".join(problems)


# ============================================================ c：不猜
def test_c_unknown_or_other_role_actions_get_no_pointer() -> None:
    """c：不是表里的动作（含别的角色的同名动作）⇒ 空元组，不产生指针。"""
    assert AS.pointers_for_action("A", "no_such_action") == ()
    assert AS.pointers_for_action("A", "register_statement") == ()   # B 的动作，不给 A
    assert AS.pointers_for_action("B", "build_document") == ()        # G 的动作，不给 B
    assert AS.pointers_for_action("F", "verify_proof") == ()          # V 的动作，不给 F
    assert AS.pointers_for_action("M", "step") == ()                  # M 没有动作
    assert C.find_action("M", "step") is None


# ============================================================ d：validate 有牙
def test_d_validate_is_green_and_catches_fake_pointers(monkeypatch: pytest.MonkeyPatch) -> None:
    """d：`validate()` 绿；假 slug / 没登记该动作的 slug / 不存在的动作 ⇒ 必须报。"""
    assert AS.validate() == [], "当前 skills/指针表不过 validate()"

    # 假 slug（不在该角色可读的手册里）
    monkeypatch.setitem(AS.ACTION_SKILL_POINTERS, "F.step", ("不存在的手册",))
    problems = AS.validate()
    assert any("F.step" in p and "不存在的手册" in p for p in problems), problems

    # 真 slug 但那一本没登记这个动作（跨岗手册：A 的「检索」不在 F 可读里；改用 shared 的
    # 「研究闭环-假设尝试核验改进」——它在 F 可读里，但 actions 没登记 F.step）
    monkeypatch.setitem(AS.ACTION_SKILL_POINTERS, "F.step", ("研究闭环-假设尝试核验改进",))
    problems = AS.validate()
    assert any("F.step" in p and "研究闭环" in p for p in problems), problems

    # 不存在的动作
    monkeypatch.setitem(AS.ACTION_SKILL_POINTERS, "F.no_such_action", ("推进-中间成果一处一条",))
    problems = AS.validate()
    assert any("F.no_such_action" in p for p in problems), problems

    # 空 slug 列表
    monkeypatch.setitem(AS.ACTION_SKILL_POINTERS, "F.create_plan", ())
    problems = AS.validate()
    assert any("F.create_plan" in p for p in problems), problems

    monkeypatch.undo()
    assert AS.validate() == [], "undo 之后 validate 应该回绿"


# ============================================================ e：反真空
def test_e_removing_a_row_from_the_table_removes_the_pointer(
    registry, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """e：删掉 `F.step` 那一行 ⇒ 动作行上的《…》指针必须消失（反真空）。"""
    before = _action_line(AP.actions_lines("F", registry), "step")
    wanted = tuple(f"《{t}》" for t in _titles("F", "step"))
    assert wanted and all(w in before for w in wanted), (wanted, before[-160:])

    monkeypatch.delitem(AS.ACTION_SKILL_POINTERS, "F.step")
    after = _action_line(AP.actions_lines("F", registry), "step")
    for title in wanted:
        assert title not in after, f"表里删了 F.step 之后 {title} 还在动作行上"
    assert "；手册：" not in after, after[-160:]
    # 别的动作不受影响（不是把整张表端掉）
    still = _action_line(AP.actions_lines("F", registry), "create_plan")
    assert "；手册：" in still, still[-160:]
