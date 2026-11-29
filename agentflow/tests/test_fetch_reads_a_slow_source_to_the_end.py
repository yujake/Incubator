"""③ 大文件/慢源读超时：按 `Content-Length` 放宽 + 逐块计时（C1FIX-DL，2026-11-23）。

## 现场读数（可复算）

`projects/sylow-1`（sid `2026-11-22e`，role=A）：

* 13:45:19 `judsonbooks.org/aata-files/aata-20220728.pdf`（约 30MB）⇒ `read_failed`
  （`http=200`、`bytes=0`、耗时 131.0s）—— 它既没 4xx 也没断连，只是中途停了一下；
* 13:49:08 / 13:53:11 `repositorio.utfpr.edu.br:8080/...` ⇒ `network_error: timed out`；
* 改前常量：`DEFAULT_CONNECT_TIMEOUT=20` / `DEFAULT_READ_TIMEOUT=120` / `max_bytes=200MB`。

## 改后的两条计时轴

1. 停滞预算（`:func:`agentflow.fetch.read_stall_budget``）：一次 `read()` 允许
   "一个字节都不来"地等多久 —— 至少 2 倍名义值，`Content-Length` 超过 8MB 再按大小
   线性放宽，封顶 300s。30MB 的 PDF 因此从 120s 变成 300s（130s 的停顿不再误杀）。
2. 逐块计时（`_consume` 的 `started`/`waited` + `_next_stall_budget`）：某一块比
   名义值慢、但字节到了 ⇒ 源是活的 ⇒ 抬预算继续读；块没到且一个字节都没来 ⇒
   死链（`timeout`，不重试）；块没到但已经收过字节 ⇒ 慢源（`_ReadStalled`，只再试一次）。

## 判据（五条，含反真空）

| 判据 | 它要证明的事 |
|---|---|
| a | `read_stall_budget` 单调、封顶、30MB > 未知长度（判据本体） |
| b | 大文件的停滞预算真的落到 socket 上（30MB ⇒ 300s；未知长度 ⇒ 240s） |
| c | 慢速源（块间隔 > 名义 `read_timeout`、总量不大）仍能下完 |
| d | 反真空：把"逐块抬预算"摘掉（`_next_stall_budget` 原样返回）⇒ c 必红 |
| e | 死链（首块一个字节都没来）快速失败：只试一次、不重试 |
| f | 收到过字节之后才停 ⇒ 慢源：至多再试一次（不是 `retries+1` 次） |

`_PacedResponse` 刻意像真 socket 一样在块间隔超过下载器设的超时时抛
`TimeoutError`：不这么做（假 opener 永远不超时），b/c/d 测的就是空气 ——
分块计时与超时到底设成了多少，只有让假响应"认这个数"才读得出来。
"""

from __future__ import annotations

import pathlib
import sys
import time

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import fetch as F

MB = 1024 * 1024


class _Sock:
    """假 socket：只实现 `settimeout`（`_apply_read_timeout` 唯一会碰的方法）。"""

    def __init__(self) -> None:
        self.timeout: float | None = None
        self.set_calls: list[float] = []

    def settimeout(self, value: float) -> None:
        self.timeout = float(value)
        self.set_calls.append(float(value))


class _Fp:
    """假 `fp`（真 socket 在 `response.fp.raw._sock` 上；这里给最短的那条链）。"""

    def __init__(self) -> None:
        self._sock = _Sock()


