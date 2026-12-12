# -*- coding: utf-8 -*-
"""证据面各栏的表格宽度口径（2026-12-12 真机 `my-research-3` 的证据链页）。

## 现场（真机截图 `temp/z-evidence.png`）

「猜想与反例」那一栏的列名（状态 / 形态 / 可检验 / 陈述 / 反例实验 / 相关实验）
被压成一列一个字，单元格也跟着竖排 —— 与命题台账改前那一笔同一个毛病。
根因不是数据：`table.grid` 带 `width: 100%`，而中文的最小内容宽度只有一个字，
列一多浏览器就按一个字一列去分；这一栏既没有滚动容器，也没有列宽下限。
同一张页上「命题台账」的「五位」一格是另一半：五个徽标 `flex-wrap: wrap`
在窄格里换行，竖着堆成一列。

## 判据（成对：正控 + 反真空）

| # | 判据 | 反真空 |
|---|---|---|
| ① 猜想表 | 每列表头 `white-space: nowrap`、容器 `overflow-x: auto`、每列有 `min-width`；每格一行（无 `\\n`，长度 > 1） | ③ |
| ② 五位 | 五个徽标在同一个行内（`display` 起 `inline` 一族、父级 `flex-wrap: nowrap`），格本身 `nowrap` 且能横滚 | ④ |
| ③ | 摘掉 `nowrap` / `overflow-x: auto` ⇒ ① 必红 | -- |
| ④ | 把 `.five-bits` 打回 `flex` + `wrap` ⇒ ② 必红 | -- |

另有一条结构正控：证据面每一张表都在滚动容器（`.evidence-scroll` /
`.ledger-scroll`）里，正文列都走同一个 `CellText`（单行省略号 + 悬停全文）——
新加一栏时忘了包容器或忘了挂正文组件，这两条当场红。

渲染取样用 `tests/nodejs.py`：把 `Table.tsx` / `CellText.tsx` / `FiveBits.tsx` /
`statementLedger.ts` 真转成 ESM，判据注入 `h`，把「猜想与反例」那一栏按页面源码里的
列定义（键 / 列名 / class）真渲染一行，再把 CSS 逐条落到渲染树的元素上取有效值
（不引浏览器、不做布局，只判样式口径）。
"""
from __future__ import annotations

import json
import pathlib
import re
from typing import Any

import nodejs as NODE

#: 交付包根（`agentflow/`）。
REPO = pathlib.Path(__file__).resolve().parents[1]
UI_SRC = REPO / "ui" / "src"
EVIDENCE_TSX = UI_SRC / "pages" / "Evidence.tsx"
TABLE_TSX = UI_SRC / "components" / "Table.tsx"
CELL_TEXT_TSX = UI_SRC / "components" / "CellText.tsx"
FIVE_BITS_TSX = UI_SRC / "components" / "FiveBits.tsx"
LEDGER_TS = UI_SRC / "statementLedger.ts"
APP_CSS = UI_SRC / "theme" / "app.css"

#: 猜想表这一行的取样读数：每一格都是多字，才判得出"一格一字"（列名同理）。
CONJECTURE_ROW: dict[str, Any] = {
    "conjecture_id": "000000",
    "status_word": "已否证",
    "form": "universal",
    "testable": {"params": "n,k", "bounds": "n≥3", "why": "逐点可枚举"},
    "statement": "设 G 是 n 点连通图，则存在一条经过每个顶点的三角形。",
    "counterexample_experiment_id": "000113",
    "experiment_ids": ["000113", "000116"],
}

#: 五位那一行：三个 pending 加两个不适用（真机截图里就是几个 pending 竖着堆）。
BIT_ROW: dict[str, Any] = {
    "bit_numeric": "pending",
    "bit_proof": "pending",
    "bit_reviewed": "pending",
    "bit_audited": "pending",
    "reviewed_paths": [],
    "formal_paths": [],
}

#: 猜想表渲染出来必须有的七列（列名逐字）。
CONJECTURE_TITLES = ["猜想号", "状态", "形态", "可检验", "陈述", "反例实验", "相关实验"]

#: 正文列（有省略号 + 悬停的那几列）在页面源码里必须走同一个组件。
TEXT_COMPONENT = "CellText"

