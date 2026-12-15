#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
中间带主命题 · n<=12 穷举判定（E 号角色的数值实验脚本）

判定对象：简单图 G，连通、无桥、k-正则，n 个顶点，n <= 12，
          k 满足【n 偶：k >= n/2+1；n 奇：k >= (n+3)/2】且 k <= n-1。
判定问题 Q(G)：是否存在 E(G) 的一个定向，使每个顶点都落在某个长度 3 的有向圈上。

== 判据的等价改写（本脚本的搜索核心，为什么等价） ==
G 中长度 3 的有向圈 <=> G 的一个三角形取"循环定向"。
 (=>) 若定向 σ 使每点落在某有向三角形上：取 S = {在 σ 下循环定向的三角形}，
      S 覆盖 V；S 中每个三角形的定向都由同一个 σ 诱导，故任意两个共享一条边 e 的
      T1,T2 在 e 上诱导的方向相同（e 只有一条方向）。
 (<=) 给定覆盖 V 的三角形族 S 与每个 T in S 的一个循环定向，且共享边上方向一致：
      把这些三角形上的边按各自定向定下（一致性保证无冲突），其余边任意定向；
      于是每个顶点都在某个循环定向的三角形上，即落在某个长度 3 的有向圈上。
 故 Q(G) <=> 存在覆盖 V 的三角形族 S 与映射 o: S -> {0,1}（循环定向的奇偶），使
      任意共享边的 T1,T2 in S 满足 o(T1) xor o(T2) = c(T1,T2)，
      其中 c 由固定的顶点序算出（见 tri_edge_parity）。
  这是一个 CNF+XOR 可满足性问题（NOT 2^|E| 枚举定向；n=12,k=7 时 |E|=42，2^42 不可行）：
     变量 s_T（T 被选）与 o_T（T 的循环定向奇偶），T 取遍 G 的全部三角形；
     覆盖约束：  OR_{T ∋ v} s_T                                    （每个顶点 v 一条）
     共享边约束：(¬s_T1 ∨ ¬s_T2 ∨ (o_T1 xor o_T2 = c))              （每个共享边对两条子句）
  用带单元传播的 DPLL 判定；变量 <= 2*C(12,3) 但实际 <= 2*~40，n<=12 上瞬时。
  可满足时把 s_T=真 的三角形连同 o_T 取出，即得一个可复核的定向证书
  （脚本会再独立验一遍：证书的边无冲突、且每个顶点落在某个有向三角形上）。

== 图枚举（为什么不重不漏） ==
k 落在带内 => d = n-1-k <= n/2-2 <= 4，故枚举 d-正则图再取补图（补图运算在标号图上
是双射且保同构类，所以"补图去重后"就是 k-正则图的全部同构类）。
d-正则图（n <= 12, d <= 4）的枚举：逐顶点 i=0..n-1 选取 N(i) ∩ {i+1..n-1}（大小由
剩余度决定），并做两类剪枝：
  (1) 剩余度可行性：对自由顶点集 {i..n-1}，剩余度 r_j = d - deg(j) 必须 0 <= r_j <= m-1、
      sum r_j 为偶、sum r_j <= m(m-1)，并加一遍 Erdős–Gallai 必要条件（都只是必要判据，
      故不丢解）；
  (2) 签名类轨道剪枝：在选 N(i) 时，{i+1..n-1} 中"当前邻域完全相同"的顶点可以任意置换
      —— 此刻 {i..n-1} 内部还没有任何边，故这类置换是当前部分图的自同构且逐点固定
      0..i-1。于是把候选顶点按邻域分成的类里，"每类各取几个"的向量相同的所有选法都在
      同一轨道上，只保留字典序最小代表（每类取最小下标的若干个）。因为剪掉的是同构副本，
      每个同构类至少留一个代表，故不丢解，只会多（不会少）。
  末尾用 WL 精化指纹分桶 + 精确同构判定去重，保证每个同构类恰出现一次。

== 输出（REPRO_RESULT 协议） ==
 (1) 按 (n,k) 的计数表：k-正则图总数 / 连通 / 连通无桥 / 可定向覆盖 / 不可定向覆盖；
 (2) 若出现不可定向覆盖的图：边表 + 极小不可满足核（MUS，并穷举核上变量独立复核）；
 (3) n <= 8 的每张图给出最小（最少三角形）定向证书：三角形表 + 边定向表；
 (4) 两个已入库族（G_k 族 n=2k-1；n=4m-1, k=2m）与阈值 n/2+1 的数值关系逐行。
