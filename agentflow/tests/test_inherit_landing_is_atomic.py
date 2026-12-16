# -*- coding: utf-8 -*-
"""判据（核心体检 #2）：继承的「表事务 + 文件搬移 + 旁支账本 + 继承台账」同一失败域。

正控（成功路径）：行、文件、台账、锚点都在；反真空（注入失败）：在 `_stage_and_move` /
`_append_tier_rows` / `_rebuild_sign_index` / `_write_ledger` 任一处注入 `OSError`，
目标必须回到"表 0 行、盘上无新文件、无台账、日志无锚点/无行事件"，且同一源重试仍能成功、
不重复落行。另钉：落点撞车仍然在写任何东西之前受控失败，既有文件一个字节不动。
"""
from __future__ import annotations

import pytest

from agentflow import inherit as INH
from agentflow import inherit_land as LAND
from agentflow import schema as S
from agentflow.store import INHERIT_BASELINE_OP, INHERIT_LEDGER_NAME, Store

from inherit_baseline_fixtures import counters, make_source

INHERIT_TABLES = ("statements", "literature", "relations", "experiments", "dependencies")


def _non_data_files(root) -> set[str]:
    return {p.relative_to(root).as_posix() for p in root.rglob("*")
            if p.is_file() and not p.relative_to(root).as_posix().startswith("data/")}


def _install_failure(monkeypatch, where: str):
    def boom(*args, **kwargs):
        raise OSError("磁盘满（测试注入）")

    if where == "stage":
        monkeypatch.setattr(LAND, "_stage_and_move", boom)
    elif where == "tier":
        monkeypatch.setattr(LAND, "_append_tier_rows", boom)
    elif where == "sign_index":
        monkeypatch.setattr(LAND, "_rebuild_sign_index", boom)
    else:
        monkeypatch.setattr(INH, "_write_ledger", boom)


@pytest.mark.parametrize("where", ["stage", "tier", "sign_index", "ledger"])
def test_any_landing_failure_rolls_back_tables_files_and_ledger_then_retry_lands(
        tmp_path, monkeypatch, where):
    """注入任一步失败 ⇒ 表/文件/旁支/台账都回滚；重试成功且不重复落行。"""
    source = make_source(tmp_path / "S")
    target = tmp_path / "T"
    with monkeypatch.context() as m:
        _install_failure(m, where)
        with pytest.raises(OSError, match="磁盘满"):
            INH.inherit_workspace(source, target)

    store = Store(target)
    # 表：5 张继承表都是 0 行；计数器里没有事务发出去的号（手稿号在入口已领，见既有边界）
    for table in INHERIT_TABLES:
        assert store.rows(table) == [], (where, table, store.rows(table))
    assert counters(target).get("stmt", 0) == 0, (where, counters(target))
    # 文件：除了 data/ 之外盘上不该留下趟里搬过去的任何文件（含签索引 issued.json）
    assert _non_data_files(target) == set(), (where, _non_data_files(target))
    # 台账：没有继承台账（旧顺序下这里正是"表有行、文件没有、台账没写"的半状态）
    assert not (target / "data" / INHERIT_LEDGER_NAME).exists(), (where, "ledger exists")
    # 事件：没有锚点、也没有 statements 的 upsert（表事务没有提交）
    events = store.read_events()
    assert not [e for e in events if e.get("op") == INHERIT_BASELINE_OP], (where, events[-3:])
    assert not [e for e in events if e.get("op") == "upsert"
                and e.get("table") == "statements"], (where, events[-3:])

    # 重试（不再注入）：同一源仍能成功落盘，且只落一套行 / 一份锚点
    got = INH.inherit_workspace(source, target)
    assert got.get("checked"), (where, got.get("problems"))
    store = Store(target)
    ids = sorted(row["stmt_id"] for row in store.rows("statements"))
    assert ids == ["000000", "000001"], (where, ids)
    for table in INHERIT_TABLES:
        assert store.rows(table) is not None
    assert (target / "data" / INHERIT_LEDGER_NAME).is_file()
    anchors = [e for e in store.read_events() if e.get("op") == INHERIT_BASELINE_OP]
    assert len(anchors) == 1, (where, len(anchors))
    out = Store(target).rebuild(backup=False)
    assert out["baselines_applied"] == 1 and out["skipped"] == 0, (where, out["skipped"])
    assert sorted(r["stmt_id"] for r in Store(target).rows("statements")) == ids


def test_collision_fails_before_any_write_and_keeps_existing_file(tmp_path):
    """落点撞车：受控失败在搬文件/写表/写台账之前；既有文件逐字节不动。"""
    source = make_source(tmp_path / "S")
    target = tmp_path / "T"
    Store(target).init()
    # 选一个不会被"号源占用检查"绕开的落点：签侧文件按正文 sha 命名，重写后字节必变。
    source_sign = sorted(p for p in (source / "out" / "vsigns").glob("*.json")
                         if p.name != "issued.json")[0]
    existing = target / "out" / "vsigns" / source_sign.name
    existing.parent.mkdir(parents=True, exist_ok=True)
    existing.write_bytes("别人的签文件：不许覆盖\n".encode("utf-8"))
    before = existing.read_bytes()

    got = INH.inherit_workspace(source, target)
    assert got["checked"] is False, got
    assert any("inherit_file_collision" in p for p in got.get("problems") or []), got
    assert existing.read_bytes() == before, "撞车失败把既有文件改了"
    store = Store(target)
    for table in INHERIT_TABLES:
        assert store.rows(table) == [], table
    assert not (target / "data" / INHERIT_LEDGER_NAME).exists()
    assert store.read_events() == [], store.read_events()
    assert _non_data_files(target) == {existing.relative_to(target).as_posix()}
