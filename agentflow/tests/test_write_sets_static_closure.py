# -*- coding: utf-8 -*-
"""跨模块调用闭包：角色经间接调用写的表，必须都在它的写集里（WRITESET-D 的常驻判据）。

## 为什么还要第二把尺子（文件级写点判据看不见这一跳）

`tests/test_write_sets_match_their_write_points.py` 的写点归属是文件级的：
`tools/doc_tools.py` 整份归 G，于是 `AgentD.write_report` -> `doc_tools.record_research_report`
-> `tx.upsert("documents", ...)` 那条链在它眼里只是"G 的写点"。`G-REVISE-CLOSE`
（2026-11-22）的真缺口正是这样漏掉的：写点在代码里长出来，而 D 的写集里没有
`documents`，并发轴（`policy.estimate_write_conflict`）漏算 D×G。

文件级的 `FUNCTION_WRITE_CHANNELS` 补上了"已登记的那一格"，但它是登记形态：
人得先知道有那一跳，才会去登记。本判据从角色的实现包出发，沿可静态解析的调用
（同文件顶层函数 / `self.<方法>` / `from X import f` 后的 `f(...)`）跟到底，把沿途的
直接字面量写点算给该角色 —— 它能发现"还没被登记的那一跳"。

口径与 `temp/writesetd/probe_static_closure.py` 逐条相同（深度 <= 3、只跟三类调用、
夹具函数跳过、框架记账表单列）。本文件把探针升成常驻判据，并补反真空与正控。

## 判据

| 条 | 判据 | 红了说明什么 |
|---|---|---|
| a | 真树上逐角色闭包写点 与 `WRITE_SETS` ∪ 不进写集的四格 的差为空 | 有人加了跨模块写口没改写集（并发轴漏算冲突） |
| b | 反真空（合成树）：角色经同文件函数间接写未登记表 ⇒ 必红；同一条路的浅扫（只看入口函数自己的写点）看不见它 | a 之所以抓得到，是闭包那一跳；不是"扫描器碰巧看见了" |
| b2 | 反真空（合成树）：角色经 `from <模块> import f` 的跨模块跳写未登记表 ⇒ 必红 | 原缺口 `D -> doc_tools.record_research_report` 那一形也在判据的可见面里 |
| c | 反真空（真树 + 历史缺口）：把 `documents` 从 D 的声明里摘掉 ⇒ 必红，并点名 `write_report.py` 那一格 | 这条判据能提前发现 `G-REVISE-CLOSE` 那一类（它就是为此写的） |
| d | 非空：闭包真的扫到各角色的写点（D 的 documents、E 的 experiments、A 的 search_requests ...） | "全绿"只是因为扫描器什么都没看见 |
| e | 不进写集的四格都真的被扫到，且与文件级判据的登记逐键相同 | 登记变成永久借口 / 两份登记分家 |
| f | 口径锁：跨角色对象的方法调用（`self.b.register_statement()`）不算调用者的写 | 扫描器被"改进"成把 B 的写算给 D（双重归属） |

## 已知盲区（写在这里，不许把"没扫到"读成"没有那条路"）

- 不跟跨角色对象的方法调用：那是被调角色的写（D 递指针给 B，写 statements 的是 B）；
- 不跟动态分派（字符串函数名 / `getattr` / registry 工具分派）—— 后者由
  `capabilities.TOOL_WRITE_SETS` 的 AST 判据守；
- 只跟模块级函数：类方法只能经 `self.<方法>` 或模块级函数间接到达；
- 真机事件流覆盖的路径（跑过的代码）另由 `temp/writesetd/probe_runtime.py` 那一把尺子量。

三态：解析不了的文件按口径跳过（与探针一致），但"跳过"不折成"干净" —— 判据 d
要求扫描面真的覆盖了 11 个角色 + 主控，且每一条已知通道都被扫到。
"""
from __future__ import annotations

import ast
import functools
import pathlib
import sys
import warnings

import pytest

SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
_AGENTFLOW = SRC / "agentflow"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from agentflow import capabilities as C  # noqa: E402
from agentflow import schema as S  # noqa: E402

#: 写入某张表的事务方法（与 `capabilities._write_calls_in` / 写点判据同一族）。
WRITE_METHODS = frozenset({"upsert", "append", "insert_unique", "mark_dirty"})

#: 框架记账表：本就不进角色写集（`capabilities.CONDUCTOR_WRITE_SET`），单列。
FRAMEWORK_TABLES = frozenset({"tasks", "usage_ledger", "events", "counters", "eval_results"})

