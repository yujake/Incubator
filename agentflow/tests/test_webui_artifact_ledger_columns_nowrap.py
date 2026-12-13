# -*- coding: utf-8 -*-
"""判据：产物台账的「任务 / 字节 / 登记时间」三列不折行，窄屏由容器横向滚。

## 现场（真机截图 `temp/v-artifacts.png`）

台账只有几列的地方被表头的其余列挤到几个字符宽：`t-000002` 被折成 `t-` 加
`000002` 两行，`2026-12-10T16:02:43+08:00` 也被折成两行。处置：三列各自带一个
class（页面侧），`theme/app.css` 的 `.artifacts-scroll` 段给它们 `min-width` 与
`white-space: nowrap`，整表放在 `overflow-x: auto` 的容器里。

## 判据（成对）

| # | 判据 | 反真空 |
|---|---|---|
| ① | 页面给 `bytes` / `task_id` / `at` 三列挂了 `col-bytes` / `col-task` / `col-at`，台账表在 `.artifacts-scroll` 容器里 | ③ |
| ② | 三列的选择器都带 `white-space: nowrap` 与 `min-width`；容器 `overflow-x: auto` | ④ |
| ③ | 摘掉 `task_id` 那一列的 class ⇒ ① 的检查函数必红 | -- |
| ④ | 摘掉 `td.col-task` 的 `white-space: nowrap` ⇒ ② 的检查函数必红 | -- |

另有一条渲染正控：用 `tests/nodejs.py` 把 `Table.tsx` 真转成 ESM、判据注入 `h`，
把解析出来的 class 挂到三列上渲染一行，取 `td` 的 `class` 与文本 —— 证明这一层
真的把 class 落到单元格上，而且 `t-000002` 在一个格子里是一整段文本。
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
ARTIFACTS_TSX = UI_SRC / "pages" / "Artifacts.tsx"
TABLE_TSX = UI_SRC / "components" / "Table.tsx"
APP_CSS = UI_SRC / "theme" / "app.css"

#: 三列的键 → 页面该挂的 class。
WANT: dict[str, str] = {
    "bytes": "col-bytes",
    "task_id": "col-task",
    "at": "col-at",
}

#: 一行三条读数的样本（`task_id` 是截图里被折行的那一个）。
ROW: dict[str, Any] = {
    "bytes": 2285,
    "task_id": "t-000002",
    "at": "2026-12-10T16:02:43+08:00",
}

_COLUMN_KEY = re.compile(r'key: "([a-z_]+)"')
_CLASS_NAME = re.compile(r'className:\s*"([^"]+)"')
_CSS_RULE = re.compile(r"([^{}]+)\{([^{}]*)\}")


def _ledger_block(text: str) -> str:
    """产物台账那张 Card 的源码（到下一张 `<Card` 为止）。"""
    at = text.find("title={ARTIFACT_CARDS.ledger}")
    assert at >= 0, "Artifacts 页没有产物台账那张 Card"
    nxt = text.find("<Card", at)
    return text[at:nxt if nxt >= 0 else len(text)]


def _column_sources(block: str) -> dict[str, str]:
    """每个列定义的源码窗口（从这一列的 `key:` 到下一列的 `key:`）。"""
    marks = list(_COLUMN_KEY.finditer(block))
    out: dict[str, str] = {}
    for index, mark in enumerate(marks):
        end = marks[index + 1].start() if index + 1 < len(marks) else len(block)
        out.setdefault(mark.group(1), block[mark.start():end])
    return out


def _column_classes(block: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for key, window in _column_sources(block).items():
        found = _CLASS_NAME.search(window)
        if found is not None:
            out[key] = found.group(1)
    return out


def _page_problems(block: str) -> list[str]:
    """① 的检查函数：三列都挂了对的 class，且台账表在滚动容器里。"""
    problems: list[str] = []
    classes = _column_classes(block)
    for key, want in WANT.items():
        got = classes.get(key, "")
        if got != want:
            problems.append(f"「{key}」列的 className 是 {got!r}（要 {want!r}）")
    if re.search(r'<div class="artifacts-scroll">\s*<PagedTable', block) is None:
        problems.append("产物台账那张表不在 `<div class=\"artifacts-scroll\">` 里"
                        "（窄屏没有横向滚的容器）")
    return problems


def _decls_for(css: str, needle: str) -> list[str]:
    out: list[str] = []
    for match in _CSS_RULE.finditer(css):
        selectors = [one.strip() for one in match.group(1).split(",")]
        if any(needle in one for one in selectors):
            out.append(match.group(2))
    return out


def _css_problems(css: str) -> list[str]:
    """② 的检查函数：三列都 nowrap 且有下限宽度；容器能横向滚。"""
    problems: list[str] = []
    for key, cls in WANT.items():
        decls = _decls_for(css, f"td.{cls}")
        if not decls:
            problems.append(f"没有 `td.{cls}` 的列宽规则（「{key}」列还会被压窄）")
            continue
        if not any("white-space: nowrap" in one for one in decls):
            problems.append(f"`td.{cls}` 没有 `white-space: nowrap`（「{key}」列仍会折行）")
        if not any(re.search(r"min-width:\s*\d+px", one) for one in decls):
            problems.append(f"`td.{cls}` 没有 `min-width`（「{key}」列仍会被压到几个字符宽）")
    if not any("overflow-x: auto" in one for one in _decls_for(css, ".artifacts-scroll")):
        problems.append("`.artifacts-scroll` 没有 `overflow-x: auto`（宽表会被裁掉）")
    return problems


# ====================================================================== node 转轮
_RUNNER_JS = r"""
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const [tablePath, payloadPath] = process.argv.slice(2);
const T = await import(pathToFileURL(tablePath).href);
const payload = JSON.parse(readFileSync(payloadPath, "utf8"));

