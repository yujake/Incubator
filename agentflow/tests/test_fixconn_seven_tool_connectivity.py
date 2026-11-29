"""7 件通用写口的连通性判据（fs.delete / fs.edit / fs.move / fs.write ·
table.create / table.delete / table.update）。

## 为什么有这一个文件

来源是横切审计：`temp/audit-cross/tools_matrix.md` 把 127 件逐件过了一遍，
其中 7 件记 `未达`（"提示词/角色设计与真身能力矛盾，会改变模型行为"）：

| 工具 | 审计那一行的理由（逐字摘） |
|---|---|
| `fs.write` / `fs.edit` | C 面有，而 C 的 `#10 手` 说"数据面写是结构禁止的"、`#3 边界` 漏了这两条写口 |
| `fs.delete` / `fs.move` | L 面有，但 L 只写 `code/formal/` 与 experiments；删文件不在交付链上 |
| `table.create` / `table.update` / `table.delete` | L 面有，但 `specs/l.py` 的写集只有 experiments；"不许自己动台账"与"手：增删改数据"互斥 |

三种修法各有一条判据（本文件的 a–e 与施工单逐条对应）：

- a 每一件：面内每个角色都能在渲染面里读到用法（什么时候用 · 落到哪 · 被什么拒），
  或者那件根本不在这个角色面上（`for_role` 现算）；
- b 反真空：删掉某一件的用法那一行 ⇒ a 当场红；
- c C 的 `#3` / `#10` 与真身一致（合并后应满足的形态：与 `fix-cross-gate` 那一路
  的改动同形 —— 见 `tests/test_fixcross_c_l_table_formal_shared_partners.py` 的 g）；
- d L 的写集与教法一致（面内每件写工具在教法里都有落点约束）；
- e 反真空：把越界的写口塞回 L 的面 ⇒ d 红；
- 另加 f：7 件三格（有教 / 有实现 / 设计=实现）现算，任一件仍不及格就红；
- g：彩排——教法里点名的后果码，真跑一次必须真给那个码（教法说的 == 真身给的）。

三态纪律：每一条都先断言读数拿得到（面非空、行非空、`kind` 真有），
"读不到"不许折成"通过"。
"""
from __future__ import annotations

import dataclasses
import pathlib
import re
import tempfile
from typing import Any, Iterator, Sequence

import pytest

from agentflow import agent_prompts as AP
from agentflow import capabilities as CAP
from agentflow import conductor as CD
from agentflow import leanscope as LS
from agentflow import schema as S
from agentflow.store import Store
from agentflow.tools import build_registry
from agentflow.tools import fs_tools as FT
from agentflow.tools import table_tools as TT

#: 审计点名的那 7 件（顺序与 `tools_matrix.md` 的编号一致）。
SEVEN: tuple[str, ...] = (
    "fs.delete", "fs.edit", "fs.move", "fs.write",
    "table.create", "table.delete", "table.update",
)

#: 全部角色（含主控）。从 `schema` 现算：手抄名单会让新角色自动漏过。
ALL_ROLES: tuple[str, ...] = tuple(S.ROLES) + (S.CONDUCTOR_ROLE,)

#: 用法那一行的三段（`agent_prompts.write_usage_lines` 的排版口径）。
#: 判据要求三段齐：只说"有这么一件"（名字）或只说"能干什么"都不算教了用法。
_USAGE_MARKS: tuple[str, ...] = ("什么时候用", "落到", "拒")


# ============================================================ 夹具与读数


@pytest.fixture()
def env(tmp_path: pathlib.Path) -> Iterator[dict[str, Any]]:
    """生产装配 + 空工作区（`strict=True`，与 `host.py` 那条装配同形）。

    Lean 必须是开着的：L 只在开档存在（`leanscope.LEAN_ONLY_ROLES`），关着时本文件
    有一半判据会在空集上真空通过。套件基线钉的是开档（`conftest.py` 导入期那行），
    这里再断一次 —— 不靠"基线恰好是这样"。
    """
    assert LS.lean_on() is True, (
        "这一套判据要 Lean 开着（L 只在开档存在）；套件基线见 conftest.py 导入期那行")
    root = tmp_path / "ws"
    store = Store(root)
    store.init()
    build = build_registry(store=store, workspace_root=root, strict=True)
    yield {"build": build, "registry": build.registry, "store": store, "root": root}


def _face(registry: Any, role: str) -> set[str]:
    """某个角色的实测工具面（`for_role` 现算，不读声明）。"""
    return {str(spec.name) for spec in registry.for_role(role)}


