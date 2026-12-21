"""recover_rtlib.py -- E: 从盘上会话/运行记录恢复 code/exp/rtlib.py 的重建版正文。

背景：code/exp/rtlib.py 在盘上缺失（exp:000016 的 driver code/exp/exp-000006.py 依赖它）。
台账 exp:000018 的 params.restored_code 与 exp:000020/000022/000023 的 RT_ENV 记录：
重建版 rtlib 的 sha256 = c11e3b9c263e457d68d0da971b5548acc2355d6ec154575173d269b98f86b30a。
本脚本扫描 sessions/orientation-9.jsonl 与 runs/*.json 的记录，找出含 'def regular_classes'
的正文候选，按 sha256 认 TARGET 那一份；命中则原样写回 code/exp/rtlib.py。

stdout: PROGRESS 若干行 + 末行 REPRO_RESULT（result / bound / strategy / scaling）。
"""
import os
import sys
import json
import time
import glob
import hashlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
TARGET = "c11e3b9c263e457d68d0da971b5548acc2355d6ec154575173d269b98f86b30a"
NEEDLE = "def regular_classes"
OUT = os.path.join(HERE, "rtlib.py")

found = set()


def walk(o):
    if isinstance(o, str):
        if NEEDLE in o:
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
    n = 0
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            n += 1
            line = line.strip()
            if not line:
                continue
            try:
                walk(json.loads(line))
            except Exception:
                continue
    return n


def scan_json(path):
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        txt = f.read()
    try:
        walk(json.loads(txt))
    except Exception:
        pass


def main():
    t_all = time.time()
    files = []
    sp = os.path.join(ROOT, "sessions", "orientation-9.jsonl")
    if os.path.exists(sp):
        files.append(sp)
    files.extend(sorted(glob.glob(os.path.join(ROOT, "runs", "*.json"))))
    scaling = []
    for i, p in enumerate(files):
        t0 = time.time()
        rel = os.path.relpath(p, ROOT).replace(os.sep, "/")
        if p.endswith(".jsonl"):
            n = scan_lines(p)
        else:
            scan_json(p)
            n = 0
        rec = {"file": rel, "lines": n, "candidates_so_far": len(found),
               "sec": round(time.time() - t0, 2)}
        scaling.append(rec)
        print("PROGRESS: " + json.dumps({"files_done": i + 1, "files_total": len(files),
                                         "candidates": len(found),
                                         "last": rel,
                                         "elapsed_sec": round(time.time() - t_all, 1)}),
              flush=True)

    hit = None
    hit_variant = ""
    for c in found:
        if hashlib.sha256(c.encode("utf-8")).hexdigest() == TARGET:
            hit = c
            hit_variant = "as-is"
            break
    if hit is None:
        for c in found:
            for name, v in (("plus_nl", c + "\n"),
                            ("strip_plus_nl", c.rstrip("\n") + "\n")):
                if hashlib.sha256(v.encode("utf-8")).hexdigest() == TARGET:
                    hit = v
                    hit_variant = name
                    break
            if hit is not None:
                break

    rendered = []
    for c in sorted(found, key=len)[:40]:
        b = c.encode("utf-8")
        rendered.append({"len": len(b),
                         "sha256": hashlib.sha256(b).hexdigest(),
                         "head": c[:70].replace("\n", " ")})

    restored = False
    disk_sha = ""
    if hit is not None:
        with open(OUT, "wb") as f:
            f.write(hit.encode("utf-8"))
        with open(OUT, "rb") as f:
            disk_sha = hashlib.sha256(f.read()).hexdigest()
        restored = (disk_sha == TARGET)

    result = "supports" if restored else "inconclusive"
    out = {"result": result,
           "bound": {"target_sha256": TARGET,
                     "files_scanned": len(files),
                     "candidates": len(found)},
           "strategy": "recover exact source: scan session/run logs for strings containing 'def regular_classes', match sha256 against ledger-recorded rtlib sha",
           "scaling": scaling[-8:],
           "candidate_summary": rendered,
           "hit_variant": hit_variant,
           "restored": restored,
           "restored_path": "code/exp/rtlib.py" if restored else "",
           "restored_sha256": disk_sha,
           "runtime_sec": round(time.time() - t_all, 1)}
    print("REPRO_RESULT: " + json.dumps(out), flush=True)


if __name__ == "__main__":
    main()
