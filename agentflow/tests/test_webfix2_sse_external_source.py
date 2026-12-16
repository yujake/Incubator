# -*- coding: utf-8 -*-
"""WEBFIX2 · F3：外部进程（= 真机上的 M）写的东西要能推上开着的页面。

## 这一份守什么

审计 `temp/webui-audit/AUDIT-REPORT.md` 的 F3：`webui/sse.py` 只接进程内的四个钩子
（`sessions.append` / `userio.ask_user` / `userio.answer_question` / `stopctl`），而真机上
M 是另一个进程（`run-agent` 是 detached 子进程）—— 于是它写的提问、叫停、进度
一帧都不会上页面（实测 4 秒内 0 帧，`temp/webui-audit/sse-frames.txt`）。

修法是给 `/api/stream` 加一条外部事实源：每条流在已有的循环里按 `watch_sec` 看一次
盘上三处（`sessions/*.jsonl` 尾部 / `.agentflow-stop` / `web-actions.jsonl`），只读
"上次之后新增的那一段"（记 offset，不做全表扫）。这一份把那件事的六条钉住：

| 判据 | 钉的是 | 改坏之后的样子 |
|---|---|---|
| a | 外部进程写一条 `user_question` ⇒ ≤2 s 内流里出现 `question` 帧 | 真机 M 提问，页面永远不刷（审计的 0 帧） |
| b | 反真空：把 `watch_face` 打桩成常量 ⇒ 同样的外部写回到 0 帧 | 判据可以靠别的东西变绿（心跳 / 巧合） |
| c | 增量：只读新增字节，第二拍 0 帧、两行合并成一条 `state` | 每拍全表扫 / 每行一帧（真机会卡死） |
| d | 一次写 400 KB ⇒ 仍然只出一条 `state`（有上限，且合并） | 一口气读 14 MB 会话进内存 |
| e | 外部进程落停机开关 ⇒ 出现 `stop` 帧 + `state` 帧 | M 叫停，用户在页面上看不见 |
| f | 连上之前就写好的那条问 ⇒ 首帧快照里已经有它，不补发 `question` 帧 | 每次刷新都把历史问题重放一遍 |

## 为什么判据就按生产节拍（0.5 s）跑，不调快

把轮询周期调到 0.01 s 能让判据跑得更快，但那样"≤2 s 出现帧"这句话就不再是在量生产的
那一条路径了。这里刻意用缺省的 `WATCH_SEC`（0.5 s）：判据量的就是"页面开着、盘上被另一个
进程写了一条"时的真实延迟（实测 0.47 s，见 `temp/webfix2/after.txt`）。
"""
from __future__ import annotations

import json
import pathlib
import socket
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from typing import Any, Iterator

import pytest

from agentflow import sessions as SS
from agentflow import userio as U
from agentflow import webui as W
from agentflow.store import Store
from agentflow.webui import sse, sse_external

#: 交付包根（`agentflow/`）—— 外部进程要以它为 `PYTHONPATH`，才 import 得到同一个产品。
REPO = pathlib.Path(__file__).resolve().parents[1]
SRC = REPO / "src"

#: 外部进程写完到帧出现的上限（秒）。审计 F3 的验收口径就是这一格。
FRAME_DEADLINE_SEC = 2.0

#: 生产档的轮询周期（秒）—— 判据不覆盖它，量的是同一档（见模块 docstring）。
#:
#: 用 `getattr` 而不是直接读：这一份判据要能在改前那棵树上导入
#: （`temp/webfix2/redcheck/`），否则它在改前红的是"没有这个常量"而不是"0 帧"。
WATCH_SEC = float(getattr(sse, "WATCH_SEC", 0.5))


# ---------------------------------------------------------------- 夹具
def _workspace(tmp: pathlib.Path) -> pathlib.Path:
    """一份最小的、`init` 过的工作区（台账在盘上，会话目录可以有也可以没有）。"""
    root = tmp / "ws"
    root.mkdir()
    Store(root).init()
    return root


