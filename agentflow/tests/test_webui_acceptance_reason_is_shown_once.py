# -*- coding: utf-8 -*-
"""判据：内容级验收的「没查成」那一句只出现一次（徽标行），正文行不再抄第二份。

## 现场（真机截图 `temp/v-acceptance.png`）

同一句在屏幕上印了三份：

```
徽标行：内容级验收：已读出  这些格子没查成（不是通过）：attachment_is_honest、triage_branch_recorded
正文行：没查成（不是通过）：attachment_is_honest、triage_branch_recorded（2 条）· 真不过：无（0 条）
正文下一行：这些格子没查成（不是通过）：attachment_is_honest、triage_branch_recorded
```

第一份与第三份逐字相同（第三份就是页面上那个 `tri-reason` 的副本）；第二份把同一批
名字又列了一遍。处置：留徽标行（`TriState` 的 `reason`，后端 `acceptance_face` 拼的
那一句），正文行只报计数并指向下表，第三份删掉。

## 判据（成对）

| # | 判据 | 反真空 |
|---|---|---|
| ① | 真实 `/api/acceptance` 的 `reason` 在渲染出的徽标行里恰好一次；正文摘要里不出现未查成的名字 | ③ |
| ② | 页面源码里 `accFace.data.reason` 恰好一处（且是 `TriState` 的 `reason`） | ④ |
| ③ | 把未查成的名字塞回正文摘要 ⇒ ① 的检查函数必红 | -- |
| ④ | 把 `tri-reason` 那一行加回页面 ⇒ ② 的检查函数必红 | -- |

渲染方式与 `tests/test_webui_obligation_columns_show_identity_codes.py` 同一套：
用 `tests/nodejs.py` 把 `TriState.tsx` / `Badge.tsx` / `acceptanceView.ts` 转成 ESM，
判据自己注入 `h`，把真实 `reason` 与正文摘要渲染成 vnode 树再取文本。
"""
from __future__ import annotations

import json
import pathlib
import re
from typing import Any

import nodejs as NODE

from agentflow.webui import readers as R

#: 交付包根（`agentflow/`）。
REPO = pathlib.Path(__file__).resolve().parents[1]
UI_SRC = REPO / "ui" / "src"
ACCEPTANCE_TSX = UI_SRC / "pages" / "Acceptance.tsx"
ACCEPTANCE_VIEW = UI_SRC / "acceptanceView.ts"
TRISTATE_TSX = UI_SRC / "components" / "TriState.tsx"
BADGE_TSX = UI_SRC / "components" / "Badge.tsx"

_BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.S)
_LINE_COMMENT = re.compile(r"^[ \t]*//.*$", re.M)


def _strip_comments(text: str) -> str:
    return _LINE_COMMENT.sub("", _BLOCK_COMMENT.sub("", text))


# ====================================================================== 页面接线
def _page_problems(text: str) -> list[str]:
    """② 的检查函数：`accFace.data.reason` 在页面里只许一处（徽标行的 reason）。"""
    body = _strip_comments(text)
    count = body.count("accFace.data.reason")
    if count != 1:
        return [f"页面里 `accFace.data.reason` 出现 {count} 处（要恰好一处："
                "`TriState` 的 `reason` 那一行）"]
    if "reason={accFace.data.reason}" not in body:
        return ["那一处 `accFace.data.reason` 不是 `TriState` 的 reason（徽标行没有拿到它）"]
    return []


# ====================================================================== node 转轮
_RUNNER_JS = r"""
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const [viewPath, tristatePath, payloadPath] = process.argv.slice(2);
const V = await import(pathToFileURL(viewPath).href);
const T = await import(pathToFileURL(tristatePath).href);
const payload = JSON.parse(readFileSync(payloadPath, "utf8"));

function walk(v, out) {
  if (v === null || v === undefined || typeof v === "boolean") return out;
  if (Array.isArray(v)) { for (const x of v) walk(x, out); return out; }
  if (typeof v === "string" || typeof v === "number") { out.text.push(String(v)); return out; }
  if (typeof v !== "object") return out;
  if (typeof v.type === "function") return walk(v.type(v.props || {}), out);
  walk(v.children, out);
  return out;
}

function textOf(value) {
  return walk(value, { text: [] }).text.join("\n");
}

const out = { error: "", summary: "", badge_text: "", combined: "" };
try {
  out.summary = V.acceptanceSummary(payload.unchecked, payload.failed);
  const badge = T.TriState({ tri: "computed", label: "内容级验收", reason: payload.reason });
  out.badge_text = textOf(badge);
  out.combined = out.badge_text + "\n" + out.summary;
} catch (e) {
  out.error = String(e && e.stack ? e.stack : e);
}
process.stdout.write(JSON.stringify(out));
"""


def _write(path: pathlib.Path, text: str) -> pathlib.Path:
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def _linked_tsx(source: pathlib.Path, dest: pathlib.Path, *,
                rewrite: tuple[tuple[str, str], ...] = ()) -> pathlib.Path:
    """把一份 tsx 转成 ESM，补上判据自己的 `h`（可选改 import 路径）。"""
    NODE.transpile(source, dest, jsx_factory="h")
    text = dest.read_text(encoding="utf-8")
    for old, new in rewrite:
        assert old in text, f"{source.name} 转出来没有预期的 import {old!r}"
        text = text.replace(old, new)
    return _write(dest, 'import { h } from "./h.mjs";\n' + text)


