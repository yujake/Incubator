# -*- coding: utf-8 -*-
"""判据 ①：`lit.admit`（单数）的空结果必须自带理由 + 计数（C1FIX-DEADSTATE，2026-11-23）。

## 现场（全仓扫描 `projects/*/runs/*.json`，6 处）

`temp/c1fixdead/scan_single_admit_empty.py` 复算出的那 6 处都是同一个形状
（`ok=True` + `admitted=[]` + `reason=""`）：

    dct-min4-20261111  r-000001 batch=2  refused=[duplicate_doi]           reason=''
    dct-min4-20261111  r-000001 batch=3  refused=[overlap_ok_false]        reason=''
    dct-min4-20261111  r-000002 batch=1  refused=[missing_relevance]       reason=''
    lp-ball-10         r-000005 batch=1  refused=[already_terminal(admitted)] reason=''
    lp-ball-10         r-000005 batch=1  refused=[already_terminal(rejected)] reason=''
    lp-ball-8          r-000002 batch=1  refused=[already_terminal(admitted)] reason=''

一次成功的逐条判收（`ok=True`），回执却说不出"为什么一条都没收、下一步做什么"——
模型只能把它读成"这一笔没成立"，于是原样再调一次（与 `lit.admit_all` 上 C1-ROOTFIX
治过的那个空转同形）。

## 改法（同一处词表，不造第二套）

`litstage.admit` 的 `admitted == []` 那一支接 `litstage.empty_batch_reason(...)`
（`EMPTY_REASONS` 四档按盘上的事实分：`no_pending_candidates` / `already_cleared` /
`all_rejected` / `nothing_admitted`），计数照旧写进同一句。理由写在 `reason` 这一格
（已在 `lit.admit` 的冻结声明里，p325 不重冻）。

唯一与 `lit.admit_all` 不同的是最后那句「接下来做什么」（`empty_batch_reason(tail=...)`）：
单数路径不写定稿、不清表、不归档，照抄提交批那句就是假话；分档与词表仍是同一处实现。

## 三格 + 反真空

| 格 | 用例 | 它要证明的事 |
|---|---|---|
| a | `test_a_a_slot_without_relevance_says_nothing_admitted` | 缺 relevance ⇒ `nothing_admitted` + 计数 + "行保持原样" |
| b | `test_b_a_rejected_slot_says_all_rejected` | 已判拒的槽再判一次 ⇒ `all_rejected`（不是"没成"） |
| c | `test_c_a_batch_with_nothing_pending_says_no_pending_candidates` | 该批已没有待判槽 ⇒ `no_pending_candidates`（零槽位那一档） |
| d | `test_d_putting_the_empty_reason_back_turns_the_criterion_red` | 反真空：把产出点打桩回 `""` ⇒ 判据必须报"空结果没有理由" |
| e | `test_e_a_successful_admit_carries_no_noise` | 正控：`admitted` 非空时 `reason` 仍是空串（不落噪声） |

判据本体只有 `_problem(got)`：a/b/c 必须返回空串，d 必须返回非空串。
"""
from __future__ import annotations

import pathlib

import pytest

from agentflow import litavail as AV
from agentflow import litstage as L
from agentflow.store import Store
from agentflow.tools import build_for_role

RID = "r-000001"


# ====================================================================== 判据本体


def _problem(got: dict) -> str:
    """这一份空结果回执读得懂吗？返回问题串（空串 = 通过）。

    三问，一条都不能少：
    1. `reason` 非空（空串 = 模型只能读成"没成、再试一次"）；
    2. `reason` 以 `EMPTY_REASONS` 里的某一档开头（受控前缀，机器可复算）；
    3. `reason` 里带计数（`槽位=` / `判拒=`）—— 只给一句"没有可收的"，读者仍然要
       自己猜"是没有候选、还是全被拒了"。
    """
    if got.get("ok") is not True:
        return f"这一笔不是成功回执（kind={got.get('kind')!r}）⇒ 不在本判据的作用域里"
    if got.get("admitted"):
        return "admitted 非空 ⇒ 这一笔不是空结果（本判据只管空结果）"
    reason = str(got.get("reason") or "")
    if not reason.strip():
        return "空结果的 reason 是空串 ⇒ 模型只能读成『没成，再试一次』"
    if not any(reason.startswith(code) for code in L.EMPTY_REASONS):
        return f"reason 不以受控前缀开头（{L.EMPTY_REASONS}）：{reason[:60]!r}"
    if "槽位=" not in reason or "判拒=" not in reason:
        return f"reason 里没有计数（槽位= / 判拒=）：{reason[:80]!r}"
    return ""


# ====================================================================== 夹具


@pytest.fixture(autouse=True)
def _fresh_readbacks():
    L.reset_readbacks()
    yield
    L.reset_readbacks()


