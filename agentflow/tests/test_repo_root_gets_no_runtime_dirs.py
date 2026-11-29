# -*- coding: utf-8 -*-
"""判据：跑测试不许在仓库根（`agentflow/`）留下运行时目录（`out/` / `library/`）。

## 为什么有这一条（OUTPROBE，2026-11-22）

业主读数：「`D:\\Incubator\\agentflow\\out` 怀疑在跑全量时会自动产出该文件夹，
查清为什么反复删了又出现。」R1 取证（逐条读数与复现命令见
`temp/outprobe/REPORT.md`）钉住两条会重新把目录造回来的写点：

1. `out/invalid/*.txt` —— `agent_loop._dump_invalid_reply` 拿 `self.workspace_root`
   当根，而子代理循环的 `workspace_root` 可能是空串（测试夹具没给）⇒ 改前写的是
   `Path(root or ".") / rel` ⇒ 进程 cwd。跑 pytest 时 cwd 是仓库根
   ⇒ `agentflow/out/invalid/<sid>-<role>-stepN.txt`。
2. `out/clock/state.json` —— `tools.clock_tools.register` 把 `_resolve_root` 猜出来的
   进程 cwd 设成进程缺省工作区（`clockrun.set_default_workspace`）。于是一次裸
   `build_registry()` 之后，同一进程里任何一个 `program_span`（Lean 探测、cancellation…）
   都把程序计时器的账写进仓库根的 `out/clock/`。

两处都已按三态纪律修（没有工作区 ⇒ 不猜 cwd：坏回复落系统临时目录并在事件里报绝对
路径；程序计时器如实记 `_PROGRAM_UNBOOKED`）。这一份守的是读数面：仓库根上不许有
这两个目录 —— 修法若回退，或将来又有别的测试把 cwd 当工作区，这条判据会红。

## 反真空

`test_the_guard_goes_red_on_a_planted_out_dir` 在临时目录里故意造 `out/` / `library/` /
`work/`（三格都造），断言同一只看门函数会红；`test_the_guard_is_green_on_a_clean_dir`
断言它对干净目录不红。两条合起来才说明"绿"是查过了，不是没长眼睛。

## 运行中抓现行（ROOT-DIRS-FIX，2026-11-23）

2026-11-22 20:53 那两个目录（`agentflow/library/`、`agentflow/work/`）同一微秒建出来，
且删掉之后又反复出现（2026-11-23 00:55 / 00:59 / 01:01 各一次）——只靠"跑完再看"的判据
知道脏了，却点不出是哪一条干的。肇事者是子进程：
`tests/test_cli_console_encoding.py` 的 `cli_tools` 那一格与
`tests/test_release_all.py::cli_tools_readings` 都以 `cwd=<产品根>` 跑
`python -m agentflow.cli tools`，而 `cli.py:1190` 的 `cmd_tools` 在
"`<root>/data` 已存在"时会 `st.init()` —— 产品根的 `data/` 是入库的空表 ⇒ 于是
`Store.init()` 的 `store.py:957` / `:961` 在产品根上建出 `library/` 与 `work/`
（同一毫秒，与现场读数的 birth 时间逐微秒相同），并 `touch` 了 `data/events.jsonl`。

现在有三层：

1. `tests/conftest.py` 的 `pytest_runtest_makereport` 钩子：每一条用例跑完当场对拍
   产品根上那三格与"这条开跑前"的快照，新造出来（或这个进程在产品根上 `init` 过）
   ⇒ 当场把那一条用例判红并点名；
2. 同一个文件里 `pytest_sessionfinish` 的收工兜底（防"收尾之后才出现"）；
3. 本文件这条绝对判据（"轮到我时还干净"）。

第 1 层的反真空是 `test_the_in_flight_watch_sees_a_fresh_work_dir`：拿临时根 + 快照
直接喂那个纯函数，造出 `work/` 之后必须点名 `work`、而"本来就在"的格不许报。
"""
from __future__ import annotations

import pathlib
import sys

import pytest

#: 仓库根（`agentflow/`）：`tests/` 在它下面，`src/` 也在它下面。
REPO = pathlib.Path(__file__).resolve().parents[1]

