# -*- coding: utf-8 -*-
"""判据：送审口（派 V）的归属闸 —— 每个产出者只送审自己的稿（2026-12-09）。

## 现场（`temp/probe-duplicate-reviewer/REPORT.md` §3.3 / §5.2）

`framework_summon` 派 V 时，改前唯一的预检是 `v_defect_prior.dispatch_precheck`，
它只判命题层 fault、且要求派活文本里有命题号；六趟送审的 `params` 只有
`proof_manuscript` ⇒ `applies=False` ⇒ 没有一处问"这份稿是不是本 task 写的"。
于是同一份正文被两条 F 任务各送一趟 V（两条 task 的 actor 还同名 `agent-F-F2`）。

## 闸的判据（全部零模型）

1. 先读"这一趟要审哪一份稿"：`params.proof_manuscript` / `manuscript` / `proof_path`
   优先，再读 `task` 文本里的手稿路径（真机 t-000426 / t-000427 的 `params` 是 `{}`，
   路径只写在 `task` 里 —— 只读 params 的话那一半进不了闸）；文本里点名多份 ⇒ 不猜。
2. 再读"这一份稿是哪个 task 写的"（写者登记优先、落稿台账兜底）。
3. 写者 task == 本 task ⇒ 放行；写者是另一条 task ⇒ 受控拒 `manuscript_not_mine`，
   拒信点名"这份稿归 task=…"；调用方是 D / M（上级代派）⇒ 放行 + 留痕 `dispatched_by`。

## 这一组守什么

| # | 造什么 | 期望 |
|---|---|---|
| a | 另一条 task（actor 同名）派 V 审这份稿 | `ok=False`、`refusal_reason=manuscript_not_mine`、拒信点名写者 task、一个 V 子行都不建 |
| b | 稿路径只写在 `task` 文本里（`params={}`）⇒ 同样拒（真机第二腿那一档） | 同上 |
| c | 写者就是本 task | 放行；返回值带 `review_dispatch.same_task=True` |
| d | `task` 文本点名两份稿、没有 `params` | 受控拒 `manuscript_dispatch_ambiguous`（不猜） |
| e | 上级（D / M）代派 | `review_dispatch.allowed=True` + `dispatched_by` 留痕（函数级；D→V 这条边今天在 `ALLOWED_EDGES` 里是禁的，见判据里的那条断言） |
| f | 盘上没有写者指向（旧盘 / 手写稿） | 放行 + `unattributed=True`（不误伤） |
| g | 反真空：把写者读数打桩成"没有写者" | a 的正控必红（闸是这格承重的） |
"""
from __future__ import annotations

import pathlib
from typing import Any

import pytest

from agentflow import capabilities as CAP
from agentflow import conductor as CND
from agentflow import manuscriptids as MID
from agentflow import manuscriptown as MO
from agentflow import secretary as SEC
from agentflow.agent_loop import AgentLoop
from agentflow.conductor import Conductor, LocalBackend
from agentflow.llmseam import LlmSeam
from agentflow.store import Store
from agentflow.tools import build_registry

SID = "review-ownership-gate"
STAMP = "2026-12-08T22:58:48+08:00"
REL = "manuscripts/F/f-proof-000004.md"
REL_OTHER = "manuscripts/F/f-proof-000003.md"
WRITER = "t-000178"      # 写这份稿的 task
ME = "t-000131"          # 本趟（另一条 task，actor 与写者同名）


class _Gate:
    """seam 的替身（这一组判据不碰模型）。"""

    spec = type("Spec", (), {"model": "stub", "api_key": "x"})()

    def complete(self, prompt: str, *, scope: str = "", system: str | None = None,
                 **kw: Any) -> Any:
        return type("Reply", (), {"ok": True, "text": "{}", "tool_calls": (),
                                  "tokens_in": 1, "tokens_out": 1,
                                  "error_detail": "", "error_kind": ""})()


def _child_row(cond: Conductor, role: str) -> list[dict[str, Any]]:
    return [dict(r) for r in cond.store.rows("tasks")
            if str(r.get("role") or "") == role]


