# -*- coding: utf-8 -*-
"""WEBFIX2 · F7（板项收口）与 F9（撤销叫停）的判据。

这一份现在住在 `temp/webfix2/`，不在 `tests/`：两条端点的实现按 lead 的裁定
（并行写冲突裁决）落在 `webui/writes.py`，而那文件归 agent-13 —— 本 lane 只出
patch（`temp/webfix2/apply_ack_and_clear.py` + `PATCH-writes-ack-clear.diff`）。
patch 一落地，把本文件移进 `tests/` 即可（它只用产品的公开面，不依赖任何 temp 路径）。

跑法（打上 patch 的那棵树上）：

    python -m pytest temp\\webfix2\\test_webfix2_ack_and_clear.py -q

## 这一份守什么

| 判据 | 钉的是 | 改坏之后的样子 |
|---|---|---|
| a | 一条 `seen` 板项被 `/api/ack` 收到 `done`（`item_close=acked`、`seen_by` 还在、台账事件有 `ts`） | 用户在网页上收不了口（审计 F7：真机 6 条 notice 就这么积的） |
| b | a 的反面：状态机拒绝的那一档 ⇒ 409，行不动 | 端点自己判"能收"，把状态机绕过 |
| c | 同一道闸门：无 CSRF / 跨站 / 无 `confirm` / 空 `task_id` / 坏 `close` ⇒ 403 / 400 且零写入 | 网页上的"收口"变成一条不需要授权的写 |
| d | `/api/stop/clear` 真的把开关撤掉 ⇒ `read_stop` 为 None、`_stop_applies` 判"不停"；未撤时判"停"（正控） | 审计 F9：叫停后从网页再起一趟会被旧开关停掉（白起一趟） |
| e | 盘上本来没有开关 ⇒ 200 + `cleared=false`（"你要的状态已经成立" ≠ "撤掉了"） | 三态折平 |
| f | `/api/stop/clear` 也走同一道闸门（403 / 400）且开关还活着 | 撤销叫停成为免授权的写 |
"""
from __future__ import annotations

import http.client
import json
import pathlib
import threading
import urllib.parse
from contextlib import contextmanager
from typing import Any, Iterator

import pytest

from agentflow import agent_loop as AL
from agentflow import conductor as C
from agentflow import stopctl as SC
from agentflow import webui as W
from agentflow.store import Store
from agentflow.webui import sse

CSRF = "webfix2token00000001"
EVIL = "http://evil.example"


# ---------------------------------------------------------------- 夹具
def _workspace(tmp: pathlib.Path) -> pathlib.Path:
    """一份 `init` 过的工作区 + 一条终态的代理行（板项要有收件人）。"""
    root = tmp / "ws"
    root.mkdir()
    store = Store(root)
    store.init()
    with store.tx("tasks", actor="fixture", note="fixture:agent-row") as tx:
        from agentflow import schema as S

        now = S.now_iso()
        row = S.Task(task_id="t-000001", role="M", action="run", status="done",
                     outcome="ok", depth=1, kind="", started_at=now, ended_at=now,
                     detail="夹具：一条终态的代理行（板项要有收件人）")
        tx.upsert("tasks", row.to_dict(), note="fixture:agent-row")
    return root


def _board_item(root: pathlib.Path, *, input_key: str = "stop-notice@webfix2-probe",
                deliver: bool = True, expects: str = "ack") -> str:
    """开一条 `notice`/`expects=ack` 的板项；`deliver=True` 时再把它标成 `seen`。

    `input_key` 用 `stop-notice@` 前缀是刻意的：那一族在 `ACK_REQUIRED_ITEM_PREFIXES`
    里，所以 `mark_item_seen` 不会顺手把它收口（"读进提示词就算办完了"那一档不适用于它）。
    """
    cond = C.Conductor(Store(root))
    item = cond.open_item(kind="notice", role="M", expects=expects, action="web-ack",
                          summary="一条要被网页收口的板项", called_by="user",
                          parent_task_id="t-000001", depth=2, input_key=input_key)
    if deliver:
        state, why = cond.mark_item_seen(item, by_task_id="t-000001", step=1)
        assert state == "seen", (state, why)
    return item


