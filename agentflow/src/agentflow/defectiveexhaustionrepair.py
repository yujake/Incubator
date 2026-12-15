# -*- coding: utf-8 -*-
"""存量修复：把 V 判「有毛病」的穷举证明行如实降档为 cross_check。

## 现场（2026-12-14，`projects/my-research-4` 只读取证）

28 条仍活着的穷举证明行，V 已逐条会审并判「有毛病」（verdict 有毛病，附 defect_step），
`exhaustion_backing` 全部读成 `state=defective`。按业主口径，这些行应如实降档
（`evidence_kind → cross_check`），不再声称 proof。

E 的专用写口 `verify.void_experiment` 对这批老行 0/28 成功：归属判据
（`rowscope.write_refusal`）只看 `owner_instance_code`，而这批行里有一部分没有实例码
（老行只有动作记录 `owner_task` 或展示名），另一部分的实例码也不是 E2 这一支的。
判据本身是对的（它在防「改别人的行」），所以不在这里放宽它。

## 这一步是谁做的

这不是 E 改，也不是 M 改，是框架按 V 的判词把存量缺陷落实成降档：

- 判词来源是 V 的台账，判据只有一处：`numericproof.exhaustion_backing` 读成
  `state=defective` 且那一签的 verdict 就是「有毛病」；
- 不改 `owner_instance_code`（修复器已判 `no_code` / `unrepairable` 的那批不补）；
- 不碰没有「有毛病」判词的行（V 签「成立」/ 没审过 / 签的是旧版 / 没查成）——
  这些行逐条进 `refused` 并写清为什么不降；
- 已作废的行进 `retired`：它们不再是证据，不再欠会审，这一步不动它们。

## 处置面

| 档 | 条件 | 动作 |
|---|---|---|
| `downgrade` | E 的穷举证明族、`evidence_kind=proof`、仍活着、V 的 verdict 是「有毛病」 | 把 `evidence_kind` 改成 cross_check，并在 `observations.evidence_downgrade` 留痕 |
| `already` | 同一族但 `evidence_kind` 已经不是 proof | 不写（幂等；保留原留痕） |
| `retired` | 已作废（`status=voided` 或 `voided_by` 非空） | 不写（不再是证据） |
| `refused` | 没有 V 的「有毛病」判词（含 signed / unsigned / stale / unchecked） | 不写，写明理由 |

留痕每行带：谁判的（`judged_by=V`）、哪一行判词（`verification` 路径#签号）、
`verdict` 与 `defect_step`、改前 / 改后档位、何时、那条框架命令。

## 三条纪律

1. 缺省 dry-run：只读，一个字节都不写；
2. `--apply` 先快照整份 `data/experiments.json`，再一个事务改完；写后逐行回读
   （目标行档位与留痕、其余行逐字未动、整表校验），账追加一行；
3. 判不了就不降：V 台账没查成、或判词不是「有毛病」，一律 `refused`，不拿
   `signed_by` 自述或别的读数替代。

落点：`agentflow repair --downgrade-defective-exhaustion [--apply] [--json]`。
"""
from __future__ import annotations

import hashlib
import json
import uuid
from pathlib import Path
from typing import Any, Mapping, Sequence

from . import numericproof as _NP
from . import schema as S

#: 修复账（工作区自己的账，不是表）：每跑一次 `--apply` 追加一行 JSON。
_REPAIR_LEDGER_REL = "data/repair-defective-exhaustion.jsonl"
#: 写入前快照的落点。
_REPAIR_SNAPSHOT_DIR = "data/repairs/defective-exhaustion"
#: 恢复那一笔的快照与账（与降档账分开，复算时才知道每一笔是谁写的）。
_RESTORE_SNAPSHOT_DIR = "data/repairs/restore-defective-exhaustion"
_RESTORE_LEDGER_REL = "data/repair-restore-defective-exhaustion.jsonl"
#: 报告重落那一笔（2026-12-15）：旧行没有 owner_instance_code、E 的 table.update 按
#: 既有归属判据被拒 ⇒ 这条维护命令给「E 那一支 + 有 V 负判」的行把报告 sha/bytes
#: 重落成盘上当前那一份（写前快照、留痕、受控拒）。
_RELINK_SNAPSHOT_DIR = "data/repairs/relink-exhaustion-report"
_RELINK_LEDGER_REL = "data/repair-relink-exhaustion-report.jsonl"
_RELINK_COMMAND = "repair --relink-exhaustion-report"
#: 重落的处置档。
_PLAN_RELINK = "relink"

#: V 的否定判词（`schema.REVIEW_VERDICTS` 里与「成立」并列的那一档）。
_DEFECT_VERDICT = "有毛病"
#: 这一行降成哪一档（`numericproof.SUPPORTED_ONLY_KIND`，即「有数值实验支持」）。
_DOWNGRADE_TO = _NP.SUPPORTED_ONLY_KIND