#: 闭包深度上限（与探针逐字相同：深一跳就够发现"跨模块写口"，再深会把整棵树收进来）。
MAX_DEPTH = 3

#: 夹具函数名前缀/全名（与探针逐字相同）。
_FIXTURE_PREFIXES = ("_selftest", "_seed")
_FIXTURE_NAMES = frozenset({"selftest"})

#: 实际写、但不进写集的四格（口径与
#: `tests/test_write_sets_match_their_write_points.py::OFF_SET_WRITES` 相同；
#: 判据 e 逐键比对两份登记，防止这里变成永久借口）。
OFF_SET_WRITES = frozenset({
    ("B", "tasks"), ("F", "tasks"), ("M", "tasks"), ("V", "statements"),
})


def _is_fixture(name: str) -> bool:
    return name in _FIXTURE_NAMES or name.startswith(_FIXTURE_PREFIXES)


class _Unit:
    """一个模块：顶层函数、类方法、文件级 import 映射（探针 `Unit` 的同一口径）。"""

    def __init__(self, path: pathlib.Path, src_root: pathlib.Path) -> None:
        self.path = path
        rel = path.relative_to(src_root).with_suffix("")
        self.name = ".".join(rel.parts)
        with warnings.catch_warnings():
            # 别的模块里有非法的转义序列（`"\\d"` 之类），`ast.parse` 会发警告；
            # 那与"这一跳能不能跟"无关，不该把判据输出淹掉。
            warnings.simplefilter("ignore", DeprecationWarning)
            warnings.simplefilter("ignore", SyntaxWarning)
            self.tree = ast.parse(path.read_text(encoding="utf-8"))
        self.funcs: dict[str, ast.AST] = {}
        self.methods: dict[str, dict[str, ast.AST]] = {}
        for node in self.tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self.funcs[node.name] = node
            elif isinstance(node, ast.ClassDef):
                self.methods[node.name] = {
                    n.name: n for n in node.body
                    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                }
        self.imports: dict[str, tuple[str, str]] = {}
        for node in ast.walk(self.tree):
            if not isinstance(node, ast.ImportFrom):
                continue
            base = node.module or ""
            if node.level:
                pkg = self.name.split(".")
                up = pkg[: max(0, len(pkg) - node.level)]
                base = ".".join([*up, *([base] if base else [])])
            for alias in node.names:
                self.imports[alias.asname or alias.name] = (base, alias.name)


def _tables_of(node: ast.AST) -> set[str]:
    """一个节点自己的直接字面量写点 `tx.<写方法>("<表>")`（不跟调用）。"""
    out: set[str] = set()
    for sub in ast.walk(node):
        if not isinstance(sub, ast.Call):
            continue
        fn = sub.func
        if not (isinstance(fn, ast.Attribute) and fn.attr in WRITE_METHODS
                and isinstance(fn.value, ast.Name) and fn.value.id == "tx"):
            continue
        if sub.args and isinstance(sub.args[0], ast.Constant) and isinstance(sub.args[0].value, str):
            out.add(sub.args[0].value)
    return out


def _calls_of(node: ast.AST) -> list[tuple[str, str]]:
    """函数体里的可跟调用：`("name", 名)` / `("self", 方法名)` / `("mod", "mod.func")`。"""
    out: list[tuple[str, str]] = []
    for sub in ast.walk(node):
        if not isinstance(sub, ast.Call):
            continue
        fn = sub.func
        if isinstance(fn, ast.Name):
            out.append(("name", fn.id))
        elif isinstance(fn, ast.Attribute) and isinstance(fn.value, ast.Name):
            if fn.value.id == "self":
                out.append(("self", fn.attr))
            else:
                out.append(("mod", f"{fn.value.id}.{fn.attr}"))
    return out