class _PacedResponse:
    """按块吐字节的响应；块间隔超过下载器设的 socket 超时 ⇒ 抛 TimeoutError。

    `delays` 是每块前要等多久（秒），逐块弹出。弹空之后返回 `b""`（EOF）。
    期望字节数 = `len(delays) * chunk`，写在 `Content-Length` 里（大文件那一格可以
    另给 `declared`：它只影响预算，不影响真正吐多少）。
    """

    def __init__(self, delays: list[float], chunk: int = 200,
                 declared: int | None = None, content_type: str = "application/pdf",
                 default_budget: float | None = None) -> None:
        self.delays = list(delays)
        self.chunk = int(chunk)
        self.declared = int(declared if declared is not None else len(self.delays) * self.chunk)
        self.headers = {"Content-Type": content_type,
                        "Content-Length": str(self.declared)}
        self.status = 200
        self.fp = _Fp()
        # 真 socket 的超时在建连时就被设成 `read_timeout`（改前那一版正是这样：
        # `_ConnectThenRead*Connection.connect` 里 `settimeout(read_timeout)`）；
        # 下载器拿到响应头之后再切一次是本改的加法。夹具默认成"名义值"才像真 socket。
        self.fp._sock.timeout = default_budget

    @property
    def sock(self) -> _Sock:
        return self.fp._sock

    def getcode(self) -> int:
        return self.status

    def read(self, n: int = -1) -> bytes:
        if not self.delays:
            return b""
        delay = self.delays.pop(0)
        budget = self.sock.timeout
        if budget is not None and delay > budget:
            raise TimeoutError(
                f"模拟 socket 读超时：这一块要等 {delay:.2f}s，下载器给的预算是 {budget:.2f}s"
            )
        if delay > 0:
            time.sleep(delay)
        return b"x" * self.chunk

    def __enter__(self) -> "_PacedResponse":
        return self

    def __exit__(self, *exc: object) -> bool:
        return False


class _Opener:
    """每次请求都造一份新的 `_PacedResponse`（重试会重新从头读，与真下载同形）。"""

    def __init__(self, make) -> None:
        self._make = make
        self.requests: list[object] = []

    def __call__(self, request: object, timeout: object = None) -> _PacedResponse:
        self.requests.append(request)
        return self._make()


def _downloader(make, *, read_timeout: float, retries: int = 3) -> tuple[F.HttpDownloader, _Opener]:
    """造下载器；假响应的默认预算 = `read_timeout`（与真 socket 建连时的口径一致）。"""
    opener = _Opener(lambda: _with_default_budget(make(), read_timeout))
    return F.HttpDownloader(opener=opener, read_timeout=read_timeout, min_interval=0,
                            retries=retries, sleep=lambda _seconds: None), opener


def _with_default_budget(response: _PacedResponse, budget: float) -> _PacedResponse:
    if response.sock.timeout is None:
        response.sock.timeout = float(budget)
    return response


# ============================================================ a：判据本体（按长度放宽）


def test_a_the_stall_budget_grows_with_the_declared_size_and_is_capped() -> None:
    """a：预算单调、按 `Content-Length` 放宽、封顶 `MAX_READ_TIMEOUT`。"""
    base = F.DEFAULT_READ_TIMEOUT           # 120
    small = F.read_stall_budget(None, base)  # 不知道多大 ⇒ 只吃 2 倍余量
    assert small == base * F.READ_STALL_MIN_SLACK == 240.0, small
    assert F.read_stall_budget(1 * MB, base) == 240.0
    # 真机那一条：约 30MB 的 Judson 教材在 131s 时被误判 ⇒ 现在给 300s
    big = F.read_stall_budget(30 * MB, base)
    assert big == F.MAX_READ_TIMEOUT == 300.0, big
    assert big > small, (big, small)
    # 单调不减（长度越大越不该更严）
    ladder = [F.read_stall_budget(n * MB, base) for n in (0, 4, 8, 16, 30, 100, 500)]
    assert ladder == sorted(ladder), ladder
    assert max(ladder) <= F.MAX_READ_TIMEOUT, ladder
    # 名义值本身也被尊重：base 越小，预算越小（不是写死的 240）
    assert F.read_stall_budget(None, 1.0) == 2.0


def test_b_the_scaled_budget_reaches_the_socket(tmp_path) -> None:
    """b：按长度算出来的预算真的落到 socket 上（`_apply_read_timeout` 不是摆设）。"""
    big = _PacedResponse([0.0], chunk=10, declared=30 * MB)
    downloader, _ = _downloader(lambda: big, read_timeout=F.DEFAULT_READ_TIMEOUT)
    downloader.download("https://example.invalid/big.pdf", tmp_path)
    assert big.sock.timeout == 300.0, (
        f"30MB 的声明长度没有把 socket 超时放宽到 300s（实际 {big.sock.timeout}）⇒ "
        "131 秒才判死的那一类还会被误杀"
    )

    unknown = _PacedResponse([0.0], chunk=10)
    del unknown.headers["Content-Length"]   # 上游没给长度 ⇒ 只吃 2 倍余量
    downloader, _ = _downloader(lambda: unknown, read_timeout=F.DEFAULT_READ_TIMEOUT)
    downloader.download("https://example.invalid/unknown.pdf", tmp_path)
    assert unknown.sock.timeout == 240.0, unknown.sock.timeout


