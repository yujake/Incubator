# -*- coding: utf-8 -*-
"""NAMEFIX-B1 ①：`out/steps/` 是步轨迹（一行一步），不是"最后一次步号"的指针文件。

## 事故（2026-11-22，draft/195 #41）

`conductor.stamp_step` 每一步都覆盖同一个 `<台账号>.json`，于是名字叫 `steps` 的目录里
每个文件只有 106 字节一行 `{"at","role","sid","step","task_id"}`：lp-ball-15 实测 42 个文件、
全是 1 行（全库 24 个工作区 744 个文件，大小 102–106 B，行数直方图 `{1: 744}`）。
"steps" 这个名字承诺的是轨迹，盘上给的是"最后一次步号"。

## 改法

写侧逐行追加到 `out/steps/<台账号>.jsonl`；读侧（`conductor.step_beats`）取最后一行，
并且照旧读旧的 `.json` 指针（老工作区里那些还在）——两代同在时取 `at` 更晚的那一条。

## 判据（正控 3 / 反真空 2 / 三态 1）

- 正控①：连走三步 ⇒ 一个 `.jsonl`、三行、步号 1/2/3（覆盖式写法只能留下 1 行 ⇒ 红）；
- 正控②：`step_beats` 读同一份盘 ⇒ `count==1`、那一步是第 3 步（读侧没被改坏）；
- 正控③：旧的 `<台账号>.json` 仍在盘上 ⇒ 照旧读得到（读侧兼容）；
- 反真空①：把旧的覆盖式指针塞回盘上 ⇒ 空指针文件的那条断言必须报出来（不是真空）；
- 反真空②：同一台账号两代同读时取更近的一步（不是按文件名后缀挑）；
- 三态：轨迹里出现坏行 ⇒ 取最后一条读得成的行，并把坏行记进 `problems`（不是整格丢成 0）。
"""
from __future__ import annotations

import json
import pathlib

from agentflow import conductor as COND


def _ws(tmp_path: pathlib.Path) -> pathlib.Path:
    ws = tmp_path / "ws"
    ws.mkdir()
    return ws


def _stamp(ws: pathlib.Path, *, tid: str = "t-000001", step: int,
           at: str = "") -> pathlib.Path:
    path, problem = COND.stamp_step(str(ws), task_id=tid, role="E", step=step,
                                    sid="fixture", at=at or f"2026-11-22T09:{step:02d}:00+08:00")
    assert problem == "", problem
    return pathlib.Path(path)


def _pointer_files(ws: pathlib.Path) -> list[pathlib.Path]:
    """旧的覆盖式指针（`<台账号>.json`）—— 这条判据要它一个都没有。"""
    folder = COND.steps_dir(ws)
    return sorted(folder.glob("*.json")) if folder.is_dir() else []


