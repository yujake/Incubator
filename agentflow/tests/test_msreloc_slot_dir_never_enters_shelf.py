# -*- coding: utf-8 -*-
"""MSRELOC：候选槽位号永远不许变成书架上的文献目录。

## 事故现场（真机 `projects/sunflower-digest-3`，HEAD `acb9b748`）

`library/` 下四个目录叫 `000006 / 000008 / 000011 / 000015` —— 它们全是候选槽位号；
`data/literature.json` 的四行 `lit_id` 是 `000000 / 000001 / 000002 / 000003`，而四行的
`path` 首段恰好是那四个槽位号。`lit_candidates` 上的映射是齐的
（`data/events.jsonl` 的 `lit.close`：seq 349 / 3272 / 6113 记 `000006→000000`、
seq 8411 / 8458 记 `000008→000001`、seq 8670 / 9412 记 `000011→000002`、
seq 11030 记 `000015→000003`），但没有一步按这份映射搬原件。

成因（会话 `sessions/2026-11-26.jsonl` 里四笔 `fs.move`，`dst` 全是 `library/<槽位>/`）：
06:13:27（t-000003，→`library/000006/…pdf`）、08:14:59 与 08:16:05（t-000293，
→`library/000008/`、`library/000011/`）、08:49:46（t-000391，→`library/000015/`）。
模型这么做的理由是 `text.extract` 的相对路径基准只有 `library/`、且首段要 6 位号 ——
候选期它手上唯一的 6 位数就是槽位号。登记路径 `search_tools._adopt_file` 的
「已在 `library/` 内 ⇒ 原样返回」那一支于是把槽位目录当成了文献目录。

## 修法三处

1. 搬：`locallib.relocate_into_entry`（唯一实现，落点身份仍由 `library_landing` 给：
   内容 sha 优先、同名不同内容追加短哈希、绝不覆盖）；两个调用点共用它 ——
   结算点 `litstage.relocate_settled_originals`（主人：`slot→lit_id` + `store` +
   行上的 `path`/回执三样齐，也是唯一录得到 `slot` 的地方）与登记那一刻的
   `search_tools._adopt_file`；
2. 行上的 `path` 同步：结算点把 `literature.path` 改成 `<lit_id>/<名>`，
   抽读件归位（`locallib.land_read_text`）由 `litread.text_rel(path)` 现算落点 ⇒
   两样东西落在同一条号目录；
3. 两点收口：`_adopt_file` 不再把槽位目录当文献目录（交给搬迁）；
   `fs_tools._reserved_refusal` 拒"在书架里新建一个槽位号目录"。

## 判据（本文件）

| # | 判据 | 用例 |
|---|---|---|
| a | 端到端五格（`library/` 只有号目录 / 原件+同 stem `.txt` / `path` 首段==`lit_id` / 候选行上有映射 / 搬迁留痕一条） | `test_a_*` |
| b | 反真空：把搬迁摘成 no-op ⇒ 退回「槽位目录 + `path` 首段=槽位号」 | `test_b_*` |
| c | 抽读件与原件同目录（而且就是新号目录） | `test_a_*` 的第三格 + `test_c_*` |
| d | 同名不同内容 ⇒ 冲突档，绝不覆盖 | `test_c_*` |
| e | 写口拒绝在书架里新建槽位号目录 | `test_d_*` |
| f | `_adopt_file` 不再把槽位目录当文献目录 | `test_e_*` |
| g | 正控一：本来就在号目录里的 `path` 不被误搬 | `test_f_*` |
| g' | 正控二：字节从库外（`downloads/`）收编 ⇒ 直接落号目录、零搬迁 | `test_g_*` |
| h | 历史盘只读回放（`demo/lp-ball-22` 与 `projects/sunflower-digest-1/2/3`） | `test_h_*` |

判据的检材用 `tests/fixtures/real_pdfs/` 下的真 PDF（真字节、有文本层）：造一份假
`%PDF-1.4` 会让"抽读"退回"抽取器拒绝"，量到的就不是这条链。
"""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import pytest

from agentflow import litavail as LAV
from agentflow import litread as LR
from agentflow import litstage as LS
from agentflow import locallib as LL
from agentflow.store import Store
from agentflow.tools import build_for_role

