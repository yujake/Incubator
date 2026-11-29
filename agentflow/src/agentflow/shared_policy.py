"""三条共用政策（时钟 / 看直接下级 / 撤板项）的唯一渲染来源。

## 这三条原来长在哪儿、为什么必须上收

改前它们是 9~10 个角色的 `specs/<角色>.py::SPEC.policy` 里逐字各存一份的同一段文本：

| 条目 | 改前逐字相同的角色数 | 每份字数（去空白） |
|---|---:|---:|
| 「要等就用时钟，别空转」（时钟九件 / 挂机 / 周期巡查 / `wait_any`） | 10（A/B/C/D/E/F/G/H/L/V） | 970 |
| 「你能监控自己的直接下级，但只看得见一层」（`trace.children`） | 10（同上） | 303 |
| 「你能撤子代理的板项」（`conductor.void_items`） | 6（A/B/D/E/F/G） | 112 |

三份副本合计 13,402 个字符，其中 12,017 是冗余（每一条留一份就够）。它们不是"某个角色的
政策"，是"所有有子代理的角色共用的政策" ⇒ 与 `THREE_STATE` / `EVIDENCE_RULES` 同一类，
应当只有一处正文。本模块把它上收成一处，由 `agent_prompts` 注册成一段共用段
（`SECTION_ORDERS["SHARED_POLICY"]`，紧跟在 `ROLE_POLICY` 之后），各角色原来的位置只留
一句指针（`agent_prompts._shared_pointer_line`）。

## 正文的真身仍在声明层（本模块不抄第二份字面量）

FC-27 把 `specs/*.py` 列在禁改区（「改这里等于改权限面本身」）。所以这一批没有
去改那十份声明，而是改成：正文从 `specs.<role>.SPEC.brief.policy` 里现读（同一个前缀
取第一份），渲染时把它从各角色的 `ROLE_POLICY` 里摘掉、只在共用段印一次。

于是有一个必须钉住的不变量：那十份/六份副本必须逐字相同。谁只改其中一份，模型读到
的仍是共用段里的那一份（改的那份不会进渲染面）⇒ 这是一处静默漂移。判据
`tests/test_shared_policy_blocks_are_rendered_once.py` 逐条钉住"所有副本 == 共用段里的正文"，
红了就说明有人只改了一份。真要把某一条改掉，次序是：改 `specs/*.py` 的那些副本（逐字一致），
本模块不用动一个字符，共用段自然跟着变。

时钟那一条还有更近的一处落点：`specs/b_wait_policy.py::CLOCK_WAIT_POLICY`（2026-11-23 为把
`specs/b.py` 留在 800 行线内而搬出去的那一份，docstring 逐字写着"谁要改这一段，改这里是唯一
落点"）。改它、并把另外九份副本跟上即可。
"""
from __future__ import annotations

from . import specs as _SPECS

#: 共用段的段名（`SECTION_ORDERS` 里的键）与它在正文里印出来的那一行标题。
#: 指针文本引用的是 :data:`TITLE` —— 判据 `f` 靠它把指针落到同一份渲染面里的那一段。
SECTION_NAME = "SHARED_POLICY"
TITLE = "共用政策"

#: 三条共用政策：`(key, 标题, 段首前缀)`。
#:
#: 前缀是"这一条是不是共用政策"的唯一判据 —— 渲染层按它从各角色的 policy 里摘条目，
#: 判据层按它数"改前哪些角色有它"。标题只用于人读与指针（与正文的粗体标题逐字一致）。
SHARED_ENTRIES: tuple[tuple[str, str, str], ...] = (
    ("clock", "要等就用时钟，别空转",
     "**要等就用时钟，别空转**"),
    ("children", "你能监控自己的直接下级，但只看得见一层",
     "**你能监控自己的直接下级，但只看得见一层**"),
    ("revoke", "你能撤子代理的板项",
     "**你能撤子代理的板项**"),
)


class SharedPolicyError(ValueError):
    """共用政策的正文在声明层找不到（或同一前缀的两份副本不一致时说清是哪两份）。"""


#: 导入那一刻的三条前缀（冻结）。
#:
#: 为什么冻结一份：:func:`is_shared_policy` 决定"各角色 policy 里的这一条要不要摘掉"，
#: 而它必须比 :data:`SHARED_ENTRIES` 更稳。否则"从共用段里删掉一条"会把这一条也变成
#: "不是共用政策"，于是各角色原来那份副本偷偷回来、规则照旧在渲染面里 —— 那正是判据 `c`
#: （反真空）要抓的形态：删掉共用段里那一条，模型必须读不到它，而不是"副本补位"。
#: 反过来，往 :data:`SHARED_ENTRIES` 里加一条时它也在并集里（当前表那份也参与判定），
#: 所以"加一条共用政策"不需要回来改这里。
_FROZEN_PREFIXES: tuple[str, ...] = tuple(prefix for _key, _title, prefix in SHARED_ENTRIES)


