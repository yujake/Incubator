# -*- coding: utf-8 -*-
"""判据：产物台账每一族的写口都带「产出实例的出生号」，拿不到的族写明为什么。

## 这一组补的是什么

`ARTIFACTS.jsonl` 的 `instance_code` 是归属判定的唯一键（名册项出生号，
`identity.INSTANCE_CODE_SOURCE`）。2026-12-10 读侧修好四态之后，真机
`projects/my-research-2` 仍有 132 / 149 行是空串 —— 写侧没带身份。这一组逐族钉：

| 族 | 写口 | 这一组要的回答 |
|---|---|---|
| `task-result` | `conductor.finish`（`_write_task_digest` 之后） | 新行带码 |
| `status-report` / `status-report-readout` | `statusreport.write_status_report` | 框架级：空 + `instance_why`（设计如此） |
| `note` | `agent_loop.write_note` | 有 store / 台账号 ⇒ 带码；直调无 store ⇒ 空 + 理由 |
| `b-proof-manuscript` | `bmanuscript.land_rewrite` → `commit_manuscript` | 带码 |
| `e-proof-manuscript` / `e-num-manuscript` | `exhaustionreport.land_manuscript` / `land_numeric_manuscript` | 带码 |
| `experiment-log` | `agent_e.run_experiment` 的原始输出写口 | 带码 |
| `experiment-report` | `exhaustionreport.land_report` | 带码 |
| `analysis-report-gaps` / `analysis-report-proof_chain` | `agent_c.AnalysisReport.persist` | 带码 |
| `document-note` | `doc_tools.register_markdown_artifact` | 带码 |
| `research-report` | `agent_d.write_report` | 带码 |

## 成对

- 正控（a）：每个能拿到实例的族，新行的 `instance_code` 等于该实例的名册项出生号，
  且不等于名册名、也不等于这一趟的 `task_id`（本夹具里恰好同号的地方用
  `identity.absolute_identity` 现算，不用常量）。
- 拿不到的族（b）：`instance_code` 为空、`instance_why` 非空 —— 不许拿 `task_id` /
  名册名顶。
- 反真空（c）：把同一族（b-proof）的补码参数摘掉（不传 store / instance_code）⇒
  那一行必须重新变成空码。它证明 a 的绿压在这一步，不是压别的什么。
- 反真空（d）：把 `identity.resolve_identity` 打桩成"永远没有实例码" ⇒
  task-result 那一族也必须变空（证明码来自身份读口，不是来自某个常量）。
"""

from __future__ import annotations

import pathlib
import sys

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import artifacts as A
from agentflow import conductor as CON
from agentflow import identity as ID
from agentflow import policy as P
from agentflow import proofregistry as PR
from agentflow import schema as S
from agentflow import secretary as SEC
from agentflow.agent_c._support import AnalysisReport
from agentflow.agent_d import AgentD
from agentflow.agent_e import AgentE
from agentflow.agent_loop import write_note
from agentflow.bmanuscript import land_rewrite as b_land_rewrite
from agentflow.exhaustionreport import (land_manuscript, land_numeric_manuscript,
                                        land_report)
from agentflow.statusreport import write_status_report
from agentflow.store import Store
from agentflow.tools import doc_tools as DT

PROPOSITION = "设 n≥3，则 c(G) ≤ 1。"
PROOF_TEXT = "由归纳法可得。"
PARENT = "t-000001"
CHILD = "t-000010"
SCRIPT = """\
import json
print("hello")
print("REPRO_RESULT: " + json.dumps({"result": "supports", "evidence_kind": "cross_check",
                                     "observations": {"checked": 3}}))
"""


