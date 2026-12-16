# -*- coding: utf-8 -*-
"""判据（决策 12）：`Store.init(force=True)` 旋转日志——封存旧纪元、换 0 字节日志、删旧台账。

正控：旧 `events.jsonl` / 旧继承台账 / 旧 counters / 旧表快照逐字节进
`data/archive/reset/<ts>-<pid>/`，`rotation.json` 记 sha / 字节 / last_seq / 清前行数；
随后 `events.jsonl` 0 字节、旧台账不存在、表与 counters 清空；`rebuild` 零口径变化
（空日志 ⇒ 0 行，不复活）。空台账三态读数（`researchbase` / `inherit_guard`）仍为"空"。
反真空：去掉旋转（模拟旧行为）⇒ `rebuild` 把已清的行复活；归档失败 ⇒ 不清任何东西；
不删旧台账 ⇒ 同源再继承被旧映射吞成 0 行；两次重置各有独立归档、第一份不被覆盖。
"""
from __future__ import annotations

import hashlib
import json
import re

import pytest

from agentflow import cli
from agentflow import inherit as INH
from agentflow import inherit_guard as GUARD
from agentflow import researchbase as RB
from agentflow import schema as S
from agentflow.store import (INHERIT_BASELINE_OP, INHERIT_LEDGER_NAME,
                             RESET_ARCHIVE_REL, Store, StoreError)
from agentflow.wellformed import naming as NAM

from inherit_baseline_fixtures import (counters, make_inherited, make_source,
                                       table_bytes)

INHERIT_TABLES = ("statements", "literature", "relations", "experiments", "dependencies")


def _archives(root) -> list:
    base = root / RESET_ARCHIVE_REL
    return sorted(base.iterdir()) if base.is_dir() else []


def test_init_force_seals_the_old_epoch_and_rebuild_stays_empty(tmp_path):
    """清空 = 封存旧纪元 + 空日志 + 空表；rebuild 不复活、空台账读数仍成立、归档路径命名合法。"""
    _source, target, _got = make_inherited(tmp_path)
    store = Store(target)
    events_before = (target / "data" / "events.jsonl").read_bytes()
    ledger_before = (target / "data" / INHERIT_LEDGER_NAME).read_bytes()
    statements_before = (target / "data" / "statements.json").read_bytes()
    counters_before = counters(target)
    old_events = store.read_events()
    old_seq_max = max(int(e.get("seq") or 0) for e in old_events)
    assert any(e.get("op") == INHERIT_BASELINE_OP for e in old_events)
    old_anchor_count = sum(1 for e in old_events if e.get("op") == INHERIT_BASELINE_OP)

    store.init(force=True)

    # 当前纪元：空日志、无旧台账、表与 counters 清空
    assert (target / "data" / "events.jsonl").stat().st_size == 0
    assert not (target / "data" / INHERIT_LEDGER_NAME).exists()
    for table in INHERIT_TABLES:
        assert Store(target).rows(table) == [], table
    assert counters(target) == {}
    assert store.last_reset_archive, "没有记下归档路径读数"

    # 归档目录：唯一、命名合法、旧字节逐字节保留
    archives = _archives(target)
    assert len(archives) == 1, archives
    archive = archives[0]
    assert re.fullmatch(r"\d{8}-\d{6}-\d+(?:-\d+)?", archive.name), archive.name
    assert store.last_reset_archive == archive.relative_to(target).as_posix()
    assert (archive / "events.jsonl").read_bytes() == events_before
    assert (archive / INHERIT_LEDGER_NAME).read_bytes() == ledger_before
    assert (archive / "tables" / "statements.json").read_bytes() == statements_before
    assert (archive / "counters.json").is_file()

    rotation = json.loads((archive / "rotation.json").read_text(encoding="utf-8"))
    assert rotation["reason"] == "init_force"
    assert rotation["schema_version"] == S.SCHEMA_VERSION
    assert rotation["events_bytes"] == len(events_before)
    assert rotation["events_sha256"] == hashlib.sha256(events_before).hexdigest()
    assert rotation["last_seq"] == old_seq_max
    assert rotation["inherit_ledger"] is True
    assert rotation["tables"]["statements"] == 2
    assert rotation["counters"] == counters_before
    assert store.last_reset_reading == rotation
    assert old_anchor_count >= 1  # 旧纪元的锚点随事件一起封存（不是"清空了就查无此账"）

    # rebuild 零口径变化：空日志=空基线，已清的行不复活
    out = Store(target).rebuild(backup=False)
    assert out["applied"] == 0 and out["baselines_applied"] == 0, out
    assert out["snapshot_ahead"] == {} and out["snapshot_rows_not_in_log"] == 0
    assert all(Store(target).rows(table) == [] for table in INHERIT_TABLES)
    assert counters(target) == {}

    # 空台账三态读数仍成立（与 reset 锚点方案相反：那里 events_bytes>0 ⇒ is_empty=False）
    assert RB.empty_ledger_reading(Store(target))["is_empty"] is True
    assert GUARD.empty_reading(target)["is_empty"] is True

    # 命名规则认归档目录里的每一个路径（否则清空即产生 naming error）
    for path in [archive, *archive.rglob("*")]:
        rel = path.relative_to(target).as_posix()
        verdict = NAM.naming_of(rel, is_dir=path.is_dir())
        assert verdict.clean, (rel, verdict.code, verdict.why)