def _row(cond: Conductor, parent: str, role: str, *, key: str) -> str:
    return str(cond._write_new_row({
        "task_id": "", "role": role, "action": "", "called_by": "M",
        "parent_task_id": parent, "depth": 2, "input_key": key,
        "status": "running", "outcome": None, "refusal_reason": None,
        "instance": "F2", "detail": "判据夹具：一条 task", "error": None,
        "started_at": STAMP, "ended_at": None, "tokens": 0, "usd": 0.0,
        "artifacts": [], "inputs": [],
    }, note=f"judge:row:{key}"))


def _env(tmp_path: pathlib.Path, *, role: str = "F", writer: str = WRITER,
         actor: str = "agent-F-F2") -> dict[str, Any]:
    """`writer` 三档：`WRITER`（另一条 task）/ `"me"`（本趟这一条）/ `""`（没有写者）。"""
    ws = tmp_path / "ws"
    st = Store(ws)
    st.init()
    cond = Conductor(st, policy=None, backend=LocalBackend({}))
    reg = build_registry(store=st, conductor=cond).registry
    top = str(cond.open_top_level_run("M", "顶趟"))
    me = _row(cond, top, role, key=f"{role}@me")
    path = ws / REL
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("# 判据夹具：这一份稿\n")
    who_wrote = me if writer == "me" else writer
    if who_wrote:
        claimed = MID.claim_for_write(st.root, REL, owner="agent-F-F2",
                                      task_id=who_wrote, instance="F2",
                                      instance_code=who_wrote)
        assert claimed["state"] == "free", claimed
    # 让本趟 task 在父名册里有一个项（身份码 = 本趟出生号；跨 summon 不变）。
    SEC.Secretary("D", root=ws, store=st).roster_add(
        owner=top, role=role, task_id=me, brief="夹具：本趟")
    loop = AgentLoop(role=role, session_root=ws, registry=reg, conductor=cond,
                     seam=LlmSeam(role=role, session_root=ws, gateway=_Gate(),
                                  price=(0.0, 0.0), sid=SID),
                     store=st, sid=SID, max_steps=2, child_step_wait_sec=0.0)
    loop.my_task_id = me
    loop.actor = actor
    return {"ws": ws, "st": st, "cond": cond, "loop": loop, "me": me, "top": top}


def _summon(env: dict[str, Any], *, params: dict[str, Any] | None = None,
            task: str = "") -> dict[str, Any]:
    payload: dict[str, Any] = {"role": "V", "task": task or f"审这一份证明稿 {REL}"}
    if params is not None:
        payload["params"] = dict(params)
    return env["loop"]._do_summon(payload)


# ============================================================ a：另一条 task 派 V
def test_a_peer_task_cannot_send_someone_elses_manuscript(tmp_path: pathlib.Path) -> None:
    """正控：写者是 t-000178，本趟是 t-000131（actor 同名）⇒ 受控拒。"""
    env = _env(tmp_path)
    before = len(_child_row(env["cond"], "V"))

    out = _summon(env, params={"proof_manuscript": REL})

    assert out.get("ok") is False, out
    assert out.get("refusal_reason") == MO.CODE_REVIEW_NOT_MINE, out
    detail = str(out.get("detail") or "")
    assert WRITER in detail, detail
    assert "每个产出者只送审自己的稿" in detail, detail
    assert out["review_dispatch"]["applies"] is True, out.get("review_dispatch")
    assert out["review_dispatch"]["allowed"] is False, out.get("review_dispatch")
    # 一个 V 子行都不建：这一趟连模型调用都不起。
    assert len(_child_row(env["cond"], "V")) == before, _child_row(env["cond"], "V")


