# -*- coding: utf-8 -*-
"""「这条投递要不要它干活」—— 回合类型（监控回合 / 执行回合）的唯一判据。

## 为什么有这个模块（2026-12-14 真机 `my-research-4` 的硬缺陷）

G7（台账号 `t-000559`）正在把两条上界定理写进论文正文：会话 `sessions/2026-12-14.jsonl`
第 1717 行它那一步的调用就是 `fs.edit`。M 在监控回合里用 `conductor.guide` 沿链下发了一条
"指导"（板项 `t-000560`：`kind=notice` / `expects=ack`，正文是「处置写死：… 先把两条上界
定理写进 main.tex → `doc.paper_compile` 重编 → 再落这一行 documents → 最后跑
`doc.write_mapping`」）。那条投递在会话第 1716 行进它的板面，随后 `wk-000300`
（`triggered_by="inbox"`、`timer_id=tm-000469`）把它叫醒。

改前，「被唤醒」本身就是回合类型的唯一判据（`AgentLoop._monitor_block`：消费到唤醒、或
`monitor_of` 非空 ⇒ 监控回合），于是第 20 步被开成监控回合：非 M 的出口只放
补派 / final / note ⇒ `fs.edit` / `doc.paper_compile` / `doc.build_document` /
`doc.write_mapping` 四件全被 `monitor_turn_restricted` 拒掉，四件交付 0/4
（`runs/G-20261214-124525-001.json` 的 final 原话逐字如此）。

## 判据：按"这条投递要不要它干活"，不按"它是不是被唤醒的"

- 要它干活（⇒ 执行回合，工具面不收窄）：
  - 板项 `expects="work"` —— `schema.ITEM_EXPECTS` 那一档就是「要办一件事」；
  - `kind="message"` —— 有人写了话给它；
  - `kind="notice"` 且 `input_key` 以 `relay@` 开头 —— 沿秘书链下发的指导，正文就是要求。
- 纯通报（⇒ 仍是监控回合）：`notice@…` 的收工汇报 / `clock:<timer>` 的到点通知 /
  轮查 / 兜底保活。这一档正是 D-53 要挡的「拿监控回合偷偷开研究方向」。

## 与 `conductor._is_incoming_board_item` 的分工（两件不同的事，不许折成一件）

那一份问的是「收件箱里有没有人给我写信」（`return_to_brief` 与
`_sweep_lifelines` 按它敲铃），所以它刻意不认 `kind="delegation"` 的 work 项
（`conductor.post_task` 落的那一族：那是"派活"，不是"来信"）。

这一份问的是「这条投递要不要我干活」，所以 `expects="work"` 不分 kind 一律算 ——
`conductor.post_task` 派下来的活正是最典型的一种。把两者折成一个谓词，要么让
兜底表开始为"派活"敲铃（多叫一轮），要么让派活落地的那一回合仍然被收窄（本缺陷）。
`tests/test_wake_demands_work_is_an_execution_turn.py` 用一条 delegation/work 项钉着
两者不等价这一格。

## 「新鲜」这一格

唤醒是在投递落地之后一两拍才被消费的（真机：投递在 step 18，唤醒在 step 19），所以只认
"最近几拍投到我板上"的项（`FRESH_STEP_WINDOW`）。不设这一格，板上任何一条旧义务都会把
每一次轮查都变成执行回合 —— M 名下 35 条未消项里有一半是 `expects="work"` 的"要一件活"，
那会让 D-53 的监控回合对 M 整体失效（"不许拿轮查偷偷做研究"这条业主口径就没了）。

## 三态

板上读不成（`rows_checked=False`）⇒ 结论回落到改前那一档（监控回合），并如实把
`checked=False` 报出来 —— 没查成不许折成"没有要它干活的投递"。返回的每一格都带证据
（哪一条、哪一档），事后从 `runs/*.json` 与 `run.notes` 可复算。
"""
from __future__ import annotations

from typing import Any, Mapping, Sequence

#: 板项受控字段 `expects` 里"要办一件事"的那一档（另一档是 `ack`：读到并回执）。
#: 必须与 `schema.ITEM_EXPECTS` 里的取值一致（判据
#: `test_wake_demands_work_is_an_execution_turn.py` 钉着这一条）。
WORK_EXPECT: str = "work"

#: 沿秘书链下发的指导在 `input_key` 上的前缀（`secretary_relay.deliver_local` 落的链尾项）。
RELAY_INPUT_PREFIX: str = "relay@"

#: 唤醒最多比投递晚几拍还认（真机 1 拍；留到 2 拍是为了不把"投递与唤醒各落一拍"读成丢）。
FRESH_STEP_WINDOW: int = 2


def incoming_item_evidence(row: Mapping[str, Any]) -> str:
    """这条板项要不要我干活：返回证据串（空串 = 纯通报，不欠任何动作）。

    三档的取值与理由见模块 docstring。这里刻意返回"证据"而不是布尔：判据与
    拒信/读数都要说清"凭哪一格判的"，只回 True/False 的话，事后只能猜。
    """
    if not isinstance(row, Mapping):
        return ""
    if str(row.get("expects") or "") == WORK_EXPECT:
        return f"expects={WORK_EXPECT}"
    kind = str(row.get("kind") or "")
    if kind == "message":
        return "kind=message（有人写了话给它）"
    if kind == "notice" and str(row.get("input_key") or "").startswith(RELAY_INPUT_PREFIX):
        return f"input_key={RELAY_INPUT_PREFIX}（沿链下发的指导）"
    return ""


