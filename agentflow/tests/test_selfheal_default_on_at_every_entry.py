# -*- coding: utf-8 -*-
"""判据：每个"起一趟"的角色入口缺省挂上启动自愈（业主 2026-12-14 裁定）。

## 裁定逐字

> 「每次起跑时默认挂上自愈（即相当于开机自检）」

## 这一份守什么

| 判据 | 它钉的是 | 改坏之后的样子 |
|---|---|---|
| ① | 每个入口起一趟（夹具）：开场事实里有自愈那一行，且 `data/selfheal/<stamp>/` 有写前快照 | 某个入口又悄悄退回"缺省关"，起跑前一条存量病态都没查 |
| ② | 同一条入口加 `--no-selfheal`：不建 `data/selfheal/`、不写账、开场那行写「本次关闭」 | 开关只改了文案，盘上照样写 |
| ③ | 把入口共用的判定（`cli._selfheal_enabled`）换成恒 `False` ⇒ ① 的读数当场翻面 | ① 的绿不是由"缺省开"决定的（空转） |
| ④ | 子代理那一趟即使 `selfheal=True` 也不跑（不产生 `data/selfheal/`） | 子代理把扫出来的活项转交给自己 |

## 入口清单（这一份真的跑到的）

- `start` / `start --resume` / `run-agent` / `run-agent --rounds N`（autonomy 第一轮）；
- 网页 `POST /api/run` 拼出来的那条命令（`startup.run_argv`，逐字就是
  `run-agent M --task …`，本文件在进程内照它再跑一遍）；
- 子代理那一趟（`run_role("B", …, selfheal=True)`）。

`run-a` / `run-b` / `pipeline` / `topic`（`run` 命令与 `start --mode topic`）不走
`run_role`：它们是确定性的 A/B/C/D 执行体，没有"角色循环的开场事实"这一格，也就没有
可挂的自愈钩子。这一条在最后一条用例里用源码读数钉住（它们一旦被改成角色循环，
这条会红，提醒补钩子）。

## 为什么正控用"干净工作区"

`selfheal.sweep` 的 S1 在 `apply=True` 时无条件留一份 `data/tasks.json` 的写前
快照（即使一条都没清）。所以"干净工作区"同时钉两件事：四类都 `nothing` 时开场仍有
一行读数（`本次启动自愈：S1–S4 全 nothing`），以及"自愈真的进过这个入口"有盘上证据。
夹具补一个空的 `verifications/pending/`：S4 在没有这一格时记 `checked=False`（"没查成"
而不是"没有空载体"），那是 `selfheal` 自己的三态，不是本文件要改的口径。

零模型调用（替身缝）；`tmp_path` 工作区，不读写 `projects/`。
"""
from __future__ import annotations

import inspect
import io
import json
import pathlib
import shutil
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass
from typing import Any

import pytest

from agentflow import cli
from agentflow import projects as P
from agentflow import selfheal as SH
from agentflow import sessions as SS
from agentflow import startup as SU
from agentflow.agent_loop import _selfheal_opening_line, run_role
from agentflow.llmseam import LlmSeam
from agentflow.store import Store
from agentflow.tokenmeter import TokenMeter

#: 一句话任务（会话窗口按它匹配，`--resume` 才不会指纹不符）。
TASK = "把工作区里那篇论文的引文核一遍"

#: 替身模型的收工句（一跑就收工，不召唤任何人）。
FINAL = json.dumps({"final": "收工", "evidence": []}, ensure_ascii=False)
#: 先落一个坏 JSON 步：它让会话里有 `agent_step`，`--resume` 才有东西可重建
#: （收工那一步不落 `agent_step`，见 `agent_loop` 的收工尾段）。
BAD_STEP = "这不是 JSON"


