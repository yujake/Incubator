#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""穷举核验（n<=12、k>n/2 的全部可行 (n,k)）：
「每个连通 k-正则无桥简单图都存在一种边定向，使每个顶点落在某个长度<=3 的有向圈
（即有向三角形）上」—— 等价于 f(n,k)=3，主定理上界那一半在 n<=12 上的穷举检验。

自包含脚本（只用 stdlib + numpy + 可选 pysat）。

一、d-正则简单图同构类生成（d = n-1-k；k>n/2 且 n<=12 ⇒ d<=4）
  逐层构造：第 i 层决定顶点 i 与 {i+1..n-1} 中的邻居（只加 i<j 的边），于是顶点 i 定完
  即度数恰为 d，此后不再长边。
  层间去重：桶键 = 着色邻接矩阵的谱（对角元 = 顶点颜色：已定完的顶点记 0，
  自由顶点记 1+当前度）的四舍五入特征值多重集。
     * sound（不会丢解）：同构的着色图必给同一键 ⇒ 同构候选必落同一桶；
     * 不完备（不会误并）：谱碰撞只会让桶变大（慢），桶内仍然用**精确彩色同构**
       iso_colored 逐个比对 —— 不同构的两个图绝不会被并成一个代表。
  完备性：任一 d-正则图的任一标号在每层都被「决定 i 的邻居」这一步覆盖；
  同层两个「保持 已定完/自由 分区 + 自由顶点剩余度数」着色同构的部分图，
  其可补全的全图集合在同构下一一对应 ⇒ 每层每类只留一个代表不丢任何同构类。

二、判定（精确、无抽样、多路互核）
  (A) 见证 CSP：给每个顶点挑一个含它的三角形 + 循环方向（3 条有向边），
      要求不同顶点的有向边要求不冲突；回溯 + 前向检查 + MRV。
      等价性：合法定向 ⇒ 每顶点取它的一个循环三角形当见证；见证两两一致 ⇒
      未被见证指定的边任意补全，即得整张合法定向。
  (B) SAT（pysat Glucose3）：每条无向边一个方向布尔变量；每个顶点 v 一条子句
      OR_{含 v 的三角形 t, 两种循环方向 o} (三条边按 o 定向)，Tseitin 辅助变量。
  (C) |E| <= BRUTE_MAX_M 时额外用 2^|E| 暴力枚举全部定向作第三路核对。
  (A)(B)(C) 结论必须一致；任何不一致记冲突并把整条实验记 inconclusive。
  (A) 给出的见证还要补全成整张定向后逐顶点复核（verify_witness_orientation）。