def _closure_hits_impl(root: pathlib.Path, roles: tuple[str, ...], conductor: str,
                       max_depth: int) -> dict[str, dict[str, list[str]]]:
    root = pathlib.Path(root)
    unit_list: list[_Unit] = []
    for py in sorted(root.rglob("*.py")):
        try:
            unit_list.append(_Unit(py, root))
        except SyntaxError:
            # 解析不了的文件与探针同口径：跳过，但判据 d 用"角色覆盖数"挡住"跳过 = 干净"。
            continue
    units = {u.name: u for u in unit_list}
    by_path = {u.path: u for u in unit_list}

    def resolve_import(unit: _Unit, local: str) -> tuple[str, str] | None:
        got = unit.imports.get(local)
        if got is None:
            return None
        base, symbol = got
        if symbol in ("*", None):
            return None
        return base, symbol

    def walk(unit: _Unit, node: ast.AST, *, cls: str | None, depth: int,
             seen: set[tuple[str, int]]) -> set[str]:
        key = (unit.name, id(node))
        if key in seen or depth > max_depth:
            return set()
        seen.add(key)
        tables = _tables_of(node)
        for kind, name in _calls_of(node):
            target: tuple[_Unit, ast.AST | None, str | None] | None = None
            if kind == "name":
                target = (unit, unit.funcs.get(name), None)
                if target[1] is None:
                    imp = resolve_import(unit, name)
                    if imp:
                        mod, sym = imp
                        dest = units.get(mod)
                        if dest is not None:
                            target = (dest, dest.funcs.get(sym), None)
            elif kind == "self" and cls:
                target = (unit, None, cls) if name in unit.methods.get(cls, {}) else None
            elif kind == "mod":
                local, _, attr = name.partition(".")
                imp = resolve_import(unit, local)
                if imp:
                    mod, _sym = imp
                    dest = units.get(mod)
                    if dest is not None and attr in dest.funcs:
                        target = (dest, dest.funcs[attr], None)
            if target is None or target[1] is None:
                continue
            dest_unit, dest_node, dest_cls = target
            tables |= walk(dest_unit, dest_node, cls=dest_cls, depth=depth + 1, seen=seen)
        return tables

    role_tables: dict[str, dict[str, list[str]]] = {}
    targets = (*roles, conductor) if conductor else tuple(roles)
    for role in targets:
        if conductor and role == conductor:
            files = [root / "agentflow" / "conductor.py"]
        else:
            files = sorted((root / "agentflow" / f"agent_{role.lower()}").glob("*.py"))
        hits: dict[str, list[str]] = {}
        for py in files:
            unit = by_path.get(py)
            if unit is None:
                continue
            for name, node in unit.funcs.items():
                if _is_fixture(name):
                    continue
                for table in walk(unit, node, cls=None, depth=0, seen=set()):
                    hits.setdefault(table, []).append(f"{py.name}:{name}")
            for cls, methods in unit.methods.items():
                for name, node in methods.items():
                    if _is_fixture(name):
                        continue
                    for table in walk(unit, node, cls=cls, depth=0, seen=set()):
                        hits.setdefault(table, []).append(f"{py.name}:{cls}.{name}")
        role_tables[role] = hits
    return role_tables


#: 返回的 dict 只读：调用方只许读，不许改（缓存共享同一份）。
_closure_hits = functools.lru_cache(maxsize=8)(_closure_hits_impl)


def closure_hits(src_root: pathlib.Path = SRC, *, roles: tuple[str, ...] | None = None,
                 conductor_role: str | None = S.CONDUCTOR_ROLE,
                 max_depth: int = MAX_DEPTH) -> dict[str, dict[str, list[str]]]:
    """真树 / 合成树上的闭包写点：`{角色: {表: [入口函数证据…]}}`（纯读）。"""
    role_list = tuple(S.ROLES) if roles is None else tuple(roles)
    conductor = str(conductor_role) if conductor_role else ""
    return _closure_hits(str(pathlib.Path(src_root)), role_list, conductor, int(max_depth))


def compare(role_hits: dict[str, dict[str, list[str]]], *, tables: set[str],
            declared: dict[str, frozenset[str]],
            framework_tables: frozenset[str] = FRAMEWORK_TABLES,
            off: frozenset[tuple[str, str]] = OFF_SET_WRITES) -> dict[str, dict[str, list[str]]]:
    """闭包写点里"没登记"的那一部分（纯函数：反真空直接喂合成输入）。"""
    findings: dict[str, dict[str, list[str]]] = {}
    for role, hits in role_hits.items():
        extra = {
            table: sorted(set(where))[:6]
            for table, where in sorted(hits.items())
            if table in tables and table not in framework_tables
            and table not in declared.get(role, frozenset())
            and (role, table) not in off
        }
        if extra:
            findings[role] = extra
    return findings


def _declared(roles: tuple[str, ...]) -> dict[str, frozenset[str]]:
    return {role: frozenset(str(t) for t in (C.WRITE_SETS.get(role) or ()))
            for role in roles}


