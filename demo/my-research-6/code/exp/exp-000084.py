# -*- coding: utf-8 -*-
"""薄边界层两格的标定探针（先量成本，再跑正式格）。

目的：回答两件事，不许靠猜。
  (1) reglib4 的 d-正则图同构类枚举器，在同构类计数上是否与文献值一致
      （自检：(10,3)->21、(11,4)->266、(12,4)->1547；三个都是**含不连通图**的总类数）。
  (2) (13,4) 这一格（= 薄边界层 (13,8) 的补图格）在本机上的分层规模与耗时，
      以及机器上有没有现成的正则图生成器（geng / genreg）可以替代自写枚举。

搜索空间口径（本脚本实跑域，报告必须与它逐字一致）：
  对 d-正则简单图按 v=0..n-1 逐顶点确定「v 与更大编号顶点」的邻域；
  中间状态按（邻接位掩码,剩余度）着色同构合并；剪枝只有 Erdos–Gallai 必要条件。
  最后按 canon_key（BLISS 着色规范形）去重 ⇒ 得到的是**同构类**，不是标号图。

本脚本只做标定，不下任何关于 T(n,k) 真值表的结论（那要正式格跑完）。
"""
import importlib.util
import json
import os
import shutil
import time
import traceback

T0 = time.time()


def load_lib():
    here = os.path.dirname(os.path.abspath(__file__))
    cands = [os.path.join(here, "reglib4.py"), os.path.abspath("code/exp/reglib4.py")]
    tried = []
    for p in cands:
        tried.append(p)
        if not os.path.exists(p):
            continue
        try:
            spec = importlib.util.spec_from_file_location("reglib4", p)
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
            return m, p
        except Exception:
            tried.append("load_fail:" + p)
    raise RuntimeError("cannot load reglib4; tried=%r" % (tried,))


def main():
    env = {}
    for b in ("geng", "genreg", "nauty-geng", "geng-L3"):
        env[b] = shutil.which(b)
    try:
        import igraph
        env["igraph"] = igraph.__version__
    except Exception as e:
        env["igraph"] = "MISSING:%r" % (e,)
    try:
        import pysat
        env["pysat"] = getattr(pysat, "__version__", "present")
    except Exception:
        env["pysat"] = None
    print("PROGRESS: " + json.dumps({"env": env}, ensure_ascii=False), flush=True)

    if str(env.get("igraph", "")).startswith("MISSING"):
        print("REPRO_RESULT: " + json.dumps({
            "result": "inconclusive",
            "bound": {"cells": []},
            "strategy": "probe only",
            "scaling": {},
            "reason": "python-igraph missing; enumerator cannot run",
        }, ensure_ascii=False), flush=True)
        return 3

    try:
        m, src = load_lib()
    except Exception:
        print("PROGRESS: " + json.dumps({"load_fail": traceback.format_exc()[-1500:]},
                                        ensure_ascii=False), flush=True)
        print("REPRO_RESULT: " + json.dumps({
            "result": "inconclusive", "bound": {}, "strategy": "probe only",
            "scaling": {}, "reason": "reglib4 load failed"}, ensure_ascii=False), flush=True)
        return 4
    print("PROGRESS: " + json.dumps({"loaded": src}, ensure_ascii=False), flush=True)

    # ---- 自检：同构类计数必须等于文献值 ----
    checks = [(10, 3, 21), (11, 4, 266), (12, 4, 1547)]
    scal = {}
    ok = True
    for (n, d, exp) in checks:
        t0 = time.time()
        try:
            states, levels, status = m.enumerate_regular(n, d)
            cnt = len(states) if states is not None else None
        except Exception:
            cnt, levels, status = None, [], "exception:" + traceback.format_exc()[-300:]
        dt = round(time.time() - t0, 3)
        rec = {"classes": cnt, "expected": exp, "elapsed": dt,
               "levels": levels, "status": status}
        scal["%d,%d" % (n, d)] = rec
        print("PROGRESS: " + json.dumps({"cell": [n, d], **rec}, ensure_ascii=False), flush=True)
        if status != "ok" or cnt != exp:
            ok = False

    # ---- 规模探针：(13,4) 分层规模与耗时（有时限，够不着就如实报够不着）----
    cap = float(os.environ.get("PROBE_CAP", "600"))
    t0 = time.time()

    def hook(v, sz):
        print("PROGRESS: " + json.dumps({"probe_cell": [13, 4], "level": v, "frontier": sz,
                                         "t": round(time.time() - t0, 2)}, ensure_ascii=False),
              flush=True)

    try:
        states13, levels13, status13 = m.enumerate_regular(13, 4, deadline=t0 + cap, hook=hook)
        cnt13 = len(states13) if states13 is not None else None
        conn13 = None
        if states13 is not None:
            conn13 = 0
            brfree13 = 0
            for (adj, res) in states13:
                adj = list(adj)
                if m.is_connected(13, adj):
                    conn13 += 1
                    if m.is_bridgeless(13, adj):
                        brfree13 += 1
        else:
            brfree13 = None
    except Exception:
        cnt13, levels13, status13, conn13, brfree13 = None, [], "exception", None, None
        print("PROGRESS: " + json.dumps({"probe_cell": [13, 4],
                                         "trace": traceback.format_exc()[-800:]},
                                        ensure_ascii=False), flush=True)
    dt13 = round(time.time() - t0, 3)
    rec13 = {"classes": cnt13, "connected": conn13, "connected_bridgeless": brfree13,
             "elapsed": dt13, "cap_sec": cap, "levels": levels13, "status": status13}
    scal["13,4"] = rec13
    print("PROGRESS: " + json.dumps({"probe_cell": [13, 4], **rec13}, ensure_ascii=False), flush=True)

    # 自检通过 + (13,4) 拿到类数 = 标定成功（这不是 T(n,k) 的结论）
    probe_done = ok and (cnt13 is not None)
    result = "supports" if probe_done else "inconclusive"
    print("REPRO_RESULT: " + json.dumps({
        "result": result,
        "claim": "reglib4 的 d-正则同构类枚举器在同构类计数上与文献值一致（自检 21/266/1547）",
        "bound": {"selfcheck_cells": [list(c[:2]) for c in checks],
                  "probe_cell": [13, 4], "probe_cap_sec": cap},
        "strategy": "levelwise vertex-by-vertex regular-graph generation + Erdos-Gallai prune "
                    "+ cheap invariant bucketing + BLISS colored canonical dedup",
        "scaling": scal,
        "selfcheck_ok": ok,
        "note": "本行只标定枚举器与成本曲线，不下 T(n,k) 真值表的结论",
    }, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
