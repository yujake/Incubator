# -*- coding: utf-8 -*-
"""`documents.status` 的唯一现算口径：由事实推，不由模型填。

## 为什么这一格必须现算（业主 2026-12-02 的 `finish` 范例）

真机 `projects/paper-rewrite-2` 2026-11-28 出现过“同一份论文两行互相否定”的现场：
一行 `status=in_review` 挂 5 条 open findings，另一行 `status=accepted`，而 M 与门各读
一行。改前 `status` 是 H 在 `_set_doc_status` 里自己选一个值写下去的：模型说
“通过”就 `accepted`，说“还在审”就 `in_review` —— 这是“自证”，不是读数。

`finish` 的样板（`agent_f/delivery.py::unfinished_manuscripts` 只读 `out/vsigns/`）说明
同一类事实应当由一个只读口径回答。所以这一格改成：`status` 从三样事实推出来 ——

| 事实 | 从哪读 | 推出什么 |
|---|---|---|
| 未关闭的 error findings | `review_findings`（`status=open` ∧ `level=error`） | `in_review`（还没过） |
| 当前正文版本有没有签名 | `DOC-SIGNATURES.jsonl` 的 `signatures.signed_revision(row, recs)` | 签齐且无 open error ⇒ `accepted` |
| 这一份审校被明确放弃 | `documents.review_abandoned_at` / `_reason`（H 的显式收尾写下的事实） | `unresolved_review`（放弃 = 交人复核） |

## 为什么“放弃”的落点是 `unresolved_review`，不是新造一个 `abandoned`

`schema.DOC_STATUSES` 是六档受控词表（`draft` / `in_review` / `revised` / `accepted` /
`rejected` / `unresolved_review`），`webui/readers.py` 的中文映射、`verify.py` 的
`signable_status_not_in_doc_statuses`、`closing.REVIEWED_DOC_STATUSES` 都按这份词表读。
在本路加第七档 `abandoned` 会让“谁的映射漏了”变成静默（网页显示原码、`verify` 不认），
所以放弃在 `state` 里是 `abandoned`（语义），在 `status` 里落到产品已有的
`unresolved_review`（G/H 一直用它表示“停下、交人复核”）。两档一起给，人才分得清
“语义上放弃了”与“落盘词是哪一个”。

## 三态（本模块自己的纪律）

- `checked=True` ⇒ 三样事实都读到了，`status` 是推出来的；
- `checked=False` ⇒ `documents` / `review_findings` 读不出来（没查成）：`status` 给
  `None`，调用方不许拿它去改盘（“没查成”不是“没通过”，也不是“通过”）。
  `signatures` 台账读不出来是半格：`signed_checked=False`、`signed=False` —— 它不会把
  一份 `accepted` 的旧行降档（读不到 ≠ 没签），但也绝不据此新判 `accepted`。

这一模块不写盘：唯一写口是 `tools/review_tools._set_doc_status`（它把本函数的结果
写进那一行），读侧是 `closing.document_status_reading`。
"""
from __future__ import annotations

from typing import Any, Mapping

#: 事实格：审校被明确放弃（H 显式收尾）时写下的一对键。它们不是 schema 字段
#: （不新增列、不迁移），而是行上的“事实标记”，`store.rebuild` 会按事件行原样保留。
ABANDONED_AT = "review_abandoned_at"
ABANDONED_REASON = "review_abandoned_reason"

#: `state` 的取值（语义档；`status` 才是落盘词）。
STATES = ("abandoned", "open_findings", "signed", "not_signed", "unreadable")


def _rows(store: Any, table: str) -> tuple[list[dict[str, Any]] | None, str]:
    """读一张表（三态：读不到 ⇒ `None` + 理由，不是空表）。"""
    try:
        return [dict(r) for r in store.rows(table)], ""
    except Exception as exc:  # noqa: BLE001 —— 读不到要说出来
        return None, f"`{table}` 读不出来（{type(exc).__name__}: {exc}）"


def _signed_reading(store: Any, row: Mapping[str, Any]) -> tuple[bool, bool, str, str]:
    """当前正文版本有没有签名。返回 `(signed, checked, at, why)`。

    `checked=False` = 签名台账读不出来（“读不到”）；这时 `signed` 一律 False ——
    绝不据一个读不到的台账新判 `accepted`。
    """
    try:
        from . import signatures as _SIG

        root = getattr(store, "root", None) or "."
        recs, bad = _SIG.read_ledger(_SIG.ledger_path(root))
        got = _SIG.signed_revision(dict(row), recs)
        if bad:
            return got is not None, False, str((got or {}).get("at") or ""), (
                f"签名台账有坏行（{bad[0]}）⇒ 签名这一格没查成")
        return got is not None, True, str((got or {}).get("at") or ""), ""
    except Exception as exc:  # noqa: BLE001
        return False, False, "", f"签名台账读不出来（{type(exc).__name__}: {exc}）"


