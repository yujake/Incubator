# -*- coding: utf-8 -*-
"""判据（DANGLE，2026-11-21）：三条「文案说了、却没人管」的读数必须真的算得出来。

## 这一份钉什么

六条悬空指令里，有三条在本路能落盘的位置补了读数（写侧闸 / 文案改动归 COL2，
见 `temp/dangle/DANGLE-REPORT.md`）；这一份只钉那三处读数 —— 它们是"把文案从
'必须' 改成 '这是读数' "之后，文案指向的那个东西：

| # | 读数 | 它回答 | 反真空 |
|---|---|---|---|
| a | `litstage.intake_provenance` | `literature` 里哪些行没走过候选链（`direct`）、其中多少只有题录 | 把候选行删掉 ⇒ 同一条 literature 行必须从 `via_candidates` 掉进 `direct` |
| b | `closing.repeated_no_result_topics` + `retrieval_ok_rows` 的 detail | `no_results` 之后同一个 `topic` 原样重提过没有（可机械判的那一半） | 把"换了一个 topic"改成逐字相同 ⇒ 必须报；空白差异要先折叠 |
| c | `agent_b/stage_two.py` 的 `washed_count` / `proofs_total` | 回执里"洗了几份 / 还有几份没洗"的分母与分子 | 把 `optimized` 从 true 改回 false ⇒ 两个数必须跟着动 |

三条都是纯读数：不进 `status`、不产生 blocker、不改退出码（c 挂在 `run_once` 回执的
`stage_two` 上，b 挂在验收那一行的 detail 上，a 挂在 `readings.literature_intake` 上）。
零模型调用、零网络。
"""
from __future__ import annotations

import pathlib
import sys

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import conftest  # noqa: E402

from agentflow import closing as CL  # noqa: E402
from agentflow import litstage as L  # noqa: E402
from agentflow import schema as S  # noqa: E402
from agentflow.store import Store  # noqa: E402


# ------------------------------------------------------------------ 夹具


