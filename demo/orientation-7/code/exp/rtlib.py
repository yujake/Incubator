"""rtlib.py -- E 的连通无桥 k-正则简单图实验支撑库（重建版 v3）。

背景
----
本文件的原版（sha256 3b2ef2a4…，见 out/exp-logs/exp-000001.log 的 RT_ENV 行）与两次重建
（v1 sha256 c2c09e73…；v2 sha256 c11e3b9c263e457d68d0da971b5548acc2355d6ec154575173d269b98f86b30a，
见 exp:000018 的 params.restored_code 与 exp:000020/000022/000023 的 RT_ENV）正文现在都不在盘上。
exp:000024 / exp:000025 已核明 sessions/orientation-9.jsonl 与 runs/*.json 里没有保存这三份源码
的完整正文（候选只有短片段与本次重建脚本自身）。

本文件按调用方脚本（code/exp/exp-000000.py / exp-000005.py / exp-000006.py / exp-000014.py /
exp-000017.py …）用到的 API 面，与 out/exp-logs/exp-000001.log 已记录的读数重新实现；
sha256 另算另报（与上面三把都不同）。

表示
----
n 顶点简单图 = 长度 n 的 int 元组 g；g[i] 的第 j 位为 1 <=> i—j 是边。
"""

import sys

__all__ = [
    'adj_from_edges', 'bits', 'adjacency_list', 'degrees', 'complement',
    'is_connected', 'is_bridgeless', 'triangles_list', 'k3_factor',
    'has_global_tri_orientation', 'circulant_seed', 'canonical',
    'regular_classes',
]


# ---------------------------------------------------------------- 基本表示


def bits(x):
    """位掩码 x 里置位的下标（升序）—— 也就是邻接表那一行的代理。"""
    out = []
    while x:
        lsb = x & -x
        out.append(lsb.bit_length() - 1)
        x ^= lsb
    return out


def adj_from_edges(n, edges):
    """按边表建图；端点越界的按 mod n 折回（重复边无害）。"""
    a = [0] * n
    for e in edges:
        u = int(e[0]) % n
        v = int(e[1]) % n
        if u == v:
            continue
        a[u] |= 1 << v
        a[v] |= 1 << u
    return tuple(a)


def adjacency_list(g):
    return [bits(x) for x in g]


def degrees(g):
    return [bin(x).count('1') for x in g]


def complement(g):
    """n 顶点补图（去自环）。"""
    n = len(g)
    full = (1 << n) - 1
    return tuple(full & ~(g[i] | (1 << i)) for i in range(n))


# ---------------------------------------------------------------- 连通 / 无桥


def is_connected(g):
    n = len(g)
    if n == 0:
        return True
    seen = 1
    frontier = 1
    while frontier:
        nxt = 0
        f = frontier
        while f:
            lsb = f & -f
            i = lsb.bit_length() - 1
            f ^= lsb
            nxt |= g[i]
        nxt &= ~seen
        seen |= nxt
        frontier = nxt
    return seen == (1 << n) - 1


def is_bridgeless(g):
    """无桥 <=> 没有割边（Tarjan 的低点判定）。"""
    n = len(g)
    if n == 0:
        return True
    if sys.getrecursionlimit() < 4 * n + 100:
        sys.setrecursionlimit(4 * n + 100)
    disc = [-1] * n
    low = [0] * n
    timer = [0]
    bridge = [False]

    def dfs(u, parent):
        disc[u] = low[u] = timer[0]
        timer[0] += 1
        for v in bits(g[u]):
            if v == parent:
                continue
            if disc[v] < 0:
                dfs(v, u)
                if low[v] < low[u]:
                    low[u] = low[v]
                if low[v] > disc[u]:
                    bridge[0] = True
            elif disc[v] < low[u]:
                low[u] = disc[v]

    for s in range(n):
        if disc[s] < 0:
            dfs(s, -1)
    return not bridge[0]


# ---------------------------------------------------------------- 三角形判定


def triangles_list(g):
    """所有三角形 (a<b<c)，按字典序。"""
    n = len(g)
    out = []
    for a in range(n):
        rest = g[a] & ~((1 << (a + 1)) - 1)
        for b in bits(rest):
            common = g[a] & g[b] & ~((1 << (b + 1)) - 1)
            for c in bits(common):
                out.append((a, b, c))
    return out


