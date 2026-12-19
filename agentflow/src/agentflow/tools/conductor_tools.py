"""主控工具：给主控 M 配手与眼。

`registry.for_role("M") == []` —— 主控此前一件工具都没有：它作为确定性执行者能被
`Conductor` 调用，却没有"派活"这个动作可用；一句"评审这篇论文并给我更好的论文包"要落地，
只能靠调用方在代码里替它把 `plan` 拼出来 —— 那不是主 Agent，那是"人在派活"。
本模块只提供两件事：能不能做（闸门在 `Conductor` 内部：`ALLOWED_EDGES` / `CAPABILITIES` /
参数接缝 / `policy` 四上限 / 预算）与做了什么（`tasks` 台账）。

工具面（一个模块一个组前缀：`conductor.`）：

| 工具 | 侧效 | 作用 |
|---|---|---|
| `conductor.summon` | write_local | 唯一的派活动作（过全部闸门） |
| `conductor.ledger` | read | 看台账：派了什么、被拒什么、剩多少 |
| `conductor.stop` | write_local | 优雅停止：不再新开任务 → 等在飞收尾 → 合成终态（无僵尸）→ 落续跑简报 |
| `conductor.resume_brief` | read | 读续跑简报（做了什么 / 剩什么 / 从哪继续） |
| `conductor.cancel` | write_local | 硬取消（不等收尾，协作式） |
| `conductor.ensure_project` | write_local | 冷启动 / 热启动由 M 决定（四态如实给） |
| `conductor.state` | read | 只读状态视图（给 M 判断用） |
| `conductor.role_spec` | read | 某角色的描述（职责 / 交付 / 边界 / 政策 / 立场；不列动作与工具名） |
| `conductor.summon_many` | write_local | 批量派活（分波与峰值在返回里；同角色多实例） |
| `conductor.acceptance` | read | 读项目的验收表（哪几行成立、读数原文可引用） |
| `conductor.closing` | read | 跑收工门八格 + 同一次调用里的内容级验收读数（两层各自三态）。一份权威结论（`closing_verdict`）：八格全 pass ∧ M 交的 `goal_met` ∧ 名册全部销号 ∧ 程序都停了 ∧ 没有 blocker；`can_close` / `machine_pass` / 退出码全由它派生（`machine_pass` 只是其中"八格轴"的读数）。`paper` 不是门，落 `readings.paper` 由 M 判断 |
| `conductor.board` | read | 板上还挂着什么（工作项 + 走到哪一档 + 谁读的） |

写侧工具改的是编排状态（台账行、取消信号、工作区目录、停止回执）：
`CAPABILITIES["M"] = ()`（零动作）与 `WRITE_SETS["M"] = {}`（不写领域表）一个字都没动 ——
领域表仍然只有 A–H 能写。
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from .. import litread as _LR
from .. import policy as P
from .. import schema as S
from ..cancellation import CANCEL_CODES
from ..conductor import (ACTIVE_AGENT_STATES, AGENT_STATE_FLYING, AGENT_STATE_LABELS,
                         AGENT_STATE_SILENT, AGENT_STATE_UNKNOWN,
                         DEFAULT_FANOUT_WAIT_SEC, ESCALATE_KINDS,
                         RETIRE_REFUSAL_TARGET_NOT_SILENT, Conductor, NotWiredError,
                         SummonResult, agent_states, clock_waiters, current_caller_role,
                         current_session, current_task_id, program_span_text,
                         programs_refusal, retire_refusal, state_counts)
from . import (READ_ONLY_ROLES, UNIVERSAL_TOOLS, ToolError, ToolRegistry, ToolResult, fail,
               is_universal_tool, ok, tool)

#: 一个工作区一个主控（键 = store 根路径）。主控是会话状态：
#: 预算、台账、取消信号必须跨多次工具调用连续，否则每次派活都是一个新主控。
_CONDUCTORS: dict[str, Conductor] = {}


def conductor_for(store: Any, *, policy: Any = None,
                  role_registry: Any = None, backend: Any = "local") -> Conductor:
    """取（或建）这个工作区的主控实例。同一个 `store.root` 永远拿到同一个实例。

    这里显式给 `fanout_wait_sec=DEFAULT_FANOUT_WAIT_SEC`（所有者 2026-10-08：
    「当达到派活上限后，父智能体或主控只可等待子智能体返回结果」）——
    真跑批的那一处由这里决定；`Conductor` 自己的默认值是 0（不阻塞库的其它调用方）。
    """
    root = str(Path(getattr(store, "root", ".")).resolve())
    if root not in _CONDUCTORS:
        _CONDUCTORS[root] = Conductor(store, policy=policy, registry=role_registry,
                                      backend=backend,
                                      fanout_wait_sec=DEFAULT_FANOUT_WAIT_SEC)
    return _CONDUCTORS[root]


def reset_cache() -> None:
    """清掉主控缓存（只给测试用：换一个工作区就换一个主控）。"""
    _CONDUCTORS.clear()


def cached_conductor(store: Any) -> Conductor | None:
    """这个工作区「已经存在」的主控实例；没有就返回 `None`（「绝不顺手建一个」）。
    
    ## 为什么要与 `conductor_for` 分开
    
    `conductor_for` 是"取（或建）"，它建出来的那个主控没有角色登记表、没有 policy （`registry=None`）。谁先在装配之前叫它一次，后来的 
    `wired_llm_conductor` 就会按缓存静默复用到那个空壳 —— 于是"我要的是接了线的主控"与"实际跑的是空壳"在读数上长得一模一样（这条缓存纪律写在 
    `host.wired_llm_conductor` 的 docstring 里，`conductor_for` 自己也写着）。
    
    所以"只想借用一下这一趟的主控身份说句话"的调用方（今天有两个调用点，都在 F 里：上报
    "E 缺模型缝"与"形式化子目标派不出去"，见 `agent_f/core.py::_escalate_missing_input`）只能
    借用「已经存在」的那一个；不存在时它必须如实说"这一层没接到主控"，而不是为了发一条消息把会话的主控建歪。
    """
    return _CONDUCTORS.get(str(Path(getattr(store, "root", ".")).resolve()))


#: `payload_preview` 的字数上限（`draft/37` §130）。
#:
#: 为什么要把它给主控：`SummonResult.payload` 是「动作的返回值」 —— 而此前
#: `_summon_dict` 只回任务元数据（status/outcome/detail），返回值的「一个字都不给」。
#: 真机后果（T2 第 4 趟，95 个任务）：主控只能靠反复 `fs.read data/*.json` 反推
#: 每个动作到底产出了什么；而 C 的八个动作「产物就是返回值本身」（只读分析）⇒
#: 召 C 等于什么都没拿到 ⇒ 那一趟 `role=C` 的任务是 「0 条」（不是 C 坏了，是它不可见）。
#: 2000 字沿用 `_write_task_digest` 的 `payload_preview` 口径（同一处量法，不另立一份）；
#: 要完整的那份就 `fs.read` `artifacts[0]`（`out/tasks/<task_id>.json`）。
PAYLOAD_PREVIEW_CHARS = 2000


def _summon_dict(res: SummonResult) -> dict:
    """把一次召唤的结果收成工具返回值（键与 `returns=` 声明逐字对应）。

    `draft/37` §130：除了任务元数据，还要带上「动作返回值的预览」与「完整那份的落点」
    —— 这是"主控能不能看见同伴产出了什么"的那条线。预览有上限（`PAYLOAD_PREVIEW_CHARS`），
    截断与否如实写在 `payload_truncated` 里（不许静默截断）。
    """
    payload = getattr(res, "payload", None)
    preview = ""
    size = 0
    keys: list[str] = []
    if payload is not None:
        try:
            blob = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)
        except Exception:  # noqa: BLE001 —— 编不出来就退回 `repr`（照样给出去，不吞）
            blob = repr(payload)
        size = len(blob.encode("utf-8"))
        preview = blob[:PAYLOAD_PREVIEW_CHARS]
        if isinstance(payload, Mapping):
            keys = sorted(str(k) for k in payload)
    return {"task_id": res.task_id, "role": res.role, "action": res.action,
            "status": res.status, "outcome": res.outcome,
            "refusal_reason": res.refusal_reason, "detail": res.detail,
            "error": res.error, "tokens": res.tokens, "usd": res.usd,
            "depth": res.depth, "elapsed_sec": res.elapsed_sec,
            "children": list(res.children or ()), "checked": res.checked,
            # ---- 名册那三格（2026-10-21 真机缺陷的读数面）：主控自己就是"派活的人"，
            # 它要能读回"这一条进名册没有、叫什么、没进的理由是什么"。改前这里一个字都
            # 没有，而真机 `projects/p3-verify` 恰恰就是主控用这个工具派的活 ⇒ 名册空了
            # 也没人读得出来（`roster_considered` 回答"走没走过漏斗"，是第三态）。
            "roster_name": str(getattr(res, "roster_name", "") or ""),
            "roster_problem": str(getattr(res, "roster_problem", "") or ""),
            "roster_considered": bool(getattr(res, "roster_considered", False)),
            # 兜底自愈「补了谁、补成什么名」也要交回派活方：父下一次按序号点名时，
            # 用的是它手上的"已用名"；这一格丢了，父会拿一个已经被自愈用掉的名字
            # 再点一次（`name_taken`），那个子代理直到收口前都没有名册行
            # （真机取证：V8 的回执里没有自愈用掉的 V9，下一次点名 V9 被拒）。
            "roster_note": str(getattr(res, "roster_note", "") or ""),
            "payload_preview": preview, "payload_bytes": size,
            "payload_keys": keys,
            "payload_truncated": size > PAYLOAD_PREVIEW_CHARS,
            "artifacts": list(getattr(res, "artifacts", None) or ())}


def _write_resume_brief(conductor: Conductor) -> dict:
    """落一份续跑简报，并返回它。

    这叫"续跑简报"而不是"计划"：它只记已经发生的事实（做到哪、剩什么、
    下一步从哪接），不替 M 决定下一步做什么。
    它是"优雅停止"与 kill 的唯一区别 —— 没有它，下一次热启动只能靠猜。

    落点是工作区根下的文件（与产物同族），不是领域表：
    `WRITE_SETS["M"] = {}` 管的是 store 的表，这条约束没有被动过。
    """
    rows = conductor.tree()
    counts: dict[str, int] = {}
    for r in rows:
        key = str(r.get("outcome") or r.get("status") or "?")
        counts[key] = counts.get(key, 0) + 1
    pending = [r.get("task_id") for r in rows
               if str(r.get("status")) in ("pending", "running")]
    brief = {
        "written_at": S.now_iso(),
        "tasks_total": len(rows),
        "outcome_counts": counts,
        "not_finished": pending,
        "verify_issues": conductor.verify_tasks(),
        "last_tasks": [{"task_id": r.get("task_id"), "role": r.get("role"),
                        "action": r.get("action"), "status": r.get("status"),
                        "outcome": r.get("outcome"),
                        "refusal_reason": r.get("refusal_reason")} for r in rows[-8:]],
        "how_to_continue": ("工作区已在手边时，直接 conductor.resume_brief / conductor.ledger"
                            "（view=\"stats\"）接着做，不要另建项目；要从默认 projects 目录进，"
                            "才用 conductor.ensure_project(start=\"auto\") 热启动。"
                            "本简报是事实记录，不代替判断。"),
    }
    try:
        root = Path(getattr(conductor.store, "root", "."))
        (root / "resume-brief.json").write_text(
            json.dumps(brief, ensure_ascii=False, indent=1, default=str) + "\n", encoding="utf-8", newline="\n")
        brief["path"] = str(root / "resume-brief.json")
    except OSError as exc:  # 简报写不进去必须如实说，不许当"停好了"
        brief["path"] = ""
        brief["write_error"] = f"{type(exc).__name__}: {exc}"
    return brief


def _relay_requests(conductor: Conductor) -> tuple[list[dict[str, Any]], str]:
    """把会话记录里的 `agent_summon_request` 整理成"受理了没有"的表。

    判据（刻意保守、可复算）：一条申请算已受理，当且仅当台账里存在一条
    `role == wants_role` 且 `action == wants_action` 的任务行，其 `started_at`
    不早于该申请的时刻。为什么用"之后有没有出现这个动作"而不是"M 明确说受理了"：
    后者是一个自然语言承诺，而前者是台账上的事实；两者不一致时该相信台账。

    返回 `(行, 没查成的原因)`：读不到 sessions 目录时返回空表 + 原因，
    调用方据此报 `relay_pending=None`（没查成 ≠ 没有申请）。
    """
    from .. import sessions as SS

    root = Path(getattr(getattr(conductor, "store", None), "root", "."))
    sess_dir = root / "sessions"
    if not sess_dir.is_dir():
        return [], f"没有会话目录 {sess_dir} ⇒ 读不到代唤申请（没查成，不是没有申请）"
    rows = [dict(r) for r in conductor.store.rows("tasks")]
    out: list[dict[str, Any]] = []
    try:
        files = sorted(sess_dir.glob("*.jsonl"))
    except OSError as exc:
        return [], f"列会话文件失败：{type(exc).__name__}: {exc}"
    for path in files:
        events, problems = SS.read_session(root, sid=path.stem)
        if problems:
            return [], f"读会话 {path.name} 失败：{problems[:1]}"
        for e in events:
            if e.get("kind") != "agent_summon_request":
                continue
            at = str(e.get("ts") or "")
            want_role = str(e.get("wants_role") or "")
            want_action = str(e.get("wants_action") or "")
            hit = next((r for r in rows
                        if str(r.get("role")) == want_role
                        and str(r.get("action")) == want_action
                        and str(r.get("started_at") or "") >= at), None) if at else None
            out.append({
                "role": str(e.get("role") or ""),
                "wants_role": want_role,
                "wants_action": want_action,
                "refusal_reason": str(e.get("refusal_reason") or ""),
                "at": at,
                "fulfilled": hit is not None,
                "fulfilled_by_task": str(hit.get("task_id") or "") if hit else "",
            })
    return out, ""


# TOOLFACE-CLEAN（业主 2026-11-22：实现只留在代码注释里）
# 旧 summary 的实现细节，逐字搬到这里（模型面只留能力与用法）：
# 旧 summary 的实现：闸门共五道（出边 / 动作表 / 参数接缝 / policy 四上限 / 预算），
# 全在 `Conductor.summon` 内部判；被拒时回 `refusal_reason`。闸拒（业主 2026-12-10：
# "闸拒就不该出实例"）不建台账行、不占号，留痕落 `out/roster/refusals/dispatch/`；
# 越过闸门之后被角色拒的（`not_wired` / 业务拒绝）才有行。模型面只说这条后果。
@tool(
    "conductor.summon",
    '派活：把活交给某个角色（只写是什么活，怎么做由它定）。不能派、参数不合或被拒时回 refusal_reason，并落台账',
    {
        "type": "object",
        "properties": {
            "target_role": {"type": "string", "description":
                            "被召唤的角色代号（能不能派它、你有哪些出边，见伙伴表）"},
            # 「2026-10-16（业主口径 S2 最终形态）」：`action` 「整个摘掉」 ——
            # 「一致改成 task 必填，action 不填」「action 完全不用父代理填」。
            # 派活只有 `target_role` + `task`；点哪个动作是被派者自己的事。
            "task": {"type": "string", "description":
                     "**必填**：这一趟派给它的是什么活（写清做什么；可带起手建议，怎么做由它定）"},
            "params": {"type": "object", "description": "动作参数（按参数的 schema 校验）"},
            "input_key": {"type": "string", "description": "同一祖先链上去重用的键（防活锁）"},
        },
        # 2026-10-16（口径 S2）：「`task` 进必填、`action` 可选」（与形状面／广告面一致）。
        "required": ["target_role", "task"],
        "additionalProperties": False,
    },
    side_effect="write_local",
    roles=("M",),
    returns=("{'task_id','role','action','status','outcome','refusal_reason','detail',"
             "'error','tokens','usd','depth','elapsed_sec','children','checked',"
             "'roster_name','roster_problem','roster_considered','roster_note',"
             "'payload_preview','payload_bytes','payload_keys','payload_truncated','artifacts'}"),
    scenario='要让别的角色干一件事时用它；能派谁见伙伴表',
    example='让 D 为一条定理写证明：回 task_id 与运行结局；被拒看 refusal_reason',
    example_code='conductor.summon(target_role="D", task="为定理 thm:main 写证明稿")',
)
def conductor_summon(_conductor, target_role: str, task: str, params: dict | None = None,
                     input_key: str = "") -> ToolResult:
    """工具体：一次派活。闸门全在 `Conductor.summon` 内部；闸拒不建行（只落拒绝流水）。

    2026-10-16（口径 S2「M 只派活」）：`action` 可以为空 —— 那就是「只派活」，
    由被召唤的角色跑自己的循环、按自己的能力范围选动作；此时 `task` 必填
    （"接活的人得知道自己该干什么"）。与 `_do_summon` 同一套，不另立规矩。
    """
    # 形参刻意不叫 `role`：`ToolRegistry.call(..., role=...)` 的 `role` 是
    # 调用方角色（`P-14` 的调用期权限判据，`None` 一律拒）。撞名会让模型传的
    # `role` 被读成"调用者是谁" —— 既拿不到目标角色，又会改变权限判据的输入。
    # 同理不许叫 `name` / `args` / `budget` / `spill_root`（都是 `call` 自己的形参）。
    #
    # 召唤方身份用 `S.CONDUCTOR_ROLE`（"M"）而不是自造的 "agent-M"：
    # 它是一个受控词表（`schema.ROLES` ∪ {M}），自造值会被 `Conductor` 拒为
    # `unknown_role` —— 实测撞过（fail-closed 生效，没有静默放行）。
    #
    # `input_key` 是循环检测的键（同一 `(role, action, input_key)` 出现在祖先链上
    # 才算循环）：不给会被 `verify_tasks` 报 `task_without_input_key`。
    if not str(task or "").strip():
        raise ToolError("派活必须写清是什么活：`task` 必填"
                        "（否则接活的人不知道自己该干什么）")
    # 2026-10-16（口径 S2 最终形态）：「「不是忽略 action，是完全不要有填 action 的位置」」
    # ⇒ 形参里没有 `action`、条目里不读它；这一行那个 `""` 是「内部 API 的实参」
    # （`Conductor.summon(role, action, params)` 是 `pipeline`/`scheduler`/`deliver`
    # 也在用的内部接口，它保留动作那一格），「不是留给模型填的位置」。
    params = {**dict(params or {}), "task": str(task)}
    # 不给 `input_key` 时派生一个确定性键（与形状路径 `agent_loop._summon_key` 同一口径）。
    # 改前留空 ⇒ 这条"成功的召唤"在收工门的内容级验收里被点名
    # （`hops_have_readable_prompts`：这些成功的召唤没有 input_key ⇒ 说不清派下去的是什么），
    # 整趟 final_refused。真机 2026-12-16 projects/my-research-6 的 t-000199：M 调
    # conductor.summon 只给了 target_role + task。
    if not str(input_key or "").strip():
        input_key = _derived_input_key(str(task), params)
    res = _conductor().summon(target_role, "", params or {}, by=S.CONDUCTOR_ROLE,
                              input_key=input_key,
                              # 父必须是"发起这一趟的绝对编号"（与 `conductor.summon_many`
                              # 那一处同一条口径，2026-10-20 修孤儿行时补的）：改前这一格
                              # 缺 ⇒ 每条工具派出去的子行 `parent_task_id=None`，于是它既
                              # 不在任何人的名册上、也不占任何父的扇出。号从调用上下文
                              # 读（`calling_as` 挂上的就是这一趟的 `task_id`），不在这里拼。
                              parent_task_id=current_task_id() or None,
                              # 名册登记要用的任务原文：登记发生在 `summon` 的 [5b]，
                              # 简介没写时由秘书据它代写并留痕（2026-10-20 裁定）。
                              roster={"task": str(task)})
    data = _summon_dict(res)
    # ---- 回执里带"这次派活顺手认领了什么"（2026-12-11，审计 M-1）----------------
    #
    # 认领发生在 `Conductor.summon` 的前半（M 的单件派活会先扫一遍 `search_requests`），
    # 结果此前被丢掉 ⇒ M 只拿到一个计数。`Conductor.summon` 把那一句挂在结果的
    # `consume_receipt` 属性上（不是声明键：`returns=` 一个字节没动，模型面逐字不变），
    # 这里只把它接进 `detail` —— 回执本来就是"这一趟跑了什么"的那一句。
    receipt = str(getattr(res, "consume_receipt", "") or "")
    if receipt:
        head = str(data.get("detail") or "").strip()
        data["detail"] = f"{head}；{receipt}" if head else receipt
    return ok(data, **data)

def summon_many_payload(targets: list, why: str = "") -> dict[str, Any]:
    """工具面 `targets`（`target_role`）→ 形状面载荷（`role`），并把实例标签补齐。

    ## 为什么这一格必须只有一份（2026-11-02，83 的真机读数）

    `conductor.summon_many` 有两条入口：工具体（非循环调用方）与循环里的
    `_do_summon_many`（可抢占）。改前两边各写一份「`target_role` 怎么读、同角色多实例
    怎么补 `<角色>#N`」：形状那一路 2026-10-24 修成了可抢占（D-64），工具那一路还在
    阻塞（`run_plan()` 默认档 → `handle.results()` → `wait_all()`，无 timeout）——
    于是 83 上 M 在一次工具调用里零回合 6 778 秒，顶趟行永远 running，直到人工写
    `.agentflow-stop`。翻译与校验抽到这里之后，两条入口读同一份 `targets`，
    只剩「抢不抢」一个差别。

    返回 `{"targets": [{role, task, params, instance, input_key, brief}], "why": ...}`：
    键名是「形状路径」的（`_do_summon_many` 的入参形态），不是工具面的。
    受控拒绝照旧抛 `ToolError`（缺 `target_role` / 缺 `task` / 条目不是对象）。
    """
    # ---- 实例标签的自动补齐（2026-09-30，加在"用户要一批 B 同时干活"这条路上）
    #
    # 为什么要有它：并发多实例要求"同一角色的每个 target 给不同 `instance`"
    # （`policy._same_role_other_instance`），而模型在写一批 target 时经常不写
    # 那个标签 —— 于是三个 B 会被排成三波串行，而它看起来"派了三份活、都成功了"。
    # 那种失败不会报错，只是慢，正是最容易被读成"没问题"的形态。
    # 所以这里做一件确定性的事：同一个角色在一次批量里出现多次、且没给标签时，
    # 自动补上序号（`<role>#1`…），并在返回里逐项标 `auto_instance=True`。
    # 给了标签的一律尊重（那是调用方在明确指定"谁干哪一份"）。
    targets = list(targets or [])
    seen: dict[str, int] = {}
    for item in targets:
        if isinstance(item, Mapping) and not str(item.get("instance") or ""):
            role = str(item.get("target_role") or "")
            seen[role] = seen.get(role, 0) + 1
    auto: dict[str, list[str]] = {
        role: [f"{role}#{k}" for k in range(1, n + 1)] for role, n in seen.items() if n > 1
    }
    used: dict[str, int] = {}
    out: list[dict[str, Any]] = []
    for i, item in enumerate(targets):
        if not isinstance(item, Mapping):
            raise ToolError(f"targets[{i}] 必须是对象（收到 {type(item).__name__}）")
        target_role = str(item.get("target_role") or "")
        # 2026-10-16（口径 S2 最终形态）：条目里「不读 `action`」（模型没有那个位置可填）。
        if not target_role:
            raise ToolError(f"targets[{i}] 缺 target_role")
        work = str(item.get("task") or "").strip()
        if not work:
            raise ToolError(f"targets[{i}] 的 `task` 必填（这一件活是什么）")
        instance = str(item.get("instance") or "")
        if not instance and target_role in auto:
            used[target_role] = used.get(target_role, 0) + 1
            instance = auto[target_role][used[target_role] - 1]
        out.append({
            "role": target_role, "task": work,
            "params": dict(item.get("params") or {}),
            "instance": instance,
            "input_key": (str(item.get("input_key") or "")
                          or _derived_input_key(work, item.get("params"))),
            # 名册登记要用的那一格（2026-10-21）：工具的 schema 里没有 `brief` ——
            # 那是形状面 `summon_many` 的；这里容忍它存在，给了就用，没给由秘书代写。
            "brief": str(item.get("brief") or ""),
        })
    return {"targets": out, "why": str(why or "")}


def _derived_input_key(task: str, params: Mapping[str, Any] | None = None) -> str:
    """`input_key` 留空时的确定性派生（与形状路径 `agent_loop._summon_key` 同一口径）。

    `action` 是空串（模型面 `conductor.summon` 没有 action 位置）；`params` 带上
    `task`，与工具传给 `Conductor.summon` 的那一份同形 —— 同一件活再派一次得到
    同一个键，正是循环检测要抓的形状。
    """
    from ..agent_loop import _summon_key

    return _summon_key("", {**dict(params or {}), "task": str(task)})


# TOOLFACE-CLEAN（业主 2026-11-22：实现只留在代码注释里）
# 原文（旧 summary）：「按写集分波、线程池并发（上限 max_concurrency）」。并发是线程池、按写集分波是内部调度；模型要知道的是「按写集分波、同波并发上限」这件事的用法后果。
# 判据：`tests/test_tool_face_three_segments.py` 钉住这条 needle（'线程池'）
# 仍在注释里、且不在模型可见面上。
@tool(
    "conductor.summon_many",
    '一次派一批活：按写集分波并发（上限 max_concurrency）；同角色多实例各要 instance 标签才同波（缺省补 <角色>#N）。读 waves / concurrent_peak',
    {
        "type": "object",
        "properties": {
            "targets": {
                "type": "array",
                "minItems": 1,
                "maxItems": 8,
                "description": "一批派活（每项一条）",
                "items": {
                    "type": "object",
                    "properties": {
                        "target_role": {"type": "string", "description":
                            "被召唤的角色代号（能不能派它、你有哪些出边，见伙伴表）"},
                        # 2026-10-16（口径 S2 最终形态）：`action` 同样摘掉（与 `summon` 一致）。
                        "task": {"type": "string", "description":
                                 "**必填**：这件活是什么（可带起手建议）"},
                        "params": {"type": "object", "description": "动作参数"},
                        "instance": {"type": "string",
                                     "description": "实例标签；同角色不同标签 ⇒ 允许同波并发"},
                        "input_key": {"type": "string", "description": "去重/防活锁的键"},
                    },
                    "required": ["target_role", "task"],
                    "additionalProperties": False,
                },
            },
            "why": {"type": "string", "description": "这批活是为什么派的（写进日志，便于复盘）"},
        },
        "required": ["targets"],
        "additionalProperties": False,
    },
    side_effect="write_local",
    roles=("M",),
    returns=("{'count','ok_count','refused_count','failed_count','waves','max_wave',"
             "'concurrent_peak','elapsed_sec','why','results'}；results[] 每项是 "
             "{'role','action','instance','auto_instance','task_id','status','outcome',"
             "'refusal_reason','detail','error','tokens','usd','elapsed_sec','checked',"
             "'children','roster_name','roster_problem','roster_considered'}。"
             "循环里调它时另带三格（只加不减）：'preempted'（本步只等到 "
             "CHILD_STEP_WAIT_SEC 就返场）、'dispatched'（已派出的 task_id）、"
             "'running'（还没回来的 task_id —— 它们的结局在下一次返场投给你，"
             "别因为 status=running 就重派）"),
    scenario='要同时开几件活时用它；一件一件派用 summon',
    example='一次派 3 个 B 读不同批次：回 count / waves 与逐项结局',
    example_code='conductor.summon_many(targets=[{"target_role": "B", "task": "读第 1 批"}], why="并行读")',
)
def conductor_summon_many(_conductor, targets: list, why: str = "") -> ToolResult:
    """工具体：一次派一批活，走 `Conductor.run_plan`（分波 + 线程池 + 探针）。

    为什么要有它（2026-09-30）：`run_plan` / `run_waves` 这套并发引擎早就存在
    （分波按写集、同波线程池、`ConcurrencyProbe` 能证明区间重叠），但生产路径
    上零调用 —— 主控只能一次派一个，于是"并发开 3 个 B 读一批文献"在工具面上
    根本表达不出来。这个工具就是那条路。

    三态纪律：每一项都必须有自己的结局（`status`/`outcome`/`refusal_reason`），
    列表长度恒等于输入长度 —— "第 3 个被拒了"不许表达成"只有 2 个任务"。

    ## 循环里调它时，走的不是这个函数体（2026-11-02）

    `AgentLoop._do_tool` 把 `conductor.summon_many` 分派到 `_do_summon_many`（可抢占、
    句柄进本循环的挂账、返场投递 —— 与形状路径同一个执行体），因为可抢占要的是
    "本循环"，而工具体只有 conductor。这个函数体是「非循环调用方」（与判据里的直接
    调用）那一档：它按老语义阻塞到全部落定。两条入口的 `targets` 翻译共用
    :func:`summon_many_payload`，于是"读哪个键、怎么补实例标签"只有一份。
    """
    from .. import scheduler as SC

    c = _conductor()
    plan = summon_many_payload(targets, why)
    calls = [SC.TaskCall(
        # 2026-10-16（口径 S2 最终形态）：这里那个 `""` 是「内部 API 的实参」，
        # 不是留给模型填的位置（条目里没有 `action` 可读）。
        role=one["role"], action="",
        params={**dict(one.get("params") or {}), "task": str(one.get("task") or "")},
        by=S.CONDUCTOR_ROLE,
        # 2026-10-20：父必须是「发起这一批的那一趟的绝对编号」（改前这一格缺 ⇒
        # `TaskCall.parent_task_id` 走默认 `None` ⇒ 批量派出去的子代理在台账上
        # 全是孤儿，名册 owner 也落成空串/隐藏文件）。号从调用上下文读，
        # 不在这里拼（`calling_as` 挂上的就是这一趟的 `task_id`）。
        parent_task_id=current_task_id() or None,
        input_key=str(one.get("input_key") or ""),
        instance=str(one.get("instance") or ""),
        roster={"task": str(one.get("task") or ""),
                "brief": str(one.get("brief") or "")},
    ) for one in plan["targets"]]
    t0 = time.monotonic()
    results = c.run_plan(calls)
    elapsed = time.monotonic() - t0
    probe = getattr(c, "_last_probe", None)
    waves = [len(w) for w in P.waves_of(calls, limit=c.policy.max_concurrency)]
    items: list[dict[str, Any]] = []
    ok_count = refused_count = failed_count = 0
    for i, (r, call) in enumerate(zip(results, calls)):
        # 一个 call 的实例标签只取一次（原先 `instance` 在字面量里算两遍），
        # 三个计数也在这同一趟里数完（原先三个 sum 各扫一遍 results）。
        inst = str(getattr(call, "instance", "") or "")
        one = _summon_dict(r)
        one["instance"] = inst
        one["auto_instance"] = bool(
            inst.startswith(f"{call.role}#")
            and not str((targets[i] or {}).get("instance") or ""))
        items.append(one)
        ok_count += bool(getattr(r, "ok", False))
        refused_count += str(getattr(r, "outcome", "")) == "refused"
        failed_count += str(getattr(r, "status", "")) == "failed"
    payload = {
        "count": len(items),
        "ok_count": ok_count,
        "refused_count": refused_count,
        "failed_count": failed_count,
        "waves": waves,
        "max_wave": max(waves) if waves else 0,
        "concurrent_peak": int(getattr(probe, "peak", 0) or 0),
        "elapsed_sec": round(elapsed, 3),
        # `why` 恒在（没给就是空串）：声明了却"有时不给"会让读它的人
        # 把"这一次没给"读成"这个键不存在"（`returns=` 是契约，不是提示）。
        "why": str(why or ""),
        "results": items,
    }
    # 键表写在这里（字面量）而不是 `ok(payload, payload)`：本模块的工具体
    # 历史上都是"看不清的调用点"那一档，静态扫描读不出键；这一件刻意写成
    # 看得见的形态，于是"声明了哪些键"可以直接对着这段代码核。
    # （`test_tools_branch_key_sets` 的 `INVISIBLE_OK_SITES` 里
    # `conductor_tools.py` 的处数因此 +1，已同步改表。）
    return ok(payload, **payload)

# TOOLFACE-CLEAN（业主 2026-11-22：实现只留在代码注释里）
# 旧 summary 的实现细节，逐字搬到这里（模型面只留能力与用法）：
# 旧 summary 的口径：计数是 `tasks` 台账全量（含顶趟行 `called_by="user"`），所以不等于召唤数；
# 召唤数看 `view="stats"` 的 `started_total`（口径连同 `calibers` 写在 `conductor.stats()` 里）。
@tool(
    "conductor.ledger",
    '看台账：层级与结局 / 计数 / 结构问题 / 不变式 / 代唤申请五个视图。计数含用户发起的那一趟，不是召唤数',
    {
        "type": "object",
        "properties": {
            "view": {"type": "string",
                     "enum": ["tree", "stats", "issues", "verify", "relays"]},
            "root_task_id": {"type": "string", "description": "只看这一棵子树（可空）"},
        },
        "required": [],
        "additionalProperties": False,
    },
    side_effect="read",
    roles=("M",),
    returns=("{'view','rows','stats','issues','verify','relays','relay_pending','relay_note',"
             "'task_count','silent_children','silent_children_checked',"
             "'silent_children_reason'}；relays[] 每项含 role / wants_role / wants_action / "
             "refusal_reason / at / fulfilled / fulfilled_by_task（逐项键名见 "
             "`_relay_requests` 的字面量）"),
    scenario='要复盘派了什么、被拒什么、还剩多少，或看代唤申请时用它',
    example='看计数：回 stats 与 started_total；问题视图回 issues 逐条',
    example_code='conductor.ledger(view="stats")',
)
def conductor_ledger(_conductor, view: str = "tree", root_task_id: str = "") -> ToolResult:
    """工具体：把台账的视图读出来（只读，不写任何字节）。
    `view="relays"` 是 2026-09-30 加的（`draft/28` §199）：同伴够不到某个边时，框架会自动给主控发一条 `subject=请代唤` 的
    留言并落一条 `agent_summon_request`事件（`agent_loop._request_relay`）。留言是给人看的，这个视图是给主控看的 ——它把那些
    申请整理成一张可判定的表：每条申请后面有没有出现"要的那个(角色, 动作)"的任务行 ⇒ `fulfilled` / 待受理。三态纪律：查不到会话记录时
    `relay_pending` 报 `None`（没查成），不报 0（"没有申请"）。
    ## 口径（F1 之后 `tasks` 里多了顶趟行，这一屏必须说清它数的是什么）
    `task_count = len(c.tree())` 数的是 `tasks` 台账全量 —— 里面包含顶趟行（`role=M` / `action="run"` / 
    `called_by="user"`，由 `conductor.open_top_level_run`开、`finish_top_level_run` 收）：那是用户发起的
    那一趟，不是一次召唤。它留在读数里是刻意的（它同时是"谁在派活"的身份行），但下游不许把 `M.run`当成"第 N 次召唤"；要召唤数就看 `view="stats"` 
    的 `started_total`（那一格的口径连同 `calibers` 一起写在 `conductor.stats()` 里）。
    """
    c = _conductor()
    payload: dict[str, Any] = {"view": view, "rows": [], "stats": {}, "issues": [],
                               "verify": [], "relays": [], "relay_pending": None,
                               "relay_note": "", "task_count": 0}
    if view == "tree":
        payload["rows"] = c.tree(root_task_id or None)
    elif view == "stats":
        payload["stats"] = c.stats()
    elif view == "issues":
        payload["issues"] = [i.to_dict() if hasattr(i, "to_dict") else dict(i)
                             for i in c.task_issues()]
    elif view == "verify":
        payload["verify"] = c.verify_tasks()
    else:
        relays, why = _relay_requests(c)
        payload["relays"] = relays
        payload["relay_pending"] = (None if why else
                                    sum(1 for r in relays if not r["fulfilled"]))
        if why:
            payload["relay_note"] = why
    payload["task_count"] = len(c.tree())
    # 交过差的那一批（父据此把它们记为静默）：`Conductor.handoffs_reading` 的唯一读侧入口。
    # 不给 parent ⇒ 读整本交差账（谁向谁交的都算），因为台账视图回答的是"这一趟共几个人
    # 安静了"，不是"我名下几个安静了"（后者用 `conductor.watch` 的同一格，那一个是逐支的）。
    try:
        hand = c.handoffs_reading("")
        payload["silent_children"] = [str(x) for x in (hand.get("silent") or ())]
        payload["silent_children_checked"] = bool(hand.get("checked"))
    except Exception as exc:  # noqa: BLE001 - 读不成是"没查成"，不是"没人交差"
        payload["silent_children"] = []
        payload["silent_children_checked"] = False
        payload["silent_children_reason"] = f"{type(exc).__name__}: {exc}"
    payload.setdefault("silent_children_reason", "")
    return ok(payload, **payload)

# TOOLFACE-CLEAN（业主 2026-11-22：实现只留在代码注释里）
# 旧 summary 的实现细节，逐字搬到这里（模型面只留能力与用法）：
# 旧 summary 的箭头链（内部步骤，逐字保留）：落停机开关 → 广播叫停（同伴收工并停掉自己起的子进程）
# → 拒新召唤 → 有界收尾 → 合成终态（记未知、不重试）→ 续跑简报；细见 handler docstring 与 `stopctl`。
@tool(
    "conductor.stop",
    '停止：默认优雅——先叫停、做有界收尾、把在飞任务收成终态，并写一份续跑简报。force=true 直接连子孙一起杀。给 root_task_id 只停那一支，不给是全工作区。幂等',
    {
        "type": "object",
        "properties": {
            "reason": {"type": "string", "enum": list(CANCEL_CODES)},
            "drain_sec": {"type": "number", "description": "等收尾的上限秒数（force=true 时不等待）"},
            "force": {"type": "boolean",
                      "description": "直接停：不等待收尾，并杀掉登记在盘的子进程（连子孙）"},
            "notify": {"type": "boolean",
                       "description": "已退役（叫停不再广播：沿边逐层下发 + 停机开关；传什么都不改行为）"},
            "root_task_id": {"type": "string",
                             "description": "只停这一支（S4）：给一个实例号 ⇒ 开关只对"
                                            "它和它的子孙生效；不给 = 全工作区（老行为）"},
        },
        "required": [],
        "additionalProperties": False,
    },
    side_effect="write_local",
    roles=("M",),
    returns=("{'reason','reason_mapped_from','detail','inflight_at_stop','drained_sec',"
             "'disposed','resume_brief','verify','stop_switch','notified','killed_children',"
             "'blocked_remaining'}"),
    scenario='这一趟要收工、或要整体停下时用它；只硬取消用 cancel',
    example='优雅停整趟：回 disposed / resume_brief 与仍在跑的读数',
    example_code='conductor.stop(reason="user", drain_sec=60)',
)
def conductor_stop(_conductor, reason: str = "user", drain_sec: float = 30.0,
                   force: bool = False, notify: bool = True,
                   root_task_id: str = "") -> ToolResult:
    """工具体：停止（优雅 = 喊停 → 有界收尾 → 合成终态 → 续跑简报；强制 = 直接停）。
    
    `draft/37` §128 加的两件（用户口径："优雅停止还要提醒那些 Agent 把发起的进程一起停掉，还要写个强制停止是直接杀掉"）：
    
    1. 「先落停机开关」（`stopctl`）—— 它是唯一能打断"在飞工作"的通道：卡在等待循环里的子进程（E 的实验脚本）每 0.2 s 看一次它，于是会被立刻终止（实测
    30 s → 0.36 s）； 2. `notify=True` 时在「公共频道广播」一条叫停（`ALL`）：A–H 每个角色都收得到。 2026-10-08 晚改
    回留言（所有者 T18：「插话只有 M 可能受到用户的插话」）： D07 当年把它改成集体插话的理由是"留言躺在收件箱里等下一次听、打断不了在跑的同伴"，而那句话今天已经不
    成立 —— 步边界的 `_hear()` 会把新留言并进这一步的结果（`agent_loop._hear`，判据见 `draft/85` §5 的表），所以留言同样"下一步
    就看到"，而且它在盘上有收件人、可 ack（`draft/85` §2.1）。body 里仍然点明"收到广播不等于被叫停，开关才算"，免得同伴误判。
    
    `force=True` 是"直接杀掉"：不等待收尾，并按进程登记把子进程连子孙一起杀（「排除自己」：杀掉自己的进程树会让这次调用永远回不去；M 随后由步循环的停机判据收工）。
    """
    from .. import stopctl
    from ..agent_loop import ALL, send_message

    c = _conductor()
    root = Path(str(getattr(getattr(c, "store", None), "root", "") or "."))
    sid = str(getattr(getattr(c, "backend", None), "sid", "") or "")
    mapped_from = ""
    code = reason if reason in CANCEL_CODES else "user"
    if code != reason:
        mapped_from = reason
    # S4（`draft/90` E7）：给了 `root_task_id` ⇒ 这把开关只对那一支生效
    # （`stop_scope` = `"subtree"`）；不给 = 全工作区（老行为逐字不变）。
    # 撤开关的责任：那一支的根自己撤（`AgentLoop._stop_applies` 里那一格），
    # 别的成员只记一笔 —— 谁先读到谁撤会让同支后面的人静默不停（§140 的反向形态）。
    switch = stopctl.request_stop(root, reason=code, by=S.CONDUCTOR_ROLE, force=force, sid=sid,
                                  root_task_id=root_task_id)
    notified = ""
    # 叫停的"通知"走**沿边逐层下发**（S4-b：`Conductor.notify_children_of_stop`，每个代理
    # 在自己的步边界读到停机开关后给它还在飞的直接子代理各开一条 notice），不再走
    # 公共频道那条留言（业主 2026-11-25：广播已退场）。原来这里发的是
    # `send_message(to=ALL, by_framework=True)` —— 工具面/通道面 2026-11-20 已经退场，
    # 只有框架内部这条方法还留着（`test_broadcast_reaches_my_children` 钉着），
    # 而 `conductor.stop` 不该再借它产出 `channel="public"` 的代理留言。
    notified = ""
    if notify:
        notified = ("已退役：叫停不再广播（沿边逐层下发由各代理在自己步边界做；"
                    "真正让在飞工作停下的是停机开关）")
    receipt = (c.cancel_subtree(root_task_id, code,
                                detail=("强制停止（主控 M）" if force else "优雅停止（主控 M）"),
                                by=S.CONDUCTOR_ROLE,
                                ttl_sec=(0.0 if force else max(0.0, float(drain_sec))))
               if root_task_id else
               c.cancel(code, detail=("强制停止（主控 M）" if force else "优雅停止（主控 M）"),
                        by=S.CONDUCTOR_ROLE,
                        ttl_sec=(0.0 if force else max(0.0, float(drain_sec)))))
    # 回报首次生效的那个原因（FC-20 第 2 条：终态先到先得、reason 只许一个答案）。
    # 本次请求的 code 可能不是它 —— 那就把两个都写出来，别让"我请求了 budget"
    # 被读成"停止原因是 budget"。作用域停那一档的理由在 token 的 `scoped` 读数里
    # （全局 `reason` 不许被它占用 —— 那正是"只管一支"变成"全树焊死"的入口）。
    _cs = c.token.cancel_state(root_task_id)
    _reason_d = ((_cs.get("for_scope") or {}).get("reason") or {}
                 if root_task_id else (_cs.get("reason") or {}))
    # 开关那一路是 first-wins 的权威（第二次 stop 不改写第一次的理由）；
    # token 那一路只用来补"开关没带 reason"的档。
    effective = str(switch.get("reason") or "") or str(_reason_d.get("code") or "")
    if not effective:
        effective = str(getattr(c.token.reason, "code", "") or code)
    if effective != code and not mapped_from:
        mapped_from = code
    code = effective
    waited = 0.0
    if not force:
        from .. import clock as CLK

        t0 = time.monotonic()
        while c.cancel_inflight() and (time.monotonic() - t0) < float(drain_sec):
            # 2026-10-25 业主裁定「主时钟要控制所有计时类工作」：优雅停止的排水轮询
            # 原来是就地 `time.sleep(0.05)`（不在任何账上）。它现在走 `await_io`：
            # 仍然真睡 0.05 秒、仍然每拍看一次"还有没有在飞的"，只是这一次等待记进
            # `out/clock/waits.json`（`kind="drain"`）。这也是代理可见面上最后
            # 一个"自己计时"的入口 —— 它进账之后，计时只剩主时钟这一处。
            CLK.await_io(0.05, "等正在跑的活收工（优雅停止）",
                         kind="drain", where="conductor.stop")
        waited = round(time.monotonic() - t0, 3)
    # ---- 停前的受控结算（2026-12-12）------------------------------------------
    #
    # 顺序是判据的一部分：必须在 `dispose` 之前 —— 它要处置的正是"这一支里已经落盘、
    # 还没入账"的产出（跑一半的实验行 / 对不上的签 / 盘上有而台账没有的稿），而
    # `dispose` 一落就把任务行收成终态，之后再结算已经找不到"这一支刚刚被停"的上下文。
    # 反真空：没有可结算的产出时它一个字节都不写（详见 `stopsurvey` 模块 docstring）。
    # FC-27：业主已批准（"修产品缺陷"）；noai_gate 仍报 required_approvals=2，本次只满足 1/2（业主 1 名）。
    from .. import stopsurvey

    try:
        settled = stopsurvey.settle_before_stop(
            c, scope_task_id=root_task_id, why=str(code), by=str(S.CONDUCTOR_ROLE), sid=sid)
    except Exception as exc:  # noqa: BLE001 —— 结算失败不许把"停"这个动作带走
        settled = {"checked": False, "scope": str(root_task_id or ""), "branch": [],
                   "experiments": {}, "signs": {}, "manuscripts": {},
                   "wrote": False, "ledger": "",
                   "why": (f"停前结算没走成（{type(exc).__name__}: {exc}）⇒ "
                           "这一停的产出没入账，如实报；不要读成「没有产出」")}
    # 子树停的作用面：这一支（含根）的实例号集合；判不了就退到根自己那一条
    # （与 `AgentLoop._stop_programs_for_stop` 的兜底同一口径：宁可漏，不越界）。
    _scope_ids: set[str] | None = None
    if root_task_id:
        try:
            _order = c.subtree_postorder(root_task_id) or {}
            _ids = {str(x) for x in (_order.get("order") or ()) if str(x)}
            _scope_ids = _ids or {str(root_task_id)}
        except Exception:  # noqa: BLE001 —— 判不了那一支就只动根自己
            _scope_ids = {str(root_task_id)}
    disposed = c.dispose(scope_task_id=root_task_id)
    killed = {}
    if force:
        # 「直接杀掉」那一半：按登记把子进程连子孙一起杀，「排除自己」
        # （杀掉自己的进程树会让这次工具调用永远回不去）。
        killed = stopctl.kill_registered(root, exclude_pid=os.getpid(),
                                         task_ids=_scope_ids)
        # G4（业主 2026-10-26「停机开关也要能杀程序（优雅停是提醒，强停是强杀）」）：
        # 强停对程序那一半也得有人做。那一份读数挂在下面已声明的 `killed_children` 里
        # （顶层键集合一个字都没动 —— 工具面的 `returns=` 冻结在快照里，多一个顶层键
        # 就是改工具面，而这一单不许碰 `tests/golden/*`）。
        killed["programs"] = stopctl.stop_programs(root, force=True, why=str(code),
                                                   task_ids=_scope_ids)
    brief = _write_resume_brief(c)
    # 业主 2026-10-13：「优雅停止就是主控用这个操作…」+「接收到停的时候，剩余任务委托状态
    # 自动变成 block」—— 这一条是 M 的优雅停止操作，所以「整趟」还没终态的任务与委托
    # 在这里由框架翻成 `block`（不留"谁该收尾"的模糊），读数随结果回去，M 汇总进交付说明。
    try:
        if root_task_id:
            # 子树停（fmc R1）：只翻那一支，不把 M 自己的行也翻成 block。
            blocked_remaining = stopctl.block_remaining_tasks(
                c.store, why=code, task_ids=(_scope_ids or {str(root_task_id)}))
        else:
            blocked_remaining = stopctl.block_remaining_tasks(
                c.store, why=code, all_runs=True)
    except Exception as exc:  # noqa: BLE001 —— 翻不动是"没查成"，如实报，不吞
        blocked_remaining = {"checked": False, "blocked": [], "blocked_items": [],
                             "why": code,
                             "reason": f"剩余任务翻 block 没走成：{type(exc).__name__}: {exc}"}
    # 读数三格（业主 2026-11-28 / fmc ②.1–②.3）：停的时候"钱还剩多少 / 还有几件在飞 /
    # 板上还欠几条"——只做读数、不拦，让"为什么停"可以复核，而不是只留一句散文。
    # 三格嵌进 `stop_switch`（不新增顶层键：工具面的 `returns=` 是冻结契约）。
    switch_reading = dict(switch)
    try:
        _budget = c.budget.state(c.policy)
    except Exception as exc:  # noqa: BLE001 —— 读不到就如实写没读成
        _budget = {"checked": False, "reason": f"{type(exc).__name__}: {exc}"}
    try:
        _board = c.board_readings()
    except Exception as exc:  # noqa: BLE001
        _board = {"checked": False, "reason": f"{type(exc).__name__}: {exc}"}
    switch_reading["readings"] = {
        "budget_remaining_usd": _budget.get("remaining_usd", _budget.get("usd_left")),
        "budget_checked": bool(_budget.get("checked", True)),
        "inflight_count": len(list(receipt.get("inflight") or ())),
        "board_open_items": (_board.get("open_rows") if _board.get("checked") else None),
        "board_checked": bool(_board.get("checked")),
    }
    # 取消信号三格（用户判据 g）：置位时刻 / 到期时刻 / 是否已失效。
    switch_reading["cancel_signal"] = c.token.cancel_state(root_task_id)
    # 停前结算的读数（2026-12-12）：把"这一支已落盘未入账的产出怎么处置了"带回去。
    # 为什么嵌进 `stop_switch` 而不新开顶层键：工具面的 `returns=` 是冻结契约，
    # 多一个顶层键就是改工具面（与上面那三组读数的落法同一条）。
    switch_reading["settlement"] = settled
    data = {"reason": code, "reason_mapped_from": mapped_from,
            "blocked_remaining": blocked_remaining,
            "detail": receipt.get("detail", ""),
            "inflight_at_stop": list(receipt.get("inflight") or ()),
            "drained_sec": waited, "disposed": disposed,
            "resume_brief": brief, "verify": c.verify_tasks(),
            "stop_switch": switch_reading, "notified": notified, "killed_children": killed}
    return ok(data, **data)

@tool(
    "conductor.resume_brief",
    '读上一次优雅停止留下的续跑简报（做了什么 / 剩什么 / 从哪继续）；没有就如实说没有',
    {"type": "object", "properties": {}, "required": [], "additionalProperties": False},
    side_effect="read",
    roles=("M",),
    returns="{'present','brief','unfinished_now','path'}",
    scenario='接手上一趟、或停完要再开工时先读它',
    example='读简报：present=false 表示还没停过；未终态行逐条报出',
    example_code='conductor.resume_brief()',
)
def conductor_resume_brief(_conductor, ) -> ToolResult:
    """工具体：读续跑简报；没有就如实说没有（不编一份空的）。"""
    c = _conductor()
    root = Path(getattr(c.store, "root", "."))
    path = root / "resume-brief.json"
    brief = None
    if path.is_file():
        try:
            brief = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            brief = {"unreadable": f"{type(exc).__name__}: {exc}"}
    data = {"present": brief is not None, "brief": brief or {},
            "unfinished_now": c.cancel_inflight(), "path": str(path)}
    return ok(data, **data)

# TOOLFACE-CLEAN（业主 2026-11-22：实现只留在代码注释里）
# 旧 summary 的实现细节，逐字搬到这里（模型面只留能力与用法）：
# 旧 summary 的实现：立刻置共享停止信号（`stopctl`），不等待收尾；在飞任务自己收终态。
@tool(
    "conductor.cancel",
    '硬取消：立刻停，不等在飞收尾；在飞任务自己收终态。要收尾用 conductor.stop（可给 drain_sec / force）',
    {
        "type": "object",
        "properties": {"reason": {"type": "string", "enum": list(CANCEL_CODES)},
                       "detail": {"type": "string"}},
        "required": [],
        "additionalProperties": False,
    },
    side_effect="write_local",
    roles=("M",),
    returns="{'reason','reason_mapped_from','detail','inflight'}",
    scenario='要立刻停、不等收尾时用它；能等收尾就用 stop',
    example='硬取消：回 inflight 与原因；它不等任何收尾',
    example_code='conductor.cancel(reason="user")',
)
def conductor_cancel(_conductor, reason: str = "user", detail: str = "") -> ToolResult:
    """工具体：硬取消（不等收尾；与 `conductor.stop` 的区别写在那里）。"""
    c = _conductor()
    mapped_from = ""
    code = reason if reason in CANCEL_CODES else "user"
    if code != reason:
        mapped_from = reason
    out = c.cancel(code, detail=detail or "取消（主控 M）", by=S.CONDUCTOR_ROLE)
    data = {"reason": out.get("reason", code), "reason_mapped_from": mapped_from,
            "detail": out.get("detail", ""), "inflight": list(out.get("inflight") or ())}
    return ok(data, **data)

@tool(
    "conductor.ensure_project",
    '冷/热/收编：start=auto|cold|warm；auto 落非空非工作区 ⇒ 收编（不覆盖）；cold 要不存在；warm 须已是工作区；已在项目里又没给 projects_dir ⇒ 拒',
    {
        "type": "object",
        "properties": {
            "project_name": {"type": "string", "description": "项目名（缺省取下一个 projectN）"},
            "start": {"type": "string", "enum": ["auto", "cold", "warm"]},
            "books_dir": {"type": "string", "description": "本地书架目录（登记进项目库）"},
            "books_limit": {"type": "integer", "minimum": 0},
            "projects_dir": {"type": "string",
                             "description": "projects 落点（缺省取 AGENTFLOW_PROJECTS_DIR 或默认值）"},
        },
        "required": [],
        "additionalProperties": False,
    },
    side_effect="write_local",
    roles=("M",),
    returns="{'name','path','mode','requested','state','why','created','ingested'}",
    scenario='开工第一个项目时用它；已在项目里就别再调它',
    example='热启动当前项目：回 state / mode；不该建时会 already_a_project',
    example_code='conductor.ensure_project(start="auto")',
)
def conductor_ensure_project(store, project_name: str = "", start: str = "auto",
                             books_dir: str = "", books_limit: int | None = None,
                             projects_dir: str = "") -> ToolResult:
    """工具体：冷/热/收编由主控决定，四态如实返回（不替它猜）。
    ## 非空、非工作区的落点：收编，不是拒（业主 2026-11-30 的统一口径）

    `start="auto"` 落到一个存在、非空、又不是本框架工作区的文件夹 ⇒ 与 CLI 的
    `init` / `project run` / `project create` 走同一份判定（`projects.inspect_landing`）
    与同一份动作（`projects.create_project(adopt=True)`）：写 `.agentflow-workspace` +
    `project.json`，把原有条目逐条记进项目卡（名字 / 字节数 / mtime_ns），一个字节都不
    覆盖，再补表。只有"里面已有另一套框架表且与这次要写的表冲突"才受控拒（点名哪张
    表哪几行），拒时零写入。
    ## 为什么"已经在项目里"要直接拒（2026-10-02 真机读数逼出来的守卫）
    `projects_dir` 的缺省不是当前工作区，而是 `projects.projects_dir(None)`—— 一个与工作区无关的默认落点（本机读数 `projects/`，工作区根相对；
    `projects.DEFAULT_PROJECTS_DIR` 是"由本包位置推出的工作区根 + `projects/`"，也可用设置文件的 `workspace.projects_dir` 覆盖）。
    于是"在一个已存在的工作区里调它"会得到一个在别处新建的空项目，而不是"热启动当前项目"：
    - 真机实测（`draft/37` §37）：那一趟 23 步里有 4 步在 `ensure_project`，其中一次真的建出了 `projects/project11`（`project.json`
    的 `created_at` = 2026-10-02T20:39:47+08:00，与那次运行同秒级）—— 而当时的账本上没有任何一步显示"我建了个项目"。- 同一天，本仓库自己的普查探针（`temp/_p40_m_tool_smoke.py`）
    在没给`projects_dir` 时也建了 `project12` / `project13` 两个空项目 ——写探针的人也会踩，说明这不是"M 的纪律问题"，是缺省值的问题。
    守卫的边界刻意很窄：只拒"当前工作区自己就是一个初始化过的项目、而调用方又没显式说项目落在哪"。显式给 `projects_dir`（或设`AGENTFLOW_PROJECTS_DIR`）时照旧工
    作 —— 那是操作者在说"我知道落在哪"。不这么定就会误伤既有判据：`tests/test_conductor_tools.py` 里那两条冷/热启动用例正是"在一个工作区里、把项目建到另一个显式
    指定的目录"。
    ## `books_dir` 要过用户声明闸（BOOKPORT ①，2026-11-21）
    这个参数交给 `locallib.ingest_directory` 会把目录里的书登记成 `literature` 行 ——
    那是入库，不是"投文件"。所以它必须与 `search.register` / `search.ingest_local`
    同一道判据：用户点名了才可入库。判据只有一份（`projects.books_declaration_refusal`
    → `locallib.undeclared_workspace_books` → `declaration_verdict`），核的是调用方
    工作区（`store.root`，也就是用户提示词与 `RELIABLE-REFERENCES.json` 的落点）。
    未声明 / 声明读不出来 / 文件在工作区外 ⇒ 整批受控拒（`not_declared_reference` /
    `declaration_unreadable`），拒在 `create_project` 之前 ⇒ 零写入；要接着建项目就
    拿掉 `books_dir` 重试。真机读数：M 从未用过这个参数（`temp/bookport/entries.txt`），
    所以这一收紧不改任何既有真机路径。
    """
    from .. import projects as P
    from .. import settings as SET

    explicit = (bool(projects_dir.strip())
                or bool(os.environ.get(P.ENV_PROJECTS_DIR, "").strip())
                # 设置文件里写了落点也算"操作者说了落在哪"（与上面那两档同义）：
                # 漏掉这一档会让"配了 settings.json 的人"收到一句"缺省落点是…"的
                # 误导拒绝 —— 那句话在读数上就是假的。
                or bool(SET.workspace_settings().get("projects_dir", "")))
    inside = store is not None and P.classify(Path(store.root))[0] == "workspace"
    if inside and not explicit:
        default_root = P.projects_dir(None)
        return fail(
            "你已经在项目" + f" {Path(store.root).name} 里（{store.root}）⇒ 不要另建项目。"
            "接着做下去用 conductor.resume_brief / conductor.state / conductor.ledger，"
            "要派活就用 conductor.summon。真要另建一个项目，请显式给 projects_dir"
            f"（缺省落点是 {default_root}，不是你当前的工作区）；"
            "这一件拒绝时没有建任何目录。",
            kind="already_a_project", root=str(store.root), default_projects_dir=str(default_root),
        )

    root = Path(projects_dir) if projects_dir else P.projects_dir(None)
    # ---- 用户声明闸（BOOKPORT ①，2026-11-21）：`books_dir` 要造 `literature` 行
    # （`locallib.ingest_directory`），所以它与 `search.register` / `search.ingest_local`
    # 是同一件事 —— 只有用户点名的文件才可入库。判据真身是
    # `projects.books_declaration_refusal`（→ `locallib.undeclared_workspace_books` →
    # `declaration_verdict`），本处不另写一份。
    #
    # 核的对象是调用方工作区（`store.root`）：M 跑在用户说话的那个工作区里，用户声明
    # 就记在那儿；`books_dir` 里的文件也必须落在它里面（工作区外的路径声明表达不了，
    # 与 DGWIDE ④ 同口径）。要登记的是新项目的库，但"这一批书有没有被点名"这件事
    # 只答得出一次 —— 在用户声明的那个工作区里答。
    #
    # 位置在 `create_project` 之前：拒信里那句"本次零写入"因此是盘上事实（不建目录、
    # 不写一行）；照旧那一条的放行路径一个字节都没变。
    if books_dir:
        refusal = P.books_declaration_refusal(getattr(store, "root", None), books_dir,
                                              port="conductor.ensure_project")
        if refusal is not None:
            payload = {k: v for k, v in refusal.items() if k != "message"}
            return fail(refusal["message"], **payload)
    ref = P.resolve(root, project_name or None, start=start)
    # 初始化只有一条算法（`projects.ensure_initialized`：扫一遍 → 重名则确认 → 只补缺）。
    # 这里不另判"老工作区 / 继承来的 / 散落文件"：三种情形都由扫描结果自然决定。
    got = P.adopt_landing(ref.path, name=ref.name, now=None,
                          only_if_missing_card=(ref.mode != "cold"))
    created = bool(got["created"])
    state, why = P.classify(ref.path)
    ingested: dict[str, Any] = {}
    if books_dir:
        from ..locallib import ingest_directory
        from ..store import Store

        store_ = Store(ref.path)
        store_.init()
        rep = ingest_directory(store_, books_dir, limit=books_limit,
                               note=f"{ref.name} 登记本地藏书（主控 M）")
        ingested = rep.to_dict()
    mode = str(got["project"]["mode"])
    data = {"name": ref.name, "path": str(ref.path), "mode": mode,
            "requested": ref.requested, "state": state, "why": why,
            "created": created, "ingested": ingested}
    return ok(data, **data)


def _research_reading(store_: Any) -> dict[str, Any]:
    """「研究还没做完」的读数（唯一实现在 `agentflow.researchpending`）。

    为什么收在这里：`conductor.patrol` 的异常清单（M 轮查读的就是它）与挂机判据
    （`agent_loop._park_gate`）必须是同一份读数 —— 两份口径会让"轮查时觉得做完了、
    挂机时觉得没做完"，而两边都不会报错。

    这一格只拼进 `patrol` 的 `anomalies` 那一列（字符串），不新增顶层键：顶层键集
    被 `tests/golden/tool_surface_snapshot.json` 冻结（FC-27 的 eval-criteria），
    改它要重冻快照并由两名 reviewer 逐格看过。声明面与实现面的既有不对称
    （判据只查"声明 ⊆ 实返"，见 `tests/test_tools_returns_declaration.py`）
    不允许先加一个未声明的顶层键，所以这里走既有的异常清单。
    """
    try:
        from .. import researchpending as RP

        return dict(RP.pending_reading(store_))
    except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"，不是"研究做完了"
        return {"checked": False, "pending": True, "gaps": [], "next_action": None,
                "counts": {}, "fingerprint": "",
                "reason": f"研究未尽读数没查成（{type(exc).__name__}: {exc}）"}


def _research_anomaly_line(reading: Mapping[str, Any]) -> str:
    """把「研究未尽」读数拼成巡查异常清单里的一句（没有未尽项 ⇒ 空串）。

    为什么不塞结构体：`anomalies` 是给 M 轮查时念的清单，一句一条；结构化读数在
    `agent_loop._park_gate` 的 `run.park["research"]` 与提示词那一段里（同一份实现）。

    为什么 `manuscript_unsigned` 那一档要把 `ids` 念出来：这一格的全部用途就是
    「该催哪一份稿」。只念 `manuscript_unsigned×1` 的话，M 还得再查一次才知道是哪一份
    （而真机 INV7 里 M 连"有这一格"都看不到）。其余档的措辞一个字不动 —— 它们的
    计数在 `values` 里、对象在各自的 `why` 里，改它们不是这一批的主题。
    """
    if not reading.get("pending"):
        return ""
    counts = dict(reading.get("counts") or {})
    gaps = [g for g in (reading.get("gaps") or ()) if isinstance(g, Mapping)]
    action = dict(reading.get("next_action") or {})

    def _gap_text(g: Mapping[str, Any]) -> str:
        text = f"{g.get('code')}×{g.get('count')}"
        if str(g.get("code") or "") != "manuscript_unsigned":
            return text
        named = [str(x) for x in (g.get("ids") or ())[:5] if str(x)]
        return f"{text}（{'、'.join(named)}）" if named else text

    gap_text = "；".join(_gap_text(g) for g in gaps) or "读数没查成"
    values = "，".join(f"{k}={v}" for k, v in counts.items()) or "读数没查成"
    return (f"未尽研究：{gap_text}（读数 {values}）⇒ 不许挂机干等；"
            f"下一动作：{str(action.get('summary') or '先查盘上研究读数')}")


def _states_reading(c: Any) -> dict[str, Any]:
    """三态合计（业主 2026-10-29：`conductor.state` 此前零三态，是审计点名的漏点）。

    返回 `checked` / `counts`（按 state 计数）/ `by_task`（逐号那一格）/ `reason`。
    三态纪律：读不成 ⇒ `checked=False` + 理由，"没查成"不许折成"一条都没有"。
    """
    out: dict[str, Any] = {"checked": False, "counts": {}, "by_task": {}, "reason": ""}
    try:
        snap = dict(c.activity_snapshot())
    except Exception as exc:  # noqa: BLE001 —— 读不成如实记
        out["reason"] = f"{type(exc).__name__}: {exc}"
        return out
    by_task = {str(k): dict(v) for k, v in (snap.get("by_task") or {}).items()}
    counts: dict[str, int] = {}
    for cell in by_task.values():
        key = str(cell.get("state") or "")
        counts[key] = counts.get(key, 0) + 1
    out.update({"checked": bool(snap.get("checked", True)), "counts": counts,
                "by_task": by_task, "reason": str(snap.get("reason") or "")})
    return out


def _location_reading(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """A 的判定三档在这批检索请求行上的分布（`search_requests` 的读数面）。

    读哪两格（`schema.SearchRequest` 的尾部字段）：

    - `located`：`matched` / `none`，R14 的定位轴 —— 那条命题在抽出来的正文里
      定位到了没有；
    - `refutation`：`refuted` / `not_refuted` / `unresolved`，反证轴 ——
      被问「有没有人说它不成立」时那一次检索的结论。

    三态纪律：两格都空是「还没判」，单列 `not_recorded`，不折进 `none`
    （没判 ≠ 判过、没定位到）。`unlocated_ids` 只收 `none` 与 `unresolved`
    两类 —— 它们恰恰是不许交给下游的那些请求号，M 拿到这一格才知道该重派
    还是该换关键词。
    """
    out: dict[str, Any] = {"matched": 0, "none": 0, "unresolved": 0,
                           "not_recorded": 0, "unlocated_ids": []}
    for row in rows:
        located = str(row.get("located") or "")
        refutation = str(row.get("refutation") or "")
        if located == "matched":
            out["matched"] += 1
        elif located == "none":
            out["none"] += 1
        if refutation == "unresolved":
            out["unresolved"] += 1
        if not located and not refutation:
            out["not_recorded"] += 1
        if located == "none" or refutation == "unresolved":
            out["unlocated_ids"].append(str(row.get("request_id") or ""))
    return out


def _queue_backlog(store_: Any) -> dict[str, Any]:
    """两条请求队列里「还没人做」的读数（`draft/39` §6.45 的 D56）。

    为什么需要这一格：`tables` 只给行数 —— `search_requests: 4` 这一行读不出
    「其中 1 条 `done=false`、没人认领」。真机读数（T5 第 5 趟 `p8e`）：F 的攻坚子目标
    用 `submit_search_request` 提了一条请求，整趟没人做，计划停在「等 A 完成检索请求」，
    而 `conductor.state` 与收工门都看不出这件事。

    读不出来的表记 `rows=-1` / `unfinished=-1`（与 `tables` 里 -1 的约定同一条：
    -1 是「没查成」，不是 0）。
    """
    def _is_open_search(r: Mapping[str, Any]) -> bool:
        return r.get("done") is not True

    def _is_open_reprocess(r: Mapping[str, Any]) -> bool:
        return str(r.get("status") or "pending") == "pending"

    out: dict[str, Any] = {
        "note": ("`unfinished` 是**提交了、还没人做**的条数：消费这两条队列的动作是 "
                 "A 的 `run_once` / `run`（检索）与 B 的 `reprocess_once` / `run_reprocess`"
                 "（重抽取）。收工前它应当是 0 —— 有的话要么派活做完，要么在交付说明里"
                 "逐条写清为什么留着。`literature.unprocessed` 是**第三条队列**："
                 "注册了、还没被消化的文献条数；消费它的动作是 B 的 `run_once` / `run`，"
                 "而**一次调用只消化一篇**。`literature.next_action` / `literature.dispatch` "
                 "把「还剩 N 篇」与「该派谁」写成一条可照抄的读数；`last_consume` 是"
                 "最近一次派活时框架自动认领 A 检索队列的回执（这次认领了什么、"
                 "两条队列还剩多少）——`last_consume.last.count == 0` 表示那一次没有可认领的，"
                 "与「没跑过」（`last.checked == false`）是两件事。"),
    }
    for table, key, is_open in (("search_requests", "request_id", _is_open_search),
                                ("reprocess_requests", "reprocess_id", _is_open_reprocess)):
        try:
            rows = [dict(r) for r in store_.rows(table)]
        except Exception:  # noqa: BLE001 —— 读不到就说读不到（不编 0）
            out[table] = {"rows": -1, "unfinished": -1, "unfinished_ids": [], "unreadable": True}
            continue
        open_rows = [r for r in rows if is_open(r)]
        cell = {
            "rows": len(rows),
            "unfinished": len(open_rows),
            "unfinished_ids": [str(r.get(key) or "") for r in open_rows[:12]],
            "submitted_by": sorted({str(r.get("submitted_by") or "")
                                    for r in open_rows if r.get("submitted_by")}),
        }
        if table == "search_requests":
            # 2026-12-11（审计 `temp/audit-mabc/REPORT.md` §2.4 A-5）：A 的定位与反证
            # 判定落在这张表的行上，改前没有任何读数面 —— 「报了 none 却把活交给 B」
            # 在盘上既看不见也拦不住。这一格只搬运、不解释（判定本体在 schema 的
            # 两个词表上），于是 `conductor.state` 一处就能回答「还剩几条没交给下游」。
            cell["location"] = _location_reading(rows)
            cell["location_note"] = (
                "`location` 是 A 的判定分布：`matched` / `none` 来自定位轴"
                "（`search_requests.located`），`unresolved` 来自反证轴"
                "（`search_requests.refutation`）。`not_recorded` 是「还没判」（老行与"
                "未做这次判定的请求），不是「没定位到」。`unlocated_ids` 里的请求"
                "不许交给下游：`none` 要换关键词 / 换源再查，`unresolved` 要如实写"
                "「找不到结论」而不是当「没有人说它不成立」。")
        out[table] = cell
    # 第三条队列（T2 第 23 趟 `t2r` 的整改）：注册了、还没消化的文献。
    #
    # 为什么要有这一格：`tables["literature"] = 8` 读不出"其中 7 篇 `processed` 不是 True"。
    # 真机读数（`projects/p6t-research-from-zero`）：M 只派了 1 次 `B.run_once`
    # （而 `run_once` 的语义是 `claim()` 领一行、处理完返回 ⇒ 一次一篇），
    # 命中的恰好是不对口的那一篇（签名/增益图书目）——12 条 `statements` 全是它来的概念，
    # 而对口的 `lit:0003`《Edge-girth-regular graphs》留在 `processed=False`，
    # 于是"文献进稿"那一格（`document_literature_citations`）读成 0。
    # 这件事当时的 `conductor.state` 与收工门都看不出来，与 `D56`（请求队列）
    # 同一个形态：只有行数、没有"还有几条没人做"。
    try:
        lit_rows = [dict(r) for r in store_.rows("literature")]
    except Exception as exc:  # noqa: BLE001 —— 与上面两条同一条约定：-1 是"没查成"，不是 0
        out["literature"] = {"rows": -1, "unprocessed": -1, "unprocessed_ids": [],
                             "unreadable": True,
                             # 三态：没查成 ≠ 没有未处理 ⇒ 也绝不编一句"该派 B"。
                             "should_dispatch": None,
                             "next_action": (f"`literature` 读不出来（{type(exc).__name__}: "
                                             f"{exc}）⇒ 不知道还有几篇没消化，不是「一篇都没有」"),
                             "dispatch": {}}
    else:
        pending = [r for r in lit_rows if r.get("processed") is not True]
        out["literature"] = {
            "rows": len(lit_rows),
            "unprocessed": len(pending),
            "unprocessed_ids": [str(r.get("lit_id") or "") for r in pending[:12]],
            # ---- 「未处理 N 条」与「该派 B」绑成一条可执行读数（2026-12-11） ----
            #
            # 为什么这一格必须有（审计 `temp/audit-mabc/REPORT.md` §1.3 M-2 / §2.3 A-2）：
            # `unprocessed` 只回答"还剩几篇"，而下一跳"谁去做"此前只活在散文里
            # （`specs/a.py` 的边界、`note` 那一句），默认 `run-agent` 装配下没有任何
            # 自动消费者把新 `literature` 交给 B（全仓自动派 B 的点只有 V 签后的
            # `_wake_registrar`）⇒ M 读得到数字、也读不到"下一步该派谁"。
            # 这一格把两者写在同一处：`should_dispatch` 是布尔口径，`next_action`
            # 是人话，`dispatch` 是照抄就能派的那一句（工具名 / 目标角色 / 任务原文）。
            # 三态：`unprocessed` 为 -1（这一族读不成）时三格一并给"没查成"，不编 0。
            "should_dispatch": len(pending) > 0,
            "next_action": (
                (f"派 B 消化未处理的文献：`conductor.summon(target_role=\"B\", "
                 f"task=\"消化未处理的文献（还剩 {len(pending)} 篇；B.run_once 一次一篇）\")`"
                 f"；或者 `conductor.summon(target_role=\"B\", task=…)` 派 `B.run` "
                 f"一次清到空") if pending else
                ("没有未消化文献：这条队列不用派 B（`literature.processed` 全为真）"
                 if lit_rows else "`literature` 表还是空的：先让 A 检索入库")),
            "dispatch": ({"tool": "conductor.summon", "target_role": "B",
                          "task": (f"消化未处理的文献（还剩 {len(pending)} 篇；"
                                   "B.run_once 一次一篇）")} if pending else {}),
        }
    # 未处理文献的独立读数（2026-12-12，业主裁定「未处理应当正确保留」的读数面）：
    # 与 `verify` 的 `unprocessed_literature`、`litread.unprocessed_literature_reading`
    # 是同一份实现 —— 判据降 warning 之后，"还有几篇等着 B / 哪几篇已经动过手"
    # 必须比原来更可见，而不是靠 `literature.unprocessed` 一个数。
    out["unprocessed_literature"] = _LR.unprocessed_literature_reading(store_)
    # 第四条："你立了几条研究问题"与"那两档的隐式门槛"（T4 第 10 趟 `t4j` 的整改）。
    #
    # 为什么要有这一格：`closing` 的 `retrieval_ok_rows` 与 `document_claim_rows` 两档，
    # 缺省门槛（`kind_min`）就是研究问题条数，而 `min_overridden` 的规则是
    # `max(declared, kind_min)` ⇒ 验收表里写什么都不能把它压低。真机读数（`t4j`）：
    # M 立了 12 条研究问题、只跑了 4 次检索、只写了 5 条断言
    # ⇒ 收工门报两条 blocker（4<12、5<12），而这两句话在提示词里已经写着
    # （`specs/m.py` 那两个"缺省阈值 = 你立起来的研究问题条数"）—— 散文改不了行为，
    # 所以这一格把它放到 M 每次看状态时都看得到的地方：三个数并排摆着。
    try:
        n_qs = len(list(store_.rows("research_questions")))
        n_ok = len([r for r in store_.rows("search_requests") if str(r.get("outcome") or "") == "ok"])
        n_claims = sum(len([c for c in (dict(d).get("claims") or [])
                            if isinstance(c, dict) and (c.get("citations") or [])])
                       for d in store_.rows("documents"))
    except Exception:  # noqa: BLE001 —— 读不到就整格记 -1（不编 0）
        out["thresholds"] = {"research_questions": -1, "retrieval_ok": -1,
                             "document_claims": -1, "unreadable": True}
    else:
        out["thresholds"] = {
            "research_questions": n_qs,          # 这两档缺省门槛的来源
            "retrieval_ok": n_ok,                # `retrieval_ok_rows` 的当前读数
            "document_claims": n_claims,         # `document_claim_rows` 的当前读数
            "short_retrieval": max(0, n_qs - n_ok),
            "short_claims": max(0, n_qs - n_claims),
            "note": ("`retrieval_ok_rows` 与 `document_claim_rows` 两档的**缺省门槛就是"
                     "研究问题条数**（`closing` 的 `kind_min`；而生效值是 "
                     "`max(你在验收表里写的 min, kind_min)` ⇒ 写小了压不下去）。"
                     "`short_*` 是还差几条：要收工时它们应当是 0 —— 要么把检索与断言做够，"
                     "要么立题时克制一点。"),
        }
    return out


# TOOLFACE-CLEAN（业主 2026-11-22：实现只留在代码注释里）
# 旧 summary 的实现细节，逐字搬到这里（模型面只留能力与用法）：
# 旧 summary 的内部布局：`tables` / `tasks`（全量，含顶趟行 `called_by=user`）/
# `queues.literature.unprocessed`（未消化篇数，`run_once` 一篇一次）/ `programs`；
# `programs` 的三类异常（`no_timer` / `finished_but_alive` / 无主）见 handler docstring。
@tool(
    "conductor.state",
    '只读状态：各表计数、猜想按状态、台账规模、程序进程读数与名册写口拒过的号；召唤数看 conductor.ledger 的 started_total，未消化篇数按 `run_once` 一篇一次',
    {"type": "object", "properties": {}, "required": [], "additionalProperties": False},
    side_effect="read",
    roles=("M",),
    returns="{'root','tables','conjectures','tasks','queues','programs',"
            "'states','registration_refusals','wall_clock','budget',"
            "'ledger_assets','manuscript_assets','proof_chain_report'}；"
            "`ledger_assets` 是成文前的资产与缺口读数："
            "{checked,why,note,statements,plan,basis,sign_index,gaps,counts,dispatches,"
            "why_sign} —— `statements.rows` 每条是"
            "{stmt_id,kind,grade,origin,label,manuscripts,manuscripts_missing,"
            "has_manuscript,has_sign,sign_state,sign_where,sign_why,in_plan}；"
            "`gaps` 每条是{code,stmt_id,want,item,detail}"
            "（不适用的格给如实空值，元素同形）；`checked=false` 是「有一处台账"
            "没查成」，逐条 `has_sign` 为 null（不是「没有签」）；"
            "`registration_refusals` 是"
            "{checked,count,items,bad,owner,path}：名册写口拒过的号（items 每条 "
            "{task_id,requested_name,refusal_code,problem,at}；checked=false 是"
            "「这一份流水读不出来」，不是「没人被拒」）；`wall_clock` 是"
            "{checked,limited,wall_clock_sec,elapsed_sec,remaining_sec,deadline_hit,reason}"
            "（limited=false 时 remaining_sec 为 null：不限 ≠ 已经用完）；`budget` 是"
            "{checked,spent_usd,usd_budget,remaining_usd,over_budget,reason}"
            "（没设上限 / 账读不成 ⇒ remaining_usd 为 null，不是 0）；"
            "`manuscript_assets` 是手稿清点：{checked,why,by_family,totals,problems}，"
            "`by_family` 每条是 {family,dir,on_disk,cited,signed,uncited,files}"
            "（读不到的族给 null，不折成 0；这一格不进收工门）；"
            "`proof_chain_report` 是证明链报告的读口："
            "{checked,state,reports,proof_chain,report_ids,why,suggestions,"
            "suggestions_checked,suggestions_note}（`state` 三态 present / absent / "
            "unreadable；`checked=false` 是「没查成」，不是「没派」；`suggestions` 是 C 报告 "
            "payload 的只读摘要 `[{report_id,kind,proposed_statement,"
            "replaces,why}]`（长文本截断）——**未登记的提议**、不是台账行：非空时 M 不得"
            "静默收工，把报告号交 D 读原文判断立项；`suggestions_checked=false` 是没查成，"
            "不是没有建议）",
    scenario='开工或巡查前想要一屏全局读数时用它；细节去 ledger',
    example='冷启动前一屏全局：回各表计数 / 猜想 / 台账 / 程序四组读数',
    example_code='conductor.state()',
)
def conductor_state(_conductor, ) -> ToolResult:
    """工具体：只读状态视图（给主控判断用，不含建议）。

    口径（F1）：`tasks` 这一格是 `len(c.tree())`，即 `tasks` 台账全量 ——
    含顶趟行（`role=M` / `action="run"` / `called_by="user"`，用户发起的那一趟，
    不是召唤）。它与同一屏里 `tables["tasks"]`（`store.rows("tasks")` 的行数）是
    同一个量；要"我派了几次活"就看 `conductor.ledger(view="stats")` 的
    `started_total`（那一格不计顶趟）。

    ## `programs` 那一格（G2 第 ③ 条，业主 2026-10-26）
    「无主进程读数（M 用）」：盘上还有哪些程序在跑、它是谁的、账与进程对不对得上。
    两类是要 M 的巡查点名的异常：`no_timer`（起了却一条计时器都没有 —— 那台程序在账上
    完全不存在）与 `finished_but_alive`（账说收口了、进程还在）。三类读数分开给，
    因为处置不同：有主的等它自己的父去停，无主的谁也不知道是谁的，账说谎的要先把它收口。

    它是读数，不是门（业主原话那一条：这一格是给巡查用的）—— 拦销号与拦收工的是
    `conductor.retire_child` 与 `_final_gate_reading`，不是这里。
    """
    c = _conductor()
    store_ = c.store
    tables: dict[str, int] = {}
    for name in S.TABLES:
        try:
            tables[name] = len(store_.rows(name))
        except Exception:  # 表读不了就如实缺一格，不编 0
            tables[name] = -1
    conjectures: dict[str, int] = {}
    if "conjectures" in S.TABLES:
        for row in store_.rows("conjectures"):
            key = str(row.get("status") or "?")
            conjectures[key] = conjectures.get(key, 0) + 1
    from ..conductor import programs_reading as _programs_reading

    progs = _programs_reading(getattr(store_, "root", "") or ".")
    orphans = dict(progs.get("orphans") or {})

    def _named(rows: list, limit: int = 8) -> list[str]:
        """逐条点名（人话那一份；机器读的那一份在 `*_rows` 里）。"""
        return [program_span_text(dict(r)) for r in rows[:limit] if isinstance(r, Mapping)]

    programs: dict[str, Any] = {
        "checked": bool(progs.get("checked")),
        # 两档都在跑，处置不同，分开给（业主 2026-10-27 追裁：别折成一档）：
        # `running` 有主 —— 叫它的父先停；`unowned` 无主（旧账没记归属）—— 只有 M 能处置。
        "running": int(progs.get("running_count") or 0),
        "unowned": int(progs.get("unowned_count") or 0),
        "orphans": int(progs.get("orphan_count") or 0),
        "running_rows": [dict(r) for r in (progs.get("running") or ())],
        "unowned_rows": [dict(r) for r in (progs.get("unowned") or ())],
        "no_timer": [dict(r) for r in (orphans.get("no_timer") or ())],
        "finished_but_alive": [dict(r) for r in (orphans.get("finished_but_alive") or ())],
        # 2026-10-28：第三类"账与进程对不上"—— 那个 pid 现在是别的程序（复用号）。
        "pid_reused": [dict(r) for r in (orphans.get("pid_reused") or ())],
        # 异常清单（M 的巡查直接念这两格）：三档各念各的 —— 无主那一档即使连 pid 都没有
        # 也要点名（它连账都差点没进）。
        "owned_named": _named(list(progs.get("running") or ())),
        "unowned_named": _named(list(progs.get("unowned") or ())),
        "orphan_named": (_named(list(orphans.get("no_timer") or ()))
                         + _named(list(orphans.get("finished_but_alive") or ()))),
        # 处置路径也分开写：同一句"还有程序在跑"对两档指的不是同一件事。
        "handling": {
            "running": "有主的在跑：叫它名下那个父先停（program.stop）或等它退出，再销号/收工",
            "unowned": "无主的在跑：旧账没记归属，没有哪一支认领它 —— 只能 M 来处理",
            "orphans": "账与进程对不上：先把它收口 / 杀掉，再查为什么没进账",
        },
        "reason": str(progs.get("reason") or ""),
    }
    programs["named"] = (list(programs["owned_named"]) + list(programs["unowned_named"])
                         + list(programs["orphan_named"]))
    # 2026-11-03（153-U-09 的 registration 半）：名册写口拒过的号 —— 只读读数，
    # 以前只有收口兜底一个读者，"这一号曾被拒过"在人的读数面上不可见。
    # 名字用 `registration_refusals`（与 `action_refusals` / `final_refusals` 分开）。
    try:
        from ..secretary import registration_refusals as _registration_refusals

        refused = _registration_refusals(store_.root)
    except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"，不许折成"没人被拒"
        refused = {"checked": False, "count": 0, "items": [], "bad": [str(exc)],
                   "owner": "", "path": ""}
    # ---- 墙钟余量（2026-11-23 C1FIX-TIME）：M 按时间编排的唯一读数来源。
    #
    # 为什么放在 `state` 里而不是另开一件工具：M 每一趟的第一次调用就是它，
    # 而"还剩多少墙钟"与"还剩多少预算"是同一类"还能不能安排下一段活"的读数。
    # 只读：判定仍在 `policy.check`（`deadline_exceeded` / `budget_exceeded`）。
    try:
        wall = dict(c.wall_clock_reading())
    except Exception as exc:  # noqa: BLE001 —— 读不成是 unknown，不许折成"不限"
        wall = {"checked": False, "limited": None, "wall_clock_sec": None,
                "elapsed_sec": None, "remaining_sec": None, "deadline_hit": None,
                "reason": f"墙钟读数没取到：{type(exc).__name__}: {exc}"}
    # 预算余量：复用 `Conductor.budget_note`（与派活前那道 guard 同一份 `meter`），
    # 只把键名摆成"已花 / 上限 / 还剩"三格 —— 不另算第二份口径。
    try:
        note = dict(c.budget_note(scope="conductor.state"))
    except Exception as exc:  # noqa: BLE001
        note = {"checked": False, "reason": f"预算读数没取到：{type(exc).__name__}: {exc}"}
    spent_usd = note.get("spent_usd")
    budget = {"checked": bool(note.get("checked")),
              "spent_usd": None if spent_usd is None else float(spent_usd),
              "usd_budget": note.get("usd_budget"),
              "remaining_usd": note.get("usd_left"),
              "over_budget": bool(note.get("over_budget")),
              "reason": str(note.get("reason") or "")}
    # ---- 台账资产读数（2026-11-28 业主裁定：M 判「能不能成文」时看的那一屏） ----
    #
    # 为什么挂在 `conductor.state` 里而不是另开一件工具：M 每一趟的第一次调用就是
    # 它，而「盘上有哪些资产」与「还剩多少墙钟 / 预算」是同一类「还能不能安排下一段
    # 活」的读数（同一族的理由见上面墙钟那一段）。**只读**：这一格不判够不够 ——
    # 「够不够、写不写、写多宽」是 M 的判断（裁定逐字：「究竟最后写什么由 M 判断」），
    # 所以读数里没有 ready / sufficient 这类结论键，只有资产、缺口与派活当时有没有
    # 成文依据这三样事实。判据：`tests/test_m_asset_reading.py`。
    #
    # 读失败时**不许**把这一格折成「没有缺口」（那是这一族最贵的假绿）：读不到就
    # `checked=false` + `why` 点名缺哪一条，与上面 `programs` / `wall_clock` 同一套
    # 三态纪律。它也绝不因为它自己读失败而把 `conductor.state` 整件打崩 ——
    # 一个读数的失败不该让开工那一屏消失。
    try:
        from .. import ledgerassets as _LA

        assets = dict(_LA.ledger_assets(store_, str(getattr(store_, "root", "") or "")))
    except Exception as exc:  # noqa: BLE001 —— 读不成是「没查成」，不是「没有缺口」
        assets = {"checked": False,
                  "why": f"台账资产读数没取到（{type(exc).__name__}: {exc}）",
                  "gaps": [{"code": "reading_unavailable",
                            "detail": "整条读数没取到 ⇒ 这一屏没有可读的资产判断"}],
                  "counts": {}}
    # ---- 手稿资产清点（2026-11-30 经验继承）：`tables` 数行、`ledger_assets` 数"行上有稿"，
    # 两者都回答不了「盘上有几份稿」。继承来的工作区没有会话记录但有一批稿 —— 这一格给
    # by_family 的 on_disk / cited / signed / uncited（逐份点名）。它是读数，不是门：
    # `uncited > 0` 在继承来的工作区里是正常形态，所以**不进** `closing.DEFAULT_CHECKS`。
    try:
        from .. import inherit as _INHERIT

        manuscript_assets = dict(_INHERIT.manuscript_assets(
            str(getattr(store_, "root", "") or ""), store_))
    except Exception as exc:  # noqa: BLE001 —— 读不成 = 没查成，不折成「没有稿」
        manuscript_assets = {"checked": False,
                             "why": f"手稿资产读数没取到（{type(exc).__name__}: {exc}）",
                             "by_family": [], "totals": {"on_disk": None, "cited": None,
                                                         "signed": None, "uncited": None},
                             "problems": [str(exc)]}
    # ---- C 的证明链报告读数（FIXSUMMON，2026-12-01）------------------------------
    #
    # M 的成文/收工教法要它核「C 有没有把 kind=proof_chain 的报告登记进
    # analysis_reports」，而 M 的工具面上没有表查询 —— 这一格与 `tables` /
    # `ledger_assets` 同一类「开工或巡查前的一屏读数」。三态由
    # `papermapping.proof_chain_report_reading` 给：`present` / `absent` /
    # `unreadable`；读不成 `checked=false`，不折成「没派」。
    #
    # 为什么不再另写一份读法：`proof_chain_report_reading` 已经是 R8 的唯一读口
    # （`papermapping.py`），两份读法会在"别名档 / 读坏了"这两处漂移。
    try:
        from .. import papermapping as _PM

        proof_chain_report = dict(_PM.proof_chain_report_reading(
            str(getattr(store_, "root", "") or "")))
    except Exception as exc:  # noqa: BLE001 —— 读不成 = 没查成，不折成「没有报告」
        proof_chain_report = {"checked": False, "state": "unreadable",
                              "reports": 0, "proof_chain": 0, "report_ids": [],
                              "suggestions": [], "suggestions_checked": False,
                              "suggestions_note": "证明链报告读数没取到 ⇒ suggestions 没查成",
                              "why": (f"证明链报告读数没取到（{type(exc).__name__}: {exc}）"
                                      "⇒ 没查成，不是「没派」")}
    # ---- 队列余量 + 最近一次自动认领（2026-12-11，审计 M-1 / A-2）---------------
    #
    # `last_consume` 是"派活时框架顺手认领了 A 的检索队列"那件事的回执读数：改前它只
    # 留在 `stats.consume_counts` 的一个计数里，M 要另开 `ledger` / `watch` 才知道
    # 这次认领了什么、交回了什么。现在它与两条队列的余量同屏：`last.count` /
    # `last.consumed`（请求号、台账号、结局、新登记文献号）+ `remaining` +
    # `literature.next_action` / `dispatch`（"未处理 N 条 + 该派 B"的可执行读数）。
    # 读失败只把这一格标三态，不许让整屏消失。
    queues = _queue_backlog(store_)
    try:
        queues["last_consume"] = dict(c.consume_reading())
    except Exception as exc:  # noqa: BLE001 —— 读不成是「没查成」，不是「没认领过」
        queues["last_consume"] = {
            "checked": False, "last": {}, "receipt": "",
            "remaining": {"search_requests": -1, "literature": -1},
            "why": f"最近一次自动认领的读数没取到（{type(exc).__name__}: {exc}）",
        }
    data = {"root": str(getattr(store_, "root", "")), "tables": tables,
            "conjectures": conjectures, "tasks": len(c.tree()),
            "queues": queues, "programs": programs,
            "states": _states_reading(c), "registration_refusals": refused,
            "wall_clock": wall, "budget": budget, "ledger_assets": assets,
            "manuscript_assets": manuscript_assets,
            "proof_chain_report": proof_chain_report}
    return ok(data, **data)

@tool(
    "conductor.role_spec",
    '某角色的描述：职责 / 交付物 / 边界 / 政策 / 立场 / 签名错，外加能否被召唤；不给动作表与工具名',
    {
        "type": "object",
        "properties": {"role_name": {"type": "string", "description": "角色名（A–H / V / L）"}},
        "required": ["role_name"],
        "additionalProperties": False,
    },
    side_effect="read",
    roles=("M",),
    # 2026-10-15 补齐：这把工具体返回的是那个角色的整份 brief（六个字段），
    # 而声明里只列了 `{role, actions, tools, summonable}` ⇒ 声明契约与实跑分家
    # （`duty` / `boundary` / `policy` / `stance` / `signature_error` / `deliverable`
    # 六格没进键集合）。`returns` 只是台账/冻结快照的声明契约（`tools/base.py::ToolSpec`
    # 写明 ToolFace 的 description 不带 returns）—— 模型面看不到它，补齐它是为了让
    # 契约与实跑对上，不是为了让模型多看一眼。
    # 「2026-10-16（业主口径）」：这里「不再返回 `actions` / `tools`」。
    # 原话逐字：「M 只是个派活的……「不指定能力」。M 能看到的只是各角色描述，
    # 「看不到具体的工具箱与动作」，但可在角色描述中暗示它各角色能干什么。」
    # 所以这一格从"查它的动作面与工具面"改成"读它的描述"（`role` + `summonable`
    # + brief 六格）。留着 `actions`/`tools` 等于把刚在伙伴表上关掉的门又开半扇 ——
    # M 只要逐个角色查一遍，就能重新拿到每个角色的动作与必填参数。
    returns="{'role','summonable',"
            "'duty','boundary','policy','signature_error','deliverable','stance'}",
    scenario='派活前确认它能不能做这件事时用它，别猜',
    example='看 D 能不能写证明稿：回 duty / boundary / deliverable',
    example_code='conductor.role_spec(role_name="D")',
)
def conductor_role_spec(store, role_name: str) -> ToolResult:
    """工具体：某角色的「描述」（职责/交付物/边界/立场；不再给动作面与工具面）。"""
    from .. import capabilities as C
    from .. import leanscope as _LEANSCOPE

    # 业主 2026-10-22（「在Lean开关没开时隔绝L」）：按名取一个"这一档下不存在"的角色
    # 不给描述，也不给空壳（给空壳等于告诉模型"这个人存在、只是没内容"）。拒绝形状是
    # 受控的：`ok=False` + 理由码（`lean_off` / `lean_unreadable`）+ 开关读数六格。
    if _LEANSCOPE.is_hidden(role_name):
        payload = _LEANSCOPE.hidden_refusal(role_name, surface="conductor.role_spec")
        return ToolResult(False, payload, str(payload["error"]), payload)

    data = {"role": role_name,
            "summonable": role_name in C.ALLOWED_EDGES.get(S.CONDUCTOR_ROLE, frozenset()),
            # `draft/37` §108（用户口径"先加强描述"）：这一格此前只给"它有哪些动作"，
            # 而派活错的形态恰恰是"不知道它交付什么、不许做什么"。声明层
            # （`agentspec.AgentBrief`）里现成，现算给出去 —— 一份来源，不另抄。
            **{k: v for k, v in (_brief_of(role_name) or {}).items()
                if k in _ROLE_SPEC_BRIEF_KEYS}}
    return ok(data, **data)


#: `conductor.role_spec` 里转述声明层的那几格（`duty`/`deliverable` 是字符串，
#: `boundary`/`policy`/`stance` 是字符串列表，`signature_error` 一句话）。
_ROLE_SPEC_BRIEF_KEYS: tuple[str, ...] = ("duty", "deliverable", "boundary", "policy",
                                          "stance", "signature_error")


def _brief_of(role: str) -> dict[str, Any] | None:
    """从声明层读一个角色的 brief；读不到返回 `None`（不是空 dict）。

    为什么返回 `None` 而不是 `{}`：这几格是附加读数，读不到时调用方一格都不并——
    空 dict 会把"我们没记录"说成"它没有边界"（三态纪律：没查 ≠ 没有）；
    `None` 语义上没有冒充任何值，调用方也必须显式处理（`or {}`）。
    """
    try:
        from .. import agentspec as AS

        spec = AS.builtin_registry().get(role)
        brief = getattr(spec, "brief", None)
    except Exception:  # noqa: BLE001
        # 声明层读不到 ⇒ 这几个键是附加读数（有就多给几格），缺席不等于"这个角色没有边界"：
        # `role_spec` 的主读数（actions / tools / summonable）照旧由另一条路给出，
        # 而"这个角色存不存在"由那条路承担（不在就 actions 空、summonable=False）。
        return {}
    if brief is None:
        # 理由（R002）：声明层里没有这个角色的 brief ⇒ 附加读数缺席，返回 None；
        # 缺的是「我们没记录」，不是「它没有」（三态纪律：没查 ≠ 没有）。
        return None
    return {"duty": str(brief.duty), "deliverable": str(brief.deliverable),
            "boundary": [str(x) for x in brief.boundary],
            "policy": [str(x) for x in brief.policy],
            "stance": [str(x) for x in brief.stance],
            "signature_error": str(brief.signature_error)}

@tool(
    "conductor.acceptance",
    '只读：读某项目的验收表（默认 out/package/ACCEPTANCE.md），逐行给出 P1–P11 的判据名 / 结论 / 读数；可只读指定几行',
    {
        "type": "object",
        "properties": {
            "project_dir": {"type": "string",
                            "description": "项目根（相对工作区；`.` 或空 = 工作区自己就是项目根）"},
            "rel_path": {"type": "string",
                         "description": "验收表相对项目根的路径（缺省 out/package/ACCEPTANCE.md）"},
            "max_chars": {"type": "integer", "minimum": 0, "maximum": 4000,
                          "description": "每行读数最多留多少字（缺省 60；0 = 不截断）"},
            "ids": {"type": "array", "items": {"type": "string"},
                    "description": "只要这几行（如 ['P5','P6']）；一次读不完时按批读"},
        },
        "required": [],
        "additionalProperties": False,
    },
    side_effect="read",
    roles=("M",),
    returns=("{'found','path','title','conclusion','rows','row_count','ok_count','not_ok_count',"
             "'readings_truncated','row_ids','problems','documents'}；"
             "rows[] 每项是 {'id','name','ok','reading','reading_chars'}；"
             "给了 ids 时多 {'requested','unknown_ids'}"),
    scenario='交差前逐条对齐交付说明；一次读不完时按 ids 分批',
    example='读 P1、P2 两行：回 rows 与 problems；表不在盘上如实报',
    example_code='conductor.acceptance(project_dir="projects/p1", ids=["P1", "P2"])',
)
def conductor_acceptance(store, project_dir: str = "", rel_path: str = "",
                         max_chars: int = 60, ids: list | None = None) -> ToolResult:
    """工具体：把验收表读成结构化的十行（读不到就如实说读不到，不给空表）。
    `ids` 是给"一次读不完"准备的：真机实测（2026-09-29）十行的完整读数会被上下文预算剪枝，而主控手里没有读文件工具（它的面只有 `conductor.*`）⇒
    被剪掉的部分读不回来。按批读是"不靠猜"的做法（而不是让 M 猜 P5–P11 写了什么）。
    ## 路径解析（`draft/37` §88：这一处是三个落点里被漏掉的那一个）
    `conductor.acceptance(project_dir=".")` 原先按进程 cwd 解析 ——而工具描述逐字写的是"相对工作区"。T1 第 2 趟真机（2026-10-04）：
    主控传`{"project_dir": "."}`，工具去读 `agentflow/out/package/ACCEPTANCE.md`（工作区根相对）（进程 cwd 所在的仓
    库目录），连报两次"验收表不在盘上"，而那张表就在工作区里—— 主控因此始终没看到 P1–P11 判据，后面每一跳都靠猜。
    同一件事 `closing.resolve_under_workspace` 的 docstring 里已经记过一次（`draft/37` §60：`closing` 与 
    `reviewaccept` 都改成了那一个解析口），本工具是那批里的第三个落点却漏改了 ⇒ 现在共用同一个解析口，不另写一份。
    """
    raw_project = str(project_dir or "").strip()
    if store is not None:
        # 局部 import：与 `conductor_closing` 同一写法（`closing` 这一支只在真调用时才需要）
        from .. import closing as CL

        base = Path(CL.resolve_under_workspace(store, raw_project or "."))
    else:
        base = Path(raw_project or ".")
    rel = rel_path or "out/package/ACCEPTANCE.md"
    path = (base / rel).resolve()
    if not path.is_file():
        return fail(
            f"验收表不在盘上：{path} ⇒ 没查成（不是「没有判据」）。"
            f"基准＝{base}（相对工作区的路径按工作区根解析）；"
            "先让项目跑一次验收脚本，或把 rel_path 指对。",
            kind="no_acceptance_table", path=str(path), base=str(base), found=False,
        )
    got = _parse_acceptance(path, max_chars=max_chars)
    # 验收表背后的 documents 行（`draft/28` §196 第 2 条）：真机实测 —— M 拿验收表标题里的
    # `draft/31` 当 doc_id 去派 H 审校，H 回"draft/31 不在 documents 表"，于是
    # "核验证明"这条链在第一跳就断了。表和行都在库里，工具就该一起给出来，
    # 而不是让主控从一个标题里猜一个号。
    if store is not None:
        try:
            rows = store.rows("documents")
        except Exception as exc:  # noqa: BLE001 —— 读不到就如实说，不编一个空清单
            got["documents"] = []
            got["problems"] = list(got["problems"]) + [
                f"读不到 documents 表：{type(exc).__name__}: {exc} ⇒ 猜不出该审哪一行"]
        else:
            got["documents"] = [{"doc_id": str(r.get("doc_id") or ""),
                                 "kind": str(r.get("kind") or ""),
                                 "title": str(r.get("title") or ""),
                                 "status": str(r.get("status") or ""),
                                 "claims": len(r.get("claims") or [])} for r in rows]
    else:
        got["documents"] = []
        got["problems"] = list(got["problems"]) + [
            "没有 store ⇒ 说不出验收表背后的 documents 行是哪一条（没查成，不是「没有」）"]
    # ---- D-38 C（2026-10-24）：论文包缺对应表时，M 手里的验收表要能读到这件事。
    #
    # 为什么要接到这里：D-38 两趟真机的 out/package 里只有两份验收表，M 读验收表时
    # 看不到"论文欠一张对应表"这一项 —— 于是它在验收表里连那一行都不会写。判据与
    # 收工门那一格共用同一处实现（`closing.mapping_absence_reading`），这里只把
    # 结论翻成一句 M 能照写的话；表在盘上时这句话不出现（不是一句恒真的提示）。
    if store is not None:
        try:
            written = CL.mapping_absence_reading(store, base)
        except Exception as exc:  # noqa: BLE001 - 没查成也要说出来，不许静默当成"表在"
            got["problems"] = list(got["problems"]) + [
                f"论文对应表这一项没查成：{type(exc).__name__}: {exc} ⇒ 验收表里那一项记"
                "「未核到」，不许记「成立」"]
        else:
            if written.get("missing"):
                got["problems"] = list(got["problems"]) + [
                    f"论文包里没有 {written['mapping_json']}（有 "
                    f"{written['statements']} 条命题、{written['documents']} 份稿件）⇒ "
                    "验收表里「论文对应表」那一项记「未完成」；缺对应表 ⇒ 论文无法从稿件"
                    "追溯到台账（不许记 `na`、也不许把那一行省掉）"]
    # ---- D-38 第二步（2026-10-24）：机器可判那一份里「论文对应表」这一档的三种形态。
    #
    # 为什么接在这里：M 写两张表（人读的 ACCEPTANCE.md 与机器可判的
    # ACCEPTANCE-TARGETS.json），而这一档此前只有人读那张能表达「未完成」。
    # 三种形态都要读得出来，且老工作区不因为门加了一档而变红：
    #   - 机器表里那一行缺失（老工作区）⇒ 读成「没查成」（unknown），不判红，点名请 M 补；
    #   - 机器表里记了 na + 理由 ⇒ 不适用（na 不是通过，也不是失败）；
    #   - 人读表里那一行记「未完成」⇒ 它没过（解析器已读成 ok=False）。
    # 判据本体在 `closing`（`paper_mapping_cell_reading` / `acceptance_absent_kind_state`）；
    # 这里只读表、只把结论翻成一句 M 能照写的话。没有那份机器可判文件时一言不发
    # （那一趟没走机器可判那一档，由收工门自己判，不在这里补噪音）。
    got["problems"] = list(got["problems"]) + _paper_mapping_leg_problems(
        base, [r for r in got["rows"] if isinstance(r, Mapping)])
    if ids:
        want = [str(x) for x in ids]
        keep = [r for r in got["rows"] if r["id"] in want]
        missing = [x for x in want if x not in {r["id"] for r in got["rows"]}]
        got["rows"] = keep
        got["row_count"] = len(keep)
        got["ok_count"] = sum(1 for r in keep if r["ok"])
        got["not_ok_count"] = len(keep) - got["ok_count"]
        got["requested"] = want
        got["unknown_ids"] = missing
        if missing:
            got["problems"] = list(got["problems"]) + [f"这些行不在验收表里：{missing}"]
    else:
        # 没给 `ids` 时这两栏也必须在：`returns=` 声明了它们，而"声明了却没给"
        # 是一条会被机械核的判据（实测撞过）。空列表的语义是"没有指定 / 没有未知"，
        # 与"没有这一栏"是两件事。
        got["requested"] = []
        got["unknown_ids"] = []
    # 成功支写成字面量键表：让"返回了哪些键"静态可见（与论文包四件同一条纪律）。
    return ok({
        "found": got["found"], "path": got["path"], "title": got["title"],
        "conclusion": got["conclusion"], "rows": got["rows"],
        "row_count": got["row_count"], "ok_count": got["ok_count"],
        "not_ok_count": got["not_ok_count"],
        "readings_truncated": got["readings_truncated"], "row_ids": got["row_ids"],
        "problems": got["problems"], "requested": got["requested"],
        "unknown_ids": got["unknown_ids"],
        # 验收表背后的 documents 行（§196 第 2 条）：主控据此派审校，不必从标题猜号。
        "documents": got.get("documents") or [],
    })


# TOOLFACE-CLEAN（业主 2026-11-22：实现只留在代码注释里）
# 旧 summary 的实现细节，逐字搬到这里（模型面只留能力与用法）：
# 旧 summary 的判据细节：`substance` 要 `statements` 等表非空；八格轴与 M 那一句合成一份结论
# （实现 `closing.closing_verdict`），`can_close` 是它的三态出口；M 给判据的那一次调用落
# `out/report/m-verdicts.jsonl`（append-only，取最后一行）。
@tool(
    "conductor.closing",
    '跑收工门：八格逐格 ∧ goal_met ∧ 名册净 ∧ 程序停 ∧ 无 blocker；unknown 不算过；另回 statements 内容层与 review_acceptance',
    {
        "type": "object",
        "properties": {
            "project_dir": {"type": "string",
                            "description": "项目根（相对工作区；正文与编译回执在 <它>/out/package/ "
                                           "—— 传 out/package 目录会把 out/package 拼两次；不给 ⇒ "
                                           "论文那一格是 unknown）"},
            "report_path": {"type": "string",
                            "description": "**可选**的工作报告路径（工作区相对）：只算交付本体"
                                           "里的一件。报告已不是交付约定（交付 = 这一趟的 "
                                           "`final`）⇒ 不给是正常的"},
            "cap_usd": {"type": "number", "minimum": 0,
                        "description": "这一趟的成本上限（美元）—— 内容级验收的"
                                       "「在成本上限内」那一格用它判；**不给 ⇒ 现读预算寄存器**"
                                       "（`budget.json` 的总额度），寄存器里也没有 / 读不懂 ⇒ "
                                       "那一格才是「没查成」而不是通过（负数会被参数校验拒成 "
                                       "param_error）。两个来源都会记进那一格的读数"
                                       "（`cap_source` = `caller` / `register`）"},
            "goal": {"type": "string",
                     "description": "你这一趟的目标（一句话）。收工门要你交这一格：目标没交 ⇒ "
                                    "那一份结论是 unknown（不是「可以交」）"},
            "goal_met": {"type": "boolean",
                         "description": "**你的判断**：目标达成了没有（它只是那一份权威结论的"
                                        "一格，不是它的替身 —— 2026-11-19 起「八格全过 ∧ 你这一句 "
                                        "∧ 名册销干净 ∧ 程序停干净 ∧ 无 blocker」合成一个结论）。"
                                        "不给 ⇒ 这一格 `m_says_done=false`，整份结论 unknown"},
            "basis": {"type": "string",
                      "description": "你凭哪几条读数这么判（可写台账计数 / 交付物路径 / "
                                     "哪一格没过时你打算怎么把它做成 pass）"},
            "task_list": {
                "type": "array",
                "description": "**你自己列的任务列表**（业主 2026-10-09：「所有智能体是否能停"
                               "都是看自己被派的活有没有做完，M 也不例外，只是 M 需要根据用户"
                               "指令给自己设计任务列表」）—— 每一项写清做什么、做完了没有",
                "items": {
                    "type": "object",
                    "properties": {
                        "what": {"type": "string", "description": "这一项是什么活"},
                        "state": {"type": "string",
                                  "enum": ["done", "not_done", "cannot"],
                                  "description": "done=做完了；not_done=还没做；"
                                                 "cannot=做不了（must 写 why）"},
                        "why": {"type": "string",
                                "description": "not_done / cannot 的理由（做不了时必填）"},
                    },
                    "required": ["what", "state"],
                    "additionalProperties": False,
                },
            },
        },
        "required": [],
        "additionalProperties": False,
    },
    side_effect="read",
    roles=("M",),
    returns=("{'m_says_done','can_close','can_close_reason','closable','machine_pass',"
             "'m_verdict','overrode','verdict_conflicts',"
             "'verdict_note','verdict_written',"
             "'status','failed','unknowns','findings','readings','summary','review_acceptance'}；"
             "**`can_close` 是那一份权威结论的三态出口**（`bool | None`：`None` = 没查成，"
             "既不是过也不是不过，不许读成通过）；结论 = 八格全 pass ∧ `m_says_done` ∧ "
             "`retire.complete` ∧ `programs_ok` ∧ 没有 blocker（`closing_verdict` 一处算）。"
             "`m_says_done` 是其中 M 的那一格（按自己列的 `task_list` 判『活做完了没有』，"
             "结论写在 `goal_met`），`machine_pass` 是同一份结论里「八格轴」的读数；"
             "两者与整份结论不一致时 `overrode` 逐格点名、自述与自己的列表对不上时 "
             "`verdict_conflicts` 逐项点名；M 没给判据 ⇒ 整份结论 unknown + 『没人判过』；"
             "`closable` 是给调用方的那个布尔（会不会交）；"
             "M 给了判据 ⇒ 那一次调用把它落到 `out/report/m-verdicts.jsonl`"
             "（运行外那一趟/发布门读同一份），落盘结果在 `verdict_written` 里；"
             "status 的键是八格检查（contradictions/load_bearing/delivery/"
             "user_pending/substance/acceptance/artifact_ledger/literature_pending），"
             "值是三态之一（通过 / 拦住 / 没查成）；"
             "`delivery` 那一格给的是这一趟的交付读数：收件人（`to`=用户）、"
             "`delivered`（投递，含 `delivered_at`）与 `read`（已读三态）两格，"
             "外加 `bodies`（交付本体：`final` / `documents` 行 / `main.tex`+`main.pdf`），"
             "**报告文件不再是交付物**（2026-11-30：`final` 是第一类载体）；"
             "`paper` 不是门的一格：它落在 `readings.delivery.bodies.paper`（`receipt_matches_tex` 三态：True/False/None；顶层没有 `readings.paper`），由 M 判断该不该出论文；"
             "acceptance 那一格的 readings 里逐行给出：判据号、名称、受控档位、阈值、"
             "台账现算值、是否满足（不满足的那几行同时进 findings）；"
             "**读不懂的行**各自带 `state=\"unreadable\"` + `reason`（空 id / id 重复 / 词表外的 kind / "
             "`na` 无理由 / 阈值不是整数 / 台账读不到），读数里另有 `rows_unreadable`（条数）与 "
             "`unreadable_rows`（逐条 id/kind/code/reason）—— `unreadable` 既不是通过、也不进未满足，"
             "它让**整格落 `unknown`**（绝不 `pass`）；读表那一层（`conductor.acceptance`）同样把这类行"
             "标 `unreadable` 并在 `problems` 里点名（两边同一处口径：`closing.acceptance_row_state`）；"
             "artifact_ledger 那一格的 readings 里给出对不上的行数与逐条说明；"
             "findings[] 每项是 {'check','code','level','detail'}；"
             "review_acceptance 是那一栏内容级验收读数："
             "{'passed','criteria','failed','auxiliary','auxiliary_note','readings','summary'}，"
             "criteria[] 每项是 {'key','name','state','detail'}（`key`/`name` 与顺序现取自 "
             "`reviewaccept.CRITERIA`，`state` 是三态之一），"
             "auxiliary[] 每项是 {'key','label','value'}（标签现取自 `reviewaccept.AUXILIARY_SIGNALS`，"
             "值只作辅助、一个都不参与 `passed`），"
             "auxiliary_note 就是那一句『辅助读数逐字禁止拿来当通过』的来源"
             "（`reviewaccept.ReviewAcceptance.to_dict` 的原话）"),
    scenario='收工前最后一次判定；没给 goal_met 等于没判',
    example='交结论与判据：回 can_close 三态与 failed / unknowns',
    example_code='conductor.closing(goal="交出论文包", goal_met=True, basis="八格与验收表")',
)
def conductor_closing(store, session=None, project_dir: str = "", report_path: str = "",
                      cap_usd: float | None = None, goal: str = "",
                      goal_met: bool | None = None, basis: str = "",
                      task_list: Any = None) -> ToolResult:
    """工具体：把收工门包成一次只读调用（判据在 `agentflow.closing`，这里不另写一份）。
    `session` 是装配期注入的「会话身份」（`draft/37` §63，修法 B）`session` = `{"root": <会话记录根>, "sid": <这一趟的会话号>}`，由
    `tools.build_registry(session_root=..., sid=...)` 放进装配依赖里。为什么不让工具体自己"猜"一个 sid：真机实测（第 11 趟 `real11`）主控在第 28 步调 
    `conductor.closing` 拿到 `can_close: true, failed: []`，而同一次运行外部带 `sid=real11` 的读数报 `failed: ['user_pending']` ——工具体此前按 
    `sid=None` 走到了缺省会话文件 `sessions/<今天>.jsonl`，而那一趟的提问落在 `sessions/real11.jsonl`。没注入时按 `closing.NO_SESSION` 传下去 ⇒ 那一格记 
    `unknown`（不是 pass，也不是"读今天那份"——三态纪律）。
    收工那一步也要看得见内容级验收（所有者 2026-10-07 裁定「题 13 选 B」）决定收工的人是主控，而"能不能交"有两层问法：收工门的八格问结构与凭据，`reviewaccept` 问同一份交付的内容层（定理台账有没有假设与出处、三态分
    支、成本上限、每跳的输入可读、附件诚实）。第二层此前只有 CLI 出口（`agentflow closing`）能看见，运行内的主控看不见 —— 于是它做收工决定时手里只有八格。
    为什么与 CLI 出口同形：两个入口读的是同一批入参（`project_dir` /`report_path` / `session_root` / `sid` / 成本上限），就该给出同一栏读数 ——判据名、判据顺序、辅助读数的标签与那句禁令
    全部现取自 `reviewaccept`（`CRITERIA` / `AUXILIARY_SIGNALS` / `to_dict`），本文件不抄第二份。
    `cap_usd` 不给时成本那一格是「没查成」而不是「通过」（与 CLI 那边的缺省一致）。
    收工门是一份权威结论（2026-11-19 追认，推翻 2026-10-09 的"两条轴"）：
    `goal` / `goal_met` / `basis` / `task_list` 是 M 交给那一份结论的一格，不是它的替身；
    结论 = 八格全 pass ∧ `m_says_done` ∧ `retire.complete` ∧ `programs_ok` ∧ 没有 blocker，
    由 `closing_verdict` 一处算、`can_close` / `machine_pass` / 退出码全从它派生。
    M 不给 `goal_met` ⇒ 整份结论 unknown（不是「可以交」）。内容级验收（`review_acceptance`）
    照旧只是读数 —— 它从不参与 `can_close`，这一条从裁定题 13 起就没变过。
    判据由 M 在运行内给，而门还有运行外的出口（`agentflow closing` / 发布门）：两处必须得出同一个结论（`draft/37` §63 记过一次"运行内 `can_close=true`、外部 `failed=[...]`"的
    假绿）。所以 M 给判据的那一次调用把它落到`out/report/m-verdicts.jsonl`（append-only，取最后一行）—— 运行外那一趟没有显式入参时读它。门本身仍然只读：`check_closing` 不写任何东西，写这
    一笔的是本工具（M 的动作），落盘失败如实进 `verdict_written`。
    """
    if store is None:
        # 2026-11-03（153-U-01/U-02）：三态纪律 —— "没查成"不是"机器说不通过"，
        # 所以 `can_close` 给 None（不是 False），并把原因写进 `can_close_reason`。
        return fail("没有工作区 ⇒ 收工门没查成（不是「可以交」）", kind="no_store",
                    can_close=None,
                    can_close_reason=("no_store：没有工作区 ⇒ 这一格没查成"
                                      "（既不是过也不是不过）"))
    from .. import closing as CL
    from .. import reviewaccept as RX

    sess = session if isinstance(session, Mapping) else {}
    session_root = str(sess.get("root") or "") or None
    sid = str(sess.get("sid") or CL.NO_SESSION)
    # ---- 受控拒绝（2026-11-03 第二笔）：号不在盘上 ⇒ 门根本不跑，而且这一趟的判据
    # 也不许先落盘（拒绝 = 一行都不写）。句子与码由 `closing.closing_session_identity`
    # 一处给出 ⇒ 与 `agentflow closing`、`readouts.gates_readout` 同文同码（2）。
    ident = CL.closing_session_identity(
        session_root or getattr(store, "root", ""), sid)
    if ident.problem:
        return fail(ident.problem, kind=str(ident.code or "no_such_session"),
                    refused=True, exit_code=2, session=str(sid or ""))
    sid = ident.sid
    # 落盘先于读数：这一次调用给出的判据要能立刻被"运行外那一趟"读到。
    written: dict[str, Any] = {"tried": False, "ok": False, "why": "", "path": ""}
    if goal_met is not None or (task_list if isinstance(task_list, (list, tuple)) else None):
        # 落点的解析必须与门读侧同一条口径（`resolve_under_workspace`）：工具契约写的
        # 是"相对工作区"，而 `Path(".")` 是按进程当前目录解析的 —— 真机 t1v 就是
        # 这么把判据写到跑批的工作目录里去的（M 判了达成，而外部门说"没人判过"）。
        vroot = CL.resolve_under_workspace(store, str(project_dir or "")) or str(
            session_root or getattr(store, "root", "") or "")
        if vroot:
            written["tried"] = True
            written["path"] = str(CL.m_verdicts_path(vroot))
            okw, whyw = CL.write_m_verdict(vroot, goal=goal, met=goal_met, basis=basis,
                                           tasks=task_list or (), sid=str(sid or ""))
            written["ok"], written["why"] = bool(okw), str(whyw)
        else:
            written = {"tried": False, "ok": False, "path": "",
                       "why": "没有项目根/会话根 ⇒ 判据没落盘（运行外那一趟会读不到）"}
    # 2026-11-03（153-U-01/U-02 第 2 笔）：把机器口径的两个喂参交下去 —— 运行内这一趟
    # 有台账与进程读数，所以 `can_close` 在这里才算得出来（喂不齐时仍是 None + reason）。
    feed = CL.machine_feeders(store, root_task_id=str(getattr(store, "root", "") and ""))
    # 内容级验收（§17.3）：同一批入参走只读入口 `reviewaccept.check_review`。
    # 为什么在 `check_closing` 之前算（2026-12-01 接线）：改前它只被装进返回值 ——
    # 真机 `projects/paper-rewrite-2` 的四次收工都是 `passed=false`，而 `can_close`
    # 一次都没读过它（业主裁定「把 `review_acceptance` 接进 `can_close`」）。
    # 现在算完就交给门：`fail` ⇒ blocker；「读不成」⇒ 结论 unknown。
    acc = RX.check_review(store, project_dir=project_dir, report_path=report_path,
                          session_root=session_root, cost_cap_usd=cap_usd, sid=sid)
    ra = acc.to_dict()
    rep = CL.check_closing(store, project_dir=project_dir, report_path=report_path,
                           session_root=session_root, sid=sid,
                           goal=goal, goal_met=goal_met, basis=basis,
                           task_list=task_list or (),
                           retire=feed.get("retire"), programs=feed.get("programs"),
                           review_acceptance=ra)
    data = rep.to_dict()
    # 未处理文献的读数挂进收工面（与 `conductor.state` 的 `queues.unprocessed_literature`
    # 同一份实现）：M 决定"收工前还要不要单派 B"时，这一格与八格同屏，不用另开一轮
    # `conductor.state`。读不到只把这一格标三态，不许带走收工读数。
    try:
        data.setdefault("readings", {})["unprocessed_literature"] = (
            _LR.unprocessed_literature_reading(store))
    except Exception as exc:  # noqa: BLE001 - 读数挂不上不许带走收工
        data.setdefault("readings", {})["unprocessed_literature"] = {
            "checked": False, "count": None, "ids": [], "with_relations": None,
            "rows": [], "note": _LR.UNPROCESSED_LITERATURE_NOTE,
            "should_dispatch": None, "dispatch": {},
            "why": f"未处理文献读数没取到（{type(exc).__name__}: {exc}）⇒ 没查成",
        }
    # ---- 2026-11-16（V 回执层退场）：门读数算完之后，同一条调用链补开/对账两族义务。
    #
    # 落点刻意选在"门读数已经算完"之后：`check_closing` 仍然只读（它被文档与
    # 判据钉成"不写任何东西"），补开与对账是这一次工具调用自己的副作用，读数进
    # `readings` 那一格 —— 不新增顶层键 ⇒ 不动 `returns=` 声明、不动工具面 golden。
    #
    # 这里补的是义务（漏开的 `v-resubmit@` / `b-register@` 与作废/收口），
    # 不再补投回执：判词送达由 `vreviews.deliver_review` 与 `agent_loop.deliver_v_verdicts`
    # 两条既有路承担，两条都经板项 / 信箱唤醒收件人（见 `obligations` 的模块 docstring）。
    try:
        from .. import obligations as _OBL

        # 工作区根的口径与下面 `reviewaccept.check_review` / `verdict_written`
        # 那两处逐字相同：会话根优先，退回 store.root。改前这里写的是一个
        # 不存在的局部名 `root`（函数签名里没有它）⇒ NameError 被下面的
        # `except Exception` 吞成 `checked=False`，义务对账这一格从此永远
        # 「没跑成」，而收工门照样返回读数（真机 lp-ball-9 两次 closing 都是这一格）。
        _obligations = _OBL.reconcile(
            store=store, root=session_root or getattr(store, "root", ""),
            caller="conductor.closing")
    except Exception as exc:  # noqa: BLE001 —— 对账没跑成不许带走收工读数
        _obligations = {"checked": False,
                        "reason": (f"义务对账没跑成（{type(exc).__name__}: {exc}）"
                                   "⇒ 不是「没有漏开的义务」")}
    try:
        data.setdefault("readings", {})["v_obligations"] = _obligations
    except Exception:  # noqa: BLE001 —— 读数挂不上不许带走收工
        pass
    # 内容级验收已在 `check_closing` 之前算好（`acc` / `ra`）：2026-12-01 起它进
    # `can_close`（`fail` ⇒ blocker）。这里不再重算 —— 两处各算一份必然分叉。
    # 2026-11-03（153-U-01/U-02）起"能不能交"看 `rep.closable`；2026-11-19 之后它读的是
    # `closing_verdict` 那一份唯一结论（不再退回任何一条单轴）；`can_close`
    # 本身仍是三态（None = 没查成，不许读成通过）。
    kind = "" if rep.closable else ("closing_unknown" if CL.tri_state_exit_code(rep) == 2
                                    else "closing_blocked")
    return ok({
        "m_says_done": data["m_says_done"],
        "can_close": data["can_close"],
        "can_close_reason": data["can_close_reason"],
        "closable": data["closable"],
        "machine_pass": data["machine_pass"],
        "m_verdict": data["m_verdict"], "overrode": data["overrode"],
        "verdict_conflicts": data["verdict_conflicts"],
        "verdict_note": data["verdict_note"],
        "verdict_written": written,
        "status": data["status"],
        "failed": data["failed"], "unknowns": data["unknowns"],
        "findings": data["findings"], "readings": data["readings"],
        "summary": rep.summary(),
        # 判据名与顺序现取自 `RX.CRITERIA`、辅助读数的标签现取自
        # `RX.AUXILIARY_SIGNALS`：与 CLI 出口同一处口径，本文件不写死任何一个名字。
        "review_acceptance": {
            "passed": ra["passed"],
            "criteria": [{"key": key, "name": name,
                          "state": ra["criteria"].get(key, "?"),
                          "detail": ra["details"].get(key) or ""}
                         for key, name in RX.CRITERIA],
            "failed": ra["failed"],
            "auxiliary": [{"key": key, "label": label,
                           "value": ra["auxiliary"].get(key)}
                          for key, label in RX.AUXILIARY_SIGNALS],
            "auxiliary_note": ra["auxiliary_note"],
            "readings": ra["readings"],
            "summary": acc.summary(),
        },
    }, kind=kind, blocked=not rep.closable,
        blocker_count=len(rep.blockers), unknown_count=len(rep.unknowns))

#: 装配清单（`T-8`）：`(工具体函数, 需要从装配期注入的名字)`。
@tool(
    "conductor.status_report",
    '项目状态报告：只读收集产出 / 交接 / 在飞卡点 / 被拒与插话，落 out/report/STATUS-<ts>.{md,json}。旁路观测：不发问、不停别人的循环',
    {"type": "object",
     "properties": {"since": {"type": "string",
                              "description": "只统计这个 ISO 时间前缀之后的读数（如 2026-10-05）"},
                    "out_dir": {"type": "string", "description": "报告落哪个目录（缺省 out/report）"}},
     "required": [], "additionalProperties": False},
    side_effect="write_local",
    roles=("M",),
    returns=("{'ok','md','json','tables','manuscripts','in_flight','attack_rounds',"
             "'interjections','next_steps','child_wait_invariant','note'}；"
             "child_wait_invariant 是不变量『活跃子代理 ⇒ 必有一条等它的计时器』的读侧判据"
             "（逐趟给 by_parent / unwaited / problems）"),
    scenario='用户问「现在什么情况」时用它，别去逐张表翻',
    example='出当前状态报告：回 md / json 两个落点与四类读数',
    example_code='conductor.status_report(since="2026-11-22")',
)
def conductor_status_report(_conductor, since: str = "", out_dir: str = "") -> ToolResult:
    """工具体：只读收集 + 落盘，并把四类读数回给主控（实现只有一份：`statusreport`）。"""
    from .. import statusreport as SR

    c = _conductor()
    root = Path(str(getattr(getattr(c, "store", None), "root", "") or "."))
    report, md, js = SR.write_status_report(
        getattr(c, "store", None), root, out_dir=(out_dir or None), since=since)
    # 不变量（活跃子代理 ⇒ 必有一条等它的计时器）的读侧判据：逐趟给。
    # 这一格是"这条不变量今天成不成立"唯一会被真机念出来的地方 —— 缺了它，
    # `child_wait_invariant` 就只在测试里活（2026-10-27 补线）。
    try:
        top = [r for r in c.tree() if not str(r.get("parent_task_id") or "")]
        invs = [c.child_wait_invariant(str(r.get("task_id") or "")) for r in top]
    except Exception as exc:  # noqa: BLE001 - 读不成是"没查成"，不是"不变量成立"
        invs = [{"checked": False, "parent": "", "active_children": [], "waited": {},
                 "unwaited": [], "problems": [], "reason": f"{type(exc).__name__}: {exc}"}]
    data = {
        "ok": True, "md": str(md), "json": str(js),
        "tables": report["tables"], "manuscripts": report["manuscripts"],
        "in_flight": report["in_flight"], "attack_rounds": report["attack_rounds"],
        "interjections": report["interjections"], "next_steps": report["next_steps"],
        "child_wait_invariant": {
            "checked": all(i.get("checked") for i in invs) if invs else False,
            "by_parent": {str(i.get("parent") or ""): {
                "checked": bool(i.get("checked")),
                "active_children": list(i.get("active_children") or ()),
                "unwaited": list(i.get("unwaited") or ()),
                "problems": list(i.get("problems") or ()),
                "reason": str(i.get("reason") or ""),
            } for i in invs},
            "unwaited": sorted({t for i in invs for t in (i.get("unwaited") or ())}),
            "problems": [p for i in invs for p in (i.get("problems") or ())],
        },
        "note": ("这份报告是旁路观测：只读台账与手稿、零模型调用；"
                 "报告本身落在 out/report/ 下（那是产物，不是台账）"),
    }
    return ok(data, **data)


# TOOLFACE-CLEAN（业主 2026-11-22：实现只留在代码注释里）
# 旧 summary 的实现细节，逐字搬到这里（模型面只留能力与用法）：
# 旧 summary 的内部布局：一行板项 = `tasks` 里 `kind` 非空的行（`Conductor.board_view` 出读数）；
# 合成项（`pending_attack_*` / `pending_search_*`）不落台账，所以不计入 `board_open_count`。
@tool(
    "conductor.board",
    '只读：板上还挂着什么。一行 = 一个工作项；expects=ack 读过算完，expects=work 交付算完。读不成是 checked=false，不是空板',
    {"type": "object",
     "properties": {"limit": {"type": "number", "description": "最多列几项（默认 20）"}},
     "required": [], "additionalProperties": False},
    side_effect="read",
    roles=("M",),
    returns=("{'checked','board_open_items','board_open_count','readings'}"
             "；有合成项时另给 pending_attack_count / pending_attack_items / "
             "pending_attack_note 与 pending_search_count / pending_search_items / "
             "pending_search_note（合成项不落台账 ⇒ 不计入 board_open_count）"),
    scenario='想知道还有哪些活没消、谁欠回执时用它',
    example='看板：回 board_open_items / board_open_count 与合成项',
    example_code='conductor.board(limit=50)',
)
def conductor_board(_conductor, limit: int = 20) -> ToolResult:
    """工具体：转发 `Conductor.board_view`（工具只做适配层，权限判定不在这一层）。

    "读不成"必须显式报错而不是回一个空板：`checked=False` 说明没查成，
    而"板上没事"是 `checked=True` 且 `board_open_count==0`（只数真板项；合成项另有
    `pending_*_count`）—— 这两件事折平就是本仓最忌的形态。
    """
    view = _conductor().board_view(limit=int(limit),
                                   by_task_id=str(current_task_id() or ""))
    if not view.get("checked", False):
        raise ToolError(f"板读不成：{view.get('reason') or '未知原因'} ⇒ 这是『没查成』，"
                        "不是『板上没事』")
    return ok(view, **view)


#: 上行成功那一支里不属于载荷的两格（`data` 里不给，`meta` 里照旧给全）：
#: - `addressing`：`_escalation_roster_check` 的原样读数（`checked` / `how` / `kind` /
#:   `error` / `candidates` …）—— 它回答「这个编号是怎么被认成父的」；
#: - `roster_unavailable`：上一条派生出来的三态位（名册没读成 ⇒ 按运行期解析的父投递）。
#: 为什么分出来（判据 `test_no_tool_returns_a_top_level_key_it_does_not_declare`）：这两格
#: 是框架读数、不是这次上行的载荷，而 `returns=` 声明的就是 `data` 的键集合。读数一个字都
#: 没少：`ok(payload, got)` 把 `got` 留在 `meta`，而 `meta` 整格渲染进模型看到的结果 ⇒
#: 「模型不知道这两格存在」不会发生。不反向补进 `returns=`：那会让工具面与冻结快照
#: （`tests/golden/tool_surface_snapshot.json`，FC-27 禁改区）不一致，重冻必须由人逐格看过。
_ESCALATE_READING_KEYS: tuple[str, ...] = ("addressing", "roster_unavailable")


# TOOLFACE-CLEAN（业主 2026-11-22：实现只留在代码注释里）
# 旧 summary 的实现细节，逐字搬到这里（模型面只留能力与用法）：
# 旧 summary 的实现：收件人=运行期解析出的召唤者（`current_parent()` / `current_session()`），
# 不要求在 `edges` 里登记；成功时循环见到 `data.state` 就把这一趟收成 `stop_reason="escalated"`
# （退出码 5），受控拒绝用 `fail(kind=...)` 而不是把自己停掉。
@tool(
    "conductor.escalate",
    '把「我需要召唤者做什么」写进父代理的收件箱，并让本趟以 escalated 收工；顶层没有召唤者 ⇒ 拒（not_caller），一行不写',
    {"type": "object",
     "properties": {
         "need": {"type": "string", "minLength": 1, "maxLength": 300,
                  "description": "一句话说清要父代理做什么（≤300 字）"},
         "kind": {"type": "string", "enum": list(ESCALATE_KINDS),
                  "description": ("哪一类：" + " / ".join(ESCALATE_KINDS))},
         "evidence": {"type": "array", "items": {"type": "string"}, "maxItems": 20,
                      "description": "哪些台账 id 需要它（`lit:` / `stmt:` / `exp:` 等，可空）"},
     },
     "required": ["need", "kind"], "additionalProperties": False},
    side_effect="write_local",
    # 所有角色 + 主控（业主 2026-10-19：亲子天然双向，上行不是权限面的一条边）。
    # 副作用据实是「写」（业主 2026-11-05 裁定「乙」）：`Conductor.escalate` 往会话事件流
    # 追加一条 `agent_message`（进父的收件箱）与一条 `agent_escalation`（「这一趟为什么停在
    # 这里」的可审计留痕）—— 那是「工作区写」（`tools/base.py::EFFECT` 的两根轴是
    # 「数据表 / 工作区」）。声明 `read` 会把「写不写数据表」与「写不写工作区」折成同一件事，
    # 而它真的往盘上追加了事件行。
    # 只读角色（C/H/V）照样拿得到它 —— 靠的不是这条声明，而是可达性那一根轴：
    # 它登记在 `tools.UNIVERSAL_TOOLS` 里，`_role_surface` 对通用能力不按副作用等级剥离
    # （既有先例 `clock.timer_start` 一直是 `write_local`，C/H/V 照样拿得到）；
    # 它也不进 `READONLY_CALL_EXCEPTIONS` —— 那张表回答的是「谁能用」，通用能力不是例外。
    # 它一张数据表都不写 ⇒ `UNIVERSAL_TOOLS` 的登记写集仍是空集。
    roles=tuple(S.ROLES) + (S.CONDUCTOR_ROLE,),
    returns=("{'checked','ok','state','to','to_task_id','need','kind','evidence',"
             "'msg_id','reason','error','note'}"),
    scenario='子代理跑到一半卡住、要父代理补东西时用它，别干等下一轮',
    example='求父代理补一份输入：回 state=escalated；没有父时报 not_caller',
    example_code='conductor.escalate(need="E 缺模型缝，派不出去", kind="missing_input")',
)
def conductor_escalate(_conductor: Any, need: str, kind: str,
                       evidence: list | None = None) -> ToolResult:
    """工具体：转发 `Conductor.escalate`（判据在 `conductor.py`，这里不另写一份）。

    "我的召唤者是谁"与"这条留言该落进哪个会话"从调用上下文里读
    （`current_parent()` / `current_session()`）—— 工具的形状里没有这两格，
    而它们只有循环知道（`AgentLoop._do_tool` 用 `calling_as(...)` 挂上）。

    成功 ⇒ `ok(state="escalated")`：循环见到 `data.state` 就把这一趟收成
    `stop_reason="escalated"`（退出码 5）。受控拒绝 ⇒ `fail(kind=<理由码>)`：
    `not_caller`（没有父）「不会」停掉这一趟 —— 顶层 M 调错一次不该把自己停掉。
    """
    got = _conductor().escalate(
        need=need, kind=kind, evidence=list(evidence or ()),
        my_task_id=current_task_id(), by=current_caller_role())
    if not got.get("ok"):
        # 受控拒绝这一档的「理由码」放在 `meta.kind`（工具层统一的读法），
        # 而"哪一类需求"那一格改名成 `escalate_kind` 一并带回去。
        # 为什么不直接把 `got` 整个塞进 `fail(got)`：`got` 里已经有 `error` 这个键，
        # `fail(error, meta)` 会当场 TypeError（"got multiple values for argument"），
        # 于是拒绝变成 `kind="unexpected"` 的框架级失败 —— 理由码就此消失。
        meta = {k: v for k, v in got.items() if k not in ("error", "kind")}
        meta["kind"] = str(got.get("reason") or "escalate_refused")
        meta["escalate_kind"] = str(got.get("kind") or "")
        return fail(str(got.get("error") or "上行没成"), **meta)
    # 成功那一支：`data` 只给 `returns=` 声明过的那几格，名册寻址那两格留在 `meta`
    # （理由见 `_ESCALATE_READING_KEYS` 的注释）。
    payload = {k: v for k, v in got.items() if k not in _ESCALATE_READING_KEYS}
    return ok(payload, **got)


# ---------------------------------------------------------------- 销号（父发起，秘书落实）

#: `conductor.retire_child` 的三态（`state` 那一格）：可销 / 不可销 / 读不到。
#:
#: 为什么是三档而不是一个布尔：`Conductor.retire_ready` 与 `Secretary.retire` 各自都已经是
#: 三态的（`checked` 位），折成一个 `retired: bool` 会让「台账 / 名册读不出来」与「它还在飞」
#: 在读数上长得一模一样 —— 而父下一步该做的事正好相反（前者要重读一次，后者要等）。
RETIRE_CHILD_STATES: tuple[str, ...] = ("retired", "refused", "unknown")


def _parent_roles() -> tuple[str, ...]:
    """谁拿得到 `conductor.retire_child`：能当父的那些角色（边表里有出边）。

    ## 为什么从边表派生，而不是手写一份清单
    「谁能当父」的权威定义只有一处（`specs/<角色>.py` 的 `edges`，
    `capabilities.ALLOWED_EDGES` 是它的派生）。手写一份名单会在有人加边时静默漏掉那个角色，
    而漏掉的表现是"这个角色看不到销号工具" —— 它不报错，只会让那一支的名册越来越长
    （D-59 的原始症状：父从不给交完差的子销号）。

    ## 两处排除，都是结构性的、都登记在这里（不是遗漏）
    - `C` 没有出边（它不召唤任何人）⇒ 它当不了父，销号工具对它没有对象；
    - 只读角色（`C` / `H` / `V`）拿不到写工具 —— `ToolRegistry.for_role` 按
      `SIDE_EFFECTS_WRITE` 结构性剥离。本件落 `out/roster/*.jsonl`、并在台账里记一笔消边，
      是真写，所以它不能挂在只读角色面上（`AGENTS.md` 第七类：权限面被悄悄放宽 ⇒
      测试全绿、上线即越权）。「登记下来的缺口」：`H` 边表里有出边（`H→A/E/G`），
      它名下若有子代理，本工具不是它的销号入口 —— 那件事要由人（或一次
      明确放宽只读角色写面的裁定）来处理，而不是在这里静默抹掉。`V` 已经没有出边
      （2026-11-05 业主裁定「V 不应该有出边」）⇒ 它这一侧不再有这个缺口。
    """
    from .. import specs as _specs

    return tuple(sorted(r for r, out in _specs.edges().items()
                        if out and r not in READ_ONLY_ROLES))


#: 拿得到销号工具的角色（`_parent_roles()` 的读数，声明期算一次）。
_PARENT_ROLES: tuple[str, ...] = _parent_roles()


def _roster_secretary(conductor: Any, store: Any) -> Any:
    """这一趟「写名册的那个秘书」（与 `Conductor._register_roster` 同一条取法）。

    取法三档，与名册登记那一处逐字对齐（`roster_sink` 优先，其次 `secretary`）：
    销号必须落在「同一份名册文件」上，否则 `retire_ready` 说"可销"、名册里却找不到那个名字
    （两处各读一份名册的形态）。两档都空 ⇒ 现造一个：`Secretary` 的构造零模型调用，
    只读 root 与 store（`Secretary._conductor` 会用它读台账）。

    现造那一条走 `secretary.for_role_wired` 而不是裸的 `Secretary(...)`
    （2026-10-26 真机 sylow5）：后者不传 `seam=` ⇒ 这一名秘书没有判断面，任何经它
    落下去的判词（今天还没有，命题同一性那条判定就在同一个构造点上）
    都会静默折成 `checked=False`。缝从哪来写进 `Secretary.model_source`
    （秘书档没配 key 时它连着"为什么没缝"）。
    """
    for attr in ("roster_sink", "secretary"):
        got = getattr(conductor, attr, None)
        if got is not None:
            return got
    from ..secretary import for_role_wired as _secretary_wired

    root = getattr(store, "root", None) or getattr(conductor, "root", None) or "."
    # `for_role` / `for_role_wired` 都是模块级函数（`secretary.*`），不是 `Secretary` 的
    # 方法。写成 `Secretary.for_role(...)` 会在"两档都没接"这条回退路上抛
    # AttributeError，而那条路只有装配没接 `roster_sink` / `secretary` 时才走到 ——
    # 于是它一直没人发现，直到 `tests/test_tools_returns_declaration.py` 用一个裸
    # `Conductor` 探针调到这里。
    return _secretary_wired(str(current_caller_role() or S.CONDUCTOR_ROLE),
                            root=root, store=store)


# TOOLFACE-CLEAN（业主 2026-11-22：实现只留在代码注释里）
# 原文（旧 summary）：「判定与落盘都在秘书那一侧（Secretary.retire 那一步，不是工具名），本工具只做『父发起 → 秘书落实』这条链」。实现分工留在这里：模型面的那三段与本工具无关。
# 判据：`tests/test_tool_face_three_segments.py` 钉住这条 needle（'Secretary.retire'）
# 仍在注释里、且不在模型可见面上。
@tool(
    "conductor.retire_child",
    '给交完差、不会再用到的子代理销号（名字永久不复用）。前提：静默（在飞 / 待机都拒，target_not_silent）、板项已清、无程序在跑，否则整笔拒；整支由深到浅一起销',
    {"type": "object",
     "properties": {
         # 为什么这一格叫 `child_name` 而不是 `name`：`ToolRegistry.call(name, ...)` 的首个形参
         # 就叫 `name`，而 `agent_loop._do_tool` 把模型给的 args 摊成关键字传进去
         # ⇒ 形参叫 `name` 会撞成 `TypeError: call() got multiple values for argument 'name'`。
         # 那正是"模型写的名字对、工具本身没问题、却拿到工具层抛错"的形态（2026-10-26 实测）。
         # 所以正路是 `child_name`；`name` 只作为兼容别名收（按映射整体传入时才走得到），
         # 读数里用 `addressed_by` 记这一次是按哪一格指称的。
         "child_name": {"type": "string", "minLength": 1, "maxLength": 32,
                        "description": "子代理的名册名（如 `D1`；来自 {\"roster\": {\"of\": \"self\"}}）"},
         "reason": {"type": "string", "maxLength": 300,
                    "description": "为什么销它（一句话，逐字落进名册与销号名单）"},
         "task_id": {"type": "string", "minLength": 6, "maxLength": 8,
                     "description": "旧的兼容写法：子代理的绝对编号（新写的一律用 child_name）"},
     },
     "required": [],
     "additionalProperties": False},
    side_effect="write_local",
    roles=_PARENT_ROLES,
    returns=("{'checked','state','retired','task_id','name','parent_task_id','branch',"
             "'task_id_compat','addressed_by',"
             "'open_items','missing','reason','note','retired_path','roster_retired',"
             "'subtree','subtree_size','order','cascade','retired_count','unrostered',"
             "'kept','cascade_reading',"
             "'active_nodes','busy_task_ids','readings','children_unretired',"
             "'active_child_count','target_state','target_state_label','blocking',"
             "'refusal_code'}；"
             "open_items 是列表（没销成时才非空），每项给 task_id / kind / item_state / "
             "summary 四格 —— 那四条键名刻意不写进键集合：空列表时一个都观测不到，"
             "写进去会让『声明 ⊆ 实跑』在受控拒绝那一支假红；"
             "target_state 是目标此刻的三态（flying / standby / silent / unknown）—— "
             "空串只有一个意思：三态还没读到（早拒支：没有台账号 / 没给 store / 台账或名册对照表"
             "读不成 / 名册里没这个名字 / 不是你的子代理 / 没点名 / 子树或活跃读数没读成），"
             "**不是**「它是静默的」；target_state_label 是它的中文标签（空串同此一条），"
             "blocking 是逐条『为什么还不能销』（kind=working / waiting / unknown；"
             "target_state 是空串时它也是空表）；"
             "refusal_code 的充要条件：静默闸（三态读数）说话的每一档必带 target_not_silent —— "
             "在飞 / 待机 / 三态读不到 / 名下还有活跃子代理 / 子树里还有活跃节点（含写盘前逐节点复核）；"
             "其余每一档都不带、是空串：早拒支（三态还没读）、程序闸那一档（读到了三态，"
             "但拦它的是「这一支还有程序在跑」，不是「不静默」）与板项没清那一档（读到了三态，"
             "但拦它的是板项，不是「不静默」）；"
             "cascade 是按销号次序排的逐项读数（task_id / name / role / depth / state），"
             "order 是本次的销号次序（最深的在前），active_nodes 是拒绝时点名的活跃节点；"
             "kept 是「这一笔没有销成的节点」逐条 {id, name, depth, why}（拒绝时 = 整支，"
             "成功时只剩没有名字可销的 unrostered 那几个）—— why 逐条说实话：谁还在跑、"
             "谁在待机、谁名下的板项没清、谁不在名册里；"
             "cascade_reading = {count, ids, levels, kept} 是同一件事的汇总"
             "（count/ids/levels 是这一笔真销成了的那几个与它们的层深，目标自己为 0）"),
    scenario='子代理已交差且确实不再用；要它立刻停用停止/叫停',
    example='退役名册名 D1：回 state=retired 与销号次序；前提不满足则 refused 并点名缺什么',
    example_code='conductor.retire_child(child_name="D1", reason="已交差，不再用")',
)
def conductor_retire_child(_conductor: Any, store: Any, child_name: str = "",
                           task_id: str = "", reason: str = "",
                           name: str = "") -> ToolResult:
    """工具体：父发起、秘书落实（三分支的判定在 `Secretary.retire`，本层不另写一份）。

    ## 三态为什么都在 `ok(...)` 里（不是 `fail`）
    `state` 就是这次销号的结论，而三档都要「带同一套键」回去（`returns=` 声明的是 `data` 的键
    集合，同一张面的先例：`formal.record` 把受控拒绝放在 `refused` 格子里而不是 `data=None`）。
    `state=refused` / `unknown` 不是工具故障：模型下一步该做的是"等它跑完/别销它"或"重读一次"，
    那些判断需要 `missing` / `branch` 这几格，`fail` 会把它们全吞掉。

    ## 判定次序（先读得到，再判得了，最后才是"能不能销"）
    1. 我是谁（`current_task_id()`：父的台账号 = 名册的 owner）；
    2. 台账读得出来吗 ⇒ 读不出来一律 `unknown`（不许折成"它不在飞"）；
    3. 这一行是不是我的子代理（`parent_task_id` 必须是我；板项行不是代理）；
    4. 子树与销号次序（`Conductor.subtree_postorder`：从最深到最浅，先叶子后父）；
    5. 子树里有没有还在活跃的节点（`Conductor.active_in_subtree`，含"在等"的向上继承）
       —— 有就整笔拒绝并点名"谁卡在哪件任务上"；
    6. 三态读数（`Conductor.retire_state_of`）：板项闸先说话（最具体的那一条），
       然后才是静默闸 —— 在飞 / 待机 / 读不到三档各自拒绝；
       6' 程序读数（`Conductor.programs_in_subtree`，G2）：这一支名下还有在跑的程序 ⇒
       受控拒绝，拒信点名 program / pid / 已跑秒数并只指一条正路（先 `program.stop`，
       或等它自己结束）；读数没查成 ⇒ 同样拒（fail-closed）。它排在静默闸之前，因为
       三态读不出"一台程序还在跑"（无主的程序计时器在三态里没有位置）；
    7. 逐项核：未消的板项（每一项都要核）、`retire_ready` 的三分支、名册名、
       整支每个节点的三态（写盘之前，一次快照）；
    8. 全过 ⇒ 按第 4 步的次序从最深的开始逐项交给秘书（一次也不许反序）。

    ## 级联（业主 2026-10-26）
    「销号时需保证被销号子代理无活跃子代理，且自动帮它的子代理销号（从最深的开始销号）」。
    所以销的不是一个名字，是它名下那一支：叶子先退场、父后走，次序落进 `order` 与 `cascade`
    两格（`cascade` 逐项带 `task_id` / `name` / `role` / `depth` / `state` / `why`）。
    「不许销一半」是这一条的另一半：第 5、6、7 步任何一项不过 ⇒ 整笔不动、一个字节都不落盘。
    销一半的形态很具体：叶子销了、中间那一层因为还有别的活跃孙代被拒 ⇒ 名册上剩下一个
    名字，而它名下的孩子已经不能寻址（父再也叫不醒它们）。写那一步自己炸了（磁盘坏了）时
    已经没有"不动"这条路可走，那时只能如实报 `unknown` 并把"已经销掉的是哪几个"端出来 ——
    那不是半笔销号，那是一笔事故。

    ## 两个读数（子代理数 / 活跃子代理数）
    报告里贴 `child_count`（名册里未销号的名册项数）与 `active_child_count`（其中工作没做完
    还在做的，含靠等下级才活跃的），口径只有 `Secretary.child_counts` 一处；外加 `readings`
    那一格（判据读数：`subtree_size` / `active_count` / `busy_task_ids` / 销号前后的两份名册
    读数）。拒绝时那两个数是"为什么这一笔不许销"的证据；成功时它们是销完之后的名册读数。

    ## 销号 ≠ 停止
    `conductor.stop` / 叫停是"让它此刻停下来"，销号是"它交完了、名字永久不复用"。
    两件事混起来的代价：把还在飞的子代理当成"已经结束"（活干到一半、名字已被销掉）。
    所以子树里只要还有活跃节点这一档就拒绝，并把它的状态与最近报告端回去。

    ## 只有静默可销（业主 2026-10-26：「销号可以也只可针对静默子代理」）
    静默 = 只挂着兜底计时器（已收工、没别的事）。三档拒信各自点名它现在在哪一档、
    为什么不能销：在飞 ⇒ 它还在干活（销号等于把它手上的活扔掉）；待机 ⇒ 它挂着 N 条
    计时器（逐条给目的与到点时刻），它还会醒过来；未读到 ⇒ 读不到它是不是静默，
    一律不许销（fail-closed）。拒信用 `refusal_code=target_not_silent` 与
    `blocking`（kind = working / waiting / unknown）把这件事给机器读。

    ## 早拒支那两格怎么读（`target_state` 空串 / `refusal_code` 何时带）

    三态读数（判定次序第 6 步）之前的所有拒绝与「没查成」都还没读到 `target_state`
    ⇒ 它是空串、`target_state_label` 与 `blocking` 同为空表。空串只有一个意思：
    还没读 —— 它不是「它是静默的」，也不是「读不到」（读不到是 `state=unknown`
    且 `target_state=unknown`，那是读过了、读出了「不知道」）。

    `refusal_code` 的充要条件是「静默闸说话了」：目标不是静默的每一档（在飞 / 待机 /
    三态读不到 / 名下还有活跃子代理 / 子树里还有活跃节点，含写盘前逐节点复核）必带
    `target_not_silent`；其余每一档都是空串 —— 早拒支（三态还没读）与板项没清那一档
    （读到了三态，但拦它的是板项，不是「不静默」）都不带。

    ## 级联与静默的关系（业主同一批裁定的不变量）
    父代理还有活跃子 ⇒ 父非静默（有"等它的计时器"那条不变量）⇒ 父不许销 ⇒ 级联永远
    是"先子后父"，与既有的深→浅一致。这条不靠"遍历时对父特殊放行"实现：根那一项
    单独判静默，其余节点在写盘前用同一份三态读数逐项复核 —— 任何一个不静默的节点
    都让整笔一处不动。
    """
    c = _conductor()
    data: dict[str, Any] = {
        "checked": False, "state": "unknown", "retired": False,
        "task_id": str(task_id or ""), "name": str(name or child_name or ""),
        "parent_task_id": "",
        "branch": "", "open_items": [], "missing": [], "reason": "",
        "note": str(reason or ""), "retired_path": "", "roster_retired": False,
        "task_id_compat": False, "addressed_by": "",
        # 级联销号与两个读数的落点（业主 2026-10-26）。这些键在 `returns=` 里都声明了，
        # 所以每一条返回路径上都必须真的有它们 —— 声明 ⊆ 实跑是 `test_tools_returns_declaration`
        # 钉着的门（"声明了却没给"在本仓是红）。
        "subtree": [], "subtree_size": 0, "order": [], "cascade": [],
        "retired_count": 0, "unrostered": [], "active_nodes": [],
        "busy_task_ids": [], "readings": {},
        # 级联的机器读数（Q13）：`kept` 是"这一笔没销、还占着名册的那几个"，
        # `cascade_reading` 是同一件事的汇总（count / ids / levels / kept）。
        # 为什么另开两格而不是改 `cascade` 的形状：`cascade` 是逐项读数列表、
        # `tests/test_child_count_and_active_cascade_retire.py` 按列表逐项断言，
        # 改形状会打红一条已经 committed 的判据；而 `kept` 要回答的问题
        # （"谁因为什么没销"）与 `cascade`（"销了哪些、按什么次序"）不是同一件事。
        "kept": [],
        "cascade_reading": {"count": 0, "ids": [], "levels": [], "kept": []},
        "children_unretired": None, "active_child_count": None,
        # 销号前置的读数（业主 2026-10-26：「销号可以也只可针对静默子代理」）：
        # 目标此刻的三态、逐条 blocking、以及受控拒绝的机器码。这三格在 `returns=`
        # 里都声明了，所以每一条返回路径上都必须真的有它们。
        "target_state": "", "target_state_label": "", "blocking": [],
        "refusal_code": "",
    }

    # 这三格必须在 `_out` 定义之前就存在：`_out` 是唯一的盖章出口，它每一档都把
    # 级联读数盖上去（`kept` / `cascade_reading` 在 `returns=` 里声明了，任何一条
    # 返回路径少一格都是"声明了却没给"）。`written` 就是"这一笔真销成了的那几个"，
    # 逐项追加；拒绝路径上一个都不该有它。
    kept_why: dict[str, str] = {}
    kept_default = ""
    written: list[dict[str, Any]] = []
    #: 这一笔"算它已经不在册"的节点（本笔销成的 + 之前就已销号的）。`kept` 只在
    #: 这个集合之外取 —— "已销号"不是"没销"，把它算进 `kept` 会让父去处置一个
    #: 早就不在册的编号。
    settled_ids: set[str] = set()

    def _out(state: str, why: str, *, checked: bool = True,
             missing: list[str] | None = None, **extra: Any) -> ToolResult:
        """盖章并返回（`state` 只许 `RETIRE_CHILD_STATES` 里的取值）。"""
        assert state in RETIRE_CHILD_STATES, state
        data["state"] = state
        data["checked"] = bool(checked)
        data["reason"] = str(why or "")
        if missing:
            data["missing"] = list(missing) + list(data["missing"])
        # 级联读数：这一档销成了哪几个、没销成的是谁与为什么。放在 `data.update`
        # 之前盖，是为了让 `extra` 里同名的格子（如果有）说话。
        _seal_cascade(_kept(kept_why, kept_default), written)
        data.update(extra)
        return ok(data, **data)

    def _counts(sec: Any) -> dict[str, Any]:
        """父这一份名册的两个读数（子代理数 / 活跃子代理数）。

        读不成 ⇒ `checked=False` 且两个数都是 `None`（不折成 0：0 是"名册空了"这个
        很强的结论）。口径只有 `Secretary.child_counts` 一处 —— 这里再算一遍就是
        "同一读数两个主人"。
        """
        try:
            got = sec.child_counts(owner=mine)
        except Exception as exc:  # noqa: BLE001 —— 读侧自己炸了也是"没读成"
            return {"checked": False, "children_unretired": None, "active_child_count": None,
                    "reason": f"{type(exc).__name__}: {exc}"}
        if not isinstance(got, Mapping):
            return {"checked": False, "children_unretired": None, "active_child_count": None,
                    "reason": "名册读数不是对象"}
        return got

    #: 逐节点的名册名（建 `plans` 时填；`kept` 的措辞与点名都从这里取）
    names_of: dict[str, str] = {}

    def _kept(why_of: Mapping[str, str] | None = None,
              default: str = "") -> list[dict[str, Any]]:
        """这一笔没有销成的节点：逐条 `{"id","name","depth","why"}`（业主 Q13）。

        口径只有一条：`order` 里每一个这一笔没有销成的节点。级联是"整笔不销或整支
        销完"（第 5/6/7 步任何一项不过就一处不动），所以拒绝时它等于整支；成功时
        它只剩没名字可销的那几个（`unrostered`）。`why` 逐条说实话 —— 谁还在跑、
        谁在待机、谁名下的板项没清、谁不在名册里 —— 而不是一句"被拒绝了"。

        为什么单独开这一格：`cascade` 说的是"销了哪些、按什么次序"，
        `kept` 说的是"没销的那些为什么没销"。父下一步要处置的正是后者，
        而它此前只散在 `reason` 那句人话与 `missing` 那张字符串表里（机器读不出来）。
        """
        got = dict(why_of or {})
        depths = dict(data["readings"].get("depth_of") or {})
        # 已经销成的那些不在 `kept` 里：`kept` 的口径是"这一笔没销的"，
        # 而不是"这一支一共有哪些"。拒绝路径上 `written` 是空的 ⇒ 它等于整支；
        # 成功路径上它只剩 `unrostered` 那几个（没有名字可销的）。
        return [{"id": node, "name": names_of.get(node, ""),
                 "depth": int(depths.get(node) or 0),
                 "why": str(got.get(node) or default)}
                for node in (data["order"] or []) if node not in settled_ids]

    def _seal_cascade(kept: list[dict[str, Any]],
                      written: list[dict[str, Any]]) -> None:
        """把这一笔的级联读数盖上（每一档返回路径都要有这两格）。"""
        data["kept"] = [dict(x) for x in kept]
        data["cascade_reading"] = {
            "count": len(written),
            "ids": [str(w.get("task_id") or "") for w in written],
            "levels": [int(w.get("depth") or 0) for w in written],
            "kept": [dict(x) for x in kept],
        }

    mine = str(current_task_id() or "")
    if not mine:
        return _out("unknown", "这一趟没有台账号 ⇒ 不知道这份名册属于谁（不猜一个父号）",
                    checked=False, missing=["没有台账号"])
    data["parent_task_id"] = mine
    if store is None:
        return _out("unknown", "装配时没给 store ⇒ 读不到台账（没查成，不是'它不在飞'）",
                    checked=False, missing=["store"])
    try:
        rows = list(store.rows("tasks"))
    except Exception as exc:  # noqa: BLE001 —— 读不成不许折成"没有这一行"
        return _out("unknown", f"tasks 台账读不成（{type(exc).__name__}: {exc}）⇒ 本次没查成",
                    checked=False, missing=["tasks 台账"])
    # 台账按编号、按父各建一次索引：后面要按 `task_id` 找行、按父列子行（板项闸、
    # 三态读数的 kid_names、级联逐项核各扫一遍）—— 每次都对整张 `tasks` 做 `next(...)`
    # 是 O(n²)。`setdefault` 保住「同号取第一行」与「按原行序」这两个原有语义。
    rows_by_id: dict[str, Mapping[str, Any]] = {}
    children_by_parent: dict[str, list[Mapping[str, Any]]] = {}
    for r in rows:
        rid = str(r.get("task_id") or "")
        if rid:
            rows_by_id.setdefault(rid, r)
        children_by_parent.setdefault(str(r.get("parent_task_id") or ""), []).append(r)
    # 指称只有一条正路：名册名（`child_name`）。`task_id` 是旧的兼容写法 —— 它只收绝对编号，
    # 按对照表换算成名册名，并在读数里标 `task_id_compat=true`（谁还在用旧写法，读得出）。
    # `name` 是兼容别名：只在"按映射整体传入"的调用里走得到（模型的 JSON args 会被
    # `agent_loop._do_tool` 摊成关键字 ⇒ 与 `ToolRegistry.call` 的首个形参撞名），
    # 所以它不进 schema，只在读数 `addressed_by` 里留痕。
    sec = _roster_secretary(c, store)
    want = str(child_name or name or "").strip()
    tid = str(task_id or "").strip()
    data["addressed_by"] = ("child_name" if str(child_name or "").strip()
                            else "name" if str(name or "").strip()
                            else "task_id" if tid else "")
    if want:
        try:
            index, bad = sec.roster_index(mine)
        except Exception as exc:  # noqa: BLE001
            return _out("unknown",
                        f"名册对照表读不成（{type(exc).__name__}: {exc}）⇒ 名字换不成编号",
                        checked=False, missing=["名册对照表"])
        if bad:
            return _out("unknown",
                        (f"名册对照表有 {len(bad)} 行读不出来 ⇒ 名字换不成编号"
                         "（没查成，不是『名册里没有它』）"),
                        checked=False, missing=["名册对照表"])
        hit_name = next((r for r in index if str(r.get("name") or "") == want), None)
        if hit_name is None:
            return _out("refused", f"名册里没有 {want} 这个名字（查过了、确实没有）",
                        missing=[f"{want} 不在名册里"])
        # ---- 名字 → 号：走秘书那一格（与 `Secretary.retire` 同一个解析）----------
        #
        # 2026-11-17 真机 `projects/lp-ball-3` 缺陷 ③ 的根：这里改前取的是
        # `index` 折叠项里的 `task_id`（每个名字只留最新那条 bind），于是
        # `child_name="D1"` 解析到复用那一趟 `t-000110`，而按 `task_id="t-000008"`
        # 走另一条路（`name_of` 在折叠视图里查不到它）⇒ 两个入口给出两种答案。
        # 现在两处都读 `Secretary.resolve_roster_item`（名册项自己那个号），
        # 判据：`tests/test_retire_by_name_and_by_task_id_agree.py` 的 a。
        try:
            tid, why_name = sec.resolve_roster_item(owner=mine, name=want)
        except Exception as exc:  # noqa: BLE001 —— 读侧自己炸了也是"没查成"
            return _out("unknown",
                        f"{want} 的名字换编号时读不成（{type(exc).__name__}: {exc}）",
                        checked=False, missing=["名册名对应的编号"])
        if not tid:
            return _out("unknown",
                        f"{want} 在名册上、但换不出它的号（{why_name or '没查成'}）",
                        checked=False, missing=["名册名对应的编号"])
        data["task_id"] = tid
    elif tid:
        data["task_id_compat"] = True
    else:
        return _out("refused",
                    "销号要点名：给 child_name（名册名，如 D1）；task_id 只是旧的兼容写法",
                    missing=["没有给 child_name"])
    row = rows_by_id.get(tid)
    if row is None:
        return _out("refused", f"台账里没有 {tid} 这一行（这是查过了、确实没有）",
                    missing=[f"{tid} 不在 tasks 里"])
    if str(row.get("kind") or ""):
        return _out("refused", f"{tid} 是一条板项（kind={row.get('kind')}），不是代理 ⇒ 销号没有对象",
                    missing=[f"{tid} 是板项不是代理"])
    if str(row.get("parent_task_id") or "") != mine:
        return _out("refused",
                    (f"{tid} 不是你的子代理（它的父是 {row.get('parent_task_id') or '（顶层）'}）"
                     "⇒ 只有它的父能发起销号"),
                    missing=[f"{tid} 的父不是你"])
    data["branch"] = ""
    before = _counts(sec)
    data["readings"] = {"child_counts_before": before}
    data["children_unretired"] = before.get("children_unretired")
    data["active_child_count"] = before.get("active_child_count")
    # ---- 子树与次序（从最深到最浅 = 先叶子后父）。级联销号按这个次序落盘。
    try:
        sub = c.subtree_postorder(tid)
    except Exception as exc:  # noqa: BLE001
        return _out("unknown", f"子树读不成（{type(exc).__name__}: {exc}）⇒ 销号次序判不了",
                    checked=False, missing=["subtree"])
    if not sub.get("checked"):
        return _out("unknown", f"子树读不成（{sub.get('reason')}）⇒ 销号次序判不了",
                    checked=False, missing=["subtree"])
    order = [str(x) for x in (sub.get("order") or [])]
    parent_of = dict(sub.get("parent_of") or {})
    depth_of = dict(sub.get("depth_of") or {})
    data["order"] = order
    data["subtree"] = order
    data["subtree_size"] = len(order)
    # `kept` 的逐条读数要用层深（0 = 目标自己），只读一次、存在读数里
    data["readings"]["depth_of"] = dict(depth_of)
    kept_default = "这一笔没销它（整笔受控拒绝 ⇒ 一处都没动）"
    # 逐节点的名册名：要早于静默闸与活跃闸攒出来 —— 那两道闸的拒信也要点名，
    # 而它们的 `kept` 里要是只有编号、没有名字，父就没法照着去处置。
    for node in order:
        if node == tid:
            continue
        try:
            nm, _why_nm = sec.name_of(owner=str(parent_of.get(node) or ""), task_id=node)
        except Exception:  # noqa: BLE001 —— 名字读不到只影响措辞，不影响判定
            nm = ""
        if nm:
            names_of[node] = nm
    # ---- 活跃读数（含"在等"的向上继承）：子树里只要还有一个活跃节点就整笔拒绝
    try:
        act = c.active_in_subtree(tid)
    except Exception as exc:  # noqa: BLE001
        return _out("unknown", f"活跃读数没读成（{type(exc).__name__}: {exc}）⇒ 不敢销",
                    checked=False, missing=["活跃读数"])
    if not act.get("checked"):
        return _out("unknown", f"活跃读数没读成（{act.get('reason')}）⇒ 不敢销",
                    checked=False, missing=["活跃读数"])
    active_count = int(act.get("active_count") or 0)
    data["active_nodes"] = list(act.get("rows") or [])
    data["busy_task_ids"] = list(act.get("busy_root_ids") or [])
    data["readings"].update({"subtree_size": len(order), "active_count": active_count,
                             "busy_task_ids": list(act.get("busy_root_ids") or []),
                             "labels": dict(before.get("labels") or {})})
    try:
        ready = c.retire_ready(mine)
    except Exception as exc:  # noqa: BLE001
        return _out("unknown", f"就绪读数没读成（{type(exc).__name__}: {exc}）",
                    checked=False, missing=["retire_ready"])
    if not ready.get("checked"):
        return _out("unknown", f"就绪读数没读成（{ready.get('reason')}）",
                    checked=False, missing=["retire_ready"])
    hit = next((r for r in ready.get("ready") or [] if str(r.get("task_id") or "") == tid), None)
    if hit is None:
        return _out("refused",
                    (f"{tid} 不在可销清单里（已经销过号，或它不在你名下）⇒ 不重复销"),
                    missing=[f"{tid} 不在可销清单里"])
    branch = str(hit.get("branch") or "")
    if active_count > 0 and branch != "active":
        # 继承口径的补丁：`retire_ready` 只看直接子，看不见孙代 —— 一个自己已经收口、
        # 但孙辈还在跑的节点，在它眼里是"可以销"的。业主的规则是"不得有活跃的下级"，
        # 所以这一档按"名下还有活跃子代理"报，不按"可以销"报。
        branch = "waiting_with_children"
    data["branch"] = branch
    # ---- 三态读数（销号前置的唯一读数）：业主 2026-10-26「销号可以也只可针对静默子代理」。
    # 先读它，理由是板项闸与静默闸都要带同一份读数回去（读数在拒信里），而板项闸排在
    # 前面说话 —— 板项清单是父下一步真正要处置的那件事，缺了它这条拒信只是"不许"。
    kid_names: dict[str, str] = {}
    for r in children_by_parent.get(tid, ()):
        if str(r.get("kind") or ""):
            continue
        kid = str(r.get("task_id") or "")
        try:
            kid_name, _why_kid = sec.name_of(owner=tid, task_id=kid)
        except Exception:  # noqa: BLE001 —— 名字读不到只影响措辞，不影响这一格的三态
            kid_name = ""
        if kid_name:
            kid_names[kid] = kid_name
    try:
        probe = c.retire_state_of(tid, names=kid_names)
    except Exception as exc:  # noqa: BLE001 —— 读侧自己炸了也是"没读成"
        return _out("unknown",
                    f"三态读数没读成（{type(exc).__name__}: {exc}）⇒ "
                    "读不到它是不是静默，不许销（fail-closed）",
                    checked=False, missing=["三态读数"])
    data["target_state"] = str(probe.get("state") or "")
    data["target_state_label"] = str(probe.get("state_label") or "")
    data["blocking"] = list(probe.get("blocking") or [])
    data["readings"]["target_state"] = data["target_state"]
    # ---- 板项闸（既有闸，排在最具体的那一档）：queued / seen 都算没清
    #
    # 判据只有一处：`Conductor.open_items_of`（父台账号 + 收件实例两格地址，K9）。
    # 改前这一格按 `children_by_parent` 的快照按父取，于是"地址写在这个实例上、父为空"
    # 的项在销号闸里读不到 —— 还有一条义务开着也能销号。
    try:
        open_rows = [dict(r) for r in c.open_items_of(tid)
                     if str(r.get("kind") or "")
                     and str(r.get("item_state") or "") != "done"]
    except Exception:  # noqa: BLE001 —— 读不成按"还有项"挡（fail-closed）
        open_rows = []
        data["blocking"] = list(data.get("blocking") or []) + [
            {"code": "board_unreadable", "why": "板项读不成 ⇒ 判不了它名下还有没有未消的项"}]
    items_open = int(((hit.get("reading") or {}).get("items_open")) or 0)
    if items_open > 0 or open_rows:
        listed = [{"task_id": str(r.get("task_id") or ""), "kind": str(r.get("kind") or ""),
                   "item_state": str(r.get("item_state") or ""),
                   "summary": str(r.get("detail") or "")[:80]} for r in open_rows[:8]]
        return _out("refused",
                    (f"{tid} 名下还有 {max(items_open, len(open_rows))} 条未消的板项 ⇒ "
                     "task_board 没清，不许直接销号。逐条按它的 item_state 走：block 那一档先由"
                     "主控 `conductor.wake_blocked` 唤醒（翻回 queued —— ack 对 block 行必被"
                     "状态机拒，父也不能代收件人 ack）；queued / seen 那一档等收件人自己 "
                     "`conductor.ack`，唤醒不会替它清板项；不再需要做的项由你或 M 撤销"
                     "（`conductor.void_items`）。等它名下一条未消的项都不剩再来销 —— 否则不许销号"
                     "（没读的东西不许跟着名字一起销掉）"),
                    missing=[f"{r['task_id']}（{r['kind']}/{r['item_state']}）" for r in listed],
                    open_items=listed)
    # ---- 程序闸（G2，业主 2026-10-26 第 ① 条：「注销前检测的能力」）
    #
    # 读的是整支（含目标自己）的程序进程；判据与 `Secretary.retire` 同一份
    # （`Conductor.programs_in_subtree`），措辞同一个出处（`conductor.programs_refusal`）。
    #
    # "还在跑"这一档排在板项闸之后、静默闸之前：板项闸是最具体的那一条（父下一步要
    # 逐条 ack）；而静默闸读不出"一台程序还在跑" —— 无主的程序计时器（`task_id` 空）
    # 在三态里没有位置，"账上说收口了、进程还在"那一档连计时器都不是。先在程序这一格
    # 说话，父拿到的就是"杀哪个 pid"，而不是"它挂在一条读不到到点时刻的计时器上"
    # （改前实测就是这个措辞）。
    #
    # "读不成"那一档排在所有闸之后（见下面那个兜底出口）：时钟坏了时静默闸与这一闸都
    # 读不成，而"读不到它是不是静默"是更根本的那一句 —— 既有口径由静默闸先说，
    # 这一闸只保证静默闸放行之后仍然不销（fail-closed）。
    try:
        progs = c.programs_in_subtree(tid)
    except Exception as exc:  # noqa: BLE001 —— 读侧自己炸了也是"没读成"
        progs = {"checked": False, "running": [], "running_count": 0,
                 "unowned": [], "unowned_count": 0, "orphan_count": 0,
                 "orphans": {"no_timer": [], "finished_but_alive": []},
                 "reason": f"{type(exc).__name__}: {exc}"}
    if progs.get("checked") and int(progs.get("running_count") or 0) > 0:
        pref = programs_refusal(progs, lead=f"{data['name'] or tid}（{tid}）")
        kept_why[tid] = pref["why"]
        kept_default = ("随整支一起不销：这一支里还有程序在跑"
                        "（整笔受控拒绝，一处都没动）")
        return _out("refused", pref["why"], missing=list(pref["missing"]),
                    refusal_code=pref["code"],
                    target_state=str(probe.get("state") or ""),
                    target_state_label=str(probe.get("state_label") or ""),
                    blocking=list(pref["blocking"]))
    # ---- 静默闸（本批新增）：只有静默可销。三档各有各的下一步，所以拒信必须分开说。
    if not probe.get("silent"):
        # "真正在跑的在下级的下级"那一小档交给子树活跃闸去说：那份拒信逐个点名整支的
        # 活跃节点，比这里只说"它在待机"更有用。放行到那里不等于允许销号 —— 它照样拒。
        deferred = bool(probe.get("deferred")) and active_count > 0
        if not deferred:
            ref = retire_refusal(probe, tid=tid, name=data["name"], names=kid_names)
            unreadable = (str(probe.get("state") or "") == AGENT_STATE_UNKNOWN
                          or not probe.get("checked"))
            # `kept` 逐条说实话：目标自己那一行说它为什么不是静默的，其余说
            # "随整支一起不销"（级联不许绕过任何一个非静默节点）。
            kept_why[tid] = ref["why"]
            kept_default = ("随整支一起不销：它自己不是静默的（整笔受控拒绝，"
                            "一处都没动）")
            return _out("unknown" if unreadable else "refused",
                        ref["why"], checked=not unreadable,
                        missing=list(ref["missing"]),
                        refusal_code=ref["code"], target_state=ref["state"],
                        target_state_label=ref["state_label"],
                        blocking=list(ref["blocking"]))
    if active_count > 0:
        # 点名：谁还活跃、把它撑成活跃的那些"真在跑"的任务是哪几件。
        named: list[str] = []
        for a in data["active_nodes"]:
            detail = []
            for b in a.get("busy") or []:
                tail = f"/{b['action']}" if str(b.get("action") or "") else ""
                detail.append(f"{b.get('task_id')}（{b.get('role') or '?'}/"
                              f"{b.get('status') or '?'}{tail}）")
            one = (f"{a.get('role') or '?'}（{a.get('task_id')}）还在活跃：卡在 "
                   + ("、".join(detail) or "（读不到它在跑哪一件）"))
            if a.get("note"):
                one += f"；{a['note']}"
            named.append(one)
        # `kept` 的逐条理由与上面那份点名一一对应（同一个遍历、同一句实话）：
        # 活跃的那些说"它还在跑、卡在哪一件"，其余的节点说"随整支一起不销"。
        kept_why.update({str(a.get("task_id") or ""): one
                         for a, one in zip(data["active_nodes"], named)})
        kept_default = ("随整支一起不销：这一支里还有活跃节点（整笔受控拒绝，"
                        "一处都没动 —— 先等那些节点交差再来销）")
        if branch == "active":
            return _out("refused",
                        (f"{tid} 还在飞（status={row.get('status') or 'unknown'}）⇒ 等它交差再销；"
                         "销号 ≠ 停止：要它此刻停下来用停止/叫停，不是销号"),
                        missing=[f"{tid} 还在跑"],
                        refusal_code=RETIRE_REFUSAL_TARGET_NOT_SILENT,
                        target_state=str(probe.get("state") or ""),
                        target_state_label=str(probe.get("state_label") or ""),
                        blocking=list(probe.get("blocking") or []))
        return _out("refused",
                    (f"{tid} 这一支里还有 {active_count} 个节点在活跃"
                     f"（子代理数={data['children_unretired']}，"
                     f"活跃子代理数={data['active_child_count']}）⇒ 整笔不销、一处都不动："
                     "先等那些节点交差再销。点名：" + "；".join(named)),
                    missing=named,
                    refusal_code=RETIRE_REFUSAL_TARGET_NOT_SILENT,
                    target_state=str(probe.get("state") or ""),
                    target_state_label=str(probe.get("state_label") or ""),
                    blocking=list(probe.get("blocking") or []))
    if branch == "waiting_with_children":
        # 读到这一步说明 `retire_ready` 与活跃读数不一致（前者说名下还有活跃子代理、
        # 后者说一个都读不到活跃）。两边都是"查过了"的结论 ⇒ 按保守的那一侧拒绝。
        kept_why[tid] = f"{tid} 名下还有活跃子代理 ⇒ 它还在干活"
        kept_default = "随整支一起不销：它的父名下还有活跃子代理（整笔受控拒绝）"
        return _out("refused",
                    (f"{tid} 名下还有活跃子代理 ⇒ 它还在干活；先处置那些子代理再销它"),
                    missing=[f"{tid} 名下还有活跃子代理"],
                    refusal_code=RETIRE_REFUSAL_TARGET_NOT_SILENT,
                    target_state=str(probe.get("state") or ""),
                    target_state_label=str(probe.get("state_label") or ""),
                    blocking=list(probe.get("blocking") or []))
    try:
        name, why = sec.name_of(owner=mine, task_id=tid)
    except Exception as exc:  # noqa: BLE001
        return _out("unknown", f"名册对照表读不成（{type(exc).__name__}: {exc}）",
                    checked=False, missing=["名册对照表"])
    if not name:
        # ---- 没有名册名（2026-10-29 第二版，按业主口径改）。
        # 业主 2026-10-29 逐字：「单独销号工具也是要确认下属所有子代理均销号后才允许
        # 销号。为方便起见，只提供连锁销号工具，单独销号只作为连锁销号工具的具体实现」。
        # 所以这里不许提前 return：目标自己没有名字，只是"它那一项换成认边落痕"，
        # 它名下的子代照旧要先销（次序由 `order` 保证：从最深到最浅）。
        # 提前返回会把整支的子代留在册 —— 那是"销一半"，比不销更坏。
        if "读不出" in str(why) or "读不成" in str(why):
            return _out("unknown", f"{tid} 的名册名没读到（{why}）⇒ 不猜", checked=False,
                        missing=["名册名"])
        data["name"] = ""
        data["unrostered_target"] = str(why or "")
    data["name"] = name
    names_of[tid] = name
    # ---- 子树逐项核（先读后写）：任何一项不过 ⇒ 整笔不动，一个字节都不落盘
    ready_by_parent: dict[str, dict[str, Any]] = {}

    def _ready_of(pid: str) -> dict[str, Any]:
        """某父那一层的可销清单：`{"checked", "branch_of", "reason"}`（每个父只问一次）。"""
        if pid in ready_by_parent:
            return ready_by_parent[pid]
        got_ready: dict[str, Any]
        try:
            got_ready = c.retire_ready(pid)
        except Exception as exc:  # noqa: BLE001
            got_ready = {"checked": False, "reason": f"{type(exc).__name__}: {exc}"}
        found = ({str(r.get("task_id") or ""): str(r.get("branch") or "")
                  for r in (got_ready.get("ready") or [])}
                 if got_ready.get("checked") else {})
        ready_by_parent[pid] = {"checked": bool(got_ready.get("checked")),
                                "branch_of": found,
                                "reason": str(got_ready.get("reason") or "")}
        return ready_by_parent[pid]

    plans: list[dict[str, Any]] = []
    blocked: list[str] = []
    #: 这一笔里已经排过的名册名。一个名字 = 一个名册项（身份），它可以绑多个号
    #: （复用是合法的一等功能）—— 所以"同一项的两个号"只许排一次，第二个记 `already`。
    #: 不这么做的话：第一笔把名字销掉、第二笔拿到"已经销号过"⇒ 整笔报 refused，
    #: 而那一刻树上其实已经干净了（2026-11-17 缺陷 ③ 的同族形态）。
    planned_names: set[str] = set()
    for node in order:
        pid = str(parent_of.get(node) or "")
        plan: dict[str, Any] = {
            "task_id": node, "parent": pid, "depth": int(depth_of.get(node) or 0),
            "role": str((rows_by_id.get(node) or {}).get("role") or ""),
            "name": "", "branch": "", "state": "ready", "why": "",
        }
        plans.append(plan)
        layer = _ready_of(pid)
        if not layer["checked"]:
            return _out("unknown",
                        (f"{pid or '（顶层）'} 那一层的就绪读数没读成"
                         f"（{layer['reason']}）⇒ 级联销号判不了"),
                        checked=False, missing=[f"{pid} 的 retire_ready"])
        if node == tid:
            plan["branch"] = branch
            plan["name"] = name
            if not name:
                # 目标自己没有名册名：它那一项换成认边落痕（子代已按 order 先销完）。
                plan["state"] = "unrostered"
                plan["why"] = ("它自己没有名册名 ⇒ 只认边收口（子代按从深到浅先销）")
            else:
                planned_names.add(name)
            continue
        if node not in layer["branch_of"]:
            # 已经销过号的（或不在这个父名下）不在可销清单里 ⇒ 跳过，不算失败。
            plan["state"] = "already"
            plan["why"] = "不在它父那一层的可销清单里（已经销过号）"
            settled_ids.add(node)
            continue
        plan["branch"] = str(layer["branch_of"].get(node) or "")
        kid_open = [r for r in children_by_parent.get(node, ())
                    if str(r.get("kind") or "")
                    and str(r.get("item_state") or "") != "done"]
        if kid_open:
            blocked.append(f"{node} 名下还有 {len(kid_open)} 条未消的板项"
                           f"（{[str(r.get('task_id') or '') for r in kid_open[:8]]}）"
                           "—— block 那一档先由主控 `conductor.wake_blocked` 唤醒"
                           "（ack 对 block 行必被状态机拒），其余等收件人自己 "
                           "`conductor.ack` 收口")
            plan["state"] = "blocked"
            plan["why"] = blocked[-1]
            continue
        try:
            kid_name, why_kid = sec.name_of(owner=pid, task_id=node)
        except Exception as exc:  # noqa: BLE001
            return _out("unknown", f"名册对照表读不成（{type(exc).__name__}: {exc}）",
                        checked=False, missing=["名册对照表"])
        if not kid_name:
            plan["state"] = "unrostered"
            plan["why"] = f"名册里没有它（{why_kid}）⇒ 它不是名册项，没有名字可销"
            data["unrostered"].append({"task_id": node, "parent": pid,
                                       "why": plan["why"]})
            continue
        if kid_name in planned_names:
            # 同一个名册项的另一个号（复用那一趟）：这一笔已经按那一项销过了。
            plan["state"] = "already"
            plan["why"] = (f"{kid_name} 这一项在本笔里已经按它的另一个号销过了"
                           "（一个名字只有一个名册项，不重复销）")
            settled_ids.add(node)
            continue
        planned_names.add(kid_name)
        plan["name"] = kid_name
    # 逐节点的名册名收集完（`_kept` 的点名用；`already` / `unrostered` 那几档没有名字，
    # 它们的 `why` 已经在 `plan["why"]` 里说清）
    names_of.update({str(p["task_id"]): str(p["name"]) for p in plans if p.get("name")})
    kept_why.update({str(p["task_id"]): str(p["why"]) for p in plans if p.get("why")})
    if blocked:
        return _out("refused",
                    (f"{tid} 这一支里还有 {len(blocked)} 项不让销 ⇒ 整笔不销、一处都不动："
                     + "；".join(blocked)),
                    missing=blocked)
    # ---- 静默闸（整支逐项，写盘之前）：级联里每一个会被销的节点都必须是静默的。
    #
    # 根那一项已经在上面判过；这里复核其余"这一笔真的会写下去"的节点（`state == ready`
    # 的那些），理由是"级联不许用遍历时特殊放行绕过一个不静默的节点"（业主：
    # 「销号可以也只可针对静默子代理」，这一句对叶子同样成立）。已经销过号的节点
    # （`already`）不在这里判：它们不在这一笔的写入面里，而"已销号"在三态里是另一档
    # （`agent_states` 这里不传 retired 对照，读成待机也只会让一笔本来就不写它的
    # 级联被误拒）。
    # 计时器的"待机"会沿"在等"向上继承，所以根静默通常已经蕴含全支静默 —— 这一趟是
    # 保险，代价是一次 `activity_snapshot`（整支只读一次，不逐节点重读）。
    ready_kids = [p for p in plans
                  if str(p.get("task_id") or "") != tid and p.get("state") == "ready"]
    if ready_kids:
        try:
            snap = c.activity_snapshot()
        except Exception as exc:  # noqa: BLE001 —— 读侧自己炸了也是"没读成"
            return _out("unknown",
                        f"整支的三态读数没读成（{type(exc).__name__}: {exc}）⇒ 不敢销",
                        checked=False, missing=["三态读数"])
        if not snap.get("checked"):
            return _out("unknown", f"整支的三态读数没读成（{snap.get('reason')}）⇒ 不敢销",
                        checked=False, missing=["三态读数"])
        cells = dict(snap.get("by_task") or {})
        for plan in ready_kids:
            node = str(plan.get("task_id") or "")
            cell = cells.get(node)
            if cell is None:
                return _out("unknown",
                            f"三态读数里没有 {node} 这一行 ⇒ 不敢销（读不到它是不是静默）",
                            checked=False, missing=[f"{node} 的三态"])
            if str(cell.get("state") or "") == AGENT_STATE_SILENT:
                continue
            ref = retire_refusal(cell, tid=node, name=str(plan.get("name") or ""))
            kept_why[node] = ref["why"]
            kept_default = ("随整支一起不销：级联里每个节点都必须是静默的"
                            "（整笔受控拒绝，一处都没动）")
            return _out("refused",
                        (f"级联里 {ref['why']} ⇒ 整笔不销、一处都不动"
                         "（级联永远是先子后父，且每个节点都必须是静默的）"),
                        missing=list(ref["missing"]), refusal_code=ref["code"],
                        target_state=ref["state"],
                        target_state_label=ref["state_label"],
                        blocking=list(ref["blocking"]))
    # ---- 程序闸的兜底出口（三态那一档）：走到这里说明板项 / 三态 / 活跃 / 整支静默
    # 都放行了，而"这一支还有没有程序在跑"没查成 ⇒ 仍然不销。排在这里的理由写在上面
    # 那一段（时钟坏了时由静默闸先说，这一闸保证静默闸放行之后也不许把"没查成"读成
    # "没有在跑的程序"）。它是最后一个读侧出口：后面紧接着就是写盘。
    if not progs.get("checked"):
        return _out("unknown",
                    (f"这一支的程序读数没查成（{progs.get('reason') or '没查成'}）⇒ "
                     "读不到它名下还有没有程序在跑，不许销（fail-closed）；"
                     "这一格不是『一个都没有』"),
                    checked=False, missing=["程序读数"])
    # ---- 撤兜底计时器（业主 2026-10-29 第 7 条）：每个要被销的节点各撤一条。
    #
    # 为什么在写盘循环之前、且按节点逐个撤：销号之后那个号永久不复用，而兜底表
    # 一旦留下，就等于"已销号却还能被叫醒"—— 那是不可逆的鬼读数。
    # unrostered 那一档也要撤：它虽然没有名字可销，但边被认掉之后同样不该再被唤醒。
    killed_lifelines: list[dict[str, Any]] = []
    from .. import clock as CLK  # 局部 import：本模块顶层的同名导入在另一个函数作用域里
    clock_root = str(getattr(getattr(c, "store", None), "root", "") or "")
    for plan in plans:
        if str(plan.get("state") or "") not in ("ready", "unrostered"):
            continue
        try:
            one = CLK.kill_lifeline(clock_root, task_id=str(plan.get("task_id") or ""),
                                    reason="级联销号：" + str(plan.get("name") or "无名字"))
        except Exception as exc:  # noqa: BLE001 —— 撤不成要如实报，不许带走整笔
            one = {"checked": False, "reason": f"{type(exc).__name__}: {exc}"}
        killed_lifelines.append({"task_id": str(plan.get("task_id") or ""),
                                 "checked": bool(one.get("checked")),
                                 "reason": str(one.get("reason") or "")})
        if not one.get("checked"):
            return _out("refused",
                        (f"{plan.get('task_id')}（{plan.get('name') or '无名字'}）的兜底计时器"
                         f"没撤成（{one.get('reason') or '没查成'}）⇒ 整笔不销，重试即可"
                         "（反方向会是『已销号却还会被叫醒』，不可逆）"),
                        checked=True, missing=["兜底计时器"], lifeline=killed_lifelines)
    # ---- 从最深的开始逐项交给秘书（次序 = `order`，一次也不许反序）
    for plan in plans:
        if plan["state"] == "unrostered":
            # 2026-10-28（业主：「任何一位父代理做销号时实际上都是要用连锁销号，单个销号
            # 会留下野孩子」）：名册里没有它 ⇒ 没有名字可销，但边可以认。不认这条边，
            # 它就永远是 `retire_integrity` 里的"还在册"，而它既没有名字、也没有第二个父
            # 能销它 ⇒ 整棵树永远收不了工（真机 `paper-rewrite-78c`：50 个代理行里 42 个
            # 未登记名册，M 于是 3 次 `final_refused`）。
            # `note_edge_release` 自己会核三条（子存在 / 父对 / 子不在跑），所以还在跑的
            # 那一档照旧不认边（fail-closed），只在读数里说清为什么。
            try:
                mark, problem = c.note_edge_release(plan["parent"],
                                                   child_task_id=plan["task_id"])
            except Exception as exc:  # noqa: BLE001 —— 抛了不许把整笔带走
                mark, problem = "", f"{type(exc).__name__}: {exc}"
            plan["edge_released"] = bool(mark)
            plan["why"] = (f"{plan.get('why') or ''}"
                           f"；边已认：{mark or problem or '（没写）'}").strip("；")
            if not mark:
                # 认边没成 ⇒ 整笔不许算成功（否则"销了"是假的）
                data["cascade"].append(dict(plan))
                data["unrostered"].append({"task_id": plan["task_id"],
                                           "parent": plan["parent"],
                                           "why": f"认边没成：{problem or '没写下'}"})
                continue
            if str(plan["task_id"]) == tid:
                # 目标自己那一项：把"认边收口"抬到顶层读数（读的人不用翻 cascade）
                data["edge_released"] = True
                data["branch"] = "unrostered"
            data["cascade"].append(dict(plan))
            continue
        if plan["state"] != "ready":
            data["cascade"].append(dict(plan))
            continue
        sub_reason = str(reason or "")
        if plan["task_id"] != tid:
            lead = f"{data['name'] or tid}（{tid}）"
            sub_reason = ((sub_reason + "；") if sub_reason else "") + \
                f"级联销号：随 {lead} 一起退场"
        sub_reason = sub_reason[:300]
        try:
            got = sec.retire(owner=plan["parent"], name=plan["name"],
                             by_task_id=plan["task_id"], reason=sub_reason)
        except Exception as exc:  # noqa: BLE001 —— 抛了不代表没写：这一档只能记 unknown
            data["cascade"].append(dict(plan, state="unknown",
                                        why=f"秘书销号时抛了（{type(exc).__name__}: {exc}）"))
            data["retired_count"] = len(written)
            data["readings"]["written"] = [w["task_id"] for w in written]
            return _out("unknown",
                        (f"级联销号在第 {len(written) + 1} 项（{plan['name']}）上抛了 ⇒ "
                         f"已经销掉的是 {[w['name'] for w in written]}，剩下没动；"
                         "这不是'全销'也不是'没动'，重读一次再决定"),
                        checked=False, missing=[f"{plan['name']} 落没落盘不知道"])
        if not isinstance(got, Mapping):
            data["cascade"].append(dict(plan, state="unknown", why="秘书的销号读数不是对象"))
            data["retired_count"] = len(written)
            data["readings"]["written"] = [w["task_id"] for w in written]
            return _out("unknown",
                        (f"级联销号在第 {len(written) + 1} 项（{plan['name']}）上没拿到可判读数 ⇒ "
                         f"已经销掉的是 {[w['name'] for w in written]}，剩下没动"),
                        checked=False, missing=["secretary.retire 读数"])
        action = str(got.get("action") or "")
        why_list = [str(x) for x in (got.get("why") or [])]
        why = "；".join(why_list)
        if action != "retired":
            data["cascade"].append(dict(plan, state="refused", why=why))
            data["retired_count"] = len(written)
            data["readings"]["written"] = [w["task_id"] for w in written]
            # 三态在这里再分一次：秘书给出 `reported` / `refused` 是"查过了、现在不许销"
            # （它是确定结论 ⇒ `refused`）；其余（空 action / 没给可判读数）才是"落没落盘不知道"
            # ⇒ `unknown`。把这两档折成一个会让父把"它还在跑、等它"读成"重读一次"。
            if action in ("reported", "refused"):
                return _out("refused",
                            (f"级联销号在第 {len(written) + 1} 项（{plan['name']}）上被秘书拒了"
                             f"（action={action}：{why}）⇒ 已经销掉的是 "
                             f"{[w['name'] for w in written]}，剩下没动；"
                             "先处置那一项再来销"),
                            missing=[f"{plan['name']} action={action}"])
            return _out("unknown",
                        (f"级联销号在第 {len(written) + 1} 项（{plan['name']}）上没落成"
                         f"（action={action or '（空）'}：{why}）⇒ 已经销掉的是 "
                         f"{[w['name'] for w in written]}，剩下没动 —— 这不是'全销'，"
                         "重读一次再决定"),
                        checked=False,
                        missing=[f"{plan['name']} action={action or '（空）'}"])
        written.append(dict(plan))
        settled_ids.add(str(plan["task_id"]))
        data["cascade"].append(dict(plan, state="retired", why=why))
        data["retired_count"] = len(written)
    after = _counts(sec)
    data["readings"]["child_counts_after"] = after
    data["readings"]["written"] = [w["task_id"] for w in written]
    data["children_unretired"] = after.get("children_unretired")
    data["active_child_count"] = after.get("active_child_count")
    from ..secretary import retired_path

    roster_retired = False
    try:
        folded, _bad = sec.roster_rows(mine)
        roster_retired = any(str(r.get("name") or "") == name and bool(r.get("retired"))
                             for r in folded)
    except Exception:  # noqa: BLE001 —— 复核读不成不改结论（落盘已经成功）
        roster_retired = False
    msg = why or f"{name}（{tid}）已销号"
    if len(written) > 1:
        msg += (f"；级联销号 {len(written)} 项（从最深到最浅）："
                + "、".join(f"{w['name']}（{w['task_id']}）" for w in written))
    if data["unrostered"]:
        msg += (f"；另有 {len(data['unrostered'])} 行不是名册项"
                "（它们没有名字可销，已在 unrostered 里点名）")
    return _out("retired", msg, retired=True, roster_retired=roster_retired,
                retired_path=str(retired_path(Path(str(sec.root)), mine)))


# ---------------------------------------------------------------- 消项（收件人自己确认）

#: `conductor.ack` 的几档结论（`state` 那一格），与 `Conductor.ack_items` 同一套取值。
#:
#: 为什么不是"成功/失败"两档：`partial`（一条成、一条不是你的）与 `refused`（一条都没成）
#: 在下一步该做的事上完全不同 —— 前者要继续处理剩下的，后者要先弄清为什么一条都不成。
ACK_STATES: tuple[str, ...] = ("acked", "partial", "refused", "nothing", "unknown")


# TOOLFACE-CLEAN（业主 2026-11-22：实现只留在代码注释里）
# 原文（旧 summary）两段，逐字留在这里：
#   · 板面四个读数里「patrol 的 child_open_count / tree().items」—— 各读数的内部来源属实现；
#   · 六格留痕 `by`/`owner`/`reason`/`from`/`to`/`at` 落行 `inputs` 与事件 note（`traces` 逐条同一套）；
#     撤销后该行 `expects` 清空、原值进 `expects_was`；提醒不落新行（2026-11-09 D13），收件人从 `revoked_recent` 读到。
# 判据：`tests/test_tool_face_three_segments.py` 钉住这条 needle（'tree().items'）
# 仍在注释里、且不在模型可见面上。
# TOOLFACE-CLEAN（业主 2026-11-22：实现只留在代码注释里）
# 旧 summary 的实现细节，逐字搬到这里（模型面只留能力与用法）：
# 旧 summary 的实现：六格留痕 `by`/`owner`/`reason`/`from`/`to`/`at` 落行 `inputs` 与事件 note（`traces` 逐条同一套）；
# 撤销后该行 `expects` 清空、原值进 `expects_was`；提醒不落新行（2026-11-09 D13），收件人从 `revoked_recent` 读到。
@tool(
    "conductor.void_items",
    '把不再需要做的板项撤销（标为已过期）。收件人的直接父代理或 M 有权撤，越权 ⇒ not_authorized 一格不改；撤销后板面读数各少一、不另落提醒',
    {"type": "object",
     "properties": {
         "item_ids": {"type": "array",
                      "items": {"type": "string", "minLength": 4, "maxLength": 12},
                      "minItems": 1, "maxItems": 50,
                      "description": "要作废的板项编号（tasks 里的 task_id，可一次给多条）"},
         "why": {"type": "string", "minLength": 4, "maxLength": 300,
                 "description": "为什么作废（必填：逐字写进那一条行的 inputs，事后要能复核）"},
     },
     "required": ["item_ids", "why"],
     "additionalProperties": False},
    side_effect="write_local",
    roles=_PARENT_ROLES,
    returns=("{'checked','ok','state','voided','refused','count','requested','by_task_id','why','reason'}; refused[] 每项是 {id, why} 或 {id, code, why}（元素键不计入顶层）; state 取 voided/refused/nothing/unknown 之一"),
    scenario='那条活确定不用做了、要把它从板上撤掉时用它；叫不醒的项另有唤醒',
    example='撤两条不再做的项：回 state=voided 与 count；越权报 not_authorized',
    example_code='conductor.void_items(item_ids=["t-NNNNNN", "t-NNNNNN"], why="需求取消")',
)
def conductor_void_items(_conductor: Any, item_ids: list, why: str) -> ToolResult:
    """作废"永远不会再被收件人处理"的板项（`item_close="expired"`）。

    读写：只写 `tasks` 表里那几行的 `item_state` / `item_close` / `inputs` 三格；
    一行都不新建、不删；每一条都过 `schema.Task.validate`。

    实现：台账号从 `current_task_id()` 取（没有就拒，不猜一个父）→ 交给
    `Conductor.void_items`（唯一实现：它自己再核"只许 expects=ack"与"收件人叫不醒"，
    两条都在那一处判，工具层不另立一份口径 —— 注意"叫不醒"比"静默"严：静默但一条
    消息就能叫醒的那一档会被拒，那是 2026-10-29 唤醒落地之后收窄的口径）。

    ## 2026-11-06 业主裁定 ①：工具这一路走的是 `revoke=True`

    裁定原文逐字：「给父代理可以更改子代理板项状态的能力，可将不再需要做的任务标为
    撤销，特别地 M 可通过审计工具更改任意代理的板项状态。」所以工具层显式传
    `revoke=True`：有权限的改的人（收件人的直接父代理 / 主控 M）可以撤"不再需要做"的项，
    不再要求证明收件人叫不醒；没有权限的人仍受控拒绝（`not_authorized`）。
    留痕六格（`by` / `owner` / `reason` / `from` / `to` / `at`）由 `Conductor.void_items`
    写进行 `inputs` 与事件 note，并在 `reason` 里原样回一段读数 —— 不许默默改。

    旧口径（deaf 才许作废）仍在 `Conductor.void_items(revoke=False)` 那一档，
    但工具面不再调它：agent 能触及的那一路只有"有权限的撤销"。

    ## 2026-11-28（ode-cdc 现场）：`revoke=True` 不再能绕过"要交付的活不许作废"

    真机现场：14:20:35 一笔作废掉 20 项，其中 6 条是 `expects=work` 的"必须重送"义务。
    根因是旧的"要交付的活不许作废"写在 `Conductor._void_item_gate` 的
    `if not revoke:` 分支里，而本工具恒传 `revoke=True` ⇒ 那道保护对工具面是空的。

    修法不是"本工具不再恒传 `revoke=True`"（那一档的正当性是权限，见上面 2026-11-06
    裁定），而是把 `expects="work"` 的三档闸搬到 `revoke` 之外：现在无论哪一档，
    `expects=work` 的行都必须过"三档之一 + 对应证据"（业主裁定：
    数学错误 / 过分困难 / 不再需要），缺格 ⇒ `work_void_needs_evidence` 受控拒。
    证据写在 `why` 里（`[数学错误] defect=<引用> :: <错在哪>` 等三种写法），
    本工具的参数面不新增一格：那是冻结面（`tests/golden/*`），重冻要人审。
    判据：`tests/test_void_policy_three_tiers.py`（a–f，含反真空）。

    block 板项的出路仍是主控的 `conductor.wake_blocked`（撤销撤的是「不再需要做」的项，
    不是唤醒）：唤醒解除的是「叫不醒」，不是「挡住销号」。

    三态：`checked=False` 表示没查成（没有台账号 / 读数不是对象 / 调用抛了），
    不许读成"没有要作废的"。
    """
    ids = [str(x) for x in (item_ids or ())]
    data: dict[str, Any] = {
        "checked": False, "ok": False, "state": "unknown",
        "voided": [], "refused": [], "count": 0, "requested": len(ids),
        "by_task_id": "", "why": str(why or ""), "reason": "",
    }
    mine = str(current_task_id() or "")
    data["by_task_id"] = mine
    if not mine:
        data["reason"] = ("这一趟没有台账号 ⇒ 不知道这次作废该记在谁头上；"
                          "作废是一次有对象的写，不猜一个父")
        return ok(data, **data)
    if not data["why"].strip():
        data.update(checked=True, state="refused",
                    reason="why 必填：作废没有理由就不可复核（写进 inputs 的是这一句）")
        return ok(data, **data)
    if not ids:
        data.update(checked=True, state="nothing", ok=True,
                    reason="没给任何项 ⇒ 一个字节都不写")
        return ok(data, **data)
    try:
        # 2026-10-28：`_conductor` 绑的是工厂（`register` 里 `_bound['_conductor'] =
        # _conductor`），其余每一件 `conductor.*` 都写 `_conductor().xxx`，只有这一行漏了
        # 那对括号 ⇒ 在一个函数对象上取属性，永远抛
        # `AttributeError: 'function' object has no attribute 'void_items'`。
        # 后果不是"这件工具不好用"：它是唯一设计来解「销号闸 ↔ 收工闸」互锁的出口，
        # 它一炸，那一趟只能以 `final_refused` 收尾（真机 2026-10-28 实测）。
        got = _conductor().void_items(ids, by_task_id=mine, why=str(why),
                                      revoke=True)
    except Exception as exc:  # noqa: BLE001 —— 抛了不代表没写，只能如实说不知道
        data["reason"] = f"作废时抛了（{type(exc).__name__}: {exc}）⇒ 落没落盘不知道"
        return ok(data, **data)
    if not isinstance(got, Mapping):
        data["reason"] = "作废的读数不是对象 ⇒ 没查成"
        return ok(data, **data)
    voided = [str(x) for x in (got.get("voided") or ())]
    refused = [dict(r) for r in (got.get("refused") or ()) if isinstance(r, Mapping)]
    traces = [dict(t) for t in (got.get("traces") or ()) if isinstance(t, Mapping)]
    notified = [dict(t) for t in (got.get("notified") or ()) if isinstance(t, Mapping)]
    notification_problems = [str(x) for x in (got.get("notification_problems") or ())]
    data.update(checked=bool(got.get("checked")), voided=voided, refused=refused,
                count=len(voided),
                state=("voided" if voided else ("refused" if refused else "nothing")),
                ok=bool(voided), reason=str(got.get("reason") or ""))
    # 六格留痕（by / owner / reason / from / to / at）放 `meta` 而不进 `data`：`returns=`
    # 声明的是 data 的键集，而工具面是冻结快照（`tests/golden/`，FC-27）；没得到人重冻
    # 之前，多一个 data 键会让 `test_no_tool_returns_a_top_level_key_it_does_not_declare`
    # 当场红。`meta` 整格都渲染进模型看到的结果 ⇒ 读数一个字都不少。乙件的 `notified`
    # （撤销提醒逐条）与 `notification_problems` 同一条理由走 `meta`。撤销不再落通知行
    # ⇒ 这一档没有 `notice_id`（恒空 = 暗示"曾经有过一条通知行"），`carrier` 写明提醒从
    # 哪儿读得到（`revoked_recent@<收件人>`）。
    return ok(data, **data, traces=traces, notified=notified,
              notification_problems=notification_problems)


# TOOLFACE-CLEAN（业主 2026-11-22：实现只留在代码注释里）
# 原文（旧 summary）：「逐条从 seen 或 queued 推到 done，落 by_task_id 与步号，并 append-only 记一条事件」
# —— 这是板项状态机与事件账的内部落法（`Conductor.ack_items`）；模型面只留「消项 + close 与 expects 必须配对」。
# 另：block → done 在状态机里是倒退，会被拒 `state_error`，所以 block 项要先唤醒才 ack 得动。
# 判据：`tests/test_tool_face_three_segments.py` 钉住这条 needle（'append-only'）
# 仍在注释里、且不在模型可见面上。
# TOOLFACE-CLEAN（业主 2026-11-22：实现只留在代码注释里）
# 旧 summary 的实现细节，逐字搬到这里（模型面只留能力与用法）：
# 旧 summary 的实现：逐条从 seen 或 queued 推到 done，落 `by_task_id` 与步号，并 append-only 记一条事件
# （`Conductor.ack_items`）；block → done 在状态机里是倒退，会被拒 `state_error`，所以 block 项要先唤醒。
@tool(
    "conductor.ack",
    '把名下已读、已办的板项确认掉（消项），留审计痕迹。只许 ack 自己的项；close 与 expects 必须配对：要回执用 acked，work 项用 completed；block 项要先唤醒',
    {"type": "object",
     "properties": {
         "item_ids": {"type": "array",
                      "items": {"type": "string", "minLength": 4, "maxLength": 12},
                      "minItems": 1, "maxItems": 50,
                      "description": "要确认的板项编号（`tasks` 里的 task_id，可一次给多条）"},
         "note": {"type": "string", "maxLength": 300,
                  "description": "一句为什么（逐字落进那一条事件，可空）"},
         "close": {"type": "string", "enum": ["acked", "completed"],
                   "description": ("收口方式：acked（知道了，expects=ack 的项）/ "
                                   "completed（做完了，expects=work 的项，如 "
                                   "`conductor.post_task` 落的那一条）。缺省 acked")},
     },
     "required": ["item_ids"],
     "additionalProperties": False},
    side_effect="write_local",
    # 所有角色 + 主控：板项按 `parent_task_id` 投给任何一行，所以「会收到板项的」是全部角色
    # （含只读角色 C/H/V —— 它们同样收交接通报、指导与停止通知）。它写的只有
    # `tasks` 的 `item_state`/`item_close` 与一条事件，属簿记 ⇒ 登记在 `UNIVERSAL_TOOLS`
    # 里由那条判据放行，而不是走只读例外表（那是"谁能用"的另一种说法）。
    roles=tuple(S.ROLES) + (S.CONDUCTOR_ROLE,),
    returns=("{'checked','ok','state','acked','already_done','refused','unknown',"
             "'missing','not_yours','refusal_codes','results','count','requested',"
             "'by_task_id','note','close','reason'}；state 是 acked / partial / refused / "
             "nothing / unknown 之一；acked 是落成的编号，refused 每项给 "
             "item_id / code / reason（code 是 not_yours / no_such_item / "
             "not_board_item / ack_unbacked / bad_close / state_error 之一），results 逐条给 "
             "item_id / ok / code / state_before / state_after / step / seen_backfilled"),
    scenario='读完信息型项、或办完 work 项后收口；销号前必须先清板',
    example='确认办完 t-NNNNNN：回 state=acked；别人的项报 not_yours',
    example_code='conductor.ack(item_ids=["t-NNNNNN"], close="completed", note="已改完")',
)
def conductor_ack(_conductor: Any, item_ids: list, note: str = "",
                  close: str = "acked") -> ToolResult:
    """工具体：收件人自己把名下板项推到 done（判定与写盘都在 `Conductor.ack_items`）。

    ## 为什么"我是谁"不在工具形状里
    收件人 = 这一趟的台账号（`current_task_id()`，生产里由 `AgentLoop._do_tool` 用
    `calling_as` 挂上）。把它做成一个参数等于让模型自己声明"这些项归我"——
    那正是本工具唯一要挡住的那件事（替别人 ack）。

    ## 三态都在 `ok(...)` 里（与同族的 `conductor.retire_child` 同一形状）
    `state` 就是这次消项的结论，而 `acked` / `refused` / `results` 是模型下一步要看的东西；
    `fail` 会把 `data` 整个丢掉（`ToolResult` 的错误那一档 `data=None`），
    于是"哪一条没成、为什么"就没了 —— 而它正是受控拒绝里唯一有用的那一格。

    ## block 行：先唤醒才 ack 得动
    `block → done` 在状态机里是倒退，会被拒 `state_error`（父替收件人 ack 还会撞
    `not_yours`）。block 项的出路是主控的 `conductor.wake_blocked`（把它翻回 queued），
    本工具对 block 行必被状态机拒 —— 这一句是模型面 summary 那句"block 项要先唤醒"
    的实现面真身。
    """
    ids = [str(x) for x in (item_ids or ())]
    data: dict[str, Any] = {
        "checked": False, "ok": False, "state": "unknown",
        "acked": [], "already_done": [], "refused": [], "unknown": [],
        "missing": [], "not_yours": [], "refusal_codes": [], "results": [],
        "count": 0, "requested": len(ids), "by_task_id": "", "note": str(note or ""),
        "close": str(close or "acked"), "reason": "",
    }
    if data["close"] not in S.ITEM_CLOSES:
        data.update(checked=True, state="refused",
                    refusal_codes=["bad_close"],
                    reason=f"收口方式必须是 {S.ITEM_CLOSES} 之一，收到 {close!r}")
        return ok(data, **data)
    mine = str(current_task_id() or "")
    data["by_task_id"] = mine
    if not mine:
        data["reason"] = ("这一趟没有台账号 ⇒ 不知道这些项归谁（不猜一个收件人）；"
                          "ack 只认收件人是自己的项，所以一行都不写")
        return ok(data, **data)
    if not ids:
        data.update(checked=True, state="nothing", ok=True,
                    reason="没给任何项 ⇒ 一个字节都不写（空调用不是一次消项）")
        return ok(data, **data)
    cond = _conductor()
    try:
        got = cond.ack_items(ids, by_task_id=mine, note=note, close=data["close"])
    except Exception as exc:  # noqa: BLE001 —— 抛了不代表没写：这一档只能如实说不知道
        data["reason"] = f"ack 时抛了（{type(exc).__name__}: {exc}）⇒ 落没落盘不知道"
        return ok(data, **data)
    if not isinstance(got, Mapping):
        data["reason"] = "ack 的读数不是对象 ⇒ 没查成"
        return ok(data, **data)
    for key in data:
        if key in got:
            data[key] = got[key]
    state = str(data.get("state") or "unknown")
    data["state"] = state if state in ACK_STATES else "unknown"
    if not str(data.get("reason") or ""):
        n = int(data.get("count") or 0)
        data["reason"] = (f"确认了 {n} 条" if data["state"] == "acked"
                          else f"{n} 条成、{len(data.get('refused') or [])} 条没成"
                          if data["state"] == "partial"
                          else "一条都没确认（逐条理由见 refused）")
    return ok(data, **data)


# TOOLFACE-CLEAN（业主 2026-11-22：实现只留在代码注释里）
# 原文（旧 summary）：「然后只经 wake_on_lifeline 叫醒 owner（那条路带『已销号 / 在飞』双闸）」。
# 叫醒走哪条内部通道属实现；模型要知道的是「叫醒之后板项仍要收件人自己收口」。
# 旧 summary 的其余实现细节也留在这里：真写时两根轴一起翻（status→running、item_state→queued），
# `inputs` 追一条 `wake:<谁>@<iso>|<为什么>`；三档判定在 `Conductor.wake_blocked`，工具层只做 approve 归一与回执整形。
# 判据：`tests/test_tool_face_three_segments.py` 钉住这条 needle（'wake_on_lifeline'）
# 仍在注释里、且不在模型可见面上。
# TOOLFACE-CLEAN（业主 2026-11-22：实现只留在代码注释里）
# 旧 summary 的实现细节，逐字搬到这里（模型面只留能力与用法）：
# 旧 summary 的实现：真写时两根轴一起翻（status→running、item_state→queued）并在 `inputs` 追一条
# `wake:<谁>@<iso>|<为什么>`，然后只经 `wake_on_lifeline` 叫醒 owner（那条路带「已销号 / 在飞」双闸）；
# 三档判定在 `Conductor.wake_blocked`，工具层只做 approve 归一与回执整形。
@tool(
    "conductor.wake_blocked",
    '逐条审批唤醒被优雅停止停住的板项：默认只看不写，approve=yes 且 dry_run=false 才真写。唤醒只是放回可处理，收口仍要收件人 ack 或撤销',
    {"type": "object",
     "properties": {
         "ids": {"type": "array",
                 "items": {"type": "string", "minLength": 4, "maxLength": 12},
                 "maxItems": 50,
                 "description": ("只审这几条板项（`tasks` 里的 task_id）；不给 = 板上全部 "
                                 "`item_state=block` 的行")},
         "approve": {"type": "string", "maxLength": 8,
                     "description": ("批准令牌：只有 \"yes\" 才算批准（大小写不敏感）。"
                                     "空 = 没批准 ⇒ 不审也不动")},
         "dry_run": {"type": "boolean",
                     "description": "true（缺省）= 只看不写；false = 批准之后真的直写并叫醒"},
     },
     "required": [],
     "additionalProperties": False},
    side_effect="write_local",
    # 只有主控：唤醒是"要不要让一件停掉的活接着花钱"的判定，那是主控的活；子代理
    # 手里没有「叫醒别人」的正当理由（它自己的父叫它，走的是消息/委托那条被动路）。
    roles=("M",),
    returns=("{'checked','state','items','count','requested','approve_present','dry_run',"
             "'reason'}；state 是 woken / refused / nothing / unknown 之一（它说的是「这一笔"
             "有没有叫醒」，不是「板上还有没有 block 行」）；items[] 每项是 "
             "{item_id,task_id,owner,verdict,started,refusal_code,why,mark} 同形同集"
             "（verdict 取 resume / review / skip；mark 是写进 inputs 的那条 wake: 落痕，"
             "没写就是空串）"),
    scenario='停过一轮之后，要把当时被停住的活放回去时用它',
    example='先看哪些可唤醒：回 items 逐条 resume / review / skip 与理由码',
    example_code='conductor.wake_blocked(ids=["t-NNNNNN"], approve="yes", dry_run=True)',
)
def conductor_wake_blocked(_conductor: Any, ids: list | None = None,
                           approve: str = "", dry_run: bool = True) -> ToolResult:
    """工具体：逐条审批唤醒被停住的活（判定与写盘都在 `Conductor.wake_blocked`）。

    ## 为什么这一层几乎不做事
    "读哪几行 / 审成哪三档 / 写哪几格 / 叫不叫"全部已有唯一实现（`Conductor.wake_blocked`），
    工具层只做两件事：把 `approve` 归一成"有没有批准"这一格读数（`approve_present`），
    以及把回执按 `returns=` 声明的键集端出去。工具层再判一遍三档就是第二份口径 ——
    而两份口径漂移的形态是"工具说可唤醒、能力层说不行"，模型会照着工具那一份写下游逻辑。

    ## 三态都在 `ok(...)` 里（与同族的 `conductor.void_items` / `conductor.ack` 同一形状）
    `state=unknown` / `checked=False` 不是工具故障：下一步该做的是"重读一次"，而
    `fail` 会把 `data` 整个丢掉（`ToolResult` 的错误那一档 `data=None`），于是逐条清单、
    理由码与"谁批的"那一格全没了 —— 那正是受控拒绝里唯一有用的东西。
    """
    asked = [str(x) for x in (ids or ())]
    data: dict[str, Any] = {
        "checked": False, "state": "unknown", "items": [], "count": 0,
        "requested": len(asked),
        "approve_present": str(approve or "").strip().lower() == "yes",
        "dry_run": bool(dry_run), "reason": "",
    }
    try:
        got = _conductor().wake_blocked(asked or None, approve=str(approve or ""),
                                        dry_run=bool(dry_run))
    except Exception as exc:  # noqa: BLE001 —— 抛了不代表没写：这一档只能如实说不知道
        data["reason"] = (f"逐条审批唤醒时抛了（{type(exc).__name__}: {exc}）"
                          "⇒ 落没落盘不知道（不是「板上没有 block 行」）")
        return ok(data, **data)
    if not isinstance(got, Mapping):
        data["reason"] = "唤醒的读数不是对象 ⇒ 没查成（不是「没有 block 行」）"
        return ok(data, **data)
    state = str(got.get("state") or "unknown")
    data.update(
        checked=bool(got.get("checked")),
        state=state if state in ("woken", "refused", "nothing", "unknown") else "unknown",
        items=[dict(i) for i in (got.get("items") or ()) if isinstance(i, Mapping)],
        count=int(got.get("count") or 0),
        requested=int(got.get("requested") or len(asked)),
        reason=str(got.get("reason") or ""),
    )
    return ok(data, **data)


POST_TASK_STATES: tuple[str, ...] = ("posted", "existing", "refused", "unknown")


# TOOLFACE-CLEAN（业主 2026-11-22：实现只留在代码注释里）
# 旧 summary 的实现细节，逐字搬到这里（模型面只留能力与用法）：
# 旧 summary 的形状：`kind="delegation"` + `expects="work"`（`schema.ITEM_KINDS` 没有 work 档，
# 「要办的一件活」在词表里就是 delegation）；收口必须 `item_close="completed"`（`schema.Task.validate` 交叉校验）。
@tool(
    "conductor.post_task",
    '给自己落一条『要办的活』板项（收件人只能是自己）；收到的做事要求就此可追踪。办完用 ack（close=completed）收口；让别人办走 summon',
    {"type": "object",
     "properties": {
         "summary": {"type": "string", "minLength": 1, "maxLength": 200,
                     "description": "要办什么（一句话；会渲染给未来的你自己）"},
         "detail": {"type": "string", "maxLength": 400,
                    "description": "补充：怎么算办完（可空）"},
         "key": {"type": "string", "minLength": 1, "maxLength": 64,
                 "description": ("幂等键：同一件事重复落项时给同一个 key ⇒ 不再开第二条"
                                 "（可空）")},
     },
     "required": ["summary"],
     "additionalProperties": False},
    side_effect="write_local",
    # 所有角色 + 主控：每个会收到消息的代理都可能读到"要求做事"的那一条。
    # 写的只有 `tasks` 的一行板项（簿记表），与 `conductor.ack` 同一类 ⇒ 登记在
    # `tools/__init__.py` 的 `UNIVERSAL_TOOLS` 里，由那条判据发给十一个角色
    # （含只读角色 C/H/V：它们同样会收到"要求做事"的消息，而"给自己落一条活"是
    # 那条口径下唯一合法的落项手；通用写口 `table.create(table="tasks")` 已被
    # `_tasks_write_refusal` 堵住）。2026-10-26 之前这一格是"声明十一个、发出七个"
    # 且注释声称由 `UNIVERSAL_TOOLS` 放行，而那张表里并没有它 —— 双向量见
    # `tests/test_universal_tools_are_for_everyone.py::test_f_*`。
    roles=tuple(S.ROLES) + (S.CONDUCTOR_ROLE,),
    returns=("{'checked','ok','state','item_id','task_id','role','depth','kind','expects',"
             "'called_by','input_key','existing','summary','reason'}；"
             "state 是 posted / existing / refused / unknown 之一；existing 非空 = "
             "这个 key 已经落过项，item_id 是那一条（没有新开）"),
    scenario='消息要求做事、而这事该由你自己办时用它；要让别人办别用',
    example='把「改完三节」记成待办：回 item_id / state=posted；同 key 不重开',
    example_code='conductor.post_task(summary="改完三节", detail="第 2/3/4 节按审稿意见改", key="rev-3")',
)
def conductor_post_task(_conductor: Any, summary: str, detail: str = "",
                        key: str = "") -> ToolResult:
    """工具体：给自己开一条 work 板项（判定在 `Conductor.open_item`，这里只做三件事）。

    ## 为什么"给谁"不是参数
    收件人只能是调用者自己（`current_task_id()`，生产里由 `AgentLoop._do_tool` 的
    `calling_as` 挂上）。把它做成参数等于让模型去替别人落项 —— 而"别人办一件事"的
    正路是 `conductor.summon`（那条路会建行、发号、挂名册）。同族的
    `table.create(table="tasks")` 那条野路已由 `tools/table_tools.py` 的
    `_tasks_write_refusal` 堵住（只许给自己、不许伪造收口 / 已读）。

    ## 形状为什么是 `kind="delegation"` + `expects="work"`
    `schema.ITEM_KINDS` 没有 "work" 这一档（`delegation` / `message` / `report` /
    `notice`），而"要办的一件活"在词表里就是 `delegation`；`expects="work"` 才是
    "什么算做完"的那一格（`ITEM_EXPECTS` 的另一档是 `ack` = 只要一个回执）。
    收口因此必须用 `item_close="completed"`（`schema.Task.validate` 的交叉校验），
    工具面走 `conductor.ack` 的 `close="completed"`。

    ## 三态
    没有 conductor / 没有台账号 / 台账里没有我这一行 ⇒ `refused`（一个字节都不写，
    并说清缺什么）；开项抛异常 ⇒ `unknown`（落没落盘不知道，不折成"没落"）；
    同一个 key 已经落过 ⇒ `existing`（不新开，并把那一条的编号端出来）。
    """
    data: dict[str, Any] = {
        "checked": False, "ok": False, "state": "unknown", "item_id": "",
        "task_id": "", "role": "", "depth": 0, "kind": "delegation",
        "expects": "work", "called_by": "", "input_key": "", "existing": "",
        "summary": str(summary or ""), "reason": "",
    }
    body = str(summary or "").strip()
    if not body:
        data.update(checked=True, state="refused",
                    reason="summary 是空的 ⇒ 不知道要办什么，一个字节都不写")
        return ok(data, **data)
    cond = _conductor()
    mine = str(current_task_id() or "")
    data["task_id"] = mine
    if cond is None or not callable(getattr(cond, "open_item", None)):
        data.update(checked=True, state="refused",
                    reason="这一趟没有 conductor 句柄 ⇒ 打不开板项（不是『已经记下了』）")
        return ok(data, **data)
    data["called_by"] = str(current_caller_role() or "")
    if not mine:
        data.update(checked=True, state="refused",
                    reason=("这一趟没有台账号 ⇒ 不知道这条活该挂在谁名下"
                            "（板项的收件人 = 调用者自己，不猜一个号）"))
        return ok(data, **data)
    try:
        row = cond._task(mine) or {}
    except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"
        data.update(checked=True, state="unknown",
                    reason=f"台账读不成（{type(exc).__name__}: {exc}）⇒ 不知道我的角色与深度")
        return ok(data, **data)
    if not row:
        data.update(checked=True, state="refused",
                    reason=f"台账里没有 {mine} 这一行 ⇒ 没有收件人，这一条活落不下去")
        return ok(data, **data)
    role = str(row.get("role") or "") or data["called_by"]
    data["role"] = role
    data["depth"] = int(row.get("depth") or 1) + 1
    data["input_key"] = f"post-task@{mine}" + (f":{str(key).strip()}" if str(key or "").strip()
                                               else "")
    # 幂等：同一个 key 已经落过项 ⇒ 不新开（重复落项会让"还剩几件没办"这个读数失真）
    if str(key or "").strip():
        try:
            prior = [r for r in cond._board_rows()
                     if str(r.get("input_key") or "") == data["input_key"]
                     and str(r.get("parent_task_id") or "") == mine]
        except Exception:  # noqa: BLE001 —— 读不成就不做幂等判断（宁可多一条，不假装已存在）
            prior = []
        alive = [r for r in prior if str(r.get("item_state") or "") != "done"]
        if alive:
            data.update(checked=True, ok=True, state="existing",
                        item_id=str(alive[0].get("task_id") or ""),
                        existing=str(alive[0].get("task_id") or ""),
                        reason=(f"{key!r} 已经落过一条没消的项（{alive[0].get('task_id')}）"
                                "⇒ 没有再开第二条"))
            return ok(data, **data)
    try:
        item_id = cond.open_item(
            kind="delegation", role=role, expects="work", action="post_task",
            summary=body, called_by=data["called_by"], parent_task_id=mine,
            depth=data["depth"], input_key=data["input_key"])
    except Exception as exc:  # noqa: BLE001 —— 落没落盘不知道，不折成"没落"
        data.update(checked=True, state="unknown",
                    reason=f"开项时抛了（{type(exc).__name__}: {exc}）⇒ 落没落盘不知道")
        return ok(data, **data)
    text = str(detail or "").strip()
    if text:
        try:
            cond.set_item_detail(item_id, text[:400])
        except Exception as exc:  # noqa: BLE001 —— 说明没写进去不影响这一条项存在
            data["reason"] = (f"项开成了（{item_id}），但补充说明没写进去"
                              f"（{type(exc).__name__}: {exc}）")
    data.update(checked=True, ok=True, state="posted", item_id=str(item_id),
                reason=(data.get("reason")
                        or f"已落一条 work 项 {item_id}（expects=work）：办完用 "
                           "`conductor.ack`（close=\"completed\"）收口"))
    return ok(data, **data)


_TOOL_FUNCTIONS: tuple[tuple[Callable[..., Any], tuple[str, ...]], ...] = (
    (conductor_summon, ('_conductor',)),
    (conductor_summon_many, ('_conductor',)),
    (conductor_ledger, ('_conductor',)),
    (conductor_stop, ('_conductor',)),
    (conductor_resume_brief, ('_conductor',)),
    (conductor_cancel, ('_conductor',)),
    (conductor_ensure_project, ('store',)),
    (conductor_state, ('_conductor',)),
    (conductor_role_spec, ('store',)),
    (conductor_acceptance, ('store',)),
    # `session` 是装配期注入的会话身份（§63 修法 B）：`conductor.closing` 靠它
    # 读这一趟自己的会话文件，而不是回落到"今天那个文件"（那是一次实测假绿）。
    (conductor_closing, ('store', 'session')),
    # `draft/39` §4 的入口②：M 用 `conductor.status_report` 回答"现在什么情况"
    # （只读、零模型调用、不停任何循环）；用户侧入口①是 `agentflow status-report`。
    (conductor_status_report, ('_conductor',)),
    # 工作项板（业主 2026-10-08 裁 A1=甲、T16）：M 的编排面看"还挂着什么"。
    # A–H 的那一半在 `manuscript_tools`（`manuscripts.items` / `manuscripts.ack`）——
    # M 不进 `manuscripts.*` 的面是既有判据钉着的（`test_m_tool_surface_is_orchestration_only`）。
    (conductor_board, ('_conductor',)),
    # 2026-11-16：`conductor.broadcast` 整件退场（业主逐字「广播工具现在已经被精细的
    # 父对子监控替代，目前几乎已无用，全面退场」）。`Conductor.broadcast` 这个内部方法
    # 保留（它是工具那一层下面的管道，退场的是工具面），但不再有任何工具接它。
    # 上行（业主 2026-10-19「父子天然双向」）：孩子的需求写进父的收件箱，本趟以
    # `stop_reason="escalated"` 收工。收件人是运行期解析出的召唤者，「不」在 `edges` 里登记。
    (conductor_escalate, ('_conductor',)),
    # 销号（D-59，业主 2026-10-26）：「销号的发起在父代理，销号的实际动作在秘书侧」。
    # 改前这一条链只断在"发起"这一端：`Secretary.retire` 早就写好了，而父代理没有任何动作
    # 去叫它（工具面上一个字都没有）⇒ 名册只增不减。本件是那一端的唯一入口。
    (conductor_retire_child, ('_conductor', 'store')),
    # 消项（D-68，业主 2026-10-26）：「就做手，不兜底。在销号时，如果 task_board 没清，
    # 发提醒，不准直接销号」。改前模型只能在回复里说"已处理"，而盘上那条项永远停在
    # `seen`（真机 sylow3：45 条 seen + 3 条 queued）—— 本件是那一端的唯一动作。
    (conductor_ack, ('_conductor',)),
    # 自己给自己落一条 work 项（D12，业主 2026-10-27）：「如果 message 是要求做事，
    # 智能体需自己写任务塞进 task_board」。改前没有任何合法工具能做这件事
    # （`conductor.summon` 只造子任务、`conductor.ack` 只收口），而通用写口
    # `table.create(table="tasks")` 是敞开的 —— 那条野路已由 `_tasks_write_refusal` 堵住。
    (conductor_post_task, ('_conductor',)),
)


# ---------------------------------------------------------------- 全树追踪（只有 M）

@tool(
    "conductor.watch",
    '看任意一支任务树的行为：每个节点给状态、最近 N 步、被拒次数与类目、产出是否真落盘、最近一次交接摘要。depth=0 是整棵树',
    {"type": "object",
     "properties": {
         "task_id": {"type": "string", "minLength": 4, "maxLength": 8,
                     "description": "从哪一行开始向下看（缺省=我这一趟）"},
         "role_name": {"type": "string",
                       "description": "看某个角色在台账里的每一行（task_id 优先；不给 task_id 时才用它）"},
         "depth": {"type": "integer", "minimum": 0, "maximum": 64,
                   "description": "含根向下看几层；0 或缺省 = 全树"},
         "window": {"type": "integer", "minimum": 1, "maximum": 50,
                    "description": "每个节点给最近几步（缺省 5）"},
     },
     "required": [], "additionalProperties": False},
    side_effect="read",
    roles=("M",),
    returns=("{'checked','roots','depth_requested','depth_reached','window','rows',"
             "'count','truncated','session','silent_children','child_wait_invariant'}；"
             "每个节点里有 {'task_id','role','level',"
             "'status','outcome','recent_steps','subtask_refusals','products','last_handoff'}；"
             "silent_children 是这一支里交过差的子代理编号（父据此把它们记为静默），"
             "child_wait_invariant 是不变量『活跃子代理 ⇒ 必有一条等它的计时器』的读侧判据"
             "（by_parent 逐父给 active_children / waited / unwaited / problems）"),
    scenario='主控想追几层追几层；只看直接下级时把 depth 给 1',
    example='追 t-NNNNNN 往下两层：回 rows 与 silent_children',
    example_code='conductor.watch(task_id="t-NNNNNN", depth=2, window=5)',
)
def conductor_watch(_conductor: Any, store: Any, *, task_id: str = "",
                    role_name: str = "", depth: int = 0,
                    window: int = 5) -> ToolResult:
    """全树读数（判据在 `agenttrace.watch_rows`）。

    为什么是主控专属：业主原话「普通代理能追一层，M能想追几层追几层」。一层那一半
    在 `trace.children`（所有可被召唤的角色都有），本件只声明 `roles=("M",)`。
    `depth=0` 表示不额外截断：上界交给台账的真实深度，不写死一个会过期的数字。
    """
    from .. import agenttrace as AT
    from .. import conductor as COND

    if store is None:
        return fail("没有工作区（装配时没给 store）⇒ 读不到台账，本次没查成",
                    kind="no_store", checked=False)
    try:
        rows = store.rows("tasks")
    except Exception as exc:  # noqa: BLE001 - 读不成不等于没有任务
        return fail(f"tasks 台账读不成（{type(exc).__name__}: {exc}）⇒ 本次没查成",
                    kind="store_error", checked=False)
    roots: list[dict[str, Any]] = []
    wanted_task = str(task_id or "")
    wanted_role = str(role_name or "")
    if wanted_task:
        hit = next((r for r in rows if str(r.get("task_id") or "") == wanted_task), None)
        if hit is None:
            return fail(f"台账里没有 {wanted_task} 这一行", kind="not_found",
                        checked=True, task_id=wanted_task)
        roots = [hit]
    elif wanted_role:
        roots = [r for r in rows
                 if str(r.get("role") or "") == wanted_role and not str(r.get("kind") or "")]
        if not roots:
            return fail(f"台账里没有角色 {wanted_role} 的实例行（这是查过了、确实没有；"
                        "不是'没读成'）", kind="not_found", checked=True,
                        role_name=wanted_role)
    else:
        mine = str(COND.current_task_id() or "")
        hit = next((r for r in rows if str(r.get("task_id") or "") == mine), None)
        if hit is None:
            return fail("既没给 task_id 也没给 role_name，而这一趟没有台账号 ⇒ 不猜一棵树",
                        kind="no_identity", checked=False)
        roots = [hit]
    roots.sort(key=lambda r: str(r.get("task_id") or ""))
    parts = [
        AT.watch_rows(store, getattr(store, "root", None) or ".", task_row=r,
                      depth=(int(depth) or None), window=window)
        for r in roots
    ]
    merged: list[dict[str, Any]] = []
    for part in parts:
        merged.extend(part.get("rows") or [])
    # ---- 两个"这一支现在安静不安静"的读数（2026-10-27 补线：两条读侧判据原先只有测试调）
    #
    # `silent_children`：这一支名下「交过差」的那些子代理编号（`Conductor.handoffs_reading`
    # 折出来的 `silent` 那一格）。业主 2026-10-27：「父代理把它记为静默子代理」——
    # 缺这一格，"谁安静了"就只有交差账那个文件知道，看树的人看不见。
    # `child_wait_invariant`：不变量（活跃子代理 ⇒ 必有一条等它的计时器）的读侧判据。
    # 缺这一格，不变量破了一天也不会有人报。
    silent: list[str] = []
    invariants: list[dict[str, Any]] = []
    # 这两格要 conductor 本体（`handoffs_reading` / `child_wait_invariant` 都在它上面）：
    # 本件别的部分只用 `store`，所以 `c` 在这里现取一次。取不到 ⇒ 两格报"没查成"，
    # 不许报成"没有子代理交差"（三态纪律）。
    try:
        c = _conductor()
    except Exception as exc:  # noqa: BLE001
        c = None
        no_c = f"拿不到 conductor（{type(exc).__name__}: {exc}）"
    else:
        no_c = ""
    for r in roots:
        rid = str(r.get("task_id") or "")
        if c is None:
            hand = {"checked": False, "silent": [], "reason": no_c}
            inv = {"checked": False, "parent": rid, "active_children": [], "waited": {},
                   "unwaited": [], "problems": [], "reason": no_c}
        else:
            try:
                hand = c.handoffs_reading(rid)
            except Exception as exc:  # noqa: BLE001 - 读不成是"没查成"
                hand = {"checked": False, "silent": [],
                        "reason": f"{type(exc).__name__}: {exc}"}
            try:
                inv = c.child_wait_invariant(rid)
            except Exception as exc:  # noqa: BLE001
                inv = {"checked": False, "parent": rid, "active_children": [], "waited": {},
                       "unwaited": [], "problems": [],
                       "reason": f"{type(exc).__name__}: {exc}"}
        silent.extend(str(x) for x in (hand.get("silent") or ()))
        invariants.append(inv)
    return ok({
        "checked": all(p.get("checked") for p in parts),
        "roots": [str(r.get("task_id") or "") for r in roots],
        "depth_requested": int(depth) or None,
        "depth_reached": max((p.get("depth_reached") or 0) for p in parts) if parts else 0,
        "window": int(window),
        "rows": merged,
        "count": len(merged),
        "truncated": any(p.get("truncated") for p in parts),
        "session": (parts[0].get("session") if parts else {}),
        "silent_children": sorted(set(silent)),
        "child_wait_invariant": {
            "checked": all(i.get("checked") for i in invariants) if invariants else False,
            "by_parent": {str(i.get("parent") or ""): {
                "checked": bool(i.get("checked")),
                "active_children": list(i.get("active_children") or ()),
                "waited": dict(i.get("waited") or {}),
                "unwaited": list(i.get("unwaited") or ()),
                "problems": list(i.get("problems") or ()),
                "reason": str(i.get("reason") or ""),
            } for i in invariants},
            "unwaited": sorted({t for i in invariants for t in (i.get("unwaited") or ())}),
            "problems": [p for i in invariants for p in (i.get("problems") or ())],
            "reason": "；".join(str(i.get("reason") or "") for i in invariants
                               if str(i.get("reason") or "")),
        },
    })


# TOOLFACE-CLEAN（业主 2026-11-22：实现只留在代码注释里）
# 旧 summary 的实现细节，逐字搬到这里（模型面只留能力与用法）：
# 旧 summary 的实现：每一跳都记在 `out/secretary/relay.jsonl`（一笔转发编号贯穿全链）；
# `Conductor.resolve_chain` 先把收件人写法解析成绝对编号链并逐跳校验（某跳不是上一跳的直接下级 ⇒ `broken_chain`）；
# 链尾那一跳才开一条 `notice`/`ack` 板项，中间的秘书只转发、不读内容。
@tool(
    "conductor.guide",
    '把一句话沿代理链逐级转发到链尾那个代理：正文只到链尾，中间的只转发不读；写链尾或写整条链都认。回执逐跳给耗时与 delivered_to',
    {"type": "object",
     "properties": {
         "to": {"type": "string", "minLength": 1, "maxLength": 512,
                "description": ("收件人：绝对编号链（`t-NNNNNN->t-NNNNNN->t-NNNNNN`，"
                                "也可写裸六位数 `000001->000005`）、名册名混写（`M->D1->F2`），"
                                "或只写链尾（`t-NNNNNN` / `D1`，链由台账现算）")},
         "text": {"type": "string", "minLength": 1, "maxLength": 800,
                  "description": "指导正文（800 字以内；只有链尾那一个代理读得到）"},
     },
     "required": ["to", "text"], "additionalProperties": False},
    side_effect="write_local",
    roles=("M",),
    # 这里只声明顶层键（逐跳那几格写在上面的摘要里）：本仓的声明判据把 `returns=`
    # 里出现的每个引号键都算成"声明的键"，而探针落在受控拒绝那一支时 `hops` 是空
    # 数组 ⇒ 逐跳键观察不到（那会让 `declared ⊆ actual` 假红）。逐跳的形状写在
    # 上面的摘要里（模型面只渲染 summary；`returns` 不进 description —— 见
    # `tools/base.py::ToolSpec`），所以这里只声明顶层键。
    returns=("{'checked','ok','delivered','status','to','chain','chain_text','names','roles','to_role',"
             "'delivered_to','hops','item_id','relay_id','refused','error','skipped',"
             "'text','note'}"),
    scenario='要给某个子代理一句指导、又不想惊动中间层时用它',
    example='给链尾 F2 一句指导：回 delivered_to / hops / relay_id',
    example_code='conductor.guide(to="M->D1->F2", text="先补验收表 P12 再交")',
)
def conductor_guide(_conductor: Any, store: Any, *, to: str, text: str) -> ToolResult:
    """M 的指导沿秘书链逐级下发（业主 2026-10-26 裁定：只走秘书链，逐级转发）。

    ## 链路（每一跳都记在 `out/secretary/relay.jsonl`，一笔转发编号贯穿全链）

    1. 收件人写法先由 `Conductor.resolve_chain` 解析成绝对编号链并逐跳校验
       （某跳不是上一跳的直接下级 ⇒ `broken_chain`；销号 ⇒ `retired_target`；
       不在册 ⇒ `not_in_roster`；名册读不成 ⇒ `unknown`）；
    2. 发送方（M）的秘书把正文交给链上第一跳的秘书，载荷里带剩余链；
    3. 每一跳的秘书只看剩余链的头、继续交给下一跳的秘书 —— 正文不落到任何一位
       被转发的代理的板项上；
    4. 链尾那一跳的秘书才开一条 `notice`/`ack` 板项，把正文交给它服务的那一个代理；
    5. 回执沿链回传：发送方拿到 `delivered_to`（链尾的绝对编号）、每一跳的时间与
       `relay_id`。

    ## 改掉的是什么（业主取消的那一条）

    改前这件工具走的是"目标一条板项 + 它的每一级父代理各一条板项"（参数
    `notify_parents`，返回里的 `ancestors`）。业主 2026-10-26 明确取消：
    「我取消我之前说的要让各级父代理知道该消息的说法」⇒ 那一支整条删除，
    `notify_parents` 参数与 `ancestors` 读数一并消失。为什么连参数都不留：
    留着它就是一个"仍会通知各级父"的开关，而这条路径的语义是"消息沿秘书往下走、
    中间不看内容"；留一个能把它改回旧行为的开关，等于让这条裁定只在新调用的
    默认值上成立。
    """
    c = None
    try:
        c = _conductor()
    except Exception as exc:  # noqa: BLE001 - 没有主控句柄时如实报，不假装发出去了
        return fail(f"没有主控句柄（{type(exc).__name__}: {exc}）⇒ 指导没有下发",
                    kind="no_conductor", checked=False)
    body = str(text or "").strip()
    if not body:
        return fail("text 不能为空：指导要是一句能执行的话", kind="param_error")
    store_now = c.store if store is None else store
    root = str(getattr(store_now, "root", "") or "")
    sender = str(current_task_id() or "")
    sender_role = str(current_caller_role() or "") or S.CONDUCTOR_ROLE
    resolved = c.resolve_chain(to, sender_task_id=sender, sender_role=sender_role)
    data: dict[str, Any] = {
        "checked": bool(resolved.get("checked")), "ok": True,
        # `delivered` 是「这句话到底发出去没有」的**唯一可判读数**（2026-11-28 FIXMGUIDE，
        # 审计 M13）：改前这一格不存在，受控拒绝 / 没查成都走 `ok(...)`，于是模型手里
        # 是 `ok=true` + `chain_text=""` + `delivered_to=[]` + 空 `note` —— 它据此认为
        # 「已经发出去了」。`ok` 表示"这次调用跑完了"，`delivered` 表示"正文真的到了链尾"，
        # 两件事分开放之后，仍保留 `status` 的三态（delivered / refused / unknown），
        # 不把「没查成」折成「失败」也不折成「成功」（三态纪律）。
        "delivered": False,
        "status": "refused", "to": str(to or ""),
        "chain": list(resolved.get("chain") or ()),
        "chain_text": str(resolved.get("chain_text") or ""),
        "names": list(resolved.get("names") or ()),
        "roles": list(resolved.get("roles") or ()),
        "to_role": (list(resolved.get("roles") or ()) or [""])[-1],
        "delivered_to": [], "hops": [], "item_id": "", "relay_id": "",
        "refused": "", "error": "", "skipped": list(resolved.get("skipped") or ()),
        "text": body, "note": str(resolved.get("note") or ""),
    }

    def _fill(reading: Mapping[str, Any]) -> dict[str, Any]:
        """把解析/转发读数并进同一张 payload（三档共用一套键，声明才对得上）。"""
        status = str(reading.get("status") or "unknown")
        data["status"] = status if status in ("delivered", "refused", "unknown") else "unknown"
        data["delivered"] = data["status"] == "delivered"
        data["refused"] = str(reading.get("refused") or "")
        data["error"] = str(reading.get("error") or "")
        data["relay_id"] = str(reading.get("relay_id") or data.get("relay_id") or "")
        data["delivered_to"] = list(reading.get("delivered_to") or ())
        data["hops"] = [dict(h) for h in (reading.get("hops") or ())]
        data["item_id"] = str(reading.get("item_id") or "")
        data["checked"] = bool(reading.get("checked", data["checked"]))
        problems = [str(p) for p in (reading.get("problems") or ())]
        if problems:
            data["error"] = (data["error"] + "；" if data["error"] else "") + "；".join(problems)
        return data

    if str(resolved.get("status") or "") != "resolved":
        payload = _fill(resolved)
        # 一句话把结论按模型能判的措辞写在 `note` 里（`delivered=false` 是同一件事的
        # 机器读数）：模型不该从 `ok=true` 推出"已经送达"。
        payload["note"] = "没发出去：" + (
            payload["error"]
            or f"链没解析成（{payload['refused'] or payload['status']}），正文一步都没动")
        return ok(payload, **payload)
    if not root:
        payload = _fill({"status": "unknown", "checked": False,
                         "refused": "store_unreadable",
                         "error": "工作区根读不出来 ⇒ 造不出转发链上的秘书（没查成）"})
        payload["note"] = "没发出去：" + payload["error"]
        return ok(payload, **payload)
    from .. import secretary as SEC

    _sid = current_session()[1]
    # 带缝的那一支（`for_role_wired`）：转发本身不需要模型，但"这一位秘书将来要判东西"
    # 时，裸 `for_role(...)` 结构上判不了 —— 与 `agent_b` / `table_tools` 同一条口径。
    sender_secretary = SEC.for_role_wired(sender_role, root=root, store=store_now, sid=_sid)
    # 绑到"发起这次调用的代理自己的号"（`sender` = `current_task_id()`）：走 `bind_task`，
    # 不是裸写 `task_id`。差别就在 `bind_task` 的第二半 —— 存活标记
    # （`out/secretary/<role>-<task>.jsonl.alive`，`secretary_alive` 读它）。
    # 改前这一行是裸赋值：分片照样生效（`decisions_path` 只读 `task_id`），但标记一个
    # 字节都没落 ⇒ `secretary_alive()` 把"绑过、只是没标记"读成"没绑过实例"
    # （三态纪律里最忌的那种折平：一个假事实）。判据
    # `tests/test_secretary_task_id_has_one_write_point.py`。
    sender_secretary.bind_task(sender)
    receipt = sender_secretary.relay_out(
        chain=list(resolved.get("chain") or ()), body=body,
        subject="", sender_role=sender_role)
    payload = _fill(receipt)
    if payload["status"] == "delivered":
        payload["note"] = (f"链 {payload['chain_text']} 已逐级转发完："
                           f"{len(payload['hops'])} 位秘书各经手一次，"
                           f"只有链尾 {payload['delivered_to'][-1]} 读到了正文")
    elif payload["status"] == "refused":
        payload["note"] = (f"没发出去：受控拒绝（{payload['refused'] or 'refused'}）"
                           "—— 正文一步都没动")
    else:
        payload["note"] = ("没发出去：没查成 —— "
                           + (payload["error"] or "正文没有交给任何人（这不是「送到了」）"))
    return ok(payload, **payload)


# ====================================================================== 巡查（L1，2026-10-27）
#
# 业主 2026-10-27 逐字（唯一权威，判据见 `tests/test_m_patrol_reads_every_active_child.py`
# 的模块 docstring）：「给M设计自动审阅工具，要求能遍历每个活跃子代理（在飞/待机）且按名册
# 深度优先遍历，返回绝对编码、按名册的绝对编码链、在执行的任务、任务看板（未做完的，并标记
# 现在在做哪项）、计时器列表（等谁或等待时长+purpose+已等待时间）。M要做的只是根据这些信息
# 对逐个活跃子代理给出"过"、指导意见（行为干预）……」
#
# 病根是业主那句「M 不起巡查是因为太繁琐」：这三件把"M 要一个一个数过去"整件事搬进一次
# 调用。分工（读数只有一份实现 = `_patrol_reading`，谁都不许再写第二套）：
#   - `conductor.patrol`：一次拿全部活跃子代理（按名册深度优先排好）；
#   - `conductor.review_child`：M 点名一个绝对编码，拿同一份读数里的那一项 + 名册树；
#   - `conductor.patrol_verdict`：对那一个号说「过」（落痕）或给指导意见（走既有秘书链）。
# 三态纪律：台账 / 时钟读不成 ⇒ `checked=false` 加原因，绝不折成「没有活跃子代理」；
# `unknown` 是第四档，既不折成在飞、也不折成静默。复用（一处都不另写）：三态判据 =
# `conductor.agent_states`；活跃子代理 = 秘书的 `is_live_agent`；绝对编码链 =
# `Conductor.chain_of`；计时器分组 = `conductor.clock_waiters`；目的 / 等谁 / 已等待 =
# `clock.purpose_of` / `clock.waiting_on_text` / `Timer.waited_seconds`；「活跃子代理 ⇒
# 必有一条等它的计时器」= `Conductor.child_wait_invariant`；指导投递 = `conductor.guide`。

#: `legal_codes` 一次最多列几个（M 一眼能抄一个号；再多就只给总数）。
LEGAL_CODES_LIMIT = 20
#: 任务原文 / 正文摘要的字数上限（台账 `detail` 自己就是 200 字截断的）。
PATROL_SUMMARY_CHARS = 160
#: 巡查结论在转发台账里的 `kind`（与转发那些行同一本账，读侧按它分开）。
PATROL_TRACE_KIND = "patrol_verdict"
#: `conductor.patrol_verdict` 认的两个判决词（业主原话：「过」与「指导意见」）。
PATROL_VERDICTS: tuple[str, ...] = ("pass", "guide")


def _clip(text: Any, limit: int = PATROL_SUMMARY_CHARS) -> str:
    """剪一段单行正文（多余部分写清还有多少字，不静默截断）。"""
    body = " ".join(str(text or "").split())
    if len(body) <= limit:
        return body
    return body[:limit] + f"…（还有 {len(body) - limit} 字没进来）"


# ---------------------------------------------------------------- 森林与次序


def _agent_forest(rows: Any) -> tuple[dict[str, list[str]], list[str], list[str]]:
    """代理行按父建成森林：`(父 -> 子, 顶行, 孤儿)`。

    父子关系只认代理行（`kind` 非空的是板项，它的 `parent_task_id` 是收件人）。
    `孤儿` = 父不在台账里的那些行：它们是"链断在这里"的读数，不静默丢掉，由调用方
    点进 `anomalies`，并把它们当成新的根继续遍历（丢掉会让一整支从巡查里消失）。
    """
    ids = {str(r.get("task_id") or "") for r in rows if str(r.get("task_id") or "")}
    children: dict[str, list[str]] = {}
    tops: list[str] = []
    orphans: list[str] = []
    for row in rows:
        tid = str(row.get("task_id") or "")
        if not tid:
            continue
        pid = str(row.get("parent_task_id") or "")
        if not pid:
            tops.append(tid)
        elif pid in ids:
            children.setdefault(pid, []).append(tid)
        else:
            orphans.append(tid)
    return children, sorted(tops), sorted(orphans)


def _dfs_codes(children: Any, tops: Any) -> list[str]:
    """按名册深度优先的次序（先序：父在子之前；同一层按编号升序 = 名册发号次序）。

    为什么是"编号升序"：名册名是按发号顺序给定的（`D1` / `D2` …），而编号也按同一
    顺序发 ⇒ 按编号升序就是业主那句「按名册」的次序，不必为此另存一张表。
    环不会让这里变成死循环（`seen` 守着）。
    """
    out: list[str] = []
    seen: set[str] = set()

    def walk(code: str) -> None:
        if code in seen:
            return
        seen.add(code)
        out.append(code)
        for kid in sorted(str(x) for x in (children.get(code) or ())):
            walk(kid)

    for top in sorted(str(x) for x in (tops or ())):
        walk(top)
    return out


# ---------------------------------------------------------------- 三态 / 名册名


def _state_cells(cond: Any, rows: Any, clock: Any) -> dict[str, dict[str, Any]]:
    """每个代理行的三态（唯一判据仍是 `conductor.agent_states`，本函数只是它的调用点）。

    为什么要有这一层薄壳：本模块要能被判据打桩成"把 unknown 折成静默"那种放松形态，
    于是"折了会怎样"这件事是被量过的，而不是靠读代码相信。判定本身一个字都不在这里。
    """
    return agent_states(rows, clock=clock)


def _roster_names(cond: Any, rows: Any) -> tuple[dict[str, str], str]:
    """`{代理编号: 名册名}` 与一句问题（名册读不成时那一句非空）。

    读的是秘书那一侧唯一的读口（`Secretary.roster_index`：`<父>-index.jsonl` 折叠后）。
    一个常驻子代理接过 N 件活就有 N 个编号 ⇒ 当前那个与第一个都收（旧编号也读得到名字）。
    """
    reader = cond._roster_reader()
    if reader is None:
        return {}, "名册读侧造不出来 ⇒ 每条只有绝对编码、没有名册名"
    out: dict[str, str] = {}
    problems: list[str] = []
    owners = sorted({str(r.get("parent_task_id") or "") for r in rows
                     if str(r.get("parent_task_id") or "")})
    for owner in owners:
        try:
            index, bad = reader.roster_index(owner)
        except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"，不是"没有名字"
            problems.append(f"{owner} 的名册读不成（{type(exc).__name__}: {exc}）")
            continue
        if bad:
            problems.append(f"{owner} 的名册有 {len(bad)} 行读不出来（{bad[0]}）")
            continue
        for rec in index:
            name = str(rec.get("name") or "")
            if not name:
                continue
            for key in ("task_id", "first_task_id"):
                tid = str(rec.get(key) or "")
                if tid:
                    out.setdefault(tid, name)
    return out, "；".join(problems)


# ---------------------------------------------------------------- 逐格读数


def _doing_cell(row: Any, clock: Any, rejection: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """它现在在执行的任务：任务原文摘要 + 动作 + 最近一步（有落痕才给步号）。

    `last_rejection`（MPATROL1 ①）是"最近一次失败 / 受控拒"那一格：数据与判据全在
    `_last_rejection_cell`（唯一实现），本函数只把它摆进格子 —— 没有它，M 看到的是
    「待机、step=7、stalled_sec=105」这种"它在动"的读数，读不到"它卡在哪、为什么卡"
    （真机 `projects/lp-ball-7` 09:59:41 那一拍：F step 4/5/6 连着被拒）。
    """
    code = str((row or {}).get("task_id") or "")
    stall = dict((clock.get("stall_by_task") or {}).get(code) or {})
    step = stall.get("step")
    return {
        "task": _clip((row or {}).get("detail")),
        "action": str((row or {}).get("action") or ""),
        "step": int(step) if isinstance(step, int) else None,
        "step_at": str(stall.get("at") or ""),
        "stalled_sec": stall.get("sec"),
        "last_rejection": dict(rejection or {}),
        "source": "tasks.detail（`summon` 建那一行时写的就是任务原文，200 字截断）",
    }


# ---------------------------------------------------------------- 两格：被拒 / 未消费
#
# MPATROL1（2026-11-18）：MSEE1 扫出来的两个巡查读数缺口，对应 lp-ball-7 现场
# （`agentflow/temp/inv7/INV7-REPORT.md` §5.4 / `projects/lp-ball-7` 09:59:41 那一拍）：
#
# ① `doing` 那格只有 task/action/step/step_at/stalled_sec/source ⇒ 没有"最近一次被拒
#    的原因"。现场：F 在 step 4/5/6 连续被拒（dependency_row_unverified / 参数错 /
#    缺 cites），而 09:59:41 的 patrol 只看到「待机、step=7、stalled_sec=105」——
#    M 看不到它卡在哪、为什么卡。
# ② 「子代理已落定、产出没被消费」在 patrol 里没有格；挂机判据读的是
#    `mailbox["children"]["settled"]`（`agent_loop._pending_work` 读它）⇒ 两处不同源。
#    现场：D 名下 B1（t-000021）09:48:17 落定，D 到 09:59:41 还没在任一步里指到
#    它落的那行（B1 的产物 10:00:31 才被 `table.get` 读到）。
#
# 两格的读法（都不新造台账，逐项指到已有的写点）：
#
# ① 步骤记录 = `sessions/<sid>.jsonl` 的 `agent_step`（成员判据 `agenttrace.step_events`，
#    与 `conductor.watch` 的"最近 N 步"同一个窗口实现）。拒因判据 = `agent_loop._refusal_key`
#    （框架唯一的"谁在拒"判据：`refused` / `refusal_reason` / `ok=False` + `meta.kind`），
#    再补结果里已经写着的受控拒字段（工具把拒因写在 `data` 里、`ok` 仍是 True 的那一档）：
#      `data.refused` / `data.refusal_code` / `data.state=="refused"` /
#      `data.refusal.kind` / `data.deps_refused`（`agent_f/core.py` 的
#      `_handed_product_round` 与 `agent_f/step.py` 的 `history_row` 是落点）；
#    以及工具自己的「拒收」文案族（`agent_f/core.py` 的 `_handed_product_round` 三处逐字，
#    同 `errorstats._TOOL_REFUSAL_FAMILIES` 的文案族判法：它们把拒因写在正文里）。
#
# ② 落定 = `agent_children.settled`（`AgentLoop._children_round_trip` 投递时写下的那一格，
#    `agent_loop._deliver_mailbox` 写的那条 `agent_children` 事件；它与
#    `mailbox["children"]["settled"]` 是同一份 `children` 读数 —— 同一处的返回值里
#    也带着它（`AgentLoop._deliver_mailbox` 的返回键 `children`），挂机判据读的就是它）。
#    本格不另判"落定"（不拿 tasks.status 反推）：只读这条事件。
#    消费 = 父代理在那之后的 `agent_step` 里指到了这条子产出的字面量
#    （子任务号 / 子代理 `agent_run_end.evidence` / 任务行 `artifacts`；按 `table` + `id`
#    点名那条台账行也算）。判据与 `agent_loop.summon_consumption` 的字面量那一半同族
#    （`agent_loop.summon_consumption` 的 `refs` 那一半）—— 只认"指到了"，不猜语义：宁可少报，不替模型判断
#    "它大概用过了"。

#: 子产出字面量的匹配口径（只认逐字出现）：`agent_loop.summon_consumption` 的
#: `refs = [t for t in outputs if t in text]` 是同一句。刻意不把 `stmt:000012` 拆成
#: `000012` 去认裸号：`manuscripts.read(id="000003")` 与 `lit:000003` 会撞成同一个
#: 数字串（真机 lp-ball-7 09:54:57 就撞了）—— 那会把"没消费"静默读成"消费了"。
#: 裸号的代价（父只写 `{"table": "statements", "id": "000012"}`）由
#: `_TABLE_ID_PREFIXES` 那一档补：它点名了 table 与 id，只在那种结构里才认。


#: 台账表 → id 前缀（"按 `table` 点名的那一行"这一档；见 `_consumed_evidence`）。
_TABLE_ID_PREFIXES: dict[str, str] = {"statements": "stmt", "experiments": "exp",
                                      "documents": "doc"}


def _step_tool(event: Mapping[str, Any]) -> str:
    """这一步调的是谁：工具步给工具名，其它形状给收件人 / 形状名（不编名字）。"""
    payload = event.get("payload")
    payload = dict(payload) if isinstance(payload, Mapping) else {}
    name = str(payload.get("name") or "")
    if name:
        return name
    return str(payload.get("role") or payload.get("to") or event.get("shape") or "")


def _step_is_effect(event: Mapping[str, Any]) -> bool:
    """这一步有没有留下"可查的效应"（只读侦察 / 坏步不算）。

    判据不在这里新定：`agent_loop._is_effect_evidence` 的同一张负表
    （`RECON_ONLY_TOOLS` + `shape == "invalid"`），只是它收的是 `(shape, payload)`、
    这里收的是会话记录里的事件。
    """
    try:
        from ..agent_loop import RECON_ONLY_TOOLS
    except Exception:  # noqa: BLE001 —— 读不到负表时按"没有效应"保守处理
        return False
    shape = str(event.get("shape") or "")
    if shape == "invalid":
        return False
    if shape != "tool":
        return True
    payload = event.get("payload")
    payload = dict(payload) if isinstance(payload, Mapping) else {}
    return str(payload.get("name") or "") not in RECON_ONLY_TOOLS


def _rejection_of_step(event: Mapping[str, Any]) -> dict[str, Any] | None:
    """这一步是不是"失败 / 受控拒"：是 ⇒ `{at, step, tool, kind, why}`，不是 ⇒ None。

    `kind` 的四个来源按优先级（与 `agent_loop._refusal_key` 的注释同一套次序）：
    ① 框架的拒因键（`refused` / `refusal_reason` / `ok=False` + `meta.kind`）；
    ② 工具写在结果 `data` 里的受控拒字段（`refused` / `refusal_code` /
       `state == "refused"` / `refusal.kind` / `deps_refused`）；
    ③ 工具的「拒收」文案族（三处逐字，见本节头注）；
    ④ 都没有 ⇒ 不是拒（坏 JSON / 没回复 / 超时各走自己那一档，不在这里冒充拒因）。
    """
    result = event.get("result")
    if not isinstance(result, Mapping):
        return None
    try:
        from ..agent_loop import _refusal_key
    except Exception:  # noqa: BLE001 —— 拿不到判据时只看结构化字段（never 编一个码）
        _refusal_key = None
    key = str(_refusal_key(result) or "") if callable(_refusal_key) else ""
    kind = key.split("|", 1)[0] if key else ""
    data = result.get("data")
    data = dict(data) if isinstance(data, Mapping) else {}
    why = str(result.get("error") or data.get("reason") or data.get("detail") or "")
    if not kind:
        for field in ("refusal_code", "deps_refused", "refused"):
            value = data.get(field)
            if isinstance(value, str) and value.strip():
                kind = value.strip()
                break
    if not kind and str(data.get("state") or "") == "refused":
        kind = str(data.get("refusal_code") or "refused")
    if not kind:
        refusal = data.get("refusal")
        if isinstance(refusal, Mapping):
            kind = str(refusal.get("kind") or "")
    if not kind and "**拒收**" in why:
        kind = "handed_product_refused"
    if not kind:
        return None
    return {"at": str(event.get("ts") or ""), "step": event.get("index"),
            "tool": _step_tool(event), "kind": kind, "why": _clip(why)}


def _agent_cells(records: Any, by_id: Mapping[str, Mapping[str, Any]], *,
                 code: str, role: str, records_ok: bool,
                 records_reason: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """一个代理行的两格（① 最近一次被拒 / ② 未消费的子产出）。

    拆出来只为把 `_patrol_reading` 压在 200 行线内（体量软基线：函数那一格不许抬）；
    两格的实现仍各只有一处（`_last_rejection_cell` / `_unconsumed_cell`）。
    """
    try:
        step_reading = _task_step_events(records, code, role)
        step_events = list(step_reading.get("events") or ())
        step_ok = bool(records_ok and step_reading.get("checked", True))
        step_reason = (records_reason if not records_ok
                       else str(step_reading.get("reason") or ""))
    except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"
        step_events, step_ok = [], False
        step_reason = f"步骤记录读不成（{type(exc).__name__}: {exc}）"
    rejection = _last_rejection_cell(step_events, checked=bool(step_ok),
                                     reason=step_reason)
    unconsumed = _unconsumed_cell(records, by_id, code=code, role=role,
                                  checked=bool(records_ok), reason=records_reason)
    return rejection, unconsumed


def _cell_anomalies(items: Any) -> list[str]:
    """两格（MPATROL1）的巡查句：让 M 一眼看见"卡在哪 / 谁落定了没被消费"。

    只念"最近一步仍被拒"的那一串（`streak > 0`）与"逐条未消费"的那几条；历史里断掉的
    那一段仍留在 `doing.last_rejection` 里，不在这里念，免得每一拍都在念旧账。
    """
    out: list[str] = []
    for item in items or ():
        rejection = dict((item.get("doing") or {}).get("last_rejection") or {})
        streak = int(rejection.get("streak") or 0)
        if streak > 0:
            out.append(
                f"{item['code']}（{item.get('role') or '?'}）连着被拒 {streak} 次："
                f"最近一次第 {rejection.get('step')} 步 {rejection.get('tool') or '?'} —— "
                f"拒码 `{rejection.get('kind')}`：{rejection.get('why') or '（没留下原话）'}")
        unconsumed = dict(item.get("unconsumed") or {})
        if int(unconsumed.get("count") or 0) > 0:
            rows = [r for r in (unconsumed.get("items") or ()) if isinstance(r, Mapping)]
            named = "；".join(
                f"{r.get('task_id')}（{r.get('role') or '?'}）"
                f"{(r.get('output') or r.get('kind') or '（没留产出路径）')}"
                f"，落定 {r.get('settled_at') or '?'}，等了 {r.get('waited_sec')}s"
                for r in rows[:3])
            tail = f"（还有 {len(rows) - 3} 条）" if len(rows) > 3 else ""
            out.append(
                f"{item['code']}（{item.get('role') or '?'}）有 {len(rows)} 条子产出已落定、"
                f"父代理还没在后续步骤里指到它：{named}{tail} ⇒ 读它 / 折进结论 / 如实声明不处理")
    return out


def _task_step_events(records: Any, code: str, role: str) -> dict[str, Any]:
    """① 的接线：这个台账号的 `agent_step` 原始事件（`agenttrace.step_events` 的调用点）。

    单独成一处（而不是在巡查主循环里内联 import）：判据要把这条接线打桩成空来证明
    "① 的格子真的是从这里来的"（打桩 ⇒ 判据 a 必红）；内联的话那条反真空只能去改源码。
    """
    from .. import agenttrace as AT

    return AT.step_events(records, code, role)


def _settled_events(records: Any, code: str, role: str) -> list[dict[str, Any]]:
    """② 的接线：这个台账号的 `agent_children` 事件（`mailbox["children"]["settled"]` 的盘上落点）。

    为什么单独成一处：与 `_task_step_events` 同一条理由 —— 判据把这里打桩成空
    （= 假装"这一支从来没有子代理落定"）⇒ 判据 c 必红；这条反真空证明 ② 的格子
    读的就是 `agent_children.settled`，不是拿 `tasks.status` 另推一份。
    """
    want = str(code or "")
    return [e for e in (records or ())
            if str(e.get("kind") or "") == "agent_children"
            and str(e.get("task_id") or "") == want
            and (not role or str(e.get("role") or "") == role)]


def _last_rejection_cell(events: Any, *, checked: bool = True,
                         reason: str = "") -> dict[str, Any]:
    """① 最近一次失败 / 受控拒 + `streak`（连续被拒次数，数到最近一步为止）。

    `streak` 量的是"末尾连着几步被拒"：最近一步不是拒 ⇒ 0（同时 `found` 仍可为真：
    那一段历史还在，只是这一串断了）。不按拒因分组：现场 F 的 step 4/5/6 是三个
    不同的拒因（dependency_row_unverified / param_error / 缺 cites），而业主数的是
    "连续被拒三次"（`agent_loop._refusal_beat` 的"同一拒因"是另一条判据，别混）。
    """
    empty: dict[str, Any] = {"checked": bool(checked), "found": False, "count": 0,
                             "streak": 0, "at": "", "step": None, "tool": "",
                             "kind": "", "why": "", "reason": str(reason or "")}
    if not checked:
        empty["reason"] = reason or "步骤记录读不成 ⇒ 最近一次被拒判不了（不是『没有拒绝』）"
        return empty
    rows = [(e, _rejection_of_step(e)) for e in (events or ())]
    rejected = [(e, r) for e, r in rows if r is not None]
    if not rejected:
        return {**empty, "reason": "最近没有失败/受控拒的步骤"}
    streak = 0
    for _event, got in reversed(rows):
        if got is None:
            break
        streak += 1
    last_event, last = rejected[-1]
    return {"checked": True, "found": True, "count": len(rejected), "streak": streak,
            "at": str(last.get("at") or ""), "step": last.get("step"),
            "tool": str(last.get("tool") or ""), "kind": str(last.get("kind") or ""),
            "why": str(last.get("why") or ""), "reason": ""}


def _output_literals(records: Any, task_id: str, row: Mapping[str, Any]) -> list[str]:
    """一条子产出"可以被父指到的字面量"：任务号 / 任务行 artifacts / 子代理自报的 evidence。

    全部是盘上已有的写法，不新造 id 形态：`agent_run_end.evidence` 是子代理收工时自己
    报的那一列（`agent_loop` 的收工读数），`artifacts` 是秘书落进任务行的那一列。
    """
    out: list[str] = [str(task_id or "")]
    out.extend(str(a) for a in (row.get("artifacts") or ()) if str(a))
    for event in records or ():
        if str(event.get("kind") or "") != "agent_run_end":
            continue
        if str(event.get("task_id") or "") != str(task_id or ""):
            continue
        out.extend(str(x) for x in (event.get("evidence") or ()) if str(x))
    seen: list[str] = []
    for token in out:
        if token and token not in seen:
            seen.append(token)
    return seen


def _consumed_evidence(steps: Any, *, since_step: Any, since_at: str,
                       literals: Any) -> dict[str, Any] | None:
    """父代理在落定之后有没有留下"指到这条子产出"的效应步：有 ⇒ 那一步的读数。

    次序判据：事件里有步号就按步号（`index > since_step`），没有才退回时刻
    （`ts > since_at`）。"指到"= 这一步的 `payload` 里逐字出现某个字面量，
    或者按 `table` + `id` 点名了那条台账行（`{"table": "statements", "id": "000012"}`，
    前缀由 `_TABLE_ID_PREFIXES` 映射）；"效应"= `_step_is_effect` 的负表。两半合起来
    才叫消费（与 `summon_consumption` 的 `refs` × `_is_effect_evidence` 同一套）。
    """
    tokens = [str(t) for t in (literals or ()) if str(t)]
    if not tokens:
        return None
    for event in steps or ():
        index = event.get("index")
        if isinstance(since_step, int) and isinstance(index, int):
            if index <= since_step:
                continue
        elif since_at and str(event.get("ts") or "") <= since_at:
            continue
        if not _step_is_effect(event):
            continue
        payload = event.get("payload")
        payload = dict(payload) if isinstance(payload, Mapping) else {}
        args = payload.get("args")
        args = dict(args) if isinstance(args, Mapping) else {}
        table = str(args.get("table") or payload.get("table") or "")
        row_id = str(args.get("id") or payload.get("id") or "")
        typed = f"{_TABLE_ID_PREFIXES[table]}:{row_id}" if table in _TABLE_ID_PREFIXES else ""
        text = json.dumps(payload, ensure_ascii=False, default=str)
        if (typed and typed in tokens) or any(token in text for token in tokens):
            return {"step": index, "tool": _step_tool(event),
                    "at": str(event.get("ts") or "")}
    return None


def _unconsumed_cell(records: Any, by_id: Mapping[str, Mapping[str, Any]], *,
                     code: str, role: str, checked: bool = True,
                     reason: str = "") -> dict[str, Any]:
    """② 「子代理已落定、产出没被消费」逐条（与挂机判据同源的那一格）。

    落定只读 `agent_children.settled`（`AgentLoop._deliver_mailbox` 写的那一格 ——
    `mailbox["children"]["settled"]` 的盘上落点；本格不拿 `tasks.status` 反推）。
    消费只认"父在那之后指到了它"的字面量（`_consumed_evidence`）。
    每条给：task_id / role / output（第一条 artifacts；没有就给 kind）/ kind（status/outcome）/
    settled_at（子任务行 `ended_at`，没有才用事件时刻）/ waited_sec（等到现在多久）。
    """
    want = str(code or "")
    empty: dict[str, Any] = {"checked": bool(checked), "count": 0, "items": [],
                             "reason": str(reason or "")}
    if not checked:
        empty["reason"] = reason or "会话记录读不成 ⇒ 未消费的子产出判不了（不是『没有』）"
        return empty
    events = _settled_events(records, want, role)
    steps = [e for e in (records or ())
             if str(e.get("kind") or "") == "agent_step"
             and str(e.get("task_id") or "") == want
             and (not role or str(e.get("role") or "") == role)]
    settled: dict[str, dict[str, Any]] = {}
    for event in events:
        outcomes = [str(x) for x in (event.get("settled_outcomes") or ())]
        for pos, tid in enumerate(str(x) for x in (event.get("settled") or ())):
            if not tid or tid in settled:
                continue
            settled[tid] = {"event_at": str(event.get("ts") or ""),
                            "outcome": outcomes[pos] if pos < len(outcomes) else "",
                            "step": event.get("step")}
    items: list[dict[str, Any]] = []
    for tid in sorted(settled):
        info = settled[tid]
        row = dict(by_id.get(tid) or {})
        literals = _output_literals(records, tid, row)
        hit = _consumed_evidence(steps, since_step=info.get("step"),
                                 since_at=str(info.get("event_at") or ""),
                                 literals=literals)
        if hit is not None:
            continue
        settled_at = str(row.get("ended_at") or info.get("event_at") or "")
        waited = _age_seconds(settled_at) if settled_at else None
        artifacts = [str(a) for a in (row.get("artifacts") or ()) if str(a)]
        status = str(row.get("status") or "")
        outcome = str(row.get("outcome") or info.get("outcome") or "")
        items.append({
            "task_id": tid,
            "role": str(row.get("role") or ""),
            "output": artifacts[0] if artifacts else "",
            "kind": f"{status}/{outcome}".strip("/"),
            "settled_at": settled_at,
            "waited_sec": waited,
        })
    return {"checked": True, "count": len(items), "items": items, "reason": ""}


def _session_patrol_reading(cond: Any) -> tuple[list[dict[str, Any]], bool, str]:
    """一次巡查只读一遍会话记录（两格共用同一份；三态：读不成 ⇒ `checked=False`）。"""
    from .. import agenttrace as AT

    root = str(getattr(getattr(cond, "store", None), "root", "") or "")
    if not root:
        return [], False, "没有工作区根 ⇒ 会话记录读不成（这两格不是『没有拒绝 / 没有未消费』）"
    try:
        records, reading = AT._session_records(root)
    except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"
        return [], False, f"会话记录读不成（{type(exc).__name__}: {exc}）"
    if not reading.get("checked"):
        return [], False, str(reading.get("reason") or "会话记录读不成")
    return [dict(e) for e in records], True, ""


def _in_progress_of(rows: Any) -> tuple[str, str]:
    """「现在在做哪一项」：`claimed` 那一条（`schema.ITEM_STATES` 的定义：claimed = 接手）。

    返回 `(item_id, 为什么)`：取不到时第一格是空串、第二格写清为什么 —— 三态纪律，
    不许"挑一条最像的凑数"。两条以上 claimed 时也取不到：那时"现在在做"是哪个
    不是这一层能猜的（靠上游把板清干净）。
    """
    claimed = sorted(str((r or {}).get("task_id") or "") for r in rows
                     if str((r or {}).get("item_state") or "") == "claimed")
    claimed = [x for x in claimed if x]
    if len(claimed) == 1:
        return claimed[0], ""
    if not claimed:
        return "", ("名下没有 claimed 的板项 ⇒ 现在没有『正在做』的那一项"
                    "（不挑一条 queued 凑数）")
    return "", (f"名下同时有 {len(claimed)} 条 claimed（{'、'.join(claimed)}）"
                "⇒ 分不出『现在在做』的是哪一条")


def _board_cell(cond: Any, code: str, *, by_task_id: str = "") -> dict[str, Any]:
    """未做完的板项逐条 + 现在在做哪一项（`open_items_of` 是未消项的唯一读数）。

    `child_open_count` 这个名字量的是什么（153-U-05）：这一个子代理名下、未完成的
    真板项件数（`open_items_of(code)` 的条数）。它不含合成项、也不是全工作区 —— 与
    `conductor.board` 的 `board_open_count`（全工作区真板项）是两个分母，故两个名。

    `by_task_id`（甲件，业主 2026-11-06）：每一项的 `revoke` 格按看的人算（判据
    只有 `Conductor.revocation_cell`）。不给 ⇒ "不知道你是谁"，每一项都是不可撤 +
    那一句理由（不是"你没有权限"）。整张 `tasks` 快照只读一次：`open_items_of` 与
    权限判据读的是同一份，两个读数不会互相漂。
    """
    try:
        snapshot = [dict(r) for r in cond._tasks()]
        # 判据只有一处：`open_items_of`（父台账号 + 收件实例两格地址）。改前这里直接按
        # `open_items_by_parent` 取，于是"地址写在我这个实例上、父为空"的项在这一格
        # 读不到 —— 销号闸就会在还有一条义务开着时放行（K9 的同一处判据）。
        rows = [dict(r) for r in cond.open_items_of(code)]
    except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"
        return {"checked": False, "in_progress_id": "", "in_progress_reason": "",
                "child_open_count": 0, "items": [],
                "reason": f"板读不成（{type(exc).__name__}: {exc}）⇒ 它名下还有几条项判不了"}
    by_id = {str(r.get("task_id") or ""): r for r in snapshot}
    in_progress, why = _in_progress_of(rows)
    items: list[dict[str, Any]] = []
    for row in sorted(rows, key=lambda r: str(r.get("task_id") or "")):
        started = str(row.get("started_at") or "")
        age = _age_seconds(started)
        items.append({
            "id": str(row.get("task_id") or ""),
            "kind": str(row.get("kind") or ""),
            "expects": str(row.get("expects") or ""),
            "subject": _clip(row.get("detail")),
            "item_state": str(row.get("item_state") or ""),
            "item_close": str(row.get("item_close") or ""),
            "seen_step": row.get("seen_step"),
            "called_by": str(row.get("called_by") or ""),
            # 甲件：能不能撤 + 撤它该用哪个动作（与 `conductor.board` 同一格、同一判据）
            "revoke": cond.revocation_cell(row, by_task_id=by_task_id, rows=by_id),
            # 板项行没有"创建时刻"这一列（`open_item` 写的 `started_at` 是空串）：能算就算，
            # 算不了就 null 加一句为什么 —— 不编一个 0（0 会被读成"刚开的"）。
            "age_sec": age,
            "age_reason": ("" if age is not None
                           else ("板项行没有创建时刻这一列（`open_item` 不写 `started_at`）"
                                 "⇒ 年龄读不了")),
        })
    return {"checked": True, "in_progress_id": in_progress,
            "in_progress_reason": why, "child_open_count": len(items),
            "items": items, "reason": ""}


def _age_seconds(started: str) -> float | None:
    """一行"登记到现在过了多久"（读不出登记时刻 ⇒ None，不是 0）。"""
    text = str(started or "").strip()
    if not text:
        return None
    from .. import clock as CLK

    reading = CLK.now()
    try:
        if reading.status == "unknown" or reading.wall is None:
            return None
        began = CLK._parse_iso(text)
    except Exception:  # noqa: BLE001 —— 读不成就是读不成
        return None
    return round(max(0.0, (reading.wall - began).total_seconds()), 3)


def _timer_cell(row: Any, entry: Any, reading: Any) -> dict[str, Any]:
    """一条计时器的格子：purpose / 等谁 / 已等待 / 还剩多久 / 状态。

    "已等待"取 `Timer.waited_seconds`（登记到现在，或到已到点的时刻）—— 那才是
    "它等了多久"。同一行上的 `elapsed_sec` 不是这个意思：它是程序计时器的进程耗时
    （`clock.Timer.elapsed_sec`），拿它当"已等待"会让一台跑了两小时的程序看起来像
    "等了两个小时的表"。等谁那一格只从 `clock.waiting_on_text` 取值（唯一读口）。
    """
    from .. import clock as CLK

    tid = str((row or {}).get("id") or "")
    kind = str((row or {}).get("kind") or "")
    cell = {
        "timer_id": tid, "kind": kind,
        "purpose": str((row or {}).get("purpose") or ""),
        "purpose_missing": False,
        "waiting_on_text": "", "wait_for": "",
        "waited_sec": None, "due_in_sec": None,
        "state": "", "park_state": str((row or {}).get("park_state") or ""),
        "to": str((row or {}).get("to") or ""),
    }
    if entry is None:
        return cell
    cell["purpose"] = CLK.purpose_of(entry) or cell["purpose"]
    cell["purpose_missing"] = bool(getattr(entry, "purpose_missing", False))
    cell["waiting_on_text"] = CLK.waiting_on_text(getattr(entry, "waiting_on", {}) or {})
    cell["wait_for"] = str(getattr(entry, "wait_for", "") or "")
    cell["state"] = str(getattr(entry, "state", "") or "")
    if kind == "periodic":
        # 周期性巡查没有"等谁"那一格（它等的是下一拍），"已等待"是它起表到现在。
        cell["waited_sec"] = entry.elapsed_sec(reading)
        cell["due_in_sec"] = entry.remaining_sec(reading)
    else:
        cell["waited_sec"] = entry.waited_seconds(reading)
        cell["due_in_sec"] = entry.remaining_seconds(reading)
    return cell


def _timers_cell(clock: Any, code: str, index: Any, reading: Any,
                 problem: str = "") -> dict[str, Any]:
    """这个代理名下还挂在时钟上的每一条（分组读 `clock_waiters`，逐条读全行）。"""
    if not clock.get("checked"):
        return {"checked": False, "count": 0, "rows": [],
                "reason": (str(clock.get("reason") or problem)
                           or "时钟读不成 ⇒ 它挂着什么判不了（不是『没有计时器』）")}
    light = list((clock.get("by_task") or {}).get(str(code or "")) or ())
    rows = [_timer_cell(row, (index or {}).get(str((row or {}).get("id") or "")), reading)
            for row in light]
    return {"checked": True, "count": len(rows), "rows": rows, "reason": ""}


def _relay_reading(cond: Any) -> tuple[list[dict[str, Any]], str]:
    """转发台账（`out/secretary/relay.jsonl`）的全部行（`kind` 由读侧自己分）。

    它同时也是巡查结论的落痕所在（"同一本账"）：M 说过「过」这件事与"指导走到第几跳"
    对着一张台账读得起来。读不成 ⇒ `([], 原因)`，调用方在三态里说清。
    """
    from .. import secretary as SEC

    root = str(getattr(getattr(cond, "store", None), "root", "") or "")
    if not root:
        return [], "没有工作区根 ⇒ 转发台账读不到"
    path = SEC.relay_path(root)
    if not path.is_file():
        return [], ""
    rows: list[dict[str, Any]] = []
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            text = line.strip()
            if not text:
                continue
            try:
                got = json.loads(text)
            except Exception:  # noqa: BLE001 —— 半行 JSON 不算一整行
                continue
            if isinstance(got, Mapping):
                rows.append(dict(got))
    except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"
        return [], f"转发台账读不成（{type(exc).__name__}: {exc}）"
    return rows, ""


def _last_guidance(rows: Any, code: str) -> dict[str, Any]:
    """这一支最近一次收到的 M 的指导（正文只到链尾 ⇒ 只认 `mode="deliver"` 那一跳）。

    为什么要这一格：没有它，M 每一轮都会把同一句指导重发一遍（"我看不出说过没有"）。
    三态：读不到台账时由调用方把 `checked` 置假；这里只回答"账上有没有、是谁"。
    """
    want = str(code or "")
    best: dict[str, Any] | None = None
    for row in rows:
        if str((row or {}).get("kind") or "") != "relay_hop":
            continue
        chain = [str(x) for x in ((row or {}).get("chain") or ())]
        if not chain or chain[-1] != want:
            continue
        if str((row or {}).get("mode") or "") != "deliver":
            continue
        if best is None or str(row.get("at") or "") >= str(best.get("at") or ""):
            best = dict(row)
    if best is None:
        return {"checked": True, "relay_id": "", "at": "", "text": "", "hops": 0,
                "delivered_to": [], "item_id": "",
                "reason": "账上没有一条以它收尾的指导 ⇒ 它没收到过 M 的指导"}
    rid = str(best.get("relay_id") or "")
    hops = sum(1 for row in rows
               if str((row or {}).get("kind") or "") == "relay_hop"
               and str((row or {}).get("relay_id") or "") == rid)
    chain = [str(x) for x in (best.get("chain") or ())]
    return {"checked": True, "relay_id": rid, "at": str(best.get("at") or ""),
            "text": "", "hops": int(hops), "delivered_to": chain[-1:],
            "item_id": str(best.get("item_id") or ""), "reason": ""}


def _read_agents(cond: Any) -> tuple[list[dict[str, Any]], str]:
    """代理行（`kind` 空的行）。三态：读不成 ⇒ `(空, 原因)`，调用方折成 `checked=False`。"""
    try:
        return [dict(r) for r in cond.agent_rows()], ""
    except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"
        return [], f"tasks 台账读不成（{type(exc).__name__}: {exc}）"


def _tree_nodes(codes: Any, children: Any, by_code: Any, live: Any,
                names: Any, states: Any) -> list[dict[str, Any]]:
    """名册树（带绝对编码）：M 从这里挑合法的号。`children` 的键是父的编号。"""
    def node(code: str) -> dict[str, Any]:
        row = by_code.get(code) or {}
        state = str((states.get(code) or {}).get("state") or AGENT_STATE_UNKNOWN)
        return {"code": code,
                "name": str((names or {}).get(code) or ""),
                "role": str(row.get("role") or ""),
                "state": state,
                "state_label": str((states.get(code) or {}).get("state_label") or ""),
                "active": bool(code in live),
                "legal": bool(code in live),
                "children": [node(k) for k in sorted(str(x) for x in (children.get(code) or ()))]}

    return [node(str(c)) for c in codes]


def _pending_items_cell(cond: Any, code: str, row: Mapping[str, Any]) -> dict[str, Any]:
    """这个子代理相关的未收口 pending 项（唯一读数 open_items_of + open_items_for 的并集）。

    两个来源都是既有实现：
      - open_items_of(code)：挂在它名下（父台账号/收件实例）的未消项；
      - open_items_for(role, instance)：按收件地址投给这个角色/实例的未消项（例如
        b-register@ 这类 parent_task_id 为空、按角色地址等的义务）。
    同一条按 task_id 去重，via 记来自哪一格；读不成是 checked=False 不是空列表。
    """
    role = str(row.get("role") or "")
    instance = str(row.get("instance") or "")
    try:
        owned = [dict(r) for r in cond.open_items_of(code)]
        addressed = [dict(r) for r in cond.open_items_for(role, instance)]
    except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"
        return {"checked": False, "count": 0, "items": [],
                "reason": f"pending 项读不成（{type(exc).__name__}: {exc}）"}
    seen: set[str] = set()
    items: list[dict[str, Any]] = []
    for via, rows in (("owned", owned), ("addressed", addressed)):
        for r in rows:
            tid = str(r.get("task_id") or "")
            if not tid or tid in seen:
                continue
            if str(r.get("item_state") or "") == "done":
                continue
            seen.add(tid)
            items.append({
                "id": tid, "kind": str(r.get("kind") or ""),
                "expects": str(r.get("expects") or ""),
                "subject": _clip(r.get("detail")),
                "item_state": str(r.get("item_state") or ""),
                "item_close": str(r.get("item_close") or ""),
                "called_by": str(r.get("called_by") or ""),
                "parent_task_id": r.get("parent_task_id") or None,
                "role": str(r.get("role") or ""),
                "instance": str(r.get("instance") or ""),
                "via": via,
            })
    items.sort(key=lambda x: str(x.get("id") or ""))
    return {"checked": True, "count": len(items), "items": items, "reason": ""}



def _patrol_reading(cond: Any, *, here: str = "") -> dict[str, Any]:
    """一次拿全：活跃子代理（按名册深度优先）逐条的每一格。三件工具共用这一份实现。

    返回：`checked` / `root` / `count` / `order` / `by_state` / `items` / `anomalies` /
    `clock` / `reason`，另有两格内部读数 `tree`（名册树）与 `legal_codes`（合法号）。

    `checked` = 台账与时钟都读成了。台账读不成 ⇒ 一条都不列（谁存在都不知道）；
    时钟读不成 ⇒ 该列的一条不少，但每一条的 `state` 都是 `unknown` —— 这两种"读不成"
    都不许折成"没有活跃子代理"。
    """
    out: dict[str, Any] = {
        "checked": False, "root": "", "count": 0, "order": [],
        "by_state": state_counts([]), "items": [], "anomalies": [],
        "clock": {"checked": False, "count": 0, "reason": ""},
        "own_pending": {"checked": False, "count": 0, "items": [], "reason": ""},
        "legal_codes": [], "legal_total": 0, "tree": [], "states": {}, "reason": "",
    }
    rows, problem = _read_agents(cond)
    if problem:
        out["reason"] = problem + " ⇒ 谁是活跃子代理判不了（不是『一个都没有』）"
        return out
    from .. import secretary as SEC

    children, tops, orphans = _agent_forest(rows)
    roots = list(tops) + [x for x in orphans if x not in tops]
    order_all = _dfs_codes(children, roots)
    by_code = {str(r.get("task_id") or ""): dict(r) for r in rows}
    root = str(here or "")
    if root not in by_code:
        root = str(roots[0]) if roots else ""
    # 2026-12-20（MPATROL2）：M 自己的 pending 也要在轮询里读得到。旧读数只遍历 live
    # 子代理（items），M 的 10 条未消项（含 S5）在 patrol 里完全不可见；这里用与
    # 每子 pending 同一个 `_pending_items_cell`，对 root 取 owned ∪ addressed。
    out["own_pending"] = _pending_items_cell(
        cond, root, by_code.get(root) or {}) if root else {
            "checked": True, "count": 0, "items": [], "reason": ""}
    root_dir = str(getattr(getattr(cond, "store", None), "root", "") or ".")
    clock = clock_waiters(root_dir)
    out["clock"] = {"checked": bool(clock.get("checked")),
                    "count": int(clock.get("count") or 0),
                    "reason": str(clock.get("reason") or "")}
    states = _state_cells(cond, rows, clock)
    out["states"] = {str(k): str(v.get("state") or AGENT_STATE_UNKNOWN)
                     for k, v in states.items()}
    names, name_problem = _roster_names(cond, rows)
    relay_rows, relay_problem = _relay_reading(cond)
    timer_index: dict[str, Any] = {}
    timer_problem = ""
    reading = None
    try:
        from .. import clock as CLK

        bucket = CLK.book(root_dir)
        reading = CLK.now()
        for timer in bucket.all():
            timer_index[str(getattr(timer, "timer_id", "") or "")] = timer
        for periodic in bucket.all_periodics():
            timer_index[str(getattr(periodic, "periodic_id", "") or "")] = periodic
    except Exception as exc:  # noqa: BLE001 —— 读不成时逐条计时器只剩分组那一层的读数
        timer_problem = f"时钟簿记逐条读不成（{type(exc).__name__}: {exc}）"
    # 「活跃子代理 ⇒ 必有一条等它的计时器」：父那一侧已有读数，直接复用（不另写一遍）。
    unwaited: set[str] = set()
    invariant_problems: list[str] = []
    for pid in sorted({str((by_code.get(c) or {}).get("parent_task_id") or "")
                       for c in order_all
                       if str((states.get(c) or {}).get("state") or "")
                       in ACTIVE_AGENT_STATES}):
        if not pid or pid not in by_code:
            continue
        try:
            got = cond.child_wait_invariant(pid)
        except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"
            invariant_problems.append(f"{pid} 的等子不变量读不成（{type(exc).__name__}: {exc}）")
            continue
        if not got.get("checked"):
            invariant_problems.append(str(got.get("reason") or f"{pid} 的等子不变量没查成"))
            continue
        unwaited.update(str(x) for x in (got.get("unwaited") or ()))
        invariant_problems.extend(str(x) for x in (got.get("problems") or ()))
    live = [c for c in order_all if SEC.is_live_agent(by_code.get(c) or {})]
    # 两格（MPATROL1）共用这一份会话读数：一次巡查只读一遍盘；读不成时两格都是
    # `checked=False`（"没查成"不是"没有拒绝 / 没有未消费"）。
    records, records_ok, records_reason = _session_patrol_reading(cond)
    try:
        by_id = {str(k): dict(v) for k, v in (cond._tasks_by_id() or {}).items()}
    except Exception:  # noqa: BLE001 —— 台账读不成时两格各自报"没查成"
        by_id = {}
    items: list[dict[str, Any]] = []
    for code in live:
        row = by_code.get(code) or {}
        cell = states.get(code) or {}
        state = str(cell.get("state") or AGENT_STATE_UNKNOWN)
        board = _board_cell(cond, code, by_task_id=str(here or ""))
        pending = _pending_items_cell(cond, code, row)
        timers = _timers_cell(clock, code, timer_index, reading, timer_problem)
        guidance = _last_guidance(relay_rows, code)
        # ① 最近一次被拒 / ② 已落定、产出没被消费（两格读同一份 `records`）。
        rejection, unconsumed = _agent_cells(
            records, by_id, code=code, role=str(row.get("role") or ""),
            records_ok=records_ok, records_reason=records_reason)
        if relay_problem:
            guidance["checked"] = False
            guidance["reason"] = relay_problem
        elif str(guidance.get("item_id") or ""):
            got_item = None
            try:
                got_item = cond._task(str(guidance["item_id"]))
            except Exception:  # noqa: BLE001 —— 读不到正文不影响"有没有收到过"
                got_item = None
            if isinstance(got_item, Mapping):
                guidance["text"] = _clip(got_item.get("detail"))
        notes: list[str] = []
        if state == AGENT_STATE_UNKNOWN:
            notes.append("三态读不成（"
                         f"{str(cell.get('reason') or '没查成')}）⇒ 不许折成在飞或待机")
        if state == AGENT_STATE_SILENT:
            notes.append(f"台账还是 {str(row.get('status') or '?')}，三态却是静默"
                         f"（{str(cell.get('reason') or '它已无事可做')}）⇒ 交完差就该销号")
        if code in unwaited:
            notes.append("在飞却没有等它的计时器"
                         "（`child_wait_invariant`：活跃子代理 ⇒ 必有一条等它的计时器）")
        if not timers.get("checked"):
            notes.append("它挂着什么判不了（" + str(timers.get("reason") or "时钟读不成") + "）")
        else:
            dry = [str(r.get("timer_id") or "") for r in (timers.get("rows") or ())
                   if r.get("purpose_missing")]
            if dry:
                notes.append(f"{len(dry)} 条计时器没写目的（{'、'.join(dry[:3])}）"
                             "⇒ 到点那条报醒里没有目的可念（补一句走 `clock.timer_purpose`）")
        if state == AGENT_STATE_FLYING and cell.get("stalled") is True:
            notes.append("疑似停滞：" + str(cell.get("stalled_reason") or ""))
        if not board.get("checked"):
            notes.append("板读不成 ⇒ 它名下还有没有没做完的项判不了")
        if not pending.get("checked"):
            notes.append("它相关的 pending 项读不成（" + str(pending.get("reason") or "没查成") + "）")
        if not rejection.get("checked"):
            notes.append("最近一次被拒判不了（" + str(rejection.get("reason") or "步骤读不成") + "）")
        if not unconsumed.get("checked"):
            notes.append("它名下有没有未消费的子产出判不了（"
                         + str(unconsumed.get("reason") or "会话读不成") + "）")
        chain = list(cond.chain_of(code, rows=rows))
        items.append({
            "code": code,
            "chain": chain,
            "chain_text": Conductor.chain_text(chain),
            "name": str(names.get(code) or ""),
            "role": str(row.get("role") or ""),
            "state": state,
            "state_label": str(cell.get("state_label") or ""),
            "state_reason": str(cell.get("reason") or ""),
            "status": str(row.get("status") or ""),
            "doing": _doing_cell(row, clock, rejection),
            "board": board,
            "pending": pending,
            "timers": timers,
            "last_guidance": guidance,
            "unconsumed": unconsumed,
            "notes": notes,
            "legal": True,
        })
    order = [str(i["code"]) for i in items]
    anomalies: list[str] = []
    if not clock.get("checked"):
        anomalies.append("时钟读不成（" + str(clock.get("reason") or "没查成")
                         + "）⇒ 每一条的三态都是 unknown")
    anomalies.extend(invariant_problems)
    if name_problem:
        anomalies.append(name_problem)
    if relay_problem:
        anomalies.append(relay_problem)
    if timer_problem:
        anomalies.append(timer_problem)
    if orphans:
        anomalies.append(f"{len(orphans)} 行代理的父不在台账里"
                         f"（{'、'.join(orphans[:5])}）⇒ 那一支的链断在这里，"
                         "已按新的根继续遍历")
    unknown = [i["code"] for i in items if i["state"] == AGENT_STATE_UNKNOWN]
    if unknown:
        anomalies.append(f"{len(unknown)} 个活跃子代理的三态读不成（unknown）："
                         + "、".join(unknown[:5]))
    silent = [i["code"] for i in items if i["state"] == AGENT_STATE_SILENT]
    if silent:
        anomalies.append(f"{len(silent)} 个活跃子代理已经静默（交完差）却还占着台账那一行："
                         + "、".join(silent[:5]) + " ⇒ 该销号就销")
    # 两格（MPATROL1）的巡查句（实现 `_cell_anomalies`）：读数是格，句子是让 M 一眼看见。
    anomalies.extend(_cell_anomalies(items))
    out.update(checked=bool(clock.get("checked")), root=root, items=items, order=order,
               count=len(items), legal_codes=list(order), legal_total=len(items),
               by_state=state_counts(i["state"] for i in items),
               tree=_tree_nodes(roots, children, by_code, set(live), names, states),
               anomalies=anomalies,
               reason="" if clock.get("checked") else str(clock.get("reason") or "时钟读不成"))
    return out


def _legal_code(reading: Mapping[str, Any], code: str) -> bool:
    """这个号合不合法：它就是巡查列表里的那一个（"合法 = 它此刻在活跃列表里"）。

    为什么"合法"不由台账决定：台账里还有已收工的行（终态），那些号不是 M 此刻能
    审阅的对象 —— 把它们算成合法会让 `patrol_verdict` 对着一行死号说「过」。
    """
    want = str(code or "")
    return bool(want) and want in [str(i.get("code") or "")
                                   for i in (reading.get("items") or ())]


def _refusal_reading(reading: Mapping[str, Any], code: str) -> tuple[str, str, str, str]:
    """非法号的三格：`(拒绝码, 原因, 它此刻的状态, 状态标签)`。

    两档分开（改前那种"只说号不对"会让 M 不知道该放弃还是该等它收工）：
    - 台账里没有这一行 ⇒ `not_in_roster`；
    - 台账里有、但它不活跃（已收工 / 已销号）⇒ `not_active`，并点明它在哪一档。
    """
    want = str(code or "")
    if not want:
        return "bad_code", "没给绝对编码（`code` 是必填的）", "", ""
    state = str((reading.get("states") or {}).get(want) or "")
    legal = [str(i.get("code") or "") for i in (reading.get("items") or ())]
    shown = legal[:LEGAL_CODES_LIMIT]
    if shown:
        tail = f"合法的号（共 {len(legal)} 个）：{'、'.join(shown)}"
        if len(legal) > LEGAL_CODES_LIMIT:
            tail += "…"
    else:
        tail = "此刻一个活跃子代理都没有（不是『号都不合法』，是没有可审阅的对象）"
    if not state:
        return ("not_in_roster",
                f"{want!r} 不在台账里 ⇒ 它不是任何一次召唤的台账号。{tail}", "", "")
    label = str(AGENT_STATE_LABELS.get(state, ""))
    return ("not_active",
            f"{want} 此刻不活跃（{label or state}）⇒ 它不是巡查的对象（在飞 / 待机才审）。{tail}",
            state, label)


def _patrol_codes(codes: Any) -> list[str] | None:
    """`codes` 参数 → 去重后的号名单；`None` = 不是批量形态（退回单码那一支）。

    三态：`None` = 模型没给 `codes`（单码形态，漏没漏判不了）；`[]` = 给了但一个号都读不出
    （形状不对 / 空表 ⇒ 调用方按 `bad_code` 受控拒，不许折成"这一轮什么都没漏"）。

    收 `str` 也算一个号：模型把 `codes` 写成字符串是"同一个意思的另一种写法"，
    为它整笔拒掉没有收益（与 `_legal_code` 的"合法 = 它在活跃列表里"同一条宽容口径）。
    """
    if codes is None:
        return None
    if isinstance(codes, str):
        raw: list[Any] = [codes]
    elif isinstance(codes, (list, tuple, set, frozenset)):
        raw = list(codes)
    else:
        return []
    out: list[str] = []
    for item in raw:
        want = str(item or "").strip()
        if want and want not in out:
            out.append(want)
    return out


def _write_verdict_trace(cond: Any, record: Mapping[str, Any]) -> tuple[bool, str]:
    """巡查结论的落痕：与转发台账同一本账（`out/secretary/relay.jsonl`，`kind` 分开）。

    为什么不另开一个文件：业主 2026-10-27 要的是"『巡过、给过结论』与『指导走到哪一跳』
    对着一张台账读"，两本账就又要对时间。追加走秘书那一侧唯一的追加口
    （`secretary.append_jsonl`：进程内锁 + 跨进程 filelock + 锁内发号）。
    """
    from .. import secretary as SEC

    root = str(getattr(getattr(cond, "store", None), "root", "") or "")
    if not root:
        return False, "没有工作区根 ⇒ 落痕没地方写（这一趟的『巡过了』没有账）"
    try:
        wrote, problem = SEC.append_jsonl(SEC.relay_path(root), dict(record))
    except Exception as exc:  # noqa: BLE001 —— 写不成要如实报
        return False, f"{type(exc).__name__}: {exc}"
    return bool(wrote), str(problem or "")


def _verdict_trace_record(reading: Mapping[str, Any], *, code: str, verdict: str,
                          item: Mapping[str, Any], receipt: Mapping[str, Any],
                          status: str, text: str) -> dict[str, Any]:
    """一行巡查结论（`kind=patrol_verdict`）：过 / 指导、给谁、链、以及回执那一笔。"""
    return {"kind": PATROL_TRACE_KIND, "verdict": str(verdict), "code": str(code),
            "status": str(status), "at": _now_iso(),
            "chain": list(item.get("chain") or ()),
            "chain_text": str(item.get("chain_text") or ""),
            "state": str(item.get("state") or ""),
            "role": str(item.get("role") or ""),
            "name": str(item.get("name") or ""),
            "relay_id": str(receipt.get("relay_id") or ""),
            "delivered_to": list(receipt.get("delivered_to") or ()),
            "hops": len(list(receipt.get("hops") or ())),
            "item_id": str(receipt.get("item_id") or ""),
            "text": str(text or "")}


def _patrol_round_fold(data: dict[str, Any], rows: list[dict[str, Any]],
                       got: Mapping[str, Any], *, single: bool) -> None:
    """把逐号读数折成顶层：单码形态逐字同形 / 批量形态判漏号并给聚合结论。

    为什么单独一个函数：单码那一支要"顶层与改前逐字同形"（老读者不受影响），
    批量那一支要"漏号 ⇒ incomplete"；两套口径共用同一份 `rows`，折在这里只搬不改 ——
    `conductor_patrol_verdict` 因此回到 200 行以内（判据只看读数，不看住哪一行）。
    """
    data["results"] = rows
    data["verdicts"] = {str(r["code"]): str(r["status"]) for r in rows}
    data["trace"] = all(bool(r["trace"]) for r in rows)
    data["trace_problem"] = next((str(r["trace_problem"]) for r in rows
                                  if str(r["trace_problem"] or "")), "")
    if single:
        # 单码形态：顶层那几格与改前逐字同形（老读者不受影响）。
        row = rows[0]
        data.update({k: v for k, v in row.items() if k != "code"})
        data["code"] = row["code"]
        data["ok"] = bool(row["status"] in ("passed", "delivered"))
        return
    # ---- 批量形态：漏号判据 + 聚合读数
    covered = {str(r["code"]) for r in rows}
    data["missing_checked"] = True
    data["missing"] = [str(c_) for c_ in (got.get("legal_codes") or ())
                       if str(c_) not in covered]
    statuses = [str(r["status"]) for r in rows]
    if "refused" in statuses:
        data["status"] = "refused"
    elif data["missing"]:
        # 「漏掉任何一个活跃号都算没做完」：漏号不是"部分成功"，是这一轮没收口。
        data["status"] = "incomplete"
    elif "unknown" in statuses:
        data["status"] = "unknown"
    elif "delivered" in statuses:
        data["status"] = "delivered"
    else:
        data["status"] = "passed"
    data["refused"] = next((str(r["refused"]) for r in rows if str(r["refused"] or "")), "")
    data["error"] = next((str(r["error"]) for r in rows if str(r["error"] or "")), "")
    if data["missing"]:
        data["reason"] = (f"这一轮漏了 {len(data['missing'])} 个活跃号："
                          f"{'、'.join(data['missing'][:8])} ⇒ 按轮查的 SOP，"
                          "漏掉任何一个活跃号都算没做完（补一轮把 `missing` 里的号交全）")
    elif data["status"] == "refused":
        data["reason"] = next((str(r["reason"]) for r in rows
                               if str(r["status"]) == "refused" and str(r["reason"])), "")
    data["ok"] = bool(data["status"] in ("passed", "delivered"))


def _now_iso() -> str:
    """落痕的时间戳（与秘书台账同一套写法、同一口径）。"""
    from .. import secretary as SEC

    return str(SEC._now_iso())


#: 巡查的「指导意见」走的就是 `conductor.guide` 那一条实现（不另写一份投递）。
#: 为什么留一个模块级别名：判据要把"第二条投递路"注进来，证明它真的接在秘书链上。
_guide_handler = conductor_guide


@tool(
    "conductor.patrol",
    '一次拿全每个活跃子代理（在飞 / 待机 / 未读到）的状态：编码、在执行的任务、看板、计时器、最近一次指导与异常清单。读不成 checked=false',
    {"type": "object", "properties": {}, "required": [], "additionalProperties": False},
    side_effect="read",
    roles=("M",),
       returns=("{'checked','root','count','order','by_state','items','anomalies','clock','reason','own_pending'}"
                "；own_pending 是 M 自己相关的未收口 pending 项 {checked,count,items,reason}（与子项 pending 同形，"
                "items 每项含 id/kind/expects/subject/item_state/via/role/instance）；items 必填前提之外不改变原形状。"
                "；items 里每一项是 {code, chain, chain_text, name, role, state, state_label,"
             " state_reason, status, doing, board, timers, last_guidance, unconsumed, notes}；"
             "doing 是 {task, action, step, step_at, stalled_sec, last_rejection, source}；"
             "last_rejection 是 {checked, found, count, streak, at, step, tool, kind, why,"
             " reason}（最近一次失败/受控拒；`streak` = 末尾连着被拒几步）；board 是 {checked,"
             " in_progress_id, in_progress_reason, child_open_count, items}（`child_open_count`"
             " 量的是这一个子代理名下未完成的真板项件数）；timers 是 {checked,"
             " count, rows, reason}，rows 每项 {timer_id, kind, purpose, purpose_missing,"
             " waiting_on_text, wait_for, waited_sec, due_in_sec, state, park_state, to}；"
             "last_guidance 是 {checked, relay_id, at, text, hops, delivered_to, item_id,"
             " reason}；unconsumed 是 {checked, count, items, reason}，items 每项 "
             "{task_id, role, output, kind, settled_at, waited_sec}"),
    scenario='巡视一圈、准备对每个子代理下结论时用它；盯一个用 review_child',
    example='巡一圈：回 items 与 anomalies；之后对每个下 pass 或 guide',
    example_code='conductor.patrol()',
)
def conductor_patrol(_conductor: Any) -> ToolResult:
    """工具体：全部活跃子代理一次拿全（实现只有 `_patrol_reading` 一份）。"""
    try:
        c = _conductor()
    except Exception as exc:  # noqa: BLE001 —— 没有主控句柄时如实报，不假装查过
        return fail(f"没有主控句柄（{type(exc).__name__}: {exc}）⇒ 本次没查成",
                    kind="no_conductor", checked=False)
    got = _patrol_reading(c, here=str(current_task_id() or ""))
    anomalies = list(got.get("anomalies") or ())
    research = _research_reading(getattr(c, "store", None))
    line = _research_anomaly_line(research)
    if line:
        anomalies.append(line)
    return ok({
        "checked": bool(got.get("checked")),
        "root": str(got.get("root") or ""),
        "count": int(got.get("count") or 0),
        "order": list(got.get("order") or ()),
        "by_state": dict(got.get("by_state") or {}),
           "items": [dict(i) for i in (got.get("items") or ())],
           "anomalies": anomalies,
           "clock": dict(got.get("clock") or {}),
           "own_pending": dict(got.get("own_pending") or {}),
           "reason": str(got.get("reason") or ""),
       })


# TOOLFACE-CLEAN（业主 2026-11-22：实现只留在代码注释里）
# 原文（旧 summary）：「返回 conductor.patrol 里那一项的全部信息（同一份实现）」。两个入口共用同一个读函数（同一份实现）是内部事实；模型面只留「它给同一份信息 + 名册树」。
# 判据：`tests/test_tool_face_three_segments.py` 钉住这条 needle（'同一份实现'）
# 仍在注释里、且不在模型可见面上。
@tool(
    "conductor.review_child",
    '细看一个活跃子代理：给绝对编码，回巡视里那一项的全部信息，外加整棵名册树（从里面挑号）；号不合法 ⇒ 拒并点名合法号',
    {"type": "object",
     "properties": {"code": {"type": "string", "minLength": 1, "maxLength": 64,
                             "description": "绝对编码（如 `t-000007`），从 `tree` 或 `legal_codes` 里挑"}},
     "required": ["code"], "additionalProperties": False},
    side_effect="read",
    roles=("M",),
       returns=("{'checked','ok','legal','code','item','tree','own_pending','refused','reason','legal_codes',"
                "'legal_total','target_state','target_state_label'}；item 的形状与 "
                "`conductor.patrol` 的 items 里那一项逐键相同（不合法时是空表）；"
                "own_pending 与 patrol 的同名格相同"),
    scenario='要盯某一个子代理时用它；看全部用 patrol',
    example='细看 t-NNNNNN：回 item 与 tree；它不活跃时报 not_active',
    example_code='conductor.review_child(code="t-NNNNNN")',
)
def conductor_review_child(_conductor: Any, *, code: str) -> ToolResult:
    """工具体：一个号 + 名册树（与 `conductor.patrol` 共用 `_patrol_reading`）。"""
    want = str(code or "").strip()
    try:
        c = _conductor()
    except Exception as exc:  # noqa: BLE001
        return fail(f"没有主控句柄（{type(exc).__name__}: {exc}）⇒ 本次没查成",
                    kind="no_conductor", checked=False)
    got = _patrol_reading(c, here=str(current_task_id() or ""))
    legal = bool(got.get("checked")) and _legal_code(got, want)
    item: dict[str, Any] = {}
    refused, reason, target_state, target_label = "", "", "", ""
    if not got.get("checked"):
        refused = "unknown"
        reason = (str(got.get("reason") or "读不成")
                  + " ⇒ 这个号合不合法判不了（不是『号不合法』）")
    elif not legal:
        refused, reason, target_state, target_label = _refusal_reading(got, want)
    else:
        item = next((dict(i) for i in (got.get("items") or ())
                     if str(i.get("code") or "") == want), {})
    return ok({
        "checked": bool(got.get("checked")),
        "ok": bool(legal),
        "legal": bool(legal),
           "code": want,
           "item": item,
           "tree": [dict(n) for n in (got.get("tree") or ())],
           "own_pending": dict(got.get("own_pending") or {}),
           "refused": refused,
        "reason": reason,
        "legal_codes": list(got.get("legal_codes") or ())[:LEGAL_CODES_LIMIT],
        "legal_total": int(got.get("legal_total") or 0),
        "target_state": target_state,
        "target_state_label": target_label,
    })


@tool(
    "conductor.patrol_verdict",
    '对一个或一批活跃子代理下结论：pass / guide（text 必填）；guide 沿链转发、只到链尾。号不合法/不活跃 ⇒ 拒；一轮用 `codes` 一次交全，`missing` 点名漏号',
    {"type": "object",
     "properties": {
         "code": {"type": "string", "minLength": 1, "maxLength": 64,
                  "description": "绝对编码（如 `t-000007`）；与 `codes` 二选一"},
         "codes": {"type": "array", "items": {"type": "string", "minLength": 1, "maxLength": 64},
                   "maxItems": 200,
                   "description": "一次给一轮：这一轮要下结论的号全集（如 patrol 的 legal_codes）。"
                                  "与 `code` 二选一；回执里的 `missing` 点名本轮漏掉的活跃号"},
         "verdict": {"type": "string", "enum": ["pass", "guide"],
                     "description": "pass = 过；guide = 给指导意见（要 text）"},
         "text": {"type": "string", "maxLength": 800,
                  "description": "指导正文（guide 时必填；只有链尾那一个代理读得到）"},
     },
     "required": ["verdict"], "additionalProperties": False},
    side_effect="write_local",
    roles=("M",),
    returns=("{'checked','ok','status','verdict','code','codes','verdicts','missing',"
             "'missing_checked','results','state','target_state',"
             "'target_state_label','refused','reason','error','chain','chain_text',"
             "'delivered_to','hops','item_id','relay_id','trace','trace_problem',"
             "'legal_codes','legal_total','text'}；status 是 passed / delivered / refused / "
             "incomplete / unknown 之一；单码形态下 `code` / `state` / `chain` … 与逐号那一条"
             "同形，批量形态下它们在 `results` 里逐号列；`verdicts` 是 {号: status}，"
             "`missing` 是这一轮漏掉的号（`missing_checked=false` = 单码形态，漏没漏判不了）"),
    scenario='巡完之后逐个子代理收口；只说「过」也要落这一条；一轮用 codes 一次给全',
    example='给 t-NNNNNN 一条指导意见：回 status=delivered 与 relay_id',
    example_code='conductor.patrol_verdict(codes=["<台账号>","<台账号>"], verdict="pass")',
)
def conductor_patrol_verdict(_conductor: Any, store: Any, *, verdict: str,
                             code: str = "", text: str = "",
                             codes: Any = None) -> ToolResult:
    """工具体：过 / 指导意见（投递只有 `conductor.guide` 一份实现）。

    ## 两种形态：单码（兼容）与一批一次（PATROL-ROUND，2026-12-02）

    `code="t-…"` 是原来的形态，逐字节保持不改。`codes=["t-…", …]` 是给**一轮轮查**用的：
    一轮 N 个活跃号本来就是同一个动作（SOP 逐字要求"对每一个活跃子代理给结论"），
    而按号逐个发就是 N 步 —— 真机 `projects/paper-rewrite-3` 里 47 步有 32 步是这一个工具，
    其中 5 个号早就死了（`not_active`）、8 条 pass 除了一行 append-only 什么都没改。

    批量形态回答三件事：① `verdicts`（逐号 status）；② `results`（逐号完整读数，
    与单码形态那一份同形）；③ `missing` —— **这一轮漏掉的活跃号**。SOP 那句
    「那一轮里漏掉任何一个活跃号都算没做完」从此是判据而不是一句正文：
    `missing` 非空 ⇒ 聚合 `status="incomplete"`（不 ok），且框架会把它接进
    同一拒因通道（`_refusal_key` 第 6 档）。

    三态：单码形态 `missing_checked=False`（这一趟没有"一轮"的概念，漏没漏判不了），
    不许把它折成 `missing=[]`（"没漏"）—— 这两件事下一步该做的正好相反。

    ## 落痕

    每个号各写一行 `out/secretary/relay.jsonl`（`kind=patrol_verdict`）：
    批量 ≠ 少写。`trace` 是"每一条都写成了"，任一条没写成 ⇒ `trace=False` 且
    `trace_problem` 点名。
    """
    kind = str(verdict or "").strip()
    body = str(text or "").strip()
    single = str(code or "").strip()
    batch = _patrol_codes(codes)
    data: dict[str, Any] = {
        "checked": False, "ok": False, "status": "unknown", "verdict": kind,
        "code": single, "codes": [], "verdicts": {}, "missing": [],
        "missing_checked": False, "results": [],
        "state": "", "target_state": "", "target_state_label": "",
        "refused": "", "reason": "", "error": "", "chain": [], "chain_text": "",
        "delivered_to": [], "hops": [], "item_id": "", "relay_id": "",
        "trace": False, "trace_problem": "", "legal_codes": [], "legal_total": 0,
        "text": body,
    }

    def _done() -> ToolResult:
        """唯一的出口：所有分支共用同一套键（`returns=` 声明的是这一套）。"""
        return ok({
            "checked": bool(data.get("checked")),
            "ok": bool(data.get("ok")),
            "status": str(data.get("status") or "unknown"),
            "verdict": str(data.get("verdict") or ""),
            "code": str(data.get("code") or ""),
            "codes": list(data.get("codes") or ()),
            "verdicts": dict(data.get("verdicts") or {}),
            "missing": list(data.get("missing") or ()),
            "missing_checked": bool(data.get("missing_checked")),
            "results": [dict(r) for r in (data.get("results") or ())],
            "state": str(data.get("state") or ""),
            "target_state": str(data.get("target_state") or ""),
            "target_state_label": str(data.get("target_state_label") or ""),
            "refused": str(data.get("refused") or ""),
            "reason": str(data.get("reason") or ""),
            "error": str(data.get("error") or ""),
            "chain": list(data.get("chain") or ()),
            "chain_text": str(data.get("chain_text") or ""),
            "delivered_to": list(data.get("delivered_to") or ()),
            "hops": [dict(h) for h in (data.get("hops") or ())],
            "item_id": str(data.get("item_id") or ""),
            "relay_id": str(data.get("relay_id") or ""),
            "trace": bool(data.get("trace")),
            "trace_problem": str(data.get("trace_problem") or ""),
            "legal_codes": list(data.get("legal_codes") or ()),
            "legal_total": int(data.get("legal_total") or 0),
            "text": str(data.get("text") or ""),
        })

    if batch is not None and single:
        # 两种形态同时给 ⇒ 判不了模型想要哪一种，退回受控拒（不猜）。
        data.update(status="refused", refused="bad_code", checked=True,
                    reason="`code` 与 `codes` 只能给一个：单号用 `code`，一轮用 `codes`")
        return _done()
    wanted: list[str] = list(batch) if batch is not None else ([single] if single else [])
    if not wanted:
        data.update(status="refused", refused="bad_code", checked=True,
                    reason="要给 `code`（一个号）或 `codes`（这一轮的全部号）")
        return _done()
    if kind not in PATROL_VERDICTS:
        data.update(status="refused", refused="bad_verdict", checked=True,
                    reason=f"verdict 只认 {PATROL_VERDICTS}，收到 {kind!r}")
        return _done()
    data["codes"] = list(wanted)
    try:
        c = _conductor()
    except Exception as exc:  # noqa: BLE001
        return fail(f"没有主控句柄（{type(exc).__name__}: {exc}）⇒ 结论没有下发",
                    kind="no_conductor", checked=False)
    got = _patrol_reading(c, here=str(current_task_id() or ""))
    data["legal_codes"] = list(got.get("legal_codes") or ())
    data["legal_total"] = int(got.get("legal_total") or 0)
    if not got.get("checked"):
        data.update(status="unknown", refused="unknown", checked=False,
                    reason=(str(got.get("reason") or "读不成")
                            + " ⇒ 这个号该给什么结论判不了（不是『号不合法』）"))
        return _done()
    # 阈值分界：走到这里的每一号都已经过了"读成了"那一关（三态的第一格）。
    data["checked"] = True

    def _one(want: str) -> dict[str, Any]:
        """对一个号下结论（单码与批量共用这一份；返回那一号自己的读数行）。"""
        row: dict[str, Any] = {
            "code": want, "status": "unknown", "refused": "", "reason": "", "error": "",
            "state": "", "target_state": "", "target_state_label": "",
            "chain": [], "chain_text": "", "delivered_to": [], "hops": [],
            "item_id": "", "relay_id": "", "trace": False, "trace_problem": "",
        }
        if not _legal_code(got, want):
            code_, why, state, label = _refusal_reading(got, want)
            row.update(status="refused", refused=code_, reason=why,
                       target_state=state, target_state_label=label)
            return row
        item = next((dict(i) for i in (got.get("items") or ())
                     if str(i.get("code") or "") == want), {})
        state = str(item.get("state") or "")
        row.update(state=state, target_state=state,
                   target_state_label=str(item.get("state_label") or ""),
                   chain=list(item.get("chain") or ()),
                   chain_text=str(item.get("chain_text") or ""))
        if state == AGENT_STATE_SILENT:
            row.update(status="refused", refused="target_not_active",
                       reason=(f"{want} 此刻是静默（它已经收工、没别的事：只在等与它有关的消息或委托、"
                               "无活跃子代理）⇒ 一个不活跃的子代理没有『过』可言："
                               "该销号就销号（`conductor.retire_child`）"))
            return row
        receipt: dict[str, Any] = {}
        if kind == "guide":
            if not body:
                row.update(status="refused", refused="text_required",
                           reason="guide 要一句能执行的正文（`text` 必填）")
                return row
            res = _guide_handler(_conductor, store, to=want, text=body)
            if not res.ok:
                row.update(status="unknown", refused="guide_failed",
                           error=str(res.error or "指导没有下发"),
                           reason=str(res.error or "指导没有下发"))
            else:
                receipt = dict(res.data or {})
                row.update(chain=list(receipt.get("chain") or ()),
                           chain_text=str(receipt.get("chain_text") or ""),
                           delivered_to=list(receipt.get("delivered_to") or ()),
                           hops=[dict(h) for h in (receipt.get("hops") or ())],
                           item_id=str(receipt.get("item_id") or ""),
                           relay_id=str(receipt.get("relay_id") or ""),
                           status=str(receipt.get("status") or "unknown"))
                if row["status"] != "delivered":
                    row["refused"] = str(receipt.get("refused") or "")
                    row["reason"] = str(receipt.get("error") or "指导没有走到链尾")
        else:
            row["status"] = "passed"
        record = _verdict_trace_record(got, code=want, verdict=kind, item=item,
                                       receipt=receipt, status=str(row["status"]), text=body)
        wrote, problem = _write_verdict_trace(c, record)
        row["trace"] = bool(wrote)
        row["trace_problem"] = str(problem or "")
        if not wrote:
            row["reason"] = (str(row.get("reason") or "")
                             + ("" if not row.get("reason") else "；")
                             + f"结论的落痕没写成（{problem}）——『巡过了』这件事没有账")
        return row

    rows = [_one(want) for want in wanted]
    _patrol_round_fold(data, rows, got, single=batch is None)
    return _done()


#: 全树那一档的两件（2026-10-24 业主裁定）与巡查三件（L1，2026-10-27）。为什么在下面
#: 补进 `_TOOL_FUNCTIONS`、而不是直接写进上面那个元组：那几件声明放在这里是为了与其它
#: `conductor.*` 的声明挨在一起（读的人按顺序就能看到"M 的面上有哪些件"），而 `register`
#: 与 `selftest` 读的是模块级的 `_TOOL_FUNCTIONS` —— 追加发生在同一个模块的导入期，
#: 两条读路径都看得到同一份清单（不另开第二张表）。
_TOOL_FUNCTIONS = _TOOL_FUNCTIONS + (
    (conductor_watch, ('_conductor', 'store')),
    (conductor_guide, ('_conductor', 'store')),
    # 巡查三件都只要主控句柄；`patrol_verdict` 多要一个 `store`，因为它的指导那一路
    # 调的就是 `conductor.guide` 的 handler（同一个装配期绑定，不另造一份）。
    (conductor_patrol, ('_conductor',)),
    (conductor_review_child, ('_conductor',)),
    (conductor_patrol_verdict, ('_conductor', 'store')),
    # 作废只写台账里那几行（`item_close="expired"`）：判定与写盘都在
    # `Conductor.void_items`，这里只把主控句柄绑上去。
    (conductor_void_items, ('_conductor',)),
    # 逐条审批唤醒（业主 2026-10-29：block 表 × 自动审计）。只绑主控句柄 ——
    # 读数面（三档 / 直写 / 只经 `wake_on_lifeline`）全在 `Conductor.wake_blocked` 里。
    #
    # 2026-10-29 登记口径（这一条要人看一眼）：它进册会让工具总数 120 → 121，
    # 于是四处声明面跟着过期 —— `tests/golden/tool_surface_snapshot.json`、
    # `tests/golden/agent_surface_snapshot.json`（M 的 tools 名单）、
    # `tests/test_tools_returns_declaration.py` 的 `TOOL_COUNT` 与探针表、
    # `tests/fixtures/tool_declaration_baseline.json`（+ PROMPT_VERSION / ROLE-SPECS 计数）。
    # 那几处都在 FC-27 或需要人逐格看 diff，所以本棒刻意没有重冻、也没有改计数：
    # 判据红着，红得精确（"注册了 121 个工具（`_TOOL_FUNCTIONS` 有 121 件）"），
    # 而不是让新工具从那份门的下面溜过去。
    (conductor_wake_blocked, ('_conductor',)),
)


def register(registry: ToolRegistry, *, store: Any = None, conductor: Any = None,
             role_registry: Any = None, policy: Any = None,
             session: Any = None,
             backend: Any = "local") -> list[str]:
    """把主控工具注册进 `registry`，返回注册的工具名列表。
    
    参数----store : Store | None 台账与状态视图的来源；不给时工具仍会注册，但一被调用就明确报"没有工作区"（没查成 ≠ 没有问题）。
    conductor : Conductor | None 现成的主控（不给就用 `conductor_for(store)` 按工作区取/建一个）。
    role_registry : Mapping | None`LocalBackend` 的角色接线（role -> 实例/工厂）；不给我方仍可派活，但被派的角色会以 
    `refused/not_wired` 如实落台账。 session : Mapping | None 这一趟的会话身份 
    `{"root": ..., "sid": ...}`，由`tools.build_registry(session_root=, sid=)` 注入；不给 ⇒
    `conductor.closing` 的 `user_pending` 那一格记 `unknown`（§63 修法 B）。
    """
    def _conductor() -> Conductor:
        if conductor is not None:
            return conductor  # type: ignore[return-value]
        if store is None:
            raise ToolError(
                "没有工作区（register 时既没给 conductor 也没给 store）⇒ 主控无法派活。"
                "这不是'没有任务'，是'没有台账可记'。"
            )
        return conductor_for(store, policy=policy, role_registry=role_registry, backend=backend)

    # \T-8\：声明与工具体都在模块级（\@tool\ 写进 \fn.__tool_spec__\），
    # 这里只把装配期算出来的值按位置绑上去（\partial\）。
    _bound: dict[str, Any] = {}
    _bound['_conductor'] = _conductor
    _bound['store'] = store
    _bound['session'] = session
    names: list[str] = []
    for _fn, _deps in _TOOL_FUNCTIONS:
        names.append(registry.register(replace(
            _fn.__tool_spec__, handler=partial(_fn, *[_bound[k] for k in _deps]))).name)
    return names


#: 验收表表头第一格认得的写法 —— 这是输入归一化的匹配表，不是受控词表
#: （别把它塞进 `tools/vocab_census` 的 reason/vocab 面：那是另一类东西；
#:  反过来，改这张表也不等于改判据 —— 判据是"这一行读得懂读不懂"这件事本身）。
_ACCEPTANCE_HEADER_ALIASES: tuple[str, ...] = ("判据", "编号", "id", "序号", "检查", "项")
#: 结论格认得的写法（同上：匹配表，不是词表）。
#:
#: 顺序是判据的一部分："不成立"必须先于"成立"判 —— `"成立" in "不成立"` 会把
#: 不成立读成成立（2026-09-29 实测：验收表里 P10/P11 写着「不成立」，解析出来却是 10/10 成立）。
#: 2026-10-24（D-38 C）：加「未完成」—— 那一档说的是"这一项还没做完"，与「不成立」
#:（做完了、结论是坏的）不是同一件事，但两者都算这一行没过；不加它的话 M 按新口径写
#: 下的「未完成」会落成"结论格读不懂"（那一行既不算通过也不算不成立，等于没记）。
_ACCEPTANCE_NOT_OK_ALIASES: tuple[str, ...] = ("不成立", "未通过", "不通过", "失败", "未完成",
                                               "fail", "no", "false", "✗", "×", "否")
_ACCEPTANCE_OK_ALIASES: tuple[str, ...] = ("成立", "通过", "pass", "ok", "yes", "true",
                                           "✓", "√", "是")


def _acceptance_verdict(cell: str) -> tuple[bool | None, str]:
    """结论格 → `(ok, reason)`：读得懂时 `reason` 空；读不懂时 `ok is None`。

    默认方向写死：认不出来一律当"读不懂"，永不猜成"成立" ——
    下游拿这个结论去算"这一格算不算通过"，而猜错的方向只有一个（假绿）。
    """
    text = str(cell or "").strip()
    if not text:
        return None, "结论格是空的"
    lowered = text.lower()
    if any(a in text for a in _ACCEPTANCE_NOT_OK_ALIASES) or lowered in ("fail", "failed", "no",
                                                                        "false"):
        return False, ""
    if any(a in text for a in _ACCEPTANCE_OK_ALIASES) or lowered in ("pass", "passed", "ok",
                                                                    "yes", "true"):
        return True, ""
    return None, (f"结论格 {text!r} 认不出来"
                  "（认得的写法写在 `_ACCEPTANCE_OK_ALIASES` / `_ACCEPTANCE_NOT_OK_ALIASES` 两处）")


def _acceptance_header_cells(cells: list[str]) -> bool:
    """这一行是不是验收表的表头（第一格认得出来，且至少有四栏）。"""
    if len(cells) < 4:
        return False
    first = cells[0].strip().lstrip("#").strip()
    return first in _ACCEPTANCE_HEADER_ALIASES or first.lower() in _ACCEPTANCE_HEADER_ALIASES


def _parse_acceptance(path: Path, *, max_chars: int = 60) -> dict[str, Any]:
    """把验收表（markdown）解析成结构化的行。
    认的是项目脚本自己的写法：一行标题（含「P1–P11」之类）、一行结论（`结论：「全部成立」（10/10）`）、一张四栏表（默认表头 `| 判据 | 名称 | 结论 | 读数 |`）。
    ## 表头与结论都归一化后再判（`draft/52` CC-02）
    真机里 8/54 行被读成 0 行的原因就是两张逐字判据：表头只认 `cells[0] == "判据"`、结论只认 `cells[2].strip() == "成立"` —— 表是人手写的，写法一换就整张表读不出来。现在：表头认 
    `_ACCEPTANCE_HEADER_ALIASES`、结论认两张别名表（不成立先于成立判）。
    ## 行状态的口径只有一处（`closing`）
    每一行的 `state` 由 `closing.acceptance_row_state` 给（词表是 `closing.ROW_STATES`）：本模块只做"这一行读不懂"这一个判断（空编号 / 编号重复 / 结论格认不出来），不
    抄第二份口径 —— 同一张表两种读法正是 CC-02 要治的形态。读不懂的行仍然出现在 `rows` 里（带 `state` 与 `reason`）并在 `problems` 里点名："读不出来"既不是 `0 行`、也不是 
    `不通过`（三态）。
    `max_chars` 是交付说明能不能逐条对齐的关键：真机实测（2026-09-29，只读重放）十行的完整读数合起来 >1400 字，工具结果被上下文预算截断，M 只看到 P1–P4，于是它如实写"P5–P11 未核到"。
    解析不出来时 `rows` 为空而 `problems` 非空 —— 空表与"解析失败"必须分得开。
    """
    # 行状态口径的唯一来源在 `closing`（`acceptance_row_state` / `ROW_STATES` /
    # `acceptance_kinds_with_state`）：此处只做"这一行读不懂"的判定、不抄第二份。
    # 惰性 import：只在真解析时付这个 import 的代价（与 `_agent_for` 同一风格），
    # 且 `closing` 不 import `tools/*` ⇒ 这条边不成环。
    from .. import closing as CL

    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    title = next((ln.lstrip("# ").strip() for ln in lines if ln.startswith("#")), "")
    conclusion = next((ln.strip() for ln in lines if ln.startswith("结论")), "")
    rows: list[dict[str, Any]] = []
    problems: list[str] = []
    truncated = 0
    in_table = False
    seen_ids: set[str] = set()
    for ln in lines:
        if not ln.startswith("|"):
            in_table = False
            continue
        if set(ln.strip()) <= set("|-: "):
            continue
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if not in_table:
            if _acceptance_header_cells(cells):
                in_table = True
            continue
        if len(cells) < 3:
            cells = cells + [""] * (3 - len(cells))
        rid = cells[0].strip()
        name = cells[1] if len(cells[1]) <= 30 else cells[1][:30] + "…"
        ok, reason = _acceptance_verdict(cells[2])
        if not rid:
            reason = "这一行没有编号（读数没法与表上那一行对上）"
        elif rid in seen_ids:
            reason = f"编号 {rid!r} 在同一张表里重复（读数无法归属）"
        seen_ids.add(rid)
        raw_reading = cells[3] if len(cells) > 3 else ""
        reading = raw_reading
        if max_chars > 0 and len(raw_reading) > max_chars:
            reading = raw_reading[:max_chars] + "…"
            truncated += 1
        row: dict[str, Any] = {"id": rid, "name": name,
                               "ok": (None if reason else ok),
                               "reading": reading, "reading_chars": len(raw_reading)}
        if reason:
            row["state"] = "unreadable"     # 这一档的判定在本模块；词表在 `closing`
            row["reason"] = reason
        row["state"] = CL.acceptance_row_state(row)
        rows.append(row)
    if not rows:
        problems.append("验收表里一行判据都没解析出来（表头认得「判据 / 编号 / id / 序号」吗？）"
                        "—— 0 行**不等于**里面的判据都通过")
    unreadable = [r for r in rows if r["state"] == "unreadable"]
    if unreadable:
        listed = "；".join(f"{r['id'] or '（无编号）'}：{r['reason']}" for r in unreadable[:4])
        problems.append(f"有 {len(unreadable)} 行**读不懂**（既不是「0 行」，也不是「不通过」）：{listed}")
        kinds = sorted(k for k in CL.acceptance_kinds_with_state(rows, "unreadable") if k)
        if kinds:
            problems.append(f"读不懂的行涉及的 kind：{kinds}")
    ok_count = sum(1 for r in rows if r["ok"] is True)
    not_ok_count = sum(1 for r in rows if r["ok"] is False)
    return {"found": True, "path": str(path), "title": title, "conclusion": conclusion,
            "rows": rows, "row_count": len(rows), "ok_count": ok_count,
            "not_ok_count": not_ok_count, "readings_truncated": truncated,
            "row_ids": [r["id"] for r in rows], "problems": problems}


def _paper_mapping_human_row(rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    """人读验收表里「论文对应表」那一行（按名称 / 编号里的词认，取第一行）。

    认法刻意不按固定编号：P12 是 D-38 那两趟真机里 M 自己写的号，换一份表就变。
    名称里带「对应表」或 MAPPING 的那一行就是它；认不出来返回 None（不是"没有这一行"
    的结论，只是这一层没有可读的行 —— 调用方还有机器可判那张表那一层）。
    """
    for row in rows:
        text = f"{row.get('name') or ''}{row.get('id') or ''}".lower()
        if "对应表" in text or "mapping" in text:
            return row
    return None


def _paper_mapping_leg_problems(base: Path, rows: list[dict[str, Any]]) -> list[str]:
    """「论文对应表」这一档在两张验收表里的三种形态（D-38 第二步，2026-10-24）。

    M 手上有两张表：人读的 `out/package/ACCEPTANCE.md`（`rows` 是解析出来的行）与机器可判的
    `out/package/ACCEPTANCE-TARGETS.json`。这一步让这一档在两张表上都读得出来：

    - 机器表里那一行缺失（老工作区）⇒ 读成「没查成」（unknown），不判红，点名叫 M 补一行；
    - 机器表里那一行标了 `na` + 理由 ⇒ 不适用（`na` 不是通过，也不是失败）；
    - 人读表里那一行记的是「未完成」一类结论（解析器已读成 `ok=False`）⇒ 它没过；
      机器表里同时有一行时，两张表的结论不一致这件事要点出来（收工门只读机器那张）。

    只在机器表真的在盘上时才说话：没有那份文件是「这一趟没走机器可判那一档」，
    由收工门自己判（研究型项目缺表有它自己的红），这里再补一句只会变成噪音。
    返回空列表 = 这一档在两张表里都没有要报的形态。
    """
    from .. import closing as CL

    path = Path(base) / CL.ACCEPTANCE_TARGETS_NAME
    want = CL.PAPER_MAPPING_LEG_KIND
    if not path.is_file():
        return []
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        checks = raw["checks"] if isinstance(raw, dict) else raw
        if not isinstance(checks, list):
            raise ValueError("顶层必须是数组，或 {'checks': [...]}")
    except Exception as exc:  # noqa: BLE001 - 读不懂要说出来，不许静默当成"没有这一档"
        return [f"机器可判的验收表读不出来（{path}：{type(exc).__name__}: {exc}）⇒ "
                f"`{want}` 这一档没查成（不是「没有这一行」）；收工门那一侧同样记 unknown"]
    mine = [r for r in checks if isinstance(r, Mapping) and str(r.get("kind") or "") == want]
    problems: list[str] = []
    if not mine:
        problems.append(
            f"验收表缺 `{want}` 这一档（老工作区里的 {CL.ACCEPTANCE_TARGETS_NAME} 没有这一行）"
            "⇒ 读成「没查成」（unknown），不判红；下一趟补一行："
            "{\"id\": \"P12\", \"kind\": \"paper_mapping_rows\", \"min\": 1}"
            "（读数 = out/package/MAPPING.json 里三格齐的行数，分母是表里的行数）")
    else:
        for row in mine:
            rid = str(row.get("id") or "")
            if row.get("na") is True:
                note = str(row.get("note") or "").strip()
                problems.append(
                    f"验收表行 {rid} 把 `{want}` 标了 na"
                    + (f"（理由：{note}）" if note else "（没写理由 ⇒ 那一行读不懂）")
                    + " ⇒ 这一档不适用（na 不是通过，也不是失败）")
    human = _paper_mapping_human_row(rows)
    if human is not None and human.get("ok") is False and mine:
        problems.append(
            f"验收表行 {human.get('id') or '（无编号）'}"
            f"（{human.get('name') or '论文对应表'}）记的是「未完成」一类结论"
            f"（读数：{human.get('reading') or '（空）'}），而机器可判那张表里有一行 "
            f"`{want}` ⇒ 两张表对同一件事的结论不一致：收工门只读机器那张，"
            "人读那张请改到与它一致（补完对应表再一起翻）")
    return problems


def selftest() -> int:
    """自检：注册面与声明面逐名相同、且每个工具的 roles 里都有主控；不需要真工作区。

    ## 为什么条数不再写死（2026-10-02 实测的一处烂账）

    这里原先写的是 `if len(names) != 9` 与"应有 9 个"、外加一句"自检通过：9 件编排面工具"。
    工具面在 `acceptance` / `closing` / `summon_many` 落地之后就是 11 件了，
    于是这条自检恒返回 1（实测：`[conductor_tools] 注册了 11 个工具（应有 9 个）`）——
    而没有任何判据跑 `tools/*_tools.py` 的 `selftest()`（普查 13 个工具模块，
    只有这一个有 selftest），所以它烂在那里没人看见：一条恒红的自检与一条恒绿的自检
    一样没有信息量。修法不是把 9 改成 11（下次加工具会再烂一次），
    而是让"应有几个"由 `_TOOL_FUNCTIONS` 现算 —— 那个元组才是这份声明的唯一来源。
    """
    problems: list[str] = []
    reg = ToolRegistry(name="conductor-selftest")
    try:
        names = register(reg)
    except Exception as exc:  # 注册期就炸说明接线本身坏了
        print(f"[conductor_tools] 注册失败：{type(exc).__name__}: {exc}")
        return 1
    declared = [fn.__tool_spec__.name for fn, _deps in _TOOL_FUNCTIONS]
    if sorted(names) != sorted(declared):
        problems.append(
            f"注册面与声明面不一致：注册 {sorted(names)}，`_TOOL_FUNCTIONS` 声明 {sorted(declared)}")
    # 反向真空：声明了几件就真注册几件（`register` 少绑一件也要看得出来）。
    if len(names) != len(_TOOL_FUNCTIONS):
        problems.append(f"注册了 {len(names)} 个工具（`_TOOL_FUNCTIONS` 有 {len(_TOOL_FUNCTIONS)} 件）")
    for spec in reg.for_role(S.CONDUCTOR_ROLE):
        if S.CONDUCTOR_ROLE not in tuple(getattr(spec, "roles", ())):
            problems.append(f"{spec.name} 的 roles 里没有主控")
    for spec in reg.for_role("C"):
        # 2026-10-19（业主裁定「父子天然双向」）：`conductor.escalate` 不是主控工具，
        # 它是「上行通道」（孩子跟召唤它的人说话），只读角色必须有。
        #
        # 2026-10-26（D-68 同一族，业主裁定「通用能力根本不该出现谁能用这个说法」）：
        # 这一格的判据不许再是"除了点名的那一件，其余一律是主控工具"—— 那会把
        # 通用能力一律判红，而 C/H/V 同样会收到板项（`conductor.ack` 是收件人的手）。
        # 判据改成读那一张受控集合（`for_role` 用的同一张，不另写一份名单）。
        if is_universal_tool(spec.name):
            continue
        problems.append(f"只读角色 C 拿到了非通用的主控工具 {spec.name}")
    face_c = {s.name for s in reg.for_role("C")}
    if "conductor.escalate" not in face_c:
        problems.append("只读角色 C 没拿到 conductor.escalate（上行通道对所有角色都要开）")
    # 反真空：登记成通用能力的那几件（本模块产出的）必须真的发到 C 的面上 ——
    # 否则"通用能力对所有角色开放"这句话只是登记表上的一句话。
    lacking = sorted(n for n in UNIVERSAL_TOOLS
                     if n.startswith("conductor.") and n not in face_c)
    if lacking:
        problems.append(f"这些通用能力没发给只读角色 C：{lacking}")
    if problems:
        for p in problems:
            print(f"[conductor_tools] {p}")
        return 1
    print(f"[conductor_tools] 自检通过：{len(names)} 件编排面工具；"
          "只读角色的面上只有登记在案的通用能力")
    return 0


__all__ = ["conductor_for", "register", "selftest", "NotWiredError"]
