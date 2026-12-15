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
_PLAN_KEEP = "keep"
_RESTORE_COMMAND = "repair --restore-defective-exhaustion"
_DOWNGRADE_COMMAND = "repair --downgrade-defective-exhaustion"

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
    """逐行算处置（只读；判定在本模块的最上面那张表里）。"""
    out: dict[str, list[dict[str, Any]]] = {
        _PLAN_DOWNGRADE: [], _PLAN_ALREADY: [], _PLAN_RETIRED: [], _PLAN_REFUSED: []}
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
            out[_PLAN_DOWNGRADE].append({
                **base, "status": _PLAN_DOWNGRADE, "from": "proof",
                "to": _DOWNGRADE_TO})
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
        "downgrade": [], "already": [], "retired": [], "refused": [],
        "snapshot": "", "snapshot_sha256": "", "ledger": "",
        "written": [], "unmoved": [], "unexpected": [],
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
               already=plan[_PLAN_ALREADY], retired=plan[_PLAN_RETIRED],
               refused=plan[_PLAN_REFUSED])
    out["measured"] = sum(len(plan[key]) for key in
                          (_PLAN_DOWNGRADE, _PLAN_ALREADY, _PLAN_RETIRED, _PLAN_REFUSED))
    out["changes"] = len(plan[_PLAN_DOWNGRADE])
    changes = {one["id"]: one for one in plan[_PLAN_DOWNGRADE]}
    if not (apply and changes):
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
                        or _text(got.get("ledger")) != _text(one.get("verification"))):
                    raise ValueError(
                        f"exp:{eid} 的 V 判词在这期间变了（计划时 "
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
                  if eid not in changes and before.get(eid) != after.get(eid)]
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


def _restore_plan(rows: Sequence[Mapping[str, Any]], root: Path) -> dict[str, list[dict[str, Any]]]:
    """逐行算恢复处置：按修复后的会审结果，假阳性回 proof，真问题留降档。"""
    from . import exhaustionreport as _ER
    plan: dict[str, list[dict[str, Any]]] = {
        _PLAN_RESTORE: [], _PLAN_KEEP: [], _PLAN_ALREADY: [],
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
        base = {
            "id": eid, "from": kind, "owner_task": _text(row.get("owner_task")),
            "owner_instance_code": _text(row.get("owner_instance_code")),
            "verification": _text(trail.get("verification")),
            "prior_verdict": _text(trail.get("verdict")),
            "prior_defect_step": trail.get("defect_step"),
            "report_path": _text(trail.get("report_path")),
            "report_sha256": _text(trail.get("report_sha256")),
        }
        if S.experiment_is_voided(row):
            plan[_PLAN_RETIRED].append({
                **base, "status": _PLAN_RETIRED,
                "why": "这一行已作废（不再是证据）⇒ 不恢复；判词仍记在这里供追溯"})
            continue
        if kind == "proof":
            restored = trail.get("restored")
            plan[_PLAN_ALREADY].append({
                **base, "status": _PLAN_ALREADY,
                "why": ("这一行已经复审恢复成 proof"
                        if isinstance(restored, Mapping) else
                        "这一行已经是 proof（不在降档面）")})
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
        "restore": [], "keep": [], "already": [], "retired": [], "refused": [],
        "snapshot": "", "snapshot_sha256": "", "ledger": "",
        "written": [], "unmoved": [], "unexpected": [],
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
    out.update(checked=True, restore=plan[_PLAN_RESTORE], keep=plan[_PLAN_KEEP],
               already=plan[_PLAN_ALREADY], retired=plan[_PLAN_RETIRED],
               refused=plan[_PLAN_REFUSED])
    out["measured"] = sum(len(plan[key]) for key in (
        _PLAN_RESTORE, _PLAN_KEEP, _PLAN_ALREADY, _PLAN_RETIRED, _PLAN_REFUSED))
    out["changes"] = len(plan[_PLAN_RESTORE])
    changes = {one["id"]: one for one in plan[_PLAN_RESTORE]}
    if not (apply and changes):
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
    unmoved = [eid for eid, one in changes.items()
               if eid not in after or not _restored_trail_matches(after.get(eid) or {}, one)]
    unexpected = [eid for eid in sorted(set(before) | set(after))
                  if eid not in changes and before.get(eid) != after.get(eid)]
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
            } for one in out["restore"]],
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
             f"{out.get('changes', 0)} 行（保持降档 {len(out.get('keep') or [])} / "
             f"已恢复 {len(out.get('already') or [])} / 已作废 "
             f"{len(out.get('retired') or [])} / 受控拒 {len(out.get('refused') or [])}）"]
    for one in out.get("restore") or []:
        lines.append(
            f"  - exp:{one['id']}  evidence_kind {one.get('from')!r} → "
            f"{one.get('to')!r}  修复后会审 {one.get('review_verdict')!r}"
            f"（旧判词 {one.get('prior_verdict')!r} 第 {one.get('prior_defect_step')} 项）"
            f"  判词 {one.get('verification')}")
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