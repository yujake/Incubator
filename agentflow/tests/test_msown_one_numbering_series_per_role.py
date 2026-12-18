# -*- coding: utf-8 -*-
"""一种角色一套稿号 + 一个实例只对自己产出的稿负责（MSOWN，2026-11-27）。

业主口径（逐字）：
- 「A 侧文献搜索入库汇报稿会落在工作区内 manuscripts 下 A 文件夹中且命名方式是 A 侧稿号；
   C 侧各种分析报告稿会落在 manuscripts 下 C 文件夹中且命名方式是 C 侧稿号。一种角色一套稿号」
- 「一个角色实例只对自己产出的稿负责，对别的实例产出的稿无写权」

判据只覆盖结构性的那几条（族与号源、落点、写权、受控拒、fs 手写面、旧盘读得通）；
"汇报稿写得好不好"不在这里判。
"""
from __future__ import annotations

import pathlib

import pytest

from agentflow.store import Store
from agentflow import manuscriptfamily as MF
from agentflow import manuscriptids as MI
from agentflow import manuscriptown as MO
from agentflow.agent_a import AgentA
from agentflow.agent_c._support import AnalysisReport


def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


def _seed_identity(st: Store, role: str, name: str) -> str:
    """给这一族造一个名册项并把调用挂在该 task 上；返回该实例的出生号（绝对编码）。"""
    from agentflow import conductor as CON
    from agentflow import identity as ID
    from agentflow import schema as S
    from agentflow import secretary as SEC

    parent, child = "t-000001", "t-000010"
    for task_id, task_role, par in ((parent, "D", None), (child, role, parent)):
        with st.tx("tasks", actor="test") as tx:
            tx.upsert("tasks", {
                "task_id": task_id, "role": task_role, "action": "",
                "called_by": "M" if par is None else "D",
                "parent_task_id": par, "depth": 1 if par is None else 2,
                "input_key": task_id, "status": "running", "outcome": None,
                "started_at": S.now_iso(), "ended_at": None, "detail": "跑着",
                "instance": ""})
    sec = SEC.Secretary("D", root=st.root, store=st)
    got = sec.roster_add(owner=parent, role=role, task_id=child, brief="x",
                         want_name=name)
    assert got.get("problem") == "", got
    code = str(ID.absolute_identity(st, role, task_id=child,
                                    instance=str(got.get("name") or ""))["instance_code"])
    assert code, "夹具自己的出生号都读不到 ⇒ 这一组判据接错了"
    return code


def test_a_reports_are_generated_into_their_own_folder_with_their_own_numbers(tmp_path):
    """① A 的汇报稿是产出链自动渲染的：落 manuscripts/A/a-report-<号>.md，号来自 A 自己的号源。

    2026-11-27（业主口径「A 的报告最终是自动生成的」）：A 没有"写汇报稿"的模型动作，
    落点与号都由 `litstage` 的产出链给；同一份委托重渲染沿用原号。
    """
    from agentflow import litstage as LS

    st = _ws(tmp_path)
    one = LS.report_path(st, "000007")
    again = LS.report_path(st, "000007")
    other = LS.report_path(st, "000008")
    assert one == again, (one, again)
    assert one.relative_to(st.root).as_posix().startswith("manuscripts/A/a-report-")
    assert one.name == "a-report-000000.md" and other.name == "a-report-000001.md", (one, other)
    assert LS.report_snapshot_path(st, "000007").name == "a-report-000000.submitted.md"
    # 报告正文是代码渲染的，且头里有委托号锚
    text = LS.report_markdown("000007", [{"slot": "1", "title": "x", "status": "qualified"}],
                              phase="final")
    assert LS.REPORT_REQUEST_LINE in text and "000007" in text
    # 号源独立：F 的号仍从 000000 起，不被 A 消耗
    assert MI.next_manuscript_id(st.root, family="f-proof") == "000000"


def test_c_analysis_reports_land_in_the_c_folder_with_c_numbers(tmp_path):
    """② C 的分析稿落在 manuscripts/C/，稿号是 c-analysis 族的号，report_id 仍是台账身份。"""
    from agentflow import conductor as CON

    st = _ws(tmp_path)
    code = _seed_identity(st, "C", "C1")
    rep = AnalysisReport(kind="proof_chain", summary="一次分析", markdown="# 正文", payload={"x": 1})
    with CON.calling_as("t-000010", "C", instance="C1"):
        info = rep.persist(st, actor="agent-C-C1")
    assert info["markdown_path"] == "manuscripts/C/c-analysis-000000.md", info
    text = (st.root / info["markdown_path"]).read_text(encoding="utf-8")
    # L2：稿头写实例级绝对编码（= 名册项出生号），不写 actor / 名册名。
    assert f"- 产出者：{code}" in text, text[:200]
    assert "- 产出者：agent-C-C1" not in text, text[:200]
    assert f"- 报告号：{info['report_id']}" in text, text[:200]
    rows = [dict(r) for r in st.rows("analysis_reports")]
    assert rows and rows[0]["markdown_path"] == info["markdown_path"]
    # `created_by` 的语义本轮不动（仍是 actor 展示格）。
    assert rows[0].get("created_by") == "agent-C-C1", rows[0]


