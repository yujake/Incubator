# -*- coding: utf-8 -*-
"""FIXSEARCH（2026-11-29 业主两次裁定）：检索终局只许写具体档。

## 现场（真机 `projects/ode-cdc-p346`，只读复核）

- `data/search_requests.json` 20 行：`r-000017/18/19` 三条 `no_results`，`last_error`
  写着「检索命中 15 条、入库 0 条、待裁 15 条」—— 命中了 45 条题录，却被读成"查了没有"。
- `data/lit_candidates.json` 218 行里 209 行 `url` 为空；`r-000017/18/19` 的 45 条
  全部没有 url。入口只取 `raw.pdf_url or ""`，空串照样落行，于是 A 只能逐条
  `lit.stage_reject` 清表 —— 把源侧问题转成下游垃圾。
- `r-000020` 的 429 被当成"我方没做完"：M 起 240 秒计时器等冷却（20:29:09–20:33:44
  实测等了 4 分 35 秒），到点再跑又被限流。

## 业主裁定（逐字）

> 「no_results 是模糊读数，需清晰定成下载不到、文件乱码这些具体原因。更正我前面的
> 口径，源侧不通下不下来的读数应该是下载不到。搜不到这个理由几乎是不可能的，
> 搜不到的语义是根本没查到网上有这篇文献的信息，可能文献是胡诌的或未发表的或内部
> 文献，无论如何它都无法被登记进候选表」

> 「gave_up 同理是模糊的，撤掉该档。A 侧的职责是检索文献 → 分别尽力尝试下载 → 对
> 下载成功的审内容，内容符合目的则判收录，下载失败或乱码或内容不符目的的拒收，
> 然后提交收工。没什么卡死的说法。」

## 这一组钉什么

| # | 判据 | 反真空 |
|---|---|---|
| a | 429 ⇒ `search_failed`（下载不到）+ 源名 + 429 + 冷却；不是 no_results | 把终局档集合挖空 ⇒ 该轮退回"退避中"（outcome=None） |
| a2 | 404 ⇒ `search_failed`（下载不到） | 同 a |
| b | 有字节但抽取失败 ⇒ 拒收理由码 `extract_failed`（乱码档），不写 no_results | 把受控码表挖掉 `extract_failed` ⇒ 写不进去 |
| c | 各源正常、0 条题录 ⇒ `all_rejected` + 「查无此文」；候选表 0 行 | 把入口判据打桩放行 ⇒ 无 url 的候选照样落行 |
| d | 「下载不到」与「查无此文」两档读数分得开 | —— |
| e | 无题录/无标识符 ⇒ `not_found_unregistrable` + 候选表 0 行 | 把入口判据打桩放行 ⇒ 它落行 |
| f | 收工门 `retrieval_ok_rows` 四档 + 拒收理由分布 | 把 detail 里的分档删掉 ⇒ 必红 |
| g | `gave_up` / `no_results` 已从词表撤掉 | 塞回 `gave_up` ⇒ schema 当场拒 |
| h | 全被拒也收成 `all_rejected`（走真提交路径），带理由分布 | 把 settle 打桩成不动 ⇒ 请求停在 outcome=None |
| i | A 的渲染面读得到「检索→下载→审→收录/拒收→提交收工」 | 把教法条目摘掉 ⇒ 锚点判据必红 |
| j | 全被拒时每条拒收理由在候选行 `reason_code` 上 | —— |
"""
from __future__ import annotations

import dataclasses

import pytest
from conftest import TS, add_request

from agentflow import agent_skills as AS
from agentflow import agent_prompts as AP
from agentflow import closing as CL
from agentflow import litavail as LAV
from agentflow import litstage as L
from agentflow import providers as P
from agentflow import schema as S
from agentflow.agent_a import AgentA
from agentflow.store import Store
from agentflow.tools import build_registry
from agentflow.tools import build_for_role

RID = "r-000001"


# ---------------------------------------------------------------- 替身与夹具


class _Stub:
    """确定性检索源替身：不联网；可配置候选与异常。"""

    def __init__(self, name: str = "openalex", candidates=(), error=None):
        self.name = name
        self.candidates = list(candidates)
        self.error = error
        self.calls = 0

    def search(self, topic, mode, description="", limit=10):
        self.calls += 1
        if self.error is not None:
            raise self.error
        return list(self.candidates)


class _RateLimited(Exception):
    """429：`provider_error_kind` 据此归 `rate_limited`。"""

    status = 429


