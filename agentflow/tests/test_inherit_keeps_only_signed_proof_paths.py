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


def test_c_proof_keyed_evidence_maps_follow_the_same_remap(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """证据位里按证明号做键的三张表必须跟 manuscripts 一起重排。

    旧实现只改带 ``proof_no`` 键的标量格，``reviewed_by_proof`` /
    ``reviewed_sha_by_proof`` / ``optimized_by_proof`` 的键仍是旧号：现行号查不到
    V 签（mapping 写「未读到」），而被剔除的旧键还会和新号相撞（旧 2 冒充新 2）。
    """
    root = tmp_path / "src"
    root.mkdir()
    mss = {"1": "manuscripts/F/f-proof-000001.md",
           "2": "manuscripts/B/b-proof-000002.md",
           "3": "manuscripts/B/b-proof-000003.md",
           "4": "manuscripts/B/b-proof-000004.md"}
    row = _row(mss, 4)
    ev = row["bits"]["evidence"]
    ev["reviewed_by_proof"] = {"1": True, "2": True, "3": False, "4": True}
    ev["reviewed_sha_by_proof"] = {"1": "a" * 64, "2": "b" * 64,
                                   "3": "c" * 64, "4": "d" * 64}
    ev["optimized_by_proof"] = {"1": True, "2": False, "3": False, "4": True}

    def fake_sign(root, statement_id="", proof_no=1, manuscript_path="", **kw):
        return {"checked": True,
                "state": "signed" if str(proof_no) in ("1", "4") else "unsigned"}

    monkeypatch.setattr(vsigns, "sign_reading", fake_sign)
    got = F.filter_tables(_tables(row), _triage(), root=root)
    one = got["tables"]["statements"][0]
    assert list(one["manuscripts"]) == ["1", "2"], one["manuscripts"]
    assert one["proof_no"] == 2
    ev2 = one["bits"]["evidence"]
    # 旧 1→新 1，旧 4→新 2；被剔除的旧 2/3 不得留下（否则旧 2 会冒充新 2）。
    assert ev2["reviewed_by_proof"] == {"1": True, "2": True}, ev2["reviewed_by_proof"]
    assert ev2["reviewed_sha_by_proof"] == {"1": "a" * 64, "2": "d" * 64}, \
        ev2["reviewed_sha_by_proof"]
    assert ev2["optimized_by_proof"] == {"1": True, "2": True}, ev2["optimized_by_proof"]


def test_d_credential_rows_follow_the_new_proof_no(tmp_path: pathlib.Path) -> None:
    """复核台账（verifications）里那一行也要改成目标行上的新 proof_no。

    继承重排 proof_no 后，``verifications/<sid>.jsonl`` 旧实现只改路径不改号：
    被剔除稿的旧号还会冒充新号。这里直接钉
    ``_rewrite_verification``：现行稿的旧 p7 → 新 p3；未继承稿清号（不占号）。

    注意：``out/vsigns`` 不在此列——V 签不要求 ``proof_no``，签的身份是
    ``artifact_sha`` + ``statement_id`` + 稿路径，绝不为签文件补/改号。
    """
    import json

    from agentflow.inherit_land import _rewrite_verification

    src = tmp_path / "src" / "verifications"
    src.mkdir(parents=True)
    path = src / "000020.jsonl"
    path.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in [
            {"verification_id": "v-1", "statement_id": "000020", "proof_no": 7,
             "manuscript": "manuscripts/B/b-proof-000062.md",
             "proof_sha256": "a" * 64, "verdict": "成立"},
            {"verification_id": "v-2", "statement_id": "000020", "proof_no": 3,
             "manuscript": "manuscripts/B/b-proof-000062.md",
             "proof_sha256": "b" * 64, "verdict": "有毛病"},
        ]) + "\n", encoding="utf-8")
    proof_rows = {"000020": {
        "stmt_id": "000020", "proof_no": "3",
        "manuscripts": {"3": "manuscripts/B/b-proof-000062.md"},
    }}
    rows = _rewrite_verification(
        path, {}, {"stmt": {}}, {"manuscripts/B/b-proof-000062.md":
                                 "manuscripts/B/b-proof-000062.md"},
        [], proof_rows=proof_rows, statement_hint="000020")
    assert [str(r["proof_no"]) for r in rows] == ["3", "3"], rows


def test_e_credential_proof_no_prefers_the_same_slot_and_never_guesses() -> None:
    """``credential_proof_no`` 只服务复核台账：不按稿路径替签文件反查号。"""
    from agentflow.inherit_proofpaths import credential_proof_no

    rows = {"000020": {
        "stmt_id": "000020", "proof_no": "3",
        "manuscripts": {"1": "manuscripts/B/b1.md",
                        "3": "manuscripts/B/b3.md",
                        "6": "manuscripts/B/b3.md"},
    }}
    # 同一正文挂多个槽：旧号仍是该路径的槽时保留旧号，避免把历史行乱并。
    assert credential_proof_no(rows, statement_id="000020",
                               manuscript="manuscripts/B/b3.md",
                               old_proof_no="6") == "6"
    # 被剔除的旧号（7）不在目标槽里 ⇒ 用现行号 3（不能落回 7）。
    assert credential_proof_no(rows, statement_id="000020",
                               manuscript="manuscripts/B/b3.md",
                               old_proof_no="7") == "3"
    assert credential_proof_no(rows, statement_id="000020",
                               manuscript="manuscripts/B/b1.md",
                               old_proof_no="5") == "1"
    # 签文件（vsign）没有 statement_id 也不要求 proof_no：不按稿路径替它反查号。
    assert credential_proof_no(rows, manuscript="manuscripts/B/b3.md",
                               old_proof_no="7") == ""
    # 找不到就不猜。
    assert credential_proof_no(rows, statement_id="000020",
                               manuscript="manuscripts/B/nope.md") == ""
