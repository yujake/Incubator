"""网页端起跑不许预置墙钟；只有 CLI 端可以显式给。

业主 2026-11-23 口径：「$10 大真机墙钟不预设」＋「检测用户从网页端发指令启动系统
是否会预设墙钟（正确形态是无，只有 CLI 端可选设置墙钟）」。

这条判据钉两件事：

* a `webui.writes._run_argv` 拼出来的命令行里没有 `--wall-clock-sec`
  （网页端起跑 = 不设上限；判定它的是预算，不是墙钟）；
* b `cli.build_parser()` 的 `--wall-clock-sec` 缺省是 `None`
  （不给 = 不设上限；`<=0` 同样视为不设，这一档由 help 与 policy 那侧守着）。

反真空两向：
* 往 `_run_argv` 的结果里塞一个 `--wall-clock-sec` ⇒ a 必红；
* 把 CLI 的缺省从 `None` 改成任何数字 ⇒ b 必红。
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pytest


def _start_parser_actions() -> list[argparse.Action]:
    """`build_parser()` 里 `start` 子命令的全部参数动作。"""
    from agentflow import cli as C

    parser = C.build_parser()
    subs = C._subparsers_action(parser)
    if subs is None:  # pragma: no cover - 结构变了就该红，不该静默
        pytest.fail("build_parser() 里没有子命令表 —— 判据的前提没了")
    start = subs.choices.get("start")
    if start is None:  # pragma: no cover
        pytest.fail("build_parser() 里没有 start 子命令 —— 判据的前提没了")
    return list(start._actions)


def test_the_web_start_command_does_not_carry_a_wall_clock(tmp_path: Path) -> None:
    """a：网页端起跑的命令行里不许出现 `--wall-clock-sec`。"""
    from agentflow.webui import writes as W

    argv = W._run_argv(tmp_path, "随便一句话")
    assert "--wall-clock-sec" not in argv, (
        "网页端起跑不该预置墙钟（业主 2026-11-23 口径：正确形态是无，只有 CLI 端可选）—— "
        f"实际 argv={argv}"
    )
    assert "--budget-usd" not in argv, (
        "网页端起跑也不该预置预算：预算由用户在起跑时自己说"
    )
    # 正控：它确实是"起一趟"的命令（别把整条命令删空来骗过上面两条）
    assert "run-agent" in argv and "--task" in argv, f"argv 不是起一趟的形状：{argv}"


def test_a_sneaked_wall_clock_into_the_web_argv_is_caught(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """反真空：有人往网页端 argv 里塞墙钟 ⇒ 判据必红（判据本身不许是空转）。"""
    from agentflow.webui import writes as W

    real = W._run_argv

    def poisoned(root: Path, task: str, *, sid: str = "", resume: bool = False) -> list[str]:
        return real(root, task, sid=sid, resume=resume) + ["--wall-clock-sec", "3600"]

    monkeypatch.setattr(W, "_run_argv", poisoned)
    argv = W._run_argv(tmp_path, "随便一句话")
    assert "--wall-clock-sec" in argv  # 前提：毒确实注进去了
    with pytest.raises(AssertionError):
        test_the_web_start_command_does_not_carry_a_wall_clock(tmp_path)


def test_the_cli_default_for_wall_clock_is_none() -> None:
    """b：CLI 的 `--wall-clock-sec` 缺省必须是 `None`（不给 = 不设上限）。"""
    actions = [a for a in _start_parser_actions() if "--wall-clock-sec" in a.option_strings]
    assert len(actions) == 1, f"start 子命令里 --wall-clock-sec 的动作数不是 1：{[a.option_strings for a in actions]}"
    action = actions[0]
    assert action.default is None, (
        "CLI 的 --wall-clock-sec 缺省必须是 None（不设上限）；"
        f"实际 default={action.default!r} ⇒ 用户不传也会被墙钟切断"
    )
    assert "不设上限" in (action.help or ""), (
        f"--wall-clock-sec 的 help 必须写明'不给 = 不设上限'：{action.help!r}"
    )
