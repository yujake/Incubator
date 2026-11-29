# -*- coding: utf-8 -*-
"""WRITESET-D：D 的写集里必须有 `documents`（并发轴上 D×G 的冲撞要可见）。

## 缺口（`G-REVISE-CLOSE` 实测）

`capabilities.WRITE_SETS["D"]` 此前只有 `research_questions` / `search_requests`，
而 `AgentD.write_report` 会经框架写口 `doc_tools.record_research_report` 落一行
`documents(kind=research)`。并发轴（`policy.estimate_write_conflict` / `waves_of`）
只读 `WRITE_SETS` ⇒ 真实的 D×G 冲撞在声明层面看不见：一个角色真会写的表，
写集里没有，漏算不会报错，只会让两个写者照常并发跑。

## 判据

| # | 判据 | 红了说明什么 |
|---|---|---|
| a | `capabilities.WRITE_SETS` 与 `specs.builtin_specs()` 的写集逐角色相等，且 D 两层都含 `documents` | 两层声明漂了，或 documents 又只登记在 G 那一支 |
| a2 | D 的 `documents` 写点真的是「只写 `kind=research` 那一行、经框架写口」：`record_research_report` 的直接写点只有 `documents`、`write_report` 真的调它、kind 取值来自 `schema.RESEARCH_DOC_KIND` | 那一行被换成手写表 / 写口被搬回 `agent_d/`（两处写点分家） |
| b | 反真空：把任一层里的 `documents` 摘掉 ⇒ 同一把尺子（`_two_layer_problems`）必红 | 上面那条 a 是照抄声明的（没有真的在比两层、也没有真的在读这张表） |
| c | 正控：除 D 以外每个角色的写集与冻结快照 `tests/golden/agent_surface_snapshot.json` 逐格相同；负控：改坏快照里别的角色 ⇒ 同一函数报出来 | 这一改顺手动了别的角色的并发面（或比较函数是恒真的） |

## 为什么 a 还要读 a2

写集是并发轴的读数，不是权限闸：只把 `documents` 填进声明、而写点其实不在
D 的调用链上，等于凭空给 D 记一张会撞的表（假冲突）；反过来，写点真在 D 的
调用链上而声明没有，就是本缺口的形态。「声明 == 写点」由
`tests/test_write_sets_match_their_write_points.py::test_a_...` 整棵源码树看着，
本文件把 D 这一格与那条链（动作 → 框架写口 → 表）逐段点名。
"""
from __future__ import annotations

import ast
import json
import pathlib

import pytest

from agentflow import capabilities as C
from agentflow import schema as S
from agentflow import specs as SP

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src" / "agentflow"
_GOLDEN = pathlib.Path(__file__).resolve().parent / "golden" / "agent_surface_snapshot.json"
_DOC_TOOLS = _SRC / "tools" / "doc_tools.py"
_WRITE_REPORT = _SRC / "agent_d" / "write_report.py"
_EXPECTED_D = frozenset({"research_questions", "search_requests", "documents"})


# ---------------------------------------------------------------- 两层读数


def _caps_sets() -> dict[str, frozenset[str]]:
    """派生层：`capabilities.WRITE_SETS`（并发轴唯一读的那一份）。"""
    return {str(r): frozenset(str(t) for t in v) for r, v in C.WRITE_SETS.items()}


def _spec_sets() -> dict[str, frozenset[str]]:
    """声明层：`specs/<角色>.py::SPEC.write_set`（`WRITE_SETS` 的真身）。"""
    return {str(r): frozenset(str(t) for t in s.write_set)
            for r, s in SP.builtin_specs().items()}


