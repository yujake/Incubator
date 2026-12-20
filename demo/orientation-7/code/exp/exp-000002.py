"""exp-000002.py -- E 数值实验：G = complement(2K_{3,3}) on 12 vertices.

被检验命题（claim）：
  设 G 是 12 顶点简单图，为两个不交 K_{3,3} 的并的补图；则
  (i) δ(G) = 8；
  (ii) G 存在 K_3-因子；
  (iii) G 的每个三角形 T 都满足 δ(G−T) ≤ 5，且最大值恰为 5
        （从而不存在任何三角形 T 使 δ(G−T) ≥ 2(n−3)/3 = 6）。

做法：
  (1) 由 2K_{3,3} 的边集（两段完整二分 K_{3,3}，共 18 条边）取补构造 G，
      断言简单、全部顶点度 8。
  (2) 枚举全部 C(12,3)=220 个三元组，判定哪些是 G 的三角形；
      对每个三角形 T 逐一算 δ(G−T)=min_{v∉T} |N(v)\\T|，取最大。
  (3) 精确覆盖回溯判定 K_3-因子（顶点不交三角形划分），给出一组具体分解，
      并计数（带上限 CAP）。
  (4) stdout: 每阶段一行 PROGRESS，末尾一行 REPRO_RESULT。
"""
import itertools
import json
import time

N = 12
t0 = time.time()


def sec():
    return round(time.time() - t0, 3)


# ---------- (0) 构造 G = complement(2K_{3,3}) ----------
# 两个不交 K_{3,3}: 顶点 {0,1,2}x{3,4,5} 与 {6,7,8}x{9,10,11}
k33_edges = [(a, b) for a in (0, 1, 2) for b in (3, 4, 5)] + \
            [(a, b) for a in (6, 7, 8) for b in (9, 10, 11)]
base = set(frozenset(e) for e in k33_edges)
assert len(base) == 18, len(base)

adj = [set() for _ in range(N)]
for i in range(N):
    for j in range(i + 1, N):
        if frozenset((i, j)) not in base:
            adj[i].add(j)
            adj[j].add(i)

# 简单图检查 + 度数检查
simple = all((i not in adj[i]) and all(i in adj[j] for j in adj[i])
             for i in range(N))
degs = [len(adj[i]) for i in range(N)]
edges = sum(degs) // 2
delta = min(degs)
maxdeg = max(degs)
print("PROGRESS: " + json.dumps({
    "stage": "construct", "sec": sec(), "simple": simple,
    "degrees": degs, "delta": delta, "maxdeg": maxdeg,
    "edges": edges}), flush=True)
assert simple, "构造出的图不是简单图"
assert delta == 8 and maxdeg == 8, "度数断言失败: %r" % (degs,)

# ---------- (1) 三角形枚举 + δ(G−T) ----------
all_triples = list(itertools.combinations(range(N), 3))
assert len(all_triples) == 220, len(all_triples)

triangles = []
for (a, b, c) in all_triples:
    if (b in adj[a]) and (c in adj[a]) and (c in adj[b]):
        triangles.append((a, b, c))

delta_after = {}
hist = {}
type_hist = {}
for T in triangles:
    Ts = set(T)
    d = min(len(adj[v] - Ts) for v in range(N) if v not in Ts)
    delta_after[T] = d
    hist[d] = hist.get(d, 0) + 1
    parts = sorted(set(v // 3 for v in T))
    tp = "within_part" if len(parts) == 1 else "two_in_one_part"
    type_hist[tp] = type_hist.get(tp, 0) + 1

max_delta_after = max(delta_after.values())
argmax_T = [list(T) for T, d in delta_after.items() if d == max_delta_after]
print("PROGRESS: " + json.dumps({
    "stage": "triangles", "sec": sec(),
    "triples_checked": len(all_triples), "triangles": len(triangles),
    "triangle_type_hist": type_hist,
    "delta_after_hist": {str(k): v for k, v in sorted(hist.items())},
    "max_delta_after": max_delta_after,
    "argmax_triangle": argmax_T[0]}), flush=True)

# ---------- (2) K_3-因子：精确覆盖回溯 ----------
tri_by_v = [[] for _ in range(N)]
for T in triangles:
    for v in T:
        tri_by_v[v].append(T)

FULL = (1 << N) - 1


def find_factor():
    chosen = []

    def bt(mask):
        if mask == FULL:
            return list(chosen)
        v = 0
        while (mask >> v) & 1:
            v += 1
        for T in tri_by_v[v]:
            tm = (1 << T[0]) | (1 << T[1]) | (1 << T[2])
            if tm & mask:
                continue
            chosen.append(T)
            r = bt(mask | tm)
            if r is not None:
                return r
            chosen.pop()
        return None

    return bt(0)


factor = find_factor()

CAP = 100000
cnt = [0]


def count_factors():
    def bt(mask):
        if cnt[0] >= CAP:
            return
        if mask == FULL:
            cnt[0] += 1
            return
        v = 0
        while (mask >> v) & 1:
            v += 1
        for T in tri_by_v[v]:
            tm = (1 << T[0]) | (1 << T[1]) | (1 << T[2])
            if tm & mask:
                continue
            bt(mask | tm)

    bt(0)


count_factors()
print("PROGRESS: " + json.dumps({
    "stage": "k3_factor", "sec": sec(),
    "has_k3_factor": factor is not None,
    "k3_factor": [list(T) for T in factor] if factor else None,
    "k3_factor_count": cnt[0], "count_capped": cnt[0] >= CAP}), flush=True)

# ---------- (3) 结论 ----------
violations = []
if not (delta == 8 and maxdeg == 8):
    violations.append({"kind": "degree_not_8", "degrees": degs})
bad = [T for T, d in delta_after.items() if d >= 6]
if bad:
    Tb = bad[0]
    violations.append({"kind": "exists_triangle_with_delta_ge_6",
                       "triangle": list(Tb), "delta_after": delta_after[Tb],
                       "count_of_such": len(bad)})
if factor is None:
    violations.append({"kind": "no_k3_factor"})
if max_delta_after != 5:
    violations.append({"kind": "max_delta_after_not_5",
                       "max_delta_after": max_delta_after})

result = "supports" if not violations else "refutes"

observations = {
    "n": N,
    "edges": edges,
    "degrees": degs,
    "delta": delta,
    "maxdeg": maxdeg,
    "simple": simple,
    "triples_checked": len(all_triples),
    "triangles": len(triangles),
    "triangle_type_hist": type_hist,
    "delta_after_hist": {str(k): v for k, v in sorted(hist.items())},
    "max_delta_after": max_delta_after,
    "argmax_triangle": argmax_T[0],
    "argmax_triangle_count": len(argmax_T),
    "has_k3_factor": factor is not None,
    "k3_factor": [list(T) for T in factor] if factor else None,
    "k3_factor_count": cnt[0],
    "k3_factor_count_capped": cnt[0] >= CAP,
    "threshold_2n3": 2 * N // 3,
    "threshold_after_delete": 2 * (N - 3) // 3,
}

out = {
    "result": result,
    "bound": {"n": N, "triples_checked": len(all_triples),
              "triangles": len(triangles)},
    "strategy": "brute-force over all C(12,3) triples + exact-cover backtracking for K_3-factor",
    "scaling": [{"stage": "construct", "sec": 0.0},
                {"stage": "triangles", "sec": sec()},
                {"stage": "k3_factor", "sec": sec()}],
    "observations": observations,
}
if violations:
    out["counterexample"] = violations[0]
    out["violations"] = violations

print("REPRO_RESULT: " + json.dumps(out), flush=True)
