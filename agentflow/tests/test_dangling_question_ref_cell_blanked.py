# -*- coding: utf-8 -*-
"""判据：`repair --fix-dangling-question-ref` 把悬空的 `for_question_id` 清空。

## 现场（2026-12-12，`temp/inherit4probe/REPORT.md` §3）

目标 `experiments 000141` 的 `for_question_id='000000'`，而 `research_questions` 按设计
不继承（目标 0 行）⇒ `verify` 唯一 error `dangling_question_ref`。本命令只清这一格
（旧值进快照与账），不动别的行、不动别的格。

## 这一组（成对：正控 + 反真空）

| # | 造什么 | 期望 |
|---|---|---|
| a | dry-run | 只计划那一格；`verify` 仍是 error 1；文件字节一个都不动 |
| b | `--apply` | `for_question_id` 变 `None`；`verify` error 1 → 0；别的行一字未动；快照与账都落 |
| c | 再跑一次 | `changes == 0`（幂等），文件字节不再变 |
| d | 反真空 | 指向在册问题的那一行不进处置面（不是「所有非空都清」） |
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import sys

SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from agentflow import danglingquestionrepair as DQR                  # noqa: E402
from agentflow import schema as S                                    # noqa: E402
from agentflow import verify as V                                    # noqa: E402
from agentflow.store import Store                                    # noqa: E402

TS = "2026-12-12T00:00:00+08:00"
CODE_HASH = "a" * 64


def _exp(eid: str, question: str | None) -> dict:
    return S.Experiment(
        experiment_id=eid, claim=f"夹具命题 {eid}", claim_key=f"dangling-{eid}",
        method="numeric", result="inconclusive", evidence_kind="heuristic",
        negation_kind="not_proved", code_path="code/probe.py", code_hash=CODE_HASH,
        created_at=TS, created_by="agent-E-E1", owner_task="t-000010",
        owner_instance="E1", owner_instance_code="t-000010",
        for_question_id=question).to_dict()


def _question(qid: str) -> dict:
    return {"question_id": qid, "question": f"夹具问题 {qid}", "origin": "D",
            "kind": "gap", "status": "open", "priority": "medium",
            "created_at": TS, "updated_at": TS}


def _ws(tmp_path: pathlib.Path) -> tuple[Store, pathlib.Path]:
    root = tmp_path / "ws"
    (root / "data").mkdir(parents=True, exist_ok=True)
    payloads = {
        "experiments": {"schema_version": S.SCHEMA_VERSION, "rows": [
            _exp("000141", "000000"),      # 悬空：research_questions 里没有 000000
            _exp("000002", None),          # 本来就没有指向
            _exp("000003", "000001"),      # 指向在册问题 ⇒ 不进处置面
        ]},
        "research_questions": {"schema_version": S.SCHEMA_VERSION,
                               "rows": [_question("000001")]},
    }
    for table, payload in payloads.items():
        with open(root / "data" / f"{table}.json", "w", encoding="utf-8",
                  newline="\n") as fh:
            fh.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    return Store(root), root


def _sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _dangling(store: Store) -> list[str]:
    rep = V.verify_all(store)
    return [str(one.row_id) for one in rep.issues
            if one.level == "error" and one.code == "dangling_question_ref"]


def _row_of(st: Store, eid: str) -> dict:
    return next(dict(r) for r in st.rows("experiments")
                if str(r.get("experiment_id")) == eid)


# ---------------------------------------------------------------- a：dry-run
def test_a_dry_run_plans_one_cell_and_writes_nothing(tmp_path: pathlib.Path) -> None:
    """a：dry-run 只计划 000141 那一格；verify 仍是 error 1；文件字节不变。"""
    st, root = _ws(tmp_path)
    before = _sha(root / "data" / "experiments.json")
    assert _dangling(st) == ["000141"], "夹具本身要有一条悬空"
    out = DQR.repair_dangling_question_refs(root, st, apply=False)

    assert out["checked"] is True, out
    assert out["applied"] is False and out["changes"] == 1, out
    assert [(one["table"], one["id"], one["from"]) for one in out["planned"]] == [
        ("experiments", "000141", "000000")], out["planned"]
    assert _sha(root / "data" / "experiments.json") == before
    assert not (root / DQR.REPAIR_LEDGER_REL).exists()
    assert _dangling(st) == ["000141"], "dry-run 不许把 verify 读数改掉"


# ---------------------------------------------------------------- b：apply
def test_b_apply_blanks_the_cell_and_clears_the_verify_error(
        tmp_path: pathlib.Path) -> None:
    """b：apply 把那一格置空；verify error 1 → 0；别的行一字未动；快照与账都落。"""
    st, root = _ws(tmp_path)
    others = {eid: _row_of(st, eid) for eid in ("000002", "000003")}
    out = DQR.repair_dangling_question_refs(root, st, apply=True)

    assert out["checked"] is True and out["applied"] is True, out
    assert out["written"] == ["experiments:000141"], out
    assert out["unmoved"] == [] and out["problems"] == [], out
    assert _row_of(st, "000141")["for_question_id"] is None
    for eid, before in others.items():
        assert _row_of(st, eid) == before, eid
    assert _dangling(st) == [], "apply 之后 verify 不许再有 dangling_question_ref"
    assert len(st.rows("experiments")) == 3
    for one in out["snapshot"]:
        assert (root / one).is_file(), one
    assert (root / out["ledger"]).is_file(), out["ledger"]


# ---------------------------------------------------------------- c：幂等
def test_c_a_second_apply_is_a_no_op(tmp_path: pathlib.Path) -> None:
    """c：清完再跑一次 ⇒ 0 变化，文件字节不再动。"""
    st, root = _ws(tmp_path)
    first = DQR.repair_dangling_question_refs(root, st, apply=True)
    assert first["written"] == ["experiments:000141"], first
    after_first = _sha(root / "data" / "experiments.json")

    second = DQR.repair_dangling_question_refs(root, st, apply=True)
    assert second["checked"] is True and second["applied"] is False, second
    assert second["changes"] == 0, second
    assert _sha(root / "data" / "experiments.json") == after_first
