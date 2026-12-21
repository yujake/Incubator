# -*- coding: utf-8 -*-
"""经验继承（编号申领）：每一个带号实体都走既有分配器现场领号，再按映射重写引用。

## 为什么不再"抄 max+1 / 压实重编号"（业主 2026-11-30 裁定）

业主原话：「为了统一设计，文献号、稿号等可让系统现场注册计算。例如第一次继承
拿到 10 篇文献，第二次继承文献号应该从 000011 开始编，但我们可以不去计算出这个
值，而是走申请下一个文献号恰好得到 000011，同时走编号申领可完美规避编号跳跃
或重复的问题」。

于是本模块不产生一个数字：它只做三件事 ——

1. 按确定性顺序（同一族 / 同一表内按旧号升序）把源实体排好（:func:`allocation_order`）；
2. 逐条调既有分配器领号（手稿走 :func:`manuscriptids.next_manuscript_id`，其余七类走
   :meth:`store.Tx.alloc_id`）—— `counters` 由分配器自己维护，继承不写它一格；
3. 拿旧号→新号的映射重写全部引用（路径、裸号格、`前缀:号`、稿头格）。

## 确定性顺序

`allocation_order` 的排序键是 `(旧号数值, 旧号字符串)`：同一族 / 同一表内与其它族无关
（业主口径「同一族内与其它族无关」），跨表互不影响（每类有自己那条计数器）。同一份
源、同一份目标跑两次 ⇒ 分配器发出的号序列逐字相同 ⇒ 结果逐字节可复现。

## 三类"带号"的落点（全表，先读 schema / manuscriptids 再写，不猜）

| 类 | 号从哪来 | 引用长什么样 | 重写口 |
|---|---|---|---|
| 手稿（分族） | `data/counters.json` 的 `manuscript` / `bmanuscript` / … | 路径 `manuscripts/<族>/<前缀><号>.md`、稿头 `手稿号=`、`命题号=stmt:` | :func:`rel_map_of` + :func:`rewrite_manuscript_bytes` |
| 七张表的主键 | 每类一条计数器（`schema.ID_COUNTERS`） | 主键格里是裸号；正文里是 `stmt:000037` 这类前缀号 | :func:`rewrite_row` / :func:`rewrite_text` |
| 被引用的号（别的表 / 别的格） | 同上 | `dependencies.used_by` / `label`、`derived_from`、`claims.citations`、`source_*_id`、`payload.*`、`literature.path` | 同上，按 :data:`BARE_ID_CELLS` 与 :data:`PREFIX_OF_TABLE` |

## 一条不许越的线：V 签绑定的正文不重写

`statements.proof_sha256` 是 `proof_text` 的 sha（`vsigns` / `proofregistry.proof_sha`），
它同时被 V 的签（`verifications`）与稿头签块的 `正文sha` 钉住。改一个字 ⇒ 那一签不再
覆盖这一份正文，而继承没有签发的权力。所以 :data:`SIGNED_TEXT_CELLS` 里那几格在被签的
行上保持原字节，并把"本来会改"的事实逐格记进读数（`signed_body_kept`）—— 不是静默
跳过。手稿文件同理：只改 `## 证明` 之外的稿头，正文一个字节不碰。

`proof_history[*].text` 是同一类正文，但它绑的不是现行 `proof_sha256`，而是条目自己的
`sha`：那一条是"被换掉的那一版逐字留痕"。所以它在"这一行现在没有签"时也保持原字节
（:data:`HISTORY_TEXT_CELLS`），否则历史条目的 `sha` 与文本现算就分家了。
"""
from __future__ import annotations

import re
from typing import Any, Callable, Iterable, Mapping

from . import manuscriptfamily as MF
from . import manuscriptids as MIDS
from . import schema as S
from . import inherit_signers as SIGNS
from .inherit_closure import INHERIT_TABLES, _as_rel

#: 引用前缀 → 它指向哪张表（`schema.CITATION_PREFIXES` 的唯一声明面，这里只做反转）。
PREFIX_OF_TABLE: dict[str, str] = {table: prefix
                                   for prefix, table in S.CITATION_PREFIXES.items()}

#: 只有继承表的引用前缀才跟着改号（2026-12-06 业主裁定：documents /
#: analysis_reports 不是继承资产）。
#:
#: 为什么要守着：不继承的表在目标里是空的，把正文里的 doc:000000 改成一个
#: 目标里不存在的号，等于凭空造一条悬挂引用 —— 改号的前提是"那一条也搬过来了"。
_INHERITED_PREFIXES: frozenset[str] = frozenset(
    PREFIX_OF_TABLE[table] for table in INHERIT_TABLES if table in PREFIX_OF_TABLE)

#: 每一张可继承表的号类别（`id_kind`）；不在 `ID_COUNTERS` 里的表不领号。
ID_TABLES: tuple[str, ...] = tuple(
    table for table in INHERIT_TABLES
    if S.TABLES[table]["id_kind"] in S.ID_COUNTERS)

