# -*- coding: utf-8 -*-
"""一条命题（或一组）的依赖闭包里**实际用到**的东西 —— 文献、数值证明、定义、命题。

## 为什么需要（2026-12-03 真机 `paper-rewrite-4`）

G 写参考文献时看的是 `literature` 表（6 行），挑了 3 条抄进 `\\bibitem` —— 与正文真正
用到谁没有关系：那一趟 126 条依赖边里**没有一条指向文献**（`source_lit_id` 全空），
122 条命题行各自带 `source_lit_id`。也就是说"这条定理用到哪篇文献 / 哪份数值证明 /
哪条定义"这件事，靠顺着依赖边追是追不到文献节点的，它藏在**命题行的 `source_lit_id`**
与**依赖边的另一端**上，要沿依赖闭包把它们收集起来、**分类**摆出来。

业主 2026-12-03 两次口径：
- 「G 写参考文献时是否是追那些所用命题的依赖追到的？如果麻烦，请让 C 给证明链时写明
  依赖的文献，且标注哪条命题引了谁」；
- 「依赖的文献、**数值证明**等等都要反映出来」。

## 口径（与 `dependency_use` / `proof_chain` 同一把尺）

- 目标集合 = 论文里出现的命题（G 给 stmt 号，或 C 给的链上节点）；
- 闭包 = 沿 `dependencies` 的 `used_by → source_*` 走（有向），深度有上限；
- 每条边按另一端分成四类收：
  - `source_lit_id` ⇒ `rows`（文献，带 `cited_by` / `via`）；
  - `source_experiment_id` ⇒ `experiments`（数值证明：E 的穷举读数，带 `cited_by` / `via`）；
  - `source_stmt_id` 且 `kind=concept` ⇒ `definitions`（定义/概念）；
  - `source_stmt_id` 其余 ⇒ `propositions`（命题）；
- 每走到一条命题，还把它的 `source_lit_id` 记进文献那一格（"这一条命题引自哪篇"）；
- 文献必须在册（`literature` 表里找得到），不在册的点名进 `missing_lit`。

三态：`statements` / `dependencies` / `literature` 任一读不成 ⇒ `checked=False`，
不许折成"没有参考文献 / 没有数值证明"。
"""

from __future__ import annotations

from typing import Any, Iterable

#: 闭包深度上限（与 `proof_chain` 的缺省同量级；再深就不是"这条结论用的东西"了）。
DEFAULT_MAX_DEPTH = 6


def _rows(store: Any, table: str) -> tuple[list[dict[str, Any]] | None, str]:
    try:
        return [dict(r) for r in store.rows(table)], ""
    except Exception as exc:  # noqa: BLE001 —— 读不成 = 没查成
        return None, f"{table} 读不成（{type(exc).__name__}: {exc}）"


def _bare(value: Any) -> str:
    text = str(value or "").strip()
    return text[5:] if text.startswith("stmt:") else text


