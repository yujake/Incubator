# -*- coding: utf-8 -*-
"""论文里写到的 `stmt:` / `exp:` 必须都能在对应表里指到文件（2026-11-25，MAPPING-COMPLETE）。

## 这一条守什么

业主逐字：「论文包里的 MAPPING 信息还是不全，需要从命题台账读到论文中写的 stmt 的证明稿
的具体文件名、experiment 的具体文件名。」

改前三个缺口（都在 `temp/mappingcomplete/SURVEY.md` 有实测）：

- A：论文引的 `exp:` 在表里没有任何行/格；
- B：论文侧引用根本没被映射链读过（只有「正文环境 ↔ 表行」，没有「引用 ↔ 行」）；
- C：自有证明的索引四格填了但门不核（删稿 / 清格，`mapping_reading` 仍 `pass`）。

## 判据（a–f，每条都有反真空）

| # | 判据 | 红端 |
|---|---|---|
| a | 论文引的每个 `stmt:` 都有一行，且证明稿在盘上、sha 与 V 签相符 | 删稿 / 清 `evidence_path`+`sha`+`v_signature` |
| b | 论文引的每个 `exp:` 都有可解析的文件（`file`=code_path、`experiment_logs` 逐份在盘上） | 删 exp 行 / 删日志 |
| c | 表里没有被论文写过的行 | 塞一条没被引的实验行 |
| d | a/b 的反真空（上面两条的红端就是 d 的读数） | 同上 |
| e | json 与 md 同源 | 改 json 不重生成 md |
| f | 打桩台账读口 ⇒ 三格空/报缺，不从别处猜 | `read_ledger_tables` 返回空 |

反真空还各打一次判据本身：把 `NT.evidence_index_problems` 打桩成恒空 ⇒ 删稿不再红；
把论文引用取成空 ⇒ "表行没被引"不再红（证明绿真的压在那两处）。
"""
from __future__ import annotations

import json
import pathlib
import sys

import pytest

PROJECT = pathlib.Path(__file__).resolve().parents[1]
SRC = PROJECT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from agentflow import numerictheorem as NT  # noqa: E402
from agentflow import papermapping as PM  # noqa: E402
from agentflow import schema as S  # noqa: E402
from agentflow import verifications as VR  # noqa: E402
from agentflow.store import Store  # noqa: E402

PROOF = "对 n 作归纳：基例显然，归纳步由前一步推出，故命题成立。"
STATEMENT_ID = "000001"
EXPERIMENT_ID = "000007"
UNCITED_EXPERIMENT = "000008"
CODE_REL = "code/exp/e1.py"
LOG_REL = "out/exp-logs/000007.log"
PROOF_REL = "manuscripts/B/b-proof-000000.md"

TEX = (
    "\\documentclass{article}\n"
    "\\begin{document}\n"
    "\\section{Main}\n"
    "\\begin{theorem}\\label{thm:main}\n"
    "一条定理。\n"
    "\\end{theorem}\n"
    "The reading \\texttt{exp:000007} supports the computation.\n"
    "\\end{document}\n"
)


def _dump(path: pathlib.Path, rows: list[dict]) -> None:
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["rows"] = [dict(row) for row in rows]
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _signed_bits() -> dict:
    sha = VR.text_sha(PROOF)
    return {"numeric": "na", "proof": True, "reviewed": True, "formal": "na",
            "audited": False, "origin": "own_result",
            "evidence": {"proof_process": PROOF, "proof_source": "own",
                         "reviewed_by": {"verifier": "agent-V", "verdict": "成立",
                                         "proof_no": 1, "proof_sha256": sha},
                         "reviewed_by_proof": {"1": True},
                         "reviewed_sha_by_proof": {"1": sha}}}


def _experiment(eid: str, *, code: str = CODE_REL,
                logs: list[str] | None = None) -> dict:
    return {"experiment_id": eid, "method": "numeric", "evidence_kind": "cross_check",
            "result": "supports", "negation_kind": None, "code_path": code,
            "code_hash": "0123456789abcdef", "params": {},
            "observations": {"strategy": "tanh-sinh panels; closed-form break points"},
            "artifact_paths": list(logs if logs is not None else [f"out/exp-logs/{eid}.log"]),
            "exit_code": 0}