#: 裸号格（表 → ((格路径, 目标表), ...)）。
#:
#: 只登记"值就是一个 4-6 位十进制号、不带 `前缀:`"的格 —— 带前缀的格由
#: :func:`rewrite_text` 统一处理（同一份实现，不在这里抄第二份）。
#: 格路径语法：`a.b` 字典键、`a[]` 列表逐项、`.*` 字典逐值（`payload.chains` 的键是
#: `stmt:000037` 这种前缀号，由 :func:`rewrite_text` 改键）。
BARE_ID_CELLS: dict[str, tuple[tuple[str, str], ...]] = {
    "statements": (
        ("source_lit_id", "literature"),
        ("doc_id", "documents"),
        ("derived_from[]", "statements"),
        ("bits.evidence.numeric.experiment_id", "experiments"),
        ("bits.evidence.numeric.experiments[]", "experiments"),
    ),
    "relations": (
        ("lit_id", "literature"),
        ("supporting_lit_ids[]", "literature"),
        ("duplicate_of", "relations"),
        ("_conflict_check.weak_signals[].relation_id", "relations"),
    ),
    "experiments": (
        # `for_question_id` 指 `research_questions`（不继承 ⇒ 没有映射，原样留）
        ("observations.numeric_manuscript.experiment_id", "experiments"),
        ("observations.exhaustion_report.experiment_id", "experiments"),
    ),
    "dependencies": (
        ("source_lit_id", "literature"),
        ("source_stmt_id", "statements"),
        ("source_experiment_id", "experiments"),
        ("source_doc_id", "documents"),
    ),
    "analysis_reports": (
        ("payload.targets[].stmt_id", "statements"),
        ("payload.node.stmt_id", "statements"),
        ("payload.groups[].hops[].via_dep_id", "dependencies"),
        ("payload.chains.*.dep_ids[]", "dependencies"),
        ("payload.path_shapes[].support_edges[].dep_id", "dependencies"),
        ("payload.path_shapes[].walked_edges[].dep_id", "dependencies"),
    ),
}

#: 被签绑定的正文格：这些格在被签的行上不重写，只记读数。
#:
#: `proof_history[].text` 也在其中：每一条历史条目自带 `sha`（那一版正文的
#: `proof_sha`），改一个字那一条就对不上。它绑的锚与现行 `proof_sha256` 不同，
#: 所以在"这一行现在没有签"的时候同样原字节保留（见 :data:`HISTORY_TEXT_CELLS`）。
SIGNED_TEXT_CELLS: tuple[str, ...] = (
    "proof_text",
    "proofs[].text",
    "bits.evidence.proof_process",
    "proof_history[].text",
)

#: 只按"条目自己的 `sha`"绑着的正文格：与现行签无关，永远保持原字节。
HISTORY_TEXT_CELLS: tuple[str, ...] = ("proof_history[].text",)

#: 自由文本里的引用记号（与 `inherit_closure._CITATION_RE` 同一个口径：闭包按它数
#: 悬挂，本模块按它改号 —— 两边认的必须逐字是同一批记号）。
CITATION_RE = re.compile(r"(?<![\w#.-])([a-z][a-z0-9]*):(\d{4,6})(?![\w])")

#: 稿头签块里那一格（裸稿号，不带前缀，所以 `CITATION_RE` 认不到它）。
SIGN_CELL_RE = re.compile(r"(手稿号=)(\d{6})")

# ---------------------------------------------------------------- 确定性顺序


def _id_sort_key(value: Any) -> tuple[int, str]:
    """旧号升序；非数字号排最后、按字符串（确定性，不猜）。"""
    text = str(value or "")
    return (int(text) if text.isdigit() else 1 << 30, text)


def allocation_order(closure: Mapping[str, Any]) -> dict[str, Any]:
    """领号的确定性顺序（只排序、不发号；发号在 :func:`allocate_*`）。

    返回::

        {"checked": bool,
         "families": {族: [旧号…升序]},
         "manuscripts": {族: {旧号: 源相对路径}},
         "tables": {表: [(旧号, 行)]},
         "uncited": {族: [源相对路径]},
         "readings": {...}}
    """
    if not closure.get("checked"):
        return {"checked": False, "families": {}, "manuscripts": {}, "tables": {},
                "uncited": {}, "readings": {"why": "引用闭包没查成"}}
    files = closure.get("files") or {}
    manuscripts: dict[str, dict[str, str]] = {}
    for rel in files:
        family, old = _family_and_id(rel)
        if family and old:
            manuscripts.setdefault(family, {}).setdefault(old, rel)
    families = {family: sorted(held, key=_id_sort_key)
                for family, held in manuscripts.items()}
    tables: dict[str, list[tuple[str, dict]]] = {}
    for table in ID_TABLES:
        field = S.TABLES[table]["id_field"]
        pairs = [(str(row.get(field) or ""), row)
                 for row in (closure.get("tables") or {}).get(table) or []]
        tables[table] = sorted(pairs, key=lambda pair: _id_sort_key(pair[0]))
    uncited = {family: list((closure.get("readings", {}).get("by_family", {})
                             .get(family, {}).get("uncited") or []))
               for family in MF.FAMILY_ORDER}
    return {
        "checked": True, "families": families, "manuscripts": manuscripts,
        "tables": tables, "uncited": uncited,
        "readings": {
            "families": {family: len(held) for family, held in families.items()},
            "tables": {table: len(pairs) for table, pairs in tables.items()},
            "cited_files": len(files),
        },
    }


