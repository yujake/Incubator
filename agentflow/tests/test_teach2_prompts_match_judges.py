# -*- coding: utf-8 -*-
"""TEACH2（PA2 · 规矩 2）：提示词与判据对得上 —— 三条可复算的机械判据。

## 这一份钉什么（规矩 2 的三个分支，逐条一个判据）

| # | 规矩 2 的分支（会怎么害人） | 本文件的判据 |
|---|---|---|
| a | 文案写「会被受控拒 `X`」，而源码里没有一处产出 `X`（教了一条已退场的闸 / 假闸） | 每个被承诺的码都必须是 `src/agentflow//*.py` 里的 AST 字符串字面量（注释不算） |
| b | 文案给的参数形状 / 字段名与声明不一致（照它做会 `param_invalid`） | 渲染产物里每个 `own.<动作>(kw=…)` 的 kw 都在该动作 `ActionSpec.params` 里；`items=[{…}]` / `entries=[{…}]` 的内层键都在那一项的 schema 里 |
| c | 同一件事两处说法：文案说一条、闸做另一条 | 逐字锚点（三处已修的反例）+ 反真空：把旧句塞回去，同一个检查器必须红 |
| d | 声明面漏了实现真收的形参（提示词教了、参数门先拒） | 实现侧独有形参 = 逐条登记的 `_INTERNAL_ONLY` + 过期检测 + 反真空 |

## 为什么这三条现在才补

`tests/test_the_lean_off_render_is_scanned.py::test_param_shapes_in_the_lean_off_prompts_match_the_declarations`
只扫本角色工具面里的 `工具(kw=…)`，而且只认顶层 kw —— 于是：
`lit.admit(items=[{"slot": …, "relevance": …}])` 的内层 `relevance` 它看不见（真实缺口，
2026-11-21 修）；`own.<动作>(…)` 不在 `registry.for_role` 里，整类跳过（`path_group` /
`request_ids` 两个真实缺口都长在这一类里）。a 那一条此前完全没有人判：一个只在提示词里
存在的受控码，`grep` 得到、跑起来永远不出现。

## 判据形状（与 `test_teach1_prompts_match_implementation.py` 同一套）

每条都是「纯函数 + 正控 + 反真空」：先让纯函数在现盘上返回空列表（正控），
再把同一段文本改成错的喂回去（反真空：必须非空）。没有一条判据只是"这句话还在"。
零模型调用、零网络。
"""
from __future__ import annotations

import ast
import dataclasses
import pathlib
import re
import tempfile
from typing import Any, Iterable, Mapping

from agentflow import agent_prompts as AP
from agentflow import agent_skills as AS
from agentflow import capabilities as CAP
from agentflow.store import Store
from agentflow.tools import build_registry

REPO = pathlib.Path(__file__).resolve().parents[1]
SRC = REPO / "src" / "agentflow"

#: 渲染产物用哪一档：与判据套件的基线一致（`tests/conftest.py` 把 Lean 钉成开着）。
ROLES = ("A", "B", "C", "D", "E", "F", "G", "H", "L", "V", "M")

#: 一条「受控拒 / 判红」的上下文：码被承诺在什么语气里出现。
#: 两个方向都收，但第二个方向刻意卡得很紧（`（受控拒` / ` 受控拒` 这种紧贴形态）——
#: 放宽到"同句里出现"会把参数名也扫进来（实测：`code_path` 不是 `.lean` ⇒ 受控拒绝
#: `artifact_not_lean` 里的 `code_path` 会被当成一个码）。
_PROMISE = (
    re.compile(r"(?:受控拒|受控拒绝|判红|blocker)[^。；\n]{0,24}?`([a-z][a-z0-9_]*(?:_[a-z0-9]+)+)`"),
    re.compile(r"`([a-z][a-z0-9_]*(?:_[a-z0-9]+)+)`\s*(?:（|\()?(?:受控拒|受控拒绝|整批拒|整笔拒|判红|blocker)"),
)

#: `own.<动作>(…)` 的调用形（参数体里没有括号；提示词里的例子都不嵌套调用）。
_OWN_CALL = re.compile(r"`?own\.([a-z][a-z0-9_]*)\s*\(([^()]*)\)")

