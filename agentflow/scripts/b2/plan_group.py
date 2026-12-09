#!/usr/bin/env python
"""分片计划的分组口径：按 n 选组（唯一规则），并核对 pre.json 与 merged.json 记的是同一份计划。

为什么单列一个模块：2026-12-09 13:04 那一趟 N=8，`pre.json.plan.plan_sha256` 是
reference 组（n=6）、`merged.json.plan_sha256` 是 primary 组（n=8）。两边条数都是
15073，所以"记的组不是跑的组"这件事在条数上看不出来。根因是 b2.ps1 自己按名字选组
（`if ($N -eq 4) { 'primary' } else { 'reference' }`），而 run_shards.ps1 /
merge_shards.py / report.py 三家都按 n 选组 —— 于是"记的"与"跑的"分家了。

这里把那条规则收成一处：b2.ps1 选组调它、核对也调它；判据（tests/）也直接调它。

用法：

    python -B plan_group.py --plan shards.json --n 8
        选组 ⇒ {"group": "primary", "n": 8, "plan_sha256": ..., "groups": {...}}
        选不到 ⇒ 退出码 2（不是静默挑一个）

    python -B plan_group.py --check-identity --pre pre.json --merged merged.json --n 8
        ⇒ {"verdict": "equal" | "declared_not_equal" | "not_equal" | "unreadable", ...}
        equal / declared_not_equal ⇒ 退出码 0；not_equal ⇒ 1；unreadable ⇒ 2

    --plan 也可给 `--check-identity`：用来把两个 sha 反查回组名（人读时一眼看出是哪两组）。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

#: 组名与顺序。与 run_shards.ps1 的分组循环、merge_shards.py 的 load_plan、
#: report.py 的 plan_files 循环逐字同序（按 n 选，不看组名）。
KEYS: tuple[str, ...] = ("primary", "reference")

#: 显式声明"记的不是同一份计划"的键（写在 pre.json 的 plan 里或 merged.json 顶层）。
#:
#: 为什么允许它：有些趟次确实换过计划（例如跑前重新收集、而记录留了上一份），
#: 这时读数仍然有用 —— 但必须把原因写下来，否则"不相等"就是一条没解释的缺口。
NOT_EQUAL_KEY = "plan_not_equal_reason"


def load_json(path: str | Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def groups(doc: object) -> list[tuple[str, dict]]:
    """清单里实际存在的分组 ⇒ [(组名, 组对象)]；顺序按 KEYS。"""
    if not isinstance(doc, dict):
        return []
    out: list[tuple[str, dict]] = []
    for key in KEYS:
        group = doc.get(key)
        if not isinstance(group, dict):
            continue
        if not isinstance(group.get("n"), int) or not group.get("plan_sha256"):
            continue
        out.append((key, group))
    return out


def describe(doc: object) -> dict[str, dict]:
    """⇒ {组名: {"n": int, "plan_sha256": str}}（只列存在且完整的组）。"""
    return {key: {"n": int(group["n"]), "plan_sha256": str(group["plan_sha256"])}
            for key, group in groups(doc)}


def pick(doc: object, n: int) -> tuple[str, dict]:
    """按 n 选组（唯一规则）。选不到 ⇒ `LookupError`，消息里列出实际有哪些组。"""
    found = [(key, group) for key, group in groups(doc) if int(group["n"]) == int(n)]
    if not found:
        have = "、".join(f"{key}=n{int(group['n'])}" for key, group in groups(doc))
        raise LookupError(f"清单里没有 n={n} 的分组（实际有：{have or '一个都没有'}）")
    # 两个名字写同一个 n 是清单自身的毛病：按 KEYS 顺序取第一个，但调用方能在
    # `duplicates` 里看见它，不是静默挑一个。
    return found[0]


def identity(pre: object, merged: object, *, n: int | None = None,
             plan: object | None = None) -> dict:
    """核对 pre.json 记的组 == merged.json 记的组。

    判据三条：
    1. 两边的 `plan_sha256` 逐字节相等；
    2. pre 里记了 `n` 时，它必须等于 merged 的 `n`；
    3. 给了 `--n`（这一趟跑的 N）时，merged 的 `n` 必须等于它。

    任一条不满足 ⇒ 除非有显式声明（`plan_not_equal_reason`），否则 verdict 是
    `not_equal`（退出码 1）—— 这是"记录的不是同一份计划"的机器判据。
    """
    pre_doc = (pre or {}).get("plan") if isinstance(pre, dict) else {}
    pre_doc = pre_doc if isinstance(pre_doc, dict) else {}
    merged_doc = merged if isinstance(merged, dict) else {}

    pre_sha = str(pre_doc.get("plan_sha256") or "")
    pre_n = pre_doc.get("n") if isinstance(pre_doc.get("n"), int) else None
    pre_group = str(pre_doc.get("group") or "")
    merged_sha = str(merged_doc.get("plan_sha256") or "")
    merged_n = merged_doc.get("n") if isinstance(merged_doc.get("n"), int) else None
    declared = str(merged_doc.get(NOT_EQUAL_KEY) or pre_doc.get(NOT_EQUAL_KEY) or "").strip()

    result: dict = {
        "checked": bool(pre_sha and merged_sha),
        "equal": False,
        "verdict": "unreadable",
        "pre_sha256": pre_sha,
        "merged_sha256": merged_sha,
        "pre_group": pre_group,
        "pre_n": pre_n,
        "merged_n": merged_n,
        "declared_not_equal_reason": declared,
        "groups_by_sha": {},
        "problems": [],
    }
    if plan is not None:
        result["groups_by_sha"] = {
            key: {"n": int(group["n"]), "plan_sha256": str(group["plan_sha256"])}
            for key, group in groups(plan)
        }
    if not result["checked"]:
        result["problems"] = ["pre.json 或 merged.json 里没有 plan_sha256 —— 没查成（不是相等）"]
        return result

    problems: list[str] = []
    if n is not None and merged_n is not None and int(merged_n) != int(n):
        problems.append(f"merged.n={merged_n} != 这一趟跑的 N={n}")
    if pre_n is not None and merged_n is not None and int(pre_n) != int(merged_n):
        problems.append(f"pre 记的 n={pre_n} != merged 的 n={merged_n}")
    if merged_n is None:
        problems.append("merged.json 没有 n —— 没查成（不是相等）")
    result["equal"] = pre_sha == merged_sha and not problems
    if result["equal"]:
        result["verdict"] = "equal"
    elif declared:
        result["verdict"] = "declared_not_equal"
    else:
        result["verdict"] = "not_equal"
        problems.append("pre 与 merged 记的不是同一份计划（条数可以巧合地相等）")
    result["problems"] = problems
    return result


def _pick_main(args: argparse.Namespace) -> int:
    try:
        doc = load_json(args.plan)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"[plan_group] 读不了分片清单 {args.plan}：{exc}", file=sys.stderr)
        return 2
    payload: dict = {"plan": args.plan, "n": args.n, "groups": describe(doc)}
    try:
        key, group = pick(doc, args.n)
    except LookupError as exc:
        payload.update(group=None, plan_sha256="", problem=str(exc))
        print(json.dumps(payload, ensure_ascii=False, indent=1))
        print(f"[plan_group] {exc}", file=sys.stderr)
        return 2
    same_n = [k for k, g in groups(doc) if int(g["n"]) == int(args.n)]
    payload.update(group=key, plan_sha256=str(group["plan_sha256"]),
                   duplicates=[k for k in same_n if k != key])
    print(json.dumps(payload, ensure_ascii=False, indent=1))
    return 0


def _identity_main(args: argparse.Namespace) -> int:
    if not args.pre or not args.merged:
        print("[plan_group] --check-identity 需要 --pre 与 --merged", file=sys.stderr)
        return 2
    try:
        pre = load_json(args.pre)
        merged = load_json(args.merged)
        plan = load_json(args.plan) if args.plan else None
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"checked": False, "verdict": "unreadable",
                          "problems": [f"读不出来：{exc}"]}, ensure_ascii=False, indent=1))
        return 2
    rep = identity(pre, merged, n=(args.n or None), plan=plan)
    print(json.dumps(rep, ensure_ascii=False, indent=1))
    if rep["verdict"] == "equal":
        return 0
    if rep["verdict"] == "declared_not_equal":
        return 0
    if rep["verdict"] == "not_equal":
        return 1
    return 2


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="分片计划的分组口径（按 n 选组 / 核对记录与跑的是同一组）")
    ap.add_argument("--plan", default="")
    ap.add_argument("--n", type=int, default=0)
    ap.add_argument("--pre", default="")
    ap.add_argument("--merged", default="")
    ap.add_argument("--check-identity", action="store_true")
    args = ap.parse_args(argv)
    if args.check_identity:
        return _identity_main(args)
    if not args.plan or not args.n:
        print("[plan_group] 选组需要 --plan 与 --n", file=sys.stderr)
        return 2
    return _pick_main(args)


if __name__ == "__main__":
    raise SystemExit(main())
