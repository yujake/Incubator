"""多页面读盘超时的三条判据：singleflight、读快照、隐藏页停止轮询。

2026-12-19 真机现场：六个页面同时开着，老前端在每条 SSE 事件上重取
`/api/cache`、`/api/live`、`/api/chat`、`/api/budget`，单进程 web 的 CPU/GIL
被打满；`/api/package` 冷调用 12–25s，被排到 15s 前端超时之上。
"""
from __future__ import annotations

import threading
import time
import pathlib

from agentflow import readscope
from agentflow import v_streak
from agentflow.webui import facecache


ROOT = pathlib.Path(__file__).resolve().parents[1]


def _root(tmp_path: pathlib.Path) -> pathlib.Path:
    root = tmp_path / "ws"
    (root / "data").mkdir(parents=True)
    return root


def test_a_concurrent_misses_share_one_compute_and_one_read_scope(
        tmp_path: pathlib.Path) -> None:
    facecache.clear_cache()
    root = _root(tmp_path)
    started = threading.Event()
    release = threading.Event()
    calls: list[int] = []
    seen_scope: list[bool] = []

    def compute() -> dict:
        calls.append(1)
        seen_scope.append(readscope.current() is not None)
        started.set()
        assert release.wait(5.0)
        return {"tri": "computed", "n": 1}

    out: dict[int, tuple[dict, dict]] = {}

    def run(i: int) -> None:
        out[i] = facecache.cached_face("package", root, {}, compute)

    t1 = threading.Thread(target=run, args=(1,))
    t2 = threading.Thread(target=run, args=(2,))
    t1.start()
    assert started.wait(5.0)
    t2.start()
    time.sleep(0.15)
    release.set()
    t1.join(5.0)
    t2.join(5.0)
    assert not t1.is_alive() and not t2.is_alive()
    assert len(calls) == 1, calls
    assert seen_scope == [True], seen_scope
    assert out[1][0] == out[2][0] == {"tri": "computed", "n": 1}
    assert out[1][1]["hit"] is False and out[2][1]["hit"] is True
    facecache.clear_cache()


def test_b_a_failed_leader_releases_waiters_and_the_slot(tmp_path: pathlib.Path) -> None:
    facecache.clear_cache()
    root = _root(tmp_path)
    started = threading.Event()
    release = threading.Event()
    calls: list[int] = []
    errors: list[BaseException] = []

    def boom() -> dict:
        calls.append(1)
        started.set()
        assert release.wait(5.0)
        raise RuntimeError("boom")

    def run() -> None:
        try:
            facecache.cached_face("package", root, {}, boom)
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    t1 = threading.Thread(target=run)
    t2 = threading.Thread(target=run)
    t1.start()
    assert started.wait(5.0)
    t2.start()
    time.sleep(0.1)
    release.set()
    t1.join(5.0)
    t2.join(5.0)
    assert not t1.is_alive() and not t2.is_alive()
    assert len(calls) == 1, calls
    assert [type(e).__name__ for e in errors] == ["RuntimeError", "RuntimeError"], errors
    # 失败不占坑：下一次调用重新现算并成功。
    got = facecache.cached_face("package", root, {}, lambda: {"tri": "computed", "n": 2})
    assert got[0] == {"tri": "computed", "n": 2}
    assert got[1]["hit"] is False
    facecache.clear_cache()


