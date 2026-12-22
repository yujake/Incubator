# -*- coding: utf-8 -*-
"""判据：启动自愈清扫 `selfheal.sweep` —— 四类存量病态各一条正控、一条反真空、一条幂等。

## 四类（与 `selfheal` 模块 docstring 同一张表）

- S1：未消的 `expects=work` 项挂在终态任务名下 ⇒ 转交给最近的存活祖先；
- S2：写权占用挂在终态任务/实例名下 ⇒ 转交同族活实例（无同族 ⇒ 标无主并开义务）；
- S3：站得住的 fault 没有修复义务 ⇒ `ensure_fix_defect` 补开；
- S4：空载体签 ⇒ 显式入口回填；自动钩子那一档只报告（`report_only`，一个字节都不写）。

## 判据的三态

每一条正控都同时断言第二遍不再 `healed`（幂等）；反真空把该类的判据源摘掉，
断言它不会凭空变绿（S1 没有顶趟、S2 持有者还在飞、S3 扫不到缺陷、S4 记录载体
与正文不一致）。dry-run 一条单独钉"一个字节都不写"。

`selfheal` 的"位置"判据（它是 `repair` 的一个模式、自动钩子里 S4 只报告）与
"改回自动写必红"那条反真空在 `tests/test_selfheal_cli_and_report_only.py`
（CLI 面与"只报告"口径，与这里的 S1–S4 语义用例不同族）。

零模型调用；`tmp_path` 工作区，不读写 `projects/`。
"""
from __future__ import annotations

import hashlib
import json
import pathlib
from typing import Any

from agentflow import manuscriptids as MID
from agentflow import proofregistry as PR
from agentflow import schema as S
from agentflow import selfheal as SH
from agentflow.store import Store
from agentflow.tools.conductor_tools import conductor_for, reset_cache

FULL = "设 f 在 [0,1] 上连续，则 f 一致连续。"
PROOF = "1. 取 δ=ε；逐点验证。"
OTHER = "1. 另一条证法：按紧性。"


def _ws(tmp_path: pathlib.Path) -> Store:
    reset_cache()
    st = Store(tmp_path / "ws")
    st.init()
    return st


def _task(st: Store, task_id: str, *, role: str = "M", called_by: str = "user",
          parent: str = "", status: str = "running", **kw: Any) -> None:
    ended = "2026-12-13T02:00:00+08:00" if status in ("done", "cancelled", "failed") else None
    outcome = "ok" if status == "done" else (status if status in ("cancelled", "failed") else None)
    with st.tx("tasks", actor="test", note="fixture") as tx:
        row = S.Task(
            task_id=task_id, role=role, action=kw.get("action", "run"),
            called_by=called_by, parent_task_id=(parent or None), depth=kw.get("depth", 1),
            status=status, outcome=outcome, ended_at=ended,
            kind=kw.get("kind", ""), expects=kw.get("expects", ""),
            item_state=kw.get("item_state", ""), detail=kw.get("detail", "fixture"),
            started_at="2026-12-13T01:00:00+08:00", artifacts=[], inputs=[],
        ).to_dict()
        tx.upsert("tasks", row, note="fixture")


def _dead_parent_item(st: Store, *, item: str = "t-000003",
                      parent: str = "t-000002") -> None:
    _task(st, "t-000001", detail="顶层那一趟")
    _task(st, parent, role="B", called_by="M", parent="t-000001", status="done")
    _task(st, item, role="B", called_by="V", parent=parent, status="pending",
          action="notice", kind="notice", expects="work", item_state="queued",
          detail="一条必须重送的义务")


def _row(st: Store, task_id: str) -> dict[str, Any]:
    return next((dict(r) for r in st.rows("tasks")
                 if str(r.get("task_id")) == task_id), {})


def _bytes(st: Store) -> dict[str, str]:
    root = pathlib.Path(st.root)
    out: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if path.is_file() and "selfheal" not in path.as_posix():
            out[path.relative_to(root).as_posix()] = hashlib.sha256(
                path.read_bytes()).hexdigest()
    return out


