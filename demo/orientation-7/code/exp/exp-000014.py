"""exp-000014.py -- E: weak (at-least-one) total triangle orientation, n in {6,9,12}.

Claim (U), verified exhaustively here: let G be an n-vertex connected bridgeless
k-regular simple graph with n in {6,9,12}, nk even, 2<=k<=n-1 and k>n/2;
then G has a weak total triangle orientation (orient every edge so that every
vertex lies in at least one directed 3-cycle; no uniqueness, no vertex-disjoint
triangles, no K_3-factor).

Per (n,k) the script tallies total_classes / connected_bridgeless /
has_weak_orientation over ALL isomorphism classes (complement symmetry
kk=min(k,n-1-k); k=2 closed form cycle partitions; k>=3 2-switch BFS in class
space + canonical(), see rtlib.py).  For n=12,k=7 it also locates every
connected bridgeless class with NO K_3-factor (rtlib.k3_factor) and decides the
weak orientation for each of them (adjacency list + orientation witness).
Pairs (12,5),(12,6) are skipped (regular_classes(12,5) class count too large for
this run) and reported as such.

Weak-orientation decision (exact): edge bit x_e for e=(u<v): x_e=1 iff u->v.
Triangle (a<b<c) is a directed 3-cycle iff (x_ab,x_bc,x_ac) in
{(1,1,0),(0,0,1)} <=> x_ab xor x_ac = 1 and x_bc xor x_ac = 1.  So a chosen set
S of triangles is realisable iff its xor system over GF(2) is consistent
(parity DSU).  Weak orientation exists <=> some consistent S covers all
vertices.  DFS over covers with MRV + parity-DSU rollback is exact; node
budget exceeded -> ans=None (undecided), never 'no'.
"""
import sys
import os
import json
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rtlib

PAIRS = [(6, 2), (6, 3), (6, 4), (6, 5),
         (9, 2), (9, 4), (9, 6), (9, 8),
         (12, 2), (12, 3), (12, 4), (12, 7), (12, 8), (12, 9), (12, 10), (12, 11)]
ABOVE = {(6, 4), (6, 5), (9, 6), (9, 8), (12, 7), (12, 8), (12, 9), (12, 10), (12, 11)}
NODE_BUDGET = 4000
PAIR_TIME_CAP = 240.0

_oc = rtlib.canonical
_ca = {}


def _canon_cached(adj):
    r = _ca.get(adj)
    if r is None:
        r = _oc(adj)
        if len(_ca) > 500000:
            _ca.clear()
        _ca[adj] = r
    return r


rtlib.canonical = _canon_cached


class ParityDSU:
    __slots__ = ("p", "r", "sz", "hist")

    def __init__(self, m):
        self.p = list(range(m))
        self.r = [0] * m
        self.sz = [1] * m
        self.hist = []

    def find(self, x):
        par = 0
        while self.p[x] != x:
            par ^= self.r[x]
            x = self.p[x]
        return x, par

    def union(self, x, y, d):
        rx, px = self.find(x)
        ry, py = self.find(y)
        if rx == ry:
            return (px ^ py) == d
        if self.sz[rx] < self.sz[ry]:
            rx, ry = ry, rx
            px, py = py, px
        self.p[ry] = rx
        self.r[ry] = px ^ py ^ d
        self.sz[rx] += self.sz[ry]
        self.hist.append(ry)
        return True

    def rollback(self, mark):
        while len(self.hist) > mark:
            ry = self.hist.pop()
            rx = self.p[ry]
            self.sz[rx] -= self.sz[ry]
            self.p[ry] = ry
            self.r[ry] = 0

    def value(self, x):
        return self.find(x)[1]


def constraints(n, adj):
    eidx = {}
    edges = []
    for u in range(n):
        for v in range(u + 1, n):
            if (adj[u] >> v) & 1:
                eidx[(u, v)] = len(edges)
                edges.append((u, v))
    T = []
    for (a, b, c) in rtlib.triangles_list(adj):
        eab = eidx[(a, b)]
        eac = eidx[(a, c)]
        ebc = eidx[(b, c)]
        T.append((((1 << a) | (1 << b) | (1 << c)), ((eab, eac), (ebc, eac))))
    return edges, T


