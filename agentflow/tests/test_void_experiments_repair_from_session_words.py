# -*- coding: utf-8 -*-
"""判据：`repair --void-experiments` 按源会话里的原话补落那 8 条撤销。

## 现场（2026-12-12，`temp/inherit4probe/REPORT.md` §4 ①）

源工作区的会话流里有 17 次 `verify.void_experiment`、8 个实验号、0 次落库；那 8 行
至今 `active`。本命令把「模型自己判过、但撤销没落库」的行按原话补落。

## 这一组（成对：正控 + 反真空）

| # | 造什么 | 期望 |
|---|---|---|
| a | dry-run | 只计划那一条有原话、有身份码、理由码在词表里的行；文件字节一个都不动 |
| b | `--apply` | 五格 + `voided_by_task` 齐；其余行一格不动；行数不变；快照与账都落 |
| c | 再跑一次 | `changes == 0`、`applied is False`、文件字节不再变（幂等） |
| d | 反真空：缺 `why` / 没身份码 / 无调用 / 理由码越界 / 主键不存在 | 各自记 `unrepairable`，一个字节不写 |
| e | 反真空：已经 voided 的行 | 记 `skipped`，不重复撤 |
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
from agentflow import voidexperimentsrepair as VER                  # noqa: E402
from agentflow.store import Store                                   # noqa: E402

TS = "2026-12-12T12:00:00+08:00"
CODE_HASH = "a" * 64
TASK = "t-000010"


def _exp(st: Store, eid: str, **kw) -> None:
    """一行能过 `validate_table` 的最小实验行（归属三格按参数盖）。"""
    fields = {
        "experiment_id": eid, "claim": f"夹具命题 {eid}",
        "claim_key": f"fix-void-{eid}", "method": "numeric",
        "result": "inconclusive", "evidence_kind": "heuristic",
        "negation_kind": "not_proved", "code_path": "code/probe.py",
        "code_hash": CODE_HASH, "created_at": TS, "created_by": "agent-E-E1",
        "owner_task": TASK, "owner_instance": "E1", "owner_instance_code": TASK,
    }
    fields.update(kw)
    row = S.Experiment(**fields)
    with st.tx("experiments", actor="test", note="fixture") as tx:
        tx.upsert("experiments", row.to_dict())


def _call(eid: str, *, why: str = "实验没跑成：夹具原话。", code: str = "run_failed",
          task: str = TASK, ts: str = "2026-12-12T11:28:58+08:00") -> dict:
    """一行 `agent_step`：载荷名是 `verify.void_experiment`、结果是受控拒。"""
    return {
        "kind": "agent_step", "ts": ts, "role": "E", "task_id": task, "index": 1,
        "payload": {"name": VER.CALL_TOOL,
                    "args": {"experiment_id": eid, "reason_code": code, "why": why}},
        "result": {"ok": False, "error": "受控拒（row_not_yours）：夹具", "meta": {}},
    }


def _source(tmp_path: pathlib.Path) -> pathlib.Path:
    """源工作区：只有 `sessions/2026-12-12.jsonl` 一份会话流。"""
    src = tmp_path / "src-ws"
    (src / "sessions").mkdir(parents=True, exist_ok=True)
    lines = [
        _call("000001"),                                  # 有原话、有身份码 ⇒ 会撤
        _call("000002"),                                  # 行上没有身份码 ⇒ 判不了
        {"kind": "agent_step", "ts": "2026-12-12T11:42:57+08:00", "role": "E",
         "task_id": TASK, "index": 2,
         "payload": {"name": VER.CALL_TOOL,
                     "args": {"experiment_id": "000003", "reason_code": "run_failed"}},
         "result": {"ok": False, "error": "参数错误：缺少必填参数：why", "meta": {}}},
        _call("000004"),                                  # 已经是 voided ⇒ 跳过
        _call("000006", code="not_a_code"),               # 理由码越界 ⇒ 判不了
        # 000005 一次调用都没有；000009 在表里根本不存在。
    ]
    text = "\n".join(json.dumps(one, ensure_ascii=False) for one in lines) + "\n"
    with open(src / "sessions" / "2026-12-12.jsonl", "w", encoding="utf-8",
              newline="\n") as fh:
        fh.write(text)
    return src


def _ws(tmp_path: pathlib.Path) -> tuple[Store, pathlib.Path, pathlib.Path]:
    root = tmp_path / "ws"
    st = Store(root)
    st.init()
    _exp(st, "000001")
    _exp(st, "000002", owner_instance_code="")
    _exp(st, "000003")
    _exp(st, "000004", status="voided", voided_by="agent-E-E1", voided_at=TS,
         void_reason="夹具：早就撤过", void_reason_code="run_failed",
         voided_code_to=CODE_HASH)
    _exp(st, "000005")
    _exp(st, "000006")
    return st, root, _source(tmp_path)


IDS = ["000001", "000002", "000003", "000004", "000005", "000006", "000009"]


def _sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _by_id(plan: list[dict]) -> dict[str, str]:
    return {str(one["id"]): str(one["status"]) for one in plan}


def _row(st: Store, eid: str) -> dict:
    return next(dict(r) for r in st.rows("experiments")
                if str(r.get("experiment_id")) == eid)


# ---------------------------------------------------------------- a：dry-run
def test_a_dry_run_plans_only_the_row_with_words_and_writes_nothing(
        tmp_path: pathlib.Path) -> None:
    """a：dry-run 只计划 000001；其余五条各进它该进的那一档；文件字节不变。"""
    st, root, src = _ws(tmp_path)
    before = _sha(root / "data" / "experiments.json")
    out = VER.repair_void_experiments(root, st, ids=IDS, source=str(src), apply=False)

    assert out["checked"] is True, out
    assert out["applied"] is False and out["changes"] == 1, out
    assert _by_id(out["planned"]) == {"000001": VER.PLANNED}, out["planned"]
    assert _by_id(out["skipped"]) == {"000004": VER.SKIPPED}, out["skipped"]
    assert _by_id(out["unrepairable"]) == {
        "000002": VER.UNREPAIRABLE,      # 行上没有 owner_instance_code
        "000003": VER.UNREPAIRABLE,      # 有一次调用，但缺 why
        "000005": VER.UNREPAIRABLE,      # 一次调用都没有
        "000006": VER.UNREPAIRABLE,      # 理由码不在受控词表
        "000009": VER.UNREPAIRABLE,      # 表里没有这个主键
    }, out["unrepairable"]
    assert _sha(root / "data" / "experiments.json") == before
    assert not (root / VER.REPAIR_LEDGER_REL).exists()
    one = out["planned"][0]
    assert one["reason_code"] == "run_failed", one
    assert one["task_id"] == TASK, one
    assert one["source"]["line"] == 1 and one["source"]["ts"], one
    assert one["why_text"].startswith("实验没跑成"), one


# ---------------------------------------------------------------- b：apply
def test_b_apply_writes_the_five_cells_plus_task_and_leaves_others_alone(
        tmp_path: pathlib.Path) -> None:
    """b：apply 落五格 + voided_by_task；其余行一格不动；行数不变；快照与账都落。"""
    st, root, src = _ws(tmp_path)
    others = {eid: _row(st, eid) for eid in ("000002", "000003", "000004",
                                             "000005", "000006")}
    out = VER.repair_void_experiments(root, st, ids=IDS, source=str(src), apply=True)

    assert out["checked"] is True and out["applied"] is True, out
    assert out["written"] == ["000001"], out
    assert out["unmoved"] == [] and out["problems"] == [], out
    row = _row(st, "000001")
    assert row["status"] == "voided", row
    assert row["voided_by"] == "agent-E-E1", row
    assert row["voided_at"], row
    assert row["void_reason"].startswith("实验没跑成"), row
    assert row["void_reason_note"] == row["void_reason"], row
    assert row["void_reason_code"] == "run_failed", row
    assert row["voided_code_to"] == CODE_HASH, row
    assert row["voided_by_instance_code"] == TASK, row
    assert row["voided_by_task"] == TASK, row
    assert len(st.rows("experiments")) == 6, "行数不许变（不删行）"
    for eid, before in others.items():
        assert _row(st, eid) == before, eid
    assert (root / out["snapshot"]).is_file(), out["snapshot"]
    assert (root / out["ledger"]).is_file(), out["ledger"]


# ---------------------------------------------------------------- c：幂等
def test_c_a_second_apply_is_a_no_op(tmp_path: pathlib.Path) -> None:
    """c：撤完再跑一次 ⇒ 0 变化，000001 进 skipped，文件字节不再动。"""
    st, root, src = _ws(tmp_path)
    first = VER.repair_void_experiments(root, st, ids=IDS, source=str(src), apply=True)
    assert first["written"] == ["000001"], first
    after_first = _sha(root / "data" / "experiments.json")

    second = VER.repair_void_experiments(root, st, ids=IDS, source=str(src), apply=True)
    assert second["checked"] is True and second["applied"] is False, second
    assert second["changes"] == 0, second
    assert _by_id(second["skipped"]) == {"000001": VER.SKIPPED,
                                         "000004": VER.SKIPPED}, second["skipped"]
    assert _sha(root / "data" / "experiments.json") == after_first