#: 顶层具名参数（逗号在括号 / 引号外才算分隔）。
_ARG_KW = re.compile(r"(?:^|,)\s*([A-Za-z_][A-Za-z0-9_]*)\s*=")

#: `items=[{…}]` / `entries=[{…}]` 的内层键（两种写法都收：`"k":` 与 `k:` —— 提示词里
#: 既有 `{"slot": …}` 的规范写法，也有 `{slot, availability: "readable"}` 的速记）。
_ITEM_LIST = re.compile(r"\b(items|entries)\s*=\s*\[([^\]]*)\]")
_ITEM_KEY = re.compile(r'(?:"([A-Za-z_][A-Za-z0-9_]*)"|(?:^|[,{]\s*)([A-Za-z_][A-Za-z0-9_]*))\s*:')

#: 已修的三处反例：把旧句塞回渲染产物 / 手册，同一个检查器必须报出来。
_STALE_ANCHORS: tuple[tuple[str, str, str], ...] = (
    # (角色, 旧句, 它为什么错)
    ("A", "`lit.admit`，每条带 `relevance` 与 `availability`",
     "`lit.admit` 的 items 只收 slot / new_content / overlap_ok / availability（`additionalProperties: False`）"
     "；`relevance` 是 `lit.stage_add` 的 entries 键 —— 照旧句写会 param_invalid"),
    ("A", "items 里逐条给 `availability` 与那一句 `relevance`",
     "同上；这一句在 A 的手册里（`agent_skills`）"),
    ("B", "受控拒 `manuscript_points_elsewhere`",
     "那一支已随 2026-11-13 裁定（「稿里没有命题号，任何稿都没有」）删除 —— 源码里没有这个码"),
)

#: 声明面刻意不暴露的实现内部形参（登记 = 让它可见，不是认可）。
#: 反向那一向（声明 → 实现）由 `capabilities.assert_capabilities` 第 [8] 条钉住；这一向此前
#: 只有计数（`PARAM_MISSING_IN_ACTION_COVERAGE` 只比"动作面 ↔ 工具面"），没有"多出来就红"。
_INTERNAL_ONLY: dict[tuple[str, str], tuple[frozenset[str], str]] = {
    ("B", "land_manuscript"): (frozenset({"path_group", "proof_no"}),
                               "落稿线只收两格坐标（statement_id / proof_text）；这两个形参由收录"
                               "那一笔（`ingest_manuscript`）与读兼容用，提示词一个字都不教它们"),
    ("B", "ingest_manuscript"): (frozenset({"proof_no", "provenance"}),
                                 "`proof_no` 是旧调用面：实现只校验形态、号由秘书分配（读数 "
                                 "`proof_no_ignored`），提示词明写「已退役、这一格不传」；"
                                 "`provenance` 是框架侧注入的来源，不是模型参数"),
    ("E", "run_experiment"): (frozenset({"imports", "name"}),
                              "脚本实验的两个内部形参（依赖注入 / 实验行命名），E 的提示词与工具面"
                              "都不教；`sleep` 那一格在 `capabilities.PARAM_SEAMS` 里另有登记"),
    ("G", "register_dependency"): (frozenset({"proof_no"}),
                                   "多证明的路径号由 `path_group` 承担（提示词与工具面只教它）；"
                                   "`proof_no` 是旧形参，不教"),
    ("V", "verify_proof"): (frozenset({"force_recheck"}),
                            "`verify_proof` 的 A1 幂等短路（同一份正文已有终局判词就复用、零模型调用）"
                            "留了一个翻案开关：`force_recheck=True` 才真判（`agent_v/core.py` 的"
                            "`_reused_verdict` 第一句）。它是**调用方/夹具侧**的翻案通道，不是模型的"
                            "参数：提示词与工具面一个字都不教它，照声明写也传不进来（未声明键会被"
                            "参数门拒）。所以按内部形参登记，不补进 `ActionSpec.params`。"),
}


# ====================================================================== 夹具


def _registry() -> Any:
    """渲染用的注册表：临时工作区（有 `fs.*` / `research.*`，与生产同一条装配路）。"""
    root = pathlib.Path(tempfile.mkdtemp(prefix="teach2-"))
    st = Store(root)
    st.init()
    return build_registry(store=st, workspace_root=str(root)).registry


