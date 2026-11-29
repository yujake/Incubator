# -*- coding: utf-8 -*-
"""判据：同一份正文的 fault 跨 `review_call` 终止计数（业主 2026-11-28 裁定）。

## 业主逐字（经主线转达，唯一依据）

    「三次会审就是三次 V→V秘书→V秘书分析为没问题则计数+1，有毛病终止并打回」

## 这一份钉的错（真机 `projects/ode-cdc` 的形态）

同一份正文 `manuscripts/F/f-proof-000002.md`（正文 sha `e4dde6b1…`）：

- 13:58:40 一次送审判「有毛病」第 7 步 → `verifications/pending/…#u-000069`；
- 13:58–14:06 另一次送审（`review_call=65cc1e860211`）三转 clean ⇒ `streak=3`
  ⇒ 14:06:04 发签（`out/vsigns/e4dde6b1….json`）；
- 14:07:34 同一份稿又被判「有毛病」第 8 步 → handoff `000047`。

改前 `sign_counting` 只数"同一个 `review_call` 内 `review_pass=1..need`"，
别的 `review_call` 里的 fault 既不终止计数、也不进分组 ⇒ 签照样发得出去。

## 计数规则（改后）

单位 =（稿相对路径, 正文 sha），按 `at` 时间顺序跨 `review_call` 累计；
每一轮的 clean / fault 只取自秘书断言（`secretary_judge.axis`）；clean ⇒ +1；
fault ⇒ 立即终止（streak 归零、不发签、finding 交回作者）；读不到 ⇒ 不算 clean。

| 编号 | 判据 | 测试 |
|---|---|---|
| a | 同一正文：一次 fault 之后的三转 clean ⇒ 不发签，读数点名那条 fault（文件 + 时刻） | `test_a_*` |
| b | 同一正文：三次 clean（可跨 `review_call`）⇒ 发签（正控，不许误伤） | `test_b_*` |
| c | 跨 `review_call` 的 fault 必须终止计数（造不同 `review_call`） | `test_c_*` |
| d | 反真空：把"按 `review_call` 分组"改回去 ⇒ a 与 c 红 | `test_d_*` |
| e | 主体是秘书断言：clean / fault / unknown 三档各自的行为 | `test_e_*` |

另加三格（同一笔的边界，防误伤 / 防放宽）：

| f | 计数单位 =（稿路径, sha）：同 sha 不同稿路径的 fault、同路径不同 sha 的 fault 都不拦 |
| g | 签文件写清判定主体与计数单位（`decided_by` / `count_unit` / `crossed_calls`） |
| h | 不新增"签失效 / 撤销"通道（现算：签文件与拒信里没有这类概念） |
"""
from __future__ import annotations

import json
import pathlib
from typing import Any, Mapping

import pytest

from agentflow import sign_counting as SC
from agentflow import verifications as VR
from agentflow import vsigns as VS
from agentflow import secretary as SEC
from agentflow import proofregistry as PR

from test_sign_reading import CALL, TS, _manuscript, _write_ledger, _write_ws
from test_v_reviews_three_times_before_signing import (
    CLEAN_REPLY, PROOF, REL, SID, _Seam, _ReviewSeam, _axis, _put, _ws as _vws)
from test_v_one_submission_is_three_rounds import _agent, _submit

SID2 = "000007"
FAULT_AT = "2026-11-28T13:58:40+08:00"
CLEAN_AT = ("2026-11-28T14:02:00+08:00", "2026-11-28T14:04:00+08:00",
            "2026-11-28T14:06:00+08:00")


# ---------------------------------------------------------------- 夹具

def _judge(axis: str, *, checked: bool = True, **extra: Any) -> dict[str, Any]:
    got = {"checked": bool(checked), "axis": axis}
    got.update(extra)
    return got


def _clean_row(*, vid: str, at: str, sha: str, call: str, pass_no: int,
               rel: str, sid: str = SID2) -> dict[str, Any]:
    return {
        "verification_id": vid, "at": at, "statement_id": sid, "stmt_id": sid,
        "proof_no": 1, "proof_sha256": sha, "manuscript": rel, "object_path": rel,
        "verdict": "成立", "review_call": call, "review_pass": pass_no, "round": pass_no,
        "secretary_judge": _judge("clean"),
        "findings": [], "defect_step": None, "unresolved_errors": 0,
    }


