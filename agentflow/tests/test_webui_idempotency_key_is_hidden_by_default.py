# -*- coding: utf-8 -*-
"""判据：幂等键默认不上屏；点开一行才读得到；把那一列加回去必红。

## 现场

业主指着网页「义务」表：``幂等键这么长一条是什么情况，且用户不关心这个不必展示``。
那一格是 ``ObligationRow.key``（板项行的 ``input_key``），形如
``b-register@000014@<64 位 sha256>``。它默认占一整列，把表格撑宽、挤掉真正要看的
「说明」。它的用途只有排障：去重（``obligations._register_item_by_key`` 同键不
重开）、对账（``registration_digest`` 按前缀归族）与判据取样 —— 用户读义务时不
需要它。

## 三条判据

| 条 | 口径 |
|---|---|
| ① | 默认视图的序列化文本（含 ``data-*`` 属性值）里不出现 ``@<64 位十六进制>`` |
| ② | 点开一行之后，明细里读得到同一串原文，且标签逐字是「幂等键（排障用）」、带复制按钮 |
| ③ | 反真空：把 ``key`` 那一列加回默认列 ⇒ ① 的检查函数必须红 |

## 怎么取样

不起浏览器：``Table.tsx`` / ``obligationsView.ts`` / ``ObligationDetail.tsx`` /
``CopyButton.tsx`` 用 ``tests/nodejs.py`` 的那一份帮手转成 ESM，判据自己注入一个
``h``（``{type, props, children}``），把整张表渲染成一棵 vnode 树，再把文本与
``data-*`` 属性值串起来。于是①③量的是真的渲染结果，不是源码里的字面量。

「说明」列另有一条：``<details>`` 的 ``summary`` 文本默认只有前 ``NOTE_SHOWN_CHARS``
个字符 + 展开按钮，``data-detail-total`` 是全文长度 —— 这两格分开量（否则"截断"
与"全文都在"在序列化文本里长得一样）。

节点/依赖缺失 ⇒ ``tests/nodejs.py`` 记 skip（unknown，不记 pass）。
"""
from __future__ import annotations

import json
import pathlib
import re
from typing import Any, Mapping

import nodejs as NODE

REPO = pathlib.Path(__file__).resolve().parents[1]
UI = REPO / "ui" / "src"
TABLE = UI / "components" / "Table.tsx"
VIEW = UI / "obligationsView.ts"
DETAIL = UI / "components" / "ObligationDetail.tsx"
COPY = UI / "components" / "CopyButton.tsx"
PANEL = UI / "components" / "Obligations.tsx"

#: 幂等键的形状：`@` 后面 64 位小写十六进制（族前缀与号不在这一条里）。
IDEM_SHAPE = re.compile(r"@[0-9a-f]{64}\b")

#: 「幂等键（排障用）」那一行的标签逐字。
KEY_LABEL = "幂等键（排障用）"

SHA_A = "ce81530bd677309a3e3cf619280ae9c0edeb52cab425149fa076d86488a2059c"
SHA_B = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"

#: 长到会被「说明」列截断的正文（> NOTE_SHOWN_CHARS，且不含 `@<64 hex>`）。
DETAIL_TEXT = (
    "这是一条必须重送的义务，不是通知：这一条命题被 V 判过缺陷，收口条件是同一份"
    "证明出现更新的、干净的成立行。退回一句「知道了」不会让它消失；两条出路是补齐"
    "之后重新送审，或者明确放弃原命题（放弃时这一项同时作废）。"
)


def _row(task_id: str, key: str) -> dict[str, Any]:
    """一条义务行（`obligations_face.rows[]` 的形状，字段一个不缺）。"""
    return {
        "task_id": task_id,
        "key": key,
        "family": "b-register",
        "role": "B",
        "recipient_instance": "B1",
        "recipient_instance_code": "B1",
        "recipient_address": "B1",
        "parent_task_id": "t-000014",
        "item_state": "queued",
        "item_close": "",
        "opened_at": "2026-12-11T19:00:00+08:00",
        "wake_task_id": "",
        "addressed": "instance",
        "detail": DETAIL_TEXT,
    }


ROWS: list[dict[str, Any]] = [
    _row("t-000101", f"b-register@000014@{SHA_A}"),
    _row("t-000102", f"v-resubmit@000002@{SHA_B}"),
]


