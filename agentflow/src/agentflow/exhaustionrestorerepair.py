# -*- coding: utf-8 -*-
"""恢复被误降的穷举证明行 + 把重审判定落成 V 台账行（2026-12-15 拆出）。

`repair --restore-defective-exhaustion` 的实现。拆成独立模块只为把
`defectiveexhaustionrepair.py` 压回体量软基线之内；判定与落盘口径没有改动。
"""
from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any, Mapping, Sequence

from . import schema as S
from .defectiveexhaustionrepair import (
    _DOWNGRADE_COMMAND,
    _DOWNGRADE_TO,
    _PLAN_ALREADY,
    _PLAN_KEEP,
    _PLAN_LAND,
    _PLAN_REFUSED,
    _PLAN_RESTORE,
    _PLAN_RETIRED,
    _RESTORE_COMMAND,
    _RESTORE_LEDGER_REL,
    _RESTORE_SNAPSHOT_DIR,
    _REVIEW_CRITERION,
    _TRAIL_KEY,
    _append_ledger,
    _downgrade_trail,
    _is_exhaustion_family,
    _land_review_verdict,
    _landed_by_this_command,
    _manuscript_body_for_review,
    _mechanical_judgment,
    _sha256_file,
    _snapshot,
    _text,
)

def _restore_plan(rows: Sequence[Mapping[str, Any]], root: Path) -> dict[str, list[dict[str, Any]]]:
    """逐行算恢复处置：按修复后的会审结果，假阳性回 proof，真问题留降档。"""
    from . import exhaustionreport as _ER
    plan: dict[str, list[dict[str, Any]]] = {
        _PLAN_RESTORE: [], _PLAN_LAND: [], _PLAN_KEEP: [], _PLAN_ALREADY: [],
        _PLAN_RETIRED: [], _PLAN_REFUSED: []}
    for row in rows:
        if not _is_exhaustion_family(row):
            continue
        trail = _downgrade_trail(row)
        if not trail or _text(trail.get("command")) != _DOWNGRADE_COMMAND:
            continue
        if _text(trail.get("judged_by")) != "V":
            continue
        eid = _text(row.get("experiment_id"))
        kind = _text(row.get("evidence_kind"))
        facts = _ER.report_facts(row)
        base = {
            "id": eid, "from": kind, "owner_task": _text(row.get("owner_task")),
            "owner_instance_code": _text(row.get("owner_instance_code")),
            "verification": _text(trail.get("verification")),
            "prior_verdict": _text(trail.get("verdict")),
            "prior_defect_step": trail.get("defect_step"),
            "report_path": _text(facts.get("path")),
            "report_sha256": _text(facts.get("sha256")),
            "prior_report_sha256": _text(trail.get("report_sha256")),
        }
        if S.experiment_is_voided(row):
            plan[_PLAN_RETIRED].append({
                **base, "status": _PLAN_RETIRED,
                "why": "这一行已作废（不再是证据）⇒ 不恢复；判词仍记在这里供追溯"})
            continue
        if kind == "proof":
            restored = trail.get("restored")
            if not isinstance(restored, Mapping):
                plan[_PLAN_ALREADY].append({
                    **base, "status": _PLAN_ALREADY,
                    "why": "这一行已经是 proof（不在降档面）"})
                continue
            landed = _landed_by_this_command(
                root, report_sha=_text(facts.get("sha256")), command=_RESTORE_COMMAND)
            if not landed.get("checked"):
                plan[_PLAN_KEEP].append({
                    **base, "status": _PLAN_KEEP, "code": "ledger_unreadable",
                    "why": ("判不了这份报告的复审判定有没有落到 V 台账行："
                            + _text(landed.get("why")))})
                continue
            if landed.get("found"):
                plan[_PLAN_ALREADY].append({
                    **base, "status": _PLAN_ALREADY,
                    "why": "这一行已经复审恢复成 proof，复审判定也在 V 台账上"})
                continue
            info = _manuscript_body_for_review(root, row)
            if not info.get("ok"):
                plan[_PLAN_KEEP].append({
                    **base, "status": _PLAN_KEEP, "code": "manuscript_mismatch",
                    "proof_manuscript_path": _text(info.get("path")),
                    "why": _text(info.get("why"))})
                continue
            reviewed = _ER.review(workspace_root=root,
                                  statement={"proof_text": info["body"]},
                                  experiments=rows, experiment_row=row)
            verdict = _text(reviewed.get("verdict"))
            checked = bool(reviewed.get("checked"))
            one = {
                **base, "proof_manuscript_path": _text(info.get("path")),
                "proof_sha256": _text(info.get("proof_sha256")),
                "review_checked": checked, "review_verdict": verdict,
                "review_step": (reviewed.get("defect_step")
                                if isinstance(reviewed.get("defect_step"), int) else None),
                "review_why": _text(reviewed.get("why")),
            }
            if not checked:
                plan[_PLAN_KEEP].append({
                    **one, "status": _PLAN_KEEP, "code": "review_material_mismatch",
                    "why": ("这次重审也没查成/材料不一致：" + _text(reviewed.get("why")))})
                continue
            if verdict == _ER.VERDICT_OK:
                plan[_PLAN_LAND].append({
                    **one, "status": _PLAN_LAND, "to": "proof",
                    "why": "重审「成立」但那一行还没写成 V 台账行 ⇒ 这次把判定落成台账行"})
                continue
            first = (reviewed.get("findings") or [{}])[0]
            plan[_PLAN_KEEP].append({
                **one, "status": _PLAN_KEEP, "code": "review_still_defective",
                "why": (f"重审仍判「有毛病」（第 {one.get('review_step')} 项："
                        f"{_text(first.get('detail')) if isinstance(first, Mapping) else ''}）"
                        "⇒ 这一行的 proof 判定没有新依据，保持原样")})
            continue
        if kind != _DOWNGRADE_TO:
            plan[_PLAN_REFUSED].append({
                **base, "status": _PLAN_REFUSED, "code": "not_a_downgraded_row",
                "why": (f"evidence_kind 是 {kind!r}（不是降档后的 {_DOWNGRADE_TO!r}）"
                        "⇒ 不在恢复面")})
            continue
        info = _manuscript_body_for_review(root, row)
        if not info.get("ok"):
            plan[_PLAN_KEEP].append({
                **base, "status": _PLAN_KEEP, "code": "manuscript_mismatch",
                "proof_manuscript_path": _text(info.get("path")),
                "why": _text(info.get("why"))})
            continue
        reviewed = _ER.review(workspace_root=root, statement={"proof_text": info["body"]},
                              experiments=rows, experiment_row=row)
        verdict = _text(reviewed.get("verdict"))
        checked = bool(reviewed.get("checked"))
        step = reviewed.get("defect_step")
        one = {
            **base, "proof_manuscript_path": _text(info.get("path")),
            "proof_sha256": _text(info.get("proof_sha256")),
            "review_checked": checked, "review_verdict": verdict,
            "review_step": step if isinstance(step, int) else None,
            "review_why": _text(reviewed.get("why")),
            "checks": [(str(c.get("name") or ""), c.get("ok"))
                       for c in (reviewed.get("checks") or [])],
        }
        if not checked:
            plan[_PLAN_KEEP].append({
                **one, "status": _PLAN_KEEP, "code": "review_material_mismatch",
                "why": ("修复后的会审也判没查成/材料不一致：" + _text(reviewed.get("why")))})
            continue
        if verdict == _ER.VERDICT_OK:
            plan[_PLAN_RESTORE].append({
                **one, "status": _PLAN_RESTORE, "to": "proof",
                "why": ("修复后的机械会审：成立（旧判词来自 V 机械会审的假阳性）")})
            continue
        first = (reviewed.get("findings") or [{}])[0]
        plan[_PLAN_KEEP].append({
            **one, "status": _PLAN_KEEP, "code": "review_still_defective",
            "why": (f"修复后的会审仍判「有毛病」（第 {step} 项："
                    f"{_text(first.get('detail')) if isinstance(first, Mapping) else ''}）"
                    "⇒ 真问题，保持降档")})
    return plan


