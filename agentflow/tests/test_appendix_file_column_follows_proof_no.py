# -*- coding: utf-8 -*-
"""附录 File 列取现行证明稿：按 `proof_no`，不是按最大证明号。

真机现场（只读副本）的形态：一条命题的 `manuscripts` 有 1..5 共五份记录，现行稿记在
`proof_no=1`（或后来对齐到 4，仍指同一份 060），5 号是另一份正文不同的稿；附录
File 列此前取 max(证明号) 渲成 061，而 `MAPPING.json` 的 `evidence_path` 按该行
`proof_no` 取到 060 —— 同一个 Manuscript 在两个产物里指了两份稿。

判据：
a 正控：`proof_no` 票选的那个号（正文 sha 与 `proof_sha256` 相同）胜出，附录与
  `fill_evidence_cells` 的 `evidence_path` 同源；
b 负控：行上没有 `proof_no`（老盘）⇒ 退回证明号最大的那一份（原行为）；
c 反真空：把现行稿选择打桩回"取最大证明号" ⇒ a 的期望翻掉（a 会红）；
d 兄弟口径：继承筛选 / 继承重编号的"现行稿"走同一根 `proof_no` 指针；
e 对不上时：`proof_no` 指到的那份稿正文 sha ≠ `proof_sha256` ⇒ 读数记 `split`，
  仍按那根指针取，不改拿最大号或"看起来像"的另一份顶替；
f 定义行没有证明稿：台账里留着旧 manuscripts 也不印进 File，与 MAPPING.json 的
  file / evidence_path 同为空。
"""

from __future__ import annotations

import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from agentflow import statementrowcells as SRC  # noqa: E402
from agentflow import inherit_filter as IF  # noqa: E402
from agentflow import inherit_renumber as IR  # noqa: E402
from agentflow import numericproof as NP  # noqa: E402
from agentflow import papermapping as PM  # noqa: E402
from agentflow import proofregistry as PR  # noqa: E402

#: 与真机同一形态的映射：1 号与 4 号指同一份 060，5 号是另一份 061。
PATHS = {
    "1": "manuscripts/B/b-proof-000060.md",
    "2": "manuscripts/B/b-proof-000055.md",
    "3": "manuscripts/B/b-proof-000059.md",
    "4": "manuscripts/B/b-proof-000060.md",
    "5": "manuscripts/B/b-proof-000061.md",
}


