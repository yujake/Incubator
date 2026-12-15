"""独立核验下界构造（D 给出的引理的两支）。

检查对象：
  偶数 n = 2m（2 <= k <= m）：B(m,k)，边 x_i y_j <=> (j-i) mod m in {0..k-1}。
  奇数 n = 2m+1（k 为偶数，2 <= k <= m）：由 B(m,k) 删 k 条对角边 x_i y_i (i<k)，
    补 k/2 条 Y-Y 边 y_{2t} y_{2t+1} (t<k/2)，加新顶点 v 连 x_0..x_{k-1}。

对每个 (n,k) 检查：简单性、k-正则、连通、无桥（每条边都在某个圈里）、
指定顶点 v 的邻域独立、v 不在任何三角形中。
覆盖的边界：k=2（含 n=5 的 5-圈）、k=m（偶数 n 的完全二部图 K_{m,m}；奇数 n 的全删对角边情形）、
以及 m=2 时偏移 2 与 0 同余的环绕情形。
"""

from collections import deque


def edges_even(m, k):
    """B(m,k) 的边集，顶点为 ('x',i) 与 ('y',j)。"""
    E = set()
    for i in range(m):
        for t in range(k):
            E.add(frozenset({("x", i), ("y", (i + t) % m)}))
    return E


def build(n, k):
    """返回 (V, E, v)。前提：n >= 4，2 <= k <= n//2，nk 为偶数。"""
    if n % 2 == 0:
        m = n // 2
        assert 2 <= k <= m, (n, k)
        V = [("x", i) for i in range(m)] + [("y", j) for j in range(m)]
        return V, edges_even(m, k), ("x", 0)
    m = (n - 1) // 2
    assert k % 2 == 0 and 2 <= k <= m, (n, k)
    V = ([("x", i) for i in range(m)] + [("y", j) for j in range(m)]
         + [("v", 0)])
    E = edges_even(m, k)
    for i in range(k):
        E.discard(frozenset({("x", i), ("y", i)}))
    for t in range(k // 2):
        E.add(frozenset({("y", 2 * t), ("y", 2 * t + 1)}))
    for i in range(k):
        E.add(frozenset({("x", i), ("v", 0)}))
    return V, E, ("v", 0)


def adjacency(V, E):
    A = {u: set() for u in V}
    for e in E:
        a, b = tuple(e)
        A[a].add(b)
        A[b].add(a)
    return A


def connected(V, A):
    if not V:
        return False
    seen = {V[0]}
    dq = deque([V[0]])
    while dq:
        u = dq.popleft()
        for w in A[u]:
            if w not in seen:
                seen.add(w)
                dq.append(w)
    return len(seen) == len(V)


def is_bridge(A, e):
    """删去 e 后其两个端点是否不连通（等价于 e 是桥）。"""
    a, b = tuple(e)
    seen = {a}
    dq = deque([a])
    while dq:
        u = dq.popleft()
        for w in A[u]:
            if frozenset({u, w}) == e:
                continue
            if w not in seen:
                seen.add(w)
                dq.append(w)
    return b not in seen


def check(n, k):
    V, E, v = build(n, k)
    problems = []
    for e in E:
        if len(e) != 2:
            problems.append("self-loop %s" % (tuple(e),))
    A = adjacency(V, E)
    for u in V:
        if len(A[u]) != k:
            problems.append("deg(%s)=%d != k=%d" % (u, len(A[u]), k))
    if not connected(V, A):
        problems.append("disconnected")
    for e in E:
        if is_bridge(A, e):
            problems.append("bridge %s" % (tuple(e),))
            break
    Nv = A[v]
    for a in Nv:
        for b in Nv:
            if a < b and b in A[a]:
                problems.append("N(v) not independent: %s-%s" % (a, b))
    for a in Nv:
        for w in A[a]:
            if w != v and v in A.get(w, ()):
                problems.append("triangle through v: %s" % (a,))
    return V, E, problems


def main():
    total = 0
    bad = []
    for n in range(4, 15):
        for k in range(2, n // 2 + 1):
            if (n * k) % 2 != 0:
                continue
            V, E, problems = check(n, k)
            total += 1
            print("n=%2d k=%d |V|=%d |E|=%d %s%s"
                  % (n, k, len(V), len(E),
                     "OK" if not problems else "FAIL",
                     "" if not problems else " " + str(problems[:3])))
            if problems:
                bad.append((n, k, problems))
    print("----")
    print("checked %d (n,k) pairs" % total)
    if bad:
        print("FAILURES: %d" % len(bad))
        for n, k, p in bad:
            print(n, k, p)
        raise SystemExit(1)
    print("ALL OK: simple, k-regular, connected, bridgeless, N(v) independent")


if __name__ == "__main__":
    main()
