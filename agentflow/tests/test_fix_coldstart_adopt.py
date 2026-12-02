# -*- coding: utf-8 -*-
"""FIX-COLDSTART 的判据：初始化只有一条算法（扫描 → 重名确认 → 只补缺）。

业主 2026-11-30 的逐字口径：

> 「系统初始化时无法读出究竟哪种情况，一律扫一遍，没重名则静默初始化，有则提醒，
> 确认后补缺。」

所以本文件不测"这是老工作区 / 继承来的 / 散落文件" —— 产品里也不许有那种判断。
判据只钉四步算法的两端：

| 条目 | 判据 |
|---|---|
| a | 空文件夹 / 无文件夹 ⇒ 静默初始化（不调确认）；贴读数证明没走确认分支 |
| b | 零散文件、与系统默认名无重名 ⇒ 静默初始化，原文件 sha256 不变 |
| c | 老工作区（已有表）缺一张表 ⇒ 只补缺；原有表行数不变 |
| d | 继承来的工作区（有 data 表、无 `.agentflow-workspace`）⇒ 同上（同一条代码路径） |
| e | 有重名目录 ⇒ 确认分支：非交互按"未确认"退出、逐条点名、零写入；确认后才初始化 |
| f | 用户答「有问题」⇒ 不初始化、退出、零字节写入 |
| g | 反真空：摘掉确认分支（扫描器把重名集折叠成空）⇒ e/f 红 |
| h | 反真空：无重名也走确认 ⇒ a/b 红 |
| i | 产品里不许出现"按存在性分类"的初始化分支（源码 + 运行期各一条） |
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
from agentflow import verify as V
from agentflow import workspacereadme as WR
from agentflow.store import Store


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _snapshot(path: Path) -> dict[str, str]:
    return {p.relative_to(path).as_posix(): _sha(p)
            for p in sorted(path.rglob("*")) if p.is_file()}


def _run(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    try:
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main(argv)
    except SystemExit as exc:
        code = int(exc.code or 0)
    return int(code), out.getvalue(), err.getvalue()


def _scattered(parent: Path, name: str = "paper-rewrite-1") -> Path:
    project = parent / name
    project.mkdir(parents=True)
    (project / "论文.pdf").write_bytes(b"%PDF-1.7\n% user dropped this paper\n")
    (project / "我的笔记.txt").write_text("别动我\n", encoding="utf-8")
    return project


def _card(project: Path) -> dict:
    return json.loads((project / "project.json").read_text(encoding="utf-8"))


class _Confirm:
    """记录确认分支有没有被走到（并给一个固定答复）。"""

    def __init__(self, answer: bool = True) -> None:
        self.answer = answer
        self.calls: list[tuple[str, ...]] = []

    def __call__(self, collisions: tuple[str, ...]) -> bool:
        self.calls.append(tuple(collisions))
        return self.answer


# ====================================================================== a
def test_an_empty_or_missing_folder_initializes_silently(tmp_path: Path) -> None:
    """a：空文件夹 / 无文件夹 ⇒ 静默初始化；确认分支一次都不许被走到。"""
    for name, make in (("missing", False), ("empty", True)):
        target = tmp_path / name
        if make:
            target.mkdir()
        confirm = _Confirm()
        fill = P.ensure_initialized(target, confirm=confirm)
        assert confirm.calls == [], f"{name}：不该走确认分支，实走 {confirm.calls}"
        assert (target / "data" / "counters.json").is_file(), name
        assert ".agentflow-workspace" in fill.added, name


# ====================================================================== b
def test_scattered_files_without_a_name_collision_initialize_silently(
        tmp_path: Path) -> None:
    """b：零散文件、与系统默认名无重名 ⇒ 静默初始化；原文件 sha256 不变。"""
    project = _scattered(tmp_path)
    before = _snapshot(project)
    confirm = _Confirm()

    fill = P.ensure_initialized(project, confirm=confirm)

    assert confirm.calls == [], f"无重名却走了确认分支：{confirm.calls}"
    for name, digest in before.items():
        assert _sha(project / name) == digest, f"原有文件被改了：{name}"
    assert [e.name for e in fill.loose] == ["我的笔记.txt", "论文.pdf"], fill.loose
    assert fill.added and ".agentflow-workspace" in fill.added, fill.added


# ====================================================================== c
def test_an_old_workspace_only_gets_the_missing_table(tmp_path: Path) -> None:
    """c：老工作区（已有表）⇒ 只补缺；贴"补了哪张表"与"原有表行数不变"。"""
    root = tmp_path / "projects"
    P.create_project(P.resolve(root, "p1", start="auto"))
    project = root / "p1"
    # 造一行已有数据 + 删掉一张表（模拟旧 schema 缺表）。
    from agentflow import schema as S

    store = Store(project)
    row = S.Literature(lit_id="000001", title="原有的一行", type="J", summary="",
                       path="", source_request_ids=[], authors=[], download={})
    with store.tx("literature", actor="test") as tx:
        tx.upsert("literature", row.to_dict())
    (project / "data" / "conjectures.json").unlink()
    lit_before = _sha(project / "data" / "literature.json")

    fill = P.ensure_initialized(project, confirm=_Confirm(True))

    assert "data/conjectures.json" in fill.added, fill.added
    assert "data/conjectures.json" not in fill.kept, fill.kept
    assert _sha(project / "data" / "literature.json") == lit_before, "原有表被改写了"
    assert fill.tables_before.get("literature") == 1, fill.tables_before
    assert fill.tables_after.get("literature") == 1, fill.tables_after


# ====================================================================== d
def test_an_inherited_workspace_takes_the_same_path(tmp_path: Path) -> None:
    """d：有 data 表、无 `.agentflow-workspace` ⇒ 同一条代码路径（只补缺，表行不变）。

    "同一条路径"用运行期证据钉：初始化期间 `projects.classify` 被换成会抛异常的函数，
    两个目录（散落文件 / 继承来的）都必须照样初始化成功 —— 初始化不读那四档分类。
    """
    inherited = tmp_path / "inherited"
    (inherited / "data").mkdir(parents=True)
    (inherited / "data" / "literature.json").write_text(json.dumps({
        "schema_version": 2,
        "rows": [{"lit_id": "lit-000001", "title": "继承来的第一行"},
                 {"lit_id": "lit-000002", "title": "继承来的第二行"}],
    }, ensure_ascii=False), encoding="utf-8")
    lit_before = _sha(inherited / "data" / "literature.json")
    scattered = _scattered(tmp_path / "other")

    def _no_classification(*_a, **_k):  # pragma: no cover - 走到这里就是缺陷
        raise AssertionError("初始化调用了 classify —— 那正是业主不许的'情况分类'")

    import agentflow.projects as module

    real_classify = module.classify
    module.classify = _no_classification
    try:
        fill_inherited = P.ensure_initialized(inherited, confirm=_Confirm(True))
        fill_scattered = P.ensure_initialized(scattered, confirm=_Confirm(True))
    finally:
        module.classify = real_classify

    assert ".agentflow-workspace" in fill_inherited.added, fill_inherited.added
    assert _sha(inherited / "data" / "literature.json") == lit_before, "继承来的表被改写了"
    assert fill_inherited.tables_before.get("literature") == 2, fill_inherited.tables_before
    assert fill_inherited.tables_after.get("literature") == 2, fill_inherited.tables_after
    assert fill_inherited.loose == (), "data/ 是系统名，不该被记成用户条目"
    assert fill_scattered.loose and [e.name for e in fill_scattered.loose] == [
        "我的笔记.txt", "论文.pdf"], fill_scattered.loose


# ====================================================================== e
def test_a_name_collision_requires_confirmation_and_writes_nothing_when_unconfirmed(
        tmp_path: Path) -> None:
    """e：有重名目录 ⇒ 确认分支：非交互（confirm=None）受控拒、逐条点名、零写入。"""
    project = tmp_path / "p1"
    (project / "library").mkdir(parents=True)
    (project / "library" / "用户自己放的.pdf").write_bytes(b"%PDF user\n")
    before = _snapshot(project)

    with pytest.raises(P.ProjectNeedsConfirmation) as caught:
        P.ensure_initialized(project)

    message = str(caught.value)
    assert "`library`" in message, message
    assert P.CONFIRM_QUESTION in message, message
    assert "一个字节都不写" in message and "--yes" in message, message
    assert _snapshot(project) == before, "未确认时不许写任何字节"
    assert not (project / ".agentflow-workspace").exists()

    # 确认无误之后才初始化：只补缺，用户文件仍逐字节不变。
    fill = P.ensure_initialized(project, confirm=_Confirm(True))
    assert fill.added and ".agentflow-workspace" in fill.added, fill.added
    assert (project / "library" / "用户自己放的.pdf").read_bytes() == b"%PDF user\n"


def test_cli_init_refuses_an_unconfirmed_collision_and_takes_yes(tmp_path: Path) -> None:
    """e（CLI 端）：`init` 非交互 ⇒ 退出码 2、点名路径、零写入；`--yes` 才补缺。"""
    project = tmp_path / "p1"
    (project / "library").mkdir(parents=True)
    (project / "library" / "用户自己放的.pdf").write_bytes(b"%PDF user\n")
    before = _snapshot(project)

    code, out, err = _run(["--root", str(project), "init", "--no-ask"])
    assert code == 2, (code, out, err)
    assert "library" in err and P.CONFIRM_QUESTION in err, err
    assert _snapshot(project) == before, "未确认时不许写任何字节"

    code, out, err = _run(["--root", str(project), "init", "--yes"])
    assert code == 0, (code, out, err)
    assert (project / ".agentflow-workspace").is_file()
    assert (project / "library" / "用户自己放的.pdf").read_bytes() == b"%PDF user\n"


# ====================================================================== f
def test_answering_there_is_a_problem_stops_without_writing(tmp_path: Path) -> None:
    """f：用户答「有问题」⇒ 不初始化、退出、零字节写入（sha256 前后相同）。"""
    project = _scattered(tmp_path)
    (project / "data").mkdir()
    (project / "data" / "用户自己的.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    before = _snapshot(project)

    with pytest.raises(P.ProjectInitializationRefused) as caught:
        P.ensure_initialized(project, confirm=_Confirm(False))

    assert "有问题" in str(caught.value), str(caught.value)
    assert _snapshot(project) == before, "答「有问题」之后不许写任何字节"
    assert not (project / ".agentflow-workspace").exists()
    assert not (project / "data" / "counters.json").exists()


# ====================================================================== g
def test_without_the_confirmation_branch_the_collision_tests_go_red(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """g（反真空）：把扫描器的重名集折叠成空 ⇒ e/f 依赖的"先拒"不再发生（红）。"""
    project = tmp_path / "p1"
    (project / "library").mkdir(parents=True)
    (project / "library" / "用户自己放的.pdf").write_bytes(b"%PDF user\n")

    real = P.inspect_landing
    monkeypatch.setattr(P, "inspect_landing", lambda path, name=None: real(path, name=name))
    with pytest.raises(P.ProjectNeedsConfirmation):
        P.ensure_initialized(project)

    def _collapsed(path, name=None):
        land = real(path, name=name)
        return type(land)(name=land.name, path=land.path, exists=land.exists,
                          is_dir=land.is_dir, empty=land.empty,
                          system_existing=(), system_missing=land.system_missing,
                          loose=land.loose)

    monkeypatch.setattr(P, "inspect_landing", _collapsed)
    P.ensure_initialized(project)  # 不再拒
    assert (project / ".agentflow-workspace").is_file(), "折叠重名集后应当直接初始化（即 e 变红）"


# ====================================================================== h
def test_if_no_collision_also_asked_then_the_silent_tests_go_red(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """h（反真空）：让"无重名"也走确认 ⇒ a/b 的"确认一次都没走"必须变红。"""
    project = _scattered(tmp_path)
    confirm = _Confirm(True)
    P.ensure_initialized(project, confirm=confirm)
    assert confirm.calls == []

    real = P.inspect_landing

    def _always_collides(path, name=None):
        land = real(path, name=name)
        return type(land)(name=land.name, path=land.path, exists=land.exists,
                          is_dir=land.is_dir, empty=land.empty,
                          system_existing=("data",), system_missing=land.system_missing,
                          loose=land.loose)

    monkeypatch.setattr(P, "inspect_landing", _always_collides)
    project2 = _scattered(tmp_path / "second")
    confirm2 = _Confirm(True)
    P.ensure_initialized(project2, confirm=confirm2)
    assert confirm2.calls, "把'无重名'也当重名时，a/b 的判据必须红（确认被走到了）"


# ====================================================================== i
def test_the_initializer_has_no_case_classification() -> None:
    """i：初始化本体里不许出现"按存在性分类"的分支（源码级反真空，跳过 docstring）。"""
    import ast
    import inspect as _inspect
    import textwrap

    tree = ast.parse(textwrap.dedent(_inspect.getsource(P.ensure_initialized)))
    fn = tree.body[0]
    body = fn.body[1:] if (fn.body and isinstance(fn.body[0], ast.Expr)
                           and isinstance(fn.body[0].value, ast.Constant)) else fn.body
    dumped = ast.dump(ast.Module(body=body, type_ignores=[]))
    for forbidden in ("classify", "not_a_project", "ref.state", "land.state"):
        assert forbidden not in dumped, f"初始化里出现了情况分类：{forbidden!r}"


def test_the_system_path_list_is_what_init_really_creates(tmp_path: Path) -> None:
    """名录唯一来源的另一半：`system_paths` 必须与真跑一次初始化建出来的完全一致。

    2026-12-02（README-SEED）重钉：初始化会额外落一份工作区 `README.md`，它刻意
    不进 `system_paths()`（进去就会让用户自己的 README 变成"重名"）。所以这一条
    从"`listed == created`"改成"`listed == created - {README.md}`"，并加两条断言：
    README 真的落了、README 不在名录里 —— 强度不变，多钉住"多出来的只能是这一个"。
    """
    fresh = tmp_path / "fresh"
    P.ensure_initialized(fresh)
    created = {p.relative_to(fresh).as_posix() for p in fresh.rglob("*")}
    listed = {p.relative_to(fresh).as_posix() for p in P.system_paths(fresh)}
    assert (fresh / WR.README_NAME).is_file(), "初始化没有落工作区 README"
    assert WR.README_NAME not in listed, (
        "README 进了系统清单：用户自己的 README 会在初始化时被算成重名")
    assert listed == created - {WR.README_NAME}, {
        "只列了却没建": sorted(listed - (created - {WR.README_NAME})),
        "建了却没列（README 之外）": sorted((created - {WR.README_NAME}) - listed)}


# ====================================================================== 三个入口 + 读数
def test_init_run_and_create_reach_the_same_conclusion(tmp_path: Path) -> None:
    """三个入口（init / project run / project create）在散落文件目录上给同一结论。

    2026-12-01：`project create` 不再带 `--paper` —— 它和另外两个入口一样只是
    "初始化这个落点"，不给就不知道该铺什么的那一刻已经没了（要读什么由 M 按提示词读）。
    """
    results: dict[str, dict] = {}
    for entry in ("init", "run", "create"):
        root = tmp_path / f"landing-{entry}"
        root.mkdir()
        project = _scattered(root)
        before = _snapshot(project)
        if entry == "init":
            code, out, err = _run(["--root", str(project), "init"])
        elif entry == "run":
            code, out, err = _run(["project", "run", "--projects-dir", str(root),
                                   "--name", "paper-rewrite-1"])
        else:
            code, out, err = _run(["project", "create", "--projects-dir", str(root),
                                   "--name", "paper-rewrite-1"])
        results[entry] = {
            "exit": code, "err": err,
            "workspace": (project / ".agentflow-workspace").is_file(),
            "user_files": [u["name"] for u in _card(project).get("user_files") or []],
            "sha": {name: _sha(project / name) for name in before},
        }
    for entry, got in results.items():
        assert got["exit"] == 0, (entry, got)
        assert got["workspace"] is True, entry
        assert got["user_files"] == ["我的笔记.txt", "论文.pdf"], (entry, got)
    assert len({tuple(sorted(g["sha"].items())) for g in results.values()}) == 1, results


def test_an_initialized_workspace_yields_readings(tmp_path: Path) -> None:
    """初始化之后能出读数：`inspect stats` / `verify` 都读得出来（不要求绿）。"""
    project = _scattered(tmp_path)
    P.adopt_landing(project)
    report = V.verify_all(Store(project)).to_dict()
    assert isinstance(report.get("ok"), bool), report
    for argv in (["--root", str(project), "inspect", "stats"],
                 ["--root", str(project), "verify"]):
        code, out, err = _run(argv)
        assert (out + err).strip(), f"{argv[-1]} 没有出读数"
        assert code in (0, 1), (argv, code, out, err)


def test_initialization_is_idempotent(tmp_path: Path) -> None:
    """对同一目录再次初始化 ⇒ 0 变化、不重复记条目。"""
    project = _scattered(tmp_path)
    P.adopt_landing(project, now="2026-01-01T00:00:00+08:00")
    before = (project / "project.json").read_bytes()
    fill = P.ensure_initialized(project)
    assert fill.added == (), fill.added
    got = P.adopt_landing(project, now="2026-02-02T00:00:00+08:00")
    assert got["created"] is False, got
    assert (project / "project.json").read_bytes() == before, "再次初始化不许改项目卡"
    assert [u["name"] for u in got["card"]["user_files"]] == ["我的笔记.txt", "论文.pdf"], got
