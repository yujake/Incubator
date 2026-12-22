#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E numeric check: D's constructions G1/G2/G3 (work/D/constructions.md).

Vertices 0..n-1.  For every legal (n,k) with 4<=n<=16, 2<=k<=n/2, nk even:
  n even                      -> G1  (bipartite circulant a_i ~ b_{i+j}, j=0..k-1)
  n odd, n >= 3k-2            -> G2  (C_n({+-1,+-3,...,+-(k-1)}))
  n odd, 2k+1 <= n <= 3k-3    -> G3  (vertex v + A + U + B, k even >= 4)
Exact checks: simple, k-regular, connected, bridgeless (G-e connected for
every edge e), and the obstruction: some vertex lies in no triangle
(G1/G2: the graph is triangle-free).

stdout: one PROGRESS line per (n,k); final line
REPRO_RESULT: {"result": ..., "bound": ..., "strategy": ..., "scaling": ...}
"""
import json
import time

T0 = time.time()


def build_G1(n, k):
    m = n // 2
    edges = set()
    for i in range(m):
        for j in range(k):
            a = i
            b = m + (i + j) % m
            edges.add((min(a, b), max(a, b)))
    return sorted(edges)


def build_G2(n, k):
    S = []
    for t in range(1, k, 2):
        S.append(t % n)
        S.append((-t) % n)
    edges = set()
    for x in range(n):
        for s in S:
            y = (x + s) % n
            if x != y:
                edges.add((min(x, y), max(x, y)))
    return sorted(edges)


def build_G3(n, k):
    r = n - 2 * k
    s = (r - 1) // 2
    assert r >= 1 and r % 2 == 1 and 2 * s <= k - 4, (n, k, r, s)
    v = 0
    A = [1 + i for i in range(k)]
    U = [1 + k + j for j in range(2 * s)]
    B = [1 + k + 2 * s + i for i in range(k)]
    assert 1 + k + 2 * s + k == n
    edges = set()

    def add(x, y):
        assert x != y
        edges.add((min(x, y), max(x, y)))

    for a in A:
        add(v, a)
    for u in U:
        for a in A:
            add(u, a)
    for i in range(k):
        for t in range(0, k - 2 * s - 1):
            add(A[i], B[(i + t) % k])
    for i in range(k):
        for l in range(1, s + 1):
            add(B[i], B[(i + l) % k])
            add(B[i], B[(i - l) % k])
        add(B[i], B[(i + k // 2) % k])
    return sorted(edges)


def graph_checks(n, edges, k):
    deg = [0] * n
    for u, v in edges:
        deg[u] += 1
        deg[v] += 1
    adj = [set() for _ in range(n)]
    for u, v in edges:
        adj[u].add(v)
        adj[v].add(u)
    simple = all(u != v for u, v in edges) and len(edges) == len(set(edges))
    regular = all(d == k for d in deg)
    seen = {0}
    st = [0]
    while st:
        x = st.pop()
        for y in adj[x]:
            if y not in seen:
                seen.add(y)
                st.append(y)
    conn = (len(seen) == n)
    tri = [0] * n
    nt = 0
    for a in range(n):
        for b in adj[a]:
            if b <= a:
                continue
            for c in adj[a]:
                if c > b and c in adj[b]:
                    nt += 1
                    tri[a] += 1
                    tri[b] += 1
                    tri[c] += 1
    bridgeless = False
    if conn:
        bridgeless = True
        for (u0, v0) in edges:
            seen2 = {u0}
            st2 = [u0]
            while st2:
                x = st2.pop()
                for y in adj[x]:
                    if (x == u0 and y == v0) or (x == v0 and y == u0):
                        continue
                    if y not in seen2:
                        seen2.add(y)
                        st2.append(y)
            if len(seen2) != n:
                bridgeless = False
                break
    return {
        "simple": simple,
        "k_regular": regular,
        "connected": conn,
        "bridgeless": bridgeless,
        "num_triangles": nt,
        "triangle_free": (nt == 0),
        "vertices_in_no_triangle": [v for v in range(n) if tri[v] == 0],
        "edges": len(edges),
    }


def main():
    NMAX = 16
    records = []
    failures = []
    for n in range(4, NMAX + 1):
        for k in range(2, n // 2 + 1):
            if (n * k) % 2 != 0:
                continue
            if n % 2 == 0:
                kind = "G1"
                edges = build_G1(n, k)
            else:
                if n >= 3 * k - 2:
                    kind = "G2"
                    edges = build_G2(n, k)
                elif 2 * k + 1 <= n <= 3 * k - 3:
                    kind = "G3"
                    edges = build_G3(n, k)
                else:
                    failures.append({"n": n, "k": k, "why": "no construction covers"})
                    print("PROGRESS: " + json.dumps({"n": n, "k": k, "covered": False}))
                    continue
            chk = graph_checks(n, edges, k)
            ok = (chk["simple"] and chk["k_regular"] and chk["connected"]
                  and chk["bridgeless"] and len(chk["vertices_in_no_triangle"]) >= 1)
            rec = {"n": n, "k": k, "construction": kind, "ok": ok}
            rec.update(chk)
            records.append(rec)
            if not ok:
                failures.append(rec)
            print("PROGRESS: " + json.dumps({
                "n": n, "k": k, "construction": kind, "ok": ok,
                "triangles": chk["num_triangles"],
                "no_triangle_vertices": len(chk["vertices_in_no_triangle"]),
                "elapsed": round(time.time() - T0, 3),
            }))
    total = len(records)
    good = sum(1 for r in records if r["ok"])
    if failures:
        result = "refutes"
        counterexample = failures[0]
    else:
        result = "supports"
        counterexample = None
    out = {
        "result": result,
        "bound": {"n_max": NMAX, "pairs_checked": total, "pairs_ok": good,
                  "k_range": "2 <= k <= floor(n/2), nk even"},
        "strategy": ("explicit construction per (n,k) + exact graph checks "
                     "(simple, k-regular, connected, bridgeless via G-e connectivity, triangle counts)"),
        "scaling": {"pairs": total, "elapsed_sec": round(time.time() - T0, 3),
                    "max_edges": max([r["edges"] for r in records], default=0)},
        "by_construction": {
            "G1": sum(1 for r in records if r["construction"] == "G1"),
            "G2": sum(1 for r in records if r["construction"] == "G2"),
            "G3": sum(1 for r in records if r["construction"] == "G3"),
        },
    }
    if counterexample:
        out["counterexample"] = counterexample
    print("REPRO_RESULT: " + json.dumps(out))


if __name__ == "__main__":
    main()