def _make_workspace(root: pathlib.Path, *, experiments: list[dict] | None = None,
                    claims: list[dict] | None = None) -> pathlib.Path:
    root = pathlib.Path(root)
    Store(root).init()
    data = root / "data"
    _dump(data / S.TABLES["statements"]["file"], [
        {"stmt_id": STATEMENT_ID, "kind": "theorem", "origin": "own_result",
         "statement_text": "一条定理", "proof_text": PROOF,
         "bits": _signed_bits(), "manuscripts": {"1": PROOF_REL}}])
    _dump(data / S.TABLES["experiments"]["file"],
          experiments if experiments is not None else [_experiment(EXPERIMENT_ID)])
    _dump(data / S.TABLES["documents"]["file"], [
        {"doc_id": "000001", "kind": "paper", "title": "paper",
         "claims": claims if claims is not None else [
             {"claim_id": "c1", "citations": [f"stmt:{STATEMENT_ID}",
                                             f"exp:{EXPERIMENT_ID}"]}]}])
    _dump(data / S.TABLES["relations"]["file"], [])
    package = PM.package_dir(root)
    package.mkdir(parents=True, exist_ok=True)
    (package / "main.tex").write_text(TEX, encoding="utf-8")
    (root / PROOF_REL).parent.mkdir(parents=True, exist_ok=True)
    (root / PROOF_REL).write_text(
        "## 命题\n\n一条定理\n\n## 证明\n\n" + PROOF + "\n", encoding="utf-8")
    (root / CODE_REL).parent.mkdir(parents=True, exist_ok=True)
    (root / CODE_REL).write_text("print('ok')\n", encoding="utf-8")
    for experiment in (experiments if experiments is not None else [_experiment(EXPERIMENT_ID)]):
        for rel in experiment.get("artifact_paths") or ():
            path = root / str(rel)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("REPRO_RESULT: {}\n", encoding="utf-8")
    return root


def _theorem_row() -> PM.Row:
    return PM.Row(kind="theorem", label="thm:main", env_no=1,
                  ledger_id=f"stmt:{STATEMENT_ID}", proof_no=1, file="main.tex",
                  citation_loc_reason="Own result of the present paper; no literature quote.")


def _rows(root: pathlib.Path) -> list[dict]:
    return json.loads(PM.mapping_paths(root)[0].read_text(encoding="utf-8"))["rows"]


def _kinds(reading: dict) -> list[str]:
    return [str(item.get("kind")) for item in reading.get("problems") or ()]


def _details(reading: dict) -> str:
    return " ｜ ".join(str(item.get("detail")) for item in reading.get("problems") or ())


def _exp_row(rows: list[dict]) -> dict:
    for row in rows:
        if row["ledger_id"].startswith("exp:"):
            return row
    raise AssertionError(f"表里没有被引实验行：{[r['ledger_id'] for r in rows]}")


# ============================================================ 0 正控
def test_zero_the_cited_statement_and_experiment_are_both_backed(tmp_path: pathlib.Path) -> None:
    """正控：写侧从台账造出实验行，读侧 a/b/c 全绿。"""
    root = _make_workspace(tmp_path / "ws")
    PM.write_package(root, [_theorem_row()])
    rows = _rows(root)
    assert [row["kind"] for row in rows] == ["theorem", "experiment"], rows
    exp = _exp_row(rows)
    assert (exp["env_no"], exp["label"], exp["file"]) == (
        0, f"exp:{EXPERIMENT_ID}", CODE_REL)
    assert exp["experiment_logs"] == [LOG_REL]
    assert exp["experiment_result"] == "supports"
    assert exp["experiment_code_hash"] == "0123456789abcdef"
    reading = PM.mapping_reading(root)
    assert reading["problems"] == [], _details(reading)
    assert reading["paper_citations"]["counts"] == {"stmt": 1, "exp": 1}, reading["paper_citations"]


def test_zero_b_running_the_writer_twice_is_byte_identical(tmp_path: pathlib.Path) -> None:
    """幂等：同一批 rows 连跑两次 `write_package`，json / md 逐字节相同。"""
    root = _make_workspace(tmp_path / "ws")
    PM.write_package(root, [_theorem_row()])
    first = PM.mapping_paths(root)[0].read_bytes(), PM.mapping_paths(root)[1].read_bytes()
    PM.write_package(root, [_theorem_row()])
    second = PM.mapping_paths(root)[0].read_bytes(), PM.mapping_paths(root)[1].read_bytes()
    assert first == second


# ============================================================ a 被引 stmt 必有行 + 稿可核
def test_a_a_cited_statement_without_a_row_is_red(tmp_path: pathlib.Path) -> None:
    """a 红端：论文引了 stmt，表里没有那一行。"""
    root = _make_workspace(tmp_path / "ws")
    PM.write_package(root, [])
    reading = PM.mapping_reading(root)
    assert "mapping_orphan" in _kinds(reading), _details(reading)
    assert f"stmt:{STATEMENT_ID}" in _details(reading), _details(reading)


