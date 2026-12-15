# -*- coding: utf-8 -*-
"""L 的协作面只有 B 一条入边、C 一条出边 —— 全仓提示词与工具面按这一面清理（五条判据）。

## 权威原文（逐字，唯一权威）

> 只有 B 可以派 L，L 允许派 C 来梳理证明链，消费 B 的定理证明库，
> 可向 B 汇报形式化过程中遇到的困难、要求 B 完善证明并重新得到 V 签，
> 若缺陷严重，B 应通知 D 开展研究处理证明难点。

2026-10-24 追加（业主原话）：「是否形式化由用户指定，需有许可再做形式化。」
⇒ 完整授权链（正向流程，六步）：用户指定 ⇒ M 派 B ⇒ B 派 L ⇒ 给什么 / 要回什么
⇒ 三态是 unknown 时怎么办 ⇒ 困难回到 B、B 改证明重拿 V 签、缺陷严重 B 通知 D。
B 也没有"自己决定要形式化"的权力：它只是"用户给了许可之后的那条执行通道"。

⇒ 除 B 与 L 自己以外，任何角色的提示词都不许把 L 当"可以打交道的人"；
L 与 A / C / D / E / F / G / H / M / V 之间没有边（C 那一格是入边，见判据 ①）。

## 五条判据与各自的改前红（改前 = 本文件加进来时的那棵树，读数见交付回报）

| # | 判据 | 改前红（实测原文） |
|---|---|---|
| 1 | 非 B / L 的渲染提示词里不出现 L（白名单只有两格：五元位的 owner 读数、C 的入边那一行） | E 写「断言能否形式化就找 L」、G 写「形式化那一岗（形式化那一岗是 L）」、H 写「找 L（形式化那一岗）」、M 写「两步都在 L 那一岗」「L 不在你的出边里」、D 写「最终背书在形式化（L）」、PAPER_PACK 写「这两步都在 L 那一岗」 |
| 2 | B 的提示词正向写全六步；M 的提示词写着"用户要形式化就派 B" | B 只写「形式化那一岗的困难只交回给你」——没有许可、没有"逐条派 L"、没有给什么/要回什么、没有 unknown 那一档；M 写的是自己派 L 的两步（而那两件工具不在 M 的面上） |
| 3 | 非 B 角色的提示词里没有"别写 Lean / 不要要形式化"这类否定式指令 | E 写「别自己写 Lean 源码」「不要主动去要形式化」、G 写「别把它排进你的写作流」、PAPER_PACK 写「别把它排进流水线」「这一趟不要写 Lean 源码、不要派 check_formal」、全部角色都读到「要形式化就找 L，别自己写 Lean 源码」 |
| 4 | 工具面：除 L 以外没有角色拿得到 `formal.*`（实跑 `for_role`） | 改前这一条就是绿的（`formal.*` 的三件只发给 L）——它的正控那一半才是红过的：`verify.check_formal` 曾在 E / F / G 的面上 |
| 5 | 反真空：删掉 B 六步里的一步 ⇒ 判据 2 必红；把 L 加回某个角色的伙伴表 ⇒ 判据 1 必红 | 若判据 2 只在一份"碰巧有那几句话"的文本上成立，删一步它照样绿 —— 那它读的不是六步 |

## 为什么 C 的白名单里留着 L

`L → C` 是裁定给的唯一出边，C 的提示词因此有一行「这些伙伴可以唤起你：…、L、…」。
那一行说的是"谁可以派你"，不是"你可以去找谁"：把它删掉，C 读到的入边清单就与边表
不一致（L 派它的时候它会读到一个不在清单里的名字）。所以判据 ① 收的是
「除这一行以外，非 B 角色一个字都不许提 L」—— 比"伙伴表里没有 L"更强，同时不制造假话。

## 零模型

全部用例只读代码与渲染结果：不起子进程、不调模型、不写工作区。
"""
from __future__ import annotations
import pytest

import dataclasses
import os
import re

import pytest

from agentflow import agent_prompts as AP
from agentflow import capabilities as C
from agentflow import schema as S
from agentflow.tools import build_registry

#: 那个只在开关打开时存在的角色（本文件判的就是它的协作面）。
ROLE_L = "L"
#: 唯一有权派 L 的角色。
ROLE_B = "B"
#: 判据 1 的射程：除 B 与 L 自己以外的每一个角色（A–H、M、V，由 `schema.ROLES` 现算）。
OTHERS = tuple(r for r in (*S.ROLES, S.CONDUCTOR_ROLE) if r not in (ROLE_B, ROLE_L))

