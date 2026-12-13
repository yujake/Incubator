# -*- coding: utf-8 -*-
"""判据：A→B 那一跳的"可见"与"可执行" —— 认领结果回给 M，未处理文献绑定"该派 B"。

## 缺陷现场（审计 `temp/audit-mabc/REPORT.md` §1.3 M-1 / M-2、§2.3 A-2）

    框架只自动消费 search_requests→A.run_once（`conductor.py::consume_pending_search_requests`）；新 literature
    不会自动交给 B。默认 run-agent 的 loops 为空，自动认领跑确定性 AgentA.run_once
    （无 summon）⇒ "A 做完→B 收"完全靠 M 再派。另：M 派活内部自动认领 A 的检索队列，
    但认领结果不随这次派活返回。

改前读数：`consume_pending_search_requests` 的返回列表被三个调用点丢掉；生产不传
`log`，所以连日志都没有；只剩 `stats.consume_counts` 一个计数 ⇒ M 派活时框架顺手做了
A 的活，但"做了什么、交回了什么"没有随这次派活回到 M。

## 这一份钉什么

| # | 判据 | 反真空 |
|---|---|---|
| a | 正控（下一拍可执行读数）：`conductor.state` 的 `queues.literature` 同时给出 `unprocessed=N`、`should_dispatch=true`、`next_action`、`dispatch`（照抄就是一次派 B） | a2：把 `literature` 那一格摘回改前形状 ⇒ 同一个读法必红 |
| b | 正控（派活回执）：M 单件派活 ⇒ 回执 `detail` 里带"这次自动认领了什么"（请求号、新登记文献数、两条队列余量），且 `conductor.state.queues.last_consume` 逐条给请求号 / 台账号 / `result_lit_ids` | b2：摘掉认领读数（打桩成空）⇒ 回执里那句话必消失 |
| c | 三态：`literature` 读不出来 ⇒ `should_dispatch=null` + "没查成"的原话，不编 0 / 不编"该派 B" | —— |

零模型、零网络：A 的替身只做真 A 在提交那一刻做的那两笔写法（`done/outcome/result_lit_ids`）。
"""
from __future__ import annotations

import pathlib
import sys

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import conftest  # noqa: E402

from agentflow import conductor as CND  # noqa: E402
from agentflow import schema as S  # noqa: E402
from agentflow.conductor import Conductor  # noqa: E402
from agentflow.store import Store  # noqa: E402
from agentflow.tools import build_registry  # noqa: E402
from agentflow.tools import conductor_tools as CT  # noqa: E402

TASK_ID = "t-000001"


class _FakeA:
    """A 的替身：`run_once` 只做"真 A 在提交那一刻做的两笔写法"。

    真 A（`agent_a/run_once.py`）在同一个事务里把请求收成 `done/outcome` 并写
    `result_lit_ids`；本替身照抄这两格，带一份新的 `literature` 行（`processed=False`）。
    不模拟检索/下载 —— 本判据量的是"认领结果回没回到 M"，不是 A 的检索质量。
    """

    def __init__(self, store: Store) -> None:
        self.store = store
        self.calls: list[dict] = []

    def run_once(self) -> dict:
        self.calls.append({})
        with self.store.tx("search_requests", actor="agent-A") as tx:
            row = tx.find("search_requests", request_id="r-0001")
            assert row is not None, "夹具前提：待领请求 r-0001 在盘上"
            row["done"] = True
            row["outcome"] = "ok"
            row["result_lit_ids"] = ["000003"]
            tx.upsert("search_requests", row)
        with self.store.tx("literature", actor="agent-A") as tx:
            tx.upsert("literature", {
                "lit_id": "000003", "title": "夹具：A 这一趟新登记的那一篇",
                "processed": False, "path": "", "type": "J", "summary": "夹具"})
        return {"processed": 1, "registered": 1, "outcome": "ok",
                "request_id": "r-0001", "result_lit_ids": ["000003"]}


def _wired(tmp_path: pathlib.Path):
    """一个工作区：1 条已消化文献 + 1 条未消化文献 + 1 条待领检索请求 + A 的替身。"""
    store = Store(tmp_path)
    store.init()
    with store.tx("literature", actor="fixture") as tx:
        tx.upsert("literature", {"lit_id": "000001", "title": "夹具：已经消化过的",
                                 "processed": True, "path": "",
                                 "type": "J", "summary": "夹具"})
        tx.upsert("literature", {"lit_id": "000002", "title": "夹具：还没消化的",
                                 "processed": False, "path": "",
                                 "type": "J", "summary": "夹具"})
    with store.tx("search_requests", actor="fixture") as tx:
        tx.upsert("search_requests", {
            "request_id": "r-0001", "done": False, "attempts": 0,
            "timestamp": conftest.TS, "topic": "夹具：待认领的一条检索请求",
            "mode": "broad", "content_description": "夹具",
            "query": "夹具：待认领的一条检索请求", "submitted_by": "agent-D",
        })
    with store.tx("tasks", actor="fixture") as tx:
        tx.upsert("tasks", S.Task(
            task_id=TASK_ID, role="M", action="run", called_by="user",
            status="running", input_key=f"top:M:{TASK_ID}",
            detail="夹具：M 的顶趟", started_at=conftest.TS).to_dict())
    c = Conductor(store, registry={"A": ("object", _FakeA(store)),
                                   "E": ("object", object())})
    reg = build_registry(store=store, conductor=c).registry
    return store, c, reg