# ---------------------------------------------------------------- 发号（唯一分配口）


def _known(known: Mapping[str, Any], *keys: str) -> Mapping[str, Any]:
    """从台账视图里取一格映射（不存在 ⇒ 空映射，不猜）。"""
    node: Any = known
    for key in keys:
        if not isinstance(node, Mapping):
            return {}
        node = node.get(key)
    return node if isinstance(node, Mapping) else {}


def allocate_manuscripts(order: Mapping[str, Any], *, root: Any,
                         known: Mapping[str, Any],
                         preserve_ids: bool = False) -> dict[str, dict[str, str]]:
    """逐族逐份调 :func:`manuscriptids.next_manuscript_id` 领新号。

    `known` 是"这个源以前继承过哪些稿"（目标台账里的 `manuscripts`）：已经继承过的
    不重领 —— 第二次继承不重压已继承行。返回值只含这一趟新领的号。
    """
    out: dict[str, dict[str, str]] = {}
    for family in MF.FAMILY_ORDER:
        held = (order.get("families") or {}).get(family) or []
        already = _known(known, "manuscripts", family)
        for old in held:
            if old in already:
                continue
            if preserve_ids:
                MIDS.raise_manuscript_counter(root, family=family, used_id=old)
                out.setdefault(family, {})[old] = old
                continue
            new = MIDS.next_manuscript_id(root, family=family)
            out.setdefault(family, {})[old] = new
    return out


def allocate_tables(tx: Any, order: Mapping[str, Any], *,
                    known: Mapping[str, Any],
                    preserve_ids: bool = False) -> dict[str, dict[str, str]]:
    """逐表逐行调 `tx.alloc_id` 领新号（七类号各走自己那条计数器）。

    `alloc_id` 自己会跳过目标里已占用的号、自己把 `counters` 推到最终号 + 1 ——
    所以继承不写 `counters` 一个字节。返回值只含这一趟新领的号。
    """
    out: dict[str, dict[str, str]] = {}
    for table in ID_TABLES:
        kind = S.TABLES[table]["id_kind"]
        already = _known(known, "tables", table)
        for old, _row in (order.get("tables") or {}).get(table) or []:
            if old in already:
                continue
            if preserve_ids:
                tx.raise_counter_to(kind, old)
                out.setdefault(table, {})[old] = old
                continue
            new = tx.alloc_id(kind, segment=_segment_for(kind, old))
            out.setdefault(table, {})[old] = new
    return out


def _segment_for(kind: str, old: Any) -> str:
    """这个旧号落在哪一段（`schema.ID_SEGMENTS`）；没登记号段的类别 ⇒ 空串。"""
    return S.segment_of_id(kind, old)


def merge_maps(*maps: Mapping[str, Mapping[str, str]]) -> dict[str, dict[str, str]]:
    """把多份 `{键: {旧: 新}}` 叠成一份（后写覆盖前写；键按出现顺序）。"""
    out: dict[str, dict[str, str]] = {}
    for one in maps:
        for key, mapping in (one or {}).items():
            out.setdefault(key, {}).update(mapping)
    return out


def merge_nested(base: Mapping[str, Any], extra: Mapping[str, Any]) -> dict[str, dict]:
    """`{键: {旧: 新}}` 叠加（后写覆盖前写）；不改入参。"""
    out: dict[str, dict] = {key: dict(value) for key, value in (base or {}).items()}
    for key, value in (extra or {}).items():
        out.setdefault(key, {}).update(value)
    return out


# ---------------------------------------------------------------- 映射（路径与号）


def _family_and_id(rel: str) -> tuple[str, str]:
    """这份稿属于哪一族、旧号是多少（只认族目录；旧落点的 e-num 也认）。

    认不出（G 的论文稿 / `RESEARCH.md` / A 的投递快照）⇒ `("", "")`，不猜。
    """
    reading = MF.classify_manuscript(rel)
    if reading.get("tier") == MF.TIER_FAMILY:
        return str(reading.get("family") or ""), str(reading.get("manuscript_id") or "")
    if (str(reading.get("name_family") or "") == "e-num"
            and rel.startswith(MF.LEGACY_E_NUM_DIR + "/")
            and reading.get("manuscript_id")):
        return "e-num", str(reading.get("manuscript_id") or "")
    return "", ""


def _id_of_rel(rel: str) -> str:
    """规范手稿路径 ⇒ 裸稿号（认不出 ⇒ 空串，不猜）。"""
    reading = MF.classify_manuscript(rel)
    if reading.get("tier") == MF.TIER_FAMILY:
        return str(reading.get("manuscript_id") or "")
    return ""


