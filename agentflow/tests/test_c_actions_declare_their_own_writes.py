# -*- coding: utf-8 -*-
"""① 判据：C 的动作声明据实写（自写档 `write_own`）—— 声明 / 落盘 / 面三件事一起判。

## 病是什么（审计 `temp/audit-mabc/REPORT.md` §6 的 C-1）

C 的十个动作此前全声明 `side_effect="read"`，而其中六个在 ok 时立刻 `persist()`
写 `analysis_reports`（`gaps` 还写 `search_requests`）。声明与实现相反，且没有任何
判据会红 —— 因为读侧、收工门、网页证据面都不看这一格。

## 为什么不能直接把声明改成 `write_local`

`tools.base._role_surface` 对只读角色（C 在 `READ_ONLY_ROLES` 里）把
`side_effect in SIDE_EFFECTS_WRITE` 的工具剥掉。C 的八个 own-only 动作是装配期临时
包出来的（`agent_loop` 的 `own.<动作>`、声明里的副作用原样带过去），两处例外表
（`READONLY_CALL_EXCEPTIONS` / `UNIVERSAL_TOOLS`）都不收它们 ⇒ 改成 `write_local`
等于把 C 的动作面清空。所以新增一档「自写」：只写自己的产出，不进
`SIDE_EFFECTS_WRITE`。

## 四条（逐条带反真空）

| # | 判据 | 反真空 / 负控 |
|---|---|---|
| a | 六个写动作声明 `write_own`、四个纯读动作仍 `read` | 把任一格改回 ⇒ a 红（读的是 `capabilities` 的现算表） |
| b | 声明与实际落盘一致（在演示数据集上逐个动作真跑一次，比 `analysis_reports` / `search_requests` 的行数增量） | 把 `hottest` 声明改回 `read` ⇒ b 红（"声明缩水"）；把 `neighbors` 声明成 `write_own` ⇒ b 红（"声明夸大"） |
| c | 面不受影响的机器证明：`for_role("C")` 仍含 8 个 `own.*`；把六个写动作临时换回 `write_local` 重算 ⇒ 那六个 `own.*` 全被剥（8 → 2，剩两个纯读的）且 `call` 受控拒 | 它钉的正是"为什么不能直接写 `write_local`"（探针 `own_action_as_write_local` 那条读数） |
| d | 词表单一来源：`SIDE_EFFECTS_WRITE` 仍只有 `write_local`（新档不在写档里）；写档 ∪ 非写档 == `SIDE_EFFECTS`、两栏不相交、且新档真的在词表里 | 少登记一栏 / 把新档塞进写档 ⇒ d 红 |
"""

from __future__ import annotations

import dataclasses

import pytest

from agentflow import agent_c as AC
from agentflow import capabilities as C
from agentflow import tools as T
from agentflow.agent_loop import LlmBackend
from agentflow.conductor import LocalBackend
from agentflow.llmseam import LlmSeam
from agentflow.store import Store
from agentflow.tools import base as B
from agentflow.tools import build_registry

from demo_dataset_helper import build_demo

#: 会 `persist()` 落 `analysis_reports` 的六个动作（声明必须是「自写」）。
WRITE_ACTIONS = ("hottest", "paths", "cold", "gaps", "handle", "proof_chain")
#: 四个纯读动作（声明必须仍是 `read`）。
READ_ACTIONS = ("neighbors", "relations_between", "contradictions",
                "structural_duplicates")


@pytest.fixture()
def demo(tmp_path) -> Store:
    """演示数据集：10 概念 / 15 关系（`tests/demo_dataset_helper.py`）。"""
    return Store(build_demo(tmp_path / "demo"))


def _landed(store: Store) -> dict[str, tuple[bool, int, int]]:
    """在演示数据集上把 C 的十个动作各真跑一次，返回 `动作 -> (ok, 报告增量, 请求增量)`。

    为什么用真跑而不是读源码：这一格要判的是"声明与实际写盘一致"——源码里的
    `persist()` 调用点可能被条件包着（例如 `ok=False` 不落库），只有跑一遍才知道。
    `gaps` 带 `submit_requests=True`，把它的第二张写表（`search_requests`）也数进来。
    """
    c = AC.AgentC(store)
    calls = {
        "hottest": lambda: c.hottest(top_n=3, request="统计最热门的 3 个概念"),
        # 演示数据集的图节点是命题号（`0000` 群 / `0002` 域），不是标签。
        "paths": lambda: c.paths("0000", "0002"),
        "cold": lambda: c.cold(top_n=3, request="研究冷门概念"),
        "gaps": lambda: c.gaps(limit=3, request="完善关系图", submit_requests=True),
        "handle": lambda: c.handle("统计最热门的 5 个概念"),
        "proof_chain": lambda: c.proof_chain(target="群"),
        "neighbors": lambda: c.neighbors("群"),
        "relations_between": lambda: c.relations_between("群", "域"),
        "contradictions": lambda: c.contradictions(),
        "structural_duplicates": lambda: c.structural_duplicates(),
    }
    out: dict[str, tuple[bool, int, int]] = {}
    for action, fn in calls.items():
        before = (len(list(store.rows("analysis_reports"))),
                  len(list(store.rows("search_requests"))))
        rep = fn()
        after = (len(list(store.rows("analysis_reports"))),
                 len(list(store.rows("search_requests"))))
        out[action] = (bool(getattr(rep, "ok", True)),
                       after[0] - before[0], after[1] - before[1])
    return out


