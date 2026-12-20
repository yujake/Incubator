"""exp-000020.py -- E（2026-12-20）：反例检查 —— 6 顶点简单、连通、无桥的 3-正则图是否都有强三角定向 c_D(v)=1 ∀v。

方法：枚举全部标号 3-正则简单图（C(15,9)=5005 个边集组合），筛连通无桥，
按 smalllib.canonical_bruteforce（6! 置换）分同构类；每类用 2^|E| = 2^9 = 512 个定向全枚举判
c_D(v)=1 ∀v（smalllib.brute_strong_orientation），并与 rtlib.has_global_tri_orientation / rtlib.k3_factor 对拍。

stdout：每类一行 PROGRESS；末尾一行 REPRO_RESULT。
"""
import sys, os, json, time, hashlib

d = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, d)
import rtlib
import smalllib


def sha(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def main():
    t0 = time.time()
    print("RT_ENV: " + json.dumps({"rtlib_sha256": sha(os.path.join(d, "rtlib.py")),
                                   "smalllib_sha256": sha(os.path.join(d, "smalllib.py")),
                                   "script_sha256": sha(os.path.abspath(__file__))}), flush=True)

    n, k = 6, 3
    allg = smalllib.labeled_regular_graphs(n, k)
    cb = [g for g in allg if rtlib.is_connected(g) and rtlib.is_bridgeless(g)]
    classes = {}
    for g in cb:
        classes.setdefault(smalllib.canonical_bruteforce(g), g)

    recs = []
    bad = []
    for c, g in sorted(classes.items()):
        tris = smalllib.triangles(g)
        kf_s = bool(smalllib.k3_factor(g))
        kf_r = bool(rtlib.k3_factor(g))
        so_s, wit = smalllib.brute_strong_orientation(g)
        so_r = bool(rtlib.has_global_tri_orientation(g))
        rec = {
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
        recs.append(rec)
        if not so_s:
            bad.append(rec)
        print("PROGRESS: " + json.dumps({
            "n": n, "k": k, "class_idx": len(recs) - 1,
            "adjacency": rec["adjacency"], "n_triangles": rec["n_triangles"],
            "has_K3_factor": kf_s, "has_strong_tri_orientation": bool(so_s),
            "rtlib_agree": rec["agree"]}), flush=True)

    all_agree = all(r["agree"] for r in recs)
    result = "refutes" if bad else "supports"
    out = {
        "result": result,
        "bound": {"n": n, "k": k,
                  "labeled_space": "all C(15,9)=5005 edge subsets of K_6 (labeled 3-regular graphs)",
                  "iso_classes_connected_bridgeless": len(recs)},
        "strategy": "exhaustive labeled enumeration of 3-regular graphs on 6 vertices + canonical_bruteforce iso grouping + brute-force 2^|E| orientation enumeration (|E|=9 -> 512 orientations)",
        "scaling": [{"n": n, "k": k, "labeled_total": len(allg), "labeled_cb": len(cb),
                      "iso_classes": len(recs), "orientations_per_graph": 1 << (n * k // 2),
                      "sec": round(time.time() - t0, 3)}],
        "cross_check_rtlib_vs_smalllib": all_agree,
        "classes": recs,
        "elapsed_sec": round(time.time() - t0, 2),
    }
    if bad:
        out["counterexample"] = {
            "graph": {"n": n, "k": k, "adjacency": bad[0]["adjacency"],
                      "edge_list": bad[0]["edge_list"]},
            "why": "该图 6 顶点、3-正则、连通、无桥，但三角形个数 = 0 ⇒ 对任意定向 D 都有 c_D(v)=0 (∀v)，故不存在强三角定向 c_D(v)=1 ∀v；也无 K_3-因子。",
            "n_triangles": bad[0]["n_triangles"],
            "has_K3_factor": bad[0]["has_K3_factor_smalllib"],
            "has_strong_tri_orientation": False,
            "n_counterexample_classes": len(bad),
        }
    print("REPRO_RESULT: " + json.dumps(out, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