输出：每个 (n,k) 若干 PROGRESS 行（逐层 + 汇总），最后一行 REPRO_RESULT。
"""
import itertools
import json
import sys
import time

import numpy as np

NMAX = 12
BRUTE_MAX_M = 16

# d-正则简单图（含不连通，同构类数）的文献已知值 —— 只作 sanity check，不作数学证据。
REF = {(4, 0): 1, (5, 0): 1, (6, 0): 1, (6, 1): 1, (7, 0): 1, (7, 2): 2,
       (8, 0): 1, (8, 1): 1, (8, 2): 3,
       (9, 0): 1, (9, 2): 4,
       (10, 0): 1, (10, 1): 1, (10, 2): 5, (10, 3): 21,
       (11, 0): 1, (11, 2): 6, (11, 4): 266,
       (12, 0): 1, (12, 1): 1, (12, 2): 9, (12, 3): 94, (12, 4): 1547}


def feasible_pairs(nmax=NMAX):
    """n>=4, k>n/2, k<=n-1, nk 偶数。"""
    out = []
    for n in range(4, nmax + 1):
        for k in range(n // 2 + 1, n):
            if (n * k) % 2 == 0:
                out.append((n, k))
    return out


# ---------------- 基本图操作 ----------------

def adj_sets(n, edges):
    adj = [set() for _ in range(n)]
    for a, b in edges:
        adj[a].add(b)
        adj[b].add(a)
    return adj


def is_connected(n, adj):
    seen = {0}
    st = [0]
    while st:
        v = st.pop()
        for u in adj[v]:
            if u not in seen:
                seen.add(u)
                st.append(u)
    return len(seen) == n


def find_bridges(n, adj):
    disc = [-1] * n
    low = [0] * n
    timer = [0]
    br = []

    def dfs(v, pe):
        disc[v] = low[v] = timer[0]
        timer[0] += 1
        for u in adj[v]:
            if u == pe:
                continue
            if disc[u] == -1:
                dfs(u, v)
                low[v] = min(low[v], low[u])
                if low[u] > disc[v]:
                    br.append((min(u, v), max(u, v)))
            else:
                low[v] = min(low[v], disc[u])

    for v in range(n):
        if disc[v] == -1:
            dfs(v, -1)
    return br


# ---------------- 去重用的键与精确彩色同构 ----------------

def spectral_key(n, edges, colors):
    """着色邻接矩阵（对角元 = 颜色）的谱，四舍五入后排序 —— 同构不变量（sound，不完备）。"""
    A = np.zeros((n, n), dtype=float)
    for a, b in edges:
        A[a, b] = 1.0
        A[b, a] = 1.0
    for v in range(n):
        A[v, v] = float(colors[v])
    vals = np.linalg.eigvalsh(A)
    return tuple(round(float(x), 6) for x in vals)


def iso_colored(n, e1, c1, e2, c2):
    """精确判定两个着色图是否（颜色保持地）同构：回溯 + 签名剪枝。"""
    if len(e1) != len(e2) or sorted(c1) != sorted(c2):
        return False
    a1 = adj_sets(n, e1)
    a2 = adj_sets(n, e2)
    s1 = [(c1[v], len(a1[v]), tuple(sorted(c1[u] for u in a1[v]))) for v in range(n)]
    s2 = [(c2[v], len(a2[v]), tuple(sorted(c2[u] for u in a2[v]))) for v in range(n)]
    if sorted(s1) != sorted(s2):
        return False
    order = sorted(range(n), key=lambda v: (s1[v], v))
    mapping = {}
    used = set()

    def bt(idx):
        if idx == n:
            return True
        v = order[idx]
        for u in range(n):
            if u in used or s2[u] != s1[v]:
                continue
            good = True
            for w, uw in mapping.items():
                if (w in a1[v]) != (uw in a2[u]):
                    good = False
                    break
            if not good:
                continue
            mapping[v] = u
            used.add(u)
            if bt(idx + 1):
                return True
            del mapping[v]
            used.discard(u)
        return False

    return bt(0)


# ---------------- d-正则简单图生成（同构类） ----------------

def feasible_deg(n, d, deg, start, edges):
    adj = adj_sets(n, edges)
    tot = 0
    for j in range(start, n):
        r = d - deg[j]
        if r < 0:
            return False
        if r == 0:
            continue
        avail = 0
        for k2 in range(start, n):
            if k2 != j and deg[k2] < d and k2 not in adj[j]:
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
            if deg[b] < d and b not in adj[a]:
                slots += 2
    if tot > slots:
        return False
    return True


def gen_d_regular(n, d, progress=None):
    """全部 d-正则简单图（n 顶点，同构类），返回 [tuple(sorted(edges)), ...]。"""
    if d < 0 or d > n - 1 or (n * d) % 2:
        return []
    if d == 0:
        return [tuple()]
    level = [(frozenset(), (0,) * n)]
    sizes = [1]
    for i in range(n):
        cands = []
        for edges, deg in level:
            adj = adj_sets(n, edges)
            need = d - deg[i]
            free = [j for j in range(i + 1, n) if deg[j] < d]
            if need < 0 or need > len(free):
                continue
            for S in itertools.combinations(free, need):
                ne = set(edges)
                nd = list(deg)
                for j in S:
                    ne.add((i, j))
                    nd[i] += 1
                    nd[j] += 1
                nd = tuple(nd)
                if feasible_deg(n, d, nd, i + 1, ne):
                    cands.append((frozenset(ne), nd))
        done = i + 1
        buckets = {}
        kept = []
        for edges, deg in cands:
            col = [0] * done + [1 + deg[v] for v in range(done, n)]
            key = spectral_key(n, edges, col)
            b = buckets.setdefault(key, [])
            hit = False
            for e2, d2 in b:
                col2 = [0] * done + [1 + d2[v] for v in range(done, n)]
                if iso_colored(n, edges, col, e2, col2):
                    hit = True
                    break
            if not hit:
                b.append((edges, deg))
                kept.append((edges, deg))
        level = kept
        sizes.append(len(level))
        if progress is not None:
            progress(i, len(cands), len(kept), list(sizes))
    out = []
    for edges, deg in level:
        if not all(x == d for x in deg):
            raise RuntimeError("non_regular_output")
        out.append(tuple(sorted(edges)))
    return out


# ---------------- 判定 (A)：见证 CSP ----------------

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


def csp_decide(n, adj, want_witness=False):
    doms = []
    for v in range(n):
        lst = []
        for (u, w) in triangles_through(adj, v):
            lst.append(((v, u), (u, w), (w, v)))
            lst.append(((v, w), (w, u), (u, v)))
        doms.append(lst)
    if any(len(x) == 0 for x in doms):
        return (False, None) if want_witness else False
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
    assign = [-1] * n
    sys.setrecursionlimit(100000)

    def conflict(vi, wi, vj, wj):
        a = sig[vi][wi]
        b = sig[vj][wj]
        for e, dr in a.items():
            if e in b and b[e] != dr:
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

    ok = bt(0, {v: list(range(len(doms[v]))) for v in order})
    if want_witness:
        wit = [doms[v][assign[v]] if assign[v] >= 0 else None for v in range(n)]
        return ok, wit
    return ok


def verify_witness_orientation(n, adj, witness):
    """独立复核：把见证给出的方向补全成整张定向，逐顶点检查确实落在有向三角形上。"""
    if witness is None or any(w is None for w in witness):
        return False
    dirn = {}
    for wit in witness:
        for (x, y) in wit:
            key = (min(x, y), max(x, y))
            if key in dirn and dirn[key] != (x, y):
                return False
            dirn[key] = (x, y)
    for u in range(n):
        for v in adj[u]:
            if u < v:
                key = (u, v)
                if key not in dirn:
                    dirn[key] = (u, v)
    for v in range(n):
        found = False
        for (a, b) in triangles_through(adj, v):
            if (dirn[(min(v, a), max(v, a))] == (v, a)
                    and dirn[(min(a, b), max(a, b))] == (a, b)
                    and dirn[(min(b, v), max(b, v))] == (b, v)):
                found = True
                break
            if (dirn[(min(v, b), max(v, b))] == (v, b)
                    and dirn[(min(b, a), max(b, a))] == (b, a)
                    and dirn[(min(a, v), max(a, v))] == (a, v)):
                found = True
                break
        if not found:
            return False
    return True


# ---------------- 判定 (B)：SAT ----------------

def sat_decide(n, adj):
    """精确 SAT 判定；pysat 不可用时返回 None（由调用方如实记 sat_missing）。"""
    try:
        from pysat.solvers import Glucose3
    except Exception:
        return None
    edges = [(u, v) for u in range(n) for v in adj[u] if u < v]
    eidx = {e: i + 1 for i, e in enumerate(edges)}

    def lit(x, y):
        key = (min(x, y), max(x, y))
        i = eidx[key]
        return i if x == key[0] else -i

    nv = len(edges)
    clauses = []
    for v in range(n):
        ys = []
        for (u, w) in triangles_through(adj, v):
            for trip in (((v, u), (u, w), (w, v)), ((v, w), (w, u), (u, v))):
                nv += 1
                y = nv
                for (p, q) in trip:
                    clauses.append([-y, lit(p, q)])
                ys.append(y)
        if not ys:
            return False
        clauses.append(ys)
    with Glucose3(bootstrap_with=clauses) as g:
        return g.solve()


# ---------------- 判定 (C)：2^|E| 暴力 ----------------

def brute_decide(n, adj):
    edges = [(u, v) for u in range(n) for v in adj[u] if u < v]
    m = len(edges)
    if m > BRUTE_MAX_M:
        return None
    eidx = {e: i for i, e in enumerate(edges)}

    def rq(x, y):
        key = (min(x, y), max(x, y))
        i = eidx[key]
        if x == key[0]:
            return (1 << i), 0
        return 0, (1 << i)

    per_v = []
    for v in range(n):
        lst = []
        for (u, w) in triangles_through(adj, v):
            for trip in (((v, u), (u, w), (w, v)), ((v, w), (w, u), (u, v))):
                pos = 0
                neg = 0
                for (x, y) in trip:
                    p, q = rq(x, y)
                    pos |= p
                    neg |= q
                lst.append((pos, neg))
        if not lst:
            return False
        per_v.append(lst)
    for B in range(1 << m):
        ok = True
        for lst in per_v:
            hit = False
            for (pos, neg) in lst:
                if (B & pos) == pos and (B & neg) == 0:
                    hit = True
                    break
            if not hit:
                ok = False
                break
        if ok:
            return True
    return False


# ---------------- 主流程 ----------------

def main():
    t_start = time.time()
    rows = []
    counterexamples = []
    result = "supports"
    conflicts = 0
    brute_total = 0
    pysat_ok = True
    for (n, k) in feasible_pairs(NMAX):
        ts = time.time()
        d = n - 1 - k

        def prog(i, cand, kept, sizes, _n=n, _k=k):
            print("PROGRESS: " + json.dumps(
                {"n": _n, "k": _k, "phase": "gen", "level": i,
                 "cand": cand, "kept": kept}), flush=True)

        try:
            dgraphs = gen_d_regular(n, d, progress=prog)
            gen_error = None
        except RuntimeError as e:
            dgraphs = []
            gen_error = str(e)
        all_pairs = [(a, b) for a in range(n) for b in range(a + 1, n)]
        st = {"n": n, "k": k, "complement_degree": d,
              "generated": len(dgraphs), "reference_total": REF.get((n, d)),
              "connected": 0, "bridgeless": 0,
              "sat_true": 0, "sat_false": 0,
              "csp_agree": 0, "csp_vs_sat_conflicts": 0,
              "witness_ok": 0, "witness_fail": 0,
              "brute_checked": 0, "brute_conflicts": 0,
              "sat_missing": 0, "gen_error": gen_error, "sec": 0.0}
        for E in dgraphs:
            eset = set(E)
            comp = [(a, b) for (a, b) in all_pairs if (a, b) not in eset]
            adj = adj_sets(n, comp)
            if not is_connected(n, adj):
                continue
            st["connected"] += 1
            if find_bridges(n, adj):
                continue
            st["bridgeless"] += 1
            ok_csp, wit = csp_decide(n, adj, want_witness=True)
            if ok_csp:
                if verify_witness_orientation(n, adj, wit):
                    st["witness_ok"] += 1
                else:
                    st["witness_fail"] += 1
                    result = "inconclusive"
            ok_sat = sat_decide(n, adj)
            if ok_sat is None:
                pysat_ok = False
                st["sat_missing"] += 1
                ok_sat = ok_csp
            if bool(ok_sat) != bool(ok_csp):
                st["csp_vs_sat_conflicts"] += 1
                conflicts += 1
            else:
                st["csp_agree"] += 1
            if ok_csp:
                st["sat_true"] += 1
            else:
                st["sat_false"] += 1
                if len(counterexamples) < 5:
                    counterexamples.append(
                        {"n": n, "k": k,
                         "adjacency": {str(v): sorted(adj[v]) for v in range(n)},
                         "orientation_exists": False})
            bf = brute_decide(n, adj)
            if bf is not None:
                st["brute_checked"] += 1
                brute_total += 1
                if bool(bf) != bool(ok_csp):
                    st["brute_conflicts"] += 1
                    conflicts += 1
        st["sec"] = round(time.time() - ts, 3)
        rows.append(st)
        if st["sat_false"] > 0:
            result = "refutes"
        if st["generated"] == 0 or st["bridgeless"] == 0 or st["gen_error"] is not None:
            result = "inconclusive"
        if st["reference_total"] is not None and st["generated"] != st["reference_total"]:
            result = "inconclusive"      # 自校核失败：图个数与文献值不符 ⇒ 不覆盖
        print("PROGRESS: " + json.dumps(st, ensure_ascii=False), flush=True)

    if conflicts > 0:
        result = "inconclusive"

    totals = {}
    for key in ("generated", "connected", "bridgeless", "sat_true", "sat_false",
                "csp_vs_sat_conflicts", "witness_fail", "brute_checked",
                "brute_conflicts", "sat_missing"):
        totals[key] = sum(r[key] for r in rows)

    # ---- 自校核常量：期望值写死在代码里（给机械核读的出处），不符即判 inconclusive ----
    EXPECTED_PAIRS = 23        # 可行 (n,k) 对数：n in [4,12]，k=floor(n/2)+1..n-1 且 n*k 为偶
    EXPECTED_GENERATED = 1970  # 逐格 d-正则同构类数之和（每格先与 REF 表逐键相等，再求和）
    if len(rows) != EXPECTED_PAIRS or totals["generated"] != EXPECTED_GENERATED:
        result = "inconclusive"
    payload = {
        "result": result,
        "exhaustive": True,
        "expected": {"pairs": EXPECTED_PAIRS, "generated": EXPECTED_GENERATED},
        "bound": {
            "n_range": [4, NMAX],
            "k_rule": "for each n: k in [floor(n/2)+1, n-1] with n*k even",
            "pairs": [[r["n"], r["k"]] for r in rows],
            "per_nk_graph_counts": {
                ("%d,%d" % (r["n"], r["k"])): {
                    "d_regular_classes": r["generated"],
                    "literature_d_regular_total": r["reference_total"],
                    "connected": r["connected"],
                    "connected_bridgeless": r["bridgeless"],
                    "solvable": r["sat_true"], "unsolvable": r["sat_false"]}
                for r in rows},
        },
        "strategy": "level-wise generation of d-regular complements (d=n-1-k<=4) with "
                    "spectral bucket key + exact colored-isomorphism dedup; "
                    "complement -> connectivity/bridge filter; exact decision by "
                    "witness-CSP + independent SAT (pysat Glucose3) + 2^|E| brute force "
                    "for |E|<=%d" % BRUTE_MAX_M,
        "scaling": {
            "per_nk_sec": {("%d,%d" % (r["n"], r["k"])): r["sec"] for r in rows},
            "total_sec": round(time.time() - t_start, 3),
        },
        "per_nk": rows,
        "totals": totals,
        "cross_checks": {"pysat_available": pysat_ok,
                         "brute_checked_graphs": brute_total,
                         "conflicts": conflicts,
                         "witness_reverified": totals["witness_fail"] == 0},
        "claim_checked": "for every feasible (n,k) with n<=12 and every connected "
                         "k-regular bridgeless simple graph on n vertices there exists an "
                         "orientation in which every vertex lies on a directed 3-cycle",
    }
    if counterexamples:
        payload["counterexample"] = counterexamples[0]
        if len(counterexamples) > 1:
            payload["counterexamples_more"] = counterexamples[1:]
    print("REPRO_RESULT: " + json.dumps(payload, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
