# -*- coding: utf-8 -*-
"""按盘上事实收口已经失效的旧板项（孤儿通知、已放弃命题的通知、已满足的收录义务）。

为什么需要这一格（2026-12-19，projects/orientation 只读取证）：

- `tasks` 里板项行的 `status` 恒为 `pending`，真实生命周期在
  `item_state`/`item_close`（见 `boardrows.py` 的 docstring）。只数 `status`
  会把已经 `done/acked` 的 831 条读成积压；真正常开的板项是 81 条。
- 81 条里有一批已经能用盘上事实判为失效，但此前没有任何 sweep 负责关它们：
  - 35 条 `manuscript-orphan@`：27 条对应稿已被 statements 引用、25 条已有
    reviewed=True 的命题；接手/签收后没有逻辑回头关旧的“无主稿”通知；
  - 12 条 `v-verdict@` ack 通知：目标 000094/000129 已 abandoned；
  - 3/5 条 `b-register@`：目标稿已进入 statements 的 `manuscripts` 映射或
    命题已 superseded；
  - `v-resubmit@` / `fix-defect@` 在命题被放弃/取代后也应由这一格兜底。

本模块只做“有盘上证据才收口”的对账：逐条看板项的 `input_key`，拿 statements
当前的 `manuscripts`/`bits.reviewed`/`status` 对账；证据足够才调
`conductor.close_item_by_evidence`。不猜、不改 `status`、不删行、不碰 ack-only
的 `seen` 项（那一档是收件人自己的 ack 权，另有 autoretire 的口径）。

三态：台账/板项读不成，或这一趟没有已存在的主控 => `checked=False` + 理由；
不许折成“没有要收口的”。
"""

from __future__ import annotations

import re
from typing import Any, Mapping, Sequence

from . import boardrows as _BR

#: 与 `manuscripthandover.ORPHAN_OBLIGATION_PREFIX` 同一个键空间（只读对账，不另开项）。
ORPHAN_PREFIX = "manuscript-orphan"
VERDICT_PREFIX = "v-verdict"
REGISTER_PREFIX = "b-register"
RESUBMIT_PREFIX = "v-resubmit"
FIX_PREFIX = "fix-defect"

_DEAD_STATUSES = ("abandoned", "superseded", "retracted")
_MANUSCRIPT_RE = re.compile(r"manuscripts/[A-Za-z0-9_./-]+\.md")
_STATEMENT_RE = re.compile(r"命题\s*(\d{6})")


def _key_prefix(key: str) -> str:
    return key.split("@", 1)[0] if key else ""


def _statement_id_from_key(key: str) -> str:
    parts = key.split("@")
    if len(parts) < 2:
        return ""
    return parts[1].split("#", 1)[0]


def _reviewed(row: Mapping[str, Any]) -> bool:
    return bool((row.get("bits") or {}).get("reviewed"))


def _status(row: Mapping[str, Any]) -> str:
    return str(row.get("status") or "")


def _manuscript_rows(
    statements: Sequence[Mapping[str, Any]],
) -> dict[str, list[Mapping[str, Any]]]:
    out: dict[str, list[Mapping[str, Any]]] = {}
    for row in statements:
        mans = row.get("manuscripts") or {}
        if isinstance(mans, Mapping):
            vals = mans.values()
        elif isinstance(mans, (list, tuple)):
            vals = mans
        else:
            vals = ()
        for val in vals:
            rel = str(val or "").strip()
            if rel:
                out.setdefault(rel, []).append(row)
    return out


def _first_manuscript(text: str) -> str:
    m = _MANUSCRIPT_RE.search(text or "")
    return m.group(0) if m else ""


