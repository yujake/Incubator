# -*- coding: utf-8 -*-
"""判据（2026-12-11，业主口径）：义务表的实例身份用实例级绝对编码，不用任务号。

## 现场（`projects/my-research-1`，2026-12-11 19:46 取数）

表里「父台账号」一列印的是 `t-000002` 这种任务号：它是 `parent_task_id`，也就是
「哪一趟动作」。同一个实例再起一趟就换一个号（`lp-ball-6` 的 `t-000064` 与
`t-000021` 是同一名册项 B1 的两次 bind），拿它当身份会让「这是谁」与「这是哪一趟」
混成一格。「收件实例」一列印的是 `D-upper` / `B-num46` / `D1` 这类地址，同名不同
父还会重名（`my-research-2` 的 `D1` 在两个父名下各一个）。

## 判据（成对）

| # | 判据 | 反真空 |
|---|---|---|
| ① | 有父的行：`parent_code` = 父那一行的名册项出生号，且不等于那次 bind 的任务号 | ③ |
| ② | 无父的行：`parent_kind="framework"` + `parent_why` 说「框架开项」，不印「没有父」 | ②b（有父的行不许落 framework） |
| ③ | 把出生号换回任务号 ⇒ ① 的读数当场变（`parent_code == 任务号`） | —— |
| ④ | 名册名重名 ⇒ `recipient_code` 空 + 理由点名重名，不猜一个 | —— |

边界：全部 tmp 工作区、零真实模型调用、不碰 `projects/`。
"""
from __future__ import annotations

import json
import pathlib

import pytest

from agentflow import obligations as OBL
from agentflow import store as ST
from agentflow.conductor import Conductor
from agentflow.tools.conductor_tools import conductor_for
from agentflow.webui import readers as RD

TS = "2026-12-10T10:00:00+08:00"
SHA = "a" * 64


def _row(task_id: str, role: str, *, parent: str | None = None, instance: str = "",
         status: str = "done", kind: str = "", key: str = "") -> dict:
    """一行台账的完整形状（`task_id` 必须是第一个键，`_write_new_row` 会覆盖它）。"""
    return {"task_id": task_id, "role": role, "action": "", "called_by": "M",
            "parent_task_id": parent, "depth": 1 if parent is None else 2,
            "input_key": key, "status": status,
            "outcome": "ok" if status == "done" else None,
            "refusal_reason": None, "instance": instance, "detail": "夹具",
            "error": None, "started_at": TS,
            "ended_at": TS if status == "done" else None,
            "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
            "kind": kind, "expects": "work" if kind else "",
            "item_state": "queued" if kind else "", "item_close": "",
            "seen_by": "", "seen_step": None, "keep_alive": False}


def _roster(root: pathlib.Path, owner: str, items: list[tuple[str, str]]) -> None:
    """写一份最小心名册：`items` 是 `[(名册名, 出生号)]`；对照表再补两条 bind。"""
    d = root / "out" / "roster"
    d.mkdir(parents=True, exist_ok=True)
    lines = [{"kind": "add", "name": name, "task_id": code,
              "first_task_id": code, "owner": owner, "role": "B"}
             for name, code in items]
    (d / f"{owner}.jsonl").write_text(
        "\n".join(json.dumps(one, ensure_ascii=False) for one in lines) + "\n",
        encoding="utf-8", newline="\n")


def _bind(root: pathlib.Path, owner: str, name: str, task_id: str) -> None:
    path = root / "out" / "roster" / f"{owner}-index.jsonl"
    with path.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps({"kind": "bind", "name": name, "task_id": task_id,
                             "owner": owner, "role": "B"}, ensure_ascii=False) + "\n")


def _ws(tmp_path: pathlib.Path) -> tuple[ST.Store, str, str]:
    """一个名册项 B1 的两次 bind（第二次是 later run，出生号仍是第一次）。"""
    st = ST.Store(tmp_path / "ws")
    st.init()
    cond = conductor_for(st)
    first = Conductor._write_new_row(
        cond, _row("", "B", parent="t-root", instance="B1"), note="fixture:b1")
    later = Conductor._write_new_row(
        cond, _row("", "B", parent="t-root", instance="B1", status="running"),
        note="fixture:b1-later")
    _roster(st.root, "t-root", [("B1", first)])
    _bind(st.root, "t-root", "B1", first)
    _bind(st.root, "t-root", "B1", later)
    return st, first, later


def _open(cond, *, key: str, parent: str | None, instance: str = "", summary: str) -> str:
    return cond.open_item(
        kind="notice", role="B", expects="work", action="notice", summary=summary,
        parent_task_id=parent, depth=1 if parent is None else 3,
        input_key=OBL.register_key(key, SHA), recipient_instance=instance)


