# -*- coding: utf-8 -*-
"""判据：CLI 里自称只读的命令函数，函数体不许藏一份没写明的写调用。

## 为什么有这一条（CLI-DOC-FIX，2026-11-23）

`cmd_artifacts` 的 docstring 曾写「`record` 写一行归属，其余五个 action 只读」，
而 `report --out` 那条分支做 `mkdir` + `write_text`：声明说只有 `record` 写，
实现里却有第二处写。`--out` 是显式 opt-in，行为本身没错，错的是声明 ——
正是"声明与实现不符"这个缺陷形态。

所以判据只有一句：函数 docstring 里出现只读承诺时，函数体里每个直接写调用
都必须在同一份 docstring 里被写明 —— 无门控的写要按名字点名（如 `init`），
opt-in 的写要有一句同时点到那个开关（`--out`）与"写"。

## 三条（缺一条就成空判据）

1. 真身：本仓 `src/agentflow/cli.py` 扫出 0 个"有承诺、没写明"的写点，
   且扫描面真的读到了那些承诺（条数与点名函数都在下界上）；
2. 反真空：把 `cmd_artifacts` 的 docstring 在内存里换回旧写法
   （「其余五个 action 只读」）⇒ 第 1 条当场红（不落盘，见
   `_with_old_artifacts_docstring`）；
3. 规则本体：人造片段上四档两两成对（无门控写了没点名 / 点了名 / opt-in 没写明 /
   写明），红绿各两档 —— 证明 1、2 不是"永远绿"也不是"永远红"。

## 扫描边界（刻意不装作全知）

只看函数体里直接的写调用（`init/mkdir/touch/write_text/open(...,'w')` 等），
经由辅助函数的间接写不在点名面内：`record` 那一处由
`tests/test_artifact_registration_write_entries.py` 守，`status`/`verify` 的
`Store.init()` 是直接的，所以它们必须被这条判据按名字放过或点名。
"只读承诺"只认三种写法：`读写：只读`、`不读不写`、以及"只读"与
action/子命令/命令 同句出现 —— 全仓 154 个函数里只命中 18 个，不会把
"不是只读"这类句子读成承诺。
"""
from __future__ import annotations

import ast
import re
from argparse import Namespace
from pathlib import Path

import pytest

#: 被测真身（不是本测试自己的副本）。
CLI_SRC = Path(__file__).resolve().parents[1] / "src" / "agentflow" / "cli.py"

#: 直接写调用名。与 `temp/clitoolsside/scan_readonly_side_effects.py` 同一批，
#: 另加 `write`（`writelines` 之外的行写）与 `replace`（原子替换的另一种落点）。
WRITE_NAMES = frozenset({
    "init", "mkdir", "touch", "write_text", "write_bytes", "unlink", "rmtree",
    "rename", "replace", "dump", "dump_json", "makedirs", "copy", "copy2",
    "copyfile", "move", "_atomic_write", "writelines", "write",
})

#: 只读承诺的两种整句写法。
CLAIM_LITERALS = ("读写：只读", "不读不写")

#: 第三种：动作级承诺（"其余五个 action 只读" / "list / plan 只读"）。
#: 按句号切句而不是按行/分号：同一句在 docstring 里折行不该让承诺消失。
CLAIM_ACTION_RE = re.compile(r"action|子命令|命令")

#: 一句同时出现开关与这些词，才算"这份 opt-in 写是写明的"。
WRITE_WORDS = ("写", "建目录", "mkdir")

