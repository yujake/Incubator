# -*- coding: utf-8 -*-
"""判据：收工门把「待修」当待修 —— 那一格是 `blocked_pending_fix`，不是停摆 / 未知。

## 现场（真机 `projects/my-research-4`，2026-12-13）

06:13:15 判出 `b-proof-000043` 第 9 步有毛病之后，06:24 / 07:32 / 07:33 三次收工门
读到的都只是两条 `sign_then_fault` blocker（同一句话换一句"此前已撤签"），没有一格回答
「谁在修、修到哪一步、下一步是什么」。读的人只能反复重跑门，07:33:07 停机。

## 这一组钉什么

| # | 正控 | 反真空 |
|---|---|---|
| a | 有没修完的修复义务 ⇒ `status["acceptance"] == "blocked_pending_fix"`，blocker 点名义务号与下一步，`readings.pending_fix` 逐条给出；`machine_pass=false`、退出码 1 | 把 `_apply_pending_fix` 摘成空转 ⇒ 同一份门又回到全绿（那一格不是别的格给的状态） |
| b | 修完（改稿重签拿到干净「成立」）⇒ 这一格自动回 `pass`、blocker 消失 | 不落那条成立行 ⇒ 仍是 `blocked_pending_fix` |
| c | 盘上有站得住的 fault 却没有义务（回路漏了一环）⇒ 也是 `blocked_pending_fix`，且读数点名 `unopened` | —— |

`blocked_pending_fix` 是第五个格状态值（`closing.CELL_STATUSES`）：它按"确定的、不能交"
处理（进 `fail` 那一组的判定与退出码），不是 `unknown`（那会让人去重跑门）。
"""
from __future__ import annotations

import pathlib

import pytest

from agentflow import closing as CL
from agentflow import obligations as OBL
from agentflow import proofregistry as PR
from agentflow.tools.conductor_tools import conductor_for

from test_closing_gate import _gate, _good
from test_sign_fault_across_calls import _fault_row, _write_pending

SID = "000169"
REL = "manuscripts/B/b-proof-000043.md"
PROOF = "1. 取 ε>0。\n9. 由本命题第 (i) 款得邻域交不等式。"
SHA = PR.proof_sha(PROOF)
PROOF2 = "1. 取 ε>0。\n9. 由第 (i) 款与邻域定义逐项展开。"
NEW_SHA = PR.proof_sha(PROOF2)
FAULT_AT = "2026-12-13T06:13:15+08:00"
CLEAN_AT = "2026-12-13T06:40:00+08:00"


def _fault(root: pathlib.Path) -> None:
    """盘上一条站得住的 fault（产品读侧的形状：pending 台账一行）。"""
    _write_pending(root, SHA, [
        _fault_row(vid="u-900777", at=FAULT_AT, sha=SHA, call="resign-43",
                   rel=REL, defect_step=9, sid=SID)])


def _clean(root: pathlib.Path) -> None:
    """改稿重签拿到干净「成立」（新 sha，同一份证明号）。"""
    row = _fault_row(vid="u-900778", at=CLEAN_AT, sha=NEW_SHA, call="resign-44",
                     rel=REL, defect_step=9, sid=SID)
    row["verdict"] = "成立"
    row["defect_step"] = None
    row["findings"] = []
    row["unresolved_errors"] = 0
    row["secretary_judge"] = {"axis": "clean", "checked": True, "fault_kind": "",
                              "fault_cause": "", "decision": "", "reason": "夹具：改好重签"}
    _write_pending(root, NEW_SHA, [row])


def _open_obligation(st, *, item_id: str = "") -> str:
    """板上一条 `fix-defect@`（按产品形状开：notice + expects=work）。"""
    cnd = conductor_for(st)
    return cnd.open_item(
        kind="notice", role="F", expects="work", action="notice",
        summary=f"待修：{REL} 第 9 步有缺陷（要 F 改）", called_by="V",
        depth=1, input_key=OBL.fix_key(f"{SID}#p1", SHA))


def _judged(st, report):
    """同一份门 + M 提交了一份「我做完了」的判据（退出码才走 fail 那一档）。"""
    return CL.check_closing(
        st, project_dir=".", report_path=str(report),
        goal="把这一份稿的缺陷修完并重签", goal_met=True,
        basis="夹具：判据只为让退出码落到 fail 那一支",
        retire={"checked": True, "complete": True, "reason": "夹具"},
        programs={"checked": True, "running_count": 0, "reason": "夹具"},
        review_acceptance={"passed": True, "criteria": {"fixture": "pass"}},
        task_list=[{"what": "改第 9 步并重签", "state": "done"}])


