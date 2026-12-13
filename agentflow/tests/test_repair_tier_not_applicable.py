# -*- coding: utf-8 -*-
"""`repair --fix-tier-not-applicable`：存量概念行的「不适用」就地补写（2026-12-11）。

## 现场

概念 / 定义行（`secretary_decl.NOT_APPLICABLE_KINDS`）没有证明正文，档位这一格对它们
不成立（台账行 `applicable: false`）。这条「不适用」原先只有三条入口：登记时
（`not_applicable_nontriviality`）、判档前置（`judge_statement` 早退）与继承搬运
（`inherit_land`）—— 三条都只覆盖「新写进来的」与「继承来的」。改前就已经在盘上的
概念行没有任何产品入口补这一格，读侧只能把它们读成未判（`tri="unknown"`）。

## 判据

| # | 造什么 | 期望 |
|---|---|---|
| a | 缺概念行的盘 + 缺省那档 | 逐条列出候选、一个字节都不写（台账字节不变、没有快照、没有修复账） |
| b | 同一个盘跑 `--apply` | 补齐：缺行的追加一行、老行原地补格；每条概念行读成 `not_applicable`；已带 `applicable` 的行一个字节不动；定理行一行不补 |
| c | b 之后再跑一次 | `state=nothing_to_do`、0 改动（台账字节逐位相同） |
| d | 干净盘（概念行都已有 `applicable`） | `checked=True` + `state=nothing_to_do`（不是失败、也不是没查成） |
| e | CLI 形状 | `repair --fix-tier-not-applicable [--apply]` 接得上；`--apply --dry-run` 是用法错；`--stmt` 仍只属于 `--fix-claimed-ledger` |
| f | 反真空：把「只补缺行」改成「覆盖已有行」 | 已判过的那条概念行被改写、T2 被读成不适用 ⇒ b 那两条断言当场不成立 |
"""
from __future__ import annotations

import json
import pathlib

import pytest

from agentflow import cli
from agentflow import schema as S
from agentflow import secretary as SEC
from agentflow import tiernotapplicablerepair as TNR
from agentflow.secretary_tier_ledger import (append_nontriviality, _judged_body_sha,
                                            _statement_sha, deps_sha256)
from agentflow.store import Store

NEW_CONCEPT = "000001"
NEW_DEF = "000002"
OLD_CONCEPT = "000003"      # 已有 applicable: false 的行（不许被动）
LEGACY_CONCEPT = "000004"   # 改前的老行：有行、但没有 applicable 这一格
THEOREM = "000005"          # 定理行：不该补
JUDGED_CONCEPT = "000006"   # 已判过的一条概念行（applicable: true + T2，不许被动）
OLD_BASIS = "原有：这一条判过"
LEGACY_BASIS = "改前的老行"
JUDGED_BASIS = "原有：判过 T2 的那一行"
LEDGER = "out/secretary/nontriviality.jsonl"
REPAIR_LEDGER = "data/repair-tier-not-applicable.jsonl"
SNAPSHOT_DIR = "data/repairs/tier-not-applicable"


def _body(stmt_id: str) -> str:
    return f"夹具正文：{stmt_id}。"


def _statement(stmt_id: str, kind: str, *, derived_from: list[str] | None = None) -> dict:
    return {"stmt_id": stmt_id, "origin": "own_result", "kind": kind,
            "label": stmt_id, "statement_text": _body(stmt_id),
            "statement_full": _body(stmt_id), "proof_text": "",
            "status": "active", "manuscripts": None, "manuscript_id": None,
            "derived_from": list(derived_from or []),
            "created_at": "2026-01-01T00:00:00+08:00", "created_by": "agent-B-B1"}


