"""F 的工具：多轮难题攻坚。

## [为什么] 为什么"攻坚"需要独立的预算模型
三维预算（FC-18）要做成可机械检查的东西：`max_rounds`（生命周期总量：这个难题总共
允许几轮）/ `max_parallel_subgoals`（瞬时并发：一轮里允许同时推进几个子目标）/
`max_persist_attempts`（单点重试：同一个子目标最多重试几次）/ `max_depth`（嵌套深度：
攻坚中派生出的新难题最多嵌套几层）。

## [契约] `can_round` 的两个维度不能混为一谈（读代码前先看这一段）
`can_round(budget, rounds_done=..., depth=...)` 同时检查两件事，后果完全不同：轮数用尽
⇒ 这个计划该停了（交出 `best_partial`，标 `stalled`）；深度用尽 ⇒ 只是不许再派生，计划
本身还能推进。所以 `AgentF.step` 只在轮数维度用 `can_round` 做终止判据，深度维度由
`can_derive` 单独暴露给"要不要派生"这个决策。

## [契约] 工具与智能体的分工
`attack.create_plan` / `attack.step` / `attack.status` / `attack.list_plans` 是对
`agentflow.agent_f.AgentF` 的薄封装（惰性导入避免成环）：写入逻辑只有一份。
`attack.check_budget` / `attack.pick_next_subgoal` 是纯函数，直接在这里实现，`AgentF`
转发过来 —— 与此前一样，"不要发明第二套判据"。

## [踩过] 六个 handler 都过 `_guard`（修过的缺陷；`DEVELOPMENT.md` §3 纪律 3）
六个 handler 此前只有"成功"一条路：`PlanError` / `schema` 的 `ValueError` / `StoreError`
会直接逃出工具层，被 `tools/base.py` 兜成 `kind="unexpected"` —— 那是已知失败原因，不是
"未预期的异常"，而调用方要靠 kind 决定"重试还是改输入"。现在分别落成
`plan_error` / `validation_error` / `store_error`，未接线仍走 `kind="not_wired"`。
2026-11-20 再补一档 `framework_error`：框架自己抛 `TypeError` / `AttributeError` /
`KeyError` 那一族时，拒信必须说"这是框架侧的问题"，不许混进「校验失败」
（真机 `projects/lp-ball-13` 的 15 连拒正是这一档被折平之后的形态）。
守卫实现只有一份（本模块的 `_guard`），`graph_tools` 从本模块 import 它。
"""

from __future__ import annotations

from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from ..store import StoreError
from .base import ParamError, ToolError, ToolRegistry, ToolResult, ToolSpec, fail, ok, tool

#: 读计划的角色：F 做攻坚；D 会把"多轮未收敛的问题"升级给 F，所以要能读；
#: G 需要读攻关结论来写稿；H 需要核对"stalled 有没有谎报成 resolved"。
_READ_ROLES = ("F", "D", "G", "H")

#: 写计划的角色：只有 F。
#:
#: 为什么把 `create_plan` / `step` 收窄到 F 一个人（而读侧仍是四个角色）：
#: "谁需要看见这件事"与"谁有权决定这件事"是两个不同的问题。
#: 让 D/G/H 也能立项或推进，就等于把 F 的终止条件暴露给三个不受其预算约束的
#: 调用方 —— 而"多轮攻坚必须有唯一的主人"正是 FC-18 那套预算能成立的前提。
#: 收窄的成本只是 D 想立项时要显式调用 `AgentF`（一次有意的决定），
#: 收益是"谁会推进这个计划"这个问题有唯一答案。
_WRITE_ROLES = ("F",)

#: 默认预算。数字本身可以调，但四类键必须都在（见 `check_budget`）。
DEFAULT_BUDGET: dict[str, int] = {
    "max_rounds": 6,
    "max_parallel_subgoals": 2,
    "max_persist_attempts": 2,
    "max_depth": 2,
}

_REQUIRED_BUDGET_KEYS = ("max_rounds", "max_parallel_subgoals", "max_persist_attempts", "max_depth")

#: 终结状态（不能自动重入）。`stalled` 也在其中：它表示"预算用尽仍未解决"，不是"暂时
#: 停下等一会儿" —— 排除它，循环下一轮就会把它当活计划重新拾起，"预算用尽"这个终止条件
#: 形同虚设。名单不自持：它就是 `schema.ATTACK_TERMINAL_STATUSES`（两处名单的存在本身
#: 就是缺陷，FC-03：同一个"终态"概念不可能有两个定义）。
from ..schema import ATTACK_TERMINAL_STATUSES as TERMINAL_STATUSES  # noqa: E402
#: plan 级放弃理由的受控词表（唯一真身 `agentflow.planabandon`）：`attack.abandon_plan`
#: 的参数 enum 与 `agent_f.abandon_plan` 的判据读同一份 —— 两处各写一份就会漂成
#: "工具说收这个理由、判据说不是这一档"。
from ..planabandon import PLAN_ABANDON_REASONS  # noqa: E402
#: 子目标状态的「词表」（`pick_next_subgoal` 要在给结论之前拿它校验：
#: 状态写错时若直接回"没有可推进的子目标"，就把输入写错读成了"确实没有待办"）。
from ..schema import SUBGOAL_STATUSES as SUBGOAL_STATUSES  # noqa: E402
#: `attack.step(product=…)` 的参数面与"交进来的产物"那一档的受控词表。
#:
#: 为什么从 `attackround` 取而不在本文件抄一份：产物校验器（`parse_round` /
#: `clean_proof_steps` / `clean_new_subgoals`）就在那一层，这里只把它的形状
#: 原样摆到模型面前。两处各写一份 schema，漂了的形态是"工具说收、判据说不认"。
from .. import attackround as AR  # noqa: E402


