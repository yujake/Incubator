# -*- coding: utf-8 -*-
"""对应表的「台账定义覆盖」读数与写前门（2026-12-20，O7 G 成文取证后加）。

## 现场（orientation-7，G 的 3 趟运行）

G 在 `sec:def` 里自己写了一整节定义（`K_3-factor`、强/弱三角定向、可行度集 F_n、
四种极值……），但：

- 台账 4 条 `kind=concept` 行一条也没进正文（无 `\\begin{definition}` 环境）也没进
  `MAPPING.json`（12 行全是 theorem/lemma）；
- `000006 color class`、`000007 maximal independent set`、`000008 C3-tiling`
  在 27 条在册证明里一次也没被 `stmt:` 引用；
- `000004 K3-factor` 被现行 B 稿 `b-proof-000066`（对应表 `stmt:000027#p2` 的证明）
  引用，但它在 O7 是 abandoned（p23 有毛病被放弃）—— G 没有写定义行，也没有说明；
- 旧 `doc.write_mapping` 只核"正文定理类环境 ↔ 表行"；定义写成散文就没有环境、没有
  缺口；`mapping` 报 pass，H/closing 没有定义覆盖格。

## 用户口径（2026-12-20 晚）

「G 需保证定义也均来自台账；缺定义时 G 应当让 D 去生产。」

所以这个模块的判据不是"建议把定义补上"，而是：

1. 所有 `definition` 映射行必须指向一条 active 的台账 concept/definition 行
   （`ledger_id=stmt:<号>`；missing / kind 不是 concept|definition / status 不是
   active ⇒ `invalid_definition_rows`）。G 不许把定义挂到 theorem 上，也不许挂到
   abandoned 概念上，更不许自造定义。
2. 论文定义节不能是手写散文：正文里存在标题含 `definition`/`定义` 的
   `\\section`（O7：`Definitions and notation`），而这一节里 0 个
   `\\begin{definition}` 环境 ⇒ `definitions_not_envs`。定义必须用 definition 环境
   渲染，并与映射行一一对应（环境↔行由 papermapping 原判据核）。
3. 被映射定理/引理的现行证明所引用的台账定义必须被覆盖：扫描每条非定义行
   （`ledger_id=stmt:<号>`）的现行证明正文里的 `stmt:<概念号>`：
   - 概念是 active 而 rows 没有 definition 行 ⇒ `uncovered`；
   - 概念是 abandoned/superseded/refuted/非概念 ⇒ `blocked_referenced`（即使 G
     补了 definition 行也不行：定义不来自有效台账）。
4. 读数（不单独拦）：active 且既未被引用也未被映射 ⇒ `unused_active`；
   定义行指向已放弃概念 ⇒ 同时进 `abandoned_mapped`（它已在 invalid 里被拦）。

## 缺定义时怎么办（写进拒信）

G 不要自己写定义：用 `conductor.summon` 把 D 召来生产缺失的台账定义
（`G→D` 是 G 的出边；D 可再派 F 起草、由 B 登记/收录成 active 的
`statements.kind=concept|definition` 行——G 没有 A/E/F/B 的直接边）。拿到 D 交回的
`stmt:<号>` 与在册 active 概念后，G 再把它们写成 `\\begin{definition}` 环境并加
`kind="definition"` 的映射行（无 `file`）。D 没交回之前，写口拒绝、一个字节不写。

三态：没有 store / statements 读不成 ⇒ `checked=False`（不是"没有概念"）；
空 rows / 没有概念行 ⇒ `checked=True, concepts=[]`（合法初态）。
"""
from __future__ import annotations

import re
from typing import Any, Mapping, Sequence

_STMT_REF = re.compile(r"stmt:(\d{6})\b")
_CONCEPT_KINDS = ("concept", "definition")
_SECTION_RE = re.compile(r"\\section\*?\{([^{}]*)\}")
_DEF_TITLE_RE = re.compile(r"definition|定义", re.I)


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
        parts.append(str(ledger_row.get("proof_text") or ""))
    return "\n".join(parts)


