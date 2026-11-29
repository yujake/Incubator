# -*- coding: utf-8 -*-
"""M 的「缺 V 签怎么处理」一条权威 + 三处指针；D 的「销号 / 收口」两条合成一条。

## 这一改的来源

审计 `temp/audit-mad/REPORT.md` §1.1 M5（`POLICY:L24 + L50 + L52 + L53`，四条合计 2,022 字
讲同一件事）与 §3.1 D1（`POLICY:L31 + L32`，销号 / 收口，合计 756 字）。落地报告：
`temp/fixmdedup/REPORT.md`（含复算命令、逐字改前/改后、规则对照表、字数表、两张 git 快照）。

## 判据（六条，对应施工单的 a–f）

- a `test_a_*`：权威表述只出现一处 —— 按段名定位「缺 V 签怎么处理（唯一权威）」，
  `ROLE_POLICY` 里恰好一条命中；另外三处不再是带规则的正文（长度上限 + 不含搬走的关键读数）。
- b `test_b_m_rule_*` / `test_b_d_rule_*`：四条（D 两条）原文里每一条规则在同一份渲染面里
  仍读得到。逐条参数化 ⇒ 缺哪一条就红哪一条（不是"整段还在"就算过）。
- c `test_c_*`：字数下降是现算的，且不靠"别的段也短了"：四处合计（权威 + 三条指针）
  必须 ≤ 2,022 − 800；M 的整份提示词与 `ROLE_POLICY` 各自也钉在同一条线上。
- d `test_d_*`：反真空 —— 把权威那一条整段摘掉，b 必红（证明指针指着的是一处真内容，
  不是三句"见上面"互相指）；D 侧反真空 = 摘掉合并后的那条 ⇒ D 的 b 红。
- e `test_e_*`：每个指针文本能在同一份渲染面里找到目标条 —— 指针里引的「…」与目标条的
  粗体段名逐字相同，且目标恰好一条。
- f `test_f_*`：十份声明层的共用政策副本仍逐字相同，且共用段在同一份渲染面里只印一次
  （这一改没碰共用段；碰了就会在这里红）。

## 边界

只读渲染面与声明层，零真实模型调用；注册表用 tmp 工作区现装（与生产同一个 `build_registry`）。
不抬版本（`PROMPT_VERSION` / digest / golden 由 lead 收口时一次做）—— 那几张表按段摘要冻结，
改段正文后它们会红，属预期红，见落地报告 §6。
"""
from __future__ import annotations

import pathlib
import re
from typing import Any

import pytest

from agentflow import agent_prompts as AP
from agentflow import shared_policy as SP
from agentflow.conductor import Conductor
from agentflow.specs import builtin_specs
from agentflow.store import Store
from agentflow.tools import build_registry

#: 改前读数（`temp/fixmdedup/probe_render.py --label before`，2026-11-28，HEAD 026a68f3 那一棵树）：
#: M 整份提示词 = 111,998 字符（产品缺省档：Lean 关）、M 的 `ROLE_POLICY` = 27,697 字、
#: 四处合计 = 2,022 字（含每行前面那个 `-`，与审计报告同一口径）。
#:
#: 套件基线是 Lean 开（`conftest.py` 的 `AGENTFLOW_LEAN_ENABLED=1`），整份提示词比缺省档多一截
#: （L 相关的段与 policy 改写）。这一改的四处一个字符都不在那一段里 ——
#: `probe_render.py --label after` 与 `--label afterlean` 的两份 prompt 里那四行逐字相同。
#: 套件那一档的改前值由同一份渲染面复算：after(lean on) + [before(lean off) − after(lean off)]
#: = 112,250 + 830 = 113,080（`temp/fixmdedup/rehearsal.txt` 的 ① 第一、二行就是这两个读数）。
#:
#: 注意：这条整份提示词的下界会被别的路影响（别的路改 M 的别的段、或改 L 相关文案都会挪它）；
#: 真咬合的判据是下面那两条 mode 无关的（四处合计、ROLE_POLICY），这一条只是"整份也小了"的旁证。
BEFORE_PROMPT_CHARS_LEAN_ON = 113_080
BEFORE_POLICY_FLAT = 27_697
BEFORE_FOUR_SPOT_FLAT = 2_022
#: D 那两条的改前合计（审计 D1：519 + 237）。
BEFORE_RETIRE_FLAT = 756
#: 施工单的下限（不是目标值；实测见报告 §5）。
MIN_SAVING = 800

