# -*- coding: utf-8 -*-
r"""判据：提示词沿革只有一个家，且它的末节标题就是当前的 `PROMPT_VERSION`。

## 历史

提示词版本账原先按序追加在 `agent_prompts.py`（`#: pNNN —— …`）。2026-11-20 整块搬进
`docs/PROMPT-HISTORY.md`；2026-12-24 文档全量改写为手写凝练版：新 `PROMPT-HISTORY.md`
不再逐段复制旧账，而是 7 节 `## p377–p381` … `## p411` 的沿革摘要。本判据随之换成
新体例，强度不变：

1. 源码里一段不留：`src/agentflow/agent_prompts.py` 不许再出现旧段头（行首 `#: pNNN`）。
2. 沿革读得到：`docs/PROMPT-HISTORY.md` 存在且能读到 `## pNNN` / `## pA–pB` 节头。
3. 末节标题 == `PROMPT_VERSION`：`## pA–pB` 取 B（那一节讲的是搬到 B 这一版）。
   抬了版本而沿革末节没写 ⇒ 红；末节写了下一版而版本没抬 ⇒ 也红。
4. 两只眼睛：节头读法（`## pNNN` / `## pA–pB`）与「最后一个标记行上最后的 pNNN」
   （标记行 = 行首 `#` 的行）必须指向同一格；分家或任一 != `PROMPT_VERSION` ⇒ 红。
   正文里引用旧版号（p347 那类）不是标记。

## 反真空（这一条自己也承重）

喂真文本的九种形态：七条该红、两条该绿；其中两条（⑦ / ⑧）只有第二只眼睛看得见。

## 边界

本文件只读盘（`src/` 与 `docs/` 一个字节都不写）。
"""
from __future__ import annotations

import pathlib
import re

from agentflow import agent_prompts as AP

PROJECT = pathlib.Path(__file__).resolve().parents[1]

HISTORY_DOC = PROJECT / "docs" / "PROMPT-HISTORY.md"
PROMPTS_SOURCE = PROJECT / "src" / "agentflow" / "agent_prompts.py"

#: 旧体例的段头（行首一格 `#: pNNN`）：源码里一段都不许留。
_OLD_LEDGER_HEADING = re.compile(r"^#: p(?P<start>\d+)(?:\s*→\s*p(?P<end>\d+))?", re.MULTILINE)

#: 新体例：`## p411` 或 `## p377–p381`（节里讲的是 range 的末号那一版）。
_HISTORY_HEADING = re.compile(
    r"^##\s+p(?P<start>\d{3})(?:\s*[–—~-]\s*p(?P<end>\d{3}))?", re.MULTILINE)

#: 第二只眼睛："最后一个标记行上最后的 pNNN"（不认体例）。
_VERSION_MARKER = re.compile(r"p(?P<num>\d{3})(?!\d)")
_MARK_LINE = re.compile(r"^\s*#")

#: 反真空下限：新沿革 7 节（p377–p381 … p411）。读得更少 ⇒ 沿革被截了或格式变了。
_MIN_SECTIONS = 5


def _old_headings(source: str) -> list[re.Match[str]]:
    """源码里残留的旧体例段头。"""
    return list(_OLD_LEDGER_HEADING.finditer(source))


def _headings(text: str) -> list[re.Match[str]]:
    """沿革里的全部 `## pNNN` / `## pA–pB` 节头，按出现顺序。"""
    return list(_HISTORY_HEADING.finditer(text))


def _section_version(match: re.Match[str]) -> int:
    """一个节头记的版本号（`pA–pB` 取 B）。"""
    return int(match.group("end") or match.group("start"))


def _last_marker(text: str) -> int | None:
    """沿革里最后一个标记行（行首 `#`）上最后的 `pNNN`；正文引用不算。"""
    found: list[re.Match[str]] = []
    for line in text.splitlines():
        if not _MARK_LINE.match(line):
            continue
        found.extend(_VERSION_MARKER.finditer(line))
    return int(found[-1].group("num")) if found else None


def _ledger_problems(source: str, history: str | None, version: str) -> list[str]:
    """沿革的两件事（空列表 = 都成立）。纯函数：喂替身进来做两端反负控。"""
    bad: list[str] = []
    left = len(_old_headings(source))
    if left:
        bad.append(
            f"`src/agentflow/agent_prompts.py` 里还有 {left} 个旧体例版本账段头"
            "（行首 `#: pNNN`）⇒ 历史只许活在 `docs/PROMPT-HISTORY.md`")
    if history is None:
        bad.append(
            "`docs/PROMPT-HISTORY.md` 读不到 ⇒ 提示词沿革没有落点"
            "（这是没查成，不是查过了）")
        return bad
    heads = _headings(history)
    if not heads:
        bad.append(
            "`docs/PROMPT-HISTORY.md` 里一个节头（`## pNNN` / `## pA–pB`）都没读到 ⇒ 沿革被清空了")
        return bad
    last = _section_version(heads[-1])
    marker = _last_marker(history)
    if marker is None:
        bad.append("`docs/PROMPT-HISTORY.md` 里一个 `pNNN` 标记都没读到 ⇒ 没有版本号可对")
    else:
        if marker != last:
            bad.append(
                f"两条读法分家：节头读法读到末节 `p{last}`，而最后一个标记行上的 pNNN 是 "
                f"`p{marker}` ⇒ 要么末节换了节头读法认不出的写法（节头体例是 `## pNNN` / "
                "`## pA–pB`），要么节头之后还有一行写着别的版本号 —— 必须当场红")
        if f"p{last}" != version or f"p{marker}" != version:
            bad.append(
                f"沿革末节是 `p{last}`、最后一个标记行上的 pNNN 是 `p{marker}`，而 "
                f"`PROMPT_VERSION` 是 {version!r} ⇒ 抬了版本没在沿革末节写，或者写了没抬版本；"
                "两件事必须在同一笔里（只看末节：前面的老节是历史，只读不判）")
    return bad


