# -*- coding: utf-8 -*-
"""用户路径冒烟：README §0「先跑通」里那几条命令必须真的能跑，且读数与文档一致。

为什么单开一个文件：这一组判据问的不是"某个函数对不对"，而是第一次拿到这套东西的人
照文档敲下去会不会卡住。实测撞到过的形态包括：文档写 `--role` 而参数其实是位置参数、
`run-a` 在没有 provider 时静默什么都不做、`demo` 的非零退出码被当成"跑过了"。
每一条都只跑离线的那部分（要 key / 要网的路径在 §0 的"真活"那两条里，见
`agentflow/tests/test_cli_run.py` 与 `agentflow/tests/test_projects.py`）。
"""
from __future__ import annotations

import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import pytest

from agentflow import cli

#: 仓库根（`agentflow/`）。README 的落点按「仓库根优先 / 本目录兜底」解析（见 `_readme_path`）。
REPO = Path(__file__).resolve().parents[1]
# 2026-10-18（业主）：README 挪到仓库根（`D:\Incubator/README.md`）。
# 判据跟着改锚点：优先读仓库根，读不到再退回本目录（两种布局都判得动）。
def _readme_path() -> Path:
    root = REPO.parent / "README.md"
    return root if root.exists() else (REPO / "README.md")


def _run(argv: list[str]) -> tuple[int, str]:
    """在进程内跑一次 CLI，返回 `(退出码, stdout+stderr)`。

    进程内而不是起子进程：判据要的是"这条命令的退出码与输出"，而子进程会把它变成
    "解释器 + 参数拼接"的复合体（真机里 `--role` 那个坑就是这么被掩盖的）。

    两个细节都是踩过的：
    - argparse 的 `--help` 与用法错是靠 `SystemExit` 退出的 ⇒ 必须接住它，
      否则判据会以 pytest 的内部错误形式失败，而不是得到那条命令的退出码；
    - "没查成"那类说明是打到 stderr 的 ⇒ 两路都要收，否则"退出码 2 但一句话都没有"
      看起来也像通过。
    """
    buf, err = io.StringIO(), io.StringIO()
    code = 0
    with redirect_stdout(buf), redirect_stderr(err):
        try:
            code = cli.main(argv)
        except SystemExit as exc:  # argparse: --help(0) / 用法错(2)
            code = int(exc.code or 0)
    return int(code or 0), buf.getvalue() + err.getvalue()


def test_help_lists_the_subcommands_the_readme_talks_about(tmp_path: Path):
    """`--help` 必须能跑，且 README 点名的那几个子命令都在里面。"""
    code, out = _run(["--help"])
    assert code == 0, out[-400:]
    for name in ("demo", "tools", "status", "verify", "project", "run-agent", "run-a"):
        assert name in out, f"--help 里没有 {name}"


def test_the_offline_demo_is_gone_and_says_so(tmp_path: Path):
    """README 里那条"离线演示"已经彻底退场：敲 `agentflow demo` ⇒ 退出码 2 + 逐字说明。

    沿革：A4（2026-11-20）退场的是命令行那一层，演示本体 `demo.run_demo` 当时还留在库里，
    所以这条判据当时直接调库入口、断言 `演示成功`。2026-11-22 业主裁定 DEMORETIRE：
    `agentflow/demo/`（模块 + 产物 + 夹具）整条线退场 ⇒ 库入口也不存在了。这一条因此
    翻面成行为断言：命令仍在 parser 里（不让调用方只看到 `invalid choice`），
    但它必须说清"已彻底移除"并给替代路径，退出码 2（没查成，不是"跑过了没问题"）。

    反真空：只断言"退出码 2"会让一个把提示打空的实现照样绿 ⇒ 文案里点名
    "已彻底移除"、替代命令（`agentflow doctor`）与"退出码 2"三样都要在。
    """
    code, out = _run(["demo"])
    assert code == 2, out[-800:]
    assert "[demo]" in out, out[-800:]
    assert "已彻底移除" in out, out[-800:]
    assert "agentflow doctor" in out, out[-800:]
    assert "退出码 2" in out, out[-800:]
    # 旧提示里那条"库入口一行命令"不许再出现（`run_demo` 已经不存在）。
    assert "run_demo" not in out, out[-800:]
    # 退场层一行都不碰盘：tmp_path 仍然是空的。
    assert list(tmp_path.rglob("*")) == [], sorted(p.name for p in tmp_path.rglob("*"))