_COLUMN_KEY = re.compile(r'\bkey:\s*"([^"]+)"')
_COLUMN_TITLE = re.compile(r'\btitle:\s*"([^"]+)"')
_COLUMN_CLASS = re.compile(r'\bclassName:\s*"([^"]+)"')
_CSS_RULE = re.compile(r"([^{}]+)\{([^{}]*)\}", re.S)
_CSS_COMMENT = re.compile(r"/\*.*?\*/", re.S)
_LINE_COMMENT = re.compile(r"(?m)^\s*//.*$")


# ====================================================================== 页面源码
def _page_body() -> str:
    """`Evidence.tsx` 剥过注释的正文（注释里写着改前的坏形态，不参与判据）。"""
    assert EVIDENCE_TSX.is_file(), f"{EVIDENCE_TSX} 不在盘上（判据失去对象）"
    text = EVIDENCE_TSX.read_text(encoding="utf-8")
    return _LINE_COMMENT.sub("", _CSS_COMMENT.sub("", text))


def _block_after(needle: str, body: str) -> str:
    """从 `needle` 起到下一张 `ColumnShell` 为止的那一段（一张栏的源码窗口）。"""
    at = body.find(needle)
    assert at >= 0, f"Evidence 页里找不到 {needle!r} 那一栏"
    ends = [pos for pos in (body.find("<ColumnShell", at), body.find("<Card", at)) if pos >= 0]
    return body[at:min(ends) if ends else len(body)]


def _column_windows(block: str) -> list[dict[str, str]]:
    """一张表里的列定义：`[{"key", "title", "className", "window"}]`（源码窗口逐列切）。"""
    marks = list(_COLUMN_KEY.finditer(block))
    out: list[dict[str, str]] = []
    for index, mark in enumerate(marks):
        end = marks[index + 1].start() if index + 1 < len(marks) else len(block)
        window = block[mark.start():end]
        title = _COLUMN_TITLE.search(window)
        cls = _COLUMN_CLASS.search(window)
        out.append({
            "key": mark.group(1),
            "title": "" if title is None else title.group(1),
            "className": "" if cls is None else cls.group(1),
            "window": window,
        })
    return out


def _all_column_windows() -> list[dict[str, str]]:
    """整页所有列的源码窗口（每张 `PagedTable` 的 `columns={[` 起一段）。"""
    body = _page_body()
    out: list[dict[str, str]] = []
    for match in re.finditer(r"columns=\{\[", body):
        start = match.end()
        stop = body.find("]}\n", start)
        assert stop > start, "页面里有一段 columns={[ 没有收尾"
        out.extend(_column_windows(body[start:stop]))
    return out


# ====================================================================== node 转轮
_RUNNER_JS = r"""
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
import { h } from "./h.mjs";

const [tablePath, cellPath, fivePath, ledgerPath, payloadPath] = process.argv.slice(2);
const T = await import(pathToFileURL(tablePath).href);
const C = await import(pathToFileURL(cellPath).href);
const F = await import(pathToFileURL(fivePath).href);
const L = await import(pathToFileURL(ledgerPath).href);
const payload = JSON.parse(readFileSync(payloadPath, "utf8"));

function textOf(value) {
  if (value === null || value === undefined || typeof value === "boolean") return "";
  if (Array.isArray(value)) return value.map(textOf).join("");
  if (typeof value === "string" || typeof value === "number") return String(value);
  if (typeof value !== "object") return "";
  if (typeof value.type === "function") return textOf(value.type(value.props || {}));
  return textOf(value.children);
}

function flatten(value, out) {
  if (value === null || value === undefined) return out;
  if (Array.isArray(value)) {
    for (const one of value) flatten(one, out);
    return out;
  }
  out.push(value);
  return out;
}

function collect(value, chain, parent, out) {
  for (const node of flatten(value, [])) {
    if (node === null || node === undefined) continue;
    if (typeof node === "string" || typeof node === "number") continue;
    if (typeof node.type === "function") {
      collect(node.type(node.props || {}), chain, parent, out);
      continue;
    }
    const props = node.props || {};
    const tag = typeof node.type === "string" ? node.type : "#fragment";
    const classes = String(props["class"] || "");
    const id = out.length;
    out.push({
      id,
      parent,
      tag,
      classes,
      title: String(props["title"] || ""),
      text: textOf(node.children),
      chain,
    });
    collect(node.children, chain.concat([{ tag, classes }]), id, out);
  }
  return out;
}

const out = { error: "", conjecture: [], bits: [] };
try {
  const row = payload.row;
  // 页面源码里解析出来的列定义：键 / 列名 / class 是真的，正文列真走 CellText。
  const columns = payload.columns.map((one) => ({
    key: one.key,
    title: one.title,
    className: one.className,
    render: (r) => (
      one.text
        ? C.CellText({ value: r[one.key] })
        : String(r[one.key] === undefined || r[one.key] === null ? "" : r[one.key])
    ),
  }));
  const conjecture = h(
    "div",
    { class: "evidence-scroll" },
    T.Table({ rows: [row], columns, empty: "没有行" }),
  );
  const badges = L.fiveBitBadges(payload.bitRow);
  const bits = h(
    "div",
    { class: "ledger-scroll" },
    T.Table({
      rows: [{}],
      columns: [{
        key: "bits",
        title: "五位",
        className: "col-bits",
        render: () => F.FiveBits({ badges }),
      }],
      empty: "没有行",
    }),
  );
  collect(conjecture, [], -1, out.conjecture);
  collect(bits, [], -1, out.bits);
} catch (e) {
  out.error = String(e && e.stack ? e.stack : e);
}
process.stdout.write(JSON.stringify(out));
"""


