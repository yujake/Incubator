"""收口前六处机械登记的判据（PRE-MERGE-MECH）。

这六处都不是行为缺陷，而是"两条路各写一份 / 新模块没登记 / 文档的列还写着旧角色"
那一类：它们单看都能跑，收口时却会各红一条。逐条对应：

- a `lint_rules.py --root <产品的父目录>` 必须 0 error（2026-11-28 那一刻是 R009 的
  注释装饰：先在 `test_e_dedup_exhaustion_and_code_hash.py:212`，后来树在动，红点漂到
  别的 lane 的新文件上；本判据只钉"树是 0 error"，不钉是哪一份文件）；
- b 同一句写口用法在渲染面只出现一次：`table.create` / `table.update` / `table.delete`
  此前各有一条自动工具行 + 一条 `write_usage_lines` 的用法行，A/B/D/E/F/G 六个角色
  的 `test_every_tool_on_the_face_is_listed_with_its_required_parameter_keys` 因此红；
- c b 的反真空：把删掉的那条 bullet 原样塞回去，b 的读数必须变成"两次"；
- d `_AGENTFLOW_TOP_LEVEL_MODULES` 与盘上顶层模块集合相等（本轮新落盘的
  `shared_policy.py` / `v_surface.py` / `read_usage.py` 都要有位置）；
- e 契约账：5 个缺口的 `edits` 由 `value_edits()` 现算，逐项能对上，这 5 格零缺口
  （别的格由各自的路记账，不在这条判据的射程里）；
- f 读图对 `src/agentflow/*.py` 没有孤儿，新增那两行的行数等于盘上现值。

反真空端的写法：每一组都在内存里把"修好的那一处"摘掉 / 塞回去，再跑同一个读数函数，
必须变红。只判"现在绿"的判据，在有人把检查对象删空之后也会继续绿。
"""
from __future__ import annotations

import importlib.util
import pathlib
import re
import sys
import tempfile
from typing import Any, Iterator

import pytest

from agentflow import agent_prompts as AP
from agentflow import leanscope as LS
from agentflow import schema as S
from agentflow.store import Store
from agentflow.tools import build_registry

AGENTFLOW = pathlib.Path(__file__).resolve().parents[1]
SCRIPTS = AGENTFLOW / "scripts"

#: 全部角色（含主控）：手抄名单会让新角色自动漏过，所以从 `schema` 现算。
ALL_ROLES: tuple[str, ...] = tuple(S.ROLES) + (S.CONDUCTOR_ROLE,)

#: 三件表写口：它们既有自动工具行、又有用法行，是 b 的靶子。
TABLE_WRITE_TOOLS: tuple[str, ...] = ("table.create", "table.update", "table.delete")

#: e 的五个缺口（工具, 契约格）。
CONTRACT_GAPS: tuple[tuple[str, str], ...] = (
    ("conductor.guide", "returns"),
    ("fs.edit", "roles"),
    ("fs.write", "roles"),
    ("lit.stage_list", "params"),
    ("verify.verify_proof", "returns"),
)


# ============================================================ 夹具与加载


def _load(name: str, filename: str) -> Any:
    """按路径加载入口（`scripts/` 不是包；同目录的判据模块也不普通 import）。"""
    path = pathlib.Path(filename)
    if not path.is_absolute():
        path = SCRIPTS / path
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None, f"装载不了 {path}"
    module = importlib.util.module_from_spec(spec)
    # 必须先登记再 exec：`dataclasses` 在装饰器里按 `cls.__module__` 回查 `sys.modules`
    # （lint_rules 与两份判据模块都定义了 dataclass；不登记会 AttributeError）。
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def linter() -> Any:
    return _load("_lint_rules_for_premerge", "lint_rules.py")


@pytest.fixture(scope="module")
def registry() -> Iterator[Any]:
    """生产装配 + 空工作区（`strict=True`，与 `host.py` 那条装配同形）。

    Lean 必须开着：L 只在开档存在；关着时 `for_role` 少一个角色，b 会在空集上真空通过。
    """
    assert LS.lean_on() is True, "这一套判据要 Lean 开着（见 conftest.py 导入期那行）"
    with tempfile.TemporaryDirectory(prefix="premerge-mech-") as td:
        root = pathlib.Path(td) / "ws"
        store = Store(root)
        store.init()
        yield build_registry(store=store, workspace_root=root, strict=True).registry


