# -*- coding: utf-8 -*-
"""对应表的「台账定义覆盖」读数（2026-12-20，O7 G 成文取证后加）。

## 现场（orientation-7，G 的 3 趟运行）

G 在 `sec:def` 里自己写了一整节定义（`K_3-factor`、强/弱三角定向、可行度集 F_n、
四种极值……），但：

- 台账 4 条 `kind=concept` 行一条也没进正文（无 `\\begin{definition}` 环境）也没进
  `MAPPING.json`（12 行全是 theorem/lemma）；
- 其中 `000006 color class`、`000007 maximal independent set`、`000008 C3-tiling`
  在 27 条在册证明里一次也没被 `stmt:` 引用；
- `000004 K3-factor` 被 `f-proof-000010` / `f-proof-000016` 与现行 B 稿
  `b-proof-000066`（对应表那行 `stmt:000027#p2`）引用，但它在 O7 是 **abandoned**
  （p23 有毛病被放弃）—— G 没有为它写定义行，也没有说明为何不用；
- 旧 `doc.write_mapping` 只核"正文里出现的定理类环境 ↔ 表里的一行"，定义写成散文
  就不存在环境、也就不存在要核的缺口；`mapping` 报 pass，10 条 warnings 里也没有
  "台账定义没落地"。

## 这个模块只做两件事（纯读）

1. **used-and-unmapped = 拦门**：对应表里每条非定义行（`ledger_id=stmt:<号>`）的
   现行证明文本里若出现 `stmt:<概念号>`（台账 `kind in concept/definition`），
   那么 rows 里必须有一条 `kind="definition"` 且 `ledger_id` 指向该概念的行。
   缺 ⇒ `uncovered`；`doc.write_mapping` 受控拒绝、一个字节不写，并在拒信里点名
   "哪条命题的证明引用了哪条台账定义、它的 status、该怎么补（definition 环境 +
   kind=definition 行，无 file）"。
2. **unused-active / abandoned-mapped = 读数（不拦）**：其余 active 概念未被引用时
   列进 `unused_active`，写成功后进 `warnings`（G/M 必须看见"台账有定义没被用"）；
   被引用的概念是 abandoned 时，即使 G 补了定义行，也进 `abandoned_mapped` 提醒
   （定义行只能追到一条已放弃的台账行）。

三态：没有 store / statements 读不成 ⇒ `checked=False`（不是"没有概念"）；
空 rows / 没有概念行 ⇒ `checked=True, concepts=[]`（合法初态）。
"""
from __future__ import annotations

import re
from typing import Any, Mapping, Sequence

_STMT_REF = re.compile(r"stmt:(\d{6})\b")
_CONCEPT_KINDS = ("concept", "definition")


def _get(row: Any, key: str, default: Any = None) -> Any:
    if isinstance(row, Mapping):
        return row.get(key, default)
    return getattr(row, key, default)


def _proof_text(ledger_row: Mapping[str, Any], proof_no: int) -> str:
    """这一行第 proof_no 份证明的现行正文（`proof_text` + `proofs[]` 两份都读）。"""
    parts: list[str] = []
    if int(proof_no or 1) == 1:
        parts.append(str(ledger_row.get("proof_text") or ""))
    for one in (ledger_row.get("proofs") or ()):
        if not isinstance(one, Mapping):
            continue
        try:
            no = int(one.get("proof_no") or 1)
        except (TypeError, ValueError):
            no = 1
        if no != int(proof_no or 1):
            continue
        parts.append(str(one.get("proof_text") or one.get("text") or ""))
    if not "".join(parts).strip():
        # 老行没有分号/正文时退回整行 proof_text（口径与 `_proof_body_present` 同向）。
        parts.append(str(ledger_row.get("proof_text") or ""))
    return "\n".join(parts)


