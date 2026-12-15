#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""薄边界层两格 (n,k)=(13,8) 与 (14,9)：完备枚举 + 逐图三态判定（枚举器 = reglib7）。

实跑域（报告口径必须与这段逐字一致）：
  格 (n,k) -> 补图度 d = n-1-k = 4。枚举 n 顶点上**全部 d-正则简单图**（含不连通）的同构类；
  对每个代表取补得 k-正则图；只保留「连通且无桥」者；对每张保留的图做完备判定：
  是否存在边定向，使每个顶点都落在某个长度 3 的有向圈（有向三角形）上。

枚举完备性：
  (1) 逐顶点 v=0..n-1 决定「v 与编号更大顶点之间」的邻域，取 res[v] 个尚有余额的更大顶点；
      每条边恰由较小端点决定一次 ⇒ 每个标号 d-正则图恰好生成一次。
  (2) 中间状态 = (邻接位掩码, 剩余度)；同层把「保剩余度同构」的状态合并成一个代表
      （着色精化分桶 + IR 规范形近似键 + 末级小桶内 VF2 精确同构判定，见 reglib7 头部）。
  (3) 剪枝只有 Erdos–Gallai 必要条件（不可图残量才剪）⇒ 不丢解。

标定闸：先验 (9,4)=16 / (10,4)=59 / (11,4)=266 / (12,4)=1547 四个文献值；
  任何一格不符即 exit 3、不跑正式格（枚举器错了跑出来的结论是假的）。