function textOf(value) {
  if (value === null || value === undefined || typeof value === "boolean") return "";
  if (Array.isArray(value)) return value.map(textOf).join("\n");
  if (typeof value === "string" || typeof value === "number") return String(value);
  if (typeof value !== "object") return "";
  if (typeof value.type === "function") return textOf(value.type(value.props || {}));
  return textOf(value.children);
}

function collect(value, out) {
  if (Array.isArray(value)) { for (const one of value) collect(one, out); return out; }
  if (value === null || value === undefined || typeof value !== "object") return out;
  if (typeof value.type === "function") return collect(value.type(value.props || {}), out);
  const props = value.props || {};
  if (value.type === "td") {
    out.cells.push({
      col: String(props["data-col"] || ""),
      cls: String(props["class"] || ""),
      text: textOf(value.children),
    });
  }
  collect(value.children, out);
  return out;
}

const columns = payload.columns.map((one) => ({
  key: one.key,
  title: one.title,
  className: one.className,
  render: (row) => String(row[one.key]),
}));
const tree = T.Table({ rows: [payload.row], columns, empty: "没有行" });
const out = { error: "", cells: [] };
try {
  collect(tree, out);
} catch (e) {
  out.error = String(e && e.stack ? e.stack : e);
}
process.stdout.write(JSON.stringify(out));
"""


def _write(path: pathlib.Path, text: str) -> pathlib.Path:
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def _render(tmp_path: pathlib.Path, classes: dict[str, str]) -> dict[str, Any]:
    tmp_path.mkdir(parents=True, exist_ok=True)
    _write(tmp_path / "h.mjs",
           "export const h = (type, props, ...children) => "
           "({ type, props: props || {}, children });\n"
           "export const Fragment = (props) => props.children;\n")
    NODE.transpile(TABLE_TSX, tmp_path / "Table.mjs", jsx_factory="h")
    table = tmp_path / "Table.mjs"
    _write(table, 'import { h } from "./h.mjs";\n' + table.read_text(encoding="utf-8"))
    columns = [
        {"key": key, "title": key, "className": classes.get(key, "")}
        for key in WANT
    ]
    payload = _write(tmp_path / "payload.json", json.dumps(
        {"columns": columns, "row": ROW}, ensure_ascii=False))
    runner = _write(tmp_path / "runner.mjs", _RUNNER_JS)
    got = NODE.run_json(runner, str(table), str(payload),
                        what="把产物台账这三列真渲染一遍失败")
    assert got["error"] == "", got["error"]
    return got


def _render_problems(got: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    cells = {str(one["col"]): one for one in got["cells"]}
    for key, cls in WANT.items():
        cell = cells.get(key)
        if cell is None:
            problems.append(f"渲染出来的表没有 {key} 那一格")
            continue
        if cls not in str(cell["cls"]).split():
            problems.append(f"{key} 那一格的 class 是 {cell['cls']!r}（要包含 {cls!r}）")
        want = str(ROW[key])
        if cell["text"] != want:
            problems.append(f"{key} 那一格的文本是 {cell['text']!r}（要 {want!r}）")
    return problems


# ====================================================================== 正控
def test_the_three_columns_carry_nowrap_classes_and_the_ledger_scrolls() -> None:
    """① 正控：页面三列挂了 class，台账表在滚动容器里。"""
    block = _ledger_block(ARTIFACTS_TSX.read_text(encoding="utf-8"))
    assert _page_problems(block) == [], _page_problems(block)


def test_the_css_makes_the_three_columns_nowrap_with_a_min_width() -> None:
    """② 正控：三列 nowrap + min-width；容器 overflow-x: auto。"""
    css = APP_CSS.read_text(encoding="utf-8")
    assert _css_problems(css) == [], _css_problems(css)


def test_the_task_cell_really_gets_the_class_and_the_id_is_one_text(
        tmp_path: pathlib.Path) -> None:
    """渲染正控：class 落到 `td` 上，`t-000002` 在一个格子里是一整段文本。"""
    block = _ledger_block(ARTIFACTS_TSX.read_text(encoding="utf-8"))
    classes = _column_classes(block)
    got = _render(tmp_path, classes)
    assert _render_problems(got) == [], _render_problems(got)


# ====================================================================== 反真空
def test_dropping_the_task_class_reds_the_page_check() -> None:
    """③ 反真空：摘掉 `task_id` 那一列的 class ⇒ ① 必红。"""
    text = ARTIFACTS_TSX.read_text(encoding="utf-8")
    block = _ledger_block(text)
    assert _page_problems(block) == [], "前提：页面本来是绿的"
    doctored = block.replace('className: "col-task"', "", 1)
    problems = _page_problems(doctored)
    assert problems, "摘掉 col-task 之后页面判据居然还是绿的"
    assert any("task_id" in one for one in problems), problems


def test_dropping_nowrap_reds_the_css_check() -> None:
    """④ 反真空：摘掉 `td.col-task` 的 nowrap ⇒ ② 必红。"""
    css = APP_CSS.read_text(encoding="utf-8")
    assert _css_problems(css) == [], "前提：CSS 本来是绿的"
    old = (".artifacts-scroll table.grid td.col-task {\n"
           "  min-width: 92px;\n"
           "  white-space: nowrap;\n"
           "}")
    assert old in css, "打桩点不在盘上"
    doctored = css.replace(old, ".artifacts-scroll table.grid td.col-task {\n"
                                "  min-width: 92px;\n"
                                "}", 1)
    problems = _css_problems(doctored)
    assert problems, "摘掉 nowrap 之后 CSS 判据居然还是绿的"
    assert any("col-task" in one and "nowrap" in one for one in problems), problems
