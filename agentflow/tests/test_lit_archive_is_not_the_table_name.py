# -*- coding: utf-8 -*-
"""NAMEFIX-B1 ③：`data/archive/lit_candidates/` 才是归档目录 —— 不再与表同名。

## 事故（2026-11-22，draft/195 #13）

归档分片写在 `data/lit_candidates/archive-<rid>.jsonl`，而表叫 `data/lit_candidates.json`：
目录与表同名不同物（14 个真机工作区里都有那个目录，68 个 `archive-r-*.jsonl`）。
于是任何"读 data/lit_candidates"的人都要先猜自己拿到的是目录还是表。

## 改法（写侧只写新路径 · 读侧两代都认）

- 写：`litstage.ARCHIVE_DIR = data/archive/lit_candidates/`（`archive_path` / `_archive_rows`）；
- 读：`latest_archived_request` / `archived_request_ids` 同时扫新目录与旧的
  `data/lit_candidates/`（老工作区里那些还在；收工门的 `closed_delegations` 读的
  就是 `archived_request_ids`）；
- 报错/读数里给出的相对路径跟着 `rel_path` 走，不再写死旧目录。

## 判据（正控 3 / 反真空 2 / 三态 1）

- 正控①：`archive_path` 落在 `data/archive/lit_candidates/` 下，旧目录里没有新文件；
- 正控②：`_archive_rows` 的 `rel_path` 指向新路径（读数里的人话也跟着走）；
- 正控③：旧路径上的归档照旧读得到（读侧兼容），两代目录里的委托号求并集；
- 反真空①：把写侧打桩回旧目录 ⇒ "新路径"这条判据必须报出来（不是真空）；
- 反真空②：同一份归档写两次（幂等重写）仍只有一份、内容逐字节相同；
- 三态：目录都在而一份归档都没有 ⇒ `[]`（读数是"没有"），不是"读不成"。
"""
from __future__ import annotations

import json
import pathlib

from agentflow import litstage as L
from agentflow.store import Store

RID = "r-000011"


def _store(tmp_path: pathlib.Path) -> tuple[pathlib.Path, Store]:
    ws = tmp_path / "ws"
    st = Store(ws)
    st.init()
    return ws, st


def _new_files(ws: pathlib.Path) -> list[pathlib.Path]:
    folder = ws.joinpath(*L.ARCHIVE_DIR)
    return sorted(folder.glob("archive-*.jsonl")) if folder.is_dir() else []


def _legacy_files(ws: pathlib.Path) -> list[pathlib.Path]:
    folder = ws.joinpath(*L.LEGACY_ARCHIVE_DIR)
    return sorted(folder.glob("archive-*.jsonl")) if folder.is_dir() else []


# --------------------------------------------------------------- 正控


def test_the_archive_lands_where_it_is_not_named_like_the_table(
        tmp_path: pathlib.Path) -> None:
    """正控①：新写的归档只落在 `data/archive/lit_candidates/`，旧目录一个字节不写。"""
    ws, st = _store(tmp_path)
    path = L.archive_path(st, RID)
    assert path.parent == ws.joinpath(*L.ARCHIVE_DIR), path
    assert path.parent == ws / "data" / "archive" / "lit_candidates", path
    assert _legacy_files(ws) == [], "改后不许再往同名旧目录里写"
    got = L._archive_rows(st, RID, [{"slot": "001", "request_id": RID, "status": "admitted"}])
    assert pathlib.Path(got["path"]) == path, got
    assert path.is_file(), path
    assert _legacy_files(ws) == [], "旧目录里还是不许出现新文件"


def test_the_rel_path_in_readings_points_at_the_new_place(tmp_path: pathlib.Path) -> None:
    """正控②：归档读数里的相对路径跟着新落点（模型/报告里看到的就是真落点）。"""
    _ws, st = _store(tmp_path)
    got = L._archive_rows(st, RID, [{"slot": "001", "request_id": RID}])
    rel = str(got["rel_path"])
    assert rel == f"data/archive/lit_candidates/archive-{RID}.jsonl", rel
    assert not rel.startswith("data/lit_candidates/"), rel


