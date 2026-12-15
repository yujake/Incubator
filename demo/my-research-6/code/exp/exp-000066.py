#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""exp:000028 的**补格**实验（复用已验证的 v1 模块，不重写生成/判定代码）。

为什么有这一版：exp:000051 用相对路径 import v1 源文件失败（FileNotFoundError）——
  因为框架在登记实验时把源脚本按号落盘（code/exp/exp-nt14.py -> code/exp/exp-000028.py），
  原文件名已不在盘上。这里改为「按候选绝对路径逐个探测」。

只跑 exp:000028 里没解析的 4 个补格：(13,8) d=4、(14,9) d=4、(14,11) d=2、(14,13) d=0，
  全部调用 v1 模块的 run_cell（同一份 d-正则补图同构类生成器 + 同一份三路完备判定）。
  n 为偶数时 nk 恒为偶 ⇒ n=14 的可行格是 k=8..13 全 6 格；(14,8) d=5 不在本脚本内。
  跑不动的格如实落 time_cap / class_cap，不冒充结论。
"""
import importlib.util
import json
import os
import sys
import time
import traceback

CELLS = [(14, 13), (14, 11), (13, 8), (14, 9)]
CAPS = {"14,13": 90.0, "14,11": 240.0, "13,8": 1500.0, "14,9": 2400.0}
CLASS_CAP = 250000
CANDIDATES = ["code/exp/exp-000028.py", "code/exp/exp-nt14.py"]


def find_src():
    here = os.path.dirname(os.path.abspath(__file__))
    tried = []
    for c in CANDIDATES:
        for p in (os.path.join(os.getcwd(), c), os.path.join(os.path.dirname(here), os.pardir, c), c):
            p = os.path.abspath(p)
            tried.append(p)
            if os.path.isfile(p):
                return p, tried
    return None, tried


def load_mod():
    src, tried = find_src()
    if src is None:
        raise RuntimeError("v1 module not found; tried: %s" % (tried,))
    spec = importlib.util.spec_from_file_location("v1mod", src)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m, src


def main():
    try:
        m, src = load_mod()
    except Exception:
        print("FATAL: " + json.dumps({"trace": traceback.format_exc()[-2500:]},
                                     ensure_ascii=False), flush=True)
        return 2
    print("PROGRESS: " + json.dumps({"loaded_v1_from": src}, ensure_ascii=False), flush=True)
    out = {}
    bad = []
    for (n, k) in CELLS:
        key = "%d,%d" % (n, k)
        t0 = time.time()
        cap = CAPS[key]
        try:
            rec = m.run_cell(n, k, deadline=t0 + cap, class_cap=CLASS_CAP)
        except Exception as e:
            rec = {"n": n, "k": k, "d": n - 1 - k, "status": "exception",
                   "detail": repr(e), "trace": traceback.format_exc()[-600:]}
        rec["elapsed"] = round(time.time() - t0, 3)
        out[key] = {kk: vv for kk, vv in rec.items() if kk != "gen"}
        if rec.get("status") not in ("ALL_TRUE", "EMPTY", "COUNTEREXAMPLE"):
            bad.append([n, k])
        print("PROGRESS: " + json.dumps({
            "n": n, "k": k, "d": n - 1 - k, "status": rec.get("status"),
            "d_regular_classes": rec.get("d_regular_classes"),
            "connected_bridgeless": rec.get("connected_bridgeless"),
            "solvable": rec.get("solvable"), "unsolvable": rec.get("unsolvable"),
            "brute_checked": rec.get("brute_checked"),
            "detail": rec.get("detail"), "elapsed": rec["elapsed"]},
            ensure_ascii=False), flush=True)

    ce = [v for v in out.values() if v.get("status") == "COUNTEREXAMPLE"]
    if ce:
        res = "refutes"
    elif bad:
        res = "inconclusive"
    else:
        res = "supports"
    print("TABLE: " + json.dumps({"per_cell": out, "unresolved": bad},
                                 ensure_ascii=False), flush=True)
    print("REPRO_RESULT: " + json.dumps({
        "result": res,
        "bound": {"cells": [list(c) for c in CELLS],
                  "class_cap": CLASS_CAP,
                  "per_cell_cap_sec": CAPS,
                  "unresolved": bad,
                  "v1_module_used": src},
        "strategy": "reuse validated v1 module (complement d-regular class enumeration: "
                    "layerwise construction + degree feasibility pruning + WL invariant "
                    "bucketing + exact colored-iso dedup; per-graph complete decision via "
                    "witness CSP / pysat Glucose3 / 2^|E| brute for |E|<=16; complement back "
                    "to k-regular, filter connected & bridgeless)",
        "scaling": {kk: vv.get("elapsed") for kk, vv in out.items()},
        "per_cell": {kk: {"status": vv.get("status"),
                          "classes": vv.get("d_regular_classes"),
                          "connected_bridgeless": vv.get("connected_bridgeless"),
                          "solvable": vv.get("solvable"),
                          "unsolvable": vv.get("unsolvable"),
                          "detail": vv.get("detail")}
                     for kk, vv in out.items()},
        "counterexamples": [{"cell": kk, "ce": vv.get("counterexample")}
                            for kk, vv in out.items() if vv.get("status") == "COUNTEREXAMPLE"],
    }, ensure_ascii=False), flush=True)
    return 0 if res == "supports" else 3


if __name__ == "__main__":
    sys.exit(main())
