# -*- coding: utf-8 -*-
"""TEXTPROMOTE：候选期抽读件在登记那一刻归位到 `library/<6位号>/<stem>.txt`。

## 这一份守的是什么

真机 `sunflower-digest-2` / `sunflower-digest-3` 的现场（`agentflow/temp/incident2/REPORT.md` ②）：
A 在候选期 `text.extract(lit_id="cand:<槽位>")` 把正文落进 `out/texts/`，而登记成
`literature` 的那一刻没有任何一步把它按号归位 —— `text_tools._text_dir` 的注释
逐字许诺"等登记之后再按号归位"，实现里没有这一环。结果 `download.fulltext=ok` 在书架上
查不到那份正文（`wellformed` 报 `literature_fulltext_missing`），而收工门八格一格都不读它。

修法两处，本文件各钉一半：

* 落点实现唯一在 `locallib.land_read_text`，挂载点是 `litstage.admit_all`（结算点：
  登记成功、`literature.path` 落定之后）；
* `wellformed` 的 `literature_fulltext_missing` 从 `warning` 升 `error`，并且接进收工门的
  `acceptance` 那一格（`closing.literature_fulltext_reading` 只数同一份读数）。

## 八条判据（红端 / 反真空）

| # | 判据 | 本文件里的用例 |
|---|---|---|
| a | 候选抽读件存在 + 登记成功 ⇒ 号目录里 `.txt` 就位、同 sha | `test_a_*` |
| b | 登记但候选没抽读过 ⇒ 零新文件、零伪造（不建目录） | `test_b_*` |
| c | 号目录已有同内容 ⇒ 复用、不重写 | `test_c_*` |
| d | 号目录已有不同内容 ⇒ 报冲突、不覆盖 | `test_d_*` |
| e | 落成留痕一条（事件带 从哪来 / 落到哪 / sha） | `test_e_*` |
| f | 升 error 后真机同形的缺 `.txt` 必须被报成 error | `test_f_*` |
| g | 反真空：把归位那一步摘掉 ⇒ a 红、f 仍红（两道各自承重） | `test_g_*` |
| h | 反真空：把 wellformed 那条降回 warning ⇒ 门那一格仍红 | `test_h_*` |

判据的"检材"用 `tests/fixtures/real_pdfs/` 下那两份真机 PDF（真字节、有文本层）：
造一份假 `%PDF-1.4` 会让"抽读"退回"抽取器拒绝"，量到的就不是这条链。
"""
from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

import pytest

from agentflow import closing as CL
from agentflow import litavail as LAV
from agentflow import litread as LR
from agentflow import litstage as LS
from agentflow import locallib as LL
from agentflow.store import Store
from agentflow.tools import build_for_role
from agentflow.wellformed import driver as WF
from agentflow.wellformed.registry import RULES

from conftest import add_literature, add_request, lit_readback, write_library_file

ROOT = Path(__file__).resolve().parents[1]

#: 真·可抽读 PDF（历史真机下载；`test_rehearsal_seedreh_workspace_ingest.py` 用的同一份）。
REAL_PDF = ROOT / "tests" / "fixtures" / "real_pdfs" / "graph-subshifts.pdf"

RID = "r-000001"
TEXT = ("Fixture candidate body. This stands in for a paper's own arguments and "
        "examples; the promotion step must copy exactly these bytes.\n")