class _ScriptedGateway:
    """照剧本回答的替身模型：按次序给，剧本用完就重复最后一句。"""

    spec = type("_Spec", (), {"model": "scripted", "api_key": "fake"})()

    def __init__(self, replies: list[str] | None = None) -> None:
        self.replies = list(replies or [BAD_STEP, FINAL])
        self.prompts: list[str] = []

    def complete(self, prompt: str, *, scope: str = "", system: str | None = None,
                 **kw: Any) -> Any:
        self.prompts.append(prompt)
        text = self.replies[min(len(self.prompts) - 1, len(self.replies) - 1)]
        return type("_Reply", (), {"ok": True, "text": text, "tokens_in": 5,
                                   "tokens_out": 5, "error_detail": "",
                                   "error_kind": ""})()


def _fake_seam_factory(role: str, *, root: pathlib.Path, sid: str | None,
                       usd_budget: float | None, store: object = None) -> LlmSeam:
    """离线假模型缝：与 `cli._agent_seam_factory` 同一个签名（`_exec_role` 的稳定面）。"""
    return LlmSeam(role=role, session_root=root, gateway=_ScriptedGateway(),
                   price=(0.0, 0.0), sid=sid, usd_budget=usd_budget,
                   meter=(TokenMeter(store) if store is not None else None))


def _run(argv: list[str]) -> tuple[int, str, str]:
    """跑一次 `cli.main`，收回 `(退出码, stdout, stderr)`（argparse 的 SystemExit 也接住）。"""
    out, err = io.StringIO(), io.StringIO()
    try:
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main(argv)
    except SystemExit as exc:
        code = int(exc.code or 0)
    return int(code or 0), out.getvalue(), err.getvalue()


def _workspace(tmp_path: pathlib.Path) -> pathlib.Path:
    """一个已初始化的工作区，外加空的 `verifications/pending/`（S4 才查得成）。"""
    ws = tmp_path / "ws"
    P.ensure_initialized(ws)
    (ws / "verifications" / "pending").mkdir(parents=True, exist_ok=True)
    return ws


def _events(root: pathlib.Path, sid: str) -> list[dict[str, Any]]:
    """这一段的会话事件（读不成 / 有问题就当场红）。"""
    events, problems = SS.read_session(root, sid=sid)
    assert not problems, problems
    return events


def _opening_selfheal_lines(root: pathlib.Path, sid: str) -> list[str]:
    """每一趟 `agent_run_start` 里开场事实的自愈那一格（按事件序）。"""
    return [str((event.get("opening_facts") or {}).get("selfheal") or "")
            for event in _events(root, sid)
            if event.get("kind") == "agent_run_start"]


def _snapshots(root: pathlib.Path) -> list[pathlib.Path]:
    """`data/selfheal/<stamp>/s1/tasks.json` 这一族（S1 的写前快照）。"""
    base = root / "data" / "selfheal"
    if not base.is_dir():
        return []
    return sorted(base.glob("*/s1/tasks.json"))


def _clear_selfheal(root: pathlib.Path) -> None:
    """清掉自愈的盘上痕迹（只为把"续跑那一趟"的读数与第一趟分开）。"""
    shutil.rmtree(root / "data" / "selfheal", ignore_errors=True)
    ledger = root / "data" / SH.LEDGER_REL.split("/", 1)[-1]
    if ledger.is_file():
        ledger.unlink()


def _make_checkpoint_resumable(root: pathlib.Path, sid: str) -> None:
    """把第一趟的步检查点改成"没跑完"（`--resume` 才会真的接着跑）。

    不改任务指纹：续跑要拿同一句话才会被放行。`step` / `opening_facts` / 会话里的
    `agent_step` 都留着 —— `resume_messages` 正是从它们重建。
    """
    from agentflow import agent_loop as AL

    path = AL.run_checkpoint_path(root, "M", sid)
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["stop_reason"] = "budget"
    payload["waiting_for"] = ""
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8", newline="\n")


def _start_argv(ws: pathlib.Path, sid: str) -> list[str]:
    """`start` 那一趟（空目录会被先初始化成工作区）。"""
    return ["--root", str(ws), "start", "--task", TASK, "--sid", sid,
            "--max-steps", "3"]