def _task(st: Store, task_id: str, role: str, parent: str | None, instance: str = "") -> None:
    with st.tx("tasks", actor="test") as tx:
        tx.upsert("tasks", {
            "task_id": task_id, "role": role, "action": "",
            "called_by": "M" if parent is None else "D",
            "parent_task_id": parent, "depth": 1 if parent is None else 2,
            "input_key": task_id, "status": "running", "outcome": None,
            "started_at": S.now_iso(), "ended_at": None, "detail": "跑着",
            "instance": instance,
        })


def _setup(tmp_path: pathlib.Path, role: str, name: str) -> tuple[Store, pathlib.Path, str]:
    """建工作区 + 父/子任务行 + 父名册项；返回 `(store, root, 这一实例的出生号)`。"""
    root = tmp_path / "ws"
    st = Store(root)
    st.init()
    _task(st, PARENT, "D", None)
    _task(st, CHILD, role, PARENT)
    sec = SEC.Secretary("D", root=st.root, store=st)
    got = sec.roster_add(owner=PARENT, role=role, task_id=CHILD, brief="x",
                         want_name=name)
    assert got.get("problem") == "", got
    code = str(ID.absolute_identity(st, role, task_id=CHILD,
                                    instance=str(got.get("name") or ""))["instance_code"])
    assert code, "夹具自己的出生号都读不到 ⇒ 这一组判据接错了"
    return st, root, code


def _last(root: pathlib.Path, rel: str) -> dict:
    rows = [dict(r) for r in A.read_ledger(root)[0] if str(r.get("path") or "") == rel]
    assert rows, f"{rel} 没有进产物台账（unowned）"
    return rows[-1]


# ---------------------------------------------------------------- 各族 runner

def _run_task_result(tmp_path: pathlib.Path) -> tuple[pathlib.Path, str, str]:
    st, root, code = _setup(tmp_path, "F", "F1")
    cond = CON.Conductor(
        st, policy=P.Policy(max_concurrency=2, max_direct_children=3,
                            max_tasks_per_run=10, wall_clock_sec=60),
        registry={}, backend="local")
    with CON.calling_as(CHILD, "F", instance="F1"):
        cond.finish(CHILD, status="done", outcome="ok", detail="x",
                    payload={"ok": True})
    return root, f"out/tasks/{CHILD}.json", code


def _run_status_report(tmp_path: pathlib.Path) -> tuple[pathlib.Path, str, str]:
    st, root, _code = _setup(tmp_path, "F", "F1")
    _report, md, _js = write_status_report(st, root, stamp="20260101-0000")
    return root, md.relative_to(root).as_posix(), ""


def _run_note(tmp_path: pathlib.Path) -> tuple[pathlib.Path, str, str]:
    st, root, code = _setup(tmp_path, "F", "F1")
    path, problem = write_note(root, "F", "第 1 条判断", store=st,
                               task_id=CHILD, instance="F1")
    assert not problem, problem
    return root, f"notes/{pathlib.Path(path).name}", code


def _run_b_proof(tmp_path: pathlib.Path) -> tuple[pathlib.Path, str, str]:
    st, root, code = _setup(tmp_path, "B", "B1")
    got = b_land_rewrite(
        root, statement_id="", statement_full=PROPOSITION, proof_text=PROOF_TEXT,
        manuscript_id="000001", producer="agent-B-B1", instance="B1",
        task_id=CHILD, instance_code=code, store=st)
    assert got.get("ok"), got
    return root, str(got.get("path") or ""), code


def _run_e_proof(tmp_path: pathlib.Path) -> tuple[pathlib.Path, str, str]:
    st, root, code = _setup(tmp_path, "E", "E1")
    got = land_manuscript(
        root, experiment_id="000000", claim=PROPOSITION, claim_key="k",
        script_path="code/x.py", design="d", enumeration="e", result="supports",
        evidence_kind="proof", owner="agent-E-E1", task_id=CHILD, instance="E1",
        instance_code=code, store=st,
        form_reading={"checked": True, "well_formed": True})
    assert got.get("ok"), got
    return root, str(got.get("path") or ""), code


