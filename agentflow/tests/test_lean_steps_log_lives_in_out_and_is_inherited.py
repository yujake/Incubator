# -*- coding: utf-8 -*-
"""Lean 的逐步对照表（steps.jsonl）落 `out/formal-logs/`，且继承只带被引 Lean 的那一份。

2026-12-16 业主两条：「考虑再继承出干净工作区，看是否只有好的Lean文件被继承过去」、
「Lean的log同E侧一样放在out里而非和代码混放」。

- a 正控：`formal_steps_rel` 指 `out/formal-logs/formal-<6位>.steps.jsonl`；读口认新落点
  为规范、旧落点 `code/formal/` 为 legacy（仍读得懂）；
- b 正控：旧落点的 steps 文件由 `programmigrate.plan` 给出搬到新落点的映射；
- c 正控：继承闭包只带被引用的 `.lean` 与台账 `steps_path` 格引用的 steps 文件；
  没被引用的 Lean 连同 steps 一起跳过（反真空：闭包里不出现未引用的 000000）。
  此前 `steps_path` 不在闭包引用面里 ⇒ 被引 Lean 进了闭包、它的 steps 被判 uncited 丢掉。
"""
from __future__ import annotations

import json

from agentflow import inherit_closure as IC
from agentflow import programmigrate as PM
from agentflow import programpaths as PP
from agentflow import schema as S


def test_a_steps_rel_lives_under_out_and_old_location_reads_as_legacy() -> None:
    assert PP.formal_steps_rel("2") == "out/formal-logs/formal-000002.steps.jsonl"
    assert PP.formal_steps_rel("2", 2) == "out/formal-logs/formal-000002__p2.steps.jsonl"
    now = PP.program_reading("out/formal-logs/formal-000002.steps.jsonl")
    assert now["kind"] == "formal" and now["id"] == "000002" and now["legacy"] is False
    old = PP.program_reading("code/formal/formal-000002.steps.jsonl")
    assert old["kind"] == "formal" and old["id"] == "000002" and old["legacy"] is True


def _mini(root, *, experiments: list[dict]) -> None:
    (root / "data").mkdir(parents=True, exist_ok=True)
    for table in IC.INHERIT_TABLES:
        rows = experiments if table == "experiments" else []
        (root / "data" / f"{table}.json").write_text(
            json.dumps({"schema_version": S.SCHEMA_VERSION, "rows": rows}, ensure_ascii=False),
            encoding="utf-8")


def test_b_legacy_steps_file_gets_a_move_target_in_the_migration_plan(tmp_path) -> None:
    root = tmp_path / "ws"
    _mini(root, experiments=[{"experiment_id": "000001",
                              "code_path": "code/formal/formal-000002.lean"}])
    for name in ("formal-000002.lean", "formal-000002.steps.jsonl"):
        p = root / "code" / "formal" / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x\n", encoding="utf-8")
    plan = PM.plan(root)
    assert plan["checked"], plan["problems"]
    assert plan["rel_map"].get("code/formal/formal-000002.steps.jsonl") == \
        "out/formal-logs/formal-000002.steps.jsonl", plan["rel_map"]


def test_c_inheritance_carries_the_cited_lean_and_its_cited_steps_only(tmp_path) -> None:
    root = tmp_path / "ws"
    _mini(root, experiments=[{
        "experiment_id": "000001", "code_path": "code/formal/formal-000002.lean",
        "params": {"steps_path": "out/formal-logs/formal-000002.steps.jsonl"},
        "observations": {"steps_path": "out/formal-logs/formal-000002.steps.jsonl"},
    }])
    for rel in ("code/formal/formal-000000.lean", "code/formal/formal-000000.steps.jsonl",
                "code/formal/formal-000002.lean",
                "out/formal-logs/formal-000002.steps.jsonl"):
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x\n", encoding="utf-8")
    closure = IC.cited_closure(root)
    assert closure["checked"], closure["problems"]
    files = set(closure["files"])
    assert "code/formal/formal-000002.lean" in files
    assert "out/formal-logs/formal-000002.steps.jsonl" in files
    assert "code/formal/formal-000000.lean" not in files
    assert "code/formal/formal-000000.steps.jsonl" not in files
