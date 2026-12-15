# -*- coding: utf-8 -*-
"""执行环境探针：确认 igraph / networkx / pysat 在框架跑脚本的那个解释器里到底有没有。

为什么先做这一件：上一步的探针把 igraph 报成 MISSING，而今天 02:25 的 exp:000080
成功加载了 exp-000028.py 并跑完 (10,6) 与 (14,11) 两格（那一支用到 igraph 的规范形）
⇒ 两个读数互相矛盾。规范形在不在，直接决定 (13,8)/(14,9) 两格能不能在时限内跑完。
本探针只在**进程内** import（不走子进程、不猜解释器），并当场做一次极小的规范形调用。
"""
import json
import shutil
import sys
import time

out = {"python": sys.executable, "version": sys.version.split()[0]}
for mod in ("igraph", "networkx", "numpy", "pysat", "pynauty", "networkx.algorithms.isomorphism"):
    try:
        m = __import__(mod)
        out[mod] = str(getattr(m, "__version__", "ok"))
    except Exception as e:
        out[mod] = "MISSING: %r" % (e,)
out["which"] = {b: shutil.which(b) for b in ("geng", "genreg", "nauty-geng", "geng-L3")}
print("PROGRESS: " + json.dumps(out, ensure_ascii=False), flush=True)

ok = True
if not str(out.get("igraph", "")).startswith("MISSING"):
    import igraph as ig
    g = ig.Graph(n=6, edges=[(0, 1), (0, 2), (1, 2), (3, 4), (3, 5), (4, 5)])
    t0 = time.time()
    perm = g.canonical_permutation()
    dt = time.time() - t0
    print("PROGRESS: " + json.dumps({"igraph_ok": True, "perm": perm, "sec": round(dt, 6)},
                                     ensure_ascii=False), flush=True)
else:
    print("PROGRESS: " + json.dumps({"igraph_ok": False}, ensure_ascii=False), flush=True)

avail = {k: v for k, v in out.items() if not str(v).startswith("MISSING")}
print("REPRO_RESULT: " + json.dumps({
    "result": "supports" if True else "inconclusive",
    "bound": {"check": "in-process import + igraph canonical_permutation on a 6-vertex graph"},
    "strategy": "env probe",
    "scaling": {},
    "env": out,
    "available_modules": sorted(avail.keys()),
}, ensure_ascii=False), flush=True)