def test_the_old_directory_is_still_readable(tmp_path: pathlib.Path) -> None:
    """正控③：老工作区里旧目录的归档照旧算数（改名只改写侧）。"""
    ws, _st = _store(tmp_path)
    legacy = ws.joinpath(*L.LEGACY_ARCHIVE_DIR)
    legacy.mkdir(parents=True, exist_ok=True)
    (legacy / "archive-r-000001.jsonl").write_text(
        json.dumps({"request_id": "r-000001", "slot": "001"}) + "\n", encoding="utf-8")
    assert L.archived_request_ids(ws) == ["r-000001"], L.archived_request_ids(ws)
    assert L.latest_archived_request(ws) == "r-000001", L.latest_archived_request(ws)


def test_both_generations_are_counted_together(tmp_path: pathlib.Path) -> None:
    """正控③（续）：两代目录里都有归档 ⇒ 委托号求并集、去重、升序。"""
    ws, st = _store(tmp_path)
    L._archive_rows(st, "r-000002", [{"slot": "001", "request_id": "r-000002"}])
    legacy = ws.joinpath(*L.LEGACY_ARCHIVE_DIR)
    legacy.mkdir(parents=True, exist_ok=True)
    (legacy / "archive-r-000001.jsonl").write_text(
        json.dumps({"request_id": "r-000001", "slot": "001"}) + "\n", encoding="utf-8")
    # 同一个委托号在两代里都有一份（升级那一刻的残留）⇒ 只算一次
    (legacy / "archive-r-000002.jsonl").write_text(
        json.dumps({"request_id": "r-000002", "slot": "001"}) + "\n", encoding="utf-8")
    assert L.archived_request_ids(ws) == ["r-000001", "r-000002"], L.archived_request_ids(ws)


# --------------------------------------------------------------- 反真空


def test_stubbing_the_old_write_point_makes_the_check_red(tmp_path: pathlib.Path,
                                                          monkeypatch) -> None:
    """反真空①：把写侧打桩回旧目录 ⇒ "新路径"这条判据必须报出来。

    这一步证明正控① 不是真空：它真的在看盘上落在哪儿，而不是只看一个常量。
    """
    ws, st = _store(tmp_path)
    monkeypatch.setattr(L, "_archive_dir", lambda root: ws.joinpath(*L.LEGACY_ARCHIVE_DIR))
    L._archive_rows(st, RID, [{"slot": "001", "request_id": RID}])
    assert _legacy_files(ws), "旧写法塞回来时，归档必须出现在旧目录里"
    assert _new_files(ws) == [], "旧写法下新目录必须还是空的（否则反真空这一条不成立）"


def test_rewriting_the_same_archive_is_idempotent(tmp_path: pathlib.Path) -> None:
    """反真空②：同一份归档重写一次 ⇒ 仍是一份、逐字节相同（归档是快照，不是追加账）。"""
    ws, st = _store(tmp_path)
    rows = [{"slot": "002", "request_id": RID, "status": "pending"},
            {"slot": "001", "request_id": RID, "status": "admitted"}]
    L._archive_rows(st, RID, rows)
    path = L.archive_path(st, RID)
    first = path.read_bytes()
    L._archive_rows(st, RID, rows)
    assert path.read_bytes() == first, "重写同一份行必须逐字节相同（幂等）"
    assert len(_new_files(ws)) == 1, _new_files(ws)


# --------------------------------------------------------------- 三态


def test_no_archive_is_an_empty_reading_not_an_error(tmp_path: pathlib.Path) -> None:
    """三态：目录都在、一份归档也没有 ⇒ `[]` / 空串（"没有"是读数）。"""
    ws, _st = _store(tmp_path)
    for folder in L._archive_read_dirs(ws):
        folder.mkdir(parents=True, exist_ok=True)
    assert L.archived_request_ids(ws) == [], L.archived_request_ids(ws)
    assert L.latest_archived_request(ws) == "", L.latest_archived_request(ws)
