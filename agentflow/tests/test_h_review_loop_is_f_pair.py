# -*- coding: utf-8 -*-
"""G↔H 的论文审稿环与 F↔V 同型：五条成对判据（2026-12-15 业主裁定）。

| # | 判什么 | 反真空 / 负控 |
|---|---|---|
| ① | 交付的 paper 行 `review_verdict=""` 且无当前版 H 审校记录 ⇒ 收工门该格 fail/blocker | ④ 把「空串不算 fail」改回去 ⇒ ① 红 |
| ② | H 审过当前版（判词钉的论文正文 sha == 现行 `main.tex` 的 sha）⇒ pass；改正文 ⇒ 旧判词失效 | 改一个字节 ⇒ 回到 stale |
| ③ | 有 open finding ⇒ 仍 fail（原行为） | —— |
| ⑤ | H 判「有毛病」⇒ 开 `h-resubmit@` 义务；G 复送且 H 判「成立」⇒ 自动收口 | ack 不关、只改稿不送审不关 |
"""
from __future__ import annotations

import types

from conftest import TS, sync_counters, write_paper

from agentflow import agent_loop as AL
from agentflow import closing as CL
from agentflow import hreviews as HR
from agentflow import obligations as OBL
from agentflow import schema as S
from agentflow.store import Store


def _claim() -> dict:
    return {"claim_id": "c1", "text": "定理 1 已证", "citations": ["stmt:000777"],
            "evidence_kind": "proof", "section": "§2"}


def _store(tmp_path, *, verdict: str = "", pin: bool = True,
           owner: str = "") -> Store:
    from agentflow import signatures as SIG

    root = tmp_path / "ws"
    st = Store(root)
    st.init()
    write_paper(st)
    sha = str((HR.current_paper(st.root) or {}).get("sha256") or "")
    row = S.Document(
        doc_id="0001", kind="paper", title="一篇论文", status="draft",
        claims=[_claim()], review_rounds=1 if verdict else 0,
        review_verdict=verdict,
        reviewed_at=TS if verdict else "", reviewed_by="agent-H" if verdict else "",
        reviewed_paper_sha256=sha if (verdict and pin) else "",
        reviewed_paper_path="out/package/main.tex" if (verdict and pin) else "",
        content_sha256=SIG.content_sha256_of({"kind": "paper", "title": "一篇论文",
                                              "sections": [], "claims": [_claim()],
                                              "open_problems": []}),
        created_at=TS, owner_task=owner,
    )
    row.validate()
    with st.tx("documents", actor="test") as tx:
        tx.upsert("documents", row.to_dict())
    sync_counters(st)
    return st


def _open_finding(st: Store) -> None:
    row = S.ReviewFinding(
        finding_id="000777", doc_id="0001", kind="unsupported_claim", level="error",
        target="section:2 (main.tex:1)", evidence="main.tex:1", message="这一条没引用",
        round=1, status="open", created_at=TS)
    with st.tx("review_findings", actor="test") as tx:
        tx.upsert("review_findings", row.to_dict())


def test_1_an_unreviewed_paper_is_a_blocker_not_a_pass(tmp_path):
    """① 正控：交付的 paper 行空判词、无当前版 H 审校记录 ⇒ fail/blocker。"""
    st = _store(tmp_path, verdict="")
    rv = CL.review_verdict_reading(st)
    assert rv["gate"]["state"] == "fail", rv["gate"]
    assert rv["gate"]["blocker"] is True, rv["gate"]
    assert rv["gate"]["code"] == "review_verdict_unreviewed", rv["gate"]
    assert [e["doc_id"] for e in rv["unreviewed"]] == ["0001"], rv["unreviewed"]
    assert rv["delivered"][0]["review_state"] == "unreviewed", rv["delivered"]
    rep = CL.check_closing(st, project_dir=".", checks=())
    assert any(f.code == "review_verdict_unreviewed" for f in rep.blockers), rep.blockers