def check_budget(budget: dict | None) -> dict:
    """检查预算是否完整、是否还允许再开一轮。纯函数，不碰存储。

    返回 ``{"checked", "complete", "missing", "allowed", "reason"}``。

    三态在这里的具体形态：`checked=False` 表示"没检查"（没给预算），
    而 `allowed=False` 表示"检查了、不许"（预算用尽）。把这两者折叠成同一个
    `False`，就会让"我们忘了配预算"看起来像"预算用完了"。
    """
    if budget is None:
        return {
            "checked": False,
            "complete": False,
            "missing": list(_REQUIRED_BUDGET_KEYS),
            "allowed": None,
            "reason": "没有提供预算 ⇒ **没检查**。注意这与'预算用尽'是两件事",
        }
    missing = [k for k in _REQUIRED_BUDGET_KEYS if k not in budget]
    if missing:
        return {
            "checked": True,
            "complete": False,
            "missing": missing,
            "allowed": False,
            "reason": (
                f"预算缺少 {missing}。三维预算缺一不可（FC-18）："
                "只有轮数上限则单轮可无限扇出，只有并发上限则可无限轮"
            ),
        }
    return {
        "checked": True,
        "complete": True,
        "missing": [],
        "allowed": True,
        "reason": f"预算完整：{ {k: budget[k] for k in _REQUIRED_BUDGET_KEYS} }",
    }


def _budget_int(budget: dict, key: str) -> int:
    """取预算里的一个整数字段；取不出来 ⇒ 逐字点名那个键的 `ValueError`。

    为什么不用 `int(budget[key])` 直接读（2026-11-20，真机 `projects/lp-ball-13` 的
    P0-1 顺带）：`budget` 在 schema 里是 `{"type":"object"}` 无 properties，内层值从没
    被校验过，于是 `int(None)` / `int([])` 抛的是裸 `TypeError`，被 `_guard` 折进
    「校验失败」那一档 —— 而这一档现在专门留给模型输入不合格。输入不合格必须由显式
    校验说出来：带着键名与收到的值，模型才知道改哪一格。
    """
    raw = budget.get(key)
    try:
        return int(raw)
    except (TypeError, ValueError):
        raise ValueError(
            f"`budget.{key}` 必须是整数，收到 {type(raw).__name__}（{raw!r}）—— "
            f"四类键缺一不可：{list(_REQUIRED_BUDGET_KEYS)}"
        ) from None


def can_round(budget: dict | None, *, rounds_done: int, depth: int = 0) -> dict:
    """在给定预算与已做轮数下，能否再开一轮。
    返回里的 `allowed=False` 可能来自两个不同维度（轮数 / 深度），调用方必须看 `blocked_by` 再决定处置（见模块 docstring）。
    `blocked_by` 是受控词表（五个取值，`None` 表示"没有阻塞"）：
    ====================  ============  ==============  ==========================取值
    checked       allowed         含义====================  ============  ==============  ==========================
    `None`                 `True`        `True`          允许再开一轮`"not_checked"`        `False`       `None`
    没查（没给预算）`"incomplete"`         `True`        `False`         查了：预算缺键`"rounds"`             `True`        
    `False`         查了：轮数用尽`"depth"`              `True`        `False`         查了：深度到顶
    ====================  ============  ==============  ==========================
    刻意不放进 `schema.py`（那是禁 AI 区，而且这是工具层的返回词表，不是跨模块的领域词表）：`tests/test_tools_attack_graph_fixes.py` 逐支穷举这个函数与 
    `can_derive` 的全部分支，把这五个取值钉住 —— 新增取值会红。
    """
    chk = check_budget(budget)
    if not chk["checked"]:
        return {**chk, "allowed": None, "blocked_by": "not_checked"}
    if not chk["complete"]:
        return {**chk, "blocked_by": "incomplete"}
    assert budget is not None
    mr = _budget_int(budget, "max_rounds")
    md = _budget_int(budget, "max_depth")
    if rounds_done >= mr:
        return {
            **chk,
            "allowed": False,
            "blocked_by": "rounds",
            "reason": f"轮数已用尽 {rounds_done}/{mr} ⇒ 停止（此时必须交出 best_partial，而不是谎报成功）",
        }
    if depth >= md:
        return {
            **chk,
            "allowed": False,
            "blocked_by": "depth",
            "reason": f"嵌套深度已到上限 {depth}/{md} ⇒ 不再派生新的攻坚计划",
        }
    return {
        **chk,
        "allowed": True,
        "blocked_by": None,
        "reason": f"允许第 {rounds_done + 1} 轮（上限 {mr}）",
    }


def can_derive(budget: dict | None, *, depth: int) -> dict:
    """能否从当前深度派生一个子计划（`depth+1`）。
    与 `can_round` 分开是有意的：一个计划"自己还能跑"与"还能再分子问题"是两个独立的问题，共用一个布尔会让深度到顶的计划被误判成"该停了"。`blocked_by` 的取值必须把"没查"与"查了但不完整"分开：
    ====================  ============  ==============  ==========================情形 checked       allowed         blocked_by（受
    控值）====================  ============  ==============  ==========================没给预算（没查）         `False`       `None`
    `"not_checked"`预算缺键（查了、不完整）  `True`        `False`         `"incomplete"`派生后超过 `max_depth`   `True`        `False`
    `"depth"`可以派生                 `True`        `True`          `None`
    ====================  ============  ==============  ==========================修之前这里把前两行折叠成同一个 `blocked_by="incomplete"`。- 
    `"not_checked"` ⇒ 我们根本没拿到预算 ⇒ 该去把预算传进来（或承认这次判定没做）；- `"incomplete"` ⇒ 预算在、但缺键 ⇒ 该去补那几类键（`missing` 逐条列出）。把前者说成"信息不全"，调用方会以为"
    查过了、只是信息不全"，于是继续往下走—— 而它其实一个判定都没做（`DEVELOPMENT.md` §3 纪律 1 与纪律 5 的同一形态）。这也是模块 docstring 里那句"`can_round(budget, ...)` 同时检查两
    件事"的同一个教训：两件结果不同的事不许共用一个标签。`allowed` 同样是三态：`None` 表示没判定（没查），`False` 表示判定了、不许。与 `can_round` 的 `blocked_by="not_checked"` 那一
    支逐字同形（同一份口径）。
    """
    chk = check_budget(budget)
    if not chk["checked"]:
        return {**chk, "allowed": None, "blocked_by": "not_checked"}
    if not chk["complete"]:
        return {**chk, "allowed": False, "blocked_by": "incomplete"}
    assert budget is not None
    md = _budget_int(budget, "max_depth")
    if depth + 1 > md:
        return {
            **chk,
            "allowed": False,
            "blocked_by": "depth",
            "reason": f"当前深度 {depth}，派生后为 {depth + 1} > max_depth={md} ⇒ 不许再分子问题",
        }
    return {
        **chk,
        "allowed": True,
        "blocked_by": None,
        "reason": f"当前深度 {depth}，派生后为 {depth + 1} <= max_depth={md}",
    }


