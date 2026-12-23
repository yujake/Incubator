# -*- coding: utf-8 -*-
"""BOARDACK：停在 `item_state=block` 的板项，从网页上怎么收口（2026-11-21）。

## 现场（WEBFIX2 交回，R1 取证）

真机 `projects/lp-ball-15` 有 6 条 `notice` 板项停在 `item_state=block`：
`t-000055` / `t-000170` / `t-000175` / `t-000176` / `t-000178` / `t-000179`。它们都是
`stopctl.block_remaining_tasks` 在 `2026-11-21T17:00:04`（预算优雅停止）一次翻下的
（`data/events.jsonl` 的 seq 8058 / 8152 / 8157 / 8158 / 8160 / 8161）。网页上收不了口：

```text
`conductor.py::ITEM_MOVES[("block","done")] = back`  ⇒ `/api/ack` 只能回 409（对的）
"唤醒 ⇒ 再 ack"也不通：`wake_blocked` 直写把 `seen_by` 清空（conductor.py 的
  patch["seen_by"] = ""），于是 close_item 撞 A5 的空口 ack 闸回 `ack_unbacked`
```

（实测：在 `temp/boardack/ws_wake` 上真跑 `wake_blocked(["t-000055"], approve="yes",
dry_run=False)` ⇒ 行变 `item_state=queued`、`seen_by=""`；随后 `close_item` ⇒
`ack_unbacked`「还没有 seen（没被读进任何一步）就收到 ack」。）

## 定路：作废（`void_items(revoke=True)`），不是唤醒

六条逐条取证（同一份 `data/tasks.json`）：

| 项 | 收件人 | 等什么 | 收件人还在吗 |
|---|---|---|---|
| `t-000055` | `t-000047`（D，done） | D3 的 ack（它在 block 之前已读过，`seen_by=t-000047` / step 6） | 不在 |
| `t-000170` | 无（`parent_task_id=None`） | B 把 `f-proof-000003` 的正文收进 `statements`（`b-register@000003@2f77e321…`） | 不在（B1 已于 16:33 销号） |
| `t-000175` | `t-000122`（F，done/cancelled） | 审 `f-proof-000003` 之后 ack（计时器 `clock:tm-000076` 等的是 `task:t-000165`，那件事已 done） | 不在 |
| `t-000176` | `t-000001`（顶趟 M，cancelled） | M 读「等 D1 收口」后补读数收工（`clock:tm-000077` 等 `t-000045`，D1 已 done） | 不在 |
| `t-000178` | `t-000122`（F） | V1 两态重审的结论（`clock:tm-000078` 等 `task:t-000165`，已 done） | 不在 |
| `t-000179` | `t-000001`（顶趟 M） | M 读「D 已收工」这条通知 | 不在 |

⇒ 六条都是框架自造的通知类项，等的是已经退场的收件人 / 已经过去的事件；不是
"等用户的决定"。它们该走的是作废（这一趟不做了、项不再欠动作），而不是唤醒：
`wake_blocked` 在这六条上实测 3 条 `resume`（去叫一个已经 done 的 D/F）、1 条
`no_owner`（`t-000170` 没有可唤醒的号）、2 条 `not_silent`（顶趟 M 挂着计时器）。

## 这一份守什么

| 判据 | 守的是 |
|---|---|
| a `test_a_each_of_the_six_block_shapes_closes_through_the_void_endpoint` | 六条真机形态逐条复现：`/api/void` 200 且行落成 `done+expired`（`expects` 挪进 `expects_was`、六格留痕在 `inputs`、事件 note 带 `revoke`）；`expects=work` 的项 `/api/ack` 仍 409（不许绕过迁移图） |
| b `test_b_an_unread_item_still_cannot_be_acked` | 业主 A5 的空口 ack 闸一个字都没放宽：没 `seen` 就能 ack 的那一档仍被拒（正控：`seen` 那一档可 ack） |
| c `test_c_stub_out_the_human_wiring_and_every_shape_turns_409` | 反真空：把 `void_items_by_user` 打桩成"没有 `by_human` 那一档"（= 改前形态）⇒ 六条全部 409、一行都不动 |
| d `test_d_the_void_endpoint_sits_behind_the_same_gate` | 同一道写面闸门：无 CSRF / 跨站 / 无 `confirm` / 无 `why` / 空 `task_id` / 只读档 ⇒ 拒且零写入 |
| e `test_e_an_agent_cannot_take_the_human_door` | 代理走 `conductor.void_items`（工具那条路）拿不到人的那一档：`by_task_id="user"` ⇒ 台账里没有这一行 ⇒ `unknown_actor`，一格不改 |

2026-12-23 复核：block 的 `expects=ack` 项（`clock:<timer>` 到点通知）改为可由收件人
`/api/ack` 收口（`_set_item` 的窄口，见 `test_block_work_item_closes_by_evidence_only.py`），
所以本文件不再对它们断言 `/api/ack` 409 —— 那句话在 2026-11-21 成立，现在只对
`expects=work` 项成立（它仍是 409，且必须带 `close` 也配不上：`block→done` 在迁移图里是
back）。本文件守的仍是：作废那只手（`/api/void`）对六条 block 形态都收得掉、且留痕齐。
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

from agentflow import schema as S
from agentflow import webui as W
from agentflow.conductor import Conductor
from agentflow.store import Store
from agentflow.webui import sse

CSRF = "boardacktoken0000001"
EVIL = "http://evil.example"


# ---------------------------------------------------------------- 夹具
def _workspace(tmp_path: pathlib.Path) -> pathlib.Path:
    """一份真 `Store` 的工作区 ＋ 三个真代理行（收件人）。

    三行都照真机 `lp-ball-15` 的终态写：`t-000001` 是顶趟 M（cancelled）、
    `t-000047` 是 D（done）、`t-000122` 是 F（done/cancelled）。板项的收件人正是这三个
    —— 它们的终态是"叫醒也叫不回来"的那一格，六条 block 项就挂在这上面。
    """
    root = tmp_path / "ws"
    root.mkdir()
    store = Store(root)
    store.init()
    now = S.now_iso()
    rows = (
        S.Task(task_id="t-000001", role="M", action="run", status="cancelled",
               outcome="cancelled", depth=1, kind="", started_at=now, ended_at=now,
               detail="夹具：顶趟 M（预算叫停）"),
        S.Task(task_id="t-000047", role="D", action="research", status="done",
               outcome="ok", depth=2, parent_task_id="t-000001", instance="dir2",
               kind="", started_at=now, ended_at=now, detail="夹具：D3 已收工"),
        S.Task(task_id="t-000122", role="F", action="attack", status="done",
               outcome="cancelled", depth=3, parent_task_id="t-000047", instance="F1",
               kind="", started_at=now, ended_at=now, detail="夹具：F1 已收工"),
    )
    with store.tx("tasks", actor="fixture", note="fixture:agent-row") as tx:
        for row in rows:
            tx.upsert("tasks", row.to_dict(), note="fixture:agent-row")
    return root


def _block_item(root: pathlib.Path, *, owner: str | None, role: str,
                expects: str, input_key: str, seen_by: str = "",
                seen_step: int | None = None, called_by: str = "") -> str:
    """一条 `block` 板项（`status="block"` ＋ `item_state="block"`，与优雅停止同形）。

    六条真机形态的差别只有四格：`owner`（None = 无主）、`role`、`expects` 与
    `seen_by`（`t-000055` 在 block 之前被读过，其余五条没有）。
    取号走产品自己的 `_write_new_row`（与 `test_the_block_table_wakes_one_by_one.py`
    的夹具同一条取法）：手搓编号会让"并发下会撞号"那一档永远测不到。
    """
    cond = Conductor(Store(root), registry={})
    row = {"role": role, "action": "notice", "called_by": called_by or "clock",
           "parent_task_id": owner, "depth": 4, "input_key": input_key,
           "status": "block", "outcome": None, "refusal_reason": None, "instance": "",
           "detail": "优雅停止（budget）：这活停在这里、没做完 —— 由框架翻的 block",
           "error": None, "started_at": S.now_iso(), "ended_at": S.now_iso(),
           "tokens": 0, "usd": 0.0, "artifacts": [],
           "inputs": ["blocked:fixture@x|夹具"],
           "kind": "notice", "expects": expects, "item_state": "block", "item_close": "",
           "seen_by": seen_by, "seen_step": seen_step, "keep_alive": False}
    return str(cond._write_new_row(row, note="fixture:block"))


def _row(root: pathlib.Path, task_id: str) -> dict[str, Any]:
    return next((dict(r) for r in Store(root).rows("tasks")
                 if str(r.get("task_id")) == task_id), {})


@contextmanager
def _server(root: pathlib.Path, *, allow_writes: bool = True) -> Iterator[str]:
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


def _six_shapes(root: pathlib.Path) -> list[dict[str, Any]]:
    """六条真机形态（逐条按 `data/tasks.json` 的那六行写，只换编号）。"""
    made: list[dict[str, Any]] = []
    made.append({"name": "t-000055 形态：D 已读、block 前 seen",
                 "id": _block_item(root, owner="t-000047", role="D", expects="ack",
                                   input_key="relay@R-000003", seen_by="t-000047",
                                   seen_step=6, called_by="M")})
    made.append({"name": "t-000170 形态：b-register 义务、无主、expects=work",
                 "id": _block_item(root, owner=None, role="B", expects="work",
                                   input_key="b-register@000003@2f77e321", called_by="V")})
    made.append({"name": "t-000175 形态：计时器通知、F 名下、未读",
                 "id": _block_item(root, owner="t-000122", role="F", expects="ack",
                                   input_key="clock:tm-000076")})
    made.append({"name": "t-000176 形态：计时器通知、顶趟 M 名下、未读",
                 "id": _block_item(root, owner="t-000001", role="M", expects="ack",
                                   input_key="clock:tm-000077")})
    made.append({"name": "t-000178 形态：计时器通知、F 名下、未读",
                 "id": _block_item(root, owner="t-000122", role="F", expects="ack",
                                   input_key="clock:tm-000078")})
    made.append({"name": "t-000179 形态：D 投给 M 的停止通知、未读",
                 "id": _block_item(root, owner="t-000001", role="M", expects="ack",
                                   input_key="notice@D:t-000045", called_by="D")})
    return made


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


def _open_count(root: pathlib.Path) -> int:
    """板上还没收口的项（`item_state != done`）—— 作废之后必须恰好少一条。"""
    return sum(1 for r in Store(root).rows("tasks")
               if str(r.get("kind") or "") and str(r.get("item_state") or "") != "done")


# ====================================================================== a 正控（六条）
def test_a_each_of_the_six_block_shapes_closes_through_the_void_endpoint(
        tmp_path: pathlib.Path) -> None:
    """a：六条真机形态逐条 —— `/api/void` 200 且落成 `done+expired`；work 项 ack 仍 409。"""
    root = _workspace(tmp_path)
    shapes = _six_shapes(root)
    before = _open_count(root)
    assert before == 6, before
    with _server(root) as base:
        for one in shapes:
            item = str(one["id"])
            # 2026-12-23：block 的 expects=ack 项现在可由收件人 ack 收口（clock 通知，
            # 判据在 test_block_work_item_closes_by_evidence_only.py）；本判据守"作废"
            # 那只手，所以 ack 类项不先 ack 掉、直接走 /api/void。work 项（b-register）
            # 的 /api/ack 仍被状态机拒（acked 与 expects 不配对；completed 撞 block→done=back）。
            if str(_row(root, item).get("expects") or "") == "work":
                code, body = _post(base, "/api/ack",
                                   {"task_id": item, "close": "acked", "confirm": "1"})
                assert code == 409, (one["name"], code, body)
                assert _row(root, item)["item_state"] == "block", one["name"]
                code, body = _post(base, "/api/ack",
                                   {"task_id": item, "close": "completed", "confirm": "1"})
                assert code == 409, (one["name"], code, body)
                assert _row(root, item)["item_state"] == "block", one["name"]
            # 作废那只手把它收掉。
            # 2026-11-28 业主裁定：`expects=work` 的项只许按三档撤且带证据
            # （这里用「不再需要」+ 被撤的那条需求；判据在
            # `tests/test_void_policy_three_tiers.py`），所以那一条要带三档头。
            cur_row = _row(root, item)
            why = ("优雅停止之后这一条不用再做了"
                   if str(cur_row.get("expects") or "") != "work" else
                   "[不再需要] withdrawn=「b-register@000003 这条登记义务」 :: "
                   "优雅停止之后这一条不用再做了")
            code, body = _post(base, "/api/void",
                               {"task_id": item, "why": why, "confirm": "1"})
            assert code == 200, (one["name"], code, body)
            assert body["ok"] is True and body["tri"] == "computed", body
            row = _row(root, item)
            assert row["item_state"] == "done", (one["name"], row)
            assert row["item_close"] == "expired", (one["name"], row)
            # 丙件：原 expects 挪进 expects_was（盘上只许留"账上不欠"这一句）
            assert row["expects"] == "", (one["name"], row)
            assert row["expects_was"] in ("ack", "work"), (one["name"], row)
            # 六格留痕 + 人那一格：`by=user`（不借任何代理的号）
            mark = [x for x in (row.get("inputs") or [])
                    if str(x).startswith("revoke:expired:")]
            assert mark, (one["name"], row.get("inputs"))
            assert "by=user:" in mark[0], mark[0]
            assert "from=block:" in mark[0] and "to=done:" in mark[0], mark[0]
            assert "reason=优雅停止之后这一条不用再做了" in mark[0] or (
                ":: 优雅停止之后这一条不用再做了" in mark[0]), mark[0]
            # 事件流那一笔带 revoke 与时刻
            ev = [e for e in _events_touching(root, item)
                  if "expired:revoke" in str(e.get("note") or "")]
            assert ev and str(ev[-1].get("ts") or "") != "", ev[-1:]
            assert body["extra"]["item_state"] == "done", body["extra"]
            assert body["extra"]["expects_was"] == str(row["expects_was"]), body["extra"]
            assert body["extra"]["already_closed"] is False, body["extra"]
        # 板上四个读数各少一：6 条全收口
        assert _open_count(root) == 0, _open_count(root)


# ====================================================================== b A5 不动
def test_b_an_unread_item_still_cannot_be_acked(tmp_path: pathlib.Path) -> None:
    """b：空口 ack 仍被拦（没读就 ack ⇒ 拒）；正控：`seen` 那一档可 ack。

    这一条是 A5 闸的反真空：新加的那只手只碰"作废"，不许顺手把 ack 放宽。
    """
    root = _workspace(tmp_path)
    queued = _block_item(root, owner="t-000047", role="D", expects="ack",
                         input_key="notice@unread")
    store = Store(root)
    with store.tx("tasks", actor="fixture", note="fixture:unread") as tx:
        row = next(r for r in tx.rows("tasks") if r.get("task_id") == queued)
        row["item_state"] = "queued"
        row["status"] = "pending"
        row["seen_by"] = ""
        row["seen_step"] = None
        row["ended_at"] = None
        tx.upsert("tasks", row, note="fixture:unread")
    seen = _block_item(root, owner="t-000047", role="D", expects="ack",
                       input_key="notice@read", seen_by="t-000047", seen_step=2)
    with store.tx("tasks", actor="fixture", note="fixture:read") as tx:
        row = next(r for r in tx.rows("tasks") if r.get("task_id") == seen)
        row["item_state"] = "seen"
        row["status"] = "pending"
        row["ended_at"] = None
        tx.upsert("tasks", row, note="fixture:read")
    with _server(root) as base:
        code, body = _post(base, "/api/ack",
                           {"task_id": queued, "close": "acked", "confirm": "1"})
        assert code == 409, (code, body)
        assert "空口 ack" in str(body["reason"]), body["reason"]
        assert _row(root, queued)["item_state"] == "queued", "被拒的那一笔改了行"
        # 正控：同一条路对 `seen` 那一档照旧放行（不是"全拒"）
        code, body = _post(base, "/api/ack",
                           {"task_id": seen, "close": "acked", "confirm": "1"})
        assert code == 200, (code, body)
        assert _row(root, seen)["item_state"] == "done", _row(root, seen)


# ====================================================================== c 反真空
def test_c_stub_out_the_human_wiring_and_every_shape_turns_409(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """c：把新接线打桩掉（= 改前形态：`by_human` 那一档不存在）⇒ 六条全 409、零写入。

    打桩的方式刻意是"照改前的样子调一次"：`by_task_id="user"` 而没有 `by_human` ⇒
    台账里没有 `user` 那一行 ⇒ `_item_authority` 判 `unknown_actor`。这正是改前
    "网页上没有这只手"的可观测形态。
    """
    root = _workspace(tmp_path)
    shapes = _six_shapes(root)

    def _no_human_door(self: Conductor, item_ids: Any, *, why: str = "",
                       by: str = "") -> dict[str, Any]:
        return self.void_items(item_ids, by_task_id=self.HUMAN_ACTOR, why=why, revoke=True)

    monkeypatch.setattr(Conductor, "void_items_by_user", _no_human_door)
    before = {str(one["id"]): _row(root, str(one["id"])) for one in shapes}
    with _server(root) as base:
        for one in shapes:
            item = str(one["id"])
            code, body = _post(base, "/api/void",
                               {"task_id": item, "why": "打桩：这只手不在",
                                "confirm": "1"})
            assert code == 409, (one["name"], code, body)
            assert body["ok"] is False and body["tri"] == "not_applicable", body
            assert _row(root, item) == before[item], (one["name"], "被拒的那一笔改了行")
            # 收口那条路对 work 项也不许趁乱放行；ack 类 block 项自 2026-12-23 起由
            # 收件人 ack 收口（本反真空守的是 void 那只手，不再对它们断言 409）。
            if str(_row(root, item).get("expects") or "") == "work":
                code, body = _post(base, "/api/ack",
                                   {"task_id": item, "close": "acked", "confirm": "1"})
                assert code == 409, (one["name"], code, body)
                assert _row(root, item) == before[item], (one["name"], "被拒的那一笔改了行")


# ====================================================================== d 闸门
def test_d_the_void_endpoint_sits_behind_the_same_gate(tmp_path: pathlib.Path) -> None:
    """d：无 CSRF / 跨站 / 无 `confirm` / 无 `why` / 空 `task_id` / 只读档 ⇒ 拒且零写入。"""
    root = _workspace(tmp_path)
    item = _block_item(root, owner="t-000122", role="F", expects="ack",
                       input_key="clock:tm-000099")
    before = _row(root, item)
    with _server(root) as base:
        code, body = _post(base, "/api/void",
                           {"task_id": item, "why": "x", "confirm": "1"}, csrf=None)
        assert code == 403 and "CSRF" in body["reason"], (code, body)
        code, body = _post(base, "/api/void",
                           {"task_id": item, "why": "x", "confirm": "1"}, origin=EVIL)
        assert code == 403, (code, body)
        code, body = _post(base, "/api/void", {"task_id": item, "why": "x"})
        assert code == 400 and "confirm" in body["reason"], (code, body)
        code, body = _post(base, "/api/void", {"task_id": item, "confirm": "1"})
        assert code == 400 and "why" in body["reason"], (code, body)
        code, body = _post(base, "/api/void", {"task_id": "", "why": "x", "confirm": "1"})
        assert code == 400 and "task_id" in body["reason"], (code, body)
    assert _row(root, item) == before, "被拒的那几笔改了行"
    with _server(root, allow_writes=False) as base:
        code, body = _post(base, "/api/void",
                           {"task_id": item, "why": "x", "confirm": "1"})
        assert code == 403 and "写面没开" in body["reason"], (code, body)
    assert _row(root, item) == before


# ====================================================================== e 人的门
def test_e_an_agent_cannot_take_the_human_door(tmp_path: pathlib.Path) -> None:
    """e：代理那条路（`conductor.void_items`）拿不到人的那一档。

    `void_items_by_user` 不判 `_item_authority` 的全部正当性是"是人在按"（端点四层
    闸门）。所以代理若把 `by_task_id` 填成 `user`，台账里没有那一行 ⇒ `unknown_actor`：
    这一档不是"谁都能用的第三档"。
    """
    root = _workspace(tmp_path)
    item = _block_item(root, owner="t-000001", role="M", expects="ack",
                       input_key="clock:tm-000098")
    before = _row(root, item)
    got = Conductor(Store(root)).void_items([item], by_task_id=Conductor.HUMAN_ACTOR,
                                           why="代理冒充人", revoke=True)
    assert got["voided"] == [], got
    assert got["refused"], got
    assert got["refused"][0].get("code") == "unknown_actor", got["refused"]
    assert _row(root, item) == before, "冒充的那一笔改了行"