def _fault_row(*, vid: str, at: str, sha: str, call: str, rel: str,
               defect_step: int = 7, sid: str = SID2) -> dict[str, Any]:
    return {
        "verification_id": vid, "at": at, "statement_id": sid, "stmt_id": sid,
        "proof_no": 1, "proof_sha256": sha, "manuscript": rel, "object_path": rel,
        "verdict": "有毛病", "review_call": call, "review_pass": 1, "round": 1,
        "secretary_judge": _judge("fault", defect_step=defect_step, fault_kind="math"),
        "quote": "取 δ_0>0 使 ‖h‖+‖Δ‖ < 2r_0 时线段全程落在 V 内。",
        "why": "V 是半径 r0 的开球，阈值 2r0 推不出线段落在 V 内。",
        "findings": [{"level": "error", "step": defect_step, "kind": "阈值",
                      "detail": "2r0 与半径 r0 不自洽"}],
        "defect_step": defect_step, "unresolved_errors": 1,
    }


def _unknown_row(*, vid: str, at: str, sha: str, call: str, pass_no: int,
                 rel: str, sid: str = SID2) -> dict[str, Any]:
    row = _clean_row(vid=vid, at=at, sha=sha, call=call, pass_no=pass_no, rel=rel, sid=sid)
    row["secretary_judge"] = {"checked": False, "axis": ""}
    row["verdict"] = "成立"
    return row


def _write_pending(root: pathlib.Path, key: str, rows: list[dict[str, Any]]) -> None:
    path = root / "verifications" / "pending" / f"{key}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                    encoding="utf-8")


def _work(root: pathlib.Path, sid: str = SID2) -> tuple[str, str]:
    _write_ws(root, [sid])
    rel, _text, sha = _manuscript(root, sid)
    return rel, sha


def _passes(rows: list[Mapping[str, Any]], need: int = 3) -> list[dict[str, Any]]:
    return [{"verification_id": str(r["verification_id"]), "at": str(r["at"]),
             "proof_sha256": str(r["proof_sha256"]),
             "review_call": str(r["review_call"]),
             "review_pass": int(r["review_pass"])} for r in rows[-need:]]


def _issue(root: pathlib.Path, rel: str, sha: str, rows: list[dict[str, Any]],
           *, sid: str = SID2, need: int = 3) -> dict[str, Any]:
    return VS.issue(root, artifact_sha=sha, streak=need, need=need,
                    artifact_path=rel,
                    ledger=f"verifications/{sid}.jsonl#{rows[-1]['verification_id']}",
                    statement_id=sid, proof_no=1, passes=_passes(rows, need),
                    at=TS, by="secretary:B")


def _sign_doc(root: pathlib.Path, sha: str) -> dict[str, Any] | None:
    path = VS.sign_path(root, sha)
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def _three_clean(sha: str, rel: str, *, calls: tuple[str, str, str] = (CALL, CALL, CALL),
                 prefix: str = "v-") -> list[dict[str, Any]]:
    return [_clean_row(vid=f"{prefix}{n:06d}", at=CLEAN_AT[n - 1], sha=sha,
                       call=calls[n - 1], pass_no=n, rel=rel) for n in (1, 2, 3)]


# ============================================================ a：fault 之后的三转 clean 不发签

def test_a_a_fault_in_another_call_blocks_three_later_clean_rounds(tmp_path):
    """a：同一正文先有一条（另一个 `review_call` 的）fault，再三转 clean ⇒ 不发签。"""
    root = tmp_path / "ws"
    rel, sha = _work(root)
    clean = _three_clean(sha, rel)
    _write_ledger(root, SID2, clean)
    # fault 在另一本台账（pending）里、另一个 review_call —— 真机 ode-cdc 的形态。
    _write_pending(root, "f" * 64, [
        _fault_row(vid="u-000069", at=FAULT_AT, sha=sha, call="78198aaa1926", rel=rel)])

    wrote = _issue(root, rel, sha, clean)
    assert wrote["written"] is False, wrote
    assert wrote["code"] == VS.SIGN_BLOCKED_BY_FAULT, wrote
    fault = dict(wrote.get("blocked_by_fault") or {})
    assert fault.get("verification_id") == "u-000069", fault
    assert fault.get("at") == FAULT_AT, fault
    assert "pending" in str(fault.get("path") or ""), fault
    assert "u-000069" in str(wrote.get("reason") or ""), wrote
    assert FAULT_AT in str(wrote.get("reason") or ""), wrote
    assert not VS.sign_path(root, sha).exists(), "有 fault 却写出了签文件"
    # 打回材料：那一轮的 finding 跟着读数走（不另造通道）。
    assert fault.get("defect_step") == 7, fault
    assert fault.get("findings") == 1 and fault.get("finding_rows"), fault
    assert "2r0" in str((fault.get("finding_rows") or [{}])[0].get("detail") or ""), fault


