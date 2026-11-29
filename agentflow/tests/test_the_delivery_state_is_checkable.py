# -*- coding: utf-8 -*-
r"""判据（规矩 5）：渲染面必须写清「交付状态」；做数学的五个角色还必须写清「方法学」。

## 为什么要有这一条（真机读数）

`draft/192` 规矩 5 逐字：「提示词要明确期望的交付状态是什么样的，不是只教规矩，要教怎么做数学
（特别是那些真正做数学的角色）」。改前每个角色只有一句「你这一岗的交付物：…」，它说的是「东西
叫什么」，没说「这次交给谁、什么形态、核哪几格、什么样算做完」，也没有一个做数学的角色拿到
「这道题怎么拆成可判步骤」。

`projects/lp-ball-13/14/15` 的现场读数（`runs/*.json` 的 `steps[].result`）：

- V 在 19 趟收工里拿了「没有 notify 表」——deliverable 只写台账文件，没写「交给谁」；
  `notify.to` 又写成 `t-000001` 这种台账号（收件人只认 A–H / M），同一形态 5 次；
- E 有 4 次被 `verify.run_experiment` 拒在参数/证据形状上（缺 `script_path`、
  `certificate` 只对穷举有效、`refutes` 没带 `counterexample`）——deliverable 没写「哪些字段
  是这一条算做完的判据」；
- F 有 1 次 `attack.create_plan` 被拒在 `subgoals[0] 缺少 sid/text/owner`；B / D / G 各有
  数次 `table.list` 拿不存在的字段（`exp_id` / `manuscript_id` / `exhaustive`）——交付形态是猜的；
- C 的 `analysis_reports` 在 `projects/mp3` 是 0 行（而 `statements` 6 行）——它算完了却没登记。

## 判据 a：每个角色渲染面里的「交付状态」四要素

`brief_sections(role)` 的 `DELIVERABLE` 那一格按顺序写出 `交给谁：` / `形态：` / `可核字段：` /
`算做完：`，且：

1. 交给谁：点名一个真实角色（`schema.ROLES` 或 M）或「用户 / 父」；
2. 形态：点到一张台账表，或一个盘上文件后缀（`.md` / `.jsonl` / `.json` / `.lean` / …）；
3. 可核字段：至少两个反引号记号，且至少一个 `表.字段` 能在 `schema.TABLES` 的 row 类型上
   逐字查到（V 例外：它没有写集，凭据是文件账本，按 `v_vocab.REQUIRED_FIELDS` 核）；
4. 算做完：必须复用「可核字段」里点过的至少一个字段名 —— 否则「算做完」说的不是那几格。

## 判据 b：五个做数学的角色有「方法学」，且能按它拆步骤

D / E / F / G / B 的 policy 里必须有一条以「方法学」开头的条目：至少五步（①②③④⑤），
每一步都要有一个活的锚点（`表.字段` 查得到 / 该角色工具面上的工具 / 该角色在册动作），
且整条要分别命中这几件事的锚点（题面见 `METHOD_REQUIRED`）：命题化 / 可判 / 实验读结果 /
V 能逐行审的证明形态 / 台账登记。

## 反真空（这一条自己也承重）

- 抠掉四个标签里的任意一个 ⇒ 判据 a 必红；把某一格的值清空 ⇒ 也红；
- 把可核字段里的一个真字段改成编的名字 ⇒ 红（证明第 3 条不是「有几个反引号就算」）；
- 抠掉方法学的任意一步 ⇒ 判据 b 必红；抽掉任一必需锚点 ⇒ 也红；
- 一份「要认真交付、确保质量」的空话 ⇒ 必红。
"""
from __future__ import annotations

import dataclasses
import re

import pytest

from agentflow import agent_prompts as AP
from agentflow import capabilities as C
from agentflow import schema as S
from agentflow import v_vocab as VV
from agentflow.tools import ToolRegistry, build_registry

