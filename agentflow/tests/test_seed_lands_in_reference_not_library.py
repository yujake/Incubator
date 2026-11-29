# -*- coding: utf-8 -*-
"""SEEDFIX 判据：种子投到输入区 `reference/`，`library/` 只放已登记文献。

## 为什么有这一条（2026-11-22 业主裁定，逐字）

「为什么你直接往library里塞文献？这会导致A侧维护的文献库结构异常」。

改前 `seedinject.LIB_SUBDIR = "library"`：25 份未登记的种子 PDF 直接铺在已登记书架
`library/` 的根上（`literature.path` 就指向 `library/`，`store.library_path` 把一切路径
强制解析在 `library/` 内）。改后落点是工作区根下的输入区 `reference/`，
`SEED-README.md` 也在里面；"允许入库"由用户声明 `RELIABLE-REFERENCES.json`
的 `{"paths": ["reference/"]}` 表达，判收仍归 A。

## 守什么（每条都带反真空）

| # | 判据 | 反真空 |
|---|---|---|
| a | 投放之后 `library/` 里没有任何文件；`library/` 里出现一份游离 PDF ⇒ 书架卫生判据必红 | 把落点打桩回 `library/` ⇒ b 必红 |
| b | 真种子包（25 份）投放后：`reference/` 25 份、`library/` 空、三张台账 0 行、README 在 `reference/` | 打桩回 `library/` ⇒ `reference/` 0 份、`library/` 25 份 |
| c | `SEED-README.md` 不在工作区根（根的条目要过 `_WORKSPACE_ROOT_ENTRIES`） | 打桩回 `library/` ⇒ README 跟着走 |
| d | `store._WORKSPACE_ROOT_ENTRIES` 认 `reference/`（先建 `reference/` 再 `init` 不拒） | 把白名单打桩回旧五格 ⇒ `init` 必拒 |

真种子包那一条会真的复制 17 MB（一次性），为的是"25 份"这个业主读数不是推断出来的；
其余几条用临时造的小种子包。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from agentflow import agent_prompts as AP
from agentflow import locallib as LL
from agentflow import seedinject as SI
from agentflow import store as ST
from agentflow.store import Store

import test_seed_corpus as TSC

REFERENCE = "reference"
LIBRARY = "library"

#: 投放之后必须仍是 0 行的三张台账（业主口径："台账三门 0 行"）。
ZERO_TABLES = ("literature", "lit_candidates", "search_requests")

#: 改前的五格白名单（反真空用）。
_OLD_ROOT_ENTRIES = frozenset({"data", "library", "projects", ".agentflow-workspace", "runs"})


# ---------------------------------------------------------------- 夹具 / 读数


def _init_workspace(tmp_path: Path) -> Path:
    """一个真工作区（`Store.init` 落空表与 `library/`）。"""
    ws = tmp_path / "ws"
    Store(ws).init()
    return ws


def _seed(ws: Path, seed: Path) -> dict:
    got = SI.seed_workspace(ws, seed_dir=seed)
    assert not got.get("problem"), got
    return got


def _pdfs(root: Path, name: str) -> list[Path]:
    d = root / name
    return sorted(d.glob("*.pdf")) if d.is_dir() else []


def _rows(ws: Path, table: str) -> list[dict]:
    return Store(ws).rows(table)


def _shelf_problem(ws: Path) -> str:
    """判据 a 的本体：`library/` 里没有未被 `literature` 行引用的文件（空串 = 绿）。"""
    unregistered = SI.unregistered_library_files(ws)
    if unregistered is None:
        return "书架卫生没查成（data/literature.json 读不出来）—— 没查不等于干净"
    if unregistered:
        return f"{LIBRARY}/ 里有未被 literature 行引用的文件：{unregistered}"
    return ""


def _seeding_problem(ws: Path) -> str:
    """判据 b 的本体：输入区有文件、书架空、三门 0 行、README 在输入区（空串 = 绿）。"""
    ref = _pdfs(ws, REFERENCE)
    lib = _pdfs(ws, LIBRARY)
    if not ref:
        return f"输入区 {REFERENCE}/ 里没有种子 PDF"
    if lib:
        return f"{LIBRARY}/ 里出现了 {len(lib)} 份种子 PDF：{[p.name for p in lib][:3]}"
    for table in ZERO_TABLES:
        rows = _rows(ws, table)
        if rows:
            return f"种子投放写了台账行（{table}）：{len(rows)} 行"
    marker = ws / REFERENCE / SI.MARKER_NAME
    if not marker.is_file():
        return f"{REFERENCE}/ 里没有 {SI.MARKER_NAME}"
    if (ws / SI.MARKER_NAME).exists():
        return f"{SI.MARKER_NAME} 落在工作区根了（该跟种子一起住在输入区）"
    return _shelf_problem(ws)


# ---------------------------------------------------------------- b 真种子包 25 份


def test_b_the_real_seed_package_lands_25_in_reference_and_none_in_library(
        tmp_path: Path) -> None:
    """b：真种子包（25 份）投放后 —— `reference/` 25 份、`library/` 空、三门 0 行。"""
    seed = SI.default_seed_dir()
    manifest, problem = SI.read_manifest(seed)
    assert problem == "", problem
    assert manifest["count"] == 25, manifest["count"]

    ws = _init_workspace(tmp_path)
    got = _seed(ws, seed)
    assert got["copied"] == 25, got
    assert len(_pdfs(ws, REFERENCE)) == 25
    assert _pdfs(ws, LIBRARY) == []
    assert _seeding_problem(ws) == ""
    # 三张台账逐张点名（不是只看 literature 一张）。
    for table in ZERO_TABLES:
        assert _rows(ws, table) == [], table
    # 投放不替用户写声明：声明是用户的点名，不是投放的副作用。
    assert not (ws / SI.DECLARATION_NAME).exists()
    # 幂等：再投只返回 already。
    again = SI.seed_workspace(ws, seed_dir=seed)
    assert again["already"] is True and again["copied"] == 0, again


def test_b_anti_vacuum_landing_back_in_library_turns_it_red(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """b 的反真空：把落点打桩回 `library/` ⇒ 同一批 25 份全在书架上、判据必红。"""
    seed = SI.default_seed_dir()
    ws = _init_workspace(tmp_path)
    monkeypatch.setattr(SI, "SEED_SUBDIR", LIBRARY)
    got = SI.seed_workspace(ws, seed_dir=seed)
    assert got["copied"] == 25, got
    assert len(_pdfs(ws, LIBRARY)) == 25, "打桩之后 library/ 里没有 25 份 ⇒ 反真空没打中"
    assert _seeding_problem(ws), "落点回退到 library/ 之后判据仍然绿 ⇒ 它没有牙"


# ---------------------------------------------------------------- a 书架卫生


def test_a_a_stray_pdf_on_the_registered_shelf_is_red(tmp_path: Path) -> None:
    """a：`library/` 里塞一份游离 PDF ⇒ `unregistered_library_files` 必点名。"""
    ws = _init_workspace(tmp_path)
    _seed(ws, TSC._seed_package(tmp_path))
    assert SI.unregistered_library_files(ws) == [], "刚投完种子，书架应当是空的"
    assert _shelf_problem(ws) == ""

    (ws / LIBRARY / "stray.pdf").write_bytes(b"%PDF-1.4 stray")
    got = SI.unregistered_library_files(ws)
    assert got == ["stray.pdf"], got
    assert _shelf_problem(ws), "书架上多了一份游离 PDF，判据却绿"


def test_a_a_registered_file_on_the_shelf_is_fine(tmp_path: Path) -> None:
    """a（正控）：`library/` 里的文件被一行 `literature.path` 引用 ⇒ 不算游离。"""
    ws = _init_workspace(tmp_path)
    _seed(ws, TSC._seed_package(tmp_path))
    (ws / LIBRARY / "registered.pdf").write_bytes(b"%PDF-1.4 registered")
    ledger = ws / "data" / "literature.json"
    blob = json.loads(ledger.read_text(encoding="utf-8"))
    blob.setdefault("rows", []).append(
        {"lit_id": "000000", "title": "registered", "path": "registered.pdf"})
    ledger.write_text(json.dumps(blob, ensure_ascii=False, indent=1) + "\n",
                      encoding="utf-8", newline="\n")
    assert SI.unregistered_library_files(ws) == []
    assert _shelf_problem(ws) == ""


def test_a_the_transient_staging_dir_is_not_reported(tmp_path: Path) -> None:
    """a（边界）：A 的下载 staging（`library/agentflow-stage-*`）是瞬态目录，不是游离书。"""
    ws = _init_workspace(tmp_path)
    _seed(ws, TSC._seed_package(tmp_path))
    staging = ws / LIBRARY / "agentflow-stage-abc"
    staging.mkdir()
    (staging / "half-download.pdf").write_bytes(b"%PDF-1.4 half")
    assert SI.unregistered_library_files(ws) == []


# ---------------------------------------------------------------- c README 落点


def test_c_the_seed_readme_is_not_at_the_workspace_root(tmp_path: Path) -> None:
    """c：`SEED-README.md` 不在工作区根；`read_seed_reading` 的三态读数也对得上。"""
    ws = _init_workspace(tmp_path)
    _seed(ws, TSC._seed_package(tmp_path))
    names = {p.name for p in ws.iterdir()}
    assert "SEED-README.md" not in names, names
    assert REFERENCE in names, names
    reading = SI.read_seed_reading(ws)
    assert reading["landed"] is True, reading
    assert reading["count"] == 1, reading
    assert Path(reading["marker"]) == ws / REFERENCE / SI.MARKER_NAME, reading
    assert reading["legacy_root_marker"] is False, reading
    assert reading["library_unregistered"] == [], reading


def test_c_the_declaration_template_points_at_reference_only() -> None:
    """c（契约）：声明模板只点名 `reference/`，文件名与 `locallib` 同一真身。"""
    assert SI.DECLARATION_NAME == LL.DECLARATION_NAME, (
        SI.DECLARATION_NAME, LL.DECLARATION_NAME)
    blob = json.loads(SI.declaration_text())
    assert blob["paths"] == [f"{REFERENCE}/"], blob
    assert "reference/" in blob["verbatim"] and "不可入库" in blob["verbatim"], blob


# ---------------------------------------------------------------- d 根白名单


def test_d_store_accepts_a_workspace_whose_only_entry_is_reference(tmp_path: Path) -> None:
    """d：先建一个只放着 `reference/` 的目录，再 `Store.init()` ⇒ 不许当外来目录拒。"""
    root = tmp_path / "user-dir"
    (root / REFERENCE).mkdir(parents=True)
    (root / REFERENCE / "book.pdf").write_bytes(b"%PDF-1.4 probe")
    st = Store(root)
    assert REFERENCE in ST._WORKSPACE_ROOT_ENTRIES, sorted(ST._WORKSPACE_ROOT_ENTRIES)
    assert st._foreign_dir_guard_should_refuse() is False, "reference/ 被当成外来条目了"
    st.init()
    assert (root / "data").is_dir()


def test_d_anti_vacuum_the_old_whitelist_refuses_the_same_directory(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """d 的反真空：把白名单打桩回旧五格 ⇒ 同一个目录 `init` 必拒。"""
    root = tmp_path / "user-dir"
    (root / REFERENCE).mkdir(parents=True)
    monkeypatch.setattr(ST, "_WORKSPACE_ROOT_ENTRIES", _OLD_ROOT_ENTRIES)
    st = Store(root)
    assert st._foreign_dir_guard_should_refuse() is True, (
        "旧白名单不拒 reference/ ⇒ 这条判据量不到白名单这一改")
    with pytest.raises(ST.StoreError):
        st.init()


# ---------------------------------------------------------------- 可见面


def test_the_workspace_fact_line_names_reference(tmp_path: Path) -> None:
    """投放之后，M/A 的「未收编的本地材料」读数里必须点名 `reference/`。

    没有这一条，`reference/` 里的 25 份种子在提示词里完全看不见，M 的
    「未收编材料=0」会因为扫不到而假成立 —— 那是把"没看"读成"没有"。
    """
    ws = _init_workspace(tmp_path)
    _seed(ws, TSC._seed_package(tmp_path, count=2))
    line = AP._pending_local_materials(str(ws), "M")
    assert "`reference/` 2 份未入编" in line, line
    assert "`library/`" not in line, line
    assert "判收链" in line and "不许当已入库" in line, line
    # 已声明 / 未声明两数也报（投放不写声明 ⇒ 2 份未声明）。
    assert "已声明 0 份" in line and "未声明 2 份" in line, line
