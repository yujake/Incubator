"""重送/修复义务必须能被「同命题的新版本干净成立」清掉。

旧逻辑只在同一 proof_no（或同一份 manuscript）里找更晚的成立；真机上旧 sha
被更新稿取代后，干净成立落在新 proof_no / 新 manuscript 上，义务就永久开着
（000003、000000、000013、000001 的旧义务均如此）。判据钉住跨版本清账，
并保留「打回之后没有更晚成立就不得清」的反真空。
"""

import json
import pathlib

from agentflow import obligations as OB


def _root(tmp_path: pathlib.Path, rows: list[dict]) -> pathlib.Path:
    root = tmp_path / "ws"
    (root / "data").mkdir(parents=True)
    (root / "verifications").mkdir(parents=True)
    (root / "data" / "statements.json").write_text(json.dumps({
        "schema_version": 1,
        "rows": [{"stmt_id": "000001", "status": "active", "quote_reason": ""}],
    }, ensure_ascii=False), encoding="utf-8")
    (root / "verifications" / "000001.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    return root


def _row(vid: str, no: int, sha: str, verdict: str, at: str, manuscript: str) -> dict:
    return {"verification_id": vid, "statement_id": "000001", "proof_no": no,
            "proof_sha256": sha, "verdict": verdict, "at": at,
            "manuscript": manuscript}


def test_clean_sign_on_a_newer_proof_number_clears_old_obligation(tmp_path):
    a, b = "a" * 64, "b" * 64
    root = _root(tmp_path, [
        _row("v-1", 2, a, "有毛病", "2026-12-20T00:10:00+08:00", "manuscripts/B/b-old.md"),
        _row("v-2", 3, b, "成立", "2026-12-20T01:00:00+08:00", "manuscripts/B/b-new.md"),
    ])
    got = OB.resubmit_cleared(root=root, label="000001#p1", proof_sha=a)
    assert got["checked"] is True and got["cleared"] is True, got
    assert got["later_verification_id"] == "v-2", got


def test_last_fault_of_a_reused_sha_is_found_across_proof_numbers(tmp_path):
    a, b = "a" * 64, "b" * 64
    root = _root(tmp_path, [
        _row("v-1", 2, a, "成立", "2026-12-20T00:10:00+08:00", "manuscripts/B/b-old.md"),
        _row("v-2", 3, a, "有毛病", "2026-12-20T01:00:00+08:00", "manuscripts/B/b-old2.md"),
        _row("v-3", 4, b, "成立", "2026-12-20T02:00:00+08:00", "manuscripts/B/b-new.md"),
    ])
    got = OB.resubmit_cleared(root=root, label="000001#p1", proof_sha=a)
    assert got["checked"] is True and got["cleared"] is True, got
    assert got["later_verification_id"] == "v-3", got


def test_no_later_clean_sign_leaves_the_obligation_open(tmp_path):
    a = "a" * 64
    root = _root(tmp_path, [
        _row("v-1", 3, a, "有毛病", "2026-12-20T01:00:00+08:00", "manuscripts/B/b-old.md"),
    ])
    got = OB.resubmit_cleared(root=root, label="000001#p1", proof_sha=a)
    assert got["checked"] is True and got["cleared"] is False, got
