# -*- coding: utf-8 -*-
"""判据（施工单 a，2026-11-23 改判）：G 那一节只许说能力 / 动作 / 读数，不许点名实现。

## 为什么改判（旧判据与业主口径相抵）

这一条原来要求 G 的手册「点名真身」：`exhaustionreport` 的 `compose_report`
（拼三段文本）与 `land_report`（落盘）必须出现在 G 那一节里
（旧原话：「否则模型不知道那份 exhaustion.md 是谁写的」）。
业主 2026-11-22 的口径逐字是：

    「角色不需要知道工具的具体实现，只需要知道工具能干什么以及怎么用工具，
      具体实现的描述仅可保留在代码注释」

⇒ 手册点名内部函数 = 越界。旧判据把"点名真身"当绿灯，与口径正相反。本笔把它改判成
「禁止点名内部函数」，G 那一节要写清的是「能力 / 动作 / 读数」：那份 `exhaustion.md`
由框架拼三段、落哪一份文件（`out/experiments/<实验号>/exhaustion.md`）、三块标题
（`程序：` / `程序设计：` / `穷举论证：`）、结尾署名 `作者：E`、抬头 `exp:` 编号。

与 `test_p323_skill_manual_text_has_no_implementation_names.py` 同口径（那边扫全手册的
`模块.名字` 并管白名单，这边管 G 这一节 + 「`模块` 的 `名字`」所有格写法 + 工具名拼写）；
两条判据都绿、都不误报。

## 判据

| # | 判据 | 反真空 |
|---|---|---|
| ① | G 那一节里每个 `前缀.名字`：前缀是 agentflow 模块 ⇒ 红（点名实现）；前缀是工具组 ⇒ 名字必须是注册表里的一件工具 | 改前那句的 `exhaustionreport.write_report` 不存在 ⇒ 红 |
| ② | 「`模块` 的 `名字`」所有格：模块是 `src/agentflow` 里真实存在的模块 ⇒ 红（这是改前那一句的形状） | 把 `exhaustionreport` 的 `compose_report` 塞回去 ⇒ 必红 |
| ③ | `compose_report` / `land_report` / `write_report` 三个实现名一个都不许出现；能力 / 读数说法必须还在 | 塞回 `compose_report` ⇒ 必红 |
| ④ | 反真空：扫描面至少解析到 6 个名字（G 的工具面名字），不是"一个都没扫到 ⇒ 全绿" | 扫描器解析出空集会无条件通过 |
| ⑤ | 负控：动作名 `D.write_report`（既不是模块也不是工具组）、工具 `fs.write`、文件名 `main.tex`、`hashlib.sha256` 不许误报 | 判据不许对别的名字族叫狼 |

为什么模块前缀在 G 这一节一律红：G 的读数键都不带模块前缀（`lean_file` /
`exhaustion_note` / `v_signature` / `程序：` 这些格子与标题），这一节没有一处需要写
`模块.函数`。所以 ① 不需要白名单；以后真要加一格，先回答"这是模型要读的值，还是某个
函数怎么算" —— 后一种不许进手册（与 P323 白名单同一条问法）。
"""
from __future__ import annotations

import importlib
import re

import pytest

from agentflow import agent_skills as SK
from agentflow.store import Store
from agentflow.tools import _TOOL_GROUP_PREFIXES, build_registry

#: `模块.名字` 的形态（前缀小写开头；函数名可以带下划线）。
#: 前缀下限取 2 是为了收 `fs.write` / `fs.read`（工具组里最短的那个前缀）——
#: 取 3 会让 `fs.*` 整个从判据里消失（旧版就是这样，等于少判了 G 的读写工具面）。
_DOTTED = re.compile(r"([a-z][a-z0-9_]{1,})\.([A-Za-z_][A-Za-z0-9_]*)")

#: 中文所有格的另一种写法：`` `模块` 的 `函数` ``（改前那句话正是这一种）。
_POSSESSIVE = re.compile(r"`([a-z][a-z0-9_]{2,})`\s*的\s*`([A-Za-z_][A-Za-z0-9_]*)`")

#: 不做解析的前缀：`agentflow` 包本身（`agentflow.xxx` 这种由 P323 判）。
_SKIP_PREFIXES = frozenset({"agentflow"})

#: 文件名的那种"点"（`reports/q-research.md` / `main.tex` / `MAPPING.json`）。
_FILE_EXTENSIONS = frozenset({
    "md", "tex", "pdf", "json", "jsonl", "py", "csv", "txt", "yaml", "yml", "toml", "sh",
})

