#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""code/exp/midband3.py -- 中间带 n/2 < k < ceil(2n/3) 穷举/判定实验（E 复算版 v3）.

v2（exp:000103）的缺口：n=10,k=6 一档报 graphs=0 —— 立方图枚举器有 bug，那一档其实一张图都没判过。
v3 重写图枚举（n=10 用 WLOG 0~{1,2,3} 的三正则全枚举 + WL+显式同构去重，再用补图映到 6-正则），
并把「穷举档图数为 0」当成覆盖失败（result 落 inconclusive），不许当成通过。

判定目标（每张图 G，n 顶点连通无桥 k-正则简单图）：
  是否存在边定向，使每个顶点落在长度 3 的有向圈（有向三角形）上。

精确判据（充要，不是充分条件）：存在三角形族 S 覆盖 V，且对每个 T in S 取循环定向
（s_T in {0,1}），使共享一条边的 T1,T2 在该边上方向一致。奇偶编码：
  三角形 (a,b,c) 的「闭合边」是 {a,c}（p=1），另两条 p=0；
  T1,T2 共享边 {u,v} 时约束 s_T1 xor s_T2 = p1 xor p2。
两条独立路：(i) 三角形相关边上 2^m 定向穷举；(ii) 上面的约束 + 覆盖的完备 DFS（加权一致性）。
每个判 True 的实例另给显式定向，由独立校验器 verify_orientation 复核覆盖面。
"""
import itertools
import json
import math
import random
import time

T0 = time.time()


# ---------------- 基本图工具 ----------------
def tri_list(n, adj):
    T = []
    for a in range(n):
        for b in range(a + 1, n):
            if not (adj[a] >> b) & 1:
                continue
            com = adj[a] & adj[b]
            for c in range(b + 1, n):
                if (com >> c) & 1:
                    T.append((a, b, c))
    return T


def degrees(n, adj):
    return [bin(adj[v]).count("1") for v in range(n)]


def edges_of(n, adj):
    return [(u, v) for u in range(n) for v in range(u + 1, n) if (adj[u] >> v) & 1]


def connected(n, adj):
    seen = 1
    frontier = 1
    while frontier:
        nb = 0
        f = frontier
        while f:
            v = (f & -f).bit_length() - 1
            f &= f - 1
            nb |= adj[v]
        nb &= ~seen
        seen |= nb
        frontier = nb
    return seen == (1 << n) - 1


def bridgeless(n, adj):
    for (u, v) in edges_of(n, adj):
        a2 = list(adj)
        a2[u] &= ~(1 << v)
        a2[v] &= ~(1 << u)
        if not connected(n, a2):
            return False
    return True


def complement(n, adj):
    full = (1 << n) - 1
    return [full & ~adj[v] & ~(1 << v) for v in range(n)]


def wl_key(n, adj, rounds=2):
    col = [0] * n
    for _ in range(rounds):
        sig = [(col[v], tuple(sorted(col[u] for u in range(n) if (adj[v] >> u) & 1)))
               for v in range(n)]
        uniq = {s: i for i, s in enumerate(sorted(set(sig)))}
        col = [uniq[s] for s in sig]
    return tuple(sorted(col))


def iso(n, a1, a2):
    d1 = degrees(n, a1)
    if sorted(d1) != sorted(degrees(n, a2)):
        return False
    if wl_key(n, a1) != wl_key(n, a2):
        return False
    order = sorted(range(n), key=lambda v: -d1[v])
    mp = [-1] * n
    used = [False] * n

    def bt(i):
        if i == n:
            return True
        v = order[i]
        dv = d1[v]
        for u in range(n):
            if used[u] or degrees(n, a2)[u] != dv:
                continue
            ok = True
            for j in range(i):
                w = order[j]
                if ((a1[v] >> w) & 1) != ((a2[u] >> mp[w]) & 1):
                    ok = False
                    break
            if not ok:
                continue
            mp[v] = u
            used[u] = True
            if bt(i + 1):
                return True
            used[u] = False
            mp[v] = -1
        return False

    return bt(0)


def dedupe(n, graphs):
    buckets = {}
    reps = []
    for adj in graphs:
        k = wl_key(n, adj)
        b = buckets.setdefault(k, [])
        if any(iso(n, adj, r) for r in b):
            continue
        b.append(adj)
        reps.append(adj)
    return reps


# ---------------- 图枚举 ----------------
def partitions_min(n, minpart=3):
    res = []

    def rec(rem, start, cur):
        if rem == 0:
            res.append(tuple(cur))
            return
        for p in range(max(start, minpart), rem + 1):
            cur.append(p)
            rec(rem - p, p, cur)
            cur.pop()

    rec(n, minpart, [])
    return res


def two_regular_reps(n):
    """全部 2-正则图（去同构）= 长度 >=3 的循环型各一个代表."""
    out = []
    for part in partitions_min(n):
        adj = [0] * n
        base = 0
        for L in part:
            for i in range(L):
                u = base + i
                v = base + (i + 1) % L
                adj[u] |= 1 << v
                adj[v] |= 1 << u
            base += L
        out.append((part, adj))
    return out


def gen_regular_all(n, d):
    """全部 d-正则简单图（标号；WLOG 0 的邻域恰为 {1..d}）."""
    out = []
    rem = [d] * n
    adj = [0] * n
    if d == 0:
        return [tuple([0] * n)]
    for u in range(1, d + 1):
        adj[0] |= 1 << u
        adj[u] |= 1 << 0
        rem[u] -= 1
    rem[0] = 0

    def bt(v):
        if v == n:
            if all(r == 0 for r in rem):
                out.append(tuple(adj))
            return
        need = rem[v]
        cand = [u for u in range(v + 1, n) if rem[u] > 0]
        if need > len(cand):
            return
        if need == 0:
            bt(v + 1)
            return
        for combo in itertools.combinations(cand, need):
            for u in combo:
                adj[v] |= 1 << u
                adj[u] |= 1 << v
                rem[u] -= 1
            keep = rem[v]
            rem[v] = 0
            bt(v + 1)
            rem[v] = keep
            for u in combo:
                adj[v] &= ~(1 << u)
                adj[u] &= ~(1 << v)
                rem[u] += 1

    bt(1)
    return out


def random_k_regular(n, k, rng, tries=4000):
    for _ in range(tries):
        stubs = [v for v in range(n) for _ in range(k)]
        rng.shuffle(stubs)
        adj = [0] * n
        ok = True
        for i in range(0, len(stubs), 2):
            u, v = stubs[i], stubs[i + 1]
            if u == v or (adj[u] >> v) & 1:
                ok = False
                break
            adj[u] |= 1 << v
            adj[v] |= 1 << u
        if ok:
            return adj
    return None


# ---------------- 判定路 (ii): 覆盖 + 奇偶一致 的完备 DFS ----------------
def decide_csp(n, adj, time_limit=20.0):
    tris = tri_list(n, adj)
    m = len(tris)
    v2t = [[] for _ in range(n)]
    for i, t in enumerate(tris):
        for v in t:
            v2t[v].append(i)
    if n > 0 and any(len(x) == 0 for x in v2t):
        return False, None          # 某顶点不在任何三角形里 => 不可能
    if m == 0:
        return (True, {}) if n == 0 else (False, None)
    tset = [set([(t[0], t[1]), (t[1], t[2]), (t[0], t[2])]) for t in tris]
    cadj = [[] for _ in range(m)]
    for i in range(m):
        ai, bi, ci = tris[i]
        ei = {(ai, bi): 0, (bi, ci): 0, (ai, ci): 1}
        for j in range(i + 1, m):
            sh = tset[i] & tset[j]
            if len(sh) != 1:
                continue
            e = next(iter(sh))
            pi = ei[e]
            aj, bj, cj = tris[j]
            ej = {(aj, bj): 0, (bj, cj): 0, (aj, cj): 1}
            pj = ej[e]
            cadj[i].append((j, pi ^ pj))
            cadj[j].append((i, pi ^ pj))

    deadline = time.time() + time_limit
    chosen = []
    chosen_set = set()
    val = {}
    cov = [0] * n
    nodes = [0]

    def propagate(t, s):
        lock = dict(val)
        new = {}
        stack = [(t, s)]
        while stack:
            a, sa = stack.pop()
            if a in lock:
                if lock[a] != sa:
                    return None
                continue
            lock[a] = sa
            new[a] = sa
            for (b, p) in cadj[a]:
                if b in chosen_set or b == t:
                    stack.append((b, sa ^ p))
        return new

    def dfs():
        nodes[0] += 1
        if nodes[0] % 50000 == 0 and time.time() > deadline:
            raise TimeoutError
        if all(c > 0 for c in cov):
            return True
        best = -1
        best_c = None
        for v in range(n):
            if cov[v] > 0:
                continue
            cands = [t for t in v2t[v] if t not in chosen_set]
            if not cands:
                return False
            if best_c is None or len(cands) < len(best_c):
                best, best_c = v, cands
        for t in best_c:
            for s in (0, 1):
                new = propagate(t, s)
                if new is None:
                    continue
                val.update(new)
                chosen.append(t)
                chosen_set.add(t)
                for w in tris[t]:
                    cov[w] += 1
                if dfs():
                    return True
                for w in tris[t]:
                    cov[w] -= 1
                chosen.pop()
                chosen_set.discard(t)
                for a in new:
                    del val[a]
        return False

    try:
        ok = dfs()
    except TimeoutError:
        return None, None
    if not ok:
        return False, None
    orient = {}
    for t in chosen:
        s = val[t]
        a, b, c = tris[t]
        if s == 0:
            orient[(a, b)] = 1
            orient[(b, c)] = 1
            orient[(c, a)] = 1
        else:
            orient[(b, a)] = 1
            orient[(c, b)] = 1
            orient[(a, c)] = 1
    return True, orient


def verify_orientation(n, adj, orient):
    """独立校验器：只读定向，检查每个顶点是否落在某个有向三角形上."""
    def has(u, v):
        return orient.get((u, v), 0) == 1
    bad = []
    for v in range(n):
        found = False
        for u in range(n):
            if u == v or not has(v, u):
                continue
            for w in range(n):
                if w == v or w == u:
                    continue
                if has(u, w) and has(w, v):
                    found = True
                    break
            if found:
                break
        if not found:
            bad.append(v)
    return {"ok": not bad, "uncovered": bad}


# ---------------- 判定路 (i): 三角形相关边上的 2^m 定向穷举 ----------------
def decide_brute(n, adj, cap=14):
    tris = tri_list(n, adj)
    E = set()
    for (a, b, c) in tris:
        E.update([(a, b), (b, c), (a, c)])
    E = sorted(E)
    if len(E) > cap:
        return None
    idx = {e: i for i, e in enumerate(E)}
    for mask in range(1 << len(E)):
        cov = [False] * n
        for (a, b, c) in tris:
            dab = (mask >> idx[(a, b)]) & 1
            dbc = (mask >> idx[(b, c)]) & 1
            dca = (mask >> idx[(a, c)]) & 1
            if (dab and dbc and not dca) or ((not dab) and (not dbc) and dca):
                cov[a] = cov[b] = cov[c] = True
        if all(cov):
            return True
    return False


# ---------------- 逐块跑 ----------------
def run_block(n, k, graphs, use_brute=False, cap=14, exhaustive=True, tl=20.0):
    t = time.time()
    sup = ref = und = 0
    verified = 0
    brute_n = agree = 0
    cexs = []
    for g in graphs:
        ok, orient = decide_csp(n, g, time_limit=tl)
        if ok is None:
            und += 1
            continue
        if ok:
            sup += 1
            vres = verify_orientation(n, g, orient)
            if vres["ok"]:
                verified += 1
            else:
                und += 1
                sup -= 1
        else:
            ref += 1
            cexs.append({"n": n, "k": k, "edges": [list(e) for e in edges_of(n, g)],
                         "why": "CSP 完备 DFS 无解：不存在覆盖全部顶点的三角形族+一致循环定向"})
        if use_brute:
            b = decide_brute(n, g, cap=cap)
            if b is not None:
                brute_n += 1
                if b == ok:
                    agree += 1
    return {"n": n, "k": k, "graphs": len(graphs), "supports": sup, "supports_verified": verified,
            "refutes": ref, "undecided": und, "counterexamples": cexs,
            "brute_checked": brute_n, "brute_agree": agree,
            "exhaustive": exhaustive, "seconds": round(time.time() - t, 3)}


def family_Gk(k):
    """b-proof-000006 的 G_k：|A|=k-1, |B|=k, 全部 A-B 边 + B 上完美匹配 (n=2k-1).
    与 b-proof-000009 的 n=4m-1,k=2m 族在 m=k/2 时是同一张图。"""
    n = 2 * k - 1
    adj = [0] * n
    A = list(range(k - 1))
    B = list(range(k - 1, 2 * k - 1))
    for a in A:
        for b in B:
            adj[a] |= 1 << b
            adj[b] |= 1 << a
    for j in range(0, k, 2):
        x, y = B[j], B[j + 1]
        adj[x] |= 1 << y
        adj[y] |= 1 << x
    return n, adj


def main():
    out = {"cases": [], "families": [], "notes": []}

    def emit(o):
        print("PROGRESS: " + json.dumps(o, ensure_ascii=False), flush=True)

    # ---- n=6, n=9: 中间带（与 nk 奇偶）----
    for n in (6, 9):
        band = [k for k in range(1, n) if 2 * k > n and k < math.ceil(2 * n / 3)]
        fea = [k for k in band if (n * k) % 2 == 0]
        note = ("中间带无整数 k" if not band else
                "中间带 k 的 n*k 为奇数 => k-正则图不存在" if not fea else "nonempty")
        out["notes"].append({"n": n, "band": band, "feasible": fea, "note": note})
        emit({"n": n, "band": band, "feasible": fea, "note": note})

    # ---- n=7,8: 中间带唯一 k = n-3 => 补图是 2-正则，穷举（全部循环型）----
    for n in (7, 8):
        for k in [k for k in range(1, n) if 2 * k > n and k < math.ceil(2 * n / 3)]:
            if (n * k) % 2:
                continue
            graphs = []
            types = []
            for part, F in two_regular_reps(n):
                g = complement(n, F)
                if all(d == k for d in degrees(n, g)) and connected(n, g) and bridgeless(n, g):
                    graphs.append(g)
                    types.append(list(part))
            res = run_block(n, k, graphs, use_brute=True, exhaustive=True)
            res["generation"] = "exhaustive: complement of all 2-regular graphs (one per cycle type)"
            res["cycle_types"] = types
            out["cases"].append(res)
            emit({"n": n, "k": k, "graphs": len(graphs), "supports": res["supports"],
                  "refutes": res["refutes"], "undecided": res["undecided"],
                  "brute_checked": res["brute_checked"], "brute_agree": res["brute_agree"],
                  "seconds": res["seconds"]})

    # ---- n=10, k=6: 补图是 3-正则 => 全枚举立方图（WLOG 0~{1,2,3}）再取补，穷举 ----
    n, k = 10, 6
    t_gen = time.time()
    cubics_lab = gen_regular_all(n, 3)
    cubics = dedupe(n, cubics_lab)
    cub_conn = [g for g in cubics if connected(n, g)]
    gen_sec = round(time.time() - t_gen, 3)
    graphs = []
    drop_disc = drop_bridge = 0
    for H in cubics:
        g = complement(n, H)
        if not connected(n, g):
            drop_disc += 1
            continue
        if not bridgeless(n, g):
            drop_bridge += 1
            continue
        graphs.append(g)
    res = run_block(n, k, graphs, use_brute=False, exhaustive=True)
    res["generation"] = ("exhaustive: complement of ALL 3-regular graphs on 10 vertices "
                         "(WLOG 0~{1,2,3} + degree backtracking + WL/iso dedup)")
    res["validation"] = {"cubic_labeled_wlog": len(cubics_lab),
                         "cubic_iso_classes": len(cubics),
                         "cubic_connected": len(cub_conn),
                         "cubic_connected_known_19": 19,
                         "gen_sec": gen_sec,
                         "dropped_disconnected": drop_disc,
                         "dropped_bridge": drop_bridge}
    out["cases"].append(res)
    emit({"n": n, "k": k, "graphs": len(graphs), "supports": res["supports"],
          "refutes": res["refutes"], "undecided": res["undecided"],
          "cubic_iso_classes": len(cubics), "cubic_connected": len(cub_conn),
          "gen_sec": gen_sec, "seconds": res["seconds"]})

    # ---- n=12, k=7: 抽样（非穷举；4-正则补图的去同构全枚举在本次预算内不可行）----
    n, k = 12, 7
    rng = random.Random(20261210)
    samp = []
    buckets = {}
    tries = 0
    target = 300
    while len(samp) < target and tries < 80000:
        tries += 1
        g = random_k_regular(n, k, rng)
        if g is None:
            continue
        if not connected(n, g) or not bridgeless(n, g):
            continue
        key = wl_key(n, g)
        b = buckets.setdefault(key, [])
        if any(iso(n, g, r) for r in b):
            continue
        b.append(g)
        samp.append(g)
    res = run_block(n, k, samp, use_brute=False, exhaustive=False)
    res["generation"] = ("sampled (NOT exhaustive): random 7-regular via configuration model, "
                         "filtered connected+bridgeless, iso-deduped; accepted=%d tries=%d"
                         % (len(samp), tries))
    out["cases"].append(res)
    emit({"n": n, "k": k, "graphs": len(samp), "supports": res["supports"],
          "refutes": res["refutes"], "undecided": res["undecided"], "seconds": res["seconds"],
          "note": "sampled, not exhaustive"})

    # ---- 已知族的 f 值核对：G_k (k=4,6,8) <=> b-proof-000009 族 m=k/2 ----
    for kk in (4, 6, 8):
        nn, adj = family_Gk(kk)
        dec, orient = decide_csp(nn, adj, time_limit=60.0)
        ver = verify_orientation(nn, adj, orient) if dec else None
        fam = {"k": kk, "n": nn, "connected": connected(nn, adj),
               "bridgeless": bridgeless(nn, adj),
               "regular": all(d == kk for d in degrees(nn, adj)),
               "middle_band": (2 * kk > nn and kk < math.ceil(2 * nn / 3)),
               "f_equals_3": (dec is True), "decided": (dec is not None),
               "verified": ver}
        out["families"].append(fam)
        emit({"family": "G_k", "n": nn, "k": kk, "middle_band": fam["middle_band"],
              "f_equals_3": fam["f_equals_3"], "decided": fam["decided"]})

    # ---- 汇总 ----
    total_ref = sum(c["refutes"] for c in out["cases"])
    total_und = sum(c["undecided"] for c in out["cases"])
    ex_cases = [c for c in out["cases"] if c["exhaustive"]]
    bad_cov = [{"n": c["n"], "k": c["k"], "graphs": c["graphs"]}
               for c in ex_cases if c["graphs"] == 0]
    fam_ok = all(f["f_equals_3"] for f in out["families"])
    fam_und = [f for f in out["families"] if not f["decided"]]
    if total_ref > 0:
        result = "refutes"
        cex = None
        for c in out["cases"]:
            if c["refutes"] > 0:
                cex = c["counterexamples"][0]
                break
    elif total_und > 0 or bad_cov or not fam_ok:
        result = "inconclusive"
        cex = None
    else:
        result = "supports"
        cex = None
    out["totals"] = {"refutes": total_ref, "undecided": total_und,
                     "exhaustive_empty_coverage": bad_cov,
                     "families_f3": fam_ok,
                     "families_undecided": [{"n": f["n"], "k": f["k"]} for f in fam_und],
                     "exhaustive_graphs_total": sum(c["graphs"] for c in ex_cases),
                     "sampled_graphs_total": sum(c["graphs"] for c in out["cases"]
                                                 if not c["exhaustive"])}
    wall = round(time.time() - T0, 3)
    payload = {
        "result": result,
        "bound": {
            "exhaustive_cases": [{"n": c["n"], "k": c["k"], "graphs": c["graphs"]}
                                 for c in ex_cases],
            "sampled_cases": [{"n": c["n"], "k": c["k"], "graphs": c["graphs"]}
                              for c in out["cases"] if not c["exhaustive"]],
            "n_max_exhaustive": max([c["n"] for c in ex_cases]) if ex_cases else None,
            "n_max_overall": 12,
            "note": "n=6 与 n=9 中间带空/无可行 k；n=7,8,10 穷举；n=12,k=7 只是抽样（非穷举）"
        },
        "strategy": ("图枚举: n=7,8 用全部 2-正则补图(循环型=同构类，完备); n=10,k=6 用 10 顶点"
                     "三正则全枚举(WLOG 0~{1,2,3}+剩余度回溯+WL/显式同构去重)取补(与 6-正则一一对应); "
                     "n=12,k=7 用配置模型 + iso 去重抽样. 判定: (ii) 三角形族覆盖 V + 循环定向奇偶一致"
                     "的完备 DFS, 与 (i) 三角形相关边上 2^m 定向穷举(m<=14)互相校验; 每个判 True 的图"
                     "另给显式定向并由独立校验器复核覆盖"),
        "scaling": {("n%d_k%d" % (c["n"], c["k"])): {"graphs": c["graphs"],
                                                    "seconds": c["seconds"]}
                    for c in out["cases"]},
        "wall_sec": wall,
        "data": out,
    }
    if cex is not None:
        payload["counterexample"] = cex
    print("REPRO_RESULT: " + json.dumps(payload, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