@pytest.fixture(scope="module")
def declaration_module() -> Any:
    return _load("_tool_desc_for_premerge",
                 str(AGENTFLOW / "tests" / "test_tool_descriptions_are_compressed.py"))


# ============================================================ a：lint 0 error


def test_the_tree_has_no_lint_error(linter: Any) -> None:
    """a：整棵树 0 error（warning / info 不在本判据里；发布门另算 warning）。"""
    report = linter.run_all(AGENTFLOW)
    errors = [f for f in report.findings if f.level == "error"]
    assert report.rules_run, "一条规则都没跑 ⇒ 本判据失去对象"
    assert errors == [], "\n".join(
        f"{f.rule} {f.path}:{f.line} {f.message}" for f in errors)


# ============================================================ b：用法句只出现一次


def _usage_duplicates(registry: Any) -> list[str]:
    """同一句表写口用法在渲染面出现几次、`- <name>：` 开头几行（1 才合格）。"""
    problems: list[str] = []
    for role in ALL_ROLES:
        face = {str(spec.name) for spec in registry.for_role(role)}
        for tool in TABLE_WRITE_TOOLS:
            if tool not in face:
                continue
            body = str(AP._TABLE_WRITE_USAGE.get(tool, ""))
            assert body.strip(), f"{tool} 的用法正文被摘空了 ⇒ b 的读数没有对象"
            text = AP.system_prompt(role, registry=registry)
            bullets = [ln for ln in text.splitlines() if ln.startswith(f"- {tool}：")]
            seen = text.count(body)
            if seen != 1:
                problems.append(f"{role}：{tool} 的用法句出现 {seen} 次（应恰好 1 次）")
            if len(bullets) != 1:
                problems.append(f"{role}：以 '- {tool}：' 开头的行 {len(bullets)} 条（应恰好 1 条）")
    return problems


def test_each_table_write_usage_sentence_appears_exactly_once(registry: Any) -> None:
    """b：六个持有表写口的角色，逐角色逐件 —— 用法句与工具行都恰好一次。"""
    holders = sorted(role for role in ALL_ROLES
                     if {str(s.name) for s in registry.for_role(role)} & set(TABLE_WRITE_TOOLS))
    assert holders == ["A", "B", "D", "E", "F", "G"], (
        f"持有表写口的角色集合变了（现算 {holders}）—— b 的靶子跟着换，请先复核")
    assert _usage_duplicates(registry) == [], _usage_duplicates(registry)