AUTH_TITLE = "缺 V 签怎么处理"
AUTH_HEAD = f"**{AUTH_TITLE}（唯一权威）**"
POINTER_TEXTS = (
    f"见「{AUTH_TITLE}」",
)
#: 三个指针位的首句（旧 L50 / L52 / L53）。它们必须还在：既有判据
#: （`tests/test_v_signing_belongs_to_b_e_f.py::test_m_has_no_obligation_to_dispatch_v`、
#: `tests/test_secretary_writes_the_brief.py`）按这两句钉"撤掉的义务有落点"。
POINTER_OPENERS = (
    "**要有人走查就派 D 去办**",
    "**看到「成立」不等于签住了**",
    "**「攻」里出现 `statement_id` 就当场交给 D 去核签**",
)
#: 指针位的长度上限：超过它说明那一段又把规则抄回来了（"指针"退化成"第二份正文"）。
POINTER_MAX_FLAT = 60

#: 从权威段里搬走的关键读数 —— 它们不许出现在三个指针位上。
MOVED_DETAIL = (
    "manuscript_unsigned",
    "reviewed_proof_rows",
    "fault_unrepaired",
    "pre_theorem",
    "proof_review_without_evidence",
    "weaker_than_evidence",
    "target_not_silent",
)


def _flat(text: str) -> int:
    return len(re.sub(r"\s+", "", str(text)))


def _items(role: str) -> tuple[str, ...]:
    """声明层的那份 policy（`builtin_specs`）—— 与渲染面同一份真身。"""
    return tuple(str(x) for x in builtin_specs()[role].brief.policy)


def _policy_lines(prompt: str) -> list[str]:
    """渲染面里的 policy 条目：从「这次运行的政策：」到空行（段尾）之间的那些 `- ` 行。

    真身是 `agent_prompts.ROLE_BRIEFS` 里那一份 `policy`（渲染成段名 `ROLE_POLICY`），
    但这里按渲染文本切 —— 判据看的是模型读到的
    那一行（AGENTS.md R7 的补充：取证要看渲染后的那一行）。两个细节按实测钉住：

    - 段内某一条里可能有换行（D 的「方法学」那一条），续行不以 `- ` 起手 ⇒ 并回上一条，
      不许当成段尾（否则后面的条目全被截掉，判据会假绿/假红各一半）；
    - 段与段之间是空行 ⇒ 这才是段尾。
    """
    out: list[str] = []
    started = False
    for line in prompt.splitlines():
        if not started:
            if line.startswith("这次运行的政策"):
                started = True
            continue
        if not line.strip():
            if out:
                break
            continue
        if line.startswith("- "):
            out.append(line)
        elif out:
            out[-1] = out[-1] + line
        else:
            break
    return out