def test_two_force_resets_keep_both_archives_and_never_overwrite_the_first(tmp_path):
    """同一秒内两次清空也各得一个归档目录；第一份旧纪元字节不被第二次覆盖。"""
    _source, target, _got = make_inherited(tmp_path)
    first_events = (target / "data" / "events.jsonl").read_bytes()
    Store(target).init(force=True)
    first = _archives(target)[0]
    first_bytes = (first / "events.jsonl").read_bytes()

    # 新纪元写一点东西（一笔 info 事务就够：事件流有内容、可被第二次封存）
    with Store(target).tx("dependencies", actor="test", note="new-epoch") as tx:
        tx.info("new_epoch_marker", note="new-epoch")
    new_events = (target / "data" / "events.jsonl").read_bytes()
    assert new_events

    Store(target).init(force=True)
    archives = _archives(target)
    assert len(archives) == 2, archives
    assert first_bytes == first_events == (first / "events.jsonl").read_bytes()
    second = [p for p in archives if p != first][0]
    assert (second / "events.jsonl").read_bytes() == new_events
    rotation2 = json.loads((second / "rotation.json").read_text(encoding="utf-8"))
    assert rotation2["events_bytes"] == len(new_events)
    assert rotation2["inherit_ledger"] is False


def test_without_rotation_the_old_events_resurrect_the_cleared_rows(tmp_path, monkeypatch):
    """反真空：把旋转拿掉（等价旧行为）⇒ 表被清而旧日志还在 ⇒ rebuild 把继承行复活。"""
    _source, target, _got = make_inherited(tmp_path)
    before_rows = len(Store(target).rows("statements"))
    assert before_rows == 2
    monkeypatch.setattr(Store, "_rotate_events_for_force_locked", lambda self: None)
    Store(target).init(force=True)
    # 旧行为的现场：表 0 行、但 events.jsonl 还是老的
    assert Store(target).rows("statements") == []
    assert (target / "data" / "events.jsonl").stat().st_size > 0
    out = Store(target).rebuild(backup=False)
    assert out["baselines_applied"] == 1
    assert len(Store(target).rows("statements")) == before_rows, "反真空：旧行为下 row 应当复活"


def test_archive_failure_aborts_before_clearing_anything(tmp_path, monkeypatch):
    """归档没成（建目录失败）⇒ 抛 StoreError、日志/表/counters/台账逐字节不动、不留半归档。"""

    def boom(self):
        raise OSError("归档目录建不出来（测试注入）")

    _source, target, _got = make_inherited(tmp_path)
    monkeypatch.setattr(Store, "_new_reset_archive_dir", boom)
    before = table_bytes(target)
    events_before = (target / "data" / "events.jsonl").read_bytes()
    ledger_before = (target / "data" / INHERIT_LEDGER_NAME).read_bytes()
    with pytest.raises(StoreError) as excinfo:
        Store(target).init(force=True)
    assert "没有清空任何表" in str(excinfo.value), str(excinfo.value)[:300]
    assert table_bytes(target) == before
    assert (target / "data" / "events.jsonl").read_bytes() == events_before
    assert (target / "data" / INHERIT_LEDGER_NAME).read_bytes() == ledger_before
    assert _archives(target) == [], "归档失败却留下了半截归档目录"


def test_force_removes_old_inherit_ledger_so_same_source_inherit_lands_again(tmp_path):
    """伴生 bug：旧台账残留会让同源再继承被 `known` 映射吞成 0 行；旋转把台账一并封存/删除。

    负控：把归档里的旧台账塞回目标（模拟没删台账）⇒ 同源再继承 `checked=True` 但 0 行
    （旧 bug 重现）；正控：正常旋转后同源再继承落回 1 行并带新锚点。
    """
    source = make_source(tmp_path / "S", with_files=False)  # 概念行，无文件 ⇒ 不受残留稿件撞车影响

    good = tmp_path / "Good"
    assert INH.inherit_workspace(source, good).get("checked")
    Store(good).init(force=True)
    got_good = INH.inherit_workspace(source, good)
    assert got_good.get("checked"), got_good.get("problems")
    assert len(Store(good).rows("statements")) == 1
    assert [e.get("op") for e in Store(good).read_events()].count(INHERIT_BASELINE_OP) == 1

    bad = tmp_path / "Stale"
    assert INH.inherit_workspace(source, bad).get("checked")
    Store(bad).init(force=True)
    archive = _archives(bad)[0]
    # 模拟旧行为：没有删旧继承台账（把封存的那份原样塞回去）
    (bad / "data" / INHERIT_LEDGER_NAME).write_bytes(
        (archive / INHERIT_LEDGER_NAME).read_bytes())
    got_bad = INH.inherit_workspace(source, bad)
    assert got_bad.get("checked") is True, got_bad.get("problems")
    assert len(Store(bad).rows("statements")) == 0, "旧 bug 没有重现：残留台账应当吞掉同源再继承"


