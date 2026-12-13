# -*- coding: utf-8 -*-
"""判据：欠账行按「稿上 `## 命题`」认收口对象；无证据收口的修复义务由清扫重开。

## 现场（只读取证，真机 `projects/my-research-4`，2026-12-13）

10 条 `b-register@<稿号>@<sha>` 一直开着，拒信逐条写着「同号的这一行是 concept
（不是命题）」。而稿上的 `## 命题` 与在册命题逐字相同（`000003` 的正文在 `000067`），
只是这份稿从来没有被登记进任何一行的 `manuscripts`：按号对、按稿对都落到"没有那一行"。

另有 1 条站得住的 fault（`000204#p2`）在板上有过义务、被按 `completed` 收口，
而盘上没有人给出"改好了"的证据 —— 收工门于是把它读成"连义务都没开出来"。

## 这一组钉什么

| # | 正控 | 反真空 |
|---|---|---|
| a | 稿上命题与在册行逐字相同、被签正文在那一行的历史正文里 ⇒ `registration_gap` 说已收录、收口对象是那一行 | 改一个字（命题不再逐字相同）⇒ 仍是欠账 |
| b | 被签正文就是在册那一行的现行正文 ⇒ 已收录 | 把现行正文换成另一版、也不在历史里 ⇒ 仍是欠账 |
| c | 那一行的现行正文另有一条干净的「成立」⇒ 稿上这一份是更早草稿，不另开路径 | 拿掉那条「成立」⇒ 仍是欠账 |
| d | 修复义务被无证据收口 ⇒ 收工读数把它列成 open（`closed_without_evidence`），清扫开出 `fix-reopen@`；再跑一次幂等 | 不调清扫 ⇒ 板上没有重开项 |
| e | 运行外（没有主控）也从 `tasks` 表读得到板项，读数不再把"有义务"说成"没开义务" | —— |

全部 tmp 工作区、零真实模型调用、不碰 `projects/`。
"""
from __future__ import annotations

import json
import pathlib

from agentflow import obligations as OBL
from agentflow import proofregistry as PR
from agentflow.store import Store
from agentflow.tools.conductor_tools import conductor_for

PROP = "设 k ≥ 4 为偶数，A、B 为两个不交集合，|A| = k−1、|B| = k。则 G_k 是 k-正则、连通、无桥。"
PROP_EDITED = "设 k ≥ 5 为偶数，A、B 为两个不交集合，|A| = k−1、|B| = k。则 G_k 是 k-正则、连通、无桥。"
BODY = "1. 取 ε>0。\n2. 由定义逐项展开。\n3. 结论成立。"
BODY2 = "1. 取 ε>0。\n2. 打磨版：改用容斥。\n3. 结论成立。"
REL = "manuscripts/F/f-proof-000003.md"
SID = "000204"
TS = "2026-12-13T14:12:33+08:00"


def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    conductor_for(st)
    return st


def _manuscript(root: pathlib.Path, *, prop: str = PROP, body: str = BODY,
                rel: str = REL) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"# 稿\n\n## 命题\n\n{prop}\n\n## 证明\n\n{body}\n\n## 依赖\n\n（空）\n",
                    encoding="utf-8", newline="\n")


def _stmt(st: Store, sid: str, *, text: str = PROP, proof: str = BODY,
          history: list | None = None, manuscripts: dict | None = None,
          reviewed: bool = True, kind: str = "theorem",
          status: str = "active") -> None:
    row = {"stmt_id": sid, "origin": "own_result", "kind": kind,
           "label": f"夹具 {sid}", "statement_full": text, "statement_text": text,
           "proof_text": proof, "evidence_kind": "proof", "status": status,
           "quote_verified": None, "quote_reason": "夹具：没有可比的全文",
           "created_at": TS, "created_by": "secretary-B",
           "manuscripts": (manuscripts or {}), "proof_history": (history or []),
           "bits": {"reviewed": reviewed,
                    "evidence": {
                        "reviewed_by": ({"1": "v-000006"} if reviewed else {}),
                        "reviewed_by_proof": ({"1": True} if reviewed else {})}}}
    with st.tx("statements", actor="test") as tx:
        tx.upsert("statements", row)


def _fault_row(*, vid: str = "v-000004", at: str = TS, sha: str = "",
               sid: str = SID, step: int = 2, rel: str = REL) -> dict:
    return {"verification_id": vid, "at": at, "statement_id": sid, "stmt_id": sid,
            "proof_no": 2, "proof_sha256": sha, "manuscript": rel, "object_path": rel,
            "verdict": "有毛病", "review_call": "c-1", "review_pass": 1, "round": 1,
            "secretary_judge": {"axis": "fault", "checked": True, "fault_kind": "math",
                                "fault_cause": "", "decision": "",
                                "reason": "夹具：第 2 步记号未定义"},
            "defect_step": step,
            "findings": [{"level": "error", "step": step, "kind": "记号未定义",
                          "detail": "第 2 步的 r 在全文未定义"}],
            "unresolved_errors": 1, "why": "夹具"}


