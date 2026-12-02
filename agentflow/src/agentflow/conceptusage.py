# -*- coding: utf-8 -*-
"""零引用概念：B 的收工读数（"抽了但没被任何依赖面用到"的那一批，点名 + 计数）。

## 这一屏回答什么

真机第二趟（`projects/paper-rewrite-3`，2026-12-02）的现场：`statements` 从 29 行涨到
176 行，新增 147 行里有 140 条是 `origin=external_lit` 的概念（按文献 49/30/29/21/9/1/1，
6 批，峰值 30 条/分钟）；而这 140 条一条都没有出现在 `dependencies` 的任何一头，
141/147 条新增命题 `proof_text` 为空。取证判据把这一半钉成缺陷（`temp/forensic-inherit/REPORT.md`
Q3）：文献抽取本身是设计，抽完不落用途是缺陷 —— 它把 B/V 的时间与上下文吃掉了，
却没进任何证明。

## 这一屏凭什么不是"再抽一批"的建议

它不改收录口径、不拦任何动作，只把已经落库的那批按"有没有被依赖面用到"分两堆，
并点名零引用的那一堆（条数 + 前 5 个号）。缺的那一句是"下一轮只登记「将被用到」的概念"：
登记时说明用在哪一篇稿 / 哪一条依赖；说不出的，别再抽同类。

## 三态（这一屏的全部意义）

| 盘上情形 | 返回 | 不许写成 |
|---|---|---|
| `statements` 读不出来 | `checked=false` / `state="unknown"` / `orphan_count=null` | 「零引用 0 条」 |
| `dependencies` 读不出来 | 同上 | 「没有依赖面 ⇒ 全都是引用不到的」（同一种折叠，方向相反） |
| 两张表都读得到 | `state="computed"`，逐条点名 | — |

「读不到」与「查过了、是 0 条」在这里方向完全相反：前者要 B 先修读口，后者才轮到
"别再抽同类"。把前者折成后者，等于让一个坏掉的读口替 B 的收录习惯背锅。
"""
from __future__ import annotations

from typing import Any

#: 零引用清单里点名前几个号（判据 d 的读点："条数 + 前 5 个号"）。
ORPHAN_SAMPLE = 5

#: 概念行的 kind（`statements` 里概念与命题同表）。
CONCEPT_KIND = "concept"

#: 从文献里抽进来的那一片（`origin` 的两档之一；另一档是 `own_result`）。
FROM_LIT_ORIGIN = "external_lit"


def _bare(value: Any) -> str:
    """台账 id 归一成裸号：`stmt:000037` / `stmt:000037#p2` / `000037` ⇒ `000037`。

    为什么必须撕锚点：`dependencies.used_by` 里有 `stmt:000010#p2` 这种"第 2 条证明
    路径"的写法（与 `closing` / `ledgerassets` 同一份口径）。不归一的话，一条被引用的
    概念会被读成"零引用" —— 方向正好反了。
    """
    text = str(value or "").strip()
    if text.startswith("stmt:"):
        text = text[5:]
    return text.split("#", 1)[0].strip()


def _cited(rows: Any) -> set[str]:
    """依赖面两头（`used_by` / `source_stmt_id`）出现过的命题号集合。"""
    cited: set[str] = set()
    for row in rows or ():
        if not isinstance(row, dict):
            continue
        for key in ("used_by", "source_stmt_id"):
            one = _bare(row.get(key))
            if one:
                cited.add(one)
    return cited


def orphan_ids(from_lit: Any, cited: Any) -> list[str]:
    """「抽了但没被依赖面用到」的命题号（升序）。

    它是这条判据唯一的实现点：反真空用例只打这一处桩（把它换成"恒不点名"），
    看收工读数是不是跟着红 —— 与 `closing_final_authority` 那一族同一套纪律。
    """
    hit = set(cited or ())
    ids: set[str] = set()
    for row in from_lit or ():
        if not isinstance(row, dict):
            continue
        one = _bare(row.get("stmt_id"))
        if one and one not in hit:
            ids.add(one)
    return sorted(ids)


