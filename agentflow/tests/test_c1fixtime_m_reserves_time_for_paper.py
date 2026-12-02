# -*- coding: utf-8 -*-
"""C1FIX-TIME 判据 ③：M 的"成文预留"教学必须在渲染面里（policy 与手册两处）。

## 现场（真机 `projects/sylow-1` / sid `2026-11-22e`，只读）

M 第 2 步（13:34:17）自己的 notify 正文逐字：「成文在 D 与 B 都落定之后统一派 G」；
第 24 步（14:34:15）`summon(G)` 回来逐字：`取消[deadline] … 墙钟截止已过
（wall_clock_sec=3600.0）；新召唤一律拒绝`。这一趟 `agent_run_end` 是
`stop=final_refused`、`elapsed_sec=3885.3` —— 编排没有"跑完最后要成文"的时间纪律。

## 这一条钉的句子（政策侧四段，按段钉不按整句钉）

> 收口前必须给成文环节留出时间：剩余墙钟不足以走完 派 G → main.tex → paper_compile
> 时，先把 G 派出去再收细节

2026-12-02（p362 成文预留口径）：手册那一段改成"成文不是最后才动的一步 / 见「成文这道门」/
别等全部研究落定才第一次派"（具体条件收在政策与菜单两处）⇒ 手册侧钉它自己的现文，
政策侧四段逐字不动。两侧仍是两份独立的文本、两侧各自可被删红（见 b）。

## 判据

| # | 判据 | 反真空 |
|---|---|---|
| a | M 的渲染 policy 与 M 的手册各自含这条时间纪律的现文（政策侧四段 / 手册侧三段）；手册里含它的那条 skill 是「规划」那一条（收口前会翻到） | 分别从两侧删段 ⇒ 同一个检查函数必红，并点名缺的是哪一侧 |
| b | 改前的教法（只教"落定才成文"、不教预留时间）单独喂进去 ⇒ 必红 | 证明这条判据咬得住"改前那一版" |

为什么 b 要做成"喂一份改前的文本"而不是再写一条 `assert False`：反真空要证明的是
"a 的绿来自这四段文本"，不是"a 恰好绿"。所以检查函数必须能被喂进一份没有这四段的
渲染结果，并在那一份上真的报出来；同时原样那一份必须报空 —— 两端都判。
"""
from __future__ import annotations

from agentflow import agent_prompts as AP
from agentflow import agent_skills as AS
from agentflow.tools import build_registry

#: 政策侧要钉的四段（与 `specs/m.py` 的正文逐字对应）：墙钟/预算那一句是唯一权威表述。
_POLICY_FRAGMENTS: tuple[str, ...] = (
    "收口前必须给成文环节留出时间",
    "剩余墙钟不足以走完",
    "派 G → main.tex → paper_compile",
    "先把 G 派出去再收细节",
)

#: 手册侧要钉的三段（与 `agent_skills.py` 的正文逐字对应）。
#:
#: 2026-12-02（p362 成文预留口径）：手册那一段被有意改写成"成文不是最后才动的一步 +
#: 指到每拍读到的「成文这道门」+ 别等全部研究落定才第一次派"——具体条件收在政策与
#: 菜单那两处，手册只留做法。锚点跟着有意的现文重钉，强度不变：政策侧那四段逐字不动
#: （墙钟/预算的现判仍在原文里被判），手册侧仍要求"别把 G 留到最后"这条纪律逐字可读，
#: 且仍钉它落在「规划」那一条 skill 上。
_HANDBOOK_FRAGMENTS: tuple[str, ...] = (
    "成文不是最后才动的一步",
    "别等全部研究落定才第一次派",
    "成文这道门",
)

#: 渲染 M 的提示词用的固定值（与同族的 `test_m_lands_the_paperwork_...` 同一套）。
_TASK = "把这条链路走一遍"
_ROOT = "D:/x"


def _m_policy_text() -> str:
    """M 这一刻真正会读到的 prompt（policy 就在里面）。"""
    return AP.system_prompt("M", registry=build_registry().registry,
                            task=_TASK, workspace_root=_ROOT)


def _m_handbook_text() -> str:
    """M 的手册正文（`agent_skills` 落成 `skills/M/<slug>.md` 的那些，模型按需读）。"""
    return "\n".join(str(s.body) for s in AS.skills_for("M"))


