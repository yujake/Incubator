#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""中间带 (n/2 < k < 2n/3) 连通 k-正则简单图上的「有向三角形覆盖」定向问题：只出读数，不做证明。

判定问题：给定简单图 G，是否存在边定向，使每个顶点都落在长度 <= 3 的有向圈上？
简单图里一条边只有一个方向 ⇒ 无 2-圈 ⇒「长度 <= 3 的有向圈」等价于「经过该顶点的有向三角形」。

精确判定（每个给定图）：
  * 必要条件先查：每个顶点必须落在某个（无向）三角形里，否则立刻是不可定向的反例；
  * 快速求解：局部修复（对不满足的顶点随机选一个经过它的三角形、把它循环定向），找到即由机器逐边复核；
  * 精确判定：完整 DPLL（MRV 选点 + 单候选强制传播 + 冲突回撤），返回 SAT（见证，机器复核）
    或 UNSAT（整个定向空间被穷尽）或 node_budget 用尽（记 undecided，**不写成「没有」**）。

图的抽样（这一层是抽样，不是穷举）：从循环 k-正则图出发做随机 2-switch（保 k-正则、拒自环/重边），
连接性单独 BFS 筛掉不连通者；桥单独记一条读数（k > n/2 时理论上不该有桥，出现即为强读数）。