def test_2_a_current_review_passes_and_editing_the_body_invalidates_it(tmp_path):
    """② 成对：H 判词钉住现行正文 ⇒ pass；正文改一个字节 ⇒ 旧判词失效（回到未审/待复审）。"""
    st = _store(tmp_path, verdict="成立", pin=True)
    rv = CL.review_verdict_reading(st)
    assert rv["gate"]["state"] == "pass", rv["gate"]
    assert rv["delivered"][0]["review_state"] == "current", rv["delivered"]

    p = st.root / "out" / "package" / "main.tex"
    p.write_bytes(p.read_bytes() + b"\n% G edited the paper body\n")
    rv2 = CL.review_verdict_reading(st)
    assert rv2["gate"]["state"] == "fail", rv2["gate"]
    assert rv2["gate"]["code"] == "review_verdict_unreviewed", rv2["gate"]
    assert rv2["delivered"][0]["review_state"] == "stale", rv2["delivered"]
    assert rv2["delivered"][0]["reviewed_paper_sha256"] != \
        rv2["delivered"][0]["current_paper_sha256"]


def test_2b_h_review_writes_the_reviewed_paper_sha(tmp_path):
    """H 的审校入口把被审论文正文 sha 落到持久字段（改正文才能让旧判词失效）。"""
    from agentflow.tools import review_tools as RV

    st = _store(tmp_path, verdict="")
    out = RV.review_document(st, "0001", dependencies=[], actor="agent-H")
    assert out.get("checked") is True, out
    row = next(dict(r) for r in st.rows("documents") if r["doc_id"] == "0001")
    current = str((HR.current_paper(st.root) or {}).get("sha256") or "")
    assert row.get("reviewed_paper_sha256") == current, row.get("reviewed_paper_sha256")
    assert row.get("reviewed_paper_path") == "out/package/main.tex", row.get("reviewed_paper_path")
    ledger = HR.read_rounds(st.root)
    assert ledger["checked"] is True, ledger
    assert any(int(r.get("round") or 0) == int(out.get("round") or 0)
               and r.get("paper_sha256") == current for r in ledger["rows"]), ledger


def test_3_an_open_finding_still_fails(tmp_path):
    """③ 负控：有 open finding ⇒ 仍 fail（原行为，不被新分支改坏）。"""
    st = _store(tmp_path, verdict="有毛病", pin=True)
    _open_finding(st)
    rv = CL.review_verdict_reading(st)
    assert rv["gate"]["state"] == "fail", rv["gate"]
    assert rv["gate"]["code"] == "review_verdict_open_findings", rv["gate"]
    assert rv["open_findings"], rv


def test_4_reverting_empty_to_pass_turns_criterion_1_green(tmp_path, monkeypatch):
    """④ 反真空：把「空串不算 fail」改回去（判词读成现行）⇒ ① 的 blocker 必须消失。"""
    st = _store(tmp_path, verdict="")
    monkeypatch.setattr(
        HR, "review_standing",
        lambda store, row, root="": {
            "state": "current", "checked": True, "raw": "", "verdict": "",
            "reviewed_paper_sha256": "", "current_paper_sha256": "", "unpinned": True,
            "reason": "探针：把空判词读成现行版（旧行为）"})
    rv = CL.review_verdict_reading(st)
    assert rv["gate"]["state"] == "pass", rv["gate"]
    assert not rv["unreviewed"], rv["unreviewed"]


def test_5_h_defect_opens_obligation_and_clean_review_closes_it(tmp_path):
    """⑤ H 判「有毛病」⇒ 开 `h-resubmit@`；G 复送（同一 doc 新版）且 H 判「成立」⇒ 自动收口。"""
    from agentflow.tools.conductor_tools import conductor_for, reset_cache

    reset_cache()
    st = _store(tmp_path, verdict="", pin=False)
    conductor_for(st)
    sha1 = str((HR.current_paper(st.root) or {}).get("sha256") or "")
    opened = OBL.record_h_verdict(st, doc_id="0001", verdict="有毛病",
                                  paper_sha256=sha1, round_no=1, open_findings=1)
    assert opened.get("state") == "opened", opened
    item_id = str(opened.get("item_id") or "")
    board = [dict(r) for r in st.rows("tasks")]
    item = next(r for r in board if str(r.get("task_id")) == item_id)
    assert str(item.get("input_key")) == f"h-resubmit@0001@{sha1}", item

    # G 改了正文但还没送 H：旧义务仍开着（只改稿不关）
    p = st.root / "out" / "package" / "main.tex"
    p.write_bytes(p.read_bytes() + b"\n% G revised body\n")
    sha2 = str((HR.current_paper(st.root) or {}).get("sha256") or "")
    assert sha2 != sha1
    still = next(dict(r) for r in st.rows("tasks") if str(r.get("task_id")) == item_id)
    assert str(still.get("item_state")) != "done", still

    # H 对现行版判「成立」⇒ 义务凭证据自动收口（completed，不是 acked）
    closed = OBL.record_h_verdict(st, doc_id="0001", verdict="成立",
                                  paper_sha256=sha2, round_no=2)
    assert item_id in [str(x) for x in (closed.get("closed") or [])], closed
    done = next(dict(r) for r in st.rows("tasks") if str(r.get("task_id")) == item_id)
    assert str(done.get("item_state")) == "done", done
    assert str(done.get("item_close")) == "completed", done