def _reserve_problems(policy_text: str, handbook_text: str) -> list[str]:
    """两处渲染里缺了哪几段（空列表 = 两处都齐）。纯函数：反真空拿删过的副本再喂它。

    两侧各钉自己的现文（见上面两张表的注释）：政策侧是墙钟/预算那句四段，手册侧是
    "别把 G 留到最后"那三段。少任何一侧、任何一段，都会点名缺的是哪一侧。
    """
    out: list[str] = []
    for label, text, fragments in (
            ("M 的 policy（提示词里那一段）", policy_text, _POLICY_FRAGMENTS),
            ("M 的手册（agent_skills）", handbook_text, _HANDBOOK_FRAGMENTS)):
        missing = [frag for frag in fragments if frag not in text]
        if missing:
            out.append(f"{label} 缺这条时间纪律的这几段：{missing}")
    return out


# ================================================================ a 两处都在
def test_a_the_time_reserve_sentence_is_in_policy_and_handbook() -> None:
    """a：M 的 policy 与手册各自含这条时间纪律的现文，且手册里它落在「规划」那一条。"""
    policy = _m_policy_text()
    handbook = _m_handbook_text()
    assert _reserve_problems(policy, handbook) == [], (
        "M 的两处落点没有同时含这条时间纪律：" + "；".join(_reserve_problems(policy, handbook)))
    # 两处真的是两份不同的文本（不是一个落点读了两遍）。
    assert policy != handbook, "两处读到的是同一段文本 ⇒ 这条判据只判了一个落点"
    # 手册里那一段要落在「规划」那条 skill 上：收口前 M 会翻它，而不是散在别处。
    hit = [str(s.slug) for s in AS.skills_for("M")
           if any(frag in str(s.body) for frag in _HANDBOOK_FRAGMENTS)]
    assert hit, "M 的手册里没有任何一条 skill 的正文含这条时间纪律（收口时读不到）"
    assert any("规划" in slug for slug in hit), (
        f"含这条时间纪律的 skill 不是「规划」那一条（{hit}）⇒ 模型在规划时不会翻到它")


# ================================================================ b 反真空 + 改前红
def test_b_deleting_the_sentence_turns_the_check_red() -> None:
    """b：从任一侧删掉任一段 ⇒ 同一个检查函数必红，并点名那一侧。"""
    policy = _m_policy_text()
    handbook = _m_handbook_text()
    assert _reserve_problems(policy, handbook) == [], (
        "正控不成立：原样两份文本上这个检查函数就报红 ⇒ 下面的反真空没有意义")
    for frag in _POLICY_FRAGMENTS:
        stripped_policy = policy.replace(frag, "")
        assert stripped_policy != policy, f"删 {frag!r} 没改变 policy 文本"
        problems = _reserve_problems(stripped_policy, handbook)
        assert problems and len(problems) == 1 and "policy" in problems[0], (
            "从 policy 删掉一段之后检查函数的点名不对：", frag, problems)
    for frag in _HANDBOOK_FRAGMENTS:
        stripped_handbook = handbook.replace(frag, "")
        assert stripped_handbook != handbook, f"删 {frag!r} 没改变手册文本"
        problems = _reserve_problems(policy, stripped_handbook)
        assert problems and len(problems) == 1 and "手册" in problems[0], (
            "从手册删掉一段之后检查函数的点名不对：", frag, problems)


def test_c_the_old_wording_alone_is_red() -> None:
    """b 的另一半（改前必红）：只教"落定才成文"的旧文本喂进去必须报红。

    真机 sylow-1 那一趟读到的就是这一句（`specs/m.py` 改前第 202–204 行 /
    `agent_skills.py` 改前第 291 行）—— 它教了"何时算落定"，没教"落定之前给成文留出墙钟"。
    如果这一条也能通过，说明本判据咬不住"改前那一版"。
    """
    old = ("全部方向都落定（命题 + 证明或证据 + V 的签齐了）之后，一次成文，"
           "让论文里并列呈现各方向。")
    problems = _reserve_problems(old, old)
    assert problems, "改前那条教法也能通过这条判据 ⇒ 它咬不住 ③ 的那句话"
    assert len(problems) == 2, ("改前文本应在两侧都报缺（不是只报一处）", problems)
