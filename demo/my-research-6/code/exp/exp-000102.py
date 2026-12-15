#!/usr/bin/env python3
"""code/exp/midband.py -- 中间带 n/2 < k < ceil(2n/3) 的穷举/判定实验.

判定目标 (per graph G, n 顶点连通无桥 k-正则简单图):
  是否存在边定向, 使每个顶点都落在某个长度 3 的有向圈(=有向三角形)上.

两条独立判定路:
  (i)  brute: 按 Gray code 枚举全部 2^|E| 个定向 (|E| <= 20 时用), 逐个检查覆盖;
  (ii) csp  : 对"三角形族 + 各三角形的循环定向"做完备 DFS (见 csp_decide),
              一致性条件: 共享一条边的两个被选三角形在该边上的方向必须相同.
单独打印 REPRO_RESULT 与 PROGRESS.
"""
import json
import math
import random
import time

# ---------- 基本图工具 ----------

def tri_list(n, adj):
    T = []
    for a in range(n):
        for b in range(a + 1, n):
            if not (adj[a] >> b) & 1:
                continue
            for c in range(b + 1, n):
                if ((adj[b] >> c) & 1) and ((adj[a] >> c) & 1):
                    T.append((a, b, c))
    return T


def edge_list(n, adj):
    return [(u, v) for u in range(n) for v in range(u + 1, n) if (adj[u] >> v) & 1]


def connected(n, adj, skip=None):
    seen = 1
    stack = [0]
    while stack:
        u = stack.pop()
        m = adj[u]
        for v in range(n):
            if (m >> v) & 1:
                if skip is not None and (min(u, v), max(u, v)) == skip:
                    continue
                if not (seen >> v) & 1:
                    seen |= 1 << v
                    stack.append(v)
    return seen == (1 << n) - 1


def bridgeless(n, adj):
    if not connected(n, adj):
        return False
    for e in edge_list(n, adj):
        if not connected(n, adj, skip=e):
            return False
    return True


def degrees(n, adj):
    return [bin(adj[v]).count("1") for v in range(n)]


def complement(n, adj):
    out = [0] * n
    for u in range(n):
        for v in range(n):
            if u != v and not (adj[u] >> v) & 1:
                out[u] |= 1 << v
    return out


def iso_key(n, adj):
    T = tri_list(n, adj)
    cnt = [0] * n
    for (a, b, c) in T:
        cnt[a] += 1
        cnt[b] += 1
        cnt[c] += 1
    return (len(T), tuple(sorted(zip(degrees(n, adj), cnt))))


def isomorphic(n, a1, a2):
    d1 = degrees(n, a1)
    d2 = degrees(n, a2)
    if sorted(d1) != sorted(d2):
        return False
    order = sorted(range(n), key=lambda v: (-d1[v], v))
    mapping = {}
    used = set()

    def rec(i):
        if i == n:
            return True
        u = order[i]
        for w in range(n):
            if w in used:
                continue
            if d2[w] != d1[u]:
                continue
            ok = True
            for uu, ww in mapping.items():
                if ((a1[u] >> uu) & 1) != ((a2[w] >> ww) & 1):
                    ok = False
                    break
            if not ok:
                continue
            mapping[u] = w
            used.add(w)
            if rec(i + 1):
                return True
            used.discard(w)
            del mapping[u]
        return False

    return rec(0)


# ---------- 判定路 (i): Gray code 暴搜 ----------

