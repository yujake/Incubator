"""CLIFIX ①–③ 的判据：缺省工作区一处真身 / 帮助文案 == 现算值 / 模式词一处算。

现场（2026-11-21，`temp/userguide-cli/REPORT-USERGUIDE-CLI.md` §4.1–4.4，真机实测）：

| 坑 | 改前读数 | 本文件钉的口径 |
|---|---|---|
| ① `--root` 缺省两套 | `cd <空目录>; init` ⇒ 建在 cwd；紧接着 `status` ⇒ `工作区 D:\\Incubator\\agentflow`（`DEFAULT_ROOT`）—— "建好了却看不见" | 读写工作区的子命令只由 `default_workspace_root()` 算缺省；`init` 与 `status` 读同一份盘 |
| ② `--projects-dir` 的帮助 | `start` 写"缺省 `<root>/projects`"（两处都不给时其实是 `D:\\Incubator\\projects`）；`budget` 写"与 start 同一条口径"（它根本不看 `--root`） | 帮助里的绝对路径 == `projects.DEFAULT_PROJECTS_DIR`；`start` 两条分支、`project`/`budget` 一条 |
| ③ `--dry-run --json` 的 `mode` | `--mode research` ⇒ 横幅 `research（十角色循环）` / JSON `"role"` | 横幅与 JSON 都读 `_mode_word(spec)` ⇒ `research` |

a–d 四条对应上面三行；d 是 a 的反真空：把接线打桩回"两套"⇒ a 的断言必红
（打桩的是调用点，不是那个唯一函数 —— 那正是改前的形态）。
"""

from __future__ import annotations

import argparse
import inspect
import json
import pathlib
import re

import pytest

from agentflow import cli
from agentflow import projects as P


# ---------------------------------------------------------------- 小工具


def _squash(text: str) -> str:
    """帮助文本按终端宽度折行 —— 比较前只压掉空白（顺序与字符都不改）。"""
    return re.sub(r"\s+", "", text)


def _sub_help(name: str) -> str:
    """某个子命令自己的 `--help` 全文（走 `build_parser`，不起进程）。"""
    parser = cli.build_parser()
    sub = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    return sub.choices[name].format_help()


def _root_helps(parser: argparse.ArgumentParser) -> list[str]:
    """这张命令表里所有 `--root` 的 help 文本（含子 parser / 子子 parser 里那几格）。"""
    out = [str(a.help or "") for a in parser._actions
           if a.dest == "root" and "--root" in (a.option_strings or ())]
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for sub in action.choices.values():
                out.extend(_root_helps(sub))
    return out


def _console_root(argv: list[str], capsys: pytest.CaptureFixture[str]) -> tuple[int, pathlib.Path]:
    """跑一条命令，读它打出来的「工作区 <绝对路径>」那一行。"""
    code = int(cli.main(argv))
    out = capsys.readouterr().out
    got = re.search(r"工作区\s+(\S+)", out)
    assert got, f"这条命令没有打出「工作区」那一行：\n{out}"
    return code, pathlib.Path(got.group(1))


# ================================================================ a 同一份盘


def test_a_status_in_an_empty_directory_reads_that_directory(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str]) -> None:
    """a（夹具一）：`cd <空目录>; status` ⇒ 缺省就是那个目录，不是代码检出目录。

    改前：这里打出来的是 `D:\\Incubator\\agentflow`（`make_store` 的 `DEFAULT_ROOT`），
    而同一目录里 `init` 会建在 cwd —— 用户按 `init` 的读数去 `status`，看到的是另一份盘。
    """
    ws = tmp_path / "空目录"
    ws.mkdir()
    monkeypatch.chdir(ws)

    code, printed = _console_root(["status"], capsys)
    assert code == 0
    assert printed == ws.resolve(), (
        "`status` 的缺省工作区不是 cwd（改前 = DEFAULT_ROOT = 代码检出目录）")
    assert (ws / "data" / "tasks.json").is_file(), (
        "读数说落在 cwd，盘上却没有 cwd/data/ —— 读数与落点不是同一处")


def test_a_init_and_status_land_on_the_same_workspace(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str]) -> None:
    """a（夹具二）：`init` 建在哪，紧跟的 `status` 就读哪（"建好了看不见"的反面）。

    另外两条：`--root` 仍然压过缺省；`stats` / `status-report` / `submit` 这些此前走
    `make_store` 或自己算 `DEFAULT_ROOT` 的入口，现在与 `init` 同一处（见 a3）。
    """
    ws = tmp_path / "我的项目"
    ws.mkdir()
    monkeypatch.chdir(ws)

    assert cli.main(["init"]) == 0
    init_out = capsys.readouterr().out
    assert str(ws.resolve()) in init_out, init_out
    assert (ws / "data").is_dir()

    code, printed = _console_root(["status"], capsys)
    assert code == 0 and printed == ws.resolve(), (
        f"init 落在 {ws.resolve()}，status 却读 {printed}")

    other = tmp_path / "别处"
    code, printed = _console_root(["--root", str(other), "status"], capsys)
    assert code == 0 and printed == other.resolve(), "--root 没有再压过缺省"