def _prompts(registry: Any) -> dict[str, str]:
    """十一格的渲染产物；L 只在 Lean 开档存在（关档由 `RoleHidden` 拒，跳过并记数）。

    判据要能在两档下都跑（套件基线是开档，单独跑这一份文件时可能是关档）：
    关档下少一格 L 不改变任何一条的语义 —— 它只减少扫描面，所以反真空都另配了针。
    """
    from agentflow.leanscope import RoleHidden

    out: dict[str, str] = {}
    for role in ROLES:
        try:
            out[role] = AP.system_prompt(role, registry=registry, task="把这条链路走一遍")
        except RoleHidden:
            assert role == "L", f"{role} 在关档下被 RoleHidden 拒了（只该是 L）"
    return out


def _manual(role: str) -> str:
    """该角色手册的全部文本（slug / 标题 / 摘要 / 何时用 / 正文）。"""
    parts: list[str] = []
    for skill in AS.CATALOG[role]:
        parts.append(f"### {skill.slug}")
        for field in ("title", "summary", "when", "body"):
            parts.append(str(getattr(skill, field)))
    return "\n".join(parts)


def _src_literals() -> set[str]:
    """`src/agentflow//*.py` 里会被执行到的字符串字面量（注释不在 AST 里 —— 这正是理由）。

    2026-11-22（CRIT-ALIGN）：文档字符串不算（模块 / 类 / 函数的首条 docstring）。
    旧写法把 docstring 也算成"会被执行到"，于是一句"这里会拒 `X`"的说明就能让这条判据
    变绿，而生产面一条产出都没有 —— 那是假绿。判据只认表达式里的字面量。
    """
    out: set[str] = set()
    for path in SRC.rglob("*.py"):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except SyntaxError:      # pragma: no cover - 本仓不该有
            continue
        docstrings: set[int] = set()
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef,
                                 ast.AsyncFunctionDef)):
                body = getattr(node, "body", None) or []
                if (body and isinstance(body[0], ast.Expr)
                        and isinstance(body[0].value, ast.Constant)
                        and isinstance(body[0].value.value, str)):
                    docstrings.add(id(body[0].value))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                if len(node.value) < 200 and id(node) not in docstrings:
                    out.add(node.value)
    return out


# ====================================================================== a：被承诺的码真的存在


def promised_codes(text: str) -> list[str]:
    """这一段文本里被「受控拒 / 判红」语气承诺的码（去重保序）。"""
    out: list[str] = []
    for pat in _PROMISE:
        for m in pat.finditer(text):
            code = m.group(1)
            if code not in out:
                out.append(code)
    return out


def dead_promised_codes(texts: Mapping[str, str], literals: Iterable[str]) -> list[str]:
    """`[(角色, 码)]`：文案承诺了、而源码里没有一处产出它（空 = 全都有出处）。

    2026-11-22（CRIT-ALIGN）：判"有出处"的口径是出现在某个可执行字面量里（子串），
    不是"有一段字面量与它逐字相等"。理由是一条真实形态：`unknown_claim_id` 这个受控码
    由 `agent_g/revise_gates.py` 的拒信 f-string 产在「（拒因码 unknown_claim_id）」这一句
    里 —— 模型收到的就是那句话，它确实有出处；旧口径（集合里找等值串）会把它判成
    "只活在提示词里"。收紧的另一半见 `_src_literals`：docstring 不算，所以"只在说明里
    写过"仍然红。
    """
    have = [str(x) for x in literals]
    bad: list[str] = []
    for role, text in texts.items():
        for code in promised_codes(text):
            if not any(code in literal for literal in have):
                bad.append(f"{role}: `{code}`（文案说会被受控拒，源码里没有一处可执行字面量含它）")
    return bad


