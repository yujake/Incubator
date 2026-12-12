# -*- coding: utf-8 -*-
"""判据：说明页（`ui/src/pages/Help.tsx`）不许再出现已删的词表。

## 这条判据守什么（2026-12-12，业主：「内容存在过时，请更新」）

两处词表在 2026-12 改过，页面如果还按旧口径写，读者会按旧口径读盘：

1. 用量归口只剩 `summon` / `extract` / `reason` 三档；`experiment` / `search` /
   `review` 已从 `schema.USAGE_SCOPES` 里删掉。页面若把这三个词当"归口"列出来
   ⇒ 红。
2. 副作用轴已是四档：`none` / `read` / `write_own` / `write_local`；它此前是
   三取值（少 `write_own`）。页面若按旧三档写 ⇒ 红。

## 为什么扫"渲染文本"而不是只扫源码

它的对象是"读者在页面上看见的那几句"，不是"源码里恰好有哪几个字符"。所以先把
注释剥掉，再把 JSX 文本节点、字符串字面量、模板字面量都摊成一段文本，然后在
`副作用` / `归口` 这两个话题的窗口里判。窗口而不是全文：页面别处还会合法地出现
`review 六态`（验收）与 `out/experiments/`（产物落点）—— 它们是别的话题的词，
不是"用量归口"。

## 两层正控 + 一条反真空（三层都有）

- 正控一：真页面的"归口"窗口里，三个现取值都在，三个已删词一个都不在；
- 正控二：真页面的"副作用"窗口里，四档都在；
- 反真空：把两类旧说法塞回一页夹具 ⇒ 同一套函数必须各报一条。
  没有这一半，"页面里没有旧词"可能只是"扫描什么都没读到"。
"""
from __future__ import annotations

import pathlib
import re

REPO = pathlib.Path(__file__).resolve().parents[1]
HELP = REPO / "ui" / "src" / "pages" / "Help.tsx"

#: 已经删掉的三个用量归口（`schema.USAGE_SCOPES` 里不再有它们）。
DELETED_USAGE_SCOPES: tuple[str, ...] = ("experiment", "search", "review")
#: 现在的三个归口（由 `schema.USAGE_SCOPES` 管；这里只作为"窗口里必须有"的名单）。
LIVE_USAGE_SCOPES: tuple[str, ...] = ("summon", "extract", "reason")
#: 现在的副作用轴（`agentspec.SIDE_EFFECTS`）。
LIVE_SIDE_EFFECTS: tuple[str, ...] = ("none", "read", "write_own", "write_local")

_BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.S)
_LINE_COMMENT = re.compile(r"^[ \t]*//.*$", re.M)
_STRING = re.compile(r'"((?:[^"\\]|\\.)*)"')
_TEMPLATE = re.compile(r"`([^`]*)`")
_JSX_TEXT = re.compile(r">([^<>{}]+)<")
_ENTITY = (("&lt;", "<"), ("&gt;", ">"), ("&quot;", '"'), ("&amp;", "&"))

#: 话题窗口：一句话的定义/列表落在"这个词附近"，不看全文（全文有别的合法用法）。
_WINDOW = 120


def rendered_text(source: str) -> str:
    """把一份 TSX 摊成"读者能看见的那段话"（注释剥掉、标签剥掉、实体还原）。

    只取三类可见面：JSX 文本节点、双引号字符串、模板字符串。函数名 / 类型名 /
    JSX 属性名都是标识符，不在这三类里 —— 于是"页面写了一个叫 experiment 的
    变量"不会被当成"页面上写着 experiment"。
    """
    text = _LINE_COMMENT.sub("", _BLOCK_COMMENT.sub("", source))
    parts: list[str] = []
    parts.extend(m.group(1) for m in _STRING.finditer(text))
    parts.extend(m.group(1) for m in _TEMPLATE.finditer(text))
    # JSX 文本要在剥字符串之前取：字符串里的 `>`/`<` 不该被当成标签。
    parts.extend(m.group(1) for m in _JSX_TEXT.finditer(text))
    out = " ".join(parts)
    for entity, real in _ENTITY:
        out = out.replace(entity, real)
    return re.sub(r"\s+", " ", out)


def _windows(text: str, word: str) -> list[str]:
    """`word` 每次出现处前后各 `_WINDOW` 个字符的窗口（按出现顺序）。"""
    out: list[str] = []
    start = text.find(word)
    while start != -1:
        out.append(text[max(0, start - _WINDOW): start + len(word) + _WINDOW])
        start = text.find(word, start + len(word))
    return out


def _deleted_token(word: str) -> re.Pattern[str]:
    """整词匹配：`search` 不算 `search_requests`，`review` 不算 `reviewed`。"""
    return re.compile(r"(?<![A-Za-z0-9_])" + re.escape(word) + r"(?![A-Za-z0-9_])")


