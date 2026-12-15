#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""(工具探路) reglib3 的规范形去重生成器：在 d=4 的几档上量耗时与逐层规模。

不是数学断言。只回答：用「规范形 canon_key 作完整不变量 + 桶内精确同构」去重后，
(9,4)、(10,4)、(11,4) 各要多少秒、每层保留多少个代表；
据此线性外推 (12,4) 的 1547 个同构类是否在可接受时间内生成。
输出：逐层 PROGRESS + 最后一行 REPRO_RESULT。
"""
import os
import sys
import json
import time
import importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("rl3", os.path.join(HERE, "reglib3.py"))
RL = importlib.util.module_from_spec(spec)
spec.loader.exec_module(RL)

# d-正则简单图（含不连通）的同构类数（文献值，仅作 sanity check）
EXPECT = {(9, 4): 16, (10, 4): 59, (11, 4): 266, (12, 4): 1547}

rows = []
t0 = time.time()
ok = True
for (n, d) in [(9, 4), (10, 4), (11, 4)]:
    trace = {"verbose": True}
    t = time.time()
    err = None
    try:
        gs = RL.gen_d_regular(n, d, verbose=True, trace=trace)
    except Exception as e:
        gs = []
        err = "%s: %s" % (type(e).__name__, e)
    sec = time.time() - t
    st = {"n": n, "d": d, "generated": len(gs), "expected": EXPECT.get((n, d)),
          "match": len(gs) == EXPECT.get((n, d)), "sec": round(sec, 3),
          "level_sizes": trace.get("level_sizes"), "error": err}
    rows.append(st)
    print("PROGRESS: " + json.dumps(st, ensure_ascii=False), flush=True)

payload = {
    "result": "inconclusive",
    "bound": "generation probe only: d=4, n in {9,10,11}; used to extrapolate (12,4)",
    "strategy": "level-wise d-regular generation, dedup by canonical form (individualization-refinement "
                "min adjacency string) + exact backtracking iso inside bucket",
    "scaling": {("%d,%d" % (r["n"], r["d"])): r["sec"] for r in rows},
    "rows": rows,
    "total_sec": round(time.time() - t0, 3),
    "all_match": all(r["match"] for r in rows),
}
print("REPRO_RESULT: " + json.dumps(payload, ensure_ascii=False), flush=True)
sys.exit(0 if all(r["error"] is None for r in rows) else 1)
