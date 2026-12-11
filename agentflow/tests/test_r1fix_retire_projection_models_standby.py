# -*- coding: utf-8 -*-
"""R1（2026-12-01）：收工门与 final 闸必须读同一份「能不能销」的事实。

## 现场（`temp/forensic-pr2/REPORT.md` R1，`projects/paper-rewrite-2`）

```text
06:49:16 sessions:8302  conductor.closing → can_close=true；retire 是只读投影
                        （"会销掉 162 个 ⇒ 销完之后这一支就干净了"），kept=[]
06:51    sessions:8314  final 被拒："还没销号：t-000001 名下整棵树还有 8/163 个代理在册"
06:58    sessions:8346  第三次被拒；auto_retire.kept 点名 6 个「待机 + timer」节点
06:59    sessions:8358  stop_reason=final_refused；8359 outcome=no_result
⇒ 论文与台账都在，交付物为零。
```

## 根因（两处口径）

- `closing.py:12631` 的 retire 走 `autoretire.project_retire`，而 `autoretire.ready_now`
  只读 `retire_ready`（看台账 `status`，不读时钟）⇒ 已落终态、但时钟上还挂着
  timer 的节点被投影成"会销掉"；
- `Secretary.retire` 的静默闸读 `conductor.retire_state_of`（`agent_state`，时钟感知）
  ⇒ 对同一批节点受控拒绝（`target_not_silent`，"它还会醒过来"）。

## 改后的口径（一条，不是两条）

`autoretire.ready_now` 多读一格 `retire_state_of`（与写口同源）：不是静默 ⇒ 不进候选，
`kept` 里逐字写 `conductor.retire_refusal` 的原话。于是收工门提前看见"这一支收不
干净"，`delivery_risk` 把"会不会零交付"写成三态（`ok` / `would_refuse` 逐号点名 /
`unknown`）。

## 判据（每条都写清红在哪一端）

| # | 判据 | 红端 |
|---|---|---|
| a | 造"待机 + timer"在册 ⇒ 收工门报不能收（点名 timer）；清掉 ⇒ 能收 | 改前收工门照报 complete=True |
| b | 同一现场：收工门与 final 闸结论一致（两向都对拍） | 改前 06:49 vs 06:51 就是那一对 |
| c | `final_refused` 计数 == 实际拒信数（第 N 封之后停） | 改前上限 3 实际发 4 封 |
| d | `delivery_risk` 三态齐：ok / would_refuse（逐号）/ unknown | 改前没有这一格 |
| e | 反真空：把"待机+timer"从投影那一侧摘掉 ⇒ b 红 | —— |
| f | 反真空：`max_final_refused` 改成"无限重试" ⇒ c 红 | —— |
| g | 真跑最小工作区：3 个在册 ⇒ would_refuse；销号后 ⇒ ok，且 final 能落 | —— |
| h | 存量工作区的冻结副本跑一遍 closing：读得出 6/163 与那 6 个号（只读） | —— |

## 纪律

- `projects/` 一个字节都不写；h 读的是 `tests/fixtures/paper-rewrite-2-retire/`
  （存量工作区的冻结裁剪副本，生成脚本见 `temp/fix-finalrefused/make_fixture_h.py`），
  真工作区上的同一读数在 `temp/fix-finalrefused/REPORT.md` 的彩排里。
- 不抬版本：本文件只测行为，不碰模型可见文本。
"""
from __future__ import annotations

import pathlib
from typing import Any

import pytest

import test_a_refused_final_gets_another_beat as Q12

from agentflow import autoretire as AR
from agentflow import clock as CLK
from agentflow import closing as CL
from agentflow.agent_loop import AgentLoop, run_role
from agentflow.conductor import Conductor
from agentflow.llmseam import LlmSeam
from agentflow.store import Store
from agentflow.tools import build_registry

