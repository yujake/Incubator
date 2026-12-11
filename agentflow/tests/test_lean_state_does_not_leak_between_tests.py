# -*- coding: utf-8 -*-
"""判据：Lean 开关的读数不许从上一条用例漏到下一条（第二处泄漏的收口）。

## 第二处泄漏是什么（2026-11-05 实测）

`settings` 自己不缓存读数，会留在进程里的是 `agent_prompts` 的那几个 `lru_cache`
（`_lean_switch` / `_toolchain_readings` / `toolchain_facts_text`）。关档夹具把开关设成关、
并在关档下渲染过一次提示词之后，收尾若只 `importlib.reload(settings)`，缓存里仍是关档
那一次算出来的结论；而 `monkeypatch` 的 undo 在夹具之后才跑 —— 于是"环境已经回到
基线、读数还停在关档"这一档会一直活到后面每一条渲染提示词的用例。

实测读数（修前）：先跑 `tests/test_lean_modes_matrix.py` 里那条没收回基线的用例、再跑
`tests/test_lean_file_is_taught_by_channel.py`（同一进程），G 的渲染缺五条只在开档才
出现的锚点（`numeric（数值证明` / `formal（形式化）` / `` `lean_target` 必填 `` /
`无依据的声称` / `自称有数值证据`）；单独跑后者是 10 passed。

## 三条判据

a. 先跑真的"关档夹具"（`test_no_proof_without_lean.py::lean_off` 当夹具用），再在它的
   收尾之后渲染 G 的提示词 ⇒ 五条开档锚点必须都在；
b. 反真空：共用助手 :func:`conftest.restore_lean_baseline` 必须在 monkeypatch 的 undo
   之前就把环境扳回基线 —— 摘掉那一句 `setenv("1")`，同一个读法必须当场红；
c. 扫全 `tests/`，三档写法一起量（凡"关档 + 渲染过提示词"都必须把读数收回基线）：
   ① 夹具里的 `delenv` / `setenv(假值)`；② 本地包装的实参绑定（`_lean_env(monkeypatch,
   False)` 里那句 `"1" if on else "0"`）；③ 直接赋值 `os.environ[SWITCH] = 假值`。
   收尾只认结构证据：调用共用助手、finally 里清缓存、或挂共用收尾装饰器（见
   :func:`_clean_by_tail`）。另有一条更窄的：凡 `delenv` 开关的夹具（哪怕它不渲染
   提示词）也必须调同一个助手 —— 助手的定义只许 `conftest.py` 一处；最后把这次真正
   漏掉的那条"不挂夹具的用例"单独钉住。
"""
from __future__ import annotations

import ast
import copy
import importlib
import sys
import warnings
from functools import lru_cache
from pathlib import Path

from agentflow import agent_prompts as AP
from agentflow import settings as SET

#: 真的"关档夹具"（a 要跑的就是它 —— 不在这里再抄一份夹具逻辑）。
from test_no_proof_without_lean import lean_off  # noqa: F401

#: 只在开档那一段才出现的五条锚点（第二处泄漏的机器读数就是这五条一起消失）。
#:
#: 2026-11-23（B2FIX-PROD）换掉后两条：「无依据的声称」/「自称有数值证据」2026-11-05
#: 那阵子在 G 的开档面里，但 2026-11-22「skills 正文随提示词渲染」之后，G 的手册正文
#: （`agent_skills._g_skills` 的「成稿-正文自己写」）两个档位都渲染；那两句是"证据
#: 通道纪律"（numeric 通道与 Lean 无关，关档照样成立），不是开档独有 ⇒ 关档下也出现，
#: 再拿它们当"开档锚点"会把一次正常的两档渲染误报成状态泄漏（2026-11-23 实测：
#: 关档下五条里恰好这两条在，a/b 两条判据红）。
#: 换上来的两句是关档会被 `agent_skills.NO_LEAN_SKILL_REPLACEMENTS` 第 ⑧/⑨ 条改写掉
#: 的 L 侧措辞（关档 0 次 / 开档 1-2 次，本文件两条判据两向钉住）：它们更窄 ——
#: 专盯"skills 正文这一层"的关档改写没生效，同时仍然被"缓存停在关档"这一种泄漏
#: 整组打掉（泄漏时五条一起缺席）。条数、双向强度与三条收尾判据都没放宽。
LEAN_ON_ANCHORS: tuple[str, ...] = (
    "numeric（数值证明",
    "formal（形式化）",
    "`lean_target` 必填",
    "L 的形式化产物只作「这一条命题的形式化已验证」的凭据",
    "L 的形式化（`formal` 位那一行）",
)

#: `tests/` 落点（扫描面的根）。
TESTS_DIR = Path(__file__).resolve().parent

#: 开关的环境变量名（取唯一来源，不在这里抄第二份字面量）。
SWITCH_ENV = SET.ENV_LEAN_ENABLED

#: 共用助手的名字（判据 c 与"只有一处定义"都按它找）。
HELPER = "restore_lean_baseline"

#: 彩排收尾装饰器的名字（定义只许 `rehearsal_contract.py` 一处；判据按名字认这一形态）。
RESET_DECORATOR = "resets_lean_readings"

#: 第二处泄漏真正漏掉的那条用例（不是夹具，c 的扫描面按定义扫不到它）。
UNREADABLE_CASE = ("test_lean_modes_matrix.py", "test_an_unreadable_switch_falls_back_to_off")

#: 本次修掉的那一批"关档下渲染过提示词、收尾不收回"的用例（扫描面的反真空锚点）。
KNOWN_OFF_RENDER_FIXED: tuple[tuple[str, str], ...] = (
    ("test_l_is_isolated_when_lean_is_off.py", "test_off_no_role_prompt_mentions_l"),
    ("test_l_is_isolated_when_lean_is_off.py", "test_off_l_has_no_prompt_of_its_own"),
    ("test_l_is_isolated_when_lean_is_off.py", "test_off_the_readouts_do_not_list_l"),
    ("test_l_is_isolated_when_lean_is_off.py", "test_off_the_whole_isolation_holds"),
    ("test_l_is_isolated_when_lean_is_off.py", "test_never_isolating_turns_criterion_one_red"),
    # 两条"同进程 关→开→再关"的用例：以前以"再关"收尾，缓存停在关档。
    ("test_l_is_isolated_when_lean_is_off.py", "test_the_same_process_follows_the_switch"),
    ("test_l_wiring_and_isolation_matrix.py", "test_e14_the_same_process_follows_off_on_off"),
    # 两条经 `_lean_env(monkeypatch, False)` 关档的用例：包装的实参代入后才是"关"。
    ("test_l_wiring_and_isolation_matrix.py", "test_e12_when_off_every_face_has_zero_l_and_zero_formal"),
    ("test_l_wiring_and_isolation_matrix.py", "test_e15_never_hiding_turns_e12_red"),
    ("test_l_collab_surface_is_exactly_this.py",
     "test_two_lean_off_hides_all_four_edges_and_the_role_itself"),
    # 三条直接 `os.environ[...] = ...` 关档的用例（第三档扫描面加进来之后才看见）。
    ("test_lean_switch_points_at_l.py", "test_off_leaves_no_trace_of_l"),
    ("test_lean_switch_points_at_l.py", "test_the_same_process_follows_the_switch"),
    ("test_lean_switch_points_at_l.py", "test_never_hiding_turns_the_zero_trace_criterion_red"),
)