SHA = hashlib.sha256(TEXT.encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------- 夹具


def _reg(store: Store):
    """A 的工具面（判据打在工具层，不直接调内部函数）。"""
    registry = build_for_role("A", store=store, workspace_root=store.root).registry
    registry.bound_role = "A"
    return registry


def _pdf_into_workspace(store: Store, *, name: str = "graph-subshifts.pdf") -> Path:
    """把真 PDF 复制进工作区的 `downloads/`（绝不动 `tests/fixtures/` 里那一份）。

    为什么必须先复制：登记路径的 `_adopt_file` 对"不在投放处、也没被声明"的字节
    是 `shutil.move`。直接拿 `tests/fixtures/real_pdfs/` 下那份去抽读，登记那一刻它会被
    搬进 `library/<号>/` —— 判据跑一趟就把仓库里的检材搬走了（下一趟整组红）。
    """
    dest = store.root / "downloads" / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(REAL_PDF, dest)
    return dest


def _mark_read(store: Store, slot: str) -> str:
    """模拟 A 的 `fs.read`（读证据闸的第四步）：把观察台账指向回执记的那一版。"""
    from agentflow import fs_observation as OBS

    receipt = LAV.receipts_by_slot(store.root)[str(slot)]
    OBS.observed_gate().set(OBS.current_owner(), str(receipt["text_abs"]),
                            OBS.Observation(OBS.OBS_PRESENT, receipt["text_version"]))
    LAV.record_availability(store.root, RID, str(slot), LAV.READABLE)
    return str(receipt["text_abs"])


def _stage_one(store: Store, reg, *, title: str = "Graph subshifts and their entropy",
               doi: str = "10.9999/graph-subshifts", url: str = "") -> str:
    """暂存一条候选，返回槽位号。"""
    add_request(store, RID, topic="graph subshifts")
    staged = reg.call("lit.stage_add", request_id=RID, entries=[{
        "title": title, "doi": doi, "provider": "stub", "year": 2020,
        "type_code": "J", "url": url or "https://example.invalid/graph-subshifts.pdf",
        "relevance": "与本次检索相关（题名）",
    }])
    assert staged.ok, staged.error
    return str(staged.unwrap()["staged"][0]["slot"])


def _admit_one(store: Store, reg, slot: str) -> str:
    """走完判收 + 提交（真注册路径），返回新发出来的 lit_id。"""
    lit_readback(reg, RID)
    judged = reg.call("lit.admit", slots=[slot], request_id=RID)
    assert judged.ok, judged.error
    settled = reg.call("lit.admit_all", request_id=RID)
    assert settled.ok, settled.error
    ids = [str(x.get("lit_id") or "") for x in settled.unwrap().get("admitted") or []]
    assert len(ids) == 1 and ids[0], settled.unwrap()
    return ids[0]


def _row(store: Store, lit_id: str) -> dict:
    return next(dict(r) for r in store.rows("literature")
                if str(r.get("lit_id") or "") == lit_id)


def _files_in_entry(store: Store, lit_id: str) -> list[str]:
    d = store.library / lit_id
    if not d.is_dir():
        return []
    return sorted(p.name for p in d.iterdir() if p.is_file())


def _snapshot_library(store: Store) -> dict[str, str]:
    out: dict[str, str] = {}
    if not store.library.is_dir():
        return out
    for p in sorted(store.library.rglob("*")):
        if p.is_file():
            out[p.relative_to(store.library).as_posix()] = hashlib.sha256(
                p.read_bytes()).hexdigest()
    return out


# --------------------------------------------------------------------------- a 正控


def test_a_a_candidate_read_text_lands_in_the_entry_directory_with_the_same_sha(store):
    """a. 候选抽读件存在 + 登记成功 ⇒ `library/<号>/<原件 stem>.txt` 就位、同 sha。

    改前读数（真机 sunflower-digest-3，HEAD `4cc364b3`）：
    `out/texts/cand-000008.txt` 47403 B 在，而 `library/000008/` 只有 PDF；
    `000006` 那一份纯属后来又一次 `text.extract` 的偶然（源恰好是书架里那份 PDF）。
    """
    assert REAL_PDF.is_file(), f"缺真 PDF 检材：{REAL_PDF}"
    pdf = _pdf_into_workspace(store)
    reg = _reg(store)
    slot = _stage_one(store, reg)
    got = reg.call("text.extract", path=str(pdf), lit_id=f"cand:{slot}")
    assert got.ok, got.error
    text_abs = Path(got.unwrap()["abs_path"])
    assert text_abs == (store.root / "out" / "texts" / f"cand-{slot}.txt"), text_abs
    _mark_read(store, slot)

    lit_id = _admit_one(store, reg, slot)

    row = _row(store, lit_id)
    assert str(row.get("path") or "").startswith(f"{lit_id}/"), row
    assert str(row.get("path") or "").endswith(".pdf"), row
    # 目标名必须由 `litread.text_rel(行上的 path)` 现算：同目录、同 stem。
    target_rel = LR.text_rel(str(row["path"]))
    target = store.library / target_rel
    assert target.is_file(), (
        f"登记之后号目录里没有抽读件：{sorted(_files_in_entry(store, lit_id))}")
    # 命名的来源是"行上的原件名"，不是候选名（`cand-<槽位>`）：后者会造出第二套名字。
    assert "cand-" not in target.name, target.name
    # 内容与候选期那份逐字节相同（sha 相等，不是"差不多"）。
    receipt = LAV.receipts_by_slot(store.root)[slot]
    assert hashlib.sha256(target.read_bytes()).hexdigest() == receipt["sha256"]
    assert target.read_bytes() == text_abs.read_bytes()
    # 复制不是搬走：`out/texts/` 那一份是抽读回执的锚，必须还在。
    assert text_abs.is_file(), "抽读件被搬走了 —— 回执的 text_abs 从此指空"
    # downloaded 过来的原件也在同一条目录里（一条文献一条目录 = 原件 + 同 stem 正文）。
    assert str(row["path"]).rsplit("/", 1)[1].rsplit(".", 1)[0] == \
        target.name.rsplit(".", 1)[0]


def test_a2_the_full_type_shelf_reads_clean_after_the_promotion(store):
    """a' 归位之后 `wellformed --kind literature` 对这一条是 ok（整条链的自洽读法）。"""
    assert REAL_PDF.is_file(), f"缺真 PDF 检材：{REAL_PDF}"
    pdf = _pdf_into_workspace(store)
    reg = _reg(store)
    slot = _stage_one(store, reg)
    assert reg.call("text.extract", path=str(pdf),
                    lit_id=f"cand:{slot}").ok
    _mark_read(store, slot)
    _admit_one(store, reg, slot)

    got = WF.check_kind("literature", store.root)
    assert got.state == "ok", [f.as_dict() for f in got.findings]
    assert CL.literature_fulltext_reading(store.root)["missing"] == []


def test_a3_the_text_lands_next_to_its_original_when_the_dir_is_not_the_lit_id(store):
    """a'' 真机同形：`literature.path` 的首段是候选槽位号而不是文献号时怎么落。

    现场（`sunflower-digest-3`，`data/events.jsonl#seq 341`）：A 在登记前自己
    `fs.move(dst="library/000006/…pdf")`（会话 06:13:27），登记路径 `_adopt_file`
    见"这份字节已在 library 里"就直接采用那个相对名 ⇒ `literature#000000.path =
    "000006/…pdf"`。抽读件必须跟着原件所在那条目录落（`wellformed` / `fs.read`
    都只按 `text_rel(path)` 找它）；硬拼 `library/<lit_id>/` 会让两者分居两条目录，
    判据永远红。本用例钉的就是这一档，外加如实记下 `dir_matches_lit_id=False`。
    """
    write_library_file(store, "000006/paper.pdf", "%PDF-1.4 fixture")
    add_literature(store, "000000", title="Machine-shaped row", path="000006/paper.pdf",
                   download={"status": "ok", "fulltext": "ok"})
    src = store.root / "out" / "texts" / "cand-000006.txt"
    src.parent.mkdir(parents=True, exist_ok=True)
    src.write_bytes(TEXT.encode("utf-8"))
    LAV.record_read(store.root, RID, "000006", LR.FULLTEXT_OK,
                    source="000006/paper.pdf", text="out/texts/cand-000006.txt",
                    text_abs=str(src), chars=len(TEXT), sha256=SHA,
                    note="text.extract")
    readings = LS.promote_candidate_read_texts(store, [{"slot": "000006",
                                                       "lit_id": "000000"}])
    assert len(readings) == 1, readings
    got = readings[0]
    assert got["status"] == LL.TEXT_LAND_WRITTEN, got
    assert got["rel"] == "000006/paper.txt", got
    assert got["dir_matches_lit_id"] is False, got
    assert "不一致" in str(got.get("why") or ""), got
    assert (store.library / "000006" / "paper.txt").read_bytes() == src.read_bytes()
    assert not (store.library / "000000").exists(), (
        "抽读件被挪进了另一个号目录 —— 与原件分居两条目录")
    # 同一条判据（`wellformed`）读这一份：声明与盘面现在一致了（这一档不再报）。
    codes = [f.code for f in WF.check_kind("literature", store.root).findings]
    assert "literature_fulltext_missing" not in codes, codes


# --------------------------------------------------------------------------- b 负控


def test_b_no_candidate_extract_means_zero_new_files_and_zero_fabrication(store):
    """b. 登记了但候选期没抽读过 ⇒ 不归位、不建目录、不造空文件。

    "没抽过"是正常态（例如仅题录的存量行、或抽读件在提交前被删掉/清理）。这一档
    最常见的写坏法是"目标不存在就先 `mkdir` + `touch`"，那样书架里会多出一条没有字节的
    `.txt`，`wellformed` 还会因为"文件在"而判这条规则绿 —— 一个 0 字节的文件冒充正文。
    """
    before = _snapshot_library(store)
    add_literature(store, "000000", title="Only metadata", path="000000/paper.pdf",
                   download={"status": "ok", "fulltext": "ok"})
    # 行上 path 指的原件都不在盘上也无所谓：这一格问的是"归位会不会凭空造文件"。

    readings = LS.promote_candidate_read_texts(store, [{"slot": "000007",
                                                        "lit_id": "000000"}])
    assert len(readings) == 1 and readings[0]["status"] == LL.TEXT_LAND_NO_SOURCE, readings
    assert _snapshot_library(store) == before
    assert not (store.library / "000000").exists(), (
        "候选没抽过却建出了号目录（空目录 + 将来一个空的 .txt）")

    # 落点函数自己也是同一档：没有源就什么也不写。
    reading: dict = {}
    rel, dest = LL.land_read_text(store.library, "000000",
                                  literature_path="000000/paper.pdf",
                                  source=None, reading=reading)
    assert (rel, dest) == ("000000/paper.txt", None), (rel, dest)
    assert reading["status"] == LL.TEXT_LAND_NO_SOURCE, reading
    assert _snapshot_library(store) == before
    assert not (store.library / "000000").exists()


# --------------------------------------------------------------------------- c 幂等


def test_c_the_same_content_is_reused_and_never_rewritten(store):
    """c. 号目录已有同内容 ⇒ `reused`，一个字节都不重写。"""
    src = store.root / "out" / "texts" / "cand-000000.txt"
    src.parent.mkdir(parents=True, exist_ok=True)
    src.write_bytes(TEXT.encode("utf-8"))
    write_library_file(store, "000000/paper.pdf", "%PDF-1.4 fixture")
    first: dict = {}
    rel1, dest1 = LL.land_read_text(store.library, "000000",
                                    literature_path="000000/paper.pdf",
                                    source=src, sha256_hex=SHA, reading=first)
    assert rel1 == "000000/paper.txt" and first["status"] == LL.TEXT_LAND_WRITTEN, first
    stamp = dest1.stat().st_mtime_ns
    bytes_before = dest1.read_bytes()

    second: dict = {}
    rel2, dest2 = LL.land_read_text(store.library, "000000",
                                    literature_path="000000/paper.pdf",
                                    source=src, sha256_hex=SHA, reading=second)
    assert rel2 == rel1 and second["status"] == LL.TEXT_LAND_REUSED, second
    assert dest2 == dest1
    assert dest2.read_bytes() == bytes_before
    assert dest2.stat().st_mtime_ns == stamp, "同内容被重写了（mtime 变了）"
    assert _files_in_entry(store, "000000") == ["paper.pdf", "paper.txt"]


# --------------------------------------------------------------------------- d 冲突


def test_d_a_different_existing_text_is_a_conflict_and_is_never_overwritten(store):
    """d. 号目录已有不同内容 ⇒ `conflict`，不覆盖（后到者不许静默取胜）。"""
    src = store.root / "out" / "texts" / "cand-000001.txt"
    src.parent.mkdir(parents=True, exist_ok=True)
    src.write_bytes(TEXT.encode("utf-8"))
    write_library_file(store, "000000/paper.pdf", "%PDF-1.4 fixture")
    keep = "另一份正文（例如上一次抽取的版本）\n"
    existing = write_library_file(store, "000000/paper.txt", keep)
    before_sha = hashlib.sha256(existing.read_bytes()).hexdigest()

    reading: dict = {}
    rel, dest = LL.land_read_text(store.library, "000000",
                                  literature_path="000000/paper.pdf",
                                  source=src, sha256_hex=SHA, reading=reading)
    assert rel == "000000/paper.txt"
    assert reading["status"] == LL.TEXT_LAND_CONFLICT, reading
    assert reading["sha256"] != reading["target_sha256"], reading
    assert hashlib.sha256(existing.read_bytes()).hexdigest() == before_sha, (
        "已存在的不同内容被覆盖了")
    assert existing.read_text(encoding="utf-8") == keep


def test_d2_a_source_that_changed_under_the_receipt_is_not_written(store):
    """d' 源文件与回执 sha 不符 ⇒ `text_changed`，不写（三态：不是"没查"）。"""
    src = store.root / "out" / "texts" / "cand-000002.txt"
    src.parent.mkdir(parents=True, exist_ok=True)
    src.write_bytes(TEXT.encode("utf-8"))
    write_library_file(store, "000000/paper.pdf", "%PDF-1.4 fixture")
    reading: dict = {}
    rel, dest = LL.land_read_text(store.library, "000000",
                                  literature_path="000000/paper.pdf",
                                  source=src, sha256_hex="0" * 64, reading=reading)
    assert reading["status"] == LL.TEXT_LAND_TEXT_CHANGED, reading
    assert dest is None
    assert not (store.library / "000000" / "paper.txt").exists()


# --------------------------------------------------------------------------- e 留痕


def test_e_the_promotion_leaves_one_event_with_from_to_and_sha(store):
    """e. 落成之后留痕一条：从哪来（`text_abs`）、落到哪（`rel`）、sha。

    摘掉 `tx.info("text.land_read_text", …)` ⇒ 这条读数没有，而文件照样在 ——
    所以留痕不能靠"看盘上的文件猜第几笔写的"。
    """
    assert REAL_PDF.is_file(), f"缺真 PDF 检材：{REAL_PDF}"
    pdf = _pdf_into_workspace(store)
    reg = _reg(store)
    slot = _stage_one(store, reg)
    assert reg.call("text.extract", path=str(pdf), lit_id=f"cand:{slot}").ok
    text_abs = _mark_read(store, slot)
    lit_id = _admit_one(store, reg, slot)
    target_rel = LR.text_rel(str(_row(store, lit_id)["path"]))

    events = [e for e in store.read_events()
              if e.get("op") == "info" and e.get("message") == "text.land_read_text"]
    assert len(events) == 1, [e for e in store.read_events() if e.get("op") == "info"]
    ev = events[0]
    assert str(ev.get("slot")) == slot, ev
    assert str(ev.get("lit_id")) == lit_id, ev
    assert str(ev.get("rel")) == target_rel, ev
    assert str(ev.get("status")) == LL.TEXT_LAND_WRITTEN, ev
    assert str(ev.get("source") or "") == text_abs, ev
    assert str(ev.get("sha256") or "") == hashlib.sha256(
        (store.library / target_rel).read_bytes()).hexdigest(), ev


# --------------------------------------------------------------------------- f 升 error


def _machine_shaped_workspace(store: Store, *, with_text: bool) -> None:
    """真机 `sunflower-digest-3` 同形的三条行：000006 有 `.txt`，000008/000011 没有。"""
    write_library_file(store, "000006/erdos-rado.pdf", "%PDF-1.4 000006")
    write_library_file(store, "000008/improved-bounds.pdf", "%PDF-1.4 000008")
    write_library_file(store, "000011/rao-coding.pdf", "%PDF-1.4 000011")
    if with_text:
        write_library_file(store, "000006/erdos-rado.txt", "000006 的正文\n")
        write_library_file(store, "000008/improved-bounds.txt", "000008 的正文\n")
        write_library_file(store, "000011/rao-coding.txt", "000011 的正文\n")
    else:
        write_library_file(store, "000006/erdos-rado.txt", "000006 的正文\n")
    for lid, name in (("000000", "000006/erdos-rado.pdf"),
                      ("000001", "000008/improved-bounds.pdf"),
                      ("000002", "000011/rao-coding.pdf")):
        add_literature(store, lid, title=f"Paper {lid}", path=name,
                       download={"status": "ok", "fulltext": "ok"})


def test_f_missing_fulltext_is_now_an_error_on_the_machine_shaped_rows(store):
    """f. `fulltext=ok` 而号目录里没有 `.txt` ⇒ `severity=error`（改前是 warning）。

    真机读数（`sunflower-digest-3`，2026-11-26）：000008 / 000011 两行报
    `literature_fulltext_missing`，而 `library/000006` 那份 `.txt` 在（所以 000006 不报）。
    """
    _machine_shaped_workspace(store, with_text=False)
    got = WF.check_kind("literature", store.root)
    assert got.state == "malformed", [f.as_dict() for f in got.findings]
    hits = [f for f in got.findings if f.code == "literature_fulltext_missing"]
    assert len(hits) == 2, [f.as_dict() for f in got.findings]
    assert [f.severity for f in hits] == ["error", "error"], [f.severity for f in hits]
    assert all("000008" in f.detail or "000011" in f.detail for f in hits), \
        [f.detail for f in hits]
    # 门的读数与这是一份：不是第二套判据。
    reading = CL.literature_fulltext_reading(store.root)
    assert reading["checked"] is True and len(reading["missing"]) == 2, reading


# --------------------------------------------------------------------------- g 反真空


def test_g_removing_the_promotion_turns_a_red_and_leaves_f_red(store, monkeypatch):
    """g. 反真空：把归位那一步摘掉 ⇒ a 红、f 仍红（证明两道各自承重）。

    * a 红 = 登记之后号目录里没有抽读件（与 `test_a_*` 同一断言，反向）；
    * f 红 = `wellformed` 报 `literature_fulltext_missing`（与 `test_f_*` 同一判据，
      对象是这条真登记的行走出来的现场）。

    这一条同时是"门不是装饰"的前半：缺正文这件事在摘掉归位之后必然由 f 抓住，
    所以 a 修好之后 f 才有机会变绿（`test_a2_*`）。
    """
    monkeypatch.setattr(LS, "_promote_created_reads",
                        lambda *a, **k: [])   # 摘掉归位
    assert REAL_PDF.is_file(), f"缺真 PDF 检材：{REAL_PDF}"
    pdf = _pdf_into_workspace(store)
    reg = _reg(store)
    slot = _stage_one(store, reg)
    assert reg.call("text.extract", path=str(pdf), lit_id=f"cand:{slot}").ok
    _mark_read(store, slot)
    lit_id = _admit_one(store, reg, slot)

    target_rel = LR.text_rel(str(_row(store, lit_id)["path"]))
    assert not (store.library / target_rel).exists(), (
        "归位那一步被摘掉了，号目录里却还是出现了抽读件 —— 说明有别处也在写它")
    assert "cand-" not in target_rel
    # 候选期那份还在原处（没有人搬它），这正是事故的形态：两份资产、两个主人。
    assert (store.root / "out" / "texts" / f"cand-{slot}.txt").is_file()
    got = WF.check_kind("literature", store.root)
    hits = [f for f in got.findings if f.code == "literature_fulltext_missing"]
    assert len(hits) == 1, [f.as_dict() for f in got.findings]
    assert hits[0].severity == "error"
    assert CL.literature_fulltext_reading(store.root)["missing"], "门那一格也必须是红的"


# --------------------------------------------------------------------------- h 反真空


def _acceptance_cell(store: Store) -> CL.ClosingReport:
    """只跑收工门的 `acceptance` 那一格（不跑另外七格：本判据问的是这一格的接线）。"""
    rep = CL.ClosingReport()
    CL._check_acceptance(rep, store, ".")
    return rep


def test_h_downgrading_the_rule_back_to_warning_leaves_the_gate_cell_red(store, monkeypatch):
    """h. 反真空：把 wellformed 那条降回 `warning` ⇒ 门那一格仍必须红。

    这一条钉的是"接线"本身：门读的是 `code`（`literature_fulltext_missing`），
    不是 `severity`。如果门读 severity，那么"把规则降回 warning"就能让门静默变绿 ——
    那正是真机 `sunflower-digest-2` 收工时 8/8、而读数里躺着 5 条缺正文的形态。
    """
    _machine_shaped_workspace(store, with_text=False)
    # ---- 对照（绿端）：同一份盘上把缺的两份 `.txt` 补齐 ⇒ 这一格不再报这条 blocker。
    other = Store(store.root.parent / "ws_with_text")
    other.init()
    _machine_shaped_workspace(other, with_text=True)
    green = _acceptance_cell(other)
    assert "literature_fulltext_missing" not in [f.code for f in green.findings], (
        green.findings)
    assert green.status.get("acceptance") != "fail" or "literature_fulltext_missing" not in (
        " ".join(f.detail for f in green.findings))

    # ---- 对照（升 error 后的红端）：缺正文 ⇒ 这一格 fail + blocker。
    red = _acceptance_cell(store)
    assert red.status.get("acceptance") == "fail", red.status
    codes = [f.code for f in red.findings]
    assert "literature_fulltext_missing" in codes, codes
    blocker = next(f for f in red.findings if f.code == "literature_fulltext_missing")
    assert blocker.level == "blocker", blocker

    # ---- 反真空：把那条规则重新打成 warning（模拟"降回改前那一档"）⇒ 仍然红。
    original = RULES["literature"]["fulltext_on_disk"]

    def _downgraded(ctx):
        return [type(f)(f.kind, f.where, f.detail, "warning", f.code)
                for f in original(ctx)]

    monkeypatch.setitem(RULES["literature"], "fulltext_on_disk", _downgraded)
    downgraded_reading = WF.check_kind("literature", store.root)
    assert [f.severity for f in downgraded_reading.findings
            if f.code == "literature_fulltext_missing"] == ["warning", "warning"]
    still_red = _acceptance_cell(store)
    assert still_red.status.get("acceptance") == "fail", still_red.status
    assert "literature_fulltext_missing" in [f.code for f in still_red.findings], (
        "把 wellformed 那条降回 warning 之后门变绿了 ⇒ 门读的是 severity，不是判据")
