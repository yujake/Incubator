# -*- coding: utf-8 -*-
"""收工门的「交付真话」三格（R2 / R4 / R5）—— 2026-12-01 业主口径。

## 现场（`agentflow/temp/forensic-pr2/REPORT.md`）

- R2：`projects/paper-rewrite-2` 交付时 `documents.000001` 的 `review_verdict`
  是「有毛病」（第 10 轮），`review_findings` 还有 4 条 `open` 点名 `main.tex`；
  八格里没有一格读它 ⇒ `can_close=true`。
- R4：板上 7 条「V 签成立、B 还没收录」的义务开着（其中 t-000635 被 `expired`
  掉、理由只进事件 note），收工门只把它拼进 `reason`。
- R5：`review_acceptance.passed=false` 四次收工都在，只被装进返回值，不进 `can_close`。

## 这一份判据守什么（对应题面的 a–i）

| # | 判什么 | 反真空 |
|---|---|---|
| a | 交付行 `review_verdict=有毛病` + open finding ⇒ `can_close=false`（贴读数） | 全 closed / 无 finding ⇒ 不拦（b） |
| c | 签成立而 `statements` 无行 ⇒ 显式「签而无行」（不是静默 expired） | 改回静默 ⇒ 红 |
| d | 收录义务 open ⇒ blocker 且逐条点名 | 只拼进 `reason` ⇒ 红 |
| e | `review_acceptance` 有 `fail` ⇒ `can_close=false` | 只装进返回 ⇒ 红 |
| f | `triage_branch_recorded` / `attachment_is_honest` 可判（不再结构性 unknown） | 造一条"说问了查无此问" ⇒ 红 |
| g | 闸没查成 ⇒ `unknown` 且 `can_close=None` | 折成 pass ⇒ 红 |
| h | 存量 `paper-rewrite-2` 只读跑得出来（4 条 open finding / 义务仍开着） | —— |
| i | 把 `review_verdict` 那格从门里摘掉 ⇒ a 红 | —— |

## 只读纪律

`h` 那一组对 `projects/paper-rewrite-2` 只读（`Store(path)` + `rows()` + 读文件），
不 `init()`、不写一个字节：判据跑完盘上 mtime/size 一个不变（同一份断言在
`temp/fix-closingtruth/probe_01_readings.py` 的"changed files: none"里也有）。
"""
from __future__ import annotations

import json
import pathlib

import pytest
from conftest import TS, sync_counters
from agentflow import closing as CL
from agentflow import reviewaccept as RX
from agentflow import schema as S
from agentflow import sessions as SS
from agentflow.store import Store

# 真机第一趟（2026-12-01 18:54 → 12-02 01:35）跑完后，projects/paper-rewrite-2 已重建为第二趟的现场；
# 这一格要的是第一趟那一刻的盘面，所以钉在按趟留档的副本上（不在盘上就整条 skip）。
PROJECT = (pathlib.Path(__file__).resolve().parents[1]
           / "temp" / "paper-rewrite-2-old" / "workspace-run1")

OPEN_FINDING = dict(
    finding_id="000777", doc_id="000001", kind="unsupported_claim", level="warning",
    target="section:2 (main.tex:368-382)", evidence="逐字引文：main.tex:530",
    message="§2 说每条都当场证，而正文 530 直接用了 Green 公式（§2 名单里没有它）",
    round=10, status="open", created_at=TS)


def _doc(st: Store, *, doc_id: str = "000001", status: str = "in_review",
         verdict: str = "有毛病", rounds: int = 10, title: str = "一篇论文",
         sha: str = "") -> None:
    with st.tx("documents", actor="test") as tx:
        tx.upsert("documents", S.Document(
            doc_id=doc_id, kind="paper", title=title, status=status,
            claims=[{"claim_id": "c1", "text": "定理 1 已证",
                     "citations": ["stmt:000777"], "evidence_kind": "proof",
                     "section": "§2"}],
            content_sha256=sha,
            review_rounds=rounds, review_verdict=verdict,
            reviewed_at=TS if verdict else "", reviewed_by="agent-H" if verdict else "",
            created_at=TS).to_dict())


