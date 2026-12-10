# -*- coding: utf-8 -*-
"""三处交接：计划归属 / 待签稿归属 / 审校归属都只认绝对编码。

业主口径（2026-12-09，逐字）：「凡是要识别产物归属哪个实例的地方都要用绝对编码」。

## 三处落点

| # | 写侧 | 判据键 | 老行（没有该格） |
|---|---|---|---|
| 1 | `agent_f/create_plan.py`：`attack_plans.created_by_task` | 台账号 | `state="unknown"`，不拿 `created_by` 兜底 |
| 2 | `agent_f/pending.py`：`artifacts` 那一行的 `task_id` ⇒ `producer_task_id` | 台账号 | `producer_task_id=""` ⇒ `unattributed` |
| 3 | `agent_loop.py`：`documents.reviewer_task_id` | 台账号 | `reviewer_task_id` 缺 ⇒ 读侧 unknown |

## 每处三条

- 正控：新行按编码判对；
- 反真空：把编码摘掉 ⇒ 落 `unknown`（不是"变成我的"或"变成别人的"）；
- 同名不同 task 不互认：展示名逐字相同（`agent-F-F2` / `agent-H`），台账号不同。

边界：全部 tmp 工作区；不读写 `projects/`；不调模型。
"""
from __future__ import annotations

import json
import pathlib
import sys
import types
from typing import Any, Mapping

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import agent_f as AF
from agentflow import agent_loop as AL
from agentflow import artifacts as A
from agentflow import claimanatomy as CA
from agentflow import identity as ID
from agentflow import manuscriptids as MID
from agentflow import ownership as OWN
from agentflow import proofregistry as PR
from agentflow import schema as S
from agentflow.agent_f import pending as FP
from agentflow.store import Store

BUDGET = {"max_rounds": 3, "max_parallel_subgoals": 2,
          "max_persist_attempts": 2, "max_depth": 2}
TASK_A = "t-000101"
TASK_B = "t-000102"
NAME = "agent-F-F2"          # 同一个展示名：两个父各自名下的第二个 F 逐字相同
AT = "2026-12-09T10:00:00+08:00"


def _ws(path: pathlib.Path) -> Store:
    st = Store(path / "ws")
    st.init()
    return st


def _agent(store: Store, task: str) -> AF.AgentF:
    """夹具：展示名相同、台账号也相同构造；实例级绝对编码显式给（= 出生号）。"""
    return AF.AgentF(
        store, config={"workspace_root": store.root}, actor=NAME,
        identity={"task_id": task, "role": "F", "actor": NAME,
                  "instance": "F2", "attributed": True,
                  "instance_code": task, "instance_checked": True})


def _sg(sid: str = "s1") -> dict[str, Any]:
    return {"sid": sid, "text": "子目标一", "owner": "F", "status": "todo",
            "evidence_ids": [], "experiment_ids": [], "proof_experiment_ids": [],
            "blocked_reason": "", "attempts": 0, "negation_kind": None,
            "testable": "能判：算出常数"}


def _plan_row(store: Store, pid: str) -> dict[str, Any]:
    return next(dict(r) for r in store.rows("attack_plans")
                if str(r.get("plan_id")) == str(pid))


def _strip_plan_code(store: Store, pid: str) -> dict[str, Any]:
    with store.tx("attack_plans", actor="test", note="anti-vacuum") as tx:
        row = tx.find("attack_plans", plan_id=pid)
        row.pop("instance_code", None)
        tx.upsert("attack_plans", row, note="anti-vacuum:drop-instance_code")
        return dict(row)