def _row(root: pathlib.Path, task_id: str) -> dict[str, Any]:
    return next((dict(r) for r in Store(root).rows("tasks")
                 if str(r.get("task_id")) == task_id), {})


def _events_touching(root: pathlib.Path, needle: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    path = root / "data" / "events.jsonl"
    if not path.is_file():
        return out
    for line in path.read_text(encoding="utf-8").splitlines():
        if needle not in line:
            continue
        try:
            got = json.loads(line)
        except ValueError:
            continue
        if isinstance(got, dict) and str(got.get("table") or "tasks") == "tasks":
            out.append(got)
    return out


@contextmanager
def _server(root: pathlib.Path, *, allow_writes: bool = True) -> Iterator[str]:
    """起一台真服务（临时端口，写面开），返回 `host:port`。"""
    sse.reset_default_broadcaster(heartbeat_sec=30.0)
    srv = W.serve(root, host="127.0.0.1", port=0, csrf_token=CSRF,
                  allow_writes=allow_writes)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"{srv.server_address[0]}:{srv.server_address[1]}"
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=10.0)
        sse.close_all()


def _post(base: str, path: str, form: dict[str, str], *,
          csrf: str | None = CSRF, origin: str = "") -> tuple[int, dict[str, Any]]:
    """一次表单 POST：返回 `(状态码, 解出来的 JSON)`。"""
    headers = {"Content-Type": "application/x-www-form-urlencoded",
               "Accept": "application/json"}
    if csrf is not None:
        headers["X-CSRF-Token"] = csrf
    if origin:
        headers["Origin"] = origin
    conn = http.client.HTTPConnection(base, timeout=60)
    try:
        conn.request("POST", path, urllib.parse.urlencode(form), headers)
        resp = conn.getresponse()
        raw = resp.read().decode("utf-8", "replace")
        try:
            body = json.loads(raw)
        except ValueError:
            body = {"_raw": raw[:300]}
        return resp.status, body if isinstance(body, dict) else {"_list": body}
    finally:
        conn.close()


def _get(base: str, path: str) -> tuple[int, dict[str, Any]]:
    conn = http.client.HTTPConnection(base, timeout=60)
    try:
        conn.request("GET", path, headers={"Accept": "application/json"})
        resp = conn.getresponse()
        raw = resp.read().decode("utf-8", "replace")
        try:
            body = json.loads(raw)
        except ValueError:
            body = {"_raw": raw[:300]}
        return resp.status, body if isinstance(body, dict) else {"_list": body}
    finally:
        conn.close()


# ====================================================================== F7 · a 正控
def test_a_delivered_board_item_is_closed_by_the_ack_endpoint(tmp_path: pathlib.Path) -> None:
    """a：`POST /api/ack` 把一条 `seen` 板项收到 `done`，三处落痕都在。

    改前读数（`temp/webfix2/before.txt` F7）：404 `unknown_endpoint`。
    """
    root = _workspace(tmp_path)
    item = _board_item(root)
    with _server(root) as base:
        code, body = _post(base, "/api/ack",
                           {"task_id": item, "close": "acked", "confirm": "1"})
    assert code == 200, (code, body)
    assert body["ok"] is True and body["tri"] == "computed", body
    row = _row(root, item)
    assert row["item_state"] == "done", row
    assert row["item_close"] == "acked", row
    # `seen_by` 是投递那一刻落的，收口不许把它抹掉（"谁读的"是这一行的一格事实）
    assert row["seen_by"] == "t-000001" and row["seen_step"] == 1, row
    # 台账事件带时刻（"谁在什么时候收口的"要能从事件流回答）
    ev = [e for e in _events_touching(root, item) if str(e.get("note") or "") == "item:done"]
    assert ev, [e.get("note") for e in _events_touching(root, item)]
    assert str(ev[-1].get("ts") or "") != "", ev[-1]
    # 审计台账留了一行（网页上每一次写都要在后端留痕）
    actions = (root / "web-actions.jsonl").read_text(encoding="utf-8").splitlines()
    rows = [json.loads(x) for x in actions if x.strip()]
    assert any(r.get("endpoint") == "/api/ack" and r.get("ok") is True for r in rows), rows[-3:]
    # 回执里那几格与盘上同一份
    assert body["extra"]["item_state"] == "done", body["extra"]
    assert body["extra"]["item_close"] == "acked", body["extra"]


