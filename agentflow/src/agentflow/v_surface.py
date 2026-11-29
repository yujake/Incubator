# -*- coding: utf-8 -*-
"""被引面：一份证明手稿引到的命题，一条一项（V 的只读面）。

## 为什么需要这一件（2026-11-28，审计 `temp/audit-ghv/REPORT.md` §2.3 的 ②）

`specs/v.py` 的 policy 此前教 V「台账里其它命题只读被引面」，而工具面做不到这件事：

- `fs.read(path)` 只吃路径，没有「只读那几条」的参数；
- 没有一件工具返回「这一份稿的被引面」；
- `table.get(table="statements", id=...)` 取的是一整行，行里带 `statement_full`
  与 `proof_text` —— 真机读数 4266 字节 / 34 个键（`temp/audit-ghv` 的 `p17_t303.py`）。

也就是说：提示词要求模型做一件工具做不到的事，模型只能自己去翻整行台账，把整份
证明正文带进上下文，读到的还不是「被引面」。这一件把那条口径变成一发调用：
只回被引命题的编号 / 标签 / 命题正文一行 / 等级 / F 在依赖行里的原话，
任何一份证明全文都不进返回。

## 口径（三处同源，不另写第二份）

- 依赖段读法：`depsection.parse_dependency_section`（与 B 的登记入口、V 的依赖面审计同一份）；
- 正文里的 `stmt:` 引用：`depsection.stmt_refs`（全仓唯一那条扫描）；
- 等级：`depsection.statement_grade`（按五位现算的唯一读口，不读历史列 `evidence_kind`）。

## 三态

`checked=False` + `why` = 这一问没查成（手稿读不出来 / 依赖段读不懂 / 台账读不出来）；
`checked=True` + `surface=[]` = 查过了、这一份稿一条都没引。两者不许折成同一句话
（空列表不等于「没查」）。

本模块是纯函数：不读盘、不碰 store，手稿正文与台账行都由调用方取好传进来
（与 `v_prompt.cold_start_prompt` 同一条纪律：接口上固定它能碰什么）。
"""

from __future__ import annotations

from typing import Any, Iterable, Mapping

from . import depsection as _DS
from .v_vocab import CITATION_DIGEST_CHARS

#: 被引面每一项的五个键（顺序即渲染顺序；判据按这一份表逐个核）。
#:
#: 刻意没有 `proof_text` / `statement_full`：被引面要的是「这一条说的什么」的
#: 一行摘要与「够不够格」，把整份证明带回去正是这一件要消掉的那件事。
SURFACE_ITEM_KEYS: tuple[str, ...] = (
    "stmt_id", "label", "statement_text", "grade", "dep_quote",
)

#: 读数信封的键（三条返回路径逐字相同 —— 少给键会让调用方把「没读数」读成「零」）。
READING_KEYS: tuple[str, ...] = (
    "checked", "proof_manuscript", "surface", "surface_n", "not_in_ledger",
    "why", "problems",
)

#: 没查成时每一格的初值（键必须与 `READING_KEYS` 逐字对上：少一格在那里就会 `KeyError`,
#: 于是"信封缺键"这件事在装配期就响亮地坏掉，而不是让调用方读到少一格）。
_READING_BLANKS: dict[str, Any] = {
    "checked": False, "proof_manuscript": "", "surface": [], "surface_n": 0,
    "not_in_ledger": [], "why": "", "problems": [],
}


def _surface_item(*, stmt_id: str, label: str, statement_text: str, grade: str,
                  dep_quote: str) -> dict[str, Any]:
    """被引面的一条（键与顺序都从 :data:`SURFACE_ITEM_KEYS` 来，不另写一份）。"""
    values = {"stmt_id": stmt_id, "label": label, "statement_text": statement_text,
              "grade": grade, "dep_quote": dep_quote}
    return {name: values[name] for name in SURFACE_ITEM_KEYS}


def empty_surface_reading(reason: str) -> dict[str, Any]:
    """没查成时的读数：键集合与查成了那一支逐字相同，`checked=False` + `why`。

    `proof_manuscript` 由调用方填（这一层不知道路径解析规则，也不该知道）。
    """
    out = {name: _READING_BLANKS[name] for name in READING_KEYS}
    out["why"] = str(reason or "")
    return out