def derive_document_status(
    store: Any, doc_id: str, *, row: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """一份稿件的状态：从 findings + 签名 + 放弃标记推出来（唯一口径、只读）。

    返回 `{checked, doc_id, state, status, stored_status, facts, reason}`。
    `status` 只在 `checked=True` 时非空；`reason` 永远写清推的依据（或没查成的原因）。
    """
    out: dict[str, Any] = {
        "checked": False, "doc_id": str(doc_id), "state": "", "status": None,
        "stored_status": "", "facts": {}, "reason": "",
    }
    if store is None:
        out["reason"] = "没有工作区 ⇒ 状态没查成（不是「草稿」也不是「通过」）"
        return out
    if row is None:
        docs, why = _rows(store, "documents")
        if docs is None:
            out["state"] = "unreadable"
            out["reason"] = why + " ⇒ 状态没查成"
            return out
        row = next((r for r in docs if str(r.get("doc_id")) == str(doc_id)), None)
        if row is None:
            out["state"] = "unreadable"
            out["reason"] = f"`documents` 里没有稿件 {doc_id} ⇒ 状态没查成"
            return out
    row = dict(row)
    stored = str(row.get("status") or "")
    out["stored_status"] = stored
    findings, why_f = _rows(store, "review_findings")
    if findings is None:
        out["state"] = "unreadable"
        out["reason"] = why_f + " ⇒ 状态没查成（不猜「通过」也不猜「没过」）"
        return out
    mine = [r for r in findings if str(r.get("doc_id")) == str(doc_id)]
    opened = [r for r in mine if str(r.get("status") or "") == "open"]
    open_errors = [r for r in opened
                   if str(r.get("level") or "").lower() == "error"]
    open_warnings = [r for r in opened
                     if str(r.get("level") or "").lower() == "warning"]
    signed, signed_checked, signed_at, signed_why = _signed_reading(store, row)
    abandoned = bool(str(row.get(ABANDONED_AT) or "").strip()
                     or str(row.get(ABANDONED_REASON) or "").strip())
    review_rounds = 0
    try:
        review_rounds = int(row.get("review_rounds") or 0)
    except (TypeError, ValueError):
        review_rounds = 0
    review_active = bool(review_rounds > 0
                         or str(row.get("review_verdict") or "").strip()
                         or stored in ("in_review", "accepted", "unresolved_review",
                                       "revised"))
    facts = {
        "open_findings": len(opened),
        "open_errors": len(open_errors),
        "open_warnings": len(open_warnings),
        "signed": bool(signed),
        "signed_checked": bool(signed_checked),
        "signed_at": signed_at,
        "abandoned": abandoned,
        "abandoned_at": str(row.get(ABANDONED_AT) or ""),
        "abandoned_reason": str(row.get(ABANDONED_REASON) or ""),
        "review_rounds": review_rounds,
        "review_verdict": str(row.get("review_verdict") or ""),
    }
    out["facts"] = facts
    # ---- 判决顺序：放弃 > 未关闭 error > 签齐 > 其余生命周期
    if abandoned:
        out.update(checked=True, state="abandoned", status="unresolved_review",
                   reason=("这一份审校被明确放弃（"
                           + (facts["abandoned_reason"] or "有放弃标记")
                           + "）⇒ status=unresolved_review（产品词表里「放弃、交人复核」的落点）"))
        return out
    if open_errors:
        ids = [str(r.get("finding_id") or "") for r in open_errors][:6]
        out.update(checked=True, state="open_findings", status="in_review",
                   reason=(f"还有 {len(open_errors)} 条未关闭的 error findings"
                           f"（{ids}）⇒ status=in_review（有 findings 就不算通过）"))
        return out
    if signed_checked and signed:
        out.update(checked=True, state="signed", status="accepted",
                   reason=(f"当前正文版本已被签名钉住（{signed_at or '时刻未记'}）"
                           f"且没有未关闭的 error findings ⇒ status=accepted"))
        return out
    if not signed_checked:
        out["reason"] = signed_why or "签名这一格没查成"
    # 没签 / 签不上：读不到签名台账时不许把 accepted 旧行降档（读不到 ≠ 没签）。
    if not signed_checked and stored == "accepted":
        out.update(checked=True, state="signed", status="accepted",
                   reason=(signed_why or "签名台账读不出来")
                   + " ⇒ 保留盘上的 accepted（读不到不等于没签；不据读不到的台账降档）")
        return out
    if review_active:
        out.update(checked=True, state="not_signed", status="in_review",
                   reason=("这一份审过/在审，但当前版本没有签名钉住"
                           + (f"（{len(open_warnings)} 条 warning 不挡通过）"
                              if open_warnings else "")
                           + " ⇒ status=in_review"))
        return out
    # 还没进过审校：保留它自己的生命周期（draft / revised / rejected），不硬推成 in_review。
    keep = stored if stored in ("draft", "revised", "rejected") else "draft"
    out.update(checked=True, state="not_signed", status=keep,
               reason=(f"还没进过审校（review_rounds=0）⇒ 保留生命周期 "
                       f"{keep}（不推成 in_review）"))
    return out


def status_of(store: Any, doc_id: str, *,
              row: Mapping[str, Any] | None = None) -> str:
    """便利读口：只取 `status`（`None` = 没查成）。读侧一律走这里，不读盘上缓存。"""
    return derive_document_status(store, doc_id, row=row).get("status")  # type: ignore[return-value]


__all__ = [
    "ABANDONED_AT", "ABANDONED_REASON", "STATES",
    "derive_document_status", "status_of",
]