def _conductor(st: Store):
    return conductor_for(st)


# ============================================================ S1 死父项
def test_s1_a_dead_parent_item_moves_to_the_living_ancestor_and_is_idempotent(
        tmp_path: pathlib.Path) -> None:
    st = _ws(tmp_path)
    _dead_parent_item(st)
    out = SH.sweep(st.root, store=st, conductor=_conductor(st), apply=True)
    s1 = next(c for c in out["classes"] if c["class"] == "S1")
    assert s1["counts"]["healed"] == 1 and s1["counts"]["unrepairable"] == 0, s1
    assert _row(st, "t-000003")["parent_task_id"] == "t-000001", _row(st, "t-000003")
    assert any(str(x).startswith("reparent:t-000002->:t-000001")
               for x in _row(st, "t-000003").get("inputs") or []), _row(st, "t-000003")
    wake = [r for r in st.rows("tasks")
            if str(r.get("input_key") or "") == "selfheal:dead-parent@t-000003"]
    assert len(wake) == 1 and wake[0]["parent_task_id"] == "t-000001", wake

    again = SH.sweep(st.root, store=st, conductor=_conductor(st), apply=True)
    s1_again = next(c for c in again["classes"] if c["class"] == "S1")
    assert s1_again["counts"]["healed"] == 0, s1_again


def test_s1_without_a_living_root_the_item_is_unrepairable(tmp_path: pathlib.Path) -> None:
    """反真空：把唯一 M 顶趟摘掉（没有活收件人）⇒ S1 判不了，不是凭空转交。"""
    st = _ws(tmp_path)
    _dead_parent_item(st)
    with st.tx("tasks", actor="test", note="fixture") as tx:
        tx.delete("tasks", "t-000001")
    out = SH.sweep(st.root, store=st, conductor=_conductor(st), apply=True)
    s1 = next(c for c in out["classes"] if c["class"] == "S1")
    assert s1["counts"]["healed"] == 0 and s1["counts"]["unrepairable"] == 1, s1
    assert _row(st, "t-000003")["parent_task_id"] == "t-000002", _row(st, "t-000003")


# ============================================================ S2 占用
def _claim(st: Store, *, task: str = "t-000002", code: str = "t-000002") -> None:
    got = MID.claim_for_write(
        st.root, "manuscripts/B/b-proof-000043.md", owner="agent-B-B1", role="B",
        task_id=task, instance="B1", instance_code=code, store=st)
    assert got.get("state") in ("free", "mine", "replaced"), got


def test_s2_a_terminal_holder_is_handed_over_to_a_same_family_peer_and_is_idempotent(
        tmp_path: pathlib.Path) -> None:
    """正控：终态持有者的稿转交给同族活实例（不是释放成无主）。"""
    st = _ws(tmp_path)
    _dead_parent_item(st)
    _task(st, "t-000004", role="B", called_by="user", parent="", status="running")
    _manuscript(pathlib.Path(st.root), "manuscripts/B/b-proof-000043.md")
    _claim(st)
    out = SH.sweep(st.root, store=st, conductor=_conductor(st), apply=True)
    s2 = next(c for c in out["classes"] if c["class"] == "S2")
    assert s2["counts"]["healed"] == 1 and s2["counts"]["orphaned"] == 0, s2
    claims = json.loads((pathlib.Path(st.root) / MID.CLAIMS_REL).read_text(encoding="utf-8"))
    holder = claims["claims"]["manuscripts/B/b-proof-000043.md"]
    assert holder.get("instance_code") == "t-000004", holder
    assert (holder.get("adopted_from") or {}).get("instance_code") == "t-000002", holder
    assert (holder.get("chain") or [])[-1]["kind"] == "adopt", holder
    assert not holder.get("released_at"), f"转交不许落成 released：{holder}"
    wake = [r for r in st.rows("tasks")
            if str(r.get("input_key") or "").startswith("manuscript-handover@")]
    assert len(wake) == 1 and wake[0]["parent_task_id"] == "t-000004", wake
    assert (pathlib.Path(st.root) / MID.ADOPTIONS_REL).is_file(), "认领审计台账没落"

    again = SH.sweep(st.root, store=st, conductor=_conductor(st), apply=True)
    s2_again = next(c for c in again["classes"] if c["class"] == "S2")
    assert s2_again["counts"]["healed"] == 0 and s2_again["counts"]["orphaned"] == 0, s2_again


