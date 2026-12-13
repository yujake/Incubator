# -*- coding: utf-8 -*-
"""判据：E 的脚本名幻觉 —— 拒信列最新改动的脚本，并说出「这是第几次猜」。

## 现场（真机 `projects/my-research-1`，2026-12-08）

`verify.run_experiment` 在起子进程之前拒的「脚本不存在」共 12 条，全是
`code/exp/<没写过>.py`。诊断（`temp/audit-de/REPORT.md` 三之①）说够的那一半是
拒信已列真实名字，不够的有两处落在本判据里：

1. `pathhints.disk_hint` 只列最近一层、按名字取前 6。程序目录有 20 份
   `exp-000001.py` 这样的六位号时，最新落下的那一份不在窗口里。
2. 一次拒信不记「这是你第 N 次」：换一个名字再猜，拒信与上一次逐字同形。

## 判据

| # | 判据 | 改前为什么红 |
|---|---|---|
| a | 20 份程序 ⇒ 拒信里能看到最新那一份，并写出「共 20 项」 | 按名字取前 6，第 20 份不在窗口里；也没有总数 |
| b | 最新那一份按 mtime 认，不按名字认 | 改前按名字排序，把 mtime 最新但名字靠前的那份漏掉 |
| c | `fs.read` 走同一份 `disk_hint` ⇒ 读出同一份最新清单 | 同一函数被两处复用，行为必须一致 |
| d | 会话里已有 2 条同类拒信 ⇒ 这一条写「第 3 次」；0 条 ⇒ 「第 1 次」 | 改前拒信里没有任何次数 |
| e | 会话读不出（坏行）⇒ 不写次数那一句，但拒信主体照旧 | 三态：没查成不许折成「第 1 次」 |

反真空（成对）：
- 把 `pathhints._entry_names` 换回「按名字取前 6」⇒ a 红；
- 把 `scriptguesses.guess_note` 摘成空串 ⇒ d 红。

零模型调用；tmp 工作区。
"""
from __future__ import annotations

import json
import os
import pathlib
import sys

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow.agent_e import AgentE, ExperimentError  # noqa: E402
from agentflow.agent_e import run_experiment as _RE      # noqa: E402
from agentflow import pathhints as _PH                    # noqa: E402
from agentflow.conductor import calling_as                # noqa: E402
from agentflow.store import Store                         # noqa: E402
from agentflow.tools import build_registry                # noqa: E402

#: 一句合法命题（形态闸前面那几道参数检查不看它，但拒信要读得到它）。
_CLAIM = ("设 G 是 n 个顶点、连通、无桥的 k-正则简单图；"
          "则 G 的边可定向使每个顶点都落在某个有向三角形上。")

#: 一个确定的 mtime 起点（不依赖运行时刻，读数可复算）。
_T0 = 1_760_000_000.0


