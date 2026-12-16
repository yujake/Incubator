# -*- coding: utf-8 -*-
"""B 的手册必须教「L 验过之后，再登记一次把第 4 位同步进来」（真机 2026-12-16 缺的那一步）。

## 缺的是什么

`L.formalize` / `L.record` 只写 `experiments` 一行（`method="formal"`）、不动 `statements`；
第 4 位（`formal`）的唯一读点是 `agent_b/register_statement.py` 的 `_bits_with_formal`
（`evidencebits.formal_ledger_reading` 只认绑到这条命题的 `method="formal"` 行）。
真机 `projects/my-research-6`（2026-12-16，stmt:000165）：L 验过（exp:500000，verified）、
V 复命成立，但 B 的通道（`specs/b.py` 的 `PROOF_CHANNEL` 六步）与 B 的手册都没有
「验过之后再登记一次」这一句 —— `statements.000165.bits.formal` 停在 `pending`、
等级停在 `pre_theorem`。

## 判据怎么判

只钉「这几句话在不在 B 的手册正文里」，每条带反真空（挖掉 ⇒ 同一个算式当场看见）。
"""

from __future__ import annotations

from agentflow import agent_skills as AS

#: 同步那一段必须点到的记号：动作名、它读的那张表、它到的那一位、
#: 「什么都不带」的再登记形态、以及「不做的样子」（pending）。
NEEDLES: tuple[str, ...] = (
    "再登记", "register_statement", "第 4 位", "formal",
    "experiments", "pending", "verified",
)


def _b_manual() -> str:
    return "\n".join(s.body for s in AS.skills_for("B"))


def _problems(text: str) -> list[str]:
    bad: list[str] = []
    missing = [n for n in NEEDLES if n not in text]
    if missing:
        bad.append(f"B 的手册里缺 {missing}")
    return bad


def test_b_manual_teaches_the_formal_bit_sync_after_l_verified() -> None:
    """正控：B 的手册写清「L 验过之后用 register_statement 再登记一次，第 4 位才同步」。"""
    text = _b_manual()
    assert len(text) > 2000, len(text)          # 反真空①：真的是那一份手册
    bad = _problems(text)
    assert bad == [], "\n".join(bad)
    assert "再登记" in text and "formal" in text


def test_removing_the_sync_sentence_makes_it_red() -> None:
    """反真空②：把「第 4 位」那一段挖掉 ⇒ 同一个算式当场报出来。"""
    text = _b_manual()
    stripped = text.replace("第 4 位", "")
    assert stripped != text, "B 的手册里没有「第 4 位」⇒ 探针打不中（判据是假绿）"
    hit = _problems(stripped)
    assert hit and any("第 4 位" in x for x in hit), hit
