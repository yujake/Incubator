# -*- coding: utf-8 -*-
"""判据（2026-11-23 改判）：M / E 手册按「能力 + 读数键」教「哪份证明还没洗过」。

## 为什么改判（旧判据与业主口径相抵）

业主 2026-11-22 逐字：

    「角色不需要知道工具的具体实现，只需要知道工具能干什么以及怎么用工具，
      具体实现的描述仅可保留在代码注释」

旧判据要求 M / E 手册逐字出现内部实现路径
`bits.evidence.optimized_by_proof[proof_no]`（盘上那一格）。SKILL-TEXT-CLEAN 按上面口径
把那几处改成了能力 / 读数说法 ⇒ 旧判据把「按口径改对了」判成红。与
`tests/test_g_skills_name_real_functions.py`（同日、同因改判）同一条问法：手册要写的是
模型真能读到的读数键，不是盘上 / 代码里的那一格。

## 现行口径

- M：`conductor.closing` 的 `readings.statements_unoptimized` —— 顶层键只有
  `checked` / `count` / `scanned` / `by_class` / `rows` / `problems` / `reason`；
  逐份读数在 `rows[*]` 里，每行带 `proof_no` 与三态 `optimized`
  （`true` / `false` / `not_recorded`）。没有 `optimized` 这个顶层映射。
- E：穷举手册教的是交接下游 —— B 收录时把这一份记成「还没洗过」，第二阶段再逐个优化、
  优化后重拿一次 V 签。E 读不到 `conductor.closing`（那只挂 M），所以这一份按能力判。
- 改前那两种错写法继续不许回来：`optimized[proof_no]`（把 `statements_unoptimized`
  读成顶层映射）与 `optimized=false`（把三态写成布尔）。

## 判据

| # | 判据 | 反真空 |
|---|---|---|
| a | 两本手册都不再出现内部实现名（`optimized_by_proof` / `bits.evidence` / `evidencebits.`） | 回灌旧路径 ⇒ 红 |
| b | M 手册指到真读数键 `statements_unoptimized.rows[*]`、逐份的 `optimized` 三态与 `not_recorded` | 删掉那一句 ⇒ 红 |
| c | E 手册说清「B 记下还没洗过 → 第二阶段逐个优化、重拿 V 签」这条能力链 | 删掉那一句 ⇒ 红 |
| d | 旧写法（`optimized[proof_no]` / `optimized=false`）回灌 ⇒ 红 | —— |

为什么 E 不要求读数键：那一格读数（`statements_unoptimized`）只挂在 `conductor.closing`
上，而 `conductor.closing` 的 `roles` 只有 `M`。E 读不到它，硬要求 E 写一个它读不到的
读数键就是另一条假知识；E 这一份要守的是「优化态归 B 记、第二阶段才洗」这条能力链。
"""
from __future__ import annotations

import pathlib
import sys

SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from agentflow import agent_skills as AS  # noqa: E402

#: M 的收工手册与 E 的穷举手册。
M_SLUG = "收工-一份权威结论"
E_SLUG = "穷举证明-拿签与上报收养"

#: 内部实现名：手册里一个都不许出现（实现只留在代码注释里）。
#: 旧判据恰恰要求出现第一个 —— 那就是这次改判的对象。
IMPLEMENTATION_NAMES: tuple[str, ...] = (
    "optimized_by_proof",
    "bits.evidence",
    "evidencebits.",
)

#: M 的读数键（模型真能读：`conductor.closing` 的 `readings.statements_unoptimized`）。
M_REQUIRED: tuple[str, ...] = (
    "statements_unoptimized.rows[*]",
    "`optimized`",
    "三态字符串",
    "`not_recorded`",
)

#: E 的能力链（不点名实现，只说清下游怎么用这一格）。
E_REQUIRED: tuple[str, ...] = (
    "还没洗过",
    "第二阶段",
    "优化",
    "重拿",
    "V 签",
)

#: 改前那两种错写法。
STALE: tuple[str, ...] = (
    "optimized[proof_no]",
    "optimized=false",
)


def _body(role: str, slug: str) -> str:
    return next(skill for skill in AS.CATALOG[role] if skill.slug == slug).body


