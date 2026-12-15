#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""中间密度带 n=13..20, n/2<k<2n/3：有界随机/构造搜索（**抽样，不是穷举**）。

命题的可判形式
--------------
给定 n,k（n/2<k<2n/3 严格、k<=n-1、nk 偶）与一张 k-正则简单**连通**图 G，
问：是否存在 G 的定向，使**每个顶点**落在长度 <= 3 的有向圈上？
（简单有向图没有 2-圈 => 长度 <= 3 等价于长度 = 3，即每个顶点在某个有向三角形上。）

样本域（claim 的域，严格小于「全部连通 k-正则图」）
-----------------------------------------------
对每个可行 (n,k)：固定种子（seed = 1000000 + 100*n + k）抽至多 PER_CELL 张
k-正则简单图（配对模型；自环/重边 => 整张作废重抽）；另加至多 1 张循环图构造
（k 偶：跳 1..k/2；k 奇且 n 偶：跳 1..(k-1)/2 加 n/2）。连通性 BFS 单独筛，
不连通者不进判定、单独计数。

判定（同一把尺：每顶点需落在有向三角形上）
--------------------------------------
1) 局部搜索（多起点、翻转三角形定向）+ 独立核验器复核 -> 有见证即 solvable；
2) 局部搜不到时上完备回溯（按顶点选一个过它的三角形并要求边定向一致，节点上限
   CAPPED），回溯穷尽 => unsolvable（再用反向排序独立复算一次确认）；
3) 任何顶点没有三角形 => 直接 unsolvable（结构理由，可复核）；
4) 触节点上限 => unknown（如实计数，不折成 supports）。