def test_a_every_promised_refusal_code_is_produced_somewhere() -> None:
    """a：提示词承诺的每一个受控码，源码里都有一处产出它的字面量。

    这一条抓的正是「教了一条已退场的闸」：`manuscript_points_elsewhere` 在 2026-11-13 随
    「稿里没有命题号」的裁定被删掉，提示词却还写着它 —— 模型会去等一条永远不来的拒信。
    """
    reg = _registry()
    texts = _prompts(reg)
    literals = _src_literals()
    bad = dead_promised_codes(texts, literals)
    assert not bad, "这些码只活在提示词里：\n  " + "\n  ".join(bad)

    # 非真空：扫到的码要够多（少得像"没扫到"就说明扫描器坏了）。
    # 2026-11-21 实测 26 个（其中 `legal_codes` / `machine_pass` 是"判红 / blocker"语气里
    # 的读数名，不是受控码 —— 两个方向都收的代价；它们都在源码里有字面量，所以不产生假红）。
    seen = sorted({c for text in texts.values() for c in promised_codes(text)})
    assert len(seen) >= 20, f"只扫到 {len(seen)} 个受控码 ⇒ 扫描面太小，这条判据接近空转"

    # 反真空 ①：假码必须被看见（否则这条判据只是在数"没写不等于写了"）
    poisoned = dict(texts)
    poisoned["A"] = texts["A"] + "\n这一步会被受控拒 `pa2_no_such_code_anywhere`。\n"
    assert dead_promised_codes(poisoned, literals), "反真空失效：假的受控码没被报出来"

    # 反真空 ②：把真码的全部载体从源码字面量集合里摘掉 ⇒ 同一处承诺必须红
    # （2026-11-22：判据改成"子串出现在某个字面量里"，所以摘的是"含它的每一条字面量"，
    # 不是"与它等值的那一条"—— 逐字等值那种摘法在一个码由 f-string 产出的形态上空转）
    drop = seen[0]
    carriers = {literal for literal in literals if drop in literal}
    assert carriers, f"{drop} 不在源码字面量里 ⇒ 反真空挑错了靶子"
    assert dead_promised_codes(texts, literals - carriers), (
        f"反真空失效：把 {drop} 的字面量载体全部摘掉之后，承诺它的那几句仍然判「有出处」")


# ====================================================================== b：参数形状 / 字段名


def _top_kwargs(args: str) -> list[str]:
    """调用参数体里的顶层具名参数（`items=[{...}]` 里那层不算）。"""
    return [m.group(1) for m in _ARG_KW.finditer(args)]


def _declared_by_action() -> dict[tuple[str, str], set[str]]:
    return {(role, spec.action): set((spec.params or {}).get("properties") or {})
            for role, specs in CAP.CAPABILITIES.items() for spec in specs}


def _item_schema(spec: Any, key: str) -> dict:
    props = ((spec.params or {}).get("properties") or {})
    return ((props.get(key) or {}).get("items") or {})


def call_shape_problems(
    role: str,
    text: str,
    *,
    registry: Any,
    declared: Mapping[tuple[str, str], set[str]],
) -> list[str]:
    """这一段提示词里每一个调用形与声明的差（空 = 对得上）。

    只判本角色拿得到的东西：`own.<动作>` 只判本角色声明过的动作（伙伴表里转述别人的
    动作归 `tests/_prompt_surface.py` 那一层）；工具形只判本角色工具面里的那几件。
    """
    out: list[str] = []
    own_specs = {spec.action: spec for spec in CAP.CAPABILITIES.get(role, ())}
    tool_specs = {spec.name: spec for spec in registry.for_role(role)}
    for m in _OWN_CALL.finditer(text):
        action, args = m.group(1), m.group(2)
        spec = own_specs.get(action)
        if spec is None:
            continue          # 转述别的角色的动作（跨面那一层管）
        want = declared.get((role, action), set())
        for kw in _top_kwargs(args):
            if kw not in want:
                out.append(f"{role}: own.{action}({kw}=…) 的 {kw} 不在声明里"
                           f"（声明：{sorted(want)}）")
    for name, spec in tool_specs.items():
        for m in re.finditer(r"(?<![A-Za-z0-9_.])" + re.escape(name) + r"\s*\(([^()]*)\)", text):
            want = set((spec.params or {}).get("properties") or {})
            for kw in _top_kwargs(m.group(1)):
                if kw not in want:
                    out.append(f"{role}: {name}({kw}=…) 的 {kw} 不在声明里"
                               f"（声明：{sorted(want)}）")
    # `items=[{…}]` / `entries=[{…}]` 的内层键：这是一层顶层 kw 扫不到的声明面
    for m in _ITEM_LIST.finditer(text):
        key, body = m.group(1), m.group(2)
        target = next((s for s in tool_specs.values()
                       if key in ((s.params or {}).get("properties") or {})), None)
        if target is None:
            continue
        allowed = set((_item_schema(target, key).get("properties") or {}))
        if not allowed:
            continue
        for km in _ITEM_KEY.finditer(body):
            name = km.group(1) or km.group(2)
            if name not in allowed:
                out.append(f"{role}: {target.name} 的 {key}[].{name} 不在这一项的 schema 里"
                           f"（允许：{sorted(allowed)}）")
    return out


