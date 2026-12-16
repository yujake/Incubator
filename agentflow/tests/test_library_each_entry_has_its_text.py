# -*- coding: utf-8 -*-
"""LIBRARY-SHAPE（2026-11-25）：`library/<6位号>/<名>`，抽读件同目录同 stem。

## 规范（推翻 B2a 的扁平落点，见 `temp/libshape/REPORT.md` 的「B2a 推翻记录」）

* 原件：`library/<文献号>/<清洗过的原名>`；`literature.path` = `<文献号>/<文件名>`
  （恰好一段斜杠，首段 2–6 位数字；新写一律 6 位）。
* 抽读件：与原件同目录、同 stem 的 `.txt`（`litread.text_rel`）。
* 三态：`<6位号>/<名>` = ok；`<4位号>/<名>` = legacy；扁平一段 = legacy；
  其余 = 判不了/受控拒。legacy 不翻三态（旧盘要读得通），但新写绝不产出。

## 判据（每条都带反真空）

| # | 钉什么 | 反真空 |
|---|---|---|
| a | 新收编 ⇒ `<6位号>/<清洗名>`，`path` 同形，号是六位 | 打桩回扁平名 ⇒ 形状断言红 |
| b | 同一份字节收两次 ⇒ 同一号、同一目录、只有一份文件 | 打桩让第二次换名 ⇒ 红 |
| c | 抽读件与原件同目录同 stem；`fs.read` 读原件时路由到它 | 删掉 `.txt` ⇒ 不再路由（拒二进制） |
| d | 三态：规范 ok / 4 位 legacy / 扁平 legacy；legacy 不翻 malformed | 把 `LEGACY_SEVERITY` 改成 `error` ⇒ malformed |
| e | 写侧只有一处落点：三个写者都跟同一个 `library_landing_name` 桩 | 任一写者自己拼名字 ⇒ 它不跟桩变 |
| f | `demo/my-research-6`：`literature` 全 ok、每条有原件 + 同 stem `.txt` | 删一份 `.txt` ⇒ 读数点名它 |
"""

from __future__ import annotations

import json
import pathlib
import shutil
from types import SimpleNamespace

import pytest

from agentflow import litread as LR
from agentflow import locallib as LL
from agentflow.agent_a import AgentA
from agentflow.store import Store
from agentflow.tools import build_registry
from agentflow.wellformed import layout as _LAYOUT
from agentflow.wellformed.driver import check_kind

#: 一份最小但合法的 PDF（`fs.read` 只看扩展名/二进制判据；真抽取用 demo 的 PDF）。
PDF_BYTES = b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n1 0 obj\n<< /Type /Catalog >>\n%%EOF\n\x00\x00"
PDF_TEXT = "===== page 1 =====\n探针：这一份是抽出来的正文。\n"

#: 真机 demo（重打包后的读数要能当场复核）。2026-12-16：demo 换成本次真机
#: my-research-6（f18ddcbc 删了 lp-ball-22 与 sylow-4）⇒ 这一条跟着换到新 demo。
DEMO = pathlib.Path(__file__).resolve().parents[2] / "demo" / "my-research-6"


def _demo_pdf() -> pathlib.Path:
    """demo 里最小的一份 PDF（收编/抽取探针）；重打包前后都能找到。"""
    hits = sorted(DEMO.glob("library/**/*.pdf"), key=lambda p: (p.stat().st_size, str(p)))
    assert hits, f"demo 里找不到 PDF：{DEMO}"
    return hits[0]

ENTRY_RE = r"^\d{6}/[^/]+$"


