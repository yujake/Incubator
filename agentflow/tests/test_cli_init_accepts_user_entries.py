# -*- coding: utf-8 -*-
"""判据（D5）：`init` / `run-agent` 认得"这个目录里已经有用户的投料"。

## 改前是什么样（业主的原话）

    里面有 2 个不属于我们的条目：[...]

用户把一篇 PDF（外加它自己的附件）丢进一个文件夹，再 `agentflow --root <那个文件夹> init`
进去 —— `store.Store.init()` 的 `R-32` 判据（`_foreign_dir_guard_should_refuse`）
按"既没有 `data/`、又不是空目录、也不是工作区标记"拒绝。那条判据本身是对的
（它挡的是"在别人的目录里凭空建库"，见 `draft/28` §136.3 事故 B），缺的是
一条由用户明说的出口：`init --force` 是"清空重建"，不该被拿来当"我认这个目录"用。

## 这一份守什么（两条成对，缺一条就没有判别力）

| 判据 | 落点 |
|---|---|
| ① 带 `--allow-foreign-entries` ⇒ init 成功，用户的文件一个字节不动 | `cli.main(["init", ...])` 退出码 0 + `data/` 齐 + `.agentflow-workspace` 落盘 |
| ② 不带这个开关 ⇒ 也收编（2026-11-30 业主口径：非空不是拒绝理由），原文件逐字节不变、逐条记进项目卡 | 退出码 0 + `project.json` 的 `user_files` |
| ③ 对照（真正的拒）：目录里有与系统默认同名的路径（重名）⇒ 非交互按「未确认」退出、点名路径、零写入 | 退出码 2 + stderr 里有路径名与 `--yes` |

`run-agent` 那一侧：同一份初始化（`projects.ensure_initialized`）—— 非空、无重名的
目录不给任何开关也收编（2026-12-01 业主裁定）；碰上有重名的一档才谈得上确认。
那条路不走真模型调用（会花钱）：把 `_agent_seam_factory` 换成一个哨兵异常，
证明"初始已经成功、然后才走到接模型那一步"。

## 为什么不动 `store.py`

`R-32` 的判据本体是禁改区（`schema-migration`）。这一批只在它的三条出路之外
补第四条命令行路子 —— 落 `.agentflow-workspace`（`store.init` 自己的白名单出口，
`store.py:_foreign_dir_guard_should_refuse` 明写着它）之后再 init，判据一个字没改。
"""

from __future__ import annotations

import json
import pathlib

import pytest

from agentflow import cli

#: 那个"用户的文件夹"里的两样东西（业主原话里的 2 个条目）。
PDF = b"%PDF-1.7\n% not a real pdf, just bytes\n"
NOTE = "这篇我先放这儿，等会再让系统读。\n"


class _StopAtSeam(RuntimeError):
    """哨兵：走到"接模型"那一步就停（证明 init 已经跑完了，而且没有花一分钱）。"""


def _stop_at_seam(monkeypatch: pytest.MonkeyPatch) -> None:
    """把接缝换成哨兵（`settings.json` 里可能有真 key ⇒ 一次真调用就是钱）。"""

    def _boom(*_a, **_k):
        raise _StopAtSeam("走到接模型这一步就停")

    monkeypatch.setattr(cli, "_agent_seam_factory", _boom)


def _user_folder(tmp_path: pathlib.Path) -> pathlib.Path:
    """造一个"人的文件夹"：一篇 PDF + 一张便签，没有 `data/`。"""
    d = tmp_path / "投料"
    d.mkdir()
    (d / "paper.pdf").write_bytes(PDF)
    (d / "note.txt").write_text(NOTE, encoding="utf-8")
    return d


def _tree(d: pathlib.Path) -> dict[str, bytes]:
    """这棵树里每个文件的字节（判"一个字节都不许动"用）。"""
    return {p.relative_to(d).as_posix(): p.read_bytes() for p in d.rglob("*") if p.is_file()}