def witness(n, adj, edges, T, chosen):
    d2 = ParityDSU(len(edges))
    for ti in chosen:
        for (x, y) in T[ti][1]:
            if not d2.union(x, y, 1):
                return {"ok": False, "why": "inconsistent_chosen_set"}
    dirs = []
    for e, (u, v) in enumerate(edges):
        dirs.append([u, v] if d2.value(e) == 1 else [v, u])
    out = [set() for _ in range(n)]
    for (a, b) in dirs:
        out[a].add(b)
    covered = set()
    for (u, v, w) in rtlib.triangles_list(adj):
        if (v in out[u]) and (w in out[v]) and (u in out[w]):
            covered.update((u, v, w))
        elif (w in out[u]) and (v in out[w]) and (u in out[v]):
            covered.update((u, v, w))
    return {"ok": len(covered) == n, "directed_edges": dirs,
            "vertices_in_directed_triangle": len(covered)}


def weak_orientation(adj, node_budget=NODE_BUDGET, want_witness=False):
    n = len(adj)
    edges, T = constraints(n, adj)
    if not T:
        return {"ans": False, "nodes": 0, "note": "no_triangles"}
    allm = 0
    for (m, _) in T:
        allm |= m
    if allm != (1 << n) - 1:
        return {"ans": False, "nodes": 0, "note": "vertex_not_in_triangle"}
    byv = [[] for _ in range(n)]
    for i, (m, _) in enumerate(T):
        mm = m
        while mm:
            lb = mm & -mm
            byv[lb.bit_length() - 1].append(i)
            mm ^= lb
    dsu = ParityDSU(len(edges))
    full = (1 << n) - 1
    nodes = [0]
    over = [False]
    chosen = []

    def dfs(cov):
        if cov == full:
            return True
        nodes[0] += 1
        if nodes[0] > node_budget:
            over[0] = True
            return False
        bestl = None
        bestn = 10 ** 9
        un = full & ~cov
        while un:
            lb = un & -un
            v = lb.bit_length() - 1
            un ^= lb
            lst = []
            for ti in byv[v]:
                mk = len(dsu.hist)
                ok = True
                for (x, y) in T[ti][1]:
                    if not dsu.union(x, y, 1):
                        ok = False
                        break
                dsu.rollback(mk)
                if ok:
                    lst.append(ti)
            if not lst:
                return False
            if len(lst) < bestn:
                bestn = len(lst)
                bestl = lst
                if bestn == 1:
                    break
        for ti in bestl:
            mk = len(dsu.hist)
            ok = True
            for (x, y) in T[ti][1]:
                if not dsu.union(x, y, 1):
                    ok = False
                    break
            if ok:
                chosen.append(ti)
                if dfs(cov | T[ti][0]):
                    return True
                chosen.pop()
            dsu.rollback(mk)
            if over[0]:
                return False
        return False

    ok = dfs(0)
    if ok:
        res = {"ans": True, "nodes": nodes[0], "note": "cover_found"}
        if want_witness:
            res["witness"] = witness(n, adj, edges, T, chosen)
        return res
    if over[0]:
        return {"ans": None, "nodes": nodes[0], "note": "node_budget_exceeded"}
    return {"ans": False, "nodes": nodes[0], "note": "exhausted_no_cover"}


def adjlist(adj):
    n = len(adj)
    return [rtlib.bits(adj[i]) for i in range(n)]