def test_reinherit_same_dir_after_force_with_leftover_sign_files_is_a_controlled_refusal(tmp_path):
    """`init --force` 不删盘上的旧稿件/签文件（既有口径）⇒ 同目录再继承是受控撞车，不是静默 0 行。

    旧 bug 的形态是 `checked=True` 但 0 行（台账残留把行吞掉）；修后同一场景要么落行（没有
    残留文件时，见上一个用例），要么 `checked=False` + `inherit_file_collision`，且表 / 台账
    一个都不写。要同目录重来：换新目标，或把旧纪元的稿件/签文件移走。
    """
    _source, target, _got = make_inherited(tmp_path)
    Store(target).init(force=True)
    got = INH.inherit_workspace(_source, target)
    assert got["checked"] is False, got
    assert any("inherit_file_collision" in p for p in got.get("problems") or []), got
    assert Store(target).rows("statements") == [], "受控撞车必须在写盘之前"
    assert not (target / "data" / INHERIT_LEDGER_NAME).exists()
    assert Store(target).read_events() == [], "受控撞车不该留下事件/锚点"


def test_init_force_on_never_used_workspace_creates_no_archive(tmp_path):
    """全新/全空工作区上 `init(force=True)` 不产生归档目录（既不是旧纪元、也不该造假读数）。"""
    root = tmp_path / "Fresh"
    Store(root).init()
    Store(root).init(force=True)
    assert _archives(root) == []
    assert (root / "data" / "events.jsonl").stat().st_size == 0
    assert all(Store(root).rows(t) == [] for t in INHERIT_TABLES)


def test_init_force_on_a_snapshot_only_workspace_archives_tables_before_clearing(tmp_path):
    """旧继承工作区（events 已截空、行只在快照里）：清空前至少把旧表/counters/台账封存下来。"""
    _source, target, _got = make_inherited(tmp_path)
    (target / "data" / "events.jsonl").write_text("", encoding="utf-8")
    old_statements = (target / "data" / "statements.json").read_bytes()
    old_counters = counters(target)
    Store(target).init(force=True)
    archives = _archives(target)
    assert len(archives) == 1
    archive = archives[0]
    rotation = json.loads((archive / "rotation.json").read_text(encoding="utf-8"))
    assert rotation["events_bytes"] == 0
    assert rotation["events_sha256"] == hashlib.sha256(b"").hexdigest()
    assert rotation["tables"]["statements"] == 2
    assert rotation["counters"] == old_counters
    assert (archive / "tables" / "statements.json").read_bytes() == old_statements
    assert (archive / INHERIT_LEDGER_NAME).is_file()
    assert Store(target).rows("statements") == []


def test_inherit_force_rotates_the_old_epoch_and_lands_a_fresh_baseline(tmp_path):
    """`inherit --force` 走同一套旋转：旧纪元进归档，新纪元只留新的行 + 一条新锚点。"""
    source = make_source(tmp_path / "S", with_files=False)
    target = tmp_path / "T"
    assert INH.inherit_workspace(source, target).get("checked")
    old_events = (target / "data" / "events.jsonl").read_bytes()
    got = INH.inherit_workspace(source, target, force=True)
    assert got.get("checked"), got.get("problems")
    archives = _archives(target)
    assert len(archives) == 1
    archive = archives[0]
    assert (archive / "events.jsonl").read_bytes() == old_events
    rotation = json.loads((archive / "rotation.json").read_text(encoding="utf-8"))
    assert rotation["reason"] == "init_force"
    assert len(Store(target).rows("statements")) == 1
    anchors = [e for e in Store(target).read_events()
               if e.get("op") == INHERIT_BASELINE_OP]
    assert len(anchors) == 1
    out = Store(target).rebuild(backup=False)
    assert out["baselines_applied"] == 1 and out["skipped"] == 0
    assert len(Store(target).rows("statements")) == 1


def test_cli_init_force_prints_the_reset_archive_path(tmp_path, capsys):
    """CLI `init --force` 的读数面：打印旧纪元封存到哪（可复算、可回滚）。"""
    _source, target, _got = make_inherited(tmp_path)
    code = cli.main(["--root", str(target), "init", "--force"])
    out = capsys.readouterr().out
    assert code == 0, out
    archives = _archives(target)
    assert len(archives) == 1
    assert "旧纪元已封存" in out, out
    assert archives[0].name in out, out
