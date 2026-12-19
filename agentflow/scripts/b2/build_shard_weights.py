#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""从一次 b2 全量 run 的 junit + shard-status 聚合出「每文件耗时权重」。

为什么需要：`make_shards.py` 原来只按文件名字典序 round-robin；文件耗时不均
（最慢的文件 `test_skill_staleness.py` 340s、`test_release_all.py` 230s；上一趟
8 片最慢 2709s、最快 1812s）。用上一趟每文件 junit 耗时做 LPT 加权分片，可把
8 片的最大 XML 负载从 1927s 降到约 1445s。

权重口径：`weight(file) = junit_seconds(file) + overhead_per_test * test_count(file)`。
`overhead_per_test` 由该 run 的 `sum(shard wall) - sum(junit time)` 除以总用例数
估计（上一趟 ≈0.37s/条，对应每片约 758s 的启动/收集/固定开销）。

用法（在 agentflow/ 下）：
    python -B scripts/b2/build_shard_weights.py \\
        --run-dir temp/b2/runs/b2-... \\
        --out temp/shards/shard-weights.json

不指定 --run-dir 时取 `temp/b2/LAST.json` 的 run_dir；只接受 source 为本次
`run_dir` 的 xml/status；读不出时退出 2，不静默写空权重。
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict


ROOT = pathlib.Path(__file__).resolve().parents[2]
DATA = ROOT / "temp" / "shards"
LAST = ROOT / "temp" / "b2" / "LAST.json"


def _class_to_file(classname: str) -> str:
    """pytest junit 的 classname → 仓库相对测试文件路径。"""
    text = str(classname or "").strip()
    if not text:
        return ""
    parts = text.split(".")
    if len(parts) > 1 and parts[0] == "tests":
        return f"tests/{parts[1]}.py"
    return ""


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", default="", help="b2 run 目录（缺省取 LAST.json.run_dir）")
    ap.add_argument("--out", default=str(DATA / "shard-weights.json"))
    args = ap.parse_args(argv)
    run = pathlib.Path(args.run_dir) if args.run_dir else None
    if run is None:
        if not LAST.is_file():
            print("no LAST.json; give --run-dir", file=sys.stderr)
            return 2
        last = json.loads(LAST.read_text(encoding="utf-8"))
        run = pathlib.Path(str(last.get("run_dir") or ""))
    if not run.is_dir():
        print(f"run dir 不存在：{run}", file=sys.stderr)
        return 2
    status_path = run / "shard-status.json"
    if not status_path.is_file():
        print(f"缺 shard-status.json：{run}", file=sys.stderr)
        return 2
    status = json.loads(status_path.read_text(encoding="utf-8"))
    secs: dict[str, float] = defaultdict(float)
    counts: dict[str, int] = defaultdict(int)
    total_case = 0.0
    total_tests = 0
    xmls = sorted(run.glob("shard-*.xml"))
    if not xmls:
        print(f"没有 shard-*.xml：{run}", file=sys.stderr)
        return 2
    for xp in xmls:
        try:
            root = ET.parse(xp).getroot()
        except Exception as exc:  # noqa: BLE001
            print(f"xml 读不成：{xp.name}: {exc}", file=sys.stderr)
            return 2
        for tc in root.iter("testcase"):
            rel = _class_to_file(tc.get("classname") or "")
            if not rel:
                continue
            secs[rel] += float(tc.get("time") or 0)
            counts[rel] += 1
            total_case += float(tc.get("time") or 0)
            total_tests += 1
    if total_tests <= 0:
        print("junit 里没有可映射 testcase", file=sys.stderr)
        return 2
    wall = sum(float(s.get("seconds") or 0) for s in (status.get("shards") or []))
    overhead = max(0.0, (wall - total_case) / total_tests)
    doc = {
        "schema": 1,
        "source_run": str(run),
        "run_id": str(status.get("run_id") or ""),
        "n_shards": int(status.get("n") or len(xmls)),
        "wall_seconds": round(wall, 3),
        "junit_seconds": round(total_case, 3),
        "total_tests": int(total_tests),
        "overhead_per_test": round(overhead, 6),
        "files": {k: {"seconds": round(secs[k], 6), "tests": int(counts[k])}
                  for k in sorted(secs)},
    }
    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8", newline="\n")
    print(f"wrote {out} files={len(secs)} tests={total_tests} "
          f"wall={wall:.1f}s junit={total_case:.1f}s overhead/test={overhead:.4f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
