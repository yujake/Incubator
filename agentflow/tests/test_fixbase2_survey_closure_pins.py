# -*- coding: utf-8 -*-
"""BASE-FIX-2 判据：`v_gap_read.py` 拆分（≤800 / 登记 / 读数不变）＋ 真机 pin 三格。

业主铁律：体量基线一格不许抬（`>800` 行文件数基线 72）。`v_gap_read.py` 到 840 行时
它把现算顶到 73，所以只能拆：`_gap_from_pending` + `_bit3_blockers` 两块逐字搬进
`v_gap_pending.py`，宿主末尾按名字回引，`verifications` 门面的公开面不变。

判据分四条（对应任务书的 a / b / c / d）：

| # | 钉住什么 | 反真空 |
|---|---|---|
| a | `v_gap_read.py` ≤800、现算 `gt800 == 72`、基线仍是 72 | 把搬走的那块拼回宿主 ⇒ 那个文件重新 >800 ⇒ `repo_survey` 红 |
| b | 新模块在 `_AGENTFLOW_TOP_LEVEL_MODULES` 里、读图有行且行数现算 | 漏登记 / 漏行 ⇒ 注册表或读图判据红 |
| c | 公开面同一对象、搬走的函数仍从 `verifications` / 宿主取得到、合成夹具读数不变 | 打桩 `_gap_from_pending` 必须到得了宿主的那条调用路 |
| d | 真机闭包 pin 三格（文件数 / 总字节 / manifest 摘要） | 同字节数改一个字节 ⇒ manifest 变 ⇒ pin 红（在 `test_inherit_closure.py`） |
"""
from __future__ import annotations

import importlib.util
import pathlib
import re

from agentflow import v_gap_pending as VGP
from agentflow import v_gap_read as VGR
from agentflow import verifications as VR

PROJ = pathlib.Path(__file__).resolve().parents[1]
PKG = PROJ / "src" / "agentflow"
SURVEY = PROJ / "tools" / "repo_survey.py"
READING_MAP = PROJ / "docs" / "READING-MAP.md"

ENTRY = "v_gap_read.py"
HALF = "v_gap_pending.py"


def _lines(path: pathlib.Path) -> int:
    return len(path.read_text(encoding="utf-8").splitlines())


def _load_survey():
    spec = importlib.util.spec_from_file_location("agentflow_tools_repo_survey", SURVEY)
    assert spec and spec.loader, f"加载不了 {SURVEY} —— 判据失去对象（不是通过）"
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_v_gap_read_is_at_most_800_and_survey_gt800_is_still_72():
    """a：入口 ≤800，全仓现算 >800 的文件数回到 72，且基线一格未抬。"""
    gate = __import__("test_repo_survey_does_not_get_worse")
    assert gate.BASELINE["src_files_gt800_lines"] == 72, (
        "体量基线被抬了 —— 业主铁律：一格不许抬（只能拆）")
    survey = _load_survey()
    data = survey.survey(PROJ)
    assert data["scanned_ok"], data.get("vacuum_reason")
    assert data["big_files"]["gt800"] == 72, (
        f"现算 >800 行文件数 {data['big_files']['gt800']}（基线 72）")
    big = {row["path"] for row in data["big_files_top"]["gt800"]}
    assert not any(name in big for name in (ENTRY, HALF)), big
    sizes = {ENTRY: _lines(PKG / ENTRY), HALF: _lines(PKG / HALF)}
    assert sizes[ENTRY] <= 800 and sizes[HALF] <= 800, sizes


def test_moving_v_gap_pending_back_into_v_gap_read_turns_the_survey_red(tmp_path):
    """a 反真空：把搬走的那一块拼回宿主 ⇒ 宿主重新 >800 ⇒ 基线判据当场红。

    与 `test_inherit_split_under_800.py` 同形：不写仓库，只在临时树里拼回。
    """
    gate = __import__("test_repo_survey_does_not_get_worse")
    survey = _load_survey()
    tree = tmp_path / "tree"
    (tree / "src" / "agentflow").mkdir(parents=True)
    (tree / "tests").mkdir()
    for name in (ENTRY, HALF):
        (tree / "src" / "agentflow" / name).write_text(
            (PKG / name).read_text(encoding="utf-8"), encoding="utf-8")
    split = survey.survey(tree)
    assert split["scanned_ok"], split.get("vacuum_reason")
    assert split["big_files"]["gt800"] == 0
    baseline = {**gate.BASELINE, "src_files_gt800_lines": 0}
    assert gate.baseline_problems(split, baseline) == []

    merged = "\n\n".join((PKG / name).read_text(encoding="utf-8")
                         for name in (ENTRY, HALF))
    (tree / "src" / "agentflow" / ENTRY).write_text(merged, encoding="utf-8")
    assert _lines(tree / "src" / "agentflow" / ENTRY) > 800
    red = survey.survey(tree)
    assert red["scanned_ok"], red.get("vacuum_reason")
    assert red["big_files"]["gt800"] == 1
    problems = gate.baseline_problems(red, baseline)
    assert any("src_files_gt800_lines" in problem for problem in problems), problems


