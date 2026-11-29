# -*- coding: utf-8 -*-
"""判据：skills 在「系统内」（随提示词渲染），不在工作区（2026-11-22 业主裁定）。

## 裁定逐字

> 「skills 应该在系统内而非在工作区」。

改前：`agent_skills.materialize` 在开跑时把 50 份手册写成
`<工作区>/skills/<角色>/<slug>.md`，提示词里只印索引（路径 + 一句话 + 何时读），
角色用 `fs.read` 现读。工作区因此多一层框架材料，而"这一趟有没有写盘成功"
成了模型读不读得到手册的前提。

改后：手册正文由 `agent_skills.index_block(role)` 随前置提示词渲染；
`host._materialize_skills` 只留一条装配读数，一个字节都不写工作区。
`materialize` 仍保留给自检 / 导出显式调用（`tests/` 与运维要把正文摊到盘上时）。

## 三条判据（每条都带反真空）

| # | 判据 | 反真空 |
|---|---|---|
| a | 开跑后工作区不得出现 `skills/` | 手工塞一个 `skills/` ⇒ 同一个检查函数必须报 |
| b | 提示词里每一份手册的正文都在（逐角色、逐条、逐字） | 从副本里挖掉一句 ⇒ 同一个检查函数必须报 |
| c | 生产代码里没有 `agent_skills.materialize` 的调用点（它只写导出目录） | 同一扫描器喂一句真的调用 ⇒ 必须认出来 |

判据 a 走真装配路径（`host.build_role_registry`，与 `start` 同一个入口），
不是只调那个读数函数 —— 否则"别处又写了一次"看不见。
"""
from __future__ import annotations

import ast
import pathlib
import warnings

import pytest

from agentflow import agent_prompts as AP
from agentflow import agent_skills as AS
from agentflow import host
from agentflow import schema as S
from agentflow.store import Store
from agentflow.tools import build_registry

PROJECT = pathlib.Path(__file__).resolve().parents[1]
SRC = PROJECT / "src" / "agentflow"

#: 有自己一段提示词的角色（M 是 `CONDUCTOR_ROLE`，不在 `schema.ROLES` 里）。
PROMPT_ROLES: tuple[str, ...] = tuple(S.ROLES) + (S.CONDUCTOR_ROLE,)


# ============================================================ a. 工作区没有 skills/

def skills_dir_problems(workspace: pathlib.Path) -> list[str]:
    """工作区里"出现了 `skills/` 目录"这件事（空 = 没有）。

    做成纯函数是为了给反真空喂一个手工塞出来的目录：如果它连"目录在不在"
    都看不出来，判据 a 的绿就只是"没看"。"""
    skills = pathlib.Path(workspace) / AS.SKILLS_DIR
    if skills.exists():
        return [f"工作区里出现了 `skills/` 目录：{skills}（2026-11-22 裁定：skills 在系统内）"]
    return []


def test_a_a_starting_workspace_has_no_skills_directory(tmp_path: pathlib.Path) -> None:
    """a：真开跑入口（`wired_llm_conductor`，`start` 装配的就是它）不落 `skills/`。"""
    st = Store(tmp_path / "ws")
    st.init()
    wiring = host.wired_llm_conductor(st, session_root=st.root, sid="t",
                                      workspace_root=st.root)
    notes = list(wiring.get("notes") or [])
    assert skills_dir_problems(st.root) == [], skills_dir_problems(st.root)
    assert any("随提示词渲染" in n for n in notes), notes
    # 工作区确实被建起来了（不是"什么都没跑所以没有 skills/"）
    assert (st.root / "data").is_dir(), sorted(p.name for p in st.root.iterdir())


def test_a_the_negative_control_sees_a_manually_seeded_skills_dir(tmp_path: pathlib.Path) -> None:
    """反真空：手工塞一个 `skills/` ⇒ 同一个检查函数必须报（否则 a 是橡皮图章）。"""
    (tmp_path / AS.SKILLS_DIR).mkdir()
    assert skills_dir_problems(tmp_path) != [], "手工塞了 skills/，检查函数仍然说没有"