def _finding(st: Store, **kw) -> None:
    row = dict(OPEN_FINDING)
    row.update(kw)
    obj = S.ReviewFinding(**row)
    with st.tx("review_findings", actor="test") as tx:
        tx.upsert("review_findings", obj.to_dict())


def _stmt(st: Store, sid: str, **kw) -> None:
    """一条在册命题（没有可用证明正文 ⇒ 收录义务还开着）。"""
    base = dict(stmt_id=sid, origin="own_result", kind="theorem", label=f"Thm {sid}",
                statement_text="短版", statement_full="若 A 则 B", proof_text="",
                quote_verified=False,
                quote_reason="自有结果：这一份证明正文还没收进台账（收录义务还在）",
                status="active", created_at=TS)
    base.update(kw)
    row = S.Statement(**base)
    row.validate()
    with st.tx("statements", actor="test") as tx:
        tx.upsert("statements", row.to_dict())
    sync_counters(st)


def _board(st: Store, *, item_id: str, key: str, state: str = "seen",
           close: str = "") -> None:
    """一条板项（`b-register@` / `v-resubmit@` 义务）。"""
    with st.tx("tasks", actor="test") as tx:
        tx.upsert("tasks", {
            "task_id": item_id, "role": "B", "action": "notice", "called_by": "V",
            "depth": 1, "input_key": key, "kind": "notice", "expects": "work",
            "item_state": state, "item_close": close, "status": "pending",
            "detail": "这是一条必须收录的义务，不是通知", "seen_by": "t-000999",
            "seen_step": 0,
            "started_at": "", "ended_at": None, "tokens": 0, "usd": 0.0,
            "artifacts": [], "inputs": []})


def _ws(tmp_path: pathlib.Path, **kw) -> Store:
    st = Store(tmp_path)
    st.init()
    _doc(st, **kw)
    return st


def _run(st: Store, **kw):
    """跑门（读数层）：`goal_met` 要给 —— 否则 `closing_verdict` 连 blocker 都不看（没人判过）。"""
    return CL.check_closing(st, project_dir=".", checks=("substance",),
                            goal="夹具目标", goal_met=True, basis="夹具",
                            task_list=[{"what": "夹具", "state": "done"}], **kw)


def _my_blockers(rep) -> list[str]:
    return [f.code for f in rep.blockers
            if f.check in ("review_verdict", "v_sign_obligations", "review_acceptance")]


# ============================================================ a / b

def test_a_open_finding_on_the_delivered_paper_blocks_close(tmp_path):
    """a：交付行判词「有毛病」+ open finding ⇒ 这一格 fail + blocker，`can_close=false`。"""
    st = _ws(tmp_path)
    _finding(st)
    rep = _run(st)
    rv = rep.readings["review_verdict"]
    # 贴读数：判词 / 轮数 / 审于 / open 条数与号
    assert rv["delivered"][0]["doc_id"] == "000001", rv["delivered"]
    assert rv["delivered"][0]["review_verdict"] == "有毛病", rv["delivered"]
    assert rv["delivered"][0]["review_rounds"] == 10, rv["delivered"]
    assert rv["delivered"][0]["open_findings"] == 1, rv["delivered"]
    assert [f["finding_id"] for f in rv["open_findings"]] == ["000777"], rv["open_findings"]
    assert rv["gate"]["state"] == "fail", rv["gate"]
    assert "review_verdict_open_findings" in _my_blockers(rep), rep.blockers
    assert rep.verdict["can_close"] is False, rep.verdict
    assert rep.verdict["verdict"] == "fail", rep.verdict["reason"]


def test_b_all_closed_or_no_finding_is_not_blocked(tmp_path):
    """b（正控）：全 closed / 无 finding ⇒ 这一格 pass、不产生 blocker。"""
    st = _ws(tmp_path, verdict="成立", status="accepted", sha="a" * 64)
    _finding(st, status="fixed", resolution_note="已按 §2 补了 Green 公式的证明")
    rep = _run(st)
    rv = rep.readings["review_verdict"]
    assert rv["gate"]["state"] == "pass", rv["gate"]
    assert rv["open_findings"] == [], rv["open_findings"]
    assert "review_verdict_open_findings" not in _my_blockers(rep), rep.blockers


