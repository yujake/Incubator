# -*- coding: utf-8 -*-
"""判据：两条自检的产物落在临时目录，且 demo 树退场之后不许被它们（或任何人）长回来。

## 这个文件的历史与 2026-11-22 的口径变化

它原先守的是"跑过那两条 demo 自检之后，`demo/selftest/` 必须是干净的"：
`src/agentflow/extract.py` 与 `src/agentflow/llm.py` 的 `__main__` 块曾按
`Path(__file__).resolve().parents[2] / "demo" / "selftest"` 写 `sample.pdf` / `blank.pdf` /
`nope.docx`，跑一次脏一次（实测两行 `M demo/selftest/*.pdf`，还被顺手提进过一次
不相干的提交）。2026-10-26 的修法是把写者改成 `tempfile.mkdtemp()`。

2026-11-22 业主裁定 DEMORETIRE：`agentflow/demo/` 整条线退场（模块 + 产物 + 夹具）。
⇒ `demo/selftest/` 这个目录不再存在，"量它脏不脏"这件事的对象没了；`git status --
demo/selftest` 永远返回空，继续留着它只会变成一条恒绿（跑也绿、不跑也绿）。所以：

- 静态那一半保留（它是"写者回退成写仓库"的钉子，与目录在不在无关）：
  `extract.py` / `llm.py` 的 `__main__` 块必须用 `tempfile.mkdtemp()`，且里面不许再出现
  `demo` / `selftest` 这两段路径分量；
- 读数那一半翻面：从"`demo/selftest` 不脏"改成"`agentflow/demo` 真的不在了"——
  路径断言 + `git ls-files` 索引断言（索引那一半更强：盘上删了但还留在索引里，
  下一次提交就把它带回来）；
- 正控那一半保留并改口径：真跑那两条自检，退出码必须 0，且跑完之后 `demo` 树
  仍然不存在 —— 它证明"自检不会把 demo 目录长回来"，而不是只证明路径改成了临时目录。

三态纪律不变：git 起不来 / 不在仓库里 / 自检退出码非 0 = 没查成，判红（不是跳过、
也不是通过）。原先那半个 `git status` 解析器（`dirty_paths`）随对象一起删了：
它服务的读数是 `demo/selftest` 的脏文件清单，那条读数今天没有对象。
"""

from __future__ import annotations

import ast
import os
import pathlib
import subprocess
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
SRC = REPO / "src" / "agentflow"

#: 曾经会写 `demo/selftest/` 的那两个模块。逐条点名：新加一个也得在这里登记一行。
WRITERS: tuple[str, ...] = ("extract.py", "llm.py")

#: DEMORETIRE 删掉的整棵树（相对 `agentflow/`）。判据按它断言"不在"。
RETIRED_TREE = "demo"


def _parse(module: str) -> ast.Module:
    path = SRC / module
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def _main_block(module: str) -> ast.If:
    """取出 `if __name__ == "__main__":` 那一块（没有就红 —— 没查成不是通过）。"""
    for node in _parse(module).body:
        if not isinstance(node, ast.If):
            continue
        test = node.test
        if not (isinstance(test, ast.Compare) and isinstance(test.left, ast.Name)
                and test.left.id == "__name__"):
            continue
        return node
    raise AssertionError(
        f"{module} 里没有 `if __name__ == \"__main__\":` 块 —— 这条判据要量的东西不见了："
        "要么自检被搬走（那就改这里），要么它换了形态（那就改下面那两半）"
    )


def _strings(node: ast.AST) -> set[str]:
    return {n.value for n in ast.walk(node)
            if isinstance(n, ast.Constant) and isinstance(n.value, str)}


def _git_ls_files(*paths: str) -> str:
    """仓库里这几个路径的索引读数；git 起不来或不在仓库里 ⇒ 判"没查成"。"""
    try:
        proc = subprocess.run(
            ["git", "ls-files", "--", *paths],
            cwd=str(REPO), capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=120,
        )
    except (OSError, subprocess.SubprocessError) as exc:   # git 不在这台机器上
        pytest.fail(
            f"没查成：起不了 git（{type(exc).__name__}: {exc}）⇒ 这一条判据今天没有读数。"
            "三态纪律：没查成不算通过")
    if proc.returncode != 0:
        pytest.fail(
            "没查成：`git ls-files -- "
            f"{' '.join(paths)}` 退出码 {proc.returncode} ⇒ 这一条判据今天没有读数。"
            f"stderr：{(proc.stderr or '')[-400:]}")
    return proc.stdout or ""