def test_status_and_tools_work_on_a_fresh_workspace(tmp_path: Path):
    """`init` → `status` → `tools --role H`：空工作区上的读数必须齐全、不报错。

    `tools --role H` 还钉住那条权限面：只读角色看不到写工具（README §0 说它是设计）。
    """
    root = str(tmp_path / "ws")
    assert _run(["--root", root, "init"])[0] == 0
    code, out = _run(["--root", root, "status"])
    assert code == 0, out[-400:]
    assert "literature" in out and "tasks" in out, out[-400:]
    code, out = _run(["--root", root, "tools", "--role", "H"])
    assert code == 0, out[-400:]
    assert "verify." in out, out[-400:]
    assert "fs.write" not in out and "table.create" not in out, "只读角色的面里出现了写工具"


def test_project_plan_says_what_it_would_do_without_writing(tmp_path: Path):
    """`project plan` 必须零写入：它是"先看看会怎么跑"的那条命令。"""
    projects = tmp_path / "projects"
    code, out = _run(["--root", str(tmp_path / "ws"), "project", "plan",
                      "--name", "probe", "--projects-dir", str(projects)])
    assert code == 0, out[-600:]
    assert "不写任何字节" in out, out[-400:]
    assert not projects.exists(), "plan 不该建任何东西"


