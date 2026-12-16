# -*- coding: utf-8 -*-
"""F 的「等 A/B 请求」读数：请求是否终结、要不要重发、回报怎么消费。

## 为什么单独一个模块

「等 A 完成检索请求 r-…」/「等 B 处理重抽取请求 p-…」这两句话同时被三处读：
`step` 选目标（要不要放行一个 `in_flight` 子目标）、`status` 只读视图（陈话卡点）、
以及 `_deploy_a`/`_deploy_b`（已有请求绝不重发、终态才消费回报）。三处各写一份
判据就会漂成「status 说可以推、step 不选」或「step 选上了、deploy 又发一条」——
这正是本仓的 FC-03 形态。所以等待模板、请求号提取、终态判定、读表错误三态
全部收在这里；`core.py`/`step.py`/`status.py` 只调本模块。

## 三态（不许折平）

- `pending`：请求还在途（检索：`outcome` 为空 / 不在 `SEARCH_OUTCOMES`；重抽取：
  `status == "pending"`）⇒ 不选、不重发。
- `ended`：请求落到该族的终态（检索：`outcome in SEARCH_OUTCOMES`；重抽取：
  `status in REPROCESS_STATUSES` 的非 pending 档）⇒ 选它，交给模型消费回报；
  不重发。失败档同样算终结（`search_failed` / `rejected` 也是回报）。
- `unknown`：表读不成 / 请求行查不到 / 状态值不认识 ⇒ 不当作已终结、不重发；
  但选目标时放行它，让下一次 `step` 重查一次（不把「没查成」永久封死）。

## 幂等键

「这个子目标是否已有请求」只认 `evidence_ids` 里的请求号（`r-`/`p-`）；
等待模板只回答「现在在等哪一条」。两者分开：模板可以被清掉/改写，
请求号留在证据列里，所以即使 `in_flight` 被手改或 `blocked_reason` 被覆盖，
也不会再为同一个子目标发第二条请求。
"""
from __future__ import annotations

import re
from typing import Any, Iterable, Mapping

from .. import schema as S

#: 请求族：检索（A）/ 重抽取（B）。
SEARCH = "search"
REPROCESS = "reprocess"

#: 证据列里请求号的前缀（F 提交时写的就是带前缀的号）。
REQ_PREFIX: dict[str, str] = {SEARCH: "r-", REPROCESS: "p-"}
#: `blocked_reason` 的等待模板前缀；`_deploy_a`/`_deploy_b` 写的正是这两句（`core.py` 里
#: 的 f-string 与这里逐字一致，不能改一边）。
WAIT_PREFIX: dict[str, str] = {
    SEARCH: "等 A 完成检索请求 ",
    REPROCESS: "等 B 处理重抽取请求 ",
}
#: 给人读的族名（detail 里用）。
FAMILY_LABEL: dict[str, str] = {
    SEARCH: "A 的检索请求",
    REPROCESS: "B 的重抽取请求",
}
#: 每族落在哪张表、主键列。
TABLE: dict[str, tuple[str, str]] = {
    SEARCH: ("search_requests", "request_id"),
    REPROCESS: ("reprocess_requests", "reprocess_id"),
}

_REQ_RX: dict[str, re.Pattern[str]] = {
    kind: re.compile(rf"^{re.escape(prefix)}{S.ID_OR_LEGACY_PATTERN}$")
    for kind, prefix in REQ_PREFIX.items()
}
_WAIT_RX: dict[str, re.Pattern[str]] = {
    kind: re.compile(
        rf"^{re.escape(WAIT_PREFIX[kind])}({re.escape(REQ_PREFIX[kind])}"
        rf"{S.ID_OR_LEGACY_PATTERN})")
    for kind in (SEARCH, REPROCESS)
}
#: 重抽取的终态 = 词表里除 `pending` 以外的档（不另抄一份 done/rejected）。
_REPROCESS_ENDED: tuple[str, ...] = tuple(
    x for x in S.REPROCESS_STATUSES if x != "pending")


def wait_template(kind: str, request_id: str) -> str:
    """写进 `blocked_reason` 的那句等待（与 `_deploy_a`/`_deploy_b` 同模板）。"""
    return f"{WAIT_PREFIX.get(kind, '')}{request_id}"


