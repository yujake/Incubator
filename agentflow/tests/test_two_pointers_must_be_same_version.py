# -*- coding: utf-8 -*-
"""两个版本指针必须同版（2026-12-09 TWO-POINTERS）。

## 现场

`statements` 那一行有两个互不校验的指针：`proof_text` / `proof_sha256`（V 的签跟着它走）
与 `manuscripts[证明号]`（对应表、附录、「Proof manuscripts」表跟着它走）。真机
`my-research-1` 上这两条指针指的就不是同一版：

- `stmt:000069`：`proof_sha256=7f16e839…`（F 版，signed 3/3），而
  `manuscripts[1]=manuscripts/B/b-proof-000026.md` 的 `## 证明` 是 `ab82ef27…`
  （stale 0/3）—— 表与附录指的是没签的那一版；
- `stmt:000120`：canonical `ce81530b…` 已被判 `rejected`，B 稿 `1914cb57…` 只有
  `holding 1/3` —— 两版都没签，而旧 `reviewed_cell` 仍按 `bits` 印「已签」。

判据本体在 `papermapping.TWO_POINTER_SPLIT`（`mapping_two_pointer_split`）与
`papermapping.two_pointer_reading`；G 的读数是 `papermapping.evidence_status`
（经 `doc.mapping_cells` 的 `evidence_status` 一档交回，工具面接线提案见
`temp/two-pointers/FC27-PROPOSAL.md`）。

## 判据

| # | 判据 | 改前红在哪 |
|---|---|---|
| a | 两个 sha 相同 ⇒ 绿（`two_pointers.same`，不进 problems） | 没有这一格，同版也无从读 |
| b | 不同版 ⇒ 红 `mapping_two_pointer_split` 并点名哪一版没签 | 069 在真盘上 `mapping_reading` 判 pass / 0 problems |
| b2 | 两版都没签（120 的 rejected / holding）⇒ 两版都点名 | 同上；旧 `reviewed_cell` 还会印「已签」 |
| c | 没有稿 + 没声明 ⇒ 红；写了 `manuscript_absent_reason` ⇒ 绿（合法例外） | 两种形态都折成「没稿」，声明没有落点 |
| d | 反真空：把 `two_pointer_reading` 摘成恒 `same` ⇒ b 的断言必红 | b 会是空断言 |
| e | 稿在而 `## 证明` 读不出来 ⇒ `unreadable`，不折成"不同版" | "没查成"与"不同版"会共用一个红 |
| f | 更晚那一签判了有毛病 ⇒ `reviewed` 格不再印「已签」 | 120 的 `reviewed` 格仍写「已签」 |
| g | `evidence_status` 交回：正文 sha / 最近一签 / streak-need / superseded[] | G 没有这一格可读 |
| h | 老台账行没记 `proof_sha256` ⇒ 不拿 `stale` 否决旧「已签」（兼容边界） | 存量表整片翻掉 |

全部用例都在 `tmp_path` 下自建工作区，一个模型调用都不发。
"""
from __future__ import annotations

import json
import pathlib
import sys

PROJECT = pathlib.Path(__file__).resolve().parents[1]
SRC = PROJECT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import pytest  # noqa: E402

from agentflow import papermapping as PM  # noqa: E402
from agentflow import proofregistry as PR  # noqa: E402

SID = "000069"
REL = "manuscripts/B/b-proof-000026.md"
BODY_A = "设 n ≥ 4。对 n 作归纳：取一条边 e，删去它得到一个更小的图；\n把归纳假设用回去即得结论。"
BODY_B = "设 n ≥ 4。改用另一种构造：先取一个循环三角形，再逐点补边；\n计数给出每条边恰好落在一个三角形里。"
MANUSCRIPT = (
    "# B 的证明手稿\n"
    "\n"
    "## 命题\n"
    "\n"
    "这一份稿装的是一条定理的证明。\n"
    "\n"
    "## 证明\n"
    "\n"
    "{body}\n"
)


def _sha(text: str) -> str:
    return str(PR.proof_sha(text))


