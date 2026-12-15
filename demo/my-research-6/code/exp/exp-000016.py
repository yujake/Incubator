#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E 实验收尾：只跑上一趟没判完的行（n=11,k=6；n=12,k=7..11），逐 (n,k) 预算放宽。

判定：先查是否有顶点不含于任何三角形（有 ⇒ 该论证对定向空间完整，任何定向下它都不在有向三角形上），
否则 Tseitin 编码 + 自写完整 DPLL（tt_solver2.sat_orient；node_cap 用尽记 unknown，不当 False）。
枚举：tt_graphs.enum_regular（同构类代表集；k>n/2 走补图 (n-1-k)-正则再取补回原图，重判连通/无桥）。
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.getcwd(), "code", "exp"))
from tt_graphs import (enum_regular, connected, bridgeless, complement,  # noqa: E402
                       degrees, edge_list)
from tt_solver2 import triangles, sat_orient  # noqa: E402

T0 = time.time()
ROWS = []
OUT = os.path.join("out", "experiments", "tt-finish")
os.makedirs(OUT, exist_ok=True)


def g_thr(n):
    if n % 2 == 0:
        return n // 2 + 1
    k = n // 2 + 1
    return k + 1 if k % 2 else k


def solve_graph(G, n):
    tris = triangles(G, n)
    have = [False] * n
    for (a, b, c) in tris:
        have[a] = have[b] = have[c] = True
    for v in range(n):
        if not have[v]:
            return "refutes", {"reason": "vertex_in_no_triangle", "vertex": v,
                               "n_triangles": len(tris)}
    s, nodes = sat_orient(G, n)
    nv = nodes if isinstance(nodes, int) else 0
    if s is None:
        return "unknown", {"reason": "dpll_node_cap", "nodes": nv}
    if s is False:
        return "refutes", {"reason": "dpll_unsat_no_orientation", "nodes": nv}
    return "supports", {"nodes": nv, "n_triangles": len(tris)}


def row_for(n, k, budget):
    t1 = time.time()
    dl = t1 + budget
    kk = min(k, n - 1 - k)
    comp = (kk != k)
    row = {"n": n, "k": k, "enum_degree": kk, "via_complement": comp,
           "g_n": g_thr(n), "expected": "ALL_TRUE" if k >= g_thr(n) else "COUNTEREXAMPLE"}
    gs, st = enum_regular(n, kk, clock=time.time, deadline=dl)
    row["enum_candidates"] = st.get("candidates")
    row["classes_by_level"] = st.get("classes_by_level")
    if gs is None:
        row.update({"verdict": "UNKNOWN", "reason": "enumeration_incomplete",
                    "enum_stats": st})
        return row
    row["classes_total"] = len(gs)
    cand = []
    for g in gs:
        G = complement(g, n) if comp else g
        if connected(G, n) and bridgeless(G, n):
            cand.append(G)
    row["connected_bridgeless"] = len(cand)
    if not cand:
        row["verdict"] = "EMPTY"
        return row
    cnt = {"supports": 0, "refutes": 0, "unknown": 0}
    wit = None
    nmax = 0
    ncut = 0
    for G in cand:
        if time.time() > dl:
            cnt["unknown"] += 1
            ncut += 1
            continue
        s, info = solve_graph(G, n)
        nv = info.get("nodes", 0) if isinstance(info, dict) else 0
        nmax = max(nmax, nv if isinstance(nv, int) else 0)
        cnt[s] += 1
        if s == "refutes" and wit is None:
            wit = {"edges": edge_list(G, n),
                   "degrees": sorted(set(degrees(G, n))),
                   "n_vertices": n, "connected": True, "bridgeless": True,
                   "why": info}
    row["counts"] = cnt
    row["dpll_nodes_max"] = nmax
    if cnt["refutes"]:
        row["verdict"] = "COUNTEREXAMPLE"
        row["counterexample"] = wit
    elif cnt["unknown"]:
        row["verdict"] = "UNKNOWN"
        row["reason"] = "deadline_or_node_cap"
        row["untested"] = ncut
    else:
        row["verdict"] = "ALL_TRUE"
    return row


def main():
    budget = float(sys.argv[1]) if len(sys.argv) > 1 else 900.0
    pairs = [(11, 6), (12, 7), (12, 8), (12, 9), (12, 10), (12, 11)]
    for (n, k) in pairs:
        t1 = time.time()
        row = row_for(n, k, budget)
        row["secs"] = round(time.time() - t1, 1)
        ROWS.append(row)
        key = ("n", "k", "verdict", "expected", "classes_total",
               "connected_bridgeless", "secs")
        print("PROGRESS: " + json.dumps({x: row[x] for x in key if x in row},
                                        ensure_ascii=False), flush=True)
        with open(os.path.join(OUT, "rows.json"), "w", encoding="utf-8") as f:
            json.dump(ROWS, f, ensure_ascii=False, indent=1)
    unk = [r for r in ROWS if r["verdict"] == "UNKNOWN"]
    ref = [r for r in ROWS if r["verdict"] == "COUNTEREXAMPLE"]
    res = "inconclusive" if unk else ("refutes" if ref else "supports")
    rr = {"result": res,
          "bound": "n=11 k=6; n=12 k=7..11（补齐 n=4..12 真值表的剩余行）",
          "strategy": ("exhaustive enumeration of k-regular iso classes "
                       "(complement when k>n/2) + vertex-in-no-triangle refutation "
                       "or Tseitin+complete DPLL"),
          "scaling": {"rows": [{"n": r["n"], "k": r["k"], "verdict": r["verdict"],
                                "expected": r.get("expected"),
                                "classes": r.get("classes_total"),
                                "cb": r.get("connected_bridgeless"),
                                "secs": r.get("secs"),
                                "candidates": r.get("enum_candidates")} for r in ROWS],
                      "unknown": len(unk), "refuted": len(ref),
                      "total_secs": round(time.time() - T0, 1)},
          "checked_all_rows": len(unk) == 0}
    if ref:
        rr["counterexample"] = ref[0]["counterexample"]
    print("REPRO_RESULT: " + json.dumps(rr, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
