# -*- coding: utf-8 -*-
"""判据（2026-12-18，L4）：`example` 的教学必须出现在“生产它的动作”那一面。

## 这一份钉什么

L4 调查的根因：`玩具例子写 example` 那句只在 `attackround.PRODUCT_SPECS["proof"]`，
而它只由 `_attack_prompt`（F 不交 `product`、走 `_reason_self` 时才印）渲染 —— 真机
115 次 F `attack.step` 里 113 次带 `product`，常用路看不到“什么时候写 example”；
F 的常驻手册「你造的例子」只说“落成手稿条目”，从不提 `proposition_kind="example"`；
E 的 system prompt 一次“玩具例子”都没有。

本笔把教学绑到生产动作旁：
- F 常驻手册「推进-中间成果一处一条」的「你造的例子」段写明
  `proposition_kind="example"`、不写按 `conjecture` 落、G 用 `Example` 环境；
- `attackround.PRODUCT_SPECS["proof"]` 与 `HANDED_PRODUCT_SCHEMA["proposition_kind"]`
  的字段描述都写“玩具例子 / 反例构造写 `example`”；
- E 的「穷举证明」手册写明 `kind="example"` 的边界：只有穷举证明（e-proof，三件套齐）
  才落 example，普通数值（e-num）仍 conjecture。

## 判据

- a：F 的渲染提示词里「玩具例子」+ `proposition_kind` + `example` 同在（常驻手册那一段）；
- b：`PRODUCT_SPECS["proof"]` 与 `HANDED_PRODUCT_SCHEMA["properties"]["proposition_kind"]`
  的 description 都含 `玩具例子`、`反例构造`、`example`；
- c：E 的渲染提示词里含 `玩具例子`、`e-proof`、`e-num`、`kind="example"`、`conjecture`；
- d：反向/回归 —— `HANDED_PRODUCT_KINDS` 仍是 `("proof","reduction")`（不把命题种类教成 `kind`）；
  `evidencebits.KIND_UPGRADE_TARGETS == ("theorem","lemma")`（默认 conjecture 永远不会变成
  example ⇒ 必须在建档时声明）；`CONJECTURE_START_KINDS` 仍是 `("conjecture","concept")`
  （example 仍走 V 签，不放宽 B-2）；
- e：反真空 —— 逐条从副本里删掉锚点 ⇒ 同一个 `_missing` 必报它。
"""
from __future__ import annotations

import pathlib
import sys

import pytest

SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from agentflow import agent_prompts as AP       # noqa: E402
from agentflow import agent_skills as AS        # noqa: E402
from agentflow import attackround as AR         # noqa: E402
from agentflow import evidencebits as EB        # noqa: E402
from agentflow.agent_b import register_statement as RS  # noqa: E402
from agentflow.tools import build_registry      # noqa: E402

#: F 渲染面里常驻手册「推进-中间成果一处一条」的 example 教学锚点。
F_TEACH_ANCHORS = (
    "玩具例子",
    '`proposition_kind`',
    '"proposition_kind": "example"',
    "conjecture",
    "Example",
)

#: 只查手册正文时的锚点（`proposition_kind` 的反引号写法在 F 的 policy 里，不在手册里）。
F_MANUAL_ANCHORS = (
    "玩具例子",
    '"proposition_kind": "example"',
    "conjecture",
    "Example",
)

#: E 的「穷举证明」手册里新增的 example 边界锚点。
E_TEACH_ANCHORS = (
    "玩具例子",
    "e-proof",
    "e-num",
    'kind="example"',
    "conjecture",
)

#: `PRODUCT_SPECS["proof"]` / `proposition_kind` schema description 的必含词。
SCHEMA_ANCHORS = ("玩具例子", "反例构造", "example")


@pytest.fixture(scope="module")
def prompts() -> dict[str, str]:
    reg = build_registry().registry
    return {role: AP.system_prompt(role, registry=reg) for role in ("F", "E")}


def _missing(text: str, anchors: tuple[str, ...]) -> list[str]:
    """缺的锚点（空列表 = 全在）。反真空用它：删掉 / 换掉 ⇒ 必非空。"""
    return [anchor for anchor in anchors if anchor not in text]


def test_a_f_prompt_teaches_example_at_the_producing_action(prompts: dict[str, str]) -> None:
    """a：F 的渲染提示词（常驻手册）里真讲到了 example 的写法。"""
    text = prompts["F"]
    missing = _missing(text, F_TEACH_ANCHORS)
    assert not missing, f"F 的渲染提示词缺 example 教学锚点：{missing}"
    # 这段教学必须落在 F 的手册里（不是只在别的段里凑巧出现）
    f_manual = "\n".join(s.body for s in AS.CATALOG["F"])
    missing_manual = _missing(f_manual, F_MANUAL_ANCHORS)
    assert not missing_manual, f"F 的手册正文缺 example 教学锚点：{missing_manual}"


