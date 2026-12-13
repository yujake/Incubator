# -*- coding: utf-8 -*-
"""判据：`store_error` 读得到工作区之外的那一份启动日志（`AGENTFLOW_RUN_LOG`）。

为什么要有这一条：`[store 错误]` 是整趟崩掉的唯一落点，而启动器把日志重定向到了
工作区之外（真机 2026-12-08 那一趟在 `agentflow/temp/myresearch/run.log`）。改前
`_read_run_log` 只认 `<工作区根>/run.log` ⇒ 真机读数上 `store_error` 永远是 0，
"崩了"与"正常收工"同形（`temp/fix-readmodel/REPORT.md` 缺口 1）。

三条判据（每条都带反真空）：

1. 变量指到的那份里有 `[store 错误]` ⇒ 系统侧 `store_error` 计数 1（反真空：摘掉变量
   ⇒ 那条日志读不到，计数回到 0）；
2. 变量指到不存在的路径 ⇒ `checked=True` + 0 条（三态不折平：不是 unknown，
   也不是读不到）；
3. 不给变量时缺省口径不变：仍读 `<工作区根>/run.log`；工作区里没有它 ⇒
   `checked=True` + 0 条。

R9 纪律：这三条都动 `AGENTFLOW_RUN_LOG`，进用 `monkeypatch.setenv`，断（确认这一档真的
生效，即读数来自指的那份而不是缺省那份），出由 `monkeypatch` 自动还原。
"""
from __future__ import annotations

import json
import pathlib

import pytest

from agentflow import errorstats as ES

STORE_ERROR_LINE = ("[store 错误] 原子替换失败（重试 6 次后仍失败）："
                    "tasks.json.6036-11896.tmp -> tasks.json\n")


def _base(root: pathlib.Path) -> pathlib.Path:
    """一个最小的可扫工作区：一条事件流 + 一个空会话目录（其余源按"没有"记 0）。"""
    root.mkdir(parents=True, exist_ok=True)
    events = root / "data" / "events.jsonl"
    events.parent.mkdir(parents=True, exist_ok=True)
    row = {"task_id": "t-000001", "role": "B", "action": "run", "called_by": "M",
           "depth": 1, "status": "done", "outcome": "ok",
           "started_at": "2026-12-09T08:00:00+08:00",
           "ended_at": "2026-12-09T08:00:01+08:00"}
    events.write_text(json.dumps({"seq": 1, "ts": "2026-12-09T08:00:00+08:00",
                                  "batch": "b-1", "op": "upsert", "table": "tasks",
                                  "row": row, "actor": "conductor", "note": "fixture"},
                                 ensure_ascii=False) + "\n",
                     encoding="utf-8", newline="\n")
    (root / "sessions").mkdir(exist_ok=True)
    return root


def test_the_pointed_log_is_read_and_the_store_error_is_counted(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """① 变量指到工作区之外的那份 ⇒ `store_error` 1 条，且读数记着"读的是它"。"""
    root = _base(tmp_path / "ws")
    outside = tmp_path / "outside" / "run.log"
    outside.parent.mkdir(parents=True, exist_ok=True)
    outside.write_text("=== start ===\n" + STORE_ERROR_LINE + "=== exit 2 ===\n",
                       encoding="utf-8", newline="\n")
    # 进：把变量钉到工作区之外那一份；断：下面第一条断言先确认"读的是那份"。
    monkeypatch.setenv(ES.RUN_LOG_ENV, str(outside))

    stats = ES.error_action_stats(root)
    reading = stats.sources["run_log"]
    assert reading["path_source"] == "env", reading          # 断：这一档真的生效了
    assert pathlib.Path(reading["resolved"]) == outside, reading
    assert reading["store_errors"] == 1, reading
    assert stats.system["store_error"] == 1, stats.system
    assert stats.class_state["store_error"]["state"] == "checked", stats.class_state["store_error"]

    # 反真空：把变量摘掉 ⇒ 工作区里没有 run.log ⇒ 同一条日志读不到，计数回到 0。
    monkeypatch.delenv(ES.RUN_LOG_ENV, raising=False)
    bare = ES.error_action_stats(root)
    assert bare.system.get("store_error", 0) == 0, bare.system
    assert bare.sources["run_log"]["path_source"] == "workspace"
    assert bare.sources["run_log"]["checked"] is True, bare.sources["run_log"]


def test_a_pointed_path_that_does_not_exist_is_checked_and_zero(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """② 指到不存在的路径 ⇒ 0 条 + `checked=True`（"没有日志"，不是"读不到"）。"""
    root = _base(tmp_path / "ws")
    monkeypatch.setenv(ES.RUN_LOG_ENV, str(tmp_path / "nope" / "run.log"))

    stats = ES.error_action_stats(root)
    reading = stats.sources["run_log"]
    assert reading["checked"] is True, reading
    assert reading["records"] == 0 and reading["store_errors"] == 0, reading
    assert reading["path_source"] == "env", reading
    assert stats.system.get("store_error", 0) == 0, stats.system
    assert stats.class_state["store_error"]["checked"] is True, stats.class_state["store_error"]
    assert stats.class_state["store_error"]["state"] == "checked", stats.class_state["store_error"]


def test_without_the_variable_the_workspace_root_still_wins(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """③ 缺省口径不变：不给变量 ⇒ `<工作区根>/run.log`；它不在 ⇒ checked + 0。"""
    root = _base(tmp_path / "ws")
    monkeypatch.delenv(ES.RUN_LOG_ENV, raising=False)
    stats = ES.error_action_stats(root)
    assert stats.sources["run_log"]["path_source"] == "workspace"
    assert stats.sources["run_log"]["checked"] is True
    assert stats.system.get("store_error", 0) == 0, stats.system

    (root / "run.log").write_text(STORE_ERROR_LINE, encoding="utf-8", newline="\n")
    again = ES.error_action_stats(root)
    assert again.sources["run_log"]["path_source"] == "workspace", again.sources["run_log"]
    assert again.system["store_error"] == 1, again.system
