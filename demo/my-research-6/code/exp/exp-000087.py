#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""薄边界层两格 (n,k) = (13,8) 与 (14,9)：完备枚举 + 逐图三态判定。

实跑域（报告口径必须与这段逐字一致）：
  格 (n,k) -> 补图度 d = n-1-k = 4。枚举 n 个顶点上**全部 d-正则简单图**（含不连通）
  的同构类；对每个代表取补得 k-正则图；只保留「连通且无桥」的；对每张保留的图做完备判定：
  是否存在边定向，使每个顶点都落在某个长度 3 的有向圈（有向三角形）上。

枚举完备性（不丢类的理由）：
  (1) 按 v = 0,1,...,n-1 逐顶点决定「v 与编号更大顶点之间」的邻域，取 res[v] 个尚有余额的
      更大编号顶点；每条边恰由它的较小端点决定一次 => 每个标号 d-正则图恰好被生成一次。
  (2) 中间状态 = (邻接位掩码, 剩余度)；同层内把「着色同构（颜色=剩余度）」的状态合并成一个
      代表：若 A 与 B 保剩余度同构，则 B 的任一完成图 G_B 经该同构拉回得 G_A，A 是 G_A 的
      诱导部分图，且 G_A 中编号 < v 的顶点的邻域已全在 A 里（剩余度为 0），故 G_A 中每个顶点
      的新增邻边只连向编号更大的顶点 => G_A 可从 A 按同一规则生成。故合并不丢任何最终类。
  (3) 剪枝只有一条：剩余度序列在「更大编号顶点」上须满足 Erdos–Gallai 必要条件；被剪掉的
      都是不可图的残量 => 不丢解。
  (4) 去重两级：先按 WL 不变量分桶（同构 => 同桶），桶内用自写 individualization–refinement
      规范形（不用 igraph：本机 igraph 缺失，见 exp:000085）精确去重。

判定完备性：
  DFS 取尚未覆盖的顶点（MRV：可用有向三角形最少者），枚举含它的三角形及其两种循环定向，
  逐边做定向一致性传播，冲突即回溯。任一合法定向都对应一族覆盖 V 的有向三角形，DFS 枚举了
  这一族的所有取法 => 完备。找不到即不可解（UNSOLVABLE，就是反例）。

三态：ALL_TRUE / EMPTY（该格没有连通无桥的 k-正则图）/ COUNTEREXAMPLE（有不可解图）/
      deadline / state_cap / BUDGET（判定器撞节点预算，未定）。