# ====================================================================== F7 · b 反面
def test_the_state_machine_s_refusal_is_reported_as_409_and_changes_nothing(
        tmp_path: pathlib.Path) -> None:
    """b：状态机拒绝的那一档 ⇒ 409，而且行一个字节都不动。

    用真机现场那种 `block` 的 `expects=work` 项（`stopctl` 停下来时翻的）：迁移图里
    `block → done` 是 `back`（`conductor.py::ITEM_MOVES`），`completed` 也不能由收件人
    自报，所以 `close_item` 会拒。端点不许替它放行 —— 它只把状态机那句话转成回执。
    （2026-12-23：`expects=ack` 的 block 项改为可由收件人 ack 收口；这里改用 work 项守
    "状态机拒 ⇒ 409 且零写入"这条通用回执判据，判定见
    `test_block_work_item_closes_by_evidence_only.py`。）
    """
    root = _workspace(tmp_path)
    item = _board_item(root, input_key="delegation@webfix2-probe", expects="work")
    store = Store(root)
    with store.tx("tasks", actor="fixture", note="fixture:block") as tx:
        row = next(r for r in tx.rows("tasks") if r.get("task_id") == item)
        row["item_state"] = "block"
        tx.upsert("tasks", row, note="fixture:block")
    before = _row(root, item)
    with _server(root) as base:
        code, body = _post(base, "/api/ack",
                           {"task_id": item, "close": "completed", "confirm": "1"})
    assert code == 409, (code, body)
    assert body["ok"] is False and body["tri"] == "not_applicable", body
    assert "block" in body["reason"], body["reason"]
    assert _row(root, item) == before, "被拒的那一笔改了行"


# ====================================================================== F7 · c 闸门
def test_the_ack_endpoint_sits_behind_the_same_gate(tmp_path: pathlib.Path) -> None:
    """c：无 CSRF / 跨站来源 / 无 `confirm` / 空 `task_id` / 坏 `close` ⇒ 拒，且零写入。"""
    root = _workspace(tmp_path)
    item = _board_item(root)
    before = _row(root, item)
    with _server(root) as base:
        code, body = _post(base, "/api/ack", {"task_id": item, "confirm": "1"}, csrf=None)
        assert code == 403 and "CSRF" in body["reason"], (code, body)
        code, body = _post(base, "/api/ack", {"task_id": item, "confirm": "1"}, origin=EVIL)
        assert code == 403, (code, body)
        code, body = _post(base, "/api/ack", {"task_id": item})
        assert code == 400 and "confirm" in body["reason"], (code, body)
        code, body = _post(base, "/api/ack", {"task_id": "", "confirm": "1"})
        assert code == 400 and "task_id" in body["reason"], (code, body)
        code, body = _post(base, "/api/ack",
                           {"task_id": item, "close": "瞎写", "confirm": "1"})
        assert code == 400 and "close" in body["reason"], (code, body)
    assert _row(root, item) == before, "被拒的那几笔改了行"
    # 只读档（没开 --allow-writes）也要拒
    with _server(root, allow_writes=False) as base:
        code, body = _post(base, "/api/ack", {"task_id": item, "confirm": "1"})
        assert code == 403 and "写面没开" in body["reason"], (code, body)
    assert _row(root, item) == before


