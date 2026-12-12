# -*- coding: utf-8 -*-
"""存量修复：把「模型自己判过、但撤销没落库」的实验行补落成 `voided`。

## 现场（2026-12-12，`temp/inherit4probe/REPORT.md` §4 ①）

`projects/my-research-3` 的会话流里有 17 次 `verify.void_experiment` 调用、8 个
实验号，0 次落库（11 次受控拒 `row_not_yours`、6 次缺 `why`）。归属判据已在
`91b3a7f5` 修好（调用方把自己的实例码交给 `write_refusal`），但那 8 行至今仍是
`active` —— 撤销是「这一行不再是证据」的唯一开关，而它一次都没被拨动。

本命令把这 8 条按会话里的原话补落：理由码与那一句「为什么」逐字取自源工作区的
`sessions/*.jsonl`（`payload.name == "verify.void_experiment"` 的调用），一个字都不编。

## 三个处置（不折平）

| 档 | 条件 | 动作 |
|---|---|---|
| `planned` | 会话里找得到这一行的原话；行仍 `active`；行上的 `owner_instance_code` 读得出；`voided_code_to` 有 64 位 sha | 五格 + `voided_by_task` 现算，一笔事务落库 |
| `skipped` | 行已经是 `voided` | 不写（幂等：不重复撤） |
| `unrepairable` | 找不到原话 / 理由码不在受控词表 / 行没有身份码 / 没有可填的 sha / 判定那一趟与行主对不上 | 不动，写明为什么（不猜） |

## 三条纪律

1. 调用者身份取行上的 `owner_instance_code`，不取「本次 repair 是谁」：`write_refusal`
   比的就是这一格，取别处又会吃 `row_not_yours`。行上没有身份码 ⇒ 判不了 ⇒ 不写
   （「判不了是谁的」不是「谁都能改」）。
2. 多一次判定只取最后一次：同一行可能被反复撤（同号多次调用）。会话里的调用按
   `(ts, 行号)` 取最后一条带 `why` 的；理由码取它自己写的那一档。只认「原话」——
   缺 `why` 的那几次是 `param_error`，不是判定。
3. 写入前快照、写后逐行回读、账追加一行（与 `repair --fix-void-sha` 同一套）。
   再跑一次 `changes` 必须为 0。
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Mapping

from . import inheritchain as _CHAIN
from . import rowscope as _RS
from . import schema as S

#: 修复账（工作区自己的账，不是表）：每跑一次 `--apply` 追加一行 JSON。
REPAIR_LEDGER_REL = "data/repair-void-experiments.jsonl"
#: 写入前快照的落点。
REPAIR_SNAPSHOT_DIR = "data/repairs/void-experiments"

#: 这一族要认的写口名（与 `tools/verify_tools.py` 的声明逐字一致）。
CALL_TOOL = "verify.void_experiment"

#: 逐行的三档处置。
PLANNED = "planned"
SKIPPED = "skipped"
UNREPAIRABLE = "unrepairable"


def _text(value: Any) -> str:
    return "" if value is None else str(value)


def _sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _sessions(workspace: Path) -> list[Path]:
    """源工作区的会话流（按文件名排序；只取 `.jsonl`）。"""
    folder = workspace / "sessions"
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.glob("*.jsonl") if p.is_file())


def read_calls(source: str | Path) -> tuple[list[dict[str, Any]], str]:
    """扫源会话流，回 `(调用清单, 读不到的原因)`。

    只认 `payload.name == "verify.void_experiment"` 的 `agent_step`；其余行（含正文里
    提到这个名字的）一律不算。每条带 `session`（相对源工作区的路径）与 `line`，
    这样「这一句原话是从哪一行取来的」可复算。
    """
    workspace = Path(source).expanduser().resolve()
    files = _sessions(workspace)
    if not files:
        return [], f"`{workspace / 'sessions'}` 下没有 `*.jsonl` ⇒ 会话流没读到"
    calls: list[dict[str, Any]] = []
    for path in files:
        rel = path.relative_to(workspace).as_posix()
        with open(path, "r", encoding="utf-8") as fh:
            for lineno, line in enumerate(fh, 1):
                if CALL_TOOL not in line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                payload = row.get("payload") or {}
                if _text(payload.get("name")) != CALL_TOOL:
                    continue
                args = payload.get("args") or {}
                result = row.get("result")
                if not isinstance(result, Mapping):
                    result = {}
                calls.append({
                    "session": rel,
                    "line": lineno,
                    "ts": _text(row.get("ts")),
                    "role": _text(row.get("role")),
                    "task_id": _text(row.get("task_id")),
                    "experiment_id": _text(args.get("experiment_id")).strip(),
                    "reason_code": _text(args.get("reason_code")).strip(),
                    "why": _text(args.get("why")),
                    "replaced_by_experiment_id": _text(
                        args.get("replaced_by_experiment_id")).strip(),
                    "ok": bool(result.get("ok")),
                    "error": _text(result.get("error")),
                })
    return calls, ""


def _pick_call(calls: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, str]:
    """这一行该认哪一次判定：`(那条调用, 判不了的原因)`。

    只认带 `why` 的（缺 `why` 的是 `param_error`，不是判定）；多次则取 `(ts, 行号)` 最大
    的那一条 —— 那是最后一次判定。一条都没有 ⇒ 返回空 + 原因，不拿理由码自己编一句。
    """
    judged = [c for c in calls if _text(c.get("why")).strip()]
    if not judged:
        if not calls:
            return None, "源会话里没有这一行的 verify.void_experiment 调用"
        return None, (f"源会话里有 {len(calls)} 次调用，但没有一次带 `why`"
                      "（缺必填参数的那几次不是判定）⇒ 没有原话可取，不编")
    judged.sort(key=lambda c: (_text(c.get("ts")), int(c.get("line") or 0)))
    return judged[-1], ""


def _code_to(workspace: Path, row: Mapping[str, Any], replacement: str,
             rows_by_id: Mapping[str, Mapping[str, Any]]) -> tuple[str, str]:
    """`voided_code_to` 该填的 64 位 sha 与它的出处：`(sha, 出处)`。

    取值口径与生产写口 `void_trail_for` 一致：`superseded` / `duplicate_registration`
    且点名了替代行 ⇒ 替代行的 `code_hash`；其余档 ⇒ 本行的 `code_hash`。
    行上的 `code_hash` 不是 64 位整串时，退回盘上脚本现算的 sha（同一把尺）。
    """
    target = row
    source = "本行"
    if replacement:
        other = rows_by_id.get(replacement)
        if other is not None:
            target = other
            source = f"替代行 exp:{replacement}"
    stored = _text(target.get("code_hash")).strip().lower()
    if S.is_full_sha256(stored):
        return stored, f"{source}的 code_hash"
    rel = _text(target.get("code_path")).strip()
    if rel:
        path = workspace / rel
        if path.is_file():
            return _sha256_file(path), f"{source}的脚本 {rel}（盘上现算）"
    return "", f"{source}上没有可填的 64 位 sha"


def _actor(row: Mapping[str, Any], role: str) -> str:
    """撤销者展示名：行上 `created_by`（同一支笔）优先，否则按角色。"""
    created = _text(row.get("created_by")).strip()
    if created:
        return created
    return f"agent-{role}" if role else ""


def _role_of(row: Mapping[str, Any]) -> str:
    """这一行是哪个角色的产出（认不出就是空串 ⇒ 调用方按判不了处置）。"""
    roles = sorted(_RS.producers_of_row(dict(row or {})))
    return roles[0] if len(roles) == 1 else ""


def plan_void(workspace: Path, row: Mapping[str, Any], calls: list[dict[str, Any]],
             rows_by_id: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """算这一行改不改、改成什么（纯计算，不写盘）。"""
    eid = _text(row.get("experiment_id"))
    base = {"id": eid, "from_status": _text(row.get("status")),
            "voided_by_task": _text(row.get("owner_task")),
            "owner_instance_code": _text(row.get("owner_instance_code")),
            "calls": len(calls),
            "codes": sorted({_text(c.get("reason_code")) for c in calls
                             if _text(c.get("reason_code"))})}
    if S.experiment_is_voided(row):
        return {**base, "status": SKIPPED, "reason_code": "", "why_chars": 0,
                "why": "这一行已经是 status=voided ⇒ 不重复撤（幂等）"}
    picked, problem = _pick_call(calls)
    if picked is None:
        return {**base, "status": UNREPAIRABLE, "reason_code": "", "why_chars": 0,
                "why": problem}
    code = _text(picked.get("reason_code")).strip()
    human = _text(picked.get("why")).strip()
    where = {"session": picked.get("session"), "line": picked.get("line"),
             "ts": picked.get("ts"), "task_id": picked.get("task_id"),
             "role": picked.get("role"), "ok": picked.get("ok"),
             "replaced_by": picked.get("replaced_by_experiment_id") or ""}
    base = {**base, "reason_code": code, "why_chars": len(human),
            "source": where, "why_text": human}
    if code not in S.VOID_REASON_CODES:
        return {**base, "status": UNREPAIRABLE,
                "why": (f"原话里的理由码 {code!r} 不在受控词表 {S.VOID_REASON_CODES} 里"
                        " ⇒ 不拿它写台账")}
    owner_code = _text(row.get("owner_instance_code")).strip()
    owner_task = _text(row.get("owner_task")).strip()
    if not owner_code:
        return {**base, "status": UNREPAIRABLE,
                "why": ("这一行没有 `owner_instance_code`（身份键）⇒ 判不了这一支笔是"
                        "谁 ⇒ 不写；拿台账号 / 展示名顶替又会吃 row_not_yours")}
    call_task = _text(picked.get("task_id")).strip()
    if call_task and owner_task and call_task != owner_task:
        return {**base, "status": UNREPAIRABLE,
                "why": (f"判定那一趟是 {call_task!r}，而这一行的主人是 {owner_task!r}"
                        " ⇒ 不是同一支笔的判定，不替它落库")}
    role = _role_of(row)
    if not role:
        return {**base, "status": UNREPAIRABLE,
                "why": "`created_by` 认不出这一行是 E 还是 L 的产出 ⇒ 不知道按哪一族的身份写"}
    refused = _RS.write_refusal(
        "experiments", row, op="update", role=role,
        task_id=owner_task, instance=_text(row.get("owner_instance")),
        code=owner_code)
    if refused is not None:
        return {**base, "status": UNREPAIRABLE,
                "why": (f"归属判据不放行（{refused[0]}）：{refused[1]} ⇒ 不绕过它写盘")}
    sha, sha_source = _code_to(workspace, row,
                               _text(picked.get("replaced_by_experiment_id")),
                               rows_by_id)
    if not sha:
        return {**base, "status": UNREPAIRABLE,
                "why": f"`voided_code_to` 没有可填的值：{sha_source} ⇒ 不拿 16 位截断值充数"}
    return {**base, "status": PLANNED, "why": "",
            "task_id": call_task or owner_task,
            "voided_by": _actor(row, role),
            "voided_at_note": "落库那一刻（repair 现写）",
            "code_to": sha, "code_to_from": sha_source}


def _snapshot(workspace: Path) -> tuple[str, str]:
    """写入前快照整份 `data/experiments.json`；快照失败就抛（宁可这一趟不写）。"""
    src = workspace / "data" / "experiments.json"
    stamp = S.now_iso().replace(":", "").replace("+", "_")
    dest = workspace / REPAIR_SNAPSHOT_DIR / f"{stamp}-experiments.json"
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


def _trail(one: Mapping[str, Any], at: str) -> dict[str, Any]:
    """这一行要落的那几格（五格 + 三格附注）。"""
    human = _text(one.get("why_text")).strip()
    return {
        "status": S.EXPERIMENT_VOIDED,
        "voided_by": _text(one.get("voided_by")),
        "voided_at": at,
        "void_reason": human,
        "void_reason_note": human,
        "void_reason_code": _text(one.get("reason_code")),
        "voided_code_to": _text(one.get("code_to")),
        "voided_by_instance_code": _text(one.get("owner_instance_code")),
        "voided_by_task": _text(one.get("task_id")),
    }


def repair_void_experiments(root: str | Path, store: Any, *, ids: list[str],
                           source: str = "", apply: bool = False) -> dict[str, Any]:
    """`repair --void-experiments` 的实现体（缺省 dry-run，一个字节都不写）。

    读：目标 `experiments` 整表；源工作区的 `sessions/*.jsonl`（只读）。
    写：`--apply` 时先快照整份 `data/experiments.json`，再一个事务改完所有
    `planned` 的行，写后逐行回读，并往 `data/repair-void-experiments.jsonl` 追加一行账。
    判据：只落 `plan_void` 判 `planned` 的行；其余三档一行不写。
    幂等：再跑一次 `changes` 为 0（已 voided 的行记 `skipped`）。
    """
    workspace = Path(str(root or "")).expanduser().resolve()
    out: dict[str, Any] = {
        "checked": False, "applied": False, "root": str(workspace),
        "source": "", "source_why": "", "ids": [str(x) for x in (ids or [])],
        "rows": 0, "calls": 0, "changes": 0, "planned": [], "skipped": [],
        "unrepairable": [], "snapshot": "", "snapshot_sha256": "", "ledger": "",
        "written": [], "unmoved": [], "problems": [], "why": "",
    }
    wanted = [str(x).strip() for x in (ids or []) if str(x).strip()]
    wanted = list(dict.fromkeys(wanted))  # 同一个号点两次只撤一次（顺序保留）
    if not wanted:
        out["why"] = "没给 `--ids` ⇒ 这一问没查成（不是「没有要撤的行」）"
        return out
    try:
        rows = [dict(r) for r in store.rows("experiments")]
    except Exception as exc:  # noqa: BLE001 —— 读不出来要说出口，不许折成"没有可撤的"
        out["why"] = f"`experiments` 读不出来（{type(exc).__name__}: {exc}）⇒ 没查成"
        return out
    out["rows"] = len(rows)
    by_id = {_text(r.get("experiment_id")): r for r in rows}

    candidates = _CHAIN.chain(workspace, source=source)
    src_root: Path | None = None
    for one in candidates:
        if (one / "sessions").is_dir():
            src_root = one
            break
    if src_root is None:
        out["why"] = ("源工作区没读到：`--from` 没给，且继承链上没有哪一代带 `sessions/`"
                      " ⇒ 没查成（不是「会话里没有判定」）")
        return out
    out["source"] = str(src_root)
    calls, problem = read_calls(src_root)
    if problem:
        out["source_why"] = problem
        out["why"] = f"源会话流没查成：{problem}"
        return out

    by_exp: dict[str, list[dict[str, Any]]] = {}
    for call in calls:
        by_exp.setdefault(_text(call.get("experiment_id")), []).append(call)
    out["calls"] = len(calls)
    out["checked"] = True

    for eid in wanted:
        row = by_id.get(eid)
        if row is None:
            out["unrepairable"].append({
                "id": eid, "status": UNREPAIRABLE,
                "why": "`experiments` 里没有这个主键 ⇒ 不知道要撤哪一行（不新建行）"})
            continue
        one = plan_void(workspace, row, by_exp.get(eid) or [], by_id)
        if one["status"] == PLANNED:
            out["planned"].append(one)
        elif one["status"] == SKIPPED:
            out["skipped"].append(one)
        else:
            out["unrepairable"].append(one)
    out["changes"] = len(out["planned"])

    missing = [eid for eid in wanted
               if eid not in {o["id"] for o in out["planned"]}
               and eid not in {o["id"] for o in out["skipped"]}
               and eid not in {o["id"] for o in out["unrepairable"]}]
    for eid in missing:  # 反真空：点了名却没进任何一档，必须自己说出来
        out["unrepairable"].append({"id": eid, "status": UNREPAIRABLE,
                                    "why": "这一行没有进任何一档（内部漏判）"})

    if not (apply and out["planned"]):
        return out
    try:
        would = [dict(r) for r in rows]
        patch = {one["id"]: one for one in out["planned"]}
        for row in would:
            one = patch.get(_text(row.get("experiment_id")))
            if one is not None:
                row.update(_trail(one, S.now_iso()))
        S.validate_table("experiments",
                         {"schema_version": S.SCHEMA_VERSION, "rows": would})
    except ValueError as exc:
        out["checked"] = False
        out["why"] = f"修完仍有行过不了整表校验 ⇒ 这一趟一个字节都没写：{exc}"
        return out
    try:
        snapshot, before_sha = _snapshot(workspace)
    except (OSError, ValueError) as exc:
        out["problems"].append(f"快照没落成 ⇒ 这一趟不写盘（{exc}）")
        return out
    out["snapshot"], out["snapshot_sha256"] = snapshot, before_sha
    moved: list[str] = []
    try:
        with store.tx("experiments", actor="repair",
                      note="repair.void-experiments") as tx:
            live = {_text(r.get("experiment_id")): dict(r)
                    for r in tx.rows("experiments")}
            at = S.now_iso()
            for one in out["planned"]:
                row = live.get(one["id"])
                if not row:
                    raise ValueError(f"事务里找不到 exp:{one['id']}（这一趟不写盘）")
                if S.experiment_is_voided(row):
                    raise ValueError(f"exp:{one['id']} 在这期间已经被撤（这一趟不写盘）")
                if _text(row.get("owner_instance_code")).strip() != one["owner_instance_code"]:
                    raise ValueError(
                        f"exp:{one['id']} 的 owner_instance_code 在这期间变过"
                        "（这一趟不写盘）")
                updated = dict(row)
                updated.update(_trail(one, at))
                S.row_from_dict("experiments", updated).validate()
                tx.upsert("experiments", updated,
                          note=f"repair.void-experiments:{one['id']}")
                moved.append(one["id"])
    except Exception as exc:  # noqa: BLE001 —— 写失败要说出口，快照还在
        return {**out, "applied": False,
                "problems": [f"写盘失败（{type(exc).__name__}: {exc}）；"
                             f"快照在 {snapshot}"]}
    after = {_text(r.get("experiment_id")): dict(r) for r in store.rows("experiments")}
    unmoved = [eid for eid in moved
               if not S.experiment_is_voided(after.get(eid) or {})]
    out["applied"] = True
    out["written"] = [eid for eid in moved if eid not in unmoved]
    out["unmoved"] = unmoved
    if unmoved:
        out["problems"].append(
            f"这些行写完回读还不是 voided：{unmoved}（快照在 {snapshot}，可用它还原）")
    if not unmoved:
        out["ledger"] = _append_ledger(workspace, {
            "at": S.now_iso(), "command": "repair --void-experiments",
            "source": str(src_root), "snapshot": snapshot,
            "snapshot_sha256": before_sha,
            "after_sha256": _sha256_file(workspace / "data" / "experiments.json"),
            "voided": [{"id": one["id"], "reason_code": one["reason_code"],
                        "session": (one.get("source") or {}).get("session"),
                        "line": (one.get("source") or {}).get("line"),
                        "ts": (one.get("source") or {}).get("ts"),
                        "task_id": one.get("task_id"),
                        "why_sha256": _sha256_bytes(
                            _text(one.get("why_text")).encode("utf-8"))}
                       for one in out["planned"]],
            "skipped": [one["id"] for one in out["skipped"]],
            "unrepairable": [{"id": one["id"], "why": one["why"]}
                             for one in out["unrepairable"]],
        })
    return out


def repair_void_experiments_lines(out: Mapping[str, Any]) -> list[str]:
    """`repair --void-experiments` 的人读读数（判定全在 :func:`repair_void_experiments`）。"""
    if not out.get("checked"):
        return ["[void-experiments] 没查成（一个字节都没写）："] + [
            f"  - {one}" for one in (out.get("problems") or [])] + [
            f"  - {out.get('why') or '（没有理由）'}"]
    head = ("[void-experiments] 已写盘" if out.get("applied")
            else "[void-experiments] 试运行（没有写盘）")
    lines = [f"{head}：读 experiments {out.get('rows', 0)} 行；"
             f"源会话调用 {out.get('calls', 0)} 次（{out.get('source') or '（没有源）'}）；"
             f"会撤 {out.get('changes', 0)} 行"
             f"（已撤销跳过 {len(out.get('skipped') or [])} / 判不了 "
             f"{len(out.get('unrepairable') or [])}）"]
    for one in out.get("planned") or []:
        src = one.get("source") or {}
        lines.append(
            f"  - exp:{one['id']}  {one.get('from_status')} → voided"
            f"  reason_code={one.get('reason_code')}"
            f"  voided_by={one.get('voided_by')!r}"
            f"  voided_by_task={one.get('task_id')}"
            f"  code_to={_text(one.get('code_to'))[:12]}…"
            f"（{one.get('code_to_from')}）")
        lines.append(
            f"      原话 ← {src.get('session')}#{src.get('line')} @ {src.get('ts')}"
            f" role={src.get('role')} task={src.get('task_id')}"
            f" replaced_by={src.get('replaced_by') or '（没有）'}"
            f"；{one.get('why_chars', 0)} 字")
    for one in out.get("skipped") or []:
        lines.append(f"  = exp:{one['id']} 跳过：{one.get('why')}")
    for one in out.get("unrepairable") or []:
        lines.append(f"  ! exp:{one.get('id')} 判不了：{one.get('why')}")
    if out.get("snapshot"):
        lines.append(f"  写入前快照：{out['snapshot']}")
    if out.get("ledger"):
        lines.append(f"  修复账：{out['ledger']}（已追加一行）")
    for one in out.get("problems") or []:
        lines.append(f"  ! {one}")
    return lines