def test_an_instance_may_not_write_another_instances_manuscript(tmp_path):
    """③ 写权：别人的实例产出的稿受控拒（A 的写口已删 ⇒ 用归属判据本体验）。"""
    st = _ws(tmp_path)
    rel = "manuscripts/A/a-report-000000.md"
    target = st.root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("# A1 的稿\n\n- 产出者：t-000010\n\n正文\n", encoding="utf-8")
    assert MO.write_refusal(st.root, rel, instance="t-000010")["allowed"] is True
    blocked = MO.write_refusal(st.root, rel, instance="t-000011")
    assert blocked["allowed"] is False
    assert blocked["code"] == MO.CODE_OWNED_BY_OTHER, blocked
    # 继承来的稿产出者是源工作区写法 ⇒ 任何当前实例的码都不是它 ⇒ 不可写。
    origin_label = "manuscripts/A/a-report-000008.md"
    (st.root / origin_label).write_text(
        "# 继承稿\n\n- 产出者：source-workspace:ws-source\n\n正文\n", encoding="utf-8")
    inherited = MO.write_refusal(st.root, origin_label, instance="t-000010")
    assert inherited["allowed"] is False, inherited
    assert inherited["code"] == MO.CODE_OWNED_BY_OTHER, inherited


def test_an_unattributed_manuscript_is_refused_not_assumed_writable(tmp_path):
    """④ 三态：稿上没有 `产出者` ⇒ 归属不明，写按受控拒（"查不出"不许读成"我能写"）。"""
    st = _ws(tmp_path)
    rel = "manuscripts/A/a-report-000009.md"
    target = st.root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("# 无产出者的旧稿\n", encoding="utf-8")
    verdict = MO.write_refusal(st.root, rel, instance="t-000010")
    assert verdict["allowed"] is False
    assert verdict["code"] == MO.CODE_OWNER_UNKNOWN, verdict


def test_hand_writing_the_two_families_through_fs_is_refused(tmp_path):
    """⑤ fs 手写面：两个族只许各自写口落（产出者本人也不是豁免）。

    A 的工具面没有 fs 写口（它只经 `own.write_report` 落稿），所以这条用有 fs 写口的角色验：
    F 手写 `manuscripts/A/a-report-*` / `manuscripts/C/c-analysis-*` 必须被保留表拒。
    """
    from agentflow.tools import build_for_role

    st = _ws(tmp_path)
    reg = build_for_role("F", store=st, workspace_root=st.root).registry
    for rel in ("manuscripts/A/a-report-000001.md",
                "manuscripts/C/c-analysis-000001.md"):
        got = reg.call("fs.write", {"path": rel, "content": "手写"}, role="F")
        assert got.ok is False, (rel, got.error)
        assert "框架渲染" in str(got.error) or "产出角色" in str(got.error), got.error


def test_legacy_work_c_reports_stay_readable(tmp_path):
    """⑥ 旧盘兼容：`work/C/<rid>-<kind>.md` 的行仍读得通（不搬数据、不报错）。"""
    st = _ws(tmp_path)
    legacy = st.root / "work" / "C"
    legacy.mkdir(parents=True, exist_ok=True)
    (legacy / "000000-proof_chain.md").write_text("# 旧报告\n", encoding="utf-8")
    with st.tx("analysis_reports", actor="agent-C", note="seed-legacy") as tx:
        tx.upsert("analysis_reports", {
            "report_id": "000000", "kind": "proof_chain", "request": "",
            "params": {}, "summary": "旧报告", "payload": {},
            "markdown_path": "work/C/000000-proof_chain.md",
            "created_at": "2026-11-01T00:00:00+08:00", "created_by": "agent-C"})
    rows = [dict(r) for r in st.rows("analysis_reports")]
    assert rows[0]["markdown_path"].startswith("work/C/")
    assert (st.root / rows[0]["markdown_path"]).is_file()


def test_the_ownership_gate_is_what_blocks_a_second_instance(tmp_path, monkeypatch):
    """反真空：把写权判据打桩成"一律允许" ⇒ 第二个实例也能写 ⇒ ③ 那条当场红。"""
    st = _ws(tmp_path)
    rel = "manuscripts/A/a-report-000000.md"
    target = st.root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("# A1 的稿\n\n- 产出者：t-000010\n\n正文\n", encoding="utf-8")
    assert MO.write_refusal(st.root, rel, instance="t-000011")["allowed"] is False

    real = MO.write_refusal
    monkeypatch.setattr(MO, "write_refusal",
                        lambda root, p, *, instance: {"allowed": True, "code": "", "why": "桩",
                                                      "checked": True, "owner": "", "rel": p})
    try:
        assert MO.write_refusal(st.root, rel, instance="t-000011")["allowed"] is True
    finally:
        monkeypatch.setattr(MO, "write_refusal", real)
    assert MO.write_refusal(st.root, rel, instance="t-000011")["allowed"] is False
