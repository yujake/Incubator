"""`b-register@` 读侧不能把「命题号」当「稿号」去认定稿。

真机 t-000507：键 `b-register@000016@e463…` 是命题 000016#p7 的签，实际稿是
`B/b-proof-000414.md`；closing 的 `_manuscript_rel_of(root, "000016")` 却按稿号
拼出无关的 `F/f-proof-000016.md` 并作为 `manuscript` 传给 `registration_gap`，
于是"已入库"被读成"还没收录"。`registration_gap` 应校验所给稿真的承载这份正文
（sha 对得上），对不上就回落到按正文 sha 认稿，不得拿同号稿认领。
"""

import json
import pathlib

from agentflow import obligations as OB
from agentflow.store import Store


def _root(tmp_path: pathlib.Path, *, with_verification: bool = True,
          ingested: bool = True) -> pathlib.Path:
    root = tmp_path / "ws"
    (root / "data").mkdir(parents=True)
    (root / "verifications").mkdir(parents=True)
    (root / "manuscripts" / "F").mkdir(parents=True)
    (root / "manuscripts" / "B").mkdir(parents=True)
    sha = "e" * 64
    (root / "data" / "statements.json").write_text(json.dumps({
        "schema_version": 2,
        "rows": [{
            "stmt_id": "000016", "status": "active", "proof_no": 7,
            "proof_text": "", "proof_sha256": sha if ingested else "",
            "proofs": [{"proof_no": 7, "text": "signed proof body"}] if ingested else [],
            "manuscripts": {"7": "manuscripts/B/b-proof-000414.md"},
            "bits": {"reviewed": ingested},
        }],
    }, ensure_ascii=False), encoding="utf-8")
    (root / "manuscripts" / "F" / "f-proof-000016.md").write_text(
        "# unrelated manuscript with the same number\n\n## 证明\n\nanother proof body\n",
        encoding="utf-8")
    (root / "manuscripts" / "B" / "b-proof-000414.md").write_text(
        "# the signed proof\n\n## 证明\n\nsigned proof body\n", encoding="utf-8")
    if with_verification:
        (root / "verifications" / "000016.jsonl").write_text(json.dumps({
            "verification_id": "v-1", "statement_id": "000016", "proof_no": 7,
            "proof_sha256": sha, "verdict": "成立",
            "at": "2026-12-20T09:50:41+08:00",
            "manuscript": "manuscripts/B/b-proof-000414.md",
        }, ensure_ascii=False) + "\n", encoding="utf-8")
    return root


def test_a_wrong_same_number_manuscript_does_not_hide_an_ingested_proof(tmp_path):
    root = _root(tmp_path)
    got = OB.registration_gap(
        store=Store(root), root=root, label="000016#p7", proof_sha="e" * 64,
        manuscript="manuscripts/F/f-proof-000016.md",
    )
    assert got["checked"] is True
    assert got["gap"] is False, got
    assert got["resolved_statement_id"] == "000016", got
    assert got["manuscript"] == "manuscripts/B/b-proof-000414.md", got


def test_without_a_sha_match_a_wrong_manuscript_never_clears_the_gap(tmp_path):
    root = _root(tmp_path, with_verification=False, ingested=False)
    got = OB.registration_gap(
        store=Store(root), root=root, label="000016#p7", proof_sha="e" * 64,
        manuscript="manuscripts/F/f-proof-000016.md",
    )
    assert got["checked"] is True
    assert got["gap"] is True, got
