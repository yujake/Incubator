# -*- coding: utf-8 -*-
"""判据：真机上"发生过的事"必须在错误读数里存在（2026-12-09 读数补口）。

六条判据对应六处修，每条都带反真空（把那一处判断摘掉 ⇒ 必红）：

| # | 修的地方 | 这一条钉什么 |
|---|---|---|
| ① | `_TOOL_REFUSAL_FAMILIES` | `table_field_projection`（`X 没有字段 [...]`）进 `param_invalid`，不再落兜底 |
| ② | `_refusal_codes` / `_controlled_refusal_shape` | 受控拒绝的五种码位（单数 / 列表 / `refused[0].code` / 字符串 / `refusal_reason`）都读得出码，原话进 detail |
| ③ | `out/secretary/refusals.jsonl` / `proposition_form.jsonl` / `run.log` | 三个源接上后条目增加；同一笔在会话与秘书台账各落一条只算一次 |
| ④ | `webui.readers._EVENT_FIELDS` | `agent_children` 的 `running/settled/wait_reason` 进事件行 |
| ⑤ | `errorstats` 名册写口 | 带 `renamed_to` 的撞名（就地更名、派活照常）不算错 |
| ⑥ | `_read_stop_history` | `cancelled` 的解释从 `runs/interrupts/interrupt-history.jsonl` 读得到 |

这些夹具全是真形状（逐条取自真机 `projects/my-research-1` 的会话与台账），不是
为通过判据编出来的形状；反真空那几半会把对应的那一处判断打桩掉，断言读数确实变红。
"""
from __future__ import annotations

import json
import pathlib

import pytest

from agentflow import errorstats as ES
from agentflow import sessions as SS
from agentflow.webui import readers as R


# ---------------------------------------------------------------- 夹具


def _events(root: pathlib.Path, rows: list[dict]) -> None:
    path = root / "data" / "events.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    for seq, row in enumerate(rows, 1):
        lines.append(json.dumps({
            "seq": seq, "ts": row.get("started_at") or "2026-12-09T08:00:00+08:00",
            "batch": f"b-{seq}", "op": "upsert", "table": "tasks", "row": row,
            "actor": "conductor", "note": "fixture",
        }, ensure_ascii=False))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def _task(task_id: str, role: str, *, outcome: str = "ok", kind: str = "",
          detail: str = "") -> dict:
    return {
        "task_id": task_id, "role": role, "action": "run", "called_by": "M",
        "parent_task_id": None, "depth": 1, "input_key": f"@{task_id}",
        "status": "done", "outcome": outcome, "refusal_reason": None,
        "instance": "", "detail": detail, "error": None,
        "started_at": "2026-12-09T08:00:00+08:00",
        "ended_at": "2026-12-09T08:00:01+08:00",
        "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
        "kind": kind, "expects": "", "item_state": "", "item_close": "",
        "seen_by": "", "seen_step": None, "keep_alive": False,
    }


def _sessions(root: pathlib.Path, records: list[dict]) -> None:
    path = root / "sessions" / "s1.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in records) + "\n",
                    encoding="utf-8", newline="\n")


def _jsonl(path: pathlib.Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
                    encoding="utf-8", newline="\n")


def _base(root: pathlib.Path) -> pathlib.Path:
    root.mkdir(parents=True, exist_ok=True)
    _events(root, [_task("t-000001", "B")])
    _sessions(root, [])
    return root


def _step(index: int, role: str, task_id: str, result: dict, *,
          ts: str = "2026-12-09T08:00:00+08:00") -> dict:
    return {"kind": "agent_step", "role": role, "task_id": task_id, "index": index,
            "ts": ts, "shape": "tool", "payload": {"name": "fixture"}, "result": result}


# ---------------------------------------------------------------- ① 未知字段投影


