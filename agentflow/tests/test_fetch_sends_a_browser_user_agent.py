"""① UA 被 403 拦：默认 User-Agent 必须是浏览器式（C1FIX-DL，2026-11-23）。

## 现场读数（可复算）

业主的对照实验（同一 Python 栈，2026-11-23 15:0x）：

    urllib 默认 UA          → https://sciendo.com/pdf/10.2478/v10037-007-0018-3 = 403
    urllib + 浏览器 UA       → 同一 URL = 200 / 4000B 读成功

真机同形：`projects/sylow-1`（sid `2026-11-22e`，role=A）13:36:39 与 13:47:33 两次
下载同一 URL 都是 `fetch_kind=http_403`、`bytes=0`（`temp/c1fixdl/c1-downloads.json` 的
第 2、12 条）。改前默认值是 `fetch.py` 的
`DEFAULT_USER_AGENT = "agentflow/0.1 (research prototype; contact: local)"`。

## 判据（三条，全带反真空）

| 判据 | 它要证明的事 |
|---|---|
| a | `default_downloader({})` 真发出去的请求头里，User-Agent 是浏览器式（判据 `_is_browser_like`） |
| b | 同一个判据回看旧的 `agentflow/0.1 …` 必须是 False（否则"浏览器式"是恒真谓词） |
| c | 反真空：把 `fetch.DEFAULT_USER_AGENT` 换回旧串 ⇒ a 用的同一条断言必须红 |

c 是这一族的关键：它证明 a 读的是产品默认值（`default_downloader` 经模块全局
`DEFAULT_USER_AGENT` 取默认），而不是测试自己抄进夹具里的字符串。
"""

from __future__ import annotations

import pathlib
import sys

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import fetch as F

#: 改前那一版（真机被 403 的那个标识）。反真空用例把它塞回产品默认值里。
LEGACY_USER_AGENT = "agentflow/0.1 (research prototype; contact: local)"


class _Response:
    """最小响应：够 `_consume` 走完一次成功落盘。"""

    def __init__(self, body: bytes = b"%PDF-1.4 stub") -> None:
        self.body = body
        self.status = 200
        self.headers = {
            "Content-Type": "application/pdf",
            "Content-Length": str(len(body)),
        }
        self._offset = 0

    def getcode(self) -> int:
        return self.status

    def read(self, n: int = -1) -> bytes:
        end = len(self.body) if n is None or n < 0 else self._offset + n
        chunk = self.body[self._offset:end]
        self._offset += len(chunk)
        return chunk

    def __enter__(self) -> "_Response":
        return self

    def __exit__(self, *exc: object) -> bool:
        return False


class _Opener:
    """可调用的假 opener（`HttpDownloader._open` 认这一形），记下每一次请求。"""

    def __init__(self) -> None:
        self.requests: list[object] = []

    def __call__(self, request: object, timeout: object = None) -> _Response:
        self.requests.append(request)
        return _Response()


def _ua_of(request: object) -> str:
    """从 `urllib.request.Request` 上取 User-Agent（键名大小写在 urllib 里是 `User-agent`）。"""
    items = getattr(request, "header_items", None)
    if callable(items):
        for key, value in items():
            if str(key).lower() == "user-agent":
                return str(value)
    return ""


def _is_browser_like(ua: str) -> bool:
    """`ua` 是不是一个浏览器式标识（判据本体，三条判据共用它）。

    两条同时成立才算：① 以 `Mozilla/5.0` 开头（浏览器世界的共同前缀）；
    ② 不含 `agentflow`（把自己的产品名写在 UA 里正是被挡脚本的那一类）。
    """
    low = str(ua or "").strip().lower()
    return low.startswith("mozilla/5.0") and "agentflow" not in low


def _download_with(dest: pathlib.Path) -> tuple[F.FetchResult, str]:
    """用产品默认值造一个下载器，跑一次，返回 `(结果, 实际发出的 UA)`。"""
    opener = _Opener()
    downloader = F.default_downloader({})
    downloader._opener = opener          # 唯一的可注入点（构造函数参数）
    downloader._sleep = lambda _seconds: None
    result = downloader.download("https://example.invalid/paper.pdf", dest)
    assert opener.requests, "下载器没发出任何请求 —— 这条判据要读的是请求头"
    return result, _ua_of(opener.requests[0])


def test_a_the_default_downloader_sends_a_browser_user_agent(tmp_path) -> None:
    """a：默认下载器发出去的 User-Agent 是浏览器式（改前是 `agentflow/0.1 …` ⇒ 403）。"""
    result, ua = _download_with(tmp_path)
    assert result.ok, f"夹具里的下载本身失败了（这条判据读不到请求头以外的任何东西）：{result.error}"
    assert _is_browser_like(ua), (
        f"默认 User-Agent 不是浏览器式：{ua!r}\n"
        "真机 13:36:39 / 13:47:33 两次 http_403 就是它招来的（换成浏览器 UA 同一 URL = 200）。"
    )
    assert "agentflow" not in ua.lower(), ua


def test_b_the_predicate_rejects_the_legacy_agentflow_ua() -> None:
    """b（负控）：判据对旧的 `agentflow/0.1 …` 必须是 False —— 否则 a 是恒真谓词。"""
    assert _is_browser_like(LEGACY_USER_AGENT) is False
    assert _is_browser_like("") is False
    assert _is_browser_like("python-urllib/3.11") is False
    # 正控（同一判据的另一端）：真浏览器串要被认。
    assert _is_browser_like(
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ) is True


def test_c_anti_vacuum_the_legacy_default_turns_assertion_a_red(
        tmp_path, monkeypatch) -> None:
    """c（反真空）：把产品默认值换回旧串 ⇒ a 那条断言必须红。

    没有这一条，"默认 UA 是浏览器式"可能只是夹具里的常量在自证：a 读的必须是
    `default_downloader` 从模块全局取到的那一份（`fetch.default_downloader` 的
    `pick("user_agent", default=DEFAULT_USER_AGENT)` 就是那个取数点）。
    """
    monkeypatch.setattr(F, "DEFAULT_USER_AGENT", LEGACY_USER_AGENT)
    result, ua = _download_with(tmp_path)
    assert result.ok, result.error
    assert _is_browser_like(ua) is False, (
        f"把 `fetch.DEFAULT_USER_AGENT` 换回 {LEGACY_USER_AGENT!r} 之后，"
        f"a 的断言仍然通过（实际发出 {ua!r}）⇒ a 读的不是产品默认值，这条判据是真空的"
    )


def test_the_config_can_still_override_the_user_agent() -> None:
    """配置覆盖这条路不许被这一改堵住（`config.yaml` 的 `download.user_agent`）。"""
    downloader = F.default_downloader({"user_agent": "CustomClient/2.0"})
    assert downloader.user_agent == "CustomClient/2.0"


def test_the_browser_ua_is_the_module_default() -> None:
    """模块默认值本身就是浏览器式（`default_downloader` 之外还有人直接 `HttpDownloader()`）。"""
    assert _is_browser_like(F.DEFAULT_USER_AGENT), F.DEFAULT_USER_AGENT
    assert F.HttpDownloader().user_agent == F.DEFAULT_USER_AGENT
