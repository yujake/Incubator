# -*- coding: utf-8 -*-
"""读数审计 ①-错误 + ③-2：`/api/errors` 与 `ErrorStats.as_dict()` 必须同键。

## 现场

`errorstats.ErrorStats.as_dict()` 有 `process` / `process_by_role`（过程读数：拆步 /
转交办成 / 内容质量），而 `readouts.errors_readout` 的 `data` 整组漏掉它们，
`_TS_TYPES` 的 `ErrorStatsData` 也没声明。⇒ CLI `stats errors --json` 与 `/api/errors`
不是同一份面："按角色的过程读数"在网页上不存在，而两份漂了不会有任何东西报错。

同一类漏法还有第二处（2026-12-11，读数审计 ③-2）：`as_dict()` 的 `spans`
（每类的首条 / 末条 / 本趟几条 / 更早几条 / 没记时间几条）也没进 `data`，页面那一栏
「时间」只能读空。`as_dict()` 里 errorstats 那一层的三态三格（`checked` / `state` /
`reason`）同样没声明。

## 改后

`data` 逐字搬 `stats.process_categories()` / `stats.process` / `stats.spans` 与
errorstats 自己的三态；`ErrorStatsData` 声明这些格。口径仍只有 `errorstats` 一处
—— 本层不另算。总判据是「写侧键集 ⊆ 读侧声明」：`as_dict()` 写出的每一个键，
`_TS_TYPES` 的 `ErrorStatsData` 都必须声明（否则页面读不到）。

## 成对

正控：给一份带过程读数 / 时间读数的 `ErrorStats` ⇒ `data` 与 `as_dict()` 逐字同值。
反真空：两组读数为空时那几格是空字典（键必须在，不是"没有这一组"）——
若有人删掉接线，正控与反真空都拿不到键。
"""
from __future__ import annotations

import pathlib

from agentflow import errorstats as ES
from agentflow import readouts as RO
from agentflow.webui import readers as R

TS = "2026-12-11T00:00:00+08:00"


def _stats(process: dict, spans: dict | None = None) -> ES.ErrorStats:
    return ES.ErrorStats(process={role: dict(cells) for role, cells in process.items()},
                         spans={k: dict(v) for k, v in (spans or {}).items()},
                         checked=True, run_boundary=TS)


def _face(tmp_path: pathlib.Path, process: dict,
          spans: dict | None = None) -> dict:
    root = tmp_path / "ws"
    root.mkdir()
    stats = _stats(process, spans)
    real = RO.ES.error_action_stats
    RO.ES.error_action_stats = lambda _target: stats
    try:
        return RO.errors_readout(root)
    finally:
        RO.ES.error_action_stats = real


# ====================================================================== 正控
def test_process_readings_reach_the_api_face(tmp_path: pathlib.Path) -> None:
    """正控：过程读数逐字进 `data`，与 `as_dict()` 同键同值。"""
    face = _face(tmp_path, {"M": {"steps_split": 2}})
    data = face["data"]
    assert data["process"] == {"steps_split": 2}, data.get("process")
    assert data["process_by_role"] == {"M": {"steps_split": 2}}, data.get("process_by_role")
    stats = _stats({"M": {"steps_split": 2}})
    as_dict = stats.as_dict()
    for key in ("process", "process_by_role"):
        assert key in data and key in as_dict, (key, sorted(data), sorted(as_dict))
        assert data[key] == as_dict[key], (key, data[key], as_dict[key])


# ====================================================================== 反真空
def test_an_empty_process_group_is_still_declared(tmp_path: pathlib.Path) -> None:
    """反真空：过程读数为 0 条时两格必须在（空字典，不是"没有这一组"）。"""
    data = _face(tmp_path, {})["data"]
    assert data["process"] == {}, data
    assert data["process_by_role"] == {}, data


def test_the_ts_declaration_has_the_two_keys() -> None:
    """`ErrorStatsData` 声明这两格（否则生成物里没有，前端读不到）。"""
    decls = {name: dict(fields) for name, _source, fields in R._TS_TYPES}
    fields = decls["ErrorStatsData"]
    assert fields.get("process") == "Record<string, number>", fields
    assert fields.get("process_by_role") == "Record<string, Record<string, number>>", fields


# ====================================================================== ③-2 spans
def test_span_readings_reach_the_api_face(tmp_path: pathlib.Path) -> None:
    """正控：`as_dict()` 的时间读数逐字进 `data`（页面那一栏才有东西可读）。"""
    spans = {"tool_refused_controlled": {
        "first": "2026-12-11T00:01:00+08:00", "last": "2026-12-11T00:02:00+08:00",
        "this_run": 2, "earlier": 1, "no_ts": 0}}
    data = _face(tmp_path, {}, spans=spans)["data"]
    stats = _stats({}, spans)
    assert data["spans"] == stats.as_dict()["spans"], data.get("spans")
    assert data["spans"]["tool_refused_controlled"]["this_run"] == 2, data["spans"]


def test_an_empty_spans_group_is_still_declared(tmp_path: pathlib.Path) -> None:
    """反真空：时间读数为空时 `spans` 是空字典（键必须在，不是"没有这一组"）。"""
    data = _face(tmp_path, {})["data"]
    assert data["spans"] == {}, data.get("spans")


def test_the_ts_declaration_has_the_span_key() -> None:
    """`ErrorStatsData` 声明 `spans`（五格逐字是 `errorstats._span` 写的那些）。"""
    decls = {name: dict(fields) for name, _source, fields in R._TS_TYPES}
    fields = decls["ErrorStatsData"]
    span_type = fields.get("spans", "")
    for part in ("first: string", "last: string", "this_run: number",
                 "earlier: number", "no_ts: number"):
        assert part in span_type, (part, span_type)


def test_every_key_as_dict_writes_is_declared() -> None:
    """判据：写侧键集 ⊆ 读侧声明（`ErrorStats.as_dict()` 的每一格都有人声明）。

    这条是这一节的总判据：`as_dict()` 是 CLI `stats errors --json` 的写侧，`_TS_TYPES`
    的 `ErrorStatsData` 是 `/api/errors` 的读侧声明。写侧有、读侧没声明的键，页面就
    读不到（`spans` 就是这么漏的）；反过来多声明几格不算漂移，但这一条不替它担保。
    """
    decls = {name: dict(fields) for name, _source, fields in R._TS_TYPES}
    written = set(ES.ErrorStats().as_dict())
    declared = set(decls["ErrorStatsData"])
    assert written <= declared, f"写侧有、读侧没声明：{sorted(written - declared)}"
    # 反真空：这一条不是"两边都空"也能绿 —— 那几格必须真的在。
    assert {"spans", "checked", "state", "reason"} <= declared, sorted(declared)
