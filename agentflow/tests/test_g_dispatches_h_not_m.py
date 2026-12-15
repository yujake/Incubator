# -*- coding: utf-8 -*-
"""判据：G↔H 审稿环里派 H 的是 G，不是 M（2026-12-15 业主裁定）。

业主逐字：「注意，不是 M 派 H，而是 G 派 H，就像 M 不会亲自派 V 审产出侧稿一样」。

这一组守两件事（成对，真跑）：

- ① 正控：M 的成文任务仍写明「④送 H 审」，G 的教法仍写「改完稿必须送回 H 复审」；
  G 真的能 summon H：G 派 H → H.review → 现行论文正文的 sha 钉进
  `documents.reviewed_paper_sha256`。同型于 F 自己派 V，不是 M 代派。
- ② 负控：M 的教法里不再有「M 亲自 summon H 审论文」这种口径（渲染面与源文件两处核）；
  反真空 ③：把这几句改回旧口径，② 必须红。
"""
from __future__ import annotations

import types
from pathlib import Path

from agentflow import agent_loop as AL
from agentflow import agent_prompts as AP
from agentflow import capabilities as CAP
from agentflow import hreviews as HR
from agentflow import obligations as OBL
from agentflow.agent_h import AgentH
from agentflow.tools.conductor_tools import conductor_for, reset_cache

from test_h_review_loop_is_f_pair import _store
from test_scheduler import FakeG, _Recorder, _conductor

#: M 的旧教法（M 亲自去 summon H 审论文）——这三句是本组的负控指纹。
M_OLD_SUMMON_H = "在 `conductor.summon` 的 `task` 里写明审哪份稿、落点在哪"
M_OLD_NO_H_IN_RESEARCH = "、也**不要**派 H 审论文"
M_OLD_REVISE_DISPATCH = "改完稿就派 `H.verify_fixes`"

#: M 的新教法（H 由 G 自己派；M 只在派 G 的任务里写清送 H 审）。
M_NEW_G_DISPATCH = "由 G 在自己那趟里派 H（不要你派）"
M_NEW_G_SENDS_H = "论文由 G 自己送 H"
M_NEW_TASK_SAYS_SEND_H = "你只需在派 G 的任务里写清要送 H 审"


def m_policy_text() -> str:
    """M 的 policy 全文（真身：ROLE_BRIEFS，不经渲染）。"""
    return "\n".join(str(x) for x in AP.ROLE_BRIEFS["M"].policy)


def m_paper_review_problems(text: str) -> list[str]:
    """② 的读法：这段 M 教法里还有没有「M 亲自派 H 审论文」的诱导。

    空列表 = 负控干净（新教法在、旧教法不在）。
    """
    out: list[str] = []
    for label, needle in (
        ("研究阶段的审计锚点（不派 G）", "题面没说「整理成论文 / 交付论文 / 稿件」时**不要**派 G"),
        ("新教法：论文审稿由 G 自己送 H", M_NEW_G_SENDS_H),
        ("新教法：G 在自己那趟里派 H", M_NEW_G_DISPATCH),
        ("新教法：M 在派 G 的任务里写清送 H 审", M_NEW_TASK_SAYS_SEND_H),
        ("派 G 的成文任务四件里的 ④送 H 审", "④**送 H 审**"),
    ):
        if needle not in text:
            out.append(f"读不到 {label}：{needle!r}")
    for label, needle in (
        ("M 亲自 summon H 审论文", M_OLD_SUMMON_H),
        ("研究阶段「也**不要**派 H 审论文」", M_OLD_NO_H_IN_RESEARCH),
        ("改完稿由 M 自己去派 H", M_OLD_REVISE_DISPATCH),
    ):
        if needle in text:
            out.append(f"还在教 {label}：{needle!r}")
    return out


def test_1_the_g_assignment_still_sends_h_and_g_has_the_edge() -> None:
    """① 正控（教法）：M 只把「送 H 审」写进派 G 的任务；G→H 是真边。"""
    m_text = m_policy_text()
    assert "④**送 H 审**" in m_text, "M 的派 G 成文任务不再要求送 H 审"
    assert "把现行 `out/package/main.tex` 送 `H.review`" in m_text, m_text
    g_text = "\n".join(str(x) for x in AP.ROLE_BRIEFS["G"].policy)
    assert "改完稿必须送回 H 复审" in g_text, g_text
    assert "H" in CAP.ALLOWED_EDGES["G"], sorted(CAP.ALLOWED_EDGES["G"])
    assert "C" in CAP.ALLOWED_EDGES["G"] and "D" in CAP.ALLOWED_EDGES["G"], \
        sorted(CAP.ALLOWED_EDGES["G"])


def test_2_a_g_summon_h_review_pins_the_paper_sha(tmp_path: Path) -> None:
    """① 正控（真跑）：G 派 H → H.review → reviewed_paper_sha256 钉在现行正文上。"""
    st = _store(tmp_path, verdict="", pin=False, owner="t-000001")
    registry = {
        "G": ("object", FakeG(_Recorder())),
        "H": ("object", AgentH(st)),
    }
    cond = _conductor(st, registry=registry)
    g_task = cond.summon("G", "revise", {"doc_id": "0001"})
    assert g_task.outcome == "ok", g_task

    h_task = cond.summon("H", "review", {"doc_id": "0001"}, by="G",
                         parent_task_id=g_task.task_id, input_key="g-to-h")
    assert h_task.outcome == "ok", h_task
    row = next(dict(r) for r in st.rows("documents") if str(r.get("doc_id")) == "0001")
    current = str((HR.current_paper(st.root) or {}).get("sha256") or "")
    assert current, "盘上现行论文正文读不出 sha"
    assert str(row.get("reviewed_paper_sha256") or "") == current, row


