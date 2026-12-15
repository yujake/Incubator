#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E: g(n) 实测（n<=8）。穷举 𝒢(n,k) 全部同构类 + 精确判 p(G)，逐图给见证定向。

口径（与在册一致）：
  𝒢(n,k) = n 顶点、连通、无桥、k-正则 的简单图族；
  p(G)   = 最小 m，使 G 存在边定向，令每个顶点都落在长度不超过 m 的有向圈上
           （简单图的定向里没有有向 2-圈，故 p(G) >= 3 恒成立）；
  f(n,k) = max{p(G) : G in 𝒢(n,k)}（族空记 None）；
  g(n)   = min{k>=1 : 𝒢(n,k) 非空 且 f(n,k)=3}。
待核对预测：偶 n: g(n)=n/2+1；奇 n: g(n)=min{k>n/2 : k 偶}。

方法：
 A. 标号枚举 k-正则简单图（逐顶点选邻域 + 余度剪枝），过滤连通 / 无桥，
    再用 WL 颜色细化 + 回溯同构测试去重 => 全部同构类（每类留一个代表）。
 B. 每类精确判 p(G)：m = 3..n 依次判「是否存在定向使每顶点落在长度<=m 的有向圈上」。
    判定 = 有向圈覆盖回溯：取第一个未覆盖顶点 v，枚举含 v 的简单圈（长度<=m）与两种
    环向，与已定弧相容则落弧并标记覆盖，dfs。完备性：任一满足条件的定向，其每个
    顶点的一条见证有向圈（按同一顶点顺序展开）的弧都是该定向的子集，故与已定弧
    相容，不会被误剪。
 C. 交叉核对：(a) m=3 判定 vs 2^|E| 全定向暴力（|E|<=17）；(b) 完整 p vs 暴力
    （|E|<=13）；(c) 每个见证定向独立复核（弧都是 G 的边、每条边只一个方向、
    每顶点确实在长度<=p 的有向圈上 —— 有向 BFS 最短回归圈）。
 D. 输出 PROGRESS / REPRO_RESULT；完整证书落 out/e-gn/certificate.json。