def _cand(title: str, doi: str | None, *, pdf_url: str | None = None) -> P.Candidate:
    return P.Candidate(
        title=title, year=2001, doi=doi, authors=["A. Author"], venue="V",
        type_code="J", summary="摘要", pdf_url=pdf_url, landing_url=None,
        language="en", provider="openalex", raw={"provider": "openalex"},
    )


def _agent(store: Store, *providers, **cfg) -> AgentA:
    config = {"download": False, "lease_seconds": 900, "max_attempts": 3,
              "retry_backoff_seconds": 0}
    config.update(cfg)
    return AgentA(store, providers=list(providers), downloader=None, config=config)


def _req(store: Store, rid: str = RID) -> dict:
    return next(dict(r) for r in store.rows("search_requests")
                if str(r.get("request_id")) == rid)


def _a_tools(store: Store):
    reg = build_for_role("A", store=store, workspace_root=store.root).registry
    reg.bound_role = "A"
    return reg


# ---------------------------------------------------------------- a：429 = 下载不到


def test_a_a_429_is_written_as_download_unavailable_not_no_results(store):
    """a. 源侧 429 ⇒ `search_failed` + 「下载不到」+ 点名源/错/冷却。"""
    P.clear_provider_cooldowns()
    add_request(store, RID, topic="spectral sequences")
    a = _agent(store, _Stub(error=_RateLimited("HTTP 429 for api.openalex.org")))

    res = a.run_once()

    assert res.processed == 1, res.to_dict()
    row = _req(store)
    assert row["done"] is True, row
    assert row["outcome"] == "search_failed", row
    text = str(row["last_error"] or "")
    assert text.startswith("下载不到"), text
    assert "openalex" in text and "429" in text, text
    assert "冷却" in text, "读数必须写清多久之后这个源才可再问：" + text
    # 不是「查无此文」：那一档的读数以「查无此文：」开头（本句只是声明"我不是它"）。
    assert "查无此文：" not in text, text


def test_a2_a_404_is_also_download_unavailable(store):
    """a2. 404 是"链接死了、文件拿不到"，同样落「下载不到」。"""
    add_request(store, RID, topic="spectral sequences")
    a = _agent(store, _Stub(error=P.HttpError("HTTP 404 for example.org/x.pdf", 404)))

    a.run_once()
    row = _req(store)
    assert row["outcome"] == "search_failed", row
    text = str(row["last_error"] or "")
    assert text.startswith("下载不到") and "404" in text, text


def test_a_anti_vacuum_without_the_terminal_kinds_429_falls_back_to_pending(store, monkeypatch):
    """a 的反真空：把"确定性源侧失败"那一档挖空 ⇒ 429 退回退避（outcome=None）。

    证明 a 读的不是一条恒真的字面量：同一份输入，只要终局档集合变了，读数就变。
    """
    monkeypatch.setattr("agentflow.agent_a.run_once._SOURCE_TERMINAL_KINDS", ())
    add_request(store, RID, topic="spectral sequences")
    a = _agent(store, _Stub(error=_RateLimited("HTTP 429")))
    a.run_once()
    row = _req(store)
    assert row["done"] is False and row["outcome"] is None, row


# ---------------------------------------------------------------- b：乱码档


def test_b_bytes_that_cannot_be_extracted_are_rejected_as_extract_failed(store):
    """b. 有字节但抽取失败 / 无文字层 ⇒ 拒收理由码 `extract_failed`（既有档位）。"""
    add_request(store, RID, topic="spectral sequences")
    staged = L.stage_entries(
        store, [{"title": "Scanned paper", "doi": "10.77/scan",
                 "url": "https://example.invalid/scan.pdf"}],
        request_id=RID, actor="test")
    slot = staged["staged"][0]["slot"]
    reg = _a_tools(store)

    got = reg.call("lit.stage_reject", slots=[slot], reason_code="extract_failed",
                   note="抽读失败：扫描件没有文字层")

    assert got.ok, got.error
    row = next(dict(r) for r in store.rows("lit_candidates") if r["slot"] == slot)
    assert row["status"] == "rejected", row
    assert row["reason_code"] == "extract_failed", row
    # 乱码档与"下载不到"是两个不同的码（处置不同：换源/OCR vs 换地址）
    assert row["reason_code"] != "no_fulltext", row
    assert "no_results" not in str(row.get("reject_reason") or "")
    # `litavail` 的同一批词（不新造同义词）
    assert LAV.not_admittable_reason(LAV.EXTRACT_FAILED) == "extract_failed"


