# -*- coding: utf-8 -*-
"""`dependencies` 的"使用点"在不在册 —— 悬空 `used_by` 的唯一读数。

## 为什么需要它（2026-12-02 读数审计 R16 / 本路 R5）

`dependencies.used_by` 是「使用点」（谁用了这条依赖），不是"命题号"一个命名空间
（`schema.Dependency` 的字段注释逐字：`"doc:0001#claim-3" / "relation:0007" /
"experiment:0002"`；现行写侧 `secretary_statement` 落的是 `stmt:<号>[#pN]`）。
读数审计把 `doc:` 前缀当成了命题号（`temp/audit-readings/probe_links.py` 只剥
`stmt:`），于是 8 条 `doc:` 边被读成"悬空"，而它们各自指向在册的 `documents` 行。
本模块按命名空间逐条解析：判得了才 `ok` / `dangling`，判不了的一律 `unparsed`，
目标表读不成的记 `unknown` —— 三态一个都不折平。

## 口径（唯一实现）

| `used_by` 形态 | 指向哪张表 | 还核什么 |
|---|---|---|
| `stmt:<号>` / `stmt:<号>#pN` | `statements` | 号在册 |
| 裸 `<号>` / `<号>#pN`（老写法） | `statements` | 号在册 |
| `doc:<号>` / `doc:<号>#<claim>` | `documents` | 号在册；带 claim 时 claim 也在那一行的 `claims[]` 里 |
| `experiment:<号>` | `experiments` | 号在册 |
| `relation:<号>` | `relations` | 号在册 |
| 其余（`paper/main.tex#…` 这类 2026-09 旧写法 / 空串） | —— | `unparsed`（判不了，不折成悬空也不折成通过） |

`source_stmt_id`（"被依赖的那一端是我方命题"）只认 `statements`；它另计，
不与 `used_by` 混成一个数：两者指的不是同一件事（一个是使用点，一个是来源）。

## 三态

- `dependencies` 读不成（调用方交 `None`）⇒ `checked=False`，所有计数是 `None`
  （"没查成"不是 0 条）；
- 某张目标表读不成（交 `None`）⇒ 指到它的行记 `unknown`，`complete=False`；
- 读到并判完 ⇒ `checked=True`，`dangling` / `unparsed` / `unknown` 逐条列在原串里。

本模块只读、只判、不写盘；`verify.verify_all` 把 `dangling` 翻成 warning
（只报不拦），其余计数进 `checked[...]` 读数。
"""
from __future__ import annotations

from typing import Any, Iterable, Mapping

#: 使用点的命名空间 → 对应的台账表名。
NAMESPACE_TABLE: dict[str, str] = {
    "statement": "statements",
    "document": "documents",
    "experiment": "experiments",
    "relation": "relations",
}

#: 每张表的主键列（`used_by` 指向的那一格）。
NAMESPACE_ID: dict[str, str] = {
    "statement": "stmt_id",
    "document": "doc_id",
    "experiment": "experiment_id",
    "relation": "relation_id",
}


def parse_use_point(text: Any) -> dict[str, str]:
    """把一条 `used_by` 拆成 `{namespace, target_id, claim, problem}`。

    `namespace` 为空串表示"判不了"（旧写法 / 空串 / 形状不对）—— 它必须原样落到
    `unparsed`，不许被当成某个命名空间的一个不存在的号（那会把"读不懂"报成"悬空"）。
    """
    raw = str(text or "").strip()
    if not raw:
        return {"namespace": "", "target_id": "", "claim": "", "problem": "`used_by` 是空串"}
    if raw.startswith("stmt:"):
        body = raw[5:]
        head = body.split("#p", 1)[0].strip()
        if not head:
            return {"namespace": "", "target_id": "", "claim": "",
                    "problem": "`stmt:` 后面没有命题号"}
        return {"namespace": "statement", "target_id": head, "claim": "", "problem": ""}
    if raw.startswith("doc:"):
        body = raw[4:]
        doc_id, _sep, claim = body.partition("#")
        doc_id = doc_id.strip()
        if not doc_id:
            return {"namespace": "", "target_id": "", "claim": "",
                    "problem": "`doc:` 后面没有稿件号"}
        return {"namespace": "document", "target_id": doc_id,
                "claim": claim.strip(), "problem": ""}
    if raw.startswith("experiment:"):
        eid = raw.split(":", 1)[1].strip()
        if not eid:
            return {"namespace": "", "target_id": "", "claim": "",
                    "problem": "`experiment:` 后面没有实验号"}
        return {"namespace": "experiment", "target_id": eid, "claim": "", "problem": ""}
    if raw.startswith("relation:"):
        rid = raw.split(":", 1)[1].strip()
        if not rid:
            return {"namespace": "", "target_id": "", "claim": "",
                    "problem": "`relation:` 后面没有关系号"}
        return {"namespace": "relation", "target_id": rid, "claim": "", "problem": ""}
    # 裸号（老写法）：`0007` / `0007#p2`
    head = raw.split("#p", 1)[0].strip()
    if head.isdigit():
        return {"namespace": "statement", "target_id": head, "claim": "", "problem": ""}
    return {"namespace": "", "target_id": "", "claim": "",
            "problem": f"不是可解析的使用点（{raw[:48]!r} 既不是 stmt:/doc:/experiment:/relation:，也不是裸号）"}