def test_b2_a_paper_never_reviewed_is_not_a_finding(tmp_path):
    """b 的第二端（2026-12-15 业主裁定「G↔H 同型于 F↔V」）：空判词不是 pass。

    改前把「还没人审过」读成"没有可判的裁决"⇒ pass；现在未审 = 欠账 ⇒ fail/blocker。
    """
    st = _ws(tmp_path, verdict="", rounds=0)
    rep = _run(st)
    rv = rep.readings["review_verdict"]
    assert rv["gate"]["state"] == "fail", rv["gate"]
    assert rv["gate"]["blocker"] is True, rv["gate"]
    assert rv["gate"]["code"] == "review_verdict_unreviewed", rv["gate"]
    assert rv["delivered"][0]["review_verdict"] == "", rv["delivered"]
    assert "review_verdict_unreviewed" in _my_blockers(rep), rep.blockers
    assert rep.verdict["can_close"] is False, rep.verdict


# ============================================================ c / d

def test_c_sign_without_a_statement_row_is_named_not_silently_expired(tmp_path):
    """c：V 签成立而 `statements` 里没有那一行 ⇒ 显式「签而无行」（不是静默 expired）。"""
    st = _ws(tmp_path)
    # 一条已作废（expired）的收录义务，而盘上根本没有 000888 那一行
    _board(st, item_id="t-000901", state="done", close="expired",
           key="b-register@000888@ac3db378e13b5e92d3809b611254636ed2c298ec53a2d214e193b9ce5316316")
    rep = _run(st)
    vo = rep.readings["v_sign_obligations"]
    named = [e["task_id"] for e in vo["sign_without_row"]]
    assert "t-000901" in named, vo
    assert vo["gate"]["state"] == "fail", vo["gate"]
    assert "v_sign_obligations_owed" in _my_blockers(rep), rep.blockers
    assert rep.verdict["can_close"] is False, rep.verdict
    # 反真空：它不许出现在"合法作废"那一档里
    assert "t-000901" not in [e["task_id"] for e in vo["voided_after_sign"]], vo


def test_d_an_open_registration_obligation_blocks_and_is_named(tmp_path):
    """d：收录义务还开着 ⇒ blocker（不是只拼进 reason），且逐条点名。"""
    st = _ws(tmp_path)
    _stmt(st, "000777")          # 在册，但没有证明正文 ⇒ 收录义务还在
    _board(st, item_id="t-000902",
           key="b-register@000777@71e0db85a52311ece3e01fb2f8a7d787f669200ee35b9cdb3506045f7bd2e4ce")
    rep = _run(st)
    vo = rep.readings["v_sign_obligations"]
    assert [e["task_id"] for e in vo["open_owed"]] == ["t-000902"], vo["open_owed"]
    why = str(vo["open_owed"][0]["why"])
    assert "还没入库" in why, why
    assert "t-000902" in vo["gate"]["why"], vo["gate"]
    assert "t-000902" in "；".join(vo["delivery_risk"]), vo["delivery_risk"]
    assert "v_sign_obligations_owed" in _my_blockers(rep), rep.blockers
    assert rep.verdict["can_close"] is False, rep.verdict


def test_d2_an_ack_cannot_close_an_obligation(tmp_path):
    """d 的反真空：板上写着 `completed` 而盘上读不出收录 ⇒ 进交付风险逐条点名。"""
    st = _ws(tmp_path)
    _stmt(st, "000778")
    _board(st, item_id="t-000903", state="done", close="completed",
           key="b-register@000778@467082906bcaa99966501b5e4ea4afe923e9603fcc1d2285e90282eca9d3b1f0")
    rep = _run(st)
    vo = rep.readings["v_sign_obligations"]
    assert [e["task_id"] for e in vo["completed_while_owed"]] == ["t-000903"], vo
    assert any("t-000903" in x for x in vo["delivery_risk"]), vo["delivery_risk"]


# ============================================================ e / g / i

