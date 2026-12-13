# -*- coding: utf-8 -*-
"""判据：绑完自证的存活判据是"端口能应答"，不是"最重的读数能在 5 秒内算完"。

## 真机（2026-12-12，复现两次）

`agentflow serve web` 绑完端口后打自己的 `/api/state` 自证，默认 5 秒超时。工作区
一大（真机 `my-research-3`：`sessions/*.jsonl` 39.9 MB），构造一次快照超过 5 秒
⇒ 自证判"打不通" ⇒ 服务自己退出 1。用户侧看到的是页面「请求没发出去：
TypeError: Failed to fetch」与「SSE 没接上，轮询也连续失败」—— 根因在服务端，
不在浏览器。

## 这一组守什么（成对，真跑）

| # | 判据 | 改前 |
|---|---|---|
| ① | 廉价端点正常、`/api/state` 慢 6 秒 ⇒ 自证通过、服务不退、`self_check.slow=true`、日志写"慢" | 5 秒超时 ⇒ 退出 1 |
| ② | 端口真的没人应答 ⇒ 自证失败、`run()` 退出 1（行为不许变） | 同 |
| ③ | 反真空：把探针改回 `/api/state`、慢算失败 ⇒ ① 红（服务又自己退出） | —— |
| ④ | `/api/ping` 是常量应答：把 `state.snapshot` 打桩成"一调就崩"它也照样 200 | 改前没有这条端点 |

"慢"这一档是 2026-12-12 业主口径：连上了但慢 ⇒ 不退出、读数记 `slow（N 秒）`；
真连不上（连接被拒/超时）⇒ 失败并退出；没查成 ⇒ `unknown`（日志写"没查成"）。
三条不许互相顶替，尤其不许把"慢"写成"打不通"。
"""
from __future__ import annotations

import io
import pathlib
import socket
import sys
import threading
import time

import pytest

from agentflow.webui import readers as RD
from agentflow.webui import server as WS

#: 慢读数等待的上限（秒）：`/api/state` 打桩 6 秒、自证读它 5 秒 ⇒ 5 秒出头应当写账。
_WAIT_SEC = 30.0


# ====================================================================== 夹具
def _ws(tmp_path: pathlib.Path) -> pathlib.Path:
    """最小工作区（`data/` 在盘上就够了：`/api/state` 与 ping 都不要求更多）。"""
    ws = tmp_path / "ws"
    (ws / "data").mkdir(parents=True)
    return ws


def _slow_state(monkeypatch: pytest.MonkeyPatch, seconds: float = 6.0) -> None:
    """把 `/api/state` 的处理器换成"先等 seconds 秒再照原样算"（真慢端点）。

    为什么用真 `time.sleep`、不用忙等：这一档模拟的是"构造快照要读一大段盘"的
    等待。忙等会占住 GIL，连廉价端点都会被一起拖慢 —— 那测的就不是"重端点慢、
    廉价端点正常"这个现场了，判据会变成假绿（什么都慢，自然也看不出慢在哪）。
    """
    orig = RD.HANDLERS["handle_state"]

    def _slow(handler, params, query):  # noqa: ANN001 - 与子表 handler 签名一致
        time.sleep(seconds)
        return orig(handler, params, query)

    monkeypatch.setitem(RD.HANDLERS, "handle_state", _slow)


def _spy_serve(monkeypatch: pytest.MonkeyPatch) -> dict:
    """记下 `run()` 自己起的那个服务器（要在它身上读 `self_check` / 收尾）。"""
    holder: dict = {}
    real = WS.serve

    def _serve(*args, **kwargs):  # noqa: ANN001 - 透传
        srv = real(*args, **kwargs)
        holder["srv"] = srv
        return srv

    monkeypatch.setattr(WS, "serve", _serve)
    return holder


class _Captured:
    """stdout / stderr 的替身（`run()` 的 URL 与两行自证读数都从这里读）。"""

    def __init__(self) -> None:
        self.out = io.StringIO()
        self.err = io.StringIO()


def _run_in_thread(argv: list[str], box: dict) -> threading.Thread:
    """在后台线程里跑 `run()`（它自己会进 `serve_forever()`，不返回）。"""

    def _target() -> None:
        try:
            box["code"] = WS.run(list(argv))
        except BaseException as exc:  # noqa: BLE001 - 交给调用方断言
            box["error"] = exc

    th = threading.Thread(target=_target, daemon=True)
    th.start()
    return th