def page_array(source: str, name: str) -> tuple[str, ...] | None:
    """读 `Help.tsx` 里 `const <name>: readonly string[] = [...]` 的取值（按顺序）。

    读不到（例如喂进来的是最小夹具，不是真页面）⇒ `None`，由调用方跳过这一层。
    真页面上这两张表一定在；`test_the_criterion_sees_both_topics_in_the_real_page`
    另有一条反真空，免得"读不到所以跳过"变成静默变绿。
    """
    marker = f"const {name}"
    if marker not in source:
        return None
    block = source[source.index(marker):]
    block = block[: block.index("];")]
    return tuple(re.findall(r'"([^"]+)"', block))


def _quote_window_problems(text: str) -> list[str]:
    """「归口」窗口：三个已删词一个都不许在（现取值由 `page_array` 单独核）。"""
    windows = _windows(text, "归口")
    if not windows:
        return ["页面里找不到「归口」这个说法 ⇒ 判据失去对象（删掉那一句不等于词表是对的）"]
    problems: list[str] = []
    for index, window in enumerate(windows, 1):
        for dead in DELETED_USAGE_SCOPES:
            if _deleted_token(dead).search(window):
                problems.append(
                    f"第 {index} 个「归口」窗口里出现了已删词 `{dead}`：{window.strip()[:120]!r}")
    return problems


#: 旧三档的显式写法。词表减去 `write_own` 之后就是这三项；四种分隔符都查。
#: 刻意不写 `none / read / write`：它是现词表的前缀（`write_own` / `write_local`
#: 都以 `write` 开头），会把它判成旧写法。
_STALE_EFFECT_FORMS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(r"(?<![A-Za-z0-9_])none\s*" + sep + r"\s*read\s*" + sep
               + r"\s*write_local(?![A-Za-z0-9_])")
    for sep in (r"/", r"、", r","))


def _side_effect_window_problems(text: str) -> list[str]:
    """「副作用」窗口：出现 `write_local` 而不见 `write_own` ⇒ 旧三档。"""
    windows = _windows(text, "副作用")
    if not windows:
        return ["页面里找不到「副作用」这个说法 ⇒ 判据失去对象"]
    problems: list[str] = []
    for index, window in enumerate(windows, 1):
        if ("none" in window and "read" in window and "write_local" in window
                and "write_own" not in window):
            problems.append(
                f"第 {index} 个「副作用」窗口里是旧三档（没有 `write_own`）："
                f"{window.strip()[:120]!r}")
    for pattern in _STALE_EFFECT_FORMS:
        hit = pattern.search(text)
        if hit is not None:
            problems.append(f"页面里还留着旧的三取值写法：{hit.group(0)!r}")
    return problems


def vocabulary_problems(source: str) -> list[str]:
    """页面那两张词表必须与现盘逐字一致（正控；不是只在窗口里"看见"就够）。"""
    problems: list[str] = []
    effects = page_array(source, "SIDE_EFFECTS")
    if effects is not None and effects != LIVE_SIDE_EFFECTS:
        problems.append(f"页面的 SIDE_EFFECTS 是 {effects}，现盘是 {LIVE_SIDE_EFFECTS}")
    scopes = page_array(source, "USAGE_SCOPES")
    if scopes is not None and scopes != LIVE_USAGE_SCOPES:
        problems.append(f"页面的 USAGE_SCOPES 是 {scopes}，现盘是 {LIVE_USAGE_SCOPES}")
    return problems


def deleted_vocab_problems(source: str) -> list[str]:
    """判据本体：`source` 里已删词表 / 旧三档副作用 = 红（空列表 = 干净）。"""
    text = rendered_text(source)
    problems = (_quote_window_problems(text) + _side_effect_window_problems(text)
                + vocabulary_problems(source))
    # 反真空：两个话题的现取值在渲染文本里必须真的出现过（否则"没有旧词"可能只是
    # "扫描什么都没读到"）。
    for name in LIVE_USAGE_SCOPES:
        if name not in text:
            problems.append(f"页面里读不到现归口 `{name}`（判据失去对象）")
    for name in LIVE_SIDE_EFFECTS:
        if name not in text:
            problems.append(f"页面里读不到副作用 `{name}`（判据失去对象）")
    return problems


# ====================================================================== 正控
def test_the_help_page_does_not_use_the_deleted_vocabularies() -> None:
    """正控：真页面的「归口」与「副作用」两处窗口都只写现盘词表。"""
    problems = deleted_vocab_problems(HELP.read_text(encoding="utf-8"))
    assert problems == [], problems


