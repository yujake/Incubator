#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E2 (t-000702) 审计：28 条 active 穷举实验行的 exhaustion.md 签况。

只读：out/experiments/<id>/exhaustion.md、verifications/**/*.jsonl。
判据：报告字节 sha256 出现在某条判词行的 object_sha256 / proof_sha256 里；
      verdict=成立 ⇒ signed；verdict=有毛病 ⇒ defective；只有旧 sha 的判词 ⇒ stale_only；
      完全没有判词 ⇒ unsigned。
输出：每行一条 JSON（28 行）+ SUMMARY 行 + 末行 REPRO_RESULT。
"""
import glob
import hashlib
import json
import os
import time

IDS = [
    "000027", "000032", "000038", "000042", "000053", "000058", "000068", "000070",
    "000073", "000076", "000082", "000098", "000110", "000113", "000116", "000118",
    "000122", "000126", "000132", "000133", "000142", "000144", "000145", "000148",
    "000151", "000157", "000158", "000159",
]


def find_root():
    cands = [os.path.abspath(os.getcwd()), os.path.dirname(os.path.abspath(__file__))]
    seen = set()
    for c in cands:
        p = c
        for _ in range(8):
            if p in seen:
                break
            seen.add(p)
            if os.path.isdir(os.path.join(p, "out", "experiments")) and os.path.isdir(os.path.join(p, "verifications")):
                return p
            np = os.path.dirname(p)
            if np == p:
                break
            p = np
    return os.getcwd()


ROOT = find_root()
T0 = time.time()


def sha_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def load_reviews():
    files = sorted(set(glob.glob(os.path.join(ROOT, "verifications", "**", "*.jsonl"), recursive=True)))
    revs = []
    for p in files:
        rel = os.path.relpath(p, ROOT).replace("\\", "/")
        try:
            with open(p, "r", encoding="utf-8", errors="replace") as fh:
                for i, line in enumerate(fh, 1):
                    s = line.strip()
                    if not s:
                        continue
                    try:
                        o = json.loads(s)
                    except Exception:
                        continue
                    if isinstance(o, dict):
                        revs.append({"file": rel, "line": i, "o": o})
        except OSError:
            continue
    return files, revs


def brief(r):
    o = r["o"]
    fs = o.get("findings")
    if not isinstance(fs, list):
        fs = []
    return {
        "file": r["file"],
        "line": r["line"],
        "verdict": o.get("verdict"),
        "object_sha256": o.get("object_sha256"),
        "object_path": o.get("object_path"),
        "defect_step": o.get("defect_step"),
        "at": o.get("at"),
        "n_findings": len(fs),
        "findings": [
            {
                "step": f.get("step"),
                "kind": f.get("kind"),
                "level": f.get("level"),
                "detail": (f.get("detail") or "")[:150],
            }
            for f in fs
        ],
    }


def main():
    files, revs = load_reviews()
    print("REVIEW_FILES: %d  REVIEW_ROWS: %d  ROOT: %s" % (len(files), len(revs), ROOT), flush=True)
    cnt = {"signed": 0, "defective": 0, "unsigned": 0, "stale_only": 0, "no_report": 0}
    for eid in IDS:
        objp = "out/experiments/%s/exhaustion.md" % eid
        ap = os.path.join(ROOT, "out", "experiments", eid, "exhaustion.md")
        if not os.path.isfile(ap):
            cnt["no_report"] += 1
            print(json.dumps({"id": eid, "state": "no_report", "object_path": objp}, ensure_ascii=False), flush=True)
            continue
        sha = sha_of(ap)
        cur = [r for r in revs if r["o"].get("object_sha256") == sha or r["o"].get("proof_sha256") == sha]
        stale = [r for r in revs if r["o"].get("object_path") == objp and r["o"].get("object_sha256") not in (None, sha)]
        signed = [r for r in cur if r["o"].get("verdict") == "成立"]
        if signed:
            state = "signed"
        elif cur:
            state = "defective"
        elif stale:
            state = "stale_only"
        else:
            state = "unsigned"
        cnt[state] += 1
        rec = {
            "id": eid,
            "state": state,
            "sha256": sha,
            "size": os.path.getsize(ap),
            "n_cur": len(cur),
            "n_stale": len(stale),
            "cur": [brief(r) for r in cur][-2:],
            "stale": [brief(r) for r in stale][-1:],
        }
        print(json.dumps(rec, ensure_ascii=False), flush=True)
    print("SUMMARY: " + json.dumps(cnt, ensure_ascii=False), flush=True)
    res = "supports" if cnt["signed"] < len(IDS) else "refutes"
    rr = {
        "result": res,
        "bound": "28 rows (fixed list from t-000565 / t-000702)",
        "strategy": "ledger_audit",
        "scaling": {"files": len(files), "rows": len(revs), "n_ids": len(IDS), "sec": round(time.time() - T0, 3)},
        "summary": cnt,
    }
    print("REPRO_RESULT: " + json.dumps(rr, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
