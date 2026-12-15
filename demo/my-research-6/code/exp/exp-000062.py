#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G15k8: complete triangle enumeration + exact maximum vertex-disjoint triangle packing.

Graph G (n=15, k=8):
  I = {i1,...,i7}                       (7 vertices, independent set)
  B = {x1,y1,x2,y2,x3,y3,x4,y4}
  E = { {i,b} : i in I, b in B }        (7*8 = 56 edges)
      U { {x_j,y_j} : j = 1..4 }        (4 matching edges)
  => m = 60 ; deg(i)=8 , deg(x_j)=deg(y_j)=7+1=8 => 8-regular ; n*k = 120 even.

Everything below is deterministic and complete (no sampling):
  * all C(15,3) = 455 triples are scanned for triangles;
  * the maximum vertex-disjoint triangle family is computed by an exhaustive DFS over
    independent sets of the triangle conflict graph, with admissible (never losing) bounds.
Protocol: PROGRESS lines + a final 'REPRO_RESULT: {...}' line.
"""

import json
import time

t_start = time.time()

I7 = ['i%d' % j for j in range(1, 8)]
X4 = ['x%d' % j for j in range(1, 5)]
Y4 = ['y%d' % j for j in range(1, 5)]
B = []
for j in range(4):
    B.append(X4[j])
    B.append(Y4[j])
V = I7 + B
n = len(V)
pos = {v: i for i, v in enumerate(V)}

adj = [[0] * n for _ in range(n)]
edges = []
for a in I7:
    for b in B:
        u, w = pos[a], pos[b]
        adj[u][w] = 1
        adj[w][u] = 1
        edges.append((u, w))
for j in range(4):
    u, w = pos[X4[j]], pos[Y4[j]]
    adj[u][w] = 1
    adj[w][u] = 1
    edges.append((u, w))
m = len(edges)
deg = [sum(adj[i]) for i in range(n)]

print('PROGRESS: ' + json.dumps({'stage': 'graph_built', 'n': n, 'm': m,
                                 'deg_set': sorted(set(deg))}))


# ---------------- graph6 (n <= 62) ----------------
def g6_encode(nv, A):
    bits = []
    for jj in range(1, nv):
        for ii in range(jj):
            bits.append(1 if A[ii][jj] else 0)
    while len(bits) % 6:
        bits.append(0)
    out = [chr(nv + 63)]
    for k in range(0, len(bits), 6):
        val = 0
        for b in bits[k:k + 6]:
            val = val * 2 + b
        out.append(chr(val + 63))
    return ''.join(out)


def g6_decode(s):
    nv = ord(s[0]) - 63
    bits = []
    for ch in s[1:]:
        val = ord(ch) - 63
        for sh in (5, 4, 3, 2, 1, 0):
            bits.append((val >> sh) & 1)
    A = [[0] * nv for _ in range(nv)]
    t = 0
    for jj in range(1, nv):
        for ii in range(jj):
            b = bits[t]
            t += 1
            A[ii][jj] = b
            A[jj][ii] = b
    return nv, A


# encoder self-test against two textbook values
K3 = [[0, 1, 1], [1, 0, 1], [1, 1, 0]]
P3 = [[0, 1, 0], [1, 0, 1], [0, 1, 0]]
assert g6_encode(3, K3) == 'Bw', g6_encode(3, K3)
assert g6_encode(3, P3) == 'Bg', g6_encode(3, P3)
g6 = g6_encode(n, adj)
n2, A2 = g6_decode(g6)
g6_roundtrip = (n2 == n and A2 == adj)

# ---------------- complete triangle scan ----------------
tris = []
for a in range(n):
    for b in range(a + 1, n):
        if not adj[a][b]:
            continue
        for c in range(b + 1, n):
            if adj[a][c] and adj[b][c]:
                tris.append((a, b, c))


def pair_of(t):
    s = set(t)
    for j in range(4):
        if pos[X4[j]] in s and pos[Y4[j]] in s:
            return j
    return -1


def vnames(t):
    return sorted(V[i] for i in t)


pair = [pair_of(t) for t in tris]
third_ok = True
for k, t in enumerate(tris):
    j = pair[k]
    if j < 0:
        third_ok = False
        continue
    rest = [V[i] for i in t if V[i] != X4[j] and V[i] != Y4[j]]
    if len(rest) != 1 or rest[0] not in I7:
        third_ok = False
per_j = [0, 0, 0, 0]
for j in pair:
    if j >= 0:
        per_j[j] += 1
print('PROGRESS: ' + json.dumps({'stage': 'triangles_enumerated', 'triangles': len(tris),
                                 'per_pair_j': per_j,
                                 'every_triangle_is_i_xj_yj': bool(third_ok)}))

# ---------------- exact maximum disjoint packing ----------------
tris.sort(key=lambda t: (pair_of(t), vnames(t)))
pair = [pair_of(t) for t in tris]
tv = [frozenset(t) for t in tris]
N = len(tris)


def bound_j(start, used_v):
    """admissible bound: a disjoint family uses pairwise distinct j's."""
    js = set()
    for k in range(start, N):
        if tv[k] & used_v:
            continue
        js.add(pair[k])
    return len(js)