#: "渲染过提示词层"的调用面：它们都会读 `agent_prompts` 的那几个 `lru_cache`。
#: 本地包装（`_prompt` / `_isolation_violations` …）由模块内的调用图传递解析，不在这里列。
RENDER_PRIMITIVES: frozenset[str] = frozenset({
    "system_prompt", "prompt_audit", "profiles_markdown",
    "toolchain_facts_text", "toolchain_formal_text",
    "cold_start_prompt", "index_block", "write_profiles",
})

#: "关掉"的假值写法（与 `settings._FALSE_WORDS` 同族；这里只认字面量）。
FALSE_WORDS: frozenset[str] = frozenset({"0", "false", "no", "off", "n", "f"})

#: 重载口（清 `agent_prompts` 那几个 `lru_cache` 的两个公开/本地写法）。
RELOADERS: frozenset[str] = frozenset({"reset_toolchain_readings", "_reload_switch"})

#: 自清落点的承重锚点（2026-12-11 起不再是"免检表"，也不再参与收尾判定）。
#:
#: 这些函数摘了开关、渲染过提示词，收尾既不调共用助手、也没挂共用装饰器，全靠自己
#: 写的那几句把读数收回去（finally 里的重载口，或写回真值之后再重载）。扫描面的
#: "收干净"只认结构证据（:func:`_clean_by_tail`），所以它们本来就判 clean，不需要
#: 豁免。旧表 `EXEMPT_TAIL_RESET` 的 11 行在这里；第 12 行 `_run` 是扩面之后按同一
#: 把尺扫出来的。这张表现有的唯一用途：给"这几句收尾真的承重"提供逐行锚点 ——
#: `test_fix27_gate_criteria.py` 把每一行自己的重载口摘掉，那一行必须从 clean 变红。
SELF_CLEAN_WITNESS: tuple[tuple[str, str], ...] = (
    ("test_b_e_f_text_contracts.py", "prompts"),
    ("test_b_four_duties_one_authority.py", "rendered"),
    ("test_e_dedup_exhaustion_and_code_hash.py", "_render"),
    ("test_g_bearing_judgement_is_the_writers.py", "_render_g"),
    ("test_g_h_prompt_text_single_source.py", "_render"),
    ("test_g_h_v_l_prompt_has_no_stale_design.py", "corpus"),
    ("test_g_h_v_l_prompt_has_no_stale_design.py",
     "test_the_g_no_lean_table_rewrites_every_left"),
    ("test_lean_file_is_taught_by_channel.py",
     "test_the_closed_tier_still_requires_lean_file_for_the_numeric_channel"),
    ("test_lean_switch.py", "test_a_corrupted_entry_in_the_rewrite_table_is_reported_by_name"),
    ("test_lean_switch.py", "test_the_no_lean_variant_rewrites_every_role_face"),
    ("test_lean_switch.py", "test_the_prompt_blocks_follow_the_switch"),
    ("test_rehearsal_cli_proof_main_chain.py", "_run"),
)


# --------------------------------------------------------------------------- 读法


def _g_text() -> str:
    """G 的可见面（与 `test_lean_file_is_taught_by_channel._prompt("G")` 同形）。"""
    from agentflow.tools import build_registry

    return AP.system_prompt("G", registry=build_registry().registry)


def _missing(text: str) -> list[str]:
    """这一段文本缺哪几条开档锚点（顺序按 :data:`LEAN_ON_ANCHORS`）。"""
    return [anchor for anchor in LEAN_ON_ANCHORS if anchor not in text]


def _enter_closed_tier(tmp_path: Path, monkeypatch) -> None:
    """关档夹具的开头（与 `test_no_proof_without_lean.py::lean_off` 逐句同形）。

    刻意不在这里调共用助手：这一句是"夹具在开头做的那几步"，收尾那一步由 a/b
    两条分别量（经过夹具、与不经过夹具各一次）。
    """
    empty = tmp_path / "settings.json"
    empty.write_text('{"toolchain": {"lean_enabled": false, "lean_bin": ""}}',
                     encoding="utf-8")
    monkeypatch.setenv(SET.ENV_SETTINGS, str(empty))
    monkeypatch.delenv(SWITCH_ENV, raising=False)
    monkeypatch.delenv("AGENTFLOW_LEAN_BIN", raising=False)
    importlib.reload(SET)


# --------------------------------------------------------------------------- a


def test_the_closed_fixture_primes_the_off_readings(lean_off) -> None:
    """a 的前半：先跑真的关档夹具，并在关档下把 G 渲染一次。

    为什么这里要 `importlib.reload(AP)`：全套判据跑在开档，模块缓存多半已经算过开档
    读数，而关档夹具只重载 settings。这一句与 `test_lean_modes_matrix._prompts()` 同形，
    也是"关档下渲染过一次"这个载体的最小复现 —— 少了它，下一条量到的可能是别的用例
    留下的开档读数，判据就成了"看谁先跑"。
    """
    assert bool(lean_off.lean_enabled()[0]) is False, "关档夹具没有真的把开关关掉"
    importlib.reload(AP)
    missing = _missing(_g_text())
    assert missing == list(LEAN_ON_ANCHORS), (
        f"关档那一档仍带着这些开档锚点：{missing} ⇒ 这一条判据没有落脚点")


def test_g_after_the_closed_fixture_speaks_lean_again() -> None:
    """a：上一条的夹具收尾之后，G 的五条开档锚点必须都在（修前这里红的正是这五条）。

    刻意不挂夹具：要量的就是"上一条收尾之后"的读数 —— 挂上它又会把关档重新装回来。
    """
    text = _g_text()
    missing = _missing(text)
    assert missing == [], (
        "关档夹具的收尾把关档读数漏到了下一条用例：G 缺 " + repr(missing))


# --------------------------------------------------------------------------- b


def test_the_helper_returns_to_the_baseline_before_the_undo(tmp_path, monkeypatch) -> None:
    """b（反真空）：助手必须在 monkeypatch 的 undo 之前就把环境扳回基线。

    这里刻意不经过夹具：`monkeypatch` 的 undo 在本用例收尾才跑，所以调用助手之后
    立刻渲染读到的就是助手自己设的那一档。把助手里那句 `setenv("1")` 摘掉 ⇒
    这一条立刻红（2026-11-05 实测：1 failed）。
    """
    _enter_closed_tier(tmp_path, monkeypatch)
    importlib.reload(AP)
    assert _missing(_g_text()) == list(LEAN_ON_ANCHORS), "关档这一档没有量到（b 没有落脚点）"

    from conftest import restore_lean_baseline

    restore_lean_baseline(monkeypatch)
    missing = _missing(_g_text())
    assert missing == [], (
        "助手调用之后（monkeypatch 还没 undo）读到的仍是关档那一份：缺 " + repr(missing))