@pytest.fixture(scope="module")
def renders(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """M / D 的渲染面（同一份现装注册表，与生产同一个 `build_registry`）。"""
    ws = tmp_path_factory.mktemp("fixmdedup")
    store = Store(ws)
    store.init()
    cond = Conductor(store, policy=None, backend=None)
    reg = build_registry(store=store, conductor=cond, workspace_root=ws).registry
    out: dict[str, Any] = {}
    for role in ("M", "D"):
        prompt = AP.system_prompt(role, registry=reg)
        out[role] = {"prompt": prompt, "lines": _policy_lines(prompt)}
    return out


# ============================================================ a 权威只出现一处


def test_a_the_authoritative_statement_exists_exactly_once(renders: dict[str, Any]) -> None:
    """a：`ROLE_POLICY` 里「缺 V 签怎么处理（唯一权威）」恰好一条，其余三处不再是正文。

    按段名定位（`AUTH_HEAD` 带「唯一权威」那一格），不按行号、不按"出现过这几个字"：
    三个指针里也会引这个段名 ⇒ 只数段名会把指针也数进来。
    """
    lines = renders["M"]["lines"]
    hits = [x for x in lines if AUTH_HEAD in x]
    assert len(hits) == 1, (
        f"权威表述命中 {len(hits)} 处（必须恰好 1 处）：\n  - " + "\n  - ".join(h[:90] for h in hits))
    # 段名在整份渲染面里也只许出现一次（模板不另抄一份）。
    assert renders["M"]["prompt"].count(AUTH_HEAD) == 1, (
        f"「{AUTH_HEAD}」在 M 的渲染面里出现了 {renders['M']['prompt'].count(AUTH_HEAD)} 次")
    # 其余三处只留指针：不得再抄回带读数的正文。
    pointer = POINTER_TEXTS[0]
    others = [x for x in lines if AUTH_HEAD not in x and pointer in x]
    assert len(others) == len(POINTER_OPENERS), (
        f"三个指针位只找到 {len(others)} 个：{[x[:40] for x in others]}")
    for line in others:
        assert _flat(line) <= POINTER_MAX_FLAT, (
            f"指针位 {line[:40]!r} 有 {_flat(line)} 字（上限 {POINTER_MAX_FLAT}）"
            " —— 规则又被抄回来了，这不是指针")
        for token in MOVED_DETAIL:
            assert token not in line, f"指针位里还在讲 {token}（那是权威段的正文）"
    # 每个指针位都还保留着旧首句（既有判据按它们钉"撤掉的义务有落点"）。
    joined = "\n".join(lines)
    for opener in POINTER_OPENERS:
        assert opener in joined, f"指针位的旧首句不见了：{opener}"


# ============================================================ b 规则一条不丢


#: 四条原文（审计 M5）逐条拆出来的 24 条规则：`(id, 说明, 必须同时命中的字面)`。
#: 每条只在同一份渲染面里核 —— 不按"那一段还在不在"判，按"这句话还读不读得到"判。
M_RULES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("R1", "F 只能间接派：要 F 攻坚就派 D、由 D 建计划并派 F",
     ("**F 仍然只能间接由父代理转达**", "要 F 攻坚就派 D", "D 建计划并派 F")),
    ("R2", "B 可以直接派；命题进台账走 `B.register_statement`",
     ("B 你可以直接派", "`B.register_statement`")),
    ("R3", "V 不在 M 的出边里",
     ("V 不在你出边里",)),
    ("R4", "签不经 M 的手：签在 V 侧颁发、收方（F/E/B）落",
     ("签在 V 侧颁发", "收方（F / E / B）落")),
    ("R5", "F、E、B 各有直连 V 的边，逐格以伙伴表为准",
     ("**F、E 与 B 各有直连 V 的边**", "伙伴表")),
    ("R6", "点名 F 判 `forbidden_edge`（边不存在、不是故障）⇒ 换 `M→D→F`、别重试",
     ("`forbidden_edge`", "`M→D→F`", "别重试")),
    ("R7", "M 没有 V 签的编辑权、也没有获取 V 签的义务",
     ("没有 V 签的编辑权", "获取 V 签的义务")),
    ("R8", "缺签一律转 D：由 D 让产出者自己先把稿送 V 签",
     ("让产出者自己先把稿送 V 签", "两家都经 **D**")),
    ("R9", "命题已在册而缺 V 签 ⇒ B 侧的问题：让 B 处理（重送/补证/明确放弃）、别补签",
     ("命题已在册而缺 V 签", "让 **B** 处理", "重送 / 补证 / 明确放弃", "别补签")),
    ("R10", "界线是 V 签不是洗不洗；无签的证明 B 不处理",
     ("界线是 V 签不是洗不洗", "无签的证明 B 不处理")),
    ("R11", "B 二阶段优化后仍要重拿 V 签盖住这一版才许替换（优化不是绕过签的路）",
     ("优化仍要重拿 V 签盖这一版才许替换",)),
    ("R12", "F 产出没签 = F 侧工作异常；E 穷举稿同理；D 的携带单只带已签那份",
     ("F 产出但没签", "F 侧的工作异常", "E 穷举稿同理", "D 的携带单只带已签那份")),
    ("R13", "`manuscript_unsigned` 在 state 的 research 读数 / patrol 异常清单里点名，"
            "`next_action` 已经指到 D",
     ("`manuscript_unsigned`", "`conductor.state`", "`conductor.patrol`",
      "`next_action` 指到 D")),
    ("R14", "有证明级断言而 `reviewed_proof_rows` 记 0 ⇒ 不许当「天然为 0」",
     ("`reviewed_proof_rows` 记 0", "天然为 0")),
    ("R15", "处置二选一：派 D 核签，或在验收表那一行写清为什么没有任何一签",
     ("派 D 核签", "验收表那一行写清为什么没有任何一签")),
    ("R16", "`fault_unrepaired` 也算未签（打回后没有更新的干净「成立」，含「V 写成立、轴是 fault」）",
     ("`fault_unrepaired`", "V 写成立、轴是 fault")),
    ("R17", "它不影响收工能不能过（读数不是 blocker，收工门不因它拦）—— 落在下一条政策里",
     ("不是 blocker", "收工门不因它拦")),
    ("R18", "那一份稿仍然得改稿后重送或明确放弃 —— 两条出路逐条落在下一条政策里",
     ("① **重送**", "② **明确放弃原命题**")),
    ("R19", "攻的 history 里有 `statement_id` ⇒ 同一轮派 D 核签（不要等收工）",
     ("`data/attack_plans.json`", "`recent_steps`", "**同一轮**派 D 核签")),
    ("R20", "已签过的不许要求再签（`verifications` 最近一签「成立」且 `proof_sha256` 相符）",
     ("不许要求再签", "最近一签「成立」", "`proof_sha256` 相符")),
    ("R21", "① 落点必须是 `verifications/<命题号>.jsonl` 那一行（成立且无未解决 error），"
            "不收口头结论",
     ("`verifications/<命题号>.jsonl`", "无未解决 error", "不收口头结论")),
    ("R22", "② 不许把等级直接写成 `pre_theorem`：写入期当场拒（`proof_review_without_evidence`，"
            "整笔事务不写一行）",
     ("`pre_theorem`", "当场拒", "`proof_review_without_evidence`", "整笔事务不写一行")),
    ("R23", "反过来：签已在盘上（`proof_text` 非空＋最近一签成立＋sha 相符）而这一行停在 "
            "`conjecture`/`strong_conjecture` ⇒ `verify` 报 `weaker_than_evidence`（warning），该升就升",
     ("`proof_text` 非空", "`proof_sha256` 相符", "`strong_conjecture`",
      "`weaker_than_evidence`", "该升就升")),
    ("R24", "③ 计划 history 里有 `statement_id` 而 verifications 没有对应行 ⇒「攻」那格记 "
            "`unknown`（不是 `pass`）",
     ("那格记 `unknown`", "不是 `pass`")),
)


