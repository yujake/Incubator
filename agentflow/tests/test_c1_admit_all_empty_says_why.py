# -*- coding: utf-8 -*-
"""判据 ①：`lit.admit_all` 的空结果必须自带理由 + 计数（C1FIX-TOOLS，2026-11-23）。

## 现场（真机 C-1，`projects/sylow-1`，sid `2026-11-22e`，A 的 t-000003）

`runs/A-20261123-133809-001.json` 里那 5 次 `lit.admit_all` 的 `data` 逐字是：

    {"ok": true, "admitted": [], "refused": [], "submitted": ["000000", …15 槽],
     "registered": 0, "reason": "", "pending_total": 0, …}

13:37:24 / 26 / 27 / 29 / 31 连调 5 次（r-000001 / r-000002 / r-000003 / r-000005 /
r-000006），每次都是「全部判拒、报告与归档已落、行已清表、注册 0 条」——
一次成功的空提交，读起来与"这一笔没成立"一模一样。模型手上的动作面只有一个
"再提交一次"，于是同一个动作又来一遍（场记就是那 5 次）。

## 改法（一处产出点）

`admit_all` 的 `admitted == []` 那一支不再写空串：`litstage.empty_batch_reason(...)`
按盘上的事实分四档（`EMPTY_REASONS`：`no_pending_candidates` / `already_cleared` /
`all_rejected` / `nothing_admitted`），并把计数写进同一句
（`槽位 / 判拒 / 已入库 / 此前已清 / 本次清表 / 入闸拒 / 本次注册 / 全表待裁`）。
理由写在 `reason` 这一格（已在工具 `returns` 声明里）而不是新开键：`returns` 是冻结面
（p325），新增顶层键要重冻。

## 三格 + 反真空

| 格 | 用例 | 它要证明的事 |
|---|---|---|
| a | `test_a_a_fully_rejected_batch_says_all_rejected` | 15 槽全判拒之后提交 ⇒ `reason` 以 `all_rejected` 开头、带计数 |
| b | `test_b_resubmitting_a_cleared_batch_says_already_cleared` | 同一批再交一次 ⇒ `already_cleared`（幂等，不是新活） |
| c | `test_c_a_batch_that_fails_the_entry_gate_says_nothing_admitted` | 都过了提交闸但一条都过不了入库闸 ⇒ `nothing_admitted` |
| d | `test_d_putting_the_empty_reason_back_turns_the_criterion_red` | 反真空：把产出点打桩回 `""` ⇒ 判据必须报"空提交没有理由" |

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
    """这一份空提交回执读得懂吗？返回问题串（空串 = 通过）。

    三问，一条都不能少：
    1. `reason` 非空（空串 = 模型只能读成"没成、再试一次"）；
    2. `reason` 以 `EMPTY_REASONS` 里的某一档开头（受控前缀，机器可复算）；
    3. `reason` 里带计数（`槽位=` / `判拒=`）—— 只给一句"没有可收的"，读者仍然要
       自己猜"是没有候选、还是全被拒了"。
    """
    if got.get("ok") is not True:
        return f"这一笔不是成功回执（kind={got.get('kind')!r}）⇒ 不在本判据的作用域里"
    if got.get("admitted"):
        return "admitted 非空 ⇒ 这一笔不是空提交（本判据只管空结果）"
    reason = str(got.get("reason") or "")
    if not reason.strip():
        return "空提交的 reason 是空串 ⇒ 模型只能读成『没成，再试一次』"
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


def _stage(reg, n: int) -> list[str]:
    entries = [{"title": f"Empty-batch paper {i:02d}", "doi": f"10.78/{i}",
                "provider": "stub", "year": 2020 + i, "type_code": "J",
                "relevance": f"与本次检索相关（第 {i} 条）"} for i in range(n)]
    res = reg.call("lit.stage_add", request_id=RID, entries=entries)
    assert res.ok, res.error
    return [str(x["slot"]) for x in res.unwrap()["staged"]]


def _reject_all(reg, slots: list[str]) -> None:
    res = reg.call("lit.stage_reject", slots=list(slots),
                   reason_code="rejected_off_topic", note="夹具：与本次检索无关")
    assert res.ok, res.error


def _judge_qualified(reg, store: Store, slots: list[str]) -> None:
    """判收（`qualified`，不发号）：三张前置证据补齐（与 `test_lit_submit_is_per_batch` 同形）。"""
    from conftest import lit_availability

    assert reg.call("lit.stage_list", request_id=RID).ok
    lit_availability(store, RID, slots)
    res = reg.call("lit.admit", request_id=RID, items=[
        {"slot": s, "availability": AV.READABLE} for s in slots])
    assert res.ok, res.error


def _submit(reg, **kw) -> dict:
    res = reg.call("lit.admit_all", request_id=RID, **kw)
    assert res.ok, res.error
    return dict(res.unwrap())


# ====================================================================== a 全判拒


def test_a_a_fully_rejected_batch_says_all_rejected(reg) -> None:
    """a：全过程判拒之后再提交 ⇒ `all_rejected` + 计数（现场那 5 次就是这个形状）。"""
    slots = _stage(reg, 3)
    _reject_all(reg, slots)
    got = _submit(reg)
    assert _problem(got) == "", _problem(got)
    assert got["reason"].startswith("all_rejected"), got["reason"]
    assert "槽位=3" in got["reason"] and "判拒=3" in got["reason"], got["reason"]
    assert got["admitted"] == [] and got["registered"] == 0, got
    # 理由必须把"别再调一次"说出来（现场那 5 次就是缺了这一句）
    assert "别再对同一批调一次" in got["reason"], got["reason"]


# ====================================================================== b 已清表


def test_b_resubmitting_a_cleared_batch_says_already_cleared(reg, store: Store) -> None:
    """b：同一批提交两次 ⇒ 第二次是 `already_cleared`（幂等），不是"没成"。"""
    slots = _stage(reg, 6)
    first_batch, rest = slots[:5], slots[5:]
    _judge_qualified(reg, store, first_batch)
    first = _submit(reg, slots=first_batch)
    assert first["registered"] == 5, first
    second = _submit(reg, slots=first_batch)
    assert _problem(second) == "", _problem(second)
    assert second["reason"].startswith("already_cleared"), second["reason"]
    assert "此前已清=5" in second["reason"], second["reason"]
    # 剩下的那 1 槽仍是待裁（这一笔没有顺手替它做决定）
    left = {str(r.get("slot")) for r in store.rows("lit_candidates")
            if str(r.get("request_id")) == RID and not str(r.get("cleared_at") or "").strip()}
    assert left == set(rest), (left, rest)


# ====================================================================== c 入库闸全拒


def test_c_a_batch_that_fails_the_entry_gate_says_nothing_admitted(
        reg, store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    """c：过了提交闸、但一条都没进库（登记路径全失败）⇒ `nothing_admitted`。

    这一档在工具面上的来路是 `_register` 的 `failures`（登记路径抛错 / 没给 `lit_id`），
    而"登记路径崩了"不是这一条要测的东西 —— 所以用打桩让登记路径对每一条都失败，
    夹具不伪造一次真的文献库事故。
    """
    from agentflow.tools import search_tools as ST

    def _boom(row):
        raise RuntimeError("夹具：登记路径对每一条都失败")

    monkeypatch.setattr(ST, "_registrar_from_candidate", _boom)
    slots = _stage(reg, 2)
    _judge_qualified(reg, store, slots)
    got = _submit(reg, slots=slots)
    assert _problem(got) == "", _problem(got)
    assert got["reason"].startswith("nothing_admitted"), got["reason"]
    assert "入闸拒=2" in got["reason"], got["reason"]


# ====================================================================== d 反真空


def test_d_putting_the_empty_reason_back_turns_the_criterion_red(
        reg, monkeypatch: pytest.MonkeyPatch) -> None:
    """d（反真空）：把理由产出点打桩回改前的空串 ⇒ 判据必须报"空提交没有理由"。

    打的是 `litstage.empty_batch_reason`（`admit_all` 唯一取理由的地方）—— 这正是
    改前那一档：`admitted: []` 与 `reason: ""` 同时成立。
    """
    slots = _stage(reg, 3)
    _reject_all(reg, slots)
    monkeypatch.setattr(L, "empty_batch_reason", lambda **kw: "")
    got = _submit(reg)
    assert got["admitted"] == [], got            # 仍是空提交
    assert got["reason"] == "", got["reason"]    # 空串回来了（改前形状）
    problem = _problem(got)
    assert problem, ("把理由摘掉之后判据仍然全绿（夹具没有分辨力）："
                     + str(got.get("reason")))


# ====================================================================== 声明那一半


def test_e_every_empty_reason_code_is_reachable_or_registered() -> None:
    """e：`EMPTY_REASONS` 是一个闭集，且每一档都能说清"由谁产出"。

    a/b/c 三格各产出一档（`all_rejected` / `already_cleared` / `nothing_admitted`）；
    `no_pending_candidates` 是"这一次委托一行候选都没有"那一档 —— 它今天只在
    `admit_all` 的 `n == 0` 防御支上可达（真正的"没有可提交的"由失败面的
    `nothing_to_submit` 回答）。这一格把"四档都在词表里、且没有第五档"钉住：
    加一档而不登记 ⇒ 这里红。
    """
    assert L.EMPTY_REASONS == ("no_pending_candidates", "already_cleared",
                              "all_rejected", "nothing_admitted"), L.EMPTY_REASONS
    produced = {"all_rejected", "already_cleared", "nothing_admitted"}
    assert produced <= set(L.EMPTY_REASONS), (produced, L.EMPTY_REASONS)
    assert "no_pending_candidates" in L.EMPTY_REASONS
