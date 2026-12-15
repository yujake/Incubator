#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""中间带 n/2 < k < 2n/3 的连通 k-正则简单图：是否存在边定向，使每个顶点落在长度 <= 3 的有向圈上。
只出读数（不做证明）。每个**给定图**的判定是精确的（快速局部修复 + 独立复核；失败则走完整回溯，
回溯穷尽即该图不可定向）；**图空间是抽样**，不是穷举。

stdout 协议：每完成一格一行 `PROGRESS: {json}`；结束时一行 `REPRO_RESULT: {json}`（行首即这五个字）。
"""
import json
import math
import random
import sys
import time

T0 = time.time()
MASTER_SEED = "midband-v2-20261210"
TIME_BUDGET = 900.0
NODE_BUDGET = 30000
QUICK_STEPS = 800
QUICK_RESTARTS = 4
SWITCH_FACTOR = 12
GEN_ATTEMPTS = 40


# ---------------------------------------------------------------- 格子

def feasible_cells(nmin, nmax):
    """k > n/2, k < 2n/3, k <= n-1, n*k 偶。"""
    cells = []
    for n in range(nmin, nmax + 1):
        for k in range(1, n):
            if 2 * k <= n:
                continue
            if 3 * k >= 2 * n:
                continue
            if (n * k) % 2:
                continue
            cells.append((n, k))
    return cells


def cell_plan(n, k):
    if n <= 16:
        return 30, 15
    if n <= 20:
        return 20, 12
    return 12, 8


# ---------------------------------------------------------------- 建图

def make_edges(n, adj):
    return [(i, j) for i in range(n) for j in adj[i] if i < j]


def circulant_steps(n, k):
    if k % 2 == 0:
        return list(range(1, k // 2 + 1))
    return list(range(1, (k - 1) // 2 + 1)) + [n // 2]


def gen_switched(n, k, rng):
    """循环 k-正则图出发做随机 2-switch（保 k-正则、拒自环/重边）。"""
    if k % 2 == 1 and n % 2 == 1:
        return None
    steps = circulant_steps(n, k)
    adj = [set() for _ in range(n)]
    for i in range(n):
        for s in steps:
            adj[i].add((i + s) % n)
            adj[(i + s) % n].add(i)
    if any(len(a) != k for a in adj):
        return None
    edges = make_edges(n, adj)
    for _ in range(SWITCH_FACTOR * max(1, len(edges))):
        if len(edges) < 2:
            break
        e1 = rng.randrange(len(edges))
        e2 = rng.randrange(len(edges))
        if e1 == e2:
            continue
        a, b = edges[e1]
        c, d = edges[e2]
        if len({a, b, c, d}) < 4:
            continue
        if rng.random() < 0.5:
            c, d = d, c
        if c in adj[a] or d in adj[b]:
            continue
        adj[a].discard(b)
        adj[b].discard(a)
        adj[c].discard(d)
        adj[d].discard(c)
        adj[a].add(c)
        adj[c].add(a)
        adj[b].add(d)
        adj[d].add(b)
        edges[e1] = (a, c) if a < c else (c, a)
        edges[e2] = (b, d) if b < d else (d, b)
    if any(len(a) != k for a in adj):
        return None
    return adj


def gen_random_circulant(n, k, rng):
    """随机对称步集 S（|S|=k, gcd(n,S)=1 保证连通）的循环图 —— 结构化家族。"""
    pool = [s for s in range(1, (n + 1) // 2) if 2 * s != n]
    special = n // 2 if n % 2 == 0 else None
    for _ in range(200):
        if k % 2 == 0:
            if k // 2 > len(pool):
                return None
            chosen = rng.sample(pool, k // 2)
        else:
            if special is None or (k - 1) // 2 > len(pool):
                return None
            chosen = rng.sample(pool, (k - 1) // 2) + [special]
        g = n
        for s in chosen:
            g = math.gcd(g, s)
        if g != 1:
            continue
        adj = [set() for _ in range(n)]
        for s in chosen:
            for i in range(n):
                adj[i].add((i + s) % n)
                adj[i].add((i - s) % n)
        if any(len(a) != k for a in adj):
            continue
        return adj
    return None


def is_connected(n, adj):
    seen = [False] * n
    seen[0] = True
    stack = [0]
    cnt = 1
    while stack:
        u = stack.pop()
        for v in adj[u]:
            if not seen[v]:
                seen[v] = True
                cnt += 1
                stack.append(v)
    return cnt == n


def bridge_count(n, adj):
    disc = [-1] * n
    low = [0] * n
    timer = [0]
    cnt = [0]
    sys.setrecursionlimit(20000)

    def dfs(u, pe):
        disc[u] = low[u] = timer[0]
        timer[0] += 1
        for v in adj[u]:
            if v == pe:
                continue
            if disc[v] == -1:
                dfs(v, u)
                low[u] = min(low[u], low[v])
                if low[v] > disc[u]:
                    cnt[0] += 1
            else:
                low[u] = min(low[u], disc[v])

    for s in range(n):
        if disc[s] == -1:
            dfs(s, -1)
    return cnt[0]


# ---------------------------------------------------------------- 判定

def build_options(n, adj):
    """每个顶点 v 的选项：经过 v 的三角形的两种循环定向（各 3 个字面量）。
    字面量 (e, val)：边 e 的定向变量 dirs[e] 必须等于 val（True = 小端点指向大端点）。"""
    eindex = {}
    edges = []
    for i in range(n):
        for j in adj[i]:
            if i < j:
                eindex[(i, j)] = len(edges)
                edges.append((i, j))
    opts = [[] for _ in range(n)]
    tri = 0
    for v in range(n):
        nb = sorted(adj[v])
        for ii in range(len(nb)):
            for jj in range(ii + 1, len(nb)):
                u = nb[ii]
                w = nb[jj]
                e2 = eindex.get((u, w))
                if e2 is None:
                    continue
                if u > v and w > u:
                    tri += 1
                e1 = eindex[(v, u)] if v < u else eindex[(u, v)]
                e3 = eindex[(v, w)] if v < w else eindex[(w, v)]
                # 循环 1：v->u->w->v
                opts[v].append(((e1, v < u), (e2, u < w), (e3, w < v)))
                # 循环 2：v->w->u->v
                opts[v].append(((e3, v < w), (e2, w < u), (e1, u < v)))
    return edges, opts, tri


def vertex_ok(v, opts, dirs):
    for op in opts[v]:
        good = True
        for e, val in op:
            if dirs[e] != val:
                good = False
                break
        if good:
            return True
    return False


def quick_repair(n, opts, m, rng, steps):
    dirs = [rng.random() < 0.5 for _ in range(m)]
    for _ in range(steps):
        unsat = [v for v in range(n) if not vertex_ok(v, opts, dirs)]
        if not unsat:
            return dirs
        v = unsat[rng.randrange(len(unsat))]
        best = None
        best_cost = 99
        for op in opts[v]:
            cost = 0
            for e, val in op:
                if dirs[e] != val:
                    cost += 1
            if cost < best_cost:
                best_cost = cost
                best = op
        if best is None:
            continue
        for e, val in best:
            dirs[e] = val
    return None


def solve(n, opts, m, node_budget):
    """完整回溯（MRV 选点 + 选项分支 + 冲突回撤）。返回 (sat/unsat/budget, dirs, nodes)。"""
    steps = [0]

    def rec(dirs):
        steps[0] += 1
        if steps[0] > node_budget:
            return ("budget", None)
        best_live = None
        best_v = -1
        for v in range(n):
            live = []
            sat = False
            for op in opts[v]:
                dead = False
                full = True
                for e, val in op:
                    d = dirs[e]
                    if d is None:
                        full = False
                    elif d != val:
                        dead = True
                        break
                if dead:
                    continue
                if full:
                    sat = True
                    break
                live.append(op)
            if sat:
                continue
            if not live:
                return ("unsat", None)
            if best_live is None or len(live) < len(best_live):
                best_live = live
                best_v = v
                if len(live) == 1:
                    break
        if best_live is None:
            return ("sat", dirs)
        for op in best_live:
            nd = list(dirs)
            ok = True
            for e, val in op:
                if nd[e] is None:
                    nd[e] = val
                elif nd[e] != val:
                    ok = False
                    break
            if not ok:
                continue
            st, sol = rec(nd)
            if st == "sat":
                return ("sat", sol)
            if st == "budget":
                return ("budget", None)
        return ("unsat", None)

    st, sol = rec([None] * m)
    return st, sol, steps[0]


def verify_witness(n, edges, dirs):
    """独立复核（不复用选项机器）：v -> u -> w -> v。"""
    out = [set() for _ in range(n)]
    for idx, (a, b) in enumerate(edges):
        if dirs[idx]:
            out[a].add(b)
        else:
            out[b].add(a)
    for v in range(n):
        ok = False
        for u in out[v]:
            for w in out[u]:
                if w != v and v in out[w]:
                    ok = True
                    break
            if ok:
                break
        if not ok:
            return False
    return True


def decide_graph(n, k, adj, rng):
    rec = {"n": n, "k": k, "m": 0, "triangles": 0, "min_tri_per_vertex": None,
           "status": "undecided", "via": "", "nodes": 0, "reason": ""}
    edges, opts, tri = build_options(n, adj)
    rec["m"] = len(edges)
    rec["triangles"] = tri
    tri_per = [len(opts[v]) // 2 for v in range(n)]
    rec["min_tri_per_vertex"] = min(tri_per) if tri_per else None
    if len(edges) == 0:
        rec["status"] = "counterexample"
        rec["reason"] = "no_edges"
        rec["vertices"] = list(range(n))
        rec["edges"] = []
        return rec
    no_tri = [v for v in range(n) if tri_per[v] == 0]
    if no_tri:
        rec["status"] = "counterexample"
        rec["reason"] = "vertex_in_no_triangle"
        rec["bad_vertices"] = no_tri
        rec["vertices"] = list(range(n))
        rec["edges"] = [list(e) for e in edges]
        return rec
    m = len(edges)
    sol = None
    for _ in range(QUICK_RESTARTS):
        dirs = quick_repair(n, opts, m, rng, QUICK_STEPS)
        if dirs is not None and verify_witness(n, edges, dirs):
            sol = dirs
            rec["via"] = "quick_repair+independent_verify"
            break
    if sol is None:
        st, dirs, nodes = solve(n, opts, m, NODE_BUDGET)
        rec["nodes"] = nodes
        if st == "sat":
            if dirs is not None and verify_witness(n, edges, dirs):
                sol = dirs
                rec["via"] = "complete_search+independent_verify"
            else:
                rec["status"] = "undecided"
                rec["reason"] = "solver_witness_failed_independent_verify"
                return rec
        elif st == "unsat":
            rec["status"] = "counterexample"
            rec["reason"] = "no_valid_orientation_complete_search"
            rec["vertices"] = list(range(n))
            rec["edges"] = [list(e) for e in edges]
            return rec
        else:
            rec["status"] = "undecided"
            rec["reason"] = "node_budget_exhausted"
            return rec
    rec["status"] = "orientable"
    rec["witness_sha_free_check"] = True
    return rec


# ---------------------------------------------------------------- 自测

def selftest():
    ok_all = True
    n = 4
    adj = [set(j for j in range(n) if j != i) for i in range(n)]
    r = decide_graph(n, 3, adj, random.Random("selftest|k4"))
    good = r["status"] == "orientable"
    ok_all = ok_all and good
    print("SELFTEST k4_orientable: " + ("pass" if good else "FAIL " + json.dumps(r)))
    n = 5
    adj = [set([(i + 1) % n, (i - 1) % n]) for i in range(n)]
    r = decide_graph(n, 2, adj, random.Random("selftest|c5"))
    good = r["status"] == "counterexample" and r.get("reason") == "vertex_in_no_triangle"
    ok_all = ok_all and good
    print("SELFTEST c5_no_triangle_counterexample: " + ("pass" if good else "FAIL " + json.dumps(r)))
    n = 5
    adj = [set(j for j in range(n) if j != i) for i in range(n)]
    r = decide_graph(n, 4, adj, random.Random("selftest|k5"))
    good = r["status"] == "orientable"
    ok_all = ok_all and good
    print("SELFTEST k5_orientable: " + ("pass" if good else "FAIL " + json.dumps(r)))
    # Petersen 图（3-正则、无三角形）：必然是反例（有顶点不在任何三角形里）
    n = 10
    adj = [set() for _ in range(n)]
    for i in range(5):
        for j in [(i + 1) % 5, (i - 1) % 5]:
            adj[i].add(j)
            adj[j].add(i)
        k2 = i + 5
        adj[i].add(k2)
        adj[k2].add(i)
    for i in range(5):
        a = 5 + i
        b = 5 + (i + 2) % 5
        adj[a].add(b)
        adj[b].add(a)
    r = decide_graph(n, 3, adj, random.Random("selftest|petersen"))
    good = r["status"] == "counterexample"
    ok_all = ok_all and good
    print("SELFTEST petersen_no_triangle_counterexample: " + ("pass" if good else "FAIL " + json.dumps(r)))
    return ok_all


# ---------------------------------------------------------------- 主流程

def main():
    if not selftest():
        payload = {"result": "inconclusive", "bound": {}, "strategy": "selftest_failed",
                   "scaling": {"elapsed_sec": round(time.time() - T0, 1)},
                   "note": "判定器自测没过，整份实验按 inconclusive 落，不补结论"}
        print("REPRO_RESULT: " + json.dumps(payload, ensure_ascii=False))
        sys.exit(3)

    nmin, nmax = 13, 24
    cells = feasible_cells(nmin, nmax)
    print("CELLS: " + json.dumps([[n, k] for n, k in cells]))
    print("CELLS_COUNT: %d" % len(cells))
    print("CONFIG: " + json.dumps({"master_seed": MASTER_SEED, "node_budget": NODE_BUDGET,
                                   "quick_steps": QUICK_STEPS, "quick_restarts": QUICK_RESTARTS,
                                   "switch_factor": SWITCH_FACTOR, "time_budget_sec": TIME_BUDGET}))

    summary = []
    scaling = {}
    total_tested = 0
    total_orient = 0
    total_undec = 0
    total_cex = 0
    total_bridges = 0
    total_disc = 0
    total_genfail = 0
    notrun = 0
    truncated_cells = 0
    counterexample = None

    for (n, k) in cells:
        t_cell = time.time()
        na, nb = cell_plan(n, k)
        cell = {"n": n, "k": k, "target_switched": na, "target_circulant": nb,
                "tested": 0, "orientable": 0, "undecided": 0, "counterexamples": 0,
                "disconnected_skipped": 0, "gen_failed": 0, "bridge_graphs": 0,
                "via": {}, "seeds": [], "status": "not_run", "elapsed_sec": None}
        if time.time() - T0 > TIME_BUDGET:
            cell["reason"] = "time_budget_exhausted_before_cell"
            notrun += 1
            summary.append(cell)
            scaling["n=%d,k=%d" % (n, k)] = {"tested": 0, "elapsed_sec": 0.0, "status": "not_run"}
            print("PROGRESS: " + json.dumps({"cell": "n=%d,k=%d" % (n, k), "status": "not_run",
                                             "reason": "time_budget"}, ensure_ascii=False))
            continue
        for fam, count in (("switched", na), ("circulant", nb)):
            if cell.get("truncated"):
                break
            for g in range(count):
                if time.time() - T0 > TIME_BUDGET:
                    cell["truncated"] = "time_budget"
                    break
                seed = "%s|n=%d|k=%d|%s|g=%d" % (MASTER_SEED, n, k, fam, g)
                cell["seeds"].append(seed)
                rng = random.Random(seed)
                adj = None
                for _ in range(GEN_ATTEMPTS):
                    cand = (gen_switched(n, k, rng) if fam == "switched"
                            else gen_random_circulant(n, k, rng))
                    if cand is None or any(len(a) != k for a in cand):
                        continue
                    if is_connected(n, cand):
                        adj = cand
                        break
                    cell["disconnected_skipped"] += 1
                    total_disc += 1
                if adj is None:
                    cell["gen_failed"] += 1
                    total_genfail += 1
                    print("GRAPH n=%d k=%d %s g=%d status=gen_failed" % (n, k, fam, g))
                    continue
                bcount = bridge_count(n, adj)
                if bcount:
                    cell["bridge_graphs"] += 1
                    total_bridges += 1
                    print("BRIDGE n=%d k=%d %s g=%d bridges=%d seed=%s"
                          % (n, k, fam, g, bcount, seed))
                rec = decide_graph(n, k, adj, rng)
                cell["tested"] += 1
                total_tested += 1
                cell["via"][rec.get("via") or rec.get("reason") or "?]"] = \
                    cell["via"].get(rec.get("via") or rec.get("reason") or "?", 0) + 1
                if rec["status"] == "orientable":
                    cell["orientable"] += 1
                    total_orient += 1
                elif rec["status"] == "counterexample":
                    cell["counterexamples"] += 1
                    total_cex += 1
                    rec["family"] = fam
                    rec["seed"] = seed
                    rec["bridges"] = bcount
                    rec["graph_vertices"] = list(range(n))
                    rec["graph_edges"] = [list(e) for e in make_edges(n, adj)]
                    print("COUNTEREXAMPLE " + json.dumps(rec, ensure_ascii=False))
                    if counterexample is None:
                        counterexample = rec
                else:
                    cell["undecided"] += 1
                    total_undec += 1
                print("GRAPH n=%d k=%d %s g=%d m=%d tri=%d min_tri=%s bridges=%d status=%s via=%s nodes=%s"
                      % (n, k, fam, g, rec["m"], rec["triangles"], rec["min_tri_per_vertex"],
                         bcount, rec["status"], rec.get("via") or "-", rec.get("nodes") or "-"))
        if cell.get("truncated"):
            cell["status"] = "partial_time_budget"
            truncated_cells += 1
        elif cell["counterexamples"] > 0:
            cell["status"] = "counterexample_found"
        elif cell["undecided"] > 0:
            cell["status"] = "inconclusive_undecided"
        elif cell["tested"] == na + nb:
            cell["status"] = "all_orientable"
        else:
            cell["status"] = "partial_generation_failed"
        cell["elapsed_sec"] = round(time.time() - t_cell, 2)
        scaling["n=%d,k=%d" % (n, k)] = {"tested": cell["tested"],
                                         "elapsed_sec": cell["elapsed_sec"],
                                         "status": cell["status"]}
        summary.append(cell)
        print("PROGRESS: " + json.dumps({"cell": "n=%d,k=%d" % (n, k), "status": cell["status"],
                                         "tested": cell["tested"], "orientable": cell["orientable"],
                                         "undecided": cell["undecided"],
                                         "counterexamples": cell["counterexamples"],
                                         "disconnected_skipped": cell["disconnected_skipped"],
                                         "gen_failed": cell["gen_failed"],
                                         "bridge_graphs": cell["bridge_graphs"],
                                         "elapsed_sec": cell["elapsed_sec"]}, ensure_ascii=False))

    if total_cex > 0:
        result = "refutes"
    elif notrun == 0 and total_undec == 0 and total_genfail == 0 and truncated_cells == 0:
        result = "supports"
    else:
        result = "inconclusive"

    payload = {
        "result": result,
        "bound": {
            "n_range": [nmin, nmax],
            "cells_total": len(cells),
            "cells_list": [[n, k] for n, k in cells],
            "graphs_target_per_cell": {"n=%d,k=%d" % (n, k): list(cell_plan(n, k)) for n, k in cells},
            "family_switched": "循环 k-正则图 + 12*m 次随机 2-switch（保 k-正则、拒自环/重边）",
            "family_circulant": "随机对称步集 S（|S|=k, gcd(n,S)=1）的循环图 C_n(S)",
            "graphs_tested_total": total_tested,
            "master_seed": MASTER_SEED,
            "per_graph_seed_rule": "seed = '<master_seed>|n=<n>|k=<k>|<family>|g=<index>'，random.Random(str) 确定性",
            "node_budget_per_graph_backtracking": NODE_BUDGET,
            "sampling_not_exhaustive": True,
            "note": "图空间是抽样（每格固定种子的随机 k-正则图），不是对图空间的穷举；每个给定图上的定向判定是精确的（见证独立复核；回溯穷尽即该图不可定向）。"
        },
        "strategy": "random k-regular (circulant+2-switch & random-circulant) + connectivity filter + quick local repair + complete backtracking + independent witness verification",
        "scaling": scaling,
        "cells_summary": summary,
        "totals": {"tested": total_tested, "orientable": total_orient, "counterexamples": total_cex,
                   "undecided": total_undec, "bridge_graphs": total_bridges,
                   "disconnected_skipped": total_disc, "gen_failed": total_genfail,
                   "cells_all_orientable": sum(1 for c in summary if c["status"] == "all_orientable"),
                   "cells_not_run": notrun, "cells_truncated": truncated_cells,
                   "cells_with_counterexample": sum(1 for c in summary if c["status"] == "counterexample_found")},
        "counterexample": counterexample,
        "elapsed_sec": round(time.time() - T0, 1),
    }
    print("REPRO_RESULT: " + json.dumps(payload, ensure_ascii=False))


if __name__ == "__main__":
    main()