def _lines(path: pathlib.Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


# --------------------------------------------------------------- 正控


def test_every_step_is_one_line_not_one_overwritten_pointer(tmp_path: pathlib.Path) -> None:
    """正控①：连走三步 ⇒ 轨迹里有三行，步号 1/2/3（改前：一个 106 B 的文件、一行）。"""
    ws = _ws(tmp_path)
    for step in (1, 2, 3):
        _stamp(ws, step=step)
    path = COND.step_log_path(ws, "t-000001")
    assert path.is_file(), f"步轨迹不在改后的落点上：{path}"
    assert path.name == "t-000001.jsonl", path.name
    rows = _lines(path)
    assert [r["step"] for r in rows] == [1, 2, 3], rows
    assert _pointer_files(ws) == [], (
        "改后不许再产出 `<台账号>.json` 这种一次性指针："
        f"{[p.name for p in _pointer_files(ws)]}")


def test_the_stall_reading_still_gets_the_last_step(tmp_path: pathlib.Path) -> None:
    """正控②：轨迹长了，停滞读数仍拿到"最近一步"（读侧口径不变）。"""
    ws = _ws(tmp_path)
    _stamp(ws, step=1)
    _stamp(ws, step=2)
    _stamp(ws, step=3)
    beats = COND.step_beats(ws, now="2026-11-22T10:00:00+08:00")
    assert beats["checked"] is True, beats
    assert beats["count"] == 1, beats
    assert beats["by_task"]["t-000001"]["step"] == 3, beats["by_task"]
    assert beats["problems"] == [], beats["problems"]


def test_the_old_pointer_format_is_still_readable(tmp_path: pathlib.Path) -> None:
    """正控③：老工作区里的 `.json` 指针照旧读得到（改名不改读侧）。"""
    ws = _ws(tmp_path)
    folder = COND.steps_dir(ws)
    folder.mkdir(parents=True)
    (folder / "t-000009.json").write_text(json.dumps(
        {"task_id": "t-000009", "role": "D", "step": 11,
         "at": "2026-11-22T09:30:00+08:00", "sid": "old"}), encoding="utf-8")
    beats = COND.step_beats(ws, now="2026-11-22T10:00:00+08:00")
    assert beats["by_task"].get("t-000009", {}).get("step") == 11, beats
    assert beats["count"] == 1, beats


# --------------------------------------------------------------- 反真空


def test_the_pointer_predicate_would_catch_the_old_writer(tmp_path: pathlib.Path) -> None:
    """反真空①：把旧的覆盖式指针塞回盘上 ⇒ 正控① 的那条断言必须报出来。

    没有这一条的话，"`_pointer_files(ws) == []`"可能只是因为断言写错了变量而永远绿
    （本项目最忌的形态：看起来在检查，实际什么都没检查）。
    """
    ws = _ws(tmp_path)
    folder = COND.steps_dir(ws)
    folder.mkdir(parents=True)
    (folder / "t-000001.json").write_text(json.dumps(
        {"task_id": "t-000001", "role": "E", "step": 3,
         "at": "2026-11-22T09:03:00+08:00", "sid": "fixture"}), encoding="utf-8")
    assert _pointer_files(ws), "旧写法塞回来时这条断言必须报出来（否则正控①是真空的）"


def test_the_newer_of_the_two_generations_wins(tmp_path: pathlib.Path) -> None:
    """反真空②：同一台账号两代同读 ⇒ 取 `at` 更近的那一条，而不是按后缀挑。"""
    ws = _ws(tmp_path)
    _stamp(ws, step=5, at="2026-11-22T09:05:00+08:00")
    folder = COND.steps_dir(ws)
    (folder / "t-000001.json").write_text(json.dumps(
        {"task_id": "t-000001", "role": "E", "step": 9,
         "at": "2026-11-22T09:09:00+08:00", "sid": "legacy"}), encoding="utf-8")
    beats = COND.step_beats(ws, now="2026-11-22T10:00:00+08:00")
    assert beats["by_task"]["t-000001"]["step"] == 9, beats["by_task"]
    # 反过来：轨迹那一行更新 ⇒ 取轨迹那一行
    _stamp(ws, step=10, at="2026-11-22T09:10:00+08:00")
    again = COND.step_beats(ws, now="2026-11-22T10:00:00+08:00")
    assert again["by_task"]["t-000001"]["step"] == 10, again["by_task"]


# --------------------------------------------------------------- 三态


def test_a_torn_line_does_not_throw_the_whole_cell_away(tmp_path: pathlib.Path) -> None:
    """三态：轨迹里有一行坏 ⇒ 取最后一条读得成的行，并把坏行记进 `problems`。"""
    ws = _ws(tmp_path)
    _stamp(ws, step=1, at="2026-11-22T09:01:00+08:00")
    path = COND.step_log_path(ws, "t-000001")
    with path.open("ab") as fh:
        fh.write(b'{"task_id": "t-000001", "step": 2, "at": "2026-11-22')   # 撕裂的写
    beats = COND.step_beats(ws, now="2026-11-22T10:00:00+08:00")
    assert beats["by_task"]["t-000001"]["step"] == 1, beats["by_task"]
    assert any("t-000001.jsonl" in p for p in beats["problems"]), beats["problems"]
