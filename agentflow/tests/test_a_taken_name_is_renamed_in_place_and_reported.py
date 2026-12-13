# -*- coding: utf-8 -*-
"""判据：派新的子点名撞车时，秘书就地更名、这一笔照常派出去，而且两件事都留痕。

## 业主 2026-12-08 的裁定

> 「派子撞名拒时这个子应当由秘书灵活更名并报告」

改前口径（`4e2963b4` 起）：撞名 = 受控拒绝（`name_taken`），这一刻名册三份一个字节
都不写，名字等收口兜底（`Secretary.retire` → `roster_repair`）再补。更早那一版是
静默顺延换名（改发下一个号、只把换名写进 note）。真机
`projects/my-research-1` 的现场：E 派 V 时点名 `V9`，而 V9 早在 21 分钟前被兜底自愈
用掉 ⇒ `out/roster/refusals/t-000005.jsonl` 第 2 行记 `name_taken`，`t-000349` 跑完了
却没有名册行（网页那一栏把它单列成"未落名册的子"），直到 23:16 收口兜底才补成 V11。

改后：撞名当场由秘书按既有发号规则（`next_name`：该角色已用的最大序号 + 1）取下一个
未用名，这一笔照常登记、照常派出去；原名被占这件事仍落拒绝流水（审计不许因为自愈了
就消失），回执经既有的 `roster_note` 报告给调用方。

## 业主 2026-12-09 补的两条

1. 「灵活更名后就能派出去了」—— 撞名不是"拒一笔再补名"，而是当场改名、这一笔照常
   派出。判据因此同时断言：`dispatched` 里有这个子、它拿的是改后的新名、回执报告了
   "原名被占、改名为 X"、拒绝流水里仍留着这次撞名的审计。
2. 「这种形态派出去的子和正常子没两样」—— 任务行与名册行的行为字段与正常子逐格相同，
   不许多出会被下游读成别的状态的标记（`named_after_run` / `refusal_code` 这类
   `roster_repair` 的留痕不许出现在撞名子身上）；唯一允许的差异是
   `refusals/<父>.jsonl` 那一行与回执里那句说明。

## 这一组守什么

a. 撞名派子 ⇒ 子照样落名册、拿到下一个未用名，回执带 `roster_name` + 说明；
b. 拒绝流水里仍有 `name_taken` + `requested_name` + `renamed_to`（审计不因自愈消失）；
c. 反真空两条：把更名摘掉（发号器不给新名）⇒ 回到受控拒、判据红；把"报告那句话"
   摘掉 ⇒ 回执不带说明、判据红；
d. 幂等与并发：同一笔重复登记不产生第二个名；并发两笔撞同一个名不会拿到同一个名字；
e. 行为面：撞名子与正常子的任务行 / 名册行 / 对照表行，字段集与行为值逐格相等，
   `instance` 等于它自己的名册名（正常子也满足的那条身份不变式）；
f. 网页读数：`unrostered_children` / `coverage.unrostered` 不再把这个子算进去
   （它已经是正常子）。

## 不测什么

不测"回执里 `roster_name` 是它点名要的那个"：那正是被占的名字，交回去会让父以为
登记成功（`roster_registration.registered` 会把一次更名数成"原名登记成功"）。
"""
from __future__ import annotations

import json
import pathlib
import threading
from typing import Any

import pytest

import agentflow.agent_loop as AL
from agentflow import secretary as SEC
from agentflow.agent_loop import AgentLoop
from agentflow.conductor import Conductor, SummonHandle
from agentflow.llmseam import LlmSeam
from agentflow.secretary import Secretary
from agentflow.store import Store
from agentflow.tools import build_registry
from agentflow.tools.conductor_tools import _summon_dict
from agentflow.webui import readers as R

SID = "s-taken-name-renamed"
BR = "2026-12-08T22:00:00+08:00"

#: 比对行为面时要排掉的"身份/审计"格：task_id、它自己的名字、实例标签、时间戳、
#: 序号、槽位、任务原文 —— 两台不同的子代理在这几格上本来就不同。
_TASK_IDENTITY = frozenset({"task_id", "instance", "input_key", "started_at",
                            "ended_at", "at"})
