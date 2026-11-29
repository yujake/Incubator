# -*- coding: utf-8 -*-
"""B 半的判据：前端可见文案里的「数词 + 量词」不许写死。

## 规则（业主 2026-11-24 逐字）

抓的形态是 `ui/src//*.tsx` 的可见字面量（JSX 文本节点、`title=` / `subtitle=` /
`empty=` / `placeholder=` / `label=` 一类属性的字面量、模板字面量）里的
「中文数词或阿拉伯数字 + 量词（族/条/张/档/格/类/项/片/页 等）」。命中的数词必须
满足其一：

- (a) 该字面量里含 `{…}` 插值 —— 数来自表达式，不是写死的字；
- (b) 在 `tests/fixtures/page_number_claims.json` 里有一条 `(文件, 数词, 量词,
  期望值来源)`，且期望值由产品常量现算（判据用 `import` 真去取，不手抄数字）。

不在 (a)(b) 里的命中 ⇒ 红，并逐条打印 `文件:行 数词`（像 lint 一样可修）。

## 两条刻意的边界（写进判据，不是实现细节）

1. 中文 `一` + 量词不是计数主张（`一份证明`、`一条都没有` 是不定冠词 / 否定句）；
2. 阿拉伯 `0` + 量词不是计数主张：这类字面量只出现在空态分支（`empty=` 那几处），
   0 是那个分支的定义值，不是一次读数。非零计数一律要 (a)/(b) —— 反真空用例会把
   一个 0 改成 3 并证明它当场变红，所以这条边界有负控守着。

## 反真空（三种，各钉一侧）

- 登记表里把期望值改错 ⇒ 红；
- 把一条写死的字面量改成 `{插值}` ⇒ 它不再命中（证明扫描的是字面量本身）；
- 扫描面低于下限 ⇒ 红（扫不到东西时"全绿"没有信息量）。

## "为什么这些数词可以写死"

登记表里每条都要给 `why` 与 `expect`：`why` 说清这个数是什么产品结构（几条判据 /
几个 bit / 上限多少），`expect` 是那个结构在产品里的真身（模块 + 属性 + 变换）。
判据给每条都现算一遍并与页面上的数词比 —— 产品加了一条判据而页面还写「五条」，
这里当场红。
"""
from __future__ import annotations

import pathlib
from typing import Any, Mapping

import pytest

import _numclaim as NC

#: 登记表（数据）。
REGISTRY = NC.FIXTURES / "page_number_claims.json"
#: 扫描面下限：低于它就是装置坏了（扫不到字面量时的"全绿"没有信息量）。
MIN_HITS = 20


def _doc() -> Mapping[str, Any]:
    doc = NC.load_json(REGISTRY)
    assert isinstance(doc.get("claims"), list), f"登记表没有 claims 列表：{REGISTRY}"
    return doc


def _registry() -> dict[tuple[str, str, str], Mapping[str, Any]]:
    """`(文件, 数词, 量词) → 登记条目`；同一个键登记两次 ⇒ 断言红。"""
    out: dict[tuple[str, str, str], Mapping[str, Any]] = {}
    for entry in _doc()["claims"]:
        key = NC.registry_key(entry["file"], entry["numeral"], entry["quantifier"])
        assert key not in out, f"同一个 (文件, 数词, 量词) 登记了两次：{key}"
        for field in ("why", "expect", "literal"):
            assert str(entry.get(field) or ""), f"{key} 缺 `{field}`（说不清为什么能写死）"
        out[key] = entry
    return out


def _numeral_value(word: str) -> int | None:
    """登记里的数词（`五` / `3` / `十一`）→ 整数。"""
    if word.isdigit():
        return int(word)
    return NC.chinese_value(word)


def _hits() -> list[NC.Hit]:
    """扫现盘的 `ui/src//*.tsx`（判据的唯一输入是这些源码）。"""
    return NC.scan_page(NC.ui_sources())


def _check(hits: list[NC.Hit], registry: Mapping[tuple[str, str, str], Mapping[str, Any]]
           ) -> list[str]:
    """把"命中"与"登记"两边都对一遍，返回问题清单（空 = 绿）。"""
    problems: list[str] = []
    for hit in hits:
        if hit.interpolated:
            continue
        key = NC.registry_key(hit.file, hit.numeral, hit.quantifier)
        entry = registry.get(key)
        if entry is None:
            problems.append(
                f"[未登记] {hit.file}:{hit.line} `{hit.numeral}{hit.quantifier}`"
                f"（{hit.value}）既没有 {{{{…}}}} 插值，也没有登记期望值来源；"
                f"原句：{hit.literal[:100]!r}")
            continue
    return problems


