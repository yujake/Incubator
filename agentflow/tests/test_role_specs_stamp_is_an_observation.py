# -*- coding: utf-8 -*-
"""附录里那句"现读于 <日期>（p<版本>"是观测声明，不是读数 —— 判据守"不传就别猜"。

## 这个文件修的是什么（复算见 `temp/fixstamp/REPORT.md` §1）

`tools/verify_role_specs.py` 曾把这两个值写死成
`DATE_STAMP = "2026-10-26"` / `VERSION_STAMP = "p210"`（副本实测）：
`--write` 每次都会把附录里 13 处"现读于"槽写回 `2026-10-26（p210`，
包括人刚手改过的 `2026-11-28（p343` —— 跑一次就退回，而工具只报"1 处"。
更坏的是 `tests/test_role_specs_appendix_is_live.py::_READ_ON` 只判那句的
形态（`\\d{4}-\\d{2}-\\d{2}（p\\d+`）、不判数值 ⇒ 写回旧日期不会有任何判据变红。
"测试全绿、文档写着假日期"正是这条要堵的形态：这份附录存在的理由就是"有人在某天、
对着某一版、逐格看过这些数字"，自动把它改成"今天/p343"等于伪造一次没发生的走查；
而让它永远停在 p210 也是一句声明（"这批数字没被人重读过"）。两句都得由人选。

## 现在的契约（三档，与全仓三态纪律同一条）

- 不传 `--date-stamp/--version-stamp` ⇒ `--write` 保留附录里现有的那一行，
  一个字都不改（"不传时不许猜"）；本次写入的读数 `stamp_mode="preserve"`、
  `stamp_written=False`、`stamp_lines_changed=0`；
- 成对传了 ⇒ 那 14 处观测槽按传入的那一对写；读数 `stamp_mode="explicit"`、
  `stamp_written=True`，`stamp_changes` 里给出每一组新旧值；
- 只传一半 / 形态不成立 ⇒ 受控拒（退出码 2 + 理由，零写入）。

## 为什么不是"不传就 exit 2"

见 `tools/verify_role_specs.py` 里"观测声明"那一段：那会让 `--write` 因为一个人审槽
而整份不写，而追平上百个数值槽是它正当的活；被一个人审槽卡住之后，现场的下一步必然是
往脚本里塞今天日期 —— 那恰恰是这条要禁止的伪造走查。保留是第三种状态：
不是"查过"，也不是"没查成"，是"这一次没有重新观测，所以不碰它"，而且这个状态可读。

## 判据只读真实文档，写盘只落在 `tmp_path` 的副本上
"""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
APPENDIX = REPO / "docs" / "ROLE-SPECS-APPENDIX.md"
TOOL = REPO / "tools" / "verify_role_specs.py"

#: 附录里"现读于"槽的总数：11 个角色节首行（A–H/V/L/M）+ §R0.1 标题 + handler 形态行
#: + §S3 第 1 行（那一行只带日期）。§A.10–M.10 标题里那句 `现读于 2026-10-26（p210）`
#: 是那张自检表的历史读数（表里的数字就是那天跑的），不在这 14 处里，工具也不写它。
SLOTS = 14

#: 机器写法与"人刚手改过"的写法（判据认得的那句形态不能变，变的只是值）。
_MACHINE = "**现读于 2026-12-02（p361，"
#: 改前写死的那一对（反真空要造出"写回旧值"这个形态；它不随真实文档的观测日漂）。
_HARDCODED = "**现读于 2026-10-26（p210，"
_HAND = "**现读于 2026-11-28（p343，"
#: 判据造出来的一对假值（刻意与真实版本号不同：证明写的是传进去的那个值）。
_FAKE_DATE, _FAKE_VER = "2026-12-01", "p999"

#: 门的子进程环境：显式钉 Lean 开档（生成物的标签就是这么写的），stdio 钉 utf-8
#: （`X-91.5-2`：判据不许依赖控制台代码页）。
_ENV = {
    **os.environ,
    "AGENTFLOW_LEAN_ENABLED": "1",
    "PYTHONIOENCODING": "utf-8",
    "PYTHONUTF8": "1",
    "PYTHONPATH": str(REPO / "src"),
}


def _load_gate():
    """按路径加载 `tools/verify_role_specs.py`（`tools/` 不是包）。"""
    spec = importlib.util.spec_from_file_location(
        "_role_specs_gate_for_stamp", REPO / "tools" / "verify_role_specs.py")
    assert spec and spec.loader, "加载不了 tools/verify_role_specs.py（判据失去对象）"
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


G = _load_gate()


@pytest.fixture(scope="module")
def face():
    """唯一量法：`tools/verify_role_specs.py::live_tool_face()`（判据不再自己装配）。"""
    got, why = G.live_tool_face(root=REPO)
    assert got is not None, why
    return got


