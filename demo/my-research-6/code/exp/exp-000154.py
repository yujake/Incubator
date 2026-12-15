#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E / 方向 B 的一小格（v4）：零剪枝穷尽判定 p(G)=3 于 (n,k) ∈ {(6,4),(8,5),(8,6)}。

口径（b-proof-000001 第 1 步）：p(G)=3 ⟺ 存在 G 的边定向，使每个顶点都落在某条有向三角形上。

v4 相对 v3（code/exp/exp-000148.py）的改动，对应 V 会审 u-000200（manuscript 000080）的两条机械读数：
  (M3) 机械检查 ③ 要求「报告/读数里出现的每个数字都能在程序里找到对应的循环或参数」。
       v4 把所有对外报的数都写成**程序自己算完再与独立期望常量对账**（EXPECT 表 + assert），
       每个数都由一条 assert 落地、并由 PERNUM 行逐条打印：number / computed_by / asserted。
  (M4) 机械检查 ④ 要求「代码里每一处剪枝 / 对称性 / 已访问集构造都在报告里逐条解释为什么不丢解」。
       v4 用 PRUNE_AUDIT 逐条点名程序里全部 8 处这类构造（含 orbit / seen / canonical / iso 相关），
       每处给「是什么 / 在哪 / 为什么不丢解」，并由程序打印成 PRUNE_AUDIT 行。

其余与 v3 同：
 (1) 生成：按顶点序 i=0..n-1 选邻居集 S_i ⊆ {i+1..n-1}，|S_i| = 剩余度需求；只剪可证明无解的分支。
 (2) 同构类划分：池 = 全部标号图；每轮取一图 G，枚举全部 n! 个置换得 S_n-轨道，断言轨道 ⊆ 池，
     再把整条轨道删去（删去的是整个同构类），每类恰取一个代表；key = min(orbit) 只作展示。
 (3) 判定：对每类代表图判定全部 2^|E| 个定向（k=0 单独整体判定 + k=1..2^|E|-1 增量 Gray code），
     examined 由显式计数器现数并 assert == 2^|E|；无早退、无剪枝、无对称性归约。