#: 逐行处置档。
_PLAN_DOWNGRADE = "downgrade"
_PLAN_ALREADY = "already"
_PLAN_RETIRED = "retired"
_PLAN_REFUSED = "refused"
#: 恢复那一笔（`--restore-defective-exhaustion`）的处置档。
_PLAN_RESTORE = "restore"
#: 已经是 proof、但复审判定还没有落到 V 台账行的那一档（2026-12-15 补）。
_PLAN_LAND = "land"
_PLAN_KEEP = "keep"
_RESTORE_COMMAND = "repair --restore-defective-exhaustion"
_DOWNGRADE_COMMAND = "repair --downgrade-defective-exhaustion"
#: 重审跑的是哪一份判据（写进 V 台账行的 provenance）。
_REVIEW_CRITERION = "exhaustionreport.review"

#: 行上留痕的键（只加在 `observations` 里，不改 schema）。
_TRAIL_KEY = "evidence_downgrade"


def _text(value: Any) -> str:
    """把任意值读成字符串（None 读成空串，不编一个值）。"""
    return "" if value is None else str(value)


def _sha256_file(path: Path) -> str:
    """文件内容的 sha256（与 `verify.code_hash` 同一把尺）。"""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _is_exhaustion_family(row: Mapping[str, Any]) -> bool:
    """这一行是不是 E 穷举证明族（不读 `evidence_kind`，以便认出已降档的行）。

    与 `numericproof.is_exhaustion_proof` 的差别只有一条：这里不看
    `evidence_kind == "proof"`，因为已降档的行还要能进 `already` 一档（幂等）。
    """
    if not _NP.is_calculation(row.get("method")):
        return False
    sig = _NP.signature_of(row)
    authors = sig.get(_NP.PROOF_AUTHORS_KEY)
    if not isinstance(authors, (list, tuple)):
        return False
    if _NP.NUMERIC_AUTHOR not in [str(a) for a in authors]:
        return False
    return str(sig.get("proof_reason") or "") in _NP.PROOF_REASONS


def _verdict_allows_downgrade(got: Mapping[str, Any]) -> bool:
    """V 的判词唯一准入判据：`state=defective` 且 verdict 就是「有毛病」。

    判据的落脚点是 `numericproof.exhaustion_backing`（读 V 台账，唯一判据）。
    只判 `state=defective` 还不够：`exhaustion_backing` 在「V 判了成立但那一签
    签不住」时也落 `defective`，而那不是「有毛病」的判词，不许借它降档。
    """
    return (str(got.get("state") or "") == _NP.EXHAUSTION_BACKING_DEFECTIVE
            and str(got.get("verdict") or "") == _DEFECT_VERDICT)


def _refusal_why(got: Mapping[str, Any]) -> str:
    """没有「有毛病」判词时的一句拒信（说清是哪一档，不折成一句话糊过去）。"""
    state = str(got.get("state") or _NP.EXHAUSTION_BACKING_UNCHECKED)
    verdict = str(got.get("verdict") or "")
    if state == _NP.EXHAUSTION_BACKING_SIGNED:
        return f"V 签的是「成立」（state=signed）⇒ 不是「有毛病」，不许降档"
    if state == _NP.EXHAUSTION_BACKING_UNSIGNED:
        return "V 没有对这份报告判「有毛病」（state=unsigned，从没审过）⇒ 不许降档"
    if state == _NP.EXHAUSTION_BACKING_STALE:
        detail = str(got.get("why") or "").strip()
        return ("不是「有毛病」的判词（state=stale）⇒ 不许降档"
                + (f"（{detail}）" if detail else "（签的是旧版或行/盘材料不一致）"))
    if state == _NP.EXHAUSTION_BACKING_UNCHECKED:
        return "V 台账没查成（state=unchecked）⇒ 判不了有没有「有毛病」判词，不许降档"
    if state == _NP.EXHAUSTION_BACKING_DEFECTIVE:
        return (f"V 的判词是 {verdict!r}，不是「有毛病」"
                "（state=defective 只说那一签签不住）⇒ 不许降档")
    return f"没有「有毛病」判词（state={state!r}, verdict={verdict!r}）⇒ 不许降档"