def main():
    t_all = time.time()
    bases = {}

    def classes_for(n, k):
        kk = min(k, n - 1 - k)
        if (n, kk) not in bases:
            t0 = time.time()
            bases[(n, kk)] = rtlib.regular_classes(n, kk)
            print("PROGRESS: " + json.dumps({"phase": "gen_classes", "n": n, "kk": kk,
                  "classes": len(bases[(n, kk)]), "sec": round(time.time() - t0, 2)}), flush=True)
        base = bases[(n, kk)]
        if k > kk:
            return [rtlib.complement(g) for g in base]
        return list(base)

    records = []
    k37 = []
    bad_above = []
    for (n, k) in PAIRS:
        t0 = time.time()
        gs = classes_for(n, k)
        total = len(gs)
        cb_gs = [g for g in gs if rtlib.is_connected(g) and rtlib.is_bridgeless(g)]
        cb = len(cb_gs)
        hw = 0
        und = 0
        notri = 0
        yes_examples = []
        no_k3 = 0
        for idx, g in enumerate(cb_gs):
            if (n, k) not in ABOVE and time.time() - t0 > PAIR_TIME_CAP:
                und += cb - idx
                break
            res = weak_orientation(g, node_budget=NODE_BUDGET)
            if res["ans"] is True:
                hw += 1
                if (n, k) not in ABOVE and len(yes_examples) < 3:
                    yes_examples.append(adjlist(g))
            elif res["ans"] is None:
                und += 1
            else:
                if res["note"] == "no_triangles":
                    notri += 1
                elif (n, k) in ABOVE and len(bad_above) < 3:
                    bad_above.append({"n": n, "k": k, "adjacency": adjlist(g), "note": res["note"]})
            if (n, k) == (12, 7):
                if not rtlib.k3_factor(g):
                    no_k3 += 1
                    r2 = weak_orientation(g, node_budget=300000, want_witness=True)
                    k37.append({"n": 12, "k": 7, "has_K3_factor": False,
                                "weak_ans": r2["ans"], "note": r2["note"], "nodes": r2["nodes"],
                                "adjacency": adjlist(g), "witness": r2.get("witness")})
        rec = {"n": n, "k": k, "total_classes": total, "connected_bridgeless": cb,
               "has_weak_orientation": hw, "no_weak_orientation": cb - hw - und,
               "undecided": und, "no_triangles_classes": notri,
               "all_have_weak": (hw == cb), "some_have_weak": (hw > 0),
               "above_half": (n, k) in ABOVE, "sec": round(time.time() - t0, 2)}
        if (n, k) == (12, 7):
            rec["no_K3_factor_classes"] = no_k3
        if yes_examples:
            rec["weak_yes_examples"] = yes_examples
        records.append(rec)
        print("PROGRESS: " + json.dumps(dict(rec, phase="pair_done")), flush=True)

    above_recs = [r for r in records if r["above_half"]]
    bad = [r for r in above_recs if r["no_weak_orientation"] > 0]
    und_above = sum(r["undecided"] for r in above_recs)
    if bad:
        result = "refutes"
    elif und_above:
        result = "inconclusive"
    else:
        result = "supports"
    out = {
        "result": result,
        "bound": {"n": [6, 9, 12],
                  "pairs_run": [[r["n"], r["k"]] for r in records],
                  "above_half_pairs": [[r["n"], r["k"]] for r in above_recs],
                  "above_half_total_classes": sum(r["total_classes"] for r in above_recs),
                  "above_half_connected_bridgeless": sum(r["connected_bridgeless"] for r in above_recs),
                  "above_half_has_weak_orientation": sum(r["has_weak_orientation"] for r in above_recs),
                  "skipped_pairs": [[12, 5], [12, 6]]},
        "strategy": "iso-rejection exhaustive: complement symmetry kk=min(k,n-1-k); k=2 closed form; k>=3 2-switch BFS + canonical(); weak orientation = exact DFS over triangle covers with parity-DSU on GF(2) edge-orientation constraints (MRV, node budget %d)" % NODE_BUDGET,
        "scaling": [{"n": r["n"], "k": r["k"], "classes": r["total_classes"], "sec": r["sec"]} for r in records],
        "records": records,
        "k37_no_K3_factor_classes": k37,
        "runtime_sec": round(time.time() - t_all, 1),
    }
    if bad:
        out["counterexample"] = bad_above[0] if bad_above else {"note": "no_weak class in above-half pair"}
    print("REPRO_RESULT: " + json.dumps(out), flush=True)


if __name__ == "__main__":
    main()
