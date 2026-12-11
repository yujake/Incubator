# -*- coding: utf-8 -*-
"""判据：A 的判定三档（matched / none / unresolved）必须在 `search_requests` 上落得下、读得到。

| # | 钉什么 |
|---|---|
| ① | 三档各写一行：`located` 收 matched / none，`refutation` 收 unresolved；判定必须带理由（负控：没有理由拒） |
| ② | 读数面：`conductor.state` 的 `queues.search_requests.location` 数得对，`not_recorded` 单列（没判 ≠ 没找到） |
| ③ | 反真空：只留定位那一根轴（反证轴词表摘空）⇒ matched / none 照落，而 unresolved 落不了 |
| ④ | 两根轴不污染请求终局：`outcome="unresolved"` 照样被 `SEARCH_OUTCOMES` 拒 |

为什么落 `search_requests` 而不是 `literature`：`none` 这一档按定义没有对应的文献行
（没定位到就没有可挂的那一行），落到 `literature` 上会让它无处安放；而每条请求行
（含框架自动认领出来的那一趟）都一定在。理由与选表依据见
`temp/whitelist-a-fields/REPORT.md` 的 B 一节。
"""
from __future__ import annotations

import pytest

from agentflow import schema as S
from agentflow.tools import conductor_tools as CT
from agentflow.verify import verify_all

TS = "2026-12-11T08:00:00+08:00"


def _request(request_id: str, **kw) -> S.SearchRequest:
    return S.SearchRequest(request_id=request_id, timestamp=TS, topic="cube slicing",
                           mode="broad", **kw)


def _write(store, row: S.SearchRequest) -> None:
    """走真写口：`validate` + `store.tx`（与 `AgentA._enqueue_search_request` 同一条路）。"""
    row.validate()
    with store.tx("search_requests", actor="test") as tx:
        tx.upsert("search_requests", row.to_dict())


def _location(store) -> dict:
    """M 的读数面：`conductor.state` 的 `queues.search_requests.location`。"""
    return CT._queue_backlog(store)["search_requests"]["location"]


def test_all_three_verdicts_land_with_their_reason(store) -> None:
    """正控：matched / none / unresolved 各落一行，落完读得回来，读数面数得对。"""
    _write(store, _request(
        "r-000001", located="matched",
        located_reason="第 4 页定理 2.1 与本命题逐字一致（R14 的 exact 那一档）",
        located_pages="p. 4", located_quote="Let x be a point of the unit ball…"))
    _write(store, _request(
        "r-000002", located="none",
        located_reason="通读 12 页：三处最接近的段落都只讲到弱化版本，没有这条断言",
        closest_snippets=["第一段：只对 p=2 成立", "第二段：只给上界", "第三段：只给例子"]))
    _write(store, _request(
        "r-000003", refutation="unresolved",
        refutation_reason="查了勘误页、arXiv v2 与两份独立综述，都没有明确反驳，也没有独立确认"))
    # 老行（判过之前的那一档）：两格都空 —— 它是"还没判"，不是"没定位到"。
    _write(store, _request("r-000004"))

    back = {row["request_id"]: row for row in store.rows("search_requests")}
    assert back["r-000001"]["located"] == "matched", back["r-000001"]
    assert back["r-000001"]["located_pages"] == "p. 4"
    assert back["r-000002"]["located"] == "none"
    assert back["r-000002"]["closest_snippets"] == [
        "第一段：只对 p=2 成立", "第二段：只给上界", "第三段：只给例子"]
    assert back["r-000003"]["refutation"] == "unresolved"
    assert back["r-000004"]["located"] == "" and back["r-000004"]["refutation"] == ""

    # 数组字段的声明：`none` 那三段按由近到远排 ⇒ seq；`verify` 不报未声明数组字段。
    assert S.array_kinds("search_requests")["closest_snippets"] == "seq"
    assert verify_all(store).to_dict()["errors"] == []

    loc = _location(store)
    assert (loc["matched"], loc["none"], loc["unresolved"]) == (1, 1, 1), loc
    assert loc["not_recorded"] == 1, loc
    # 不许交给下游的那两条（none / unresolved）单列请求号；没判的不混进来。
    assert loc["unlocated_ids"] == ["r-000002", "r-000003"], loc


@pytest.mark.parametrize("kw", [
    {"located": "none"},
    {"located": "matched"},
    {"refutation": "unresolved"},
    {"refutation": "refuted"},
    {"located": "exact"},
    {"refutation": "maybe"},
    {"closest_snippets": None},
    {"closest_snippets": [""]},
])
def test_a_verdict_without_a_reason_or_with_a_word_outside_the_vocab_is_refused(
        kw: dict) -> None:
    """负控：每一档都必须带理由；词表外的取值在写盘之前拒（不许静默落成第四档）。"""
    with pytest.raises(ValueError):
        _request("r-000001", **kw).validate()


def test_the_verdict_is_not_a_fifth_search_outcome() -> None:
    """反真空②：判定三档与请求终局是两根轴 —— `outcome="unresolved"` 照样被拒。"""
    with pytest.raises(ValueError, match="outcome"):
        _request("r-000001", outcome="unresolved").validate()
    assert "unresolved" not in S.SEARCH_OUTCOMES, S.SEARCH_OUTCOMES
    assert {"matched", "none"} == set(S.LOCATION_VERDICTS)
    assert "unresolved" in S.REFUTATION_VERDICTS


def test_dropping_the_refutation_axis_blocks_only_unresolved(store,
                                                             monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空③：只留定位那一根轴 ⇒ 另两档照落，`unresolved` 落不了。

    这一步删掉的正是"unresolved 唯一能落的那一格"（反证轴词表），
    与"只留一个字段"同义：留下的定位轴照常收 matched / none。
    """
    monkeypatch.setattr(S, "REFUTATION_VERDICTS", ())
    with pytest.raises(ValueError, match="refutation"):
        _request("r-000003", refutation="unresolved",
                 refutation_reason="查过勘误与独立综述").validate()
    _write(store, _request("r-000001", located="matched", located_reason="逐字一致"))
    _write(store, _request("r-000002", located="none", located_reason="通读后没定位到"))
    loc = _location(store)
    assert (loc["matched"], loc["none"], loc["unresolved"]) == (1, 1, 0), loc