def pick_next_subgoal(subgoals: Sequence[dict]) -> dict:
    """选下一个要推进的子目标。确定性排序，不看运气。
    0. 「不在等子目标的」先选（见下面那一段 P4-7）； 1. `in_progress` —— 已经开始的最先接着做（避免半途而废的子目标永远烂在那里）； 2. 
    `todo` 且 `owner` 有明确归属 —— 可执行的优先； 3. `blocked` —— 排在最后（它需要先解决卡点，而不是重试）。
    `closed` / `dropped` / `supported_not_proved` 一律不选：前两者是终态，第三者表示"数值支持但没有证明" —— 它已经被推进到本
    框架能推进的尽头了，再选它只会把资源从真正待办的子目标上挪走（FC-22）。
    ## 0. `waiting_on`：父目标不许永远压住它派出去的子目标（`draft/44` 的 P4-7）
    改前的次序是"`in_progress` 最先"，而 `counterexample_request` / `reduction` 造出新子目标之后「父目标仍是 
    `in_progress`」 ⇒ 每一轮都重新选中父目标，新子目标永远停在`todo`（真机：`s1/s5/s6` 一直 `todo`，计划一轮一轮地在父目标上打转）。
    现在父目标身上会写一个 `waiting_on: [子目标号…]`（`agent_f._apply_round` 那一跳），这里按它排序：「只要它等的那几条里还有能干的（`todo`
    /`in_progress`），父目标就排到最后」。
    全部不可选时返回 ``{"picked": False, "reason": ...}`` ——不能返回 None 让调用方自己猜。
    """
    def rank(sg: dict) -> tuple:
        st = str(sg.get("status") or "")
        order = {"in_progress": 0, "todo": 1, "blocked": 2}
        return (order.get(st, 9), str(sg.get("sid") or ""))

    # 2026-10-16（亲测 D 的 `attack.*` 时抓到的）：这里原本直接过滤，于是状态写错
    # （我用 `pending`/`done`，而词表是
    # `("todo","in_progress","supported_not_proved","closed","blocked","dropped")`）
    # 会掉进下面那条"没有可推进的子目标" ⇒ 把「输入写错了」读成「确实没有待办」，
    # 正是本仓最在意的"没查成写成查了没有"。先校验词表，如实说清是输入的问题。
    # 每个子目标的状态只取一次：下面三条判据（词表校验 / 可推进池 / 能干的那几条）
    # 原先各对同一个字段做一次 `str(... or "")`；现在先配对成 (子目标, 状态)，共用同一批读数
    # （次序仍是输入次序，`pool` 的过滤与先后不变）。
    statuses = [(sg, str(sg.get("status") or "")) for sg in subgoals]
    unknown = sorted({st for _, st in statuses if st} - set(SUBGOAL_STATUSES))
    if unknown:
        return {
            "picked": False,
            "subgoal": None,
            "kind": "unknown_subgoal_status",
            "reason": (f"这些状态不在词表里：{unknown}；合法状态是 {list(SUBGOAL_STATUSES)}。"
                       "这一条**没说成**『没有可推进的子目标』—— 把输入写错读成『确实没有待办』，"
                       "会让上层以为攻坚已经无事可做。"),
        }
    pool = [sg for sg, st in statuses if st in ("in_progress", "todo", "blocked")]
    if not pool:
        return {
            "picked": False,
            "subgoal": None,
            "reason": "没有可推进的子目标（全部 closed/dropped/supported_not_proved 或列表为空）",
        }
    # 还在等的那几条里"能干的"（`todo`/`in_progress`）—— 等它们把活做完，父目标才回来。
    workable = {str(sg.get("sid") or "") for sg, st in statuses
                if st in ("todo", "in_progress")}

    def waiting(sg: dict) -> list[str]:
        return [str(x) for x in (sg.get("waiting_on") or []) if str(x) in workable]

    blocked_by_wait = {str(s.get("sid") or "") for s in pool if waiting(s)}
    # 全部都在等 ⇒ 不许判"没有可推进的"（那是把死锁读成"没事可做"），按原次序选一个。
    if len(blocked_by_wait) == len(pool):
        blocked_by_wait = set()

    def order_key(sg: dict) -> tuple:
        return ((1 if str(sg.get("sid") or "") in blocked_by_wait else 0),) + rank(sg)

    pool.sort(key=order_key)
    chosen = pool[0]
    sid = str(chosen.get("sid") or "")
    waited = waiting(chosen)
    reason = f"按确定性次序选中 {sid}"
    if sid in blocked_by_wait:
        reason += f"（在等 {waited}；它们都做完/被卡住之后它的次序会恢复）"
    return {"picked": True, "subgoal": chosen, "reason": reason}


def _root_for(root: Any, store: Any) -> Any:
    return root if root is not None else getattr(store, "root", None)


