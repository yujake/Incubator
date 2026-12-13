# -*- coding: utf-8 -*-
"""判据：`cache hit/miss` 有一个消费者（R3 / 读数审计 R23）。

## 现场（2026-12-02 读数审计 R23，本路复算）

`usage_ledger` 两格 `cache_hit_tokens` / `cache_miss_tokens` 由上游原值落账
（`llmseam.py:827`），读口 `tokenmeter_cache.cache_reading` 三态齐全 —— 但全仓
0 个生产调用点（`grep -c "cache_reading" src/` 只命中定义、再导出与注释）。
数据是真的，没人读 ⇒ 业主问的"cache 命中"在最后一趟仍然看不到。

## 处置：接线（不删）

命中率是用户会看的成本读数，所以选 (a)：预算页（`/api/budget` 的 `cache` 那一格）
显示 命中 token / 未命中 token / 命中率。不另算第二套口径：那一格逐键就是
`tokenmeter.cache_reading(rows)` 的返回；三态由它给（`checked=false` ⇒ `rate=null`，
不是 0%）。

## 这一份钉什么

| 判据 | 红端（反真空） |
|---|---|
| a `budget_face()["cache"]` 的命中/未命中/命中率 == `cache_reading` 的读数 | 删掉那一格 ⇒ 红 |
| b 它读的就是 `tokenmeter.cache_reading`（打桩成哨兵值 ⇒ 逐键相等） | 另写一套口径 ⇒ 红 |
| c 三态：账本没有读数 ⇒ `checked=false` / `rate=null`（不折成 0%） | 折成 0 ⇒ 红 |
| d 前端那一格真的打印 `b.cache.rate` / `hit_tokens` / `miss_tokens`，没查成写「没查成」 | 删掉前端消费 ⇒ 红（源码层） |
"""

from __future__ import annotations

import pathlib

import pytest

from agentflow import schema as S
from agentflow import tokenmeter as TM
from agentflow.store import Store
from agentflow.webui import readers as R

REPO = pathlib.Path(__file__).resolve().parents[1]
BUDGET_TSX = REPO / "ui" / "src" / "pages" / "Budget.tsx"


def _store(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


def _usage(st: Store, uid_hint: str, *, hit: int | None, miss: int | None) -> None:
    with st.tx("usage_ledger", "counters", actor="test") as tx:
        tx.upsert("usage_ledger", S.UsageEntry(
            usage_id=tx.alloc_id("usage"), scope="reason", role="B",
            tokens_in=(hit or 0) + (miss or 0), tokens_out=10,
            tokens_total=(hit or 0) + (miss or 0) + 10, usd=0.0,
            at="2026-12-02T00:00:00+00:00",
            note=f"夹具：{uid_hint}",
            cache_hit_tokens=hit, cache_miss_tokens=miss,
        ).to_dict())


# ============================================================ a 消费者存在且读数一致
def test_a_the_budget_face_carries_the_cache_reading(tmp_path: pathlib.Path) -> None:
    """a：预算面有 `cache` 那一格，值与 `cache_reading` 逐键相同。"""
    st = _store(tmp_path)
    _usage(st, "有缓存读数", hit=900, miss=100)
    _usage(st, "有缓存读数", hit=1750, miss=250)
    face = R.budget_face(st.root)
    assert "cache" in face, "预算面没有 cache 那一格 —— 命中读数仍然没人读"
    reading = TM.cache_reading(st.rows("usage_ledger"))
    assert face["cache"] == reading, (face["cache"], reading)
    assert face["cache"]["checked"] is True, face["cache"]
    assert face["cache"]["hit_tokens"] == 2650, face["cache"]
    assert face["cache"]["miss_tokens"] == 350, face["cache"]
    assert face["cache"]["rate"] == round(2650 / 3000, 6), face["cache"]


# ============================================================ b 唯一口径
def test_b_it_reads_tokenmeter_cache_reading_and_no_second_formula(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """b：把 `tokenmeter.cache_reading` 换成哨兵 ⇒ 预算面逐键照抄（没有第二套口径）。"""
    st = _store(tmp_path)
    _usage(st, "有缓存读数", hit=1, miss=1)
    sentinel = {"checked": True, "rate": 0.123456, "hit_tokens": 7, "miss_tokens": 9,
                "denominator_tokens": 16, "rows": 1, "rows_with_cache": 1,
                "rows_without_cache": 0, "partial_rows": 0, "complete": True,
                "why": "哨兵：只证明这一层读的是 cache_reading"}
    monkeypatch.setattr(TM, "cache_reading", lambda rows: dict(sentinel))
    face = R.budget_face(st.root)
    assert face["cache"] == sentinel, face["cache"]


# ============================================================ c 三态
def test_c_an_empty_ledger_is_not_zero_percent(tmp_path: pathlib.Path) -> None:
    """c：账本在盘上但一行缓存读数都没有 ⇒ `checked=false` / `rate=null`（不是 0%）。"""
    st = _store(tmp_path)
    face = R.budget_face(st.root)
    assert face["cache"]["checked"] is False, face["cache"]
    assert face["cache"]["rate"] is None, face["cache"]
    assert face["cache"]["why"], face["cache"]
    # 反真空：这里不是 0（"没查成"不许折成"命中率 0%"）。
    assert face["cache"]["rate"] != 0, face["cache"]


# ============================================================ d 前端消费者
def test_d_the_budget_page_prints_the_cache_cells() -> None:
    """d（源码层）：预算页真的画命中 / 未命中 / 命中率与「没查成」那一档。"""
    text = BUDGET_TSX.read_text(encoding="utf-8")
    assert "b.cache.checked" in text, "预算页没有判 cache 的三态"
    assert "b.cache.rate" in text, "预算页没有打印命中率"
    assert "b.cache.hit_tokens" in text, "预算页没有打印命中 token"
    assert "b.cache.miss_tokens" in text, "预算页没有打印未命中 token"
    assert "没查成" in text, "预算页没有「没查成」那一档"
    assert "cache_reading" in text or "前缀缓存命中" in text, "预算页没有说明这一格的口径"