# ============================================================ b. 正文仍在提示词里

def manual_body_problems(role: str, text: str) -> list[str]:
    """某个角色渲染出来的提示词里缺哪几份手册的正文（空 = 全在）。"""
    missing = []
    for s in AS.skills_for(role):
        if s.body.strip() not in text:
            missing.append(s.slug)
    return missing


def test_b_every_manual_body_is_in_its_role_prompt() -> None:
    """b：逐角色、逐条，正文逐字在提示词里（2026-11-22 之后这是模型读手册的唯一入口）。"""
    reg = build_registry().registry
    checked = 0
    for role in PROMPT_ROLES:
        text = AP.system_prompt(role, registry=reg)
        missing = manual_body_problems(role, text)
        assert missing == [], f"{role} 的提示词里缺这些手册的正文：{missing}"
        assert AS.skills_for(role), f"{role} 一份 skill 都没有 ⇒ 这一格是空集"
        checked += len(AS.skills_for(role))
    # 反真空：真的过了每一岗的每一份（不是只渲染了一个角色）
    assert checked == sum(len(AS.skills_for(r)) for r in PROMPT_ROLES), checked


def test_b_the_negative_control_sees_a_cut_body() -> None:
    """反真空：从副本里挖掉一句 ⇒ 同一个检查函数必须点名那一份。"""
    role = "M"
    text = AP.system_prompt(role, registry=build_registry().registry)
    victim = AS.skills_for(role)[0]
    doctored = text.replace(victim.body.strip(), "（挖掉了）")
    assert doctored != text, "夹具没挖到正文 ⇒ 这条反真空是空转"
    assert manual_body_problems(role, doctored) == [victim.slug], \
        manual_body_problems(role, doctored)


# ============================================================ c. 没有生产调用点

def materialize_calls(tree: ast.AST) -> list[int]:
    """AST 里 `something.materialize(...)` 的行号（空 = 没有调用）。"""
    out: list[int] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if isinstance(func, ast.Attribute) and func.attr == "materialize":
            out.append(getattr(node, "lineno", 0))
    return out


def test_c_no_production_code_calls_materialize() -> None:
    """c：`src/` 里没有 `*.materialize(...)` 的调用点 ⇒ 生产路径不写工作区。

    允许的只有定义本身（`agent_skills.materialize`）。判据同时钉住"函数还在"
    —— 改法是"换入口"，不是"把导出能力删掉"。
    """
    assert callable(AS.materialize), "`agent_skills.materialize` 被删了（改法应换入口，不是删能力）"
    hits = {}
    for path in sorted(SRC.rglob("*.py")):
        with warnings.catch_warnings():
            # 源码里有历史字符串字面量带 `\d` 之类；那是既有写法，不是本判据要报的事。
            warnings.simplefilter("ignore", DeprecationWarning)
            tree = ast.parse(path.read_text(encoding="utf-8"))
        lines = materialize_calls(tree)
        if lines:
            hits[str(path.relative_to(PROJECT))] = lines
    assert not hits, f"生产代码里还有 materialize 调用点：{hits}"


def test_c_the_negative_control_sees_a_real_call() -> None:
    """反真空：同一扫描器喂一句真的调用 ⇒ 必须认出来。"""
    tree = ast.parse("agent_skills.materialize(store.root)\n")
    assert materialize_calls(tree) == [1], materialize_calls(tree)


def test_c_materialize_writes_only_where_it_is_explicitly_pointed(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """c 的第二半：显式调用 `materialize(root)` 只写 `root` 之下，不碰别处。"""
    monkeypatch.chdir(tmp_path)
    export = tmp_path / "export"
    export.mkdir()
    wrote = AS.materialize(export)
    assert wrote, "显式导出一份都没写"
    for path in export.rglob("*"):
        assert path.is_file() or path.is_dir()
    assert not (tmp_path / AS.SKILLS_DIR).exists(), "导出时写到了当前目录（root 之外）"
