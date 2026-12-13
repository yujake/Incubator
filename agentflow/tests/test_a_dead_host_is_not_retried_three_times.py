# -*- coding: utf-8 -*-
"""域名解析失败（DNS）一次就判死，不重试三次，并单独记一档 dns_error。

## 现场读数（真机 projects/task-flt-2，2026-12-05/06 的检索腿）

候选里那两篇 n=3 的 PDF 都在 www.scipress.com：

    search.download → 下载失败：all_sources_failed: network_error:
        [Errno 11001] getaddrinfo failed [last_kind=network_error]
    日志：下载 https://www.scipress.com/BMSA.2.68.pdf 网络异常（[Errno 11001]
        getaddrinfo failed），1.0s 后重试（1/3）…… 2.2s …… 4.4s（3/3）

9 秒换来的结论与第一次尝试完全一样（同一个域名解析不出来），而它被记成
network_error 又会让上层去"换网络/重试整批"，真正该做的是换源。

## 判据形状

* 正控：getaddrinfo failed ⇒ 只尝试 1 次（stats["attempts"] == 1），
  kind == "dns_error"、kind 在受控词表 ERROR_KINDS 里；
* 负控（反真空）：普通 ConnectionResetError（网络抖动，换一跳真能过）仍按
  retries 重试满次数 —— 这一档不许被 DNS 判死顺手带走。
"""
from __future__ import annotations

import socket
import urllib.error

import pytest

from agentflow import fetch as F


class _AlwaysDnsError:
    """`_open` 的替身：每次都抛 `URLError(getaddrinfo failed)`。"""

    def __init__(self) -> None:
        self.calls = 0

    def __call__(self, request, timeout=None):  # noqa: ANN001 - 替身签名随被替者
        self.calls += 1
        raise urllib.error.URLError(
            socket.gaierror(11001, "getaddrinfo failed"))

    def __enter__(self) -> "_AlwaysDnsError":  # pragma: no cover - 不会被用到
        return self

    def __exit__(self, *exc) -> None:  # pragma: no cover - 不会被用到
        return None


class _AlwaysReset:
    """`_open` 的替身：每次都抛连接重置（这一类仍该重试）。"""

    def __init__(self) -> None:
        self.calls = 0

    def __call__(self, request, timeout=None):  # noqa: ANN001 - 替身签名随被替者
        self.calls += 1
        raise urllib.error.URLError(ConnectionResetError("connection reset"))


def _downloader(opener) -> F.HttpDownloader:
    # 构造口就带 opener / sleep（`HttpDownloader.__init__` 的两个注入点），
    # 不必再去 patch 私有方法：min_interval=0 让限速不参与这条判据。
    return F.HttpDownloader(retries=3, min_interval=0.0,
                            opener=opener, sleep=lambda seconds: None)


def test_positive_dns_failure_is_not_retried(
    tmp_path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """正控：解析失败只尝试一次，记 `dns_error`（受控档）。"""
    opener = _AlwaysDnsError()
    dl = _downloader(opener)

    result = dl.download("https://www.scipress.com/BMSA.2.68.pdf",
                         tmp_path / "out.pdf")

    assert result.ok is False
    assert opener.calls == 1, f"DNS 失败不该重试；实际尝试 {opener.calls} 次"
    # 顶层 `kind` 是聚合档（这一趟没有任何镜像成功 ⇒ `all_sources_failed`，
    # 那是既有口径）；"为什么失败"在 `error` 里，必须是这一档，不是 network_error。
    assert result.kind == "all_sources_failed", result.kind
    assert "dns_error" in str(result.error or ""), result.error
    assert "network_error" not in str(result.error or ""), result.error
    assert F.is_controlled_error_kind("dns_error"), "dns_error 必须在受控词表里"


def test_negative_control_connection_reset_still_retries(
    tmp_path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """负控：连接重置仍按 retries 重试满（这一档不许被顺手判死）。"""
    opener = _AlwaysReset()
    dl = _downloader(opener)

    result = dl.download("https://example.org/paper.pdf", tmp_path / "out.pdf")

    assert result.ok is False
    assert opener.calls == 4, f"连接重置应尝试 retries+1=4 次；实际 {opener.calls}"
    assert "network_error" in str(result.error or ""), result.error
    assert "dns_error" not in str(result.error or ""), result.error