def rel_map_of(files: Iterable[str], *,
               ms_maps: Mapping[str, Mapping[str, str]],
               lit_maps: Mapping[str, str],
               extra: Mapping[str, str] | None = None) -> dict[str, str]:
    """源相对路径 ⇒ 目标相对路径（手稿改名 + `library/<号>/` 改目录 + 按号命名的成文）。

    只映射"这一趟要拷的文件"：未引稿不进拷贝集，也就不需要映射。
    """
    out: dict[str, str] = dict(extra or {})
    for rel in files:
        family, old = _family_and_id(rel)
        if not family:
            continue
        new = (ms_maps.get(family) or {}).get(old)
        if not new:
            continue
        new_rel = MF.relpath(family, new)
        if new_rel != rel:
            out[rel] = new_rel
    for old_lit, new_lit in lit_maps.items():
        if old_lit == new_lit:
            continue
        prefix = f"library/{old_lit}/"
        for rel in files:
            if rel.startswith(prefix):
                out[rel] = f"library/{new_lit}/" + rel[len(prefix):]
    return out


def ledger_paths(tables: Mapping[str, list[dict]],
                 by_table: Mapping[str, Mapping[str, str]]) -> dict[str, str]:
    """复核台账 `verifications/<命题号>.jsonl` 随命题号改名（旧号 ⇒ 新号）。

    文件名里的号与行里的 `statement_id` 是两处，必须一起改：只改文件名时，
    "这一本台账记的是谁"在文件名与行上分家 —— 2026-12-09 实测（源 069 的真身是
    目标 063）：目标 `stmt:000069` 读到的是源 069 的行（2 行、判「有毛病」），
    而源 069 的真身 063 读 0 行、unsigned。所以映射只由本函数给，落盘半按它改名，
    行半（`inherit_land._rewrite_statement_ids`）按同一份 `id_maps` 改号。
    """
    out: dict[str, str] = {}
    mapping = by_table.get("statements") or {}
    field = S.TABLES["statements"]["id_field"]
    for row in tables.get("statements") or []:
        old = str(row.get(field) or "")
        new = str(mapping.get(old) or "")
        if not old or not new or new == old:
            continue
        out[f"verifications/{old}.jsonl"] = f"verifications/{new}.jsonl"
    return out


def filing_paths(tables: Mapping[str, list[dict]],
                 by_table: Mapping[str, Mapping[str, str]]) -> dict[str, str]:
    """成文按自己的号命名时（`documents` / `analysis_reports`）的文件改名。"""
    out: dict[str, str] = {}
    for table in ("documents", "analysis_reports"):
        field = S.TABLES[table]["id_field"]
        mapping = by_table.get(table) or {}
        for row in tables.get(table) or []:
            old = str(row.get(field) or "")
            new = mapping.get(old)
            if not new or new == old:
                continue
            rel = _as_rel(row.get("markdown_path"))
            name = f"{old}.md"
            if rel and rel.rsplit("/", 1)[-1] == name:
                out[rel] = rel[:-len(name)] + f"{new}.md"
    return out


def renamed_readings(ms_maps: Mapping[str, Mapping[str, str]],
                     order: Mapping[str, Any]) -> dict[str, list[dict[str, str]]]:
    """逐族"哪几份真的换了号"（旧号≠新号才进；同号是正常的，不刷读数）。"""
    out: dict[str, list[dict[str, str]]] = {}
    for family in MF.FAMILY_ORDER:
        sources = (order.get("manuscripts") or {}).get(family) or {}
        for old, new in sorted((ms_maps.get(family) or {}).items(), key=lambda kv: _id_sort_key(kv[0])):
            if old == new:
                continue
            rel = sources.get(old) or MF.relpath(family, old)
            out.setdefault(family, []).append(
                {"old": old, "new": new, "source": rel,
                 "target": MF.relpath(family, new)})
    return out


# ---------------------------------------------------------------- 重写（唯一实现）


def _sub_paths(text: str, rel_map: Mapping[str, str]) -> str:
    """把一段自由文本里逐字等于旧稿路径的串换成新路径（单趟、最长优先）。

    为什么必须单趟：重编号生成的是链（`F 000007→000005`、`F 000005→000004`）。
    若逐条 `str.replace`，`000007` 会先变 `000005`、再被第二条变成 `000004` ——
    一份稿被连着改了两次号。所以一次正则交替匹配、每个匹配只查一次映射表。
    """
    if not text or not rel_map:
        return text
    olds = [old for old in rel_map if old and old in text]
    if not olds:
        return text
    alternatives = "|".join(re.escape(old)
                            for old in sorted(olds, key=len, reverse=True))
    pattern = re.compile(r"(?<![\w./-])(?:" + alternatives + r")(?![\w/-])")
    return pattern.sub(lambda match: rel_map[match.group(0)], text)


