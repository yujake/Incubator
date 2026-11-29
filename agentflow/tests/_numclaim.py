# -*- coding: utf-8 -*-
"""NUMCLAIM 的两半共用件：数词主张的抽取、只读面的可数事实、来源求值。

## 这条判据的一句话

业主 2026-11-24 逐字：「页面上出现的每个数字，都必须能由某个端点现算并对上」。

它拆成两半，各有一个判据文件，共用本模块：

- 后端（`tests/test_numclaim_notes_match_their_numbers.py`）：`reason` / `note` /
  `problem` 一类文本里的数字，必须等于同一端点返回的某个结构化字段，或盘上可数的
  事实（行数 / op 计数）；含加法的句子要逐项对，也要把「和」对一遍。抽不出数字、
  算不出来 ⇒ `unknown` ⇒ 红（"不知道"不等于"对上了"）。
- 前端（`tests/test_numclaim_page_numerals_are_declared.py`）：`ui/src//*.tsx` 的
  可见字面量里的「数词 + 量词」，要么含 `{…}` 插值（数来自表达式），要么在
  `tests/fixtures/page_number_claims.json` 里有一条登记，且期望值由产品常量现算。

## 数词主张（claim）的形态

只认计数主张，不认标识符 / 路径 / 时刻 / sha / 版本号里的数字 —— 它们的边界是
`0-9A-Za-z_-.:/\\%` 这一串连续字符，所以 `stmt:000001`、`2026-11-24T19:54:43`、
`f-proof-000003` 里的数字都不是主张。中文数词只在「数词 + 量词」且不是成语 / 否定句
时才认（`一条都没有`、`这一格`、`每一次` 都不是计数）。

两条刻意的边界（写在这里，因为它们是判据的一部分，不是实现细节）：

1. `一` + 量词不算主张：现代汉语里它主要是不定冠词（`一份证明`、`一条都没有`），
   真"恰好一个"的计数在这套页面上一律由阿拉伯数字或 payload 表达式表达；
2. 阿拉伯数字 `0` 不算主张：这类字面量全部出现在空态分支（`empty=` 或
   `rows.length === 0` 那一支），0 是那个分支的定义值，不是一次读数。非零计数一律要
   (a)/(b) 之一 —— 反真空用例证明改大一个数字会红。

## 来源（source）的词表

判据只认下面这几档"现算"，每一档都能拿盘上或产品代码复算：

| kind | 含义 |
|---|---|
| `py` | `importlib.import_module(module)` 后取 `attr`，按 `transform` 变成整数 |
| `face` | 同一端点的返回体里按点路径取值（`transform=len` 时取长度） |
| `disk_lines` | 盘上某文件的行数（`data/events.jsonl` 这类） |
| `disk_op_count` | 盘上 jsonl 里 `op == arg` 的行数 |
| `disk_glob_len` | 盘上某目录匹配 glob 的条目数 |

`transform` 的词表：`value` / `len` / `len_set` / `distinct_values`（字典值的去重个数）/
`count_post`（`ROUTES` 里 `POST` 的条数）/ `count_post_prefix`（`POST` 且路径以 `arg`
开头的条数）/ `count_paths`（`arg` 里那些路径在 `ROUTES` 里的条数）/
`index1`（`1 + tuple.index(arg)`）。

算不出来（字段不在、目录读不到、`None`）一律抛 :class:`Unknown` —— 调用方把它记成
`unknown` 并红，不许折成 0 或跳过。
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

#: 判据根（`agentflow/`）。
REPO = Path(__file__).resolve().parents[1]
UI_SRC = REPO / "ui" / "src"
FIXTURES = Path(__file__).resolve().parent / "fixtures"

#: 量词表：数词后面跟着它才算一条"计数主张"。收的是这套页面里真会数的那些。
QUANTIFIERS = "族条件张档格类项片页行笔趟份个字步位次层段条枚桶列栏"

#: 中文数词 → 整数（只够读「一到一千」；页面上的说法都在这个范围里）。
CN_DIGITS = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5,
              "六": 6, "七": 7, "八": 8, "九": 9, "十": 10, "百": 100,
              "千": 1000, "半": 0}

#: 这些字紧贴在中文数词前面时它是序数（`第八张`）：位置引用，不是"有几个"。
_ORDINAL_BEFORE = "第"

#: 阿拉伯数字两侧的"粘连面"：命中这一串就不是独立数词（id / 路径 / 时刻 / sha）。
_TOKEN_CHARS = r"0-9A-Za-z_\-.:/\\%$"

#: 可见属性（要求里点名四个 + 这套页面常用的其余文案位）。
VISIBLE_PROPS = ("title", "subtitle", "empty", "placeholder", "label", "alt", "hint",
                 "description", "note", "word", "summary", "heading")

#: JSX 文本里一旦出现这些字符就按"代码"处理（不是给人看的文案）。
_CODE_CHARS = set("=;?()[]|&")

#: 注入文本变异的判据用得到的一个小哨兵（不是产品行为）。
_ARABIC_UNIT = re.compile(
    r"(?<![" + _TOKEN_CHARS + r"])(\d{1,6})(?![" + _TOKEN_CHARS + r"])\s*([" + QUANTIFIERS + r"]?)")
_CHINESE_UNIT = re.compile("([一二两三四五六七八九十百千半]{1,3})([" + QUANTIFIERS + "])")
_EQUATION = re.compile(r"(\d+)((?:\s*\+\s*\d+)+)\s*=\s*(\d+)")


class Unknown(Exception):
    """「算不出来」：字段不在 / 目录读不到 / 值是 None。调用方记 unknown 并红。"""


@dataclass(frozen=True)
class Claim:
    """一条数词主张：`value` 是它声称的数，`word` 是原文，`quantifier` 是量词。"""

    value: int
    word: str
    quantifier: str
    kind: str
    start: int


@dataclass(frozen=True)
class Hit:
    """前端一条命中：哪个文件哪一行的哪个可见字面量里有 `numeral + quantifier`。"""

    file: str
    line: int
    prop: str
    numeral: str
    quantifier: str
    value: int
    literal: str
    interpolated: bool


def chinese_value(word: str) -> int | None:
    """把「四」「十二」「二十三」「一百二十」译成整数；译不出返回 None。"""
    if not word or word == "半":
        return 0 if word == "半" else None
    if word == "十":
        return 10
    if "百" in word:
        head, tail = word.split("百", 1)
        base = CN_DIGITS.get(head or "一", 1) * 100
        return base + (chinese_value(tail) if tail else 0)
    if "千" in word:
        head, tail = word.split("千", 1)
        base = CN_DIGITS.get(head or "一", 1) * 1000
        return base + (chinese_value(tail) if tail else 0)
    if "十" in word:
        head, tail = word.split("十", 1)
        tens = CN_DIGITS.get(head, 1) if head else 1
        ones = CN_DIGITS.get(tail, 0) if tail else 0
        return tens * 10 + ones
    if len(word) == 1:
        return CN_DIGITS.get(word)
    return None


def numeral_claims(text: str, *, require_unit: bool = True,
                   include_zero: bool = False) -> list[Claim]:
    """`text` 里的计数主张，按出现顺序。

    `require_unit=True`（前端那一半）：阿拉伯数字必须带量词（业主的口径是
    「数词 + 量词」；`第 3 位` 的 `3` 带「位」，算）；`require_unit=False`
    （后端那一半，`note` 里的句子）接受任意裸数字（`= 3530`、`2324 笔`）。
    `include_zero=True` 时把 `0` 也算作主张 —— 后端 note 里的「坏行 0 行」是一次
    真读数，前端空态里的 `0` 不是（见模块 docstring 的两条边界）。

    中文序数（`第八张`、`第二个`）不算计数：它是位置引用，不是"有几个"；阿拉伯
    数字写在 `第 … 位` 里则算（那个数就是页面上给人看的序号，必须能由产品现算）。
    """
    out: list[Claim] = []
    for m in _ARABIC_UNIT.finditer(text):
        value = int(m.group(1))
        unit = m.group(2)
        if value == 0 and not include_zero:
            continue
        if not unit and require_unit:
            continue
        out.append(Claim(value, m.group(1), unit, "arabic", m.start()))
    for m in _CHINESE_UNIT.finditer(text):
        word = m.group(1)
        if word == "一":
            continue
        if m.start() > 0 and text[m.start() - 1] in _ORDINAL_BEFORE:
            continue
        value = chinese_value(word)
        if value is None:
            continue
        out.append(Claim(value, word, m.group(2), "chinese", m.start()))
    out.sort(key=lambda c: c.start)
    return out


def equation_terms(text: str) -> tuple[list[int], int] | None:
    """`A + B + C = D` 里的 `([A, B, C], D)`；没有这种显式等式返回 None。

    为什么要它：③ 的原话是「两数相加 = 总行数」——只写句子不写等式时，三个数
    一个都没在页面上出现，读者无法复算。所以"登记了等式"的条目要求文本里真有等式
    且逐项对得上；只有散文没有算式 ⇒ :class:`Unknown`（判红）。
    """
    m = _EQUATION.search(text)
    if m is None:
        return None
    terms = [int(m.group(1))] + [int(part) for part in re.findall(r"\d+", m.group(2))]
    return terms, int(m.group(3))


# ============================================================== 只读面的可数事实
def walk_values(obj: Any, path: str = "") -> Iterable[tuple[str, Any]]:
    """把返回体整个铺平成 `(点路径, 叶子)`；dict 的键就是路径的一段。"""
    if isinstance(obj, Mapping):
        yield path or "<root>", obj
        for key, value in obj.items():
            yield from walk_values(value, f"{path}.{key}" if path else str(key))
    elif isinstance(obj, (list, tuple)):
        yield path or "<root>", obj
        for index, value in enumerate(obj):
            yield from walk_values(value, f"{path}[{index}]")
    else:
        yield path or "<root>", obj


def countable_numbers(face: Any) -> dict[int, list[str]]:
    """返回体里"可以拿来对账"的数：数字叶子、列表长度、字典长度。

    键是数值，值是这个值的所有出处路径（同值多处时用于报错时指路）。
    """
    found: dict[int, list[str]] = {}
    for path, value in walk_values(face):
        number: int | None = None
        if isinstance(value, bool):
            continue
        if isinstance(value, int):
            number = value
        elif isinstance(value, float):
            number = int(value) if float(value).is_integer() else None
        elif isinstance(value, (Mapping, list, tuple)):
            number = len(value)
        if number is not None:
            found.setdefault(number, []).append(path)
    return found


def resolve_path(obj: Any, dotted: str) -> Any:
    """按 `snapshot.ledger.upserts` / `nodes[0].inbox` 取值；取不到抛 Unknown。"""
    cur = obj
    for part in re.findall(r"[^.\[\]]+|\[\d+\]", dotted):
        if part.startswith("["):
            index = int(part[1:-1])
            if not isinstance(cur, Sequence):
                raise Unknown(f"{dotted}：{part} 取不到（不是序列）")
            cur = cur[index]
        else:
            if not isinstance(cur, Mapping) or part not in cur:
                raise Unknown(f"{dotted}：返回体里没有 `{part}` 这一格")
            cur = cur[part]
    return cur


def _transform(raw: Any, transform: str, arg: Any) -> int:
    """把一档来源变成整数（词表见模块 docstring）。"""
    if raw is None:
        raise Unknown("值是 None（没读到）")
    if transform == "value":
        if isinstance(raw, bool) or not isinstance(raw, int):
            raise Unknown(f"不是整数：{raw!r}")
        return raw
    if transform == "len":
        try:
            return len(raw)
        except TypeError as exc:
            raise Unknown(f"没有长度：{raw!r}") from exc
    if transform == "len_set":
        return len(set(raw))
    if transform == "distinct_values":
        return len(set(raw.values() if isinstance(raw, Mapping) else raw))
    if transform == "count_post":
        return sum(1 for row in raw if str(row[0]).upper() == "POST")
    if transform == "count_post_prefix":
        return sum(1 for row in raw
                   if str(row[0]).upper() == "POST" and str(row[1]).startswith(str(arg)))
    if transform == "count_paths":
        return sum(1 for row in raw if row[1] in tuple(arg or ()))
    if transform == "index1":
        try:
            return 1 + tuple(raw).index(arg)
        except ValueError as exc:
            raise Unknown(f"{arg!r} 不在 {raw!r} 里") from exc
    raise Unknown(f"未知的 transform：{transform!r}")


def compute_source(spec: Mapping[str, Any], *, face: Any = None,
                   root: str | Path | None = None) -> int:
    """按一条来源登记现算一个整数；算不出来抛 :class:`Unknown`。"""
    kind = str(spec.get("kind") or "")
    transform = str(spec.get("transform") or "value")
    arg = spec.get("arg")
    if kind == "py":
        module = import_module(str(spec["module"]))
        try:
            raw = getattr(module, str(spec["attr"]))
        except AttributeError as exc:
            raise Unknown(f"{spec['module']}.{spec['attr']} 不存在") from exc
        if spec.get("call"):
            raw = raw()
        return _transform(raw, transform, arg)
    if kind == "face":
        if face is None:
            raise Unknown("这一条来源要同一端点的返回体，但调用方没给 face")
        raw = resolve_path(face, str(spec["path"]))
        return _transform(raw, transform, arg)
    if kind in ("disk_lines", "disk_op_count", "disk_glob_len"):
        if root is None:
            raise Unknown("这一条来源要盘上的工作区根，但调用方没给 root")
        base = Path(str(root)).joinpath(*str(spec["path"]).split("/"))
        if kind == "disk_lines":
            if not base.is_file():
                raise Unknown(f"{base} 不在盘上")
            return sum(1 for _line in base.read_text(encoding="utf-8",
                                                     errors="replace").splitlines())
        if kind == "disk_glob_len":
            if not base.is_dir():
                raise Unknown(f"{base} 不在盘上")
            return len(list(base.glob(str(spec.get("pattern") or "*"))))
        if not base.is_file():
            raise Unknown(f"{base} 不在盘上")
        want = str(spec.get("op") or "upsert")
        got = 0
        for line in base.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(row, Mapping) and str(row.get("op") or "") == want:
                got += 1
        return got
    raise Unknown(f"未知的来源 kind：{kind!r}")


def load_json(path: Path) -> Any:
    """读一份判据夹具；读不到 / 不是 JSON ⇒ 断言红（装置坏了，不是被跳过）。"""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:  # noqa: TRY003 - 失败信息带路径
        raise AssertionError(f"判据夹具读不成：{path}（{type(exc).__name__}: {exc}）") from exc


# ============================================================== 前端：TSX 里可见的字面量
def strip_ts_comments(text: str) -> str:
    """剥掉 `/* … */` 与行注释；行号按换行数保持。"""
    text = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    lines: list[str] = []
    for line in text.splitlines():
        stripped = re.sub(r"(?<!:)//.*$", "", line)
        if stripped.lstrip().startswith("//"):
            stripped = ""
        lines.append(stripped)
    return "\n".join(lines)


def jsx_text_runs(text: str) -> list[tuple[int, str]]:
    """`>` 与下一个 `<` 之间的文本节点；含代码字符的那些按代码丢掉。"""
    runs: list[tuple[int, str]] = []
    for m in re.finditer(r">([^<>{}]+)<", text, flags=re.S):
        chunk = m.group(1)
        if not chunk.strip():
            continue
        if any(ch in _CODE_CHARS for ch in chunk):
            continue
        if re.search(r"[A-Za-z_$][\w$]*\s*(?:===|!==|=>|\+=)", chunk):
            continue
        runs.append((text.count("\n", 0, m.start(1)) + 1, chunk))
    return runs


def visible_literals(text: str) -> list[tuple[int, str, str]]:
    """一份 TSX 的可见字面量：`(行号, 属性名或标记, 字面量内容)`。"""
    out: list[tuple[int, str, str]] = []
    for name in VISIBLE_PROPS:
        pattern = (r"\b" + re.escape(name) +
                   r"\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|\{(`[^`]*`|\"[^\"]*\"|'[^']*')\})")
        for m in re.finditer(pattern, text):
            body = (m.group(1) if m.group(1) is not None else
                    (m.group(2) if m.group(2) is not None else m.group(3)))
            out.append((text.count("\n", 0, m.start()) + 1, name, body))
    for m in re.finditer(r"`([^`]*)`", text):
        out.append((text.count("\n", 0, m.start()) + 1, "<template>", m.group(1)))
    for line, chunk in jsx_text_runs(text):
        out.append((line, "<jsx>", chunk))
    return out


def scan_page(sources: Mapping[str, str]) -> list[Hit]:
    """扫一组 `(仓库相对路径 → 源码)` 里的计数主张（按 `file, line, numeral` 排序）。"""
    hits: list[Hit] = []
    for rel, raw in sources.items():
        text = strip_ts_comments(raw)
        for line, prop, body in visible_literals(text):
            interpolated = "{" in body or "${" in body
            for claim in numeral_claims(body):
                hits.append(Hit(rel, line, prop, claim.word, claim.quantifier,
                                claim.value, body.strip(), interpolated))
    hits.sort(key=lambda h: (h.file, h.line, h.numeral))
    return hits


def ui_sources(pattern: str = "**/*.tsx") -> dict[str, str]:
    """`ui/src` 下的全部 `.tsx`：仓库相对路径（`/` 分隔）→ 源码。"""
    out: dict[str, str] = {}
    for path in sorted(UI_SRC.glob(pattern)):
        out[str(path.relative_to(REPO)).replace("\\", "/")] = path.read_text(encoding="utf-8")
    return out


def registry_key(file: str, numeral: str, quantifier: str) -> tuple[str, str, str]:
    """B 半的登记键：`(文件, 数词, 量词)` —— 与业主那条规则逐字同形。"""
    return (str(file), str(numeral), str(quantifier))
