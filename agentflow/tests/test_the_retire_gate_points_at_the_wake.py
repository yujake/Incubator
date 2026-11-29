# -*- coding: utf-8 -*-
"""旧口径清理（F）：block 项的"出口"只许指到唤醒，不许再指到 ack / 作废。

## 这一份钉住的是什么

2026-10-29 之前，工具面与能力层的三处措辞把 block 项的出路指向了走不通的门：

```text
旧：销号前置 ... 先把那些项逐条处置掉再来销            （conductor.retire_child 描述）
旧：先用 `conductor.ack` 把已办的那些确认掉             （板项闸的拒信）
旧：—— 先用 `conductor.ack` 把它们收口                 （级联销号的拒信）
旧：`block` 今天没有写入者，它的四条出边一律 back        （ITEM_MOVES 的注释）
```

前三条错在两个地方，两个都实测过（temp 里的探针读数，见那次提交的信息）：
- 收件人自己对一条 block 板项 ack ⇒ 状态机拒（`state_error`："已经到过 'block'
  （不许倒退或重复迁移）"）—— ack 这条路对 block 行根本走不通；
- 父替收件人 ack ⇒ `not_yours`（只有收件人自己能确认）—— 所以"让父去 ack"是
  一条双重走不通的建议。
第四条是事实错误：`stopctl.block_remaining_tasks` 从 2026-10-13 起就在写 block
（status 与名下板项一起翻），而 2026-10-29 起 `wake_blocked` 又用直写把它翻回 queued。

## 2026-11-23（B2FIX-REF）：按 2026-11-22 的新工具面结构重钉（不是放宽）

业主 2026-11-22 指令（TOOLFACE-CLEAN，逐字）：「角色不需要知道工具的具体实现，只需要
知道工具能干什么以及怎么用工具，具体实现的描述仅可保留在代码注释」。三件工具的
summary 里那些逐句指路（"block 项先 `conductor.wake_blocked`"）与内部开关
（`revoke=False`）都属于"实现/内部接线"，已按该指令整段搬进 handler 的代码注释；
模型面只剩三段（能力 / 场景 / 例 + 代码），所有工具的目录一起进 M 的提示词。

所以这一份判据按新结构分两层钉（口径没有丢，只是跟着文本搬家）：

1. 模型面：M 的工具目录（`agent_prompts.tools_lines("M", …)`，即提示词里渲染的
   那一份）上必须有 `conductor.wake_blocked` 这一件 —— block 项的出路在模型面上仍然
   可达。把那一行拿掉 ⇒ 必红（负控在用例里）。
2. 实现面（原 summary 的搬家落点，handler 的 docstring）：三处措辞仍不许把 block
   项指到 ack / 作废，且必须点到 `conductor.wake_blocked`；`conductor.void_items` 的
   两档（`revoke` 档由权限定 / `revoke=False` 旧档叫不醒）仍逐针可查。
3. 模型面的事实那一半：`conductor.ack` 的 summary 仍要写"block 项要先唤醒"
   （模型读 ack 那一行时就知道 block 行不能直接 ack）；状态机 `("block","done")` 仍是
   `back`，而 `Conductor` 源码里仍写着 `wake_blocked` 这条唯一出口。

## 反真空（三条）

1. 同一套检查函数喂进旧文必须报出来 —— 否则它只是"字符串恰好不在了"；
2. 把 `conductor.wake_blocked` 那一行从模型目录里拿掉 ⇒ `_catalog_problems` 必红；
3. `ITEM_MOVES` 的那一格事实必须仍然成立（`("block","done")` 是 `back`）——
   判据守的是"状态机没有出边、外面的路是唤醒"，不是"改了几句漂亮话"。
"""

from __future__ import annotations

import functools
import inspect
from typing import Iterable

from agentflow import agent_prompts as AP
from agentflow.conductor import Conductor
from agentflow.tools import build_registry
from agentflow.tools import conductor_tools as CT

#: 那条唯一的出路（模型目录里有它、实现面的三处措辞也必须点到它）。
WAKE = "conductor.wake_blocked"

#: 作废那一档的两档口径（业主 2026-11-06 裁定 ①）：每一档是一组必须同时出现的针。
#: `revoke` 档的正当性是权限（直接父 / 主控 M），`revoke=False` 旧档才是「叫不醒」那道
#: 证明 —— 两档都在实现面（handler 的代码注释）里，模型面不再写内部开关。
ARMS: dict[str, tuple[str, ...]] = {
    "revoke 档（权限决定）": ("权限", "直接父", "主控 M"),
    "revoke=False 旧档（叫不醒才轮得到）": ("revoke=False", "叫不醒"),
}

#: 旧文（每一条都必须已经不在了）。判据自己拿它们做负控，证明检查函数有分辨率。
OLD_PHRASES: tuple[str, ...] = (
    "先把那些项逐条处置掉再来销",
    "先用 `conductor.ack` 把已办的那些确认掉",
    "先用 `conductor.ack` 把它们收口",
    "`block` 今天没有写入者",
)