#: h 的冻结夹具（存量工作区 `projects/paper-rewrite-2` 的销号面只读裁剪副本）。
FIXTURE = pathlib.Path(__file__).resolve().parent / "fixtures" / "paper-rewrite-2-retire"

#: 夹具里那 6 个"待机 + timer"节点（`sessions:8346` 的 `kept` 逐字）。
SIX = ("t-000019", "t-000022", "t-000068", "t-000070", "t-000071", "t-000074")

_PROJECTED: Any = object()


# ====================================================================== 夹具
def _workspace(tmp_path: pathlib.Path) -> dict[str, Any]:
    """一个工作区 ＋ 主控行 ＋ 秘书；`conductor.secretary` 与生产同一条取法。

    为什么必须补 `cond.secretary`：`_auto_retire_ready` 靠它拿写口（`Secretary.retire`），
    而 Q12 的夹具刻意不装（那一份测的是"模型自己销"）。
    """
    env = Q12._workspace(tmp_path)
    env["cond"].secretary = env["sec"]
    return env


def _child(env: dict[str, Any], role: str) -> str:
    return Q12._child(env["cond"], str(env["owner"]), role=role)


def _roster(env: dict[str, Any], task_id: str, role: str) -> str:
    return Q12._roster(env, task_id, role=role)


def _standby(env: dict[str, Any], task_id: str, role: str = "F") -> Any:
    """让一个已落终态的节点变成"待机 + 挂着 timer"（真机那 6 个的形态）。"""
    return CLK.start_timer(str(env["root"]), after_sec=600.0,
                           reason="夹具：等它到点再醒", task_id=task_id, role=role)


def _closing(env: dict[str, Any], *, retire: Any = _PROJECTED,
             programs: Any = _PROJECTED) -> dict[str, Any]:
    """收工门那一侧：与 `conductor.closing` / CLI / API 同一个喂参入口。"""
    feed = CL.machine_feeders(env["store"], root_task_id=str(env["owner"]))
    rep = CL.check_closing(
        env["store"], project_dir=str(env["root"]), goal="R1 判据", goal_met=True,
        basis="夹具：收工门与 final 闸对拍",
        retire=(feed.get("retire") if retire is _PROJECTED else retire),
        programs=(feed.get("programs") if programs is _PROJECTED else programs))
    data = rep.to_dict()
    calm = data["readings"]["machine_caliber"]
    return {"feed": feed, "report": data, "retire": calm["retire"],
            "machine_value": calm["value"],
            "delivery": data["readings"]["delivery_risk"]}


def _run_m(env: dict[str, Any], monkeypatch: pytest.MonkeyPatch,
           replies: list[dict], *, auto_retire: bool = True) -> tuple[Any, Any]:
    """以 M 的身份真跑一趟（替身网关，不联网）。

    钉的是新入口：2026-12-11「一个工作区只有一个 M」之后，`run_role` 先问
    `claim_top_level_run`（已有那一行就续它），`open_top_level_run` 只是兜底。
    只钉旧入口会让兜底调用（多 `by`/`input_key`）撞旧 lambda 签名，TypeError 被
    吞掉 ⇒ 这一趟读成"台账号是空的"，final 闸 fail-closed。两处都钉同一个号。
    """
    cond = env["cond"]
    owner = str(env["owner"])
    monkeypatch.setattr(Conductor, "claim_top_level_run",
                        lambda self, role, task, **kw: owner)
    monkeypatch.setattr(Conductor, "open_top_level_run",
                        lambda self, role, task, **kw: owner)
    monkeypatch.setattr(AgentLoop, "auto_retire_before_final", bool(auto_retire))
    gate = Q12._Gate(replies)
    reg = build_registry(store=env["store"], conductor=cond).registry
    run = run_role("M", "夹具：R1 的收工", store=env["store"], registry=reg,
                   conductor=cond,
                   seam=LlmSeam(role="M", session_root=env["root"], gateway=gate,
                                price=(0.0, 0.0), sid=Q12.SID),
                   session_root=env["root"], workspace_root=str(env["root"]),
                   sid=Q12.SID, from_env=False)
    return run, gate