def _holders(registry: Any, tool: str) -> list[str]:
    return [role for role in ALL_ROLES if tool in _face(registry, role)]


def _prompt(registry: Any, role: str) -> str:
    return AP.system_prompt(role, registry=registry)


def _usage_lines(text: str, tool: str) -> list[str]:
    """渲染面里"点名了这件工具、且三段齐"的那几行（空清单 = 没教用法）。"""
    hits: list[str] = []
    for line in text.splitlines():
        if tool not in line:
            continue
        if all(mark in line for mark in _USAGE_MARKS):
            hits.append(line.strip())
    return hits


def _unwrapped(fn: Any) -> Any:
    """剥掉 `functools.partial` / 装饰器 wrapper，拿到最内层真身（与审计探针同一口径）。"""
    seen = 0
    while seen < 12:
        nxt = getattr(fn, "func", None) or getattr(fn, "__wrapped__", None)
        if nxt is None:
            break
        fn = nxt
        seen += 1
    return fn


def _handler_at(spec: Any, root: pathlib.Path) -> str:
    """handler 的 `file:line`；不可定位时返回空串（空串 = 三格里的"有实现"那一格红）。"""
    try:
        code = _unwrapped(spec.handler).__code__
    except AttributeError:
        return ""
    path = pathlib.Path(code.co_filename)
    try:
        rel = path.resolve().relative_to(root.resolve())
    except Exception:  # noqa: BLE001 —— 不在仓库里也算定位不到（不当成通过）
        return ""
    target = root / rel
    if not target.exists():
        return ""
    lines = target.read_text(encoding="utf-8").splitlines()
    if not (1 <= code.co_firstlineno <= len(lines)):
        return ""
    return f"{rel.as_posix()}:{code.co_firstlineno}"


def _call(registry: Any, tool: str, role: str, task: str,
          args: dict[str, Any], *, instance: str = "") -> Any:
    """以某个实例身份真调一次（与 `agent_loop.py` 的工具调用点同形）。"""
    kw = {"instance": instance} if instance else {}
    with CD.calling_as(task, role, **kw):
        return registry.call(tool, role=role, **args)


def _kind_of(result: Any) -> str:
    return str((getattr(result, "meta", {}) or {}).get("kind") or "")


# ============================================================ a：有教（或不在面内）


def test_a_every_face_tool_teaches_its_usage_in_three_segments(env: dict[str, Any]) -> None:
    """a：7 件每一件 —— 面内每个角色都能在渲染面里读到用法（三段齐）。

    为什么判"三段齐"而不是"名字出现过"：工具行是三段式自动清单，它逐件都出现，
    却只说"有这么一件"（审计那 7 件里有 5 件对 7 个角色只到这一档）。三段是
    "什么时候该用 / 落到哪个路径或哪张表 / 被什么拒"——缺任何一段，模型知道有这个键，
    不知道什么时候该按、按错了会怎样。
    """
    registry = env["registry"]
    problems: list[str] = []
    for tool in SEVEN:
        holders = _holders(registry, tool)
        assert holders, f"{tool} 在 {list(ALL_ROLES)} 里一个角色面上都没有 ⇒ 这条判据空转"
        for role in holders:
            if not _usage_lines(_prompt(registry, role), tool):
                problems.append(f"{role} 面内有 {tool}，渲染面里读不到三段齐的用法")
    assert problems == [], problems


def test_b_anti_vacuum_one_missing_segment_turns_a_red(env: dict[str, Any],
                                                      monkeypatch: pytest.MonkeyPatch) -> None:
    """b：反真空 —— 把某一件的用法删掉（或删掉"拒"那一段），a 必须红。

    两端都钉：整件摘掉 ⇒ 红；只删"被什么拒"那一段 ⇒ 也红。只测第一端会让
    "把一行写成 `- fs.delete：什么时候用 —— 删草稿；落到 —— 你自己那一侧`"
    这种半截教法照样绿。
    """
    registry = env["registry"]
    # 端一：整件摘掉（`_WRITE_USAGE_BODY` 里没有它 ⇒ 那一行不印）
    monkeypatch.delitem(AP._WRITE_USAGE_BODY, "fs.delete")
    text = _prompt(registry, "A")
    assert _usage_lines(text, "fs.delete") == [], "整行删掉之后 a 仍能读到用法 ⇒ a 读的是别处"
    assert "fs.delete" in text, "这一行该只影响用法段，不该把工具名从整个渲染面拿掉"
    # 端二：只留"什么时候用 + 落到"（缺"被什么拒"那一段）
    monkeypatch.setitem(AP._WRITE_USAGE_BODY, "fs.delete",
                        "什么时候用 —— 删一份自己的草稿；落到 —— 你自己那一侧")
    text = _prompt(registry, "A")
    assert _usage_lines(text, "fs.delete") == [], "缺了『被什么拒』仍然算教了用法 ⇒ 三段判据没牙"