_ROW_IDENTITY = frozenset({"task_id", "name", "at", "seq", "first_task_id",
                           "surface", "task_text"})
#: `roster_repair` 给补出来的行打的三格留痕：撞名就地更名的那一笔不许有。
_REPAIR_MARKERS = frozenset({"named_after_run", "refusal_code", "repaired"})


class _BlockingBackend:
    """进来就卡住的后端：把句柄钉在 `running`（可抢占那一支的早返）。"""

    def __init__(self) -> None:
        self.entered = threading.Event()
        self.release = threading.Event()
        self.store: Any = None

    def call(self, role, action, params, *, token, instance="", task_id=""):
        self.entered.set()
        self.release.wait(timeout=10.0)
        return {"outcome": "ok", "detail": "判据夹具：跑完了", "checked": True}


class _Gate:
    spec = type("Spec", (), {"model": "stub", "api_key": "x"})()

    def complete(self, prompt: str, *, scope: str = "", system: str | None = None,
                 **kw: Any) -> Any:
        return type("Reply", (), {"ok": True, "text": "{}", "tool_calls": (),
                                  "tokens_in": 1, "tokens_out": 1,
                                  "error_detail": "", "error_kind": ""})()


def _env(tmp_path: pathlib.Path) -> tuple[AgentLoop, Conductor, str, _BlockingBackend,
                                          pathlib.Path]:
    ws = tmp_path / "ws"
    st = Store(ws)
    st.init()
    backend = _BlockingBackend()
    cond = Conductor(st, policy=None, backend=backend)
    reg = build_registry(store=st, conductor=cond).registry
    top = str(cond.open_top_level_run("M", "撞名就地更名的顶趟"))
    loop = AgentLoop(role="M", session_root=ws, registry=reg, conductor=cond,
                     seam=LlmSeam(role="M", session_root=ws, gateway=_Gate(),
                                  price=(0.0, 0.0), sid=SID),
                     store=st, sid=SID, max_steps=2, child_step_wait_sec=0.0)
    loop.my_task_id = top
    assert loop.secretary is not None, "这一组要的是『名册在手上』那一档"
    return loop, cond, top, backend, ws


def _summon(loop: AgentLoop, name: str, task: str = "判据：一件活") -> dict[str, Any]:
    return loop._do_summon({"role": "E", "task": task, "brief": "判据：一件活",
                            "name": name})


def _finish(loop: AgentLoop, backend: _BlockingBackend) -> None:
    backend.release.set()
    loop._wait_for_children(timeout=10.0)


def _lines(path: pathlib.Path) -> list[dict]:
    if not path.is_file():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()
            if x.strip()]


def _rows(ws: pathlib.Path, kind: str, owner: str) -> list[dict]:
    path = (SEC.roster_path(ws, owner) if kind == "add"
            else SEC.roster_index_path(ws, owner))
    return [r for r in _lines(path) if str(r.get("kind") or "") == kind]


def _refusals(ws: pathlib.Path, owner: str) -> list[dict]:
    return _lines(SEC.refusals_path(ws, owner))


def _task_row(cond: Conductor, task_id: str) -> dict:
    row = cond._task(task_id) or {}
    assert row, f"台账里没有 {task_id}"
    return dict(row)


def _behaviour(row: dict, drop: frozenset[str]) -> dict:
    """行为面：排掉身份/审计格之后的那一份（键集与值都要比）。"""
    return {k: v for k, v in row.items() if k not in drop}


def _assert_renamed_and_reported(out: dict[str, Any], *, asked: str, new: str) -> None:
    """判据本体（a + 报告）：这一笔派出去了、拿到新名、回执报告了原名被占。"""
    assert out.get("ok") is True, out
    assert out.get("status") == "running", ("这一笔必须已经派出去了", out)
    assert [x for x in (out.get("dispatched") or []) if x], out
    assert str(out.get("roster_name") or "") == new, (
        "回执没交回实际用的名（它拿的必须是改后的新名，不是被占的那个）", out)
    assert not str(out.get("roster_problem") or ""), out
    note = str(out.get("roster_note") or "")
    assert note, ("回执把更名那句丢了 ⇒ 父不知道原名被占、它现在叫什么", out)
    assert asked in note and new in note, note
    assert "改名" in note, note


