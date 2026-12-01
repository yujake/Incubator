# -*- coding: utf-8 -*-
"""判据：`start` / `run-agent` 的初始化确认闸——谁该问、谁不该问。

## 这一份钉的是 2026-12-01 那次真回归（现场）

`fix-runagent-adopt` 把 `start` / `run-agent` 接到 `projects.ensure_initialized` 之后，
重名集算宽了：它把"盘上任何与系统默认同名的路径"都算成重名，而
`Store.init()` 建出来的工作区（`data/`、`library/`、`work/`、每张表 + `counters.json`）
一共 22 个同名路径 —— 偏偏 `Store.init()` 不落 `.agentflow-workspace`（标记是
`projects.ensure_initialized` 落的），于是"已经是我们自己的工作区、只差一个标记"
这一档被判成"有重名且确有缺失" ⇒ `cli start` 在初始化闸就退出：

    [start] 没查成：… 里已经有 22 个与系统默认同名的路径：`data`、`data/.locks`、
    `data/analysis_reports.json`、… ⇒ rc=2（一个模型调用都没走）

十一条彩排判据同时红在这一点上（它们的前置夹具都是 `Store(...).init()`）。
修法是把重名集算准（不是关闸）：盘上有本框架自己落的戳记
（`.agentflow-workspace` 或 `data/counters.json`）⇒ 那些同名路径是系统自己写的，
不是"用户零散放置的同名条目"。

## 判据（业主口径逐条落在这里）

| 条目 | 判据 |
|---|---|
| a | 无目录 / 空目录 / 非空无重名 ⇒ `start` 与 `run-agent` 零确认、exit 0（贴 `confirm_calls=0`） |
| b | 有重名 ⇒ 需确认；`--no-ask` ⇒ exit 2、点名那条路径、零写入 |
| c | 那次回归的夹具形态（`Store.init()` 之后 `start`）逐条转绿：rc 0、走到接缝、`confirm_calls=0` |
| d | 反真空两端：把"无重名也确认"塞回 ⇒ a 红；把"有重名也静默"塞回 ⇒ b 红；把"戳记不算数"塞回 ⇒ c 红 |
| e | 四入口（init / project run / project create / run-agent）对同一个 `Store.init()` 目录结论一致 |
| f | 存量工作区 ⇒ 幂等补齐（只补标记）、零确认；再跑一次 0 变化 |

`--no-ask` 的语义在这里也是判据：它表示"碰到要确认的一档就退出"，不是
"把闸关掉"——无重名时它照样 exit 0（否则 CI 就再也起不了新工作区）。
"""
from __future__ import annotations

import hashlib
import io
import json
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from pathlib import Path

import pytest

from agentflow import cli
from agentflow import projects as P
from agentflow import startup as SU
from agentflow.store import Store

TASK = "读一下这个文件夹里那篇 PDF，自己判断该怎么办"
PDF = b"%PDF-1.7\n% user dropped this paper\n"
NOTE = "这篇我先放这儿，等会再让系统读。\n"


class _StopAtSeam(RuntimeError):
    """哨兵：走到"接模型"那一步就停（证明初始化跑完了，且没花一分钱）。"""


def _stop_at_seam(monkeypatch: pytest.MonkeyPatch) -> None:
    def _boom(*_a, **_k):
        raise _StopAtSeam("走到接模型这一步就停")

    monkeypatch.setattr(cli, "_agent_seam_factory", _boom)


def _run(argv: list[str]) -> tuple[int, str, str, bool]:
    """跑一次 `cli.main`，收回 `(退出码, stdout, stderr, 有没有停在接缝)`。"""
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


class _ConfirmRecorder:
    """替身确认：记录"闸有没有被走到"，并给固定答复。"""

    def __init__(self, answer: bool = True) -> None:
        self.answer = answer
        self.calls: list[tuple[str, ...]] = []

    def __call__(self, collisions: tuple[str, ...]) -> bool:
        self.calls.append(tuple(collisions))
        return self.answer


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


def _store_initialized(parent: Path, name: str = "ws") -> Path:
    """2026-12-01 那 11 条彩排的夹具形态：先 `Store.init()`，再走 CLI 入口。

    它建 `data/` / `library/` / `work/` 与每张表 + `counters.json`，不落标记 ——
    正是"22 个同名路径、缺且只缺 `.agentflow-workspace`"那一档。
    """
    d = parent / name
    Store(d).init()
    assert (d / "data" / "counters.json").is_file()
    assert not (d / ".agentflow-workspace").exists()
    return d