from conftest import add_request, lit_readback

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent

#: 真·可抽读 PDF（历史真机下载；`test_lit_text_promotion.py` 用的同一份）。
REAL_PDF = ROOT / "tests" / "fixtures" / "real_pdfs" / "graph-subshifts.pdf"

RID = "r-000001"

#: 本判据故意让槽位号 ≠ 文献号（真机是 `000006→000000` 那一档）：
#: 先暂存一条哑候选吃掉槽位 `000000`，真候选拿 `000001`；而这一批第一次发号发的
#: 就是 `000000`。于是"`000001` 目录 ⇒ `000000` 目录"这件事在读数上不含糊。
DUMMY_SLOT = "000000"
SLOT = "000001"


# --------------------------------------------------------------------------- 夹具


def _reg(store: Store):
    """A 的工具面（判据打在工具层，不直接调内部函数）。"""
    registry = build_for_role("A", store=store, workspace_root=store.root).registry
    registry.bound_role = "A"
    return registry


def _real_pdf_into(store: Store, rel: str) -> Path:
    """把真 PDF 复制到 `library/<rel>`（等价于真机上模型 `fs.move` 进槽位目录那一步）。

    这不是桩：这是"待入库的字节已经在槽位目录里"这个前置状态——真机那四笔
    `fs.move` 造成的正是它。判据要测的是"从这里往后，产品链路会不会把它搬正"。
    复制而不是移动：`tests/fixtures/` 里那一份不许被搬走（下一趟整组红）。
    """
    dest = store.library / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(REAL_PDF, dest)
    return dest


def _stage(store: Store, reg, *, title: str, doi: str) -> str:
    staged = reg.call("lit.stage_add", request_id=RID, entries=[{
        "title": title, "doi": doi, "provider": "stub", "year": 2020,
        "type_code": "J", "url": f"https://example.invalid/{doi}.pdf",
        "relevance": "与本次检索相关（题名）",
    }])
    assert staged.ok, staged.error
    return str(staged.unwrap()["staged"][0]["slot"])


def _mark_read(store: Store, slot: str) -> str:
    """模拟 A 的 `fs.read`（读证据闸的第四步）：把观察台账指向回执记的那一版。"""
    from agentflow import fs_observation as OBS

    receipt = LAV.receipts_by_slot(store.root)[str(slot)]
    OBS.observed_gate().set(OBS.current_owner(), str(receipt["text_abs"]),
                            OBS.Observation(OBS.OBS_PRESENT, receipt["text_version"]))
    LAV.record_availability(store.root, RID, str(slot), LAV.READABLE)
    return str(receipt["text_abs"])


def _seed_two_slots(store: Store, reg) -> str:
    """暂存哑候选（吃掉槽位 `000000`）+ 真候选（拿 `000001`），返回真候选的槽位。"""
    add_request(store, RID, topic="graph subshifts")
    assert _stage(store, reg, title="A placeholder candidate never submitted",
                  doi="10.9999/placeholder") == DUMMY_SLOT
    assert _stage(store, reg, title="Graph subshifts and their entropy",
                  doi="10.9999/graph-subshifts") == SLOT
    return SLOT


def _settle(store: Store, reg, slot: str) -> tuple[str, dict, dict]:
    """走完「手动塞候选 → 手动批准 → 手动提交」，返回 `(lit_id, admit_all 回执, 行)`。"""
    lit_readback(reg, RID)
    judged = reg.call("lit.admit", slots=[slot], request_id=RID)
    assert judged.ok, judged.error
    settled = reg.call("lit.admit_all", request_id=RID, slots=[slot])
    assert settled.ok, settled.error
    data = settled.unwrap()
    out = [x for x in data.get("admitted") or [] if str(x.get("slot")) == slot]
    assert len(out) == 1, data
    lit_id = str(out[0]["lit_id"])
    row = next(dict(r) for r in store.rows("literature")
               if str(r.get("lit_id") or "") == lit_id)
    return lit_id, data, row


def _entry_dirs(store: Store) -> list[str]:
    if not store.library.is_dir():
        return []
    return sorted(p.name for p in store.library.iterdir() if p.is_dir())


def _files_in(store: Store, entry: str) -> list[str]:
    d = store.library / entry
    if not d.is_dir():
        return []
    return sorted(p.name for p in d.iterdir() if p.is_file())