def _agent_for(store: Any):
    """构造一个 AgentF。惰性导入：agent_f 反向引用本模块，模块级导入会成环。

    ## 实例身份（K1/K2）：这一条断链的接点

    改前这里只传 `store`，`AgentF.actor` 恒为默认的 `"agent-F"` ⇒ 走工具路径的
    每一笔写盘（`claims.owner` / `events.actor` / `attack_plans.created_by` /
    `ARTIFACTS.producer`）都只剩角色字面量，两个 F 实例在盘上分不开
    （AUDIT-F 的最硬证据：本文件拆分前那五个写盘 handler 的旧实现 + `agent_f/core.py:631`）。

    现在身份由唯一来源 `identity.resolve_identity` 给：台账号 / 实例标签从
    `conductor.calling_as` 的挂点读（`AgentLoop._do_tool` 与 `LlmBackend.call`
    都把 `instance` 挂上），名册名与 `tasks.instance` 作为对账来源；解析到就按
    `agent-F-<规范标签>` 落，解析不到也不静默 —— `identity` 读数里的
    `attributed=False` + `conflict` 会随 `AgentF.identity` 带到写盘面。

    ## 两条装配期登记（`draft/44` J-07：工具路径拿不到 host 的装配上下文）

    1. 缝从 `agent_f.default_llm()` 取（`draft/39` §6.33 的 D42c）：真机里 M 派`F.step` 走的就是这一条工具路径，而
    host 那一侧接好的缝到不了这里 —— 于是 T2 第 14 趟（当时那个装配开关开着，它已于
    2026-10-26 删除）`F.step` 仍然连续 5 次
    `no_change`。 2. 配置从 `llmseam.role_config("F", <工作区根>)` 取（按 root 键，见那张表的 docstring）：不取的
    话 F 的预算四键在工具路径上永远是空 dict （`J-07` 实测：那四个键全仓无赋值点）。

    两条都没登记时与不传逐字同形（`llm=None` / `config=None ⇒ {}`）—— 那时 `attack.step`
    落 `dead_end(缺工具)` 并如实说缺缝（运行形态里 host 会无条件登记，所以这一档只出现在
    负控测试的打桩里）。
    """
    from ..agent_f import AgentF, default_llm  # 惰性：避免 tools ↔ agent 的循环导入
    from ..identity import resolve_identity
    from ..llmseam import role_config

    root = str(getattr(store, "root", "") or "")
    ident = resolve_identity(store, "F")
    return AgentF(store, llm=default_llm(), config=role_config("F", root),
                  actor=str(ident.get("actor") or ""), identity=ident)


#: `PlanError` 在工具层映射出的 `kind`。
#:
#: 为什么不叫 `"tool_error"`（修之前的形态）：`PlanError` 是具体的已知失败
#: （计划不存在 / 子目标缺 owner / 预算不完整），而 `tool_error` 是兜底的一档。
#: 调用方要靠 kind 决定"重试还是改输入"，两者混在一档就无法决定
#: （`DEVELOPMENT.md` §3 纪律 3：`refused` 与 `failed` 不许折叠）。
PLAN_ERROR_KIND = "plan_error"


def _plan_error_kind(exc: Exception) -> str:
    """取异常在工具层应映射出的 `kind`：先看它自己有没有带，再退回模块常量。

    若将来 `agent_f.PlanError` 带上 `kind` 属性（业务自报的具体失败类型，
    例如"预算不完整"与"计划不存在"分开），这里直接用异常自己说的 ——
    判据只有一份：异常自己声明它是什么，守卫不替它翻译第二遍。
    """
    return exc.kind if isinstance(getattr(exc, "kind", None), str) and exc.kind else PLAN_ERROR_KIND


#: 拒信的分档、落库事实、逐条诊断与审计痕迹都在 `refusalfault` 一个模块里
#: （两处要用它：这里与 `agent_f/step.py`；口径也自成一件事）。
#:
#: 这里只做转发：`FRAMEWORK_ERROR_KIND` / `REFUSAL_AUDIT_MARKER` 是两处共用的两个名字，
#: 判据本体（`FRAMEWORK_FAULTS` 那张类型表、落库读数、拒信正文）都在那边一句话说完。
from ..refusalfault import (FRAMEWORK_ERROR_KIND, REFUSAL_AUDIT_MARKER,  # noqa: E402
                            FRAMEWORK_FAULTS, LandingProbe, framework_failure,
                            product_problems, validation_failure)


