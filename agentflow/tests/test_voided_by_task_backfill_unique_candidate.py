# -*- coding: utf-8 -*-
"""判据：`repair --backfill-voided-by-task` 只在「唯一候选」时补 `voided_by_task`。

## 现场（2026-12-12，`temp/inherit4probe/REPORT.md` §4 ②）

目标 33 条 voided 里 27 条只缺 `voided_by_task`，而它们的 `voided_at` 落在继承链上
更早的那几代（`my-research-1` / `-2`）。本命令按「`voided_at` 逐字相等」去找那一次
撤销，再用事件写入时刻去对那一刻的任务窗口；恰好 1 个候选才写。

## 这一组（成对：正控 + 反真空）

| # | 造什么 | 期望 |
|---|---|---|
| a | dry-run | 唯一候选那一行会补；两趟并发的那一行记 `unrepairable` 并列出候选；只有修复重写的那一行记 0 事件；已带格的那一行跳过 |
| b | `--apply` | 只改 `voided_by_task` 一格，其余五格逐字不变；行数不变；快照与账都落 |
| c | 再跑一次 | `changes == 0`、`applied is False`（幂等），文件字节不再动 |
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import sys

SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from agentflow import schema as S                                   # noqa: E402
from agentflow import voidedtaskbackfill as VTB                     # noqa: E402
from agentflow.store import Store                                   # noqa: E402

CODE_HASH = "a" * 64
T1 = "2026-12-12T12:00:00+08:00"
T2 = "2026-12-12T13:00:00+08:00"
T3 = "2026-12-12T14:00:00+08:00"


def _voided(eid: str, at: str, **kw) -> dict:
    """一条能过 `validate_table` 的 voided 行（`voided_by_task` 按参数留空）。"""
    fields = {
        "experiment_id": eid, "claim": f"夹具命题 {eid}",
        "claim_key": f"backfill-{eid}", "method": "numeric",
        "result": "inconclusive", "evidence_kind": "heuristic",
        "negation_kind": "not_proved", "code_path": "code/probe.py",
        "code_hash": CODE_HASH, "created_at": T1, "created_by": "agent-E-E1",
        "owner_task": "t-000010", "owner_instance": "E1",
        "owner_instance_code": "t-000010",
        "status": "voided", "voided_by": "agent-E-E1", "voided_at": at,
        "void_reason": "夹具：脚本改了", "void_reason_code": "run_failed",
        "voided_code_to": CODE_HASH, "voided_by_task": "",
    }
    fields.update(kw)
    return S.Experiment(**fields).to_dict()


def _event(eid: str, at: str, *, note: str, seq: int) -> dict:
    return {"schema_version": S.SCHEMA_VERSION, "seq": seq, "ts": at,
            "actor": "agent-E-E1", "op": "upsert", "note": note,
            "table": "experiments",
            "row": {"experiment_id": eid, "status": "voided", "voided_at": at}}


def _task(task_id: str, started: str, ended: str, role: str = "E") -> dict:
    return {"task_id": task_id, "role": role, "action": "",
            "called_by": "D", "parent_task_id": "t-000001", "depth": 2,
            "input_key": task_id, "status": "done", "outcome": "ok",
            "started_at": started, "ended_at": ended, "detail": "跑完", "instance": ""}


def _chain(tmp_path: pathlib.Path, root: pathlib.Path) -> pathlib.Path:
    """造一代祖先：事件日志 + 任务台账，并把目标工作区的继承台账指过去。"""
    src = tmp_path / "src-ws"
    (src / "data").mkdir(parents=True, exist_ok=True)
    events = [
        _event("000001", T1, note="experiment:000001:void:code_changed", seq=1),
        _event("000002", T2, note="experiment:000002:void:code_changed", seq=2),
        # 只有一次「修复再写一遍」：那不是一次撤销 ⇒ 000003 应记 0 事件。
        _event("000003", T3, note="repair:down-graded:000003", seq=3),
    ]
    with open(src / "data" / "events.jsonl", "w", encoding="utf-8",
              newline="\n") as fh:
        for one in events:
            fh.write(json.dumps(one, ensure_ascii=False) + "\n")
    tasks = {"schema_version": S.SCHEMA_VERSION, "rows": [
        _task("t-000010", "2026-12-12T11:59:00+08:00", "2026-12-12T12:01:00+08:00"),
        _task("t-000020", "2026-12-12T12:59:00+08:00", "2026-12-12T13:01:00+08:00"),
        _task("t-000021", "2026-12-12T12:58:00+08:00", "2026-12-12T13:02:00+08:00"),
    ]}
    with open(src / "data" / "tasks.json", "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(tasks, ensure_ascii=False, indent=2) + "\n")
    ledger = {"schema_version": S.SCHEMA_VERSION,
              "sources": {str(src): {"files": {}}}}
    with open(root / "data" / "inherit-ledger.json", "w", encoding="utf-8",
              newline="\n") as fh:
        fh.write(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n")
    return src


def _ws(tmp_path: pathlib.Path) -> tuple[Store, pathlib.Path, pathlib.Path]:
    """目标工作区：四行 voided 直接落盘（不经 `store.tx`）—— 继承进来的行就是这种
    形态：本工作区的 `events.jsonl` 里没有它们（真机上那一份是 0 字节）。"""
    root = tmp_path / "ws"
    (root / "data").mkdir(parents=True, exist_ok=True)
    rows = [
        _voided("000001", T1),
        _voided("000002", T2),
        _voided("000003", T3),
        _voided("000004", T1, voided_by_task="t-000010",
                voided_by_instance_code="t-000010"),
    ]
    with open(root / "data" / "experiments.json", "w", encoding="utf-8",
              newline="\n") as fh:
        fh.write(json.dumps({"schema_version": S.SCHEMA_VERSION, "rows": rows},
                            ensure_ascii=False, indent=2) + "\n")
    with open(root / "data" / "events.jsonl", "w", encoding="utf-8",
              newline="\n") as fh:
        fh.write("")
    return Store(root), root, _chain(tmp_path, root)


def _sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _by_id(plan: list[dict]) -> dict[str, str]:
    return {str(one["id"]): str(one["status"]) for one in plan}


def _row(st: Store, eid: str) -> dict:
    return next(dict(r) for r in st.rows("experiments")
                if str(r.get("experiment_id")) == eid)


# ---------------------------------------------------------------- a：dry-run
def test_a_dry_run_fills_only_the_unique_candidate(
        tmp_path: pathlib.Path) -> None:
    """a：唯一候选 ⇒ planned；两趟并发 ⇒ 判不了并列出候选；只有修复重写 ⇒ 0 事件。"""
    st, root, _src = _ws(tmp_path)
    before = _sha(root / "data" / "experiments.json")
    out = VTB.backfill_voided_by_task(root, st, apply=False)

    assert out["checked"] is True, out
    assert out["missing"] == 3 and out["changes"] == 1, out
    assert _by_id(out["planned"]) == {"000001": VTB.PLANNED}, out["planned"]
    assert _by_id(out["skipped"]) == {"000004": VTB.SKIPPED}, out["skipped"]
    assert _by_id(out["unrepairable"]) == {"000002": VTB.UNREPAIRABLE,
                                          "000003": VTB.UNREPAIRABLE}, out
    assert out["planned"][0]["task_id"] == "t-000010", out["planned"][0]
    two = next(one for one in out["unrepairable"] if one["id"] == "000002")
    assert two["candidates"] == ["t-000020", "t-000021"], two
    assert "≥2" in two["why"], two
    three = next(one for one in out["unrepairable"] if one["id"] == "000003")
    assert "0 个候选" in three["why"], three
    assert _sha(root / "data" / "experiments.json") == before
    assert not (root / VTB.REPAIR_LEDGER_REL).exists()


# ---------------------------------------------------------------- b：apply
def test_b_apply_moves_one_cell_only(tmp_path: pathlib.Path) -> None:
    """b：只改 `voided_by_task`；其余五格逐字不变；行数不变；快照与账都落。"""
    st, root, _src = _ws(tmp_path)
    before = {eid: _row(st, eid) for eid in ("000001", "000002", "000003", "000004")}
    out = VTB.backfill_voided_by_task(root, st, apply=True)

    assert out["checked"] is True and out["applied"] is True, out
    assert out["written"] == ["000001"], out
    assert out["unmoved"] == [] and out["problems"] == [], out
    row = _row(st, "000001")
    assert row["voided_by_task"] == "t-000010", row
    for name in VTB.UNTOUCHED_CELLS:
        assert row.get(name) == before["000001"].get(name), name
    for eid in ("000002", "000003", "000004"):
        assert _row(st, eid) == before[eid], eid
    assert len(st.rows("experiments")) == 4
    assert (root / out["snapshot"]).is_file(), out["snapshot"]
    assert (root / out["ledger"]).is_file(), out["ledger"]


# ---------------------------------------------------------------- c：幂等
def test_c_a_second_apply_is_a_no_op(tmp_path: pathlib.Path) -> None:
    """c：补完再跑一次 ⇒ 0 变化，文件字节不再动。"""
    st, root, _src = _ws(tmp_path)
    first = VTB.backfill_voided_by_task(root, st, apply=True)
    assert first["written"] == ["000001"], first
    after_first = _sha(root / "data" / "experiments.json")

    second = VTB.backfill_voided_by_task(root, st, apply=True)
    assert second["checked"] is True and second["applied"] is False, second
    assert second["missing"] == 2 and second["changes"] == 0, second
    assert _sha(root / "data" / "experiments.json") == after_first