def rewrite_text(text: str, rel_map: Mapping[str, str],
                 id_maps: Mapping[str, Mapping[str, str]]) -> str:
    """一段自由文本：先改 `前缀:号`（单趟），再改路径（单趟）。

    两次替换各自单趟，互不交叉：路径里不含 `前缀:号`（`f-proof-000007` 里没有冒号），
    引用记号也不以 `/` 起头 —— 所以先后次序不产生"改两次号"。
    """
    if not text:
        return text
    out = text
    if id_maps:
        def _swap(match: "re.Match[str]") -> str:
            prefix, code = match.group(1), match.group(2)
            if prefix not in _INHERITED_PREFIXES:
                # 这张表不继承 ⇒ 那个号在目标里不存在，原样留着（不许造悬挂引用）
                return match.group(0)
            new = (id_maps.get(prefix) or {}).get(code)
            return f"{prefix}:{new}" if new else match.group(0)
        out = CITATION_RE.sub(_swap, out)
    return _sub_paths(out, rel_map)


def rewrite_obj(obj: Any, rel_map: Mapping[str, str],
                id_maps: Mapping[str, Mapping[str, str]]) -> Any:
    """递归重写一段 JSON（字符串与字典键都改；结构不变）。"""
    if isinstance(obj, str):
        return rewrite_text(obj, rel_map, id_maps)
    if isinstance(obj, list):
        return [rewrite_obj(value, rel_map, id_maps) for value in obj]
    if isinstance(obj, dict):
        out: dict[Any, Any] = {}
        for key, value in obj.items():
            new_key = rewrite_text(key, rel_map, id_maps) if isinstance(key, str) else key
            out[new_key] = rewrite_obj(value, rel_map, id_maps)
        return out
    return obj


def _walk_cell(node: Any, parts: list[str], fn: Callable[[Any], Any]) -> None:
    """按格路径就地改值；路径不存在就什么都不做（不新建格）。"""
    if not parts:
        return
    head, rest = parts[0], parts[1:]
    if head == "*":
        if isinstance(node, dict):
            for key in list(node):
                if rest:
                    _walk_cell(node[key], rest, fn)
                else:
                    node[key] = fn(node[key])
        elif isinstance(node, list):
            for index, item in enumerate(node):
                if rest:
                    _walk_cell(item, rest, fn)
                else:
                    node[index] = fn(item)
        return
    if head.endswith("[]"):
        base = node.get(head[:-2]) if isinstance(node, dict) else None
        if not isinstance(base, list):
            return
        for index, item in enumerate(base):
            if rest:
                _walk_cell(item, rest, fn)
            else:
                base[index] = fn(item)
        return
    if isinstance(node, dict) and head in node:
        if rest:
            _walk_cell(node[head], rest, fn)
        else:
            node[head] = fn(node[head])


def _map_bare(value: Any, mapping: Mapping[str, str]) -> Any:
    """裸号格：命中映射就换，否则原样（不猜一个号出来）。"""
    if isinstance(value, str) and value in mapping:
        return mapping[value]
    return value


def _derive_manuscript_id(row: Mapping[str, Any]) -> tuple[str, str]:
    """从 `manuscripts` 反推 `(裸稿号, 族)` —— `manuscripts` 是唯一真相。

    为什么不能反过来（先映射 `manuscript_id` 再写）：真机 `stmt:000039` 的
    `manuscript_id=000013` 与它自己的 `manuscripts={1:…000002, 2:…000009}` 先天不一致
    （另一行 `stmt:000050` 的稿确实是 000013）；按裸号映射会把 000013→000009，于是
    `stmt:000039` 与 `stmt:000050` 撞在同一个裸号上。以路径为真相 ⇒ 现行稿按行上的
    `proof_no` 取（没有 `proof_no` 的旧行才退回最大证明号，唯一实现：
    `statementrowcells.current_manuscript`），并把这个"顺手修对"的事实写进读数，
    不静默改。
    """
    from . import statementrowcells as SRC   # 惰性：现行稿选择的唯一实现

    picked = SRC.current_manuscript(row)
    rel = _as_rel(picked.get("path"))
    if not rel:
        return "", ""
    reading = MF.classify_manuscript(rel)
    if reading.get("tier") == MF.TIER_FAMILY:
        return str(reading.get("manuscript_id") or ""), str(reading.get("family") or "")
    return "", ""


def _old_primary_id(row: Mapping[str, Any]) -> str:
    """这一行的现行稿（按 `proof_no`；没有 `proof_no` 的旧行退回最大证明号）的旧裸稿号。"""
    from . import statementrowcells as SRC   # 惰性：现行稿选择的唯一实现

    picked = SRC.current_manuscript(row)
    rel = _as_rel(picked.get("path"))
    return _id_of_rel(rel) if rel else ""


def _iter_cells(node: Any, parts: list[str],
                prefix: tuple[Any, ...] = ()) -> Iterable[tuple[tuple[Any, ...], Any]]:
    """按格模式（与 :func:`_walk_cell` 同语法）吐 `(具体路径, 值)`；路径落成键/下标。"""
    if not parts:
        yield prefix, node
        return
    head, rest = parts[0], parts[1:]
    if head == "*":
        if isinstance(node, dict):
            for key in node:
                yield from _iter_cells(node[key], rest, prefix + (key,))
        elif isinstance(node, list):
            for index, item in enumerate(node):
                yield from _iter_cells(item, rest, prefix + (index,))
        return
    if head.endswith("[]"):
        base = node.get(head[:-2]) if isinstance(node, dict) else None
        if not isinstance(base, list):
            return
        for index, item in enumerate(base):
            yield from _iter_cells(item, rest, prefix + (head[:-2], index))
        return
    if isinstance(node, dict) and head in node:
        yield from _iter_cells(node[head], rest, prefix + (head,))