#: 改前那一版 `cmd_artifacts` docstring（反真空用；逐字来自 git HEAD 与改前盘上）。
OLD_ARTIFACTS_DOC = (
    "产物归属：登记 / 列出 / 核对 / 问归属 / 找没归属的 / 渲染成表。\n"
    "\n"
    "三态（与全仓同一条纪律）：0 = 查过、都对得上；1 = 查过了、有变了的产物；\n"
    "2 = 没查成（路径不给 / 越界 / 文件不存在 / 核对里有读不出来的）。\n"
    "\n"
    "`record` 是唯一写的动作，而且先核文件后写台账 —— 一条钉不住内容的登记\n"
    "不是弱证据，是假证据（见 `agentflow.artifacts` 的模块 docstring）。\n"
    "\n"
    "读写：读 `artifacts` 台账与盘上文件的哈希；`record` 写一行归属，其余五个 action 只读。\n"
    "实现方式一句话：`artifacts` 模块（登记、哈希、归属查询各一处实现）。\n"
)


# ---------------------------------------------------------------- 扫描器本体
# 放在测试文件里而不是 `scripts/`：它判的是"声明与实现同源"，是产品行为判据；
# 一次性取证探针另存 `temp/clidoc/`（规矩 R2）。


def _write_of(node: ast.AST) -> str | None:
    """这个 AST 节点是不是一处文本/布局写调用？返回写调用名，否则 `None`。"""
    if not isinstance(node, ast.Call):
        return None
    f = node.func
    name = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", None)
    if name in WRITE_NAMES:
        return name
    if name == "open":
        for arg in node.args[1:]:
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str) \
                    and any(c in arg.value for c in "wax+"):
                return f"open({arg.value!r})"
    return None


def _claim_kinds(doc: str) -> tuple[str, ...]:
    """docstring 里的只读承诺（空元组 = 没有承诺，这个函数不在扫描面内）。"""
    got = tuple(lit for lit in CLAIM_LITERALS if lit in doc)
    if got:
        return got
    for sentence in doc.split("。"):
        if "只读" in sentence and CLAIM_ACTION_RE.search(sentence):
            return ("action-level",)
    return ()


def _body_nodes(fn: ast.AST) -> list[ast.AST]:
    """函数体里的节点，但不进嵌套的 def / class（它们的写点归它们自己的 docstring）。"""
    out: list[ast.AST] = []
    stack = list(ast.iter_child_nodes(fn))
    while stack:
        node = stack.pop()
        out.append(node)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        stack.extend(ast.iter_child_nodes(node))
    return out


def _gate_flag(call: ast.AST, parents: dict[int, ast.AST]) -> str | None:
    """这处写调用被哪个 `if args.<flag>` 门控着？没有门控 ⇒ `None`。

    只看最近一层函数的祖先链（不进嵌套函数）：`if args.out:` 是
    `report --out` 那种显式 opt-in 的实现形态。
    """
    cur = parents.get(id(call))
    while cur is not None and not isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef)):
        if isinstance(cur, ast.If):
            for sub in ast.walk(cur.test):
                if isinstance(sub, ast.Attribute) and isinstance(sub.value, ast.Name) \
                        and sub.value.id == "args":
                    return sub.attr
        cur = parents.get(id(cur))
    return None


def _declared(doc: str, write: str, gate: str | None) -> bool:
    """这一处写在 docstring 里写明了没有。

    门控写：必须有一句同时点到 `--<开关>` 与"写"（只提开关不算 —— "不带 --out
    只打印"这种句子正是反真空要区分的情形）。无门控写：docstring 按名字点到它
    （`status`/`verify` 的「它刻意会 `st.init()`」就是这一档）。
    """
    if gate:
        for segment in re.split(r"[。；\n]", doc):
            if f"--{gate}" in segment and any(word in segment for word in WRITE_WORDS):
                return True
        return False
    return write in doc


def scan_readonly_writes(source: str) -> list[tuple[str, int, str, str]]:
    """扫一份 cli.py 源码：返回 `(函数名, 行号, 写调用, 门控开关)` 的未写明写点。"""
    tree = ast.parse(source)
    parents: dict[int, ast.AST] = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[id(child)] = node
    findings: list[tuple[str, int, str, str]] = []
    for fn in ast.walk(tree):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        doc = ast.get_docstring(fn) or ""
        if not _claim_kinds(doc):
            continue
        for node in _body_nodes(fn):
            write = _write_of(node)
            if write is None:
                continue
            gate = _gate_flag(node, parents)
            if not _declared(doc, write, gate):
                findings.append((fn.name, node.lineno, write, gate or ""))
    return findings