def brute(n, adj, limit_edges=20):
    E = edge_list(n, adj)
    m = len(E)
    if m > limit_edges:
        return None, None
    idx = {e: i for i, e in enumerate(E)}
    T = tri_list(n, adj)
    tinfo = []
    e2t = [[] for _ in range(m)]
    for ti, (a, b, c) in enumerate(T):
        i, j, k = idx[(a, b)], idx[(b, c)], idx[(a, c)]
        tinfo.append((i, j, k, a, b, c))
        e2t[i].append(ti)
        e2t[j].append(ti)
        e2t[k].append(ti)
    bits = [0] * m
    cyc = [False] * len(T)
    cover = [0] * n

    def is_cyc(i, j, k):
        return bits[i] == bits[j] and bits[k] == 1 - bits[i]

    for ti, (i, j, k, a, b, c) in enumerate(tinfo):
        cyc[ti] = is_cyc(i, j, k)
        if cyc[ti]:
            cover[a] += 1
            cover[b] += 1
            cover[c] += 1
    covered = sum(1 for x in cover if x > 0)
    if covered == n:
        return True, tuple(bits)
    total = 1 << m
    for g in range(1, total):
        e = (g & -g).bit_length() - 1
        bits[e] ^= 1
        for ti in e2t[e]:
            i, j, k, a, b, c = tinfo[ti]
            nv = is_cyc(i, j, k)
            if nv != cyc[ti]:
                cyc[ti] = nv
                d = 1 if nv else -1
                cover[a] += d
                cover[b] += d
                cover[c] += d
        covered = sum(1 for x in cover if x > 0)
        if covered == n:
            return True, tuple(bits)
    return False, None


# ---------- 判定路 (ii): 三角形族 + 循环定向 的完备 DFS ----------

def csp_decide(n, adj, time_limit=25.0):
    t0 = time.time()
    E = edge_list(n, adj)
    idx = {e: i for i, e in enumerate(E)}
    T = tri_list(n, adj)
    tri = []
    for (a, b, c) in T:
        e1, e2, e3 = idx[(a, b)], idx[(b, c)], idx[(a, c)]
        # sign 0: a->b, b->c, c->a  => bits(e1)=1, bits(e2)=1, bits(e3)=0
        # sign 1: b->a, c->b, a->c  => bits(e1)=0, bits(e2)=0, bits(e3)=1
        tri.append(({e1: 1, e2: 1, e3: 0}, {e1: 0, e2: 0, e3: 1}, (a, b, c)))
    v2t = [[] for _ in range(n)]
    for ti, t in enumerate(tri):
        for v in t[2]:
            v2t[v].append(ti)
    full = (1 << n) - 1
    deadline = t0 + time_limit
    state = {"timeout": False}

    def rec(covered, assigned, used):
        if covered == full:
            return []
        if time.time() > deadline:
            state["timeout"] = True
            return None
        bestlist = None
        for v in range(n):
            if (covered >> v) & 1:
                continue
            lst = []
            for ti in v2t[v]:
                if ti in used:
                    continue
                p0, p1, _ = tri[ti]
                for s, p in ((0, p0), (1, p1)):
                    ok = True
                    for e, b in p.items():
                        if e in assigned and assigned[e] != b:
                            ok = False
                            break
                    if ok:
                        lst.append((ti, s, p))
            if bestlist is None or len(lst) < len(bestlist):
                bestlist = lst
                if not lst:
                    return None
        if not bestlist:
            return None
        for (ti, s, p) in bestlist:
            na = dict(assigned)
            na.update(p)
            used.add(ti)
            cv = covered
            for v in tri[ti][2]:
                cv |= 1 << v
            r = rec(cv, na, used)
            if r is not None:
                r.append((ti, s))
                return r
            used.discard(ti)
            if state["timeout"]:
                return None
        return None

    sol = rec(0, {}, set())
    if sol is not None:
        return True, sol
    if state["timeout"]:
        return None, None
    return False, None


def verify_solution(n, adj, sol):
    """给定三角形族解, 构造完整定向(未定边取 0), 逐顶点检查覆盖."""
    E = edge_list(n, adj)
    idx = {e: i for i, e in enumerate(E)}
    bits = [0] * len(E)
    T = tri_list(n, adj)
    for (ti, s) in sol:
        a, b, c = T[ti]
        e1, e2, e3 = idx[(a, b)], idx[(b, c)], idx[(a, c)]
        if s == 0:
            bits[e1], bits[e2], bits[e3] = 1, 1, 0
        else:
            bits[e1], bits[e2], bits[e3] = 0, 0, 1
    cov = [False] * n
    for (a, b, c) in T:
        e1, e2, e3 = idx[(a, b)], idx[(b, c)], idx[(a, c)]
        if bits[e1] == bits[e2] and bits[e3] == 1 - bits[e1]:
            cov[a] = cov[b] = cov[c] = True
    return all(cov)


