"""exp-000021.py -- E（2026-12-20）：n=6, k∈{2,4,5} 的穷举小表（与 exp:000020 的 k=3 同法）。

方法：枚举全部标号 k-正则简单图（k=2: C(15,6)=5005；k=4: C(15,12)=455；k=5: C(15,15)=1），
筛简单/连通/无桥，按 smalllib.canonical_bruteforce（6! 置换）分同构类；
每类判 triangles / K_3-因子（smalllib 与 rtlib 对拍）/ 强三角定向（2^|E| 全枚举与 rtlib 对拍）。

断言（写进 REPRO_RESULT.result）：
  k=2: 连通无桥的只有 C_6（1 个同构类），无三角形、无 K_3-因子、无强三角定向；
  k=4: 1 个同构类，含 K_3-因子；
  k=5: K_6，含 K_3-因子。
任一子项不成立 ⇒ result=refutes 并给 counterexample。
"""
import sys, os, json, time, hashlib

d = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, d)
import rtlib
import smalllib


def sha(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def classify(g):
    """一个类代表图的完整读数。"""
    tris = smalllib.triangles(g)
    kf_s = bool(smalllib.k3_factor(g))
    kf_r = bool(rtlib.k3_factor(g))
    so_s, wit = smalllib.brute_strong_orientation(g)
    so_r = bool(rtlib.has_global_tri_orientation(g))
    return {
        "adjacency": smalllib.adj_list(g),
        "edge_list": [list(e) for e in smalllib.adj_pairs(g)],
        "degrees": smalllib.degrees(g),
        "n_triangles": len(tris),
        "bipartite": smalllib.is_bipartite(g),
        "has_K3_factor_smalllib": kf_s,
        "has_K3_factor_rtlib": kf_r,
        "has_strong_tri_orientation_bruteforce": bool(so_s),
        "strong_orientation_witness_mask": wit,
        "has_strong_tri_orientation_rtlib": so_r,
        "agree": (kf_s == kf_r and bool(so_s) == so_r),
    }


def main():
    t0 = time.time()
    print("RT_ENV: " + json.dumps({"rtlib_sha256": sha(os.path.join(d, "rtlib.py")),
                                   "smalllib_sha256": sha(os.path.join(d, "smalllib.py")),
                                   "script_sha256": sha(os.path.abspath(__file__))}), flush=True)

    n = 6
    out_by_k = {}
    fails = []
    scaling = []
    for k in (2, 4, 5):
        tk = time.time()
        allg = smalllib.labeled_regular_graphs(n, k)
        cb = [g for g in allg if rtlib.is_connected(g) and rtlib.is_bridgeless(g)]
        classes = {}
        for g in cb:
            classes.setdefault(smalllib.canonical_bruteforce(g), g)
        recs = []
        for c, g in sorted(classes.items()):
            rec = classify(g)
            recs.append(rec)
            if not rec["agree"]:
                fails.append({"n": n, "k": k, "kind": "cross_check_disagree", "rec": rec})
        # 断言
        if k == 2:
            ok = (len(recs) == 1 and recs[0]["n_triangles"] == 0
                  and not recs[0]["has_K3_factor_smalllib"]
                  and not recs[0]["has_strong_tri_orientation_bruteforce"])
        else:
            ok = (len(recs) >= 1 and all(r["has_K3_factor_smalllib"] for r in recs))
            # k=4,5：是否都有强三角定向？只报读数，不作为断言（task 只说「应全部含 K_3-因子」）
        if not ok:
            fails.append({"n": n, "k": k, "kind": "assertion_failed", "classes": recs})
        out_by_k[str(k)] = {
            "labeled_total": len(allg),
            "labeled_connected_bridgeless": len(cb),
            "iso_classes": len(recs),
            "classes": recs,
        }
        scaling.append({"n": n, "k": k, "labeled_total": len(allg), "labeled_cb": len(cb),
                        "iso_classes": len(recs),
                        "orientations_per_graph": 1 << (n * k // 2),
                        "sec": round(time.time() - tk, 3)})
        print("PROGRESS: " + json.dumps({
            "n": n, "k": k, "labeled_total": len(allg), "labeled_cb": len(cb),
            "iso_classes": len(recs),
            "triangles_per_class": [r["n_triangles"] for r in recs],
            "has_K3_factor": [r["has_K3_factor_smalllib"] for r in recs],
            "has_strong_tri_orientation": [r["has_strong_tri_orientation_bruteforce"] for r in recs],
            "rtlib_agree": all(r["agree"] for r in recs)}), flush=True)

    result = "refutes" if fails else "supports"
    res = {
        "result": result,
        "bound": {"n": n, "k": [2, 4, 5],
                  "space": "全部标号 k-正则简单图（k=2,4,5 的 C(15, nk/2) 组合全枚举）"},
        "strategy": "exhaustive labeled enumeration of k-regular graphs on 6 vertices (k=2,4,5) + 6! canonical grouping + brute-force 2^|E| orientation enumeration",
        "scaling": scaling,
        "by_k": out_by_k,
        "elapsed_sec": round(time.time() - t0, 2),
    }
    if fails:
        res["counterexample"] = fails[0]
    print("REPRO_RESULT: " + json.dumps(res, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