def wait_marker(sg: Mapping[str, Any]) -> tuple[str, str]:
    """从 `blocked_reason` 里认等待模板 ⇒ `(kind, request_id)`；认不出 ⇒ `("", "")`。

    只认模板开头 + 紧跟的请求号（允许后面还有追注）；不从任意散文里抓 `r-`/`p-`
    —— 旧 R-53 的「任意 r- 正则」会把拒收消息里列出的合法 id 误当等待。
    """
    reason = str((sg or {}).get("blocked_reason") or "")
    for kind in (SEARCH, REPROCESS):
        if not reason.startswith(WAIT_PREFIX[kind]):
            continue
        found = _WAIT_RX[kind].match(reason)
        if found:
            return kind, found.group(1)
    return "", ""


def has_wait(sg: Mapping[str, Any]) -> bool:
    """这条子目标的 `blocked_reason` 是不是某条请求的等待模板。"""
    return bool(wait_marker(sg)[0])


def request_ids(sg: Mapping[str, Any], kind: str) -> list[str]:
    """这个子目标已经交出去过的该族请求号（`evidence_ids` 里的 `r-`/`p-`）。

    这是幂等键：有它 ⇒ 不许再发新的；只看请求号形态，不看 `in_flight`。
    """
    rx = _REQ_RX.get(kind)
    if rx is None:
        return []
    out: list[str] = []
    for raw in (sg.get("evidence_ids") or []):
        value = str(raw or "").strip()
        if value and rx.match(value):
            out.append(value)
    return sorted(set(out))


def empty_tables() -> dict[str, Any]:
    """没有等待者时不读盘的空读数（`state` 会把查不到折成 unknown，不会折成 ended）。"""
    return {SEARCH: {}, REPROCESS: {}, "why": {}}


def read_requests(store: Any) -> dict[str, Any]:
    """把两张请求表读成 `{kind: {id: row} | None, "why": {kind: 读不成原因}}`。

    读不成给 `None`（不是 `{}`）：三态纪律——「没读成」与「表里确实没有这一行」
    必须分得开，虽然两者都导向 `unknown`，但原因要写得出来。
    """
    out: dict[str, Any] = empty_tables()
    for kind in (SEARCH, REPROCESS):
        table, column = TABLE[kind]
        try:
            rows = list(store.rows(table))
        except Exception as exc:  # noqa: BLE001 —— 读不成要如实记，不许折成没有请求
            out[kind] = None
            out["why"][kind] = f"{table} 读不成（{type(exc).__name__}: {exc}）"
            continue
        out[kind] = {
            str(row.get(column) or "").strip(): dict(row)
            for row in rows
            if str(row.get(column) or "").strip()
        }
    return out


def _state_of(kind: str, request_id: str, tables: Mapping[str, Any]) -> tuple[str, str]:
    """一条请求的 `(state, why)`；`state ∈ {pending, ended, unknown}`。"""
    table, _column = TABLE[kind]
    rows = tables.get(kind)
    if rows is None:
        why = str((tables.get("why") or {}).get(kind) or "读不成")
        return "unknown", why
    row = rows.get(request_id)
    if row is None:
        return "unknown", f"{table} 里查不到这条请求"
    if kind == SEARCH:
        outcome = str(row.get("outcome") or "")
        if outcome in S.SEARCH_OUTCOMES:
            return "ended", f"outcome={outcome}"
        note = f"outcome={outcome or '（空）'}"
        if row.get("done") is True:
            note += "，done=true 但尚未收成终局（候选中，等判收）"
        if row.get("last_error"):
            note += f"；last_error={row.get('last_error')}"
        return "pending", note
    status = str(row.get("status") or "")
    if status in _REPROCESS_ENDED:
        note = f"status={status}"
        if row.get("result"):
            note += f"；result={row.get('result')}"
        return "ended", note
    if status == "pending":
        return "pending", "status=pending"
    return "unknown", f"status={status!r} 不在 {list(S.REPROCESS_STATUSES)} 里"


def classify(kind: str, ids: Iterable[str], tables: Mapping[str, Any]) -> dict[str, Any]:
    """把一组请求号折成一个等待态：任一 pending ⇒ pending；否则任一 unknown ⇒ unknown；
    全 ended ⇒ ended。同时保留逐条原因（`states` / `details`）。"""
    ids = [str(x) for x in ids]
    states: dict[str, str] = {}
    details: dict[str, str] = {}
    for rid in ids:
        state, why = _state_of(kind, rid, tables)
        states[rid] = state
        details[rid] = why
    for state in ("pending", "unknown", "ended"):
        if state in states.values():
            extra = [rid for rid in ids if states[rid] == state]
            return {"state": state, "states": states, "details": details,
                    "ids": extra}
    return {"state": "ended", "states": states, "details": details, "ids": []}


