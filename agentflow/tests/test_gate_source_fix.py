# -*- coding: utf-8 -*-
"""GATE-SOURCE-FIX 路的判据（`draft/197` §十四 ①②）：门的数据来源必须指对目录。

## 现场（`draft/197` §十四，2026-11-22 17:0x 取证）

| # | 真身 | 改前 | 后果 |
|---|---|---|---|
| ① | `cli.cmd_closing` 的缺省报告路径 | `out/review/REPORT.md`（退役目录） | M 按新教法写到 `out/report/REPORT.md`，而 `report_shape` 永远报"报告没写"（门读错地方） |
| ② | `agent_loop.closing_gate_requirement` 的验收表探测 | `out/paper/ACCEPTANCE-TARGETS.json`（退役目录） | 新落点 `out/package/ACCEPTANCE-TARGETS.json` 永远不被认 ⇒ "要不要跑收工门"的 required 判定被静默放松 |

## 判据（先红后绿 + 反真空）

- a：新布局工作区（只有 `out/report/REPORT.md`）里，`agentflow closing` 不给 `--report`
  ⇒ `report_shape` 通过（改前：拦住 + `report_not_written`，因为门去读 `out/review/`）。
- a'：显式给退役布局 `out/review/...` ⇒ 受控拒绝（退出码 2）且说"旧布局不再支持"，
  门不跑 —— 不许静默改指新路径、也不许照旧去读退役目录。
- b：`out/package/ACCEPTANCE-TARGETS.json` 在盘上 ⇒ `acceptance_checks=True` 且
  `required=True`（改前：两个都是 False）。
- b'：只有 `out/paper/ACCEPTANCE-TARGETS.json` ⇒ 按"未写"读（`acceptance_checks=False`、
  `required=False`），但读数里必须点名"旧目录"（不许静默当作从来没有表）。
- d（反真空）：把 ① 的缺省路径常量改回 `out/review/`、把 ② 的落点真身改回 `out/paper/`
  ⇒ a / b 各自必红 —— 证明它们测的是那一行判据，不是恒绿。
"""
from __future__ import annotations

import inspect
import json
from pathlib import Path
from types import SimpleNamespace

from agentflow import agent_loop as AL
from agentflow import cli
from agentflow import closing as CL
from agentflow.store import Store

REPORT = """\
# 交付说明

## 一、任务与范围
读数：1 项。
## 二、逐条读数
读数：P1 成立。
## 三、定理与引理清单
读数：statements 1 行。
"""


def _ws(root: Path, *, report_new: bool = False, report_old: bool = False,
        package_checks: bool = False, paper_checks: bool = False) -> Path:
    """最小工作区（只造这几条判据要看的盘上事实）。"""
    (root / "data").mkdir(parents=True, exist_ok=True)
    if report_new:
        (root / "out" / "report").mkdir(parents=True, exist_ok=True)
        (root / "out" / "report" / "REPORT.md").write_text(REPORT, encoding="utf-8")
    if report_old:
        (root / "out" / "review").mkdir(parents=True, exist_ok=True)
        (root / "out" / "review" / "REPORT.md").write_text(REPORT, encoding="utf-8")
    if package_checks:
        (root / "out" / "package").mkdir(parents=True, exist_ok=True)
        (root / "out" / "package" / "ACCEPTANCE-TARGETS.json").write_text(
            json.dumps({"checks": [{"id": "P1", "kind": "document_rows", "min": 1}]},
                       ensure_ascii=False), encoding="utf-8")
    if paper_checks:
        (root / "out" / "paper").mkdir(parents=True, exist_ok=True)
        (root / "out" / "paper" / "ACCEPTANCE-TARGETS.json").write_text(
            json.dumps({"checks": []}), encoding="utf-8")
    st = Store(root)
    st.init()
    return root


def _close_cli(ws: Path, *extra: str) -> tuple[int, str]:
    """从 CLI 出口进（不是直接调 `check_closing`）：缺省报告路径只在这一层算。"""
    import io
    from contextlib import redirect_stdout

    buf = io.StringIO()
    with redirect_stdout(buf):
        code = cli.main(["--plain", "--root", str(ws), "closing",
                         "--project-dir", str(ws), "--no-index",
                         "--no-review-acceptance", *extra])
    return code, buf.getvalue()