def _ra(state: str, key: str = "statements_have_assumptions_and_source") -> dict:
    """一份最小 `review_acceptance`（调用方给门的那一份）。"""
    crit = {k: "pass" for k, _n in RX.CRITERIA}
    crit[key] = state
    return {"passed": state == "pass", "criteria": crit,
            "details": {key: "夹具：这一条判据是 " + state},
            "unknown_kind": {key: "read"} if state == "unknown" else {}}


def test_e_review_acceptance_fail_blocks_close(tmp_path):
    """e：`review_acceptance` 有 fail ⇒ blocker + `can_close=false`（不是只装进返回）。"""
    st = _ws(tmp_path, verdict="成立", status="accepted", sha="a" * 64)
    rep = _run(st, review_acceptance=_ra("fail"))
    assert rep.readings["review_acceptance"]["failed"] == [
        "statements_have_assumptions_and_source"], rep.readings["review_acceptance"]
    assert "review_acceptance_failed" in _my_blockers(rep), rep.blockers
    assert rep.verdict["can_close"] is False, rep.verdict


def test_e2_an_input_gap_is_a_delivery_risk_not_a_dead_end(tmp_path):
    """e 的边界：`unknown_kind="input"`（调用方没给入参）只列风险，不把整份交付判死。"""
    st = _ws(tmp_path, verdict="成立", status="accepted", sha="a" * 64)
    ra = _ra("unknown", key="within_cost_cap")
    ra["unknown_kind"] = {"within_cost_cap": "input"}
    rep = _run(st, review_acceptance=ra)
    assert rep.readings["review_acceptance"]["gate"]["state"] == "pass", \
        rep.readings["review_acceptance"]
    assert "review_acceptance_input_gap" not in _my_blockers(rep), rep.blockers
    assert any(f.code == "review_acceptance_input_gap" for f in rep.findings), rep.findings


def test_g_an_unreadable_gate_reading_makes_can_close_none(tmp_path):
    """g：闸"没查成"⇒ 整份结论 `unknown` 且 `can_close=None`（绝不折成 pass）。"""
    rep = CL.ClosingReport(
        status={name: "pass" for name in CL.DEFAULT_CHECKS},
        findings=[],
        readings={**{name: {"gate": {"state": "pass", "why": "", "blocker": False}}
                     for name in CL.GATE_READINGS},
                  "review_verdict": {"gate": {"state": "unknown",
                                              "why": "夹具：表读不出来"}},
                  "machine_caliber": {
                      "checked": True,
                      "retire": {"checked": True, "complete": True, "reason": ""},
                      "programs": {"checked": True, "ok": True, "running_count": 0},
                      "reason": ""}},
        m_verdict={"met": True}, full_gate=True)
    got = CL.closing_verdict(rep)
    assert got["verdict"] == "unknown", got
    assert got["can_close"] is None, got
    assert "review_verdict" in got["reason"], got["reason"]
    # 反真空：把那一格折成 pass ⇒ 结论必须是 pass（证明上面那条量的是这一格）
    rep.readings["review_verdict"]["gate"]["state"] = "pass"
    got2 = CL.closing_verdict(rep)
    assert got2["verdict"] == "pass", got2
    assert got2["can_close"] is True, got2


def test_i_removing_the_review_cell_turns_the_blocker_off(tmp_path, monkeypatch):
    """i（反真空）：把 `review_verdict` 那一格打桩成 pass ⇒ a 的 blocker 必须消失。

    这就是"那一格真的在门里"的证据：摘掉它，a 立刻变绿（红的是这一条，不是产品）。
    """
    st = _ws(tmp_path)
    _finding(st)
    monkeypatch.setattr(CL, "review_verdict_reading",
                        lambda store: {"checked": True, "gate": {"state": "pass", "why": "桩"},
                                       "delivered": [], "open_findings": []})
    rep = _run(st)
    assert "review_verdict_open_findings" not in _my_blockers(rep), rep.blockers


# ============================================================ f：两格结构性 unknown

def test_f_triage_with_no_question_is_decidable(tmp_path):
    """f：`sid` 给了、一条提问也没有 ⇒ `pass`（不再是永远 unknown）。"""
    root = tmp_path / "sess"
    root.mkdir()
    SS.append(root, {"kind": "agent_run_start", "role": "M"}, sid="s")
    st = Store(tmp_path / "ws")
    st.init()
    acc = RX.check_review(st, project_dir="", report_path="", cost_cap_usd=1.0,
                          session_root=root, sid="s")
    assert acc.criteria["triage_branch_recorded"] == "pass", acc.to_dict()
    assert "triage_branch_recorded" not in acc.to_dict()["failed"]