输出：每格一行 PROGRESS，末尾一行 REPRO_RESULT（result / bound / strategy / scaling）。
"""
import json
import random
import sys
import time

T0 = time.time()
SOFT_BUDGET = 1200.0
PER_CELL = 24
LOCAL_RESTARTS = 8
LOCAL_STEPS = 600
CSP_NODE_CAP = 60000


def feasible_pairs(nlo, nhi):
    out = []
    for n in range(nlo, nhi + 1):
        k = n // 2 + 1
        while 3 * k < 2 * n:
            if k <= n - 1 and (n * k) % 2 == 0:
                out.append((n, k))
            k += 1
    return out


def gen_regular(n, k, rng, max_tries=4000):
    for _ in range(max_tries):
        stubs = [v for v in range(n) for _ in range(k)]
        rng.shuffle(stubs)
        adj = [set() for _ in range(n)]
        ok = True
        for i in range(0, len(stubs), 2):
            u = stubs[i]
            v = stubs[i + 1]
            if u == v or v in adj[u]:
                ok = False
                break
            adj[u].add(v)
            adj[v].add(u)
        if ok:
            return [sorted(s) for s in adj]
    return None


def circulant(n, k):
    adj = [set() for _ in range(n)]
    if k % 2 == 0:
        J = k // 2
        for v in range(n):
            for j in range(1, J + 1):
                adj[v].add((v + j) % n)
                adj[v].add((v - j) % n)
        return [sorted(a) for a in adj]
    if n % 2 == 1:
        return None
    J = (k - 1) // 2
    for v in range(n):
        for j in range(1, J + 1):
            adj[v].add((v + j) % n)
            adj[v].add((v - j) % n)
        adj[v].add((v + n // 2) % n)
    return [sorted(a) for a in adj]


def check_regular(n, k, adj):
    return all(len(adj[v]) == k for v in range(n))


def is_connected(n, adj):
    seen = {0}
    stack = [0]
    while stack:
        v = stack.pop()
        for u in adj[v]:
            if u not in seen:
                seen.add(u)
                stack.append(u)
    return len(seen) == n


def find_bridges(n, adj):
    tin = [-1] * n
    low = [-1] * n
    timer = [0]
    out = []

    def dfs(v, pe):
        tin[v] = low[v] = timer[0]
        timer[0] += 1
        for u in adj[v]:
            if u == pe:
                pe = -1
                continue
            if tin[u] == -1:
                dfs(u, v)
                low[v] = min(low[v], low[u])
                if low[u] > tin[v]:
                    out.append((min(u, v), max(u, v)))
            else:
                low[v] = min(low[v], tin[u])

    for v in range(n):
        if tin[v] == -1:
            dfs(v, -1)
    return out


def triangle_data(n, adj):
    S = [set(a) for a in adj]
    tris = []
    for u in range(n):
        for v in range(u + 1, n):
            if v not in S[u]:
                continue
            for w in range(v + 1, n):
                if w in S[u] and w in S[v]:
                    tris.append((u, v, w))
    eid = {}
    for u in range(n):
        for v in adj[u]:
            if u < v:
                eid[(u, v)] = len(eid)
    tri_at = [[] for _ in range(n)]
    edge_tris = [[] for _ in range(len(eid))]
    for t in tris:
        u, v, w = t
        tri_at[u].append(t)
        tri_at[v].append(t)
        tri_at[w].append(t)
        for e in ((u, v), (u, w), (v, w)):
            edge_tris[eid[e]].append(t)
    return tris, eid, tri_at, edge_tris


def tri_cyclic(t, ori, eid):
    u, v, w = t
    a = ori[eid[(u, v)]]
    b = ori[eid[(u, w)]]
    c = ori[eid[(v, w)]]
    return (a == c) and (b != a)


def verify_orientation(n, ori, td):
    tris, eid, tri_at, edge_tris = td
    for v in range(n):
        hit = False
        for t in tri_at[v]:
            if tri_cyclic(t, ori, eid):
                hit = True
                break
        if not hit:
            return False, v
    return True, -1


def local_search(n, td, rng):
    tris, eid, tri_at, edge_tris = td
    keys = list(eid.items())
    for _ in range(LOCAL_RESTARTS):
        ori = [rng.random() < 0.5 for _ in range(len(eid))]
        satf = [any(tri_cyclic(t, ori, eid) for t in tri_at[v]) for v in range(n)]
        unsat = [v for v in range(n) if not satf[v]]
        for _step in range(LOCAL_STEPS):
            if not unsat:
                return ori
            v = unsat[rng.randrange(len(unsat))]
            cand = tri_at[v]
            t = cand[rng.randrange(len(cand))]
            u, w, z = t
            if rng.random() < 0.5:
                ori[eid[(u, w)]] = True
                ori[eid[(u, z)]] = False
                ori[eid[(w, z)]] = False
            else:
                ori[eid[(u, w)]] = False
                ori[eid[(u, z)]] = True
                ori[eid[(w, z)]] = True
            affected = set()
            for e in ((u, w), (u, z), (w, z)):
                for t2 in edge_tris[eid[e]]:
                    affected.add(t2[0])
                    affected.add(t2[1])
                    affected.add(t2[2])
            for x in affected:
                satf[x] = any(tri_cyclic(t3, ori, eid) for t3 in tri_at[x])
            unsat = [x for x in range(n) if not satf[x]]
    return None


def complete_decide(n, td, node_cap, reverse=False):
    tris, eid, tri_at, edge_tris = td
    doms = []
    for v in range(n):
        lst = []
        for t in tri_at[v]:
            a, b, c = t
            lst.append(((eid[(a, b)], True), (eid[(b, c)], True), (eid[(a, c)], False)))
            lst.append(((eid[(a, b)], False), (eid[(b, c)], False), (eid[(a, c)], True)))
        if not lst:
            return "unsolvable", None, 0
        doms.append(lst)
    if reverse:
        order = sorted(range(n), key=lambda v: (-len(doms[v]), v))
    else:
        order = sorted(range(n), key=lambda v: (len(doms[v]), v))
    assign = {}
    nodes = [0]

    def bt(idx):
        if idx == n:
            return True
        v = order[idx]
        for wi in range(len(doms[v])):
            nodes[0] += 1
            if nodes[0] > node_cap:
                raise RuntimeError("cap")
            pat = doms[v][wi]
            bad = False
            for (x, d) in pat:
                if x in assign and assign[x] != d:
                    bad = True
                    break
            if bad:
                continue
            added = []
            for (x, d) in pat:
                if x not in assign:
                    assign[x] = d
                    added.append(x)
            if bt(idx + 1):
                return True
            for x in added:
                del assign[x]
        return False

    try:
        ok = bt(0)
    except RuntimeError:
        return "unknown", None, nodes[0]
    if ok:
        ori = [assign.get(i, False) for i in range(len(eid))]
        return "solvable", ori, nodes[0]
    return "unsolvable", None, nodes[0]


def judge(n, adj, tag, rng):
    td = triangle_data(n, adj)
    if any(len(td[2][v]) == 0 for v in range(n)):
        return "unsolvable", None, {"route": "vertex_without_triangle", "nodes": 0}
    ori = local_search(n, td, rng)
    if ori is not None:
        ok, badv = verify_orientation(n, ori, td)
        if ok:
            return "solvable", ori, {"route": "local_search+verify", "nodes": 0}
    status, ori2, nodes = complete_decide(n, td, CSP_NODE_CAP)
    if status == "solvable":
        ok, badv = verify_orientation(n, ori2, td)
        if not ok:
            return "unknown", None, {"route": "complete_solution_failed_verify_%d" % badv, "nodes": nodes}
        return "solvable", ori2, {"route": "complete_backtrack+verify", "nodes": nodes}
    if status == "unsolvable":
        st2, _o2, nodes2 = complete_decide(n, td, CSP_NODE_CAP, reverse=True)
        if st2 == "unsolvable":
            return "unsolvable", None, {"route": "complete_backtrack x2 (order asc+desc)", "nodes": nodes + nodes2}
        if st2 == "unknown":
            return "unknown", None, {"route": "second_order_cap", "nodes": nodes + nodes2}
        return "unknown", None, {"route": "route_conflict", "nodes": nodes + nodes2}
    return "unknown", None, {"route": "first_order_cap", "nodes": nodes}


def edge_table(adj):
    return [[u, v] for u in range(len(adj)) for v in adj[u] if u < v]


def main():
    pairs = feasible_pairs(13, 20)
    totals = {"tried": 0, "connected": 0, "disconnected": 0, "gen_failed": 0,
              "solvable": 0, "unsolvable": 0, "unknown": 0, "circulant": 0}
    per_cell = []
    scaling = []
    counterexamples = []
    cells_done = []
    cells_skipped = []
    for (n, k) in pairs:
        if time.time() - T0 > SOFT_BUDGET:
            cells_skipped.append([n, k])
            continue
        t_cell = time.time()
        cells_done.append([n, k])
        rng = random.Random(1000000 + 100 * n + k)
        st = {"tried": 0, "connected": 0, "disconnected": 0, "gen_failed": 0,
              "solvable": 0, "unsolvable": 0, "unknown": 0, "circulant": 0}
        graphs = []
        for _ in range(PER_CELL):
            g = gen_regular(n, k, rng)
            if g is None:
                st["gen_failed"] += 1
                totals["gen_failed"] += 1
                continue
            graphs.append(g)
        cg = circulant(n, k)
        if cg is not None and check_regular(n, k, cg):
            graphs.append(cg)
            st["circulant"] += 1
            totals["circulant"] += 1
        for g in graphs:
            st["tried"] += 1
            totals["tried"] += 1
            if not check_regular(n, k, g):
                st["gen_failed"] += 1
                totals["gen_failed"] += 1
                continue
            if not is_connected(n, g):
                st["disconnected"] += 1
                totals["disconnected"] += 1
                continue
            st["connected"] += 1
            totals["connected"] += 1
            verdict, ori, info = judge(n, g, "", rng)
            st[verdict] += 1
            totals[verdict] += 1
            if verdict == "unsolvable":
                et = edge_table(g)
                counterexamples.append({
                    "n": n, "k": k,
                    "edges": et,
                    "regular": check_regular(n, k, g),
                    "connected": is_connected(n, g),
                    "bridges": find_bridges(n, g),
                    "route": info["route"],
                    "nodes": info["nodes"],
                    "triangles": len(triangle_data(n, g)[0]),
                })
        dt = round(time.time() - t_cell, 3)
        st["t"] = dt
        per_cell.append({"n": n, "k": k, **st})
        scaling.append({"n": n, "k": k, "sec": dt, "graphs": st["connected"]})
        print("PROGRESS: " + json.dumps({"n": n, "k": k, **st}), flush=True)
    result = "inconclusive"
    if counterexamples:
        result = "refutes"
    elif totals["unknown"] == 0 and totals["connected"] > 0 and not cells_skipped and totals["gen_failed"] == 0:
        result = "supports"
    out = {
        "result": result,
        "bound": {
            "n": [13, 20],
            "k_band": "n/2 < k < 2n/3 (strict), k <= n-1, nk even",
            "cells": pairs,
            "cells_done": cells_done,
            "cells_skipped": cells_skipped,
            "per_cell_random_graphs_target": PER_CELL,
            "sampling": "random k-regular (pairing model, fixed seeds) + at most 1 circulant; NOT exhaustive",
            "connectivity_filter": "BFS; disconnected graphs counted, not judged => claim domain = sampled connected k-regular graphs only",
            "decision": "local_search+independent verifier; else complete backtracking (node cap %d) twice (asc/desc order); any vertex without triangle => unsolvable" % CSP_NODE_CAP,
        },
        "totals": totals,
        "per_cell": per_cell,
        "strategy": "randomized_sampling+local_search+complete_backtracking",
        "scaling": scaling,
        "runtime_sec": round(time.time() - T0, 2),
        "counterexample": counterexamples[0] if counterexamples else None,
        "counterexamples": counterexamples,
    }
    print("REPRO_RESULT: " + json.dumps(out), flush=True)


if __name__ == "__main__":
    main()