def _claimed_functions(source: str) -> set[str]:
    """扫描面：docstring 里带只读承诺的函数名（反真空要看见它不为空）。"""
    return {fn.name for fn in ast.walk(ast.parse(source))
            if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef))
            and _claim_kinds(ast.get_docstring(fn) or "")}


def _find_function(tree: ast.AST, name: str) -> ast.FunctionDef | ast.AsyncFunctionDef | None:
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    return None


def _with_old_artifacts_docstring(source: str) -> str:
    """把 `cmd_artifacts` 的 docstring 逐字换回改前那一版（只在内存里换）。

    做法按 AST 给出的 docstring 行区间换行，再让 `ast.get_docstring` 读回来与
    常量逐字相等 —— 换失败就当场红，不会静默扫一份没换成的源码。
    """
    tree = ast.parse(source)
    fn = _find_function(tree, "cmd_artifacts")
    assert fn is not None, "cli.py 里找不到 cmd_artifacts（判据失去对象）"
    first = fn.body[0]
    assert isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) \
        and isinstance(first.value.value, str), "cmd_artifacts 的第一句不是 docstring"
    lines = source.splitlines(keepends=True)
    body = OLD_ARTIFACTS_DOC.splitlines()
    rebuilt = ["    " + '"""' + body[0] + "\n"]
    rebuilt += ["    " + line + "\n" for line in body[1:]]
    rebuilt += ["    " + '"""' + "\n"]
    mutated = "".join(lines[: first.lineno - 1] + rebuilt + lines[first.end_lineno:])
    got = ast.get_docstring(_find_function(ast.parse(mutated), "cmd_artifacts"))
    assert got == OLD_ARTIFACTS_DOC.rstrip("\n"), "反真空的换行拼出来不是旧 docstring，注入失败"
    return mutated


# ---------------------------------------------------------------- ① 真身


def test_no_readonly_claim_hides_an_undeclared_write() -> None:
    """本仓 cli.py：自称只读的函数里，0 个没写明的写点。"""
    source = CLI_SRC.read_text(encoding="utf-8")
    claims = _claimed_functions(source)
    # 反真空：扫描面不是空的，而且那几条必须真的在面里（判据失去对象时不许绿）。
    assert len(claims) >= 12, f"只读到 {len(claims)} 个带只读承诺的函数，扫描面退化了"
    assert {"cmd_status", "cmd_verify", "cmd_artifacts"} <= claims, (
        f"三处已知声明面没被读到：{sorted(claims)}")
    findings = scan_readonly_writes(source)
    assert findings == [], (
        "这些函数自称只读，函数体里却有 docstring 没写明的写调用"
        f"（函数, 行, 写调用, 门控开关）：{findings} —— "
        "opt-in 的写要在 docstring 里写一句同时点到开关与'写'，"
        "无门控的写要按名字点名（如 `init`）")


# ---------------------------------------------------------------- ② 反真空


def test_the_old_artifacts_claim_turns_this_red() -> None:
    """docstring 改回「其余五个 action 只读」⇒ ① 必红（每个 `--out` 写点各一条）。"""
    source = CLI_SRC.read_text(encoding="utf-8")
    findings = scan_readonly_writes(_with_old_artifacts_docstring(source))
    artifacts = [f for f in findings if f[0] == "cmd_artifacts"]
    assert len(artifacts) == 2, (
        f"旧声明下该有 2 条写点（mkdir / write_text），实得 {findings} —— "
        "反真空失效：① 的绿不是靠这条声明守住的")
    assert {f[2] for f in artifacts} == {"mkdir", "write_text"}, artifacts
    assert {f[3] for f in artifacts} == {"out"}, (
        f"两条写点的门控开关都该读成 `--out`：{artifacts}")