def _plan(rows: Sequence[Mapping[str, Any]], *, root: Any,
          statements: Sequence[Mapping[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """逐行算处置（只读；判定在本模块的最上面那张表里）。

    2026-12-15：降档前也先跑一次修复后的机械会审（不再只问旧台账）。重审判「成立」
    的假阳性不再降档，改成把这次判定落成 V 台账行（`_PLAN_LAND`）；仍判「有毛病」的
    照旧降档，同样把这次重审判词落成一条带 provenance 的 V 台账行。
    """
    from . import exhaustionreport as _ER

    out: dict[str, list[dict[str, Any]]] = {
        _PLAN_DOWNGRADE: [], _PLAN_LAND: [], _PLAN_ALREADY: [],
        _PLAN_RETIRED: [], _PLAN_REFUSED: []}
    for row in rows:
        if not _is_exhaustion_family(row):
            continue
        eid = _text(row.get("experiment_id"))
        kind = _text(row.get("evidence_kind"))
        if kind != "proof":
            out[_PLAN_ALREADY].append({
                "id": eid, "status": _PLAN_ALREADY, "from": kind, "to": "",
                "why": (f"`evidence_kind` 已经是 {kind!r}（不是 proof）"
                        "⇒ 不在降档面（幂等）")})
            continue
        facts = _ER.report_facts(row)
        landed = _landed_by_this_command(
            Path(str(root)), report_sha=_text(facts.get("sha256")),
            command=_DOWNGRADE_COMMAND, verdict="成立")
        if not landed.get("checked"):
            out[_PLAN_REFUSED].append({
                "id": eid, "status": _PLAN_REFUSED, "code": "ledger_unreadable",
                "why": ("判不了这份报告有没有被本命令判过成立："
                        + _text(landed.get("why")))})
            continue
        if landed.get("found"):
            out[_PLAN_ALREADY].append({
                "id": eid, "status": _PLAN_ALREADY, "from": kind, "to": "",
                "why": "本命令已经在这份报告上把重审判成「成立」并落了 V 台账行（幂等）"})
            continue
        got = _NP.exhaustion_backing(row, root=root, statements=statements)
        state = _text(got.get("state"))
        verdict = _text(got.get("verdict"))
        base = {
            "id": eid, "state": state, "verdict": verdict,
            "defect_step": got.get("defect_step"),
            "verification": _text(got.get("ledger")),
            "report_path": _text(got.get("report_path")),
            "report_sha256": _text(got.get("report_sha256")),
            "why": _text(got.get("why")),
            "owner_task": _text(row.get("owner_task")),
            "owner_instance_code": _text(row.get("owner_instance_code")),
        }
        if S.experiment_is_voided(row):
            out[_PLAN_RETIRED].append({
                **base, "status": _PLAN_RETIRED,
                "why": "这一行已作废（不再是证据）⇒ 不降档；判词仍记在这里供追溯"})
            continue
        if _verdict_allows_downgrade(got):
            info = _manuscript_body_for_review(Path(str(root)), row)
            if not info.get("ok"):
                out[_PLAN_REFUSED].append({
                    **base, "status": _PLAN_REFUSED,
                    "code": "review_manuscript_unreadable",
                    "why": ("旧台账说「有毛病」，但修复后的会审读不到签稿："
                            + _text(info.get("why")))})
                continue
            reviewed = _ER.review(workspace_root=root,
                                  statement={"proof_text": info["body"]},
                                  experiments=rows, experiment_row=row)
            if not reviewed.get("checked"):
                out[_PLAN_REFUSED].append({
                    **base, "status": _PLAN_REFUSED,
                    "code": "review_material_mismatch",
                    "why": ("修复后的会审没查成/材料不一致："
                            + _text(reviewed.get("why")))})
                continue
            one = {**base, "proof_manuscript_path": _text(info.get("path")),
                   "proof_sha256": _text(info.get("proof_sha256")),
                   "review_verdict": _text(reviewed.get("verdict")),
                   "review_step": (reviewed.get("defect_step")
                                   if isinstance(reviewed.get("defect_step"), int) else None),
                   "review_why": _text(reviewed.get("why"))}
            if _text(reviewed.get("verdict")) == _ER.VERDICT_OK:
                out[_PLAN_LAND].append({
                    **one, "status": _PLAN_LAND, "from": "proof", "to": "proof",
                    "why": "修复后的会审改判「成立」（不再降档）⇒ 把这次判定落成 V 台账行"})
                continue
            out[_PLAN_DOWNGRADE].append({
                **one, "status": _PLAN_DOWNGRADE, "from": "proof",
                "to": _DOWNGRADE_TO,
                "why": ("修复后的会审仍判「有毛病」⇒ 按新判词降档，"
                        "并把这次重审判词落成 V 台账行")})
            continue
        out[_PLAN_REFUSED].append({
            **base, "status": _PLAN_REFUSED, "code": "no_v_defect_verdict",
            "why": _refusal_why(got)})
    return out


def _downgraded_row(row: Mapping[str, Any], one: Mapping[str, Any],
                    at: str) -> dict[str, Any]:
    """一行降档后的形状：只改 `evidence_kind`，并在 observations 里留痕。"""
    new = dict(row)
    obs = dict(row.get("observations") or {})
    obs[_TRAIL_KEY] = {
        "by": "framework",
        "command": "repair --downgrade-defective-exhaustion",
        "at": at,
        "from": _text(row.get("evidence_kind")),
        "to": _text(one.get("to")),
        "judged_by": "V",
        "verdict": _text(one.get("verdict")),
        "defect_step": one.get("defect_step"),
        "verification": _text(one.get("verification")),
        "report_path": _text(one.get("report_path")),
        "report_sha256": _text(one.get("report_sha256")),
        "why": _text(one.get("why")),
    }
    new["evidence_kind"] = _text(one.get("to"))
    new["observations"] = obs
    return new


def _trail_matches(row: Mapping[str, Any], one: Mapping[str, Any]) -> bool:
    """回读判据：这一行真的降到了目标档、留痕指的就是同一行判词。"""
    if _text(row.get("evidence_kind")) != _text(one.get("to")):
        return False
    obs = row.get("observations")
    trail = obs.get(_TRAIL_KEY) if isinstance(obs, Mapping) else None
    if not isinstance(trail, Mapping):
        return False
    return (str(trail.get("judged_by") or "") == "V"
            and str(trail.get("verification") or "") == _text(one.get("verification"))
            and str(trail.get("to") or "") == _text(one.get("to")))


def _snapshot(workspace: Path,
              snapshot_dir: str = _REPAIR_SNAPSHOT_DIR) -> tuple[str, str]:
    """写入前快照整份 `data/experiments.json`；快照失败就抛（宁可这一趟不写）。"""
    src = workspace / "data" / "experiments.json"
    stamp = S.now_iso().replace(":", "").replace("+", "_")
    dest = workspace / snapshot_dir / f"{stamp}-experiments.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    payload = src.read_bytes()
    dest.write_bytes(payload)
    want = hashlib.sha256(payload).hexdigest()
    if _sha256_file(dest) != want:
        raise ValueError(f"快照写完回读不一致：{dest}（这一趟不写盘）")
    return dest.relative_to(workspace).as_posix(), want


def _append_ledger(workspace: Path, entry: Mapping[str, Any],
                   rel: str = _REPAIR_LEDGER_REL) -> str:
    """把这一趟的修复账追加一行（JSONL；换行固定 `\\n`）。"""
    path = workspace / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(dict(entry), ensure_ascii=False, sort_keys=True,
                            default=str) + "\n")
    return rel


def repair_defective_exhaustion(root: str | Path, store: Any, *,
                                apply: bool = False) -> dict[str, Any]:
    """`repair --downgrade-defective-exhaustion` 的实现体（缺省 dry-run）。

    读：`experiments` 整表、`statements`（认号用）、V 的 `verifications/` 台账（只读）。
    写：`--apply` 时先快照整份 `data/experiments.json`，再一个事务只改
    `_plan` 判 `downgrade` 的行（V 判有毛病且仍活着的穷举证明行）；写后逐行回读
    （目标行档位与留痕、其余行一格未动、整表校验），账追加一行。
    幂等：再跑一次 `changes` 为 0（已降档的行记 `already`）。
    """
    workspace = Path(str(root or "")).expanduser().resolve()
    out: dict[str, Any] = {
        "checked": False, "applied": False, "root": str(workspace),
        "scanned": 0, "measured": 0, "changes": 0,
        "downgrade": [], "land": [], "already": [], "retired": [], "refused": [],
        "snapshot": "", "snapshot_sha256": "", "ledger": "",
        "written": [], "landed": [], "unmoved": [], "unexpected": [],
        "problems": [], "why": "",
    }
    try:
        rows = [dict(r) for r in store.rows("experiments")]
    except Exception as exc:  # noqa: BLE001 —— 读不出来要说出口，不许折成「没有可降的」
        out["why"] = f"`experiments` 读不出来（{type(exc).__name__}: {exc}）⇒ 没查成"
        return out
    out["scanned"] = len(rows)
    try:
        statements = [dict(r) for r in store.rows("statements")]
    except Exception as exc:  # noqa: BLE001 —— 认号读不到是「没查成」，不是「没有判词」
        out["why"] = f"`statements` 读不出来（{type(exc).__name__}: {exc}）⇒ 没查成"
        return out
    try:
        plan = _plan(rows, root=workspace, statements=statements)
    except Exception as exc:  # noqa: BLE001 —— V 台账查判词的异常不许折成「没有判词」
        out["why"] = f"读 V 判词时出错（{type(exc).__name__}: {exc}）⇒ 没查成"
        return out
    out.update(checked=True, downgrade=plan[_PLAN_DOWNGRADE],
               land=plan[_PLAN_LAND], already=plan[_PLAN_ALREADY],
               retired=plan[_PLAN_RETIRED], refused=plan[_PLAN_REFUSED])
    out["measured"] = sum(len(plan[key]) for key in
                          (_PLAN_DOWNGRADE, _PLAN_LAND, _PLAN_ALREADY,
                           _PLAN_RETIRED, _PLAN_REFUSED))
    out["changes"] = len(plan[_PLAN_DOWNGRADE]) + len(plan[_PLAN_LAND])
    changes = {one["id"]: one for one in plan[_PLAN_DOWNGRADE]}
    all_changes = {**changes, **{one["id"]: one for one in plan[_PLAN_LAND]}}
    if not (apply and all_changes):
        return out

    at = S.now_iso()
    would: list[dict[str, Any]] = []
    for row in rows:
        one = changes.get(_text(row.get("experiment_id")))
        would.append(_downgraded_row(row, one, at) if one is not None else dict(row))
    try:
        S.validate_table("experiments",
                         {"schema_version": S.SCHEMA_VERSION, "rows": would})
    except ValueError as exc:
        return {**out, "checked": False,
                "why": f"降档后仍有行过不了整表校验 ⇒ 这一趟一个字节都没写：{exc}"}
    try:
        snapshot, before_sha = _snapshot(workspace)
    except (OSError, ValueError) as exc:
        return {**out, "problems": [f"快照没落成 ⇒ 这一趟不写盘（{exc}）"]}
    out["snapshot"], out["snapshot_sha256"] = snapshot, before_sha

    # 2026-12-15：降档 / 改判的判词先落成 V 台账行（provenance 带命令 / 重跑的判据 /
    # 原判词行；仍判有毛病的那一档也有这一行）。写不成就不改行。
    from . import exhaustionreport as _ER
    from . import verifications as _VR

    current = {_text(r.get("experiment_id")): dict(r) for r in rows}
    for bucket, expect in ((out["downgrade"], _ER.VERDICT_BAD),
                           (out["land"], _ER.VERDICT_OK)):
        for one in bucket:
            eid = _text(one["id"])
            row = current.get(eid)
            if not row:
                return {**out, "applied": False,
                        "problems": [f"写 V 台账行时找不到 exp:{eid}（这一趟不写盘）"]}
            info = _manuscript_body_for_review(workspace, row)
            if not info.get("ok"):
                return {**out, "applied": False,
                        "problems": [f"exp:{eid} 的签稿读不出来（{info.get('why')}）"
                                     " ⇒ 重审判定没落成 V 台账行，这一趟不写盘"]}
            reviewed = _ER.review(workspace_root=workspace,
                                  statement={"proof_text": info["body"]},
                                  experiments=rows, experiment_row=row)
            if (not reviewed.get("checked")
                    or _text(reviewed.get("verdict")) != expect):
                return {**out, "applied": False,
                        "problems": [f"exp:{eid} 的重审这期间变了（现在 "
                                     f"{reviewed.get('verdict')!r} / "
                                     f"{reviewed.get('why')!r}；计划是 {expect!r}）"
                                     " ⇒ 这一趟不写盘"]}
            landed = _land_review_verdict(
                workspace, row=row, info=info, reviewed=reviewed,
                command=_DOWNGRADE_COMMAND, at=at)
            if not landed.get("ok"):
                return {**out, "applied": False,
                        "problems": [f"exp:{eid} 的 V 台账行没落成：{landed.get('why')}"
                                     " ⇒ 这一趟不写盘"]}
            new_row = dict(landed.get("row") or {})
            if landed.get("landed"):
                out["landed"].append(eid)
            key = _VR.pending_ledger_key(new_row, str(workspace)) if new_row else ""
            anchor = (f"{_VR.VERIFICATIONS_DIR}/{_VR.PENDING_DIR_NAME}/{key}.jsonl#"
                      f"{new_row.get('verification_id') or ''}") if key else ""
            if anchor:
                one["verification"] = anchor
            if expect == _ER.VERDICT_BAD:
                one["verdict"] = _text(reviewed.get("verdict"))
                if isinstance(reviewed.get("defect_step"), int):
                    one["defect_step"] = reviewed.get("defect_step")

    moved: list[str] = []
    try:
        with store.tx("experiments", actor="repair",
                      note="repair.downgrade-defective-exhaustion") as tx:
            live = {_text(r.get("experiment_id")): dict(r)
                    for r in tx.rows("experiments")}
            for one in out["downgrade"]:
                eid = _text(one["id"])
                row = live.get(eid)
                if not row:
                    raise ValueError(f"事务里找不到 exp:{eid}（这一趟不写盘）")
                if _text(row.get("evidence_kind")) != "proof":
                    raise ValueError(
                        f"exp:{eid} 的 evidence_kind 在这期间变成了 "
                        f"{row.get('evidence_kind')!r}（计划里是 'proof'）⇒ 这一趟不写盘")
                got = _NP.exhaustion_backing(row, root=workspace, statements=statements)
                if (not _verdict_allows_downgrade(got)
                        or _text(got.get("report_sha256"))
                        != _text(one.get("report_sha256"))):
                    raise ValueError(
                        f"exp:{eid} 的 V 判词/对象在这期间变了（计划时 "
                        f"{one.get('verification')!r}，现在 {got.get('ledger')!r}）"
                        "⇒ 这一趟不写盘")
                updated = _downgraded_row(row, one, at)
                S.row_from_dict("experiments", updated).validate()
                tx.upsert("experiments", updated,
                          note=f"repair.downgrade-defective-exhaustion:{eid}")
                moved.append(eid)
    except Exception as exc:  # noqa: BLE001 —— 写失败要说出口，快照还在
        return {**out, "applied": False,
                "problems": [f"写盘失败（{type(exc).__name__}: {exc}）；"
                             f"快照在 {snapshot}"]}

    before = {_text(r.get("experiment_id")): dict(r) for r in rows}
    after = {_text(r.get("experiment_id")): dict(r) for r in store.rows("experiments")}
    unmoved = [eid for eid, one in changes.items()
               if eid not in after or not _trail_matches(after.get(eid) or {}, one)]
    unexpected = [eid for eid in sorted(set(before) | set(after))
                  if eid not in all_changes and before.get(eid) != after.get(eid)]
    out["applied"] = True
    out["written"] = [eid for eid in moved if eid not in unmoved]
    out["unmoved"] = unmoved
    out["unexpected"] = unexpected
    if unmoved:
        out["problems"].append(
            f"这些行写完回读还不是目标档位 / 留痕不齐：{unmoved}（快照在 {snapshot}）")
    if unexpected:
        out["problems"].append(
            f"这些不在计划里的行被改动了：{unexpected}（快照在 {snapshot}）")
    if not unmoved and not unexpected:
        out["ledger"] = _append_ledger(workspace, {
            "at": S.now_iso(), "command": "repair --downgrade-defective-exhaustion",
            "snapshot": snapshot, "snapshot_sha256": before_sha,
            "after_sha256": _sha256_file(workspace / "data" / "experiments.json"),
            "downgraded": [{
                "id": _text(one["id"]), "from": _text(one.get("from")),
                "to": _text(one.get("to")), "judged_by": "V",
                "verdict": _text(one.get("verdict")),
                "defect_step": one.get("defect_step"),
                "verification": _text(one.get("verification")),
                "report_sha256": _text(one.get("report_sha256")),
            } for one in out["downgrade"]],
            "land": [{
                "id": _text(one["id"]),
                "review_verdict": _text(one.get("review_verdict")),
                "report_sha256": _text(one.get("report_sha256")),
                "verification": _text(one.get("verification")),
            } for one in out["land"]],
            "landed": list(out["landed"]),
            "refused": [{"id": _text(one["id"]), "state": _text(one.get("state")),
                         "why": _text(one.get("why"))}
                        for one in out["refused"]],
            "retired": [_text(one["id"]) for one in out["retired"]],
            "already": [_text(one["id"]) for one in out["already"]],
        })
    return out


def repair_defective_exhaustion_lines(out: Mapping[str, Any]) -> list[str]:
    """`repair --downgrade-defective-exhaustion` 的人读读数（判定全在实现体里）。"""
    if not out.get("checked"):
        lines = ["[downgrade-defective-exhaustion] 没查成（一个字节都没写）："]
        lines += [f"  - {one}" for one in (out.get("problems") or [])]
        if out.get("why"):
            lines.append(f"  - {out['why']}")
        return lines
    head = ("[downgrade-defective-exhaustion] 已写盘" if out.get("applied")
            else "[downgrade-defective-exhaustion] 试运行（没有写盘）")
    lines = [f"{head}：扫 experiments {out.get('scanned', 0)} 行（E 穷举证明族 "
             f"{out.get('measured', 0)} 行）；V 判「有毛病」且仍活着、待降档 "
             f"{out.get('changes', 0)} 行（已降档 {len(out.get('already') or [])} / "
             f"已作废 {len(out.get('retired') or [])} / 受控拒 "
             f"{len(out.get('refused') or [])}）"]
    for one in out.get("downgrade") or []:
        lines.append(
            f"  - exp:{one['id']}  evidence_kind {one.get('from')!r} → "
            f"{one.get('to')!r}  V 判 {one.get('verdict')!r}"
            f"（第 {one.get('defect_step')} 步）  判词 {one.get('verification')}"
            f"  owner_task={one.get('owner_task') or '（空）'}"
            f" / owner_instance_code={one.get('owner_instance_code') or '（空）'}")
        if one.get("why"):
            lines.append(f"      V 的原话：{one['why']}")
    for one in out.get("land") or []:
        lines.append(
            f"  - exp:{one['id']}  修复后会审改判 {one.get('review_verdict')!r}"
            f" ⇒ 不降档，落 V 台账行 {one.get('verification')}")
    for one in out.get("refused") or []:
        lines.append(f"  ! exp:{one['id']} 受控拒（{one.get('code')}）：{one.get('why')}")
    for one in out.get("retired") or []:
        lines.append(f"  = exp:{one['id']} 已作废，不降档（V 判 {one.get('verdict')!r}）")
    for one in out.get("already") or []:
        lines.append(f"  = exp:{one['id']} 已经降过（现档 {one.get('from')!r}），不重复写")
    if out.get("snapshot"):
        lines.append(f"  写入前快照：{out['snapshot']}")
    if out.get("ledger"):
        lines.append(f"  修复账：{out['ledger']}（已追加一行）")
    for one in out.get("problems") or []:
        lines.append(f"  ! {one}")
    return lines


# ---------------------------------------------------------------- 恢复被误降的行

def _downgrade_trail(row: Mapping[str, Any]) -> dict[str, Any]:
    """行上的降档留痕（没有 ⇒ 空 dict）。"""
    obs = row.get("observations")
    trail = obs.get(_TRAIL_KEY) if isinstance(obs, Mapping) else None
    return dict(trail) if isinstance(trail, Mapping) else {}


def _manuscript_body_for_review(root: Path,
                                row: Mapping[str, Any]) -> dict[str, Any]:
    """取 V 签的那一份正文（稿的 `## 证明`），并核它是不是行上记的那一版。"""
    from . import depsection as _DS
    from . import proofregistry as _PR
    out = {"ok": False, "body": "", "path": "", "proof_sha256": "", "why": ""}
    obs = row.get("observations")
    pm = obs.get("proof_manuscript") if isinstance(obs, Mapping) else None
    if not isinstance(pm, Mapping):
        out["why"] = "行上没有 proof_manuscript 指针 ⇒ 没有可复审的签稿"
        return out
    rel = _text(pm.get("path"))
    out["path"] = rel
    if not rel:
        out["why"] = "proof_manuscript 没有 path ⇒ 没有可复审的签稿"
        return out
    got = _DS.read_proof_body(root, rel)
    if not got.get("checked") or str(got.get("state") or "") != "present":
        out["why"] = f"签稿 {rel} 的 `## 证明` 读不到（{got.get('why') or got.get('state')}）"
        return out
    body = _text(got.get("body")).strip("\n")
    if not body.strip():
        out["why"] = f"签稿 {rel} 的 `## 证明` 是空的"
        return out
    current = _PR.proof_sha(body)
    out["proof_sha256"] = current
    recorded = _text(pm.get("proof_sha256")).strip().lower()
    if recorded and recorded != current.lower():
        out["why"] = (f"签稿 {rel} 的 `## 证明` 与行上记录的不是同一版（行上 "
                      f"{recorded[:12]}…，现在 {current[:12]}…）⇒ 材料不一致，不自动恢复")
        return out
    out.update(ok=True, body=body)
    return out


def _landed_by_this_command(root: Path, *, report_sha: str,
                            command: str = _RESTORE_COMMAND,
                            verdict: str = "成立") -> dict[str, Any]:
    """V 台账里有没有本命令为这份报告落的这一档判词行（provenance 可追溯）。"""
    from . import verifications as _VR

    out: dict[str, Any] = {"checked": False, "found": False, "row": {}, "why": ""}
    want_verdict = _text(verdict)
    want = str(report_sha or "").strip().lower()
    if not want:
        out["why"] = "没有报告 sha ⇒ 认不出是哪一份报告"
        return out
    try:
        rows, problems = _VR.pending_rows(root)
    except Exception as exc:  # noqa: BLE001 —— 读不成是「没查成」
        out["why"] = f"pending 台账读不出来（{type(exc).__name__}: {exc}）"
        return out
    if problems:
        out["why"] = f"pending 台账有坏行（{'；'.join(str(p) for p in problems[:2])}）"
        return out
    out["checked"] = True
    for row in rows:
        prov = row.get("provenance")
        if not isinstance(prov, Mapping):
            continue
        if str(prov.get("command") or "") != str(command or ""):
            continue
        if str(row.get("verdict") or "") != want_verdict:
            continue
        if str(row.get("object_sha256") or "").strip().lower() != want:
            continue
        if str(prov.get("report_sha256") or "").strip().lower() != want:
            continue
        out.update(found=True, row=dict(row),
                   why=(f"本命令已为报告 sha {want[:12]}… 落过一行 V 成立判词"
                        f"（{row.get('verification_id') or '没编号'}）"))
        return out
    out["why"] = f"本命令还没有为报告 sha {want[:12]}… 落过 V 成立判词"
    return out


def _mechanical_judgment(reviewed: Mapping[str, Any], *,
                         command: str) -> dict[str, Any]:
    """机械会审的读数 ⇒ V 台账行的 secretary_judge（与 V 穷举支同一形态）。"""
    from . import exhaustionreport as _ER

    word = _text(reviewed.get("verdict"))
    axis = ("clean" if word == _ER.VERDICT_OK
            else ("fault" if word == _ER.VERDICT_BAD else ""))
    return {"checked": bool(axis), "axis": axis, "decision": word,
            "reason": _text(reviewed.get("why") or reviewed.get("reason")),
            "basis": [f"exhaustion_report={word}", f"command={command}"],
            "source": "exhaustion_report",
            "defect_step": reviewed.get("defect_step")}


def _land_review_verdict(root: Path, *, row: Mapping[str, Any],
                         info: Mapping[str, Any], reviewed: Mapping[str, Any],
                         command: str, at: str) -> dict[str, Any]:
    """把一次「成立」的重审判定写成一条可追溯的 V 台账行（幂等）。"""
    from . import exhaustionreport as _ER
    from . import reviewplan as _RP
    from . import verifications as _VR

    out: dict[str, Any] = {"landed": False, "ok": False, "row": {}, "why": ""}
    facts = _ER.report_facts(row)
    report_path = _text(facts.get("path")).replace("\\", "/")
    report_sha = _text(facts.get("sha256")).strip().lower()
    if not report_path or not report_sha:
        out["why"] = "行上没有 ②③ 报告指针 ⇒ 没有可签的对象，不写 V 台账行"
        return out
    verdict = _ER.verdict_of(reviewed)
    word = _text(verdict.get("verdict"))
    if word not in (_ER.VERDICT_OK, _ER.VERDICT_BAD):
        out["why"] = f"这次重审不是两态结论（读到 {word!r}）⇒ 不写 V 台账行"
        return out
    existing = _landed_by_this_command(
        root, report_sha=report_sha, command=command, verdict=word)
    if not existing.get("checked"):
        out["why"] = _text(existing.get("why")) or "pending 台账读不出来"
        return out
    if existing.get("found"):
        out.update(ok=True, row=dict(existing.get("row") or {}),
                   why=_text(existing.get("why")))
        return out
    trail = _downgrade_trail(row)
    provenance = {
        "by": "framework",
        "command": command,
        "criterion": _REVIEW_CRITERION,
        "experiment_id": _text(row.get("experiment_id")),
        "report_path": report_path,
        "report_sha256": report_sha,
        "proof_manuscript_path": _text(info.get("path")),
        "proof_sha256": _text(info.get("proof_sha256")),
        "prior_verdict": _text(trail.get("verdict")),
        "prior_verification": _text(trail.get("verification")),
        "review_verdict": _text(reviewed.get("verdict")),
        "at": at,
    }
    try:
        new = _VR.record_pending_sign(
            str(root), proof_text=_text(info.get("body")),
            verdict=verdict, verifier="V",
            object_sha256=report_sha, object_path=report_path,
            manuscript=_text(info.get("path")),
            producer_path=_text(info.get("path")),
            secretary_judge=_mechanical_judgment(reviewed, command=command),
            review_call=uuid.uuid4().hex[:12], review_pass=1,
            review_scope="single_round",
            review_plan=_RP.plan(_RP.KIND_EXHAUSTION),
            at=at, provenance=provenance)
    except Exception as exc:  # noqa: BLE001 —— 写不进去要说出口，不冒充「已落账」
        out["why"] = (f"V 台账行没写成（{type(exc).__name__}: {exc}）⇒ "
                      "这次重审判定仍在盘上没有落账")
        return out
    out.update(landed=True, ok=True, row=dict(new),
               why=(f"已把重审判定写成 V 台账行 "
                    f"{new.get('verification_id') or '（没编号）'}（provenance 带命令/判据/原判词行）"))
    return out

# ---------------------------------------------------------------- 拆出模块的重导出
#
# restore / relink 两段实现 2026-12-15 拆到独立模块（体量软基线不抬）；调用方仍从
# 本模块取这些名字，行为逐字不变。


def repair_restore_defective_exhaustion(root: str | Path, store: Any, *,
                                        apply: bool = False) -> dict[str, Any]:
    """`repair --restore-defective-exhaustion` 的实现体（缺省 dry-run）。"""
    from . import exhaustionrestorerepair as _R

    return _R.repair_restore_defective_exhaustion(root, store, apply=apply)


def repair_restore_defective_exhaustion_lines(out: Mapping[str, Any]) -> list[str]:
    """`repair --restore-defective-exhaustion` 的人读读数。"""
    from . import exhaustionrestorerepair as _R

    return _R.repair_restore_defective_exhaustion_lines(out)


def repair_relink_exhaustion_report(root: str | Path, store: Any, *,
                                    apply: bool = False) -> dict[str, Any]:
    """`repair --relink-exhaustion-report` 的实现体（缺省 dry-run）。"""
    from . import exhaustionrelinkrepair as _R

    return _R.repair_relink_exhaustion_report(root, store, apply=apply)


def repair_relink_exhaustion_report_lines(out: Mapping[str, Any]) -> list[str]:
    """`repair --relink-exhaustion-report` 的人读读数。"""
    from . import exhaustionrelinkrepair as _R

    return _R.repair_relink_exhaustion_report_lines(out)
