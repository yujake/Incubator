# -*- coding: utf-8 -*-
"""说明页里每个数字、每条命令、每个键名都要能追到代码（`ui/src/pages/Help.tsx`）。

## 为什么还要这一份（`tests/test_webui_help_is_current.py` 已经在守五条）

那一份守的是"说明页有没有讲到"（名册 / 三态 / 退出码 / 预算 / 写面各一句）。它守不住
"讲的那句话里的数字还是不是真的"：2026-10-24（D-50）实测到两簇集体过期 —— 角色
十变十一（L 于 2026-10-22 新设）、写面七条 POST 变八条（`POST /api/cache/warm` 上线）。
两处都是"句子结构没变、数字变了"，于是那五条文本级判据全绿。

这一份按四层守，每层都有自己的反真空：

| 层 | 它守什么 | 改坏之后长什么样 |
|---|---|---|
| 1 数字 | 页面里每个"数字 + 量词"的断言，都能追到一处现算的代码读数 | 页面写"九张卡"而 `ARTIFACT_CARDS` 是十张 |
| 2 命令 | 页面里每条示例命令都能被 `cli.build_parser()` 解析；`--root` 那句抱怨与真实行为同源 | 页面写着一条不存在的子命令 |
| 3 键名 | 页面点名的每个键都在对应接口的声明里（`readers._TS_TYPES` / `state._TS_TYPES`） | 页面写 `upsertz` 而接口里叫 `upserts` |
| 4 反真空 | 把某个数字改错、把某条命令改成不存在的子命令、把某个键名改歪，前三层必须各自红 | 判据是一枚橡皮图章 |

## 数字对 ≠ 栏名对（第 1 层的同族补丁）

第 1 层只核「八栏」那个数字：把八栏写成七名它照样全绿。2026-11-14 的现场就是这一种 ——
`documents`（稿件台账）补进了证据面（`8a70fce3`），说明页那一句的名单还是原来那七个，
只有「七栏」这个数字变了。于是这一份另有一条栏名判据（`_evidence_name_problems`）：
它把那一句里列出的名字逐个对上 `EvidenceView` 的数据键与 `Evidence.tsx` 的卡片标题，
并且配着"只改数字、不改名单 ⇒ 必红"的负控。

## 两条口径

一是"一"不参与第 1 层：它是量词（"一个父一份名册"），不是计数；`0` 与 `1` 同理，除了
表里逐条登记的那些。二是"页面自己的结构"也算代码：`六格读数` 这一格的真值就是那张卡里
`<b>` 的个数，`两处待答` 的真值就是 `Home.tsx` 里出现"全局待答清单"的处数 —— 它们
不从后端来，但仍然是"改一处而另一处不动就会红"的可计算读数。
"""
from __future__ import annotations

import contextlib
import inspect
import io
import pathlib
import re
import tempfile
from dataclasses import dataclass
from typing import Callable

from agentflow import capabilities
from agentflow import cli
from agentflow import closing as CL
from agentflow import evidencebits as EB
from agentflow import reviewaccept
from agentflow import schema
from agentflow import secretary
from agentflow import specs as SP
from agentflow import verifications as VR
from agentflow import stopctl
from agentflow.webui import readers
from agentflow.webui import state as state_mod
from agentflow.webui import writes

#: 交付包根（`agentflow/`）。
REPO = pathlib.Path(__file__).resolve().parents[1]
HELP = REPO / "ui" / "src" / "pages" / "Help.tsx"
MAIN = REPO / "ui" / "src" / "main.tsx"
ARTIFACTS = REPO / "ui" / "src" / "pages" / "Artifacts.tsx"
EVIDENCE = REPO / "ui" / "src" / "pages" / "Evidence.tsx"
MACHINE = REPO / "ui" / "src" / "pages" / "Machine.tsx"
HOME = REPO / "ui" / "src" / "pages" / "Home.tsx"

_BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.S)
_LINE_COMMENT = re.compile(r"^[ \t]*//.*$", re.M)
#: 只剥行内标签、不剥带 `title=` 的那些：卡片标题里的"六格""六档"也是断言。
_INLINE_TAG = re.compile(r"</?span[^>]*>|</?b>")


def _squash(text: str) -> str:
    """去掉所有空白（"10 条" 与 "10条" 是同一个断言，比对时不该差一个空格）。"""
    return re.sub(r"\s+", "", text)


def _strip_comments(text: str) -> str:
    """剥掉注释（注释不上屏，写在注释里的事实不算数）。"""
    return _LINE_COMMENT.sub("", _BLOCK_COMMENT.sub("", text))


def _unescape(text: str) -> str:
    for entity, real in (("&lt;", "<"), ("&gt;", ">"), ("&amp;", "&"), ("&quot;", '"')):
        text = text.replace(entity, real)
    return text


def _plain(text: str) -> str:
    """上屏正文的近似：注释剥掉、行内标签剥掉、实体还原、横向空白压成一个空格。"""
    return re.sub(r"[ \t]+", " ", _unescape(_INLINE_TAG.sub("", _strip_comments(text))))


# ====================================================================== 1 数字断言
#: 数字 + 量词。量词表要包含页面真用到的那些（"态"也在内：三态是断言）。
_MEASURES = "个|页|张|档|条|位|格|层|种|栏|项|步|字|笔|段|遍|处|次|名|分|列|块|节|套|态"
_NUMBER_ASSERTION = re.compile(
    r"(?<![0-9A-Za-z-])((?:\d+)|[一二两三四五六七八九十]{1,4})\s*(" + _MEASURES + r")")

#: 中文数字（够用即可：这一页最大的数是 160，量词前的数没有超过 500 的）。
_CN_DIGIT = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5,
             "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}


def _int_of_numerals(text: str) -> int | None:
    """把 `"9"` / `"九"` / `"十一"` / `"160"` 读成整数（读不出返回 None）。"""
    text = text.strip()
    if text.isdigit():
        return int(text)
    if not text or any(ch not in _CN_DIGIT for ch in text):
        return None
    if text == "十":
        return 10
    if "十" in text:
        head, _, tail = text.partition("十")
        head_v = 1 if head == "" else (_CN_DIGIT[head] if len(head) == 1 else None)
        tail_v = 0 if tail == "" else (_CN_DIGIT[tail] if len(tail) == 1 else None)
        if head_v is None or tail_v is None:
            return None
        return head_v * 10 + tail_v
    return _CN_DIGIT[text] if len(text) == 1 else None


def _declared(module: str, interface: str) -> tuple[str, ...]:
    """契约里的那一个接口声明了哪些键（`readers._TS_TYPES` / `state._TS_TYPES`）。"""
    table = readers._TS_TYPES if module == "readers" else state_mod._TS_TYPES
    for name, _source, fields in table:
        if name == interface:
            return tuple(f[0] for f in fields)
    raise AssertionError(f"{module} 里没有接口 {interface!r}：这张契约表是键名的唯一真身")


# ---------------------------------------------------------------- 后端读数（现算）
def _roles(_raw: str) -> int:
    """角色数：`capabilities.CAPABILITIES` 的键数（并与 `specs` 与 `schema.ROLES` 交叉对账）。"""
    got = len(capabilities.CAPABILITIES)
    assert got == len(SP.builtin_specs()), "两层角色表不同数了（声明与动作表分家）"
    assert got == len(schema.ROLES) + 1, "角色数应等于 schema.ROLES 加上主控"
    return got


def _pages(_raw: str) -> int:
    """路由总数：`main.tsx` 的 `ROUTES` 条数（客户端路由的唯一真身）。"""
    text = MAIN.read_text(encoding="utf-8")
    block = text[text.index("export const ROUTES"):]
    return len(re.findall(r'"[^"]+"', block[: block.index("] as const")]))


def _nav_pages(_raw: str) -> int:
    """顶部导航的页面数：`main.tsx` 的 `NAV` 条数（`/run/:sid` 不在导航里）。

    2026-12-12：说明页原来把 `ROUTES` 的条数当"页面数"，于是把 `/run/:sid`
    也数成一页（页面上两个页数口径自相矛盾：导航 9 条 vs 路由 10 条）。现在的口径是"导航页"
    （`NAV`），`/run/:sid` 从首页的会话概览点进来 —— 路由总数仍由 `_pages` 管，
    下面 `_help_pages` 同时断言 `NAV + 1 == ROUTES`，免得两张表偷偷分家。
    """
    text = MAIN.read_text(encoding="utf-8")
    block = text[text.index("const NAV"):]
    block = block[: block.index("];")]
    return len(re.findall(r'^\s*\{ path: "', block, re.M))