def test_a_the_default_workspace_has_one_body(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """a（结构面）：缺省工作区的算法只有一处；所有入口都调它（打桩一处，全处跟着变）。

    两半缺一不可：
    1. 源码级：`cli.py` 里"返回进程当前目录"的那一句只许出现一次 —— 改前它在
       `_root_of` 里，`make_store` / `_target_workspace` / `stats` / `status-report` 各写了
       第二份（`DEFAULT_ROOT`），于是一次修复只修了一半；
    2. 行为级：把 `default_workspace_root` 换成哨兵之后，`_root_of` / `make_store` /
       `_target_workspace` 三个入口全部跟着走哨兵 —— 任何一个自己算一次，这一条就红。
    """
    src = pathlib.Path(inspect.getfile(cli)).read_text(encoding="utf-8")
    assert src.count("Path.cwd()") == 1, (
        "`cli.py` 里出现多处 `Path.cwd()` ⇒ 缺省工作区又长出了第二套算法")

    sentinel = tmp_path / "哨兵"
    monkeypatch.setattr(cli, "default_workspace_root", lambda: sentinel)
    assert cli._root_of(argparse.Namespace(root=None)) == sentinel
    assert cli.make_store(None).root == sentinel
    spec = cli.RunSpec(mode=cli.MODE_TOPIC)
    root, _project = cli._target_workspace(spec, argparse.Namespace(root=None))
    assert root == sentinel, "`start`/`run` 的落点没有走那唯一一处缺省"


def test_d_wiring_the_old_two_defaults_back_makes_a_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str]) -> None:
    """d 反真空：把接线打桩回"两套"⇒ a 那条断言（printed == cwd）必红。

    打桩的是调用点（`make_store` 的缺省那一侧），不是 `default_workspace_root` ——
    改前的形态正是"`init` 走 cwd、`status` 走另一个缺省"，而不是"两个函数各算一次"。
    第二个缺省故意用临时目录而不是真的 `DEFAULT_ROOT`：这一条问的是"a 分辨得出两处盘"，
    没必要为它往代码检出目录里写一个 `data/`。
    """
    ws = tmp_path / "空目录"
    ws.mkdir()
    other = tmp_path / "第二个缺省"
    monkeypatch.chdir(ws)

    real = cli.make_store

    def _two_defaults(root=None):
        """复刻 ① 之前：显式 `--root` 照用，不给就落到别处（改前是 DEFAULT_ROOT）。"""
        return real(root if root else other)

    monkeypatch.setattr(cli, "make_store", _two_defaults)
    assert cli.main(["init"]) == 0, "init 显式把 root 交给 make_store，这一档不该被桩影响"
    assert (ws / "data").is_dir()
    capsys.readouterr()

    code, printed = _console_root(["status"], capsys)
    assert code == 0
    assert printed == other.resolve(), "桩没生效：`status` 仍然读 cwd"
    assert printed != ws.resolve(), (
        "打桩回两套之后 a 的断言仍然成立 ⇒ 那条判据是真空的")


# ================================================================ b 帮助 == 现算