#: 角色名 `L` 的记号（ASCII 词边界：`Lean` / `Mathlib` / `ALL` 里的 L 不算）。
ROLE_NAME = re.compile(r"(?<![A-Za-z0-9_])L(?![A-Za-z0-9_])")

#: 非 B 角色的提示词里允许出现 L 的那两行（逐行白名单，其余一律红）。
#:
#: 第一格是五元位第 4 位的 owner 读数（`formal.record` 是它的唯一落点，所以那一行写着
#: 「`formal`：L 签」，现文案里 L 两侧带强调标记）—— 那是台账事实，不是"去找谁"；
#: 第二格是 C 的入边那一行（`L → C` 是裁定给的唯一出边，见模块 docstring 末节）。
_ALLOWED_L_PREFIXES = ("- `formal`：**L** 签", "这些伙伴可以唤起你：")
#: 第二格只对谁成立（入边那一行里出现 L 的，全仓只有这一个角色）。
_INBOUND_L_ROLE = "C"

#: 第三格：业主原话的逐字引用行（按角色列出）。
#:
#: 现场：`specs/g.py` 的 D-40 那一条把业主 2026-10-24 的裁定原话整句搬进了 G 的提示词，
#: 而那句原话里带着「参照 L 侧的形式化会切割太细」⇒ 判据 1 按"出现 L 就算把 L 当伙伴"读，
#: 把这一行也读成了违反。
#:
#: 口径（业主已确认）：业主原话不拆不改 —— 改引文比留一个角色名更坏。所以豁免落在
#: "那一行逐字存在"上，而不是"凡是提到 L 的行都放过"：下面按整行相等放行，引文动一个字
#: 这条豁免就自动失效（判据 1 当场红）；而"允许清单自己腐烂"这件事由
#: `test_the_verbatim_quote_exemption_does_not_rot` 单独报出来 —— 否则读到的结论是
#: "提示词退步了"，而真正的原因是"允许清单过期了"。
_G_VERBATIM_OWNER_LINE: str = (
    '- **正文的定理/引理/命题结构以 B 台账登记的命题为准**（业主 2026-10-24：「G 的写作只参照 B 侧收录的证明，如果参照 L '
    '侧的形式化会切割太细」）：`statements` 里每条定理类命题占一个定理类环境，**一条命题对一个环境**，证明就用那一行的 '
    '`proof_text`；**环境档位由你按行文逻辑自选**（业主 2026-12-15：「G 在撰写论文时可根据行文逻辑自行决定选择引理、定理、命题、推论、例子等环境」）—— '
    '在 `theorem` / `lemma` / `proposition` / `corollary` 四档里选与行文最合的那一档，对应表那一行的 `kind` 跟着正文环境写、`ledger_kind` 保留台账那一档作来源记录；台账里没有登记的命题，正文里不许凭空多出一个定理类环境。**L 的形式化产物只作「这一条命题的形式化已验证」的凭据**，不是正文目录的来源：它内部的 '
    'lemma / step 分解**不进正文**、不拆成多个 theorem / lemma / proposition 环境。**形式化细节不进正文**：不搬 Lean 的 '
    'lemma / step 标题、不写 tactic、不贴检查器输出，**附录与脚注也不进**；正文最多一句结论性表述（「这一条已由检查器验证」），并**指向对应表里那一行** '
    '—— 形式化凭据的落点只有两处：`out/package/MAPPING.json` 那一行（`lean_file` / `lean_target`，或数值实验定理那两格 '
    '`numeric_evidence` / `exhaustion_note`）与 `experiments` 台账那一行（路径 + 三态 + sha '
    '都在那里），读者要看凭据就去那两处看。**`claim` 宏不得用来伪装定理类环境**：它是给「证明过程中的中间步骤」用的，不冒充 Lemma 标签 —— '
    '`\\newtheorem{claim}[theorem]{Lemma}` 这种定义会让它印成 Lemma、被当成正文里的另一个定理（真机实测：1 个 theorem 环境 + '
    '5 个印成 Lemma 的 claim，而台账只有 1 条命题 ⇒ 对应表只能 1 行，环境与行对不上），**禁写**；对应表按环境逐行核，印成 Lemma '
    '的自定义宏同样算一个定理类环境。'
    # 2026-11-07（玩具例子 p257）：`specs/g.py` 的 `WRITING_SCOPE` 尾巴上追加了下面这一句（`kind=example`
    # ⇒ `Example` 环境）。豁免是整行相等，所以那一句也必须逐字落在这里 —— 只同步"业主原话那半句"不算：
    # 整行对不上，这条豁免就从此永不生效（① 红、② 也会报"允许清单过期"）。
    '**玩具例子（台账 `kind=example`）用 `Example` 环境**（业主 2026-11-07）：`\\newtheorem{example}{Example}` + '
    '`\\begin{example}`，对应表那一行 `kind` 写 `example` —— **不许把它排成 Lemma / Theorem 混进定理链**；它是给人看的'
    '标签，落稿 / V 审 / 等级与普通命题一致，所以证明照那一行的 `proof_text` 排、不许因为「只是例子」省掉。'
)
#: 允许清单按角色挂（`{角色: (逐字行, ...)}`）：只有这里点名的那一行、只在那个角色身上放行。
_VERBATIM_OWNER_LINES: dict[str, tuple[str, ...]] = {"G": (_G_VERBATIM_OWNER_LINE,)}