def _missing(text: str, needles: tuple[str, ...]) -> list[str]:
    return [n for n in needles if n not in text]


@pytest.mark.parametrize("rule_id,desc,needles", M_RULES, ids=[r[0] for r in M_RULES])
def test_b_m_rule_survives_the_merge(
        renders: dict[str, Any], rule_id: str, desc: str, needles: tuple[str, ...]) -> None:
    """b（M）：规则 `{rule_id}` 的每一句字面都必须仍在 M 的渲染面里。"""
    text = renders["M"]["prompt"]
    missing = _missing(text, needles)
    assert missing == [], (
        f"{rule_id}（{desc}）在合并后读不到了：缺 {missing}") 


#: D 的两条原文（审计 D1）拆出来的 10 条规则。
D_RULES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("D1", "销号入口与参数：`retire_child(child_name=…, reason=…)`，循环里的 `retire` 是旧路",
     ("`conductor.retire_child(child_name=…, reason=…)`", "`child_name` 给名册名如 D1",
      "`reason` 写一句为什么", "循环里的 `retire` 是**旧路**")),
    ("D2", "判定与落盘都在秘书那一侧，你只负责发起",
     ("判定与落盘都在秘书那一侧，你只负责发起",)),
    ("D3", "只有静默的子代理可销（静默的定义 / 兜底计时器不算 / 无未消板项 / 名字永久不复用）",
     ("**只有静默的子代理可销**", "框架挂的兜底计时器不算它的", "名下没有未消的板项",
      "名字永久不复用")),
    ("D4", "在飞 / 待机 / 读不到 三档受控拒绝（`target_not_silent`）并各给一条处置",
     ("`refusal_code=target_not_silent`", "在飞就等它收工",
      "待机就先把那几条计时器的事办完", "读不到就重读一次再判")),
    ("D5", "派过 C / E / F 之后别让它们一直挂着：名册越长、收工读数越失真",
     ("派过 C / E / F 之后别让它们一直挂在名册上", "留着不销会让名册越来越长、收工读数失真",
      "「还有谁」与实际「还能派谁」分家")),
    ("D6", "销号 ≠ 停止：要它此刻停下来用叫停/停止",
     ("**销号 ≠ 停止**", "拿销号去停一个还在跑的")),
    ("D7", "收口 ≠ 销号：收口 = 做完了、还在册、可以再接活",
     ("**收口 ≠ 销号**", "收口 = 这活做完了、它还在册、可以再接活")),
    ("D8", "再派同类子代理要新建、按序号发下一个未用名、用过的名字一律不再发",
     ("再派同类子代理（如再要一个 F）就新建一个", "让秘书按序号发下一个未用名",
      "用过的名字一律不再发", "F1 用过就是 F2、F3", "已销号的也绝不回收")),
    ("D9", "名字点重了会被受控拒绝，并写清它是活跃 / 已收口 / 已销号",
     ("名字点重了会被受控拒绝", "活跃 / 已收口 / 已销号")),
    ("D10", "`reuse=<名>` 只有一个意思：同一个子代理再接一件活（收口了没销号就能接）",
     ("`reuse=<名>` 只有一个意思", "收口了但还没销号就能接", "已销号的名字不可用")),
)


