# -*- coding: utf-8 -*-
"""判据（前端）：义务表的「收件实例 / 父台账号」主显示是实例级绝对编码。

## 现场

- 父台账号一列印的是 `parent_task_id`（任务号）：`lp-ball-6` 的 `t-000064` 与
  `t-000021` 是同一名册项 B1 的两次 bind；拿任务号当身份，换个号就换个人。
- 收件实例一列印的是 `D-upper` / `B-num46` / `D1` 这类地址；`D1` 在两个父下各一个。
- 父为空的行印「—（没有父）」：它其实有「按实例地址等它起跑」「按角色地址」
  「老行判不了」三种形态。

## 判据（成对）

| # | 判据 | 反真空 |
|---|---|---|
| ① | 父行渲染出生号 `t-000021`，任务号 `t-000064` 不上屏（只在行级 `data-*`） | ③ |
| ② | 无父行渲染「框架开项」，不渲染「没有父」 | —— |
| ③ | 把 `parent_code` 换回任务号 ⇒ ① 的检查函数必红 | —— |
| ④ | 收口 / 叫醒行 / 投给谁不再是独立列；读数在 `title` 与行级 `data-*` | —— |

取样方式与 `test_webui_idempotency_key_is_hidden_by_default.py` 同一套：用
`tests/nodejs.py` 把 `Table.tsx` / `obligationsView.ts` 转成 ESM，判据自己注入 `h`
渲染成 vnode 树；正文、`title`、行级 `data-*` 分开取 —— 正文里没有任务号才算
不上屏；`data-*` 里有才是可取样。
"""
from __future__ import annotations

import json
import pathlib
from typing import Any, Mapping

import nodejs as NODE

REPO = pathlib.Path(__file__).resolve().parents[1]
UI = REPO / "ui" / "src"
TABLE = UI / "components" / "Table.tsx"
VIEW = UI / "obligationsView.ts"

PARENT_TASK_ID = "t-000064"
PARENT_CODE = "t-000021"
INSTANCE_CODE = "t-000141"
PARENT_ROW = "t-000101"
FRAMEWORK_ROW = "t-000102"

ROWS: list[dict[str, Any]] = [
    {
        "task_id": PARENT_ROW, "key": "d-handoff@000079", "family": "d-handoff",
        "role": "D",
        "recipient_instance": "B1", "recipient_instance_code": "",
        "recipient_address": "",
        "recipient_code": PARENT_CODE, "recipient_code_name": "B1",
        "recipient_code_source": "parent_task_id",
        "recipient_code_why": f"父行 {PARENT_TASK_ID} 是实例 B1 的一次 bind；"
                              f"它的出生号是 {PARENT_CODE}（不是任务号）",
        "parent_task_id": PARENT_TASK_ID, "parent_code": PARENT_CODE,
        "parent_code_name": "B1", "parent_kind": "instance",
        "parent_why": f"父行 {PARENT_TASK_ID} 是实例 B1 的一次 bind；"
                      f"它的出生号是 {PARENT_CODE}（不是任务号）",
        "item_state": "seen", "item_close": "", "opened_at": "",
        "wake_task_id": "", "addressed": "parent", "detail": "父行是 B1 的第二次 bind",
    },
    {
        "task_id": FRAMEWORK_ROW, "key": "b-register@000003", "family": "b-register",
        "role": "B",
        "recipient_instance": "B-reg-e-conj", "recipient_instance_code": "",
        "recipient_address": "",
        "recipient_code": INSTANCE_CODE, "recipient_code_name": "B-reg-e-conj",
        "recipient_code_source": "instance_label",
        "recipient_code_why": f"板项行的地址 B-reg-e-conj 对上名册项出生号 {INSTANCE_CODE}",
        "parent_task_id": "", "parent_code": "", "parent_code_name": "",
        "parent_kind": "framework",
        "parent_why": "框架开项：这条义务由框架按盘上事实开出，不是哪一趟父代理派的；"
                      "开项时按实例地址找在飞的那一趟没找到，只留实例地址在板上",
        "item_state": "queued", "item_close": "", "opened_at": "",
        "wake_task_id": "", "addressed": "instance", "detail": "只记实例地址",
    },
]

