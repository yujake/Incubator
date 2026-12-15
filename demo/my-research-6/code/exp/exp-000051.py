#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""exp:000028 的**补格**实验（复用已验证的 v1 模块，不重写生成/判定代码）。

背景：exp:000028（脚本 code/exp/exp-nt14.py）作用域声明 28 格，实际解析 27 格，
  (13,8) 在单格 420s 上限下未解析；且 n 为偶数时 nk 恒为偶 ⇒ n=14 的可行格是
  k=8..13 全 6 格，原脚本只做了 (14,10)(14,12)，漏了 (14,9)(14,11)(14,13)。
  V 的会审（手稿 000040，defect_step=3）点的正是这两条。

本脚本只跑这 4 个补格，全部调用 v1 模块里的 run_cell（同一份生成器 + 同一份三路完备判定），
  (14,8)（d=5，14 顶点 5-正则，文献类数 3,459,386）与 (14,9)（d=4，88,168 类）
  若在本机预算内跑不完，如实落 class_cap / timeout，并在 REPRO_RESULT 的 bound 里写清。
"""
import importlib.util
import json
import sys
import time
import traceback

SRC = "code/exp/exp-nt14.py"
CELLS = [(14, 13), (14, 11), (13, 8), (14, 9)]
CAPS = {"14,13": 60.0, "14,11": 180.0, "13,8": 1500.0, "14,9": 2400.0}
CLASS_CAP = 250000


def load_mod():
    spec = importlib.util.spec_from_file_location("v1mod", SRC)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def main():
    try:
        m = load_mod()
    except Exception:
        print("FATAL: " + json.dumps({"trace": traceback.format_exc()[-2000:]},
                                     ensure_ascii=False), flush=True)
        return 2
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
                  "unresolved": bad},
        "strategy": "reuse validated v1 module: complement d-regular class enumeration "
                    "(layerwise construction + degree feasibility pruning + 1-WL/2-WL "
                    "invariant bucketing + exact colored-iso dedup) ; per-graph complete "
                    "3-way decision (witness CSP / pysat Glucose3 / 2^|E| brute for |E|<=16) "
                    "; complement back to k-regular, filter connected & bridgeless",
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