# ---------- 图族生成 ----------

def two_factor_reps(n):
    """所有 n 顶点 2-正则简单图(可含多个圈) 的去同构代表: 每种圈长分拆一个代表."""
    res = []

    def parts(rem, maxpart, cur):
        if rem == 0:
            adj = [0] * n
            v = 0
            for L in cur:
                cyc = list(range(v, v + L))
                for i in range(L):
                    a, b = cyc[i], cyc[(i + 1) % L]
                    adj[a] |= 1 << b
                    adj[b] |= 1 << a
                v += L
            res.append(adj)
            return
        for p in range(min(rem, maxpart), 2, -1):
            parts(rem - p, p, cur + [p])

    parts(n, n, [])
    return res


def perfect_matchings(n, adj):
    out = []

    def rec(remaining, cur):
        if remaining == 0:
            out.append(list(cur))
            return
        v = (remaining & -remaining).bit_length() - 1
        rest = remaining & ~(1 << v)
        for u in range(n):
            if (rest >> u) & 1 and (adj[v] >> u) & 1:
                cur.append((v, u))
                rec(rest & ~(1 << u), cur)
                cur.pop()

    rec((1 << n) - 1, [])
    return out


def d_regular_graphs_via_two_factor(n, d):
    """d-正则图(有完美匹配的那一类) 去同构代表: 2-因子 + 补图上的完美匹配.
    对 n<=10 的 cubic 情形这是完备的(Petersen: 无桥 cubic 必有完美匹配;
    带桥小阶情形由过滤器另行剔除). 返回值仅为去同构类列表."""
    classes = []
    buckets = {}
    # 该生成器恒产出 F(2-因子，度 2) ∪ M(补图上的完美匹配) ⇒ 度 3；参数 d 只作调用意图核对。
    if d != 3:
        raise ValueError("this generator builds cubic graphs only")
    for F in two_factor_reps(n):
        comp = complement(n, F)  # 每点度 n-1-2 = n-3, 取 d = n-3 时正好
        for M in perfect_matchings(n, comp):
            adj = list(F)
            for (u, v) in M:
                adj[u] |= 1 << v
                adj[v] |= 1 << u
            key = iso_key(n, adj)
            bucket = buckets.setdefault(key, [])
            if any(isomorphic(n, adj, other) for other in bucket):
                continue
            bucket.append(adj)
            classes.append(adj)
    return classes


def random_k_regular(n, k, rng, tries=4000):
    for _ in range(tries):
        stubs = [v for v in range(n) for _ in range(k)]
        rng.shuffle(stubs)
        adj = [0] * n
        ok = True
        for i in range(0, len(stubs), 2):
            u, v = stubs[i], stubs[i + 1]
            if u == v or (adj[u] >> v) & 1:
                ok = False
                break
            adj[u] |= 1 << v
            adj[v] |= 1 << u
        if ok:
            return adj
    return None


def family_Gk(k):
    """b-proof-000006 的 G_k 族: |A|=k-1, |B|=k, 全部 A-B 边 + B 上的完美匹配.
    (与 b-proof-000009 的 n=4m-1,k=2m 族在 m=k/2 时是同一张图.)"""
    n = 2 * k - 1
    A = list(range(k - 1))
    B = list(range(k - 1, n))
    adj = [0] * n
    for a in A:
        for b in B:
            adj[a] |= 1 << b
            adj[b] |= 1 << a
    for i in range(0, k, 2):
        x, y = B[i], B[i + 1]
        adj[x] |= 1 << y
        adj[y] |= 1 << x
    return n, adj


# ---------- 单个 (n,k) 的一批图 ----------