def _ask_outside(root: pathlib.Path, *, qid: str, sid: str = "s1") -> subprocess.CompletedProcess:
    """另一个进程写一条 `user_question`（真机 M 提问的真实形态）。"""
    code = (
        "import sys; sys.path.insert(0, %r);"
        "from agentflow import userio as U;"
        "o = U.ask_user(%r, role='M', question='外部进程提的问：先做哪一维？',"
        "               options=['甲', '乙'], qid=%r, wait=False, sid=%r);"
        "print(o.state)"
    ) % (str(SRC), str(root), qid, sid)
    return subprocess.run([sys.executable, "-B", "-c", code], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=120)


def _stop_outside(root: pathlib.Path) -> subprocess.CompletedProcess:
    """另一个进程落停机开关（M 叫停的真实形态）。"""
    code = ("import sys; sys.path.insert(0, %r);"
            "from agentflow import stopctl as SC;"
            "p, o = SC.request_stop_detail(%r, reason='external-m', by='M');"
            "print(o)") % (str(SRC), str(root))
    return subprocess.run([sys.executable, "-B", "-c", code], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=120)


class _Stream:
    """一条真实 HTTP 的 SSE 流：后台线程按 `event:` / `data:` 收帧（带绝对时刻）。"""

    def __init__(self, host: str, port: int) -> None:
        self.frames: list[tuple[float, str, dict]] = []
        self._lock = threading.Lock()
        self._closed = threading.Event()
        self.sock = socket.create_connection((host, port), timeout=30)
        self.sock.sendall(f"GET /api/stream HTTP/1.1\r\nHost: {host}:{port}\r\n"
                          "Accept: text/event-stream\r\n\r\n".encode("ascii"))
        self._thread = threading.Thread(target=self._read, daemon=True)
        self._thread.start()

    def _read(self) -> None:
        buf = b""
        while not self._closed.is_set():
            try:
                chunk = self.sock.recv(65536)
            except OSError:
                break
            if not chunk:
                break
            buf += chunk
            while b"\n\n" in buf:
                raw, _, buf = buf.partition(b"\n\n")
                kind, data = "", ""
                for line in raw.decode("utf-8", "replace").splitlines():
                    if line.startswith("event:"):
                        kind = line.split(":", 1)[1].strip()
                    elif line.startswith("data:"):
                        data = line.split(":", 1)[1].strip()
                if not kind:
                    continue
                try:
                    payload = json.loads(data) if data else {}
                except ValueError:
                    payload = {}
                with self._lock:
                    self.frames.append((time.monotonic(), kind, payload))

    def wait_for(self, kinds: tuple[str, ...], *, seconds: float) -> tuple[float, str, dict] | None:
        deadline = time.monotonic() + seconds
        seen = 0
        while time.monotonic() < deadline:
            with self._lock:
                rows = list(self.frames[seen:])
                seen = len(self.frames)
            for at, kind, payload in rows:
                if kind in kinds:
                    return at, kind, payload
            time.sleep(0.02)
        return None

    def kinds_after(self, mark: float) -> list[str]:
        with self._lock:
            return [kind for at, kind, _p in self.frames
                    if at >= mark and kind != "heartbeat"]

    def kinds_all(self) -> list[str]:
        """连上以来收到的全部非心跳帧（按到达顺序；不按墙钟切窗口）。

        为什么 f 条用它而不用 `kinds_after(now - 3*WATCH_SEC - 0.3)`：那个窗口起点
        是按 `time.sleep` 的名义时长算的，而本机 `time.sleep(1.8)` 实测会早醒
        约 3 ms（与 AGENTS.md R5 记录的是同一种早醒）—— 早醒的那几毫秒会把首帧
        自己算进窗口。2026-11-23 全量 8 分片那次假红就是这样：窗口里唯一一帧是
        `state`、相对首帧 `rel=0.000`，而窗口起点比它早 3 ms（读数见
        `temp/flakefix/REPORT.md`）。数"连上以来的帧"不受睡眠精度影响。
        """
        with self._lock:
            return [kind for _at, kind, _p in self.frames if kind != "heartbeat"]

    def close(self) -> None:
        self._closed.set()
        try:
            self.sock.close()
        except OSError:
            pass