def _two_layer_problems(
    caps: dict[str, frozenset[str]],
    specs: dict[str, frozenset[str]],
) -> list[str]:
    """判据本体（纯函数：判据 b 直接喂合成输入）。

    三件事，缺一件都红：
      ① 两层的角色键集相同（少一个角色 ⇒ "两层"其实是两层不同的名单）；
      ② 逐角色两层的表集相同（漂了）；
      ③ D 在两层里都必须有 `documents`（缺的是这张表时，②也可能成立 ——
         两层一致地错，正是本缺口从没变红的形态）。
    """
    problems: list[str] = []
    if set(caps) != set(specs):
        problems.append(
            f"两层的角色键集不同：多 {sorted(set(caps) - set(specs))} / "
            f"少 {sorted(set(specs) - set(caps))}")
        return problems
    for role in sorted(caps):
        if caps[role] == specs[role]:
            continue
        problems.append(
            f"[{role}] capabilities {sorted(caps[role])} != specs {sorted(specs[role])}")
    for layer, tables in (("capabilities", caps.get("D", frozenset())),
                          ("specs", specs.get("D", frozenset()))):
        if "documents" not in set(tables):
            problems.append(
                f"{layer} 层的 D 写集缺 `documents`：{sorted(tables)} ⇒ "
                "D.write_report 经 `doc_tools.record_research_report` 落的那一行"
                "在并发轴上不可见（D×G 漏算）")
    return problems


# ---------------------------------------------------------------- a 两层一致 + documents


def test_a_the_two_layers_agree_and_d_declares_documents() -> None:
    """a：两层逐角色相等，且 D 在两层里都有 `documents`（另钉住 D 的完整表集）。"""
    caps, specs = _caps_sets(), _spec_sets()
    assert _two_layer_problems(caps, specs) == [], _two_layer_problems(caps, specs)
    assert caps["D"] == _EXPECTED_D, sorted(caps["D"])
    assert specs["D"] == _EXPECTED_D, sorted(specs["D"])
    # 逐角色再核一遍（不是只核 D 一格：a 的"两层一致"是整个键集的性质）
    for role in sorted(caps):
        assert caps[role] == specs[role], (role, sorted(caps[role]), sorted(specs[role]))


# ---------------------------------------------------------------- a2 写点链（动作 → 写口 → 表）


def _function_node(tree: ast.AST, name: str) -> ast.FunctionDef | ast.AsyncFunctionDef | None:
    for node in getattr(tree, "body", ()):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    return None


def _direct_write_tables(node: ast.AST) -> set[str]:
    """函数体里直接的 `tx.<写方法>("<字面量表>", …)` 表名（与写点扫描同一族口径）。"""
    out: set[str] = set()
    for sub in ast.walk(node):
        if not isinstance(sub, ast.Call):
            continue
        fn = sub.func
        if not (isinstance(fn, ast.Attribute)
                and fn.attr in {"upsert", "append", "insert_unique", "mark_dirty"}
                and isinstance(fn.value, ast.Name) and fn.value.id == "tx"):
            continue
        if sub.args and isinstance(sub.args[0], ast.Constant) and isinstance(sub.args[0].value, str):
            out.add(sub.args[0].value)
    return out


def test_a2_the_row_is_the_framework_ports_kind_research_row() -> None:
    """a2：那一行只写 `documents`，写口是 `doc_tools.record_research_report`，kind=research。"""
    tree = ast.parse(_DOC_TOOLS.read_text(encoding="utf-8"))
    port = _function_node(tree, "record_research_report")
    assert port is not None, "`doc_tools.record_research_report` 不见了（写口被搬走/改名）"
    assert _direct_write_tables(port) == {"documents"}, sorted(_direct_write_tables(port))
    # kind 不是手写的字面量：它读 schema 的唯一登记处
    assert S.RESEARCH_DOC_KIND == "research", S.RESEARCH_DOC_KIND
    assert "RESEARCH_DOC_KIND" in ast.unparse(port), (
        "`record_research_report` 的 kind 不读 `schema.RESEARCH_DOC_KIND` ⇒ "
        "研究稿那一档可能被写死成第二份口径")
    # D 真的走到这个写口（不是"写口在盘上、D 从不调它"）
    wr = _WRITE_REPORT.read_text(encoding="utf-8")
    assert "record_research_report" in wr, "`write_report` 没有引用研究稿写口"
    assert "record_research_report(" in wr, "`write_report` 没有调用研究稿写口"
    # 正控：D 自己的实现包里不许再长第二处 `tx.upsert("documents")`
    for py in sorted((_SRC / "agent_d").glob("*.py")):
        got = _direct_write_tables(ast.parse(py.read_text(encoding="utf-8")))
        assert "documents" not in got, (
            f"{py.name} 里出现了第二处 documents 写点（应只经框架写口）")