# ============================================================ c：C 的写面（合并后形态）


def _c_write_face_problems(registry: Any) -> list[str]:
    """C 的 `#3` 边界 / `#10 手` / 实测面三处是否同一口径（合并后应满足的形态）。

    与 `fix-cross-gate` 那一路同形：`specs/c.py` 的 #3 与 #10 是那一路改的，
    本函数不重写它们的正文，只量"合并之后这三处对不对得上"。

    ## 量的是哪两份（判据只认落盘的那两份，不认我的注释）

    - 渲染面（`#3 边界`）：`AP.system_prompt("C")` 里那一行 —— 它决定模型读到什么；
    - 声明面（`#10 手`）：`specs/c.py::SPEC.local_notes["手"]`。这一格渲染时取的是
      `agent_prompts.FACULTY_LOCAL[("C","手")]` 那份副本（两处必须逐字相等，
      `tests/test_agent_spec_reconciliation.py` 守着）。副本那一半在 `fix-cross-gate`
      的段里，本判据不重复断言它（见 `temp/fixconn/REPORT.md` §② P-1：留给人合并）。
    """
    from agentflow.specs import builtin_specs

    problems: list[str] = []
    text = _prompt(registry, "C")
    face = _face(registry, "C")
    # ① 实测面：C 拿得到两个 fs 写口，一件表写口都拿不到（只读剥离）。
    if not {"fs.write", "fs.edit"} <= face:
        problems.append(f"C 的面里没有 fs.write / fs.edit：{sorted(face)}")
    leaked = sorted(n for n in face if n.startswith(("table.create", "table.update", "table.delete")))
    if leaked:
        problems.append(f"C 的面里出现了表写口：{leaked}")
    # ② #10（声明面）：不许再有绝对句；四个写口与落点要点名。
    spec = builtin_specs()["C"]
    hand = str(dict(spec.local_notes).get("手") or "")
    if not hand:
        problems.append("C 的 SPEC.local_notes 里没有『手』这一格（#10 的声明面读不到）")
    else:
        if "数据面写是结构禁止的" in hand:
            problems.append("C 的 #10 仍写『数据面写是结构禁止的』—— 与它自己的四个写口相反")
        for name in ("analysis.register_report", "analysis.edit_report", "fs.write", "fs.edit"):
            if name not in hand:
                problems.append(f"C 的 #10 没点名自己的写口 {name}")
        if "c-analysis" not in hand:
            problems.append("C 的 #10 没说落点 `manuscripts/C/c-analysis-<号>.md`")
    # ③ #3 边界（渲染面）：可写面要列 fs.write / fs.edit 与落点。
    boundary = [line for line in text.splitlines()
                if "你是只读角色" in line and "fs.write" in line]
    if not boundary:
        problems.append("C 的 #3 边界里读不到 fs.write / fs.edit（写口又被漏掉了）")
    elif "c-analysis" not in boundary[0]:
        problems.append("C 的 #3 边界点了 fs.write 却没说落到 `c-analysis-<号>`")
    elif "受控拒" not in boundary[0]:
        problems.append("C 的 #3 边界点了 fs.write 却没说被什么拒（缺第三段）")
    return problems