def _declaration_vs_landing_problems(actions, landed) -> list[str]:
    """b 的判据本体：逐动作比「声明说的」与「跑一遍落了几行」。

    判据按声明分叉，不按这张测试文件里写死的那两张名单 —— 于是把任一格改成
    另一端时，同一个函数会给出对端的那句话（这正是反真空要的）。两端都判：

    - 声明「自写」而一行都没落 ⇒ 「定义夸大」（模型照声明以为产出了，台账上什么都没有）；
    - 声明 `read` 而落了行 ⇒ 「定义缩水」（就是改前的病：写盘的声明成读）。
    """
    problems: list[str] = []
    by_name = {a.action: a for a in actions}
    for action in (*WRITE_ACTIONS, *READ_ACTIONS):
        spec = by_name.get(action)
        if spec is None:
            problems.append(f"{action}：动作表里没有它")
            continue
        ok, reports, requests = landed.get(action, (False, 0, 0))
        if not ok:
            problems.append(f"{action}：这一趟没跑成，判不了声明与落盘（不许折成通过）")
            continue
        rows = reports + (requests if action == "gaps" else 0)
        declared = str(spec.side_effect)
        if declared == "read":
            if rows != 0:
                problems.append(f"{action}：声明 read，却落了 {rows} 行（就是改前的病）")
        elif declared == "write_own":
            if rows <= 0:
                problems.append(f"{action}：声明自写，一行都没落（声明夸大）")
            if action not in WRITE_ACTIONS:
                problems.append(f"{action}：这个动作不落表，却声明成 write_own")
        else:
            problems.append(f"{action}：声明 {declared!r}，既不是 read 也不是 write_own")
    return problems


# ============================================================ a 声明说真


def test_a_the_six_writing_actions_declare_their_own_writes() -> None:
    """a：六个写动作声明 `write_own`，四个纯读动作仍是 `read`。"""
    for action in WRITE_ACTIONS:
        spec = C.find_action("C", action)
        assert spec is not None, action
        assert spec.side_effect == "write_own", (action, spec.side_effect)
    for action in READ_ACTIONS:
        spec = C.find_action("C", action)
        assert spec is not None, action
        assert spec.side_effect == "read", (action, spec.side_effect)


# ============================================================ b 声明 == 落盘


def test_b_the_declaration_matches_what_it_really_lands(demo: Store) -> None:
    """b 正控：每个动作跑一次，声明与 `analysis_reports` / `search_requests` 的增量一致。"""
    landed = _landed(demo)
    for action in WRITE_ACTIONS:
        ok, reports, _requests = landed[action]
        assert ok, (action, landed[action])
        assert reports >= 1, (action, landed[action])
    assert landed["gaps"][2] >= 1, f"gaps(submit_requests=True) 没落检索请求：{landed['gaps']}"
    problems = _declaration_vs_landing_problems(C.actions_for("C"), landed)
    assert problems == [], "\n".join(problems)


def test_b_anti_vacuum_a_shrunken_declaration_turns_the_judge_red(demo: Store) -> None:
    """b 反真空之一：把 `hottest` 的声明改回 `read` ⇒ 同一个判据函数必须报。"""
    landed = _landed(demo)
    doctored = tuple(
        dataclasses.replace(a, side_effect="read") if a.action == "hottest" else a
        for a in C.actions_for("C"))
    problems = _declaration_vs_landing_problems(doctored, landed)
    assert any("hottest" in p and "read" in p for p in problems), problems


def test_b_anti_vacuum_an_exaggerated_declaration_turns_the_judge_red(demo: Store) -> None:
    """b 反真空之二：把纯读的 `neighbors` 声明成 `write_own` ⇒ 同一个判据函数必须报。"""
    landed = _landed(demo)
    doctored = tuple(
        dataclasses.replace(a, side_effect="write_own") if a.action == "neighbors" else a
        for a in C.actions_for("C"))
    problems = _declaration_vs_landing_problems(doctored, landed)
    assert any("neighbors" in p and "一行都没落" in p for p in problems), problems


# ============================================================ c 面不受影响


