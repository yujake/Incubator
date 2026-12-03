# -*- coding: utf-8 -*-
"""一条命题（或一组命题）通过依赖闭包「实际用到」的文献 —— 参考文献的唯一机器来源。

## 为什么需要（2026-12-03 真机 `paper-rewrite-4`）

G 写参考文献时看的是 `literature` 表（6 行），于是它挑了 3 条抄进 `\\bibitem` ——
「与正文真正用到谁没有关系」：那一趟 126 条依赖边里「没有一条指向文献」
（`source_lit_id` 全空），而 122 条命题行各自带 `source_lit_id`。
也就是说"这条定理用到哪篇文献"这件事，靠顺着依赖边追是追不到的；
它藏在「命题行的 `source_lit_id`」 上，要沿依赖闭包把它们收集起来。

业主 2026-12-03：「G 写参考文献时是否是追那些所用命题的依赖追到的参考文献？如果麻烦，
请让 C 给证明链时写明依赖的文献，且标注哪条命题引了谁」。

## 口径（与 `dependency_use` / `proof_chain` 同一把尺）

- 目标集合 = 论文里出现的命题（G 给 label / stmt 号，或 C 给的链上节点）；
- 闭包 = 沿 `dependencies` 的 `used_by → source_stmt_id` 走（有向），深度有上限；
- 每走到一条命题，就把它的 `source_lit_id`（若在册）记一笔：`cited_by` 记「是哪条命题说的」，
  `via` 记从目标到它的那条路径（首元素是目标）；
- 文献必须在册（`literature` 表里找得到）—— 不在册的点名，不静默丢。

三态：`statements` / `dependencies` / `literature` 任一读不成 ⇒ `checked=False`（没查成），
不许折成"没有参考文献"。
"""

from __future__ import annotations

from typing import Any, Iterable, Mapping, Sequence

#: 闭包深度上限（与 `proof_chain` 的缺省同量级；再深就不是"这条结论用的文献"了）。
DEFAULT_MAX_DEPTH = 6


def _rows(store: Any, table: str) -> tuple[list[dict[str, Any]] | None, str]:
    try:
        return [dict(r) for r in store.rows(table)], ""
    except Exception as exc:  # noqa: BLE001 —— 读不成 = 没查成
        return None, f"{table} 读不成（{type(exc).__name__}: {exc}）"


def _bare(value: Any) -> str:
    text = str(value or "").strip()
    return text[5:] if text.startswith("stmt:") else text


def citation_chain(store: Any, targets: Iterable[Any], *,
                   max_depth: int = DEFAULT_MAX_DEPTH) -> dict[str, Any]:
    """`targets` 的依赖闭包里出现过的文献，逐条记 `cited_by`（哪条命题引了它）与 `via`（怎么走到）。"""
    out: dict[str, Any] = {"checked": False, "targets": [], "rows": [], "missing_lit": [],
                           "problems": [], "why": ""}
    stmts, p1 = _rows(store, "statements")
    deps, p2 = _rows(store, "dependencies")
    lits, p3 = _rows(store, "literature")
    problems = [p for p in (p1, p2, p3) if p]
    if problems:
        out.update(problems=problems, why="；".join(problems) + " ⇒ 这一格没查成（不是「没有文献」）")
        return out
    want = [str(_bare(t)) for t in (targets or ()) if str(t or "").strip()]
    out["targets"] = want
    if not want:
        out["why"] = "没有给目标命题 ⇒ 没有可追的起点"
        return out
    by_id = {str(r.get("stmt_id") or ""): r for r in stmts or []}
    lit_by_id = {str(r.get("lit_id") or ""): r for r in lits or []}
    edges: dict[str, list[str]] = {}
    for dep in deps or []:
        src = str(dep.get("source_stmt_id") or "").strip()
        users = [str(dep.get("used_by") or ""), str(dep.get("stmt_id") or "")]
        for user in users:
            user = _bare(user)
            if user and src:
                edges.setdefault(user, []).append(src)
    found: dict[str, dict[str, Any]] = {}
    seen: set[tuple[str, int]] = set()
    queue: list[tuple[str, list[str], int]] = [(t, [t], 0) for t in want]
    steps = 0
    while queue:
        node, path, depth = queue.pop(0)
        if (node, depth) in seen or depth > max_depth:
            continue
        seen.add((node, depth))
        steps += 1
        row = by_id.get(node) or {}
        lit = str(row.get("source_lit_id") or "").strip()
        if lit:
            entry = found.setdefault(lit, {"lit_id": lit, "cited_by": [], "via": []})
            if node not in entry["cited_by"]:
                entry["cited_by"].append(node)
            if path not in entry["via"]:
                entry["via"].append(list(path))
        for nxt in edges.get(node, []):
            if nxt and nxt not in path:
                queue.append((nxt, path + [nxt], depth + 1))
    rows: list[dict[str, Any]] = []
    for lit_id, entry in sorted(found.items()):
        meta = lit_by_id.get(lit_id)
        if meta is None:
            out["missing_lit"].append(lit_id)
            continue
        rows.append({
            "lit_id": lit_id,
            "title": str(meta.get("title") or ""),
            "year": meta.get("year"),
            "authors": str(meta.get("authors") or ""),
            "cited_by": entry["cited_by"],
            "via": entry["via"][:5],
        })
    out.update(checked=True, rows=rows)
    if not rows:
        out["why"] = (f"追了 {steps} 个节点（深度 ≤{max_depth}）：闭包里没有一条命题带在册的 "
                      "`source_lit_id` ⇒ 这一组结论不依赖已入库文献")
    return out
