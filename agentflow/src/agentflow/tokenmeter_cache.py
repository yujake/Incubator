"""`usage_ledger` 的缓存命中读数（从 `tokenmeter` 搬出，只为守住 800 行体量基线）。"""
from __future__ import annotations

from typing import Any


def cache_reading(rows: Any) -> dict:
    """从 `usage_ledger` 行复算前缀缓存命中率（只读；让命中率只靠账本就能算）。

    ## 为什么需要它（2026-12-02 业主裁定）

    改前账本行只有 `note=cache=billed;in_hit=0.003`：`in_hit` 是单价，不是命中
    token 数。命中率只能拿会话事件反推（`temp/audit-burn`：94.9–95.7%），
    账本自己答不出"命中多少、未命中多少"。这一批给行补了
    `cache_hit_tokens` / `cache_miss_tokens` 两格，本函数是这两格的唯一读口。

    ## 口径

    - 分母是输入里划分成命中/未命中的那部分：两格都在时用 `hit + miss`；
      只有命中格时退回该行的 `tokens_in`（并把它记进 `partial_rows`，不假装完整）；
    - `rate = hit / 分母`，按 6 位小数收口（与 `usd` 的存储精度同一档）；
    - 三态：一行带读数的都没有 ⇒ `checked=False, rate=None`（"算不出来"不是 0）；
      有读数但有行缺格 ⇒ `checked=True, complete=False`（分母只覆盖有读数的那部分，
      少的那几行在 `rows_without_cache` 里如实计数）。

    返回键：`checked` / `rate` / `hit_tokens` / `miss_tokens` /
    `denominator_tokens` / `rows` / `rows_with_cache` / `rows_without_cache` /
    `partial_rows` / `complete` / `why`。
    """
    hit = 0
    miss = 0
    denominator = 0
    with_cache = 0
    without_cache = 0
    partial = 0
    total = 0
    for r in rows or ():
        total += 1
        h = r.get("cache_hit_tokens")
        m = r.get("cache_miss_tokens")
        if h is None and m is None:
            without_cache += 1
            continue
        with_cache += 1
        h_int = int(h or 0)
        m_int = int(m or 0)
        hit += h_int
        miss += m_int
        if m is None:
            # 只有命中格：退回该行 `tokens_in` 当分母，并如实记成"不完整"。
            partial += 1
            denominator += max(int(r.get("tokens_in") or 0), h_int)
        else:
            denominator += h_int + m_int
    if not with_cache:
        return {
            "checked": False, "rate": None, "hit_tokens": 0, "miss_tokens": 0,
            "denominator_tokens": 0, "rows": total, "rows_with_cache": 0,
            "rows_without_cache": without_cache, "partial_rows": 0,
            "complete": False,
            "why": ("账本里没有任何一行带 `cache_hit_tokens` / `cache_miss_tokens` "
                    "⇒ 命中率算不出来（不是 0）"),
        }
    rate = round(hit / denominator, 6) if denominator else None
    complete = without_cache == 0 and partial == 0
    return {
        "checked": True, "rate": rate, "hit_tokens": hit, "miss_tokens": miss,
        "denominator_tokens": denominator, "rows": total,
        "rows_with_cache": with_cache, "rows_without_cache": without_cache,
        "partial_rows": partial, "complete": complete,
        "why": (
            f"账本 {with_cache} 行有缓存读数、{without_cache} 行没有，"
            f"{partial} 行只有命中格；命中率 = {hit} / {denominator}"
            + ("" if complete else "（分母只覆盖有读数的那部分，不是全账本）")
        ),
    }