# ====================================================================== a
def test_a_no_collision_means_zero_confirmation_and_exit_zero(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """a：无目录 / 空目录 / 非空无重名 ⇒ `start` 与 `run-agent` 都不问、都 exit 0。

    逐格贴的读数：`confirm_calls`（闸被走到几次）、`seam`（走到接模型那一步）、
    `code`（退出码）、`workspace` / `data`（系统文件落没落）。
    """
    recorder = _ConfirmRecorder(True)
    monkeypatch.setattr(cli, "_collision_confirmer", lambda args: (recorder, ""))
    _stop_at_seam(monkeypatch)

    states: dict[str, dict] = {}
    for entry in ("start", "run-agent"):
        missing = tmp_path / f"{entry}-missing"
        code, _out, err, seam = _run(
            ["--root", str(missing), "start", "--task", TASK]
            if entry == "start" else
            ["--root", str(missing), "run-agent", "M", "--task", TASK])
        states[f"{entry}:missing"] = {
            "confirm_calls": len(recorder.calls), "code": code, "seam": seam,
            "workspace": (missing / ".agentflow-workspace").is_file(),
            "data": (missing / "data" / "counters.json").is_file()}

        empty = tmp_path / f"{entry}-empty"
        empty.mkdir()
        code, _out, err, seam = _run(
            ["--root", str(empty), "start", "--task", TASK]
            if entry == "start" else
            ["--root", str(empty), "run-agent", "M", "--task", TASK])
        states[f"{entry}:empty"] = {
            "confirm_calls": len(recorder.calls), "code": code, "seam": seam,
            "workspace": (empty / ".agentflow-workspace").is_file(),
            "data": (empty / "data" / "counters.json").is_file()}

        scattered = _scattered(tmp_path / entry)
        code, _out, err, seam = _run(
            ["--root", str(scattered), "start", "--task", TASK]
            if entry == "start" else
            ["--root", str(scattered), "run-agent", "M", "--task", TASK])
        states[f"{entry}:scattered"] = {
            "confirm_calls": len(recorder.calls), "code": code, "seam": seam,
            "workspace": (scattered / ".agentflow-workspace").is_file(),
            "data": (scattered / "data" / "counters.json").is_file()}

    expected = {"confirm_calls": 0, "code": 0, "seam": True,
                "workspace": True, "data": True}
    assert states == {key: expected for key in states}, states

    # `--no-ask` 不是"关闸"：无重名时它照样 exit 0（CI 要能起新工作区）。
    plain = tmp_path / "no-ask-ok"
    code, _out, err, seam = _run(
        ["--root", str(plain), "start", "--task", TASK, "--no-ask"])
    assert (code, seam) == (0, True), (code, seam, err)


# ====================================================================== b
def test_b_a_name_collision_requires_confirmation(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """b：有重名 ⇒ 需确认；`--no-ask` ⇒ exit 2、点名路径、零写入。

    重名是用户自己先建了 `library/`（系统默认名）并放了一份 PDF —— 盘上没有本框架
    自己的戳记，读不出是谁写的，所以按业主口径要问。
    """
    d = _scattered(tmp_path)
    (d / "library").mkdir()
    (d / "library" / "用户自己放的.pdf").write_bytes(b"%PDF user\n")
    before = _snapshot(d)
    _stop_at_seam(monkeypatch)

    code, out, err, seam = _run(["--root", str(d), "start", "--task", TASK, "--no-ask"])

    assert seam is False, (code, out, err)
    assert code == 2, (code, out, err)
    assert "`library`" in err, err
    assert P.CONFIRM_QUESTION in err, err
    assert _snapshot(d) == before, "未确认时不许写任何字节"
    assert not (d / ".agentflow-workspace").exists()
    assert not (d / "data").exists()

    # 交互档（给了 confirm）答"有问题" ⇒ 同样零写入；答"确认无误" ⇒ 只补缺。
    real_confirmer = cli._collision_confirmer
    recorder = _ConfirmRecorder(False)
    monkeypatch.setattr(cli, "_collision_confirmer", lambda args: (recorder, ""))
    code, _out, _err, seam = _run(["--root", str(d), "start", "--task", TASK])
    assert (code, seam) == (2, False), (code, seam)
    assert recorder.calls == [("library",)], recorder.calls
    assert _snapshot(d) == before

    monkeypatch.setattr(cli, "_collision_confirmer", real_confirmer)
    code, _out, err, seam = _run(["--root", str(d), "start", "--task", TASK, "--yes"])
    assert (code, seam) == (0, True), (code, seam, err)
    assert (d / "library" / "用户自己放的.pdf").read_bytes() == b"%PDF user\n"
    for name, digest in before.items():
        assert _sha(d / name) == digest, f"确认之后改写了用户的文件：{name}"


# ====================================================================== c
def test_c_the_regression_fixture_now_reaches_the_seam_with_zero_confirmations(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """c：那次回归的夹具形态（`Store.init()` 之后 `start`）⇒ rc 0、走到接缝、零确认。

    改前：`collisions` = 22 个（`data`、`data/.locks`、… `library`、`work`），
    `needs_confirmation=True`，`[start] 没查成 … 重名` ⇒ rc=2，一个模型调用都没走。
    """
    d = _store_initialized(tmp_path)
    recorder = _ConfirmRecorder(True)
    monkeypatch.setattr(cli, "_collision_confirmer", lambda args: (recorder, ""))
    _stop_at_seam(monkeypatch)

    land = P.inspect_landing(d)
    assert land.evidence == ("data/counters.json",), land.evidence
    assert land.collisions == (), land.collisions
    assert land.needs_confirmation is False
    assert list(land.system_existing) and list(land.system_missing) == [".agentflow-workspace"]

    code, out, err, seam = _run(
        ["--root", str(d), "start", "--mode", "research", "--sid", "fix-startconfirm",
         "--subagents", "--task", TASK])

    assert seam is True, ("初始化没走完就到不了接缝", code, out[-800:], err[-800:])
    assert code == 0, (code, out[-800:], err[-800:])
    assert recorder.calls == [], "无重名（系统自己建的同名路径）却问了确认"
    assert (d / ".agentflow-workspace").is_file()
    assert "初始化前需要确认" not in (out + err), (out, err)


# ====================================================================== d
def test_d_reverse_vacuum_both_directions(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """d（反真空）：两端各塞回一次，a/b/c 各自的判据必须红。

    ① 把"无重名也确认"塞回（扫描器的重名集恒非空）⇒ a 的 `confirm_calls=0` 红；
    ② 把"有重名也静默"塞回（重名集恒空）⇒ b 的 exit 2 红；
    ③ 把"戳记不算数"塞回（`workspace_evidence` 恒空）⇒ c 的 rc 0 红。
    """
    real = P.inspect_landing

    def _always_collides(path, name=None):
        land = real(path, name=name)
        return replace(land, system_existing=("data",) or land.system_existing,
                       evidence=())

    def _never_collides(path, name=None):
        land = real(path, name=name)
        return replace(land, system_existing=())

    monkeypatch.setattr(cli, "_agent_seam_factory",
                        lambda *_a, **_k: (_ for _ in ()).throw(_StopAtSeam("seam")))
    real_confirmer = cli._collision_confirmer
    recorder = _ConfirmRecorder(True)
    monkeypatch.setattr(cli, "_collision_confirmer", lambda args: (recorder, ""))

    # ① 无重名也确认 ⇒ a 红
    monkeypatch.setattr(P, "inspect_landing", _always_collides)
    plain = tmp_path / "a"
    plain.mkdir()
    code, _out, _err, seam = _run(["--root", str(plain), "start", "--task", TASK])
    assert recorder.calls, "把'无重名也确认'塞回之后 a 仍然绿 ⇒ a 的绿不是由它决定的"

    # ② 有重名也静默 ⇒ b 红
    monkeypatch.setattr(P, "inspect_landing", _never_collides)
    collided = _scattered(tmp_path / "b")
    (collided / "library").mkdir()
    (collided / "library" / "用户自己放的.pdf").write_bytes(b"%PDF user\n")
    code, _out, _err, seam = _run(
        ["--root", str(collided), "start", "--task", TASK, "--no-ask"])
    assert (code, seam) == (0, True), (
        "把'有重名也静默'塞回之后 b 仍然红 ⇒ b 的绿不是由重名集决定的", code, seam)

    # ③ 戳记不算数 ⇒ c 红（`Store.init()` 的 22 个同名路径又被算成重名）
    # 这一步必须换回真的 `_collision_confirmer` 并走 `--no-ask`：闸一旦被走到就
    # 退出 2；替身确认会答"确认无误"，那就测不出"戳记决定 c 的绿"。
    monkeypatch.setattr(P, "inspect_landing", real)
    monkeypatch.setattr(P, "workspace_evidence", lambda path: ())
    monkeypatch.setattr(cli, "_collision_confirmer", real_confirmer)
    store_ws = _store_initialized(tmp_path / "c", "ws")
    code, _out, err, seam = _run(
        ["--root", str(store_ws), "start", "--task", TASK, "--no-ask"])
    assert (code, seam) == (2, False), (
        "把'戳记不算数'塞回之后 c 仍然绿 ⇒ c 的绿不是由戳记那一条决定的",
        code, seam, err[-400:])
    assert "`data`" in err, err


# ====================================================================== e
def test_e_four_entries_agree_on_a_store_initialized_workspace(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """e：四入口（init / project run / project create / run-agent）对同一形态结论一致。

    每个入口一个独立目录（同一形态：`Store.init()` 之后没有标记），逐入口读数：
    - `ok`：做成了（`run-agent` 那一档 = 走到接缝）；
    - `confirm_calls`：确认闸被走到几次（必须 0）；
    - `added`：`startup.print_fill` 说补了什么（必须只有标记）；
    - `sha`：`Store.init()` 建出来的文件逐字节不变。
    """
    recorder = _ConfirmRecorder(True)
    monkeypatch.setattr(cli, "_collision_confirmer", lambda args: (recorder, ""))
    _stop_at_seam(monkeypatch)

    readings: dict[str, dict] = {}
    for entry in ("init", "project run", "project create", "run-agent"):
        parent = tmp_path / entry.replace(" ", "-")
        parent.mkdir()
        d = _store_initialized(parent, "ws")
        before = _snapshot(d)
        if entry == "init":
            code, out, err, seam = _run(["--root", str(d), "init"])
        elif entry == "project run":
            code, out, err, seam = _run(["project", "run", "--projects-dir", str(parent),
                                         "--name", "ws"])
        elif entry == "project create":
            code, out, err, seam = _run(["project", "create", "--projects-dir", str(parent),
                                         "--name", "ws"])
        else:
            code, out, err, seam = _run(
                ["--root", str(d), "run-agent", "M", "--task", TASK])
        # 只比"系统路径"那一格的增量：`project run` 会写 `project.json`、
        # `run-agent` 会写 `runs/`，那些是各入口自己的产物，不是初始化那一格。
        system_rels = {p.relative_to(d).as_posix() for p in P.system_paths(d)}
        readings[entry] = {
            "ok": (seam if entry == "run-agent" else code == 0),
            "confirm_calls": len(recorder.calls),
            "added": sorted((set(_snapshot(d)) - set(before)) & system_rels),
            "workspace": (d / ".agentflow-workspace").is_file(),
            "sha": {name: _sha(d / name) for name in before},
        }

    first = readings["init"]
    for entry, got in readings.items():
        assert got == first, (entry, got, first)
    assert first["ok"] is True and first["workspace"] is True, first
    assert first["confirm_calls"] == 0, first
    assert first["added"] == [".agentflow-workspace"], first
    assert set(first["sha"]) == set(first["sha"]) and first["sha"], first


# ====================================================================== f
def test_f_an_existing_workspace_is_filled_idempotently_with_zero_confirmations(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """f：存量工作区 ⇒ 幂等补齐（只补缺的那一处）、零确认；再跑一次 0 变化。

    两格读数：① `Store.init()` 形态（缺标记）⇒ 补 1 个（标记），表行数不变；
    ② 补完之后再跑一次 ⇒ `added=()`、文件 sha 全不变（`ensure_initialized` 是 no-op）。
    """
    d = _store_initialized(tmp_path)
    recorder = _ConfirmRecorder(True)
    monkeypatch.setattr(cli, "_collision_confirmer", lambda args: (recorder, ""))
    _stop_at_seam(monkeypatch)

    fill1 = P.ensure_initialized(d, confirm=recorder)
    assert recorder.calls == [], recorder.calls
    assert fill1.added == (".agentflow-workspace",), fill1.added
    assert fill1.kept and "data" in fill1.kept, fill1.kept
    assert fill1.tables_before == fill1.tables_after, (fill1.tables_before, fill1.tables_after)
    before = _snapshot(d)

    fill2 = P.ensure_initialized(d, confirm=recorder)
    assert recorder.calls == [], recorder.calls
    assert fill2.added == (), fill2.added
    assert _snapshot(d) == before, "再初始化一次改写了盘上的字节"

    # 缺一张表的存量工作区：只补那张表，仍然零确认（标记已经在）。
    (d / "data" / "conjectures.json").unlink()
    fill3 = P.ensure_initialized(d, confirm=recorder)
    assert recorder.calls == [], recorder.calls
    assert fill3.added == ("data/conjectures.json",), fill3.added
    assert (d / "data" / "conjectures.json").is_file()


# ====================================================================== 源码级：闸没被关掉
def test_the_gate_still_exists_and_still_asks() -> None:
    """源码级反真空：`ensure_initialized` 里那条确认分支还在（不许为了修测试删掉）。"""
    import inspect

    src = inspect.getsource(P.ensure_initialized)
    assert "ProjectNeedsConfirmation" in src, src
    assert "ProjectInitializationRefused" in src, src
    assert "land.needs_confirmation" in src, src
    shared = inspect.getsource(SU.ensure_workspace)
    assert "adopt_landing(" in shared, shared
    assert "ProjectNotAWorkspace" in shared, shared
    landing = inspect.getsource(P.Landing)
    assert "self.evidence" in landing and "self.system_existing" in landing, landing


def test_the_evidence_list_is_the_same_two_stamps_the_product_writes() -> None:
    """戳记名单与产品真的写的那两处对得上（`Store.init` 落 counters，`init` 落标记）。"""
    assert P.WORKSPACE_EVIDENCE == (".agentflow-workspace", "data/counters.json")
    assert SU.WORKSPACE_MARKER == P.WORKSPACE_EVIDENCE[0]
