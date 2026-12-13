# -*- coding: utf-8 -*-
"""经验继承判据 ⑥：档位（非平凡度）读数跟着命题一起继承。

## 现场（2026-12-10 真机 `my-research-1 → my-research-2`）

档位住在 `out/secretary/nontriviality.jsonl`（`secretary_ledger.nontriviality_path`），
按 `stmt_id` 关联命题。它既不是表（`S.TABLES` 里没有），也不是任何表的路径格
（`PATH_CELLS` 七个格都不指它）⇒ 继承原先的两条通道都走不到它：源里 75 条继承命题
条条有档位行，目标一行都没有。读数上：11 条已判的档位静默归零、61 条概念行的
「不适用」被压成「未判」（目标 `counts` = `T0..T4` 只剩 1 条 / `unjudged` 74 条）。

## 本文件判什么

| 条 | 判据 |
|---|---|
| a | 搬：源里每条继承命题的档位行都到目标，`stmt_id` 按新号重写（本夹具三条全换号） |
| b | 读得出来：按号取回 `tri="computed"` + 原档位；不是靠 `statement_sha256` 回退那条路 |
| c | 版本闸 `checked`：`judged_deps_sha` 必须按目标盘重算，否则 `needs_rejudge` ⇒ 档位不沿用 |
| d | 概念行的 `applicable:false` 也搬 ⇒ 读成 `not_applicable`（不是 `unjudged`） |
| e | 读数三态：源里没有这份台账 ⇒ `tri="absent"`（不是「搬了 0 行」） |
| f | 反真空两端：摘掉搬运 ⇒ a/b 红；指纹照抄不重算 ⇒ c 红 |
| g | 幂等 + 不覆盖：二次继承不重复追加；目标自己重判过的那一行仍是最后一行 |
"""
from __future__ import annotations

import json
import pathlib
import shutil

import pytest

from agentflow import inherit as INH
from agentflow import inherit_land as LAND
from agentflow import schema as S
from agentflow import secretary as SEC
from agentflow import statementbody as SB
from agentflow import vsigns as VS
from agentflow.secretary_tier_ledger import (append_nontriviality, deps_sha256,
                                            _judged_body_sha)
from agentflow.store import Store
from inherit_signs import make_concept_row, make_signed_row

CONCEPT_ID = "000001"
LOW_ID = "000002"        # 真签定理：档位 T1，依赖概念行
HIGH_ID = "000009"       # 真签定理：档位 T3，依赖 LOW_ID
LOW_BODY = "夹具正文：000002。\n"
HIGH_BODY = "夹具正文：000009。\n"
LOW_FULL = "夹具定理：对任意实数 x，x + 0 = x。"
HIGH_FULL = "夹具定理：对任意实数 x、y，x + y = y + x。"
CONCEPT_FULL = "0 是实数加法的单位元。"
TIER = {LOW_ID: 1, HIGH_ID: 3}
FULL = {LOW_ID: LOW_FULL, HIGH_ID: HIGH_FULL}


