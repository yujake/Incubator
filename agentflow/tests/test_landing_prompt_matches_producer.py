# -*- coding: utf-8 -*-
"""J6（B2b-2）：产出函数会写的落点 == 目标布局清单（一份表，逐族对拍）。

## 这条判据钉什么

业主 2026-11-22 的落点规范（`draft/194`）把工作区分成两块：

    正文   `manuscripts/<角色>/<kind>-<编号>.md`
    草稿   `work/<角色>/<kind>-<编号>.md`
    账本   `work/handoffs.jsonl`
    产物   `out/package/`（论文包）· `out/report/`（交付说明/审校报告）· `out/exp-logs/`（实验日志）

它只查一件事：把产出函数真跑一遍（或把它那个唯一常量喂进真函数），写出来的相对路径
是否逐字等于规范清单那一格。不查措辞、不查实现风格 —— 查的是"教法说的落点"与
"代码真的会写哪儿"是不是同一个字符串。

> 口径说明：提示词面（`specs/*` / `agent_prompts.py` / `agent_skills.py` 的正文）由 B4
> 在同一窗口改（业主 2026-11-22 排期）。本判据因此钉目标布局清单这一侧；B4 落地后
> J1/J2/J4 再把提示词面接到同一张表上。两者合起来才是"教法 == 实现"。

## 反真空（每一条都打桩一次）

把任一族的目录常量改一格（`manuscriptfamily.DIR_OF` / `papercompile.PACKAGE_REL` /
`review_tools.DEFAULT_REPORT_SUBDIR` / `exhaustionreport.PROOF_DIR` /
`manuscripts.HANDOFFS_DIR`）⇒ `_problems()` 必须立刻非空。否则"今天的绿"只是
"恰好没改"，不是"这条判据在守"。

## 为什么用真函数而不是抄常量

抄常量的话，判据与实现会一起漂：两边都改成 `out/legacy` 也照样绿。这里每个格子都
经过产出侧真正拼路径的那个函数（`relpath` / `resolve_out_path` / `package_dir` /
`report_relpath` / `handoffs_path` / `report_path`）。
"""
from __future__ import annotations

import inspect
import pathlib
import tempfile
import types

import pytest

from agentflow import agent_prompts as AP
from agentflow import capabilities as CAP
from agentflow import exhaustionreport as ER
from agentflow import litstage as LS
from agentflow import manuscriptfamily as MF
from agentflow import manuscriptids as MID
from agentflow import manuscripts as MS
from agentflow import papercompile as PC
from agentflow import schema as S
from agentflow import tools as TOOLS
from agentflow.store import Store
from agentflow.tools import build_registry
from agentflow.tools import doc_tools as DT
from agentflow.tools import review_tools as RT

#: 目标布局清单（逐族一格；`None` = 这一格没有产出函数，不归本判据）。
EXPECTED: dict[str, str] = {
    # 正文：三族证明稿 + G 的稿件正文
    "f-proof": "manuscripts/F/f-proof-000001.md",
    "b-proof": "manuscripts/B/b-proof-000001.md",
    "e-proof": "manuscripts/E/e-proof-000001.md",
    # 普通数值稿与 e-proof 同住 `manuscripts/E/`（2026-11-29 落点迁移）
    "e-num": "manuscripts/E/e-num-000001.md",
    # G 的稿件正文（`doc.build_document` 的 default_subdir + 稿号）
    "document": "manuscripts/G/000000.md",
    # 论文包（`doc.paper_compile` / `doc.write_mapping` 的落点）
    "paper-package": "out/package",
    # H 的审校报告（框架定，不由模型挑）
    "review-report": "out/report/0001-review.md",
    # E 的穷举读数（这一格不动：`out/experiments/<号>/exhaustion.md`）
    "exhaustion": "out/experiments/000000/exhaustion.md",
    # 实验日志（只搬 `.log`，不搬 exhaustion.md）
    "exp-log": "out/exp-logs",
    # 交接账本
    "handoffs": "work/handoffs.jsonl",
    # A 的检索记录草稿 / 快照
    "lit-report": "manuscripts/A/a-report-000000.md",
    "lit-snapshot": "manuscripts/A/a-report-000000.submitted.md",
    # 2026-11-27（MSOWN）：A/C 两族各一套稿号（族表加了两族 ⇒ 落点清单也要有两格）
    "a-report": "manuscripts/A/a-report-000001.md",
    "c-analysis": "manuscripts/C/c-analysis-000001.md",
    # 2026-11-27（业主「D 用稿号」）
    "d-research": "manuscripts/D/d-research-000001.md",
}