# ---------------------------------------------------------------- a + b + f（正题）
def test_a_taken_name_is_renamed_and_the_child_still_goes_out(
        tmp_path: pathlib.Path) -> None:
    """正题：第二笔点名 E1（已被占）⇒ 改成 E2、照常派出、名册有名、回执有说明。"""
    loop, cond, top, backend, ws = _env(tmp_path)

    first = _summon(loop, "E1")
    assert str(first.get("roster_name") or "") == "E1", first
    tid1 = str(first.get("dispatched")[0])

    second = _summon(loop, "E1")
    _assert_renamed_and_reported(second, asked="E1", new="E2")
    tid2 = str(second.get("dispatched")[0])
    assert tid2 and tid2 != tid1, second

    # 名册行与对照表行都落在 t2 上，名字是改后的那个。
    adds = [r for r in _rows(ws, "add", top) if str(r.get("task_id")) == tid2]
    binds = [r for r in _rows(ws, "bind", top) if str(r.get("task_id")) == tid2]
    assert [(r.get("name"), r.get("role")) for r in adds] == [("E2", "E")], adds
    assert [(r.get("name"), r.get("role")) for r in binds] == [("E2", "E")], binds

    # b：拒绝流水仍留着这次撞名（审计不因自愈消失），并记下改成了谁。
    audit = [r for r in _refusals(ws, top) if str(r.get("task_id")) == tid2]
    assert len(audit) == 1, audit
    assert str(audit[0].get("kind") or "") == "refused", audit
    assert str(audit[0].get("refusal_code") or "") == "name_taken", audit
    assert str(audit[0].get("requested_name") or "") == "E1", audit
    assert str(audit[0].get("renamed_to") or "") == "E2", audit

    # 任务行的实例标签是它自己的名册名（不是被占的那个）。
    assert str(_task_row(cond, tid2).get("instance") or "") == "E2", _task_row(cond, tid2)

    # f：网页那一栏不再把它算成"未落名册的子"。
    face = R.roster_face(ws)
    node = next(n for n in face.get("nodes") or [] if str(n.get("task_id")) == top)
    assert node["unrostered_children"] == [], node
    assert node["children_in_ledger"] == 2, node
    assert node["roster_child_count"] == 2, node
    assert (face.get("coverage") or {}).get("unrostered") == 0, face.get("coverage")
    _finish(loop, backend)