def _appendix() -> str:
    text = APPENDIX.read_text(encoding="utf-8")
    assert text.strip(), f"{APPENDIX} 是空的 —— 判据失去对象"
    return text


def _hand_edited(text: str) -> str:
    """把 A 节首行手改成 `2026-11-28（p343` —— 模拟"人刚逐格看完、改了那一行"。"""
    assert _MACHINE in text, (
        "附录里找不到 A 节首行的机器写法 —— 判据失去对象"
        "（形态变了就要改这条判据的对象，别让它退化成不断言）")
    return text.replace(_MACHINE, _HAND, 1)


def _observation_cores(text: str) -> Counter:
    """全篇观测声明（`日期（版本`）的值分布 —— 只比那半句，不看数值槽。"""
    cores: list[str] = []
    for ln in text.splitlines():
        got = G._read_stamp(ln)
        if got is not None:
            cores.append(got.core())
    return Counter(cores)


def _readon_lines(text: str) -> list[str]:
    return [ln for ln in text.splitlines() if ln.startswith("**现读于 ")]


def _slots_in(text: str) -> list[tuple[int, str]]:
    """这份文本里"是观测槽、且读得出值"的行（1 基行号, 行）。

    比"行首是 `**现读于 `"更宽一点：附录里 §M.4.2 / §M.4.3 那两段历史留痕也这么开头
    （`**现读于 2026-10-27（p206）**：…`），它们是另一次观测的留痕，工具从不写它们；
    保留档下它们同样计入"一字未改"，所以读数与这条判据用同一把尺子。
    """
    return [(i, ln) for i, ln in enumerate(text.splitlines(), 1)
            if G._is_observation_slot(ln) and G._read_stamp(ln) is not None]


def _docs_copy(base: Path, text: str | None = None) -> Path:
    """造一棵只有附录的临时树（`write_readings` 只写这一份时够用）。"""
    root = base / "copy"
    (root / "docs").mkdir(parents=True)
    (root / "docs" / APPENDIX.name).write_text(
        _appendix() if text is None else text, encoding="utf-8")
    return root


# ============================================================ a：不传参 ⇒ 那一行不变

def test_write_without_stamp_arguments_leaves_the_observation_line_alone(face):
    """a：不传 `--date-stamp/--version-stamp` ⇒ 手改过的"现读于"行逐字不变。

    比两件事：
    ① A 节首行（手改的那一行）逐字相同 —— 它没有数值槽，所以"不变"是逐字节的；
    ② 全篇观测声明的值分布不变 —— 换了别的槽也算改（不是只盯着 A）。
    """
    text = _hand_edited(_appendix())
    out, _hits = G.refresh_appendix(text, face)

    assert _readon_lines(out)[0] == _readon_lines(text)[0], (
        "不传参的 --write 改了 A 节首行（观测声明被覆盖）")
    assert _readon_lines(out)[0].startswith(_HAND)
    assert _observation_cores(out) == _observation_cores(text), (
        "不传参的 --write 动了某处观测声明（手改的值被改成别的）")


# ============================================================ b：传了 ⇒ 按传入值写

def test_explicit_stamp_arguments_write_exactly_the_given_values(face):
    """b：传了那一对 ⇒ 14 处观测槽按传入值写，且只改那半句（数值槽一个字不差）。

    用一对假值（`2026-12-01 / p999`）而不是 p343：若哪里还留着写死的 p210/p343，
    这条立刻红 —— 判据判的是"写进去的是传进来的那个"，不是"写对了某个常量"。
    """
    text = _hand_edited(_appendix())
    out, hits = G.refresh_appendix(
        text, face, stamp=G.Stamp(_FAKE_DATE, _FAKE_VER))

    assert _readon_lines(out)[0].startswith(f"**现读于 {_FAKE_DATE}（{_FAKE_VER}，")
    # 11 节首行 + §R0.1 标题 + handler 形态行 = 13 处带日期+版本；§S3 第 1 行只带日期。
    assert out.count(f"现读于 {_FAKE_DATE}（{_FAKE_VER}") == SLOTS - 1
    assert out.count(f"现读于 {_FAKE_DATE}；") == 1
    assert out.count("现读于 2026-11-28（p343") == 0, "手改的旧值还在"
    # §A.10–M.10 标题里那句 `现读于 2026-10-26（p210）` 是那张自检表的历史读数
    # （表里的数字就是那天跑的），不是生成器维护的槽，显式档也不该动它 ——
    # 所以这里判的是"没有观测槽还写着 p210"，不是"全篇一处 p210 都没有"。
    assert not [ln for ln in out.splitlines()
                if G._is_observation_slot(ln) and "2026-10-26（p210" in ln], \
        "还有观测槽写着 p210（写死的值没被清掉）"
    assert hits > 0

    # 只改观测声明：逐行把"新值换回旧值"之后，必须与"保留档"的输出逐字相同
    # （⇒ 显式档没有顺改动任何数值槽、也没有重排别的东西）。
    kept, _ = G.refresh_appendix(text, face)
    explicit_lines, kept_lines = out.splitlines(), kept.splitlines()
    assert len(explicit_lines) == len(kept_lines), "显式档改了行数"
    for i, (a, b) in enumerate(zip(explicit_lines, kept_lines), 1):
        sa, sb = G._read_stamp(a), G._read_stamp(b)
        if sa is None and sb is None:
            assert a == b, f"第 {i} 行（没有观测声明）被显式档改了：{a!r} != {b!r}"
            continue
        assert sa is not None and sb is not None, f"第 {i} 行的观测声明被加/删了"
        assert a.replace(sa.core(), sb.core()) == b, (
            f"第 {i} 行除了观测声明之外还改了别的东西：{a!r} != {b!r}")


