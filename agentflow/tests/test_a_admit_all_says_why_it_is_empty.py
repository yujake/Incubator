# -*- coding: utf-8 -*-
"""`lit.admit_all` 一条都没入库时，回执必须说清「为什么」与「几条」（C-1 缺陷 ①）。

## 现场（真机 `projects/sylow-1` / sid `2026-11-22e` / `t-000003`）

A 在 `13:37:24 / 26 / 27 / 29 / 31` 对 5 个委托各调一次 `lit.admit_all`。每一次都真的
做完了该做的事：报告与归档落盘、这一批的行打上 `cleared_at`、注册 0 条（15 / 4 / 7 /
10 / 2 个槽全是判拒的）。回执却是：

    {"admitted": [], "reason": ""}          ← ok=True，既没做事也没理由

`admitted: []` 只回答"这一批没有入库的"，不回答"为什么没有、还欠不欠动作"。空
`reason` 让模型把一次成功的收口读成一次没成立的调用 —— C-1 的结论就是"空转"。

## 改法（只改回执，不改任何判据、不改草稿面）

`litstage.empty_batch_reason` 按盘上的事实给受控前缀 + 计数：

| 前缀 | 盘上的事实 |
|---|---|
| `no_pending_candidates` | 这一次委托一行候选都没有 |
| `already_cleared` | 点名的槽全都清过表了（幂等：这一批早交过） |
| `all_rejected` | 点名的槽全被判拒（含撤回 / 超配额那一档） |
| `nothing_admitted` | 有判收的槽，但一条都没过入库闸 |

计数恒给（`槽位 / 判拒 / 已入库 / 已清表 / 入闸拒 / 本次注册 / 全表待裁`），并把
"别再对同一批调一次"写在同一句里。顶层键一格没加：`lit.admit_all` 的 `returns` 已冻
（p325），而 `reason` 本来就在声明里。

## 判据

| 格 | 用例 | 它钉的是什么 |
|---|---|---|
| a | `test_a_all_rejected` | 全判拒 ⇒ `reason` 非空、带 prefix + 计数，且逐项与盘上对得上 |
| b | `test_b_already_cleared` | 同一批再交一次（幂等）⇒ 换前缀、说清"早交过" |
| c | `test_c_anti_vacuum_empty_reason` | 反真空：把 helper 打桩成返回空串 ⇒ a 的断言必红 |
"""
from __future__ import annotations

import pathlib

import pytest

from agentflow import litstage as L
from agentflow.store import Store
from agentflow.tools import build_for_role

RID = "r-000001"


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


def _stage_then_reject(reg, n: int) -> list[str]:
    """建 n 个候选再逐条判拒（受控理由码）—— 这是"一条都不入库"的真实来路。"""
    entries = [{"title": f"Off topic paper {i:02d}", "doi": f"10.88/{i}",
                "provider": "stub", "year": 2020 + i, "type_code": "J",
                "relevance": f"与本次检索无关（第 {i} 条）"} for i in range(n)]
    res = reg.call("lit.stage_add", request_id=RID, entries=entries)
    assert res.ok, res.error
    slots = [str(x["slot"]) for x in res.unwrap()["staged"]]
    for slot in slots:
        rej = reg.call("lit.stage_reject", slot=slot,
                       reason_code="rejected_off_topic", note="与本次检索无关")
        assert rej.ok, rej.error
    return slots


def _rows(store: Store) -> dict[str, dict]:
    return {str(r["slot"]): dict(r) for r in store.rows("lit_candidates")
            if str(r.get("request_id")) == RID}


