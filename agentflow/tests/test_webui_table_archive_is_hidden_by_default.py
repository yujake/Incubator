# -*- coding: utf-8 -*-
"""判据：库表档案默认不进用户视图；点开开发者 / 诊断折叠区才读得到；放回去必红。

## 现场

业主指着网页「本机」页：「如图三，这种不用显示」。那一块是「库表档案（已退役 /
未启用）」一张卡：两档登记面加每行的「为什么退 / 历史文件怎么读 / 判于 / 谁会写它 /
谁会读它 / 证据 / 要启用怎么做」—— 那是维护者读的说明，不是用户读的工作区读数。

## 选的处理

第二条：挪到「开发者 / 诊断」折叠区，默认收起、点了才渲染正文（不删后端读数）。
与 `Table.tsx` 的既有纪律同一条：默认不许出现的东西不靠原生 `<details>` 藏，
而是点开才渲染；义务表的幂等键也是这个做法（见
`test_webui_idempotency_key_is_hidden_by_default.py`）。

## 三条判据

| 条 | 口径 |
|---|---|
| ① | 收起状态（用户视图）的序列化文本里不出现「库表档案 / 已退役 / 未启用」 |
| ② | 展开折叠区之后，同一份序列化文本里读得到两档登记面与它们的字 |
| ③ | 反真空：把正文直接放回用户视图 ⇒ ① 的检查函数必须红 |

## 怎么取样

不起浏览器：`TableArchive.tsx` / `Card.tsx` / `Table.tsx` / `Badge.tsx` /
`TriState.tsx` 用 `tests/nodejs.py` 的那一份帮手转成 ESM，判据自己注入一个 `h`，
把「收起」「展开」「正文单独」三份样本各渲染成 vnode 树，再把文本与 `data-*` 属性值
串起来。于是①③量的是真的渲染结果，不是源码里的字面量。

节点 / 依赖缺失 ⇒ `tests/nodejs.py` 记 skip（unknown，不记 pass）。
"""
from __future__ import annotations

import json
import pathlib
import re
from typing import Any, Mapping

import nodejs as NODE

REPO = pathlib.Path(__file__).resolve().parents[1]
UI = REPO / "ui" / "src"
PANEL = UI / "components" / "TableArchive.tsx"
CARD = UI / "components" / "Card.tsx"
TABLE = UI / "components" / "Table.tsx"
BADGE = UI / "components" / "Badge.tsx"
TRISTATE = UI / "components" / "TriState.tsx"
MACHINE = UI / "pages" / "Machine.tsx"

#: 用户视图里不许出现的词（业主点名的那三个）。
ARCHIVE_WORDS = ("库表档案", "已退役", "未启用")

#: 展开后必须读得到的正文证据（两档的表名与两档各自的列标题）。
BODY_WORDS = ("eval_results", "reprocess_requests", "为什么退", "要启用怎么做",
              "未启用（0 行 ≠ 做完了）")

#: 一份两档都非空的读数（形状逐字取 `table_archive_reading()` 的返回）。
VIEW: dict[str, Any] = {
    "checked": True,
    "reason": "",
    "retired": [
        {
            "name": "eval_results",
            "file": "eval_results.json",
            "retired_at": "2026-11-22",
            "why": "全仓 0 个写点 + 历史工作区里全 0 行 ⇒ 从来没有产出方",
            "how": "历史工作区里这份文件仍在盘上：读侧按 RETIRED_TABLES 认它、行照旧读得出来",
        },
    ],
    "not_enabled": [
        {
            "name": "reprocess_requests",
            "since": "2026-11-22",
            "producers": ["agent-F:submit_reprocess_request"],
            "consumers": ["agent-B:reprocess_once"],
            "evidence": "历史工作区里 0 行、counters.json 无 p 号段",
            "to_enable": "恢复 B 的『重抽取』skill，并跑一条真请求把 unfinished_request_rows 走到 0",
        },
    ],
}


_RUNNER_JS = r"""
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const [panelPath, payloadPath] = process.argv.slice(2);
const P = await import(pathToFileURL(panelPath).href);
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

const noop = () => {};
const panel = (open) => P.TableArchivePanel({ view: payload.view, open, onToggle: noop });
const out = {
  error: "",
  collapsed: sample(panel(false)),
  expanded: sample(panel(true)),
  bare: sample(P.TableArchiveBody({ view: payload.view })),
};
process.stdout.write(JSON.stringify(out));
"""


def _write(path: pathlib.Path, text: str) -> pathlib.Path:
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def _linked_module(source: pathlib.Path, dest: pathlib.Path, *,
                   replacements: Mapping[str, str] | None = None) -> pathlib.Path:
    """转译一份 tsx/ts 成 ESM，补上判据自己的 `h`，并把相对 import 接到临时目录。"""
    NODE.transpile(source, dest, jsx_factory="h")
    text = dest.read_text(encoding="utf-8")
    text = 'import { h, Fragment } from "./h.mjs";\n' + text
    for old, new in (replacements or {}).items():
        text = text.replace(old, new)
    return _write(dest, text)


