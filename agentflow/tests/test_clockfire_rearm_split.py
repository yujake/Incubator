# -*- coding: utf-8 -*-
"""判据：`clockfire` 的 825 行拆分不许动公开面、也不许把 72 这个基线抬起来。

## 这一笔做了什么（2026-11-29 收口 I）

上一路 `close-h-clock` 给 `clockfire.fire_due` 的全表对账收尾补了一句
"被推迟的那几条要重新进热表"（`_rearm_deferred` + 它在 `fire_due` 里的接线），
`clockfire.py` 因此 789 → 825 行，越过 800 行软基线；全量 #83 的
`test_repo_survey_does_not_get_worse` 只红这一格：`src_files_gt800_lines` 73、
基线 72。业主口径是「不许抬任何基线」⇒ 处置是把那一段逐字搬到
`source/agentflow/clockrearm.py`，`clockfire` 按名字回引，调用点不动。

## 这条判据钉什么（五条，含两条反真空）

1. 正向读数：现跑 `tools/repo_survey.py` 的 `survey()`，`>800` 文件数 == 基线常量
   （从判据文件里用 AST 读出来，不是另抄一个 72），且 `clockfire.py` 实际行数 ≤ 800；
2. 公开面：`dir(clockfire)` 的公开名逐一等于拆分前那一刻冻结的那一组（清单本身就是
   从拆分前的读数抄下来的），且 `_rearm_deferred` 仍可从 `clockfire` 取到、且与
   `clockrearm` 里的是同一个函数对象；
3. 登记：新模块在 `_AGENTFLOW_TOP_LEVEL_MODULES` 里、且登记集合与盘上顶层模块集合相等；
4. 反真空（对象）：把 `_rearm_deferred` 的源码在内存里搬回 `clockfire`，行数必须 > 800
   —— 证明第 1 条不是"永远绿"；
5. 反真空（阈值）：同一份搬回去的文本喂进现算集合，`>800` 文件数必须变成基线 + 1
   —— 证明第 1 条读的那个数是活的。

第 1 条为什么调 `survey()` 而不是自己 glob：量法必须与被判的对象同一份实现
（`tests/test_repo_survey_does_not_get_worse.py` 的开头理由）；这里连基线常量也
从它那里读，避免"两处各写一个 72"。
"""
from __future__ import annotations

import ast
import importlib.util
import pathlib

REPO = pathlib.Path(__file__).resolve().parents[1]
SRC = REPO / "src"
PKG = SRC / "agentflow"
CLOCKFIRE = PKG / "clockfire.py"
CLOCKREARM = PKG / "clockrearm.py"
SURVEY_PATH = REPO / "tools" / "repo_survey.py"
SURVEY_TEST = REPO / "tests" / "test_repo_survey_does_not_get_worse.py"
RELEASE_TEST = REPO / "tests" / "test_release_all.py"

#: 拆分后 `clockfire` 用来回引的那一行（反真空要把这一行拿掉、把函数体放回去）。
IMPORT_LINE = "from .clockrearm import _rearm_deferred\n"

#: 拆分前那一刻 `dir(clockfire)` 的公开名（非下划线开头，逐名照抄 `probe_before.json`）。
#: 其中 `annotations` / `threading` / `time` / `timedelta` / `uuid` 是 import 带进来的
#: 模块级名字 —— 它们也在"公开面"里，所以一并冻结；拆出去的对象是下划线名
#: `_rearm_deferred`，它进不了这一组。
PUBLIC_SURFACE_BEFORE: frozenset[str] = frozenset({
    "ClockError",
    "ClockParamError",
    "ClockStateError",
    "DueDeferred",
    "FakeClock",
    "MAX_CATCHUP_FIRES",
    "PeriodicShot",
    "Timer",
    "annotations",
    "book",
    "due_message",
    "due_timers",
    "fire_due",
    "human_sec",
    "is_lifeline",
    "is_patrol_timer",
    "next_due",
    "now",
    "parse_wait_for",
    "patrol_section",
    "patrol_sop_text",
    "purpose_of",
    "set_due_handler",
    "target_state",
    "threading",
    "time",
    "timedelta",
    "uuid",
    "waiters",
    "waiting_on_text",
})