# ============================================================ ① 计划归属
def test_plan_positive_and_same_display_name_is_not_mutual_recognition(
        tmp_path: pathlib.Path) -> None:
    """正控 + 同名不同 task：同展示名，A 立 / A 推得动 / B 推不动、判重也分开。"""
    store = _ws(tmp_path)
    a, b = _agent(store, TASK_A), _agent(store, TASK_B)

    made = a.create_plan("难题一", "PK-A", subgoals=[_sg()], budget=dict(BUDGET))
    assert made.get("created") is True, made
    pid = str(made["plan_id"])
    row = _plan_row(store, pid)
    assert row["created_by"] == NAME, row
    assert row["instance_code"] == TASK_A, row
    # 记录格仍在（「哪一趟写的」），但它不是归属判据键。
    assert row["created_by_task"] == TASK_A, row

    # 正控：属主推得动。
    assert a.step(pid).get("plan_id") == pid

    # 同名不同实例（实例编码不同）：展示名逐字相同也不互认。
    with pytest.raises(AF.PlanError) as ei:
        b.step(pid)
    assert "plan_not_yours" in str(ei.value), str(ei.value)
    assert OWN.row_cells(row)["code"] == TASK_A

    # 判重也按实例编码：B 用同一个 problem_key 另立一条（不并进 A 的那条）。
    other = b.create_plan("难题一（同名另一实例）", "PK-A",
                          subgoals=[_sg()], budget=dict(BUDGET))
    assert other.get("created") is True, other
    assert other.get("plan_id") != pid, other
    assert _plan_row(store, str(other["plan_id"]))["instance_code"] == TASK_B


def test_plan_anti_vacuum_without_the_code_is_unknown_not_foreign(
        tmp_path: pathlib.Path) -> None:
    """反真空：把 `created_by_task` 摘掉 ⇒ unknown（既不是我的，也不是别人的）。"""
    store = _ws(tmp_path)
    a, b = _agent(store, TASK_A), _agent(store, TASK_B)
    pid = str(a.create_plan("难题", "PK-V", subgoals=[_sg()],
                            budget=dict(BUDGET))["plan_id"])

    row = _strip_plan_code(store, pid)
    got = a._plan_owner_of(row)
    assert got["state"] == "unknown", got
    assert got["owned"] is False and got["foreign"] is False, got
    assert "不拿 created_by" in str(got["why"]), got
    # unknown 不是 foreign：老计划仍推得动（兼容边界），读数是"判不了"。
    assert b.step(pid).get("plan_id") == pid


def test_plan_legacy_row_has_a_legacy_branch_not_a_name_fallback(
        tmp_path: pathlib.Path) -> None:
    """老行（只有 created_by）走 legacy 分支：unknown + 注明，不按名字判成谁的。"""
    store = _ws(tmp_path)
    a = _agent(store, TASK_A)
    with store.tx("attack_plans", actor="test", note="legacy") as tx:
        pid = tx.alloc_id("plan")
        tx.upsert("attack_plans", {
            "plan_id": pid, "problem": "老难题", "problem_key": "PK-LEGACY",
            "status": "open", "rounds": 0, "budget": dict(BUDGET),
            "subgoals": [_sg()], "history": [], "depth": 0,
            "best_partial": "", "created_by": NAME,
        })
    got = a._plan_owner_of(_plan_row(store, pid))
    assert got["state"] == "unknown", got
    assert "没有实例级绝对编码" in str(got["why"]), got


# ============================================================ ② 待签稿归属
def _manuscript(ws: pathlib.Path, mid: str) -> tuple[str, str]:
    rel = f"manuscripts/F/f-proof-{mid}.md"
    body = f"1. 取 ε>0，按定义逐点验证。（稿 {mid}）"
    sha = PR.proof_sha(body)
    fp = PR.proposition_fingerprint(f"证明：中心化引理（{mid}）")
    text = "\n".join([
        f"# F 的证明手稿：{mid}", "",
        f"- 正文sha：{sha}", f"- 命题指纹：{fp}",
        "- 命题类型：conjecture", f"- 登记时间：{AT}",
        f"- 标签：夹具 {mid}", f"- 版本：{AT}@{sha}", "",
        f"## 命题\n\n证明：中心化引理（{mid}）\n",
        f"## 证明\n\n{body}\n", "## 依赖\n\n（自足证明。）\n",
    ])
    path = ws / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return rel, body


def _record(ws: pathlib.Path, rel: str, *, task_id: str) -> None:
    # 台账行同时落记录格（task_id）与实例级绝对编码（本夹具：出生号 = 这一趟）。
    A.record(ws, path=rel, producer=NAME, kind="f-proof-manuscript",
             task_id=task_id, instance_code=task_id, instance="F2", at=AT,
             note="test:handover")


def _names(got: Mapping[str, Any]) -> list[str]:
    return [str(x.get("manuscript") or "") for x in (got.get("items") or ())]