def _row(*, proof_text: str = BODY_A, proof_sha256: str = "",
         manuscript: str = REL, absent_reason: str = "") -> dict:
    """一条 statements 行；`bits` 仍是写侧那种"签过"的形状（旧判据读它）。"""
    sha = proof_sha256 or _sha(proof_text)
    row = {
        "stmt_id": SID, "kind": "theorem", "origin": "own_result",
        "statement_text": proof_text, "proof_text": proof_text, "proof_no": 1,
        "proof_sha256": sha,
        "manuscripts": {"1": manuscript} if manuscript else {},
        "manuscript_sha256": {"1": "0e57d9286af91fb6ac699a917133a0cbbbaf3e34edcdbbf4c5a4fc1b8cd0ed43"},
        "bits": {"numeric": "na", "proof": True, "reviewed": True,
                 "formal": "na", "audited": False, "origin": "own_result",
                 "evidence": {"reviewed_by_proof": {"1": True},
                              "reviewed_sha_by_proof": {"1": sha},
                              "reviewed_by": {"verifier": "V", "verdict": "成立",
                                              "proof_no": 1, "proof_sha256": sha}}},
    }
    if absent_reason:
        row[PM.MANUSCRIPT_ABSENT_REASON_FIELD] = {"1": absent_reason}
    return row


def _verify(sha: str, *verdicts: str) -> list[dict]:
    """一行一签的审校台账（老形态：没有 `review_call` ⇒ 按台账行序数连续）。

    每一行带 V 记的计划三格（2026-12-10 起第 3 位按 V 自己的计划记账）：这三格是本
    夹具里 V 的决定（证明稿、连判 3 转）——不写它们，`review_standing` 会把一行
    没有计划的签读成 `unreadable`（老行不猜），这些判据量的就不是"版本对不对"了。
    """
    out: list[dict] = []
    for i, verdict in enumerate(verdicts, 1):
        out.append({
            "statement_id": SID, "verification_id": f"v-{i:06d}", "proof_no": 1,
            "proof_sha256": sha, "verdict": verdict,
            "manuscript_kind": "proof", "review_mode": "prose_streak",
            "rounds_planned": 3,
            "secretary_judge": {"checked": True,
                                "axis": "clean" if verdict == "成立" else "fault"},
        })
    return out


