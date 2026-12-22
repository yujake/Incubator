# -*- coding: utf-8 -*-
"""判据：自愈清扫里一类读不成时，读数点名哪一类，其余三类照做。

三条：
① 正控：S4 目录不在盘上 ⇒ S4 记 unreadable、S1/S2/S3 照写、总读数点名 S4；
② 反真空：S1 注入抛错 ⇒ 修前是 checked=False 且 problems 空（读不出是哪一类），
   修后必须点名 S1 与它的 why，且其余三类照写；
③ 同盘：起跑钩那条路径与 CLI dry-run 在同一份副本上逐类 counts 一致，
   且旧的一次转交留痕让第二次 reparent 必红（`inputs` 升序去重）。

零模型调用；`tmp_path` 工作区，不读写 `projects/`。
"""
from __future__ import annotations

import pytest

import io
import json
import pathlib
import shutil
from contextlib import redirect_stderr, redirect_stdout
from typing import Any

from agentflow import cli
from agentflow import manuscriptids as MID
from agentflow import proofregistry as PR
from agentflow import schema as S
from agentflow import selfheal as SH
from agentflow.store import Store
from agentflow.tools.conductor_tools import conductor_for, reset_cache

FULL = "设 f 在 [0,1] 上连续，则 f 一致连续。"
PROOF = "1. 取 δ=ε；逐点验证。"


def _ws(tmp_path: pathlib.Path) -> Store:
    reset_cache()
    st = Store(tmp_path / "ws")
    st.init()
    return st


def _seed(st: Store, task_id: str, *, role: str = "M", called_by: str = "user",
          parent: str = "", status: str = "running", action: str = "run",
          kind: str = "", expects: str = "", item_state: str = "",
          inputs: list[str] | None = None, depth: int = 1,
          detail: str = "fixture") -> None:
    terminal = status in ("done", "cancelled", "failed")
    ended = "2026-12-14T02:00:00+08:00" if terminal else None
    outcome = "ok" if status == "done" else (status if terminal else None)
    with st.tx("tasks", actor="test", note="fixture") as tx:
        row = S.Task(
            task_id=task_id, role=role, action=action, called_by=called_by,
            parent_task_id=(parent or None), depth=depth, status=status,
            outcome=outcome, ended_at=ended, kind=kind, expects=expects,
            item_state=item_state, detail=detail,
            started_at="" if status == "pending" else "2026-12-14T01:00:00+08:00",
            artifacts=[], inputs=list(inputs or []),
        ).to_dict()
        tx.upsert("tasks", row, note="fixture")


def _row(st: Store, task_id: str) -> dict[str, Any]:
    return next((dict(r) for r in st.rows("tasks")
                 if str(r.get("task_id")) == task_id), {})


def _manuscript(root: pathlib.Path, rel: str, proof: str = PROOF) -> str:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# 证明手稿（夹具）\n\n## 命题\n\n" + FULL + "\n\n## 证明\n\n"
                    + proof + "\n", encoding="utf-8", newline="\n")
    return PR.proof_sha(path.read_text(encoding="utf-8"))


def _pending(root: pathlib.Path, sha: str, *, object_path: str, vid: str) -> None:
    base = root / "verifications" / "pending"
    base.mkdir(parents=True, exist_ok=True)
    row = {"verification_id": vid, "proof_sha256": sha, "verdict": "成立",
           "object_path": object_path, "manuscript": "",
           "at": "2026-12-13T07:00:00+08:00"}
    with open(base / f"{sha or 'nosha'}.jsonl", "a", encoding="utf-8",
              newline="\n") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def _claim(st: Store) -> None:
    got = MID.claim_for_write(
        st.root, "manuscripts/B/b-proof-000043.md", owner="agent-B-B1", role="B",
        task_id="t-000002", instance="B1", instance_code="t-000002", store=st)
    assert got.get("state") in ("free", "mine", "replaced"), got


def _fault_row() -> dict[str, Any]:
    return {"sid": "000169", "sha": "a" * 64, "vid": "v-1",
            "label": "000169#p1", "ledger": "x#v-1",
            "at": "2026-12-14T01:00:00+08:00", "defect_step": 9,
            "fault_kind": "math", "manuscript": "", "findings": 1,
            "first_finding": "夹具"}


