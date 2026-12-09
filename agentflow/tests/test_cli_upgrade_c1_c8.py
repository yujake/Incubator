# -*- coding: utf-8 -*-
"""CLI 大更新（`draft/145-CLI升级方案.md` C1–C8）的判据。

## 这一份守什么

升级的形状是"一个入口讲清干什么 / 在哪干 / 花多少钱 / 开不开 Lean，其余都是它的子模式；
老命令全部保留为别名"。形状本身不是读数，所以每一条都翻成一个能红的断言：

| 判据 | 它钉的是 | 改坏之后的样子 |
|---|---|---|
| C1 | `start --dry-run` 打印将要发生的一切，且一次模型都不调、一个字节都不写 | 预检先把工作区建出来、把钱花了 |
| C2 | 四条老命令的旗标与缺省逐字不变，且四条都落到同一个执行体 | 老脚本里有一条悄悄换了语义 |
| C3 | 缺参数是"人话 + 该给哪个旗标"，不是 argparse 原文 | 用户拿到 `the following arguments are required` |
| C4 | 显式 `--budget-usd` 落进 `budget.json`，且更大的旧寄存器不许静默压过它 | 传了 10 而闸门照旧按 0.5 卡 |
| C5 | `--lean auto` 在 unusable 时继续跑但结论记 unknown 且点名原因；`--lean off` 真的关 | `bool("off")` 为真 ⇒ 关不掉 |
| C6 | 包里一个语法错误报成"文件:行 + 错误"，不是栈 | 一次误伤把整条 CLI 打成 traceback |
| C7 | `--watch` 打印的 URL 可访问，且与 `--project` 同一个工作区 | 网页开在别的工作区上，看到的是别人的读数 |
| C8 | help 首屏能看出分组，且 `--extract-rounds` 不被重复印出 | 26 个子命令分两页才看全 |

## 为什么 C2 要咬着"同一个执行体"

C2 的字面要求是"行为与今天逐字一致"，而它容易退化成"四个函数各写一遍、谁漂了都没人
看得见"。所以除了断言旗标缺省，还断言四条命令真的都走进同一个 `cli._run_spec` ——
那是"旗标只在这一层归一"这句话唯一的机器读数。

## 负控

C6 的扫描器在一个人造包上先证明自己接得上（好文件不报、坏文件报在该报的行），
再让它扫真包；C8 的分组表由一条"并集等于全部子命令"的断言守着，漏登记不会静默消失。
"""
from __future__ import annotations

import io
import json
import os
import subprocess
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from urllib.request import urlopen

import pytest

from agentflow import cli

#: 仓库根（`agentflow/`）：子进程那条判据要把 `src` 接进 `PYTHONPATH`。
REPO = Path(__file__).resolve().parents[1]

#: 产物里的时间戳（固定值，让 C4 那一趟可复现）。
TS = "2026-10-22T00:00:00+08:00"


def _run(argv: list[str]) -> tuple[int, str, str]:
    """在进程内跑一次 CLI，返回 `(退出码, stdout, stderr)`。

    三路分开收：`--json` 那一档要求 stdout 可解析，所以"有没有人话混进 stdout"
    这件事必须是可断言的，而不是靠肉眼看输出。
    """
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            code = cli.main(argv)
        except SystemExit as exc:  # argparse: --help(0) / 用法错(2)
            code = int(exc.code or 0)
    return int(code or 0), out.getvalue(), err.getvalue()


def _fake_project_run(seen: dict):
    """`projects.run_project` 的替身：只记下 kwargs，返回一份 cmd_project 读得动的形状。"""

    def _run_project(root, **kwargs):
        seen.update(kwargs)
        seen["_root"] = str(root)
        return {"project": {"name": "project1", "mode": "cold", "reason": "替身",
                            "path": str(Path(root) / "project1")},
                "run": {"out_dir": "", "notes": [], "ingest": {}, "extraction": {}},
                "result": None}

    return _run_project


