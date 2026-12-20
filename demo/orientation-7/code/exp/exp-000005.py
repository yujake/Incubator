"""exp-000005.py -- E: H1 equivalence (K_3-factor <=> global triangle orientation)
on n-vertex connected bridgeless k-regular simple graphs.

Claim: let G be an n-vertex connected bridgeless k-regular simple graph with
(n,k) in PAIRS (n=6,9 all feasible k; n=12 k>=8).  Then
  G has a K_3-factor  <=>  G has a global triangle orientation
(an orientation of all edges in which every vertex lies in exactly one
directed 3-cycle).

Enumeration: all isomorphism classes of n-vertex k-regular simple graphs via
rtlib.regular_classes (complement symmetry kk=min(k,n-1-k); k<=2 closed form;
k>=3 2-switch BFS from a circulant seed + canonical() dedupe).
Per class: is_connected / is_bridgeless filter, then k3_factor (exact cover)
and has_global_tri_orientation (CNF over edge orientations + DPLL).
stdout: PROGRESS per (n,k), one final REPRO_RESULT line.
"""
import sys
import os
import json
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rtlib

_oc = rtlib.canonical
_ca = {}


def _cm(adj):
    r = _ca.get(adj)
    if r is None:
        r = _oc(adj)
        if len(_ca) > 400000:
            _ca.clear()
        _ca[adj] = r
    return r


rtlib.canonical = _cm

PAIRS = [(6, 2), (6, 3), (6, 4), (6, 5),
         (9, 2), (9, 4), (9, 6), (9, 8),
         (12, 8), (12, 9), (12, 10), (12, 11)]
EXPECTED_CLASSES = {(6, 2): 2, (6, 3): 2, (6, 4): 1, (6, 5): 1,
                    (9, 2): 4, (9, 4): 16, (9, 6): 4, (9, 8): 1,
                    (12, 8): 94, (12, 9): 9, (12, 10): 1, (12, 11): 1}


def classes(n, k):
    kk = min(k, n - 1 - k)
    base = rtlib.regular_classes(n, kk)
    if k > kk:
        return [rtlib.complement(g) for g in base]
    return list(base)


def adjlist(adj):
    n = len(adj)
    return [[j for j in range(n) if (adj[i] >> j) & 1] for i in range(n)]


def main():
    t_all = time.time()
    recs = []
    dis = []
    for (n, k) in PAIRS:
        t0 = time.time()
        gs = classes(n, k)
        total = len(gs)
        cb = 0
        ak = 0
        bk = 0
        agree = 0
        for g in gs:
            if not rtlib.is_connected(g):
                continue
            if not rtlib.is_bridgeless(g):
                continue
            cb += 1
            a = bool(rtlib.k3_factor(g))
            b = bool(rtlib.has_global_tri_orientation(g))
            ak += int(a)
            bk += int(b)
            agree += int(a == b)
            if a != b:
                dis.append({"n": n, "k": k, "has_K3_factor": a,
                            "has_global_tri_orientation": b,
                            "adjacency": adjlist(g)})
        rec = {"n": n, "k": k, "total_classes": total,
               "connected_bridgeless": cb,
               "has_K3_factor": ak, "no_K3_factor": cb - ak,
               "has_global_tri_orientation": bk,
               "agree": agree, "disagree": cb - agree,
               "classes_match_prior": (total == EXPECTED_CLASSES.get((n, k))),
               "sec": round(time.time() - t0, 2)}
        recs.append(rec)
        print("PROGRESS: " + json.dumps(dict(rec, phase="pair_done")), flush=True)
    result = "supports" if not dis else "refutes"
    out = {"result": result,
           "bound": {"n": [6, 9, 12], "pairs_run": len(PAIRS),
                     "pairs": [[n, k] for (n, k) in PAIRS]},
           "strategy": "iso-rejection exhaustive: complement symmetry kk=min(k,n-1-k); k<=2 closed form; k>=3 2-switch BFS from circulant seed + canonical() (1-WL + individualisation-refinement min adjacency code); per class k3_factor (exact cover) and has_global_tri_orientation (CNF + DPLL over edge orientations)",
           "scaling": [{"n": r["n"], "k": r["k"],
                        "classes": r["total_classes"], "sec": r["sec"]} for r in recs],
           "records": recs,
           "total_classes": sum(r["total_classes"] for r in recs),
           "total_connected_bridgeless": sum(r["connected_bridgeless"] for r in recs),
           "total_disagree": len(dis),
           "runtime_sec": round(time.time() - t_all, 1)}
    if dis:
        out["counterexample"] = dis[0]
    print("REPRO_RESULT: " + json.dumps(out), flush=True)


if __name__ == "__main__":
    main()