def _one_line(text: Any, *, limit: int = CITATION_DIGEST_CHARS) -> str:
    """把一段正文压成一行（折叠空白 + 超长截断）。

    为什么压成一行：被引面是「一眼看这一条在说什么」，不是把命题正文整段搬过来；
    截断上界与 V 审查材料里那一份摘要同源（`v_vocab.CITATION_DIGEST_CHARS`），
    两处不各写一个数。
    """
    body = " ".join(str(text or "").split())
    if len(body) <= int(limit):
        return body
    return body[:int(limit)].rstrip() + f"……（以下截断，全文共 {len(body)} 字）"


def _rows_by_id(rows: Iterable[Mapping[str, Any]] | None) -> dict[str, dict[str, Any]]:
    """台账行按命题号索引（一次过；读不到给空字典，由 `checked` 说清是哪一档）。"""
    out: dict[str, dict[str, Any]] = {}
    for row in (rows or ()):
        if not isinstance(row, Mapping):
            continue
        sid = str(row.get("stmt_id") or "").strip()
        if sid and sid not in out:
            out[sid] = dict(row)
    return out


def surface_of(text: Any, *, statement_rows: Iterable[Mapping[str, Any]] | None,
               ledger_problem: str = "") -> dict[str, Any]:
    """手稿正文 + 台账行 ⇒ 被引面读数（纯函数）。

    被引面的射程 = 手稿 `## 依赖` 段登记的那几条 ∪ `## 证明` 正文里 `stmt:` 点到的
    那几条。为什么是并集：依赖段漏登记而正文点了，正是 V 该看见的那一类不一致 ——
    只读依赖段会把它藏起来，只读正文会丢掉 F 在依赖行里写的那句话。

    `dep_quote` 是 F 在依赖行「引用」那一列写的原话（正文点到、依赖段没登记的那几条
    是空串：没有那句话可给，不代表「F 说它无关」）。

    `ledger_problem` 非空 = 台账读不出来 ⇒ 等级 / 标签这一半没查成：`checked=False`，
    不拿空串冒充「没有等级」。
    """
    body = str(text or "")
    if not body.strip():
        return empty_surface_reading("手稿正文是空的（没有可读的那一份）⇒ 被引面读不出来")
    deps = _DS.parse_dependency_section(body)
    if deps.get("refused") or deps.get("problems"):
        return empty_surface_reading(
            str(deps.get("reason") or "") or "手稿的 `## 依赖` 段读不懂 ⇒ 被引面读不出来")
    if str(ledger_problem or "").strip():
        return empty_surface_reading(
            f"台账读不出来（{ledger_problem}）⇒ 等级与标签这一半没查成"
            "（不是「这一份稿没有引用」）")
    quotes: dict[str, str] = {}
    order: list[str] = []
    for row in (deps.get("rows") or []):
        sid = str(row.get("stmt_id") or "").strip()
        if not sid:
            continue
        if sid not in quotes:
            order.append(sid)
            quotes[sid] = str(row.get("quote") or "").strip()
    # 正文里点到、依赖段没登记的那几条：也进被引面（`dep_quote` 是空串）。
    proof_body = _DS.proof_body_reading(body).get("body") or ""
    for sid in _DS.stmt_refs(str(proof_body)):
        if sid in quotes:
            continue
        order.append(sid)
        quotes[sid] = ""
    by_id = _rows_by_id(statement_rows)
    items: list[dict[str, Any]] = []
    not_in_ledger: list[str] = []
    for sid in order:
        row = by_id.get(sid)
        if row is None:
            not_in_ledger.append(sid)
            items.append(_surface_item(stmt_id=sid, label="", statement_text="", grade="",
                                       dep_quote=quotes.get(sid, "")))
            continue
        items.append(_surface_item(
            stmt_id=sid,
            label=str(row.get("label") or ""),
            statement_text=_one_line(
                row.get("statement_text") or row.get("statement_full")),
            grade=_DS.statement_grade(row),
            dep_quote=quotes.get(sid, ""),
        ))
    return {
        "checked": True, "proof_manuscript": "", "surface": items,
        "surface_n": len(items), "not_in_ledger": not_in_ledger, "why": "",
        "problems": [],
    }