def _guard(fn: Callable[[], Any], *,
           problems: Callable[[], Sequence[str]] | None = None,
           landing: Any = None, tool: str = "") -> ToolResult:
    """把已知的失败原因变成结构化失败，绝不让它逃成 `kind="unexpected"`。

    这是 `attack_tools` 与 `graph_tools` 共用的一份实现（FC-03：同一判据只有一份）；
    `graph_tools` 由 `from .attack_tools import _guard` 转发。

    [踩过] 为什么必须捕这三类（修之前的实测形态，`draft/28` §150）：`StoreError`（表不是
    合法 JSON / 锁超时 / 编号用尽）、`PlanError`（攻坚拒绝：计划不存在 / 子目标缺 owner /
    预算不完整）与 `ValueError`（`schema` 行校验）此前都逃成 `kind="unexpected"`，调用方
    分不清"重试可能成功"与"重试一百次也一样"。

    - `PlanError` 必须排在 ``except ToolError`` 之前：它是 `ToolError` 的子类，而
      `ToolError` 那一支刻意 `raise`（留给 `base.py::ToolRegistry.call` 映射成 `tool_error`）——
      否则"攻坚计划层面的拒绝"会被压成笼统的 `tool_error`，具体失败类型又丢一次。
    - `PlanError` 的类型要运行时取：`agent_f` 在模块级反向 import 本模块，模块级导入必
      成环；`except` 的表达式在异常真发生时求值，那时 `agent_f` 已装载完成。这样拿到的是
      模块当前属性（不是首次使用的缓存），`tests` 里换类也不会失效。
    - `ValueError` 分支的文案带具体原因（`e` 本身就是字段级报错，如
      `invalid literal for int() with base 10: 'abc'`）：只说"校验失败"没有可操作性，
      调用方要知道哪个字段读不动才能改输入。

    ## 分档（2026-11-20，真机 `projects/lp-ball-13` 的 P0-1/P0-2/P0-3）

    改前这一支只有一个 `except (ValueError, TypeError)`：框架自己的 `TypeError` 与
    模型的输入不合格拿到同一句「校验失败」＋ 一句无条件的「这一笔没有落库」，而校验器
    已经算出的逐条问题被顶掉。现在分成三档（判据本体在 `refusalfault`）：

    1. `PlanError` ⇒ 受控 `plan_error`（原样，一个字没动）；
    2. `FRAMEWORK_FAULTS` 那一族 ⇒ 受控 `framework_error`："这是框架侧的问题，不是你
       交的东西不合格、换措辞重试没有用"，并带校验器的逐条读数与盘上落库事实；
    3. `ValueError` / `TypeError` 落到这里 ⇒ `validation_error`：逐条问题 ＋ 可执行改法。

    落库那一句只照 `landing`（`refusalfault.LandingProbe`：调用前后各读一次盘）说，
    三态（已落库 / 没有 / 查不到），不再由异常路径直接断言"没有落库"。

    参数：`problems`（一次只读重算，给校验器已算出的逐条问题；不传 ⇒ 这一档不带逐条
    读数）、`landing`（`LandingProbe`：写盘的入口传）、`tool`（工具名，进 `meta`）。
    """
    try:
        return ok(fn())
    except _plan_error_type() as e:
        return fail(f"攻坚计划被拒绝：{e}", kind=_plan_error_kind(e), reason=str(e))
    except FRAMEWORK_FAULTS as e:
        text, meta = framework_failure(e, problems=problems, landing=landing, tool=tool)
        return fail(text, **meta)
    except (ValueError, TypeError) as e:
        # 2026-10-17（子代理 tools 根因 C）：`budget` 在 schema 里是 `{"type":"object"}`
        # 无 properties ⇒ 内层值从没被校验；`int(None)` / `int([])` 抛 TypeError 穿过守卫。
        # 2026-11-20（本档）：预算那几个键改成在 `can_round` / `can_derive` 里显式校验
        # （`_budget_int`）⇒ 模型输入写坏是逐字带键名的 ValueError，不再是裸 TypeError；
        # 这一支留 `TypeError` 只为负控（把类型表清空时它要能回到这一档）。
        # `PlanError` 是 `ToolError` 子类、不是 `ValueError`，所以这一支抓不到它。
        text, meta = validation_failure(e, problems=problems, landing=landing, tool=tool)
        return fail(text, **meta)
    except ToolError:
        # 工具层自己的异常（参数错 / 未接线）上抛，由 `ToolRegistry.call` 映射。
        raise
    except StoreError as e:
        return fail(
            f"存储故障：{type(e).__name__}: {e} ⇒ **没查成**（不是'没有记录'）。"
            "请先修复/重建该表",
            kind="store_error",
            reason=str(e),
        )


def _plan_error_type() -> type:
    """`agent_f.PlanError` 的类型对象（运行时取，见 `_guard` 的 docstring）。

    为什么不在模块级取：`agent_f` 在模块级反向 import 本模块，模块级取必成环。
    为什么不在函数体里每次 `from ..agent_f import PlanError`：可以那样写，
    但这里显式收成一个具名函数，好让"这个类型是运行时绑定的"这件事
    只有一个落点（下一个人不必去猜 `except` 里的名字从哪来）。
    """
    from ..agent_f import PlanError  # 惰性：避免 tools ↔ agent 的循环导入

    return PlanError


@tool(
    "attack.check_budget",
    "检查攻坚预算是否齐全、能否再开一轮（四类键缺一不可）。",
    {
           "type": "object",
           "properties": {
            "budget": {"type": "object",
                   "description": "三维预算，四类键缺一不可（FC-18）：{max_rounds, max_parallel_subgoals, max_persist_attempts, max_depth}"},
            "rounds_done": {"type": "integer", "minimum": 0},
            "depth": {"type": "integer", "minimum": 0},
           },
           "required": ["budget"],
           "additionalProperties": False,
           },
    side_effect="none",
    roles=_READ_ROLES,
    # 2026-10-15 补齐（`draft/124` §17）：`returns` 只是台账/冻结快照的声明契约
    # （`tools/base.py::ToolSpec`：ToolFace 的 description 不带 returns，模型面看不到
    # 它）；缺的键会让契约与实跑分家，`test_no_tool_returns_a_top_level_key_it_does_not_declare`
    # 会红。
    # `blocked_by` 是"被谁挡住的"（预算不完整 / 已终结 / 该换下一层）。
    returns="{'checked','complete','missing','allowed','reason','blocked_by'}",
    tags=("attack", "budget"),
    scenario="每轮开跑前问一句「还能不能再开一轮」；缺键先补齐。",
    example="四类键齐、已跑 2 轮 → allowed + 余量；缺键 → allowed=false 并点名缺哪类。",
    example_code="attack.check_budget(budget={\"max_rounds\": 5, \"max_parallel_subgoals\": 2, \"max_persist_attempts\": 3, \"max_depth\": 2}, rounds_done=2, depth=1)",
)
def _attack_check_budget(budget, rounds_done=0, depth=0):
    """attack.check_budget 的工具体（`T-8`：从 `register` 里搬出来，判据一条没改）。

    注入值（无）由装配期用 `partial` 绑定，
    所以模型看到的签名与搬移前逐字相同。
    """
    return (
    _guard(
               lambda: can_round(budget, rounds_done=rounds_done, depth=depth)
               )
    )

