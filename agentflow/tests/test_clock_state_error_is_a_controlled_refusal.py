# -*- coding: utf-8 -*-
"""坏时钟状态必须抛受控的 ClockStateError，不许漏成 NameError（2026-12-17 真机收口）。

现场：projects/my-research-7 的 out/clock/state.json 在收口途中留下了一条读不成的计时器行
⇒ `TimerBook.load()` 记 load_error；`programs_reading` 调 `book(root)` →
`require_loaded()` 在第 484 行 `raise ClockStateError(self.load_error)` 时抛
`NameError: name 'ClockStateError' is not defined`（clockbookindex 只 import 了 ClockError 等，
没 import ClockStateError）⇒ closing 的 programs 格整格变成 unknown / exit 2。
修法：clockbookindex 补 import ClockStateError。
判据：坏 state.json 下 `book(root)` 抛 ClockStateError（不是 NameError）；
`clock.programs(root)` 返回 checked=False 且 reason 里是 ClockStateError、不含 NameError。
"""
from __future__ import annotations

import pathlib
import sys

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import clock as CLK  # noqa: E402
from agentflow import clocktimer as CT  # noqa: E402
from agentflow.clockbase import ClockStateError  # noqa: E402


def _bad_ws(tmp_path: pathlib.Path) -> str:
    root = tmp_path / "ws"
    (root / "out" / "clock").mkdir(parents=True)
    (root / "out" / "clock" / "state.json").write_text("{not json", encoding="utf-8")
    return str(root)


def test_corrupt_clock_state_raises_the_controlled_error_not_nameerror(tmp_path):
    root = _bad_ws(tmp_path)
    with pytest.raises(ClockStateError):
        CT.book(root)


def test_programs_reading_reports_the_controlled_refusal(tmp_path):
    root = _bad_ws(tmp_path)
    got = CLK.programs(root)
    assert got["checked"] is False, got
    assert "ClockStateError" in got["reason"], got
    assert "NameError" not in got["reason"], got
