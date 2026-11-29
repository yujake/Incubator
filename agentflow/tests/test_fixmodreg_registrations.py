# -*- coding: utf-8 -*-
"""登记面判据（FIX-MODULE-REGISTRY，2026-11-28）。

## 这一份在守什么

本批新增了三个顶层模块与一件工具，登记面必须逐处跟上。四处登记面各有一条现算
判据（不是抄数字），每一组都带反真空端：

| # | 判据 | 对象 | 反真空 |
|---|---|---|---|
| a | 三个新模块都在 `_AGENTFLOW_TOP_LEVEL_MODULES` 里，且清单 == 盘上集合 | 顶层模块表 | f：把一个新模块从表里删掉 ⇒ a 红 |
| b | `verify.cited_surface` 的声明契约（roles 只有 V / `side_effect=read` / 参数 / 返回）与实现、与基线声明行逐格一致；`WRITE_SETS` 不因只读工具而变 | 能力面（注册表 + 基线 `declarations`） | 把基线那一行改成 roles 含 B / 写副作用 ⇒ 同一读数变红 |
| c | 它只出现在 `for_role("V")` 上，`for_role("B")` / `("H")` 上都没有 | 权限面（`tools/base.py` 的角色面过滤） | 往 B 面塞进它 ⇒ 同一读数变红 |
| d | `contract_amendments` 里五个缺口的 `edits` 由 `value_edits()` 现算且逐项可 replay，全表零缺口 | 契约账（`tool_declaration_baseline.json`） | 删掉 `conductor.guide.returns` 那条账 ⇒ d 红 |
| e | 文档数值槽（§R0 总数 / §X.4 各角色条数 / 附录 R0.1 / R0.3 / 逐角色"拿不到"）== 盘上注册表现算 | 文档数值槽 | 把总数改错一位 ⇒ e 红 |

## 为什么这些数字必须现算

`docs/ROLE-SPECS.md` 的 §R0 标题与 APPENDIX 的数值槽由
`tools/verify_role_specs.py --write` 生成（不是手抄）；`tool_declaration_baseline.json`
的 `contract_amendments` 也必须是 `value_edits()` 现算的编辑清单。判据里写死 `128`
的后果是：下一次工具增减时，红的是判据而不是被测的那一处。

## 边界

零模型调用、零联网、不碰 `projects/`；临时工作区建在 `tmp_path` 下。
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import re
import sys
import tempfile
from typing import Any

import pytest

AGENTFLOW = pathlib.Path(__file__).resolve().parents[1]
SRC = AGENTFLOW / "src"
sys.path.insert(0, str(SRC))

from agentflow import depsection as DS  # noqa: E402
from agentflow import schema as S  # noqa: E402
from agentflow.store import Store  # noqa: E402
from agentflow.tools import ROLES, build_registry  # noqa: E402

#: 本批新落的三个顶层模块（名字来自 lead 的清单；判据不猜第四个）。
NEW_MODULES: tuple[str, ...] = ("shared_policy.py", "v_surface.py", "read_usage.py")

#: 本批新增的只读工具。
NEW_TOOL = "verify.cited_surface"

#: 新工具的声明契约里必须逐字相同的几格（与 `test_tool_descriptions_are_compressed`
#: 的 `CONTRACT_KEYS` 同一份口径；这里只取与"能力面登记"相关的那几格）。
DECLARATION_KEYS: tuple[str, ...] = (
    "params", "returns", "side_effect", "external", "roles", "tags", "handler_name",
)

#: 新工具返回的七个顶层键（三态：checked / 证据 / 读数 / 为什么没查成）。
NEW_TOOL_KEYS: frozenset[str] = frozenset(
    {"checked", "proof_manuscript", "surface", "surface_n",
     "not_in_ledger", "why", "problems"})

#: 被引面每一条只有这五格 —— 刻意没有 `proof_text` / `statement_full`。
SURFACE_ITEM_KEYS: frozenset[str] = frozenset(
    {"stmt_id", "label", "statement_text", "grade", "dep_quote"})

#: d 的五个缺口（与 `tests/test_premerge_mech_registrations.py` 的 `CONTRACT_GAPS`
#: 同一份清单：那是本路复算到的、当时确实没账的五格）。
CONTRACT_GAPS: tuple[tuple[str, str], ...] = (
    ("conductor.guide", "returns"),
    ("fs.edit", "roles"),
    ("fs.write", "roles"),
    ("lit.stage_list", "params"),
    ("verify.verify_proof", "returns"),
)


# ============================================================ 通用夹具


def _load(name: str, path: pathlib.Path) -> Any:
    """按路径加载入口（`tests/` 不是包，`_skeleton` 这类同目录模块只能这样拿）。"""
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None, f"装载不了 {path}"
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module  # `dataclass` 装饰器要按 __module__ 回查
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def release_all() -> Any:
    return _load("_tra_fixmodreg", AGENTFLOW / "tests" / "test_release_all.py")


@pytest.fixture(scope="module")
def description_gate() -> Any:
    return _load("_ttc_fixmodreg",
                 AGENTFLOW / "tests" / "test_tool_descriptions_are_compressed.py")


@pytest.fixture(scope="module")
def registry() -> Any:
    """一次真装配（Lean 开档；生产同形：store + workspace_root）。

    刻意不用 `roles=tuple(ROLES)` 之外的花样：这一条要量的是"盘上注册表现算"，
    与 `docs/ROLE-SPECS-APPENDIX.md` 的 R0.1 口径同一个装配。
    """
    with tempfile.TemporaryDirectory(prefix="fixmodreg-") as td:
        root = pathlib.Path(td) / "ws"
        store = Store(root)
        store.init()
        yield build_registry(store=store, workspace_root=root,
                             roles=tuple(ROLES)).registry


@pytest.fixture(scope="module")
def baseline() -> dict:
    return json.loads((AGENTFLOW / "tests" / "fixtures" /
                       "tool_declaration_baseline.json").read_text(encoding="utf-8"))


#: 引用了两条在册命题的那一份证明稿（工作区相对路径；`verify.cited_surface` 的靶子）。
MANUSCRIPT = "manuscripts/F/f-proof-000009.md"

#: 两条在册命题（行直接写盘：这一组量的是读侧的被引面，不是写侧的形状闸）。
_STATEMENT_ROWS: tuple[dict, ...] = (
    {"stmt_id": "000001", "origin": "own_result", "kind": "theorem",
     "label": "引理 A", "statement_text": "设 G 是有限群；则 A 成立。",
     "statement_full": "设 G 是有限群；则 A 成立。", "proof_text": "1. 由定义得。",
     "quote_reason": "夹具：这一格不参与本轮判据", "quote_verified": None,
     "status": "active", "created_at": "2026-11-28T00:00:00+08:00",
     "created_by": "fixture", "bits": {"proof": True, "reviewed": True}},
    {"stmt_id": "000002", "origin": "own_result", "kind": "theorem",
     "label": "引理 B", "statement_text": "设 G 是有限群；则 B 成立。",
     "statement_full": "设 G 是有限群；则 B 成立。", "proof_text": "1. 由定义得。",
     "quote_reason": "夹具：这一格不参与本轮判据", "quote_verified": None,
     "status": "active", "created_at": "2026-11-28T00:00:00+08:00",
     "created_by": "fixture", "bits": {"proof": True}},
)


def _seeded_workspace(parent: pathlib.Path) -> Store:
    """一个工作区：两条在册命题 + 一份引用它们的证明稿。"""
    ws = parent / "ws"
    store = Store(ws)
    store.init()
    rows_path = ws / "data" / str(S.TABLES["statements"]["file"])
    rows_path.write_bytes((json.dumps(
        {"schema_version": S.SCHEMA_VERSION, "rows": list(_STATEMENT_ROWS)},
        ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    target = ws / MANUSCRIPT
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes((
        "# 证明手稿\n\n\n## 命题\n\n若 A 与 B 成立，则 A 成立。\n\n"
        "## 证明\n\n1. 由引理 A 直接得到。\n2. 再由 stmt:000002 得到。\n\n"
        + DS.render_dependency_section(
            [{"quote": "由引理 A", "stmt_id": "000001", "step": 1}])
    ).encode("utf-8"))
    return store


def _spec_view(spec: Any, handler_identity: Any) -> dict:
    """`ToolSpec` 的契约面（与基线 `declarations` 的键同形，便于逐格比）。

    `handler_identity` 用声明面判据自己那一份（`functools.partial` 没有
    `__module__`/`__qualname__`，自己另写一份必然与基线写法分叉）。
    """
    return {
        "params": spec.params,
        "returns": spec.returns,
        "side_effect": spec.side_effect,
        "external": spec.declared_external,
        "roles": list(spec.roles),
        "tags": list(spec.tags),
        "handler_name": handler_identity(spec.handler),
    }


def _returns_top_keys(returns_text: str) -> set[str]:
    """`returns=` 那一句里的顶层键（第一个 `{…}` 内的键）。

    不能对整句扫 `'x'`：`verify.cited_surface` 的声明在顶层七格之后还写了
    `surface` 每条的五个键（`stmt_id` / `grade` …）；整句扫会把嵌套键也算成顶层，
    于是"声明与实现一致"变成一条永远对不上的假红。
    """
    text = str(returns_text or "")
    start = text.find("{")
    end = text.find("}", start + 1)
    if start < 0 or end < 0:
        return set()
    return set(re.findall(r"'([a-z_]+)'", text[start:end + 1]))


# ============================================================ a：顶层模块表


def test_a_the_three_new_modules_are_in_the_top_level_registry(
        release_all: Any) -> None:
    """a：盘上顶层模块集合 == 登记清单，且三个新模块各有一行非空理由。"""
    on_disk = release_all._agentflow_top_level_modules_on_disk()
    assert on_disk, "一个顶层模块都没读到 ⇒ 本判据失去对象（没查成 ≠ 清单对）"
    problems = release_all.agentflow_module_inventory_problems(on_disk)
    assert problems == [], problems
    for name in NEW_MODULES:
        assert name in release_all._AGENTFLOW_TOP_LEVEL_MODULES, f"{name} 没登记"
        reason = release_all._AGENTFLOW_TOP_LEVEL_MODULES[name]
        assert isinstance(reason, str) and reason.strip(), f"{name} 的登记理由是空的"
        # 理由不是把文件名抄一遍：至少要说清它是什么、为什么在这里。
        assert len(reason) >= 20, f"{name} 的登记理由太短，像占位：{reason!r}"


def test_f_anti_vacuum_dropping_a_new_module_turns_a_red(
        release_all: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """f（a 的反真空）：把 `v_surface.py` 的登记从内存里摘掉 ⇒ a 的读数必须红。

    "删回"必须包括"理由也删掉"这一形态：只把值改成空串同样是漏登记
    （表里还占着一个键，读的人会以为有人看过）。
    """
    on_disk = release_all._agentflow_top_level_modules_on_disk()
    without = dict(release_all._AGENTFLOW_TOP_LEVEL_MODULES)
    without.pop("v_surface.py")
    monkeypatch.setattr(release_all, "_AGENTFLOW_TOP_LEVEL_MODULES", without)
    problems = release_all.agentflow_module_inventory_problems(on_disk)
    assert problems, "摘掉一条新模块登记而判据仍然绿 ⇒ a 没有在看清单"
    assert "v_surface.py" in "\n".join(problems), problems


# ============================================================ b：能力面声明


def _declaration_problems(live: dict, frozen_row: dict | None, *,
                          added_names: set[str], in_v_group: bool,
                          v_write_set: frozenset[str],
                          tool_write_sets: dict[str, frozenset[str]]) -> list[str]:
    """能力面读数的纯函数形态（正控与反真空都跑它 —— 打桩的是输入，不是结论）。"""
    problems: list[str] = []
    if tuple(live["roles"]) != ("V",):
        problems.append(f"roles={live['roles']!r}（要求只有 V）")
    if live["side_effect"] != "read":
        problems.append(f"side_effect={live['side_effect']!r}（要求 read）")
    required = list((live["params"] or {}).get("required") or [])
    if required != ["proof_manuscript"]:
        problems.append(f"params.required={required!r}（要求 ['proof_manuscript']）")
    props = (live["params"] or {}).get("properties") or {}
    if sorted(props) != ["proof_manuscript"]:
        problems.append(f"params.properties={sorted(props)!r}（只该有 proof_manuscript）")
    elif (props.get("proof_manuscript") or {}).get("type") != "string":
        problems.append("proof_manuscript 不是 string")
    declared_keys = _returns_top_keys(live["returns"])
    if declared_keys != NEW_TOOL_KEYS:
        problems.append(f"returns 声明的顶层键 {sorted(declared_keys)} != {sorted(NEW_TOOL_KEYS)}")
    if frozen_row is None:
        problems.append("基线 declarations 里没有这一行（新工具没登记）")
    else:
        if frozen_row.get("added_after_compression") is not True:
            problems.append("基线行没带 added_after_compression: true")
        if NEW_TOOL not in added_names:
            problems.append("基线 added_after_compression.tools 里没有它")
        for key in DECLARATION_KEYS:
            if frozen_row.get(key) != live.get(key):
                problems.append(f"基线 {key} 与现算不一致：{frozen_row.get(key)!r} ≠ {live.get(key)!r}")
    if not in_v_group:
        problems.append("capabilities._TOOL_GROUPS_BY_ROLE['V'] 没有覆盖它的组")
    if v_write_set:
        problems.append(f"只读工具不该给 V 加写集，现为 {sorted(v_write_set)}")
    if NEW_TOOL in tool_write_sets:
        problems.append("只读工具不该进 TOOL_WRITE_SETS")
    return problems


def test_b_cited_surface_is_registered_on_the_capability_face(
        registry: Any, baseline: dict, description_gate: Any) -> None:
    """b：`verify.cited_surface` 的角色 / 副作用 / 参数 / 返回与实现、基线逐格一致。"""
    from agentflow import capabilities as CAP

    spec = registry.get(NEW_TOOL)
    live = _spec_view(spec, description_gate.handler_identity)
    frozen_row = baseline["declarations"].get(NEW_TOOL)
    added_names = set((baseline.get("added_after_compression") or {}).get("tools") or ())
    problems = _declaration_problems(
        live, frozen_row,
        added_names=added_names,
        in_v_group=NEW_TOOL.startswith("verify.") and "verify" in CAP._TOOL_GROUPS_BY_ROLE["V"],
        v_write_set=CAP.WRITE_SETS["V"],
        tool_write_sets=CAP.TOOL_WRITE_SETS,
    )
    assert problems == [], problems

    # 声明与实现不只键名一致：真调一次，顶层键 == 声明的七格，且没有 proof_text。
    with tempfile.TemporaryDirectory(prefix="fixmodreg-call-") as td:
        store = _seeded_workspace(pathlib.Path(td))
        reg = build_registry(store=store, workspace_root=store.root,
                             roles=tuple(ROLES)).registry
        got = reg.call(NEW_TOOL, role="V", proof_manuscript=MANUSCRIPT)
    assert got.ok, (got.error, got.meta)
    data = dict(got.data or {})
    assert set(data) == NEW_TOOL_KEYS, sorted(data)
    assert "proof_text" not in json.dumps(data, ensure_ascii=False), "返回里出现了 proof_text"
    for item in list(data.get("surface") or []):
        assert set(item) == SURFACE_ITEM_KEYS, item


def test_b_anti_vacuum_a_wrong_baseline_row_turns_b_red() -> None:
    """b 的反真空：基线那一行若写成"roles 含 B / 写副作用" ⇒ 同一个读数必须点出来。"""
    good = {
        "params": {"type": "object",
                   "properties": {"proof_manuscript": {"type": "string"}},
                   "required": ["proof_manuscript"]},
        "returns": "{" + ",".join(repr(k) for k in sorted(NEW_TOOL_KEYS)) + "}",
        "side_effect": "read",
        "external": "none",
        "roles": ["V"],
        "tags": ["verification"],
        "handler_name": "functools.partial",
    }
    frozen_ok = dict(good, added_after_compression=True)
    base = _declaration_problems(good, frozen_ok, added_names={NEW_TOOL},
                                 in_v_group=True, v_write_set=frozenset(),
                                 tool_write_sets={})
    # 正控：用同一份输入 ⇒ 零问题（否则反真空测的是别的东西）。
    assert base == [], base
    wrong_row = dict(frozen_ok, roles=["V", "B"], side_effect="write_local")
    problems = _declaration_problems(good, wrong_row, added_names={NEW_TOOL},
                                     in_v_group=True, v_write_set=frozenset(),
                                     tool_write_sets={})
    assert problems, "基线行写成 roles 含 B 而读数没变红 ⇒ b 没在看那一行"
    assert any("roles" in p or "side_effect" in p for p in problems), problems


# ============================================================ c：权限面


def _face_problems(v_names: set[str], b_names: set[str]) -> list[str]:
    """权限面读数的纯函数形态：V 有、B 没有（H 同 B）。"""
    problems: list[str] = []
    if NEW_TOOL not in v_names:
        problems.append(f"for_role('V') 里没有 {NEW_TOOL}")
    if NEW_TOOL in b_names:
        problems.append(f"for_role('B') 里出现了 {NEW_TOOL}（越权面）")
    return problems


def test_c_cited_surface_is_only_on_the_v_surface(registry: Any) -> None:
    """c：真装配的 V 面有它、B 面与 H 面都没有；且它不在只读例外表里（read 不需要）。"""
    from agentflow.tools.base import READONLY_CALL_EXCEPTIONS

    v_names = {s.name for s in registry.for_role("V")}
    b_names = {s.name for s in registry.for_role("B")}
    h_names = {s.name for s in registry.for_role("H")}
    problems = _face_problems(v_names, b_names)
    assert problems == [], problems
    assert NEW_TOOL not in h_names, sorted(n for n in h_names if n == NEW_TOOL)
    # 它落在 `READONLY_CALL_EXCEPTIONS` 之外：那张表只收"只读角色还要调的写工具"，
    # 而这一件据实 `side_effect=read` ⇒ 走 `for_role` 的正常放行，不需要例外。
    listed = {name for name, _why in READONLY_CALL_EXCEPTIONS.get("V", ())}
    assert NEW_TOOL not in listed, (
        "read 工具进只读例外表 = 把'它本来是写工具'当成事实；"
        f"V 的例外表：{sorted(listed)}")


def test_c_anti_vacuum_a_tool_on_the_b_face_turns_c_red() -> None:
    """c 的反真空：往 B 面塞进它 ⇒ 同一读数必须点出来（证明判据在比 B 面）。"""
    assert _face_problems(set(), set()) , "V 面缺它也必须是红的（正控的另一半）"
    problems = _face_problems({NEW_TOOL}, {NEW_TOOL})
    assert problems, "B 面有它而读数没红 ⇒ c 没在看 B 面"
    assert any("for_role('B')" in p for p in problems), problems


# ============================================================ d：契约账


def test_d_the_five_contract_gaps_are_replayable(
        description_gate: Any, baseline: dict) -> None:
    """d：五个缺口的 `edits` 由 `value_edits()` 现算；逐项对得上；全表零缺口。"""
    ttc = description_gate
    frozen = baseline
    current = ttc.declarations()
    amendments = frozen.get("contract_amendments") or ()
    assert amendments, "基线里没有任何 contract_amendments ⇒ d 失去对象"
    for tool, key in CONTRACT_GAPS:
        assert tool in frozen["declarations"] and tool in current, (
            f"{tool} 不在基线/现盘里 ⇒ 这一格不是'缺口'而是'工具没了'")
        edits = ttc.value_edits(frozen["declarations"][tool][key], current[tool][key],
                                path=key)
        if not edits:
            # 树在动：某格若被改回基线，它就不再是"缺口"（全表零缺口仍由下一段负责）。
            # 这里不写死"永远有六条缺口"——只对"现在确实变了"的格要求逐项 replay。
            continue
        assert ttc.amendment_for(amendments, tool, key, edits) is not None, (
            f"{tool}.{key} 没有逐项对上的 reason")
    left = {(e["tool"], e["key"]) for e in
            ttc.contract_diff_edits(frozen["declarations"], current, amendments)}
    gaps = [f"{t}.{k}" for t, k in CONTRACT_GAPS if (t, k) in left]
    assert not gaps, f"这 5 格仍有未记账的差异：{gaps}"
    # 全表零缺口：不写死"六条 / 八条"——树在长，任何人新改一格契约都要在这里被点名
    # （本路收口时它就当场抓到 fs.write / fs.edit 的 returns 两格）。
    assert not left, (
        "契约账还有未记账的差异（不只是那 5 格）："
        + "；".join(f"{t}.{k}" for t, k in sorted(left)))
    # 工具集合本身也要与基线一致（删工具同样是登记面的事）。
    assert current.keys() == frozen["declarations"].keys(), (
        "现盘与基线的工具集合不同："
        f"多 {sorted(set(current) - set(frozen['declarations']))}，"
        f"少 {sorted(set(frozen['declarations']) - set(current))}")


def test_d_anti_vacuum_dropping_one_account_turns_d_red(
        description_gate: Any, baseline: dict) -> None:
    """d 的反真空：删掉 `conductor.guide.returns` 那条账 ⇒ 契约判据必须点它的名。"""
    ttc = description_gate
    frozen = baseline
    current = ttc.declarations()
    amendments = list(frozen.get("contract_amendments") or ())
    edits = ttc.value_edits(frozen["declarations"]["conductor.guide"]["returns"],
                            current["conductor.guide"]["returns"], path="returns")
    target = ttc.amendment_for(amendments, "conductor.guide", "returns", edits)
    assert target is not None, "夹具前提：这一格现在有账"
    without = [a for a in amendments if a is not target]
    diffs = ttc.contract_diff_edits(frozen["declarations"], current, without)
    assert any(e["tool"] == "conductor.guide" and e["key"] == "returns" for e in diffs), (
        f"删掉那条账而判据没点它 ⇒ 记账机制是死代码：{diffs}")


# ============================================================ e：文档数值槽


def _doc_face() -> dict:
    """盘上注册表的现算面（文档数值槽要对上的那一份）。"""
    with tempfile.TemporaryDirectory(prefix="fixmodreg-doc-") as td:
        root = pathlib.Path(td) / "ws"
        store = Store(root)
        store.init()
        reg = build_registry(store=store, workspace_root=root,
                             roles=tuple(ROLES)).registry
    by_role = {role: len(reg.for_role(role)) for role in
               tuple(S.ROLES) + (S.CONDUCTOR_ROLE,)}
    return {"total": len(reg), "by_role": by_role,
            "names": set(reg.names()), "off_total": None}


def _doc_total_problems(role_specs: str, appendix: str, live: dict) -> list[str]:
    """文档数值槽 vs 现算面的纯函数形态（反真空与正控跑同一段）。"""
    problems: list[str] = []
    m = re.search(r"^## R0\. 全局工具总表（(\d+) 个", role_specs, re.M)
    if not m:
        problems.append("§R0 标题里读不出工具总数（判据失去对象）")
    elif int(m.group(1)) != live["total"]:
        problems.append(f"§R0 总数 {m.group(1)} ≠ 现算 {live['total']}")
    for role, want in live["by_role"].items():
        if role == "L":
            # L 的标题是"Lean 开时 N 个 / 关时 0 个"（三件 `formal.*` 只在开档装配）。
            m = re.search(r"^### L\.4 工具面（Lean 开时 (\d+) 个", role_specs, re.M)
        else:
            m = re.search(rf"^### {role}\.4 工具面（(\d+) 个", role_specs, re.M)
        if not m:
            problems.append(f"§{role}.4 标题解析不出件数")
        elif int(m.group(1)) != want:
            problems.append(f"§{role}.4 写 {m.group(1)} 件，现算 {want}")
    m = re.search(r"^## R0\.1 \[附录·实测\] (\d+) 个工具", appendix, re.M)
    if not m:
        problems.append("附录 §R0.1 标题解析不出总数")
    elif int(m.group(1)) != live["total"]:
        problems.append(f"附录 §R0.1 写 {m.group(1)} 个，现算 {live['total']}")
    m = re.search(r"^\| 工具总数 \| \d+ \| \*\*(\d+)\*\*", appendix, re.M)
    if not m:
        problems.append("附录 R0.3 的'工具总数'那一格解析不出")
    elif int(m.group(1)) != live["total"]:
        problems.append(f"附录 R0.3 工具总数写 {m.group(1)}，现算 {live['total']}")
    m = re.search(r"^\| 各角色工具数 \|.*?\| `([A-Z]\d+(?: [A-Z]\d+)*)`", appendix, re.M)
    if not m:
        problems.append("附录 R0.3 的'各角色工具数'那一格解析不出")
    else:
        got = dict(re.findall(r"([A-Z])(\d+)", m.group(1)))
        for role, want in live["by_role"].items():
            if int(got.get(role, -1)) != want:
                problems.append(f"附录 R0.3 各角色里 {role}={got.get(role)!r}，现算 {want}")
    # 每个角色节里的"拿不到：另 N 件" == 总数 − 该角色面件数。
    for role, want in live["by_role"].items():
        m = re.search(rf"^\*\*{role} 拿不到\*\*：另 (\d+) 件", appendix, re.M)
        if not m:
            problems.append(f"附录 {role}.4 没有'拿不到：另 N 件'那一行")
        elif int(m.group(1)) != live["total"] - want:
            problems.append(f"附录 {role}.4 拿不到写 {m.group(1)} 件，"
                            f"现算 {live['total'] - want}")
    return problems


def test_e_doc_tool_slots_match_the_live_registry() -> None:
    """e：§R0 总数 / §X.4 各角色条数 / 附录三处数值槽 == 盘上注册表现算。"""
    role_specs = (AGENTFLOW / "docs" / "ROLE-SPECS.md").read_text(encoding="utf-8")
    appendix = (AGENTFLOW / "docs" / "ROLE-SPECS-APPENDIX.md").read_text(encoding="utf-8")
    live = _doc_face()
    assert live["total"] > 0, "现算面是空的 ⇒ e 失去对象"
    problems = _doc_total_problems(role_specs, appendix, live)
    assert problems == [], problems


def test_e_anti_vacuum_a_wrong_total_in_the_header_turns_e_red() -> None:
    """e 的反真空：把 §R0 的总数改错一位 ⇒ 同一读数必须点出来。"""
    role_specs = (AGENTFLOW / "docs" / "ROLE-SPECS.md").read_text(encoding="utf-8")
    appendix = (AGENTFLOW / "docs" / "ROLE-SPECS-APPENDIX.md").read_text(encoding="utf-8")
    live = _doc_face()
    m = re.search(r"^## R0\. 全局工具总表（(\d+) 个", role_specs, re.M)
    assert m, "夹具前提：§R0 标题里读到总数"
    wrong = role_specs[:m.start(1)] + str(int(m.group(1)) + 1) + role_specs[m.end(1):]
    problems = _doc_total_problems(wrong, appendix, live)
    assert problems, "总数改错一位而读数仍然绿 ⇒ e 没在看数值槽"
    assert any("§R0 总数" in p for p in problems), problems
