#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""中间区（floor(n/2) < k < 2n/3）上三角形族判据 P-a / P-b 与可实现性 P-c 的精确对拍（v2）。

对 n in {6,8,10,12}（可经环境变量 E_NMAX 扩到 14）、k 遍历 floor(n/2)+1 .. ceil(2n/3)-1
且 nk 偶：
  1) 枚举全部 n 点 d-正则简单图同构类（d = n-1-k；谱桶只加速，桶内用精确彩色同构判等价
     —— 同构必落同桶，故不丢类；桶内精确比对，故不误并）；
  2) 取补图得 k-正则图，筛连通，得到该 (n,k) 下全部连通 k-正则图的同构类代表；
  3) 对每张图精确判定三列（全部精确搜索，无抽样、无近似）：
     P-a：存在两两边不相交且覆盖全部顶点的三角形族（回溯 + 边冲突剪枝）；
     P-b：存在覆盖全部顶点、且『共享边图』（顶点=选中的三角形，两点相邻当且仅当
          对应的两个三角形共享一条边）为森林的三角形族（回溯 + 并查集无环剪枝）；
     P-c：存在边定向使每顶点落在长度<=3 的有向圈上（简单图中即落在有向三角形上）
          （见证 CSP：每顶点选一个含它的循环三角形方向，要求互不冲突）；
  4) 顺带核实已知读数 K_4（n=4,k=3）：P-a 假、P-b 真、P-c 真。

