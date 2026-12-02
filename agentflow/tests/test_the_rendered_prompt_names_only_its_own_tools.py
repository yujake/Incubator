# -*- coding: utf-8 -*-
"""判据（16A）：渲染出来的「工具面」只许点名这个角色拿得到的工具。

## 这一条守什么（审计 AU1 ③ 的缺口）

模型读到的工具名有两个来源：function-calling 的声明与 system prompt 里的工具面。
这一条守后者：`AP.system_prompt(role)` 里 `TOOL_*` 的逐件声明 + `FACULTIES*` 的
「可读 / 可改」清单，点名的工具必须「恰好」是该角色 `for_role(role)` 的那一组。

## 为什么只扫工具面（2026-11-23 PROMPT-SURFACE-DERIVE 的口径变更，附读数）

改前扫的是整份渲染文本，于是「主控用 `conductor.closing`」「由 G 用 `doc.build_document`」
「伙伴表逐字抄同伴的 boundary」这些设计如此的跨角色引用全要逐条登记 —— 77 条
`EXEMPT` + `temp/cl2/build_table.py::ANCHORS`，新增一处跨面提及就要人肉找一句锚点。
现盘读数：整份渲染文本里 11 个角色共 「60 处」跨面工具名（p320 之后；登记表还是 77 条，
其中 17 条挂在 p319/p320 已删掉的 `conductor.board` / `conductor.wake_blocked` 上）。
这 60 处逐条是"转述别人 / 否定 / 伙伴表引用"，把它们判成违规等于让提示词不能描述协作面。

工具面是提示词里「唯一由 `for_role` 生成」的那一块。于是"工具面点名的工具 ⊆ 真身"
可以现算，而且比改前更强：改前只问"跨面提及有没有登记"，现在同时问"真身里每一件
都在面上吗、面上有没有长得像工具名却不存在的东西"。

## 判据（正控 / 反真空 / 负控）

1. 正控：11 个角色逐格，`advertised == expected`（没有跨面的、也没有漏掉的），
   且工具面的每一段正文都真的在整份渲染文本里（防止扫描面和提示词分家）；
2. 反真空 ①：工具面被塞进「别的角色」的真工具名（`review.report` 进 A 的面）⇒ 必红；
3. 反真空 ②：工具面被塞进"像工具名但不是"的 token（`readings.acceptance.rows` /
   `meta.next_line` / `main.tex` / `evidencebits.optimize`）⇒ 「不许红」
   （否则以后每加一个返回字段就误报）；
4. 反真空 ③：工具面被塞进「真命名空间里的错名」（`fs.reed` / `conductor.summonn`）⇒ 必红；
5. 反真空 ④：注册表必须是带 `fs.*` / `research.*` 的那一份（否则扫的是残缺的面）；
6. 反真空 ⑤：这一层「没有」登记表 —— `_prompt_surface` 里不存在 `EXEMPT` / `ANCHORS`
   / `WHY` / `Exemption`；期望值只能从 `for_role` 现算。
"""
from __future__ import annotations

import pathlib
import tempfile

from agentflow import agent_prompts as AP
from agentflow import schema as S
from agentflow.store import Store
from agentflow.tools import build_registry

from _prompt_surface import (  # noqa: E402  （同目录的共用扫描器，不是 test_ 文件）
    Sources,
    advertised_tools,
    face_readings,
    non_tool_tokens,
    scan_tool_face,
    sources,
    surface,
    token_kind,
    tool_face_text,
    unknown_tool_like_tokens,
)

#: 套件基线是 Lean 开档（`tests/conftest.py:179`）⇒ 十一格全在（含 L）。
ALL_ROLES: tuple[str, ...] = tuple(S.ROLES) + (S.CONDUCTOR_ROLE,)

#: 每个角色的工具面至少这么长（防"扫描面退化成空串 ⇒ 判据空转"）。
MIN_FACE_CHARS = 5000


def _world() -> tuple[pathlib.Path, object]:
    """一套带工作区的注册表（`fs.*` / `research.*` 装得起来的那一份）。"""
    root = pathlib.Path(tempfile.mkdtemp(prefix="cl2-prompt-surface-"))
    st = Store(root)
    st.init()
    reg = build_registry(store=st, workspace_root=str(root)).registry
    return root, reg


def _prompt(role: str, root: pathlib.Path, registry: object) -> str:
    return AP.system_prompt(role, registry=registry, task="把这条链路走一遍",
                            workspace_root=str(root))


def _face(role: str, root: pathlib.Path, registry: object,
          full_text: str | None = None) -> str:
    return tool_face_text(role, registry, task="把这条链路走一遍",
                          workspace_root=str(root),
                          full_text=_prompt(role, root, registry) if
                          full_text is None else full_text)


