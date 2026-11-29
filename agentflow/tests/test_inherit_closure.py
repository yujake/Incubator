# -*- coding: utf-8 -*-
"""经验继承判据 ①：引用闭包、未引稿剔除、族内压实映射（真机 `ode-cdc-p346`）。

口径（与本仓 `temp/inherit-survey/REPORT.md` 一致，判据按实数逐条断言）：

- 源工作区全量 907 个文件（去掉 `.miktex` / `__pycache__` / `.pytest_cache`）；
- 被台账引用（含伴随件）57 个，跳过 850 个；
- 手稿 B 8/14、F 10/15、C 3/3、D 2/2、A 0/15、`RESEARCH.md` 0/1、E 旧落点 3/3；
- 重编号 B 3 次 + F 6 次（共 9 次），C/D/E 全等。

反真空：自由文本（`quote_reason` / `tasks.detail`）里的路径不算引用；把它当引用
会少跳（多拷）文件 ⇒ 判据红。
"""
from __future__ import annotations

import json
import pathlib

from agentflow import inherit as INH
from agentflow import schema as S

REPO = pathlib.Path(__file__).resolve().parents[2]
SRC = REPO / "projects" / "ode-cdc-p346"


def _closure():
    return INH.cited_closure(SRC)


def _plan():
    closure = _closure()
    return closure, INH.renumber_plan(closure)


def _write_mini_workspace(root: pathlib.Path, statements: list[dict]) -> None:
    """只造引用判定要读的七张表（`data/` 之外的东西一个都不需要）。"""
    (root / "data").mkdir(parents=True, exist_ok=True)
    for table in INH.INHERIT_TABLES:
        rows = statements if table == "statements" else []
        (root / "data" / f"{table}.json").write_text(
            json.dumps({"schema_version": S.SCHEMA_VERSION, "rows": rows},
                       ensure_ascii=False),
            encoding="utf-8")


def test_real_machine_closure_is_57_copied_and_850_skipped():
    """a 真机闭包：拷 57 / 跳 850（±0），逐族实数与勘察报告一致。"""
    closure = _closure()
    assert closure["checked"], closure["problems"]
    r = closure["readings"]
    assert r["total_files"] == 907
    assert r["total_bytes"] == 102_803_552
    assert r["copied"] == 57
    assert r["skipped"] == 850
    assert len(closure["files"]) == 57
    assert len(closure["skipped"]) == 850
    assert r["copied_bytes"] == 5_289_193
    by_family = r["by_family"]
    assert (by_family["b-proof"]["on_disk"], by_family["b-proof"]["cited"]) == (14, 8)
    assert (by_family["f-proof"]["on_disk"], by_family["f-proof"]["cited"]) == (15, 10)
    assert (by_family["a-report"]["on_disk"], by_family["a-report"]["cited"]) == (15, 0)
    assert (by_family["c-analysis"]["on_disk"], by_family["c-analysis"]["cited"]) == (3, 3)
    assert (by_family["d-research"]["on_disk"], by_family["d-research"]["cited"]) == (2, 2)
    assert len(r["e_num_old_landing"]) == 3
    # 编号闭包在真机上零悬挂（所有 `前缀:号` 都解析到七张表里的行）
    assert r["closure"]["dangling"] == []
    assert r["missing"] == []


def test_free_text_paths_are_not_citations(tmp_path):
    """a 反真空：自由文本里的路径不算引用；把它当引用 ⇒ 那份稿会进拷贝集。

    正控：同一份稿写进路径格（`line_range.label`）时确实被拷。
    """
    root = tmp_path / "mini"
    _write_mini_workspace(root, [{
        "stmt_id": "000001",
        "manuscripts": {"1": "manuscripts/F/f-proof-000000.md"},
        "quote_reason": "引文取自 manuscripts/F/f-proof-000001.md（这是叙述，不是引用）",
        "line_range": {"label": "manuscripts/F/f-proof-000002.md"},
    }])
    for rel in ("manuscripts/F/f-proof-000000.md",
                "manuscripts/F/f-proof-000001.md",
                "manuscripts/F/f-proof-000002.md"):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("正文\n", encoding="utf-8")
    closure = INH.cited_closure(root)
    assert closure["checked"], closure["problems"]
    assert "manuscripts/F/f-proof-000000.md" in closure["files"]   # 路径格
    assert "manuscripts/F/f-proof-000002.md" in closure["files"]   # 路径格
    assert "manuscripts/F/f-proof-000001.md" not in closure["files"]  # 自由文本
    skipped = {one["path"]: one for one in closure["skipped"]}
    assert skipped["manuscripts/F/f-proof-000001.md"]["reason"] == "uncited"
    # 反真空：若把自由文本当引用，这一份会从 skipped 里消失 ⇒ 上面两条当场红。
    assert closure["readings"]["copied"] == 2
    assert sum(1 for one in closure["skipped"] if one["reason"] == "uncited") == 1
    assert closure["readings"]["skipped"] == len(closure["skipped"])