def _scene(tmp_path: pathlib.Path, *, prior_mark: bool = False,
           recorded_pending: bool = False,
           unique_pending: bool = False) -> tuple[Store, pathlib.Path]:
    st = _ws(tmp_path)
    root = pathlib.Path(st.root)
    _seed(st, "t-000001", detail="这一趟的 M 顶趟")
    _seed(st, "t-000002", role="B", called_by="M", parent="t-000001",
          status="done", detail="已经收工")
    prior = ([f"reparent:t-000099->:t-000002@2026-12-14T11:30:05+08:00"
              "|by=t-000457|why=task_exit:B:t-000457"] if prior_mark else [])
    _seed(st, "t-000003", role="B", called_by="V", parent="t-000002",
          status="pending", action="notice", kind="notice", expects="work",
          item_state="queued", depth=3, inputs=prior,
          detail="一条必须重送的义务")
    _seed(st, "t-000004", role="B", called_by="user", parent="",
          status="running", depth=1, detail="同族的活实例")
    _manuscript(root, "manuscripts/B/b-proof-000043.md")
    _claim(st)
    if recorded_pending:
        sha = _manuscript(root, "manuscripts/F/f-proof-000010.md")
        _pending(root, sha, object_path="manuscripts/F/f-proof-000010.md",
                 vid="u-000201")
    if unique_pending:
        sha2 = _manuscript(root, "manuscripts/F/f-proof-000030.md",
                           proof="1. 第三条证法：按覆盖。")
        _pending(root, sha2, object_path="out/experiments/000030/exhaustion.md",
                 vid="u-000203")
    return st, root


def _class(out: dict[str, Any], name: str) -> dict[str, Any]:
    return next(c for c in out.get("classes") or [] if c["class"] == name)


