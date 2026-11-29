# -*- coding: utf-8 -*-
"""判据（178 §九 收口）：M 的提示词必须写明「M 没有 V 签的编辑权，也没有获取 V 签的义务」。

## 口径变更（业主 2026-11-02，逐字）

```text
既然B侧不收录F侧产出的异常无签证明，自然不会有无签证明被M看到，
所以M根本上没有V签的编辑权也没有获取V签的义务，无需唤起V
```

这条口径把 2026-10-24 那一版（「要 V 的签只能经 B 走两跳，直呼 V 会白丢一次」）
整条撤掉了：M 既不该去拿 V 签，也就不该知道"怎么绕过去拿"。

## 锚点换过一次（2026-11-22，p315）

p315 的 PA34（「同一事实一处真身」）与 PA6（精简）把责任路由的两句合成一句：

```text
改前：F 产出但没签 ⇒ 那是 F 侧的工作异常：经 D 让 F 先拿 V 签（谁产出谁送审），
      ……E 的穷举稿同理……经 D 让 E 先把稿拿去签。
改后：F 产出但没签 ⇒ 那是 F 侧的工作异常；E 的穷举稿同理……两家都经 D
      让产出者自己先把稿送 V 签 —— 谁产出谁送审，无签的稿连 D 那一关都过不去。
```

同一笔还把「被拒之后请求去哪了」那句移进共享规则（`agent_prompts` 的循环协议：
被拒会自动转成「一条给你直接父的代唤申请」），M 的这一侧只留能力事实
「V 不在你的出边里」—— 这正是 p315 要的"一处真身"。所以本判据跟着换锚点：
钉的意思不变（M 知道自己没有 V 签的义务，也知道直呼 V 不是一条路），逐字换成现盘真身。

## 判据

| # | 判据 | 反真空 |
|---|---|---|
| ① | 渲染后的 M 提示词里读得到：没有 V 签的编辑权 / 没有获取义务 / 在册缺签让 B 处理 / F·E 产出无签经 D 让产出者先送签 / `forbidden_edge` / V 不在你的出边里 | 少任何一条 ⇒ 红 |
| ② | 把边表临时放开 M→V、同时把这句话从两处真身（policy 与 M 的手册）都拿掉 ⇒ ① 仍然红 | 证明它钉的是说明，不是能力 |

## 锚点又换过一次（2026-11-23，G-POLICY-DUP）

2026-11-22 业主裁定「skills 应该在系统内而非在工作区」之后，M 的手册正文随提示词渲染
（`agent_skills.index_block`），而它逐字带着这句话（`agent_skills.py` 里 M 手册那一节）。
与 `specs/m.py` 的 policy 合起来，渲染面里这句话是两处（满配 2 处）。所以 ② 的旧写法
（只删 policy 那份）已经立不住：手册那份还在，① 照旧读得到这句话。② 改成两处一起删，
并先证明每一处都真的进了提示词（遮住手册 ⇒ 只剩 policy 那份；删 policy ⇒ 只剩手册那份）。

零模型调用（提示词是纯函数）。
"""
from __future__ import annotations

import dataclasses
import re

import pytest

from agentflow import agent_prompts as AP
from agentflow import agent_skills as SK
from agentflow import capabilities as C
from agentflow.specs import builtin_specs
from agentflow.tools import build_registry

#: 强调符号与空白：`派 **D** 去核` 与 `派 D 去核` 是同一句话（按"读出来的意思"判）。
_EMPHASIS = re.compile(r"[\s*`]+")

#: 这几件事必须能被读出来（去掉强调与空白之后逐条核）：它们合起来才是"M 不该去拿 V 签"
#: 这条口径 —— 只写半句（例如只写"没有编辑权"）会让模型读成"我不能签，但我可以去要"。
_NEEDLES: tuple[str, ...] = (
    "没有V签的编辑权",     # 权限面
    "获取V签的义务",       # 义务面（业主同日收口的那半句）
    "命题已在册而缺V签",    # 在册那一档：B 的问题
    "让B处理",             # M 的动作就是让 B 办
    # F / E 产出那一档：经 D 让产出者自己先把稿送 V 签（p315 把两档合成这一句）
    "两家都经D让产出者自己先把稿送V签",
    "forbidden_edge",      # 直呼被禁边的理由码
    "V不在你的出边里",      # 能力事实：V 不是 M 的出边（p315 把它留在 policy，代唤去向交共享规则）
)

#: 提示词渲染的下限（反真空：空串或占位文本不许通过）。
_MIN_CHARS = 5000


def _flat(text: str) -> str:
    """去掉强调符号与所有空白 —— 判"读到的意思"，不判排版。"""
    return _EMPHASIS.sub("", str(text))


def _problems(text: str) -> list[str]:
    """① 的正文：渲染后的提示词里缺了哪几个意思（空清单 = 都在）。"""
    if len(str(text)) < _MIN_CHARS:
        return [f"渲染出来的提示词只有 {len(str(text))} 字（下限 {_MIN_CHARS}）⇒ "
                "这一条没有落脚点（它不是在判一份真的提示词）"]
    flat = _flat(text)
    return [f"读不到「{needle}」—— M 因此不知道自己既没有 V 签的编辑权、也没有获取义务，"
            f"或者不知道缺签该让谁办（这条责任路由 / 能力事实必须逐字进 policy，见 specs/m.py）"
            for needle in _NEEDLES if _flat(needle) not in flat]