def _pages_besides_this(_raw: str) -> int:
    """「旁边几页」：导航页总数减去本页那一格。"""
    return _nav_pages(_raw) - 1


def _help_pages(_raw: str) -> int:
    """`Help.tsx` 自己那张 `PAGES` 表的条数（页面上 `{PAGES.length}` 由它现算）。

    为什么要从 Help 自己读、再与 `main.tsx` 的 `NAV` 对：页面写的是
    `{PAGES.length}`，它的值来自这张表；而"导航里有几页"的唯一真身是 `NAV`。
    两者不同数 ⇒ 页面会把一个错的页数显示出来，所以这里当场断言相等；
    同时断言 `NAV + 1 == ROUTES`（多出来的那一格就是不在导航里的 `/run/:sid`）。
    """
    text = _raw
    block = text[text.index("const PAGES"):]
    block = block[:block.index("];")]
    got = len(re.findall(r'^\s*page: "', block, re.M))
    assert _nav_pages(_raw) + 1 == _pages(_raw), (
        f"main.tsx 的 NAV 有 {_nav_pages(_raw)} 条、ROUTES 有 {_pages(_raw)} 条 —— "
        "两者应当只差 /run/:sid 那一格")
    assert got == _nav_pages(_raw), (
        f"Help.tsx 的 PAGES 有 {got} 行，而 main.tsx 的 NAV 有 {_nav_pages(_raw)} 条 "
        "⇒ 页面上 {PAGES.length} 会印出一个与导航表不同的数")
    return got


def _help_roles(_raw: str) -> int:
    """`Help.tsx` 的 `ROLES` 条数（页面上 `{ROLES.length}` 由它现算）。

    与 `_roles()`（`capabilities.CAPABILITIES` 的键数）对账：页面上的角色数
    必须等于权限面里真有几个角色。2026-12-12 之前页面写死"十一个"，而清单
    `A–H、V、L、M` 本身就是十一 —— 写死的那个数没人核，所以把它改成现算。
    """
    text = _raw
    block = text[text.index("const ROLES"):]
    block = block[: block.index("];")]
    return len(re.findall(r'"[A-Z]"', block))


def _help_summary_rows(_raw: str) -> int:
    """`Help.tsx` 的 `SUMMARY_ROWS` 字面值（证据面首屏摘要每栏给多少行）。"""
    text = _raw
    got = re.search(r"const SUMMARY_ROWS\s*=\s*(\d+)", text)
    assert got is not None, "Help.tsx 里读不到 `const SUMMARY_ROWS`"
    return int(got.group(1))


def _help_evidence_columns(_raw: str) -> int:
    """`Help.tsx` 的 `EVIDENCE_COLUMNS` 条数（页面上 `{EVIDENCE_COLUMNS.length}` 用它）。"""
    text = _raw
    block = text[text.index("const EVIDENCE_COLUMNS"):]
    block = block[: block.index("];")]
    return len(re.findall(r'"[^"]+"', block))


def _help_artifact_cards(_raw: str) -> int:
    """`Help.tsx` 的 `ARTIFACT_CARDS` 字面值（产物页卡片数）。"""
    text = _raw
    got = re.search(r"const ARTIFACT_CARDS\s*=\s*(\d+)", text)
    assert got is not None, "Help.tsx 里读不到 `const ARTIFACT_CARDS`"
    return int(got.group(1))


def _summary_rows(_raw: str) -> int:
    """后端 `readers.SUMMARY_ROWS` 的当前值。"""
    return int(readers.SUMMARY_ROWS)


def _help_auth_layers(_raw: str) -> int:
    """`Help.tsx` 的 `AUTH_LAYERS` 条数（页面上 `{AUTH_LAYERS.length}` 由它现算）。

    与 `_auth_layers()`（`writes.authorize` 里那几道闸）对账：页面插值的层数
    必须等于真授权链的层数，两边差一层就是"页面说四层、真身三层"。
    """
    text = _raw
    block = text[text.index("const AUTH_LAYERS"):]
    block = block[:block.index("];")]
    got = len(re.findall(r'^\s*"', block, re.M))
    assert got == _auth_layers(_raw), (
        f"Help.tsx 的 AUTH_LAYERS 有 {got} 项，而 writes.authorize 有 "
        f"{_auth_layers(_raw)} 层 ⇒ 页面上 {{AUTH_LAYERS.length}} 会印错")
    return got


def _artifact_cards(raw: str) -> tuple[str, ...]:
    text = ARTIFACTS.read_text(encoding="utf-8")
    block = text[text.index("export const ARTIFACT_CARDS"):]
    return tuple(re.findall(r"^\s*(\w+):", block[: block.index("} as const")], re.M))


def _card_count(raw: str) -> int:
    return len(_artifact_cards(raw))


def _spots_ordinal(raw: str) -> int:
    """「第九张是实验产物的落点」里的那个序数（`spots` 在表里的位次）。"""
    cards = _artifact_cards(raw)
    assert "spots" in cards, "ARTIFACT_CARDS 里没有 spots 那一张了"
    return cards.index("spots") + 1


#: 证据面顶层里「不是栏」的那几格：三态头、理由、读侧的说明，以及分页读数。
#:
#: `store_problems` 是"这一次读盘踩到什么"的一句说明，不是一行数据；`rows_*` 四格是
#: `readers.page_columns()` 写回的"这一次给了多少行"（`rows_mode` / `rows_limit` /
#: `rows_offset` / `rows_total`）。它们都不是"证据链有几栏"。
_EVIDENCE_NON_COLUMNS = {"tri", "reason", "store_problems"}


def _evidence_column_keys() -> list[str]:
    """`EvidenceView` 里"一栏 = 一个行数组"的那些键（按声明顺序）。

    口径从 `_TS_TYPES` 现算，不手抄键名：栏的形状是 `XxxRow[]`（一行一条）；
    分页四格是标量 / `Record<string, number>`，三态头与说明也不是行数组。这里读的是
    声明里的类型串（`f[1]`），不是另抄一份名单 —— 加一栏（`FooRow[]`）会自动进来，
    加分页读数（标量）不会。
    为什么按形状而不按"除三态之外的键"：2026-11-21 AUDIT F12 给证据面加了分页四格，
    旧写法把它们数成四栏 —— 页面写「八栏」反而被判成 12 栏红掉（那是判据没跟上设计：
    `EvidenceView` 的声明自己写着「证据链八栏」，`Evidence.tsx` 也只挂八张栏卡片）。
    """
    for name, _source, fields in readers._TS_TYPES:
        if name == "EvidenceView":
            return [str(f[0]) for f in fields
                    if str(f[1]).endswith("[]") and str(f[0]) not in _EVIDENCE_NON_COLUMNS]
    raise AssertionError("`readers._TS_TYPES` 里没有 EvidenceView：这张契约表是键名的唯一真身")


def _evidence_columns(_raw: str) -> int:
    """证据链的栏数：`EvidenceView` 里形状是行数组（`XxxRow[]`）的那些数据键。"""
    return len(_evidence_column_keys())


#: 证据面那一句里列举的栏名：`EvidenceView` 的数据键 → 页面上给它起的名字。
#:
#: 顺序 = 卡片在 `Evidence.tsx` 里挂出的顺序（`documents` 在声明里排第 4，卡片却挂在
#: 「H 审校发现」之后 —— 一句里的次序跟着卡片走，不跟声明走）。
_EVIDENCE_COLUMN_NAMES: dict[str, str] = {
    "statements": "命题",
    "conjectures": "猜想",
    "experiments": "实验",
    "review_findings": "H 审校发现",
    "documents": "稿件台账",
    "relations": "引文回验",
    "verifications": "证明级验证",
    "secretary": "秘书决策",
    # 2026-12-11（C-4）：C 的主产出 `analysis_reports` 接进了证据面（第九栏），
    # 页面上的卡片挂在最后一张。
    "analysis_reports": "分析报告",
    # 2026-12-11（审计 `temp/audit-de/REPORT.md` §1.4）：D 的两张自写表接进证据面
    # （第十、十一栏），卡片同序挂在最后。
    "research_questions": "研究问题",
    "search_requests": "检索请求",
}

_EVIDENCE_ROW = re.compile(r'page:\s*"证据链[^"]*".*?answers:\s*(.*?)\n\s*\},', re.S)
_EVIDENCE_PAREN = re.compile(r"（[^（）]*）")