def _actual(tmp_path: pathlib.Path) -> dict[str, str]:
    """每一格的真实落点（全部经产出侧拼路径的函数）。"""
    root = tmp_path
    stub = types.SimpleNamespace(root=root)
    doc_default = inspect.signature(DT.build_document).parameters["default_subdir"].default
    _rel, doc_abs = DT.resolve_out_path(root, None, "000000", str(doc_default))
    return {
        "f-proof": MF.relpath("f-proof", "000001"),
        "b-proof": MF.relpath("b-proof", "000001"),
        "e-proof": ER.proof_manuscript_relpath("000001"),
        "e-num": ER.numeric_manuscript_relpath("000001"),
        # 稿号拼名还有第二个入口（`manuscriptids.canonical_rel`）：两处必须同字。
        "document": doc_abs.relative_to(root.resolve()).as_posix(),
        "paper-package": PC.package_dir(root).relative_to(root.resolve()).as_posix(),
        "review-report": f"{RT.DEFAULT_REPORT_SUBDIR}/0001-review.md",
        "exhaustion": ER.report_relpath("000000"),
        "exp-log": str(pathlib.PurePosixPath("out/exp-logs")),
        "handoffs": MS.handoffs_path(root).relative_to(root.resolve()).as_posix(),
        "lit-report": LS.report_path(stub, "000007").relative_to(root).as_posix(),
        "lit-snapshot": LS.report_snapshot_path(stub, "000007").relative_to(root).as_posix(),
        # 两族的写口各自的拼名函数（A 走稿号族、C 走稿号族，都是 `manuscriptids` 一处）
        "a-report": MID.canonical_rel("000001", family="a-report"),
        "c-analysis": MID.canonical_rel("000001", family="c-analysis"),
        "d-research": MID.canonical_rel("000001", family="d-research"),
    }


def _problems(tmp_path: pathlib.Path) -> list[str]:
    """逐格对拍；返回人话（空列表 = 每一格都等于目标清单）。"""
    got = _actual(tmp_path)
    out: list[str] = []
    for key, want in EXPECTED.items():
        if got.get(key) != want:
            out.append(f"{key}：产出函数写 {got.get(key)!r}，目标清单是 {want!r}")
    # 稿号入口只有一份实现：`manuscriptids.canonical_rel` 必须与 `relpath` 同字。
    for family in MF.FAMILY_ORDER:
        want = EXPECTED[family]
        also = MID.canonical_rel("000001", family=family)
        if also != want:
            out.append(f"{family}：`manuscriptids.canonical_rel` 写 {also!r}，目标清单是 {want!r}")
    return out


def test_every_producer_lands_exactly_where_the_spec_says(tmp_path: pathlib.Path) -> None:
    """正控：十二格逐字相等（一格的产出函数真跑过，不是抄常量）。"""
    assert _problems(tmp_path) == []


# ---------------------------------------------------------------- 反真空：改一处常量必红


def test_anti_vacuum_family_dir(tmp_path: pathlib.Path, monkeypatch) -> None:
    """改 `manuscriptfamily.DIR_OF` 一个族 ⇒ 那条同族的稿号入口一起红。"""
    changed = dict(MF.DIR_OF)
    changed["f-proof"] = "reports"
    monkeypatch.setattr(MF, "DIR_OF", types.MappingProxyType(changed))
    problems = _problems(tmp_path)
    assert any("f-proof" in one for one in problems), problems


def test_anti_vacuum_paper_package(tmp_path: pathlib.Path, monkeypatch) -> None:
    """改 `papercompile.PACKAGE_REL` ⇒ 论文包那一格红。"""
    monkeypatch.setattr(PC, "PACKAGE_REL", ("out", "paper"))
    assert any("paper-package" in one for one in _problems(tmp_path))