def _relocation_events(store: Store) -> list[dict]:
    return [e for e in store.read_events()
            if e.get("op") == "info" and e.get("message") == "lit.relocate"]


def _head(rel: str) -> str:
    text = str(rel or "").replace("\\", "/")
    return text.split("/")[0] if "/" in text else ""


# --------------------------------------------------------------------------- a 端到端


def test_a_the_original_and_its_read_text_end_up_in_the_lit_id_directory(store):
    """a. 端到端五格：手动塞候选 → 手动批准 → 手动提交，逐格给读数。

    前置状态 = 真机同形：待入库的字节已经在 `library/000001/`（槽位号）里。
    这一步是前置条件本身，不是桩：真机那四笔 `fs.move` 造出来的就是它。
    往后全部是产品真实工具链（`lit.stage_add` / `lit.admit` / `lit.admit_all`）。
    """
    assert REAL_PDF.is_file(), f"缺真 PDF 检材：{REAL_PDF}"
    reg = _reg(store)
    slot = _seed_two_slots(store, reg)
    src_pdf = _real_pdf_into(store, f"{slot}/graph-subshifts.pdf")
    sha_before = hashlib.sha256(src_pdf.read_bytes()).hexdigest()

    # 候选期抽读（真机同一条路：`text.extract(lit_id="cand:<槽位>")` ⇒ `out/texts/`）
    got = reg.call("text.extract", path=f"{slot}/graph-subshifts.pdf",
                   lit_id=f"cand:{slot}")
    assert got.ok, got.error
    cand_text = Path(got.unwrap()["abs_path"])
    assert cand_text == store.root / "out" / "texts" / f"cand-{slot}.txt", cand_text
    _mark_read(store, slot)

    lit_id, data, row = _settle(store, reg, slot)

    # ---- 格 1：`library/` 下只有文献号目录（没有槽位号目录）
    assert _entry_dirs(store) == [lit_id], (
        f"library/ 下的目录是 {_entry_dirs(store)}，期望只有文献号 {lit_id!r}")
    assert not (store.library / slot).exists(), f"槽位目录 {slot} 还在书架上"

    # ---- 格 2：原件 + 与该目录下同 stem 的 `.txt` 都在
    files = _files_in(store, lit_id)
    assert files == [f"graph-subshifts.pdf", f"graph-subshifts.txt"], files
    assert (store.library / lit_id / "graph-subshifts.pdf").read_bytes() == src_pdf_bytes(
        REAL_PDF)
    # 抽读件是候选期那一份的逐字节拷贝（不是重新抽的、不是空的）
    assert (store.library / lit_id / "graph-subshifts.txt").read_bytes() == \
        cand_text.read_bytes()

    # ---- 格 3：`literature.path` 首段 == 该行 `lit_id`
    assert _head(str(row.get("path") or "")) == lit_id, row.get("path")
    assert str(row.get("path")) == f"{lit_id}/graph-subshifts.pdf", row
    # 抽读件的落点由 `text_rel(path)` 现算 ⇒ 与原件同目录（这是"不许一个新号目录、
    # 一个槽位目录"的那条判据）
    assert LR.text_rel(str(row["path"])) == f"{lit_id}/graph-subshifts.txt"
    # 字节没变：搬迁是搬，不是重新编码
    assert hashlib.sha256(
        (store.library / lit_id / "graph-subshifts.pdf").read_bytes()).hexdigest() == \
        sha_before

    # ---- 格 4：`lit_candidates` 行上有 slot→lit_id 映射
    cand_row = next(dict(r) for r in store.rows("lit_candidates")
                    if str(r.get("slot")) == slot)
    assert str(cand_row.get("lit_id")) == lit_id, cand_row
    assert str(cand_row.get("status")) == "admitted", cand_row.get("status")

    # ---- 格 5：搬迁留痕一条（from / to / slot / lit_id / sha256 五格齐）
    moves = [e for e in _relocation_events(store)
             if str(e.get("slot")) == slot
             and e.get("status") in (LL.RELOCATE_MOVED, LL.RELOCATE_AT_REGISTRATION)]
    assert len(moves) == 1, _relocation_events(store)
    ev = moves[0]
    assert str(ev.get("from")) == f"{slot}/graph-subshifts.pdf", ev
    assert str(ev.get("to")) == f"{lit_id}/graph-subshifts.pdf", ev
    assert str(ev.get("lit_id")) == lit_id, ev
    assert str(ev.get("slot")) == slot, ev
    assert str(ev.get("sha256")) == sha_before, ev
    # 回执里也有同一份读数（不是只有事件流）
    reloc = [x for x in data.get("relocations") or []
             if str(x.get("slot")) == slot]
    assert len(reloc) == 1 and str(reloc[0].get("to")) == f"{lit_id}/graph-subshifts.pdf", \
        data.get("relocations")


