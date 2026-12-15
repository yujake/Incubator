#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""T(n,k) 精确真值表 v2：n<=14、k>n/2、nk 偶、d=n-1-k<=4（30 格）逐格三态。

claim 作用域：4<=n<=14、nk 偶、floor(n/2)+1<=k<=n-1、d=n-1-k<=4。
  n=14 时 nk 恒为偶 => k=8..13 全部可行，其中 d=13-k=5 的 (14,8) 不在 claim 内
  （只做 space 探针，如实报读数），其余 (14,9)(14,10)(14,11)(14,12)(14,13) 与
  n<=13 的全部可行格共 30 格都在 claim 内。

方法：
  生成：n 顶点 d-正则简单图全部同构类（逐层构造 + 度数可行性剪枝 + 1-WL 稳定着色与
        三角形数作不变量分桶 + 桶内精确着色同构判定去重）。
  判定：取补图得原图（k=n-1-d 正则），过滤连通 / 无桥；每张图两路完备判定
        （见证 CSP 精确回溯 + pysat Glucose3；|E|<=16 时再加 2^|E| 暴力第三路），
        三路结论必须一致；可解图把见证合成实定向并逐顶点独立复核。
  自检：n<=7 用 networkx.graph_atlas_g() 作独立枚举/判定口径比对。
