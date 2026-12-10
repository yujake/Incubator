# -*- coding: utf-8 -*-
"""判据：顶层 G 的"可推进的动作"必须与工具面一致，且 H 复审环有一条能走通的路。

## 缺陷现场（审计 `temp/audit-fg/REPORT.md` §三①，逐字）

    渲染面用声明面印"可推进的动作 7 个"，用工具面印可读/可改；
    出口给的 conductor.summon 是 roles=("M",)，而顶层 G 没有父任务、也没有 G→G 边
    ⇒ run-agent G 下 H 复审环闭不上。

改前读数（`agent_prompts.py`）：`:1776-1778` 的可读/可改用 `_specs_for`（工具面），
`:1779` 的 `acts` 用 `C.actions_for`（声明面）⇒ 同一屏两个口径。顶层 G 的工具面上
没有 `revise` / `refresh_markdown` / `render`（它们只在被 M 派活的子 G 上以 `own.*`
出现）⇒ 模型读到 7 件、实际只有 4 件，照着广告写只会撞受控拒。

## 这一份钉什么

| # | 判据 | 反真空 |
|---|---|---|
| a | 正控：G 渲染面的「可推进的动作 N 个：…」逐名等于工具面可用的那几件（用产品自己的 `action_tool_name` 现算），且 N=4 | a2：把 `_face_actions` 打桩回"照声明面全印" ⇒ 同一个读法必红 |
| b | 边界：子 G 的注册表里有 `own.revise` / `own.refresh_markdown` / `own.render` ⇒ 同一行必须回到 7 件（收窄只针对"本趟没有它们的工具"这一档） | —— |
| c | H 复审环的正路逐字在渲染面里：两条（重出一份新稿送 H / 交 M 派子 G 改同一份 doc_id）+ "不许说成已经改好" | c2：把那段教法从渲染文本里摘掉 ⇒ 同一个读法必红 |

零模型：只渲染 `system_prompt` 与算工具面。
"""
from __future__ import annotations

import pathlib
import re
import sys

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import conftest  # noqa: E402

from agentflow import agent_prompts as AP  # noqa: E402
from agentflow import capabilities as C  # noqa: E402
from agentflow import specs as SP  # noqa: E402
from agentflow.specs import g as GSPEC  # noqa: E402
from agentflow.tools import build_registry  # noqa: E402
from agentflow.tools.base import ToolRegistry, ToolSpec  # noqa: E402

REGISTRY = build_registry().registry

#: 「可推进的动作 N 个：a、b、…」那一行（`faculties_text` 的唯一形态）。
ACTS_LINE = re.compile(r"可推进的动作 (\d+) 个：([^\n（]*)")

#: 顶层 G 工具面上真有的四件写作动作（与 `specs/g.py` 的 ACTIONS 前四件同名）。
TOP_LEVEL_G_WRITING = {"compose_claim", "register_dependency", "build_document",
                       "write_mapping"}

#: H 复审环那一段的锚点（缺一条就是"没写清怎么走"）。
H_ROUTE_NEEDLES: tuple[str, ...] = (
    "**顶层 G 的 H 复审环怎么走**",
    "`doc.build_document`",
    "新 `doc_id`",
    "派 H 复审这一份",
    "`message`",
    "M 下一趟派一个带 `own.revise` 的子 G",
    "已交 M 排队改同一份 doc_id",
    "重出一份新稿不是改好同一份稿",
)


def _prompt(role: str = "G", registry: ToolRegistry = REGISTRY) -> str:
    return AP.system_prompt(role, registry=registry, task="把稿子写完",
                            workspace_root="D:/x")


def _advertised(text: str) -> tuple[int, set[str]]:
    """渲染面那一行的 (个数, 逐名集合)；读不到就当场失败（不许静默跳过）。"""
    hit = ACTS_LINE.search(str(text or ""))
    assert hit is not None, "G 的渲染面里读不到「可推进的动作 N 个」那一行"
    names = {one.strip() for one in hit.group(2).split("、") if one.strip()}
    assert names, hit.group(0)
    return int(hit.group(1)), names