#: 「把 L 当可以打交道的人」的几种说法（判据 1 的文本那一半：点名 L 且带动作）。
L_CONTACT = re.compile(
    r"(找|派|问|请|交给|交回|转给|扔给|通知|召唤)[\s*`]*\**L(?![A-Za-z0-9_])"
    r"|L[\s*`]*\**(那一岗|那边|那儿)"
)

#: 同句自带「谁能开这一档」的限制 ⇒ 那不是叫读者去找 L，而是在说入口只有别人。
#:
#: 2026-11-22（CRIT-ALIGN，p316 起 skills 正文随提示词渲染）：判据 1 的文本那一半从
#: 「出现 L 这个角色名就算红」改成「点名叫读者去找/派 L 才算红」。为什么旧口径必须改：
#: 它是一条整行白名单，只有两行（`formal` 的 owner 读数、C 的入边）能过；而 skills 正文
#: 进提示词之后，同一个事实（形式化那一档归 L / 签是 L 签 / 派 L 的唯一入口是 B）
#: 在十一格的共享手册里各写了一遍 —— 按旧口径是 31 处红，而它们全是读数与限制句，
#: 没有一句在叫读者去打交道。不变式没变：除 B 以外没有角色能派 L（结构那一半：
#: 边表 + 伙伴表 + `formal.*` 工具面，判据 4/5 照旧钉着）；变的是文本读数。
#: 这条不是白名单：`L_CONTACT` 命中的句子只要没有下面这些限制标记，就照旧红。
_L_DISPATCH_RESTRICTED = re.compile(
    r"唯一入口|入口只有|只有两条|只能由|不在你的出边|不主动召唤|不是流水线上的一环"
    r"|B\s*(?:可以|能|才)派|由\s*\**B\**\s*(?:逐条安排|判断|决定)")

#: 判据 2 的六步（B 的提示词里每一步的锚点，逐条给一句人话）。
#: 锚点取的是"读的人照着能做"的那半句，不是排版：换说法可以，但要能指到同一件事。
B_STEPS: tuple[tuple[str, str], ...] = (
    ("① 用户许可（没人指定就不做）", "用户指定「这一条需要形式化验证」"),
    ("② 许可之后 M 把这件要求交给 B", "许可之后 M 会把这件要求交给你"),
    ("③ B 逐条派 L（一条才做一条）", "逐条派 L"),
    ("④ 给 L 什么（命题 + 证明链 + 库里的条目）", "给三样"),
    ("⑤ 要回什么（检查器原话 + 退出码 + 三态）", "要回三样"),
    ("⑥ unknown 怎么办（补材料再派一次）", "补齐它点名缺的那一段"),
)
#: 判据 2 的第二半：M 那一步（"用户要形式化就派 B"）必须写在 M 的提示词里。
#: 这一条单独列，是因为整条链最容易漏的就是它（B 有、M 没有 ⇒ 许可到了没有人往下交）。
M_DISPATCH: tuple[str, str] = ("M 的动作为派 B（M→B）", "你的动作是派 B")

#: 判据 2 里"升级路径"那一步的锚点（缺陷严重 ⇒ B 通知 D 开展研究）。
#:
#: 2026-11-05（审计② 第 ⑪ 条）：原来锚的是 `escalate_proof_research` —— 那是
#: `AgentB` 上的一个方法，不在 `CAPABILITIES["B"]` 的动作里，模型照它调只会拿到
#: `unknown_action`。改锚到模型真能走的入口：`summon` 形状派 D（`B → D` 是直接边）。
#: 2026-11-20（PROOFCHAN）：那个方法整个退场了（src 0 调用、只有测试在调），所以这一格
#: 现在是这条路上唯一的锚点；三方一致（提示词 / 动作表 / 实现类）由
#: `tests/test_proofchan_upgrade_is_the_summon_path.py` 逐条钉着。
B_ESCALATION = "用 `summon` 形状直接派 D"