"""
import itertools
import json
import os
import sys
import time
import traceback

sys.setrecursionlimit(1 << 20)
T0 = time.time()
GLOBAL_CAP = 3300.0
CELL_CAP = 1600.0
PROBE_CAP = 240.0
PROBE_CLASS_CAP = 120000
BRUTE_MAX_M = 16


def adj_from_edges(n, edges):
    a = [0] * n
    for u, v in edges:
        a[u] |= 1 << v
        a[v] |= 1 << u
    return a


def complement_edges(n, edges):
    es = set((u, v) if u < v else (v, u) for (u, v) in edges)
    return tuple((u, v) for u in range(n) for v in range(u + 1, n) if (u, v) not in es)


def is_connected(n, a):
    seen = 1
    st = [0]
    while st:
        v = st.pop()
        m = a[v] & ~seen
        while m:
            b = m & -m
            u = b.bit_length() - 1
            seen |= b
            st.append(u)
            m ^= b
    return seen == (1 << n) - 1


def find_bridges(n, a):
    disc = [-1] * n
    low = [0] * n
    t = [0]
    out = []

    def dfs(v, pe):
        disc[v] = low[v] = t[0]
        t[0] += 1
        m = a[v]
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
                    out.append((min(u, v), max(u, v)))
            else:
                low[v] = min(low[v], disc[u])

    for s in range(n):
        if disc[s] == -1:
            dfs(s, -1)
    return out


def graph6(n, a):
    bs = []
    for j in range(1, n):
        for i in range(j):
            bs.append(1 if (a[i] >> j) & 1 else 0)
    while len(bs) % 6:
        bs.append(0)
    ch = []
    for i in range(0, len(bs), 6):
        val = 0
        for b in bs[i:i + 6]:
            val = (val << 1) | b
        ch.append(chr(val + 63))
    return chr(n + 63) + "".join(ch)


# ---------- 不变量分桶 + 精确着色同构 ----------
def invkey(n, a, col):
    nbrs = [[u for u in range(n) if (a[v] >> u) & 1] for v in range(n)]
    lab = list(col)
    while True:
        sig = [(lab[v], tuple(sorted(lab[u] for u in nbrs[v]))) for v in range(n)]
        vals = sorted(set(sig))
        mm = {s: i for i, s in enumerate(vals)}
        nxt = [mm[s] for s in sig]
        if nxt == lab:
            break
        lab = nxt
    tri = []
    for v in range(n):
        nb = nbrs[v]
        c = 0
        for i2 in range(len(nb)):
            ai = a[nb[i2]]
            for j2 in range(i2 + 1, len(nb)):
                if (ai >> nb[j2]) & 1:
                    c += 1
        tri.append(c)
    return tuple(sorted((lab[v], tri[v]) for v in range(n)))


def iso(n, a1, c1, a2, c2):
    if a1 == a2 and list(c1) == list(c2):
        return True
    s1 = [(c1[v], bin(a1[v]).count("1"), tuple(sorted(c1[u] for u in range(n) if (a1[v] >> u) & 1))) for v in range(n)]
    s2 = [(c2[v], bin(a2[v]).count("1"), tuple(sorted(c2[u] for u in range(n) if (a2[v] >> u) & 1))) for v in range(n)]
    if sorted(s1) != sorted(s2):
        return False
    order = sorted(range(n), key=lambda v: (s1[v], v))
    mp = {}
    used = 0

    def bt(i):
        nonlocal used
        if i == n:
            return True
        v = order[i]
        for u in range(n):
            if (used >> u) & 1 or s2[u] != s1[v]:
                continue
            ok = True
            for w, uw in mp.items():
                if ((a1[v] >> w) & 1) != ((a2[u] >> uw) & 1):
                    ok = False
                    break
            if not ok:
                continue
            mp[v] = u
            used |= 1 << u
            if bt(i + 1):
                return True
            del mp[v]
            used &= ~(1 << u)
        return False

    return bt(0)


# ---------- 生成 d-正则图同构类 ----------
def feasible(n, d, deg, start, emask):
    tot = 0
    for j in range(start, n):
        r = d - deg[j]
        if r < 0:
            return False
        tot += r
    if tot % 2:
        return False
    for j in range(start, n):
        r = d - deg[j]
        if r == 0:
            continue
        avail = 0
        for k2 in range(start, n):
            if k2 != j and deg[k2] < d and not ((emask[j] >> k2) & 1):
                avail += 1
        if r > avail:
            return False
    slots = 0
    for x in range(start, n):
        if deg[x] >= d:
            continue
        for y in range(x + 1, n):
            if deg[y] < d and not ((emask[x] >> y) & 1):
                slots += 2
    return tot <= slots


def gen_classes(n, d, deadline, class_cap=10 ** 9):
    stats = []
    if d == 0:
        return [tuple()], {"layers": [], "max_kept": 1}, "ok"
    level = [((0,) * n, (0,) * n)]
    for i in range(n):
        if time.time() > deadline:
            return None, {"layers": stats}, "timeout"
        nxt = []
        for emask, deg in level:
            need = d - deg[i]
            if need < 0:
                continue
            cand = [j for j in range(i + 1, n) if deg[j] < d and not ((emask[i] >> j) & 1)]
            if need > len(cand):
                continue
            for S in itertools.combinations(cand, need):
                nd = list(deg)
                nm = list(emask)
                for j in S:
                    nd[j] += 1
                    nm[i] |= 1 << j
                    nm[j] |= 1 << i
                nd[i] = d
                nd = tuple(nd)
                nm = tuple(nm)
                if not feasible(n, d, nd, i + 1, nm):
                    continue
                nxt.append((nm, nd))
        buckets = {}
        kept = []
        for emask, deg in nxt:
            col = tuple([0] * (i + 1) + [1 + deg[v] for v in range(i + 1, n)])
            key = invkey(n, emask, col)
            b = buckets.get(key)
            if b is None:
                buckets[key] = [(emask, col)]
                kept.append((emask, deg))
                continue
            hit = False
            for e2, c2 in b:
                if iso(n, emask, col, e2, c2):
                    hit = True
                    break
            if not hit:
                b.append((emask, col))
                kept.append((emask, deg))
        level = kept
        stats.append({"i": i, "states": len(nxt), "kept": len(level),
                      "max_bucket": max((len(x) for x in buckets.values()), default=0)})
        if len(level) > class_cap:
            return None, {"layers": stats}, "class_cap"
    out = []
    for emask, deg in level:
        if any(x != d for x in deg):
            raise RuntimeError("non_regular_output")
        es = []
        for u in range(n):
            for v in range(u + 1, n):
                if (emask[u] >> v) & 1:
                    es.append((u, v))
        out.append(tuple(es))
    return out, {"layers": stats, "max_kept": max((s["kept"] for s in stats), default=0)}, "ok"


# ---------- 判定 (A) 见证 CSP ----------
def mk(wit):
    dd = {}
    for (x, y) in wit:
        kk = (x, y) if x < y else (y, x)
        dd[kk] = (x, y)
    return dd


def csp_decide(n, a):
    doms = [[] for _ in range(n)]
    for v in range(n):
        nb = [u for u in range(n) if (a[v] >> u) & 1]
        for i2 in range(len(nb)):
            u = nb[i2]
            for j2 in range(i2 + 1, len(nb)):
                w = nb[j2]
                if (a[u] >> w) & 1:
                    doms[v].append(((v, u), (u, w), (w, v)))
                    doms[v].append(((v, w), (w, u), (u, v)))
    for v in range(n):
        if not doms[v]:
            return False, None, 0, "no_triangle_at_%d" % v
    D = [[mk(x) for x in doms[v]] for v in range(n)]
    order = sorted(range(n), key=lambda v: (len(D[v]), v))
    nodes = [0]
    assign = {}

    def conflict(d1, d2):
        for kk, dr in d1.items():
            if kk in d2 and d2[kk] != dr:
                return True
        return False

    def bt(idx, avail):
        if idx == n:
            return True
        v = order[idx]
        for wi in avail[v]:
            nodes[0] += 1
            dv = D[v][wi]
            ok = True
            for j in range(idx):
                u = order[j]
                if conflict(dv, D[u][assign[u]]):
                    ok = False
                    break
            if not ok:
                continue
            assign[v] = wi
            newav = {}
            dead = False
            for j in range(idx + 1, n):
                u = order[j]
                vals = [wj for wj in avail[u] if not conflict(dv, D[u][wj])]
                if not vals:
                    dead = True
                    break
                newav[u] = vals
            if not dead and bt(idx + 1, newav):
                return True
            del assign[v]
        return False

    ok = bt(0, {v: list(range(len(D[v]))) for v in order})
    wit = [D[v][assign[v]] for v in range(n)] if ok else None
    return ok, wit, nodes[0], ""


def verify_orientation(n, a, edges, wit):
    if wit is None or any(w is None for w in wit):
        return False
    dirn = {}
    for dv in wit:
        for kk, dr in dv.items():
            if kk in dirn and dirn[kk] != dr:
                return False
            dirn[kk] = dr
    for (u, v) in edges:
        kk = (u, v) if u < v else (v, u)
        if kk not in dirn:
            dirn[kk] = (u, v) if u < v else (v, u)
    for v in range(n):
        found = False
        nb = [u for u in range(n) if (a[v] >> u) & 1]
        for i2 in range(len(nb)):
            u = nb[i2]
            for j2 in range(i2 + 1, len(nb)):
                w = nb[j2]
                if not ((a[u] >> w) & 1):
                    continue
                if (dirn[(min(v, u), max(v, u))] == (v, u)
                        and dirn[(min(u, w), max(u, w))] == (u, w)
                        and dirn[(min(w, v), max(w, v))] == (w, v)):
                    found = True
                    break
            if found:
                break
        if not found:
            return False
    return True


# ---------- 判定 (B) SAT ----------
def dpll(clauses, nv):
    def up(cl, asg):
        while True:
            changed = False
            for c in cl:
                un = []
                sat = False
                for lit in c:
                    vv = abs(lit)
                    s = asg.get(vv)
                    if s is None:
                        un.append(lit)
                    elif (s and lit > 0) or ((not s) and lit < 0):
                        sat = True
                        break
                if sat:
                    continue
                if not un:
                    return False, asg
                if len(un) == 1:
                    lit = un[0]
                    vv = abs(lit)
                    val = lit > 0
                    if vv in asg:
                        if asg[vv] != val:
                            return False, asg
                    else:
                        asg[vv] = val
                        changed = True
            if not changed:
                return True, asg

    def rec(cl, asg):
        ok, asg2 = up(cl, dict(asg))
        if not ok:
            return None
        for c in cl:
            done = False
            for lit in c:
                vv = abs(lit)
                if vv in asg2 and ((asg2[vv] and lit > 0) or ((not asg2[vv]) and lit < 0)):
                    done = True
                    break
            if not done:
                brk = c
                break
        else:
            return asg2
        vv = abs(brk[0])
        for val in (True, False):
            a3 = dict(asg2)
            a3[vv] = val
            r = rec(cl, a3)
            if r is not None:
                return r
        return None

    return rec(clauses, {}) is not None


def sat_decide(n, a, edges):
    idx = {}
    for i2, (u, v) in enumerate(edges):
        idx[(u, v)] = i2 + 1

    def lit(u, v):
        if (u, v) in idx:
            return idx[(u, v)]
        return -idx[(v, u)]

    clauses = []
    nv = len(edges)
    for v in range(n):
        opts = []
        nb = [u for u in range(n) if (a[v] >> u) & 1]
        for i2 in range(len(nb)):
            u = nb[i2]
            for j2 in range(i2 + 1, len(nb)):
                w = nb[j2]
                if (a[u] >> w) & 1:
                    for (x, y, z) in ((v, u, w), (v, w, u)):
                        nv += 1
                        o = nv
                        clauses.append([-o, lit(x, y)])
                        clauses.append([-o, lit(y, z)])
                        clauses.append([-o, lit(z, x)])
                        opts.append(o)
        if not opts:
            return False
        clauses.append(opts)
    try:
        from pysat.solvers import Glucose3
        s = Glucose3(bootstrap_with=clauses)
        r = s.solve()
        s.delete()
        return bool(r)
    except Exception:
        return dpll(clauses, nv)


# ---------- 判定 (C) 暴力 ----------
def brute_decide(n, a, edges):
    m = len(edges)
    if m > BRUTE_MAX_M:
        return None
    for mask in range(1 << m):
        dirn = {}
        for i2, (u, v) in enumerate(edges):
            dirn[(u, v)] = (u, v) if (mask >> i2) & 1 else (v, u)
        good = True
        for v in range(n):
            ok = False
            nb = [u for u in range(n) if (a[v] >> u) & 1]
            for i2 in range(len(nb)):
                u = nb[i2]
                for j2 in range(i2 + 1, len(nb)):
                    w = nb[j2]
                    if not ((a[u] >> w) & 1):
                        continue
                    if dirn[(v, u)] == (v, u) and dirn[(u, w)] == (u, w) and dirn[(w, v)] == (w, v):
                        ok = True
                        break
                    if dirn[(v, w)] == (v, w) and dirn[(w, u)] == (w, u) and dirn[(u, v)] == (u, v):
                        ok = True
                        break
                if ok:
                    break
            if not ok:
                good = False
                break
        if good:
            return True
    return False


# ---------- 单格 ----------
def run_cell(n, k, deadline):
    d = n - 1 - k
    rec = {"n": n, "k": k, "d": d, "m_edges": n * k // 2}
    cls, stats, st = gen_classes(n, d, deadline)
    rec["gen"] = {"status": st, "max_kept": stats.get("max_kept")}
    rec["gen_layers_tail"] = stats.get("layers", [])[-3:]
    if cls is None:
        rec["status"] = "UNRESOLVED"
        rec["detail"] = "generate_" + st
        return rec
    rec["d_regular_classes"] = len(cls)
    conn = solv = uns = brute = mism = 0
    ce = None
    for e in cls:
        if time.time() > deadline:
            rec["status"] = "UNRESOLVED"
            rec["detail"] = "decide_timeout"
            rec["connected_bridgeless"] = conn
            return rec
        ka = adj_from_edges(n, complement_edges(n, e))
        if not is_connected(n, ka):
            continue
        if find_bridges(n, ka):
            continue
        conn += 1
        ke = complement_edges(n, e)
        ok, wit, nodes, why = csp_decide(n, ka)
        ok_sat = sat_decide(n, ka, ke)
        ok_br = brute_decide(n, ka, ke)
        if ok_br is None:
            ok_br = ok_sat
        else:
            brute += 1
        if not (ok == ok_sat == ok_br):
            mism += 1
            raise RuntimeError("three_way_mismatch n=%d k=%d ok=%s sat=%s brute=%s" % (n, k, ok, ok_sat, ok_br))
        if ok:
            if not verify_orientation(n, ka, ke, wit):
                raise RuntimeError("witness_verify_failed n=%d k=%d" % (n, k))
            solv += 1
        else:
            uns += 1
            if ce is None:
                ce = {"graph6": graph6(n, ka), "edges": [list(x) for x in ke],
                      "csp_nodes": nodes, "csp_reason": why, "sat": "UNSAT",
                      "brute": (None if ok_br is None else "UNSAT")}
    rec["connected_bridgeless"] = conn
    rec["solvable"] = solv
    rec["unsolvable"] = uns
    rec["brute_checked"] = brute
    rec["three_way_mismatch"] = mism
    if conn == 0:
        rec["status"] = "EMPTY"
    elif uns:
        rec["status"] = "COUNTEREXAMPLE"
        rec["counterexample"] = ce
    else:
        rec["status"] = "ALL_TRUE"
    return rec


# ---------- 自检：networkx atlas ----------
def atlas_selfcheck(results):
    out = {"checked": False, "cells": {}, "agree": True}
    try:
        import networkx as nx
    except Exception as e:
        out["why"] = "networkx unavailable: %r" % (e,)
        return out
    try:
        atlas = list(nx.graph_atlas_g())
        out["checked"] = True
        out["atlas_size"] = len(atlas)
        for nn in range(4, 8):
            for kk in range(nn // 2 + 1, nn):
                if (nn * kk) % 2:
                    continue
                gs = []
                for g in atlas:
                    if g.number_of_nodes() != nn:
                        continue
                    if any(dg != kk for _, dg in g.degree()):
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
                allok = True
                for g in gs:
                    ed = tuple(sorted((min(u, v), max(u, v)) for (u, v) in g.edges()))
                    aa = adj_from_edges(nn, ed)
                    ok, wit, _n, _w = csp_decide(nn, aa)
                    ok_sat = sat_decide(nn, aa, ed)
                    if ok != ok_sat:
                        raise RuntimeError("atlas_mismatch %d,%d" % (nn, kk))
                    if ok and not verify_orientation(nn, aa, ed, wit):
                        raise RuntimeError("atlas_witness_failed %d,%d" % (nn, kk))
                    if not ok:
                        allok = False
                mine = results.get((nn, kk))
                key = "%d,%d" % (nn, kk)
                out["cells"][key] = {"atlas_classes": len(classes), "atlas_graphs": len(gs),
                                     "mine_classes": None if mine is None else mine.get("d_regular_classes"),
                                     "mine_conn": None if mine is None else mine.get("connected_bridgeless"),
                                     "mine_status": None if mine is None else mine.get("status")}
                if mine is None:
                    out["agree"] = False
                    continue
                if mine.get("d_regular_classes") != len(classes):
                    out["agree"] = False
                if mine.get("connected_bridgeless") != len(gs):
                    out["agree"] = False
                if mine.get("status") != ("ALL_TRUE" if allok else "COUNTEREXAMPLE"):
                    out["agree"] = False
    except Exception as e:
        out["error"] = "%r" % (e,)
        out["trace"] = traceback.format_exc()[-500:]
        out["agree"] = False
    return out


def cells_in_scope():
    out = []
    for n in range(4, 15):
        for k in range(n // 2 + 1, n):
            if (n * k) % 2:
                continue
            d = n - 1 - k
            if d > 4:
                continue
            out.append((n, k))
    return out


def main():
    cells = cells_in_scope()
    cells.sort(key=lambda nk: (nk[0] - 1 - nk[1], nk[0], nk[1]))
    results = {}
    order = []
    ce_list = []
    bad = []
    gdl = T0 + GLOBAL_CAP
    for (n, k) in cells:
        t1 = time.time()
        dl = min(t1 + CELL_CAP, gdl)
        try:
            rec = run_cell(n, k, dl)
        except Exception as e:
            rec = {"n": n, "k": k, "d": n - 1 - k, "status": "exception",
                   "detail": "%r" % (e,), "trace": traceback.format_exc()[-600:]}
        rec["elapsed"] = round(time.time() - t1, 3)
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
            "brute_checked": rec.get("brute_checked"), "detail": rec.get("detail"),
            "elapsed": rec["elapsed"]}, ensure_ascii=False), flush=True)

    selfcheck = {"checked": False}
    try:
        selfcheck = atlas_selfcheck(results)
    except Exception as e:
        selfcheck = {"checked": False, "why": "%r" % (e,),
                     "trace": traceback.format_exc()[-500:]}

    probe = {"cell": [14, 8], "why": "d=5（14 顶点 5-正则）不在 claim 内，只探可穷尽性"}
    try:
        tp = time.time()
        pcls, pstats, pst = gen_classes(14, 5, min(tp + PROBE_CAP, gdl), class_cap=PROBE_CLASS_CAP)
        probe.update({"gen_status": pst, "max_kept": pstats.get("max_kept"),
                      "layers_tail": pstats.get("layers", [])[-3:],
                      "classes_done": None if pcls is None else len(pcls),
                      "elapsed": round(time.time() - tp, 3)})
    except Exception as e:
        probe["error"] = "%r" % (e,)
    print("PROGRESS: " + json.dumps({"probe_14_8": probe}, ensure_ascii=False), flush=True)

    boundary = {}
    for nn in range(6, 15):
        kk = nn // 2 + 1
        col = "%d,%d" % (nn, kk)
        if (nn * kk) % 2:
            boundary[col] = {"status": "EMPTY_PARITY",
                             "why": "nk 奇 ⇒ 不存在 k-正则简单图（度数和为奇）", "d": nn - 1 - kk}
        elif (nn, kk) in results:
            r = results[(nn, kk)]
            boundary[col] = {"status": r.get("status"), "d": nn - 1 - kk,
                             "d_regular_classes": r.get("d_regular_classes"),
                             "connected_bridgeless": r.get("connected_bridgeless"),
                             "solvable": r.get("solvable"), "unsolvable": r.get("unsolvable")}
        else:
            boundary[col] = {"status": "UNRESOLVED_SPACE", "d": nn - 1 - kk,
                             "why": "d=5（14 顶点 5-正则）超出本次枚举预算，只做探针"}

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
                                                  "brute_checked", "three_way_mismatch",
                                                  "detail", "gen", "elapsed")}
                     for (n, k) in order},
        "boundary_layer_k_floor_half_plus_1": boundary,
        "probe_14_8": probe,
        "selfcheck_atlas": selfcheck,
        "counterexamples": ce_list,
    }
    try:
        os.makedirs("out/exp-tables", exist_ok=True)
        with open("out/exp-tables/table-T-n4-14-v2.json", "w", encoding="utf-8") as f:
            json.dump(summary, f, ensure_ascii=False, indent=1)
        summary["table_file"] = "out/exp-tables/table-T-n4-14-v2.json"
    except Exception as e:
        summary["table_file_error"] = "%r" % (e,)

    print("TABLE: " + json.dumps(summary, ensure_ascii=False), flush=True)
    print("REPRO_RESULT: " + json.dumps({
        "result": overall,
        "bound": {"n_range": [4, 14], "rule": "floor(n/2)+1<=k<=n-1, nk even, d=n-1-k<=4",
                  "n_cases": len(resolved), "n_cases_planned": len(order),
                  "cells": order, "unresolved_in_scope": bad,
                  "excluded_by_d_gt_4": [[14, 8]],
                  "brute_max_m": BRUTE_MAX_M},
        "strategy": "complement d-regular isomorphism-class enumeration (layerwise construction + degree feasibility pruning + 1-WL stable colouring and triangle-count invariant bucketing + exact coloured-isomorphism dedup); per-graph two-way complete decision (witness CSP exact backtracking / pysat Glucose3 with DPLL fallback), plus 2^|E| brute force when |E|<=16; witness merged into a concrete orientation and re-verified vertex by vertex; independent networkx atlas cross-check for n<=7",
        "scaling": {"%d,%d" % (n, k): results[(n, k)]["elapsed"] for (n, k) in order},
        "graph_totals": {"%d,%d" % (n, k): {"classes": results[(n, k)].get("d_regular_classes"),
                                             "connected_bridgeless": results[(n, k)].get("connected_bridgeless")}
                         for (n, k) in order},
        "total_graphs_checked": sum((results[(n, k)].get("connected_bridgeless") or 0) for (n, k) in order),
        "boundary_layer": boundary,
        "probe_14_8": probe,
        "selfcheck_agree": selfcheck.get("agree"),
        "selfcheck_checked": selfcheck.get("checked"),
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
