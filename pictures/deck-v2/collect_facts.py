# -*- coding: utf-8 -*-
"""Collect live facts from projects/my-research-7 + repo for the deck build."""
from __future__ import annotations

import json
import pathlib
import re
from collections import Counter

from pypdf import PdfReader

BASE = pathlib.Path(r"D:\Incubator")
ROOT = BASE / "projects" / "my-research-7"
OUT = BASE / "temp" / "pptrework" / "facts.json"


def rows(name):
    p = ROOT / "data" / f"{name}.json"
    if not p.is_file():
        return []
    return json.loads(p.read_text(encoding="utf-8")).get("rows", [])


def main():
    f = {}
    st = rows("statements")
    ex = rows("experiments")
    lit = rows("literature")
    rel = rows("relations")
    deps = rows("dependencies")
    docs = rows("documents")
    tasks = rows("tasks")
    finds = rows("review_findings")
    usage = rows("usage_ledger")
    f["n_statements"] = len(st)
    f["stmt_kinds"] = dict(Counter(str(x.get("kind")) for x in st))
    f["stmt_grades"] = dict(Counter(str((x.get("bits") or {}).get("grade")) for x in st))
    f["n_experiments"] = len(ex)
    f["exp_methods"] = dict(Counter(str(x.get("method")) for x in ex))
    f["n_literature"] = len(lit)
    f["n_relations"] = len(rel)
    f["n_dependencies"] = len(deps)
    f["n_documents"] = len(docs)
    f["task_status"] = dict(Counter(str(x.get("status")) for x in tasks))
    f["task_outcome"] = dict(Counter(str(x.get("outcome")) for x in tasks))
    f["n_tasks"] = len(tasks)
    f["finding_status"] = dict(Counter(str(x.get("status")) for x in finds))
    f["n_findings"] = len(finds)
    f["n_usage"] = len(usage)
    f["usd"] = round(sum(float(x.get("usd") or 0) for x in usage), 4)
    f["tokens_in"] = sum(int(x.get("tokens_in") or 0) for x in usage)
    f["tokens_out"] = sum(int(x.get("tokens_out") or 0) for x in usage)
    f["cache_hit"] = sum(int(x.get("cache_hit_tokens") or 0) for x in usage)
    f["cache_miss"] = sum(int(x.get("cache_miss_tokens") or 0) for x in usage)
    f["cache_hit_rate"] = round(f["cache_hit"] / max(1, f["cache_hit"] + f["cache_miss"]), 4)
    f["budget"] = 20.0
    bp = ROOT / "budget.json"
    if bp.is_file():
        try:
            f["budget"] = float(json.loads(bp.read_text(encoding="utf-8")).get("total_usd") or 20.0)
        except Exception:
            pass
    # events / artifacts / signs
    evp = ROOT / "data" / "events.jsonl"
    ev_lines = evp.read_text(encoding="utf-8", errors="ignore").splitlines() if evp.is_file() else []
    f["n_events"] = len(ev_lines)
    f["event_ops"] = dict(Counter(json.loads(l).get("op") for l in ev_lines if l.strip()).most_common())
    art = ROOT / "ARTIFACTS.jsonl"
    f["n_artifacts"] = sum(1 for l in art.read_text(encoding="utf-8", errors="ignore").splitlines() if l.strip()) if art.is_file() else 0
    vs = [p for p in (ROOT / "out" / "vsigns").glob("*.json") if p.name != "issued.json"] if (ROOT / "out" / "vsigns").is_dir() else []
    f["n_vsigns"] = len(vs)
    f["n_verif_files"] = len(list((ROOT / "verifications").glob("*.jsonl"))) if (ROOT / "verifications").is_dir() else 0
    f["n_manuscript_files"] = sum(1 for p in (ROOT / "manuscripts").rglob("*") if p.is_file()) if (ROOT / "manuscripts").is_dir() else 0
    f["n_out_files"] = sum(1 for p in (ROOT / "out").rglob("*") if p.is_file()) if (ROOT / "out").is_dir() else 0
    sess = list((ROOT / "sessions").glob("*.jsonl")) if (ROOT / "sessions").is_dir() else []
    f["session_mb"] = round(sum(p.stat().st_size for p in sess) / 1048576, 2)
    f["n_runs"] = len(list((ROOT / "runs").glob("*.json"))) if (ROOT / "runs").is_dir() else 0
    leans = sorted(p.name for p in (ROOT / "code" / "formal").glob("*.lean")) if (ROOT / "code" / "formal").is_dir() else []
    f["lean_files"] = leans
    # sessions first/last ts
    first_ts = last_ts = ""
    for p in sess:
        for l in p.read_text(encoding="utf-8", errors="ignore").splitlines():
            try:
                e = json.loads(l)
            except Exception:
                continue
            ts = str(e.get("ts") or "")
            if ts:
                first_ts = ts if (not first_ts or ts < first_ts) else first_ts
                last_ts = ts if ts > last_ts else last_ts
    f["first_ts"] = first_ts
    f["last_ts"] = last_ts
    # run wall clock from first/last ts
    try:
        from datetime import datetime
        a = datetime.fromisoformat(first_ts[:19]); b = datetime.fromisoformat(last_ts[:19])
        f["wall_min"] = int((b - a).total_seconds() // 60)
    except Exception:
        f["wall_min"] = 0
    # documents / review
    d = docs[0] if docs else {}
    f["doc"] = {k: str(d.get(k) or "") for k in ("doc_id", "title", "status", "review_rounds",
                                                "review_verdict", "reviewed_paper_sha256",
                                                "paper_path", "tex_path")}
    hl = ROOT / "out" / "report" / "h-review-ledger.jsonl"
    hrows = [json.loads(l) for l in hl.read_text(encoding="utf-8", errors="ignore").splitlines() if l.strip()] if hl.is_file() else []
    f["h_rows"] = len(hrows)
    f["h_verdicts"] = [str(x.get("verdict") or "") for x in hrows]
    f["h_rounds"] = [str(x.get("round") or "") for x in hrows]
    f["h_last"] = {k: str(hrows[-1].get(k) or "") for k in ("round", "verdict", "paper_sha256", "at")} if hrows else {}
    # mapping
    mp = ROOT / "out" / "package" / "MAPPING.json"
    mrows = json.loads(mp.read_text(encoding="utf-8")).get("rows", []) if mp.is_file() else []
    f["n_mapping"] = len(mrows)
    f["mapping_theorems"] = sum(1 for r in mrows if str(r.get("kind")) in ("theorem", "lemma", "proposition", "corollary"))
    f["mapping_rows"] = mrows
    # trace candidate: a theorem row with reviewed 成立 and real proof manuscript
    trace = None
    for r in mrows:
        if str(r.get("kind")) != "theorem":
            continue
        if "成立" not in str(r.get("reviewed") or ""):
            continue
        trace = r
        break
    if trace is None:
        trace = next((r for r in mrows if str(r.get("kind")) == "theorem"), {})
    f["trace"] = trace
    # formal lemma evidence
    smap = {str(x.get("stmt_id")): x for x in st}
    s165 = smap.get("000165", {})
    f["formal"] = {
        "stmt": "000165",
        "kind": s165.get("kind"),
        "grade": (s165.get("bits") or {}).get("grade"),
        "formal": (s165.get("bits") or {}).get("formal") or {},
        "manuscripts": s165.get("manuscripts") or {},
        "proof_sha256": s165.get("proof_sha256") or "",
    }
    # mapping lemma 000165 lean info
    for r in mrows:
        if str(r.get("ledger_id") or "").startswith("stmt:000165"):
            f["formal"]["mapping"] = r
            break
    # trace full: statement row + vsign file matching proof_sha256
    tsid = str(trace.get("ledger_id") or "").split("#")[0].replace("stmt:", "") if trace else ""
    srow = smap.get(tsid, {}) if tsid else {}
    f["trace_stmt"] = {k: str(srow.get(k) or "") for k in ("stmt_id", "kind", "label", "status", "proof_text")}
    f["trace_stmt"]["proof_sha256"] = str(srow.get("proof_sha256") or "")
    f["trace_stmt"]["manuscripts"] = srow.get("manuscripts") or {}
    f["trace_stmt"]["bits"] = {k: v for k, v in (srow.get("bits") or {}).items() if k in ("proof", "numeric", "formal", "reviewed", "audited", "grade")}
    f["trace_no"] = str(trace.get("proof_no") or "1") if trace else "1"
    sha = f["trace_stmt"]["proof_sha256"]
    f["trace_sign"] = {}
    if sha:
        sp = ROOT / "out" / "vsigns" / f"{sha}.json"
        if sp.is_file():
            try:
                f["trace_sign"] = json.loads(sp.read_text(encoding="utf-8"))
            except Exception:
                pass
    # paper quotes
    try:
        tex = (ROOT / "out" / "package" / "main.tex").read_text(encoding="utf-8", errors="ignore")
        mt = re.search(r"\\title\{(.*?)\}", tex, re.S)
        f["paper_title"] = re.sub(r"\s+", " ", mt.group(1)).strip() if mt else ""
        ma = re.search(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", tex, re.S)
        f["paper_abstract"] = re.sub(r"\s+", " ", ma.group(1)).strip() if ma else ""
        i = tex.find("read line by line by a reviewer")
        if i >= 0:
            f["paper_evidence_quote"] = re.sub(r"\s+", " ", tex[max(0, i - 330): i + 620]).strip()
        j = tex.find("do not determine")
        if j < 0:
            j = tex.find("remains open")
        if j >= 0:
            f["paper_open_quote"] = re.sub(r"\s+", " ", tex[max(0, j - 120): j + 320]).strip()
    except Exception:
        pass
    f["mapping_excerpt"] = [
        {k: str(r.get(k) or "") for k in ("kind", "label", "ledger_id", "proof_no", "reviewed")}
        for r in mrows if str(r.get("kind")) in ("theorem", "lemma", "proposition", "conjecture", "corollary")
    ]
    f["theorem_graded"] = [str(x.get("stmt_id")) for x in st if (x.get("bits") or {}).get("grade") == "theorem"]
    # paper page count
    pdf = ROOT / "out" / "package" / "main.pdf"
    try:
        f["pdf_pages"] = len(PdfReader(str(pdf)).pages)
    except Exception:
        f["pdf_pages"] = 0
    # closing facts if captured separately
    cp = BASE / "temp" / "pptrework" / "closing.json"
    if cp.is_file():
        f["closing"] = json.loads(cp.read_text(encoding="utf-8"))
    else:
        f["closing"] = {}
    # latest status report name
    rep = ROOT / "out" / "report"
    stats = sorted(rep.glob("STATUS-*.md")) if rep.is_dir() else []
    f["status_report"] = stats[-1].name if stats else ""
    OUT.write_text(json.dumps(f, ensure_ascii=False, indent=1), encoding="utf-8")
    print("wrote", OUT, "| tasks", f["n_tasks"], "| usd", f["usd"], "| wall", f["wall_min"],
          "| stmts", f["n_statements"], "| trace", tsid, f.get("trace_no"), "| doc", f["doc"].get("status"),
          f["doc"].get("review_verdict"), "| pages", f["pdf_pages"])


if __name__ == "__main__":
    main()
