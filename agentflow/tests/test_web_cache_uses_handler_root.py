# -*- coding: utf-8 -*-
"""网页的「当前缓存」读的是正在跑的那一趟，不是 Web 进程自己的 Lean 开关。

## 现场（2026-12-18）

真机从工作区目录里用 `AGENTFLOW_LEAN_ENABLED=1` 起跑；`serve web` 另起一个只读进程
（没带 Lean 环境变量、也没带 `--root`；根由 `_nearest_workspace` 解析出来放在
`handler.root`）。页面显示「非 Lean 版缓存 p398 · 11/12」而真机日志是「Lean 版缓存
p398 · 12/12」——两边读数分家。

根因：`webui.cacheface.handle_cache_status` 已经拿到 `root = Path(handler.root)`，却调用
不带参数的 `_status()`；`cachectl.workspace_root()` 只看「显式 root / 环境变量
AGENTFLOW_WORKSPACE_ROOT / argv --root」，web 从工作区 cwd 起时三者都没有 ⇒
`run_record_reading` 返回 `workspace_root_unknown` ⇒ 退回本进程开关（off）。而
`runs/cache-active-<sid>.json` 明明写着 `lean_enabled: true`。

## 判据（全部走真的 `webui.serve` + HTTP `/api/cache`）

| # | 判据 | 反真空 |
|---|---|---|
| a | 工作区有 `cache-active-*.json`（lean=true），Web 进程开关 off、且没有 AGENTFLOW_WORKSPACE_ROOT / argv --root ⇒ `/api/cache` 的 `active` 是 `source=run`、`lean=true`、`tier=on`、文本「Lean 版缓存」 | 不把 `handler.root` 传给 `cachectl.status` ⇒ 退回 process/off（红） |
| b | 反向：记录 lean=false、Web 进程开关 on ⇒ `source=run`、`lean=false`、`tier=off`、文本「非 Lean 版缓存」 | 只按本进程开关 ⇒ 错显 on（红） |
| c | 工作区没有运行记录 ⇒ 仍按本进程开关（source=process）；不冒充 run | 把无记录也硬说成 run ⇒ 红 |
"""
from __future__ import annotations

import json
import os
import pathlib
import threading
import urllib.request
from contextlib import contextmanager
from typing import Any, Iterator

import pytest

from agentflow import agent_prompts as AP
from agentflow import cachectl as C


@contextmanager
def _server(root: pathlib.Path) -> Iterator[str]:
    from agentflow import webui as W

    srv = W.serve(root, host="127.0.0.1", port=0, allow_writes=False)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        yield f"http://127.0.0.1:{srv.server_address[1]}"
    finally:
        srv.shutdown()
        srv.server_close()
        th.join(timeout=5.0)


def _get(base: str, path: str) -> tuple[int, dict[str, Any]]:
    with urllib.request.urlopen(base + path, timeout=15) as resp:
        return int(resp.status), json.loads(resp.read().decode("utf-8"))


def _ws(tmp_path: pathlib.Path) -> pathlib.Path:
    ws = tmp_path / "ws-web-root"
    (ws / "runs").mkdir(parents=True, exist_ok=True)
    (ws / "sessions").mkdir(parents=True, exist_ok=True)
    return ws


def _record(ws: pathlib.Path, *, lean: bool, sid: str = "webroot-1") -> None:
    (ws / "runs" / f"cache-active-{sid}.json").write_text(json.dumps({
        "schema": 1, "kind": "cache_active", "sid": sid, "at": "2026-12-18T13:54:09Z",
        "lean_enabled": bool(lean), "tier": "on" if lean else "off",
        "prompt_version": str(AP.PROMPT_VERSION), "pid": os.getpid(),
        "workspace_root": str(ws)}, ensure_ascii=False), encoding="utf-8")
    # 还活着的进程登记 ⇒ record_state=running（与真机起跑时的形态相同）
    (ws / "runs" / f"M-{sid}.pid").write_text(json.dumps({
        "pid": os.getpid(), "role": "M", "sid": sid,
        "started_at": "2026-12-18T21:54:10+08:00", "ppid": os.getppid()},
        ensure_ascii=False), encoding="utf-8")


@pytest.fixture(autouse=True)
def _no_ambient_root(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AGENTFLOW_WORKSPACE_ROOT", raising=False)
    # 网页进程的命令行（pytest）里没有 --root；测试进程的开关由每条用例自己钉
    assert not C.workspace_root(None), "夹具前提：没有显式/环境/argv 的 root"


def test_a_web_cache_reads_the_running_record_even_when_server_process_switch_is_off(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ws = _ws(tmp_path)
    _record(ws, lean=True, sid="webroot-1")
    monkeypatch.setattr(C, "_lean_now", lambda: False)  # Web 进程开关是关的
    with _server(ws) as base:
        code, got = _get(base, "/api/cache")
    assert code == 200, got
    active = dict(got.get("active") or {})
    assert active.get("source") == "run", active
    assert active.get("lean") is True, active
    assert active.get("tier") == "on", active
    assert active.get("record_sid") == "webroot-1", active
    assert "Lean 版缓存" in str(active.get("text") or ""), active
    assert "按本进程开关" not in str(active.get("text") or ""), active
    assert "正在跑的那一趟 webroot-1" in str(active.get("text") or ""), active


def test_b_web_cache_reads_the_record_even_when_server_process_switch_is_on(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ws = _ws(tmp_path)
    _record(ws, lean=False, sid="webroot-off")
    monkeypatch.setattr(C, "_lean_now", lambda: True)  # Web 进程开关是开的
    with _server(ws) as base:
        code, got = _get(base, "/api/cache")
    assert code == 200, got
    active = dict(got.get("active") or {})
    assert active.get("source") == "run", active
    assert active.get("lean") is False, active
    assert active.get("tier") == "off", active
    assert "非 Lean 版缓存" in str(active.get("text") or ""), active
    assert "正在跑的那一趟 webroot-off" in str(active.get("text") or ""), active


def test_c_without_a_run_record_web_still_falls_back_to_the_process_switch(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ws = _ws(tmp_path)
    monkeypatch.setattr(C, "_lean_now", lambda: True)
    with _server(ws) as base:
        code, got = _get(base, "/api/cache")
    assert code == 200, got
    active = dict(got.get("active") or {})
    assert active.get("source") == "process", active
    assert active.get("lean") is True and active.get("tier") == "on", active
    assert "按本进程开关" in str(active.get("text") or ""), active