def _restored_row(row: Mapping[str, Any], one: Mapping[str, Any],
                  at: str) -> dict[str, Any]:
    """恢复一行：只改 evidence_kind 与降档留痕里的 restored 子格。"""
    new = dict(row)
    obs = dict(row.get("observations") or {})
    trail = dict(obs.get(_TRAIL_KEY) or {})
    trail["restored"] = {
        "by": "framework",
        "command": _RESTORE_COMMAND,
        "at": at,
        "from": _text(row.get("evidence_kind")),
        "to": _text(one.get("to")),
        "review_verdict": _text(one.get("review_verdict")),
        "review_step": one.get("review_step"),
        "review_why": _text(one.get("review_why")),
        "verification": _text(one.get("verification")),
        "proof_manuscript_path": _text(one.get("proof_manuscript_path")),
        "proof_sha256": _text(one.get("proof_sha256")),
        "why": _text(one.get("why")),
    }
    obs[_TRAIL_KEY] = trail
    new["evidence_kind"] = _text(one.get("to"))
    new["observations"] = obs
    return new


def _restored_trail_matches(row: Mapping[str, Any], one: Mapping[str, Any]) -> bool:
    if _text(row.get("evidence_kind")) != _text(one.get("to")):
        return False
    restored = _downgrade_trail(row).get("restored")
    if not isinstance(restored, Mapping):
        return False
    return (str(restored.get("command") or "") == _RESTORE_COMMAND
            and str(restored.get("review_verdict") or "")
            == _text(one.get("review_verdict"))
            and str(restored.get("verification") or "")
            == _text(one.get("verification")))