#: 判据 3 的尺子：非 B 角色的提示词里不许再拿"禁止自己做形式化"顶替权限判断。
#: 这一族句子的共同形态是"别 / 不要 + 动作"，而它管的事（越权、伪造、越界）由判据钉住：
#: 工具面没有 `formal.*`、边表没有到 L 的出边、受控拒绝有理由码 —— 见 `draft/63` §2 与 `draft/34` §4。
#:
#: 2026-11-22（CRIT-ALIGN，p316 起 skills 正文随提示词渲染）：一句禁令不是天然的
#: "拿自觉顶替结构"—— 现场那两句逐字是
#: 「L 也不是流水线上的一环 —— 它的成本极高，平时不启用、不主动召唤」与
#: 「你自己不要写 Lean 源码，也不要把检查器的裁决读成"形式化做完了"」，同一段紧接着
#: 就给了结构读数（「你的动作只有一件：把这条要求交给 B」/「这一档你没有工具、也没有到
#: 那条通道的边」）。所以判据改成：禁令必须与结构读数同段；一条光秃秃的"别自己写
#: Lean"照旧红（反真空把这一句塞进去验）。不变式没变：权限由结构钉，不由句子钉。
NEGATED_FORMAL_ORDERS: tuple[str, ...] = (
    "别自己写 Lean",
    "不要写 Lean",
    "别写 Lean",
    "不要主动去要形式化",
    "不要要形式化",
    "别把它排进",
    "不主动召唤",
    "别派它",
    "不要碰 L",
    "别碰 L",
    "L 不在你的出边里",
)

#: 禁令旁边的"结构读数"：这件事由谁安排 / 你有没有那条边或那件工具。
STRUCTURAL_READING = re.compile(
    r"你的动作只有一件|由\s*\**B\**\s*(?:逐条安排|判断|决定|带回)"
    r"|没有到那条通道的边|这一档你没有工具|不在你的出边|只能由\s*\**用户")



@pytest.fixture(autouse=True)
def _pin_the_lean_tier_and_clear_cached_prompt_readings(monkeypatch):
    """R9：这一套判据读的是"Lean 开着"那一档的渲染面。

    两个方向都要钉住 —— 进：把开关钉到 `1` 并清掉 `agent_prompts` 的两段缓存读数；
    断：确认清完之后读到的是"开"；出：把缓存与开关还原成进来那一档（否则给同分片的
    下一个用例下毒，实测症状是 B/G 的提示词里 L 那几步整段消失）。
    """
    from agentflow import agent_prompts as _AP

    before = os.environ.get("AGENTFLOW_LEAN_ENABLED")
    os.environ["AGENTFLOW_LEAN_ENABLED"] = "1"
    _AP.reset_toolchain_readings()
    try:
        yield
    finally:
        if before is None:
            os.environ.pop("AGENTFLOW_LEAN_ENABLED", None)
        else:
            os.environ["AGENTFLOW_LEAN_ENABLED"] = before
        _AP.reset_toolchain_readings()


def _registry():
    """开档的注册表（本文件跑在 `conftest.py` 钉住的那一档：Lean 开着）。"""
    return build_registry().registry


def _prompt(role: str, registry=None) -> str:
    """生产路径的渲染入口（`system_prompt` 是唯一收口）。"""
    return AP.system_prompt(role, registry=_registry() if registry is None else registry)


# ============================================================ 判据 1 的尺子
def _partner_mentions_l(role: str) -> list[str]:
    """这一格的伙伴表里出现 L 的行（结构那一半：伙伴表按边表现算，L 只许出现在 C 的入边）。

    为什么单列：正控/负控都改边表（`test_five_b`），而"文本里有没有 L"在伙伴表那一栏
    是排版决定的 —— 按行扫全文会漏掉"边一开、伙伴表多一行 `- L：…`"这种形态。
    """
    out: list[str] = []
    for line in AP.partners_lines(role):
        if not ROLE_NAME.search(line):
            continue
        if role == _INBOUND_L_ROLE and line.startswith(_ALLOWED_L_PREFIXES[1]):
            continue
        out.append(str(line))
    return out