def _run_e_num(tmp_path: pathlib.Path) -> tuple[pathlib.Path, str, str]:
    st, root, code = _setup(tmp_path, "E", "E1")
    got = land_numeric_manuscript(
        root, experiment_id="000001", claim=PROPOSITION, claim_key="k",
        script_path="code/x.py", method="numeric", params={}, observations={},
        result="supports", exit_code=0, runtime_sec=1.0,
        evidence_kind="cross_check", owner="agent-E-E1", task_id=CHILD,
        instance="E1", instance_code=code, store=st,
        form_reading={"checked": True, "well_formed": True})
    assert got.get("ok"), got
    return root, str(got.get("path") or ""), code


def _run_experiment_log(tmp_path: pathlib.Path) -> tuple[pathlib.Path, str, str]:
    st, root, code = _setup(tmp_path, "E", "E1")
    (root / "code").mkdir(parents=True, exist_ok=True)
    (root / "code" / "probe.py").write_text(SCRIPT, encoding="utf-8", newline="\n")
    with CON.calling_as(CHILD, "E", instance="E1"):
        agent = AgentE(st, workspace_root=root, actor="agent-E-E1",
                       config={"max_downloads_per_request": 1})
        agent.run_experiment("原始输出要带出生号", "KEY-INSTANCE-CODE", "code/probe.py")
    eid = str(st.rows("experiments")[-1]["experiment_id"])
    return root, f"out/exp-logs/exp-{eid}.log", code


def _run_experiment_report(tmp_path: pathlib.Path) -> tuple[pathlib.Path, str, str]:
    st, root, code = _setup(tmp_path, "E", "E1")
    got = land_report(
        root, experiment_id="000000", claim=PROPOSITION, claim_key="k",
        script_path="code/x.py", design="d", enumeration="e", result="supports",
        evidence_kind="proof", instance="E1", instance_code=code, store=st,
        task_id=CHILD)
    assert got.get("ok"), got
    return root, str(got.get("path") or ""), code


def _run_analysis(tmp_path: pathlib.Path, kind: str) -> tuple[pathlib.Path, str, str]:
    st, root, code = _setup(tmp_path, "C", "C1")
    report = AnalysisReport(kind=kind, request="r", summary="s", payload={},
                            markdown="# 报告\n\n正文\n")
    with CON.calling_as(CHILD, "C", instance="C1"):
        got = report.persist(st, actor="agent-C-C1")
    return root, str(got.get("markdown_path") or ""), code


def _run_document_note(tmp_path: pathlib.Path) -> tuple[pathlib.Path, str, str]:
    st, root, code = _setup(tmp_path, "G", "G1")
    rel = "work/G/doc.md"
    target = root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("# 文档\n", encoding="utf-8", newline="\n")
    entry, problem = DT.register_markdown_artifact(
        root, rel=rel, doc_kind="note", producer="agent-G-G1",
        store=st, role="G", task_id=CHILD, instance_code=code)
    assert not problem, problem
    return root, rel, code


def _run_research_report(tmp_path: pathlib.Path) -> tuple[pathlib.Path, str, str]:
    st, root, code = _setup(tmp_path, "D", "D1")
    with CON.calling_as(CHILD, "D", instance="D1"):
        agent = AgentD(st, actor="agent-D-D1")
        out = pathlib.Path(agent.write_report())
    return root, out.relative_to(root).as_posix(), code


RUNNERS = {
    "task-result": _run_task_result,
    "note": _run_note,
    "b-proof-manuscript": _run_b_proof,
    "e-proof-manuscript": _run_e_proof,
    "e-num-manuscript": _run_e_num,
    "experiment-log": _run_experiment_log,
    "experiment-report": _run_experiment_report,
    "analysis-report-gaps": lambda p: _run_analysis(p, "gaps"),
    "analysis-report-proof_chain": lambda p: _run_analysis(p, "proof_chain"),
    "document-note": _run_document_note,
    "research-report": _run_research_report,
}


