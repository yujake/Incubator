# -*- coding: utf-8 -*-
"""F 一轮推理的「预算与花钱前闸门」实现半（`attackround.py` 拆出）。

2026-12-01（SPLIT4）：`attackround.py` 到 859 行，越过 800 行软基线（业主铁律：
体量基线一格不许抬 ⇒ 只能拆）。把预算那一族整块搬到本模块：读不到代价时的三句
口径（`BUDGET_UNREADABLE_NOTE` / `BUDGET_GUARD_NOTE` / `BUDGET_GAP_NOTE`）、花钱前
的确定性闸门 `pre_spend_gate`（I9）、超上限的诚实阻塞 `budget_decision`（I16）与
多路挑选 `pick_parallel_routes`（第 6 条）—— 函数与常量逐字未动；宿主末尾按名字
回引，`attackround.<名字>` 仍取得到。

口径与宿主同一份：跨模块引用放在文件末尾（宿主 import 本模块也在末尾）——
`STRATEGIES` 只在调用那一刻取，所以两种导入次序都解得开。
"""

from __future__ import annotations

from typing import Any, Sequence


#: 预算读数读不到时要说的话。
#:
#: 它是"一处口径"而不是"两处措辞"：代码侧（F 写进 `why_strategy` 与返回值的
#: `budget_reading.why`）与提示词侧（`agent_prompts.ROLE_BRIEFS["E"].policy`）
#: 引用的是这一个常量 —— 哪一处被改成别的说法，
#: `tests/test_agent_f_inference.py::test_p09_the_framework_written_why_strategy_carries_the_same_sentence`
#: 就会红。
#:
#: 为什么不能写成"那时按最保守的做法办"（提示词里曾经就是那个方向）：
#: 读不到不等于不许花。把"读数缺失"折成"全局停摆"是相反的方向，
#: 而且那正是本项目最贵的缺陷形态（把 null 与 0 折成同一个值）。
BUDGET_UNREADABLE_NOTE = (
    "代价读数读不到时如实说读不到；那是「读不到」，不是「没有代价」，"
    "也不因此把所有的路都堵死"
)

#: 读数读不到时，钱由谁管（写成常量，好让"证据"本身可被引用与断言）。
#:
#: 只点符号名、不点行号：行号在这棵树里几十分钟就漂，且没有任何判据在读它们
#: （唯一的读者是 `why` 字符串里那几条文件名断言，行号漂了它照样绿）。
#: 现在由 `tests/test_agent_f_inference.py::test_p09_the_guard_note_names_live_symbols`
#: 逐符号证明：`Conductor._meter_guard` 与 `policy.check` 都还在，且行号不许回来。
BUDGET_GUARD_NOTE = (
    "钱仍由全局预算守卫管：conductor.py 的 `Conductor._meter_guard`（`[4a]` 开工前守卫，"
    "`guard()` 在写 running 行之前跑）与 policy.py 的 `policy.check` 判出的 "
    "budget_exceeded / usd_budget 那一档"
)

#: 预算读数的真源为什么还没接上（缺口登记：不许"永远 unknown 但没人说"）。
#:
#: 缺的上下文是当前这一次召唤的 `task_id`：`conductor.py:1140-1144` 把它交给了后端，
#: `agent_loop.py:2652-2656` 的循环也拿得到，但工具层拿不到 ——
#: `tools/base.py:1304-1313` 的 `ToolRegistry.call` 没有任务上下文的形参，
#: 于是 `tools/attack_tools.py:281-300` 的 `_agent_for(store)` 只有 `store`。
BUDGET_GAP_NOTE = (
    "真源还没接上：工具路径拿不到当前这一次召唤的 task_id"
    "（缺的是这个上下文：tools/base.py:1304 的 ToolRegistry.call 没有任务上下文的形参，"
    "tools/attack_tools.py:281-300 的 _agent_for(store) 只能拿到 store）"
    "⇒ 注入点暂时没有值可注入；它是残余集 R1 的「P-09 粒度口径」的前置"
    "（记账粒度是召唤级：tokenmeter.py:250-286 的 usd_for / usd_reading 都以 task_id 为键）"
)