_RUNNER_JS = r"""
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const [tablePath, viewPath, payloadPath] = process.argv.slice(2);
const T = await import(pathToFileURL(tablePath).href);
const V = await import(pathToFileURL(viewPath).href);
const payload = JSON.parse(readFileSync(payloadPath, "utf8"));

function walk(v, out) {
  if (v === null || v === undefined || typeof v === "boolean") return out;
  if (Array.isArray(v)) { for (const x of v) walk(x, out); return out; }
  if (typeof v === "string" || typeof v === "number") { out.text.push(String(v)); return out; }
  if (typeof v !== "object") return out;
  if (typeof v.type === "function") return walk(v.type(v.props || {}), out);
  const props = v.props || {};
  const attrs = {};
  for (const [k, val] of Object.entries(props)) {
    if (typeof val !== "string" && typeof val !== "number") continue;
    if (k.startsWith("data-") || k === "title") attrs[k] = String(val);
  }
  if (v.type === "tr") out.trows.push(attrs);
  for (const [k, val] of Object.entries(attrs)) out.attrs.push([k, val]);
  walk(v.children, out);
  return out;
}

function sample(value) {
  const out = walk(value, { text: [], attrs: [], trows: [] });
  return { text: out.text.join("\n"), attrs: out.attrs, trows: out.trows };
}

const swapped = payload.rows.map((r) => (
  r.task_id === payload.swapTask ? { ...r, parent_code: r.parent_task_id } : r
));
const base = { columns: V.obligationColumns(), empty: "没有义务。",
               rowKey: (r) => r.task_id, rowAttrs: V.obligationRowAttrs };
const out = {
  headers: V.obligationColumns().map((c) => c.title),
  default: sample(T.Table({ ...base, rows: payload.rows })),
  swapped: sample(T.Table({ ...base, rows: swapped })),
};
process.stdout.write(JSON.stringify({ error: "", ...out }));
"""


def _write(path: pathlib.Path, text: str) -> pathlib.Path:
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def _linked_module(source: pathlib.Path, dest: pathlib.Path) -> pathlib.Path:
    """转译一份 tsx/ts 成 ESM，补上判据自己的 `h`。"""
    NODE.transpile(source, dest, jsx_factory="h")
    text = dest.read_text(encoding="utf-8")
    return _write(dest, 'import { h } from "./h.mjs";\n' + text)


def _render(tmp_path: pathlib.Path) -> dict[str, Any]:
    tmp_path.mkdir(parents=True, exist_ok=True)
    _write(tmp_path / "h.mjs",
           "export const h = (type, props, ...children) => "
           "({ type, props: props || {}, children });\n"
           "export const Fragment = (props) => props.children;\n")
    table = _linked_module(TABLE, tmp_path / "table.mjs")
    view = NODE.transpile(VIEW, tmp_path / "view.mjs")
    payload = _write(tmp_path / "rows.json", json.dumps(
        {"rows": ROWS, "swapTask": PARENT_ROW}, ensure_ascii=False))
    runner = _write(tmp_path / "runner.mjs", _RUNNER_JS)
    got = NODE.run_json(runner, str(table), str(view), str(payload),
                        what="把义务表真渲染一遍失败")
    assert got["error"] == "", got["error"]
    return got


def _row_attr(sample: Mapping[str, Any], task_id: str, name: str) -> str:
    for row in sample["trows"]:
        if row.get("data-obligation-task-id") == task_id:
            return str(row.get(name, ""))
    return ""


def _attr(sample: Mapping[str, Any], name: str) -> str:
    for key, value in sample["attrs"]:
        if key == name:
            return str(value)
    return ""


