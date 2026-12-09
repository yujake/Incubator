# -*- coding: utf-8 -*-
"""判据：同一笔受控拒在会话侧与秘书台账各落一条时，只能计一次。

## 根因（05/17 的真机形态）

同一笔受控拒，两处写法不同：

- 会话侧：`table.create/update` 被兜底路由接住后，兜底方（秘书）按自己的判据拒了
  ⇒ `agent_step` 的 `result.error` 是外层结局码 `routed_to_backstop.secretary_refused`；
- 秘书台账：`out/secretary/refusals.jsonl` 落的是兜底方内层受控码（例如 `empty_statement`）。

改前 `_same_refusal_event` 的键是（任务, 码, 时间）：两侧码不同 ⇒ 配不上 ⇒ 同一笔
被数成两笔（一笔进 `routed_to_backstop`、一笔进 `controlled_refusal`）。

改后主键是（任务, 时间窗, 目标对象），码只作辅助：同码照旧直接配；异码只允许
「一侧外层路由拒、另一侧内层受控拒」这一对，且两侧目标对象都读得到时必须相同。

## 这一组守什么

1. 正控：同一笔（同任务、同对象、相隔 1 秒）⇒ `total == 1`，只记外层那一类；
2. 反真空 1：把跨层配对摘掉（`_is_routed_refusal_code` 恒假）⇒ 同一条夹具变 2 笔；
3. 反真空 2：不同笔不误合并 —— 同任务、同窗口，但目标对象不同（两件受控拒）
   ⇒ 仍然 2 笔。
"""
from __future__ import annotations

import json
import pathlib

import pytest

from agentflow import errorstats as ES


def _write_jsonl(path: pathlib.Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def _workspace(root: pathlib.Path, *, session: dict, ledger: dict) -> pathlib.Path:
    (root / "data").mkdir(parents=True, exist_ok=True)
    (root / "data" / "events.jsonl").write_text("", encoding="utf-8", newline="\n")
    _write_jsonl(root / "sessions" / "s1.jsonl", [session])
    _write_jsonl(root / "out" / "secretary" / "refusals.jsonl", [ledger])
    return root


def _outer_step(*, target: str = "000123",
                ts: str = "2026-12-09T08:00:00+08:00") -> dict:
    """会话侧：一次被兜底路由接住、又被秘书拒了的步（外层码在 `result.error`）。"""
    return {
        "kind": "agent_step", "role": "B", "task_id": "t-000001",
        "ts": ts, "index": 1, "shape": "tool",
        "payload": {"name": "table.create"},
        "result": {
            "ok": False,
            "data": {
                "state": "refused_by_backstop", "routed_from": "direct_write",
                "table": "statements", "requested_id": target,
                "kind": "routed_to_backstop.secretary_refused",
                "refused_by_backstop": "empty_statement：statement_full 是空的",
            },
            "error": ("routed_to_backstop.secretary_refused：empty_statement："
                      "statement_full 是空的 ⇒ 不写"),
        },
    }


def _inner_row(*, target: str = "000123",
               at: str = "2026-12-09T08:00:01+08:00") -> dict:
    """秘书台账：同一笔的内层受控码（`record_refusal` 的六格 + 目标对象）。"""
    return {"at": at, "kind": "empty_statement", "role": "B",
            "task_id": "t-000001", "where": "secretary.record_statement",
            "why": "statement_full 是空的", "statement_id": target}


def test_a_routed_refusal_and_its_inner_code_count_once(tmp_path: pathlib.Path) -> None:
    """正控：同一笔两处各落一条 ⇒ 只计一次（记在外层 `routed_to_backstop`）。"""
    root = _workspace(tmp_path / "ws", session=_outer_step(), ledger=_inner_row())
    stats = ES.error_action_stats(root)

    assert stats.checked is True
    assert stats.total == 1, stats.by_role
    assert stats.count("B", "routed_to_backstop") == 1, stats.by_role
    assert stats.count("B", "controlled_refusal") == 0, stats.by_role


def test_anti_vacuum_without_cross_pairing_the_same_incident_counts_twice(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空 1：摘掉跨层配对 ⇒ 同一笔变两笔（正控数的就是这条配对）。"""
    root = _workspace(tmp_path / "ws", session=_outer_step(), ledger=_inner_row())
    assert ES.error_action_stats(root).total == 1

    monkeypatch.setattr(ES, "_is_routed_refusal_code", lambda code: False)
    doubled = ES.error_action_stats(root)
    assert doubled.total == 2, doubled.by_role
    assert doubled.count("B", "routed_to_backstop") == 1, doubled.by_role
    assert doubled.count("B", "controlled_refusal") == 1, doubled.by_role


def test_different_incidents_on_the_same_task_are_not_merged(
        tmp_path: pathlib.Path) -> None:
    """反真空 2：同任务、同窗口，但目标对象不同 ⇒ 两笔受控拒，不许合并。"""
    root = _workspace(
        tmp_path / "ws",
        session=_outer_step(target="000123"),
        ledger=_inner_row(target="000124"),
    )
    stats = ES.error_action_stats(root)

    assert stats.total == 2, stats.by_role
    assert stats.count("B", "routed_to_backstop") == 1, stats.by_role
    assert stats.count("B", "controlled_refusal") == 1, stats.by_role
