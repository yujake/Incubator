#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""(工具探路) 生成器换用「逐点个性化 WL 多重集」作为去重分桶键之后，
重头 (n,d) 上的耗时与同构类计数是否仍与文献值一致。

不是数学断言：只回答「gen_regular_graphs 在本趟实际用到的每个 (n,d) 上要多久、
逐层 kept/最大桶多大、同构类计数是否等于文献值」。
输出：逐层 PROGRESS + 最后一行 REPRO_RESULT。
"""
import os
import sys
import json
import time
import importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("eo", os.path.join(HERE, "exhaust_orient.py"))
EO = importlib.util.module_from_spec(spec)
spec.loader.exec_module(EO)

# d-正则简单图（含不连通）的同构类数：文献已知值，仅作 sanity check
EXPECT = {(4, 0): 1, (5, 0): 1, (6, 0): 1, (7, 0): 1, (8, 0): 1, (9, 0): 1,
          (10, 0): 1, (11, 0): 1, (12, 0): 1,
          (6, 1): 1, (8, 1): 1, (10, 1): 1, (12, 1): 1,
          (7, 2): 2, (8, 2): 3, (9, 2): 4, (10, 2): 5, (11, 2): 6, (12, 2): 9,
          (10, 3): 21, (12, 3): 94,
          (11, 4): 266, (12, 4): 1547}

# 本趟真正要用的 (n,d)：d = n-1-k，k 取遍 k>n/2、k<=n-1、nk 偶数的可行档
PAIRS = []
for n in range(4, 13):
    for k in range(n // 2 + 1, n):
        if (n * k) % 2 == 0:
            d = n - 1 - k
            if (n, d) not in PAIRS:
                PAIRS.append((n, d))

rows = []
all_ok = True
for (n, d) in PAIRS:
    t0 = time.time()
    trace = {"verbose": True}
    err = None
    try:
        gs = EO.gen_regular_graphs(n, d, trace=trace)
    except RuntimeError as e:
        gs = []
        err = str(e)
    sec = time.time() - t0
    exp = EXPECT.get((n, d))
    ok = (exp is not None and len(gs) == exp) or (exp is None and len(gs) > 0)
    if not ok or err is not None:
        all_ok = False
    row = {"n": n, "d": d, "k": n - 1 - d, "expected": exp, "generated": len(gs),
           "match": ok, "sec": round(sec, 3), "max_bucket": trace.get("max_bucket"),
           "level_sizes": trace.get("level_sizes"), "error": err}
    rows.append(row)
    print("PROGRESS: " + json.dumps(row, ensure_ascii=False), flush=True)

payload = {
    "result": "inconclusive",
    "bound": {"pairs": [[r["n"], r["d"]] for r in rows],
              "expected_source": "known counts of unlabeled d-regular simple graphs (sanity only)"},
    "strategy": "orderly level-wise generation of d-regular graphs, bucketed by per-vertex-individualized WL multiset (_pwl_key), exact colored backtracking isomorphism inside buckets",
    "scaling": {"per_pair_sec": {"%d,%d" % (r["n"], r["d"]): r["sec"] for r in rows},
                "total_sec": round(sum(r["sec"] for r in rows), 3)},
    "all_counts_match": all_ok,
    "rows": rows,
}
print("REPRO_RESULT:" + json.dumps(payload, ensure_ascii=False), flush=True)
