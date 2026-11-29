# -*- coding: utf-8 -*-
"""判据（BOOKPORT，2026-11-21）：DGWIDE 报告点名"仍敞着"的最后两条写口。

## 前置（DGWIDE 报告 §"还剩的写口"，逐字）

```
① `conductor.ensure_project(books_dir=…)`（tools/conductor_tools.py:814，M 可达）与 CLI
   `projects.run_project(books_dir=…)`（projects.py:855）直接调 `ingest_directory`，不经声明闸
   ⇒ 这是唯一还敞着的模型可达造行入口
② `table.update(literature)` 不能造行，但能改既有行的 title/doi/path
```

业主裁定（DGWIDE 报告首页逐字）：「若用户没有说一个文献是可靠参考文献，只可当做研究
参考不可入库」⇒ 入库的判据是用户点名。

## 这一条判据钉的两件事

| # | 写口 | 改前 | 改后 |
|---|---|---|---|
| ① | `conductor.ensure_project(books_dir=…)` / `projects.run_project(books_dir=…)` | 直接 `locallib.ingest_directory` 造 `literature` 行，一份声明都不核 | 与 `search.register` / `ingest_local` 同一道判据（`projects.books_declaration_refusal` → `locallib.undeclared_workspace_books` → `declaration_verdict`）⇒ 未声明整批拒、零行零字节 |
| ② | `table.update(table="literature")` 的身份格 | 能把一行既有文献改写成另一篇（`title`/`doi`/`year`/…），而 `dedup_key`/`_keys` 不重算 | 身份格受控拒（`identity_cell_refused`）；`path` 走同一道声明闸（指针不许指向未声明的文件）；状态格照旧 |

两条都有：a（拒 / 受控理由码 / 零写入）、正控（声明点名 ⇒ 通过）、unchecked（声明
读不了 ⇒ 不是"你没声明"）、反真空（把接线打桩掉 ⇒ a 必红）。

## 为什么是这两条、以及②的判定依据

真机读数（本路只读复算，脚本与输出在 `temp/bookport/`）：

* `entries.txt`：`conductor.ensure_project` 在 39 个会话里被调用 0 次（唯一一条
  `agent_step` 的入参是 `{"start": "auto"}`，没有 `books_dir`）；CLI 那一入口用过
  —— `project.json` 的 `runs[*]` 里有 15 趟非空 `books_dir`，其中 6 趟 `ingested>0`，
  合计 30 行 `literature` 是这条路造的（`project1/2/3/4/5/6`，源目录全在工作区外）。
* `update-cells.txt`：26 次 `table.update(literature)` 逐格统计 —— `download` 14、
  `processed` 7、`path` 8（全是 `null` → `downloads/lit-…`）、`summary` 1、
  `pages` 1、`matched` 1、`title`+`authors` 各 1（同一笔）、`doi` 一次都没有。
  真实用法里没有一笔是"换一篇文献"。
* `dedup-cells.txt`：`literature` 的两个去重格由 `sysresidue.literature_dedup_cells`
  从 `title` + `year` + `doi` 算，而 `table.update` 走 `_fill_derived` 时只补
  `relations` ⇒ 身份格一改，`dedup_key`/`_keys` 仍是旧题名的键（② 的反真空判据把
  这条写成断言）。

## 断言怎么读

"零写入"逐条从盘上读（`literature` 行数、`library/` 目录、被拒时项目目录有没有被
建出来），不读工具自己的返回值；反真空把接线打桩成放行，证明 a 的红是那道闸给的。
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from agentflow import locallib as LL
from agentflow import projects as P
from agentflow import schema as S
from agentflow import sysresidue as SR
from agentflow.conductor import Conductor
from agentflow.store import Store
from agentflow.tools import build_for_role, build_registry
from agentflow.tools import search_tools as ST
from agentflow.tools import table_tools as TT

#: 投放处那一份（工作区相对）。声明/ensure_project/CLI 都按这个坐标系看它。
_NAMED = "source/probe-book.pdf"
#: 文献行上的 `path`（library 相对）。2026-11-25 裁定：`<6位号>/<名>`，
#: 与投放处的路径是两个坐标系，不能共用一个常量。
_ROW = "000000/probe-book.pdf"


def _write_named(st, data: bytes) -> None:
    """把那份 PDF 写进投放处 `source/`（父目录不存在就建）。"""
    dest = st.root / _NAMED
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)



# --------------------------------------------------------------------------- 夹具


def _pdf_bytes(text: str = "Hyperplane sections of convex bodies: a probe page.") -> bytes:
    """造一份带文本层的最小 PDF（纯标准库，不依赖 `fitz`/`pdfminer`）。

    为什么不用 `pytest.importorskip("fitz")`：这一条判据量的就是"声明点名之后这批书
    真的进了库"，没有 PDF 就量不到 —— 拿一个 skip 顶替等于这一格没验。
    手写这份 PDF 在 `extract.extract_text` 下能读出正文（页数 1、`has_text_layer=True`），
    于是 `literature` 行会真的落下来。
    """
    stream = ("BT /F1 24 Tf 72 700 Td (" + text.replace("(", "").replace(")", "") + ") Tj ET")
    objs = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        "/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = "%PDF-1.4\n"
    offsets: list[int] = []
    for i, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{body}\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n"
    for off in offsets:
        out += f"{off:010d} 00000 n \n"
    out += (f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref}\n%%EOF\n")
    return out.encode("latin-1")


def _ws(tmp_path: Path) -> Store:
    """调用方工作区（M 跑在这里，用户声明也记在这里）。"""
    st = Store(tmp_path / "ws")
    st.init()
    (st.root / "source").mkdir(parents=True, exist_ok=True)
    return st


def _declare(st: Store, paths: list[str], verbatim: str = "用户点名了这些") -> None:
    (st.root / LL.DECLARATION_NAME).write_text(
        json.dumps({"paths": paths, "verbatim": verbatim}, ensure_ascii=False),
        encoding="utf-8")


def _m_registry(st: Store):
    reg = build_registry(store=st, conductor=Conductor(st, registry={})).registry
    return reg


def _tables(st: Store):
    reg = build_for_role("A", store=st, workspace_root=st.root).registry
    reg.bound_role = "A"
    return reg


def _books(tmp_path: Path, name: str = "books", *, file_name: str = "probe-book.pdf") -> Path:
    """工作区外的一架子书（在盘上，带文本层）。"""
    root = tmp_path / name
    root.mkdir(parents=True, exist_ok=True)
    (root / file_name).write_bytes(_pdf_bytes())
    return root


def _lit_rows(root: Path) -> list[dict]:
    return [dict(r) for r in Store(root).rows("literature")]


def _library_files(root: Path) -> list[str]:
    """`library/` 顶层的文件（新形态下应为空：原件都在 `<6位号>/` 目录里）。"""
    lib = root / "library"
    return sorted(p.name for p in lib.glob("*") if p.is_file()) if lib.is_dir() else []


# ============================================================ ① 工具：ensure_project


def test_one_a_ensure_project_does_not_make_rows_from_an_unnamed_directory(tmp_path):
    """① a：未声明 + `conductor.ensure_project(books_dir=…)` ⇒ 受控拒、零行、零写入。

    改前这一笔直接 `ingest_directory` ⇒ 书进库；改后它与 `search.ingest_local` 同口径。
    位置刻意在 `create_project` 之前：拒信里"本次零写入"要能从盘上读出来
    （项目目录都没被建出来）。
    """
    st = _ws(tmp_path)
    _write_named(st, _pdf_bytes())
    projects = tmp_path / "projects"
    res = _m_registry(st).call(
        "conductor.ensure_project", role="M", project_name="p1", start="cold",
        books_dir=str(st.root / "source"), projects_dir=str(projects))
    assert res.ok is False, ("未声明的工作区目录被 ensure_project 收编进库了", res.data)
    meta = dict(res.meta or {})
    assert meta.get("kind") == "not_declared_reference", meta
    assert meta.get("recorded") is False, meta
    assert meta.get("declaration_state") == "absent", meta
    assert not (projects / "p1").exists(), "拒了却把项目目录建出来了（零写入不是盘上事实）"
    assert "研究参考" in str(res.error or ""), res.error
    assert "本次零写入" in str(res.error or ""), res.error


def test_one_a2_a_directory_outside_the_workspace_is_refused_not_declared(tmp_path):
    """① a'：工作区外的 `books_dir` ⇒ 受控拒（`declaration_state=outside_workspace`）。

    声明里的 `paths` 是工作区相对路径，表达不了工作区外的文件（与 DGWIDE ④ 同口径）。
    真机那 6 趟 CLI 登记，源目录全在 `D:\\books` 一类工作区外路径上 —— 这一档就是
    改后它们会被拒的地方。
    """
    st = _ws(tmp_path)
    outside = _books(tmp_path)
    res = _m_registry(st).call(
        "conductor.ensure_project", role="M", project_name="p1", start="cold",
        books_dir=str(outside), projects_dir=str(tmp_path / "projects"))
    assert res.ok is False, res.data
    meta = dict(res.meta or {})
    assert meta.get("kind") == "not_declared_reference", meta
    assert meta.get("declaration_state") == "outside_workspace", meta
    assert meta.get("declaration_checked") is False, meta
    assert not (tmp_path / "projects" / "p1").exists(), "拒了却建了项目目录"


def test_one_b_a_declared_directory_still_lands_rows(tmp_path):
    """① 正控：声明点名了那个文件 ⇒ 照常登记（不是把这条路封死）。

    断言读的是新项目盘上的 `literature` 行数（不是工具返回值）：放行之后
    `ingest_directory` 真造了 1 行、收编了 1 份字节。

    落点名的口径（2026-11-22 B2a 命名迁移之后）：`locallib.library_landing_name`
    把它定成 `<内容 sha256 前 12 位>-<清洗名>`，扁平一个路径段。本断言改前等的是
    无前缀的 `probe-book.pdf` —— 那是命名迁移的连带，不是产品缺陷；改后不退回旧名，
    而是把命名这一格钉得比"无前缀"更强：

    * 前缀 = 源文件 sha256 的前 12 位（现场复算，不借写侧函数）⇒ 名字由内容定；
    * 后缀 = 源文件名 ⇒ 清洗没有吃掉可读的名字；
    * 一个路径段 + `library/` 顶层无目录 ⇒ 仍是扁平落点（没有退回 `<lit_id>/<名>`）；
    * 落下去的字节与源字节同一个 sha256 ⇒ "同名即同内容"能在盘上复算。
    """
    st = _ws(tmp_path)
    _write_named(st, _pdf_bytes())
    src = st.root / _NAMED
    _declare(st, ["source/"])
    projects = tmp_path / "projects"
    res = _m_registry(st).call(
        "conductor.ensure_project", role="M", project_name="p1", start="cold",
        books_dir=str(st.root / "source"), projects_dir=str(projects))
    assert res.ok, (res.error, dict(res.meta))
    assert res.data["created"] is True, res.data
    assert res.data["ingested"]["counts"]["ingested"] == 1, res.data["ingested"]
    proj = projects / "p1"
    rows = _lit_rows(proj)
    assert len(rows) == 1, rows
    lit_id = str(rows[0].get("lit_id") or "")
    adopted = sorted(p.relative_to(proj / "library").as_posix()
                     for p in (proj / "library").rglob("*.pdf"))
    sha = hashlib.sha256(src.read_bytes()).hexdigest()
    expected = f"{lit_id}/{src.name}"
    assert adopted == [expected], adopted
    assert hashlib.sha256((proj / "library" / adopted[0]).read_bytes()).hexdigest() == sha, (
        "落进 library 的字节与源文件不是同一份（落点名/内容对不上）")
    assert adopted[0].count("/") == 1, (
        f"落点不是「<文献号>/<名>」两段式：{adopted[0]!r}")
    assert [p.name for p in (proj / "library").iterdir() if p.is_dir()] == [lit_id], (
        f"library/ 顶层应只有这一条的号目录：{[p.name for p in (proj / 'library').iterdir() if p.is_dir()]}")


def test_one_c_an_unreadable_declaration_is_unchecked_not_undeclared(tmp_path):
    """① unchecked：声明在盘上但读不出来 ⇒ `declaration_unreadable`，不折成"你没声明"。"""
    st = _ws(tmp_path)
    _write_named(st, _pdf_bytes())
    (st.root / LL.DECLARATION_NAME).write_text("{not json", encoding="utf-8")
    res = _m_registry(st).call(
        "conductor.ensure_project", role="M", project_name="p1", start="cold",
        books_dir=str(st.root / "source"), projects_dir=str(tmp_path / "projects"))
    assert res.ok is False, res.data
    meta = dict(res.meta or {})
    assert meta.get("kind") == "declaration_unreadable", meta
    assert meta.get("declaration_checked") is False, meta
    assert meta.get("kind") != "not_declared_reference", meta
    assert not (tmp_path / "projects" / "p1").exists(), "声明读不出来时也拒了，但项目目录被建了"


def test_one_d_stubbing_the_gate_lets_the_rows_land(tmp_path, monkeypatch):
    """① 反真空：把 `projects.books_declaration_refusal` 打桩成放行 ⇒ 同一笔照旧造行。

    没有这一格，a 的红可能来自别处（例如目录不存在、或 `create_project` 的门）；
    打桩之后行真的落下来，才证明 a 咬的是这道闸。
    """
    st = _ws(tmp_path)
    _write_named(st, _pdf_bytes())
    projects = tmp_path / "projects"
    monkeypatch.setattr(P, "books_declaration_refusal", lambda *a, **k: None)
    res = _m_registry(st).call(
        "conductor.ensure_project", role="M", project_name="p1", start="cold",
        books_dir=str(st.root / "source"), projects_dir=str(projects))
    assert res.ok is True, ("打桩之后仍然拒 —— a 不是这道闸给的", res.error)
    assert len(_lit_rows(projects / "p1")) == 1, "打桩之后应当真的造出行（否则反真空打不中）"


# ============================================================ ① CLI：run_project


def test_one_e_the_cli_entry_refuses_an_unnamed_directory_too(tmp_path):
    """① a（CLI 同一条入口）：未声明 ⇒ 这一批整批不登记、零行；这一趟照常记。

    与工具那一格的差别写在 `run_project` 的 docstring 里：工具是一整笔受控拒
    （零写入），CLI 的 `--books-dir` 只是一趟运行的附属登记 ⇒ 登记被拒、这一趟照跑，
    拒因落在 `books_declaration` 与 `run.notes` 上（CLI 会把 notes 逐条打出来）。
    """
    root = tmp_path / "projects"
    outside = _books(tmp_path)
    res = P.run_project(root, name="p1", start="cold", topic="",
                        books_dir=str(outside),
                        run_topic_fn=lambda store, **kw: {})
    reading = res.get("books_declaration") or {}
    assert reading.get("kind") == "not_declared_reference", reading
    assert reading.get("declaration_state") == "outside_workspace", reading
    assert reading.get("recorded") is False, reading
    assert _lit_rows(root / "p1") == [], "拒了却写了 literature 行"
    assert _library_files(root / "p1") == [], "拒了却在 library/ 下收编了文件"
    assert (outside / "probe-book.pdf").is_file(), "拒了却把外部文件搬走了"
    notes = " ".join(res["run"]["notes"])
    assert "本地书架没有被登记" in notes, notes
    assert res["run"]["ingest"] == {}, res["run"]["ingest"]


def test_one_f_the_cli_entry_still_lands_rows_when_the_batch_is_declared(tmp_path):
    """① 正控（CLI）：工作区内的目录 + 声明点名 ⇒ 照常登记、真的落行。

    写法刻意选"先建工作区、把书放进它、声明它、再热启动"—— 这是改后唯一能表达的
    合法顺序（冷启动那一刻新工作区里不可能有声明文件）。
    """
    root = tmp_path / "projects"
    P.run_project(root, name="p1", start="cold", topic="",
                  run_topic_fn=lambda store, **kw: {})
    proj = root / "p1"
    (proj / "source").mkdir()
    (proj / "source" / "probe-book.pdf").write_bytes(_pdf_bytes())
    (proj / LL.DECLARATION_NAME).write_text(
        json.dumps({"paths": ["source/"], "verbatim": "用户点名了 source/"},
                   ensure_ascii=False), encoding="utf-8")
    res = P.run_project(root, name="p1", start="warm", topic="",
                        books_dir=str(proj / "source"),
                        run_topic_fn=lambda store, **kw: {})
    assert res.get("books_declaration") in ({}, None), res.get("books_declaration")
    assert res["run"]["ingest"]["counts"]["ingested"] == 1, res["run"]["ingest"]
    assert len(_lit_rows(proj)) == 1, _lit_rows(proj)


def test_one_g_stubbing_the_gate_lets_the_cli_batch_land(tmp_path, monkeypatch):
    """① 反真空（CLI）：打桩同一个判据 ⇒ 同一批书照旧进库（e 必红）。"""
    root = tmp_path / "projects"
    outside = _books(tmp_path)
    monkeypatch.setattr(P, "books_declaration_refusal", lambda *a, **k: None)
    res = P.run_project(root, name="p1", start="cold", topic="",
                        books_dir=str(outside),
                        run_topic_fn=lambda store, **kw: {})
    assert not (res.get("books_declaration") or {}), res.get("books_declaration")
    assert len(_lit_rows(root / "p1")) == 1, "打桩之后应当真的进库（否则反真空打不中）"


def test_one_h_the_seed_literature_drop_is_not_a_row_and_is_not_refused(tmp_path):
    """① 边界：`--seed-literature` 投的是文件，不写台账 ⇒ 不该被这道闸拒。

    冷启动 + 种子、一份声明都没有：`seed` 读数说投成了，`data/literature.json` 仍是
    0 行。这条钉的是任务里那句"投放不造行 ⇒ 不该被拒"。
    """
    root = tmp_path / "projects"
    res = P.run_project(root, name="p1", start="cold", topic="",
                        seed_literature=True,
                        run_topic_fn=lambda store, **kw: {})
    assert res.get("books_declaration") in ({}, None), res.get("books_declaration")
    assert res["seed"].get("landed") is True, res["seed"]
    assert res["seed"].get("count", 0) >= 1, res["seed"]
    assert _lit_rows(root / "p1") == [], "种子投放居然写了 literature 行"


# ============================================================ ② table.update 身份格


def _make_a_named_row(st: Store, *, named: str = _NAMED) -> str:
    """铺一份被点名的文件 + 一行由 `table.create` 造出来的文献行，返回 lit_id。

    声明刻意点名这一份文件（不是整个 `source/` 目录）：`path` 那一格的正控要能
    区分"这份被点名"与"同一目录里另一份没被点名"，否则目录写法会把负控也覆盖掉。
    """
    (st.root / _NAMED).parent.mkdir(parents=True, exist_ok=True)
    (st.root / _NAMED).write_bytes(_pdf_bytes())
    _declare(st, [named, _ROW])
    made = _tables(st).call("table.create", table="literature",
                            row={"title": "被点名的一篇", "type": "J",
                                 "summary": "题录：用户点名过", "path": _ROW})
    assert made.ok, made.error
    return str(made.data)


def test_two_a_identity_cells_cannot_be_rewritten_by_the_generic_port(tmp_path):
    """② a：`title`/`doi`/`year`/`authors`/`venue`/`type`/`language` 与两个派生去重格
    一律受控拒（`dedup_key` / `_keys` 是身份格的函数，单独写等于从旁边绕过来）。

    逐一试每一格（同一行、同一个 id），每一次都要：`identity_cell_refused`、
    `recorded=False`、盘上那一行一个字节没变。
    """
    st = _ws(tmp_path)
    lit_id = _make_a_named_row(st)
    before = _lit_rows(st.root)[0]
    patches = {
        "title": "另一篇文献的题名",
        "doi": "10.1000/bookport.other",
        "year": 1999,
        "authors": ["别人"],
        "venue": "别的期刊",
        "type": "M",
        "language": "fr",
        "dedup_key": "title:another paper|*",
        "_keys": ["title:another paper|*"],
    }
    reg = _tables(st)
    for cell, value in patches.items():
        res = reg.call("table.update", table="literature", id=lit_id,
                       patch={cell: value})
        assert res.ok is False, (cell, "通用写口改掉了身份格", res.data)
        meta = dict(res.meta or {})
        assert meta.get("kind") == "identity_cell_refused", (cell, meta)
        assert meta.get("recorded") is False, (cell, meta)
        assert cell in (meta.get("fields") or []), (cell, meta)
        assert "how_to_fix" in meta, (cell, meta)
        assert _lit_rows(st.root)[0] == before, (cell, "被拒了，盘上那一行却变了")


def test_two_b_state_cells_are_still_writable(tmp_path):
    """② 正控：状态格照旧可写（真机 26 次里 24 次是它们，不许一刀切封死）。"""
    st = _ws(tmp_path)
    lit_id = _make_a_named_row(st)
    reg = _tables(st)
    for patch in ({"processed": True},
                  {"download": {"status": "failed", "error": "probe"}},
                  {"matched": "exact"},
                  {"pages": "1-2"},
                  {"summary": "题录：SPAS 系列 2017 教材（题名/出版社/年份）"}):
        res = reg.call("table.update", table="literature", id=lit_id, patch=patch)
        assert res.ok, (patch, res.error, dict(res.meta))
    disk = _lit_rows(st.root)[0]
    assert disk["processed"] is True and disk["matched"] == "exact", disk
    assert disk["download"]["status"] == "failed", disk


def test_two_c_a_path_can_only_point_at_a_named_file(tmp_path):
    """② 边界（path 走声明闸）：未声明的指针 ⇒ 拒；声明过的 ⇒ 放行。

    `path` 是"全文在哪"的指针，不是书目身份（`verify` 自己也让用
    `table.update(patch={'path': …})` 修 `library/` 前缀的存量写法）。所以它不封死，
    但要与 `table.create` 同一道声明闸：指针只能指向用户点名的文件。
    """
    st = _ws(tmp_path)
    lit_id = _make_a_named_row(st)
    other = "000000/another-book.pdf"
    _declare(st, [_NAMED, _ROW, other])
    reg = _tables(st)
    refused = reg.call("table.update", table="literature", id=lit_id,
                       patch={"path": "000000/unnamed.pdf"})
    assert refused.ok is False, refused.data
    assert (refused.meta or {}).get("kind") == "not_declared_reference", refused.meta
    assert _lit_rows(st.root)[0]["path"] == _ROW, "被拒了，指针却改掉了"
    allowed = reg.call("table.update", table="literature", id=lit_id,
                       patch={"path": other})
    assert allowed.ok, (allowed.error, dict(allowed.meta))
    assert _lit_rows(st.root)[0]["path"] == other, _lit_rows(st.root)[0]


def test_two_d_stubbing_the_identity_gate_shows_what_it_prevents(tmp_path, monkeypatch):
    """② 反真空：打桩掉身份闸 ⇒ 题名改得掉，而两个去重格仍是旧题名的键。

    这条同时是②的判定依据：`literature` 的 `dedup_key`/`_keys` 由
    `sysresidue.literature_dedup_cells(title, year, doi)` 算，`table.update` 不重算
    （`_fill_derived` 只补 `relations`）⇒ 身份格一改，"同一篇文献只有一个主键"
    静默失效。判据用生产函数现算，不另写一份。
    """
    st = _ws(tmp_path)
    old_title = "On maximal hyperplane sections of the unit ball"
    _write_named(st, _pdf_bytes())
    _declare(st, ["source/"])
    keys, dedup_key = SR.literature_dedup_cells(old_title, 2024, None)
    row = {"lit_id": "000000", "title": old_title, "type": "J", "summary": "题录",
           "path": _ROW, "year": 2024, "dedup_key": dedup_key, "_keys": keys}
    with st.tx("literature", actor="test", note="bookport 夹具") as tx:
        tx.upsert("literature", row)
    assert SR.dedup_cells_problems(_lit_rows(st.root)[0]) == [], "夹具本身没有一致的去重格"
    monkeypatch.setattr(TT, "_literature_identity_refusal", lambda **k: None)
    res = _tables(st).call("table.update", table="literature", id="000000",
                           patch={"title": "换一个题名"})
    assert res.ok is True, ("打桩之后仍然拒 —— a 不是这道闸给的", res.error)
    changed = _lit_rows(st.root)[0]
    assert changed["title"] == "换一个题名", changed
    assert changed["dedup_key"] == dedup_key, changed
    assert SR.dedup_cells_problems(changed) != [], "身份格改了而两个去重格居然还一致"


def test_two_e_stubbing_the_path_gate_lets_an_unnamed_pointer_in(tmp_path, monkeypatch):
    """② 反真空（path 那一半）：打桩 `search_tools._declaration_refusal` ⇒ 未声明的
    指针也写得进去（c 必红）。"""
    st = _ws(tmp_path)
    lit_id = _make_a_named_row(st)
    monkeypatch.setattr(ST, "_declaration_refusal", lambda *a, **k: None)
    res = _tables(st).call("table.update", table="literature", id=lit_id,
                           patch={"path": "000000/unnamed.pdf"})
    assert res.ok is True, ("打桩之后仍然拒 —— c 不是这道闸给的", res.error)
    assert _lit_rows(st.root)[0]["path"] == "000000/unnamed.pdf"


def test_two_f_the_identity_gate_does_not_reopen_the_row_creation_hole(tmp_path):
    """② 边界：身份闸不动"update 不能造行"这条结论（未知 id 仍是 `not_found`）。

    DGWIDE ③ 的 `test_three_e_…` 把这条钉在"改主键 ⇒ `primary_key_change`"上；这一格
    补的是：带身份格的 patch 打到不存在的 id 上，读数仍是 `not_found`（身份闸在拿到
    当前行之后才判 ⇒ 不会用一个更宽的码顶替它）。
    """
    st = _ws(tmp_path)
    _make_a_named_row(st)
    res = _tables(st).call("table.update", table="literature", id="9999",
                           patch={"title": "想造一行"})
    assert res.ok is False, res.data
    assert (res.meta or {}).get("kind") == "not_found", res.meta
    assert len(_lit_rows(st.root)) == 1, "update 竟然造出了第二行"