def test_a_deleting_the_proof_manuscript_turns_it_red(tmp_path: pathlib.Path) -> None:
    """a/d 红端：删掉盘上那份证明稿 ⇒ `mapping_proof_file_missing`（改前是 pass）。"""
    root = _make_workspace(tmp_path / "ws")
    PM.write_package(root, [_theorem_row()])
    assert PM.mapping_reading(root)["problems"] == []
    (root / PROOF_REL).unlink()
    reading = PM.mapping_reading(root)
    # 2026-11-26 BEARINGDEF：删掉承重命题自己的稿，问题类别是「承重命题没有可用稿」
    # （台账记了稿而盘上取不到）—— 它仍然拦门，只是类别比旧的自有证明那一档更宽。
    assert PM.LOAD_BEARING_EVIDENCE_MISSING in _kinds(reading), _details(reading)


def test_a_clearing_the_evidence_cells_turns_it_red(tmp_path: pathlib.Path) -> None:
    """a/d 红端：把 `evidence_path`/`evidence_sha256`/`v_signature` 清空 ⇒ 必红。"""
    root = _make_workspace(tmp_path / "ws")
    PM.write_package(root, [_theorem_row()])
    payload = json.loads(PM.mapping_paths(root)[0].read_text(encoding="utf-8"))
    for key in ("evidence_path", "evidence_sha256", "v_signature"):
        payload["rows"][0].pop(key, None)
    PM.mapping_paths(root)[0].write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    PM.sync_markdown(root)
    PM.write_appendix(root)
    reading = PM.mapping_reading(root)
    assert PM.PROOF_FILE_MISSING in _kinds(reading), _details(reading)


# ============================================================ b 被引 exp 必有文件
def test_b_removing_the_experiment_row_turns_it_red(tmp_path: pathlib.Path) -> None:
    """b 红端：表里把被引实验那一行拿掉 ⇒ 必红（论文引了、表里没有）。"""
    root = _make_workspace(tmp_path / "ws")
    PM.write_package(root, [_theorem_row()])
    payload = json.loads(PM.mapping_paths(root)[0].read_text(encoding="utf-8"))
    payload["rows"] = [row for row in payload["rows"] if not row["ledger_id"].startswith("exp:")]
    PM.mapping_paths(root)[0].write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    PM.sync_markdown(root)
    PM.write_appendix(root)
    reading = PM.mapping_reading(root)
    assert "mapping_orphan" in _kinds(reading), _details(reading)
    assert f"exp:{EXPERIMENT_ID}" in _details(reading), _details(reading)


def test_b_deleting_the_experiment_log_turns_it_red(tmp_path: pathlib.Path) -> None:
    """b/d 红端：删掉实验读数日志 ⇒ `mapping_experiment_file_missing`。"""
    root = _make_workspace(tmp_path / "ws")
    PM.write_package(root, [_theorem_row()])
    (root / LOG_REL).unlink()
    reading = PM.mapping_reading(root)
    assert PM.EXPERIMENT_FILE_MISSING in _kinds(reading), _details(reading)


def test_b_a_cited_experiment_missing_from_the_ledger_is_named(tmp_path: pathlib.Path) -> None:
    """b 的三态：论文引的 exp 在台账里根本没有 ⇒ 报"引用悬空"，不是"表漏一行"。"""
    root = _make_workspace(tmp_path / "ws")
    (root / "data" / S.TABLES["experiments"]["file"]).write_text(
        json.dumps({"schema_version": 1, "rows": []}), encoding="utf-8")
    PM.write_package(root, [_theorem_row()])
    reading = PM.mapping_reading(root)
    assert "mapping_unresolvable" in _kinds(reading), _details(reading)
    assert f"exp:{EXPERIMENT_ID}" in _details(reading), _details(reading)


# ============================================================ c 没有被引的行
def test_c_an_experiment_row_the_paper_never_cites_is_red(tmp_path: pathlib.Path) -> None:
    """c 红端：表里塞一条论文两处都没写的实验行 ⇒ 孤儿行。"""
    root = _make_workspace(
        tmp_path / "ws",
        experiments=[_experiment(EXPERIMENT_ID), _experiment(UNCITED_EXPERIMENT)])
    extra = PM.Row(kind="experiment", label=f"exp:{UNCITED_EXPERIMENT}",
                   env_no=PM.EXPERIMENT_ENV_NO,
                   ledger_id=f"exp:{UNCITED_EXPERIMENT}", proof_no=1, file="")
    PM.write_package(root, [_theorem_row(), extra])
    reading = PM.mapping_reading(root)
    assert "mapping_orphan" in _kinds(reading), _details(reading)
    assert f"exp:{UNCITED_EXPERIMENT}" in _details(reading), _details(reading)


