# -*- coding: utf-8 -*-
"""判据（WEBFIX1 路）：Web 写面的四条修复 —— F4 / F1 / F2 / F5。

对照 `temp/webui-audit/AUDIT-REPORT.md` ④；改前/改后的实测读数在
`temp/webfix1/readings-before.json` / `readings-after.json`（真机工作区副本 +
8897 端口上的真服务）。这一份是同一组事实的快速判据，每条各带一个反真空：
把对应的修复打桩回去，判据必须红。

| 判据 | 它钉的是 | 打桩回去之后 |
|---|---|---|
| F4 `test_f4_*` | `/answer` 与 `/api/task` 走同一道闸门：跨站来源 + 无 CSRF ⇒ 403 零写入；本机 + 正确 CSRF ⇒ 303 落盘 | 把 `writes.authorize` 换成恒放行 ⇒ 跨站那一条变 303 且落盘 |
| F1 `test_f1_*` | `snapshot(root, sid=X)` 的 `current.sid` 就是 X、`source="cli"`；不交代时才退回 `newest_session` | 把 `state.current_reading` 换成"恒取文件名最后一段" ⇒ with_sid 不再是 X、source 谎报 cli |
| F2 `test_f2_*` | 插话缺 sid ⇒ 400 + 盘上零会话；读侧的"最近一段"跳过只有插话的空会话 | 把 `_interject_sid_problem` 打回空串 ⇒ 又写进当天日期会话；把 `_session_has_activity` 打回 True ⇒ 空会话顶掉当前会话 |
| F5 `test_f5_*` | 只读档起网页不写 `runs/cache-active-*.json`（写面开着照旧写） | 把 `_cache_write_record_wanted` 打回 True ⇒ 那个文件又出现 |

这一份不碰真机工作区：全部落在 pytest 的 `tmp_path` 上，服务起在临时端口。
"""

from __future__ import annotations

import argparse
import http.client
import pathlib
import threading
import urllib.parse
from contextlib import contextmanager
from typing import Any, Iterator

from agentflow import cli
from agentflow import sessions as SS
from agentflow import userio as U
from agentflow import webui as W
from agentflow.webui import audit, state, writes

#: 判据自己的 CSRF 令牌（`serve(csrf_token=...)` 钉住它，于是请求头可预期）。
CSRF = "webfix1-csrf-token-0123456789"
#: 一个非回环来源（跨站那一档）。
EVIL = "http://evil.example:8080"


# ====================================================================== 夹具
def _ws(tmp_path: pathlib.Path) -> pathlib.Path:
    root = tmp_path / "ws"
    root.mkdir()
    return root


@contextmanager
def _server(root: pathlib.Path, *, allow_writes: bool = True) -> Iterator[str]:
    srv = W.serve(root, host="127.0.0.1", port=0, allow_writes=allow_writes,
                  csrf_token=CSRF)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"{srv.server_address[0]}:{srv.server_address[1]}"
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=5.0)


def _post(base: str, path: str, fields: dict[str, Any], *,
          csrf: str | None = CSRF, origin: str = "") -> tuple[int, str, dict[str, str]]:
    body = urllib.parse.urlencode(fields, doseq=True).encode("utf-8")
    headers = {"Content-Type": "application/x-www-form-urlencoded",
               "Content-Length": str(len(body))}
    if csrf is not None:
        headers["X-CSRF-Token"] = csrf
    if origin:
        headers["Origin"] = origin
    conn = http.client.HTTPConnection(base, timeout=30)
    try:
        conn.request("POST", path, body=body, headers=headers)
        resp = conn.getresponse()
        return (resp.status, resp.read().decode("utf-8", errors="replace"),
                {k.lower(): v for k, v in resp.getheaders()})
    finally:
        conn.close()


def _ask(root: pathlib.Path, *, sid: str = "t") -> str:
    out = U.ask_user(root, role="M", question="口径用哪个？",
                     options=({"label": "甲"}, {"label": "乙"}),
                     timeout_sec=0, sid=sid)
    return str(out.qid)


def _events(root: pathlib.Path, sid: str, kind: str) -> list[dict[str, Any]]:
    rows, _bad = SS.read_session(root, sid=sid)
    return [e for e in rows if str(e.get("kind")) == kind]