def test_b_taught_call_shapes_match_the_declaration() -> None:
    """b：渲染产物里每个 `own.<动作>(kw=…)` / 工具调用 / `items[]` 内层键都对得上声明。

    反例（2026-11-21 修掉的两个）都是这一条的正控靶子：
    `lit.admit(items=[{"slot": …, "relevance": …}])`（内层键）与 `ingest_manuscript` 的
    `path_group`（`own` 那一类，此前整类没判）。
    """
    reg = _registry()
    texts = _prompts(reg)
    declared = _declared_by_action()
    bad: list[str] = []
    for role, text in texts.items():
        bad += call_shape_problems(role, text, registry=reg, declared=declared)
    assert not bad, "这些调用形照写会被参数门拒：\n  " + "\n  ".join(bad)

    # 反真空 ①：顶层 kw 写错必须被看见
    poisoned = texts["B"] + "\nown.ingest_manuscript(bogus_param=1, manuscript=\"x\")\n"
    assert call_shape_problems("B", poisoned, registry=reg, declared=declared), (
        "反真空失效：顶层未声明键没被报出来")
    # 反真空 ②：`items[]` 的内层键写错必须被看见（这正是此前漏掉的那一层）
    poisoned = texts["A"] + "\nlit.admit(items=[{\"slot\": \"cand:1\", \"relevance\": \"x\"}])\n"
    assert any("relevance" in one for one in
               call_shape_problems("A", poisoned, registry=reg, declared=declared)), (
        "反真空失效：items[] 的内层未声明键没被报出来 —— 这一层就是 2026-11-21 修掉的那一处")
    # 反真空 ③：把声明里真被调用形用到的 `conflict` 摘掉 ⇒ B 的那一句必须红
    trimmed = dict(declared)
    trimmed[("B", "ingest_manuscript")] = (
        set(declared[("B", "ingest_manuscript")]) - {"conflict"})
    assert any("conflict" in one for one in
               call_shape_problems("B", texts["B"], registry=reg, declared=trimmed)), (
        "反真空失效：声明里去掉 conflict 之后，教它那一句仍然判「对得上」")

    # 非真空：真的扫到了调用形（提示词里 `own.<动作>(…)` 只有少数几处 —— 其余是
    # 短名或纯散文；`items[]/entries[]` 的两种写法都要扫到）
    own_calls = sum(len(_OWN_CALL.findall(text)) for text in texts.values())
    item_lists = sum(len(_ITEM_LIST.findall(text)) for text in texts.values())
    assert own_calls >= 2, f"只扫到 {own_calls} 个 own 调用形 ⇒ 扫描面太小"
    assert item_lists >= 2, f"只扫到 {item_lists} 个 items[]/entries[] 形状 ⇒ 内层判据近乎空转"


# ====================================================================== c：三处旧句的反例


def stale_anchor_problems(texts: Mapping[str, str],
                          manuals: Mapping[str, str]) -> list[str]:
    """旧句（已判错的教法）还在不在；在就报（空 = 三处都已经是修后形态）。"""
    out: list[str] = []
    for role, stale, why in _STALE_ANCHORS:
        where = dict(texts)
        where.update({f"{r}#manual": m for r, m in manuals.items()})
        for key, body in where.items():
            if stale in body:
                out.append(f"{key}: 旧句还在（{stale!r}）—— {why}")
    return out


