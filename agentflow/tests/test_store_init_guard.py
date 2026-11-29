"""`R-32` 的判据：`Store.init()` 不许在"不是工作区、又不是空目录"的地方凭空建库。

## 改前是什么样（`draft/28` §136.3 事故 B）

一个复核脚本对 `projects/` 下每个目录跑了 `Store(...).init()`，于是 `projects/manual-notes/`（人的文件夹，里面只有 `我的资料.txt`）被补出整套`data/`（19
个条目）+ `library/`。那个脚本的判态函数对它的判定自始至终是`not_a_project` —— 是它先动手、后判态。处置时删的只是建出来的 `data/`、`library/`；`我的资料.txt` 的 sha256
前后逐字节相同。产品级缺口：同一件事两个入口两种安全性 —— 工具层 `projects.ensure_project`有"拒绝外来目录"的守卫，直连 `Store` 没有。

## 这一组判据守什么

```text允许 init ⇔  root 不存在∨ data/ 已存在∨ .agentflow-workspace 在∨ root 里没有不属于本框架的条目（`store._WORKSPACE_ROOT_ENTRIES`）```

正/负控 + 一格"拒绝之后一个字节都没写"（这是这一组里最要紧的一格：只断言"抛了异常"是不够的 —— 一个先建目录再抛的实现照样能过那些断言）。

`draft/28` §176 补的一格（误拦方向）：判据的第一版把"除 `data/` 与 `library/`之外还有条目"一律当外来目录，于是工作区根里有
`projects/` 这种正常部署被拦下了（`tests/test_conductor_tools.py` 里那个布局在全量套件里当场变
红）。`test_a_workspace_root_holding_projects_is_allowed` 与`test_a_workspace_root_holding_a_stray_file_is_still_refused`
把这条边界两侧各钉一次。

`2026-11-10` 补的一格（`runs/`）：`start` 在 `init()` 之前就写 `runs/cache-active-*.json`，
白名单漏了 `runs` ⇒ 全新空目录永远 init 不了（真机两次 exit 1）。正控
`test_a_fresh_directory_holding_only_our_runs_is_allowed`、对偶负控
`test_runs_do_not_excuse_a_stranger_file_next_to_them`（`runs/` + `我的资料.txt` 仍拒绝、
点名里没有 `runs`）与反真空 `test_the_runs_entry_is_what_lets_a_fresh_directory_init`
（摘掉 `runs` ⇒ 第一条红）一起钉住。
"""
from __future__ import annotations

import pathlib

import pytest

from agentflow.store import Store, StoreError


def _foreign_dir(tmp_path: pathlib.Path) -> pathlib.Path:
    """造一个"人的文件夹"：有别人的文件，没有 `data/`。"""
    d = tmp_path / "manual-notes"
    d.mkdir()
    (d / "我的资料.txt").write_text("人类的东西，不许动\n", encoding="utf-8")
    return d


def test_refuses_to_init_a_foreign_directory(tmp_path: pathlib.Path):
    """负控（事故 B 的原样注入）：别人的文件夹 ⇒ 拒绝，且一个字节都不写。"""
    d = _foreign_dir(tmp_path)
    before = sorted((p.relative_to(d).as_posix(), p.read_bytes()) for p in d.rglob("*") if p.is_file())
    with pytest.raises(StoreError, match="拒绝 init"):
        Store(d).init()
    after = sorted((p.relative_to(d).as_posix(), p.read_bytes()) for p in d.rglob("*") if p.is_file())
    assert before == after, "拒绝之后文件集合/内容必须逐字节不变"
    assert sorted(p.name for p in d.iterdir()) == ["我的资料.txt"], "不许留下 data/ 或 library/"
    assert not (d / "data").exists() and not (d / "library").exists()


def test_force_overrides_the_guard_and_says_what_it_does(tmp_path: pathlib.Path):
    """`force=True` 是"确认就要在这里建"的出口 ⇒ 它必须真的建出来。"""
    d = _foreign_dir(tmp_path)
    Store(d).init(force=True)
    assert Store(d).exists()
    assert (d / "我的资料.txt").is_file(), "force 也不许删别人的文件"


def test_a_fresh_directory_is_allowed(tmp_path: pathlib.Path):
    """正控①：新目录（不存在）⇒ 允许。"""
    d = tmp_path / "brand-new"
    Store(d).init()
    assert d.is_dir() and Store(d).exists()


def test_an_empty_directory_is_allowed(tmp_path: pathlib.Path):
    """正控②：空目录 ⇒ 允许（它就是"新工作区"的形态）。"""
    d = tmp_path / "empty"
    d.mkdir()
    Store(d).init()
    assert Store(d).exists()