# 无主 / 跨族 / adoptable 的逐条用例在 `tests/test_selfheal_hands_over_to_a_same_family_peer.py`
# （本文件与并行的自愈路共用，S2 的细节不进这里，避免整文件重写时被冲掉）。


def test_s2_a_live_holder_keeps_its_claim(tmp_path: pathlib.Path) -> None:
    """反真空：持有者还在飞 ⇒ 不释放（不许把正在用的占用清掉）。"""
    st = _ws(tmp_path)
    _task(st, "t-000001", detail="顶层那一趟")
    _task(st, "t-000002", role="B", called_by="M", parent="t-000001", status="running")
    _claim(st)
    out = SH.sweep(st.root, store=st, conductor=_conductor(st), apply=True)
    s2 = next(c for c in out["classes"] if c["class"] == "S2")
    assert s2["counts"]["healed"] == 0, s2
    claims = json.loads((pathlib.Path(st.root) / MID.CLAIMS_REL).read_text(encoding="utf-8"))
    assert not claims["claims"]["manuscripts/B/b-proof-000043.md"].get("released_at")


# ============================================================ S3 修复义务
def _fault_row() -> dict[str, Any]:
    return {"sid": "000169", "sha": "a" * 64, "vid": "v-1",
            "label": "000169#p1", "ledger": "x#v-1",
            "at": "2026-12-13T01:00:00+08:00", "defect_step": 9,
            "fault_kind": "math", "manuscript": "", "findings": 1,
            "first_finding": "夹具"}