def test_anti_vacuum_putting_the_old_bullet_back_turns_b_red(
        registry: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """c：反真空 —— 把删掉的那条 `- <name>：什么时候用…` 原样塞回去，b 必须红。

    塞回去的形态逐字取自 `_TABLE_WRITE_USAGE`（就是 `write_usage_lines` 当年渲染的那条），
    不是另写一句：若 b 对"两次"没有读数，它量的就不是"只出现一次"。
    """
    real = AP.write_usage_lines

    def _leaky(role: str, reg: Any) -> list[str]:
        out = list(real(role, reg))
        face = {str(spec.name) for spec in reg.for_role(role)}
        for tool in TABLE_WRITE_TOOLS:
            if tool in face:
                out.append(f"- {tool}：{AP._TABLE_WRITE_USAGE[tool]}。")
        return out

    monkeypatch.setattr(AP, "write_usage_lines", _leaky)
    problems = _usage_duplicates(registry)
    assert problems, "把第二条 bullet 塞回去之后 b 仍然绿 ⇒ b 没有牙"
    assert any("应恰好 1 次" in p for p in problems), problems


# ============================================================ d：顶层模块登记


def _top_level_module() -> Any:
    return _load("_release_all_for_premerge",
                 str(AGENTFLOW / "tests" / "test_release_all.py"))


def test_the_top_level_module_registry_matches_the_disk() -> None:
    """d：盘上顶层模块集合 == `_AGENTFLOW_TOP_LEVEL_MODULES`，且三个新模块各有理由。"""
    tra = _top_level_module()
    on_disk = tra._agentflow_top_level_modules_on_disk()
    assert on_disk, "一个顶层模块都没读到 ⇒ 本判据失去对象"
    problems = tra.agentflow_module_inventory_problems(on_disk)
    assert problems == [], problems
    for name in ("shared_policy.py", "v_surface.py", "read_usage.py"):
        assert name in tra._AGENTFLOW_TOP_LEVEL_MODULES, f"{name} 没登记"
        assert tra._AGENTFLOW_TOP_LEVEL_MODULES[name].strip(), f"{name} 的理由是空串"


def test_anti_vacuum_dropping_a_new_registration_turns_d_red(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """d 的反真空：把 `shared_policy.py` 的登记从内存里摘掉，集合相等的判据必须红。"""
    tra = _top_level_module()
    on_disk = tra._agentflow_top_level_modules_on_disk()
    without = dict(tra._AGENTFLOW_TOP_LEVEL_MODULES)
    without.pop("shared_policy.py")
    monkeypatch.setattr(tra, "_AGENTFLOW_TOP_LEVEL_MODULES", without)
    problems = tra.agentflow_module_inventory_problems(on_disk)
    assert problems, "摘掉一条登记而判据仍然绿 ⇒ 这条判据没在看清单"


# ============================================================ e：契约账


def test_the_five_contract_gaps_are_replayable(declaration_module: Any) -> None:
    """e：五个缺口逐项有账、edits 由 `value_edits()` 现算；全表零缺口。"""
    ttc = declaration_module
    frozen = ttc.baseline()
    current = ttc.declarations()
    amendments = frozen.get("contract_amendments") or ()
    assert amendments, "基线里没有任何 contract_amendments ⇒ 本判据失去对象"
    for tool, key in CONTRACT_GAPS:
        edits = ttc.value_edits(frozen["declarations"][tool][key], current[tool][key],
                                path=key)
        assert edits, f"{tool}.{key} 现盘与基线相同 ⇒ 这个缺口是假的（口径变了？）"
        assert ttc.amendment_for(amendments, tool, key, edits) is not None, (
            f"{tool}.{key} 没有逐项对上的 reason")
    left = {(entry["tool"], entry["key"]) for entry in
            ttc.contract_diff_edits(frozen["declarations"], current, amendments)}
    missing = [f"{tool}.{key}" for tool, key in CONTRACT_GAPS if (tool, key) in left]
    assert not missing, f"这 5 格仍有未记账的差异：{missing}"


def test_anti_vacuum_dropping_one_contract_account_turns_e_red(
        declaration_module: Any) -> None:
    """e 的反真空：删掉 `conductor.guide.returns` 那条账，契约判据必须点它的名。"""
    ttc = declaration_module
    frozen = ttc.baseline()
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


# ============================================================ f：读图孤儿


def _reading_map() -> Any:
    return _load("_reading_map_for_premerge",
                 str(AGENTFLOW / "tests" / "test_reading_map.py"))


def test_the_reading_map_has_no_orphan_module_and_fresh_line_counts() -> None:
    """f：`src/agentflow/*.py` 在图上都有位置；本路新加的 shared_policy 行行数等于盘上现值。"""
    trm = _reading_map()
    text = trm.DOC.read_text(encoding="utf-8")
    assert text.strip(), "读图是空文件 ⇒ 本判据失去对象"
    assert trm._orphan_modules(text) == [], trm._orphan_modules(text)
    for name in ("shared_policy.py", "v_surface.py", "read_usage.py"):
        rows = re.findall(rf"^\|\s*`{re.escape(name)}`\s*\|\s*([0-9]+)\s*\|", text, re.M)
        assert len(rows) == 1, f"{name} 在图上出现 {len(rows)} 次（应恰好 1 行）"
    # 行数只钉本路新加的那一行（`shared_policy.py`）：`v_surface.py` / `read_usage.py`
    # 的行数归各自的路，它们还在写的时候在这里钉死只会制造"别人一改就红"的假红。
    live = len((trm.SRC / "shared_policy.py").read_text(encoding="utf-8").splitlines())
    rows = re.findall(r"^\|\s*`shared_policy\.py`\s*\|\s*([0-9]+)\s*\|", text, re.M)
    assert int(rows[0]) == live, f"shared_policy.py 的行数：图里 {rows[0]}，盘上 {live}"


def test_anti_vacuum_removing_the_new_map_row_turns_f_red() -> None:
    """f 的反真空：把 `shared_policy.py` 那一行从图里删掉，孤儿判据必须点它的名。"""
    trm = _reading_map()
    text = trm.DOC.read_text(encoding="utf-8")
    stripped = "\n".join(ln for ln in text.splitlines()
                         if not re.match(r"^\|\s*`shared_policy\.py`\s*\|", ln))
    assert stripped != text, "夹具前提：图上真有 shared_policy.py 那一行"
    assert "shared_policy.py" in trm._orphan_modules(stripped), (
        "删掉那一行之后孤儿判据仍然绿 ⇒ 它没在图里数模块")