def test_an_unreadable_class_is_named_and_other_classes_still_write(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """正控：S4 目录读不成 ⇒ S4 记 unreadable，S1/S2/S3 照写，总读数点名 S4。"""
    st, root = _scene(tmp_path)
    monkeypatch.setattr(SH._OB, "_standing_fault_rows",
                        lambda _root: ([_fault_row()], []))
    out = SH.sweep(root, store=st, conductor=conductor_for(st), apply=True,
                   current_task_id="t-000001", auto=True)

    s1, s2, s3, s4 = (_class(out, n) for n in ("S1", "S2", "S3", "S4"))
    assert s1["counts"]["healed"] == 1, s1
    assert _row(st, "t-000003")["parent_task_id"] == "t-000001", _row(st, "t-000003")
    assert s2["counts"]["healed"] == 1, s2
    assert s3["counts"]["healed"] == 1, s3
    assert s4["checked"] is False and s4["state"] == SH.UNREADABLE, s4

    assert out["checked"] is False
    assert out["problems"] == []
    assert [(u["class"], u["why"]) for u in out["unreadable"]] == \
        [("S4", s4["why"])], out["unreadable"]
    assert "启动自愈有 1 类没查成" in out["reason"], out["reason"]
    assert "S4：" in out["reason"] and "verifications" in out["reason"], out["reason"]
    assert "S4" in out["summary"], out["summary"]


def test_an_injected_class_failure_is_named_even_when_problems_are_empty(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """反真空：S1 注入抛错 ⇒ 旧读数只剩空 problems，新读数点名 S1 且其余照写。"""
    st, root = _scene(tmp_path, recorded_pending=True)

    def _boom(*_a, **_k):
        raise RuntimeError("注入：S1 读不成")

    monkeypatch.setattr(SH, "_sweep_dead_parents", _boom)
    monkeypatch.setattr(SH._OB, "_standing_fault_rows",
                        lambda _root: ([_fault_row()], []))
    out = SH.sweep(root, store=st, conductor=conductor_for(st), apply=True,
                   current_task_id="t-000001", auto=True)

    s1 = _class(out, "S1")
    assert s1["checked"] is False and s1["state"] == SH.UNREADABLE, s1
    assert s1["counts"]["healed"] == 0, s1
    assert out["checked"] is False
    assert out["problems"] == [], out["problems"]
    assert out["unreadable"] == [{"class": "S1",
                                  "why": "S1 抛了（RuntimeError: 注入：S1 读不成）"}], \
        out["unreadable"]
    assert "S1：" in out["reason"] and "注入：S1 读不成" in out["reason"], out["reason"]
    assert _row(st, "t-000003")["parent_task_id"] == "t-000002", _row(st, "t-000003")
    assert _class(out, "S2")["counts"]["healed"] == 1, _class(out, "S2")
    assert _class(out, "S3")["counts"]["healed"] == 1, _class(out, "S3")
    assert _class(out, "S4")["counts"]["healed"] == 1, _class(out, "S4")


def test_the_start_hook_note_names_the_unreadable_class_not_an_empty_tail(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """起跑钩的 agent_note 也要点名：problems 空时不再只剩冒号。"""
    from test_selfheal_cli_and_report_only import _hook_scene, _run_hook

    st, cond, reg, root = _hook_scene(tmp_path)
    shutil.rmtree(root / "verifications" / "pending", ignore_errors=True)
    run, got, events = _run_hook(st, cond, reg, root, "t-selfheal-unreadable",
                                 monkeypatch)
    assert run.stop_reason in {"final", "final_refused"}, run.to_dict()
    s4 = _class(got, "S4")
    assert s4["checked"] is False and s4["state"] == SH.UNREADABLE, s4
    notes = [e for e in events if e.get("kind") == "agent_note"
             and "启动自愈清扫" in str(e.get("note") or "")]
    assert notes, "起跑钩没有留下自愈的 agent_note"
    note = str(notes[-1]["note"])
    assert note.endswith("：" ) is False, note
    assert "S4 没查成：" in note and "verifications" in note, note
    starts = [e for e in events if e.get("kind") == "agent_run_start"]
    assert starts and "S4" in str(starts[-1]["opening_facts"]["selfheal"]), \
        starts[-1].get("opening_facts")
    assert _row(st, "t-000003")["parent_task_id"] == "t-000001", _row(st, "t-000003")
    assert _class(got, "S1")["counts"]["healed"] == 1, _class(got, "S1")


def test_hook_and_cli_readings_agree_cell_by_cell_on_the_same_copy(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """同盘：起跑钩路径与 CLI dry-run 的逐类 counts 一致（含旧转交留痕那条）。"""
    st, root = _scene(tmp_path, prior_mark=True, recorded_pending=True,
                      unique_pending=True)
    monkeypatch.setattr(SH._OB, "_standing_fault_rows",
                        lambda _root: ([_fault_row()], []))
    (root / ".agentflow-workspace").write_text("fixture\n", encoding="utf-8",
                                               newline="\n")
    copy_a = tmp_path / "copy-a"
    copy_b = tmp_path / "copy-b"
    shutil.copytree(root, copy_a)
    shutil.copytree(root, copy_b)
    reset_cache()

    hook_store = Store(copy_a)
    hook = SH.sweep(copy_a, store=hook_store, conductor=conductor_for(hook_store),
                    apply=True, current_task_id="t-000001", auto=True)
    out_buf, err_buf = io.StringIO(), io.StringIO()
    with redirect_stdout(out_buf), redirect_stderr(err_buf):
        code = cli.main(["--root", str(copy_b), "repair", "--selfheal",
                         "--dry-run", "--json"])
    assert code == 0, (code, out_buf.getvalue()[-800:], err_buf.getvalue()[-800:])
    dry = json.loads(out_buf.getvalue())

    assert hook["checked"] is True and dry["checked"] is True
    hook_counts = {c["class"]: dict(c["counts"]) for c in hook["classes"]}
    dry_counts = {c["class"]: dict(c["counts"]) for c in dry["classes"]}
    assert hook_counts == dry_counts, (hook_counts, dry_counts)
    assert hook_counts["S1"]["healed"] == 1, hook_counts
    assert hook_counts["S2"]["healed"] == 1, hook_counts
    assert hook_counts["S3"]["healed"] == 1, hook_counts
    assert hook_counts["S4"]["healed"] == 1, hook_counts
    assert hook_counts["S4"]["planned"] == 1, hook_counts
    moved = _row(hook_store, "t-000003")["inputs"] or []
    assert list(moved) == sorted(set(moved)), moved
    assert any(str(x).startswith("reparent:t-000099->:t-000002")
               for x in moved), moved
    assert any(str(x).startswith("reparent:t-000002->:t-000001")
               for x in moved), moved

@pytest.fixture(autouse=True)
def _fix_target_live_for_selfheal_fixtures(monkeypatch):
    """2026-12-22：自愈测试的合成 fault 夹具没有现行 statements/稿，按 live 读（测 S3 本身）。"""
    import agentflow.obligations as _OB
    monkeypatch.setattr(_OB, "_fix_target_live", lambda **kw: {"checked": True, "live": True, "why": ""})
