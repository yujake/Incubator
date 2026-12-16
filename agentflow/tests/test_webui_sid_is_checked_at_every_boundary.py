# -*- coding: utf-8 -*-
"""WebUI 会话号（sid）边界：唯一判据上移 + 四读入口 + `/api/run` + sessions 中央兜底（决策 10）。

`session_path` 仍是纯路径函数、签名不动；非法 sid 不许读/写 `sessions/` 之外。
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

from agentflow import sessions as SS
from agentflow import webui as W
from agentflow.store import Store
from agentflow.webui import readers as RD
from agentflow.webui import sse

CSRF = "sid-check-token-0123456789"
SECRET_EVENTS = (
    {"kind": "agent_run_start", "role": "M", "task": "outside-run",
     "task_id": "t-000001", "seq": 1},
    {"kind": "agent_step", "role": "M", "index": 1, "seq": 2, "payload": {}},
    {"kind": "agent_run_end", "role": "M", "task": "outside-run",
     "task_id": "t-000001", "seq": 3, "stop_reason": "final", "steps": 1},
)


def _workspace(tmp_path: pathlib.Path) -> pathlib.Path:
    root = tmp_path / "ws"
    root.mkdir()
    Store(root).init()
    (root / "sessions").mkdir(exist_ok=True)
    text = "\n".join(json.dumps(e, ensure_ascii=False) for e in SECRET_EVENTS) + "\n"
    (root / "secret.jsonl").write_text(text, encoding="utf-8")
    (tmp_path / "outside.jsonl").write_text(text, encoding="utf-8")
    return root


@pytest.mark.parametrize("sid", ["../secret", "../../outside"])
def test_unsafe_sid_is_unreadable_in_every_read_model(tmp_path: pathlib.Path,
                                                       sid: str) -> None:
    root = _workspace(tmp_path)
    faces = {
        "run_view": RD.run_view(root, sid),
        "run_events": RD.run_events(root, sid),
        "chat_face": RD.chat_face(root, sid),
        "run_digest": RD.run_digest(root, sid),
    }
    for name, got in faces.items():
        assert got["tri"] == "unreadable", (name, got)
        assert "sid 不是安全的会话号" in str(got.get("reason") or ""), (name, got)
        assert "outside-run" not in json.dumps(got, ensure_ascii=False, default=str), (
            name, "越界读到了工作区外的事件")
        for key in ("runs", "events", "lines"):
            if key in got:
                assert not got.get(key), (name, key, got.get(key))


def test_a_safe_sid_still_reads_normally(tmp_path: pathlib.Path) -> None:
    root = _workspace(tmp_path)
    for ev in SECRET_EVENTS:
        assert SS.append(root, ev, sid="2026-11-21b")[1] == ""
    assert RD.run_view(root, "2026-11-21b")["tri"] == "computed"
    assert RD.run_events(root, "2026-11-21b")["total"] == 3
    assert RD.chat_face(root, "2026-11-21b")["tri"] == "computed"
    assert RD.run_digest(root, "2026-11-21b")["runs"] == 1
    # `session_path` 仍是纯路径函数（合法/缺省都给 Path）。
    assert isinstance(SS.session_path(root, "t"), pathlib.Path)
    assert SS.session_path(root, "t").name == "t.jsonl"
    assert SS.session_path(root, None).name.endswith(".jsonl")


def test_sessions_append_and_read_refuse_unsafe_sid(tmp_path: pathlib.Path,
                                                    monkeypatch) -> None:
    root = _workspace(tmp_path)
    path, problem = SS.append(root, {"kind": "probe"}, sid="../evil")
    assert path is None and problem, (path, problem)
    assert "sid 不是安全的会话号" in problem, problem
    assert not (root / "evil.jsonl").exists(), "中央兜底没拦住越界写"
    events, problems = SS.read_session(root, sid="../evil")
    assert events == [] and problems, (events, problems)
    assert "sid 不是安全的会话号" in problems[0], problems

    # `AGENTFLOW_SESSION` 也走同一口径：显式 sid 为空时按 env/当天解析后再校验。
    monkeypatch.setenv("AGENTFLOW_SESSION", "../evil")
    path2, problem2 = SS.append(root, {"kind": "probe"})
    assert path2 is None and problem2, (path2, problem2)
    assert "sid 不是安全的会话号" in problem2, problem2
    assert not (root / "evil.jsonl").exists()
    # 合法显式 sid 仍优先于非法 env。
    path3, problem3 = SS.append(root, {"kind": "probe"}, sid="2026-11-21b")
    assert path3 is not None and problem3 == "", (path3, problem3)


@contextmanager
def _server(root: pathlib.Path) -> Iterator[str]:
    sse.reset_default_broadcaster(heartbeat_sec=30.0)
    srv = W.serve(root, host="127.0.0.1", port=0, csrf_token=CSRF, allow_writes=True)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"{srv.server_address[0]}:{srv.server_address[1]}"
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=10.0)
        sse.close_all()


def _get(base: str, path: str) -> tuple[int, dict[str, Any]]:
    conn = http.client.HTTPConnection(base, timeout=30)
    try:
        conn.request("GET", path, headers={"Accept": "application/json"})
        resp = conn.getresponse()
        raw = resp.read().decode("utf-8", "replace")
        return resp.status, json.loads(raw)
    finally:
        conn.close()


def _post(base: str, path: str, fields: dict[str, str]) -> tuple[int, dict[str, Any]]:
    body = urllib.parse.urlencode(fields).encode("utf-8")
    headers = {"Content-Type": "application/x-www-form-urlencoded",
               "Accept": "application/json", "X-CSRF-Token": CSRF}
    conn = http.client.HTTPConnection(base, timeout=30)
    try:
        conn.request("POST", path, body=body, headers=headers)
        resp = conn.getresponse()
        raw = resp.read().decode("utf-8", "replace")
        return resp.status, json.loads(raw)
    finally:
        conn.close()


def test_http_readers_and_run_endpoint_refuse_unsafe_sid(tmp_path: pathlib.Path) -> None:
    root = _workspace(tmp_path)
    with _server(root) as base:
        for path in ("/api/run/..%5C..%5Csecret",
                     "/api/run/..%5C..%5Csecret/events",
                     "/api/chat?sid=..%5C..%5Csecret",
                     "/api/run-digest?sid=..%5C..%5Csecret"):
            code, body = _get(base, path)
            assert code == 200, (path, code, body)
            assert body.get("tri") == "unreadable", (path, body)
            assert "sid 不是安全的会话号" in str(body.get("reason") or ""), (path, body)
            assert "outside-run" not in json.dumps(body, ensure_ascii=False), (
                path, "HTTP 读到了工作区外事件")

        # 写面：非法 sid 在 `speak` 之前 400；审计行照留；零 argv/零进程。
        code, body = _post(base, "/api/run",
                           {"task": "审一遍", "confirm": "1", "dry_run": "1",
                            "sid": "../evil"})
        assert code == 400, (code, body)
        assert "sid 不是安全的会话号" in str(body.get("reason") or ""), body
        assert "argv" not in (body.get("extra") or {}), body
        actions = [json.loads(x) for x in
                   (root / "web-actions.jsonl").read_text(encoding="utf-8").splitlines()
                   if x.strip()]
        assert any(r.get("endpoint") == "/api/run" and r.get("ok") is False
                   for r in actions), actions

        # 正控：合法 sid 的试运行照常回 argv。
        code, body = _post(base, "/api/run",
                           {"task": "审一遍", "confirm": "1", "dry_run": "1",
                            "sid": "2026-11-21b"})
        assert code == 200 and body.get("ok") is True, (code, body)
        argv = body["extra"]["argv"]
        assert argv[argv.index("--sid") + 1] == "2026-11-21b", argv
        # `/api/task` 既有规则（空/非法 sid 400）不变。
        code, body = _post(base, "/api/task",
                           {"body": "看引文", "confirm": "1", "sid": "../evil"})
        assert code == 400 and "sid 不是安全的会话号" in str(body.get("reason") or ""), (
            code, body)
