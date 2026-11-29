"""28 件 △ 的教法判据（FIXTEACH-28）。

来源：横切审计 `temp/audit-cross/tools_matrix.md` 的 28 件 `△`（有教不全 / 同功能重叠），
正文 §横切四把两类逐件列了出来。本文件钉的是收工后的形态，不是某一版的字面：

| 条 | 判什么 | 反真空 / 负控 |
|---|---|---|
| a | 28 件 × 面内每个角色：教档 ∈ {政策, 手册}（不再停在官能行 / 工具行）；不在"别处已教"登记里的，必须在本角色的 `READ_USAGE` 里逐件命中 | c：把一件从 `READ_USAGE` 摘掉 ⇒ a 红 |
| b | 重叠组：从的那件在教法里有明确的「只在 …」限定，主入口在同一份渲染面里读得到 | d：把限定句删掉 ⇒ b 红 |
| e | 落点正确：`READ_USAGE` 的正文逐字出现在这个角色的渲染面里；且这一段只点名它自己面上有的工具 | 跨角色泄漏 ⇒ 红 |
| f | 共享段一致性：三条共用政策的各角色副本逐字相同，且每个角色只渲染一次 | 只改一份副本 ⇒ 红 |
| g | 字数：任一角色的 `READ_USAGE` 正文 ≤ 400 字（业主预算） | 超预算 ⇒ 红 |
| h | 只注册一次，且位置在 `WRITE_USAGE` 之后（读序：先写口、后读数口） | 重复注册 / 换号 ⇒ 红 |
| i | 教法说的后果 == 工具声明里写的后果（三段不是凭空写的） | 声明里没有那个码 ⇒ 红 |
| j | 28 件里没有任何一件在任一面上落回 faculty / tool_line | 静默漏教 ⇒ 红 |

三态纪律：先断言读数拿得到（面非空、(工具, 角色) 对数够多、段非空），拿不到不许当通过。
"""
from __future__ import annotations

import pathlib
from typing import Any, Iterator

import pytest

from agentflow import agent_prompts as AP
from agentflow import leanscope as LS
from agentflow import promptkit as PK
from agentflow import read_usage as RU
from agentflow import schema as S
from agentflow import shared_policy
from agentflow.promptkit import Scope
from agentflow.store import Store
from agentflow.tools import build_registry

#: 审计 `△` 的 28 件（顺序与 `tools_matrix.md` 的编号一致）。
DELTA: tuple[str, ...] = (
    "analysis.edit_report", "analysis.register_report",
    "attack.check_budget",
    "doc.compose_claim", "doc.list_documents", "doc.scan_claim",
    "formal.check_formal",
    "graph.build", "graph.neighbors", "graph.relations_between",
    "ledger.resolve",
    "lit.overlap_check", "lit.stage_withdraw",
    "manuscripts.submission_reading",
    "program.list",
    "research.list_gaps", "research.poll_waiting",
    "review.list_findings", "review.scan_document", "review.scan_text_integrity",
    "table.count", "table.schema",
    "verify.code_hash", "verify.detect_verifier", "verify.evidence_for",
    "verify.list_experiments", "verify.list_verifications", "verify.read_proof",
)

#: 全部角色（含主控）。从 `schema` 现算：手抄名单会让新角色自动漏过。
ALL_ROLES: tuple[str, ...] = tuple(S.ROLES) + (S.CONDUCTOR_ROLE,)

#: "教到用法"的那两档（审计的分级：手册 / 政策 > 官能行 > 工具行）。
USAGE_LEVELS: frozenset[str] = frozenset({"manual", "policy"})

#: 字数预算（业主给的：任一角色新增用法段落 ≤ 400 字）。
BUDGET: int = 400


@pytest.fixture(scope="module")
def env(tmp_path_factory: pytest.TempPathFactory) -> Iterator[dict[str, Any]]:
    """生产装配 + 空工作区（`strict=True`，与 `host.py` 那条装配同形）。

    Lean 必须是开着的：`L` 只在开档存在（`leanscope.LEAN_ONLY_ROLES`），关着时 28 件里
    属于 L 的那几格会在空集上真空通过。套件基线钉的是开档（`conftest.py` 导入期那行），
    这里再断一次 —— 不靠"基线恰好是这样"。
    """
    assert LS.lean_on() is True, (
        "这一套判据要 Lean 开着（L 只在开档存在）；套件基线见 conftest.py 导入期那行")
    root = tmp_path_factory.mktemp("fixteach") / "ws"
    store = Store(root)
    store.init()
    build = build_registry(store=store, workspace_root=root, strict=True)
    yield {"build": build, "registry": build.registry, "store": store, "root": root}


# ============================================================ 读数