def src_pdf_bytes(path: Path) -> bytes:
    """检材的字节（单独成函数只为让上面那条断言读得平）。"""
    return path.read_bytes()


# --------------------------------------------------------------------------- b 反真空


def test_b_removing_the_relocation_restores_the_slot_directory_shape(store, monkeypatch):
    """b. 反真空：把搬迁那一步摘成 no-op ⇒ 同一流程退回坏形态（红）。

    钉的是"搬迁确实是那一条判据的承重点"：摘掉之后
    ① `library/` 下留着槽位号目录、没有号目录；
    ② `literature.path` 的首段 == 槽位号（不是 `lit_id`）。
    这两条正是 `test_a_*` 的格 1 与格 3 的反向 —— 所以"格 1/格 3 绿"不可能是
    `_adopt_file` 或抽读件归位顺手捞回来的。
    """
    assert REAL_PDF.is_file(), f"缺真 PDF 检材：{REAL_PDF}"

    def _noop(library, lit_id, *, literature_path=None, reading=None):
        # 摘掉搬迁：一个字节都不动、回执照原样（没有 status ⇒ 调用方无从"以为搬过"）
        return str(literature_path or ""), None

    monkeypatch.setattr(LL, "relocate_into_entry", _noop)
    reg = _reg(store)
    slot = _seed_two_slots(store, reg)
    _real_pdf_into(store, f"{slot}/graph-subshifts.pdf")
    assert reg.call("text.extract", path=f"{slot}/graph-subshifts.pdf",
                    lit_id=f"cand:{slot}").ok
    _mark_read(store, slot)

    lit_id, data, row = _settle(store, reg, slot)

    # ① 坏形态回来了：书架上是槽位目录，没有号目录
    assert _entry_dirs(store) == [slot], _entry_dirs(store)
    assert not (store.library / lit_id).exists()
    # ② path 首段 == 槽位号（正是真机 `000000 → 000006/…pdf` 那一档）
    assert _head(str(row.get("path") or "")) == slot, row.get("path")
    assert row.get("path") == f"{slot}/graph-subshifts.pdf", row
    # 搬过的痕迹一条都没有
    assert not [e for e in _relocation_events(store)
                if e.get("status") == LL.RELOCATE_MOVED], _relocation_events(store)


# --------------------------------------------------------------------------- c/d 冲突


def test_c_a_same_name_different_content_never_overwrites(store):
    """d. 号目录里同名的另一份不同内容 ⇒ 冲突档，既有那一份一个字节都不动。

    落点身份仍只由 `locallib.library_landing` 给：同名不同内容 ⇒ 追加内容短哈希，
    绝不覆盖（覆盖会毁掉已建立的引文定位）。
    """
    keep_text = b"%PDF-1.4 keep me\n" + b"x" * 64
    keep = store.library / "000000" / "paper.pdf"
    keep.parent.mkdir(parents=True, exist_ok=True)
    keep.write_bytes(keep_text)
    keep_sha = hashlib.sha256(keep_text).hexdigest()

    incoming = store.library / "000009" / "paper.pdf"
    incoming.parent.mkdir(parents=True, exist_ok=True)
    incoming.write_bytes(b"%PDF-1.4 different bytes\n" + b"y" * 64)
    in_sha = hashlib.sha256(incoming.read_bytes()).hexdigest()

    reading: dict = {}
    rel, where = LL.relocate_into_entry(store.library, "000000",
                                        literature_path="000009/paper.pdf",
                                        reading=reading)
    assert reading["status"] == LL.RELOCATE_MOVED, reading
    assert rel != "000000/paper.pdf", reading          # 没占既有那个名字
    assert where is not None and where.is_file()
    assert hashlib.sha256(where.read_bytes()).hexdigest() == in_sha
    # 既有那一份：内容与字节数都没动
    assert hashlib.sha256(keep.read_bytes()).hexdigest() == keep_sha
    assert keep.read_bytes() == keep_text
    # 搬空了的槽位目录被清掉（书架只留号目录）
    assert not (store.library / "000009").exists()
    assert rel.startswith("000000/paper-") and rel.endswith(".pdf"), rel


