# -*- coding: utf-8 -*-
"""F.pending.manuscript_producer 的 `producer_conflict` 只在角色真冲突时置真（role-fghv #8）。

实例级 actor（`agent-F-F1`）经 `identity.split_actor` 已归到角色 F；改前拿原始 actor 串
与稿族 F 比较，正常实例行也会被记 `producer_conflict=True`，且 `why` 说「按稿族定产出者」
（实际 `producer_source="artifacts"`）。
"""
from __future__ import annotations

from agentflow.agent_f import pending as FP


def _owners(producer: str, **kw) -> list[dict]:
    row = {"producer": producer, "instance": "t-000001", "roster_name": "F1",
           "task_id": "t-000001", "instance_code": "inst-1",
           "at": "2026-12-01T00:00:00+00:00"}
    row.update(kw)
    return [row]


def _producer(producer: str, **kw) -> dict:
    return FP.manuscript_producer(
        "C:/nonexistent", "manuscripts/F/f-proof-000001.md",
        entry={}, owners=_owners(producer, **kw))


def test_an_instance_actor_of_the_same_role_is_not_a_conflict() -> None:
    got = _producer("agent-F-F1")
    assert got["producer_role"] == "F", got
    assert got["producer_source"] == "artifacts", got
    assert got["producer_conflict"] is False, got
    assert "不一致" not in got["why"], got


def test_a_role_bucket_is_not_a_conflict() -> None:
    got = _producer("F")
    assert got["producer_role"] == "F", got
    assert got["producer_source"] == "artifacts", got
    assert got["producer_conflict"] is False, got


def test_an_instance_actor_of_another_role_is_a_conflict() -> None:
    got = _producer("agent-B-B1")
    assert got["producer_role"] == "B", got
    assert got["producer_conflict"] is True, got
    assert "归一后的角色比较" in got["why"], got


def test_an_unknown_producer_is_still_a_conflict_and_keeps_the_family_rule() -> None:
    got = _producer("external-producer")
    assert got["producer_role"] == "F", got
    assert got["producer_source"] == "manuscript_family", got
    assert got["producer_conflict"] is True, got
    assert "按稿族定产出者" in got["why"], got
