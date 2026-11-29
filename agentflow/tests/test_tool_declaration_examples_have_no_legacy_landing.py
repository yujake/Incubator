# -*- coding: utf-8 -*-
"""判据：工具的样例里不许再出现旧落点形态。

2026-11-22 的落点规范（`draft/194`）把工作区切成两块：正文写 `manuscripts/<角色>/`、草稿写
`work/<角色>/`；`reports/` / `documents/` / `out/paper/` / `out/review/` 是退役旧布局；
`library/` 只认扁平 `<sha 前 12 位>-<名>`（唯一真身是 `store.Store.library_path`）。

样例不是注释：`example` 与 `example_code` 逐字进 `toolface.face_text` ⇒ 进提示词的工具面
（`agent_prompts.tools_lines`）与 function-calling 的 description。样例写成旧落点，就是教模型
照抄一个必然受控拒的路径 —— 2026-11-23 实测：`text.extract` / `ocr.detect_text_layer` /
`ocr.run` 三件的样例照抄即吃 `legacy_layout`（「旧布局（不再支持）」）。这一条把那三处钉死。

四条读法（各自只证明一件事）：

1. `test_no_example_teaches_a_legacy_landing`：AST 读全部 `tools/*_tools.py` 的
   `example` / `example_code`，旧落点形态 0；命中时逐件报「工具 / 文件:行 / 哪一格 / 命中什么 / 上下文」。
2. `test_the_three_former_offenders_do_not_teach_a_legacy_landing`：那三件单独再钉一次
   （整条判据被谁放宽时，这一条还会直接红）。
3. `test_the_reader_catches_legacy_forms_and_spares_current_ones`：反真空 —— 七种旧形态逐一必红、
   九种当前落点逐一必绿，且「点名旧目录」的写法仍然算豁免。
4. `test_the_scan_covers_every_installed_tool`：扫描面与装配面逐件相等（126 = 126、名字集合逐字相同），
   每件两格都非空且都是字面量（0 命中不许是「什么都没读到」）。

零模型调用、零网络。探针版见 `temp/examplelegacy/scan_examples.py`（同一套正则与口径）。
"""
from __future__ import annotations

import ast
import os
import pathlib
import re
import tempfile

#: 先钉形式化开关，再导入 agentflow：`formal.*` 三件由它门控（不钉的话扫描面 126、装配面 123）。
os.environ.setdefault("AGENTFLOW_LEAN_ENABLED", "1")

REPO = pathlib.Path(__file__).resolve().parents[1]
TOOLS = REPO / "src" / "agentflow" / "tools"

#: 旧落点形态（与 `wellformed/layout.py::layout_of` / `store.library_path` 同一套口径）。
LEGACY_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("reports/", re.compile(r"(?<![\w.-])reports/")),
    ("documents/", re.compile(r"(?<![\w.-])documents/")),
    ("manuscripts/handoffs.jsonl", re.compile(r"manuscripts/handoffs\.jsonl")),
    ("library/<lit_id>/（分目录旧形态）", re.compile(r"(?<![\w.-])library/\d{3,}/")),
    ("library/<名>（带 library/ 前缀的旧写法）", re.compile(r"(?<![\w.-])library/")),
    ("out/paper/", re.compile(r"(?<![\w.-])out/paper/")),
    ("out/review/", re.compile(r"(?<![\w.-])out/review/")),
)

#: 「旧目录只作不再支持的点名」：同一句里出现这些词，就不算把模型往旧落点带。
NAMING_ONLY = re.compile(r"已退役|不再支持|不是|旧|退役")

#: 2026-11-23 改掉的那三件（旧样例写 `library/inbox/…`）。
FORMER_OFFENDERS: tuple[str, ...] = ("text.extract", "ocr.detect_text_layer", "ocr.run")

#: 反真空用的当前落点（不写 `library/` 前缀：`literature.path` 的合法形态是裸扁平名）。
CURRENT_LANDINGS: tuple[str, ...] = (
    "9f2c1ab34d5e-paper.pdf",
    "manuscripts/F/f-proof-000001.md",
    "work/A/notes.md",
    "work/handoffs.jsonl",
    "out/package/main.tex",
    "out/report/000001-review.md",
    "out/exp-logs/000001.log",
    "out/experiments/000001/exhaustion.md",
    "downloads/cube.pdf",
)