def _assert_says_why(data: dict, *, prefix: str, n_slots: int) -> None:
    """a/b 共用的断言体：「非空理由 + 受控前缀 + 计数」。

    改前（`reason == ""`）它必红 —— 这正是 a 的第一条断言。
    """
    reason = str(data.get("reason") or "")
    assert reason, (
        "一条都没入库，回执却是空 reason ⇒ 模型读到的是『既没做事也没理由』："
        f"{data!r}")
    assert reason.startswith(prefix + "："), (
        f"reason 的前缀不是受控值 {prefix!r}（读到的原话：{reason!r}）")
    for needle in (f"槽位={n_slots}", "判拒=", "本次注册=0", "全表待裁="):
        assert needle in reason, f"reason 里缺计数 {needle!r}：{reason!r}"    # 空结果 + 计数必须同时成立：`admitted` 是空的、`registered` 是 0、`ok` 仍是 True
    # （这是一次成立的调用，不是失败）。
    assert data.get("ok") is True and data.get("admitted") == [], data
    assert data.get("registered") == 0, data


# ====================================================================== a 全判拒


def test_a_all_rejected_says_all_rejected_with_counts(store: Store, reg) -> None:
    """a. 全判拒 ⇒ `all_rejected` + 计数；行真的被清表、报告真的落了。"""
    slots = _stage_then_reject(reg, 3)

    got = reg.call("lit.admit_all", request_id=RID)
    assert got.ok, got.error
    data = got.unwrap()
    _assert_says_why(data, prefix="all_rejected", n_slots=len(slots))

    # 它不是"什么都没做"：这一批的行已清表、报告与归档在盘上。
    rows = _rows(store)
    for slot in slots:
        assert rows[slot]["status"] == "rejected" and rows[slot]["cleared_at"], rows[slot]
    assert data["submitted"] == slots, data["submitted"]
    assert data["report_path"] and pathlib.Path(data["report_path"]).is_file(), data
    assert data["pending_total"] == 0, data
    # 计数与盘上逐项对得上（判拒 3 / 本次清表 3）。
    assert f"判拒={len(slots)}" in data["reason"], data["reason"]
    assert f"本次清表={len(slots)}" in data["reason"], data["reason"]


# ====================================================================== b 幂等：早交过


def test_b_already_cleared_says_it_was_already_cleared(store: Store, reg) -> None:
    """b. 同一批再交一次 ⇒ `already_cleared`（幂等，不是新活，也不是失败）。"""
    slots = _stage_then_reject(reg, 2)
    first = reg.call("lit.admit_all", request_id=RID, slots=[slots[0]])
    assert first.ok, first.error
    assert str(first.unwrap()["reason"]).startswith("all_rejected："), first.unwrap()

    again = reg.call("lit.admit_all", request_id=RID, slots=[slots[0]])
    assert again.ok, again.error
    data = again.unwrap()
    _assert_says_why(data, prefix="already_cleared", n_slots=1)
    assert "早交过" in data["reason"], data["reason"]
    # 另一个槽是判拒（已判过、不是待裁）⇒ 全表待裁 = 0；它没被点名清表。
    assert data["pending_total"] == 0, data
    assert "全表待裁=0" in data["reason"], data["reason"]
    assert _rows(store)[slots[1]]["cleared_at"] in ("", None), _rows(store)[slots[1]]


# ====================================================================== c 反真空


def test_c_anti_vacuum_empty_reason_turns_a_red(
        store: Store, reg, monkeypatch: pytest.MonkeyPatch) -> None:
    """c. 反真空：把 `empty_batch_reason` 打桩成返回空串 ⇒ a 的断言必须红。

    打桩只摘"写理由"这一处，候选行、提交闸、清表、报告全走真路径 —— 于是这一条
    证明的是"a 靠的是那一处判定"，不是"a 靠一个恒真的常量"。
    """
    slots = _stage_then_reject(reg, 2)
    monkeypatch.setattr(L, "empty_batch_reason", lambda **kw: "")

    got = reg.call("lit.admit_all", request_id=RID)
    assert got.ok, got.error
    data = got.unwrap()
    assert data["reason"] == "", "打桩之后 reason 仍非空 ⇒ 打桩没接上"
    with pytest.raises(AssertionError):
        _assert_says_why(data, prefix="all_rejected", n_slots=len(slots))
