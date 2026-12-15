# -*- coding: utf-8 -*-
"""E 改报告后的「重落行」维护命令（2026-12-15 拆出）。

`repair --relink-exhaustion-report` 的实现。拆成独立模块只为把
`defectiveexhaustionrepair.py` 压回体量软基线之内；判定与落盘口径没有改动。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping, Sequence

from . import schema as S
from .defectiveexhaustionrepair import (
    _DEFECT_VERDICT,
    _PLAN_ALREADY,
    _PLAN_REFUSED,
    _PLAN_RELINK,
    _PLAN_RETIRED,
    _RELINK_COMMAND,
    _RELINK_LEDGER_REL,
    _RELINK_SNAPSHOT_DIR,
    _append_ledger,
    _is_exhaustion_family,
    _sha256_file,
    _snapshot,
    _text,
)

def _relink_plan(rows: Sequence[Mapping[str, Any]], *,
                 root: Path,
                 statements: Sequence[Mapping[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """逐行算报告重落：只碰 E 穷举族 + 记在册 sha 上有 V 负判、且盘上报告已换版的行。"""
    from . import exhaustionreport as _ER
    from . import numericproof as _NP

    plan: dict[str, list[dict[str, Any]]] = {
        _PLAN_RELINK: [], _PLAN_ALREADY: [], _PLAN_RETIRED: [], _PLAN_REFUSED: []}
    for row in rows:
        if not _is_exhaustion_family(row):
            continue
        eid = _text(row.get("experiment_id"))
        facts = _ER.report_facts(row)
        path = _text(facts.get("path")).replace("\\", "/")
        recorded_sha = _text(facts.get("sha256")).strip().lower()
        base = {
            "id": eid, "from": _text(row.get("evidence_kind")),
            "owner_task": _text(row.get("owner_task")),
            "owner_instance_code": _text(row.get("owner_instance_code")),
            "report_path": path, "report_sha256": recorded_sha,
            "recorded_bytes": facts.get("bytes"),
        }
        if S.experiment_is_voided(row):
            plan[_PLAN_RETIRED].append({
                **base, "status": _PLAN_RETIRED,
                "why": "这一行已作废（不再是证据）⇒ 不重落"})
            continue
        if not path or not recorded_sha:
            plan[_PLAN_REFUSED].append({
                **base, "status": _PLAN_REFUSED, "code": "no_report_pointer",
                "why": "行上没有 ②③ 报告指针（path/sha256）⇒ 认不出要重落哪一份"})
            continue
        disk = _ER.read_report(root, path)
        if _text(disk.get("state")) != "present":
            plan[_PLAN_REFUSED].append({
                **base, "status": _PLAN_REFUSED, "code": "report_unreadable",
                "why": ("盘上的报告读不出来（" + "；".join(
                    _text(x) for x in (disk.get("problems") or [])) + "）")})
            continue
        disk_sha = _text(disk.get("sha256")).strip().lower()
        disk_bytes = int(disk.get("bytes") or 0)
        if disk_sha == recorded_sha and disk_bytes == int(facts.get("bytes") or 0):
            plan[_PLAN_ALREADY].append({
                **base, "status": _PLAN_ALREADY,
                "why": "行上记录的报告 sha/bytes 与盘上当前一致（不需要重落）"})
            continue
        column = _NP.proof_column(row)
        sid = _NP.statement_id_for_column(statements, column)
        try:
            sig = _NP.latest_third_party_sign(
                root, proof_text=column, statement_id=sid,
                object_sha256=recorded_sha, object_path=path)
        except Exception as exc:  # noqa: BLE001 —— 读不成是「没查成」
            plan[_PLAN_REFUSED].append({
                **base, "status": _PLAN_REFUSED, "code": "verdict_unreadable",
                "why": f"V 台账读不出来（{type(exc).__name__}: {exc}）"})
            continue
        if not sig.get("checked"):
            plan[_PLAN_REFUSED].append({
                **base, "status": _PLAN_REFUSED, "code": "verdict_unreadable",
                "why": _text(sig.get("why")) or "V 台账读不出来"})
            continue
        sig_row = dict(sig.get("row") or {})
        from . import verifications as _VR

        sig_verdict = _VR.read_verdict(sig_row) if sig_row else ""
        if not sig_row or sig_verdict != _DEFECT_VERDICT:
            plan[_PLAN_REFUSED].append({
                **base, "status": _PLAN_REFUSED, "code": "no_v_defect_verdict",
                "why": (_text(sig.get("why")) or
                        (f"最近一签是 {sig_verdict!r}，不是「有毛病」"
                         if sig_verdict else "记在册的报告 sha 上没有 V 判词"))})
            continue
        plan[_PLAN_RELINK].append({
            **base, "status": _PLAN_RELINK,
            "verdict": sig_verdict,
            "defect_step": sig_row.get("defect_step"),
            "verification": _text(sig.get("ledger")),
            "why": ("V 对记在册的报告判过「有毛病」，而盘上这份报告已经换成另一版 "
                    "⇒ 把行上的报告绑定重落成盘上当前这一份（不补签、不降档）"),
            "to": {"sha256": disk_sha, "bytes": disk_bytes,
                   "blocks": dict(disk.get("blocks") or {}),
                   "missing": list(disk.get("missing") or []),
                   "problems": list(disk.get("problems") or [])},
        })
    return plan


def _relinked_row(row: Mapping[str, Any], one: Mapping[str, Any],
                  at: str) -> dict[str, Any]:
    """把行上的 `observations.exhaustion_report` 重落成盘上当前那一份，并留痕。"""
    new = dict(row)
    obs = dict(row.get("observations") or {})
    old = dict(obs.get("exhaustion_report") or {})
    to = dict(one.get("to") or {})
    facts = dict(old)
    facts.update({
        "experiment_id": _text(one.get("id")),
        "path": _text(one.get("report_path")),
        "bytes": int(to.get("bytes") or 0),
        "sha256": _text(to.get("sha256")),
        "blocks": dict(to.get("blocks") or {}),
        "missing": list(to.get("missing") or []),
        "problems": list(to.get("problems") or []),
        "ok": not bool(to.get("problems")),
        "at": at,
    })
    obs["exhaustion_report"] = facts
    obs["exhaustion_report_relink"] = {
        "by": "framework",
        "command": _RELINK_COMMAND,
        "at": at,
        "judged_by": "V",
        "verdict": _text(one.get("verdict")),
        "verification": _text(one.get("verification")),
        "from": {"sha256": _text(one.get("report_sha256")),
                 "bytes": one.get("recorded_bytes")},
        "to": {"sha256": _text(to.get("sha256")), "bytes": int(to.get("bytes") or 0)},
        "why": _text(one.get("why")),
    }
    new["observations"] = obs
    return new


def _relink_trail_matches(row: Mapping[str, Any], one: Mapping[str, Any]) -> bool:
    obs = row.get("observations")
    facts = obs.get("exhaustion_report") if isinstance(obs, Mapping) else None
    if not isinstance(facts, Mapping):
        return False
    trail = obs.get("exhaustion_report_relink") if isinstance(obs, Mapping) else None
    if not isinstance(trail, Mapping):
        return False
    to = dict(one.get("to") or {})
    return (str(trail.get("command") or "") == _RELINK_COMMAND
            and _text(facts.get("sha256")).lower() == _text(to.get("sha256")).lower()
            and int(facts.get("bytes") or 0) == int(to.get("bytes") or 0))


def repair_relink_exhaustion_report(root: str | Path, store: Any, *,
                                    apply: bool = False) -> dict[str, Any]:
    """`repair --relink-exhaustion-report` 的实现体（缺省 dry-run）。

    只碰 E 的穷举报告行，而且必须记在册的报告 sha 上有 V 的「有毛病」判词、且盘上
    这份报告已经换成另一版：把 `observations.exhaustion_report` 的 sha/bytes/blocks
    重落成盘上当前那一份，并在 `observations.exhaustion_report_relink` 留痕。这是 E
    改旧报告后「改报告 + 重落行」的合法路（旧行没有 `owner_instance_code`，E 自己的
    `table.update` 仍按既有归属判据受控拒；这一步是维护命令，写前快照、写后回读）。
    """
    workspace = Path(str(root or "")).expanduser().resolve()
    out: dict[str, Any] = {
        "checked": False, "applied": False, "root": str(workspace),
        "scanned": 0, "measured": 0, "changes": 0,
        "relink": [], "already": [], "retired": [], "refused": [],
        "snapshot": "", "snapshot_sha256": "", "ledger": "",
        "written": [], "unmoved": [], "unexpected": [],
        "problems": [], "why": "",
    }
    try:
        rows = [dict(r) for r in store.rows("experiments")]
    except Exception as exc:  # noqa: BLE001
        out["why"] = f"`experiments` 读不出来（{type(exc).__name__}: {exc}）⇒ 没查成"
        return out
    out["scanned"] = len(rows)
    try:
        statements = [dict(r) for r in store.rows("statements")]
    except Exception as exc:  # noqa: BLE001
        out["why"] = f"`statements` 读不出来（{type(exc).__name__}: {exc}）⇒ 没查成"
        return out
    try:
        plan = _relink_plan(rows, root=workspace, statements=statements)
    except Exception as exc:  # noqa: BLE001
        out["why"] = f"读 V 判词时出错（{type(exc).__name__}: {exc}）⇒ 没查成"
        return out
    out.update(checked=True, relink=plan[_PLAN_RELINK],
               already=plan[_PLAN_ALREADY], retired=plan[_PLAN_RETIRED],
               refused=plan[_PLAN_REFUSED])
    out["measured"] = sum(len(plan[key]) for key in (
        _PLAN_RELINK, _PLAN_ALREADY, _PLAN_RETIRED, _PLAN_REFUSED))
    out["changes"] = len(plan[_PLAN_RELINK])
    changes = {one["id"]: one for one in plan[_PLAN_RELINK]}
    if not (apply and changes):
        return out

    at = S.now_iso()
    would = [_relinked_row(row, changes[_text(row.get("experiment_id"))], at)
             if _text(row.get("experiment_id")) in changes else dict(row)
             for row in rows]
    try:
        S.validate_table("experiments",
                         {"schema_version": S.SCHEMA_VERSION, "rows": would})
    except ValueError as exc:
        return {**out, "checked": False,
                "why": f"重落后仍有行过不了整表校验 ⇒ 这一趟一个字节都没写：{exc}"}
    try:
        snapshot, before_sha = _snapshot(workspace, _RELINK_SNAPSHOT_DIR)
    except (OSError, ValueError) as exc:
        return {**out, "problems": [f"快照没落成 ⇒ 这一趟不写盘（{exc}）"]}
    out["snapshot"], out["snapshot_sha256"] = snapshot, before_sha

    moved: list[str] = []
    try:
        with store.tx("experiments", actor="repair",
                      note="repair.relink-exhaustion-report") as tx:
            live = {_text(r.get("experiment_id")): dict(r)
                    for r in tx.rows("experiments")}
            for one in out["relink"]:
                eid = _text(one["id"])
                row = live.get(eid)
                if not row:
                    raise ValueError(f"事务里找不到 exp:{eid}（这一趟不写盘）")
                facts = (row.get("observations") or {}).get("exhaustion_report") or {}
                if (_text(facts.get("sha256")).lower()
                        != _text(one.get("report_sha256")).lower()):
                    raise ValueError(
                        f"exp:{eid} 的报告绑定在这期间变了（计划时 "
                        f"{one.get('report_sha256')!r}）⇒ 这一趟不写盘")
                updated = _relinked_row(row, one, at)
                S.row_from_dict("experiments", updated).validate()
                tx.upsert("experiments", updated,
                          note=f"repair.relink-exhaustion-report:{eid}")
                moved.append(eid)
    except Exception as exc:  # noqa: BLE001
        return {**out, "applied": False,
                "problems": [f"写盘失败（{type(exc).__name__}: {exc}）；"
                             f"快照在 {snapshot}"]}

    before = {_text(r.get("experiment_id")): dict(r) for r in rows}
    after = {_text(r.get("experiment_id")): dict(r)
             for r in store.rows("experiments")}
    unmoved = [eid for eid, one in changes.items()
               if eid not in after or not _relink_trail_matches(after.get(eid) or {}, one)]
    unexpected = [eid for eid in sorted(set(before) | set(after))
                  if eid not in changes and before.get(eid) != after.get(eid)]
    out["applied"] = True
    out["written"] = [eid for eid in moved if eid not in unmoved]
    out["unmoved"] = unmoved
    out["unexpected"] = unexpected
    if unmoved:
        out["problems"].append(
            f"这些行写完回读还不是目标报告 sha / 留痕不齐：{unmoved}（快照在 {snapshot}）")
    if unexpected:
        out["problems"].append(
            f"这些不在计划里的行被改动了：{unexpected}（快照在 {snapshot}）")
    if not unmoved and not unexpected:
        out["ledger"] = _append_ledger(workspace, {
            "at": S.now_iso(), "command": _RELINK_COMMAND,
            "snapshot": snapshot, "snapshot_sha256": before_sha,
            "after_sha256": _sha256_file(workspace / "data" / "experiments.json"),
            "relinked": [{
                "id": _text(one["id"]),
                "from_sha256": _text(one.get("report_sha256")),
                "to_sha256": _text((one.get("to") or {}).get("sha256")),
                "from_bytes": one.get("recorded_bytes"),
                "to_bytes": (one.get("to") or {}).get("bytes"),
                "verdict": _text(one.get("verdict")),
                "verification": _text(one.get("verification")),
            } for one in out["relink"]],
            "refused": [{"id": _text(one["id"]), "code": _text(one.get("code")),
                         "why": _text(one.get("why"))}
                        for one in out["refused"]],
            "retired": [_text(one["id"]) for one in out["retired"]],
            "already": [_text(one["id"]) for one in out["already"]],
        }, _RELINK_LEDGER_REL)
    return out


def repair_relink_exhaustion_report_lines(out: Mapping[str, Any]) -> list[str]:
    """`repair --relink-exhaustion-report` 的人读读数。"""
    if not out.get("checked"):
        lines = ["[relink-exhaustion-report] 没查成（一个字节都没写）："]
        lines += [f"  - {one}" for one in (out.get("problems") or [])]
        if out.get("why"):
            lines.append(f"  - {out['why']}")
        return lines
    head = ("[relink-exhaustion-report] 已写盘" if out.get("applied")
            else "[relink-exhaustion-report] 试运行（没有写盘）")
    lines = [f"{head}：扫 experiments {out.get('scanned', 0)} 行（E 穷举族 "
             f"{out.get('measured', 0)} 行）；待重落报告 {out.get('changes', 0)} 行"
             f"（已一致 {len(out.get('already') or [])} / 已作废 "
             f"{len(out.get('retired') or [])} / 受控拒 "
             f"{len(out.get('refused') or [])}）"]
    for one in out.get("relink") or []:
        lines.append(
            f"  - exp:{one['id']}  report sha {one.get('report_sha256')} → "
            f"{(one.get('to') or {}).get('sha256')}  V 判 {one.get('verdict')!r}"
            f"  判词 {one.get('verification')}")
    for one in out.get("refused") or []:
        lines.append(f"  ! exp:{one['id']} 受控拒（{one.get('code')}）：{one.get('why')}")
    for one in out.get("retired") or []:
        lines.append(f"  = exp:{one['id']} 已作废，不重落")
    for one in out.get("already") or []:
        lines.append(f"  = exp:{one['id']} {one.get('why')}")
    if out.get("snapshot"):
        lines.append(f"  写入前快照：{out['snapshot']}")
    if out.get("ledger"):
        lines.append(f"  重落账：{out['ledger']}（已追加一行）")
    for one in out.get("problems") or []:
        lines.append(f"  ! {one}")
    return lines
