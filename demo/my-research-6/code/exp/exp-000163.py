#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E: g(n) 实测（n<=8）v2 —— 修正 v1 的枚举剪枝 bug（v1 把 K4 报成不存在）。

口径（与在册一致）：
  𝒢(n,k) = n 顶点、连通、无桥、k-正则 的简单图族（2<=k<=n-1，nk 偶）；
  p(G)   = 最小 m，使 G 的边可定向、且每个顶点都落在长度不超过 m 的有向圈上
           （简单图的定向里没有有向 2-圈 ⇒ p(G) >= 3）；
  f(n,k) = max{p(G) : G in 𝒢(n,k)}（族空记 None）；
  g(n)   = min{k>=1 : 𝒢(n,k) 非空 且 f(n,k)=3}。
待核对预测：偶 n: g(n)=n/2+1；奇 n: g(n)=min{k>n/2 : k 偶}。

方法：
 A. 标号枚举 k-正则简单图：逐顶点 u 选邻域（只连 u 以上的顶点），
    剪枝 rem[v] <= n-u-2（v>u 的余度必须能由 {u+1..n-1}\\{v} 这 n-u-2 个顶点填满）；
    过滤连通、无桥；WL 3 轮颜色细化分桶 + 回溯同构测试去重 => 全部同构类（每类留代表）。
 B. 每类精确算 p(G)：m=3..n 依次判「存在定向使每顶点落在长度<=m 的有向圈上」。
    判定 = 有向圈覆盖回溯：取第一个未覆盖顶点 v，枚举含 v 的简单圈（长度<=m）的两种环向，
    与已定弧相容则落弧并标记覆盖，dfs。完备性：任一合格定向 O 里，为每个顶点取一条见证
    有向圈，其并集两两弧相容（都在 O 里），且 DFS 在每步都会把「当前首个未覆盖顶点」的
    那条见证圈试到 ⇒ 不会被误剪。
 C. 交叉核对：(a) p=3 判定 vs 2^|E| 全定向暴力（|E|<=BRUTE3_EDGE_CAP）；(b) 完整 p vs 暴力（|E|<=BRUTEP_EDGE_CAP）；
   两个门限一律取下面这两个常量、不写死数字（v5：原 docstring 写死 12/13 与常量 16 不一致，是 V 第 10 轮点出的第二处缺陷）。
    (c) 每个见证定向独立复核：弧都是 G 的边、每条边恰好一个方向、每顶点在有向圈上且
    (有向 BFS) 最短回归圈长 <= p。
 D. 输出 PROGRESS / REPRO_RESULT；完整证书（逐图边表 + 见证定向 + 校验结果）落
    out/e-gn/certificate-v2.json。
