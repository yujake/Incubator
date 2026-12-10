# -*- coding: utf-8 -*-
"""V 按稿件类型决定「怎么审、审几趟」—— 第 3 位与签发都按这一格记账（2026-12-10）。

业主逐字：「是 V 侧根据待审的稿件类型判断该怎么审、审几趟」。

改前的病：外面先定了一个常数 3，V 却按稿件类型只跑 1 趟（E 的穷举报告是机械七项
核对，`v_vocab.EXHAUSTION_SIGN_STREAK_NEED = 1`）；签发那一侧按 1 发了签，读侧
（`review_standing`）拿 3 数同一批行 ⇒ 一份真签被读成 `holding 1/3`
（真机 `projects/my-research-2` 的 000067）。

判据成对（四正一反）：

1. 证明稿计划 3 转、跑满 3 转 ⇒ `signed`；
2. E 类报告计划 1 转、跑满 1 转 ⇒ `signed`（这是要修的那一格）；
3. 计划 3 转、实跑 1 转 ⇒ `holding`，`why` 点名「计划 3 趟、实跑 1 趟」；
4. 老行（没有计划格、签文件也不在）⇒ `unreadable`（没查成），`need` 不拿 3 猜；
5. 反真空：把"按 V 计划记账"换回"按外层常数 3 记账" ⇒ 第 2 条红。
"""

from __future__ import annotations

import json
import pathlib

import pytest

from agentflow import proofregistry as PR
from agentflow import reviewplan as RP
from agentflow import sign_counting as SC
from agentflow import v_standing as VST
from agentflow import verifications as VR

SID = "000001"
PROOF = ("设 G 是 3-正则群，M 为 B 的完美匹配。\n"
         "于是每条边恰得一个方向，全部顶点都被长度 3 的有向圈覆盖。\n")
EXHAUST = ("穷举读数：n = 15 的图已按 claim 构造逐边核过；\n"
           "搜索空间 2^{|M|} 与程序里的枚举数一致，结论穷尽。\n")


def _sha(text: str) -> str:
    return str(PR.proof_sha(text))


def _row(sha: str, *, pass_no: int = 1, plan: dict | None = None,
         verdict: str = "成立", call: str = "call-1") -> dict:
    """一行台账：默认是一个"已经记了 V 计划"的新形态行。"""
    row = {
        "statement_id": SID, "stmt_id": SID,
        "verification_id": f"v-{pass_no:06d}", "proof_no": 1,
        "proof_sha256": sha, "verdict": verdict,
        "secretary_judge": {"checked": True,
                            "axis": "clean" if verdict == "成立" else "fault"},
        "unresolved_errors": 0, "findings": [], "citation_checks": [],
        "review_call": call, "review_pass": pass_no,
        "at": f"2026-12-10T10:0{pass_no}:00+08:00",
    }
    if plan is not None:
        row.update(RP.row_fields(plan))
    return row


def _ws(root: pathlib.Path, rows: list[dict] | None = None,
        *, pending_rows: list[dict] | None = None,
        pending_key: str = "") -> pathlib.Path:
    """一个只有台账的工作区（`review_standing` 只读台账 + 签文件）。"""
    (root / "data").mkdir(parents=True, exist_ok=True)
    (root / "data" / "statements.json").write_text(
        json.dumps({"schema_version": 2, "rows": []}, ensure_ascii=False) + "\n",
        encoding="utf-8", newline="\n")
    if rows is not None:
        path = root / "verifications" / f"{SID}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                        encoding="utf-8", newline="\n")
    if pending_rows is not None:
        pdir = root / "verifications" / "pending"
        pdir.mkdir(parents=True, exist_ok=True)
        (pdir / f"{pending_key}.jsonl").write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in pending_rows),
            encoding="utf-8", newline="\n")
    return root


# ====================================================================== ① 证明稿 3 转
def test_a_proof_manuscript_planned_three_rounds_is_signed(tmp_path: pathlib.Path) -> None:
    """① 证明稿：V 计划 3 转、台账 3 转 clean ⇒ `signed 3/3`（正控）。"""
    text = PROOF
    sha = _sha(text)
    plan = RP.plan(RP.KIND_PROOF)
    assert plan["rounds_planned"] == 3
    rows = [_row(sha, pass_no=n, plan=plan) for n in (1, 2, 3)]
    root = _ws(tmp_path, rows)
    got = VR.review_standing(root, statement_id=SID, proof_text=text, proof_no=1)
    assert got["state"] == "signed", got
    assert (got["streak"], got["need"]) == (3, 3), got
    assert got["need_source"] == "row", got
    assert got["manuscript_kind"] == "proof", got
    assert got["review_mode"] == "prose_streak", got


# ================================================================== ② E 报告 1 转
def test_b_exhaustion_report_planned_one_round_is_signed(tmp_path: pathlib.Path) -> None:
    """② E 的穷举报告：V 计划 1 转、实跑 1 转 ⇒ `signed 1/1`。

    这一条是改前红的那一格：同一批行拿外层常数 3 数就是 `holding 1/3`。
    签住在 `verifications/pending/`（"先签后收录"的主路）。
    """
    text = EXHAUST
    sha = _sha(text)
    plan = RP.plan(RP.KIND_EXHAUSTION)
    assert plan["rounds_planned"] == 1
    row = _row(sha, pass_no=1, plan=plan)
    row.update({"statement_id": "", "stmt_id": "",
                "manuscript": "manuscripts/E/e-proof-000034.md",
                "object_path": "out/experiments/000062/exhaustion.md"})
    root = _ws(tmp_path, pending_rows=[row], pending_key=sha)
    got = VR.review_standing(root, statement_id=SID, proof_text=text, proof_no=1)
    assert got["state"] == "signed", got
    assert (got["streak"], got["need"]) == (1, 1), got
    assert got["need_source"] == "row", got
    assert got["manuscript_kind"] == "exhaustion", got
    assert got["review_mode"] == "mechanical_single", got