def ledger_definition_coverage(*, store: Any, rows: Sequence[Any]) -> dict[str, Any]:
    """台账定义 × 对应表覆盖的只读读数；返回见模块 docstring。"""
    out: dict[str, Any] = {
        "checked": False, "rows": len(list(rows or ())), "concepts": [],
        "uncovered": [], "unused_active": [], "abandoned_mapped": [],
        "reason": "",
    }
    if store is None:
        out["reason"] = "没有 store ⇒ 台账定义覆盖没查成（不是「没有概念」）"
        return out
    try:
        raw_rows = [dict(r) for r in store.rows("statements")]
    except Exception as exc:  # noqa: BLE001 —— 读不成不折成"没有概念"
        out["reason"] = f"statements 读不出来（{type(exc).__name__}: {exc}）"
        return out
    by_id = {str(r.get("stmt_id") or ""): r for r in raw_rows}
    concept_rows = [r for r in raw_rows
                    if str(r.get("kind") or "") in _CONCEPT_KINDS and str(r.get("stmt_id") or "")]
    mapped_defs: dict[str, list[str]] = {}
    referenced: dict[str, list[str]] = {}
    row_list = list(rows or ())
    for row in row_list:
        kind = str(_get(row, "kind") or "")
        ledger_id = str(_get(row, "ledger_id") or "")
        if not ledger_id.startswith("stmt:"):
            continue
        sid = ledger_id[len("stmt:"):].split("#", 1)[0].strip()
        if kind == "definition":
            if sid:
                mapped_defs.setdefault(sid, []).append(str(_get(row, "label") or ""))
            continue
        if sid not in by_id:
            continue
        try:
            proof_no = int(_get(row, "proof_no") or by_id[sid].get("proof_no") or 1)
        except (TypeError, ValueError):
            proof_no = 1
        text = _proof_text(by_id[sid], proof_no)
        for hit in _STMT_REF.findall(text):
            cid = hit.strip()
            if cid in by_id and by_id[cid] is not by_id[sid]:
                referenced.setdefault(cid, [])
                if ledger_id not in referenced[cid]:
                    referenced[cid].append(ledger_id)

    concept_ids = {str(r.get("stmt_id") or "") for r in concept_rows}
    # 被引用的概念也认：即使它在 statements 里 kind 不是 concept/definition（防旧数据）。
    for cid in sorted(referenced):
        if cid not in concept_ids and str(by_id[cid].get("kind") or "") in _CONCEPT_KINDS:
            concept_rows.append(by_id[cid])
            concept_ids.add(cid)

    concepts: list[dict[str, Any]] = []
    for c in concept_rows:
        cid = str(c.get("stmt_id") or "")
        status = str(c.get("status") or "")
        label = str(c.get("label") or "")
        refs = list(referenced.get(cid, []))
        mapped = list(mapped_defs.get(cid, []))
        one = {"stmt_id": cid, "label": label, "status": status,
               "referenced_by": refs, "mapped_by": mapped,
               "uncovered": bool(refs) and not mapped}
        concepts.append(one)
        if one["uncovered"]:
            out["uncovered"].append(one)
        if status == "active" and not refs and not mapped:
            out["unused_active"].append(one)
        if mapped and status in ("abandoned", "superseded", "refuted"):
            out["abandoned_mapped"].append(one)
    out["checked"] = True
    out["concepts"] = concepts
    out["reason"] = (
        f"台账 {len(concept_rows)} 条概念/定义：被证明引用 {len(referenced)} 条，"
        f"缺定义行 {len(out['uncovered'])} 条；active 未用 {len(out['unused_active'])} 条；"
        f"已放弃却被映射 {len(out['abandoned_mapped'])} 条")
    return out


def uncovered_message(cov: Mapping[str, Any]) -> str:
    """拒信正文：逐条点名定义号、标签、状态、哪几条对应表行引用了它。"""
    lines: list[str] = []
    for one in cov.get("uncovered") or ():
        refs = "、".join(str(x) for x in (one.get("referenced_by") or ()))
        lines.append(f"`stmt:{one.get('stmt_id')}`（{one.get('label') or '（无标签）'}，"
                     f"status={one.get('status') or '?'}）被对应表里的 {refs} 的证明引用，"
                     "但 rows 里没有 kind=\"definition\"、ledger_id=\"stmt:"
                     f"{one.get('stmt_id')}\" 的行")
    return ("对应表缺台账定义覆盖：" + "；".join(lines)
            + "。请把这些定义写成正文 `\\begin{definition}` 环境（可附 label），并在 rows 里加一行 "
              "`{kind:\"definition\", label:<正文 label>, env_no:<编号>, ledger_id:\"stmt:<概念号>\", "
              "proof_no:1, citation_loc_reason:…}`（定义行没有证明稿，不填 file）；"
              "若该概念 status=abandoned，定义行仍需在附录里如实追到它，并在正文/回执说明只沿用术语、"
              "不把它当已证结论。一个字节都没写。")


def warnings(cov: Mapping[str, Any]) -> list[str]:
    """写成功后的非阻断读数：未用 active 概念、映射到已放弃概念的定义行。"""
    out: list[str] = []
    if not cov.get("checked"):
        return out
    unused = list(cov.get("unused_active") or ())
    if unused:
        names = "、".join(f"stmt:{x.get('stmt_id')}（{x.get('label') or '?'}）" for x in unused[:8])
        out.append(f"台账有 {len(unused)} 条 active 概念未被正文定义/对应表引用：{names}"
                   "；若确实不用，请在 final/回执写明理由（不拦门，但必须可见）")
    for one in (cov.get("abandoned_mapped") or ()):
        out.append(f"定义行 `{one.get('mapped_by')}` 映射到已放弃概念 stmt:{one.get('stmt_id')}"
                   f"（{one.get('label') or '?'}，status={one.get('status')}）：只可沿用术语，"
                   "不许把它当已证结论")
    return out