#: 与 `test_agent_prompts.ALL_ROLES` 同一份口径：可召唤的 A-H 加主控。
ALL_ROLES: tuple[str, ...] = tuple(S.ROLES) + (S.CONDUCTOR_ROLE,)

#: 真做数学的五个角色：D 立题、E 实验、F 攻坚、G 成稿、B 登记。
MATH_ROLES: tuple[str, ...] = ("B", "D", "E", "F", "G")

#: 交付状态四要素的标签（顺序即渲染顺序）。
DELIVERY_LABELS: tuple[str, ...] = ("交给谁：", "形态：", "可核字段：", "算做完：")

#: 反真空下限：四要素写全的交付物不可能短于这个数。
MIN_DELIVERY_CHARS = 120

#: 方法学至少要拆成五步（每一步都要能单独核）。
MIN_METHOD_STEPS = 5

#: 方法学那一条至少要这么长（写「要严谨」三条空话凑不出这个数）。
MIN_METHOD_CHARS = 200

#: 每个做数学的角色必须点到的锚点（对应规矩 5 的五件事：命题化 / 可判 / 实验读结果 /
#: V 能逐行审的形态 / 台账登记）。这些名字都由本文件现查：表在 `schema.TABLES` 里、
#: 动作在 `capabilities.find_action` 里、工具在该角色的工具面上。
METHOD_REQUIRED: dict[str, tuple[str, ...]] = {
    "B": ("statements.quote_verified", "relations.quote",
          "own.open_polish_copy", "statements.bits"),
    "D": ("research_questions.question", "conjectures.testable",
          "F.create_plan", "attack_plans.status"),
    "E": ("verify.run_experiment", "experiments.result",
          "experiments.counterexample", "experiments.exit_code"),
    "F": ("attack.create_plan", "attack.step",
          "attack_plans.status", "conjectures.testable"),
    "G": ("doc.compose_claim", "doc.build_document",
          "documents.claims", "doc.write_mapping"),
}

#: 枚举步号（方法学按这个拆步）。
_STEP_MARK = re.compile(r"[①②③④⑤⑥⑦⑧⑨⑩]")
#: 一个裸标识符（字段名 / 表名 / 动作名）。
_BARE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
#: 盘上文件后缀（交付形态那一格：文件也算形态）。
_FILE_SUFFIX = re.compile(r"\.(md|jsonl|json|lean|log|tex|pdf|py)\b")
#: 角色号（大小写敏感；两边不是英文字母）。
_ROLE_LETTER = re.compile(r"(?<![A-Za-z])([A-HLMV])(?![A-Za-z])")


@pytest.fixture(scope="module")
def registry() -> ToolRegistry:
    """与 `test_agent_prompts.py` 同一张注册表（不带工作区：这是如实的那份面）。"""
    return build_registry().registry


# ------------------------------------------------------------------ 读数面（纯函数）
def _deliverable_text(role: str) -> str:
    """`brief_sections` 渲染出来的 `DELIVERABLE` 正文（含「你这一岗的交付物：」前缀）。"""
    for name, _order, text in AP.brief_sections(role):
        if name == "DELIVERABLE":
            return str(text)
    return ""


def _segments(deliverable: str) -> dict[str, str]:
    """把交付物按四个标签切成四段（顺序不对或缺标签 ⇒ 空 dict）。"""
    marks: list[tuple[str, int]] = []
    start = 0
    for label in DELIVERY_LABELS:
        i = deliverable.find(label, start)
        if i < 0:
            return {}
        marks.append((label, i))
        start = i + len(label)
    out: dict[str, str] = {}
    for n, (label, i) in enumerate(marks):
        end = marks[n + 1][1] if n + 1 < len(marks) else len(deliverable)
        out[label] = deliverable[i + len(label):end]
    return out


def _field_exists(table: str, field: str) -> bool:
    """`table.field` 是不是 `schema.TABLES` 上真有的那一格（现查 row 类型）。"""
    meta = S.TABLES.get(table)
    if not isinstance(meta, dict):
        return False
    row = meta.get("row")
    if row is None or not dataclasses.is_dataclass(row):
        return False
    return field in {f.name for f in dataclasses.fields(row)}