def test_uncited_manuscripts_never_enter_the_copy_set():
    """b 未引稿一律不进：B 6 / F 5 / A 30 / RESEARCH.md 1 逐份断言。"""
    closure = _closure()
    files = set(closure["files"])
    skipped = {one["path"] for one in closure["skipped"]}
    b_missing = [f"manuscripts/B/b-proof-{n:06d}.md"
                 for n in (5, 6, 8, 10, 12, 13)]
    f_missing = [f"manuscripts/F/f-proof-{n:06d}.md"
                 for n in (4, 6, 11, 12, 14)]
    a_missing = []
    for n in range(15):
        a_missing.append(f"manuscripts/A/a-report-{n:06d}.md")
        a_missing.append(f"manuscripts/A/a-report-{n:06d}.submitted.md")
    for rel in b_missing + f_missing + a_missing + ["manuscripts/D/RESEARCH.md"]:
        assert rel not in files, f"未引稿进了拷贝集：{rel}"
        assert rel in skipped, f"未引稿没有出现在 skip 清单里：{rel}"
    assert len(b_missing) == 6 and len(f_missing) == 5 and len(a_missing) == 30


def test_renumber_plan_is_exactly_9_renames():
    """c 重编号映射：B 3 条 + F 6 条逐条相等（C/D/E 全等）。"""
    closure, plan = _plan()
    assert closure["checked"] and plan["checked"]
    assert plan["by_family"]["b-proof"] == {
        "000000": "000000", "000001": "000001", "000002": "000002",
        "000003": "000003", "000004": "000004", "000007": "000005",
        "000009": "000006", "000011": "000007",
    }
    assert plan["by_family"]["f-proof"] == {
        "000000": "000000", "000001": "000001", "000002": "000002",
        "000003": "000003", "000005": "000004", "000007": "000005",
        "000008": "000006", "000009": "000007", "000010": "000008",
        "000013": "000009",
    }
    assert plan["by_family"]["e-num"] == {
        "000000": "000000", "000001": "000001", "000002": "000002"}
    assert plan["by_family"]["c-analysis"] == {
        "000000": "000000", "000001": "000001", "000002": "000002"}
    assert plan["by_family"]["d-research"] == {
        "000000": "000000", "000001": "000001"}
    renamed = {family: {(p["old"], p["new"]) for p in pairs}
               for family, pairs in plan["renamed"].items()}
    assert renamed["b-proof"] == {("000007", "000005"), ("000009", "000006"),
                                  ("000011", "000007")}
    assert renamed["f-proof"] == {("000005", "000004"), ("000007", "000005"),
                                  ("000008", "000006"), ("000009", "000007"),
                                  ("000010", "000008"), ("000013", "000009")}
    assert sum(len(pairs) for pairs in plan["renamed"].values()) == 9
    # 映射与其它角色无关：B 的映射不因 F 的存在而改
    assert plan["by_family"]["b-proof"]["000011"] == "000007"
    # E 的旧落点在同一份计划里被搬进 manuscripts/E/（不是"先拷到 work/E 再让人跑脚本"）
    assert (plan["rel_map"]["work/E/e-num-000000.md"]
            == "manuscripts/E/e-num-000000.md")
    assert len(plan["readings"]["e_num_old_landing_migrated"]) == 3


def test_literature_keeps_original_ids_and_counters():
    """f 文献：原编号不变、`counters.lit = max+1`、`literature.path` 仍相对 library/。"""
    closure = _closure()
    rows = closure["tables"]["literature"]
    assert [row["lit_id"] for row in rows] == ["000000", "000001"]
    for row in rows:
        rel = f"library/{row['path']}"
        assert rel in closure["files"]
        assert (SRC / rel).is_file()
        assert not str(row["path"]).startswith("library/")
    counters = INH.counters_for(closure["tables"])
    assert counters["lit"] == 2
    assert counters["lit"] == max(int(r["lit_id"]) for r in rows) + 1
    # 文献目录整棵进闭包（pdf + txt 成对）
    lit_files = [rel for rel in closure["files"] if rel.startswith("library/")]
    assert len(lit_files) == 4
    assert any(rel.startswith("library/000000/") for rel in lit_files)


def test_counters_are_max_plus_one_not_row_count():
    """f/i `counters` 是 `max+1`：这是 `verify` 的 `counter_behind` 判据要的形状。"""
    closure = _closure()
    counters = INH.counters_for(closure["tables"])
    for kind, field in S.ID_COUNTERS.items():
        table = next((t for t in INH.INHERIT_TABLES
                      if S.TABLES[t]["id_field"] == field), None)
        if table is None:
            continue
        rows = closure["tables"][table]
        for label, (low, high) in S.counter_bands(kind).items():
            used = [int(r[field]) for r in rows
                    if str(r.get(field) or "").isdigit()
                    and low <= int(str(r[field])) <= high]
            key = S.id_counter_key(kind, label)
            if used:
                assert counters[key] == max(used) + 1, (kind, label, counters)
            else:
                assert key not in counters