def _clean_row(*, vid: str, at: str, sha: str, sid: str = SID,
               rel: str = REL) -> dict:
    row = _fault_row(vid=vid, at=at, sha=sha, sid=sid, rel=rel, step=2)
    row.update(verdict="成立", defect_step=None, findings=[], unresolved_errors=0)
    row["secretary_judge"] = {"axis": "clean", "checked": True, "fault_kind": "",
                              "fault_cause": "", "decision": "", "reason": "夹具：干净"}
    return row


def _write_ledger(st: Store, sid: str, rows: list[dict]) -> None:
    path = pathlib.Path(st.root) / "verifications" / f"{sid}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                    encoding="utf-8", newline="\n")


def _fix_items(st: Store) -> list[dict]:
    return [dict(r) for r in st.rows("tasks") if OBL.is_fix_key(r.get("input_key"))]


# ============================================================ a：按正文认收口对象
def test_a_the_carrier_is_found_by_the_exact_proposition_text(tmp_path):
    """正控：稿上 `## 命题` 与在册行逐字相同，被签正文在那一行的历史正文里 ⇒ 已收录。"""
    st = _ws(tmp_path)
    root = pathlib.Path(st.root)
    _manuscript(root)
    _stmt(st, "000003", text="An orientation of a complete graph.",
          proof="", kind="concept")
    _stmt(st, "000067", text=PROP, proof=BODY2, history=[{"text": BODY}],
          manuscripts={"1": "manuscripts/B/b-proof-000004.md"})
    before = len(list(st.rows("statements")))

    gap = OBL.registration_gap(store=st, label="000003#p1",
                               proof_sha=PR.proof_sha(BODY), manuscript=REL, root=root)

    assert gap.get("checked") is True, gap
    assert gap.get("gap") is False, gap
    assert gap.get("matched_by") == "proposition_text", gap
    assert gap.get("resolved_statement_id") == "000067", gap
    assert "历史正文" in str(gap.get("reason") or ""), gap
    # 不写任何东西：没有新建行、也没有往那一行里塞路径（不许"放宽到能重复登记"）。
    assert len(list(st.rows("statements"))) == before, list(st.rows("statements"))


def test_a2_an_edited_proposition_is_not_matched(tmp_path):
    """反真空：稿上命题改一个字（不再逐字相同）⇒ 仍是欠账，收口对象不指向 000067。"""
    st = _ws(tmp_path)
    root = pathlib.Path(st.root)
    _manuscript(root, prop=PROP_EDITED)
    _stmt(st, "000003", text="An orientation of a complete graph.",
          proof="", kind="concept")
    _stmt(st, "000067", text=PROP, proof=BODY2, history=[{"text": BODY}])

    gap = OBL.registration_gap(store=st, label="000003#p1",
                               proof_sha=PR.proof_sha(BODY), manuscript=REL, root=root)

    assert gap.get("checked") is True, gap
    assert gap.get("gap") is True, gap
    assert gap.get("resolved_statement_id") != "000067", gap


# ============================================================ b：现行正文就是它
def test_b_the_current_body_counts_as_registered(tmp_path):
    """正控：被签正文就是在册那一行的现行正文（没有历史那一格）⇒ 已收录。"""
    st = _ws(tmp_path)
    root = pathlib.Path(st.root)
    _manuscript(root)
    _stmt(st, "000009", text="一个无关的概念正文。", proof="", kind="concept")
    _stmt(st, "000167", text=PROP, proof=BODY,
          manuscripts={"1": "manuscripts/B/b-proof-000042.md"})

    gap = OBL.registration_gap(store=st, label="000009#p1",
                               proof_sha=PR.proof_sha(BODY), manuscript=REL, root=root)

    assert gap.get("gap") is False, gap
    assert gap.get("resolved_statement_id") == "000167", gap
    assert "现行正文" in str(gap.get("reason") or ""), gap


def test_b2_a_different_body_without_history_is_still_owed(tmp_path):
    """反真空：那一行的正文是另一版、历史里也没有这一份 ⇒ 仍是欠账。"""
    st = _ws(tmp_path)
    root = pathlib.Path(st.root)
    _manuscript(root)
    _stmt(st, "000009", text="一个无关的概念正文。", proof="", kind="concept")
    _stmt(st, "000167", text=PROP, proof=BODY2)

    gap = OBL.registration_gap(store=st, label="000009#p1",
                               proof_sha=PR.proof_sha(BODY), manuscript=REL, root=root)

    assert gap.get("checked") is True, gap
    assert gap.get("gap") is True, gap
    assert "不在那一行" in str(gap.get("reason") or ""), gap