def test_the_ledger_lives_in_its_own_document_and_ends_at_the_current_version() -> None:
    """正控：沿革在 `docs/PROMPT-HISTORY.md`、源码里旧段头一段不留、末节 == 当前版本。"""
    source = PROMPTS_SOURCE.read_text(encoding="utf-8")
    history = HISTORY_DOC.read_text(encoding="utf-8") if HISTORY_DOC.exists() else None

    problems = _ledger_problems(source, history, AP.PROMPT_VERSION)
    assert problems == [], "\n".join(problems)

    assert history is not None
    heads = _headings(history)
    assert len(heads) >= _MIN_SECTIONS, (
        f"`docs/PROMPT-HISTORY.md` 里只读到 {len(heads)} 个节头（应当 ≥ {_MIN_SECTIONS}）⇒ "
        "沿革被截了或节头格式变了（必须是 `## pNNN` / `## pA–pB`）")
    first = int(heads[0].group("start"))
    assert first <= 377, f"沿革第一条节头只到 p{first} ⇒ 更早的沿革没被覆盖"


def test_the_ledger_checks_bite_on_every_broken_shape() -> None:
    """反真空：九种形态各喂一次真文本，该红的必须红、该绿的那两条必须绿。"""
    source = PROMPTS_SOURCE.read_text(encoding="utf-8")
    history = HISTORY_DOC.read_text(encoding="utf-8")
    version = AP.PROMPT_VERSION

    # 前提（0）：现状是绿的
    assert _ledger_problems(source, history, version) == [], \
        "前提不成立：现状已经红了，下面九条反真空证明不了什么"

    # ① 把旧体例段头搬回 `agent_prompts.py` ⇒ 必红（新沿革是 `## pNNN`，不是旧段头；
    #    所以这里喂一行旧体例的 `#: pA → pB` 段头，证明源码那一半的检查还咬得住）
    back = _ledger_problems(source + "\n#: p410 → p411（旧体例账段头搬回源码）\n",
                            history, version)
    assert back, "反真空失效：旧体例段头搬回了源码文件，判据却放过了"
    assert "还有" in back[0], back[0]

    # ② 把末节标题改错一格 ⇒ 必红
    last = _headings(history)[-1]
    doctored = (history[:last.start()]
                + re.sub(r"p\d+$", f"p{_section_version(last) + 1}", last.group(0))
                + history[last.end():])
    assert doctored != history, "探针没改到沿革末节的节头 ⇒ 这条反真空是空转"
    assert _ledger_problems(source, doctored, version), \
        "反真空失效：末节标题改错了一格，判据却放过了"

    # ③ 沿革被清空 ⇒ 必红
    assert _ledger_problems(source, "", version), "反真空失效：清空之后判据仍然绿"

    # ④ 沿革文档读不到 ⇒ 必红（"读不到"不许折成"没有历史段落"）
    assert _ledger_problems(source, None, version), \
        "反真空失效：读不到沿革文档，判据却当成没事"

    # ⑤ 删掉末段 ⇒ 必红，且红在"末节落回上一格"上
    last_head = _headings(history)[-1]
    truncated = history[:last_head.start()]
    assert truncated != history, "探针没删到末段 ⇒ 这条反真空是空转"
    trunc_bad = _ledger_problems(source, truncated, version)
    assert trunc_bad, "反真空失效：删掉末段之后判据仍然绿"
    prev = _section_version(_headings(truncated)[-1])
    assert prev != _section_version(last_head), "删完之后末节没换 ⇒ 探针没删到真末段"
    assert f"p{prev}" in "\n".join(trunc_bad), "\n".join(trunc_bad)

    # ⑥ 末节换成区间体例（`## p409–p411`）⇒ 仍绿：两种节头都覆盖
    bare = (history[:last_head.start()]
            + f"## p{_section_version(last_head) - 2}–p{_section_version(last_head)}（合并）"
            + history[last_head.end():])
    assert bare != history, "探针没改到末节的节头体例 ⇒ 这条正控是空转"
    bare_bad = _ledger_problems(source, bare, version)
    assert bare_bad == [], (
        "正控失效：末节换成箭头体例之后判据变红 ⇒ 它只认单号那一种写法：\n"
        + "\n".join(bare_bad))

    # ⑦ 沿革末多一条指向别的版本号的一格节头 ⇒ 必红
    trailing = history + f"\n## p{int(version[1:]) + 1}（下一版计划，尚未落账）\n"
    trailing_bad = _ledger_problems(source, trailing, version)
    assert trailing_bad, "反真空失效：沿革末多了一条别的版本号节头，判据却放过了"

    # ⑧ 末节写成节头读法认不出的形态（`### pNNN`）⇒ 第二只眼睛必须点它（两条读法分家）
    md_header = history + f"\n### p{int(version[1:]) + 1}（下一版，尚未落账）\n"
    md_bad = _ledger_problems(source, md_header, version)
    assert md_bad, "反真空失效：节头读法看不见它，判据却放过了"
    assert "两条读法分家" in "\n".join(md_bad), "\n".join(md_bad)

    # ⑨ 正文里引用上一版号 ⇒ 仍绿（散文不是标记行）
    prose = history + f"\n上一版 p{int(version[1:]) - 1} 那批修法把新口径加了进来。\n"
    prose_bad = _ledger_problems(source, prose, version)
    assert prose_bad == [], (
        "正控失效：正文引用上一版号之后判据变红 ⇒ 第二只眼睛又把散文当成了标记：\n"
        + "\n".join(prose_bad))