def _backend_and_base(store: Store):
    """生产同一条装配路：内层确定性后端 + 完整注册表 + 这一趟的循环后端。"""
    c = AC.AgentC(store)
    inner = LocalBackend({"C": ("object", c)})
    inner.store = store
    base = build_registry(store=store, workspace_root=store.root).registry
    backend = LlmBackend(
        inner=inner, loops={}, session_root=store.root, store=store, sid="t",
        workspace_root=str(store.root), registry=base,
        seam_factory=lambda role: LlmSeam(
            role=role, session_root=store.root, gateway=None, price=(0.0, 0.0), sid="t"))
    return backend, base


def _own_names(scoped) -> list[str]:
    """注册表里装着的 `own.*`（`names()` 不看角色面，只列登记过的）。"""
    return sorted(n for n in scoped.names() if str(n).startswith("own."))


def _own_names_in_face(scoped, role: str = "C") -> list[str]:
    """这个角色在工具面上真拿得到的 `own.*`（判"面受不受影响"的读数）。"""
    face = {s.name for s in scoped.for_role(role)}
    return sorted(n for n in face if str(n).startswith("own."))


def test_c_the_readonly_face_keeps_the_own_actions(demo: Store) -> None:
    """c 正控：`write_own` 下 `for_role("C")` 含 8 个 `own.*`，且真能调一件。"""
    backend, base = _backend_and_base(demo)
    scoped = backend._registry_with_own_action(base, role="C", action="")
    own = _own_names(scoped)
    assert len(own) == 8, own
    in_face = _own_names_in_face(scoped)
    assert in_face == own, (
        f"这些 own.* 装上了却不在 C 的工具面上（只读剥离把自写档也吃了）："
        f"{sorted(set(own) - set(in_face))}")
    res = scoped.call("own.hottest", {"top_n": 3}, role="C")
    assert res.ok, res.error


def test_c_anti_vacuum_switching_to_write_local_empties_the_face(
    demo: Store, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """c 反真空（这就是"为什么不能直接写 write_local"的机器证明）。

    把六个写动作临时换回 `write_local` 再走同一条装配路 ⇒ 这六个 `own.*` 全被剥掉
    （面从 8 个降到 2 个；剩下那两个是纯读的 `contradictions` /
    `structural_duplicates`，它们本来就不该被剥 —— 提案里写"0 个 own.*"是按"八个
    都是写动作"估的，实际 C 的 8 个 own-only 动作里 6 写 2 读，所以读数写精确值）。

    另一半点名拒信：把同一件按 `write_local` 装进 C 的注册表，`call` 给出的是
    「只读角色」那句受控拒绝，而不是"工具不存在"。
    """
    backend, base = _backend_and_base(demo)
    original = C.find_action

    def _doctored(role, action):
        spec = original(role, action)
        if role == "C" and action in WRITE_ACTIONS and spec is not None:
            return dataclasses.replace(spec, side_effect="write_local")
        return spec

    monkeypatch.setattr(C, "find_action", _doctored)
    scoped = backend._registry_with_own_action(base, role="C", action="")
    in_face = _own_names_in_face(scoped)
    stripped = {n for n in in_face if n in {f"own.{a}" for a in WRITE_ACTIONS}}
    assert stripped == set(), f"换回 write_local 之后这六个写动作的 own.* 仍在面上：{sorted(stripped)}"
    assert in_face == ["own.contradictions", "own.structural_duplicates"], (
        f"面从 8 个 own.* 降到 2 个（只剩两个纯读动作），实际是 {in_face}")

    # 另一半：按 write_local 装一件 own 工具，调用期的拒信必须点名只读角色。
    doctored_spec = dataclasses.replace(
        original("C", "hottest"), side_effect="write_local")
    probe = base.scoped_to("C")
    probe.register(backend._own_action_tool(doctored_spec, "hottest", role="C"))
    refused = probe.call("own.hottest", {"top_n": 3}, role="C")
    assert refused.ok is False, refused
    assert "只读角色" in str(refused.error), refused.error


# ============================================================ d 词表单一来源


def test_d_the_vocabulary_has_one_source_and_the_new_tier_is_not_a_write() -> None:
    """d：写档仍只有 `write_local`；两栏二分；新档真的在同一份词表里。"""
    assert T.SIDE_EFFECTS_WRITE == ("write_local",), T.SIDE_EFFECTS_WRITE
    assert "write_own" not in T.SIDE_EFFECTS_WRITE, "新档进了写档 ⇒ C 的面会被剥"
    assert "write_own" in B.SIDE_EFFECTS, B.SIDE_EFFECTS
    assert "write_own" in B.EFFECT, B.EFFECT
    assert "write_own" in C.SIDE_EFFECTS, C.SIDE_EFFECTS

    writes = set(T.SIDE_EFFECTS_WRITE)
    non_writes = set(T._NON_WRITE_EFFECTS)
    assert not (writes & non_writes), sorted(writes & non_writes)
    assert writes | non_writes == set(B.SIDE_EFFECTS), (
        sorted(writes | non_writes), sorted(B.SIDE_EFFECTS))
    assert B.EFFECT == B.SIDE_EFFECTS, (B.EFFECT, B.SIDE_EFFECTS)
