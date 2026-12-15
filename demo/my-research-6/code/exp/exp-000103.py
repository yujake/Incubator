#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""中间带主命题 n<=12 穷举判定（第二版；exp:000110 的生成器被查出漏图，本版重写）

判定对象：简单图 G，连通、无桥、k-正则，n 个顶点，n<=12，
k 满足【n 偶：k >= n/2+1；n 奇：k >= (n+3)/2】且 k <= n-1（k 取遍带内全部整数）。
判定问题 Q(G)：是否存在 E(G) 的定向，使每个顶点都落在某个长度 3 的有向圈上。

== 判据的等价改写（本脚本的搜索核心） ==
G 中长度 3 的有向圈 <=> G 的某个三角形取「循环定向」（三角形三个顶点上的有向 3 圈）。
  (=>) 若定向 sigma 使每点落在某有向三角形上：取 S = {在 sigma 下循环定向的三角形}，S 覆盖 V；
       S 中每个三角形的定向都由同一个 sigma 诱导，故任意两个共享一条边 e 的 T1,T2 在 e 上方向相同。
  (<=) 给定覆盖 V 的三角形族 S 与每个 T in S 的一个循环定向，且共享边方向一致：
       把这些三角形上的边按各自定向定下（共享边一致性保证无冲突），其余边任意定向；
       于是每个顶点都在某个循环定向的三角形上，即落在某个长度 3 的有向圈上。
  ⇒ 判定 = 「选一个覆盖 V 的三角形子族 + 给每个选中的三角形一个循环奇偶」。(充分必要)

记 p(T,e) = 1 当且仅当 T=(a<b<c) 在奇偶 o=0（a->b->c->a）下 e 的方向是「大->小」。
  p((a,b,c),(a,b))=0, p(,(b,c))=0, p(,(a,c))=1。
定向 e（e 被 T1,T2 共享）在奇偶 o 下是「大->小」当且仅当 o XOR p(T,e) = 1。
故共享边一致性 <=> o_{T1} XOR o_{T2} = p(T1,e) XOR p(T2,e) —— 纯 XOR（GF(2) 线性）约束。
覆盖要求 <=> 每个顶点 v 有一条「至少一个含 v 的三角形被选中」的 OR 子句。
合起来是 CNF：nv = 2*|triangles| 个变量（2t = 「选 t」，2t+1 = 「t 的奇偶」），
  - 每点一条覆盖子句；
  - 每对共享边的 (T1,T2) 两条 XOR 条件子句（仅当两者都选中时生效）。
用 DPLL（单元传播 + 最短路子句分支）求解。可满足 ⇒ 取 S 与 o，独立复核（把全部边定向后逐点查有向 3 圈）；
不可满足 ⇒ 该图不存在这样的定向（判据等价，故这是「不存在」的完整证明）。

== 图枚举（不漏不重） ==
目标是 k-正则；但带内的 k 使补图度 d = n-1-k 很小（本带内 d <= 4）。
补图取值是双射 ⇒ 枚举 d-正则图 H 再取补即得全部 k-正则图 G（每个同构类各一次）。
gen_regular_up_to_iso(n,d)：逐点构造。加第 i 个点时，选它在前 i 个点中的邻域 S（|S| <= d）——
  这正是「每条边在它的较大端点处被决定」的唯一分解 ⇒ 每张标号图恰好被构造一次。
  可行性剪枝（残度 r_j = d - deg(j) 需由后 n-1-i 个顶点补齐）：
    r_j <= n-1-i（每点剩余槽位）、sum r_j <= d*(n-1-i)、d*(n-1-i) - sum r_j 为偶数
    （后段内部的边数 = 该差的一半，必须是非负整数）—— 这些都是必要条件，剪掉不影响完备性。
  去重：每层用 WL 细化哈希分桶 + 显式同构判定，把同构的中间图并成一个代表。
  完备性：任何 d-正则图 G 的前 i 点诱导子图同构于某层代表 H'，G 的第 i 点的邻域经同一同构映到 H' 上
  的某个 S，而我们对 H' 枚举了所有 S ⇒ G 的第 i+1 前缀被构造出来 ⇒ 归纳得 level_n 含 G 的同构类。
  每层只留一个代表 ⇒ 不漏不重（每个同构类恰一个）。