# ---------------------------------------------------------------- 三处模型面都带
def test_the_three_model_faces_carry_the_rename_report(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """正题：可抢占早返支 / 阻塞支 / 工具面三处都读得到 `roster_name` 与那句说明。"""
    loop, cond, top, backend, ws = _env(tmp_path)
    _summon(loop, "E1")           # 占掉 E1，并把名册写口接到这一趟的秘书上
    _finish(loop, backend)        # 后端放行（后续阻塞支立刻返回）
    monkeypatch.setattr(AL, "PREEMPTIBLE_DISPATCH", False)
    blocking = _summon(loop, "E1")
    assert blocking.get("status") == "done", blocking
    assert str(blocking.get("roster_name") or "") == "E2", blocking
    assert "改名" in str(blocking.get("roster_note") or ""), blocking

    res = cond.summon("E", "", {"task": "判据：工具面的那一笔"}, by="M",
                      parent_task_id=top,
                      roster={"brief": "判据：工具面的那一笔",
                              "task": "判据：工具面的那一笔", "name": "E1"})
    tool = _summon_dict(res)
    assert tool["roster_name"] == "E3", tool
    assert "E1" in tool["roster_note"] and "E3" in tool["roster_note"], tool
# ---------------------------------------------------------------- e（行为面逐格相同）
def test_the_renamed_child_behaves_like_a_normal_child(tmp_path: pathlib.Path) -> None:
    """正题：撞名子与点名没撞车的正常子，行为字段逐格相等（只差身份与审计两处）。"""
    loop, cond, top, backend, ws = _env(tmp_path)
    normal = _summon(loop, "E1")
    renamed = _summon(loop, "E1")
    _assert_renamed_and_reported(renamed, asked="E1", new="E2")
    tid_n = str(normal.get("dispatched")[0])
    tid_r = str(renamed.get("dispatched")[0])

    task_n, task_r = _task_row(cond, tid_n), _task_row(cond, tid_r)
    assert (_behaviour(task_r, _TASK_IDENTITY) == _behaviour(task_n, _TASK_IDENTITY)), (
        "撞名子的任务行与正常子不是逐格相同：下游会把它读成另一种状态",
        _behaviour(task_r, _TASK_IDENTITY), _behaviour(task_n, _TASK_IDENTITY))
    # 身份不变式（正常子也满足）：实例标签 == 自己的名册名。
    assert str(task_n.get("instance")) == "E1", task_n
    assert str(task_r.get("instance")) == "E2", task_r

    add_n = next(r for r in _rows(ws, "add", top) if str(r.get("task_id")) == tid_n)
    add_r = next(r for r in _rows(ws, "add", top) if str(r.get("task_id")) == tid_r)
    bind_n = next(r for r in _rows(ws, "bind", top) if str(r.get("task_id")) == tid_n)
    bind_r = next(r for r in _rows(ws, "bind", top) if str(r.get("task_id")) == tid_r)
    assert _behaviour(add_r, _ROW_IDENTITY) == _behaviour(add_n, _ROW_IDENTITY), (
        "撞名子的名册行多了/少了正常子没有的格", add_r, add_n)
    assert _behaviour(bind_r, _ROW_IDENTITY) == _behaviour(bind_n, _ROW_IDENTITY), (
        "撞名子的对照表行多了/少了正常子没有的格", bind_r, bind_n)
    # 更不允许 `roster_repair` 那套留痕（它们会让网页/收口走另一条分支）。
    assert not (_REPAIR_MARKERS & set(add_r)), add_r
    assert not (_REPAIR_MARKERS & set(bind_r)), bind_r

    # 反真空：给撞名子多打一个 `named_after_run` ⇒ 这条判据必须红。
    doctored = dict(add_r)
    doctored["named_after_run"] = True
    with pytest.raises(AssertionError):
        assert _behaviour(doctored, _ROW_IDENTITY) == _behaviour(add_n, _ROW_IDENTITY)
    _finish(loop, backend)


# ---------------------------------------------------------------- c 反真空（两条）
def test_removing_the_rename_falls_back_to_the_controlled_refusal(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空①：把更名摘掉（发号器不给新名）⇒ 回到受控拒、判据当场红。

    摘法：把 `Secretary.next_name` 打桩成"拒"（它是"下一个未用名"的唯一来源）。
    这时撞名那一支退回 `name_taken` 受控拒绝 —— 名册不写、网页把它列为未落名册。
    注意 `dispatched` 仍然是它：改前的受控拒只拒名册，不拦派活（真机 t-000349 跑完了
    却没名册行，正是"派了但没名"）。判据红的是名字与报告，不是"没派出去"。
    """
    loop, cond, top, backend, ws = _env(tmp_path)
    _summon(loop, "E1")
    monkeypatch.setattr(Secretary, "next_name",
                        lambda self, owner, role: ("", "判据：把更名摘掉（发号器不给新名）"))
    out = _summon(loop, "E1")
    assert out.get("ok") is True, out
    assert "name_taken" in str(out.get("roster_problem") or ""), out
    assert not str(out.get("roster_name") or ""), out
    assert not str(out.get("roster_note") or ""), out
    tid = str((out.get("dispatched") or [""])[0])
    assert [r for r in _rows(ws, "add", top) if str(r.get("task_id")) == tid] == []
    with pytest.raises(AssertionError):
        _assert_renamed_and_reported(out, asked="E1", new="E2")
    face = R.roster_face(ws)
    node = next(n for n in face.get("nodes") or [] if str(n.get("task_id")) == top)
    assert [k.get("task_id") for k in node["unrostered_children"]] == [tid], node
    _finish(loop, backend)


def test_removing_the_report_makes_the_criterion_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空②：把"报告那句话"摘掉 ⇒ 回执不带说明，判据必红（不是靠别处顺手给）。"""
    loop, cond, top, backend, ws = _env(tmp_path)
    _summon(loop, "E1")
    original = Secretary.roster_add

    def _drop_note(self: Secretary, **kwargs: Any) -> dict[str, Any]:
        got = original(self, **kwargs)
        out = dict(got)
        out.pop("note", None)
        return out

    monkeypatch.setattr(Secretary, "roster_add", _drop_note)
    out = _summon(loop, "E1")
    # 更名本身没有被摘掉：名册照样写成、名字照样是 E2。
    assert str(out.get("roster_name") or "") == "E2", out
    assert not str(out.get("roster_note") or ""), (
        "回执仍有说明 ⇒ 判据没量在'报告'那一段上", out)
    with pytest.raises(AssertionError):
        _assert_renamed_and_reported(out, asked="E1", new="E2")
    _finish(loop, backend)


# ---------------------------------------------------------------- d（幂等 + 并发）
def test_the_same_registration_twice_does_not_mint_a_second_name(
        tmp_path: pathlib.Path) -> None:
    """判据 d（幂等）：同一笔重复登记 ⇒ 受控拒 `task_id_reused`，不产生第二个名。"""
    loop, cond, top, backend, ws = _env(tmp_path)
    first = _summon(loop, "E1")
    tid = str(first.get("dispatched")[0])
    again = loop.secretary.roster_add(owner=top, role="E", task_id=tid,
                                      brief="判据：同一笔再登记一次",
                                      task="判据：同一笔再登记一次", want_name="E1")
    assert again.get("problem"), again
    assert str(again.get("refusal_code") or "") == "task_id_reused", again
    same = [r for r in _rows(ws, "add", top) if str(r.get("task_id")) == tid]
    assert len(same) == 1, same
    names = [str(r.get("name")) for r in _rows(ws, "add", top)]
    assert names == ["E1"], names
    _finish(loop, backend)


def test_two_concurrent_collisions_never_share_a_name(tmp_path: pathlib.Path) -> None:
    """判据 d（并发）：两笔同时撞同一个被占名 ⇒ 各拿一个不同的未用名，不出重名。

    临界区是写口自己的 per-owner 名册锁（`_roster_guarded` → `_roster_section`：
    进程内 `threading.Lock` + 跨进程 `filelock`），"读已用名 → 判 → 两笔 append"整段
    在锁内，所以两笔不可能各读到同一个"最大序号 + 1"。
    """
    loop, cond, top, backend, ws = _env(tmp_path)
    first = _summon(loop, "E1")
    assert str(first.get("roster_name") or "") == "E1", first
    _finish(loop, backend)

    box: dict[str, dict] = {}
    errors: list[BaseException] = []

    def one(tag: str) -> None:
        try:
            box[tag] = loop.secretary.roster_add(
                owner=top, role="E", task_id=f"t-9{tag}", brief=f"判据夹具 {tag}",
                task=f"判据夹具 {tag}", want_name="E1")
        except BaseException as exc:  # noqa: BLE001 - 线程里的异常带回主线程判
            errors.append(exc)

    threads = [threading.Thread(target=one, args=(tag,), daemon=True)
               for tag in ("1", "2")]
    for th in threads:
        th.start()
    for th in threads:
        th.join(30)
    assert not errors, errors
    assert len(box) == 2, box
    names = sorted(str(got.get("name") or "") for got in box.values())
    assert names == ["E2", "E3"], (
        "两笔并发撞名没有各拿一个未用名（重名/跳号）", names, box)
    assert sorted(r.get("name") for r in _rows(ws, "add", top)) == ["E1", "E2", "E3"]
    assert len({r.get("name") for r in _rows(ws, "add", top)}) == 3
