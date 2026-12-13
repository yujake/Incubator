# -*- coding: utf-8 -*-
"""错误面默认只列真错误：试错 / 过程读数折进「展开看」（2026-12-11 业主口径）。

## 这一组守什么

业主指着网页「错误读数」说：my-research-2 报了一堆错误读数，其中
`multi_call_executed_calls` 这种不算错误的不用展示。判定标准（真身在
`errorstats` 模块 docstring 的"受控拒绝是模型试错"那一节）：

    一次受控拒绝发生在角色侧、且撞的是设计内的那道闸（越权边 / 撞名 / 参数门 /
    受控理由码 / 被拒之后的合法转投）⇒ 属于模型试错，不是产品缺陷 ⇒ 默认折叠；
    过程读数是过程事实 ⇒ 默认折叠；其余"需要人看 / 需要修"的才是真错误 ⇒ 默认展示。

四条判据对应业主给的四个正控 / 反真空：

| 条 | 查什么 |
|---|---|
| ① | 过程读数不进错误面默认视图（数据侧 `kind="process"`；页面默认表只取 `trueErrorClasses`） |
| ② | 真错误仍出现（`kind="error"` / 系统侧 / 状态读数仍在默认表里） |
| ③ | 展开后能读到被折叠的（折叠区渲染 `foldedClasses`，含试错与过程行） |
| ④ | 反真空：把默认表的过滤摘掉（改成 `classRows`）⇒ ① 的源码判据当场红 |

## 为什么分成"数据侧"与"源码侧"两段

本仓库没有 JS 测试设施（`test_cache_warm_button_is_honest.py` 同样只扫源码）。
所以分档的"是什么"由 Python 侧的真读数钉（`by_class()` 的 `kind`），
"页面默认取哪一批"由 TSX 源码钉（`trueErrorClasses` / `foldedClasses`）。
两段共用同一格 `kind`，不在页面里另抄一份类目名单 —— 两份名单会漂，且漂了没人报错。
"""
from __future__ import annotations

import json
import pathlib
import re

import pytest

from agentflow import errorstats as ES
from agentflow import readouts as RO
from agentflow.webui import readers as R

#: 交付包根（`agentflow/`）。
REPO = pathlib.Path(__file__).resolve().parents[1]
ROLE_ERRORS_TSX = REPO / "ui" / "src" / "components" / "RoleErrors.tsx"
TYPES_TS = REPO / "ui" / "src" / "types.ts"

#: 试错那一族（逐字点名；只数个数的话，换掉一个类目也照样绿）。
_TRIAL = ("forbidden_edge", "roster_write_refused", "param_invalid",
          "controlled_refusal", "tool_refused_controlled", "relay_after_refusal")

#: 真错误那一族（业主点名的几档 + 本仓历史最常出现的几档）。
_TRUE = ("unknown_tool", "direct_write", "tool_refused_path", "tool_refused_other",
         "judge_failed", "verdict_understated")


# ====================================================================== 夹具
def _stats() -> ES.ErrorStats:
    """一份同时有真错误 / 试错 / 系统侧 / 状态读数 / 过程读数的读数。"""
    by_role = {"B": {"unknown_tool": 1, "param_invalid": 2, "forbidden_edge": 3,
                     "tool_refused_path": 4, "tool_refused_other": 5,
                     "judge_failed": 1, "verdict_understated": 1, "direct_write": 1}}
    process = {"M": {"steps_split": 1, "multi_call_executed_calls": 2,
                     "proof_defect_found": 3, "write_point_guarded": 4,
                     "direct_write_routed": 5, "roster_repaired": 6}}
    return ES.ErrorStats(
        by_role=by_role, role_total={"B": 18}, total=18, process=process,
        system={"hook_undecided": 8}, system_total=8,
        state_readings={"B": {"item_not_acked": 7}}, state_readings_total=7,
        checked=True, state="checked")


def _rows(stats: ES.ErrorStats | None = None) -> dict[str, dict]:
    return {one["category"]: one for one in (stats or _stats()).by_class()}