def _write(path: pathlib.Path, text: str) -> pathlib.Path:
    """判据自己的临时文件一律 LF（R012：写文本要显式控住行尾）。"""
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    return path


def _module(tmp: pathlib.Path, source: pathlib.Path, name: str,
            rewrites: dict[str, str] | None = None) -> pathlib.Path:
    """把一份 .tsx/.ts 转成 ESM：注入 `h`，并把相对 import 指到本目录的 .mjs。"""
    dest = NODE.transpile(source, tmp / name, jsx_factory="h")
    text = dest.read_text(encoding="utf-8")
    for old, new in (rewrites or {}).items():
        text = text.replace(f'"{old}"', f'"{new}"')
    _write(dest, 'import { h } from "./h.mjs";\n' + text)
    return dest


def _render(tmp_path: pathlib.Path, columns: list[dict[str, Any]]) -> dict[str, Any]:
    """真渲染「猜想与反例」一行 + 五位一格，返回两份元素表（含父子与 class）。"""
    _write(tmp_path / "h.mjs",
           "export const h = (type, props, ...children) => "
           "({ type, props: props || {}, children });\n"
           "export const Fragment = (props) => props.children;\n")
    table = _module(tmp_path, TABLE_TSX, "Table.mjs")
    cell = _module(tmp_path, CELL_TEXT_TSX, "CellText.mjs", {"./Table": "./Table.mjs"})
    five = _module(tmp_path, FIVE_BITS_TSX, "FiveBits.mjs")
    ledger = _module(tmp_path, LEDGER_TS, "statementLedger.mjs")
    payload = _write(tmp_path / "payload.json", json.dumps(
        {"row": CONJECTURE_ROW, "bitRow": BIT_ROW, "columns": columns},
        ensure_ascii=False))
    runner = _write(tmp_path / "runner.mjs", _RUNNER_JS)
    got = NODE.run_json(runner, str(table), str(cell), str(five), str(ledger),
                        str(payload), what="把证据面的表格真渲染一遍失败")
    assert got["error"] == "", got["error"]
    return got


# ====================================================================== 样式解析
def _rules(css: str) -> list[tuple[str, dict[str, str], int]]:
    """`app.css` → `[(选择器, 声明, 源序)]`（只认简单选择器：后代 + tag + class）。"""
    text = _CSS_COMMENT.sub("", css)
    out: list[tuple[str, dict[str, str], int]] = []
    for order, match in enumerate(_CSS_RULE.finditer(text)):
        decls = _decls(match.group(2))
        for selector in (one.strip() for one in match.group(1).split(",")):
            if selector and not selector.startswith("@"):
                out.append((selector, decls, order))
    return out