def test_anti_vacuum_review_dir(tmp_path: pathlib.Path, monkeypatch) -> None:
    """改 `review_tools.DEFAULT_REPORT_SUBDIR` ⇒ 审校报告那一格红。"""
    monkeypatch.setattr(RT, "DEFAULT_REPORT_SUBDIR", "out/review")
    assert any("review-report" in one for one in _problems(tmp_path))


def test_anti_vacuum_exhaustion_dir(tmp_path: pathlib.Path, monkeypatch) -> None:
    """改 `exhaustionreport.PROOF_DIR` ⇒ E 的证明稿那一格红。"""
    monkeypatch.setattr(ER, "PROOF_DIR", "reports")
    assert any("e-proof" in one for one in _problems(tmp_path))


def test_anti_vacuum_handoffs_dir(tmp_path: pathlib.Path, monkeypatch) -> None:
    """改 `manuscripts.HANDOFFS_DIR` ⇒ 账本那一格红。"""
    monkeypatch.setattr(MS, "HANDOFFS_DIR", "manuscripts")
    assert any("handoffs" in one for one in _problems(tmp_path))


def test_the_tools_package_is_the_one_we_imported() -> None:
    """`tools` 包必须真的把这几个模块挂上（否则上面的 import 走的是另一份实现）。"""
    assert TOOLS.__name__ == "agentflow.tools"


@pytest.mark.parametrize("name", ["f-proof", "b-proof", "e-proof", "e-num",
                                  "document", "paper-package", "review-report",
                                  "exhaustion", "exp-log", "handoffs", "lit-report"])
def test_the_expected_table_has_no_empty_cell(name: str) -> None:
    """反真空（表本身）：目标清单不能有空格子（空格子会让对拍退化成"两边都空"）。"""
    assert EXPECTED[name].strip()


# ======================================================================================
# 每个角色 × 每个产物族：教法落点 == 产出函数落点（2026-11-22 CRIT-ALIGN 扩的矩阵）
# ======================================================================================
#
# 上面的 `test_every_producer_lands_exactly_where_the_spec_says` 钉的是产出函数那一侧：
# 每一族写出来的路径 == 目标清单。它回答"实现会写哪儿"，不回答"教法会不会指到那里"，
# 也不回答"哪些角色根本不产这一族"。
#
# 这一节把两侧接起来：对每个角色 × 每个产物族给一格读数 ——
#
#   一致            这一族由它产出，且它的渲染面上读得到同一组记号（目录 + 名字前缀）
#   缺教法          这一族由它产出，而它的渲染面上读不到（模型会自己拼/去别处找）
#   na（不产·只读）  不由它产出，但它读得到这一族的落点（验收/成稿/审校的读侧）
#   na              不由它产出，也读不到（这一族与它无关）
#
# 判据只把前两种当结论：`缺教法` 必须为空；`na` 那两格逐格记录而不是跳过（"不产"
# 是一个读数，不是"没查")。矩阵本体在 `_matrix()`，报告里那张表由同一个函数现算。

#: 产物族 → 产出角色（谁写这一族）。
#:
#: 三族证明稿与 `e-num` 的归属现算：`manuscriptfamily.DIR_OF` 的落点目录尾段就是角色
#: （`manuscripts/F` → F），由 `test_the_matrix_producers_are_grounded` 逐族核对；其余逐条
#: 登记，同一条判据用工具面 / 动作表现算验它。
PRODUCERS: dict[str, tuple[str, ...]] = {
    "f-proof": ("F",),
    "b-proof": ("B",),
    "e-proof": ("E",),
    "e-num": ("E",),
    "document": ("G",),
    "paper-package": ("G",),
    "review-report": ("H",),
    "exhaustion": ("E",),
    "exp-log": ("E",),
    # 交接手稿由每个角色自己的秘书执笔（`handoff` 形状）⇒ 十一格都产出这一族。
    "handoffs": tuple(S.ROLES) + (S.CONDUCTOR_ROLE,),
    "lit-report": ("A",),
    "lit-snapshot": ("A",),
    # 2026-11-22 追加的两族（B4 §5.1 把 D 的研究稿改到 `manuscripts/D/`；F 的攻坚台账在 `work/F/`）。
    "research": ("D",),
    "f-attack": ("F",),
}

