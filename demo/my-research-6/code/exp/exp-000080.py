#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""T(n,k) 补格 v4：只跑两个还没解析的格 —— (13,8) 与 (14,11)，复用已验证的 v1 模块。

为什么是这两个格：
  exp:000028（v1）作用域 28 格、解析 27 格，缺 (13,8)（d=4，单格 420s 不够）。
  exp:000066（supp2）里 (13,8) 生成到第 11 层耗 1727s 仍未完成（单格上限 1500s）。
  n=14 时 nk 恒为偶 ⇒ n=14 的可行格是 k=8..13 全 6 格；v1 只做了 (14,10)(14,12)，
  (14,13) 在 exp:000066 里已解析为 ALL_TRUE（1 类），(14,11)（d=2）与 (14,9)/(14,8) 未做。
  本脚本补 (14,11)（d=2，10 类，秒级）与 (13,8)（d=4，文献类数 10778，给足 3000s）。
  (14,9) d=4（文献类数 88168，约 13 顶点 4-正则的 8 倍）与 (14,8) d=5（约 3,459,386）
  **不在**本脚本内：按成本曲线外推远超单次预算，如实作 space 报告、不冒充结论。

自检：先跑 (10,6)（补图 d=3，文献：3-正则 10 顶点 21 个同构类），类数必须等于 21，
  否则整体报错退出、不冒充结论。

判定：每张原图多路完备判定且必须同结论
  (A) 见证 CSP（精确回溯 + 前向检查 + MRV）
  (B) SAT（pysat Glucose3；缺库退自写完整 DPLL）
  (C) |E|<=16 时再加全部 2^|E| 种定向的暴力枚举
  可解图把见证合成实定向、未定边任意补全、再逐顶点独立复核有向三角形存在。

诚实条款：跑不动的格落 time_cap / class_cap，result 记 inconclusive；
  只有 (13,8)、(14,11) 两格都解析为 ALL_TRUE/EMPTY/COUNTEREXAMPLE 时 result 才为 supports。