@pytest.mark.parametrize("rule_id,desc,needles", D_RULES, ids=[r[0] for r in D_RULES])
def test_b_d_rule_survives_the_merge(
        renders: dict[str, Any], rule_id: str, desc: str, needles: tuple[str, ...]) -> None:
    """b（D）：D 那两条合并之后，每一条规则的字面仍必须在 D 的渲染面里。"""
    text = renders["D"]["prompt"]
    missing = _missing(text, needles)
    assert missing == [], f"{rule_id}（{desc}）在合并后读不到了：缺 {missing}"


# ============================================================ c 字数下降（现算）


def test_c_the_authoritative_block_shrinks_by_at_least_800(renders: dict[str, Any]) -> None:
    """c：四处合计（权威 + 三条指针）必须比改前的 2,022 字少 ≥ 800 —— 不靠别处变短。"""
    lines = renders["M"]["lines"]
    four = [x for x in lines if AUTH_HEAD in x or POINTER_TEXTS[0] in x]
    assert len(four) == 4, f"四处只找到 {len(four)} 处：{[x[:30] for x in four]}"
    now = sum(_flat(x) for x in four)
    assert now <= BEFORE_FOUR_SPOT_FLAT - MIN_SAVING, (
        f"四处合计 {now} 字（改前 {BEFORE_FOUR_SPOT_FLAT}，要求 ≤ "
        f"{BEFORE_FOUR_SPOT_FLAT - MIN_SAVING}）—— 省了 {BEFORE_FOUR_SPOT_FLAT - now} 字")