"""
import json
import os
import time
import traceback
from itertools import combinations

T0 = time.time()
OUTDIR = os.path.join("out", "e-gn")
os.makedirs(OUTDIR, exist_ok=True)

NMAX = 8
NODE_CAP = 400000
BRUTE3_EDGE_CAP = 17
BRUTEP_EDGE_CAP = 13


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
    """枚举全部标号 k-正则简单图（每个图以邻接位掩码元组返回）。"""
    res = []
    rem = [k] * n
    adj = [0] * n

    def rec(u):
        if u == n:
            res.append(tuple(adj))
            return
        need = rem[u]
        cand = [v for v in range(u + 1, n) if rem[v] > 0]
        if need > len(cand):
            return
        if need == 0:
            rec(u + 1)
            return
        for comb in combinations(cand, need):
            for v in comb:
                adj[u] |= 1 << v
                adj[v] |= 1 << u
                rem[v] -= 1
            ok = True
            for v in range(u + 1, n):
                if rem[v] > n - 1 - v:   # v 只能连到更高编号的顶点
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
        nb = adj[u] & ~seen
        for v in bits_of(nb):
            seen |= 1 << v
            stack.append(v)
    return seen == (1 << n) - 1


def bridgeless(adj, n):
    """每条边都在某个圈上 <=> 删去它后仍连通。"""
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
    """WL 颜色细化不变量：同构的图必同 hash（用于分桶，精确性靠 isomorphic）。"""
    col = [popcount(adj[v]) for v in range(n)]
    for _ in range(rounds):
        sig = [(col[v], tuple(sorted(col[u] for u in bits_of(adj[v])))) for v in range(n)]
        table = {s: i for i, s in enumerate(sorted(set(sig)))}
        col = [table[s] for s in sig]
    return tuple(sorted(col))


def isomorphic(a1, a2, n):
    if len(edge_list(a1, n)) != len(edge_list(a2, n)):
        return False
    order = sorted(range(n), key=lambda v: -popcount(a1[v]))
    mp = {}
    used = set()

    def rec(i):
        if i == n:
            return True
        u = order[i]
        for w in range(n):
            if w in used:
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


# ---------------- B. 精确判 p(G)：有向圈覆盖回溯 ----------------

class _Cap(Exception):
    pass


def enum_cycles(adj, n, maxlen):
    """全部简单圈（长度 3..maxlen），每个圈只记一次：以最小顶点开头，
    第二个顶点 < 最后一个顶点（固定环向）。"""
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
    """是否存在定向，使每个顶点都落在长度<=m 的有向圈上。
    返回 (True, arcs) / (False, None) / (None, None)=节点上限。"""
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
            ok = True
            new = []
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


def exact_p(n, cycles):
    """返回 (p, arcs, note)；p 为 int，或 'inf'（某顶点在任何定向下都不在圈上）。"""
    for m in range(3, n + 1):
        ok, arcs = decide_le(n, cycles, m)
        if ok is None:
            return None, None, "node_cap_at_m=%d" % m
        if ok:
            return m, arcs, "min_m"
    return "inf", None, "no_m_up_to_n"


def verify_witness(n, adj, arcs, m):
    """独立复核一个见证定向：弧都是 G 的边、每条边只一个方向、每顶点在长度<=m 的
    有向圈上（有向 BFS 最短回归圈）。"""
    problems = []
    adjd = [[] for _ in range(n)]
    used = set()
    for (a, b) in arcs:
        if not ((adj[a] >> b) & 1):
            problems.append("arc_not_edge:%d>%d" % (a, b))
            continue
        key = (a, b) if a < b else (b, a)
        if key in used:
            problems.append("edge_two_directions:%d-%d" % key)
        used.add(key)
        adjd[a].append(b)
    lens = []
    for v in range(n):
        best = None
        for w in adjd[v]:
            dist = {w: 0}
            q = [w]
            d = None
            while q and d is None:
                nq = []
                for u in q:
                    if u == v:
                        d = dist[u]
                        break
                    for z in adjd[u]:
                        if z not in dist:
                            dist[z] = dist[u] + 1
                            nq.append(z)
                q = nq
            if d is not None:
                L = d + 1
                if best is None or L < best:
                    best = L
        if best is None:
            problems.append("vertex_off_any_directed_cycle:%d" % v)
        else:
            lens.append(best)
    if best is not None and lens and max(lens) > m:
        problems.append("max_cycle_len_%d_gt_%d" % (max(lens), m))
    return (len(problems) == 0), problems, lens


# ---------------- C. 暴力交叉核对 ----------------

def _dirlit(u, v, idx, mask):
    """定向编码 mask（每条边一位，位=1 表示小号->大号）：弧 u->v 是否在场。"""
    if u < v:
        return ((mask >> idx[(u, v)]) & 1) == 1
    return ((mask >> idx[(v, u)]) & 1) == 0


def brute_le3(n, adj):
    """2^|E| 全定向暴力：是否存在定向使每顶点落在有向 3-圈上。"""
    E = edge_list(adj, n)
    idx = {e: i for i, e in enumerate(E)}
    tris = [t for t in combinations(range(n), 3)
            if (adj[t[0]] >> t[1]) & 1 and (adj[t[0]] >> t[2]) & 1 and (adj[t[1]] >> t[2]) & 1]
    info = []
    for (a, b, c) in tris:
        info.append(((a, b, c), [(a, b), (b, c), (c, a)], [(a, c), (c, b), (b, a)]))
    full = (1 << n) - 1
    for mask in range(1 << len(E)):
        cov = 0
        for (abc, req1, req2) in info:
            if all(_dirlit(u, v, idx, mask) for (u, v) in req1) or \
               all(_dirlit(u, v, idx, mask) for (u, v) in req2):
                cov |= (1 << abc[0]) | (1 << abc[1]) | (1 << abc[2])
        if cov == full:
            return True
    return False


def brute_p(n, adj, cycles):
    """2^|E| 全定向暴力算 p(G)（对每个定向取每顶点最短有向圈长的最大值，再取最小）。"""
    E = edge_list(adj, n)
    idx = {e: i for i, e in enumerate(E)}
    cinfo = []
    for cyc in cycles:
        L = len(cyc)
        for orient in (cyc, (cyc[0],) + tuple(reversed(cyc[1:]))):
            req = [(orient[i], orient[(i + 1) % L]) for i in range(L)]
            cinfo.append((L, req, cyc))
    best = None
    for mask in range(1 << len(E)):
        per = [None] * n
        for (L, req, cyc) in cinfo:
            ok = True
            for (u, v) in req:
                if not _dirlit(u, v, idx, mask):
                    ok = False
                    break
            if not ok:
                continue
            for v in cyc:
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
          "witness_checked": 0, "witness_bad": 0}
    per_nk = []
    scal = []
    witness_table = {}

    for n in range(3, NMAX + 1):
        for k in range(2, n):
            if (n * k) % 2:
                continue
            t0 = time.time()
            labeled = enum_labeled_regular(n, k)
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
            row = {"n": n, "k": k, "labeled": len(labeled), "classes": len(reps),
                   "graphs": []}
            if not reps:
                row["empty"] = True
                row["f"] = None
            else:
                f = None
                weird = False
                for gi, rep in enumerate(reps):
                    E = len(edge_list(rep, n))
                    cycles = enum_cycles(rep, n, n)
                    p, arcs, note = exact_p(n, cycles)
                    entry = {"idx": gi, "edges": [list(e) for e in edge_list(rep, n)],
                             "p": p, "note": note, "deg": k}
                    if isinstance(p, int):
                        okv, probs, lens = verify_witness(n, rep, arcs, p)
                        ck["witness_checked"] += 1
                        if not okv:
                            ck["witness_bad"] += 1
                        entry["witness"] = " ".join("%d>%d" % (a, b) for (a, b) in arcs)
                        entry["witness_ok"] = okv
                        entry["cycle_lengths"] = lens
                        if probs:
                            entry["witness_problems"] = probs
                        if f is None or (isinstance(f, int) and p > f):
                            f = p
                    else:
                        weird = True
                        entry["witness"] = None
                        if f is None:
                            f = p
                    if E <= BRUTE3_EDGE_CAP:
                        b3 = brute_le3(rep, n)
                        ck["brute_m3_checked"] += 1
                        entry["brute_m3"] = b3
                        if isinstance(p, int) and (p == 3) != b3:
                            ck["brute_m3_mismatch"] += 1
                            entry["brute_m3_mismatch"] = True
                    if E <= BRUTEP_EDGE_CAP:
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
                "edges_per_class": [[list(e) for e in g["edges"]] for g in row["graphs"]],
                "witness_arcs_per_class": [g.get("witness") for g in row["graphs"]],
                "witness_cycle_lengths": [g.get("cycle_lengths") for g in row["graphs"]],
                "witness_ok": [g.get("witness_ok") for g in row["graphs"]],
            }
            sec = round(time.time() - t0, 2)
            scal.append({"n": n, "k": k, "labeled": len(labeled),
                         "classes": len(reps),
                         "edges": max([len(edge_list(r, n)) for r in reps], default=0),
                         "sec": sec})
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

    mono = []
    for n in range(3, NMAX + 1):
        gn = gtab.get(str(n))
        for r in per_nk:
            if r["n"] != n:
                continue
            mono.append({"n": n, "k": r["k"], "f": r.get("f"),
                         "f_is_3": (r.get("f") == 3),
                         "k_ge_g": (gn is not None and r["k"] >= gn)})

    unknown = [("%d,%d" % (r["n"], r["k"])) for r in per_nk
               if r.get("f") is None and not r.get("empty")]
    weird = [("%d,%d" % (r["n"], r["k"])) for r in per_nk if r.get("weird_p")]

    if ck["brute_m3_mismatch"] or ck["brute_p_mismatch"] or ck["witness_bad"] or unknown or weird:
        result = "inconclusive"
    elif mism:
        result = "refutes"
    else:
        result = "supports"

    cert = {
        "script": "code/exp/e-gn-n8.py",
        "domain": "𝒢(n,k)=n 顶点连通无桥 k-正则简单图；n in [3,8]，k in [2,n-1]，nk 偶；up_to_iso=True",
        "p_definition": "p(G)=min m 使 G 有边定向、每顶点落在长度<=m 的有向圈上；f(n,k)=max p；g(n)=min{k: 𝒢(n,k)非空且 f(n,k)=3}",
        "per_nk": per_nk,
        "witness_table": witness_table,
        "g_measured": gtab,
        "g_predicted": {str(n): pred_g(n) for n in range(3, NMAX + 1)},
        "mismatches": mism,
        "cross_checks": ck,
        "scaling": scal,
        "k1_note": "k=1: n 奇时不存在 1-正则图（nk 奇）；n 偶时 1-正则图是完美匹配，n>=4 必不连通 => 𝒢(n,1)=∅，故 g(n) 的 min over k>=1 实际从 k=2 起。",
    }
    with open(os.path.join(OUTDIR, "certificate.json"), "w", encoding="utf-8") as f:
        json.dump(cert, f, ensure_ascii=False, indent=1)

    res_obj = {
        "result": result,
        "g_measured": gtab,
        "g_predicted": {str(n): pred_g(n) for n in range(3, NMAX + 1)},
        "f_table": {"%d,%d" % (r["n"], r["k"]): r.get("f") for r in per_nk},
        "empty_pairs": ["%d,%d" % (r["n"], r["k"]) for r in per_nk if r.get("empty")],
        "classes_table": {"%d,%d" % (r["n"], r["k"]): r["classes"] for r in per_nk},
        "labeled_table": {"%d,%d" % (r["n"], r["k"]): r["labeled"] for r in per_nk},
        "bound": "n in [3,8]; k in [2,n-1] with nk even; up_to_iso=True (每个 (n,k) 的全部同构类)",
        "strategy": "labeled k-regular enumeration + connected/bridgeless filter + WL/iso dedupe; "
                    "per-class exact p by directed-cycle-cover backtracking for m=3..n; "
                    "cross-check by full 2^|E| orientation brute force (|E|<=17 for m=3, |E|<=13 for full p) "
                    "+ independent witness re-verification",
        "scaling": scal,
        "cross_checks": ck,
        "mismatches": mism,
        "monotone_f3_vs_kge_g": mono,
        "unknown_pairs": unknown,
        "weird_pairs": weird,
        "witness_count": sum(len([1 for g in r["graphs"] if g.get("witness")]) for r in per_nk),
        "certificate_file": "out/e-gn/certificate.json",
    }
    if result == "refutes" and mism:
        res_obj["counterexample"] = mism[0]

    print("---- g(n) 实测表 ----", flush=True)
    for n in range(3, NMAX + 1):
        ks = [(r["k"], r.get("f")) for r in per_nk if r["n"] == n]
        print("n=%d  g=%s  predicted=%d  (k,f): %s"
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