def _store(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


def _candidate(st: Store, *, slot: str = "000001", lit_id: str = "000001",
              rid: str = "r-000001") -> None:
    """一条已经提交（admitted）的候选 —— 它就是 `literature` 走过候选链的留痕。"""
    row = S.LitCandidate(slot=slot, batch=1, status="admitted", title="T",
                         request_id=rid, lit_id=lit_id, admitted_at=conftest.TS,
                         relevance="夹具：判过收")
    row.validate()
    with st.tx("lit_candidates", actor="test") as tx:
        tx.upsert("lit_candidates", row.to_dict())


def _judged_literature(st: Store) -> None:
    """一条走过候选链的文献 + 两条直登（一条有全文、一条只有题录）。"""
    conftest.add_literature(st, "000001", path="downloads/000001/a.pdf",
                            download={"status": "ok", "fulltext": "ok"})
    conftest.add_literature(st, "000002", path="downloads/000002/b.pdf",
                            download={"status": "ok", "fulltext": "ok"})
    conftest.add_literature(st, "000003", path=None,
                            download={"status": "skipped", "fulltext": "metadata_only"})
    _candidate(st, slot="000001", lit_id="000001")


# ============================================================ a 入口读数


def test_a_intake_provenance_separates_judged_from_direct(tmp_path: pathlib.Path) -> None:
    """a：候选链进来的那条记 `via_candidates`，另两条记 `direct`（题录那条再单列）。"""
    st = _store(tmp_path)
    _judged_literature(st)
    got = L.intake_provenance(st)
    assert got["checked"] is True, got
    assert got["literature"] == 3, got
    assert got["via_candidates"] == 1, got
    assert got["direct"] == 2, got
    assert set(got["direct_ids"]) == {"000002", "000003"}, got
    assert got["direct_with_fulltext"] == 1, got
    assert got["direct_without_fulltext"] == 1, got
    assert got["direct_without_fulltext_ids"] == ["000003"], got
    # 读数不是闸：它不写盘、不改任何一行的状态。
    assert {str(r.get("lit_id")) for r in st.rows("literature")} == {
        "000001", "000002", "000003"}


def test_a_anti_vacuum_removing_the_candidate_moves_the_row_into_direct(
        tmp_path: pathlib.Path) -> None:
    """a 的反真空：候选行不在 ⇒ 同一条 literature 行必须从 `via_candidates` 掉进 `direct`。"""
    st = _store(tmp_path)
    _judged_literature(st)
    before = L.intake_provenance(st)
    assert before["via_candidates"] == 1 and before["direct"] == 2, before

    with st.tx("lit_candidates", actor="test") as tx:
        tx.delete("lit_candidates", "000001", key_field="slot")
    after = L.intake_provenance(st)
    assert after["checked"] is True, after
    assert after["via_candidates"] == 0, after
    assert after["direct"] == 3, after
    assert "000001" in after["direct_ids"], after


def test_a_unreadable_tables_are_unknown_not_zero(monkeypatch: pytest.MonkeyPatch,
                                                  tmp_path: pathlib.Path) -> None:
    """a 的三态：表读不出来 ⇒ `checked=False` + 原因，不折成「全是直登」或「全都走过」。"""
    st = _store(tmp_path)

    def _boom(*_a, **_k):
        raise RuntimeError("夹具：表读不出来")

    monkeypatch.setattr(st, "rows", _boom)
    got = L.intake_provenance(st)
    assert got["checked"] is False, got
    assert "表读不出来" in str(got["reason"]), got
    assert got["literature"] is None and got["direct"] is None, got


def test_a_closing_exposes_the_reading_without_changing_the_gate(
        tmp_path: pathlib.Path) -> None:
    """a 的落点：收工门的 `readings` 里有 `literature_intake`，而它不产生 blocker。"""
    st = _store(tmp_path)
    _judged_literature(st)
    rep = CL.check_closing(st, checks=())
    assert "literature_intake" in rep.readings, sorted(rep.readings)
    got = rep.readings["literature_intake"]
    assert got["checked"] is True, got
    assert got["direct"] == 2, got
    assert not [f for f in rep.blockers if f.check == "literature_intake"], rep.blockers


# ============================================================ b 检索重试读数


def _req(rid: str, topic: str, outcome: str, ts: str) -> dict:
    return {"request_id": rid, "topic": topic, "outcome": outcome, "timestamp": ts}


def test_b_only_verbatim_repeats_are_reported() -> None:
    """b：`no_results` 之后换了 topic 的（哪怕只差一个词）不算原样重提。"""
    rows = [
        _req("r-000001", "Ball cube slicing", "no_results", "2026-11-21T00:28:58+08:00"),
        _req("r-000002", "cube slicing", "ok", "2026-11-21T00:30:00+08:00"),
        _req("r-000003", "Meyer Pajor sections", "no_results", "2026-11-21T00:31:00+08:00"),
        _req("r-000004", "Meyer Pajor sections", "no_results", "2026-11-21T00:32:00+08:00"),
    ]
    got = CL.repeated_no_result_topics(rows)
    assert [one["request_id"] for one in got] == ["r-000003"], got
    assert got[0]["retried_as"] == "r-000004", got


def test_b_anti_vacuum_swapping_the_topics_turns_the_reading_empty() -> None:
    """b 的反真空：把"原样重提"改成"换了一个词" ⇒ 读数必须归零（不是恒报）。"""
    rows = [
        _req("r-000001", "Ball cube slicing", "no_results", "2026-11-21T00:28:58+08:00"),
        _req("r-000002", "cube slicing", "ok", "2026-11-21T00:30:00+08:00"),
    ]
    assert CL.repeated_no_result_topics(rows) == [], CL.repeated_no_result_topics(rows)
    # 空白差异先折叠，再判"原样"（`  Meyer   Pajor  ` 与 `Meyer Pajor` 是同一个题面）。
    spaced = [dict(rows[0], topic="Meyer  Pajor sections", outcome="no_results"),
              dict(rows[0], request_id="r-000002", topic=" Meyer Pajor sections ",
                   outcome="ok", timestamp="2026-11-21T00:40:00+08:00")]
    assert len(CL.repeated_no_result_topics(spaced)) == 1, CL.repeated_no_result_topics(spaced)


def test_b_the_acceptance_reading_carries_the_new_detail(tmp_path: pathlib.Path) -> None:
    """b 的落点：`retrieval_ok_rows` 的 detail 里带四档读数与拒收理由分布（空的也要在）。

    2026-11-29 业主裁定撤掉 `no_results`（模糊兜底）之后，这一格的口径改成
    `ok` / `all_rejected` / `search_failed` / `query_not_applicable` 四档 +
    `rejection_reasons`（具体原因在候选行 `reason_code` 上）。
    """
    st = _store(tmp_path)
    _got, detail = CL._leg_reading(st, "retrieval_ok_rows", tmp_path)
    for key in ("ok", "all_rejected", "search_failed", "query_not_applicable",
                "rejection_reasons"):
        assert key in detail, detail
    assert detail["rejection_reasons"] == {}, detail
    assert detail["all_rejected"] == 0 and detail["search_failed"] == 0, detail


# ============================================================ c 二阶段读数


def test_c_stage_two_receipt_counts_washed_against_the_whole_table(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """c：回执里 `washed_count / proofs_total` 跟着「已洗」那一格走（0→1 不是恒值）。

    两个落点分开钉：

    - `closing.statements_optimization_candidates` 那两个数来自 `optimized_state`（唯一口径：
      true 只在"那一格写着 true、且签盖着现在这一版"时才给）—— 这里把那一格打桩成 true，
      两个数必须跟着动；
    - `agent_b/stage_two.py` 的回执只是把它带出来（不另算一遍）—— 打桩候选面，回执必须
      逐格带出同样的数。
    """
    from test_b_stage_two_self_drives import _once, _ws

    from agentflow import evidencebits as EB

    st = _ws(tmp_path)
    first = dict(_once(st).stage_two or {})
    assert first["checked"] is True, first
    assert first["proofs_total"] == 1, first
    assert first["washed_count"] == 0, first
    assert first["unwashed_count"] == 1, first

    # 落点一：全表读数跟 `optimized_state` 走（不跟盘上那个裸布尔走）。
    def _signed(_row, _no):
        return "true"

    monkeypatch.setattr(EB, "optimized_state", _signed)
    got = CL.statements_optimization_candidates(st)
    assert got["checked"] is True, got
    assert got["proofs_total"] == 1, got
    assert got["washed_count"] == 1, got

    # 落点二：B 的回执把候选面那两格原样带出来（`stage_two` 不另算一份）。
    monkeypatch.setattr(CL, "statements_optimization_candidates",
                        lambda _store: {"checked": True, "count": 0, "rows": [],
                                        "by_prompt_class": {}, "by_origin": {},
                                        "problems": [], "reason": "夹具",
                                        "proofs_total": 5, "washed_count": 3})
    second = dict(_once(st).stage_two or {})
    assert second["proofs_total"] == 5, second
    assert second["washed_count"] == 3, second
