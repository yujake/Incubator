# -*- coding: utf-8 -*-
"""经验继承的体量判据：入口只留编排，四个实现半各 ≤800 行。

业主铁律「体量基线一格不许抬」：`inherit.py` 拆分前 1,203 行，会把
`repo_survey` 的 `src_files_gt800_lines` 从 72 顶到 73。本判据钉两件事：

1. 五个文件逐份 ≤800 行，且入口明显更小（只留编排）；
2. 反真空：把四个实现半拼回入口文件 ⇒ 那个文件重新 >800 ⇒ 既有
   `test_repo_survey_does_not_get_worse.baseline_problems` 当场红。
"""
from __future__ import annotations

import importlib.util
import pathlib

from agentflow import inherit as INH

REPO = pathlib.Path(__file__).resolve().parents[2]
PKG = REPO / "agentflow" / "src" / "agentflow"
SURVEY = REPO / "agentflow" / "tools" / "repo_survey.py"

ENTRY = "inherit.py"
HALVES = ("inherit_closure.py", "inherit_renumber.py", "inherit_land.py",
          "inherit_assets.py")
MODULES = (ENTRY,) + HALVES

#: 入口只留编排的软上限（比 800 更紧：编排一旦长回实现半，这条先提醒）。
ENTRY_SOFT_CAP = 300


def _lines(path: pathlib.Path) -> int:
    return len(path.read_text(encoding="utf-8").splitlines())


def _load_survey():
    spec = importlib.util.spec_from_file_location("agentflow_tools_repo_survey", SURVEY)
    assert spec and spec.loader, f"加载不了 {SURVEY} —— 判据失去对象（不是通过）"
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_entry_is_orchestration_and_every_module_is_at_most_800_lines():
    """正控：五个文件逐份 ≤800，入口只留编排；公开面仍从入口再导出。"""
    sizes = {name: _lines(PKG / name) for name in MODULES}
    assert all(size <= 800 for size in sizes.values()), sizes
    assert sizes[ENTRY] <= ENTRY_SOFT_CAP, sizes
    # 公开面：拆分前从 `agentflow.inherit` 直接取得到的东西，今天仍然取得到
    # （`counters_for` / `manuscript_counters` 是按"抄 max+1"算号的旧口，随编号申领一起退役）
    for name in ("cited_closure", "allocation_order", "inherit_workspace",
                 "manuscript_assets", "allocate_manuscripts", "allocate_tables",
                 "rewrite_text", "rewrite_row", "rewrite_manuscript_bytes",
                 "cited_manuscript_paths", "PATH_CELLS", "INHERIT_TABLES",
                 "ID_TABLES", "RUNTIME_TABLES"):
        assert hasattr(INH, name), f"拆分后入口少了公开名 {name}"
    for retired in ("counters_for", "manuscript_counters", "renumber_plan"):
        assert not hasattr(INH, retired), f"按 max+1 算号的旧口还在：{retired}"


def test_moving_a_half_back_into_the_entry_turns_the_survey_red(tmp_path):
    """反真空：把四个实现半拼回 `inherit.py` ⇒ gt800 变 1 ⇒ 既有基线判据红。"""
    gate = __import__("test_repo_survey_does_not_get_worse")
    survey = _load_survey()
    tree = tmp_path / "tree"
    (tree / "src" / "agentflow").mkdir(parents=True)
    (tree / "tests").mkdir()
    # 正控：拆开的五份（都 ≤800）⇒ gt800 = 0，基线判据给空清单
    for name in MODULES:
        (tree / "src" / "agentflow" / name).write_text(
            (PKG / name).read_text(encoding="utf-8"), encoding="utf-8")
    split = survey.survey(tree)
    assert split["scanned_ok"], split.get("vacuum_reason")
    assert split["big_files"]["gt800"] == 0
    baseline = {**gate.BASELINE, "src_files_gt800_lines": 0}
    assert gate.baseline_problems(split, baseline) == []
    # 反真空：拼回入口文件（模拟"把某一段搬回 inherit.py"）
    merged = "\n\n".join((PKG / name).read_text(encoding="utf-8")
                         for name in (ENTRY,) + HALVES)
    (tree / "src" / "agentflow" / ENTRY).write_text(merged, encoding="utf-8")
    before = _lines(tree / "src" / "agentflow" / ENTRY)
    assert before > 800, before
    red = survey.survey(tree)
    assert red["scanned_ok"], red.get("vacuum_reason")
    assert red["big_files"]["gt800"] == 1
    problems = gate.baseline_problems(red, baseline)
    assert any("src_files_gt800_lines" in problem for problem in problems), problems