def provenance_chain(store: Any, targets: Iterable[Any], *,
                     max_depth: int = DEFAULT_MAX_DEPTH) -> dict[str, Any]:
    """`targets` 的依赖闭包里出现过的东西，按类别逐条给 `cited_by` 与 `via`。"""
    out: dict[str, Any] = {
        "checked": False, "targets": [], "rows": [], "missing_lit": [],
        "experiments": [], "definitions": [], "propositions": [],
        "problems": [], "why": "",
    }
    stmts, p1 = _rows(store, "statements")
    deps, p2 = _rows(store, "dependencies")
    lits, p3 = _rows(store, "literature")
    exps, p4 = _rows(store, "experiments")
    problems = [p for p in (p1, p2, p3, p4) if p]
    if problems:
        out.update(problems=problems,
                   why="；".join(problems) + " ⇒ 这一格没查成（不是「没有这类依赖」）")
        return out
    want = [str(_bare(t)) for t in (targets or ()) if str(t or "").strip()]
    out["targets"] = want
    if not want:
        out["why"] = "没有给目标命题 ⇒ 没有可追的起点"
        return out
    by_id = {str(r.get("stmt_id") or ""): r for r in stmts or []}
    lit_by_id = {str(r.get("lit_id") or ""): r for r in lits or []}
    exp_by_id = {str(r.get("exp_id") or ""): r for r in exps or []}
    edges: dict[str, list[dict[str, str]]] = {}
    for dep in deps or []:
        user = _bare(dep.get("used_by") or dep.get("stmt_id") or "")
        if not user:
            continue
        src = str(dep.get("source_stmt_id") or "").strip()
        lit = str(dep.get("source_lit_id") or "").strip()
        exp = str(dep.get("source_experiment_id") or "").strip()
        if src:
            edges.setdefault(user, []).append({"kind": "stmt", "id": src, "edge": str(dep.get("dep_id") or "")})
        elif lit:
            edges.setdefault(user, []).append({"kind": "lit", "id": lit, "edge": str(dep.get("dep_id") or "")})
        elif exp:
            edges.setdefault(user, []).append({"kind": "exp", "id": exp, "edge": str(dep.get("dep_id") or "")})
    lit_hits: dict[str, dict[str, Any]] = {}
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
        kind = str(row.get("kind") or "")
        if node in py_id_set(by_id):
            bucket = "definitions" if kind == "concept" else "propositions"
            entry = {"stmt_id": node, "kind": kind, "label": str(row.get("label") or ""),
                     "cited_by": [], "via": []}
            for item in out[bucket]:
                if item["stmt_id"] == node:
                    entry = item
                    break
            else:
                out[bucket].append(entry)
            parent = path[-2] if len(path) > 1 else ""
            if parent and parent not in entry["cited_by"]:
                entry["cited_by"].append(parent)
            if path not in entry["via"]:
                entry["via"].append(list(path))
        lit = str(row.get("source_lit_id") or "").strip()
        if lit:
            item = lit_hits.setdefault(lit, {"lit_id": lit, "cited_by": [], "via": []})
            if node not in item["cited_by"]:
                item["cited_by"].append(node)
            if path not in item["via"]:
                item["via"].append(list(path))
        for nxt in edges.get(node, []):
            nxt_id = nxt["id"]
            if nxt["kind"] == "lit":
                item = lit_hits.setdefault(nxt_id, {"lit_id": nxt_id, "cited_by": [], "via": []})
                if node not in item["cited_by"]:
                    item["cited_by"].append(node)
                if path not in item["via"]:
                    item["via"].append(list(path))
                continue
            if nxt["kind"] == "exp":
                item = next((x for x in out["experiments"] if x["exp_id"] == nxt_id), None)
                if item is None:
                    item = {"exp_id": nxt_id, "claim": str((exp_by_id.get(nxt_id) or {}).get("claim") or ""),
                            "cited_by": [], "via": []}
                    out["experiments"].append(item)
                if node not in item["cited_by"]:
                    item["cited_by"].append(node)
                if path not in item["via"]:
                    item["via"].append(list(path))
                continue
            if nxt_id and nxt_id not in path:
                queue.append((nxt_id, path + [nxt_id], depth + 1))
    for lit_id, entry in sorted(lit_hits.items()):
        meta = lit_by_id.get(lit_id)
        if meta is None:
            out["missing_lit"].append(lit_id)
            continue
        out["rows"].append({
            "lit_id": lit_id,
            "title": str(meta.get("title") or ""),
            "year": meta.get("year"),
            "authors": str(meta.get("authors") or ""),
            "cited_by": entry["cited_by"],
            "via": entry["via"][:5],
        })
    out["checked"] = True
    if not (out["rows"] or out["experiments"] or out["definitions"] or out["propositions"]):
        out["why"] = (f"追了 {steps} 个节点（深度 ≤{max_depth}）：闭包里没有任何依赖"
                      "（这一条结论没有用到别的东西）")
    return out


def py_id_set(by_id: dict[str, Any]) -> set[str]:
    """在册命题号的集合（单独一层，读起来比内联 `in by_id` 清楚）。"""
    return set(by_id)


def citation_chain(store: Any, targets: Iterable[Any], *,
                   max_depth: int = DEFAULT_MAX_DEPTH) -> dict[str, Any]:
    """兼容名：文献那一格（`rows`）的旧入口，返回同一份读数。"""
    return provenance_chain(store, targets, max_depth=max_depth)