def _store(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


def _write(path: pathlib.Path, text: str, *, mtime: float | None = None) -> None:
    """按行尾纪律写一份文件（显式 LF，不让平台把 `\\n` 刷成 `\\r\\n`）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    if mtime is not None:
        os.utime(path, (mtime, mtime))


def _plant(store: Store, rel: str, *, mtime: float | None = None) -> None:
    _write(pathlib.Path(store.root) / rel, "print('REPRO_RESULT: {}')\n", mtime=mtime)


def _plant_twenty(store: Store) -> None:
    """20 份六位号程序：第 20 份 mtime 最新（真机里最新落下的那一份）。"""
    for i in range(1, 21):
        _plant(store, f"code/exp/exp-{i:06d}.py", mtime=_T0 + i)


def _e(store: Store) -> AgentE:
    return AgentE(store, config={}, workspace_root=store.root)


def _refusal(store: Store, script: str = "code/exp/gen_probe.py") -> str:
    with pytest.raises(ExperimentError) as exc:
        _e(store).run_experiment(_CLAIM, "probe-guess", script, method="numeric")
    return str(exc.value)


def _session(store: Store, *errors: str) -> None:
    """把若干条 `agent_step` 事件落进会话文件（形状照 `agent_loop` 写的那一份）。"""
    lines = []
    for i, error in enumerate(errors):
        lines.append(json.dumps({
            "kind": "agent_step", "role": "E", "task_id": "t-probe",
            "index": i, "shape": "tool", "payload": {},
            "result": {"tool": "verify.run_experiment", "ok": False, "error": error},
        }, ensure_ascii=False))
    _write(pathlib.Path(store.root) / "sessions" / "2026-12-11.jsonl",
           "\n".join(lines) + "\n")


def _same_kind(error: str) -> str:
    """真机里同类拒信的形态（工具层包装之后的那一句）。"""
    return ("run_experiment：实验没跑成（ExperimentError: 跑脚本之前就拒："
            f"脚本不存在：{error!r}（解析为 code/exp/x.py）。）⇒ 没做成。")


# ---------------------------------------------------------------- a / b：最新那一份

def test_twenty_scripts_the_hint_shows_the_newest_one(tmp_path: pathlib.Path) -> None:
    """a：20 份程序时，清单里能看到最新落下的第 20 份，并说出总数。"""
    st = _store(tmp_path)
    _plant_twenty(st)
    msg = _refusal(st)
    assert "脚本不存在" in msg, msg
    assert "exp-000020.py" in msg, msg
    assert "共 20 项" in msg, msg
    # 窗口是「最近 12 份」：第 1 份不该再占名额。
    assert "exp-000001.py" not in msg, msg


def test_the_newest_is_read_from_mtime_not_from_the_name(tmp_path: pathlib.Path) -> None:
    """b：名字靠前但 mtime 最新的那一份，必须排在清单最前。"""
    st = _store(tmp_path)
    for i in range(2, 21):
        _plant(st, f"code/exp/exp-{i:06d}.py", mtime=_T0 + i)
    _plant(st, "code/exp/exp-000001.py", mtime=_T0 + 100)
    msg = _refusal(st)
    marker = "）："
    assert marker in msg, msg
    listed = msg.split(marker, 1)[1]
    assert listed.startswith("exp-000001.py、"), msg
    assert "exp-000020.py" in msg, msg


# ---------------------------------------------------------------- c：fs 复用同一份

def test_fs_read_gets_the_same_newest_listing(tmp_path: pathlib.Path) -> None:
    """c：`fs.read` 走同一份 `disk_hint`，读数与 E 那一边一致。"""
    st = _store(tmp_path)
    _plant_twenty(st)
    reg = build_registry(store=st, workspace_root=st.root).registry
    with calling_as("t-probe", "G"):
        res = reg.call("fs.read", role="G", path="code/exp/gen_probe.py")
    assert res.ok is False, res.to_dict()
    msg = str(res.error or "")
    assert "文件不存在：code/exp/gen_probe.py" in msg, msg
    assert "exp-000020.py" in msg, msg
    assert "共 20 项" in msg, msg


# ---------------------------------------------------------------- d：第 N 次

def test_the_refusal_counts_the_prior_guesses(tmp_path: pathlib.Path) -> None:
    """d：会话里已有 2 条同类拒信 ⇒ 这一条是第 3 次；非同类那条不算。"""
    st = _store(tmp_path)
    _plant_twenty(st)
    _session(st,
             _same_kind("code/exp/hstar_enum.py"),
             _same_kind("code/exp/hstar_enum_v2.py"),
             "run_experiment：实验执行失败（脚本跑完了，退出码 1）")
    msg = _refusal(st)
    assert "这是你第 3 次猜一个不存在的脚本名。" in msg, msg


def test_the_first_guess_says_it_is_the_first(tmp_path: pathlib.Path) -> None:
    """d 的另一端：会话是空的（查过了、0 条）⇒ 这一条是第 1 次。"""
    st = _store(tmp_path)
    _plant_twenty(st)
    _session(st)
    msg = _refusal(st)
    assert "这是你第 1 次猜一个不存在的脚本名。" in msg, msg


def test_unreadable_sessions_do_not_write_a_guess_number(tmp_path: pathlib.Path) -> None:
    """e：会话有坏行 ⇒ 次数读不出，拒信主体照旧、次数那一句不写。"""
    st = _store(tmp_path)
    _plant_twenty(st)
    _write(pathlib.Path(st.root) / "sessions" / "2026-12-11.jsonl", "这一行不是 JSON\n")
    msg = _refusal(st)
    assert "脚本不存在" in msg, msg
    assert "这是你第" not in msg, msg


# ---------------------------------------------------------------- 反真空

def _old_entry_names(directory: pathlib.Path, limit: int):
    """改前的口径：按名字排序取前 6（`limit` 不读，照旧行为逐字复刻）。"""
    try:
        entries = sorted(
            (p for p in directory.iterdir() if p.name != "__pycache__"),
            key=lambda p: p.name.casefold())
    except OSError:
        return [], 0
    names = []
    for entry in entries[:6]:
        try:
            is_dir = entry.is_dir()
        except OSError:
            is_dir = False
        names.append(entry.name + "/" if is_dir else entry.name)
    return names, len(entries)


def test_anti_vacuum_name_sort_top_six_hides_the_newest(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """反真空：把「按 mtime 取」改回「按名字取前 6」⇒ a 的正控转假。"""
    monkeypatch.setattr(_PH, "_entry_names", _old_entry_names)
    st = _store(tmp_path)
    _plant_twenty(st)
    msg = _refusal(st)
    assert "脚本不存在" in msg, msg
    assert "exp-000020.py" not in msg, msg


def test_anti_vacuum_without_the_count_the_criterion_goes_red(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """反真空：把次数那一句摘掉 ⇒ d 的正控转假。"""
    monkeypatch.setattr(_RE._SG, "guess_note", lambda root: "")
    st = _store(tmp_path)
    _plant_twenty(st)
    _session(st, _same_kind("code/exp/hstar_enum.py"),
             _same_kind("code/exp/hstar_enum_v2.py"))
    msg = _refusal(st)
    assert "脚本不存在" in msg, msg
    assert "这是你第" not in msg, msg