# ---------------------------------------------------------------- b 反真空（摘 documents）


def test_b_removing_documents_from_either_layer_turns_a_red() -> None:
    """b：把任一层里的 `documents` 摘掉 ⇒ 判据本体必红（两个方向各一次）。"""
    caps, specs = _caps_sets(), _spec_sets()
    # 前提：live 是绿的（否则下面的"红"可能来自别处，反真空就成了假证明）
    assert _two_layer_problems(caps, specs) == [], _two_layer_problems(caps, specs)

    caps_missing = {**caps, "D": caps["D"] - {"documents"}}
    bad = _two_layer_problems(caps_missing, specs)
    assert bad, "从 capabilities 层摘掉 documents，判据没红 ⇒ 它没在读派生层"
    assert any("capabilities 层" in row and "documents" in row for row in bad), bad
    assert any("!=" in row for row in bad), bad

    specs_missing = {**specs, "D": specs["D"] - {"documents"}}
    bad = _two_layer_problems(caps, specs_missing)
    assert bad, "从 specs 层摘掉 documents，判据没红 ⇒ 它没在读声明层"
    assert any("specs 层" in row and "documents" in row for row in bad), bad

    both_missing = {**caps, "D": caps["D"] - {"documents"}}
    bad = _two_layer_problems(both_missing, specs_missing)
    assert bad, "两层都摘掉 documents，判据没红 ⇒ 它是恒真的"
    # 正控：两层都补回 documents ⇒ 同一函数不再报（红不是来自别处）
    assert _two_layer_problems(
        {**caps, "D": caps["D"] | {"documents"}},
        {**specs, "D": specs["D"] | {"documents"}},
    ) == []


# ---------------------------------------------------------------- c 正控（别角色的写集没被动）


def _golden_write_sets() -> dict[str, frozenset[str]]:
    golden = json.loads(_GOLDEN.read_text(encoding="utf-8"))
    return {str(r): frozenset(str(t) for t in (row.get("write_set") or ()))
            for r, row in golden.get("roles", {}).items()}


def _other_role_diffs(
    live: dict[str, frozenset[str]],
    frozen: dict[str, frozenset[str]],
    *,
    skip: tuple[str, ...] = ("D",),
) -> list[str]:
    """判据本体：除 `skip` 外，每个角色的写集与冻结快照的差（空 = 逐角色 diff 为空）。"""
    bad: list[str] = []
    for role in sorted(set(live) | set(frozen)):
        if role in skip:
            continue
        got, want = live.get(role, frozenset()), frozen.get(role, frozenset())
        if got != want:
            bad.append(f"[{role}] 现盘 {sorted(got)} != 冻结 {sorted(want)}")
    return bad


def test_c_the_other_roles_write_sets_are_untouched() -> None:
    """c：别的角色的写集没被动（逐角色与冻结快照比），且比较函数会看见变化。"""
    live = _caps_sets()
    frozen = _golden_write_sets()
    assert frozen.get("D") is not None, "冻结快照里没有 D 那一格（快照结构变了）"
    # 前提：D 之外的角色都在快照里（少一个 ⇒ 下面的"diff 为空"只是没比）
    assert set(live) - {"D"} <= set(frozen), sorted(set(live) - set(frozen))
    assert _other_role_diffs(live, frozen) == [], _other_role_diffs(live, frozen)

    # 负控：改坏快照里另一个角色 ⇒ 同一个函数必须报出来（不是恒真）
    doctored = {**frozen, "A": frozen["A"] - {"literature"}}
    assert _other_role_diffs(live, doctored), "改坏快照里的 A，比较函数没报 ⇒ 它是恒真的"
    # 负控②：D 自己那一格被跳过（它正是本笔要改的），别的角色不改
    assert _other_role_diffs({**live, "D": live["D"] - {"documents"}}, frozen) == []


if __name__ == "__main__":          # pragma: no cover - 手工跑这一份时用
    raise SystemExit(pytest.main([__file__, "-q"]))
