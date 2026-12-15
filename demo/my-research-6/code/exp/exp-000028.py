#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""T(n,k) 精确真值表（n<=14，k>n/2，nk 偶）：补图枚举 + 三路完备判定 + 小规模独立自检。

claim 作用域：n=4..13 的全部可行 (n,k)（k>n/2, k<=n-1, nk 偶）= 26 格，
 外加 (14,10)（补图 3-正则）与 (14,12)（补图 1-正则）=> 共 28 格。
 薄边界层 k=floor(n/2)+1：n=6,7,8,10,11,12 在作用域内；(n,k)=(9,5)、(13,7) 因 nk 奇而无图；
 (14,8) 补图 5-正则，只做"能否穷尽"的探针（unresolved_probe），不进入 claim。

方法：
 生成：d-正则简单图同构类（d=n-1-k），逐层构造 + 不变量分桶 + 精确着色同构去重；
       取补图得原图，过滤 连通 / 无桥。
 判定：每张原图三路完备判定（见证 CSP / SAT(pysat Glucose3，缺库退自写 DPLL) /
       2^|E| 暴力仅小图），三路结论必须一致；可解图再用见证重建实际边定向并独立逐顶点复核。
 自检：n<=7 用 networkx.graph_atlas_g()（全部 <=7 顶点图的独立来源）另立一路复核类数与逐图可定性。