def check(text: str, required: tuple[str, ...]) -> list[str]:
    """把一本手册按「不许点名实现 + 必须有这些能力 / 读数说法」判一遍。"""
    bad = [f"读不到 {needle!r}" for needle in required if needle not in text]
    bad += [f"仍写着旧写法 {needle!r}" for needle in STALE if needle in text]
    bad += [f"点名了内部实现 {needle!r}" for needle in IMPLEMENTATION_NAMES if needle in text]
    return bad


def test_m_manual_points_at_the_real_optimized_path() -> None:
    """b：收工手册指到模型真能读的那一格（`rows[*].optimized` 三态），不点名实现。"""
    body = _body("M", M_SLUG)
    assert len(body) > 1000, f"M 的收工手册只有 {len(body)} 字符 ⇒ 这一条没有落脚点"
    assert check(body, M_REQUIRED) == [], "\n".join(check(body, M_REQUIRED))


def test_e_manual_points_at_the_real_optimized_path() -> None:
    """c：穷举手册按能力教「B 记下还没洗过 → 第二阶段优化 → 重拿 V 签」，不点名实现。"""
    body = _body("E", E_SLUG)
    assert len(body) > 1000, f"E 的穷举手册只有 {len(body)} 字符 ⇒ 这一条没有落脚点"
    assert check(body, E_REQUIRED) == [], "\n".join(check(body, E_REQUIRED))


def test_putting_the_mapping_back_turns_the_m_manual_red() -> None:
    """d-1：把「第二阶段只看 `optimized[proof_no]`」回灌 ⇒ 必红。"""
    body = _body("M", M_SLUG) + "\n第二阶段只看 `optimized[proof_no]`。"
    problems = check(body, M_REQUIRED)
    assert any("optimized[proof_no]" in one for one in problems), problems


def test_putting_the_boolean_back_turns_the_e_manual_red() -> None:
    """d-2：把「记下这份证明还没洗过（`optimized=false`）」回灌 ⇒ 必红。"""
    body = _body("E", E_SLUG) + "\n并记下这份证明还没洗过（`optimized=false`）。"
    problems = check(body, E_REQUIRED)
    assert any("optimized=false" in one for one in problems), problems


def test_putting_the_implementation_path_back_turns_both_red() -> None:
    """a 的反真空：把旧判据要的那条实现路径塞回去 ⇒ 两本手册都必红。"""
    path = "\n盘上那一格是 `bits.evidence.optimized_by_proof[proof_no]`。"
    for role, slug, required in (("M", M_SLUG, M_REQUIRED), ("E", E_SLUG, E_REQUIRED)):
        problems = check(_body(role, slug) + path, required)
        assert any("optimized_by_proof" in one for one in problems), problems


def test_deleting_the_reading_key_turns_the_m_manual_red() -> None:
    """b 的反真空：把读数键那一句删掉 ⇒ 必红。"""
    stripped = _body("M", M_SLUG).replace("statements_unoptimized.rows[*]", "")
    problems = check(stripped, M_REQUIRED)
    assert any("statements_unoptimized.rows[*]" in one for one in problems), problems


def test_deleting_the_capability_turns_the_e_manual_red() -> None:
    """c 的反真空：把「还没洗过」那一课删掉 ⇒ 必红。"""
    stripped = _body("E", E_SLUG).replace("还没洗过", "")
    problems = check(stripped, E_REQUIRED)
    assert any("还没洗过" in one for one in problems), problems


def test_the_tri_state_vocabulary_is_real() -> None:
    """b / c 的锚：那几个词仍是活的口径（读数真身与三态词表都还在）。

    这条不再要求手册点名 `bits.evidence.optimized_by_proof`（那正是改判掉的东西），
    只要求读数入口与三态词表仍然是真身 —— 谁改名 / 改词表，这里先红，逼人回来重判。
    """
    from agentflow import closing as CL
    from agentflow import evidencebits as EB

    assert callable(CL.statements_unoptimized_reading), (
        "`closing.statements_unoptimized_reading` 不见了 ⇒ M 手册指的那一格读数没了对象")
    for state in ("true", "false", "not_recorded"):
        assert state in EB.OPTIMIZED_STATES, (
            f"{state!r} 不在 `evidencebits.OPTIMIZED_STATES` 里 ⇒ 手册里的三态说法过期，"
            "先重判这一条，再改手册")