def _render(reason: str, unchecked: list[str], failed: list[str],
            tmp_path: pathlib.Path, *, view: pathlib.Path | None = None) -> dict[str, Any]:
    tmp_path.mkdir(parents=True, exist_ok=True)
    _write(tmp_path / "h.mjs",
           "export const h = (type, props, ...children) => "
           "({ type, props: props || {}, children });\n"
           "export const Fragment = (props) => props.children;\n")
    _linked_tsx(BADGE_TSX, tmp_path / "Badge.mjs")
    _linked_tsx(TRISTATE_TSX, tmp_path / "TriState.mjs",
                rewrite=(('from "./Badge"', 'from "./Badge.mjs"'),))
    view_src = ACCEPTANCE_VIEW if view is None else view
    NODE.transpile(view_src, tmp_path / "acceptanceView.mjs")
    payload = _write(tmp_path / "payload.json", json.dumps(
        {"reason": reason, "unchecked": unchecked, "failed": failed},
        ensure_ascii=False))
    runner = _write(tmp_path / "runner.mjs", _RUNNER_JS)
    got = NODE.run_json(runner, str(tmp_path / "acceptanceView.mjs"),
                        str(tmp_path / "TriState.mjs"), str(payload),
                        what="把内容级验收那一句真渲染一遍失败")
    assert got["error"] == "", got["error"]
    return got


def _duplicate_problems(rendered: str, reason: str,
                        unchecked: list[str]) -> list[str]:
    """① 的检查函数：reason 只许一次；未查成的名字不许在 reason 之外再出现。"""
    problems: list[str] = []
    count = rendered.count(reason)
    if count != 1:
        problems.append(f"「{reason}」在渲染文本里出现 {count} 次（要恰好一次）")
    outside = rendered.replace(reason, "")
    for name in unchecked:
        if re.search(rf"\b{re.escape(name)}\b", outside):
            problems.append(f"未查成的名字 {name} 在 reason 之外又印了一次"
                            "（正文行应只报条数）")
    return problems


# ====================================================================== 正控
def test_the_unchecked_sentence_is_rendered_once(
        artifacts_ws: pathlib.Path, tmp_path: pathlib.Path) -> None:
    """① 正控：真实 `reason` 在徽标行一次；正文摘要只报条数与真不过清单。"""
    acc = R.acceptance_face(artifacts_ws, project_dir=".")
    reason = str(acc["reason"])
    unchecked = list(acc["unchecked"])
    failed = list(acc["failed"])
    assert reason.startswith("这些格子没查成（不是通过）："), reason
    assert len(unchecked) >= 2, unchecked
    assert failed, failed

    got = _render(reason, unchecked, failed, tmp_path)
    assert got["badge_text"].count(reason) == 1, got["badge_text"]
    assert _duplicate_problems(got["combined"], reason, unchecked) == [], (
        _duplicate_problems(got["combined"], reason, unchecked))
    # 正文行仍给得出两个计数与真不过的名字（删的不是读数，是副本）。
    assert f"{len(unchecked)} 条" in got["summary"], got["summary"]
    assert f"{len(failed)} 条" in got["summary"], got["summary"]
    for name in failed:
        assert name in got["summary"], (name, got["summary"])


def test_the_page_prints_the_reason_only_in_the_badge_row() -> None:
    """② 正控：页面源码里 `accFace.data.reason` 恰好一处。"""
    text = ACCEPTANCE_TSX.read_text(encoding="utf-8")
    assert _page_problems(text) == [], _page_problems(text)


# ====================================================================== 反真空
def test_putting_the_reason_back_into_the_body_reds_the_page_check() -> None:
    """④ 反真空：把 `tri-reason` 那一行加回页面 ⇒ ② 必红。"""
    text = ACCEPTANCE_TSX.read_text(encoding="utf-8")
    assert _page_problems(text) == [], "前提：页面本来是绿的"
    doctored = text + (
        '\n            {accFace.data.reason === "" ? null : (\n'
        '              <div class="tri-reason">{plain(accFace.data.reason)}</div>\n'
        "            )}\n"
    )
    problems = _page_problems(doctored)
    assert problems, "把 reason 那一行加回去之后页面判据居然还是绿的"
    assert any("出现" in one and "处" in one for one in problems), problems


def test_putting_the_unchecked_names_back_into_the_summary_reds_the_render_check(
        artifacts_ws: pathlib.Path, tmp_path: pathlib.Path) -> None:
    """③ 反真空：正文摘要把未查成的名字再列一遍 ⇒ ① 必红。"""
    acc = R.acceptance_face(artifacts_ws, project_dir=".")
    reason = str(acc["reason"])
    unchecked = list(acc["unchecked"])
    failed = list(acc["failed"])
    good = _render(reason, unchecked, failed, tmp_path)
    assert _duplicate_problems(good["combined"], reason, unchecked) == [], (
        "前提：默认摘要本来是绿的")

    source = ACCEPTANCE_VIEW.read_text(encoding="utf-8")
    old = 'const failedWord = failed.length === 0 ? "无" : failed.join("、");'
    assert old in source, "打桩点不在盘上"
    doctored = tmp_path / "acceptanceView.stub.ts"
    _write(doctored, source.replace(
        old,
        'const failedWord = unchecked.join("、")'
        ' + (failed.length === 0 ? "" : "、" + failed.join("、"));',
        1))
    stubbed = _render(reason, unchecked, failed, tmp_path, view=doctored)
    problems = _duplicate_problems(stubbed["combined"], reason, unchecked)
    assert problems, "把未查成的名字塞回摘要之后 ① 居然还是绿的"
    assert any("又印了一次" in p for p in problems), problems
