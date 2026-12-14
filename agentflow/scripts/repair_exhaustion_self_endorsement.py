"""存量数据修复：把 E 旧版写下的「V 已签」按盘上真签改正（缺省 dry-run）。

## 治哪一处（2026-12-14，业主裁定「穷举证明找不到签是缺陷」）

旧版写侧 `numericproof.sign_experiment` 给每一条穷举实验行都写
`observations.e_signature.signed_by = "V"` —— 那是"该由谁签"，不是"谁签了"，
而写侧没有 `root` / `store`，结构上不可能校验 V。于是行上出现了 E 自己造的第三方背书。
真机 `projects/my-research-4` 的读数：67 条穷举证明行里 62 条拿不出盖住那一份报告的签，
而 62 条都写着 `signed_by="V"`。

写侧已经收紧（只写 `signer_required="V"` + `review_state="pending_review"`）。
本脚本修存量：逐条问 `numericproof.exhaustion_backing`（读 V 的台账，唯一判据），
按它的结局把那一格改成盘上事实：

| 结局 | 动作 | 改成 |
|---|---|---|
| `signed` | `keep_signed` | 保持 `signed_by="V"`（真签就在盘上），补 `review_state="signed"` |
| `defective` | `mark_defective` | `signed_by=""`、`review_state="defective"` |
| `stale` | `mark_stale` | `signed_by=""`、`review_state="stale"` |
| `unsigned`（活行） | `mark_pending` | `signed_by=""`、`review_state="pending_review"` |
| `unsigned`（作废） | `mark_retired` | `signed_by=""`、`review_state="retired"` |
| `unchecked` | `unrepairable` | 一个字节不动，`why` 说清缺哪条读数 |

"判不了"单列 `unrepairable`：不拿"读不出来"当"改成待审"。

## 三个硬约束

1. 缺省 dry-run：只读、只报计划，盘上一个字节都不写；
2. `--apply` 必须同时给 `--backup-dir`：先把 `data/experiments.json` 与
   `data/events.jsonl` 按字节备份，再动数据；
3. 一笔事务；写后逐条回读（改了哪几行、每格的新值、别的行一个没动、整表校验），
   回读不通过就整笔失败并点名是哪一行。

退出码（与本仓其余门同源的三态）：

- `0` = clean：dry-run 没有待修的行，或 apply 成功且回读通过；
- `1` = requires_action：dry-run 有待修的行（计划在输出里）；
- `2` = unknown：没查成（工作区 / 表文件读不到、JSON 坏了、回读失败）。

`2` 绝不折成 `0`。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path
from typing import Any

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import numericproof as NP  # noqa: E402
from agentflow import schema as S  # noqa: E402
from agentflow.store import Store  # noqa: E402

PROG = "repair_exhaustion_self_endorsement"

#: 备份要带走的文件（表快照 + 事件流：只写快照不写事件，rebuild 会把它复活）。
BACKUP_FILES: tuple[str, ...] = ("experiments.json", "events.jsonl")

EXIT_CLEAN = 0
EXIT_REQUIRES_ACTION = 1
EXIT_UNKNOWN = 2


def _pin_utf8() -> None:
    """钉住 stdout/stderr 的编码（GBK 重定向会把"发现问题"打印成进程失败）。"""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


class UnknownError(RuntimeError):
    """"没查成"：工作区 / 表读不到，或回读不通过。绝不降级成"干净"。"""


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def backup_data(root: Path, dest: Path) -> dict[str, Any]:
    """按字节备份表快照与事件流（复制前后各算一次 sha，证明备份就是原文件）。"""
    dest.mkdir(parents=True, exist_ok=True)
    saved: dict[str, Any] = {}
    for name in BACKUP_FILES:
        src = root / "data" / name
        if not src.exists():
            saved[name] = {"present": False}
            continue
        before = _file_sha256(src)
        shutil.copy2(src, dest / name)
        after = _file_sha256(dest / name)
        saved[name] = {"present": True, "sha256": before, "copy_sha256": after,
                       "identical": before == after}
    return {"dir": str(dest), "files": saved}


def _repaired_row(row: dict[str, Any], *, signed_by: str, review_state: str,
                  at: str, why: str) -> dict[str, Any]:
    """一行修好之后的形状：只改签名格里的两格 + 三个读数格。"""
    out = dict(row)
    obs = dict(row.get("observations") or {})
    sig = dict(obs.get(NP.SIGNATURE_KEY) or {})
    sig["signed_by"] = signed_by
    sig[NP.SIGNER_REQUIRED_KEY] = NP.PROOF_SIGNER
    sig[NP.REVIEW_STATE_KEY] = review_state
    obs[NP.SIGNATURE_KEY] = sig
    obs["self_endorsement_repaired_from"] = "V"
    obs["self_endorsement_repaired_why"] = why
    obs["self_endorsement_repaired_at"] = at
    out["observations"] = obs
    return out


def apply_plan(root: Path, plan: list[dict[str, Any]], *,
               backup_dir: Path | None = None) -> dict[str, Any]:
    """一笔事务把所有可修的行落盘；返回回读读数（不通过就抛 `UnknownError`）。"""
    todo = [p for p in plan if p.get("action") != NP.PLAN_ACTION_UNREPAIRABLE]
    if not todo:
        return {"changed_rows": 0, "changed_ids": [], "rows_after": 0,
                "unrepairable": len(plan), "validate_table": "OK"}
    store = Store(root)
    before = {str(r.get("experiment_id") or ""): dict(r) for r in store.rows("experiments")}
    planned = [str(item["experiment_id"]) for item in todo]
    at = S.now_iso()
    with store.tx("experiments", actor=PROG,
                  note="repair: self-declared V signature -> ledger truth") as tx:
        rows_by_id = {str(r.get("experiment_id") or ""): dict(r)
                      for r in tx.rows("experiments")}
        for item in todo:
            eid = str(item["experiment_id"])
            row = rows_by_id.get(eid)
            if row is None:
                raise UnknownError(f"计划里的实验号 {eid} 在事务里读不到 ⇒ 这一笔没做")
            if item["action"] == NP.PLAN_ACTION_KEEP:
                # 真签就在盘上：这一格本来就对，只补 `review_state` 与三格读数。
                new = _repaired_row(
                    row, signed_by=str(NP.PROOF_SIGNER),
                    review_state=NP.REVIEW_SIGNED, at=at,
                    why=(f"盘上有一签盖住这一份并判「成立」（{item.get('ledger') or '台账'}）"))
            else:
                new = _repaired_row(
                    row, signed_by="", review_state=str(item.get("new_review_state") or ""),
                    at=at, why=str(item.get("why") or ""))
            tx.upsert("experiments", new, note=f"repair:self-endorsement:{eid}")
    return read_back(root, before=before, planned=planned, plan=plan,
                     backup_dir=backup_dir)


def read_back(root: Path, *, before: dict[str, dict[str, Any]],
              planned: list[str], plan: list[dict[str, Any]],
              backup_dir: Path | None = None) -> dict[str, Any]:
    """写后逐条回读：那两格真的按计划变了、别的行一个没动、整表校验通过。"""
    fresh = Store(root)
    after_rows = [dict(r) for r in fresh.rows("experiments")]
    after = {str(r.get("experiment_id") or ""): r for r in after_rows}
    problems: list[str] = []
    if set(after) != set(before):
        problems.append(
            f"行集合变了：写前 {len(before)} 行、写后 {len(after)} 行"
            f"（多 {sorted(set(after) - set(before))}、少 {sorted(set(before) - set(after))}）")
    changed = sorted(eid for eid, row in before.items()
                     if eid in after and after[eid] != row)
    # `keep_signed` 的行也会被改（补三格读数），所以计划里全部非 unrepairable 的都算改动面。
    expect = sorted(str(p["experiment_id"]) for p in plan
                    if p.get("action") != NP.PLAN_ACTION_UNREPAIRABLE)
    if changed != expect:
        problems.append(f"改动面与计划不一致：计划 {expect}，实际变了 {changed}")
    by_id = {str(p["experiment_id"]): p for p in plan}
    rows_out: list[dict[str, Any]] = []
    for eid in expect:
        row = after.get(eid)
        if row is None:
            problems.append(f"{eid} 写后读不到")
            continue
        sig = NP.signature_of(row)
        want_state = str(by_id[eid].get("new_review_state") or "")
        want_by = str(by_id[eid].get("new_signed_by") or "")
        if str(sig.get("signed_by") or "") != want_by:
            problems.append(f"{eid} 的 signed_by 是 {sig.get('signed_by')!r}，应为 {want_by!r}")
        if str(sig.get(NP.REVIEW_STATE_KEY) or "") != want_state:
            problems.append(
                f"{eid} 的 review_state 是 {sig.get(NP.REVIEW_STATE_KEY)!r}，"
                f"应为 {want_state!r}")
        if str(sig.get(NP.SIGNER_REQUIRED_KEY) or "") != NP.PROOF_SIGNER:
            problems.append(f"{eid} 的 signer_required 不是 {NP.PROOF_SIGNER!r}")
        rows_out.append({"experiment_id": eid, "action": by_id[eid].get("action"),
                         "signed_by": sig.get("signed_by"),
                         "review_state": sig.get(NP.REVIEW_STATE_KEY)})
    for item in plan:
        if item.get("action") != NP.PLAN_ACTION_UNREPAIRABLE:
            continue
        eid = str(item["experiment_id"])
        if before.get(eid) != after.get(eid):
            problems.append(f"{eid} 被判 unrepairable 却被改动了")
    leftover = [p for p in NP.plan_self_endorsement(
        after_rows, root=root, statements=fresh.rows("statements"))
        if p.get("action") != NP.PLAN_ACTION_UNREPAIRABLE]
    if leftover:
        problems.append("回读之后仍有待修的行（这一笔没治干净）："
                        + "、".join(str(p["experiment_id"]) for p in leftover))
    try:
        S.validate_table("experiments",
                         {"schema_version": S.SCHEMA_VERSION, "rows": after_rows})
        validate_note = "OK"
    except ValueError as exc:
        problems.append(f"写后整表校验仍然不通过：{exc}")
        validate_note = "FAIL"
    if problems:
        where = f"；修复前的字节备份在 {backup_dir}" if backup_dir is not None else ""
        raise UnknownError("回读不通过：" + "；".join(problems) + where)
    return {"changed_rows": len(changed), "changed_ids": changed,
            "rows_after": len(after_rows),
            "unrepairable": sum(1 for p in plan
                                if p.get("action") == NP.PLAN_ACTION_UNREPAIRABLE),
            "validate_table": validate_note, "repaired": rows_out}


def load_rows(root: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]],
                                   dict[str, Any]]:
    """读 `experiments` 与 `statements`；读不到就抛 `UnknownError`（不折成"没有坏行"）。"""
    path = root / "data" / str(S.TABLES["experiments"]["file"])
    if not path.is_file():
        raise UnknownError(
            f"{path} 不存在（工作区没 init 过？路径给错了？）⇒ 无法判断有没有待修的行，"
            "这与'没有待修的行'是两件事")
    store = Store(root)
    try:
        rows = [dict(r) for r in store.rows("experiments")]
        statements = [dict(r) for r in store.rows("statements")]
    except (OSError, ValueError, RuntimeError) as exc:
        raise UnknownError(
            f"{path} 读不出来（{type(exc).__name__}: {exc}）"
            "⇒ 无法判断有没有待修的行，这与'没有待修的行'是两件事") from exc
    return rows, statements, {"root": str(root), "rows": len(rows),
                              "statements": len(statements)}


def run(root: Path, *, apply: bool, backup_dir: Path | None) -> tuple[int, dict[str, Any]]:
    """dry-run / apply 的唯一入口（返回三态退出码与机器可读读数）。"""
    rows, statements, base = load_rows(root)
    plan = NP.plan_self_endorsement(rows, root=root, statements=statements)
    repairable = [p for p in plan if p.get("action") != NP.PLAN_ACTION_UNREPAIRABLE]
    unrepairable = [p for p in plan if p.get("action") == NP.PLAN_ACTION_UNREPAIRABLE]
    counts: dict[str, int] = {}
    for item in plan:
        counts[str(item.get("action") or "")] = counts.get(str(item.get("action") or ""), 0) + 1
    result: dict[str, Any] = {**base, "planned": len(plan),
                              "repairable": len(repairable),
                              "unrepairable": len(unrepairable),
                              "actions": counts, "apply": False, "plan": plan}
    if not plan:
        result["verdict"] = "clean"
        result["note"] = ("没有待修的行（没有一条穷举证明行还写着 "
                          "`signed_by=\"V\"` 的自述）")
        return EXIT_CLEAN, result
    if not apply:
        result["verdict"] = "requires_action"
        result["note"] = ("只检查（未改动）。加 --apply --backup-dir <目录> 才会改；"
                          "`unrepairable` 那几条列在计划里、一个字节都不动")
        return EXIT_REQUIRES_ACTION, result
    if backup_dir is None:
        result["verdict"] = "requires_action"
        result["note"] = ("--apply 必须同时给 --backup-dir：会改 data/experiments.json 与 "
                          "data/events.jsonl")
        return EXIT_REQUIRES_ACTION, result
    result["backup"] = backup_data(root, backup_dir)
    result["readback"] = apply_plan(root, plan, backup_dir=backup_dir)
    result.update({"apply": True, "verdict": "clean",
                   "note": ("修完并已逐条回读。unrepairable 的 "
                            f"{len(unrepairable)} 条没动，理由在计划的 `why` 里")})
    return EXIT_CLEAN, result


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="把旧版写下的 signed_by=\"V\" 按盘上真签改正（默认只检查）")
    ap.add_argument("--root", required=True, help="工作区根目录（data/ 的父目录）")
    ap.add_argument("--apply", action="store_true", help="真的改（默认只检查）")
    ap.add_argument("--backup-dir", default=None, help="--apply 必填：改之前的备份目录")
    ap.add_argument("--json", action="store_true", help="输出机器可读结果")
    args = ap.parse_args(argv)

    root = Path(args.root).resolve()
    backup_dir = Path(args.backup_dir).resolve() if args.backup_dir else None
    _pin_utf8()
    try:
        code, result = run(root, apply=args.apply, backup_dir=backup_dir)
    except UnknownError as exc:
        payload = {"root": str(root), "verdict": "unknown", "error": str(exc)}
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(f"[unknown] {exc}")
        return EXIT_UNKNOWN

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        _print_human(result)
    return code


def _print_human(result: dict[str, Any]) -> None:
    """人读的输出：dry-run 必须逐条给出 id、动作与各格现值。"""
    print(f"[{PROG}] root={result.get('root')}  行数={result.get('rows')}")
    print(f"  待修 {result.get('planned')} 条（可修 {result.get('repairable')} / "
          f"判不了 {result.get('unrepairable')}）；apply={result.get('apply')}")
    print(f"  动作分布：{json.dumps(result.get('actions') or {}, ensure_ascii=False)}")
    for item in result.get("plan") or []:
        print(f"  - {item['experiment_id']}  {item['action']}  state={item['state']}"
              f"  retired={item['retired']}")
        print(f"      报告：{item['report_path']}  sha={str(item['report_sha256'])[:16]}…")
        print(f"      改成：signed_by={item['new_signed_by']!r}  "
              f"review_state={item['new_review_state']!r}")
        print(f"      为什么：{item['why']}")
    if result.get("backup"):
        print(f"  备份：{result['backup']['dir']}")
        for name, facts in (result["backup"].get("files") or {}).items():
            if facts.get("present"):
                print(f"    {name}: sha256={facts['sha256']}  identical={facts['identical']}")
            else:
                print(f"    {name}: 不存在（跳过）")
    if result.get("readback"):
        rb = result["readback"]
        print(f"  回读：改动 {rb['changed_rows']} 行 / 写后 {rb['rows_after']} 行 / "
              f"判不了 {rb['unrepairable']} / validate_table={rb['validate_table']}")
        print(f"  改动号：{rb['changed_ids']}")
    print(f"  结论：{result.get('verdict')}  —— {result.get('note')}")


if __name__ == "__main__":
    raise SystemExit(main())