def _l_mention_problems(role: str, text: str) -> list[str]:
    """这一份非 B 角色的渲染里"把 L 当可以打交道的人"的地方（空 = 干净）。

    两条尺子（2026-11-22 起，见 `_L_DISPATCH_RESTRICTED` 的注释）：

    ① 结构：伙伴表（`partners_lines` 现算）里除了 C 的入边那一行，一行都不许有 L；
    ② 文本：点名叫读者去找/派 L 的句子（`L_CONTACT`），除非同句自带"入口只有
       别人 / 用户指定 / B 才可以派"这类限制（那是读数，不是叫读者去打交道）。

    白名单只剩三格（都是"L 只作读数出现"）：五元位的 owner 读数、C 的入边、业主原话的
    逐字引用；业主原话那一格按整行相等放行，改一个字就由 `_quote_rot` 单独报出来。
    """
    bad: list[str] = []
    for line in _partner_mentions_l(role):
        bad.append(f"{role}: 伙伴表里出现了 L（唯一入边是 B → L）：{line[:90]}")
    bad.extend(_quote_rot(role, text))
    for lineno, line in enumerate(text.splitlines(), 1):
        if not ROLE_NAME.search(line):
            continue
        if line.startswith(_ALLOWED_L_PREFIXES[0]):
            continue
        if role == _INBOUND_L_ROLE and line.startswith(_ALLOWED_L_PREFIXES[1]):
            continue
        if line in _VERBATIM_OWNER_LINES.get(role, ()):
            continue
        hit = L_CONTACT.search(line)
        if hit is None:
            continue
        if _L_DISPATCH_RESTRICTED.search(line):
            continue
        bad.append(f"{role}:{lineno}: 提示词在叫读者去找 L（{hit.group(0)!r}）：{line[:90]}")
    return bad


def _quote_rot(role: str, text: str) -> list[str]:
    """业主原话的逐字引用还在不在（不在就报"被改写 / 丢了"，不冒充"提示词退步"）。

    2026-11-22：判据 1 的文本那一半改成"只看点名去找 L 的句子"之后，D-40 那一行
    （「G 的写作只参照 B 侧收录的证明，如果参照 L 侧的形式化会切割太细」）本来就不该红；
    但它必须逐字还在（业主原话不拆不改）—— 所以这条从"豁免"改成一条独立的读数：
    按行首那 40 个字找，找到却不完全相等 ⇒ 被改写了。
    """
    bad: list[str] = []
    lines = text.splitlines()
    for want in _VERBATIM_OWNER_LINES.get(role, ()):
        if want in lines:
            continue
        head = want[:40]
        if any(line.startswith(head) for line in lines):
            bad.append(f"{role}: 业主原话那一行被改写了（逐字引用不许拆改）：{head!r}…")
        else:
            bad.append(f"{role}: 业主原话那一行不在了（D-40 的逐字引用）：{head!r}…")
    return bad


# ============================================================ 判据 2 的尺子
def _missing_steps(text: str, steps: tuple[tuple[str, str], ...]) -> list[str]:
    """六步里缺了哪几步（按锚点判；空 = 六步都在）。"""
    return [name for name, needle in steps if needle not in text]


# ============================================================ 判据 3 的尺子
def _negated_orders(text: str) -> list[str]:
    """这一份渲染里"拿禁令顶替结构"的那些句子（空 = 没有）。

    禁令本身不是问题：禁令旁边没有结构读数才是。判法：命中一处禁令，就把那一行
    前后三行取出来当"段"；段里出现 `STRUCTURAL_READING` 之一 ⇒ 这一句是在教"该找谁 /
    你有没有那条边"，不是靠模型自觉。
    """
    lines = text.splitlines()
    out: list[str] = []
    for idx, line in enumerate(lines):
        for phrase in NEGATED_FORMAL_ORDERS:
            if phrase not in line:
                continue
            window = "\n".join(lines[max(0, idx - 3):idx + 4])
            if STRUCTURAL_READING.search(window):
                continue
            out.append(phrase)
    return out