@contextmanager
def _server(root: pathlib.Path) -> Iterator[tuple[str, int]]:
    """起一台真服务（临时端口），并把这一代广播器的轮询周期调快。

    为什么先 `reset_default_broadcaster` 再 `serve()`：`serve()` 只在"这一代还没开"时
    才自己开一代（`sse.serving()` 为假）；我们先开了，它就沿用它 —— 于是轮询周期
    停在缺省那档，而 `serve()` 不会顺手装那四个进程内钩子（这一份判据要量的正是
    没有钩子那一半）。
    """
    sse.reset_default_broadcaster(heartbeat_sec=30.0)
    srv = W.serve(root, host="127.0.0.1", port=0, csrf_token="webfix2token00000001")
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    host, port = srv.server_address[0], int(srv.server_address[1])
    try:
        yield host, port
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=10.0)
        sse.close_all()


# ====================================================================== a 正控
def test_an_external_process_question_reaches_the_open_stream(
        tmp_path: pathlib.Path) -> None:
    """a：另一个进程写一条 `user_question` ⇒ ≤2 s 内流里出现 `question` 帧。

    改前读数（审计 F3 + `temp/webfix2/before.txt`）：4.0 s 内 0 帧。
    """
    root = _workspace(tmp_path)
    with _server(root) as (host, port):
        stream = _Stream(host, port)
        try:
            first = stream.wait_for(("state",), seconds=10.0)
            assert first is not None, "连上 10 秒都没有首帧（首帧快照那条判据坏了？）"
            time.sleep(0.2)                      # 让 baseline 落定
            ran = _ask_outside(root, qid="qext01")
            assert ran.returncode == 0, (ran.returncode, ran.stdout, ran.stderr[-800:])
            wrote_at = time.monotonic()
            hit = stream.wait_for(("question",), seconds=FRAME_DEADLINE_SEC)
            assert hit is not None, (
                "外部进程写完 {}s 内流里没有 `question` 帧 —— 外部事实源没接上"
                .format(FRAME_DEADLINE_SEC))
            at, kind, payload = hit
            assert kind == "question", (kind, payload)
            assert payload.get("qid") == "qext01", payload
            assert payload.get("sid") == "s1", payload
            assert payload.get("text", "").startswith("外部进程提的问"), payload
            assert at - wrote_at <= FRAME_DEADLINE_SEC, (
                f"延迟 {at - wrote_at:.2f}s 超过 {FRAME_DEADLINE_SEC}s")
        finally:
            stream.close()
    # 盘上事实：那条问真的落在会话里（帧不是凭空来的）
    pending = [q.qid for q in U.pending_questions(root, sid="s1")]
    assert pending == ["qext01"], pending


