# -*- coding: utf-8 -*-
"""FIX-RUNAGENT 的判据：`run-agent`（以及 `start`）的工作区准备接进唯一初始化算法。

## 业主要的那句话

> 「在已有文件夹上初始化完毕后，M 根据用户提示词指示会读那些被点名的文件并自主做出
> 行动判断」
> 「在对已有工作区进行初始化时，只补充构建缺失的系统文件，且若已存在某些文件或文件夹
> 与默认系统文件命名相同，需在初始化时提醒用户确认……如果本身就没有重名文件夹，更别说
> 重名同路径的系统默认文件，则根本不需弹出提醒直接初始化，特别地，空文件夹启动和
> 无文件夹启动属于这类特例」
> 「系统初始化时无法读出究竟哪种情况，一律扫一遍，没重名则静默初始化，有则提醒，
> 确认后补缺」

## 改前是什么样（现场）

一个只放了一份 PDF、与系统默认名没有任何重名的目录，`run-agent` 被拒：

    [run-agent] 拒绝 init：… 既不是工作区（没有 data/）、又不是空目录 ——
    里面有 1 个不属于我们的条目：['…pdf']。…若它就是要用的工作区：
    加 --allow-foreign-entries 再跑一次 …

原因：`run-agent` 走的是 `startup.init_workspace`（`Store.init()` 的外来条目守卫），
而 `init` / `project run` / `project create` 早在 FIX-COLDSTART 里接进了
`projects.ensure_initialized`。这一份把 `run-agent`（与 `start` 那条共用
`startup.ensure_workspace`）接回同一条路，并把 `--allow-foreign-entries` 降级成
"重名确认那一步 = 已确认"（与 `--yes` 同义）。

## 判据

| 条目 | 判据 |
|---|---|
| a | 非空、无重名 + `run-agent` ⇒ 不需要任何 flag 就起：标记落盘、`data/` 建好、原文件 sha 不变 |
| b | 同一个非空、无重名的目录，四个入口（init / project run / project create / run-agent）结论一致 |
| c | 空目录 / 无目录 / 非空无重名 ⇒ 静默（确认分支一次都没走） |
| d | 重名目录 ⇒ 要确认；非交互不给确认 ⇒ 退出 2、点名路径、零写入 |
| e | 反真空：把 `run-agent` 退回旧守卫 ⇒ a 红（而且源码里不许再出现旧守卫调用） |
| f | `--allow-foreign-entries` 仍被接受、语义是"已确认"（帮助文本 + 带它的一次运行读数） |
"""
from __future__ import annotations

import hashlib
import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import pytest

from agentflow import cli
from agentflow import projects as P
from agentflow import startup as SU

#: 一句话任务（不接真模型：走到接缝就停）。
TASK = "读一下这个文件夹里那篇 PDF，自己判断该怎么办"

#: 用户自己丢进文件夹里的两样东西（与系统默认名没有一处重名）。
PDF = b"%PDF-1.7\n% user dropped this paper\n"
NOTE = "这篇我先放这儿，等会再让系统读。\n"


class _StopAtSeam(RuntimeError):
    """哨兵：走到"接模型"那一步就停（证明初始化已经跑完，而且没有花一分钱）。"""


def _stop_at_seam(monkeypatch: pytest.MonkeyPatch) -> None:
    def _boom(*_a, **_k):
        raise _StopAtSeam("走到接模型这一步就停")

    monkeypatch.setattr(cli, "_agent_seam_factory", _boom)


def _run(argv: list[str]) -> tuple[int, str, str, bool]:
    """跑一次 `cli.main`，收回 `(退出码, stdout, stderr, 有没有停在接缝)`。

    接缝哨兵在这里被接住：它证明"初始化已经跑完、走到了接模型那一步"，
    而这一份判据不该真打模型（`settings.json` 里可能有真 key ⇒ 一次真调用就是钱）。
    """
    out, err = io.StringIO(), io.StringIO()
    seam = False
    code = 0
    try:
        with redirect_stdout(out), redirect_stderr(err):
            try:
                code = cli.main(argv)
            except _StopAtSeam:
                seam = True
    except SystemExit as exc:
        code = int(exc.code or 0)
    return int(code or 0), out.getvalue(), err.getvalue(), seam