def test_c_c_write_face_matches_the_gate(env: dict[str, Any]) -> None:
    """c：C 的 `#3` / `#10` 与真身一致（合并后应满足的形态）。

    真身三件（`fs_tools.c_manuscript_refusal` + `tools/base` 的只读剥离）：
      ① C 写自己登记过的 `manuscripts/C/c-analysis-<号>.md` 放行；
      ② 写另一个实例登记过的那一份 ⇒ `c_may_only_write_its_own_manuscript`；
      ③ 数据表写口在只读剥离里一件都拿不到。
    教法两件（`specs/c.py` 的 #3 与 #10）：不许再说"数据面写是结构禁止的"，
    并把四个写口与它们的落点点名。
    """
    registry = env["registry"]
    store = env["store"]
    problems = _c_write_face_problems(registry)

    from agentflow.agent_c._support import AnalysisReport
    own = AnalysisReport(kind="proof_chain", summary="判据", markdown="# 我自己\n")
    own_rel = str(own.persist(store, actor="agent-C-C1")["markdown_path"])
    other = AnalysisReport(kind="paths", summary="别人", markdown="# 别人\n")
    other_rel = str(other.persist(store, actor="agent-C-C2")["markdown_path"])
    _call(registry, "fs.read", "C", "t-000101", {"path": own_rel}, instance="C1")
    ok = _call(registry, "fs.write", "C", "t-000101",
               {"path": own_rel, "content": "# 改后\n", "overwrite": True}, instance="C1")
    if not ok.ok:
        problems.append(f"C 写自己登记过的那一份被拒了（真身与 #3 的反面）：{ok.error}")
    _call(registry, "fs.read", "C", "t-000101", {"path": other_rel}, instance="C1")
    no = _call(registry, "fs.write", "C", "t-000101",
               {"path": other_rel, "content": "# 抢写\n", "overwrite": True}, instance="C1")
    if no.ok or _kind_of(no) != FT.C_OWN_MANUSCRIPT_KIND:
        problems.append(f"C 写别人的那一份没有被受控拒（kind={_kind_of(no)!r}）")
    lk = _call(registry, "table.create", "C", "t-000101",
               {"table": "experiments", "row": {"claim": "x"}})
    if lk.ok or _kind_of(lk) != "role_denied":
        problems.append(f"C 调 table.create 没有被面拒绝（kind={_kind_of(lk)!r}）")
    assert problems == [], problems


# ============================================================ d / e：L 的写集与教法


def _l_write_face_problems(registry: Any) -> list[str]:
    """d：L 的写集（`experiments`）与它的教法/面三处一致。

    三段：
      ① 面：7 件通用写口一件都不在 L 面上（它们能把 experiments 之外的东西写掉）；
      ② 教法：L 的渲染面点名这 7 件"都不在你面上"，并写清它真正的两条写路；
      ③ 写集：`capabilities.WRITE_SETS["L"] == {"experiments"}`，而落在盘/表上的
         写副作用只有 `formal.formalize` / `formal.record` 两件 —— 写集与面同口径。
    """
    problems: list[str] = []
    face = _face(registry, "L")
    leaked = sorted(face & set(SEVEN))
    if leaked:
        problems.append(f"L 面内仍有通用写口：{leaked}（越界的写口必须摘掉）")
    text = _prompt(registry, "L")
    line = next((ln for ln in text.splitlines() if "你没有通用写口" in ln), "")
    if not line:
        problems.append("L 的渲染面里没写『你没有通用写口』⇒ 面内缺件没有解释（会被读成漏接线）")
    else:
        missing = [n for n in SEVEN if n not in line]
        if missing:
            problems.append(f"L 的『没有通用写口』那一句漏点名：{missing}")
        for name in ("formal.formalize", "formal.record"):
            if name not in line:
                problems.append(f"L 的『没有通用写口』没说清它真正的写路 {name}")
    write_set = set(CAP.WRITE_SETS.get("L", ()))
    if write_set != {"experiments"}:
        problems.append(f"L 的写集该只有 experiments，实际 {sorted(write_set)}")
    # 面内落在盘/表上的写副作用只有两件 formal.*（`conductor.*` / `program.stop` 是簿记与进程，
    # 不落盘/表行，所以按"写的是产物还是簿记"分：这一条只量产物那一档）。
    product_writers = sorted(
        spec.name for spec in registry.for_role("L")
        if str(getattr(spec, "side_effect", "")) == "write_local"
        and str(getattr(spec, "name", "")).startswith("formal."))
    if product_writers != ["formal.formalize", "formal.record"]:
        problems.append(f"L 面内往盘/表落产物的写口变了：{product_writers}")
    return problems


def test_d_l_write_set_and_teaching_agree(env: dict[str, Any]) -> None:
    """d：L 的写集与教法一致（面内每件写工具在教法里都有落点约束）。"""
    problems = _l_write_face_problems(env["registry"])
    assert problems == [], problems