自检：生成器的「连通 d-正则图个数」与已知计数（A002851 连通 3-正则 n=4,6,8,10,12：1,2,5,19,85；
A006820 连通 4-正则 n=5..12：1,1,2,6,16,59,265,1544）逐档对照；对不上 ⇒ result=inconclusive 并打印差异。
另外：|E| <= 16 的图用 2^|E| 暴力定向交叉核对 CNF 判定；n <= 8 的图另用「精确枚举三角形覆盖」的
第二套搜索（min_certificate）交叉核对。
"""
import itertools, json, sys, time


def pc(x):
    return bin(x).count('1')


def edges_of(n, adj):
    return [(u, v) for u in range(n) for v in range(u + 1, n) if (adj[u] >> v) & 1]


def is_connected(n, adj):
    if n <= 0:
        return False
    vis = [False] * n
    vis[0] = True
    stack = [0]
    c = 1
    while stack:
        u = stack.pop()
        m = adj[u]
        for v in range(n):
            if ((m >> v) & 1) and not vis[v]:
                vis[v] = True
                c += 1
                stack.append(v)
    return c == n


def has_bridge(n, adj):
    if n <= 1:
        return False
    for (a, b) in edges_of(n, adj):
        adj2 = list(adj)
        adj2[a] &= ~(1 << b)
        adj2[b] &= ~(1 << a)
        if not is_connected(n, adj2):
            return True
    return False


def complement(n, adj):
    full = (1 << n) - 1
    return [full & ~adj[u] & ~(1 << u) for u in range(n)]


def wl_hash(adj, n):
    col = [pc(adj[i]) for i in range(n)]
    for _ in range(2):
        sig = []
        for i in range(n):
            sig.append((col[i], tuple(sorted(col[j] for j in range(n) if (adj[i] >> j) & 1))))
        mp = {}
        for s in sig:
            mp.setdefault(s, len(mp))
        col = [mp[s] for s in sig]
    return (len(set(col)), tuple(sorted(col)))


def isomorphic(a, b):
    n = len(a)
    da = [pc(x) for x in a]
    db = [pc(x) for x in b]
    if sorted(da) != sorted(db):
        return False
    order = sorted(range(n), key=lambda i: -da[i])
    cand = {i: [j for j in range(n) if db[j] == da[i]] for i in order}
    mapping = {}
    used = set()

    def bt(k):
        if k == n:
            return True
        i = order[k]
        for j in cand[i]:
            if j in used:
                continue
            ok = True
            for ii, jj in mapping.items():
                if ((a[i] >> ii) & 1) != ((b[j] >> jj) & 1):
                    ok = False
                    break
            if ok:
                mapping[i] = j
                used.add(j)
                if bt(k + 1):
                    return True
                del mapping[i]
                used.discard(j)
        return False

    return bt(0)


def subsets_up_to(cand, size):
    yield ()
    for s in range(1, min(size, len(cand)) + 1):
        for comb in itertools.combinations(cand, s):
            yield comb


def gen_regular_up_to_iso(n, d):
    """全部 d-正则简单图（n 点，按同构去重，每个同构类一个代表）。"""
    if (n * d) % 2:
        return []
    reps = [(0,)]
    for i in range(1, n):
        fut = n - 1 - i
        buckets = {}
        out = []
        for g in reps:
            deg = [pc(x) for x in g]
            cand = [j for j in range(i) if deg[j] < d]
            for S in subsets_up_to(cand, d):
                s = len(S)
                if d - s > fut:
                    continue
                adjn = list(g)
                mask = 0
                for j in S:
                    adjn[j] |= (1 << i)
                    mask |= (1 << j)
                adjn.append(mask)
                res = [d - pc(adjn[j]) for j in range(i + 1)]
                if max(res) > fut:
                    continue
                sr = sum(res)
                if sr > d * fut:
                    continue
                if (d * fut - sr) % 2:
                    continue
                h = wl_hash(adjn, i + 1)
                b = buckets.setdefault(h, [])
                dup = False
                for x in b:
                    if isomorphic(adjn, x):
                        dup = True
                        break
                if dup:
                    continue
                b.append(adjn)
                out.append(tuple(adjn))
        reps = out
    return reps


# ---------------------------------------------------------------- 三角形 / CNF

def triangles_of(n, adj):
    tris = []
    for a in range(n):
        for b in range(a + 1, n):
            if not ((adj[a] >> b) & 1):
                continue
            common = adj[a] & adj[b]
            for c in range(b + 1, n):
                if (common >> c) & 1:
                    tris.append((a, b, c))
    return tris


def tri_parity(tri, e):
    a, b, c = tri
    u, v = e
    if (u, v) == (a, b) or (u, v) == (b, c):
        return 0
    return 1


def build_cnf(n, tris):
    emap = {}
    for t, (a, b, c) in enumerate(tris):
        for e in ((a, b), (b, c), (a, c)):
            emap.setdefault(e, []).append(t)
    clauses = []
    for v in range(n):
        clauses.append([2 * t + 1 for t in range(len(tris)) if v in tris[t]])
    for e, lst in emap.items():
        for i in range(len(lst)):
            for j in range(i + 1, len(lst)):
                t1, t2 = lst[i], lst[j]
                c = tri_parity(tris[t1], e) ^ tri_parity(tris[t2], e)
                s1, o1, s2, o2 = 2 * t1 + 1, 2 * t1 + 2, 2 * t2 + 1, 2 * t2 + 2
                if c == 0:
                    clauses.append([-s1, -s2, -o1, o2])
                    clauses.append([-s1, -s2, o1, -o2])
                else:
                    clauses.append([-s1, -s2, -o1, -o2])
                    clauses.append([-s1, -s2, o1, o2])
    return clauses


def dpll(nv, clauses):
    def value(lit, a):
        v = abs(lit) - 1
        if v not in a:
            return None
        return a[v] if lit > 0 else (not a[v])

    def propagate(a):
        while True:
            changed = False
            for cl in clauses:
                sat = False
                un = []
                for lit in cl:
                    t = value(lit, a)
                    if t is True:
                        sat = True
                        break
                    if t is None:
                        un.append(lit)
                if sat:
                    continue
                if not un:
                    return None
                if len(un) == 1:
                    a[abs(un[0]) - 1] = (un[0] > 0)
                    changed = True
            if not changed:
                return a

    def rec(a):
        a = propagate(dict(a))
        if a is None:
            return None
        best = None
        for cl in clauses:
            sat = False
            un = []
            for lit in cl:
                t = value(lit, a)
                if t is True:
                    sat = True
                    break
                if t is None:
                    un.append(lit)
            if sat:
                continue
            if not un:
                return None
            if best is None or len(un) < len(best):
                best = un
        if best is None:
            return a
        for val in (True, False):
            b = dict(a)
            b[abs(best[0]) - 1] = val
            r = rec(b)
            if r is not None:
                return r
        return None

    return rec({})


def dirs_from_sel(tris, sel):
    dirs = {}
    conflict = None
    for (t, o) in sel:
        a, b, c = tris[t]
        es = [(a, b), (b, c), (c, a)] if not o else [(a, c), (c, b), (b, a)]
        for (u, v) in es:
            key = (min(u, v), max(u, v))
            if key in dirs and dirs[key] != (u, v):
                conflict = key
            dirs[key] = (u, v)
    return dirs, conflict


def check_full_orientation(n, dirs):
    """dirs: {(min,max): (u,v)} 覆盖全部边。逐点查有向 3 圈。"""
    out = [[] for _ in range(n)]
    for (u, v) in dirs.values():
        out[u].append(v)
    outset = [set(x) for x in out]
    for v in range(n):
        ok = False
        for u in out[v]:
            for w in out[u]:
                if v in outset[w]:
                    ok = True
                    break
            if ok:
                break
        if not ok:
            return False, v
    return True, None


def full_orientation_from_sel(n, adj, tris, sel):
    dirs, conflict = dirs_from_sel(tris, sel)
    if conflict is not None:
        return None, conflict
    for (u, v) in edges_of(n, adj):
        if (u, v) not in dirs:
            dirs[(u, v)] = (u, v)
    return dirs, None


def min_certificate(n, tris):
    """精确找「最少三角形」的可行证书（独立于 DPLL 的第二套搜索）。找不到返回 None。"""
    m = len(tris)
    emap = {}
    for t, (a, b, c) in enumerate(tris):
        for e in ((a, b), (b, c), (a, c)):
            emap.setdefault(e, []).append(t)
    pairs = {}
    for e, lst in emap.items():
        for i in range(len(lst)):
            for j in range(i + 1, len(lst)):
                t1, t2 = lst[i], lst[j]
                pairs[(t1, t2)] = tri_parity(tris[t1], e) ^ tri_parity(tris[t2], e)
    cover = [[t for t in range(m) if v in tris[t]] for v in range(n)]
    if any(len(c) == 0 for c in cover):
        return None

    def consistent(sel):
        idx = {t: i for i, t in enumerate(sel)}
        k = len(sel)
        vals = [None] * k
        adjm = [[] for _ in range(k)]
        for i in range(k):
            for j in range(i + 1, k):
                key = (min(sel[i], sel[j]), max(sel[i], sel[j]))
                if key in pairs:
                    p = pairs[key]
                    adjm[i].append((j, p))
                    adjm[j].append((i, p))
        for s in range(k):
            if vals[s] is None:
                vals[s] = 0
                stack = [s]
                while stack:
                    i = stack.pop()
                    for (j, p) in adjm[i]:
                        exp = vals[i] ^ p
                        if vals[j] is None:
                            vals[j] = exp
                            stack.append(j)
                        elif vals[j] != exp:
                            return None
        return vals

    for size in range(1, m + 1):
        found = []

        def dfs(sel):
            if len(sel) == size:
                cov = set()
                for t in sel:
                    cov.update(tris[t])
                if len(cov) == n:
                    vv = consistent(sel)
                    if vv is not None:
                        found.append((list(sel), vv))
                        return True
                return False
            cov = set()
            for t in sel:
                cov.update(tris[t])
            unc = [v for v in range(n) if v not in cov]
            if not unc:
                return False
            v = min(unc, key=lambda x: len(cover[x]))
            for t in cover[v]:
                if t in sel:
                    continue
                if len(sel) + 1 > size:
                    continue
                if consistent(sel + [t]) is None:
                    continue
                if dfs(sel + [t]):
                    return True
            return False

        if dfs([]):
            sel, vals = found[0]
            return [(sel[i], bool(vals[i])) for i in range(len(sel))]
    return None


def brute_orientable(n, adj):
    edges = edges_of(n, adj)
    m = len(edges)
    if m > 16:
        return None
    for mask in range(1 << m):
        dirs = {}
        for i, (u, v) in enumerate(edges):
            dirs[(u, v)] = (u, v) if ((mask >> i) & 1) else (v, u)
        ok, _ = check_full_orientation(n, dirs)
        if ok:
            return True
    return False


# ---------------------------------------------------------------- 阈值读数

def band_ok(n, k):
    if k < 1 or k > n - 1:
        return False
    if (n * k) % 2:
        return False
    if n % 2 == 0:
        return k >= n // 2 + 1
    return k >= (n + 3) // 2


def band_threshold(n):
    """带的下界（整数）：n 偶 n/2+1；n 奇 (n+3)/2。"""
    return (n // 2 + 1) if n % 2 == 0 else ((n + 3) // 2)


def threshold_readings():
    rows = []
    for k in range(3, 8):
        n = 2 * k - 1
        thr = band_threshold(n)
        rows.append({"family": "G_k (n=2k-1)", "n": n, "k": k,
                     "real_thr_n_over_2_plus_1": n / 2.0 + 1,
                     "int_thr": thr, "k_minus_thr": k - thr, "in_band": band_ok(n, k)})
    for m in range(2, 6):
        n = 4 * m - 1
        k = 2 * m
        thr = band_threshold(n)
        rows.append({"family": "n=4m-1, k=2m", "n": n, "k": k,
                     "real_thr_n_over_2_plus_1": n / 2.0 + 1,
                     "int_thr": thr, "k_minus_thr": k - thr, "in_band": band_ok(n, k)})
    return rows


KNOWN_CONNECTED = {
    (2, 3): 1, (2, 4): 1, (2, 5): 1, (2, 6): 1, (2, 7): 1, (2, 8): 1, (2, 9): 1, (2, 10): 1, (2, 11): 1, (2, 12): 1,
    (3, 4): 1, (3, 6): 2, (3, 8): 5, (3, 10): 19, (3, 12): 85,
    (4, 5): 1, (4, 6): 1, (4, 7): 2, (4, 8): 6, (4, 9): 16, (4, 10): 59, (4, 11): 265, (4, 12): 1544,
}


def main():
    t_all = time.time()
    rows = []
    samples = []
    nonorient = []
    selfcheck = []
    cross = {"brute_checked": 0, "brute_agree": 0, "brute_disagree": [],
             "mincert_checked": 0, "mincert_agree": 0, "mincert_disagree": []}
    verify_fail = []
    cache = {}
    for n in range(3, 13):
        for k in range(1, n):
            if k < band_threshold(n):
                continue
            if k > n - 1:
                continue
            t0 = time.time()
            d = n - 1 - k
            if (n * k) % 2:
                rows.append({"n": n, "k": k, "d": d, "exists": False,
                             "k_regular_total": 0, "connected": 0, "bridgeless": 0,
                             "orientable": 0, "non_orientable": 0, "sec": 0.0,
                             "note": "n*k 奇数 ⇒ 不存在 k-正则图"})
                print("PROGRESS: " + json.dumps(rows[-1], ensure_ascii=False), flush=True)
                continue
            if (n, d) not in cache:
                t1 = time.time()
                base = gen_regular_up_to_iso(n, d)
                cache[(n, d)] = base
                conn = [h for h in base if is_connected(n, h)]
                key = (d, n)
                if key in KNOWN_CONNECTED:
                    selfcheck.append({"d": d, "n": n, "got_connected": len(conn),
                                      "known_connected": KNOWN_CONNECTED[key],
                                      "match": len(conn) == KNOWN_CONNECTED[key]})
                print("[gen] n=%d d=%d -> %d 个 d-正则图（连通 %d），%.1fs"
                      % (n, d, len(base), len(conn), time.time() - t1), flush=True)
            base = cache[(n, d)]
            n_tot = len(base)
            n_conn = 0
            n_bf = 0
            n_ori = 0
            n_non = 0
            for h in base:
                g = complement(n, h)
                if not is_connected(n, g):
                    continue
                n_conn += 1
                if has_bridge(n, g):
                    continue
                n_bf += 1
                tris = triangles_of(n, g)
                clauses = build_cnf(n, tris)
                a = dpll(2 * len(tris), clauses)
                if a is None:
                    nonorient.append({"n": n, "k": k, "edges": edges_of(n, g),
                                      "n_triangles": len(tris),
                                      "triangles": [list(t) for t in tris]})
                    n_non += 1
                    continue
                sel = [(t, bool(a.get(2 * t + 1, False))) for t in range(len(tris)) if a.get(2 * t, False)]
                dirs, conflict = full_orientation_from_sel(n, g, tris, sel)
                if conflict is not None:
                    verify_fail.append({"n": n, "k": k, "why": "证书共享边冲突 %s" % (conflict,)})
                    continue
                ok, badv = check_full_orientation(n, dirs)
                if not ok:
                    verify_fail.append({"n": n, "k": k, "why": "顶点 %s 不在任何有向 3 圈上" % badv})
                    continue
                n_ori += 1
                bf = brute_orientable(n, g)
                if bf is not None:
                    cross["brute_checked"] += 1
                    if bf is True:
                        cross["brute_agree"] += 1
                    else:
                        cross["brute_disagree"].append({"n": n, "k": k, "edges": edges_of(n, g)})
                if n <= 8:
                    mc = min_certificate(n, tris)
                    cross["mincert_checked"] += 1
                    if mc is None:
                        cross["mincert_disagree"].append({"n": n, "k": k, "why": "min-cert 找不到，但 DPLL 说可满足"})
                    else:
                        cross["mincert_agree"] += 1
                        dirs2, cf2 = full_orientation_from_sel(n, g, tris, mc)
                        ok2, bv2 = check_full_orientation(n, dirs2)
                        table = [[u, v] for (u, v) in sorted(dirs2.values())]
                        samples.append({"n": n, "k": k, "edges": edges_of(n, g),
                                        "n_triangles": len(tris),
                                        "min_cert_size": len(mc),
                                        "min_cert": [[list(tris[t]), int(o)] for (t, o) in mc],
                                        "orientation_table": table,
                                        "independent_check_ok": bool(ok2)})
            sec = round(time.time() - t0, 3)
            row = {"n": n, "k": k, "d": d, "exists": True,
                   "k_regular_total": n_tot, "connected": n_conn, "bridgeless": n_bf,
                   "orientable": n_ori, "non_orientable": n_non, "sec": sec}
            rows.append(row)
            print("PROGRESS: " + json.dumps(row, ensure_ascii=False), flush=True)
    print("")
    print("===== ① 计数表（判定对象 = 连通、无桥、k-正则简单图，n<=12，k 在带内）=====")
    print("  n   k | 全部k-正则 | 连通 | 连通无桥 | 可定向覆盖 | 不可定向覆盖")
    for r in rows:
        print("%3d %3d | %10d | %4d | %8d | %10d | %12d"
              % (r["n"], r["k"], r["k_regular_total"], r["connected"],
                 r["bridgeless"], r["orientable"], r["non_orientable"]))
    tot_bf = sum(r["bridgeless"] for r in rows)
    tot_ori = sum(r["orientable"] for r in rows)
    tot_non = sum(r["non_orientable"] for r in rows)
    print("合计：连通无桥 %d 张；可定向覆盖 %d；不可定向覆盖 %d" % (tot_bf, tot_ori, tot_non))
    print("")
    print("===== 自检：生成器计数 vs 已知值（A002851 / A006820）=====")
    for s in selfcheck:
        print("  d=%d n=%2d | 生成连通数 %5d | 已知 %5d | %s"
              % (s["d"], s["n"], s["got_connected"], s["known_connected"],
                 "一致" if s["match"] else "不一致"))
    print("  暴力定向交叉核对（|E|<=16）：检查 %d 张，一致 %d，不一致 %d"
          % (cross["brute_checked"], cross["brute_agree"], len(cross["brute_disagree"])))
    print("  第二套搜索（min-cert 精确覆盖枚举，n<=8）：检查 %d 张，一致 %d，不一致 %d"
          % (cross["mincert_checked"], cross["mincert_agree"], len(cross["mincert_disagree"])))
    print("  证书独立复核失败：%d 例 %s" % (len(verify_fail), json.dumps(verify_fail, ensure_ascii=False)))
    print("")
    print("===== ③ n<=8 每张图的最小定向证书（交叉核对样本）=====")
    for s in samples:
        print("SAMPLE: " + json.dumps(s, ensure_ascii=False), flush=True)
    print("")
    print("===== ② 不可定向覆盖的图（若为空则本带内全可定向）=====")
    for c in nonorient:
        print("COUNTEREXAMPLE: " + json.dumps(c, ensure_ascii=False), flush=True)
    print("")
    print("===== 阈值数值关系（只读核对，不改结论）=====")
    thr_rows = threshold_readings()
    for r in thr_rows:
        print("THRESH: " + json.dumps(r, ensure_ascii=False))
    print("")
    result = "supports"
    reason = "全部带内 (n,k) 档的每一张连通无桥 k-正则图都可定向覆盖"
    bad_self = [s for s in selfcheck if not s["match"]]
    if tot_non > 0:
        result = "refutes"
        reason = "出现不可定向覆盖的图（见 COUNTEREXAMPLE）"
    elif bad_self or verify_fail or cross["brute_disagree"] or cross["mincert_disagree"]:
        result = "inconclusive"
        reason = "自检/交叉核对未全通过（生成器计数或两套判据不一致），不能给出正面结论"
    scaling = {}
    for r in rows:
        scaling["%d,%d" % (r["n"], r["k"])] = {"graphs": r["bridgeless"], "sec": r["sec"]}
    repro = {"result": result,
             "reason": reason,
             "bound": {"n_max": 12,
                       "k_band": "n 偶: n/2+1 <= k <= n-1; n 奇: (n+3)/2 <= k <= n-1（且 n*k 偶）",
                       "graphs_tested": tot_bf,
                       "orientable": tot_ori,
                       "non_orientable": tot_non},
             "strategy": "补图侧 d-正则图逐点构造 + 每层同构去重（d=n-1-k<=4）；定向判定 = 三角形覆盖 XOR-CNF 上的 DPLL",
             "scaling": scaling,
             "selfcheck_fail": bad_self}
    if tot_non > 0:
        c0 = nonorient[0]
        repro["counterexample"] = {"n": c0["n"], "k": c0["k"], "edges": c0["edges"],
                                  "n_triangles": c0["n_triangles"],
                                  "reason": "该图三角形覆盖 + 共享边 XOR 子系统不可满足（DPLL 穷尽搜索全空间返回 UNSAT；判据与「存在定向使每点落在有向 3 圈上」等价）",
                                  "triangles": c0["triangles"]}
    print("REPRO_RESULT: " + json.dumps(repro, ensure_ascii=False), flush=True)
    print("[total] %.1fs" % (time.time() - t_all), flush=True)


if __name__ == "__main__":
    main()