def test_pending_positive_and_same_display_name_is_not_mutual_recognition(
        tmp_path: pathlib.Path) -> None:
    """正控 + 同名不同实例：两行展示名都是 F2，只按实例级绝对编码分。"""
    store = _ws(tmp_path)
    ws = pathlib.Path(store.root)
    rel_a, _ = _manuscript(ws, "000001")
    rel_b, _ = _manuscript(ws, "000002")
    _record(ws, rel_a, task_id=TASK_A)
    _record(ws, rel_b, task_id=TASK_B)

    got_a = FP.unsubmitted_reading(ws, owner_code=TASK_A, producer="F")
    got_b = FP.unsubmitted_reading(ws, owner_code=TASK_B, producer="F")
    assert _names(got_a) == [rel_a], got_a
    assert _names(got_b) == [rel_b], got_b
    assert str(got_a["rows"][0]["producer_instance_code"]) == TASK_A, got_a["rows"][0]
    assert str(got_b["rows"][0]["producer_instance_code"]) == TASK_B, got_b["rows"][0]
    # 记录格仍在（`producer_task_id`），但它不参与归属判定。
    assert str(got_a["rows"][0]["producer_task_id"]) == TASK_A, got_a["rows"][0]


def test_pending_anti_vacuum_without_the_code_goes_unattributed(
        tmp_path: pathlib.Path) -> None:
    """反真空：把台账行的 `instance_code` 摘掉 ⇒ unattributed（unknown），不拿 task 兜底。"""
    store = _ws(tmp_path)
    ws = pathlib.Path(store.root)
    rel, _ = _manuscript(ws, "000003")
    _record(ws, rel, task_id=TASK_A)

    ledger = ws / A.LEDGER_NAME
    rows = [json.loads(line) for line in ledger.read_text(encoding="utf-8").splitlines()
            if line.strip()]
    for row in rows:
        if str(row.get("path") or "") == rel:
            row.pop("instance_code", None)   # 记录格 task_id 留着，证明它不被兜底
    ledger.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
                      encoding="utf-8")

    got = FP.unsubmitted_reading(ws, owner_code=TASK_A, producer="F")
    assert int(got.get("count") or 0) == 0, got
    assert [str(x.get("manuscript") or "") for x in got["unattributed"]] == [rel], got
    assert "没有绝对编码" in str(got.get("why") or ""), got


# ============================================================ ②b 实例级绝对编码（2026-12-10）
#
# 业主口径：「口径中所有说绝对编码的地方都不是任务号，而应该是实例级绝对编码」。
# 下面几条成对：同一实例跨两个动作仍认 / 同名不同实例不互认 / 老行 unknown /
# 把键换回动作号 ⇒ 正控红。

INST_A = "t-000501"      # 实例级绝对编码（名册项出生号）
INST_B = "t-000502"
WRITE_ONE = "t-000601"   # 同一实例的两个动作号（记录格）
WRITE_TWO = "t-000602"


