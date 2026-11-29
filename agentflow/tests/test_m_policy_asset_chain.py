# -*- coding: utf-8 -*-
"""判据 · M 的成文责任链（渲染面三条口径 + 一条负控 + 一条禁语）。

## 业主裁定（逐字，这一条判据的唯一依据）

> 「那格是错误的，因为用户点的目标可能是错的，究竟最后写什么由 M 判断，M 有责任根据
> 命题台账的资产情况设定研究方向派人研究，直至认为资产足够再派 G 成文」

它拆成四条教法（真身在 `specs/m.py::SPEC.brief.policy`，渲染面是
`agent_prompts.system_prompt("M")` —— 只看声明面会被 `R7` 那条教训咬到：声明里有、
渲染面里不一定有）：

1. 派 G 之前先交一条资产判断（写哪些条目 / 各条资产 / 为什么现在够）；
2. 资产不足就不派 G，改派人研究，并把「还缺什么」写进下一轮方向；
3. 「按文献重述」不是缺失资产的替代（它没有台账行）；
4. 论文范围由 M 判，可以收窄用户原话，但收窄要写在成文依据里。

## 这一条钉什么（判据 c / d / g）

- c：四条口径在渲染后的 M 提示词里逐条读得到；
- d（反真空）：逐条删掉其中任意一条，c 必须红 —— 四条各自独立，不是一句话的四个副本；
- g（负控）：渲染面里搜「按文献重述即可 / 就行 / 就够了」这一类放行措辞，命中数必须为 0；
  同一条扫描器喂一句伪造的放行句时必须报出来（否则它是橡皮图章）。

## 为什么只读渲染面、不读 `specs/m.py`

`AGENTS.md` 的 R7 教训：`specs/g.py` 的 `WRITING_SCOPE` 是段落 tuple，渲染出来却是带 `- `
的 bullet 行 —— 按声明面判、按渲染面判会得出两个结论。模型读的是渲染后的那一份，
所以判据也读那一份。
"""
from __future__ import annotations

import dataclasses
import re
from typing import Any

import pytest

from agentflow import agent_prompts as AP
from agentflow import schema as S
from agentflow.tools import build_registry

#: 四条教法各自的锚句（逐字取自 `specs/m.py::SPEC.brief.policy`）。锚句是判据的对象，
#: 不是文档：改教法可以，改完把这里跟着改 —— 但四条一条都不许少。
NEEDLES: dict[str, str] = {
    "asset_judgement": "派 G 之前先交一条资产判断",
    "research_instead": "资产不足就不派 G，改派人研究",
    "restatement_not_substitute": "「按文献重述」不是缺失资产的替代",
    "scope_by_m": "论文范围由你判",
}

#: 判据 g 的那个受控形态：放行措辞（"重述即可 / 就行 / 就够了…"）。
#: 为什么把「替代」排除在标记词之外：本条教法自己那句正是「重述不是…的替代」——
#: 把它当标记词，判据会把自己要守的那句话判红。放行语的形态是"可以这么干"，
#: 不是"这么干不行"。
_PERMISSIVE_RESTATE = re.compile(
    r"(重述|重讲|照搬|转述)[^。；\n]{0,10}(即可|就行|就可以|就够了|可以了|视同|等同|当成|顶替|充数)")


def _prompt(role: str, registry: Any) -> str:
    return AP.system_prompt(role, registry=registry)


@pytest.fixture(scope="module")
def registry():
    """与生产同一张注册表（`build_registry()` 不带工作区：它没有 fs 工具）。"""
    return build_registry().registry


def _permissive(text: str) -> list[str]:
    return [m.group(0) for m in _PERMISSIVE_RESTATE.finditer(text)]


def _missing(text: str, needles: dict[str, str]) -> list[str]:
    return [key for key, needle in needles.items() if needle not in text]