def test_b_the_root_help_states_the_computed_default(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """b：`--root` 的帮助里那个绝对路径 == 代码现算值（机器对拍，不靠人读）。

    比的是"帮助里那一句"与"`default_workspace_root()` 的返回值"，用一个临时 cwd 当
    判别器：换个目录再跑，两边一起变 —— 只有同源才会这样。
    """
    monkeypatch.chdir(tmp_path)
    expected = str(tmp_path.resolve())
    assert cli.default_workspace_root() == tmp_path.resolve()

    top = _squash(cli.build_parser().format_help())
    assert _squash(cli._root_default_sentence()) in top, "顶层 --root 的帮助没写现算的缺省"
    assert expected in top, f"顶层 --root 的帮助里没有现算的绝对路径 {expected}"

    # 每一处 `--root`（顶层 / `start` / `stats <量>`）都必须说同一个绝对路径 ——
    # 改前它们说的不是同一件事（顶层说 DEFAULT_ROOT，`start` 说"与顶层同义"而实际是 cwd）。
    helps = _root_helps(cli.build_parser())
    assert len(helps) >= 3, f"--root 的帮助格只剩 {len(helps)} 个（表变了？）"
    for text in helps:
        flat = _squash(text)
        assert expected in flat, f"某处 --root 的帮助没写同一个绝对路径：{text}"
        assert "当前工作目录" in flat, f"某处 --root 的帮助没写「缺省 = 当前工作目录」：{text}"
        assert "DEFAULT_ROOT" not in flat, f"某处 --root 还在说旧缺省（DEFAULT_ROOT）：{text}"

    # 帮助里的字面量与"真跑一次"的落点是同一处（不是只在文案里相等）
    assert cli._root_of(argparse.Namespace(root=None)) == tmp_path.resolve()


def test_b_projects_dir_help_states_the_real_default(
        tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    """b：`--projects-dir` 的帮助 == 真实的缺省链（四处口径，逐条机器断言）。

    改前三句各错一处：
    - `start`：写"缺省 `<root>/projects`"，但只有给了 `--root` 才如此，
      两处都不给时是 `projects.DEFAULT_PROJECTS_DIR`（本机 `D:\\Incubator\\projects`）；
    - `project`：只写"由本包位置推出"，没有绝对路径，也没说 `--root` 不参与；
    - `budget`：抄了 start 那句"与 start 同一条口径"，而它根本不读 `--root`。
    """
    # 夹具前提：conftest 把 AGENTFLOW_SETTINGS 钉到不存在的文件、并清掉 AGENTFLOW_PROJECTS_DIR
    assert P.projects_dir(None) == P.DEFAULT_PROJECTS_DIR, (
        f"这条判据要一个干净的缺省链，现在算出来的是 {P.projects_dir(None)}")
    default = str(P.DEFAULT_PROJECTS_DIR.resolve())

    for name in ("start", "project", "budget"):
        text = _squash(_sub_help(name))
        assert default in text, f"{name} --projects-dir 的帮助没写真实缺省的绝对路径 {default}"
        assert P.ENV_PROJECTS_DIR in text, f"{name} 的帮助没写环境变量那一档"
        assert "workspace.projects_dir" in text, f"{name} 的帮助没写设置文件那一档"

    start = _squash(_sub_help("start"))
    assert "<root>/projects" in start, "start 的 `--root` 分支（<root>/projects）没写"
    for name in ("project", "budget"):
        text = _squash(_sub_help(name))
        assert "<root>/projects" not in text, (
            f"{name} 从不读 --root，它的帮助里不许再写「缺省 <root>/projects」")

    # 行为面：start 的两条分支与帮助逐字对应
    ws = tmp_path / "ws"
    assert cli.main(["--root", str(ws), "start", "--project", "p1", "--task", "t",
                     "--dry-run", "--json"]) == 0
    with_root = json.loads(capsys.readouterr().out)
    assert pathlib.Path(with_root["project"]["path"]) == ws.resolve() / "projects" / "p1", (
        "给了 --root ⇒ <root>/projects（帮助里第一分支）")

    assert cli.main(["start", "--project", "clifix-default-probe", "--task", "t",
                     "--dry-run", "--json"]) == 0
    no_root = json.loads(capsys.readouterr().out)
    assert pathlib.Path(no_root["project"]["path"]) == P.projects_dir(None) / "clifix-default-probe", (
        "两处都不给 ⇒ 帮助里那个绝对缺省（不是 cwd，也不是 <cwd>/projects）")
    assert pathlib.Path(no_root["project"]["path"]).parent == P.DEFAULT_PROJECTS_DIR.resolve()


# ================================================================ c 模式词一处算


def test_c_the_mode_word_is_the_same_in_the_banner_and_the_json(
        tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    """c：`--dry-run` 的横幅与 `--json` 的 `mode` 是同一个词（`--mode research` ⇒ `research`）。

    改前 `--mode research` 的横幅写 `research（十角色循环）`、JSON 写 `"role"`
    （`spec.research` 与 `spec.mode` 是两格，两处各取一格）。四档逐一比，不只比 research。
    """
    ws = tmp_path / "ws"
    cases = (
        (["--mode", "research"], "research"),
        (["--mode", "role", "--role", "M"], "role"),
        (["--mode", "topic"], "topic"),
        (["--mode", "project"], "project"),
    )
    for mode_args, want in cases:
        base = ["start", *mode_args, "--task", "t", "--root", str(ws), "--dry-run"]

        assert cli.main([*base, "--json"]) == 0
        doc = json.loads(capsys.readouterr().out)
        assert doc["mode"] == want, (mode_args, doc["mode"], want)

        assert cli.main(base) == 0
        out = capsys.readouterr().out
        row = next((line for line in out.splitlines() if "模式" in line), "")
        got = re.search(r"模式\s+(\S+)", row)
        assert got, f"横幅里没有「模式」那一格：\n{out}"
        assert got.group(1).split("（")[0] == want == doc["mode"], (
            f"横幅 {got.group(1)!r} 与 JSON {doc['mode']!r} 不是同一个词")