def test_b_product_specs_and_schema_teach_example() -> None:
    """b：`PRODUCT_SPECS["proof"]` 与 `proposition_kind` 的 schema 描述都说“玩具例子/反例构造写 example”。"""
    spec = AR.PRODUCT_SPECS["proof"]
    assert "proposition_kind" in spec and "example" in spec, spec
    assert "玩具例子" in spec, f"PRODUCT_SPECS['proof'] 没提玩具例子：{spec[-260:]}"
    assert "反例构造" in spec, f"PRODUCT_SPECS['proof'] 没提反例构造：{spec[-260:]}"

    schema_desc = AR.HANDED_PRODUCT_SCHEMA["properties"]["proposition_kind"]["description"]
    mu = _missing(schema_desc, SCHEMA_ANCHORS)
    assert not mu, f"HANDED_PRODUCT_SCHEMA.proposition_kind.description 缺：{mu}"
    assert "conjecture" in schema_desc, schema_desc
    assert "proposition_kind" in AR.PRODUCT_SPECS["proof"]


def test_c_e_prompt_teaches_the_eproof_boundary(prompts: dict[str, str]) -> None:
    """c：E 的渲染提示词（「穷举证明」手册）写明 example 只在 e-proof 生效。"""
    text = prompts["E"]
    missing = _missing(text, E_TEACH_ANCHORS)
    assert not missing, f"E 的渲染提示词缺 e-proof/e-num 的 example 边界：{missing}"
    e_manual = "\n".join(s.body for s in AS.CATALOG["E"])
    missing_manual = _missing(e_manual, E_TEACH_ANCHORS)
    assert not missing_manual, f"E 的手册正文缺 example 边界：{missing_manual}"


def test_d_example_does_not_bypass_the_existing_gates() -> None:
    """d：不把命题种类教成 `kind`、不放宽 kind 升级 / B-2 首登（example 仍走 V 签）。"""
    assert AR.HANDED_PRODUCT_KINDS == ("proof", "reduction"), AR.HANDED_PRODUCT_KINDS
    assert tuple(EB.KIND_UPGRADE_TARGETS) == ("theorem", "lemma"), EB.KIND_UPGRADE_TARGETS
    assert tuple(RS.CONJECTURE_START_KINDS) == ("conjecture", "concept"), RS.CONJECTURE_START_KINDS
    # `kind` 的枚举只收产物类别；命题种类在 `proposition_kind` 那一格
    kind_desc = AR.HANDED_PRODUCT_SCHEMA["properties"]["kind"]["description"]
    assert "example" not in kind_desc, f"`kind` 的说明又教回了 example：{kind_desc}"
    assert "proposition_kind" not in kind_desc, f"`kind` 的说明混进了 proposition_kind：{kind_desc}"


@pytest.mark.parametrize("role,anchors", [
    ("F", F_TEACH_ANCHORS),
    ("E", E_TEACH_ANCHORS),
])
def test_e_reverse_vacuum_removing_any_anchor_turns_the_detector_red(
    prompts: dict[str, str], role: str, anchors: tuple[str, ...],
) -> None:
    """e：逐条删掉锚点（换成占位符）⇒ `_missing` 必须点出它。"""
    assert anchors, "锚点表是空的 ⇒ 判据在扫空集"
    text = prompts[role]
    for anchor in anchors:
        assert anchor in text, f"装置前提不成立：{role} 的提示词本来就没有 {anchor!r}"
        broken = text.replace(anchor, "〔删〕")
        missing = _missing(broken, anchors)
        assert anchor in missing, f"从 {role} 的提示词删掉 {anchor!r} 后 `_missing` 没报它"


def test_f_reverse_vacuum_for_schema_descriptions() -> None:
    """e2：`PRODUCT_SPECS` / schema description 删掉锚点 ⇒ 同一个 `_missing` 必报。"""
    spec = AR.PRODUCT_SPECS["proof"]
    for anchor in ("玩具例子", "反例构造"):
        assert anchor in spec
        broken = spec.replace(anchor, "〔删〕")
        assert anchor in _missing(broken, ("玩具例子", "反例构造")), anchor
    schema_desc = AR.HANDED_PRODUCT_SCHEMA["properties"]["proposition_kind"]["description"]
    for anchor in SCHEMA_ANCHORS:
        assert anchor in schema_desc
        broken = schema_desc.replace(anchor, "〔删〕")
        assert anchor in _missing(broken, SCHEMA_ANCHORS), anchor
