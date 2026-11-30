# -*- coding: utf-8 -*-
"""「审阅型项目」这个概念已经不存在 —— 这一份钉住删除的两端。

## 文件名是历史，内容是反的

2026-10-13 这个文件原本钉的是 `projects` 里那条"正常地建一个审阅型项目"的通道：一个
构造函数（初始化 + 铺论文）+ 一个把外部论文铺成 `source/` 只读基线与
`out/package/main.tex` 可改副本的函数 + `project create --paper`。

2026-12-01 业主裁定那套特化「完全僵化且多余」：

> 「在已有文件夹上初始化完毕后，M 根据用户提示词指示会读那些被点名的文件并自主做出
> 行动判断，所以那套特化动作是完全僵化且多余的。」

所以本文件今天钉的是相反的事（名字留着是为了让"当年为它建的判据去哪了"可追溯）：

| # | 判据 | 红的那一端（反真空） |
|---|---|---|
| a | `projects.py` 里没有任何名字带 `review` / `seed_source` / `paper` 词根的函数 | 往同一份源码塞一个 `def paper_seed_helper(...)` ⇒ 这条红 |
| b | 任何子命令的 parser 里都没有 `--paper`，`project run` 的 Namespace 也没有 `paper` 属性 | 把 `--paper` 塞回 `project` 组 ⇒ 这条红（同一个 parser 对象上现塞现测） |
| c | `project create` 不给论文也能建成（标记 + 项目卡 + `data/`），退出 0 | 改回"必须 `--paper`" ⇒ 退出 2、这条红 |
| d | 一般能力没被削弱：用户自建文件夹里已有文件 ⇒ 收编，一个字节不动、逐条进 `user_files` | 删掉 `adopt_project` 的收编 ⇒ 这条红 |

为什么 a 不直接写那两个函数名：写成名字就成了"全仓仍有这个名字"，而这一路的口径是
全仓 0 次（`temp/despecialize-d1d2/REPORT.md` 判据 b）。a 用"函数名的词根"判，
比字面匹配更强：改个名再塞回来照样红。
"""
from __future__ import annotations

import argparse
import ast
import io
import json
import pathlib
from contextlib import redirect_stderr, redirect_stdout

import pytest

from agentflow import cli
from agentflow import projects as P

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"


# ---------------------------------------------------------------- a 实现面
def _function_names(source: str) -> set[str]:
    """`source` 里所有函数定义的名字（不碰函数体：只判"有没有这个口子"）。"""
    tree = ast.parse(source)
    return {node.name for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}


def _specialized_names(names: set[str]) -> list[str]:
    """名字里带"审阅 / 播种外部论文"词根的那些 —— 这套特化在 `projects` 的形态就是它们。"""
    return sorted(n for n in names
                  if any(root in n for root in ("review", "seed_source", "paper")))


def test_projects_has_no_review_or_seed_paper_entry() -> None:
    """a：`projects.py` 里一个带 `review` / `seed_source` / `paper` 词根的函数都没有。"""
    names = _function_names((_SRC / "agentflow" / "projects.py").read_text(encoding="utf-8"))
    got = _specialized_names(names)
    assert got == [], f"projects 里还留着这套特化的入口：{got}"


def test_the_name_scan_would_catch_one_put_back() -> None:
    """a 的反真空：塞回一个（换个近名）⇒ 同一个谓词必须看得见。"""
    injected = "def paper_seed_helper(project, paper):\n    return None\n"
    assert _specialized_names(_function_names(injected)) == ["paper_seed_helper"]


# ---------------------------------------------------------------- b CLI 面
def _parsers(parser: argparse.ArgumentParser,
             path: tuple[str, ...] = ()):
    """深度遍历：`(子命令路径, 它的 parser)` 逐条给出（含顶层）。"""
    yield path, parser
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for name, sub in action.choices.items():
                yield from _parsers(sub, path + (name,))


def _paper_options(parser: argparse.ArgumentParser) -> list[tuple[tuple[str, ...], str]]:
    """任何子命令里只要有一根 `--paper`，就逐条点名（路径 + 选项串）。"""
    return [(path, opt) for path, sub in _parsers(parser)
            for action in sub._actions for opt in action.option_strings
            if "paper" in opt]


def _subparser(parser: argparse.ArgumentParser, name: str) -> argparse.ArgumentParser:
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction) and name in action.choices:
            return action.choices[name]
    raise AssertionError(f"没有这个子命令组：{name}")


def test_no_subcommand_takes_a_paper_flag() -> None:
    """b：36 个子命令（含嵌套）一个 `--paper` 都没有；`project run` 的 Namespace 也没这属性。"""
    parser = cli.build_parser()
    got = _paper_options(parser)
    assert got == [], f"还有子命令收 --paper：{got}"
    ns = parser.parse_args(["project", "run", "--name", "probe", "--projects-dir", "T"])
    assert not hasattr(ns, "paper"), "parser 已经没有 --paper，Namespace 里不该还有 paper"
    for argv in (["project", "run", "--paper", "x.pdf"],
                 ["project", "create", "--paper", "x.pdf"]):
        with pytest.raises(SystemExit) as exc:
            parser.parse_args(argv)
        assert int(exc.value.code or 0) == 2, (argv, exc.value.code)