def test_an_offline_a_run_registers_candidates_without_network(tmp_path: Path):
    """离线跑一轮 A（`--provider fixture`）：README §0 的"只想验证链路"那条路。

    改前红（Q16 落地后）：`got["registered"] > 0` 实得 0、`got["duplicated"] > 0` 实得 0 ——
    `run_once` 走 `admission_plan(require_judged=True)`，自动链路一条都不入库，
    重复候选也就轮不到判重那一支。定性：判据过时。裁定出处（业主 2026-10-26 Q16）：
    「如果 A 没全读过（数没全更新为入库和拒收），禁止提交待新增列表入库」。

    改后仍守原来那件事（这条命令真的能跑、且链路真的动了）：
    ① 退出码 0、请求被处理、队列清空（R1 原是 `queue_pending == 0`）；
    ② 入库 0 条是 Q16 之后的正确读数（这条断言同时是 Q16 的回退判据：
       自动链路哪天又开始自己入库，这一条会当场红）；
    ③ "查到了几条、几条待裁"落在委托报告上（业主第 3 条口径：报告是交付物）——
       `待裁（N 条）` 与 `已入库（0 篇）` 两块都要在，N ≥ 1；
    ④ 判重不再发生在自动链路上，但那条同名同 DOI 的重复候选不许被静默丢掉：
       它在待裁列表里占两行（两个槽位）。

    JSON 那一侧能读的只有 `registered=0` / `outcome=no_results`：`schema` 的
    `SEARCH_OUTCOMES` 里没有"找到了但待裁"这一档（禁改区契约），而 `ARunResult`
    没有把待裁条数摆出来（已登记为读数缺口，不属本文件可改范围）。所以这条判据
    去读报告 —— 那是"待裁 N 条"今天的唯一落点。
    """
    import re

    root = tmp_path / "ws"
    assert _run(["--root", str(root), "init"])[0] == 0
    # 离线夹具由本判据自己造（2026-11-22 DEMORETIRE）：改前它是从仓库里
    # `agentflow/demo/fixtures/candidates.json` 拷过来的；demo 退场之后那份素材没了，
    # 而"用户按 `--provider fixture` 跑通"这条用户路径仍然要测 ⇒ 夹具换成本地生成，
    # 落点也换成产品现在读的位置 `<工作区>/fixtures/candidates.json`（不再有 `demo/` 段）。
    fixtures = root / "fixtures"
    fixtures.mkdir(parents=True)
    fixtures.joinpath("candidates.json").write_text(json.dumps({"candidates": [
        # 两条同名同 DOI：判重把这一对留在待裁列表里（各占一个槽位），不许静默合并
        {"title": "Commutativity in abelian groups", "year": 1930,
         "doi": "10.1000/demo.abelian", "authors": ["A. Author"],
         "venue": "Test Journal", "type_code": "J", "summary": "离线冒烟用的候选（一）。",
         "pdf_url": "https://example.invalid/demo.pdf", "landing_url": None,
         "language": "en", "provider": "fixture"},
        {"title": "Commutativity in abelian groups", "year": 1930,
         "doi": "10.1000/demo.abelian", "authors": ["A. Author"],
         "venue": "Test Journal", "type_code": "J", "summary": "离线冒烟用的候选（二）。",
         "pdf_url": "https://example.invalid/demo.pdf", "landing_url": None,
         "language": "en", "provider": "fixture"},
        {"title": "Foundations of group theory", "year": 1925,
         "doi": "10.1000/demo.group", "authors": ["A. Author"],
         "venue": "Test Journal", "type_code": "J", "summary": "离线冒烟用的候选（三）。",
         "pdf_url": "https://example.invalid/demo.pdf", "landing_url": None,
         "language": "en", "provider": "fixture"},
    ]}, ensure_ascii=False, indent=2), encoding="utf-8")
    assert _run(["--root", str(root), "submit", "--topic", "abelian group",
                 "--mode", "topical"])[0] == 0
    code, out = _run(["--root", str(root), "run-a", "--provider", "fixture"])
    assert code == 0, out[-800:]
    got = json.loads(out[out.index("{"):])
    assert got["processed"] >= 1, got
    assert got["queue_pending"] == 0, got
    # ② Q16：自动链路一条都不入库
    assert got["registered"] == 0, got

    # ③④ 委托报告：已入库 0 篇、待裁 N 条，重复候选还在列表里
    from agentflow import litstage as _LS
    from agentflow.store import Store as _Store
    report = _LS.report_path(_Store(root), got["request_id"])
    assert report.exists(), f"没有委托报告：{report}（业主第 3 条：报告是交付物）"
    text = report.read_text(encoding="utf-8")
    assert "## 已入库（0 篇）" in text, text
    assert "## 待裁（" in text, text
    pending_n = int(re.search(r"盘点：pending=(\d+)", text).group(1))
    assert pending_n >= 1, text
    assert text.count("还停在 pending") == pending_n, "待裁那一块必须逐条点名"
    # fixture 里故意有两条同名同 DOI 的候选（判重把这一对留在这里，不许静默合并掉）
    assert text.count("《Commutativity in abelian groups》") == 2, text


def test_run_agent_without_a_key_says_so_and_exits_2(tmp_path: Path, monkeypatch):
    """没 key 时 `run-agent` 必须退出码 2 + 一行人话（不是 traceback，也不是 0）。

    这是 README §0 那张对照表的第一行；它也是三态纪律在用户路径上的体现：
    "没查成"不许被读成"跑过了没问题"。
    """
    monkeypatch.delenv("AGENTFLOW_MODEL_API_KEY", raising=False)
    code, out = _run(["--root", str(tmp_path / "ws"), "run-agent", "M",
                      "--task", "probe", "--max-steps", "1"])
    assert code == 2, (code, out[-400:])
    assert "没有接模型" in out, out[-400:]


