# -*- coding: utf-8 -*-
"""判据：闸拒不出实例 ⇒ 不建 `tasks` 行、不占号；合法派活仍照常落行。

## 业主 2026-12-10 的裁定

> 「闸拒就应该不会出实例，不会出实例就不会进台账」

现场（`temp/two-m-unrostered/REPORT.md` §2）：B 的 `t-000055` 在监控回合里派 B
（`want_name="B-fix-073"`），边闸判 `forbidden_edge` —— 拒信写得对，但台账里仍留下
一行 `t-000071`（角色 B、父 `t-000055`、`status=done`、`outcome=refused`）。
名册读侧按 `parent_task_id` 把它读成"未落名册的子"，页面于是报"子 4（其中 1 个未落名册）"。
那条行本不该存在：闸拒发生在取号之前，没有实例就没有号。

## 这一组守什么（成对）

1. 正控（要修的那一格）：闸拒 ⇒ `tasks` 行数不变、没有新号；留痕只落
   `out/roster/refusals/dispatch/<父>.jsonl`（记录里没有 `task_id` 键）；
2. 正控（不许顺手改坏）：合法派活 ⇒ 仍照常落行（有号、有 `running` 行）；
3. 反真空：把"先过闸后建行"摘掉（把 `_refuse` 打桩成改前的实现：先建行、再返回拒绝）
   ⇒ 第 1 条当场红。

## 为什么 1 的量法是"行数不变 + 号不变"而不是"没有 refused 行"

只断言"没有 `outcome=refused` 的行"会被另一种坏实现骗过去：先取号、再把行删掉
（号已经被占了）。所以这里同时量集合：`tasks` 的号集合前后必须逐字相同。
"""

from __future__ import annotations

import pathlib

import pytest

from agentflow import conductor as CO
from agentflow import dispatchrefusals as DR
from agentflow import policy as P
from agentflow import schema as S
from agentflow.store import Store

#: 合法的那个目标：M → B 在 `ALLOWED_EDGES` 里。
LEGAL = ("M", "B", "run_once", {})

#: 三个闸拒（各来自 `_summon_preflight` 的不同一格）。
#: 第三格（`invalid_params`）刻意用 E：`run_experiment` 认的必填格是 claim_key / script_path。
REFUSALS = [
    ("forbidden_edge", "B", "B", "run_once", {}, "边闸：B 的出边里没有 B"),
    ("unknown_action", "M", "B", "no_such_action", {}, "动作闸：B 没有这个动作"),
    ("invalid_params", "M", "E", "run_experiment", {"claim": "a"},
     "参数闸：缺 claim_key / script_path"),
]


def _env(tmp_path: pathlib.Path) -> tuple[CO.Conductor, Store, str]:
    """一个装好的主控 + 一条顶趟行（父）。"""
    st = Store(tmp_path / "ws")
    st.init()
    c = CO.Conductor(
        st, policy=P.Policy(max_concurrency=4, max_direct_children=5,
                            max_tasks_per_run=100, wall_clock_sec=60),
        registry={"B": ("object", _FakeB())}, backend="local")
    parent = str(c.open_top_level_run("M", "夹具：闸拒不出实例"))
    return c, st, parent


class _FakeB:
    """B 的替身：`run_once` 交一份 ok（合法派活的正控要它真的跑完）。"""

    def run_once(self) -> dict:
        return {"outcome": "ok", "detail": "夹具：B 跑完了"}


def _ids(st: Store) -> list[str]:
    return sorted(str(r.get("task_id")) for r in st.rows("tasks"))


def _gate_refused_leaves_no_row(c: CO.Conductor, st: Store, parent: str, *,
                                reason: str, by: str, to: str, action: str,
                                params: dict) -> None:
    """判据 1 的全部断言（正控与反真空共用这一份）。"""
    before = _ids(st)
    res = c.summon(to, action, dict(params), by=by, parent_task_id=parent,
                   input_key=f"gate:{reason}")
    # 拒信本身不变：受控理由 + 人话都在（拒绝是一次成功的执行 —— 只是没有实例）。
    assert res.status == "done" and res.outcome == "refused", res
    assert str(res.refusal_reason) == reason, res
    assert str(res.detail or "").strip(), res
    # ① 没有号、没有行 —— 行集合与号集合都逐字不变。
    assert res.task_id is None, ("闸拒不许占号", res)
    assert _ids(st) == before, ("闸拒不许进台账", before, _ids(st))
    assert not [r for r in st.rows("tasks") if str(r.get("role")) == str(to)
                and str(r.get("refusal_reason") or "") == reason], st.rows("tasks")
    # 留痕：拒绝流水里恰好这一条，且它没有 task_id 键（"没有号可写"是构造性的）。
    got = DR.readings(st.root, owner=parent)
    assert got["checked"] is True and got["bad"] == [], got
    assert got["count"] == 1, got
    rec = got["items"][0]
    assert str(rec.get("kind")) == "dispatch_refused", rec
    assert str(rec.get("reason")) == reason and str(rec.get("by")) == by, rec
    assert str(rec.get("role")) == to and str(rec.get("action")) == action, rec
    assert "task_id" not in rec, ("拒绝流水不许写号", rec)
    # 台账里也没有半行：每一行都有自己的号，且没有一行是"拒绝"。
    for row in st.rows("tasks"):
        assert str(row.get("task_id") or ""), row
        assert str(row.get("outcome") or "") != "refused", row