def test_a2_the_secretary_cell_is_the_subject_and_it_says_fault(tmp_path):
    """a（主体）：拦签的是 `secretary_judge.axis=fault`，不是 V 的 `verdict` 字面。"""
    root = tmp_path / "ws"
    rel, sha = _work(root)
    clean = _three_clean(sha, rel)
    _write_ledger(root, SID2, clean)
    # V 的 verdict 写「成立」，秘书断言是 fault ⇒ 仍然是 fault（轴只认秘书那格）。
    fault = _fault_row(vid="u-000070", at=FAULT_AT, sha=sha, call="other", rel=rel)
    fault["verdict"] = "成立"
    _write_pending(root, "e" * 64, [fault])
    wrote = _issue(root, rel, sha, clean)
    assert wrote["written"] is False and wrote["code"] == VS.SIGN_BLOCKED_BY_FAULT, wrote
    assert (wrote.get("blocked_by_fault") or {}).get("axis") == "fault", wrote


# ============================================================ b：三次 clean 跨 call ⇒ 发签

def test_b_three_clean_across_calls_still_signs(tmp_path):
    """b（正控）：同一正文三次 clean，分属三个 `review_call` ⇒ 累计 3 ⇒ 发签。"""
    root = tmp_path / "ws"
    rel, sha = _work(root)
    rows = _three_clean(sha, rel, calls=("call-a", "call-b", "call-c"))
    _write_ledger(root, SID2, rows)
    counted = SC.count_manuscript_history(
        root, manuscript=rel, proof_sha256=sha, need=3,
        until=rows[-1]["at"], anchor_vid=rows[-1]["verification_id"])
    assert counted["checked"] is True, counted
    assert (counted["count"], counted["ok"], counted["crossed_calls"]) == (3, True, 3), counted
    assert counted["decided_by"] == SC.DECIDED_BY, counted
    assert counted["count_unit"] == SC.COUNT_UNIT, counted

    wrote = _issue(root, rel, sha, rows)
    assert wrote["written"] is True, wrote
    doc = _sign_doc(root, sha)
    assert doc is not None, "三次 clean 没有签"
    assert (doc["count"], doc["crossed_calls"], doc["legacy"]) == (3, 3, False), doc
    assert doc["decided_by"] == SC.DECIDED_BY, doc
    assert doc["count_unit"] == SC.COUNT_UNIT, doc
    assert len(doc["passes"]) == 3, doc["passes"]


# ============================================================ c：跨 call 的 fault 终止

def test_c_the_fault_that_terminates_sits_in_another_review_call(tmp_path):
    """c：跨 `review_call` 的 fault 必须终止计数（fault 与 clean 的 call 不同）。"""
    root = tmp_path / "ws"
    rel, sha = _work(root)
    clean = _three_clean(sha, rel)
    _write_ledger(root, SID2, clean)
    fault = _fault_row(vid="u-000071", at=FAULT_AT, sha=sha, call="call-other", rel=rel)
    _write_pending(root, "d" * 64, [fault])
    assert fault["review_call"] != clean[-1]["review_call"], "夹具前提：两个 call 必须不同"

    counted = SC.count_manuscript_history(
        root, manuscript=rel, proof_sha256=sha, need=3,
        until=clean[-1]["at"], anchor_vid=clean[-1]["verification_id"])
    assert counted["checked"] is True, counted
    assert (counted["count"], counted["ok"], counted["terminated"]) == (0, False, "fault"), counted
    assert (counted.get("fault") or {}).get("review_call") == "call-other", counted
    # 旧口径（这一趟自己的读数）仍然会数成 3/3 —— 这正是改前会误签的那把尺。
    old = SC.count_rows(clean, review_call=clean[-1]["review_call"],
                        proof_sha256=sha, need=3)
    assert (old["count"], old["ok"]) == (3, True), old
    wrote = _issue(root, rel, sha, clean)
    assert wrote["written"] is False and wrote["code"] == VS.SIGN_BLOCKED_BY_FAULT, wrote