def _table_ids(rows: Iterable[Any] | None, id_field: str) -> tuple[set[str], bool]:
    """`(在册号集合, 表是否读得成)`。`rows is None` = 读不成（不是空表）。"""
    if rows is None:
        return set(), False
    return {str(r.get(id_field)) for r in rows if isinstance(r, Mapping)}, True


def _resolve(namespace: str, target_id: str, claim: str,
             tables: Mapping[str, tuple[set[str], bool]],
             docs_by_id: Mapping[str, Mapping[str, Any]],
             table_sizes: Mapping[str, int | None]) -> tuple[str, str]:
    """一条使用点的判定：`(verdict, why)`，verdict ∈ ok / dangling / unknown。"""
    if namespace not in tables:
        return "unparsed", "命名空间不在登记表里"
    ids, readable = tables[namespace]
    if not readable:
        return "unknown", f"{NAMESPACE_TABLE[namespace]} 表读不成（判不了，不是'不在册'）"
    if target_id not in ids:
        size = table_sizes.get(namespace)
        where = "表不在盘上" if size is None else f"在册 {size} 行"
        return "dangling", (f"{namespace} {target_id} 不在 {NAMESPACE_TABLE[namespace]}"
                            f"（{where}）")
    if namespace == "document" and claim:
        row = docs_by_id.get(target_id) or {}
        claims = {str(c.get("claim_id")) for c in (row.get("claims") or [])
                  if isinstance(c, Mapping)}
        if claim not in claims:
            return "dangling", (f"document {target_id} 在册，但没有 claim {claim!r}"
                                f"（那一行有 {len(claims)} 条断言）")
    return "ok", ""


def unreadable_reading(reason: str) -> dict[str, Any]:
    """`dependencies` 整张表读不成时的那一档（所有计数 `None`，不折成 0）。"""
    buckets = ("ok", "dangling", "unknown", "unparsed")
    return {"checked": False, "complete": False,
            "reason": str(reason or "dependencies 表读不成 ⇒ 使用点判不了"),
            "rows": None,
            "counts": {k: None for k in buckets},
            "source_counts": {k: None for k in buckets},
            "dangling": [], "unknown": [], "unparsed": [],
            "by_namespace": {ns: {k: None for k in ("ok", "dangling", "unknown")}
                             for ns in NAMESPACE_TABLE}}


