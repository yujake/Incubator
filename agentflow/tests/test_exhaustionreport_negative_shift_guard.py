# -*- coding: utf-8 -*-
"""exhaustionreport._number_facts：循环变量被常量化成负数时，`1 << v` 不得抛 ValueError。

triangle 真机 verify_proof 在 exp:000004 穷举报告上确定性抛 `ValueError: negative shift count`：
`_const_env` 把代码里的 `v = -1` 收进 env，`_number_facts` 第二趟遍历没有像 `_eval_const`
那样挡 `LShift` 的负右值 ⇒ 未捕获 ValueError 冒到 verify 工具层。判据两端：
- 负右值 shift 不抛，记 symbolic_power；
- 正常大常量 `1 << 12` 仍能被求值（不是一刀切禁掉 shift）。
"""
from __future__ import annotations

from agentflow import exhaustionreport as ER


def test_negative_shift_from_loop_var_is_symbolic_not_valueerror() -> None:
    code = "v = -1\nmask = 1 << v\n"
    facts = ER._number_facts(code)
    assert facts["symbolic_power"] is True, facts
    # 不把 1<<-1 当数；也不能把整个 facts 读成空失败
    assert isinstance(facts.get("consts"), set), facts


def test_normal_power_of_two_shift_still_evaluates() -> None:
    code = "total = 1 << 12\n"
    facts = ER._number_facts(code)
    assert "4096" in (facts.get("consts") or set()), facts
    assert "4096" in (facts.get("evaluated") or set()), facts
