#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""稠密档真值表 tail：n = 11, 12；k > n/2；k <= n-1；n*k 偶。

路线（与 code/exp/exhaust_orient_v4.py 同一枚举 / 判定路线，直接 import 复用）：
 1) 补图枚举：k > n/2 <=> d = n-1-k < n/2。d-正则简单图与 k-正则简单图取补是一一对应，
    同构类也一一对应 => 只枚举 d-正则同构类（1-WL + 2-WL 稳定细化分桶，桶内精确回溯同构判定），
    再取补得 k-正则图。n=11,12 且 k>n/2 时 d <= 4。
 2) 过滤：连通（BFS）+ 无桥（Tarjan 低点）。
 3) 判定（精确、不抽样）：见证 CSP —— 每个顶点选一个含它的三角形的循环定向作为「见证」，
    要求不同顶点的有向边要求不冲突；回溯 + 前向检查 + MRV，节点上限 NODE_CAP。
    节点上限用尽 => 该图记 unknown（不是 False）。
    交叉核对：pysat Glucose3（若可用）、见证定向独立复核、|E| <= 14 的 2^|E| 暴力第三路。
 4) 每 (n,k) 一行 PROGRESS，最后一行 REPRO_RESULT。

定位：这是**数值证据**（按同构类枚举 + 精确判定），不主张定理。
"""
import json
import os
import sys
import time

sys.setrecursionlimit(200000)
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import exhaust_orient_v4 as core  # noqa: E402  （同一枚举与判定路线）

NODE_CAP = 2000000
TAIL_PAIRS = [(11, 6), (11, 8), (11, 10), (12, 8), (12, 9), (12, 10), (12, 11), (12, 7)]


def witness_options(adj, v):
    opts = []
    for (u, w) in core.triangles_through(adj, v):
        opts.append(((v, u), (u, w), (w, v)))
        opts.append(((v, w), (w, u), (u, v)))
    return opts


def decide_capped(n, adj, node_cap=NODE_CAP):
    """见证 CSP。返回 (verdict, witness, nodes)：verdict = True / False / None(unknown)。"""
    opts = [witness_options(adj, v) for v in range(n)]
    if any(len(o) == 0 for o in opts):
        return False, None, 0
    assign = {}
    chosen = {}
    stats = {"nodes": 0, "capped": False}

    def compat(trip):
        local = {}
        for (x, y) in trip:
            key = (x, y) if x < y else (y, x)
            if key in assign and assign[key] != (x, y):
                return None
            if key in local and local[key] != (x, y):
                return None
            local[key] = (x, y)
        return local

    def feasible(v):
        out = []
        for trip in opts[v]:
            loc = compat(trip)
            if loc is not None:
                out.append((trip, loc))
        return out

    def rec(done):
        stats["nodes"] += 1
        if stats["nodes"] > node_cap:
            stats["capped"] = True
            return False
        if len(done) == n:
            return True
        best, best_f = None, None
        for v in range(n):
            if v in done:
                continue
            f = feasible(v)
            if best is None or len(f) < len(best_f):
                best, best_f = v, f
                if not f:
                    break
        if not best_f:
            return False
        for trip, loc in best_f:
            added = [k for k in loc if k not in assign]
            for k in added:
                assign[k] = loc[k]
            chosen[best] = trip
            done.add(best)
            if rec(done):
                return True
            done.discard(best)
            chosen.pop(best, None)
            for k in added:
                del assign[k]
            if stats["capped"]:
                return False
        return False

    ok = rec(set())
    if ok:
        return True, [chosen[v] for v in range(n)], stats["nodes"]
    if stats["capped"]:
        return None, None, stats["nodes"]
    return False, None, stats["nodes"]


def main():
    t_start = time.time()
    rows = []
    counterexamples = []
    result = "supports"
    max_wl_mismatch = []
    pysat_ok = True

    for (n, k) in TAIL_PAIRS:
        t0 = time.time()
        d = n - 1 - k
        gen_levels = {"count": 0, "last": None}

        def prog(i, cand, kept, mb, _g=gen_levels):
            _g["count"] += 1
            _g["last"] = [i, cand, kept, mb]

        try:
            dgraphs = core.gen_d_regular(n, d, progress=prog)
            gen_err = None
        except Exception as e:  # 生成器异常如实落盘，不吞
            dgraphs = []
            gen_err = "%s: %s" % (type(e).__name__, e)
        t_gen = time.time() - t0

        lit_expected = core.LIT.get((n, d))
        count_ok = (lit_expected is None) or (len(dgraphs) == lit_expected)
        if not count_ok:
            max_wl_mismatch.append({"n": n, "d": d, "generated": len(dgraphs),
                                    "literature": lit_expected})

        all_pairs = [(a, b) for a in range(n) for b in range(a + 1, n)]
        st = {"n": n, "k": k, "complement_degree": d,
              "d_regular_classes_generated": len(dgraphs),
              "literature_d_regular_total": lit_expected, "count_match": count_ok,
              "gen_sec": round(t_gen, 3), "gen_levels": gen_levels["count"],
              "gen_error": gen_err,
              "k_regular_connected": 0, "k_regular_connected_bridgeless": 0,
              "decided_true": 0, "decided_false": 0, "unknown_capped": 0,
              "witness_verified": 0, "witness_fail": 0,
              "sat_agree": 0, "sat_conflict": 0, "sat_unavailable": 0,
              "brute_checked": 0, "brute_conflict": 0, "max_csp_nodes": 0}

        for E in dgraphs:
            eset = set(E)
            kompl = [(a, b) for (a, b) in all_pairs if (a, b) not in eset]
            adj = core.adj_from_edges(n, kompl)
            if not core.is_connected(n, adj):
                continue
            st["k_regular_connected"] += 1
            if core.find_bridges(n, adj):
                continue
            st["k_regular_connected_bridgeless"] += 1

            verdict, wit, nodes = decide_capped(n, adj)
            st["max_csp_nodes"] = max(st["max_csp_nodes"], nodes)
            if verdict is True:
                st["decided_true"] += 1
                if core.verify_witness_orientation(n, adj, wit):
                    st["witness_verified"] += 1
                else:
                    st["witness_fail"] += 1
                    result = "inconclusive"
            elif verdict is False:
                st["decided_false"] += 1
                if len(counterexamples) < 3:
                    counterexamples.append({
                        "n": n, "k": k,
                        "edges": [list(e) for e in kompl],
                        "degree_check": all(len(adj[v]) == k for v in range(n)),
                        "connected": core.is_connected(n, adj),
                        "bridges": core.find_bridges(n, adj),
                        "method": "witness-CSP unsat over all vertices' triangles+directions, "
                                  "node cap not exhausted (nodes=%d)" % nodes,
                    })
            else:
                st["unknown_capped"] += 1

            sat = core.sat_decide(n, adj)
            if sat is None:
                st["sat_unavailable"] += 1
                pysat_ok = False
            elif verdict is not None:
                if bool(sat) == bool(verdict):
                    st["sat_agree"] += 1
                else:
                    st["sat_conflict"] += 1
                    result = "inconclusive"

            bf = core.brute_decide(n, adj)
            if bf is not None:
                st["brute_checked"] += 1
                if verdict is not None and bool(bf) != bool(verdict):
                    st["brute_conflict"] += 1
                    result = "inconclusive"

        st["sec"] = round(time.time() - t0, 3)
        rows.append(st)
        if st["k_regular_connected_bridgeless"] == 0:
            st["pair_state"] = "EMPTY"
        elif st["decided_false"] > 0:
            st["pair_state"] = "COUNTEREXAMPLE"
            result = "refutes"
        elif st["unknown_capped"] > 0:
            st["pair_state"] = "UNKNOWN_INCOMPLETE"
        else:
            st["pair_state"] = "ALL_TRUE"
        if gen_err is not None or not count_ok or st["unknown_capped"] > 0:
            if result != "refutes":
                result = "inconclusive"
        print("PROGRESS: " + json.dumps(st, ensure_ascii=False), flush=True)

    totals = {}
    for key in ("d_regular_classes_generated", "k_regular_connected",
                "k_regular_connected_bridgeless", "decided_true", "decided_false",
                "unknown_capped", "witness_verified", "witness_fail",
                "sat_agree", "sat_conflict", "sat_unavailable",
                "brute_checked", "brute_conflict"):
        totals[key] = sum(r[key] for r in rows)

    if totals["witness_fail"] or totals["sat_conflict"] or totals["brute_conflict"]:
        if result != "refutes":
            result = "inconclusive"
    if not pysat_ok:
        result = "inconclusive" if result != "refutes" else result
    if any(r["decided_false"] == 0 and r["unknown_capped"] == 0
           and r["k_regular_connected_bridgeless"] == 0 for r in rows):
        pass  # EMPTY 档是合法结论，不降级

    payload = {
        "result": result,
        "bound": {
            "n_range": [11, 12],
            "k_rule": "k = floor(n/2)+1 .. n-1 with n*k even (dense tail only; k<=n/2 不在本活范围)",
            "pairs": [[r["n"], r["k"]] for r in rows],
            "per_pair": {("%d,%d" % (r["n"], r["k"])): {
                "pair_state": r["pair_state"],
                "d_regular_classes_generated": r["d_regular_classes_generated"],
                "literature_d_regular_total": r["literature_d_regular_total"],
                "k_regular_connected_bridgeless": r["k_regular_connected_bridgeless"],
                "decided_true": r["decided_true"],
                "decided_false": r["decided_false"],
                "unknown_capped": r["unknown_capped"],
                "gen_sec": r["gen_sec"], "sec": r["sec"]} for r in rows},
        },
        "strategy": "complement enumeration: enumerate d-regular classes (d=n-1-k<=4) with "
                    "1-WL+2-WL sound invariant bucketing and exact backtracking isomorphism "
                    "check inside buckets -> take complement -> connected + bridgeless filter "
                    "-> exact decision by witness-CSP (backtracking + forward checking + MRV, "
                    "node_cap=%d, cap exhaustion => unknown) cross-checked by pysat Glucose3 "
                    "and witness re-verification, plus 2^|E| brute force for |E|<=14"
                    % NODE_CAP,
        "scaling": {
            "per_pair_sec": {("%d,%d" % (r["n"], r["k"])): r["sec"] for r in rows},
            "per_pair_gen_sec": {("%d,%d" % (r["n"], r["k"])): r["gen_sec"] for r in rows},
            "per_pair_gen_levels": {("%d,%d" % (r["n"], r["k"])): r["gen_levels"] for r in rows},
            "per_pair_max_csp_nodes": {("%d,%d" % (r["n"], r["k"])): r["max_csp_nodes"]
                                       for r in rows},
            "total_sec": round(time.time() - t_start, 3),
        },
        "totals": totals,
        "cross_checks": {
            "csp_vs_sat_agreements": totals["sat_agree"],
            "csp_vs_sat_conflicts": totals["sat_conflict"],
            "brute_force_checked": totals["brute_checked"],
            "brute_force_conflicts": totals["brute_conflict"],
            "witness_verified": totals["witness_verified"],
            "witness_fail": totals["witness_fail"],
            "pysat_available": pysat_ok,
            "literature_count_mismatches": max_wl_mismatch,
        },
        "claim_checked": "for every feasible (n,k) with n in {11,12}, k>n/2, k<=n-1, nk even, "
                         "and every connected k-regular bridgeless simple graph G on n vertices, "
                         "there is an orientation of E(G) in which every vertex lies on a "
                         "directed 3-cycle",
    }
    if counterexamples:
        payload["counterexample"] = counterexamples[0]
        if len(counterexamples) > 1:
            payload["counterexamples_more"] = counterexamples[1:]
    print("REPRO_RESULT:" + json.dumps(payload, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