# ============================================================ d：反真空

def test_d_reverting_to_per_call_grouping_turns_a_and_c_red(tmp_path, monkeypatch):
    """d（反真空）：把决定口换回"按 `review_call` 分组"⇒ a / c 当场变红（签被写出来）。

    这一条证明 a / c 的绿是"跨 call 的 fault 终止"这道闸给的，不是别的什么顺手挡住。
    """
    def _per_call(root, *, manuscript, proof_sha256, need, until="", anchor_vid=""):
        rows, _problems = SC.all_ledger_rows(root)
        only = [dict(row) for _src, _i, row in rows]
        call = ""
        for _src, _i, row in rows:
            if str(row.get("verification_id") or "") == str(anchor_vid or ""):
                call = str(row.get("review_call") or "")
                break
        got = SC.count_rows(only, review_call=call, proof_sha256=proof_sha256, need=need)
        got.update(checked=True, decided_by="", count_unit="review_call",
                   anchor_pass=SC.row_pass(
                       next((r for _s, _i, r in rows
                             if str(r.get("verification_id") or "") == str(anchor_vid or "")),
                            {})),
                   anchor_call=call, anchor_is_last=True)
        return got

    monkeypatch.setattr(SC, "count_manuscript_history", _per_call)

    # a：另一 call 的 fault + 本 call 三转 clean ⇒ 旧口径会发签（红）。
    root = tmp_path / "a"
    rel, sha = _work(root)
    clean = _three_clean(sha, rel)
    _write_ledger(root, SID2, clean)
    _write_pending(root, "c" * 64, [
        _fault_row(vid="u-000069", at=FAULT_AT, sha=sha, call="78198aaa1926", rel=rel)])
    wrote = _issue(root, rel, sha, clean)
    assert wrote["written"] is True, (
        "换回按 `review_call` 分组之后，a 那一份仍然没发出签 ⇒ a 的绿不是这道闸给的")

    # c：同一份正文换一个目录（同一形态）⇒ 也必须红。
    root2 = tmp_path / "c"
    rel2, sha2 = _work(root2)
    clean2 = _three_clean(sha2, rel2)
    _write_ledger(root2, SID2, clean2)
    _write_pending(root2, "b" * 64, [
        _fault_row(vid="u-000071", at=FAULT_AT, sha=sha2, call="call-other", rel=rel2)])
    wrote2 = _issue(root2, rel2, sha2, clean2)
    assert wrote2["written"] is True, (
        "换回按 `review_call` 分组之后，c 那一份仍然没发出签 ⇒ c 的绿不是这道闸给的")


# ============================================================ e：秘书断言三态