def pre_spend_gate(*, goal: str, testable: str = "", deps_refuted: Sequence[str] = (),
                   tried_strategies: Sequence[str] = (), budget_left_usd: float | None = None,
                   ) -> dict[str, Any]:
    """花钱之前的确定性闸门（I9 + 已批准的第 3 条：先做便宜的证伪）。

    返回 `{"spend": bool, "reasons": [...], "checks": {...}}`：`spend=False` 时调用方
    不许发模型调用（省下的钱正是这一层要省的）。每一条都是盘上/参数里就有的事实，
    不需要模型参与。
    """
    checks: dict[str, Any] = {}
    reasons: list[str] = []
    checks["goal_nonempty"] = bool(str(goal or "").strip())
    if not checks["goal_nonempty"]:
        reasons.append("子目标为空 ⇒ 先让 D/M 把它说清楚（这一轮不该花钱）")
    checks["testable_given"] = bool(str(testable or "").strip())
    if not checks["testable_given"]:
        reasons.append("子目标没有可检验形式（`testable` 空）⇒ 先落 `needs_evidence` 并写清为什么")
    refuted = [str(x) for x in deps_refuted]
    checks["deps_refuted"] = refuted
    if refuted:
        reasons.append(f"引到的命题里有已被作废/反驳的：{refuted} ⇒ 先把依赖换掉再花这一轮的钱")
    tried = {str(x) for x in tried_strategies}
    remaining = [s for s in STRATEGIES if s not in tried]
    checks["strategies_tried"] = {
        "tried": sorted(tried), "remaining": remaining, "exhausted": not remaining,
        # 代价读数：这句话是读数，不是否决 —— 见下面那段边界说明。
        "note": (f"{len(STRATEGIES)} 招里试过 {len(tried)} 招、还剩 {len(remaining)} 招"
                 + ("（已穷尽：再试只能是同一批招）" if not remaining else "")),
    }
    # ---- 计数不否决花钱。
    #
    # 这里曾经写 `checks["all_strategies_tried"] = len(set(tried)) >= len(STRATEGIES)`
    # 并把它写进 `reasons` ⇒ `spend=False`。那是"该模型抉择的事被写死成一个死旋钮"：
    # 九招试完该不该再花一轮（换子目标 vs 再试同一批招）是代价判断，不是事实。
    # 现在它只是一条读数（`strategies_tried`：试过哪几招 / 还剩哪几招 / 是否穷尽、
    # 以及一句代价读数），由 F 自己按代价裁量并把裁量写进 `why_strategy`（留痕）。
    #
    # 上面四条检查（空目标 / 没有可检验形式 / 引到已作废的命题 / 预算耗尽）照旧是事实，
    # 仍然 `spend=False` —— 删它们会让"缺定义也去花钱"，那不是同一条裁定管的事。
    checks["budget_known"] = budget_left_usd is not None
    if budget_left_usd is not None:
        checks["budget_ok"] = float(budget_left_usd) > 0
        if not checks["budget_ok"]:
            reasons.append("预算已耗尽 ⇒ 一轮都不许再开（如实写进交付，不许静默截断）")
    return {"spend": not reasons, "reasons": reasons, "checks": checks}


def budget_decision(*, cost_usd: float, cap_usd: float | None, spent_usd: float = 0.0) -> dict[str, Any]:
    """I16：超上限的一轮要显式阻塞（`too_large`），不许静默截断。

    "拆子目标"是编排方（M/D）的活，这一层不自己切 —— 所以它只回一个状态与一句人话，
    让调用方把它如实写进计划历史。
    """
    if cap_usd is None:
        return {"status": "unbounded", "note": "没有上限：按调用方自己的预算四键管"}
    projected = float(spent_usd) + float(cost_usd)
    if projected > float(cap_usd):
        return {"status": "too_large",
                "note": (f"这一轮预计 ${projected:.4f} 超过上限 ${float(cap_usd):.4f} ⇒ "
                         "如实阻塞（`too_large`），**不截断**这一轮；要拆子目标请找 M/D —— "
                         "拆解是编排方的活，不是 F 的"),
                "projected_usd": round(projected, 6)}
    return {"status": "ok", "projected_usd": round(projected, 6)}


def pick_parallel_routes(n: int, *, tried: Sequence[str] = ()) -> list[str]:
    """已批准的第 6 条：同轮跑不同策略的多路（先挑没试过的），避免"多路=同一招三遍"。"""
    want = max(0, int(n))
    tried_set = {str(x) for x in tried}
    fresh = [s for s in STRATEGIES if s not in tried_set]
    return (fresh or list(STRATEGIES))[:want]

# 跨模块引用放在文件末尾：宿主在末尾 import 本模块的名字；`STRATEGIES` 的词表
# 真身仍在宿主里（本模块只在函数体里读它，不在定义期取）。
from .attackround import STRATEGIES  # noqa: F401 — 调用期读