def wait_reading(sg: Mapping[str, Any], tables: Mapping[str, Any]) -> dict[str, Any]:
    """`blocked_reason` 里那条等待的当前读数（不要求它一定 `in_flight`——status 要看陈话）。"""
    kind, request_id = wait_marker(sg)
    if not kind:
        return {"kind": "", "request_id": "", "state": "", "why": ""}
    got = classify(kind, [request_id], tables)
    return {
        "kind": kind,
        "request_id": request_id,
        "state": got["state"],
        "why": (got["details"].get(request_id) if got["state"] != "ended" else "") or "",
    }


def any_waiter(subgoals: Iterable[Mapping[str, Any]]) -> bool:
    """有 `in_flight` 且带等待模板的子目标 ⇒ 这次才需要读请求表。"""
    return any(bool(sg.get("in_flight")) and has_wait(sg) for sg in subgoals)


def resumable(sg: Mapping[str, Any], tables: Mapping[str, Any]) -> bool:
    """`step` 选目标用：这一条现在可以放行吗？

    `in_flight` 且 `status=in_progress`（等待态只由成功提交写入；`dead_end`/拒收/
    未接线那一档是 `blocked`，其 `blocked_reason` 即使碰巧以「等 A…」开头也不得恢复），
    且请求态是 `ended`（消费回报）或 `unknown`（重查一次）。`pending` 不放行。
    """
    if not sg.get("in_flight"):
        return False
    if str(sg.get("status") or "") != "in_progress":
        return False
    reading = wait_reading(sg, tables)
    return reading["state"] in ("ended", "unknown")


def unknown_wait_notes(subgoals: Iterable[Mapping[str, Any]],
                       tables: Mapping[str, Any]) -> list[str]:
    """「没有可推进的子目标」那一条里要把 `unknown` 的等待如实点名。

    把它折成「没有可推进」会让「没查成」看起来像「确实没有待办」（三态纪律）。
    """
    notes: list[str] = []
    for sg in subgoals:
        if not sg.get("in_flight") or str(sg.get("status") or "") != "in_progress":
            continue
        reading = wait_reading(sg, tables)
        if reading["state"] != "unknown":
            continue
        notes.append(
            f"子目标 {sg.get('sid')} 的 {FAMILY_LABEL.get(reading['kind'], '回报')} "
            f"{reading['request_id']} 这次没查成（{reading['why']}）"
            "⇒ 不当作已终结、也不重发；下一次 step 再查一次")
    return notes


def reduction_extra(sg: Mapping[str, Any], owner: str) -> dict[str, Any]:
    """`_apply_round` 的归约新子目标要继承的字段（只有 B 需要）。

    A 的新子目标用 `text` 当 topic 即可；B 的没有 `relation_ids` 会被 `_deploy_b`
    以「没有给 relation_ids ⇒ 未推进」挡成永久 no-op，所以把父目标的
    `relation_ids`/`reason` 带走，才谈得上「B 回报后的新请求」。
    """
    if owner != "B":
        return {}
    out: dict[str, Any] = {}
    relation_ids = [str(x) for x in (sg.get("relation_ids") or []) if x]
    if relation_ids:
        out["relation_ids"] = relation_ids
    reason = str(sg.get("reason") or "")
    if reason:
        out["reason"] = reason
    return out