def _tool_face_actions(role: str = "G",
                       registry: ToolRegistry = REGISTRY) -> set[str]:
    """工具面可用：产品自己的 `action_tool_name` 说它在本趟有同名工具。"""
    return {a.action for a in C.actions_for(role)
            if AP.action_tool_name(role, a.action, registry)}


# ============================================================ a 正控：广告 == 工具面
def test_a_the_advertised_actions_are_the_tool_face_actions() -> None:
    """a：G 的「可推进的动作」逐名等于工具面可用的那几件，且 N=4。"""
    text = _prompt()
    count, names = _advertised(text)
    available = _tool_face_actions()
    assert available == TOP_LEVEL_G_WRITING, available
    assert names == available, (names, available)
    assert count == len(available) == 4, (count, available)

    # 被收窄掉的那三件必须有一句说明（静默删掉 = 谜），且工具面上确实没有它们。
    for action in ("revise", "refresh_markdown", "render"):
        assert action in text, action
        assert AP.action_tool_name("G", action, REGISTRY) == "", action
    assert "`own.*`" in text, text[:200]


def test_a2_printing_the_declaration_again_turns_the_reader_red(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """a2 反真空：`_face_actions` 打桩回改前形态（照声明面全印）⇒ a 的读法必红。"""
    real = AP._face_actions

    def declaration_only(role: str, acts, registry):  # noqa: ANN001
        return list(real(role, acts, registry)[0]) + list(real(role, acts, registry)[1]), []

    monkeypatch.setattr(AP, "_face_actions", declaration_only)
    count, names = _advertised(_prompt())
    assert count == 7, count
    assert names != _tool_face_actions(), (
        "广告与工具面对上了 ⇒ a 的读数不是 `_face_actions` 给的")


# ============================================================ b 子 G 仍是 7 件
def test_b_a_dispatched_child_g_still_advertises_all_seven() -> None:
    """b：子 G 的注册表带 `own.revise` / `own.refresh_markdown` / `own.render` ⇒ 回到 7 件。"""
    reg = ToolRegistry(name="G:own")
    for one in GSPEC.SPEC.actions:
        if one.action in ("revise", "refresh_markdown", "render"):
            reg.register(ToolSpec(
                name=f"own.{one.action}", summary=f"做我自己的那个动作（G.{one.action}）",
                params=dict(one.params or {"type": "object", "properties": {}}),
                handler=lambda **_kw: {}, side_effect=str(one.side_effect), roles=("G",)))
    # 基础面也要有（`faculties_text` 拿的是整个注册表）。
    for name in REGISTRY.names():
        reg.register(REGISTRY.get(name))
    count, names = _advertised(_prompt("G", reg))
    assert count == 7, (count, names)
    assert {"revise", "refresh_markdown", "render"} <= names, names
    assert "只在被 M 派活的子 G 上以 `own.*` 出现" not in _prompt("G", reg), \
        "子 G 拿得到那三件，就不该再写「本趟没有它们」"


# ============================================================ c H 复审环的正路
def test_c_the_top_level_review_route_is_written_down() -> None:
    """c：两条可执行的路 + 一句"不许说成已经改好"都在渲染面里。"""
    text = _prompt()
    missing = [needle for needle in H_ROUTE_NEEDLES if needle not in text]
    assert missing == [], f"G 的渲染面缺 H 复审环的这几处锚点：{missing}"


def test_c2_without_the_route_the_reader_is_red() -> None:
    """c2 反真空：把那段教法从渲染文本里摘掉 ⇒ 同一个读法必红。

    为什么在渲染文本上摘、而不是 monkeypatch `TOP_LEVEL_REVIEW_ROUTE`：那一段在
    import 期已经拼进 `policy` 元组，改模块属性不会重算 `SPEC`；在渲染面上摘掉的正是
    模型读到的那一段，证明那几条锚点不是别处散文顺带满足的。
    """
    text = _prompt()
    assert GSPEC.TOP_LEVEL_REVIEW_ROUTE in text, "夹具前提：那一段真的在渲染面里"
    stripped = text.replace(GSPEC.TOP_LEVEL_REVIEW_ROUTE, "")
    missing = [needle for needle in H_ROUTE_NEEDLES if needle not in stripped]
    assert missing, "摘掉教法之后读法仍全齐 ⇒ c 的读法不是这条教法给的"
