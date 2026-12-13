# -*- coding: utf-8 -*-
"""主题检索（topical）也把主题收进查询：宽主题的前排不再是无关高被引论文。

现场读数（2026-12-06，同一台机器同一天）：

  改前 provider.search("Eisenstein integers", "topical", "", 8)
    → 15 条，前排是《Perfect Space–Time Block Codes》《Packing Lines, Planes, etc.》
      《Integer-Forcing Linear Receivers》这类无关高被引论文（`projects/task-flt-2` 的
      `lit_candidates` 里 `rejected_off_topic=34` 就是这么来的）

  改后同一条调用
    → 15 条，前排是《Lattice Network Codes Based on Eisenstein Integers》
      《A generalization of the LLL-algorithm over euclidean rings or orders》
      《ETRU: NTRU over the Eisenstein integers》《The Leech lattice and complex
      hyperbolic reflections》

原因是 topical 两条路（奠基 = 按被引降序、前沿 = 按年份降序）只带
`search=<短语>`，排序只会在"已经捞回来的那批"里挑，而捞回来的本身被 OR 式相关性
打分拉偏了。改成 `filter=title_and_abstract.search:<短语>` 之后，排序被约束在
题名/摘要命中主题的结果里。

判据形状：

* 正控：topical 两条路的模板都带主题过滤器，且过滤器里逐字含 topic；
* 正控（降级档不许拼成合取）：词项降级档仍然是同一形态的过滤器（不是
  "过滤器 + search" 的 AND —— 那实测会把召回压到 0）；
* 负控（反真空）：题面为空时不许拼出过滤器（否则是一次注定零命中的请求）。
"""
from __future__ import annotations

import pytest

from agentflow import providers as P

TOPIC = "Eisenstein integers"


def test_positive_both_topical_legs_carry_the_topic_filter() -> None:
    """正控：两条 topical 路都用主题过滤器，且过滤器逐字含 topic。"""
    plans = P._plan_mode("topical", TOPIC, "", 5)

    assert [p.channel for p in plans] == ["foundational", "frontier"], plans
    for plan in plans:
        flt = str(plan.template.get("filter") or "")
        assert flt.startswith(P.TOPIC_FILTER_PREFIX), (plan.channel, plan.template)
        assert TOPIC in flt, (plan.channel, flt)
        assert "search" not in plan.template, (
            "过滤器形态的模板不许再带 `search`：两者是 AND，实测把召回压到 0",
            plan.template,
        )


def test_positive_the_term_fallback_keeps_the_filter_shape() -> None:
    """正控：词项降级档仍是同一形态的过滤器（不是过滤器 + search 的合取）。"""
    plan = P._plan_mode("topical", TOPIC, "", 5)[0]

    fallback = P._template_with_query(plan.template, plan.fallback)

    assert str(fallback.get("filter") or "").startswith(P.TOPIC_FILTER_PREFIX), fallback
    assert "search" not in fallback, fallback
    assert plan.fallback in str(fallback["filter"]), fallback


def test_negative_control_an_empty_topic_builds_no_filter() -> None:
    """负控（反真空）：空题面不许拼出过滤器（那是注定零命中的一次请求）。"""
    plans = P._plan_mode("topical", "", "", 5)

    for plan in plans:
        assert not str(plan.template.get("filter") or "").startswith(
            P.TOPIC_FILTER_PREFIX), (plan.channel, plan.template)


@pytest.mark.parametrize("mode", ["topical", "precise"])
def test_anti_vacuum_the_query_text_reader_sees_the_dispatched_query(mode: str) -> None:
    """反真空：`_query_text` 必须读得出实际发出去的那条串（两种形态都要）。"""
    plans = P._plan_mode(mode, TOPIC, "a description about Eisenstein integers", 5)

    for plan in plans:
        text = P._query_text(plan.template)
        assert text, (mode, plan.channel, plan.template)
        assert TOPIC.split()[0] in text, (mode, plan.channel, text)