# --------------------------------------------------------------------------- e 写口


def test_d_the_write_port_refuses_a_new_slot_directory_in_the_library(store):
    """e. 写口拒绝"在书架里新建一个槽位号目录"（缺陷的来源那一刀）。

    `library/000001/` 此刻不在盘上，而 `000001` 是候选槽位号（不是文献号）——
    真机那四笔 `fs.move` 正是这么把槽位目录造出来的。三个写口都要拒，
    而且拒信要点名"这不是文献号目录"。
    """
    reg = _reg(store)
    add_request(store, RID, topic="graph subshifts")
    assert _stage(store, reg, title="Slot 0 placeholder candidate",
                  doi="10.9999/placeholder") == DUMMY_SLOT
    assert _stage(store, reg, title="Graph subshifts and their entropy",
                  doi="10.9999/graph-subshifts") == SLOT
    # 前提：槽位目录此刻不存在（否则拒的原因会是别的）
    assert not (store.library / SLOT).exists()

    seed = store.root / "downloads" / "paper.pdf"
    seed.parent.mkdir(parents=True, exist_ok=True)
    seed.write_bytes(b"%PDF-1.4 pending\n")

    moved = reg.call("fs.move", src="downloads/paper.pdf",
                     dst=f"library/{SLOT}/paper.pdf")
    assert moved.ok is False, moved.data
    assert moved.meta.get("kind") == "library_dir_not_a_lit_id", moved.meta
    assert not (store.library / SLOT).exists(), "拒了却还是建出了槽位目录"

    written = reg.call("fs.write", path=f"library/{SLOT}/note.txt", content="x\n")
    assert written.ok is False, written.data
    assert written.meta.get("kind") == "library_dir_not_a_lit_id", written.meta
    assert not (store.library / SLOT).exists()

    # 正控：不是槽位号的目录名照旧放行（这条闸只堵"槽位号进书架"，不是把 library/ 封死）
    other = reg.call("fs.write", path="library/framework-staging/note.txt", content="x\n")
    assert other.ok is True, other.data
    # 正控：真正的文献号目录也放行（先造一行 literature）
    _assert_lit_id_dir_is_writable(store, reg)


def _assert_lit_id_dir_is_writable(store: Store, reg) -> None:
    """正控：`library/<真文献号>/` 可写（闸不是"凡 library/ 皆拒"）。"""
    with store.tx("literature", actor="agent-A", note="msreloc.probe") as tx:
        row = {
            "lit_id": "000042", "title": "Probe row", "type": "J", "summary": "",
            "path": None, "processed": False, "source_request_ids": [],
            "dedup_key": "title:probe row|*", "doi": None, "year": None,
            "authors": [], "venue": None, "language": None,
            "added_at": "2026-11-26T00:00:00+08:00",
            "download": {"status": "skipped", "error": "no_local_path"},
            "_keys": ["title:probe row|*"],
        }
        tx.upsert("literature", row, note="msreloc.probe")
    got = reg.call("fs.write", path="library/000042/note.txt", content="x\n")
    assert got.ok is True, got.data


# --------------------------------------------------------------------------- f _adopt_file


