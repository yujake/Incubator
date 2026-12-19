#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把 pytest --collect-only 的 nodeid 清单按文件归并、切成 N 份分片。

口径（写死在这里，shards.json 里也抄一份）：

1. 输入 = collect_raw.txt：由
   `python -B -m pytest --collect-only -q -p no:cacheprovider` 产出（在
   agentflow/ 目录下跑；pyproject.toml 的 addopts = -m 'not network and not browser'
   生效，所以 network/browser 已被排除）。
2. 只取含 `::` 的行当 nodeid；nodeid 的文件部分 = `::` 之前。
3. 文件清单按 POSIX 仓库相对路径字典序排序（唯一顺序，不依赖文件系统遍历顺序）。
4. 加权（2026-12-19 起）：读 `--weights`（缺省 temp/shards/shard-weights.json，
   由 build_shard_weights.py 从上一趟 b2 的 junit + shard-status 聚合）：
   weight(file) = junit_seconds(file) + overhead_per_test * tests(file)。
   按 LPT（大文件先放当前最轻的桶，平局取小 index）分片，桶内文件按路径排序。
   —— 为什么：轮转只看文件名，最慢的文件扎堆时 8 片墙钟 2709s vs 最快 1812s；
      LPT 把 8 片最大 junit 负载从 1927s 压到 1445s。
   权重文件缺失/不可读 ⇒ 回落原来的「排序后 round-robin i % N」，不猜。
5. 每份内文件顺序仍保持排序后的相对顺序。

输出 `shards.json`（不写任何其他文件）。同一次收集、同一个 N、同一份权重 ⇒ 逐字节相同。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # agentflow/
TESTS = ROOT / "tests"
#: 数据面（收集原文、权重与计划）仍在 `temp/shards/`；脚本本身在 `scripts/b2/`（可入库）。
DATA = ROOT / "temp" / "shards"


def read_nodeids(path: Path) -> list[str]:
    nodeids = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if "::" in line and not line.startswith(" "):
            nodeids.append(line)
    return nodeids


def load_weights(path: Path) -> dict | None:
    """读 shard-weights.json；坏/缺一律 None（调用方回落轮转）。"""
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        files = doc.get("files")
        if not isinstance(files, dict) or not files:
            return None
        clean: dict[str, tuple[float, int]] = {}
        for rel, one in files.items():
            if isinstance(one, dict):
                clean[str(rel)] = (float(one.get("seconds") or 0),
                                   int(one.get("tests") or 0))
        if not clean:
            return None
        return {"files": clean,
                "overhead": max(0.0, float(doc.get("overhead_per_test") or 0)),
                "source_run": str(doc.get("source_run") or "")}
    except Exception:  # noqa: BLE001 —— 权重是可选加速，读不成走轮转
        return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--collect", default=str(DATA / "collect_raw.txt"))
    # 主分组缺省 8（2026-11-23：16 逻辑核 / 31.3 GB，每片 WS 0.4–1.1 GB；
    # 4 片最慢 ~44 分钟，8 片轮转 ~45 分钟（2026-12-19 实测 2709s）；
    # 12 片加权 ~25–30 分钟。要 4 片就显式 --shards 4）。
    ap.add_argument("--shards", type=int, default=8)
    ap.add_argument("--extra-shards", type=int, default=6)
    ap.add_argument("--weights", default=str(DATA / "shard-weights.json"))
    ap.add_argument("--no-weights", action="store_true")
    ap.add_argument("--out", default=str(DATA / "shards.json"))
    args = ap.parse_args(argv)

    nodeids = read_nodeids(Path(args.collect))
    if not nodeids:
        print("no nodeids", file=sys.stderr)
        return 2

    per_file: dict[str, int] = {}
    for nodeid in nodeids:
        file = nodeid.split("::", 1)[0]
        per_file[file] = per_file.get(file, 0) + 1

    files = sorted(per_file)
    sizes = {}
    for rel in files:
        p = ROOT / rel
        sizes[rel] = p.stat().st_size if p.exists() else -1

    weights = None if args.no_weights else load_weights(Path(args.weights))
    weights_note = ""
    if weights:
        clean = weights["files"]
        overhead = weights["overhead"]
        known = [(clean[r][0] + overhead * clean[r][1], r) for r in files if r in clean]
        total_w = sum(w for w, _ in known)
        total_n = sum(clean[r][1] for _, r in known)
        fallback = (total_w / total_n) if total_n else 1.0
        if fallback <= 0:
            fallback = 1.0

        def weight(rel: str) -> float:
            if rel in clean:
                secs, count = clean[rel]
                return secs + overhead * count
            return fallback * max(1, per_file[rel])

        weights_note = (f"time-weighted LPT (junit seconds + {overhead:.4f}s/test; "
                        f"source={weights.get('source_run', '')})")
    else:
        def weight(rel: str) -> float:  # pragma: no cover - only unused in fallback
            return 1.0

        weights_note = "round-robin (no usable weights file)"

    def plan(n: int) -> dict:
        buckets: list[list[str]] = [[] for _ in range(n)]
        loads = [0.0] * n
        if weights:
            for rel in sorted(files, key=lambda r: (-weight(r), r)):
                idx = min(range(n), key=lambda i: (loads[i], i))
                buckets[idx].append(rel)
                loads[idx] += weight(rel)
            for b in buckets:
                b.sort()
        else:
            for idx, rel in enumerate(files):
                buckets[idx % n].append(rel)
        shards = []
        for i, bucket in enumerate(buckets):
            one = {
                "index": i,
                "file_count": len(bucket),
                "test_count": sum(per_file[f] for f in bucket),
                "source_bytes": sum(sizes[f] for f in bucket),
                "files": bucket,
            }
            if weights:
                one["estimated_seconds"] = round(loads[i], 1)
            shards.append(one)
        digest_src = "\n".join(
            f"{s['index']}:{','.join(s['files'])}" for s in shards
        ).encode("utf-8")
        return {
            "n": n,
            "plan_sha256": hashlib.sha256(digest_src).hexdigest(),
            "weighting": "time-weighted-lpt" if weights else "round-robin",
            "shards": shards,
        }

    primary = plan(args.shards)
    extra = plan(args.extra_shards) if args.extra_shards and args.extra_shards != args.shards else None

    doc = {
        "generated_by": "agentflow/scripts/b2/make_shards.py",
        "criterion": (
            "collect-only nodeids -> group by file -> " + weights_note
            + " -> deterministic file order per shard"
        ),
        "weights": {
            "used": bool(weights),
            "path": str(args.weights),
            "overhead_per_test": weights["overhead"] if weights else None,
            "source_run": weights.get("source_run", "") if weights else "",
        },
        "collect": {
            "command": (
                "python -B -m pytest --collect-only -q -p no:cacheprovider "
                "(cwd=agentflow/, pyproject addopts excludes network+browser)"
            ),
            "nodeids": len(nodeids),
            "files": len(files),
            "raw_file": "collect_raw.txt",
            "nodeids_sha256": hashlib.sha256(
                "\n".join(nodeids).encode("utf-8")
            ).hexdigest(),
        },
        "primary": primary,
        "reference": extra,
    }
    out = Path(args.out)
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    for s in primary["shards"]:
        est = f" est={s.get('estimated_seconds')}s" if weights else ""
        print(
            f"shard {s['index']}: files={s['file_count']:4d} tests={s['test_count']:5d} "
            f"bytes={s['source_bytes']:9d}{est}"
        )
    print("weighting", primary.get("weighting"))
    print("plan_sha256", primary["plan_sha256"])
    print("wrote", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