def test_pending_the_same_instance_across_two_actions_keeps_both_manuscripts(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """正控：同一个实例码写了两笔（两个动作号）⇒ 两次都算「我名下」。

    反真空：把 `producer_instance_code` 换成动作号（旧口径）⇒ 同一实例码一笔都对不上。
    """
    store = _ws(tmp_path)
    ws = pathlib.Path(store.root)
    rel_a, _ = _manuscript(ws, "000101")
    rel_b, _ = _manuscript(ws, "000102")
    A.record(ws, path=rel_a, producer=NAME, kind="f-proof-manuscript",
             task_id=WRITE_ONE, instance_code=INST_A, instance="F2", at=AT)
    A.record(ws, path=rel_b, producer=NAME, kind="f-proof-manuscript",
             task_id=WRITE_TWO, instance_code=INST_A, instance="F2", at=AT)

    got = FP.unsubmitted_reading(ws, owner_code=INST_A, producer="F")
    assert _names(got) == [rel_a, rel_b], got
    assert {str(x["producer_instance_code"]) for x in got["rows"]} == {INST_A}, got["rows"]

    # 反真空：归属键退回动作号 ⇒ 同一实例码对不上任何一行（正控红）。
    real = FP.manuscript_producer

    def _by_action(root: Any, rel: Any, **kw: Any) -> dict[str, Any]:
        one = dict(real(root, rel, **kw))
        one["producer_instance_code"] = str(one.get("producer_task_id") or "")
        return one

    monkeypatch.setattr(FP, "manuscript_producer", _by_action)
    red = FP.unsubmitted_reading(ws, owner_code=INST_A, producer="F")
    assert int(red.get("count") or 0) == 0, red


def test_claim_the_same_instance_across_two_actions_is_mine_and_old_rows_unknown(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """claims：同一实例跨两个动作 ⇒ mine；老登记没有实例码 ⇒ unknown；反真空退回动作号 ⇒ 红。"""
    st = _ws(tmp_path)
    mid = MID.claim_for_write(st.root, "manuscripts/F/f-proof-000201.md",
                              owner=NAME, task_id=WRITE_ONE,
                              instance_code=INST_A, instance="F2")
    assert mid["state"] == "free", mid
    again = MID.claim_for_write(st.root, "manuscripts/F/f-proof-000201.md",
                                owner=NAME, task_id=WRITE_TWO,
                                instance_code=INST_A, instance="F2")
    assert again["state"] == "mine", again
    assert again["holder"]["task_id"] == WRITE_TWO, again["holder"]
    assert again["holder"]["instance_code"] == INST_A, again["holder"]

    # 同名不同实例（码不同）⇒ 受控拒。
    other = MID.claim_for_write(st.root, "manuscripts/F/f-proof-000201.md",
                                owner=NAME, task_id=WRITE_TWO,
                                instance_code=INST_B, instance="F2")
    assert other["state"] == "other", other

    # 老登记：有动作记录、没有实例码；本笔有实例码、没有 store 可解析 ⇒ unknown。
    path = MID.claims_path(st.root)
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["claims"]["manuscripts/F/f-proof-000201.md"].pop("instance_code", None)
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    old = MID.claim_for_write(st.root, "manuscripts/F/f-proof-000201.md",
                              owner=NAME, task_id=WRITE_ONE,
                              instance_code=INST_A, instance="F2")
    assert old["state"] == "unknown", old
    assert "实例级绝对编码" in str(old.get("why") or ""), old

    # 反真空：关系判定退回只比动作号 ⇒ 同一实例的另一笔被判成别人的（正控红）。
    def _by_action(holder, *, owner, task_id, instance_code="", store=None, role=""):
        held = str((holder or {}).get("task_id") or "")
        mine = str(task_id or "")
        if not held or not mine:
            return "same"
        return "same" if held == mine else "foreign"

    monkeypatch.setattr(MID, "_claim_relation", _by_action)
    # 盘上那一笔已经被上面的 unknown 挡住没写；先按实例码重新登记一笔。
    MID.claim_for_write(st.root, "manuscripts/F/f-proof-000202.md",
                        owner=NAME, task_id=WRITE_ONE, instance_code=INST_A)
    red = MID.claim_for_write(st.root, "manuscripts/F/f-proof-000202.md",
                              owner=NAME, task_id=WRITE_TWO, instance_code=INST_A)
    assert red["state"] == "other", red


# ============================================================ ③ 审校归属
class _Loop:
    def __init__(self, store: Store, *, task_id: str = "t-000500",
                 instance: str = "H1") -> None:
        self.store = store
        self.role = "H"
        self.my_task_id = task_id
        self.instance = instance


def _doc(store: Store, doc_id: str = "0000") -> dict[str, Any]:
    row = S.Document(doc_id=doc_id, kind="paper", title="手稿",
                     status="in_review",
                     claims=[{"claim_id": "claim-1", "text": "一条断言",
                              "citations": ["lit:000000"],
                              "evidence_kind": "heuristic", "section": "§1"}],
                     review_verdict="", reviewed_at="", reviewed_by="",
                     created_at=AT)
    row.validate()
    with store.tx("documents", actor="agent-H", note="fixture") as tx:
        tx.upsert("documents", row.to_dict(), note="fixture")
    return row.to_dict()


def _doc_now(store: Store, doc_id: str = "0000") -> dict[str, Any]:
    return next(dict(r) for r in store.rows("documents")
                if str(r.get("doc_id")) == doc_id)


def _review_step(doc_id: str, verdict: str, revision_hash: str) -> Any:
    return types.SimpleNamespace(
        shape="tool",
        payload={"name": "review.report", "args": {"doc_id": doc_id}},
        result={"tool": "review.report", "ok": True,
                "data": {"doc_id": doc_id, "verdict": verdict,
                         "revision_hash": revision_hash}})


def test_review_positive_writes_reviewer_task_id(tmp_path: pathlib.Path) -> None:
    """正控：`review.report` 与 open finding 两条写回都落身份格 + 记录格。"""
    store = _ws(tmp_path)
    _doc(store)
    loop = _Loop(store)
    row = _doc_now(store)
    note = AL._write_report_axis(
        loop, {"doc_id": "0000", "verdict": "rejected",
               "revision_hash": CA.revision_hash(row)},
        run_started="")
    assert "已回写" in note, note
    row = _doc_now(store)
    assert row["reviewed_by"] == "agent-H", row
    # 顶层 H（没有父）：出生号 = 本趟动作号，身份格因此与记录格同值。
    assert row["reviewer_instance_code"] == "t-000500", row
    assert row["reviewer_task_id"] == "t-000500", row

    # open findings 那一支（`_stamp_open_finding_axis`）也写同一个绝对编码。
    with store.tx("review_findings", actor="agent-H", note="fixture") as tx:
        tx.upsert("review_findings", {
            "finding_id": "000001", "doc_id": "0000", "status": "open",
            "level": "warning", "kind": "inconsistent_number",
            "target": "claim-1", "evidence": "夹具：读数对不上",
            "message": "§3 的数值与 exp:000002 对不上",
            "created_at": "2099-01-01T00:00:00+08:00",
        }, note="fixture")
    note2 = AL._stamp_open_finding_axis(loop)
    assert "open finding" in note2, note2
    assert _doc_now(store)["reviewer_instance_code"] == "t-000500", _doc_now(store)
    assert _doc_now(store)["reviewer_task_id"] == "t-000500", _doc_now(store)


def test_review_same_display_name_two_instances_are_not_mutual_recognition(
        tmp_path: pathlib.Path) -> None:
    """同名不同实例：`reviewed_by` 都是 agent-H，读侧只认实例级编码格。"""
    store = _ws(tmp_path)
    _doc(store, "0000")
    _doc(store, "0001")
    with store.tx("documents", actor="agent-H", note="fixture") as tx:
        one = tx.find("documents", doc_id="0000")
        one["reviewed_by"] = "agent-H"
        # 记录格（哪一趟审的）与实例编码格分开：读侧只认后者。
        one["reviewer_task_id"] = "t-000601"
        one["reviewer_instance_code"] = "t-000501"
        tx.upsert("documents", one, note="fixture")
        two = tx.find("documents", doc_id="0001")
        two["reviewed_by"] = "agent-H"
        two["reviewer_task_id"] = "t-000602"
        two["reviewer_instance_code"] = "t-000502"
        tx.upsert("documents", two, note="fixture")

    first = OWN.row_cells(_doc_now(store, "0000"))
    second = OWN.row_cells(_doc_now(store, "0001"))
    assert first["code"] == "t-000501", first
    assert second["code"] == "t-000502", second
    assert first["code"] != second["code"], (first, second)
    # 老行只有 `reviewer_task_id`（动作级记录格）⇒ 判不了，不拿它顶成实例编码。
    legacy = OWN.row_cells({"doc_id": "0002", "reviewed_by": "agent-H",
                            "reviewer_task_id": "t-000603"})
    assert legacy["code"] == "", legacy


def test_review_anti_vacuum_without_the_code_is_unknown(tmp_path: pathlib.Path) -> None:
    """反真空：老行只有 reviewed_by ⇒ 读侧 code 空、why 注明不拿名字兜底。"""
    got = OWN.row_cells({"doc_id": "0000", "reviewed_by": "agent-H"})
    assert got["checked"] is True, got
    assert got["code"] == "" and got["source"] == "", got
    assert "没有绝对编码" in str(got["why"]), got


# ============================================================ ③b 审校身份（2026-12-10）
def _h_instance(store: Store, *, parent: str, name: str, task_id: str,
                reuse: str = "") -> None:
    """一条 H 任务行 + 名册项（父 = `parent`，名 = `name`）。"""
    with store.tx("tasks", actor="fixture") as tx:
        tx.upsert("tasks", {
            "task_id": task_id, "role": "H", "action": "review_report",
            "called_by": "D", "parent_task_id": parent, "depth": 2,
            "input_key": f"h@{task_id}", "status": "running", "outcome": None,
            "refusal_reason": None, "instance": name, "detail": "夹具：H 实例",
            "error": None, "started_at": AT, "ended_at": None, "tokens": 0,
            "usd": 0.0, "artifacts": [], "inputs": [],
        }, note="fixture:h-instance")
    from agentflow import secretary as SEC

    SEC.Secretary("D", root=store.root, store=store).roster_add(
        owner=parent, role="H", task_id=task_id, brief=name, reuse=reuse)


def _review_once(loop: _Loop, store: Store, doc_id: str) -> str:
    row = _doc_now(store, doc_id)
    return AL._write_report_axis(
        loop, {"doc_id": doc_id, "verdict": "rejected",
               "revision_hash": CA.revision_hash(row)}, run_started="")


def test_review_the_same_instance_across_two_actions_keeps_one_identity(
        tmp_path: pathlib.Path) -> None:
    """正控：同一 H 实例审了两趟（两个动作号）⇒ 身份码相同、记录格不同。"""
    store = _ws(tmp_path)
    _doc(store, "0000")
    _doc(store, "0001")
    _h_instance(store, parent="t-000900", name="H1", task_id="t-000901")
    _h_instance(store, parent="t-000900", name="H1", task_id="t-000902",
                reuse="H1")
    one = _Loop(store, task_id="t-000901", instance="H1")
    two = _Loop(store, task_id="t-000902", instance="H1")
    assert "已回写" in _review_once(one, store, "0000"), _doc_now(store, "0000")
    assert "已回写" in _review_once(two, store, "0001"), _doc_now(store, "0001")

    first, second = _doc_now(store, "0000"), _doc_now(store, "0001")
    assert first["reviewer_instance_code"] == second["reviewer_instance_code"] == "t-000901", (
        first.get("reviewer_instance_code"), second.get("reviewer_instance_code"))
    assert first["reviewer_task_id"] == "t-000901", first
    assert second["reviewer_task_id"] == "t-000902", second
    assert OWN.row_cells(first)["code"] == OWN.row_cells(second)["code"] == "t-000901"


def test_review_same_display_name_two_instances_have_different_codes(
        tmp_path: pathlib.Path) -> None:
    """同名（都是 H1）不同实例（不同父）⇒ 身份码不同、不互认。"""
    store = _ws(tmp_path)
    _doc(store, "0000")
    _doc(store, "0001")
    _h_instance(store, parent="t-000910", name="H1", task_id="t-000911")
    _h_instance(store, parent="t-000920", name="H1", task_id="t-000921")
    _review_once(_Loop(store, task_id="t-000911", instance="H1"), store, "0000")
    _review_once(_Loop(store, task_id="t-000921", instance="H1"), store, "0001")
    first, second = _doc_now(store, "0000"), _doc_now(store, "0001")
    assert first["reviewed_by"] == second["reviewed_by"] == "agent-H", (first, second)
    assert first["reviewer_instance_code"] == "t-000911", first
    assert second["reviewer_instance_code"] == "t-000921", second
    assert ID.same_task(first["reviewer_instance_code"],
                        second["reviewer_instance_code"]) == "foreign"


def test_review_anti_vacuum_switching_the_identity_back_to_the_task_turns_it_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空（真跑）：身份格换回 `reviewer_task_id` ⇒ 同一实例两趟读成两个审者。"""
    store = _ws(tmp_path)
    _doc(store, "0000")
    _doc(store, "0001")
    _h_instance(store, parent="t-000900", name="H1", task_id="t-000901")
    _h_instance(store, parent="t-000900", name="H1", task_id="t-000902",
                reuse="H1")

    monkeypatch.setattr(AL, "_reviewer_codes",
                        lambda loop: (str(loop.my_task_id), str(loop.my_task_id)))
    _review_once(_Loop(store, task_id="t-000901", instance="H1"), store, "0000")
    _review_once(_Loop(store, task_id="t-000902", instance="H1"), store, "0001")
    first, second = _doc_now(store, "0000"), _doc_now(store, "0001")
    assert first["reviewer_instance_code"] == "t-000901", first
    assert second["reviewer_instance_code"] == "t-000902", second
    # ① 的正控在这一档必红：同一实例两趟的身份码不同了。
    assert first["reviewer_instance_code"] != second["reviewer_instance_code"]