def test_a_paper_flag_put_back_is_caught() -> None:
    """b 的反真空：把 `--paper` 塞回 `project` 组 ⇒ 同一条判据当场红。"""
    parser = cli.build_parser()
    _subparser(parser, "project").add_argument("--paper", default=None)
    got = _paper_options(parser)
    assert got == [(("project",), "--paper")], f"塞回之后判据看不见它 ⇒ b 是假绿：{got}"


# ---------------------------------------------------------------- c 行为面
def _run(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    try:
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main(argv)
    except SystemExit as exc:
        code = int(exc.code or 0)
    return int(code), out.getvalue(), err.getvalue()


def test_project_create_needs_no_paper(tmp_path: pathlib.Path) -> None:
    """c：`project create` 不给论文也建成 —— 它就是"建一个工作区（不跑模型）"。"""
    root = tmp_path / "ws"
    root.mkdir()
    code, out, err = _run(["project", "create", "--projects-dir", str(root),
                           "--name", "p-t1"])
    assert code == 0, (code, out, err)
    proj = root / "p-t1"
    assert (proj / ".agentflow-workspace").is_file(), "没有工作区标记 ⇒ classify 认不出它"
    assert (proj / "project.json").is_file(), "没有项目卡 ⇒ project list / 产物归属接不上"
    assert (proj / "data").is_dir(), "骨架没铺（data/）"
    # 不再有任何"铺论文"的残留落点：这一类工作区没有 source/、也没有可改副本
    assert not (proj / "source").exists(), "source/ 基线是这个概念的一部分，不该再被建出来"
    assert not (proj / "out" / "package" / "main.tex").exists(), "没人铺可改副本了"


# ---------------------------------------------------------------- d 一般能力（保留）
def test_a_user_made_folder_with_loose_files_is_adopted_not_refused(
        tmp_path: pathlib.Path) -> None:
    """d：用户自己在 `projects/` 里建文件夹、丢几个文件进去 —— 这是正常用法，系统要收编。

    业主 2026-10-13 的原话：「有时候用户会自己在 projects 里建文件夹，然后把几个文件
    丢进去，就用系统开始工作的」；2026-11-30：「一律扫一遍，没重名则静默初始化，有则提醒，
    确认后补缺」。这就是裁定要保留的那条一般能力：原有文件一个字节都不动，且逐条记进
    项目卡（`user_files`）—— 之后由 M 按提示词去读被点名的文件、自己判断做什么。
    """
    ws = tmp_path / "ws"
    proj = ws / "my-review"
    proj.mkdir(parents=True)
    (proj / "论文.pdf").write_bytes(b"%PDF-1.4 user dropped this\n")
    (proj / "我的笔记.txt").write_text("别动我\n", encoding="utf-8")
    (proj / "数据.csv").write_text("x,y\n1,2\n", encoding="utf-8")
    before = {p.name: p.read_bytes() for p in proj.iterdir()}

    res = P.adopt_project(ws, name="my-review")

    assert sorted(res["adopted"]) == ["我的笔记.txt", "数据.csv", "论文.pdf"], res
    for name, raw in before.items():
        assert (proj / name).read_bytes() == raw, f"用户的文件不许被改：{name}"
    assert (proj / "data").is_dir() and (proj / "project.json").is_file(), "骨架要铺上"
    names = [u["name"] for u in res["card"].get("user_files", [])]
    # 顺序是 `_scan_loose_entries` 的 `Path.name` 码点序（排序规则本身不归这条判据钉）；
    # 这里钉的是"三条都在、且项目卡的顺序与这次扫描的 `loose` 同序"。
    assert sorted(names) == sorted(["论文.pdf", "我的笔记.txt", "数据.csv"]), names
    assert names == [u["name"] for u in res["fill"]["loose"]], names
    # 严格口径仍然可用（给"我要一个干净落点"的调用方），但只在那时拒
    clean = ws / "another"
    clean.mkdir()
    (clean / "x.txt").write_text("x\n", encoding="utf-8")
    with pytest.raises((P.ProjectExists, P.ProjectNotAWorkspace, ValueError)):
        P.resolve(ws, "another", start="cold")
    assert (clean / "x.txt").is_file(), "被拒之后不许动别人的文件"
    assert not (clean / "data").exists(), "被拒之后不许凭空建 data/"


def test_the_adopted_card_records_bytes_and_mtime(tmp_path: pathlib.Path) -> None:
    """d 的读数面：项目卡记的是那一刻的名字 / 字节数 / mtime_ns（不是空壳条目）。"""
    ws = tmp_path / "ws"
    proj = ws / "handmade"
    proj.mkdir(parents=True)
    (proj / "笔记.md").write_text("三个字", encoding="utf-8")
    res = P.adopt_project(ws, name="handmade")
    entry = (res["card"].get("user_files") or [])[0]
    assert entry["name"] == "笔记.md", entry
    assert entry["bytes"] == (proj / "笔记.md").stat().st_size == len("三个字".encode("utf-8")), entry
    assert isinstance(entry.get("mtime_ns"), int) and entry["mtime_ns"] > 0, entry
    assert entry["kind"] == "file", entry
    card = json.loads((proj / "project.json").read_text(encoding="utf-8"))
    assert card["user_files"] == res["card"]["user_files"], "落盘的项目卡就是读回来的那一份"
