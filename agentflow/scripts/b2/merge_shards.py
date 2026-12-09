#!/usr/bin/env python
"""把 `run_shards.ps1` 跑出来的 N 份 junitxml + 日志合成 `merged.json`。

`merged.json` 里有四块：

1. `shards[]`：逐份 rc / 秒数 / junit 计数 / 日志计数 / 失败 nodeid；
2. `totals`：四份的合并计数；
3. `failed_nodeids`：合并后的失败集合（逐 nodeid，带分片归属）；
4. `consistency`：`expected_tests == junit_tests` 吗？四份都跑成了吗？
   —— 三态纪律：`unknown` 不是 `pass`，所以这里不"尽量对上"，对不上就记 `ok=false`。

退出码：0 全绿 / 1 有红（且每份都跑成了）/ 2 有任何一份没跑成或读数对不上。
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import shardlib as SL  # noqa: E402  （先钉同目录再 import，脚本被别处调用时也成立）

#: 计划（数据面）仍在 `temp/shards/`；脚本本身在 `scripts/b2/`（可入库）。
DATA = HERE.parents[1] / "temp" / "shards"


def load_plan(path: Path, n: int) -> dict:
    doc = json.loads(path.read_text(encoding="utf-8"))
    for key in ("primary", "reference"):
        group = doc.get(key)
        if group and group.get("n") == n:
            return group
    raise SystemExit(f"plan {path} has no group with n={n}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--plan", default=str(DATA / "shards.json"))
    ap.add_argument("--n", type=int, default=4)
    ap.add_argument("--out", default="")
    args = ap.parse_args(argv)

    run_dir = Path(args.run_dir).resolve()
    plan = load_plan(Path(args.plan), args.n)
    status_file = run_dir / "shard-status.json"
    status_rows: dict[int, dict] = {}
    if status_file.is_file():
        raw = json.loads(status_file.read_text(encoding="utf-8"))
        rows = raw.get("shards", raw) if isinstance(raw, dict) else raw
        for row in rows:
            status_rows[int(row["index"])] = row

    shards_out = []
    failed: list[dict] = []
    totals = {"tests": 0, "passed": 0, "failed": 0, "errors": 0, "skipped": 0}
    consistency_problems: list[str] = []

    for shard in plan["shards"]:
        i = int(shard["index"])
        log = run_dir / f"shard-{i}.log"
        xml = run_dir / f"shard-{i}.xml"
        status = status_rows.get(i, {})
        text = SL.read_text(log) if log.is_file() else ""
        log_counts = SL.parse_counts(text)
        log_failures = SL.parse_log_failures(text)
        junit = SL.parse_junit(xml, shard["files"])
        junit_counts = SL.counts_from_outcomes(junit["outcomes"])

        expected = int(shard["test_count"])
        rc = status.get("rc")
        status_text = status.get("status") or ("ran" if log.is_file() else "missing")
        ran_ok = status_text == "ran" and rc in (0, 1)

        observed = len(junit["outcomes"])
        # 收集错误（rc=2）时 junit 里可能一个 testcase 都没有；靠日志的 ERROR 行点名。
        collection_errors = [
            f["nodeid"] for f in log_failures if "::" not in f["nodeid"]
        ]
        if status_text != "ran":
            consistency_problems.append(f"shard {i}: status={status_text} rc={rc}")
        elif observed != expected:
            consistency_problems.append(
                f"shard {i}: junit 观测 {observed} 条 != 计划 {expected} 条"
            )

        for entry in junit["failures"]:
            failed.append({**entry, "shard": i, "source": "junit" })
        # 日志里有、junit 里没有的失败（例如收集错误）：也收进合并集合，并标注来源。
        junit_ids = {f["nodeid"] for f in junit["failures"]}
        for entry in log_failures:
            if entry["nodeid"] not in junit_ids:
                failed.append({
                    "nodeid": entry["nodeid"],
                    "kind": entry["kind"],
                    "message": "",
                    "shard": i,
                    "source": "log",
                })

        totals["tests"] += observed
        for key in ("passed", "failed", "errors", "skipped"):
            totals[key] += junit_counts[key]

        shards_out.append(
            {
                "index": i,
                "files": len(shard["files"]),
                "expected_tests": expected,
                "status": status_text,
                "rc": rc,
                "seconds": status.get("seconds"),
                "junit": junit["counts"],
                "junit_outcomes": junit_counts,
                "log_counts": log_counts,
                "log_summary": SL.parse_summary_line(text),
                "observed_tests": observed,
                "collection_errors": collection_errors,
                "failed_nodeids": [f["nodeid"] for f in junit["failures"]]
                + [e["nodeid"] for e in log_failures if e["nodeid"] not in junit_ids],
                "log": str(log.name),
                "junit_xml": str(xml.name),
                "command": status.get("command", ""),
                "unmapped_nodeids": junit["unmapped"],
            }
        )

    failed.sort(key=lambda row: (row["shard"], row["nodeid"]))
    ok = not failed and not consistency_problems
    unknown = any(s["status"] != "ran" or s["rc"] not in (0, 1) for s in shards_out)
    merged = {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "run_dir": str(run_dir),
        "n": args.n,
        "plan_sha256": plan.get("plan_sha256"),
        "shards": shards_out,
        "totals": totals,
        "failed_nodeids": failed,
        "consistency": {
            "expected_tests": sum(int(s["test_count"]) for s in plan["shards"]),
            "observed_tests": totals["tests"],
            "problems": consistency_problems,
            "ok": not consistency_problems,
        },
        "ok": ok,
        "unknown": unknown,
    }
    out = Path(args.out) if args.out else run_dir / "merged.json"
    out.write_text(
        json.dumps(merged, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    print(f"merged -> {out}")
    for s in shards_out:
        j = s["junit_outcomes"]
        print(
            f"  shard {s['index']}: rc={s['rc']} status={s['status']} "
            f"tests={s['observed_tests']}/{s['expected_tests']} "
            f"passed={j['passed']} failed={j['failed']} errors={j['errors']} "
            f"skipped={j['skipped']} ({s['seconds']}s)"
        )
    print(
        f"  totals: tests={totals['tests']} passed={totals['passed']} "
        f"failed={totals['failed']} errors={totals['errors']} skipped={totals['skipped']}"
    )
    print(f"  failed nodeids: {len(failed)}")
    for problem in consistency_problems:
        print(f"  [consistency] {problem}")

    if unknown or not merged["consistency"]["ok"]:
        return 2
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