# ================================================================= ③ 计划 3 实 1
def test_c_planned_three_but_ran_one_is_holding_and_names_the_gap(
        tmp_path: pathlib.Path) -> None:
    """③ 计划 3 转、实跑 1 转 ⇒ `holding`，`why` 点名差额（反真空的另一半）。"""
    text = PROOF
    sha = _sha(text)
    plan = RP.plan(RP.KIND_PROOF)
    root = _ws(tmp_path, [_row(sha, pass_no=1, plan=plan)])
    got = VR.review_standing(root, statement_id=SID, proof_text=text, proof_no=1)
    assert got["state"] == "holding", got
    assert (got["streak"], got["need"]) == (1, 3), got
    assert "计划 3 趟" in got["why"] and "实跑 1 趟" in got["why"], got["why"]


# ===================================================================== ④ 老行
def test_d_a_legacy_row_without_a_plan_is_unknown_not_a_guess(
        tmp_path: pathlib.Path) -> None:
    """④ 老行：没有计划格、签文件也不在 ⇒ 没查成，`need` 不拿外层常数猜。"""
    text = PROOF
    sha = _sha(text)
    root = _ws(tmp_path, [_row(sha, pass_no=1, plan=None)])
    got = VR.review_standing(root, statement_id=SID, proof_text=text, proof_no=1)
    assert got["state"] == "unreadable", got
    assert got["checked"] is False, got
    assert got["need"] is None, got
    assert got["need_source"] == "unknown", got
    assert "没有记 V 计划的趟数" in got["why"], got["why"]


# ============================================================ 反真空 ⑤
def test_e_reverting_to_the_outer_constant_turns_the_e_sign_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """⑤ 反真空：把"按 V 计划记账"换回"按外层常数 3 记账" ⇒ ② 必须红。

    打桩点是读侧唯一取计划的地方（`v_standing.reviewplan.plan_of_row`）：让它对
    每一行都报"证明稿、3 趟"，读侧就退回改前那个"一律按 3 数"的口径 —— 于是
    E 的那一份 1/1 真签被读成 `holding 1/3`（②那一格红）。
    """
    text = EXHAUST
    sha = _sha(text)
    plan = RP.plan(RP.KIND_EXHAUSTION)
    row = _row(sha, pass_no=1, plan=plan)
    row.update({"statement_id": "", "stmt_id": "",
                "manuscript": "manuscripts/E/e-proof-000034.md",
                "object_path": "out/experiments/000062/exhaustion.md"})
    root = _ws(tmp_path, pending_rows=[row], pending_key=sha)

    real = VST.reviewplan.plan_of_row

    def _always_three(one):
        got = real(one)
        got.update(RP.plan(RP.KIND_PROOF))
        got["source"] = "row"
        return got

    monkeypatch.setattr(VST.reviewplan, "plan_of_row", _always_three)
    got = VR.review_standing(root, statement_id=SID, proof_text=text, proof_no=1)
    assert got["state"] == "holding", got
    assert (got["streak"], got["need"]) == (1, 3), got
    # 把桩摘掉（同一份盘）⇒ 回到 signed：两条读数只因"按谁的数记账"而不同。
    monkeypatch.setattr(VST.reviewplan, "plan_of_row", real)
    again = VR.review_standing(root, statement_id=SID, proof_text=text, proof_no=1)
    assert again["state"] == "signed", again


# ================================================= 签发那一侧同一把尺
def test_f_issuance_counts_against_the_plan_on_the_row(tmp_path: pathlib.Path) -> None:
    """签发读的也是那一行上的计划：E 的 1 转就够（不再要求 3 转）。

    `sign_counting.count_ledger_file` 是 `vsigns.issue` 的唯一门槛来源；这里直接
    问它"够不够发签"，两档成对：计划 1 ⇒ 够；把同一行按计划 3 写 ⇒ 不够。
    """
    text = EXHAUST
    sha = _sha(text)
    one = _row(sha, pass_no=1, plan=RP.plan(RP.KIND_EXHAUSTION))
    path = tmp_path / "verifications" / f"{SID}.jsonl"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(one, ensure_ascii=False) + "\n",
                    encoding="utf-8", newline="\n")
    got = SC.count_ledger_file(path, anchor_vid=one["verification_id"],
                               proof_sha256=sha, need=3)
    assert got["checked"] is True, got
    assert got["need"] == 1, got
    assert got["ok"] is True, got
    assert got["rounds_planned"] == 1, got

    three = _row(sha, pass_no=1, plan=RP.plan(RP.KIND_PROOF))
    path.write_text(json.dumps(three, ensure_ascii=False) + "\n",
                    encoding="utf-8", newline="\n")
    got = SC.count_ledger_file(path, anchor_vid=three["verification_id"],
                               proof_sha256=sha, need=1)
    assert got["need"] == 3, got
    assert got["ok"] is False, got