@pytest.fixture
def store(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


@pytest.fixture
def reg(store: Store):
    registry = build_for_role("A", store=store, workspace_root=store.root).registry
    registry.bound_role = "A"
    return registry


def _entry(title: str, doi: str, *, relevance: str | None) -> dict:
    row = {"title": title, "doi": doi, "provider": "stub", "year": 2020,
           "type_code": "J", "summary": "摘要"}
    if relevance is not None:
        row["relevance"] = relevance
    return row


def _stage(reg, entries) -> list[str]:
    res = reg.call("lit.stage_add", request_id=RID, entries=entries)
    assert res.ok, res.error
    return [str(x["slot"]) for x in res.unwrap()["staged"]]


def _audited(store: Store, reg, slots) -> None:
    """把"回读 + 可读性判定"两格满足掉（本文件测的是空结果的回执，不是那两格）。"""
    from conftest import lit_availability, lit_readback

    lit_readback(reg, RID)
    lit_availability(store, RID, slots, tier=AV.READABLE)


def _admit(reg, slots) -> dict:
    res = reg.call("lit.admit", request_id=RID, items=[
        {"slot": s, "availability": AV.READABLE} for s in slots])
    assert res.ok, res.error
    return dict(res.unwrap())


# ====================================================================== a 缺 relevance


def test_a_a_slot_without_relevance_says_nothing_admitted(reg, store: Store) -> None:
    """a：候选行缺 relevance ⇒ 一条都没判收，但回执必须说清为什么、下一步做什么。"""
    slots = _stage(reg, [_entry("A paper without relevance", "10.90/a", relevance=None)])
    _audited(store, reg, slots)
    got = _admit(reg, slots)
    assert got["admitted"] == [], got
    assert _problem(got) == "", _problem(got)
    assert got["reason"].startswith("nothing_admitted"), got["reason"]
    assert "槽位=1" in got["reason"] and "入闸拒=1" in got["reason"], got["reason"]
    # 单数路径不写定稿、不清表、不归档 ⇒ 结尾那句不许照抄提交批（那是假话）。
    assert "行都已清表" not in got["reason"], got["reason"]
    assert "行保持原样" in got["reason"], got["reason"]


# ====================================================================== b 已判拒


def test_b_a_rejected_slot_says_all_rejected(reg, store: Store) -> None:
    """b：已判拒的槽再逐条判一次 ⇒ `all_rejected`（终态是事实，不是"没成"）。"""
    slots = _stage(reg, [
        _entry("Rejected paper", "10.90/b", relevance="与本次检索相关"),
        _entry("Still pending paper", "10.90/b2", relevance="与本次检索相关"),
    ])
    _audited(store, reg, slots)
    rejected = reg.call("lit.stage_reject", slots=[slots[0]],
                        reason_code="rejected_off_topic", note="夹具：与本次检索无关")
    assert rejected.ok, rejected.error
    got = _admit(reg, [slots[0]])
    assert got["admitted"] == [], got
    assert _problem(got) == "", _problem(got)
    assert got["reason"].startswith("all_rejected"), got["reason"]
    assert "槽位=1" in got["reason"] and "判拒=1" in got["reason"], got["reason"]
    # 另一槽仍是待判（这一笔没有顺手替它做决定）
    left = {str(r.get("slot")) for r in store.rows("lit_candidates")
            if str(r.get("request_id")) == RID and str(r.get("status")) == "pending"}
    assert left == {slots[1]}, (left, slots)


# ====================================================================== c 零槽位


def test_c_a_batch_with_nothing_pending_says_no_pending_candidates(reg, store: Store) -> None:
    """c：`batch` 里已经没有待判的槽 ⇒ `no_pending_candidates`（零槽位那一档也要有理由）。"""
    slots = _stage(reg, [_entry("Only paper in batch 1", "10.90/c", relevance="相关")])
    _audited(store, reg, slots)
    first = _admit(reg, slots)
    assert first["admitted"] and first["reason"] == "", first
    res = reg.call("lit.admit", request_id=RID, batch=1)
    assert res.ok, res.error
    got = dict(res.unwrap())
    assert got["admitted"] == [], got
    assert _problem(got) == "", _problem(got)
    assert got["reason"].startswith("no_pending_candidates"), got["reason"]
    assert "槽位=0" in got["reason"], got["reason"]


# ====================================================================== d 反真空


def test_d_putting_the_empty_reason_back_turns_the_criterion_red(
        reg, store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    """d（反真空）：把理由产出点打桩回改前的空串 ⇒ 判据必须报"空结果没有理由"。

    打的是 `litstage.empty_batch_reason`（`lit.admit` 空结果唯一取理由的地方）——
    这正是改前那一档：`admitted: []` 与 `reason: ""` 同时成立。
    """
    slots = _stage(reg, [_entry("A paper without relevance", "10.90/d", relevance=None)])
    _audited(store, reg, slots)
    monkeypatch.setattr(L, "empty_batch_reason", lambda **kw: "")
    got = _admit(reg, slots)
    assert got["admitted"] == [], got
    assert got["reason"] == "", got["reason"]
    assert _problem(got), ("把理由摘掉之后判据仍然全绿（夹具没有分辨力）："
                           + str(got.get("reason")))


# ====================================================================== e 正控


def test_e_a_successful_admit_carries_no_noise(reg, store: Store) -> None:
    """e（正控）：`admitted` 非空时 `reason` 仍是空串 —— 理由只在没判收时才写。"""
    slots = _stage(reg, [
        _entry("Paper one", "10.90/e1", relevance="与本次检索相关"),
        _entry("Paper two", "10.90/e2", relevance="与本次检索相关"),
    ])
    _audited(store, reg, slots)
    got = _admit(reg, slots)
    assert len(got["admitted"]) == 2, got
    assert got["reason"] == "", got["reason"]