def test_d2_l_keeps_its_eyes_when_its_hands_are_taken_away(env: dict[str, Any]) -> None:
    """d 的反真空另一半：收掉写口不许把 L 的读面一起收掉。

    没有这一条，把 L 的工具面清空也能让 d 变绿 —— 那不是"写集与教法一致"，
    那是"L 什么都做不了"。
    """
    face = _face(env["registry"], "L")
    for keep in ("fs.list", "fs.read", "fs.search", "fs.stat",
                 "table.list", "table.get", "table.count", "table.schema", "table.search"):
        assert keep in face, f"L 的读口 {keep} 被顺手收掉了（反真空）"
    for keep in ("formal.formalize", "formal.check_formal", "formal.record"):
        assert keep in face, f"L 的 {keep} 不在面上 ⇒ 写面被删空，不是「写集与教法一致」"


def test_e_anti_vacuum_putting_the_write_face_back_turns_d_red(
        env: dict[str, Any], tmp_path: pathlib.Path,
        monkeypatch: pytest.MonkeyPatch) -> None:
    """e：反真空 —— 把越界的写口塞回 L 的面，d 必须红。

    做法是把两处声明过滤器摘掉（`fs_tools` / `table_tools` 的 `_effective_roles` 原样返回），
    再用同一个 store 重新装配一次。如果塞回去之后 d 仍然绿，说明 d 量的是别的东西。
    """
    def _no_filter(base: Any, injected: Sequence[str]) -> tuple[str, ...]:
        return tuple(injected)

    monkeypatch.setattr(FT, "_effective_roles", _no_filter)
    monkeypatch.setattr(TT, "_effective_roles", _no_filter)
    again = build_registry(store=env["store"], workspace_root=env["root"], strict=True)
    face = _face(again.registry, "L")
    back = sorted(face & set(SEVEN))
    assert back == sorted(SEVEN), f"塞回之后 L 面上不是 7 件：{back}"
    problems = _l_write_face_problems(again.registry)
    assert problems, "把 7 件写口塞回 L 的面之后 d 仍然绿 ⇒ d 没有牙"


# ============================================================ f：7 件三格复算


def _three_cells(env: dict[str, Any]) -> list[dict[str, Any]]:
    """7 件逐件的三格现算（与审计 `probe_wiring.py` 同一个口径，只是不落盘）。"""
    registry = env["registry"]
    repo = pathlib.Path(__file__).resolve().parents[2]
    rows: list[dict[str, Any]] = []
    for tool in SEVEN:
        spec = registry.get(tool)
        holders = _holders(registry, tool)
        handler = _handler_at(spec, repo)
        five = {
            "summary": bool(str(getattr(spec, "summary", "") or "").strip()),
            "params": (getattr(spec, "params", None) or {}).get("properties") is not None,
            "returns": bool(str(getattr(spec, "returns", "") or "").strip()),
            "scenario": bool(str(getattr(spec, "scenario", "") or "").strip()),
            "example": bool(str(getattr(spec, "example_code", "") or "").strip()),
        }
        declared = {str(r) for r in getattr(spec, "roles", ())}
        taught = all(_usage_lines(_prompt(registry, role), tool) for role in holders)
        rows.append({
            "tool": tool,
            "holders": holders,
            "handler": handler,
            "five_cells": five,
            "declared_is_face": declared == set(holders),
            "declared": sorted(declared),
            "taught": taught,
            "verdict": ("✓" if (handler and all(five.values()) and declared == set(holders)
                                and taught) else "✗"),
        })
    return rows


def test_f_seven_tools_three_cell_table_has_no_cross(env: dict[str, Any]) -> None:
    """f：7 件三格复算 —— 任一件仍不及格就红（收口后应 0 件不及格）。

    三格 = 有教（面内每个角色都读得到用法）· 有实现（handler 可定位 + 五格非空）·
    设计=实现（声明角色 == 实测面）。所谓不及格，就是审计那一行「叉」的定义：
    "提示词/角色设计与真身能力矛盾"。所以这一条的绿等价于审计那 7 行可以改记合格。
    """
    rows = _three_cells(env)
    bad = [r for r in rows if r["verdict"] != "✓"]
    detail = [
        f"{r['tool']}: handler={r['handler']!r} 五格={r['five_cells']} "
        f"声明={r['declared']} 面={r['holders']} 有教={r['taught']}"
        for r in bad
    ]
    assert bad == [], "三格仍有 ✗：\n" + "\n".join(detail)


# ============================================================ g：彩排（教法 == 真身）


