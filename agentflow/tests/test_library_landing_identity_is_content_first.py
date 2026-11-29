# -*- coding: utf-8 -*-
"""判据（LANDINGIDENT 2026-11-26）：落点身份由内容 sha 定，不由调用方给的名字定。

## 现场（`agentflow/temp/incident2/REPORT.md` ④，真机 2026-11-25 21:22:55 → 21:23:48）

`library/000001/` 里同时有：

    improved-bounds-for-the-sunflower-lemma-alweiss-lovett-wu-zhang.pdf  217,352 B  21:22:55
    improved-bounds-for-the-sunflower-lemma.pdf                          217,352 B  21:23:46
    improved-bounds-for-the-sunflower-lemma.html                           2,020 B  21:23:48

两份 PDF 的 sha256 前 16 位都是 `62DC8BA5BBDA4565`；`literature#000001.path` 只指第一份；
第三份是 AWS WAF challenge 页。第二个写者是 `run_once` 的补下载分支（`_attach_staged` 用
`slugify(title)` 命名），它在"这一行已经有字节"时照样搬（`needs_file` 只决定要不要回填
`path`）⇒ 盘上多两份、行上不留痕（events seq 316/317 的 `path` 未变）。

## 本文件量六件事（每条都带红端 / 反真空）

* a 同一份字节、两次不同 `name`、落同一 `lit_id` ⇒ 只有一个文件；
* b 同一份字节落不同 `lit_id` ⇒ 允许，但必须有"跨号重复"读数（不是静默）；
* c `needs_file=False` ⇒ 零新文件、零"落盘/回填"账（把判据打桩成旧行为 ⇒ 红）；
* d "字节已在库、又下一份" ⇒ 必有一条留痕（摘掉 ⇒ 红）；
* e `.html` / WAF 页不许进 `<文献号>/`（把判据摘掉 ⇒ 红）；
* f 反真空：把"内容 sha 优先"摘掉 ⇒ a 退回两个文件。

红端（改前必红）的读数写在每条的 docstring 里；`f` / 各条的 `anti_vacuum` 是"把这一改
摘掉必须重新变红"的那一半。
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from types import SimpleNamespace

import pytest

from agentflow import locallib as LL
from agentflow.agent_a import ARunResult, AgentA
from agentflow.agent_a import core as AC
from agentflow.agent_a import run_once as RO
from agentflow.fetch import FetchResult
from agentflow.store import Store

from conftest import add_literature, add_request, sync_counters

#: 一份确定的内容（hash 现算，不手写）。
PDF_BYTES = b"%PDF-1.4 LANDINGIDENT fixture: same bytes, two names\n"
PDF_SHA = hashlib.sha256(PDF_BYTES).hexdigest()
#: WAF / cookie 页那种字节。
PAGE_BYTES = b"<!DOCTYPE html><html><body>AWS WAF challenge</body></html>"
PAGE_SHA = hashlib.sha256(PAGE_BYTES).hexdigest()

TS = "2026-01-01T00:00:00+00:00"
#: 现场那两个名字（一个带作者后缀、一个不带）—— 同字节、不同 name 的真实来源。
NAME_WITH_AUTHORS = "improved-bounds-for-the-sunflower-lemma-alweiss-lovett-wu-zhang.pdf"
NAME_PLAIN = "improved-bounds-for-the-sunflower-lemma.pdf"


def _files(store: Store, lit_id: str) -> list[str]:
    """`library/<文献号>/` 下的文件名清单（排序；目录不存在 ⇒ 空）。"""
    return _names(store.library / lit_id)


def _names(entry_dir: Path) -> list[str]:
    """一个落点目录下的文件名清单（排序；目录不存在 ⇒ 空）。"""
    if not entry_dir.is_dir():
        return []
    return sorted(p.name for p in entry_dir.iterdir() if p.is_file())


def _write(path: Path, body: bytes) -> Path:
    """写一份字节（父目录按需建）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    return path


# ---------------------------------------------------------------- a 同字节两名 ⇒ 一个文件