def is_work_demand_item(row: Mapping[str, Any]) -> bool:
    """这条板项要不要我干活（``incoming_item_evidence`` 的布尔面）。

    与 `conductor._is_incoming_board_item` 不是同一个问题（见模块 docstring 的分工那一节）：
    那一份问"有没有人给我写信"，这一份问"这条投递要不要我干活"。
    """
    return bool(incoming_item_evidence(row))


def _seen_within(row: Mapping[str, Any], *, step: int, window: int) -> bool:
    """这一条是不是最近 `window` 拍内投到我板上的（`seen_step` 那一格）。

    `seen_step` 是投递点落的那一格（`AgentLoop._hear` 与 `_deliver_mailbox` 之后
    的那一次 `mark_item_seen`），所以"投给我"这件事在盘上有唯一出处，不用另立一个计数。
    读不出整数 ⇒ 不算新鲜（宁可判成监控回合，也不拿一条读不清的行去放开工具面）。
    """
    try:
        got = int(row.get("seen_step"))
    except (TypeError, ValueError):
        return False
    return got >= int(step) - int(window)


def fresh_work_demand(*, rows: Sequence[Mapping[str, Any]] = (),
                      items: Sequence[Mapping[str, Any]] = (),
                      step: int = 0,
                      window: int = FRESH_STEP_WINDOW) -> dict[str, Any]:
    """这一拍（以及刚过去的那几拍）投到它板上的东西里，有没有一条要它干活。

    `items` 是这一拍新投的那一批（还没标 `seen`，所以它整批算新鲜）；
    `rows` 是板上挂在我名下、还没消的项（只有 `seen_step` 落在窗口内的才算）。
    返回 `{checked, demands, why, ids, reasons}`：`demands=False` 不等于"没查成"，
    查没查成看 `checked`。
    """
    out: dict[str, Any] = {"checked": True, "demands": False, "why": "",
                           "ids": [], "reasons": []}
    fresh = {str(r.get("task_id") or "") for r in items if isinstance(r, Mapping)}
    seen: set[str] = set()
    pool = [r for r in list(items) + list(rows) if isinstance(r, Mapping)]
    for row in pool:
        tid = str(row.get("task_id") or "")
        if not tid or tid in seen:
            continue
        seen.add(tid)
        evidence = incoming_item_evidence(row)
        if not evidence:
            continue
        if tid not in fresh and not _seen_within(row, step=step, window=window):
            continue
        out["demands"] = True
        out["ids"].append(tid)
        out["reasons"].append(f"{tid}：{evidence}")
    if out["reasons"]:
        out["why"] = "；".join(out["reasons"])
    return out


def monitor_turn_verdict(*, wakes: Sequence[Mapping[str, Any]] = (),
                         monitor_of: str = "",
                         rows: Sequence[Mapping[str, Any]] = (),
                         items: Sequence[Mapping[str, Any]] = (),
                         step: int = 0,
                         rows_checked: bool = True,
                         window: int = FRESH_STEP_WINDOW) -> dict[str, Any]:
    """这一回合是监控回合还是执行回合（唯一判据；空表 ≠ 没查成）。

    返回 `{woke, monitor, why, demand, demand_ids, checked}`：

    - `woke=False` ⇒ 不是唤醒回合，`monitor=False`（普通回合，改前行为一个字不变）；
    - `woke=True` + 有要它干活的投递 ⇒ `monitor=False`（执行回合，出口不收窄），
      `demand` / `demand_ids` 说清凭哪一条判的；
    - `woke=True` + 只有纯通报 ⇒ `monitor=True`（改前那一档）；
    - `rows_checked=False` ⇒ 同样回落成 `monitor=True`，但 `checked=False`。

    `why` 只是"为什么被叫醒"的人话（渲染沿用改前那一句），不参与判定。
    """
    got = [e for e in (wakes or ()) if isinstance(e, Mapping)]
    woke = bool(got) or bool(str(monitor_of or "").strip())
    out: dict[str, Any] = {"woke": woke, "monitor": False, "why": "",
                           "demand": "", "demand_ids": [],
                           "checked": bool(rows_checked)}
    if not woke:
        return out
    why = "；".join(str(e.get("reason") or e.get("purpose") or "") for e in got)
    why = why.strip("；").strip() or str(monitor_of or "").strip() or \
        "收件箱里有没投递的留言"
    out["why"] = why
    demand = fresh_work_demand(rows=rows, items=items, step=step, window=window)
    out["demand"] = str(demand.get("why") or "")
    out["demand_ids"] = list(demand.get("ids") or ())
    out["checked"] = bool(demand.get("checked")) if rows_checked else False
    out["monitor"] = not bool(demand.get("demands"))
    return out
