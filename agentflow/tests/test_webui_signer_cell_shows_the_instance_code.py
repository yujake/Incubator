# -*- coding: utf-8 -*-
"""判据（读模型 + 页面）：验证台账「签名者」主显示是实例级绝对编码。

## 现场（业主真机截图，2026-12-12）

验证台账原先有两列说同一件事的两半：`签名者` 印演员标签
（`agent-V-V-dense-proof-2` / `agent-V-V1` / `agent-V-V2`），旁边「绝对编码（身份）」
印 `reviewer_instance_code` 的三态词。有码的行要读的人自己拼；老行则一边有名字、
一边「未记（老行）」，演员标签很容易被当成身份。

## 判据（成对）

| # | 判据 | 反真空 |
|---|---|---|
| ① | 有码行：主显示出生号 `t-000044`、展示名 `（V1）` 在括号里；演员标签 `agent-V-V1` 只在悬停 | ③ |
| ② | 老行：正文与悬停都不出现演员标签当身份，正文是「未记（老行）」 | ③ |
| ③ | 把主显示换回演员标签 ⇒ ① 的检查函数必红 | —— |
| ④ | 两列已并成一列：Evidence 页不再有独立的 `verifier` / 身份两列，只有一个 `signerColumn()` | —— |
| ⑤ | 只有记录格（`reviewer_task_id`）的老行按同一读口补读出生号，补读的出处写在那一格 | —— |

取样方式与 `test_webui_obligation_columns_show_identity_codes.py` 同一套：用
`tests/nodejs.py` 把 `Table.tsx` / `evidenceSigner.tsx` 转成 ESM，判据自己注入 `h`
渲染成 vnode 树；正文、`title` 分开取 —— 正文里没有演员标签才算它是"悬停里的展示名"，
`title` 里有才是可取样。
"""
from __future__ import annotations

import json
import pathlib
from typing import Any, Mapping

import nodejs as NODE

from agentflow import schema as S
from agentflow.webui import readers as R

REPO = pathlib.Path(__file__).resolve().parents[1]
UI = REPO / "ui" / "src"
SIGNER = UI / "evidenceSigner.tsx"
TABLE = UI / "components" / "Table.tsx"
EVIDENCE = UI / "pages" / "Evidence.tsx"

TS = "2026-12-12T00:00:00+08:00"
CODE = "t-000044"
NAME = "V1"
ACTOR = "agent-V-V1"
LEGACY_ACTOR = "agent-V-V2"
BACKFILL_TASK = "t-000900"
BACKFILL_CODE = "t-000900"

CODE_ROW = "v-000001"
LEGACY_ROW = "v-000002"
BACKFILL_ROW = "v-000003"


# ====================================================================== 造工作区
def _write_bytes(path: pathlib.Path, text: str) -> None:
    """按字节写一个文本文件（LF 行尾，不受 Windows 的行尾翻译影响）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def _write_jsonl(path: pathlib.Path, rows: list[dict]) -> None:
    _write_bytes(path, "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))


def _fixture(tmp_path: pathlib.Path) -> pathlib.Path:
    """三行验证台账：有码 / 老行（只有演员标签）/ 只有记录格（补读）。"""
    root = tmp_path / "ws"
    _write_jsonl(root / "verifications" / "000001.jsonl", [
        {"verification_id": CODE_ROW, "statement_id": "000001", "stmt_id": "000001",
         "verifier": ACTOR, "verdict": "成立", "at": TS,
         "reviewer_instance_code": CODE},
        {"verification_id": LEGACY_ROW, "statement_id": "000002", "stmt_id": "000002",
         "verifier": LEGACY_ACTOR, "verdict": "成立", "at": TS},
        {"verification_id": BACKFILL_ROW, "statement_id": "000003", "stmt_id": "000003",
         "verifier": "agent-V-" + BACKFILL_TASK, "verdict": "成立", "at": TS,
         "reviewer_task_id": BACKFILL_TASK},
    ])
    return root


def _rows(root: pathlib.Path) -> list[dict[str, Any]]:
    """读模型的验证栏（页面默认走 compact 档）。"""
    col = R.evidence_column(root, "verifications", limit=50, compact=True)
    return [dict(r) for r in col["rows"]]


def _by_id(rows: list[Mapping[str, Any]], vid: str) -> dict[str, Any]:
    for row in rows:
        if str(row.get("verification_id") or "") == vid:
            return dict(row)
    raise AssertionError(f"夹具里没有验证号 {vid}")


# ====================================================================== 前端渲染
_RUNNER_JS = r"""
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const [tablePath, signerPath, payloadPath] = process.argv.slice(2);
const T = await import(pathToFileURL(tablePath).href);
const SGN = await import(pathToFileURL(signerPath).href);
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
  for (const [k, val] of Object.entries(attrs)) out.attrs.push([k, val]);
  walk(v.children, out);
  return out;
}

