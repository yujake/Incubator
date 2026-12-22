'''ethr.py -- E numerical experiment library: graph enumeration utilities (self-contained, deterministic).

Graph representation: tuple of n ints; adj[i] has bit j set iff edge {i,j} is in the graph.
'''


def adj_from_edges(n, edges):
    a = [0] * n
    for (u, v) in edges:
        a[u] |= 1 << v
        a[v] |= 1 << u
    return tuple(a)


def edges_of(a):
    n = len(a)
    out = []
    for i in range(n):
        for j in range(i + 1, n):
            if (a[i] >> j) & 1:
                out.append((i, j))
    return out


def degs(a):
    return [bin(x).count('1') for x in a]


def is_connected(a):
    n = len(a)
    if n == 0:
        return True
    seen = 1
    stack = [0]
    while stack:
        v = stack.pop()
        nb = a[v] & ~seen
        while nb:
            b = nb & -nb
            nb ^= b
            seen |= b
            stack.append(b.bit_length() - 1)
    return seen == (1 << n) - 1


def is_bridgeless(a):
    for (u, v) in edges_of(a):
        b = list(a)
        b[u] ^= 1 << v
        b[v] ^= 1 << u
        if not is_connected(tuple(b)):
            return False
    return True


def triangles(a):
    n = len(a)
    tr = []
    for i in range(n):
        for j in range(i + 1, n):
            if not ((a[i] >> j) & 1):
                continue
            for k in range(j + 1, n):
                if ((a[i] >> k) & 1) and ((a[j] >> k) & 1):
                    tr.append((i, j, k))
    return tr


def canonical(a):
    '''minimum over all relabelings of the upper-triangle bit string (exact canonical form).'''
    n = len(a)
    order = []
    used = [False] * n
    best = [None]

    def dfs(i, bits):
        if i == n:
            if best[0] is None or bits < best[0]:
                best[0] = bits
            return
        vs = [v for v in range(n) if not used[v]]
        vs.sort(key=lambda v: -sum((a[order[t]] >> v) & 1 for t in range(i)))
        for v in vs:
            add = tuple((a[order[t]] >> v) & 1 for t in range(i))
            nb = bits + add
            if best[0] is not None and nb > best[0][:len(nb)]:
                continue
            used[v] = True
            order.append(v)
            dfs(i + 1, nb)
            order.pop()
            used[v] = False

    dfs(0, ())
    return best[0]


def seed_graph(n, k):
    '''circulant seed: an n-vertex k-regular simple connected graph.'''
    es = set()
    for j in range(1, k // 2 + 1):
        for i in range(n):
            u = i
            v = (i + j) % n
            es.add((min(u, v), max(u, v)))
    if k % 2 == 1:
        for i in range(n // 2):
            es.add((i, i + n // 2))
    return adj_from_edges(n, sorted(es))


def switch_neighbors(a):
    '''all simple graphs obtained from a by one 2-switch (degree-preserving).'''
    es = edges_of(a)
    m = len(es)
    out = []
    for i in range(m):
        a1, b1 = es[i]
        for j in range(i + 1, m):
            a2, b2 = es[j]
            if len(set([a1, b1, a2, b2])) < 4:
                continue
            for ((c1, d1), (c2, d2)) in (((a1, a2), (b1, b2)), ((a1, b2), (b1, a2))):
                if ((a[c1] >> d1) & 1) or ((a[c2] >> d2) & 1):
                    continue
                h = list(a)
                h[a1] ^= 1 << b1
                h[b1] ^= 1 << a1
                h[a2] ^= 1 << b2
                h[b2] ^= 1 << a2
                h[c1] |= 1 << d1
                h[d1] |= 1 << c1
                h[c2] |= 1 << d2
                h[d2] |= 1 << c2
                out.append(tuple(h))
    return out


def kregular_classes(n, k):
    '''all isomorphism classes of n-vertex simple k-regular graphs: 2-switch BFS + exact canonical form.'''
    g0 = seed_graph(n, k)
    seen = {canonical(g0): g0}
    frontier = [g0]
    while frontier:
        nxt = []
        for g in frontier:
            for h in switch_neighbors(g):
                c = canonical(h)
                if c not in seen:
                    seen[c] = h
                    nxt.append(h)
        frontier = nxt
    return list(seen.values())