def run_graphs(n, k, graphs, use_brute):
    t0 = time.time()
    res = {"n": n, "k": k, "graphs": len(graphs), "supports": 0,
           "refutes": 0, "undecided": 0, "verify_fail": 0,
           "brute_checked": 0, "brute_agree": 0, "counterexamples": []}
    for adj in graphs:
        ok, sol = csp_decide(n, adj)
        if ok is True:
            res["supports"] += 1
            if not verify_solution(n, adj, sol):
                res["verify_fail"] += 1
        elif ok is False:
            res["refutes"] += 1
            res["counterexamples"].append({"n": n, "k": k, "edges": edge_list(n, adj)})
        else:
            res["undecided"] += 1
        if use_brute and len(edge_list(n, adj)) <= 20:
            bok, _ = brute(n, adj, 20)
            res["brute_checked"] += 1
            if bok is not None and bok == ok:
                res["brute_agree"] += 1
    res["seconds"] = round(time.time() - t0, 3)
    return res


def main():
    t_start = time.time()
    out = {"case_note": [], "cases": [], "families": [], "exhaustive_n": []}
    progress = []

    def emit(obj):
        print("PROGRESS: " + json.dumps(obj, ensure_ascii=False), flush=True)
        progress.append(obj)

    # ---- n=6: 中间带为空 (floor(6/2)+1 = 4 > ceil(12/3)-1 = 3) ----
    for n in (6, 9):
        band = [k for k in range(1, n) if 2 * k > n and k < math.ceil(2 * n / 3)]
        fea = [k for k in band if (n * k) % 2 == 0]
        out["case_note"].append({"n": n, "band": band, "band_with_even_nk": fea,
                                 "note": "中间带无整数 k" if not band else "n*k 为奇数, k-正则图不存在" if not fea else "nonempty"})
        emit({"n": n, "k_band": band, "feasible": fea})

    # ---- n=7,8: 中间带唯一 k = n-3 => 补图是 2-正则, 穷举 ----
    for n in (7, 8):
        for k in [k for k in range(1, n) if 2 * k > n and k < math.ceil(2 * n / 3)]:
            if (n * k) % 2:
                continue
            graphs = [complement(n, F) for F in two_factor_reps(n)]
            keep = []
            for g in graphs:
                if all(d == k for d in degrees(n, g)) and connected(n, g) and bridgeless(n, g):
                    keep.append(g)
            res = run_graphs(n, k, keep, use_brute=True)
            res["generation"] = "exhaustive: complement of all 2-regular graphs (one rep per cycle type)"
            out["cases"].append(res)
            out["exhaustive_n"].append(n)
            emit(res)

    # ---- n=10, k=6: 补图 3-正则, 用 2-因子+完美匹配 穷举 (再补连通/无桥过滤) ----
    if True:
        n, k = 10, 6
        t_gen = time.time()
        cubics = d_regular_graphs_via_two_factor(n, 3)
        gen_sec = round(time.time() - t_gen, 3)
        graphs = []
        n_disconn = 0
        n_bridge = 0
        for H in cubics:
            g = complement(n, H)
            if not connected(n, g):
                n_disconn += 1
                continue
            if not bridgeless(n, g):
                n_bridge += 1
                continue
            graphs.append(g)
        res = run_graphs(n, k, graphs, use_brute=False)
        res["generation"] = ("exhaustive: complement of all cubic graphs on 10 vertices, "
                             "generated as 2-factor + perfect matching; cubic_classes=%d, "
                             "gen_sec=%s, dropped_disconnected_complement=%d, dropped_bridge=%d"
                             % (len(cubics), gen_sec, n_disconn, n_bridge))
        out["cases"].append(res)
        out["exhaustive_n"].append(n)
        emit(res)

    # ---- n=12, k=7: 抽样 (7-正则图数量过大, 非穷举) ----
    n, k = 12, 7
    rng = random.Random(20261209)
    samp = []
    seen = set()
    tries = 0
    target = 200
    while len(samp) < target and tries < 20000:
        tries += 1
        g = random_k_regular(n, k, rng)
        if g is None:
            continue
        if not connected(n, g) or not bridgeless(n, g):
            continue
        key = tuple(edge_list(n, g))
        if key in seen:
            continue
        seen.add(key)
        samp.append(g)
    res = run_graphs(n, k, samp, use_brute=False)
    res["generation"] = ("sampled (NOT exhaustive): random 7-regular graphs via configuration "
                         "model, filtered connected+bridgeless; accepted=%d, tries=%d"
                         % (len(samp), tries))
    out["cases"].append(res)
    emit(res)

    # ---- 已知族的 f 值核对: G_k (k=4,6,8) <=> b-proof-000009 族 m=2,3,4 ----
    for k in (4, 6, 8):
        n, adj = family_Gk(k)
        ok, sol = csp_decide(n, adj, time_limit=60.0)
        fam = {"family": "G_k = K_{k-1,k} + perfect matching on B (b-proof-000006); "
                         "identical to b-proof-000009 with m=k/2",
               "n": n, "k": k, "connected": connected(n, adj),
               "bridgeless": bridgeless(n, adj),
               "regular": all(d == k for d in degrees(n, adj)),
               "middle_band": (2 * k > n and k < math.ceil(2 * n / 3)),
               "f_equals_3": (ok is True),
               "decided": (ok is not None),
               "verified_orientation": (verify_solution(n, adj, sol) if ok else None)}
        out["families"].append(fam)
        emit({"n": n, "k": k, "family": "G_k", "f_equals_3": fam["f_equals_3"],
              "middle_band": fam["middle_band"]})

    # ---- 汇总结论 ----
    total_ref = sum(c["refutes"] for c in out["cases"])
    total_und = sum(c["undecided"] for c in out["cases"])
    exhaust_und = sum(c["undecided"] for c in out["cases"] if c["n"] in out["exhaustive_n"])
    fam_ok = all(f["f_equals_3"] for f in out["families"])
    if total_ref > 0:
        result = "refutes"
        cex = out["cases"][[c["refutes"] for c in out["cases"]].index(max(c["refutes"] for c in out["cases"]))]["counterexamples"][0]
    elif exhaust_und > 0 or not fam_ok:
        result = "inconclusive"
        cex = None
    else:
        result = "supports"
        cex = None
    out["totals"] = {"refutes": total_ref, "undecided": total_und,
                     "exhaustive_undecided": exhaust_und, "families_f3": fam_ok}
    out["wall_sec"] = round(time.time() - t_start, 3)

    payload = {
        "result": result,
        "bound": {"exhaustive_cases": [{"n": c["n"], "k": c["k"], "graphs": c["graphs"]}
                                       for c in out["cases"] if c["n"] in out["exhaustive_n"]],
                  "sampled_cases": [{"n": c["n"], "k": c["k"], "graphs": c["graphs"]}
                                    for c in out["cases"] if c["n"] not in out["exhaustive_n"]],
                  "n_max_exhaustive": max(out["exhaustive_n"]) if out["exhaustive_n"] else None,
                  "n_max_overall": 12,
                  "note": "n=12,k=7 是抽样不是穷举; n=6,9 中间带为空/无可行 k"},
        "strategy": "exhaustive graph enumeration (complement of 2-regular for n=7,8; "
                    "2-factor+perfect-matching cubic enumeration then complement for n=10,k=6) "
                    "+ Gray-code brute force over 2^|E| (|E|<=20) cross-checking the "
                    "triangle-cover CSP with cyclic-orientation consistency (complete DFS); "
                    "n=12,k=7 by random 7-regular sampling",
        "scaling": {("n%d_k%d" % (c["n"], c["k"])): {"graphs": c["graphs"],
                                                    "seconds": c["seconds"]}
                    for c in out["cases"]},
        "data": out,
    }
    if cex is not None:
        payload["counterexample"] = cex
    print("REPRO_RESULT: " + json.dumps(payload, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