# ---------------------------------------------------------------- a：正控（逐族）

@pytest.mark.parametrize("family", sorted(RUNNERS))
def test_a_each_instance_bearing_family_writes_its_birth_code(
        family: str, tmp_path: pathlib.Path) -> None:
    """每一族的新行都带码，且码 = 名册项出生号（不是名册名、不是这一趟台账号的巧合）。"""
    root, rel, code = RUNNERS[family](tmp_path)
    row = _last(root, rel)
    assert row["kind"] == family, row
    assert row["instance_code"] == code, row
    assert row["instance"] == code, row               # 兼容格与身份同值
    assert row["roster_name"] not in ("", row["instance_code"]), row
    assert row["instance_why"] == "", row
    # `instance_code` 不是名册名（同名字不同实例时靠码分开；名册名只在展示格）。
    assert row["instance_code"] != row["roster_name"], row
    # `task_id` 是记录格：同一实例跨 summon 时它会变，但这里至少断言它没被当身份。
    assert row["task_id"] == CHILD, row


# ---------------------------------------------------------------- a2：稿件头写实例码

def test_a2_f_and_b_proof_headers_carry_the_instance_code(tmp_path):
    """L2：F / B 证明稿稿头 `- 产出者：` = 实例级绝对编码（不是 actor / 名册名）。"""
    for role in ("F", "B"):
        st, root, code = _setup(tmp_path / role, role, f"{role}1")
        got = PR.register_or_rewrite(
            root, family=role, label="夹具", proposition=PROPOSITION,
            proof_text=PROOF_TEXT, manuscript_id="000001",
            author=f"agent-{role}-{role}1", task_id=CHILD, instance=f"{role}1",
            instance_code=code, store=st)
        assert got.get("ok") is True, got
        rel = str(got.get("manuscript_path") or "")
        text = (root / rel).read_text(encoding="utf-8")
        assert f"- 产出者：{code}" in text, text[:500]
        assert "- 产出者：agent-" not in text, text[:500]
        # `author` 语义没变：ARTIFACTS.producer 仍是 actor 展示格，instance_code 是码。
        row = _last(root, rel)
        assert row["producer"] == f"agent-{role}-{role}1", row
        assert row["instance_code"] == code, row


def test_a3_analysis_and_research_headers_carry_the_instance_code(tmp_path):
    """L2：C 分析稿 / D 研究稿的稿头 `- 产出者：` 也写实例级绝对编码。"""
    root, rel, code = _run_analysis(tmp_path / "c", "gaps")
    text = (root / rel).read_text(encoding="utf-8")
    assert f"- 产出者：{code}" in text, text[:500]
    assert "- 产出者：agent-" not in text, text[:500]
    # `created_by` 的语义本轮不动（仍是 actor 展示格）。
    from agentflow.store import Store

    rows = [dict(r) for r in Store(root).rows("analysis_reports")]
    assert rows and rows[0].get("created_by") == "agent-C-C1", rows[:1]

    root2, rel2, code2 = _run_research_report(tmp_path / "d")
    text2 = (root2 / rel2).read_text(encoding="utf-8")
    head2 = text2.split("## 0.", 1)[0]
    assert f"- 产出者：{code2}" in head2, head2[:500]
    assert "- 产出者：agent-" not in head2, head2[:500]


