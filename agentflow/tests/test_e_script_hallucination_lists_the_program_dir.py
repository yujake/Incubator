# -*- coding: utf-8 -*-
"""判据：E 的脚本名幻觉（`code/exp/<没写过>.py`）⇒ 拒信列出程序目录里真实的脚本。

## 现场（真机 `projects/my-research-1`，2026-12-08）

`verify.run_experiment` 在起子进程之前拒的「脚本不存在」共 12 条，全是
`code/exp/<没写过>.py`：E 那一趟连着猜了 `hstar_enum.py`、`hstar_enum_v2.py`、
`e_d1_tri_factor_v3.py`、`e_b123_v5.py` —— 每一次都白撞一句「不存在」，因为模型
手上没有任何一处写着程序目录里实际有哪几份脚本。

## 判据

| # | 判据 | 改前为什么红 |
|---|---|---|
| g | 脚本不在盘上 ⇒ 拒信列出 `code/exp` 下真实的脚本名与 `fs.list(path="code/exp")` 的形态，并给出 `verify.run_experiment(..., script_path="code/exp/<那份>")` | 改前只有「脚本不存在：'code/exp/gen_probe.py'（解析为 …）」，一个真实脚本名都没有 |

反真空：摘掉 `agent_e.run_experiment` 里那处 `pathhints.disk_hint` ⇒ g 的正控断言转假。

零模型调用；tmp 工作区。
"""
from __future__ import annotations

import pathlib
import sys

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow.agent_e import AgentE, ExperimentError  # noqa: E402
from agentflow.store import Store                       # noqa: E402

#: 一句合法命题（形态闸前面那几道参数检查不看它，但拒信要读得到它）。
_CLAIM = ("设 G 是 n 个顶点、连通、无桥的 k-正则简单图；"
          "则 G 的边可定向使每个顶点都落在某个有向三角形上。")


def _store(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


def _plant(store: Store, rel: str) -> None:
    path = pathlib.Path(store.root) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("print('REPRO_RESULT: {}')\n", encoding="utf-8")


def _e(store: Store) -> AgentE:
    return AgentE(store, config={}, workspace_root=store.root)


def _names_the_program_dir(msg: str) -> bool:
    """这一条拒信有没有给出「程序目录里真实有哪几份脚本 + 可照抄的形态」。"""
    return ('fs.list(path="code/exp")' in msg and "exp-000021.py" in msg
            and 'verify.run_experiment(..., script_path="code/exp/' in msg)


def test_a_missing_script_lists_the_real_program_dir(tmp_path: pathlib.Path) -> None:
    """g：真机 12 条脚本名幻觉——拒信要能让人下一步就交对。"""
    st = _store(tmp_path)
    for name in ("exp-000021.py", "exp-000028.py", "tt_run2.py"):
        _plant(st, f"code/exp/{name}")

    with pytest.raises(ExperimentError) as exc:
        _e(st).run_experiment(_CLAIM, "probe-guess", "code/exp/gen_probe.py",
                              method="numeric")
    msg = str(exc.value)
    assert "脚本不存在" in msg, msg
    assert "跑脚本之前就拒" in msg, msg
    assert _names_the_program_dir(msg), msg
    # 它猜的那个名字当然不在列表里；列表里必须是真的那几份。
    assert [r for r in (dict(x) for x in st.rows("experiments"))] == [], msg


def test_anti_vacuum_without_the_hint_the_criterion_goes_red(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """反真空：摘掉 `pathhints.disk_hint` ⇒ 上一条的正控断言转假。"""
    from agentflow.agent_e import run_experiment as _RE

    monkeypatch.setattr(_RE._PH, "disk_hint", lambda *a, **k: "")
    st = _store(tmp_path)
    for name in ("exp-000021.py", "exp-000028.py", "tt_run2.py"):
        _plant(st, f"code/exp/{name}")

    with pytest.raises(ExperimentError) as exc:
        _e(st).run_experiment(_CLAIM, "probe-guess-2", "code/exp/gen_probe.py",
                              method="numeric")
    msg = str(exc.value)
    assert "脚本不存在" in msg, msg
    assert not _names_the_program_dir(msg), msg