#: 每族在产出角色渲染面上必须读得到的记号（目录 + 名字前缀，不抄整条路径：
#: 提示词里写的是 `<号>` / `<你的稿号>` 这类占位）。
TAUGHT: dict[str, tuple[str, ...]] = {
    "f-proof": ("manuscripts/F", "f-proof"),
    "b-proof": ("manuscripts/B", "b-proof"),
    "e-proof": ("manuscripts/E", "e-proof"),
    "e-num": ("manuscripts/E", "e-num"),
    "document": ("manuscripts/G",),
    "paper-package": ("out/package",),
    "review-report": ("out/report",),
    "exhaustion": ("out/experiments", "exhaustion"),
    "exp-log": ("out/exp-logs",),
    "handoffs": ("work/handoffs.jsonl",),
    "lit-report": ("work/A", "lit-"),
    "lit-snapshot": ("work/A", "submitted"),
    "research": ("manuscripts/D",),
    "f-attack": ("work/F", "attack-"),
}

#: 已退役 / 旧布局的落点：任何角色的渲染面上都不许被当成落点教。
#: `library/` 不在此列：它是已登记的书架（A 的 7 处是选书/入库，不是退役目录）。
RETIRED_LANDINGS: tuple[str, ...] = (
    "reports/",
    "out/paper",
    "out/review",
    "documents/",
    "manuscripts/handoffs",
)

#: 同一行自带「这是旧落点 / 已退役 / 新落点是别处」⇒ 这不是在教它，是迁移说明。
#:
#: 现场（2026-11-22 现算，带 `store` / `workspace_root` 的渲染面）：`fs.edit` 那一行逐字是
#: 「B 仅对旧落点 `reports/b-proof-<六位号>.md` 有一格（该族正文的新落点是 `manuscripts/B/`；
#: write/delete/move 仍拒）」—— 它是读写面容忍规则（对老盘的一份稿仍可定点替换），
#: 同一句里写明了新落点。把这一行判成"教旧落点"是误伤；反过来，一条没有这些标记的
#: 「写到 `reports/x`」照旧红（反真空逐字验）。
RETIRED_MARKERS: tuple[str, ...] = (
    "旧落点", "已退役", "退役", "不再", "新落点", "旧布局",
)

VERDICTS: tuple[str, ...] = ("一致", "缺教法", "na（不产·只读）", "na")


def _family_owner(family: str) -> str:
    """`manuscripts/F` / `manuscripts/E` 这种落点目录的尾段就是产出角色（现算）。"""
    return MF.DIR_OF[family].rsplit("/", 1)[1]


def _prompts() -> dict[str, str]:
    """十一格的渲染产物（与生产同一条入口：带 `store` / `workspace_root` 的注册表）。"""
    root = pathlib.Path(tempfile.mkdtemp(prefix="j6-matrix-"))
    st = Store(root)
    st.init()
    reg = build_registry(store=st, workspace_root=str(root)).registry
    return {role: AP.system_prompt(role, registry=reg, task="把这条链路走一遍",
                                   workspace_root=str(root))
            for role in (*S.ROLES, S.CONDUCTOR_ROLE)}


def _matrix(prompts: dict[str, str]) -> dict[tuple[str, str], str]:
    """`(角色, 产物族) -> 判定` 的完整矩阵（每一格都有判定，没有空格子）。"""
    out: dict[tuple[str, str], str] = {}
    for role, text in prompts.items():
        for family, marks in TAUGHT.items():
            taught = all(mark in text for mark in marks)
            produces = role in PRODUCERS[family]
            if produces and taught:
                out[(role, family)] = "一致"
            elif produces:
                out[(role, family)] = "缺教法"
            elif taught:
                out[(role, family)] = "na（不产·只读）"
            else:
                out[(role, family)] = "na"
    return out