_RUNNER_JS = r"""
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const [tablePath, viewPath, detailPath, payloadPath] = process.argv.slice(2);
const T = await import(pathToFileURL(tablePath).href);
const V = await import(pathToFileURL(viewPath).href);
const D = await import(pathToFileURL(detailPath).href);
const payload = JSON.parse(readFileSync(payloadPath, "utf8"));

function walk(v, out) {
  if (v === null || v === undefined || typeof v === "boolean") return out;
  if (Array.isArray(v)) { for (const x of v) walk(x, out); return out; }
  if (typeof v === "string" || typeof v === "number") { out.text.push(String(v)); return out; }
  if (typeof v !== "object") return out;
  if (typeof v.type === "function") return walk(v.type(v.props || {}), out);
  if (v.type === "summary") {
    const inner = { text: [], attrs: [], summaries: [] };
    walk(v.children, inner);
    const summaryText = inner.text.join("");
    out.text.push(summaryText);
    out.summaries.push(summaryText);
    return out;
  }
  const props = v.props || {};
  for (const [k, val] of Object.entries(props)) {
    if (typeof val === "string" || typeof val === "number") {
      if (k.startsWith("data-") || k === "class" || k === "aria-label") out.attrs.push([k, String(val)]);
    }
  }
  walk(v.children, out);
  return out;
}

function sample(value) {
  const out = walk(value, { text: [], attrs: [], summaries: [] });
  return { text: out.text.join("\n"), attrs: out.attrs, summaries: out.summaries };
}

const base = {
  rows: payload.rows,
  columns: V.obligationColumns(),
  empty: "没有义务。",
  rowKey: (r) => r.task_id,
  detail: (r) => D.ObligationDetail({ row: r }),
  onToggleRow: () => {},
};
const out = {
  default: sample(T.Table({ ...base, expandedKey: null })),
  expanded: sample(T.Table({ ...base, expandedKey: payload.rows[0].task_id })),
  withKey: sample(T.Table({
    ...base,
    expandedKey: null,
    columns: [...V.obligationColumns(), { key: "key", title: "幂等键", mono: true }],
  })),
  noteChars: V.NOTE_SHOWN_CHARS,
};
process.stdout.write(JSON.stringify({ error: "", ...out }));
"""


def _write(path: pathlib.Path, text: str) -> pathlib.Path:
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def _linked_module(source: pathlib.Path, dest: pathlib.Path, *,
                   replacements: Mapping[str, str] | None = None) -> pathlib.Path:
    """转译一份 tsx/ts 成 ESM，补上判据自己的 `h`，并把相对 import 接到临时目录。"""
    NODE.transpile(source, dest, jsx_factory="h")
    text = dest.read_text(encoding="utf-8")
    text = 'import { h } from "./h.mjs";\n' + text
    for old, new in (replacements or {}).items():
        text = text.replace(old, new)
    return _write(dest, text)


def _render(tmp_path: pathlib.Path) -> dict[str, Any]:
    """把义务表真渲染一遍：返回默认 / 展开 / 加回键列三份取样。"""
    tmp_path.mkdir(parents=True, exist_ok=True)
    _write(tmp_path / "h.mjs",
           "export const h = (type, props, ...children) => ({ type, props: props || {}, children });\n"
           "export const Fragment = (props) => props.children;\n")
    table = _linked_module(TABLE, tmp_path / "table.mjs")
    _linked_module(COPY, tmp_path / "copy.mjs")
    view = NODE.transpile(VIEW, tmp_path / "view.mjs")
    detail = _linked_module(DETAIL, tmp_path / "detail.mjs", replacements={
        '"../obligationsView"': '"./view.mjs"',
        '"./CopyButton"': '"./copy.mjs"',
    })
    # 断言这几份模块没有在转译后留下别的运行期相对 import（判据自己接不住那种模块）。
    for path in (view, table, detail, tmp_path / "copy.mjs"):
        body = path.read_text(encoding="utf-8")
        leftovers = [ln for ln in body.splitlines()
                     if ln.startswith("import ") and ('"./' in ln or '"../' in ln)
                     and '"./h.mjs"' not in ln and '"./table.mjs"' not in ln
                     and '"./view.mjs"' not in ln and '"./copy.mjs"' not in ln]
        assert not leftovers, f"{path.name} 还有判据没接上的 import：{leftovers}"
    payload = _write(tmp_path / "rows.json",
                     json.dumps({"rows": ROWS}, ensure_ascii=False))
    runner = _write(tmp_path / "runner.mjs", _RUNNER_JS)
    got = NODE.run_json(runner, str(table), str(view), str(detail), str(payload),
                        what="把义务表真渲染一遍失败")
    assert got["error"] == "", got["error"]
    return got


def _sampled_text(sample: Mapping[str, Any]) -> str:
    """序列化文本：正文 + 所有 `data-*` / class / aria 属性值（属性也不能漏键）。"""
    attrs = " ".join(f"{k}={v}" for k, v in sample["attrs"])
    return f"{sample['text']}\n{attrs}"


def _key_problems(sample: Mapping[str, Any]) -> list[str]:
    """① 的检查函数（纯函数：反真空喂「加回键列」的那一份也能用）。"""
    text = _sampled_text(sample)
    return [f"默认视图里出现了幂等键：{m.group(0)}"
            for m in IDEM_SHAPE.finditer(text)]