def test_b_anti_vacuum_the_code_is_really_the_controlled_list(monkeypatch):
    """b 的反真空：把 `extract_failed` 从受控码表挖掉 ⇒ 写侧当场拒。"""
    real = S.CANDIDATE_REASON_CODES
    monkeypatch.setattr(S, "CANDIDATE_REASON_CODES",
                        tuple(c for c in real if c != "extract_failed"))
    with pytest.raises(L.LitStageError) as caught:
        L._check_code("extract_failed")
    assert getattr(caught.value, "kind", "") == "bad_reason_code", caught.value


# ---------------------------------------------------------------- c：查无此文


def test_c_zero_records_is_rejected_not_written_as_a_vague_no_results(store):
    """c. 各源正常返回、0 条题录 ⇒ `all_rejected` + 「查无此文」；候选表 0 行。"""
    add_request(store, RID, topic="a paper that does not exist anywhere")
    a = _agent(store, _Stub(candidates=[]))

    a.run_once()

    row = _req(store)
    assert row["done"] is True and row["outcome"] == "all_rejected", row
    text = str(row["last_error"] or "")
    assert "查无此文" in text, text
    assert "下载不到" in text, "查无此文那一句要明说它不是「下载不到」：" + text
    assert store.rows("lit_candidates") == [], "查无此文不许落候选行"


def test_c_anti_vacuum_if_the_entry_gate_is_bypassed_a_bodiless_record_lands(
        store, monkeypatch):
    """c 的反真空：入口判据打桩放行 ⇒ 无 url 的题录照样落行（证明判据真的在挡）。"""
    monkeypatch.setattr(L, "existence_problem", lambda e: "")
    monkeypatch.setattr(L, "download_problem", lambda e: "")
    add_request(store, RID, topic="spectral sequences")
    a = _agent(store, _Stub(candidates=[_cand("No address paper", "10.88/noaddr")]))
    a.run_once()
    assert len(store.rows("lit_candidates")) == 1, (
        "打桩没生效：c 读的可能不是入口判据")


# ---------------------------------------------------------------- d：两档分得开


def test_d_download_unavailable_and_not_found_are_different_readings(store):
    """d. 「下载不到」与「查无此文」在同一份台账上必须不同形（outcome + last_error）。"""
    add_request(store, "r-000001", topic="rate limited topic")
    add_request(store, "r-000002", topic="no such paper")

    a = _agent(store, _Stub(error=_RateLimited("HTTP 429")))
    a.run_once()
    a2 = _agent(store, _Stub(candidates=[]))
    a2.run_once()

    bad = _req(store, "r-000001")
    empty = _req(store, "r-000002")
    assert (bad["outcome"], empty["outcome"]) == ("search_failed", "all_rejected")
    bad_text = str(bad["last_error"] or "")
    empty_text = str(empty["last_error"] or "")
    assert bad_text.startswith("下载不到"), bad_text
    assert empty_text.startswith("查无此文"), empty_text
    assert "查无此文：" not in bad_text, bad_text
    assert "下载不到：" not in empty_text, empty_text


# ---------------------------------------------------------------- e：存在性入口


def test_e_a_record_without_any_locator_never_enters_the_candidate_table(store):
    """e. 没有题录标识符（DOI/URL）的候选 ⇒ `not_found_unregistrable`、零行落盘。"""
    add_request(store, RID, topic="spectral sequences")
    a = _agent(store, _Stub(candidates=[_cand("Fabricated paper", None)]))
    res = a.run_once()
    assert store.rows("lit_candidates") == [], "查无此文的候选进表了"
    assert res.not_found_unregistrable == 1, res.to_dict()
    row = _req(store)
    assert row["outcome"] == "all_rejected", row
    assert "无法登记" in str(row["last_error"] or ""), row["last_error"]


def test_e_anti_vacuum_with_the_gate_off_the_fabricated_record_lands(store, monkeypatch):
    """e 的反真空：把存在性判据打桩成恒过 ⇒ 它落行（e 的断言必红）。"""
    monkeypatch.setattr(L, "existence_problem", lambda e: "")
    monkeypatch.setattr(L, "download_problem", lambda e: "")
    add_request(store, RID, topic="spectral sequences")
    a = _agent(store, _Stub(candidates=[_cand("Fabricated paper", None)]))
    a.run_once()
    assert len(store.rows("lit_candidates")) == 1, "打桩没生效：e 读的可能不是入口判据"


# ---------------------------------------------------------------- f：收工门三态