def _evidence_paragraph(raw: str) -> str:
    """说明页「证据链」那一行的 `answers` 正文（TS 的字符串拼接展开成一段、空白压掉）。"""
    got = _EVIDENCE_ROW.search(raw)
    assert got is not None, "说明页里找不到「证据链（/evidence）」那一行的 answers"
    parts = re.findall(r'"((?:[^"\\]|\\.)*)"', got.group(1))
    assert parts, "证据链那一行的 answers 读不出字符串字面量"
    return _squash(_plain("".join(parts)))


def _evidence_names(raw: str) -> list[str]:
    """那一句里列出的栏名（按出现顺序）：破折号之前那一段，剥掉括号注解后按「、」切。"""
    text = _evidence_paragraph(raw)
    head, sep, _tail = text.partition("——")
    assert sep, f"证据链那一句里找不到破折号，读不出栏名列表：{text!r}"
    return [name for name in _EVIDENCE_PAREN.sub("", head).split("、") if name]


def _evidence_column_cards() -> list[tuple[str, str]]:
    """`Evidence.tsx` 里 `ColumnShell` 挂出的栏卡片：`(卡片标题, 数据键)`（按挂出顺序）。

    口径是「栏卡片」= `<ColumnShell …>` 那一个骨架组件，不是文件里所有带 `title=`
    的元素：2026-12-11 的逐栏骨架把空态说明写成 `<span class="tri-reason"
    title="盘上没写（…）">`，按 `title="…"` 全集扫会把空态当成栏（实测 15 张）。
    `keyName` 是这张卡片接的 `EvidenceView` 数据键 —— 用它把"卡片"与"栏"对上，
    不再只靠中文标题的字符串缘分。
    """
    text = EVIDENCE.read_text(encoding="utf-8")
    start = text.find("export function Evidence()")
    assert start >= 0, "`Evidence.tsx` 里找不到 `export function Evidence()`"
    out: list[tuple[str, str]] = []
    for body in re.findall(r"<ColumnShell\b(.*?)>", text[start:], re.S):
        title = re.search(r'title="([^"]+)"', body)
        key = re.search(r'keyName="([^"]+)"', body)
        assert title is not None and key is not None, (
            f"`Evidence.tsx` 的 ColumnShell 少 title / keyName：{body[:120]!r}")
        out.append((title.group(1), key.group(1)))
    return out


def _evidence_card_titles() -> list[str]:
    """`Evidence.tsx` 里 `Evidence()` 挂出的栏卡片标题（按挂出顺序；整面那张不算一栏）。"""
    return [t for t, _key in _evidence_column_cards() if t != "证据链"]


def _evidence_name_problems(raw: str) -> list[str]:
    """第 1 层续：那一句列出的栏名必须逐栏对上代码与卡片（数字对 ≠ 栏名对）。

    为什么单开一条：`_evidence_columns` 只核「八栏」那个数字 —— 把八栏写成七名它照样
    绿。2026-11-14 的现场就是这一种：`documents`（稿件台账）补进了证据面，说明页那一
    句的名单还是原来那七个。只改数字等于按住症状，判据得能看见"写八栏、列七名"。
    """
    problems: list[str] = []
    keys = _evidence_column_keys()
    unknown = sorted(set(_EVIDENCE_COLUMN_NAMES) ^ set(keys))
    if unknown:
        problems.append(f"栏名清单与 `EvidenceView` 的数据键对不上：{unknown}"
                        "（加了一栏就要在这里也加一个页面上叫得出来的名字）")
        return problems
    want = list(_EVIDENCE_COLUMN_NAMES.values())
    got = _evidence_names(raw)
    # 空格不敏感：`_evidence_names` 取的是那一句里按「、」切出来的原文，而页面里
    # 「H 审校发现」带一个空格、`_squash` 之后是「H审校发现」—— 名字的对错不该由
    # 一个排版空格决定（次序与逐字仍由下面的顺序比较钉住）。
    if [_squash(one) for one in got] != [_squash(one) for one in want]:
        problems.append(f"证据链那一句列出的栏名对不上：页面 {got} / 应有 {want}")
    titles = _evidence_card_titles()
    if len(titles) != len(want):
        problems.append(
            f"`Evidence.tsx` 挂了 {len(titles)} 张栏卡片（应有 {len(want)} 张）：{titles}")
        return problems
    # 卡片接的那一格（`keyName`）必须正好是 `EvidenceView` 的栏键：多一张、少一张、
    # 或者某一张接错了栏，都在这里红 —— 只看中文标题认不出"卡片挂到了错的数据上"。
    cards = _evidence_column_cards()
    card_keys = [key for _title, key in cards if key in set(keys)]
    if sorted(card_keys) != sorted(keys):
        problems.append(
            f"`Evidence.tsx` 的栏卡片接的键与 `EvidenceView` 对不上：卡片 {card_keys} / 应有 {keys}")
        return problems
    if len(got) != len(titles):
        # 名单的个数已经对不上（上面那条），逐个对位只会再报一串错位的噪声。
        return problems
    for name, title in zip(got, titles):
        head = title.split("（")[0]
        # 空格不敏感（与上面那句名单的比较同一口径）：页面写「H 审校发现」、
        # 卡片头也写「H 审校发现」，`_squash` 之后两边都是「H审校发现」。
        name_sq, head_sq = _squash(name), _squash(head)
        if name_sq not in head_sq and head_sq not in name_sq:
            problems.append(f"栏名 {name!r} 在卡片标题 {title!r} 里认不出来"
                            "（名字要么是标题主干，要么是它的一段）")
    return problems


def _bit_names(_raw: str) -> int:
    return len(EB.BIT_NAMES)


def _quote_tiers(_raw: str) -> int:
    return len(EB.QUOTE_STATES)


def _criteria(_raw: str) -> int:
    return len(reviewaccept.CRITERIA)


def _auxiliary(_raw: str) -> int:
    return len(reviewaccept.AUXILIARY_SIGNALS)


def _verdict_words(_raw: str) -> int:
    """验收判据那三档：`reviewaccept` 里真出现过 pass / fail / unknown 三个字面量。"""
    src = inspect.getsource(reviewaccept)
    got = [w for w in ("pass", "fail", "unknown") if f'"{w}"' in src]
    assert len(got) == 3, f"验收判据的三档词在 reviewaccept 里不全了：{got}"
    return len(got)


def _exit_tiers(_raw: str) -> int:
    return len(set(cli.EXIT_CODE_BY_STOP.values()))


def _autonomy_extras(_raw: str) -> int:
    """多轮路径比单趟多出来的形态：`rounds` 一档 + `AUTONOMY_ONLY_EXIT_CODE` 那几档。"""
    return len(cli.AUTONOMY_ONLY_EXIT_CODE) + 1


def _post_routes(_raw: str) -> int:
    """写面子表里的 POST 条数（`writes.ROUTES` 是唯一真身，缓存那两条也并进来了）。"""
    return len([r for r in writes.ROUTES if r[0] == "POST"])


def _api_post_routes(_raw: str) -> int:
    """写面子表里挂在 `/api/` 下的 POST 条数（`/answer` 不进那张矩阵）。"""
    return len([r for r in writes.ROUTES if r[0] == "POST" and r[1].startswith("/api/")])


#: 授权矩阵的四层各有一个代码落点（少一层这个数就变）。
_AUTH_LAYER_MARKERS = ("_source_of", "_csrf_ok", "allow_writes", "settings_write")


def _auth_layers(_raw: str) -> int:
    src = inspect.getsource(writes.authorize)
    missing = [m for m in _AUTH_LAYER_MARKERS if m not in src]
    assert not missing, f"授权矩阵里读不到这几层了：{missing}"
    return len(_AUTH_LAYER_MARKERS)


def _tri_words() -> tuple[str, ...]:
    return (readers.TRI_COMPUTED, readers.TRI_UNREADABLE, readers.TRI_NOT_APPLICABLE)


def _tri_count(_raw: str) -> int:
    return len(_tri_words())


def _tri_null_tiers(_raw: str) -> int:
    """计数栏是 null 的那几档（`unreadable` / `not_applicable`，都不是 computed）。"""
    return len([w for w in ("unreadable", "not_applicable") if w in _tri_words()])


def _live_answer_tiers(_raw: str) -> int:
    """在飞面 answer 那三档：`stopctl.running_loops` 给"有 / 没有"，读不出来那一档在
    `readers.live_face` 里补"没查成"。三处都在，这个数才是 3。"""
    src = inspect.getsource(stopctl.running_loops) + inspect.getsource(readers.live_face)
    got = [w for w in ("有", "没有", "没查成") if f'"{w}"' in src]
    assert len(got) == 3, f"在飞面那三档词不全了：{got}"
    return len(got)