# ============================================================ e 同源
def test_e_editing_the_json_without_regenerating_the_md_is_red(tmp_path: pathlib.Path) -> None:
    root = _make_workspace(tmp_path / "ws")
    PM.write_package(root, [_theorem_row()])
    text = PM.mapping_paths(root)[0].read_text(encoding="utf-8")
    PM.mapping_paths(root)[0].write_text(text.replace("thm:main", "thm:other"), encoding="utf-8")
    assert "md_drifted" in _kinds(PM.mapping_reading(root))


# ============================================================ f 台账读不到就不猜
def test_f_stubbing_the_ledger_reader_blanks_the_cells(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """f：台账读口返回空 ⇒ 三格必须空/报缺，而不是从别处猜一个路径。"""
    root = _make_workspace(tmp_path / "ws")
    monkeypatch.setattr(PM, "read_ledger_tables", lambda _root: {})
    PM.write_package(root, [_theorem_row()])
    rows = _rows(root)
    assert [row["kind"] for row in rows] == ["theorem"], rows       # 没有实验可造
    assert not rows[0].get("evidence_path"), rows[0]
    reading = PM.mapping_reading(root)
    assert reading["problems"], "台账读不到却报 pass ⇒ 三格在从别处猜值"
    assert "mapping_unresolvable" in _kinds(reading), _details(reading)


# ============================================================ 反真空：判据本身是承重的
def test_g_stubbing_the_proof_index_criterion_frees_the_deleted_manuscript(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空（a）：把 `NT.evidence_index_problems` 打桩成恒空 ⇒ 删稿不再红。"""
    root = _make_workspace(tmp_path / "ws")
    PM.write_package(root, [_theorem_row()])
    (root / PROOF_REL).unlink()
    monkeypatch.setattr(NT, "evidence_index_problems", lambda **_kw: [])
    assert PM.PROOF_FILE_MISSING not in _kinds(PM.mapping_reading(root))


def test_h_stubbing_the_paper_citations_frees_the_uncited_row(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空（c）：把"论文引了 000008"这条引用喂进去 ⇒ "没被引"那一条不再报。

    直接把 `paper_citations` 换成"多一条 000008"的版本（等价于论文真的在 claims 里写了
    它）—— 若那条红消失，说明"表行必被引"真的压在这一处，而不是压在某段恒绿的文字上。
    """
    root = _make_workspace(
        tmp_path / "ws",
        experiments=[_experiment(EXPERIMENT_ID), _experiment(UNCITED_EXPERIMENT)])
    extra = PM.Row(kind="experiment", label=f"exp:{UNCITED_EXPERIMENT}",
                   env_no=PM.EXPERIMENT_ENV_NO,
                   ledger_id=f"exp:{UNCITED_EXPERIMENT}", proof_no=1, file="")
    PM.write_package(root, [_theorem_row(), extra])
    before = _details(PM.mapping_reading(root))
    assert f"exp:{UNCITED_EXPERIMENT}" in before and "两处" in before, before
    fakes = list(PM.paper_citations(root)) + [
        {"raw": f"exp:{UNCITED_EXPERIMENT}", "prefix": "exp",
         "code": UNCITED_EXPERIMENT, "source": "stub"}]
    monkeypatch.setattr(PM, "paper_citations", lambda *_a, **_kw: fakes)
    after = _details(PM.mapping_reading(root))
    assert "两处" not in after, after


def test_i_the_two_new_kinds_are_registered() -> None:
    """两个新 kind 在词表里、且都落拦门那一档（`agent_h.mapping_judge` 从这张表派生）。"""
    assert PM.PROOF_FILE_MISSING == "mapping_proof_file_missing"
    assert PM.EXPERIMENT_FILE_MISSING == "mapping_experiment_file_missing"
    assert set(PM.EVIDENCE_KINDS) <= set(PM.ALL_PROBLEM_KINDS)
    from agentflow.agent_h import mapping_judge as MJ
    assert set(PM.EVIDENCE_KINDS) <= set(MJ.BLOCKING_KINDS)


if __name__ == "__main__":          # pragma: no cover - 手工跑这一份时用
    raise SystemExit(pytest.main([__file__, "-q"]))