def _dump(root: pathlib.Path, table: str, rows: list[dict]) -> None:
    (root / "data").mkdir(parents=True, exist_ok=True)
    (root / "data" / f"{table}.json").write_text(
        json.dumps({"schema_version": S.SCHEMA_VERSION, "rows": rows},
                   ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")


def _dep(dep_id: str, used: str, source: str) -> dict:
    return {"dep_id": dep_id, "used_by": used, "kind": "definition",
            "label": f"夹具依赖 {dep_id}", "quote": f"夹具依赖 {dep_id}",
            "status": "closed", "status_reason": "",
            "source_stmt_id": source, "source_lit_id": None,
            "source_experiment_id": None, "source_doc_id": None,
            "source_claim_id": None,
            "page_range": {"start": None, "end": None, "label": ""},
            "created_at": "2026-01-01T00:00:00+08:00", "created_by": "secretary-B"}


def _lit(lit_id: str = "000001") -> dict:
    return {"lit_id": lit_id, "title": "夹具文献", "type": "M", "summary": "",
            "path": f"{lit_id}/paper.pdf", "processed": True,
            "source_request_ids": [], "dedup_key": "doi:10.0000/fixture",
            "doi": "10.0000/fixture", "year": 2026, "authors": ["夹具"],
            "venue": "", "language": None, "added_at": "2026-01-01T00:00:00+08:00",
            "download": {"status": "ok", "http_status": 200, "bytes": 1,
                         "sha256": "0" * 64, "error": ""},
            "pages": "", "matched": "", "claimed_by": None, "lease_until": None,
            "mine_attempts": 0, "last_mine_error": None, "_keys": []}


def _workspace(root: pathlib.Path) -> pathlib.Path:
    if root.exists():
        shutil.rmtree(root)
    Store(root).init()
    (root / "data/events.jsonl").write_text("", encoding="utf-8")
    (root / "ARTIFACTS.jsonl").write_text("", encoding="utf-8", newline="\n")
    return root


def _source(root: pathlib.Path, *, with_tiers: bool = True) -> pathlib.Path:
    """源：一条概念行 + 两条真签定理（号是 000002 / 000009 ⇒ 继承后必然换号）。"""
    _workspace(root)
    low = make_signed_row(root, stmt_id=LOW_ID, ms_id="000001", kind="theorem",
                          label="夹具低档定理", statement_text=LOW_FULL, body=LOW_BODY)
    low["derived_from"] = [CONCEPT_ID]
    high = make_signed_row(root, stmt_id=HIGH_ID, ms_id="000002", kind="theorem",
                           label="夹具高档定理", statement_text=HIGH_FULL, body=HIGH_BODY)
    high["derived_from"] = [LOW_ID]
    concept = make_concept_row(CONCEPT_ID, label="夹具概念：加法单位元",
                               full=CONCEPT_FULL)
    (root / "library/000001").mkdir(parents=True, exist_ok=True)
    (root / "library/000001/paper.pdf").write_bytes(b"%PDF-1.4 fixture\n")
    deps = [_dep("000000", f"stmt:{LOW_ID}", CONCEPT_ID),
            _dep("000001", f"stmt:{HIGH_ID}", LOW_ID)]
    for table, data in (("statements", [concept, low, high]), ("dependencies", deps),
                        ("literature", [_lit()]), ("relations", []), ("experiments", []),
                        ("documents", []), ("analysis_reports", [])):
        _dump(root, table, data)
    if with_tiers:
        _write_tiers(root)
    return root


def _src_deps_sha(root: pathlib.Path, stmt_id: str) -> str:
    """源侧「研判那一刻」的依赖指纹（夹具用它写行，与 B 的写口同一个公式）。"""
    rows = json.loads((root / "data/dependencies.json").read_text(encoding="utf-8"))["rows"]
    stmts = json.loads((root / "data/statements.json").read_text(encoding="utf-8"))["rows"]
    one = next(r for r in stmts if r["stmt_id"] == stmt_id)
    return deps_sha256(derived_from=one.get("derived_from"), dependency_rows=rows,
                       stmt_id=stmt_id)


def _proof_body(root: pathlib.Path, stmt_id: str) -> str:
    """这一条稿的证明正文（与产品的读法同一处：`vsigns.manuscript_proof_body`）。"""
    stmts = json.loads((root / "data/statements.json").read_text(encoding="utf-8"))["rows"]
    one = next(r for r in stmts if r["stmt_id"] == stmt_id)
    rel = str((one.get("manuscripts") or {}).get("1") or "")
    return VS.manuscript_proof_body((root / rel).read_text(encoding="utf-8"))


def _write_tiers(root: pathlib.Path) -> None:
    """三条档位行：概念行「不适用」+ 两条真档位（依赖指纹按源盘现算）。"""
    append_nontriviality(root, statement_full=CONCEPT_FULL, level=None,
                         stmt_id=CONCEPT_ID, path_group=0, applicable=False,
                         basis="夹具：概念行没有证明正文", role="B",
                         judged_body_sha256=_judged_body_sha(CONCEPT_FULL))
    for stmt_id in (LOW_ID, HIGH_ID):
        append_nontriviality(root, statement_full=FULL[stmt_id],
                             level=TIER[stmt_id], stmt_id=stmt_id, path_group=1,
                             basis=f"夹具：T{TIER[stmt_id]}", role="B",
                             effort={"score": TIER[stmt_id]},
                             judged_body_sha256=_judged_body_sha(
                                 FULL[stmt_id], _proof_body(root, stmt_id)),
                             judged_deps_sha=_src_deps_sha(root, stmt_id),
                             landed_body_sha256=_judged_body_sha(FULL[stmt_id]))


def _rows(path: pathlib.Path) -> list[dict]:
    if not path.is_file():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def _ledger(root: pathlib.Path) -> list[dict]:
    return _rows(root / LAND.TIER_LEDGER_REL)


def _target_deps_sha(root: pathlib.Path, stmt_id: str) -> str:
    rows = json.loads((root / "data/dependencies.json").read_text(encoding="utf-8"))["rows"]
    stmts = json.loads((root / "data/statements.json").read_text(encoding="utf-8"))["rows"]
    one = next(r for r in stmts if r["stmt_id"] == stmt_id)
    return deps_sha256(derived_from=one.get("derived_from"), dependency_rows=rows,
                       stmt_id=stmt_id)


def _tier_of(root: pathlib.Path, stmt_id: str, *, with_proof: bool = False) -> dict:
    """按号取档位（与收工读数同一个读口）。

    `with_proof=False` 时只核依赖那一根轴（`proofs_by_path` 不给 ⇒ 正文那一根读成
    "没核过"，档位照旧沿用）；给 `True` 时按目标盘上那份稿的证明正文核正文轴。
    """
    stmts = json.loads((root / "data/statements.json").read_text(encoding="utf-8"))["rows"]
    one = next(r for r in stmts if r["stmt_id"] == stmt_id)
    body = SB.body_of(one)
    proofs = None
    if with_proof:
        rel = str((one.get("manuscripts") or {}).get("1") or "")
        proofs = {1: VS.manuscript_proof_body((root / rel).read_text(encoding="utf-8"))}
    return SEC.nontriviality_of(root, body, stmt_id=stmt_id, path_groups=[1],
                                proofs_by_path=proofs,
                                current_deps_sha=_target_deps_sha(root, stmt_id))


@pytest.fixture()
def inherited(tmp_path):
    source = _source(tmp_path / "src")
    target = tmp_path / "dst"
    got = INH.inherit_workspace(source, target)
    assert got["checked"], got["problems"]
    return source, target, got


def _new_id(got: dict, old: str) -> str:
    return str(((got.get("plan") or {}).get("by_table") or {})["statements"][old])


def test_a_rows_are_carried_and_renumbered(inherited):
    """a：三条行都到目标，且 `stmt_id` 全是目标新号（源号一条都不留）。"""
    _src, target, got = inherited
    mapping = ((got.get("plan") or {}).get("by_table") or {})["statements"]
    assert mapping[LOW_ID] != LOW_ID and mapping[HIGH_ID] != HIGH_ID, mapping
    rows = _ledger(target)
    assert len(rows) == 3, rows
    assert {r["stmt_id"] for r in rows} == set(mapping.values()), rows
    # 逐行核"号被换了"：行上记的来源号经映射后必须等于它现在挂的号。
    # （不能拿"目标号集合与源号集合不相交"来判：两边都是 6 位十进制，号段会撞。）
    for row in rows:
        origin = str((row.get("inherited_from") or {}).get("stmt_id") or "")
        assert origin in mapping, row
        assert row["stmt_id"] == str(mapping[origin]), row
    tier = (got.get("readings") or {}).get("nontriviality") or {}
    assert tier.get("tri") == "present" and tier.get("written") == 3, tier
    assert tier.get("source_rows") == 3 and tier.get("inherited") == 3, tier
    assert tier.get("by_state") == {"deps_renumbered": 2,
                                    "no_deps_fingerprint": 1}, tier


def test_b_the_tier_is_readable_by_the_new_number(inherited):
    """b：按号取回原档位（不是靠 sha256 回退那条路）。"""
    _src, target, got = inherited
    for old, level in TIER.items():
        got_tier = _tier_of(target, _new_id(got, old))
        assert got_tier["tri"] == "computed", (old, got_tier)
        assert got_tier["level"] == level, (old, got_tier)
        assert got_tier["matched_by"] == "stmt_id", (old, got_tier)


def test_c_the_deps_fingerprint_is_recomputed_for_the_new_numbers(inherited):
    """c：依赖指纹按目标盘重算 ⇒ 版本闸 `checked`（照抄源指纹会落 `needs_rejudge`）。"""
    _src, target, got = inherited
    for old in TIER:
        new = _new_id(got, old)
        one = _tier_of(target, new, with_proof=True)
        assert one["version"] == "checked", (old, one)
        assert one["deps_state"] == "same", (old, one)
        assert one["level"] == TIER[old], (old, one)


def test_d_the_concept_row_stays_not_applicable(inherited):
    """d：概念行的 `applicable:false` 也搬 ⇒ `not_applicable`（不是「未判」）。"""
    _src, target, got = inherited
    concept = _tier_of(target, _new_id(got, CONCEPT_ID))
    assert concept["tri"] == "not_applicable", concept
    assert concept["applicable"] is False, concept


def test_e_absent_source_is_not_zero_rows(tmp_path):
    """e：源里没有这份台账 ⇒ `tri="absent"`；「没有」不许写成「搬了 0 行」。"""
    source = _source(tmp_path / "src", with_tiers=False)
    assert not (source / LAND.TIER_LEDGER_REL).exists()
    got = INH.inherit_workspace(source, tmp_path / "dst")
    assert got["checked"], got["problems"]
    tier = (got.get("readings") or {}).get("nontriviality") or {}
    assert tier.get("tri") == "absent", tier
    assert tier.get("inherited") == 0 and tier.get("source_rows") == 0, tier
    assert _ledger(tmp_path / "dst") == []


def _inherit_with(tmp_path, monkeypatch, wrapper):
    """用一份包装过的搬运函数跑一次继承（反真空两条共用这一段）。"""
    real = LAND._tier_rows_for_inherit
    monkeypatch.setattr(LAND, "_tier_rows_for_inherit", wrapper(real))
    source = _source(tmp_path / "src")
    got = INH.inherit_workspace(source, tmp_path / "dst")
    assert got["checked"], got["problems"]
    return source, tmp_path / "dst", got


def test_f1_without_the_carry_the_tier_is_gone(tmp_path, monkeypatch):
    """反真空①：把搬运摘掉 ⇒ b/c/d 那三条会红（这里由 `unjudged` 当场证明）。"""
    def _drop(_real):
        def _fn(source, work, tables, rewritten, by_table):
            _rows, reading = _real(source, work, tables, rewritten, by_table)
            return [], dict(reading, inherited=0, written=0)
        return _fn

    _src, target, got = _inherit_with(tmp_path, monkeypatch, _drop)
    assert _ledger(target) == []
    tier = _tier_of(target, _new_id(got, HIGH_ID))
    assert tier["tri"] == "unknown" and tier["level"] is None, tier


def test_f2_copying_the_fingerprint_blocks_the_tier(tmp_path, monkeypatch):
    """反真空②：指纹照抄源值（不按新号重算）⇒ `needs_rejudge`，档位读不出来。"""
    def _copy_as_is(_real):
        def _fn(source, work, tables, rewritten, by_table):
            rows, reading = _real(source, work, tables, rewritten, by_table)
            old = {str(r.get("stmt_id") or ""): r for r in _ledger(source)}
            for row in rows:
                src_id = str((row.get("inherited_from") or {}).get("stmt_id") or "")
                row["judged_deps_sha"] = str((old.get(src_id) or {})
                                             .get("judged_deps_sha") or "")
            return rows, reading
        return _fn

    _src, target, got = _inherit_with(tmp_path, monkeypatch, _copy_as_is)
    for old in TIER:
        tier = _tier_of(target, _new_id(got, old))
        assert tier["version"] == "needs_rejudge", (old, tier)
        assert tier["level"] is None, (old, tier)


def test_g_idempotent_and_never_overwrites_the_targets_own_row(inherited):
    """g：二次继承不重复追加；目标自己重判过的那一行仍是最后一行（不被搬来的盖掉）。"""
    source, target, got = inherited
    low_new = _new_id(got, LOW_ID)
    before = _ledger(target)
    # 目标自己重判了一次（同一份材料 ⇒ 同一个键），档位不同：最后一行胜的规则该保住它
    mined = next(r for r in before
                 if r["stmt_id"] == low_new and int(r.get("path_group") or 0) == 1)
    mine = dict(mined)
    mine.update(nontriviality=0, label="T0", basis="夹具：目标自己重判成 T0")
    path = target / LAND.TIER_LEDGER_REL
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(mine, ensure_ascii=False, sort_keys=True) + "\n")
    again = INH.inherit_workspace(source, target)
    assert again["checked"], again["problems"]
    tier = (again.get("readings") or {}).get("nontriviality") or {}
    assert tier.get("written") == 0, tier
    assert tier.get("already_on_target") == 3, tier
    assert len(_ledger(target)) == len(before) + 1
    assert _tier_of(target, low_new)["level"] == 0