def _cell_label(parts: Iterable[Any]) -> str:
    """具体路径 ⇒ 读数里的格名（`proofs[0].text` / `proof_history[1].text`）。"""
    out = ""
    for part in parts:
        if isinstance(part, int):
            out = f"{out}[{part}]"
        else:
            out = f"{out}.{part}" if out else str(part)
    return out


def _set_cell(root: Any, parts: tuple[Any, ...], value: Any) -> None:
    """把具体路径上的那一格写回原值（形状由 `rewrite_obj` 保持，路径一定存在）。"""
    node = root
    for part in parts[:-1]:
        node = node[part]
    node[parts[-1]] = value


def _restore_signed_cells(got: dict, src: Mapping[str, Any],
                          rel_map: Mapping[str, str],
                          id_maps: Mapping[str, Mapping[str, str]],
                          notes: dict[str, list[dict[str, str]]],
                          cells: Iterable[str] = SIGNED_TEXT_CELLS) -> None:
    """被签正文保持原字节；"本来会改"逐格记读数（不静默跳过）。

    `proof_history[].text` 也在此列：条目自带 `sha`，它是"被换掉的那一版逐字留痕"；
    继承顺手改 `text` 里的号 ⇒ 那一版的 `sha` 再也算不回来，历史不再是原件。这一格
    没有"只改路径/号"的余地：元素只有 `{text, sha, at, replaced_by[, proof_no]}`，
    `proof_no` 是命题内"第几份证明"（不随继承重编号）、`sha`/`replaced_by` 是内容 sha、
    `at` 是时刻 —— 能按映射改的只有 `text` 里的正文号，而那正是签绑住的东西。
    """
    for cell in cells:
        for path, original in _iter_cells(src, cell.split(".")):
            would = rewrite_text(str(original), rel_map, id_maps)
            if would != str(original):
                why = ("这一条正文的 sha 记在它自己的 `sha` 上（历史条目是那一版的逐字"
                       "留痕）；改一个字那一条就对不上") \
                    if cell == "proof_history[].text" else \
                    "V 签绑定这一份正文的 sha（proof_sha256）；改一个字那一签就不再覆盖它"
                notes.setdefault("signed_body_kept", []).append(
                    {"cell": _cell_label(path), "before": str(original),
                     "after": would, "why": why})
            _set_cell(got, path, original)