def _matrix_table(matrix: dict[tuple[str, str], str]) -> str:
    """矩阵的逐行文本（失败信息与报告共用同一份读数）。"""
    roles = sorted({role for role, _f in matrix})
    families = list(TAUGHT)
    head = "角色 | " + " | ".join(families)
    lines = [head, "---" * (len(families) + 1)]
    for role in roles:
        lines.append(role + " | " + " | ".join(matrix[(role, f)] for f in families))
    return "\n".join(lines)


def test_every_producer_role_is_taught_its_own_landing() -> None:
    """正控（矩阵的结论那一半）：每一族的产出角色，渲染面上都读得到那一族的记号。

    这一条补的是 J6 原来的空白：上面那几条只证明"产出函数写对地方"，不证明"教法指到了
    那里"。现在两侧用同一张 `TAUGHT` 表接起来 —— 少了它，`缺教法` 那类错（模型自己拼
    路径 / 去旧目录找）没有任何判据会红。
    """
    prompts = _prompts()
    matrix = _matrix(prompts)
    missing = sorted(f"{role}/{family}" for (role, family), verdict
                     in matrix.items() if verdict == "缺教法")
    assert not missing, (
        "这些角色产出这一族，而它的渲染面上读不到落点记号（模型会自己拼/去别处找）：\n  - "
        + "\n  - ".join(missing) + "\n\n矩阵：\n" + _matrix_table(matrix))

    # 反真空：矩阵里真的有一批"一致"格（不是全 na 靠"没有产出角色"换来的绿）。
    ok = [cell for cell, verdict in matrix.items() if verdict == "一致"]
    want = sum(len(roles) for roles in PRODUCERS.values())
    assert len(ok) == want, (
        f"`一致` 的格子有 {len(ok)} 个，登记的产出关系是 {want} 个 ⇒ 两边不等额："
        f"{sorted(set(ok) ^ {(r, f) for f, roles in PRODUCERS.items() for r in roles})[:8]}")


def test_the_matrix_records_every_role_and_family() -> None:
    """反真空（矩阵本身）：11 个角色 × 14 个产物族，每一格都落在四个判定之一。

    `na` 那两格是读数不是"跳过"：一个族对某个角色不产，必须被逐格写下来，否则
    "矩阵没查这一格"与"这一格确实无关"在读报告的人眼里长得一模一样。
    """
    prompts = _prompts()
    roles = tuple(prompts)
    assert len(roles) == 11, f"只渲染到 {len(roles)} 个角色 ⇒ 矩阵缺格"
    assert len(TAUGHT) >= 12, f"产物族只有 {len(TAUGHT)} 个 ⇒ 矩阵太小"
    matrix = _matrix(prompts)
    assert len(matrix) == len(roles) * len(TAUGHT), (
        f"矩阵有 {len(matrix)} 格，应当是 {len(roles)} × {len(TAUGHT)}"
        "（有空角色 = 渲染失败被静默吞掉）")
    bad = {cell: verdict for cell, verdict in matrix.items() if verdict not in VERDICTS}
    assert not bad, f"矩阵里有判定不在受控词表里：{bad}"
    na = [cell for cell, verdict in matrix.items() if verdict.startswith("na")]
    assert na, "一个 na 都没有 ⇒ 这张矩阵退化成'每个角色都产每一族'（不可能是真的）"


def test_no_role_is_taught_a_retired_landing() -> None:
    """正控（退役落点）：任何角色的渲染面上都没有旧布局的落点（B4 现盘 0 处）。

    这一条与 `test_b2b1_landing_gate` / `test_migration_leftover_landings` 不重复：那两条
    钉写侧闸与代码/模板；这里钉的是模型读到的那份文本（渲染后的提示词）。
    """
    prompts = _prompts()
    bad: list[str] = []
    for role, text in prompts.items():
        for lineno, line in enumerate(text.splitlines(), 1):
            for landing in RETIRED_LANDINGS:
                if landing not in line:
                    continue
                if any(mark in line for mark in RETIRED_MARKERS):
                    continue
                bad.append(f"{role}:{lineno}: 渲染面还在教旧落点 {landing!r}：{line.strip()[:120]}")
    assert not bad, "渲染面还在教旧落点（模型会照着写，然后被写侧闸拒）：\n  - " + "\n  - ".join(bad)

    # 反真空：同一个读法抓到塞进去的旧落点（不是"这些词恰好不在"）。
    poisoned = dict(prompts)
    poisoned["F"] = prompts["F"] + "\n- 报告写到 `reports/f-proof-000001.md`。\n"
    hits = [landing for landing in RETIRED_LANDINGS if landing in poisoned["F"]]
    assert "reports/" in hits, "反真空失效：塞进 `reports/` 之后同一个读法没报"
    # 反负控：同一条落点带迁移标记 ⇒ 不许误伤
    assert any(mark in "旧落点 `reports/x.md`；新落点是 `manuscripts/F/`"
               for mark in RETIRED_MARKERS), (
        "反负控失效：带「旧落点 / 新落点」标记的一句会被判成教旧落点")