# --------------------------------------------------------------------------- c


def _call_name(func: ast.AST) -> str:
    """一个调用点的名字（`f(...)` 取 `f`，`m.f(...)` 取 `f`）。"""
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return ""


def _names_the_switch(node: ast.AST) -> bool:
    """这个实参是不是 Lean 开关的环境变量名（字面量或 `SET.ENV_LEAN_ENABLED`）。"""
    if isinstance(node, ast.Constant) and node.value == SWITCH_ENV:
        return True
    return isinstance(node, ast.Attribute) and node.attr == "ENV_LEAN_ENABLED"


def _is_os_environ(node: ast.AST) -> bool:
    """这个表达式是不是 `os.environ`（直接赋值那一档的落点）。"""
    return (isinstance(node, ast.Attribute) and node.attr == "environ"
            and isinstance(node.value, ast.Name) and node.value.id == "os")


def _literal_value(node: ast.AST, bindings: dict[str, object]):
    """一个字面量实参在 `bindings` 下的取值（`"1" if on else "0"` 这种写法也解）。

    2026-12-11 扩面：除了常量 / 条件表达式 / 形参名，也解 `str(...)` / `bool(...)` /
    `int(...)` / `not ...` / `a or b` / `a and b`。彩排助手写的是
    `setenv(SWITCH, str(lean))` —— 不解 `str(lean)`，就算把 `lean="0"` 绑进形参，
    开关那一格仍是"没有字面量"，扩面等于没扩。
    """
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.IfExp):
        test = node.test
        if isinstance(test, ast.Name) and test.id in bindings:
            return _literal_value(node.body if bindings[test.id] else node.orelse, bindings)
        return None
    if isinstance(node, ast.Name) and node.id in bindings:
        return bindings[node.id]
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        value = _literal_value(node.operand, bindings)
        return None if value is None else (not value)
    if isinstance(node, ast.BoolOp):
        values = [_literal_value(one, bindings) for one in node.values]
        if any(value is None for value in values):
            return None
        if isinstance(node.op, ast.Or):
            return next((value for value in values if value), values[-1])
        if isinstance(node.op, ast.And):
            return next((value for value in values if not value), values[-1])
        return None
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) \
            and len(node.args) == 1 and not node.keywords:
        value = _literal_value(node.args[0], bindings)
        if value is None:
            return None
        if node.func.id == "str":
            return str(value)
        if node.func.id == "bool":
            return bool(value)
        if node.func.id == "int":
            try:
                return int(value)
            except (TypeError, ValueError):
                return None
    return None


def _module_name(file_name: str) -> str:
    """测试文件名 → 模块名（`test_x.py` → `test_x`）。"""
    return file_name[:-3] if file_name.endswith(".py") else file_name


class _ScanIndex:
    """测试目录里"函数真身 + 导入别名"的索引（只读语法树，不执行被测文件）。

    2026-12-11 扩面：旧扫描面按模块内调用图找落点，`from test_x import _run` /
    `import test_x as CHAIN` 这类跨模块助手在局部图里只是一个"叫不出真身的名字"。
    这里把导入别名解析回模块 + 函数名，跨模块与模块内走同一个 `resolve`。
    """

    def __init__(self, trees) -> None:
        self.trees = tuple(trees)
        self.defs: dict[str, dict[str, ast.AST]] = {}
        self.imports: dict[str, dict[str, tuple[str, str | None]]] = {}
        self.product: dict[str, dict[str, str]] = {}
        for file_name, tree in self.trees:
            module = _module_name(file_name)
            self.defs[module] = {
                node.name: node for node in tree.body
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
            imported: dict[str, tuple[str, str | None]] = {}
            product: dict[str, str] = {}
            for node in tree.body:
                if isinstance(node, ast.ImportFrom) and node.module and not node.level:
                    target = node.module.split(".")[-1]
                    for alias in node.names:
                        local = alias.asname or alias.name
                        imported[local] = (target, alias.name)
                        if node.module.startswith("agentflow"):
                            product[local] = f"{node.module}.{alias.name}"
                elif isinstance(node, ast.Import):
                    for alias in node.names:
                        local = alias.asname or alias.name.split(".")[0]
                        imported[local] = (alias.name.split(".")[0], None)
                        if alias.name.startswith("agentflow"):
                            product[local] = alias.name
            self.imports[module] = imported
            self.product[module] = product

    def resolve(self, module: str, func: ast.AST) -> list[tuple[str, str]]:
        """一个调用点解析到的函数真身（跨模块；模块内也算）。

        返回 `(模块名, 函数名)` 列表。解析不到返回空表 —— 调用方要把它当成
        "没认出来"，不许当成"不会关档"。
        """
        if isinstance(func, ast.Name):
            name = func.id
            if name in self.defs.get(module, {}):
                return [(module, name)]
            imported = self.imports.get(module, {}).get(name)
            if imported and imported[1]:
                return [(imported[0], imported[1])]
        elif isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
            imported = self.imports.get(module, {}).get(func.value.id)
            if imported and imported[1] is None:
                return [(imported[0], func.attr)]
        return []

    def product_callee(self, module: str, func: ast.AST) -> str:
        """这个调用点是不是产品模块里的入口（`cli.main` / `agent_loop.run_role`）。"""
        product = self.product.get(module, {})
        if isinstance(func, ast.Name) and func.id in product:
            return product[func.id]
        if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) \
                and func.value.id in product:
            return f"{product[func.value.id]}.{func.attr}"
        return ""


def _param_names(fn: ast.AST) -> list[str]:
    """一个函数的形参名（位置参数 + 仅位置参数；`**kwargs` 不参与绑定）。"""
    args = getattr(fn, "args", None)
    if args is None:
        return []
    return [one.arg for one in list(getattr(args, "posonlyargs", [])) + list(args.args)]


def _default_bindings(fn: ast.AST) -> dict[str, object]:
    """一个函数自己的缺省实参（`lean: str = "0"` 这种"缺省就是关"的形态）。

    只认能解成字面量的缺省；解不出来的不绑（不猜）。
    """
    args = getattr(fn, "args", None)
    out: dict[str, object] = {}
    if args is None:
        return out
    positional = list(getattr(args, "posonlyargs", [])) + list(args.args)
    for param, default in zip(positional[len(positional) - len(args.defaults):],
                              args.defaults):
        value = _literal_value(default, {})
        if value is not None:
            out[param.arg] = value
    for param, default in zip(args.kwonlyargs, args.kw_defaults):
        if default is None:
            continue
        value = _literal_value(default, {})
        if value is not None:
            out[param.arg] = value
    return out