function sample(rows) {
  const out = walk(T.Table({ rows, columns: [SGN.signerColumn()], empty: "没有验证行。" }),
                   { text: [], attrs: [] });
  return { text: out.text.join("\n"), attrs: out.attrs };
}

const swapped = payload.rows.map((r) => (
  r.verification_id === payload.swapId
    ? { ...r, reviewer_instance_code_word: r.verifier,
        reviewer_instance_code_tri: "recorded" }
    : r
));
const codeRow = payload.rows.filter((r) => r.verification_id === payload.codeId);
const legacyRow = payload.rows.filter((r) => r.verification_id === payload.legacyId);
const swappedRow = swapped.filter((r) => r.verification_id === payload.swapId);
process.stdout.write(JSON.stringify({
  header: SGN.signerColumn().title,
  code: sample(codeRow),
  legacy: sample(legacyRow),
  swapped: sample(swappedRow),
}));
"""


def _write(path: pathlib.Path, text: str) -> pathlib.Path:
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def _linked_module(source: pathlib.Path, dest: pathlib.Path) -> pathlib.Path:
    """转译一份 tsx 成 ESM，补上判据自己的 `h`。"""
    NODE.transpile(source, dest, jsx_factory="h")
    text = dest.read_text(encoding="utf-8")
    return _write(dest, 'import { h } from "./h.mjs";\n' + text)


def _linked_signer(dest: pathlib.Path) -> pathlib.Path:
    """转译签名者列，并把它对 Table 的相对引用指到判据自己转出来的那一份。

    `evidenceSigner.tsx` 真的 import 了 `IdentityCell`（不是纯类型），转出来的 ESM
    会带 `./components/Table` 这个不带扩展名的裸相对路径 —— Node ESM 解不了。
    `obligationsView.ts` 没有这个坑（它对 Table 只有 type import，转译时就擦掉了）。
    """
    text = _linked_module(SIGNER, dest).read_text(encoding="utf-8")
    text = text.replace('"./components/Table"', '"./table.mjs"')
    return _write(dest, text)


def _render(tmp_path: pathlib.Path, rows: list[dict[str, Any]]) -> dict[str, Any]:
    tmp_path.mkdir(parents=True, exist_ok=True)
    _write(tmp_path / "h.mjs",
           "export const h = (type, props, ...children) => "
           "({ type, props: props || {}, children });\n"
           "export const Fragment = (props) => props.children;\n")
    table = _linked_module(TABLE, tmp_path / "table.mjs")
    signer = _linked_signer(tmp_path / "signer.mjs")
    payload = _write(tmp_path / "rows.json", json.dumps(
        {"rows": rows, "codeId": CODE_ROW, "legacyId": LEGACY_ROW,
         "swapId": CODE_ROW}, ensure_ascii=False))
    runner = _write(tmp_path / "runner.mjs", _RUNNER_JS)
    got = NODE.run_json(runner, str(table), str(signer), str(payload),
                        what="把签名者那一列真渲染一遍失败")
    return got


def _titles(sample: Mapping[str, Any]) -> list[str]:
    return [str(value) for key, value in sample["attrs"] if key == "title"]


# ====================================================================== ① 有码行
def _code_problems(sample: Mapping[str, Any], *, code: str = CODE,
                   name: str = NAME, actor: str = ACTOR) -> list[str]:
    """① 的检查函数：出生号是主显示、展示名在括号、演员标签只在悬停。"""
    problems: list[str] = []
    if code not in sample["text"]:
        problems.append(f"正文里没有出生号 {code}（主显示不是实例级绝对编码）")
    if f"（{name}）" not in sample["text"]:
        problems.append(f"展示名没有以括号形式出现（{name}）")
    if actor in sample["text"]:
        problems.append(f"演员标签 {actor} 出现在正文里（它只该在悬停）")
    titles = _titles(sample)
    if not any(actor in t for t in titles):
        problems.append(f"悬停里没有演员标签 {actor}")
    if not any("reviewer_instance_code" in t for t in titles):
        problems.append("悬停里没有编码出处（reviewer_instance_code）")
    return problems


def test_a_row_with_a_code_shows_the_birth_code_and_keeps_the_actor_in_hover(
        tmp_path) -> None:
    """① 正控：主显示出生号、`（V1）` 在括号、`agent-V-V1` 只在悬停。"""
    root = _fixture(tmp_path / "ws")
    rows = _rows(root)
    got = _render(tmp_path / "render", rows)
    assert "签名者" in got["header"], got["header"]
    problems = _code_problems(got["code"])
    assert problems == [], problems
    # 读模型那一侧：词就是码、展示名从 actor 折出来、出处指向写侧那一格。
    row = _by_id(rows, CODE_ROW)
    assert row["reviewer_instance_code_word"] == CODE, row
    assert row["reviewer_instance_code_tri"] == R._CODE_TRI_RECORDED, row
    assert row["reviewer_code_name"] == NAME, row
    assert "reviewer_instance_code" in row["reviewer_code_source"], row


# ====================================================================== ② 老行
def _legacy_problems(sample: Mapping[str, Any], *,
                     actor: str = LEGACY_ACTOR) -> list[str]:
    """② 的检查函数：正文是「未记（老行）」，正文与悬停都不出现演员标签当身份。"""
    problems: list[str] = []
    if "未记（老行）" not in sample["text"]:
        problems.append("老行正文里没有「未记（老行）」")
    if actor in sample["text"]:
        problems.append(f"老行正文里出现了演员标签 {actor}（拿它冒充了身份）")
    if any(actor in t for t in _titles(sample)):
        problems.append(f"老行悬停里出现了演员标签 {actor}（把它当成了身份）")
    return problems


def test_a_legacy_row_says_unrecorded_and_does_not_pass_the_actor_off_as_identity(
        tmp_path) -> None:
    """② 正控：老行只印「未记（老行）」；演员标签在正文与悬停里都不出现。"""
    root = _fixture(tmp_path / "ws")
    rows = _rows(root)
    got = _render(tmp_path / "render", rows)
    problems = _legacy_problems(got["legacy"])
    assert problems == [], problems
    row = _by_id(rows, LEGACY_ROW)
    assert row["reviewer_instance_code_tri"] == R._CODE_TRI_LEGACY, row
    assert row["reviewer_instance_code_word"] == "未记（老行）", row
    assert row["reviewer_code_name"] == "", row
    assert row["reviewer_code_title"].startswith("签名者身份：未记（老行）"), row


def test_the_negative_control_is_red_where_the_actor_is_used_as_identity(
        tmp_path) -> None:
    """负控：同一份读数上把演员标签写进正文 / 悬停 ⇒ ② 必红。"""
    root = _fixture(tmp_path / "ws")
    rows = _rows(root)
    got = _render(tmp_path / "render", rows)
    assert _legacy_problems(got["legacy"]) == [], "正控先红 ⇒ 负控没有意义"
    bad = dict(got["legacy"])
    bad["text"] = str(bad["text"]) + "\n" + LEGACY_ACTOR
    assert _legacy_problems(bad), "演员标签进正文之后 ② 仍然绿 ⇒ 判据是橡皮图章"
    bad_title = dict(got["legacy"])
    bad_title["attrs"] = list(bad_title["attrs"]) + [("title", f"签名者 {LEGACY_ACTOR}")]
    assert _legacy_problems(bad_title), "演员标签进悬停之后 ② 仍然绿"


# ====================================================================== ③ 反真空
def test_anti_vacuum_showing_the_actor_again_reds_the_code_check(tmp_path) -> None:
    """③ 反真空：把主显示换回演员标签 ⇒ ① 的检查函数必红。"""
    root = _fixture(tmp_path / "ws")
    rows = _rows(root)
    got = _render(tmp_path / "render", rows)
    assert _code_problems(got["code"]) == [], "前提：默认视图本来是绿的"
    swapped = got["swapped"]
    assert CODE not in str(swapped["text"]), (
        "换回演员标签之后正文里仍读得到出生号 ⇒ ① 的检查函数没有落脚点")
    assert _code_problems(swapped), "把主显示换回演员标签之后 ① 仍然绿 ⇒ 判据真空"


# ====================================================================== ④ 并成一列
def test_the_two_signer_columns_are_now_one() -> None:
    """④ 两列已并成一列：页面只调 `signerColumn()`，独立的演员 / 身份列都不在了。"""
    page = EVIDENCE.read_text(encoding="utf-8")
    assert "signerColumn()" in page, "验证台账没有用合并后的签名者列"
    assert 'key: "verifier"' not in page, (
        "页面还留着独立的演员标签列（两列同义信息）")
    at = page.find('keyName="verifications"')
    assert at >= 0, "页面里找不到验证台账那一栏"
    after = page[at:]
    assert 'title: "绝对编码（身份）"' not in after, (
        "验证台账还留着独立的身份列（应与签名者并成一列）")
    signer = SIGNER.read_text(encoding="utf-8")
    assert 'key: "reviewer_instance_code_word"' in signer, signer
    assert "IdentityCell" in signer, "主显示没有走 IdentityCell（词与三档要照印）"


# ====================================================================== ⑤ 记录格补读
def test_a_row_with_only_the_record_cell_backfills_through_the_same_port(
        tmp_path, monkeypatch) -> None:
    """⑤ 只有 `reviewer_task_id` 的老行：按同一读口补读出生号，出处写明是补读的。"""
    from agentflow import identity as ID

    seen: list[str] = []

    def fake_absolute_identity(store=None, role="", *, task_id=None, **kw):
        seen.append(str(task_id or ""))
        return {"checked": True, "code": BACKFILL_CODE, "instance_code": BACKFILL_CODE,
                "task_code": str(task_id or ""), "why": "夹具：名册项出生号",
                "display": {"instance": BACKFILL_TASK, "actor": "", "roster_name": "",
                            "attributed": True, "conflict": ""}}

    monkeypatch.setattr(ID, "absolute_identity", fake_absolute_identity)
    root = _fixture(tmp_path / "ws")
    row = _by_id(_rows(root), BACKFILL_ROW)
    assert seen == [BACKFILL_TASK], seen
    assert row["reviewer_instance_code"] == BACKFILL_CODE, row
    assert row["reviewer_instance_code_tri"] == R._CODE_TRI_RECORDED, row
    assert row["reviewer_instance_code_word"] == BACKFILL_CODE, row
    assert "补读" in row["reviewer_code_source"], row
    assert BACKFILL_TASK in row["reviewer_code_source"], row