def _spec(tool: str):
    """某个工具真实装配出来的 ToolSpec（不是从源码里抠出来的那一份）。"""
    for fn, _deps in CT._TOOL_FUNCTIONS:  # noqa: SLF001 —— 判据要的是"装配面那一份声明"
        spec = getattr(fn, "__tool_spec__", None)
        if spec is not None and str(spec.name) == tool:
            return spec
    raise AssertionError(f"工具的装配面上没有 {tool} —— 这一格没查成（不是'没有问题'）")


def _summary(tool: str) -> str:
    return str(_spec(tool).summary)


def _handler(name: str) -> str:
    """具名 handler 的源码（含它的 docstring —— 原 summary 的搬家落点）。"""
    fn = getattr(CT, name, None)
    if fn is None:
        raise AssertionError(f"handler 不存在：{name} —— 这一格没查成（不是'没有问题'）")
    return inspect.getsource(fn)


@functools.lru_cache(maxsize=1)
def _catalog_lines() -> tuple[str, ...]:
    """M 的模型工具面（提示词里渲染的那一份，逐行）。

    为什么按 M：这三件工具的 `roles` 都是 `_PARENT_ROLES`（父 / 主控 M），
    它们会不会进别的角色的面由装配决定；"block 项的出路在不在"问的是 M 那一面。
    """
    return tuple(AP.tools_lines("M", build_registry().registry))


def _catalog_problems(text: str) -> list[str]:
    """模型目录里有没有那条出路（空 = 在）。"""
    if WAKE in str(text):
        return []
    return [f"模型工具目录里没有 {WAKE} —— block 项的出路在模型面上不可达"]


def _source_problems(text: str, *, where: str) -> list[str]:
    """一套检查函数：某段文本里"还指着旧路"的地方（空表 = 干净）。"""
    problems: list[str] = []
    for old in OLD_PHRASES:
        if old in text:
            problems.append(f"{where} 里还留着旧口径：{old!r}")
    return problems


def _pointing_problems(text: str, *, where: str) -> list[str]:
    """这一段的"出路"是不是指到了唤醒那一条（而不是 ack / 作废）。"""
    problems = _source_problems(text, where=where)
    if WAKE not in text:
        problems.append(f"{where} 没有点到 {WAKE} —— block 项的出路在那一处，"
                        "指到 ack 或作废都是走不通的门")
    return problems


def _arm_problems(text: str, *, where: str) -> list[str]:
    """两档口径各有哪几针不在（空表 = 两档都写清了）。

    分开数两档，是为了让读数能回答"缺的是权限那一档还是叫不醒那一档" —— 只报
    "缺叫不醒"会把 2026-11-06 那一次口径变更读成一句漏写。
    """
    problems: list[str] = []
    for arm, needles in ARMS.items():
        missing = [needle for needle in needles if needle not in text]
        if missing:
            problems.append(f"{where} 没说清 `{arm}` 那一档：缺 {missing}"
                            "（权限与叫不醒是两档，不是同一句话的两种写法）")
    return problems


def test_the_retire_gate_points_at_the_wake_not_at_an_ack() -> None:
    """销号那三道门的措辞：block 档先唤醒，ack 是收件人的动作。"""
    problems: list[str] = []
    problems += _source_problems(_summary("conductor.retire_child"),
                                 where="conductor.retire_child 的描述")
    problems += _pointing_problems(_handler("conductor_retire_child"),
                                   where="conductor_retire_child 的实现面")
    problems += _catalog_problems("\n".join(_catalog_lines()))
    assert problems == [], problems


def test_the_void_gate_says_only_the_deaf_ones_are_voided() -> None:
    """作废那一档 2026-11-06 起分两档：`revoke` 档由权限定，`revoke=False` 旧档才要"叫不醒"。

    2026-10-29 那一版的口径是「静默不够，叫不醒才轮得到作废」—— 它只对旧档成立。
    业主 2026-11-06 裁定 ① 之后工具面走的是 `revoke` 档：收件人的直接父代理、或
    主控 M 有权撤，`expects=work` 也收 —— 正当性是权限，"叫不醒"不再是必要
    条件。2026-11-22 的 TOOLFACE-CLEAN 把这两档从模型面搬进实现面（内部开关不进
    模型面），所以这里在实现面逐针钉：

    - block 项的出路仍然是 `conductor.wake_blocked`（撤销撤的是「不再需要做」的项，
      不是唤醒）—— 这一句在 handler 的实现面，仍是 `_pointing_problems` 那一条；
    - 两档都在实现面：`revoke` 档 = 权限（直接父 / 主控 M），`revoke=False`
      旧档 = 「收件人叫不醒」那道证明（收窄过的旧口径仍然有效，只是不再是唯一正当性）。

    反真空（三向，都在用例 `test_the_check_functions_can_actually_go_red` 里）：
    删「`revoke` 档由权限决定」那一段 ⇒ 三针红；删「`revoke=False` 旧档才要叫不醒」
    那一段 ⇒ 两针红；把唤醒工具从模型目录里拿掉 ⇒ `_catalog_problems` 红。
    """
    problems: list[str] = []
    problems += _source_problems(_summary("conductor.void_items"),
                                 where="conductor.void_items 的描述")
    body = _handler("conductor_void_items")
    problems += _pointing_problems(body, where="conductor_void_items 的实现面")
    problems += _arm_problems(body, where="conductor_void_items 的实现面")
    problems += _catalog_problems("\n".join(_catalog_lines()))
    assert problems == [], problems


