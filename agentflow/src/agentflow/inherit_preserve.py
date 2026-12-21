# -*- coding: utf-8 -*-
"""继承的源号保护与旧引用审计（2026-12-21，O7→O9 根因修复）。

三件只服务继承/依赖扫描的辅助：
- `preserve_manuscripts` / `preserve_tables`：空目标单源首次继承时保留源号，
  把计数器抬到已用号+1（不发号、不烧号），新实体从最大号之后续发；
- `stale_stmt_ref_collisions`：重编号后旧证明正文引用撞到语义不同的新行；
- `proof_dep_text`：concept/definition 只扫 proof_text，不把 statement_full 里的
  “与 stmt:X 一致”一致性说明当成依赖。
"""
from __future__ import annotations

import re
from typing import Any, Mapping

from . import manuscriptids as MIDS
from . import schema as S


def preserve_manuscripts(order: Mapping[str, Any], *, root: Any,
                         known: Mapping[str, Any]) -> dict[str, dict[str, str]]:
    """逐族保留源稿号，并把稿件计数器抬到已用号+1。"""
    out: dict[str, dict[str, str]] = {}
    for family in MIDS.families():
        held = (order.get("families") or {}).get(family) or []
        already = (known.get("manuscripts") or {}).get(family) or {}
        for old in held:
            if old in already:
                continue
            out.setdefault(family, {})[old] = old
            key = MIDS.counter_key(family)
            with MIDS._LOCK:
                doc = MIDS._read_doc(root)
                counters = doc.setdefault("counters", {})
                try:
                    current = int(counters.get(key, 0))
                except (TypeError, ValueError):
                    current = 0
                target = int(str(old)) + 1 if str(old).isdigit() else current
                if target > current:
                    counters[key] = target
                    MIDS._write_doc(root, doc)
    return out


def preserve_tables(tx: Any, order: Mapping[str, Any], *,
                    known: Mapping[str, Any]) -> dict[str, dict[str, str]]:
    """逐表保留源主键号，并调事务的 `raise_counter_to` 抬计数器。"""
    out: dict[str, dict[str, str]] = {}
    for table in S.TABLES:
        info = S.TABLES[table]
        kind = info.get("id_kind")
        if not kind or kind not in S.ID_COUNTERS:
            continue
        already = (known.get("tables") or {}).get(table) or {}
        for old, _row in (order.get("tables") or {}).get(table) or []:
            if old in already:
                continue
            tx.raise_counter_to(kind, old)
            out.setdefault(table, {})[old] = old
    return out


class InheritStaleReferences(Exception):
    """重编号后旧引用会撞到语义不同的新行（受控失败；一个字节都不写）。"""

    def __init__(self, collisions: list[dict[str, Any]]) -> None:
        super().__init__("inherit_stale_references")
        self.collisions = collisions


def _stale_stmt_ref_collisions(tables: Mapping[str, Any],
                               by_table: Mapping[str, Mapping[str, str]]) -> list[dict[str, str]]:
    """当前证明正文里引用的旧 stmt 号：未继承、却恰好被别的源行领到同一个新号。"""
    stmt_map = dict(by_table.get("statements") or {})
    new_ids = set(stmt_map.values())
    out: list[dict[str, str]] = []
    for row in (tables.get("statements") or []):
        text = str(row.get("proof_text") or "")
        for old in sorted(set(re.findall(r"stmt:(\d{6})", text))):
            if old in stmt_map or old not in new_ids:
                continue
            owner = next((o for o, n in stmt_map.items() if n == old), "")
            out.append({"stmt_id": str(row.get("stmt_id") or ""), "ref": f"stmt:{old}",
                        "new_owner": owner})
    return out


def proof_dep_text(body: Mapping[str, Any]) -> str:
    """依赖扫描要看的正文：concept/definition 只取 proof_text，命题类取全文+证明。"""
    text = str(body.get("proof_text") or "")
    if str(body.get("kind") or "").strip() not in ("concept", "definition"):
        text = str(body.get("statement_full") or "") + "\n" + text
    return text


def preserve_refusal(closure: Mapping[str, Any], order: Mapping[str, Any]) -> dict[str, Any]:
    """`--preserve-ids` 只支持空目标单源首次继承：已有继承账时受控拒。"""
    return {"checked": False,
            "problems": ["preserve_ids 只支持空目标的单源首次继承："
                         "目标里已有该源的继承账，保留旧号会与已继承行/新号冲突"],
            "closure": closure, "plan": order, "counters": {}, "ledger": {},
            "written": {}, "readings": {}}


def stale_refusal(exc: "InheritStaleReferences", closure: Mapping[str, Any],
                  order: Mapping[str, Any]) -> dict[str, Any]:
    """旧引用碰撞的受控拒 payload（文案在这里，入口只转发）。"""
    return {"checked": False,
            "problems": [
                "inherit_stale_references：重编号后，签绑定证明正文里的旧 stmt 引用会"
                "撞上语义不同的新行（静默保留会造成概念错位）—— "
                + "；".join(f"stmt:{one['stmt_id']} 的正文引用 `{one['ref']}`，"
                           f"但新 `{one['ref']}` 是旧 {one['new_owner']} 的行"
                           for one in exc.collisions)
                + "。默认编号申领不允许这种静默错位：改用 `--preserve-ids` 保留源号"
                  "（空目标单源首次继承），或先修订源证明正文再继承。"],
            "closure": closure, "plan": order, "counters": {}, "ledger": {},
            "written": {}, "readings": {"stale_references": exc.collisions}}