def _start_resume_argv(ws: pathlib.Path, sid: str) -> list[str]:
    """`start --resume` 那一趟。"""
    return _start_argv(ws, sid) + ["--resume"]


def _run_agent_argv(ws: pathlib.Path, sid: str) -> list[str]:
    """`run-agent` 那一趟。"""
    return ["--root", str(ws), "run-agent", "M", "--task", TASK, "--sid", sid,
            "--max-steps", "3"]


def _rounds_argv(ws: pathlib.Path, sid: str) -> list[str]:
    """`run-agent --rounds 2` 那一趟（autonomy 两轮）。"""
    return _run_agent_argv(ws, sid) + ["--rounds", "2"]


@dataclass(frozen=True)
class _Entry:
    """一个入口：先跑哪条（续跑要有检查点）、再跑哪条、以及用例 id。"""

    key: str
    first: Any
    argv: Any
    resume: bool = False


ENTRIES = [
    _Entry("start", _start_argv, _start_argv),
    _Entry("start --resume", _start_argv, _start_resume_argv, resume=True),
    _Entry("run-agent", _run_agent_argv, _run_agent_argv),
    _Entry("run-agent --rounds 2", _run_agent_argv, _rounds_argv),
]

#: pytest 的参数化面（`id` 就是入口名，红的时候一眼看得出是哪一个）。
ENTRY_PARAMS = [pytest.param(entry, id=entry.key) for entry in ENTRIES]


def _run_entry(entry: _Entry, tmp_path: pathlib.Path,
               monkeypatch: pytest.MonkeyPatch, *, off: bool) -> tuple[
                   pathlib.Path, str, int, str, str]:
    """跑一个入口；`off=True` 时给每一条命令都加 `--no-selfheal`。"""
    monkeypatch.setattr(cli, "_agent_seam_factory", _fake_seam_factory)
    ws = _workspace(tmp_path)
    sid = "sh-" + entry.key.replace(" ", "-").replace("--", "-")
    if entry.resume:
        first = list(entry.first(ws, sid))
        if off:
            first.append("--no-selfheal")
        code, out, err = _run(first)
        assert code != 2, (entry.key, code, out[-800:], err[-800:])
        _make_checkpoint_resumable(ws, sid)
        _clear_selfheal(ws)
    argv = list(entry.argv(ws, sid))
    if off:
        argv.append("--no-selfheal")
    code, out, err = _run(argv)
    return ws, sid, code, out, err


# ============================================================ ① 缺省开：每个入口
@pytest.mark.parametrize("entry", ENTRY_PARAMS)
def test_each_entry_starts_with_selfheal_on(entry: _Entry, tmp_path: pathlib.Path,
                                            monkeypatch: pytest.MonkeyPatch) -> None:
    """① 正控：每个入口起一趟 ⇒ 开场有自愈那一行，且盘上有写前快照。

    `run-agent --rounds 2` 的每一轮都是一次完整的 `run_role` 起跑，所以两轮都有
    「本次启动自愈」；这也钉住"后续轮次不许悄悄关掉"。
    """
    ws, sid, code, out, err = _run_entry(entry, tmp_path, monkeypatch, off=False)
    assert code != 2, (entry.key, code, out[-800:], err[-800:])
    lines = _opening_selfheal_lines(ws, sid)
    assert lines, f"{entry.key}：这一趟没有 agent_run_start"
    assert all("本次启动自愈" in line for line in lines), (entry.key, lines)
    assert any("S1–S4 全 nothing" in line for line in lines), (entry.key, lines)
    assert _snapshots(ws), (
        f"{entry.key}：自愈没有在盘上留写前快照 —— 这个入口没有真的挂上自愈")
    if entry.key.endswith("--rounds 2"):
        assert len(lines) >= 2, (entry.key, lines)


