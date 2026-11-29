# -*- coding: utf-8 -*-
"""判据（SEED-LANDING-FIX ③，2026-11-24）：`data/archive/` 是框架自己的归档落点。

## 真机现场（`projects/sylow-3`，只读取证）

`data/archive/lit_candidates/archive-r-000001.jsonl`（4 104 字节，`litstage` 清表时写的
整份委托归档）。改前 `check_landing_gates` 的 `data_non_table` 把 `data/` 下的一级目录
只认 `lit_candidates` 一个 ⇒ 报"这些不在任何台账里：archive/" ⇒ 落点门 exit 1。

## 守什么（每条都带反真空）

| # | 判据 | 反真空 |
|---|---|---|
| a | 工作区里有 `data/archive/lit_candidates/archive-<rid>.jsonl` ⇒ `data_non_table` clear、整份落点门 exit 0 | 把 `archive` 从 `KNOWN_DATA_SIDECARS` 摘掉 ⇒ 同一份工作区 exit 1 且点名 `archive/` |
| b | 登记的那个名字就是写侧的那个名字：`KNOWN_DATA_SIDECARS` 的键 = `litstage.ARCHIVE_DIR[1]`，路径落在 `data/archive/` 下 | 写侧改名（`ARCHIVE_DIR`）而登记面没跟 ⇒ b 红（逼人重判这两处） |
| c | 归档目录里的文件不被当成"书"或"手稿"（它不是 `library/`、也不是 `manuscripts/`） | —— |
"""

from __future__ import annotations

import pathlib
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
#: `scripts` 是顶层包（`conftest.py` 只注入了 `src/`）：与 `test_declaration_three_state.py` 同一理由。
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from scripts import check_landing_gates as LG  # noqa: E402
from agentflow import litstage as LS  # noqa: E402
from agentflow.store import Store  # noqa: E402


def _workspace(tmp_path: pathlib.Path) -> tuple[pathlib.Path, pathlib.Path]:
    """一个最小工作区（表文件 + 已登记的书 + 正文 + 一份委托归档）；返回 `(根, 归档文件)`。"""
    root = tmp_path / "ws"
    data = root / "data"
    data.mkdir(parents=True)
    (data / "literature.json").write_text(
        '{"rows": [{"lit_id": "000000", "path": "book.pdf"}]}', encoding="utf-8", newline="")
    (data / "counters.json").write_text("{}\n", encoding="utf-8", newline="")
    (data / "events.jsonl").write_text("", encoding="utf-8", newline="")
    (root / "library").mkdir()
    (root / "library" / "book.pdf").write_bytes(b"%PDF-1.4 fixture\n")
    (root / "work").mkdir()
    (root / "work" / "handoffs.jsonl").write_text("", encoding="utf-8", newline="")
    (root / "manuscripts" / "F").mkdir(parents=True)
    (root / "manuscripts" / "F" / "m-000001.md").write_text("# 夹具正文\n", encoding="utf-8", newline="")

    archive = LS.archive_path(Store(root), "r-000001")
    archive.parent.mkdir(parents=True, exist_ok=True)
    archive.write_text('{"slot": "000000", "status": "admitted"}\n', encoding="utf-8", newline="")
    return root, archive


def _data_row(payload: dict) -> dict:
    return next(cell for cell in payload["checks"] if cell["check"] == "data_non_table")


# ---------------------------------------------------------------- a 认它


def test_a_the_framework_archive_dir_is_not_read_as_an_unregistered_stray(
        tmp_path: pathlib.Path) -> None:
    """a：`data/archive/` 在盘上 ⇒ `data_non_table` clear、整份落点门 0。

    改前红在哪：`data/` 的一级目录只有 `lit_candidates` 在登记表里 ⇒ `archive/` 落进
    `unknown` ⇒ "这些不在任何台账里：archive/"、exit 1（真机 sylow-3 现场）。
    """
    root, archive = _workspace(tmp_path)
    assert archive.is_file() and archive.parent.name == LS.ARCHIVE_DIR[-1]

    code, payload = LG.run(root)
    assert code == LG.EXIT_OK, payload
    assert _data_row(payload)["state"] == LG.CLEAR, _data_row(payload)
    assert "archive" not in _data_row(payload)["detail"], _data_row(payload)


def test_a_anti_vacuum_unregistering_archive_turns_the_same_workspace_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """a 的反真空：把 `archive` 从登记表摘掉 ⇒ 同一份工作区 exit 1 且点名 `archive/`。"""
    root, _archive = _workspace(tmp_path)
    monkeypatch.delitem(LG.KNOWN_DATA_SIDECARS, "archive")

    code, payload = LG.run(root)
    assert code == LG.EXIT_BAD, ("摘掉登记之后仍然绿 ⇒ 这条判据不是登记表给的", payload)
    row = _data_row(payload)
    assert row["state"] == LG.HIT, row
    assert "archive/" in row["items"], row
    assert "非表 1 份" in row["detail"], row["detail"]


# ---------------------------------------------------------------- b 登记的名字 = 写侧的名字


def test_b_the_registered_name_is_the_writer_s_own_name(tmp_path: pathlib.Path) -> None:
    """b：登记表里的键就是 `litstage.ARCHIVE_DIR` 的第一段，且落点真在 `data/archive/` 下。"""
    root, archive = _workspace(tmp_path)
    assert LS.ARCHIVE_DIR[:2] == ("data", "archive"), LS.ARCHIVE_DIR
    assert LS.ARCHIVE_DIR[1] in LG.KNOWN_DATA_SIDECARS, (
        f"写侧归档目录 {LS.ARCHIVE_DIR!r} 的第一段 "
        f"{LS.ARCHIVE_DIR[1]!r} 没有在落点门的登记表里")
    assert archive.relative_to(root).parts[:2] == ("data", "archive"), archive


# ---------------------------------------------------------------- c 它不是书、不是手稿


def test_c_the_archive_is_not_counted_as_a_book_or_a_manuscript(tmp_path: pathlib.Path) -> None:
    """c：归档内容不参与"书"与"正文"两格（它是台账面的东西，不是产物面）。"""
    root, _archive = _workspace(tmp_path)
    _code, payload = LG.run(root)
    assert all(cell["check"] != "library_registered" or cell["state"] == LG.CLEAR
               for cell in payload["checks"]), payload
    body = next(cell for cell in payload["checks"] if cell["check"] == "manuscripts_body")
    assert body["state"] == LG.CLEAR and "正文 1 份" in body["detail"], body
