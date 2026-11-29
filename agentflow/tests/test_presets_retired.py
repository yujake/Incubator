# -*- coding: utf-8 -*-
"""预设机制退役之后的判据（2026-11-22，PRESETRETIRE）。

## 这一批退役了什么

`agentflow/presets/`（随包预设，只有 `a/` 一份）+ `presets.py`（发现 / 根优先级 /
挂载 / 复制式创作）+ `composition.py`（组装行名 → 注册函数）+ `agent_prompts` 里那条
挂载链（`role_preset` / `apply_preset` / `prompt_audit["preset"]`）。
业主裁定逐字：「presets 那条为什么单独做 A 不做别人，这肯定是陈旧东西，整合进它该在的地方」。

## 为什么原来的两条判据整批退役，而不是逐条改着留下

原 `tests/test_presets.py` 与 `tests/test_composition.py` 的每一条都以"机制存在"为前提
（发现优先级 / 坏预设不跳过 / 生成换代 / 复制式创作 / 行名解析 / 坏预设回落逐字节）。
对象被删掉之后，它们要么 import 不到、要么只剩"没有坏预设"这种对着空集的断言 ——
留着它们等于给一棵不存在的树守门。所以它们连同机制对象一起退役；这一条接手的是
"退役之后真正还需要守着的那几件事"。

## 这一条守什么（四件，逐件都有反真空或负控）

1. 机制真的没了：两个模块 import 不到、`agentflow/presets/` 不在盘上；
2. A 的那段正文没有跟着一起消失：它住在 `specs/a.py::SEARCH_STYLE`，由
   `agent_prompts.role_prompt_registry` 注册成 `A_SEARCH_STYLE` 段，仍然进 A 的提示词；
3. 只有 A 有这一段（别的角色段清单里没有它），且它仍落在"工具指引之后、证据契约之前"；
4. 反真空：改那个常量，A 的渲染必须跟着变 —— 证明这一段是活的引用，不是渲染时抄了一份。

## 为什么"逐字节不变"不在这条文件里

那一头由 `tests/test_agent_prompts.py::test_the_prompt_version_moves_with_the_sections`
的冻结摘要表守着（十一格 sha256）。退役这一笔的验收就是"十一格一格不变"，
而它对 A 尤其严：正文、段名、段号、顺序四样都得原样。
"""
from __future__ import annotations

import importlib
import pathlib

import pytest

from agentflow import agent_prompts as AP
from agentflow import schema as S
from agentflow.promptkit import SECTION_ORDERS
from agentflow.tools import ToolRegistry, build_registry

ROLES = (*S.ROLES, S.CONDUCTOR_ROLE)
#: 渲染用的固定事实（与 `tests/test_agent_prompts.py` 同一档；判据必须是确定性的）。
FACTS = {"task": "（判据：一件占位任务）", "workspace_root": "D:/x"}
PROJECT = pathlib.Path(__file__).resolve().parents[1]


@pytest.fixture()
def registry() -> ToolRegistry:
    return build_registry().registry


# ---------------------------------------------------------------- 1. 机制真的没了


def test_the_preset_mechanism_is_gone() -> None:
    """两个模块 import 不到、数据目录不在盘上。

    为什么值得一条：退役这种事的失败形态是"半个机制还活着"—— 例如模块删了、目录还在，
    下一个人以为那条路仍然可用，去改一份没有任何读者的 `preset.yml`。
    """
    for name in ("agentflow.presets", "agentflow.composition"):
        with pytest.raises(ImportError):
            importlib.import_module(name)
    assert not (PROJECT / "presets").exists(), (
        "`agentflow/presets/` 又回来了：预设的数据目录退役之后不许再落回来，"
        "写死的提示词正文住在 `specs/<role>.py`（A 的那一段是 `specs/a.py::SEARCH_STYLE`）")


# ---------------------------------------------------------------- 2. 正文还在


