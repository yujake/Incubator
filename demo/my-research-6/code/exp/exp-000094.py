#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E 数值实验：Lemma B 的 (B1)-(B3)，中间密度带 n/2<k<ceil(2n/3)，n<=16。

判据（Lemma B，V 判成立，稿 manuscripts/F/f-proof-000010.md）：
 (B1) 每个顶点至少属于三角形族 T 中一个三角形；
 (B2) 每个 T in T 恰含自由边系统 F 中一条边；
 (B3) 每条出现在 T 里的边 e：或 (a) e not in F 且只出现在唯一三角形里；或 (b) e in F 且在
      每个含 e 的 T 里都是自由边。

判定方法（对每张固定图是完备的）：
  - 把 (T,F) 化为「入选三角形各选一条自由边」的约束系统：wlog 取 F = 入选三角形的自由边集合
    （多余的 F 边只会减少允许的三角形）；wlog 取 T 为覆盖极小族（删掉冗余三角形仍满足 B1/B2/B3）。
  - 于是 DFS 在「未覆盖顶点 v -> 含 v 的三角形 -> 该三角形三条边中的一条作自由边」上分支，
    完备：极小解必含一个覆盖 v 的三角形。
  - 即时互斥条件：选 (T,e) 要求 e 未被别的入选三角形当非自由边用过（否则 e 非 F 已出现两次），
    且 T 的其余两角边必须「未被当自由边、也未被当非自由边用」（否则与 B2/B3 冲突）。
  - 节点上限触发记 NODECAP（如实记 UNKNOWN，不折成 UNSAT）。

图族（逐格如实记录；claim 域不超过实跑域）：
  - (7,4)、(8,5)：完备枚举。k=n-3 <=> 补图为 2-正则；2-正则图按圈长分拆（每部分>=3）分类完备。
  - 其余格：结构化族（circulant；「独立集 I + 完全二分 + B 上余正则」族 IB；随机 Hamilton 圈并）
    + circulant 随机 2-交换样本；WL 不变量去重；只保留 k-正则且无桥（Tarjan）的图。

负控：破坏 B2（删/加自由边）、破坏 B3(a)（非自由边共享）、破坏 B3(b)（F 边在某三角形里不是自由边）
必须被独立 checker 拒绝。另：(15,8) 的 G15（I 为 7 元独立集 + B 上完美匹配）必须判 SAT，
否则说明搜索有 bug（脚本用 assert 硬性要求）。

