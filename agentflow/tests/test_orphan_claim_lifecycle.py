# -*- coding: utf-8 -*-
"""孤儿稿根因（2026-12-21 O9）：占用没有"已结算"终态 + 同一实例多趟并发 + 多同族实例。

现场：B2 一个实例 119 趟；任一 B2 任务收工都把 B2 名下全部 claims 转交/标无主，
而别的 B2 任务仍在飞（adopt 被 `adopt_held_by_live_owner` 拒，因为活主是它自己）；
同族活实例 >1 时 `_same_family_peer` 又判"不能唯一确定" ⇒ 同一批稿被反复开
`manuscript-orphan@`。修法：
- 同实例还有别的在飞任务 ⇒ 本次不收尾它的 claims（不转交、不标无主）；
- 稿已进入已签命题 / 已放弃命题 / 活跃实验证据面 ⇒ 占用按同一份证据结算退休；
- 多个同族活实例 ⇒ 按实例码定序选一个接盘（不再判无主）；
- 同一实例再被召唤可接回自己的占用（不是抢别的活主）。
"""
from __future__ import annotations

import json
import pathlib

from agentflow import evidencebits as EB
from agentflow import identity as ID
from agentflow import manuscriptids as MID
from agentflow import manuscriptresponsibility as MR
from agentflow import schema as S
from agentflow import staleboard as SB
from agentflow.conductor import Conductor, LocalBackend
from agentflow.store import Store
from conftest import seed_statement_row

REL = "manuscripts/B/b-proof-000043.md"
CODE = "t-000230"