def _loop(ws: Path) -> SimpleNamespace:
    return SimpleNamespace(store=Store(ws))


# ---------------------------------------------------------------- ① report 缺省

def test_a_the_closing_cli_has_no_report_default_any_more(tmp_path: Path) -> None:
    """a（2026-11-30 align-m-delivery）：`agentflow closing` 不再有报告缺省。

    "M 每趟写一份报告"这个约定作废之后，门那一格叫 `delivery`（收件人 / 投递 / 已读
    三格读数 + 交付本体）；报告路径只在调用方显式给时才算本体里的一件。这一条钉：
    不给 `--report` 也照样有交付那一格，而且输出里没有以报告为输入的那一格。
    """
    ws = _ws(tmp_path / "ws", report_new=True)
    _code, out = _close_cli(ws)
    assert "delivery：" in out, out
    assert "report_shape" not in out, out
    assert "report_not_written" not in out, out


def test_a_an_explicit_retired_report_path_is_refused_verbatim(tmp_path: Path) -> None:
    """a'（负控）：显式给 `out/review/...` ⇒ 退出码 2 + 一句"旧布局不再支持"，门不跑。

    为什么这一条必须存在：只改缺省、不禁显式旧路径，等于把"你指了退役目录"折成一句
    看起来正常的读数（闭着眼睛读旧目录）或悄悄改读新路径（你的路径指哪就读哪的契约没了）。
    旧文件真的在盘上也照样拒：拒的是路径身份，不是"文件不存在"。
    """
    ws = _ws(tmp_path / "ws", report_new=True, report_old=True)
    old = ws / "out" / "review" / "REPORT.md"
    assert old.is_file(), "夹具前提：旧路径的文件真的在盘上"
    code, out = _close_cli(ws, "--report", str(old))
    assert code == 2, (code, out)
    assert "旧布局不再支持" in out, out
    assert "交付" in out, out
    # 门没跑：连那一格的格名都不该出现在输出里。
    assert "report_shape" not in out and "delivery：" not in out, out

    # 相对路径（按工作区根解析）同样按路径身份拒，不靠"绝对/相对"两种写法分家。
    code2, out2 = _close_cli(ws, "--report", "out/review/REPORT.md")
    assert code2 == 2 and "旧布局不再支持" in out2, (code2, out2)


def test_d1_the_report_default_constant_is_not_wired_into_closing(
        tmp_path: Path, monkeypatch) -> None:
    """d（对 a 的反真空）：把 `DEFAULT_REPORT_REL` 改到别处 ⇒ 输出一个字都不变。

    它证明"门不再拿报告路径当缺省输入"：如果实现里又把它接回缺省，改这个常量会把
    读数带红 —— 而这一条要求两次输出逐字相同。
    """
    ws = _ws(tmp_path / "ws", report_new=True)
    _code, before = _close_cli(ws)
    monkeypatch.setattr(cli, "DEFAULT_REPORT_REL", "out/review/REPORT.md")
    _code2, after = _close_cli(ws)
    assert after == before, "`DEFAULT_REPORT_REL` 又被当成门的缺省输入了"
    assert "report_not_written" not in after, after


# ------------------------------------------------------------ ② 验收表探测器

def test_b_the_acceptance_probe_reads_the_new_landing(tmp_path: Path) -> None:
    """b（正控）：`out/package/ACCEPTANCE-TARGETS.json` 在盘上 ⇒ 有门。

    改前这一条必红：探测器读 `out/paper/...` ⇒ `acceptance_checks=False`、`required=False`，
    于是"这一趟该不该跑收工门"被静默放松成"不必跑"。
    """
    ws = _ws(tmp_path / "ws", package_checks=True)
    got = AL.closing_gate_requirement(_loop(ws))
    assert got["acceptance_checks"] is True, got
    assert got["required"] is True, got
    assert got["retired_acceptance_checks"] is False, got
    assert str(got["acceptance_checks_path"]).replace("\\", "/").endswith(
        "out/package/ACCEPTANCE-TARGETS.json"), got
    assert "有验收表" in got["why"], got["why"]
    assert "旧目录" not in got["why"], got["why"]


