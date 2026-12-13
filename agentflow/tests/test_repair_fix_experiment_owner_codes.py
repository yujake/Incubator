# -*- coding: utf-8 -*-
"""判据：`repair --fix-experiment-owner-codes` 只改「台账推得出出生号」的身份格。

## 现场（2026-12-12，`temp/void-ownership/REPORT.md`）

`experiments.owner_instance_code` 是行级归属的判据键，而盘上有行把它写成了台账号
（首趟行上两值同形；继承行带的是源工作区的任务号）。本命令的处置面是
「现值是本工作区的台账号，且 `tasks` + `out/roster/` 推得出这一行的出生号」。

## 这一组（成对）

| # | 造什么 | 期望 |
|---|---|---|
| a | dry-run 扫一遍 | `changes` 只数能修的那一行；`data/experiments.json` 字节一个都不动 |
| b | `--apply` | 只改能修的那一行（改成出生号）；已正确 / 判不了 / 无身份格的行一格不动；落账 |
| c | 再跑一次 | `changes == 0`（幂等），文件字节不再变 |
"""
from __future__ import annotations

import hashlib
import pathlib
import sys

SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from agentflow import schema as S                                  # noqa: E402
from agentflow import secretary as SEC                             # noqa: E402
from agentflow.agent_e import repair_owner_codes as ROC            # noqa: E402
from agentflow.store import Store                                  # noqa: E402

PARENT = "t-000001"
BIRTH = "t-000010"
LATER = "t-000020"
GHOST = "t-000999"
TS = "2026-12-12T00:00:00+08:00"


def _task(st: Store, task_id: str, role: str, parent: str | None) -> None:
    with st.tx("tasks", actor="test") as tx:
        tx.upsert("tasks", {
            "task_id": task_id, "role": role, "action": "",
            "called_by": "M" if parent is None else "D",
            "parent_task_id": parent, "depth": 1 if parent is None else 2,
            "input_key": task_id, "status": "running", "outcome": None,
            "started_at": TS, "ended_at": None, "detail": "跑着", "instance": "",
        })


def _row(st: Store, eid: str, *, owner_task: str, code: str) -> None:
    row = S.Experiment(
        experiment_id=eid, claim="身份格修复的夹具命题", claim_key=f"fix-owner-{eid}",
        method="numeric", result="inconclusive", evidence_kind="heuristic",
        negation_kind="not_proved", code_path="code/probe.py",
        code_hash="a" * 64, created_at=TS, created_by="agent-E-E1",
        owner_task=owner_task, owner_instance="E1", owner_instance_code=code,
    )
    with st.tx("experiments", actor="test", note="fixture") as tx:
        tx.upsert("experiments", row.to_dict())


def _ws(tmp_path: pathlib.Path) -> tuple[Store, pathlib.Path]:
    root = tmp_path / "ws"
    st = Store(root)
    st.init()
    _task(st, PARENT, "D", None)
    _task(st, BIRTH, "E", PARENT)
    _task(st, LATER, "E", PARENT)
    sec = SEC.Secretary("D", root=st.root, store=st)
    made = sec.roster_add(owner=PARENT, role="E", task_id=BIRTH, brief="第一件活",
                          want_name="E1")
    assert made.get("problem") == "", made
    again = sec.roster_add(owner=PARENT, role="E", task_id=LATER, brief="第二件活",
                           reuse="E1")
    assert str(again.get("name") or "") == "E1", again
    # 000001：第二趟写的行，身份格是台账号 ⇒ 能修（出生号 = BIRTH）。
    _row(st, "000001", owner_task=LATER, code=LATER)
    # 000002：已经是出生号 ⇒ 不动。
    _row(st, "000002", owner_task=LATER, code=BIRTH)
    # 000003：台账里没有这一趟（继承行 / 死号）⇒ 判不了。
    _row(st, "000003", owner_task=GHOST, code=GHOST)
    # 000004：码不是本工作区的台账号 ⇒ 判不了（推不出它原本指谁）。
    _row(st, "000004", owner_task=LATER, code="t-000777")
    return st, root


def _sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _by_id(plan: list[dict]) -> dict[str, str]:
    return {str(one["id"]): str(one["status"]) for one in plan}


# ---------------------------------------------------------------- a：dry-run
def test_a_dry_run_plans_only_the_derivable_row_and_writes_nothing(
        tmp_path: pathlib.Path) -> None:
    """a：dry-run 只计划能修的那一行；文件字节不变。"""
    st, root = _ws(tmp_path)
    before = _sha(root / "data" / "experiments.json")
    out = ROC.repair_owner_codes(root, st, apply=False)

    assert out["checked"] is True, out
    assert out["applied"] is False and out["changes"] == 1, out
    assert _by_id(out["repaired"]) == {"000001": ROC.PLAN_REPAIRED}, out["repaired"]
    assert _by_id(out["correct"]) == {"000002": ROC.PLAN_CORRECT}, out["correct"]
    assert _by_id(out["unrepairable"]) == {"000003": ROC.PLAN_UNREPAIRABLE,
                                           "000004": ROC.PLAN_UNREPAIRABLE}
    assert out["no_code"] == [], out["no_code"]
    assert _sha(root / "data" / "experiments.json") == before
    assert not (root / "data" / "repair-experiment-owner-codes.jsonl").exists()
    assert [one["id"] for one in out["repaired"]] == ["000001"]
    assert out["repaired"][0]["to"] == BIRTH, out["repaired"][0]


# ---------------------------------------------------------------- b：apply
def test_b_apply_moves_only_the_derivable_row_and_lands_a_ledger(
        tmp_path: pathlib.Path) -> None:
    """b：apply 只改能修的那一行；其余三行一格不动；快照与账都落。"""
    st, root = _ws(tmp_path)
    out = ROC.repair_owner_codes(root, st, apply=True)

    assert out["checked"] is True and out["applied"] is True, out
    assert out["written"] == ["000001"], out
    assert out["unmoved"] == [] and out["problems"] == [], out
    rows = {str(r.get("experiment_id")): dict(r) for r in st.rows("experiments")}
    assert rows["000001"]["owner_instance_code"] == BIRTH, rows["000001"]
    assert rows["000001"]["owner_task"] == LATER, rows["000001"]      # 记录格不动
    assert rows["000002"]["owner_instance_code"] == BIRTH, rows["000002"]
    assert rows["000003"]["owner_instance_code"] == GHOST, rows["000003"]
    assert rows["000004"]["owner_instance_code"] == "t-000777", rows["000004"]
    assert (root / out["snapshot"]).is_file(), out["snapshot"]
    assert (root / out["ledger"]).is_file(), out["ledger"]


# ---------------------------------------------------------------- c：幂等
def test_c_a_second_apply_is_a_no_op(tmp_path: pathlib.Path) -> None:
    """c：修完再跑一次 ⇒ 0 变化，文件字节不再动。"""
    st, root = _ws(tmp_path)
    first = ROC.repair_owner_codes(root, st, apply=True)
    assert first["written"] == ["000001"], first
    after_first = _sha(root / "data" / "experiments.json")

    second = ROC.repair_owner_codes(root, st, apply=True)
    assert second["checked"] is True and second["applied"] is False, second
    assert second["changes"] == 0, second
    assert _sha(root / "data" / "experiments.json") == after_first
