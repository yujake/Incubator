"""判据：`sign.streak_need` 真能按 1 / 2 / 3 改，真写在文档与示例里（2026-12-09）。

## 为什么有这一条

`settings.sign_streak_need()` 2026-12-05 就上线了（业主口径：可设 1 / 2 / 3、缺省 3），
但取证（`temp/probe-streak-config/REPORT.md` §9）量出三处缺口：

1. `docs/` 对 `streak_need` / `AGENTFLOW_SIGN_STREAK_NEED` 零命中 —— 文档还按
   「常量」在教（`print(V.SIGN_STREAK_NEED)`），用户照文档读不出「可以设 2」；
2. `settings.example.json`（用户照着抄的唯一入口）没有 `sign` 段；
3. `tests/test_settings_example_matches_the_loader.py` 的 `SECTIONS` 是手写四段、
   不含 `sign` ⇒ 即使示例永远缺 `sign` 段，那条判据也一直绿。

"配置存在、文档零覆盖、判据看不见"是同一种病的三个部位：功能在、没人知道、也没人守。
本文件守第 1 处（文档那一段）；第 2 / 3 处由
`tests/test_settings_example_matches_the_loader.py` 的正控 + 反真空 ④ 守。

## 判据（正控 + 反真空）

- 正控 ①：`docs/PART-EVIDENCE-AND-SIGNS.md` 的 §3.3.1 同时写到设置键名、三个取值、
  「改完要重开进程」—— 三样缺一样都不算教了「可配」；
- 正控 ②：载入器真的按 1 / 2 / 3 读得出来（一档一次），留空回缺省 3，环境变量压过设置文件，
  非法值当场 `ValueError`（不静默回退）—— 文档说的和真身是同一件事；
- 反真空 ①：把这一节整段摘掉 ⇒ 同一个检查函数必须报问题；
- 反真空 ②：把这一节改回「常量 = 3」的旧口径 ⇒ 同样必须报问题。

## 环境纪律（AGENTS.md R9）

不碰进程级状态：载入器的那几条读法走 `sign_streak_need(path=…, env=…)` 的显式参数，
不设 / 不删任何 `AGENTFLOW_*` 环境变量，也不写本机 `settings.json`。
"""
from __future__ import annotations

import json
import pathlib
import re

import pytest

from agentflow import settings as S

PROJECT = pathlib.Path(__file__).resolve().parents[1]
DOC = PROJECT / "docs" / "PART-EVIDENCE-AND-SIGNS.md"

#: 这一节的标题（正控按它取段；取不到 ⇒ 空串 ⇒ 判据红，不是"跳过"）。
HEADING = "#### 3.3.1"

#: 「可配」这件事必须写到的三样东西。第三样最要紧：值是导入期求一次的，
#: 不写「要重开进程」的话，用户设了 2 却看不到变化，只会以为设置没生效。
NEEDLES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("设置键名 `sign.streak_need`", re.compile(r"`?sign\.streak_need`?")),
    ("三个取值 1 / 2 / 3", re.compile(r"1\s*/\s*2\s*/\s*3")),
    ("改完要重开进程", re.compile(r"重开进程")),
)


def section_text(text: str, heading: str = HEADING) -> str:
    """文档里从 `heading` 那一行起、到下一个同级或更高级标题之前（没有 ⇒ 空串）。"""
    lines = text.split("\n")
    start = None
    for index, line in enumerate(lines):
        if line.startswith(heading):
            start = index
            break
    if start is None:
        return ""
    level = len(heading) - len(heading.lstrip("#"))
    out = [lines[start]]
    for line in lines[start + 1:]:
        if line.startswith("#") and (len(line) - len(line.lstrip("#"))) <= level:
            break
        out.append(line)
    return "\n".join(out)


def doc_gap_problems(text: str) -> list[str]:
    """这一节缺哪几样（正控与反真空共用同一个函数）。"""
    got = section_text(text)
    if not got.strip():
        return [f"文档里没有 {HEADING} 这一节（`sign.streak_need` 又变回没人写）"]
    return [f"{HEADING} 没写到 {what}" for what, pat in NEEDLES if not pat.search(got)]