@tool(
    "attack.pick_next_subgoal",
    "按确定次序选下一个要推进的子目标（开始过的优先，卡住的最后）。",
    {
           "type": "object",
           "properties": {"subgoals": {"type": "array", "items": {"type": "object"}}},
           "required": ["subgoals"],
           "additionalProperties": False,
           },
    side_effect="none",
    roles=_READ_ROLES,
    # ③（LEDGER-RETURNS-FIX，2026-11-22）：错误支多一格 `kind`（`unknown_subgoal_status`）——
    # 模型靠它区分「输入写错」与「确实没有待办」（`tests/test_attack_subgoal_status_vocab.py`）。
    returns="{'picked', 'subgoal', 'reason', 'kind'}；最后一格只在状态不在词表时出现"
            "（值 unknown_subgoal_status，此时 picked=false、subgoal=null）",
    tags=("attack",),
    scenario="手头有多个子目标、不知道先推哪个时用它。",
    example="三个子目标里有一个已开工 → picked 指向它，卡住的排最后。",
    example_code="attack.pick_next_subgoal(subgoals=[{\"sid\": \"s1\", \"text\": \"先证引理 L2\", \"status\": \"todo\"}, {\"sid\": \"s2\", \"text\": \"再证主定理\", \"status\": \"in_progress\"}, {\"sid\": \"s3\", \"text\": \"补边界情形\", \"status\": \"blocked\"}])",
)
def _attack_pick_next_subgoal(subgoals):
    """attack.pick_next_subgoal 的工具体（`T-8`：从 `register` 里搬出来，判据一条没改）。

    注入值（无）由装配期用 `partial` 绑定，
    所以模型看到的签名与搬移前逐字相同。
    """
    return _guard(lambda: pick_next_subgoal(subgoals))

# TOOLFACE-CLEAN 片6 原文（已从三段搬走）：「零落行」—— 拒绝时一行都不写是内部的落库事实（`AgentF.create_plan` 只抛错、事务未提交）；模型要知道的是「整笔拒」。
@tool(
    "attack.create_plan",
    (
            "为难题立项：预算四类键缺一不可；子目标要带 sid/text/owner 且 testable 非空，缺则整笔拒；同 problem_key 有未终结计划回已有 plan_id。"
            ),
    {
           "type": "object",
           "properties": {
            "problem": {"type": "string"},
            "problem_key": {"type": "string"},
            "for_question_id": {"type": "string"},
            "subgoals": {"type": "array", "items": {"type": "object"}},
            "budget": {"type": "object",
                   "description": "三维预算，四类键缺一不可（FC-18）：{max_rounds, max_parallel_subgoals, max_persist_attempts, max_depth}"},
            "depth": {"type": "integer", "minimum": 0},
            "parent_plan_id": {"type": "string"},
           },
           "required": ["problem", "problem_key"],
           "additionalProperties": False,
           },
    side_effect="write_local",
    roles=_WRITE_ROLES,
    # 键名逐个从实现读出（`agent_f.AgentF.create_plan`）：四条分支（成功 / 判重命中 /
    # 预算被拒 / 缺 testable）的键集合逐字相同 —— 两套键之间必然有一格"声明了却永远不
    # 出现"或"出现了却没声明"。拒绝那两支配 `missing` / `kind` / `error` /
    # `refusal_reason` / `subgoal_id`；`ok` 三态都有（`False` = 这一笔被拒，不是"执行完成"）。
    returns=("{'ok','created','plan_id','duplicate','status','created_by','budget',"
             "'subgoals','reason',"
             "'missing','kind','error','refusal_reason','subgoal_id'}"
             "（四条分支键集合相同；被拒那一支配 missing / kind / error / refusal_reason，"
             "而 status / subgoals 是空读数）"),
    tags=("attack", "plan"),
    scenario="难题要拆子目标、要预算封顶时立项；只查现状用 attack.status。",
    example="立一条带子目标的计划 → created + plan_id；同 key 再立回已有的那一条。",
    example_code="attack.create_plan(problem=\"证明 R(3,4)=9\", problem_key=\"ramsey-r34\", subgoals=[{\"sid\": \"s1\", \"text\": \"穷举 n<10\", \"owner\": \"F\", \"testable\": \"脚本跑出 9 且无反例\"}], budget={\"max_rounds\": 5, \"max_parallel_subgoals\": 2, \"max_persist_attempts\": 3, \"max_depth\": 2})",
)
def _attack_create_plan(_need_store, store, problem, problem_key, for_question_id=None, subgoals=None, budget=None, depth=0, parent_plan_id=None):
    """attack.create_plan 的工具体（`T-8`：从 `register` 里搬出来，判据一条没改）。

    注入值（_need_store, store）由装配期用 `partial` 绑定，
    所以模型看到的签名与搬移前逐字相同。
    """
    return (
    _need_store("attack.create_plan")
               or _guard(
                   lambda: _agent_for(store).create_plan(
                       problem,
                       problem_key,
                       for_question_id=for_question_id,
                       subgoals=subgoals,
                       budget=budget,
                       depth=depth,
                       parent_plan_id=parent_plan_id,
                   ),
                   landing=LandingProbe(store),
                   tool="attack.create_plan",
               )
    )

