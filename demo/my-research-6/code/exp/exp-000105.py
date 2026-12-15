#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""code/exp/midband4.py -- E: 中间带 n/2 < k < ceil(2n/3) 的穷举/判定实验 v4.

判定: G(n 顶点、连通、无桥、k-正则简单图) 是否存在边定向, 使每个顶点都落在某个
长度 3 的有向圈上 (等价于: 存在覆盖 V 的三角形族 S 且各三角形循环定向彼此一致;
共享一条边的两三角形在该边上方向必须相同).
两条独立判定路:
 (i)  brute: 只在"落在某个三角形里的边"上枚举 2^m 个方向 (m<=20) 并检查覆盖
     -- 不在任何三角形里的边不影响任何有向三角形, 故该枚举不丢解;
 (ii) csp  : 覆盖三角形族 + 循环定向奇偶约束的完备回溯 (加权并查集), 分支时选候选最少的
     未覆盖顶点; 找到解后再给显式定向并独立核验覆盖面.
图枚举的完备性写在每个 case 的 generation 字段里. n=12,k=7 是抽样, 不是穷举.
"""
import json
import sys
import time
import random
from itertools import combinations

sys.setrecursionlimit(100000)
TRUE, FALSE, UNK = True, False, None


def na(n): return [0] * n
def ae(a, u, v): a[u] |= 1 << v; a[v] |= 1 << u
def he(a, u, v): return (a[u] >> v) & 1
def el(n, a):
    return [[u, v] for u in range(n) for v in range(u + 1, n) if (a[u] >> v) & 1]
def dg(n, a): return [bin(a[u]).count('1') for u in range(n)]


def conn(n, a):
    s = 1; st = [0]
    while st:
        u = st.pop(); nb = a[u] & ~s
        while nb:
            b = nb & -nb; nb ^= b; s |= b; st.append(b.bit_length() - 1)
    return s == (1 << n) - 1


def nb0(n, a):
    """无桥 = 每条边都在某个圈里 (Tarjan 低点, 简单图故只按父点跳过)."""
    d = [-1] * n; lo = [0] * n; t = [0]; ok = [True]
    def dfs(u, p):
        d[u] = lo[u] = t[0]; t[0] += 1
        nb = a[u]
        while nb:
            b = nb & -nb; nb ^= b; v = b.bit_length() - 1
            if v == p: continue
            if d[v] < 0:
                dfs(v, u)
                if lo[v] < lo[u]: lo[u] = lo[v]
                if lo[v] > d[u]: ok[0] = False
            elif d[v] < lo[u]:
                lo[u] = d[v]
    for s in range(n):
        if d[s] < 0: dfs(s, -1)
    return ok[0]


def tris(n, a):
    T = []
    for x in range(n):
        for y in range(x + 1, n):
            if not (a[x] >> y) & 1: continue
            m = (a[x] & a[y]) >> (y + 1); v = y + 1
            while m:
                if m & 1: T.append((x, y, v))
                m >>= 1; v += 1
    return T


def csp(n, a, cap=200000):
    """完备判定: 返回 (True, cover, nodes) / (False, None, nodes) / (None, None, nodes)."""
    T = tris(n, a)
    if not T: return FALSE, None, 0
    # 三角形 (x<y<z); s=0 时循环方向 x->y->z->x; base(e)=0 表示小端点->大端点
    Tri = [((x, y, z), {(x, y): 0, (y, z): 0, (x, z): 1}) for (x, y, z) in T]
    N = len(Tri)
    vt = [[] for _ in range(n)]
    for i, (t, _) in enumerate(Tri):
        for v in t: vt[v].append(i)
    cons = [[] for _ in range(N)]
    for i in range(N):
        si = set(Tri[i][0])
        for j in range(i + 1, N):
            sh = si & set(Tri[j][0])
            if len(sh) == 2:
                e = tuple(sorted(sh)); d = Tri[i][1][e] ^ Tri[j][1][e]
                cons[i].append((j, d)); cons[j].append((i, d))
    par = list(range(N)); rel = [0] * N; usd = [False] * N; nd = [0]

    def find(x):
        if par[x] == x: return x, 0
        r, p = find(par[x]); rel[x] ^= p; par[x] = r
        return r, rel[x]

    def add(i):
        for (j, d) in cons[i]:
            if not usd[j]: continue
            r1, p1 = find(i); r2, p2 = find(j)
            if r1 == r2:
                if (p1 ^ p2) != d: return False
            else:
                par[r1] = r2; rel[r1] = p1 ^ p2 ^ d
        usd[i] = True
        return True

    def rec(u):
        nd[0] += 1
        if nd[0] > cap: raise RuntimeError("cap")
        if u == 0: return True
        bl = None; m = u
        while m:
            b = m & -m; m ^= b; v = b.bit_length() - 1; f = []
            for i in vt[v]:
                sp = (par[:], rel[:], usd[:])
                if add(i): f.append(i)
                par[:], rel[:], usd[:] = sp
            if not f: return False
            if bl is None or len(f) < len(bl): bl = f
        for i in bl:
            sp = (par[:], rel[:], usd[:])
            if add(i):
                n2 = u
                for v in Tri[i][0]: n2 &= ~(1 << v)
                if rec(n2): return True
            par[:], rel[:], usd[:] = sp
        return False

    try:
        ok = rec((1 << n) - 1)
    except RuntimeError:
        return UNK, None, nd[0]
    if not ok: return FALSE, None, nd[0]
    s = [0] * N
    for i in range(N):
        if usd[i]: s[i] = find(i)[1]
    d = {}
    for i, (t, b) in enumerate(Tri):
        if not usd[i]: continue
        for e, bv in b.items():
            x = bv ^ s[i]
            if e in d and d[e] != x: return UNK, None, nd[0]
            d[e] = x
    cov = [False] * n
    for i, (t, b) in enumerate(Tri):
        if not usd[i]: continue
        x, y, z = t; d1, d2, d3 = d[(x, y)], d[(y, z)], d[(x, z)]
        if (d1 == 0 and d2 == 0 and d3 == 1) or (d1 == 1 and d2 == 1 and d3 == 0):
            cov[x] = cov[y] = cov[z] = True
    if not all(cov): return UNK, None, nd[0]
    return TRUE, cov, nd[0]


def brute(n, a):
    T = tris(n, a)
    if not T: return FALSE
    es = set()
    for (x, y, z) in T:
        es.add((x, y)); es.add((y, z)); es.add((x, z))
    es = sorted(es); m = len(es)
    if m > 20: return UNK
    ix = {e: i for i, e in enumerate(es)}
    tl = [(ix[(x, y)], ix[(y, z)], ix[(x, z)], (1 << x) | (1 << y) | (1 << z)) for (x, y, z) in T]
    full = (1 << n) - 1
    for msk in range(1 << m):
        c = 0
        for (i1, i2, i3, bits) in tl:
            d1 = (msk >> i1) & 1; d2 = (msk >> i2) & 1; d3 = (msk >> i3) & 1
            if (d1 == 0 and d2 == 0 and d3 == 1) or (d1 == 1 and d2 == 1 and d3 == 0):
                c |= bits
        if c == full: return TRUE
    return FALSE


def inv_key(n, a):
    T = tris(n, a); c = {}
    for (x, y, z) in T:
        for e in ((x, y), (y, z), (x, z)): c[e] = c.get(e, 0) + 1
    return (len(T), tuple(sorted(c.values())))


def run_case(n, k, gs, label, mode, deadline, bcap=16, bmax=10):
    t0 = time.time()
    o = {"n": n, "k": k, "label": label, "mode": mode, "graphs": 0, "supports": 0,
         "refutes": 0, "undecided": 0, "brute_checked": 0, "brute_disagree": 0,
         "counterexamples": [], "truncated": False, "seconds": 0.0,
         "distinct_invariant_keys": 0, "candidates": len(gs) if isinstance(gs, list) else None}
    keys = set()
    for a in gs:
        if time.time() > deadline:
            o["truncated"] = True; break
        if any(d != k for d in dg(n, a)): continue
        if not conn(n, a) or not nb0(n, a): continue
        o["graphs"] += 1; keys.add(inv_key(n, a))
        v, sol, _ = csp(n, a)
        es = set()
        for (x, y, z) in tris(n, a):
            es.add((x, y)); es.add((y, z)); es.add((x, z))
        bv = UNK
        if len(es) <= bcap and o["brute_checked"] < bmax:
            bv = brute(n, a)
            if bv is not UNK:
                o["brute_checked"] += 1
                if bv != v:
                    o["brute_disagree"] += 1; v = UNK
        if v is TRUE:
            o["supports"] += 1
        elif v is FALSE:
            o["refutes"] += 1
            o["counterexamples"].append({"n": n, "k": k, "edges": el(n, a),
                                         "why": "完备回溯: 不存在覆盖全部顶点且循环定向一致的三角形族 (brute=%s)" % ("agree" if bv is FALSE else "n/a")})
        else:
            o["undecided"] += 1
    o["distinct_invariant_keys"] = len(keys)
    o["seconds"] = round(time.time() - t0, 3)
    return o


def parts3(n, mx=None):
    if n == 0:
        yield []; return
    mx = min(n, mx if mx else n)
    for p in range(mx, 2, -1):
        for r in parts3(n - p, p):
            yield [p] + r


def two_reg_reps(n):
    out = []
    for pt in parts3(n):
        a = na(n); i = 0
        for L in pt:
            for j in range(L): ae(a, i + j, i + (j + 1) % L)
            i += L
        out.append(a)
    return out


def comp(n, a):
    f = (1 << n) - 1
    return [f & ~a[u] & ~(1 << u) for u in range(n)]


def cubic_nf(n, deadline):
    """cubic 图全枚举 (WLOG 顶点 0 的邻集 = {1,2,3}), 范式内的有标号代表."""
    a = na(n); d = [0] * n
    for v in (1, 2, 3):
        ae(a, 0, v); d[0] += 1; d[v] += 1
    res = []; st = {"nodes": 0, "trunc": False}

    def rec(v):
        st["nodes"] += 1
        if st["nodes"] % 4000 == 0 and time.time() > deadline:
            st["trunc"] = True; return
        if v == n:
            if all(x == 3 for x in d): res.append(tuple(a))
            return
        need = 3 - d[v]
        if need < 0: return
        cands = [u for u in range(v + 1, n) if d[u] < 3]
        if len(cands) < need: return
        for sub in combinations(cands, need):
            for u in sub:
                ae(a, v, u); d[v] += 1; d[u] += 1
            rec(v + 1)
            for u in sub:
                a[v] &= ~(1 << u); a[u] &= ~(1 << v); d[v] -= 1; d[u] -= 1
            if st["trunc"]: return

    rec(1)
    return res, st


def rnd_reg(n, k, rng, tries=30000):
    for _ in range(tries):
        s = [v for v in range(n) for _ in range(k)]
        rng.shuffle(s); a = na(n); ok = True
        for i in range(0, len(s), 2):
            u, v = s[i], s[i + 1]
            if u == v or he(a, u, v): ok = False; break
            ae(a, u, v)
        if ok: return a
    return None


def fam_Gk(k):
    """b-proof-000006 的 G_k = K_{k-1,k} + B 上完美匹配 (k 偶); 与 b-proof-000009 族 m=k/2 同一张图."""
    n = 2 * k - 1; a = na(n); B = list(range(k - 1, 2 * k - 1))
    for x in range(k - 1):
        for y in B: ae(a, x, y)
    for j in range(k // 2): ae(a, B[2 * j], B[2 * j + 1])
    return a


def main():
    t0 = time.time()
    out = {"cases": [], "families": [], "band": [], "sanity": []}
    def emit(o): print("PROGRESS: " + json.dumps(o, ensure_ascii=False, default=str), flush=True)

    for n in range(6, 13):
        band = [k for k in range(n // 2 + 1, (2 * n - 1) // 3 + 1)]
        fs = [k for k in band if (n * k) % 2 == 0]
        out["band"].append({"n": n, "band": band, "nk_even": fs})
        emit({"stage": "band", "n": n, "band": band, "nk_even": fs})

    # sanity: 两条路在小图上必须一致 (K4 应 True: 两个共享边三角形即可覆盖 4 点)
    bad = 0; cnt = 0
    tests = [("K4", 4, [[0, 1], [0, 2], [0, 3], [1, 2], [1, 3], [2, 3]]),
             ("C5", 5, [[0, 1], [1, 2], [2, 3], [3, 4], [4, 0]]),
             ("K33", 6, [[0, 3], [0, 4], [0, 5], [1, 3], [1, 4], [1, 5], [2, 3], [2, 4], [2, 5]]),
             ("Petersen", 10, [[0, 1], [1, 2], [2, 3], [3, 4], [4, 0], [0, 5], [1, 6], [2, 7], [3, 8], [4, 9],
                               [5, 7], [7, 9], [9, 6], [6, 8], [8, 5]])]
    for nm, n, es in tests:
        a = na(n)
        for u, v in es: ae(a, u, v)
        r1 = csp(n, a)[0]; r2 = brute(n, a)
        out["sanity"].append({"graph": nm, "n": n, "csp": r1, "brute": r2})
        if r1 != r2: bad += 1
    rng = random.Random(7)
    for _ in range(300):
        n = rng.choice([4, 5, 6, 7]); p = rng.choice([0.3, 0.5, 0.7]); a = na(n)
        for u in range(n):
            for v in range(u + 1, n):
                if rng.random() < p: ae(a, u, v)
        r1 = csp(n, a)[0]; r2 = brute(n, a); cnt += 1
        if r2 is not UNK and r1 != r2: bad += 1
    out["sanity"].append({"random_graphs_compared": cnt, "disagreements": bad})
    emit({"stage": "sanity", "compared": cnt, "disagreements": bad})

    for n in (7, 8):
        k = n - 3
        gs = [comp(n, F) for F in two_reg_reps(n)]
        r = run_case(n, k, gs, "n=%d,k=%d" % (n, k),
                     "exhaustive:k=n-3 => 补图 2-正则", time.time() + 120)
        r["generation"] = ("k=n-3 时补图是 2-正则图; 2-正则图的同构类恰由 n 的分拆(每部>=3)给出, "
                           "每个分拆取一张代表(轮换标号), 取补 => 完备")
        out["cases"].append(r); emit(r)

    dl = time.time() + 240
    cub, st = cubic_nf(10, dl)
    emit({"stage": "gen10", "cubic_normal_form_candidates": len(cub), "truncated": st["trunc"]})
    comps = [comp(10, a) for a in cub]
    r = run_case(10, 6, comps, "n=10,k=6",
                 "exhaustive:cubic 全枚举(范式 N(0)={1,2,3})取补", dl)
    r["generation"] = ("6-正则 <=> 补图 cubic; 枚举范式 N(0)={1,2,3} 下全部 cubic 图(任何 cubic 图可重标号成该范式) "
                       "取补并过滤连通/无桥; 候选=%d, truncated=%s" % (len(cub), st["trunc"]))
    if st["trunc"]: r["truncated"] = True
    out["cases"].append(r); emit(r)

    rng = random.Random(20261210); samp = []; seen = set(); tries = 0; dl = time.time() + 90
    while len(samp) < 120 and tries < 30000 and time.time() < dl:
        tries += 1; a = rnd_reg(12, 7, rng, 50)
        if a is None: continue
        if not conn(12, a) or not nb0(12, a): continue
        key = tuple(tuple(e) for e in el(12, a))
        if key in seen: continue
        seen.add(key); samp.append(a)
    r = run_case(12, 7, samp, "n=12,k=7",
                 "sampled:configuration model 随机 7-正则 + 连通/无桥过滤 + 去重", time.time() + 120)
    r["generation"] = "抽样(非穷举): configuration model, accepted=%d, tries=%d" % (len(samp), tries)
    out["cases"].append(r); emit(r)

    for k in (4, 6, 8):
        a = fam_Gk(k); n = 2 * k - 1
        v, sol, _ = csp(n, a)
        f = {"family": "b-proof-000006 的 G_k == b-proof-000009 的构造族(m=k/2, 同一张图)", "k": k, "n": n,
             "middle_band": (2 * k > n and 3 * k < 2 * n), "connected": conn(n, a), "bridgeless": nb0(n, a),
             "regular": all(d == k for d in dg(n, a)),
             "covering_orientation_exists": (v is TRUE),
             "verified_cover": (all(sol) if sol else None)}
        out["families"].append(f)
        emit({"stage": "family", "k": k, "n": n, "p_is_3": f["covering_orientation_exists"]})

    ref = [c for c in out["cases"] if c["refutes"] > 0]
    trunc = [c["label"] for c in out["cases"] if c["truncated"]]
    und = sum(c["undecided"] for c in out["cases"])
    dis = sum(c["brute_disagree"] for c in out["cases"])
    famok = all(f["covering_orientation_exists"] for f in out["families"])
    if ref:
        result = "refutes"; cex = ref[0]["counterexamples"][0]
    elif trunc or und > 0 or dis > 0 or not famok or bad > 0:
        result = "inconclusive"; cex = None
    else:
        result = "supports"; cex = None
    pay = {"result": result,
           "bound": {"cases": [{"n": c["n"], "k": c["k"], "mode": c["mode"], "graphs": c["graphs"],
                                "truncated": c["truncated"]} for c in out["cases"]],
                     "exhaustive_nk": [[c["n"], c["k"]] for c in out["cases"]
                                       if c["mode"].startswith("exhaustive") and not c["truncated"]],
                     "sampled_nk": [[c["n"], c["k"]] for c in out["cases"] if c["mode"].startswith("sampled")],
                     "note": "n=6 中间带为空; n=9 中间带 k=5 但 n*k 为奇数 => 无 5-正则图; n=12,k=7 只抽样"},
           "strategy": ("图枚举: k=n-3 用 2-正则补图(分拆=同构类,完备); n=10,k=6 用 cubic 范式全枚举后取补; "
                        "n=12,k=7 用 configuration model 抽样。判定: (ii) 覆盖三角形族+循环定向奇偶约束的完备回溯"
                        "(加权并查集, 解后给显式定向并独立核验覆盖面); (i) 三角形边集上 2^m 定向穷举作交叉校验; "
                        "另在 K4/C5/K33/Petersen 与 300 张随机小图上核两路一致"),
           "scaling": {c["label"]: {"graphs": c["graphs"], "seconds": c["seconds"],
                                    "candidates": c["candidates"],
                                    "distinct_invariant_keys": c["distinct_invariant_keys"]}
                       for c in out["cases"]},
           "wall_sec": round(time.time() - t0, 3),
           "data": out}
    if cex is not None: pay["counterexample"] = cex
    print("REPRO_RESULT: " + json.dumps(pay, ensure_ascii=False, default=str), flush=True)


if __name__ == "__main__":
    main()