# ============================================================ 判据 1
def test_one_no_other_role_treats_l_as_a_partner() -> None:
    """判据 1：除 B 与 L 自己外，没有任何角色的提示词把 L 当可以打交道的人。

    改前红（逐字）：E「断言能否形式化就找 L（形式化那一岗）」、G「形式化那一岗
    （形式化那一岗是 L）成本极高」、H「断言能否形式化就找 L」、M「两步都在 L 那一岗」
    「L 不在你的出边里」、D「最终背书在形式化（L）或人」、全部角色读到
    「要形式化就找 L，别自己写 Lean 源码」与「形式化见 L：`formal.*` 只挂在 L 身上」。

    2026-11-22（CRIT-ALIGN）：读数换成"结构 + 点名叫读者去打交道"两条（见
    `_l_mention_problems` / `_L_DISPATCH_RESTRICTED`）。p316 之后十一格的共享手册各写了一遍
    「形式化那一档归 L / 签是 L 签 / 派 L 的唯一入口是 B」—— 那是读数与限制句，不是
    "把 L 当伙伴"；旧口径（出现 L 就算红）会把它们全判红，于是这条判据反而盖住了真问题。

    反真空：白名单那两格必须真的在（否则"没有 L"可能只是"这两行也没了"），
    且判据函数在一份加回「找 L」的文本上必须报出来；结构那一半由判据 5 的后半钉
    （把 `A → L` 加回边表 ⇒ 伙伴表多一行，必红）。业主原话那一行会不会腐烂由下一条
    判据单独钉。
    """
    reg = _registry()
    problems: list[str] = []
    for role in OTHERS:
        problems += _l_mention_problems(role, _prompt(role, reg))
    assert problems == [], (
        f"{len(problems)} 处仍把 L 当可以打交道的人：\n  " + "\n  ".join(problems[:30]))

    # 白名单第一格：五元位第 4 位的 owner 读数（每个非 L 角色都读得到）
    for role in OTHERS:
        assert _ALLOWED_L_PREFIXES[0] in _prompt(role, reg), (
            f"{role} 的提示词里连 formal 那一行的 owner 读数都没有了 ⇒ 判据 1 可能是靠删光换来的")

    # 白名单第二格：C 的入边那一行（L → C 是裁定给的唯一出边）
    c_text = _prompt(_INBOUND_L_ROLE, reg)
    inbound = next((ln for ln in c_text.splitlines()
                    if ln.startswith(_ALLOWED_L_PREFIXES[1])), "")
    assert inbound, f"{_INBOUND_L_ROLE} 的提示词里没有入边那一行 ⇒ 那一格是真空的"
    assert ROLE_NAME.search(inbound), f"入边那一行里没有 L（L → C 那条边消失了）：{inbound[:120]}"
    # 除 C 以外，谁的入边那一行都不许出现 L
    for role in OTHERS:
        if role == _INBOUND_L_ROLE:
            continue
        line = next((ln for ln in _prompt(role, reg).splitlines()
                     if ln.startswith(_ALLOWED_L_PREFIXES[1])), "")
        assert not ROLE_NAME.search(line), f"{role} 的入边那一行里出现了 L：{line[:120]}"

    # 反真空：判据函数在一份"加回找 L"的文本上必须报出来
    assert _l_mention_problems("E", "…断言能否形式化就找 L（形式化那一岗）…"), (
        "判据函数在旧句子上也报不出来 ⇒ 判据 1 读的不是这件事")


def test_the_verbatim_quote_exemption_does_not_rot() -> None:
    """反真空（豁免的牙）：允许清单里那一行必须逐字还在 G 的提示词里。

    为什么单列一条：`_l_mention_problems` 的第三格按整行相等放行，引文一旦被改写，
    豁免就再也不匹配 —— 判据 1 会红，但读者看到的是"G 又提到 L 了"，而真正的原因是
    "允许清单过期了"。这一条把过期单独报出来，理由与豁免本身同一句：
    业主原话逐字引用（D-40），改引文比留一个角色名更坏。

    负控（同一把尺子的另一半）：把那一行的最后一个字改掉 ⇒ 判据 1 必须重新点名它，
    否则"豁免"与"过期"分不开，这条判据只是又念了一遍文案。
    """
    reg = _registry()
    checked = 0
    for role, lines in _VERBATIM_OWNER_LINES.items():
        rendered = set(_prompt(role, reg).splitlines())
        for want in lines:
            assert want in rendered, (
                f"{role} 的提示词里已经找不到这条豁免的逐字原文（开头：{want[:60]!r}）⇒ "
                "豁免从此永不生效：要么把引文恢复逐字（业主原话不拆不改，D-40），"
                "要么连同这条豁免一起删掉并在报告里交代理由")
            checked += 1
    assert checked >= 1, "允许清单里一行都没读到 ⇒ 这条判据失去对象（不是'没有腐烂'）"

    victim = _VERBATIM_OWNER_LINES["G"][0]
    rotted = _prompt("G", reg).replace(victim, victim[:-1] + "！", 1)
    assert rotted != _prompt("G", reg), "负控没改到 G 的那一行 ⇒ 这一刀是空转"
    assert _l_mention_problems("G", rotted), (
        "引文改了最后一个字之后判据 1 仍然放行 ⇒ 这条豁免读的不是'逐字'")