def _closure_for(
    item: Mapping[str, Any],
    *,
    by_id: Mapping[str, Mapping[str, Any]],
    by_rel: Mapping[str, Sequence[Mapping[str, Any]]],
) -> tuple[str, str] | None:
    """返回 `(close, why)`；`close` 是 completed / expired；无证据返回 None。"""
    key = str(item.get("input_key") or "")
    prefix = _key_prefix(key)
    detail = str(item.get("detail") or "")

    if prefix == ORPHAN_PREFIX:
        rel = key.split("@", 1)[1] if "@" in key else ""
        rel = rel or _first_manuscript(detail)
        rows = list(by_rel.get(rel, ()))
        if not rows:
            return None
        live = [r for r in rows
                if _reviewed(r) and _status(r) not in _DEAD_STATUSES]
        if live:
            sids = ",".join(sorted({str(r.get("stmt_id") or "") for r in live})[:3])
            return ("completed", f"无主稿 {rel} 已进入命题 {sids} 且已签（orphan 已解决）")
        if any(_status(r) in _DEAD_STATUSES for r in rows):
            return ("expired", f"无主稿 {rel} 对应的命题已放弃/取代，通知失效")
        return None

    sid = _statement_id_from_key(key)

    if prefix == VERDICT_PREFIX:
        row = by_id.get(sid)
        if row is None:
            return ("expired", f"V 判词对应的命题 {sid} 不在台账，通知失效")
        if _status(row) in _DEAD_STATUSES:
            return ("expired", f"命题 {sid} 已 {_status(row)}，V 判词通知失效")
        return None

    if prefix == REGISTER_PREFIX:
        rels = _MANUSCRIPT_RE.findall(detail)
        rows: list[Mapping[str, Any]] = []
        for rel in rels:
            rows.extend(by_rel.get(rel, ()))
        if not rows:
            m = _STATEMENT_RE.search(detail)
            if m:
                row = by_id.get(m.group(1))
                if row is not None:
                    rows = [row]
        if not rows:
            return None
        live = [r for r in rows
                if _reviewed(r) and _status(r) not in _DEAD_STATUSES]
        if live:
            sids = ",".join(sorted({str(r.get("stmt_id") or "") for r in live})[:3])
            return ("completed", f"收录义务对应的稿已在命题 {sids} 收录并已签")
        if any(_status(r) in _DEAD_STATUSES for r in rows):
            sids = ",".join(sorted({str(r.get("stmt_id") or "") for r in rows})[:3])
            return ("expired", f"收录义务对应的命题 {sids} 已放弃/取代")
        return None

    if prefix in (RESUBMIT_PREFIX, FIX_PREFIX):
        row = by_id.get(sid)
        if row is None:
            return ("expired", f"义务对应的命题 {sid} 不在台账，通知失效")
        if _status(row) in _DEAD_STATUSES:
            return ("expired", f"命题 {sid} 已 {_status(row)}，旧轮次义务失效")
        return None

    return None


def reconcile_resolved_board_items(
    *,
    store: Any,
    root: str = "",
    conductor: Any = None,
    apply: bool = True,
) -> dict[str, Any]:
    """把盘上事实已证明失效的板项收口；返回逐项读数（永不抛）。"""
    out: dict[str, Any] = {
        "checked": False, "scanned": 0, "closed": [], "expired": [],
        "planned": [], "left": 0, "problems": [], "by_rule": {},
        "reason": "",
    }
    if store is None:
        out["reason"] = "没有 store ⇒ 这一格没查成（不是「没有失效板项」）"
        return out
    try:
        rows = [dict(r) for r in store.rows("tasks")]
    except Exception as exc:  # noqa: BLE001
        out["reason"] = f"tasks 读不出来（{type(exc).__name__}: {exc}）⇒ 没查成"
        return out
    try:
        statements = [dict(r) for r in store.rows("statements")]
    except Exception as exc:  # noqa: BLE001
        out["reason"] = f"statements 读不出来（{type(exc).__name__}: {exc}）⇒ 没查成"
        return out

    items = [r for r in rows
             if str(r.get("kind") or "") and _BR.row_is_open(r)]
    out["scanned"] = len(items)

    if conductor is None:
        try:
            from .tools.conductor_tools import cached_conductor
            conductor = cached_conductor(store)
        except Exception:  # noqa: BLE001
            conductor = None
    if conductor is None:
        out["reason"] = "这一趟没有已存在的主控 ⇒ 板项收不了口（不是「没有要收口的」）"
        return out

    by_id = {str(r.get("stmt_id") or ""): r for r in statements}
    by_rel = _manuscript_rows(statements)
    out["checked"] = True
    for item in items:
        plan = _closure_for(item, by_id=by_id, by_rel=by_rel)
        if plan is None:
            out["left"] += 1
            continue
        close, why = plan
        tid = str(item.get("task_id") or "")
        rule = _key_prefix(str(item.get("input_key") or ""))
        if not apply:
            out["planned"].append({"task_id": tid, "close": close,
                                   "rule": rule, "why": why})
            continue
        try:
            _state, problem = conductor.close_item_by_evidence(
                tid, close=close, why=why)
        except Exception as exc:  # noqa: BLE001
            out["problems"].append(f"{tid}：{type(exc).__name__}: {exc}")
            continue
        if problem:
            out["problems"].append(f"{tid}：{problem}")
            continue
        bucket = "closed" if close == "completed" else "expired"
        out[bucket].append(tid)
        out["by_rule"].setdefault(rule, {})
        out["by_rule"][rule][close] = out["by_rule"][rule].get(close, 0) + 1

    out["reason"] = (
        f"扫到 {out['scanned']} 条开着的板项：凭证据收口 {len(out['closed']) + len(out['expired'])} 条"
        f"（completed {len(out['closed'])}、expired {len(out['expired'])}）"
        f"、仍开着 {out['left']} 条"
        + (f"、计划收口 {len(out['planned'])} 条" if out["planned"] else "")
        + (f"；{len(out['problems'])} 条没收成" if out["problems"] else "")
    )
    return out
