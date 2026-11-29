# -*- coding: utf-8 -*-
"""③ 停机 / ack 通知的正文要用收件人的角色名（业主点名的第三个病）。

## 现场（2026-11-28 ode-cdc，fwin REPORT §1.2 / ⑥-10）

| 板项 | 收件人 | 正文开头 | 谁写的 |
|---|---|---|---|
| t-000562 | F（owner t-000011） | 「A 这一趟：主控 M 自己叫停…第 0 步之后收工」 | 发送者 A |
| t-000564 | D（owner t-000002） | 「F 这一趟：主控 M 自己叫停…」 | 发送者 F |

正文开头那个角色名写的是发送者，而这一行板项是收件人名下的通报：收件人读到
的是"A 这一趟"，看不出这条通报挂给谁。

## 根因与修法（两处，各管一半）

1. `AgentLoop._emit_settlement` 把发送者的 `final`（停机的 `_stop_note` 写的是
   `self.role`，它自己那一趟读起来是对的）逐字搬进收件人的板项 ⇒ 补一个抬头
   `settlement_body_for_recipient`：`<收件人> 收：<发送者> 这一趟…`。
2. `Conductor.notify_children_of_stop` 的正文是一句不分人的模板（「沿边下发；收到即
   ack」）⇒ 改成逐条拼：`沿边下发给 <收件人>：…`。

读侧只有一个切分点 `notice_addressee_of`（判据与产品共用，格式改一处不会只剩一处红）。

## 判据（与任务单 g–h 对齐）

| 格 | 用例 |
|---|---|
| g | `test_g_the_stop_notice_names_its_recipient`（≥2 个收件人：F、D） |
| g2 | `test_g2_the_edge_stop_notice_names_each_child`（沿边逐条，两个子两个角色） |
| h | `test_h_putting_the_wrong_role_back_turns_g_red`（反真空：改回发送者 ⇒ g 红） |
"""
from __future__ import annotations

import pathlib
from typing import Any

from agentflow import agent_loop as AL
from agentflow import schema as S
from agentflow.conductor import Conductor, LocalBackend
from agentflow.store import Store


#: 现场原文（t-000562 的正文；只把「第 0 步」与角色名原样留着）—— 停机那一句由
#: `AgentLoop._stop_note` 写，开头永远是 `<角色> 这一趟：…`。
STOP_NOTE_A = ("A 这一趟：主控 M 自己叫停（开关文件 .agentflow-stop；`by=M`、"
               "`reason=dispose`）：第 0 步之后收工。已经做过的事都留在台账与盘上；"
               "要看这一趟做了什么用 `agentflow --root <ws> runs`")
STOP_NOTE_F = ("F 这一趟：主控 M 自己叫停（开关文件 .agentflow-stop；`by=M`、"
               "`reason=dispose`）：第 3 步之后收工。已经做过的事都留在台账与盘上")


def _workspace(tmp_path: pathlib.Path) -> tuple[pathlib.Path, Store, Conductor]:
    ws = tmp_path / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    st = Store(ws)
    st.init()
    return ws, st, Conductor(st, policy=None, backend=LocalBackend({}))


def _settle(*, ws: pathlib.Path, cond: Conductor, sender: str, recipient: str,
            parent_task_id: str, final: str, stop_reason: str = "stop_file") -> str:
    """走真的 `_emit_settlement`（替身循环 + 真 conductor），返回落板那条的 detail。"""
    stub = type("S", (), {
        "conductor": cond, "role": sender, "session_root": ws, "sid": "x",
        "my_task_id": f"{sender}-task", "depth": 2,
        "parent_task_id": parent_task_id, "parent_role": recipient,
    })()
    run = type("R", (), {"stop_reason": stop_reason, "handoffs": [], "final": final})()
    note = AL.AgentLoop._emit_settlement(stub, run)
    assert "已落板" in note, note
    rows = [dict(r) for r in cond.store.rows("tasks")
            if str(r.get("kind") or "") == "notice"
            and str(r.get("role") or "") == recipient]
    assert rows, [dict(r) for r in cond.store.rows("tasks")]
    return str(rows[-1].get("detail") or "")


def _agent_row(cond: Conductor, *, role: str, detail: str) -> str:
    """一行真代理行（给"收件人"一个真编号 —— `parent_task_id` 不许指向新行自己）。"""
    return cond._write_new_row({
        "role": role, "action": "run", "called_by": "M",
        "parent_task_id": None, "depth": 1, "input_key": f"t:{role}:{detail}",
        "status": "running", "outcome": None, "refusal_reason": None,
        "instance": "", "detail": detail, "error": None,
        "started_at": "2026-11-28T08:00:00+08:00", "ended_at": None,
        "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
        "kind": "", "expects": "", "item_state": "", "item_close": "",
        "seen_by": "", "seen_step": None, "keep_alive": False,
    }, note=f"test:agent:{role}")


