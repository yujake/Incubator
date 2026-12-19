# -*- coding: utf-8 -*-
"""时钟状态落盘的 Windows 瞬时 PermissionError：唯一 tmp + 重试，不留半截/残 tmp。

现场（2026-12-19，projects/orientation 14:51:13，M t-000001）：
`clock.timer_start` 回 `计时器状态写不成：PermissionError: [WinError 5] 拒绝访问。
...out\\clock\\state.json.tmp -> ...state.json`；同一时段还有 Web 读与时钟线程在
保存同一份 state。旧 `_atomic_json` 用固定 `state.json.tmp`、无重试。
"""
from __future__ import annotations

import json
import pathlib
import sys
import threading

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import clockrun as CR  # noqa: E402


def test_replace_transient_permission_error_is_retried(tmp_path, monkeypatch) -> None:
    target = tmp_path / "out" / "clock" / "state.json"
    real_replace = CR.os.replace
    calls: list[int] = []

    def _flaky(src, dst):
        calls.append(1)
        if len(calls) <= 2:
            raise PermissionError(5, "拒绝访问", str(dst))
        return real_replace(src, dst)

    monkeypatch.setattr(CR.os, "replace", _flaky)
    monkeypatch.setattr(CR.time, "sleep", lambda _s: None)
    CR._atomic_json(target, {"schema": 1, "timers": [{"timer_id": "tm-000001"}]})

    assert len(calls) == 3, calls
    assert json.loads(target.read_text(encoding="utf-8"))["timers"][0]["timer_id"] == "tm-000001"
    assert list(target.parent.glob("*.tmp")) == [], list(target.parent.glob("*.tmp"))


def test_replace_that_never_succeeds_cleans_own_tmp(tmp_path, monkeypatch) -> None:
    target = tmp_path / "out" / "clock" / "state.json"
    calls: list[int] = []

    def _always(src, dst):
        calls.append(1)
        raise PermissionError(5, "拒绝访问", str(dst))

    monkeypatch.setattr(CR.os, "replace", _always)
    monkeypatch.setattr(CR.time, "sleep", lambda _s: None)
    with pytest.raises(PermissionError):
        CR._atomic_json(target, {"schema": 1})
    assert len(calls) == 8, calls
    assert list(target.parent.glob("*.tmp")) == [], list(target.parent.glob("*.tmp"))
    assert not target.exists()


def test_concurrent_writers_do_not_share_tmp_or_corrupt_state(tmp_path, monkeypatch) -> None:
    target = tmp_path / "out" / "clock" / "state.json"
    monkeypatch.setattr(CR.time, "sleep", lambda _s: None)
    errors: list[BaseException] = []
    barrier = threading.Barrier(8, timeout=10)

    def _work(k: int) -> None:
        try:
            barrier.wait()
            for n in range(10):
                CR._atomic_json(target, {"writer": k, "n": n})
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=_work, args=(k,)) for k in range(8)]
    try:
        for t in threads:
            t.start()
        for t in threads:
            t.join()
    finally:
        barrier.abort()
    assert errors == [], errors
    doc = json.loads(target.read_text(encoding="utf-8"))
    assert set(doc) == {"writer", "n"} and 0 <= doc["n"] < 10, doc
    assert list(target.parent.glob("*.tmp")) == [], list(target.parent.glob("*.tmp"))