# ============================================================ 判据 2
def test_two_b_carries_the_six_steps_and_m_dispatches_b() -> None:
    """判据 2：B 的提示词正向写全六步；M 的提示词写着"用户要形式化就派 B"。

    改前红（逐字）：B 只有「形式化那一岗的困难只交回给你，你是它唯一的出口」——
    许可、逐条派 L、给什么、要回什么、unknown 那一档全部缺席；M 写的是「两步都在 L
    那一岗」并让 M 去调它面上根本没有的 `L.check_formal` / `formal.record`。

    反真空：六步的锚点不是"一份碰巧长这样的文本"——判据 5 把其中一步删掉再判一次。
    """
    reg = _registry()
    b_text = _prompt(ROLE_B, reg)
    missing = _missing_steps(b_text, B_STEPS)
    assert missing == [], f"B 的提示词里缺这几步：{missing}"
    assert B_ESCALATION in b_text, f"B 的提示词里没有升级那一步（{B_ESCALATION}）"
    # 派 L 的名字必须写出来（只写"形式化那一岗"，读的人不知道派谁）
    assert ROLE_NAME.search(b_text), "B 的提示词里连 L 这个名字都没有 ⇒ 它派不动任何人"

    m_text = _prompt(S.CONDUCTOR_ROLE, reg)
    name, needle = M_DISPATCH
    assert needle in m_text, f"M 的提示词里没有「{name}」这一步：许可到了没有人往下交"
    # 反真空：M 那一格必须落到 B 这条边上，而不是"派 L"
    assert "M→B" in m_text, "M 的提示词里没有写 `M→B` 这条路线"

    # 反真空：尺子在一份删掉一步的文本上必须报出来
    assert _missing_steps(b_text.replace(B_STEPS[2][1], "逐条安排"), B_STEPS), (
        "删掉「逐条派 L」这一步之后尺子仍然全绿 ⇒ 判据 2 读的不是这六步")


# ============================================================ 判据 3
def test_three_non_b_prompts_have_no_negated_formalization_orders() -> None:
    """判据 3：非 B 角色的提示词里没有光秃秃的"别写 Lean / 不要要形式化"这类指令。

    改前红（逐字）：E「别自己写 Lean 源码」「不要主动去要形式化」、G「别把它排进你的
    写作流」、PAPER_PACK「别把它排进流水线」「这一趟不要写 Lean 源码、不要派
    `check_formal`」、以及每一份提示词里那句「要形式化就找 L，别自己写 Lean 源码」。

    为什么它归判据而不是提示词（`draft/63` §2 与 `draft/34` §4）：越权由工具面与边表
    钉住（判据 4 + `forbidden_edge`），伪造由受控拒绝与三态钉住；提示词只写"这件事该
    怎么做"。把"不许做"写进提示词，等于用一个靠模型自觉的句子去替代一条结构性判据。

    2026-11-22（CRIT-ALIGN，p316 起 skills 正文随提示词渲染）：判据从"出现这些词就红"
    改成"这些词旁边没有结构读数就红"（见 `NEGATED_FORMAL_ORDERS` 的注释）。反真空
    在这一条里逐字给：光秃秃的禁令必红、带结构读数的禁令必绿。
    """
    reg = _registry()
    problems: dict[str, list[str]] = {}
    for role in OTHERS:
        hits = _negated_orders(_prompt(role, reg))
        if hits:
            problems[role] = hits
    assert problems == {}, f"这些角色的提示词里还有光秃秃的否定式指令：{problems}"
    # 反真空（同一把尺子的两面）：光秃秃的禁令必须红；旁边给了结构读数就不算禁令。
    assert _negated_orders("- 别自己写 Lean 源码。"), (
        "反真空失效：光秃秃的一句「别自己写 Lean 源码」抓不到 ⇒ 这一半是空转")
    assert not _negated_orders(
        "- 别自己写 Lean 源码；这一档你没有工具、也没有到那条通道的边，由 B 逐条安排。"), (
        "反真空失效：旁边写了结构读数的禁令仍被报 ⇒ 判据读的不是「有没有读数」")
    # 正控（反真空的另一半）：正向指引确实在 —— 每一份非 B 角色的提示词都说清了
    # 形式化要不要做由谁定、结论以什么为准。
    for role in OTHERS:
        text = _prompt(role, reg)
        assert "用户" in text and "形式化" in text, (
            f"{role} 的提示词里既没有「用户」也没有「形式化」⇒ 判据 3 可能是靠删光换来的")


