#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""稠密档真值表 tail：n = 11, 12；k > n/2；k <= n-1；n*k 为偶数（不碰 k <= n/2）。

路线：沿用历史跑通 n=4..12 的 code/exp/exp-000019.py（它的生成器用谱键分桶 + 桶内精确
回溯同构判定，比我上一版 import 的 2-WL 细化快得多），本脚本只做三件它没做的事：
 1) 只扫 n=11,12 的 k>n/2 参数（补图枚举：d = n-1-k <= 4）；
 2) 判定换成**带节点上限**的见证 CSP（上限用尽 => unknown，不是 False），
    并用 exp-000019 的 pysat 路径做独立交叉核对；
 3) 每 (n,k) 立刻打 PROGRESS，软预算到点后把剩余格记 unknown（不把没跑完写成 supports）。

判定命题：对给定 (n,k)，每个 n 顶点、k-正则、连通、无桥简单图 G 都存在边定向，使每个
顶点落在某个有向三角形上。每格三态：EMPTY / ALL_TRUE / COUNTEREXAMPLE / UNKNOWN。
"""
import importlib.util
import itertools
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
GEN_SRC = os.path.join(HERE, "exp-000019.py")
SOFT_BUDGET_SEC = 1080.0
NODE_CAP = 300000
SYS_REC = 100000

# (n, k, d = n-1-k, 文献已知 d-正则（含不连通）同构类数；仅作枚举完备性 sanity check)
PAIRS = [
    (11, 10, 0, 1),
    (12, 11, 0, 1),
    (11, 8, 2, 6),
    (12, 10, 1, 1),
    (12, 9, 2, 9),
    (12, 8, 3, 94),
    (11, 6, 4, 266),
    (12, 7, 4, 1547),
]


def load_gen():
    spec = importlib.util.spec_from_file_location("tt19", GEN_SRC)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class CapExceeded(Exception):
    pass


def triangles_through(adj, v):
    nb = sorted(adj[v])
    out = []
    for i in range(len(nb)):
        u = nb[i]
        for j in range(i + 1, len(nb)):
            w = nb[j]
            if w in adj[u]:
                out.append((u, w))
    return out


def csp_capped(n, adj, cap):
    """见证 CSP：每顶点选一个含它的三角形的循环定向作见证，要求不同顶点的有向边要求相容。
    回溯 + 前向检查 + MRV。返回 (verdict, nodes, witness)：verdict ∈ True/False/None（节点用尽）。
    完备性：见证两两相容 => 未定边任意补全即得合法定向；合法定向 => 每顶点取一个循环三角形当见证。
    """
    doms = []
    for v in range(n):
        lst = []
        for (u, w) in triangles_through(adj, v):
            lst.append(((v, u), (u, w), (w, v)))
            lst.append(((v, w), (w, u), (u, v)))
        if not lst:
            return False, 0, None
        doms.append(lst)
    sig = []
    for v in range(n):
        s = []
        for wit in doms[v]:
            dd = {}
            for (x, y) in wit:
                dd[frozenset((x, y))] = (x, y)
            s.append(dd)
        sig.append(s)
    order = sorted(range(n), key=lambda v: len(doms[v]))
    nodes = [0]
    assign = [-1] * n

    def conflict(vi, wi, vj, wj):
        a = sig[vi][wi]
        b = sig[vj][wj]
        for e, dr in a.items():
            if e in b and b[e] != dr:
                return True
        return False

    def bt(k, avail):
        nodes[0] += 1
        if nodes[0] > cap:
            raise CapExceeded()
        if k == n:
            return True
        v = order[k]
        for wi in avail[v]:
            ok = True
            for kk in range(k):
                u = order[kk]
                if conflict(v, wi, u, assign[u]):
                    ok = False
                    break
            if not ok:
                continue
            assign[v] = wi
            newavail = {}
            dead = False
            for kk in range(k + 1, n):
                u = order[kk]
                vals = [wj for wj in avail[u] if not conflict(v, wi, u, wj)]
                if not vals:
                    dead = True
                    break
                newavail[u] = vals
            if not dead and bt(k + 1, newavail):
                return True
            assign[v] = -1
        return False

    try:
        ok = bt(0, {v: list(range(len(doms[v]))) for v in order})
    except CapExceeded:
        return None, nodes[0], None
    if not ok:
        return False, nodes[0], None
    wit = [doms[v][assign[v]] if assign[v] >= 0 else None for v in range(n)]
    return True, nodes[0], wit


def verify_witness(n, adj, wit):
    """独立复核：见证给出的方向两两相容，且补全成整张定向后每顶点确有有向三角形。"""
    if wit is None or any(w is None for w in wit):
        return False
    dirn = {}
    for t in wit:
        for (x, y) in t:
            key = (min(x, y), max(x, y))
            if key in dirn and dirn[key] != (x, y):
                return False
            dirn[key] = (x, y)
    for u in range(n):
        for v in adj[u]:
            if u < v:
                dirn.setdefault((u, v), (u, v))
    for v in range(n):
        found = False
        for (a, b) in triangles_through(adj, v):
            e1 = (min(v, a), max(v, a))
            e2 = (min(a, b), max(a, b))
            e3 = (min(b, v), max(b, v))
            if dirn[e1] == (v, a) and dirn[e2] == (a, b) and dirn[e3] == (b, v):
                found = True
                break
            if dirn[e1] == (a, v) and dirn[e2] == (b, a) and dirn[e3] == (v, b):
                found = True
                break
        if not found:
            return False
    return True


def main():
    t_start = time.time()
    sys.setrecursionlimit(SYS_REC)
    gen = load_gen()
    rows = []
    counterexamples = []
    result = "supports"
    count_mismatch = []
    sat_missing = 0
    cap_hit = 0
    conflicts = 0

    for (n, k, d, lit) in PAIRS:
        t0 = time.time()
        rec = {"n": n, "k": k, "d_complement": d, "literature_d_regular_classes": lit}
        if time.time() - t_start > SOFT_BUDGET_SEC:
            rec.update({"status": "UNKNOWN", "why": "soft_budget_exhausted_before_start",
                        "classes_generated": 0, "connected": 0, "connected_bridgeless": 0,
                        "decided_yes": 0, "decided_no": 0, "unknown": 0, "sec": 0.0})
            rows.append(rec)
            print("PROGRESS: " + json.dumps(rec, ensure_ascii=False), flush=True)
            continue
        try:
            dgraphs = gen.gen_d_regular(n, d)
            gen_err = None
        except Exception as e:
            dgraphs = []
            gen_err = "%s: %s" % (type(e).__name__, e)
        t_gen = time.time() - t0
        allp = [(a, b) for a in range(n) for b in range(a + 1, n)]
        rec.update({"classes_generated": len(dgraphs), "gen_sec": round(t_gen, 3), "gen_error": gen_err,
                    "connected": 0, "connected_bridgeless": 0, "decided_yes": 0, "decided_no": 0,
                    "unknown": 0, "csp_sat_agree": 0, "csp_sat_conflict": 0, "sat_unavailable": 0,
                    "witness_verified": 0, "witness_fail": 0, "max_nodes": 0})
        if len(dgraphs) != lit:
            count_mismatch.append({"n": n, "k": k, "d": d, "generated": len(dgraphs), "literature": lit})
        for E in dgraphs:
            eset = set(E)
            comp = [(a, b) for (a, b) in allp if (a, b) not in eset]
            adj = [set() for _ in range(n)]
            for (a, b) in comp:
                adj[a].add(b)
                adj[b].add(a)
            if not gen.is_connected(n, adj):
                continue
            rec["connected"] += 1
            if gen.find_bridges(n, adj):
                continue
            rec["connected_bridgeless"] += 1
            verdict, nodes, wit = csp_capped(n, adj, NODE_CAP)
            rec["max_nodes"] = max(rec["max_nodes"], nodes)
            ok_sat = None
            try:
                ok_sat = gen.sat_decide(n, adj)
            except Exception:
                ok_sat = None
            if ok_sat is None:
                rec["sat_unavailable"] += 1
                sat_missing += 1
            else:
                if (verdict is not None) and (bool(ok_sat) != bool(verdict)):
                    rec["csp_sat_conflict"] += 1
                    conflicts += 1
                else:
                    rec["csp_sat_agree"] += 1
            if verdict is None:
                rec["unknown"] += 1
                cap_hit += 1
            elif verdict:
                rec["decided_yes"] += 1
                if verify_witness(n, adj, wit):
                    rec["witness_verified"] += 1
                else:
                    rec["witness_fail"] += 1
                    conflicts += 1
            else:
                rec["decided_no"] += 1
                if len(counterexamples) < 5:
                    counterexamples.append({
                        "n": n, "k": k,
                        "edges_complement_k_regular": [list(e) for e in comp],
                        "edges_d_regular_complement": [list(e) for e in E],
                        "verify": {"n_vertices": n, "k_regular": True,
                                   "connected": bool(gen.is_connected(n, adj)),
                                   "bridgeless": not bool(gen.find_bridges(n, adj)),
                                   "edges": len(comp)},
                        "method": "witness-CSP complete backtracking: UNSAT" +
                                  ("（pysat Glucose3 复核同为 UNSAT）" if ok_sat is False else
                                   "（pysat 不可用或未给结论，未复核）"),
                    })
        if gen_err is not None:
            rec["status"] = "UNKNOWN"
        elif rec["connected_bridgeless"] == 0:
            rec["status"] = "EMPTY"
        elif rec["unknown"] > 0:
            rec["status"] = "UNKNOWN"
        elif rec["decided_no"] > 0:
            rec["status"] = "COUNTEREXAMPLE"
        else:
            rec["status"] = "ALL_TRUE"
        rec["sec"] = round(time.time() - t0, 3)
        rows.append(rec)
        print("PROGRESS: " + json.dumps(rec, ensure_ascii=False), flush=True)

    if any(r["status"] == "COUNTEREXAMPLE" for r in rows):
        result = "refutes"
    if any(r["status"] in ("UNKNOWN",) for r in rows) or count_mismatch or conflicts:
        result = "inconclusive"
    if any(r["status"] == "COUNTEREXAMPLE" for r in rows):
        result = "refutes"

    payload = {
        "result": result,
        "bound": {
            "n_range": [11, 12],
            "k_rule": "for n in {11,12}: k = floor(n/2)+1 .. n-1 with n*k even（不碰 k<=n/2）",
            "pairs": [[r["n"], r["k"]] for r in rows],
            "per_nk": {("%d,%d" % (r["n"], r["k"])): {
                "status": r["status"], "d_complement": r["d_complement"],
                "classes_generated": r["classes_generated"],
                "literature_d_regular_classes": r["literature_d_regular_classes"],
                "connected": r["connected"], "connected_bridgeless": r["connected_bridgeless"],
                "decided_yes": r["decided_yes"], "decided_no": r["decided_no"],
                "unknown": r["unknown"]} for r in rows},
        },
        "strategy": "complement enumeration (k>n/2 <=> d=n-1-k<=4): reuse d-regular isomorphism-class "
                    "generator gen_d_regular of code/exp/exp-000019.py (orderly level-wise construction, "
                    "spectrum bucket key + exact backtracking iso check inside buckets, feasible_deg pruning); "
                    "complement -> connected (BFS) + bridgeless (Tarjan) filter; exact decision by witness-CSP "
                    "with node cap (cap exhausted => unknown, not False), cross-checked by pysat Glucose3 SAT "
                    "and by independent re-verification of the witness orientation",
        "scaling": {"per_nk_sec": {("%d,%d" % (r["n"], r["k"])): r["sec"] for r in rows},
                    "per_nk_gen_sec": {("%d,%d" % (r["n"], r["k"])): r.get("gen_sec") for r in rows},
                    "total_sec": round(time.time() - t_start, 3)},
        "checks": {"literature_count_mismatches": count_mismatch,
                   "csp_vs_sat_conflicts": conflicts,
                   "cap_exhausted_graphs": cap_hit,
                   "sat_unavailable_graphs": sat_missing,
                   "witness_verified": sum(r["witness_verified"] for r in rows),
                   "witness_fail": sum(r["witness_fail"] for r in rows),
                   "node_cap_per_graph": NODE_CAP},
        "claim_checked": "for every (n,k) with n in {11,12}, k>n/2, k<=n-1, nk even, every connected "
                         "k-regular bridgeless simple graph G on n vertices admits an orientation in "
                         "which every vertex lies on a directed triangle",
    }
    if counterexamples:
        payload["counterexample"] = counterexamples[0]
        if len(counterexamples) > 1:
            payload["counterexamples_more"] = counterexamples[1:]
    print("REPRO_RESULT: " + json.dumps(payload, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