# ============================================================ c：更早草稿被更晚的签收口
def test_c_a_later_signed_version_closes_the_older_draft(tmp_path):
    """正控：那一行的现行正文另有一条干净的「成立」⇒ 稿上这一份是更早草稿，不另开路径。"""
    st = _ws(tmp_path)
    root = pathlib.Path(st.root)
    _manuscript(root)
    _stmt(st, "000018", text="一个无关的概念正文。", proof="", kind="concept")
    _stmt(st, "000369", text=PROP, proof=BODY2,
          manuscripts={"1": "manuscripts/B/b-proof-000086.md"})
    _write_ledger(st, "000369", [
        _clean_row(vid="v-000006", at="2026-12-13T06:43:16+08:00",
                   sha=PR.proof_sha(BODY2), sid="000369",
                   rel="manuscripts/B/b-proof-000086.md")])

    gap = OBL.registration_gap(store=st, label="000018#p1",
                               proof_sha=PR.proof_sha(BODY), manuscript=REL, root=root)

    assert gap.get("gap") is False, gap
    assert gap.get("resolved_statement_id") == "000369", gap
    assert "更早的草稿" in str(gap.get("reason") or ""), gap


def test_c2_without_that_clean_sign_the_older_draft_is_still_owed(tmp_path):
    """反真空：拿掉那条「成立」⇒ 现行正文没签过，稿上这一份仍要登记。"""
    st = _ws(tmp_path)
    root = pathlib.Path(st.root)
    _manuscript(root)
    _stmt(st, "000018", text="一个无关的概念正文。", proof="", kind="concept")
    _stmt(st, "000369", text=PROP, proof=BODY2,
          manuscripts={"1": "manuscripts/B/b-proof-000086.md"})
    _write_ledger(st, "000369", [
        _fault_row(vid="v-000005", at="2026-12-13T06:32:26+08:00",
                   sha=PR.proof_sha(BODY2), sid="000369",
                   rel="manuscripts/B/b-proof-000086.md")])

    gap = OBL.registration_gap(store=st, label="000018#p1",
                               proof_sha=PR.proof_sha(BODY), manuscript=REL, root=root)

    assert gap.get("gap") is True, gap


# ============================================================ d：无证据收口 ⇒ 清扫重开
def _opened_fault(st: Store, root: pathlib.Path) -> tuple[str, dict]:
    _manuscript(root)
    _stmt(st, SID, text=PROP, proof=BODY, manuscripts={"1": REL})
    row = _fault_row(sha=PR.proof_sha(BODY))
    _write_ledger(st, SID, [row])
    got = OBL.record_verdict(st, row)
    fix = dict(got.get("fix") or {})
    assert fix.get("state") == "opened", got
    return str(fix.get("item_id") or ""), row


def test_d_a_closed_without_evidence_fix_is_open_and_reopens(tmp_path):
    """正控：义务按 completed 收口而证据说没修完 ⇒ 读数是 open；清扫开出 `fix-reopen@`。"""
    st = _ws(tmp_path)
    root = pathlib.Path(st.root)
    item, row = _opened_fault(st, root)
    conductor_for(st).close_item_by_evidence(item, close="completed",
                                            why="夹具：任务收尾时按模型说做完了收口")

    reading = OBL.fix_reading(store=st, root=root)
    assert reading.get("state") == "blocked_pending_fix", reading
    assert [one.get("item_id") for one in reading["open"]] == [item], reading
    assert reading["open"][0].get("closed_without_evidence") is True, reading
    assert reading.get("unopened") == [], reading

    detail = {"verification_id": row["verification_id"],
              "proof_sha256": row["proof_sha256"], "defect_step": 2,
              "fault_kind": "math", "manuscript": REL,
              "ledger": f"verifications/{SID}.jsonl#{row['verification_id']}",
              "at": TS, "findings": 1, "first_finding": "第 2 步的 r 未定义"}
    got = OBL.ensure_fix_defect(store=st, root=root, label=f"{SID}#p2",
                                verification_id=row["verification_id"],
                                detail=detail, at=TS)
    assert got.get("state") == "opened", got
    assert str(got.get("key") or "").startswith(OBL.FIX_REOPEN_PREFIX), got
    # 幂等：再跑一次只回 existing（同一条被收口项最多重开一次）。
    again = OBL.ensure_fix_defect(store=st, root=root, label=f"{SID}#p2",
                                  verification_id=row["verification_id"],
                                  detail=detail, at=TS)
    assert again.get("state") == "existing", again
    items = _fix_items(st)
    assert len([one for one in items
                if str(one.get("input_key") or "").startswith(
                    OBL.FIX_REOPEN_PREFIX)]) == 1, items
    # 重开之后：读数只剩重开项一条（旧项被标成历史读数，不再重复计数）。
    after = OBL.fix_reading(store=st, root=root)
    assert [one.get("key") for one in after["open"]] == [got.get("key")], after