def _bind_call(target: ast.AST, call: ast.Call,
               bindings: dict[str, object]) -> dict[str, object]:
    """把一个调用点的实参代进被调函数的形参。

    2026-12-11 扩面：位置实参与关键字实参都绑。`lean="0"` / `lean=False` /
    `lean_enabled=False` 都在这里变成 `{"lean": "0"}` 一类的绑定；只绑位置参数
    就看不见彩排 `_run(..., lean="0")` 这一形态。
    """
    inner: dict[str, object] = {}
    for param, arg in zip(_param_names(target), call.args):
        if isinstance(arg, ast.Starred):
            break
        value = _literal_value(arg, bindings)
        if value is not None:
            inner[param] = value
    for keyword in call.keywords:
        if not keyword.arg:
            continue
        value = _literal_value(keyword.value, bindings)
        if value is not None:
            inner[keyword.arg] = value
    return inner


def _is_off_value(value: object) -> bool:
    """这个取值在 Lean 开关上是"关"吗（与 `settings._FALSE_WORDS` 同一族）。"""
    if value is None:
        return False
    if isinstance(value, bool):
        return not value
    return str(value).strip().lower() in FALSE_WORDS


def _switch_write_is_off(sub: ast.AST, bindings: dict[str, object]) -> bool:
    """这一句是不是把开关写成/摘成"关"（直接赋值、`delenv`、`setenv(假值)`）。"""
    if isinstance(sub, ast.Assign) and len(sub.targets) == 1:
        target = sub.targets[0]
        if isinstance(target, ast.Subscript) and _is_os_environ(target.value) \
                and _names_the_switch(target.slice):
            return _is_off_value(_literal_value(sub.value, bindings))
        return False
    if not isinstance(sub, ast.Call):
        return False
    callee = _call_name(sub.func)
    if callee not in ("delenv", "setenv"):
        return False
    key = sub.args[0] if sub.args else None
    value = sub.args[1] if len(sub.args) >= 2 else None
    for keyword in sub.keywords:
        if keyword.arg == "key":
            key = keyword.value
        elif keyword.arg in ("value", "val"):
            value = keyword.value
    if key is None or not _names_the_switch(key):
        return False
    if callee == "delenv":
        return True
    return _is_off_value(_literal_value(value, bindings))


def _switch_off_chains(node: ast.AST, module: str, index: _ScanIndex,
                       bindings: dict[str, object] | None = None,
                       seen: set[tuple] | None = None,
                       path: tuple[tuple[str, str], ...] = (), *,
                       follow_unbound: bool = True
                       ) -> list[tuple[tuple[str, str], ...]]:
    """这一层在 `bindings` 下会不会把开关关掉；返回"从本层到真正写开关那一层"的链。

    链上的每一格都是 `(模块名, 函数名)`。收尾判定沿链看：链上只要有一格能自证
    收干净（调共用助手，或 finally 里清缓存），这条链就不算泄漏。这样"调用方把
    `lean="0"` 喂给另一个模块的助手"与"助手自己缺省就是关"走同一条读法。

    `follow_unbound=False` 保留旧语义：递归进被调函数时，只有调用点真的把一个
    字面量实参喂给了那个函数的形参才继续往下看；"无参调用一个关档助手"不算
    这一层关的（助手自己会被当成一个独立的落点扫到）。
    """
    bindings = {} if bindings is None else bindings
    seen = set() if seen is None else seen
    key = (module, str(getattr(node, "name", "")))
    path = path + (key,)
    out: list[tuple[tuple[str, str], ...]] = []
    for sub in ast.walk(node):
        if _switch_write_is_off(sub, bindings):
            out.append(path)
            continue
        if not isinstance(sub, ast.Call):
            continue
        for target_key in index.resolve(module, sub.func):
            target = index.defs.get(target_key[0], {}).get(target_key[1])
            if target is None:
                continue
            inner = _bind_call(target, sub, bindings)
            if not inner and not follow_unbound:
                continue
            mark = (target_key, tuple(sorted((k, repr(v)) for k, v in inner.items())))
            if mark in seen:
                continue
            seen.add(mark)
            out += _switch_off_chains(target, target_key[0], index, inner, seen, path,
                                      follow_unbound=follow_unbound)
    return out


def _turns_switch_off(node: ast.AST, module: str, index: _ScanIndex,
                      bindings: dict[str, object] | None = None,
                      seen: set[tuple] | None = None, *,
                      follow_unbound: bool = True) -> bool:
    """这一层会不会把开关关掉（`:func:`_switch_off_chains` 的布尔读法）。"""
    return bool(_switch_off_chains(node, module, index, bindings, seen, (),
                                   follow_unbound=follow_unbound))


def _call_graph(index: _ScanIndex) -> dict[tuple[str, str], list[ast.Call]]:
    """全测试目录的调用图（每个顶层函数 → 它自己的调用点）。"""
    graph: dict[tuple[str, str], list[ast.Call]] = {}
    for module, defs in index.defs.items():
        for name, node in defs.items():
            graph[(module, name)] = [
                sub for sub in ast.walk(node) if isinstance(sub, ast.Call)]
    return graph


#: 产品侧的"渲染入口"：它们内部会读 `agent_prompts` 的那几个 `lru_cache`。
#: 只认模块全名，不按裸名字（`main` / `run_role` 这类名字在别处也有）。
PRODUCT_RENDER_CALLS: frozenset[str] = frozenset({
    "agentflow.cli.main",
    "agentflow.agent_loop.run_role",
})


def _renders_prompts(key: tuple[str, str], index: _ScanIndex,
                     graph: dict[tuple[str, str], list[ast.Call]],
                     seen: set[tuple[str, str]] | None = None) -> bool:
    """这个函数（顺着跨模块调用图）会不会读到提示词层。

    本地包装也要算：`_prompt` / `_l_prompt_problem` / `_isolation_violations` 这些
    函数自己就是"渲染一次提示词"的载体（它们最后都落到 `system_prompt` /
    `profiles_markdown` 上），只按名字里有没有 `prompt` 判会漏掉后两者。

    2026-12-11 扩面：跨模块助手要沿导入别名走到真身；产品入口（`cli.main` /
    `agent_loop.run_role`）也在入口内渲染，按模块全名认。彩排 `_run` 就是
    "在另一个测试模块里、经 `cli.main` 渲染"的那一形态。
    """
    seen = set() if seen is None else seen
    if key in seen:
        return False
    seen.add(key)
    calls = graph.get(key, [])
    for call in calls:
        if _call_name(call.func) in RENDER_PRIMITIVES:
            return True
        if index.product_callee(key[0], call.func) in PRODUCT_RENDER_CALLS:
            return True
    for call in calls:
        for target in index.resolve(key[0], call.func):
            if target[1] in index.defs.get(target[0], {}) \
                    and _renders_prompts(target, index, graph, seen):
                return True
    return False


