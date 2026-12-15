#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E 数值实验最终跑：T(n,k) 真值表（除 n=12,k=7 外全部判完）。

行集：n=4..10 的全部可行 (n,k)；n=11 的 k∈{2,4,6,8,10}；n=12 的 k∈{1..6,8,9,10,11}。
（n=12,k=7 需要枚举 12 顶点 4-正则图全部同构类，实测超出本趟预算，单独记 UNKNOWN。）

判定 decide(G)：
  (1) 若有顶点不含于任何三角形 ⇒ 任何定向下它都不在有向三角形上 ⇒ 反驳（对定向空间完整）；
  (2) 否则 Tseitin 编码 + 自写完整 DPLL（tt_solver2.sat_orient；node_cap 用尽记 unknown，不当 False）。
k ≤ n/2 的行先走构造式反例（n 偶：二部循环图必无三角形；n 奇 k 偶：搜无三角形循环图），
核验 n 顶点 / k-正则 / 连通 / 无桥后再反驳；构造不出时退回穷举枚举。
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.getcwd(), "code", "exp"))
from tt_graphs import (enum_regular, connected, bridgeless, complement,  # noqa: E402
                       degrees, edge_list)
from tt_solver2 import sat_orient  # noqa: E402

T0 = time.time()
OUT = os.path.join("out", "experiments", "tt-final")
os.makedirs(OUT, exist_ok=True)
ROWS = []


def g_thr(n):
    if n % 2 == 0:
        return n // 2 + 1
    m = (n + 1) // 2
    return m if m % 2 == 0 else m + 1


def circ(n, H):
    adj = [0] * n
    for a in range(n):
        for h in H:
            b = (a + h) % n
            adj[a] |= 1 << b
            adj[b] |= 1 << a
    return tuple(adj)