def repair_restore_defective_exhaustion(root: str | Path, store: Any, *,
                                        apply: bool = False) -> dict[str, Any]:
    """`repair --restore-defective-exhaustion` 的实现体（缺省 dry-run）。

    只碰带 `repair --downgrade-defective-exhaustion` 降档留痕的行；对每一行用修复后的
    `exhaustionreport.review` 重读它签的那一份 `## 证明`（并核行上记录的 proof_sha）：
    - 会审判「成立」的假阳性 ⇒ `evidence_kind` 恢复成 proof，留痕标"已复审恢复"；
    - 仍判「有毛病」（如真程序不在盘）⇒ 保持降档，逐条写理由；
    - 行/盘材料不一致、签稿读不到 ⇒ 也保持降档，不拿旧判词定生死。
    写盘：先快照 `data/experiments.json`，一个事务改完，写后逐行回读并追账。
    """
    workspace = Path(str(root or "")).expanduser().resolve()
    out: dict[str, Any] = {
        "checked": False, "applied": False, "root": str(workspace),
        "scanned": 0, "measured": 0, "changes": 0,
        "restore": [], "land": [], "keep": [], "already": [], "retired": [],
        "refused": [], "snapshot": "", "snapshot_sha256": "", "ledger": "",
        "written": [], "landed": [], "unmoved": [], "unexpected": [],
        "problems": [], "why": "",
    }
    try:
        rows = [dict(r) for r in store.rows("experiments")]
    except Exception as exc:  # noqa: BLE001 —— 读不出来要说出口
        out["why"] = f"`experiments` 读不出来（{type(exc).__name__}: {exc}）⇒ 没查成"
        return out
    out["scanned"] = len(rows)
    try:
        plan = _restore_plan(rows, workspace)
    except Exception as exc:  # noqa: BLE001 —— 会审异常不许折成"没有可恢复的"
        out["why"] = f"重跑修复后会审时出错（{type(exc).__name__}: {exc}）⇒ 没查成"
        return out
    out.update(checked=True, restore=plan[_PLAN_RESTORE], land=plan[_PLAN_LAND],
               keep=plan[_PLAN_KEEP], already=plan[_PLAN_ALREADY],
               retired=plan[_PLAN_RETIRED], refused=plan[_PLAN_REFUSED])
    out["measured"] = sum(len(plan[key]) for key in (
        _PLAN_RESTORE, _PLAN_LAND, _PLAN_KEEP, _PLAN_ALREADY, _PLAN_RETIRED,
        _PLAN_REFUSED))
    out["changes"] = len(plan[_PLAN_RESTORE]) + len(plan[_PLAN_LAND])
    changes = {one["id"]: one for one in plan[_PLAN_RESTORE]}
    all_changes = {**changes, **{one["id"]: one for one in plan[_PLAN_LAND]}}
    if not (apply and all_changes):
        return out

    at = S.now_iso()
    would: list[dict[str, Any]] = []
    for row in rows:
        one = changes.get(_text(row.get("experiment_id")))
        would.append(_restored_row(row, one, at) if one is not None else dict(row))
    try:
        S.validate_table("experiments",
                         {"schema_version": S.SCHEMA_VERSION, "rows": would})
    except ValueError as exc:
        return {**out, "checked": False,
                "why": f"恢复后仍有行过不了整表校验 ⇒ 这一趟一个字节都没写：{exc}"}
    try:
        snapshot, before_sha = _snapshot(workspace, _RESTORE_SNAPSHOT_DIR)
    except (OSError, ValueError) as exc:
        return {**out, "problems": [f"快照没落成 ⇒ 这一趟不写盘（{exc}）"]}
    out["snapshot"], out["snapshot_sha256"] = snapshot, before_sha

    # 2026-12-15：判定也要落成 V 台账行。先把 restore / land 两类判词逐条写进 V 的
    # pending 台账（带 provenance：命令 / 重跑的判据 / 原判词行），写不成就不改行。
    current = {_text(r.get("experiment_id")): dict(r) for r in rows}
    for one in list(out["restore"]) + list(out["land"]):
        eid = _text(one["id"])
        row = current.get(eid)
        if not row:
            return {**out, "applied": False,
                    "problems": [f"写 V 台账行时找不到 exp:{eid}（这一趟不写盘）"]}
        info = _manuscript_body_for_review(workspace, row)
        if not info.get("ok"):
            return {**out, "applied": False,
                    "problems": [f"exp:{eid} 的签稿读不出来（{info.get('why')}）"
                                 "⇒ 重审判定没落成 V 台账行，这一趟不写盘"]}
        from . import exhaustionreport as _ER
        reviewed = _ER.review(workspace_root=workspace,
                              statement={"proof_text": info["body"]},
                              experiments=rows, experiment_row=row)
        if not reviewed.get("checked") or reviewed.get("verdict") != _ER.VERDICT_OK:
            return {**out, "applied": False,
                    "problems": [f"exp:{eid} 的重审这期间变了（现在 "
                                 f"{reviewed.get('verdict')!r} / {reviewed.get('why')!r}）"
                                 "⇒ 这一趟不写盘"]}
        landed = _land_review_verdict(
            workspace, row=row, info=info, reviewed=reviewed,
            command=_RESTORE_COMMAND, at=at)
        if not landed.get("ok"):
            return {**out, "applied": False,
                    "problems": [f"exp:{eid} 的 V 台账行没落成：{landed.get('why')}"
                                 " ⇒ 这一趟不写盘"]}
        if landed.get("landed"):
            out["landed"].append(eid)
            one["ledger_verification_id"] = _text(
                (landed.get("row") or {}).get("verification_id"))

    moved: list[str] = []
    try:
        with store.tx("experiments", actor="repair",
                      note="repair.restore-defective-exhaustion") as tx:
            live = {_text(r.get("experiment_id")): dict(r) for r in tx.rows("experiments")}
            all_rows = [dict(r) for r in tx.rows("experiments")]
            for one in out["restore"]:
                eid = _text(one["id"])
                row = live.get(eid)
                if not row:
                    raise ValueError(f"事务里找不到 exp:{eid}（这一趟不写盘）")
                if _text(row.get("evidence_kind")) != _DOWNGRADE_TO:
                    raise ValueError(
                        f"exp:{eid} 的 evidence_kind 在这期间变成了 "
                        f"{row.get('evidence_kind')!r}（计划里是 {_DOWNGRADE_TO!r}）"
                        "⇒ 这一趟不写盘")
                trail = _downgrade_trail(row)
                if _text(trail.get("command")) != _DOWNGRADE_COMMAND:
                    raise ValueError(f"exp:{eid} 的降档留痕在这期间变了 ⇒ 这一趟不写盘")
                info = _manuscript_body_for_review(workspace, row)
                if not info.get("ok"):
                    raise ValueError(f"exp:{eid} 的签稿在这期间变了（{info.get('why')}）"
                                     "⇒ 这一趟不写盘")
                from . import exhaustionreport as _ER
                reviewed = _ER.review(workspace_root=workspace,
                                      statement={"proof_text": info["body"]},
                                      experiments=all_rows, experiment_row=row)
                if not reviewed.get("checked") or reviewed.get("verdict") != _ER.VERDICT_OK:
                    raise ValueError(
                        f"exp:{eid} 的修复后会审在这期间变了（现在 "
                        f"{reviewed.get('verdict')!r} / {reviewed.get('why')!r}）"
                        "⇒ 这一趟不写盘")
                updated = _restored_row(row, one, at)
                S.row_from_dict("experiments", updated).validate()
                tx.upsert("experiments", updated,
                          note=f"repair.restore-defective-exhaustion:{eid}")
                moved.append(eid)
    except Exception as exc:  # noqa: BLE001 —— 写失败要说出口，快照还在
        return {**out, "applied": False,
                "problems": [f"写盘失败（{type(exc).__name__}: {exc}）；"
                             f"快照在 {snapshot}"]}

    before = {_text(r.get("experiment_id")): dict(r) for r in rows}
    after = {_text(r.get("experiment_id")): dict(r)
             for r in store.rows("experiments")}
    unmoved = [eid for eid, one in all_changes.items()
               if eid not in after or not _restored_trail_matches(after.get(eid) or {}, one)]
    unexpected = [eid for eid in sorted(set(before) | set(after))
                  if eid not in all_changes and before.get(eid) != after.get(eid)]
    out["applied"] = True
    out["written"] = [eid for eid in moved if eid not in unmoved]
    out["unmoved"] = unmoved
    out["unexpected"] = unexpected
    if unmoved:
        out["problems"].append(
            f"这些行写完回读还不是 proof / 留痕不齐：{unmoved}（快照在 {snapshot}）")
    if unexpected:
        out["problems"].append(
            f"这些不在计划里的行被改动了：{unexpected}（快照在 {snapshot}）")
    if not unmoved and not unexpected:
        out["ledger"] = _append_ledger(workspace, {
            "at": S.now_iso(), "command": _RESTORE_COMMAND,
            "snapshot": snapshot, "snapshot_sha256": before_sha,
            "after_sha256": _sha256_file(workspace / "data" / "experiments.json"),
            "restored": [{
                "id": _text(one["id"]), "from": _text(one.get("from")),
                "to": _text(one.get("to")), "prior_verdict": _text(one.get("prior_verdict")),
                "prior_defect_step": one.get("prior_defect_step"),
                "verification": _text(one.get("verification")),
                "review_verdict": _text(one.get("review_verdict")),
                "proof_sha256": _text(one.get("proof_sha256")),
                "ledger_verification_id": _text(one.get("ledger_verification_id")),
            } for one in out["restore"]],
            "land": [{
                "id": _text(one["id"]),
                "review_verdict": _text(one.get("review_verdict")),
                "report_sha256": _text(one.get("report_sha256")),
                "ledger_verification_id": _text(one.get("ledger_verification_id")),
            } for one in out["land"]],
            "landed": list(out["landed"]),
            "keep": [{"id": _text(one["id"]), "code": _text(one.get("code")),
                      "why": _text(one.get("why"))} for one in out["keep"]],
            "already": [_text(one["id"]) for one in out["already"]],
            "retired": [_text(one["id"]) for one in out["retired"]],
            "refused": [{"id": _text(one["id"]), "why": _text(one.get("why"))}
                        for one in out["refused"]],
        }, _RESTORE_LEDGER_REL)
    return out