def scan(src_root: pathlib.Path = SRC, *, roles: tuple[str, ...] | None = None,
         conductor_role: str | None = S.CONDUCTOR_ROLE,
         declared: dict[str, frozenset[str]] | None = None,
         tables: set[str] | None = None,
         framework_tables: frozenset[str] = FRAMEWORK_TABLES,
         off: frozenset[tuple[str, str]] = OFF_SET_WRITES) -> dict:
    """闭包扫描 + 与写集比对（`src_root` / `declared` 是形参：反真空用合成树与替身声明）。

    未给 `declared` 时读 `capabilities.WRITE_SETS`（派生层，也就是并发轴唯一读的那一份）。
    """
    role_list = tuple(S.ROLES) if roles is None else tuple(roles)
    hits = closure_hits(src_root, roles=role_list, conductor_role=conductor_role)
    effective = dict(declared) if declared is not None else _declared(role_list)
    table_names = set(S.TABLES) if tables is None else set(tables)
    findings = compare(hits, tables=table_names, declared=effective,
                       framework_tables=framework_tables, off=off)
    return {"findings": findings, "role_hits": hits, "declared": effective,
            "tables": sorted(table_names)}


# ============================================================ a 真树：闭包写点 == 写集
def test_a_the_real_tree_has_no_unregistered_indirect_write() -> None:
    """a：逐角色，闭包能到达的写点都在 `WRITE_SETS`（或登记为不进写集）里。"""
    out = scan()
    assert not out["findings"], (
        "这些角色经间接调用写的表不在它的写集里（并发轴会漏算冲突）：\n"
        + "\n".join(f"[{role}] " + "；".join(f"{table} <- {', '.join(where)}"
                                            for table, where in rows.items())
                    for role, rows in sorted(out["findings"].items())))


# ============================================================ b 反真空：同文件间接写
def test_b_a_same_file_indirect_write_turns_the_criterion_red(tmp_path: pathlib.Path) -> None:
    """b：角色经同文件函数间接写未登记表 ⇒ 必红；浅扫看不见它。"""
    pkg = tmp_path / "agentflow" / "agent_q"
    pkg.mkdir(parents=True)
    (pkg / "run.py").write_text(
        "def _indirect(tx):\n"
        "    tx.upsert('unregistered', {})\n"
        "\n"
        "def run(tx):\n"
        "    _indirect(tx)\n",
        encoding="utf-8")
    out = scan(tmp_path, roles=("Q",), conductor_role=None,
               declared={"Q": frozenset()}, tables={"unregistered"}, off=frozenset())
    assert set(out["findings"]) == {"Q"}, out["findings"]
    assert "unregistered" in out["findings"]["Q"], out["findings"]
    evidence = out["findings"]["Q"]["unregistered"]
    assert any("run.py:run" in where for where in evidence), evidence

    # 同一条假路径的浅扫：只看入口函数 `run` 自己的节点，一个写点都没有
    # —— 红是"跟了 `_indirect` 那一跳"带来的，不是碰巧看见的。
    unit = _Unit(pkg / "run.py", tmp_path)
    assert _tables_of(unit.funcs["run"]) == set(), (
        "夹具前提崩了：`run` 自己就有写点，这条反真空量不到闭包那一跳")


# ============================================================ b2 反真空：跨模块 import 跳
def test_b2_a_cross_module_import_hop_is_caught(tmp_path: pathlib.Path) -> None:
    """b2：角色经 `from <模块> import f` 的跳写未登记表 ⇒ 必红（`G-REVISE-CLOSE` 的形状）。

    D -> `doc_tools.record_research_report` 的那条链就是这一形：写点不在角色的实现包里，
    而在一个 `from ..tools.doc_tools import ...` 进来的模块级函数里。
    """
    pkg = tmp_path / "agentflow" / "agent_q"
    pkg.mkdir(parents=True)
    (pkg / "run.py").write_text(
        "from agentflow._q_lib import indirect\n"
        "\n"
        "def run(tx):\n"
        "    indirect(tx)\n",
        encoding="utf-8")
    (tmp_path / "agentflow" / "_q_lib.py").write_text(
        "def indirect(tx):\n"
        "    tx.append('other_unregistered', {})\n",
        encoding="utf-8")
    out = scan(tmp_path, roles=("Q",), conductor_role=None,
               declared={"Q": frozenset()}, tables={"other_unregistered"}, off=frozenset())
    assert "other_unregistered" in (out["findings"].get("Q") or {}), out["findings"]