def _ws(tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    st = Store(ws)
    st.init()
    box = Conductor(st, policy=None, backend=LocalBackend({}))
    return st, box


def _manuscript(st):
    p = pathlib.Path(st.root) / REL
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("# 手稿（夹具）\n\n## 命题\n\n设 f 连续。\n\n## 证明\n\n取 delta=epsilon。\n",
                 encoding="utf-8", newline="\n")


def _claim(st, *, code=CODE, task=CODE):
    got = MID.claim_for_write(st.root, REL, owner="agent-B-B1", role="B",
                              task_id=task, instance="B1", instance_code=code, store=st)
    assert got.get("state") == "free", got


def _task(st, task_id, *, status="done", instance="B2"):
    with st.tx("tasks", actor="test", note="fixture") as tx:
        row = S.Task(task_id=task_id, role="B", action="", called_by="D",
                     parent_task_id=None, depth=3, status=status,
                     outcome=("no_result" if status == "done" else None),
                     ended_at=("2026-12-21T19:00:00+08:00" if status == "done" else None),
                     instance=instance, started_at="2026-12-21T18:00:00+08:00",
                     artifacts=[], inputs=[], detail="fixture").to_dict()
        tx.upsert("tasks", row, note="fixture")


def _reviewed_bits():
    return EB.bits_of(proof=True, proof_process="夹具：有限证明步骤",
                      reviewed=True, reviewed_by={"verifier": "V", "verdict": "成立",
                                                  "verification_id": "v-000001",
                                                  "findings": [], "proof_sha256": "x"},
                      origin="own_result", kind="theorem")


def _holder(st):
    claims, ok = MID._read_claims(st.root)
    assert ok, "claims 读不出来"
    return claims[REL]


def _orphan_tasks(st):
    rows = json.loads((pathlib.Path(st.root) / "data/tasks.json").read_text(encoding="utf-8"))["rows"]
    return [r for r in rows if str(r.get("input_key") or "") == f"manuscript-orphan@{REL}"]


def test_exit_retires_a_settled_claim_without_opening_an_orphan_notice(tmp_path):
    st, box = _ws(tmp_path)
    _manuscript(st)
    _claim(st)
    _task(st, CODE)
    seed_statement_row(st, stmt_id="000030", kind="theorem", status="active",
                       statement_full="夹具：已签命题 30", proof_text="夹具证明",
                       manuscripts={"1": REL}, bits=_reviewed_bits())
    out = MID.hand_over_claims_for(
        st.root, instance_code=CODE, task_id=CODE, role="B", store=st, conductor=box,
        reason="B 收工", by="task_exit:B")
    assert out.get("checked") is True, out
    assert out.get("settled") == [REL], out
    assert out.get("handed_over") == [] and out.get("orphaned") == [], out
    assert str(_holder(st).get("released_at") or ""), _holder(st)
    assert out.get("obligation_items") == [], out
    assert _orphan_tasks(st) == [], _orphan_tasks(st)
    # 第二趟退场不重开（已结算的占用不再进转交/无主）
    out2 = MID.hand_over_claims_for(
        st.root, instance_code=CODE, task_id=CODE, role="B", store=st, conductor=box,
        reason="B 再收工", by="task_exit:B")
    assert out2.get("settled") == [] and out2.get("orphaned") == [], out2
    assert _orphan_tasks(st) == [], _orphan_tasks(st)


def test_another_live_task_of_the_same_instance_keeps_the_claims(tmp_path, monkeypatch):
    st, box = _ws(tmp_path)
    _manuscript(st)
    _claim(st)
    _task(st, CODE)
    _task(st, "t-000352", status="running", instance="B2")

    def fake(store, role="", *, task_id=None, instance=None, actor="", read_roster=True):
        return {"checked": True, "code": CODE, "instance_code": CODE,
                "task_id": str(task_id or CODE), "role": "B",
                "display": {"instance": "B2", "actor": "agent-B-B2", "attributed": True}}

    monkeypatch.setattr(ID, "absolute_identity", fake)
    out = MID.hand_over_claims_for(
        st.root, instance_code=CODE, task_id=CODE, role="B", store=st, conductor=box,
        reason="B 一趟收工", by="task_exit:B")
    assert out.get("checked") is True, out
    assert out.get("handed_over") == [] and out.get("orphaned") == [], out
    assert out.get("settled") == [], out
    assert not str(_holder(st).get("released_at") or ""), _holder(st)
    assert _orphan_tasks(st) == [], _orphan_tasks(st)


def test_multiple_live_peers_get_a_deterministic_handover_not_orphans(tmp_path, monkeypatch):
    st, box = _ws(tmp_path)
    _manuscript(st)
    _claim(st)
    _task(st, CODE)
    _task(st, "t-000003", status="running", instance="B1")
    _task(st, "t-000004", status="running", instance="B2")

    def fake(store, role="", *, task_id=None, instance=None, actor="", read_roster=True):
        tid = str(task_id or "")
        return {"checked": True, "code": tid, "instance_code": tid,
                "task_id": tid, "role": "B",
                "display": {"instance": instance or "B", "actor": "agent-B", "attributed": True}}

    monkeypatch.setattr(ID, "absolute_identity", fake)
    out = MID.hand_over_claims_for(
        st.root, instance_code=CODE, task_id=CODE, role="B", store=st, conductor=box,
        reason="B 收工", by="task_exit:B")
    assert out.get("checked") is True, out
    assert out.get("handed_over") == [REL], out
    assert out.get("orphaned") == [], out
    assert str(_holder(st).get("instance_code") or "") == "t-000003", _holder(st)
    assert _orphan_tasks(st) == [], _orphan_tasks(st)


def test_same_roster_instance_resumed_can_adopt_its_own_claim(tmp_path, monkeypatch):
    st, box = _ws(tmp_path)
    _manuscript(st)
    _claim(st)
    _task(st, "t-000352", status="running", instance="B2")

    def fake(store, role="", *, task_id=None, instance=None, actor="", read_roster=True):
        return {"checked": True, "code": CODE, "instance_code": CODE,
                "task_id": str(task_id or ""), "role": "B",
                "display": {"instance": "B2", "actor": "agent-B-B2", "attributed": True}}

    monkeypatch.setattr(ID, "absolute_identity", fake)
    got = MR.adopt_claim(
        st.root, REL, owner="agent-B-B2", task_id="t-000352", role="B",
        why="同一实例接回自己的占用", instance_code=CODE, instance="B2",
        store=st, identity={"actor": "agent-B-B2", "instance": "B2",
                            "instance_code": CODE, "attributed": True})
    assert got.get("ok") is True, got
    assert str(_holder(st).get("task_id") or "") == "t-000352", _holder(st)


def test_orphan_claim_closure_reads_bits_reviewed_by_manuscript(tmp_path):
    """证据盲区：f-proof-000011 只在 bits.reviewed_by.manuscript，不在 manuscripts 映射。"""
    st, _box = _ws(tmp_path)
    seed_statement_row(
        st, stmt_id="000030", kind="theorem", status="active",
        statement_full="夹具：已签命题 30", proof_text="夹具证明", manuscripts={},
        bits=EB.bits_of(
            proof=True, proof_process="夹具", reviewed=True,
            reviewed_by={"verifier": "V", "verdict": "成立",
                         "manuscript": REL, "findings": [], "proof_sha256": "x"},
            origin="own_result", kind="theorem"))
    got = SB.orphan_claim_closure(st, REL)
    assert got.get("settled") is True and got.get("close") == "completed", got