def test_e_adopt_file_no_longer_treats_the_slot_directory_as_the_literature_dir(store):
    """f. `_adopt_file` 的"已在 library 内 ⇒ 原样返回"那一支不再把槽位目录当文献目录。

    改前：文件在 `library/000001/…` ⇒ 相对名原样返回 ⇒ `literature.path` 首段是槽位号。
    改后：交给 `locallib.relocate_into_entry`（与结算点同一个实现）⇒ 登记回执里
    带 `relocation`，`from` 是槽位目录、`to` 是号目录；`literature.path` 首段是号。
    """
    assert REAL_PDF.is_file(), f"缺真 PDF 检材：{REAL_PDF}"
    reg = _reg(store)
    slot = _seed_two_slots(store, reg)
    _real_pdf_into(store, f"{slot}/graph-subshifts.pdf")
    assert reg.call("text.extract", path=f"{slot}/graph-subshifts.pdf",
                    lit_id=f"cand:{slot}").ok
    _mark_read(store, slot)
    lit_id, data, row = _settle(store, reg, slot)

    # 登记那一刻的回执（`search.register` 的 `relocation`）已经点明搬过
    receipts = [e for e in store.read_events()
                if e.get("op") == "info" and e.get("message") == "lit.relocate"
                and str(e.get("where")) == "search.register"]
    assert len(receipts) == 1, _relocation_events(store)
    rec = receipts[0]
    assert str(rec.get("status")) == LL.RELOCATE_MOVED, rec
    assert str(rec.get("from")) == f"{slot}/graph-subshifts.pdf", rec
    assert str(rec.get("to")) == f"{lit_id}/graph-subshifts.pdf", rec
    assert str(rec.get("lit_id")) == lit_id, rec
    # 行上与盘上都已经在号目录里
    assert _head(str(row.get("path") or "")) == lit_id
    assert (store.library / lit_id / "graph-subshifts.pdf").is_file()
    assert not (store.library / slot).exists()
    # 结算点的回执采用登记那条（`moved_at_registration`），不再搬第二次
    settled = [x for x in data.get("relocations") or [] if str(x.get("slot")) == slot]
    assert settled and settled[0]["status"] == LL.RELOCATE_AT_REGISTRATION, settled


# --------------------------------------------------------------------------- g 正控一


def test_f_a_path_already_in_its_entry_is_never_moved(store):
    """g. 正控一：`path` 首段本来就是文献号 ⇒ `already_in_entry`，一个字节都不动。

    没有这一条，`test_a_*` 的绿可以解释成"搬迁把什么都搬一遍"—— 那会把历史形态的
    正常行也搬走（`library/000003/…` 这类），而它们是本来就没有问题的行。
    """
    keep = store.library / "000003" / "paper.pdf"
    keep.parent.mkdir(parents=True, exist_ok=True)
    keep.write_bytes(b"%PDF-1.4 already in place\n")
    before = hashlib.sha256(keep.read_bytes()).hexdigest()
    stamp = keep.stat().st_mtime_ns

    reading: dict = {}
    rel, where = LL.relocate_into_entry(store.library, "000003",
                                        literature_path="000003/paper.pdf",
                                        reading=reading)
    assert reading["status"] == LL.RELOCATE_ALREADY_IN_ENTRY, reading
    assert (rel, where) == ("000003/paper.pdf", keep), (rel, where)
    assert keep.read_bytes() == b"%PDF-1.4 already in place\n"
    assert hashlib.sha256(keep.read_bytes()).hexdigest() == before
    assert keep.stat().st_mtime_ns == stamp, "正常行被重写了（mtime 变了）"
    assert _files_in(store, "000003") == ["paper.pdf"]


# --------------------------------------------------------------------------- g' 正控二


def test_g_bytes_adopted_from_outside_the_library_land_straight_in_the_entry(store):
    """g'. 正控二：字节在库外（`downloads/`）⇒ 收编直接落号目录，零搬迁。

    这条钉"正常路径不受影响"：`search.register` 把库外的文件收编进
    `library/<lit_id>/<名>`，`relocation` 是空对象（这一趟根本没走到"已在库内"那一支）。
    """
    reg = _reg(store)
    add_request(store, RID, topic="graph subshifts")
    # 用户声明（`search.register` 的准入闸是 fail-closed：没点名一份都不收）。
    # 这一格的判据不是声明闸，所以把它按合法形态铺好，而不是绕过它。
    (store.root / "RELIABLE-REFERENCES.json").write_text(
        json.dumps({"paths": ["downloads/"], "verbatim": "用户点名 downloads/ 这一批"},
                   ensure_ascii=False), encoding="utf-8")
    seed = store.root / "downloads" / "outside.pdf"
    seed.parent.mkdir(parents=True, exist_ok=True)
    seed.write_bytes(b"%PDF-1.4 from outside\n")

    got = reg.call("search.register", title="Outside bytes paper", type_code="J",
                   summary="题录：库外字节", path="downloads/outside.pdf",
                   doi="10.9999/outside", year=2021)
    assert got.ok, got.error
    data = got.unwrap()
    lit_id = str(data["lit_id"])
    assert str(data["path"]) == f"{lit_id}/outside.pdf", data
    assert data.get("relocation") == {}, data.get("relocation")
    assert (store.library / lit_id / "outside.pdf").is_file()
    assert not (store.library / "downloads").exists()
    assert not [e for e in _relocation_events(store)
                if e.get("status") == LL.RELOCATE_MOVED], _relocation_events(store)