def _anchors(text: str, role: str, registry: ToolRegistry) -> set[str]:
    """这段文本里每个反引号记号落在哪一类活锚点上（`field` / `tool` / `action` / `table`）。"""
    names = {str(n) for n in registry.names()}
    surface = {str(spec.name) for spec in registry.for_role(role)}
    kinds: set[str] = set()
    for raw in re.findall(r"`([^`]+)`", text):
        for piece in re.split(r"[ /、，,（）()]+", raw):
            token = piece.strip().strip("。；;：:")
            if not token:
                continue
            if "." in token:
                head, _, tail = token.partition(".")
                tail = tail.split("[")[0]
                if _field_exists(head, tail):
                    kinds.add("field")
                elif head in (*S.ROLES, S.CONDUCTOR_ROLE) and C.find_action(head, tail):
                    kinds.add("action")
                elif head == "own" and C.find_action(role, tail):
                    # `own.<动作>` 是动作命名空间（B 的那一族），不是工具名。
                    kinds.add("action")
                elif token in names and token in surface:
                    kinds.add("tool")
            elif token in S.TABLES:
                kinds.add("table")
    return kinds


def _recipient_ok(segment: str) -> bool:
    """`交给谁` 那一格至少点到一个真实角色，或「用户 / 父」这类确定收件人。"""
    if "用户" in segment or "父" in segment:
        return True
    return bool(_ROLE_LETTER.search(segment))


def _delivery_problems(role: str, deliverable: str, registry: ToolRegistry) -> list[str]:
    """交付状态四要素的逐条问题（空列表 = 这一格成立）。"""
    bad: list[str] = []
    text = str(deliverable or "")
    if len(text) < MIN_DELIVERY_CHARS:
        bad.append(f"交付物只有 {len(text)} 字（下限 {MIN_DELIVERY_CHARS}）⇒ 四要素写不全")
    segs = _segments(text)
    if not segs:
        return bad + [f"没有按顺序写出四个标签 {DELIVERY_LABELS}：{text[:80]!r}"]

    for label in DELIVERY_LABELS:
        if not segs[label].strip(" ；。，、:：\n\t"):
            bad.append(f"「{label}」后面的值是空的")

    if not _recipient_ok(segs["交给谁："]):
        bad.append(f"「交给谁」没有点到真实角色 / 用户 / 父：{segs['交给谁：'][:80]!r}")

    form = segs["形态："]
    if not (_FILE_SUFFIX.search(form)
            or any(t in form for t in S.TABLES)):
        bad.append(f"「形态」既没有台账表也没有盘上文件：{form[:80]!r}")

    fields = segs["可核字段："]
    tokens = re.findall(r"`([^`]+)`", fields)
    if len(tokens) < 2:
        bad.append(f"「可核字段」只点到 {len(tokens)} 格（下限 2）：{fields[:80]!r}")
    if role == "V":
        # V 没有写集：它的凭据是文件账本，核 `v_vocab.REQUIRED_FIELDS` 那三格。
        bare = set(_BARE.findall(fields))
        missing = [f for f in VV.REQUIRED_FIELDS if f not in bare]
        if missing:
            bad.append(f"V 的文件账本缺这几格：{missing}")
    elif "field" not in _anchors(fields, role, registry):
        bad.append(f"「可核字段」里没有一格是 `表.字段` 查得到的：{fields[:120]!r}")

    done = segs["算做完："]
    field_names = set(_BARE.findall(fields))
    if not (field_names & set(_BARE.findall(done))):
        bad.append("「算做完」没有复用「可核字段」里的任何一格 ⇒ 完成判据核不到那几栏")
    return bad


def _method_blocks(policy: object) -> list[str]:
    """policy 里以「方法学」开头的那几条（空列表 = 没有）。"""
    return [str(x) for x in policy if "方法学" in str(x)]