另：|E| <= 16 的图额外用 2^|E| 暴力定向枚举做独立交叉核对（判据实现的对照实验）。
"""

import itertools
import json
import time

# ------------------------------------------------------------------ 基本图工具

def popcount(x):
    return bin(x).count("1")


def edges_of(n, adj):
    return [(u, v) for u in range(n) for v in range(u + 1, n) if (adj[u] >> v) & 1]


def is_connected(n, adj):
    if n == 0:
        return True
    seen = 1
    stack = [0]
    cnt = 1
    while stack:
        u = stack.pop()
        nb = adj[u]
        while nb:
            b = nb & -nb
            v = b.bit_length() - 1
            nb ^= b
            if not (seen >> v) & 1:
                seen |= 1 << v
                cnt += 1
                stack.append(v)
    return cnt == n


def has_bridge(n, adj):
    """真 <=> G 有桥（Tarjan lowlink）。"""
    disc = [-1] * n
    low = [0] * n
    timer = [0]
    found = [False]

    def dfs(u, pe):
        disc[u] = low[u] = timer[0]
        timer[0] += 1
        nb = adj[u]
        while nb:
            b = nb & -nb
            v = b.bit_length() - 1
            nb ^= b
            if v == pe:
                continue
            if disc[v] == -1:
                dfs(v, u)
                if low[v] < low[u]:
                    low[u] = low[v]
                if low[v] > disc[u]:
                    found[0] = True
            else:
                if disc[v] < low[u]:
                    low[u] = disc[v]

    for s in range(n):
        if disc[s] == -1:
            dfs(s, -1)
    return found[0]


def wl_hash(n, adj):
    """1 维 Weisfeiler-Leman 精化的稳定标号（同构不变）。"""
    color = [popcount(adj[v]) for v in range(n)]
    while True:
        sig = []
        for v in range(n):
            nbs = []
            nb = adj[v]
            while nb:
                b = nb & -nb
                u = b.bit_length() - 1
                nb ^= b
                nbs.append(color[u])
            sig.append((color[v], tuple(sorted(nbs))))
        keys = sorted(set(sig))
        idx = {k: i for i, k in enumerate(keys)}
        nc = [idx[s] for s in sig]
        if nc == color:
            return tuple(color)
        color = nc


def isomorphic(n, g1, g2):
    h1 = wl_hash(n, g1)
    h2 = wl_hash(n, g2)
    if h1 != h2:
        return False
    c1, c2 = h1, h2
    cnt = {}
    for x in c1:
        cnt[x] = cnt.get(x, 0) + 1
    order = sorted(range(n), key=lambda v: (cnt[c1[v]], c1[v], v))
    mapping = [-1] * n
    used = [False] * n

    def bt(pos):
        if pos == n:
            return True
        v = order[pos]
        for w in range(n):
            if used[w] or c2[w] != c1[v]:
                continue
            ok = True
            for k in range(pos):
                u = order[k]
                if ((g1[v] >> u) & 1) != ((g2[w] >> mapping[u]) & 1):
                    ok = False
                    break
            if ok:
                mapping[v] = w
                used[w] = True
                if bt(pos + 1):
                    return True
                used[w] = False
                mapping[v] = -1
        return False

    return bt(0)


def dedup(n, graphs):
    buckets = {}
    out = []
    for g in graphs:
        h = wl_hash(n, g)
        b = buckets.setdefault(h, [])
        if any(isomorphic(n, g, g2) for g2 in b):
            continue
        b.append(g)
        out.append(g)
    return out


# ------------------------------------------------------------ d-正则图枚举

def gen_regular(n, d):
    """枚举全部 d-正则简单图（n 个标号顶点），带签名类轨道剪枝；返回标号图列表（可能有同构副本）。"""
    adj = [0] * n
    deg = [0] * n
    out = []

    def feasible(i):
        if i >= n:
            return True
        m = n - i
        rem = [d - deg[j] for j in range(i, n)]
        s = 0
        for r in rem:
            if r < 0 or r > m - 1:
                return False
            s += r
        if s % 2:
            return False
        if s > m * (m - 1):
            return False
        # Erdős–Gallai 必要条件（只作剪枝用）
        rs = sorted(rem, reverse=True)
        pref = 0
        for t in range(1, m + 1):
            pref += rs[t - 1]
            rest = sum(min(rs[u], t) for u in range(t, m))
            if pref > t * (t - 1) + rest:
                return False
        return True

    chosen = []

    def rec(i):
        if i == n:
            out.append(tuple(adj))
            return
        need = d - deg[i]
        if need < 0 or need > n - 1 - i:
            return
        classes = {}
        for j in range(i + 1, n):
            classes.setdefault(adj[j], []).append(j)
        cls = []
        for key in sorted(classes.keys()):
            lst = classes[key]
            if d - deg[lst[0]] > 0:
                cls.append(lst)
        m = len(cls)

        def comp(t, remaining):
            if t == m:
                if remaining != 0:
                    return
                for j in chosen:
                    adj[j] |= 1 << i
                    adj[i] |= 1 << j
                    deg[j] += 1
                deg[i] += len(chosen)
                if feasible(i + 1):
                    rec(i + 1)
                deg[i] -= len(chosen)
                for j in chosen:
                    adj[j] &= ~(1 << i)
                    adj[i] &= ~(1 << j)
                    deg[j] -= 1
                return
            later_cap = sum(len(cls[u]) for u in range(t + 1, m))
            cap = min(len(cls[t]), remaining)
            for a in range(cap + 1):
                if remaining - a > later_cap:
                    continue
                if a:
                    chosen.extend(cls[t][:a])
                comp(t + 1, remaining - a)
                if a:
                    del chosen[len(chosen) - a:]

        comp(0, need)

    if feasible(0):
        rec(0)
    return out


def complement_graphs(n, graphs):
    full = (1 << n) - 1
    res = []
    for g in graphs:
        cg = []
        for v in range(n):
            cg.append(full & ~g[v] & ~(1 << v))
        res.append(tuple(cg))
    return res


# ------------------------------------------------------------ 三角形 / 约束

def triangles_of(n, adj):
    tris = []
    for a in range(n):
        na = adj[a]
        for b in range(a + 1, n):
            if not (na >> b) & 1:
                continue
            common = adj[a] & adj[b]
            for c in range(b + 1, n):
                if (common >> c) & 1:
                    tris.append((a, b, c))
    return tris


def tri_edge_parity(tri, e):
    """三角形 tri=(a<b<c) 在奇偶 o=0（a->b->c->a）下，边 e 的方向是否与「小数->大数」相反。"""
    a, b, c = tri
    u, v = e
    if (u, v) == (a, b) or (u, v) == (b, c):
        return 0
    return 1  # e == (a,c)：o=0 时方向是 c->a


def shared_constraints(tris):
    emap = {}
    for t, tri in enumerate(tris):
        a, b, c = tri
        for e in ((a, b), (b, c), (a, c)):
            emap.setdefault(e, []).append(t)
    cons = []
    for e, lst in emap.items():
        for i in range(len(lst)):
            for j in range(i + 1, len(lst)):
                t1, t2 = lst[i], lst[j]
                c = tri_edge_parity(tris[t1], e) ^ tri_edge_parity(tris[t2], e)
                cons.append((t1, t2, c))
    return cons, emap


def dpll(nv, clauses):
    """朴素 DPLL + 单元传播。变量 1..nv（DIMACS 风格）。返回赋值 dict 或 None。"""
    def propagate(assign):
        changed = True
        while changed:
            changed = False
            for cl in clauses:
                sat = False
                cnt = 0
                unass = 0
                for lit in cl:
                    v = (lit - 1) if lit > 0 else (-lit - 1)
                    if v in assign:
                        if assign[v] == (lit > 0):
                            sat = True
                            break
                    else:
                        cnt += 1
                        unass = lit
                if sat:
                    continue
                if cnt == 0:
                    return None
                if cnt == 1:
                    assign[abs(unass) - 1] = (unass > 0)
                    changed = True
        return assign

    def rec(assign):
        assign = propagate(dict(assign))
        if assign is None:
            return None
        best = None
        for cl in clauses:
            ok = False
            free = []
            for lit in cl:
                v = abs(lit) - 1
                if v in assign:
                    if assign[v] == (lit > 0):
                        ok = True
                        break
                else:
                    free.append(lit)
            if ok:
                continue
            if not free:
                return None
            if best is None or len(free) < len(best):
                best = free
        if best is None:
            return assign
        lit = best[0]
        for val in (True, False):
            a2 = dict(assign)
            a2[abs(lit) - 1] = val
            r = rec(a2)
            if r is not None:
                return r
        return None

    return rec({})


def build_instance(n, adj):
    tris = triangles_of(n, adj)
    ntri = len(tris)
    cons, emap = shared_constraints(tris)
    clauses = []
    missing = None
    for v in range(n):
        cl = [2 * t + 1 for t in range(ntri) if v in tris[t]]
        if not cl:
            missing = v
        clauses.append(cl)
    for (t1, t2, c) in cons:
        s1, o1 = 2 * t1 + 1, 2 * t1 + 2
        s2, o2 = 2 * t2 + 1, 2 * t2 + 2
        if c == 0:
            clauses.append([-s1, -s2, -o1, o2])
            clauses.append([-s1, -s2, o1, -o2])
        else:
            clauses.append([-s1, -s2, -o1, -o2])
            clauses.append([-s1, -s2, o1, o2])
    return tris, cons, emap, clauses, missing


def cert_from_assignment(tris, asg):
    # 键口径对齐 dpll：dpll 用 v = |lit| - 1 作 assign 的键，
    # 所以 s_t（文字 2t+1）的键是 2t，o_t（文字 2t+2）的键是 2t+1。
    # 旧版写 2t+1 / 2t+2 是错位一格 —— 这是 exp:000109 自检报「共享边方向冲突」的根因。
    sel = []
    for t in range(len(tris)):
        if asg.get(2 * t, False):
            sel.append((t, bool(asg.get(2 * t + 1, False))))
    return sel


def directed_edges(tris, sel):
    dirs = []
    for t, o in sel:
        a, b, c = tris[t]
        if not o:
            dirs += [(a, b), (b, c), (c, a)]
        else:
            dirs += [(a, c), (c, b), (b, a)]
    return dirs


def verify_certificate(n, adj, tris, sel):
    """独立复核：证书边不冲突，且每个顶点落在某个有向三角形上。返回 (ok, note)。"""
    seen = {}
    for t, o in sel:
        a, b, c = tris[t]
        if not o:
            es = [(a, b), (b, c), (c, a)]
        else:
            es = [(a, c), (c, b), (b, a)]
        for (u, v) in es:
            key = (min(u, v), max(u, v))
            if key in seen:
                if seen[key] != (u, v):
                    return False, "共享边方向冲突 %s" % (key,)
            else:
                seen[key] = (u, v)
            if not ((adj[u] >> v) & 1):
                return False, "证书用了非边 %s" % (key,)
    covered = set()
    for t, o in sel:
        a, b, c = tris[t]
        covered.update((a, b, c))
    if len(covered) != n:
        return False, "证书未覆盖全部顶点"
    # 每点是否落在某个有向三角形上
    for v in range(n):
        ok = False
        for t, o in sel:
            a, b, c = tris[t]
            if v not in (a, b, c):
                continue
            cyc = {(a, b), (b, c), (c, a)} if not o else {(a, c), (c, b), (b, a)}
            if ((v, (a + b + c - v) if False else v) is not None) and any(x == v for x, y in cyc):
                ok = True
                break
        if not ok:
            return False, "顶点 %d 不在证书的任何一个有向三角形上" % v
    return True, "ok"


def min_certificate(n, tris):
    """最小规模（最少三角形）的定向证书；返回 [(tri_idx, parity)] 或 None。"""
    m = len(tris)
    emap = {}
    for t, tri in enumerate(tris):
        a, b, c = tri
        for e in ((a, b), (b, c), (a, c)):
            emap.setdefault(e, []).append(t)
    pair = {}
    for e, lst in emap.items():
        for i in range(len(lst)):
            for j in range(i + 1, len(lst)):
                t1, t2 = lst[i], lst[j]
                pair[(t1, t2)] = tri_edge_parity(tris[t1], e) ^ tri_edge_parity(tris[t2], e)
    full = (1 << n) - 1
    for size in range(1, m + 1):
        for comb in itertools.combinations(range(m), size):
            covered = 0
            for t in comb:
                a, b, c = tris[t]
                covered |= (1 << a) | (1 << b) | (1 << c)
            if covered != full:
                continue
            parent = list(range(size))
            par = [0] * size

            def find(x):
                if parent[x] == x:
                    return x, 0
                r, p = find(parent[x])
                parent[x] = r
                par[x] ^= p
                return parent[x], par[x]

            ok = True
            for i in range(size):
                for j in range(i + 1, size):
                    t1, t2 = comb[i], comb[j]
                    key = (t1, t2) if (t1, t2) in pair else (t2, t1)
                    if key not in pair:
                        continue
                    c = pair[key]
                    ri, pi = find(i)
                    rj, pj = find(j)
                    if ri == rj:
                        if pi ^ pj != c:
                            ok = False
                            break
                    else:
                        parent[ri] = rj
                        par[ri] = pi ^ pj ^ c
                if not ok:
                    break
            if ok:
                vals = [find(i)[1] for i in range(size)]
                return list(zip(comb, vals))
    return None


def mus_of_unsat(nv, clauses):
    """贪心删除求一个极小不可满足核（MUS），并用核上变量的穷举独立复核它确实不可满足。"""
    cur = list(clauses)
    i = 0
    while i < len(cur):
        trial = cur[:i] + cur[i + 1:]
        if dpll(nv, trial) is None:
            cur = trial
        else:
            i += 1
    vset = sorted({abs(l) - 1 for cl in cur for l in cl})
    independent_unsat = None
    if len(vset) <= 20:
        base = {}
        for k in range(2 ** len(vset)):
            asg = {}
            for i2, vv in enumerate(vset):
                asg[vv] = bool((k >> i2) & 1)
            sat = True
            for cl in cur:
                if not any(asg.get(abs(l) - 1, False) == (l > 0) for l in cl):
                    sat = False
                    break
            if sat:
                independent_unsat = "FAIL: 穷举找到一个满足核的赋值"
                break
        if independent_unsat is None:
            independent_unsat = "ok: 对核上 %d 个变量的全部 %d 个赋值都不满足" % (len(vset), 2 ** len(vset))
    else:
        independent_unsat = "核上变量 %d 个 > 20，未做全赋值穷举复核" % len(vset)
    return cur, vset, independent_unsat


def brute_orientable(n, adj):
    """|E| <= 16 时的独立交叉核对：直接枚举 2^|E| 个定向。返回 bool 或 None（太大）。"""
    es = edges_of(n, adj)
    m = len(es)
    if m > 16:
        return None
    eidx = {e: i for i, e in enumerate(es)}
    tris = triangles_of(n, adj)
    pats = ((1, 1, 0), (0, 0, 1))
    tri_data = []
    for (a, b, c) in tris:
        tri_data.append((eidx[(a, b)], eidx[(b, c)], eidx[(a, c)], (1 << a) | (1 << b) | (1 << c)))
    full = (1 << n) - 1
    for mask in range(1 << m):
        cov = 0
        for (i1, i2, i3, msk) in tri_data:
            b1 = (mask >> i1) & 1
            b2 = (mask >> i2) & 1
            b3 = (mask >> i3) & 1
            if (b1, b2, b3) in pats:
                cov |= msk
        if cov == full:
            return True
    return False


# ------------------------------------------------------------ 阈值数值关系

def band_ok(n, k):
    if k < 1 or k > n - 1:
        return False
    if (n * k) % 2:
        return False
    if n % 2 == 0:
        return k >= n / 2.0 + 1
    return k >= (n + 3) / 2.0


def threshold_readings():
    rows = []
    # 族一：G_k 族，n = 2k-1
    for k in range(1, 13):
        n = 2 * k - 1
        thr_real = n / 2.0 + 1
        thr_int = n / 2.0 + 1 if n % 2 == 0 else (n + 3) / 2.0
        rows.append({
            "family": "G_k (n=2k-1)",
            "n": n, "k": k,
            "k_equals_(n+1)/2": (2 * k == n + 1),
            "threshold_n_over_2_plus_1": thr_real,
            "k_minus_n_over_2_plus_1": k - thr_real,
            "band_integer_requirement": thr_int,
            "integer_gap_to_band": (k - thr_int),
            "in_band": band_ok(n, k),
            "n_times_k_even_so_graphs_exist": (n * k) % 2 == 0,
        })
    # 族二：n = 4m-1, k = 2m
    for m in range(1, 7):
        n = 4 * m - 1
        k = 2 * m
        thr_real = n / 2.0 + 1
        thr_int = (n + 3) / 2.0
        rows.append({
            "family": "n=4m-1, k=2m",
            "m": m, "n": n, "k": k,
            "k_equals_2m": True,
            "k_equals_(n+1)/2": (k == (n + 1) / 2.0),
            "k_equals_(n-1)/2_plus_1": (k == (n - 1) / 2.0 + 1),
            "threshold_n_over_2_plus_1": thr_real,
            "k_minus_n_over_2_plus_1": k - thr_real,
            "band_integer_requirement": thr_int,
            "integer_gap_to_band": (k - thr_int),
            "in_band": band_ok(n, k),
            "n_times_k_even_so_graphs_exist": (n * k) % 2 == 0,
        })
    return rows


# ------------------------------------------------------------ 主流程

def main():
    t_start = time.time()
    counts = []
    unsat_cases = []
    samples = []
    cross = {"checged": 0, "agree": 0, "detail": []}
    total_tested = 0

    for n in range(3, 13):
        for k in range(1, n):
            if not band_ok(n, k):
                continue
            t0 = time.time()
            d = n - 1 - k
            base = dedup(n, gen_regular(n, d))
            graphs = dedup(n, complement_graphs(n, base))
            n_tot = len(graphs)
            n_conn = 0
            n_bridge_free = 0
            n_ori = 0
            n_non = 0
            sec_cross = 0
            for g in graphs:
                if not is_connected(n, g):
                    continue
                n_conn += 1
                if has_bridge(n, g):
                    continue
                n_bridge_free += 1
                total_tested += 1
                tris, cons, emap, clauses, missing = build_instance(n, g)
                nv = 2 * len(tris)
                if missing is not None:
                    asg = None
                else:
                    asg = dpll(nv, clauses)
                if n <= 8 and len(edges_of(n, g)) <= 16:
                    bf = brute_orientable(n, g)
                    if bf is not None:
                        cross["checged"] += 1
                        got = asg is not None
                        if bf == got:
                            cross["agree"] += 1
                        else:
                            cross["detail"].append({"n": n, "k": k, "brute": bf, "cnf": got})
                if asg is None:
                    n_non += 1
                    mus, vset, indep = mus_of_unsat(nv, clauses)
                    unsat_cases.append({
                        "n": n, "k": k,
                        "edges": edges_of(n, g),
                        "triangles": [list(t) for t in tris],
                        "missing_vertex": missing,
                        "mus_clauses": mus,
                        "mus_vars": vset,
                        "independent_check": indep,
                    })
                else:
                    n_ori += 1
                    sel = cert_from_assignment(tris, asg)
                    ok, note = verify_certificate(n, g, tris, sel)
                    if not ok:
                        raise RuntimeError("证书自检失败 n=%d k=%d: %s" % (n, k, note))
                    if n <= 8:
                        selmin = min_certificate(n, tris)
                        if selmin is None:
                            raise RuntimeError("最小证书搜索失败 n=%d k=%d" % (n, k))
                        ok2, note2 = verify_certificate(n, g, tris, selmin)
                        if not ok2:
                            raise RuntimeError("最小证书自检失败 n=%d k=%d: %s" % (n, k, note2))
                        dirs = directed_edges(tris, selmin)
                        # 完整定向表：证书边按证书方向，其余边 u<v 方向（标注 arbitrary）
                        dmap = {}
                        for (u, v) in dirs:
                            key = (min(u, v), max(u, v))
                            dmap[key] = (u, v)
                        full_or = []
                        for (u, v) in edges_of(n, g):
                            if (u, v) in dmap:
                                full_or.append([dmap[(u, v)][0], dmap[(u, v)][1], "cert"])
                            elif (v, u) in dmap:
                                full_or.append([dmap[(v, u)][0], dmap[(v, u)][1], "cert"])
                            else:
                                full_or.append([u, v, "arbitrary"])
                        samples.append({
                            "n": n, "k": k,
                            "edges": edges_of(n, g),
                            "triangles": [list(t) for t in tris],
                            "min_cert_size": len(selmin),
                            "min_cert_triangles": [[list(tris[t]), int(o)] for (t, o) in selmin],
                            "cert_directed_edges": [[u, v] for (u, v) in dirs],
                            "full_orientation": full_or,
                            "dpll_cert_size": len(sel),
                        })
            sec = round(time.time() - t0, 3)
            row = {
                "n": n, "k": k, "d_complement": d,
                "k_regular_total": n_tot,
                "connected": n_conn,
                "connected_bridgeless": n_bridge_free,
                "orientable": n_ori,
                "non_orientable": n_non,
                "sec": sec,
            }
            counts.append(row)
            print("PROGRESS: " + json.dumps(row, ensure_ascii=False), flush=True)
            print("n=%2d k=%2d | 全部 %5d | 连通 %5d | 连通无桥 %5d | 可定向 %5d | 不可定向 %5d | %.2fs"
                  % (n, k, n_tot, n_conn, n_bridge_free, n_ori, n_non, sec), flush=True)

    print("")
    print("== 计数表（判定对象 = 连通无桥 k-正则，n<=12，k 在带内） ==")
    print("  n   k | 全部k-正则 | 连通 | 连通无桥 | 可定向覆盖 | 不可定向覆盖")
    for r in counts:
        print("%3d %3d | %10d | %4d | %8d | %10d | %12d"
              % (r["n"], r["k"], r["k_regular_total"], r["connected"],
                 r["connected_bridgeless"], r["orientable"], r["non_orientable"]))
    tot_bf = sum(r["connected_bridgeless"] for r in counts)
    tot_ori = sum(r["orientable"] for r in counts)
    tot_non = sum(r["non_orientable"] for r in counts)
    print("合计：连通无桥 %d 张，可定向覆盖 %d 张，不可定向覆盖 %d 张" % (tot_bf, tot_ori, tot_non))

    print("")
    print("== 不可定向覆盖的图（若有） ==")
    if not unsat_cases:
        print("无：带内 n<=12 的每一张（连通无桥 k-正则）图都存在所需定向（反例集合为空）。")
    else:
        for c in unsat_cases:
            print(json.dumps(c, ensure_ascii=False))

    print("")
    print("== n<=8 的最小定向证书样本 ==")
    for s in samples:
        print("n=%d k=%d | 最小证书三角形数 %d | 边表 %s"
              % (s["n"], s["k"], s["min_cert_size"], s["edges"]))
        print("   证书三角形(顶点三元组, 奇偶; 0 => a->b->c->a): %s" % (s["min_cert_triangles"],))
        print("   证书有向边: %s" % (s["cert_directed_edges"],))

    print("")
    print("== 两个已入库族与阈值 n/2+1 的数值关系（逐行） ==")
    for r in threshold_readings():
        print(json.dumps(r, ensure_ascii=False))

    print("")
    print("== 交叉核对（2^|E| 暴力定向 vs CNF+XOR DPLL，|E|<=16 的图） ==")
    print("核对 %d 张，一致 %d 张，不一致 %d 张 %s"
          % (cross["checged"], cross["agree"], cross["checged"] - cross["agree"], cross["detail"]))

    result = "supports" if tot_non == 0 else "refutes"
    out = {
        "result": result,
        "bound": {
            "n_max": 12,
            "k_band": "n 偶: n/2+1 <= k <= n-1; n 奇: (n+3)/2 <= k <= n-1（且 n*k 为偶）",
            "graphs_tested": total_tested,
            "note": "判定对象 = 连通、无桥的 k-正则简单图；对被排除的（不连通 / 有桥）图不计数",
        },
        "strategy": ("d-正则图穷举生成（签名类轨道剪枝）+ 取补图 + 同构去重；"
                     "判定用「覆盖三角形族 + 每三角形一个循环定向奇偶」的 CNF+XOR 实例，DPLL 求解；"
                     "可满足时用证书独立复核，|E|<=16 另用 2^|E| 暴力定向交叉核对"),
        "scaling": [{"n": r["n"], "k": r["k"], "sec": r["sec"],
                     "k_regular_total": r["k_regular_total"]} for r in counts],
        "counts_table": counts,
        "totals": {"connected_bridgeless": tot_bf, "orientable": tot_ori, "non_orientable": tot_non},
        "counterexample": unsat_cases,
        "samples_n_le_8": samples,
        "threshold_readings": threshold_readings(),
        "cross_check": {"graphs_checked": cross["checged"], "agree": cross["agree"],
                        "disagree": cross["detail"]},
        "elapsed_sec": round(time.time() - t_start, 2),
    }
    print("")
    print("REPRO_RESULT: " + json.dumps(out, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