def _callsite_bindings(index: _ScanIndex) -> dict[tuple[str, str], list[dict[str, object]]]:
    """每个函数从直接调用点拿到的字面量实参（位置 + 关键字）。

    2026-12-11 扩面：一个助手自己的缺省可能是"开"，但某个调用点显式传
    `lean="0"` / `lean=False` / `lean_enabled=False` —— 那一档也是"会以关档渲染"。
    只按函数自己的缺省判，就会把这种"调用方才决定档位"的助手漏掉。
    """
    out: dict[tuple[str, str], list[dict[str, object]]] = {}
    for module, defs in index.defs.items():
        for node in defs.values():
            base = _default_bindings(node)
            for call in (sub for sub in ast.walk(node) if isinstance(sub, ast.Call)):
                for target_key in index.resolve(module, call.func):
                    target = index.defs.get(target_key[0], {}).get(target_key[1])
                    if target is None:
                        continue
                    inner = _bind_call(target, call, base)
                    if inner:
                        out.setdefault(target_key, []).append(inner)
    return out


def _guarded_by_shared_reset(node: ast.AST) -> bool:
    """这个函数有没有挂"收尾清读数缓存"的共用装饰器。

    2026-12-11：彩排 10 个 `_run` 共用 `rehearsal_contract.resets_lean_readings`。
    这是机制，不是白名单：装饰器的定义只有一处，判据另一条断言逐字核它的
    `try/finally` 里有重载口；谁把装饰器摘掉，这里立刻看不见它。
    """
    for dec in getattr(node, "decorator_list", []):
        target = dec.func if isinstance(dec, ast.Call) else dec
        if isinstance(target, ast.Attribute) and target.attr == RESET_DECORATOR:
            return True
        if isinstance(target, ast.Name) and target.id == RESET_DECORATOR:
            return True
    return False


def _clean_by_tail(node: ast.AST) -> bool:
    """这一层自己有没有把读数收回去（调用共用助手 / finally 里清缓存）。

    只认结构证据：调了 `restore_lean_baseline`，`_ends_clean_by_itself`
    认的那两种收尾，或挂了共用收尾装饰器。名单表不参与这里 —— 名单只给
    "承重性"提供锚点（见 :data:`SELF_CLEAN_WITNESS`），不是"免检"。
    """
    calls = {_call_name(sub.func) for sub in ast.walk(node)
             if isinstance(sub, ast.Call)}
    return (HELPER in calls or _guarded_by_shared_reset(node)
            or _ends_clean_by_itself(node))


def _chain_state(chain: tuple[tuple[str, str], ...], index: _ScanIndex) -> str:
    """这条关档链的收尾三态：`clean` / `leak` / `unknown`。

    - `clean`：链上有一格能自证收干净（收尾发生在链尾的助手最自然；调用方在
      助手返回之后补一次清缓存也算）；
    - `leak`：链上所有函数都读得到，没有任何一格自证收干净；
    - `unknown`：链上有一格读不到真身（解析不到）—— 没查成，不许折成 clean。
      静态层面只认结构证据，不猜执行顺序（旧扫描面同一条口径）。
    """
    unknown = False
    for module, name in chain:
        node = index.defs.get(module, {}).get(name)
        if node is None:
            unknown = True
            continue
        if _clean_by_tail(node):
            return "clean"
    return "unknown" if unknown else "leak"


def _site_readings(trees=None) -> list[tuple[str, str, bool, int, str, list]]:
    """扫描面的完整读数：`(文件, 函数名, 收干净了?, 行号, 三态, 关档链)`。

    三态（2026-12-11 扩面）：

    - `clean`：链上有一格能自证收干净（共用助手 / finally 清缓存 / 共用收尾装饰器）
      —— 合法用法，要求"进了/出了都还原"：进来时显式钉档，出去时把开关与读数
      一起还原；
    - `leak`：链上所有函数都读得到，没有任何一格自证收干净 —— 红；
    - `unknown`：链上有一格读不到真身 —— 没查成，与 `leak` 一样进 `missing`
      （三态纪律：没查成不许折成"查过了没问题"）；
    - 还有一档不在 `readings` 里：旧扫描面结构上看不见的形态（跨模块助手 +
      关键字实参）连链都建不起来，于是它连 `unknown` 都不是 —— 那是最危险的
      假绿，用本文件的两条承重判据单独钉住。

    旧扫描面按模块内调用图找落点，看不见"跨测试模块的助手 + 关键字实参
    `lean="0"`"：调用方模块里 `_run` 只是一个裸名字，局部图解析不到真身；就算
    助手在本模块，`lean="0"` 也只在关键字里，旧的实参绑定只看位置参数。2026-12-11
    的扩面把这两处一起补上：`_ScanIndex.resolve` 走导入别名，`_bind_call` 绑关键字。
    """
    trees = _parsed_trees() if trees is None else tuple(trees)
    index = _ScanIndex(trees)
    graph = _call_graph(index)
    callsites = _callsite_bindings(index)
    out: list[tuple[str, str, bool, int, str, list]] = []
    for file_name, tree in trees:
        if not file_name.startswith("test_"):
            continue
        module = _module_name(file_name)
        for node in tree.body:
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            key = (module, node.name)
            chains: list[tuple[tuple[str, str], ...]] = []
            for bindings in [_default_bindings(node)] + callsites.get(key, []):
                chains += _switch_off_chains(node, module, index, bindings)
            if not chains or not _renders_prompts(key, index, graph):
                continue
            chain_states = [_chain_state(chain, index) for chain in chains]
            clean = all(state == "clean" for state in chain_states)
            if clean:
                state = "clean"
            elif "unknown" in chain_states:
                state = "unknown"
            else:
                state = "leak"
            out.append((file_name, node.name, clean, node.lineno, state, chains))
    return out


def _off_tier_render_sites(trees=None) -> list[tuple[str, str, bool, int]]:
    """摘开关 + 渲染过提示词层：`(文件, 函数名, 收干净了?, 行号)`。

    ## 收尾怎么判（2026-12-11 扩面之后）

    旧写法是"这一层调了共用助手，或它在 `EXEMPT_TAIL_RESET` 里"；委派层再按
    模块内调用图做一次不动点。扩面之后，"这一层关的"可能发生在另一个测试
    模块的助手里，所以收尾沿 :func:`_switch_off_chains` 返回的链看：

    - 直接层：这一层自己写开关 ⇒ 链尾是它自己，必须自己收；
    - 委派层：这一层只是把 `lean="0"` 关键字喂给助手 ⇒ 链尾是助手，助手收了，
      这一层也算收干净；助手没收，这一层照旧红。

    这与旧的"直接层/委派层"是同一件事，只是调用图从"模块内"扩到了"测试目录的
    导入面"。收尾判定只认结构证据（:func:`_clean_by_tail`）：名单表
    （旧 `EXEMPT_TAIL_RESET`）不再参与"收干净"的判定 —— 表里每一行都靠
    `_ends_clean_by_itself` 自证，而那个谓词本来就是结构证据之一，所以表行全是
    死行（2026-12-11 实测：表清空后 `missing` 仍为 []）。现名
    :data:`SELF_CLEAN_WITNESS`，只给承重判据当锚点。
    """
    return [(file_name, name, clean, line)
            for file_name, name, clean, line, _state, _chains in _site_readings(trees)]