# ============================================================ c：慢速源仍能下完


def test_c_a_slow_source_is_still_read_to_the_end(tmp_path) -> None:
    """c：块间隔 > 名义 `read_timeout`（0.05s）但总量很小 ⇒ 仍能下完（逐块抬预算）。"""
    make = lambda: _PacedResponse([0.0, 0.08, 0.14, 0.22], chunk=200)  # noqa: E731
    downloader, opener = _downloader(make, read_timeout=0.05)
    result = downloader.download("https://example.invalid/slow.pdf", tmp_path)

    assert result.ok, (
        f"慢速源被误杀：{result.error}\n"
        "块间隔 0.08/0.14/0.22 都超过名义 read_timeout=0.05 —— 逐块计时应当抬预算继续读"
    )
    assert result.bytes == 4 * 200, result.bytes
    assert result.sha256, "成功下载却没有 sha256"
    assert pathlib.Path(result.path or "").exists(), result.path
    assert downloader.stats.get("slow_chunks", 0) >= 3, downloader.stats
    assert downloader.stats["attempts"] == 1, (
        f"这条路应当一次读完（逐块抬预算），实际试了 {downloader.stats['attempts']} 次"
    )


def test_d_anti_vacuum_without_chunk_timing_the_slow_case_is_red(
        tmp_path, monkeypatch) -> None:
    """d（反真空）：把"逐块抬预算"摘掉 ⇒ c 必红。

    打桩点就是那条分界判据本身（`fetch._next_stall_budget` 原样返回 = 只按首块预算读）：
    第 3 块（0.14s > 首块预算 0.10s）就会被判停滞、"再试一次"仍不够（0.22s）⇒ 失败。
    没有这一条，c 可能只是"夹具里的延迟刚好没超时"。
    """
    monkeypatch.setattr(F, "_next_stall_budget", lambda budget, waited, base: float(budget))
    make = lambda: _PacedResponse([0.0, 0.08, 0.14, 0.22], chunk=200)  # noqa: E731
    downloader, _ = _downloader(make, read_timeout=0.05)
    result = downloader.download("https://example.invalid/slow.pdf", tmp_path)
    assert result.ok is False, (
        "摘掉逐块计时之后慢速源仍然下完了 ⇒ c 的绿色不是这条判据给的（判据是真空的）"
    )


# ============================================================ e/f：死链 vs 慢源


def test_e_a_dead_link_fails_fast_and_is_not_retried(tmp_path) -> None:
    """e：首块一个字节都没来 ⇒ 死链：只试一次、`timeout`、不按 retries 重试。"""
    make = lambda: _PacedResponse([9.0], chunk=200)  # noqa: E731 - 第一块就超过预算
    downloader, _ = _downloader(make, read_timeout=0.05, retries=3)
    started = time.monotonic()
    result = downloader.download("https://example.invalid/dead.pdf", tmp_path)
    elapsed = time.monotonic() - started

    assert result.ok is False, result
    assert downloader.stats["attempts"] == 1, (
        f"死链试了 {downloader.stats['attempts']} 次（一个字节都没来 ⇒ 重试无益）"
    )
    assert "死链" in str(result.error), result.error
    assert "last_kind=timeout" in str(result.error), result.error
    assert elapsed < 2.0, f"死链判定花了 {elapsed:.1f}s（应当快速失败）"
    assert not list(tmp_path.glob(".agentflow-*.part")), "死链留下了临时文件"