def k3_factor(g):
    """K_3-因子（顶点不交三角形覆盖）的精确判定：MRV 精确覆盖搜索（不剪枝丢解）。"""
    n = len(g)
    if n % 3:
        return False
    tris = triangles_list(g)
    by_v = [[] for _ in range(n)]
    for (a, b, c) in tris:
        m = (1 << a) | (1 << b) | (1 << c)
        by_v[a].append(m)
        by_v[b].append(m)
        by_v[c].append(m)
    full = (1 << n) - 1

    def rec(uncovered):
        if uncovered == 0:
            return True
        best = None
        u = uncovered
        while u:
            lsb = u & -u
            v = lsb.bit_length() - 1
            u ^= lsb
            cands = [m for m in by_v[v] if (m & uncovered) == m]
            if not cands:
                return False
            if best is None or len(cands) < len(best):
                best = cands
                if len(cands) == 1:
                    break
        for m in best:
            if rec(uncovered ^ m):
                return True
        return False

    return rec(full)


def has_global_tri_orientation(g):
    """全局三角定向（每顶点恰在一个有向 3-圈里）的存在判定。

    取一组覆盖全部顶点、互不相交的三角形，并要求它们给出的定向约束不冲突：
    边变量 x_e in {0,1}（e=(u<v) 时 x_e=1 谓 u->v）；三角形 (a<b<c) 是有向 3-圈
    <=> x_ab ^ x_ac = 1 且 x_bc ^ x_ac = 1（GF(2) 上两条约束）。用带奇偶的并查集
    判相容，DFS 按 MRV 选未覆盖顶点、逐三角形加约束并回滚。
    """
    n = len(g)
    if n % 3:
        return False
    tris = triangles_list(g)
    by_v = [[] for _ in range(n)]
    for t in tris:
        by_v[t[0]].append(t)
        by_v[t[1]].append(t)
        by_v[t[2]].append(t)
    eid = {}
    for u in range(n):
        for v in bits(g[u]):
            if v > u:
                eid[(u, v)] = len(eid)
    m = len(eid)
    parent = list(range(m))
    rank = [0] * m
    par = [0] * m
    hist = []

    def find(x):
        acc = 0
        while parent[x] != x:
            acc ^= par[x]
            x = parent[x]
        return x, acc

    def union(x, y, val):
        rx, px = find(x)
        ry, py = find(y)
        if rx == ry:
            return (px ^ py) == val
        w = val ^ px ^ py
        if rank[rx] < rank[ry]:
            hist.append((rx, ry, rank[ry]))
            parent[rx] = ry
            par[rx] = w
        else:
            hist.append((ry, rx, rank[rx]))
            parent[ry] = rx
            par[ry] = w
            if rank[rx] == rank[ry]:
                rank[rx] += 1
        return True

    def undo(mark):
        while len(hist) > mark:
            child, root, old_rank = hist.pop()
            parent[child] = child
            par[child] = 0
            rank[root] = old_rank

    def cons(t):
        a, b, c = t
        return ((eid[(a, b)], eid[(a, c)], 1), (eid[(b, c)], eid[(a, c)], 1))

    def rec(uncovered):
        if uncovered == 0:
            return True
        best = None
        u = uncovered
        while u:
            lsb = u & -u
            v = lsb.bit_length() - 1
            u ^= lsb
            cands = []
            for t in by_v[v]:
                mm = (1 << t[0]) | (1 << t[1]) | (1 << t[2])
                if (mm & uncovered) == mm:
                    cands.append((t, mm))
            if not cands:
                return False
            if best is None or len(cands) < len(best):
                best = cands
                if len(cands) == 1:
                    break
        for t, mm in best:
            mark = len(hist)
            (x1, x2, v1), (x3, x4, v2) = cons(t)
            ok = union(x1, x2, v1) and union(x3, x4, v2)
            if ok and rec(uncovered ^ mm):
                return True
            undo(mark)
        return False

    return rec((1 << n) - 1)


# ---------------------------------------------------------------- 规范形


def _refine_colors(g, colors):
    n = len(g)
    colors = tuple(colors)
    while True:
        sig = [None] * n
        for i in range(n):
            nb = tuple(sorted(colors[j] for j in bits(g[i])))
            sig[i] = (colors[i], nb)
        uniq = sorted(set(sig))
        rank = {s: k for k, s in enumerate(uniq)}
        new = tuple(rank[s] for s in sig)
        if new == colors:
            return colors
        colors = new


def _encoding(g, order):
    n = len(order)
    pos = [0] * n
    for i, v in enumerate(order):
        pos[v] = i
    out = []
    for v in order:
        m = 0
        for w in bits(g[v]):
            m |= 1 << pos[w]
        out.append(m)
    return tuple(out)


