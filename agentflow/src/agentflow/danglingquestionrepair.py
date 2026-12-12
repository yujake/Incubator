# -*- coding: utf-8 -*-
"""存量修复：把「指向没继承进来的表」的 `for_question_id` 清空（数据修复）。

## 现场（2026-12-12，`temp/inherit4probe/REPORT.md` §3 与 §4 另发现 ①）

`projects/my-research-4` 的 `verify` 唯一 error 是 `dangling_question_ref`：

```
experiments 000141  for_question_id='000000'  →  research_questions 0 行
```

成因不在这一行，而在继承落点：`research_questions` 按设计不继承（见
`inherit_renumber.BARE_ID_CELLS` 里 `experiments` 那一段的注释：「`for_question_id`
指 `research_questions`（不继承 ⇒ 没有映射，原样留）」）—— 于是源工作区里合法的
一个问题号，被原样搬进了目标工作区，而目标里那张表是空的。

## 为什么选「清这一格」而不是改继承落点

两条都能把 error 清零，但代价不同：

- 清这一格（本命令）：只动这一格数据；「这一行在本工作区回答的是哪个研究问题」
  的答案是「没有」—— 这正是事实（那张表一行都没搬进来）。旧值不丢：它进快照、
  进修复账（`data/repair-dangling-question-ref.jsonl`），可复算。
- 改继承落点：`inherit_land` 要在落盘时把指向未继承表的号置空，这改的是
  所有工作区的继承语义（还包括 `attack_plans` 同样的那一格），要有自己的
  判据与一次真机复算；它不会把盘上已经错了的这一行修好（目标工作区照样
  error 1）。所以它是「下一条提案」，不是这一趟的修法。

本命令的处置面只有一格：`for_question_id` 非空、且指向的目标表里没有这一行。
两层表（`experiments` / `attack_plans`）走同一份实现 —— `verify` 就是这么判的
（`verify.py` 的两处 `dangling_question_ref` 是同一个形状）。

## 三条纪律

- 缺省 dry-run；`--apply` 先快照要动的那几张表，一个事务改完，写后逐行回读，
  账追加一行（账里记旧值）。
- 只清「悬空」的那一格；指向在册问题的行一个字节都不动。
- 幂等：再跑一次 `changes` 为 0。
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Mapping

from . import schema as S

#: 修复账（工作区自己的账，不是表）。
REPAIR_LEDGER_REL = "data/repair-dangling-question-ref.jsonl"
#: 写入前快照的落点。
REPAIR_SNAPSHOT_DIR = "data/repairs/dangling-question-ref"

#: 处置面：表 → (主键格, 指向格, 目标表, 目标主键格)。
#:
#: 只登记 `verify` 真的会判 `dangling_question_ref` 的两处；多登记一张表就是放宽
#: 「哪一格可以被清掉」这条权限面。
SCOPE: dict[str, tuple[str, str, str, str]] = {
    "experiments": ("experiment_id", "for_question_id",
                    "research_questions", "question_id"),
    "attack_plans": ("plan_id", "for_question_id", "research_questions", "question_id"),
}

#: 逐条三档处置。
PLANNED = "planned"
CONSISTENT = "consistent"
UNREPAIRABLE = "unrepairable"


def _text(value: Any) -> str:
    return "" if value is None else str(value)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _snapshot(workspace: Path, table: str) -> tuple[str, str]:
    """写入前快照整份 `data/<table>.json`；快照失败就抛（宁可这一趟不写）。"""
    src = workspace / "data" / f"{table}.json"
    stamp = S.now_iso().replace(":", "").replace("+", "_")
    dest = workspace / REPAIR_SNAPSHOT_DIR / f"{stamp}-{table}.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    payload = src.read_bytes()
    dest.write_bytes(payload)
    want = hashlib.sha256(payload).hexdigest()
    if _sha256_file(dest) != want:
        raise ValueError(f"快照写完回读不一致：{dest}（这一趟不写盘）")
    return dest.relative_to(workspace).as_posix(), want


def _append_ledger(workspace: Path, entry: Mapping[str, Any]) -> str:
    """把这一趟的修复账追加一行（JSONL；换行固定 `\\n`）。"""
    path = workspace / REPAIR_LEDGER_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(dict(entry), ensure_ascii=False, sort_keys=True,
                            default=str) + "\n")
    return REPAIR_LEDGER_REL


def repair_dangling_question_refs(root: str | Path, store: Any, *,
                                  apply: bool = False) -> dict[str, Any]:
    """`repair --fix-dangling-question-ref` 的实现体（缺省 dry-run）。

    读：`SCOPE` 里的两层表 + `research_questions`（全部只读）。
    写：`--apply` 时先快照要动的表，一个事务把悬空那一格置空（写 `null`，与其余行
    同一形态），写后逐行回读，账追加一行。
    判据：只清「非空 且 目标表里没有这个号」的那一格；0 变化也算查成了（幂等）。
    """
    workspace = Path(str(root or "")).expanduser().resolve()
    out: dict[str, Any] = {
        "checked": False, "applied": False, "root": str(workspace),
        "tables": [], "scanned": 0, "changes": 0,
        "planned": [], "consistent": 0, "unrepairable": [],
        "snapshot": [], "ledger": "", "written": [], "unmoved": [],
        "problems": [], "why": "",
    }
    try:
        questions = store.rows("research_questions")
    except Exception as exc:  # noqa: BLE001 —— 目标表读不出来就判不了"悬空"
        out["why"] = f"`research_questions` 读不出来（{type(exc).__name__}: {exc}）⇒ 没查成"
        return out
    q_ids = {_text(q.get("question_id")) for q in questions}
    out["question_ids"] = len(q_ids)
    rows_by_table: dict[str, list[dict[str, Any]]] = {}
    for table, (id_cell, cell, target, target_id) in SCOPE.items():
        try:
            rows = [dict(r) for r in store.rows(table)]
        except Exception as exc:  # noqa: BLE001 —— 读不出来的表要说出口
            out["unrepairable"].append({
                "table": table, "id": "", "cell": cell,
                "why": f"`{table}` 读不出来（{type(exc).__name__}: {exc}）⇒ 这一张表没查成"})
            continue
        rows_by_table[table] = rows
        out["tables"].append(table)
        out["scanned"] += len(rows)
        for row in rows:
            rid = _text(row.get(id_cell))
            value = _text(row.get(cell)).strip()
            if not value:
                out["consistent"] += 1
                continue
            if value in q_ids:
                out["consistent"] += 1
                continue
            out["planned"].append({
                "table": table, "id": rid, "cell": cell, "from": value, "to": None,
                "why": (f"{cell}={value!r} 指向 {target}（不继承 ⇒ 本工作区 "
                        f"{len(q_ids)} 行）里没有这个号 ⇒ 悬空引用")})
    out["changes"] = len(out["planned"])
    out["checked"] = True
    if not (apply and out["planned"]):
        return out

    touched: dict[str, list[dict[str, Any]]] = {}
    for one in out["planned"]:
        touched.setdefault(one["table"], []).append(one)
    try:
        for table, (id_cell, cell, _target, _tid) in SCOPE.items():
            if table not in touched:
                continue
            would = []
            for row in rows_by_table.get(table, []):
                copy = dict(row)
                rid = _text(row.get(id_cell))
                if any(one["id"] == rid for one in touched[table]):
                    copy[cell] = None
                would.append(copy)
            S.validate_table(table, {"schema_version": S.SCHEMA_VERSION, "rows": would})
    except ValueError as exc:
        out["checked"] = False
        out["why"] = f"清完仍有行过不了整表校验 ⇒ 这一趟一个字节都没写：{exc}"
        return out

    snapshots: dict[str, str] = {}
    try:
        for table in touched:
            rel, _sha = _snapshot(workspace, table)
            snapshots[table] = rel
    except (OSError, ValueError) as exc:
        out["problems"].append(f"快照没落成 ⇒ 这一趟不写盘（{exc}）")
        return out
    out["snapshot"] = [snapshots[t] for t in touched]
    moved: list[str] = []
    try:
        with store.tx(*sorted(touched), actor="repair",
                      note="repair.fix-dangling-question-ref") as tx:
            for table, one_list in touched.items():
                id_cell, cell, _target, _tid = SCOPE[table]
                live = {_text(r.get(id_cell)): dict(r) for r in tx.rows(table)}
                for one in one_list:
                    row = live.get(one["id"])
                    if not row:
                        raise ValueError(f"{table} 里找不到主键 {one['id']}（这一趟不写盘）")
                    if _text(row.get(cell)).strip() != one["from"]:
                        raise ValueError(
                            f"{table}:{one['id']} 的 `{cell}` 在两次读之间变过"
                            "（这一趟不写盘）")
                    row[cell] = None
                    tx.upsert(table, row,
                              note=f"repair.fix-dangling-question-ref:{one['id']}")
                    moved.append(f"{table}:{one['id']}")
    except Exception as exc:  # noqa: BLE001 —— 写失败要说出口，快照还在
        return {**out, "applied": False,
                "problems": [f"写盘失败（{type(exc).__name__}: {exc}）；"
                             f"快照在 {out['snapshot']}"]}
    unmoved = []
    for one in out["planned"]:
        id_cell, cell, _target, _tid = SCOPE[one["table"]]
        row = next((r for r in store.rows(one["table"])
                    if _text(r.get(id_cell)) == one["id"]), {})
        if row.get(cell) is not None:
            unmoved.append(f"{one['table']}:{one['id']}")
    out["applied"] = True
    out["written"] = [m for m in moved if m not in unmoved]
    out["unmoved"] = unmoved
    if unmoved:
        out["problems"].append(
            f"这些行的 `for_question_id` 写完回读还不是空：{unmoved}"
            f"（快照在 {out['snapshot']}，可用它还原）")
    if not unmoved:
        out["ledger"] = _append_ledger(workspace, {
            "at": S.now_iso(), "command": "repair --fix-dangling-question-ref",
            "snapshot": out["snapshot"],
            "after_sha256": {t: _sha256_file(workspace / "data" / f"{t}.json")
                             for t in touched},
            "blanked": [{"table": one["table"], "id": one["id"],
                         "cell": one["cell"], "from": one["from"]}
                        for one in out["planned"]],
        })
    return out


def repair_dangling_question_refs_lines(out: Mapping[str, Any]) -> list[str]:
    """`repair --fix-dangling-question-ref` 的人读读数（判定全在实现体里）。"""
    if not out.get("checked"):
        return ["[fix-dangling-question-ref] 没查成（一个字节都没写）："] + [
            f"  - {one}" for one in (out.get("problems") or [])] + [
            f"  - {out.get('why') or '（没有理由）'}"]
    head = ("[fix-dangling-question-ref] 已写盘" if out.get("applied")
            else "[fix-dangling-question-ref] 试运行（没有写盘）")
    lines = [f"{head}：扫 {'/'.join(out.get('tables') or []) or '（没有表）'} "
             f"{out.get('scanned', 0)} 行；research_questions "
             f"{out.get('question_ids', 0)} 行；悬空 {out.get('changes', 0)} 格"
             f"（一致 {out.get('consistent', 0)} / 判不了 "
             f"{len(out.get('unrepairable') or [])}）"]
    for one in out.get("planned") or []:
        lines.append(f"  - {one['table']}:{one['id']}  {one['cell']} "
                     f"{one['from']!r} → null（{one.get('why')}）")
    for one in out.get("unrepairable") or []:
        lines.append(f"  ! {one.get('table')}:{one.get('id')} 判不了：{one.get('why')}")
    for one in out.get("snapshot") or []:
        lines.append(f"  写入前快照：{one}")
    if out.get("ledger"):
        lines.append(f"  修复账：{out['ledger']}（已追加一行）")
    for one in out.get("problems") or []:
        lines.append(f"  ! {one}")
    return lines
