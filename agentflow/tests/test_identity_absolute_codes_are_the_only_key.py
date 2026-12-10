# -*- coding: utf-8 -*-
"""判据：各角色识别身份只认绝对编码，名册名只作展示（2026-12-09 业主口径）。

业主口径（逐字）：「说了不要拿名册名，要拿绝对编码」＋「凡是要识别产物归属哪个实例的
地方都要用绝对编码」。

## 现场（`temp/probe-duplicate-reviewer/REPORT.md` §2.3.1）

两个父各自名下的第二个 F 都叫 `F2`。`identity.resolve_identity` 按名册名优先定标签
（那是名册机制，是设计），于是两条 task 的 actor 都是 `agent-F-F2`；改前的写者互斥、
计划归属、送审归属都拿这个字符串当键 ⇒ 两条 task 互认成"我"。

## 这一组守什么

| # | 造什么 | 期望 |
|---|---|---|
| a | 同一现场下 11 个角色各问一次"我是谁" | `absolute_identity` 给出的绝对编码（task_id）逐角色一致；名册名只在 `display` 里 |
| b | 同一现场下四个入口（身份 / 写者互斥 / 送审闸 / 收工提交）各取一次号 | 四个 `task_id` 同值（同源），且都来自 `identity` 这一处 |
| c | 两个父下各一个 `F2` ⇒ 名册名相同、task 号不同 | `same_task` = `foreign`；写者互斥拒第二条；送审闸拒非写者（正控） |
| d | 反真空：把同一条判据换回"比名册名 / actor" | c 的正控必红（两条 task 又互认） |
| e | 没有台账号（直调 / 脚本） | `absolute_identity.code=""`、`checked=False`：名字不顶上；反真空：拿展示名当编码 ⇒ 同一现场读成 `same` |
| f | 反真空（统一入口）：把 `absolute_identity` 打桩成不回号 | 收工提交拿不到 task 号 ⇒ 一份都提交不了（b 的闸是这一格承重的） |
| g | 同一个名册项被重新 bind（地址变了） | 归属身份（出生号）不变；反真空：拿"当前 bind"当身份 ⇒ 两趟码不同、正控变红 |
"""
from __future__ import annotations

import pathlib
from typing import Any

import pytest

from agentflow import conductor as CND
from agentflow import identity as ID
from agentflow import manuscriptids as MID
from agentflow import manuscriptown as MO
from agentflow import schema as S
from agentflow import secretary as SEC
from agentflow.agent_f import autosubmit as AS
from agentflow.conductor import Conductor, LocalBackend
from agentflow.store import Store

ROLES = ("M", "A", "B", "C", "D", "E", "F", "G", "H", "V", "L")
REL = "manuscripts/F/f-proof-000004.md"


def _row(cond: Conductor, parent: str, role: str, *, key: str) -> str:
    return str(cond._write_new_row({
        "task_id": "", "role": role, "action": "", "called_by": "M",
        "parent_task_id": parent, "depth": 2, "input_key": key,
        "status": "running", "outcome": None, "refusal_reason": None,
        "instance": "", "detail": "判据夹具：一条 task", "error": None,
        "started_at": "2026-12-08T21:00:00+08:00", "ended_at": None,
        "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
    }, note=f"judge:identity:{key}"))


def _chain(tmp_path: pathlib.Path) -> dict[str, Any]:
    """两个父、各两个 F（每个父名下的第二个 F 都叫 F2）。"""
    ws = tmp_path / "ws"
    st = Store(ws)
    st.init()
    cond = Conductor(st, policy=None, backend=LocalBackend({}))
    top = str(cond.open_top_level_run("M", "顶趟"))
    p1 = _row(cond, top, "D", key="d1")
    p2 = _row(cond, top, "D", key="d2")
    t1 = _row(cond, p1, "F", key="f1")
    t2 = _row(cond, p1, "F", key="f2")
    t3 = _row(cond, p2, "F", key="f3")
    t4 = _row(cond, p2, "F", key="f4")
    sec = SEC.Secretary("F", root=str(ws))
    names: dict[str, str] = {}
    for owner, tid, brief in ((p1, t1, "甲"), (p1, t2, "乙"), (p2, t3, "丙"), (p2, t4, "丁")):
        got = sec.roster_add(owner=owner, role="F", task_id=tid, brief=brief)
        names[tid] = str(got.get("name") or "")
    return {"ws": ws, "st": st, "cond": cond, "top": top, "p1": p1, "p2": p2,
            "t1": t1, "t2": t2, "t3": t3, "t4": t4, "names": names, "sec": sec}


