# -*- coding: utf-8 -*-
"""收工门交付那一格（`delivery`）：没有交付 = fail，没查成 = unknown/na。

## 这一份钉的是什么（2026-11-30，align-m-delivery 之后）

改前这一格叫 `report_shape`，钉的是"M 每趟写一份报告"：存在性 = fail、形状 = 读数。
那个约定作废了 —— M 向用户交付的第一类载体是这一趟的 `final`（收工事件
`agent_run_end`，收件人 / 投递 / 已读三格与"向上交付记录"同一处合成），交付本体仍用
既有落点（`documents` 行 / `out/package/main.tex`+`main.pdf`）。于是"没交"的判据从
"文件不在盘上"变成"两样都没有"：

| 现场 | 状态 |
|---|---|
| 有会话记录、M 也交过（有 `final` 或本体在） | `pass`（读数给 `to` / `delivered` / `read` / `bodies`） |
| 有会话记录，但既没有收工行、也没有一件本体 | `fail` + blocker `nothing_delivered` |
| 没有会话记录 ⇒ 三格没有读数；本体在盘上 ⇒ `pass` + warning（存量工作区不回退） |
| 没有会话记录、本体也没有 | `na`（没有可判对象，与 `user_pending` 同口径） |
| 没有会话身份（`sid=NO_SESSION`）/ 会话读不成 | `unknown`（没查成，不是 pass） |

## 判据（每条都能造红，也有反真空）

| # | 判据 | 造的是什么现场 |
|---|---|---|
| f | 有会话、无收工行、无本体 ⇒ `fail` + `nothing_delivered` | 这一趟什么都没交 |
| g | 没有会话身份 ⇒ `unknown`（负控：不许变成 fail） | 装配期没注入 sid |
| h | 反真空：把 `_delivery_bodies` 打桩成"逐档为空" ⇒ f 的 fail 仍在（本体判据真的在起作用）；反过来把本体补上 ⇒ pass | `monkeypatch.setattr` |
| i | 反真空：把收工行摘掉（现存会话）⇒ `to` 为空（不编一个收件人） | 删掉那条 `agent_run_end` |

夹具与 `tests/test_closing_gate.py` 同一份（`_good`）；所有工作区都在 `tmp_path` 下，
不碰 `projects/`。
"""
from __future__ import annotations

import pathlib

import pytest

from agentflow import closing as CL
from agentflow import sessions as SS
from agentflow import userio as U
from agentflow.store import Store

from test_closing_gate import _good


def _gate(store, report: pathlib.Path | None, *, project_dir: pathlib.Path | None = None,
          sid: object = None):
    return CL.check_closing(
        store,
        project_dir=str(project_dir if project_dir is not None else store.root),
        report_path=str(report) if report is not None else "",
        sid=sid, checks=("delivery",))


def _bare(tmp_path: pathlib.Path, name: str) -> Store:
    """一个空工作区 + 一段会话（有 `user_question`、没有 M 的收工行）。"""
    st = Store(tmp_path / name)
    st.init()
    outcome = U.ask_user(st.root, role="M", question="做什么？", timeout_sec=0.0, qid="q1")
    assert outcome.problem == "user_no_answer", outcome
    return st


# ============================================================ f) 没交 = fail

def test_nothing_delivered_is_a_failure_not_an_unknown(tmp_path: pathlib.Path) -> None:
    """f) 有会话、没有收工行、也没有一件本体 ⇒ `fail` + blocker。"""
    st = _bare(tmp_path, "bare")
    rep = _gate(st, None)
    assert rep.status["delivery"] == "fail", rep.to_dict()
    assert [f.code for f in rep.blockers] == ["nothing_delivered"], rep.to_dict()
    assert rep.readings["delivery"]["has_body"] is False, rep.readings["delivery"]


# ============================================================ g) 没给身份 = unknown

def test_no_session_identity_is_unknown_not_fail(tmp_path: pathlib.Path) -> None:
    """g) 负控：没有会话身份 ⇒ `unknown`（不是"没交"）。"""
    st, report = _good(tmp_path)
    rep = _gate(st, report, sid=CL.NO_SESSION)
    assert rep.status["delivery"] == "unknown", rep.to_dict()
    assert [f.code for f in rep.findings if f.check == "delivery"] == [
        "no_session_identity"], rep.to_dict()
    assert rep.blockers == [], rep.to_dict()


# ============================================================ h) 本体判据真的在起作用

def test_the_body_reading_is_what_turns_the_cell_green(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """h) 反真空两半：把本体逐档清空 ⇒ fail；补上本体 ⇒ pass。

    打桩的是 `closing._delivery_bodies`（交付本体的唯一读口）：打空 ⇒ 这一格必须红；
    还原 ⇒ 必须绿。这一条防的是"本体那一半被静默跳过、只要会话里有收工行就绿"。
    """
    st = _bare(tmp_path, "bare2")
    rep = _gate(st, None)
    assert rep.status["delivery"] == "fail", rep.to_dict()

    monkeypatch.setattr(CL, "_delivery_bodies",
                        lambda store, project_dir, report_path: {
                            "documents": {"checked": True, "rows": 1},
                            "optional_report": {"given": False, "path": "", "chars": 0}})
    rep2 = _gate(st, None)
    assert rep2.status["delivery"] == "pass", rep2.to_dict()
    assert rep2.readings["delivery"]["bodies"]["documents"]["rows"] == 1


# ============================================================ i) 收件人不编

def test_without_the_closing_row_the_recipient_stays_empty(tmp_path: pathlib.Path) -> None:
    """i) 没有收工行 ⇒ `to` / `delivered` / `read` 三格如实为空，不编一个"用户"。

    存量工作区里有本体但没有会话记录时，这一格仍按本体 `pass`（不回退），而三格留空 ——
    "没有记录"与"交付过"不是同一件事。
    """
    st, report = _good(tmp_path)
    rep = _gate(st, report)
    rd = rep.readings["delivery"]
    assert rep.status["delivery"] == "pass", rep.to_dict()
    assert rd["record"] == {} and rd["to"] == "", rd
    assert rd["delivered"] is False and rd["read"] == "unknown", rd
    assert any(f.code == "no_delivery_record" for f in rep.findings), \
        [f.to_dict() for f in rep.findings]

    # 补一条收工行（与 `agent_loop` 写侧同一格）⇒ 收件人真的从事件里读出来。
    SS.append(st.root, {"kind": "agent_run_end", "role": "M", "task_id": "t-000001",
                        "final": "交差了", "to": U.USER}, sid=None)
    rep2 = _gate(st, report)
    rd2 = rep2.readings["delivery"]
    assert rd2["to"] == U.USER and rd2["to_source"] == "event", rd2
    assert rd2["delivered"] is True and rd2["delivered_at"], rd2
