# -*- coding: utf-8 -*-
"""判据：账本自己记 `cache_hit_tokens` / `cache_miss_tokens`，命中率可只从账本复算。

## 现场（2026-12-02 业主裁定）

改前 `usage_ledger` 行只有 `note=cache=billed;in_hit=0.003`：`in_hit` 是单价，
不是命中 token 数。命中率只能拿会话事件反推（`temp/audit-burn`：A 95.7% / B 94.9%，
合计 95.5%，已等效省 $46.6）。这一批给行补两格，让账本自己答得出"命中多少"。

## 判据

| # | 判据 | 红/绿端 |
|---|---|---|
| f | 一次真跑（这里用真 `TokenMeter` + 真 `LlmSeam._charge_ledger` 回放事件）的 usage 行含 `cache_hit_tokens` / `cache_miss_tokens`；`tokenmeter.cache_reading` 的命中率与事件流逐分一致 | 绿 |
| g | 反真空：把两格删掉 ⇒ f 红（`cache_reading.checked=False`、命中率算不出来） | 红 |
| h | 既有 `note=cache=billed;in_hit=…` 仍在（不删旧字段）；反真空：把 `in_hit=…` 从 note 里删掉 ⇒ h 红 | 绿 / 红 |

零模型、零真机：事件流用夹具（真机 replay 的读数在
`agentflow/temp/f-precheck/REPORT.md`，脚本 `replay_cache_hit_rate.py`）。
"""
from __future__ import annotations

import dataclasses
import pathlib

import pytest

from agentflow import schema as S
from agentflow import tokenmeter as TM
from agentflow.llmseam import LlmSeam, SeamCall
from agentflow.store import Store


TS = "2026-12-02T00:00:00+00:00"

#: 三笔真调用的读数（形状照抄 `agent_step.prompt_cache`；hit+miss 都等于 tokens_in）。
EVENTS: list[dict] = [
    {"tokens_in": 1000, "tokens_out": 50,
     "prompt_cache_hit_tokens": 900, "prompt_cache_miss_tokens": 100, "usd": 0.001},
    {"tokens_in": 2000, "tokens_out": 80,
     "prompt_cache_hit_tokens": 1750, "prompt_cache_miss_tokens": 250, "usd": 0.002},
    {"tokens_in": 4000, "tokens_out": 120,
     "prompt_cache_hit_tokens": 3200, "prompt_cache_miss_tokens": 800, "usd": 0.004},
]