#: 跑测试之后仓库根上不许出现的运行时目录。
#:
#: 为什么是这三个：它们是产品运行的落点（`Store.init()` 建 `library/` 与 `work/`，
#: 跑一趟写 `out/`）—— 2026-11-22 落点迁移后 `work/` 成了草稿区，`init` 会建它，
#: 跑判据不该需要它们。别的目录（`data/`）是入库的空表，属于仓库内容。
RUNTIME_DIRS: tuple[str, ...] = ("out", "library", "work")

#: 仓库根上不许出现的"随手放的探针脚本"（R2：探针只许进 `temp/`）。
#:
#: 为什么要有这一条（2026-11-22 业主读数「`agentflow` 目录下有一堆 python 脚本裸露，
#: 请收编」）：当天多路取证把 19 个 `*_probe*.py` / `line2.py` / `trace2.py` 直接写在
#: 仓库根上（一小时内散出来），而根目录本应只有打包与说明文件。探针没有入口、没有
#: 引用方、也不会被任何人再跑 —— 留在根上只是噪声，且会被误当产品代码读。
LOOSE_SCRIPT_ALLOWED: tuple[str, ...] = ()


def loose_scripts(root: pathlib.Path) -> list[str]:
    """这个根下面"裸放的" `.py` 文件名（排序后返回；根上不许有）。"""
    return sorted(p.name for p in root.glob("*.py")
                  if p.name not in LOOSE_SCRIPT_ALLOWED)


def runtime_dirs(root: pathlib.Path) -> list[str]:
    """这个根下面存在的运行时目录名（排序后返回；不存在就是空表）。"""
    return sorted(name for name in RUNTIME_DIRS if (root / name).exists())


def assert_no_runtime_dirs(root: pathlib.Path) -> None:
    """仓库根（或任何"该干净的根"）上不许有运行时目录。红的时候点名根因。"""
    found = runtime_dirs(root)
    assert not found, (
        f"{root} 上出现了运行时目录 {found} —— 跑测试把工作区当成了进程 cwd。\n"
        "已知的两条写点与修法见本文件开头：\n"
        "  ① `agent_loop._dump_invalid_reply` 的根：工作区 → 会话根 → 系统临时目录，"
        "不许退回 `Path(\".\")`；\n"
        "  ② `tools.clock_tools.register` 只在拿到真工作区时才 `set_default_workspace`，"
        "没有工作区时程序计时器记 `_PROGRAM_UNBOOKED`。\n"
        "复算：`python -m pytest <那条用例> -q` 之后看仓库根；"
        "逐文件读数在 `temp/outprobe/REPORT.md`。"
    )


def test_the_repo_root_has_no_runtime_dirs() -> None:
    """主判据：此刻仓库根上没有 `out/` / `library/` / `work/`。"""
    assert_no_runtime_dirs(REPO)


def test_the_repo_root_has_no_loose_probe_scripts() -> None:
    """主判据：仓库根上不许裸放 `.py` 探针（R2：探针只许进 `temp/`）。

    改前现场（2026-11-22 16:35–16:52，一小时内）：`approvals.py` ·
    `board_probe.py` · `decl_probe.py` · `line_probe.py` · `line2.py` · `ms_probe.py` ·
    `prompt_probe{,2,3,4,5}.py` · `ref_probe.py` · `search_probe.py` ·
    `tests_probe{,2,3}.py` · `trace_probe.py` · `trace2.py` · `ws_probe.py` —— 19 个，
    全部无人引用（逐名 grep 全仓 0 命中），已收编到 `temp/probes/root-20261122/`。
    """
    found = loose_scripts(REPO)
    assert not found, (
        f"{REPO} 根上裸放了 {len(found)} 个 `.py`：{found}\n"
        "探针/一次性脚本按 R2 只许写进 `agentflow/temp/`（该目录被 .gitignore 挡住）；\n"
        "产品脚本进 `scripts/`，工具进 `tools/`，判据进 `tests/` —— 根目录只放打包与说明文件。")