# ============================================================ b：路径只在 task 文本里
def test_b_the_path_only_in_the_task_text_is_still_gated(tmp_path: pathlib.Path) -> None:
    """真机 t-000426 / t-000427 的 `params` 是 `{}`，稿路径只在 `task` 里 ⇒ 也要拦。"""
    env = _env(tmp_path)
    out = _summon(env, params={},
                  task=f"审这一份证明稿 {REL}（稿号 000004，正文 sha 前缀 0ffade51）")
    assert out.get("ok") is False, out
    assert out.get("refusal_reason") == MO.CODE_REVIEW_NOT_MINE, out
    assert out["review_dispatch"]["rel_source"] == "task", out.get("review_dispatch")


# ============================================================ c：写者就是本 task
def test_c_the_writer_task_may_send_its_own_manuscript(tmp_path: pathlib.Path) -> None:
    """写者 == 本趟 ⇒ 放行，返回值带 `review_dispatch.same_task=True`。"""
    env = _env(tmp_path, writer="me")
    out = _summon(env, params={"proof_manuscript": REL})
    assert out.get("ok") is True, out
    assert out["review_dispatch"]["allowed"] is True, out.get("review_dispatch")
    assert out["review_dispatch"]["same_task"] is True, out.get("review_dispatch")


# ============================================================ d：多点名 = 不猜
def test_d_two_manuscripts_in_the_text_are_refused_not_guessed(
        tmp_path: pathlib.Path) -> None:
    env = _env(tmp_path)
    out = _summon(env, params={},
                  task=f"对照审这两份：{REL} 与 {REL_OTHER}")
    assert out.get("ok") is False, out
    assert out.get("refusal_reason") == MO.CODE_REVIEW_AMBIGUOUS, out
    assert "params.proof_manuscript" in str(out.get("detail") or ""), out.get("detail")


# ============================================================ e：上级代派 + 留痕
def test_e_a_supervisor_dispatch_is_allowed_with_dispatched_by(tmp_path: pathlib.Path) -> None:
    """上级（D / M）代派 ⇒ 允许，但要留痕 `dispatched_by`。"""
    env = _env(tmp_path)
    # 这条分支今天只能函数级走到：D / M → V 在 `ALLOWED_EDGES` 里是禁的（不是本闸的事）。
    assert "V" not in CAP.ALLOWED_EDGES.get("D", ()), CAP.ALLOWED_EDGES.get("D")
    got = MO.review_dispatch_reading(env["st"].root, caller="D", target="V",
                                     params={"proof_manuscript": REL},
                                     task=f"审 {REL}", task_id="t-000999",
                                     instance_code="t-000999")
    assert got["applies"] is True and got["allowed"] is True, got
    assert got["dispatched_by"] == "D", got
    assert got["writer_instance_code"] == WRITER, got
    assert got["writer_task_id"] == WRITER, got


# ============================================================ f：旧盘 / 手写稿
def test_f_an_unattributed_manuscript_is_not_refused(tmp_path: pathlib.Path) -> None:
    """盘上没有写者指向 ⇒ 放行，但读数里带 `unattributed=True`（不误伤旧盘）。"""
    env = _env(tmp_path, writer="")
    out = _summon(env, params={"proof_manuscript": REL})
    assert out.get("ok") is True, out
    assert out["review_dispatch"]["unattributed"] is True, out.get("review_dispatch")
    assert out["review_dispatch"]["writer_instance_code"] == "", out.get("review_dispatch")
    assert out["review_dispatch"]["writer_task_id"] == "", out.get("review_dispatch")


# ============================================================ g：反真空
def test_g_anti_vacuum_stubbing_the_writer_reading_lets_it_through(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """反真空：把写者读数打桩成"没有写者" ⇒ a 的正控必红。"""
    env = _env(tmp_path)
    monkeypatch.setattr(MO, "writer_task_reading",
                        lambda root, rel: {"checked": True, "rel": str(rel),
                                           "task_id": "", "owner": "", "instance": "",
                                           "source": "", "identity_conflict": "",
                                           "why": "打桩：没有写者指向"})
    out = _summon(env, params={"proof_manuscript": REL})
    assert out.get("ok") is True, ("打桩之后仍然被拒 —— 反真空不成立", out)
    assert out["review_dispatch"]["unattributed"] is True, out.get("review_dispatch")