def _dump(root: pathlib.Path, table: str, rows: list[dict]) -> None:
    (root / "data").mkdir(parents=True, exist_ok=True)
    (root / "data" / f"{table}.json").write_text(
        json.dumps({"schema_version": S.SCHEMA_VERSION, "rows": rows},
                   ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")


def _workspace(root: pathlib.Path, *, clean: bool = False) -> Store:
    """缺概念行的盘：两条要补（一行都没有 / 只有老行）、两条已有 applicable、一条定理。"""
    st = Store(root)
    st.init()
    (root / "data/events.jsonl").write_text("", encoding="utf-8")
    _dump(root, "statements", [
        _statement(NEW_CONCEPT, "concept"),
        _statement(NEW_DEF, "definition", derived_from=[NEW_CONCEPT]),
        _statement(OLD_CONCEPT, "concept"),
        _statement(LEGACY_CONCEPT, "concept"),
        _statement(THEOREM, "theorem", derived_from=[NEW_DEF]),
        _statement(JUDGED_CONCEPT, "concept"),
    ])
    _dump(root, "dependencies", [])
    append_nontriviality(root, statement_full=_body(OLD_CONCEPT), level=None,
                         basis=OLD_BASIS, role="B", stmt_id=OLD_CONCEPT,
                         applicable=False, path_group=0,
                         judged_body_sha256=_judged_body_sha(_body(OLD_CONCEPT)))
    append_nontriviality(root, statement_full=_body(JUDGED_CONCEPT), level=2,
                         basis=JUDGED_BASIS, role="B", stmt_id=JUDGED_CONCEPT,
                         path_group=1, applicable=True, effort={"score": 2},
                         judged_body_sha256=_judged_body_sha(_body(JUDGED_CONCEPT)))
    path = root / LEDGER
    if not clean:
        with open(path, "a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps({"at": "2026-01-01T00:00:00+08:00",
                                     "stmt_id": LEGACY_CONCEPT,
                                     "statement_sha256": _statement_sha(_body(LEGACY_CONCEPT)),
                                     "nontriviality": None, "label": "",
                                     "basis": LEGACY_BASIS}, ensure_ascii=False,
                                    sort_keys=True) + "\n")
    else:
        for sid in (NEW_CONCEPT, NEW_DEF, LEGACY_CONCEPT):
            append_nontriviality(root, statement_full=_body(sid), level=None,
                                 basis="已判", role="B", stmt_id=sid,
                                 applicable=False, path_group=0,
                                 judged_body_sha256=_judged_body_sha(_body(sid)))
    return st


def _ledger(root: pathlib.Path) -> list[dict]:
    path = root / LEDGER
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()]


