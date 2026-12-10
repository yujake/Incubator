# -*- coding: utf-8 -*-
"""判据：写者互斥按（task_id, 稿路径），不按名册名 / actor 字符串（2026-12-09）。

业主口径（逐字）：「说了不要拿名册名，要拿绝对编码」＋「每个产出者只送审自己的稿」。

## 现场（`temp/probe-duplicate-reviewer/REPORT.md` §2.3.1）

两个不同的父各自名下的第二个 F 都叫 `F2`；`identity.resolve_identity` 按名册名优先，
把两条 task 都定成 actor `agent-F-F2`。改前 `claim_for_write` 的互斥判据是
`held != who`（actor 字符串）⇒ 同名 actor 的两条 task 互认成"我" ⇒ 两条 F 任务都能写
同一份稿。`runs/manuscript-claims.json` 里同一个 `owner` 挂着两条不同的 `task_id`
—— 盘上早就有绝对编码，只是判据没用它。

## 这一组守什么

| # | 造什么 | 期望 |
|---|---|---|
| a | 两条 task（actor 同名）争同一份稿 | 第二条 `other`（受控拒），holder 仍是第一条的号 |
| b | 同一 task 重复写同一稿 | `mine`，照常写（不误伤续跑） |
| c | 这一笔没有台账号（只有 owner 名） | `unknown`：绝对编码缺失不许拿名字兜底 |
| d | 反真空：把互斥键退回"只比 owner 字符串" | a 的正控必红（两条 task 又互认） |
| e | 身份冲突读数 | 两份稿的写者登记都留下 `identity_conflict`（同名 actor、不同 task），`write_claim_conflicts` 读得出来；登记坏了 ⇒ `checked=False` |
"""
from __future__ import annotations

import pathlib

import pytest

from agentflow import identity as ID
from agentflow import manuscriptids as MID
from agentflow.store import Store

REL_A = "manuscripts/F/f-proof-000003.md"
REL_B = "manuscripts/F/f-proof-000004.md"
TASK_ONE = "t-000131"
TASK_TWO = "t-000178"
CONFLICT = "召唤标签='f-hstar' 与名册名='F2' 不一致（以名册名为准）"


def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


# ============================================================ a：两条 task 争同一份稿
def test_the_second_task_with_the_same_actor_is_refused(tmp_path: pathlib.Path) -> None:
    """两条 task（actor 逐字相同）争同一份稿 ⇒ 第二条被拒（正控）。"""
    st = _ws(tmp_path)
    first = MID.claim_for_write(st.root, REL_A, owner="agent-F-F2", task_id=TASK_ONE,
                                instance="F2")
    assert first["state"] == "free", first
    assert first["holder"]["task_id"] == TASK_ONE, first

    second = MID.claim_for_write(st.root, REL_A, owner="agent-F-F2", task_id=TASK_TWO,
                                 instance="F2")
    assert second["state"] == "other", second
    assert second["holder"]["task_id"] == TASK_ONE, second
    # 拒信点名的是绝对编码（那条 task 的号），不是名册名 / actor。
    assert TASK_ONE in second["why"], second["why"]

    # 占用登记一个字节没动：这一份仍归第一条 task。
    on_disk = MID.write_claim_reading(st.root, REL_A)
    assert on_disk["holder"]["task_id"] == TASK_ONE, on_disk


# ============================================================ b：同一 task 续写
def test_the_same_task_may_rewrite_its_own_manuscript(tmp_path: pathlib.Path) -> None:
    """同一 task 重复写同一稿 ⇒ `mine`（续跑不被自己上一次的占用挡住）。"""
    st = _ws(tmp_path)
    MID.claim_for_write(st.root, REL_A, owner="agent-F-F2", task_id=TASK_ONE)
    again = MID.claim_for_write(st.root, REL_A, owner="agent-F-F2", task_id=TASK_ONE)
    assert again["state"] == "mine", again


