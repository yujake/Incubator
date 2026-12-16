# -*- coding: utf-8 -*-
"""core-infra：`Tx.raise_counter_to` 对坏 `counters.json` 值的兜底判据。

同一份可手改的 `counters.json`：`alloc_id` 把坏值当 base（`store.py` 的兜底），
而 `raise_counter_to` 曾直接 `int()` ⇒ 一次普通事务炸成裸 `ValueError`。
"""
from __future__ import annotations

import json
import pathlib

import pytest

from agentflow import schema as S
from agentflow import store as STORE
from agentflow.store import Store


def _bad_counters(tmp_path: pathlib.Path) -> tuple[Store, pathlib.Path]:
    ws = tmp_path / "ws"
    st = Store(ws)
    st.init()
    path = ws / "data" / "counters.json"
    path.write_text(json.dumps({"schema_version": S.SCHEMA_VERSION,
                                "counters": {"stmt": "abc"}}, ensure_ascii=False),
                    encoding="utf-8")
    return st, path


def test_raise_counter_to_falls_back_to_the_band_base_not_a_bare_value_error(
        tmp_path: pathlib.Path) -> None:
    st, path = _bad_counters(tmp_path)
    with st.tx("statements", actor="fixture", note="fixture") as tx:
        got = tx.raise_counter_to("stmt", "000005")
    assert got == 6, got
    assert json.loads(path.read_text(encoding="utf-8"))["counters"]["stmt"] == 6


def test_the_fallback_helper_is_what_keeps_the_bad_cell_from_raising(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空：把兜底 helper 打回裸 `int` ⇒ 同一个坏值必须抛 ValueError。"""
    st, _path = _bad_counters(tmp_path)
    monkeypatch.setattr(STORE, "_counter_int", lambda raw, default: int(raw))
    with pytest.raises(ValueError):
        with st.tx("statements", actor="fixture", note="fixture") as tx:
            tx.raise_counter_to("stmt", "000005")