三态：ALL_TRUE / EMPTY / COUNTEREXAMPLE / deadline / state_cap / BUDGET。
"""
import importlib.util
import json
import os
import sys
import time

T0 = time.time()
HERE = os.path.dirname(os.path.abspath(__file__))

SELFCHECK = [((9, 4), 16), ((10, 4), 59), ((11, 4), 266), ((12, 4), 1547)]
SELFCHECK_CAP = 2400.0
CELLS = [(13, 8), (14, 9)]
CAPS = {"13,8": 5400.0, "14,9": 10800.0}
NODE_CAP = 8000000
SOLVE_BUDGET = 3000000


def prog(obj):
    print("PROGRESS: " + json.dumps(obj, ensure_ascii=False), flush=True)


def load_lib():
    cands = [os.path.join(HERE, "reglib7.py"), os.path.abspath("code/exp/reglib7.py")]
    tried = []
    for p in cands:
        tried.append(p)
        if not os.path.exists(p):
            continue
        spec = importlib.util.spec_from_file_location("reglib7", p)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m, p
    raise RuntimeError("reglib7 not found; tried=%r" % (tried,))


def calib_one(lib, n, d, cap):
    t0 = time.time()

    def hook(v, cnt):
        prog({"calib": "%d,%d" % (n, d), "level": v, "states": cnt,
              "elapsed": round(time.time() - t0, 2)})

    states, levels, status = lib.enumerate_classes(
        n, d, node_cap=NODE_CAP, deadline=t0 + cap, hook=hook)
    return {"n": n, "d": d, "status": status, "classes": (len(states) if states is not None else None),
            "elapsed": round(time.time() - t0, 2), "levels": levels}


def run_cell(lib, n, k, cap):
    d = n - 1 - k
    key = "%d,%d" % (n, k)
    t0 = time.time()

    def hook(v, cnt):
        prog({"cell": key, "level": v, "states": cnt, "elapsed": round(time.time() - t0, 2)})

    states, levels, status = lib.enumerate_classes(
        n, d, node_cap=NODE_CAP, deadline=t0 + cap, hook=hook)
    rec = {"n": n, "k": k, "d": d, "gen_status": status,
           "elapsed_gen": round(time.time() - t0, 2),
           "levels_tail": levels[-4:] if levels else []}
    if status != "ok" or states is None:
        rec["status"] = status
        return rec
    rec["d_regular_classes"] = len(states)
    cb = solv = 0
    unsolv = []
    budget = 0
    other = 0
    for idx, st in enumerate(states):
        adj = list(st[0])
        comp = lib.complement(n, adj)
        if not lib.is_connected(n, comp):
            continue
        if not lib.is_bridgeless(n, comp):
            continue
        cb += 1
        try:
            verdict, orient = lib.solvable(n, comp, node_budget=SOLVE_BUDGET)
        except Exception as e:
            other += 1
            rec.setdefault("exceptions", []).append(repr(e))
            continue
        if verdict == "solvable":
            solv += 1
        elif verdict == "unsolvable":
            unsolv.append({"edges": lib.edges_of(n, comp)})
        elif verdict == "budget":
            budget += 1
        else:
            other += 1
        if cb % 2000 == 0:
            prog({"cell": key, "judged": cb, "solvable": solv, "unsolvable": len(unsolv),
                  "budget": budget, "elapsed": round(time.time() - t0, 2)})
    rec.update({"connected_bridgeless": cb, "solvable": solv, "unsolvable": len(unsolv),
                "solve_budget_hit": budget, "other": other,
                "counterexamples": unsolv[:3], "elapsed_total": round(time.time() - t0, 2)})
    if unsolv:
        rec["status"] = "COUNTEREXAMPLE"
    elif cb == 0:
        rec["status"] = "EMPTY"
    elif budget or other:
        rec["status"] = "BUDGET"
    else:
        rec["status"] = "ALL_TRUE"
    return rec


def main():
    lib, src = load_lib()
    prog({"loaded_lib_from": src, "python": sys.version.split()[0]})
    calib = []
    bad = []
    t_c = time.time()
    for ((n, d), expect) in SELFCHECK:
        left = SELFCHECK_CAP - (time.time() - t_c)
        if left <= 5:
            calib.append({"n": n, "d": d, "skipped": "no_time_left"})
            bad.append([n, d])
            continue
        r = calib_one(lib, n, d, min(left, SELFCHECK_CAP))
        r["expected"] = expect
        r["ok"] = (r.get("classes") == expect)
        calib.append(r)
        prog({"selfcheck": r})
        if not r["ok"]:
            bad.append([n, d])
            break
    if bad:
        print("REPRO_RESULT: " + json.dumps({
            "result": "inconclusive", "bound": {"cells": [list(c) for c in CELLS],
                                                   "selfcheck_failed": bad},
            "strategy": "reglib7 enumerate d-regular classes + complement + complete decision (NOT run: calibration failed)",
            "scaling": {"calibration": [{"n": c.get("n"), "d": c.get("d"), "classes": c.get("classes"),
                                          "elapsed": c.get("elapsed"), "status": c.get("status")} for c in calib]},
            "calibration": calib, "per_cell": {}}, ensure_ascii=False), flush=True)
        return 3
    out = {}
    for (n, k) in CELLS:
        key = "%d,%d" % (n, k)
        out[key] = run_cell(lib, n, k, CAPS[key])
        prog({"cell_done": key, "status": out[key].get("status"),
              "classes": out[key].get("d_regular_classes"),
              "cb": out[key].get("connected_bridgeless"),
              "elapsed": out[key].get("elapsed_total") or out[key].get("elapsed_gen")})
    unresolved = [kk for kk, vv in out.items() if vv.get("status") not in ("ALL_TRUE", "EMPTY", "COUNTEREXAMPLE")]
    ce = [kk for kk, vv in out.items() if vv.get("status") == "COUNTEREXAMPLE"]
    res = "refutes" if ce else ("inconclusive" if unresolved else "supports")
    print("REPRO_RESULT: " + json.dumps({
        "result": res,
        "bound": {"cells": [list(c) for c in CELLS], "per_cell_cap_sec": CAPS,
                  "node_cap": NODE_CAP, "solve_node_budget": SOLVE_BUDGET,
                  "search_space": "n 顶点 d-正则简单图（含不连通）的全部同构类，d=n-1-k=4；取补后只判连通无桥的 k-正则图",
                  "calibration": [{"n": c.get("n"), "d": c.get("d"), "classes": c.get("classes"),
                                   "expected": c.get("expected"), "ok": c.get("ok"), "elapsed": c.get("elapsed")} for c in calib],
                  "unresolved": unresolved},
        "strategy": "orderly vertex-by-vertex d-regular class enumeration (Erdos-Gallai pruning + "
                    "residual-degree colored iso merging: WL bucket -> IR canon key -> VF2 exact in small buckets), "
                    "complement to k-regular, filter connected & bridgeless, complete DFS decision "
                    "(MRV over directed-3-cycle covering + arc-consistency propagation)",
        "scaling": {kk: {"gen_status": vv.get("gen_status"), "classes": vv.get("d_regular_classes"),
                         "cb": vv.get("connected_bridgeless"), "elapsed_gen": vv.get("elapsed_gen"),
                         "elapsed_total": vv.get("elapsed_total")} for kk, vv in out.items()},
        "per_cell": {kk: {"status": vv.get("status"), "classes": vv.get("d_regular_classes"),
                          "connected_bridgeless": vv.get("connected_bridgeless"),
                          "solvable": vv.get("solvable"), "unsolvable": vv.get("unsolvable"),
                          "solve_budget_hit": vv.get("solve_budget_hit"),
                          "counterexamples": vv.get("counterexamples")} for kk, vv in out.items()},
    }, ensure_ascii=False), flush=True)
    if ce:
        return 0
    return 0 if not unresolved else 3


if __name__ == "__main__":
    sys.exit(main())
