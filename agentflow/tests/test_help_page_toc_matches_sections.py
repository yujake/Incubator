# -*- coding: utf-8 -*-
"""判据：说明页的目录与节标题一一对应，且可访问性落点还在。

## 为什么单开一条（2026-12-12，`/help` 重做）

重做后的页面是"左侧固定目录 + 每节一张卡"。目录与节各从一个 `SECTIONS` 表与
一组 `<Section spec="…">` 生成 —— 但"同一张表"这件事只写在实现里；只要有人在
目录里加一格而忘了加节（或反过来），页面就会滚到一段空白，而没有任何一条判据会红。
这一份把两边的集合逐一对上：

- 目录里的每个 id 都有一个 `<Section spec="…">`；
- 每个 `<Section>` 都在目录里（且恰好出现一次）；
- 分组名与分组顺序就是业主要求的四组（第一次用 / 每天看 / 排障 / 术语）。

## 可访问性落点也在这条里

`<h1>` → `<h2>` 的层级、`aria-current`、焦点可见、命令块 `<pre><code>`、表格容器
横滚 —— 这几条是"重做"的验收面，各在页面上有一处机器可读的落点。少一处就红，
免得"看起来很新"而读屏 / 键盘用户拿到的是另一页。
"""
from __future__ import annotations

import pathlib
import re

REPO = pathlib.Path(__file__).resolve().parents[1]
HELP = REPO / "ui" / "src" / "pages" / "Help.tsx"
APP_CSS = REPO / "ui" / "src" / "theme" / "app.css"

#: 业主口径的四组（顺序 = 页面从上到下）。
EXPECTED_GROUPS: tuple[str, ...] = ("第一次用", "每天看", "排障", "术语")

_SECTIONS_ENTRY = re.compile(
    r'^\s{2}(\w+): \{\n\s+id: "([^"]+)",\n\s+title: "([^"]+)",', re.M)
_NAV_GROUP = re.compile(r'\{ group: "([^"]+)", ids: \[(.*?)\] \}', re.S)
_SECTION_SPEC = re.compile(r'<Section spec="(\w+)">')


def page_parts(source: str) -> tuple[dict[str, tuple[str, str]], list[str], list[str], list[str]]:
    """把页面拆成 `(sections, group_labels, group_ids, rendered_ids)`（纯文本解析）。

    `sections` 是 `id → (标题, SECTIONS 的键)`；`group_ids` 是目录里出现的 id
    （按页面顺序）；`rendered_ids` 是 `<Section spec="…">` 的实参（按页面顺序）。
    """
    block = source[source.index("const SECTIONS = {"):]
    block = block[: block.index("} as const;")]
    sections: dict[str, tuple[str, str]] = {}
    for key, ident, title in _SECTIONS_ENTRY.findall(block):
        sections[ident] = (title, key)
    nav = source[source.index("const NAV_GROUPS"):]
    nav = nav[: nav.index("];")]
    labels: list[str] = []
    ids: list[str] = []
    for group, body in _NAV_GROUP.findall(nav):
        labels.append(group)
        ids.extend(re.findall(r'"([^"]+)"', body))
    return sections, labels, ids, _SECTION_SPEC.findall(source)


def toc_problems(sections: dict[str, tuple[str, str]], labels: list[str],
                 group_ids: list[str], rendered_ids: list[str]) -> list[str]:
    """目录 / 分组 / 节三边逐一对账（空列表 = 一一对应）。"""
    problems: list[str] = []
    if not sections:
        return ["读不到 `SECTIONS` 表 ⇒ 判据失去对象"]
    declared = set(sections)
    for ident, (title, key) in sections.items():
        if ident != key:
            problems.append(f"`SECTIONS.{key}` 的 id 是 {ident!r}（应当与键同名）")
        if not title.strip():
            problems.append(f"`SECTIONS.{key}` 的标题是空的")
    if len(group_ids) != len(set(group_ids)):
        dup = sorted({one for one in group_ids if group_ids.count(one) > 1})
        problems.append(f"目录里同一个 id 出现了不止一次：{dup}")
    listed = set(group_ids)
    if listed != declared:
        for ident in sorted(declared - listed):
            problems.append(f"节 `{ident}` 有卡片，但目录里没有它")
        for ident in sorted(listed - declared):
            problems.append(f"目录里有 `{ident}`，但 `SECTIONS` 里没有它")
    rendered = set(rendered_ids)
    if len(rendered_ids) != len(rendered):
        dup = sorted({one for one in rendered_ids if rendered_ids.count(one) > 1})
        problems.append(f"同一个节被渲染了不止一次：{dup}")
    if rendered != declared:
        for ident in sorted(declared - rendered):
            problems.append(f"节 `{ident}` 在目录里，但页面没有 `<Section spec=…>`")
        for ident in sorted(rendered - declared):
            problems.append(f"页面渲染了 `{ident}`，但 `SECTIONS` 里没有它")
    if tuple(labels) != EXPECTED_GROUPS:
        problems.append(f"目录分组是 {tuple(labels)}，业主口径是 {EXPECTED_GROUPS}")
    return problems


def _page_problems() -> list[str]:
    source = HELP.read_text(encoding="utf-8")
    sections, labels, group_ids, rendered = page_parts(source)
    return toc_problems(sections, labels, group_ids, rendered)