def test_the_readme_subcommand_count_matches_the_live_parser():
    """README 里写的"21 个子命令"必须等于 `build_parser()` 当次给出的子命令数（`draft/36` T-4）。

    为什么值得一条判据：这是最容易漂的一类手抄数字（加一个子命令就变），
    而它此前没有任何判据 —— 只有"README 点名的几个子命令都在 `--help` 里"那一条
    （那只保证"没写错名字"，不保证"数字没错"）。老实说：这个数字今天是对的，
    加判据是为了让它以后也一直对。
    """
    import re

    from agentflow.cli import build_parser

    parser = build_parser()
    sub = next((a for a in parser._actions if getattr(a, "choices", None)), None)
    assert sub is not None, "夹具前提变了：`build_parser()` 里找不到子命令那个 action"
    live = len(sub.choices)

    text = _readme_path().read_text(encoding="utf-8")
    found = [int(n) for n in re.findall(r"(\d+)\s*(?:个子命令|subcommands)", text)]
    assert found, "README 里没有『N 个子命令 / N subcommands』这个读数了 —— 要么删干净、要么改这条判据"
    wrong = [n for n in found if n != live]
    assert not wrong, (
        f"README 写了 {wrong} 个子命令，`build_parser()` 当次给出 {live} 个"
        f"（README 里的读数：{found}）")


def test_the_readme_does_not_document_a_flag_that_does_not_exist():
    """反向判据（真机撞到过）：README 里那几条 `run-agent` 命令用到的开关，必须真的存在。

    `draft/35` 曾把角色写成 `--role`（其实是位置参数）—— 照它敲会得到
    `unrecognized arguments: --role`。判据只取以 `run-agent` 开头的那几行里的
    `--xxx`（不牵连别的子命令的开关：`§0` 里同一段还有 `project run --books` 之类）。
    """
    text = _readme_path().read_text(encoding="utf-8")
    # 2026-10-18：README 改成 Moonshine 骨架后不再有 `## 0. 先跑通`；
    # 锚点改成语义等价的那一节（首次运行里的 run-agent 示例），判据意图不变。
    start = text.index("### 4. Start a research run")
    nxt = text.find("\n### ", start + 5)
    text = text[start:nxt if nxt > 0 else len(text)]
    flags: set[str] = set()
    # 2026-10-18：示例用反斜杠续行，`--task` 不在含 `run-agent` 的那一行上。
    # 所以扫整段；`lines` 仍只用来确认"确实有 run-agent 示例"。
    lines = [ln for ln in text.splitlines() if "run-agent" in ln]
    scan_lines = text.splitlines()
    assert lines, "夹具前提：首次运行那一节里应当有 run-agent 的示例命令"
    for ln in scan_lines:
        for token in ln.replace("`", " ").split():
            if token.startswith("--") and len(token) > 3:
                flags.add(token.strip("，。、）（:："))
    assert "--task" in flags, f"夹具前提：示例里应当有 --task（实际 {sorted(flags)}）"
    code, help_out = _run(["run-agent", "--help"])
    assert code == 0, help_out[-300:]
    for flag in sorted(flags):
        assert flag in help_out, f"README 的 run-agent 示例里写了 {flag}，但 `run-agent --help` 里没有它"
    # 位置参数那一课也钉住：README 的示例必须是 `run-agent M --task …` 形态
    assert any("run-agent M " in ln for ln in lines), lines


def test_drop_reasons_are_summarized_instead_of_repeated(tmp_path: Path):
    """剔除原因要聚合成一行：真跑实测 8 条原因全是同一个码，逐条打就是 8 行一样的字。

    这条判据钉两件事：① 同一个原因只出现一次、带计数；② `top` 之外的原因不许被丢掉
    （折算成"另有 N 类"）—— 一个会静默丢信息的摘要，比不摘要更坏。
    """
    assert cli._summarize_drop_reasons([]) == ""
    assert cli._summarize_drop_reasons(None) == ""
    assert cli._summarize_drop_reasons(["quote_not_found"] * 8) == "quote_not_found × 8"
    got = cli._summarize_drop_reasons(["b", "a", "b", "c", "d", "e"], top=2)
    assert got.startswith("b × 2、a × 1"), got
    assert "另有 3 类原因" in got, got
    # 空白原因不许变成空字符串段落（那会让"有原因"与"没原因"看起来一样）
    assert cli._summarize_drop_reasons(["  "]) == "(空原因) × 1"


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(pytest.main([__file__, "-q"]))