#: 反真空下限：G 那一节里至少该解析到这么多个"我们自己产出的名字"。
#: 实测（2026-11-23，改判后）：`doc.*` 六处（`paper_compile` / `build_document` /
#: `write_mapping` / `mapping_cells` / `scan_claim` / `compose_claim`）、`review.list_findings`、
#: `fs.write` / `fs.read` / `fs.stat`，合计 10 个；下限取 6 是余量。
_MIN_RESOLVED = 6

#: 改判的靶子：这三个名字都是实现（`exhaustionreport` 里只有前两个存在；
#: `write_report` 是改前那句里的错名）。G 正文里一个都不许出现。
_IMPLEMENTATION_NAMES = ("compose_report", "land_report", "write_report")

#: 改法是"换说法"不是"删知识"：这些能力 / 读数说法必须还在（业主口径里的
#: "能干什么、怎么用、读数是什么"）。
_CAPABILITY_MARKERS = (
    "out/experiments/",          # 落哪一份文件
    "exhaustion.md",
    "三段",                      # 拼几段
    "由框架",                    # 谁拼、谁落盘（能力主体）
    "写进",                      # 落盘这个动作
    "`程序：`",
    "`程序设计：`",
    "`穷举论证：`",
    "`作者：E`",
    "`exp:`",
)


def _implementation_names_in(text: str) -> list[str]:
    """正文里出现了哪几个实现名（`_IMPLEMENTATION_NAMES` 的子集，保序）。"""
    return [name for name in _IMPLEMENTATION_NAMES if name in text]


def _g_text() -> str:
    """G 那一节的全文（title / summary / when / body 与它声明的工具面和动作面）。"""
    parts: list[str] = []
    for skill in SK._g_skills():  # noqa: SLF001 - 这一节就是被判的对象
        parts.extend([skill.title, skill.summary, skill.when, skill.body,
                      " ".join(skill.tools), " ".join(skill.actions)])
    return "\n".join(parts)


def _references(text: str) -> list[tuple[str, str]]:
    """文本里所有形如 `前缀.名字` 的引用（去重，保序；文件名那一种不算）。"""
    seen: list[tuple[str, str]] = []
    for prefix, name in _DOTTED.findall(str(text)) + _POSSESSIVE.findall(str(text)):
        if name.lower() in _FILE_EXTENSIONS:
            continue
        pair = (prefix, name)
        if pair not in seen:
            seen.append(pair)
    return seen


def _module(prefix: str) -> object | None:
    """把前缀解析成一个真的 import 得到的模块；解析不到返回 None（= 不是模块引用）。"""
    if prefix in _SKIP_PREFIXES:
        return None
    try:
        return importlib.import_module(f"agentflow.{prefix}")
    except Exception:  # noqa: BLE001 - 解析不到就是"这不是模块引用"，不是缺陷
        return None


def _problems(text: str, tool_names: set[str]) -> tuple[list[str], int]:
    """① 的正文：返回 `(问题清单, 解析到几个名字)`。"""
    bad: list[str] = []
    resolved = 0
    for prefix, name in _references(text):
        mod = _module(prefix)
        if mod is not None:
            resolved += 1
            if hasattr(mod, name):
                bad.append(
                    f"`{prefix}.{name}` 是 `agentflow.{prefix}` 里的实现名 —— G 的正文"
                    "只许说能力 / 动作 / 读数（模型不调这个函数；实现细节留在代码注释）")
            else:
                bad.append(
                    f"`{prefix}.{name}` 在 `agentflow.{prefix}` 里不存在（是改前那句的"
                    "错名，还是把读数键写成了函数？）—— 手册点了一个模型拿不到的符号")
            continue
        if prefix in _TOOL_GROUP_PREFIXES:
            resolved += 1
            if f"{prefix}.{name}" not in tool_names:
                bad.append(f"`{prefix}.{name}` 不是注册表里的任何一件工具（工具组 {prefix} "
                           "里没有这个名字）—— 技能正文点了一件不存在的工具")
    return bad, resolved


@pytest.fixture(scope="module")
def tool_names(tmp_path_factory: pytest.TempPathFactory) -> set[str]:
    """完整工具面的名字集合（带 store 与工作区根：`fs_tools` / `research_tools` 要它们）。"""
    root = tmp_path_factory.mktemp("g-skills-tools")
    st = Store(root / "ws")
    st.init()
    build = build_registry(store=st, workspace_root=root / "ws")
    names = set(build.registry.names())
    assert len(names) >= 90, (
        f"只装出 {len(names)} 件工具（skipped={build.skipped}）⇒ 下面那些工具名判据会"
        "把「装配没成功」读成「名字不存在」")
    return names


# ============================================================ ① / ④ 正文点名的是工具，不是实现