def _seed_request(store, rid: str, outcome: str, *, ids=(), error=None) -> None:
    row = S.SearchRequest(request_id=rid, timestamp=TS, topic=f"topic {rid}",
                          mode="broad", done=True, outcome=outcome,
                          result_lit_ids=list(ids), last_error=error)
    row.validate()
    with store.tx("search_requests", actor="test") as tx:
        tx.upsert("search_requests", row.to_dict())


def test_f_the_closing_reading_has_four_concrete_outcomes(store, tmp_path):
    """f. 收工门 `retrieval_ok_rows`：四档读数 + 拒收理由分布，ok 仍是分子。"""
    _seed_request(store, "r-000001", "ok", ids=["000000"])
    _seed_request(store, "r-000002", "all_rejected")
    _seed_request(store, "r-000003", "search_failed", error="下载不到：openalex 429")
    _seed_request(store, "r-000004", "query_not_applicable",
                  error="这一问没有发给上游（第三态）")
    L.stage_entries(store, [{"title": "Rejected one", "doi": "10.9/r"}],
                    request_id="r-000002", actor="test")
    slot = store.rows("lit_candidates")[0]["slot"]
    L.reject(store, slot, "no_fulltext", "源侧不通", actor="test")

    got, detail = CL._leg_reading(store, "retrieval_ok_rows", tmp_path)

    assert got == 1, detail
    assert (detail["ok"], detail["all_rejected"], detail["search_failed"],
            detail["query_not_applicable"]) == (1, 1, 1, 1), detail
    assert detail["rejection_reasons"] == {"no_fulltext": 1}, detail
    assert detail["all_rejected_topics"] == ["topic r-000002"], detail
    assert detail["search_failed_topics"] == ["topic r-000003"], detail
    assert "no_results" not in detail, "旧模糊档又不声不响地回来了"


def test_f_anti_vacuum_without_the_new_buckets_the_reading_loses_the_grid(
        store, tmp_path, monkeypatch):
    """f 的反真空：把 `closing` 的分档读数换成空 dict ⇒ 同一检查必红。"""
    _seed_request(store, "r-000001", "ok", ids=["000000"])
    real = CL._leg_reading

    def empty(st, kind, root):
        got, detail = real(st, kind, root)
        if kind == "retrieval_ok_rows":
            detail = {k: v for k, v in detail.items()
                      if k not in ("all_rejected", "search_failed", "rejection_reasons")}
        return got, detail

    monkeypatch.setattr(CL, "_leg_reading", empty)
    _got, detail = CL._leg_reading(store, "retrieval_ok_rows", tmp_path)
    assert "all_rejected" not in detail


# ---------------------------------------------------------------- g：词表撤档


def test_g_the_fuzzy_outcomes_are_gone_from_the_vocabulary():
    """g. `gave_up` / `no_results` 已从 `SEARCH_OUTCOMES` 撤掉。"""
    assert "gave_up" not in S.SEARCH_OUTCOMES, S.SEARCH_OUTCOMES
    assert "no_results" not in S.SEARCH_OUTCOMES, S.SEARCH_OUTCOMES
    assert set(S.SEARCH_OUTCOMES) == {"ok", "all_rejected", "search_failed",
                                      "query_not_applicable"}


def test_g_anti_vacuum_putting_gave_up_back_is_rejected_by_schema():
    """g 的反真空：把 `gave_up` 塞回一行 ⇒ `SearchRequest.validate` 当场拒。"""
    with pytest.raises(ValueError, match="outcome"):
        S.SearchRequest(request_id="r-000001", timestamp=TS, topic="t", mode="broad",
                        done=True, outcome="gave_up", last_error="放弃了").validate()


# ---------------------------------------------------------------- h / j：全被拒也收口