"""
import importlib.util
import json
import os
import time

T0 = time.time()
HERE = os.path.dirname(os.path.abspath(__file__))

SELFCHECK = [((9, 4), 16), ((10, 4), 59), ((11, 4), 266), ((12, 4), 1547)]
SELFCHECK_CAP = 900.0
CELLS = [(13, 8), (14, 9)]
CAPS = {"13,8": 7200.0, "14,9": 12600.0}
NODE_CAP = 8000000
SOLVE_BUDGET = 2000000


def prog(obj):
    print("PROGRESS: " + json.dumps(obj, ensure_ascii=False), flush=True)


def load_lib():
    cands = [os.path.join(HERE, "reglib5.py"), os.path.abspath("code/exp/reglib5.py")]
    tried = []
    for p in cands:
        tried.append(p)
        if not os.path.exists(p):
            continue
        spec = importlib.util.spec_from_file_location("reglib5", p)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m, p
    raise RuntimeError("reglib5 not found; tried=%r" % (tried,))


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
           "levels": levels[-4:] if levels else []}
    if status != "ok":
        rec["status"] = status
        return rec
    rec["d_regular_classes"] = len(states)
    cb = 0
    solv = 0
    verr = 0
    budget = 0
    unsolv = []
    t1 = time.time()
    for (adj, res) in states:
        comp = lib.complement(n, list(adj))
        if not lib.is_connected(n, comp):
            continue
        if not lib.is_bridgeless(n, comp):
            continue
        cb += 1
        st, orient = lib.solvable(n, comp, node_budget=SOLVE_BUDGET)
        if st == "solvable":
            ok = lib.verify_orientation(n, comp, orient)
            if ok:
                solv += 1
            else:
                verr += 1
        elif st == "unsolvable":
            if len(unsolv) < 5:
                unsolv.append(lib.edges_of(n, comp))
        else:
            budget += 1
    rec["connected_bridgeless"] = cb
    rec["solvable"] = solv
    rec["unsolvable"] = len(unsolv) if unsolv else 0
    rec["verify_fail"] = verr
    rec["budget"] = budget
    rec["elapsed_decide"] = round(time.time() - t1, 2)
    rec["elapsed_total"] = round(time.time() - t0, 2)
    if unsolv:
        rec["status"] = "COUNTEREXAMPLE"
        rec["counterexample_edges"] = unsolv[0]
    elif cb == 0:
        rec["status"] = "EMPTY"
    elif budget:
        rec["status"] = "BUDGET"
    elif verr:
        rec["status"] = "SELFTEST_FAIL"
    else:
        rec["status"] = "ALL_TRUE"
    return rec


def main():
    try:
        lib, src = load_lib()
    except Exception:
        prog({"fatal": "cannot load reglib5"})
        print("REPRO_RESULT: " + json.dumps(
            {"result": "inconclusive", "bound": {}, "strategy": "n/a", "scaling": {},
             "reason": "reglib5 加载失败"}, ensure_ascii=False), flush=True)
        return 2
    prog({"loaded_lib_from": src})

    selfcheck = []
    sc_ok = True
    for (n, d), expect in SELFCHECK:
        t0 = time.time()
        states, _lv, status = lib.enumerate_classes(
            n, d, node_cap=NODE_CAP, deadline=time.time() + SELFCHECK_CAP)
        got = len(states) if status == "ok" else None
        good = (got == expect)
        item = {"n": n, "d": d, "got": got, "expected": expect, "ok": good,
                "status": status, "elapsed": round(time.time() - t0, 2)}
        selfcheck.append(item)
        prog({"selfcheck": item})
        if not good:
            sc_ok = False
            break
    if not sc_ok:
        print("REPRO_RESULT: " + json.dumps(
            {"result": "inconclusive",
             "bound": {"selfcheck": selfcheck, "cells": [list(c) for c in CELLS]},
             "strategy": "self-contained IR-canonical d-regular class enumeration + per-graph complete decision",
             "scaling": {"selfcheck": selfcheck},
             "reason": "枚举器自检未通过（同构类计数与文献值不符）=> 不得据此下任何结论"},
            ensure_ascii=False), flush=True)
        return 3

    out = {}
    for (n, k) in CELLS:
        rec = run_cell(lib, n, k, CAPS["%d,%d" % (n, k)])
        out["%d,%d" % (n, k)] = rec
        prog({"cell_done": rec})

    ce = [kk for kk, vv in out.items() if vv.get("status") == "COUNTEREXAMPLE"]
    bad = [kk for kk, vv in out.items()
           if vv.get("status") not in ("ALL_TRUE", "EMPTY", "COUNTEREXAMPLE")]
    if ce:
        res = "refutes"
    elif bad:
        res = "inconclusive"
    else:
        res = "supports"

    payload = {
        "result": res,
        "bound": {"cells": [list(c) for c in CELLS],
                  "per_cell_cap_sec": CAPS,
                  "node_cap": NODE_CAP,
                  "solve_node_budget": SOLVE_BUDGET,
                  "unresolved": bad,
                  "selfcheck": selfcheck,
                  "domain": "补图度 d=n-1-k=4 的全部 d-正则简单图同构类（含不连通）；取补后只保留连通且无桥的 k-正则图"},
        "strategy": "self-contained d-regular isomorphism-class enumeration (vertex-wise construction "
                    "+ Erdos-Gallai pruning + WL bucketing + individualization-refinement canonical form) "
                    "+ complement + connected/bridgeless filter + complete witness-CSP decision",
        "scaling": {kk: {"elapsed_gen": vv.get("elapsed_gen"),
                         "elapsed_decide": vv.get("elapsed_decide"),
                         "elapsed_total": vv.get("elapsed_total"),
                         "status": vv.get("status"),
                         "levels_tail": vv.get("levels")} for kk, vv in out.items()},
        "per_cell": {kk: {kk2: vv2 for kk2, vv2 in vv.items() if kk2 != "levels"}
                     for kk, vv in out.items()},
        "elapsed_total": round(time.time() - T0, 2),
    }
    if ce:
        payload["counterexample"] = {kk: out[kk].get("counterexample_edges") for kk in ce}
    print("REPRO_RESULT: " + json.dumps(payload, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