def rewrite_row(table: str, row: Mapping[str, Any], ctx: Mapping[str, Any],
                audits: list[dict[str, str]] | None = None) -> dict[str, Any]:
    """一条继承行 ⇒ 目标工作区里那一版（主键、路径、裸号格、正文引用全改）。

    `ctx` 的键：`rel_map` / `id_maps` / `by_table` / `ms_maps` / `lit_maps` /
    `copied_sha`。被签的正文格保持原字节（见模块 docstring 的"一条不许越的线"）。
    """
    rel_map = ctx.get("rel_map") or {}
    id_maps = ctx.get("id_maps") or {}
    by_table = ctx.get("by_table") or {}
    notes: dict[str, list[dict[str, str]]] = {}
    src = dict(row)
    field = S.TABLES[table]["id_field"]
    old_id = str(src.get(field) or "")
    new_id = str((by_table.get(table) or {}).get(old_id, old_id))
    got = rewrite_obj(src, rel_map, id_maps)
    # ① 裸号格（结构里那些不带前缀的号）
    for cell, target in BARE_ID_CELLS.get(table, ()):
        _walk_cell(got, cell.split("."), lambda value, m=by_table.get(target) or {}:
                   _map_bare(value, m))
    # ② 自增主键
    got[field] = new_id
    # ③ 表内专有格
    if table == "statements":
        carrier = got.get("quote_carrier")
        if isinstance(carrier, Mapping):
            carrier = dict(carrier)
            mid = _id_of_rel(_as_rel(carrier.get("manuscript")))
            if mid:
                carrier["manuscript_id"] = mid
            got["quote_carrier"] = carrier
        mss = got.get("manuscripts")
        copied_sha = ctx.get("copied_sha") or {}
        if isinstance(mss, Mapping) and mss:
            shas = {str(key): copied_sha[_as_rel(rel)] for key, rel in mss.items()
                    if _as_rel(rel) in copied_sha}
            if shas:
                got["manuscript_sha256"] = shas
        old_mid = str(src.get("manuscript_id") or "")
        old_primary = _old_primary_id(src)
        new_mid, family = _derive_manuscript_id(got)
        if new_mid:
            if old_mid and old_primary and old_mid != old_primary and audits is not None:
                audits.append({"stmt_id": str(src.get("stmt_id") or ""),
                               "field": "manuscript_id",
                               "from": old_mid, "to": new_mid,
                               "old_family": str(src.get("manuscript_family") or ""),
                               "family": family,
                               "why": "原值与 manuscripts 路径先天不一致（旧稿号 "
                                      f"{old_primary}），以 manuscripts 为真相反推"})
            got["manuscript_id"] = new_mid
            if family:
                got["manuscript_family"] = family
        # 有签 ⇒ 现行正文那几格保持原字节；没签 ⇒ 只保历史条目（它们按自己的 `sha`
        # 绑着，与这一行现在有没有签无关）。
        signed = str(src.get("proof_sha256") or "").strip()
        _restore_signed_cells(got, src, rel_map, id_maps, notes,
                              cells=SIGNED_TEXT_CELLS if signed else HISTORY_TEXT_CELLS)
    elif table == "literature":
        got["path"] = _rewrite_library_path(str(got.get("path") or ""), old_id, new_id)
        if got.get("source_request_ids"):
            audits and audits.append(
                {"table": "literature", "id": str(got.get("lit_id") or ""),
                 "field": "source_request_ids", "from": str(got.get("source_request_ids")),
                 "to": "[]", "why": "search_requests 不继承，保留会留死号"})
            got["source_request_ids"] = []
    elif table == "experiments":
        observations = got.get("observations")
        if isinstance(observations, Mapping):
            observations = dict(observations)
            numeric = observations.get("numeric_manuscript")
            if isinstance(numeric, Mapping):
                numeric = dict(numeric)
                mid = _id_of_rel(_as_rel(numeric.get("path")))
                if mid:
                    numeric["manuscript_id"] = mid
                observations["numeric_manuscript"] = numeric
            got["observations"] = observations
    elif table == "relations":
        # ---- 概念号（2026-12-02，多源追加暴露的一处）：`concept_ids[]` 是「裸号」，
        # 而 `BARE_ID_CELLS` 里从来没有它 ⇒ 旧实现在"号恰好不变"时看不出来。
        # 筛选之后号会漂（p2 实机：29→23、ode：385→374）⇒ relations 指向旧号，
        # `verify` 读成 `dangling_concept`（实测 ode 新工作区 17 条）。
        # 三格同源重算：`concept_ids` 逐项映射；`concept_group_key` 按
        # `interactions.concept_pair_key` 的口径（sorted + "|"）重算；`dedup_key` 按
        # `dedup.relation_dedup_key` 用「新」组键 + 原 quote 重算（否则去重键与组键分家）。
        mapping = by_table.get("statements") or {}
        ids = [str(x) for x in (src.get("concept_ids") or [])]
        new_ids = [str(mapping.get(one, one)) for one in ids]
        got["concept_ids"] = new_ids
        group = "|".join(sorted({one for one in new_ids if one}))
        got["concept_group_key"] = group
        if str(src.get("dedup_key") or ""):
            from . import dedup as _DD
            got["dedup_key"] = _DD.relation_dedup_key(
                group, str(got.get("quote") or src.get("quote") or ""))
        if audits is not None and ids != new_ids:
            audits.append({"table": "relations", "id": new_id, "field": "concept_ids",
                           "from": "|".join(ids), "to": "|".join(new_ids),
                           "why": "概念号随命题领新号一起漂（否则 relations 指向旧号）"})
    elif table == "documents":
        # ---- 交付态降级（2026-12-02）：继承的是上一趟的交付态 ----
        #
        # 真机 `paper-rewrite-2` 的 `documents` 里有一行 `kind=paper/status=accepted`
        # （H 审过的那一版），而它的 `doc-signatures/` 与 `out/package/` 都没跟过来
        # ⇒ 新工作区开局就自带一份"已被接受的论文"，拿不出任何凭据。
        # 继承没有签发/审批的权力：交付态一律降成 `draft`，审校三格清空，逐条留读数。
        if str(got.get("kind") or "") == "paper" and str(got.get("status") or "") == "accepted":
            audits and audits.append(
                {"table": "documents", "id": str(got.get("doc_id") or ""),
                 "field": "status", "from": "accepted", "to": "draft",
                 "why": ("继承的是上一趟的交付态：`doc-signatures/` 与 `out/package/` "
                         "没有随继承过来 ⇒ 不许带着 `accepted` 进新工作区")})
            got["status"] = "draft"
            for key in ("review_verdict", "reviewed_by", "reviewed_at"):
                if got.get(key):
                    audits and audits.append(
                        {"table": "documents", "id": str(got.get("doc_id") or ""),
                         "field": key, "from": str(got.get(key)), "to": "",
                         "why": "交付态降级后，上一趟的审校读数不再覆盖这一版"})
                    got[key] = ""
        # ---- 行级归属（2026-12-02）：任务号是运行时表的号，不随继承重发 ----
        #
        # `documents.owner_task` 记的是上一趟的任务号；`tasks` 不继承、目标从 t-000001
        # 重新发号 ⇒ 留着要么撞上别人的顶趟、要么悬挂（p3 实测 t-000005 / t-000535）。
        for key in ("owner_task", "owner_instance", "owner_instance_code"):
            if got.get(key):
                audits and audits.append(
                    {"table": "documents", "id": str(got.get("doc_id") or ""),
                     "field": key, "from": str(got.get(key)), "to": "",
                     "why": "任务/实例号属于上一趟的运行时表，继承不重发号 ⇒ 清空不留死号"})
                got[key] = ""
        # `content_sha256` 是"审的是这一版"的锚（`signatures.content_sha256_of(row)`），
        # 而这一行改过引用 ⇒ 内容变了 ⇒ 存的哈希就是一句过期声称（`verify` 报
        # `content_hash_mismatch`）。改过就重算并留读数；没改过则一个字节不动。
        stored = str(src.get("content_sha256") or "")
        if stored:
            from . import signatures as SIG
            want = SIG.content_sha256_of(got)
            if want != stored.lower():
                if audits is not None:
                    audits.append({"table": "documents", "id": str(got.get("doc_id") or ""),
                                   "field": "content_sha256", "from": stored, "to": want,
                                   "why": "这一行的引用被改成新号 ⇒ 内容变了 ⇒ "
                                          "按同一口径重算（旧哈希是一句过期声称）"})
                got["content_sha256"] = want
    if notes and audits is not None:
        for cell in notes.get("signed_body_kept") or []:
            audits.append({"table": table, "id": new_id, "field": cell["cell"],
                           "from": cell["before"], "to": cell["after"],
                           "why": cell["why"]})
    return got