# --------------------------------------------------------------------------- h 历史盘


def _data_rows(disk: Path, table: str) -> list[dict]:
    path = disk / "data" / f"{table}.json"
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    rows = payload.get("rows") if isinstance(payload, dict) else payload
    return [r for r in rows or [] if isinstance(r, dict)]


def _disk_readout(disk: Path) -> dict:
    """一块历史盘的只读读数（绝不改盘：只 `read_text` + `iterdir`）。"""
    lit = _data_rows(disk, "literature")
    cand = _data_rows(disk, "lit_candidates")
    ids = {str(r.get("lit_id") or "") for r in lit} - {""}
    slots = {str(r.get("slot") or "") for r in cand} - {""}
    bad, slot_head = [], []
    for r in lit:
        lid = str(r.get("lit_id") or "")
        head = _head(str(r.get("path") or ""))
        if head and head != lid:
            bad.append(lid)
            if head in slots:
                slot_head.append(lid)
    lib = disk / "library"
    dirs = sorted(p.name for p in lib.iterdir() if p.is_dir()) if lib.is_dir() else []
    return {"rows": len(lit), "bad": bad, "slot_head": slot_head,
            "dirs_not_lit_id": [d for d in dirs if d not in ids]}


@pytest.mark.parametrize("rel", [
    "demo/lp-ball-22",
    "projects/sunflower-digest-1",
    "projects/sunflower-digest-2",
    "projects/sunflower-digest-3",
])
def test_h_historical_disks_read_only_replay(rel):
    """h. 历史盘只读回放：量"path 首段 ≠ lit_id"有几条、几张盘会因此被判红。

    读数（2026-11-26 实测，见 `temp/msreloc/REPORT.md`）：

    | 盘 | literature 行 | path 首段≠lit_id | 其中首段是候选槽位 | library/ 里不是号的目录 |
    |---|---|---|---|---|
    | `demo/lp-ball-22` | 25 | 0 | 0 | — |
    | `projects/sunflower-digest-1` | 1 | 0 | 0 | — |
    | `projects/sunflower-digest-2` | 5 | 0 | 0 | — |
    | `projects/sunflower-digest-3` | 4 | 4（全部） | 4（全部） | `000006/000008/000011/000015` |

    ⇒ 只有 `sunflower-digest-3` 这一张盘会被本路的判据判红；`lp-ball-22` 的
    `<6位号>/` 目录与 `path` 首段是同号的（历史形态本来就对），`digest-1/2` 两盘也干净。
    为什么这条要在测试里跑：它把"这一改会不会把历史盘判成坏的"这件事量出来，
    而不是靠一句"应该没事"。盘不在时跳过而不是真空通过（skipped 是读数，不是绿）。
    """
    disk = REPO / rel
    if not disk.is_dir():
        pytest.skip(f"这块历史盘不在这台机器上：{rel}（缺读数，不是通过）")
    got = _disk_readout(disk)
    if rel == "projects/sunflower-digest-3":
        # 这一张就是事故盘：四行四条，且四条的首段都是候选槽位号。
        assert got["rows"] == 4, got
        assert sorted(got["bad"]) == ["000000", "000001", "000002", "000003"], got
        assert sorted(got["slot_head"]) == sorted(got["bad"]), got
        assert got["dirs_not_lit_id"] == ["000006", "000008", "000011", "000015"], got
    else:
        # 其余三张：一行都不该被判红（这一改不许把历史盘判成坏的）。
        assert got["bad"] == [], got
        assert got["dirs_not_lit_id"] == [], got
    if rel == "demo/lp-ball-22":
        assert got["rows"] == 25, got