def _addressee_problems(tmp_path: pathlib.Path, monkeypatch: Any = None) -> list[str]:
    """g 的判据本体：两个收件人（F、D）各一条停机通报，抬头必须就是收件人。

    这里不在判据里手写切分：用产品那份 `notice_addressee_of`（唯一读法）。
    """
    problems: list[str] = []
    ws, _st, cond = _workspace(tmp_path)
    parent_f = _agent_row(cond, role="F", detail="F1")
    parent_d = _agent_row(cond, role="D", detail="D1")
    pairs = (("A", "F", parent_f, STOP_NOTE_A),
             ("F", "D", parent_d, STOP_NOTE_F))
    for sender, recipient, parent, final in pairs:
        body = _settle(ws=ws, cond=cond, sender=sender, recipient=recipient,
                       parent_task_id=parent, final=final)
        got = AL.notice_addressee_of(body)
        issues: list[str] = []
        if got != recipient:
            issues.append(f"收件人 {recipient} 的通知抬头读成 {got!r}（应当是收件人）")
        if not body.startswith(f"{recipient}{AL.NOTICE_ADDRESSEE_SUFFIX}"):
            issues.append(f"正文没有以「{recipient} 收：」开头")
        # 发送者仍在正文里（"谁这一趟"这件事一个字都没丢）
        if f"{sender} 这一趟" not in body:
            issues.append(f"正文把发送者 {sender} 那一趟抹掉了")
        if issues:
            problems.append("；".join(issues) + f" ｜整段正文：{body!r}")
    return problems


# ---------------------------------------------------------------- g —— 两个收件人


def test_g_the_stop_notice_names_its_recipient(tmp_path: pathlib.Path) -> None:
    """g：F 收（发送者 A）、D 收（发送者 F）—— 两条正文的抬头都等于收件人。"""
    assert _addressee_problems(tmp_path) == [], _addressee_problems(tmp_path)


# ---------------------------------------------------------------- g2 —— 沿边逐条


def test_g2_the_edge_stop_notice_names_each_child(tmp_path: pathlib.Path) -> None:
    """g2：`notify_children_of_stop` 逐条拼正文 —— 两个子、两个角色，各念各的。"""
    ws, st, cond = _workspace(tmp_path)

    def _agent(role: str, detail: str) -> str:
        return cond._write_new_row({
            "role": role, "action": "run", "called_by": "M",
            "parent_task_id": None, "depth": 1, "input_key": f"t:{role}:{detail}",
            "status": "running", "outcome": None, "refusal_reason": None,
            "instance": "", "detail": detail, "error": None,
            "started_at": "2026-11-28T08:00:00+08:00", "ended_at": None,
            "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
            "kind": "", "expects": "", "item_state": "", "item_close": "",
            "seen_by": "", "seen_step": None, "keep_alive": False,
        }, note=f"test:agent:{role}")

    parent = _agent("M", "顶趟")
    kids = {"F": _agent("F", "F1"), "D": _agent("D", "D1")}
    with cond.store.tx("tasks", actor="conductor") as tx:
        for tid in kids.values():
            row = dict(tx.find("tasks", task_id=tid) or {})
            row["parent_task_id"] = parent
            row["depth"] = 2
            tx.upsert("tasks", S.Task(**{k: v for k, v in row.items()
                                         if k in S.Task.__dataclass_fields__}).to_dict())

    got = cond.notify_children_of_stop(parent, reason="stop", by="M")
    assert got["checked"] is True and len(got["notified"]) == 2, got
    rows = {str(r.get("parent_task_id")): dict(r) for r in st.rows("tasks")
            if str(r.get("kind") or "") == "notice"}
    for role, tid in kids.items():
        detail = str(rows[tid].get("detail") or "")
        assert f"沿边下发给 {role}" in detail, (role, detail)
        # 另一个角色的名字不许抢这个位子
        other = "D" if role == "F" else "F"
        assert f"沿边下发给 {other}" not in detail, (role, detail)


# ---------------------------------------------------------------- h —— 反真空


def test_h_putting_the_wrong_role_back_turns_g_red(tmp_path: pathlib.Path,
                                                   monkeypatch: Any) -> None:
    """h（反真空）：把抬头改回"发送者"那种错法 ⇒ g 的判据当场红。

    打桩的正是"修之前"的行为（`_emit_settlement` 把 `final` 逐字搬进收件人的板项，
    不换抬头）；只改这一处，g 的每一条都必须报出来。
    """
    assert _addressee_problems(tmp_path / "before", monkeypatch) == [], "先绿一次"
    real = AL.settlement_body_for_recipient

    def _wrong(final: Any, *, sender_role: str, to_role: str) -> str:
        # 修之前：正文就是发送者写的那一句，抬头上是发送者。
        return str(final or "").strip()

    monkeypatch.setattr(AL, "settlement_body_for_recipient", _wrong)
    try:
        problems = _addressee_problems(tmp_path / "after", monkeypatch)
        assert len(problems) == 2, problems            # A→F、F→D 两条都红
        assert any("A" in p and "F" in p for p in problems), problems
        assert any("F" in p and "D" in p for p in problems), problems
    finally:
        monkeypatch.setattr(AL, "settlement_body_for_recipient", real)

    # 装回去 ⇒ 又绿（红是打桩造成的，不是这条路本来就不通）
    assert _addressee_problems(tmp_path / "restored", monkeypatch) == []
