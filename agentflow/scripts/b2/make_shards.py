#!/usr/bin/env python
"""把 `pytest --collect-only -q` 的 nodeid 清单按文件归并、切成 N 份固定分片。

口径（写死在这里，shards.json 里也抄一份）：

1. 输入 = `collect_raw.txt`：由
   `python -B -m pytest --collect-only -q -p no:cacheprovider` 产出（在
   `agentflow/` 目录下跑；`pyproject.toml` 的 `addopts = -m 'not network and not browser'`
   生效，所以 network/browser 已被排除）。
2. 只取含 `::` 的行当 nodeid；nodeid 的文件部分 = `::` 之前。
3. 文件清单按 POSIX 仓库相对路径字典序 排序（唯一顺序，不依赖文件系统遍历顺序）。
4. 排序后 round-robin：第 i 个文件（0 基）进 `shard-(i % N)`。
   —— 为什么是 round-robin 而不是连续切块：排序把同前缀（同一个测试家族）排在一起，
     连续切块会让某个分片集中一整片 `test_webui_*`；round-robin 至少把家族摊开。
     两种都确定性；这里是"排序后 round-robin"，不是随机。
5. 每份内文件顺序仍保持排序后的相对顺序。

输出 `shards.json`（不写任何其他文件）。同一次收集、同一个 N ⇒ 逐字节相同的分片。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # agentflow/
TESTS = ROOT / "tests"
#: 数据面（收集原文与计划）仍在 `temp/shards/`；脚本本身在 `scripts/b2/`（可入库）。
DATA = ROOT / "temp" / "shards"


def read_nodeids(path: Path) -> list[str]:
    nodeids = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if "::" in line and not line.startswith(" "):
            nodeids.append(line)
    return nodeids


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--collect", default=str(DATA / "collect_raw.txt"))
    # 主分组缺省 8（2026-11-23：16 逻辑核 / 31.3 GB，每片 WS 0.4–1.1 GB；
    # 4 片最慢 ~44 分钟，8 片 ~22 分钟。要 4 片就显式 --shards 4）。
    ap.add_argument("--shards", type=int, default=8)
    ap.add_argument("--extra-shards", type=int, default=6)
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

    def plan(n: int) -> dict:
        buckets: list[list[str]] = [[] for _ in range(n)]
        for idx, rel in enumerate(files):
            buckets[idx % n].append(rel)
        shards = []
        for i, bucket in enumerate(buckets):
            shards.append(
                {
                    "index": i,
                    "file_count": len(bucket),
                    "test_count": sum(per_file[f] for f in bucket),
                    "source_bytes": sum(sizes[f] for f in bucket),
                    "files": bucket,
                }
            )
        digest_src = "\n".join(
            f"{s['index']}:{','.join(s['files'])}" for s in shards
        ).encode("utf-8")
        return {
            "n": n,
            "plan_sha256": hashlib.sha256(digest_src).hexdigest(),
            "shards": shards,
        }

    primary = plan(args.shards)
    extra = plan(args.extra_shards) if args.extra_shards and args.extra_shards != args.shards else None

    doc = {
        "generated_by": "agentflow/scripts/b2/make_shards.py",
        "criterion": (
            "collect-only nodeids -> group by file -> sort files by POSIX relpath "
            "lexicographic -> round-robin i%N"
        ),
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
        print(
            f"shard {s['index']}: files={s['file_count']:4d} tests={s['test_count']:5d} "
            f"bytes={s['source_bytes']:9d}"
        )
    print("plan_sha256", primary["plan_sha256"])
    print("wrote", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