# --------------------------------------------------------------- 正控 ①：文档
def test_the_docs_say_the_need_is_configurable_and_needs_a_restart() -> None:
    """正控：这一节把「能设 1 / 2 / 3」「改完要重开进程」都写到了。"""
    problems = doc_gap_problems(DOC.read_text(encoding="utf-8"))
    assert problems == [], "文档没把可配置这件事写全：" + "；".join(problems)


# --------------------------------------------------------------- 正控 ②：真身
def test_the_loader_really_reads_one_two_three_and_the_default(
        tmp_path: pathlib.Path) -> None:
    """正控（行为层）：文档说的三档在载入器里逐档成立，缺省 / 环境变量 / 非法值都照旧。"""
    for want in (1, 2, 3):
        one = tmp_path / f"sign{want}.json"
        one.write_text(json.dumps({"sign": {"streak_need": str(want)}}), encoding="utf-8")
        assert S.sign_streak_need(one, env={}) == want, want

    blank = tmp_path / "blank.json"
    blank.write_text(json.dumps({"sign": {"streak_need": ""}}), encoding="utf-8")
    assert S.sign_streak_need(blank, env={}) == 3, "留空必须回缺省 3"

    missing = tmp_path / "missing.json"
    assert S.sign_streak_need(missing, env={}) == 3, "文件不存在也必须回缺省 3"

    two = tmp_path / "sign2.json"
    two.write_text(json.dumps({"sign": {"streak_need": "2"}}), encoding="utf-8")
    assert S.sign_streak_need(
        two, env={"AGENTFLOW_SIGN_STREAK_NEED": "1"}) == 1, "环境变量必须压过设置文件"

    for bad in ("4", "0", "two", ""):
        if bad == "":
            continue  # 空串 = 没设 = 缺省，不是非法值
        with pytest.raises(ValueError):
            S.sign_streak_need(two, env={"AGENTFLOW_SIGN_STREAK_NEED": bad})


# --------------------------------------------------------------- 反真空
def test_dropping_the_section_turns_the_doc_criterion_red() -> None:
    """反真空 ①：把 §3.3.1 整段摘掉 ⇒ 同一个函数必须报「没有这一节」。

    这一条钉的是"这一段确实在承重"：不是"文档里某处出现过 `streak_need` 这个词"。
    """
    text = DOC.read_text(encoding="utf-8")
    got = section_text(text)
    assert got.strip(), "正控没成立：这一节本来就取不到，反真空无从谈起"
    without = text.replace(got, "", 1)
    assert without != text, "摘掉这一节之后文档没变 ⇒ 替换没命中"
    problems = doc_gap_problems(without)
    assert problems and "没有" in problems[0], problems


def test_the_old_constant_wording_is_not_enough() -> None:
    """反真空 ②：改回「常量 = 3」的旧口径 ⇒ 必须红（只写"3"不是"可配"）。

    缺口的原形态就是这一句：文档把门槛讲成常量，用户看不出它能设 2。
    """
    old = ("#### 3.3.1 need 分档\n\n"
           "`SIGN_STREAK_NEED = 3` 是常量：同一份正文在同一趟内连判三次。\n")
    problems = doc_gap_problems(old)
    assert len(problems) == len(NEEDLES), problems


def test_the_example_settings_file_carries_the_sign_section() -> None:
    """正控（缺口 ②）：示例里有 `sign.streak_need` 这一格，且它是空串。

    这一条与 `tests/test_settings_example_matches_the_loader.py` 的 `SECTIONS` 互补：
    那边守"段 / 键集合与载入器对齐"（含反真空），这里守"用户照抄的那一格真的存在"。
    """
    data = json.loads((PROJECT / "settings.example.json").read_text(encoding="utf-8"))
    assert isinstance(data.get("sign"), dict), sorted(data)
    assert list(data["sign"]) == ["streak_need"], data["sign"]
    assert data["sign"]["streak_need"] == "", "示例里这一格必须留空（缺省 3，不写死一台机器的档）"
