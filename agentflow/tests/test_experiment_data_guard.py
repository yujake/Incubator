# -*- coding: utf-8 -*-
"""判据：E 的实验脚本不许写 `data/`（B2f 路）。

真机取证（DATAHYGIENE 2026-11-22，`projects/lp-ball-15`）：4 个野表不是 `fs.write`
写的 —— 是 E 的实验脚本在子进程里 `open("data/lp_ball_3d_final.json", "w")` 写的。
`fs.write` 的保留路径闸跑在父进程，管不到子进程的 `open()`；而那些读数本来就该落
`out/` 下。「两个落点不是同一个」（2026-11-22 B2f-TAIL）：原始输出日志已搬到
`out/exp-logs/`，穷举三件套那份报告不搬、仍在 `out/experiments/<实验号>/` —— 出路
那句话必须两个都说，否则模型照它写会踩空。

这一组钉六件事：

- a：脚本写 `data/x.json` ⇒ 子进程非 0、stderr 里有一句话出路、盘上不落文件；
  且那句话点名两个落点（`out/exp-logs/` 与 `out/experiments/<号>/`）；
- a3：出路那句话本身（判据按整句断言，不是按某个词）；
- b：正控 —— 写 `out/exp-logs/000000/` 与 `out/experiments/000000/` 都成功；
  读 `data/tasks.json` 放行；
  路径里带 `data` 但不落在 `data/` 下的（`out/data/notes.md`）不误伤；
- c：反真空 —— 把 `AGENTFLOW_EXPERIMENT_GUARD` 清掉（不设 / 空串）⇒ 同一脚本又能写成功
  （即"改前"那个形态），证明 a 的拒来自这次注入；
- d：零副作用 —— 没有该变量时普通 `python -c "import agentflow"` 正常（守卫目录躺在
  `PYTHONPATH` 上也一样）；`os.replace` / `os.rename` / `os.remove` / `os.unlink` 同样被拦；
- e：幂等 —— 连续 `install` 两次不炸、只挂一次钩。
"""
from __future__ import annotations

import os
import pathlib
import subprocess
import sys

import pytest

import agentflow
from agentflow import eguard
from agentflow.agent_e import AgentE
from agentflow.store import Store

#: 守卫入口目录（`_run_script` 注入的就是这一个）。
_GUARD_DIR = pathlib.Path(agentflow.__file__).resolve().parent / "_experiment_guard"

#: lp-ball-15 那个形态的脚本：子进程里 `open("data/…", "w")`。
_WRITES_DATA = (
    "import json\n"
    "with open('data/lp_ball_probe.json', 'w', encoding='utf-8') as fh:\n"
    "    json.dump({'probe': 'lp-ball-15'}, fh)\n"
)


def _workspace(tmp_path: pathlib.Path) -> tuple[AgentE, pathlib.Path]:
    """造一个和真机同形的工作区：`data/` 由 `Store.init()` 建，脚本落 `code/`。"""
    ws = tmp_path / "ws"
    (ws / "data").mkdir(parents=True, exist_ok=True)
    store = Store(ws)
    store.init()
    (ws / "code").mkdir(parents=True, exist_ok=True)
    agent = AgentE(store, config={"workspace_root": str(ws)}, workspace_root=ws)
    return agent, ws


def _put(ws: pathlib.Path, name: str, body: str) -> pathlib.Path:
    """把一段脚本体落进 `code/`。"""
    path = ws / "code" / name
    path.write_text(body, encoding="utf-8")
    return path


def _child_env(**overrides: str) -> dict[str, str]:
    """手工复刻 `_run_script` 注入的那个环境（守卫目录 + 变量），供反真空那一条用。"""
    env = dict(os.environ)
    old = env.get("PYTHONPATH") or ""
    env["PYTHONPATH"] = str(_GUARD_DIR) + (os.pathsep + old if old else "")
    env.pop("AGENTFLOW_EXPERIMENT_GUARD", None)
    env.update(overrides)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def _run(script: pathlib.Path, ws: pathlib.Path, env: dict[str, str]) -> subprocess.CompletedProcess:
    """不走 `_run_script` 直接起子进程（反真空/零副作用那几条要用）。"""
    return subprocess.run([sys.executable, str(script)], cwd=str(ws), env=env,
                          capture_output=True, text=True, encoding="utf-8", errors="replace")