def _render_m() -> str:
    """真的渲染一遍主控的提示词（纯函数，零模型调用）。"""
    return AP.system_prompt("M", registry=build_registry().registry)


# ============================================================ ① 正控


def test_the_m_prompt_says_m_has_no_v_sign_duty() -> None:
    """① 主控的提示词里读得到那条口径的七个意思。"""
    text = _render_m()
    bad = _problems(text)
    assert bad == [], "\n".join(bad)
    # 边表那一半的事实照旧成立（它不是这条判据的依据，但两个读数不许互相打架）
    assert "V" not in builtin_specs()["M"].edges


# ============================================================ ② 反真空


def test_anti_vacuum_opening_the_v_edge_does_not_cure_the_criterion(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """② 反真空：边表放开 M→V ＋ 那句话从两处真身（policy 与 M 的手册）都拿掉 ⇒ ① 仍然红。

    2026-11-22「skills 应该在系统内而非在工作区」之后，M 的手册正文也随提示词渲染，
    而它逐字带着这句话（现盘读数：满配渲染面恰好 2 处）。只删 policy 那份，手册那份还在，
    ① 照旧读得到 —— 那条反真空就证明不了它自己。所以两处一起删，并先证明每一处都真的
    进了提示词（遮住手册 ⇒ 只剩 policy 那份；删 policy ⇒ 只剩手册那份）。

    两步仍然都要做，缺一步这条反真空就证明不了它自己：

    - 只放开边表：提示词里的字面量一个字都没变 ⇒ ① 照旧绿（那说明不了什么）；
    - 只拿掉句子：① 红是红，但那可能只是"我删了它"的同义反复。

    两步一起做，问的是那个真正的问题：能力变了之后，这条判据会不会跟着变绿。
    不会 —— 因为这句话是写进 policy 与手册的两段说明。
    """
    raw = "获取 V 签的义务"          # policy / 手册正文里的形态（带空格）
    flat = "获取V签的义务"           # 判据消息里的形态（去空白）
    reg = build_registry().registry
    brief = AP.ROLE_BRIEFS["M"]

    assert raw in "\n".join(str(p) for p in brief.policy), (
        "M 的 policy 里必须逐字有这句话：它是第一处真身（口径面）")
    stripped = dataclasses.replace(
        brief, policy=tuple(p for p in brief.policy if raw not in str(p)))
    assert raw not in "\n".join(stripped.policy), (
        "夹具前提：这一条 policy 真的装着那句话（否则下面删的是空）")

    manual = "\n".join(s.body for s in SK.skills_for("M"))
    assert raw in manual, (
        "M 的手册正文里也必须逐字有这句话：它是第二处真身（教法与导出件）")

    def _page() -> str:
        return AP.system_prompt("M", registry=reg)

    assert _flat(_page()).count(flat) == 2, (
        "渲染面里这句话不是恰好两处 ⇒ 两处真身里有一处没有真的进提示词")

    # 能力面：把 M→V 临时加进权威边表
    monkeypatch.setitem(C.ALLOWED_EDGES, "M", C.ALLOWED_EDGES["M"] | {"V"})
    assert "V" in C.ALLOWED_EDGES["M"], "打桩没生效：边表里还是没有 M→V"

    # 归因之一：遮住手册 ⇒ 只剩 policy 那份（policy 那一处确实在渲染面上）。
    real_index_block = SK.index_block
    monkeypatch.setattr(SK, "index_block", lambda _role: "")
    only_policy = _page()
    assert _flat(only_policy).count(flat) == 1, (
        "遮住手册之后这句话不在了 ⇒ policy 那一份没有进提示词")
    assert not any(flat in one for one in _problems(only_policy)), (
        "只剩 policy 时 ① 读不到这句话 ⇒ policy 那一份没在提示词里")
    monkeypatch.setattr(SK, "index_block", real_index_block)

    # 归因之二：删 policy 那一条 ⇒ 只剩手册那份（① 照旧读得到，这正是旧版漏掉的一半）。
    monkeypatch.setitem(AP.ROLE_BRIEFS, "M", stripped)
    only_manual = _page()
    assert _flat(only_manual).count(flat) == 1, (
        "删掉 policy 那一条之后应当只剩手册那一处")
    assert not any(flat in one for one in _problems(only_manual)), (
        "只删 policy 时 ① 就读不到这句话了 ⇒ 手册那一处没在提示词里（与上一条矛盾）")

    # 两处真身都删掉 ⇒ ① 必红，且点名的正是这句话。
    monkeypatch.setattr(
        SK, "index_block",
        lambda role: real_index_block(role).replace(raw, ""))
    bad = _problems(_page())
    assert bad, ("边表放开了 M→V、两处说明也都不在了，判据却绿了 ⇒ 它判的是能力而不是说明"
                 "（这条判据该钉的是提示词里那段话，见 specs/m.py 的 policy 与 M 的手册）")
    assert any(flat in one for one in bad), bad

    # 负控的负控：把 brief 与手册都换回去（边表仍开着）⇒ 判据重新成立
    monkeypatch.setattr(SK, "index_block", real_index_block)
    monkeypatch.setitem(AP.ROLE_BRIEFS, "M", brief)
    assert _problems(_page()) == []


if __name__ == "__main__":  # pragma: no cover - 手动跑这一组时的入口
    raise SystemExit(pytest.main([__file__, "-q"]))