def test_f_a_stall_after_progress_retries_at_most_once(tmp_path) -> None:
    """f：已收到字节之后才停 ⇒ 慢源：至多再试一次（不是 `retries+1` 次）。"""
    make = lambda: _PacedResponse([0.0, 9.0], chunk=200)  # noqa: E731 - 第二块停住
    downloader, _ = _downloader(make, read_timeout=0.05, retries=3)
    result = downloader.download("https://example.invalid/stalling.pdf", tmp_path)

    assert result.ok is False, result
    assert downloader.stats["attempts"] == 2, (
        f"慢源试了 {downloader.stats['attempts']} 次（口径是至多 2 次：慢不是抖动，"
        "重试三次只会把 30MB 再传三遍）"
    )
    assert "慢源" in str(result.error) and "已收" in str(result.error), result.error
    assert "last_kind=timeout" in str(result.error), result.error
    assert downloader.stats.get("read_stalls", 0) >= 1, downloader.stats
    assert not list(tmp_path.glob(".agentflow-*.part")), "慢源重试留下了临时文件"


def test_the_old_read_failed_class_is_still_reserved_for_real_read_errors(tmp_path) -> None:
    """边界（防折平）：非超时的读异常仍然记 `read_failed`，不许被并进 `timeout` 两档。"""
    class _Broken(_PacedResponse):
        def read(self, n: int = -1) -> bytes:
            raise ValueError("上游吐了一个非网络异常")

    downloader, _ = _downloader(lambda: _Broken([0.0]), read_timeout=0.05)
    result = downloader.download("https://example.invalid/broken.pdf", tmp_path)
    assert result.ok is False
    assert "read_failed" in str(result.error), result.error


def test_a_short_body_is_not_a_success(tmp_path) -> None:
    """短包：`Content-Length` 说 1,658,383、只到 442,368 就 EOF ⇒ 不许记 ok。

    这条是 ③ 的现场复算带出来的（2026-11-23 15:2x 真机重放那一条：
    `judsonbooks.org/aata-files/aata-20220728.pdf` 声明 1,658,383 字节，最后落盘
    442,368 字节、首 8 字节 `%PDF-1.5`，而产品记的是 ok=True）。慢源重试会提高撞上
    这一格的概率，所以"慢但活着"的修法必须与这一格一起看：否则一次响亮的失败会被换成
    一份安静的错误文件。
    """
    body = 400                      # 上游只给 400 字节……
    declared = 4000                 # ……却声明 4000 字节
    make = lambda: _PacedResponse([0.0], chunk=body, declared=declared)  # noqa: E731
    downloader, _ = _downloader(make, read_timeout=0.05)
    result = downloader.download("https://example.invalid/truncated.pdf", tmp_path)

    assert result.ok is False, (
        f"短包被当成了成功：{result.bytes} / 声明 {declared} 字节，而 ok=True ⇒ "
        "盘上会是一份看起来正常的半截 PDF"
    )
    assert "短包" in str(result.error), result.error
    assert "read_failed" in str(result.error), result.error
    assert not list(tmp_path.glob(".agentflow-*.part")), "短包留下了临时文件"
    assert not list(tmp_path.glob("*.pdf")), "短包把半截文件留在了落点"


def test_a_complete_body_with_the_declared_length_is_still_ok(tmp_path) -> None:
    """正控（短包那条的负控）：声明 800、实到 800 ⇒ 照旧 ok（别把完整的也判成短包）。"""
    make = lambda: _PacedResponse([0.0, 0.0], chunk=400, declared=800)  # noqa: E731
    downloader, _ = _downloader(make, read_timeout=0.05)
    result = downloader.download("https://example.invalid/complete.pdf", tmp_path)
    assert result.ok is True, result.error
    assert result.bytes == 800, result.bytes


def test_the_stall_budget_constants_stay_inside_the_declared_band() -> None:
    """常量纪律：上限不许被悄悄抬过 300s（`tool_timeout` 给 `search.download` 的 180s 是另一条账）。"""
    assert F.MAX_READ_TIMEOUT <= 300.0, F.MAX_READ_TIMEOUT
    assert F.READ_STALL_MIN_SLACK >= 1.0, F.READ_STALL_MIN_SLACK
    assert F.READ_STALL_SCALE_BYTES > 0, F.READ_STALL_SCALE_BYTES