def test_6_g_final_is_refused_until_h_reviews_the_current_paper(tmp_path):
    """G 的 final 门（照 `_v_wait_gate_reading` 形状）：未审当前版 ⇒ 受控拒，点名 doc 与送 H 审。"""
    st = _store(tmp_path, verdict="", owner="t-000001")
    loop = types.SimpleNamespace(role="G", store=st, my_task_id="t-000001",
                                 workspace_root=str(st.root), instance="")
    gate = AL.AgentLoop._h_review_wait_gate_reading(loop)
    assert gate["applicable"] is True, gate
    assert gate["complete"] is False, gate
    assert gate["code"] == "h_review_required", gate
    assert "0001" in gate["why"] and "H" in gate["why"] and "final" in gate["why"], gate
    assert "H.review" in gate["how_to_fix"], gate

    # H 对当前版给判词（哪怕是「有毛病」）⇒ 这一道放行；「有毛病 + open」由收工门拦。
    sha = str((HR.current_paper(st.root) or {}).get("sha256") or "")
    with st.tx("documents", actor="test") as tx:
        row = dict(tx.rows("documents")[0])
        row["review_verdict"] = "有毛病"
        row["reviewed_at"] = TS
        row["reviewed_by"] = "agent-H"
        row["reviewed_paper_sha256"] = sha
        row["reviewed_paper_path"] = "out/package/main.tex"
        tx.upsert("documents", row)
    gate2 = AL.AgentLoop._h_review_wait_gate_reading(loop)
    assert gate2["complete"] is True, gate2


def test_7_the_h_verdict_is_delivered_to_g_as_a_notice(tmp_path):
    """P2：H 的判词自动送达 G（板项 notice，同型于 V 的 v-review 送达），与 h-resubmit 义务分开。"""
    from agentflow.tools.conductor_tools import conductor_for, reset_cache

    reset_cache()
    st = _store(tmp_path, verdict="", pin=False)
    conductor_for(st)
    sha = str((HR.current_paper(st.root) or {}).get("sha256") or "")
    got = OBL.record_h_verdict(st, doc_id="0001", verdict="有毛病",
                               paper_sha256=sha, round_no=1, open_findings=1)
    delivery = dict(got.get("delivery") or {})
    assert delivery.get("state") == "dispatched", delivery
    notice_id = str(delivery.get("item_id") or "")
    row = next(dict(r) for r in st.rows("tasks") if str(r.get("task_id")) == notice_id)
    assert str(row.get("input_key") or "").startswith("h-review@0001@"), row
    assert str(row.get("expects") or "") == "ack", row
    assert "有毛病" in str(row.get("detail") or ""), row


def test_8_the_m_brief_names_the_h_review_loop_and_the_two_acceptance_rows():
    """P2 / 流程层：M 的写论文 brief 明写「送 H 审」，验收表声明 reviewed_current_rows / review_files。"""
    from agentflow import agent_prompts as AP

    policy = "\n".join(str(x) for x in (AP.ROLE_BRIEFS["M"].policy or ()))
    assert "送 H 审" in policy, policy
    assert "reviewed_current_rows" in policy and "review_files" in policy, policy


def test_9_reviewed_current_rows_counts_an_unreviewed_paper_in_the_denominator(tmp_path):
    """P0 的另一半：draft / 0 轮 / 无 finding 的交付 paper 也进分母并点名未审。"""
    st = _store(tmp_path, verdict="")
    got, detail = CL._leg_reading(st, "reviewed_current_rows", st.root)
    assert got == 0, detail
    assert "0001" in detail["claimed_ids"], detail
    assert [x["doc_id"] for x in detail["paper_review_unreviewed"]] == ["0001"], detail