def test_b_a_table_only_in_the_retired_dir_is_recorded_not_silently_ignored(
        tmp_path: Path) -> None:
    """b'（负控）：只有 `out/paper/ACCEPTANCE-TARGETS.json` ⇒ 不算有门，但必须点名旧目录。

    旧布局不再支持（业主 2026-11-22）：那张表不参与 required；可"旧目录里有表"这件事
    必须留在读数里 —— 静默读成"从来没有表"就是这一条要防的失真。
    """
    ws = _ws(tmp_path / "ws", paper_checks=True)
    got = AL.closing_gate_requirement(_loop(ws))
    assert got["acceptance_checks"] is False, got
    assert got["retired_acceptance_checks"] is True, got
    assert got["required"] is False, got
    assert "旧目录" in got["why"] and "out/paper/ACCEPTANCE-TARGETS.json" in got["why"], \
        got["why"]
    assert "按「验收表没写」读" in got["why"], got["why"]

    # 新落点也补上 ⇒ 有门；旧目录残留仍在读数里（两件事各记各的，不许互相盖掉）。
    (ws / "out" / "package").mkdir(parents=True, exist_ok=True)
    (ws / "out" / "package" / "ACCEPTANCE-TARGETS.json").write_text(
        json.dumps({"checks": []}), encoding="utf-8")
    both = AL.closing_gate_requirement(_loop(ws))
    assert both["acceptance_checks"] is True and both["required"] is True, both
    assert both["retired_acceptance_checks"] is True, both
    assert "旧目录" not in both["why"], both["why"]


def test_d2_reverting_the_acceptance_detector_turns_b_red(tmp_path: Path,
                                                          monkeypatch) -> None:
    """d（对 b 的反真空）：把落点真身改回 `out/paper/` ⇒ 同一条 b 必红。

    落点只认 `closing.ACCEPTANCE_TARGETS_NAME` 一处：如果探测器里另写了一个字面量，
    改这个常量不会影响读数，这条会绿（反真空当场失败）。
    """
    ws = _ws(tmp_path / "ws", package_checks=True)
    monkeypatch.setattr(CL, "ACCEPTANCE_TARGETS_NAME",
                        "out/paper/ACCEPTANCE-TARGETS.json")
    got = AL.closing_gate_requirement(_loop(ws))
    assert got["acceptance_checks"] is False, got
    assert got["required"] is False, got


# ------------------------------------------------- ④ m-verdicts 的落点（SCRIPTS-OLD-PATH）

#: `m-verdicts.jsonl` 的旧落点标记（出现即红）。刻意不把旧元组写全，免得这段判据
#: 自己的源码反过来命中自己。
_M_VERDICT_OLD_MARKERS: tuple[str, ...] = (
    "out/review/m-verdicts.jsonl",
    '"out", "review", "m-verdicts.jsonl"',
)


def _m_verdict_problems() -> list[str]:
    """三处（`closing` / `cli` / `agent_loop`）对 `m-verdicts.jsonl` 落点的一致读数。

    判据两件：① 唯一常量 `closing.M_VERDICT_FILE` 就是新落点；② 三个模块的源码里
    都不许再出现旧落点（写者与直读者各按一份，就会一个写旧目录、一个读新路径）。
    """
    problems: list[str] = []
    got = tuple(str(p) for p in CL.M_VERDICT_FILE)
    if got != ("out", "report", "m-verdicts.jsonl"):
        problems.append(f"`closing.M_VERDICT_FILE` 不是新落点：{got}")
    for mod in (CL, cli, AL):
        src = inspect.getsource(mod)
        for marker in _M_VERDICT_OLD_MARKERS:
            if marker in src:
                problems.append(f"{mod.__name__} 的源码里还有旧落点：{marker}")
    return problems