def test_a_an_experiment_script_cannot_write_the_data_directory(tmp_path: pathlib.Path):
    """a 判据：写 `data/` ⇒ 子进程非 0、stderr 有出路那句话（两个落点都在）、盘上不落文件。

    反真空（c）：把 `WAY_OUT` 改回旧文案（只写 `out/experiments/`）⇒ 下面两条
    `assert ... in stderr` 立刻红 —— 这一条断的是"模型被拦下来时读到的那句话"，
    不是常量自己。
    """
    agent, ws = _workspace(tmp_path)
    script = _put(ws, "write_data.py", _WRITES_DATA)
    got = agent._run_script(script, timeout=120)
    stderr = str(got.get("stderr") or "")
    assert got.get("exit_code") not in (0, None), got
    assert eguard.WAY_OUT in stderr, got["stderr"]
    assert "PermissionError" in stderr, got["stderr"]
    assert "out/exp-logs" in stderr, ("出路里没有新的日志落点（模型会照旧文案写）："
                                     + stderr)
    assert "out/experiments" in stderr, ("出路里没有穷举三件套的落点（模型会把报告"
                                        "写到 out/exp-logs/）：" + stderr)
    assert not (ws / "data" / "lp_ball_probe.json").exists(), "守卫报了拒，文件却落盘了"


def test_a2_the_child_is_told_which_directory_is_guarded(tmp_path: pathlib.Path):
    """接线判据：子进程真收到 `AGENTFLOW_EXPERIMENT_GUARD=<ws>/data`，原有 PYTHONPATH 不丢。"""
    agent, ws = _workspace(tmp_path)
    script = _put(ws, "show_env.py", (
        "import os\n"
        "print('GUARD=' + os.environ.get('AGENTFLOW_EXPERIMENT_GUARD', ''))\n"
        "print('PP=' + (os.environ.get('PYTHONPATH') or ''))\n"))
    got = agent._run_script(script, timeout=120)
    assert got.get("exit_code") == 0, got
    lines = dict(ln.split("=", 1) for ln in str(got.get("stdout") or "").splitlines() if "=" in ln)
    assert pathlib.Path(lines["GUARD"]).resolve() == (ws / "data").resolve(), lines
    parts = [p for p in lines["PP"].split(os.pathsep) if p]
    assert parts and pathlib.Path(parts[0]).resolve() == _GUARD_DIR.resolve(), parts
    inherited = os.environ.get("PYTHONPATH") or ""
    if inherited:
        assert inherited in lines["PP"], "原有 PYTHONPATH 被吃掉了"


def test_a3_the_way_out_names_both_landings():
    """a3：出路那句话自己 —— 一条消息里两个落点，另带"data/ 只由表工具写"。

    为什么单钉这一条：判据按整句断言（`test_a` / `test_d2` 里 `WAY_OUT in stderr`），
    所以只改一边不会有人发现。这一条把"两个落点都在同一句里"钉成常量面的判据：
    日志在 `out/exp-logs/`、穷举三件套在 `out/experiments/<号>/`，并且没有换行
    （模型读到的是一条消息，不是两段各自为政的话）。
    """
    assert "out/exp-logs" in eguard.WAY_OUT, eguard.WAY_OUT
    assert "out/experiments" in eguard.WAY_OUT, eguard.WAY_OUT
    assert "三件套" in eguard.WAY_OUT, eguard.WAY_OUT
    assert "只由表工具写" in eguard.WAY_OUT, eguard.WAY_OUT
    assert "\n" not in eguard.WAY_OUT, "两个落点必须在同一条消息里说清"


def test_b_reading_data_and_writing_out_are_allowed(tmp_path: pathlib.Path):
    """b 正控：读 `data/tasks.json` 放行；写 `out/exp-logs/` 与 `out/experiments/` 都成功。"""
    agent, ws = _workspace(tmp_path)
    script = _put(ws, "ok.py", (
        "import json, pathlib\n"
        "rows = json.loads(pathlib.Path('data/tasks.json').read_text(encoding='utf-8'))\n"
        "logs = pathlib.Path('out/exp-logs/000000')\n"
        "logs.mkdir(parents=True, exist_ok=True)\n"
        "(logs / 'x.json').write_text(json.dumps({'parsed': type(rows).__name__}), encoding='utf-8')\n"
        "out = pathlib.Path('out/experiments/000000')\n"
        "out.mkdir(parents=True, exist_ok=True)\n"
        "(out / 'x.json').write_text(json.dumps({'parsed': type(rows).__name__}), encoding='utf-8')\n"
        "notes = pathlib.Path('out/data')\n"
        "notes.mkdir(parents=True, exist_ok=True)\n"
        "(notes / 'notes.md').write_text('ok', encoding='utf-8')\n"
        "print('OK')\n"))
    got = agent._run_script(script, timeout=120)
    assert got.get("exit_code") == 0, got["stderr"]
    assert (ws / "out" / "exp-logs" / "000000" / "x.json").is_file(), (
        "新出路点名的 out/exp-logs/ 写不进去 ⇒ 模型照出路写会踩空")
    assert (ws / "out" / "experiments" / "000000" / "x.json").is_file(), (
        "穷举三件套的落点 out/experiments/ 不该被新文案带得写不进去")
    assert (ws / "out" / "data" / "notes.md").is_file(), "`out/data/` 不是表目录，不该被误伤"


