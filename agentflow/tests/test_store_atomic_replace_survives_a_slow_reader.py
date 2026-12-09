"""判据：读者持句柄期间，同一张表的并发提交不许失败（真机 2026-12-09 08:13 的事故）。

现场：`data/tasks.json` 的 `os.replace` 连续 6 次吃到 `PermissionError [WinError 5]`，
重试预算 0.62 秒用尽 ⇒ `StoreError` ⇒ 进程 exit 2。

判据两件：
  1. 有一个读者持有 `tasks.json` 句柄（0.8 秒/轮）时，N 次提交全部成功；
  2. 反真空：把 `_REPLACE_BUDGET_S` 压到 0（等价于"没有重试"）⇒ 同一场景必须红。
     反真空判的是"这条判据真的在测重试"，不是"这条判据跑得过"。
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from dataclasses import asdict
from pathlib import Path

import pytest

from agentflow import schema as S
from agentflow import store as ST

_HOLDER = r'''
import sys, time
p = sys.argv[1]
f = open(p, "r", encoding="utf-8")
f.read(64)
print("READY", flush=True)
time.sleep(float(sys.argv[2]))
f.close()
'''


def _seed(store: ST.Store) -> None:
    store.init()
    rows = [asdict(S.Task(task_id="t-%06d" % i, role="M", status="pending", depth=1,
                          detail="seed", instance="seed", action="run"))
            for i in range(200)]
    with store.tx("tasks", actor="probe") as t:
        for r in rows:
            t.upsert("tasks", r)


def _commit_n(store: ST.Store, n: int) -> None:
    for i in range(n):
        with store.tx("tasks", actor="probe") as t:
            t.upsert("tasks", asdict(S.Task(
                task_id="t-%06d" % (900000 + i), role="M", status="running", depth=1,
                detail="判据探针", instance="probe", action="run",
                started_at="2026-12-09T00:00:00+08:00")))


def test_commits_survive_a_reader_holding_the_file(tmp_path: Path) -> None:
    store = ST.Store(tmp_path)
    _seed(store)
    holder_py = tmp_path / "holder.py"
    holder_py.write_text(_HOLDER, encoding="utf-8", newline="\n")
    proc = subprocess.Popen([sys.executable, "-B", str(holder_py),
                             str(store.data / "tasks.json"), "0.8"],
                            stdout=subprocess.PIPE, text=True)
    try:
        assert proc.stdout is not None
        assert proc.stdout.readline().strip() == "READY"
        _commit_n(store, 6)
    finally:
        proc.wait(timeout=30)
    assert len(store.rows("tasks")) == 200 + 6


def test_without_any_retry_budget_the_same_scenario_fails(tmp_path: Path,
                                                          monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空：预算压到 0 ⇒ 同一个场景必须抛（否则上面那条判据是空的）。"""
    monkeypatch.setattr(ST, "_REPLACE_BUDGET_S", 0.0)
    store = ST.Store(tmp_path)
    _seed(store)
    holder_py = tmp_path / "holder.py"
    holder_py.write_text(_HOLDER, encoding="utf-8", newline="\n")
    proc = subprocess.Popen([sys.executable, "-B", str(holder_py),
                             str(store.data / "tasks.json"), "0.8"],
                            stdout=subprocess.PIPE, text=True)
    try:
        assert proc.stdout is not None
        assert proc.stdout.readline().strip() == "READY"
        with pytest.raises(ST.StoreError):
            _commit_n(store, 3)
    finally:
        proc.wait(timeout=30)