def _registered_top_level_modules() -> dict[str, str]:
    """`tests/test_release_all.py` 里 `_AGENTFLOW_TOP_LEVEL_MODULES` 的字面值（AST 读，不 import）。"""
    import ast

    tree = ast.parse((PROJ / "tests" / "test_release_all.py").read_text(encoding="utf-8"))
    for node in tree.body:
        if (isinstance(node, ast.AnnAssign)
                and isinstance(node.target, ast.Name)
                and node.target.id == "_AGENTFLOW_TOP_LEVEL_MODULES"):
            return ast.literal_eval(node.value)
        if (isinstance(node, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == "_AGENTFLOW_TOP_LEVEL_MODULES"
                        for t in node.targets)):
            return ast.literal_eval(node.value)
    raise AssertionError("没找到 `_AGENTFLOW_TOP_LEVEL_MODULES` 的赋值 ⇒ 判据失去对象")


def _top_level_modules_on_disk() -> list[str]:
    """与 `test_release_all._agentflow_top_level_modules_on_disk` 同一口径。"""
    out = [p.name for p in PKG.glob("*.py")]
    out += [f"{p.name}/" for p in PKG.iterdir()
            if p.is_dir() and p.name not in {"__pycache__", "tools"}
            and (p / "__init__.py").is_file()]
    return sorted(out)


def test_v_gap_pending_is_registered_and_has_a_live_reading_map_row():
    """b：新模块已登记、读图有行、两行行数都是现算（不是手抄旧值）。"""
    registered = _registered_top_level_modules()
    assert HALF in registered, f"{HALF} 没有登记进 `_AGENTFLOW_TOP_LEVEL_MODULES`"
    assert sorted(registered) == _top_level_modules_on_disk(), (
        "盘上顶层模块集合与登记表不一致（新模块漏登记 / 登记过期）")

    text = READING_MAP.read_text(encoding="utf-8")
    rows = {name: int(lines) for name, lines in re.findall(
        r"^\|\s*`(v_gap_(?:read|pending)\.py)`\s*\|\s*(\d+)\s*\|", text, re.M)}
    assert set(rows) == {ENTRY, HALF}, rows
    assert rows[ENTRY] == _lines(PKG / ENTRY), (rows[ENTRY], _lines(PKG / ENTRY))
    assert rows[HALF] == _lines(PKG / HALF), (rows[HALF], _lines(PKG / HALF))


def test_v_gap_read_public_readings_are_the_same_after_the_split():
    """c：公开面同一对象；搬走的那一段在合成夹具上的读数逐键不变。"""
    # 1) 再导出：宿主与 `verifications` 门面取到的必须是新模块里那个对象。
    assert VGR._gap_from_pending is VGP._gap_from_pending
    assert VGR._bit3_blockers is VGP._bit3_blockers
    assert VR._gap_from_pending is VGP._gap_from_pending
    assert VR._bit3_blockers is VGP._bit3_blockers
    assert VGP._gap_from_pending.__module__ == "agentflow.v_gap_pending"
    assert VGP._bit3_blockers.__module__ == "agentflow.v_gap_pending"
    for name in ("_issued_verification_pointer", "issued_sign_short_circuit",
                 "proof_review_gap", "weaker_than_evidence_gaps",
                 "proof_review_gaps"):
        assert getattr(VGR, name) is getattr(VR, name), name

    # 2) 读数：一个"未认领、行局部干净、只有一票"的 pending 行。
    sha = "a" * 64
    row = {"verdict": "成立", "proof_sha256": sha,
           "secretary_judge": {"axis": "clean", "checked": True},
           "unresolved_errors": 0}
    got = {"row": row, "verdict": "成立",
           "ledger": f"verifications/pending/{sha}.jsonl#u-000003",
           "passes": [row]}
    checks = [{"item": "a", "ok": False, "detail": ""},
              {"item": "b", "ok": False, "detail": ""},
              {"item": "c", "ok": False, "detail": ""}]
    out = {"ok": False, "checked": False, "why": "", "statement_id": "000001",
           "verification_id": "", "verdict": "", "round": None, "sha_matches": None,
           "ledger": "", "rows": 0, "problems": [], "state": "", "proof_no": None,
           "pending": False, "claimed": False, "carried_manuscript_id": "",
           "streak": 0, "need": int(VR.SIGN_STREAK_NEED), "streak_ok": False,
           "checklist": checks}
    gap = VR._gap_from_pending(out, checks, got, statement_id="000001")
    expected = {
        "ok": True, "checked": True, "state": "signed", "pending": True,
        "claimed": False, "proof_no": 1, "verdict": "成立", "sha_matches": True,
        "rows": 1, "streak": 1, "need": 3, "streak_ok": False,
        "statement_id": "000001", "carried_manuscript_id": "",
        "ledger": f"verifications/pending/{sha}.jsonl#u-000003",
        "verification_id": "u-000003", "problems": [], "round": None,
    }
    assert {key: gap[key] for key in expected} == expected
    assert gap["why"].startswith("命题 000001 的凭据在 `verifications/pending/")
