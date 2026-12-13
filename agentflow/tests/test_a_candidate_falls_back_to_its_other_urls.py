# -*- coding: utf-8 -*-
"""候选记着多个地址时，第一个死在源侧就自动换下一个（A 侧下载）。

## 现场读数（真机 projects/task-flt-2，2026-12-05/06）

search.literature 给 n=3 那两篇找回的候选，pdf_url 都在 www.scipress.com：

    search.download → all_sources_failed: [Errno 11001] getaddrinfo failed

而同一批候选行上还记着 landing_url（同一域名时也解析不了，但同一篇论文在别处往往
另有可下的地址）；_resolve_candidate_download_url 只在"取哪一格"上做优先级
（pdf_url → landing_url → url），一次只发一个地址 ⇒ 第一个地址死在源侧就整条作废，
模型只能自己再猜一个（真机 sylow-1 那四次自拼地址 404 就是这条路）。

## 判据形状

* 正控：pdf_url 回 dns_error、landing_url 可取 ⇒ 第二次用 landing_url 下成功，
  两个地址都被真的试过（顺序 = pdf_url 在前），结果 ok=True；
* 负控（"别把每个候选都下两遍"）：pdf_url 成功 ⇒ 只发一次，landing_url 一次都不发；
* 负控（"源侧的错才换，别的错照旧停"）：pdf_url 回 http_404 之外的东西（例如
  content_type_mismatch 之外的非源侧档）时不换 —— 这一条用 write_failed 守；
* 反真空：两个地址都死 ⇒ 仍是失败，且回执只写一条（不许每个地址各写一条）。
"""
from __future__ import annotations

import hashlib
import pathlib
import sys

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import fetch as F
from agentflow import litavail as LAV
from agentflow.store import Store
from agentflow.tools import search_tools as ST

RID = "r-000001"
SLOT = "000777"
DEAD = "http://www.scipress.com/BMSA.2.68.pdf"
ALIVE = "https://msp.org/example/flt3.pdf"


class RouteDownloader:
    """按地址分派的下载器：给定每个地址的结局，记下每一次真的试过的地址。"""

    max_bytes = 50 * 1024 * 1024

    def __init__(self, routes: dict[str, dict]) -> None:
        self.routes = dict(routes)
        self.calls: list[str] = []

    def download(self, url: str, dest_dir: pathlib.Path, filename_hint: str) -> F.FetchResult:
        self.calls.append(str(url))
        route = dict(self.routes.get(str(url)) or {})
        if route.get("ok"):
            dest_dir.mkdir(parents=True, exist_ok=True)
            path = dest_dir / "paper.pdf"
            body = b"%PDF-1.4 stub" + str(url).encode("utf-8")
            path.write_bytes(body)
            return F.FetchResult(ok=True, path=str(path), http_status=200,
                                 bytes=len(body), sha256=hashlib.sha256(body).hexdigest())
        return F.FetchResult(ok=False, kind=str(route.get("kind") or "all_sources_failed"),
                             error=str(route.get("error") or route.get("kind") or "failed"))


def _ws(path: pathlib.Path, *, landing: str = ALIVE) -> tuple[pathlib.Path, Store]:
    root = path / "ws"
    store = Store(root)
    store.init()
    row = {"slot": SLOT, "batch": 1, "status": "pending", "request_id": RID,
           "title": "The Last Theorem of Fermat for n=3",
           "pdf_url": DEAD, "landing_url": landing, "url": DEAD}
    with store.tx("lit_candidates", actor="agent-A") as tx:
        tx.upsert("lit_candidates", row)
    return root, store


def _ctx(root: pathlib.Path, store: Store, dl) -> "ST._Ctx":
    return ST._Ctx(workspace=root, store=store, downloader=dl, config={},
                   bound_actor="agent-A")


def test_positive_the_second_recorded_url_is_tried_when_the_first_dies(tmp_path) -> None:
    """正控：pdf_url 死（dns_error）⇒ 自动换 landing_url，顺序与结果都要对。"""
    root, store = _ws(tmp_path)
    dl = RouteDownloader({DEAD: {"kind": "dns_error", "error": "dns_error: getaddrinfo failed"},
                          ALIVE: {"ok": True}})

    res = ST._h_download(_ctx(root, store, dl), "", cand=SLOT)

    assert res.ok is True, res
    assert dl.calls == [DEAD, ALIVE], f"两个地址都要试，且 pdf_url 在前：{dl.calls}"
    data = res.unwrap()
    assert data.get("url") == ALIVE, data


def test_negative_control_a_working_first_url_is_not_downloaded_twice(tmp_path) -> None:
    """负控：第一个地址就成功 ⇒ 只发一次（别把每个候选都下两遍）。"""
    root, store = _ws(tmp_path)
    dl = RouteDownloader({DEAD: {"ok": True}})

    res = ST._h_download(_ctx(root, store, dl), "", cand=SLOT)

    assert res.ok is True, res
    assert dl.calls == [DEAD], dl.calls


def test_negative_control_a_non_source_side_failure_does_not_switch(tmp_path) -> None:
    """负控：不是源侧的错（例如写盘失败）⇒ 不换地址，一次就停。"""
    root, store = _ws(tmp_path)
    dl = RouteDownloader({DEAD: {"kind": "write_failed", "error": "write_failed: disk"},
                          ALIVE: {"ok": True}})

    res = ST._h_download(_ctx(root, store, dl), "", cand=SLOT)

    assert res.ok is False, res
    assert dl.calls == [DEAD], f"写盘失败换地址没有意义：{dl.calls}"


def test_anti_vacuum_both_urls_dead_leaves_exactly_one_receipt(tmp_path) -> None:
    """反真空：两个都死 ⇒ 仍是失败，且回执只一条（不许每个地址各记一条）。"""
    root, store = _ws(tmp_path)
    dl = RouteDownloader({DEAD: {"kind": "dns_error", "error": "dns_error: getaddrinfo failed"},
                          ALIVE: {"kind": "http_404", "error": "http_404: not found"}})

    res = ST._h_download(_ctx(root, store, dl), "", cand=SLOT)

    assert res.ok is False, res
    assert dl.calls == [DEAD, ALIVE], dl.calls
    receipts = LAV.receipts_by_slot(root)
    # `receipts_by_slot` 是"槽位 -> 那一条回执"的映射：两个地址都死时，
    # 只许有一条回执（不许每个地址各记一条）。
    assert list(receipts) == [SLOT], list(receipts)
    assert isinstance(receipts[SLOT], dict), receipts[SLOT]