输出：stdout 首字符即 REPRO_RESULT: {...} 行 + 每格一行 PROGRESS: {...}
"""
import hashlib
import json
import random
import sys
import time
from collections import defaultdict

T0 = time.time()
SEED = 20261209


class NodeCap(Exception):
    pass


def bits(x):
    return bin(x).count('1')


def edges_of(adj, n):
    return [(i, j) for i in range(n) for j in range(i + 1, n) if adj[i] >> j & 1]


def is_regular(adj, n, k):
    return all(bits(x) == k for x in adj)


def connected(adj, n):
    seen = {0}
    st = [0]
    while st:
        v = st.pop()
        for u in range(n):
            if adj[v] >> u & 1 and u not in seen:
                seen.add(u)
                st.append(u)
    return len(seen) == n


def bridges(adj, n):
    """Tarjan 桥检测（简单图）。返回桥的边表。"""
    tin = [-1] * n
    low = [0] * n
    t = [0]
    res = []

    def dfs(v, pe):
        tin[v] = low[v] = t[0]
        t[0] += 1
        for u in range(n):
            if not (adj[v] >> u & 1):
                continue
            if u == pe:
                continue
            if tin[u] != -1:
                low[v] = min(low[v], tin[u])
            else:
                dfs(u, v)
                low[v] = min(low[v], low[u])
                if low[u] > tin[v]:
                    res.append((min(u, v), max(u, v)))

    for v in range(n):
        if tin[v] == -1:
            dfs(v, -1)
    return res


def triangles(adj, n):
    out = []
    for a in range(n):
        for b in range(a + 1, n):
            if not (adj[a] >> b & 1):
                continue
            for c in range(b + 1, n):
                if (adj[a] >> c & 1) and (adj[b] >> c & 1):
                    out.append((a, b, c))
    return out


def wl_hash(adj, n, rounds=3):
    """WL 颜色细化不变量（仅用于去重；可能有碰撞，SAT 结论不受影响）。"""
    colors = [0] * n
    for _ in range(rounds):
        sig = [(colors[v], tuple(sorted(colors[u] for u in range(n) if adj[v] >> u & 1)))
               for v in range(n)]
        m = {}
        colors = [m.setdefault(s, len(m)) for s in sig]
    sig = sorted((colors[v], tuple(sorted(colors[u] for u in range(n) if adj[v] >> u & 1)))
                 for v in range(n))
    return hashlib.sha256(repr(sig).encode()).hexdigest()[:16]


# ---------------------------------------------------------------- 图族
def circ_abs(m, d):
    """m 顶点、步长 +-1..+-d/2（d 偶）；d 奇时（m 偶）再加 m/2 完美匹配。"""
    if d == 0:
        return [0] * m
    adj = [0] * m
    if d % 2 == 0:
        for i in range(m):
            for s in range(1, d // 2 + 1):
                j = (i + s) % m
                if j == i:
                    return None
                adj[i] |= 1 << j
                adj[j] |= 1 << i
    else:
        if m % 2:
            return None
        for i in range(m):
            for s in range(1, (d - 1) // 2 + 1):
                j = (i + s) % m
                adj[i] |= 1 << j
                adj[j] |= 1 << i
            j = (i + m // 2) % m
            adj[i] |= 1 << j
            adj[j] |= 1 << i
    if any(bits(x) != d for x in adj):
        return None
    return adj


def family_IB(n, k):
    """I 独立集 |I|=n-k，B 集 |B|=k，I x B 全连 + B 上 (2k-n)-正则（circulant 取法）。

    (15,8) 时正是 G15：|I|=7、|B|=8、B 上完美匹配。
    """
    s = n - k
    m = k
    d = 2 * k - n
    if s <= 0 or d < 0:
        return []
    adjB = circ_abs(m, d)
    if adjB is None:
        return []
    adj = [0] * n
    for i in range(s):
        for j in range(s, n):
            adj[i] |= 1 << j
            adj[j] |= 1 << i
    for x in range(m):
        for y in range(x + 1, m):
            if adjB[x] >> y & 1:
                adj[s + x] |= 1 << (s + y)
                adj[s + y] |= 1 << (s + x)
    if is_regular(adj, n, k):
        return [("IB(|I|=%d,d_B=%d)" % (s, d), adj)]
    return []


def cycle_partitions(n, minlen=3):
    """n 的分拆，每部分 >= minlen（非降序去重）。"""
    out = []

    def rec(rem, start, parts):
        if rem == 0:
            out.append(list(parts))
            return
        for p in range(max(start, minlen), rem + 1):
            if rem - p != 0 and rem - p < minlen:
                continue
            parts.append(p)
            rec(rem - p, p, parts)
            parts.pop()

    rec(n, minlen, [])
    return out


def graph_from_parts(parts):
    n = sum(parts)
    adj = [0] * n
    off = 0
    for p in parts:
        vs = list(range(off, off + p))
        off += p
        for i in range(p):
            a, b = vs[i], vs[(i + 1) % p]
            adj[a] |= 1 << b
            adj[b] |= 1 << a
    return adj


def complement(adj, n):
    full = (1 << n) - 1
    return [full & ~adj[v] & ~(1 << v) for v in range(n)]


def random_hamilton_union(n, k, rng):
    adj = [0] * n

    def add_cycle():
        perm = list(range(n))
        rng.shuffle(perm)
        for i in range(n):
            a, b = perm[i], perm[(i + 1) % n]
            adj[a] |= 1 << b
            adj[b] |= 1 << a

    if k % 2 == 0:
        for _ in range(k // 2):
            add_cycle()
    else:
        for _ in range((k - 1) // 2):
            add_cycle()
        perm = list(range(n))
        rng.shuffle(perm)
        for i in range(0, n, 2):
            a, b = perm[i], perm[i + 1]
            adj[a] |= 1 << b
            adj[b] |= 1 << a
    return adj if is_regular(adj, n, k) else None


def random_switches(n, k, rng, rounds=None):
    adj = circ_abs(n, k)
    if adj is None:
        return None
    E = edges_of(adj, n)
    if rounds is None:
        rounds = max(40, 6 * len(E))
    for _ in range(rounds):
        if len(E) < 2:
            break
        a, b = rng.choice(E)
        c, d = rng.choice(E)
        if len({a, b, c, d}) < 4:
            continue
        cands = [((a, c), (b, d)), ((a, d), (b, c))]
        rng.shuffle(cands)
        for (p, q), (r, s) in cands:
            if p == q or r == s:
                continue
            if (adj[p] >> q & 1) or (adj[r] >> s & 1):
                continue
            adj[a] &= ~(1 << b)
            adj[b] &= ~(1 << a)
            adj[c] &= ~(1 << d)
            adj[d] &= ~(1 << c)
            adj[p] |= 1 << q
            adj[q] |= 1 << p
            adj[r] |= 1 << s
            adj[s] |= 1 << r
            E = edges_of(adj, n)
            break
    return adj if is_regular(adj, n, k) else None


# ---------------------------------------------------------------- B1-B3 判定
def decide_b123(adj, n, node_cap=300000):
    tris = triangles(adj, n)
    elist = edges_of(adj, n)
    eid = {e: i for i, e in enumerate(elist)}
    m = len(elist)
    te = []
    for t in tris:
        a, b, c = t
        te.append((eid[(a, b)], eid[(a, c)], eid[(b, c)]))
    by_v = [[] for _ in range(n)]
    for i, t in enumerate(tris):
        for v in t:
            by_v[v].append(i)
    free = [False] * m
    nonfree = [0] * m
    cov = [0] * n
    chosen = []
    nodes = [0]

    def feasible(i, e):
        if nonfree[e] > 0:
            return False
        for x in te[i]:
            if x != e and (free[x] or nonfree[x] > 0):
                return False
        return True

    def apply(i, e):
        free[e] = True
        for x in te[i]:
            if x != e:
                nonfree[x] += 1
        for v in tris[i]:
            cov[v] += 1
        chosen.append((i, e))

    def unapply(i, e):
        chosen.pop()
        for v in tris[i]:
            cov[v] -= 1
        for x in te[i]:
            if x != e:
                nonfree[x] -= 1
        free[e] = False

    def dfs():
        nodes[0] += 1
        if nodes[0] > node_cap:
            raise NodeCap()
        bv = -1
        bl = None
        for v in range(n):
            if cov[v] == 0:
                if not by_v[v]:
                    return False
                if bl is None or len(by_v[v]) < len(bl):
                    bv, bl = v, by_v[v]
        if bv == -1:
            return True
        for i in bl:
            for e in te[i]:
                if feasible(i, e):
                    apply(i, e)
                    if dfs():
                        return True
                    unapply(i, e)
        return False

    try:
        sat = dfs()
        status = "SAT" if sat else "UNSAT"
    except NodeCap:
        status = "NODECAP"
    if status == "SAT":
        sel = [tris[i] for i, _ in chosen]
        F = sorted({elist[e] for _, e in chosen})
        return {"status": "SAT", "nodes": nodes[0], "ntri": len(tris), "witness": (sel, F)}
    return {"status": status, "nodes": nodes[0], "ntri": len(tris)}


def tri_edges(t):
    t = tuple(sorted(t))
    return [(t[0], t[1]), (t[0], t[2]), (t[1], t[2])]


def check_b123(adj, n, tris_sel, F):
    """独立 checker：逐条核 B1/B2/B3（不复用 decide 的内部逻辑）。"""
    probs = []
    Fset = set(tuple(sorted(e)) for e in F)
    for e in Fset:
        if not (adj[e[0]] >> e[1] & 1):
            probs.append("F 里的边不是图边 %s" % (e,))
    tris = [tuple(sorted(t)) for t in tris_sel]
    for t in tris:
        for (a, b) in tri_edges(t):
            if not (adj[a] >> b & 1):
                probs.append("不是三角形 %s" % (t,))
    cov = [False] * n
    for t in tris:
        for v in t:
            cov[v] = True
    if not all(cov):
        probs.append("B1 未覆盖 %s" % ([v for v in range(n) if not cov[v]],))
    for t in tris:
        c = sum(1 for e in tri_edges(t) if e in Fset)
        if c != 1:
            probs.append("B2 违反 %s: %d 条自由边" % (t, c))
    app = defaultdict(list)
    for t in tris:
        for e in tri_edges(t):
            app[e].append(t)
    for e, ts in app.items():
        if e in Fset:
            for t in ts:
                fs = [x for x in tri_edges(t) if x in Fset]
                if len(fs) != 1 or fs[0] != e:
                    probs.append("B3(b) 违反: 边 %s 在 %s 里不是自由边" % (e, t))
        else:
            if len(ts) != 1:
                probs.append("B3(a) 违反: 边 %s 出现在 %d 个三角形" % (e, len(ts)))
    return (len(probs) == 0), probs


def orient_from(adj, n, tris_sel, F):
    """按 Lemma B 第 2/3/5 步显式写定向，并核每顶点落在有向 3-圈上。"""
    Fset = set(tuple(sorted(e)) for e in F)
    dirs = {}
    conflicts = []
    for e in sorted(Fset):
        dirs[e] = e
    for t in tris_sel:
        t = tuple(sorted(t))
        es = tri_edges(t)
        fs = [e for e in es if e in Fset]
        if len(fs) != 1:
            conflicts.append(("B2", t, len(fs)))
            continue
        a, b = fs[0]
        z = [v for v in t if v != a and v != b][0]
        for (u, v) in [(b, z), (z, a)]:
            e = (min(u, v), max(u, v))
            if e in dirs and dirs[e] != (u, v):
                conflicts.append(("edge-conflict", e, dirs[e], (u, v)))
            else:
                dirs[e] = (u, v)
    for e in edges_of(adj, n):
        if e not in dirs:
            dirs[e] = e
    out = defaultdict(set)
    for e, (u, v) in dirs.items():
        out[u].add(v)
    on = []
    for v in range(n):
        hit = False
        for u in list(out[v]):
            for w in list(out[u]):
                if v in out[w]:
                    hit = True
                    break
            if hit:
                break
        if hit:
            on.append(v)
    return {"conflicts": conflicts,
            "all_vertices_on_directed_cycle": (len(on) == n and not conflicts),
            "edges_oriented_all": len(dirs) == len(edges_of(adj, n)),
            "on_cycle": on}


# ---------------------------------------------------------------- 负控
def find_b3a_pair(adj, n, Fset):
    """一对三角形共享边 e not in F，各自恰一条 F 边且都不是 e -> B3(a) 破坏。"""
    ta = triangles(adj, n)
    for i in range(len(ta)):
        e1 = tri_edges(ta[i])
        for j in range(i + 1, len(ta)):
            e2 = tri_edges(ta[j])
            shared = [e for e in e1 if e in e2]
            if not shared:
                continue
            e = shared[0]
            if e in Fset:
                continue
            f1 = [x for x in e1 if x in Fset]
            f2 = [x for x in e2 if x in Fset]
            if len(f1) != 1 or len(f2) != 1:
                continue
            if f1[0] == e or f2[0] == e:
                continue
            return (ta[i], ta[j])
    return None


def find_b3b_triangle(adj, n, Fset):
    """找 e in F 与三角形 T'（e in T'、|T' cap F|=1、但 T' 的自由边 != e）-> B3(b) 破坏。"""
    ta = triangles(adj, n)
    for e in sorted(Fset):
        for T in ta:
            es = tri_edges(T)
            if e not in es:
                continue
            fs = [x for x in es if x in Fset]
            if len(fs) == 1 and fs[0] != e:
                return (e, T)
    return None


def main():
    rng = random.Random(SEED)

    # ---- 格集现算 ----
    cells = []
    for n in range(3, 17):
        for k in range(3, n):
            if 2 * k > n and k < (2 * n + 2) // 3 and (n * k) % 2 == 0:
                cells.append((n, k))
    expected = [(7, 4), (8, 5), (10, 6), (11, 6), (12, 7), (13, 8), (14, 8), (14, 9),
                (15, 8), (16, 9), (16, 10)]
    assert cells == expected, ("cell list mismatch", cells, expected)
    print("PROGRESS: " + json.dumps({"stage": "cells", "n_cells": len(cells),
                                     "cells": cells}), flush=True)

    # ---- G15 极端构造前置核（找不到见证即搜索有 bug）----
    g15 = family_IB(15, 8)[0][1]
    assert is_regular(g15, 15, 8)
    assert not bridges(g15, 15), "G15 有无桥性质被破坏"
    r15 = decide_b123(g15, 15)
    assert r15["status"] == "SAT", ("G15 必须 SAT（否则搜索有 bug）", r15["status"])
    sel15, F15 = r15["witness"]
    ok15, p15 = check_b123(g15, 15, sel15, F15)
    assert ok15, ("G15 见证不过 checker", p15)
    o15 = orient_from(g15, 15, sel15, F15)
    assert o15["all_vertices_on_directed_cycle"], "G15 定向不合法"
    print("PROGRESS: " + json.dumps({"stage": "G15", "status": "SAT",
                                     "ntri": r15["ntri"], "witness_tris": len(sel15),
                                     "F": F15, "nodes": r15["nodes"]}), flush=True)

    results = []
    witnesses = []
    for (n, k) in cells:
        t0 = time.time()
        fam = []
        seen = set()
        complete = False
        note = ""
        if (n, k) in [(7, 4), (8, 5)]:
            complete = True
            note = "完备：k=n-3 <=> 补图为 2-正则；2-正则按圈长分拆（每部分>=3）分类完备"
            for parts in cycle_partitions(n):
                g2 = graph_from_parts(parts)
                adj = complement(g2, n)
                assert is_regular(adj, n, k), (n, k, parts)
                lab = "comp2reg-" + "-".join(map(str, parts))
                h = wl_hash(adj, n)
                if h in seen:
                    continue
                seen.add(h)
                fam.append((lab, adj))
        else:
            note = "结构化族 + 随机样本（非完备，逐图完备判定）；WL 不变量去重"
            cands = []
            ca = circ_abs(n, k)
            if ca is not None:
                cands.append(("circulant", ca))
            cands += family_IB(n, k)
            for t in range(16):
                a = random_hamilton_union(n, k, rng)
                if a is not None:
                    cands.append(("ham-union-%d" % t, a))
            for t in range(16):
                a = random_switches(n, k, rng)
                if a is not None:
                    cands.append(("switch-%d" % t, a))
            for lab, adj in cands:
                if not is_regular(adj, n, k):
                    continue
                h = wl_hash(adj, n)
                if h in seen:
                    continue
                seen.add(h)
                fam.append((lab, adj))

        tested = 0
        bl = 0
        unknown = 0
        sat_rec = None
        for lab, adj in fam:
            tested += 1
            if bridges(adj, n):
                continue
            bl += 1
            r = decide_b123(adj, n)
            if r["status"] == "NODECAP":
                unknown += 1
                continue
            if r["status"] == "SAT":
                sel, F = r["witness"]
                ok, probs = check_b123(adj, n, sel, F)
                assert ok, ("见证不过 checker", n, k, lab, probs[:4])
                oi = orient_from(adj, n, sel, F)
                assert oi["all_vertices_on_directed_cycle"], ("定向不合法", n, k, lab,
                                                              oi["conflicts"][:3])
                sat_rec = {"label": lab, "adj": adj, "tris": sel, "F": F,
                           "ntri": r["ntri"], "nodes": r["nodes"]}
                break
        results.append({"n": n, "k": k, "family": len(fam), "graphs_tested": tested,
                        "bridgeless_tested": bl, "unknown": unknown,
                        "sat": sat_rec is not None,
                        "label": sat_rec["label"] if sat_rec else None,
                        "witness_tris": len(sat_rec["tris"]) if sat_rec else None,
                        "ntri_of_graph": sat_rec["ntri"] if sat_rec else None,
                        "complete_family": complete, "complete_note": note,
                        "sec": round(time.time() - t0, 3)})
        if sat_rec is not None:
            witnesses.append({"n": n, "k": k, **sat_rec})
        print("PROGRESS: " + json.dumps({"cell": [n, k], "family": len(fam),
                                         "bridgeless": bl, "unknown": unknown,
                                         "sat": sat_rec is not None,
                                         "label": sat_rec["label"] if sat_rec else None,
                                         "sec": round(time.time() - t0, 3)}), flush=True)

    # ---- 负控（一个 witness 上做，逐条要求被拒）----
    controls = {}

    # 1) B2：删一条自由边
    c = None
    for w in witnesses:
        adj, n, Fset = w["adj"], w["n"], set(w["F"])
        t = tuple(sorted(w["tris"][0]))
        es = tri_edges(t)
        fs = [e for e in es if e in Fset]
        if len(fs) != 1:
            continue
        ok, probs = check_b123(adj, n, w["tris"], set(Fset) - {fs[0]})
        c = {"cell": [n, w["k"]], "rejected": (not ok),
             "problems": probs[:3], "kind": "B2 少一条自由边"}
        break
    controls["B2_missing_free_edge"] = c

    # 2) B2：多加一条自由边
    c = None
    for w in witnesses:
        adj, n, Fset = w["adj"], w["n"], set(w["F"])
        t = tuple(sorted(w["tris"][0]))
        es = tri_edges(t)
        extra = [e for e in es if e not in Fset]
        if not extra:
            continue
        ok, probs = check_b123(adj, n, w["tris"], Fset | {extra[0]})
        c = {"cell": [n, w["k"]], "rejected": (not ok),
             "problems": probs[:3], "kind": "B2 多一条自由边"}
        break
    controls["B2_extra_free_edge"] = c

    # 3) B3(a)：非自由边被两个入选三角形共享
    c = None
    for w in witnesses:
        adj, n, Fset = w["adj"], w["n"], set(w["F"])
        pair = find_b3a_pair(adj, n, Fset)
        if not pair:
            continue
        ok, probs = check_b123(adj, n, list(pair), Fset)
        b2_ok = all(sum(1 for e in tri_edges(tuple(sorted(t))) if e in Fset) == 1
                    for t in pair)
        c = {"cell": [n, w["k"]], "rejected": (not ok), "B2_still_holds": b2_ok,
             "problems": probs[:3], "kind": "B3(a) 非自由边出现在两个三角形"}
        break
    controls["B3a_shared_nonfree_edge"] = c

    # 4) B3(b)：F 边在某三角形里不是自由边
    c = None
    for w in witnesses:
        adj, n, Fset = w["adj"], w["n"], set(w["F"])
        hit = find_b3b_triangle(adj, n, Fset)
        if not hit:
            continue
        e, T = hit
        famx = list(w["tris"]) + [T]
        ok, probs = check_b123(adj, n, famx, Fset)
        c = {"cell": [n, w["k"]], "rejected": (not ok), "problems": probs[:3],
             "kind": "B3(b) F 边在另一三角形里不是自由边"}
        break
    controls["B3b_free_edge_not_free"] = c

    required = ["B2_missing_free_edge", "B2_extra_free_edge"]
    controls_ok = all(controls[k] is not None and controls[k]["rejected"] for k in required)
    b3_ok = all(v is None or v["rejected"] for v in controls.values())

    all_sat = all(r["sat"] for r in results)
    result = "supports" if (all_sat and controls_ok and b3_ok) else "inconclusive"

    out = {
        "result": result,
        "bound": "n<=16; cells: 2k>n, k<ceil(2n/3), nk even, k>=3 -> %d cells" % len(cells),
        "strategy": ("structured constructions (circulant / independent-set+bipartite IB family / "
                     "random Hamilton unions / 2-switch samples, WL-dedup) + per-graph COMPLETE DFS "
                     "over minimal covering triangle families with free-edge choices; "
                     "(7,4),(8,5) complete graph enumeration via complement-2-regular partitions"),
        "all_cells_sat": all_sat,
        "controls_ok": controls_ok and b3_ok,
        "controls": {k: (None if v is None else {"rejected": v["rejected"],
                                                 "kind": v["kind"]})
                     for k, v in controls.items()},
        "g15_check": {"n": 15, "k": 8, "status": r15["status"],
                      "witness_tris": len(sel15), "F": F15,
                      "checker_ok": ok15, "orient_ok": o15["all_vertices_on_directed_cycle"]},
        "cells": [{"n": r["n"], "k": r["k"], "family": r["family"],
                   "bridgeless_tested": r["bridgeless_tested"], "unknown": r["unknown"],
                   "sat": r["sat"], "witness_tris": r["witness_tris"],
                   "complete_family": r["complete_family"], "sec": r["sec"]}
                  for r in results],
        "total_sec": round(time.time() - T0, 3),
    }
    print("REPRO_RESULT: " + json.dumps(out), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