def test_an_existing_workspace_missing_a_table_is_still_allowed(tmp_path: pathlib.Path):
    """正控③：有 `data/` 的旧工作区（缺一张表）⇒ 允许补齐。

    这一格是判据的边界，不许被"看起来更严"的改法吃掉：`draft/30` §T1 加
    `conjectures` 表时，就是靠 `init()` 给 8 个旧项目补的那一张 —— 判据要拦的是
    "在别人的目录里凭空建库"，不是"表不齐"。
    """
    d = tmp_path / "ws"
    Store(d).init()
    missing = d / "data" / "conjectures.json"
    missing.unlink()
    assert not Store(d).exists()
    Store(d).init()
    assert Store(d).exists() and missing.is_file()


def test_a_directory_holding_only_our_two_names_is_allowed(tmp_path: pathlib.Path):
    """正控④：只有空 `library/`（没有 `data/`）⇒ 允许（它是我们的两样之一，不是外来内容）。"""
    d = tmp_path / "libs-only"
    (d / "library").mkdir(parents=True)
    Store(d).init()
    assert Store(d).exists()


def test_a_workspace_root_holding_projects_is_allowed(tmp_path: pathlib.Path):
    """正控⑤（误拦方向）：工作区根里已经有 `projects/<名字>/` ⇒ 必须允许 init。

    这是本判据第一版真实拦错的那一格（§176）：项目文件夹就住在工作区根下面，
    所以"根里有 `projects/`"是正常部署，不是外来内容。
    `tests/test_conductor_tools.py::test_ensure_project_refuses_foreign_directory`
    造的就是这个布局，第一版判据让它红在"根 init 被拒"上。
    """
    d = tmp_path / "ws-root"
    (d / "projects" / "manual-notes").mkdir(parents=True)
    (d / "projects" / "manual-notes" / "notes.txt").write_text("别人的东西", encoding="utf-8")
    Store(d).init()
    assert Store(d).exists()
    assert (d / "projects" / "manual-notes" / "notes.txt").is_file(), "别人的文件一个字都不许动"


def test_a_workspace_root_holding_a_stray_file_is_still_refused(tmp_path: pathlib.Path):
    """负控（同一条边界的另一侧）：根里除了我们的东西还有别人的文件 ⇒ 照旧拒绝。

    没有这一格，"把白名单放得很宽"（例如允许一切目录）也能让上一格通过 ——
    两格必须成对存在，否则这条判据的判别力不可见。
    """
    d = tmp_path / "ws-root-with-notes"
    (d / "projects").mkdir(parents=True)
    (d / "我的资料.txt").write_text("人类的东西，不许动\n", encoding="utf-8")
    with pytest.raises(StoreError, match="拒绝 init"):
        Store(d).init()
    assert not (d / "data").exists()


def _runs_record(d: pathlib.Path, sid: str = "20261110") -> pathlib.Path:
    """造一条 `start` 在 `init()` 之前会写下的运行记录（`cachectl` 的形状）。

    2026-11-10 真机事故：`--root` 指向一个全新空目录时，`start` 先经
    `cachectl.record_active_run` 写下 `runs/cache-active-<会话号>.json`，再走到
    `Store.init()`；守卫把刚写下的 `runs/` 当外来条目 ⇒ 全新空目录永远 init 不了。
    """
    p = d / "runs" / f"cache-active-{sid}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text('{"schema": 1, "kind": "cache_active"}\n', encoding="utf-8")
    return p


def test_a_fresh_directory_holding_only_our_runs_is_allowed(tmp_path: pathlib.Path):
    """正控⑥（`runs/`）：空目录 + 框架自己写的 `runs/cache-active-*.json` ⇒ 允许 init。

    这一格就是 2026-11-10 真机两次 exit 1 的原样注入（改前 `runs` 不在白名单里，
    `Store(root).init()` 抛"里面有 1 个不属于我们的条目：['runs']"）。
    """
    d = tmp_path / "ws-with-runs"
    record = _runs_record(d)
    assert sorted(p.name for p in d.iterdir()) == ["runs"]
    Store(d).init()
    assert Store(d).exists()
    assert record.is_file(), "`runs/` 是框架自己的目录，init 不许删它/改它"


