"""exp-000007.py -- E: below-threshold counterexamples and k_max^-(n).

Claim: let G be an n-vertex connected bridgeless k-regular simple graph with
(n,k) in {(6,3),(9,4),(12,7)}; then G has a K_3-factor.
(Expected refuted by explicit counterexamples, reported in `counterexample`.)

Counts are tallied over all feasible pairs at n=6,9,12 to compute
k_max^-(n) = max{k : exists an n-vertex connected bridgeless k-regular graph
with no K_3-factor}.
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
         (12, 7), (12, 8), (12, 9), (12, 10), (12, 11)]
TARGET = {(6, 3), (9, 4), (12, 7)}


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
    first_bad = {}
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
            if (not a) and (n, k) not in first_bad:
                first_bad[(n, k)] = {"n": n, "k": k, "adjacency": adjlist(g)}
        rec = {"n": n, "k": k, "total_classes": total,
               "connected_bridgeless": cb, "has_K3_factor": ak,
               "no_K3_factor": cb - ak,
               "in_target": ((n, k) in TARGET),
               "sec": round(time.time() - t0, 2)}
        recs.append(rec)
        print("PROGRESS: " + json.dumps(dict(rec, phase="pair_done")), flush=True)
    target_bad = [(n, k) for (n, k) in PAIRS
                  if ((n, k) in TARGET and (n, k) in first_bad)]
    k_max_minus = {}
    for r in recs:
        if r["no_K3_factor"] > 0:
            n = r["n"]
            k_max_minus[n] = max(k_max_minus.get(n, 0), r["k"])
    result = "refutes" if target_bad else "supports"
    out = {"result": result,
           "bound": {"n": [6, 9, 12], "pairs_run": len(PAIRS),
                     "pairs": [[n, k] for (n, k) in PAIRS]},
           "strategy": "iso-rejection exhaustive: complement symmetry kk=min(k,n-1-k); k<=2 closed form; k>=3 2-switch BFS + canonical(); per class exact-cover K_3-factor",
           "scaling": [{"n": r["n"], "k": r["k"],
                        "classes": r["total_classes"], "sec": r["sec"]} for r in recs],
           "records": recs,
           "k_max_minus": {str(k): v for k, v in k_max_minus.items()},
           "target_pairs_with_counterexample": [[n, k] for (n, k) in target_bad],
           "counterexamples_all": [first_bad[(n, k)] for (n, k) in target_bad],
           "runtime_sec": round(time.time() - t_all, 1)}
    if target_bad:
        out["counterexample"] = first_bad[target_bad[0]]
    print("REPRO_RESULT: " + json.dumps(out), flush=True)


if __name__ == "__main__":
    main()