def _lines(root: pathlib.Path) -> list[str]:
    path = root / LEDGER
    if not path.is_file():
        return []
    return [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _rows_for(root: pathlib.Path, stmt_id: str) -> list[dict]:
    return [r for r in _ledger(root) if str(r.get("stmt_id") or "") == stmt_id]


def _tier(root: pathlib.Path, stmt_id: str) -> dict:
    """与产品读侧同一个口（`nontriviality_of`，按号关联）。"""
    return SEC.nontriviality_of(root, _body(stmt_id), stmt_id=stmt_id)


# ------------------------------------------------------------------ a dry-run


def test_a_dry_run_lists_every_gap_and_writes_nothing(tmp_path: pathlib.Path) -> None:
    """a：缺省那档列出候选、一个字节都不写（不信返回值，信盘）。"""
    st = _workspace(tmp_path)
    before = (tmp_path / LEDGER).read_bytes()

    got = TNR.repair_tier_not_applicable(st.root, st, apply=False)

    assert got.get("checked") is True, got
    assert got.get("state") == "dry_run", got
    assert int(got.get("candidates") or 0) == 3, got
    assert int(got.get("would_write") or 0) == 3, got
    assert int(got.get("written") or 0) == 0, got
    assert int(got.get("model_calls") or 0) == 0, got
    counts = dict(got.get("counts") or {})
    assert counts.get("not_applicable") == 5, counts    # 五条概念 / 定义行
    assert counts.get("missing_row") == 2, counts       # 两条一行都没有
    assert counts.get("missing_key") == 1, counts       # 一条只有老行
    assert counts.get("already_recorded") == 2, counts  # 两条已有 applicable
    assert {one["stmt_id"] for one in got.get("items") or []} == {
        NEW_CONCEPT, NEW_DEF, LEGACY_CONCEPT}, got.get("items")
    assert {one["action"] for one in got.get("items") or []} == {"append", "fill"}
    assert (tmp_path / LEDGER).read_bytes() == before, "dry-run 改了档位台账"
    assert not (tmp_path / SNAPSHOT_DIR).exists(), "dry-run 落了快照"
    assert not (tmp_path / REPAIR_LEDGER).exists(), "dry-run 落了修复账"
    # 读侧这时还读成未判（正控的「改前」那一半）。
    assert _tier(tmp_path, NEW_CONCEPT)["tri"] == "unknown"
    assert _tier(tmp_path, JUDGED_CONCEPT)["tri"] == "computed"


# ------------------------------------------------------------------ b apply


def test_b_apply_fills_only_the_gaps_and_stays_readable(tmp_path: pathlib.Path) -> None:
    """b：缺行追加一行、老行原地补格；已带 applicable 的行一个字节不动；定理行不补。"""
    st = _workspace(tmp_path)
    rows_before = _ledger(tmp_path)
    lines_before = _lines(tmp_path)
    assert len(_rows_for(tmp_path, OLD_CONCEPT)) == 1
    assert _tier(tmp_path, JUDGED_CONCEPT)["level"] == 2

    got = TNR.repair_tier_not_applicable(st.root, st, apply=True)

    assert got.get("checked") is True, got
    assert got.get("state") == "applied", got
    assert int(got.get("written") or 0) == 3, got
    assert int(got.get("appended") or 0) == 2, got
    assert int(got.get("filled") or 0) == 1, got
    rows_after = _ledger(tmp_path)
    assert len(rows_after) == len(rows_before) + 2, (len(rows_before), len(rows_after))
    # 每条概念 / 定义行都读成「不适用」，且是按号命中的。
    for sid in (NEW_CONCEPT, NEW_DEF, LEGACY_CONCEPT):
        one = _tier(tmp_path, sid)
        assert one["tri"] == "not_applicable", (sid, one)
        assert one["applicable"] is False, (sid, one)
        assert one["matched_by"] == "stmt_id", (sid, one)
    # 已带 applicable 的行：一个字节都没动（逐行原文本对比，不信解析后的 dict）。
    lines_after = _lines(tmp_path)
    for line in lines_before:
        row = json.loads(line)
        if str(row.get("stmt_id") or "") in (OLD_CONCEPT, JUDGED_CONCEPT):
            assert line in lines_after, f"已带 applicable 的行被改写了：{row}"
    kept = _rows_for(tmp_path, OLD_CONCEPT)
    assert len(kept) == 1 and kept[0].get("basis") == OLD_BASIS, kept
    judged = _rows_for(tmp_path, JUDGED_CONCEPT)
    assert len(judged) == 1 and judged[0].get("applicable") is True, judged
    tier = _tier(tmp_path, JUDGED_CONCEPT)
    assert tier["tri"] == "computed" and tier["level"] == 2, tier
    # 老行：只有一行，补上 applicable: false；别的格（basis / at / sha）一位不改。
    legacy = _rows_for(tmp_path, LEGACY_CONCEPT)
    assert len(legacy) == 1, legacy
    assert legacy[0].get("applicable") is False, legacy
    assert legacy[0].get("basis") == LEGACY_BASIS, legacy
    assert legacy[0].get("at") == "2026-01-01T00:00:00+08:00", legacy
    assert legacy[0].get("statement_sha256") == _statement_sha(_body(LEGACY_CONCEPT))
    # 定理行一行不补（kind 过滤是承重的）。
    assert _rows_for(tmp_path, THEOREM) == [], _rows_for(tmp_path, THEOREM)
    assert _tier(tmp_path, THEOREM)["tri"] == "unknown"
    # 追加的那两行（与登记时那一支同一套：statement-scope、零档位、两枚指纹）。
    added = _rows_for(tmp_path, NEW_DEF)
    assert len(added) == 1, added
    one = added[0]
    assert one.get("applicable") is False and one.get("nontriviality") is None
    assert int(one.get("path_group") or 0) == 0 and one.get("scope") == "statement"
    assert one.get("judged_body_sha256") == _judged_body_sha(_body(NEW_DEF))
    assert one.get("judged_deps_sha") == deps_sha256(
        derived_from=[NEW_CONCEPT], dependency_rows=[], stmt_id=NEW_DEF)
    assert one.get("instance_code") == "" and str(one.get("instance_why") or ""), one
    # 快照 + 修复账。
    snap = dict(got.get("snapshot") or {})
    assert snap.get("present") is True and snap.get("sha256"), got
    assert (tmp_path / snap["snapshot"]).is_file(), snap
    assert str(got.get("ledger") or "") == REPAIR_LEDGER
    assert (tmp_path / REPAIR_LEDGER).is_file(), got
    assert {one.get("state") for one in got.get("items") or []} == {"written"}, got


# ------------------------------------------------------------------ c 幂等


def test_c_a_second_run_changes_nothing(tmp_path: pathlib.Path) -> None:
    """c：补完再跑一次 ⇒ nothing_to_do、台账字节逐位相同。"""
    st = _workspace(tmp_path)
    first = TNR.repair_tier_not_applicable(st.root, st, apply=True)
    assert first.get("state") == "applied", first
    before = (tmp_path / LEDGER).read_bytes()

    again = TNR.repair_tier_not_applicable(st.root, st, apply=True)

    assert again.get("checked") is True, again
    assert again.get("state") == "nothing_to_do", again
    assert int(again.get("written") or 0) == 0, again
    assert int(again.get("would_write") or 0) == 0, again
    assert (tmp_path / LEDGER).read_bytes() == before, "第二趟又写了台账"


# ------------------------------------------------------------------ d 没有可补的


def test_d_a_clean_workspace_reports_nothing_to_do(tmp_path: pathlib.Path) -> None:
    """d：概念行都已有 applicable ⇒ 如实报 nothing_to_do（不是失败），零写盘。"""
    st = _workspace(tmp_path, clean=True)
    before = (tmp_path / LEDGER).read_bytes()

    got = TNR.repair_tier_not_applicable(st.root, st, apply=True)

    assert got.get("checked") is True, got
    assert got.get("state") == "nothing_to_do", got
    assert int(got.get("would_write") or 0) == 0, got
    assert str(got.get("why") or ""), "nothing_to_do 必须带一句理由"
    assert (tmp_path / LEDGER).read_bytes() == before
    assert not (tmp_path / REPAIR_LEDGER).exists()
    lines = TNR.repair_tier_not_applicable_lines(got)
    assert "已写盘" not in lines[0], f"零写盘印成了已写盘：{lines[0]}"
    assert "没有可补的" in lines[0], lines[0]


# ------------------------------------------------------------------ e CLI


def test_e_the_cli_entry_lists_and_applies(tmp_path: pathlib.Path,
                                           capsys: pytest.CaptureFixture[str]) -> None:
    """e：`repair --fix-tier-not-applicable [--apply]` 接得上；互斥与 `--stmt` 照旧。"""
    st = _workspace(tmp_path)
    code = cli.main(["--root", str(st.root), "repair", "--fix-tier-not-applicable",
                     "--json"])
    printed = capsys.readouterr().out
    assert code == 0, printed
    payload = json.loads(printed)
    assert payload["state"] == "dry_run", payload
    assert payload["would_write"] == 3, payload

    code = cli.main(["--root", str(st.root), "repair", "--fix-tier-not-applicable",
                     "--apply", "--json"])
    printed = capsys.readouterr().out
    assert code == 0, printed
    assert json.loads(printed)["written"] == 3
    assert _tier(tmp_path, NEW_CONCEPT)["tri"] == "not_applicable"

    code = cli.main(["--root", str(st.root), "repair", "--fix-tier-not-applicable",
                     "--apply", "--dry-run"])
    assert code == 2, "`--apply` 与 `--dry-run` 同时给必须是用法错"
    assert "互斥" in capsys.readouterr().err

    code = cli.main(["--root", str(st.root), "repair", "--fix-tier-not-applicable",
                     "--stmt", NEW_CONCEPT])
    assert code == 2, "`--stmt` 仍只属于 --fix-claimed-ledger（静默忽略会让点名的号看起来被用了）"
    assert "--stmt" in capsys.readouterr().err


# ------------------------------------------------------------------ f 反真空


def test_f_overwriting_existing_rows_makes_the_control_fail(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """f：把「只补缺行」改成「覆盖已有行」⇒ b 钉的两条（T2 还在、原行没被动）不成立。

    正控 b 声称「已带 `applicable` 的行一个字节都不动」。这里只打桩一处判定
    `_row_needs_key`（恒 True = 连已有 `applicable` 的行也算「缺格」），跑同一趟 apply，
    看它真的把 JUDGED_CONCEPT 的 T2 行改写成 `applicable: false`、读侧从 T2 变成不适用。
    正控若是一条橡皮图章，这个反真空就红不出来。
    """
    st = _workspace(tmp_path)
    assert _tier(tmp_path, JUDGED_CONCEPT)["tri"] == "computed"
    before_lines = _lines(tmp_path)
    monkeypatch.setattr(TNR, "_row_needs_key", lambda row: True)

    got = TNR.repair_tier_not_applicable(st.root, st, apply=True)
    assert got.get("checked") is True, got
    assert int(got.get("written") or 0) == 5, got   # 覆盖已有行的那一档把两条也算了进来
    tier = _tier(tmp_path, JUDGED_CONCEPT)
    assert tier["tri"] == "not_applicable", f"覆盖已有行竟然没动它：{tier}"
    assert tier["level"] is None, tier
    assert _lines(tmp_path)[:len(before_lines)] != before_lines, (
        "老行一位都没动 ⇒ 反真空没有抓住「已有值被动」")