# ============================================================ c：绝对编码缺失
def test_a_missing_task_id_is_unknown_not_a_name_fallback(tmp_path: pathlib.Path) -> None:
    """这一笔没有台账号 ⇒ `unknown`；同一个 owner 字符串不算"我"。"""
    st = _ws(tmp_path)
    MID.claim_for_write(st.root, REL_A, owner="agent-F-F2", task_id=TASK_ONE)
    nameless = MID.claim_for_write(st.root, REL_A, owner="agent-F-F2")
    assert nameless["state"] == "unknown", nameless
    assert "绝对编码" in nameless["why"], nameless["why"]
    # 判据本体也是同一句：空号与有号 ⇒ unknown（不是 same）。
    assert ID.same_task(TASK_ONE, "") == "unknown"
    assert ID.same_task("", "") == "unknown"
    assert ID.same_task(TASK_ONE, TASK_ONE) == "same"
    assert ID.same_task(TASK_ONE, TASK_TWO) == "foreign"


# ============================================================ d：反真空
def test_anti_vacuum_a_name_keyed_relation_recognises_the_other_task(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """反真空：把互斥键退回"只比 owner 字符串" ⇒ a 的正控必红。"""
    st = _ws(tmp_path)
    MID.claim_for_write(st.root, REL_A, owner="agent-F-F2", task_id=TASK_ONE)

    def _by_name(holder, *, owner, task_id, instance_code="", store=None, role=""):
        held = str((holder or {}).get("owner") or "")
        if not held:
            return "same"
        return "same" if held == str(owner or "") else "foreign"

    monkeypatch.setattr(MID, "_claim_relation", _by_name)
    second = MID.claim_for_write(st.root, REL_A, owner="agent-F-F2", task_id=TASK_TWO)
    # 名字当键 ⇒ 两条 task 互认（正控在这里会红：state 不是 other）。
    assert second["state"] == "mine", second


# ============================================================ e：身份冲突读数
def test_identity_conflict_is_a_readable_reading(tmp_path: pathlib.Path) -> None:
    """同名 actor、不同 task 的两份稿：写者登记里各留一条 `identity_conflict`。"""
    st = _ws(tmp_path)
    for rel, tid in ((REL_A, TASK_ONE), (REL_B, TASK_TWO)):
        got = MID.claim_for_write(st.root, rel, owner="agent-F-F2", task_id=tid,
                                  instance_code=tid,
                                  instance="F2",
                                  identity={"instance": "F2", "attributed": True,
                                            "conflict": CONFLICT})
        assert got["state"] == "free", got

    reading = MID.write_claim_conflicts(st.root)
    assert reading["checked"] is True, reading
    assert reading["count"] == 2, reading
    assert {r["task_id"] for r in reading["rows"]} == {TASK_ONE, TASK_TWO}, reading
    assert {r["owner"] for r in reading["rows"]} == {"agent-F-F2"}, reading
    # 2026-12-10（业主「所有说绝对编码的地方都不是任务号，而是实例级绝对编码」）：
    # `instance` / `instance_code` 放实例级编码，名册名在 `roster_name` 展示格。
    assert {r["instance_code"] for r in reading["rows"]} == {TASK_ONE, TASK_TWO}, reading
    assert {r["instance"] for r in reading["rows"]} == {TASK_ONE, TASK_TWO}, reading
    assert {r["roster_name"] for r in reading["rows"]} == {"F2"}, reading
    assert all("名册名" in r["conflict"] for r in reading["rows"]), reading


def test_the_conflict_reading_keeps_the_three_states(tmp_path: pathlib.Path) -> None:
    """没冲突 ≠ 没查成：登记读不出来时 `checked=False`（不折成"没有冲突"）。"""
    st = _ws(tmp_path)
    empty = MID.write_claim_conflicts(st.root)
    assert empty["checked"] is True and empty["count"] == 0, empty

    path = MID.claims_path(st.root)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("{这不是 json")
    bad = MID.write_claim_conflicts(st.root)
    assert bad["checked"] is False, bad
    assert bad["count"] == 0, bad
    assert "没查成" in bad["why"], bad
