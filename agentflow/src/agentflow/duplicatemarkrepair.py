# -*- coding: utf-8 -*-
"""存量修复：把「同一引理被登记了两遍」的那一条标成 `superseded`（只动两格）。

## 现场（2026-12-12，`temp/myres3-math/REPORT.md` §5）

目标工作区 `my-research-4` 的 `stmt:000171`（源 183）与 `stmt:000172`（源 184）
是同一引理的两个副本：陈述相似度 0.921、证明相似度 0.471，两行都 `active`
`pre_theorem`、都在册；`stmt:000205` 只引 `000172`（作为前提 3 条），`000171`
作为前提 0 条。留着两行会让「同一件事」在概念图里有两个根。

## 最小做法：用现有白名单写口，不改代码

`secretary_statement_meta.amend_statement_meta` 的白名单是
`STATEMENT_META_PATCH_KEYS = ("status", "kind", "quote_reason")` —— 改 `status` 与
`quote_reason` 正好在名单里，所以这一族不需要动任何一格代码：

```
patch = {"status": "superseded", "quote_reason": <人写的那一句>}
```

它自带角色判据（只有 B 能经这一格改命题）、schema 校验、`store.tx` 事务与
`_statement_amend_history`（谁、何时、从什么改成什么）。本命令只做四件外围的事：
先算清单（dry-run）→ 快照 → 调它 → 写后回读 + 落账。

## 为什么不是 `duplicate_of` 指针

那要动 `schema.py`（加列）与 `secretary_statement.py`（白名单），两者都在
`.noai-paths` 的 auth-audit 类 ⇒ FC-27。本命令刻意不碰：`superseded` 已经把
000171 从「可用依据」里拿掉了，而「它跟哪一条重复」写在 `quote_reason` 里 ——
同一句话人读得到，机器也不必为它加一列。

## 三条纪律

- 000172 一个字节都不动（它的 `statement_text` / `proof_text` / 签链都不碰）；
- `statements` 行数不变（不删行）、`dependencies` 行数不变（这一族不改依赖）；
- 幂等：已经是 `superseded` 且 `quote_reason` 就是这一句 ⇒ `changes` 为 0。
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Mapping

from . import schema as S

#: 修复账（工作区自己的账，不是表）。
REPAIR_LEDGER_REL = "data/repair-mark-duplicate.jsonl"
#: 写入前快照的落点。
REPAIR_SNAPSHOT_DIR = "data/repairs/mark-duplicate"

#: 这一族只改这两格（`amend_statement_meta` 白名单的子集）。
PATCH_CELLS: tuple[str, ...] = ("status", "quote_reason")

#: 逐条三档处置。
PLANNED = "planned"
SKIPPED = "skipped"
UNREPAIRABLE = "unrepairable"


def _text(value: Any) -> str:
    return "" if value is None else str(value)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _snapshot(workspace: Path) -> tuple[str, str]:
    """写入前快照整份 `data/statements.json`；快照失败就抛。"""
    src = workspace / "data" / "statements.json"
    stamp = S.now_iso().replace(":", "").replace("+", "_")
    dest = workspace / REPAIR_SNAPSHOT_DIR / f"{stamp}-statements.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    payload = src.read_bytes()
    dest.write_bytes(payload)
    want = _sha256_bytes(payload)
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


def _used_by(store: Any, stmt_id: str) -> list[str]:
    """把这一条当来源的依赖行（`dependencies.source_stmt_id`）—— 只读。"""
    try:
        return sorted(_text(d.get("dep_id")) for d in store.rows("dependencies")
                      if _text(d.get("source_stmt_id")) == stmt_id)
    except Exception:  # noqa: BLE001 —— 读不到就是"判不了这一行被谁用"，不当成 0
        return []


def mark_duplicate(root: str | Path, store: Any, *, mark: str = "", keep: str = "",
                   reason: str = "", task_id: str = "repair",
                   apply: bool = False) -> dict[str, Any]:
    """`repair --mark-duplicate` 的实现体（缺省 dry-run，一个字节都不写）。

    读：`statements` 整表 + `dependencies`（只为读数：这一条被谁引）。
    写：`--apply` 时先快照 `data/statements.json`，经
    `Secretary.amend_statement_meta`（唯一白名单写口，role=B）改两格，写后回读
    （000171 是 `superseded`、000172 一行一字未动、两表行数不变），账追加一行。
    """
    workspace = Path(str(root or "")).expanduser().resolve()
    out: dict[str, Any] = {
        "checked": False, "applied": False, "root": str(workspace),
        "mark": _text(mark).strip(), "keep": _text(keep).strip(),
        "reason": _text(reason), "patch": {}, "status": "",
        "rows": 0, "dependencies": 0, "used_by_mark": [], "used_by_keep": [],
        "before": {}, "snapshot": "", "snapshot_sha256": "", "ledger": "",
        "written": [], "unmoved": [], "problems": [], "why": "",
    }
    mid, kid = out["mark"], out["keep"]
    if not mid or not kid:
        out["why"] = "`--mark` / `--keep` 都要给（哪一条标重复、留哪一条）⇒ 没查成"
        return out
    if mid == kid:
        out["why"] = f"`--mark` 与 `--keep` 是同一条（{mid}）⇒ 没有可标重复的另一条"
        return out
    if not out["reason"].strip():
        out["why"] = "没给 `--reason` ⇒ 没查成（`quote_reason` 是给人读的那一句，不许留白）"
        return out
    try:
        rows = [dict(r) for r in store.rows("statements")]
    except Exception as exc:  # noqa: BLE001 —— 读不出来要说出口
        out["why"] = f"`statements` 读不出来（{type(exc).__name__}: {exc}）⇒ 没查成"
        return out
    out["rows"] = len(rows)
    by_id = {_text(r.get("stmt_id")): r for r in rows}
    out["used_by_mark"] = _used_by(store, mid)
    out["used_by_keep"] = _used_by(store, kid)
    try:
        out["dependencies"] = len(store.rows("dependencies"))
    except Exception:  # noqa: BLE001 —— 只影响读数，不影响处置
        out["dependencies"] = -1
    row = by_id.get(mid)
    keep_row = by_id.get(kid)
    if row is None:
        out["why"] = f"`statements` 里没有要标的那一条（stmt:{mid}）⇒ 没查成"
        return out
    if keep_row is None:
        out["why"] = f"`statements` 里没有要留的那一条（stmt:{kid}）⇒ 没查成（不凭空指一条）"
        return out
    out["checked"] = True
    out["before"] = {name: row.get(name) for name in PATCH_CELLS}
    out["keep_before"] = {name: keep_row.get(name) for name in PATCH_CELLS}
    want = {"status": "superseded", "quote_reason": out["reason"]}
    out["patch"] = want
    if row.get("status") == want["status"] and row.get("quote_reason") == want["quote_reason"]:
        out["status"] = SKIPPED
        out["why"] = "已经是 `superseded` 且 `quote_reason` 就是这一句 ⇒ 不重复写（幂等）"
        return out
    if row.get("status") != "active":
        out["status"] = UNREPAIRABLE
        out["why"] = (f"stmt:{mid} 现在的 status={row.get('status')!r}（不是 active）"
                      " ⇒ 不往别的终态上叠一个 superseded")
        return out
    if keep_row.get("status") != "active":
        out["status"] = UNREPAIRABLE
        out["why"] = (f"要留的那一条 stmt:{kid} 现在 status={keep_row.get('status')!r}"
                      "（不是 active）⇒ 留的那条本身不能当依据，标重复没有意义")
        return out
    out["status"] = PLANNED
    if not apply:
        return out

    try:
        snapshot, before_sha = _snapshot(workspace)
    except (OSError, ValueError) as exc:
        out["problems"].append(f"快照没落成 ⇒ 这一趟不写盘（{exc}）")
        return out
    out["snapshot"], out["snapshot_sha256"] = snapshot, before_sha
    # 惰性：只有这一族要秘书的白名单写口。
    # 2026-12-12：构造点走 `for_role_wired` 而不是裸的 `Secretary(...)` —— 后者不传
    # `seam=`，这一名秘书的命题判断面就是一条死链（`test_secretary_adjudication_is_wired`
    # 的装配护栏第 5 条点名过这一处；真机 sylow5 的死链正是这个形态）。
    from .secretary import for_role_wired as _for_role_wired
    try:
        sec = _for_role_wired("B", root=workspace, store=store)
    except Exception as exc:  # noqa: BLE001 —— 装配不上要说出口
        out["problems"].append(f"秘书装配不上（{type(exc).__name__}: {exc}）⇒ 这一趟不写盘")
        return out
    got = sec.amend_statement_meta(mid, dict(want), role="B", task_id=str(task_id or ""))
    if got.get("refused"):
        out["problems"].append(
            f"白名单写口受控拒（{got.get('refused')}）：{got.get('reason') or ''}"
            " ⇒ 这一趟一个字节都没写")
        return out
    out["amended"] = bool(got.get("amended"))
    out["changes"] = list(got.get("changes") or [])
    after_rows = [dict(r) for r in store.rows("statements")]
    after = {_text(r.get("stmt_id")): r for r in after_rows}
    now = after.get(mid) or {}
    out["applied"] = True
    out["written"] = [mid] if (now.get("status") == want["status"]
                               and now.get("quote_reason") == want["quote_reason"]) else []
    out["unmoved"] = [] if mid in out["written"] else [mid]
    keep_now = after.get(kid) or {}
    if {name: keep_now.get(name) for name in PATCH_CELLS} != out["keep_before"]:
        out["problems"].append(
            f"要留的那一条 stmt:{kid} 的两格跟着变了 ⇒ 写出界了（快照在 {snapshot}）")
    if len(after_rows) != out["rows"]:
        out["problems"].append(
            f"`statements` 行数从 {out['rows']} 变成了 {len(after_rows)}（不删行是这一族的纪律）")
    if out["unmoved"]:
        out["problems"].append(
            f"写完回读还不是目标值：{out['unmoved']}（快照在 {snapshot}，可用它还原）")
    if not out["problems"]:
        out["ledger"] = _append_ledger(workspace, {
            "at": S.now_iso(), "command": "repair --mark-duplicate",
            "mark": mid, "keep": kid, "task_id": str(task_id or ""),
            "patch": want, "before": out["before"],
            "used_by_mark": out["used_by_mark"], "used_by_keep": out["used_by_keep"],
            "snapshot": snapshot, "snapshot_sha256": before_sha,
            "after_sha256": _sha256_file(workspace / "data" / "statements.json"),
            "rows": len(after_rows),
        })
    return out


def mark_duplicate_lines(out: Mapping[str, Any]) -> list[str]:
    """`repair --mark-duplicate` 的人读读数（判定全在 :func:`mark_duplicate`）。"""
    if not out.get("checked"):
        return ["[mark-duplicate] 没查成（一个字节都没写）："] + [
            f"  - {one}" for one in (out.get("problems") or [])] + [
            f"  - {out.get('why') or '（没有理由）'}"]
    head = ("[mark-duplicate] 已写盘" if out.get("applied")
            else "[mark-duplicate] 试运行（没有写盘）")
    lines = [f"{head}：mark=stmt:{out.get('mark')} keep=stmt:{out.get('keep')}；"
             f"statements {out.get('rows', 0)} 行 / dependencies "
             f"{out.get('dependencies', 0)} 行；处置={out.get('status') or '（没有）'}"]
    lines.append(f"  引用面：被 stmt:{out.get('mark')} 作来源的依赖 "
                 f"{len(out.get('used_by_mark') or [])} 条"
                 f"{out.get('used_by_mark') or ''}；"
                 f"stmt:{out.get('keep')} 的 "
                 f"{len(out.get('used_by_keep') or [])} 条")
    lines.append(f"  patch：status {out.get('before', {}).get('status')!r} → "
                 f"{out.get('patch', {}).get('status')!r}；"
                 f"quote_reason → {out.get('patch', {}).get('quote_reason')!r}")
    if out.get("why"):
        lines.append(f"  说明：{out['why']}")
    if out.get("snapshot"):
        lines.append(f"  写入前快照：{out['snapshot']}")
    if out.get("ledger"):
        lines.append(f"  修复账：{out['ledger']}（已追加一行）")
    for one in out.get("problems") or []:
        lines.append(f"  ! {one}")
    return lines