# ============================================================ c 反真空：历史缺口
def test_c_removing_documents_from_d_reddens_the_historical_gap() -> None:
    """c：把 documents 从 D 的声明里摘掉 ⇒ 必红并点名 write_report.py 那一格。

    这条就是 `G-REVISE-CLOSE` 之前的真树读数：D 经 `write_report` ->
    `doc_tools.record_research_report` 写 `documents`，而 `WRITE_SETS["D"]` 里没有它。
    判据 a 在那种盘面上会红，说明这条判据能提前发现那一类缺口。
    """
    out = scan()
    declared = {role: frozenset(tables) for role, tables in out["declared"].items()}
    baseline = compare(out["role_hits"], tables=set(out["tables"]), declared=declared)
    assert not baseline, f"真树现在应当是干净的（先修数据，再跑这条反真空）：{baseline}"

    declared["D"] = declared["D"] - {"documents"}
    red = compare(out["role_hits"], tables=set(out["tables"]), declared=declared)
    assert "D" in red and "documents" in red["D"], red
    evidence = red["D"]["documents"]
    assert any("write_report.py" in where for where in evidence), (
        f"点名证据不是 D 的写口那一跳：{evidence}")


# ============================================================ d 非空
def test_d_the_scan_is_not_vacuous() -> None:
    """d：扫描面覆盖 11 个角色 + 主控，且几条已知通道真的被扫到。"""
    out = scan()
    hits = out["role_hits"]
    assert set(hits) == set(S.ROLES) | {S.CONDUCTOR_ROLE}, sorted(hits)
    assert hits["D"].get("documents"), "D 的 documents 写口没扫到 ⇒ 扫描器坏了或那条链断了"
    assert any("write_report.py" in where for where in hits["D"]["documents"]), hits["D"]
    assert hits["E"].get("experiments"), hits["E"]
    assert hits["A"].get("search_requests"), hits["A"]
    assert hits["G"].get("documents"), hits["G"]
    assert hits["L"].get("experiments"), hits["L"]
    # 夹具函数不是产品写点：`agent_g/core.py::_selftest` 写 statements 一类的路径必须被跳过。
    for role, tables in hits.items():
        for table, where in tables.items():
            assert not any("_selftest" in w or "_seed" in w for w in where), (
                f"夹具函数被算成 {role} 的产品写点：{table} <- {where}")


# ============================================================ e 不进写集的登记
def test_e_the_off_set_is_real_and_matches_the_file_level_registration() -> None:
    """e：四格都真有写点（本判据或文件级判据扫到），且两份登记逐键相同。

    `V.statements` 的写点不在 `agent_v/**` 里（V 的秘书那一格在共享模块），闭包从角色
    实现包出发看不到它 —— 那一格由文件级判据的 `WRITE_CHANNELS`（`v_sign.py` /
    `vsigns.py` / `v_grades.py`）登记。所以"是真的"按两把尺子的并集判。
    """
    out = scan()
    import test_write_sets_match_their_write_points as file_level

    file_hits = file_level.scan()["roles"]
    for role, table in sorted(OFF_SET_WRITES):
        seen = table in out["role_hits"].get(role, {})
        file_seen = table in (file_hits.get(role) or {})
        assert seen or file_seen, (
            f"OFF_SET_WRITES 登记了 {role}.{table}，两把尺子都扫不到它 ⇒ 登记是假的")
    assert set(OFF_SET_WRITES) == set(file_level.OFF_SET_WRITES), (
        "两份'不进写集'登记分家了：闭包判据与文件级判据必须读同一张表")


# ============================================================ f 口径锁：跨角色对象不跟
def test_f_cross_role_object_calls_are_not_attributed_to_the_caller(
        tmp_path: pathlib.Path) -> None:
    """f：`self.b.register_statement()` 是 B 的写，不是 Q 的（口径与探针一致）。"""
    pkg = tmp_path / "agentflow" / "agent_q"
    pkg.mkdir(parents=True)
    (pkg / "run.py").write_text(
        "def run(self):\n"
        "    self.b.register_statement()\n",
        encoding="utf-8")
    out = scan(tmp_path, roles=("Q",), conductor_role=None,
               declared={"Q": frozenset()}, tables={"statements"}, off=frozenset())
    assert out["role_hits"]["Q"] == {}, (
        f"跨角色对象的方法调用被算给了调用者：{out['role_hits']['Q']}")


if __name__ == "__main__":          # pragma: no cover - 手工跑这一份时用
    raise SystemExit(pytest.main([__file__, "-q"]))
