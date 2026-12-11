# -*- coding: utf-8 -*-
"""`repair --fix-tier-not-applicable`：给存量概念行就地把「不适用」补进档位台账。

## 为什么需要这条命令

概念 / 定义行（`secretary_decl.NOT_APPLICABLE_KINDS`）没有证明正文，档位这一格对它们
不成立（台账行 `applicable: false`）。产品里这条「不适用」原先只有两条写入口与一条搬运：

- 登记那一刻（`Secretary.not_applicable_nontriviality`，由 `write_concept_row` 落行）；
- 判档前置（`TierJudgeMixin.judge_statement` 在取材料之前早退到同一支）；
- 继承搬运（`inherit_land._tier_rows_for_inherit` 把源盘的「不适用」跟着命题搬）。

三条都只覆盖「新写进来的」与「继承来的」。改前就已经在盘上的概念行没有任何产品入口
补这一格：读侧 `nontriviality_of` 只能把「台账里没有这一行」读成 `unknown`（未判），
而它与 `not_applicable`（不适用）是两件事 —— 前者要人再判一次，后者再判也不会有
别的结论。存量规模用 `temp/tierna/probe.py`（只读探针）复算。

## 修法（只补缺行，不碰已有值）

以「读侧」为准：一条概念 / 定义行在 `nontriviality_of` 里读不成 `not_applicable`，
就按它台账里那几格分三种处置：

| 台账里这一条 | 处置 |
|---|---|
| 一行都没有 | 追加一行 `applicable: false` |
| 有行、但一条都不带 `applicable` 这一格（改前的老行） | 原地补上这一格（只加键，别的字节一位不动） |
| 有行且至少一行带 `applicable` | 不碰（已有的值不许被动） |

追加的那一行不在本模块另拼形状：行由唯一写口
`secretary_tier_ledger.append_nontriviality` 产（先落在临时台账里），本模块只把那些行
原样搬进真台账。零模型调用：这一档的结论是结构事实（有没有证明正文），不需要问谁。

## 读写

- 缺省 dry-run 只读 `statements` / `dependencies` 与档位台账，一个字节都不写（连快照
  与账都不留）；逐条列出会补哪几条。
- `--apply` 先快照台账原字节（`data/repairs/tier-not-applicable/<时间>/`），再把
  「原字节（老行只补那一个键）+ 这一批行」写进临时文件、`fsync`、`os.replace` 成台账
  —— 一笔事务，要么全落、要么台账一个字节不动。写后逐条回读（含读侧复核：每条都要
  读成 `not_applicable`），并往 `data/repair-tier-not-applicable.jsonl` 追加一行账。
- 幂等：补完再跑一次，候选为 0、`state=nothing_to_do`、零写盘。
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any, Mapping, Sequence

from . import schema as S
from .secretary_decl import NOT_APPLICABLE_KINDS
from .secretary_ledger import nontriviality_path
from .secretary_tier_judge import NONTRIVIALITY_NOT_APPLICABLE_BASIS
from .secretary_tier_ledger import (
    _judged_body_sha,
    append_nontriviality,
    deps_sha256,
    nontriviality_of,
)
from .statementbody import body_of

#: 修复账（工作区自己的账）：每跑一次 apply 追加一行 JSON。
REPAIR_LEDGER_REL = "data/repair-tier-not-applicable.jsonl"
#: 写入前快照的落点：`<root>/data/repairs/tier-not-applicable/<时间>/out/secretary/…`。
REPAIR_SNAPSHOT_DIR = "data/repairs/tier-not-applicable"

#: 补写行的 `role` 格：这一档不是哪一名秘书判的，是修复口按结构事实补的。
REPAIR_ROLE = "repair"
#: 身份格空串时那一格的理由（台账 docstring：空 = 没读出码，理由在 `instance_why`）。
REPAIR_INSTANCE_WHY = ("存量补写（repair --fix-tier-not-applicable）：不装配名册，"
                       "不拿角色名兜底")

#: 候选的两种来路（读数里分开点名，不折成一句「缺」）。
WHY_NO_ROW = "台账里这一条一行都没有 ⇒ 追加一行 `applicable: false`"
WHY_NO_KEY = "台账里有行，但没有 `applicable` 这一格（改前的老行）⇒ 原地补上这一格"

#: 两种动作（读数与写盘都按它分派）。
APPEND = "append"
FILL = "fill"


def _read_ledger(path: Path) -> tuple[list[dict[str, Any]], int, str]:
    """读档位台账：`(行, 坏行数, 读不成原因)`。

    坏行跳过但计数，不折成「没有行」—— 一条读不懂的老行可能正是某一号命题的唯一一行；
    把它读成「没有」会让补写重复落一行。
    """
    if not path.is_file():
        return [], 0, ""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return [], 0, f"`{path}` 读不出来（{type(exc).__name__}: {exc}）"
    rows: list[dict[str, Any]] = []
    bad = 0
    for line in text.splitlines():
        got = line.strip()
        if not got:
            continue
        try:
            row = json.loads(got)
        except json.JSONDecodeError:
            bad += 1
            continue
        if not isinstance(row, dict):
            bad += 1
            continue
        rows.append(row)
    return rows, bad, ""


def _row_needs_key(row: Mapping[str, Any]) -> bool:
    """这一行要不要补 `applicable` 这一格：只碰没有这一格的行（已有值一律不动）。

    这是「只补缺行」的落点：判据的反真空那一条把它打桩成恒 True（= 覆盖已有行），
    看正控钉的「已有值不许被动」会不会当场红。
    """
    return "applicable" not in row


def _needs_backfill(rows: Sequence[Mapping[str, Any]]) -> bool:
    """这一条命题要不要补：没有行，或有行里有一条缺 `applicable` 这一格。

    有行且每一行都带 `applicable` ⇒ 不碰（已有的值不许被动）。判据的反真空那一条
    把 :func:`_row_needs_key` 打桩成恒 True，看「已有行会被再补一行」会不会被抓到。
    """
    return not rows or any(_row_needs_key(row) for row in rows)


def _index(rows: Sequence[Mapping[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """台账按号的索引（与 `nontriviality_of` 的第一级命中同一套：号非空才进）。"""
    by_id: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        one = dict(row)
        sid = str(one.get("stmt_id") or "").strip()
        if sid:
            by_id.setdefault(sid, []).append(one)
    return by_id


def _plan(statements: Sequence[Mapping[str, Any]],
          ledger_rows: Sequence[Mapping[str, Any]]
          ) -> tuple[list[dict[str, Any]], dict[str, int], list[str]]:
    """只读的候选清单：`(候选, 计数, 问题)`（判定全在这里，写盘不碰它）。"""
    by_id = _index(ledger_rows)
    counts = {"statements": len(statements), "not_applicable": 0,
              "already_recorded": 0, "missing_row": 0, "missing_key": 0}
    problems: list[str] = []
    candidates: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in statements:
        kind = str(row.get("kind") or "").strip().lower()
        if kind not in NOT_APPLICABLE_KINDS:
            continue
        counts["not_applicable"] += 1
        sid = str(row.get("stmt_id") or "").strip()
        if not sid:
            problems.append("有一条概念 / 定义行没有 `stmt_id` ⇒ 补不了（档位行按号关联）")
            continue
        if sid in seen:
            problems.append(f"stmt:{sid} 在 `statements` 里出现了不止一次 ⇒ 只按第一行处理")
            continue
        seen.add(sid)
        rows = by_id.get(sid) or []
        if not _needs_backfill(rows):
            counts["already_recorded"] += 1
            continue
        action = FILL if rows else APPEND
        counts["missing_key" if rows else "missing_row"] += 1
        candidates.append({"stmt_id": sid, "kind": kind, "action": action,
                           "body": body_of(row),
                           "derived_from": list(row.get("derived_from") or []),
                           "why": WHY_NO_KEY if rows else WHY_NO_ROW})
    return candidates, counts, problems


def _rows_from_the_one_write_point(candidates: Sequence[Mapping[str, Any]], *,
                                   dependency_rows: Sequence[Mapping[str, Any]]
                                   ) -> list[dict[str, Any]]:
    """在临时台账上调唯一写口，把成形的行原样读回来（只给 `append` 那几条造行）。

    为什么不在本模块拼行：行上二十来格的含义（`scope` / `judged_body_sha256` /
    `judged_deps_sha` / `instance_why` …）只有一个真身
    `secretary_tier_ledger.append_nontriviality`；在这里再抄一份，下次改台账形状就会
    有两份口径。临时台账用完即删，真台账一个字节不动。
    """
    want = [one for one in candidates if one.get("action") == APPEND]
    if not want:
        return []
    rows: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="agentflow-tier-na-") as tmp:
        base = Path(tmp)
        for one in want:
            append_nontriviality(
                base,
                statement_full=str(one.get("body") or ""),
                level=None,
                basis=NONTRIVIALITY_NOT_APPLICABLE_BASIS,
                role=REPAIR_ROLE,
                task_id="",
                stmt_id=str(one.get("stmt_id") or ""),
                applicable=False,
                path_group=0,
                scope="statement",
                judged_body_sha256=_judged_body_sha(str(one.get("body") or "")),
                judged_deps_sha=deps_sha256(
                    derived_from=one.get("derived_from") or (),
                    dependency_rows=dependency_rows,
                    stmt_id=str(one.get("stmt_id") or "")),
                instance_why=REPAIR_INSTANCE_WHY,
            )
        path = nontriviality_path(base)
        if path.is_file():
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    rows.append(json.loads(line))
    return rows


def _fill_line(text: str) -> str:
    """把一行老行补上 `"applicable": false`：只加这一格，别的字符一位不动。

    为什么不整行重新序列化：老行的键序与空白是它写下来时的样子，重排会让「老行没被动」
    这句话在盘上无法复算。这里只在对象末尾插入一个键（JSON 对象无序，位置不影响读；
    同名键都在时读侧取最后一个 —— 正常路径下 `_row_needs_key` 已经挡住已有值）。
    """
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end < start:
        raise ValueError(f"这一行不是 JSON 对象：{text[:80]!r}")
    inner = text[start + 1:end].strip()
    if not inner:
        return text[:start + 1] + '"applicable": false' + text[end:]
    return text[:end] + ', "applicable": false' + text[end:]


def _snapshot(workspace: Path, path: Path) -> dict[str, Any]:
    """写入前快照：台账原字节拷进 `data/repairs/tier-not-applicable/<时间>/`。

    返回 `{dir, file, present, sha256, snapshot}`。快照写完回读不一致 ⇒ 抛：宁可这一趟
    不写。
    """
    stamp = S.now_iso().replace(":", "").replace("+", "_")
    base = workspace / REPAIR_SNAPSHOT_DIR / stamp
    rel = (path.relative_to(workspace).as_posix()
           if path.is_relative_to(workspace) else str(path))
    out: dict[str, Any] = {"dir": base.relative_to(workspace).as_posix(),
                           "file": rel, "present": path.is_file(),
                           "sha256": "", "snapshot": ""}
    if not path.is_file():
        return out
    payload = path.read_bytes()
    dest = base / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(payload)
    got = hashlib.sha256(dest.read_bytes()).hexdigest()
    if got != hashlib.sha256(payload).hexdigest():
        raise OSError(f"快照写完回读不一致：`{dest}`（这一趟不写盘）")
    out.update(sha256=got, snapshot=dest.relative_to(workspace).as_posix())
    return out


def _write_in_one_transaction(path: Path, *, candidates: Sequence[Mapping[str, Any]],
                              rows: Sequence[Mapping[str, Any]]) -> int:
    """整份台账 = 原字节（老行只补那一个键）+ 这一批行：临时文件 → `fsync` → 原子替换。

    只有 `fill` 命中的老行会被补上 `applicable` 那一格；别的行原样搬（一个字节不重写），
    所以「已有的值没被动」在盘上可复算；任何一步抛错 ⇒ 台账还是原来那一份（没有半批）。
    最后一行没有换行时受控拒绝：直接追加会把两行粘成一行，那不是补写，是毁台账。
    """
    fill_ids = {str(one.get("stmt_id") or "")
                for one in candidates if one.get("action") == FILL}
    original = path.read_text(encoding="utf-8") if path.is_file() else ""
    if original and not original.endswith("\n"):
        raise OSError(f"`{path}` 最后一行没有换行 ⇒ 追加会把两行粘成一行；"
                      "先修它，本趟一个字节都不写")
    out_lines: list[str] = []
    for line in original.splitlines():
        want = line
        if fill_ids:
            got = line.strip()
            if got:
                try:
                    row = json.loads(got)
                except json.JSONDecodeError:
                    row = None
                if (isinstance(row, dict)
                        and _row_needs_key(row)
                        and str(row.get("stmt_id") or "").strip() in fill_ids):
                    want = _fill_line(line)
        out_lines.append(want)
    for row in rows:
        out_lines.append(json.dumps(dict(row), ensure_ascii=False, sort_keys=True,
                                    default=str))
    payload = ("\n".join(out_lines) + "\n").encode("utf-8") if out_lines else b""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    with open(tmp, "wb") as handle:
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, path)
    return len(rows)


def _append_repair_ledger(workspace: Path, entry: Mapping[str, Any]) -> str:
    """把这一趟的修复账追加一行（JSONL；换行固定 `\\n`）。"""
    path = workspace / REPAIR_LEDGER_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(dict(entry), ensure_ascii=False, sort_keys=True,
                                default=str) + "\n")
    return REPAIR_LEDGER_REL


def _read_back(workspace: Path, *, candidates: Sequence[Mapping[str, Any]],
               before: int, appended: int) -> tuple[list[dict[str, Any]], list[str]]:
    """写后逐条回读：每条候选都要被读侧读成 `not_applicable`，且总行数正好多这一批。"""
    path = nontriviality_path(workspace)
    rows, _bad, why = _read_ledger(path)
    if why:
        return [], [why]
    by_id = _index(rows)
    problems: list[str] = []
    verified: list[dict[str, Any]] = []
    for one in candidates:
        sid = str(one.get("stmt_id") or "")
        hit = [r for r in (by_id.get(sid) or []) if r.get("applicable") is False]
        if not hit:
            problems.append(f"写后回读：stmt:{sid} 台账里没有 `applicable: false` 的行")
            continue
        tier = nontriviality_of(workspace, str(one.get("body") or ""), stmt_id=sid)
        if str(tier.get("tri") or "") != "not_applicable":
            problems.append(
                f"写后回读：stmt:{sid} 读侧仍是 `{tier.get('tri')}`（这一格没补成）")
            continue
        verified.append({"stmt_id": sid, "rows": len(by_id.get(sid) or [])})
    if len(rows) != before + appended:
        problems.append(f"写后回读：台账 {len(rows)} 行，期望 {before} + {appended}")
    return verified, problems


def repair_tier_not_applicable(root: Any, store: Any, *, apply: bool = False
                               ) -> dict[str, Any]:
    """`repair --fix-tier-not-applicable` 的实现体（缺省 dry-run，零模型调用）。

    ## 读数（`--json` 原样给这个 dict）

    - `checked`：`statements` 与档位台账都读成了吗（读不出来 ⇒ 不当成「没有可补的」）；
    - `state`：`unknown` / `unreadable` / `nothing_to_do` / `dry_run` / `applied` /
      `failed`；
    - `counts`：扫了几条命题、其中几条是概念 / 定义行、几条已经有 `applicable`
      （`already_recorded`）、两种缺口各几条（`missing_row` / `missing_key`）；
    - `candidates` / `would_write` / `written`：要补几条 / 会补几条 / 已补几条；
    - `appended` / `filled`：写后新增的行数 / 被补上 `applicable` 那一格的老行数；
    - `items`：逐条候选（`stmt_id` / `kind` / `action` / `why` / 写后 `state`）；
    - `tier_ledger_rows` / `bad_lines`：档位台账读成了几行、其中几行读不懂
      （键名不叫 `ledger_rows`：那个旧名在四个面上指过三件不同的事，见
      `tests/test_ledger_rows_names_are_unambiguous.py`）；
    - `snapshot` / `ledger`：写入前快照的落点与修复账的落点（dry-run 都为空）；
    - `problems` / `why`：读不出来的行与这一趟的总理由；
    - `model_calls`：恒 0（这一档不问模型；写进读数是为了让「零调用」可被读出来）。
    """
    out: dict[str, Any] = {
        "checked": False, "state": "unknown", "apply": bool(apply),
        "root": str(root or ""), "model_calls": 0,
        "tier_ledger_rows": 0, "bad_lines": 0,
        "counts": {"statements": 0, "not_applicable": 0, "already_recorded": 0,
                   "missing_row": 0, "missing_key": 0},
        "candidates": 0, "would_write": 0, "written": 0,
        "appended": 0, "filled": 0,
        "items": [], "snapshot": {}, "ledger": "", "problems": [], "why": "",
    }
    if not str(root or "").strip():
        out["why"] = "没给工作区根 ⇒ 这一问没查成（不是「没有可补的」）"
        return out
    workspace = Path(str(root)).expanduser().resolve()
    out["root"] = str(workspace)
    if not workspace.is_dir():
        out["why"] = f"`{workspace}` 不是目录 ⇒ 没查成"
        return out
    if store is None:
        out["why"] = "这一条命令要读 `statements` / `dependencies`，但没有 store ⇒ 没查成"
        return out
    try:
        statements = list(store.rows("statements") or [])
        dependency_rows = list(store.rows("dependencies") or [])
    except Exception as exc:  # noqa: BLE001 —— 读不出来 = 没查成，不许当成「没有可补的」
        out["why"] = (f"`statements` / `dependencies` 读不出来（{type(exc).__name__}: "
                      f"{exc}）⇒ 没查成")
        return out
    path = nontriviality_path(workspace)
    ledger_rows, bad, ledger_why = _read_ledger(path)
    out["tier_ledger_rows"] = len(ledger_rows)
    out["bad_lines"] = bad
    if ledger_why:
        out["state"] = "unreadable"
        out["why"] = f"档位台账读不出来（{ledger_why}）⇒ 没查成，一个字节都没写"
        return out
    out["checked"] = True
    candidates, counts, plan_problems = _plan(statements, ledger_rows)
    out["counts"] = counts
    out["problems"] = list(plan_problems)
    out["candidates"] = len(candidates)
    out["would_write"] = len(candidates)
    out["items"] = [{"stmt_id": one["stmt_id"], "kind": one["kind"],
                     "action": one["action"], "why": one["why"]}
                    for one in candidates]
    if bad:
        # 坏行可能正是某一号的唯一一行：读不懂它就判不了「有没有」，不许硬补。
        out["checked"] = False
        out["state"] = "unreadable"
        out["why"] = (f"档位台账有 {bad} 行读不懂（可能正是某一号命题的唯一一行）"
                      "⇒ 不补、也不报「没有可补的」")
        return out
    if not candidates:
        out["state"] = "nothing_to_do"
        out["why"] = ("概念 / 定义行都已经带 `applicable` 的档位行 ⇒ 没有可补的"
                      "（这一档再跑一次也是 0 改动）")
        return out
    if not apply:
        out["state"] = "dry_run"
        out["why"] = (f"{len(candidates)} 条待补（追加 {counts['missing_row']} 行 / "
                      f"补格 {counts['missing_key']} 行）：`--apply` 才写盘"
                      "（dry-run 一个字节都不写，零模型调用）")
        return out
    rows = _rows_from_the_one_write_point(candidates, dependency_rows=dependency_rows)
    if len(rows) != counts["missing_row"]:
        out["checked"] = False
        out["state"] = "failed"
        out["why"] = (f"造行对不上：{counts['missing_row']} 条该追加的候选只造出 "
                      f"{len(rows)} 行 ⇒ 一个字节都不写")
        return out
    try:
        out["snapshot"] = _snapshot(workspace, path)
    except OSError as exc:
        out["checked"] = False
        out["state"] = "failed"
        out["why"] = f"快照没写成（{type(exc).__name__}: {exc}）⇒ 一个字节都不写"
        return out
    try:
        out["appended"] = _write_in_one_transaction(path, candidates=candidates, rows=rows)
    except (OSError, ValueError) as exc:
        out["state"] = "failed"
        out["why"] = f"台账没写成（{type(exc).__name__}: {exc}）⇒ 台账保持原样"
        return out
    out["filled"] = counts["missing_key"]
    out["written"] = len(candidates)
    verified, verify_problems = _read_back(workspace, candidates=candidates,
                                           before=len(ledger_rows),
                                           appended=out["appended"])
    for one in out["items"]:
        one["state"] = ("written" if any(v["stmt_id"] == one["stmt_id"]
                                        for v in verified) else "unverified")
    out["problems"].extend(verify_problems)
    out["ledger"] = _append_repair_ledger(workspace, {
        "at": S.now_iso(), "command": "repair --fix-tier-not-applicable",
        "root": str(workspace), "candidates": len(candidates),
        "appended_rows": out["appended"], "filled_rows": out["filled"],
        "snapshot": out["snapshot"],
        "items": [{"stmt_id": one["stmt_id"], "kind": one["kind"],
                   "action": one["action"]} for one in candidates],
        "problems": verify_problems,
    })
    failed = bool(verify_problems)
    out["state"] = "failed" if failed else "applied"
    out["why"] = (f"补了 {len(candidates)} 条（追加 {out['appended']} 行 / 补格 "
                  f"{out['filled']} 行）"
                  if not failed else
                  f"补了 {len(candidates)} 条，但写后回读有问题（见 problems）")
    return out


def repair_tier_not_applicable_lines(out: Mapping[str, Any]) -> list[str]:
    """`repair --fix-tier-not-applicable` 的人读读数（判定全在实现体，这里只排版）。

    抬头按三态给：`nothing_to_do` 即使带 `--apply` 也是零写盘，不许印成「已写盘」。
    """
    if not out.get("checked"):
        return ["[fix-tier-not-applicable] 没查成（一个字节都没写）："] + [
            f"  - {one}" for one in (out.get("problems") or [])] + [
            f"  - {out.get('why') or '（没有理由）'}"]
    counts = dict(out.get("counts") or {})
    row = "概念 / 定义行 {na} 条（台账 {rows} 行，其中 {have} 条已有 `applicable`）".format(
        na=counts.get("not_applicable", 0), rows=out.get("tier_ledger_rows", 0),
        have=counts.get("already_recorded", 0))
    if out.get("state") == "nothing_to_do":
        head = "[fix-tier-not-applicable] 查成了：没有可补的（一个字节都没写）"
    elif out.get("state") == "failed":
        head = "[fix-tier-not-applicable] 写后回读有问题（台账已按原字节 + 这一批写成）"
    else:
        head = ("[fix-tier-not-applicable] 已写盘" if out.get("apply")
                else "[fix-tier-not-applicable] 试运行（没有写盘）")
    lines = [f"{head}：{row}；缺行 {counts.get('missing_row', 0)} / "
             f"缺 `applicable` 格 {counts.get('missing_key', 0)}；"
             f"会补 {out.get('would_write', 0)} 条 / 已补 {out.get('written', 0)} 条"
             f"（追加 {out.get('appended', 0)} 行 / 补格 {out.get('filled', 0)} 行；"
             f"{out.get('state')}，模型调用 {out.get('model_calls', 0)} 次）"]
    for one in out.get("items") or []:
        tail = (f"（{one.get('why')}）" if one.get("why") else "")
        done = f" {one.get('state')}" if one.get("state") else ""
        lines.append(f"  - stmt:{one.get('stmt_id')} kind={one.get('kind')} "
                     f"{one.get('action')}{done}{tail}")
    snap = dict(out.get("snapshot") or {})
    if snap.get("dir"):
        lines.append(f"  写入前快照：{snap.get('dir')}"
                     f"（{snap.get('snapshot') or '台账本来就不在盘上'}，sha256 "
                     f"{snap.get('sha256') or '—'}）")
    if out.get("ledger"):
        lines.append(f"  修复账：{out.get('ledger')}（已追加一行）")
    if out.get("why"):
        lines.append(f"  理由：{out.get('why')}")
    for one in (out.get("problems") or []):
        lines.append(f"  ! {one}")
    return lines