def _steps(text: str) -> list[str]:
    """按 ①②③… 把方法学切成步（第 0 段是标题，不算步）。"""
    parts = [p.strip() for p in _STEP_MARK.split(text)]
    return [p for p in parts[1:] if p]


def _method_problems(role: str, policy: object, registry: ToolRegistry) -> list[str]:
    """方法学的逐条问题（空列表 = 这一格成立）。"""
    blocks = _method_blocks(policy)
    if not blocks:
        return [f"{role} 的 policy 里没有「方法学」那一条"]
    text = blocks[0]
    bad: list[str] = []
    if len(text) < MIN_METHOD_CHARS:
        bad.append(f"方法学只有 {len(text)} 字（下限 {MIN_METHOD_CHARS}）⇒ 只有纪律没有做法")
    steps = _steps(text)
    if len(steps) < MIN_METHOD_STEPS:
        bad.append(f"方法学只拆出 {len(steps)} 步（下限 {MIN_METHOD_STEPS}）：{text[:80]!r}")
    for n, step in enumerate(steps, 1):
        if not _anchors(step, role, registry):
            bad.append(f"第 {n} 步没有任何可核锚点（表.字段 / 工具 / 动作都没有）：{step[:60]!r}")
    missing = [t for t in METHOD_REQUIRED.get(role, ()) if t not in text]
    if missing:
        bad.append(f"方法学缺这些锚点（拆步骤时指不到实处）：{missing}")
    return bad


# ------------------------------------------------------------------ 判据 a
def test_every_role_states_the_delivery_state_in_its_rendered_face(
        registry: ToolRegistry) -> None:
    """a：十一个角色渲染出来的提示词里都有「交付状态」四要素，且逐条成立。"""
    problems: list[str] = []
    for role in ALL_ROLES:
        deliverable = _deliverable_text(role)
        assert deliverable, f"{role} 渲染面里没有 DELIVERABLE 段"
        rendered = AP.system_prompt(role, registry=registry, task="把这条链路走一遍",
                                    workspace_root="D:/x")
        assert deliverable in rendered, (
            f"{role} 的交付物没有原样进渲染面（判据在判一段不渲染的文本）")
        for one in _delivery_problems(role, deliverable, registry):
            problems.append(f"{role}: {one}")
    assert problems == [], "这些角色的交付状态不可核：\n  - " + "\n  - ".join(problems)


# ------------------------------------------------------------------ 判据 b
@pytest.mark.parametrize("role", MATH_ROLES)
def test_the_math_roles_carry_a_methodology_that_splits_into_steps(
        role: str, registry: ToolRegistry) -> None:
    """b：五个做数学的角色拿得到「这道题怎么拆成可判步骤」的方法学。"""
    policy = AP.ROLE_BRIEFS[role].policy
    problems = _method_problems(role, policy, registry)
    assert problems == [], f"{role} 的方法学不可核：\n  - " + "\n  - ".join(problems)
    block = _method_blocks(policy)[0]
    rendered = AP.system_prompt(role, registry=registry, task="把这条链路走一遍",
                                workspace_root="D:/x")
    assert block in rendered, f"{role} 的方法学没有进渲染面"


# ------------------------------------------------------------------ 反真空（交付状态）
def test_dropping_any_delivery_element_turns_the_check_red(
        registry: ToolRegistry) -> None:
    """反真空：四个标签逐个抠掉、或把某一格的值清空 ⇒ 判据 a 必须报。"""
    for role in ALL_ROLES:
        deliverable = _deliverable_text(role)
        assert _delivery_problems(role, deliverable, registry) == [], \
            f"前提不成立：{role} 本来就红"
        for label in DELIVERY_LABELS:
            doctored = deliverable.replace(label, "")
            assert _delivery_problems(role, doctored, registry), \
                f"抠掉「{label}」之后判据仍然绿（{role}）"
        segs = _segments(deliverable)
        for label in DELIVERY_LABELS:
            victim = segs[label].strip(" ；。，、:：\n\t")[:20]
            assert victim, (role, label)
            doctored = deliverable.replace(segs[label], "", 1)
            assert _delivery_problems(role, doctored, registry), \
                f"清空「{label}」的值之后判据仍然绿（{role}）"