best = [0]
best_sol = [None]
nodes1 = [0]


def dfs_max(start, used_v, cur):
    nodes1[0] += 1
    if len(cur) > best[0]:
        best[0] = len(cur)
        best_sol[0] = list(cur)
    b = min(bound_j(start, used_v), (n - len(used_v)) // 3)
    if len(cur) + b <= best[0]:
        return
    for k in range(start, N):
        if tv[k] & used_v:
            continue
        dfs_max(k + 1, used_v | tv[k], cur + [k])


dfs_max(0, frozenset(), [])
BEST = best[0]
witness = [vnames(tris[q]) for q in best_sol[0]]
witness_vertices = sorted(v for t in witness for v in t)
witness_ok = (len(set(witness_vertices)) == 3 * BEST)
print('PROGRESS: ' + json.dumps({'stage': 'max_packing_found', 'max_packing': BEST,
                                 'max_covered': 3 * BEST, 'witness': witness}))

# count all maximum packings (each one exactly once: successors have larger index)
cnt = [0]
nodes2 = [0]


def dfs_count(start, used_v, cur):
    nodes2[0] += 1
    if len(cur) == BEST:
        cnt[0] += 1
        return
    b = min(bound_j(start, used_v), (n - len(used_v)) // 3)
    if len(cur) + b < BEST:
        return
    for k in range(start, N):
        if tv[k] & used_v:
            continue
        dfs_count(k + 1, used_v | tv[k], cur + [k])


dfs_count(0, frozenset(), [])
print('PROGRESS: ' + json.dumps({'stage': 'packing_counted', 'n_maximum_packings': cnt[0],
                                 'dfs_nodes_maximise': nodes1[0], 'dfs_nodes_count': nodes2[0]}))

# independent upper-bound argument (does not use the DFS): at most one triangle per j
ub_ok = all(per_j[j] == 7 for j in range(4))
assert BEST == 4, BEST
assert witness_ok
assert not any(3 * 5 <= 3 * BEST and False)  # no-op, kept for readability
secs = round(time.time() - t_start, 3)

res = {
    'result': 'supports',
    'graph6': g6,
    'graph6_length': len(g6),
    'graph6_roundtrip_ok': bool(g6_roundtrip),
    'n': n,
    'k': 8,
    'm': m,
    'triangles': len(tris),
    'triangles_per_pair_j': per_j,
    'every_triangle_is_{i,x_j,y_j}': bool(third_ok),
    'max_packing': BEST,
    'max_covered_vertices': 3 * BEST,
    'n_maximum_packings': cnt[0],
    'witness_family': witness,
    'witness_vertex_set': witness_vertices,
    'upper_bound_argument': 'every triangle contains exactly one pair {x_j,y_j}; two triangles with the same j share x_j, so a vertex-disjoint family has pairwise distinct j and size <= 4; hence at most 12 vertices can be covered, never 13',
    'upper_bound_per_j_counts_7_each': bool(ub_ok),
    'bound': 'triangles=28, max_packing=4, max_covered=12',
    'strategy': 'incremental+pruning (complete DFS over independent sets of the triangle conflict graph)',
    'scaling': {'C(15,3)_triples_scanned': 455, 'triangles': len(tris),
                'dfs_nodes_maximise': nodes1[0], 'dfs_nodes_count': nodes2[0],
                'seconds': secs},
}
print('REPRO_RESULT: ' + json.dumps(res, ensure_ascii=False))