def _rewrite_library_path(path: str, old_id: str, new_id: str) -> str:
    """`literature.path` 相对 `library/`；文献号变了就换目录名（两个形状都认）。"""
    if not path or old_id == new_id:
        return path
    for head in (old_id + "/", f"library/{old_id}/"):
        if path.startswith(head):
            return new_id + "/" + path[len(head):]
    return path


# ---------------------------------------------------------------- 稿头（文件字节）


def rewrite_manuscript_bytes(raw: bytes, *, old_id: str, new_id: str,
                             rel_map: Mapping[str, str],
                             id_maps: Mapping[str, Mapping[str, str]],
                             producer_label: str = "") -> bytes:
    """一份稿的字节：改稿头（`## 证明` 之前）与签块里的 `手稿号=`，正文一个字节不碰。

    为什么只动稿头：`正文sha` 是 `## 证明` 那一节的 sha（`depsection.proof_body`），
    改正文会让签对不上；而稿头里的 `手稿号` / `命题号=stmt:` / `实验号=exp:` 是身份格
    —— 不改 = 改名后 `identity_state=unmatched`（"签过了"读成"不是签"）。
    没有 `## 证明` 的稿（E 的数值实验稿）：只动签块那一行的 `手稿号=`，别的一律不碰。

    `producer_label`（2026-12-18 L2）：非空时把稿头已有的 `- 产出者：` 行改成
    `<producer_label>`（只改已有行、不补缺行；正文不碰 ⇒ `proof_sha` 不变）。
    """
    text = raw.decode("utf-8")
    lines = text.split("\n")
    cut = _proof_section_line(text, lines)

    def _cell(match: "re.Match[str]") -> str:
        return match.group(1) + new_id if match.group(2) == old_id else match.group(0)

    if cut is not None:
        head = "\n".join(lines[:cut])
        tail = "\n".join(lines[cut:])
        head = rewrite_text(head, rel_map, id_maps)
        head = SIGN_CELL_RE.sub(_cell, head)
        if producer_label:
            head = SIGNS.relabel_producer_text(head, producer_label)
        out = head + "\n" + tail
    else:
        # 没有 `## 证明` 的稿（E 的数值实验稿 / B 侧草稿）：`manuscript_proof_body`
        # 读成空串 ⇒ 没有"被签的那一节"。这时只改稿头的元信息行（`- ` 起头的那几行，
        # 签块也在其中），别的行一律不碰 —— 不拿"没有证明节"当"整份都可以改"。
        kept: list[str] = []
        for line in lines:
            if line.lstrip().startswith("- "):
                line = SIGN_CELL_RE.sub(_cell, rewrite_text(line, rel_map, id_maps))
                line = SIGNS.relabel_producer_text(line, producer_label)
            kept.append(line)
        out = "\n".join(kept)
    if out == text:
        return raw              # 没改就交回原字节（换行风格 / BOM 一律不碰）
    return out.encode("utf-8")


def _proof_section_line(text: str, lines: list[str]) -> int | None:
    """`## 证明` 那一节标题所在的行下标（0 基）；没有这一节 ⇒ `None`。

    节名与节边界只认 `depsection`（唯一实现），本函数只做"把文件切成稿头 / 正文"。
    """
    try:
        from . import depsection as DS
    except Exception:      # pragma: no cover —— 导入失败时退回最保守的形状（整份都算正文）
        return None
    _body, heading = DS.section_lines(text, DS.SECTION_PROOF)
    return (heading - 1) if heading else None