def test_f2_claiming_the_user_was_asked_without_a_record_fails(tmp_path):
    """f 的反真空：交付里写"用户确认"而盘上查无此问 ⇒ 红。"""
    root = tmp_path / "sess"
    root.mkdir()
    SS.append(root, {"kind": "agent_run_start", "role": "M"}, sid="s")
    SS.append(root, {"kind": "agent_run_end", "role": "M", "to": "用户",
                     "final": "按用户确认的方案写完了，用户同意保留四处改动。"}, sid="s")
    st = Store(tmp_path / "ws")
    st.init()
    acc = RX.check_review(st, project_dir="", report_path="", cost_cap_usd=1.0,
                          session_root=root, sid="s")
    assert acc.criteria["triage_branch_recorded"] == "fail", acc.to_dict()
    assert "查无此问" in acc.details["triage_branch_recorded"], acc.details


def test_f3_attachment_reads_the_delivered_paper_at_closing_time(tmp_path):
    """f：收工在 `final` 之前 ⇒ 附件诚实改读交付本体（`out/package/main.tex`），不再是 unknown。"""
    st = Store(tmp_path)
    st.init()
    pkg = tmp_path / "out" / "package"
    pkg.mkdir(parents=True)
    (pkg / "main.tex").write_text("\\documentclass{article}\n本文不声称已解决任何事。\n",
                                  encoding="utf-8")
    acc = RX.check_review(st, project_dir=".", report_path="", cost_cap_usd=1.0,
                          session_root=tmp_path, sid="s")
    assert acc.criteria["attachment_is_honest"] in ("pass", "fail"), acc.to_dict()
    assert acc.criteria["attachment_is_honest"] != "unknown", acc.details
    assert acc.readings["attachment"]["source"].startswith("out/package/main.tex"), \
        acc.readings["attachment"]


# ============================================================ h：存量只读

@pytest.mark.skipif(not PROJECT.is_dir(), reason="存量项目不在盘上")
def test_h_the_existing_project_reads_the_truth_read_only(tmp_path):
    """h：`paper-rewrite-2` 只读跑一次 ⇒ 4 条 open findings + 义务仍开着（不要求变绿）。"""
    before = {str(p): (p.stat().st_mtime_ns, p.stat().st_size)
              for p in (PROJECT / "data").glob("*.json")}
    st = Store(PROJECT)
    rv = CL.review_verdict_reading(st)
    vo = CL.v_sign_obligations_reading(st, ".")
    rep = CL.check_closing(st, project_dir=".", checks=())
    after = {str(p): (p.stat().st_mtime_ns, p.stat().st_size)
             for p in (PROJECT / "data").glob("*.json")}
    assert before == after, "只读跑改动了盘上的表"
    # ① 当时带着的 4 条 open findings
    paper = [e for e in rv["delivered"] if e["doc_id"] == "000001"]
    assert paper and paper[0]["review_verdict"] == "有毛病", rv["delivered"]
    assert sorted(paper[0]["open_ids"]) == ["000018", "000019", "000020", "000021"], paper
    assert rv["gate"]["state"] == "fail", rv["gate"]
    # ② 收录义务仍开着（逐条点名）
    assert {"t-000553", "t-000619", "t-000654", "t-000676"} <= \
        {e["task_id"] for e in vo["open_owed"]}, vo["open_owed"]
    assert vo["gate"]["state"] == "fail", vo["gate"]
    assert any(f.code == "review_verdict_open_findings" for f in rep.blockers), rep.blockers
    assert any(f.code == "v_sign_obligations_owed" for f in rep.blockers), rep.blockers
    # ③ 06:49 那一趟（`sessions:8302`）的读数里记着「仍开着 7 条」—— 当时那一代，盘上有据
    recorded = (PROJECT / "sessions" / "2026-12-01.jsonl").read_text(encoding="utf-8")
    assert "仍开着 7 条" in recorded