def test_c_ledger_fingerprint_is_scanned_once_per_read_scope(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    root = _root(tmp_path)
    (root / "verifications").mkdir()
    (root / "verifications" / "a.jsonl").write_text("", encoding="utf-8")
    calls: list[int] = []
    real = v_streak._ledger_fingerprint

    def counted(r):
        calls.append(1)
        return real(r)

    monkeypatch.setattr(v_streak, "_ledger_fingerprint", counted)
    monkeypatch.setattr(v_streak, "_SIGN_FAULT_INDEX", {})
    with readscope.scope():
        v_streak._standing_faults(root)
        v_streak._standing_faults(root)
        v_streak._standing_faults(root)
    assert len(calls) == 1, calls
    # 快照退出后不留账：下一次新读重新取指纹。
    v_streak._standing_faults(root)
    assert len(calls) == 2, calls


def test_d_hidden_pages_stop_refetching_and_visible_ones_are_debounced() -> None:
    src = (ROOT / "ui" / "src" / "live.tsx").read_text(encoding="utf-8")
    assert "document.visibilityState !== \"hidden\"" in src
    assert "visibilitychange" in src
    assert "if (!visible)" in src
    assert "window.setTimeout" in src and "120" in src
    # 构建产物必须已经重建（旧 bundle 没有这套门）。
    built = sorted((ROOT / "src" / "agentflow" / "web" / "static" / "assets").glob("index.*.js"))
    assert built, "前端产物缺失"
    text = built[0].read_text(encoding="utf-8", errors="ignore")
    assert "visibilitychange" in text and "visibilityState" in text


class _BrowserHandler:
    def __init__(self, mode: str = "cors", ua: str = "") -> None:
        self.headers = {}
        if mode:
            self.headers["Sec-Fetch-Mode"] = mode
        if ua:
            self.headers["User-Agent"] = ua


def test_e_browser_polls_are_coalesced_within_the_window_only_for_browser_fetches() -> None:
    facecache._clear_browser_polls()
    calls: list[int] = []

    def compute() -> dict:
        calls.append(1)
        return {"n": len(calls)}

    h = _BrowserHandler("cors")
    a = facecache.browser_poll(h, ("live", "x"), compute, ttl_s=10.0)
    b = facecache.browser_poll(h, ("live", "x"), compute, ttl_s=10.0)
    assert a == b == {"n": 1}
    assert len(calls) == 1, calls
    # 窗口外重新算。
    c = facecache.browser_poll(h, ("live", "x"), compute, ttl_s=-1.0)
    assert c == {"n": 2} and len(calls) == 2
    # Python/CLI 不带 Sec-Fetch-Mode：每次都现算，不受窗口影响。
    plain = _BrowserHandler("")
    facecache.browser_poll(plain, ("live", "x"), compute, ttl_s=10.0)
    facecache.browser_poll(plain, ("live", "x"), compute, ttl_s=10.0)
    assert len(calls) == 4, calls
    # 老页面只有 Mozilla UA、没有 Sec-Fetch-Mode 时也按浏览器合并。
    old = _BrowserHandler("", "Mozilla/5.0")
    facecache.browser_poll(old, ("live", "y"), compute, ttl_s=10.0)
    facecache.browser_poll(old, ("live", "y"), compute, ttl_s=10.0)
    assert len(calls) == 5, calls
    facecache._clear_browser_polls()


def test_f_sse_state_snapshot_is_shared_for_the_same_watch_signature(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    from agentflow.webui import readers, sse

    root = _root(tmp_path)
    calls: list[int] = []

    def fake_state_face(r, sid=None):
        calls.append(1)
        return {"snapshot": {"n": len(calls), "root": str(r)}}

    monkeypatch.setattr(readers, "state_face", fake_state_face)
    sse._SNAP_CACHE.clear()
    sse._SNAP_FLIGHTS.clear()
    sig = {"C:/w/sessions/a.jsonl": (10, 100)}
    a = sse._snapshot_payload(root, sig)
    b = sse._snapshot_payload(root, dict(sig))
    assert a == b
    assert len(calls) == 1, calls
    c = sse._snapshot_payload(root, {"C:/w/sessions/a.jsonl": (11, 101)})
    assert c != a and len(calls) == 2, calls
    # 没有签名（测试/进程内直接调）仍逐次现算，不跨调用缓存。
    sse._snapshot_payload(root)
    sse._snapshot_payload(root)
    assert len(calls) == 4, calls
    sse._SNAP_CACHE.clear()


def test_g_sse_state_frame_bytes_are_serialized_once_per_watch_signature(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    from agentflow.webui import readers, sse

    root = _root(tmp_path)
    monkeypatch.setattr(readers, "state_face",
                        lambda r, sid=None: {"snapshot": {"n": 1}})
    serialized: list[int] = []
    real_format = sse.format_event

    def counted(**kw):
        serialized.append(1)
        return real_format(**kw)

    monkeypatch.setattr(sse, "format_event", counted)
    sse._SNAP_CACHE.clear()
    sse._SNAP_FLIGHTS.clear()
    sig = {"C:/w/sessions/a.jsonl": (10, 100)}
    a = sse._state_frame(root, sig)
    b = sse._state_frame(root, dict(sig))
    assert a == b and a.startswith(b"event: state")
    assert len(serialized) == 1, serialized
    sse._state_frame(root, {"C:/w/sessions/a.jsonl": (11, 101)})
    assert len(serialized) == 2, serialized
    sse._SNAP_CACHE.clear()