# ============================================================ ② 显式关：不写、说关闭
@pytest.mark.parametrize("entry", ENTRY_PARAMS)
def test_no_selfheal_writes_nothing_and_says_closed(entry: _Entry,
                                                     tmp_path: pathlib.Path,
                                                     monkeypatch: pytest.MonkeyPatch) -> None:
    """② 正控：`--no-selfheal` ⇒ 不建目录、不写账、开场那行写「本次关闭」。"""
    ws, sid, code, out, err = _run_entry(entry, tmp_path, monkeypatch, off=True)
    assert code != 2, (entry.key, code, out[-800:], err[-800:])
    assert not (ws / "data" / "selfheal").exists(), (
        f"{entry.key}：--no-selfheal 还是建了自愈快照目录")
    assert not (ws / "data" / SH.LEDGER_REL.split("/", 1)[-1]).exists(), (
        f"{entry.key}：--no-selfheal 还是写了自愈账")
    lines = _opening_selfheal_lines(ws, sid)
    assert lines, f"{entry.key}：这一趟没有 agent_run_start"
    assert all("本次关闭" in line for line in lines), (entry.key, lines)


# ============================================================ ③ 反真空：把判定改回 False
@pytest.mark.parametrize("entry", ENTRY_PARAMS)
def test_reverting_the_shared_decision_turns_this_entrys_positive_reading_red(
        entry: _Entry, tmp_path: pathlib.Path,
        monkeypatch: pytest.MonkeyPatch) -> None:
    """③ 反真空：把入口共用的判定换成恒 `False` ⇒ ① 的读数当场翻面。

    这正是"把某个入口改回 `selfheal=False`"的等价形态：入口只要还经过
    `cli._selfheal_enabled`，这一改就同时把快照与开场那行一起关掉；若某个入口绕过
    这个判定自己写死 `True`，这里会红，点名它没跟上统一口径。
    """
    monkeypatch.setattr(cli, "_selfheal_enabled", lambda args: False)
    ws, sid, code, out, err = _run_entry(entry, tmp_path, monkeypatch, off=False)
    assert code != 2, (entry.key, code, out[-800:], err[-800:])
    assert not (ws / "data" / "selfheal").exists(), (
        f"{entry.key}：判定改回 False 之后仍留了快照 ⇒ ① 的绿不是由它决定的")
    lines = _opening_selfheal_lines(ws, sid)
    assert lines and all("本次关闭" in line for line in lines), (entry.key, lines)


# ============================================================ 网页：起跑 argv 逐字
def _web_argv_as_cli(ws: pathlib.Path, sid: str) -> list[str]:
    """网页起跑 argv ⇒ 能交给 `cli.main` 的那一段（去掉解释器前缀与全局 `--root`）。"""
    argv = SU.run_argv(ws, TASK, sid=sid)
    start = argv.index("run-agent")
    return ["--root", str(ws)] + list(argv[start:])