def repair_restore_defective_exhaustion_lines(out: Mapping[str, Any]) -> list[str]:
    """`repair --restore-defective-exhaustion` 的人读读数。"""
    if not out.get("checked"):
        lines = ["[restore-defective-exhaustion] 没查成（一个字节都没写）："]
        lines += [f"  - {one}" for one in (out.get("problems") or [])]
        if out.get("why"):
            lines.append(f"  - {out['why']}")
        return lines
    head = ("[restore-defective-exhaustion] 已写盘" if out.get("applied")
            else "[restore-defective-exhaustion] 试运行（没有写盘）")
    lines = [f"{head}：扫 experiments {out.get('scanned', 0)} 行（带降档留痕 "
             f"{out.get('measured', 0)} 行）；按修复后的会审恢复 proof "
             f"{out.get('changes', 0)} 行（其中落 V 台账行 "
             f"{len(out.get('landed') or [])} 行；保持降档 {len(out.get('keep') or [])} / "
             f"已恢复 {len(out.get('already') or [])} / 已作废 "
             f"{len(out.get('retired') or [])} / 受控拒 {len(out.get('refused') or [])}）"]
    for one in out.get("restore") or []:
        lines.append(
            f"  - exp:{one['id']}  evidence_kind {one.get('from')!r} → "
            f"{one.get('to')!r}  修复后会审 {one.get('review_verdict')!r}"
            f"（旧判词 {one.get('prior_verdict')!r} 第 {one.get('prior_defect_step')} 项）"
            f"  判词 {one.get('verification')}")
    for one in out.get("land") or []:
        lines.append(
            f"  - exp:{one['id']}  重审 {one.get('review_verdict')!r} 落 V 台账行"
            f"（报告 sha {_text(one.get('report_sha256'))[:12]}…"
            f"，V 行 {_text(one.get('ledger_verification_id')) or '没编号'}）")
    for one in out.get("keep") or []:
        lines.append(f"  ! exp:{one['id']} 保持降档（{one.get('code')}）：{one.get('why')}")
    for one in out.get("refused") or []:
        lines.append(f"  ! exp:{one['id']} 受控拒（{one.get('code')}）：{one.get('why')}")
    for one in out.get("retired") or []:
        lines.append(f"  = exp:{one['id']} 已作废，不在恢复面")
    for one in out.get("already") or []:
        lines.append(f"  = exp:{one['id']} {one.get('why')}")
    if out.get("snapshot"):
        lines.append(f"  写入前快照：{out['snapshot']}")
    if out.get("ledger"):
        lines.append(f"  恢复账：{out['ledger']}（已追加一行）")
    for one in out.get("problems") or []:
        lines.append(f"  ! {one}")
    return lines
