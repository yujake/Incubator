#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""LEDGER AUDIT (dry run): which experiments rows claim proof-level exhaustive evidence,
and which of them are covered by a real V signature in verifications/.

Writes nothing to data/ (that is the Store's write face, not mine).
Only writes a machine-readable plan under work/E/.

Matching rule (as the task states it): a row is SIGNED iff some verifications/**/*.jsonl
line carries a 64-hex sha value equal to the byte sha256 of that row's exhaustion report
(out/experiments/<id>/exhaustion.md) -- or of the file named in verifications/pending/<sha>.jsonl.
"""
import hashlib
import json
import os
import sys

ROOT = os.getcwd()
EXP = os.path.join(ROOT, "data", "experiments.json")
VER = os.path.join(ROOT, "verifications")
HEX = set("0123456789abcdef")


def sha_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def is_sha64(s):
    return len(s) == 64 and set(s) <= HEX


def collect(obj, out):
    if isinstance(obj, dict):
        for v in obj.values():
            collect(v, out)
    elif isinstance(obj, list):
        for v in obj:
            collect(v, out)
    elif isinstance(obj, str):
        s = obj.strip().lower()
        if is_sha64(s):
            out.add(s)


# ---------- 1) index every sha appearing in verifications/ ----------
sig_index = {}
files = []
for dirpath, _dirs, names in os.walk(VER):
    for n in names:
        if n.endswith(".jsonl"):
            files.append(os.path.join(dirpath, n))
files.sort()
bad_lines = 0
lines_read = 0
for fp in files:
    rel = os.path.relpath(fp, ROOT)
    base = os.path.basename(fp)[:-len(".jsonl")].lower()
    if is_sha64(base):
        sig_index.setdefault(base, {"file": rel, "line": 0, "how": "filename"})
    try:
        with open(fp, "r", encoding="utf-8", errors="replace") as f:
            for i, line in enumerate(f, 1):
                line = line.strip()
                if not line:
                    continue
                lines_read += 1
                try:
                    obj = json.loads(line)
                except Exception:
                    bad_lines += 1
                    continue
                found = set()
                collect(obj, found)
                for s in found:
                    sig_index.setdefault(s, {"file": rel, "line": i, "how": "line"})
    except Exception:
        bad_lines += 1

print("PROGRESS: " + json.dumps({"verif_files": len(files), "verif_lines": lines_read,
                                 "distinct_sha_in_verifications": len(sig_index),
                                 "bad_lines": bad_lines}, ensure_ascii=False))

# ---------- 2) read the ledger ----------
with open(EXP, "r", encoding="utf-8") as f:
    data = json.load(f)
rows = data.get("rows") or []


def esig_of(r):
    o = r.get("observations") or {}
    e = o.get("e_signature") if isinstance(o, dict) else None
    if isinstance(e, dict):
        return e.get("signed_by")
    return None


def report_candidates(r):
    rid = str(r.get("experiment_id"))
    ps = [os.path.join("out", "experiments", rid, "exhaustion.md")]
    obs = r.get("observations") or {}
    if isinstance(obs, dict):
        for k in ("report_path", "proof_manuscript", "manuscript_path", "exhaustion_report"):
            v = obs.get(k)
            if isinstance(v, str) and v:
                ps.append(v)
    for p in (r.get("artifact_paths") or []):
        if isinstance(p, str) and p:
            ps.append(p)
    keep = []
    for p in ps:
        ap = os.path.join(ROOT, p) if not os.path.isabs(p) else p
        if os.path.isfile(ap):
            keep.append((p, ap))
    seen = set()
    out = []
    for p, ap in keep:
        if ap in seen:
            continue
        seen.add(ap)
        out.append((p, ap))
    return out


scope_a = [r for r in rows if r.get("method") == "exhaustive_search"
           and r.get("evidence_kind") == "proof"]
scope_proof = [r for r in rows if r.get("evidence_kind") == "proof"]
scope_esig = [r for r in rows if esig_of(r) == "V"]
scope_claim_exh = [r for r in rows if any(w in (r.get("claim") or "")
                                          for w in ("穷举", "穷尽", "exhaustive"))]

signed, unsigned, unjudgeable, voided_nosig = [], [], [], []
detail = []
for r in scope_a:
    rid = str(r.get("experiment_id"))
    st = r.get("status") or "active"
    shas = []
    for rel, ap in report_candidates(r):
        try:
            shas.append([rel, sha_file(ap)])
        except Exception:
            pass
    hit = None
    for rel, s in shas:
        if s in sig_index:
            hit = {"sha256": s, "sign": sig_index[s], "report": rel}
            break
    item = {"experiment_id": rid, "status": st, "result": r.get("result"),
            "e_signature_signed_by": esig_of(r), "report_shas": shas}
    if hit:
        item["signature"] = hit
        signed.append(item)
    elif not shas:
        item["missing"] = "盘上没有该行的 exhaustion 报告文件，无从比 sha"
        unjudgeable.append(item)
    elif st == "voided":
        item["signature"] = None
        voided_nosig.append(item)
    else:
        item["signature"] = None
        item["verdict"] = "no_signature_covers_this_report"
        unsigned.append(item)
    detail.append(item)

summary = {
    "rows_total": len(rows),
    "scope_exhaustive_and_proof": len(scope_a),
    "scope_evidence_kind_proof_any_method": len(scope_proof),
    "scope_e_signature_signed_by_V": len(scope_esig),
    "scope_claim_mentions_exhaustive": len(scope_claim_exh),
    "signed": len(signed),
    "unsigned_active": len(unsigned),
    "unsigned_but_voided": len(voided_nosig),
    "unjudgeable_no_report": len(unjudgeable),
    "verif_files_scanned": len(files),
    "distinct_sha_in_verifications": len(sig_index),
}
print("SUMMARY: " + json.dumps(summary, ensure_ascii=False, sort_keys=True))
for bucket, name in ((signed, "SIGNED"), (unsigned, "UNSIGNED"),
                     (voided_nosig, "VOIDED_NOSIG"), (unjudgeable, "UNJUDGEABLE")):
    for it in bucket:
        print("%s %s status=%s esig=%s sign=%s" % (
            name, it["experiment_id"], it["status"], it["e_signature_signed_by"],
            json.dumps(it.get("signature"), ensure_ascii=False)))

os.makedirs(os.path.join(ROOT, "work", "E"), exist_ok=True)
with open(os.path.join(ROOT, "work", "E", "exhaustion-signature-audit.json"),
          "w", encoding="utf-8") as f:
    json.dump({"summary": summary, "detail": detail}, f, ensure_ascii=False, indent=1)

ce = {}
res = "supports"
if unsigned:
    res = "refutes"
    ce = {"experiment_id": unsigned[0]["experiment_id"],
          "report_sha256": (unsigned[0]["report_shas"] or [[None, None]])[0][1],
          "gap": "verifications/ 下没有一行带这个 sha 的签"}
elif unjudgeable:
    res = "inconclusive"

repro = {"result": res,
         "bound": "rows=%d (scope exhaustive_search+proof)" % len(scope_a),
         "strategy": "ledger audit: sha256(exhaustion.md) vs all shas appearing under verifications/",
         "scaling": "1 pass over experiments.json (%d rows) + %d verif files" % (len(rows), len(files))}
if ce:
    repro["counterexample"] = ce
print("REPRO_RESULT: " + json.dumps(repro, ensure_ascii=False))
