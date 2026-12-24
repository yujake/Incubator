# -*- coding: utf-8 -*-
"""判据：`agentflow tools` 是只读普查 —— 在产品根（`data/` 存在处）上跑不许写工作区。

## 为什么有这一条（ROOT-DIRS-FIX / CLI-TOOLS-SIDEEFFECT，2026-11-23）

`cmd_tools` 的 docstring 写着「不读不写工作区文件」，而它的缺省工作区 =
进程 cwd（`cli.default_workspace_root()`）。改前它还有这么两行：

```python
if (root / "data").is_dir():
    st.init()          # store.py 的 init：mkdir data/ library/ work/ + 建表 + touch events
```

于是「只读命令」在产品根（`data/` 是入库的空表）上跑一次，`Store.init()` 就在
产品根上建出 `library/` 与 `work/`（同一毫秒，现场 birth 时间对得上），并
`touch` 了 `data/events.jsonl`。测试侧那两个惯犯
（`test_cli_console_encoding.py` 的 `cli_tools` 那组参数化 / `tools/verify_role_specs.py::live_tool_face`）
已经改成在空临时 cwd 里跑，可是产品级残留仍在：任何从产品根敲这条命令的人
（或脚本）都会留下那片目录。

## 这一条钉三件事

1. 不写：把产品根布局（`data/` 整套空表）复制到临时目录，以它为 cwd 跑
   `python -m agentflow.cli tools --role A` ⇒ 跑前/跑后整棵树逐字节逐 mtime
   相同，尤其不许出现 `library/` / `work/` / `out/`；
2. 面不变：命令输出里的「工具总数 / 已装模块 / 角色 A 工具数」必须与同进程
   `build_registry()` 的装配读数相等（工具面是声明，与盘无关；修法不许用
   "少装配几件"换来安静）；
3. 反真空：把 `st.init()` 加回 `cmd_tools` ⇒ 第 1 条当场红（现场读数见
   `temp/clitoolsside/REPORT.md`）。没有这一条，一个"什么都不装配"的实现也能绿。

## 为什么用子进程 + 复制产品根

`cmd_tools` 的缺省根是子进程的 cwd，进程内调 `main()` 会打到 pytest 自己的
cwd（仓库根）上 —— 那正是这条判据要拦的形态，也说明它必须能看见"cwd 被当成
工作区"。产品根的 `data/` 用 `shutil.copytree` 复制（`copy2` 保留 mtime），
所以"`init()` 会不会 touch `events.jsonl`"这件事能被 mtime 直接看见。
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

#: 产品根（`agentflow/`）：`tests/` 与 `src/` 都在它下面。
REPO = Path(__file__).resolve().parents[1]

#: 跑完之后不许出现的运行时目录（与 `test_repo_root_gets_no_runtime_dirs.py` 同一批）。
RUNTIME_DIRS: tuple[str, ...] = ("out", "library", "work")


def _snapshot(root: Path) -> dict[str, tuple]:
    """整棵树的重放指纹：相对路径 → (类型, 长度, sha256, mtime_ns)。

    为什么连 `mtime_ns` 也进指纹：`Store.init()` 对已有内容不重写表，最后只
    `touch` 一下 `data/events.jsonl`（`store.py` 的 `self.events_path.touch`）——
    只比内容的话，"被 touch 了"会静默通过。mtime 是这条写副作用唯一的读数。
    """
    got: dict[str, tuple] = {}
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root).as_posix()
        st = p.stat()
        if p.is_dir():
            got[rel] = ("dir",)
        else:
            digest = hashlib.sha256(p.read_bytes()).hexdigest()
            got[rel] = ("file", st.st_size, digest, st.st_mtime_ns)
    return got


def _env() -> dict[str, str]:
    env = dict(os.environ)
    src = str(REPO / "src")
    env["PYTHONPATH"] = src if not env.get("PYTHONPATH") else src + os.pathsep + env["PYTHONPATH"]
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    return env


def _expected_face(ws: Path) -> tuple[int, int, int]:
    """同进程装配的读数（`(工具总数, 已装模块数, 角色 A 工具数)`），当作"面"的基准。

    为什么不用文档里的 `LIVE-READINGS`：那一块钉的是 Lean 开档（多 3 件
    `formal.*`），而本判据跑的是当下这个进程的环境；拿同一次装配做基准，
    比较的才是"命令报的面 = 装配出来的面"，而不是"命令报的面 = 某天的常量"。
    """
    from agentflow.store import Store
    from agentflow.tools import ROLES, build_registry

    build = build_registry(store=Store(ws), workspace_root=ws, roles=tuple(ROLES))
    return len(build.registry), len(build.loaded), len(build.registry.for_role("A"))


@pytest.mark.parametrize(
    "argv", (["tools", "--role", "A"], ["tools"]), ids=["role_a", "all_roles"])
def test_cli_tools_on_a_workspace_root_writes_nothing(argv: list[str], tmp_path: Path) -> None:
    """从"有 `data/` 的产品根"跑只读普查：树一个字节都不许动，工具面读数不许变。"""
    ws = tmp_path / "ws"
    # copy2 保留 mtime；`.locks/` 不复制：并发跑全量时那里可能有别的进程持有的锁文件，
    # 复制它会让这条判据偶发 PermissionError，而本判据要看的不是锁。
    shutil.copytree(REPO / "data", ws / "data",
                    ignore=shutil.ignore_patterns(".locks"))
    total, modules, role_a = _expected_face(ws)

    before = _snapshot(ws)
    p = subprocess.run(
        [sys.executable, "-m", "agentflow.cli", *argv],
        cwd=str(ws), capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=300, env=_env(),
    )
    out = (p.stdout or "") + (p.stderr or "")

    assert "Traceback" not in out, f"`cli {argv}` 崩了：\n{out[-1500:]}"
    assert p.returncode == 0, f"只读普查退 {p.returncode}：\n{out[-1500:]}"
    created = [name for name in RUNTIME_DIRS if (ws / name).exists()]
    assert not created, (
        f"`cli {argv}` 是只读普查，却在它的工作区 {ws} 上建出了 {created} —— "
        "`cmd_tools` 的口径是「不读不写工作区文件」（cli.py 的 cmd_tools docstring）")
    after = _snapshot(ws)
    changed = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
    assert not changed, (
        f"`cli {argv}` 改动了工作区里的 {len(changed)} 个条目：{changed[:10]} —— "
        "`Store.init()` 的 `touch data/events.jsonl` 与 mkdir 都属于这条命令不该有的写副作用")

    # 反真空 ①：工具面真的装配出来了（不是靠"少装几件"换来的安静）。
    assert "工具总数：" in out, f"输出里没有工具面摘要，判据失去对象：\n{out[-800:]}"
    assert "未装上的模块" not in out, f"有模块没装上 ⇒ 这条命令的装配退化了：\n{out[-800:]}"
    got_total = re.search(r"工具总数：(\d+)（已装模块 (\d+)", out)
    assert got_total, f"摘要行的形状变了（判据失去对象）：\n{out[:400]}"
    assert (int(got_total.group(1)), int(got_total.group(2))) == (total, modules), (
        "`cli tools` 的装配读数与同进程 `build_registry()` 分叉："
        f"命令 {got_total.groups()} vs 装配 {(total, modules)}")
    got_roles = re.search(r"各角色工具数：\{[^}]*'A':\s*(\d+)", out)
    if got_roles:                     # 不带 `--role` 时才有这一行
        assert int(got_roles.group(1)) == role_a, (
            f"`cli tools` 报的角色 A 工具数 {got_roles.group(1)} ≠ 装配的 {role_a}；"
            "要么命令在别处数了一遍，要么装配分叉了（工具面必须与运行期同一份）")
    if "--role" in argv:
        got_role = re.search(r"角色 A 可用工具（(\d+) 个）", out)
        assert got_role and int(got_role.group(1)) == role_a, (
            f"`cli tools --role A` 的清单条数与装配的 {role_a} 不符（或没打出来）：\n{out[-800:]}")


def test_the_snapshot_sees_a_touched_events_file(tmp_path: Path) -> None:
    """反真空 ②：`Store.init()` 那一下 `touch` 必须被 `_snapshot` 看见。

    没有这一条，"`init()` 被加回来会不会红"就无法从这条判据的读数回答 ——
    `init()` 对已存在的空表不重写内容，内容指纹会保持不变，只有 mtime 会动。
    """
    from agentflow.store import Store

    ws = tmp_path / "ws"
    shutil.copytree(REPO / "data", ws / "data",
                    ignore=shutil.ignore_patterns(".locks"))
    before = _snapshot(ws)
    Store(ws).init()                  # 就是改前 `cmd_tools` 里那两行干的事
    after = _snapshot(ws)

    assert (ws / "library").is_dir() and (ws / "work").is_dir(), (
        "`Store.init()` 没建 library/ + work/ ⇒ 上面那条判据的现场前提不成立")
    changed = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
    assert "data/events.jsonl" in changed, (
        f"`init()` 的 touch 没被指纹看见，反真空失效：changed={changed[:10]}")
    assert "library" in changed or "library" in after, (
        "`init()` 建的 library/ 没被指纹看见")