# ---------------------------------------------------------------- c：四条口径都在
def test_c_the_m_prompt_carries_the_whole_duty_chain(registry) -> None:
    """c：渲染后的 M 提示词里四条教法逐条读得到（缺一条就红，并点名缺哪条）。"""
    text = _prompt("M", registry)
    assert _missing(text, NEEDLES) == [], (
        "M 的渲染面缺这几条口径：" + "、".join(_missing(text, NEEDLES)))
    # 责任链的次序也在（读了资产 → 不够就派人研究 → 够了才派 G）：三条锚句在正文里的
    # 先后不许倒 —— 倒过来就成了"先派 G 再补资产"。
    order = [text.index(NEEDLES["asset_judgement"]),
             text.index(NEEDLES["research_instead"])]
    assert order == sorted(order), order
    # 判据 g 的负控在同一份渲染面上做（它扫的就是模型读到的这一份）
    assert _permissive(text) == [], _permissive(text)


# ---------------------------------------------------------------- d：逐条删 ⇒ c 红
@pytest.mark.parametrize("key", sorted(NEEDLES))
def test_d_deleting_any_one_doctrine_makes_c_red(key: str, registry,
                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    """d：把这一条教法那一句从 M 的 policy 里删掉 ⇒ 同一份 c 判据必须红（且只红这一条）。

    按句删、不按条删：这四条教法住在两条 policy 里（前两条一条、后两条一条），
    按条删会一次带走两条，证不出"四条各自独立"。
    """
    text = _prompt("M", registry)
    assert NEEDLES[key] in text, "正控先要成立：删之前它确实在渲染面上"

    brief = AP.ROLE_BRIEFS["M"]
    patched = tuple(item.replace(NEEDLES[key], "") for item in brief.policy)
    assert patched != brief.policy, f"锚句 {key!r} 不在 policy 里 ⇒ 这条反真空没有对象"
    monkeypatch.setitem(AP.ROLE_BRIEFS, "M", dataclasses.replace(brief, policy=patched))

    after = _prompt("M", registry)
    assert NEEDLES[key] not in after
    missing = _missing(after, NEEDLES)
    assert key in missing, f"删掉 {key} 之后 c 没有红 ⇒ 这条反真空是空转"
    # 只红这一条：其余三条还在（否则"四条各自独立"这件事证不出来）
    assert missing == [key], missing


# ---------------------------------------------------------------- g：禁语（带负控）
def test_g_the_rendered_surface_never_says_restating_a_reference_is_enough(registry) -> None:
    """g：全部角色的渲染面上，那类放行措辞命中数为 0；扫描器喂假句时必须报。"""
    hits: dict[str, list[str]] = {}
    # `S.ROLES` 是 A–H + V + L（不含主控）；主控要单独补上 —— 这一条要扫的是每一个
    # 有渲染面的角色（少扫一个，那个角色就从这个负控下面溜过去）。
    roles = tuple(S.ROLES) + (S.CONDUCTOR_ROLE,)
    assert len(roles) >= 11, roles
    for role in roles:
        found = _permissive(_prompt(role, registry))
        if found:
            hits[role] = found
    assert hits == {}, f"渲染面上出现了「按文献重述即可」这一类的放行措辞：{hits}"

    # 负控：同一台扫描器喂一句伪造的放行语必须报出来（否则它是空转的）
    forged = "缺资产也不要紧：按文献重述即可，正文标明来源就算数。"
    assert _permissive(forged), "扫描器连伪造的放行句都抓不到 ⇒ 上面那个 0 不作数"
    forged2 = "这一节按 lit:000004 重述就行。"
    assert _permissive(forged2), "扫描器只认一种写法 ⇒ 换个词就绕过去了"


def test_g_the_doctrine_says_why_restating_is_not_a_substitute(registry) -> None:
    """g（正面那一半）：那句教法必须说清"为什么"—— 它没有台账行，而不是只说"不许"。"""
    text = _prompt("M", registry)
    needle = NEEDLES["restatement_not_substitute"]
    start = text.index(needle)
    window = text[start:start + 400]
    assert "stmt:" in window, window
    assert "V" in window and "签" in window, window