def prefixes() -> tuple[str, ...]:
    """三条的段首前缀（冻结那三条 ∪ 当前表 —— 理由见 :data:`_FROZEN_PREFIXES`）。"""
    return tuple(dict.fromkeys(
        _FROZEN_PREFIXES + tuple(prefix for _key, _title, prefix in SHARED_ENTRIES)))



def is_shared_policy(item: object) -> bool:
    """这一条 policy 是不是三条共用政策之一（按段首前缀判，不看内容长短）。"""
    text = str(item).strip()
    return any(text.startswith(prefix) for prefix in prefixes())


def copies(prefix: str) -> list[tuple[str, str]]:
    """声明层里所有以这个前缀开头的条目：`[(角色, 正文)]`（按角色名排序）。

    判据用它钉"十份副本逐字相同"；渲染层不用它（渲染只认 :func:`text_of`）。
    """
    found: list[tuple[str, str]] = []
    for role in sorted(_SPECS.builtin_specs()):
        brief = _SPECS.builtin_specs()[role].brief
        for item in brief.policy:
            if str(item).startswith(prefix):
                found.append((role, str(item)))
    return found


def text_of(prefix: str) -> str:
    """这一条共用政策此刻的正文（从声明层现读第一份）。

    找不到就抛 —— 不许"渲染成空"：空串会让这一段静默消失，而"少了一条政策"与
    "本来就没有这一条"在渲染面上长得一模一样。
    """
    found = copies(prefix)
    if not found:
        raise SharedPolicyError(
            f"声明层里没有任何一条 policy 以 {prefix!r} 开头 —— 共用段没有正文可印。"
            "要么 `specs/*.py` 的那一条被删了（那就先决定还要不要这条规则），"
            "要么前缀与正文对不上（改标题时两处要一起改）。"
        )
    return found[0][1]


def entries_for(policy: object) -> tuple[tuple[str, str, str], ...]:
    """这个角色的 policy 里原本有哪几条共用政策：`[(key, 标题, 正文)]`。

    `policy` 传该角色的 `SPEC.brief.policy`（声明层那份）。返回顺序 = :data:`SHARED_ENTRIES`
    的顺序（不是 policy 里的出现顺序）—— 共用段里的条目次序因此与谁先写无关。

    正文取 :func:`text_of` 的规范那一份，不取该角色自己那份副本：两份只有在
    "副本逐字相同"这个判据成立时才相等，而取规范份让"删掉共用段里的这一条 ⇒ 所有人都读不到"
    这件事真的成立（否则反真空打不响，判据 c 就是空转）。
    """
    items = [str(item) for item in (policy or ())]
    out: list[tuple[str, str, str]] = []
    for key, title, prefix in SHARED_ENTRIES:
        if any(item.startswith(prefix) for item in items):
            out.append((key, title, text_of(prefix)))
    return tuple(out)


def render_block(entries: tuple[tuple[str, str, str], ...]) -> str:
    """共用段的正文：一行标题 + 每一条一个 bullet（条目正文逐字来自声明层）。"""
    if not entries:
        return ""
    head = (f"{TITLE}（下面这几条对每个需要它的角色是**同一份文本** —— 全仓只写这一处；"
            "各角色自己的政策里只留一句指针，不重抄）：")
    return "\n".join([head] + [f"- {text}" for _key, _title, text in entries])


#: 关档那一档对共用段做的逐条替换（2026-11-29 FIX27）。
#:
#: 为什么需要：`children` 那一条的举例里写着「C 的父可能是 B / D / F / G / L」——
#: 那是开档时的直接事实（`L → C` 是唯一出边），但关着时 `L` 不存在
#: （`leanscope.LEAN_ONLY_ROLES`），这一段被渲染进 A–H / V 每一份提示词 ⇒ 模型会去问
#: 一个这一档根本不存在的角色。声明层一个字不改（十份副本仍逐字相同、开档渲染逐字不变，
#: 由 `tests/test_fixmguide_guide_and_escalate_teach_the_implementation.py` 与
#: `tests/test_shared_policy_blocks_are_rendered_once.py` 共同钉住）；随开关变的只是
#: "渲染给模型看的那一份"—— 与 `specs/b.py` / `specs/e.py` / `specs/g.py` 的表同一机制
#: （`agent_prompts._apply_no_lean_variant`）。开档零替换。
#:
#: 判据 `tests/test_l_is_isolated_when_lean_is_off.py::test_off_no_role_prompt_mentions_l`
#: 与 `tests/test_lean_switch_points_at_l.py::test_off_leaves_no_trace_of_l`。
NO_LEAN_REPLACEMENTS: tuple[tuple[str, str], ...] = (
    ("C 的父可能是 B / D / F / G / L，L 的父正常是 B",
     "C 的父可能是 B / D / F / G；做形式化的那一岗也在中间层之列，它自己的父正常是 B"),
)