def _inbox_tiers(_raw: str) -> int:
    """收件箱三格：`RosterInbox` 里那三个计数键都在声明里才算。"""
    declared = _declared("readers", "RosterInbox")
    got = [f for f in ("unread", "seen_not_acked", "open_total") if f in declared]
    assert len(got) == 3, f"收件箱那三格在契约里不全了：{got}"
    return len(got)


def _unread_pair(_raw: str) -> int:
    """并进"前两格"的那两格：`unread` 与 `seen_not_acked`。"""
    declared = _declared("readers", "RosterInbox")
    return len([f for f in ("unread", "seen_not_acked") if f in declared])


def _ledger_pair(_raw: str) -> int:
    """台账那两格：`upserts` 与 `commit_markers`（都在 `LedgerReading` 里）。"""
    declared = _declared("state", "LedgerReading")
    return len([f for f in ("upserts", "commit_markers") if f in declared])


def _coverage_numbers(_raw: str) -> int:
    """名册底下"对账"那一行摆在一起的几个数（`RosterCoverage`）。"""
    return len(_declared("readers", "RosterCoverage"))


def _two_counts(_raw: str) -> int:
    """两种条数：会话自己的 `events_seen` 与工作区的 `upserts`（各在自己的接口里）。"""
    got = []
    if "events_seen" in _declared("state", "SessionRow"):
        got.append("events_seen")
    if "upserts" in _declared("state", "LedgerReading"):
        got.append("upserts")
    assert len(got) == 2, f"两种条数那两格在契约里不全了：{got}"
    return len(got)


def _two_lean_facts(_raw: str) -> int:
    declared = _declared("readers", "MachineView")
    got = [f for f in ("lean_enabled", "lean_ready") if f in declared]
    assert len(got) == 2, f"Lean 那两条独立事实在契约里不全了：{got}"
    return len(got)


def _inbox_clip(_raw: str) -> int:
    return int(readers.ROSTER_INBOX_CLIP)


def _inbox_items(_raw: str) -> int:
    return int(readers.ROSTER_INBOX_ITEMS)

def _nodes_max(_raw: str) -> int:
    return int(readers.ROSTER_NODES_MAX)


def _levels(_raw: str) -> int:
    return len(secretary.NONTRIVIALITY_LEVELS)


# ---------------------------------------------------------------- 前端同一份表的读数
def _section_block(raw: str, key: str) -> str:
    """`<Section spec="…">` 到它自己的 `</Section>`（`/help` 重做成 Section 卡片之后）。"""
    start = raw.index(f'<Section spec="{key}">')
    return raw[start: raw.index("</Section>", start)]


def _six_cells(raw: str) -> int:
    """「容易读混的几格读数」那一节里有几个 `<b>` 小标题。"""
    return len(re.findall(r"<b>", _section_block(raw, "reads")))


def _pending_places(_raw: str) -> int:
    """「待答两处同一个数」的那两处：`Home.tsx` 里写"全局待答清单"的处数。"""
    return len(re.findall("全局待答清单", HOME.read_text(encoding="utf-8")))


def _settings_parts(_raw: str) -> int:
    """「设置四段」的四段：`Machine.tsx` 里 `part: "…"` 的不同取值（2026-12-12 加了 `lock`）。"""
    got = set(re.findall(r'part: "(\w+)"', MACHINE.read_text(encoding="utf-8")))
    assert got, "Machine.tsx 里读不出 part 那四段了"
    return len(got)


def _error_places(raw: str) -> int:
    """「报错看这几处」的那几处：那一句里用「；」分出的段数。"""
    got = re.search(r"报错看这几处：(.+?)。", _squash(_plain(raw)))
    assert got is not None, "说明页里找不到「报错看这几处」那一句了"
    return len([p for p in got.group(1).split("；") if p.strip()])


def _two_vocabularies(raw: str) -> int:
    """「另外两套词表」：交付说明那三档与验收判据那三档各算一套。"""
    squashed = _squash(_plain(raw))
    got = [v for v in ("ok/missing/unknown", "pass/fail/unknown") if v in squashed]
    assert len(got) == 2, f"两套词表在页面里不全了：{got}"
    return len(got)


@dataclass(frozen=True)
class Claim:
    """一条数字断言：页面上逐字出现的那一段，与它对应的现算读数。

    `count` 收的是"读到的整份 Help 源码"（前端结构类读数需要它），后端读数忽略这个参数。
    `pin` 是这一段里"归这一条管"的那个数字（一段里有两个数目时必须给，例如
    "九栏各带自己的三态"同时说了九栏与三态，两条断言各认领一个）。
    `expected` 只在字面量里没有"数字 + 量词"可读时给（例如 `500` 后面跟的是括号）。
    """

    literal: str
    source: str
    count: Callable[[str], int]
    pin: str | None = None
    expected: int | None = None
    #: 页面上写的是算式（`{PAGES.length - 1}` / `{AUTH_LAYERS.length}`）时，
    #: 这个函数把那段算式在源码里的值算出来；它必须等于 `count(raw)`（产品真身）。
    page_value: Callable[[str], int] | None = None