def test_e_secretary_assertion_clean_fault_unknown_each_behave(tmp_path):
    """e：clean 加一票；fault 终止；unknown 不算 clean（三态不许折平）。"""
    # clean ⇒ 累计到 3 ⇒ 发签（b 的正控已覆盖，这里只量计数层）。
    root = tmp_path / "clean"
    rel, sha = _work(root)
    rows = _three_clean(sha, rel)
    _write_ledger(root, SID2, rows)
    got = SC.count_manuscript_history(root, manuscript=rel, proof_sha256=sha, need=3)
    assert (got["count"], got["ok"]) == (3, True), got

    # fault ⇒ 终止、count=0、ok=False。
    root = tmp_path / "fault"
    rel, sha = _work(root)
    rows = _three_clean(sha, rel)
    _write_ledger(root, SID2, rows)
    _write_pending(root, "a" * 64, [
        _fault_row(vid="u-1", at=FAULT_AT, sha=sha, call="x", rel=rel)])
    got = SC.count_manuscript_history(root, manuscript=rel, proof_sha256=sha, need=3)
    assert (got["count"], got["ok"], got["terminated"]) == (0, False, "fault"), got

    # unknown（checked=False）⇒ 不算 clean，连续被打断 ⇒ 不够发签（且不是 fault）。
    root = tmp_path / "unknown"
    rel, sha = _work(root)
    rows = [_clean_row(vid="v-000001", at=CLEAN_AT[0], sha=sha, call=CALL,
                       pass_no=1, rel=rel),
            _unknown_row(vid="u-2", at=CLEAN_AT[1], sha=sha, call="call-u",
                         pass_no=1, rel=rel),
            _clean_row(vid="v-000002", at=CLEAN_AT[2], sha=sha, call="call-z",
                       pass_no=1, rel=rel)]
    # 最后再补两转 clean：unknown 打断之后要重新攒够 3 才会签（证明它没被折成 clean）。
    rows += [_clean_row(vid="v-000003", at="2026-11-28T14:08:00+08:00", sha=sha,
                        call="call-z", pass_no=2, rel=rel),
             _clean_row(vid="v-000004", at="2026-11-28T14:09:00+08:00", sha=sha,
                        call="call-z", pass_no=3, rel=rel)]
    _write_ledger(root, SID2, rows)
    got = SC.count_manuscript_history(root, manuscript=rel, proof_sha256=sha, need=3,
                                      until="2026-11-28T14:08:30+08:00",
                                      anchor_vid="v-000003")
    assert (got["count"], got["ok"]) == (2, False), got
    assert got["unknown_rows"] == 1, got
    # 只看 unknown 之前那两转：1 票，不够。
    got2 = SC.count_manuscript_history(root, manuscript=rel, proof_sha256=sha, need=3,
                                       until=CLEAN_AT[1], anchor_vid="u-2")
    assert (got2["count"], got2["ok"]) == (0, False), got2
    # 全部 5 行都看到：unknown 之后重新攒够 3 ⇒ 够（说明 unknown 只是不算，不是永久终止）。
    got3 = SC.count_manuscript_history(root, manuscript=rel, proof_sha256=sha, need=3,
                                       anchor_vid="v-000004")
    assert (got3["count"], got3["ok"]) == (3, True), got3


def test_e2_the_anchor_unknown_is_not_signed(tmp_path):
    """e（锚点那一格）：最后一条断言读不到 ⇒ 不签（unknown 不是 clean）。"""
    root = tmp_path / "ws"
    rel, sha = _work(root)
    rows = [_clean_row(vid="v-000001", at=CLEAN_AT[0], sha=sha, call=CALL, pass_no=1, rel=rel),
            _clean_row(vid="v-000002", at=CLEAN_AT[1], sha=sha, call=CALL, pass_no=2, rel=rel),
            _unknown_row(vid="v-000003", at=CLEAN_AT[2], sha=sha, call=CALL, pass_no=3, rel=rel)]
    _write_ledger(root, SID2, rows)
    got = SC.count_manuscript_history(root, manuscript=rel, proof_sha256=sha, need=3,
                                      anchor_vid="v-000003")
    assert got["count"] < 3 and got["ok"] is False, got
    wrote = _issue(root, rel, sha, rows)
    assert wrote["written"] is False, wrote
    assert wrote["code"] == VS.LEDGER_NOT_SIGNABLE, wrote
    assert not VS.sign_path(root, sha).exists()


# ============================================================ f：计数单位