def _lit_dispatch(data: dict) -> tuple[str, dict]:
    """M 该不该派 B、照抄哪一句（"读法"只有这一处）。"""
    lit = dict((data.get("queues") or {}).get("literature") or {})
    return str(lit.get("next_action") or ""), dict(lit.get("dispatch") or {})


# ============================================================ a 下一拍：未处理 + 该派 B
def test_a_m_next_tick_binds_unprocessed_literature_to_dispatch_b(
        tmp_path: pathlib.Path) -> None:
    """a：`conductor.state` 同时给出「未处理 N 条」与「该派 B」的可执行读数。"""
    _store, _c, reg = _wired(tmp_path)
    res = reg.call("conductor.state", role="M")
    assert res.ok, res.error
    lit = dict(res.data["queues"]["literature"])
    assert lit["unprocessed"] == 1, lit
    assert lit["should_dispatch"] is True, lit
    action, dispatch = _lit_dispatch(res.data)
    assert "B" in action and "run_once" in action, (action, dispatch)
    assert dispatch.get("target_role") == "B", dispatch
    assert "run_once" in str(dispatch.get("task") or ""), dispatch


def test_a2_without_the_wiring_the_reader_is_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """a2 反真空：把 `literature` 那一格摘回改前形状（只有 rows/unprocessed/ids）⇒ 读法必红。"""
    _store, _c, reg = _wired(tmp_path)

    def legacy(store_: object) -> dict:
        rows = [dict(r) for r in store_.rows("literature")]
        pending = [r for r in rows if r.get("processed") is not True]
        return {"note": "", "literature": {
            "rows": len(rows), "unprocessed": len(pending),
            "unprocessed_ids": [str(r.get("lit_id") or "") for r in pending[:12]],
        }}

    monkeypatch.setattr(CT, "_queue_backlog", legacy)
    res = reg.call("conductor.state", role="M")
    action, dispatch = _lit_dispatch(res.data)
    assert action == "" and dispatch == {}, (
        "摘掉接线之后 M 仍读到「该派 B」⇒ a 的读数不是这条接线给的")


# ============================================================ b 派活回执：这次认领了什么
def test_b_the_summon_receipt_carries_what_the_auto_claim_did(
        tmp_path: pathlib.Path) -> None:
    """b：M 派一次活 ⇒ 回执 detail 带"这次认领了什么 + 还剩多少"，state 里逐条可查。"""
    store, _c, reg = _wired(tmp_path)
    with CND.calling_as(TASK_ID, "M"):
        res = reg.call("conductor.summon", role="M", target_role="E",
                       task="派活：列一遍实验", input_key="E.list")
    assert res.ok, res.error
    detail = str(res.data.get("detail") or "")
    for needle in ("自动认领", "r-0001", "自动认领了 1 条", "新登记 literature 1 篇",
                   "未消化文献"):
        assert needle in detail, (needle, detail)

    # 认领真的发生了：台账里有一条 A 的 consume 行。
    a_rows = [dict(r) for r in store.rows("tasks")
              if str(r.get("input_key") or "") == "consume:r-0001"]
    assert len(a_rows) == 1, a_rows
    assert str(a_rows[0].get("role")) == "A", a_rows[0]

    # 逐条读数：请求号 / 台账号 / A 在盘上记的新文献号。
    state = reg.call("conductor.state", role="M")
    last = dict(state.data["queues"]["last_consume"])
    assert last["checked"] is True, last
    assert last["last"]["count"] == 1, last
    one = dict(last["last"]["consumed"][0])
    assert one["request_id"] == "r-0001", one
    assert one["task_id"] == str(a_rows[0].get("task_id")), one
    assert one["lit_ids"] == ["000003"], one
    assert last["remaining"]["literature"] == 2, last["remaining"]


def test_b2_stubbing_the_claim_reading_out_silences_the_receipt(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """b2 反真空：把认领读数打桩成"没认领"（回执句为空）⇒ 回执里那句话必须消失。"""
    _store, _c, reg = _wired(tmp_path)
    real = Conductor.consume_reading

    def no_receipt(self) -> dict:
        got = dict(real(self))
        got["receipt"] = ""
        return got

    monkeypatch.setattr(Conductor, "consume_reading", no_receipt)
    with CND.calling_as(TASK_ID, "M"):
        res = reg.call("conductor.summon", role="M", target_role="E",
                       task="派活：列一遍实验", input_key="E.list")
    assert "自动认领" not in str(res.data.get("detail") or ""), res.data


# ============================================================ c 三态：读不到就说读不到
def test_c_unreadable_literature_is_unknown_not_zero(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """c：`literature` 读不出来 ⇒ `should_dispatch=null` + 原话，不编 0、不编"该派 B"。"""
    _store, _c, reg = _wired(tmp_path)
    real_rows = Store.rows

    def rows(self, name: str):
        if name == "literature":
            raise OSError("夹具：这条队列读不出来")
        return real_rows(self, name)

    monkeypatch.setattr(Store, "rows", rows)
    res = reg.call("conductor.state", role="M")
    assert res.ok, res.error
    lit = dict(res.data["queues"]["literature"])
    assert lit["unprocessed"] == -1, lit
    assert lit.get("should_dispatch") is None, lit
    assert "读不出来" in str(lit.get("next_action") or ""), lit
    assert dict(lit.get("dispatch") or {}) == {}, lit