def _render(tmp_path: pathlib.Path) -> dict[str, Any]:
    """把折叠区真渲染一遍：返回收起 / 展开 / 正文单独三份取样。"""
    tmp_path.mkdir(parents=True, exist_ok=True)
    _write(tmp_path / "h.mjs",
           "export const h = (type, props, ...children) => ("
           "{ type, props: { ...(props || {}), children }, children });\n"
           "export const Fragment = (props) => props.children;\n")
    panel = _linked_module(PANEL, tmp_path / "panel.mjs", replacements={
        '"./Badge"': '"./badge.mjs"',
        '"./Card"': '"./card.mjs"',
        '"./Table"': '"./table.mjs"',
        '"./TriState"': '"./tristate.mjs"',
    })
    _linked_module(BADGE, tmp_path / "badge.mjs")
    _linked_module(CARD, tmp_path / "card.mjs")
    _linked_module(TABLE, tmp_path / "table.mjs")
    _linked_module(TRISTATE, tmp_path / "tristate.mjs",
                   replacements={'"./Badge"': '"./badge.mjs"'})
    # 断言这几份模块没有在转译后留下别的运行期相对 import（判据自己接不住那种模块）。
    allowed = {'"./h.mjs"', '"./badge.mjs"', '"./card.mjs"', '"./table.mjs"',
               '"./tristate.mjs"'}
    for path in (panel, tmp_path / "badge.mjs", tmp_path / "card.mjs",
                 tmp_path / "table.mjs", tmp_path / "tristate.mjs"):
        body = path.read_text(encoding="utf-8")
        leftovers = [ln for ln in body.splitlines()
                     if ln.startswith("import ") and ('"./' in ln or '"../' in ln)
                     and not any(one in ln for one in allowed)]
        assert not leftovers, f"{path.name} 还有判据没接上的 import：{leftovers}"
    payload = _write(tmp_path / "view.json",
                     json.dumps({"view": VIEW}, ensure_ascii=False))
    runner = _write(tmp_path / "runner.mjs", _RUNNER_JS)
    got = NODE.run_json(runner, str(panel), str(payload),
                        what="把库表档案折叠区真渲染一遍失败")
    assert got["error"] == "", got["error"]
    return got


def _sampled_text(sample: Mapping[str, Any]) -> str:
    """序列化文本：正文 + 所有 `data-*` / class / aria 属性值（属性也不能漏键）。"""
    attrs = " ".join(f"{k}={v}" for k, v in sample["attrs"])
    return f"{sample['text']}\n{attrs}"


def _archive_problems(sample: Mapping[str, Any]) -> list[str]:
    """① 的检查函数（纯函数：反真空喂「正文单独」的那一份也能用）。"""
    text = _sampled_text(sample)
    return [f"用户视图里出现了「{word}」" for word in ARCHIVE_WORDS if word in text]


# ====================================================================== 判据本体
def test_the_collapsed_view_has_no_table_archive(tmp_path: pathlib.Path) -> None:
    """① 正控：收起状态（用户视图）的序列化文本与属性里没有那三个词。"""
    got = _render(tmp_path)
    collapsed = got["collapsed"]
    problems = _archive_problems(collapsed)
    assert problems == [], "\n".join(problems)
    text = collapsed["text"]
    # 前提：折叠区本身真的渲染了（不是整块被删掉 / 空壳）。
    assert "开发者" in text and "诊断" in text, text
    assert "展开" in text, text
    # 前提：正文真的被门住了（标题在，不代表正文不在）。
    assert "eval_results" not in text, text
    attrs = dict((k, v) for k, v in collapsed["attrs"])
    assert attrs.get("data-dev-section") == "table-archive", (
        f"折叠区没有 data-dev-section=table-archive（读到 {attrs.get('data-dev-section')!r}）")


def test_the_expanded_view_reads_the_archive(tmp_path: pathlib.Path) -> None:
    """② 正控：点开之后，两档登记面与它们的字都读得到。"""
    got = _render(tmp_path)
    expanded = got["expanded"]
    text = expanded["text"]
    for word in ARCHIVE_WORDS:
        assert word in text, f"展开后读不到「{word}」：{text}"
    for word in BODY_WORDS:
        assert word in text, f"展开后读不到正文证据「{word}」"
    # 展开态的那一行提示翻成「收起」，否则点了没变化。
    assert "收起" in text, text


def test_anti_vacuum_putting_the_body_back_turns_it_red(tmp_path: pathlib.Path) -> None:
    """③ 反真空：把正文直接放回用户视图 ⇒ ① 的检查函数必红。"""
    got = _render(tmp_path)
    assert _archive_problems(got["collapsed"]) == [], "前提：收起状态本来是绿的"
    bare = got["bare"]
    assert "eval_results" in bare["text"], "前提：反真空样本里真的有正文"
    assert _archive_problems(bare), "把正文放回默认视图之后 ① 仍然绿 ⇒ 判据真空"


def test_the_panel_source_keeps_the_body_behind_the_open_flag() -> None:
    """辅助正控：正文挂在 `open` 上，页面把 `m.tables` 交给折叠区（回归先在这里露头）。"""
    source = PANEL.read_text(encoding="utf-8")
    code = re.sub(r"/\*.*?\*/", "", source, flags=re.S)
    code = re.sub(r"//[^\n]*", "", code)
    assert "<TableArchiveBody" in code, "折叠区没有正文组件"
    assert re.search(r"props\.open\s*\?\s*<TableArchiveBody", code), (
        "正文没有挂在 props.open 的条件上")
    machine = MACHINE.read_text(encoding="utf-8")
    assert "<TableArchivePanel" in machine, "本机页没有挂折叠区"
    assert re.search(r"view=\{m\.tables\}", machine), "本机页没有把 tables 交给折叠区"
    assert "devOpen" in machine, "本机页没有持有折叠区的开合状态"