def test_s3_a_standing_fault_opens_a_fix_obligation_and_is_idempotent(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    st = _ws(tmp_path)
    _task(st, "t-000001", detail="顶层那一趟")
    monkeypatch.setattr(SH._OB, "_standing_fault_rows",
                        lambda _root: ([_fault_row()], []))
    monkeypatch.setattr(SH._OB, "_fix_target_live",
                        lambda **kw: {"checked": True, "live": True, "why": ""})
    out = SH.sweep(st.root, store=st, conductor=_conductor(st), apply=True)
    s3 = next(c for c in out["classes"] if c["class"] == "S3")
    assert s3["counts"]["healed"] == 1 and s3["counts"]["unrepairable"] == 0, s3
    fix = [r for r in st.rows("tasks")
           if str(r.get("input_key") or "").startswith("fix-defect@000169@")]
    assert len(fix) == 1, fix

    again = SH.sweep(st.root, store=st, conductor=_conductor(st), apply=True)
    s3_again = next(c for c in again["classes"] if c["class"] == "S3")
    assert s3_again["counts"]["healed"] == 0, s3_again


def test_s3_obsolete_target_is_skipped_not_opened_or_reopened(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """2026-12-22：旧稿已被换下/放弃 ⇒ 目标 obsolete，不再开/重开修复义务。"""
    st = _ws(tmp_path)
    _task(st, "t-000001", detail="顶层那一趟")
    monkeypatch.setattr(SH._OB, "_standing_fault_rows",
                        lambda _root: ([_fault_row()], []))
    monkeypatch.setattr(SH._OB, "_fix_target_live",
                        lambda **kw: {"checked": True, "live": False, "why": "旧稿已换下"})
    out = SH.sweep(st.root, store=st, conductor=_conductor(st), apply=True)
    s3 = next(c for c in out["classes"] if c["class"] == "S3")
    assert s3["counts"]["healed"] == 0, s3
    assert not [r for r in st.rows("tasks")
                if str(r.get("input_key") or "").startswith(("fix-defect@", "fix-reopen@"))]


def test_s3_without_a_standing_fault_no_obligation_is_opened(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """反真空：扫不到缺陷 ⇒ 一条义务都不开（不是"没有读数也开"）。"""
    st = _ws(tmp_path)
    _task(st, "t-000001", detail="顶层那一趟")
    monkeypatch.setattr(SH._OB, "_standing_fault_rows", lambda _root: ([], []))
    out = SH.sweep(st.root, store=st, conductor=_conductor(st), apply=True)
    s3 = next(c for c in out["classes"] if c["class"] == "S3")
    assert s3["counts"]["healed"] == 0 and s3["counts"]["unrepairable"] == 0, s3
    assert not [r for r in st.rows("tasks")
                if str(r.get("input_key") or "").startswith("fix-defect@")]


# ============================================================ S4 空载体
def _manuscript(root: pathlib.Path, rel: str, proof: str = PROOF) -> str:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# 证明手稿（夹具）\n\n## 命题\n\n" + FULL + "\n\n## 证明\n\n"
                    + proof + "\n", encoding="utf-8", newline="\n")
    return PR.proof_sha(path.read_text(encoding="utf-8"))


def _pending(root: pathlib.Path, sha: str, *, object_path: str) -> None:
    base = root / "verifications" / "pending"
    base.mkdir(parents=True, exist_ok=True)
    row = {"verification_id": "u-000185", "proof_sha256": sha, "verdict": "成立",
           "object_path": object_path, "manuscript": "",
           "at": "2026-12-13T07:00:00+08:00"}
    with open(base / f"{sha or 'nosha'}.jsonl", "a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def test_s4_an_empty_carrier_is_filled_and_is_idempotent(tmp_path: pathlib.Path) -> None:
    st = _ws(tmp_path)
    _task(st, "t-000001", detail="顶层那一趟")
    sha = _manuscript(pathlib.Path(st.root), "manuscripts/F/f-proof-000010.md")
    _manuscript(pathlib.Path(st.root), "manuscripts/B/b-proof-000043.md")
    _pending(pathlib.Path(st.root), sha, object_path="manuscripts/F/f-proof-000010.md")
    out = SH.sweep(st.root, store=st, conductor=_conductor(st), apply=True)
    s4 = next(c for c in out["classes"] if c["class"] == "S4")
    assert s4["counts"]["healed"] == 1, s4
    rows = [json.loads(line) for p in
            (pathlib.Path(st.root) / "verifications" / "pending").glob("*.jsonl")
            for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert rows[0]["manuscript"] == "manuscripts/F/f-proof-000010.md", rows

    again = SH.sweep(st.root, store=st, conductor=_conductor(st), apply=True)
    s4_again = next(c for c in again["classes"] if c["class"] == "S4")
    assert s4_again["counts"]["healed"] == 0, s4_again


def test_s4_a_recorded_carrier_that_does_not_match_is_unrepairable(
        tmp_path: pathlib.Path) -> None:
    """反真空：记录说 F、F 的正文已被改写 ⇒ 判不了（不拿 B 顶替）。"""
    st = _ws(tmp_path)
    _task(st, "t-000001", detail="顶层那一趟")
    root = pathlib.Path(st.root)
    sha = _manuscript(root, "manuscripts/F/f-proof-000010.md")
    (root / "manuscripts/F/f-proof-000010.md").write_text(
        "# 证明手稿（夹具）\n\n## 命题\n\n" + FULL + "\n\n## 证明\n\n" + OTHER + "\n",
        encoding="utf-8")
    _manuscript(root, "manuscripts/B/b-proof-000043.md")
    _pending(root, sha, object_path="manuscripts/F/f-proof-000010.md")
    out = SH.sweep(root, store=st, conductor=_conductor(st), apply=True)
    s4 = next(c for c in out["classes"] if c["class"] == "S4")
    assert s4["counts"]["healed"] == 0 and s4["counts"]["unrepairable"] == 1, s4


# ============================================================ dry-run / 快照 / 账
def test_dry_run_writes_nothing_and_apply_writes_a_ledger(tmp_path: pathlib.Path) -> None:
    st = _ws(tmp_path)
    _dead_parent_item(st)
    _claim(st)
    sha = _manuscript(pathlib.Path(st.root), "manuscripts/F/f-proof-000010.md")
    _pending(pathlib.Path(st.root), sha, object_path="manuscripts/F/f-proof-000010.md")
    before = _bytes(st)
    out = SH.sweep(st.root, store=st, conductor=_conductor(st), apply=False)
    assert out["applied"] is False and out["ledger"] == "", out
    assert _bytes(st) == before, "dry-run 写了盘"
    assert not (pathlib.Path(st.root) / "data" / "selfheal").exists(), "dry-run 造了快照"
    assert out["classes"][0]["counts"]["healed"] == 1, out["classes"][0]

    done = SH.sweep(st.root, store=st, conductor=_conductor(st), apply=True)
    assert done["applied"] is True and done["ledger"] == SH.LEDGER_REL, done
    ledger = (pathlib.Path(st.root) / SH.LEDGER_REL).read_text(encoding="utf-8").splitlines()
    assert len(ledger) == 1 and "S1" in ledger[0], ledger
    assert done["snapshot"], done


# ============================================================ 起跑钩 / 关闭开关
def test_start_hook_runs_only_when_enabled_and_reaches_the_opening_facts(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """`run_role(selfheal=…)`：开时跑一次并把摘要念进开场；关时一次都不调。"""
    from test_agent_loop import _wired
    from test_cross_run_prefix_is_reused import _BytesGateway

    from agentflow import sessions as SS
    from agentflow.agent_loop import run_role
    from agentflow.llmseam import LlmSeam

    st, cond, reg, _gw, root = _wired(
        tmp_path, {"M": [json.dumps({"final": "收工", "evidence": []},
                                    ensure_ascii=False)]}, max_steps=2)
    calls: list[str] = []

    def _fake_sweep(*_a, **_k):
        calls.append("sweep")
        return {"checked": True, "summary": "本次启动自愈：S1 清了 1 条",
                "problems": [], "classes": [], "applied": True}

    monkeypatch.setattr(SH, "sweep", _fake_sweep)
    sid = "t-selfheal-hook"
    gateway = _BytesGateway(gateway_replies=[
        json.dumps({"final": "收工", "evidence": []}, ensure_ascii=False)])
    run = run_role("M", "核一条引文", store=st, registry=reg, conductor=cond,
                   seam=LlmSeam(role="M", session_root=root, gateway=gateway, sid=sid),
                   workspace_root=str(root), sid=sid, from_env=False, selfheal=True)
    assert run.stop_reason == "final", run.to_dict()
    assert calls == ["sweep"], calls
    events, _problems = SS.read_session(root, sid=sid)
    starts = [e for e in events if e.get("kind") == "agent_run_start"]
    assert starts and starts[-1]["opening_facts"]["selfheal"] == \
        "本次启动自愈：S1 清了 1 条", starts[-1].get("opening_facts")
    assert "本次启动自愈：S1 清了 1 条" in gateway.prompts[0], gateway.prompts[0][:400]

    # 关闭开关：同一套环境、`selfheal=False` ⇒ 一次都不调（一个字节都不写）。
    gateway2 = _BytesGateway(gateway_replies=[
        json.dumps({"final": "收工", "evidence": []}, ensure_ascii=False)])
    run2 = run_role("M", "再核一条引文", store=st, registry=reg, conductor=cond,
                    seam=LlmSeam(role="M", session_root=root, gateway=gateway2,
                                 sid=sid), workspace_root=str(root), sid=sid,
                    from_env=False, selfheal=False)
    assert run2.stop_reason == "final", run2.to_dict()
    assert calls == ["sweep"], calls
