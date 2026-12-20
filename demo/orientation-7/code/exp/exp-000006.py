"""exp-000006.py -- E: threshold sufficiency: every connected bridgeless
k-regular simple graph on n vertices with k >= 2n/3 (feasible pairs listed)
has a K_3-factor.

Claim: let G be an n-vertex connected bridgeless k-regular simple graph,
(n,k) in {(6,4),(6,5),(9,6),(9,8),(12,8),(12,9),(12,10),(12,11)};
then G has a K_3-factor.

Method: exhaustive over all isomorphism classes (same enumeration as
exp-000005.py); per class exact-cover decision for K_3-factor.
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

PAIRS = [(6, 4), (6, 5), (9, 6), (9, 8), (12, 8), (12, 9), (12, 10), (12, 11)]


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
    bad = []
    for (n, k) in PAIRS:
        t0 = time.time()
        gs = classes(n, k)
        total = len(gs)
        cb = 0
        ak = 0
        for g in gs:
            if not rtlib.is_connected(g):
                continue
            if not rtlib.is_bridgeless(g):
                continue
            cb += 1
            a = bool(rtlib.k3_factor(g))
            ak += int(a)
            if not a:
                bad.append({"n": n, "k": k, "adjacency": adjlist(g)})
        rec = {"n": n, "k": k, "total_classes": total,
               "connected_bridgeless": cb, "has_K3_factor": ak,
               "no_K3_factor": cb - ak,
               "sec": round(time.time() - t0, 2)}
        recs.append(rec)
        print("PROGRESS: " + json.dumps(dict(rec, phase="pair_done")), flush=True)
    result = "supports" if not bad else "refutes"
    out = {"result": result,
           "bound": {"n": [6, 9, 12], "pairs_run": len(PAIRS),
                     "pairs": [[n, k] for (n, k) in PAIRS]},
           "strategy": "iso-rejection exhaustive: complement symmetry kk=min(k,n-1-k); k<=2 closed form; k>=3 2-switch BFS + canonical(); per class exact-cover K_3-factor",
           "scaling": [{"n": r["n"], "k": r["k"],
                        "classes": r["total_classes"], "sec": r["sec"]} for r in recs],
           "records": recs,
           "total_classes": sum(r["total_classes"] for r in recs),
           "total_connected_bridgeless": sum(r["connected_bridgeless"] for r in recs),
           "runtime_sec": round(time.time() - t_all, 1)}
    if bad:
        out["counterexample"] = bad[0]
    print("REPRO_RESULT: " + json.dumps(out), flush=True)


if __name__ == "__main__":
    main()