#: 页面里每一个数字断言的出处。三列：页面上的那段话、代码里的那个读数、读数在哪。
CLAIMS: tuple[Claim, ...] = (
    # 2026-12-12：角色数不再写死"十一"（A–H、V、L、M 其实是 11 项，写"十"是数错）。
    # 现在页面写 `{ROLES.length}`，这里把那张表与 `capabilities.CAPABILITIES` 对拍。
    Claim("这些角色（A–H、V、L、M）共 {ROLES.length} 个", "capabilities.CAPABILITIES 的键数",
          _roles, page_value=_help_roles),
    # 2026-12-12：页面数改成"导航页"（`NAV` 的条数）。`/run/:sid` 从首页点进来，
    # 不占导航的一格；`_help_pages` 同时断言 NAV + 1 == ROUTES。
    Claim("旁边 {PAGES.length - 1} 页读的就是那些盘上事实", "main.tsx 的 NAV 条数减本页那一格",
          _pages_besides_this, page_value=lambda raw: _help_pages(raw) - 1),
    Claim("（加上本页一共 {PAGES.length} 页）", "main.tsx 的 NAV 条数", _nav_pages,
          page_value=_help_pages),
    Claim("{PAGES.length} 页共享那份快照与连接态", "main.tsx 的 NAV 条数", _nav_pages,
          page_value=_help_pages),
    # 2026-12-12：证据面首屏摘要每栏多少行，页面写 `{SUMMARY_ROWS}`；这里与后端常量对拍。
    Claim("首屏摘要档每栏 {SUMMARY_ROWS} 行", "readers.SUMMARY_ROWS", _summary_rows,
          page_value=_help_summary_rows),
    # 2026-12-12：证据面骨架的条数也由页面那张表现算，再与 `EvidenceView` 的栏数对拍。
    Claim("页面先渲染 {EVIDENCE_COLUMNS.length} 张骨架", "EvidenceView 的数据键数",
          _evidence_columns, page_value=_help_evidence_columns),
    Claim("{ARTIFACT_CARDS} 张卡（数字与标题同数 ARTIFACT_CARDS", "ARTIFACT_CARDS 的键数",
          _card_count, page_value=_help_artifact_cards),
    Claim("第九张是实验产物的落点", "spots 在 ARTIFACT_CARDS 里的位次", _spots_ordinal),
    Claim("五元位五位各一格", "evidencebits.BIT_NAMES 的位数", _bit_names),
    Claim("引文回验（五档，含 no_evidence）", "evidencebits.QUOTE_STATES 的档数",
          _quote_tiers),
    Claim("十一栏各带自己的三态", "EvidenceView 的数据键数", _evidence_columns, pin="十一栏"),
    Claim("十一栏各带自己的三态", "三态词表（readers.TRI_ 那三个）的个数", _tri_count,
          pin="三态"),
    Claim("台账写入笔数与 commit 标记两格", "LedgerReading 的 upserts/commit_markers",
          _ledger_pair),
    Claim("不并进前几格", "RosterInbox 的 unread/seen_not_acked", _unread_pair, expected=2),
    Claim("台账文件不在盘上时这两处都是", "LedgerReading 的 upserts/commit_markers",
          _ledger_pair, expected=2),
    # 2026-11-01（块 5）：验收页改成三块（A 证明 / B 结构 / C 收工）。数字各认领一处：
    # 三块 = `package_face()` 的三个子对象；六态 = `verifications.REVIEW_STATES`；
    # 六类 = 字符扫描的六档；八格 = 收工门 `DEFAULT_CHECKS`（2026-11-14：`paper` 退出收工判定；
    # 2026-11-16 Q1：加第八格 `literature_pending`）。
    Claim("论文包三块", "package_face 的三个子对象（proofs / structure / closing）",
          lambda _raw: 3, expected=3),
    Claim("review 六态", "verifications.REVIEW_STATES 的档数",
          lambda _raw: len(VR.REVIEW_STATES), pin="六态"),
    Claim("八格四态", "closing.DEFAULT_CHECKS 的格数",
          lambda _raw: len(CL.DEFAULT_CHECKS), pin="八格"),
    Claim("五条判据 + 五种辅助读数", "reviewaccept.CRITERIA 的条数", _criteria, pin="五条"),
    Claim("五条判据 + 五种辅助读数", "reviewaccept.AUXILIARY_SIGNALS 的条数", _auxiliary,
          pin="五种"),
    Claim("（第三档是没查成，不是通过）", "reviewaccept 里 pass/fail/unknown 三档",
          _verdict_words),
    Claim("unknown（第三档 = 没查成，不是通过", "reviewaccept 里 pass/fail/unknown 三档",
          _verdict_words),
    Claim("「有」/「没有」/「没查成」这几种", "在飞面 answer 的档（stopctl + live_face）",
          _live_answer_tiers, expected=3),
    # 2026-12-12（锁埋点开关上屏）：`Machine.tsx` 的表从三段变四段（多了 `lock`，
    # 那是「记不记锁的取 / 放」那一格）⇒ 页面那句同笔改成「设置四段」，判据本体
    # （页面写的数 == `part:` 的现算数）一个字都没动。
    Claim("模型接线、设置四段", "Machine.tsx 里 part 四种（toolchain/model/workspace/lock）",
          _settings_parts),
    Claim("unreadable / not_applicable 两档的计数栏是 null",
          "三态里计数栏为 null 的那两档", _tri_null_tiers),
    # 2026-11-21（WEBFIX2 F7/F9）：写面加了两条（`/api/ack` · `/api/stop/clear`）
    # ⇒ 八条变十条、`/api/` 下七条变九条。这一处只改数字，判据本体（"页面写的数 ==
    # `writes.ROUTES` 现算的数"）一个字都没动 —— 与 2026-10-24（D-50）那次同一形态。
    # 2026-11-21（BOARDACK）：再加一条 `/api/void`（作废停在 block 的板项）⇒ 十条变
    # 十一条、`/api/` 下九条变十条。同样只改数字。
    Claim("十一条 POST 全在路由表里", "writes.ROUTES 里的 POST 条数", _post_routes),
    Claim("写面现状：十一条 POST 已全部接线", "writes.ROUTES 里的 POST 条数", _post_routes),
    Claim("下那十条写端点", "writes.ROUTES 里 /api/ 下的 POST 条数", _api_post_routes,
          pin="十条"),
    Claim("授权次序是 {AUTH_LAYERS.length} 层", "writes.authorize 的四层", _auth_layers,
          page_value=_help_auth_layers),
    Claim("这 {AUTH_LAYERS.length} 层管的是", "writes.authorize 的四层", _auth_layers,
          page_value=_help_auth_layers),
    Claim("也走这 {AUTH_LAYERS.length} 层", "writes.authorize 的四层", _auth_layers,
          page_value=_help_auth_layers),
    Claim("真跑那一档 {AUTH_LAYERS.length} 层全要", "writes.authorize 的四层", _auth_layers,
          page_value=_help_auth_layers),
    Claim("收件箱那几格", "RosterInbox 的几个计数键", _inbox_tiers, expected=3),
    Claim("这几格分开给", "RosterInbox 的几个计数键", _inbox_tiers, expected=3),
    Claim("点开节点另给这几格", "RosterInbox 的几个计数键", _inbox_tiers, expected=3),
    Claim("一个节点最多列 10 条", "readers.ROSTER_INBOX_ITEMS", _inbox_items),
    Claim("正文截到 160 字", "readers.ROSTER_INBOX_CLIP", _inbox_clip),
    Claim("节点上限 500（ROSTER_NODES_MAX）", "readers.ROSTER_NODES_MAX", _nodes_max,
          expected=500),
    Claim("这几处读数摆在一起", "RosterCoverage 的几个键", _coverage_numbers, expected=3),
    Claim("容易读混的几格读数", "那张卡里 <b> 小标题的个数", _six_cells, expected=6),
    Claim("待答两处同一个数", "Home.tsx 里写全局待答清单的处数", _pending_places),
    Claim("两种「条数」不是一回事", "SessionRow.events_seen 与 LedgerReading.upserts",
          _two_counts),
    Claim("两者并排摆着", "SessionRow.events_seen 与 LedgerReading.upserts", _two_counts,
          expected=2),
    Claim("另外两套词表各自独立", "交付说明与验收判据各一套三档词表", _two_vocabularies),
    Claim("报错看这几处", "那一句里用「；」分出的段数", _error_places, expected=4),
    Claim("退出码六档", "cli.EXIT_CODE_BY_STOP 的值集合", _exit_tiers),
    Claim("只多两种", "AUTONOMY_ONLY_EXIT_CODE 加 rounds 那一档", _autonomy_extras, expected=2),
    Claim("各自独立的事实", "MachineView 的 lean_enabled 与 lean_ready", _two_lean_facts,
          expected=2),
    Claim("非平凡度 T0–T4 / 未判", "secretary.NONTRIVIALITY_LEVELS 的档数", _levels,
          expected=5),
)


def _expected_of(claim: Claim) -> int:
    """这条断言在页面上写的是几（先看表里给的，再从字面量里的"数字 + 量词"读）。"""
    if claim.expected is not None:
        return int(claim.expected)
    if claim.pin is not None:
        got = _NUMBER_ASSERTION.search(claim.pin)
        assert got is not None, f"pin 里没有数字 + 量词：{claim.pin!r}"
        value = _int_of_numerals(got.group(1))
        assert value is not None, f"读不出中文数字：{got.group(1)!r}"
        return value
    for got in _NUMBER_ASSERTION.finditer(claim.literal):
        value = _int_of_numerals(got.group(1))
        if value is None or value == 1:
            # "一个/一条" 是量词不是计数：要的是这一段里第一个真计数。
            continue
        return value
    raise AssertionError(f"这一条既没给 pin / expected，也没有可读的计数：{claim.literal!r}")


def _number_problems(raw: str, claims: tuple[Claim, ...] = CLAIMS) -> list[str]:
    """第 1 层：每条数字断言都要在页面上、且与代码读数相等；页面上不许有没登记的数目。

    `claims` 可以换一份（反真空那一条用它打桩"代码那一侧变了"）：判据本体与表分开，
    否则"打桩"就只能靠改真文件。
    """
    plain = _plain(raw)
    squashed = _squash(plain)
    problems: list[str] = []
    for claim in claims:
        if _squash(claim.literal) not in squashed:
            problems.append(f"说明页里找不到这条断言：{claim.literal!r}"
                            f"（它在说 {claim.source}）")
            continue
        if claim.page_value is not None:
            # 页面写的是算式（不再写死中文数字）：算式在源码里的值必须等于产品真身。
            got_page = int(claim.page_value(raw))
            got = int(claim.count(raw))
            if got_page != got:
                problems.append(
                    f"页面上的算式算出来 {got_page}（{claim.literal!r}），"
                    f"而 {claim.source} 是 {got}")
            continue
        want = _expected_of(claim)
        got = int(claim.count(raw))
        if want != got:
            problems.append(
                f"数字对不上：页面写 {want}（{claim.literal!r}）而 {claim.source} 是 {got}")
    literals = [_squash(c.literal) for c in claims]
    seen: set[str] = set()
    for match in _NUMBER_ASSERTION.finditer(plain):
        token = _squash(match.group(0))
        if _int_of_numerals(match.group(1)) == 1:
            continue
        if token in seen:
            continue
        seen.add(token)
        if not any(token in literal for literal in literals):
            problems.append(f"这个数字断言没有出处（未登记到 CLAIMS）：{token!r}")
    return problems


def _exit_code_set_problems(raw: str) -> list[str]:
    """第 1 层续：页面那张退出码表写的档，必须逐值等于 `EXIT_CODE_BY_STOP` 的值集合。"""
    plain = _plain(raw)
    named = set(re.findall(r'code: "(\d+)"', raw))
    got = {str(v) for v in cli.EXIT_CODE_BY_STOP.values()}
    problems: list[str] = []
    if named != got:
        problems.append(f"退出码表对不上：页面 {sorted(named)} / EXIT_CODE_BY_STOP {sorted(got)}")
    if "没登记" not in plain or "归 1" not in plain:
        problems.append("没写「没登记的 stop_reason 一律归 1」（安全侧那一条）")
    return problems


