# -*- coding: utf-8 -*-
"""判据（决策 11）：继承基线锚点可校验、可重放；旧工作区护栏 + 一次性补录。

正控：继承写入的事件保留 + 同批 `inherit_baseline` 锚点 ⇒ `rebuild` 行与 counters（含
手稿族 / `formal`）逐键还原；锚点 counters 是手稿族 / `formal` 等"事件里没有的号段"的真源。
负控：日志缺一条继承 upsert / 锚点 counters 与重放矛盾 / 锚点版本不符 ⇒ fail-closed、
快照一个字节不动；旧继承工作区（有 ledger、无锚点、快照不能由日志复现）⇒ 拒重建；
补录干跑不写盘、真写后 rebuild 通过。
"""
from __future__ import annotations

import json
import pathlib

import pytest

from agentflow import cli
from agentflow import inherit as INH
from agentflow import inheritbaseline as IB
from agentflow import schema as S
from agentflow.store import (INHERIT_BASELINE_OP, INHERIT_LEDGER_NAME, Store,
                             StoreError)
from inherit_signs import make_concept_row

from inherit_baseline_fixtures import (counters, make_inherited, make_source,
                                       table_bytes)

INHERIT_TABLES = ("statements", "literature", "relations", "experiments", "dependencies")


def _events(root: pathlib.Path) -> list[dict]:
    return Store(root).read_events()


def _row_signature(rows: list[dict]) -> dict[str, tuple]:
    """比较行时取稳定字段（rebuild 的规范化会补默认值：别名、引文格等）。"""
    out = {}
    for row in rows:
        key = str(row.get("stmt_id") or row.get("lit_id") or row.get("relation_id")
                  or row.get("experiment_id") or row.get("dep_id") or "")
        out[key] = (row.get("label"), row.get("statement_text"), row.get("status"),
                    json.dumps(row.get("manuscripts"), ensure_ascii=False, sort_keys=True))
    return out


# ====================================================================== 正控
def test_rebuild_restores_inherited_rows_and_all_counters(tmp_path):
    """继承后 rebuild：5 张表行在、counters 逐键相等（尤其 `manuscript` 这种不在事件里的号段）。"""
    _source, target, _got = make_inherited(tmp_path)
    store = Store(target)
    before = {table: _row_signature(store.rows(table)) for table in INHERIT_TABLES}
    counters_before = counters(target)
    assert counters_before.get("manuscript", 0) > 0, counters_before
    events = _events(target)
    anchors = [e for e in events if e.get("op") == INHERIT_BASELINE_OP]
    assert len(anchors) == 1, [e.get("op") for e in events[-4:]]
    assert anchors[0].get("counters") == counters_before, (
        anchors[0].get("counters"), counters_before)

    out = Store(target).rebuild(backup=False)
    assert out["baselines_applied"] == 1, out
    assert [b["seq"] for b in out["baselines"]] == [anchors[0]["seq"]]
    assert out["unknown_ops"] == []
    assert out["skipped"] == 0 and out["skipped_by_reason"] == {}
    assert out["batches_incomplete"] == 0
    assert out["snapshot_rows_not_in_log"] == 0 and out["snapshot_ahead"] == {}
    after = {table: _row_signature(Store(target).rows(table)) for table in INHERIT_TABLES}
    assert after == before, "重建后的 5 张继承表行与继承落盘时不一致"
    assert counters(target) == counters_before, (counters(target), counters_before)
    # 幂等：再 rebuild 一次，行 / counters 不变
    out2 = Store(target).rebuild(backup=False)
    assert out2["baselines_applied"] == 1
    assert {t: _row_signature(Store(target).rows(t)) for t in INHERIT_TABLES} == before
    assert counters(target) == counters_before