# ============================================================ 判据 4
def test_four_only_l_holds_formal_tools() -> None:
    """判据 4：工具面实跑 —— 除 L 以外没有角色拿得到 `formal.*`。

    改前红：这一条的正控那一半（`verify.check_formal` 曾在 E / F / G 的面上）——
    今天 `formal.*` 三件只发给 L，所以本判据守的是"以后也别漏给别人"。

    反真空：L 那一面必须真的有那三件（否则"别人没有"可能只是因为"谁都没有"），
    并且 `verify.check_formal` 不许以任何形态回到任何角色的面上。
    """
    build = build_registry()
    faces = {role: sorted(s.name for s in build.registry.for_role(role))
             for role in (*S.ROLES, S.CONDUCTOR_ROLE)}
    foreign = {role: [n for n in names if n.startswith("formal.")]
               for role, names in faces.items() if role != ROLE_L}
    foreign = {role: hits for role, hits in foreign.items() if hits}
    assert foreign == {}, f"这些角色拿得到 formal.*：{foreign}"

    for want in ("formal.formalize", "formal.check_formal", "formal.record"):
        assert want in faces[ROLE_L], f"L 的工具面里缺了 {want}：{faces[ROLE_L]}"
    assert "verify.check_formal" not in set(build.registry.names()), (
        "`verify.check_formal` 还在注册表里 —— 形式化的入口只有 L 那三件")
    for role, names in faces.items():
        assert "verify.check_formal" not in names, f"{role} 的工具面上还有 verify.check_formal"


# ============================================================ 判据 5
def test_five_a_dropping_one_step_turns_the_six_step_criterion_red(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """判据 5 的前半（反真空）：把 B 六步里那一步（逐条派 L）删掉 ⇒ 判据 2 必红。

    删的是真身里的一句话再走真渲染（`ROLE_BRIEFS` 是声明层视图，渲染就照它排版），
    不是判据自己那份锚点表 —— 所以这条负控证明的是"判据 2 读的是提示词"。
    """
    reg = _registry()
    brief = AP.ROLE_BRIEFS[ROLE_B]
    needle = B_STEPS[2][1]
    assert any(needle in p for p in brief.policy), (
        f"夹具前提不成立：B 的 policy 里找不到那一步的锚点 {needle!r}")
    kept = tuple(p.replace(needle, "逐条安排") for p in brief.policy)
    assert kept != brief.policy, "夹具前提不成立：改写没有落到任何一条 policy 上"
    monkeypatch.setitem(AP.ROLE_BRIEFS, ROLE_B, dataclasses.replace(brief, policy=kept))

    text = _prompt(ROLE_B, reg)
    assert _missing_steps(text, B_STEPS) == [B_STEPS[2][0]], (
        f"删掉那一步之后尺子报的是 {_missing_steps(text, B_STEPS)} —— 它没盯住这一步")


def test_five_b_putting_l_back_in_a_partner_table_turns_criterion_one_red(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """判据 5 的后半（反真空）：把 L 加回某个角色的伙伴表 ⇒ 判据 1 必红。

    两条路各加一次：① 给 A 开一条 `A → L` 的出边（伙伴表照边表现算）；
    ② 把 L 加回主控的"全体"那一栏（`_CONDUCTOR_PARTNER_ROLES`）。两条都必须当场红，
    否则判据 1 读的只是"今天的伙伴表恰好没有它"，而不是"边表说没有它"。
    """
    reg = _registry()
    # ① A → L
    patched = {role: frozenset(values) for role, values in C.ALLOWED_EDGES.items()}
    patched["A"] = frozenset(set(patched["A"]) | {ROLE_L})
    monkeypatch.setattr(C, "ALLOWED_EDGES", patched)
    problems = _l_mention_problems("A", _prompt("A", reg))
    assert problems, "把 A → L 加回边表之后判据 1 仍然全绿 ⇒ 它读的不是伙伴表"
    monkeypatch.undo()

    # ② M 的"全体"那一栏
    monkeypatch.setattr(AP, "_CONDUCTOR_PARTNER_ROLES",
                        tuple(S.ROLES))
    problems = _l_mention_problems(S.CONDUCTOR_ROLE, _prompt(S.CONDUCTOR_ROLE, reg))
    assert problems, "把 L 加回主控的伙伴表之后判据 1 仍然全绿 ⇒ 它读的不是伙伴表"