# ============================================================ a：11 个角色同一个入口
def test_a_every_role_reads_the_same_absolute_code(tmp_path: pathlib.Path) -> None:
    """同一现场、同一号：11 个角色各问一次"我是谁"，绝对编码逐角色一致。"""
    env = _chain(tmp_path)
    code = env["t2"]
    with CND.calling_as(code, "F", instance="F2"):
        readings = {role: ID.absolute_identity(env["st"], role) for role in ROLES}

    codes = {role: str(got.get("code") or "") for role, got in readings.items()}
    assert set(codes.values()) == {code}, codes
    for role, got in readings.items():
        assert got["checked"] is True, (role, got)
        # 实例级绝对编码 = 名册项自己的号（这里每个实例只被 summon 过一次，出生号 = t2）。
        assert got["code_kind"] == "roster_item", (role, got)
        assert "first_task_id" in got["code_source"], (role, got)
        # 名册名只在 display 里，绝不进 code。
        assert got["code"] != got["display"]["roster_name"], (role, got)
        # 动作级台账号是记录格，不是判据键；两者在这里恰好同值（首次 summon）。
        assert got["task_code"] == code, (role, got)
    # 名册名确实是展示值（两条 F2 都叫 F2），但它不参与 code。
    assert readings["F"]["display"]["roster_name"] in ("", "F2"), readings["F"]


# ============================================================ b：四个入口同源
def test_b_the_four_judgement_points_take_the_same_code(tmp_path: pathlib.Path) -> None:
    """身份 / 写者互斥 / 送审闸 / 收工提交：同一现场取到的 task_id 必须同值。"""
    env = _chain(tmp_path)
    st, ws, code = env["st"], env["ws"], env["t2"]
    path = ws / REL
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("# 判据夹具：这一份稿\n")

    with CND.calling_as(code, "F", instance="F2"):
        who = ID.absolute_identity(st, "F")["code"]
        claim = MID.claim_for_write(st.root, REL, owner="agent-F-F2", task_id=who,
                                    instance_code=who)
        review = MO.review_dispatch_reading(st.root, caller="F",
                                            params={"proof_manuscript": REL},
                                            task=f"审 {REL}", task_id=who)
        closing = AS.auto_submit_signed(store=st, root=st.root, plan_id="0000",
                                        stamp=S.now_iso())

    assert who == code, (who, code)
    assert claim["holder"]["task_id"] == code, claim
    assert review["writer_instance_code"] == code, review
    assert review["writer_task_id"] == code, review
    assert review["same_task"] is True, review
    assert closing["task_id"] == code, closing


# ============================================================ c：两个 F2（正控）
def test_c_two_fs_with_the_same_roster_name_are_two_tasks(tmp_path: pathlib.Path) -> None:
    """两个父下各一个 `F2`：名册名相同、actor 相同，task 号不同 ⇒ 互不认。"""
    env = _chain(tmp_path)
    st = env["st"]
    assert env["names"][env["t2"]] == "F2", env["names"]
    assert env["names"][env["t4"]] == "F2", env["names"]

    one = ID.resolve_identity(st, "F", task_id=env["t2"])
    two = ID.resolve_identity(st, "F", task_id=env["t4"])
    assert one["instance"] == two["instance"] == "F2", (one, two)
    assert one["actor"] == two["actor"] == "agent-F-F2", (one, two)
    assert one["task_id"] != two["task_id"], (one, two)

    assert ID.same_task(one["task_id"], two["task_id"]) == "foreign"

    first = MID.claim_for_write(st.root, REL, owner=one["actor"],
                                task_id=one["task_id"],
                                instance_code=one["task_id"])
    assert first["state"] == "free", first
    second = MID.claim_for_write(st.root, REL, owner=two["actor"],
                                 task_id=two["task_id"],
                                 instance_code=two["task_id"])
    assert second["state"] == "other", second
    assert one["task_id"] in second["why"], second["why"]

    # 送审闸：另一条 F2 去送这一份稿 ⇒ 拒（正控）。
    review = MO.review_dispatch_reading(st.root, caller="F",
                                        params={"proof_manuscript": REL},
                                        task=f"审 {REL}", task_id=two["task_id"])
    assert review["applies"] is True and review["allowed"] is False, review
    assert review["writer_instance_code"] == one["task_id"], review
    assert review["writer_task_id"] == one["task_id"], review


