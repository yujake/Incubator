# -*- coding: utf-8 -*-
"""precise 的第一问按标题字面找（filter=title.search:），命中就用它。

## 这条判据守的是什么（真机读数）

projects/task-flt-2（2026-12-05/06，search_requests 台账）里 9 条检索全废：
r-000005 的 topic 是逐字标题《The Last Theorem of Fermat for n=3》、mode=precise，
它撞在 OpenAlex 的 429 冷却上；r-000008 同题命中 3 条却全是 no_fulltext；
r-000001/r-000002 的宽主题捞回来的候选被 topicality 判掉 30 条
（Wireless Communications Through Reconfigurable Intelligent Surfaces 之类）。

本机现算（同一台机器、同一天）：

    provider.search("The Last Theorem of Fermat for n=3", "precise", "", 5)
      → 2 条，第一条标题逐字是《The Last Theorem of Fermat for n=3》
    provider.search(同题, "precise", 一段 40 词 description, 8)
      → 3 条，全是 Zenodo 上与本题无关的《Fermat Structures》系列

也就是说：topic 是逐字标题时，现有的"description 词项 OR topic 短语"会把精确命中挤掉，
而 filter=title.search: 这一路是稳的（实测 1 条，就是那一篇）。
本判据把"先按标题找、命中即用"钉住；不命中仍走原来的三档降级，召回不受损。

## 判据的形状（正控 / 负控 / 反真空）

* 正控：标题通道命中 ⇒ 只发这一问，词项那一路一次都不发，返回的就是那一篇；
* 负控（"找不到退回词项"）：标题通道 0 条 ⇒ 词项那一路照旧发出去、结果回得来；
* 反真空①：topical 模式不许发标题通道（那是 precise 的口径，不是全局）；
* 反真空②：标题通道的 filter 里必须逐字含 topic（不是空串、不是别的题）。
"""
from __future__ import annotations

import pytest

from agentflow import providers as P

TOPIC = "The Last Theorem of Fermat for n=3"
DESCRIPTION = (
    "classical infinite descent proof of Fermat's Last Theorem for exponent 3, "
    "Eisenstein integers Z[omega], lambda = 1 - omega, three coprime factors each a cube"
)


def _work(title: str, *, doi: str | None = None) -> dict:
    return {
        "id": f"https://openalex.org/W{abs(hash(title)) % 10**9}",
        "title": title,
        "doi": doi,
        "type": "article",
        "publication_year": 2019,
        "cited_by_count": 3,
        "language": "en",
        "open_access": {"is_oa": True, "oa_url": "https://example.org/x.pdf"},
        "primary_location": {"source": {"display_name": "J. Test"}, "pdf_url": None},
    }


EXACT = _work(TOPIC, doi="https://doi.org/10.1000/flt3")
OTHERS = [_work("On the Fermat last theorem for n = 4 and for n = 3"),
          _work("On the Case N = 3, of Fermat's Last Theorem")]


class _RoutingStub:
    """按 `filter` / `search` 分派的替身（把每一次真的发出去的参数都记下来）。"""

    def __init__(self, *, by_filter: dict | None = None, by_search: dict | None = None) -> None:
        self.by_filter = dict(by_filter or {})
        self.by_search = dict(by_search or {})
        self.calls: list[dict] = []

    def __call__(self, url, params=None, **kwargs):  # noqa: ANN001, ANN003 - 替身签名随被替者
        got = dict(params or {})
        self.calls.append({"url": url, "params": got, "kwargs": dict(kwargs)})
        flt = str(got.get("filter") or "")
        if flt:
            for key, payload in self.by_filter.items():
                if key in flt:
                    return payload
            return {"results": [], "meta": {"count": 0}}
        return self.by_search.get(str(got.get("search", "")),
                                  {"results": [], "meta": {"count": 0}})

    @property
    def filter_texts(self) -> list[str]:
        return [str(c["params"].get("filter", "")) for c in self.calls]

    @property
    def search_texts(self) -> list[str]:
        return [str(c["params"].get("search", "")) for c in self.calls]


def _provider(stub: _RoutingStub) -> P.OpenAlexProvider:
    P.http_get_json = stub
    return P.OpenAlexProvider(min_interval=0.0, retries=0, limiter=P.RateLimiter(0.0))


def test_positive_the_title_hit_is_used_and_the_term_query_is_not_sent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """正控：标题通道命中 ⇒ 词项那一路一次都不发，返回的就是精确那一篇。"""
    stub = _RoutingStub(by_filter={"title.search": {"results": [EXACT],
                                                    "meta": {"count": 1}}})
    monkeypatch.setattr(P, "http_get_json", stub)
    provider = _provider(stub)

    got = provider.search(TOPIC, "precise", DESCRIPTION, 5)

    assert [c.title for c in got] == [TOPIC], [c.title for c in got]
    filters = [f for f in stub.filter_texts if f]
    assert filters and "title.search" in filters[0], filters
    assert TOPIC.split(" for ")[0].split()[0] in filters[0], filters
    assert [t for t in stub.search_texts if t] == [], (
        "标题通道已命中，词项那一路不许再发："
        + repr(stub.search_texts)
    )


def test_negative_control_the_term_query_still_runs_when_the_title_channel_is_empty(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """负控：标题通道 0 条 ⇒ 词项那一路照旧发出去、结果回得来（召回不受损）。"""
    plan = P._plan_mode("precise", TOPIC, DESCRIPTION, 5)[0]
    stub = _RoutingStub(
        by_filter={"title.search": {"results": [], "meta": {"count": 0}}},
        by_search={plan.template["search"]: {"results": OTHERS,
                                            "meta": {"count": len(OTHERS)}}},
    )
    monkeypatch.setattr(P, "http_get_json", stub)
    provider = _provider(stub)

    got = provider.search(TOPIC, "precise", DESCRIPTION, 5)

    assert [c.title for c in got] == [w["title"] for w in OTHERS]
    sent = [t for t in stub.search_texts if t]
    assert sent and sent[0] == plan.template["search"], stub.search_texts


def test_negative_control_topical_mode_never_sends_a_title_filter(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """反真空①：`topical` 不发标题通道（那是 precise 的口径）。"""
    stub = _RoutingStub(by_search={"Eisenstein integers": {"results": OTHERS,
                                                           "meta": {"count": len(OTHERS)}}})
    monkeypatch.setattr(P, "http_get_json", stub)
    provider = _provider(stub)

    provider.search("Eisenstein integers", "topical", "", 5)

    assert [f for f in stub.filter_texts if "title.search" in f] == [], stub.filter_texts


def test_anti_vacuum_the_filter_carries_the_topic_verbatim() -> None:
    """反真空②：标题通道的 filter 里必须逐字含 topic（不是空串、不是别的题）。"""
    plan = P._plan_mode("precise", TOPIC, DESCRIPTION, 5)[0]
    flt = str(getattr(plan, "title_filter", "") or "")
    assert flt, "带 description 的 precise 必须有标题通道"
    for word in ("Fermat", "n=3"):
        assert word in flt, (word, flt)