def _ends_clean_by_itself(fn: ast.AST) -> bool:
    """这个函数自己把读数收回去了吗（自清落点的结构判据，两档都认）。

    ① `try/finally` 的 finally 里调了重载口；
    ② 它把开关写回真值，并在那之后调过重载口（`test_the_prompt_blocks_follow_the_switch`
       就是"最后两句把 1 写回去再清缓存"那种写法）。

    只认这两档，是因为它们与共用助手等价：缓存被清掉之后，下一次读发生在
    monkeypatch 的 undo 之后（环境已是基线），算出来的一定是基线那一档。
    """
    for sub in ast.walk(fn):
        if not isinstance(sub, ast.Try):
            continue
        tail = [n for stmt in sub.finalbody for n in ast.walk(stmt)]
        if any(isinstance(n, ast.Call) and _call_name(n.func) in RELOADERS for n in tail):
            return True
    set_true: list[int] = []
    reset_lines: list[int] = []
    for sub in ast.walk(fn):
        if not isinstance(sub, ast.Call):
            continue
        callee = _call_name(sub.func)
        if callee == "setenv" and len(sub.args) >= 2 and _names_the_switch(sub.args[0]):
            value = sub.args[1]
            if isinstance(value, ast.Constant) \
                    and str(value.value).strip().lower() not in FALSE_WORDS:
                set_true.append(sub.lineno)
        if callee in RELOADERS:
            reset_lines.append(sub.lineno)
    return any(line < reset for line in set_true for reset in reset_lines)


def _is_fixture(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    """这个函数有没有挂 `@pytest.fixture`（含带参写法）。"""
    for dec in node.decorator_list:
        target = dec.func if isinstance(dec, ast.Call) else dec
        if isinstance(target, ast.Attribute) and target.attr == "fixture":
            return True
        if isinstance(target, ast.Name) and target.id == "fixture":
            return True
    return False


@lru_cache(maxsize=1)
def _parsed_trees() -> tuple[tuple[str, ast.Module], ...]:
    """`tests/*.py` 全部解析一次（只读；扫描面是整份测试目录，解析结果按会话缓存）。

    解析别人的文件会把它 docstring 里那些"无效转义"的编译期告警带进本文件的告警面；
    本判据只读语法树、从不执行那些文件，所以那一档告警在这里就地关掉（它们不是
    这条判据的读数，也不该在报告里冒充它）。
    """
    out: list[tuple[str, ast.Module]] = []
    for path in sorted(TESTS_DIR.glob("*.py")):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            warnings.simplefilter("ignore", DeprecationWarning)
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        out.append((path.name, tree))
    return tuple(out)


def _parse_test_files() -> list[tuple[str, ast.Module]]:
    """只看 `test_*.py`（判据面；`conftest.py` 用 `_functions_defining` 的读数单独看）。"""
    return [(name, tree) for name, tree in _parsed_trees() if name.startswith("test_")]


def _sites_that_remove_the_switch() -> list[tuple[str, str, bool, bool, int]]:
    """扫到的全部"摘开关"函数：`(文件, 函数名, 是夹具?, 收尾调了助手?, 行号)`。

    只看模块顶层的函数定义（夹具与用例都在那一层）：嵌在函数里的局部定义不是
    夹具面，把它算进来会把"别人的局部状态"记成"这里漏了"。
    """
    out: list[tuple[str, str, bool, bool, int]] = []
    for name, tree in _parse_test_files():
        for node in tree.body:
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            removes = False
            restores = False
            for sub in ast.walk(node):
                if not isinstance(sub, ast.Call):
                    continue
                if _call_name(sub.func) == "delenv":
                    key = sub.args[0] if sub.args else None
                    for keyword in sub.keywords:
                        if keyword.arg == "key":
                            key = keyword.value
                    if key is not None and _names_the_switch(key):
                        removes = True
                if _call_name(sub.func) == HELPER:
                    restores = True
            if removes:
                out.append((name, node.name, _is_fixture(node), restores, node.lineno))
    return out


def _functions_defining(name: str) -> list[str]:
    """哪些文件在模块顶层定义了同名函数（"只有一处定义"的机器读数）。"""
    found: list[str] = []
    for file_name, tree in _parsed_trees():
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
                found.append(file_name)
    return found


def _function_node(file_name: str, func_name: str):
    """按文件名 + 函数名取一个顶层函数节点（找不到 ⇒ None）。

    2026-12-11：扫描面扩到 `rehearsal_contract.py` 这类测试助手模块，所以这里
    读全 `_parsed_trees()`（不只 `test_*.py`）。
    """
    for name, tree in _parsed_trees():
        if name != file_name:
            continue
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                    and node.name == func_name:
                return node
    return None


def _drop_tail_reset_statements(stmts: list[ast.stmt]) -> list[ast.stmt]:
    """把一段语句表里的"重载口"表达式语句摘掉（递归进分支与 try）。

    只给承重判据用：在 deepcopy 出来的语法树上做实验，不执行、不写盘。
    """
    out: list[ast.stmt] = []
    for stmt in stmts:
        if (isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call)
                and _call_name(stmt.value.func) in RELOADERS):
            continue
        for field in ("body", "orelse", "finalbody"):
            inner = getattr(stmt, field, None)
            if isinstance(inner, list) and inner and isinstance(inner[0], ast.stmt):
                setattr(stmt, field, _drop_tail_reset_statements(inner))
        if isinstance(stmt, ast.Try):
            for handler in stmt.handlers:
                handler.body = _drop_tail_reset_statements(handler.body)
        out.append(stmt)
    return out or [ast.Pass()]


def _trees_without_cleanup(file_name: str, func: str | None = None):
    """真实测试目录的一份副本：`func` 里的重载口语句被摘掉（`None` = 不摘）。

    只读真实源码（deepcopy 语法树），不执行、不写盘。给"这一句收尾承重吗"的判据
    用：把某一行自己的重载口摘掉再喂给 :func:`_site_readings`，它必须从 clean
    变红；`func=None` 是同一读法的正控。只带一份模块的语法树就够 —— 这些落点
    自己写开关，链尾是它自己；调用方也在同一份测试文件里。
    """
    trees = dict(_parsed_trees())
    if file_name not in trees:
        raise KeyError(f"扫描面没有这份文件：{file_name}")
    tree = copy.deepcopy(trees[file_name])
    if func is not None:
        node = next((one for one in tree.body
                     if isinstance(one, (ast.FunctionDef, ast.AsyncFunctionDef))
                     and one.name == func), None)
        if node is None:
            raise KeyError(f"{file_name} 里没有顶层函数 {func}")
        node.body = _drop_tail_reset_statements(node.body)
    return ((file_name, tree),)