def _face(reg: Any, role: str) -> set[str]:
    """某个角色的实测工具面（`for_role` 现算，不读声明）。"""
    return {str(spec.name) for spec in reg.for_role(role)}


def _sections(env: dict[str, Any], role: str) -> list[tuple[str, str]]:
    """这个角色渲染面的逐段正文（与探针 `probe_surface._sections` 同一口径）。

    每次现算、不缓存：反真空那两条要把模块里的正文摘掉再看读数，缓存会让它们
    读到摘之前的那一份（判据就永远不会红）。
    """
    preg = AP.role_prompt_registry(
        role, registry=env["registry"],
        toolchain_facts=AP.toolchain_facts_text(),
        toolchain_formal=AP.toolchain_formal_text(),
    )
    scope = Scope(role=role)
    asm = preg.assemble(scope)
    rows: list[tuple[str, str]] = []
    for sec in asm.sections:
        raw = sec.render(scope)
        body = PK._interpolate(raw, asm.variables, owner=f"段 {sec.name!r}") if raw else ""
        rows.append((sec.name, body))
    return rows


def _level(sections: list[tuple[str, str]], tool: str) -> str:
    """这件工具在这个渲染面里的教档（审计的四档）。"""
    best = "none"
    order = {"none": 0, "tool_line": 1, "faculty": 2, "policy": 3, "manual": 4}
    for name, text in sections:
        if tool not in text:
            continue
        if name == "SKILLS_INDEX":
            lv = "manual"
        elif name.startswith("FACULTIES"):
            lv = "faculty"
        elif name.startswith("TOOL"):
            lv = "tool_line"
        else:
            lv = "policy"
        if order[lv] > order[best]:
            best = lv
    return best


def _read_usage_text(sections: list[tuple[str, str]]) -> str:
    for name, text in sections:
        if name == "READ_USAGE":
            return text
    return ""


def _clause(sections: list[tuple[str, str]], tool: str) -> str:
    """`READ_USAGE` 里点名这件工具的那一行（空串 = 这一段没讲它）。"""
    for line in _read_usage_text(sections).splitlines():
        if line.startswith(f"{tool} "):
            return line
    return ""


def _a_problems(env: dict[str, Any]) -> tuple[list[str], int]:
    """判据 a 的读数：`(问题清单, 逐 (工具, 角色) 对数)`。"""
    problems: list[str] = []
    checked = 0
    for role in ALL_ROLES:
        face = _face(env["registry"], role)
        sections = _sections(env, role)
        usage = _read_usage_text(sections)
        for tool in DELTA:
            if tool not in face:
                continue
            checked += 1
            lv = _level(sections, tool)
            if lv not in USAGE_LEVELS:
                problems.append(f"{role}/{tool}：教档 {lv}（没有到用法那一档）")
                continue
            if tool in RU.taught_elsewhere(role):
                continue
            if tool not in usage:
                problems.append(
                    f"{role}/{tool}：教档是 {lv}，但 READ_USAGE 里没有它 —— "
                    "说明那一档是别段顺带提到的，不是这一段教的用法")
    return problems, checked


def _b_problems(env: dict[str, Any]) -> tuple[list[str], int]:
    """判据 b 的读数：`(问题清单, 逐 (重叠组, 角色) 对数)`。"""
    problems: list[str] = []
    checked = 0
    for primary, secondary, _qual in RU.GROUPS:
        for role in ALL_ROLES:
            if secondary not in _face(env["registry"], role):
                continue
            checked += 1
            sections = _sections(env, role)
            usage = _read_usage_text(sections)
            clause = _clause(sections, secondary)
            if not clause:
                problems.append(f"{role}/{secondary}：重叠组的从件在教法里没有限定句")
                continue
            if "只在" not in clause:
                problems.append(f"{role}/{secondary}：限定句里没有「只在」（{clause!r}）")
            if primary in usage:
                continue
            if primary in clause:
                # 主入口不在这一段，但限定句里已点名它（从件自己给出"该走哪件"）。
                continue
            # 主入口也不在限定句里：它必须在同一份渲染面的政策/手册里读得到
            if _level(sections, primary) not in USAGE_LEVELS:
                problems.append(
                    f"{role}/{secondary}：组的主入口 {primary} 既不在 READ_USAGE、"
                    f"也不在限定句、也不在政策/手册里（教档 {_level(sections, primary)}）")
    return problems, checked


# ============================================================ a 教档


def test_a_every_delta_tool_is_taught_usage_on_every_face(env: dict[str, Any]) -> None:
    """a：28 件 × 面内每个角色 —— 教档 ≥ 用法，且落在 READ_USAGE 里。"""
    problems, checked = _a_problems(env)
    assert checked >= 80, f"只数出 {checked} 个 (工具, 角色) 对 ⇒ 判据在空集上跑（真空）"
    assert not problems, "还有面内角色停在官能行 / 工具行：\n" + "\n".join(problems)