def _seed_run(root: pathlib.Path, sid: str, ts: str) -> None:
    SS.append(root, {"kind": "agent_run_start", "role": "M", "task": "对拍",
                     "task_id": "T-1", "depth": 0, "ts": ts}, sid=sid)


# ====================================================================== F4
def test_f4_cross_site_answer_is_403_and_writes_nothing(tmp_path: pathlib.Path) -> None:
    """F4：跨站来源 + 无 CSRF 的 `/answer` ⇒ 403，盘上零回答；同形状 `/api/task` 也是 403。"""
    root = _ws(tmp_path)
    qid = _ask(root)
    with _server(root) as base:
        code, body, _h = _post(base, "/answer",
                               {"qid": qid, "sid": "t", "selected": "甲"},
                               csrf=None, origin=EVIL)
        assert code == 403, (code, body[:300])
        assert "foreign_origin" in body, body[:300]
        assert _events(root, "t", "user_answer") == [], "跨站那条居然写进了回答"

        code2, body2, _h2 = _post(base, "/api/task",
                                  {"body": "跨站插话", "confirm": "1", "sid": "t"},
                                  origin=EVIL)
        assert code2 == 403, (code2, body2[:300])
        assert "foreign_origin" in body2, body2[:300]
    rows = audit.read_actions(root)
    assert [(r["endpoint"], r["http"]) for r in rows] == [("/answer", 403),
                                                          ("/api/task", 403)], rows


def test_f4_local_answer_with_csrf_is_still_303(tmp_path: pathlib.Path) -> None:
    """F4 正控：本机请求 + 正确 CSRF ⇒ 303 且回答落盘（修法没有把正常路一起关掉）。"""
    root = _ws(tmp_path)
    qid = _ask(root)
    with _server(root) as base:
        code, _body, headers = _post(base, "/answer",
                                     {"qid": qid, "sid": "t", "selected": "乙"})
    assert code == 303 and headers.get("location") == "/", (code, headers)
    answered = _events(root, "t", "user_answer")
    assert len(answered) == 1 and answered[0].get("by") == "web", answered