def test_a_projection_on_a_missing_column_lands_in_param_invalid(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """`statements 没有字段 ['grade']` ⇒ `param_invalid`，且不在 `unclassified` 里。

    真机 97 条一直落兜底：族表里没有 `没有字段` 这一条 needle，码表里也没登记。
    """
    root = _base(tmp_path / "ws")
    _sessions(root, [_step(0, "B", "t-000001", {
        "ok": False,
        "error": "statements 没有字段 ['grade']；可投影的字段：['stmt_id', 'label']"})])
    stats = ES.error_action_stats(root)
    assert stats.count("B", "param_invalid") == 1, stats.by_role
    assert stats.total == 1
    assert stats.sources["unclassified"]["tool"] == 0, stats.sources["unclassified"]

    # 反真空：把这条 needle 与码表里那一行一起摘掉 ⇒ 同一条落 `tool_refused_other`。
    monkeypatch.setattr(
        ES, "_TOOL_REFUSAL_FAMILIES",
        tuple((cat, needles) for cat, needles in ES._TOOL_REFUSAL_FAMILIES
              if "没有字段" not in needles))
    monkeypatch.setattr(ES, "_MATCH_ORDER",
                        tuple(row for row in ES._MATCH_ORDER if row[0] != "没有字段"))
    bare = ES.error_action_stats(root)
    assert bare.count("B", "param_invalid") == 0, bare.by_role
    assert bare.count("B", "tool_refused_other") == 1, bare.by_role


# ---------------------------------------------------------------- ② 三种码位


def test_all_three_refusal_key_shapes_keep_their_code_and_text(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """`refusal_code` / `refusal_codes` / `refused[0].code` 都读得出码与原话。

    真机 56 条受控拒绝只写了后两种（`refusal_codes` 列表 / `refused[0].code`），
    改前形状判定只认单数键，于是它们一条都进不了表。
    """
    root = _base(tmp_path / "ws")
    _sessions(root, [
        # 单数键（老的、登记过的码 ⇒ 仍落 tool_refused_controlled）
        _step(0, "B", "t-000001", {"ok": True,
                                   "data": {"state": "refused",
                                            "refusal_code": "not_yours",
                                            "reason": "别人的板项"}}),
        # 列表键（真机 `conductor.ack` 的形状）
        _step(1, "B", "t-000001", {"ok": True,
                                   "data": {"refusal_codes": ["obligation_needs_evidence"],
                                            "reason": "义务缺证据"}}),
        # 列表里的 dict（真机 `conductor.void_items` 的形状）
        _step(2, "B", "t-000001", {"ok": True,
                                   "data": {"refused": [
                                       {"code": "work_void_needs_evidence",
                                        "why": "缺「档」：要交付的活只许按三档撤"}]}}),
    ])
    stats = ES.error_action_stats(root)
    assert stats.count("B", "tool_refused_controlled") == 1, stats.by_role
    assert stats.count("B", "controlled_refusal") == 2, stats.by_role
    assert stats.sources["unclassified"]["tool"] == 0, stats.sources["unclassified"]
    # 原话保留：样本的 detail 不再是空串（改前 5 条受控拒绝的 code/detail 全空）。
    details = [s["detail"] for s in stats.samples.get("controlled_refusal") or []]
    assert any("义务缺证据" in d for d in details), details
    assert any("缺「档」" in d for d in details), details

    # 反真空：把码位读取退回"只认单数键" ⇒ 后两种形状一条都数不到。
    monkeypatch.setattr(ES, "_refusal_codes",
                        lambda data: (str(data.get("refusal_code") or ""),)
                        if data.get("refusal_code") else ())
    bare = ES.error_action_stats(root)
    assert bare.count("B", "controlled_refusal") == 0, bare.by_role
    assert bare.total == 1, bare.by_role


# ---------------------------------------------------------------- ③ 三个源 + 去重


def test_the_three_sources_are_connected_and_the_same_event_counts_once(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """秘书台账 / 命题形态 / `run.log` 都接上；会话与秘书台账里的同一笔只算一次。"""
    root = _base(tmp_path / "ws")
    # 会话侧：一次 `own.register_statement` 的受控拒（真机形状：data.refusal_reason）
    _sessions(root, [_step(0, "B", "t-000001", {
        "ok": False,
        "data": {"kind": "proof_same_kind",
                 "reason": "这一份证明与 stmt:000075 的第 1 条路径同种",
                 "refusal_reason": "proof_same_kind"}},
        ts="2026-12-09T08:00:00+08:00")])
    # 秘书台账：同一笔（晚 1 秒）+ 另一笔不同任务
    _jsonl(root / "out" / "secretary" / "refusals.jsonl", [
        {"at": "2026-12-09T08:00:01+08:00", "kind": "proof_same_kind",
         "role": "B", "task_id": "t-000001", "where": "secretary.record_statement",
         "why": "同一套证法在册已经有一份"},
        {"at": "2026-12-09T08:10:00+08:00", "kind": "proof_text_needs_a_manuscript_sign",
         "role": "B", "task_id": "t-000001", "where": "secretary.record_statement",
         "why": "这一份正文一次都没有被 V 签过"},
    ])
    # 命题形态台账：一次形态拒收
    _jsonl(root / "out" / "secretary" / "proposition_form.jsonl", [
        {"at": "2026-12-09T08:20:00+08:00", "refused": "proposition_form_refused",
         "role": "E", "task_id": "t-000001", "kind": "example",
         "reason": "形态不合规：不是以「若…则…」连接前提与结论"},
    ])
    # run.log：落盘失败
    (root / "run.log").write_text(
        "[store 错误] 原子替换失败（重试 6 次后仍失败）：tasks.json.tmp -> tasks.json\n",
        encoding="utf-8", newline="\n")

    stats = ES.error_action_stats(root)
    # 会话 1 + 另一笔秘书 1 + 命题 1 = 3；同一笔（08:00:00 / 08:00:01）只算一次。
    assert stats.count("B", "controlled_refusal") == 2, stats.by_role
    assert stats.count("E", "controlled_refusal") == 1, stats.by_role
    assert stats.total == 3, stats.by_role
    assert stats.system["store_error"] == 1, stats.system
    assert stats.sources["run_log"]["store_errors"] == 1

    # 反真空 1：把跨源去重摘掉 ⇒ 同一笔被数两次（4 条）。
    monkeypatch.setattr(ES, "_same_refusal_event", lambda *a, **k: False)
    doubled = ES.error_action_stats(root)
    assert doubled.total == 4, doubled.by_role

    # 反真空 2：不读那三个源 ⇒ 条目数掉回 1（只剩会话侧那一条）。
    monkeypatch.setattr(ES, "_read_aux", lambda _root: {})
    bare = ES.error_action_stats(root)
    assert bare.total == 1, bare.by_role
    assert bare.system.get("store_error", 0) == 0, bare.system


# ---------------------------------------------------------------- ④ 事件白名单


def test_agent_children_concurrency_readings_reach_the_event_row(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """`agent_children` 顶层的 `running/settled/wait_reason` 必须出现在事件行里。

    真机 1140 条这一族事件没有 `payload` 副本，白名单不放行 ⇒ 页面上只剩
    `kind/ts/role`（R7 的第 2 种：记了但没被放行）。
    """
    root = tmp_path / "ws"
    root.mkdir()
    SS.append(root, {"kind": "agent_children", "role": "M",
                     "running": ["t-000002"], "settled": ["t-000001"],
                     "wait_reason": "slice"}, sid="s1")
    rows = R.run_events(root, "s1")["events"]
    assert rows[0]["running"] == ["t-000002"], rows[0]
    assert rows[0]["settled"] == ["t-000001"], rows[0]
    assert rows[0]["wait_reason"] == "slice", rows[0]
    # 声明面也要有这三格（读出来的键必须是 `EventRow` 声明过的子集）。
    assert {"running", "settled", "wait_reason"} <= set(R.ts_fields()["EventRow"])

    # 反真空：把白名单退回改前那 9 个键 ⇒ 三个读数全部消失。
    monkeypatch.setattr(R, "_EVENT_FIELDS", tuple(
        (key, ts) for key, ts in R._EVENT_FIELDS
        if key not in ("running", "settled", "wait_reason")))
    bare = R.run_events(root, "s1")["events"][0]
    assert set(bare) == {"index", "kind", "ts", "role"}, bare


# ---------------------------------------------------------------- ⑤ 更名自愈


def test_a_self_healed_rename_is_not_an_error(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """撞名就地更名（`renamed_to` 非空）⇒ 派活照常成立，不计 `roster_write_refused`。"""
    root = _base(tmp_path / "ws")
    _jsonl(root / "out" / "roster" / "refusals" / "t-000001.jsonl", [
        {"owner": "t-000001", "seq": 1, "refusal_code": "name_taken",
         "renamed_to": "V6", "problem": "名字被占",
         "at": "2026-12-09T08:00:00+08:00"},
        {"owner": "t-000001", "seq": 2, "refusal_code": "name_taken",
         "problem": "名字被占（没有就地更名）",
         "at": "2026-12-09T08:00:01+08:00"},
    ])
    stats = ES.error_action_stats(root)
    # 第一条带 renamed_to ⇒ 自愈成功，进过程读数；第二条才是真拒。
    assert stats.count("B", "roster_write_refused") == 1, stats.by_role
    assert stats.process_count("B", "roster_repaired") == 1, stats.process
    assert stats.sources["roster_refusals"]["renamed"] == 1

    # 反真空：把 `renamed_to` 那一支摘掉 ⇒ 两条都记成错误。
    _jsonl(root / "out" / "roster" / "refusals" / "t-000001.jsonl", [
        {"owner": "t-000001", "seq": 1, "refusal_code": "name_taken",
         "problem": "名字被占", "at": "2026-12-09T08:00:00+08:00"},
    ])
    bare = ES.error_action_stats(root)
    assert bare.count("B", "roster_write_refused") == 1, bare.by_role
    assert bare.process_count("B", "roster_repaired") == 0, bare.process


# ---------------------------------------------------------------- ⑥ 父叫停的解释


def test_a_cancelled_task_is_explained_by_the_interrupt_history(
        tmp_path: pathlib.Path) -> None:
    """`cancelled` 的解释在 `runs/interrupts/interrupt-history.jsonl`，不在（不存在的）
    `runs/stop-history.jsonl`。
    """
    root = _base(tmp_path / "ws")
    _events(root, [_task("t-000156", "E", outcome="cancelled", detail="执行完成")])
    _jsonl(root / "runs" / "interrupts" / "interrupt-history.jsonl", [
        {"at": "2026-12-09T03:42:33+08:00", "level": "interrupted_by_parent",
         "target_task_id": "t-000156", "by": "D", "by_task_id": "t-000154"},
    ])
    stats = ES.error_action_stats(root)
    assert stats.sources["events"].get("cancelled_unexplained") is None, stats.sources["events"]
    assert stats.process_count("E", "task_stopped") == 1, stats.process
    detail = (stats.samples.get("task_stopped") or [{}])[0].get("detail", "")
    assert "被父叫停" in detail and "D" in detail, detail

    # 反真空：把这行解释删掉 ⇒ 同一行变 `cancelled_unexplained=1`、task_stopped=0。
    _jsonl(root / "runs" / "interrupts" / "interrupt-history.jsonl", [])
    bare = ES.error_action_stats(root)
    assert bare.sources["events"]["cancelled_unexplained"] == 1, bare.sources["events"]
    assert bare.process_count("E", "task_stopped") == 0, bare.process