def test_the_ack_tool_warns_that_block_rows_need_a_wake_first() -> None:
    """`conductor.ack` 自己要说清 block 例外（否则模型会一直试到 state_error）。

    模型面上仍留着那一句"block 项要先唤醒"（能力段），只是不再写工具名；
    工具名那一条由模型目录里 `conductor.wake_blocked` 那一行承担（`_catalog_problems`）。
    """
    problems: list[str] = []
    summary = _summary("conductor.ack")
    problems += _source_problems(summary, where="conductor.ack 的描述")
    for needle in ("block", "唤醒"):
        if needle not in summary:
            problems.append(f"conductor.ack 的描述里没有点到 {needle!r}"
                            "（block 行先唤醒才 ack 得动，这一句是模型唯一的提示）")
    problems += _pointing_problems(_handler("conductor_ack"),
                                   where="conductor_ack 的实现面")
    problems += _catalog_problems("\n".join(_catalog_lines()))
    assert problems == [], problems


def test_the_state_machine_still_has_no_edge_out_of_block() -> None:
    """事实那一半：`("block", "done")` 仍然是 `back`，而注释不再说"没有写入者"。

    为什么这一条与措辞分开：措辞可以改得漂亮，但"block 出不去"是状态机的事实 ——
    唤醒之所以必须是直写（`wake_blocked`），靠的正是这一格。
    """
    problems: list[str] = []
    if Conductor.ITEM_MOVES.get(("block", "done")) != Conductor.ITEM_MOVE_BACK:
        problems.append("状态机里 (block, done) 不再是 back —— 那条'先唤醒才 ack 得动'"
                        "的口径就过期了，重新核一遍再改措辞")
    source = inspect.getsource(Conductor)
    problems += _source_problems(source, where="Conductor 的源码")
    if "wake_blocked" not in source:
        problems.append("Conductor 的源码里没有出现 wake_blocked —— 这一格的注释漏了"
                        "唯一那条把 block 翻回去的路")
    assert problems == [], problems


def test_the_check_functions_can_actually_go_red() -> None:
    """负控：旧文喂进去、唤醒那一行拿掉、两档各缺一半 —— 同一套函数都必须报出来。"""
    problems: list[str] = []
    for old in OLD_PHRASES:
        if not _source_problems(f"前一句。{old}。后一句", where="负控样本"):
            problems.append(f"旧文 {old!r} 没有被检查函数抓到 —— 这条判据是橡皮图章")
    if not _pointing_problems("把那些项逐条处置掉再来销", where="负控样本"):
        problems.append("一段既没有 wake_blocked、又留着旧指路的文本没被报出来")
    # 正控：新文必须过
    if _pointing_problems(f"block 那一档先由 {WAKE} 唤醒（翻回 queued）。",
                          where="正控样本"):
        problems.append("新文自己没过检查 —— 检查函数与这次的措辞不一致")
    # 模型目录的反真空：把唤醒那一行摘掉 ⇒ 必须红。
    catalog = "\n".join(_catalog_lines())
    if _catalog_problems(catalog):
        problems.append("真模型目录里找不到 wake 那一行 —— 读数坏了："
                        f"{_catalog_problems(catalog)}")
    without = "\n".join(line for line in _catalog_lines() if WAKE not in line)
    if not _catalog_problems(without):
        problems.append("把唤醒工具从模型目录里拿掉之后 `_catalog_problems` 仍然绿 "
                        "—— 这条模型面判据没有牙")
    # 两档口径：写全两档 ⇒ 过；只写一半（任意一半）⇒ 必须报。
    both = ("权限：收件人的直接父代理或主控 M 有权撤；"
            "`revoke=False` 旧档只作废叫不醒者。")
    if _arm_problems(both, where="正控样本"):
        problems.append("写全两档的正控样本没过检查 —— 两档的针与这次的措辞不一致")
    only_authority = "权限：收件人的直接父代理或主控 M 有权撤。"
    if not _arm_problems(only_authority, where="负控样本"):
        problems.append("只写权限那一档（没写 revoke=False / 叫不醒）却没被报出来")
    only_deaf = "`revoke=False` 旧档只作废叫不醒者。"
    if not _arm_problems(only_deaf, where="负控样本"):
        problems.append("只写叫不醒那一档（没写权限 / 直接父 / 主控 M）却没被报出来")
    assert problems == [], problems