def _definition_section(paper_text: str) -> dict[str, Any]:
    """正文定义节的字面读数：有没有 definition 标题的 section / 节内 definition 环境数。"""
    text = str(paper_text or "")
    if not text.strip():
        return {"checked": False, "found": False, "title": "", "env_count": 0,
                "has_env": False, "why": "没给正文（项目里没有 main.tex）"}
    heads = list(_SECTION_RE.finditer(text))
    for i, m in enumerate(heads):
        title = str(m.group(1) or "").strip()
        if not _DEF_TITLE_RE.search(title):
            continue
        end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
        body = text[m.end():end]
        body_nc = re.sub(r"(?m)%.*$", "", body)
        envs = len(re.findall(r"\\begin\{definition\}", body_nc))
        return {"checked": True, "found": True, "title": title,
                "env_count": envs, "has_env": envs > 0, "why": ""}
    return {"checked": True, "found": False, "title": "", "env_count": 0,
            "has_env": False, "why": "正文没有标题含 definition/定义 的 section"}


def ledger_definition_coverage(*, store: Any, rows: Sequence[Any],
                               paper_text: str = "") -> dict[str, Any]:
    """台账定义 × 对应表 × 正文定义节的只读读数；返回见模块 docstring。"""
    out: dict[str, Any] = {
        "checked": False, "rows": len(list(rows or ())), "concepts": [],
        "uncovered": [], "blocked_referenced": [], "invalid_definition_rows": [],
        "definitions_not_envs": [], "unused_active": [], "abandoned_mapped": [],
        "definition_section": {}, "reason": "",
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
                mapped_defs.setdefault(sid, []).append(str(_get(row, "label") or ledger_id))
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
    for cid in sorted(referenced):
        if cid not in concept_ids and str(by_id[cid].get("kind") or "") in _CONCEPT_KINDS:
            concept_rows.append(by_id[cid])
            concept_ids.add(cid)
    # 旧夹具/旧行常常不写 status 格（只写 kind=concept）；缺省按 active 读（待办行才写
    # abandoned/superseded/refuted）。不把"没写"折成"不是 active"。
    def _active(row: Mapping[str, Any]) -> bool:
        return str(row.get("status") or "") in ("", "active")

    active = {str(r.get("stmt_id") or "") for r in concept_rows if _active(r)}

    concepts: list[dict[str, Any]] = []
    for c in concept_rows:
        cid = str(c.get("stmt_id") or "")
        status = str(c.get("status") or "active")
        label = str(c.get("label") or "")
        refs = list(referenced.get(cid, []))
        mapped = list(mapped_defs.get(cid, []))
        one = {"stmt_id": cid, "label": label, "status": status,
               "referenced_by": refs, "mapped_by": mapped,
               "uncovered": bool(refs) and cid in active and not mapped,
               "blocked_referenced": bool(refs) and cid not in active}
        concepts.append(one)
        if one["uncovered"]:
            out["uncovered"].append(one)
        if one["blocked_referenced"]:
            out["blocked_referenced"].append(one)
        if status in ("", "active") and not refs and not mapped:
            out["unused_active"].append(one)
        if mapped and status in ("abandoned", "superseded", "refuted"):
            out["abandoned_mapped"].append(one)

    for row in row_list:
        if str(_get(row, "kind") or "") != "definition":
            continue
        ledger_id = str(_get(row, "ledger_id") or "")
        sid = ledger_id[len("stmt:"):].split("#", 1)[0].strip() if ledger_id.startswith("stmt:") else ""
        lrow = by_id.get(sid)
        label = str(_get(row, "label") or ledger_id)
        why = ""
        if not sid:
            why = "ledger_id 不是 stmt:<号> ⇒ 定义无台账出处"
        elif lrow is None:
            why = f"台账里没有 stmt:{sid} 这一行"
        elif str(lrow.get("kind") or "") not in _CONCEPT_KINDS:
            why = (f"stmt:{sid} 的 kind={lrow.get('kind')!r} 不是 concept/definition"
                   " ⇒ 定义不能挂到定理上")
        elif str(lrow.get("status") or "") not in ("", "active"):
            why = (f"stmt:{sid}（{lrow.get('label') or '?'}）status="
                   f"{lrow.get('status') or '?'}，不是 active 定义"
                   " ⇒ 已放弃/被取代的定义不能当本文定义，须由 D 重新生产 active 概念")
        if why:
            out["invalid_definition_rows"].append({
                "label": label, "ledger_id": ledger_id, "stmt_id": sid, "why": why})

    sec = _definition_section(paper_text)
    out["definition_section"] = sec
    if concept_rows and sec.get("checked") and sec.get("found") and not sec.get("has_env"):
        out["definitions_not_envs"].append({
            "title": sec.get("title"), "env_count": 0,
            "why": (f"正文有定义节「{sec.get('title')}」但节内 0 个 \\begin{{definition}} 环境"
                    " ⇒ 定义写成了散文，没有走台账定义环境/映射行；G 不得自造定义")})

    out["checked"] = True
    out["concepts"] = concepts
    out["reason"] = (
        f"台账 {len(concept_rows)} 条概念/定义：被证明引用 {len(referenced)} 条；"
        f"active 引用未映射 {len(out['uncovered'])} 条、引用非 active {len(out['blocked_referenced'])} 条、"
        f"无效 definition 行 {len(out['invalid_definition_rows'])} 条、"
        f"定义节非环境 {len(out['definitions_not_envs'])} 处；active 未用 {len(out['unused_active'])} 条；"
        f"已放弃却被映射 {len(out['abandoned_mapped'])} 条")
    return out


def blocking(cov: Mapping[str, Any]) -> bool:
    """这份覆盖率读数是否足以拦下 `write_mapping`（四种缺口任一）。"""
    return bool(cov.get("checked") and (
        cov.get("uncovered") or cov.get("blocked_referenced")
        or cov.get("invalid_definition_rows") or cov.get("definitions_not_envs")))


def uncovered_message(cov: Mapping[str, Any]) -> str:
    """拒信正文：逐条点名缺口，并给出 G「让 D 去生产」的下一步与补行形状。"""
    lines: list[str] = []
    for one in cov.get("uncovered") or ():
        refs = "、".join(str(x) for x in (one.get("referenced_by") or ()))
        lines.append(f"`stmt:{one.get('stmt_id')}`（{one.get('label') or '（无标签）'}，active）"
                     f"被对应表 {refs} 的证明引用，但 rows 没有 kind=\"definition\"、"
                     f"ledger_id=\"stmt:{one.get('stmt_id')}\" 的行")
    for one in cov.get("blocked_referenced") or ():
        refs = "、".join(str(x) for x in (one.get("referenced_by") or ()))
        lines.append(f"`stmt:{one.get('stmt_id')}`（{one.get('label') or '（无标签）'}，"
                     f"status={one.get('status') or '?'}）被 {refs} 的证明引用，但它不是 active 定义")
    for one in cov.get("invalid_definition_rows") or ():
        lines.append(f"definition 行 `{one.get('label')}` → {one.get('ledger_id')}：{one.get('why')}")
    for one in cov.get("definitions_not_envs") or ():
        lines.append(str(one.get("why")))
    return ("本文的台账定义覆盖不全（G 必须保证定义均来自台账；缺定义让 D 去生产）：\n- "
            + "\n- ".join(lines)
            + "\n\n下一步（G 不得自己写定义/不得挂 abandoned 概念）："
              "用 `conductor.summon` 召 D 去生产缺失的台账定义——task 写清上面缺的 `stmt:` 号/"
              "概念/为什么（D 可再派 F 起草，由 B 登记/收录成 `statements.kind=concept|definition`、"
              "`status=active` 的行）；等 D 交回新的 `stmt:<号>`/稿路径并在 `statements` 读到 "
              "active 定义后，G 再把它们写成正文 `\\begin{definition}` 环境（可附 label），"
              "并在 rows 里加 `{kind:\"definition\", label:<正文 label>, env_no:<编号>, "
              "ledger_id:\"stmt:<概念号>\", proof_no:1, citation_loc_reason:…}`（无 file）。"
              "D 没交回之前写口拒绝、一个字节都没写。若确无定义要写，请先修正定义节/正文结构。"
              "（O7 历史 MAPPING 不回写；这是未来成文的门。）")


def warnings(cov: Mapping[str, Any]) -> list[str]:
    """写成功后的非阻断读数：未用 active 概念。"""
    out: list[str] = []
    if not cov.get("checked"):
        return out
    unused = list(cov.get("unused_active") or ())
    if unused:
        names = "、".join(f"stmt:{x.get('stmt_id')}（{x.get('label') or '?'}）" for x in unused[:8])
        out.append(f"台账有 {len(unused)} 条 active 概念未被正文定义/对应表引用：{names}"
                   "；若确实不用，请在 final/回执写明理由（不拦门，但必须可见）")
    return out