def test_the_g_skills_name_tools_never_implementation(tool_names: set[str]) -> None:
    """① G 那一节点名的可解析名字都是工具，且 ② 扫描面真的扫到了东西。"""
    bad, resolved = _problems(_g_text(), tool_names)
    assert bad == [], "\n".join(bad)
    assert resolved >= _MIN_RESOLVED, (
        f"只解析到 {resolved} 个名字（下限 {_MIN_RESOLVED}）⇒ 这条判据可能是真空的："
        "它要么没扫到正文，要么前缀全被跳过了")


# ============================================================ ③ 能力话在、实现名不在


def test_the_g_manual_teaches_the_capability_not_the_functions() -> None:
    """③ 改判的正文：实现名零出现；能力 / 读数说法一句不少。"""
    text = _g_text()
    leaked = _implementation_names_in(text)
    assert not leaked, (
        f"G 正文还在点名实现 {leaked} ⇒ 与业主 2026-11-22 口径相抵"
        "（角色只需要能力 / 动作 / 读数，实现细节只留在代码注释）")
    for marker in _CAPABILITY_MARKERS:
        assert marker in text, (
            f"改法把能力 / 读数说法删掉了：{marker!r} 不在 G 正文里 ⇒ 这是「删知识」不是「换说法」")


def test_the_capability_talks_about_the_real_implementation() -> None:
    """③ 的锚：实现真身还在源码里；改名了就先重判这一条，别让判据默默过期。

    这条不再要求手册点名 `compose_report` / `land_report`（那正是改判掉的东西），
    只要求这两个名字仍真的是 `exhaustionreport` 的属性 —— 于是"手册不说、代码里真有"
    这件事一直成立；谁给函数改名，这里先红，逼人回来重判 `_IMPLEMENTATION_NAMES`。
    """
    from agentflow import exhaustionreport as ER

    for name in ("compose_report", "land_report"):
        assert hasattr(ER, name), (
            f"`exhaustionreport.{name}` 在源码里改名 / 搬走了 ⇒ 先重判这一条："
            "把新实现名加进 _IMPLEMENTATION_NAMES（手册仍然不许点名它），再改手册")


# ============================================================ ② 反真空：改前那句放回去必红


def test_poisoning_the_old_sentence_turns_it_red(tool_names: set[str]) -> None:
    """② 反真空：把改前那句（所有格写法）塞回 G 正文 ⇒ 同一个扫描器必红。"""
    old = "（`exhaustionreport` 的 `compose_report` 拼那三段文本、`land_report` 写盘）"
    poisoned = _g_text() + "\n" + old
    bad, _resolved = _problems(poisoned, tool_names)
    assert bad and "compose_report" in " ".join(bad), bad
    assert _implementation_names_in(poisoned) == ["compose_report", "land_report"], (
        "③ 的平面检查没有咬住改前那句里的两个实现名")
    # 只写裸名（不带模块 / 所有格）也要被 ③ 的平面检查咬住
    bare = _g_text() + "\n这份 exhaustion.md 见 `compose_report`"
    assert _implementation_names_in(bare) == ["compose_report"]
    # 干净的那一份照旧全绿
    assert _problems(_g_text(), tool_names)[0] == []
    assert _implementation_names_in(_g_text()) == []


# ============================================================ ⑤ 负控


def test_negative_controls_action_tool_file_and_stdlib_are_not_false_positives(
        tool_names: set[str]) -> None:
    """⑤ 负控：动作名 / 工具名 / 文件名 / 标准库符号不许被误报；工具拼错要红。"""
    # (a) 动作名（`D.write_report`）既不是模块也不是工具组 ⇒ 跳过，不误报
    bad, resolved = _problems("`D.write_report` 渲染的 `reports/q-research.md` 是工作稿",
                              tool_names)
    assert bad == [], f"动作名被当成模块/工具名了（这是假阳性）：{bad}"
    assert resolved == 0, resolved

    # (b) G 真在用的那几族名字：工具、文件名、标准库符号都不误报
    for ok in ("`fs.write` 落盘", "`review.list_findings` 拿发现",
               "`out/package/main.tex` 是正文", "`hashlib.sha256` 读字节"):
        bad, _resolved = _problems(ok, tool_names)
        assert bad == [], f"{ok!r} 被误报（噪音会让真违约没人看）：{bad}"

    # (c) 工具名拼错仍要红（① 的第一半没有退化）
    bad, _resolved = _problems("`doc.paper_compil` 编一次", tool_names)
    assert bad and "paper_compil" in bad[0], bad


if __name__ == "__main__":  # pragma: no cover - 手动跑这一组时的入口
    raise SystemExit(pytest.main([__file__, "-q"]))