def _tier_name_problems(raw: str) -> list[str]:
    """第 1 层续：非平凡度的档位名与"判不了"那个词，逐字来自代码而不是页面自己编。

    页面可以用区间写法（`T0–T4`）也可以逐档写出来；两种都要能把每一档说到才不算缺。
    """
    plain = _plain(raw)
    levels = [f"T{int(level)}" for level in secretary.NONTRIVIALITY_LEVELS]
    problems: list[str] = []
    missing = [label for label in levels if label not in plain]
    if missing:
        span = f"{levels[0]}–{levels[-1]}" if len(levels) > 1 else ""
        covered = bool(span) and (span in plain or span.replace("–", "-") in plain)
        if not covered:
            problems.extend(f"说明页里缺非平凡度那一档：{label}" for label in missing)
    word = readers.NONTRIVIALITY_UNJUDGED_WORD
    if word not in plain:
        problems.append(f"说明页里缺非平凡度「判不了」的写法：{word!r}")
    return problems


# ====================================================================== 2 示例命令
_PROGRAM_ONLY = (("agentflow",), ("python", "-m", "agentflow.cli"))
_PLACEHOLDERS = {
    "<工作区>": "WS",
    "<会话号>": "SID",
    "<一句话任务>": "TASK",
    "<同一句话>": "TASK2",
    "<口令>": "TOK",
}
_CMD_FIELD = re.compile(r'cmd:\s*"([^"]+)"')
_MONO = re.compile(r'<span class="mono">([^<]*)</span>')


def shlex_split(text: str) -> list[str]:
    """`shlex.split`（单独一层：示例命令里的引号要按 shell 的规矩剥）。"""
    import shlex

    return shlex.split(text, posix=True)


def _example_commands(raw: str) -> list[str]:
    """页面上的示例命令：命令表的 `cmd:` 那一格，加上正文里点名的整条命令行。"""
    out: list[str] = []
    for text in _CMD_FIELD.findall(raw):
        got = _unescape(text).strip()
        if got and got not in out:
            out.append(got)
    for text in _MONO.findall(raw):
        got = _unescape(text).strip()
        tokens = got.split()
        if not any(tuple(tokens[: len(p)]) == p for p in _PROGRAM_ONLY):
            continue
        if len(tokens) < 2 or tuple(tokens) in _PROGRAM_ONLY:
            continue
        if got not in out:
            out.append(got)
    return out


def _argv_of(command: str) -> list[str]:
    """一条示例命令 → argv（程序名那一段去掉，占位符换成实值）。"""
    text = command
    for placeholder, real in _PLACEHOLDERS.items():
        text = text.replace(placeholder, real)
    tokens = shlex_split(text)
    for prefix in _PROGRAM_ONLY:
        if tuple(tokens[: len(prefix)]) == prefix:
            return cli.canonical_argv(tokens[len(prefix):])
    return cli.canonical_argv(tokens)


def _parse(argv: list[str]) -> tuple[int, str]:
    """跑一次 `build_parser().parse_args`：`(退出码, argparse 说给用户的那一段)`。"""
    parser = cli.build_parser()
    buf = io.StringIO()
    try:
        with contextlib.redirect_stderr(buf):
            parser.parse_args(argv)
    except SystemExit as exc:
        return int(exc.code or 0), buf.getvalue().strip()
    return 0, buf.getvalue().strip()


def _command_problems(raw: str) -> list[str]:
    """第 2 层：每条示例命令都必须被 `build_parser()` 解析（失败即红，并原样给 argparse 的话）。"""
    problems: list[str] = []
    for command in _example_commands(raw):
        code, why = _parse(_argv_of(command))
        if code != 0:
            problems.append(f"这条示例命令解析不了（退出码 {code}）：{command}"
                            f" —— {why or '（argparse 没说话）'}")
    return problems


def _root_position_problems(raw: str) -> list[str]:
    """第 2 层续：页面那句"`--root` 必须写在 web 之前，写在后面会被拒且退出码 2"要真的成立。

    两面都核：写在前面能解析；写在后面必须是"拒绝 + 退出码 2 + unrecognized arguments"。
    页面文案与真实行为绑在一起 —— 哪天 `web` 自己也收了 `--root`，这里会红。
    """
    plain = _plain(raw)
    squashed = _squash(plain)
    problems: list[str] = []
    if _squash("--root 是全局参数，必须写在 web 之前") not in squashed:
        problems.append("说明页里缺「--root 是全局参数，必须写在 web 之前」那一句")
    if "退出码 2" not in plain:
        problems.append("说明页里缺「写在后面会被拒、退出码 2」那一句")
    good, _why = _parse(["--root", "WS", "web"])
    if good != 0:
        problems.append(f"`--root WS web` 竟然解析不了（退出码 {good}）")
    bad, why = _parse(["--root", "WS", "web", "--root", "WS"])
    if bad != 2:
        problems.append(f"`web --root` 的退出码变了：现在 {bad}（页面写的是 2）")
    if "unrecognized arguments" not in why:
        problems.append(f"`web --root` 的拒绝话术变了：{why!r}（页面写的是 argparse 会拒）")
    return problems


# ====================================================================== 3 键名
@dataclass(frozen=True)
class FieldClaim:
    """页面点名的一个键，以及它该在哪个接口的声明里。"""

    name: str
    module: str
    interface: str
    #: 这个键是不是那个接口的顶层键（是的话还要在真读到的返回值里出现）。
    top: bool = False


FIELD_CLAIMS: tuple[FieldClaim, ...] = (
    FieldClaim("pending_questions", "state", "StateSnapshot", True),
    FieldClaim("events_seen", "state", "SessionRow"),
    FieldClaim("upserts", "state", "LedgerReading"),
    FieldClaim("answer", "readers", "RosterView", True),
    FieldClaim("count", "readers", "RosterView", True),
    FieldClaim("truncated", "readers", "RosterView", True),
    FieldClaim("task_id", "readers", "RosterNode"),
    FieldClaim("name", "readers", "RosterNode"),
    FieldClaim("depth", "readers", "RosterNode"),
    FieldClaim("parent_task_id", "readers", "RosterNode"),
    FieldClaim("inbox", "readers", "RosterNode"),
    FieldClaim("unread", "readers", "RosterInbox"),
    FieldClaim("seen_not_acked", "readers", "RosterInbox"),
    FieldClaim("open_total", "readers", "RosterInbox"),
    FieldClaim("more", "readers", "RosterInbox"),
    FieldClaim("item_state", "readers", "TaskRow"),
    FieldClaim("total_usd", "readers", "BudgetView", True),
    FieldClaim("added", "readers", "BudgetView", True),
    FieldClaim("source", "readers", "BudgetView", True),
    FieldClaim("lean_enabled", "readers", "MachineView", True),
    FieldClaim("lean_ready", "readers", "MachineView", True),
)