def _note_problems(sample: Mapping[str, Any], shown: int) -> list[str]:
    """④ 的检查函数：说明列默认只显示前 `shown` 字，全文长度另给一格。"""
    problems: list[str] = []
    attrs = dict((k, v) for k, v in sample["attrs"])
    if attrs.get("data-detail-clip") != str(shown):
        problems.append(f"说明列没有 data-detail-clip={shown}（读到 {attrs.get('data-detail-clip')!r}）")
    if attrs.get("data-detail-shown") != str(shown):
        problems.append(f"说明列没有 data-detail-shown={shown}（读到 {attrs.get('data-detail-shown')!r}）")
    if attrs.get("data-detail-total") != str(len(DETAIL_TEXT)):
        problems.append(
            f"说明列 data-detail-total 不是全文长度 {len(DETAIL_TEXT)}"
            f"（读到 {attrs.get('data-detail-total')!r}）")
    summaries = [s for s in sample["summaries"] if "展开全文" in s]
    if not summaries:
        problems.append("说明列没有可点的「展开全文」（summary 里读不到它）")
    elif not any(0 < len(s) <= shown + 16 for s in summaries):
        problems.append(
            f"说明列的默认摘要没有被截到前 {shown} 字（读到 {[len(s) for s in summaries]}）")
    return problems


# ====================================================================== 判据本体
def test_default_view_has_no_idempotency_key(tmp_path: pathlib.Path) -> None:
    """① 正控：默认视图的序列化文本与属性里没有 `@<64 hex>`。"""
    got = _render(tmp_path)
    problems = _key_problems(got["default"])
    assert problems == [], "\n".join(problems)
    # 前提：这一份取样里表格真的渲染了（不是空表 / 没读到行）。
    for row in ROWS:
        assert row["family"] in got["default"]["text"], row["family"]


def test_the_detail_row_shows_the_key_and_a_copy_button(tmp_path: pathlib.Path) -> None:
    """② 正控：点开一行 ⇒ 明细里读得到同一串原文、标签逐字、带复制。"""
    got = _render(tmp_path)
    sample = got["expanded"]
    text = sample["text"]
    assert KEY_LABEL in text, f"明细里没有「{KEY_LABEL}」：{text}"
    for row in ROWS[:1]:
        assert row["key"] in text, f"明细里读不到幂等键原文：{row['key']}"
    attrs = dict((k, v) for k, v in sample["attrs"])
    copies = [v for k, v in sample["attrs"] if k == "data-copy-text"]
    assert ROWS[0]["key"] in copies, (
        f"明细里的复制按钮没有带上原文：{copies!r}")
    # 明细里可能还有别的可复制格（实例码 / 父台账号）：不能靠"最后一个按钮"碰巧对上。
    assert attrs.get("data-detail-for") == ROWS[0]["task_id"], attrs
    # 默认视图里没有这一行（否则"只在明细里"就是一句空话）。
    assert KEY_LABEL not in got["default"]["text"]


def test_anti_vacuum_putting_the_column_back_turns_it_red(tmp_path: pathlib.Path) -> None:
    """③ 反真空：把 `key` 那一列加回默认列 ⇒ ① 的检查函数必红。"""
    got = _render(tmp_path)
    assert _key_problems(got["default"]) == [], "前提：默认视图本来是绿的"
    with_key = got["withKey"]
    assert IDEM_SHAPE.search(_sampled_text(with_key)), (
        "把 key 列加回去之后序列化文本里仍读不到幂等键 ⇒ ① 没有承重")
    assert _key_problems(with_key), "加回 key 列之后 ① 仍然绿 ⇒ 判据真空"


def test_the_note_cell_clips_and_offers_the_full_text(tmp_path: pathlib.Path) -> None:
    """④ 正控：说明列默认前 N 字 + 展开全文，并带 `data-*`。"""
    got = _render(tmp_path)
    shown = int(got["noteChars"])
    problems = _note_problems(got["default"], shown)
    assert problems == [], "\n".join(problems)


def test_the_panel_source_does_not_put_the_key_back() -> None:
    """辅助正控：面板源码里没有把 `key` 当默认列（回归时先在这里露头）。"""
    source = PANEL.read_text(encoding="utf-8")
    code = re.sub(r"/\*.*?\*/", "", source, flags=re.S)
    code = re.sub(r"//[^\n]*", "", code)
    assert not re.search(r'key:\s*"key"', code), "义务面板又把 key 当默认列了"
    # 2026-12-11：`obligationColumns` 多了一个可选的「框架开项」词参数（后端
    # `framework_word`）；这里只钉「面板读的是那一份统一列定义」，不钉调用括号里
    # 有没有参数 —— 钉参数个数会把另一条 lane 的合法扩展判红。
    assert re.search(r"obligationColumns\(", code), "义务面板没有读统一的默认列定义"
    assert "ObligationDetail" in code, "义务面板没有接点开一行的明细"