stdout 协议：每完成一格一行 `PROGRESS: {json}`；结束时一行 `REPRO_RESULT: {json}`（行首即这五个字）。
"""

import itertools
import json
import random
import sys
import time

MASTER_SEED = "midexp-20261209"
T0 = time.time()
TIME_BUDGET = 540.0
NODE_BUDGET = 300000
QUICK_STEPS = 1500
SWITCH_FACTOR = 12


# ---------------------------------------------------------------- 格子与图生成

def feasible_cells(nmin=13, nmax=20):
    """k > n/2 且 k < 2n/3 且 k <= n-1 且 nk 偶。"""
    cells = []
    for n in range(nmin, nmax + 1):
        for k in range(1, n):
            if 2 * k > n and 3 * k < 2 * n and (n * k) % 2 == 0:
                cells.append((n, k))
    return cells


def circulant(n, k):
    adj = [set() for _ in range(n)]
    for i in range(n):
        for d in range(1, k // 2 + 1):
            j = (i + d) % n
            adj[i].add(j)
            adj[j].add(i)
    if k % 2 == 1:
        for i in range(n // 2):
            j = i + n // 2
            adj[i].add(j)
            adj[j].add(i)
    return adj


def edge_list(adj):
    return [(i, j) for i in range(len(adj)) for j in adj[i] if i < j]


def switch_regular(n, k, rng):
    """循环 k-正则图 + 随机 2-switch（度保持、拒自环/重边）。"""
    adj = circulant(n, k)
    edges = edge_list(adj)
    target = SWITCH_FACTOR * len(edges)
    done = 0
    tries = 0
    lim = target * 40
    while done < target and tries < lim:
        tries += 1
        ia = rng.randrange(len(edges))
        ib = rng.randrange(len(edges))
        a, b = edges[ia]
        c, d = edges[ib]
        if len({a, b, c, d}) < 4:
            continue
        if rng.random() < 0.5:
            c, d = d, c
        if d in adj[a] or c in adj[b]:
            continue
        adj[a].discard(b)
        adj[b].discard(a)
        adj[c].discard(d)
        adj[d].discard(c)
        adj[a].add(d)
        adj[d].add(a)
        adj[c].add(b)
        adj[b].add(c)
        edges[ia] = (a, d) if a < d else (d, a)
        edges[ib] = (c, b) if c < b else (b, c)
        done += 1
    return adj


def is_connected(n, adj):
    seen = [False] * n
    stack = [0]
    seen[0] = True
    cnt = 1
    while stack:
        v = stack.pop()
        for u in adj[v]:
            if not seen[u]:
                seen[u] = True
                cnt += 1
                stack.append(u)
    return cnt == n


def count_bridges(n, adj):
    out = []
    for (a, b) in edge_list(adj):
        seen = [False] * n
        stack = [a]
        seen[a] = True
        while stack:
            v = stack.pop()
            for u in adj[v]:
                if (v == a and u == b) or (v == b and u == a):
                    continue
                if not seen[u]:
                    seen[u] = True
                    stack.append(u)
        if not seen[b]:
            out.append([a, b])
    return out


# ---------------------------------------------------------------- 定向的结构

def build(n, adj):
    eidx = {}
    for i in range(n):
        for j in adj[i]:
            if i < j:
                eidx[(i, j)] = len(eidx)
    m = len(eidx)
    tri_lits = []
    edge_tris = [[] for _ in range(m)]
    for v in range(n):
        NB = sorted(adj[v])
        lst = []
        for a, b in itertools.combinations(NB, 2):
            if b in adj[a]:
                lits = []
                for (x, y) in ((v, a), (a, b), (b, v)):
                    if x < y:
                        lits.append((eidx[(x, y)], 1))
                    else:
                        lits.append((eidx[(y, x)], 2))
                lst.append(tuple(lits))
        tri_lits.append(lst)
        for pos, tl in enumerate(lst):
            for (i, _val) in tl:
                edge_tris[i].append((v, pos))
    return eidx, m, tri_lits, edge_tris


def vertex_ok(v, tri_lits, orient):
    for tl in tri_lits[v]:
        ok = True
        for (i, val) in tl:
            if orient[i] != val:
                ok = False
                break
        if ok:
            return True
    return False


def verify(n, m, tri_lits, orient):
    """把未定边随意补全后逐顶点机器复核；不通过返回 (None, 坏顶点)。"""
    o = bytearray(orient)
    for i in range(m):
        if o[i] == 0:
            o[i] = 1
    for v in range(n):
        if not vertex_ok(v, tri_lits, o):
            return None, v
    return o, -1


def quick_solve(n, m, tri_lits, edge_tris, rng, steps=QUICK_STEPS):
    orient = bytearray(m)
    for i in range(m):
        orient[i] = 1 if rng.random() < 0.5 else 2
    sat = [vertex_ok(v, tri_lits, orient) for v in range(n)]
    bad = [v for v in range(n) if not sat[v]]
    if not bad:
        return orient
    for _ in range(steps):
        v = bad[rng.randrange(len(bad))]
        lst = tri_lits[v]
        if not lst:
            return None
        tl = lst[rng.randrange(len(lst))]
        touched = []
        for (i, val) in tl:
            if orient[i] != val:
                orient[i] = val
            touched.append(i)
        affected = set()
        for i in touched:
            for (u, _pos) in edge_tris[i]:
                affected.add(u)
        for u in affected:
            sat[u] = vertex_ok(u, tri_lits, orient)
        bad = [u for u in range(n) if not sat[u]]
        if not bad:
            return orient
    return None


class _Budget(Exception):
    pass


def dpll(n, m, tri_lits, node_budget, rng):
    """完整判定：返回 (witness|None, nodes, 'sat'|'unsat'|'budget')。"""
    orient = bytearray(m)
    nodes = [0]

    def compat_and_cover(v):
        compat = []
        for tl in tri_lits[v]:
            ok = True
            full = True
            for (i, val) in tl:
                o = orient[i]
                if o == 0:
                    full = False
                elif o != val:
                    ok = False
                    break
            if not ok:
                continue
            if full:
                return None, True
            compat.append(tl)
        return compat, False

    def propagate(trail):
        while True:
            forced = None
            best = None
            all_sat = True
            for v in range(n):
                compat, covered = compat_and_cover(v)
                if covered:
                    continue
                all_sat = False
                if not compat:
                    return ("fail", None, None)
                if len(compat) == 1:
                    forced = compat[0]
                    break
                if best is None or len(compat) < best[0]:
                    best = (len(compat), v, compat)
            if all_sat:
                return ("sat", None, None)
            if forced is not None:
                for (i, val) in forced:
                    if orient[i] == 0:
                        orient[i] = val
                        trail.append(i)
                continue
            return ("branch", best[1], best[2])

    def rec():
        nodes[0] += 1
        if nodes[0] > node_budget:
            raise _Budget()
        trail = []
        ok = False
        while True:
            status, _v, compat = propagate(trail)
            if status == "sat":
                ok = True
                break
            if status == "fail":
                ok = False
                break
            order = list(compat)
            rng.shuffle(order)
            found = False
            for tl in order:
                sub = []
                for (i, val) in tl:
                    if orient[i] == 0:
                        orient[i] = val
                        sub.append(i)
                if rec():
                    found = True
                    break
                for i in sub:
                    orient[i] = 0
            ok = found
            break
        if not ok:
            for i in trail:
                orient[i] = 0
        return ok

    try:
        res = rec()
    except _Budget:
        return None, nodes[0], "budget"
    if res:
        return bytearray(orient), nodes[0], "sat"
    return None, nodes[0], "unsat"


# ---------------------------------------------------------------- 单图判定

def decide_graph(n, k, g, seed, adj):
    """返回 dict：status ∈ orientable / counterexample / undecided。"""
    rec = {"n": n, "k": k, "g": g, "seed": seed,
           "edges_count": len(edge_list(adj)),
           "bridges": count_bridges(n, adj)}
    _eidx, m, tri_lits, edge_tris = build(n, adj)
    no_tri = [v for v in range(n) if not tri_lits[v]]
    if no_tri:
        rec["status"] = "counterexample"
        rec["reason"] = "vertex_in_no_triangle"
        rec["bad_vertices"] = no_tri
        rec["edges"] = edge_list(adj)
        return rec
    rng2 = random.Random(seed + "|solve")
    orient = quick_solve(n, m, tri_lits, edge_tris, rng2)
    if orient is not None:
        o, badv = verify(n, m, tri_lits, orient)
        if o is not None:
            rec["status"] = "orientable"
            rec["via"] = "local_repair+verify"
            rec["witness"] = [int(x) for x in o]
            return rec
    o, nodes, st = dpll(n, m, tri_lits, NODE_BUDGET, random.Random(seed + "|dpll"))
    rec["dpll_nodes"] = nodes
    if st == "sat":
        o2, badv = verify(n, m, tri_lits, o)
        if o2 is None:
            rec["status"] = "undecided"
            rec["reason"] = "bad_witness_from_dpll"
            return rec
        rec["status"] = "orientable"
        rec["via"] = "dpll+verify"
        rec["witness"] = [int(x) for x in o2]
        return rec
    if st == "unsat":
        rec["status"] = "counterexample"
        rec["reason"] = "complete_dpll_exhausted_orientation_space"
        rec["edges"] = edge_list(adj)
        rec["vertices"] = list(range(n))
        return rec
    rec["status"] = "undecided"
    rec["reason"] = "node_budget_exhausted"
    return rec


def graphs_per_cell(n, k):
    if n <= 13:
        return 12
    if n == 14:
        return 10
    if n == 15:
        return 12
    if n == 16:
        return 10
    if n == 17:
        return 8
    if n == 18:
        return 8
    if n == 19:
        return 6
    return 5


# ---------------------------------------------------------------- 自测

def selftest():
    ok_all = True
    # K4：应当可定向（1->2,2->3,3->1 与 4->1,1->2,2->4）
    n = 4
    adj = [set(j for j in range(n) if j != i) for i in range(n)]
    r = decide_graph(n, 3, 0, "selftest|k4", adj)
    good = (r["status"] == "orientable")
    ok_all = ok_all and good
    print("SELFTEST k4_orientable: " + ("pass" if good else "FAIL " + json.dumps(r)))
    # C5：无三角形 ⇒ 必须被判为反例（每顶点都在某三角形里是必要条件）
    n = 5
    adj = [set([(i + 1) % n, (i - 1) % n]) for i in range(n)]
    r = decide_graph(n, 2, 0, "selftest|c5", adj)
    good = (r["status"] == "counterexample" and r.get("reason") == "vertex_in_no_triangle")
    ok_all = ok_all and good
    print("SELFTEST c5_no_triangle_counterexample: " + ("pass" if good else "FAIL " + json.dumps(r)))
    # K5（k=4 > n/2，非中间带，只当判定器回归）：应当可定向
    n = 5
    adj = [set(j for j in range(n) if j != i) for i in range(n)]
    r = decide_graph(n, 4, 0, "selftest|k5", adj)
    good = (r["status"] == "orientable")
    ok_all = ok_all and good
    print("SELFTEST k5_orientable: " + ("pass" if good else "FAIL " + json.dumps(r)))
    return ok_all


# ---------------------------------------------------------------- 主流程

def edges_of_pairs(adj):
    return [list(e) for e in edge_list(adj)]


def main():
    st_ok = selftest()
    if not st_ok:
        payload = {"result": "inconclusive", "bound": {"n_range": [13, 20]},
                   "strategy": "selftest_failed",
                   "scaling": {"elapsed_sec": round(time.time() - T0, 1)},
                   "note": "判定的自测没过，整份实验按 inconclusive 落，不补结论"}
        print("REPRO_RESULT: " + json.dumps(payload, ensure_ascii=False))
        sys.exit(3)

    cells = feasible_cells()
    print("CELLS: " + json.dumps([[n, k] for (n, k) in cells]))
    print("CELLS_COUNT: %d" % len(cells))
    print("CONFIG: " + json.dumps({"master_seed": MASTER_SEED, "node_budget": NODE_BUDGET,
                                   "quick_steps": QUICK_STEPS, "switch_factor": SWITCH_FACTOR,
                                   "time_budget_sec": TIME_BUDGET}))

    out_cells = []
    scal = {}
    counterexample = None
    total_tested = 0
    total_orientable = 0
    total_undecided = 0
    total_bridges = 0
    total_disc = 0
    total_genfail = 0

    for (n, k) in cells:
        cell = {"n": n, "k": k, "graphs_target": graphs_per_cell(n, k),
                "tested": 0, "orientable": 0, "undecided": 0,
                "disconnected_skipped": 0, "gen_failed": 0, "bridge_graphs": 0,
                "seeds": [], "status": "not_run", "counterexample": None,
                "elapsed_sec": None}
        t_cell = time.time()
        if time.time() - T0 > TIME_BUDGET:
            cell["status"] = "not_run"
            cell["reason"] = "time_budget_exhausted_before_cell"
            out_cells.append(cell)
            print("PROGRESS: " + json.dumps({"cell": "n=%d,k=%d" % (n, k), "status": "not_run",
                                             "reason": "time_budget",
                                             "elapsed_sec": round(time.time() - t_cell, 2)}))
            continue

        for g in range(cell["graphs_target"]):
            if time.time() - T0 > TIME_BUDGET:
                cell["truncated"] = "time_budget"
                break
            seed = "%s|n=%d|k=%d|g=%d" % (MASTER_SEED, n, k, g)
            cell["seeds"].append(seed)
            rng = random.Random(seed)
            adj = None
            for _attempt in range(80):
                cand = switch_regular(n, k, rng)
                if not all(len(cand[v]) == k for v in range(n)):
                    continue
                if is_connected(n, cand):
                    adj = cand
                    break
                cell["disconnected_skipped"] += 1
            if adj is None:
                cell["gen_failed"] += 1
                print("GRAPH n=%d k=%d g=%d status=gen_failed attempts=80" % (n, k, g))
                continue
            r = decide_graph(n, k, g, seed, adj)
            cell["tested"] += 1
            if r["bridges"]:
                cell["bridge_graphs"] += 1
                print("BRIDGE_READING: " + json.dumps({"n": n, "k": k, "g": g, "seed": seed,
                                                       "bridges": r["bridges"]}))
            if r["status"] == "orientable":
                cell["orientable"] += 1
            elif r["status"] == "counterexample":
                ce = {"n": n, "k": k, "g": g, "seed": seed,
                      "vertices": list(range(n)), "edges": edges_of_pairs(adj),
                      "reason": r.get("reason"),
                      "bad_vertices": r.get("bad_vertices"),
                      "edges_count": r["edges_count"],
                      "bridges": r["bridges"],
                      "dpll_nodes": r.get("dpll_nodes")}
                cell["counterexample"] = ce
                if counterexample is None:
                    counterexample = ce
            else:
                cell["undecided"] += 1
            print("GRAPH n=%d k=%d g=%d m=%d bridges=%d status=%s via=%s nodes=%s" % (
                n, k, g, r["edges_count"], len(r["bridges"]), r["status"],
                r.get("via", "-"), r.get("dpll_nodes", "-")))

        cell["elapsed_sec"] = round(time.time() - t_cell, 2)
        if cell["counterexample"] is not None:
            cell["status"] = "counterexample"
        elif cell["tested"] > 0 and cell["undecided"] == 0 and cell["gen_failed"] == 0 \
                and cell["tested"] == cell["graphs_target"]:
            cell["status"] = "all_orientable"
        elif cell["tested"] == 0:
            cell["status"] = "not_run"
        else:
            cell["status"] = "incomplete"
        total_tested += cell["tested"]
        total_orientable += cell["orientable"]
        total_undecided += cell["undecided"]
        total_bridges += cell["bridge_graphs"]
        total_disc += cell["disconnected_skipped"]
        total_genfail += cell["gen_failed"]
        scal["n=%d,k=%d" % (n, k)] = {"tested": cell["tested"], "elapsed_sec": cell["elapsed_sec"]}
        out_cells.append(cell)
        print("PROGRESS: " + json.dumps({"cell": "n=%d,k=%d" % (n, k), "status": cell["status"],
                                         "tested": cell["tested"],
                                         "orientable": cell["orientable"],
                                         "undecided": cell["undecided"],
                                         "disconnected_skipped": cell["disconnected_skipped"],
                                         "bridge_graphs": cell["bridge_graphs"],
                                         "elapsed_sec": cell["elapsed_sec"]}))

    n_cells = len(cells)
    cells_done = [c for c in out_cells if c["status"] == "all_orientable"]
    cells_not_run = [c for c in out_cells if c["status"] == "not_run"]
    cells_incomplete = [c for c in out_cells if c["status"] in ("incomplete",)]
    any_counter = (counterexample is not None) or any(c["status"] == "counterexample" for c in out_cells)

    if any_counter:
        result = "refutes"
    elif total_undecided > 0 or total_genfail > 0 or cells_not_run or cells_incomplete:
        result = "inconclusive"
    else:
        result = "supports"

    bound = {
        "n_range": [13, 20],
        "cells_total": n_cells,
        "cells_list": [[n, k] for (n, k) in cells],
        "graphs_per_cell": {("n=%d,k=%d" % (n, k)): graphs_per_cell(n, k) for (n, k) in cells},
        "graphs_tested_total": total_tested,
        "master_seed": MASTER_SEED,
        "per_graph_seed_rule": "seed = '<master_seed>|n=<n>|k=<k>|g=<graph index>'，random.Random(str) 确定性",
        "node_budget_per_graph": NODE_BUDGET,
        "sampling_not_exhaustive": True,
        "note": "图空间是抽样（每格固定种子的随机 k-正则图），不是对图空间的穷举；每个给定图上的定向判定是精确的（完整 DPLL）。"
    }
    payload = {
        "result": result,
        "bound": bound,
        "strategy": "random k-regular (circulant + 2-switch) + connectivity filter + local-repair solver + complete DPLL",
        "scaling": scal,
        "cells_summary": [{"n": c["n"], "k": c["k"], "status": c["status"], "tested": c["tested"],
                           "orientable": c["orientable"], "undecided": c["undecided"],
                           "disconnected_skipped": c["disconnected_skipped"],
                           "bridge_graphs": c["bridge_graphs"],
                           "elapsed_sec": c["elapsed_sec"]} for c in out_cells],
        "totals": {"tested": total_tested, "orientable": total_orientable,
                   "undecided": total_undecided, "bridge_graphs": total_bridges,
                   "disconnected_skipped": total_disc, "gen_failed": total_genfail,
                   "cells_all_orientable": len(cells_done), "cells_not_run": len(cells_not_run),
                   "cells_incomplete": len(cells_incomplete)},
        "counterexample": counterexample,
        "elapsed_sec": round(time.time() - T0, 1),
    }
    print("REPRO_RESULT: " + json.dumps(payload, ensure_ascii=False))
    sys.exit(0)


if __name__ == "__main__":
    main()