# ====================================================================== b 反真空
def test_stubbing_the_external_source_brings_the_frames_back_to_zero(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """b（反真空）：把外部事实源打桩成常量 ⇒ 同一次外部写回到 0 帧。

    没有这一条，a 可能靠"心跳 / 别的东西刚好推了一帧"变绿。这里换掉的是
    `sse_external.watch_face`（所有"盘上现在是什么样"的唯一来源，`ExternalWatch.poll`
    在那个模块里解析它）—— 于是增量永远是空的。
    """
    root = _workspace(tmp_path)
    monkeypatch.setattr(sse_external, "watch_face", lambda _root: {})
    with _server(root) as (host, port):
        stream = _Stream(host, port)
        try:
            assert stream.wait_for(("state",), seconds=10.0) is not None
            time.sleep(0.2)
            ran = _ask_outside(root, qid="qext02")
            assert ran.returncode == 0, (ran.returncode, ran.stderr[-800:])
            mark = time.monotonic()
            time.sleep(FRAME_DEADLINE_SEC)
            assert stream.kinds_after(mark) == [], (
                "外部源已经被打桩，流里却还有帧：那这些帧不是它推的")
        finally:
            stream.close()
    # 反真空的另一半：那条问真的落盘了（否则"0 帧"什么都没证明）
    assert [q.qid for q in U.pending_questions(root, sid="s1")] == ["qext02"]


# ====================================================================== c 增量
def test_the_watch_reads_only_the_new_bytes_and_coalesces(tmp_path: pathlib.Path) -> None:
    """c：只读新增字节 —— 第二拍 0 帧；同一拍里两行合并成一条 `state`。

    这一条量的是 `ExternalWatch` 自己（不起服务）：offset 一旦推过去，同一个文件
    就不再被读第二遍；两条"其余"事件只出一条 `state`（真机 M 每一步都写事件，
    每条一帧就等于每步发一份全量快照）。
    """
    root = _workspace(tmp_path)
    sid = "s-watch"
    for step in (1, 2, 3):                       # 连上之前就有的三行
        _p, why = SS.append(root, {"kind": "step", "role": "M", "step": step}, sid=sid)
        assert why == "", why
    watch = sse.ExternalWatch(root)
    assert watch.baseline() >= 1, "baseline 一个文件都没看到 ⇒ 这条判据没有对象"
    assert watch.poll() == [], "baseline 之后的第一次 poll 就报了变化（把历史当新事件？）"

    _p, why = SS.append(root, {"kind": "step", "role": "M", "step": 4}, sid=sid)
    assert why == "", why
    _p, why = SS.append(root, {"kind": "step", "role": "M", "step": 5}, sid=sid)
    assert why == "", why
    frames = watch.poll()
    assert len(frames) == 1, f"两条事件应当合并成一条 state，拿到 {len(frames)} 条"
    assert frames[0].startswith(b"event: state\n"), frames[0][:80]
    body = json.loads(frames[0].decode("utf-8").split("data: ", 1)[1])
    assert body["snapshot"], "state 帧没带快照"

    assert watch.poll() == [], "offset 没推过去：同一段字节被读第二遍"


def test_a_very_large_append_still_yields_one_frame(tmp_path: pathlib.Path) -> None:
    """d：一次写 400 KB ⇒ 仍然只出一条 `state`（有上限，且合并）。

    没有上限时这里会把 400 KB 读进内存再逐行解析；真机上那段会话是 14 MB。
    """
    root = _workspace(tmp_path)
    session = root / "sessions" / "s-big.jsonl"
    session.parent.mkdir(parents=True, exist_ok=True)
    session.write_text("", encoding="utf-8")
    watch = sse.ExternalWatch(root, max_bytes=8192)
    watch.baseline()
    filler = "".join(json.dumps({"kind": "step", "role": "M", "step": n,
                                 "note": "x" * 200}) + "\n" for n in range(1600))
    assert len(filler) > 300_000, len(filler)
    with open(session, "a", encoding="utf-8", newline="\n") as handle:
        handle.write(filler)
    frames = watch.poll()
    assert len(frames) == 1, f"一次大追加应当只出一条帧，拿到 {len(frames)} 条"
    assert frames[0].startswith(b"event: state\n"), frames[0][:80]
    assert watch.poll() == [], "大追加之后 offset 没推过去"


def test_a_single_event_larger_than_the_watch_window_still_yields_state(
        tmp_path: pathlib.Path) -> None:
    """单条事件本身超过窗口时也不许静默（大事件 / 大 payload 真机上存在）。

    改前：`_drain` 只把窗口起点挪到 `size - max_bytes`，返回一句"读到了什么"；
    若窗口起点恰好落在一条超长 JSONL 行的中间，`_jsonl_records` 把它当坏行跳过，
    `poll()` 又没读到任何 kind ⇒ 一帧都不发。模块 docstring 的承诺是"超了也要
    发一条 state（不假装读全了）"。
    """
    root = _workspace(tmp_path)
    sid = "s-big-one"
    session = root / "sessions" / f"{sid}.jsonl"
    session.parent.mkdir(parents=True, exist_ok=True)
    session.write_text("", encoding="utf-8")
    watch = sse.ExternalWatch(root, max_bytes=1024)
    watch.baseline()

    # 正控：窗口内的普通事件仍然按原样出一条 state（不是把每条都当截断）。
    _p, why = SS.append(root, {"kind": "step", "role": "M", "step": 1}, sid=sid)
    assert why == "", why
    small = watch.poll()
    assert len(small) == 1, small
    assert small[0].startswith(b"event: state\n"), small[0][:80]

    # 这一次追加的是一条本身大于窗口的单行事件；窗口起点必然落在它的中间。
    big = {"kind": "agent_step", "role": "M", "text": "x" * 4096}
    with open(session, "a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(big, ensure_ascii=False) + "\n")
    frames = watch.poll()
    assert len(frames) == 1, (
        f"一条大于窗口的单行事件之后应当补一条 state，拿到 {len(frames)} 帧")
    assert frames[0].startswith(b"event: state\n"), frames[0][:80]
    assert watch.poll() == [], "大单事件之后 offset 没推过去"


# ====================================================================== e 外部叫停
def test_an_external_stop_switch_reaches_the_open_stream(tmp_path: pathlib.Path) -> None:
    """e：另一个进程落停机开关 ⇒ ≤2 s 内出现 `stop` 帧（以及一条 `state`）。

    这一条是 F3 里"叫停"那一半：M 叫停时用户正在看的那一页必须自己变。
    """
    root = _workspace(tmp_path)
    with _server(root) as (host, port):
        stream = _Stream(host, port)
        try:
            assert stream.wait_for(("state",), seconds=10.0) is not None
            time.sleep(0.2)
            ran = _stop_outside(root)
            assert ran.returncode == 0, (ran.returncode, ran.stderr[-800:])
            wrote_at = time.monotonic()
            hit = stream.wait_for(("stop",), seconds=FRAME_DEADLINE_SEC)
            assert hit is not None, (
                f"外部进程叫停之后 {FRAME_DEADLINE_SEC}s 内没有 `stop` 帧")
            at, kind, payload = hit
            assert kind == "stop", (kind, payload)
            assert payload.get("requested_by") == "M", payload
            assert at - wrote_at <= FRAME_DEADLINE_SEC, at - wrote_at
            # `stop` 之后必须还有一条 `state`（页面据此把「在飞」面刷新）
            assert stream.wait_for(("state",), seconds=FRAME_DEADLINE_SEC) is not None
        finally:
            stream.close()


# ====================================================================== f 不重放
def test_a_question_written_before_connect_is_not_replayed_as_a_frame(
        tmp_path: pathlib.Path) -> None:
    """f：连上之前就写好的那条问 ⇒ 首帧快照里已经有它，不补发 `question` 帧。

    为什么要这一条：`baseline()` 从"当前大小"起算，历史已经在首帧快照里了。
    若它从 0 起算，每次打开页面都会把整段会话重放一遍（真机 14 MB / 3000 多条事件）。
    """
    root = _workspace(tmp_path)
    before = _ask_outside(root, qid="qold01")
    assert before.returncode == 0, (before.returncode, before.stderr[-800:])
    with _server(root) as (host, port):
        stream = _Stream(host, port)
        try:
            first = stream.wait_for(("state",), seconds=10.0)
            assert first is not None
            _at, _kind, payload = first
            qids = [str(q.get("qid")) for q in
                    ((payload.get("snapshot") or {}).get("pending_questions") or [])]
            assert "qold01" in qids, (
                "首帧快照里没有连上之前就写好的那条问 —— 那一问就永远不出现了")
            # 再等三拍：不许把它当成新事件补发。
            #
            # 判据数的是"连上以来收到的全部非心跳帧"，不是某个墙钟窗口：
            # `kinds_after(now - 3*WATCH_SEC - 0.3)` 会把窗口起点算到首帧之前 3 ms
            # （`time.sleep(1.8)` 早醒），于是首帧自己被当成"补发的帧"（B-2 #12 的
            # 假红，见 `_Stream.kinds_all` 的 docstring）。正常只有首帧那一条
            # `state`；若历史被补发，`question` 或第二条 `state` 会多出来。
            time.sleep(3 * WATCH_SEC + 0.3)
            kinds = stream.kinds_all()
            assert kinds == ["state"], (
                f"连上之前的历史被当成新事件补发了：连上以来收到 {kinds}"
                "（只应有首帧那一条 ['state']）")
        finally:
            stream.close()