def _refusal_gate(run: Any) -> dict[str, Any]:
    """这一趟第一封 `final_refused` 里那一份闸门读数（兜里有它就是被拒过）。"""
    for step in run.steps:
        got = (step.result or {}).get("final_refused")
        if isinstance(got, dict):
            return dict(got)
    return {}


# ====================================================================== a
def test_a_a_standby_node_is_seen_by_the_closing_gate_before_final(
        tmp_path: pathlib.Path) -> None:
    """a 一端：待机 + timer 在册 ⇒ 收工门就报"不能收"（不是等 final 才拒）。"""
    env = _workspace(tmp_path)
    quiet = _child(env, "D")
    _roster(env, quiet, "D")
    wait = _child(env, "F")
    _roster(env, wait, "F")
    timer = _standby(env, wait)

    got = _closing(env)
    problems: list[str] = []
    if got["machine_value"] is not False:
        problems.append(f"收工门说能收（machine_caliber.value={got['machine_value']!r}）"
                        "—— 改前就是这样把 06:49 那次收工判成了可交")
    if got["retire"]["complete"] is not False:
        problems.append(f"retire.complete 应为 False：{got['retire']!r}")
    if got["delivery"]["state"] != "would_refuse":
        problems.append(f"delivery_risk 应为 would_refuse：{got['delivery']!r}")
    if wait not in got["delivery"]["named"]:
        problems.append(f"delivery_risk 没有点名那一号：{got['delivery']['named']!r}")
    kept = {str(x.get("task_id") or ""): str(x.get("why") or "")
            for x in ((got["retire"].get("auto_retire") or {}).get("kept") or ())}
    if wait not in kept:
        problems.append(f"kept 里没有它：{kept!r}")
    else:
        if "待机" not in kept[wait]:
            problems.append(f"kept 的理由不是写口那句（缺『待机』）：{kept[wait]!r}")
        if str(timer.timer_id) not in kept[wait]:
            problems.append(f"kept 的理由没点名那条 timer（{timer.timer_id}）：{kept[wait]!r}")
    assert problems == [], "\n".join(problems)

    # ---- 另一端：让那条 timer 先停（产品口径"要么显式让它停"）⇒ 收工门能收。
    cancelled, why = CLK.cancel_timer(str(env["root"]), timer.timer_id)
    assert cancelled is not None, why
    after = _closing(env)
    assert after["machine_value"] is True, after["report"]["readings"]["machine_caliber"]
    assert after["retire"]["complete"] is True, after["retire"]
    assert after["delivery"]["state"] == "ok", after["delivery"]