def test_runs_do_not_excuse_a_stranger_file_next_to_them(tmp_path: pathlib.Path):
    """负控（白名单不许放宽成"什么都收"）：`runs/` + `我的资料.txt` ⇒ 照旧拒绝。

    点名里只该有 `我的资料.txt`：`runs` 进了白名单，但它不进拒绝文案。
    """
    d = tmp_path / "ws-root-with-runs-and-notes"
    _runs_record(d)
    (d / "我的资料.txt").write_text("人类的东西，不许动\n", encoding="utf-8")
    with pytest.raises(StoreError, match="拒绝 init") as caught:
        Store(d).init()
    message = str(caught.value)
    assert "['我的资料.txt']" in message, message
    assert "'runs'" not in message, f"`runs` 已是我们自己的目录，不该被点名：{message}"
    assert not (d / "data").exists() and not (d / "library").exists()
    assert (d / "我的资料.txt").is_file()


def test_the_runs_entry_is_what_lets_a_fresh_directory_init(tmp_path: pathlib.Path):
    """反真空：把 `runs` 从白名单摘掉 ⇒ 上一条正控当场变红。

    没有这一格，`_runs_record()` 那一格可以靠"别的入口恰好放行"通过而看不出
    `runs` 这个条目是否真的在起作用。摘掉之后拒绝文案必须点名 `runs`
    （这正是 2026-11-10 真机上那句 `['runs']`）；恢复之后同一个目录必须 init 成功。
    """
    from agentflow import store as S

    d = tmp_path / "ws-runs-anti-vacuum"
    _runs_record(d)
    before = S._WORKSPACE_ROOT_ENTRIES
    try:
        S._WORKSPACE_ROOT_ENTRIES = before - {"runs"}
        with pytest.raises(StoreError, match="runs") as caught:
            Store(d).init()
        assert "['runs']" in str(caught.value), str(caught.value)
    finally:
        S._WORKSPACE_ROOT_ENTRIES = before
    assert not (d / "data").exists(), "拒绝之后一个字节都不写"
    Store(d).init()
    assert Store(d).exists()


def test_the_guard_predicate_itself_answers_the_four_shapes(tmp_path: pathlib.Path):
    """判据本体的诸态（直接问那个谓词，不经过建文件）：这是"判据可判"的证据。

    没有这一格的话，上面几格全部可以靠"`init()` 里随手写一句 if"通过，
    而那句 if 的正确性没有任何地方看得见。
    """
    fresh = Store(tmp_path / "not-created")
    assert fresh._foreign_dir_guard_should_refuse() is False
    empty = tmp_path / "empty"
    empty.mkdir()
    assert Store(empty)._foreign_dir_guard_should_refuse() is False
    foreign = Store(_foreign_dir(tmp_path))
    assert foreign._foreign_dir_guard_should_refuse() is True
    ws = tmp_path / "ws2"
    Store(ws).init()
    assert Store(ws)._foreign_dir_guard_should_refuse() is False
    marked = tmp_path / "marked"
    marked.mkdir()
    (marked / ".agentflow-workspace").write_text("{}", encoding="utf-8")
    assert Store(marked)._foreign_dir_guard_should_refuse() is False, "工作区标记 = 我们的目录"
    with_projects = tmp_path / "with-projects"
    (with_projects / "projects").mkdir(parents=True)
    assert Store(with_projects)._foreign_dir_guard_should_refuse() is False
    with_stranger = tmp_path / "with-stranger"
    with_stranger.mkdir()
    (with_stranger / "别人的东西.txt").write_text("x", encoding="utf-8")
    assert Store(with_stranger)._foreign_dir_guard_should_refuse() is True


# ---------------------------------------------------------------- 新布局正控（B2b-2）


def test_init_builds_work_and_never_reports(tmp_path: pathlib.Path):
    """2026-11-22 落点规范：`init()` 之后根下有 `work/`、没有 `reports/`。

    这条是新布局的正控：只查"`work/` 在不在"会让"顺手建了 `reports/`"蒙过去；
    两个方向一起查，才是"新布局从这里开始"的机器读数。
    """
    ws = tmp_path / "fresh"
    Store(ws).init()
    names = {p.name for p in ws.iterdir() if p.is_dir()}
    assert "work" in names, f"init 没建 work/：{sorted(names)}"
    assert "reports" not in names, f"init 不该建退役目录 reports/：{sorted(names)}"


def test_a_fresh_directory_holding_only_work_is_allowed(tmp_path: pathlib.Path):
    """`work/` 进了根白名单：先建 `work/` 再 `init` 不拒（与 `runs/` 同一条理由）。"""
    ws = tmp_path / "with-work"
    (ws / "work" / "F").mkdir(parents=True)
    (ws / "work" / "handoffs.jsonl").write_text("", encoding="utf-8")
    assert Store(ws)._foreign_dir_guard_should_refuse() is False
    Store(ws).init()
    assert (ws / "data").is_dir()
