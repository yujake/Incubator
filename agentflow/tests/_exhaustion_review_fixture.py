# -*- coding: utf-8 -*-
"""夹具：在 tmp_path 里造一条带 ②③ 报告与签稿的穷举证明行（不跑模型）。

给 `test_exhaustion_review_false_positives.py` / `test_exhaustion_backing_reads_disk_sha.py` /
`test_repair_restore_misjudged_exhaustion.py` 共用；只造盘上的事实，不替产品写判断。
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Mapping

from agentflow import proofregistry as PR


def _write(root: Path, rel: str, text: str) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    return path


def write_workspace(tmp_path: Path, *, code: str,
                    enumeration: str,
                    design: str = "逐顶点枚举全部候选，并在报告里写清覆盖边界。",
                    code_path: str = "code/exp/exp-000001.py",
                    search_bound: Mapping[str, Any] | None = None,
                    extra_files: Mapping[str, str] | None = None,
                    experiment_id: str = "000001",
                    evidence_kind: str = "proof") -> dict[str, Any]:
    """写一棵最小工作区（程序 / 报告 / 签稿 / 实验行），返回根、行与签稿正文。"""
    root = tmp_path / "ws"
    root.mkdir(parents=True, exist_ok=True)
    _write(root, code_path, code)
    for rel, text in (extra_files or {}).items():
        _write(root, rel, text)

    report_rel = f"out/experiments/{experiment_id}/exhaustion.md"
    report_text = (
        f"# exp:{experiment_id} 的数值实验读数（作者：E）\n\n"
        f"- 程序：{code_path}\n\n"
        f"## 程序设计思路\n\n{design}\n\n"
        f"## 穷举论证\n\n{enumeration}\n\n"
        "## 运行环境\n\nPython 3.11.4；exit_code=0\n\n作者：E\n")
    report_path = _write(root, report_rel, report_text)
    payload = report_path.read_bytes()
    facts = {
        "path": report_rel, "bytes": len(payload),
        "sha256": hashlib.sha256(payload).hexdigest(),
        "ok": True, "problems": [],
        "blocks": {"design": len(design), "enumeration": len(enumeration),
                   "environment": 20},
        "missing": [], "experiment_id": experiment_id,
        "at": "2026-12-15T00:00:00+00:00",
    }

    body = "穷举论证：" + enumeration
    manuscript_rel = "manuscripts/E/e-proof-000000.md"
    manuscript_text = (
        "# E 的证明手稿：示例命题\n\n"
        f"- 实验号：exp:{experiment_id}\n\n"
        "## 命题\n\n示例命题。\n\n"
        f"## 证明\n\n{body}\n\n"
        "## 依赖\n\n（这一份证明没有引用任何在册命题 —— 空表就是声明。）\n")
    manuscript_path = _write(root, manuscript_rel, manuscript_text)
    mbytes = manuscript_path.read_bytes()
    proof_sha = PR.proof_sha(body)

    row: dict[str, Any] = {
        "experiment_id": experiment_id,
        "method": "exhaustive_search",
        "evidence_kind": evidence_kind,
        "code_path": code_path,
        "search_bound": dict(search_bound or {"n": 9}),
        "observations": {
            "design": design,
            "enumeration": enumeration,
            "exhaustive": True,
            "e_signature": {
                "proof_authors": ["E"], "proof_reason": "exhaustion",
                "method": "exhaustive_search", "evidence_kind": "proof",
                "design": design, "enumeration": enumeration,
                "proof_text": body, "script_path": code_path,
            },
            "exhaustion_report": facts,
            "proof_manuscript": {
                "path": manuscript_rel, "bytes": len(mbytes),
                "sha256": hashlib.sha256(mbytes).hexdigest(),
                "proof_sha256": proof_sha, "ok": True, "problems": [],
                "experiment_id": experiment_id,
            },
        },
    }
    return {"root": root, "row": row, "body": body,
            "report_rel": report_rel, "manuscript_rel": manuscript_rel,
            "proof_sha256": proof_sha}