# ====================================================================== ① 带开关 ⇒ 成
def test_init_with_the_switch_accepts_a_folder_holding_user_files(
        tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    """判据 ①：只放一篇 PDF 的目录 + `--allow-foreign-entries` ⇒ init 成功。

    改前红：`init` 没有这个开关 ⇒ argparse 以退出码 2 拒绝（"unrecognized arguments"），
    目录里一个 `data/` 都不会出现。
    """
    d = _user_folder(tmp_path)
    before = _tree(d)

    code = cli.main(["--root", str(d), "init", "--allow-foreign-entries"])

    out = capsys.readouterr()
    assert code == 0, (code, out.err, out.out)
    assert (d / "data" / "counters.json").is_file(), "init 没有建出 data/"
    assert (d / "library").is_dir(), "init 没有建出 library/"
    marker = d / ".agentflow-workspace"
    assert marker.is_file(), (
        "没有落工作区标记：`store` 的白名单出口是 `.agentflow-workspace`，"
        "不落它就只能靠 `--force`（那是清空重建，不是'我认这个目录'）")
    text = marker.read_text(encoding="utf-8")
    assert text.startswith("agentflow workspace"), text
    assert "accepted_foreign_entries=2" in text, text

    after = _tree(d)
    for name, body in before.items():
        assert after.get(name) == body, f"用户的文件被动了：{name}"
    assert "[init] 已初始化" in out.out, out.out


# ====================================================================== ② 不带 ⇒ 也收编
def test_without_the_switch_it_adopts_and_keeps_every_byte(
        tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    """判据 ②（另一端）：不给开关 ⇒ 也收编，用户的文件逐字节不变。

    业主 2026-11-30 的统一口径：「在已有文件夹上初始化」是正路，不是例外 ——
    `init` / `project run` / `project create` 三条入口在同一目录上给同一结论。
    收编做的事只有：落 `.agentflow-workspace` + `project.json`（原条目逐条记进
    `user_files`）、补表；一个字节都不覆盖。
    """
    d = _user_folder(tmp_path)
    before = _tree(d)

    code = cli.main(["--root", str(d), "init"])

    out = capsys.readouterr()
    assert code == 0, (code, out.err, out.out)
    assert (d / "data" / "counters.json").is_file(), "init 没有建出 data/"
    assert (d / ".agentflow-workspace").is_file(), "没有落工作区标记"
    card = json.loads((d / "project.json").read_text(encoding="utf-8"))
    assert [u["name"] for u in card["user_files"]] == ["note.txt", "paper.pdf"], card
    after = _tree(d)
    for name, body in before.items():
        assert after.get(name) == body, f"用户的文件被动了：{name}"
    assert "补齐" in out.out, out.out


# ====================================================================== ③ 真正的拒
def test_init_refuses_an_unconfirmed_name_collision(
        tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    """对照（2026-11-30 口径里的拒）：盘上已有与系统默认同名的路径（这里是 `library/`）。

    非交互（`--no-ask`）不许默认放行：退出码 2、逐条点名、零写入（marker / data 都没多）。
    `--yes` 才补缺，且 `library/` 里的用户文件逐字节不变。
    """
    d = _user_folder(tmp_path)
    (d / "library").mkdir()
    (d / "library" / "用户自己放的.pdf").write_bytes(b"%PDF user\n")
    before = _tree(d)

    code = cli.main(["--root", str(d), "init", "--no-ask"])

    out = capsys.readouterr()
    assert code == 2, (code, out.err, out.out)
    assert "library" in out.err and "--yes" in out.err, out.err
    assert _tree(d) == before, "未确认时文件集合/内容必须逐字节不变"
    assert not (d / ".agentflow-workspace").exists(), "未确认时不许落标记"

    code = cli.main(["--root", str(d), "init", "--yes"])
    out = capsys.readouterr()
    assert code == 0, (code, out.err, out.out)
    assert (d / ".agentflow-workspace").is_file()
    assert (d / "library" / "用户自己放的.pdf").read_bytes() == b"%PDF user\n"


# ====================================================================== run-agent 那一侧
def test_run_agent_adopts_the_same_folder_without_any_flag(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """`run-agent` 走同一份初始化：非空、与系统默认名无重名 ⇒ 不需要任何 flag 就收编。

    2026-12-01 业主裁定（逐字）：「如果本身就没有重名文件夹，更别说重名同路径的系统
    默认文件，则根本不需弹出提醒直接初始化」。

    改前红：`run-agent` 走的是 `startup.init_workspace`（`Store.init()` 的外来条目
    守卫），只放了一篇 PDF 的目录被拒，文案教 `--allow-foreign-entries` ——
    而 `init` / `project run` / `project create` 早就走 `projects.ensure_initialized` 了。
    """
    d = _user_folder(tmp_path)
    before = _tree(d)
    _stop_at_seam(monkeypatch)

    with pytest.raises(_StopAtSeam):
        cli.main(["--root", str(d), "run-agent", "M", "--task", "读一下那篇 PDF"])
    assert (d / "data" / "counters.json").is_file(), "run-agent 那条路上初始化没成功"
    assert (d / ".agentflow-workspace").is_file(), "没有落工作区标记"
    after = _tree(d)
    for name, body in before.items():
        assert after.get(name) == body, f"收编时动了用户的文件：{name}"


def test_run_agent_refuses_an_unconfirmed_collision_and_takes_the_confirmation(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str]) -> None:
    """对照（真正的拒）：`run-agent` 碰上重名而非交互 ⇒ 退出码 2、点名路径、零写入；
    `--allow-foreign-entries`（与 `--yes` 同义）在那一步表示「已确认」。

    改前：这个目录靠 `--allow-foreign-entries` 才能进；改后它靠的是"重名集非空" ——
    没有重名的非空目录（见上一条）根本不需要它。
    """
    d = _user_folder(tmp_path)
    (d / "library").mkdir()
    (d / "library" / "用户自己放的.pdf").write_bytes(b"%PDF user\n")
    before = _tree(d)
    _stop_at_seam(monkeypatch)
    # 解析层：两个"已确认"的写法 run-agent 都认识（`--allow-foreign-entries` 与 `--yes` 同义）。
    parser = cli.build_parser()
    got = parser.parse_args(["--root", str(d), "run-agent", "M", "--task", "x",
                             "--allow-foreign-entries"])
    assert got.allow_foreign_entries is True
    got = parser.parse_args(["--root", str(d), "run-agent", "M", "--task", "x", "--yes"])
    assert got.yes is True

    code = cli.main(["--root", str(d), "run-agent", "M", "--task", "读一下那篇 PDF"])
    out = capsys.readouterr()
    assert code == 2, (code, out.err, out.out)
    assert "library" in out.err and "--yes" in out.err, out.err
    assert _tree(d) == before, "未确认时不许写任何字节"
    assert not (d / "data").exists(), "未确认时不许建 data/"

    with pytest.raises(_StopAtSeam):
        cli.main(["--root", str(d), "run-agent", "M", "--task", "读一下那篇 PDF",
                  "--allow-foreign-entries"])
    out = capsys.readouterr()
    assert "--allow-foreign-entries" not in out.err, out.err
    assert (d / ".agentflow-workspace").is_file()
    assert (d / "library" / "用户自己放的.pdf").read_bytes() == b"%PDF user\n"
