# -*- coding: utf-8 -*-
"""存量修复：把 `experiments` 行上被写成台账号的身份格改回实例级绝对编码。

## 现场（2026-12-12，`temp/void-ownership/REPORT.md`）

`experiments.owner_instance_code` 是行级归属的判据键（`rowscope.OWNER_CODE`：
`write_refusal` / `same_writer` / `visible` 三处都只比它）。盘上有两类行把这一格
写成了「某个台账号」：

  - 写入时就把台账号抄进身份格。名册项第一次 summon 时出生号恰好等于本趟
    台账号，于是首趟的行上两种写法长得一模一样；分得出来的只有同一实例的
    第二趟（出生号仍是首趟那个台账号，而这一行的 `owner_task` 是新号）。
  - 继承进来的行：`owner_instance_code` 是源工作区的任务号，目标工作区里
    可能恰好也有同号的任务，也可能没有 —— 这一格指的不是本工作区的任何名册项。

本命令只修「台账推得出出生号」的那些行，其余如实记 `unrepairable`（判不了），
一个字节都不动。判据在 `_plan`（纯计算）与 `repair_owner_codes`（写盘）里，
落点是 `bash agentflow repair --fix-experiment-owner-codes [--apply]`。

## 三档处置（不折平）

| 档 | 条件 | 动作 |
|---|---|---|
| `repaired` | 身份格是本工作区的台账号，且 `identity.absolute_identity(owner_task)` 推得出出生号、与它不同 | 改成出生号 |
| `correct` | 推得出的出生号与现值相同 | 不动（已经是出生号；台账号恰好同值的那一类也在这里） |
| `unrepairable` | 推不出（没有 `owner_task` / 名册里没有这一趟 / 码不是本工作区的台账号） | 不动，写明为什么 |
| `no_code` | 身份格本来是空 | 不在本命令的处置面（空不是「明显是台账号」） |

`--apply` 的三条纪律与 `repair --fix-void-sha` 同一套：写入前快照整份
`data/experiments.json`、一个事务改完、写后逐行回读、账追加一行；
再跑一次 `changes` 必须为 0（幂等）。
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Mapping

from .. import identity as _IDENT
from .. import rowscope as _RS
from .. import schema as S
from ._support import Path

#: 修复账（工作区自己的账，不是表）：每跑一次 `--apply` 追加一行 JSON。
REPAIR_LEDGER_REL = "data/repair-experiment-owner-codes.jsonl"
#: 写入前快照的落点：`<root>/data/repairs/experiment-owner-codes/<ts>-experiments.json`。
REPAIR_SNAPSHOT_DIR = "data/repairs/experiment-owner-codes"

#: 逐行四档（读数里的 `status`；不折平）。
PLAN_REPAIRED = "repaired"
PLAN_CORRECT = "correct"
PLAN_UNREPAIRABLE = "unrepairable"
PLAN_NO_CODE = "no_code"


def _task_ids(store: Any) -> set[str]:
    """本工作区台账里的台账号集合（判「这一格像不像台账号」的唯一依据）。"""
    try:
        return {str(r.get("task_id") or "") for r in store.rows("tasks")}
    except Exception:  # noqa: BLE001 —— 台账读不出来是"判不了"，由调用方按三态处置
        return set()


def _role_of(row: Mapping[str, Any]) -> tuple[str, str]:
    """这一行是哪个角色的产出：`(role, 判不出来的原因)`。

    `created_by` 认不出 E / L 就是判不了 —— 名册项按「父 + 名字」定，而哪一族
    产出这一行只有 `created_by` 说得清（`rowscope.producers_of_row`）。
    """
    roles = sorted(_RS.producers_of_row(dict(row or {})))
    if len(roles) == 1:
        return roles[0], ""
    if not roles:
        return "", ("`created_by` 认不出是 E 还是 L 的产出 ⇒ 不知道去问哪一族的名册")
    return "", f"`created_by` 同时像 {' / '.join(roles)} 两族 ⇒ 不猜"


def _birth_code(store: Any, row: Mapping[str, Any],
                task_ids: set[str]) -> tuple[str, str]:
    """由台账推这一行的出生号：`(出生号, 判不出来的原因)`。

    先要求 `owner_task` 真的在本工作区的 `tasks` 台账里：`identity` 对「没有父台账号」
    的台账号给的是「顶层发起 ⇒ 出生号 = 本趟台账号」，而一个台账里不存在的号
    也走这一支（读不到祖先 ⇒ 没有父）。不先挡住它，继承行的死号会被"推出来"
    并当成已正确 / 已修好。
    """
    task = str(row.get("owner_task") or "").strip()
    if not task:
        return "", "这一行没有 `owner_task`（不知道它是哪一趟写的）⇒ 推不出出生号"
    if task not in task_ids:
        return "", (f"`owner_task`={task!r} 不在本工作区的 `tasks` 台账里"
                    "（继承行 / 死号）⇒ 推不出它对应哪个名册项")
    role, why = _role_of(row)
    if not role:
        return "", why
    got = _IDENT.absolute_identity(store, role, task_id=task)
    code = str(got.get("code") or "").strip()
    if code:
        if not _IDENT.looks_like_instance_code(code):
            return "", (f"台账推出来的出生号 {code!r} 不像实例级绝对编码 ⇒ 不拿它改行")
        return code, ""
    return "", (str(got.get("why") or "")
                or f"名册里推不出 {task} 属哪个名册项 ⇒ 出生号判不了")


def _plan(store: Any, rows: list[dict], task_ids: set[str]) -> list[dict[str, Any]]:
    """逐行算"改不改、改成什么"（纯计算，不写盘）。"""
    plan: list[dict[str, Any]] = []
    for row in rows:
        eid = str(row.get("experiment_id") or "")
        stored = str(row.get("owner_instance_code") or "").strip()
        task = str(row.get("owner_task") or "").strip()
        if not stored:
            plan.append({"id": eid, "status": PLAN_NO_CODE, "owner_task": task,
                         "from": "", "to": "", "why": (
                             "这一行没有 `owner_instance_code`（空不是「明显是台账号」）"
                             "⇒ 不在本命令的处置面")})
            continue
        born, why = _birth_code(store, row, task_ids)
        if not born:
            plan.append({"id": eid, "status": PLAN_UNREPAIRABLE, "owner_task": task,
                         "from": stored, "to": "", "why": why})
            continue
        if born == stored:
            plan.append({"id": eid, "status": PLAN_CORRECT, "owner_task": task,
                         "from": stored, "to": born, "why": ""})
            continue
        if stored not in task_ids:
            plan.append({"id": eid, "status": PLAN_UNREPAIRABLE, "owner_task": task,
                         "from": stored, "to": "", "why": (
                             f"现值 {stored!r} 不是本工作区的台账号 ⇒ 推不出它原本指哪个"
                             f"名册项（继承行的任务号属于源工作区）；台账能推的出生号是"
                             f" {born!r}，但两者对不上就不动")})
            continue
        plan.append({"id": eid, "status": PLAN_REPAIRED, "owner_task": task,
                     "from": stored, "to": born, "why": ""})
    return plan


def _rows_with(rows: list[dict], changes: Mapping[str, dict]) -> list[dict]:
    """把计划里的改动套到一份行副本上（整表校验用；不写盘）。"""
    out: list[dict] = []
    for row in rows:
        eid = str(row.get("experiment_id") or "")
        one = changes.get(eid)
        if one is None:
            out.append(dict(row))
            continue
        row2 = dict(row)
        row2[_RS.OWNER_CODE] = one["to"]
        out.append(row2)
    return out


def _sha256_file(path: Path) -> str:
    """文件内容的 sha256（与快照回读同一把尺）。"""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _snapshot(root: Path) -> tuple[str, str]:
    """写入前快照回读一致的路径与 sha；快照失败就抛（宁可这一趟不写）。"""
    src = root / "data" / "experiments.json"
    stamp = S.now_iso().replace(":", "").replace("+", "_")
    dest = root / REPAIR_SNAPSHOT_DIR / f"{stamp}-experiments.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    payload = src.read_bytes()
    dest.write_bytes(payload)
    want = hashlib.sha256(payload).hexdigest()
    if _sha256_file(dest) != want:
        raise ValueError(f"快照写完回读不一致：{dest}（这一趟不写盘）")
    return dest.relative_to(root).as_posix(), want


def _append_ledger(root: Path, entry: Mapping[str, Any]) -> str:
    """把这一趟的修复账追加一行（JSONL；换行固定 `\\n`）。"""
    path = root / REPAIR_LEDGER_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(dict(entry), ensure_ascii=False, sort_keys=True,
                           default=str) + "\n")
    return REPAIR_LEDGER_REL


def _bucket(plan: list[dict], status: str) -> list[dict]:
    return [one for one in plan if one["status"] == status]


def repair_owner_codes(root: str | Path, store: Any, *,
                       apply: bool = False) -> dict[str, Any]:
    """把写成台账号的身份格改回出生号（缺省 dry-run，一个字节都不写）。

    读：`experiments` 整表 + `tasks` 台账 + `out/roster/`（只读）。
    写：`--apply` 时一个事务改完所有能修的行；写入前快照整份 `data/experiments.json`，
    写后逐行回读盘确认，账追加到 :data:`REPAIR_LEDGER_REL`。
    判据：只改 `_plan` 判 `repaired` 的行；出生号由 `identity.absolute_identity`
    从台账现推；推不出来记 `unrepairable` 不动。幂等：再跑一次 `changes` 为 0。
    """
    workspace = Path(root).expanduser().resolve()
    try:
        rows = [dict(r) for r in store.rows("experiments")]
    except Exception as exc:  # noqa: BLE001 —— 没有表就把这事说出口，不折成"没有可修的"
        return {"checked": False, "applied": False, "changes": 0,
                "problems": [f"`experiments` 读不出来（{type(exc).__name__}: {exc}）"],
                "repaired": [], "correct": [], "unrepairable": [], "no_code": []}
    task_ids = _task_ids(store)
    plan = _plan(store, rows, task_ids)
    changes = {one["id"]: one for one in _bucket(plan, PLAN_REPAIRED)}
    would = _rows_with(rows, changes)
    try:
        S.validate_table("experiments",
                         {"schema_version": S.SCHEMA_VERSION, "rows": would})
    except ValueError as exc:
        return {"checked": False, "applied": False, "changes": 0,
                "problems": [f"修完仍有行过不了整表校验 ⇒ 这一趟一个字节都没写：{exc}"],
                "repaired": [], "correct": _bucket(plan, PLAN_CORRECT),
                "unrepairable": _bucket(plan, PLAN_UNREPAIRABLE),
                "no_code": _bucket(plan, PLAN_NO_CODE), "plan": plan}
    out: dict[str, Any] = {
        "checked": True, "applied": False, "root": str(workspace),
        "scanned": len(rows), "coded": len(rows) - len(_bucket(plan, PLAN_NO_CODE)),
        "changes": len(changes),
        "repaired": _bucket(plan, PLAN_REPAIRED),
        "correct": _bucket(plan, PLAN_CORRECT),
        "unrepairable": _bucket(plan, PLAN_UNREPAIRABLE),
        "no_code": _bucket(plan, PLAN_NO_CODE),
        "snapshot": "", "ledger": "", "written": [], "problems": [],
    }
    if not (apply and changes):
        return out
    try:
        snapshot, before_sha = _snapshot(workspace)
    except (OSError, ValueError) as exc:
        return {**out, "problems": [f"快照没落成 ⇒ 这一趟不写盘（{exc}）"]}
    moved: list[str] = []
    try:
        with store.tx("experiments", actor="agent-M",
                      note="repair.fix-experiment-owner-codes") as tx:
            live = {str(r.get("experiment_id") or ""): dict(r)
                    for r in tx.rows("experiments")}
            for eid, one in changes.items():
                row = live.get(eid)
                if not row:
                    raise ValueError(f"事务里找不到 exp:{eid}（这一趟不写盘）")
                if str(row.get(_RS.OWNER_CODE) or "").strip() != one["from"]:
                    raise ValueError(
                        f"exp:{eid} 的身份格在这期间被改成了 "
                        f"{row.get(_RS.OWNER_CODE)!r}（计划里是 {one['from']!r}）"
                        "⇒ 这一趟不写盘")
                row[_RS.OWNER_CODE] = one["to"]
                tx.upsert("experiments", row,
                          note=f"repair.fix-experiment-owner-codes:{eid}")
                moved.append(eid)
    except (ValueError, OSError) as exc:
        return {**out, "applied": False, "snapshot": snapshot,
                "problems": [f"写盘失败（{type(exc).__name__}: {exc}）；"
                             f"快照在 {snapshot}"]}
    after = {str(r.get("experiment_id") or ""): dict(r)
             for r in store.rows("experiments")}
    unmoved = [eid for eid, one in changes.items()
               if str(after.get(eid, {}).get(_RS.OWNER_CODE) or "").strip() != one["to"]]
    out["applied"] = True
    out["snapshot"] = snapshot
    out["written"] = [eid for eid in moved if eid not in unmoved]
    out["unmoved"] = unmoved
    if unmoved:
        out["problems"].append(
            f"这些行写完回读还不等于目标值：{unmoved}（快照在 {snapshot}）")
    if not unmoved:
        out["ledger"] = _append_ledger(workspace, {
            "at": S.now_iso(), "command": "repair --fix-experiment-owner-codes",
            "snapshot": snapshot, "snapshot_sha256": before_sha,
            "after_sha256": _sha256_file(workspace / "data" / "experiments.json"),
            "repaired": sorted(out["written"]),
            "unrepairable": [{"id": one["id"], "why": one["why"]}
                             for one in out["unrepairable"]],
        })
    return out


def repair_owner_code_lines(out: Mapping[str, Any]) -> list[str]:
    """`repair --fix-experiment-owner-codes` 的人读读数（判定全在 `repair_owner_codes`）。"""
    if not out.get("checked"):
        return ["[fix-experiment-owner-codes] 没查成（一个字节都没写）："] + [
            f"  - {one}" for one in (out.get("problems") or [])]
    head = ("[fix-experiment-owner-codes] 已写盘" if out.get("applied")
            else "[fix-experiment-owner-codes] 试运行（没有写盘）")
    lines = [f"{head}：扫 {out.get('scanned', 0)} 行（带身份格 "
             f"{out.get('coded', 0)}），待修 {out.get('changes', 0)} 行"
             f"（已正确 {len(out.get('correct') or [])} / 判不了 "
             f"{len(out.get('unrepairable') or [])} / 无身份格 "
             f"{len(out.get('no_code') or [])}）"]
    for one in (out.get("repaired") or [])[:40]:
        lines.append(f"  - exp:{one['id']}  owner_instance_code "
                     f"{one['from']!r} → {one['to']!r}（owner_task={one['owner_task']}）")
    for one in (out.get("unrepairable") or [])[:20]:
        lines.append(f"  ! exp:{one['id']} 判不了：{one['why']}")
    if out.get("snapshot"):
        lines.append(f"  写入前快照：{out['snapshot']}")
    if out.get("ledger"):
        lines.append(f"  修复账：{out['ledger']}（已追加一行）")
    for one in (out.get("problems") or []):
        lines.append(f"  ! {one}")
    return lines