def test_c_without_the_injection_the_same_script_writes(tmp_path: pathlib.Path):
    """c 反真空：清掉 `AGENTFLOW_EXPERIMENT_GUARD` ⇒ 同一脚本又能写成功（改前形态）。"""
    _agent, ws = _workspace(tmp_path)
    script = _put(ws, "write_data.py", _WRITES_DATA)
    target = ws / "data" / "lp_ball_probe.json"
    for label, overrides in (("未设", {}), ("空串", {"AGENTFLOW_EXPERIMENT_GUARD": ""})):
        if target.exists():
            target.unlink()
        got = _run(script, ws, _child_env(**overrides))
        assert got.returncode == 0, (label, got.stderr)
        assert target.is_file(), f"{label}：环境变量为空时守卫不该拦"
        assert "guard not installed" not in got.stderr, (label, got.stderr)


def test_d_a_plain_import_is_unaffected(tmp_path: pathlib.Path):
    """d 零副作用：没有该变量时 `python -c "import agentflow"` 正常；守卫目录在 PYTHONPATH 上也一样。"""
    pkg_parent = str(pathlib.Path(agentflow.__file__).resolve().parents[1])
    base = dict(os.environ)
    base.pop("AGENTFLOW_EXPERIMENT_GUARD", None)
    base["PYTHONUTF8"] = "1"
    base["PYTHONIOENCODING"] = "utf-8"
    code = "import agentflow; print(agentflow.__version__)"
    cases = {
        "守卫目录不在 PYTHONPATH 上": pkg_parent,
        "守卫目录在 PYTHONPATH 上": str(_GUARD_DIR) + os.pathsep + pkg_parent,
    }
    for label, pythonpath in cases.items():
        env = dict(base, PYTHONPATH=pythonpath)
        got = subprocess.run([sys.executable, "-c", code], cwd=str(tmp_path), env=env,
                             capture_output=True, text=True, encoding="utf-8", errors="replace")
        assert got.returncode == 0, (label, got.stderr)
        assert got.stdout.strip() == agentflow.__version__, (label, got.stdout)
        assert got.stderr == "", (label, got.stderr)


@pytest.mark.parametrize("name, body", [
    ("replace.py", "import os\nos.replace('out/tmp.json', 'data/tasks.json')\n"),
    ("rename.py", "import os\nos.rename('data/tasks.json', 'out/tasks.json')\n"),
    ("remove.py", "import os\nos.remove('data/tasks.json')\n"),
    ("unlink.py", "import os\nos.unlink('data/tasks.json')\n"),
])
def test_d2_the_other_write_channels_are_guarded_too(tmp_path: pathlib.Path, name: str, body: str):
    """d 的另外四格：`os.replace` / `os.rename` / `os.remove` / `os.unlink` 也拦（盘上不动）。"""
    agent, ws = _workspace(tmp_path)
    tasks = ws / "data" / "tasks.json"
    before = tasks.read_text(encoding="utf-8")
    (ws / "out").mkdir(parents=True, exist_ok=True)
    (ws / "out" / "tmp.json").write_text("{}", encoding="utf-8")
    got = agent._run_script(_put(ws, name, body), timeout=120)
    assert got.get("exit_code") not in (0, None), (name, got)
    assert eguard.WAY_OUT in str(got.get("stderr") or ""), (name, got["stderr"])
    assert tasks.read_text(encoding="utf-8") == before, f"{name}：`data/tasks.json` 被动过了"
    if name == "replace.py":
        assert (ws / "out" / "tmp.json").is_file(), "replace 被拒之后源文件不该已经没了"
    if name == "rename.py":
        assert not (ws / "out" / "tasks.json").exists()


def test_e_repeated_install_hooks_once(tmp_path: pathlib.Path):
    """e 幂等：连续 install 两次不炸、只挂一次钩，命中照旧抛；路径解析失败放行。

    注意：审计钩子没有卸载接口，这一条把钩子装进 pytest 自己的进程 —— 装的是一个只有
    本用例用过的空目录（之后没人再写它）。
    """
    root = tmp_path / "guarded_data"
    root.mkdir()
    before = eguard._hook_installs
    eguard.install(root)
    eguard.install(root)
    assert eguard._hook_installs == before + 1, "重复 install 又挂了一次钩"
    assert os.path.normcase(str(root.resolve())) in eguard.guarded_roots()
    with pytest.raises(PermissionError, match="只由表工具写"):
        (root / "x.json").write_text("{}", encoding="utf-8")
    assert not (root / "x.json").exists()
    # 路径解析失败 ⇒ 放行，不误伤（守卫自己的判定不许把无关的写拦死）
    eguard._deny_write(object())
