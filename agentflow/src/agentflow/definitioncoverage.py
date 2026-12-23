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

## 读侧（2026-12-23，定义出处缺口被弃置的复现）

`write_package` 只在落盘那一刻查这里；MAPPING 落盘之后台账再把被映射的
concept 放弃（`projects/triangle`：`stmt:000002` 在 00:46、`stmt:000053` 在
03:09 被 abandoned，`MAPPING.json` 仍把 `def:oriented` / `def:regular` 指向它们），
读侧 `papermapping.mapping_reading` 不查这一份，closing 的 mapping 格就照样 0 条
blocker。现在 `mapping_reading` 也调 `ledger_definition_coverage` / `blocking`
（同一个实现、同一条判据），四种缺口各折成 `mapping_definition_*` 问题
（`papermapping.DEFINITION_KINDS`），`_check_mapping` 的 blocker 就跟着出现。
`ledger=` 是给读侧用的：`mapping_reading` 手里的 `known` 已经是磁盘现读的三张
表（没有 store 也能判），不必再为 coverage 单造一个 Store。

## 放弃之前的一问（`abandon_reference_guard`）

读侧报红是底线；写入侧还该在放弃之前拒绝：仍被现行 `MAPPING.json`
（definition 行 / 任意行的 `ledger_id`）、`path_order`、正文或现行在册证明引用的
`stmt:` 不能直接 `abandoned`。`abandon_reference_guard` 是那一问的纯读实现
（三态：`checked=False` = 没查成，调用方按不放行读）；接线点在
`statementabandon.apply_abandonment` 与 `secretary_statement_meta._abandon_reason_gate`
（写入侧 lane 负责，见 temp 报告的补丁）。
"""
from __future__ import annotations

import json
import re
from pathlib import Path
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


def ledger_definition_coverage(*, store: Any = None, rows: Sequence[Any],
                               paper_text: str = "",
                               ledger: Mapping[str, Sequence[Mapping[str, Any]]] | None = None
                               ) -> dict[str, Any]:
    """台账定义 × 对应表 × 正文定义节的只读读数；返回见模块 docstring。

    `store` 与 `ledger` 二选一：`store` 走 `store.rows("statements")`；`ledger` 是
    已经读好的 `{表名: 行}`（`papermapping.read_ledger_tables` 的形状，读侧
    `mapping_reading` 用这一支，没有 store 也能判）。两个都没给 ⇒ `checked=False`。
    `ledger` 给了就以它为准（不再去碰 store）。
    """
    out: dict[str, Any] = {
        "checked": False, "rows": len(list(rows or ())), "concepts": [],
        "uncovered": [], "blocked_referenced": [], "invalid_definition_rows": [],
        "definitions_not_envs": [], "unused_active": [], "abandoned_mapped": [],
        "definition_section": {}, "reason": "",
    }
    if store is None and ledger is None:
        out["reason"] = "没有 store / ledger ⇒ 台账定义覆盖没查成（不是「没有概念」）"
        return out
    try:
        if ledger is not None:
            if not isinstance(ledger, Mapping):
                raise TypeError("ledger 必须是 {表名: 行} 的映射")
            raw_rows = [dict(r) for r in (ledger.get("statements") or ())
                        if isinstance(r, Mapping)]
        else:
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


def _sid_of(value: Any) -> str:
    """`stmt:000053` / `stmt:000053#p1` / `000053` → `000053`（不是 stmt 号 ⇒ 空串）。"""
    if isinstance(value, Mapping):
        value = (value.get("node") or value.get("stmt_id")
                 or value.get("ledger_id") or "")
    text = str(value or "").strip()
    if text.startswith("stmt:"):
        text = text[len("stmt:"):]
    elif not text.isdigit():
        return ""
    return text.split("#", 1)[0].strip()


def statement_mapping_references(
        statement_id: str, *, rows: Sequence[Any] = (),
        path_order: Sequence[Any] = (), paper_text: str = "",
        statements: Sequence[Mapping[str, Any]] = ()) -> dict[str, Any]:
    """纯读数：`stmt:<号>` 被现行对应表 / 路径 / 正文 / 在册证明引用在哪里。

    只认可复算的字面事实：`rows` 里 `ledger_id=stmt:<号>` 的行（`definition_rows`
    是其中 `kind="definition"` 的那几行）；`path_order` 里的 `stmt:<号>`；
    `paper_text` 里字面出现的 `stmt:<号>`；以及「`rows` 里那些行的 `proof_no`
    对应证明正文」里 `_STMT_REF` 命中的引用（与 `ledger_definition_coverage`
    同一把尺）。不判「该不该放弃」——那是 :func:`abandon_reference_guard`。
    """
    sid = _sid_of(statement_id)
    mapping_rows: list[str] = []
    definition_rows: list[str] = []
    mapped: list[tuple[str, int]] = []
    seen_mapped: set[tuple[str, int]] = set()
    for row in (rows or ()):
        ledger_id = str(_get(row, "ledger_id") or "")
        if not ledger_id.startswith("stmt:"):
            continue
        rid = _sid_of(ledger_id)
        if not rid:
            continue
        try:
            proof_no = int(_get(row, "proof_no") or 1)
        except (TypeError, ValueError):
            proof_no = 1
        if (rid, proof_no) not in seen_mapped:
            seen_mapped.add((rid, proof_no))
            mapped.append((rid, proof_no))
        if rid != sid:
            continue
        label = str(_get(row, "label") or ledger_id)
        if label not in mapping_rows:
            mapping_rows.append(label)
        if str(_get(row, "kind") or "") == "definition" and label not in definition_rows:
            definition_rows.append(label)
    in_path = any(_sid_of(node) == sid for node in (path_order or ()))
    in_paper = bool(sid and re.search(
        r"stmt:\s*" + re.escape(sid) + r"(?!\d)", str(paper_text or "")))
    by_id: dict[str, Mapping[str, Any]] = {}
    for one in (statements or ()):
        if not isinstance(one, Mapping):
            continue
        cid = str(one.get("stmt_id") or "").strip()
        if cid:
            by_id[cid] = one
    referenced_by: list[str] = []
    for rid, proof_no in mapped:
        if rid == sid or rid not in by_id:
            continue
        if not sid or sid not in _STMT_REF.findall(_proof_text(by_id[rid], proof_no)):
            continue
        ref = f"stmt:{rid}"
        if ref not in referenced_by:
            referenced_by.append(ref)
    return {
        "checked": True, "stmt_id": sid,
        "mapping_rows": mapping_rows, "definition_rows": definition_rows,
        "in_path_order": bool(in_path), "in_paper_body": bool(in_paper),
        "referenced_by": referenced_by,
        "referenced": bool(mapping_rows or in_path or in_paper or referenced_by),
    }


def abandon_reference_guard(statement_id: str, *, store: Any = None,
                            project_root: Any = "",
                            rows: Sequence[Any] | None = None,
                            path_order: Sequence[Any] | None = None,
                            paper_text: str | None = None) -> dict[str, Any]:
    """放弃/改档之前该问的一问：这条 `stmt:` 还能不能安全地标成 `abandoned`。

    三态（不许折平）：

    - `checked=True, blocked=True`：仍被现行论文包引用（definition 行 / 任一
      MAPPING 行 / `path_order` / 正文 / 现行在册证明）⇒ 现在放弃会让 MAPPING /
      path_order 指向 abandoned 的台账行（读侧 `mapping_reading` 会按
      `mapping_definition_*` 判红）⇒ 调用方应受控拒绝；
    - `checked=True, blocked=False`：四处都没引用 ⇒ 可以放弃；
    - `checked=False`：MAPPING / 正文 / statements 读不出来，或没给可读的根
      ⇒ 没查成，不是「没引用」，调用方应按不放行读。

    `rows` / `path_order` / `paper_text` 给了就用给的（测试或已读缓存）；没给就按
    `project_root`（缺省 `store.root`）读 `out/package/MAPPING.json` 与 `main.tex`；
    `statements` 从 `store.rows("statements")` 读（只有给了 store 才判
    `referenced_by`）。判据只有 :func:`statement_mapping_references` 一处。
    """
    sid = _sid_of(statement_id)
    root = (Path(project_root) if str(project_root or "").strip()
            else (Path(str(getattr(store, "root", "") or "")) if store is not None
                  else Path("")))
    out: dict[str, Any] = {
        "checked": False, "blocked": False, "code": "", "stmt_id": sid,
        "reason": "", "refs": {}, "mapping_json": "", "paper": "",
    }
    if not sid:
        out.update(code="mapping_ref_guard_missing_id",
                   reason="没给 stmt 号 ⇒ 不知道问哪一条（不猜）")
        return out
    if rows is None:
        if not str(root):
            out.update(code="mapping_ref_guard_no_root",
                       reason=("没给 project_root / store.root ⇒ 读不到现行 MAPPING"
                               "（没查成，不是「没引用」）"))
            return out
        from . import papermapping as _PM

        jpath = _PM.package_dir(root) / _PM.MAPPING_JSON_NAME
        out["mapping_json"] = str(jpath)
        if jpath.is_file():
            try:
                raw = json.loads(jpath.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                out.update(code="mapping_ref_guard_unreadable",
                           reason=(f"{jpath} 读不出来（{type(exc).__name__}: {exc}）"
                                   "⇒ 没查成，不是「没引用」"))
                return out
            if not isinstance(raw, Mapping) or not isinstance(raw.get("rows"), list):
                out.update(code="mapping_ref_guard_unreadable",
                           reason=(f"{jpath} 不是 {{rows: [...]}} 形状"
                                   "⇒ 没查成，不是「没引用」"))
                return out
            rows = list(raw.get("rows") or ())
            if path_order is None:
                path_order = list(raw.get("path_order") or ())
        else:
            rows = []
            if path_order is None:
                path_order = []
    if paper_text is None:
        paper_text = ""
        if str(root):
            try:
                from . import papermapping as _PM

                tpath = _PM.package_dir(root) / "main.tex"
                out["paper"] = str(tpath)
                if tpath.is_file():
                    paper_text = tpath.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as exc:
                out.update(code="mapping_ref_guard_paper_unreadable",
                           reason=(f"正文 main.tex 读不出来（{type(exc).__name__}: {exc}）"
                                   "⇒ 没查成，不是「正文没引用」"))
                return out
    statements: list[Mapping[str, Any]] = []
    if store is not None:
        try:
            statements = [dict(r) for r in store.rows("statements")]
        except Exception as exc:  # noqa: BLE001
            out.update(code="mapping_ref_guard_statements_unreadable",
                       reason=(f"statements 读不出来（{type(exc).__name__}: {exc}）"
                               "⇒ 没查成，不是「没有证明引用」"))
            return out
    refs = statement_mapping_references(
        sid, rows=list(rows or ()), path_order=list(path_order or ()),
        paper_text=str(paper_text or ""), statements=statements)
    out["checked"] = True
    out["refs"] = refs
    if not refs["referenced"]:
        out["reason"] = (f"stmt:{sid} 不在现行 MAPPING / path_order / 正文 / "
                         "在册证明的引用里 ⇒ 可以放弃（guard 查过）")
        return out
    parts: list[str] = []
    if refs["definition_rows"]:
        parts.append("definition 行 " + "、".join(refs["definition_rows"]))
    others = [x for x in refs["mapping_rows"] if x not in refs["definition_rows"]]
    if others:
        parts.append("MAPPING 行 " + "、".join(others))
    if refs["in_path_order"]:
        parts.append("path_order")
    if refs["in_paper_body"]:
        parts.append("正文里字面出现的 stmt:" + sid)
    if refs["referenced_by"]:
        parts.append("现行在册证明 " + "、".join(refs["referenced_by"]) + " 的引用")
    out.update(
        blocked=True, code="abandon_while_mapped",
        reason=(f"stmt:{sid} 仍被现行论文包引用（" + "；".join(parts) + "）⇒ 现在放弃会让 "
                "MAPPING / path_order 指向 abandoned 的台账行（closing 的 mapping 格会按 "
                "definitioncoverage 判红）。先由 B 登记一条新的 active 概念/定义并拿到 V 签，"
                "G 用 doc.write_mapping 把定义行与 path_order 改指新号（再 doc.paper_compile），"
                "确认论文包不再引用旧号之后，再放弃旧号"))
    return out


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
