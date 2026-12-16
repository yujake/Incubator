# -*- coding: utf-8 -*-
"""core-infra：手稿号/占用登记/formal 号段的 `os.replace` 重试判据（正控 + 反真空）。

真机形态：`store._atomic_write` 已有 6 秒时间预算的重试（读侧不加锁，Windows 上
读者短暂持句柄可让 `os.replace` 报 WinError 5/32）；`manuscriptids._write_doc` /
`_write_claims` 只做一次 `os.replace`，同一个窗口下直接抛 `ManuscriptIdError`
（`programpaths.next_formal_id` 走 `_write_doc`，同样中招）。这里用注入失败复现该
窗口（不依赖真实持句柄的时序），并验证重试正是让发号成功的那一层。
"""
from __future__ import annotations

import pathlib

import pytest

from agentflow import manuscriptids as MIDS
from agentflow import programpaths as PP
from agentflow import store as STORE
from agentflow.store import Store


def _flaky_replace(monkeypatch: pytest.MonkeyPatch, failures: int) -> dict[str, int]:
    """让 `store.os.replace` 头 `failures` 次抛 PermissionError，之后走真实现。"""
    real_replace = STORE.os.replace
    calls = {"n": 0}

    def fake(src, dst):  # noqa: ANN001 - 镜像 os.replace 的入参
        calls["n"] += 1
        if calls["n"] <= failures:
            raise PermissionError(13, "WinError 5", str(dst))
        return real_replace(src, dst)

    monkeypatch.setattr(STORE.os, "replace", fake)
    return calls


def test_the_manuscript_counter_replace_is_retried(tmp_path: pathlib.Path,
                                                   monkeypatch: pytest.MonkeyPatch) -> None:
    ws = tmp_path / "ws"
    Store(ws).init()
    calls = _flaky_replace(monkeypatch, failures=2)
    assert MIDS.next_manuscript_id(ws, family="f-proof") == "000000"
    assert calls["n"] == 3, calls


def test_without_the_retry_layer_a_replace_failure_is_still_a_controlled_error(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空：把 `manuscriptids` 引用的 helper 换成单次 `os.replace` ⇒ 必须失败。"""
    ws = tmp_path / "ws"
    Store(ws).init()
    calls = _flaky_replace(monkeypatch, failures=1)
    monkeypatch.setattr(
        MIDS, "replace_file_with_retry",
        lambda src, dst, **kwargs: STORE.os.replace(src, dst))
    with pytest.raises(MIDS.ManuscriptIdError):
        MIDS.next_manuscript_id(ws, family="f-proof")
    assert calls["n"] == 1, calls


def test_the_formal_counter_uses_the_same_retry(tmp_path: pathlib.Path,
                                                monkeypatch: pytest.MonkeyPatch) -> None:
    ws = tmp_path / "ws"
    Store(ws).init()
    calls = _flaky_replace(monkeypatch, failures=1)
    assert PP.next_formal_id(ws) == "000000"
    assert calls["n"] == 2, calls


def test_the_claims_registry_replace_is_retried(tmp_path: pathlib.Path,
                                                monkeypatch: pytest.MonkeyPatch) -> None:
    ws = tmp_path / "ws"
    Store(ws).init()
    calls = _flaky_replace(monkeypatch, failures=1)
    got = MIDS.claim_for_write(
        ws, "manuscripts/B/f-proof-000000.md", owner="agent-B", role="B",
        task_id="t-000001", instance_code="IC-1")
    assert got.get("checked") is True and got.get("state") == "free", got
    assert calls["n"] == 2, calls
    assert (ws / "runs" / "manuscript-claims.json").is_file()