# TOOLFACE-CLEAN 片6 原文（已从三段搬走）：「status→abandoned ＋ history 落一行」—— 计划行上的状态位与 history 字段是内部存储布局（`AgentF.abandon_plan` 改 status、把这一次追加进 history）；模型要知道的是「状态改为已放弃、留一条变更记录」。
@tool(
    "attack.abandon_plan",
    (
            # 业主 2026-11-13（更正后）：plan 级理由三档 —— math_error / difficulty /
            # 不再需要；「需要调整」不是理由，是"不再需要放弃原 plan + 新开一条"的组合操作。
            "放弃一条计划（math_error/difficulty/不再需要）：math_error 给 basis，difficulty 另给 difficulty＋salvaged。"
            ),
    {
           "type": "object",
           "properties": {
            "plan_id": {"type": "string"},
            "reason": {"type": "string", "enum": list(PLAN_ABANDON_REASONS)},
            "basis": {"type": "string",
                      "description": "证据正文：math_error 点出哪一步/错的是什么；difficulty 说清难在哪"},
            "difficulty": {"type": "string",
                           "description": "difficulty 档必填：一句困难描述（卡在哪条引理/哪一步/哪条假设）"},
            "salvaged": {"type": "array", "items": {"type": "object"},
                         "description": "difficulty 档必填：旧证明里可取之处拆成的引理，每条给 {label, stmt_id}"},
           },
           "required": ["plan_id", "reason"],
           "additionalProperties": False,
           },
    side_effect="write_local",
    roles=_WRITE_ROLES,
    # 键名从实现读出（`agent_f.AgentF.abandon_plan`）：成功支的键集合固定
    # （拒绝一律 `PlanError` ⇒ 工具层受控 `plan_error`，不在这份 returns 里）。
    returns=("{'ok','kind','error','refusal_reason','plan_id','status','reason',"
             "'abandoned','history_len','at'}"),
    tags=("attack", "plan"),
    scenario="真放弃才用它；已终态（finish/已放弃/stalled/有支持未证）不许再放弃。",
    example="math_error 放弃 → abandoned + 变更记录；已 finish 的再放弃被拒，要调整就放弃后重开。",
    example_code="attack.abandon_plan(plan_id=\"plan-000001\", reason=\"difficulty\", basis=\"卡在引理 L3 的界估计\", difficulty=\"缺一条可用的尾界\", salvaged=[{\"label\": \"引理 L2\", \"stmt_id\": \"000042\"}])",
)
def _attack_abandon_plan(_need_store, store, plan_id, reason, basis="",
                         difficulty="", salvaged=None):
    """attack.abandon_plan 的工具体（注入 `_need_store` / `store`，与另外几件同形）。"""
    return _need_store("attack.abandon_plan") or _guard(
        lambda: _agent_for(store).abandon_plan(
            plan_id, reason=reason, basis=basis, difficulty=difficulty,
            salvaged=salvaged),
        landing=LandingProbe(store, plan_id),
        tool="attack.abandon_plan",
    )

# TOOLFACE-CLEAN 片6 原文（已从三段搬走）：「按 owner 分派」—— `owner` 是内部派发概念（`agent_f/step.py` 按 owner 字段挑执行者）；模型要知道的是「按角色分派」。
@tool(
    "attack.step",
    (
            # 摘要只留一句指路（压缩批次的体量口径按全 cohort 算，见
            # `tests/test_tool_descriptions_are_compressed.py`）：完整教法在 `product`
            # 那一格的 description 与 `specs/f.py` 的 policy 里，不在这儿铺开。
            "推进攻坚计划一轮：按角色分派（E 实验 / A 检索 / B 重抽取 / F 自推），C/D 无推理入口记 no_change；交证明用 `product`。"
            ),
    {
           "type": "object",
           "properties": {
            "plan_id": {"type": "string"},
            "product": AR.HANDED_PRODUCT_SCHEMA,
           },
           "required": ["plan_id"],
           "additionalProperties": False,
           },
    side_effect="write_local",
    roles=_WRITE_ROLES,
    # 键名从实现读出（`agent_f.AgentF.step`）：`sid` 是被推进的那个子目标的代号（没有可
    # 推进的子目标时为 null）；`budget_known` / `budget_reading` 是这一轮的预算读数
    # （P-09：读不到也如实给，`status="unknown"` + `why`）。其余键同理只加不减：逐条交差
    # 读数（`agent_f/delivery.py::delivery_summary`）、收工那几格（`agent_f/step.py` 的
    # `_CLOSE_KEYS`）、这一轮这一份的四档 `delivery_state` / `delivery_label` 与收工自动
    # 提交读数。声明漏一格，模型（读的就是这段 `returns`）就不知道那一格存在 —— 缺一格
    # 就是撒谎。`delivery_state_plan` / `delivery_label_plan` 是整份任务的读数
    # （`delivery_summary` 的 `state`），与"这一轮这一份"那三格是两件事。
    returns=("{'plan_id','round','sid','action','outcome','status','plan_state','budget_left',"
             "'reason','budget_known','budget_reading',"
             "'delivery','delivered',"
             "'v_sign','delivery_state','delivery_label',"
             "'total','signed_count','pending_count','unsigned_count',"
             "'proof_count','proof_output_count','proof_statements','draft_count',"
             "'abandoned_count','abandoned_statements',"
             "'unfinished','unfinished_count','trail','trail_required',"
             "'legal_exits','exits_note','legal_stop','is_failure','close_problems',"
             "'coverage','coverage_reading','coverage_ratio','coverage_why',"
             "'auto_submit','auto_submitted','auto_submitted_count','still_unsubmitted',"
             "'delivery_state_plan','delivery_label_plan','self_assessment'}"),
    tags=("attack", "loop"),
    scenario="计划已立、要推进一轮时用它；只读现状用 attack.status。",
    example="交一份证明 → 落 manuscripts/F/f-proof-<稿号>.md（旧落点 reports/ 不再支持），回交付与收工读数。",
    example_code="attack.step(plan_id=\"plan-000001\", product={\"kind\": \"proof\", \"proposition\": \"对任意正整数 n，R(3,4)=9。\", \"steps\": [{\"text\": \"由定义直接得到。\", \"cites\": [\"stmt:000042\"]}]})",
)
def _attack_step(_need_store, store, plan_id, product=None):
    """attack.step 的工具体（`T-8`：从 `register` 里搬出来，判据一条没改）。

    注入值（_need_store, store）由装配期用 `partial` 绑定，
    所以模型看到的签名与搬移前逐字相同。

    `product` 是 2026-11-11 新增的可选入口（`attackround.HANDED_PRODUCT_SCHEMA`）：
    给了就把 F 写好的那一份交给 `AgentF.step` 走既有的产物校验与落稿路径；
    不给就原样调 `step(plan_id)` —— 老路一个字节没变。

    2026-11-20（P0-2/P0-3）：这一支给 `_guard` 多两样读数 —— `landing`（调用前后各读
    一次盘：拒信里"有没有落库"只许照它说）与 `problems`（校验器已经算出的逐条问题：
    异常路径也要带出去，旧代码把它吞掉了）。
    """
    missing = _need_store("attack.step")
    if missing is not None:
        return missing
    landing = LandingProbe(store, plan_id)
    # 老路（没交 product）没有可校验的那一份 ⇒ 这一档不带逐条读数（"没查"不许折成"0 条"）。
    problems = partial(product_problems, product) if product is not None else None
    if product is None:
        return _guard(lambda: _agent_for(store).step(plan_id),
                      problems=problems, landing=landing, tool="attack.step")
    return _guard(lambda: _agent_for(store).step(plan_id, product=product),
                  problems=problems, landing=landing, tool="attack.step")