def _decls(body: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for decl in body.split(";"):
        if ":" not in decl:
            continue
        prop, value = decl.split(":", 1)
        out[prop.strip().lower()] = " ".join(value.split())
    return out


def _compound_matches(compound: str, node: dict[str, Any]) -> bool:
    match = re.match(r"^([a-zA-Z][\w-]*)?((?:\.[\w-]+)*)$", compound)
    if match is None:
        return False
    tag = match.group(1)
    classes = [one for one in match.group(2).split(".") if one]
    if tag is not None and node["tag"] != tag:
        return False
    return all(one in node["classes"] for one in classes)


def _selector_matches(selector: str, node: dict[str, Any]) -> bool:
    parts = selector.split()
    if not parts or not _compound_matches(parts[-1], node):
        return False
    ancestors = list(reversed(node["chain"]))
    index = 0
    for part in reversed(parts[:-1]):
        while index < len(ancestors) and not _compound_matches(part, ancestors[index]):
            index += 1
        if index >= len(ancestors):
            return False
        index += 1
    return True


def _specificity(selector: str) -> tuple[int, int]:
    classes = selector.count(".")
    tags = len(re.findall(r"(?:^|\s)([a-zA-Z][\w-]*)", selector))
    return classes, tags


def _decl_value(prop: str, decls: dict[str, str]) -> str | None:
    if prop in decls:
        return decls[prop]
    if prop in ("overflow-x", "overflow-y") and "overflow" in decls:
        parts = decls["overflow"].split()
        if len(parts) == 1:
            return parts[0]
        if len(parts) == 2:
            return parts[0] if prop == "overflow-x" else parts[1]
    return None


def _effective(prop: str, node: dict[str, Any],
               rules: list[tuple[str, dict[str, str], int]]) -> str | None:
    """一条样式在某个元素上的有效值（同分按源序取后写的）。"""
    best: tuple[tuple[tuple[int, int], int], str] | None = None
    for selector, decls, order in rules:
        if not _selector_matches(selector, node):
            continue
        value = _decl_value(prop, decls)
        if value is None:
            continue
        key = (_specificity(selector), order)
        if best is None or key >= best[0]:
            best = (key, value)
    return None if best is None else best[1]


def _nodes(raw: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for one in raw:
        chain = [{"tag": step["tag"],
                  "classes": frozenset(str(step["classes"]).split())}
                 for step in one["chain"]]
        out.append({
            "id": one["id"],
            "parent": one["parent"],
            "tag": one["tag"],
            "classes": frozenset(str(one["classes"]).split()),
            "title": one["title"],
            "text": one["text"],
            "chain": chain,
        })
    return out


def _children(elements: list[dict[str, Any]], parent: dict[str, Any]) -> list[dict[str, Any]]:
    return [one for one in elements if one["parent"] == parent["id"]]


def _find(elements: list[dict[str, Any]], *, tag: str | None = None,
          cls: str | None = None) -> list[dict[str, Any]]:
    return [one for one in elements
            if (tag is None or one["tag"] == tag) and (cls is None or cls in one["classes"])]


def _px(value: str | None) -> float | None:
    if value is None or not value.endswith("px"):
        return None
    try:
        return float(value[:-2])
    except ValueError:
        return None


# ====================================================================== 判据本体
def _conjecture_problems(elements: list[dict[str, Any]],
                         rules: list[tuple[str, dict[str, str], int]]) -> list[str]:
    """① 的检查函数：猜想表的容器 / 表头 / 单元格 / 正文格。"""
    problems: list[str] = []
    roots = _find(elements, cls="evidence-scroll")
    if len(roots) != 1:
        return [f"渲染树里 `.evidence-scroll` 容器有 {len(roots)} 个（要一个）"]
    overflow = _effective("overflow-x", roots[0], rules)
    if overflow != "auto":
        problems.append(f"`.evidence-scroll` 的 overflow-x 是 {overflow!r}（要 auto）")

    headers = _find(elements, tag="th")
    if [one["text"] for one in headers] != CONJECTURE_TITLES:
        problems.append(f"猜想表的列名是 {[one['text'] for one in headers]}（要 {CONJECTURE_TITLES}）")
    for one in headers:
        width = _effective("white-space", one, rules)
        if width != "nowrap":
            problems.append(f"表头 {one['text']!r} 的 white-space 是 {width!r}（要 nowrap）")

    cells = _find(elements, tag="td")
    if len(cells) != len(CONJECTURE_TITLES):
        problems.append(f"渲染出的单元格有 {len(cells)} 个（要 {len(CONJECTURE_TITLES)} 个）")
    for one in cells:
        width = _effective("white-space", one, rules)
        if width != "nowrap":
            problems.append(f"格 {one['text']!r} 的 white-space 是 {width!r}（要 nowrap）")
        if _px(_effective("min-width", one, rules)) is None:
            problems.append(f"格 {one['text']!r} 没有 min-width（列还会被压窄）")
        has_break = "\n" in one["text"]
        if has_break or len(one["text"]) < 2:
            problems.append(
                f"格 {one['text']!r} 是空/一格一字形态"
                f"（长度 {len(one['text'])}，含换行={has_break}）")
        if "col-text" not in one["classes"]:
            continue
        spans = [kid for kid in _children(elements, one) if "cell-text" in kid["classes"]]
        if len(spans) != 1:
            problems.append(f"正文格 {one['text']!r} 里没有唯一的 `.cell-text`（省略号没有落点）")
            continue
        span = spans[0]
        if span["title"] != one["text"]:
            problems.append(f"正文格 {one['text']!r} 的悬停是 {span['title']!r}（要全文）")
        if _effective("text-overflow", span, rules) != "ellipsis":
            problems.append(f"`.cell-text` 没有 text-overflow: ellipsis（格 {one['text']!r}）")
        if "hidden" not in str(_effective("overflow", span, rules)):
            problems.append(f"`.cell-text` 没有 overflow: hidden（省略号不会出现）")
        if _px(_effective("max-width", span, rules)) is None:
            problems.append("`.cell-text` 没有 max-width（裁不出省略号）")
    return problems


def _bits_problems(elements: list[dict[str, Any]],
                   rules: list[tuple[str, dict[str, str], int]]) -> list[str]:
    """② 的检查函数：五位在同一行内，格本身 nowrap 且能横滚。"""
    problems: list[str] = []
    cells = _find(elements, tag="td", cls="col-bits")
    if len(cells) != 1:
        return [f"渲染树里 td.col-bits 有 {len(cells)} 个（要一个）"]
    cell = cells[0]
    if _effective("white-space", cell, rules) != "nowrap":
        problems.append("五位那一格没有 white-space: nowrap（格内仍会折行）")
    if _effective("overflow-x", cell, rules) != "auto":
        problems.append("五位那一格不能横滚（宽度不够时又会竖排）")

    wraps = [kid for kid in _children(elements, cell) if "five-bits" in kid["classes"]]
    if len(wraps) != 1:
        return problems + [f"五位那一格里的 `.five-bits` 有 {len(wraps)} 个（要一个）"]
    wrap = wraps[0]
    display = str(_effective("display", wrap, rules))
    if not display.startswith("inline"):
        problems.append(f"`.five-bits` 的 display 是 {display!r}（要 inline 一族）")
    if _effective("flex-wrap", wrap, rules) != "nowrap":
        problems.append("`.five-bits` 的 flex-wrap 不是 nowrap（五个徽标会换行竖排）")
    if _effective("white-space", wrap, rules) != "nowrap":
        problems.append("`.five-bits` 没有 white-space: nowrap")

    badges = [kid for kid in _children(elements, wrap) if "bit-badge" in kid["classes"]]
    if len(badges) != 5:
        problems.append(f"`.five-bits` 下的徽标有 {len(badges)} 个（要 5 个）")
    for badge in badges:
        if _effective("white-space", badge, rules) != "nowrap":
            problems.append(f"徽标 {badge['text']!r} 自己会折行")
        if not str(_effective("display", badge, rules)).startswith("inline"):
            problems.append(f"徽标 {badge['text']!r} 不是行内元素")
    return problems


def _css_needles() -> list[str]:
    return ["overflow-x: auto", "white-space: nowrap", "text-overflow: ellipsis",
            "max-width: 460px"]


def _stub_css(old: str, new: str) -> str:
    """打桩一份 CSS（反真空用；打桩点不在盘上 ⇒ 判据自己过期，直接红）。"""
    css = APP_CSS.read_text(encoding="utf-8")
    assert old in css, f"打桩点不在盘上：{old!r}"
    return css.replace(old, new, 1)


# ====================================================================== 正控
def test_the_conjecture_table_is_one_line_per_cell(tmp_path: pathlib.Path) -> None:
    """① 正控：表头 / 单元格 nowrap、容器横滚、每列有下限、每格一行。"""
    block = _block_after('title="猜想与反例"', _page_body())
    columns = _column_windows(block)
    assert [one["title"] for one in columns] == CONJECTURE_TITLES, columns
    got = _render(tmp_path, [
        {"key": one["key"], "title": one["title"], "className": one["className"],
         "text": "col-text" in one["className"] and TEXT_COMPONENT in one["window"]}
        for one in columns
    ])
    rules = _rules(APP_CSS.read_text(encoding="utf-8"))
    problems = _conjecture_problems(_nodes(got["conjecture"]), rules)
    assert problems == [], "\n".join(problems)


def test_the_five_bits_are_one_inline_row(tmp_path: pathlib.Path) -> None:
    """② 正控：五个徽标在同一个行内，父级 nowrap，格能横滚。"""
    got = _render(tmp_path, [])
    rules = _rules(APP_CSS.read_text(encoding="utf-8"))
    problems = _bits_problems(_nodes(got["bits"]), rules)
    assert problems == [], "\n".join(problems)


def test_every_evidence_table_has_a_scroll_container_and_one_text_component() -> None:
    """结构正控：每张表都在滚动容器里；正文列只走一个 `CellText`。"""
    body = _page_body()
    tables = [match.start() for match in re.finditer(r"<PagedTable\b", body)]
    assert len(tables) == 11, f"证据页有 {len(tables)} 张 PagedTable（要 11 张：台账 + 十栏）"
    for at in tables:
        before = body[max(0, at - 260):at]
        if re.search(r'<div class="(?:evidence|ledger)-scroll">\s*$', before) is None:
            line = body.count("\n", 0, at) + 1
            raise AssertionError(f"第 {line} 行那张表不在滚动容器里（窄屏会压成竖排字）")
    text_columns = [one for one in _all_column_windows()
                    if "col-text" in one["className"]]
    assert len(text_columns) >= 15, (
        f"只扫到 {len(text_columns)} 个正文列（扫描面低于下限，判据失去对象）")
    for one in text_columns:
        assert TEXT_COMPONENT in one["window"], (
            f"正文列 {one['key']!r}（{one['title']}）没有走 CellText "
            "（省略号与悬停全文没有落点）")


def test_the_css_keeps_the_nowrap_and_ellipsis_needles() -> None:
    """结构正控：CSS 里那几条口径还在（容器 / 表头 / 省略号的落点）。"""
    css = APP_CSS.read_text(encoding="utf-8")
    for needle in _css_needles():
        assert needle in css, f"`.evidence-scroll` 那一段缺 `{needle}`"


# ====================================================================== 反真空
def test_stripping_nowrap_and_overflow_reds_the_conjecture_check(
        tmp_path: pathlib.Path) -> None:
    """③ 反真空：摘掉 `white-space: nowrap` 与 `overflow-x: auto` ⇒ ① 必红。"""
    block = _block_after('title="猜想与反例"', _page_body())
    columns = _column_windows(block)
    got = _render(tmp_path, [
        {"key": one["key"], "title": one["title"], "className": one["className"],
         "text": "col-text" in one["className"] and TEXT_COMPONENT in one["window"]}
        for one in columns
    ])
    elements = _nodes(got["conjecture"])
    good = APP_CSS.read_text(encoding="utf-8")
    assert _conjecture_problems(elements, _rules(good)) == [], "前提：CSS 本来是绿的"

    no_nowrap = _stub_css(
        ".evidence-scroll table.grid th {\n  white-space: nowrap;\n}",
        ".evidence-scroll table.grid th {\n}")
    problems = _conjecture_problems(elements, _rules(no_nowrap))
    assert problems, "摘掉表头的 nowrap 之后判据居然还是绿的"
    assert any("nowrap" in one for one in problems), problems

    no_cell_nowrap = _stub_css(
        ".evidence-scroll table.grid td {\n  min-width: 64px;\n  white-space: nowrap;\n}",
        ".evidence-scroll table.grid td {\n  min-width: 64px;\n}")
    problems = _conjecture_problems(elements, _rules(no_cell_nowrap))
    assert problems, "摘掉单元格的 nowrap 之后判据居然还是绿的"
    assert any("nowrap" in one for one in problems), problems

    no_scroll = _stub_css(
        ".evidence-scroll {\n  overflow-x: auto;",
        ".evidence-scroll {\n  overflow-x: visible;")
    problems = _conjecture_problems(elements, _rules(no_scroll))
    assert problems, "把容器改成不横滚之后判据居然还是绿的"
    assert any("overflow-x" in one for one in problems), problems


def test_wrapping_the_five_bits_again_reds_its_check(tmp_path: pathlib.Path) -> None:
    """④ 反真空：把 `.five-bits` 打回 `flex` + `wrap` ⇒ ② 必红。"""
    got = _render(tmp_path, [])
    elements = _nodes(got["bits"])
    good = APP_CSS.read_text(encoding="utf-8")
    assert _bits_problems(elements, _rules(good)) == [], "前提：CSS 本来是绿的"

    wrapping = _stub_css(
        ".five-bits {\n  display: inline-flex;\n  flex-wrap: nowrap;",
        ".five-bits {\n  display: flex;\n  flex-wrap: wrap;")
    problems = _bits_problems(elements, _rules(wrapping))
    assert problems, "把五位打回换行之后判据居然还是绿的"
    assert any("inline" in one or "flex-wrap" in one for one in problems), problems