def _parent_task_id_on_screen(sample: Mapping[str, Any]) -> list[str]:
    """① 的检查函数：任务号出现在正文里 ⇒ 拿它冒充了身份。"""
    return [f"正文里印出了任务号 {PARENT_TASK_ID}（应只出现在 data-parent-task-id）"
            ] if PARENT_TASK_ID in sample["text"] else []


# ====================================================================== 判据本体
def test_a_parent_row_renders_the_birth_code_not_the_task_id(tmp_path) -> None:
    """① 正控：出生号上屏、任务号只在 data-* 里。"""
    got = _render(tmp_path)
    sample = got["default"]
    assert PARENT_CODE in sample["text"], sample["text"]
    assert _parent_task_id_on_screen(sample) == [], _parent_task_id_on_screen(sample)
    assert _row_attr(sample, PARENT_ROW, "data-parent-task-id") == PARENT_TASK_ID
    assert _row_attr(sample, PARENT_ROW, "data-parent-code") == PARENT_CODE
    assert _row_attr(sample, PARENT_ROW, "data-parent-kind") == "instance"
    assert _row_attr(sample, PARENT_ROW, "data-recipient-code") == PARENT_CODE


def test_a_framework_row_renders_the_word_not_no_parent(tmp_path) -> None:
    """② 正控：无父行印「框架开项」，不印「没有父」。"""
    got = _render(tmp_path)
    sample = got["default"]
    assert "框架开项" in sample["text"], sample["text"]
    assert "没有父" not in sample["text"], sample["text"]
    assert _row_attr(sample, FRAMEWORK_ROW, "data-parent-kind") == "framework"
    assert _row_attr(sample, FRAMEWORK_ROW, "data-parent-code") == ""
    assert _row_attr(sample, FRAMEWORK_ROW, "data-parent-task-id") == ""


def test_the_instance_column_shows_the_code_and_keeps_the_name(tmp_path) -> None:
    """收件实例：主显示出生号，名册名作次要；原地址留在 data-recipient-label。"""
    got = _render(tmp_path)
    sample = got["default"]
    assert INSTANCE_CODE in sample["text"], sample["text"]
    assert "B-reg-e-conj" in sample["text"], sample["text"]
    assert _row_attr(sample, FRAMEWORK_ROW, "data-recipient-code") == INSTANCE_CODE
    assert _row_attr(sample, FRAMEWORK_ROW, "data-recipient-label") == "B-reg-e-conj"


def test_the_three_dead_columns_are_not_standalone(tmp_path) -> None:
    """④ 收口 / 叫醒行 / 投给谁不再是独立列；读数进 title 与行级 data-*。"""
    got = _render(tmp_path)
    headers = [str(x) for x in got["headers"]]
    for dead in ("收口", "叫醒行", "投给谁"):
        assert dead not in headers, headers
    assert any("收件实例" in x for x in headers), headers
    assert any("父台账号" in x for x in headers), headers
    sample = got["default"]
    assert _row_attr(sample, PARENT_ROW, "data-item-close") == ""
    assert _row_attr(sample, PARENT_ROW, "data-wake-task-id") == ""
    assert _row_attr(sample, PARENT_ROW, "data-addressed") == "parent"
    titles = [v for k, v in sample["attrs"] if k == "title"]
    assert any("收口：" in t and "叫醒行：" in t for t in titles), titles


def test_anti_vacuum_swapping_the_code_for_the_task_id_reds_the_positive(
        tmp_path) -> None:
    """③ 反真空：把 `parent_code` 换成任务号 ⇒ ① 的检查函数必红。"""
    got = _render(tmp_path)
    assert _parent_task_id_on_screen(got["default"]) == [], "前提：默认视图本来是绿的"
    assert PARENT_TASK_ID in got["swapped"]["text"], (
        "换回任务号之后正文里仍读不到它 ⇒ ① 没有承重")
    assert _parent_task_id_on_screen(got["swapped"]), (
        "把出生号换回任务号之后 ① 仍然绿 ⇒ 判据真空")
