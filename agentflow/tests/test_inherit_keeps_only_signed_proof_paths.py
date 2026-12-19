"""继承证明路径口径：好命题只带自己的已签路径与手稿；坏路径剔除；路径号重编。

2026-12-19 真机验收 000000：源 000030 的 manuscripts 10 槽里，有一份只读到
signed_other_copy（借用签）的历史稿 b-proof-000104；继承原样搬了 10 条，后来
B 又开了两份未签 polish copy（11/12），页面看起来"有 12 条证明路径"。
口径：保留所有 state=signed 的路径与手稿；现行 proof_no 若为 signed_other_copy
保留；其余剔除；剩余 proof_no 按 1..N 重编并同步 proofs/proof_history/reviewed_by。
"""
from __future__ import annotations

import copy
import pathlib
import sys

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import inherit_filter as F  # noqa: E402
from agentflow import vsigns  # noqa: E402


def _tables(row: dict) -> dict:
    return {"statements": [row], "experiments": [], "dependencies": [],
            "relations": [], "literature": [], "documents": [],
            "analysis_reports": []}


def _triage() -> dict:
    return {"checked": True, "scanned": 1, "kept": ["000010"],
            "rejected": [], "by_reason": {}}


def _row(manuscripts: dict, proof_no: int) -> dict:
    return {
        "stmt_id": "000010", "kind": "theorem", "status": "active",
        "label": "探针命题", "statement_text": "探针命题",
        "proof_no": proof_no,
        "manuscripts": manuscripts,
        "manuscript_sha256": {k: f"{i:064x}" for i, k in enumerate(manuscripts, 1)},
        "proofs": [{"proof_no": k, "text": f"proof {k}", "proof_sha256": f"{i:064x}"}
                   for i, k in enumerate(manuscripts, 1)],
        "proof_history": [{"proof_no": str(k), "text": f"old {k}", "sha": "a" * 64}
                          for k in manuscript_sha_keys(manuscripts)],
        "bits": {"evidence": {"reviewed_by": {
            "proof_no": proof_no, "manuscript": manuscripts[str(proof_no)]}}},
        "_grade_recomputed": {"proof_no": 1},
    }


def manuscript_sha_keys(manuscripts: dict) -> list[str]:
    return list(manuscripts)


def test_a_unsigned_borrowed_and_current_other_copy_paths_are_pruned_and_renumbered(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    root = tmp_path / "src"
    root.mkdir()
    mss = {"1": "manuscripts/F/f-proof-000001.md",
           "2": "manuscripts/B/b-proof-000002.md",
           "3": "manuscripts/B/b-proof-000003.md",
           "4": "manuscripts/B/b-proof-000004.md"}
    row = _row(mss, 4)
    states = {"1": "signed", "2": "signed_other_copy", "3": "signed_other_copy",
              "4": "signed_other_copy"}

    def fake_sign(root, statement_id="", proof_no=1, manuscript_path="", **kw):
        return {"checked": True, "state": states.get(str(proof_no), "unsigned")}

    monkeypatch.setattr(vsigns, "sign_reading", fake_sign)
    got = F.filter_tables(_tables(row), _triage(), root=root)
    one = got["tables"]["statements"][0]
    # 4 是现行 proof_no 且 signed_other_copy：保留它；2/3 也是 signed_other_copy 但不是现行 ⇒ 剔除；
    # 1 是 signed ⇒ 保留。剩下 1,4 重编为 1,2；现行 4 → 2。
    assert list(one["manuscripts"]) == ["1", "2"], one["manuscripts"]
    assert one["proof_no"] == 2, one["proof_no"]
    assert [p["proof_no"] for p in one["proofs"]] == ["1", "2"], one["proofs"]
    assert [h["proof_no"] for h in one["proof_history"]] == ["1", "2"], one["proof_history"]
    assert one["bits"]["evidence"]["reviewed_by"]["proof_no"] == 2
    assert one["_grade_recomputed"]["proof_no"] == 1
    rep = got["readings"]["proof_paths"][0]
    assert {x["proof_no"] for x in rep["dropped"]} == {"2", "3"}, rep
    assert rep["renumbered"] == [{"old": "4", "new": "2"}], rep


def test_b_a_bad_path_dropped_and_signed_paths_renumber_contiguously(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    root = tmp_path / "src"
    root.mkdir()
    mss = {"1": "manuscripts/F/f-proof-000001.md",
           "2": "manuscripts/B/b-proof-000002.md",
           "3": "manuscripts/B/b-proof-000003.md",
           "4": "manuscripts/B/b-proof-000004.md"}
    row = _row(mss, 4)

    def fake_sign(root, statement_id="", proof_no=1, manuscript_path="", **kw):
        return {"checked": True,
                "state": "signed" if str(proof_no) in ("1", "3", "4") else "unsigned"}

    monkeypatch.setattr(vsigns, "sign_reading", fake_sign)
    got = F.filter_tables(_tables(row), _triage(), root=root)
    one = got["tables"]["statements"][0]
    # 2 未签 ⇒ 剔除；剩下 1,3,4 重编为 1,2,3；现行 4 → 3。
    assert list(one["manuscripts"]) == ["1", "2", "3"], one["manuscripts"]
    assert one["proof_no"] == 3, one["proof_no"]
    assert [p["proof_no"] for p in one["proofs"]] == ["1", "2", "3"], one["proofs"]
    assert [h["proof_no"] for h in one["proof_history"]] == ["1", "2", "3"], one["proof_history"]
    assert one["bits"]["evidence"]["reviewed_by"]["proof_no"] == 3
    rep = got["readings"]["proof_paths"][0]
    assert rep["dropped"][0]["proof_no"] == "2", rep
    assert rep["kept"] and all(x["state"] == "signed" for x in rep["kept"]), rep