def _workspace(root: pathlib.Path) -> pathlib.Path:
    """最小工作区：一条编工具名（真错误）、一条受控拒（试错）、一条多调用步（过程）。"""
    (root / "data").mkdir(parents=True, exist_ok=True)
    (root / "sessions").mkdir(parents=True, exist_ok=True)
    (root / "data" / "events.jsonl").write_text("", encoding="utf-8")
    records = [
        {"kind": "agent_step", "role": "B", "index": 1, "shape": "tool",
         "result": {"ok": False, "error": "没有名为 'note' 的工具"}},
        {"kind": "agent_step", "role": "B", "index": 2, "shape": "tool",
         "result": {"ok": True, "data": {"state": "refused", "refusal_code": ""}}},
        {"kind": "agent_step", "role": "M", "index": 3, "shape": "tool",
         "result": {"multi_call": {"call_index": 0}}},
        {"kind": "agent_step_call", "role": "M", "index": 3, "not_executed": False},
    ]
    (root / "sessions" / "s.jsonl").write_text(
        "\n".join(json.dumps(one, ensure_ascii=False) for one in records) + "\n",
        encoding="utf-8")
    return root


# ====================================================================== ① 数据侧
def test_a_process_readings_are_marked_process_and_never_true_errors() -> None:
    """① 正控（数据侧）：过程读数的每一行都是 `kind="process"`。"""
    rows = _rows()
    for category in sorted(ES.PROCESS_CATEGORY_NAMES):
        assert rows[category]["kind"] == "process", (category, rows[category])
        assert rows[category]["bucket"] == "process", (category, rows[category])


def test_b_true_errors_keep_kind_error_or_their_own_bucket() -> None:
    """② 正控（数据侧）：真错误仍是 `error`；系统侧 / 状态读数各自保留桶名。"""
    rows = _rows()
    for category in _TRUE:
        assert rows[category]["kind"] == "error", (category, rows[category])
    assert rows["hook_undecided"]["kind"] == "system"
    assert rows["item_not_acked"]["kind"] == "state"
    # 现算预演仍是系统侧，并带 computed 标记（它不是"动作发生了 N 次"）。
    assert rows["closing_blocker"]["kind"] == "system"
    assert rows["closing_blocker"]["computed"] is True


# ====================================================================== 试错口径
def test_c_trial_is_the_designed_gate_family_verbatim() -> None:
    """试错那一族逐字点名：这六类才是折叠的角色侧类目。"""
    assert ES.TRIAL_CATEGORY_NAMES == frozenset(_TRIAL), sorted(ES.TRIAL_CATEGORY_NAMES)
    assert ES.TRIAL_CATEGORY_NAMES <= ES.ERROR_CATEGORY_NAMES
    # 与过程读数 / 系统侧 / 状态读数不相交：一个类目只属于一张表。
    assert not (ES.TRIAL_CATEGORY_NAMES & ES.PROCESS_CATEGORY_NAMES)
    assert not (ES.TRIAL_CATEGORY_NAMES & ES.SYSTEM_CATEGORY_NAMES)
    assert not (ES.TRIAL_CATEGORY_NAMES & ES.STATE_CATEGORY_NAMES)
    rows = _rows()
    for category in _TRIAL:
        assert rows[category]["kind"] == "trial", (category, rows[category])


def test_d_trial_stays_in_total_but_is_told_apart() -> None:
    """试错不动 total（历史读数不许追溯变小），但两个读数分得开。"""
    stats = _stats()
    assert stats.total == 18, stats.total          # 试错仍然算在"错误动作计数"里
    assert stats.trial_categories() == {"forbidden_edge": 3, "param_invalid": 2}
    assert stats.true_error_categories() == {
        "unknown_tool": 1, "direct_write": 1, "tool_refused_path": 4,
        "tool_refused_other": 5, "judge_failed": 1, "verdict_understated": 1}
    # 两个数不重不漏：真错误 + 试错 == 角色侧合计。
    assert (sum(stats.true_error_categories().values())
            + sum(stats.trial_categories().values())) == stats.total