def _expected_problems(registry: Mapping[tuple[str, str, str], Mapping[str, Any]],
                       hits: list[NC.Hit]) -> list[str]:
    """对每条登记：期望值现算一遍，并证明它还在源码里（不是一条僵尸登记）。"""
    problems: list[str] = []
    for (rel, numeral, quantifier), entry in registry.items():
        value = _numeral_value(numeral)
        if value is None:
            problems.append(f"[登记] {rel} `{numeral}` 读不成整数（数词写错了？）")
            continue
        try:
            expected = NC.compute_source(entry["expect"])
        except NC.Unknown as exc:
            problems.append(f"[登记] {rel} `{numeral}{quantifier}` 的期望值算不出来：{exc}")
            continue
        if expected != value:
            problems.append(
                f"[期望值不对] {rel} `{numeral}{quantifier}` 写死的是 {value}，"
                f"产品常量现算是 {expected}（{entry['expect']}）—— 页面会继续印旧数")
        text = str(entry.get("literal") or "")
        live = [h for h in hits
                if h.file == rel and h.numeral == numeral and h.quantifier == quantifier
                and text in h.literal]
        if not live:
            problems.append(
                f"[僵尸登记] {rel} `{numeral}{quantifier}` 在源码里找不到那句 `{text}`"
                f"（改成插值了就删掉这一条登记）")
    return problems


# ====================================================================== 判据本体
def test_every_visible_numeral_is_interpolated_or_declared() -> None:
    """① 现盘扫描：每条命中必须是 `{…}` 插值或在登记表里（否则红，逐条打印）。"""
    hits = _hits()
    assert len(hits) >= MIN_HITS, (
        f"只扫到 {len(hits)} 条数词主张（下限 {MIN_HITS}）—— 装置坏了，"
        "不是'页面没有写死的数'")
    problems = _check(hits, _registry())
    assert not problems, (
        "页面上的数词既不是插值、也没有登记现算来源（像 lint 一样逐条可修）：\n  "
        + "\n  ".join(problems))


def test_each_declared_numeral_recomputes_from_the_product() -> None:
    """② 每条登记都现算一遍：期望值 = 产品常量，且那句字面量还在源码里。"""
    problems = _expected_problems(_registry(), _hits())
    assert not problems, (
        "登记表的期望值与产品常量 / 源码对不上：\n  " + "\n  ".join(problems))


def test_the_registry_explains_why_each_number_may_be_written_down() -> None:
    """③ 登记表不许空、不许只手抄数字：每条都要有 `why` 与一个现算来源。"""
    registry = _registry()
    assert len(registry) >= 10, (
        f"登记表只有 {len(registry)} 条 —— 低于 10 条时这道门等于没开")
    for key, entry in registry.items():
        expect = entry.get("expect") or {}
        assert str(expect.get("kind") or ""), f"{key} 的 expect 没有 kind"
        assert str(entry.get("why") or ""), f"{key} 没有写清'为什么这个数可以写死'"


# ====================================================================== 反真空
def test_a_wrong_expected_value_turns_red() -> None:
    """反真空（改期望值）：把一条登记的期望值改成错的 ⇒ 判据必红。"""
    registry = dict(_registry())
    key = sorted(registry)[0]
    broken = dict(registry[key])
    broken["expect"] = {"kind": "py", "module": "agentflow.webui.readers",
                        "attr": "ROSTER_NODES_MAX", "transform": "value"}
    registry[key] = broken
    problems = _expected_problems(registry, _hits())
    assert any("[期望值不对]" in line for line in problems), (
        f"期望值改错了却没有报'期望值不对'（判据真空）：{problems}")


def test_the_hardcoded_family_literal_is_caught() -> None:
    """① 的原形（`git show HEAD` 的 `Obligations.tsx:59`）：`empty="这三族…"`。

    这一天挖出的第一类反例：产品已经有四族（HANDOFF_PREFIX 是第四族），页面还
    写「三族」。判据不读历史、只读形态 —— 一句不带插值的「数词 + 量词」就是
    一条计数主张，没登记就算违规。这条用例证明扫描器真的抓得到它（不是只抓登记过的）。
    """
    synthetic = {
        "ui/src/components/Obligations.tsx":
            '<p empty="这三族的板项都收口了（读到了，里面是 0 行）。" />',
    }
    hits = NC.scan_page(synthetic)
    assert [(h.numeral, h.quantifier) for h in hits] == [("三", "族")], (
        f"① 的旧字面量没有被抓成数词主张：{hits}")


def test_turning_a_literal_into_an_interpolation_stops_the_hit() -> None:
    """反真空（改字面量）：把一条写死的字面量改成 `{插值}` ⇒ 它不再命中。"""
    sources = NC.ui_sources()
    hit = next(h for h in _hits() if not h.interpolated)
    raw = sources[hit.file]
    needle = f"{hit.numeral}{hit.quantifier}"
    offsets = _occurrence_lines(raw, needle)
    assert offsets, f"扫描面里找不到 `{needle}`（装置坏了）：{hit.file}"
    offset = min(offsets, key=lambda pos: abs(raw.count("\n", 0, pos) + 1 - hit.line))
    mutated = raw[:offset] + "{computed}" + raw[offset + len(needle):]
    sources[hit.file] = mutated
    after = NC.scan_page(sources)
    still = [h for h in after
             if h.file == hit.file and h.numeral == hit.numeral
             and h.quantifier == hit.quantifier
             and h.line == raw.count("\n", 0, offset) + 1]
    assert not still, f"改成插值之后仍然命中：{hit.file}:{hit.line} {needle}"


def _occurrence_lines(raw: str, needle: str) -> list[int]:
    """`needle` 在 `raw` 里每次出现的字符偏移（用来挑离命中行最近的那一次）。"""
    out: list[int] = []
    start = raw.find(needle)
    while start != -1:
        out.append(start)
        start = raw.find(needle, start + 1)
    return out
