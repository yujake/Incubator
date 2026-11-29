# -*- coding: utf-8 -*-
"""判据（反真空 + 端到端）：检索请求的终局词表只有四档，旧档 `no_results` / `gave_up`
在写入侧已死、在读取侧只做惰性折算。

## 业主裁定（2026-11-29 逐字）

「`no_results` 是模糊读数，需清晰定成下载不到、文件乱码这些具体原因」「`gave_up` 同理
是模糊的，撤掉该档。A 侧的职责是检索文献 → 分别尽力尝试下载 → 对下载成功的审内容，
内容符合目的则判收录，下载失败或乱码或内容不符目的的拒收，然后提交收工。」

## 这条判据钉什么（四格，含反真空）

| # | 钉什么 | 反真空 |
|---|---|---|
| a | `schema.SEARCH_OUTCOMES` 恰好是四档新词，旧档不在里面 | 有人把旧档加回词表 ⇒ 红 |
| b | `SearchRequest.validate()` 拒旧档、收新档（写侧不许再写旧词） | 旧档被 validate 放行 ⇒ 红 |
| c | `fold_search_request_row` 把历史行折成新档（读得进历史，不是改写历史）；`search_failed` 缺 `last_error` 时补一句可复核的迁移读数 | 折算丢 `last_error` / 原地改输入 ⇒ 红 |
| d | 彩排链的终局读数 `_search_request_problems`（`test_rehearsal_c1_literature_chain`）真的承重：旧档 / 误读成 ok / 整行缺失都必红 | 这条判据本身即反真空 |

不跑链、零模型、零网络：d 直接喂合成读数，证明彩排里那条 `all_rejected` 断言不是
"写成什么都能过"的橡皮图章（真链的读数由 c1 自己钉）。
"""
from __future__ import annotations

import pytest

from agentflow import schema as S

from test_rehearsal_c1_literature_chain import _search_request_problems

RETIRED = ("no_results", "gave_up")
NEW = ("ok", "all_rejected", "search_failed", "query_not_applicable")


def _row(outcome: str | None, **kw) -> dict:
    return {"request_id": "r-0001", "timestamp": "2026-01-01T00:00:00+08:00",
            "topic": "abelian group", "mode": "broad", "done": True,
            "outcome": outcome, **kw}


# ---------------------------------------------------------------- a 词表

def test_the_terminal_vocabulary_is_exactly_the_four_new_words() -> None:
    """a：词表就是那四档；撤掉的两档不在里面（加回一档 = 放宽整张表）。"""
    assert tuple(S.SEARCH_OUTCOMES) == NEW, S.SEARCH_OUTCOMES
    for old in RETIRED:
        assert old not in S.SEARCH_OUTCOMES, old
        assert old not in S.LEGACY_SEARCH_OUTCOMES.values(), old
    # 折算表只许是"旧 → 新"：两个旧档各指到一档新词，且目标都在词表里。
    assert set(S.LEGACY_SEARCH_OUTCOMES) == set(RETIRED), S.LEGACY_SEARCH_OUTCOMES
    assert set(S.LEGACY_SEARCH_OUTCOMES.values()) <= set(S.SEARCH_OUTCOMES)


# ---------------------------------------------------------------- b 写侧

@pytest.mark.parametrize("old", RETIRED)
def test_the_write_side_refuses_the_retired_words(old: str) -> None:
    """b：旧档写不进去（`validate()` 当场拒）—— 词表撤了，写口也必须跟上。"""
    row = S.SearchRequest(request_id="r-0001", timestamp="2026-01-01T00:00:00+08:00",
                          topic="abelian group", mode="broad", done=True, outcome=old,
                          last_error="历史现场：下载不到（夹具）")
    with pytest.raises(ValueError, match="outcome"):
        row.validate()


@pytest.mark.parametrize("new", NEW)
def test_the_write_side_accepts_every_new_word(new: str) -> None:
    """b'：四档新词都写得进（不是"只拒不认"—— 那样 A 就无路可走）。"""
    last_error = "下载不到：源侧 429（夹具）" if new == "search_failed" else None
    row = S.SearchRequest(request_id="r-0001", timestamp="2026-01-01T00:00:00+08:00",
                          topic="abelian group", mode="broad", done=True, outcome=new,
                          result_lit_ids=["000000"] if new == "ok" else [],
                          last_error=last_error)
    row.validate()


# ---------------------------------------------------------------- c 读侧折算

def test_history_rows_are_folded_on_read_and_the_input_is_not_mutated() -> None:
    """c：`no_results → all_rejected`、`gave_up → search_failed`；不原地改输入行。"""
    old_no = _row("no_results", last_error="查无此文（历史）")
    old_gave = _row("gave_up", last_error="")
    fresh = _row("ok", result_lit_ids=["000000"])

    folded_no = S.fold_search_request_row(old_no)
    folded_gave = S.fold_search_request_row(old_gave)
    folded_ok = S.fold_search_request_row(fresh)

    assert folded_no["outcome"] == "all_rejected", folded_no
    assert folded_gave["outcome"] == "search_failed", folded_gave
    assert folded_gave["last_error"].strip(), "折算成 search_failed 却没给可复核的原文"
    assert folded_ok == fresh and folded_ok is not fresh, "新档行应当原样复制、不折算"
    # 输入不许被改写（读侧折算不是迁移脚本：历史行还在盘上）。
    assert old_no["outcome"] == "no_results", old_no
    assert old_gave["outcome"] == "gave_up", old_gave


# ---------------------------------------------------------------- d 彩排读数的反真空

def test_the_rehearsal_terminal_reading_is_load_bearing() -> None:
    """d：彩排链那条终局读数真的承重（旧档 / 误读 / 缺失三种都必红）。"""
    good = [_row("all_rejected", topic="abelian group"),
            _row("ok", topic="notes", result_lit_ids=["000000"])]
    assert _search_request_problems(good) == [], _search_request_problems(good)

    for old in RETIRED:
        bad = [good[1], _row(old, topic="abelian group")]
        problems = _search_request_problems(bad)
        assert problems, f"旧档 {old!r} 仍被读成合格终局 ⇒ 词表撤了但彩排判据没跟"
        assert any("旧档" in p for p in problems), problems

    admitted = [_row("ok", topic="abelian group", result_lit_ids=["000000"]), good[1]]
    assert _search_request_problems(admitted), "一条没收录却读成 ok 也能过 ⇒ 判据没有对象"

    assert _search_request_problems([good[1]]), "检索行整行缺失也能过 ⇒ 判据没有对象"

    wrong_topic = [_row("all_rejected", topic="ball slicing"), good[1]]
    assert _search_request_problems(wrong_topic), "换了主题也能过 ⇒ 判据没有对象"

    not_done = [_row("all_rejected", topic="abelian group", done=False), good[1]]
    assert _search_request_problems(not_done), "请求没收口也能过 ⇒ 判据没有对象"