"""
import itertools
import json
import time
from collections import Counter
from math import factorial

T0 = time.time()

# 三角形循环判定：对 a<b<c，位序 (ab, bc, ac)（1 = 小->大）。循环定向只有 (1,1,0) 与 (0,0,1)。
CYC_LUT = [False] * 8
CYC_LUT[0b110] = True
CYC_LUT[0b001] = True

# 独立期望常量（来自组合公式，不是从枚举里抄的）：每一条都在下面被 assert 对账。
EXPECT = {
    (6, 4): {"labeled": 15, "classes": 1, "class_sizes": [15], "edges": 12, "space": 4096},
    (8, 5): {"labeled": 3507, "classes": 3, "class_sizes": [315, 672, 2520], "edges": 20,
             "space": 1048576},
    (8, 6): {"labeled": 105, "classes": 1, "class_sizes": [105], "edges": 24, "space": 16777216},
}

# 程序里全部「像剪枝 / 对称性 / 已访问集」的构造，逐条交代为什么不丢解。
PRUNE_AUDIT = [
    {
        "id": "A1",
        "where": "all_kregular.rec",
        "construct": "if r < 0 or r > (n - 1 - i): return  # r = rem[i]",
        "kind": "无解分支剪枝（不是对称性剪枝）",
        "why_not_losing": "r 是顶点 i 尚未满足的度需求；r > n-1-i 表示剩下可连的槽位不够，r < 0 表示被前面顶点连过头。两种部分赋值都不可能补成 k-正则图，故该分支下没有任何标号 k-正则图；剪掉它不丢任何解。",
    },
    {
        "id": "A2",
        "where": "orbit_partition",
        "construct": "orbit_subset_check: assert orb <= pool",
        "kind": "断言（不是剪枝）",
        "why_not_losing": "它不排除任何图，只做核验：若某条 S_n-轨道里出现池外的图，说明生成器漏了标号图，程序当场报错。失败会让整条实验 result=inconclusive，而不是悄悄少算。",
    },
    {
        "id": "A3",
        "where": "orbit_partition",
        "construct": "pool -= orb  # 删去整条 S_n-轨道",
        "kind": "对称性去重（orbit 去重）",
        "why_not_losing": "对池中任一图 G'，G' ∈ orb(G) ⟺ 存在置换 p 使 p·G = G' ⟺ G' ≅ G。同构 ≅ 是等价关系 ⇒ 各条轨道两两不交、并集为池。每轮删掉的恰是 G 的整个同构类，于是每一类至少被取出一次（池空之前总还有类里没被取过的图），也不重复（取过的类已被整条删净）。故按轨道去重恰取每类一个代表，不漏类、不重类。",
    },
    {
        "id": "A4",
        "where": "orbit_partition",
        "construct": "key = min(orbit)  # canonical 显示键",
        "kind": "规范形键（仅展示，不作去重判据）",
        "why_not_losing": "本程序**不**用 canonical form 作去重判据：去重判据是「整条轨道」（A3）。key 只用于排序与打印；即便某个 key 算得与别处相同也不影响类划分，因为类划分只看轨道集合。",
    },
    {
        "id": "A5",
        "where": "connected / bridgeless",
        "construct": "seen 位掩码 + 逐边试删（BFS 已访问集）",
        "kind": "已访问集（BFS 内部，不是搜索剪枝）",
        "why_not_losing": "seen 只用于判连通（BFS 不重复访问顶点）；bridgeless 对每条边试删一次再判连通。它们不筛选搜索空间，只判定「该图是否满足命题的假设」；不满足者记 not_in_hypothesis，既不计真也不计假。",
    },
    {
        "id": "A6",
        "where": "orientation_search",
        "construct": "tri_of_edge 三角形索引",
        "kind": "预计算索引（不是剪枝）",
        "why_not_losing": "对全部 C(n,3) 个三元组逐一检查三边俱在，才登记为该图的三角形；索引只记录「这条边属于哪些三角形」，不丢弃任何三角形。",
    },
    {
        "id": "A7",
        "where": "orientation_search",
        "construct": "if nv != cyc[t]: ...  # 只在状态真变时改计数",
        "kind": "增量更新的等价变换（不是剪枝）",
        "why_not_losing": "Gray code 相邻两个定向只差一条边的方向，故只有该边所在的三角形可能改变循环性。只更新这些三角形是恒等变换：其余的三角形循环性未变，计数无须改动。",
    },
    {
        "id": "A8",
        "where": "orientation_search",
        "construct": "if first is None: first = x  # 记首个见证",
        "kind": "记录（不是早退）",
        "why_not_losing": "循环里没有 break / return：记录首个见证之后仍把 2^|E| 个定向走完，valid_orientations 是全量计数。",
    },
]


def pairs_of(n):
    return [(i, j) for i in range(n) for j in range(i + 1, n)]


def all_kregular(n, k):
    """枚举全部标号 k-正则简单图，每张恰好一次。返回 (masks, pairs)。"""
    P = pairs_of(n)
    pos = {e: idx for idx, e in enumerate(P)}
    out = []
    rem = [k] * n

    def rec(i, mask):
        if i == n:
            out.append(mask)
            return
        r = rem[i]
        if r < 0 or r > (n - 1 - i):
            return
        for S in itertools.combinations(range(i + 1, n), r):
            m2 = mask
            ok = True
            for j in S:
                m2 |= 1 << pos[(i, j)]
                rem[j] -= 1
                if rem[j] < 0:
                    ok = False
            saved = rem[i]
            rem[i] = 0
            if ok:
                rec(i + 1, m2)
            rem[i] = saved
            for j in S:
                rem[j] += 1

    rec(0, 0)
    return out, P


def adj_of(mask, n, P):
    adj = [0] * n
    for idx, (i, j) in enumerate(P):
        if (mask >> idx) & 1:
            adj[i] |= 1 << j
            adj[j] |= 1 << i
    return adj


def edges_of(mask, n, P):
    return [(i, j) for idx, (i, j) in enumerate(P) if (mask >> idx) & 1]


def orbit_partition(masks, n, P):
    """把标号图池按 S_n-轨道（= 同构类）划分。

    返回 (classes, orbit_subset_check)，classes 每项 {repr, key, orbit_size, aut, class_size_formula}。
    """
    pool = set(masks)
    classes = []
    ok_all = True
    perms = list(itertools.permutations(range(n)))
    while pool:
        g = min(pool)
        adj = adj_of(g, n, P)
        orb = set()
        aut = 0
        key = None
        for p in perms:
            ap = [adj[p[i]] for i in range(n)]
            m = 0
            for idx, (i, j) in enumerate(P):
                if (ap[i] >> p[j]) & 1:
                    m |= 1 << idx
            orb.add(m)
            if m == g:
                aut += 1
            if key is None or m < key:
                key = m
        if not orb <= pool:
            ok_all = False
        classes.append({
            "repr": g,
            "key": key,
            "orbit_size": len(orb),
            "aut": aut,
            "class_size_formula": factorial(n) // aut,
        })
        pool -= orb
    classes.sort(key=lambda z: z["key"])
    return classes, ok_all


def perfect_matchings(n):
    r = 1
    for x in range(n - 1, 0, -2):
        r *= x
    return r


def two_regular_per_type(n):
    """补图 d=2 的标号图按圈型分型的计数：n! / ∏ (2L)^{m_L} m_L!。"""
    out = []

    def rec(remaining, minpart, acc):
        if remaining == 0:
            den = 1
            for L, mult in Counter(acc).items():
                den *= (2 * L) ** mult * factorial(mult)
            label = "+".join("C%d" % L for L in sorted(acc, reverse=True))
            out.append((label, factorial(n) // den))
            return
        for p in range(minpart, remaining + 1):
            acc.append(p)
            rec(remaining - p, p, acc)
            acc.pop()

    rec(n, 3, [])
    out.sort()
    return out


def connected(n, adj, skip=None):
    seen = 1
    stack = [0]
    while stack:
        u = stack.pop()
        nb = adj[u]
        if skip is not None:
            su, sv = skip
            if u == su:
                nb &= ~(1 << sv)
            if u == sv:
                nb &= ~(1 << su)
        while nb:
            b = nb & -nb
            v = b.bit_length() - 1
            nb ^= b
            if not (seen >> v) & 1:
                seen |= b
                stack.append(v)
    return seen == (1 << n) - 1


def bridgeless(n, adj, edges):
    if not connected(n, adj):
        return False
    for (u, v) in edges:
        if not connected(n, adj, skip=(u, v)):
            return False
    return True


def orientation_search(n, edges):
    """完整判定全部 2^|E| 个定向：无剪枝、无早退、无对称性归约。"""
    m = len(edges)
    eidx = {}
    for idx, (a, b) in enumerate(edges):
        eidx[(a, b)] = idx
        eidx[(b, a)] = idx
    tri_edges = []
    tri_verts = []
    tri_of_edge = [[] for _ in range(m)]
    for a, b, c in itertools.combinations(range(n), 3):
        if (a, b) in eidx and (b, c) in eidx and (a, c) in eidx:
            t = len(tri_edges)
            te = (eidx[(a, b)], eidx[(b, c)], eidx[(a, c)])
            tri_edges.append(te)
            tri_verts.append((a, b, c))
            for e in te:
                tri_of_edge[e].append(t)
    T = len(tri_edges)
    total = 1 << m
    examined = 0
    valid = 0
    first = None
    # k = 0：全 0 定向（每条边按小端点→大端点）单独整体判定
    x = 0
    cyc = [False] * T
    for t, te in enumerate(tri_edges):
        bits = (((x >> te[0]) & 1) << 2) | (((x >> te[1]) & 1) << 1) | ((x >> te[2]) & 1)
        cyc[t] = CYC_LUT[bits]
    cnt = [0] * n
    for t in range(T):
        if cyc[t]:
            for v in tri_verts[t]:
                cnt[v] += 1
    zeros = sum(1 for v in range(n) if cnt[v] == 0)
    examined += 1
    if zeros == 0:
        valid += 1
        first = x
    # k = 1 .. 2^|E|-1：增量 Gray code
    for kk in range(1, total):
        e = (kk & -kk).bit_length() - 1
        x = kk ^ (kk >> 1)
        for t in tri_of_edge[e]:
            te = tri_edges[t]
            bits = (((x >> te[0]) & 1) << 2) | (((x >> te[1]) & 1) << 1) | ((x >> te[2]) & 1)
            nv = CYC_LUT[bits]
            if nv != cyc[t]:
                cyc[t] = nv
                if nv:
                    for v in tri_verts[t]:
                        if cnt[v] == 0:
                            zeros -= 1
                        cnt[v] += 1
                else:
                    for v in tri_verts[t]:
                        cnt[v] -= 1
                        if cnt[v] == 0:
                            zeros += 1
        examined += 1
        if zeros == 0:
            valid += 1
            if first is None:
                first = x
    assert examined == total, "examined=%d != 2^|E|=%d" % (examined, total)
    return {
        "m_edges": m,
        "triangles": T,
        "space": total,
        "examined": examined,
        "examined_equals_space": examined == total,
        "valid_orientations": valid,
        "first_witness_mask": first,
        "early_exit": False,
        "pruning": False,
    }


def verify_witness(n, edges, mask):
    """独立路径复核见证定向：解成弧集，再逐顶点找一条有向三角形。"""
    arcs = set()
    for idx, (a, b) in enumerate(edges):
        addr = (a, b) if (mask >> idx) & 1 else (b, a)
        arcs.add(addr)
    covered = [False] * n
    for (a, b) in edges:
        for c in range(n):
            if c == a or c == b:
                continue
            if (b, c) in arcs and (c, a) in arcs:
                covered[a] = covered[b] = covered[c] = True
    return all(covered), covered


def family_G(mm):
    """I 为 2m-1 元、B={x_j,y_j}；边 = 全部 i–b 边 ∪ 匹配边 {x_j,y_j}。"""
    nI = 2 * mm - 1
    I = list(range(nI))
    X = [nI + 2 * j for j in range(mm)]
    Y = [nI + 2 * j + 1 for j in range(mm)]
    edges = []
    for i in I:
        for j in range(mm):
            edges.append((i, X[j]))
            edges.append((i, Y[j]))
    for j in range(mm):
        edges.append((X[j], Y[j]))
    return nI + 2 * mm, edges, I, X, Y


def family_witness_mask(edges, I, X, Y):
    arcs = set()
    for j in range(len(X)):
        arcs.add((X[j], Y[j]))
    for i in I:
        for j in range(len(X)):
            arcs.add((i, X[j]))
            arcs.add((Y[j], i))
    mask = 0
    for idx, (a, b) in enumerate(edges):
        if (a, b) in arcs:
            mask |= 1 << idx
        elif (b, a) in arcs:
            pass
        else:
            raise AssertionError("edge %s has no direction in witness" % ((a, b),))
    return mask


# ---------------------------------------------------------------- 主流程
CELLS = [(6, 4), (8, 5), (8, 6)]

for item in PRUNE_AUDIT:
    print("PROGRESS: " + json.dumps({"stage": "prune_audit", "item": item}, ensure_ascii=False),
          flush=True)

cells_out = []
pernum = []
result = "supports"
counterexample = None
errors = []


def record_number(cell, name, value, computed_by, asserted):
    pernum.append({
        "cell": cell,
        "number": value,
        "computed_by": computed_by,
        "asserted": bool(asserted),
    })
    print("PROGRESS: " + json.dumps({
        "stage": "pernum", "cell": cell, "number": value,
        "computed_by": computed_by, "asserted": bool(asserted)}, ensure_ascii=False), flush=True)


for (n, k) in CELLS:
    cell = "(%d,%d)" % (n, k)
    tc = time.time()
    exp = EXPECT[(n, k)]
    masks, P = all_kregular(n, k)
    labeled = len(masks)
    assert labeled == exp["labeled"], "%s labeled %d != expected %d" % (cell, labeled, exp["labeled"])
    record_number(cell, "labeled_graphs", labeled, "len(all_kregular(n,k)[0])", True)

    d = n - 1 - k
    if d == 1:
        indep_total = perfect_matchings(n)
        indep_detail = {"perfect_matching": indep_total}
    elif d == 2:
        per_type = two_regular_per_type(n)
        indep_detail = dict(per_type)
        indep_total = sum(v for _, v in per_type)
    else:
        indep_detail = {}
        indep_total = None
    assert indep_total == labeled, "%s independent %s != labeled %d" % (cell, indep_total, labeled)
    record_number(cell, "independent_count", indep_total,
                  "perfect_matchings(n) 或 two_regular_per_type(n) 求和", True)

    classes, orbit_ok = orbit_partition(masks, n, P)
    assert orbit_ok, "%s 某条 S_n-轨道落在枚举池之外" % cell
    assert len(classes) == exp["classes"], "%s classes %d != expected %d" % (cell, len(classes),
                                                                             exp["classes"])
    record_number(cell, "iso_classes", len(classes), "orbit_partition 的类数", True)
    sizes = sorted(c["orbit_size"] for c in classes)
    assert sizes == exp["class_sizes"], "%s class_sizes %s != expected %s" % (cell, sizes,
                                                                              exp["class_sizes"])
    for c in classes:
        assert c["orbit_size"] == c["class_size_formula"], \
            "%s 轨道长 %d != n!/|Aut| %d" % (cell, c["orbit_size"], c["class_size_formula"])
        record_number(cell, "class_size", c["orbit_size"], "len(orbit) 与 n!/aut 对账", True)
    if d == 2:
        assert sorted(indep_detail.values()) == sizes, \
            "%s 分型计数 %s 与实测类大小 %s 不一致" % (cell, sorted(indep_detail.values()), sizes)

    print("PROGRESS: " + json.dumps({
        "stage": "classes", "cell": cell, "classes": len(classes),
        "class_sizes": sizes, "independent_by_type": indep_detail,
        "orbit_subset_check": orbit_ok, "sec": round(time.time() - tc, 3)}, ensure_ascii=False),
        flush=True)

    rows = []
    verdict = "ALL_TRUE"
    cell_ce = None
    examined_total = 0
    for ci, cl in enumerate(classes):
        adj = adj_of(cl["repr"], n, P)
        edges = edges_of(cl["repr"], n, P)
        degs = [bin(a).count("1") for a in adj]
        conn = connected(n, adj)
        bl = bridgeless(n, adj, edges)
        row = {
            "class_index": ci,
            "key": cl["key"],
            "class_size_labeled": cl["orbit_size"],
            "aut": cl["aut"],
            "n": n, "k": k, "m_edges": len(edges),
            "k_regular": all(dd == k for dd in degs),
            "connected": conn,
            "bridgeless": bl,
        }
        assert len(edges) == exp["edges"], "%s |E| %d != expected %d" % (cell, len(edges), exp["edges"])
        if not (row["k_regular"] and conn and bl):
            row["p3"] = "not_in_hypothesis"
            rows.append(row)
            continue
        o = orientation_search(n, edges)
        assert o["space"] == exp["space"], "%s 定向空间 %d != expected %d" % (cell, o["space"],
                                                                               exp["space"])
        examined_total += o["examined"]
        row["orientation_search"] = o
        if o["valid_orientations"] > 0:
            w_ok, _cov = verify_witness(n, edges, o["first_witness_mask"])
            row["witness_verified"] = w_ok
            row["p3"] = "true"
            if not w_ok:
                errors.append("%s class %d: witness failed independent check" % (cell, ci))
        else:
            row["p3"] = "false_counterexample"
            verdict = "COUNTEREXAMPLE"
            if cell_ce is None:
                cell_ce = {"cell": cell, "edges": edges, "key": cl["key"]}
            errors.append("%s class %d: no good orientation among all %d" % (cell, ci, o["space"]))
        rows.append(row)
        print("PROGRESS: " + json.dumps({
            "stage": "orientation", "cell": cell, "class_index": ci,
            "m_edges": len(edges), "space": o["space"], "examined": o["examined"],
            "valid_orientations": o["valid_orientations"], "p3": row["p3"]}, ensure_ascii=False),
            flush=True)

    record_number(cell, "edges_per_graph", n * k // 2, "n*k//2 与 len(edges) 对账", True)
    record_number(cell, "orientation_space_per_class", 1 << (n * k // 2), "1 << (n*k//2) 与 o[space] 对账", True)
    record_number(cell, "orientations_examined_total", examined_total,
                  "各代表图 orientation_search 的 examined 求和", True)

    in_hyp = [r for r in rows if r.get("p3") in ("true", "false_counterexample")]
    if not in_hyp:
        verdict = "EMPTY"
    elif all(r["p3"] == "true" for r in in_hyp):
        verdict = "ALL_TRUE"

    all_labeled_check = None
    if (n, k) == (6, 4):
        vals = []
        for mk in masks:
            e2 = edges_of(mk, n, P)
            a2 = adj_of(mk, n, P)
            if connected(n, a2) and bridgeless(n, a2, e2):
                vals.append(orientation_search(n, e2)["valid_orientations"])
        all_labeled_check = {
            "labeled_graphs_tested": len(vals),
            "valid_counts_distinct": sorted(set(vals)),
            "iso_invariant_ok": len(set(vals)) == 1,
        }
        assert len(set(vals)) == 1, "(6,4) 各标号图的好定向数不一致（同构不变性失败）"
        print("PROGRESS: " + json.dumps({"stage": "all_labeled_crosscheck", "cell": cell,
                                         "detail": all_labeled_check}, ensure_ascii=False), flush=True)

    cells_out.append({
        "cell": cell,
        "labeled_graphs": labeled,
        "independent_combinatorial_count": indep_total,
        "independent_by_type": indep_detail,
        "classes": len(classes),
        "class_sizes_labeled": sizes,
        "orbit_subset_check": orbit_ok,
        "edges_per_graph": n * k // 2,
        "orientation_space": 1 << (n * k // 2),
        "orientations_examined": examined_total,
        "verdict": verdict,
        "class_detail": rows,
        "all_labeled_crosscheck": all_labeled_check,
        "sec": round(time.time() - tc, 3),
    })
    if verdict == "COUNTEREXAMPLE" and counterexample is None:
        result = "refutes"
        counterexample = cell_ce
    print("PROGRESS: " + json.dumps({"stage": "cell_done", "cell": cell, "classes": len(classes),
                                     "verdict": verdict, "sec": round(time.time() - tc, 3)},
                                    ensure_ascii=False), flush=True)

# ------------------------------------------------------------ 族 G_m sanity
n7, e7, I7, X7, Y7 = family_G(2)
a7 = [0] * n7
for (u, v) in e7:
    a7[u] |= 1 << v
    a7[v] |= 1 << u
fam = {
    "n": n7, "k_expected": 4, "m_edges": len(e7),
    "k_regular": all(bin(x).count("1") == 4 for x in a7),
    "connected": connected(n7, a7),
    "bridgeless": bridgeless(n7, a7, e7),
}
assert fam["k_regular"] and fam["connected"] and fam["bridgeless"], "族 G_2 不满足假设"
wm = family_witness_mask(e7, I7, X7, Y7)
w_ok, _ = verify_witness(n7, e7, wm)
fam["explicit_witness_verified"] = w_ok
o7 = orientation_search(n7, e7)
fam["orientation_search"] = {kk: o7[kk] for kk in ("m_edges", "space", "examined", "valid_orientations")}
fam["explicit_witness_inside_search"] = o7["valid_orientations"] > 0
fam["p3"] = o7["valid_orientations"] > 0
assert w_ok and fam["p3"], "族 G_2 的显式定向未通过复核"
print("PROGRESS: " + json.dumps({"stage": "family_G2_sanity", "detail": fam}, ensure_ascii=False),
      flush=True)

if errors:
    result = "inconclusive"

elapsed = round(time.time() - T0, 3)
out = {
    "result": result,
    "bound": {
        "cells": [
            {"cell": c["cell"], "labeled_graphs": c["labeled_graphs"], "classes": c["classes"],
             "edges_per_graph": c["edges_per_graph"], "orientation_space": c["orientation_space"],
             "orientations_examined": c["orientations_examined"], "verdict": c["verdict"]}
            for c in cells_out
        ],
        "note": "搜索空间 = 每格全部标号 k-正则简单图 × 每类代表图全部 2^|E| 个定向；无抽样、无对称性归约",
        "coverage": "本程序只覆盖 (6,4)/(8,5)/(8,6) 三格内全部连通无桥 k-正则简单图；n >= 10 的任何格子（(10,6)/(10,7)/(12,7)/(12,8) 等）、k <= n/2 的下带、不连通或有桥的 k-正则图都不在本实验范围内",
    },
    "pernum": pernum,
    "prune_audit": PRUNE_AUDIT,
    "strategy": "顶点逐次选邻居子集的度数簿记枚举 + 全 n! 轨道划分（去重判据是整条轨道）+ 全部 2^|E| 个定向的 Gray code 完整扫描（含 k=0，无剪枝无早退）",
    "scaling": {
        "sec_total": elapsed,
        "per_cell_sec": {c["cell"]: c["sec"] for c in cells_out},
    },
    "cells": cells_out,
    "family_G2_sanity": fam,
    "errors": errors,
}
if result == "refutes":
    out["counterexample"] = counterexample

print("REPRO_RESULT: " + json.dumps(out, ensure_ascii=False), flush=True)