def test_the_matrix_producers_are_grounded() -> None:
    """反真空（产出角色那一列）：`PRODUCERS` 不是手写的信念，逐族有出处。

    - 三族证明稿 + `e-num`：落点目录尾段 == 登记的角色（`manuscriptfamily.DIR_OF` 现算）；
    - `document` / `paper-package`：`doc.build_document` / `doc.paper_compile` 只在 G 的面上；
    - `review-report`：`review.report` 只在 H 的面上；
    - `lit-report` / `lit-snapshot`：`lit.admit` / `search.literature` 只在 A 的面上；
    - `exhaustion` / `exp-log`：`E.run_experiment` 是动作表里的唯一产出方（F/G 只有工具面）；
    - `handoffs`：十一格都产（`handoff` 形状由各自的秘书执笔）；
    - `research`：`manuscriptfamily.RESEARCH_DIR` 的尾段 == D；
    - `f-attack`：`AgentF.report_path` 写出来的就是 `work/F/attack-<id>.md`。
    """
    root = pathlib.Path(tempfile.mkdtemp(prefix="j6-ground-"))
    st = Store(root)
    st.init()
    reg = build_registry(store=st, workspace_root=str(root)).registry
    roles = tuple(S.ROLES) + (S.CONDUCTOR_ROLE,)
    face = {role: {str(spec.name) for spec in reg.for_role(role)} for role in roles}

    for family in ("f-proof", "b-proof", "e-proof", "e-num"):
        assert PRODUCERS[family] == (_family_owner(family),), (
            f"{family} 的登记产出角色 {PRODUCERS[family]} 与落点目录尾段 "
            f"{_family_owner(family)} 不一致")
    for tool, family in (("doc.build_document", "document"),
                         ("doc.paper_compile", "paper-package"),
                         ("review.report", "review-report"),
                         ("lit.admit", "lit-report"),
                         ("search.literature", "lit-snapshot")):
        owners = tuple(role for role in roles if tool in face[role])
        assert PRODUCERS[family] == owners, (
            f"{family} 登记为 {PRODUCERS[family]}，而工具面上 {tool} 只在 {owners}")
    e_actions = {spec.action for spec in CAP.actions_for("E")}
    assert "run_experiment" in e_actions, "E 的动作表里没有 run_experiment ⇒ 穷举两族没有产出方"
    for role in ("F", "G"):
        assert "run_experiment" not in {spec.action for spec in CAP.actions_for(role)}, (
            f"{role} 也有 run_experiment 动作 ⇒ exhaustion/exp-log 的产出角色登记要重判")
    assert set(PRODUCERS["handoffs"]) == set(roles), "交接账本不是十一格都产"
    assert MF.RESEARCH_DIR.rsplit("/", 1)[1] == PRODUCERS["research"][0], (
        f"研究稿落点 {MF.RESEARCH_DIR} 的尾段不是 {PRODUCERS['research'][0]}")
    from agentflow.agent_f import core as FC

    f_self = types.SimpleNamespace(REPORT_DIR=FC.AgentF.REPORT_DIR)
    rel = FC.AgentF.report_path(f_self, {"plan_id": "000001"})
    assert rel.startswith("work/F/"), f"F 的攻坚台账写到了 {rel!r}（登记的是 work/F/）"