def test_the_page_lists_the_live_vocabularies_from_the_product() -> None:
    """正控（内容更新的另一半）：页面那几张词表逐字等于产品侧的现盘词表。

    这一条不是"没有旧词"那一半，而是"新词真的写进去了"：义务族 / 发签门槛 /
    身份列 / 错误桶 / 证据栏 / 首屏摘要行数都从产品常量现读，页面改歪一个就红。
    """
    from agentflow import agentspec, obligations, schema, settings
    from agentflow.webui import readers

    source = HELP.read_text(encoding="utf-8")

    assert page_array(source, "SIDE_EFFECTS") == agentspec.SIDE_EFFECTS
    assert page_array(source, "USAGE_SCOPES") == schema.USAGE_SCOPES

    families = tuple(prefix.rstrip("@") for prefix in (
        obligations.REGISTER_PREFIX,
        obligations.RESUBMIT_PREFIX,
        obligations.REGISTER_WAKE_PREFIX,
        obligations.HANDOFF_PREFIX,
    ))
    assert page_array(source, "OBLIGATION_FAMILIES") == families, (
        f"页面的义务族与产品前缀对不上：{page_array(source, 'OBLIGATION_FAMILIES')} / {families}")

    choices = page_array(source, "SIGN_STREAK_CHOICES")
    assert choices == settings.SIGN_STREAK_CHOICES, (
        f"页面的发签门槛取值与 settings.SIGN_STREAK_CHOICES 对不上：{choices}")
    default = re.search(r"const SIGN_STREAK_DEFAULT\s*=\s*(\d+)", source)
    assert default is not None and int(default.group(1)) == 3, (
        "发签门槛的缺省不是 3（settings.sign_streak_need 的 docstring 写的就是 3）")

    buckets = " / ".join(page_array(source, "ERROR_BUCKETS") or ())
    for word in ("真错误", "试错", "状态读数", "过程读数"):
        assert word in buckets, f"错误桶里没有 {word!r}：{buckets}"

    identity = page_array(source, "IDENTITY_STATES") or ()
    assert "有码" in identity
    assert readers._CODE_WORD_LEGACY in identity
    assert readers._CODE_WORD_NOT_RECORDED in identity
    assert any("读不到" in word for word in identity), identity

    assert len(page_array(source, "EVIDENCE_COLUMNS") or ()) == len(
        readers.EVIDENCE_COLUMN_KEYS), "证据栏数与 readers.EVIDENCE_COLUMN_KEYS 对不上"
    rows = re.search(r"const SUMMARY_ROWS\s*=\s*(\d+)", source)
    assert rows is not None and int(rows.group(1)) == int(readers.SUMMARY_ROWS), (
        "首屏摘要行数与 readers.SUMMARY_ROWS 对不上")


def test_the_criterion_sees_both_topics_in_the_real_page() -> None:
    """反真空（正控那一侧的输入）：两个话题真能读到，不是"窗口为空所以都过了"。"""
    text = rendered_text(HELP.read_text(encoding="utf-8"))
    assert _windows(text, "归口"), "真页面里读不到「归口」窗口"
    assert _windows(text, "副作用"), "真页面里读不到「副作用」窗口"
    for scope in LIVE_USAGE_SCOPES:
        assert scope in text, f"真页面里读不到现归口 `{scope}`"
    for effect in LIVE_SIDE_EFFECTS:
        assert effect in text, f"真页面里读不到副作用 `{effect}`"


# ====================================================================== 反真空
def test_injecting_both_old_claims_turns_red() -> None:
    """反真空：把两类旧说法塞回一页夹具 ⇒ 同一套函数必须各报一条。

    夹具是一段最小 TSX（不是真页面），两条旧说法分别对应业主点名的两处：
    - 「用量归口：summon / extract / reason / experiment / search / review」；
    - 「副作用三档：none / read / write_local」。
    """
    fixture = """
    export function Fixture() {
      return (
        <div>
          <p>用量归口：summon / extract / reason / experiment / search / review。</p>
          <p>副作用三档：none / read / write_local。</p>
        </div>
      );
    }
    """
    problems = deleted_vocab_problems(fixture)
    assert any("experiment" in p for p in problems), problems
    assert any("search" in p for p in problems), problems
    assert any("review" in p for p in problems), problems
    assert any("write_own" in p for p in problems), problems


def test_dropping_write_own_from_the_real_page_turns_red() -> None:
    """反真空（真文件）：把真页面里的 `write_own` 删掉 ⇒ 副作用那一层必红。"""
    raw = HELP.read_text(encoding="utf-8")
    assert deleted_vocab_problems(raw) == []
    stripped = raw.replace("write_own", "")
    assert stripped != raw, "夹具前提：真页面里点着 `write_own`"
    problems = deleted_vocab_problems(stripped)
    assert any("write_own" in p for p in problems), problems


def test_a_legitimate_word_that_contains_search_is_not_flagged() -> None:
    """边界：`search_requests` / `reviewed` 是别的话题的词，不算"归口里写了 search"。"""
    fixture = """
    <p>证据链的栏：检索请求（`search_requests`）与 reviewed 位。</p>
    <p>用量归口：summon / extract / reason。</p>
    <p>副作用轴：none / read / write_own / write_local。</p>
    """
    assert deleted_vocab_problems(fixture) == []