# ============================================================ d：反真空（名册名当键）
def test_d_anti_vacuum_name_as_key_recognises_the_two_fs(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """反真空：把判据换回"比名册名"⇒ c 的正控必红（两条 F2 互认）。"""
    env = _chain(tmp_path)
    st = env["st"]
    names = dict(env["names"])

    def _by_name(holder, *, owner, task_id, instance_code="", store=None, role=""):
        held_name = names.get(str((holder or {}).get("task_id") or ""), "")
        mine_name = names.get(str(task_id or ""), "")
        if not str((holder or {}).get("owner") or ""):
            return "same"
        return "same" if held_name and held_name == mine_name else "foreign"

    monkeypatch.setattr(MID, "_claim_relation", _by_name)
    one = MID.claim_for_write(st.root, REL, owner="agent-F-F2", task_id=env["t2"],
                              instance_code=env["t2"])
    two = MID.claim_for_write(st.root, REL, owner="agent-F-F2", task_id=env["t4"],
                              instance_code=env["t4"])
    assert one["state"] == "free", one
    # 名册名当键 ⇒ 两条 F2 互认（正控在这里会红：state 不是 other）。
    assert two["state"] == "mine", two


# ============================================================ e：绝对编码缺失
def test_e_without_a_task_id_the_name_is_not_promoted_to_code(
        tmp_path: pathlib.Path) -> None:
    """没有台账号 ⇒ `code=""`、`checked=False`（名字只留在 display 里）。"""
    env = _chain(tmp_path)
    got = ID.absolute_identity(env["st"], "F", actor="agent-F-F2")
    assert got["checked"] is False, got
    assert got["code"] == "", got
    assert got["display"]["instance"] == "F2", got
    assert "绝对编码" in got["why"], got["why"]
    # 反真空：拿展示名当编码 ⇒ 同一现场读成 same（正是要挡的那种兜底）。
    assert ID.same_task(got["display"]["instance"], "F2") == "same"


# ============================================================ g：地址变、身份不变
def test_g_rebinding_the_address_does_not_move_the_ownership_identity(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """正控：同一个名册项被重新 bind（地址变了）⇒ 归属身份仍是出生号。

    通信层与名册层不是同一个值（2026-12-10 业主核定）：归属身份用名册项的出生号
    `first_task_id`（跨 summon / 唤醒不变）；通信寻址用当前 bind 的 `task_id`
    （它是地址，不是身份）。这条把两层同时钉住：

    - 地址：`resolve_down(owner, name)` 在重新 bind 前后给出不同的号；
    - 身份：`absolute_identity(...).code` 两趟是同一个号。

    反真空：把身份换成"当前 bind" ⇒ 两个 task 的码不同 ⇒ 这条正控当场变红。
    """
    env = _chain(tmp_path)
    sec, st, owner = env["sec"], env["st"], env["p1"]
    first = env["t2"]
    name = env["names"][first]
    address_before, why = sec.resolve_down(owner=owner, name=name)
    assert address_before == first, (address_before, why)

    # 同一个名册项再接一件活（reuse = 同一个实例）：地址换到新号。
    later = _row(env["cond"], owner, "F", key="f-later")
    got = sec.roster_add(owner=owner, role="F", task_id=later, brief="再接一件",
                         reuse=name)
    assert str(got.get("name") or "") == name, got
    address_after, why2 = sec.resolve_down(owner=owner, name=name)
    assert address_after == later and address_after != address_before, (address_after, why2)

    code_before = str(ID.absolute_identity(st, "F", task_id=first).get("code") or "")
    code_after = str(ID.absolute_identity(st, "F", task_id=later).get("code") or "")
    assert code_before == code_after == first, (code_before, code_after)

    # 反真空：把归属身份换成"当前 bind"（地址）⇒ 同一个实例的两趟码不再相等。
    def _by_address(store, role, *, row, tasks_ok, tasks_why, tid, roster, chosen,
                    read_roster):  # noqa: ANN001, ARG001
        return {"instance_checked": True, "instance_code": str(tid),
                "instance_source": "anti-vacuum:current-bind",
                "instance_name": str(chosen), "instance_why": ""}

    monkeypatch.setattr(ID, "_instance_code_fields", _by_address)
    red_before = str(ID.absolute_identity(st, "F", task_id=first).get("code") or "")
    red_after = str(ID.absolute_identity(st, "F", task_id=later).get("code") or "")
    assert red_before != red_after, (
        "把身份换回当前 bind 之后两趟仍相等 ⇒ 这条正控没有钉住「地址不是身份」")


# ============================================================ f：反真空（统一入口）
def test_f_anti_vacuum_stubbing_the_identity_entry_blocks_submission(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """反真空：统一入口不回号 ⇒ 收工提交拿不到 task 号，一份都提交不了。"""
    env = _chain(tmp_path)
    st = env["st"]

    monkeypatch.setattr(ID, "absolute_identity",
                        lambda *a, **kw: {"checked": False, "code": "", "code_kind": "task_id",
                                          "code_source": "tasks", "role": "F", "task_id": "",
                                          "display": {}, "why": "打桩：不回号"})
    with CND.calling_as(env["t2"], "F", instance="F2"):
        out = AS.auto_submit_signed(store=st, root=st.root, plan_id="0000",
                                    stamp=S.now_iso())
    assert out["task_id"] == "", out
    assert out["auto_submitted"] == [], out
    assert "no_task_row" in {str(x.get("state")) for x in out["still_unsubmitted"]} or (
        out["still_unsubmitted"] == []), out