def test_a_same_bytes_two_names_in_one_entry_land_as_one_file(tmp_path: Path) -> None:
    """a：同一份字节、两个不同的 `name`、同一个 `lit_id` ⇒ 只有一个文件。

    红端（改前必红）：`library_landing` 只按"同名 + 同内容"幂等 ⇒
    `000001/<NAME_PLAIN>` 会被当成一份新落点，盘上两份 217,352 B 的 PDF（真机现场）。
    """
    lib = tmp_path / "library"
    (lib / "000001").mkdir(parents=True)
    first = _write(tmp_path / NAME_WITH_AUTHORS, PDF_BYTES)
    second = _write(tmp_path / NAME_PLAIN, PDF_BYTES)

    rel1, dest1 = LL.library_landing(lib, first, PDF_SHA, lit_id="000001")
    _write(dest1, PDF_BYTES)          # 第一个写者把字节搬进去
    closing: dict = {}
    rel2, dest2 = LL.library_landing(lib, second, PDF_SHA, lit_id="000001", reading=closing)

    assert (rel2, dest2) == (rel1, dest1), (rel1, rel2)
    assert rel1 == f"000001/{NAME_WITH_AUTHORS}", rel1
    assert closing["reused"] is True, closing
    assert sorted(p.name for p in (lib / "000001").iterdir()) == [NAME_WITH_AUTHORS]


def test_a_the_download_writer_reuses_the_entries_name(store: Store) -> None:
    """a（写侧）：同一个写者两次收编同一份字节 ⇒ 第二次零写入，且回执 `reused=True`。

    这条与上面那条量的不是同一件事：上面量落点函数，这里量 `_attach_staged`（下载写者）
    真的把"第二份"留在了 staging 里没搬 —— 现场的第二份正是这么落进 `library/` 的。
    """
    agent = AgentA(store, providers=[])
    staging = store.library / "agentflow-stage-fixture"
    staging.mkdir()
    first = _write(staging / NAME_WITH_AUTHORS, PDF_BYTES)
    landed1, dl1 = agent._attach_staged(
        {"status": "ok", "_staged_path": str(first), "url": "http://example.invalid/1.pdf"},
        "000001")
    second = _write(staging / NAME_PLAIN, PDF_BYTES)
    landed2, dl2 = agent._attach_staged(
        {"status": "ok", "_staged_path": str(second), "url": "http://example.invalid/2.pdf"},
        "000001")

    assert landed1 == landed2 == f"000001/{NAME_WITH_AUTHORS}", (landed1, landed2)
    assert dl2["landing"]["reused"] is True, dl2
    assert _files(store, "000001") == [NAME_WITH_AUTHORS]
    assert second.is_file(), "同内容复用必须零写入：第二份应原样留在 staging（由调用方清）"
    assert not dl1["landing"].get("reused"), dl1["landing"]


