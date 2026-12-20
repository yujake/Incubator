"""多触发同时到点的计时器：`triggered_by` 是逗号串，必须能落盘再读回。

`Timer.due_reason` 会把同时成立的触发用逗号拼起来（如 ``target_event,cap``），
`woke_reason_of` 也按逗号拆；但 `Timer.__post_init__` 曾只认单个 DUE_TRIGGERS 词，
导致 fired 行落盘后 `Timer.from_dict` 抛 ValueError、`TimerBook.load_error` 非空，
收工门的 programs 一格随之读不成。这里钉住多值往返与非法值仍被拒。
"""

import json
import os
from pathlib import Path

import pytest

from agentflow.clocktimer import Timer, TimerBook


def _timer(root: Path, trigger: str) -> Timer:
    return Timer(
        timer_id="tm-000001", kind="alarm", reason="多触发往返回归",
        to="M", task_id="t-000001", role="M", workspace=str(root),
        created_at="2026-12-20T04:14:00+08:00",
        due_at="2026-12-20T04:14:01+08:00",
        state="fired", triggered_by=trigger,
    )


def test_multi_trigger_timer_survives_disk_roundtrip(tmp_path: Path) -> None:
    timer = _timer(tmp_path, "target_event,cap")
    assert timer.woke_reason_of(timer.triggered_by) == "event"
    book = TimerBook(tmp_path)
    book.add(timer)
    book.save()

    again = TimerBook(tmp_path)
    again.load()
    assert again.load_error == ""
    got = again.get("tm-000001")
    assert got is not None
    assert got.triggered_by == "target_event,cap"
    assert Timer.from_dict(got.to_dict()).triggered_by == "target_event,cap"


@pytest.mark.parametrize("bad", ["bogus", "target_event,bogus", "target_event,", ",cap"])
def test_unknown_or_empty_trigger_still_rejected(tmp_path: Path, bad: str) -> None:
    with pytest.raises(ValueError):
        _timer(tmp_path, bad)


def test_a_failed_load_is_not_cached_when_the_file_is_fixed_in_place(tmp_path: Path) -> None:
    """读盘失败不进缓存：原地修好（mtime/size 不变）后同对象再读必须恢复。"""
    row = _timer(tmp_path, "inbox").to_dict()
    row["triggered_by"] = "bogus"          # 同长度非法值；修好后换成 "inbox"
    state = tmp_path / "out" / "clock" / "state.json"
    state.parent.mkdir(parents=True)
    doc = {"next_seq": 2, "timers": [row], "periodics": []}
    state.write_text(json.dumps(doc), encoding="utf-8")
    old = state.stat()

    book = TimerBook(tmp_path)
    book.load()
    assert "triggered_by" in book.load_error and book.get("tm-000001") is None

    row["triggered_by"] = "inbox"          # 盘上原地修好；长度与 mtime 都保持原样
    state.write_text(json.dumps(doc), encoding="utf-8")
    os.utime(state, ns=(old.st_atime_ns, old.st_mtime_ns))
    assert state.stat().st_size == old.st_size
    book.load()
    assert book.load_error == ""
    got = book.get("tm-000001")
    assert got is not None and got.triggered_by == "inbox"