# ================================================== c：反真空（摘掉保留 ⇒ a 必红）

def test_removing_the_preserve_rule_brings_back_the_hardcoded_p210(face, monkeypatch):
    """c：反真空 —— 把"不传就沿用行里现有的"换成"回落到写死的 `2026-10-26（p210`"，

    a 的那两条断言必须红。这就是改前的形态（`DATE_STAMP = "2026-10-26"` /
    `VERSION_STAMP = "p210"`）：摘掉保留这一档，手改过的行会被写回 p210。
    """
    text = _hand_edited(_appendix())
    monkeypatch.setattr(
        G, "_observation_for_write",
        lambda line, stamp: (G.Stamp("2026-10-26", "p210"), ""),
    )
    out, _hits = G.refresh_appendix(text, face)

    # 负控先自证造出了"写回 p210"这个形态
    assert _readon_lines(out)[0].startswith(_HARDCODED), "负控没造出'写回 p210'"
    # 然后 a 的那两条断言必须红（不是"看起来红"，是同一段断言真的失败）
    with pytest.raises(AssertionError):
        assert _readon_lines(out)[0] == _readon_lines(text)[0]
    with pytest.raises(AssertionError):
        assert _observation_cores(out) == _observation_cores(text)


# ============================================ d：读数存在（改没改"现读于"读得出来）

def test_the_report_says_whether_the_observation_line_moved(face, tmp_path):
    """d：`write_readings().stamp` 给出这一次写入有没有动"现读于"，动了给新旧值。

    键名（就是下游要读的接口）：
    `stamp_mode` / `stamp_written` / `stamp_lines_changed` / `stamp_lines_kept` /
    `stamp_changes[{file,old,new,lines}]` / `stamp_unreadable[{file,line}]`。
    """
    # ---- 保留档：手改的那一行留在盘上，读数是"没改"
    text = _hand_edited(_appendix())
    slots = _slots_in(text)
    assert len(slots) >= SLOTS, f"夹具前提：附录里至少 {SLOTS} 处观测槽，实际 {len(slots)}"
    root = _docs_copy(tmp_path / "keep", text)
    report = G.write_readings(root=root, face=face, only=("appendix",))
    assert dict(report)["docs/ROLE-SPECS-APPENDIX.md"] >= 0, "返回值不再可 dict()"
    kept = report.stamp
    assert kept["stamp_mode"] == "preserve"
    assert kept["stamp_written"] is False
    assert kept["stamp_lines_changed"] == 0
    assert kept["stamp_lines_kept"] == len(slots), "保留档的读数是差的：它不是'一处一字未改'"
    assert kept["stamp_changes"] == []
    assert kept["stamp_unreadable"] == []
    assert _HAND in (root / "docs" / APPENDIX.name).read_text(encoding="utf-8"), \
        "保留档下磁盘上的手改被改了"

    # ---- 显式档：读数说"改了"，并给出新旧值
    root2 = _docs_copy(tmp_path / "move", text)
    report2 = G.write_readings(root=root2, face=face, only=("appendix",),
                               stamp=G.Stamp(_FAKE_DATE, _FAKE_VER))
    moved = report2.stamp
    assert moved["stamp_mode"] == "explicit"
    assert moved["stamp_written"] is True
    assert moved["stamp_lines_changed"] == SLOTS, (
        f"生成器维护 {SLOTS} 处槽，读数说改了 {moved['stamp_lines_changed']} 处")
    assert moved["stamp_lines_kept"] == len(slots) - SLOTS, (
        "改了 14 处之后，剩下的观测槽应当全是'没动'（附录里那两段历史留痕）")
    assert sum(c["lines"] for c in moved["stamp_changes"]) == SLOTS
    assert {c["old"] for c in moved["stamp_changes"]} == {
        "2026-12-02（p361", "2026-11-28（p343", "2026-12-02"}
    assert all(c["new"].startswith(_FAKE_DATE) for c in moved["stamp_changes"]), \
        f"读数里的新值不是传进去的那一对：{moved['stamp_changes']}"
    assert {c["file"] for c in moved["stamp_changes"]} == {"docs/ROLE-SPECS-APPENDIX.md"}
    assert f"现读于 {_FAKE_DATE}（{_FAKE_VER}" in \
        (root2 / "docs" / APPENDIX.name).read_text(encoding="utf-8")