# ====================================================================== b
def _b_problems(env: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """b 的判据本体：同一现场，收工门与 final 闸给同一结论。

    返回问题清单（空 = 通过）。抽成函数是为了让 e 打桩之后复用同一套断言 ——
    否则 e 会变成"另写一份更松的判据"。
    """
    owner = str(env["owner"])
    closing = _closing(env)
    run, _gate = _run_m(env, monkeypatch,
                        [Q12._final_reply()] * (int(AgentLoop.max_final_refused) + 1))
    accepted = str(run.stop_reason) == "final"
    refusal = _refusal_gate(run)
    after = env["cond"].retire_integrity(owner)
    final_complete = bool(after.get("complete")) if accepted else bool(refusal.get("complete"))
    problems: list[str] = []
    if bool(closing["retire"]["complete"]) != final_complete:
        problems.append(
            "收工门与 final 闸对同一现场给了两条结论："
            f"收工门 retire.complete={closing['retire']['complete']!r}、"
            f"final 闸 complete={final_complete!r}（stop_reason={run.stop_reason!r}）")
    delivery = str(closing["delivery"].get("state") or "")
    final_delivery = "ok" if final_complete else "would_refuse"
    if delivery != final_delivery:
        problems.append(
            f"delivery_risk 与 final 闸分家：收工门={delivery!r}、"
            f"final 闸={final_delivery!r}")
    if accepted and closing["machine_value"] is not True:
        problems.append("final 收了，收工门的 machine_caliber 却说不能交")
    if not accepted and closing["machine_value"] is not False:
        problems.append("final 拒了，收工门的 machine_caliber 却说能交")
    if not accepted and set(closing["delivery"].get("named") or ()) != \
            set(refusal.get("delivery_risk", {}).get("named") or ()):
        problems.append(
            "两处点名的号不一样："
            f"收工门={closing['delivery'].get('named')!r}、"
            f"final 闸={refusal.get('delivery_risk', {}).get('named')!r}")
    return problems


def test_b_the_closing_gate_and_the_final_gate_agree(
        tmp_path: pathlib.Path) -> None:
    """b 两向：待机节点在册 ⇒ 两条都说不能；没有待机节点 ⇒ 两条都能。

    每个工作区各自一个 `MonkeyPatch` 上下文：`_b_problems` 会把
    `Conductor.open_top_level_run` 钉在"这一趟的台账号"上，带着它去建第二个工作区
    会让新工作区的台账号串到第一个（夹具会以"parent_task_id 不能指向自身"炸掉，
    那不是判据的红）。
    """
    with pytest.MonkeyPatch.context() as mp:
        blocked = _workspace(tmp_path / "blocked")
        wait = _child(blocked, "F")
        _roster(blocked, wait, "F")
        _standby(blocked, wait)
        problems = _b_problems(blocked, mp)
        assert problems == [], "\n".join(problems)

    with pytest.MonkeyPatch.context() as mp:
        clean = _workspace(tmp_path / "clean")
        child = _child(clean, "D")
        _roster(clean, child, "D")
        problems = _b_problems(clean, mp)
        assert problems == [], "\n".join(problems)


# ====================================================================== e 反真空
def test_e_dropping_the_standby_fact_from_the_projection_makes_b_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """e 反真空：把"待机 + timer"从投影那一侧摘掉 ⇒ b 必红（改前的形态）。

    桩只打在 `autoretire._silence_of`（收工门与 final 闸的候选判据）——写口
    `Secretary.retire` 仍然读 `retire_state_of`，所以 final 闸照旧拒；而收工门会
    把那个节点投影成"会销掉"。这一条与改前 `ready_now` 只读 `retire_ready` 同形。
    """
    env = _workspace(tmp_path)
    wait = _child(env, "F")
    _roster(env, wait, "F")
    _standby(env, wait)

    def _always_silent(cond: Any, tid: str, snapshot: Any = None) -> dict[str, Any]:
        return {"checked": True, "silent": True, "state": "silent",
                "state_label": "静默", "why": "", "waiters": [], "wait_any": {},
                "waiting_for": []}

    monkeypatch.setattr(AR, "_silence_of", _always_silent)
    problems = _b_problems(env, monkeypatch)
    assert problems, "把待机那一档从投影里摘掉，b 却仍然绿 ⇒ b 是橡皮图章"
    assert any("两条结论" in p or "分家" in p for p in problems), problems


# ====================================================================== c
def _c_problems(env: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """c 的判据本体：`final_refused` 计数 == 实际拒信数（第 N 封之后停）。"""
    owner = str(env["owner"])
    child = _child(env, "D")
    _roster(env, child, "D")
    cap = int(AgentLoop.max_final_refused)
    run, _gate = _run_m(env, monkeypatch, [Q12._final_reply()] * (cap + 5),
                        auto_retire=False)
    finals = [s for s in run.steps if str(s.shape or "") == "final"]
    refusals = [s for s in run.steps if "final_refused" in (s.result or {})]
    problems: list[str] = []
    if str(run.stop_reason or "") != "final_refused":
        problems.append(f"stop_reason={run.stop_reason!r}（应 final_refused）")
    if str(run.final or ""):
        problems.append(f"被拒的这一趟不许记 final：{run.final!r}")
    if int(getattr(run, "final_refused_beats", -1)) != cap:
        problems.append(
            f"计数应恰好等于上限 {cap}：{getattr(run, 'final_refused_beats', None)!r}")
    if len(finals) != cap:
        problems.append(f"实际发了 {len(finals)} 次 final（上限 {cap} ⇒ 应恰好 {cap} 次）")
    if len(refusals) != cap:
        problems.append(f"实际有 {len(refusals)} 封拒信（上限 {cap} ⇒ 应恰好 {cap} 封）")
    if int(getattr(run, "final_refused_beats", -1)) != len(refusals):
        problems.append(
            f"计数与实际拒信数不一致：beats="
            f"{getattr(run, 'final_refused_beats', None)!r}、拒信={len(refusals)}")
    return problems


def test_c_the_refusal_count_matches_the_refusal_letters(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """c：`max_final_refused=3` ⇒ 恰好 3 封拒信，第 3 封之后停（不再多跑一封）。"""
    env = _workspace(tmp_path)
    problems = _c_problems(env, monkeypatch)
    assert problems == [], "\n".join(problems)


def test_f_unlimited_retries_make_the_refusal_count_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """f 反真空：把上限改成"无限重试" ⇒ c 必红（计数对不上实际拒信数）。"""
    monkeypatch.setattr(AgentLoop, "max_final_refused", 10 ** 6)
    env = _workspace(tmp_path)
    problems = _c_problems(env, monkeypatch)
    assert problems, "上限改成无限重试，c 却仍然绿 ⇒ c 只测了'跑过一遍'"
    assert any("计数" in p or "final" in p for p in problems), problems


# ====================================================================== d
def test_d_delivery_risk_has_three_states(tmp_path: pathlib.Path) -> None:
    """d：`delivery_risk` 三态齐（ok / would_refuse 逐号 / unknown）。"""
    # unknown ---- 没喂 / 没查成都不是 ok
    assert AR.delivery_risk(None)["state"] == "unknown"
    assert AR.delivery_risk({"checked": False, "reason": "台账读不成"})["state"] == "unknown"
    bare = _workspace(tmp_path / "bare")
    rep = CL.check_closing(bare["store"], project_dir=str(bare["root"]),
                           goal_met=True, retire=None, programs=None)
    reading = rep.to_dict()["readings"]["delivery_risk"]
    assert reading["state"] == "unknown", reading
    assert reading["named"] == [], reading

    # ok ---- 空树（本来就能收）
    ok = _closing(bare)
    assert ok["delivery"]["state"] == "ok", ok["delivery"]
    assert ok["delivery"]["named"] == [], ok["delivery"]

    # would_refuse ---- 逐号点名
    env = _workspace(tmp_path / "blocked")
    wait = _child(env, "F")
    _roster(env, wait, "F")
    _standby(env, wait)
    blocked = _closing(env)
    assert blocked["delivery"]["state"] == "would_refuse", blocked["delivery"]
    assert blocked["delivery"]["would_refuse"] is True, blocked["delivery"]
    assert blocked["delivery"]["named"] == [wait], blocked["delivery"]


# ====================================================================== g
def test_g_three_children_then_retire_then_final_lands(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """g 真跑最小工作区：3 个在册 ⇒ would_refuse；销号后 ⇒ ok，且 final 能落。"""
    env = _workspace(tmp_path)
    first = _child(env, "D")
    second = _child(env, "E")
    third = _child(env, "F")
    names = {first: _roster(env, first, "D"),
             second: _roster(env, second, "E"),
             third: _roster(env, third, "F")}
    timer = _standby(env, third)

    before = _closing(env)
    assert before["delivery"]["state"] == "would_refuse", before["delivery"]
    assert set(before["delivery"]["named"]) == {third}, before["delivery"]

    # 销号：先让那条 timer 停（待机节点不许销），再逐个销（生产里手在模型手上，
    # 这里走同一条 `conductor.retire_child` 工具面）。
    cancelled, why = CLK.cancel_timer(str(env["root"]), timer.timer_id)
    assert cancelled is not None, why
    for tid in (first, second, third):
        done = Q12._retire_by_hand(env, names[tid])
        assert done.ok, done.error
        assert str((done.data or {}).get("state") or "") == "retired", done.data

    after = _closing(env)
    assert after["delivery"]["state"] == "ok", after["delivery"]
    assert after["retire"]["complete"] is True, after["retire"]

    run, _gate = _run_m(env, monkeypatch, [Q12._final_reply()])
    assert str(run.stop_reason or "") == "final", run.to_dict()
    assert str(run.final or "") == Q12.M_FINAL, run.final


# ====================================================================== h
def test_h_the_frozen_workspace_reads_the_standing_roster() -> None:
    """h：存量工作区的冻结副本跑一遍 closing —— 读得出 6/163 与那 6 个号（只读）。

    为什么是冻结副本而不是真工作区：`projects/` 是运行数据面（`.gitignore` 里，
    不在仓库里，见 `agentflow/AGENTS.md` 的 R2 与 `tests/fixtures/` 的既有做法）。
    真工作区上的同一读数（6/163、逐号点名 t-000019…t-000074）在
    `temp/fix-finalrefused/REPORT.md` 的彩排里。冻结副本只裁掉与本读数无关的板项行，
    `retire_integrity` / `activity_snapshot` 要的两张表原样保留。
    """
    assert FIXTURE.is_dir(), (
        f"这一格没查成：冻结夹具不在盘上（{FIXTURE}）—— 不是通过")
    store = Store(FIXTURE)
    feed = CL.machine_feeders(store)
    retire = feed.get("retire") or {}
    problems: list[str] = []
    if retire.get("checked") is not True:
        problems.append(f"retire 没查成：{retire.get('reason')!r}")
    if int(retire.get("total") or 0) != 163:
        problems.append(f"这一支的节点总数应仍是 163：{retire.get('total')!r}")
    if int(retire.get("count") or 0) != len(SIX):
        problems.append(f"在册数应仍是 {len(SIX)}：{retire.get('count')!r}")
    if retire.get("complete") is not False:
        problems.append(f"有 6 个待机 + timer 在册，complete 不许是 True：{retire!r}")
    kept = {str(x.get("task_id") or ""): str(x.get("why") or "")
            for x in ((retire.get("auto_retire") or {}).get("kept") or ())}
    if set(kept) != set(SIX):
        problems.append(f"点名的号应恰好是那 6 个：{sorted(kept)!r}")
    for tid, why in kept.items():
        if "待机" not in why:
            problems.append(f"{tid} 的 kept 理由缺『待机』：{why[:120]!r}")
    rep = CL.check_closing(store, retire=retire, programs=feed.get("programs"))
    data = rep.to_dict()
    risk = data["readings"]["delivery_risk"]
    cell = (data["readings"]["machine_caliber"] or {}).get("retire") or {}
    if risk.get("state") != "would_refuse":
        problems.append(f"delivery_risk 应为 would_refuse：{risk!r}")
    if set(risk.get("named") or ()) != set(SIX):
        problems.append(f"delivery_risk 点名的号应恰好是那 6 个：{risk.get('named')!r}")
    # 收工读数要能直接读出"6/163"（2026-12-01，R1：这一格原来只有一句长 reason）
    if (cell.get("count"), cell.get("total")) != (6, 163):
        problems.append(f"收工读数的 retire 应当是 6/163：{cell.get('count')!r}/"
                        f"{cell.get('total')!r}")
    assert problems == [], "\n".join(problems)