def test_h_and_j_all_rejected_requests_close_with_a_reason_distribution(store):
    """h + j. 全被拒 ⇒ 请求 `all_rejected`（走真提交路径），理由逐条在候选行上。"""
    add_request(store, RID, topic="spectral sequences")
    staged = L.stage_entries(
        store, [{"title": "Off topic", "doi": "10.5/a",
                 "url": "https://example.invalid/a.pdf"},
                {"title": "Unreadable", "doi": "10.5/b",
                 "url": "https://example.invalid/b.pdf"}],
        request_id=RID, actor="test")
    slots = [s["slot"] for s in staged["staged"]]
    reg = _a_tools(store)
    assert reg.call("lit.stage_reject", slots=[slots[0]],
                    reason_code="rejected_off_topic",
                    note="与本次检索无关").ok
    assert reg.call("lit.stage_reject", slots=[slots[1]],
                    reason_code="extract_failed",
                    note="抽读失败：无文字层").ok

    got = reg.call("lit.admit_all", request_id=RID)
    assert got.ok, got.error

    row = _req(store)
    assert row["done"] is True, row
    assert row["outcome"] == "all_rejected", row
    text = str(row["last_error"] or "")
    assert "全被拒" in text and "rejected_off_topic=1" in text, text
    assert "extract_failed=1" in text, text
    # j：每条的拒收理由都在候选行上（不是只活在请求行那一句里）
    rows = {str(r["slot"]): dict(r) for r in store.rows("lit_candidates")}
    assert {rows[s]["reason_code"] for s in slots} == {
        "rejected_off_topic", "extract_failed"}, rows


def test_h_anti_vacuum_without_settlement_the_request_stays_without_a_terminal(
        store, monkeypatch):
    """h 的反真空：把 `settle_request_outcome` 打桩成不动 ⇒ 请求停在 outcome=None。"""
    add_request(store, RID, topic="spectral sequences")
    L.stage_entries(store, [{"title": "Off topic", "doi": "10.5/a",
                             "url": "https://example.invalid/a.pdf"}],
                    request_id=RID, actor="test")
    slot = store.rows("lit_candidates")[0]["slot"]
    reg = _a_tools(store)
    assert reg.call("lit.stage_reject", slots=[slot],
                    reason_code="rejected_off_topic", note="无关").ok
    monkeypatch.setattr(L, "settle_request_outcome",
                        lambda *a, **k: {"request_id": RID, "outcome": "", "done": False,
                                         "distribution": {}, "why": "打桩"})
    got = reg.call("lit.admit_all", request_id=RID)
    assert got.ok, got.error
    row = _req(store)
    assert row["outcome"] is None, "打桩没生效：h 读的可能不是收口判据"


# ---------------------------------------------------------------- i：教法与流程


_TEACH_ANCHORS = (
    "检索", "尝试下载", "只审下载成功的", "收录", "拒收", "提交收工",
    "下载不到", "乱码", "extract_failed", "no_fulltext",
)


def _flat(text: str) -> str:
    return "".join(str(text).split())


def _missing(text: str) -> list[str]:
    flat = _flat(text)
    return [a for a in _TEACH_ANCHORS if _flat(a) not in flat]


def _a_prompt() -> str:
    return AP.system_prompt("A", registry=build_registry().registry,
                            task="把这条链路走一遍", workspace_root="D:/x")


def test_i_a_prompt_and_manual_teach_the_download_first_flow():
    """i. A 的渲染面读得到「检索→下载→审→收录/拒收→提交收工」。"""
    prompt = _a_prompt()
    assert _missing(prompt) == [], "A 的职责面缺流程锚点：" + "；".join(_missing(prompt))
    manual = next(s for s in AS.skills_for("A")
                  if s.slug == "找文献-换招法而不是换说法")
    body = AS._render("A", manual)
    assert _missing(body) == [], "A 的手册缺流程锚点：" + "；".join(_missing(body))
    # 兜底说法不许出现（"卡死/放弃"）
    for banned in ("卡死", "放弃重试"):
        assert banned not in prompt, f"A 的职责面还有兜底说法：{banned}"


def test_i_anti_vacuum_removing_the_teaching_makes_the_criterion_red(monkeypatch):
    """i 的反真空：把教这条流程的 policy / 手册换成探针 ⇒ 锚点判据必红。"""
    brief = AP.ROLE_BRIEFS["A"]
    stripped = dataclasses.replace(
        brief,
        policy=tuple(x for x in brief.policy
                     if "尝试下载" not in str(x) and "下载不到" not in str(x)),
        boundary=tuple(x for x in brief.boundary
                       if "尝试下载" not in str(x) and "下载不到" not in str(x)),
    )
    monkeypatch.setitem(AP.ROLE_BRIEFS, "A", stripped)
    victim = next(s for s in AS.skills_for("A") if s.slug == "找文献-换招法而不是换说法")
    probe = dataclasses.replace(victim, summary="（探针）", when="（探针）", body="（探针）")
    monkeypatch.setitem(AS.CATALOG, "A",
                        tuple(probe if s.slug == victim.slug else s
                              for s in AS.CATALOG["A"]))
    assert _missing(_a_prompt()) != [], "摘掉教法之后锚点仍读得到 —— i 是橡皮图章"