def _run_agent(d: Path, *extra: str) -> tuple[int, str, str, bool]:
    """跑一次 `run-agent`（什么都不带；`extra` 只给 f 那一条加确认开关）。"""
    return _run(["--root", str(d), "run-agent", "M", "--task", TASK, *extra])


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _snapshot(d: Path) -> dict[str, str]:
    return {p.relative_to(d).as_posix(): _sha(p)
            for p in sorted(d.rglob("*")) if p.is_file()}


def _scattered(parent: Path, name: str = "paper-rewrite") -> Path:
    d = parent / name
    d.mkdir(parents=True)
    (d / "论文.pdf").write_bytes(PDF)
    (d / "我的笔记.txt").write_text(NOTE, encoding="utf-8")
    return d


def _marker(d: Path) -> str:
    return (d / ".agentflow-workspace").read_text(encoding="utf-8")


class _ConfirmRecorder:
    """替身确认：记录算法有没有走到"重名确认"那一步（并给固定答复）。"""

    def __init__(self, answer: bool = True) -> None:
        self.answer = answer
        self.calls: list[tuple[str, ...]] = []

    def __call__(self, collisions: tuple[str, ...]) -> bool:
        self.calls.append(tuple(collisions))
        return self.answer


# ====================================================================== a
def test_a_run_agent_adopts_a_nonempty_folder_without_any_flag(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """a：非空、无重名 ⇒ `run-agent` 不需要任何 flag 就起，原文件 sha 不变。

    改前红（现场逐字见模块 docstring）：旧守卫把这份 PDF 当"外来条目"拒掉。
    """
    d = _scattered(tmp_path)
    before = _snapshot(d)
    _stop_at_seam(monkeypatch)

    code, out, err, seam = _run_agent(d)
    assert seam is True, ("初始化没走完就到不了接缝", code, out, err)

    assert (d / "data" / "counters.json").is_file(), "没有建出 data/"
    assert (d / "library").is_dir(), "没有建出 library/"
    assert (d / ".agentflow-workspace").is_file(), "没有落工作区标记"
    assert "accepted_foreign_entries=2" in _marker(d), _marker(d)
    assert "收编：2 个" in out, out
    assert "--allow-foreign-entries" not in err, (
        "非空、无重名的目录不该再教这个开关：它只在重名确认那一步有意义\n" + err)
    after = _snapshot(d)
    for name, digest in before.items():
        assert after.get(name) == digest, f"收编时动了用户的文件：{name}"


# ====================================================================== b
def test_b_four_entries_reach_the_same_conclusion_on_the_same_directory(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """b：同一个非空、无重名的目录，四个入口逐入口读数一致（都收编、都不要 flag）。

    逐条贴的读数（`reading`）：
    - `ok`：这一入口做成了（`run-agent` 那一档是"初始化完成、走到接缝"）；
    - `needed_flag`：stderr 里有没有教 `--allow-foreign-entries`（一致为 False）；
    - `adopted`：`.agentflow-workspace` 里记的收编条目数（一致为 2）；
    - `system_paths`：初始化建出来的系统路径一个不少；
    - `sha`：两件用户文件的 sha256（四个入口跑完之后逐字节不变）。
    """
    parent = tmp_path / "landing"
    d = _scattered(parent, name="paper-rewrite")
    before = _snapshot(d)
    _stop_at_seam(monkeypatch)
    readings: dict[str, dict] = {}

    # ① init
    code, out, err, _seam = _run(["--root", str(d), "init"])
    readings["init"] = _reading(code == 0, err, d, before)

    # ② project run（不给 --topic ⇒ 只登记、不调模型）
    code, out, err, _seam = _run(["project", "run", "--projects-dir", str(parent),
                                  "--name", "paper-rewrite"])
    readings["project run"] = _reading(code == 0, err, d, before)

    # ③ project create
    code, out, err, _seam = _run(["project", "create", "--projects-dir", str(parent),
                                  "--name", "paper-rewrite"])
    readings["project create"] = _reading(code == 0, err, d, before)

    # ④ run-agent（哨兵 = 初始化完成、走到接缝）
    code, out, err, seam = _run_agent(d)
    readings["run-agent"] = _reading(seam, err, d, before)

    for entry, got in readings.items():
        assert got["ok"] is True, (entry, got)
        assert got["needed_flag"] is False, (entry, got)
        assert got["adopted"] == 2, (entry, got)
        assert got["system_paths"] is True, (entry, got)
        assert got["sha"] == before, (entry, got)
    first = readings["init"]
    for entry, got in readings.items():
        assert got == first, (entry, got, first)


def _reading(ok: bool, err: str, d: Path, before: dict[str, str]) -> dict:
    marker = _marker(d) if (d / ".agentflow-workspace").is_file() else ""
    adopted = 0
    for line in marker.splitlines():
        if line.startswith("accepted_foreign_entries="):
            adopted = int(line.split("=", 1)[1] or 0)
    return {
        "ok": bool(ok),
        "needed_flag": "--allow-foreign-entries" in err,
        "adopted": adopted,
        "system_paths": all(p.exists() for p in P.system_paths(d)),
        "sha": {name: _sha(d / name) for name in before},
    }


# ====================================================================== c
def test_c_absent_empty_and_scattered_folders_never_walk_the_confirmation_branch(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """c：无目录 / 空目录 / 非空无重名 ⇒ 静默；确认分支一次都没走（三态逐条读数）。

    怎么证明"没走"：把 CLI 的确认策略换成一个记录器（它永远答复"确认无误"）——
    如果算法在这一档上问了，`calls` 就会非空。头两档连"问"的对象都没有。
    """
    recorder = _ConfirmRecorder(True)
    monkeypatch.setattr(cli, "_collision_confirmer", lambda args: (recorder, ""))
    _stop_at_seam(monkeypatch)

    states: dict[str, dict] = {}
    missing = tmp_path / "missing"
    _seam = _run_agent(missing)[3]
    states["missing"] = {"confirm_calls": len(recorder.calls), "seam": _seam,
                         "workspace": (missing / ".agentflow-workspace").is_file(),
                         "data": (missing / "data" / "counters.json").is_file()}

    empty = tmp_path / "empty"
    empty.mkdir()
    _seam = _run_agent(empty)[3]
    states["empty"] = {"confirm_calls": len(recorder.calls), "seam": _seam,
                       "workspace": (empty / ".agentflow-workspace").is_file(),
                       "data": (empty / "data" / "counters.json").is_file()}

    scattered = _scattered(tmp_path)
    code, out, err, _seam = _run_agent(scattered)
    states["scattered"] = {"confirm_calls": len(recorder.calls), "seam": _seam,
                           "workspace": (scattered / ".agentflow-workspace").is_file(),
                           "data": (scattered / "data" / "counters.json").is_file()}

    assert states == {
        "missing": {"confirm_calls": 0, "seam": True, "workspace": True, "data": True},
        "empty": {"confirm_calls": 0, "seam": True, "workspace": True, "data": True},
        "scattered": {"confirm_calls": 0, "seam": True, "workspace": True, "data": True},
    }, states
    assert "收编：2 个" in out, out


# ====================================================================== d
def test_d_a_collision_requires_confirmation_and_unconfirmed_exits_with_zero_writes(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """d：重名目录 ⇒ 要确认；非交互不给确认 ⇒ 退出 2、点名路径、零写入。

    这里造的重名是用户自己先建了 `library/`（系统默认名），里面放了一份 PDF。
    """
    d = _scattered(tmp_path)
    (d / "library").mkdir()
    (d / "library" / "用户自己放的.pdf").write_bytes(b"%PDF user\n")
    before = _snapshot(d)
    _stop_at_seam(monkeypatch)

    code, out, err, seam = _run_agent(d)

    assert seam is False, (code, out, err)
    assert code == 2, (code, out, err)
    assert "`library`" in err, err
    assert P.CONFIRM_QUESTION in err, err
    assert "一个字节都不写" in err, err
    assert _snapshot(d) == before, "未确认时不许写任何字节"
    assert not (d / ".agentflow-workspace").exists()
    assert not (d / "data").exists()


# ====================================================================== e
def test_e_reverting_run_agent_to_the_old_guard_turns_a_red(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """e（反真空）：把 `run-agent` 退回旧守卫（要 `--allow-foreign-entries`）⇒ a 红。

    旧守卫的判据（改前 `startup.ensure_workspace` 的第一段）是"根上有任何非白名单
    条目就拒"，与"与系统默认名重不重名"无关。把它装回去之后，a 那一档必须变成
    退出码 2 + 文案教开关 —— 证明 a 的绿只由"接进 ensure_initialized"这一手决定。
    """
    d = _scattered(tmp_path)
    before = _snapshot(d)
    _stop_at_seam(monkeypatch)

    def _old_guard(root, *, cmd, confirm=None, allow_foreign_entries: bool = False,
                   seed_literature: bool = False):
        from agentflow.store import Store

        base = Path(root).resolve()
        entries = SU._foreign_entries(base)
        if entries and not allow_foreign_entries:
            return SU.Prep(2, (
                f"[{cmd}] 没查成：{base} 里那 {len(entries)} 个条目不属于本框架。"
                "若它就是要用的工作区：加 --allow-foreign-entries 再跑一次"))
        code = SU.init_workspace(Store(base), base,
                                 allow_foreign_entries=bool(entries), cmd=cmd)
        return SU.Prep(0) if code == 0 else SU.Prep(2, f"[{cmd}] 没查成（见上面一行）")

    monkeypatch.setattr(SU, "ensure_workspace", _old_guard)

    code, out, err, seam = _run_agent(d)

    assert seam is False, (code, out, err)
    assert code == 2, ("退回旧守卫之后 a 仍然绿 ⇒ a 的绿不是由它决定的", code, out, err)
    assert "--allow-foreign-entries" in err, err
    assert not (d / "data").exists(), "旧守卫拒绝之后不许留下 data/"
    assert _snapshot(d) == before, "旧守卫拒绝之后用户的文件被动了"


def test_e_the_run_agent_entry_calls_the_shared_initializer_not_the_old_guard() -> None:
    """e（源码级反真空）：`_exec_role` 里只许调共享初始化，不许再调旧守卫。"""
    import inspect

    src = inspect.getsource(cli._exec_role)
    assert "_prepare_workspace_root(" in src, src
    assert "init_workspace(" not in src, "run-agent 又走回旧守卫了"
    shared = inspect.getsource(SU.ensure_workspace)
    assert "adopt_landing(" in shared, shared
    assert "init_workspace(" not in shared, "start 那一侧又走回旧守卫了"
    # `run-agent` 那条入口自己也要在写 `runs/` 之前准备好工作区（零写入承诺）。
    assert "_prepare_workspace_root(" in inspect.getsource(cli.cmd_run_agent)


# ====================================================================== f
def test_f_the_flag_is_still_accepted_and_its_meaning_is_confirmed(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """f：`--allow-foreign-entries` 仍被接受；语义是"重名确认那一步：已确认"。

    两侧读数：① 帮助文本（它不再是"能不能用这个目录"的开关）；② 同一个重名目录，
    不带它 ⇒ 2，带它 ⇒ 0（且用户的 `library/` 逐字节不动）。
    """
    subs = cli._subparsers_action(cli.build_parser())
    assert subs is not None
    for entry in ("run-agent", "start", "init"):
        text = "".join(subs.choices[entry].format_help().split())
        assert "--allow-foreign-entries" in text, entry
        assert "与--yes同义" in text, (entry, text)

    d = _scattered(tmp_path)
    (d / "library").mkdir()
    (d / "library" / "用户自己放的.pdf").write_bytes(b"%PDF user\n")
    before = _snapshot(d)
    _stop_at_seam(monkeypatch)

    code, _out, _err, seam = _run_agent(d)
    assert seam is False and code == 2, "不带确认时这一档必须停"

    code, _out, _err, seam = _run_agent(d, "--allow-foreign-entries")
    assert seam is True, (code, _out, _err)
    assert (d / "library" / "用户自己放的.pdf").read_bytes() == b"%PDF user\n"
    assert (d / ".agentflow-workspace").is_file()
    after = _snapshot(d)
    for name, digest in before.items():
        assert after.get(name) == digest, f"确认之后改写了用户的文件：{name}"


# ====================================================================== 项目卡读数
def test_the_adoption_is_recorded_in_the_marker_and_nothing_else(tmp_path: Path) -> None:
    """收编的读数落在 `.agentflow-workspace`（几个条目 / 名字），不是靠人记忆。"""
    d = _scattered(tmp_path)
    P.ensure_initialized(d)
    text = _marker(d)
    assert "accepted_foreign_entries=2" in text, text
    assert "论文.pdf" in text and "我的笔记.txt" in text, text
    # 与原文件逐字节相同（收编不是"搬进来"，是"认下来"）。
    assert (d / "论文.pdf").read_bytes() == PDF
    assert json.loads((d / "data" / "counters.json").read_text(encoding="utf-8")), "counters 没建"