def test_e_m_verdict_lands_in_out_report_everywhere(tmp_path: Path) -> None:
    """正控（SCRIPTS-OLD-PATH）：写者与三处说法都用 `out/report/m-verdicts.jsonl`。

    改前：常量指 `out/review`（写者跟着写旧目录），而读数说明 / `cli` / `agent_loop` /
    `scripts/recon_b.py` 的跨 sid 直读都按 `out/report` ⇒ 后者静默读空。
    """
    assert _m_verdict_problems() == [], _m_verdict_problems()
    ws = _ws(tmp_path / "ws")
    ok, why = CL.write_m_verdict(ws, goal="把这一趟做完", met=True, basis="读数",
                                 sid="sid-1")
    assert ok, why
    landed = ws / "out" / "report" / "m-verdicts.jsonl"
    assert landed.is_file(), list((ws / "out").rglob("*"))
    assert not (ws / "out" / "review" / "m-verdicts.jsonl").exists()
    got = CL.read_m_verdict(ws)
    assert got["checked"] is True and got["count"] == 1, got
    assert got["verdict"]["met"] is True, got["verdict"]


def test_d4_reverting_the_m_verdict_landing_turns_e_red(tmp_path: Path,
                                                         monkeypatch) -> None:
    """d（对 e 的反真空）：把 `M_VERDICT_FILE` 改回旧落点 ⇒ e 必红。

    改回旧值之后：一致性读数当场红，且写者真的把判据写进 `out/review/`
    （`out/report/` 那份不存在）—— 于是跨 sid 直读的那一路会静默读空。
    """
    ws = _ws(tmp_path / "ws")
    monkeypatch.setattr(CL, "M_VERDICT_FILE",
                        ("out", "review", "m-verdicts.jsonl"))
    assert _m_verdict_problems(), "改回旧落点之后一致性判据必须红"
    ok, _why = CL.write_m_verdict(ws, goal="g", met=True)
    assert ok
    assert not (ws / "out" / "report" / "m-verdicts.jsonl").exists()
    assert (ws / "out" / "review" / "m-verdicts.jsonl").is_file()


# ---------------------------------------------------------------- ③ paper 格退役

def test_c_asking_for_the_retired_paper_cell_is_refused_verbatim(tmp_path: Path) -> None:
    """c：`checks=("paper",)` ⇒ 明确"已退役"（受控拒绝、exit 2），不是静默跳过。

    改前：`status["paper"]` 还活着（pass/fail/unknown 三档之一），调用方读不出
    "这一格已经没有了"；静默忽略同样读不出。
    """
    ws = _ws(tmp_path / "ws")
    rep = CL.check_closing(Store(ws), project_dir=str(ws), report_path="",
                           checks=("paper",))
    assert "paper" not in rep.status, rep.to_dict()
    assert rep.refusal is not None, rep.to_dict()
    assert rep.refusal["code"] == "retired_check", rep.refusal
    assert rep.readings["retired_checks"]["names"] == ["paper"], rep.readings
    assert "已退役" in rep.readings["retired_checks"]["why"], rep.readings
    assert [f.code for f in rep.blockers] == ["check_retired"], rep.to_dict()
    assert rep.verdict["verdict"] == "unknown" and rep.verdict["exit_code"] == 2, \
        rep.verdict


def test_c_the_paper_reading_is_gone_from_the_default_gate(tmp_path: Path) -> None:
    """c（正控）：缺省八格不再算 `readings["paper"]`，`status` 的键集仍等于八格。"""
    ws = _ws(tmp_path / "ws", report_new=True)
    rep = CL.check_closing(Store(ws), project_dir=str(ws), report_path="",
                           checks=CL.DEFAULT_CHECKS)
    assert "paper" not in rep.readings, sorted(rep.readings)
    assert set(rep.status) == set(CL.DEFAULT_CHECKS), rep.status
    assert "paper" not in rep.status, rep.to_dict()


def test_d3_reverting_the_retirement_register_turns_c_red(tmp_path: Path,
                                                          monkeypatch) -> None:
    """d（对 c 的反真空）：把 `paper` 从 `RETIRED_CHECKS` 里拿掉 ⇒ c 必红。

    那时它会掉进 `else: unknown_check`（"判据表与实现在这里分家了"）而不是"已退役"，
    `retired_checks` / `refusal` 都不再出现 —— 正是"静默跳过"的形态。
    """
    ws = _ws(tmp_path / "ws")
    monkeypatch.setattr(CL, "RETIRED_CHECKS", ())
    rep = CL.check_closing(Store(ws), project_dir=str(ws), report_path="",
                           checks=("paper",))
    assert "retired_checks" not in rep.readings, rep.readings
    assert rep.refusal is None, rep.to_dict()
