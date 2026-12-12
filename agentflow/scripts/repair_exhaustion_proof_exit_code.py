"""存量数据修复：把"跑崩 / 没结论的穷举"从 `proof` 降回 `cross_check`（缺省 dry-run）。

## 治哪一处

写侧（`numericproof.sign_experiment` / `agent_e._support.build_experiment`）从 2026-12-12
起要求升 proof 的那一趟必须 `exit_code == 0` 且 `result == "supports"`。存量里已经有一条
漏洞留下的读数：`method="exhaustive_search"` 且 `evidence_kind="proof"`，但那一趟脚本
`exit_code` 非 0（含"没有退出码读数"的 `None`）或结论不是 `supports`。
业主口径：proof 档 = 穷举论证 或 形式化通过，两者都表示"绝对正确"；跑崩的那一趟没有
验证过任何东西，不构成穷举论证。

本脚本只做一件事：把那批行降成 `evidence_kind="cross_check"`（"有数值实验支持"那一档，
`numericproof.SUPPORTED_ONLY_KIND`），并在 `observations` 里写清为什么：

- `evidence_downgraded_why`：这一行为什么不能是 proof（点名 exit_code / result 的实际值）；
- `evidence_downgraded_from`：降之前的档位（今天恒 `proof`）；
- `evidence_downgraded_at`：降档那一刻的时间戳。

三格都落在 `observations` 而不是新加一列：`schema` 是禁改区（FC-27），而 `observations`
本来就是"这一行到底算了什么"的机器可读格（与 `e_signature` 同一理由）。

## 为什么没动那 14 个程序

重跑不是修复：那一趟是"脚本没跑完"，重跑会产出新的读数、新的一行实验，属于另一趟的
工作（先补代码、再重跑、再由 E 按新判据签名）。本脚本只纠正已经记错的那一格档位，
一个字节的程序都不碰。

## 三个硬约束（apply 前先看）

1. 缺省 dry-run：只读、只报计划，盘上一个字节都不写；
2. `--apply` 必须同时给 `--backup-dir`：先把 `data/experiments.json` 与
   `data/events.jsonl` 按字节备份，再动数据；
3. 一笔事务：所有降档在同一笔 `store.tx("experiments")` 里落盘（写后逐条回读，
   回读不通过就整笔失败并点名是哪一行）。

退出码（与本仓其余门同源的三态）：

- `0` = clean：dry-run 没有待降的行，或 apply 成功且回读通过；
- `1` = requires_action：dry-run 有待降的行（计划在输出里），还没动盘；
- `2` = unknown：没查成（工作区 / 表文件读不到、JSON 坏了、回读失败）。

`2` 绝不折成 `0`：把"没查成"与"查过了没问题"折平，正是本项目反复踩的坑。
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

PROG = "repair_exhaustion_proof_exit_code"

#: 降档的落点与三格人话 / 机器读数（键名固定，读的人不必学第二套）。
WHY_KEY = "evidence_downgraded_why"
FROM_KEY = "evidence_downgraded_from"
AT_KEY = "evidence_downgraded_at"

#: 要治的那一档：穷举方法 + 自称 proof。
TARGET_METHOD = "exhaustive_search"
TARGET_KIND = "proof"
#: 降到的档位（"有数值实验支持"，沿用受控词表里的既有取值）。
FALLBACK_KIND = NP.SUPPORTED_ONLY_KIND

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


def downgrade_why(row: dict[str, Any]) -> str:
    """这一行为什么不能是 proof —— 点名 exit_code 与 result 的实际读数。"""
    reasons: list[str] = []
    exit_code = row.get("exit_code")
    if exit_code != 0:
        reasons.append(
            f"exit_code={exit_code!r}（只有整数 0 才算正常跑完）"
            if exit_code is not None else
            "exit_code=None（这一趟没有退出码读数）")
    result = str(row.get("result") or "")
    if result != "supports":
        reasons.append(f"result={result!r}（不是 supports）")
    if reasons:
        head = "这一行原记 evidence_kind=proof，但 " + "、".join(reasons)
    else:
        head = "这一行原记 evidence_kind=proof，但这一趟没有正常跑完"
    return (
        head + " ⇒ 跑崩 / 没有结论的那一趟没有验证过任何东西，不构成穷举论证；"
        "业主口径：proof 档 = 穷举论证 或 形式化通过（都表示绝对正确），"
        f"所以降为 {NP.SUPPORTED_ONLY_LABEL}"
    )


def find_downgrades(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """挑出"穷举 + proof + 没跑完 / 没结论"的行；返回逐条计划（不写任何东西）。"""
    plan: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        if str(row.get("method") or "") != TARGET_METHOD:
            continue
        if str(row.get("evidence_kind") or "") != TARGET_KIND:
            continue
        exit_code = row.get("exit_code")
        result = str(row.get("result") or "")
        if exit_code == 0 and result == "supports":
            continue
        plan.append({
            "experiment_id": str(row.get("experiment_id") or ""),
            "claim_key": str(row.get("claim_key") or ""),
            "method": str(row.get("method") or ""),
            "evidence_kind": str(row.get("evidence_kind") or ""),
            "exit_code": exit_code,
            "result": result,
            "status": str(row.get("status") or ""),
            "downgrade_to": FALLBACK_KIND,
            "why": downgrade_why(row),
        })
    return plan


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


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


def _downgraded_row(row: dict[str, Any], *, why: str, at: str) -> dict[str, Any]:
    """一行降档之后的形状：只改 evidence_kind 与 observations 那三格。"""
    out = dict(row)
    obs = dict(row.get("observations") or {})
    obs[FROM_KEY] = str(row.get("evidence_kind") or "")
    obs[WHY_KEY] = why
    obs[AT_KEY] = at
    out["evidence_kind"] = FALLBACK_KIND
    out["observations"] = obs
    return out


def apply_plan(root: Path, plan: list[dict[str, Any]], *,
               backup_dir: Path | None = None) -> dict[str, Any]:
    """一笔事务把所有降档落盘；返回回读读数（不通过就抛 `UnknownError`）。"""
    store = Store(root)
    before = {str(r.get("experiment_id") or ""): dict(r) for r in store.rows("experiments")}
    planned = [str(item["experiment_id"]) for item in plan]
    at = S.now_iso()
    with store.tx("experiments", actor=PROG,
                  note="repair: crashed exhaustion is not proof (downgrade to cross_check)") as tx:
        rows_by_id = {str(r.get("experiment_id") or ""): r for r in tx.rows("experiments")}
        for item in plan:
            eid = str(item["experiment_id"])
            row = rows_by_id.get(eid)
            if row is None:
                # 计划与盘面不一致（别人刚删了 / 改了这个号）⇒ 整笔失败，不猜。
                raise UnknownError(f"计划里的实验号 {eid} 在事务里读不到 ⇒ 这一笔没做")
            tx.upsert("experiments",
                      _downgraded_row(row, why=str(item["why"]), at=at),
                      note=f"repair:down-graded:{eid}")
    return read_back(root, before=before, planned=planned, backup_dir=backup_dir)


def read_back(root: Path, *, before: dict[str, dict[str, Any]],
              planned: list[str], backup_dir: Path | None = None) -> dict[str, Any]:
    """写后逐条回读：那一格真的降了、为什么那一格真的在、别的行一个没动。"""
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
    if changed != sorted(planned):
        problems.append(
            f"改动面与计划不一致：计划 {sorted(planned)}，实际变了 {changed}")
    for eid in planned:
        row = after.get(eid)
        if row is None:
            problems.append(f"{eid} 写后读不到")
            continue
        if str(row.get("evidence_kind") or "") != FALLBACK_KIND:
            problems.append(
                f"{eid} 的 evidence_kind 仍是 {row.get('evidence_kind')!r}"
                f"（应为 {FALLBACK_KIND!r}）")
        why = str((row.get("observations") or {}).get(WHY_KEY) or "")
        if not why:
            problems.append(f"{eid} 没有写 {WHY_KEY}")
        if "exit_code" not in why and "result" not in why:
            problems.append(f"{eid} 的 {WHY_KEY} 没有点名是哪一格不合格")
    leftover = find_downgrades(after_rows)
    if leftover:
        problems.append(
            "回读之后仍有待降的行（这一笔没治干净）："
            + "、".join(item["experiment_id"] for item in leftover))
    try:
        S.validate_table("experiments",
                         {"schema_version": S.SCHEMA_VERSION, "rows": after_rows})
        validate_note = "OK"
    except ValueError as exc:
        problems.append(f"写后整表校验仍然不通过：{exc}")
        validate_note = "FAIL"
    if problems:
        where = f"；降档前的字节备份在 {backup_dir}" if backup_dir is not None else ""
        raise UnknownError("回读不通过：" + "；".join(problems) + where)
    return {
        "changed_rows": len(changed),
        "changed_ids": changed,
        "rows_after": len(after_rows),
        "leftover": 0,
        "validate_table": validate_note,
        "downgraded": [
            {"experiment_id": eid,
             "exit_code": after[eid].get("exit_code"),
             "result": after[eid].get("result"),
             "evidence_kind": after[eid].get("evidence_kind")}
            for eid in planned],
    }


def load_rows(root: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """读 `experiments` 表的行；读不到就抛 `UnknownError`（不折成"没有坏行"）。"""
    path = root / "data" / str(S.TABLES["experiments"]["file"])
    if not path.is_file():
        # `Store._read_doc` 把"表文件不存在"读成空表（init 语义）；在这一层那是
        # "没查成"，不是"没有待降的行" —— 两种情形不许同形。
        raise UnknownError(
            f"{path} 不存在（工作区没 init 过？路径给错了？）⇒ 无法判断有没有待降的行，"
            "这与'没有待降的行'是两件事")
    store = Store(root)
    try:
        rows = [dict(r) for r in store.rows("experiments")]
    except (OSError, ValueError, RuntimeError) as exc:
        raise UnknownError(
            f"{path} 读不出来（{type(exc).__name__}: {exc}）"
            "⇒ 无法判断有没有待降的行，这与'没有待降的行'是两件事") from exc
    return rows, {"root": str(root), "rows": len(rows)}


def run(root: Path, *, apply: bool, backup_dir: Path | None) -> tuple[int, dict[str, Any]]:
    """dry-run / apply 的唯一入口（返回三态退出码与机器可读读数）。"""
    rows, base = load_rows(root)
    plan = find_downgrades(rows)
    result: dict[str, Any] = {**base, "planned": len(plan),
                              "apply": False, "plan": plan}
    if not plan:
        result["verdict"] = "clean"
        result["note"] = "没有待降的行（穷举 + proof 的每一行都是 exit_code=0 且 supports）"
        return EXIT_CLEAN, result
    if not apply:
        result["verdict"] = "requires_action"
        result["note"] = ("只检查（未改动）。加 --apply --backup-dir <目录> 才会降档；"
                          "本脚本不重跑任何程序")
        return EXIT_REQUIRES_ACTION, result
    if backup_dir is None:
        result["verdict"] = "requires_action"
        result["note"] = ("--apply 必须同时给 --backup-dir：降档会改 "
                          "data/experiments.json 与 data/events.jsonl")
        return EXIT_REQUIRES_ACTION, result
    result["backup"] = backup_data(root, backup_dir)
    result["readback"] = apply_plan(root, plan, backup_dir=backup_dir)
    result.update({"apply": True, "verdict": "clean",
                   "note": "降档完成并已逐条回读；程序一个都没重跑"})
    return EXIT_CLEAN, result


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="把跑崩 / 没结论的穷举从 proof 降回 cross_check（默认只检查）")
    ap.add_argument("--root", required=True, help="工作区根目录（data/ 的父目录）")
    ap.add_argument("--apply", action="store_true", help="真的降档（默认只检查）")
    ap.add_argument("--backup-dir", default=None, help="--apply 必填：降档前的备份目录")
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
    """人读的输出：dry-run 必须逐条给出 id 与各格现值。"""
    print(f"[{PROG}] root={result.get('root')}  行数={result.get('rows')}")
    print(f"  待降 {result.get('planned')} 条；apply={result.get('apply')}")
    for item in result.get("plan") or []:
        print(f"  - {item['experiment_id']}  method={item['method']}  "
              f"evidence_kind={item['evidence_kind']}  exit_code={item['exit_code']!r}  "
              f"result={item['result']!r}  status={item['status']}  "
              f"claim_key={item['claim_key']}")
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
              f"剩余待降 {rb['leftover']} / validate_table={rb['validate_table']}")
        print(f"  改动号：{rb['changed_ids']}")
    print(f"  结论：{result.get('verdict')}  —— {result.get('note')}")


if __name__ == "__main__":
    raise SystemExit(main())
