"""rtlib_scan2.py -- E: 判定盘上会话/运行日志里是否存有 rtlib.py 的完整源码。

背景：exp:000024（code/exp/exp-000024.py）扫描 sessions/orientation-9.jsonl 与 runs/*.json，
找到 87 个含 'def regular_classes' 的字符串候选；但它的 candidate_summary 只列了**最短**的 40 个，
无法判定是否还有「长度像完整源码」的候选（那才可能还原出 sha c11e3b9c…）。

本脚本：扫同一批文件，汇总所有含 rtlib 关键定义的字符串候选，
按长度降序报前 10（len / sha256 / 首 80 字），并判定：
  claim: S 中不存在 utf-8 sha256 等于台账记录的三把 rtlib 指纹的串，且 max len(S) < 2000。
若不成立（找到完整源码）则原样写回 code/exp/rtlib.py 并把那一条报成 counterexample。

stdout: PROGRESS 行 + 末行 REPRO_RESULT。
"""
import os
import json
import glob
import time
import hashlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
OUT = os.path.join(HERE, "rtlib.py")

TARGETS = {
    "c11e3b9c263e457d68d0da971b5548acc2355d6ec154575173d269b98f86b30a": "rtlib_restored_v2 (exp:000018/20/22/23 RT_ENV)",
    "3b2ef2a45d15980635a6f97a59ea2d27483cbabc53489902d4d693ee3719079d": "rtlib_original (exp:000001 log RT_ENV)",
}
PREFIXES = {"c2c09e73": "rtlib_restored_v1 (exp:000015 void_reason 里的前缀)"}
NEEDLES = ("def regular_classes", "def k3_factor", "def circulant_seed", "def has_global_tri_orientation")

found = set()


def walk(o):
    if isinstance(o, str):
        if any(nd in o for nd in NEEDLES):
            found.add(o)
            if o[:1] in "{[":
                try:
                    walk(json.loads(o))
                except Exception:
                    pass
    elif isinstance(o, dict):
        for v in o.values():
            walk(v)
    elif isinstance(o, list):
        for v in o:
            walk(v)


def scan_lines(path):
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                walk(json.loads(line))
            except Exception:
                continue


def scan_json(path):
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        txt = f.read()
    try:
        walk(json.loads(txt))
    except Exception:
        pass


def main():
    t0 = time.time()
    files = []
    sp = os.path.join(ROOT, "sessions", "orientation-9.jsonl")
    if os.path.exists(sp):
        files.append(sp)
    files.extend(sorted(glob.glob(os.path.join(ROOT, "runs", "*.json"))))
    for i, p in enumerate(files):
        rel = os.path.relpath(p, ROOT).replace(os.sep, "/")
        try:
            if p.endswith(".jsonl"):
                scan_lines(p)
            else:
                scan_json(p)
        except Exception as e:
            print("PROGRESS: " + json.dumps({"file": rel, "error": str(e)[:120]}), flush=True)
    print("PROGRESS: " + json.dumps({"files_scanned": len(files),
                                     "candidates": len(found),
                                     "elapsed_sec": round(time.time() - t0, 2)}), flush=True)

    items = []
    hit = None
    hit_why = ""
    for c in found:
        b = c.encode("utf-8")
        h = hashlib.sha256(b).hexdigest()
        items.append({"len": len(b), "sha256": h, "head": c[:80].replace("\n", " ")})
        if h in TARGETS:
            hit, hit_why = c, TARGETS[h]
            break
        for pre, why in PREFIXES.items():
            if h.startswith(pre):
                hit, hit_why = c, why
                break
        if hit is not None:
            break
    items.sort(key=lambda r: -r["len"])
    top = items[:10]
    for r in top[:3]:
        print("PROGRESS: " + json.dumps({"top_len": r["len"], "sha256": r["sha256"][:16]}), flush=True)

    maxlen = items[0]["len"] if items else 0
    restored = ""
    if hit is not None:
        with open(OUT, "wb") as f:
            f.write(hit.encode("utf-8"))
        restored = hashlib.sha256(hit.encode("utf-8")).hexdigest()

    claim_holds = (hit is None) and (maxlen < 2000)
    result = "supports" if claim_holds else "refutes"
    out = {"result": result,
           "bound": {"files_scanned": len(files), "candidates": len(found),
                     "max_candidate_len": maxlen},
           "strategy": "scan session/run logs for strings containing rtlib defs; report longest candidates by sha256; match against ledger rtlib fingerprints",
           "scaling": [{"n": r["len"], "sha256": r["sha256"][:16]} for r in top],
           "top_candidates": top,
           "hit": bool(hit), "hit_why": hit_why, "restored_sha256": restored,
           "elapsed_sec": round(time.time() - t0, 2)}
    if not claim_holds:
        out["counterexample"] = {"len": items[0]["len"] if hit is None else len(hit.encode("utf-8")),
                                 "sha256": (items[0]["sha256"] if hit is None else restored),
                                 "head": (items[0]["head"] if hit is None else hit[:80].replace("\n", " "))}
    print("REPRO_RESULT: " + json.dumps(out), flush=True)


if __name__ == "__main__":
    main()
