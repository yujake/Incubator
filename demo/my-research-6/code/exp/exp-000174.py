"""Self-check for the circulant construction at the critical degree k0(n).

For n in [3, NMAX]:
  k0(n) = min{ k > n/2 : n*k even }
  case A (k0 even):  Gamma_n({ +-1, ..., +-k0/2 })
  case B (k0 odd, only n = 0 mod 4): Gamma_n({ +-1, ..., +-((k0-1)/2) } U { n/2 })
Checks for every n: |S| == k0, every vertex degree == k0, graph connected,
and every edge lies on a cycle (equivalently: zero bridges, via Tarjan).
"""

import json
from collections import deque

NMAX = 400


def k0(n):
    k = n // 2 + 1
    while (n * k) % 2 != 0:
        k += 1
    return k


def build(n, k):
    S = set()
    if k % 2 == 0:
        for d in range(1, k // 2 + 1):
            S.add(d % n)
            S.add((-d) % n)
    else:
        for d in range(1, (k - 1) // 2 + 1):
            S.add(d % n)
            S.add((-d) % n)
        S.add(n // 2)
    S.discard(0)
    adj = [set() for _ in range(n)]
    for i in range(n):
        for s in S:
            j = (i + s) % n
            if j != i:
                adj[i].add(j)
                adj[j].add(i)
    return S, adj


def connected(adj):
    n = len(adj)
    seen = [False] * n
    seen[0] = True
    dq = deque([0])
    cnt = 1
    while dq:
        v = dq.popleft()
        for w in adj[v]:
            if not seen[w]:
                seen[w] = True
                cnt += 1
                dq.append(w)
    return cnt == n


def count_bridges(adj):
    """Iterative Tarjan bridge counting (simple graph)."""
    n = len(adj)
    disc = [-1] * n
    low = [0] * n
    timer = 0
    bridges = 0
    for s in range(n):
        if disc[s] != -1:
            continue
        disc[s] = low[s] = timer
        timer += 1
        stack = [[s, -1, sorted(adj[s]), 0]]
        while stack:
            fr = stack[-1]
            v, par, nbrs, i = fr
            if i < len(nbrs):
                w = nbrs[i]
                fr[3] = i + 1
                if w == par:
                    continue
                if disc[w] == -1:
                    disc[w] = low[w] = timer
                    timer += 1
                    stack.append([w, v, sorted(adj[w]), 0])
                else:
                    if disc[w] < low[v]:
                        low[v] = disc[w]
            else:
                stack.pop()
                if stack:
                    p = stack[-1][0]
                    if low[v] < low[p]:
                        low[p] = low[v]
                    if low[v] > disc[p]:
                        bridges += 1
    return bridges


def main():
    failures = []
    rows = []
    for n in range(3, NMAX + 1):
        k = k0(n)
        S, adj = build(n, k)
        size_ok = len(S) == k
        degs_ok = all(len(adj[i]) == k for i in range(n))
        edges = sum(len(adj[i]) for i in range(n)) // 2
        edges_ok = (edges * 2 == n * k)
        conn = connected(adj)
        br = count_bridges(adj)
        rows.append({"n": n, "k0": k, "parity": ("even" if k % 2 == 0 else "odd"),
                     "abs_S": len(S), "edges": edges, "connected": conn,
                     "bridges": br})
        if not (size_ok and degs_ok and edges_ok and conn and br == 0):
            failures.append({"n": n, "k0": k, "abs_S": len(S), "deg_ok": degs_ok,
                             "edges_ok": edges_ok, "connected": conn,
                             "bridges": br})

    summary = {
        "n_checked": NMAX - 3 + 1,
        "n_range": [3, NMAX],
        "failures": failures,
        "claim_holds": len(failures) == 0,
        "sample": [rows[i] for i in (0, 1, 2, 3, 4, 5, 8, 9, 397)],
    }
    print("REPRO_RESULT " + json.dumps(summary, ensure_ascii=False))
    if failures:
        print("FAILURES:", json.dumps(failures[:10], ensure_ascii=False))


if __name__ == "__main__":
    main()