def _row_of(face: dict, task_id: str) -> dict:
    return next(one for one in face["rows"] if one["task_id"] == task_id)


# ============================================================ ① 有父 ⇒ 出生号
def test_a_parent_row_shows_the_parent_birth_code_not_the_run_task_id(
        tmp_path: pathlib.Path) -> None:
    """正控：父行是 B1 的第二次 bind（`later`）⇒ 显示它的出生号 `first`。"""
    st, first, later = _ws(tmp_path)
    cond = conductor_for(st)
    task_id = _open(cond, key="000001", parent=later, summary="父行是 B1 的第二次 bind")
    face = RD.obligations_face(st.root)
    row = _row_of(face, task_id)
    assert row["parent_task_id"] == later, row          # 盘上原值照留（data-* 取样用）
    assert row["parent_kind"] == "instance", row
    assert row["parent_code"] == first, row
    assert row["parent_code"] != later, (
        "父台账号仍印任务号 ⇒ 这一格拿「哪一趟动作」冒充了「这是谁」")
    assert row["parent_code_name"] == "B1", row
    assert row["recipient_code"] == first, row
    assert row["recipient_code_name"] == "B1", row
    assert row["recipient_instance"] == "", row        # 原地址那一格没被改写


# ============================================================ ② 无父 ⇒ 框架开项
def test_a_framework_opened_row_says_framework_not_no_parent(
        tmp_path: pathlib.Path) -> None:
    """正控：无父行印「框架开项」这一档，并给出是哪种形态（不笼统写没有父）。"""
    st, first, later = _ws(tmp_path)
    cond = conductor_for(st)
    task_id = _open(cond, key="000002", parent=None, instance="B1",
                    summary="只记实例地址")
    face = RD.obligations_face(st.root)
    row = _row_of(face, task_id)
    assert row["parent_task_id"] == "", row
    assert row["parent_kind"] == "framework", row
    assert row["parent_code"] == "", row
    assert face["framework_word"] in row["parent_why"], row
    assert "没有父" not in row["parent_why"], row
    assert row["recipient_code"] == first, row
    assert row["recipient_code_name"] == "B1", row
    assert row["recipient_code_source"] == "instance_label", row
    # ②b 反真空（另一侧）：有父的行不许落 framework —— 两档在同一个夹具里分得开。
    other = _open(cond, key="000003", parent=later, summary="有父")
    other_row = _row_of(RD.obligations_face(st.root), other)
    assert other_row["parent_kind"] == "instance", other_row


# ============================================================ ③ 反真空：换回任务号
def test_c_swapping_the_birth_code_for_the_task_id_reds_the_positive_control(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空：`_obligation_code_of_task` 退回「任务号就是码」⇒ ① 的断言必红。"""
    st, first, later = _ws(tmp_path)
    cond = conductor_for(st)
    task_id = _open(cond, key="000004", parent=later, summary="父行是 B1 的第二次 bind")

    monkeypatch.setattr(RD, "_obligation_code_of_task",
                        lambda task_id, roster, by_id: str(task_id))
    row = _row_of(RD.obligations_face(st.root), task_id)
    assert row["parent_code"] == later, row
    assert row["parent_code"] != first, (
        "反真空失效：把出生号换回任务号之后 ① 仍然绿 ⇒ ① 量的不是那一格")


# ============================================================ ④ 重名 ⇒ 判不了
def test_d_an_ambiguous_roster_name_is_unresolved_instead_of_guessed(
        tmp_path: pathlib.Path) -> None:
    """重名（两个父下各一个 D1）⇒ 收件实例码留空并点名重名，不拿先读到的顶。"""
    st = ST.Store(tmp_path / "ws2")
    st.init()
    cond = conductor_for(st)
    one = Conductor._write_new_row(
        cond, _row("", "B", parent="t-root", instance="D-upper"), note="fixture:d1")
    two = Conductor._write_new_row(
        cond, _row("", "B", parent="t-root2", instance="D-lower"), note="fixture:d1b")
    _roster(st.root, "t-root", [("D1", one)])
    _roster(st.root, "t-root2", [("D1", two)])
    # 板项只记名册名 D1，而台账里没有任何一行的 instance 是 D1（bind 标签换过）
    task_id = _open(cond, key="000005", parent=None, instance="D1", summary="只记名册名")
    row = _row_of(RD.obligations_face(st.root), task_id)
    assert row["recipient_code"] == "", row
    assert "重名" in row["recipient_code_why"], row
    assert row["parent_kind"] == "framework", row
    assert "没有父" not in row["parent_why"], row