def _literal(node: ast.AST | None) -> str | None:
    """字符串字面量 / 相邻拼接 / `+` 拼接 ⇒ 文本；解析不了给 None。"""
    if node is None:
        return None
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left = _literal(node.left)
        right = _literal(node.right)
        if left is not None and right is not None:
            return left + right
    return None


def _kw(call: ast.Call, name: str) -> ast.AST | None:
    for keyword in call.keywords:
        if keyword.arg == name:
            return keyword.value
    return None


def _tool_name(call: ast.Call) -> str:
    """`@tool("x.y", …)` 的名字在第 0 个位置参数；`ToolSpec(name="x.y", …)` 在关键字。"""
    text = _literal(_kw(call, "name"))
    if text:
        return text
    if call.args:
        text = _literal(call.args[0])
        if text:
            return text
    return ""


def scan_tree(root: pathlib.Path | None = None) -> list[dict]:
    """逐件读 `@tool(...)` / `ToolSpec(...)` 的样例两格（只读，不 import 工具模块）。"""
    rows: list[dict] = []
    for path in sorted((root or TOOLS).glob("*_tools.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            name = (func.id if isinstance(func, ast.Name)
                    else func.attr if isinstance(func, ast.Attribute) else "")
            if name not in ("tool", "ToolSpec"):
                continue
            example_node = _kw(node, "example")
            code_node = _kw(node, "example_code")
            if example_node is None and code_node is None:
                continue
            rows.append({
                "tool": _tool_name(node),
                "file": path.name,
                "line": int(node.lineno),
                "example": _literal(example_node) or "",
                "example_code": _literal(code_node) or "",
                "example_literal": _literal(example_node) is not None,
                "example_code_literal": _literal(code_node) is not None,
            })
    return rows


def legacy_hits(text: str) -> list[dict]:
    """一段文本里的旧落点命中；`naming_only` 为真的那些是「点名旧目录」，不算。"""
    hits: list[dict] = []
    for label, pattern in LEGACY_PATTERNS:
        for match in pattern.finditer(text or ""):
            start = max(0, match.start() - 30)
            end = min(len(text), match.end() + 40)
            context = text[start:end]
            hits.append({"label": label, "match": match.group(0),
                         "context": context,
                         "naming_only": bool(NAMING_ONLY.search(context))})
    return hits


def landings(row: dict) -> list[dict]:
    """这一件两格里「真的会把模型带到旧落点」的命中（带 `field`）。"""
    out: list[dict] = []
    for field in ("example", "example_code"):
        out += [{**hit, "field": field} for hit in legacy_hits(row[field])
                if not hit["naming_only"]]
    return out


# ---------------------------------------------------------------- ① 逐件 0 命中


def test_no_example_teaches_a_legacy_landing() -> None:
    """全部工具的 `example` / `example_code` 里旧落点形态 0（逐件报）。"""
    rows = scan_tree()
    assert rows, f"扫不到任何样例：{TOOLS} 下没有 `@tool(...)` —— 0 命中会变成真空"
    bad: list[str] = []
    for row in rows:
        for hit in landings(row):
            bad.append(f"{row['tool'] or '(无名)'}  {row['file']}:{row['line']}  "
                       f"[{hit['field']}] {hit['label']}  ⇐ {hit['match']!r}  上下文：…{hit['context']}…")
    assert bad == [], (
        "样例仍写着旧落点形态（模型照抄会走到必然受控拒的路径）：\n  - " + "\n  - ".join(bad)
        + "\n改法：库内文件写登记产生的扁平名（`<sha 前 12 位>-<名>`，不带 `library/` 前缀）；"
          "正文/草稿/产物写 `manuscripts/<角色>/` · `work/<角色>/` · `out/package` · "
          "`out/report` · `out/exp-logs`；旧目录只许作「不再支持」的点名。")


def test_the_three_former_offenders_do_not_teach_a_legacy_landing() -> None:
    """那三件单独再钉一次：整条读法被谁放宽时，这一条还会直接红。"""
    by_name = {row["tool"]: row for row in scan_tree()}
    problems: list[str] = []
    for name in FORMER_OFFENDERS:
        row = by_name.get(name)
        if row is None:
            problems.append(f"{name}：盘上找不到这一件的样例（目录被改过？）")
            continue
        if not row["example_code"].strip():
            problems.append(f"{name}：`example_code` 是空的 —— 样例不能靠「不写」躲过这一条")
        for hit in landings(row):
            problems.append(f"{name}：[{hit['field']}] 仍写 {hit['match']!r}（{hit['label']}）")
    assert problems == [], "那三件样例回到了旧落点：\n  - " + "\n  - ".join(problems)


# ---------------------------------------------------------------- ② 反真空


def test_the_reader_catches_legacy_forms_and_spares_current_ones() -> None:
    """反真空：七种旧形态逐一必红、九种当前落点逐一必绿（读法真的接上了）。"""
    legacy_cases = {
        "library/inbox/paper.pdf": "library/<名>（带 library/ 前缀的旧写法）",
        "library/000012/paper.pdf": "library/<lit_id>/（分目录旧形态）",
        "reports/f-proof-000001.md": "reports/",
        "documents/0001.md": "documents/",
        "out/paper/main.tex": "out/paper/",
        "out/review/0001-review.md": "out/review/",
        "manuscripts/handoffs.jsonl": "manuscripts/handoffs.jsonl",
    }
    missed: list[str] = []
    for text, label in legacy_cases.items():
        hits = [hit for hit in legacy_hits(text) if not hit["naming_only"]]
        if not any(hit["label"] == label for hit in hits):
            missed.append(f"{text!r} 没被读成 {label}（读到的：{[h['label'] for h in hits]}）")
    assert missed == [], "反真空失效：旧形态喂给同一个读法却不红 ——\n  - " + "\n  - ".join(missed)

    false_positive: list[str] = []
    for text in CURRENT_LANDINGS:
        hits = [hit for hit in legacy_hits(text) if not hit["naming_only"]]
        if hits:
            false_positive.append(f"{text!r} 被误判成旧落点：{[h['label'] for h in hits]}")
    assert false_positive == [], "当前落点被误伤：\n  - " + "\n  - ".join(false_positive)

    # 「旧目录只作不再支持点名」这一档仍然在：否则上面 3 个正确的写法会被逼着删掉。
    for text in ("（不是 reports/）", "（旧 reports/ 已退役）", "（reports/ 已退役）"):
        hits = legacy_hits(text)
        assert hits, f"夹具前提变了：{text!r} 里应当有一个旧目录 token"
        assert all(hit["naming_only"] for hit in hits), f"{text!r} 应当整句算豁免：{hits}"


# ---------------------------------------------------------------- ③ 覆盖（0 命中不是真空）


def test_the_scan_covers_every_installed_tool() -> None:
    """扫描面 = 装配面：126 件逐件相等、名字集合逐字相同、两格都是非空字面量。"""
    from agentflow.store import Store
    from agentflow.tools import ROLES, build_registry

    rows = scan_tree()
    ws = pathlib.Path(tempfile.mkdtemp(prefix="example-landing-")) / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    store = Store(ws)
    store.init()
    reg = build_registry(store=store, workspace_root=ws, roles=tuple(ROLES),
                         strict=True).registry
    installed = set(reg.names())

    scanned = [row["tool"] for row in rows]
    assert len(scanned) == len(set(scanned)), f"同一个工具名被读到多次：{scanned}"
    assert "" not in scanned, "有一条样例没解析出工具名（AST 读法退化了）"
    assert set(scanned) == installed, (
        "扫描面与装配面对不上（0 命中因此不能算数）：\n"
        f"  只在扫描面：{sorted(set(scanned) - installed)}\n"
        f"  只在装配面：{sorted(installed - set(scanned))}")
    assert len(rows) >= 100, f"只读到 {len(rows)} 件 ⇒ 有工具模块没被扫到"

    gaps: list[str] = []
    for row in rows:
        for field, literal_key in (("example", "example_literal"),
                                   ("example_code", "example_code_literal")):
            if not row[field].strip():
                gaps.append(f"{row['tool']}：{field} 是空的")
            if not row[literal_key]:
                gaps.append(f"{row['tool']}：{field} 不是字面量（动态表达式读不出落点）")
    assert gaps == [], "样例两格有缺口（这一条会看不见它们）：\n  - " + "\n  - ".join(gaps)