def used_by_reading(dependencies: Iterable[Any] | None, *,
                    statements: Iterable[Any] | None = None,
                    documents: Iterable[Any] | None = None,
                    experiments: Iterable[Any] | None = None,
                    relations: Iterable[Any] | None = None,
                    tables_absent: Iterable[str] = ()) -> dict[str, Any]:
    """`dependencies` 的 `used_by` / `source_stmt_id` 读数（纯只读）。

    返回键：

    - `checked`：`dependencies` 读成了没有；
    - `complete`：所有目标表都读成了没有（假 = 有行记 `unknown`）；
    - `reason`：`checked=False` 时的那一句（否则空串）；
    - `rows`：`dependencies` 行数（`checked=False` 时是 `None`）；
    - `counts`：`ok` / `dangling` / `unknown` / `unparsed` 四个计数
      （`checked=False` 时四个都是 `None`，不折成 0）；
    - `source_counts`：`source_stmt_id` 的同一组计数（没有 `source_stmt_id` 的行不进分母）；
    - `dangling` / `unknown` / `unparsed`：逐条 `{dep_id, used_by, namespace,
      target_id, why}`（悬空逐条点名；`unknown` 与 `unparsed` 分开列）；
    - `by_namespace`：`{命名空间: {ok, dangling, unknown}}`。

    `tables_absent` 是"目标表不在盘上"的命名空间集合（合法初态：还没写过）；
    它只影响 `why` 的措辞，不改变判定（指不到在册行仍然是 dangling）。
    """
    absent = {str(x) for x in tables_absent}
    # ---- 物化一次（调用方可能交生成器） ----
    rows_by_ns: dict[str, list[Any] | None] = {}
    for ns, table in NAMESPACE_TABLE.items():
        raw = {"statements": statements, "documents": documents,
               "experiments": experiments, "relations": relations}[table]
        rows_by_ns[ns] = None if raw is None else list(raw)
    tables = {ns: _table_ids(rows_by_ns[ns], NAMESPACE_ID[ns]) for ns in rows_by_ns}
    docs_by_id = {str(r.get("doc_id")): r for r in (rows_by_ns["document"] or [])
                  if isinstance(r, Mapping)}
    sizes = {ns: (None if rows_by_ns[ns] is None
                  else (0 if ns in absent else len(rows_by_ns[ns])))
             for ns in rows_by_ns}

    counts = {"ok": 0, "dangling": 0, "unknown": 0, "unparsed": 0}
    source_counts = {"ok": 0, "dangling": 0, "unknown": 0, "unparsed": 0}
    by_ns: dict[str, dict[str, int]] = {ns: {"ok": 0, "dangling": 0, "unknown": 0}
                                       for ns in NAMESPACE_TABLE}
    dangling: list[dict[str, Any]] = []
    unknown: list[dict[str, Any]] = []
    unparsed: list[dict[str, Any]] = []
    referenced: set[str] = set()

    def _one(dep: Mapping[str, Any], raw: Any, *, source: bool = False) -> None:
        got = parse_use_point(raw)
        bucket = counts if not source else source_counts
        if got["namespace"] == "":
            bucket["unparsed"] += 1
            unparsed.append({"dep_id": str(dep.get("dep_id") or ""),
                             "used_by": str(raw or ""), "source": source,
                             "namespace": "", "target_id": "",
                             "why": got["problem"]})
            return
        referenced.add(got["namespace"])
        verdict, why = _resolve(got["namespace"], got["target_id"], got["claim"],
                                tables, docs_by_id, sizes)
        bucket[verdict] += 1
        if verdict in by_ns.setdefault(got["namespace"],
                                       {"ok": 0, "dangling": 0, "unknown": 0}):
            by_ns[got["namespace"]][verdict] += 1
        item = {"dep_id": str(dep.get("dep_id") or ""),
                "used_by": str(raw or ""), "source": source,
                "namespace": got["namespace"], "target_id": got["target_id"],
                "claim": got["claim"], "why": why}
        if verdict == "dangling":
            dangling.append(item)
        elif verdict == "unknown":
            unknown.append(item)

    if dependencies is None:
        return {"checked": False, "complete": False,
                "reason": "dependencies 表读不成 ⇒ 使用点判不了（不是 0 条悬空）",
                "rows": None,
                "counts": {k: None for k in counts},
                "source_counts": {k: None for k in source_counts},
                "dangling": [], "unknown": [], "unparsed": [],
                "by_namespace": {ns: {k: None for k in v} for ns, v in by_ns.items()}}
    deps = [d for d in dependencies if isinstance(d, Mapping)]
    for dep in deps:
        _one(dep, dep.get("used_by") or "")
        if str(dep.get("source_stmt_id") or "").strip():
            _one(dep, dep.get("source_stmt_id"), source=True)
    complete = all(bool(tables[ns][1]) for ns in referenced)
    return {"checked": True, "complete": complete,
            "reason": "" if complete else "有目标表读不成 ⇒ 指到它的行记 unknown",
            "rows": len(deps),
            "counts": counts, "source_counts": source_counts,
            "dangling": dangling, "unknown": unknown, "unparsed": unparsed,
            "by_namespace": by_ns}