def _store(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


def _row(st: Store, lit_id: str, path: str, *, fulltext: str = "ok") -> None:
    with st.tx("literature", actor="test") as tx:
        tx.upsert("literature", {
            "lit_id": lit_id, "title": "p", "summary": "s", "year": 2022,
            "doi": "", "type": "J", "path": path, "processed": False,
            "source_request_ids": [],
            "dedup_key": f"title:p|2022-{lit_id}", "_keys": [f"title:p|2022-{lit_id}"],
            "download": {"status": "ok", "http_status": 200, "bytes": 1,
                         "sha256": "0" * 64, "error": None, "fulltext": fulltext},
        })


def _write(st: Store, rel: str, body: str) -> pathlib.Path:
    p = st.library / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(body, encoding="utf-8", newline="\n")
    return p


# --------------------------------------------------------------------- a 落点


def test_a_a_new_ingest_lands_in_its_six_digit_id_directory(tmp_path: pathlib.Path) -> None:
    """a：新收编一份 ⇒ `<6位号>/<清洗名>`，`path` 同形，号是六位。"""
    st = _store(tmp_path)
    books = tmp_path / "books"
    books.mkdir()
    body = "群是带一个二元运算的集合，且这个运算满足结合律、有单位元、每个元素有逆元。\n"
    (books / "A Book.txt").write_text(body, encoding="utf-8", newline="\n")

    report = LL.ingest_directory(st, books, pattern="*.txt")
    assert report.counts()["ingested"] == 1, report.counts()
    plan = report.books[0]
    assert plan.library_name == f"{plan.lit_id}/A_Book.txt", plan.library_name
    assert len(plan.lit_id) == 6 and plan.lit_id.isdigit(), plan.lit_id
    assert (st.library / plan.library_name).is_file()
    row = next(r for r in st.rows("literature") if r.get("lit_id") == plan.lit_id)
    assert row["path"] == plan.library_name, row["path"]


# ---------------------------------------------------------------- b 同字节幂等


def test_b_the_same_bytes_twice_keep_one_id_and_one_directory(tmp_path: pathlib.Path) -> None:
    """b：同一份字节收两次 ⇒ 同一个号、同一个目录，库里不多第二份。"""
    st = _store(tmp_path)
    books = tmp_path / "books"
    books.mkdir()
    (books / "same.txt").write_text("同一份字节，收两次不该出现第二条记录。\n",
                                    encoding="utf-8", newline="\n")

    first = LL.ingest_directory(st, books, pattern="*.txt")
    second = LL.ingest_directory(st, books, pattern="*.txt")
    assert first.counts()["ingested"] == 1, first.counts()
    assert second.counts()["already_present"] == 1, second.counts()
    one, two = first.books[0], second.books[0]
    assert (one.lit_id, one.library_name) == (two.lit_id, two.library_name)
    assert len(st.rows("literature")) == 1
    files = sorted(p.relative_to(st.library).as_posix()
                   for p in st.library.rglob("*") if p.is_file())
    assert files == [one.library_name], files


# ------------------------------------------------------- c 抽读件与读侧优先


def test_c_extracting_a_binary_puts_its_text_beside_it(tmp_path: pathlib.Path) -> None:
    """c：`text.extract` 落 `<号>/<stem>.txt`；`fs.read` 读原件时路由到它。"""
    st = _store(tmp_path)
    src = _demo_pdf()
    assert src.is_file(), src
    rel = "000003/cube-slicing.pdf"
    (st.library / "000003").mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, st.library / rel)
    _row(st, "000003", rel)

    reg = build_registry(store=st, workspace_root=st.root).registry
    got = reg.call("text.extract", role="A", lit_id="000003")
    assert got.ok is True, got.error
    assert dict(got.data or {}).get("path") == "library/000003/cube-slicing.txt", got.data
    text = st.library / "000003" / "cube-slicing.txt"
    assert text.is_file()
    assert text.read_text(encoding="utf-8").startswith(LR.PAGE_MARKER.format(n=1))
    # 原件仍在（provenance 不丢），且与抽读件同目录。
    assert (st.library / rel).is_file() and text.parent == (st.library / rel).parent

    read = reg.call("fs.read", role="B", path=f"library/{rel}")
    assert read.ok is True, read.error
    meta = dict(getattr(read, "meta", None) or {})
    assert meta.get("path") == "library/000003/cube-slicing.txt", meta
    assert meta.get("routed_from") == f"library/{rel}", meta


def test_c_anti_vacuum_without_the_text_the_pdf_is_not_routed(tmp_path: pathlib.Path) -> None:
    """c 的反真空：抽读件不在 ⇒ 不许凭"它应该有"去路由，老实拒二进制。"""
    st = _store(tmp_path)
    rel = "000003/paper.pdf"
    (st.library / "000003").mkdir(parents=True, exist_ok=True)
    (st.library / rel).write_bytes(PDF_BYTES)
    _row(st, "000003", rel)
    reg = build_registry(store=st, workspace_root=st.root).registry
    got = reg.call("fs.read", role="B", path=f"library/{rel}")
    assert got.ok is False, got.data
    assert (getattr(got, "meta", None) or {}).get("kind") == "binary", got.meta
    _write(st, "000003/paper.txt", PDF_TEXT)
    again = reg.call("fs.read", role="B", path=f"library/{rel}")
    assert again.ok is True and dict(again.meta or {}).get("path") == "library/000003/paper.txt"


# ------------------------------------------------------- d 三态 layout


def test_d_layout_is_three_state_and_legacy_does_not_flip_malformed(
        tmp_path: pathlib.Path) -> None:
    """d：规范 ok / 4 位 legacy / 扁平 legacy；legacy 逐条报、但不翻 malformed。"""
    st = _store(tmp_path)
    for lit_id, rel in (("000003", "000003/paper.txt"),
                        ("0003", "0003/legacy.txt"),
                        ("000004", "flat-name.txt")):
        _write(st, rel, "正文\n")
        _row(st, lit_id, rel)
    got = check_kind("literature", st.root)
    assert got.state == "ok", got.as_dict()
    legacy = [f for f in got.findings if f.code == "literature_layout_legacy"]
    assert len(legacy) == 2, got.findings
    assert all(f.severity == _LAYOUT.LEGACY_SEVERITY for f in legacy), legacy
    assert not any("000003/paper.txt" in f.detail for f in legacy), legacy


