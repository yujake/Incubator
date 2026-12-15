#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""T(n,k) 补格 v3：(13,8) 逐图精确判定（补图 4-正则，13 顶点），余量内试 (14,9)。

为什么换生成器：exp:000028 的生成器用 2-WL 桶键，n=13/d=4 上太贵 —— exp:000066 里
(13,8) 生成到第 11 层耗 1727s 仍未完成。本版：位掩码邻接 + 整数着色的 1-WL 稳定
细化作桶键 + 桶内位掩码回溯精确着色同构判定。先跑已知类数自检
（3-正则 n=10 -> 21；4-正则 n=11 -> 266；4-正则 n=12 -> 1547；均含不连通图，
 与前序实验 exp:000019 自检/文献值一致），自检不过就整体报错、不冒充结论。

判定（每张原图，多路完备且必须同结论）：
  (A) 见证 CSP：每顶点选一个含它的三角形 + 一种循环定向，要求不同顶点对有向边的
      要求不冲突；回溯 + 前向检查 + MRV。合法定向 <=> 见证两两一致（未定边任意补全）。
  (B) SAT：每条无向边一个方向变元（True = 小编号->大编号）；每顶点一条
      「(三角形, 循环定向) 之并」大析取子句；pysat Glucose3。
  (C) |E| <= 16 时再跑全部 2^|E| 种定向的暴力（独立第三路）。
  可解图：见证合成实定向、未定边任意补全、逐顶点独立复核有向三角形存在。