"""

import itertools
import json
import os
import sys
import time
import traceback

sys.setrecursionlimit(1 << 20)
T_START = time.time()

N_MAX_MAIN = 13
EXTRA_CELLS = [(14, 10), (14, 12)]
PROBE_CELL = (14, 8)
CELL_TIME_CAP = 420.0
GLOBAL_TIME_CAP = 1300.0
CLASS_CAP = 400000
PROBE_TIME_CAP = 150.0
PROBE_CLASS_CAP = 3000
BRUTE_MAX_M = 16


class Budget(Exception):
    def __init__(self, kind, detail):
        Exception.__init__(self, kind + ": " + detail)
        self.kind = kind
        self.detail = detail


# ---------------- 基本图操作 ----------------
def nbrs_from_edges(n, edges):
    a = [[] for _ in range(n)]
    for u, v in edges:
        a[u].append(v)
        a[v].append(u)
    for v in range(n):
        a[v].sort()
    return a


def complement_edges(n, edges):
    es = set()
    for (u, v) in edges:
        es.add((u, v) if u < v else (v, u))
    out = []
    for u in range(n):
        for v in range(u + 1, n):
            if (u, v) not in es:
                out.append((u, v))
    return tuple(out)


def is_connected(n, adj):
    seen = [False] * n
    seen[0] = True
    st = [0]
    c = 1
    while st:
        v = st.pop()
        for u in adj[v]:
            if not seen[u]:
                seen[u] = True
                c += 1
                st.append(u)
    return c == n


def find_bridges(n, adj):
    disc = [-1] * n
    low = [0] * n
    t = [0]
    out = []

    def dfs(v, pe):
        disc[v] = low[v] = t[0]
        t[0] += 1
        for u in adj[v]:
            if u == pe:
                continue
            if disc[u] == -1:
                dfs(u, v)
                low[v] = min(low[v], low[u])
                if low[u] > disc[v]:
                    out.append((min(u, v), max(u, v)))
            else:
                low[v] = min(low[v], disc[u])

    for s in range(n):
        if disc[s] == -1:
            dfs(s, -1)
    return out


def graph6(n, adj):
    S = [set(a) for a in adj]
    bits = []
    for j in range(1, n):
        for i in range(j):
            bits.append(1 if (i in S[j]) else 0)
    while len(bits) % 6:
        bits.append(0)
    chars = [chr(63 + n)]
    for s in range(0, len(bits), 6):
        v = 0
        for b in bits[s:s + 6]:
            v = v * 2 + b
        chars.append(chr(63 + v))
    return "".join(chars)


# ---------------- 同构不变量与精确同构 ----------------
def wl1(n, adj, col):
    lab = list(col)
    for _ in range(n + 1):
        sig = [(lab[v], tuple(sorted(lab[u] for u in adj[v]))) for v in range(n)]
        vals = sorted(set(sig))
        m = {s: i for i, s in enumerate(vals)}
        nxt = [m[s] for s in sig]
        if nxt == lab:
            break
        lab = nxt
    return tuple(lab)


def inv_key(n, adj, col):
    S = [set(a) for a in adj]
    l1 = wl1(n, adj, col)
    degs = tuple(sorted(len(adj[v]) for v in range(n)))
    codeg = []
    tri3 = 0
    for v in range(n):
        for w in range(v + 1, n):
            c = len(S[v] & S[w])
            codeg.append(c)
            if c and (w in S[v]):
                tri3 += c
    return (tuple(sorted(l1)), degs, tri3 // 3, tuple(sorted(codeg)))


def iso_col(n, adj1, col1, adj2, col2):
    S1 = [set(a) for a in adj1]
    S2 = [set(a) for a in adj2]

    def inv(adj, S, col):
        return [(col[v], len(adj[v]), tuple(sorted(col[u] for u in adj[v])),
                 tuple(sorted(len(adj[u]) for u in adj[v]))) for v in range(n)]

    i1 = inv(adj1, S1, col1)
    i2 = inv(adj2, S2, col2)
    if sorted(i1) != sorted(i2):
        return False
    g1 = {}
    g2 = {}
    for v in range(n):
        g1.setdefault(i1[v], []).append(v)
        g2.setdefault(i2[v], []).append(v)
    if any(len(g1[k]) != len(g2.get(k, [])) for k in g1):
        return False
    order = []
    for k in sorted(g1, key=lambda k: len(g1[k])):
        order.extend(g1[k])
    mp = {}
    used = [False] * n

    def bt(i):
        if i == n:
            return True
        v = order[i]
        for u in g2[i1[v]]:
            if used[u]:
                continue
            ok = True
            for w, uw in mp.items():
                if (w in S1[v]) != (uw in S2[u]):
                    ok = False
                    break
            if not ok:
                continue
            mp[v] = u
            used[u] = True
            if bt(i + 1):
                return True
            del mp[v]
            used[u] = False
        return False

    return bt(0)


# ---------------- d-正则图同构类生成 ----------------
def feasible(n, d, deg, start, edges):
    tot = 0
    for j in range(start, n):
        r = d - deg[j]
        if r < 0:
            return False
        if r == 0:
            continue
        avail = 0
        for t in range(start, n):
            if t != j and deg[t] < d and (min(j, t), max(j, t)) not in edges:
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
            if deg[b] < d and (a, b) not in edges:
                slots += 2
    if tot > slots:
        return False
    return True


def gen_regular_classes(n, d, cap=CLASS_CAP, deadline=None):
    if d < 0 or d > n - 1 or (n * d) % 2:
        return [], {"infeasible": True}
    if d == 0:
        return [tuple()], {"layers": [], "max_states": 1}
    layer = [(frozenset(), (0,) * n)]
    info = {"layers": [], "max_states": 1}
    for i in range(n):
        if deadline is not None and time.time() > deadline:
            raise Budget("time_exceeded", "生成在第 %d 层超时" % i)
        nxt = []
        for edges, deg in layer:
            need = d - deg[i]
            if need < 0:
                continue
            cand = [j for j in range(i + 1, n) if deg[j] < d and (i, j) not in edges]
            if need > len(cand):
                continue
            for S in itertools.combinations(cand, need):
                ne = set(edges)
                nd = list(deg)
                for j in S:
                    ne.add((i, j))
                    nd[i] += 1
                    nd[j] += 1
                nd = tuple(nd)
                if not feasible(n, d, nd, i + 1, ne):
                    continue
                nxt.append((frozenset(ne), nd))
        done = i + 1
        buckets = {}
        kept = []
        for edges, deg in nxt:
            adj = [[] for _ in range(n)]
            for (a, b) in edges:
                adj[a].append(b)
                adj[b].append(a)
            for v in range(n):
                adj[v].sort()
            col = [0] * done + [1 + deg[v] for v in range(done, n)]
            key = inv_key(n, adj, col)
            lst = buckets.get(key)
            hit = False
            if lst is not None:
                for (e2, d2, a2, c2) in lst:
                    if iso_col(n, adj, col, a2, c2):
                        hit = True
                        break
            if not hit:
                if lst is None:
                    buckets[key] = [(edges, deg, adj, col)]
                else:
                    lst.append((edges, deg, adj, col))
                kept.append((edges, deg))
        layer = kept
        info["layers"].append({"i": i, "states": len(nxt), "kept": len(kept)})
        info["max_states"] = max(info["max_states"], len(kept))
        if len(layer) > cap:
            raise Budget("class_cap", "第 %d 层保留类数 %d 超过上限 %d" % (i, len(layer), cap))
        if not layer:
            return [], info
    out = []
    for edges, deg in layer:
        if any(x != d for x in deg):
            raise RuntimeError("non_regular_output")
        out.append(tuple(sorted(edges)))
    return out, info


# ---------------- 判定：见证 CSP ----------------
def triangles_through(adj, v):
    nb = adj[v]
    out = []
    for i in range(len(nb)):
        u = nb[i]
        su = set(adj[u])
        for j in range(i + 1, len(nb)):
            w = nb[j]
            if w in su:
                out.append((u, w))
    return out


def decide_csp(n, adj):
    doms = []
    W = []
    for v in range(n):
        lst = []
        wl = []
        for (u, w) in triangles_through(adj, v):
            for cyc in (((v, u), (u, w), (w, v)), ((v, w), (w, u), (u, v))):
                lst.append(cyc)
                wl.append({(min(a, b), max(a, b)): (a, b) for (a, b) in cyc})
        if not lst:
            return False, None, 0, "vertex_%d_in_no_triangle" % v
        doms.append(lst)
        W.append(wl)
    order = sorted(range(n), key=lambda v: len(doms[v]))
    assign = {}
    nodes = [0]

    def conf(v, i, u, j):
        A = W[v][i]
        B = W[u][j]
        small, big = (A, B) if len(A) <= len(B) else (B, A)
        for e, d in small.items():
            bd = big.get(e)
            if bd is not None and bd != d:
                return True
        return False

    def bt(depth, avail):
        if depth == n:
            return True
        v = order[depth]
        for i in avail[v]:
            nodes[0] += 1
            ok = True
            for dd in range(depth):
                u = order[dd]
                if conf(v, i, u, assign[u]):
                    ok = False
                    break
            if not ok:
                continue
            assign[v] = i
            newav = {}
            dead = False
            for dd in range(depth + 1, n):
                u = order[dd]
                vals = [j for j in avail[u] if not conf(v, i, u, j)]
                if not vals:
                    dead = True
                    break
                newav[u] = vals
            if not dead and bt(depth + 1, newav):
                return True
            del assign[v]
        return False

    ok = bt(0, {v: list(range(len(doms[v]))) for v in order})
    if not ok:
        return False, None, nodes[0], "csp_exhausted"
    return True, [doms[v][assign[v]] for v in range(n)], nodes[0], "ok"


def verify_orientation(n, adj, edges, witness):
    if witness is None or any(w is None for w in witness):
        return False
    dirn = {}
    for wit in witness:
        for (a, b) in wit:
            key = (min(a, b), max(a, b))
            if key in dirn and dirn[key] != (a, b):
                return False
            dirn[key] = (a, b)
    for (u, v) in edges:
        if (u, v) not in dirn:
            dirn[(u, v)] = (u, v)
    for v in range(n):
        found = False
        for (u, w) in triangles_through(adj, v):
            if (dirn[(min(v, u), max(v, u))] == (v, u)
                    and dirn[(min(u, w), max(u, w))] == (u, w)
                    and dirn[(min(w, v), max(w, v))] == (w, v)):
                found = True
                break
            if (dirn[(min(v, w), max(v, w))] == (v, w)
                    and dirn[(min(w, u), max(w, u))] == (w, u)
                    and dirn[(min(u, v), max(u, v))] == (u, v)):
                found = True
                break
        if not found:
            return False
    return True


# ---------------- 判定：SAT ----------------
def dpll(clauses, nv):
    def solve(cls, asg):
        while True:
            unit = None
            for c in cls:
                sat = False
                un = []
                for l in c:
                    v = abs(l)
                    s = 1 if l > 0 else -1
                    if v in asg:
                        if asg[v] == s:
                            sat = True
                            break
                    else:
                        un.append(l)
                if sat:
                    continue
                if not un:
                    return None
                if len(un) == 1:
                    unit = un[0]
                    break
            if unit is None:
                break
            asg[abs(unit)] = 1 if unit > 0 else -1
            cls = [[l for l in c if not (abs(l) in asg and asg[abs(l)] == (1 if l > 0 else -1))]
                   for c in cls]
            if any(len(c) == 0 for c in cls):
                return None
        pick = None
        for c in cls:
            for l in c:
                if abs(l) not in asg:
                    pick = abs(l)
                    break
            if pick is not None:
                break
        if pick is None:
            return dict(asg)
        for val in (1, -1):
            a2 = dict(asg)
            a2[pick] = val
            r = solve([[l for l in c if abs(l) not in a2 or a2[abs(l)] != (1 if l > 0 else -1)] for c in cls], a2)
            if r is not None:
                return r
        return None

    r = solve([list(c) for c in clauses], {})
    return r is not None


def decide_sat(n, adj, edges):
    idx = {e: i + 1 for i, e in enumerate(edges)}
    clauses = []
    nxt = len(edges) + 1
    for v in range(n):
        lits = []
        for (u, w) in triangles_through(adj, v):
            for cyc in (((v, u), (u, w), (w, v)), ((v, w), (w, u), (u, v))):
                y = nxt
                nxt += 1
                for (p, q) in cyc:
                    var = idx[(min(p, q), max(p, q))]
                    lit = var if p < q else -var
                    clauses.append([-y, lit])
                lits.append(y)
        if not lits:
            return False
        clauses.append(lits)
    try:
        from pysat.solvers import Glucose3
        with Glucose3(bootstrap_with=clauses) as s:
            return bool(s.solve())
    except Exception:
        return dpll(clauses, nxt)


# ---------------- 判定：2^|E| 暴力 ----------------
def decide_brute(n, adj, edges):
    m = len(edges)
    tris = [triangles_through(adj, v) for v in range(n)]
    for mask in range(1 << m):
        dirn = {}
        for i, (u, v) in enumerate(edges):
            dirn[(u, v)] = (v, u) if ((mask >> i) & 1) else (u, v)
        good = True
        for v in range(n):
            found = False
            for (u, w) in tris[v]:
                if (dirn[(min(v, u), max(v, u))] == (v, u)
                        and dirn[(min(u, w), max(u, w))] == (u, w)
                        and dirn[(min(w, v), max(w, v))] == (w, v)):
                    found = True
                    break
                if (dirn[(min(v, w), max(v, w))] == (v, w)
                        and dirn[(min(w, u), max(w, u))] == (w, u)
                        and dirn[(min(u, v), max(u, v))] == (u, v)):
                    found = True
                    break
            if not found:
                good = False
                break
        if good:
            return True
    return False


# ---------------- 单格 ----------------
def run_cell(n, k, deadline=None, class_cap=CLASS_CAP):
    d = n - 1 - k
    rec = {"n": n, "k": k, "d": d, "status": None}
    try:
        classes, ginfo = gen_regular_classes(n, d, cap=class_cap, deadline=deadline)
    except Budget as b:
        rec["status"] = b.kind
        rec["detail"] = b.detail
        return rec
    rec["d_regular_classes"] = len(classes)
    rec["gen"] = {"max_states": ginfo.get("max_states"), "layers": ginfo.get("layers")}
    conn = 0
    solvable = 0
    unsolvable = 0
    brute_used = 0
    ce = None
    for edges in classes:
        orig = complement_edges(n, edges)
        oadj = nbrs_from_edges(n, orig)
        if len(orig) != n * k // 2:
            raise RuntimeError("edge_count_mismatch")
        if any(len(oadj[v]) != k for v in range(n)):
            raise RuntimeError("not_regular")
        if not is_connected(n, oadj):
            continue
        if find_bridges(n, oadj):
            continue
        conn += 1
        ok, wit, nodes, why = decide_csp(n, oadj)
        ok_sat = decide_sat(n, oadj, orig)
        if ok != ok_sat:
            raise RuntimeError("csp_sat_mismatch %d,%d %s" % (n, k, graph6(n, oadj)))
        if len(orig) <= BRUTE_MAX_M:
            brute_used += 1
            ok_br = decide_brute(n, oadj, orig)
            if ok_br != ok:
                raise RuntimeError("brute_mismatch %d,%d %s" % (n, k, graph6(n, oadj)))
        if ok:
            if not verify_orientation(n, oadj, orig, wit):
                raise RuntimeError("witness_verify_failed %d,%d" % (n, k))
            solvable += 1
        else:
            unsolvable += 1
            if ce is None:
                ce = {"graph6": graph6(n, oadj),
                      "edges": [list(e) for e in orig],
                      "csp_nodes": nodes,
                      "csp_reason": why,
                      "sat": "UNSAT"}
    rec["connected_bridgeless"] = conn
    rec["solvable"] = solvable
    rec["unsolvable"] = unsolvable
    rec["brute_checked"] = brute_used
    if conn == 0:
        rec["status"] = "EMPTY"
    elif unsolvable:
        rec["status"] = "COUNTEREXAMPLE"
        rec["counterexample"] = ce
    else:
        rec["status"] = "ALL_TRUE"
    return rec


# ---------------- 自检：networkx atlas（n<=7 独立来源） ----------------
def atlas_selfcheck(my_results):
    out = {"checked": False, "cells": {}, "agree": True}
    try:
        import networkx as nx
    except Exception as e:
        out["why"] = "networkx unavailable: %r" % (e,)
        return out
    atlas = list(nx.graph_atlas_g())
    out["checked"] = True
    out["atlas_size"] = len(atlas)
    for n in range(4, 8):
        for k in range(n // 2 + 1, n):
            if (n * k) % 2:
                continue
            gs = []
            for g in atlas:
                if g.number_of_nodes() != n:
                    continue
                if any(dg != k for _, dg in g.degree()):
                    continue
                if not nx.is_connected(g):
                    continue
                if len(list(nx.bridges(g))) > 0:
                    continue
                gs.append(g)
            classes = []
            for g in gs:
                for c in classes:
                    if nx.is_isomorphic(g, c[0]):
                        c.append(g)
                        break
                else:
                    classes.append([g])
            n_all_ok = True
            for g in gs:
                adj = [sorted(g.neighbors(v)) for v in range(n)]
                edges = tuple(sorted((min(u, v), max(u, v)) for (u, v) in g.edges()))
                ok, wit, _, _ = decide_csp(n, adj)
                ok_sat = decide_sat(n, adj, edges)
                ok_br = decide_brute(n, adj, edges) if len(edges) <= BRUTE_MAX_M else ok_sat
                if not (ok == ok_sat == ok_br):
                    raise RuntimeError("atlas_three_way_mismatch n=%d k=%d" % (n, k))
                if ok and not verify_orientation(n, adj, edges, wit):
                    raise RuntimeError("atlas_witness_verify_failed n=%d k=%d" % (n, k))
                if not ok:
                    n_all_ok = False
            mine = my_results.get((n, k))
            key = "%d,%d" % (n, k)
            out["cells"][key] = {"atlas_graphs": len(gs), "atlas_classes": len(classes),
                                 "atlas_all_solvable": n_all_ok,
                                 "mine_classes": None if mine is None else mine.get("d_regular_classes"),
                                 "mine_status": None if mine is None else mine.get("status")}
            if mine is None:
                out["agree"] = False
                continue
            if mine.get("d_regular_classes") != len(classes):
                out["agree"] = False
            if mine.get("connected_bridgeless") != len(gs):
                out["agree"] = False
            want = "ALL_TRUE" if n_all_ok else "COUNTEREXAMPLE"
            if mine.get("status") != want:
                out["agree"] = False
    return out


# ---------------- 主流程 ----------------
def main():
    cells = []
    for n in range(4, N_MAX_MAIN + 1):
        for k in range(n // 2 + 1, n):
            if (n * k) % 2 == 0:
                cells.append((n, k))
    for c in EXTRA_CELLS:
        if c not in cells:
            cells.append(c)
    results = {}
    order = []
    ce_list = []
    bad = []
    gdl = T_START + GLOBAL_TIME_CAP
    for (n, k) in cells:
        t0 = time.time()
        try:
            rec = run_cell(n, k, deadline=min(t0 + CELL_TIME_CAP, gdl))
        except Exception as e:
            rec = {"n": n, "k": k, "d": n - 1 - k, "status": "exception",
                   "detail": "%r" % (e,), "trace": traceback.format_exc()[-800:]}
        rec["elapsed"] = round(time.time() - t0, 3)
        results[(n, k)] = rec
        order.append([n, k])
        if rec.get("status") == "COUNTEREXAMPLE":
            ce_list.append({"n": n, "k": k, "counterexample": rec.get("counterexample")})
        if rec.get("status") not in ("ALL_TRUE", "EMPTY", "COUNTEREXAMPLE"):
            bad.append([n, k])
        print("PROGRESS: " + json.dumps({
            "n": n, "k": k, "d": n - 1 - k, "status": rec.get("status"),
            "d_regular_classes": rec.get("d_regular_classes"),
            "connected_bridgeless": rec.get("connected_bridgeless"),
            "solvable": rec.get("solvable"), "unsolvable": rec.get("unsolvable"),
            "brute_checked": rec.get("brute_checked"),
            "detail": rec.get("detail"), "elapsed": rec["elapsed"]}, ensure_ascii=False), flush=True)

    selfcheck = {"checked": False}
    try:
        selfcheck = atlas_selfcheck(results)
    except Exception as e:
        selfcheck = {"checked": False, "why": "%r" % (e,), "trace": traceback.format_exc()[-500:]}

    probe = {"cell": list(PROBE_CELL)}
    try:
        pn, pk = PROBE_CELL
        t0 = time.time()
        prec = run_cell(pn, pk, deadline=t0 + PROBE_TIME_CAP, class_cap=PROBE_CLASS_CAP)
        prec["elapsed"] = round(time.time() - t0, 3)
        probe.update(prec)
    except Exception as e:
        probe["status"] = "exception"
        probe["detail"] = "%r" % (e,)
    print("PROGRESS: " + json.dumps({"probe": probe}, ensure_ascii=False), flush=True)

    boundary = {}
    for n in range(6, 15):
        k = n // 2 + 1
        if (n * k) % 2:
            boundary["%d,%d" % (n, k)] = {"status": "EMPTY_PARITY", "why": "nk 奇 ⇒ 不存在 k-正则图"}
        elif (n, k) in results:
            r = results[(n, k)]
            boundary["%d,%d" % (n, k)] = {"status": r.get("status"),
                                          "d": n - 1 - k,
                                          "d_regular_classes": r.get("d_regular_classes"),
                                          "connected_bridgeless": r.get("connected_bridgeless")}
        else:
            boundary["%d,%d" % (n, k)] = {"status": "UNRESOLVED", "why": "见 unresolved_probe"}

    if ce_list:
        overall = "refutes"
    elif bad:
        overall = "inconclusive"
    elif selfcheck.get("checked") and not selfcheck.get("agree"):
        overall = "inconclusive"
    else:
        overall = "supports"

    resolved = [c for c in order if results[tuple(c)].get("status") in ("ALL_TRUE", "EMPTY", "COUNTEREXAMPLE")]
    summary = {
        "claim_scope_cells": order,
        "n_cases_planned": len(order),
        "n_cases_resolved": len(resolved),
        "unresolved_in_scope": bad,
        "per_cell": {"%d,%d" % (n, k): {kk: vv for kk, vv in results[(n, k)].items()
                                        if kk in ("status", "d", "d_regular_classes",
                                                  "connected_bridgeless", "solvable", "unsolvable",
                                                  "brute_checked", "detail", "gen")}
                     for (n, k) in order},
        "boundary_layer": boundary,
        "unresolved_probe": probe,
        "selfcheck": selfcheck,
        "counterexamples": ce_list,
    }
    try:
        os.makedirs("out/exp-tables", exist_ok=True)
        with open("out/exp-tables/table-T-n4-14.json", "w", encoding="utf-8") as f:
            json.dump(summary, f, ensure_ascii=False, indent=1)
        summary["table_file"] = "out/exp-tables/table-T-n4-14.json"
    except Exception as e:
        summary["table_file_error"] = "%r" % (e,)

    print("TABLE: " + json.dumps(summary, ensure_ascii=False), flush=True)
    print("REPRO_RESULT: " + json.dumps({
        "result": overall,
        "bound": {"n_range": [4, N_MAX_MAIN],
                  "extra_cells": [list(c) for c in EXTRA_CELLS],
                  "n_cases": len(resolved),
                  "n_cases_planned": len(order),
                  "cells": order,
                  "unresolved_in_scope": bad,
                  "probe_only": list(PROBE_CELL),
                  "brute_max_m": BRUTE_MAX_M},
        "strategy": "complement d-regular class enumeration (layerwise construction, invariant bucketing by 1-WL colors + degree seq + triangle count + codeg multiset, exact colored-isomorphism dedup) ; per-graph 3-way complete decision (witness CSP / pysat Glucose3 (dpll fallback) / 2^|E| brute for |E|<=16) ; witness rebuilt into concrete edge orientation and re-verified per vertex ; atlas independent check for n<=7",
        "scaling": {("%d,%d" % (n, k)): results[(n, k)]["elapsed"] for (n, k) in order},
        "graph_totals": {("%d,%d" % (n, k)): {"classes": results[(n, k)].get("d_regular_classes"),
                                               "connected_bridgeless": results[(n, k)].get("connected_bridgeless")}
                         for (n, k) in order},
        "total_graphs_checked": sum((results[(n, k)].get("connected_bridgeless") or 0) for (n, k) in order),
        "boundary_layer": boundary,
        "selfcheck_agree": selfcheck.get("agree"),
        "selfcheck_checked": selfcheck.get("checked"),
        "unresolved_probe": probe,
        "counterexamples": ce_list,
        "table_file": summary.get("table_file"),
    }, ensure_ascii=False), flush=True)
    if bad or ce_list or overall == "inconclusive":
        return 3
    return 0


if __name__ == "__main__":
    try:
        rc = main()
    except Exception:
        print("FATAL: " + json.dumps({"trace": traceback.format_exc()[-3000:]}, ensure_ascii=False), flush=True)
        rc = 2
    sys.exit(rc)