def _self_clean_sites(sites=None) -> tuple[tuple[str, str], ...]:
    """收尾只靠自己那几句的落点（没调共用助手、没挂共用装饰器，且能自证）。

    这是 :data:`SELF_CLEAN_WITNESS` 的机器读数：表里的行必须与这里逐条相同 ——
    表多一行（不再是自清落点）或少一行（新长出一个自清落点没登记）都要红，
    否则"逐行摘掉必须变红"的承重判据可以靠从表里删行绕过。
    """
    rows = _site_readings() if sites is None else sites
    out: list[tuple[str, str]] = []
    for file_name, func, _restored, _line, _state, _chains in rows:
        node = _function_node(file_name, func)
        if node is None or not _ends_clean_by_itself(node):
            continue
        calls = {_call_name(sub.func) for sub in ast.walk(node)
                 if isinstance(sub, ast.Call)}
        if HELPER in calls or _guarded_by_shared_reset(node):
            continue
        out.append((file_name, func))
    return tuple(sorted(out))


def test_every_fixture_that_removes_the_switch_restores_the_baseline() -> None:
    """c：凡摘掉 `AGENTFLOW_LEAN_ENABLED` 的夹具，收尾必须调用同一个助手。

    扫描面刻意是全 `tests/` 而不是这两个文件：这条判据上一次漏掉的正是一种"第三处"
    —— 同一份文件里还有一条用例不挂夹具、自己重载提示词层，收尾什么都不做
    （见下一条判据）。扫描自己也要能自证不空转：至少两条夹具、且这两个文件都在名单里。
    """
    sites = _sites_that_remove_the_switch()
    fixtures = [one for one in sites if one[2]]
    assert len(fixtures) >= 2, f"扫描没读到夹具（不空转的底线）：{sites}"
    files = {one[0] for one in fixtures}
    assert {"test_no_proof_without_lean.py", "test_lean_modes_matrix.py"} <= files, files
    missing = [(name, func, line) for name, func, _fx, restores, line in fixtures
               if not restores]
    assert missing == [], f"这些夹具摘了开关却没有把基线收回来：{missing}"

    defined_in = _functions_defining(HELPER)
    assert defined_in == ["conftest.py"], (
        f"共用助手只许有 {HELPER} 一处定义（conftest.py），实际：{defined_in} —— "
        "两处定义就是两份'各自的修法'")


def test_every_off_tier_render_restores_the_baseline() -> None:
    """c（扩面）：摘了开关又渲染过提示词的函数，收尾必须回到基线。

    为什么扩这一面：泄漏的载体是"关档下渲染过一次"，光看夹具抓不到那些不挂夹具、
    自己在用例里关档渲染的写法 —— 2026-11-05 按 node-id 抽跑时 G 缺五条锚点，
    漏的就是 `test_l_is_isolated_when_lean_is_off.py` 里那 5 条（见
    :data:`KNOWN_OFF_RENDER_FIXED`）。

    三档写法一起量（见 :func:`_turns_switch_off`）：`monkeypatch.delenv/setenv`、
    本地包装的实参绑定、直接赋值 `os.environ[SWITCH] = 假值`。第三档是 2026-11-05
    补进来的：先做过全树普查（当时没有"关档 + 渲染 + 不收回"的对象），加它是防将来
    有人用这种写法泄漏而判据看不见；加进来之后按同一把尺子又看见 5 处 —— 3 条用例
    收尾改调助手，2 处（一个 module 夹具 + 一条用例）本来就在 finally 里按原值放回
    环境并重载。

    2026-12-11 扩面之后，收尾判定只认结构证据（:func:`_clean_by_tail`：调共用助手 /
    finally 清缓存 / 挂共用收尾装饰器），旧 `EXEMPT_TAIL_RESET` 整张失效：表里每一行
    的自证断言（:func:`_ends_clean_by_itself`）本身就是结构证据之一 ⇒ 每一行都自动
    clean，"摘掉表行 ⇒ 红"不再成立（实测：表清空后 `missing` 仍为 []）。表已撤销；
    :data:`SELF_CLEAN_WITNESS` 只留"哪些落点靠自己那几句收尾"的名单，承重性由
    `test_fix27_gate_criteria.py` 的 b 组逐行真跑（摘掉重载口 ⇒ 该行必须红）。
    """
    sites = _off_tier_render_sites()
    found = {(file_name, func) for file_name, func, _restored, _line in sites}
    assert set(KNOWN_OFF_RENDER_FIXED) <= found, (
        "扫描面没读到已知的那批关档渲染函数（扩面判据没有落脚点）："
        f"{sorted(found)}")
    assert not (set(KNOWN_OFF_RENDER_FIXED) & set(SELF_CLEAN_WITNESS)), (
        "本次修掉的那批（走共用收尾）不许再算自清锚点"
        "（那会把共用收尾的证据挪到另一条判据下面）")

    missing = [(file_name, func, line) for file_name, func, restored, line in sites
               if not restored]
    assert missing == [], (
        "这些函数摘了开关、渲染过提示词，却没有把基线收回来"
        f"（收尾调用 {HELPER}）：{missing}")


def test_the_shared_reset_decorator_is_defined_once_and_clears_the_cache() -> None:
    """收尾装饰器只许一处定义，且它自己真的在 `finally` 里清缓存。

    2026-12-11 扩面把彩排 10 个 `_run` 拖进扫描面之后，修法不是给它们逐个加
    白名单，而是共用一个"出去时清读数"的装饰器（`rehearsal_contract.py`）。
    这条判据钉两件事：定义只有一处；那一处的 `finally` 里调的是重载口（不是
    一句注释、也不是只还原环境变量）。
    """
    defined = _functions_defining(RESET_DECORATOR)
    assert defined == ["rehearsal_contract.py"], (
        f"收尾装饰器只许在 rehearsal_contract.py 定义一处，实际：{defined}")
    node = _function_node("rehearsal_contract.py", RESET_DECORATOR)
    assert node is not None, "收尾装饰器找不到落脚点"
    assert _ends_clean_by_itself(node), (
        "收尾装饰器自己没有在 finally 里清缓存 —— 它和被装饰的 `_run` 是同一种写法")
    # 反真空：装饰器不是"名字对了就算"，被装饰的彩排助手必须真的在扫描面里被认出来。
    decorated = [name for name, tree in _parse_test_files()
                 for one in tree.body
                 if isinstance(one, (ast.FunctionDef, ast.AsyncFunctionDef))
                 and _guarded_by_shared_reset(one)]
    assert len(decorated) >= 10, f"挂收尾装饰器的彩排助手只有 {len(decorated)} 个"


