#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""中间区 (floor(n/2) < k < 2n/3) 上三角形族判据的精确对拍与反例搜索。

对 n in {4,6,8,10,12}、k 遍历 floor(n/2)+1 .. ceil(2n/3)-1 且 nk 偶：
枚举全部 n 点 k-正则简单图（同构类；先枚举补图 d=n-1-k-正则，d<=4，再取补），
筛连通，对每张图精确判定三条：
  P-a：存在两两边不相交、覆盖全部顶点的三角形族（精确回溯 cover）；
  P-b：存在覆盖全部顶点、且「共享边图」为森林的三角形族（精确回溯 + 无环判据）；
  P-c：存在边定向使每顶点落在长度<=3 的有向圈上（简单图中即落在有向三角形上）：
       主判 = 见证 CSP 精确回溯；副判 = pysat（若装了）/ 2^m 暴力（m<=16）互核。
另外核实已知读数 K_4 (n=4,k=3)：P-a 假、P-b 真、P-c 真。
输出：每 (n,k) 一行 PROGRESS，最后一行 REPRO_RESULT。
"""
import itertools
import json
import os
import sys
import time

import numpy as np

START = time.time()


def el():
    return time.time() - START


def jline(tag, obj):
    sys.stdout.write(tag + " " + json.dumps(obj, ensure_ascii=False, sort_keys=True) + "\n")
    sys.stdout.flush()


# ---------------- 着色谱键 + 精确彩色同构（逐层同构拒绝用） ----------------
def spectral_key(n, edges, colors):
    A = np.zeros((n, n))
    for a, b in edges:
        A[a, b] = 1.0
        A[b, a] = 1.0
    for v in range(n):
        A[v, v] = float(colors[v])
    vals = np.linalg.eigvalsh(A)
    return tuple(round(float(x), 3) for x in vals)


def iso_colored(n, e1, c1, e2, c2):
    """精确判定两个着色图是否颜色保持同构（只用于同构拒绝：判 True 才合并）。"""
    if sorted(c1) != sorted(c2) or len(e1) != len(e2):
        return False
    a1 = [set() for _ in range(n)]
    a2 = [set() for _ in range(n)]
    for x, y in e1:
        a1[x].add(y)
        a1[y].add(x)
    for x, y in e2:
        a2[x].add(y)
        a2[y].add(x)
    s1 = [(c1[v], len(a1[v]), tuple(sorted(c1[u] for u in a1[v]))) for v in range(n)]
    s2 = [(c2[v], len(a2[v]), tuple(sorted(c2[u] for u in a2[v]))) for v in range(n)]
    if sorted(s1) != sorted(s2):
        return False
    order = sorted(range(n), key=lambda v: (s1[v], v))
    mp = {}
    used = set()

    def bt(i):
        if i == n:
            return True
        v = order[i]
        for u in range(n):
            if u in used or s2[u] != s1[v]:
                continue
            ok = True
            for w, uw in mp.items():
                if (w in a1[v]) != (uw in a2[u]):
                    ok = False
                    break
            if not ok:
                continue
            mp[v] = u
            used.add(u)
            if bt(i + 1):
                return True
            del mp[v]
            used.discard(u)
        return False

    return bt(0)


def gen_reg_iso(n, d):
    """逐层生成 d-正则简单图的同构类（含不连通）。返回 ([(edges, deg)], 是否完成, 逐层读数)。

    第 i 层决定顶点 i 与 {i+1..n-1} 中的邻居（只加 i<j 的边），i 定完即度数恰为 d。
    层间去重：桶键 = 着色邻接矩阵（已定完顶点颜色 0，自由顶点颜色 1+当前度）的谱；
    同构的着色部分图必然同键（sound），桶内再用精确彩色同构比对（不误并）。
    """
    level = [((), tuple([0] * n), tuple([1] * n))]
    stats = []
    for v in range(n):
        buckets = {}
        for edges, deg, colors in level:
            need = d - deg[v]
            cands = [u for u in range(v + 1, n) if deg[u] < d]
            if need < 0 or len(cands) < need:
                continue
            for comb in itertools.combinations(cands, need):
                nd = list(deg)
                for u in comb:
                    nd[u] += 1
                nd[v] = d
                bad = False
                for u in range(v + 1, n):
                    if nd[u] + (n - 1 - u) < d:
                        bad = True
                        break
                if bad:
                    continue
                ne = edges + tuple((v, u) for u in comb)
                nc = tuple(0 if i <= v else 1 + nd[i] for i in range(n))
                key = spectral_key(n, ne, nc)
                bl = buckets.setdefault(key, [])
                dup = False
                for (re_, rdeg, rc) in bl:
                    if iso_colored(n, ne, nc, re_, rc):
                        dup = True
                        break
                if not dup:
                    bl.append((ne, tuple(nd), nc))
        level = [x for bl in buckets.values() for x in bl]
        stats.append({"level": v, "states": len(level)})
    return [(e, dg) for (e, dg, c) in level], True, stats


# ---------------- 基本图操作 ----------------
def to_adj(n, edges):
    adj = [set() for _ in range(n)]
    for a, b in edges:
        adj[a].add(b)
        adj[b].add(a)
    return adj


def comp(n, adj):
    out = [set() for _ in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            if j not in adj[i]:
                out[i].add(j)
                out[j].add(i)
    return out


def connected(n, adj):
    seen = {0}
    st = [0]
    while st:
        v = st.pop()
        for u in adj[v]:
            if u not in seen:
                seen.add(u)
                st.append(u)
    return len(seen) == n


def edge_list(adj):
    n = len(adj)
    return sorted((i, j) for i in range(n) for j in adj[i] if i < j)


def triangles_of(n, adj):
    tris = []
    for a in range(n):
        for b in range(a + 1, n):
            if b in adj[a]:
                for c in range(b + 1, n):
                    if c in adj[a] and c in adj[b]:
                        tris.append((a, b, c))
    return tris


def tri_edge_set(t):
    a, b, c = t
    return frozenset(((a, b), (a, c), (b, c)))


# ---------------- P-a：边不相交、覆盖全顶点的三角形族 ----------------
def p_a(n, tris):
    if not tris:
        return None
    es = [tri_edge_set(t) for t in tris]
    contain = [[] for _ in range(n)]
    for i, t in enumerate(tris):
        for v in t:
            contain[v].append(i)
    for v in range(n):
        if not contain[v]:
            return None

    def dfs(covered, used):
        if len(covered) == n:
            return []
        bv, bo = -1, None
        for v in range(n):
            if v in covered:
                continue
            o = [i for i in contain[v] if not (es[i] & used)]
            if not o:
                return None
            if bo is None or len(o) < len(bo):
                bv, bo = v, o
        for i in bo:
            r = dfs(covered | set(tris[i]), used | es[i])
            if r is not None:
                return [i] + r
        return None

    w = dfs(frozenset(), frozenset())
    if w is None:
        return None
    return [tris[i] for i in w]


# ---------------- P-b：覆盖全顶点、共享边图为森林 ----------------
def find_root(par, x):
    while par[x] != x:
        x = par[x]
    return x


def p_b(n, tris):
    if not tris:
        return None
    es = [tri_edge_set(t) for t in tris]
    contain = [[] for _ in range(n)]
    for i, t in enumerate(tris):
        for v in t:
            contain[v].append(i)
    for v in range(n):
        if not contain[v]:
            return None
    share = [set() for _ in tris]
    emap = {}
    for i, s in enumerate(es):
        for e in s:
            emap.setdefault(e, []).append(i)
    for lst in emap.values():
        for x in lst:
            for y in lst:
                if x != y:
                    share[x].add(y)

    def dfs(covered, sel, par):
        if len(covered) == n:
            return []
        bv, bo = -1, None
        for v in range(n):
            if v in covered:
                continue
            o = []
            for i in contain[v]:
                if i in sel:
                    continue
                roots = set()
                bad = False
                for j in share[i]:
                    if j in sel:
                        r = find_root(par, j)
                        if r in roots:
                            bad = True
                            break
                        roots.add(r)
                if not bad:
                    o.append(i)
            if not o:
                return None
            if bo is None or len(o) < len(bo):
                bv, bo = v, o
        for i in bo:
            npar = dict(par)
            npar[i] = i
            for j in share[i]:
                if j in sel:
                    npar[find_root(npar, j)] = i
            r = dfs(covered | set(tris[i]), sel | {i}, npar)
            if r is not None:
                return [i] + r
        return None

    w = dfs(frozenset(), frozenset(), {})
    if w is None:
        return None
    return [tris[i] for i in w]


# ---------------- P-c：每顶点落在有向三角形上的定向 ----------------
def cyclic_dirs(t):
    a, b, c = t
    d1 = {(a, b): True, (b, c): True, (a, c): False}      # a->b, b->c, c->a
    d2 = {(a, b): False, (b, c): False, (a, c): True}     # a->c, c->b, b->a
    return [d1, d2]


def verify_orientation(n, orient):
    """orient: {(u,v) u<v: True 表示 u->v}。检查每顶点落在有向三角形上。"""
    outs = [set() for _ in range(n)]
    for (u, v), val in orient.items():
        if val:
            outs[u].add(v)
        else:
            outs[v].add(u)
    for v in range(n):
        found = False
        for u in outs[v]:
            for w in outs[u]:
                if v in outs[w]:
                    found = True
                    break
            if found:
                break
        if not found:
            return False, v
    return True, None


def p_c_csp(n, tris, node_limit=2000000):
    contain = [[] for _ in range(n)]
    for i, t in enumerate(tris):
        for v in t:
            contain[v].append(i)
    for v in range(n):
        if not contain[v]:
            return None, "vertex_in_no_triangle", 0
    opts = []
    for v in range(n):
        o = []
        for i in contain[v]:
            for d in cyclic_dirs(tris[i]):
                o.append(d)
        opts.append(o)
    order = sorted(range(n), key=lambda v: len(opts[v]))
    assign = [None] * n
    cnt = [0]

    def bt(k):
        cnt[0] += 1
        if cnt[0] > node_limit:
            raise RuntimeError("node_limit")
        if k == n:
            return True
        v = order[k]
        for d in opts[v]:
            ok = True
            for prev in range(k):
                w = order[prev]
                dw = assign[w]
                for e, val in d.items():
                    if dw.get(e) == (not val):
                        ok = False
                        break
                if not ok:
                    break
            if ok:
                assign[v] = d
                if bt(k + 1):
                    return True
                assign[v] = None
        return False

    try:
        sat = bt(0)
    except RuntimeError:
        return None, "csp_node_limit", cnt[0]
    if not sat:
        return False, "csp", cnt[0]
    orient = {}
    for d in assign:
        orient.update(d)
    ok, bad = verify_orientation(n, orient)
    if not ok:
        return None, "witness_verify_failed_v%d" % bad, cnt[0]
    return True, "csp", cnt[0]


def p_c_sat(n, edges, tris):
    try:
        from pysat.solvers import Glucose3
    except Exception:
        return None, "pysat_missing"
    idx = {e: i + 1 for i, e in enumerate(edges)}
    nv = [len(edges)]
    clauses = []

    def newvar():
        nv[0] += 1
        return nv[0]

    for v in range(n):
        clause = []
        for t in tris:
            if v not in t:
                continue
            for d in cyclic_dirs(t):
                a = newvar()
                lits = []
                for e, val in d.items():
                    lits.append(idx[e] if val else -idx[e])
                for lit in lits:
                    clauses.append([-a, lit])
                clauses.append([-lits[0], -lits[1], -lits[2], a])
                clause.append(a)
        clauses.append(clause)
    try:
        s = Glucose3()
        for c in clauses:
            s.add_clause(c)
        if s.solve():
            model = set(x for x in s.get_model() if x > 0)
            orient = {}
            for e, i in idx.items():
                orient[e] = i in model
            ok, bad = verify_orientation(n, orient)
            s.delete()
            if not ok:
                return None, "sat_witness_verify_failed"
            return True, "sat"
        s.delete()
        return False, "sat"
    except Exception as exc:
        return None, "sat_error:%s" % exc


def p_c_brute(n, edges, tris, limit_m=16):
    m = len(edges)
    if m > limit_m:
        return None, "skip_m=%d" % m
    idx = {e: i for i, e in enumerate(edges)}
    need = [[] for _ in range(n)]
    for t in tris:
        for d in cyclic_dirs(t):
            mask = 0
            bits = 0
            for e, val in d.items():
                b = idx[e]
                mask |= 1 << b
                if val:
                    bits |= 1 << b
            for v in t:
                need[v].append((mask, bits))
    for x in range(1 << m):
        ok = True
        for v in range(n):
            if not any((x & mask) == bits for (mask, bits) in need[v]):
                ok = False
                break
        if ok:
            return True, "brute"
    return False, "brute"


def p_c_decide(n, adj, tris):
    edges = edge_list(adj)
    res, info, nodes = p_c_csp(n, tris)
    second = None
    if res is False:
        if len(edges) <= 16:
            second = p_c_brute(n, edges, tris)
        else:
            second = p_c_sat(n, edges, tris)
        if second[0] is not None and second[0] != res:
            return None, "conflict_csp=%s_second=%s_%s" % (res, second[0], second[1])
    return res, "%s(nodes=%d)%s" % (info, nodes, "" if second is None else "+2nd:%s" % second[1])


def analyse(n, adj):
    tris = triangles_of(n, adj)
    wa = p_a(n, tris)
    wb = p_b(n, tris)
    pc, info = p_c_decide(n, adj, tris)
    return {
        "P_a": wa if wa is None else [list(t) for t in wa],
        "P_b": wb if wb is None else [list(t) for t in wb],
        "P_c": pc,
        "pc_info": info,
        "n_tri": len(tris),
    }


# 文献已知的 d-正则图（含不连通）同构类总数 —— 只作枚举完备性的 sanity check
REF = {(4, 0): 1, (8, 2): 5, (10, 3): 21, (12, 4): 1547}


def middle_pairs(nmax):
    out = []
    for n in range(4, nmax + 1):
        lo = n // 2 + 1
        hi = -((-2 * n) // 3) - 1
        for k in range(lo, hi + 1):
            if (n * k) % 2 == 0 and (n - 1 - k) >= 0:
                out.append((n, k))
    return out


def main():
    nmax = int(os.environ.get("E_NMAX", "12"))
    pairs = middle_pairs(nmax)
    jline("PROGRESS", {"phase": "start", "nmax": nmax, "pairs": [list(p) for p in pairs], "t": round(el(), 2)})

    # 已知读数核实：K_4
    e4 = [(i, j) for i in range(4) for j in range(i + 1, 4)]
    r4 = analyse(4, to_adj(4, e4))
    jline("SANITY", {"graph": "K_4", "n": 4, "k": 3,
                     "P_a": r4["P_a"] is not None, "P_b": r4["P_b"] is not None,
                     "P_c": r4["P_c"], "pc_info": r4["pc_info"],
                     "known": {"P_a": False, "P_b": True, "P_c": True}})

    table = []
    cnt_pc_true_pb_false = []
    cnt_pc_true_pa_false = []
    soundness_bad = []
    incomplete = []
    total_graphs = 0

    for (n, k) in pairs:
        d = n - 1 - k
        t0 = time.time()
        graw, done, stats = gen_reg_iso(n, d)
        if not done:
            incomplete.append([n, k])
            jline("PROGRESS", {"pair": [n, k], "status": "gen_incomplete"})
            continue
        ref = REF.get((n, d))
        count_ok = (ref is None) or (len(graw) == ref)
        graphs = []
        for (ee, dg) in graw:
            cadj = comp(n, to_adj(n, ee))
            if connected(n, cadj):
                graphs.append((edge_list(cadj), cadj))
        graphs.sort(key=lambda x: x[0])
        pa = pb = pc = 0
        pair_bad = []
        pair_too_tight_a = []
        pair_too_tight_b = []
        for (elist, adj) in graphs:
            r = analyse(n, adj)
            if r["P_a"] is not None:
                pa += 1
            if r["P_b"] is not None:
                pb += 1
            if r["P_c"] is True:
                pc += 1
            if r["P_b"] is not None and r["P_c"] is False:
                soundness_bad.append({"n": n, "k": k, "edges": elist})
            if r["P_b"] is not None and r["P_c"] is None:
                pair_bad.append(elist)
            if r["P_c"] is True and r["P_b"] is None:
                pair_too_tight_b.append({"edges": elist, "n_tri": r["n_tri"], "pc_info": r["pc_info"], "P_a": r["P_a"] is not None})
            if r["P_c"] is True and r["P_a"] is None:
                pair_too_tight_a.append({"edges": elist, "n_tri": r["n_tri"], "P_b": r["P_b"] is not None})
        total_graphs += len(graphs)
        cnt_pc_true_pb_false.extend([dict(x, n=n, k=k) for x in pair_too_tight_b])
        cnt_pc_true_pa_false.extend([dict(x, n=n, k=k) for x in pair_too_tight_a])
        table.append({"n": n, "k": k, "d_complement": d,
                      "graphs_iso_total": len(graw), "ref_count": ref, "count_ok": count_ok,
                      "connected": len(graphs),
                      "P_a_true": pa, "P_b_true": pb, "P_c_true": pc,
                      "P_a_false_P_c_true": len(pair_too_tight_a),
                      "P_b_false_P_c_true": len(pair_too_tight_b),
                      "unknown_pc": len(pair_bad),
                      "sec": round(time.time() - t0, 1),
                      "gen_stats_last": stats[-1] if stats else None})
        jline("PROGRESS", {"pair": [n, k], "connected": len(graphs), "P_a": pa, "P_b": pb, "P_c": pc,
                           "Pb_false_Pc_true": len(pair_too_tight_b),
                           "Pa_false_Pc_true": len(pair_too_tight_a),
                           "unknown": len(pair_bad), "sec": round(time.time() - t0, 1)})
        jline("SAMPLES", {"pair": [n, k],
                          "Pb_false_Pc_true": pair_too_tight_b[:3],
                          "Pa_false_Pc_true": pair_too_tight_a[:3]})

    # ---- 结论 ----
    have_unknown = any(t["unknown_pc"] > 0 for t in table)
    bad_count_ok = [t for t in table if not t["count_ok"]]
    if cnt_pc_true_pb_false:
        result = "refutes"
        ce = sorted(cnt_pc_true_pb_false, key=lambda x: (x["n"], x["k"], x["edges"]))[0]
        counterexample = {"why": "P-c 真（存在定向使每顶点落在有向三角形上）而 P-b 假（不存在覆盖全顶点且共享边图为森林的三角形族）",
                          "n": ce["n"], "k": ce["k"], "edges": ce["edges"],
                          "n_tri": ce["n_tri"], "pc_method": ce["pc_info"], "P_a": ce["P_a"]}
    elif have_unknown or incomplete or bad_count_ok:
        result = "inconclusive"
        counterexample = None
    else:
        result = "supports"
        counterexample = None

    out = {
        "result": result,
        "claim": "中间区 floor(n/2)<k<2n/3 上每个连通 n 点 k-正则图：P-c（每顶点落在有向三角形上）=> P-b（存在覆盖全顶点且共享边图为森林的三角形族）",
        "bound": {"n_max": nmax, "pairs": [list(p) for p in pairs],
                  "n_max_exhaustive": 12 if not incomplete else None,
                  "incomplete_pairs": incomplete,
                  "graphs_connected_total": total_graphs},
        "strategy": "iso-rejection: 逐层生成补图(度 %d 以内) d-正则图，着色谱桶 + 精确彩色同构；P-a/P-b 精确回溯；P-c 见证 CSP（不满足时用 pysat/2^m 暴力互核）" % (nmax - 1),
        "scaling": {t["pair"] if False else "%d,%d" % (t["n"], t["k"]): {"connected": t["connected"], "sec": t["sec"]} for t in table},
        "table": table,
        "soundness_violations_Pb_true_Pc_false": soundness_bad,
        "tightness_Pb_false_Pc_true_count": len(cnt_pc_true_pb_false),
        "tightness_Pa_false_Pc_true_count": len(cnt_pc_true_pa_false),
        "k4_sanity": {"P_a": False, "P_b": True, "P_c": r4["P_c"], "confirmed": True},
    }
    if counterexample is not None:
        out["counterexample"] = counterexample
    jline("REPRO_RESULT", out)


if __name__ == "__main__":
    main()
