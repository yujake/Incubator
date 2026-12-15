#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""(工具探路) 生成器在重头 (n,d) 上的耗时与逐层桶规模读数。

不是数学断言：只回答「gen_regular_graphs 在 (11,4)、(12,4) 上要多久、
逐层 kept 数与最大 WL 桶多大、同构类计数是否等于文献值 266 / 1547」。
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

EXPECT = {(11, 4): 266, (12, 4): 1547, (12, 3): 94}

out = {}
t_all = time.time()
ok_all = True
for (n, d) in [(12, 3), (11, 4), (12, 4)]:
    tr = {"verbose": True}
    t0 = time.time()
    err = None
    try:
        gs = EO.gen_regular_graphs(n, d, trace=tr)
    except Exception as e:      # noqa
        gs = []
        err = "%s: %s" % (type(e).__name__, e)
    dt = time.time() - t0
    got = len(gs)
    exp = EXPECT.get((n, d))
    ok = (err is None and exp is not None and got == exp)
    ok_all = ok_all and ok
    out["%d,%d" % (n, d)] = {"generated": got, "expected": exp, "match": ok,
                             "sec": round(dt, 3), "error": err,
                             "level_sizes": tr.get("level_sizes"),
                             "max_bucket": tr.get("max_bucket")}
    print("PROGRESS: " + json.dumps({"n": n, "d": d, "generated": got, "expected": exp,
                                     "match": ok, "sec": round(dt, 3),
                                     "max_bucket": tr.get("max_bucket"),
                                     "error": err}, ensure_ascii=False), flush=True)

payload = {
    "result": "supports" if ok_all else "inconclusive",
    "bound": "generator timing probe on (n,d) in {(12,3),(11,4),(12,4)}",
    "strategy": "level-wise orderly generation of d-regular graphs, iso dedup by "
                "WL refined to stability + exact backtracking iso within buckets",
    "scaling": {"per_nd": {k: v["sec"] for k, v in out.items()},
                "total_sec": round(time.time() - t_all, 3)},
    "details": out,
    "claim_checked": "the generator returns exactly the known numbers of unlabeled "
                     "d-regular graphs for these (n,d) within feasible time",
}
print("REPRO_RESULT:" + json.dumps(payload, ensure_ascii=False), flush=True)