#: 合成夹具（只给 AST，不 import、不执行）：跨模块助手 + 关键字 `lean="0"`。
#: 助手自己的缺省是"开"，只有调用方那一句关键字把它打到关档 —— 这正是旧扫描面
#: 两处都看不见的形态（跨模块 + 关键字）。
_LEAKY_HELPER = '''
from agentflow import agent_prompts as AP


def render_from_the_caller(monkeypatch, *, lean="1"):
    monkeypatch.setenv("AGENTFLOW_LEAN_ENABLED", str(lean))
    AP.reset_toolchain_readings()
    return AP.system_prompt("G")
'''

#: 合法的同一形态：进来时显式钉档，出去时按原值放回环境变量并清缓存。
_LEGAL_HELPER = '''
import os

from agentflow import agent_prompts as AP


def render_from_the_caller(monkeypatch, *, lean="1"):
    before = os.environ.get("AGENTFLOW_LEAN_ENABLED")
    monkeypatch.setenv("AGENTFLOW_LEAN_ENABLED", str(lean))
    AP.reset_toolchain_readings()
    try:
        return AP.system_prompt("G")
    finally:
        if before is None:
            os.environ.pop("AGENTFLOW_LEAN_ENABLED", None)
        else:
            os.environ["AGENTFLOW_LEAN_ENABLED"] = before
        AP.reset_toolchain_readings()
'''

_CALLER = '''
from {helper} import render_from_the_caller


def test_the_helper_renders_in_the_caller_suite(monkeypatch):
    return render_from_the_caller(monkeypatch, lean="0")
'''


def _synthetic_trees(helper_source: str):
    """两个合成测试模块：助手模块 + 调用方模块（跨模块导入、关键字实参）。"""
    return (
        ("test_scan_fixture_helper.py", ast.parse(helper_source)),
        ("test_scan_fixture_caller.py", ast.parse(
            _CALLER.format(helper="test_scan_fixture_helper"))),
    )


def _missing_from(sites) -> list[tuple[str, str, int]]:
    return [(file_name, func, line) for file_name, func, restored, line in sites
            if not restored]


def test_the_expanded_scan_turns_red_on_a_cross_module_keyword_off() -> None:
    """判据①（正控）：跨模块助手 + 关键字 `lean="0"` + 收尾不还原缓存 ⇒ 必须红。

    助手缺省是"开"，调用方那一句 `lean="0"` 才把它打到关档；旧扫描面在调用方
    模块里解析不到 `render_from_the_caller` 的真身，就算解析到了也只绑位置实参
    ⇒ 这一条会被读成"没有关档渲染"。扩面之后它必须进 `missing`（判据红）。
    """
    sites = _off_tier_render_sites(_synthetic_trees(_LEAKY_HELPER))
    missing = _missing_from(sites)
    assert missing, "扩面后的判据没有在『跨模块 + 关键字 lean=0』的夹具上报红"
    pairs = {(file_name, func) for file_name, func, _line in missing}
    assert ("test_scan_fixture_helper.py", "render_from_the_caller") in pairs, (
        "跨模块助手的真身没有被认成落点：" + repr(missing))
    assert ("test_scan_fixture_caller.py", "test_the_helper_renders_in_the_caller_suite") \
        in pairs, "调用方的关键字实参没有被绑进助手的形参：" + repr(missing)


def test_a_cross_module_helper_that_restores_both_sides_stays_green() -> None:
    """判据②（反真空）：进来钉档、出去还原环境与缓存 ⇒ 同一形态必须绿。

    "出去了也还原"是字面要求：finally 里把环境变量按进来那一档放回，再清缓存；
    不是只看它有没有调一个叫 `lean` 的助手。把这一条误报成泄漏，等于把合法用法
    逼进白名单 —— 那正是这次扩面要避免的。
    """
    trees = _synthetic_trees(_LEGAL_HELPER)
    sites = _off_tier_render_sites(trees)
    assert sites, "合法的跨模块助手没有被扫描面读到（反真空没有落脚点）"
    assert _missing_from(sites) == [], (
        "进了/出了都还原的合法用法被当成泄漏：" + repr(_missing_from(sites)))
    readings = _site_readings(trees)
    helper = [one for one in readings if one[1] == "render_from_the_caller"]
    assert helper and helper[0][4] == "clean", (
        "合法用法的三态不是 clean：" + repr(helper))


def test_without_the_expansion_the_same_leak_reads_green(monkeypatch) -> None:
    """判据③（承重）：摘掉扩面（退回模块内调用图 / 只绑位置实参）⇒ ① 变绿。

    两处扩面分别摘一次，量的是同一条读数：合成夹具里的泄漏看不见（旧判据
    会把它读成"没有对象"），于是 ① 的那条整文件判据是绿的。这证明 ① 的红
    不是别的原因，正是扩面承重。
    """
    trees = _synthetic_trees(_LEAKY_HELPER)
    assert _off_tier_render_sites(trees), "扩面那一档先要有落脚点"

    real_resolve = _ScanIndex.resolve

    def _module_local(self, module, func):
        return [target for target in real_resolve(self, module, func)
                if target[0] == module]

    with monkeypatch.context() as patch:
        patch.setattr(_ScanIndex, "resolve", _module_local)
        assert _off_tier_render_sites(trees) == [], (
            "退回模块内调用图之后仍认出了跨模块助手 —— 承重读数不成立")

    def _positional_only(target, call, bindings):
        inner = {}
        for param, arg in zip(_param_names(target), call.args):
            if isinstance(arg, ast.Starred):
                break
            value = _literal_value(arg, bindings)
            if value is not None:
                inner[param] = value
        return inner

    with monkeypatch.context() as patch:
        patch.setattr(sys.modules[__name__], "_bind_call", _positional_only)
        assert _off_tier_render_sites(trees) == [], (
            "只绑位置实参之后仍认出了关键字 lean=0 —— 承重读数不成立")


def test_the_unreadable_switch_case_restores_the_baseline() -> None:
    """c（第二处）：真正漏掉的那条用例不是夹具，单独钉住它。

    `test_an_unreadable_switch_falls_back_to_off` 自己 `delenv` 开关、把设置文件指到
    一份读不懂的配置、重载 settings 与提示词层，然后什么都不收回 —— 同一进程里它跑在
    前面时，G 的五条开档锚点就消失（2026-11-05 实测：那条命令 1 failed / 10 passed）。
    """
    node = _function_node(*UNREADABLE_CASE)
    assert node is not None, f"找不到 {UNREADABLE_CASE} —— 它改名/搬走了？这条守卫没有落脚点"
    calls = {_call_name(sub.func) for sub in ast.walk(node) if isinstance(sub, ast.Call)}
    assert HELPER in calls, (
        f"{UNREADABLE_CASE[1]} 没有调用 {HELPER} —— 第三处又长出来了")


if __name__ == "__main__":  # pragma: no cover - 手动跑这一组时的入口
    import pytest

    raise SystemExit(pytest.main([__file__, "-q"]))