def _store(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


def _seam(st: Store) -> LlmSeam:
    return LlmSeam(role="replay", session_root=pathlib.Path(st.root),
                   meter=TM.TokenMeter(st), sid="replay-1")


def _call(ev: dict) -> SeamCall:
    hit = ev["prompt_cache_hit_tokens"]
    miss = ev["prompt_cache_miss_tokens"]
    return SeamCall(
        ok=True, tokens_in=int(ev["tokens_in"]), tokens_out=int(ev["tokens_out"]),
        cache_hit_tokens=int(hit), cache_miss_tokens=int(miss),
        billing={"price_source": "夹具", "vendor": "fixture", "model": "fixture",
                 "peak": False, "cache_tri": "billed",
                 "usd_per_m_in_hit": 0.003, "usd_per_m_in": 0.15,
                 "usd_per_m_out": 0.6},
        usd=float(ev["usd"]),
    )


def _replay(st: Store, events: list[dict]) -> list[dict]:
    """真 `LlmSeam._charge_ledger`（真 `charge_once`）逐笔入账，返回账本行。"""
    seam = _seam(st)
    for ev in events:
        got = seam._charge_ledger(_call(ev), task_id=None)
        assert got.get("charged") is True, got
    return [dict(r) for r in st.rows("usage_ledger")]


def _event_rate(events: list[dict]) -> float:
    hit = sum(int(e["prompt_cache_hit_tokens"]) for e in events)
    miss = sum(int(e["prompt_cache_miss_tokens"]) for e in events)
    return round(hit / (hit + miss), 6)


def _assert_f(rows: list[dict], events: list[dict]) -> None:
    """f 的断言本体（g 要拿它证明"删掉两格 ⇒ 这里红"）。"""
    reading = TM.cache_reading(rows)
    assert reading["checked"] is True, reading
    assert reading["complete"] is True, reading
    assert reading["hit_tokens"] == sum(int(e["prompt_cache_hit_tokens"]) for e in events)
    assert reading["miss_tokens"] == sum(int(e["prompt_cache_miss_tokens"]) for e in events)
    assert reading["rate"] == _event_rate(events), (
        f"账本算出的命中率 {reading['rate']} != 事件流 {_event_rate(events)}", reading)
    for row, ev in zip(rows, events):
        assert row["cache_hit_tokens"] == ev["prompt_cache_hit_tokens"], row
        assert row["cache_miss_tokens"] == ev["prompt_cache_miss_tokens"], row


def _assert_legacy_cache_note(rows: list[dict]) -> None:
    """h 的断言本体：既有的 `note=cache=billed;in_hit=…` 仍在。"""
    assert rows, "夹具前提：账本要有行"
    for row in rows:
        note = str(row.get("note") or "")
        assert "cache=billed" in note, note
        assert "in_hit=0.003" in note, note


# ------------------------------------------------------------------ f

def test_f_ledger_rows_carry_cache_tokens_and_the_rate_matches_events(
        tmp_path: pathlib.Path) -> None:
    """f：同一批事件 ⇒ 账本两格有值，且账本命中率与事件流逐分一致。"""
    st = _store(tmp_path)
    rows = _replay(st, EVENTS)
    assert len(rows) == len(EVENTS), rows
    _assert_f(rows, EVENTS)
    # 两格必须是"真读数"（不是 None 也不是折成的 0）
    assert all(r["cache_hit_tokens"] is not None for r in rows), rows
    assert all(r["cache_miss_tokens"] is not None for r in rows), rows


# ------------------------------------------------------------------ g 反真空

def test_g_without_the_two_cells_the_ledger_rate_is_not_computable(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """g（反真空）：把两格从 `_row_for` 里删掉 ⇒ f 的断言当场红。"""
    real = TM.TokenMeter._row_for

    def without_cache(c, *, uid, at, note, idem_key=""):  # noqa: ANN001
        row = real(c, uid=uid, at=at, note=note, idem_key=idem_key)
        return dataclasses.replace(row, cache_hit_tokens=None, cache_miss_tokens=None)

    monkeypatch.setattr(TM.TokenMeter, "_row_for", staticmethod(without_cache))
    st = _store(tmp_path)
    rows = _replay(st, EVENTS)
    reading = TM.cache_reading(rows)
    assert reading["checked"] is False, reading
    assert reading["rate"] is None, reading
    with pytest.raises(AssertionError):
        _assert_f(rows, EVENTS)


# ------------------------------------------------------------------ h 旧字段

def test_h_the_legacy_cache_note_is_still_there(tmp_path: pathlib.Path) -> None:
    """h：`cache_hit_tokens` 两格与既有 `note=cache=billed;in_hit=…` 并存。"""
    st = _store(tmp_path)
    rows = _replay(st, EVENTS)
    _assert_legacy_cache_note(rows)
    # 两件事是并存的：同一个行既有 token 两格，也有旧的单价 note。
    assert rows[0]["cache_hit_tokens"] == 900, rows[0]
    assert "cache=billed" in rows[0]["note"], rows[0]

    # 反真空：把 `in_hit=…` 从 note 里删掉 ⇒ h 的断言红（旧字段没被保住）
    doctored = [dict(r) for r in rows]
    doctored[0]["note"] = str(doctored[0]["note"]).replace("in_hit=0.003", "")
    with pytest.raises(AssertionError):
        _assert_legacy_cache_note(doctored)


# ------------------------------------------------------------------ 三态（补充）

def test_a_row_without_cache_readings_is_not_folded_into_zero(
        tmp_path: pathlib.Path) -> None:
    """补充：老行（`None`）不是 0 —— `cache_reading` 要把它记成"没有读数"。"""
    st = _store(tmp_path)
    st.init()
    with st.tx("usage_ledger", "counters", actor="test") as tx:
        tx.upsert("usage_ledger", S.UsageEntry(
            usage_id=tx.alloc_id("usage"), scope="summon", role="M",
            tokens_in=10, tokens_out=1, tokens_total=11, at=TS,
            note="老行：没有缓存读数",
        ).to_dict())
    reading = TM.cache_reading(st.rows("usage_ledger"))
    assert reading["checked"] is False, reading
    assert reading["rate"] is None, reading
    assert reading["rows_without_cache"] == 1, reading