# ---------------------------------------------------------------- ③ 规则本体


_SNIPPET = '''
def gated_undeclared(args):
    """渲染成表。读写：只读。"""
    if args.out:
        Path("x").mkdir(parents=True)


def gated_declared(args):
    """渲染成表。读写：只读；带 --out 会写文件。"""
    if args.out:
        Path("x").write_text("t")


def plain_undeclared(args):
    """看看库里有什么。读写：只读。"""
    st.init()


def plain_declared(args):
    """看看库里有什么。读写：只读。它刻意会 st.init()。"""
    st.init()
'''


def test_the_rule_flags_undeclared_writes_and_passes_declared_ones() -> None:
    """人造四档：无门控与 opt-in 各一对，未写明红、写明绿。"""
    findings = scan_readonly_writes(_SNIPPET)
    assert {(f[0], f[2], f[3]) for f in findings} == {
        ("gated_undeclared", "mkdir", "out"),
        ("plain_undeclared", "init", ""),
    }, findings


# ---------------------------------------------------------------- ④ 行为面：五个只读 action


def _tree(root: Path) -> dict[str, tuple]:
    """整棵树的指纹（路径 → 类型 / 字节 / mtime_ns）；写没写盘一眼可见。"""
    got: dict[str, tuple] = {}
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root).as_posix()
        if p.is_dir():
            got[rel] = ("dir",)
        else:
            got[rel] = ("file", p.read_bytes(), p.stat().st_mtime_ns)
    return got


def _args(root: Path, action: str, target: list[str] | None = None,
          out: str | None = None) -> Namespace:
    return Namespace(command="artifacts", action=action, root=str(root),
                     target=list(target or []), producer="", kind="", task_id="",
                     exit_code=None, note="", out=out, json=False)


def test_the_five_read_actions_write_nothing_and_report_out_is_the_only_opt_in(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """`list/verify/owners/unowned/report`（不带 `--out`）零写盘；`report --out` 才写。"""
    from agentflow import artifacts as A
    from agentflow import cli

    ws = tmp_path / "ws"
    (ws / "out").mkdir(parents=True)
    (ws / "out" / "a.md").write_text("正文", encoding="utf-8")
    A.record(ws, path="out/a.md", producer="G", kind="report")
    before = _tree(ws)

    rcs = {
        "list": cli.cmd_artifacts(_args(ws, "list")),
        "verify": cli.cmd_artifacts(_args(ws, "verify")),
        "owners": cli.cmd_artifacts(_args(ws, "owners", ["out/a.md"])),
        "unowned": cli.cmd_artifacts(_args(ws, "unowned", ["out"])),
        "report": cli.cmd_artifacts(_args(ws, "report")),
    }
    capsys.readouterr()
    after = _tree(ws)
    assert after == before, (
        "这五个 action 不带 `--out` 时必须只读，实际动了盘："
        f"{sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))}")
    assert set(rcs.values()) <= {0, 1}, f"五个 action 只该退 0/1：{rcs}"

    ledger = (ws / "ARTIFACTS.jsonl").read_bytes()
    rc = cli.cmd_artifacts(_args(ws, "report", out="out/report/tables.md"))
    capsys.readouterr()
    written = ws / "out" / "report" / "tables.md"
    assert rc == 0, rc
    assert written.is_file(), "`report --out` 没写文件（声明说带 --out 会写）"
    assert "| 路径 |" in written.read_text(encoding="utf-8"), "写出来的不是那张表"
    assert (ws / "ARTIFACTS.jsonl").read_bytes() == ledger, "`report --out` 不许动台账"
    final = _tree(ws)
    changed = sorted(k for k in set(before) | set(final) if before.get(k) != final.get(k))
    assert changed == ["out/report", "out/report/tables.md"], (
        f"`report --out` 只该多出目标文件与缺的目录，实得 {changed}")