def _load_survey():
    """按文件路径加载被判的脚本（不依赖 `tools/` 是不是一个包）。"""
    spec = importlib.util.spec_from_file_location("close_i_repo_survey", SURVEY_PATH)
    assert spec and spec.loader, f"加载不了 {SURVEY_PATH} —— 判据失去对象（不是通过）"
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _baseline_gt800() -> int:
    """从守门人文件里用 AST 读 `BASELINE["src_files_gt800_lines"]`。

    为什么不 import 那个测试模块：导入一个 `test_*.py` 会让它在这条判据里被
    二次收集（pytest 会报重名采集），而且这一条只需要一个常量。
    """
    tree = ast.parse(SURVEY_TEST.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if (isinstance(node, ast.AnnAssign)
                and getattr(node.target, "id", "") == "BASELINE"):
            return int(ast.literal_eval(node.value)["src_files_gt800_lines"])
    raise AssertionError("在守门人文件里没找到 `BASELINE` 的赋值 ⇒ 判据失去对象")


def _disk_sizes() -> dict[str, int]:
    """`src/agentflow` 下每个 `*.py` 的行数（与 `survey()` 同一个 `iter_py` / `count_lines`）。"""
    mod = _load_survey()
    return {str(p.relative_to(PKG)).replace("\\", "/"): mod.count_lines(p)
            for p in mod.iter_py(PKG)}


def _registry() -> dict[str, str]:
    """从 `tests/test_release_all.py` 的源码里读出顶层模块登记表（AST，不 import）。"""
    tree = ast.parse(RELEASE_TEST.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if (isinstance(node, ast.AnnAssign)
                and getattr(node.target, "id", "") == "_AGENTFLOW_TOP_LEVEL_MODULES"):
            return dict(ast.literal_eval(node.value))
    raise AssertionError("没找到 `_AGENTFLOW_TOP_LEVEL_MODULES` 的赋值 ⇒ 判据失去对象")


def _top_level_on_disk() -> set[str]:
    """盘上顶层模块名（与 `test_release_all._agentflow_top_level_modules_on_disk` 同口径）。"""
    out = {p.name for p in PKG.glob("*.py")}
    out |= {f"{p.name}/" for p in PKG.iterdir()
            if p.is_dir() and p.name not in {"__pycache__", "tools"}
            and (p / "__init__.py").is_file()}
    return out


def _moved_back_clockfire() -> str:
    """把 `_rearm_deferred` 的源码在内存里搬回 `clockfire`（不写盘）。

    还原动作：拿掉拆分时加的那一行 import，把新模块里的函数体接到 `clockfire` 末尾
    （两空行分隔，与文件里其他顶层定义的间距一致）。这就是"拆之前"的形状。
    """
    fire = CLOCKFIRE.read_text(encoding="utf-8")
    rearm = CLOCKREARM.read_text(encoding="utf-8")
    marker = "def _rearm_deferred("
    assert marker in rearm, "新模块里没有 `_rearm_deferred` ⇒ 反真空没有对象"
    func = rearm[rearm.index(marker):].rstrip("\n")
    assert func.strip(), "取到的函数体是空的 ⇒ 反真空自己失效了"
    without_import = fire.replace(IMPORT_LINE, "", 1)
    assert without_import != fire, (
        "在 `clockfire` 里没找到那一行回引 —— 反真空还原不了拆前的形状")
    return without_import.rstrip("\n") + "\n\n\n" + func + "\n"


def test_clockfire_fits_under_800_and_the_gt800_count_equals_the_baseline():
    """正向：`clockfire.py` ≤ 800，且现算 `>800` 文件数 == 基线（不是"小于等于"）。"""
    data = _load_survey().survey(REPO)
    assert data["scanned_ok"], f"没扫到 = 没查成：{data.get('vacuum_reason')}"

    lines = len(CLOCKFIRE.read_text(encoding="utf-8").splitlines())
    assert lines <= 800, (
        f"`clockfire.py` 现算 {lines} 行、越过 800 行软基线 —— 拆出来的实现半放错了对象？")

    baseline = _baseline_gt800()
    assert baseline == 72, (
        f"基线常量被动了：现在是 {baseline}，这一笔不许抬任何基线（应为 72）")
    got = data["big_files"]["gt800"]
    assert got == baseline, (
        f"`src_files_gt800_lines` 现算 {got}、基线 {baseline} —— 这一格只许降，"
        "降了就同步下调基线；不许让它停在基线之上")


def test_clockfire_public_surface_is_identical_to_the_pre_split_one():
    """公开面逐一相同：拆分前后 `dir(clockfire)` 的非下划线名是同一组。"""
    import agentflow.clockfire as cf
    import agentflow.clockrearm as cr

    got = frozenset(n for n in dir(cf) if not n.startswith("_"))
    assert got == PUBLIC_SURFACE_BEFORE, (
        "`clockfire` 的公开面变了：\\n"
        f"  多了：{sorted(got - PUBLIC_SURFACE_BEFORE)}\\n"
        f"  少了：{sorted(PUBLIC_SURFACE_BEFORE - got)}")

    # 搬走的是下划线名：它必须仍能从宿主按名字取到，且与实现处是同一个对象
    # （不是"宿主里又留了一份副本"）。
    assert hasattr(cf, "_rearm_deferred"), (
        "`clockfire` 里取不到 `_rearm_deferred` —— `fire_due` 的调用点会 NameError")
    assert cf._rearm_deferred is cr._rearm_deferred, (
        "`clockfire._rearm_deferred` 与 `clockrearm._rearm_deferred` 不是同一个对象 —— "
        "宿主里留了第二份实现，拆分等于复制")


def test_the_new_module_is_registered_and_the_sets_are_equal():
    """登记：`clockrearm.py` 在顶层模块表里，且登记集合 == 盘上集合（多/少都红）。"""
    registry = _registry()
    disk = _top_level_on_disk()
    assert "clockrearm.py" in registry, (
        "`clockrearm.py` 没有登记进 `_AGENTFLOW_TOP_LEVEL_MODULES` —— "
        "新增顶层模块必须带一行「它为什么是一个顶层模块」的理由")
    assert registry["clockrearm.py"].strip(), "`clockrearm.py` 登记了但理由为空"
    assert set(registry) == disk, (
        "登记表与盘上顶层模块集合不相等：\\n"
        f"  盘上有、表里没有：{sorted(disk - set(registry))}\\n"
        f"  表里有、盘上没有：{sorted(set(registry) - disk)}")


def test_moving_the_function_back_reds_the_survey_reading():
    """反真空（对象）：把函数体搬回 `clockfire`，文件行数必须重新越过 800。"""
    fire_lines = len(CLOCKFIRE.read_text(encoding="utf-8").splitlines())
    moved_back = len(_moved_back_clockfire().splitlines())
    assert moved_back > 800, (
        f"搬回去只有 {moved_back} 行（现值 {fire_lines}）—— 反真空没有把 73 那个形态"
        "还原出来，第 1 条判据的绿是真空的")
    assert moved_back > fire_lines, "搬回去反而更短 ⇒ 还原动作写错了"


def test_the_threshold_count_has_teeth():
    """反真空（阈值）：同一份搬回去的文本喂进现算集合，`>800` 文件数 = 基线 + 1。"""
    sizes = _disk_sizes()
    assert "clockfire.py" in sizes, "现算集合里没有 `clockfire.py` ⇒ 判据失去对象"
    baseline = _baseline_gt800()
    assert sum(1 for n in sizes.values() if n > 800) == baseline, (
        "现盘 `>800` 文件数与基线不等 —— 这条反真空的前提已经坏了")

    sizes["clockfire.py"] = len(_moved_back_clockfire().splitlines())
    got = sum(1 for n in sizes.values() if n > 800)
    assert got == baseline + 1, (
        f"把 `_rearm_deferred` 搬回 `clockfire` 之后 `>800` 文件数仍是 {got}"
        f"（应为 {baseline + 1}）—— 阈值判据对「搬回去」没有反应，它是真空的")
