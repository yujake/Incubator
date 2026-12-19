# -*- coding: utf-8 -*-
"""启动自愈 S5：继承依赖面未签概念的补证工作项（从 selfheal.py 分出，守 800 行基线）。"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from . import schema as _S


def sweep_concept_proofs(store: Any, conductor: Any, root: Path, *, apply: bool,
                         stamp: str) -> dict[str, Any]:
    """S5：继承依赖面里的未签概念 ⇒ 开「补良定义证明」工作项给 M（幂等）。

    继承筛选只保留两类概念：`bits.reviewed=true` 的好概念；以及被继承命题的
    依赖面点到、但还没审的未签概念（不保留它依赖面就悬空）。后者不能当已审资产
    用，必须每次启动时被自愈认出来、派回补证。扫描目标工作区所有 active 且
    `bits.reviewed` 不为真的非命题行；每行一条 `selfheal:concept-proof@<stmt>`。
    """
    from . import selfheal as SH

    out: dict[str, Any] = {"checked": True, "rows": [], "snapshot": {}}
    try:
        statements = [dict(r) for r in store.rows("statements")]
    except Exception as exc:  # noqa: BLE001
        return {"checked": False, "rows": [], "snapshot": {},
                "why": f"`statements` 读不出来 ⇒ S5 没查成（不是「没有未签概念」）：{exc}"}
    tasks = SH._task_rows(store)
    if tasks is None:
        return {"checked": False, "rows": [], "snapshot": {},
                "why": "`tasks` 读不出来 ⇒ S5 判不了工作项开没开 / 叫谁"}
    nonprop = set(_S.STATEMENT_NON_PROPOSITION_KINDS)

    def _needs_proof(row: dict[str, Any]) -> bool:
        # 未签概念，或 bits.reviewed 自报为真但 proof_text 未获 V 签/缺载体（2026-12-20）：
        # 两种都不是好概念；依赖面继承进来的都要补证。
        if not bool((row.get("bits") or {}).get("reviewed")):
            return True
        if not str(row.get("proof_text") or "").strip():
            return False
        try:
            from .inherit_filter import _concept_proof_signed
            return not _concept_proof_signed(Path(root), row)
        except Exception:  # noqa: BLE001 —— 读不成按需补证处置（fail-closed）
            return True

    need = [row for row in statements
            if SH._text(row.get("kind")) in nonprop
            and SH._text(row.get("status")) == "active"
            and _needs_proof(row)]
    if not need:
        out["rows"].append({"status": SH.NOTHING, "why": "没有未签的 active 概念"})
        return out
    top = SH._unique_top(tasks)
    top_id = SH._text(top.get("task_id"))
    if not top_id:
        for row in need:
            out["rows"].append({"status": SH.UNREPAIRABLE, "stmt_id": SH._text(row.get("stmt_id")),
                                "why": "没有唯一 M 顶趟 ⇒ 补证工作项不知道派给谁"})
        return out
    if apply:
        try:
            out["snapshot"] = SH._snapshot(root, ["data/statements.json", "data/tasks.json"],
                                        f"{stamp}/s5")
        except (OSError, ValueError) as exc:
            return {"checked": False, "rows": [], "snapshot": {},
                    "why": f"写前快照没落成 ⇒ S5 不写盘（{exc}）"}
    existing = {SH._text(r.get("input_key")) for r in tasks
                if SH._is_board(r) and SH._text(r.get("item_state")) != "done"}
    opened: list[str] = []
    for row in need:
        sid = SH._text(row.get("stmt_id"))
        label = SH._text(row.get("label"))
        key = f"selfheal:concept-proof@{sid}"
        if key in existing:
            out["rows"].append({"status": SH.NOTHING, "stmt_id": sid, "key": key,
                                "why": "同键的补证工作项已在板上"})
            continue
        if not apply:
            out["rows"].append({"status": SH.HEALED, "stmt_id": sid, "key": key,
                                "why": f"计划开补证工作项：stmt:{sid}（{label}）"})
            continue
        if conductor is None:
            out["rows"].append({"status": SH.UNREPAIRABLE, "stmt_id": sid, "key": key,
                                "why": "这一趟没有 conductor ⇒ 工作项开不了"})
            continue
        try:
            mid = conductor.open_item(
                kind="notice", role=SH._text(top.get("role")) or "M", expects="work",
                action="notice",
                summary=f"继承依赖面未签概念需补证：stmt:{sid}（{label}）",
                called_by="selfheal", parent_task_id=top_id,
                depth=max(1, int(top.get("depth") or 1)) + 1, input_key=key)
            body = (
                f"概念 stmt:{sid}（{label}）是继承来的待补证概念（bits.reviewed 不为真，"
                "或 bits.reviewed 为真但 proof_text 未获 V 签/缺载体），"
                "处在一个被继承命题的依赖面上 → 必须补良定义证明。请派 D/F 补稿并送 V "
                "审签/审核（审过之后把这一行的 bits.reviewed 走正规写口置真）；"
                "未清之前这条义务保持打开（每次启动自愈都会再检查，不重复开项）。")
            _detail, problem = conductor.set_item_detail(mid, body)
            if problem:
                out["rows"].append({"status": SH.UNREPAIRABLE, "stmt_id": sid, "key": key,
                                    "item_id": mid, "why": problem})
            else:
                opened.append(key)
                out["rows"].append({"status": SH.HEALED, "stmt_id": sid, "key": key,
                                    "item_id": mid,
                                    "why": f"已开补证工作项 {mid}（M 派 D/F 补稿送 V）"})
        except Exception as exc:  # noqa: BLE001
            out["rows"].append({"status": SH.UNREPAIRABLE, "stmt_id": sid, "key": key,
                                "why": f"补证工作项没开成（{type(exc).__name__}: {exc}）"})
    if opened:
        after = SH._task_rows(store) or []
        have = {SH._text(r.get("input_key")) for r in after if SH._is_board(r)}
        bad = [key for key in opened if key not in have]
        if bad:
            out["checked"] = False
            out["why"] = f"S5 写后回读找不到刚开的项：{bad}"
    out["write_count"] = len(opened)
    return out