def concept_usage(store: Any) -> dict[str, Any]:
    """零引用概念的读数（只读）。返回见模块 docstring。

    返回键：`checked` / `state`（`computed` | `unknown`）/ `why` / `note` /
    `concepts_total` / `from_lit_total` / `cited_statements` / `orphan_count` /
    `orphans`（零引用的 external_lit 概念号，升序）/ `sample`（前 `ORPHAN_SAMPLE` 个）。
    `state="unknown"` 时 `orphan_count` 与 `orphans` / `sample` 都是 `None`。
    """
    out: dict[str, Any] = {
        "checked": True, "state": "computed", "why": "",
        "note": ("这是「抽了但没被任何依赖面用到」的清单，不是一道闸："
                 "拦不拦由 B 与 M 判，本模块只点名与计数"),
        "concepts_total": 0, "from_lit_total": 0, "cited_statements": 0,
        "orphan_count": 0, "orphans": [], "sample": [],
    }
    problems: list[str] = []
    statements: list[dict[str, Any]] = []
    dependencies: list[dict[str, Any]] = []
    try:
        statements = [dict(r) for r in (store.rows("statements") or ())]
    except Exception as exc:  # noqa: BLE001 —— 读不成 = 没查成
        problems.append(f"statements 表读不出来（{type(exc).__name__}: {exc}）")
    try:
        dependencies = [dict(r) for r in (store.rows("dependencies") or ())]
    except Exception as exc:  # noqa: BLE001 —— 读不成 = 没查成
        problems.append(f"dependencies 表读不出来（{type(exc).__name__}: {exc}）")
    if problems:
        out.update(checked=False, state="unknown",
                   why=("；".join(problems) + " ⇒ 这一格是 unknown"
                        "（不折成「零引用」那一档，也不折成「全都没被引用」）"),
                   orphan_count=None, orphans=None, sample=None)
        return out

    cited = _cited(dependencies)
    concepts = [r for r in statements if str(r.get("kind") or "") == CONCEPT_KIND]
    from_lit = [r for r in concepts if str(r.get("origin") or "") == FROM_LIT_ORIGIN]
    orphans = orphan_ids(from_lit, cited)
    out.update(concepts_total=len(concepts), from_lit_total=len(from_lit),
               cited_statements=len(cited),
               orphan_count=len(orphans), orphans=orphans,
               sample=orphans[:ORPHAN_SAMPLE])
    if not orphans:
        out["why"] = "查过了：external_lit 概念每一条都在依赖面上出现过"
    return out


def render_concept_block(reading: Any) -> str:
    """把读数渲染成 B 提示词里那一段（B 名下没有 external_lit 概念 ⇒ 空串）。

    三态：没查成 ⇒ 明写「unknown」，不给条数、也不给"零引用"这四个字。
    """
    data = dict(reading or {})
    if not data.get("checked", True):
        return ("【零引用概念（收工读数）】这一格没查成：" + str(data.get("why") or "没查成")
                + "\n- 这一拍不把它读成「零引用」那一档（没查成 ≠ 没有）："
                "先把 `statements` / `dependencies` 的读口修好，再按这一格处置。\n")
    from_lit = int(data.get("from_lit_total") or 0)
    if from_lit <= 0:
        return ""
    orphans = int(data.get("orphan_count") or 0)
    sample = [str(x) for x in (data.get("sample") or ())]
    lines = ["【零引用概念（收工读数）】",
             "- 判据：`statements` 里 `kind=concept` ∧ `origin=external_lit` 的行，"
             "在 `dependencies` 的两头（`used_by` / `source_stmt_id`，撕掉 `#p2` 这类路径锚）"
             "都没出现过 ⇒ 这是「抽了但没被任何依赖面用到」的那一批。"]
    if orphans:
        ratio = (f"{orphans / from_lit:.0%}" if from_lit else "—")
        head = "、".join(f"stmt:{x}" for x in sample) or "（没有可点的号）"
        lines.append(f"- 读数：external_lit 概念 {from_lit} 条，零引用 {orphans} 条"
                     f"（占 {ratio}）；前 {len(sample)} 个号：{head}。")
        lines.append("- 收工前这一格要说清：抽了却没有任何依赖面引用的概念，既不是结论、"
                     "也不是证据 —— 它只把台账撑长，把上下文与步数花在没有被任何证明用到的东西上。")
        lines.append("- 下一轮的约束（不是建议）：登记 external_lit 概念时说明**它用在哪一篇稿 / "
                     "哪一条依赖**（`manuscripts/<角色>/*.md` 的 `## 依赖` 段，或 `dependencies` 面）；"
                     "说不出的别再抽同类 —— 只为「将被用到」的概念落行。")
    else:
        lines.append(f"- 读数：external_lit 概念 {from_lit} 条，零引用 0 条"
                     "（每一条都在依赖面上出现过）。")
    return "\n".join(lines) + "\n"


__all__ = ["CONCEPT_KIND", "FROM_LIT_ORIGIN", "ORPHAN_SAMPLE",
           "concept_usage", "render_concept_block"]