def existing_request_round(agent: Any, sg: Mapping[str, Any], *, plan: Mapping[str, Any],
                           kind: str) -> dict[str, Any] | None:
    """`_deploy_a`/`_deploy_b` 的已有请求分支；没有既有请求 ⇒ `None`（走原提交路径）。

    - `pending`：只回不重发（防御性：正常 `step` 不会选它）。
    - `unknown`：只回不重发，保留等待模板，下一次 `step` 再重查。
    - `ended`：不重发；转 `_reason_self` 让模型消费回报，返回它的四档产物之一；
      把被消费的请求号写进本轮 `evidence`（进 history，可机读「哪一轮消费了哪条回报」）。
    """
    ids = request_ids(sg, kind)
    if not ids:
        return None
    tables = read_requests(agent.store)
    got = classify(kind, ids, tables)
    sid = str(sg.get("sid") or "")
    label = FAMILY_LABEL.get(kind, "请求")
    if got["state"] == "ended":
        res = dict(agent._reason_self(
            sg, plan=plan, owner=str(sg.get("owner") or "")))
        notes = "；".join(f"{rid}（{got['details'].get(rid) or '已终结'}）" for rid in ids)
        note = f"{label} {notes} 已终结 ⇒ 这一轮不重发，由你消费回报决定下一步；"
        res["detail"] = note + str(res.get("detail") or "")
        res["evidence"] = list(ids) + [str(x) for x in (res.get("evidence") or [])]
        # 每个分支都该带这两格；缺了就按「这一轮可以再被选」给缺省，别让旧 in_flight 留下。
        if "in_flight" not in res:
            res["in_flight"] = False
        if "blocked_reason" not in res:
            res["blocked_reason"] = ""
        return res
    shown = (got.get("ids") or ids)[0]
    if got["state"] == "pending":
        detail = (
            f"子目标 {sid} 已在等 {label} {shown}（{got['details'].get(shown) or '尚未终结'}）"
            "⇒ 这一轮不重发、也不推进；等回报落地再消费")
    else:
        why = got["details"].get(shown) or (tables.get("why") or {}).get(kind) or "读不成"
        detail = (
            f"子目标 {sid} 的 {label} {shown} 这次没查成（{why}）"
            "⇒ 不当作已终结、也不重发；下一次 step 再查一次")
    return {
        "action": "no_change",
        "outcome": "no_change",
        "detail": detail,
        "evidence": [],
        "status": "in_progress",
        "blocked_reason": wait_template(kind, shown),
        "in_flight": True,
        "count_attempt": False,
    }


# ---------------------------------------------------------------- 证据/可引读面扩展

#: `search_requests` 在 digest 里多给的字段（回报的「为什么失败/定位/反证」）。
_SEARCH_EXTRA_FIELDS: tuple[str, ...] = (
    "last_error", "located", "located_reason", "refutation", "refutation_reason",
)
#: B 的 `reprocess_requests` 整个加进 digest 与可引/在册读面。
_REPROCESS_FIELDS: tuple[str, ...] = (
    "reason", "status", "result", "result_note", "touched_relation_ids", "last_error",
)
_REPROCESS_EVIDENCE: tuple[tuple[str, str, str, tuple[str, ...]], ...] = (
    ("proc", "reprocess_requests", "reprocess_id", _REPROCESS_FIELDS),
)
_REPROCESS_CITE: tuple[tuple[str, str, str], ...] = (
    ("reprocess_requests", "reprocess_id", "proc"),
)


def evidence_sources(base: Iterable[tuple[str, str, str, tuple[str, ...]]]
                     ) -> tuple[tuple[str, str, str, tuple[str, ...]], ...]:
    """在既有 `_EVIDENCE_SOURCES` 上扩：检索多几格、补上重抽取整张表。

    只在运行时拼（`core.py` 的 `_EVIDENCE_SOURCES` 字面量不动）——F 的字符串
    字面量快照是冻结件，新增来源/字段的文字落在这里，不落 `core.py`。
    """
    out: list[tuple[str, str, str, tuple[str, ...]]] = []
    for entry in base:
        prefix, table, column, fields = entry
        if table == "search_requests":
            merged = tuple(fields) + tuple(
                f for f in _SEARCH_EXTRA_FIELDS if f not in fields)
            out.append((prefix, table, column, merged))
        else:
            out.append(entry)
    return tuple(out) + _REPROCESS_EVIDENCE


def evidence_bare_order(base: Iterable[str]) -> tuple[str, ...]:
    """裸 id 的查找次序：原有表之后补 `reprocess_requests`（让裸 `p-…` 可解析）。"""
    out = [str(x) for x in base]
    if "reprocess_requests" not in out:
        out.append("reprocess_requests")
    return tuple(out)


def cite_sources(base: Iterable[tuple[str, str, str]]
                 ) -> tuple[tuple[str, str, str], ...]:
    """`_CITE_ID_SOURCES` 的运行时扩展：让 `p-…` 在涉及「是否在册」判据时不判伪造。"""
    return tuple(base) + _REPROCESS_CITE


__all__ = [
    "FAMILY_LABEL", "REPROCESS", "REQ_PREFIX", "SEARCH", "TABLE", "WAIT_PREFIX",
    "any_waiter", "cite_sources", "classify", "empty_tables",
    "evidence_bare_order", "evidence_sources", "existing_request_round",
    "has_wait", "read_requests", "reduction_extra", "request_ids", "resumable",
    "unknown_wait_notes", "wait_marker", "wait_reading", "wait_template",
]