def canonical(g):
    """规范形：1-WL 颜色细化 + 个体化细化，取所有叶子上最小的邻接编码。

    是**严格**同构不变量（同构的图取到同一串、不同构的图取到不同串）：
    叶子覆盖了把颜色类打散到底的全部个体化选择，每一步细化都是同构等变的，
    叶子上的编码取最小值与标号无关。
    """
    n = len(g)
    if n == 0:
        return ()
    best = None
    stack = [tuple([0] * n)]
    while stack:
        colors = _refine_colors(g, stack.pop())
        groups = {}
        for i, c in enumerate(colors):
            groups.setdefault(c, []).append(i)
        keys = sorted(groups)
        multi = [c for c in keys if len(groups[c]) > 1]
        if not multi:
            order = []
            for c in keys:
                order.extend(groups[c])
            enc = _encoding(g, order)
            if best is None or enc < best:
                best = enc
            continue
        c0 = min(multi, key=lambda c: (len(groups[c]), c))
        top = max(colors) + 1
        for v in groups[c0]:
            nc = list(colors)
            nc[v] = top
            stack.append(tuple(nc))
    return best


# ---------------------------------------------------------------- 正则图枚举


def circulant_seed(n, k):
    """循环图种子：k 偶 -> i 连 i+-1..i+-k/2；k 奇（n 必为偶）-> 再加 i—i+n/2。"""
    a = [0] * n

    def add(i, j):
        i %= n
        j %= n
        if i != j:
            a[i] |= 1 << j
            a[j] |= 1 << i

    if k <= 0:
        return tuple(a)
    if k % 2 == 0:
        h = k // 2
        for i in range(n):
            for t in range(1, h + 1):
                add(i, i + t)
    else:
        h = (k - 1) // 2
        for i in range(n):
            for t in range(1, h + 1):
                add(i, i + t)
            add(i, i + n // 2)
    return tuple(a)


def _partitions_ge(n, minpart):
    res = []

    def rec(rem, cap, cur):
        if rem == 0:
            res.append(tuple(cur))
            return
        for part in range(min(cap, rem), minpart - 1, -1):
            r = rem - part
            if r != 0 and r < minpart:
                continue
            cur.append(part)
            rec(r, part, cur)
            cur.pop()

    rec(n, n, [])
    return res


def _cycle_union(n, parts):
    a = [0] * n
    start = 0
    for L in parts:
        for t in range(L):
            u = start + t
            v = start + (t + 1) % L
            a[u] |= 1 << v
            a[v] |= 1 << u
        start += L
    return tuple(a)


def _switch(g, n, e1, e2, f1, f2):
    a = list(g)
    for u, v in (e1, e2):
        a[u] &= ~(1 << v)
        a[v] &= ~(1 << u)
    for u, v in (f1, f2):
        a[u] |= 1 << v
        a[v] |= 1 << u
    return tuple(a)


def _two_switches(g, n):
    """一张图经一次 2-switch 能到的全部标号图（集合）。"""
    edges = [(u, v) for u in range(n) for v in bits(g[u]) if v > u]
    out = set()
    m = len(edges)
    for i in range(m):
        a, b = edges[i]
        for j in range(i + 1, m):
            c, d = edges[j]
            if a == c or a == d or b == c or b == d:
                continue
            if not ((g[a] >> c) & 1) and not ((g[b] >> d) & 1):
                out.add(_switch(g, n, (a, b), (c, d), (a, c), (b, d)))
            if not ((g[a] >> d) & 1) and not ((g[b] >> c) & 1):
                out.add(_switch(g, n, (a, b), (c, d), (a, d), (b, c)))
    return out


def regular_classes(n, k):
    """全部 n 顶点 k-正则简单图的同构类（每类恰一个代表，代表取规范形）。

    穷尽性依据：
    (i) k<=2 用闭式（0-正则=空图；1-正则=完美匹配；2-正则=长度>=3 的圈分拆）；
    (ii) k>=3 用 2-switch BFS：正则度序列的 2-switch 连通性定理保证从循环图种子
         出发按 2-switch 能走到同度数的每个标号实现；不剪枝，只按 canonical()
         的规范形查重；
    (iii) 补图对称 kk=min(k,n-1-k) 由调用方做（把 kk-正则类取补即得 k-正则类）。
    """
    if k < 0 or k >= n:
        return []
    if (n * k) % 2:
        return []
    if k == 0:
        return [tuple([0] * n)]
    if k == 1:
        a = [0] * n
        for i in range(0, n, 2):
            a[i] |= 1 << (i + 1)
            a[i + 1] |= 1 << i
        return [tuple(a)]
    if k == 2:
        return [_cycle_union(n, parts) for parts in _partitions_ge(n, 3)]
    seed = circulant_seed(n, k)
    c0 = canonical(seed)
    seen = {c0: c0}
    queue = [c0]
    while queue:
        g = queue.pop()
        for cand in _two_switches(g, n):
            cc = canonical(cand)
            if cc not in seen:
                seen[cc] = cc
                queue.append(cc)
    return [seen[c] for c in sorted(seen)]