# ================================================ e：既有行为不破（数值槽照旧追平）

def test_the_numeric_slots_are_still_brought_up_to_date(face):
    """e：同一个文本里，数值槽照旧被追平，而观测声明照旧不动。

    造一个真错的数值（A 节标题与表里的总数都写成 1）：`--write` 必须把它们改成现场
    装配值 —— 同时 A 节首行那句手改过的观测声明一个字不动。这样"保留"不会变成
    "整行跳过"（那会把本条也弄绿：什么都不写当然什么都不错）。
    """
    total = face["by_role"]["A"]["total"]
    text = _hand_edited(_appendix())
    assert f"（{total} 件）" in text, "夹具前提：A 节标题里能读到当次的条数"
    broken = (text.replace(f"## A.4 [附录·实测] 工具面明细（{total} 件）",
                           "## A.4 [附录·实测] 工具面明细（1 件）", 1)
                  .replace(f"| 总数 | **{total}** |", "| 总数 | **1** |", 1))
    assert broken != text, "夹具没注入错数（标题形态变了？）"

    out, hits = G.refresh_appendix(broken, face)
    assert f"## A.4 [附录·实测] 工具面明细（{total} 件）" in out, "标题件数没被追平"
    assert f"| 总数 | **{total}** |" in out, "表里的总数没被追平"
    assert hits >= 2
    assert _readon_lines(out)[0] == _readon_lines(broken)[0], "观测声明被顺带改了"


# ==================================== 受控拒（只给一半 / 形态不成立 / 不给 --write）

@pytest.mark.parametrize(("argv", "needle"), [
    (["--write", "--date-stamp", "2026-12-01"], "成对"),
    (["--write", "--version-stamp", "p343"], "成对"),
    (["--write", "--date-stamp", "2026-02-30", "--version-stamp", "p343"], "有效日期"),
    (["--write", "--date-stamp", "2026-12-01", "--version-stamp", "343"], "pNNN"),
    (["--date-stamp", "2026-12-01", "--version-stamp", "p343"], "只对 --write 有意义"),
])
def test_a_half_or_malformed_stamp_is_refused_with_zero_writes(tmp_path, argv, needle):
    """只给一半 / 形态不成立 / 不给 `--write` ⇒ 退出码 2 + 理由，一个字节都不写。

    三态纪律：缺一半就得替另一半猜 —— 猜出来的观测声明比没有更坏。
    门必须在任何写盘动作之前返回（这里连 `src/` 都没有，走到装配那一步就会是另一档错）。
    """
    root = _docs_copy(tmp_path)
    appendix = root / "docs" / APPENDIX.name
    before = appendix.read_bytes()

    p = subprocess.run([sys.executable, str(TOOL), "--root", str(root), *argv],
                       cwd=str(root), capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=180, env=_ENV)
    both = (p.stdout or "") + (p.stderr or "")
    assert p.returncode == 2, f"应受控拒（exit 2），实际 {p.returncode}：{both[:400]}"
    assert needle in both, f"拒信没说清是哪一种：{both[:400]}"
    assert appendix.read_bytes() == before, "受控拒仍然写了盘"


# ================================ 读不出的观测槽：原样不写，并在读数里点名（不猜）

def test_a_slot_whose_observation_cannot_be_read_is_left_alone_and_reported(face, tmp_path):
    """形态坏了的观测槽（`现读于 待定（p210`）⇒ 这一行原样不动，读数里点名它。

    "读不出来"不是"按缺省值写"：兜一个默认日期就是这条要禁的那件事。
    """
    broken = _appendix().replace(_MACHINE, "**现读于 待定（p210，", 1)
    assert broken != _appendix(), "夹具没注入坏形态"
    out, _hits = G.refresh_appendix(broken, face)
    assert "**现读于 待定（p210，" in out, "读不出的观测槽被写了（不许猜）"

    root = _docs_copy(tmp_path, broken)
    report = G.write_readings(root=root, face=face, only=("appendix",))
    unreadable = report.stamp["stamp_unreadable"]
    assert unreadable, "读数里没有点名读不出的那一槽"
    assert unreadable[0]["file"] == "docs/ROLE-SPECS-APPENDIX.md"
    assert any(ln.startswith("**现读于 待定（p210，")
               for ln in (root / "docs" / APPENDIX.name).read_text(
                   encoding="utf-8").splitlines()), "坏槽被改成别的写法了"