def test_d2_without_the_sweep_no_reopen_item_exists(tmp_path):
    """反真空：不调清扫 ⇒ 板上没有重开项（"会补开"不是"已经补开"）。"""
    st = _ws(tmp_path)
    root = pathlib.Path(st.root)
    item, _row = _opened_fault(st, root)
    conductor_for(st).close_item_by_evidence(item, close="completed", why="夹具")

    assert not [one for one in _fix_items(st)
                if str(one.get("input_key") or "").startswith(OBL.FIX_REOPEN_PREFIX)]


def test_d3_sweep_fixes_covers_the_false_close(tmp_path):
    """清扫覆盖这一类：`sweep_fixes` 一次就把无证据收口的那一条重开出来。"""
    st = _ws(tmp_path)
    root = pathlib.Path(st.root)
    item, _row = _opened_fault(st, root)
    conductor_for(st).close_item_by_evidence(item, close="completed", why="夹具")

    got = OBL.sweep_fixes(store=st, root=root)

    assert got.get("checked") is True, got
    assert [one.get("state") for one in got.get("opened") or []] == ["opened"], got
    assert str((got.get("opened") or [{}])[0].get("key") or "").startswith(
        OBL.FIX_REOPEN_PREFIX), got
    reading = OBL.fix_reading(store=st, root=root)
    assert reading["unopened"] == [], reading


def test_d4_a_reopened_item_closed_again_reopens_again(tmp_path):
    """重开项若又被无证据收口 ⇒ 再为重开项开一条（键里带"被收口的那条"，各一次）。"""
    st = _ws(tmp_path)
    root = pathlib.Path(st.root)
    item, row = _opened_fault(st, root)
    cnd = conductor_for(st)
    cnd.close_item_by_evidence(item, close="completed", why="夹具")
    detail = {"verification_id": row["verification_id"],
              "proof_sha256": row["proof_sha256"], "defect_step": 2,
              "fault_kind": "math", "manuscript": REL,
              "ledger": f"verifications/{SID}.jsonl#{row['verification_id']}",
              "at": TS, "findings": 1, "first_finding": "第 2 步的 r 未定义"}

    first = OBL.ensure_fix_defect(store=st, root=root, label=f"{SID}#p2",
                                  verification_id=row["verification_id"],
                                  detail=detail, at=TS)
    assert first.get("state") == "opened", first
    cnd.close_item_by_evidence(str(first.get("item_id") or ""), close="completed",
                               why="夹具：重开项又被无证据收口")

    second = OBL.ensure_fix_defect(store=st, root=root, label=f"{SID}#p2",
                                   verification_id=row["verification_id"],
                                   detail=detail, at=TS)
    assert second.get("state") == "opened", second
    assert second.get("key") != first.get("key"), (first, second)
    assert str(second.get("key") or "").startswith(OBL.FIX_REOPEN_PREFIX), second


# ============================================================ e：运行外也看得见板
def test_e_the_reading_sees_the_board_without_a_live_conductor(
        tmp_path, monkeypatch):
    """正控：没有主控（`agentflow closing` 那一路）也从 `tasks` 表读到板项。"""
    st = _ws(tmp_path)
    root = pathlib.Path(st.root)
    item, _row = _opened_fault(st, root)
    conductor_for(st).close_item_by_evidence(item, close="completed", why="夹具")
    monkeypatch.setattr(OBL, "_conductor", lambda store: None)

    reading = OBL.fix_reading(store=st, root=root)

    assert reading.get("board_checked") is True, reading
    assert reading.get("board_source") == "tasks", reading
    assert reading.get("unopened") == [], reading
    assert [one.get("item_id") for one in reading["open"]] == [item], reading


def test_e2_a_fault_without_any_obligation_names_the_sweep_and_the_role(tmp_path):
    """正控：真没开义务时，读数点名"调谁去补开"与收件角色（不是只说一句"会补开"）。"""
    st = _ws(tmp_path)
    root = pathlib.Path(st.root)
    _manuscript(root)
    _stmt(st, SID, text=PROP, proof=BODY, manuscripts={"1": REL})
    _write_ledger(st, SID, [_fault_row(sha=PR.proof_sha(BODY))])

    reading = OBL.fix_reading(store=st, root=root)

    assert reading.get("state") == "blocked_pending_fix", reading
    one = (reading.get("unopened") or [{}])[0]
    assert str(one.get("next_action") or "").find("sweep_fixes") >= 0, one
    assert one.get("role") == "F", one