输出：每 (n,k) 一行 PROGRESS、若干 SAMPLES，最后一行 REPRO_RESULT（行首）。
"""
import itertools
import json
import os
import sys
import time

import numpy as np

T0 = time.time()


def el():
    return time.time() - T0


def jline(tag, obj):
    sys.stdout.write("%s %s\n" % (tag, json.dumps(obj, sort_keys=True, default=str)))
    sys.stdout.flush()


# ---------------- 基本图操作 ----------------

def adj_sets(n, edges):
    adj = [set() for _ in range(n)]
    for a, b in edges:
        adj[a].add(b)
        adj[b].add(a)
    return adj


def edges_of(adj):
    n = len(adj)
    return sorted((i, j) for i in range(n) for j in adj[i] if i < j)


def comp_adj(n, adj):
    return [set(j for j in range(n) if j != i and j not in adj[i]) for i in range(n)]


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


# ---------------- 去重用的键与精确彩色同构 ----------------

def spectral_key(n, edges, col):
    A = np.zeros((n, n), dtype=float)
    for a, b in edges:
        A[a, b] = 1.0
        A[b, a] = 1.0
    for v in range(n):
        A[v, v] = float(col[v])
    vals = np.linalg.eigvalsh(A)
    return tuple(round(float(x), 6) for x in vals)


def iso_colored(n, e1, c1, e2, c2):
    """精确判定两个着色图是否颜色保持同构。"""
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
    """全部 n 点 d-正则简单图（同构类代表），返回 [tuple(sorted(edges)), ...]。"""
    if d < 0 or d > n - 1 or (n * d) % 2:
        return []
    if d == 0:
        return [tuple()]
    level = [(frozenset(), (0,) * n)]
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
        if progress is not None:
            progress(i, len(cands), len(kept))
    out = []
    for edges, deg in level:
        if not all(x == d for x in deg):
            raise RuntimeError("non_regular_output")
        out.append(tuple(sorted(edges)))
    return out


# ---------------- 三角形 ----------------

def triangles_of(n, adj):
    S = set()
    for v in range(n):
        nb = sorted(adj[v])
        for a in range(len(nb)):
            u = nb[a]
            for b in range(a + 1, len(nb)):
                w = nb[b]
                if w in adj[u]:
                    S.add(tuple(sorted((v, u, w))))
    return sorted(S)


def tri_edges(t):
    return frozenset((frozenset((t[0], t[1])),
                      frozenset((t[1], t[2])),
                      frozenset((t[0], t[2]))))


# ---------------- P-a：边不相交三角形族覆盖全部顶点 ----------------

def p_a(n, tris):
    m = len(tris)
    te = [tri_edges(t) for t in tris]
    byv = [[] for _ in range(n)]
    for i, t in enumerate(tris):
        for v in t:
            byv[v].append(i)
    order = sorted(range(n), key=lambda v: (len(byv[v]), v))

    def bt(covered, sel, ue, nodes=[0]):
        nodes[0] += 1
        if len(covered) == n:
            return list(sel)
        v = None
        cands = None
        for u in order:
            if u in covered:
                continue
            cc = [i for i in byv[u] if i not in sel and not (te[i] & ue)]
            if cands is None or len(cc) < len(cands):
                v, cands = u, cc
                if not cc:
                    break
        if not cands:
            return None
        for i in cands:
            sel.add(i)
            nc = covered | set(tris[i])
            nu = ue | te[i]
            r = bt(nc, sel, nu, nodes)
            if r is not None:
                return r
            sel.discard(i)
        return None

    return bt(frozenset(), set(), frozenset())


# ---------------- P-b：覆盖全部顶点且共享边图为森林 ----------------

def _forest_after(te, sel, cand):
    nodes = list(sel) + [cand]
    parent = {x: x for x in range(len(nodes))}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a in range(len(nodes)):
        for b in range(a + 1, len(nodes)):
            if te[nodes[a]] & te[nodes[b]]:
                ra, rb = find(a), find(b)
                if ra == rb:
                    return False
                parent[ra] = rb
    return True


def p_b(n, tris):
    m = len(tris)
    te = [tri_edges(t) for t in tris]
    byv = [[] for _ in range(n)]
    for i, t in enumerate(tris):
        for v in t:
            byv[v].append(i)
    order = sorted(range(n), key=lambda v: (len(byv[v]), v))

    def bt(covered, sel):
        if len(covered) == n:
            return list(sel)
        cands = None
        for u in order:
            if u in covered:
                continue
            cc = [i for i in byv[u] if i not in sel and _forest_after(te, sel, i)]
            if cands is None or len(cc) < len(cands):
                cands = cc
                if not cc:
                    break
        if not cands:
            return None
        for i in cands:
            sel.append(i)
            r = bt(covered | set(tris[i]), sel)
            if r is not None:
                return r
            sel.pop()
        return None

    return bt(frozenset(), [])


# ---------------- P-c：每顶点落在有向三角形上（见证 CSP） ----------------

def p_c(n, tris):
    wit = []
    for v in range(n):
        lst = []
        for t in tris:
            if v not in t:
                continue
            others = [x for x in t if x != v]
            u, w = others[0], others[1]
            d1 = {frozenset((v, u)): (v, u), frozenset((u, w)): (u, w), frozenset((w, v)): (w, v)}
            d2 = {frozenset((v, w)): (v, w), frozenset((w, u)): (w, u), frozenset((u, v)): (u, v)}
            lst.append(d1)
            lst.append(d2)
        wit.append(lst)
    if any(len(x) == 0 for x in wit):
        return False, "no_triangle_at_some_vertex", 0
    order = sorted(range(n), key=lambda v: (len(wit[v]), v))
    used = {}
    assign = [-1] * n
    nodes = [0]

    def bt(k):
        nodes[0] += 1
        if k == n:
            return True
        v = order[k]
        for wi, dd in enumerate(wit[v]):
            ok = True
            for e in dd:
                if e in used and used[e] != dd[e]:
                    ok = False
                    break
            if not ok:
                continue
            add = [e for e in dd if e not in used]
            for e in add:
                used[e] = dd[e]
            assign[v] = wi
            if bt(k + 1):
                return True
            for e in add:
                del used[e]
        return False

    r = bt(0)
    return r, "witness_csp", nodes[0]


# ---------------- 单图判定与汇总 ----------------

REF = {(8, 2): 3, (10, 3): 21, (12, 4): 1547}


def analyse(n, adj, tris):
    wa = p_a(n, tris)
    wb = p_b(n, tris)
    pc, info, nodes = p_c(n, tris)
    return {
        "P_a": wa,
        "P_b": wb,
        "P_c": pc,
        "pc_info": "%s(nodes=%d)" % (info, nodes),
        "n_tri": len(tris),
    }


def middle_pairs(nmax):
    out = []
    for n in range(6, nmax + 1, 2):
        lo = n // 2 + 1
        hi = -((-2 * n) // 3) - 1
        for k in range(lo, hi + 1):
            if (n * k) % 2 == 0 and (n - 1 - k) >= 0:
                out.append((n, k))
    return out


def main():
    nmax = int(os.environ.get("E_NMAX", "12"))
    pairs = middle_pairs(nmax)
    jline("PROGRESS", {"phase": "start", "nmax": nmax,
                      "pairs": [list(p) for p in pairs], "t": round(el(), 2)})

    # 已知读数核实：K_4（n=4,k=3）
    e4 = [(i, j) for i in range(4) for j in range(i + 1, 4)]
    a4 = adj_sets(4, e4)
    r4 = analyse(4, a4, triangles_of(4, a4))
    k4_ok = (r4["P_a"] is None) and (r4["P_b"] is not None) and (r4["P_c"] is True)
    jline("SANITY", {"graph": "K_4", "n": 4, "k": 3,
                     "P_a": r4["P_a"] is not None, "P_b": r4["P_b"] is not None,
                     "P_c": r4["P_c"], "pc_info": r4["pc_info"],
                     "known_expected": {"P_a": False, "P_b": True, "P_c": True},
                     "confirmed": k4_ok})

    table = []
    tight_b = []
    tight_a = []
    unsound = []
    incomplete = []
    bad_ref = []
    total_graphs = 0

    for (n, k) in pairs:
        d = n - 1 - k
        t0 = time.time()
        try:
            graw = gen_d_regular(n, d)
        except Exception as exc:
            incomplete.append([n, k, "gen_error:%s" % exc])
            jline("PROGRESS", {"pair": [n, k], "status": "gen_error", "err": str(exc)})
            continue
        ref = REF.get((n, d))
        count_ok = (ref is None) or (len(graw) == ref)
        if not count_ok:
            bad_ref.append({"n": n, "k": k, "d": d, "got": len(graw), "ref": ref})
        graphs = []
        for ee in graw:
            cadj = comp_adj(n, adj_sets(n, ee))
            if is_connected(n, cadj):
                graphs.append(adj_sets(n, edges_of(cadj)))
        pa = pb = pc = 0
        n_tight_b = n_tight_a = n_unsound = 0
        for adj in graphs:
            tris = triangles_of(n, adj)
            r = analyse(n, adj, tris)
            elist = [list(e) for e in edges_of(adj)]
            if r["P_a"] is not None:
                pa += 1
            if r["P_b"] is not None:
                pb += 1
            if r["P_c"] is True:
                pc += 1
            if r["P_b"] is not None and r["P_c"] is False:
                n_unsound += 1
                unsound.append({"n": n, "k": k, "edges": elist, "which": "P_b_true_P_c_false"})
            if r["P_a"] is not None and r["P_c"] is False:
                n_unsound += 1
                unsound.append({"n": n, "k": k, "edges": elist, "which": "P_a_true_P_c_false"})
            if r["P_c"] is True and r["P_b"] is None:
                n_tight_b += 1
                tight_b.append({"n": n, "k": k, "edges": elist, "n_tri": r["n_tri"],
                                "P_a": r["P_a"] is not None, "pc_info": r["pc_info"]})
            if r["P_c"] is True and r["P_a"] is None:
                n_tight_a += 1
                tight_a.append({"n": n, "k": k, "edges": elist, "n_tri": r["n_tri"],
                                "P_b": r["P_b"] is not None, "pc_info": r["pc_info"]})
        total_graphs += len(graphs)
        table.append({"n": n, "k": k, "d_complement": d,
                      "iso_total_incl_disconnected": len(graw), "ref_count": ref, "count_ok": count_ok,
                      "connected": len(graphs),
                      "P_a_true": pa, "P_b_true": pb, "P_c_true": pc,
                      "P_c_true_P_a_false": n_tight_a,
                      "P_c_true_P_b_false": n_tight_b,
                      "unsound_P_a_or_b_true_P_c_false": n_unsound,
                      "sec": round(time.time() - t0, 2)})
        jline("PROGRESS", {"pair": [n, k], "connected": len(graphs), "P_a": pa, "P_b": pb, "P_c": pc,
                           "Pc_true_Pa_false": n_tight_a, "Pc_true_Pb_false": n_tight_b,
                           "unsound": n_unsound, "count_ok": count_ok, "sec": round(time.time() - t0, 2)})
        jline("SAMPLES", {"pair": [n, k],
                          "Pc_true_Pb_false": tight_b[-min(3, len(tight_b)):] if tight_b else [],
                          "Pc_true_Pa_false": tight_a[-min(3, len(tight_a)):] if tight_a else []})

    # ---- 结论：claim = 「P-c 真 => P-b 真」（P-b 判据不弱于可实现性）----
    if unsound:
        result = "refutes"
        ce = sorted(unsound, key=lambda x: (x["n"], x["k"], x["edges"]))[0]
        counterexample = {"why": "充分判据被推翻：%s（P-a/P-b 为真而 P-c 为假）" % ce["which"],
                          "n": ce["n"], "k": ce["k"], "edges": ce["edges"]}
    elif tight_b:
        result = "refutes"
        ce = sorted(tight_b, key=lambda x: (x["n"], x["k"], len(x["edges"]), x["edges"]))[0]
        counterexample = {"why": "P-c 真而 P-b 假：共享边图为森林的三角形族不存在，但每顶点仍落在有向三角形上 ⇒ P-b 不是 P-c 的必要条件（充分条件太紧）",
                          "n": ce["n"], "k": ce["k"], "edges": ce["edges"],
                          "n_tri": ce["n_tri"], "P_a": ce["P_a"], "pc_method": ce["pc_info"]}
    elif incomplete or bad_ref:
        result = "inconclusive"
        counterexample = None
    else:
        result = "supports"
        counterexample = None

    out = {
        "result": result,
        "claim": "中间区 floor(n/2)<k<2n/3（n<=12，nk 偶）每个连通 n 点 k-正则图：若每顶点落在某个有向三角形上（P-c 真）则存在覆盖全部顶点、共享边图为森林的三角形族（P-b 真）",
        "bound": {"n_max": nmax, "pairs": [list(p) for p in pairs],
                  "incomplete_pairs": incomplete, "bad_ref_counts": bad_ref,
                  "connected_graphs_total": total_graphs},
        "strategy": "iso-rejection（补图 d-正则逐层生成 + 谱桶 + 桶内精确彩色同构）；P-a/P-b 精确回溯 + 剪枝；P-c 见证 CSP 精确回溯",
        "scaling": {"%d,%d" % (t["n"], t["k"]): {"connected": t["connected"], "sec": t["sec"]} for t in table},
        "table": table,
        "unsound_violations": unsound[:5],
        "unsound_count": len(unsound),
        "tight_Pc_true_Pb_false_count": len(tight_b),
        "tight_Pc_true_Pa_false_count": len(tight_a),
        "k4_sanity": {"P_a": False, "P_b": True, "P_c": r4["P_c"], "confirmed": k4_ok},
    }
    if counterexample is not None:
        out["counterexample"] = counterexample
    print("REPRO_RESULT: " + json.dumps(out, ensure_ascii=False, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