def test_c_the_m_prompt_and_policy_shrink_too(renders: dict[str, Any]) -> None:
    """c：M 的整份提示词与 `ROLE_POLICY` 各自也要比改前少 ≥ 800（两条独立读数）。"""
    prompt = renders["M"]["prompt"]
    policy_flat = sum(_flat(x) for x in renders["M"]["lines"])
    # 整份提示词的基线取"套件那一档"（Lean 开 = 113,080）。产品缺省档（Lean 关）的改前是
    # 111,998、改后 111,084 —— 那条也满足同一个下界，所以这条判据对两档都成立。
    assert len(prompt) <= BEFORE_PROMPT_CHARS_LEAN_ON - MIN_SAVING, (
        f"M 的提示词 {len(prompt)} 字符（Lean 开档改前 {BEFORE_PROMPT_CHARS_LEAN_ON}）")
    assert policy_flat <= BEFORE_POLICY_FLAT - MIN_SAVING, (
        f"M 的 ROLE_POLICY {policy_flat} 字（改前 {BEFORE_POLICY_FLAT}）")


# ============================================================ d 反真空


def test_d_deleting_the_authoritative_item_makes_b_red(renders: dict[str, Any]) -> None:
    """d：把权威那一条整段摘掉 ⇒ b 必红（指针指着的是一处真内容）。

    摘的是声明层那一条（渲染面的唯一来源），然后按 b 的同一张规则表复算：
    至少 15 条规则必须当场读不到 —— 否则说明 b 的绿是"别处也在讲"给的假绿。
    """
    items = _items("M")
    kept = tuple(x for x in items if AUTH_HEAD not in x)
    assert len(kept) == len(items) - 1, "夹具前提：M 的 policy 里确实有那一条唯一权威"
    stripped = "\n".join(kept)
    dead = [rid for rid, _desc, needles in M_RULES if _missing(stripped, needles)]
    assert len(dead) >= 15, (
        f"摘掉权威段之后只有 {len(dead)} 条规则读不到（应当 ≥15）—— b 的绿不是那一段给的：{dead}")
    # 三个指针位也还在（它们是"指路"，不是"正文"）—— 所以摘掉之后 b 的红必须来自权威段本身。
    assert all(op in stripped for op in POINTER_OPENERS), "指针位跟着没了 ⇒ 这不是反真空，是删过头"


def test_d_deleting_the_retire_item_makes_d_red(renders: dict[str, Any]) -> None:
    """d（D）：把合并后的销号那一条摘掉 ⇒ D 的 b 全红。"""
    items = _items("D")
    kept = tuple(x for x in items if "主动销号" not in x)
    assert len(kept) == len(items) - 1, "夹具前提：D 的 policy 里确实有那一条"
    stripped = "\n".join(kept)
    alive = [rid for rid, _desc, needles in D_RULES if not _missing(stripped, needles)]
    assert alive == [], f"摘掉之后仍有 {alive} 条读得到 —— D 的 b 不是那一条给的"