def test_3_m_policy_no_longer_tells_m_to_summon_h() -> None:
    """② 负控：渲染前的 M policy 不再教 M 亲自派 H 审论文。"""
    problems = m_paper_review_problems(m_policy_text())
    assert problems == [], "M 的教法还在诱导 M 派 H：\n  - " + "\n  - ".join(problems)


def test_4_the_shared_paper_section_puts_g_in_charge_of_h() -> None:
    """②（共用论文段）：M 读到的论文段不写「M 派 H 审正文时」，写 G 派 H、M 不亲自派。"""
    assert "M 派 H 审正文时" not in AP.PAPER_PACK, AP.PAPER_PACK
    assert "论文这侧由 G 在自己那趟里派 H（M 不亲自派 H 审论文）" in AP.PAPER_PACK
    # M 的整份渲染面（含共用段）也不该再出现旧教法
    assert "M 派 H 审正文时" not in m_policy_text()
    # 反真空的一端：共用段被改成旧句就必红
    doctored = AP.PAPER_PACK.replace(
        "论文这侧由 G 在自己那趟里派 H（M 不亲自派 H 审论文）",
        "M 派 H 审正文时")
    assert doctored != AP.PAPER_PACK
    assert "M 派 H 审正文时" in doctored


def test_5_the_source_file_has_no_m_dispatches_h_teaching() -> None:
    """② 负控（源文件 grep）：specs/m.py 里那三句旧教法都不在，新三句都在。"""
    path = Path(__file__).resolve().parents[1] / "src" / "agentflow" / "specs" / "m.py"
    source = path.read_text(encoding="utf-8")
    for label, needle in (
        ("M 亲自 summon H", M_OLD_SUMMON_H),
        ("研究阶段也不要派 H 审论文", M_OLD_NO_H_IN_RESEARCH),
        ("改完稿就由 M 派 H", M_OLD_REVISE_DISPATCH),
    ):
        assert needle not in source, f"specs/m.py 里还留着旧教法（{label}）：{needle!r}"
    for label, needle in (
        ("论文审稿由 G 自己送 H", M_NEW_G_SENDS_H),
        ("由 G 在自己那趟里派 H（不要你派）", M_NEW_G_DISPATCH),
        ("M 在派 G 的任务里写清送 H 审", M_NEW_TASK_SAYS_SEND_H),
    ):
        assert needle in source, f"specs/m.py 里读不到新教法（{label}）：{needle!r}"


def test_6_reverting_the_teaching_to_m_summons_h_turns_the_negative_red() -> None:
    """③ 反真空：把三处教法逐条改回旧口径 ⇒ ② 的读法必须红（每一处都单独红）。"""
    base = m_policy_text()
    assert m_paper_review_problems(base) == [], "夹具有问题：基线就红"

    reverted = base.replace(
        "由 G 在自己那趟里派 H（不要你派）；你只需在派 G 的任务里写清要送 H 审、"
        "审哪份稿（`doc_id` 与正文落点）",
        "在 `conductor.summon` 的 `task` 里写明审哪份稿、落点在哪（`doc_id` 与正文落点）")
    assert reverted != base, "反真空那一刀没打中 407 的旧教法"
    assert m_paper_review_problems(reverted), "改回 M 亲自 summon H 之后 ② 仍然绿"

    reverted2 = base.replace("（论文由 G 自己送 H）", "、也**不要**派 H 审论文")
    assert reverted2 != base, "反真空那一刀没打中 274 的旧教法"
    assert m_paper_review_problems(reverted2), "改回「研究阶段也不要派 H 审论文」之后 ② 仍然绿"

    reverted3 = base.replace("改完稿由产出方自己派", "改完稿就派")
    assert reverted3 != base, "反真空那一刀没打中 625 的旧教法"
    assert m_paper_review_problems(reverted3), "改回「M 改完稿就派 H」之后 ② 仍然绿"


def test_7_only_g_is_gated_and_h_obligations_go_to_g(tmp_path: Path) -> None:
    """接线：H 审校门只挂 G；h-resubmit 义务与 h-review 通知的收件角色都是 G。"""
    st = _store(tmp_path, verdict="", pin=False, owner="")
    reset_cache()
    try:
        conductor_for(st)
        loop_m = types.SimpleNamespace(role="M", store=st, my_task_id="t-000001",
                                       workspace_root=str(st.root), instance="")
        gate_m = AL.AgentLoop._h_review_wait_gate_reading(loop_m)
        assert gate_m["applicable"] is False, gate_m
        assert "不是 G" in str(gate_m.get("reason") or ""), gate_m

        loop_g = types.SimpleNamespace(role="G", store=st, my_task_id="t-000001",
                                       workspace_root=str(st.root), instance="")
        gate_g = AL.AgentLoop._h_review_wait_gate_reading(loop_g)
        assert gate_g["applicable"] is True and gate_g["complete"] is False, gate_g

        sha = str((HR.current_paper(st.root) or {}).get("sha256") or "")
        got = OBL.record_h_verdict(st, doc_id="0001", verdict="有毛病",
                                   paper_sha256=sha, round_no=1, open_findings=1)
        rows = [dict(r) for r in st.rows("tasks")]
        obligation = next((r for r in rows
                           if str(r.get("input_key")) == f"h-resubmit@0001@{sha}"), None)
        assert obligation is not None and str(obligation.get("role")) == "G", obligation
        notice = next((r for r in rows
                       if str(r.get("input_key") or "").startswith("h-review@0001@")), None)
        assert notice is not None and str(notice.get("role")) == "G", notice
        assert str((got.get("delivery") or {}).get("state") or "") == "dispatched", got
    finally:
        reset_cache()
