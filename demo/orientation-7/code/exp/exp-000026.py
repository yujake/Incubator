"""rtlib_recheck_v3.py -- E: 自检重建版 v3 rtlib.py 是否复现 exp:000001 日志的读数。

核对项（全部来自 out/exp-logs/exp-000001.log 的 PROGRESS 行，total_classes / connected_bridgeless）：
  (6,2)=2/1, (6,3)=2/2, (6,4)=1/1, (6,5)=1/1,
  (9,2)=4/1, (9,4)=16/16, (9,6)=4/4, (9,8)=1/1, (12,2)=9/1
以及 H2 候选图 (12,7) 的邻接表与 k3_factor / has_global_tri_orientation 读数（均 false）。
stdout: 每对一行 PROGRESS + 末尾一行 REPRO_RESULT。
"""
import sys, os, json, time, hashlib

d = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, d)
import rtlib

EXPECT = {(6, 2): (2, 1), (6, 3): (2, 2), (6, 4): (1, 1), (6, 5): (1, 1),
          (9, 2): (4, 1), (9, 4): (16, 16), (9, 6): (4, 4), (9, 8): (1, 1),
          (12, 2): (9, 1)}

WANT_ADJ = [[1, 2, 3, 4, 5, 6, 7], [0, 2, 7, 8, 9, 10, 11], [0, 1, 3, 8, 9, 10, 11],
            [0, 2, 4, 8, 9, 10, 11], [0, 3, 5, 8, 9, 10, 11], [0, 4, 6, 8, 9, 10, 11],
            [0, 5, 7, 8, 9, 10, 11], [0, 1, 6, 8, 9, 10, 11], [1, 2, 3, 4, 5, 6, 7],
            [1, 2, 3, 4, 5, 6, 7], [1, 2, 3, 4, 5, 6, 7], [1, 2, 3, 4, 5, 6, 7]]


def classes(n, k):
    kk = min(k, n - 1 - k)
    base = rtlib.regular_classes(n, kk)
    if k > kk:
        return [rtlib.complement(g) for g in base]
    return list(base)


def adjlist(adj):
    n = len(adj)
    return [[j for j in range(n) if (adj[i] >> j) & 1] for i in range(n)]


def h2_candidate():
    edges = []
    for i in range(7):
        edges.append((1 + i, 1 + (i + 1) % 7))
        edges.append((0, 1 + i))
        for j in range(4):
            edges.append((1 + i, 8 + j))
    return rtlib.adj_from_edges(12, edges)


def main():
    t0 = time.time()
    recs = []
    ok = True
    for (n, k) in sorted(EXPECT):
        gs = classes(n, k)
        cb = sum(1 for g in gs if rtlib.is_connected(g) and rtlib.is_bridgeless(g))
        et, ec = EXPECT[(n, k)]
        m = (len(gs) == et and cb == ec)
        ok = ok and m
        r = {"n": n, "k": k, "total_classes": len(gs), "connected_bridgeless": cb,
             "expected": [et, ec], "match": m}
        recs.append(r)
        print("PROGRESS: " + json.dumps(r), flush=True)

    cand = h2_candidate()
    ca = bool(rtlib.k3_factor(cand))
    cbl = bool(rtlib.has_global_tri_orientation(cand))
    conn = bool(rtlib.is_connected(cand))
    br = bool(rtlib.is_bridgeless(cand))
    degs = [bin(x).count("1") for x in cand]
    adj_ok = (adjlist(cand) == WANT_ADJ)
    cand_ok = (adj_ok and degs == [7] * 12 and conn and br and (not ca) and (not cbl))
    ok = ok and cand_ok
    h2 = {"adjacency_match": adj_ok, "degrees": degs, "connected": conn,
          "bridgeless": br, "has_K3_factor": ca, "has_global_tri_orientation": cbl,
          "match": cand_ok}
    print("H2_CANDIDATE: " + json.dumps(h2), flush=True)

    rsha = hashlib.sha256(open(os.path.join(d, "rtlib.py"), "rb").read()).hexdigest()
    out = {"result": "supports" if ok else "refutes",
           "bound": {"pairs": sorted([list(p) for p in EXPECT])},
           "strategy": "reconstruction self-check v3: rtlib.regular_classes + is_connected/is_bridgeless vs exp:000001 log counts; H2 adjacency vs log",
           "scaling": [{"n": r["n"], "k": r["k"], "classes": r["total_classes"]} for r in recs],
           "rtlib_sha256": rsha,
           "records": recs, "h2_candidate": h2,
           "elapsed_sec": round(time.time() - t0, 2)}
    if not ok:
        out["counterexample"] = ([r for r in recs if not r["match"]][:1] or [h2])[0]
    print("REPRO_RESULT: " + json.dumps(out), flush=True)


if __name__ == "__main__":
    main()