def test_c_the_three_stale_anchors_stay_gone() -> None:
    """c：三处「文案说一条、闸做另一条」的旧句必须已经不在（逐字锚点）。

    反真空：把旧句塞回任意一格 ⇒ 同一个检查器必须报（不是"恰好没有"）。
    """
    reg = _registry()
    texts = _prompts(reg)
    manuals = {role: _manual(role) for role in ("A", "B")}
    assert not stale_anchor_problems(texts, manuals), "\n  ".join(stale_anchor_problems(texts, manuals))

    poisoned = dict(texts)
    poisoned["A"] = texts["A"] + "\n" + _STALE_ANCHORS[0][1] + "\n"
    assert stale_anchor_problems(poisoned, manuals), "反真空失效：塞回旧句之后仍然判「干净」"
    # 修后的形态真的在（否则"旧句不在"可能只是因为整段被删了）
    assert "`availability` 逐条给" in texts["A"], "A 的那一句没有改成「availability 逐条给」"
    assert "稿里没有命题号" in texts["B"], "B 的那一句没有改成「稿里没有命题号」"
    assert "path_group" in manuals["B"], "B 的手册没把优化线的 `path_group` 坐标写出来"


# ====================================================================== d：声明面漏了实现真收的形参


def impl_only_params() -> dict[tuple[str, str], set[str]]:
    """`(角色, 动作)` -> 实现收了、声明没写、也不在接缝表里的形参。"""
    import inspect

    out: dict[tuple[str, str], set[str]] = {}
    for role, specs in CAP.CAPABILITIES.items():
        if not specs:
            continue
        cls = CAP._agent_class(role)
        for spec in specs:
            sig = inspect.signature(getattr(cls, spec.handler_name))
            named = {n for n, p in sig.parameters.items()
                     if p.kind in (inspect.Parameter.POSITIONAL_OR_KEYWORD,
                                   inspect.Parameter.KEYWORD_ONLY)}
            named.discard("self")
            declared = set((spec.params or {}).get("properties") or {})
            seams = {p for (r, a, p) in CAP.PARAM_SEAMS if (r, a) == (role, spec.action)}
            extra = named - declared - seams
            if extra:
                out[(role, spec.action)] = extra
    return out


def unregistered_declaration_gaps(gaps: Mapping[tuple[str, str], set[str]],
                                  registered: Mapping[tuple[str, str], tuple[frozenset[str], str]]
                                  ) -> list[str]:
    """`[(角色.动作, 差在哪)]`：实现独有形参与登记表对不上（空 = 一致）。"""
    out: list[str] = []
    for key in sorted(set(gaps) | set(registered)):
        live = set(gaps.get(key) or ())
        want = set(registered.get(key, (frozenset(), ""))[0])
        if live != want:
            out.append(f"{key[0]}.{key[1]}: 实现独有 {sorted(live)} / 登记 {sorted(want)}")
    return out


def test_d_implementation_only_params_are_registered() -> None:
    """d：实现侧独有形参必须逐条登记（新的一格、或登记过期，都红）。

    为什么值得一条：提示词渲染的是声明，而模型照提示词写；一个实现真收、声明没写的
    形参有两个去处 —— 要么补声明（模型可以用），要么登记成内部形参（明说不用教）。
    两种都不做，它就既不可用、也看不见（`path_group` / `request_ids` 都长这样）。
    """
    gaps = impl_only_params()
    bad = unregistered_declaration_gaps(gaps, _INTERNAL_ONLY)
    assert not bad, "实现独有形参与登记表对不上：\n  " + "\n  ".join(bad)
    for (role, action), (props, why) in _INTERNAL_ONLY.items():
        assert props, f"{role}.{action} 登记了空集合 —— 空登记等于没登记"
        assert why.strip(), f"{role}.{action} 没写理由 ⇒ 复核者无从判断该不该留"

    # 反真空：把 `request_ids` 从声明里摘掉（模拟"声明又漏了"）⇒ 必须报
    poisoned = dict(gaps)
    poisoned[("A", "run_once")] = {"request_ids"}
    assert unregistered_declaration_gaps(poisoned, _INTERNAL_ONLY), (
        "反真空失效：声明漏了 request_ids 之后，登记表仍然判「一致」")
    # 反真空：登记过期（实现已经不收了）也必须报
    stale = {k: v for k, v in gaps.items() if k != ("G", "register_dependency")}
    assert unregistered_declaration_gaps(stale, _INTERNAL_ONLY), (
        "反真空失效：某个内部形参不再存在时，登记表过期没被报出来")