# ============================================================ C1 试运行
def test_c1_dry_run_prints_everything_and_calls_no_model(tmp_path: Path,
                                                         monkeypatch: pytest.MonkeyPatch) -> None:
    """C1：一次 `start --task … --project … --mode research --dry-run` 说清将要发生的一切。

    "不花钱、不写盘"要三条独立的证据：三个模型入口一个都没被调、目标项目文件夹没被建出来、
    `budget.json` 没被写。只断言输出里有一句"试运行"是不够的 —— 那句话与"真的没花"
    可以同时为假。
    """
    import agentflow.agent_loop as AL
    import agentflow.projects as PJ
    import agentflow.runflow as RF

    calls: list[str] = []

    def _refuse(where: str):
        def _inner(*_a, **_k):
            calls.append(where)
            raise AssertionError(f"试运行不许走到 {where}")
        return _inner

    monkeypatch.setattr(RF, "run_topic", _refuse("runflow.run_topic"))
    monkeypatch.setattr(PJ, "run_project", _refuse("projects.run_project"))
    monkeypatch.setattr(AL, "run_role", _refuse("agent_loop.run_role"))

    ws = tmp_path / "ws"
    code, out, err = _run(["start", "--task", "重建 Saxl 猜想论文的证明主线",
                           "--project", "p3-verify2", "--root", str(ws),
                           "--mode", "research", "--dry-run"])
    assert code == 0, (code, out, err)
    assert calls == [], calls
    for want in ("试运行", "工作区", "模型", "预算", "Lean", "会召唤"):
        assert want in out, f"预检里没有「{want}」这一格：\n{out}"
    assert not (ws / "projects" / "p3-verify2").exists(), "试运行把项目文件夹建出来了"
    assert not (ws / "budget.json").exists(), "试运行把预算寄存器写出来了"
    assert not ws.exists() or not list(ws.rglob("*")), f"试运行写了字节：{list(ws.rglob('*'))}"