def test_e_the_trial_marker_is_load_bearing(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空：把试错名单清空 ⇒ `param_invalid` 当场回到 `kind="error"`。"""
    assert _rows()["param_invalid"]["kind"] == "trial"
    monkeypatch.setattr(ES, "TRIAL_CATEGORY_NAMES", frozenset())
    assert _rows()["param_invalid"]["kind"] == "error", (
        "名单清空后仍是 trial ⇒ kind 不是从 TRIAL_CATEGORY_NAMES 算的")


# ====================================================================== ①②③ 真读数
def test_f_the_readout_face_carries_kind_for_all_three_groups(
        tmp_path: pathlib.Path) -> None:
    """正控（真读数）：同一条工作区里三类同时出现，各带各的 kind。"""
    data = RO.errors_readout(_workspace(tmp_path / "ws"))["data"]
    kinds = {one["category"]: one["kind"] for one in data["classes"] if one["count"]}
    assert kinds["unknown_tool"] == "error", kinds
    assert kinds["tool_refused_controlled"] == "trial", kinds
    assert kinds["steps_split"] == "process", kinds
    assert kinds["multi_call_executed_calls"] == "process", kinds
    # 反真空：这一份夹具真的把三类都造出来了（不是三个空表相等）。
    assert data["total"] == 2, data["total"]
    assert data["process"] == {"steps_split": 1, "multi_call_executed_calls": 1}


def test_g_the_ts_row_declares_kind() -> None:
    """断言面：`ErrorClassRow` 声明 `kind`，生成物里也有这一格。"""
    decls = {name: dict(fields) for name, _source, fields in R._TS_TYPES}
    assert decls["ErrorClassRow"].get("kind") == "string", decls["ErrorClassRow"]
    text = TYPES_TS.read_text(encoding="utf-8")
    block = re.search(r"export interface ErrorClassRow \{(.*?)\n\}", text, re.S)
    assert block is not None, "types.ts 里没有 ErrorClassRow"
    assert re.search(r"^\s{2}kind:\s*string;", block.group(1), re.M), block.group(1)


# ====================================================================== ①③④ 页面源码
def _ui_text() -> str:
    assert ROLE_ERRORS_TSX.is_file(), f"{ROLE_ERRORS_TSX} 不在盘上"
    return ROLE_ERRORS_TSX.read_text(encoding="utf-8")


def _default_view_problems(text: str) -> list[str]:
    """页面默认表是不是只取真错误、折叠区是不是渲染试错 / 过程（空 = 合格）。"""
    problems: list[str] = []
    if "export function trueErrorClasses(view: RoleErrorsView)" not in text:
        problems.append("没有 trueErrorClasses(view) 这个唯一入口")
    if "!isFoldedClass(one)" not in text:
        problems.append("trueErrorClasses 没有排掉折叠读数（缺 !isFoldedClass(one)）")
    if "export function foldedClasses(view: RoleErrorsView)" not in text:
        problems.append("没有 foldedClasses(view)（折叠区没有取数口）")
    if "const rows = trueErrorClasses(view);" not in text:
        problems.append("默认表的 rows 不是 trueErrorClasses(view)")
    if "const folded = foldedClasses(view);" not in text:
        problems.append("折叠区的 folded 不是 foldedClasses(view)")
    if not re.search(r'kind === "trial" \|\| kind === "process"', text):
        problems.append("isFoldedKind 没有按 kind 分成 trial / process")
    if "setShowFolded" not in text:
        problems.append("没有展开 / 收起的开关（setShowFolded）")
    if "展开看" not in text:
        problems.append("折叠那一行没有『展开看』")
    if "折叠的读数" not in text:
        problems.append("展开之后没有『折叠的读数』那一段")
    return problems


def test_h_the_default_view_takes_true_errors_only() -> None:
    """① 正控（源码）：默认表取 `trueErrorClasses`，它排掉 `isFoldedClass`。"""
    text = _ui_text()
    assert _default_view_problems(text) == [], _default_view_problems(text)
    # 折叠区必须在展开开关之后才画，否则等于默认就展示了。
    folded = text.find("const folded = foldedClasses(view);")
    branch = text.find("showFolded && folded.length > 0")
    assert 0 <= folded < branch, (folded, branch)


def test_i_expanding_reaches_the_folded_rows() -> None:
    """③ 正控（源码）：展开分支里渲染折叠读数（试错 + 过程共用一张表）。"""
    text = _ui_text()
    assert "showFolded && folded.length > 0" in text, "没有展开分支"
    assert "<ClassRowList rows={folded}" in text, "展开分支没有画 folded 的行"
    assert "过程读数" in text, "折叠区的说明没有点名过程读数"


def test_j_removing_the_fold_filter_turns_the_default_check_red() -> None:
    """④ 反真空：把默认表的过滤摘掉 ⇒ ① 的源码判据当场红。"""
    text = _ui_text()
    assert _default_view_problems(text) == [], _default_view_problems(text)
    for broken in (
        text.replace("const rows = trueErrorClasses(view);",
                     "const rows = classRows(view);"),
        text.replace("const folded = foldedClasses(view);",
                     "const folded = [];"),
        text.replace("!isFoldedClass(one)", "true"),
        text.replace('kind === "trial" || kind === "process"', "false"),
    ):
        assert _default_view_problems(broken) != [], "摘掉一格判据却一声不吭"