def test_a4_no_identity_code_means_no_producer_line_for_c_and_d(tmp_path):
    """L2 反真空：拿不到实例码时稿头不写 `产出者`，绝不回退 `agent-C` / `agent-D`。"""
    from agentflow.agent_c._support import AnalysisReport as _AR
    from agentflow.agent_d import AgentD as _AD
    from agentflow.store import Store

    st_c = Store(tmp_path / "c" / "ws")
    st_c.init()
    info = _AR(kind="proof_chain", summary="s", payload={},
               markdown="# 正文").persist(st_c, actor="agent-C-C1")
    head_c = (st_c.root / info["markdown_path"]).read_text(
        encoding="utf-8").split("# 正文", 1)[0]
    assert "- 产出者：" not in head_c, head_c
    assert "agent-C-C1" not in head_c, head_c

    st_d = Store(tmp_path / "d" / "ws")
    st_d.init()
    written = pathlib.Path(_AD(st_d).write_report()).read_text(encoding="utf-8")
    head_d = written.split("## 0.", 1)[0]
    assert "- 产出者：" not in head_d, head_d[:500]
    assert "- 产出者：agent-D" not in head_d, head_d[:500]


# ---------------------------------------------------------------- b：框架级 = 设计如此

def test_b_framework_status_report_stays_empty_and_says_why(
        tmp_path: pathlib.Path) -> None:
    """框架级状态报告没有实例上下文 ⇒ 两份新行都是空码 + 一句 `instance_why`。"""
    st, root, _code = _setup(tmp_path, "F", "F1")
    _report, md, js = write_status_report(st, root, stamp="20260101-0000")
    for rel, kind in ((md.relative_to(root).as_posix(), "status-report"),
                      (js.relative_to(root).as_posix(), "status-report-readout")):
        row = _last(root, rel)
        assert row["kind"] == kind, row
        assert row["instance_code"] == "" and row["instance"] == "", row
        assert "没有实例上下文" in str(row["instance_why"] or ""), row
        assert row["roster_name"] == "", row


def test_b_a_direct_note_without_store_stays_empty_and_says_why(
        tmp_path: pathlib.Path) -> None:
    """直调 `write_note`（没有 store / 台账号）⇒ 空码 + 理由，不拿角色名顶。"""
    root = tmp_path / "ws"
    root.mkdir()
    path, problem = write_note(root, "D", "直调的一行")
    assert not problem, problem
    row = _last(root, f"notes/{pathlib.Path(path).name}")
    assert row["instance_code"] == "" and row["instance"] == "", row
    assert str(row["instance_why"] or "").strip(), row


# ---------------------------------------------------------------- c：反真空（摘掉补码）

def test_c_without_the_identity_arguments_b_proof_goes_back_to_empty(
        tmp_path: pathlib.Path) -> None:
    """同一族的写口不传 store / instance_code ⇒ 那一行必须重新变空（a 的绿压在这里）。"""
    _st, root, _code = _setup(tmp_path, "B", "B1")
    got = b_land_rewrite(
        root, statement_id="", statement_full=PROPOSITION, proof_text=PROOF_TEXT,
        manuscript_id="000001")
    rel = str(got.get("path") or "")
    row = _last(root, rel)
    assert row["instance_code"] == "" and row["instance"] == "", row
    assert str(row["instance_why"] or "").strip(), row


def test_d_stubbing_the_identity_entry_makes_task_result_empty(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """把身份读口打桩成"永远没有实例码" ⇒ task-result 那一族也必须变空。"""
    st, root, _code = _setup(tmp_path, "F", "F1")
    real = ID.absolute_identity

    def _no_code(*a, **k):  # noqa: ANN001, ARG001
        got = dict(real(*a, **k))
        got.update(checked=True, code="", instance_code="", why="反真空：身份码被摘掉")
        return got

    monkeypatch.setattr(ID, "absolute_identity", _no_code)
    cond = CON.Conductor(
        st, policy=P.Policy(max_concurrency=2, max_direct_children=3,
                            max_tasks_per_run=10, wall_clock_sec=60),
        registry={}, backend="local")
    with CON.calling_as(CHILD, "F", instance="F1"):
        cond.finish(CHILD, status="done", outcome="ok", detail="x",
                    payload={"ok": True})
    row = _last(root, f"out/tasks/{CHILD}.json")
    assert row["instance_code"] == "" and row["instance"] == "", row
    assert str(row["instance_why"] or "").strip(), row