def test_two_source_append_stays_replayable(tmp_path):
    """多源追加（同一目标两次继承）后 rebuild：两批事件都在，只认各自锚点、行不丢。"""
    s1 = make_source(tmp_path / "S1", with_files=False)
    s2 = make_source(tmp_path / "S2", with_files=False)
    target = tmp_path / "T"
    assert INH.inherit_workspace(s1, target).get("checked")
    assert INH.inherit_workspace(s2, target).get("checked")
    ids = sorted(row["stmt_id"] for row in Store(target).rows("statements"))
    before = counters(target)
    anchors = [e for e in _events(target) if e.get("op") == INHERIT_BASELINE_OP]
    assert len(anchors) == 2, len(anchors)
    out = Store(target).rebuild(backup=False)
    assert out["baselines_applied"] == 2, out
    assert sorted(row["stmt_id"] for row in Store(target).rows("statements")) == ids
    assert len(ids) == 2
    assert counters(target) == before
    assert out["unknown_ops"] == []


def test_anchor_counters_are_authoritative_for_manuscript_and_formal(tmp_path):
    """纯日志夹具：锚点 counters 里的 `manuscript` / `formal` 是重放折不出来的，必须以锚点为准。"""
    root = tmp_path / "ws"
    Store(root).init()
    row = make_concept_row("000004", label="锚点行", full="行内容。")
    anchor = {
        "seq": 2, "op": INHERIT_BASELINE_OP, "schema_version": S.SCHEMA_VERSION,
        "source": "src-x", "ledger": f"data/{INHERIT_LEDGER_NAME}",
        "tables": {table: (["000004"] if table == "statements" else [])
                   for table in INHERIT_TABLES},
        "rows": {table: (1 if table == "statements" else 0) for table in INHERIT_TABLES},
        "counters": {"stmt": 5, "manuscript": 7, "formal": 3},
        "actor": "test", "note": "anchor",
    }
    lines = [
        {"seq": 1, "op": "upsert", "table": "statements", "row": row,
         "actor": "test", "note": "seed"},
        anchor,
    ]
    (root / "data" / "events.jsonl").write_text(
        "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in lines), encoding="utf-8")
    out = Store(root).rebuild(backup=False)
    assert out["baselines_applied"] == 1
    assert out["counters"] == {"stmt": 5, "manuscript": 7, "formal": 3}, out["counters"]
    assert counters(root) == {"stmt": 5, "manuscript": 7, "formal": 3}
    assert [r["stmt_id"] for r in Store(root).rows("statements")] == ["000004"]


def test_events_after_the_anchor_replay_normally(tmp_path):
    """锚点是"那一刻的基线"，不是终态：锚点之后的删行（R-57 delete 事件）照常重放，不会失配。"""
    _source, target, _got = make_inherited(tmp_path)
    with Store(target).tx("statements", actor="test", note="delete-after-anchor") as tx:
        tx.delete("statements", "000001")
    out = Store(target).rebuild(backup=False)
    assert out["baselines_applied"] == 1
    assert out["deletes_replayed"] == 1
    assert out["skipped"] == 0 and out["snapshot_rows_not_in_log"] == 0
    assert [r["stmt_id"] for r in Store(target).rows("statements")] == ["000000"]


# ====================================================================== 负控 / 反真空
def test_missing_inherited_event_fails_closed_and_snapshot_is_untouched(tmp_path):
    """删掉日志里一条继承 upsert：rebuild 必须拒（不拿残缺日志覆盖快照），快照逐字节不变。"""
    _source, target, _got = make_inherited(tmp_path)
    lines = (target / "data" / "events.jsonl").read_text(encoding="utf-8").splitlines()
    kept, dropped = [], False
    for line in lines:
        event = json.loads(line)
        if (not dropped and event.get("op") == "upsert"
                and event.get("table") == "statements"):
            dropped = True
            continue
        kept.append(line)
    assert dropped
    (target / "data" / "events.jsonl").write_text("\n".join(kept) + "\n", encoding="utf-8")
    before = table_bytes(target)
    with pytest.raises(StoreError) as excinfo:
        Store(target).rebuild(backup=False)
    message = str(excinfo.value)
    assert "inherit_baseline" in message and "拒绝重建" in message, message[:300]
    assert "缺 1 个" in message, message[:300]
    assert table_bytes(target) == before, "fail-closed 之后快照/计数器必须一个字节都没动"


def test_anchor_counters_below_the_replayed_values_fails_closed(tmp_path):
    """锚点 counters 小于重放折出的值 ⇒ 锚点与日志矛盾 ⇒ 拒，不猜谁对。"""
    root = tmp_path / "ws"
    Store(root).init()
    row = make_concept_row("000004", label="锚点行", full="行内容。")
    lines = [
        {"seq": 1, "op": "upsert", "table": "statements", "row": row,
         "actor": "test", "note": "seed"},
        {"seq": 2, "op": "upsert", "table": "counters",
         "row": {"kind": "stmt", "allocated": "000004"}, "actor": "test", "note": "alloc"},
        {"seq": 3, "op": INHERIT_BASELINE_OP, "schema_version": S.SCHEMA_VERSION,
         "source": "src-x", "ledger": f"data/{INHERIT_LEDGER_NAME}",
         "tables": {table: (["000004"] if table == "statements" else [])
                    for table in INHERIT_TABLES},
         "rows": {table: (1 if table == "statements" else 0)
                  for table in INHERIT_TABLES},
         "counters": {"stmt": 1}, "actor": "test", "note": "anchor"},
    ]
    (root / "data" / "events.jsonl").write_text(
        "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in lines), encoding="utf-8")
    before = table_bytes(root)
    with pytest.raises(StoreError) as excinfo:
        Store(root).rebuild(backup=False)
    assert "与重放事件矛盾" in str(excinfo.value), str(excinfo.value)[:300]
    assert table_bytes(root) == before


def test_anchor_version_mismatch_fails_closed(tmp_path):
    """锚点带旧版 schema_version：键集是按旧表结构记的 ⇒ 拒（不按当前结构静默比对）。"""
    _source, target, _got = make_inherited(tmp_path)
    lines = (target / "data" / "events.jsonl").read_text(encoding="utf-8").splitlines()
    patched = []
    for line in lines:
        event = json.loads(line)
        if event.get("op") == INHERIT_BASELINE_OP:
            event["schema_version"] = S.SCHEMA_VERSION - 1
        patched.append(json.dumps(event, ensure_ascii=False))
    (target / "data" / "events.jsonl").write_text("\n".join(patched) + "\n", encoding="utf-8")
    before = table_bytes(target)
    with pytest.raises(StoreError) as excinfo:
        Store(target).rebuild(backup=False)
    assert "inherit_baseline" in str(excinfo.value), str(excinfo.value)[:300]
    assert table_bytes(target) == before


# ====================================================================== 旧工作区：护栏 + 补录
def test_legacy_inherited_workspace_refused_then_backfill_makes_rebuild_work(tmp_path):
    """旧版继承（events 截空、无锚点）：rebuild 受控拒；补录干跑不写；--apply 后 rebuild 通过。"""
    _source, target, _got = make_inherited(tmp_path)
    snapshot_rows = {r["stmt_id"]: r for r in Store(target).rows("statements")}
    counters_before = counters(target)
    (target / "data" / "events.jsonl").write_text("", encoding="utf-8")
    before = table_bytes(target)
    with pytest.raises(StoreError) as excinfo:
        Store(target).rebuild(backup=False)
    message = str(excinfo.value)
    assert "inherit_baseline" in message and "拒绝重建" in message, message[:300]
    assert "backfill-inherit-baseline" in message
    assert table_bytes(target) == before, "护栏拒重建时快照必须原样"

    dry = IB.backfill_inherit_baseline(target, apply=False)
    assert dry["checked"] and dry["state"] == "dry_run", dry
    assert dry["simulation"]["ok"] is True, dry["simulation"]
    assert dry["tables"]["statements"]["upsert"] == len(snapshot_rows)
    assert dry["tables"]["statements"]["delete"] == 0
    assert (target / "data" / "events.jsonl").stat().st_size == 0, "干跑写了 events"
    assert table_bytes(target) == before, "干跑动了表/counters"

    applied = IB.backfill_inherit_baseline(target, apply=True)
    assert applied["checked"] and applied["state"] == "applied", applied
    assert applied["events_appended"] == len(snapshot_rows) + 1  # 每行一条 upsert + 锚点
    assert applied["anchor_seq"] is not None
    assert table_bytes(target) == before, "补录只该追事件，不该动表/counters"

    out = Store(target).rebuild(backup=False)
    assert out["baselines_applied"] == 1, out
    assert sorted(r["stmt_id"] for r in Store(target).rows("statements")) == sorted(snapshot_rows)
    assert counters(target) == counters_before
    assert out["skipped"] == 0 and out["unknown_ops"] == []

    again = IB.backfill_inherit_baseline(target, apply=True)
    assert again["checked"] and again["state"] == "not_needed", again


def test_repair_deletes_log_keys_that_are_not_in_the_snapshot(tmp_path):
    """日志里有、快照里没有的键：补录必须写 delete 事件，否则 rebuild 会把已删的行复活。"""
    _source, target, _got = make_inherited(tmp_path)
    events = [json.loads(ln) for ln in
              (target / "data" / "events.jsonl").read_text(encoding="utf-8").splitlines()
              if ln.strip()]
    # 模拟旧工作区：去掉锚点（保留行/counters 事件）
    kept = [e for e in events if e.get("op") != INHERIT_BASELINE_OP]
    (target / "data" / "events.jsonl").write_text(
        "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in kept), encoding="utf-8")
    rows = Store(target).rows("statements")
    assert len(rows) == 2
    kept_ids = [r["stmt_id"] for r in rows]
    dumped_out = kept_ids[1]
    # 快照只留一行（旧的、被"删掉"的那一行仍在日志里）
    (target / "data" / "statements.json").write_text(
        json.dumps({"schema_version": S.SCHEMA_VERSION, "rows": rows[:1]},
                   ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
    before = table_bytes(target)
    dry = IB.backfill_inherit_baseline(target, apply=False)
    assert dry["checked"] and dry["state"] == "dry_run", dry
    assert dry["tables"]["statements"]["delete"] == 1, dry["tables"]
    assert dry["tables"]["statements"]["snapshot"] == 1
    assert table_bytes(target) == before
    applied = IB.backfill_inherit_baseline(target, apply=True)
    assert applied["checked"] and applied["state"] == "applied", applied
    events_after = _events(target)
    deletes = [e for e in events_after
               if e.get("op") == "delete" and e.get("table") == "statements"]
    assert [e.get("key") for e in deletes] == [dumped_out], deletes
    out = Store(target).rebuild(backup=False)
    assert out["baselines_applied"] == 1
    assert [r["stmt_id"] for r in Store(target).rows("statements")] == [kept_ids[0]]


def test_repair_cli_dry_run_then_apply(tmp_path, capsys):
    """CLI 正路：`repair --backfill-inherit-baseline` 缺省干跑，`--apply` 才追写；`--json` 给读数。"""
    _source, target, _got = make_inherited(tmp_path)
    (target / "data" / "events.jsonl").write_text("", encoding="utf-8")
    code = cli.main(["--root", str(target), "repair", "--backfill-inherit-baseline"])
    out = capsys.readouterr().out
    assert code == 0, out
    assert "dry_run" in out and "backfill-inherit-baseline" in out, out
    assert (target / "data" / "events.jsonl").stat().st_size == 0

    code = cli.main(["--root", str(target), "repair", "--backfill-inherit-baseline",
                     "--json"])
    text = capsys.readouterr().out
    assert code == 0
    payload = json.loads(text)
    assert payload["state"] == "dry_run" and payload["checked"] is True
    assert payload["simulation"]["ok"] is True

    code = cli.main(["--root", str(target), "repair", "--backfill-inherit-baseline",
                     "--apply"])
    out = capsys.readouterr().out
    assert code == 0 and "applied" in out, out
    assert Store(target).rebuild(backup=False)["baselines_applied"] == 1
    assert len(Store(target).rows("statements")) == 2

    # 非继承工作区（没有 inherit-ledger）：受控失败，退出码 2
    other = tmp_path / "plain"
    Store(other).init()
    code = cli.main(["--root", str(other), "repair", "--backfill-inherit-baseline"])
    assert code == 2
    assert "inherit-ledger" in capsys.readouterr().out


def test_legacy_append_is_refused_until_baseline_is_backfilled(tmp_path):
    """旧工作区（无锚点）上直接追加继承：领号/写盘之前受控拒，指路先补录。"""
    source1 = make_source(tmp_path / "S1", with_files=False)
    source2 = make_source(tmp_path / "S2", with_files=False)
    target = tmp_path / "T"
    assert INH.inherit_workspace(source1, target).get("checked")
    # 模拟旧版：events 截空（行还在快照里、台账还在）
    (target / "data" / "events.jsonl").write_text("", encoding="utf-8")
    before_rows = Store(target).rows("statements")
    got = INH.inherit_workspace(source2, target)
    assert got["checked"] is False, got
    assert any("target_needs_baseline_backfill" in p for p in got.get("problems") or []), got
    assert Store(target).rows("statements") == before_rows, "受控拒必须在写盘之前"
    # 补录后可追加
    assert IB.backfill_inherit_baseline(target, apply=True)["checked"]
    got2 = INH.inherit_workspace(source2, target)
    assert got2["checked"], got2.get("problems")
    ids = sorted(r["stmt_id"] for r in Store(target).rows("statements"))
    assert len(ids) == 2
    out = Store(target).rebuild(backup=False)
    assert out["baselines_applied"] == 2
    assert sorted(r["stmt_id"] for r in Store(target).rows("statements")) == ids


def test_inherit_into_a_v1_concept_log_target_is_refused_before_writing(tmp_path):
    """反真空（v1 日志边界）：旧日志里还有 `concepts` 事件时，新锚点在折叠前永远对不上 ⇒ 先拒。"""
    root = tmp_path / "legacy-v1"
    Store(root).init()
    v1_row = {
        "concept_id": "0000", "name": "旧概念", "definition": "旧概念定义",
        "related_concepts": [], "normalized_name": "旧概念", "aliases": [],
        "definition_source_lit_id": None,
        "created_at": "2026-01-01T00:00:00+00:00",
        "updated_at": "2026-01-01T00:00:00+00:00",
    }
    (root / "data" / "events.jsonl").write_text(
        json.dumps({"op": "upsert", "table": "concepts", "row": v1_row},
                   ensure_ascii=False) + "\n", encoding="utf-8")
    source = make_source(tmp_path / "S", with_files=False)
    got = INH.inherit_workspace(source, root)
    assert got["checked"] is False, got
    assert any("target_has_legacy_concept_events" in p
               for p in got.get("problems") or []), got
    assert Store(root).rows("statements") == [], "受控拒必须在写盘之前"
    assert not (root / "data" / INHERIT_LEDGER_NAME).exists()
    assert not [e for e in Store(root).read_events()
                if e.get("op") == INHERIT_BASELINE_OP]


# ====================================================================== 归档目录命名（决策 12 的配套）
def test_reset_archive_paths_are_registered_in_naming():
    """`data/archive/reset/<ts>-<pid>/...` 必须被 wellformed 命名规则认（否则清空即产生 naming error）。"""
    from agentflow.wellformed import naming as NAM

    good = [
        ("data/archive/reset", True),
        ("data/archive/reset/20261216-203000-12345", True),
        ("data/archive/reset/20261216-203000-12345-2", True),
        ("data/archive/reset/20261216-203000-12345/events.jsonl", False),
        ("data/archive/reset/20261216-203000-12345/counters.json", False),
        ("data/archive/reset/20261216-203000-12345/inherit-ledger.json", False),
        ("data/archive/reset/20261216-203000-12345/rotation.json", False),
        ("data/archive/reset/20261216-203000-12345/tables", True),
        ("data/archive/reset/20261216-203000-12345/tables/statements.json", False),
    ]
    for rel, is_dir in good:
        verdict = NAM.naming_of(rel, is_dir=is_dir)
        assert verdict.clean, (rel, verdict.code, verdict.why)
    for rel in ("data/archive/reset/20261216-203000-12345/other.txt",
                "data/archive/reset/nope/events.jsonl"):
        assert not NAM.naming_of(rel, is_dir=False).clean, rel
    # 既有 lit_candidates 归档仍认
    assert NAM.naming_of("data/archive/lit_candidates/archive-r-000001.jsonl").clean