@pytest.mark.parametrize("reason,by,to,action,params,why", REFUSALS)
def test_a_gate_refusal_leaves_no_task_row_and_takes_no_number(
        tmp_path: pathlib.Path, reason: str, by: str, to: str, action: str,
        params: dict, why: str) -> None:
    """判据 1：三个闸拒 ⇒ 行数不变、无新号，只落一条拒绝流水。"""
    c, st, parent = _env(tmp_path)
    _gate_refused_leaves_no_row(c, st, parent, reason=reason, by=by, to=to,
                                action=action, params=params)


def test_a_legal_dispatch_still_writes_its_running_row(tmp_path: pathlib.Path) -> None:
    """判据 2（正控）：合法派活仍照常落行 —— 有号、有行、行就是这一趟。"""
    c, st, parent = _env(tmp_path)
    before = _ids(st)
    _role, to, action, params = LEGAL
    res = c.summon(to, action, dict(params), by="M", parent_task_id=parent,
                   input_key="ok:legal")
    assert res.ok is True and res.outcome == "ok", res
    assert str(res.task_id or ""), ("合法派活必须有号", res)
    after = _ids(st)
    assert len(after) == len(before) + 1, (before, after)
    row = next(r for r in st.rows("tasks") if str(r.get("task_id")) == str(res.task_id))
    assert str(row.get("status")) == "done" and str(row.get("outcome")) == "ok", row
    assert str(row.get("called_by")) == "M" and str(row.get("parent_task_id")) == parent, row
    # 合法派活不进拒绝流水。
    assert DR.readings(st.root, owner=parent)["count"] == 0


def test_a_refusal_stream_record_is_not_a_registration_refusal(
        tmp_path: pathlib.Path) -> None:
    """判据 1 的旁证：派活闸拒的流水不混进"名册写口拒过的号"那一份读数面。

    两份流水按同一份 `<父>.jsonl` 命名，但派活闸拒的那一条没有号 —— 它落子目录
    `refusals/dispatch/`。混进顶层会让 `registration_refusals` 按号对账时读到
    一条没有号的记录（那正是"两个拒绝通道不是同一件事"的形态）。
    """
    from agentflow.secretary import registration_refusals

    c, st, parent = _env(tmp_path)
    c.summon("B", "run_once", {}, by="B", parent_task_id=parent, input_key="gate:edge")
    reg = registration_refusals(st.root, owner=parent)
    assert reg["count"] == 0 and reg["bad"] == [], reg
    assert DR.readings(st.root, owner=parent)["count"] == 1


# ---------------------------------------------------------------- 反真空

def _old_refuse_writes_a_row(self, role: str, action: str, *, reason: str, detail: str,
                             by: str, parent_task_id: str | None, input_key: str,
                             params: dict, depth: int, instance: str = "") -> CO.SummonResult:
    """改前的实现（只保留"先建行"这一半）：反真空用的坏实现。

    它逐字模拟 `_refuse` 在 2026-12-10 之前的形态：取号、落一条 `outcome="refused"`
    的台账行、再返回带号的结果。判据 1 必须在它上面红 —— 否则"闸拒不出实例"
    只是被一句话声称过，没有被量过。
    """
    started = S.now_iso()
    tid = self._write_new_row({
        "task_id": "",
        "role": role if role in (*S.ROLES, S.CONDUCTOR_ROLE) else S.CONDUCTOR_ROLE,
        "action": action or "unknown",
        "called_by": by,
        "parent_task_id": parent_task_id,
        "depth": max(1, depth),
        "input_key": input_key,
        "status": "done", "outcome": "refused", "refusal_reason": reason,
        "instance": instance, "detail": detail, "error": None,
        "started_at": started, "ended_at": started,
        "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
    }, note=f"refused:{reason}")
    return CO.SummonResult(
        task_id=tid, role=role, action=action, status="done", outcome="refused",
        refusal_reason=reason, detail=detail, depth=max(1, depth), roster_considered=True)


def test_negative_control_the_old_refuse_order_turns_criterion_one_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """判据 3（反真空）：把"先过闸后建行"摘掉 ⇒ 判据 1 必红。

    打桩点取 `Conductor._refuse`（闸拒那一条路的唯一落点），换成改前的"先建行"实现；
    不打桩判据、不改断言。桩生效时判据 1 的"行集合不变"与"没有号"两条同时不成立。
    """
    monkeypatch.setattr(CO.Conductor, "_refuse", _old_refuse_writes_a_row)
    c, st, parent = _env(tmp_path / "old")
    with pytest.raises(AssertionError):
        _gate_refused_leaves_no_row(c, st, parent, reason="forbidden_edge",
                                    by="B", to="B", action="run_once", params={})


def test_negative_control_the_stream_is_what_names_the_refusal(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """判据 3 的第二半：把拒绝流水打桩成写不进去 ⇒ 留痕那一段必红。

    没有这一条，"留了一条流水"的绿可能来自别处顺手写的文件；打桩之后判据 1
    的 `count == 1` 必须不成立（而"没有行/没有号"那两条仍然成立 —— 它们是两件事）。
    """
    def _write_nothing(*_a, **_k):
        return False, "夹具：流水写不进去"

    monkeypatch.setattr(DR, "record", _write_nothing)
    c, st, parent = _env(tmp_path / "nostream")
    with pytest.raises(AssertionError):
        _gate_refused_leaves_no_row(c, st, parent, reason="forbidden_edge",
                                    by="B", to="B", action="run_once", params={})
