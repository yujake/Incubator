# -*- coding: utf-8 -*-
"""经验继承（前置守卫）：目标必须是空的 / 同一源可以再继承 / 源与目标必须同版。

## 为什么需要这一层（2026-11-30，P1）

继承的语义是"把源里被引的资产搬进一个新工作区"。改前没有这道守卫时，把一个
非空、且与源不是同一版的目标交给继承，会把源里的每一行再领一遍新号插进去：
实测 385 行的台账变成 770 行、`relations` 354→708、`counters` 翻倍、`verify` 370 红
（`agentflow/temp/inherit-gaps2/REPORT.md` §1）。两条命题在册两版不是"合并"，是
静默造出第二套事实 —— 所以这里改成受控拒，并点名是哪张表已有行 / 哪一项版本不同。

## 三档（不是两档）

| 目标状态 | 判据 | 处置 |
|---|---|---|
| 空 | `researchbase.empty_ledger_reading`（研究台账全 0 行 + `events.jsonl` 0 字节） | 放行 |
| 非空、但整份台账都能归到 `data/inherit-ledger.json` 里「已登记的来源」 | `registered_cover_reading`（每一行的主键都落在某个已登记来源的 `tables` 映射值里） | 放行：本次按「追加注册」（新来源领新号；已登记的行一个字节不改） |
| 其余（有归不进去的行 / 无台账） | 两条都不成立 | 受控拒 `target_not_empty` |
| 源与目标的 schema 版本不同 | 七张表逐表比 `schema_version` | 受控拒 `schema_version_mismatch` |

第三档里的"「另一个」已登记来源"是 2026-12-02 业主口径带来的：继承 = 在命题台账里
「注册」来源的命题（不是搬表）⇒ 一个目标可以先从 S1 继承、再从 S2 继承。所以判据不是
"这一行是不是「这个」源继承来的"（`same_source_reading` 只用于读数），而是"这一行是不是
「某个已登记来源」继承来的"。两种情形的处置相同：已登记的行不重领号、不重压。

## 版本

目标不是一个空目录（`data/` 在盘上）时，逐张表读源与目标文件里的 `schema_version`；
目标还没有 `data/`（或 `--force` 要清空重建）时，目标的版本按当前代码的
`schema.SCHEMA_VERSION` 算。任一张表两边不等 ⇒ 受控拒（不同版之间不做"合并"）。

本模块只读：不写盘、不发号、不改任何一行。
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Mapping

from . import researchbase as RB
from . import schema as S
from .inherit_closure import INHERIT_TABLES
from .store import Store

#: 继承台账的相对路径（与 `inherit.LEDGER_REL` 同一个落点；这里独立写一份是为了
#: 守卫能在入口 import 它之前工作，且不把入口拖回"实现半"的体积）。
LEDGER_REL = "data/inherit-ledger.json"

#: 受控拒的码（判据按它认；一条问题串以它开头）。
REFUSAL_NOT_EMPTY = "target_not_empty"
REFUSAL_VERSION = "schema_version_mismatch"
#: 源的五张表过不了当前 schema 校验（2026-12-09，继承在这份源上先建表再炸）。
REFUSAL_SOURCE_TABLE = "source_table_invalid"

#: 拒信里逐行点名的上限（再多就只在 `--json` 的读数里给；不截掉事实，只截掉噪音）。
SOURCE_BAD_LINES = 40


def _table_file(root: Path, table: str) -> Path:
    spec = S.TABLES.get(table) or {}
    return Path(root) / "data" / str(spec.get("file") or (table + ".json"))


def _version_of(root: Path, table: str) -> tuple[Any, str]:
    """一张表文件里声明的 `schema_version`：`(值, 读不出来的原因)`。"""
    path = _table_file(root, table)
    if not path.is_file():
        return None, f"{path.name} 不在盘上"
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return None, f"{path.name} 读不出来（{type(exc).__name__}: {exc}）"
    if not isinstance(doc, Mapping):
        return None, f"{path.name} 顶层不是对象"
    value = doc.get("schema_version")
    if value is None:
        return None, f"{path.name} 没有 schema_version"
    return value, ""


def _read_rows(root: Path, table: str) -> tuple[list[dict] | None, str]:
    """目标某张表的行（缺失 ⇒ 空表；读不成 ⇒ `None` + 原因，三态）。"""
    path = _table_file(root, table)
    if not path.is_file():
        return [], ""
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return None, f"{path.name} 读不出来（{type(exc).__name__}: {exc}）"
    rows = doc.get("rows") if isinstance(doc, Mapping) else None
    if not isinstance(rows, list):
        return None, f"{path.name} 里没有 rows 数组"
    return [dict(r) for r in rows if isinstance(r, Mapping)], ""


def _read_ledger(root: Path) -> dict[str, Any]:
    """目标工作区的继承台账（缺失 ⇒ 空；读不成 ⇒ checked=False）。"""
    path = Path(root) / LEDGER_REL
    if not path.is_file():
        return {"checked": True, "doc": {"sources": {}}, "why": "台账不在盘上（这一份目标没继承过）"}
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return {"checked": False, "doc": {"sources": {}},
                "why": f"{LEDGER_REL} 读不出来（{type(exc).__name__}: {exc}）"}
    if not isinstance(doc, Mapping) or not isinstance(doc.get("sources"), Mapping):
        return {"checked": False, "doc": {"sources": {}},
                "why": f"{LEDGER_REL} 里没有 sources 字典"}
    return {"checked": True, "doc": dict(doc), "why": ""}


def empty_reading(target: str | Path) -> dict[str, Any]:
    """目标工作区是不是空的（判据复用 `researchbase.empty_ledger_reading`）。

    `data/` 不在盘上 ⇒ 按"空目标"（还没被初始化，没有任何表可合并）。
    """
    root = Path(target).expanduser().resolve()
    if not (root / "data").is_dir():
        return {"checked": True, "is_empty": True, "counts": {}, "events_bytes": 0,
                "unreadable": [], "why": "目标还没有 data/（空目标）"}
    try:
        got = RB.empty_ledger_reading(Store(root))
    except Exception as exc:  # noqa: BLE001 —— 读不成要报出来，不许折成"空"
        return {"checked": False, "is_empty": False, "counts": {}, "events_bytes": None,
                "unreadable": [f"{type(exc).__name__}: {exc}"],
                "why": f"目标台账读不出来（{type(exc).__name__}: {exc}）"}
    return {"checked": bool(got.get("checked")), "is_empty": bool(got.get("is_empty")),
            "counts": dict(got.get("counts") or {}),
            "events_bytes": got.get("events_bytes"),
            "unreadable": list(got.get("unreadable") or []),
            "why": str(got.get("reason") or "")}


# ---------------------------------------------------------------- 源侧逐表校验


def _source_rows(source: Path, table: str) -> tuple[list | None, str]:
    """源某张表的 `rows`；读不成 ⇒ `(None, 为什么)`（三态：缺 / 读不成 / 有行）。"""
    path = _table_file(source, table)
    if not path.is_file():
        return None, f"源没有 `{table}` 表文件（{path.name} 不在盘上）"
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return None, f"源的 `{table}` 读不出来（{type(exc).__name__}: {exc}）"
    rows = doc.get("rows") if isinstance(doc, Mapping) else None
    if not isinstance(rows, list):
        return None, f"源的 `{table}` 里没有 rows 数组"
    return rows, ""


#: 拒信里"收到什么值"的那一句（`validate` 的拒信统一写「收到 <repr>」）。
_RECEIVED_RE = re.compile(r"收到\s+(.+?)(?:\s+——|\s*$)", re.S)


def _row_field(table: str, message: str) -> str:
    """这条拒信在说哪一格（best-effort：拿行类的字段名去对）。

    为什么只是 best-effort：`validate` 的拒信是人话，不是结构化读数。逐行点名的
    权威部分是 `表.rows[i]` 与逐字拒信（都原样带上）；字段名这半边是给"一眼
    看见是哪一格"用的，对不上就留空，不猜。
    字段名单从 `S.TABLES[table]["row"]` 那个行类现取（`TABLES` 是"表名 → 行类"的
    唯一登记处），不另写一份。
    """
    cls = (S.TABLES.get(table) or {}).get("row")
    names = [name for name in getattr(cls, "__dataclass_fields__", {})
             if name and name in message]
    return max(names, key=len) if names else ""


def _row_value(message: str) -> str:
    """这条拒信里"收到"的那个值（同上，best-effort）。"""
    got = _RECEIVED_RE.search(str(message or ""))
    return got.group(1).strip() if got else ""


def source_tables_reading(source: str | Path,
                          tables: tuple[str, ...] = INHERIT_TABLES) -> dict[str, Any]:
    """源工作区的五张表逐表过一遍当前 schema（继承之前，一个字节都没写）。

    判据与 `store.tx` 提交块里那一句是同一套：逐行 `row_from_dict` + `validate` +
    `check_array_invariants`，再整表 `validate_table`（后者补上"重复主键 / 重复幂等键"
    这类跨行判据）。所以"这里过了"与"整表写盘不会炸"是同一件事，不是另一套口径。

    为什么必须先查源：改前继承是"先 `store.init` 建出目标十九张空表，再在
    `store.tx` 里整表校验"—— 历史工作区里 25 行旧写口落的撤销行会让那笔事务整笔失败，
    而失败发生在建表之后（真机 `temp/inherit-myresearch/target-probe` 就是那份半成品）。
    把校验挪到最前面，"受控拒 + 零写入"才是一句真话。

    返回 `{checked, problems, bad_rows, bad_count, tables}`；`bad_rows` 逐条给
    `{table, index, id, field, value, message}`（`message` 是 `validate` 的原话）。
    """
    root = Path(source).expanduser().resolve()
    tables_got: dict[str, dict[str, Any]] = {}
    bad_rows: list[dict[str, Any]] = []
    problems: list[str] = []
    for table in tables:
        rows, why = _source_rows(root, table)
        if rows is None:
            tables_got[table] = {"checked": False, "rows": None, "bad_rows": 0,
                                 "problems": [why]}
            problems.append(why)
            continue
        field_id = str((S.TABLES.get(table) or {}).get("id_field") or "id")
        this_bad: list[dict[str, Any]] = []
        for index, raw in enumerate(rows):
            message = ""
            try:
                if not isinstance(raw, Mapping):
                    raise ValueError(f"{table}.rows[{index}] 必须是对象")
                obj = S.row_from_dict(table, dict(raw))
                obj.validate()
                array_problems = S.check_array_invariants(table, obj)
                if array_problems:
                    raise ValueError("；".join(array_problems))
            except (TypeError, ValueError) as exc:
                message = f"{table}.rows[{index}] 校验失败：{exc}"
            if not message:
                continue
            ident = str(raw.get(field_id) or "") if isinstance(raw, Mapping) else ""
            this_bad.append({"table": table, "index": index, "id": ident,
                             "field": _row_field(table, message),
                             "value": _row_value(message), "message": message})
        # 跨行判据（重复主键 / 重复幂等键）：逐行都过了才可能剩下这一档。
        if not this_bad:
            try:
                S.validate_table(table, {"schema_version": S.SCHEMA_VERSION, "rows": rows})
            except ValueError as exc:
                this_bad.append({"table": table, "index": -1, "id": "",
                                 "field": "", "value": "", "message": str(exc)})
        bad_rows.extend(this_bad)
        tables_got[table] = {"checked": not this_bad, "rows": len(rows),
                             "bad_rows": len(this_bad),
                             "problems": [one["message"] for one in this_bad]}
        problems.extend(one["message"] for one in this_bad)
    return {"checked": not problems, "problems": problems, "bad_rows": bad_rows,
            "bad_count": len(bad_rows), "tables": tables_got}


def _source_table_problem(reading: Mapping[str, Any]) -> str:
    """脏源的拒信：逐行点名（表 / 行号 / 字段 / 收到值），并承诺零写入。"""
    bad = list(reading.get("bad_rows") or [])
    lines = []
    for one in bad[:SOURCE_BAD_LINES]:
        index = int(one.get("index") if one.get("index") is not None else -1)
        where = (f"{one.get('table')}.rows[{index}]" if index >= 0
                 else f"{one.get('table')}（整表）")
        ident = f"（{one.get('id')}）" if one.get("id") else ""
        field = f"字段 `{one.get('field')}`，" if one.get("field") else ""
        value = f"收到 {one.get('value')}，" if one.get("value") else ""
        message = str(one.get("message") or "")
        if len(message) > 200:
            message = message[:200] + "…"
        lines.append(f"  - {where}{ident}{field}{value}原话：{message}")
    more = (f"\n  … 另有 {len(bad) - SOURCE_BAD_LINES} 行（完整清单见 --json 的 "
            f"`source_tables.bad_rows`）" if len(bad) > SOURCE_BAD_LINES else "")
    return (
        f"{REFUSAL_SOURCE_TABLE}：源工作区的表过不了当前 schema 校验（共 "
        f"{len(bad)} 行）—— 继承要把这五张表整表写进目标，而 `store.tx` 提交时会用"
        "同一套判据再查一遍：照现在这样搬，会在「目标已经建出十九张空表之后」整笔失败"
        "（真机现场就是那份半成品）。所以这里受控拒、一个字节都没写：没有建目标目录，"
        "也没有留下空表。逐行：\n" + "\n".join(lines) + more + "\n"
        "两条正路：① 旧写口落的历史行（16 位截断 / 路径形态的 `voided_code_to`）"
        "可用 `agentflow repair --fix-void-sha`（缺省 dry-run，先看清单再 `--apply`）"
        "按 `code/exp/*.py` 现算 64 位 sha 修好；② 其余形态按上面每行的「字段 / 收到值」"
        "改源里那一行 —— 源工作区若在只读纪律下，就换一份源副本再改。"
        "（这一刻之前写下的历史行由 `schema.is_legacy_void_trail` 读兼容放行，"
        "今天新写的同一形态仍拒。）")


def version_reading(source: str | Path, target: str | Path, *,
                    force: bool = False) -> dict[str, Any]:
    """源与目标逐表的 schema 版本；`differences` 非空 = 不同版。"""
    src = Path(source).expanduser().resolve()
    dst = Path(target).expanduser().resolve()
    # `--force` 会把目标清空重建到当前版；目标还没有 data/ 时同理。
    target_is_current = bool(force) or not (dst / "data").is_dir()
    source_version: dict[str, Any] = {}
    target_version: dict[str, Any] = {}
    problems: list[str] = []
    differences: list[dict[str, Any]] = []
    for table in INHERIT_TABLES:
        src_value, src_why = _version_of(src, table)
        if src_value is None:
            problems.append(f"源的 `{table}` 版本读数读不出来（{src_why}）")
            continue
        source_version[table] = src_value
        if target_is_current:
            dst_value: Any = S.SCHEMA_VERSION
        else:
            dst_value, _dst_why = _version_of(dst, table)
            if dst_value is None:
                dst_value = S.SCHEMA_VERSION
        target_version[table] = dst_value
        if src_value != dst_value:
            differences.append({"table": table, "source": src_value, "target": dst_value})
    if problems:
        return {"checked": False, "source": source_version, "target": target_version,
                "differences": differences, "problems": problems}
    return {"checked": True, "source": source_version, "target": target_version,
            "differences": differences, "problems": []}


def registered_cover_reading(target: str | Path) -> dict[str, Any]:
    """目标里的每一行是不是都能归到「已登记的来源」（多源追加那一档的判据）。

    2026-12-02 业主口径：「继承 = 在命题台账里「注册」来源的命题（不是搬表）」。
    于是一个目标可以先后从 S1、S2 继承 —— 这是「追加注册」，不是"非空目标"错误。
    判据只有一条：目标七张表的每一行，主键都要落在 `data/inherit-ledger.json` 里
    「某个已登记来源」的 `tables` 映射值里（来源可以不是这一趟要给的那个）。

    覆盖 ⇒ 放行（新来源领新号追加，已有行一个字节不改）；
    有归不进去的行 ⇒ 那些行不是继承来的（本趟里自己写的 / 历史残留），仍受控拒：
    对它们做"追加注册"会让在册两套事实（旧号与新号各一版），这正是守卫要拦的形态。
    """
    dst = Path(target).expanduser().resolve()
    ledger = _read_ledger(dst)
    if not ledger.get("checked"):
        return {"checked": False, "covers": False, "per_table": {}, "sources": [],
                "why": str(ledger.get("why") or "")}
    sources = (ledger.get("doc") or {}).get("sources") or {}
    union: dict[str, set[str]] = {table: set() for table in INHERIT_TABLES}
    registered: list[str] = []
    for key, view in sources.items():
        if not isinstance(view, Mapping):
            continue
        registered.append(str(key))
        tables = view.get("tables") if isinstance(view.get("tables"), Mapping) else {}
        for table in INHERIT_TABLES:
            mapping = tables.get(table) if isinstance(tables.get(table), Mapping) else {}
            union[table].update(str(value) for value in mapping.values())
    per_table: dict[str, dict[str, Any]] = {}
    problems: list[str] = []
    for table in INHERIT_TABLES:
        field = str((S.TABLES.get(table) or {}).get("id_field") or "id")
        rows, why = _read_rows(dst, table)
        if rows is None:
            problems.append(f"目标 `{table}` {why}")
            continue
        foreign_ids = [str(row.get(field) or "") for row in rows
                       if str(row.get(field) or "") not in union[table]]
        per_table[table] = {"rows": len(rows), "foreign": len(foreign_ids),
                            "foreign_ids": foreign_ids[:8]}
    if problems:
        return {"checked": False, "covers": False, "per_table": per_table,
                "sources": sorted(registered), "why": "；".join(problems)}
    covers = all(int(one.get("foreign") or 0) == 0 for one in per_table.values())
    return {"checked": True, "covers": covers, "per_table": per_table,
            "sources": sorted(registered),
            "why": ("目标每一行都能归到已登记的来源（追加注册放行）" if covers
                    else "目标里有归不到任何已登记来源的行")}


def same_source_reading(target: str | Path, source: str | Path) -> dict[str, Any]:
    """目标里的每一行是不是都来自这个源（台账映射值 ⊇ 目标行号）。

    返回 `{checked, same_source, per_table, why}`；`per_table[表]` 给出
    `{"rows", "foreign", "foreign_ids"}`，`foreign` 是"不是从这个源继承来的"行数。
    """
    dst = Path(target).expanduser().resolve()
    key = str(Path(source).expanduser().resolve())
    ledger = _read_ledger(dst)
    if not ledger.get("checked"):
        return {"checked": False, "same_source": False, "per_table": {},
                "why": str(ledger.get("why") or "")}
    sources = (ledger.get("doc") or {}).get("sources") or {}
    view = sources.get(key)
    if not isinstance(view, Mapping):
        return {"checked": True, "same_source": False, "per_table": {},
                "why": f"{LEDGER_REL} 里没有这个源的记录（目标不是它继承出来的）"}
    tables = view.get("tables") if isinstance(view.get("tables"), Mapping) else {}
    per_table: dict[str, dict[str, Any]] = {}
    problems: list[str] = []
    for table in INHERIT_TABLES:
        field = str((S.TABLES.get(table) or {}).get("id_field") or "id")
        mapped = {str(v) for v in ((tables.get(table) or {}) or {}).values()}
        rows, why = _read_rows(dst, table)
        if rows is None:
            problems.append(f"目标 `{table}` {why}")
            continue
        foreign_ids = [str(row.get(field) or "") for row in rows
                       if str(row.get(field) or "") not in mapped]
        per_table[table] = {"rows": len(rows), "foreign": len(foreign_ids),
                            "foreign_ids": foreign_ids[:8]}
    if problems:
        return {"checked": False, "same_source": False, "per_table": per_table,
                "why": "；".join(problems)}
    same = all(one["foreign"] == 0 for one in per_table.values())
    return {"checked": True, "same_source": same, "per_table": per_table,
            "why": ("目标每一行都在这个源的映射里（同源再继承）" if same
                    else "目标里有不是从这个源继承来的行")}


def _non_empty_problem(empty: Mapping[str, Any],
                       same: Mapping[str, Any] | None,
                       cover: Mapping[str, Any] | None = None) -> str:
    """非空目标的拒信：点名哪张表已有行（以及哪几行归不到已登记来源）。"""
    counts = {t: int(n or 0) for t, n in (empty.get("counts") or {}).items() if n}
    have = "、".join(f"`{t}` {n} 行" for t, n in sorted(counts.items())) or "（没有非空表）"
    foreign = ""
    for reading, label in ((cover, "归不到任何已登记来源的行"),
                           (same, "不是从这个源继承来的行")):
        if reading is None or not reading.get("per_table"):
            continue
        parts = []
        for table, one in sorted((reading.get("per_table") or {}).items()):
            if int(one.get("foreign") or 0):
                ids = "、".join(x for x in (one.get("foreign_ids") or []) if x)
                parts.append(f"`{table}` {one['foreign']} 行"
                             + (f"（例如 {ids}）" if ids else ""))
        if parts:
            foreign += ("\n其中" + label + "：" + "；".join(parts) + "。")
            break
    return (
        f"{REFUSAL_NOT_EMPTY}：目标工作区不是空的 —— {have}；`events.jsonl` "
        f"{empty.get('events_bytes')} 字节。"
        "继承只往空工作区里搬；把源整表再插一遍会在册两套命题（同号/新号各一版），"
        "所以这里受控拒、一个字节都没写。" + foreign + "\n"
        "两条正路：① 换一个空目标再继承（`--root <空目录>`，或另建一个项目工作区）；"
        "② 先把目标清空（`--force` 清空重建会把旧台账与旧号一起作废；"
        "或删掉目标目录后重跑）。同一个源再继承到同一目标不算非空错误 —— "
        "「从另一个已登记来源接着继承也不算」（业主 2026-12-02：继承是在台账里注册"
        "来源的命题 ⇒ 追加、不是替换；新来源领新号）。这一档要求目标里每一行都能归到 "
        "`data/inherit-ledger.json` 已登记的某个来源的映射。")


def _version_problem(versions: Mapping[str, Any]) -> str:
    pairs = "；".join(f"`{one['table']}` 源 {one['source']} / 目标 {one['target']}"
                      for one in (versions.get("differences") or []))
    return (
        f"{REFUSAL_VERSION}：源与目标的 schema 版本不同（{pairs}）。"
        "不同版之间不做继承（表结构/字段口径可能已经变了，照旧行写进去会让目标在"
        "下一次读表时炸，而写的那一刻看不出来）。两条正路：① 换一个与源同版的目标"
        "（空目录里 `init` 出来的就是当前版）；② 先把源/目标迁到同一版（或先用 "
        "`--force` 在目标上按当前版清空重建）再继承。")


def preflight(source: str | Path, target: str | Path, *,
              force: bool = False) -> dict[str, Any]:
    """继承之前的三道判据：版本同版 / 目标空（或同源）/ 读得成全。

    返回 `{checked, problems, refusal, empty, same_source, versions, counts, ...}`；
    `checked=False` + `problems` 非空 = 受控拒（一个字节都没写）。
    """
    src = Path(source).expanduser().resolve()
    dst = Path(target).expanduser().resolve()
    if not (src / "data").is_dir():
        # 源根本不是工作区：这一档由"读源"的那一层点名（与 `cited_closure` 同一句话），
        # 守卫不抢它 —— 否则 CLI 的拒信会从"没有 data/"变成"版本读数读不出来"。
        return {"checked": False,
                "problems": [f"{src} 不像工作区：没有 data/ 目录"],
                "refusal": "source_not_a_workspace", "empty": None, "same_source": None,
                "versions": {}, "counts": {}, "source": str(src), "target": str(dst)}
    problems: list[str] = []
    refusal = ""
    versions = version_reading(src, dst, force=force)
    if not versions.get("checked"):
        return {"checked": False, "problems": list(versions.get("problems") or []),
                "refusal": REFUSAL_VERSION, "empty": None, "same_source": None,
                "versions": versions, "counts": {}}
    if versions.get("differences"):
        problems.append(_version_problem(versions))
        refusal = REFUSAL_VERSION
    # 源侧逐表校验必须在这里、也就是任何写盘（`store.init` / 落工作区标记）之前：
    # 脏源若走到 `store.tx` 才炸，目标盘上已经留下十九张空表 —— "一个字节都没写"
    # 就成了假话。CLI 在 `init_workspace` 之前调本函数，实现只有这一处。
    source_tables = source_tables_reading(src)
    if not source_tables.get("checked"):
        problems.append(_source_table_problem(source_tables))
        refusal = refusal or REFUSAL_SOURCE_TABLE
    empty = empty_reading(dst)
    same: dict[str, Any] | None = None
    cover: dict[str, Any] | None = None
    if not empty.get("checked"):
        # 版本已经不同的那一档会先被上面拒掉；这里不再补一句"台账读不成"的噪音
        # （读不成很可能正是那一版的 `Store` 拒读），但读数仍原样带回。
        if not versions.get("differences"):
            problems.append(
                "目标台账读不成 ⇒ 判不了它是不是空的（没查成不是「空」）："
                + "；".join(empty.get("unreadable") or [])
                + "。先跑 `agentflow verify` 定位。")
            refusal = refusal or REFUSAL_NOT_EMPTY
    elif not empty.get("is_empty"):
        same = same_source_reading(dst, src)
        cover = registered_cover_reading(dst)
        if not cover.get("checked"):
            problems.append(
                "目标不是空的，而它的继承台账读不成 ⇒ 判不了这些行是不是已登记来源"
                "继承来的：" + str(cover.get("why") or "未知原因"))
            refusal = refusal or REFUSAL_NOT_EMPTY
        elif not cover.get("covers"):
            if not force:
                problems.append(_non_empty_problem(empty, same, cover))
                refusal = refusal or REFUSAL_NOT_EMPTY
    return {"checked": not problems, "problems": problems, "refusal": refusal,
            "empty": {"checked": bool(empty.get("checked")),
                      "is_empty": bool(empty.get("is_empty")),
                      "counts": dict(empty.get("counts") or {}),
                      "events_bytes": empty.get("events_bytes"),
                      "why": str(empty.get("why") or "")},
            "same_source": same,
            "registered_cover": cover,
            "append": {"allowed": bool(cover and cover.get("covers")),
                       "sources": list((cover or {}).get("sources") or []),
                       "why": ("目标每一行都归到已登记来源 ⇒ 本次按追加注册"
                               if (cover and cover.get("covers")) else "")},
            "versions": versions,
            "source_tables": source_tables,
            "counts": dict(empty.get("counts") or {}),
            "source": str(src), "target": str(dst)}