def test_the_loose_script_guard_goes_red_on_a_planted_probe(tmp_path: pathlib.Path) -> None:
    """反真空：造一个裸脚本，同一只看门函数必须红（证明上面那条绿是查过了）。"""
    (tmp_path / "probe.py").write_text("print('x')\n", encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
    assert loose_scripts(tmp_path) == ["probe.py"], "看门函数没看见造出来的裸脚本"

    # 清掉之后同一只函数必须回到空（否则它是"永远红"，不是判据）
    (tmp_path / "probe.py").unlink()
    assert loose_scripts(tmp_path) == [], "干净目录上仍然报裸脚本"


def test_the_guard_goes_red_on_a_planted_out_dir(tmp_path: pathlib.Path) -> None:
    """反真空：故意造 `out/` / `library/` / `work/`，看门函数必须三格全看见。

    ROOT-DIRS-FIX（2026-11-23）之前这里只造前两格 —— 而 `RUNTIME_DIRS` 从 2026-11-22
    起就是三个（`work/` 是落点迁移之后 `Store.init()` 新加的）。只造两格 ⇒ "`work/`
    是不是真的在看"这件事没有被证明过，而现场出现的恰恰是 `library/` + `work/` 这一对。
    """
    (tmp_path / "out").mkdir()
    (tmp_path / "library").mkdir()
    (tmp_path / "work").mkdir()
    assert runtime_dirs(tmp_path) == ["library", "out", "work"], (
        f"看门函数没看见造出来的目录：{runtime_dirs(tmp_path)}")
    with pytest.raises(AssertionError) as caught:
        assert_no_runtime_dirs(tmp_path)
    message = str(caught.value)
    for name in ("out", "library", "work"):
        assert name in message, (name, message)


def test_the_guard_is_green_on_a_clean_dir(tmp_path: pathlib.Path) -> None:
    """另一半反真空：干净目录不许红（否则这条判据是"永远红"，也就不是判据）。"""
    (tmp_path / "data").mkdir()
    (tmp_path / "src").mkdir()
    assert runtime_dirs(tmp_path) == []
    assert_no_runtime_dirs(tmp_path)


def test_the_session_hook_watches_the_same_dirs() -> None:
    """口径不许分叉：conftest 的运行中钩子与本文件的 `RUNTIME_DIRS` 必须同一份。

    为什么需要这一条：2026-11-23 之前的现场正是分叉 —— 本文件守三格
    （`out` / `library` / `work`），而 `conftest.py` 的钩子只守两格（缺的正是
    `work`）。于是 `test_cli_console_encoding.py::...[cli_tools]` 在产品根上造出
    `library/` + `work/` 时，钩子的报错只点名了 `library`，`work` 那一格静默溜过去。
    两处各自维护一份字面量就一定会再分叉，所以这里逐字对拍。
    """
    import conftest as _conftest

    assert tuple(_conftest._RUNTIME_DIRS_AT_ROOT) == tuple(RUNTIME_DIRS), (
        "conftest 的运行中钩子与本文件守的不是同一批目录："
        f"钩子 {tuple(_conftest._RUNTIME_DIRS_AT_ROOT)} vs 判据 {tuple(RUNTIME_DIRS)}")
    watched = _conftest._runtime_dirs_present(REPO)
    assert sorted(watched) == sorted(RUNTIME_DIRS), (
        f"钩子实际看的根/格不对：{watched}")


def test_the_in_flight_watch_sees_a_fresh_work_dir(tmp_path: pathlib.Path) -> None:
    """反真空（运行中那一层）：新造出来的 `work/` 必须被点名，"本来就在"的不许报。

    喂的是 `conftest._appeared_runtime_dirs` 本体（钩子每一层判红走的就是它），
    不是一个平行实现；`root` 换成临时根，于是这条不需要真去动产品根。
    """
    import conftest as _conftest

    root = tmp_path / "假产品根"
    root.mkdir()
    (root / "data").mkdir()
    before = {"out": False, "library": False, "work": False}

    # 干净的时候什么都不许报（否则钩子是"永远红"，也就不是判据）
    assert _conftest._appeared_runtime_dirs(before, root=root) == []

    # 故意造 `work/`（与现场同形），必须点名 work
    (root / "work").mkdir()
    assert _conftest._appeared_runtime_dirs(before, root=root) == ["work"], (
        "钩子没看见新造出来的 work/ ⇒ 上面第 1 层判红没有对象")

    # 再喂一份"开跑前就有 work"的快照：那是"本来就脏"，不是这一趟造成的，不许再报
    assert _conftest._appeared_runtime_dirs({"out": False, "library": False,
                                             "work": True}, root=root) == []


def test_an_invalid_reply_lands_in_the_workspace_not_the_cwd(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """坏回复的证据落在工作区里；进程 cwd 那边一份都不许多。

    这一条钉的是 `_dump_invalid_reply` 的正常面：给了工作区就写工作区（相对路径回给
    事件），与"跑这一趟的目录"无关。
    """
    from agentflow.agent_loop import _dump_invalid_reply

    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    ws = tmp_path / "ws"
    ws.mkdir()
    monkeypatch.chdir(elsewhere)

    rel = _dump_invalid_reply(str(ws), "sid-1", 0, "这不是 JSON", "A")
    assert rel == "out/invalid/sid-1-A-step0.txt", rel
    assert (ws / rel).read_text(encoding="utf-8") == "这不是 JSON"
    assert not (elsewhere / "out").exists(), "证据被写进了进程 cwd，而不是工作区"


def test_an_invalid_reply_without_a_workspace_does_not_fall_back_to_the_cwd(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """没有工作区时不许退回 cwd：证据仍在（三态），但落点不在跑这一趟的目录里。

    改前这一支是 `Path(root or ".") / rel` ⇒ 跑 pytest 时写进仓库根
    `out/invalid/run-M-step0.txt` 这一族（`temp/outprobe/REPORT.md` 的现场读数）。
    """
    from agentflow.agent_loop import _dump_invalid_reply

    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)

    reported = _dump_invalid_reply("", "sid-2", 0, "坏回复", "M")
    assert reported, "没有工作区时把证据丢了（三态纪律：'没解析出来'必须留下原文）"
    written = pathlib.Path(reported)
    assert written.is_absolute(), f"没有工作区时报告了一个相对路径：{reported}"
    assert written.is_file() and written.read_text(encoding="utf-8") == "坏回复"
    assert not (elsewhere / "out").exists(), "没有工作区时又退回了进程 cwd"
    written.unlink(missing_ok=True)


def test_a_bare_registry_does_not_poison_the_process_default_workspace(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """裸 `build_registry()`（没有 store / root）不许把进程 cwd 设成缺省工作区。

    这一条钉的是 `out/clock/state.json` 那条链：改前 `clock_tools.register` 无条件
    `set_default_workspace(_resolve_root(...))`，而 `_resolve_root` 在三个来源都没有时
    退到 `Path.cwd()` ⇒ 一次裸装配之后，同一进程里后面任何 `program_span` 都把账写进
    仓库根。修法：只在这三者真给了工作区时才设；否则留空（程序计时器记 unbooked）。
    """
    from agentflow import clock as CLK
    from agentflow.tools import build_registry

    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    ws = tmp_path / "ws"
    ws.mkdir()
    monkeypatch.chdir(elsewhere)
    CLK.set_default_workspace(None)
    try:
        build_registry()
        assert CLK.current_workspace() == "", (
            f"裸装配把进程缺省工作区设成了 {CLK.current_workspace()!r}（改前是进程 cwd）")

        # 反真空（同一条链的另一半）：真给了工作区 ⇒ 缺省必须设上，且程序计时器
        # 真的把账落到那个工作区的 `out/clock/` 里。
        build_registry(workspace_root=str(ws))
        assert CLK.current_workspace() == str(ws.resolve()), (
            f"给了工作区却没设上：{CLK.current_workspace()!r}")
        with CLK.program_span(program="noop", argv=["noop"],
                              workspace=(CLK.current_workspace() or None),
                              where="tests/test_repo_root_gets_no_runtime_dirs.py"):
            pass
        assert (ws / "out" / "clock" / "state.json").is_file(), (
            "程序计时器没把账写进给出的工作区 ⇒ 上面那条'不许猜 cwd'的判据没有对象")
        assert not (elsewhere / "out").exists(), "记账跑到了进程 cwd 那边"
    finally:
        CLK.set_default_workspace(None)