def test_the_two_demo_selfchecks_write_into_a_temp_dir_not_the_repo() -> None:
    """静态那一半：两条自检的落点必须是临时目录，且不再指向仓库里的 `demo/selftest`。

    改前这一半钉的是相反的事实（"落点就是仓库里的 `demo/selftest`，路径从 `__file__`
    算出来"）。2026-10-26 改写成临时目录之后，这一半跟着翻面；2026-11-22 demo 树退场，
    这一半不翻（它守的是写者，不是目录）：谁把落点改回仓内目录，这一条当场红。
    """
    seen: dict[str, set[str]] = {}
    for module in WRITERS:
        block = _main_block(module)
        got = _strings(block)
        assert {"sample.pdf", "blank.pdf"} <= got, (
            f"{module} 的 `__main__` 块里找不到那两份产物的文件名：{sorted(got)}")
        attrs = {n.func.attr for n in ast.walk(block)
                 if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)}
        assert "mkdtemp" in attrs, (
            f"{module} 的 `__main__` 块里没有 `tempfile.mkdtemp(...)` —— "
            "自检的产物必须落到临时目录"
            f"（这一块里见到的属性调用：{sorted(attrs)}）")
        assert "save" in attrs, (
            f"{module} 的 `__main__` 块里没有 `save(...)` 调用 —— 它已经不写那两份 PDF 了？"
            f"（这一块里见到的属性调用：{sorted(attrs)}）")
        assert "demo" not in got and "selftest" not in got, (
            f"{module} 的 `__main__` 块里又出现了 `demo` / `selftest` 这两段路径分量："
            f"{sorted(got)} —— 自检写回仓库就会跑一次脏一次（这条判据的存在理由）")
        seen[module] = got
    # 两个模块各写各的，但它们写的是同两份文件 —— 这一点也要在读数上分得开。
    assert len(seen) == len(WRITERS), seen


def test_the_retired_demo_tree_is_gone_from_disk_and_from_the_index() -> None:
    """读数那一半（2026-11-22 翻面）：`agentflow/demo/` 不在盘上，也不在索引里。

    为什么两半都要：只查盘上，下一次 `git checkout` 会把它带回来；只查索引，
    盘上那份旧产物可以一直挂着被别的判据读（`test_verify_snapshot` 改前正是
    把 `demo/run` 当三个真实工作区之一）。业主裁的是"含产物与夹具一并退场"。
    """
    disk = REPO / RETIRED_TREE
    assert not disk.exists(), (
        f"`{disk}` 还在盘上 —— demo 的产物/夹具在 DEMORETIRE（2026-11-22）里删了；"
        "它当年由 `run_demo` 生成，今天没有生成器，留着就是半套")
    listed = _git_ls_files(f"agentflow/{RETIRED_TREE}")
    assert listed.strip() == "", (
        f"`git ls-files -- agentflow/{RETIRED_TREE}` 还有 {len(listed.splitlines())} 条："
        f"{listed.splitlines()[:5]}…（索引里留着 ⇒ 下一次提交把它带回来）")


def test_running_the_two_selfchecks_leaves_the_retired_demo_tree_absent(
        tmp_path: pathlib.Path) -> None:
    """正控：真跑那两条自检（退出码 0），跑完之后 `demo` 树仍然不存在。

    为什么要真跑：静态那一半只能证明"路径写成临时目录了"，证明不了"跑起来真的没写进
    仓库"。改前这一条量的是 `git status -- demo/selftest`；对象退场之后它改成量
    "`demo` 目录有没有被长回来"—— 同样的两条自检、同样的 cwd=tmp_path，退出码非 0 判红
    （自检没跑成 = 这一条没有读数），不是跳过。
    """
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1",
           "PYTHONPATH": str(REPO / "src")}
    for module in WRITERS:
        mod = module[:-3]
        r = subprocess.run([sys.executable, "-m", f"agentflow.{mod}"], cwd=str(tmp_path),
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", env=env, timeout=600)
        out = (r.stdout or "") + (r.stderr or "")
        assert r.returncode == 0, f"`python -m agentflow.{mod}` 退出码 {r.returncode}：{out[-800:]}"
    resurrected = REPO / RETIRED_TREE
    assert not resurrected.exists(), (
        f"跑过那两条自检之后 `{resurrected}` 又出现了 —— 自检的落点又指回仓库：\n"
        f"  {sorted(p.relative_to(REPO).as_posix() for p in resurrected.rglob('*'))[:10]}\n"
        "  治的地方是写者（产物落到 `tempfile.mkdtemp()`），不是跑完再删")