# ====================================================================== F9 · d 正控
def test_clearing_the_stop_switch_puts_the_next_run_out_of_its_way(tmp_path: pathlib.Path) -> None:
    """d：叫停 → 撤销 → 再起跑不被旧开关停；未撤销时仍被停（正控）。

    两半都用产品自己的判据：`stopctl.read_stop` 与 `agent_loop._stop_applies`
    （循环头读开关的就是它）。
    """
    root = _workspace(tmp_path)

    class _Stub:
        """只为了调真方法 `_stop_applies`：全工作区那一档不碰 conductor / 台账号。"""

        conductor = None
        my_task_id = ""
        stop_file = ""

        def _is_tree_root(self) -> bool:
            return True

    with _server(root) as base:
        code, body = _post(base, "/api/stop", {"reason": "webfix2", "confirm": "1"})
        assert code == 200, (code, body)
        live = _get(base, "/api/live")[1]
        assert live["switch_present"] is True, live.get("switch")
        payload = SC.read_stop(root)
        assert payload is not None
        # 正控：不撤的话，下一趟第一步就会被这把开关停掉
        assert AL.AgentLoop._stop_applies(_Stub(), payload)["stop"] is True  # noqa: SLF001

        code, body = _post(base, "/api/stop/clear", {"confirm": "1"})
        assert code == 200, (code, body)
        assert body["ok"] is True and body["extra"]["cleared"] is True, body
        assert body["extra"]["cleared_switch"]["by"] == "web", body["extra"]

    assert SC.read_stop(root) is None, "撤完之后盘上还有开关"
    assert AL.AgentLoop._stop_applies(_Stub(), None)["stop"] is False  # noqa: SLF001
    with _server(root) as base:
        live = _get(base, "/api/live")[1]
        assert live["switch_present"] is False, live.get("switch")


# ====================================================================== F9 · e 三态
def test_clearing_when_there_is_no_switch_says_so_instead_of_pretending(
        tmp_path: pathlib.Path) -> None:
    """e：盘上本来没有开关 ⇒ 200 + `cleared=false`（"已经成立" ≠ "撤掉了"）。"""
    root = _workspace(tmp_path)
    assert SC.read_stop(root) is None
    with _server(root) as base:
        code, body = _post(base, "/api/stop/clear", {"confirm": "1"})
    assert code == 200 and body["ok"] is True, (code, body)
    assert body["extra"]["cleared"] is False, body["extra"]
    assert body["extra"]["switch_present"] is False, body["extra"]
    assert "本来就没有" in body["reason"], body["reason"]


# ====================================================================== F9 · f 闸门
def test_the_clear_endpoint_sits_behind_the_same_gate(tmp_path: pathlib.Path) -> None:
    """f：无 CSRF / 跨站 / 无 `confirm` ⇒ 拒，且开关还活着。"""
    root = _workspace(tmp_path)
    with _server(root) as base:
        assert _post(base, "/api/stop", {"reason": "webfix2", "confirm": "1"})[0] == 200
        code, body = _post(base, "/api/stop/clear", {"confirm": "1"}, csrf=None)
        assert code == 403 and "CSRF" in body["reason"], (code, body)
        code, body = _post(base, "/api/stop/clear", {"confirm": "1"}, origin=EVIL)
        assert code == 403, (code, body)
        code, body = _post(base, "/api/stop/clear", {})
        assert code == 400 and "confirm" in body["reason"], (code, body)
        assert SC.read_stop(root) is not None, "被拒的那几笔把开关撤了"


# ====================================================================== F7 · 决策 9
def test_the_ack_endpoint_refuses_self_expire_and_points_to_void(
        tmp_path: pathlib.Path) -> None:
    """`/api/ack` 只认 acked/completed：expired 回 400、零写入；作废正路 `/api/void` 仍在。"""
    root = _workspace(tmp_path)
    item = _board_item(root)
    before = _row(root, item)
    with _server(root) as base:
        code, body = _post(base, "/api/ack",
                           {"task_id": item, "close": "expired", "confirm": "1"})
        assert code == 400, (code, body)
        assert "expired" in body["reason"] and "/api/void" in body["reason"], body
    assert _row(root, item) == before, "被拒的 expired 改了行"

    # 正路：作废走 /api/void（带 why 与六格留痕）。
    with _server(root) as base:
        code, body = _post(base, "/api/void",
                           {"task_id": item, "why": "不再需要：判据", "confirm": "1"})
        assert code == 200 and body["ok"] is True, (code, body)
    after = _row(root, item)
    assert after["item_state"] == "done" and after["item_close"] == "expired", after
    assert any(str(x).startswith("void-trace|") for x in (after.get("inputs") or [])), after