def test_f4_anti_vacuum_with_the_gate_stubbed_out(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """F4 反真空：把 `authorize` 打回"恒放行"（= 修复前的形态）⇒ 跨站那条必须变 303 并落盘。"""
    root = _ws(tmp_path)
    qid = _ask(root)
    monkeypatch.setattr(writes, "authorize", lambda *a, **k: (True, 200, ""))
    with _server(root) as base:
        code, _body, _h = _post(base, "/answer",
                                {"qid": qid, "sid": "t", "selected": "甲"},
                                csrf=None, origin=EVIL)
    assert code == 303, f"闸门打桩成恒放行之后跨站仍被拒 ⇒ 上面那条判据是真空的（{code}）"
    assert len(_events(root, "t", "user_answer")) == 1


# ====================================================================== F1
def _f1_problems(with_sid: dict[str, Any], free: dict[str, Any]) -> list[str]:
    """F1 的判据本体（纯函数：正控与反真空用同一份）。"""
    problems: list[str] = []
    if with_sid.get("sid") != "aaa-first":
        problems.append(f"给了 sid=aaa-first，current.sid 却是 {with_sid.get('sid')!r}")
    if with_sid.get("source") != "cli":
        problems.append(f"给了 sid，source 却报 {with_sid.get('source')!r}（该是 cli）")
    if not with_sid.get("found"):
        problems.append("给了 sid=aaa-first（它在盘上），found 却是 False")
    if free.get("source") != "newest_session":
        problems.append(f"没给 sid，source 是 {free.get('source')!r}（该是 newest_session）")
    if free.get("sid") != "aaa-first":
        problems.append(f"没给 sid，挑的不是最近一段（{free.get('sid')!r}）")
    return problems


def test_f1_the_given_sid_is_the_current_session(tmp_path: pathlib.Path) -> None:
    """F1：`snapshot(root, sid=X)` 的「当前会话」必须就是 X；不交代时才退回最近一段。"""
    root = _ws(tmp_path)
    _seed_run(root, "zzz-last", "2026-11-21T10:00:00+08:00")
    _seed_run(root, "aaa-first", "2026-11-21T11:00:00+08:00")   # 最近 = aaa-first
    with_sid = state.snapshot(root, sid="aaa-first")["current"]
    free = state.snapshot(root)["current"]
    assert _f1_problems(with_sid, free) == [], _f1_problems(with_sid, free)


def test_f1_anti_vacuum_with_the_shadowing_bug(tmp_path: pathlib.Path,
                                               monkeypatch) -> None:
    """F1 反真空：把 `current_reading` 打回"恒取文件名最后一段、source 谎报 cli" ⇒ 判据必须红。"""
    root = _ws(tmp_path)
    _seed_run(root, "zzz-last", "2026-11-21T10:00:00+08:00")
    _seed_run(root, "aaa-first", "2026-11-21T11:00:00+08:00")

    def _buggy(_root, _sid="", **_kw):  # noqa: ANN001 - 复现变量遮蔽的旧行为
        return {"sid": "zzz-last", "round": 0, "source": "cli", "found": True}

    monkeypatch.setattr(state, "current_reading", _buggy)
    with_sid = state.snapshot(root, sid="aaa-first")["current"]
    free = state.snapshot(root)["current"]
    assert _f1_problems(with_sid, free), "旧行为打回去之后判据仍然全绿 ⇒ 它是真空的"


# ====================================================================== F2 写侧
def test_f2_interjection_without_sid_is_400_and_writes_nothing(
        tmp_path: pathlib.Path) -> None:
    """F2：插话缺 sid ⇒ 400（明确要 sid），盘上一个会话文件都不新建。"""
    root = _ws(tmp_path)
    with _server(root) as base:
        code, body, _h = _post(base, "/api/task", {"body": "不带 sid", "confirm": "1"})
    assert code == 400, (code, body[:300])
    assert "sid" in body and "必须给 sid" in body, body[:300]
    assert SS.list_sessions(root) == [], SS.list_sessions(root)


def test_f2_anti_vacuum_with_the_sid_guard_stubbed_out(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """F2 反真空：把 `_interject_sid_problem` 打回空串（= 修复前）⇒ 又写进当天日期会话。"""
    root = _ws(tmp_path)
    # 2026-11-25 起插话还要过"有没有人在收"这一关（没人收 ⇒ 409）。
    # 这条判据只证明 sid 守卫是承重的，所以先把"主控在跑"这一格铺好 ——
    # 否则 409 会把 200 挡掉，反真空就测不出 sid 守卫了。
    from agentflow.store import Store

    with Store(root).tx("tasks", actor="user", note="seed:conductor") as tx:
        tx.upsert("tasks", {"task_id": "t-000001", "role": "M", "action": "start",
                            "status": "running", "task": "对拍", "depth": 1,
                            "parent_task_id": None,
                            "started_at": "2026-11-21T10:00:00+08:00"},
                  note="seed:conductor")
    monkeypatch.setattr(writes, "_interject_sid_problem", lambda _sid: "")
    with _server(root) as base:
        code, _body, _h = _post(base, "/api/task", {"body": "不带 sid", "confirm": "1"})
    assert code == 200, f"sid 守卫打桩成放行之后仍被拒 ⇒ 上面那条判据是真空的（{code}）"
    assert SS.list_sessions(root), "旧行为下应该有当天日期那一段会话文件"


# ====================================================================== F2 读侧
def _read_side_problems(root: pathlib.Path) -> list[str]:
    """F2 读侧判据本体：只有插话的会话不许顶成「当前会话」。"""
    cur = state.snapshot(root)["current"]
    problems: list[str] = []
    if cur.get("sid") != "real":
        problems.append(f"当前会话被只有插话的空会话顶成了 {cur.get('sid')!r}")
    if cur.get("source") != "newest_session":
        problems.append(f"source 是 {cur.get('source')!r}（该是 newest_session）")
    return problems


def test_f2_an_interjection_only_session_is_not_current(tmp_path: pathlib.Path) -> None:
    """F2 读侧：一段只有 `agent_interjection`、没有任何活动的会话不是「当前会话」。"""
    root = _ws(tmp_path)
    _seed_run(root, "real", "2026-11-21T10:00:00+08:00")
    SS.append(root, {"kind": "agent_interjection", "from": U.USER, "to": "M",
                     "subject": "用户插话", "body": "只写插话、不跑任何一趟",
                     "ts": "2026-11-21T23:00:00+08:00"}, sid="zzz-empty")
    assert _read_side_problems(root) == [], _read_side_problems(root)


def test_f2_read_side_anti_vacuum(tmp_path: pathlib.Path, monkeypatch) -> None:
    """F2 读侧反真空：把"空会话不算活动"打回 True ⇒ 空会话必须顶掉当前会话。"""
    root = _ws(tmp_path)
    _seed_run(root, "real", "2026-11-21T10:00:00+08:00")
    SS.append(root, {"kind": "agent_interjection", "from": U.USER, "to": "M",
                     "subject": "用户插话", "body": "只写插话",
                     "ts": "2026-11-21T23:00:00+08:00"}, sid="zzz-empty")
    monkeypatch.setattr(state, "_session_has_activity", lambda *a, **k: True)
    assert _read_side_problems(root), "空会话护栏打桩回去之后判据仍绿 ⇒ 它是真空的"


# ====================================================================== F5
def _web_spec(root: pathlib.Path, *, allow_writes: bool) -> tuple[cli.RunSpec, Any]:
    args = argparse.Namespace(root=str(root), allow_writes=allow_writes)
    return cli._spec_from(args, mode=cli.MODE_WEB, origin="web", watch=False), args


def _run_web_headless(root: pathlib.Path, monkeypatch, *,
                      allow_writes: bool) -> None:
    """在进程内跑一遍 `_run_spec` 的 web 那一档：只到分派为止，不起服务。"""
    monkeypatch.setenv("AGENTFLOW_WORKSPACE_ROOT", str(root))
    seen: list[Any] = []

    def _dispatch(spec, args):  # noqa: ANN001 - 判据桩：只记下"走到分派"
        seen.append(spec)
        return 0

    monkeypatch.setattr(cli, "_dispatch", _dispatch)
    spec, args = _web_spec(root, allow_writes=allow_writes)
    assert cli._run_spec(spec, args) == 0
    assert seen, "没有走到分派 ⇒ 这一趟没跑完"


def _cache_records(root: pathlib.Path) -> list[pathlib.Path]:
    runs = root / "runs"
    return sorted(runs.glob("cache-active-*.json")) if runs.is_dir() else []


def test_f5_read_only_web_writes_no_cache_record(tmp_path: pathlib.Path,
                                                 monkeypatch) -> None:
    """F5：只读档起网页，工作区里不出现 `runs/cache-active-*.json`（也不出现 `runs/`）。"""
    root = tmp_path / "ws"
    root.mkdir()
    _run_web_headless(root, monkeypatch, allow_writes=False)
    assert _cache_records(root) == []
    assert not (root / "runs").exists(), "只读档建出了 runs/"


def test_f5_write_face_on_still_records_the_cache_line(tmp_path: pathlib.Path,
                                                       monkeypatch) -> None:
    """F5 正控：写面开着时这条运行记录照旧落盘（判据看得见它，不是永远看不到文件）。"""
    root = tmp_path / "ws"
    root.mkdir()
    _run_web_headless(root, monkeypatch, allow_writes=True)
    assert _cache_records(root), "写面开着却没落运行记录 ⇒ F5 的判据是真空的"


def test_f5_anti_vacuum_with_the_guard_stubbed_back(tmp_path: pathlib.Path,
                                                    monkeypatch) -> None:
    """F5 反真空：把 `_cache_write_record_wanted` 打回恒 True（= 修复前）⇒ 只读档又写盘。"""
    root = tmp_path / "ws"
    root.mkdir()
    monkeypatch.setattr(cli, "_cache_write_record_wanted", lambda spec, args: True)
    _run_web_headless(root, monkeypatch, allow_writes=False)
    assert _cache_records(root), "守卫打桩回去之后只读档仍不写盘 ⇒ 上面那条判据是真空的"