# ============================================================ a：待修是一个格状态
def test_a_a_pending_fix_is_a_cell_state_with_the_obligation_number(tmp_path):
    """正控：有没修完的修复义务 ⇒ acceptance 记 blocked_pending_fix，点名义务号与下一步。"""
    st, report = _good(tmp_path)
    root = pathlib.Path(st.root)
    _fault(root)
    item_id = _open_obligation(st)

    rep = _gate(st, report)
    assert rep.status.get("acceptance") == CL.BLOCKED_PENDING_FIX, rep.status
    assert rep.machine_pass is False, rep.to_dict()

    codes = [f.code for f in rep.blockers]
    assert "blocked_pending_fix" in codes, [f.code for f in rep.findings]
    detail = next(str(f.detail) for f in rep.blockers
                  if f.code == "blocked_pending_fix")
    assert item_id in detail, detail
    assert "下一步" in detail, detail

    got = dict(rep.readings.get("pending_fix") or {})
    assert got.get("state") == "blocked_pending_fix", got
    assert [str(x.get("item_id") or "") for x in (got.get("open") or [])] == [item_id], got
    # M 的收工摘要里看得见它（那一行是 M 最先读到的一句）。
    assert "待修 1 条" in rep.summary(), rep.summary()

    # M 判了"活做完了" ⇒ 退出码落到 fail 那一支（1），不是"没查成"（2）。
    judged = _judged(st, report)
    assert judged.status.get("acceptance") == CL.BLOCKED_PENDING_FIX, judged.status
    assert CL.tri_state_exit_code(judged) == 1, judged.verdict
    assert "blocked_pending_fix" in str(judged.verdict.get("reason") or ""), \
        judged.verdict


def test_a2_without_the_pending_fix_reading_the_gate_is_green_again(
        tmp_path, monkeypatch):
    """反真空：把 `_apply_pending_fix` 摘成空转 ⇒ 同一份门又全绿（状态是这一格给的）。"""
    st, report = _good(tmp_path)
    root = pathlib.Path(st.root)
    _fault(root)
    _open_obligation(st)
    monkeypatch.setattr(CL, "_apply_pending_fix", lambda *a, **kw: None)

    rep = _gate(st, report)
    assert rep.status.get("acceptance") == "pass", rep.status
    assert rep.machine_pass is True, rep.to_dict()
    assert "blocked_pending_fix" not in [f.code for f in rep.findings], \
        [f.code for f in rep.findings]


# ============================================================ b：修完自动转 pass
def test_b_after_the_fix_the_cell_goes_back_to_pass(tmp_path):
    """正控：改稿重签拿到干净「成立」⇒ 这一格自动回 pass、blocker 消失。"""
    st, report = _good(tmp_path)
    root = pathlib.Path(st.root)
    _fault(root)
    _open_obligation(st)

    before = _gate(st, report)
    assert before.status.get("acceptance") == CL.BLOCKED_PENDING_FIX, before.status

    _clean(root)
    after = _gate(st, report)
    assert after.status.get("acceptance") == "pass", after.status
    got = dict(after.readings.get("pending_fix") or {})
    assert got.get("state") == "pass", got
    assert got.get("open") == [], got
    assert "blocked_pending_fix" not in [f.code for f in after.findings], \
        [f.code for f in after.findings]


def test_b2_without_the_clean_resign_it_stays_pending(tmp_path):
    """反真空：不落那条成立行 ⇒ 这一格仍停在 `blocked_pending_fix`。"""
    st, report = _good(tmp_path)
    root = pathlib.Path(st.root)
    _fault(root)
    _open_obligation(st)

    rep = _gate(st, report)
    assert rep.status.get("acceptance") == CL.BLOCKED_PENDING_FIX, rep.status
    assert dict(rep.readings.get("pending_fix") or {}).get("state") == CL.BLOCKED_PENDING_FIX


# ============================================================ c：缺陷没有义务
def test_c_a_defect_without_an_obligation_is_still_pending_fix(tmp_path):
    """盘上有站得住的 fault、板上没有义务 ⇒ 也是 blocked_pending_fix（回路漏了一环）。"""
    st, report = _good(tmp_path)
    _fault(pathlib.Path(st.root))

    rep = _gate(st, report)
    assert rep.status.get("acceptance") == CL.BLOCKED_PENDING_FIX, rep.status
    got = dict(rep.readings.get("pending_fix") or {})
    assert got.get("unopened"), got
    detail = next(str(f.detail) for f in rep.blockers
                  if f.code == "blocked_pending_fix")
    assert "没有义务" in detail or "都没开出来" in detail, detail


def test_d_the_new_state_is_in_the_cell_vocabulary():
    """词表一格：`blocked_pending_fix` 在 `CELL_STATUSES` 里；它不是 `unknown`。"""
    assert CL.BLOCKED_PENDING_FIX in CL.CELL_STATUSES
    assert CL.BLOCKED_PENDING_FIX not in ("pass", "fail", "unknown", "na")
    assert CL.BLOCKED_PENDING_FIX not in CL.DEFAULT_CHECKS