#: (工具, 角色, 实例, 参数, 真身必须给的受控码)。每个码都必须也在该角色的用法那一行里出现
#: —— 这一条判的正是"教法说的后果 == 真身给的后果"，两端缺一端就不成立。
REHEARSAL: tuple[tuple[str, str, str, dict[str, Any], str], ...] = (
    ("fs.write", "A", "", {"path": "data/literature.json", "content": "{}"},
     "reserved_framework_ledger"),
    ("fs.write", "A", "", {"path": "work/B/x.md", "content": "x"},
     "not_your_role_directory"),
    ("fs.write", "A", "", {"path": "manuscripts/B/b-proof-000001.md", "content": "# x\n"},
     "reserved_framework_artifact"),
    ("fs.edit", "A", "", {"path": "data/literature.json", "old_string": "a", "new_string": "b"},
     "reserved_framework_ledger"),
    ("fs.delete", "A", "", {"path": "data", "recursive": True}, "reserved_framework_ledger"),
    ("fs.delete", "A", "", {"path": ".", "recursive": True}, "refuse_root"),
    ("fs.move", "A", "", {"src": "data/literature.json", "dst": "out/lit.json"},
     "reserved_framework_ledger"),
    ("fs.move", "A", "", {"src": "notes/afree.txt", "dst": "../逃出去.txt"}, "path_denied"),
    ("table.create", "E", "", {"table": "statements",
                               "row": {"statement_full": "假的", "proof_text": "假的"}},
     "statements_are_registered_by_b"),
    ("table.create", "E", "", {"table": "relations",
                               "row": {"relation_id": "rel-000001",
                                       "concept_ids": ["000000"], "description": "x",
                                       "lit_id": "000000"}},
     "hand_filled_id"),
    ("table.update", "E", "", {"table": "statements", "id": "000000",
                               "patch": {"status": "active"}},
     "statements_are_registered_by_b"),
    ("table.update", "B", "", {"table": "statements", "id": "000000",
                               "patch": {"proof_text": "换正文"}},
     "direct_write_refused"),
    ("table.delete", "E", "", {"table": "research_questions", "id": "000000"},
     "research_questions_are_proposed_by_action"),
)


def test_g_rehearsed_refusals_are_the_ones_the_teaching_names(env: dict[str, Any]) -> None:
    """g：彩排 —— 每一条"被什么拒"都真跑一次，且那个码就写在该角色的用法那一行里。

    两端都要：真给这个码（教法不是空话）＋ 用法行里真有这个码（判据读的是教法，
    不是我自己知道结果）。`table.create` 的 `formal_evidence_via_record` 单独一档，
    因为它要一行载荷合法的 experiments（见 `test_g2`）。
    """
    registry = env["registry"]
    root: pathlib.Path = env["root"]
    root.joinpath("notes").mkdir(parents=True, exist_ok=True)
    root.joinpath("notes", "afree.txt").write_text("x\n", encoding="utf-8")
    problems: list[str] = []
    for tool, role, instance, args, want in REHEARSAL:
        got = _call(registry, tool, role, "t-000201", args, instance=instance)
        kind = _kind_of(got)
        if got.ok or kind != want:
            problems.append(f"{role} {tool} 期望拒 {want!r}，实得 ok={got.ok} kind={kind!r}")
        line = " ".join(_usage_lines(_prompt(registry, role), tool))
        if want not in line:
            problems.append(f"{tool} 的用法行里没写它真会给的那个码 {want!r}（教法漏了后果）")
    assert problems == [], problems


def test_g2_formal_evidence_is_refused_exactly_where_the_teaching_says(env: dict[str, Any]) -> None:
    """g2：`experiments` 的 `method="formal"` —— 真身拒、教法点名同一个码。

    这一格是两条路的交汇：`fix-cross-gate` 加的载荷闸（`_formal_evidence_refusal`）与
    本文件收掉 L 通用写口之后的那一侧。两道都拦得住，判据量的是教法说的是哪一句。
    """
    registry = env["registry"]
    row = {"claim": "彩排", "claim_key": "彩排", "method": "formal",
           "evidence_kind": "proof", "result": "supports", "negation_kind": "not_proved",
           "verifier_output": "fake", "verifier_subject_key": "probe",
           "code_path": "code/formal/probe.lean", "code_hash": "0" * 64}
    got = _call(registry, "table.create", "E", "t-000202",
                {"table": "experiments", "row": row})
    assert not got.ok, "method=\"formal\" 经通用写口落盘了（形式化证据的伪造面又开了）"
    assert _kind_of(got) == "formal_evidence_via_record", got.meta
    line = " ".join(_usage_lines(_prompt(registry, "E"), "table.create"))
    assert "formal_evidence_via_record" in line, (
        "教法没点名 formal_evidence_via_record ⇒ 模型被拒时不知道这是设计而不是故障")