def _write(path: pathlib.Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def _manuscript(root: pathlib.Path, rel: str, body: str) -> str:
    text = ("# F 的证明手稿：判据夹具\n\n- 稿族：b-proof\n\n"
            f"## 证明\n{body}\n")
    _write(root / rel, text)
    return str(PR.proof_sha(text) or "")


def _workspace(tmp_path: pathlib.Path, *, proof_no: object = "present"
               ) -> tuple[pathlib.Path, dict, dict[str, str]]:
    """摆一个真机同形态的工作区：manuscripts 1..5，1 号与 4 号同稿（060），5 号（061）不同。"""
    root = tmp_path
    bodies = {
        "manuscripts/B/b-proof-000060.md": "现行证明稿的正文：这条命题成立，理由如下。",
        "manuscripts/B/b-proof-000055.md": "2 号稿的正文：旧的一版。",
        "manuscripts/B/b-proof-000059.md": "3 号稿的正文：另一旧版。",
        "manuscripts/B/b-proof-000061.md": "5 号稿的正文：这一版与现行稿不同。",
    }
    shas = {rel: _manuscript(root, rel, body) for rel, body in bodies.items()}
    current_sha = shas[PATHS["1"]]
    assert current_sha != shas[PATHS["5"]]
    row = {
        "stmt_id": "000368",
        "kind": "theorem",
        "label": "thm:main",
        "proof_sha256": current_sha,
        "manuscripts": dict(PATHS),
    }
    if proof_no == "present":
        row["proof_no"] = 1
    elif proof_no != "absent":
        row["proof_no"] = proof_no
    _write(root / "data" / "statements.json",
           json.dumps({"rows": [row]}, ensure_ascii=False))
    return root, row, shas


def _row(proof_no: int = 1) -> PM.Row:
    return PM.Row(kind="theorem", label="thm:main", env_no=1,
                  ledger_id="stmt:000368", proof_no=proof_no, file="main.tex")


def _positive_file(root: pathlib.Path) -> str:
    return PM._ledger_proof_files(root).get("000368", "")


def test_a_proof_no_wins_and_appendix_agrees_with_mapping_evidence_path(tmp_path):
    root, stmt, _shas = _workspace(tmp_path)
    assert _positive_file(root) == PATHS["1"]

    one = PM._ledger_proof_file_readings(root)["000368"]
    assert one["proof_no"] == "1", one
    assert one["proof_no_source"] == "proof_no", one
    assert one["sha_ok"] is True, one
    assert one["state"] == "same", one
    assert one["manuscript_body_sha"] == stmt["proof_sha256"], one

    row = _row()
    cells = PM.evidence_cells_for_row(row, {"statements": [stmt]}, root)
    assert cells[NP.INDEX_PATH_FIELD] == PATHS["1"], cells
    assert PM._appendix_file_cell(row, PM._ledger_proof_files(root)) == PATHS["1"]

    tex = PM.render_appendix([row], project_root=root, language="en")
    assert "b-proof-000060" in tex, tex
    assert "b-proof-000061" not in tex, tex


def test_b_missing_proof_no_falls_back_to_the_max_proof_no(tmp_path):
    root, _stmt, _shas = _workspace(tmp_path, proof_no="absent")
    assert _positive_file(root) == PATHS["5"]
    one = PM._ledger_proof_file_readings(root)["000368"]
    assert one["proof_no_source"] == "max_no", one
    assert one["proof_no"] == "5", one
    assert one["path"] == PATHS["5"], one


def test_c_reverting_to_max_proof_no_flips_the_positive_reading(tmp_path, monkeypatch):
    root, _stmt, _shas = _workspace(tmp_path)
    before = _positive_file(root)
    assert before == PATHS["1"]

    def _old_max_pick(row):
        paths = row.get("manuscripts") or {}
        key = max(paths, key=lambda k: int(str(k)))
        return {"checked": True, "proof_no": str(key), "path": str(paths[key]),
                "source": "max_no", "why": "反真空：打桩回旧的最大证明号口径"}

    monkeypatch.setattr(SRC, "current_manuscript", _old_max_pick)
    after = _positive_file(root)
    assert after == PATHS["5"], after
    assert after != before


def test_d_inherit_helpers_use_the_same_proof_no_pointer():
    row = {"proof_no": 1,
           "manuscripts": {"1": "manuscripts/F/f-proof-000060.md",
                           "5": "manuscripts/F/f-proof-000061.md"}}
    assert IF.latest_manuscript(row) == ("1", "manuscripts/F/f-proof-000060.md")
    assert IR._old_primary_id(row) == "000060"
    assert IR._derive_manuscript_id(row) == ("000060", "f-proof")


def test_e_mismatched_body_sha_is_reported_as_split_without_substituting(tmp_path):
    root, stmt, shas = _workspace(tmp_path)
    stmt["proof_sha256"] = shas[PATHS["5"]]      # 故意让它与 1 号稿不同版
    _write(root / "data" / "statements.json",
           json.dumps({"rows": [stmt]}, ensure_ascii=False))
    one = PM._ledger_proof_file_readings(root)["000368"]
    assert one["state"] == "split", one
    assert one["sha_ok"] is False, one
    assert one["path"] == PATHS["1"], one
    assert _positive_file(root) == PATHS["1"]


def test_f_definition_row_does_not_print_a_proof_manuscript(tmp_path):
    """定义行不印证明稿（历史上的也不印）；2026-12-23 起空 File 回落 `main.tex`（定义在正文）。"""
    root = tmp_path
    rels = ["manuscripts/B/b-proof-000052.md", "manuscripts/B/b-proof-000072.md"]
    for i, rel in enumerate(rels):
        _manuscript(root, rel, f"定义行历史上的第 {i + 1} 份稿：这条定义没有证明稿。")
    stmt = {"stmt_id": "000006", "kind": "concept", "label": "cyclic triangle",
            "proof_no": None, "manuscripts": {"1": rels[0], "2": rels[1]}}
    _write(root / "data" / "statements.json",
           json.dumps({"rows": [stmt]}, ensure_ascii=False))
    row = PM.Row(kind="definition", label="def:cyt", env_no=1,
                 ledger_id="stmt:000006", proof_no=1, file="")
    proof_files = PM._ledger_proof_files(root)
    assert proof_files == {"000006": rels[1]}      # 没有 proof_no 仍退回最大号（读数还在）
    assert PM._appendix_file_cell(row, proof_files) == "main.tex"
    assert PM._appendix_file_cell(row, proof_files) != rels[1]
    assert PM.evidence_cells_for_row(row, {"statements": [stmt]}, root) == {}


if __name__ == "__main__":
    raise SystemExit(__import__("pytest").main([__file__, "-q"]))