#: 页面点名但不是"读到器的键"的那几个名字（各有自己的出处，故单列）。
#:
#: 这一栏是第 3 层的出口，所以它自己也有一条判据（`test_every_registered_non_field_name_...`）：
#: 每个名字都必须在 `src/agentflow` 里真有一处出处。没有那一半，往这里加一行就能把
#: 一个写错的键名放行 —— 那是橡皮章，不是登记表。
NON_FIELD_NAMES: dict[str, str] = {
    "cap_usd": "验收端点的查询参数（GET /api/acceptance?cap_usd=），不是读模型的键",
    # 2026-11-21（WEBFIX3 / AUDIT F6）：说明页要写清"只读档下 `/api/cache/warm` 的试算档
    # 为什么回 200"，就得点名那个表单参数。它住在 `webui/cacheface.handle_cache_warm`
    # （`WR._flag(form, "dry_run")`），是「请求参数」而不是任何读模型的键 ——
    # 与 `cap_usd` 同一档，单列在这里，而不是把页面改歪（不写它的话，那一句只能写
    # "试算档"三个字，读者不知道按哪个参数）。
    "dry_run": "缓存预热那个写端点读的表单参数（`dry_run=1` = 试算档），不是读模型的键",
    "stop_reason": "agent_loop 的运行记录字段（cli.EXIT_CODE_BY_STOP 就是按它归的档）",
    "usage_ledger": "台账表名（TokenMeter 的累计账落点），不是某个读模型的键",
    # 2026-11-24（BATCH2 的 Help 文案）：说明页写清「在飞的活」按哪条口径判，
    # 点名的是 `boardrows.row_is_open` 这个函数（板项按 item_state、代理行按
    # status）—— 它是判定口径的真身，不是任何读模型的数据键。
    "row_is_open": (
        "`boardrows.row_is_open` 判「这一行还欠不欠活」（板项按 `item_state`、"
        "代理行按 `status`）；说明页引的是这条口径，不是读模型里的键"),
    "roster_add": (
        "秘书的名册登记方法 `secretary.Secretary.roster_add`（只写 `<父>.jsonl` 里属于"
        "某个父的那些项，而根不是谁的子 ⇒ 它改不了根那一格）。它是方法名，不是任何"
        "读模型的键 —— 2026-10-26 裁定：说明页那一句没写错（`webui/readers.py` 的"
        "`RosterNode` 段 docstring 逐字写着同一件事），是第 3 层把\"方法名\"当成"
        "\"键名\"量了；单列在这里，而不是把页面改歪"),
    # 2026-12-12（Help 重做 / SIDEFX）：副作用轴四档里的两个取值。它们是
    # `agentspec.SIDE_EFFECTS` / `tools.base.SIDE_EFFECTS` 的词表取值，不是任何读模型
    # 的键；说明页要写清"四档"就必须点名它们。写歪一个字母时这里没有出处 ⇒ 第 5 层红。
    "write_own": (
        "副作用轴的一个取值（`agentspec.SIDE_EFFECTS`：只写自己的产出，不写知识表）；"
        "它是受控词表取值，不是任何读模型的键。2026-12-11 加进词表的第四档，页面若还按"
        "旧三档写就会漏掉它"),
    "write_local": (
        "副作用轴的一个取值（`agentspec.SIDE_EFFECTS`：写本地数据）；它是受控词表取值，"
        "不是任何读模型的键"),
    # 设置窗口的两个键：`model.api_key` 与 `sign.streak_need`。它们出现在
    # `webui/readers.py` 的设置读数与 `settings.py` 里，页面点名的是"设置文件里的键"，
    # 不是读模型的数据字段。
    "api_key": (
        "设置文件里 `model.api_key` 那一格（只写不读、读数里只给配置没配置与掩码）；"
        "页面讲「设置窗口空格的含义」时点名它，不是读模型的键"),
    "streak_need": (
        "设置文件里 `sign.streak_need` 那一格（发签门槛 1/2/3，缺省 3）；真身是"
        "`settings.sign_streak_reading`，页面讲来源三元时点名它，不是读模型的键"),
    "interval_min": (
        "设置文件里 `patrol.interval_min` 那一格（M 定时轮查间隔 20/30/50 分钟，缺省 20）；"
        "真身是 `settings.patrol_interval_reading`，页面讲设置窗口时点名它，不是读模型的键"),
}


def non_field_hits(name: str) -> list[str]:
    """`name` 在 `src/agentflow` 里出现在哪些文件（按路径排序；空 = 这个名字没有出处）。"""
    pat = re.compile(r"(?<![A-Za-z0-9_])" + re.escape(name) + r"(?![A-Za-z0-9_])")
    root = REPO / "src" / "agentflow"
    out: list[str] = []
    for path in sorted(root.rglob("*.py")):
        if pat.search(path.read_text(encoding="utf-8", errors="replace")):
            out.append(path.relative_to(REPO).as_posix())
    return out


def _bit_name_problems(raw: str) -> list[str]:
    """「五元位五位各叫什么」：页面上的五个名字必须逐字等于 `BIT_NAMES`（连顺序）。"""
    plain = _plain(raw)
    head = "五元位五位各一格"
    if head not in plain:
        return [f"说明页里找不到「{head}」那一段"]
    window = plain[plain.index(head):]
    if "）" in window:
        window = window[: window.index("）") + 1]
    problems: list[str] = []
    positions: list[tuple[int, str]] = []
    for name in EB.BIT_NAMES:
        at = window.find(name)
        if at < 0:
            problems.append(f"五位里缺 {name!r}（BIT_NAMES 里有它）")
            continue
        positions.append((at, name))
    if [n for _at, n in sorted(positions)] != [n for _at, n in positions]:
        problems.append(f"五位的顺序与 BIT_NAMES 不一致：{positions}")
    return problems


def _enum_problems(raw: str) -> list[str]:
    """第 3 层续：页面点名的枚举值必须是那个词表里的真值。"""
    plain = _plain(raw)
    problems: list[str] = []
    if "no_evidence" in plain and "no_evidence" not in EB.QUOTE_STATES:
        problems.append("引文回验那一档 no_evidence 不在 QUOTE_STATES 里")
    for name in ("computed", "unreadable", "not_applicable"):
        if name in plain and name not in _tri_words():
            problems.append(f"三态词 {name!r} 不在 readers 的三态词表里")
    return problems


#: 页面里长得像蛇形键名的那些段（`a_b` 形态）必须能在契约里找到。
_SNAKE = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)+")


def _all_declared() -> set[str]:
    """契约里出现过的键名，加上几个词表取值与单列的名字（`no_evidence` 是取值不是键）。"""
    got: set[str] = set()
    for table in (readers._TS_TYPES, state_mod._TS_TYPES):
        for _name, _source, fields in table:
            got |= {f[0] for f in fields}
    got |= set(EB.QUOTE_STATES) | set(EB.BIT_STATES) | set(EB.FORMAL_PATH_STATES)
    got |= set(_tri_words())
    got |= set(NON_FIELD_NAMES)
    return got


def _field_problems(raw: str) -> list[str]:
    """第 3 层：页面点名的键都在对应接口的声明里；没登记的蛇形键名即红。"""
    plain = _plain(raw)
    squashed = _squash(plain)
    problems: list[str] = []
    for claim in FIELD_CLAIMS:
        declared = _declared(claim.module, claim.interface)
        if claim.name not in declared:
            problems.append(f"{claim.interface} 里没有 {claim.name!r} 这个键了（页面还在说它）")
        if claim.name not in squashed:
            problems.append(f"说明页里不再点名 {claim.name!r} 了（它该在 {claim.interface} 里）")
    for token in _SNAKE.findall(plain):
        if token not in _all_declared():
            problems.append(f"说明页点了一个契约里没有的键名：{token!r}")
    return problems


def _live_face(interface: str) -> dict:
    """那个接口对应的读口，在一个空工作区上现读一次（只写临时目录，不碰真工作区）。"""
    root = pathlib.Path(tempfile.mkdtemp(prefix="dsh-help-claims-"))
    got = {
        "StateSnapshot": state_mod.snapshot,
        "RosterView": readers.roster_face,
        "BudgetView": readers.budget_face,
        "MachineView": readers.machine_face,
    }[interface](root)
    assert isinstance(got, dict), f"{interface} 的读口没有返回字典"
    return got


def _live_problems(raw: str) -> list[str]:
    """第 3 层续：标了 top 的键，还要在真读到的返回值里出现（声明与返回值不许分家）。"""
    problems: list[str] = []
    faces: dict[str, dict] = {}
    for claim in FIELD_CLAIMS:
        if not claim.top:
            continue
        if claim.interface not in faces:
            faces[claim.interface] = _live_face(claim.interface)
        if claim.name not in faces[claim.interface]:
            problems.append(f"{claim.interface} 真读出来的键里没有 {claim.name!r}")
    return problems


# ====================================================================== 正控（真文件）
def test_every_number_on_the_help_page_traces_to_the_code() -> None:
    """第 1 层：页面每个数字断言都能追到一处现算读数，且两边的数相等。"""
    raw = HELP.read_text(encoding="utf-8")
    problems = _number_problems(raw) + _exit_code_set_problems(raw) + _tier_name_problems(raw)
    assert problems == [], problems
    # 反真空：表本身不许退化成空壳（否则"每条都对上了"是空话）。
    assert len(CLAIMS) >= 40, len(CLAIMS)
    tokens = {_squash(m.group(0)) for m in _NUMBER_ASSERTION.finditer(_plain(raw))}
    assert len(tokens) >= 20, sorted(tokens)


def test_every_evidence_column_on_the_help_page_is_named() -> None:
    """第 1 层续：那一句把证据面每一栏都点了名，不是一个数字对着一份旧名单。"""
    raw = HELP.read_text(encoding="utf-8")
    problems = _evidence_name_problems(raw)
    assert problems == [], problems
    # 反真空：这一条真的读到了那一句与那几张卡（不是"两边都是空表所以都过了"）。
    names = _evidence_names(raw)
    assert len(names) == _evidence_columns(raw) >= 8, (names, _evidence_columns(raw))
    assert len(_evidence_card_titles()) == _evidence_columns(raw), _evidence_card_titles()