def test_c1_dry_run_prints_the_cache_tier_but_writes_no_run_record(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """C1 的补充（2026-11-10 真机事故）：试运行照印档位，但 `runs/cache-active-*.json` 不落盘。

    改前：`start --root <全新空目录>` 先经 `cachectl.record_active_run` 写下
    `runs/cache-active-<会话号>.json`，再走到 `Store.init()`；守卫把刚写下的 `runs/`
    当外来条目 ⇒ 全新空目录永远 init 不了（真机实测两次 exit 1）。同一份 `runs/`
    也是"试运行一个字节都不写"那句横幅的反例。

    两半各要一条证据：`record_active_run` 一次都没被调（打桩后记调用），且目标目录
    一个条目都没有（`runs/` 也没建）。档位那一行仍然要在 stdout 里 —— 读数照印。
    """
    import agentflow.cachectl as CC

    calls: list[str] = []
    real = CC.record_active_run

    def _spy(**kwargs):
        calls.append(str(kwargs))
        return real(**kwargs)

    monkeypatch.setattr(CC, "record_active_run", _spy)
    ws = tmp_path / "brand-new"
    code, out, err = _run(["start", "--task", "t", "--root", str(ws),
                           "--mode", "topic", "--dry-run"])
    assert code == 0, (code, out, err)
    assert calls == [], f"试运行调了运行记录的写入口：{calls}"
    assert not ws.exists() or list(ws.rglob("*")) == [], f"试运行写了字节：{list(ws.rglob('*'))}"
    assert "缓存：" in out, f"试运行少了档位那一行：\n{out}"


def test_c1_the_dry_run_panel_renders_in_every_mode(tmp_path: Path,
                                                    monkeypatch: pytest.MonkeyPatch) -> None:
    """C1：五档都能把那份预检打出来（不只是 `--json` 那一档）。

    为什么单开一条：`--json` 在渲染面板之前就 `return` 了，所以它证明不了面板本身能不能
    走通。实测漏过一次 `NameError` 就藏在"只有面板才走到"的那一行里 —— 而 `--json` 那条
    判据当时是绿的。
    """
    import agentflow.runflow as RF

    def _refuse(*_a, **_k):
        raise AssertionError("试运行不许调模型")

    monkeypatch.setattr(RF, "run_topic", _refuse)
    for argv in (["--mode", "topic"], ["--mode", "project"], ["--mode", "cold"],
                 ["--mode", "research"], ["--mode", "role", "--role", "M"]):
        code, out, err = _run(["start", "--task", "t", "--root", str(tmp_path / "ws"),
                               *argv, "--dry-run"])
        assert code == 0, (argv, code, out, err)
        for want in ("试运行", "工作区", "模型", "预算", "Lean", "会召唤"):
            assert want in out, (argv, want, out)


def test_c1_dry_run_json_carries_exactly_the_documented_keys(tmp_path: Path) -> None:
    """C1：`--json` 的键集合是写进 docstring 的那一份（多一个少一个都算口径漂了）。"""
    code, out, err = _run(["start", "--task", "t", "--project", "p1",
                           "--root", str(tmp_path / "ws"), "--mode", "project",
                           "--dry-run", "--json"])
    assert code == 0, (code, out, err)
    doc = json.loads(out)
    assert set(doc) == set(cli.START_PLAN_KEYS), (set(doc) ^ set(cli.START_PLAN_KEYS))


# ============================================================ C2 老命令 = 别名
def test_c2_the_four_old_entries_all_land_on_one_executor(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """C2：`run` / `run-agent` / `project run` / `web` 都走进同一个执行体 `_run_spec`。

    为什么这一条与"旗标逐字不变"必须同时存在：只保旗标，四条路各写一遍照样能全绿，
    而"旗标只在这一层归一"就成了一句注释。
    """
    seen: list[str] = []
    monkeypatch.setattr(cli, "_run_spec",
                        lambda spec, args: (seen.append(spec.mode), 0)[1])
    # 四条都显式给 `--root`（2026-12-01，C100）：`_run` 是在进程内跑 `cli.main`，
    # 不给 `--root` 时缺省工作区 = 进程 cwd = 产品根 `agentflow/`，而 `run-agent` /
    # `run` / `web` 都会经 `_prepare_workspace_root` → `ensure_workspace` →
    # `adopt_landing` → `ensure_initialized` → `Store(cwd).init()` 在产品根上建出
    # `library/` + `work/`（同门口径见 `test_repo_root_gets_no_runtime_dirs.py`）。
    # 显式 `--root` 之后这四条仍在同一处归一（`_run_spec` 被替换掉，模式序列不变），
    # 而落点全在 `tmp_path` 下 —— 断言一个字没动。
    for argv in (["--root", str(tmp_path / "run"), "run", "--topic", "t"],
                 ["--root", str(tmp_path / "agent"), "run-agent", "M", "--task", "t"],
                 ["--root", str(tmp_path / "pj"), "project", "run", "--topic", "t"],
                 ["--root", str(tmp_path / "web"), "web"]):
        code, out, err = _run(argv)
        assert code == 0, (argv, code, out, err)
    assert seen == [cli.MODE_TOPIC, cli.MODE_ROLE, cli.MODE_PROJECT, cli.MODE_WEB], seen


def test_c2_the_old_flag_defaults_are_unchanged() -> None:
    """C2：四条老命令的旗标与缺省逐字不变（老脚本不许被这次升级改写）。"""
    parser = cli.build_parser()
    ns = parser.parse_args(["run", "--topic", "t"])
    assert ns.budget_usd == 1.0 and ns.max_calls == 3
    assert ns.out is None and ns.prompt_version == "v1"

    ns = parser.parse_args(["run-agent", "M", "--task", "t"])
    assert ns.rounds == 1 and ns.budget_usd is None and ns.max_steps == 30
    assert ns.resume is False and ns.json is False

    ns = parser.parse_args(["project", "run", "--topic", "t"])
    assert ns.budget_usd == 0.5 and ns.max_calls == 2 and ns.extract_rounds == 1

    ns = parser.parse_args(["web"])
    # 2026-11-01（业主「开网页怎么那么累」的 A 条）：`web` 的缺省端口从写死的 8788
    # 改成自动挑（None ⇒ 从 `cli.WEB_PORT_START` = 8700 起，被占就换下一个）。
    # 这不是"放宽老旗标"：老脚本要 8788 就显式写 `--port 8788`，下一行钉着它照旧解析成 8788。
    assert ns.port is None and ns.allow_writes is False and ns.no_settings_write is False
    assert parser.parse_args(["web", "--port", "8788"]).port == 8788


def test_c2_the_mode_default_budgets_agree_with_the_old_parsers() -> None:
    """缺省额度只剩一张表（`MODE_DEFAULT_BUDGET`），三条老命令与 `start` 都照它。

    为什么要有这一条：`--budget-usd` 的缺省原本是三个写在不同 parser 上的字面量
    （1.0 / 0.5 / None）。归一之后那张表是唯一真身，但 parser 上的 default 仍然是字面量
    —— 两边一旦漂了，"同一个概念三个旗标"就换个形状回来了，而没有任何一处会红。
    """
    parser = cli.build_parser()
    assert parser.parse_args(["run", "--topic", "t"]).budget_usd == \
        cli.MODE_DEFAULT_BUDGET[cli.MODE_TOPIC]
    assert parser.parse_args(["project", "run"]).budget_usd == \
        cli.MODE_DEFAULT_BUDGET[cli.MODE_PROJECT]
    assert parser.parse_args(["run-agent", "M", "--task", "t"]).budget_usd == \
        cli.MODE_DEFAULT_BUDGET[cli.MODE_ROLE]
    for mode, argv in ((cli.MODE_TOPIC, ["--mode", "topic"]),
                       (cli.MODE_PROJECT, ["--mode", "project"]),
                       (cli.MODE_ROLE, ["--mode", "research"])):
        spec, problem = cli._spec_of_start(parser.parse_args(["start", *argv, "--task", "t"]))
        assert not problem, problem
        assert spec is not None and spec.budget_usd == cli.MODE_DEFAULT_BUDGET[mode], \
            (mode, spec)


# ============================================================ C3 缺参数 = 人话
def test_c3_a_missing_task_is_a_sentence_not_an_argparse_paragraph(tmp_path: Path) -> None:
    """C3：`start` 什么都不给时给"人话"，并点名该给哪个旗标。"""
    code, out, err = _run(["start", "--root", str(tmp_path / "ws")])
    text = out + err
    assert code == 2, (code, text)
    assert "--task" in text, text
    assert "the following arguments are required" not in text, text
    assert "Traceback" not in text, text


def test_c3_research_mode_does_not_ask_for_a_role(tmp_path: Path) -> None:
    """C3：`--mode research` 时角色缺省 M（F2 那条位置参数的坑不再有人踩）。"""
    code, out, err = _run(["start", "--task", "t", "--root", str(tmp_path / "ws"),
                           "--mode", "research", "--dry-run"])
    assert code == 0, (code, out, err)
    assert "M" in out, out


def test_c3_role_mode_without_a_role_names_the_flag(tmp_path: Path) -> None:
    """C3：`--mode role` 少 `--role` 时报的是"该给 --role"。"""
    code, out, err = _run(["start", "--task", "t", "--root", str(tmp_path / "ws"),
                           "--mode", "role", "--dry-run"])
    text = out + err
    assert code == 2, (code, text)
    assert "--role" in text, text
    assert "the following arguments are required" not in text, text


# ============================================================ C4 预算落盘
def test_c4_an_explicit_budget_is_written_to_the_register(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """C4：传了 `--budget-usd 10` ⇒ 跑完 `budget.json.total_usd == 10`。"""
    monkeypatch.delenv("AGENTFLOW_MODEL_API_KEY", raising=False)
    ws = tmp_path / "ws"
    code, out, err = _run(["start", "--mode", "topic", "--task", "t",
                           "--root", str(ws), "--budget-usd", "10",
                           "--out", str(tmp_path / "out")])
    assert code == 2, (code, out, err)  # 没 key ⇒ 研究启动失败，但预算那一格照样落盘
    reg = json.loads((ws / "budget.json").read_text(encoding="utf-8"))
    assert reg["total_usd"] == 10.0, reg


def test_c4_a_bigger_register_never_swallows_the_flag(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """C4：寄存器里是 0.5 而命令行给 10 ⇒ 不许被静默压掉，且读数点名 0.5 → 10。

    改前的现场：`budget.json` 里留着 0.5，`--budget-usd 10` 被 `limit_usd` 的
    "寄存器优先"吃掉，于是用户以为给了 10、闸门照旧按 0.5 停 —— 而输出里一个字都没提。

    前置必须是"已经初始化过的工作区 + 一份旧寄存器"：`budget.json` 落在一个还不算
    工作区的文件夹里时，`Store.init()` 的外来条目守卫会先拒掉整个目录（那条守卫是
    另一件事，不该被这条判据顺手测到）。
    """
    from agentflow import budget as B
    from agentflow.store import Store

    monkeypatch.delenv("AGENTFLOW_MODEL_API_KEY", raising=False)
    ws = tmp_path / "ws"
    Store(ws).init()
    B.write_initial(ws, 0.5, by="old-run", note="上一趟留下的")

    code, out, err = _run(["start", "--mode", "topic", "--task", "t",
                           "--root", str(ws), "--budget-usd", "10",
                           "--out", str(tmp_path / "out")])
    assert code == 2, (code, out, err)
    reg = json.loads((ws / "budget.json").read_text(encoding="utf-8"))
    assert reg["total_usd"] == 10.0, reg
    assert B.limit_usd(ws) == 10.0, "闸门读到的上限必须就是命令行给的那一个"
    assert "0.5" in out and "10" in out and "→" in out, out
    assert len(reg["added"]) == 2, "追加史不许被覆盖式写入抹掉"


# ============================================================ C5 Lean 三档
def test_c5_lean_off_really_turns_it_off(tmp_path: Path,
                                         monkeypatch: pytest.MonkeyPatch) -> None:
    """C5：`--lean off` 必须真的关（`bool("off")` 为真 ⇒ 改前它会打开检查器）。"""
    import agentflow.projects as PJ

    seen: dict = {}
    monkeypatch.setattr(cli, "_lean_first_screen", lambda root, stream=None: {})
    monkeypatch.setattr(PJ, "run_project", _fake_project_run(seen))
    monkeypatch.setenv("AGENTFLOW_LEAN_ENABLED", "1")  # 前置：寄存器说"开着"

    code, out, err = _run(["--root", str(tmp_path / "ws"), "project", "run",
                           "--topic", "t", "--lean", "off"])
    assert code == 0, (code, out, err)
    assert seen.get("lean") is False, seen
    assert os.environ.get("AGENTFLOW_LEAN_ENABLED") == "1", \
        "跑完必须把注入过的环境变量还原（否则这一趟的开关漏到下一趟）"


def test_c5_lean_auto_keeps_running_and_names_why_formal_is_unknown(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """C5：`--lean auto` + 自检 unusable ⇒ 照常跑，但形式化结论 unknown 且点名原因。"""
    import agentflow.leantoolchain as LT
    import agentflow.projects as PJ

    seen: dict = {}
    monkeypatch.setattr(PJ, "run_project", _fake_project_run(seen))
    monkeypatch.setattr(LT, "selfcheck", lambda **_k: {
        "checked": True, "state": "unusable", "ok": False,
        "problems": ["反控没失败：假命题 1 = 2 被接受"],
        "enabled": True, "enabled_source": "env", "source": "env",
        "lean_path": "fake-lean", "version": "4.7.0", "expected_version": "4.7.0",
        "version_ok": True, "sha256": "", "positive": {}, "negative": {},
    })
    LT.reset_reading_cache()

    code, out, err = _run(["--root", str(tmp_path / "ws"), "project", "run",
                           "--topic", "t", "--lean", "auto"])
    assert code == 0, (code, out, err)
    text = out + err
    assert "unknown" in text, text
    assert "反控没失败" in text, text
    assert seen.get("lean") is False, seen


#: 「形式化那一档」那一行里认得出三态的写法（`Mathlib（第 ⑤ 步，图论）：unknown；…`）。
_FORMAL_STATES: tuple[str, ...] = ("verified", "failed", "unknown")


def _formal_reading_problem(line: str) -> str:
    """「形式化那一档」那一行的读数合不合格（空串 = 合格，非空 = 问题描述）。

    纯函数，这样正控（真输出）与反负控（喂三行改造过的文本）走同一份判据：
    只有一条路能得出"合格"，避免"断言写得宽、看起来一直在跑"。

    两档（`cli.py::_lean_first_screen` 的三态纪律：没查不许长得像查过了）：
      ① 说了「未查（首屏不跑自检…」⇒ 必须写 `unknown`，且不许同时下 `verified` / `failed`；
      ② 没说"未查" ⇒ 必须给出三态之一（不许空白，也不许写成一句模糊话）。
    """
    claims = [state for state in ("verified", "failed") if f"：{state}" in line]
    if "未查（首屏不跑自检" in line:
        if "unknown" not in line:
            return f"这一格说没查、却不写 unknown ⇒ 读数与理由自相矛盾：{line!r}"
        if claims:
            return (f"这一格说「未查（首屏不跑自检…」却下了 {claims} ⇒ "
                    f"在没查的前提下报形式化结论：{line!r}")
        return ""
    if not any(f"：{state}" in line for state in _FORMAL_STATES):
        return (f"这一格既没说「未查（首屏不跑自检…」、也没给出三态之一 ⇒ "
                f"它是空白或模糊话：{line!r}")
    return ""


def test_c5_lean_auto_turns_it_on_when_the_selfcheck_is_usable(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """C5 的反向：自检 usable ⇒ `--lean auto` 真的把它打开，且首屏不谎报形式化结论。

    没有这一条，`auto` 可以"永远关着"而 C5 的正控照样全绿 —— 那正是"关不掉的开关"
    换个方向回来的形态。

    ## 为什么这一格只看「形式化那一行」（2026-10-25 收窄，不是放宽）

    改前这里是 `assert "unknown" not in (out + err)`。那条断言收得比它的本意宽太多：
    首屏还有别的格子会如实写 `unknown`（首屏自检那几行、依赖图读数、缓存新鲜度那行里
    的"不确定"），于是判据红了、而红的不是它要找的那一件事 —— 实测那批之后它在
    所有机器上恒红，红的理由恰恰是 Mathlib 那一格本来就该写"未查"。

    它真正要守的是三态纪律在这一格上的落地（`cli.py::_lean_first_screen` 的 docstring
    逐字写着"没查不许长得像查过了"），于是收窄成 `_formal_reading_problem` 里那两档：
      ① 首屏不跑自检（今天的设计）⇒ Mathlib 那一格必须写 `unknown`，并且点名理由
         （`未查（首屏不跑自检…`）—— 只写 unknown 不说为什么，与"查了、没过"同形；
      ② 那一格若真给了读数（跑过自检的机器，或将来改成首屏也跑）⇒ 必须是三态之一，
         且不许在同一格里既说"未查"又下 `verified` / `failed`。
    收了之后判据没有变松：那一份纯函数的四个反负控在
    `test_c5_the_formal_reading_check_itself_has_teeth` 里（喂改造过的行必红）。

    定位不到那一行 ⇒ 判据失效（红），不是通过 —— 判据本身进空集与"没问题"必须分得开。
    """
    import agentflow.leantoolchain as LT
    import agentflow.projects as PJ

    seen: dict = {}
    monkeypatch.setattr(PJ, "run_project", _fake_project_run(seen))
    monkeypatch.setattr(LT, "selfcheck", lambda **_k: {
        "checked": True, "state": "usable", "ok": True, "problems": [],
        "enabled": True, "enabled_source": "env", "source": "env",
        "lean_path": "lean", "version": "4.7.0", "expected_version": "4.7.0",
        "version_ok": True, "sha256": "deadbeef", "positive": {}, "negative": {},
    })
    LT.reset_reading_cache()

    code, out, err = _run(["--root", str(tmp_path / "ws"), "project", "run",
                           "--topic", "t", "--lean", "auto"])
    assert code == 0, (code, out, err)
    # C5 反向方向的硬读数：这一趟的 Lean 真的被打开了（不是"显示了什么字"）。
    assert seen.get("lean") is True, seen

    text = out + err
    # 「形式化那一档」= 首屏里 Mathlib（第 ⑤ 步）那一行。定位词带 `Mathlib`：
    # `自检：未查（…第 ⑤ 步…）` 那一行也含"第 ⑤ 步"，只认步号会捞到两行。
    rows = [ln for ln in text.splitlines() if "Mathlib（第 ⑤ 步" in ln]
    assert len(rows) == 1, (
        "首屏里定位不到唯一那一行「Mathlib（第 ⑤ 步…」⇒ 这条判据失效了"
        "（没查成，不是通过）。含 Mathlib 的行："
        + repr([ln for ln in text.splitlines() if "Mathlib" in ln]))
    problem = _formal_reading_problem(rows[0])
    assert problem == "", problem


def test_c5_the_formal_reading_check_itself_has_teeth() -> None:
    """反负控：收窄后的那份纯判据真的会红（证明"收窄"没把它变成永远绿的一行）。

    四跳：今天那条真读数 ⇒ 过；三种改坏的形态 ⇒ 各红一次。
    """
    real = ("  · Mathlib（第 ⑤ 步，图论）：unknown；工程根=（空）；版本=（空）；"
            "理由：未查（首屏不跑自检：第 ⑤ 步要真编译一次 Mathlib，本机实测 11.3 秒）")
    assert _formal_reading_problem(real) == "", _formal_reading_problem(real)
    # ① 说没查，却下了结论
    assert _formal_reading_problem(real.replace("：unknown", "：verified")), "没查却报 verified 放过了"
    # ② 说没查，但没写 unknown
    assert _formal_reading_problem(real.replace("：unknown", "：")), "没查又没写 unknown 放过了"
    # ③ 既没"未查"、也没有三态（空白 / 模糊话）
    assert _formal_reading_problem("  · Mathlib（第 ⑤ 步，图论）：还没看"), "空白/模糊话放过了"
    # ④ 反过来：有真读数（三态齐全）⇒ 过（证明它不只会红）
    assert _formal_reading_problem("  · Mathlib（第 ⑤ 步，图论）：verified；工程根=Z:/m") == ""


# ============================================================ C6 启动自检
def test_c6_a_syntax_error_is_reported_as_file_and_line(tmp_path: Path) -> None:
    """C6：包里一个语法错误报成"文件:行 + 错误"。先在人造包上证明扫描器接得上。"""
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    (pkg / "good.py").write_text("x = 1\n", encoding="utf-8")
    (pkg / "broken.py").write_text("def f(:\n    return 1\n", encoding="utf-8")

    rep = cli.selfcheck_package(pkg)
    assert rep["checked"] is True, rep
    assert rep["files"] == 2, rep
    assert len(rep["problems"]) == 1, rep["problems"]
    got = rep["problems"][0]
    assert str(got["file"]).endswith("broken.py"), got
    assert got["line"] == 1, got
    text = cli.format_selfcheck(rep)
    assert "broken.py:1" in text, text
    assert "Traceback" not in text, text


def test_c6_the_entry_point_turns_a_broken_module_into_one_sentence(monkeypatch) -> None:
    """C6：`main()` 捕到 SyntaxError/ImportError ⇒ 一句"文件:行 + 错误"，退出码 2。"""

    def _boom(_args):
        raise SyntaxError("invalid syntax", ("src/agentflow/broken.py", 42, 7, "def f(:\n"))

    monkeypatch.setattr(cli, "cmd_status", _boom)
    code, out, err = _run(["status"])
    text = out + err
    assert code == 2, (code, text)
    assert "broken.py:42" in text, text
    assert "Traceback" not in text, text


def test_c6_doctor_selfcheck_scans_the_real_package() -> None:
    """C6：`doctor --selfcheck` 做显式全扫（真包上 0 个问题 ⇒ 退出码 0）。"""
    code, out, err = _run(["doctor", "--selfcheck"])
    assert code == 0, (code, out, err)
    assert "自检" in out, out
    assert "Traceback" not in (out + err), out + err


# ============================================================ C7 watch
def test_c7_watch_prints_a_reachable_url_on_the_same_workspace(tmp_path: Path) -> None:
    """C7：`start --watch` 打印的 URL 可访问，且与 `--project` 指向同一工作区。

    这一条必须起子进程：`--watch` 的语义就是"服务一直开着"，所以"URL 当时真的通"
    只能在一个活着的进程上量 —— 在同一个进程里起完再关掉，量到的就只是"能绑定"。
    """
    ws = tmp_path / "ws"
    project = ws / "projects" / "p1"
    (project / "data").mkdir(parents=True)
    (project / "data" / "counters.json").write_text("{}\n", encoding="utf-8")

    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO / "src") + os.pathsep + env.get("PYTHONPATH", "")
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    env.pop("AGENTFLOW_MODEL_API_KEY", None)

    proc = subprocess.Popen(
        [sys.executable, "-m", "agentflow.cli", "start", "--watch",
         "--project", "p1", "--root", str(ws), "--port", "0", "--json"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        encoding="utf-8", errors="replace", env=env,
    )
    try:
        line = proc.stdout.readline()
        assert line.strip(), "`start --watch` 没有打印 URL 那一行"
        doc = json.loads(line)
        assert set(("url", "root", "sid", "round")) <= set(doc), doc
        assert Path(doc["root"]).resolve() == project.resolve(), doc["root"]
        with urlopen(doc["url"], timeout=10) as resp:
            assert resp.status == 200, resp.status
            resp.read(64)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:  # pragma: no cover - 收尾兜底
            proc.kill()
            proc.wait(timeout=5)


# ============================================================ C8 分组 help
def test_c8_the_first_screen_is_grouped_and_lists_every_subcommand() -> None:
    """C8：help 首屏看得出四个入口组，且 28 个旧名一个都没漏（只是收进了那一段说明）。

    2026-10-24（业主批的 A–E，"往 F 的形状靠"）：首屏从"四组标题 + 28 行"改成"四个动词
    入口 + 一段『旧名仍可用』"。判据的意图一个字都没变 —— 仍然是"首屏能看出分层，且没有
    任何一个子命令静默消失"；变的是"哪些名字出现在哪里"：组名出现在组那一行，旧名出现在
    那一段说明里（两者都在同一屏上，`out` 里逐字找得到）。
    """
    code, out, err = _run(["--help"])
    assert code == 0, (code, out, err)
    for group in cli.GROUP_NAMES:
        assert group in out, f"help 首屏没有「{group}」这一组：\n{out}"
    assert "旧名仍可用" in out, out

    parser = cli.build_parser()
    subs = [a for a in parser._actions if getattr(a, "choices", None)]
    assert len(subs) == 1, "必须保留唯一一个 subparsers action（三处判据靠它取 choices）"
    names = set(subs[0].choices)
    # 2026-10-23：26 -> 27（新增 `cache` 那一组：两档提示词缓存的状态与预热）。
    # 2026-10-24：27 -> 28（新增 `stats` 那一组：统计量，今天只有 `errors` 一档；
    # 实现全在 `errorstats`，它是只读测试工具，不写库不写盘）。
    # 2026-10-24 第二轮：28 个旧名一个都没删、一个都没加 —— 这一轮只加了四个入口组
    # （incubate / inspect / run / serve），它们不走 `choices`（见 `canonical_argv`），
    # 所以这个数字仍然是 28，而它现在同时是"旧名一个都没丢"的读数。
    # 2026-10-27：28 -> 29（新增 `interject`：给主控 M 插一句话 —— 这条通道此前只有
    # `agent_loop.send_interjection` 这个 Python API，使用侧等于没有入口）。
    # 2026-12-09：29 -> 30（新增 `reconcile-orphans`：收「进程没了、行还 running」的孤儿行；
    # 实现在 `stopctl.reconcile_dead_rows`，登记在 `COMMAND_GROUPS` 的 run 组）。
    assert len(names) == 30, sorted(names)
    for name in names:
        assert name in out, f"help 里没有 {name}"

    # 分层表覆盖的旧名必须逐字等于 choices 的并集（一个不漏、一个不多、不重复）。
    covered = [old for old, _path in cli.command_paths()]
    assert set(covered) == names, set(covered) ^ names
    assert len(covered) == len(set(covered)), "分层表里有重复登记的旧名"


def test_c8_extract_rounds_is_not_printed_twice() -> None:
    """C8：`project --help` 里 `--extract-rounds` 仍只被印出那几次（回归钉）。

    改前实测是三次：usage 行、选项行、以及选项说明里那句"所以 7 本书要 --extract-rounds 7"。
    加上 `ArgumentDefaultsHelpFormatter` 那一类东西会让它变成四次（默认值再印一遍），
    而那个形态正是 `draft/145` 的 F7 记下的坑。
    """
    code, out, err = _run(["project", "--help"])
    assert code == 0, (code, out, err)
    assert out.count("--extract-rounds") == 3, out.count("--extract-rounds")
    assert cli.build_parser().parse_args(["project", "run"]).extract_rounds == 1