def test_j_no_delta_tool_falls_back_to_faculty_or_tool_line(env: dict[str, Any]) -> None:
    """j：28 件里没有任何一件在任一面上落回 faculty / tool_line（静默漏教的反真空）。"""
    worst: dict[str, str] = {}
    order = {"none": 0, "tool_line": 1, "faculty": 2, "policy": 3, "manual": 4}
    for role in ALL_ROLES:
        face = _face(env["registry"], role)
        sections = _sections(env, role)
        for tool in DELTA:
            if tool not in face:
                continue
            lv = _level(sections, tool)
            if order[lv] < order[worst.get(tool, "none")]:
                continue
            worst[tool] = lv
    assert len(worst) >= 24, f"只读到 {len(worst)} 件的教档 ⇒ 读数不完整"
    weak = {t: lv for t, lv in worst.items() if lv not in USAGE_LEVELS}
    assert not weak, f"这些件的最强教档还没到用法：{weak}"


# ============================================================ b 唯一入口


def test_b_overlap_groups_leave_one_main_entry(env: dict[str, Any]) -> None:
    """b：每组只剩一个主入口 —— 从件有「只在 …」限定，主入口在同一份面里读得到。"""
    problems, checked = _b_problems(env)
    assert checked >= 8, f"只数出 {checked} 个 (组, 角色) 对 ⇒ 判据在空集上跑"
    assert not problems, "重叠组没留出唯一入口：\n" + "\n".join(problems)


# ============================================================ c / d 反真空


