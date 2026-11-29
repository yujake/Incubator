"""缺省墙钟必须是「不设上限」：`Policy()` 的 `wall_clock_sec is None`。

业主口径（2026-10-18 逐字「不传就是无限制，传多少时间就是多少」；2026-11-23 复核
「网页端起跑不预置墙钟，只有 CLI 端可选设置」）。

为什么这条要单独钉：`Policy` 的 dataclass 缺省曾经是 `14_400`（四小时），而 CLI 的
`--wall-clock-sec` 缺省是 `None`、不传时走的是 `Policy(usd_budget=...)` ⇒ "不给 =
不设上限"从来没成立，真实上限是四小时。真机 `projects/lp-ball-18` 实测：开跑 8 分钟后
`conductor.state` 报 `"墙钟还剩 14393.672 秒（上限 14400 秒）"`，M 据此把成文环节提前
（它 09:06 写「剩余墙钟约 2.7 小时」）—— 配置错一个缺省，编排行为就被扭曲。

四个方向都判：
* a 缺省就是不限（`None`），且 `to_dict` 里也是 `None`（读数别把它写成数字）；
* b 显式给了多少就是多少（`Policy(wall_clock_sec=3600)`）；
* c `0` / 负数仍然非法（`None` 才是"不限"的写法；`validate` 的那条不许被这条放宽）；
* d 反真空：把缺省改回任何数字 ⇒ a 必红。
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from agentflow import policy as POL


def test_the_default_wall_clock_is_unlimited() -> None:
    """a：缺省 = 不设上限；读数里也必须是 None（不是某个数字）。"""
    pol = POL.Policy()
    assert pol.wall_clock_sec is None, (
        "Policy 的缺省墙钟必须是 None（不设上限）：业主 2026-10-18 口径「不传就是无限制」。"
        f"实际 {pol.wall_clock_sec!r} —— 任何数字都会让 --wall-clock-sec 不传时偷偷带上一道上限"
    )
    dumped = json.loads(json.dumps(pol.to_dict(), default=str))
    assert dumped["wall_clock_sec"] is None, (
        f"to_dict 里也必须是 None（读数不许把「不限」写成数字）：{dumped['wall_clock_sec']!r}"
    )


def test_an_explicit_wall_clock_is_kept() -> None:
    """b：显式给了多少就是多少。"""
    assert POL.Policy(wall_clock_sec=3600).wall_clock_sec == 3600
    assert POL.Policy(wall_clock_sec=17).wall_clock_sec == 17


def test_zero_or_negative_is_still_illegal() -> None:
    """c：0 与负数仍然非法 —— 「不限」只有 None 这一种写法。"""
    for bad in (0, -1, -0.5):
        with pytest.raises(ValueError):
            POL.Policy(wall_clock_sec=bad)


def test_the_default_is_not_any_number_in_the_source() -> None:
    """d 反真空：源码里那一段不许再把缺省写回数字（改回 14_400 这类值 ⇒ 必红）。"""
    src = Path(POL.__file__).read_text(encoding="utf-8")
    # 只看 dataclass 里那一行声明，避免把注释/文档里的历史数字算进来
    m = re.search(r"^\s*wall_clock_sec:\s*float\s*\|\s*None\s*=\s*(.+)$", src, re.M)
    assert m is not None, "policy.py 里找不到 wall_clock_sec 的字段声明 —— 判据的前提没了"
    rhs = m.group(1).split("#", 1)[0].strip()
    assert rhs == "None", (
        f"缺省墙钟又被写成 {rhs!r} 了；「不传 = 不设上限」要求这里就是 None"
    )

def test_a_deadline_hit_without_a_limit_is_a_wiring_error() -> None:
    """e：不设上限却报「截止已过」⇒ 装配错误（ValueError），不许印一条"N=无"的假拒信。

    真机 lp-ball-18 的教训：`deadline_exceeded` 的报文里写着 `wall_clock_sec=None` 时，
    模型会以为存在一个它看不见的期限（那一趟 M 就是这么被带偏的）。这一档只能当框架 bug 抛。
    """
    with pytest.raises(ValueError):
        POL.check(POL.Policy(), POL.Decision(frm="M", to="A", action="run_once",
                                             deadline_hit=True))
    # 正控：设了上限的那一档照常给拒信
    ref = POL.check(POL.Policy(wall_clock_sec=3600),
                    POL.Decision(frm="M", to="A", action="run_once", deadline_hit=True))
    assert ref.reason == "deadline_exceeded"