def test_d_anti_vacuum_raising_legacy_to_error_turns_it_malformed(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """d 的反真空：把 legacy 那一格改成 `error` ⇒ 同一份读数变 malformed。"""
    st = _store(tmp_path)
    _write(st, "0003/legacy.txt", "正文\n")
    _row(st, "0003", "0003/legacy.txt")
    monkeypatch.setattr(_LAYOUT, "LEGACY_SEVERITY", "error")
    got = check_kind("literature", st.root)
    assert got.state == "malformed", got.as_dict()


# ------------------------------------------------------- e 写侧只有一个落点


def test_e_every_writer_follows_the_one_landing_function(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """e：三个写者（登记收编 / 本地批量 / 下载落盘）都跟同一个落点函数。

    打桩 `library_landing_name` 成 `<号>/sentinel-<名>`：三个写者产出的相对名都必须
    带这个哨兵。任何一个写者自己拼名字 ⇒ 它不跟桩变 ⇒ 这里当场红。
    """
    real = LL.library_landing_name

    def sentinel(source, lit_id, **kw):
        # 2026-11-26 LANDINGIDENT ①：`library_landing_name` 多了两个可选关键字
        # （`library` / `sha256_hex`，内容 sha 优先那一档）。桩必须转发它们，否则
        # `library_landing` 传进来就 TypeError —— 那是桩与产品签名脱节，不是产品错。
        return f"{lit_id}/sentinel-{real(source, lit_id, **kw).split('/', 1)[-1]}"

    monkeypatch.setattr(LL, "library_landing_name", sentinel)

    # ① 登记收编（`search.register` 与候选链共用的 `_adopt_file`）
    from agentflow.tools import search_tools as ST

    st = _store(tmp_path / "one")
    src = tmp_path / "one" / "source" / "paper.txt"
    src.parent.mkdir(parents=True)
    src.write_text("登记收编的正文\n", encoding="utf-8", newline="\n")
    ctx = SimpleNamespace(store=st, workspace=st.root)
    warnings: list[str] = []
    rel, _size, _sha = ST._adopt_file(ctx, str(src), warnings, lit_id="000003")
    assert rel == "000003/sentinel-paper.txt", (rel, warnings)

    # ② 本地书架批量（`ingest_directory`）
    st2 = _store(tmp_path / "two")
    books = tmp_path / "two" / "books"
    books.mkdir()
    (books / "shelf.txt").write_text("本地批量收编的正文\n", encoding="utf-8", newline="\n")
    report = LL.ingest_directory(st2, books, pattern="*.txt")
    assert report.books[0].library_name.startswith(report.books[0].lit_id + "/sentinel-"), \
        report.books[0].library_name

    # ③ 下载落盘（`agent_a.core._attach_staged`）
    st3 = _store(tmp_path / "three")
    staged = st3.library / "agentflow-stage-fixture"
    staged.mkdir(parents=True)
    payload = staged / "downloaded.pdf"
    payload.write_bytes(PDF_BYTES)
    agent = AgentA(st3, providers=[])
    landed, _dl = agent._attach_staged({"status": "ok", "_staged_path": str(payload)}, "000005")
    assert landed == "000005/sentinel-downloaded.pdf", landed


# ------------------------------------------------- f demo 的整库读数


def _missing_texts(root: pathlib.Path) -> list[str]:
    """有二进制原件、却缺同 stem `.txt` 的那几个 `lit_id`。"""
    library = root / "library"
    out: list[str] = []
    rows = json.loads((root / "data" / "literature.json").read_text(encoding="utf-8"))["rows"]
    for row in rows:
        rel = str(row.get("path") or "")
        if not rel:
            continue
        p = library / rel
        if not p.is_file() or p.suffix.casefold() not in (".pdf", ".html", ".htm"):
            continue
        if not (library / LR.text_rel(rel)).is_file():
            out.append(str(row.get("lit_id") or ""))
    return out


def test_f_the_demo_library_pairs_every_entry_with_its_text() -> None:
    """f：`demo/my-research-6` 的 `literature` 全 `ok`，每条有原件 + 同 stem `.txt`。"""
    assert DEMO.is_dir(), DEMO
    assert _missing_texts(DEMO) == [], _missing_texts(DEMO)
    got = check_kind("literature", DEMO)
    assert got.state == "ok", got.as_dict()
    assert not [f for f in got.findings if f.code == "literature_layout_legacy"], got.findings


def test_f_anti_vacuum_a_missing_text_is_named(tmp_path: pathlib.Path) -> None:
    """f 的反真空：规范目录里少一份抽读件 ⇒ 清单点名它，且 `literature` 不再是 ok。"""
    st = _store(tmp_path)
    rel = "000003/paper.pdf"
    (st.library / "000003").mkdir(parents=True, exist_ok=True)
    (st.library / rel).write_bytes(PDF_BYTES)
    _row(st, "000003", rel)
    assert _missing_texts(st.root) == ["000003"]
    got = check_kind("literature", st.root)
    assert got.state == "malformed", got.as_dict()
    assert "literature_fulltext_missing" in {f.code for f in got.findings}, got.findings