def test_f_the_unit_is_the_manuscript_path_plus_the_body_sha(tmp_path):
    """f：同 sha 不同稿路径的 fault、同路径不同 sha 的 fault，都不是这一份的 fault。"""
    root = tmp_path / "ws"
    rel, sha = _work(root)
    clean = _three_clean(sha, rel)
    _write_ledger(root, SID2, clean)
    # ① 同一份正文内容（同 sha）放在另一份稿名下被判过 fault ⇒ 不是这一份的计数单位。
    _write_pending(root, "9" * 64, [
        _fault_row(vid="u-other-path", at=FAULT_AT, sha=sha, call="x",
                   rel="manuscripts/F/f-proof-000099.md")])
    wrote = _issue(root, rel, sha, clean)
    assert wrote["written"] is True, wrote
    got = SC.count_manuscript_history(root, manuscript=rel, proof_sha256=sha, need=3)
    assert (got["count"], got["ok"]) == (3, True), got

    # ② 同一稿路径、不同正文 sha 的 fault ⇒ 也不是这一份的 fault（改稿之后是新的一份）。
    root2 = tmp_path / "ws2"
    rel2, sha2 = _work(root2)
    clean2 = _three_clean(sha2, rel2)
    _write_ledger(root2, SID2, clean2)
    _write_pending(root2, "8" * 64, [
        _fault_row(vid="u-other-sha", at=FAULT_AT, sha="9" * 64, call="y", rel=rel2)])
    wrote2 = _issue(root2, rel2, sha2, clean2)
    assert wrote2["written"] is True, wrote2


# ============================================================ g / h：读数与不新增通道

def test_g_the_sign_file_says_who_decided_and_what_the_unit_is(tmp_path):
    """g：签文件写清判定主体（秘书断言）与计数单位，不是"sign_counting 单打"。"""
    root = tmp_path / "ws"
    rel, sha = _work(root)
    rows = _three_clean(sha, rel)
    _write_ledger(root, SID2, rows)
    wrote = _issue(root, rel, sha, rows)
    assert wrote["written"] is True, wrote
    doc = _sign_doc(root, sha) or {}
    assert doc.get("counted_by") == "sign_counting", doc
    assert doc.get("decided_by") == "secretary_judge", doc
    assert doc.get("count_unit") == "manuscript+proof_sha256", doc
    assert doc.get("crossed_calls") == 1, doc
    assert str(doc.get("legacy")).lower() == "false", doc


def test_h_no_invalidation_or_revocation_concept_is_added(tmp_path):
    """h：不新增"签失效 / 撤销"通道（现算：签文件与拒信里没有这类概念）。"""
    root = tmp_path / "ws"
    rel, sha = _work(root)
    rows = _three_clean(sha, rel)
    _write_ledger(root, SID2, rows)
    _write_pending(root, "7" * 64, [
        _fault_row(vid="u-1", at=FAULT_AT, sha=sha, call="x", rel=rel)])
    wrote = _issue(root, rel, sha, rows)
    bad = ("invalid", "invalidate", "revoke", "revocation", "withdraw", "失效", "撤销")
    blob = json.dumps(wrote, ensure_ascii=False).lower()
    assert not [w for w in bad if w.lower() in blob], blob
    # 没发出去的签就不该有文件（"不发"而不是"发了再撤销"）。
    assert not VS.sign_path(root, sha).exists()


# ============================================================ 真入口：fault ⇒ 打回（V 侧）

def test_i_the_v_loop_rejects_on_a_historical_fault_instead_of_signing(tmp_path):
    """真入口：同一份正文有过 fault ⇒ 这一趟第一转就停在打回，不签发。"""
    st = _vws(tmp_path)
    _put(st)
    from agentflow import proofregistry as _PR

    sha = _PR.proof_sha(PROOF)
    _write_pending(st.root, "6" * 64, [
        _fault_row(vid="u-000069", at=FAULT_AT, sha=sha, call="78198aaa1926", rel=REL,
                   sid="000070")])
    review = _ReviewSeam([CLEAN_REPLY])
    seam = _Seam({"v_reply_defect": [_axis(SEC.V_REPLY_CLEAN)]})
    with _submit():
        got = _agent(st, review, seam).verify_proof(SID, proof_text=PROOF,
                                                    proof_manuscript=REL)
    passes = got.get("review_passes") or []
    assert review.asked() == 1, (
        f"历史 fault 没有在第一时间打回（问了 {review.asked()} 次模型）")
    assert passes and passes[-1].get("terminal") == "rejected", passes
    issuance = got.get("sign_issuance") or {}
    assert issuance.get("issue") is False, issuance
    blocked = dict(issuance.get("blocked_by_fault") or {})
    assert blocked.get("verification_id") == "u-000069", blocked
    assert "u-000069" in str(got.get("reason") or ""), got.get("reason")
    assert not VS.sign_path(st.root, sha).exists(), "历史 fault 的那一份正文被签了"