# ====================================================================== 正控
def test_every_nav_item_has_a_section_and_every_section_has_a_nav_item() -> None:
    """正控：目录与节一一对应；四组分组就是业主那四组。"""
    problems = _page_problems()
    assert problems == [], problems

    # 反真空：两边都不是空表（否则"一一对应"是空话）。
    sections, _labels, group_ids, rendered = page_parts(HELP.read_text(encoding="utf-8"))
    assert len(sections) >= 12, sorted(sections)
    assert len(group_ids) == len(rendered) == len(sections)


# ====================================================================== 反真空
def test_missing_and_extra_items_turn_red() -> None:
    """反真空：漏导航项 / 多导航项 / 漏节 / 多节 / 重复 id，五种各红一次。"""
    source = HELP.read_text(encoding="utf-8")
    sections, labels, group_ids, rendered = page_parts(source)
    assert toc_problems(sections, labels, group_ids, rendered) == []

    dropped_nav = group_ids[1:]
    assert any("目录里没有它" in p
               for p in toc_problems(sections, labels, dropped_nav, rendered)), (
        "漏一个导航项之后没报「目录里没有它」")

    extra_nav = group_ids + ["not-a-section"]
    assert any("SECTIONS` 里没有它" in p
               for p in toc_problems(sections, labels, extra_nav, rendered)), (
        "多一个导航项之后没报")

    dropped_section = rendered[1:]
    assert any("页面没有" in p
               for p in toc_problems(sections, labels, group_ids, dropped_section)), (
        "漏一个 <Section> 之后没报")

    extra_section = rendered + ["not-a-section"]
    assert any("但 `SECTIONS` 里没有它" in p
               for p in toc_problems(sections, labels, group_ids, extra_section)), (
        "多一个 <Section> 之后没报")

    dup = group_ids + [group_ids[0]]
    assert any("不止一次" in p
               for p in toc_problems(sections, labels, dup, rendered)), (
        "重复 id 没报")


# ====================================================================== 可访问性落点
def test_the_help_page_keeps_the_accessibility_and_layout_landing_spots() -> None:
    """可访问性 / 版式落点：h1→h2、aria-current、焦点可见、命令块、表格横滚。"""
    source = HELP.read_text(encoding="utf-8")
    css = APP_CSS.read_text(encoding="utf-8")

    # 标题层级：页面一个 h1，节标题是 h2；不跳级到 h3。
    assert '<h1 class="help-title">' in source, "页面没有 h1 标题"
    assert "<h2 class=\"card-title\"" in source, "节标题不是 h2"
    assert "<h3" not in source, "页面用了 h3 —— 这一页只有 h1 / h2 两级"

    # 目录：可访问名、当前节、锚点。
    assert 'aria-label="使用说明目录"' in source, "目录没有可访问名"
    assert 'aria-current={active === id ? "location" : undefined}' in source, (
        "目录没有 aria-current 标当前节")
    assert 'href={`#${id}`}' in source, "目录项没有锚点"

    # 焦点可见（目录项与三句话卡片各一条）。
    assert ".help-toc-link:focus-visible" in css
    assert ".help-intro-card:focus-visible" in css
    assert ".help-toc-link[aria-current]" in css

    # 命令块：<pre><code> + 复制按钮，与正文分字号 / 分底色。
    assert '<pre class="help-pre">' in source and "<code>" in source
    assert "CopyButton" in source and 'class="help-code"' in source
    assert ".help-pre code" in css and "font-family: var(--ds-font-family-code)" in css

    # 表格：窄屏横滚、表头不折行。
    assert "help-table-scroll" in source
    assert ".help-table-scroll" in css
    assert re.search(r"\.help-table-scroll table\.grid th \{\s*white-space: nowrap;", css)
    assert re.search(r"\.help-table-scroll \{\s*margin: var\(--sp-3\) 0;\s*overflow-x: auto;", css)

    # 正文行宽限住（一段到底的根治面）。
    assert "max-width: 72ch;" in css


def test_each_term_is_defined_once() -> None:
    """术语：每个词在 `TERMS` 里只出现一次，且术语卡真的挂在页面上。

    「同一术语全页只定义一次」不是"正文里只出现一次"（正文当然会反复用到它），
    而是"定义面只有一个"。定义面就是 `TERMS`，页面只挂一处 `<dl>`。
    """
    source = HELP.read_text(encoding="utf-8")
    block = source[source.index("const TERMS"):]
    block = block[: block.index("];")]
    terms = re.findall(r'term: "([^"]+)"', block)
    assert len(terms) >= 8, f"术语表只有 {len(terms)} 条：{terms}"
    assert len(terms) == len(set(terms)), (
        f"同一个术语定义了不止一次：{[t for t in terms if terms.count(t) > 1]}")
    assert '<dl class="help-glossary">' in source, "术语卡没有挂到页面上"
    assert source.count('<dl class="help-glossary">') == 1, "术语卡挂了不止一处"

    # 反真空：把一个术语名重复一次 ⇒ 必红。
    doubled = block.replace('term: "实例编码"', 'term: "地址"', 1)
    mutated = source.replace(block, doubled, 1)
    mutated_terms = re.findall(r'term: "([^"]+)"', mutated)
    assert len(mutated_terms) != len(set(mutated_terms)), "重复术语没有被读出来"