def test_a_fabricated_field_name_is_caught(registry: ToolRegistry) -> None:
    """反真空：把「可核字段」里的一格改成编的名字 ⇒ 必红（不是有几个反引号就算）。"""
    checked = 0
    for role in ALL_ROLES:
        section = _deliverable_text(role)
        fields = _segments(section)["可核字段："]
        if role == "V":
            doctored_fields = fields.replace("proof_sha256", "no_such_field")
            assert doctored_fields != fields, "前提：V 的账本格 proof_sha256 不在可核字段里"
        else:
            doctored_fields = fields
            for token in re.findall(r"`([^`]+)`", fields):
                if "." not in token:
                    continue
                head, _, tail = token.partition(".")
                if _field_exists(head, tail.split("[")[0]):
                    doctored_fields = doctored_fields.replace(token, "no_such_field")
            assert doctored_fields != fields, f"前提：{role} 的可核字段里没有一格真字段"
        doctored = section.replace(fields, doctored_fields, 1)
        assert doctored != section, role
        assert _delivery_problems(role, doctored, registry), \
            f"编出来的字段名没被抓住（{role}）"
        checked += 1
    assert checked == len(ALL_ROLES), f"只核了 {checked} 个角色"


def test_generic_words_without_a_delivery_state_are_red(registry: ToolRegistry) -> None:
    """反真空：只有空话（「要认真交付、确保质量」）的交付物 ⇒ 必红。"""
    vague = "要认真交付，确保质量。"
    hits = _delivery_problems("A", vague, registry)
    assert hits, "空话交付物没有被判红"
    assert any("标签" in one or "四要素" in one for one in hits), hits


# ------------------------------------------------------------------ 反真空（方法学）
@pytest.mark.parametrize("role", MATH_ROLES)
def test_dropping_any_method_step_or_anchor_turns_red(
        role: str, registry: ToolRegistry) -> None:
    """反真空：抠掉方法学的任意一步 ⇒ 必红；抽掉任一必需锚点 ⇒ 也红。"""
    policy = AP.ROLE_BRIEFS[role].policy
    assert _method_problems(role, policy, registry) == [], f"前提不成立：{role} 本来就红"
    block = _method_blocks(policy)[0]
    steps = _steps(block)
    assert len(steps) >= MIN_METHOD_STEPS, (role, len(steps))

    for mark in _STEP_MARK.findall(block):
        cut = block.find(mark)
        assert cut >= 0
        doctored_block = block[:cut].rstrip()
        assert doctored_block != block, (role, mark)
        doctored = tuple(doctored_block if x == block else x for x in policy)
        assert _method_problems(role, doctored, registry), \
            f"抠掉 {mark} 那一步之后判据仍然绿（{role}）"

    for token in METHOD_REQUIRED[role]:
        doctored_block = block.replace(token, "已删除的记号")
        doctored = tuple(doctored_block if x == block else x for x in policy)
        assert _method_problems(role, doctored, registry), \
            f"抽掉必需锚点 {token} 之后判据仍然绿（{role}）"


def test_a_method_that_is_only_discipline_is_red(registry: ToolRegistry) -> None:
    """反真空：只写「要严谨、要反复检查」这种纪律 ⇒ 必红（没有可判步骤）。"""
    discipline = ("方法学：要严谨。① 要认真。② 要仔细。③ 要反复检查。④ 要确保正确。"
                  "⑤ 要保证质量。")
    hits = _method_problems("E", (discipline,), registry)
    assert hits, "只有纪律的方法学没有被判红"
    assert any("锚点" in one or "步" in one for one in hits), hits