def test_f_anti_vacuum_without_content_priority_the_same_bytes_land_twice(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """f（反真空）：把"内容 sha 优先"摘掉 ⇒ a 必须退回两个文件。

    打桩的是判据本体（`_same_content_in_entry` 恒 None = 只按名字判），不是 `library_landing`
    的返回值 —— 于是它证明的是"a 的绿是内容优先给的"，不是"这一趟恰好没人调用"。
    """
    monkeypatch.setattr(LL, "_same_content_in_entry", lambda *_a, **_k: None)
    lib = tmp_path / "library"
    (lib / "000001").mkdir(parents=True)
    first = _write(tmp_path / NAME_WITH_AUTHORS, PDF_BYTES)
    second = _write(tmp_path / NAME_PLAIN, PDF_BYTES)

    rel1, dest1 = LL.library_landing(lib, first, PDF_SHA, lit_id="000001")
    _write(dest1, PDF_BYTES)
    rel2, dest2 = LL.library_landing(lib, second, PDF_SHA, lit_id="000001")
    _write(dest2, PDF_BYTES)          # 第二个写者照样把它搬进去（改前形态）

    assert rel2 != rel1, "内容优先被摘掉之后仍拿到同一个名字 —— 这条反真空量不到东西"
    assert _names(lib / "000001") == sorted([NAME_WITH_AUTHORS, NAME_PLAIN]), (
        "反真空没变红：摘掉内容优先之后仍然只落一份")


# ------------------------------------------------- b 同字节跨号 ⇒ 允许 + 读数


def test_b_the_same_bytes_under_two_entries_is_allowed_but_named(tmp_path: Path) -> None:
    """b：同一份字节落不同 `lit_id` ⇒ 允许（两条真实题录可能同 PDF），但要有读数。

    读数不是"拒绝"：`duplicate_in` 点名另一处落点，写者把它记进回执（下一条）。
    """
    lib = tmp_path / "library"
    _write(lib / "000001" / NAME_WITH_AUTHORS, PDF_BYTES)
    incoming = _write(tmp_path / NAME_PLAIN, PDF_BYTES)

    closing: dict = {}
    rel, dest = LL.library_landing(lib, incoming, PDF_SHA, lit_id="000002", reading=closing)

    assert rel == f"000002/{NAME_PLAIN}", rel
    assert closing["reused"] is False, closing
    assert closing["duplicate_in"] == [f"000001/{NAME_WITH_AUTHORS}"], closing
    _write(dest, PDF_BYTES)           # 写者照落（跨号重复是允许的，只是不许静默）
    assert _names(lib / "000001") == [NAME_WITH_AUTHORS]
    assert _names(lib / "000002") == [NAME_PLAIN]


def test_b_the_cross_entry_reading_reaches_a_receipt_event(store: Store) -> None:
    """b（留痕）：跨号重复必须落一条事件，点名另一处落点、URL 与 sha256。

    只写进 `download` 字典还不够：`run_once` 的返回值与事件流是调用方唯一会读的两面。
    """
    _write(store.library / "000000" / "paper.pdf", PDF_BYTES)
    agent = AgentA(store, providers=[])
    staging = store.library / "agentflow-stage-fixture"
    staging.mkdir()
    staged = _write(staging / "paper.pdf", PDF_BYTES)
    landed, dl = agent._attach_staged(
        {"status": "ok", "_staged_path": str(staged), "url": "http://example.invalid/x.pdf"},
        "000001")
    assert landed == "000001/paper.pdf", landed
    assert dl["landing"]["duplicate_in"] == ["000000/paper.pdf"], dl["landing"]

    res = ARunResult()
    with store.tx("literature", actor="agent-A") as tx:
        RO._record_landing_receipt(tx, res, "r-0001", "000009", "000001", dl)
    events = [e for e in store.read_events()
              if e.get("message") == "download.same_bytes_other_entry"]
    assert len(events) == 1, events
    assert events[0]["duplicate_in"] == ["000000/paper.pdf"], events[0]
    assert events[0]["url"] == "http://example.invalid/x.pdf"
    assert events[0]["sha256"] == PDF_SHA
    assert events[0]["actor"] == "agent-A", "留痕要回答『谁』"


def test_g_anti_vacuum_without_the_cross_entry_scan_the_reading_disappears(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """g（反真空）：把跨号扫描摘掉 ⇒ b 的读数必须变空（证明 b 的绿是它给的）。"""
    monkeypatch.setattr(LL, "content_duplicates_across_entries", lambda *_a, **_k: [])
    lib = tmp_path / "library"
    _write(lib / "000001" / NAME_WITH_AUTHORS, PDF_BYTES)
    incoming = _write(tmp_path / NAME_PLAIN, PDF_BYTES)
    closing: dict = {}
    LL.library_landing(lib, incoming, PDF_SHA, lit_id="000002", reading=closing)
    assert closing["duplicate_in"] == [], "摘掉扫描之后还有读数 —— 这条反真空量不到东西"


# ------------------------------------- c / d needs_file=False：不许落，但要留痕


class _Provider:
    """确定性替身：返回固定候选，不联网。"""

    name = "landingident-stub"

    def __init__(self, candidates):
        self.candidates = list(candidates)

    def search(self, topic, mode, description, limit):
        return list(self.candidates)


class _Downloader:
    """按 `hint` 落一个真文件（不联网）；字节与扩展名由夹具给。"""

    def __init__(self, body: bytes = PDF_BYTES, suffix: str = ".pdf"):
        self.body = body
        self.suffix = suffix
        self.calls = 0

    def download(self, url, dest_dir, hint):
        self.calls += 1
        p = Path(dest_dir) / f"{hint or 'file'}{self.suffix}"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(self.body)
        return FetchResult(ok=True, path=str(p), http_status=200, bytes=len(self.body),
                           sha256=hashlib.sha256(self.body).hexdigest(), error=None)


def _cand(**kw) -> SimpleNamespace:
    """鸭子类型候选（与 `agent_a` 自检同一形态）。"""
    base = dict(title="Improved bounds for the sunflower lemma",
                doi="10.4007/annals.2021.194.3.5", year=2021,
                pdf_url="https://arxiv.org/pdf/1908.08483")
    base.update(kw)
    return SimpleNamespace(**base)


def _seed_row_with_bytes(store: Store, *, body: bytes = PDF_BYTES) -> str:
    """落一行"已经有可用字节"的 `literature`（路径非空 + `download.status="ok"`）。

    `dedup_key` 必须按 A 的口径算（`D.literature_keys`），否则判重找不到它，
    用例测的就变成"新建一行"而不是"这一行已有字节"。
    """
    from agentflow import dedup as D

    rel = f"000001/{NAME_WITH_AUTHORS}"
    _write(store.library / rel, body)
    keys = D.literature_keys("Improved bounds for the sunflower lemma", 2021,
                             "10.4007/annals.2021.194.3.5")
    add_literature(store, "000001", title="Improved bounds for the sunflower lemma",
                   doi="10.4007/annals.2021.194.3.5", year=2021, path=rel,
                   dedup_key=keys[0] if keys else "", sync=False,
                   download={"status": "ok", "http_status": 200, "bytes": len(body),
                             "sha256": hashlib.sha256(body).hexdigest(), "error": None})
    sync_counters(store)
    return rel


def _agent(store: Store, downloader: _Downloader) -> AgentA:
    """造一个只走替身的 A。"""
    return AgentA(store, providers=[_Provider([_cand()])], downloader=downloader,
                  config={"download": True, "max_downloads_per_request": 5})


def test_c_needs_file_false_lands_no_second_file_and_touches_no_row(store: Store) -> None:
    """c：`needs_file=False` ⇒ 零新文件、零"落盘/回填"账。

    红端（改前必红）：这条分支无条件 `_attach_staged` ⇒ 盘上多出
    `000001/improved-bounds-for-the-sunflower-lemma.pdf`（第二份 217,352 B 的 PDF）。
    这里故意让下载到的字节与既有那份不同（仍不许落）：判据是"这一行已有字节"，
    不是"字节相同"。

    反真空（`test_c_anti_vacuum_...`）：把 `_landing_allowed` 桩成恒 True（= 改前形态）
    ⇒ 同一个夹具必须重新多出一份文件。
    """
    rel = _seed_row_with_bytes(store)
    before = dict(store.rows("literature")[0])
    add_request(store, "r-0001")
    dl = _Downloader(b"a different payload that must not land")
    res = _agent(store, dl).run_once()

    assert dl.calls == 1, "夹具前提：补下载分支真的下了一份"
    assert res.duplicated == 1, res.to_dict()
    assert _files(store, "000001") == [NAME_WITH_AUTHORS], _files(store, "000001")
    row = store.rows("literature")[0]
    assert row["path"] == rel, row["path"]
    assert row["download"] == before["download"], "needs_file 为假时行上的 download 一个字都不许动"
    upserts = [e for e in store.read_events()
               if e.get("op") == "upsert" and e.get("table") == "literature"]
    assert not [e for e in upserts if "backfill" in str(e.get("note") or "")], upserts
    assert res.downloaded == 0 and res.download_suspect == 0, res.to_dict()


def test_c_anti_vacuum_allowing_the_landing_again_brings_the_second_file_back(
        store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    """c（反真空）：把"这一行还缺字节吗"桩成恒 True（= 改前"照样搬"）⇒ 必须变红。"""
    monkeypatch.setattr(RO, "_landing_allowed", lambda _existing: True)
    _seed_row_with_bytes(store)
    add_request(store, "r-0001")
    _agent(store, _Downloader(b"a different payload that must not land")).run_once()
    assert len(_files(store, "000001")) == 2, (
        "把 guard 摘掉之后仍然只有一份文件 —— 这条反真空量不到 c 的绿")


def test_d_a_second_download_of_bytes_already_in_the_library_leaves_a_receipt(
        store: Store) -> None:
    """d：字节已在库、又下一份 ⇒ 必有一条留痕（谁 / 什么 URL / 写到哪 / 为什么）。

    真机现场的这一格是空的：`literature#000001.download` 没有 `url` 键、候选行的 `url`
    全空、事件流里只有两条 `dup_by:` ⇒ "21:23:46 那份 PDF 是从哪个 URL 下的"查不到。
    """
    rel = _seed_row_with_bytes(store)
    add_request(store, "r-0001")
    _agent(store, _Downloader(PDF_BYTES)).run_once()

    receipts = [e for e in store.read_events()
                if e.get("message") == "duplicate_download_refused"]
    assert len(receipts) == 1, receipts
    got = receipts[0]
    assert got["actor"] == "agent-A", got
    assert got["lit_id"] == "000001", got
    assert got["url"] == _cand().pdf_url, got
    assert got["sha256"] == PDF_SHA, got
    assert got["bytes"] == len(PDF_BYTES), got
    assert got["wrote_to"] is None, "这一趟零写入，`wrote_to` 不许编一个路径"
    assert got["existing_path"] == rel, got
    assert got["same_bytes"] is True, "同 sha 的字节又下了一份 —— 留痕要能当场回答这一点"
    assert "孤儿" in str(got["why"]), got
    assert _files(store, "000001") == [NAME_WITH_AUTHORS]


def test_d_anti_vacuum_without_the_receipt_the_second_download_is_silent(
        store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    """d（反真空）：把回执摘掉 ⇒ 同一趟必须一条留痕都没有（证明 d 的绿是回执给的）。"""
    monkeypatch.setattr(RO, "_duplicate_download_receipt", lambda *_a, **_k: None)
    _seed_row_with_bytes(store)
    add_request(store, "r-0001")
    res = _agent(store, _Downloader(PDF_BYTES)).run_once()
    receipts = [e for e in store.read_events()
                if e.get("message") == "duplicate_download_refused"]
    assert receipts == [], "回执被摘掉之后还有留痕 —— 这条反真空量不到 d 的绿"
    assert res.landing_refused == 0, res.to_dict()
    assert _files(store, "000001") == [NAME_WITH_AUTHORS], "摘掉回执不该顺带改变落点判据"


# ----------------------------------------------------- e .html / WAF 页不进文献目录


@pytest.mark.parametrize("status,suffix", [
    ("ok", ".html"),
    ("ok", ".xml"),
    ("content_mismatch", ".html"),
])
def test_e_non_literature_pages_never_land_in_the_entry(store: Store, status: str,
                                                        suffix: str) -> None:
    """e：页类字节（WAF challenge 页 / cookie 页 / 错误体）不许进 `<文献号>/`。

    它照旧留作证据（`downloads/rejected/`），但 `path` 恒为 None —— `literature.path`
    的语义是"这条文献的原件"。真机 2026-11-25 21:23:48 那份 2 020 B 的 `.html` 就住在
    `library/000001/`，和论文同 stem。
    """
    agent = AgentA(store, providers=[])
    staging = store.library / "agentflow-stage-fixture"
    staging.mkdir()
    staged = _write(staging / f"{NAME_PLAIN}{suffix}", PAGE_BYTES)
    landed, dl = agent._attach_staged(
        {"status": status, "_staged_path": str(staged), "url": "http://example.invalid/page"},
        "000001")

    assert landed is None, landed
    assert _files(store, "000001") == [], _files(store, "000001")
    assert str(dl.get("status")) == "content_mismatch", dl
    evidence = str(dl.get("evidence_path") or "")
    assert evidence.startswith(f"downloads/rejected/000001-{PAGE_SHA[:12]}"), evidence
    kept = store.root / evidence
    assert kept.is_file() and kept.read_bytes() == PAGE_BYTES
    assert dl["landing"]["rel"] is None and dl["landing"]["evidence"] == evidence, dl["landing"]


def test_e_anti_vacuum_without_the_page_judgement_the_html_lands_in_the_entry(
        store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    """e（反真空）：把页类判据摘掉 ⇒ 同一份 `.html` 必须落进 `<文献号>/`（红）。"""
    monkeypatch.setattr(AC, "EVIDENCE_SUFFIXES", ())
    agent = AgentA(store, providers=[])
    staging = store.library / "agentflow-stage-fixture"
    staging.mkdir()
    staged = _write(staging / f"{NAME_PLAIN}.html", PAGE_BYTES)
    landed, _dl = agent._attach_staged(
        {"status": "ok", "_staged_path": str(staged), "url": "http://example.invalid/page"},
        "000001")
    assert landed == f"000001/{NAME_PLAIN}.html", (
        "摘掉页类判据之后 html 没落进文献目录 —— 这条反真空量不到 e 的绿")


# ----------------------------------------------------- h 同内容复用的留痕（写侧）


def test_h_reuse_is_recorded_as_an_event_not_only_as_a_flag(store: Store) -> None:
    """h：同内容复用（零写入）也要留一条事件 —— "没落"与"落了"要分得开。"""
    agent = AgentA(store, providers=[])
    staging = store.library / "agentflow-stage-fixture"
    staging.mkdir()
    first = _write(staging / NAME_WITH_AUTHORS, PDF_BYTES)
    _landed, _dl1 = agent._attach_staged(
        {"status": "ok", "_staged_path": str(first), "url": "http://example.invalid/1.pdf"},
        "000001")
    second = _write(staging / NAME_PLAIN, PDF_BYTES)
    _landed2, dl2 = agent._attach_staged(
        {"status": "ok", "_staged_path": str(second), "url": "http://example.invalid/2.pdf"},
        "000001")

    res = ARunResult()
    with store.tx("literature", actor="agent-A") as tx:
        RO._record_landing_receipt(tx, res, "r-0001", "000009", "000001", dl2)
    events = [e for e in store.read_events()
              if e.get("message") == "download.same_content_already_at"]
    assert len(events) == 1, events
    assert events[0]["rel"] == f"000001/{NAME_WITH_AUTHORS}", events[0]
    assert events[0]["wrote_to"] is None, events[0]
    assert res.landing_reused == 1, res.to_dict()