"""
import importlib.util
import json
import os
import sys
import time
import traceback

T0 = time.time()
CELLS = [(14, 11), (13, 8)]
CAPS = {"14,11": 180.0, "13,8": 3000.0}
CLASS_CAP = 400000
SELFCHECK_CELL = (10, 6)
SELFCHECK_EXPECT_CLASSES = 21
SELFCHECK_CAP = 240.0


def load_mod():
    here = os.path.dirname(os.path.abspath(__file__))
    cands = [os.path.join(here, "exp-nt14.py"),
             os.path.join(here, "exp-000028.py"),
             os.path.abspath("code/exp/exp-nt14.py"),
             os.path.abspath("code/exp/exp-000028.py")]
    tried = []
    for p in cands:
        tried.append(p)
        if not os.path.exists(p):
            continue
        try:
            spec = importlib.util.spec_from_file_location("v1mod", p)
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
            return m, p
        except Exception as e:
            tried.append("load_fail %s: %r" % (p, e))
    raise RuntimeError("cannot load v1 module; tried=%r" % (tried,))


def run_one(m, n, k, cap):
    key = "%d,%d" % (n, k)
    t0 = time.time()
    try:
        rec = m.run_cell(n, k, deadline=t0 + cap, class_cap=CLASS_CAP)
    except Exception as e:
        rec = {"n": n, "k": k, "d": n - 1 - k, "status": "exception",
               "detail": repr(e), "trace": traceback.format_exc()[-600:]}
    rec["elapsed"] = round(time.time() - t0, 3)
    slim = {kk: vv for kk, vv in rec.items() if kk not in ("gen", "trace")}
    print("PROGRESS: " + json.dumps(slim, ensure_ascii=False), flush=True)
    return slim


def main():
    try:
        m, src = load_mod()
    except Exception:
        print("FATAL: " + json.dumps({"trace": traceback.format_exc()[-2000:]},
                                     ensure_ascii=False), flush=True)
        return 2
    print("PROGRESS: " + json.dumps({"loaded_v1_from": src}, ensure_ascii=False), flush=True)

    # ---- 自检：已知类数必须对上 ----
    sc = run_one(m, SELFCHECK_CELL[0], SELFCHECK_CELL[1], SELFCHECK_CAP)
    sc_classes = sc.get("d_regular_classes")
    selfcheck_ok = (sc_classes == SELFCHECK_EXPECT_CLASSES)
    print("PROGRESS: " + json.dumps({"selfcheck": {"cell": list(SELFCHECK_CELL),
                                                  "classes": sc_classes,
                                                  "expected": SELFCHECK_EXPECT_CLASSES,
                                                  "ok": selfcheck_ok}}, ensure_ascii=False), flush=True)
    if not selfcheck_ok:
        print("REPRO_RESULT: " + json.dumps({
            "result": "inconclusive",
            "bound": {"cells": [list(c) for c in CELLS], "selfcheck_failed": True},
            "strategy": "reuse v1 module (complement d-regular class enumeration + 3-way complete decision)",
            "scaling": {"selfcheck": sc.get("elapsed")},
            "per_cell": {},
            "selfcheck": {"cell": list(SELFCHECK_CELL), "classes": sc_classes,
                          "expected": SELFCHECK_EXPECT_CLASSES, "ok": False},
        }, ensure_ascii=False), flush=True)
        return 4

    out = {}
    bad = []
    for (n, k) in CELLS:
        key = "%d,%d" % (n, k)
        rec = run_one(m, n, k, CAPS[key])
        out[key] = rec
        if rec.get("status") not in ("ALL_TRUE", "EMPTY", "COUNTEREXAMPLE"):
            bad.append([n, k])

    ce = [kk for kk, vv in out.items() if vv.get("status") == "COUNTEREXAMPLE"]
    if ce:
        res = "refutes"
    elif bad:
        res = "inconclusive"
    else:
        res = "supports"

    print("TABLE: " + json.dumps({"per_cell": out, "unresolved": bad}, ensure_ascii=False), flush=True)
    print("REPRO_RESULT: " + json.dumps({
        "result": res,
        "bound": {"cells": [list(c) for c in CELLS],
                  "per_cell_cap_sec": CAPS,
                  "class_cap": CLASS_CAP,
                  "unresolved": bad,
                  "selfcheck": {"cell": list(SELFCHECK_CELL), "classes": sc_classes,
                                "expected": SELFCHECK_EXPECT_CLASSES, "ok": True},
                  "not_attempted_here": {"14,9": "d=4, lit classes 88168 (8x of 13-vertex d=4)",
                                         "14,8": "d=5, lit classes 3459386"}},
        "strategy": "reuse validated v1 module: complement d-regular class enumeration (layerwise "
                    "construction + degree feasibility pruning + 1-WL/2-WL invariant bucketing + "
                    "exact colored-iso dedup), complement back to k-regular, filter connected & "
                    "bridgeless; per-graph complete multi-way decision (witness CSP / pysat "
                    "Glucose3 / 2^|E| brute for |E|<=16)",
        "scaling": {kk: {"elapsed": vv.get("elapsed"), "status": vv.get("status")}
                    for kk, vv in out.items()},
        "per_cell": {kk: {"status": vv.get("status"),
                          "classes": vv.get("d_regular_classes"),
                          "connected_bridgeless": vv.get("connected_bridgeless"),
                          "solvable": vv.get("solvable"),
                          "unsolvable": vv.get("unsolvable"),
                          "brute_checked": vv.get("brute_checked"),
                          "detail": vv.get("detail")}
                     for kk, vv in out.items()},
        "counterexamples": [{"cell": kk, "ce": vv.get("counterexample")}
                            for kk, vv in out.items() if vv.get("status") == "COUNTEREXAMPLE"],
        "runtime_sec": round(time.time() - T0, 3),
    }, ensure_ascii=False), flush=True)
    return 0 if res == "supports" else 3


if __name__ == "__main__":
    try:
        rc = main()
    except Exception:
        print("FATAL: " + json.dumps({"trace": traceback.format_exc()[-2500:]},
                                     ensure_ascii=False), flush=True)
        rc = 2
    sys.exit(rc)