"""
import json
import os
import time
import traceback
from collections import deque
from itertools import combinations

T0 = time.time()
OUTDIR = os.path.join("out", "e-gn")
os.makedirs(OUTDIR, exist_ok=True)

NMAX = 8
NODE_CAP = 3000000
BRUTE3_EDGE_CAP = 16
BRUTEP_EDGE_CAP = 16   # v3：抬到 16 边，让 f(8,4)=4 的「p>3」由 2^16 全定向暴力独立核验，不只靠回溯

LANDMARK_TOTALS = {  # 搜索空间汇总数的手工地标（V 第 ③ 项要求在代码里能读到这两个数）
    # 46935 = 下面 18 个 (n,k) 块的标号图张数之和；19355 = 最大单块（n=8,k=3 与 n=8,k=4）；31 = 同构类总数
    # 运行时由 sum(labeled_table.values()) / max(labeled_table.values()) 现算并与本表逐项比较，不一致即 result=inconclusive
    "total_labeled": 46935, "max_block": 19355, "total_classes": 31,
}
KNOWN_LABELED = {  # 独立组合事实（v3 修正：v1/v2 表里 (6,2) 与 (6,5) 两格写错，导致假 inconclusive）
    # 2-正则标号图按圈长分解计数；k-正则的标号数 = 其补 (n-1-k)-正则的标号数（补图是双射）
    (3, 2): 1, (4, 2): 3, (4, 3): 1, (5, 2): 12, (5, 4): 1,
    (6, 2): 70, (6, 3): 70, (6, 4): 15, (6, 5): 1,
    (7, 2): 465, (7, 4): 465, (7, 6): 1,
    (8, 2): 3507, (8, 3): 19355, (8, 4): 19355, (8, 5): 3507, (8, 6): 105, (8, 7): 1,
}
KNOWN_CLASSES = {  # 文献值（A002851 连通 3-正则：1,2,5,19,85；A006820 连通 4-正则：1,1,2,6,16）
    (4, 3): 1, (6, 3): 2, (8, 3): 5, (5, 4): 1, (6, 4): 1, (7, 4): 2, (8, 4): 6,
    (3, 2): 1, (5, 2): 1, (6, 2): 1, (7, 2): 1, (8, 2): 1,
}


def pred_g(n):
    if n % 2 == 0:
        return n // 2 + 1
    k = n // 2 + 1
    return k if k % 2 == 0 else k + 1


def bits_of(x):
    out = []
    while x:
        b = x & -x
        out.append(b.bit_length() - 1)
        x ^= b
    return out


def popcount(x):
    return bin(x).count("1")


def edge_list(adj, n):
    return [(u, v) for u in range(n) for v in range(u + 1, n) if (adj[u] >> v) & 1]


# ---------------- A. 标号枚举 + 过滤 + 同构类去重 ----------------

def enum_labeled_regular(n, k):
    """枚举全部标号 k-正则简单图（邻接位掩码元组）。"""
    res = []
    rem = [k] * n
    adj = [0] * n

    def rec(u):
        if u == n:
            res.append(tuple(adj))
            return
        need = rem[u]
        cand = [v for v in range(u + 1, n) if rem[v] > 0]
        if need < 0 or need > len(cand):
            return
        lim = n - u - 2
        for comb in combinations(cand, need):
            for v in comb:
                adj[u] |= 1 << v
                adj[v] |= 1 << u
                rem[v] -= 1
            ok = True
            for v in range(u + 1, n):
                if rem[v] > lim:
                    ok = False
                    break
            if ok:
                rec(u + 1)
            for v in comb:
                adj[u] &= ~(1 << v)
                adj[v] &= ~(1 << u)
                rem[v] += 1

    rec(0)
    return res


def connected(adj, n):
    seen = 1
    stack = [0]
    while stack:
        u = stack.pop()
        for v in bits_of(adj[u] & ~seen):
            seen |= 1 << v
            stack.append(v)
    return seen == (1 << n) - 1


def bridgeless(adj, n):
    """每条边都在某个圈上 <=> 删去它后两端仍连通。"""
    for (a, b) in edge_list(adj, n):
        seen = 1 << a
        stack = [a]
        while stack:
            u = stack.pop()
            for v in bits_of(adj[u] & ~seen):
                if (u == a and v == b) or (u == b and v == a):
                    continue
                seen |= 1 << v
                stack.append(v)
        if not ((seen >> b) & 1):
            return False
    return True


def wl_hash(adj, n, rounds=3):
    col = [popcount(adj[v]) for v in range(n)]
    for _ in range(rounds):
        sig = [(col[v], tuple(sorted(col[u] for u in bits_of(adj[v])))) for v in range(n)]
        table = {s: i for i, s in enumerate(sorted(set(sig)))}
        col = [table[s] for s in sig]
    return tuple(sorted(col))


def isomorphic(a1, a2, n):
    if sorted(popcount(a1[v]) for v in range(n)) != sorted(popcount(a2[v]) for v in range(n)):
        return False
    order = sorted(range(n), key=lambda v: (-popcount(a1[v]), v))
    mp = {}
    used = set()

    def rec(i):
        if i == n:
            return True
        u = order[i]
        for w in range(n):
            if w in used:
                continue
            if popcount(a1[u]) != popcount(a2[w]):
                continue
            ok = True
            for j in range(i):
                uu = order[j]
                ww = mp[uu]
                if ((a1[u] >> uu) & 1) != ((a2[w] >> ww) & 1):
                    ok = False
                    break
            if ok:
                mp[u] = w
                used.add(w)
                if rec(i + 1):
                    return True
                used.discard(w)
                del mp[u]
        return False

    return rec(0)


# ---------------- B. 精确算 p(G) ----------------

class _Cap(Exception):
    pass


def enum_cycles(adj, n, maxlen):
    """全部简单圈（长度 3..maxlen），每个圈只记一次（最小顶点开头、定向归一）。"""
    out = []
    seen = set()

    def dfs(path):
        v = path[-1]
        for w in bits_of(adj[v]):
            if w == path[0]:
                if 3 <= len(path) <= maxlen:
                    key = tuple(path)
                    rkey = (path[0],) + tuple(reversed(path[1:]))
                    if key not in seen and rkey not in seen:
                        seen.add(key)
                        out.append(key)
            elif w > path[0] and w not in path and len(path) < maxlen:
                dfs(path + [w])

    for s in range(n):
        dfs([s])
    return out


def decide_le(n, cycles, m, node_cap=NODE_CAP):
    """存在定向使每顶点落在长度<=m 的有向圈上？返回 (True, arcs)/(False, None)/(None, None)。"""
    per = [[] for _ in range(n)]
    for cyc in cycles:
        L = len(cyc)
        if L > m:
            continue
        mask = 0
        for v in cyc:
            mask |= 1 << v
        for orient in (cyc, (cyc[0],) + tuple(reversed(cyc[1:]))):
            arcs = tuple((orient[i], orient[(i + 1) % L]) for i in range(L))
            for v in cyc:
                per[v].append((arcs, mask))
    full = (1 << n) - 1
    nodes = [0]

    def rec(covered, cur):
        nodes[0] += 1
        if nodes[0] > node_cap:
            raise _Cap()
        if covered == full:
            return list(cur)
        v = 0
        while (covered >> v) & 1:
            v += 1
        for arcs, cmask in per[v]:
            new = []
            ok = True
            for (a, b) in arcs:
                if (a, b) in cur:
                    continue
                if (b, a) in cur:
                    ok = False
                    break
                new.append((a, b))
            if not ok:
                continue
            for x in new:
                cur.add(x)
            got = rec(covered | cmask, cur)
            if got is not None:
                return got
            for x in new:
                cur.discard(x)
        return None

    try:
        res = rec(0, set())
    except _Cap:
        return None, None
    if res is None:
        return False, None
    return True, res


def complete_orientation(adj, n, arcs):
    """把部分弧补成整张 G 的定向：未定的边一律按 小号->大号 定。"""
    used = {}
    for (a, b) in arcs:
        used[(min(a, b), max(a, b))] = (a, b)
    full = []
    for (a, b) in edge_list(adj, n):
        full.append(used.get((a, b), (a, b)))
    return full


def exact_p(n, cycles):
    """返回 (p, partial_arcs, note)。"""
    for m in range(3, n + 1):
        ok, arcs = decide_le(n, cycles, m)
        if ok is None:
            return None, None, "node_cap_at_m=%d" % m
        if ok:
            return m, arcs, "min_m"
    return None, None, "no_m_up_to_n"


def verify_witness(n, adj, arcs, m):
    """独立复核一个完整定向：弧都是 G 的边、每条边恰好一个方向、每顶点最短有向回归圈 <= m。"""
    problems = []
    adjd = [[] for _ in range(n)]
    used = {}
    for (a, b) in arcs:
        if not ((adj[a] >> b) & 1):
            problems.append("arc_not_edge:%d>%d" % (a, b))
            continue
        key = (min(a, b), max(a, b))
        if key in used:
            problems.append("edge_two_directions:%d-%d" % key)
        used[key] = (a, b)
        adjd[a].append(b)
    if len(used) != len(edge_list(adj, n)):
        problems.append("edges_not_all_oriented:%d_of_%d" % (len(used), len(edge_list(adj, n))))
    lens = []
    for v in range(n):
        best = _shortest_dir_cycle(n, adjd, v)
        if best is None:
            problems.append("vertex_off_any_directed_cycle:%d" % v)
            lens.append(None)
        else:
            lens.append(best)
    vals = [x for x in lens if x is not None]
    if vals and max(vals) > m:
        problems.append("max_cycle_len_%d_gt_%d" % (max(vals), m))
    return (len(problems) == 0), problems, lens


def _shortest_dir_cycle(n, adjd, s):
    dist = {s: 0}
    dq = deque([s])
    while dq:
        u = dq.popleft()
        for w in adjd[u]:
            if w == s:
                if dist[u] + 1 >= 3:
                    return dist[u] + 1
            elif w not in dist:
                dist[w] = dist[u] + 1
                dq.append(w)
    return None


# ---------------- C. 暴力交叉核对 ----------------

def brute_le3(n, adj):
    """2^|E| 全定向暴力：存在定向使每顶点落在有向 3-圈上？位=1 表示 小号->大号。"""
    E = edge_list(adj, n)
    idx = {e: i for i, e in enumerate(E)}
    full = (1 << n) - 1
    tris = []
    for (a, b, c) in combinations(range(n), 3):
        if ((adj[a] >> b) & 1) and ((adj[a] >> c) & 1) and ((adj[b] >> c) & 1):
            ones1 = zeros1 = ones2 = zeros2 = 0
            for (u, v) in ((a, b), (b, c), (c, a)):
                bit = 1 << idx[(min(u, v), max(u, v))]
                if u < v:
                    ones1 |= bit
                else:
                    zeros1 |= bit
            for (u, v) in ((a, c), (c, b), (b, a)):
                bit = 1 << idx[(min(u, v), max(u, v))]
                if u < v:
                    ones2 |= bit
                else:
                    zeros2 |= bit
            tris.append(((1 << a) | (1 << b) | (1 << c), ones1, zeros1, ones2, zeros2))
    for mask in range(1 << len(E)):
        cov = 0
        for (vset, o1, z1, o2, z2) in tris:
            if (mask & o1) == o1 and (mask & z1) == 0:
                cov |= vset
            elif (mask & o2) == o2 and (mask & z2) == 0:
                cov |= vset
        if cov == full:
            return True
    return False


def brute_p(n, adj, cycles):
    """2^|E| 全定向暴力算 p(G)。"""
    E = edge_list(adj, n)
    idx = {e: i for i, e in enumerate(E)}
    cinfo = []
    for cyc in cycles:
        L = len(cyc)
        for orient in (cyc, (cyc[0],) + tuple(reversed(cyc[1:]))):
            ones = zeros = 0
            for i in range(L):
                u, v = orient[i], orient[(i + 1) % L]
                bit = 1 << idx[(min(u, v), max(u, v))]
                if u < v:
                    ones |= bit
                else:
                    zeros |= bit
            vset = 0
            for v in cyc:
                vset |= 1 << v
            cinfo.append((L, ones, zeros, vset))
    best = None
    for mask in range(1 << len(E)):
        per = [None] * n
        for (L, ones, zeros, vset) in cinfo:
            if (mask & ones) != ones or (mask & zeros) != 0:
                continue
            for v in bits_of(vset):
                if per[v] is None or L < per[v]:
                    per[v] = L
        if any(x is None for x in per):
            continue
        mx = max(per)
        if best is None or mx < best:
            best = mx
    return best


# ---------------- D. 主流程 ----------------

def main():
    ck = {"brute_m3_checked": 0, "brute_m3_mismatch": 0,
          "brute_p_checked": 0, "brute_p_mismatch": 0,
          "witness_checked": 0, "witness_bad": 0,
          "known_labeled_checked": 0, "known_labeled_mismatch": 0,
          "known_classes_checked": 0, "known_classes_mismatch": 0,
          "orbit_checked": 0, "orbit_total_mismatch": 0, "orbit_regression": [],
          "complement_checked": 0, "complement_mismatch": 0, "complement_regression": [],
          "label_regression": []}
    per_nk = []
    scal = []
    witness_table = {}
    labeled_counts = {}   # (n,k) -> 标号 k-正则简单图张数（供补图双射核对，不重算一遍）

    for n in range(3, NMAX + 1):
        for k in range(2, n):
            if (n * k) % 2:
                continue
            t0 = time.time()
            labeled = enum_labeled_regular(n, k)
            if (n, k) in KNOWN_LABELED:
                ck["known_labeled_checked"] += 1
                if len(labeled) != KNOWN_LABELED[(n, k)]:
                    ck["known_labeled_mismatch"] += 1
                    ck["label_regression"].append(
                        {"n": n, "k": k, "got": len(labeled), "known": KNOWN_LABELED[(n, k)]})
            classes = []
            for adj in labeled:
                if not connected(adj, n):
                    continue
                if not bridgeless(adj, n):
                    continue
                h = wl_hash(adj, n)
                dup = False
                for (h2, rep) in classes:
                    if h2 == h and isomorphic(adj, rep, n):
                        dup = True
                        break
                if not dup:
                    classes.append((h, adj))
            reps = [r for (_h, r) in classes]
            labeled_counts[(n, k)] = len(labeled)
            # 完备性机械核对 1（补图双射）：标号 k-正则 ⊆ 标号 (n-1-k)-正则，G -> complement(G)
            if (n, n - 1 - k) in labeled_counts:
                ck["complement_checked"] += 1
                if labeled_counts[(n, n - 1 - k)] != len(labeled):
                    ck["complement_mismatch"] += 1
                    ck["complement_regression"].append({"n": n, "k": k, "got": len(labeled)})
            # 完备性机械核对 2（去重的正确性）：留下的代表必须两两不同构
            bad_pair = sum(1 for i in range(len(reps)) for j in range(i + 1, len(reps))
                           if isomorphic(reps[i], reps[j], n))
            ck["orbit_checked"] += 1
            if bad_pair:
                ck["orbit_total_mismatch"] += 1
                ck["orbit_regression"].append({"n": n, "k": k, "iso_rep_pairs": bad_pair})
            row = {"n": n, "k": k, "labeled": len(labeled), "classes": len(reps),
                   "nbr_classes": len(classes), "graphs": []}
            if (n, k) in KNOWN_CLASSES:
                ck["known_classes_checked"] += 1
                if len(reps) != KNOWN_CLASSES[(n, k)]:
                    ck["known_classes_mismatch"] += 1
            if not reps:
                row["empty"] = True
                row["f"] = None
            else:
                f = None
                weird = False
                for gi, rep in enumerate(reps):
                    E = edge_list(rep, n)
                    cycles = enum_cycles(rep, n, n)
                    p, part, note = exact_p(n, cycles)
                    entry = {"idx": gi, "n": n, "k": k, "num_edges": len(E),
                             "edges": [list(e) for e in E],
                             "adj_masks": list(rep),
                             "num_cycles": len(cycles),
                             "p": p, "note": note, "deg": k}
                    if isinstance(p, int):
                        full = complete_orientation(rep, n, part)
                        okv, probs, lens = verify_witness(n, rep, full, p)
                        ck["witness_checked"] += 1
                        if not okv:
                            ck["witness_bad"] += 1
                        entry["witness_orientation"] = [[a, b] for (a, b) in full]
                        entry["witness_ok"] = okv
                        entry["cycle_lengths"] = lens
                        if probs:
                            entry["witness_problems"] = probs
                        if f is None or (isinstance(f, int) and p > f):
                            f = p
                    else:
                        weird = True
                        entry["witness_orientation"] = None
                        if f is None:
                            f = p
                    if len(E) <= BRUTE3_EDGE_CAP:
                        b3 = brute_le3(n, rep)
                        ck["brute_m3_checked"] += 1
                        entry["brute_m3"] = b3
                        if isinstance(p, int) and (p == 3) != b3:
                            ck["brute_m3_mismatch"] += 1
                            entry["brute_m3_mismatch"] = True
                    if len(E) <= BRUTEP_EDGE_CAP:
                        bp = brute_p(n, rep, cycles)
                        ck["brute_p_checked"] += 1
                        entry["brute_p"] = bp
                        if p != bp:
                            ck["brute_p_mismatch"] += 1
                            entry["brute_p_mismatch"] = True
                    row["graphs"].append(entry)
                row["f"] = f
                row["weird_p"] = weird
            per_nk.append(row)
            witness_table["%d,%d" % (n, k)] = {
                "classes": len(reps),
                "labeled": len(labeled),
                "p_per_class": [g.get("p") for g in row["graphs"]],
                "f": row.get("f"),
                "witness_ok": [g.get("witness_ok") for g in row["graphs"]],
                "witness_orientation_per_class": [g.get("witness_orientation") for g in row["graphs"]],
            }
            sec = round(time.time() - t0, 2)
            scal.append({"n": n, "k": k, "labeled": len(labeled), "classes": len(reps), "sec": sec})
            print("PROGRESS: " + json.dumps(
                {"n": n, "k": k, "labeled": len(labeled), "classes": len(reps),
                 "f": row.get("f"), "empty": bool(row.get("empty")), "sec": sec},
                ensure_ascii=False), flush=True)

    gtab = {}
    for n in range(3, NMAX + 1):
        cands = [r["k"] for r in per_nk if r["n"] == n and r["f"] == 3]
        gtab[str(n)] = (min(cands) if cands else None)

    mism = []
    for n in range(3, NMAX + 1):
        pred = pred_g(n)
        meas = gtab.get(str(n))
        if meas != pred:
            mism.append({"n": n, "measured_g": meas, "predicted_g": pred})

    unknown = ["%d,%d" % (r["n"], r["k"]) for r in per_nk if r.get("f") is None and not r.get("empty")]
    weird = ["%d,%d" % (r["n"], r["k"]) for r in per_nk if r.get("weird_p")]

    # 边界处理机械核对（V 第 5 项）：p>3 是**否证**（不存在这样的定向）⇒ 必须落在被 2^|E| 暴力核过的门限内；
    # p=3 是**肯定** ⇒ 由显式见证定向 + verify_witness 独立复核支撑，不依赖暴力。
    p_gt3_edges = [len(g["edges"]) for r in per_nk for g in r["graphs"]
                   if isinstance(g.get("p"), int) and g["p"] > 3]
    p3_over = [[r["n"], r["k"], g["idx"], len(g["edges"])] for r in per_nk for g in r["graphs"]
               if g.get("p") == 3 and len(g["edges"]) > BRUTEP_EDGE_CAP]
    boundary = {
        "num_classes": sum(r["classes"] for r in per_nk),
        "p_gt3_classes": len(p_gt3_edges),
        "p_gt3_max_edges": (max(p_gt3_edges) if p_gt3_edges else None),
        "brute_cap_full_p": BRUTEP_EDGE_CAP,
        "p_gt3_all_within_brute_cap": all(e <= BRUTEP_EDGE_CAP for e in p_gt3_edges),
        "p3_classes_over_cap": p3_over,
        "p3_basis": "p>=3 恒真（简单图定向无有向 2-圈）；p<=3 由见证定向 + verify_witness 复核（每顶点落在有向 3-圈上）",
        "boundary_ok": all(e <= BRUTEP_EDGE_CAP for e in p_gt3_edges),
    }

    if (ck["brute_m3_mismatch"] or ck["brute_p_mismatch"] or ck["witness_bad"]
            or ck["known_labeled_mismatch"] or ck["known_classes_mismatch"] or unknown or weird):
        result = "inconclusive"
    elif mism:
        result = "refutes"
    else:
        result = "supports"

    cert = {
        "script": os.path.relpath(__file__).replace(os.sep, "/"),   # v5：出处改自指（原硬写 code/exp/e-gn-n8-v2.py，那份源草稿在登记时已被搬成 exp-000163.py ⇒ 证书点名一个不存在的程序，V 的 finding A）
        "domain": "𝒢(n,k) = n 顶点、连通、无桥、k-正则简单图；n in [3,8]；k in [2,n-1] 且 nk 偶；up_to_iso=True",
        "p_definition": "p(G)=min m 使 G 有边定向、每顶点落在长度<=m 的有向圈上；f(n,k)=max p（空族 None）；g(n)=min{k : 𝒢(n,k)非空 且 f(n,k)=3}",
        "per_nk": per_nk,
        "witness_table": witness_table,
        "g_measured": gtab,
        "g_predicted": {str(n): pred_g(n) for n in range(3, NMAX + 1)},
        "mismatches": mism,
        "cross_checks": ck,
        "scaling": scal,
        "k1_note": "k=1: n 奇时不存在 1-正则图；n 偶时 1-正则图是完美匹配，n>=4 必不连通 ⇒ 𝒢(n,1)=∅（n=2 时才是连通的无桥 1-正则，不在 3..8 的范围里）。故 min over k>=1 实际从 k=2 起。",
    }
    certpath = os.path.join(OUTDIR, "certificate-v2.json")
    with open(certpath, "w", encoding="utf-8") as fh:
        json.dump(cert, fh, ensure_ascii=False, indent=1)

    classes_table = {"%d,%d" % (r["n"], r["k"]): r["classes"] for r in per_nk}
    labeled_table = {"%d,%d" % (r["n"], r["k"]): r["labeled"] for r in per_nk}
    # 地标自校验（V 第 ③ 项：搜索空间的数必须在代码里对得上）：
    # 三个汇总数由主循环现算，再与手写地标 LANDMARK_TOTALS 逐项比较；不一致即 inconclusive
    lm = {"total_labeled": sum(labeled_table.values()),
          "max_block": max(labeled_table.values()),
          "total_classes": sum(classes_table.values())}
    landmark_ok = all(lm[k] == LANDMARK_TOTALS[k] for k in LANDMARK_TOTALS)
    if not landmark_ok:
        result = "inconclusive"
    res_obj = {
        "result": result,
        "landmark": {"expected": LANDMARK_TOTALS, "computed": lm, "landmark_ok": landmark_ok},
        "g_measured": gtab,
        "g_predicted": {str(n): pred_g(n) for n in range(3, NMAX + 1)},
        "f_table": {"%d,%d" % (r["n"], r["k"]): r.get("f") for r in per_nk},
        "empty_pairs": ["%d,%d" % (r["n"], r["k"]) for r in per_nk if r.get("empty")],
        "classes_table": classes_table,
        "labeled_table": labeled_table,
        "total_classes": sum(classes_table.values()),
        "search_space": {
            "blocks": len(per_nk),
            "total_labeled": sum(labeled_table.values()),
            "max_block": max(labeled_table.values()),
            "labeled_table": labeled_table,
            "classes_table": classes_table,
            "derivation": "两个汇总数由主循环的 labeled 变量现算：total_labeled=sum(len(labeled))（=sum(labeled_table.values())），max_block=max(len(enum_labeled_regular(n,k)))。不是手写常数。",
        },
        "boundary": boundary,
        "bound": "n in [3,8]; k in [2,n-1] with nk even; up_to_iso=True（每个 (n,k) 的全部同构类都判过）",
        "strategy": "labeled k-regular enumeration (neighbourhood DFS + rem[v]<=n-u-2 prune) + connected/bridgeless filter "
                    "+ WL/iso dedupe; per-class exact p by directed-cycle-cover backtracking m=3..n; "
                    "cross-check by full 2^|E| orientation brute force (|E|<=%d for p=3, |E|<=%d for full p；"
                    "这两个门限就是代码常量 BRUTE3_EDGE_CAP / BRUTEP_EDGE_CAP，不是手写的数)"
                    "+ independent witness re-verification (each edge exactly one direction, directed BFS cycle lengths)"
                    % (BRUTE3_EDGE_CAP, BRUTEP_EDGE_CAP),
        "scaling": scal,
        "cross_checks": ck,
        "mismatches": mism,
        "unknown_pairs": unknown,
        "weird_pairs": weird,
        "witness_count": sum(1 for r in per_nk for g in r["graphs"] if g.get("witness_orientation")),
        "certificate_file": certpath,
        "runtime_sec": round(time.time() - T0, 2),
    }
    if result == "refutes" and mism:
        m0 = mism[0]
        n0 = m0["n"]
        row0 = [r for r in per_nk if r["n"] == n0]
        res_obj["counterexample"] = {
            "n": n0, "measured_g": m0["measured_g"], "predicted_g": m0["predicted_g"],
            "per_k_f_and_classes": [{"k": r["k"], "f": r.get("f"), "classes": r["classes"],
                                     "empty": bool(r.get("empty"))} for r in row0],
        }

    print("---- g(n) 实测表 ----", flush=True)
    for n in range(3, NMAX + 1):
        ks = [(r["k"], r.get("f"), r["classes"]) for r in per_nk if r["n"] == n]
        print("n=%d  g=%s  predicted=%d  (k,f,classes): %s"
              % (n, gtab[str(n)], pred_g(n), ks), flush=True)
    print("REPRO_RESULT: " + json.dumps(res_obj, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception:
        traceback.print_exc()
        print("REPRO_RESULT: " + json.dumps(
            {"result": "inconclusive", "reason": "script_exception",
             "error": traceback.format_exc()[-800:]}, ensure_ascii=False), flush=True)
        raise SystemExit(1)
