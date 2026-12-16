# -*- coding: utf-8 -*-
"""core-infra：`Store.rebuild(backup=True)` 的备份目录必须每次重建独占。

旧实现按秒命名（`.backup-%Y%m%d-%H%M%S`）且 `exist_ok=True`：同秒两次重建复用同一个
目录，第二次覆盖第一次备份 —— 而第一次备份里才是重建前的原始快照。这里用固定时钟
让两次重建必然同秒，并钉住"第一份备份在第二次重建后仍保留原行"。
"""
from __future__ import annotations

import json
import pathlib

import pytest

from agentflow import store as STORE


class _FixedDatetime(STORE.datetime):
    @classmethod
    def now(cls, tz=None):  # noqa: ANN001 - 镜像 datetime.now 的入参
        return cls(2026, 12, 16, 12, 0, 0)


def _workspace_with_lost_log(tmp_path: pathlib.Path) -> STORE.Store:
    st = STORE.Store(tmp_path / "ws")
    st.init()
    with st.tx("literature", actor="fixture", note="fixture") as tx:
        tx.upsert("literature", {"lit_id": "000001", "title": "t", "type": "J",
                                 "summary": "", "path": "000001/a.pdf"})
    # 制造"快照有、事件日志没有"的灾难恢复现场：首份备份必须留住这一行。
    (st.root / "data" / "events.jsonl").write_text("", encoding="utf-8")
    return st


def test_two_rebuilds_in_the_same_second_keep_two_backups(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(STORE, "datetime", _FixedDatetime)
    st = _workspace_with_lost_log(tmp_path)
    st.rebuild(backup=True)
    first = sorted(p for p in st.data.glob(".backup-*") if p.is_dir())
    assert len(first) == 1, first
    original = json.loads((first[0] / "literature.json").read_text(encoding="utf-8"))
    assert [r["lit_id"] for r in original.get("rows") or []] == ["000001"]

    st.rebuild(backup=True)
    second = sorted(p for p in st.data.glob(".backup-*") if p.is_dir())
    assert len(second) == 2, second
    kept = json.loads((first[0] / "literature.json").read_text(encoding="utf-8"))
    assert [r["lit_id"] for r in kept.get("rows") or []] == ["000001"], kept


def test_without_unique_naming_the_first_backup_is_overwritten(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空：把命名退回旧的"秒级 + exist_ok" ⇒ 第一份备份必须被抹掉。"""
    monkeypatch.setattr(STORE, "datetime", _FixedDatetime)

    def legacy(self):  # noqa: ANN001 - 镜像 Store 方法
        bdir = self.data / f".backup-{STORE.datetime.now().strftime('%Y%m%d-%H%M%S')}"
        bdir.mkdir(parents=True, exist_ok=True)
        return bdir

    monkeypatch.setattr(STORE.Store, "_new_backup_dir", legacy)
    st = _workspace_with_lost_log(tmp_path)
    st.rebuild(backup=True)
    st.rebuild(backup=True)
    dirs = sorted(p for p in st.data.glob(".backup-*") if p.is_dir())
    assert len(dirs) == 1, dirs
    rows = json.loads((dirs[0] / "literature.json").read_text(encoding="utf-8"))
    assert rows.get("rows") == [], rows