def _ws(tmp_path: pathlib.Path, *, row: dict | None = None,
        manuscript_body: str | None = BODY_A, ledger_rows: list[dict] | None = None,
        write_ledger: bool = True) -> pathlib.Path:
    root = pathlib.Path(tmp_path / "ws")
    (root / "data").mkdir(parents=True, exist_ok=True)
    (root / "data" / "statements.json").write_text(
        json.dumps({"schema_version": 2, "rows": [row or _row()]},
                   ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8", newline="\n")
    if manuscript_body is not None:
        paper = root / REL
        paper.parent.mkdir(parents=True, exist_ok=True)
        paper.write_text(MANUSCRIPT.format(body=manuscript_body),
                         encoding="utf-8", newline="\n")
    if write_ledger:
        ledger = root / "verifications" / f"{SID}.jsonl"
        ledger.parent.mkdir(parents=True, exist_ok=True)
        rows = ledger_rows if ledger_rows is not None else _verify(
            _sha(BODY_A), "成立", "成立", "成立")
        ledger.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                          encoding="utf-8", newline="\n")
    return root


def _mapping_row() -> PM.Row:
    return PM.Row(kind="theorem", label="thm:construction", env_no=1,
                  ledger_id=f"stmt:{SID}", proof_no=1, file="main.tex")


def _problems(root: pathlib.Path) -> list[dict]:
    ledger = PM.read_ledger_tables(root)
    _reading, problems = PM._two_pointer_problems([_mapping_row()], ledger, root)
    return problems


def _assert_red(root: pathlib.Path) -> None:
    """b 那一条的核心断言（反真空也打这一份）。"""
    problems = [p for p in _problems(root)
                if str(p.get("kind") or "") == PM.TWO_POINTER_SPLIT]
    assert problems, "不同版却没有报 mapping_two_pointer_split"
    detail = str(problems[0].get("detail") or "")
    assert str(_mapping_row().label) in detail, detail
    assert "没签的是" in detail, detail


# ---------------------------------------------------------------- a 同版 ⇒ 绿
def test_a_same_version_is_green(tmp_path: pathlib.Path) -> None:
    root = _ws(tmp_path)
    row = _row()
    tp = PM.two_pointer_reading(row, 1, root, statement_id=SID)
    assert tp["checked"] is True, tp
    assert tp["state"] == "same", tp
    assert tp["canonical_sha"] == tp["manuscript_body_sha"], tp
    assert tp["canonical"]["state"] == "signed", tp
    assert tp["unsigned"] == [], tp
    assert _problems(root) == [], _problems(root)


# ---------------------------------------------------------------- b 不同版 ⇒ 红
def test_b_a_different_version_is_red_and_names_the_unsigned_one(
        tmp_path: pathlib.Path) -> None:
    """069 的形状：canonical 签了 3/3，稿那一版 stale 0/3。"""
    root = _ws(tmp_path, manuscript_body=BODY_B)
    tp = PM.two_pointer_reading(_row(), 1, root, statement_id=SID)
    assert tp["state"] == "split", tp
    assert [u["version"] for u in tp["unsigned"]] == ["manuscript"], tp
    assert tp["manuscript"]["state"] == "stale", tp
    assert tp["canonical"]["state"] == "signed", tp
    _assert_red(root)
    detail = _problems(root)[0]["detail"]
    assert tp["manuscript_body_sha"][:12] in detail, detail


def test_b2_both_versions_unsigned_are_both_named(tmp_path: pathlib.Path) -> None:
    """120 的形状：canonical rejected，稿那一版 holding 1/3。"""
    rows = _verify(_sha(BODY_A), "成立", "成立", "成立", "有毛病")
    rows += _verify(_sha(BODY_B), "成立")
    root = _ws(tmp_path, manuscript_body=BODY_B, ledger_rows=rows)
    tp = PM.two_pointer_reading(_row(), 1, root, statement_id=SID)
    assert tp["state"] == "split", tp
    assert tp["canonical"]["state"] == "rejected", tp
    assert tp["manuscript"]["state"] == "holding", tp
    assert {u["version"] for u in tp["unsigned"]} == {"canonical", "manuscript"}, tp
    assert "没签的是 canonical、manuscript" in tp["why"], tp["why"]
    _assert_red(root)


# ---------------------------------------------------------------- c 没稿：声明
def test_c_missing_manuscript_is_red_unless_declared(tmp_path: pathlib.Path) -> None:
    missing = _ws(tmp_path / "missing", row=_row(manuscript=""))
    tp = PM.two_pointer_reading(_row(manuscript=""), 1, missing, statement_id=SID)
    assert tp["state"] == "missing", tp
    assert [p["kind"] for p in _problems(missing)] == [PM.TWO_POINTER_SPLIT], (
        _problems(missing))

    declared = _ws(tmp_path / "declared",
                   row=_row(manuscript="", absent_reason="这一版只有 F 的内联正文，B 稿还没收录"))
    tp2 = PM.two_pointer_reading(
        _row(manuscript="", absent_reason="这一版只有 F 的内联正文，B 稿还没收录"),
        1, declared, statement_id=SID)
    assert tp2["state"] == "declared", tp2
    assert "B 稿还没收录" in tp2["why"], tp2["why"]
    assert _problems(declared) == [], _problems(declared)


# ---------------------------------------------------------------- d 反真空
def test_d_anti_vacuum_without_the_reading_the_red_case_goes_green(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """摘掉 `two_pointer_reading`（恒答 same）⇒ b 的断言必红。"""
    root = _ws(tmp_path, manuscript_body=BODY_B)

    def _always_same(*_a, **_kw):
        return {"checked": True, "state": "same", "canonical_sha": "x",
                "manuscript_body_sha": "x", "unsigned": [], "why": "反真空：读数被摘掉"}

    monkeypatch.setattr(PM, "two_pointer_reading", _always_same)
    with pytest.raises(AssertionError):
        _assert_red(root)
    assert _problems(root) == [], _problems(root)


def test_d2_anti_vacuum_without_the_fold_the_red_disappears(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """把折红那一步（`_two_pointer_problems`）摘成空 ⇒ b 的断言必红。"""
    root = _ws(tmp_path, manuscript_body=BODY_B)

    def _no_fold(*_a, **_kw):
        return {"checked": True, "rows": 1, "same": 1, "split": [],
                "declared": [], "missing": [], "unreadable": [], "items": [],
                "why": "反真空：折红那一步被摘掉了"}, []

    monkeypatch.setattr(PM, "_two_pointer_problems", _no_fold)
    with pytest.raises(AssertionError):
        _assert_red(root)


# ---------------------------------------------------------------- e 没查成
def test_e_an_unreadable_manuscript_is_not_folded_into_a_red(
        tmp_path: pathlib.Path) -> None:
    """稿在、而 `## 证明` 读不出来（这里整份文件缺）⇒ unreadable，不折成"不同版"。"""
    root = _ws(tmp_path, manuscript_body=None)  # 不写那份稿
    tp = PM.two_pointer_reading(_row(), 1, root, statement_id=SID)
    assert tp["checked"] is False, tp
    assert tp["state"] == "unreadable", tp
    assert "没查成" in tp["why"], tp["why"]
    assert _problems(root) == [], _problems(root)


# ---------------------------------------------------------------- f reviewed 格
def _filled(tmp_path: pathlib.Path, *, ledger_rows: list[dict] | None = None) -> str:
    root = _ws(tmp_path, ledger_rows=ledger_rows)
    filled = PM.fill_ledger_cells(root, [_mapping_row()])
    return str(filled[0].reviewed)


def test_f_a_later_rejection_is_not_printed_as_the_current_sign(
        tmp_path: pathlib.Path) -> None:
    """120 的形状：bits 说签过，而同一份正文上更晚那一签判了有毛病。"""
    rows = _verify(_sha(BODY_A), "成立", "成立", "成立", "有毛病")
    assert _filled(tmp_path, ledger_rows=rows) == PM.REVIEWED_NOT_PASSED, _filled(
        tmp_path, ledger_rows=rows)
    # 正控：同一批台账去掉那一行否决 ⇒ 仍是「已签」。
    clean = _verify(_sha(BODY_A), "成立", "成立", "成立")
    assert _filled(tmp_path / "clean", ledger_rows=clean).startswith(PM.REVIEWED_SIGNED)


def test_f2_anti_vacuum_without_the_standing_the_cell_goes_back_to_signed(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    rows = _verify(_sha(BODY_A), "成立", "成立", "成立", "有毛病")
    monkeypatch.setattr(PM, "_review_standings", lambda *_a, **_kw: {})
    with pytest.raises(AssertionError):
        assert _filled(tmp_path, ledger_rows=rows) == PM.REVIEWED_NOT_PASSED


# ---------------------------------------------------------------- g 读数三样
def test_g_evidence_status_carries_the_three_facts(tmp_path: pathlib.Path) -> None:
    """`evidence_status` 交回：正文 sha / 最新一签 / streak-need / superseded[]。"""
    rows = (_verify(_sha(BODY_B), "成立", "成立")
            + _verify(_sha(BODY_A), "成立", "成立", "成立"))
    root = _ws(tmp_path, ledger_rows=rows)
    got = PM.evidence_status(root, workspace_root=root, statement_id=SID, proof_no=1)
    assert got["checked"] is True, got
    assert got["state"] == "same", got
    assert got["same_version"] is True, got
    assert got["canonical"]["sha"] == _sha(BODY_A), got["canonical"]
    assert got["canonical"]["streak"] == 3, got["canonical"]
    assert got["canonical"]["need"] == 3, got["canonical"]
    assert len(got["canonical"]["superseded"]) == 4, got["canonical"]
    assert got["review"]["state"] == "signed", got["review"]
    assert got["unsigned"] == [], got


# ---------------------------------------------------------------- h 兼容边界
def test_h_old_rows_without_a_sha_do_not_override_the_signed_bit(
        tmp_path: pathlib.Path) -> None:
    """老台账行没记 `proof_sha256` ⇒ `review_standing` 是 stale，不许拿它否决旧「已签」。"""
    rows = [{"statement_id": SID, "verification_id": f"v-{i:06d}", "proof_no": 1,
             "verdict": "成立", "secretary_judge": {"checked": True, "axis": "clean"}}
            for i in (1, 2, 3)]
    assert _filled(tmp_path, ledger_rows=rows).startswith(PM.REVIEWED_SIGNED)


if __name__ == "__main__":          # pragma: no cover - 手工跑这一份时用
    raise SystemExit(pytest.main([__file__, "-q"]))
