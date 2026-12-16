# -*- coding: utf-8 -*-
"""F 的「已登记、未签稿」扫描没查成，不许折成「没有这种成果」（role-fghv #5）。

`agent_f.pending.scan_registered` 有 `checked=False` 档（目录列不出 / 产物台账读不出）。
   `_manuscript_outputs_reading` 改前 `except Exception: return []` 且不看 `scan["checked"]`：扫描
失败时这份已登记稿从交差读数里消失 ⇒ `delivery_summary` 的 `checked` 仍为 True，
`_finish_gate` 可能把「说不出完工」读成「可以关计划」。
"""
from __future__ import annotations

import pathlib

from agentflow.agent_f import pending as FP

from test_f_registered_unsigned_is_pending import (
    _f, _plan, _write_registered_manuscript, _ws,
)


def _setup(tmp_path: pathlib.Path):
    st, _cond, ws = _ws(tmp_path)
    rel, sha = _write_registered_manuscript(ws)
    return _f(st), rel, sha


def test_scan_checked_false_is_reported_as_not_checked(tmp_path: pathlib.Path, monkeypatch) -> None:
    f, rel, sha = _setup(tmp_path)
    monkeypatch.setattr(FP, "scan_registered", lambda _root, **_kw: {
        "checked": False, "rows": [], "problems": [], "why": "探针：目录列不出来"})
    reading = f.delivery_reading(_plan(rel=rel, mid="000001", sha=sha))
    assert reading.get("checked") is False, reading
    assert "没查成" in str(reading.get("why")), reading
    assert "没查成" in str(reading.get("coverage_why")), reading
    assert any("没查成" in str(x) for x in (reading.get("close_problems") or [])), reading


def test_scan_exception_is_reported_as_not_checked(tmp_path: pathlib.Path, monkeypatch) -> None:
    f, rel, sha = _setup(tmp_path)

    def boom(*a, **kw):
        raise RuntimeError("探针：扫描炸了")

    monkeypatch.setattr(FP, "scan_registered", boom)
    reading = f.delivery_reading(_plan(rel=rel, mid="000001", sha=sha))
    assert reading.get("checked") is False, reading
    assert "探针：扫描炸了" in str(reading.get("why")), reading


def test_finish_gate_cannot_say_the_manuscripts_are_finished_when_scan_failed(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """反真空（关键）：扫描没查成 ⇒ `_finish_gate.finished` 必须为 False。"""
    f, rel, sha = _setup(tmp_path)
    plan = _plan(rel=rel, mid="000001", sha=sha)
    monkeypatch.setattr(FP, "scan_registered", lambda _root, **_kw: {
        "checked": False, "rows": [], "problems": [], "why": "探针：台账读不出来"})
    gate = f._finish_gate(plan)
    assert gate.get("checked") is False, gate
    assert gate.get("finished") is False, gate
    assert "没查成" in str(gate.get("why")), gate


def test_normal_scan_still_sees_the_registered_unsigned_manuscript(tmp_path: pathlib.Path) -> None:
    """正控：扫描正常时这一支照旧是「有没有成果」的真读数（不因新三态被误标）。"""
    f, rel, sha = _setup(tmp_path)
    reading = f.delivery_reading(_plan(rel=rel, mid="000001", sha=sha))
    assert reading.get("checked") is True, reading
    assert reading.get("total") == 1, reading