def bip_circ(n, k):
    h = n // 2
    adj = [0] * n
    for a in range(h):
        for d in range(k // 2):
            b = h + (a + d) % h
            adj[a] |= 1 << b
            adj[b] |= 1 << a
            c = h + (a - d) % h
            adj[a] |= 1 << c
            adj[c] |= 1 << a
    return tuple(adj)


def has_triangle(adj, n):
    for a in range(n):
        na = [b for b in range(n) if (adj[a] >> b) & 1]
        for i in range(len(na)):
            for j in range(i + 1, len(na)):
                if (adj[na[i]] >> na[j]) & 1:
                    return True
    return False


def find_cx(n, k):
    from itertools import combinations
    if n % 2 == 0 and 2 <= k <= n // 2:
        return bip_circ(n, k), "bipartite_circulant"
    if n % 2 == 1 and k % 2 == 0 and 2 <= k <= n // 2:
        rng = range(1, (n - 1) // 2 + 1)
        for H in combinations(rng, k // 2):
            G = circ(n, H)
            if not has_triangle(G, n):
                return G, "triangle_free_circulant" + str(list(H))
    return None, None


def decide(G, n):
    for v in range(n):
        tg = False
        nb = [u for u in range(n) if (G[v] >> u) & 1]
        for i in range(len(nb)):
            for j in range(i + 1, len(nb)):
                if (G[nb[i]] >> nb[j]) & 1:
                    tg = True
                    break
            if tg:
                break
        if not tg:
            return "refutes", {"reason": "vertex_in_no_triangle", "vertex": v}
    s, nodes = sat_orient(G, n)
    if s is True:
        return "supports", {"nodes": nodes}
    if s is False:
        return "refutes", {"reason": "dpll_unsat", "nodes": nodes}
    return "unknown", {"nodes": nodes}


def judge_row(n, k, budget):
    t1 = time.time()
    dl = t1 + budget
    row = {"n": n, "k": k, "g_n": g_thr(n)}
    row["expected"] = ("EMPTY" if k == 1 else
                       ("ALL_TRUE" if k >= row["g_n"] else "COUNTEREXAMPLE"))
    G, how = find_cx(n, k)
    if G is not None and all(d == k for d in degrees(G, n)) and connected(G, n) \
            and bridgeless(G, n):
        s, info = decide(G, n)
        row.update({"verdict": "COUNTEREXAMPLE", "how": how, "why": info,
                    "counterexample": {"edges": edge_list(G, n),
                                       "degrees": sorted(set(degrees(G, n))),
                                       "connected": True, "bridgeless": True,
                                       "n_vertices": n}})
        row["secs"] = round(time.time() - t1, 2)
        return row
    kk = min(k, n - 1 - k)
    comp = (kk != k)
    gs, st = enum_regular(n, kk, clock=time.time, deadline=dl)
    if gs is None:
        row.update({"verdict": "UNKNOWN", "reason": "enumeration_incomplete",
                    "enum_stats": st, "secs": round(time.time() - t1, 2)})
        return row
    row.update({"enum_degree": kk, "via_complement": comp,
                "classes_total": len(gs), "enum_candidates": st["candidates"]})
    cand = []
    for g in gs:
        G2 = complement(g, n) if comp else g
        if connected(G2, n) and bridgeless(G2, n):
            cand.append(G2)
    row["connected_bridgeless"] = len(cand)
    if not cand:
        row.update({"verdict": "EMPTY", "secs": round(time.time() - t1, 2)})
        return row
    cnt = {"supports": 0, "refutes": 0, "unknown": 0}
    wit = None
    nmax = 0
    for G2 in cand:
        if time.time() > dl:
            cnt["unknown"] += 1
            continue
        s, info = decide(G2, n)
        nmax = max(nmax, info.get("nodes", 0) if isinstance(info, dict) else 0)
        cnt[s] += 1
        if s == "refutes" and wit is None:
            wit = {"edges": edge_list(G2, n),
                   "degrees": sorted(set(degrees(G2, n))),
                   "connected": True, "bridgeless": True, "n_vertices": n,
                   "why": info}
    row["counts"] = cnt
    row["dpll_nodes_max"] = nmax
    if cnt["refutes"]:
        row.update({"verdict": "COUNTEREXAMPLE", "counterexample": wit})
    elif cnt["unknown"]:
        row.update({"verdict": "UNKNOWN", "reason": "deadline_or_node_cap"})
    else:
        row.update({"verdict": "ALL_TRUE"})
    row["secs"] = round(time.time() - t1, 2)
    return row


def main():
    plan = []
    for n in range(4, 11):
        for k in range(1, n):
            if (n * k) % 2 == 0:
                plan.append((n, k, 90.0))
    for k in (2, 4, 6, 8, 10):
        plan.append((11, k, 1500.0))
    for k in (1, 2, 3, 4, 5, 6, 8, 9, 10, 11):
        plan.append((12, k, 600.0))
    for (n, k, b) in plan:
        row = judge_row(n, k, b)
        ROWS.append(row)
        print("PROGRESS: " + json.dumps({kk: row.get(kk) for kk in
                                         ("n", "k", "verdict", "expected", "secs",
                                          "classes_total", "connected_bridgeless")},
                                        ensure_ascii=False), flush=True)
        with open(os.path.join(OUT, "table.json"), "w", encoding="utf-8") as f:
            json.dump(ROWS, f, ensure_ascii=False)
    mism = [r for r in ROWS if r["verdict"] != "UNKNOWN"
            and r["verdict"] != r["expected"]]
    unk = [r for r in ROWS if r["verdict"] == "UNKNOWN"]
    res = "refutes" if mism else ("inconclusive" if unk else "supports")
    rr = {"result": res,
          "bound": ("n=4..10 all feasible (n,k); n=11 k in {2,4,6,8,10}; "
                    "n=12 k in {1,2,3,4,5,6,8,9,10,11}; %d rows" % len(ROWS)),
          "strategy": ("k<=n/2: constructive counterexample (bipartite circulant for n even; "
                       "triangle-free circulant for n odd) + vertex-in-no-triangle complete "
                       "refutation; k>=g(n): exhaustive enumeration of regular-graph "
                       "isomorphism classes (complement when k>n/2) + Tseitin encoding + "
                       "complete DPLL"),
          "scaling": {"rows": len(ROWS), "unknown": [{"n": r["n"], "k": r["k"]} for r in unk],
                      "mismatch": len(mism), "total_secs": round(time.time() - T0, 1),
                      "rows_detail": [{"n": r["n"], "k": r["k"], "verdict": r["verdict"],
                                       "expected": r["expected"],
                                       "classes": r.get("classes_total"),
                                       "cb": r.get("connected_bridgeless"),
                                       "secs": r.get("secs")} for r in ROWS]},
          "checked_all_rows": len(unk) == 0}
    print("TABLE_SUMMARY: " + json.dumps(rr["scaling"]["rows_detail"], ensure_ascii=False),
          flush=True)
    print("REPRO_RESULT: " + json.dumps(rr, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