def test_a_search_style_is_registered_from_the_spec(registry: ToolRegistry) -> None:
    """A 的检索式教法仍然进提示词：正文来自 `specs/a.py::SEARCH_STYLE`，段名不变。

    A 那一头要看得见两件事：正文在（不然这一段静默消失），段名在（不然它在
    `prompt_audit["sections"]` 里失去位置，出问题时无从点名）。
    """
    from agentflow.specs import a as SPEC_A

    block = SPEC_A.SEARCH_STYLE
    assert block.strip(), "`specs/a.py::SEARCH_STYLE` 是空的 ⇒ 这条判据会退化成恒真"
    assert AP._A_SEARCH_STYLE is block, (
        "`agent_prompts` 手里那一份不是 `specs/a.py::SEARCH_STYLE` 本身 ⇒ 出现了第二份副本")
    text = AP.system_prompt("A", registry=registry, **FACTS)  # type: ignore[arg-type]
    assert block.strip() in text, "A 的检索式教法没进 A 的提示词"
    audit = AP.prompt_audit("A", registry=registry, **FACTS)  # type: ignore[arg-type]
    assert "A_SEARCH_STYLE" in audit["sections"], audit["sections"]


def test_the_prompt_audit_has_no_preset_readout(registry: ToolRegistry) -> None:
    """`prompt_audit["preset"]` 那一格跟着机制一起退役。

    为什么钉它：留一个恒为空壳的键，读数会看起来还在回答一个已经不存在的问题
    （"这一趟读的是哪一份预设组装文件"）。三态纪律：没有对象的那一格应当不存在，
    而不是恒报空。
    """
    audit = AP.prompt_audit("A", registry=registry, **FACTS)  # type: ignore[arg-type]
    assert "preset" not in audit, audit
    assert "preset_root" not in AP.role_prompt_registry.__code__.co_varnames, (
        "`role_prompt_registry` 又多了 `preset_root` 参数 ⇒ 预设那条路被接回来了")


# ---------------------------------------------------------------- 3. 只有 A 有


def test_only_a_carries_a_search_style(registry: ToolRegistry) -> None:
    """其余十个角色的段清单里没有 `A_SEARCH_STYLE` —— 教法只属于这一岗。

    为什么钉"只有 A"：这正是退役的起因（业主逐字「为什么单独做 A 不做别人」）。
    若哪天它被顺手注册给所有角色，这段"A 的检索式怎么给"会出现在 B/C/... 的提示词里
    —— 对它们是错的话，而任何别的读数都不会红。
    """
    for role in ROLES:
        audit = AP.prompt_audit(role, registry=registry, **FACTS)  # type: ignore[arg-type]
        has = "A_SEARCH_STYLE" in audit["sections"]
        assert has is (role == "A"), f"{role} 的段清单里 A_SEARCH_STYLE 的存在性是 {has}"


def test_the_section_sits_where_it_used_to(registry: ToolRegistry) -> None:
    """段号与相对位置不变：`SECTION_ORDERS["A_SEARCH_STYLE"]`，工具指引之后、证据契约之前。

    为什么值得一条：正文搬家的验收是"逐字节不变"，而逐字节这件事由冻结摘要把守；
    这一条把那个摘要为什么不变说清楚 —— 位置变了摘要也会变，所以位置本身要有读数。
    """
    assert SECTION_ORDERS["A_SEARCH_STYLE"] == 2000, SECTION_ORDERS["A_SEARCH_STYLE"]
    audit = AP.prompt_audit("A", registry=registry, **FACTS)  # type: ignore[arg-type]
    names = list(audit["sections"])
    at = names.index("A_SEARCH_STYLE")
    tools = [i for i, n in enumerate(names) if n.startswith("TOOL_")]
    assert tools, "段清单里一件 TOOL_* 段都没有 ⇒ 这条判据的参照物没了"
    assert max(tools) < at < names.index("EVIDENCE_CONTRACT"), (
        f"A_SEARCH_STYLE 的位置 {at} 不在工具指引与证据契约之间：{names}")


# ---------------------------------------------------------------- 4. 反真空


def test_the_section_is_a_live_reference(registry: ToolRegistry,
                                        monkeypatch: pytest.MonkeyPatch) -> None:
    """反负控：把那一份正文换掉，A 的渲染必须跟着变。

    为什么需要：上面几条都只读"渲染里有这段正文"，而"渲染时抄了一份副本"同样满足它们。
    换掉 `agent_prompts` 手里那一份之后渲染必须变，才说明它是活的引用。
    """
    before = AP.system_prompt("A", registry=registry, **FACTS)  # type: ignore[arg-type]
    probe = "（判据探针：这一句替换掉 A 的检索式教法）"
    monkeypatch.setattr(AP, "_A_SEARCH_STYLE", probe)
    after = AP.system_prompt("A", registry=registry, **FACTS)  # type: ignore[arg-type]
    assert after != before, "换掉了正文，A 的渲染却没变 ⇒ 那一段没有走这条引用"
    assert probe in after and probe not in before
