# -*- coding: utf-8 -*-
"""core-infra：程序命名迁移 `programmigrate.migrate` 的回滚判据（正控 + 反真空）。

缺陷形态：旧实现先搬文件、再提交七张表、最后抬 formal 号源/写产物台账；中途异常
时 except 只把 `moved` 文件搬回 —— 表事务已经提交（表指新名、盘上只有旧名）、
`deleted_dup` 删除的旧文件不恢复、号源与产物台账也不恢复。这里把七张表事务放到
最后，任何一步失败都恢复到迁移前；同字节旧副本只在全部成功后删除。
"""
from __future__ import annotations

import hashlib
import json
import pathlib

import pytest

from agentflow import programmigrate as PM
from agentflow import schema as S
from agentflow.store import Store

PROBE = "print('probe')\n"


def _write(root: pathlib.Path, rel: str, body: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8", newline="\n")


def _legacy_workspace(root: pathlib.Path, *, duplicate_program: bool = False,
                      colliding_program: bool = False) -> tuple[Store, str, str, str, str]:
    st = Store(root)
    st.init()
    old_prog = "code/exp/e-ode-nonunique.py"
    new_prog = "code/exp/exp-000000.py"
    old_log = "out/exp-logs/000000.log"
    new_log = "out/exp-logs/exp-000000.log"
    _write(root, old_prog, PROBE)
    if duplicate_program:
        _write(root, new_prog, PROBE)
    if colliding_program:
        _write(root, new_prog, "different content\n")
    _write(root, old_log, "old log\n")
    sha = hashlib.sha256((root / old_prog).read_bytes()).hexdigest()
    row = S.Experiment(
        experiment_id=S.format_id(0), claim="旧命题", claim_key="old", method="numeric",
        result="supports", evidence_kind="cross_check", negation_kind="not_proved",
        code_path=old_prog, code_hash=sha[:16], artifact_paths=[old_log], exit_code=0,
        search_bound={"n": 16},
        created_at="2026-11-29T00:00:00+08:00", created_by="agent-E")
    with st.tx("experiments", actor="fixture", note="fixture") as tx:
        tx.upsert("experiments", row.to_dict(), note="fixture")
    (root / "data" / "counters.json").write_text(
        json.dumps({"schema_version": S.SCHEMA_VERSION,
                    "counters": {"experiment": 1, "stmt": 1}},
                   ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (root / "ARTIFACTS.jsonl").write_text(
        json.dumps({"path": old_log, "note": "old"}, ensure_ascii=False) + "\n",
        encoding="utf-8")
    return st, old_prog, new_prog, old_log, new_log


def _row_reading(st: Store) -> str:
    return json.dumps([dict(r) for r in st.rows("experiments")],
                      ensure_ascii=False, sort_keys=True, default=str)


def _broken_tx(self: Store, *args: object, **kwargs: object) -> object:
    raise RuntimeError("探针：表事务起不来")


def test_failure_at_the_last_table_stage_restores_everything(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "ws"
    st, old_prog, new_prog, old_log, new_log = _legacy_workspace(root)
    before_rows = _row_reading(st)
    before_counters = (root / "data" / "counters.json").read_bytes()
    before_artifacts = (root / "ARTIFACTS.jsonl").read_bytes()

    def mutate_counter(root_: pathlib.Path, files: object) -> None:
        (root_ / "data" / "counters.json").write_text(
            json.dumps({"schema_version": S.SCHEMA_VERSION,
                        "counters": {"formal": 9}}, ensure_ascii=False) + "\n",
            encoding="utf-8")

    monkeypatch.setattr(PM._PP, "raise_formal_counter", mutate_counter)

    monkeypatch.setattr(PM.Store, "tx", _broken_tx)
    got = PM.migrate(root, apply=True)
    assert got["checked"] is False, got
    assert "已恢复到迁移前" in " ".join(got["problems"]), got.get("problems")
    assert (root / old_prog).is_file() and not (root / new_prog).exists()
    assert (root / old_log).is_file() and not (root / new_log).exists()
    assert _row_reading(Store(root)) == before_rows
    assert (root / "data" / "counters.json").read_bytes() == before_counters
    assert (root / "ARTIFACTS.jsonl").read_bytes() == before_artifacts


def test_failure_in_the_counter_stage_rolls_back_the_moved_files(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "ws"
    st, old_prog, new_prog, old_log, new_log = _legacy_workspace(root)
    before_rows = _row_reading(st)
    before_counters = (root / "data" / "counters.json").read_bytes()

    def broken_counter(root_: pathlib.Path, files: object) -> None:
        (root_ / "data" / "counters.json").write_text("BROKEN\n", encoding="utf-8")
        raise OSError("探针：抬号失败")

    monkeypatch.setattr(PM._PP, "raise_formal_counter", broken_counter)
    got = PM.migrate(root, apply=True)
    assert got["checked"] is False, got
    assert (root / old_prog).is_file() and not (root / new_prog).exists()
    assert (root / old_log).is_file() and not (root / new_log).exists()
    assert _row_reading(Store(root)) == before_rows
    assert (root / "data" / "counters.json").read_bytes() == before_counters


def test_same_bytes_old_copy_is_kept_until_the_whole_migration_succeeds(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "ws"
    _st, old_prog, new_prog, old_log, new_log = _legacy_workspace(
        root, duplicate_program=True)
    real_tx = Store.tx
    monkeypatch.setattr(Store, "tx", _broken_tx)
    got = PM.migrate(root, apply=True)
    assert got["checked"] is False, got
    assert (root / old_prog).is_file() and (root / new_prog).is_file()
    assert (root / old_log).is_file() and not (root / new_log).exists()

    monkeypatch.setattr(Store, "tx", real_tx)
    got2 = PM.migrate(root, apply=True)
    assert got2["checked"] is True, got2
    assert not (root / old_prog).exists() and (root / new_prog).is_file()
    assert (root / new_log).is_file() and not (root / old_log).exists()
    row = [dict(r) for r in Store(root).rows("experiments")][0]
    assert row["code_path"] == new_prog, row


def test_a_colliding_destination_aborts_instead_of_rewriting_rows_to_a_missing_file(
        tmp_path: pathlib.Path) -> None:
    root = tmp_path / "ws"
    st, old_prog, new_prog, old_log, new_log = _legacy_workspace(
        root, colliding_program=True)
    before_rows = _row_reading(st)
    got = PM.migrate(root, apply=True)
    assert got["checked"] is False, got
    assert "文件落点冲突" in " ".join(got["problems"]), got.get("problems")
    assert _row_reading(Store(root)) == before_rows
    assert (root / old_prog).is_file()
    assert (root / new_prog).read_text(encoding="utf-8") == "different content\n"
    assert (root / old_log).is_file() and not (root / new_log).exists()


def test_without_the_snapshot_restore_counter_and_ledger_stay_mutated(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空：把快照恢复换成 no-op ⇒ 同一个失败场景必须留下被改过的号源/台账。"""
    root = tmp_path / "ws"
    _st, old_prog, new_prog, old_log, new_log = _legacy_workspace(root)
    before_counters = (root / "data" / "counters.json").read_bytes()
    before_artifacts = (root / "ARTIFACTS.jsonl").read_bytes()

    def mutate_counter(root_: pathlib.Path, files: object) -> None:
        (root_ / "data" / "counters.json").write_text(
            json.dumps({"schema_version": S.SCHEMA_VERSION,
                        "counters": {"formal": 9}}, ensure_ascii=False) + "\n",
            encoding="utf-8")

    monkeypatch.setattr(PM._PP, "raise_formal_counter", mutate_counter)
    monkeypatch.setattr(PM.Store, "tx", _broken_tx)
    monkeypatch.setattr(PM, "_restore_snapshot", lambda path, snapshot: None)
    got = PM.migrate(root, apply=True)
    assert got["checked"] is False, got
    assert (root / "data" / "counters.json").read_bytes() != before_counters
    assert (root / "ARTIFACTS.jsonl").read_bytes() != before_artifacts
    # 文件搬回那一半不依赖快照 helper，仍应回来
    assert (root / old_prog).is_file() and not (root / new_prog).exists()