"""
import itertools
import json
import sys
import time
import traceback

sys.setrecursionlimit(1 << 20)

T0 = time.time()
FRAMEWORK_TIMEOUT_NOTE = 3000
CLAIM_CELLS = [(13, 8)]
EXTRA_CELLS = [(14, 9)]
CAPS = {"13,8": 1200.0, "14,9": 600.0}
CLASS_CAP = 400000
BRUTE_MAX_M = 16
SELFCHECK = [(10, 3, 21), (11, 4, 266), (12, 4, 1547)]


def ek(u, v):
    return (u, v) if u < v else (v, u)


def popcount(x):
    return bin(x).count("1")


# ---------------- 图基本量（位掩码） ----------------
def connected(n, adj):
    seen = 1
    st = [0]
    while st:
        v = st.pop()
        m = adj[v] & ~seen
        while m:
            b = m & -m
            u = b.bit_length() - 1
            seen |= b
            st.append(u)
            m ^= b
    return seen == (1 << n) - 1


def find_bridges(n, adj):
    disc = [-1] * n
    low = [0] * n
    t = [0]
    out = []

    def dfs(v, pe):
        disc[v] = low[v] = t[0]
        t[0] += 1
        m = adj[v]
        while m:
            b = m & -m
            u = b.bit_length() - 1
            m ^= b
            if u == pe:
                continue
            if disc[u] == -1:
                dfs(u, v)
                low[v] = min(low[v], low[u])
                if low[u] > disc[v]:
                    out.append(ek(u, v))
            else:
                low[v] = min(low[v], disc[u])

    for s in range(n):
        if disc[s] == -1:
            dfs(s, -1)
    return out


def graph6(n, adj):
    bits = []
    for i in range(n):
        for j in range(i + 1, n):
            bits.append((adj[i] >> j) & 1)
    while len(bits) % 6:
        bits.append(0)
    out = chr(n + 63)
    for k in range(0, len(bits), 6):
        val = 0
        for b in bits[k:k + 6]:
            val = (val << 1) | b
        out += chr(val + 63)
    return out


# ---------------- 生成器：d-正则简单图全部同构类 ----------------
def feasible(n, d, adj, deg, start):
    tot = 0
    for j in range(start, n):
        r = d - deg[j]
        if r < 0:
            return False
        if r == 0:
            continue
        avail = 0
        for k in range(start, n):
            if k != j and deg[k] < d and not ((adj[j] >> k) & 1):
                avail += 1
        if r > avail:
            return False
        tot += r
    if tot % 2:
        return False
    slots = 0
    for a in range(start, n):
        if deg[a] >= d:
            continue
        for b in range(a + 1, n):
            if deg[b] < d and not ((adj[a] >> b) & 1):
                slots += 2
    return tot <= slots


def refine_key(n, adj, colors):
    cols = tuple(colors)
    while True:
        sigs = []
        for v in range(n):
            m = adj[v]
            nb = []
            while m:
                b = m & -m
                nb.append(cols[b.bit_length() - 1])
                m ^= b
            nb.sort()
            sigs.append((cols[v], tuple(nb)))
        uniq = sorted(set(sigs))
        mp = {s: i for i, s in enumerate(uniq)}
        new = tuple(mp[s] for s in sigs)
        if new == cols:
            return new
        cols = new


def bucket_key(n, adj, deg, start):
    colors = [0] * start + [2 + deg[v] for v in range(start, n)]
    return refine_key(n, adj, colors)


def iso_exact(n, a1, d1, a2, d2, start):
    c1 = [0] * start + [2 + d1[v] for v in range(start, n)]
    c2 = [0] * start + [2 + d2[v] for v in range(start, n)]
    bycol = {}
    for u in range(n):
        bycol.setdefault(c2[u], []).append(u)
    order = sorted(range(n), key=lambda v: (c1[v], -popcount(a1[v])))
    mp = [-1] * n
    used = [False] * n

    def bt(t):
        if t == n:
            return True
        v = order[t]
        for u in bycol.get(c1[v], ()):
            if used[u]:
                continue
            ok = True
            au = a2[u]
            for s in range(t):
                w = order[s]
                if ((a1[v] >> w) & 1) != ((au >> mp[w]) & 1):
                    ok = False
                    break
            if not ok:
                continue
            mp[v] = u
            used[u] = True
            if bt(t + 1):
                return True
            used[u] = False
            mp[v] = -1
        return False

    return bt(0)


def gen_d_regular(n, d, deadline, class_cap, tag=""):
    if d < 0 or d > n - 1:
        return ([], None) if d == 0 else ([], None)
    if d == 0:
        return ([tuple([0] * n)], None)
    if (n * d) % 2:
        return ([], None)
    level = [(tuple([0] * n), tuple([0] * n))]
    for i in range(n):
        nxt = []
        buckets = {}
        for (adj, deg) in level:
            need = d - deg[i]
            if need < 0:
                continue
            cand = [j for j in range(i + 1, n) if deg[j] < d and not ((adj[i] >> j) & 1)]
            if need > len(cand):
                continue
            for S in itertools.combinations(cand, need):
                adj2 = list(adj)
                deg2 = list(deg)
                for j in S:
                    adj2[i] |= 1 << j
                    adj2[j] |= 1 << i
                    deg2[i] += 1
                    deg2[j] += 1
                dg = tuple(deg2)
                if not feasible(n, d, adj2, dg, i + 1):
                    continue
                key = bucket_key(n, adj2, dg, i + 1)
                b = buckets.get(key)
                if b is None:
                    buckets[key] = [(adj2, dg)]
                    nxt.append((adj2, dg))
                else:
                    hit = False
                    for (a2, d2) in b:
                        if iso_exact(n, adj2, dg, a2, d2, i + 1):
                            hit = True
                            break
                    if not hit:
                        b.append((adj2, dg))
                        nxt.append((adj2, dg))
        level = nxt
        if i % 2 == 1 or i == n - 1:
            print("PROGRESS: " + json.dumps({"gen": tag, "layer": i + 1, "kept": len(level),
                                             "t": round(time.time() - T0, 1)}, ensure_ascii=False),
                  flush=True)
        if time.time() > deadline:
            return (None, "time_cap_at_layer_%d_kept_%d" % (i + 1, len(level)))
        if len(level) > class_cap:
            return (None, "class_cap_at_layer_%d_val_%d" % (i + 1, len(level)))
    return ([adj for (adj, deg) in level], None)


# ---------------- 判定 (A)：见证 CSP ----------------
def tri_pairs(n, adj, nbrs, v):
    out = []
    nb = nbrs[v]
    for i in range(len(nb)):
        a = nb[i]
        for j in range(i + 1, len(nb)):
            b = nb[j]
            if (adj[a] >> b) & 1:
                out.append((a, b) if a < b else (b, a))
    return out


def csp_decide(n, adj, nbrs):
    doms = []
    for v in range(n):
        lst = []
        for (a, b) in tri_pairs(n, adj, nbrs, v):
            lst.append({ek(v, a): (v, a), ek(a, b): (a, b), ek(b, v): (b, v)})
            lst.append({ek(v, b): (v, b), ek(b, a): (b, a), ek(a, v): (a, v)})
        if not lst:
            return False, None
        doms.append(lst)
    order = sorted(range(n), key=lambda v: len(doms[v]))
    assign = {}

    def conflict(v, wi, u, wj):
        da = doms[v][wi]
        db = doms[u][wj]
        for e in da:
            if e in db and db[e] != da[e]:
                return True
        return False

    def bt(k, avail):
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
            newav = {}
            dead = False
            for kk in range(k + 1, n):
                u = order[kk]
                vals = [wj for wj in avail[u] if not conflict(v, wi, u, wj)]
                if not vals:
                    dead = True
                    break
                newav[u] = vals
            if not dead and bt(k + 1, newav):
                return True
            del assign[v]
        return False

    ok = bt(0, {v: list(range(len(doms[v]))) for v in order})
    wit = None
    if ok:
        wit = [doms[v][assign[v]] for v in range(n)]
    return ok, wit


def verify_witness(n, adj, nbrs, wit, edges):
    d = {}
    if wit is None:
        return False
    for w in wit:
        for e, dr in w.items():
            if e in d and d[e] != dr:
                return False
            d[e] = dr
    for (u, v) in edges:
        e = ek(u, v)
        if e not in d:
            d[e] = (u, v)
    for v in range(n):
        found = False
        for (a, b) in tri_pairs(n, adj, nbrs, v):
            if d[ek(v, a)] == (v, a) and d[ek(a, b)] == (a, b) and d[ek(b, v)] == (b, v):
                found = True
                break
            if d[ek(v, b)] == (v, b) and d[ek(b, a)] == (b, a) and d[ek(a, v)] == (a, v):
                found = True
                break
        if not found:
            return False
    return True


# ---------------- 判定 (B)：SAT（pysat） ----------------
def sat_decide(n, adj, nbrs, edges):
    try:
        from pysat.solvers import Glucose3
    except Exception:
        return None
    idx = {e: i + 1 for i, e in enumerate(edges)}

    def lit(p, q):
        v = idx[ek(p, q)]
        return v if p < q else -v

    cls = []
    for v in range(n):
        cl = []
        for (a, b) in tri_pairs(n, adj, nbrs, v):
            cl.extend([lit(v, a), lit(a, b), lit(b, v)])
            cl.extend([lit(v, b), lit(b, a), lit(a, v)])
        if not cl:
            return False
        cls.append(cl)
    s = Glucose3(bootstrap_with=cls)
    try:
        return bool(s.solve())
    finally:
        s.delete()


# ---------------- 判定 (C)：2^|E| 暴力 ----------------
def brute_decide(n, adj, nbrs, edges):
    m = len(edges)
    tris = [tri_pairs(n, adj, nbrs, v) for v in range(n)]
    for mask in range(1 << m):
        dirn = {}
        for i, (u, v) in enumerate(edges):
            dirn[ek(u, v)] = (u, v) if ((mask >> i) & 1) else (v, u)
        good = True
        for v in range(n):
            found = False
            for (a, b) in tris[v]:
                if dirn[ek(v, a)] == (v, a) and dirn[ek(a, b)] == (a, b) and dirn[ek(b, v)] == (b, v):
                    found = True
                    break
                if dirn[ek(v, b)] == (v, b) and dirn[ek(b, a)] == (b, a) and dirn[ek(a, v)] == (a, v):
                    found = True
                    break
            if not found:
                good = False
                break
        if good:
            return True
    return False


# ---------------- 单格 ----------------
def run_cell(n, k, deadline):
    d = n - 1 - k
    rec = {"n": n, "k": k, "d": d}
    t1 = time.time()
    classes, why = gen_d_regular(n, d, deadline, CLASS_CAP, tag="%d,%d" % (n, k))
    rec["gen_sec"] = round(time.time() - t1, 2)
    if classes is None:
        rec["status"] = "unresolved_gen"
        rec["detail"] = why
        return rec
    rec["d_regular_classes"] = len(classes)
    conn = 0
    sol = 0
    unsol = 0
    brute_n = 0
    sat_unavail = 0
    ce = None
    for H in classes:
        if time.time() > deadline:
            rec["status"] = "unresolved_time"
            rec["detail"] = "decision loop timeout at connected=%d" % conn
            rec["connected_bridgeless"] = conn
            rec["solvable"] = sol
            rec["unsolvable"] = unsol
            return rec
        G = [0] * n
        for i in range(n):
            for j in range(i + 1, n):
                if not ((H[i] >> j) & 1):
                    G[i] |= 1 << j
                    G[j] |= 1 << i
        if not connected(n, G):
            continue
        if find_bridges(n, G):
            continue
        conn += 1
        edges = [(i, j) for i in range(n) for j in range(i + 1, n) if (G[i] >> j) & 1]
        nbrs = [[] for _ in range(n)]
        for (u, v) in edges:
            nbrs[u].append(v)
            nbrs[v].append(u)
        ok, wit = csp_decide(n, G, nbrs)
        if ok and not verify_witness(n, G, nbrs, wit, edges):
            raise RuntimeError("witness_verify_failed %d,%d" % (n, k))
        satv = sat_decide(n, G, nbrs, edges)
        if satv is None:
            sat_unavail += 1
        elif satv != ok:
            raise RuntimeError("csp_sat_mismatch %d,%d" % (n, k))
        if len(edges) <= BRUTE_MAX_M:
            brute_n += 1
            if brute_decide(n, G, nbrs, edges) != ok:
                raise RuntimeError("csp_brute_mismatch %d,%d" % (n, k))
        if ok:
            sol += 1
        else:
            unsol += 1
            if ce is None:
                ce = {"graph6": graph6(n, G), "edges": edges}
    rec.update({"connected_bridgeless": conn, "solvable": sol, "unsolvable": unsol,
                "brute_checked": brute_n, "sat_unavailable": sat_unavail})
    if conn == 0:
        rec["status"] = "EMPTY"
    elif unsol:
        rec["status"] = "COUNTEREXAMPLE"
        rec["counterexample"] = ce
    else:
        rec["status"] = "ALL_TRUE"
    return rec


# ---------------- 主流程 ----------------
def main():
    selfchk = {}
    ok_self = True
    for (n, d, exp) in SELFCHECK:
        cl, why = gen_d_regular(n, d, time.time() + 300.0, CLASS_CAP, tag="self%d,%d" % (n, d))
        got = None if cl is None else len(cl)
        selfchk["%d,%d" % (n, d)] = {"classes": got, "expected": exp, "why": why}
        print("PROGRESS: " + json.dumps({"selfcheck": "%d,%d" % (n, d), "classes": got,
                                         "expected": exp}, ensure_ascii=False), flush=True)
        if got != exp:
            ok_self = False
    if not ok_self:
        print("REPRO_RESULT: " + json.dumps({
            "result": "inconclusive",
            "bound": {"claim_cells": [list(c) for c in CLAIM_CELLS],
                      "extra_cells": [list(c) for c in EXTRA_CELLS],
                      "class_cap": CLASS_CAP, "per_cell_cap_sec": CAPS},
            "strategy": "fast layerwise d-regular class generation (bitmask + 1-WL int-color bucket key "
                        "+ exact bitmask colored-iso dedup) with known-count self-check first",
            "scaling": {"gen_sec": round(time.time() - T0, 2)},
            "selfcheck": selfchk,
            "why": "generator self-check failed => refuse to draw any cell conclusion"},
            ensure_ascii=False), flush=True)
        return 4

    results = {}
    order = []
    for cell in CLAIM_CELLS + EXTRA_CELLS:
        n, k = cell
        t1 = time.time()
        cap = CAPS.get("%d,%d" % (n, k), 600.0)
        try:
            rec = run_cell(n, k, t1 + cap)
        except Exception as e:
            rec = {"n": n, "k": k, "d": n - 1 - k, "status": "exception",
                   "detail": repr(e), "trace": traceback.format_exc()[-800:]}
        rec["elapsed"] = round(time.time() - t1, 3)
        results[(n, k)] = rec
        order.append(list(cell))
        print("PROGRESS: " + json.dumps({"n": n, "k": k, "d": n - 1 - k,
                                         "status": rec.get("status"),
                                         "d_regular_classes": rec.get("d_regular_classes"),
                                         "connected_bridgeless": rec.get("connected_bridgeless"),
                                         "solvable": rec.get("solvable"),
                                         "unsolvable": rec.get("unsolvable"),
                                         "detail": rec.get("detail"),
                                         "elapsed": rec["elapsed"]}, ensure_ascii=False), flush=True)

    good = ("ALL_TRUE", "EMPTY", "COUNTEREXAMPLE")
    claim_res = {}
    for (n, k) in CLAIM_CELLS:
        r = results[(n, k)]
        claim_res["%d,%d" % (n, k)] = r.get("status")
    unresolved = [c for c in CLAIM_CELLS if results[c].get("status") not in good]
    ces = [{"cell": "%d,%d" % c, "ce": results[c].get("counterexample")}
           for c in CLAIM_CELLS if results[c].get("status") == "COUNTEREXAMPLE"]
    if ces:
        overall = "refutes"
    elif unresolved:
        overall = "inconclusive"
    else:
        overall = "supports"

    summary = {"claim_cells": [list(c) for c in CLAIM_CELLS],
               "extra_cells": [list(c) for c in EXTRA_CELLS],
               "per_cell": {"%d,%d" % (n, k): results[(n, k)] for (n, k) in order},
               "selfcheck": selfchk}
    try:
        import os
        os.makedirs("out/exp-tables", exist_ok=True)
        with open("out/exp-tables/table-T-n13-8.json", "w", encoding="utf-8") as f:
            json.dump(summary, f, ensure_ascii=False, indent=1)
        summary["table_file"] = "out/exp-tables/table-T-n13-8.json"
    except Exception as e:
        summary["table_file_error"] = repr(e)
    print("TABLE: " + json.dumps(summary, ensure_ascii=False), flush=True)
    print("REPRO_RESULT: " + json.dumps({
        "result": overall,
        "bound": {"claim_cells": [list(c) for c in CLAIM_CELLS],
                  "extra_cells": [list(c) for c in EXTRA_CELLS],
                  "unresolved_claim_cells": [list(c) for c in unresolved],
                  "class_cap": CLASS_CAP, "per_cell_cap_sec": CAPS,
                  "brute_max_m": BRUTE_MAX_M},
        "strategy": "complement enumeration: every isomorphism class of d-regular simple graphs on n "
                    "vertices (d=n-1-k) via layerwise construction + degree-feasibility pruning + "
                    "1-WL integer-color stable refinement as bucket key + exact bitmask colored-iso dedup; "
                    "complement back to k-regular, keep connected & bridgeless; "
                    "per graph complete multi-route decision (witness CSP / pysat Glucose3 / 2^|E| brute if |E|<=16)",
        "scaling": {"%d,%d" % (n, k): results[(n, k)]["elapsed"] for (n, k) in order},
        "graph_totals": {"%d,%d" % (n, k): {"classes": results[(n, k)].get("d_regular_classes"),
                                            "connected_bridgeless": results[(n, k)].get("connected_bridgeless")}
                         for (n, k) in order},
        "selfcheck": selfchk,
        "counterexamples": ces,
        "table_file": summary.get("table_file")},
        ensure_ascii=False), flush=True)
    return 0 if overall == "supports" else 3


if __name__ == "__main__":
    try:
        rc = main()
    except Exception:
        print("FATAL: " + json.dumps({"trace": traceback.format_exc()[-3000:]}, ensure_ascii=False),
              flush=True)
        rc = 2
    sys.exit(rc)