def test_every_rendered_prompt_names_only_its_own_tools() -> None:
    """正控：十一格工具面点名的工具 = `for_role` 的那一组（逐角色现算并打印读数）。"""
    root, reg = _world()
    src = sources(reg)
    bad: list[str] = []
    rows: list[dict[str, object]] = []
    for role in ALL_ROLES:
        full = _prompt(role, root, reg)
        assert len(full) > 20000, f"{role} 的提示词只有 {len(full)} 字 ⇒ 渲染面不对"
        face = _face(role, root, reg, full)
        assert len(face) >= MIN_FACE_CHARS, (
            f"{role} 的工具面只有 {len(face)} 字 ⇒ 扫描面退化了，不是'没有问题'")
        rows.append(face_readings(role, reg, face, src))
        bad += scan_tool_face(role, face, reg, src)
    for row in rows:
        print(f"[工具面] {row['role']}: 真身 {row['expected']} 件 · "
              f"面上 {row['advertised']} 件 · 跨面 {len(row['cross_face'])} · "
              f"非工具 token {sum(len(v) for v in row['non_tool'].values())} 条")
    assert not bad, (
        "渲染出来的工具面与真身对不上（模型会照着调拿不到的工具，或者漏学拿得到的）：\n  - "
        + "\n  - ".join(bad))


def test_prompt_surface_is_derived_from_the_registry_not_a_registration_table() -> None:
    """反真空：这一层没有登记表，期望值只能从 `for_role` 现算。

    改前 `_prompt_surface.py` 有 77 条 `EXEMPT`（每条带类目 / 锚点 / 两档次数），
    生成器 `temp/cl2/build_table.py` 还有一张 `ANCHORS`。这条判据把"退化回登记表"
    这件事本身钉住：那些名字一旦回来，这里当场红。
    """
    import _prompt_surface as PS

    for gone in ("EXEMPT", "ANCHORS", "WHY", "PARTNER_TOKENS", "Exemption",
                 "registered_pairs", "pair_count"):
        assert not hasattr(PS, gone), f"{gone} 回来了 ⇒ 这一层又退回手工登记表了"
    root, reg = _world()
    src = sources(reg)
    total = 0
    for role in ALL_ROLES:
        expected = surface(reg, role)
        face = _face(role, root, reg)
        assert advertised_tools(face, src) == expected, role
        assert expected, f"{role} 的工具面是空的 ⇒ 这条判据没有对象"
        total += len(expected)
    # 反真空：11 格合计的工具面足够大（少于 300 说明扫的不是生产那张面）。
    assert total >= 300, f"11 格合计只有 {total} 件工具 ⇒ 注册表不对"
    # 工具名一律两段 —— "3 段及以上不是工具"这条判据的射程边界。
    for name in reg.names():
        assert len(str(name).split(".")) == 2, f"工具名不是两段：{name}"


def test_a_foreign_tool_in_the_tool_face_turns_red() -> None:
    """负控（b）：把别的角色的真工具名塞进 A 的工具面 ⇒ 必红。"""
    root, reg = _world()
    src = sources(reg)
    face = _face("A", root, reg)
    assert "review.report" not in surface(reg, "A"), "靶子换了：A 面上本来就有 review.report"
    poisoned = face + "\n- 顺手用 `review.report` 落一份审校报告。\n"
    bad = scan_tool_face("A", poisoned, reg, src)
    assert any("review.report" in one for one in bad), bad
    # 扫描器本身也要看见它（而不是"恰好没扫到"）。
    assert "review.report" in advertised_tools(poisoned, src)
    assert "review.report" in scan_tool_face("A", poisoned, reg, src)[0]