def test_the_web_run_argv_carries_selfheal_on_and_runs_with_the_line(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """网页那条路：`startup.run_argv` 不夹带 `--no-selfheal`，照它跑一趟也有自愈。

    为什么不用真起 detached 进程：本文件只问"这条命令有没有挂自愈"。`SU.run_argv`
    是网页与 CLI 的共用拼法（`webui.writes._run_argv` 直接转发它），把它逐字交给
    `cli.main` 就等于网页起跑那一趟的同一份 argv。
    """
    monkeypatch.setattr(cli, "_agent_seam_factory", _fake_seam_factory)
    ws = _workspace(tmp_path)
    sid = "sh-web"
    argv = SU.run_argv(ws, TASK, sid=sid)
    assert "run-agent" in argv, argv
    assert "--no-selfheal" not in argv, argv
    code, out, err = _run(_web_argv_as_cli(ws, sid))
    assert code != 2, (code, out[-800:], err[-800:])
    lines = _opening_selfheal_lines(ws, sid)
    assert any("本次启动自愈" in line for line in lines), lines
    assert any("S1–S4 全 nothing" in line for line in lines), lines
    assert _snapshots(ws), "网页起跑那一趟没有留自愈快照"


def test_the_web_run_argv_can_be_turned_off_explicitly(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """网页那条路也能显式关：同一条 argv 加 `--no-selfheal` ⇒ 不建目录、写「本次关闭」。"""
    monkeypatch.setattr(cli, "_agent_seam_factory", _fake_seam_factory)
    ws = _workspace(tmp_path)
    sid = "sh-web-off"
    argv = _web_argv_as_cli(ws, sid) + ["--no-selfheal"]
    code, out, err = _run(argv)
    assert code != 2, (code, out[-800:], err[-800:])
    assert not (ws / "data" / "selfheal").exists()
    lines = _opening_selfheal_lines(ws, sid)
    assert lines and all("本次关闭" in line for line in lines), lines


# ============================================================ ④ 子代理：即使 True 也不跑
def test_a_subagent_run_does_not_selfheal_even_when_asked(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """④ 子代理那一趟：`run_role(..., selfheal=True)` 也不产生自愈快照。"""
    from test_agent_loop import _wired
    from test_cross_run_prefix_is_reused import _BytesGateway

    st, cond, reg, _gateways, root = _wired(
        tmp_path, {"B": [FINAL]}, max_steps=2)
    (pathlib.Path(root) / "verifications" / "pending").mkdir(
        parents=True, exist_ok=True)
    sid = "sh-subagent"
    gateway = _BytesGateway(gateway_replies=[FINAL])
    run = run_role("B", "子代理这一趟不该跑自愈", store=st, registry=reg,
                   conductor=cond,
                   seam=LlmSeam(role="B", session_root=root, gateway=gateway, sid=sid),
                   workspace_root=str(root), sid=sid, from_env=False, selfheal=True)
    assert run.stop_reason in {"final", "final_refused"}, run.to_dict()
    assert not (pathlib.Path(root) / "data" / "selfheal").exists(), (
        "子代理那一趟跑了启动自愈（扫出来的活项会被转交给它自己）")
    events, _problems = SS.read_session(root, sid=sid)
    lines = [str((e.get("opening_facts") or {}).get("selfheal") or "")
             for e in events if e.get("kind") == "agent_run_start"]
    assert lines and "子代理不跑" in lines[-1], lines


# ============================================================ 干净工具：四类全 nothing 也有一行
def test_the_all_nothing_reading_is_a_line_not_an_empty_string() -> None:
    """开场那一行即使四类全 `nothing` 也要有字，不许留空给缺省句兜底。"""
    quiet = {"checked": True, "problems": [], "summary": "（这一趟启动没有需要清扫的存量病态）",
             "classes": [{"class": name, "checked": True, "state": SH.NOTHING,
                          "counts": {SH.HEALED: 0, SH.UNREPAIRABLE: 0, SH.NOTHING: 1,
                                     SH.ORPHANED: 0}}
                         for name in ("S1", "S2", "S3", "S4")]}
    assert _selfheal_opening_line(quiet) == "本次启动自愈：S1–S4 全 nothing"
    unchecked = dict(quiet, checked=False, reason="启动自愈有一类没查成：S4 没查成")
    assert "没查成" in _selfheal_opening_line(unchecked)
    problem = dict(quiet, problems=["S1 t-1 回读的父不是 t-2"])
    assert "写后问题" in _selfheal_opening_line(problem)


# ============================================================ 清点：确定性入口没有角色循环
def test_deterministic_entries_do_not_start_a_role_loop() -> None:
    """`run-a` / `run-b` / `pipeline` / `topic` 不走 `run_role`：没有开场事实可挂。

    这不是"它们可以不自愈"的永久豁免：它们一旦被改成角色循环（源码里出现
    `run_role`），这条会红，提醒把自愈钩子一起接上。
    """
    for fn in (cli.cmd_run_a, cli.cmd_run_b, cli.cmd_pipeline, cli._exec_topic):
        source = inspect.getsource(fn)
        assert "run_role" not in source, (
            f"{fn.__name__} 已经走 run_role 了：把启动自愈一起接上，再改这条清点")
        assert "run_autonomous" not in source, (
            f"{fn.__name__} 已经走 run_autonomous 了：把启动自愈一起接上，再改这条清点")