@tool(
    "attack.status",
    "读攻坚计划的可读视图（子目标状态、预算余量、history 尾）。",
    {
           "type": "object",
           "properties": {"plan_id": {"type": "string"}},
           "required": ["plan_id"],
           "additionalProperties": False,
           },
    side_effect="read",
    roles=_READ_ROLES,
    # 键名逐个从实现读出（`agent_f.AgentF.status`）：计划不存在时只有
    # `checked`/`plan_id`/`reason` 三个键（`checked=False` ⇒ 没查），存在时
    # 有全部 21 个键；这里写的是"计划存在"那一支的键集合。
    # 2026-11-03（p233）：`delivery`（逐条交差读数，`agent_f/delivery.py`）补进声明。
    returns="{'checked','plan_id','delivery','problem','problem_key','for_question_id','status','rounds','budget','budget_left','depth','parent_plan_id','subgoals','subgoal_counts','best_partial','history_len','history_tail','created_at','updated_at','reason','stale_blocked'}",
    tags=("attack",),
    scenario="每轮开跑前 / 收工前看一眼计划到哪了。",
    example="开跑前看计划 → 子目标状态 + 预算余量 + 最近几条变更。",
    example_code="attack.status(plan_id=\"plan-000001\")",
)
def _attack_status(_need_store, store, plan_id):
    """attack.status 的工具体（`T-8`：从 `register` 里搬出来，判据一条没改）。

    注入值（_need_store, store）由装配期用 `partial` 绑定，
    所以模型看到的签名与搬移前逐字相同。
    """
    return _need_store("attack.status") or _guard(lambda: _agent_for(store).status(plan_id))

@tool(
    "attack.list_plans",
    "列出攻坚计划（可按 problem_key 过滤）；F 只列自己名下，D/G/H 读口不收窄。",
    {
           "type": "object",
           "properties": {
            "problem_key": {"type": "string"},
            "include_terminal": {"type": "boolean"},
           },
           "additionalProperties": False,
           },
    side_effect="read",
    roles=_READ_ROLES,
    # 键名从一个真实调用读出（`AgentF.list_plans`）：`plans[]` 每项是
    # plan_id/problem_key/status/rounds/max_rounds/subgoals/depth 的摘要视图。
    returns="{'checked','total','plans','reason'}",
    tags=("attack",),
    scenario="不记得 plan_id、或想知道还有几条在飞时用它。",
    example="列未终结的计划 → total + plans[]；include_terminal=true 连已终结的一起列。",
    example_code="attack.list_plans(problem_key=\"ramsey-r34\", include_terminal=True)",
)
def _attack_list_plans(_need_store, store, problem_key=None, include_terminal=True):
    """attack.list_plans 的工具体（`T-8`：从 `register` 里搬出来，判据一条没改）。

    注入值（_need_store, store）由装配期用 `partial` 绑定，
    所以模型看到的签名与搬移前逐字相同。
    """
    return (
    _need_store("attack.list_plans")
               or _guard(
                   lambda: _agent_for(store).list_plans(
                       problem_key=problem_key, include_terminal=include_terminal
                   )
               )
    )

#: 装配清单（`T-8`）：`(工具体函数, 需要从装配期注入的名字)`。
#: 声明随函数走（`@tool` 写进 `fn.__tool_spec__`），这里只列装配要做的事。
_TOOL_FUNCTIONS: tuple[tuple[Callable[..., Any], tuple[str, ...]], ...] = (
    (_attack_check_budget, ()),
    (_attack_pick_next_subgoal, ()),
    (_attack_create_plan, ('_need_store', 'store')),
    (_attack_abandon_plan, ('_need_store', 'store')),
    (_attack_step, ('_need_store', 'store')),
    (_attack_status, ('_need_store', 'store')),
    (_attack_list_plans, ('_need_store', 'store')),
)


def register(
    registry: ToolRegistry,
    *,
    store: Any = None,
    root: Any = None,
    **_: Any,
) -> None:
    """装配 F 可见的攻坚工具。

    ``store`` 为 None 时三个需要存储的工具照样注册，调用时返回
    ``ok=False, kind="not_wired"``（FC-08）。不这样做的话，"没接线"会以
    "计划不存在"的形式出现在调用方眼里 —— 那是把"我们没接上"说成了
    "这个东西不存在"。
    """
    root = _root_for(root, store)

    def _need_store(tool: str):
        if store is None:
            return fail(
                f"{tool} 未接线：装配时没有提供 store。"
                "**未接线不等于'没有计划'**",
                kind="not_wired",
            )
        return None

    _bound: dict[str, Any] = {}
    _bound['_need_store'] = _need_store
    _bound['store'] = store
    for _fn, _deps in _TOOL_FUNCTIONS:
        registry.register(replace(_fn.__tool_spec__,
                                  handler=partial(_fn, *[_bound[k] for k in _deps])))