def test_c_anti_vacuum_removing_a_usage_line_turns_a_red(
    env: dict[str, Any], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """c：把某件工具的用法摘回官能行（从这一段里删掉）⇒ a 必须红。

    摘的方式与"删回官能行"同形：它不再出现在 `READ_USAGE` 的渲染顺序里，于是这一件
    只剩工具行 / 官能行。若 a 仍然绿，说明 a 读的不是这一段，而是别处的顺带提及。
    """
    tool = "program.list"
    assert tool in RU.ORDER
    patched = tuple(t for t in RU.ORDER if t != tool)
    monkeypatch.setattr(RU, "ORDER", patched)
    problems, _checked = _a_problems(env)
    assert any(tool in p for p in problems), (
        "把 program.list 从用法段里摘掉之后 a 仍是绿的 ⇒ a 是真空通过（它读的不是这一段）")


def test_d_anti_vacuum_removing_the_qualifier_turns_b_red(
    env: dict[str, Any], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """d：把重叠组里「何时才用」那一条删掉 ⇒ b 必须红。"""
    assert RU._QUALIFIER, "限定句表是空的 ⇒ b 无从判起"
    monkeypatch.setattr(RU, "_QUALIFIER", {})
    problems, _checked = _b_problems(env)
    assert problems, "把限定句全删掉之后 b 仍是绿的 ⇒ b 是真空通过"


# ============================================================ e 落点


def test_e_usage_is_rendered_in_the_right_role_face(env: dict[str, Any]) -> None:
    """e：`READ_USAGE` 的正文逐字出现在这个角色的渲染面里，且只点名它面上有的工具。"""
    problems: list[str] = []
    for role in ALL_ROLES:
        face = _face(env["registry"], role)
        expected = RU.body(role, face)
        if not expected.strip():
            continue
        sections = _sections(env, role)
        rendered = AP.system_prompt(
            role, registry=env["registry"],
            toolchain_facts=AP.toolchain_facts_text(),
            toolchain_formal=AP.toolchain_formal_text(),
        )
        if expected not in rendered:
            problems.append(f"{role}：READ_USAGE 的正文没有逐字进渲染面")
        for line in _read_usage_text(sections).splitlines():
            for tool in DELTA:
                if line.startswith(f"{tool} ") and tool not in face:
                    problems.append(f"{role}：这一段教了它面上没有的 {tool}")
    assert not problems, "\n".join(problems)


# ============================================================ f 共享段


def test_f_shared_policy_copies_are_byte_identical(env: dict[str, Any]) -> None:
    """f：三条共用政策的各角色副本逐字相同，且每个角色只渲染一次。"""
    problems: list[str] = []
    checked = 0
    for _key, title, prefix in shared_policy.SHARED_ENTRIES:
        copies = shared_policy.copies(prefix)
        checked += 1
        if len(copies) < 6:
            problems.append(f"{title}：只找到 {len(copies)} 份副本（少得像是判据没读到）")
            continue
        texts = {text for _role, text in copies}
        if len(texts) != 1:
            problems.append(f"{title}：{len(texts)} 份不同的正文 —— 有人只改了一份副本")
            continue
        canonical = shared_policy.text_of(prefix)
        if canonical not in texts:
            problems.append(f"{title}：共用段取到的正文与副本不一致")
        for role in ALL_ROLES:
            # 只查"这个角色本来就有这一条"的那几格：A/B/D/E/F/G 才有第三条（撤板项），
            # C/H/V/L 的 policy 里没有它 ⇒ 它们的共用段里也不该有（没印不是漏印）。
            if prefix not in {p for _k, _t, p in shared_policy.entries_for(
                    AP.ROLE_BRIEFS[role].policy)}:
                continue
            sections = _sections(env, role)
            rendered = [text for name, text in sections if name == "SHARED_POLICY"]
            if not rendered:
                problems.append(f"{role}/{title}：policy 里有这一条，但共用段整段没渲染")
                continue
            hits = rendered[0].count(canonical)
            if hits != 1:
                problems.append(f"{role}/{title}：共用段里印了 {hits} 次（应当 1 次）")
    assert checked == len(shared_policy.SHARED_ENTRIES) >= 3
    assert not problems, "\n".join(problems)


# ============================================================ g 字数预算


def test_g_read_usage_fits_the_char_budget(env: dict[str, Any]) -> None:
    """g：任一角色的 `READ_USAGE` 正文 ≤ 400 字（业主预算）。"""
    over = {}
    for role in ALL_ROLES:
        text = RU.body(role, _face(env["registry"], role))
        if len(text) > BUDGET:
            over[role] = len(text)
    assert not over, f"这些角色的新增用法段落超出 {BUDGET} 字：{over}"


# ============================================================ h 唯一注册


def test_h_read_usage_is_registered_once_after_write_usage(env: dict[str, Any]) -> None:
    """h：只注册一次，且排在 `WRITE_USAGE` 之后（读序：先写口、后读数口）。"""
    seen = 0
    for role in ALL_ROLES:
        names = [name for name, _text in _sections(env, role)]
        if "READ_USAGE" not in names:
            continue
        seen += 1
        assert names.count("READ_USAGE") == 1, f"{role}：READ_USAGE 注册了不止一次"
        if "WRITE_USAGE" in names:
            assert names.index("READ_USAGE") > names.index("WRITE_USAGE"), (
                f"{role}：READ_USAGE 排到了 WRITE_USAGE 前面（读序反了）")
    assert seen >= 10, f"只有 {seen} 个角色渲染出这一段 ⇒ 受众判据没接上"


# ============================================================ i 教法—真身


def test_i_usage_refusal_codes_match_the_tool_declaration(env: dict[str, Any]) -> None:
    """i：教法里写的后果，工具自己的声明（`returns` / `summary`）里真有 —— 不是凭空写的。

    逐件核「教法那一句」与「真身声明」用同一个词（或同一档）：
    教法说「无引用即拒」，声明里就得有受控拒绝码；教法说「不通过≠没查成」，
    声明里就得有 `unknown` 那一档；教法说「16 位」，声明里就得写清与 64 位的关系。
    """
    reg = env["registry"]
    pairs: tuple[tuple[str, str, str, str], ...] = (
        # (工具, 渲染面里读它那一行的角色, 教法那一句要有的词, 声明里要有的词)
        ("formal.check_formal", "L", "没查成", "unknown"),
        ("verify.code_hash", "E", "16 位", "前 16 位"),
        ("table.count", "B", "行", "行数"),
        ("doc.scan_claim", "D", "单条", "机械检查"),
    )
    problems: list[str] = []
    for tool, role, taught, declared in pairs:
        spec = reg.get(tool)
        decl = f"{spec.returns or ''} {spec.summary or ''} {spec.scenario or ''}"
        if declared not in decl:
            problems.append(f"{tool}：声明里没有 {declared!r}（教法说的后果没有真身）")
        clause = _clause(_sections(env, role), tool)
        if not clause:
            problems.append(f"{role}/{tool}：READ_USAGE 里没有它")
        elif taught not in clause:
            problems.append(f"{role}/{tool}：教法那一句里没有 {taught!r}（{clause!r}）")
    # `doc.compose_claim` 的拒绝面在参数表上（citations 至少 1 项）：教法说"无引用即拒"，
    # 声明里就得真有 minItems=1（彩排实测：空 citations 回的是 param_error，不是 compose 的
    # validation_error —— 所以这条判据查参数表，不查 returns）。
    citations = (reg.get("doc.compose_claim").params or {}).get("properties", {}).get("citations", {})
    if citations.get("minItems") != 1:
        problems.append(f"doc.compose_claim：citations 的 minItems 不是 1（{citations!r}）")
    clause = _clause(_sections(env, "D"), "doc.compose_claim")
    if "拒" not in clause:
        problems.append(f"D/doc.compose_claim：教法没写「被拒」（{clause!r}）")
    assert not problems, "\n".join(problems)
