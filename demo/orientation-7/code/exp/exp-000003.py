"""exp-000003.py -- E 数值实验：好三角形引理（攻击计划 000001 子目标 s2）的反例。

被检验命题（claim）：
  设 k >= 2 为整数、n = 3k，G 为 n 顶点简单图且 delta(G) >= 2k；
  则 G 存在三角形 T 使 delta(G - T) >= 2k - 2。

做法（反例优先：先在 k=4, n=12 上构造）：
  (1) G = complement(2K_{3,3})（12 顶点）：非边恰为两段不交的 K_{3,3}
      (PARTS[0]-PARTS[1]) 与 (PARTS[2]-PARTS[3])；断言简单、delta(G)=8=2k。
  (2) 枚举全部 C(12,3)=220 个三元组，判定哪些是 G 的三角形；
      对每个三角形 T 算 delta(G-T) = min_{v not in T} |N(v) minus T|；
      若 max_T delta(G-T) < 2k-2 = 6，则这一个 G 反驳该命题。
  (3) 判定 G 是否有 K_3-因子（回溯精确覆盖），记下具体分解与计数。
  (4) stdout：每阶段一行 PROGRESS，末尾一行 REPRO_RESULT。
"""
import itertools
import json
import time

N = 12
K = 4
PARTS = ((0, 1, 2), (3, 4, 5), (6, 7, 8), (9, 10, 11))
THRESHOLD_AFTER = 2 * K - 2


def build_graph():
    nonedges = set()
    for u in PARTS[0]:
        for v in PARTS[1]:
            nonedges.add((u, v))
    for u in PARTS[2]:
        for v in PARTS[3]:
            nonedges.add((u, v))
    adj = [set() for _ in range(N)]
    edges = 0
    for u in range(N):
        for v in range(u + 1, N):
            if (u, v) not in nonedges:
                adj[u].add(v)
                adj[v].add(u)
                edges += 1
    return adj, edges


def find_triangles(adj):
    tris = []
    for a, b, c in itertools.combinations(range(N), 3):
        if b in adj[a] and c in adj[a] and c in adj[b]:
            tris.append((a, b, c))
    return tris


def delta_after(adj, tri):
    tset = set(tri)
    return min(len(adj[v] - tset) for v in range(N) if v not in tset)


def k3_factor(adj, tris, cap=100000):
    tri_of = [[] for _ in range(N)]
    for t in tris:
        for v in t:
            tri_of[v].append(t)
    covered = [False] * N
    chosen = []
    first = [None]
    count = [0]
    capped = [False]

    def rec():
        if capped[0]:
            return
        v = next((i for i in range(N) if not covered[i]), None)
        if v is None:
            count[0] += 1
            if first[0] is None:
                first[0] = [list(t) for t in chosen]
            if count[0] >= cap:
                capped[0] = True
            return
        for t in tri_of[v]:
            if not (covered[t[0]] or covered[t[1]] or covered[t[2]]):
                covered[t[0]] = covered[t[1]] = covered[t[2]] = True
                chosen.append(t)
                rec()
                chosen.pop()
                covered[t[0]] = covered[t[1]] = covered[t[2]] = False
                if capped[0]:
                    return

    rec()
    return first[0], count[0], capped[0]


def main():
    t0 = time.time()
    adj, edges = build_graph()
    degs = [len(adj[v]) for v in range(N)]
    simple = all(v not in adj[v] for v in range(N)) and \
        all((w in adj[v]) == (v in adj[w]) for v in range(N) for w in range(N))
    delta, maxdeg = min(degs), max(degs)
    print('PROGRESS: ' + json.dumps({
        'stage': 'construct', 'sec': round(time.time() - t0, 3),
        'simple': simple, 'degrees': degs, 'delta': delta, 'maxdeg': maxdeg,
        'edges': edges, 'threshold_2k': 2 * K}), flush=True)

    tris = find_triangles(adj)
    deltas = [delta_after(adj, t) for t in tris]
    hist = {}
    for d in deltas:
        hist[str(d)] = hist.get(str(d), 0) + 1
    max_after = max(deltas) if deltas else None
    argmax = [list(t) for t, d in zip(tris, deltas) if d == max_after][:5]
    print('PROGRESS: ' + json.dumps({
        'stage': 'triangles', 'sec': round(time.time() - t0, 3),
        'triples_checked': 220, 'triangles': len(tris),
        'delta_after_hist': hist, 'max_delta_after': max_after,
        'threshold_after': THRESHOLD_AFTER,
        'some_T_reaches_threshold': bool(tris) and max_after >= THRESHOLD_AFTER}),
        flush=True)

    first, cnt, capped = k3_factor(adj, tris)
    print('PROGRESS: ' + json.dumps({
        'stage': 'k3_factor', 'sec': round(time.time() - t0, 3),
        'has_k3_factor': first is not None, 'k3_factor': first,
        'k3_factor_count': cnt, 'count_capped': capped}), flush=True)

    refuted = bool(delta >= 2 * K and tris and max_after < THRESHOLD_AFTER)
    obs = {
        'n': N, 'k': K, 'edges': edges, 'degrees': degs, 'delta': delta,
        'maxdeg': maxdeg, 'simple': simple,
        'threshold_delta_2k': 2 * K,
        'triples_checked': 220, 'triangles': len(tris),
        'delta_after_hist': hist, 'max_delta_after': max_after,
        'threshold_after_delete': THRESHOLD_AFTER,
        'argmax_triangle_samples': argmax,
        'has_k3_factor': first is not None, 'k3_factor': first,
        'k3_factor_count': cnt, 'k3_factor_count_capped': capped,
    }
    out = {
        'result': 'refutes' if refuted else 'supports',
        'bound': {'n': N, 'k': K, 'triples_checked': 220, 'triangles': len(tris)},
        'strategy': ('counterexample witness: complement(2K_{3,3}) + brute force over all '
                     'C(12,3) triples + exact-cover backtracking for K_3-factor'),
        'scaling': [{'stage': 'n=12', 'sec': round(time.time() - t0, 3)}],
        'observations': obs,
    }
    if refuted:
        out['counterexample'] = {
            'n': N, 'k': K,
            'graph': 'complement of 2*K_{3,3} on 12 vertices (nonedges = PARTS[0]xPARTS[1] and PARTS[2]xPARTS[3])',
            'delta_G': delta, 'required_delta_2k': 2 * K,
            'triangles_total': len(tris),
            'max_delta_after_T': max_after,
            'required_delta_after_T': THRESHOLD_AFTER,
            'k3_factor': first,
        }
    print('REPRO_RESULT: ' + json.dumps(out), flush=True)
    print('TOTAL_SEC: ' + str(round(time.time() - t0, 3)), flush=True)


if __name__ == '__main__':
    main()