def _wait_until(predicate, *, timeout: float, what: str) -> bool:
    """忙等到 predicate 为真（返回 True）或超时（False）。"""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return predicate()


class _FakeServer:
    """只满足 `run()` 要的那个形状（不绑端口）：端口是一个真没人听的号。

    为什么不直接起真服务器再弄死它：`run()` 不把 `srv` 交给外面，而"端口真的没
    人应答"这一档要的正是"我们的进程没有 listener"。用一个不绑端口的壳，自证打的
    仍是真 HTTP（`127.0.0.1:<死号>`），失败原因与真机那一档逐字同源。
    """

    daemon_threads = True

    def __init__(self, port: int) -> None:
        self.server_address = ("127.0.0.1", int(port))
        self.self_check: dict = {}
        self.closed = False
        self._stopped = threading.Event()

    def serve_forever(self) -> None:
        self._stopped.wait(30.0)

    def shutdown(self) -> None:
        self._stopped.set()

    def server_close(self) -> None:
        self.closed = True


def _dead_port() -> int:
    """一个刚被关掉、当前没人听的端口号。"""
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])
    finally:
        probe.close()


# ====================================================================== ④ 廉价端点
def test_the_ping_probe_answers_without_touching_the_workspace(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """`/api/ping` 是常量应答：把 `state.snapshot` 打桩成"一调就崩"它也照样 200。

    这一条钉住"廉价"这个词的机器含义：ping 不读盘、不构造快照。改前它不存在，
    自证只能打 `/api/state`（那条端点必然调 `snapshot`）。
    """
    ws = _ws(tmp_path)
    srv = WS.serve(ws, host="127.0.0.1", port=0)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        from agentflow.webui import state as ST

        def _boom(*args, **kwargs):  # noqa: ANN001 - 桩
            raise AssertionError("/api/ping 不该构造快照（它必须是常量应答）")

        monkeypatch.setattr(ST, "snapshot", _boom)
        url = f"http://127.0.0.1:{int(srv.server_address[1])}/"
        got = WS.verify_serving(url, root=ws)
        assert got["state"] == "ok", got
        assert got["probe"] == "/api/ping", got
        assert got["code"] == 200, got
        assert got["root"] == str(ws.resolve()), got
        assert got["slow"] is False, got
    finally:
        srv.shutdown()
        srv.server_close()
        th.join(timeout=5)


# ====================================================================== ① 慢 ≠ 打不通
def test_a_slow_state_read_does_not_kill_the_service(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """①：`/api/state` 慢 6 秒、ping 正常 ⇒ 自证通过、服务不退、读数 `slow=true`。"""
    ws = _ws(tmp_path)
    _slow_state(monkeypatch, 6.0)
    holder = _spy_serve(monkeypatch)
    cap = _Captured()
    monkeypatch.setattr(sys, "stdout", cap.out)
    monkeypatch.setattr(sys, "stderr", cap.err)
    box: dict = {}
    th = _run_in_thread(["--root", str(ws), "--port", "0", "--json"], box)
    srv = None
    try:
        got = _wait_until(lambda: "慢" in cap.err.getvalue() or not th.is_alive(),
                          timeout=_WAIT_SEC, what="自证慢读数")
        srv = holder.get("srv")
        text = cap.err.getvalue()
        assert got, (f"{_WAIT_SEC} 秒内没等到自证读数："
                     f"stdout={cap.out.getvalue()[-400:]!r} "
                     f"stderr={text[-1200:]!r}")
        assert th.is_alive(), (
            "自证把服务停了（run() 已返回）—— 慢被当成失败了。"
            f"box={box!r} stderr={text[-2000:]!r}")
        assert "慢" in text, text[-2000:]
        assert "打不通" not in text, (
            "日志把'慢'写成了'打不通'：" + text[-2000:])
        assert "退出 1" not in text, text[-2000:]
        reading = dict(getattr(srv, "self_check", {}) or {})
        assert reading.get("state") == "ok", reading
        assert reading.get("slow") is True, reading
        assert reading.get("slow_endpoint") == WS.SELF_CHECK_READ_PATH, reading
        assert float(reading.get("slow_seconds") or 0.0) >= 4.0, reading
        read = dict(reading.get("read") or {})
        assert read.get("state") == "slow", reading
        assert WS.self_check_passed(reading) is True, reading
    finally:
        if srv is None:
            srv = holder.get("srv")
        if srv is not None:
            try:
                srv.shutdown()
            except Exception:  # noqa: BLE001 - 收尾不改结论
                pass
            try:
                srv.server_close()
            except Exception:  # noqa: BLE001
                pass
        th.join(timeout=_WAIT_SEC)
    assert box.get("error") is None, box
    assert box.get("code") == 0, box


# ====================================================================== ② 真连不上
def test_a_dead_port_fails_the_self_check_and_run_exits_1(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """②：端口真的没人应答 ⇒ `unknown`（日志"打不通"）、`run()` 退出 1（行为不变）。"""
    port = _dead_port()
    dead_url = f"http://127.0.0.1:{port}/"
    dead = WS.verify_serving(dead_url, root=tmp_path, timeout=1.0)
    assert dead["state"] == "unknown", dead
    assert dead["slow"] is False, dead
    assert "打不通" in str(dead["reason"]), dead
    assert WS.self_check_passed(dead) is False, dead

    # `run()` 的收场：把 `serve()` 换成一个不绑端口的壳，端口就是上面那个死号。
    # 自证打的仍是真 HTTP（连接被拒），只是我们的进程里没有 listener。
    monkeypatch.setattr(WS, "SELF_CHECK_DEADLINE_SEC", 0.6)
    fake = _FakeServer(port)
    monkeypatch.setattr(WS, "serve", lambda *a, **k: fake)
    cap = _Captured()
    monkeypatch.setattr(sys, "stdout", cap.out)
    monkeypatch.setattr(sys, "stderr", cap.err)
    code = WS.run(["--root", str(tmp_path), "--port", "0", "--json"])
    text = cap.err.getvalue()
    assert code == 1, (code, text)
    assert "自证没过" in text, text
    assert "打不通" in text, text
    assert "退出 1" in text, text
    assert fake.closed is True, "自证失败之后没有关服务器"


# ====================================================================== ③ 反真空
def test_negative_control_the_old_probe_would_kill_the_service(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """③：把探针改回 `/api/state`、且"慢"算失败 ⇒ ① 红（服务又自己退出 1）。

    模拟的是改前那一版的两个事实（不是另写一份实现）：探最重的端点，且只有 `ok`
    放行。同一套慢端点夹具下，① 的"通过 / 不退 / `state=ok`"三条会同时不成立。
    """
    ws = _ws(tmp_path)
    _slow_state(monkeypatch, 6.0)
    monkeypatch.setattr(WS, "SELF_CHECK_PROBE_PATH", "/api/state")
    monkeypatch.setattr(WS, "SELF_CHECK_ALIVE_STATES", frozenset({"ok"}))
    holder = _spy_serve(monkeypatch)
    cap = _Captured()
    monkeypatch.setattr(sys, "stdout", cap.out)
    monkeypatch.setattr(sys, "stderr", cap.err)
    box: dict = {}
    th = _run_in_thread(["--root", str(ws), "--port", "0", "--json"], box)
    srv = None
    try:
        ended = _wait_until(lambda: not th.is_alive(), timeout=_WAIT_SEC,
                            what="改前形态自行退出")
        srv = holder.get("srv")
        text = cap.err.getvalue()
        assert ended, f"改前形态没有退出，① 的分辨力无从谈起：stderr={text[-2000:]!r}"
        assert box.get("code") == 1, (box, text[-2000:])
        reading = dict(getattr(srv, "self_check", {}) or {})
        assert reading.get("state") == "slow", reading
        assert reading.get("slow") is True, reading
        assert WS.self_check_passed(reading) is False, (
            "改前形态下 `self_check_passed` 仍为真 ⇒ ① 的判据与实现脱钩")
        assert "退出 1" in text, text[-2000:]
    finally:
        if srv is None:
            srv = holder.get("srv")
        if srv is not None:
            try:
                srv.shutdown()
            except Exception:  # noqa: BLE001
                pass
            try:
                srv.server_close()
            except Exception:  # noqa: BLE001
                pass
        th.join(timeout=_WAIT_SEC)
    assert box.get("error") is None, box