def test_a_counted_but_unnamed_evidence_column_turns_red() -> None:
    """第 1 层续的反真空：只改数字、不改名单 ⇒ 必红（2026-11-14 的形态）。"""
    raw = HELP.read_text(encoding="utf-8")
    assert _evidence_name_problems(raw) == []

    # 一 名单少一栏而数字仍是八 ⇒ 数字那一层照样绿，栏名这一层必须红。
    dropped = re.sub(r"、稿件台账（[^）]*）", "", raw, count=1)
    assert dropped != raw, "负控没改到东西（那一句里没有稿件台账那一段）"
    assert _number_problems(dropped) == [], "这条负控要的就是「数字仍对得上」那一半"
    got = _evidence_name_problems(dropped)
    assert got and any("稿件台账" in p for p in got), got

    # 二 名字换成代码里没有的词 ⇒ 也要红。替换点必须落在"证据链那一句"里：
    # 栏名清单在页面上有两处（口径速查的 EVIDENCE_COLUMNS 与证据链那一句），
    # 只换第一处会换成数组、那一层根本读不到，负控就成了假红。
    invented = raw.replace("、稿件台账（一份稿件的审校轮次与",
                           "、文档（一份稿件的审校轮次与", 1)
    assert invented != raw, "负控没改到东西（证据链那一句里没有稿件台账）"
    got = _evidence_name_problems(invented)
    assert got and any("文档" in p for p in got), got

    # 三 名单多一栏而数字仍是九 ⇒ 也要红。
    extra = raw.replace('"分析报告（C 的产出登记行', '"附录、分析报告（C 的产出登记行', 1)
    assert extra != raw, "负控没改到东西（那一句里没有分析报告）"
    got = _evidence_name_problems(extra)
    assert got and any("附录" in p for p in got), got


def test_every_example_command_on_the_help_page_parses() -> None:
    """第 2 层：每条示例命令都能被 `build_parser()` 解析；`--root` 那句抱怨与真实行为同源。"""
    raw = HELP.read_text(encoding="utf-8")
    problems = _command_problems(raw) + _root_position_problems(raw)
    assert problems == [], problems
    commands = _example_commands(raw)
    # 反真空：这一页真在给命令（不是"一条都没解析，所以都过了"）。
    assert len(commands) >= 15, commands
    assert any("--root" in c for c in commands), commands


def test_every_field_named_on_the_help_page_is_declared() -> None:
    """第 3 层：页面点名的每个键都在对应接口的声明里（顶层键还要在真读到的返回值里）。"""
    raw = HELP.read_text(encoding="utf-8")
    problems = (_field_problems(raw) + _live_problems(raw)
                + _bit_name_problems(raw) + _enum_problems(raw))
    assert problems == [], problems
    assert len(FIELD_CLAIMS) >= 20, len(FIELD_CLAIMS)


# ====================================================================== 4 反真空
def test_wrong_numbers_wrong_commands_and_wrong_keys_all_turn_red() -> None:
    """第 4 层：把页面改坏三处（数字 / 子命令 / 键名）⇒ 前三层各自红。"""
    raw = HELP.read_text(encoding="utf-8")

    # 前提：改前是绿的（否则下面的负控可能只是"本来就红"）。
    assert _number_problems(raw) == []
    assert _command_problems(raw) == []
    assert _field_problems(raw) == []

    # 一 把页面常量改错（`ARTIFACT_CARDS` 9 -> 8）⇒ 数字那一层必红。
    # 2026-12-12 之后卡数写成 `{ARTIFACT_CARDS}`（不再有"九张卡"那个字面量），
    # 所以负控改的是喂给它的常量；算式值与 `ARTIFACTS.tsx` 的键数当场分家。
    wrong_number = raw.replace("const ARTIFACT_CARDS = 9;",
                               "const ARTIFACT_CARDS = 8;", 1)
    assert wrong_number != raw, "负控没改到东西（页面里没有 `const ARTIFACT_CARDS = 9;`）"
    got = _number_problems(wrong_number)
    assert got, "把卡数改错，判据却一声不吭"
    assert any("算出来 8" in p for p in got), got

    # 一-b 反方向：代码那一侧变了而页面没改 ⇒ 也要红（这里打桩那个计数，不动真代码）。
    stubbed = tuple(
        Claim(c.literal, c.source, (lambda _raw: 99), c.pin, c.expected, c.page_value)
        if c.literal.startswith("{ARTIFACT_CARDS}") else c
        for c in CLAIMS)
    got = _number_problems(raw, stubbed)
    assert any("算出来" in p for p in got), got

    # 一-c 加一个没人核的数目 ⇒ 覆盖性那一半必红。
    invented = raw.replace("十一栏各带自己的三态", "十一栏各带自己的三态、共 11 项", 1)
    assert any("没有出处" in p for p in _number_problems(invented)), (
        "新加的数字没人核，判据却一声不吭")

    # 二 把一条命令改成不存在的子命令 ⇒ 命令那一层必红。
    wrong_cmd = raw.replace("agentflow --root <工作区> verify",
                            "agentflow --root <工作区> nosuchverb", 1)
    assert wrong_cmd != raw, "负控没改到东西（页面里没有那条 verify 示例）"
    got = _command_problems(wrong_cmd)
    assert got and "nosuchverb" in got[0], got

    # 二-b 把 `--root` 那句抱怨改掉 ⇒ 文案与实行为了分家，必红。
    wrong_exit = raw.replace("必须写在 web 之前", "写在哪都行", 1)
    assert any("web 之前" in p for p in _root_position_problems(wrong_exit)), (
        "--root 那句抱怨被改掉了，判据却一声不吭")

    # 三 把点名的键名改歪 ⇒ 键名那一层必红。
    wrong_key = raw.replace("open_total", "open_totl")
    assert wrong_key != raw, "负控没改到东西（页面里没有 open_total 那一段）"
    got = _field_problems(wrong_key)
    assert got, "键名改歪了，判据却一声不吭"
    assert any("open_totl" in p for p in got), got


# ====================================================================== 5 登记表本身
#: `NON_FIELD_NAMES` 必须非空：它是第 3 层唯一的出口，空表就说明"页面点名的每一处
#: 都是读到器的键"—— 而本页至少点名了几个方法名 / 表名（见那张表）。
def test_every_registered_non_field_name_has_a_home_in_the_code() -> None:
    """第 5 层：`NON_FIELD_NAMES` 里每个名字都必须在 `src/agentflow` 里真有一处出处。

    为什么第 3 层需要这一层配着：那一层的判定是"页面上的蛇形名字必须在
    `_all_declared()` 里"，而 `NON_FIELD_NAMES` 正是可以往 `_all_declared()` 里加词的
    那个口子。没有本层，往口子里加一行就能放行一个写歪的键名（橡皮章）。

    2026-10-26 的现场：说明页那一段写 `roster_add`，第 3 层报"契约里没有这个键名"。
    裁定的过程是"先查它是不是真东西"，而不是"先把它删掉"：`secretary.Secretary.roster_add`
    真实存在（`src/agentflow/secretary.py`），`webui/readers.py` 的 `RosterNode` 段
    docstring 逐字写着同一件事（根那一格的名字不是名册分配的，`roster_add` 改不了它）
    ⇒ 页面没写错，错在第 3 层把方法名当键名量。本层就是那次裁定的机器化：
    名字得真有出处 ⇒ 它才是"不是键名的代码符号"，而不是"页面写歪了"。
    """
    problems = [
        f"{name!r} 在 src/agentflow 里找不到出处（登记理由：{why}）\n"
        "  两种可能：① 页面写歪了（那就改页面，不是加登记）；"
        "② 那个符号被删了（那就删这一行登记，别让它继续放行）"
        for name, why in NON_FIELD_NAMES.items() if not non_field_hits(name)
    ]
    assert problems == [], problems
    # 反真空：登记表不许退化成空表（空表 = 第 3 层那句话没有对象）。
    assert NON_FIELD_NAMES, "NON_FIELD_NAMES 是空的 ⇒ 这一层没有输入"
    # 反真空（两侧）：同一套扫描，喂一个真名字必须读到，喂一个编出来的名字必须读不到。
    # 没有这一半，"找不到出处"可以因为扫描永远返回空而永远不报。
    assert non_field_hits("roster_add"), "扫描读不到已知真有的名字 ⇒ 它恒返回空"
    assert non_field_hits("roster_add_typo_zz") == [], "扫描连编出来的名字也读得到"