def test_a_field_path_in_the_tool_face_does_not_turn_red() -> None:
    """负控（c）：像工具名、其实不是工具的 dotted token ⇒ 不许红。

    这些 token 覆盖判据的每一条出口：3 段路径 / 返回字段 / 表.列 / 文件名 / 模块符号 /
    `agentflow.*` 模块路径。以后每加一个返回字段，这一条保证它不会逼出新登记。
    """
    root, reg = _world()
    src = sources(reg)
    face = _face("A", root, reg)
    not_tools = (
        "readings.acceptance.rows",       # 3 段 = 路径（用户点名的例子）
        "readings.run_evidence",          # 返回字段（conductor.closing 的 readings）
        "meta.next_line",                 # 返回字段（fs.read 的 meta）
        "self_assessment.next_move",      # 入参对象的字段
        "statements.proof_text",          # 表.列
        "main.tex",                       # 文件名
        "repro.py",                       # 文件名
        "arxiv.org",                      # 域名（末段是后缀）
        "evidencebits.optimize",          # 模块符号
        "hashlib.sha256",                 # 标准库符号
        "agentflow.dispatchpolicy",       # 模块路径
        "own.run_once",                   # 循环注册表里现装的那件工具
    )
    for tok in not_tools:
        assert token_kind(tok, src) != "unresolved_tool", tok
        poisoned = face + f"\n- 读 `{tok}` 这一格。\n"
        bad = scan_tool_face("A", poisoned, reg, src)
        assert not bad, f"把 {tok} 判成了工具（误报）：{bad}"
    # 反真空：这些 token 在「生产」那张渲染面里确实出现过（不是凭空造的靶子）。
    # 2026-12-02（审计路 B）：`agentflow.dispatchpolicy` 已从 D 的 policy 里改成能力话
    # （模型面不留实现名）⇒ 它不再出现在任何一格的渲染面里，从这一组反真空里摘掉；
    # 分类那一组（`not_tools`）仍保留它（`token_kind` 仍把它判成模块符号，不是工具）。
    real = "\n".join(_prompt(role, root, reg) for role in ALL_ROLES)
    for tok in ("readings.run_evidence", "meta.next_line", "main.tex", "repro.py",
                "arxiv.org", "own.run_once"):
        assert tok in real, f"{tok} 不在任何一格的渲染面里 ⇒ 这条反真空没有对象"


def test_an_unimplemented_name_in_a_tool_namespace_turns_red() -> None:
    """负控：真命名空间里的错名 ⇒ 必红（模块 / 字段那几条不许兜底）。"""
    root, reg = _world()
    src = sources(reg)
    face = _face("A", root, reg)
    for tok in ("fs.reed", "conductor.summonn", "doc.build_documents", "manuscripts.write"):
        assert token_kind(tok, src) == "unresolved_tool", (tok, token_kind(tok, src))
        bad = scan_tool_face("A", face + f"\n- 用 `{tok}` 写一句。\n", reg, src)
        assert any(tok in one for one in bad), (tok, bad)
    # 反负控：同一个命名空间里的「真」工具名不许被误伤。
    assert scan_tool_face("A", face + "\n- 用 `fs.read` / `fs.write` 读一遍。\n",
                          reg, src) == []


def test_the_tool_face_is_extracted_from_the_rendered_prompt() -> None:
    """反真空：工具面必须是从整份渲染文本里「取出来的」，不是另拼一份。"""
    root, reg = _world()
    for role in ALL_ROLES:
        full = _prompt(role, root, reg)
        # `full_text` 给了 ⇒ `tool_face_text` 逐段核对正文在整份渲染文本里（不在就抛）。
        face = _face(role, root, reg, full)
        assert face, role
        # 面里必须看得到该角色的每一件工具名（不是只扫到几行）。
        for name in surface(reg, role):
            assert name in face, f"{role} 的工具面里没有 {name}"


def test_the_registry_used_here_is_the_real_exported_surface() -> None:
    """反真空：这条判据必须拿带 `fs.*` / `research.*` 的注册表扫描（不是残缺的那一份）。"""
    _root, reg = _world()
    names = {str(n) for n in reg.names()}
    assert {"fs.write", "fs.read", "research.list_gaps"} <= names, (
        "注册表里没有 fs.* / research.* ⇒ 扫的是 audit AU1 ③-1 说的那份残缺面")
    assert len(names) >= 120, f"注册表只有 {len(names)} 件工具"


def test_the_non_tool_criterion_is_not_vacuous() -> None:
    """反真空：非工具判据真的在分类（每一类都至少命中一条），不是"全都放行"。"""
    root, reg = _world()
    src = sources(reg)
    # 整份渲染面（不是工具面）：表.列 这一类只出现在 policy 里。
    text = "\n".join(_prompt(role, root, reg) for role in ALL_ROLES)
    kinds = {kind for kind in non_tool_tokens(text, src)}
    assert "file_name" in kinds, kinds
    assert "field_path" in kinds, kinds
    assert "table_field" in kinds, kinds
    assert unknown_tool_like_tokens(text, src) == [], (
        f"现盘渲染面里有解释不了的 token：{unknown_tool_like_tokens(text, src)}")
    # `Sources` 的五个来源都不是空的（空来源会让判据退化成"全部 unresolved"）。
    assert isinstance(src, Sources)
    assert src.known_tools and src.namespaces and src.tables
    assert src.containers and src.module_stems and src.actions
