# -*- coding: utf-8 -*-
"""给夹具工作区造「真 V 签」（3 票 clean + 侧文件 + 稿头签块）。

2026-12-02 起，继承的筛选口径是「命题台账只继承有真 V 签的」（业主逐字）。于是
"源里有一条带稿的命题"不再等于"它会进目标"：夹具必须先让它「真的签过」，否则
被测的落盘 / 领号 / 重写那几条判据全都量不到东西（源里的命题一条都不进）。

这一份只造「签」，不改产品口径：签的读法是产品唯一的 `vsigns.sign_reading`，
所以这里写的三样东西必须与产品落签时写的一致：

| 落点 | 内容 |
|---|---|
| `verifications/pending/<正文sha>.jsonl` | 3 行 `review_pass=1..3`、`verdict=成立`、`secretary_judge.axis="clean"` |
| `out/vsigns/<正文sha>.json` | `need/streak/verdict` + 三张 `passes` + `manuscript_write`（字节 sha 与正文 sha 分开） |
| 稿头 `- V 签：…；台账=…；手稿号=…` | `manuscript_sign_reading` 读的那一行（有就替换，没有就插在标题后） |

用法（源表行必须已经有 `manuscripts`）：``make_signed(root, row)``，返回正文 sha。
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from agentflow import proofregistry as PR
from agentflow import vsigns as VS


def _write(root: Path, rel: str, data: bytes) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _dumps(doc: Any) -> str:
    return json.dumps(doc, ensure_ascii=False, indent=2, default=str) + "\n"


def _put_mark(text: str, mark: str) -> str:
    lines = text.split("\n")
    for index, line in enumerate(lines):
        if line.strip().startswith("- V 签："):
            lines[index] = mark
            return "\n".join(lines)
    if lines and lines[0].startswith("#"):
        return "\n".join([lines[0], "", mark] + lines[1:])
    return "\n".join([mark, ""] + lines)


def make_signed_row(root: str | Path, *, stmt_id: str, ms_id: str,
                    kind: str = "theorem", status: str = "active",
                    label: str = "", statement_text: str = "", body: str = "",
                    family: str = "f-proof", secretary: str = "secretary:B") -> dict:
    """造一条「真签」命题：写稿 + 造签 + 返回可落库的 statements 行。

    `family` / `ms_id` 决定稿的落点（`manuscriptfamily.relpath`，族目录的唯一真身）。
    """
    from agentflow import manuscriptfamily as MF

    base = Path(root)
    rel = MF.relpath(family, ms_id)
    text = ("# 夹具手稿：" + (label or stmt_id) + "\n\n"
            "- 稿族：" + family + "\n"
            "- 命题号：stmt:" + stmt_id + "\n"
            "- 手稿号=" + ms_id + "\n\n"
            "## 命题\n\n" + (statement_text or label or stmt_id) + "\n\n"
            "## 证明\n\n" + (body or "夹具正文：" + stmt_id + "。\n"))
    _write(base, rel, text.encode("utf-8"))
    row = {
        "stmt_id": stmt_id, "origin": "own_result", "kind": kind, "label": label,
        "statement_text": statement_text or label, "statement_full": statement_text or label,
        "proof_text": "", "proof_sha256": "", "status": status,
        "manuscripts": {"1": rel}, "manuscript_id": ms_id,
        "manuscript_family": family, "proof_no": 1, "manuscript_sha256": {},
        "quote_verified": None,
        "quote_reason": "夹具：自产命题，不引外部文献、没有第二份可比文本。",
        "created_at": "2026-01-01T00:00:00+08:00", "created_by": "agent-B-B1",
        "bits": {},
    }
    make_signed(base, row, secretary=secretary)
    return row


def make_concept_row(stmt_id: str, *, label: str = "", full: str = "",
                     reviewed: bool = True) -> dict:
    """造一条非命题行（`concept`）：默认是审过的好概念（bits.reviewed=true），
    与命题的真签同一把尺；`reviewed=False` 造未签概念（只应在依赖面里被继承）。"""
    return {
        "stmt_id": stmt_id, "origin": "own_result", "kind": "concept",
        "label": label or stmt_id, "statement_text": full or label,
        "statement_full": full or label, "proof_text": "", "proof_sha256": "",
        "status": "active", "manuscripts": None, "manuscript_id": None,
        "manuscript_family": None, "manuscript_sha256": None,
        "quote_verified": None, "quote_reason": "夹具：概念行，按设计没有 V 签。",
        "created_at": "2026-01-01T00:00:00+08:00", "created_by": "agent-B-B1",
           "bits": ({"reviewed": True,
                     "evidence": {"reviewed_by": {"evidence": "fixture:好概念"}}}
                    if reviewed else {}),
       }


def make_signed(root: str | Path, row: dict, *, secretary: str = "secretary:B",
                at: str = "2026-01-01T00:00:00+08:00", need: int = 3) -> str:
    """把一行（已有 `manuscripts`）变成"真签过的"；返回正文 sha（写不进 ⇒ AssertionError）。"""
    base = Path(root)
    mss = row.get("manuscripts") or {}
    if not mss:
        raise AssertionError("make_signed 需要这一行已经有 manuscripts（真签绑的是正文）")
    key = sorted(mss, key=lambda k: int(k) if str(k).isdigit() else -1)[-1]
    rel = str(mss[key])
    path = base / rel
    if not path.is_file():
        raise AssertionError(f"make_signed 找不到手稿：{rel}")
    text = path.read_text(encoding="utf-8")
    if not VS.manuscript_proof_body(text).strip():
        text = text.rstrip("\n") + "\n\n## 证明\n\n夹具正文。\n"
    stmt_id = str(row.get("stmt_id") or "")
    call = f"call-fixture-{stmt_id}"
    sha = PR.proof_sha(VS.manuscript_proof_body(text))
    ledger_rel = f"verifications/pending/{sha}.jsonl"
    vote_ids = [f"u-{int(stmt_id)}{i}" if stmt_id.isdigit() else f"u-fixture-{i}"
                for i in range(1, need + 1)]
    mark = (f"- V 签：已签=true；判词=成立；连续={need}/{need}；正文sha={sha}；"
            f"时间={at}；签名者={secretary}；台账={ledger_rel}#{vote_ids[-1]}；"
            f"手稿号={str(row.get('manuscript_id') or '')}")
    text = _put_mark(text, mark)
    path.write_text(text, encoding="utf-8")
    byte_sha = hashlib.sha256(path.read_bytes()).hexdigest()
    votes = []
    for index, vid in enumerate(vote_ids, start=1):
        votes.append({
            "at": at, "verification_id": vid, "verdict": "成立",
            "review_call": call, "review_pass": index, "proof_sha256": sha,
            "object_path": rel, "object_sha256": byte_sha, "statement_id": stmt_id,
            "stmt_id": stmt_id, "secretary_judge": {"axis": "clean", "checked": True},
            "unresolved_errors": 0, "citation_checks": [], "findings": [],
            "landed": "pending", "claim_landing": "pending",
            "why": "夹具：逐条核对通过（造的是真签）。",
        })
    _write(base, ledger_rel, "".join(json.dumps(v, ensure_ascii=False) + "\n"
                                     for v in votes).encode("utf-8"))
    sign = {
        "artifact_path": rel, "artifact_sha": sha,
        "artifact_sha_rule": "proofregistry.proof_sha(proof_text)；与行 proof_sha256 同一个值",
        "at": at, "count": need, "need": need, "streak": need, "verdict": "成立",
        "count_unit": "manuscript+proof_sha256", "counted_by": "sign_counting",
        "crossed_calls": 1, "decided_by": "secretary_judge", "legacy": False,
        "statement_id": stmt_id, "ledger": f"{ledger_rel}#{vote_ids[-1]}",
        "envelope": {"at": at, "issued_by": "agent-V-V1", "kind": "v-sign-issued",
                     "to": secretary},
        "passes": [{"at": at, "proof_sha256": sha, "verdict": "成立",
                    "verification_id": vid, "review_pass": i, "review_call": call,
                    "axis": "clean", "object_path": rel}
                   for i, vid in enumerate(vote_ids, start=1)],
        "objections": [],
        "manuscript_write": {
            "path": rel, "state": "written", "written": True, "line": 4,
            "body_sha256": sha, "body_mismatch": False, "missing": False,
            "artifact": {"bytes": len(path.read_bytes()), "checked": True, "path": rel,
                         "registered": True, "sha256": byte_sha},
            "reading": {"at": at, "found": True, "signed": True, "verdict": "成立",
                        "streak": need, "need": need, "proof_sha256": sha,
                        "manuscript_id": str(row.get("manuscript_id") or ""),
                        "manuscript_key": str(row.get("manuscript_id") or ""),
                        "identity_state": "resolved",
                        "ledger": f"{ledger_rel}#{vote_ids[-1]}", "mark": mark},
        },
    }
    _write(base, f"out/vsigns/{sha}.json", _dumps(sign).encode("utf-8"))
    bits = dict(row.get("bits") or {})
    evidence = dict(bits.get("evidence") or {})
    evidence.update({"proof_source": "own",
                     "reviewed_by": {"verifier": "V", "verification_id": vote_ids[-1],
                                     "verdict": "成立", "proof_sha256": sha,
                                     "evidence": f"{ledger_rel}#{vote_ids[-1]}"}})
    bits["evidence"] = evidence
    row["bits"] = bits
    row["proof_sha256"] = sha
    row["manuscript_sha256"] = {str(key): byte_sha}
    reading = VS.sign_reading(base, statement_id=stmt_id, manuscript_path=rel)
    if reading.get("state") != "signed":
        raise AssertionError(f"夹具造签失败：{stmt_id} state={reading.get('state')} "
                             f"why={reading.get('why')}")
    return sha