def test_d_retire_is_one_item_and_shrinks(renders: dict[str, Any]) -> None:
    """d（D 结构面）：销号与收口合成一条，且合计字数比改前的 756 字少。"""
    lines = renders["D"]["lines"]
    hits = [x for x in lines if "主动销号" in x]
    assert len(hits) == 1, f"「主动销号」命中 {len(hits)} 条（合并后应当 1 条）：{[h[:40] for h in hits]}"
    assert "**收口 ≠ 销号，再派同类子代理要新建**" not in "\n".join(lines), "旧的第二条还在"
    now = _flat(hits[0])
    assert now <= BEFORE_RETIRE_FLAT - 60, (
        f"合并后 {now} 字（改前 {BEFORE_RETIRE_FLAT}）—— 只省了 {BEFORE_RETIRE_FLAT - now} 字")


# ============================================================ e 指针可落地


@pytest.mark.parametrize("opener", POINTER_OPENERS, ids=["L50", "L52", "L53"])
def test_e_each_pointer_lands_on_the_authoritative_item(
        renders: dict[str, Any], opener: str) -> None:
    """e：指针引的段名必须与同一份渲染面里那一条的唯一权威逐字相同。"""
    lines = renders["M"]["lines"]
    ptr = [x for x in lines if opener in x]
    assert len(ptr) == 1, f"指针位 {opener} 命中 {len(ptr)} 处"
    quoted = re.findall(r"「([^」]+)」", ptr[0])
    assert quoted, f"指针 {ptr[0][:40]!r} 里没有「…」—— 读者无法定位"
    target = quoted[-1]
    hits = [x for x in lines if x.startswith(f"- **{target}")]
    assert len(hits) == 1, (
        f"指针指向「{target}」，但渲染面里以它为段名的条目命中 {len(hits)} 条")
    assert "（唯一权威）" in hits[0], f"指针落到的那一条 {target!r} 没标「唯一权威」"


def test_e_no_pointer_points_at_a_missing_section(renders: dict[str, Any]) -> None:
    """e（反真空的另一端）：把指针里的段名改一个字，e 的落地判据必须红。"""
    lines = renders["M"]["lines"]
    broken = [x.replace(AUTH_TITLE, AUTH_TITLE + "X") for x in lines if AUTH_TITLE in x]
    assert broken, "夹具前提：渲染面里确实有那个段名"
    # 同一个"落地"判据照抄一遍，喂给它的是坏掉的那个指针。
    quoted = re.findall(r"「([^」]+)」", broken[0])
    target = quoted[-1]
    hits = [x for x in lines if x.startswith(f"- **{target}")]
    assert hits == [], f"指针里的段名被改坏之后居然还落得到 {target!r} ⇒ e 是空转的"


# ============================================================ f 共用段


def test_f_the_shared_policy_copies_are_still_verbatim(renders: dict[str, Any]) -> None:
    """f：十份声明层的共用段副本仍逐字相同，且共用段在同一份渲染面里只印一次。

    拿 D 的渲染面当读数：M 的时钟 / 看下级 / 撤板项三条是它自己的写法（与共用段那三条
    不是同一段正文，`shared_policy.copies()` 里没有 M）—— 用 M 数会得到 0 次，那是"这一段
    没有它"，不是"印了两份"。
    """
    assert SP.SHARED_ENTRIES, "夹具前提：共用政策表非空"
    for _key, title, prefix in SP.SHARED_ENTRIES:
        found = SP.copies(prefix)
        assert len(found) >= 6, f"共用段 {title!r} 只剩 {len(found)} 份副本：{[r for r, _ in found]}"
        bodies = {body for _role, body in found}
        assert len(bodies) == 1, (
            f"共用段 {title!r} 的副本不再逐字相同（{len(bodies)} 种写法）—— "
            "只改了一份声明层：渲染面印的是共用段里那一份，改的那份不会生效")
        # 渲染面里它只该出现一次（共用段那一处）；各角色 policy 里的副本已被摘掉，只留一句指针。
        got = renders["D"]["prompt"].count(prefix)
        assert got == 1, f"共用段 {title!r} 在 D 的渲染面里出现了 {got} 次（应当 1 次）"
