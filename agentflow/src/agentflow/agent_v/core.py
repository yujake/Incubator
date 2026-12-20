# -*- coding: utf-8 -*-
"""智能体 V：证明级验证（只读）。

H 是稿件级正式审查（五元位第 5 位）；V 是证明级验证（第 3 位）—— 两个粒度、两套凭据、
两个台账。V 做三件事，三条都在这里落地：I12 冷启动（每次审校只把"证明全文 + 只读读数"
拼进提示词；`verifications.cold_start_prompt` 只收字符串，没有任何 store / conductor /
registry 句柄参数，"独立性"因此是结构性质）；I10 硬禁令 + 同段依据（逐条查无条件前提 /
无依据的步骤 / "易证、显然"这类缝 / 引用到不干净的命题，每条问题指到那一步，落进
findings 的 `step`）；I17 整篇重读（证明是整体一次交给它的输入，不是逐单元切开的碎片）。

它只写一个文件，不写任何表：`read_only=True`、`write_set=frozenset()`（`specs/v.py`）。
唯一产物是 `verifications/<命题号>.jsonl`（追加式，`verifications.record_verification`
发号）。所以它拿不到任何写工具 —— 这不是"约定只读"，是 `tools.base._role_surface` 的
结构性剥离（`tools.READ_ONLY_ROLES` 含 `"V"`）。

签字要能到命题那一行上（由秘书落地）：`verify_proof` 调
`verifications.record_verification(..., store=self.store, flip=False)`，只把台账那一行
落盘；把被签的那一份证明的 `reviewed` 翻上去是 `verifications.sign_statement` 的事，
唯一调用者是 V 的秘书（`Secretary.decide_sign_issuance` 的落地那一步）。为什么必须由
签名这条路径自己写：否则"V 签了、台账上写着成立"与"命题那一行的 reviewed 位"之间没有
连接，收工门 R10 恒 0。写回结果在返回值 `review_write` 里（写没写成、为什么、回滚了
没有），失败不静默吞掉。

V 只产审稿意见：在册档发不发签由 V 的秘书决定（连续 3 次 clean 才发）。未在册档是明文
例外：不经秘书判，三转 clean 即由 V 颁发签信封（`vsigns.issue`），手稿签块仍由收方
秘书落。所以 `verify_proof` 返回值里的 `signed_bit3` 在在册档读的是"秘书真的把位翻上去
了没有"（不是"台账里的票数够不够"）；在未在册档恒为 False —— 那一档没有命题行可翻，
签落在 `out/vsigns/` 与 pending 台账上。

「连续 3 次」是 V 在数，不是 F 提交 3 次：`verify_proof` 一次调用自己问模型（同一份
正文、同一个 `proof_no`），每一问都落一行台账、都问一次秘书发不发；clean 那一档一个
字都不发给 F。连判只有两种终局（上界动态等于门槛，:func:`review_pass_bound` 现读
`VR.SIGN_STREAK_NEED`）：① 连续 `VR.SIGN_STREAK_NEED` 转 clean ⇒ 秘书发签；② 任一转判
出 `fault` ⇒ 立刻终止，这一转就是终局，台账那一行经秘书洗稿后由
`agent_loop.v_rejections_digest` 与 `deliver_v_verdicts` 打回给 F；V 自己的结论不是
「成立」那一档也立刻停（它本身就是打回）。

同一份正文连续起 count（2026-11-28 业主裁定，逐字：「三次会审就是三次 V→V秘书→
V秘书分析为没问题则计数+1，有毛病终止并打回」）：一次 `verify_proof` 里连判
`SIGN_STREAK_NEED` 转，台账每一行带 `review_pass`（这一趟的第几轮）与 `review_call`
（这一趟的调用 id）；秘书的发签门槛 = `sign_counting` 现数 —— 计数单位是同一份正文
（稿路径 + 正文 sha），按时间跨送审累计的秘书断言，任一 fault 立即终止
（streak 归零、不发签、finding 打回作者，跨送审也算）。调用方自报的 `within_call`
只是读数；台账尾部的历史连续数（`consecutive_holds` / `legacy_rows`）只作历史读数；
旧台账没有 `review_call` / `review_pass` 的行 = 历史形态，读得出、但不按新规则重算成签。

秘书的语义判定只有两档：拿不准、只挑出一处小记号问题、只说"我没逐行验证"——统统算
`fault`。词表里也只有两格（`secretary.V_REPLY_VERDICTS`）：模型若答词表外的写法（包括
历史那一格"判不了"）⇒ `judge()` 判"不采信" ⇒ `checked=False`（没查成），不会被折成
第三种结论。老台账行上那个轴名也没有兼容读 —— 读出来是空轴（这一行没有轴），连续计数
里没有一条分支认它。"没查成"不是判定：秘书问不出来 / 模型输出不合法 / 台账写不进去
⇒ 框架失败：终止、`checked=False` + 明确 reason，不许当成 fault 打回、也不许说"次数没
到"。没有判断面（装配缺口）与"问过、没答上来"分开读：后者 `reason` 以
`secretary_unjudged` 开头，前者是"这一趟没人能发这一签"（V 的审阅照算、台账照落）。
"循环跑完而既没签也没打回"不是一条终局：它只可能来自病态配置（门槛 ≤0）或秘书在次数够
的那一转既不签也不判出问题 ⇒ 返回值报内部不一致（`checked=False` + 明确 `reason`），
绝不写成"次数没到"。逐次读数在返回值的 `review_passes` 里（每项带 `terminal`）。

V 的判词只是陈述；轴只有两态：`verdict` / `findings` / `defect_step` 只由
`parse_verdict` 做结构解析；`成立` / `有毛病` 是轴的名字（`secretary_judge.axis`），
连续次数与签发只看那个轴。判 `fault` 而 V 没给 `defect_step` ⇒ 秘书定出那一步。散文支
的轴一律由 V 秘书做语义分析后给出（`source=secretary:v_reply_defect`）；穷举支是唯一
例外：那一支没有 V 的散文回复，轴由机械会审自己的两态读数给（`exhaustionreport.review`，
台账行 `source=exhaustion_report`），不经秘书。"检查器自己没跑成"（没接线 / 输出不是
合法 JSON / 缺 `verdict` 字段）不是轴：那种情况 `checked=False` 且台账里不留行（绝不写
一行"没查成"来冒充"审过了"）。两种失败形态的读数分开：`reason="judge_not_wired"`（没有
模型缝，这次根本没看）与 `reason="unparsable"`（看了、但拿回来的不是合法结论）；穷举型
证据缺材料是 `missing_material`（缺哪一块进 `detail`）。秘书这一问没查成是另一档：台账
照落（`secretary_judge.checked=False`），只是那一转不算 clean、也不按 V 的判词补判。
"""

from __future__ import annotations

import hashlib
import uuid
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from .. import manuscriptfamily as _MFAM  # 手稿族/号/后缀的唯一判定表（T2）
from .. import reviewplan as _RP  # V 按稿件类型决定审法与趟数（2026-12-10 业主裁定）
from .. import schema as S   # 命题号形态的唯一来源（当前宽度 + 旧四位读侧兼容）
from .. import verifications as VR
from .. import proofregistry as _PR
from ..store import StoreError

#: V 在台账里的默认实例名（`bit3_payload` 的 `reviewed_by.verifier` 就是它）。
DEFAULT_VERIFIER = "agent-V"

#: V 的受控拒绝码表：`kind` 是档，`reason` 是细则。
#:
#: 为什么两个名字都留（2026-11-05 走查 D7：同一个拒绝给出
#: `kind=proof_manuscript_required` / `reason=proof_text_needs_a_manuscript`）：
#: `kind` 回答"这一笔拒的是哪一档"，它与 B 侧同一件事的码同名
#: （`agent_b/register_statement.py` 的 `proof_manuscript_required`），下游可以按它把
#: V / B 两处的拒绝并成一类；`reason` 回答"这一档里具体缺什么"，而工具声明
#: （`tools/verify_tools.py` 的 reason 词表）与既有判据读的都是它。收敛成一个词
#: 会把"档"与"细则"折平（下游再也分不出"同一档的两种细则"），也会让已登记的
#: reason 词表变成第二个口径 —— 所以两格都留，但对应关系只在这一张表里写一次：
#: :meth:`AgentV._manuscript_gate` 从它取 `reason`，判据也读它核对两处可对上
#: （改掉本表而两个码仍不同名 ⇒ 判据红，见 `temp/walk-fix-20261105/probe_d7.py`）。
#:
#: 表里那两行就是"档 ↔ 细则"的全部映射（一档一格细则；加第二格细则要在这里登记，
#: 不许在调用点各写一份字符串）::
#:
#:     kind（档）                     reason（细则）
#:     proof_manuscript_required      proof_text_needs_a_manuscript
V_REFUSAL_CODES: dict[str, dict[str, str]] = {
    "proof_manuscript_required": {
        "reason": "proof_text_needs_a_manuscript",
        "means": ("在册命题送审没带手稿（只给了内联正文，或什么都没给）：签块 / "
                  "`## 依赖` / 按号寻址都只在文件上，所以这一档一个字节都不审、不落签"),
    },
}


#: `verify.verify_proof` 会写进返回值的 `kind` 码全集（非空；空串 = 这一趟没有档）。
#:
#: 这是唯一的 kind 词表：`tools/verify_tools.py` 的 `returns` 从它拼出模型可见的
#: 词表（不再手抄一份），`temp/probe_verify_tool_face.py` 用 AST 从本文件的实现里现算
#: 同一个集合，两个方向都对账（实现多一个 / 声明多一个都红）。
#:
#: 扫法（判据见那个探针）：以 `AgentV.verify_proof` 为根、沿 `self.<方法>()` 与模块级
#: 调用求可达闭包，取其中所有 `"kind": <码>` / `out["kind"] = <码>` /
#: `out.update(kind=<码>)` 的字面量（含 `IfExp` 两支；经 `V_REFUSAL_CODES` 的除外）。
#: 2026-11-05 走查 D13：`proof_manuscript_required` 此前没进声明（`:1652-1673`）。
V_VERIFY_PROOF_KINDS: tuple[str, ...] = (
    "bad_manuscript_name",
    "bad_manuscript_path",
    "dependency_section_missing",
    "dependency_section_unreadable",
    "manuscript_has_no_proof_section",
    "manuscript_missing",
    "manuscript_unreadable",
    "numeric_evidence",
    "numeric_evidence_reviewed_not_signed",
    "proof_manuscript_required",
    "proof_manuscript_signed",
    "proof_reviewed_not_signed",
    "proof_text_mismatch",
    "proof_unregistered_rejected",
    "proof_unregistered_signed",
    # 2026-11-28（业主裁定）：签之前的「稿文件匹配闸」—— 号与稿不是同一份
    "statement_manuscript_mismatch",
    # 2026-11-28（fixvidem A1）：同一份正文已有终局判词 ⇒ 复用那一份（零模型调用）
    "reused_verdict",
    # 2026-12-09（probe-resubmit）：同一份正文已有一趟在审 ⇒ 按 sha 单飞，受控拒
    "sha_in_flight",
)

#: `verify.verify_proof` 会写进返回值的 `reason` 码全集（受控拒绝 / 终局读数）。
#:
#: 与 `V_VERIFY_PROOF_KINDS` 同一条纪律：声明与探针都读这一份。三档带冒号细则
#: 的码在 :data:`V_VERIFY_PROOF_SUFFIXED_REASONS` 里说明形状 —— 实现写的是
#: `<code>：<detail>`，声明里不许再把它印成裸码。
#:
#: `already_signed` / `already_judged` 是 `checked=True` 的终局（已签 / 已判过 ⇒ 这一趟
#: 零转）；其余都是 `checked=False` 的没查成码。`judge_not_wired` / `empty_reply` 是模型缝
#: 自己的 problem，经 `_review_pass` 原样透传进 `reason`，所以也在全集里。
V_VERIFY_PROOF_REASONS: tuple[str, ...] = (
    "already_judged",
    "already_signed",
    "bad_manuscript_name",
    "bad_manuscript_path",
    "bad_statement_id",
    "dependency_section_missing",
    "dependency_section_unreadable",
    "empty_reply",
    "internal_inconsistency",
    "judge_not_wired",
    "ledger_row_lost",
    "ledger_unwritable",
    "manuscript_empty",
    "manuscript_has_no_proof_section",
    "manuscript_missing",
    "manuscript_unreadable",
    "missing_material",
    "no_proof_text",
    "proof_text_mismatch",
    "proof_text_needs_a_manuscript",
    "secretary_unjudged",
    # 2026-12-09（069 的①）：稿上已签、而编号台账没有覆盖这一版的行 ⇒ 按号记账
    "sign_claimed",
    "sha_in_flight",
    # 2026-12-09（069 的②）：已签时 `defect_scope=proof|style` 仍落一行撤回归类
    "statement_scope_retracted",
    "statement_id_missing",
    "statement_manuscript_mismatch",
    "statement_scope_fault_unamended",
    "statement_scope_ledger_unreadable",
    "unparsable",
)

#: 实现写 `<code>：<detail>` 的那几个 reason（冒号后是细则，不是码的一部分）。
#:
#: 声明按这张表把它们印成带细则的形状（D14）：`ledger_row_lost` 此前被声明成裸码，
#: 而实现写的是 `ledger_row_lost：<reason>`（`:1311` / `:2548`）。
V_VERIFY_PROOF_SUFFIXED_REASONS: dict[str, str] = {
    "internal_inconsistency": "：<detail>",
    "ledger_row_lost": "：<reason>",
    "secretary_unjudged": "：<detail>",
}
assert set(V_VERIFY_PROOF_SUFFIXED_REASONS) <= set(V_VERIFY_PROOF_REASONS), (
    f"V_VERIFY_PROOF_SUFFIXED_REASONS={sorted(V_VERIFY_PROOF_SUFFIXED_REASONS)} "
    "必须全部在 V_VERIFY_PROOF_REASONS 里 —— 带细则的码也是全集的一部分"
)

#: 未在册那一支的"命题页"占位（2026-11-02，业主：「V 签先放在 F 的手稿里，让 B 录入」）。
#:
#: `verifications.cold_start_prompt` 的 `## 命题（含完整假设）` 那一段在未在册时没有正文：
#: 不给它一句实话，提示词里会印一个「（空）」—— 模型会以为命题是空的，而不是"还没登记"。
#: 这一句同时把"签落在哪"说清楚（手稿），因为那一档的落点确实不是 `verifications/<号>.jsonl`。
UNREGISTERED_STATEMENT_PAGE = (
    "（这一条命题还没在册：命题正文读不到。你只按下面这份证明正文本身重读一遍，"
    "判它作为一份证明站不站得住；这一签会落在它所在的那一份手稿里，"
    "等 B 收录这条命题时随稿读到。）"
)


def _now_iso() -> str:
    """当前时刻（与全仓其它台账同一个写法：`S.now_iso()`）。"""
    return S.now_iso()

#: 工具层那条路要用的模型缝（与 F 的那一对是同一件事，单一来源在 `llmseam`）。
#:
#: 为什么需要它：`verify.verify_proof` 这条工具路径（M 派 `V.verify_proof` 时走的那条）
#: 拿不到 host 的装配上下文 —— 它只从 `verify_tools.register` 得到 store 与工作区根。
#: 不登记缝的话，"模型驱动那一趟"里的 V 会永远报 `judge_not_wired`，而那不是事实。
#: 默认 `None` = 没接线（环境里有 key 也不改变行为，与 `DEFAULT_LLM_LOOPS` 同一条纪律）。
#:
#: 逐角色的默认缝表在 `llmseam`（`set_role_seam` / `role_seam`）—— 那件事只实现一份，
#: 本文件只把角色 `"V"` 绑上去（下面两个下划线助手是纯绑定，没有自己的状态）。
#: 惰性 import 是必须的：`llmseam` 在 import 期会拉起 `agent_prompts` → `capabilities`
#: → 本模块，模块级 import 会成环。
def _v_role_seam() -> Any:
    from ..llmseam import role_seam

    return role_seam("V")


def _v_set_role_seam(llm: Any) -> None:
    from ..llmseam import set_role_seam

    return set_role_seam("V", llm)


#: `default_llm()` / `set_default_llm(llm)`：V 在工具层那条路上的缝。
default_llm = _v_role_seam
set_default_llm = _v_set_role_seam

#: 业主 2026-10-29：「temperature = 1.0（正常对话的数值）」——只给 V 的审阅调用。
#:
#: 为什么 V 用正常对话的温度而别的角色不动：V 的活是"读出这份证明站不站得住"，
#: 那是理解与判断，不是把同一句话复现三遍。而"可复现"这一条已经由连续 3 次
#: （`verifications.SIGN_STREAK_NEED`）＋ 秘书语义判定承担，不再靠把采样钉死。
#: 别的角色与秘书那一档仍是 `modelgw.DEFAULT_TEMPERATURE`（0.2），一个字节都没动。
REVIEW_TEMPERATURE = 1.0

#: 一次 `verify_proof` 最多替 F 连判几次：「动态等于门槛」（业主 2026-10-30 的两次裁定）。
#:
#: 改前这里是导入期定死的常量（`MAX_REVIEW_PASSES = int(VR.SIGN_STREAK_NEED)`），并按"上界
#: 与门槛是两个数"实现：门槛调高时判到上界就停、如实报"次数没到"。业主 2026-10-30 的第二次
#: 裁定逐字否掉了那个终局：「连判里面如果判出一回秘书语义分析认为是
#: 『有毛病』的，则直接打回了，连判终止」。于是上界与门槛是同一个数，而且「每趟现读」：
#: 循环跑满门槛时，clean 那一档必然已经攒够门槛票 ⇒ "要么签、要么打回"逻辑上必然命中
#: （跑完两头都没有 = 内部不一致，见 `verify_proof` 循环之后那一段）。
#:
#: 为什么不在导入期取一次就够：门槛是配置，默认参数/模块常量都是一次快照；快照与现读漂了
#: 之后，"判几次"会按旧门槛走、而"够不够发签"按新门槛判 —— 同一趟调用里两个数。
def review_pass_bound() -> int:
    """这一趟最多判几转 = 门槛现读（`verifications.SIGN_STREAK_NEED`）。

    这个上界就是一次送审内的轮数（2026-11-02 业主定稿：一次调用 = 连判三轮）。
    它不是跨两次送审累计的目标数：每一趟从第 1 轮重新数，台账历史一票都不带进来。
    """
    return int(VR.SIGN_STREAK_NEED)


#: 第 2 次起的提问末尾追加的那一句（"第几次"只加在提问的尾巴上）。
#:
#: 为什么不写进 system 前缀：`llmseam` 的跨 run 前缀缓存按 system 命中，把次数写进
#: 去等于每一趟换一个前缀 —— 三次调用三次 miss，而这一批改动恰好把调用次数乘以三。
#: 写成"追加"还有一个好处：前 `len(prompt)` 个字节三趟逐字相同，判据可以拿它量。
REVIEW_PASS_NOTE = (
    "\n\n（这是同一份证明的第 {n} 次独立重读：只按这一次读到的东西下结论，"
    "不要因为上一次怎么判就跟着判。）")


#: 穷举会审「缺材料」那一档的判据与文案，两支（在册 / 未在册）共用这一处。
#:
#: 判据只有一条：会审自己的读数 `checked=False`（缺材料时
#: `review()` 就这么判，`missing` 里点名缺哪一块；2026-11-16 裁定 ④：
#: 不再有「看不出来」那一档，没查成就是 checked=False）。为什么不是一个新常量：`review()` 是
#: 那一档的唯一产出方，在这里另立一份字面量等于给同一件事造第二个真身。
#:
#: 文案为什么必须共用：两支落的东西不同（在册支进 `verifications/<号>.jsonl` 之前就 return，
#: 未在册支进 `verifications/pending/<sha>.jsonl` 之前就 return），但读的人是同一批
#: （F 要知道补什么、B 要知道这一条没审成）。2026-11-01 的审计现场正是两支各写各的：
#: 在册支有护栏、未在册支没有 ⇒ 缺材料被折成「成立」写进 pending 台账。抄写两份文案迟早
#: 会漂，所以只留这一份。
MISSING_MATERIAL_REASON = "missing_material"


def missing_material_detail(verdict: Mapping[str, Any],
                            missing: list[str]) -> str:
    """「缺材料 ⇒ 没查成」那一句（在册 / 未在册两支逐字同一句）。

    返回空串 = 这一档不是缺材料（判据在调用方那一侧：`verdict_of(reviewed)["checked"]`
    为假）—— 这样调用方只需要判一次，文案不会出现第二份。2026-11-16 裁定 ④ 之后
    会审不再产出「看不出来」那一档：缺材料就是 `checked=False`。
    """
    if verdict.get("checked") is not False:
        return ""
    return (
        f"穷举型证据会审缺材料（{'; '.join(missing) or '没点名'}）⇒ 这一格"
        "没查成：既不判「成立」（缺材料不许判成立）、也不判「有毛病」"
        "（没有找到缺陷，不许按缺陷打回 F），台账里不留行。"
        "补上缺的那几块之后重新送审（会审的七项读数在 exhaustion_review 里）。")


def merge_dependency_audit(verdict: Mapping[str, Any],
                           audit: Mapping[str, Any] | None) -> dict[str, Any]:
    """把依赖面六项审计并进 V 的结论（纯函数；在册 / 未在册两支共用）。

    业主 2026-11-06：「引用未在册命题应该在 V 审阅时就被打回，轮不到 B」。
    这一格是那条口径的接线：`depsection.dependency_review` 逐条给出 error finding，
    这里把它们并进 `parse_verdict` 的同一形态（`verdict` / `defect_step` /
    `findings` / `unresolved_errors`），于是

    - `verdict` 改判「有毛病」⇒ 连判在第一转就停（V 自己的结论不是成立就是终局）；
    - `defect_step` 指到审计点的第一步（机械判据比模型的指针具体，覆盖它；
      模型自己的 findings 一条不丢，仍在清单里）；
    - `unresolved_errors` 重算 ⇒ `row_signable` 不放签（双重保险）。

    审计为空（`ok=True` / 没有 findings）⇒ 结论一个字不动（好稿不许被挡）。

    2026-12-01（概念 / 定义是合法依赖）：合法的定义 / 概念引用不会再让
    `depsection.dependency_review` 产出 finding（它按
    `depsection.dependency_entry_class` 判"在册 ∧ active"），所以这里也不会再把它们
    改判成「有毛病」。这一格本身不另判依赖类 —— 判据只有 `depsection` 那一份。
    """
    out = dict(verdict)
    findings = [dict(f) for f in (out.get("findings") or [])]
    added = [dict(f) for f in ((audit or {}).get("findings") or [])]
    if not added:
        return out
    findings.extend(added)
    out["findings"] = findings
    out["verdict"] = "有毛病"
    out["unresolved_errors"] = sum(
        1 for f in findings if str(f.get("level")) == "error")
    step = (audit or {}).get("defect_step")
    if isinstance(step, int):
        out["defect_step"] = step
    why = str((audit or {}).get("why") or "")
    if why:
        out["why"] = (str(out.get("why") or "") + "；" + why).strip("；")
    return out


def _rejection_stands(standing: Mapping[str, Any], *, fault_kind: str = "") -> bool:
    """这一份正文的台账读数是不是「已经被打回、还没改过字」（业主裁定 3 的准确含义）。

    业主逐字：「一次判有毛病时应该立即打回，不再起转，等下一次提交时重新从 0 转计数」。
    于是「打回」对同一份正文是终局：在 F 把正文改掉（sha 变了）之前，重送同一份
    不构成一次新的送审 —— 否则就是"再掷一次骰子"，而 `R-mk-infinite-94` 的 000034 正是
    这么签上的（v2 判 fault ⇒ 同一份正文重开一趟，v3–v5 三转 clean ⇒ 签块写 连续=3/3）。

    ## 2026-11-09（D3，业主裁定 ③④）：程序性 / 文风那一档不锁 sha

    打回站住的语义是"这份正文被认定有缺陷、改好再来"。程序性 fault 的认定是
    "这份报告没写清"（V 自己说没逐行验证 / 依据落在不归 V 判的面上），不是正文有
    缺陷。对同一份正文锁死，等于用"报告措辞"惩罚"证明"。所以：

    - `fault_kind in ("procedural", "style")` ⇒ 同一 sha 可以再判（新的一趟
      `review_call` 从 0 起算，三转 clean 照发签）；
    - 其余（math / contract / 空 = 旧行 / 不知道）一律照旧锁。这是刻意的 fail-closed：
      只有"改好之后新写下的行、且显式标成 procedural/style"才不锁（D3 §5.3）。

    `fault_kind` 由调用方从台账上那一行读（:func:`_rejection_fault_kind`），且只认
    `fault_kind_of(row)["source"] == "row"` —— 老行（`legacy_*`）与"缺分类的新行"
    都读成空串 ⇒ 继续锁。

    两档都算打回，与 F 侧 `agent_f.vsign.delivery_reading` 同一个谓词（不许两处各判一套）：

    - `rejected`：最近一签的秘书轴是 fault（含"那一趟属于打回之后又起转、已作废"那一档）；
    - `holding` + `secretary_fault`：V 的判词写「成立」、秘书读出了缺陷（老行的形态）。

    其余（`unsigned` / `stale` / `holding` / `signed` / `unreadable`）都不算打回：
    `signed` 另有 `already_signed` 那条短接先走，`unreadable` 是"没查成"。
    """
    state = str(standing.get("state") or "")
    if state == "rejected":
        return fault_kind not in ("procedural", "style")
    return state == "holding" and bool(standing.get("secretary_fault"))


def _rejection_fault_kind(root: str | Path, standing: Mapping[str, Any]) -> str:
    """打回那一行的 `fault_kind`（只认 `source == "row"` 的新行）。

    为什么要从台账再读一次那一行：`verifications.review_standing` 只回编号（它的
    `verification_id` 正是打回那一行），不回类别；而 D3 批 2 明确不碰 `review_standing`
    与 `_hold_runs`（那两处是 D268 批 2 的共享面）。所以"锁不锁 sha"的判据落在本侧：
    按 `review_standing` 给出的定位把那一行读回来，经 `verifications.fault_kind_of` 一处
    分类，再看 `source`。

    - `source == "row"` ⇒ 这一行自己写了类别（新行），返回它；
    - 其余（`legacy_*` / `guard:*` / ""）⇒ 空串：旧行默认不解锁（业主裁定 ⑤）、
      被护栏折回 math 的行也不解锁。

    任何读盘失败都返回空串（= 继续锁）：这是 fail-closed，不是"查过了没问题"。
    """
    if str(standing.get("state") or "") != "rejected":
        return ""
    rel = str(standing.get("ledger") or "")
    vid = str(standing.get("verification_id") or "")
    if not rel or not vid:
        return ""
    try:
        from .. import jsonlfile as _JF

        rows, _bad = _JF.read_jsonl(Path(root) / rel)
    except Exception:  # noqa: BLE001 —— 读不成 ⇒ 继续锁（不是"解锁"）
        return ""
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        if str(row.get("verification_id") or "") != vid:
            continue
        reading = VR.fault_kind_of(row)
        if str(reading.get("source") or "") != "row":
            return ""
        return str(reading.get("kind") or "")
    return ""


def _verdict_has_math_evidence(verdict: Mapping[str, Any]) -> bool:
    """这一转的结论上有没有数学证据：`defect_step` 非空，或任一 `level=error` 的 finding。"""
    if verdict.get("defect_step") is not None:
        return True
    return any(str(one.get("level") or "") == "error"
               for one in (verdict.get("findings") or [])
               if isinstance(one, Mapping))


def _scope_cell(value: Any, *, axis: str) -> str:
    """`defect_scope` 的写行归一（CLAIM-INTEGRITY ②）：只认词表里的三档，且只在 fault 行上有值。

    - `axis != "fault"` ⇒ 空串：clean 行没有"缺陷要改哪一层"这回事（把一条 clean 行带着
      `statement` 落盘，会让重送闸对一条没缺陷的行开门）；
    - 词表外 / 没给 ⇒ 空串（没分类），不是"猜成某一档"：重送闸只认明确写下的 `statement`。
    词表本体只有一处（`v_vocab.DEFECT_SCOPES`）。
    """
    if str(axis or "") != "fault":
        return ""
    scope = str(value or "").strip().lower()
    return scope if scope in VR.DEFECT_SCOPES else ""


def _submission_round_no(root: Any, *, text: Any, manuscript: Any,
                         current_call: str) -> int | None:
    """这一行是同一份稿、同一份正文的第几次送审（只加读数；读不到给 None）。

    计数实现只有 :func:`sign_counting.submission_rounds` 一处：它按（稿相对路径, 正文
    sha）把全部台账行折成"几个 `review_call`"。这一趟的 `review_call` 还没落盘 ⇒
    数出来 +1；同一趟的第 2、3 转（这一行之前已有同 call 的行）已经在 `calls` 里 ⇒
    不再 +1。

    读不到（台账坏行 / 没有 sha）⇒ `None`：不写这一格，也不拿 0 冒充"第一次"。
    """
    from .. import sign_counting as _SC

    got = _SC.submission_rounds(root, manuscript=manuscript,
                                proof_sha256=_PR.proof_sha(str(text or "")))
    if not got.get("checked"):
        return None
    calls = {str(one.get("review_call") or "") for one in (got.get("items") or [])}
    prior = int(got.get("submissions") or 0)
    if current_call and current_call in calls:
        return prior
    return prior + 1


def _write_fault_cell(judgment: Mapping[str, Any],
                      verdict: Mapping[str, Any]) -> dict[str, Any]:
    """写行前把 `fault_kind` / `fault_cause` / `report_gap` / `defect_scope` 归一。

    ## 为什么归一必须在这里（而不是只在秘书那一侧）

    秘书那一问读的是 V 的回复（`secretary.judge_v_reply`）；写行处才拿得到这一转的
    结论（`findings` / `defect_step`）与"这一行到底是不是一条 fault"。两件事只有在这里
    能一起判：

    1. 业主裁定 ① 的落点：`decision=有缺陷要指出` 而 fault 的全部内容只是
       「没记录反例尝试」⇒ 它不是缺陷 ⇒ 这一行改成 `axis="clean"`、`cause="report_gap"`、
       `kind=""`。为什么改轴：`is_a_vote` 只认 clean 轴；不改轴，裁定 ① 想让它算的那一票
       会被静默吞掉（98b 的 4 条正是这一档）。写侧护栏：只有 V 的结论词是「成立」、
       且这一转没有数学证据（没有步号、没有 error finding）时才翻 —— 一条真数学
       缺陷哪怕秘书的措辞像报告缺口，也不许被解锁。
    2. 缺 kind 的新行按 math 收（D3 §5.3）：模型漏答 / 拼错 / 没给类别 ⇒
       `kind="math"`（继续锁 sha）。契约：宁可多锁一条，不许静默解锁一条数学缺陷。
    3. 写侧护栏：`procedural` / `style` 带着数学证据 ⇒ 强制折回 `math`
       （只往更严的方向折；反方向永远不允许）。
    4. 每一行都写：四个键一定在（值可为空串；`defect_scope` 是 CLAIM-INTEGRITY ② 加的那一格，
       由 :func:`_scope_cell` 归一）。键在不在是"新行 / 老行"的唯一分界
       （`verifications.fault_kind_of` 读 `fault_kind` 那三格；`defect_scope` 走
       `v_defect.defect_scope_of`）；没写这一格的行会被当成老行，
       走 `legacy_*` 的保守读法。
    5. `advisory_kind`（2026-12-09，业主口径：措辞建议看 V 秘书的理解，不钉死定性）：
       只属于 clean 那一支 —— "这一轮判没问题，回复里的措辞 / 记号 / 排版建议属于哪
       一类"的读数。它不清轴、不挡签；判 fault 的每一支都把它清空（那一类走
       `fault_kind`），否则同一行会同时说"这是缺陷"和"这只是建议"。

    没判成（`checked=False` / 空轴）也照写四个空键：那一行的"没有类别"是明确写了的，
    不是"老行没有这一格"。`"kind_override"` 是这一格的读数（`report_gap` /
    `default_math` / `guard:carries_math_evidence`），只在被归一时出现。
    """
    out = dict(judgment)
    reason = str(out.get("reason") or "")
    gap = str(out.get("report_gap") or "").strip()
    kind = str(out.get("fault_kind") or "").strip()
    cause = str(out.get("fault_cause") or "").strip()
    axis = str(out.get("axis") or "")
    math_evidence = _verdict_has_math_evidence(verdict)
    if (axis == "fault"
            and str(VR.read_verdict(verdict)) == "成立"
            and not math_evidence
            and kind in ("", "procedural")
            and (cause == "report_gap" or VR.says_only_a_report_gap(reason))):
        out.update(axis="clean", fault_kind="", fault_cause="report_gap",
                   report_gap=(gap or reason),
                   advisory_kind="",
                   kind_override="report_gap", defect_scope="")
        out["basis"] = list(out.get("basis") or []) + [
            "业主 2026-11-09 裁定①：「没记录反例尝试」不是缺陷 ⇒ 这一行按 clean 收、"
            "cause=report_gap（算 clean 的那一票、不锁 sha）"]
        return out
    if axis == "fault":
        if kind not in VR.FAULT_KINDS:
            kind = "math"
            out["kind_override"] = "default_math"
        if kind in ("procedural", "style") and math_evidence:
            kind = "math"
            out["kind_override"] = "guard:carries_math_evidence"
            out["basis"] = list(out.get("basis") or []) + [
                "写侧护栏：这一行被标成程序性/文风，但它带着数学证据"
                "（defect_step 或 error finding）⇒ 强制折回 math（只往更严的方向折）"]
        out.update(fault_kind=kind,
                   fault_cause=("self_declared" if kind == "procedural" else ""),
                   advisory_kind="",
                   report_gap=gap)
        out["defect_scope"] = _scope_cell(out.get("defect_scope"), axis="fault")
        return out
    out.update(fault_kind="", fault_cause=("report_gap" if gap else ""),
               report_gap=gap)
    out["defect_scope"] = _scope_cell(out.get("defect_scope"), axis=str(out.get("axis") or ""))
    return out



def _manuscript_digest(text: str) -> str:
    """被引命题正文的摘要（进提示词的那一份；截断规则沿用 `verifications` 那一套）。"""
    body = str(text or "").strip()
    limit = int(VR.CITATION_DIGEST_CHARS)
    if len(body) <= limit:
        return body
    return body[:limit].rstrip() + f"……（以下截断，全文共 {len(body)} 字）"


def _cited_manuscripts(root: Any, deps_rows: Sequence[Mapping[str, Any]],
                       *, store: Any = None) -> dict[str, dict[str, Any]]:
    """被引命题的手稿（V 只读手稿之后，引用核实的正文与可引资格都从这里来）。

    每条被引 `stmt:<号>` 按两族约定命名在盘上找：`reports/f-proof-<号>.md` 先、
    `reports/b-proof-<号>.md` 后（F 的原稿 / B 的改写稿；谁在盘上用谁）。
    找不到 ⇒ `found=False`（读数里如实写"盘上没有这一条命题的手稿"），不退回台账。

    ## 2026-11-10（业主裁定：稿号与命题号是两个号段）

    改前只按「被引命题号」拼名。而稿名里的号是稿号（F 自己的号段 / B 改写稿的号），
    被引命题的稿叫 `reports/f-proof-<它的稿号>.md` ⇒ 按命题号拼名读成"盘上没有这一条
    的手稿"，引用闸据此判 `inadmissible`，把这一签挡掉（真机形态：引一条已收录的 F
    定理就签不下去）。现在先读被引命题那一行上记的 `manuscript_id`（一个号一格，
    不读别的），按它拼名排在最前；行上没有这一格（老盘）⇒ 仍按命题号那两条旧名找。
    读数里 `row_manuscript_id` 写明这一格读到什么（空串 = 退回按命题号拼名）。

    `store` 只用来读被引行的 `manuscript_id` 这一格；不给 ⇒ 与改前逐字一致
    （只按命题号 / 族拼名）。

    ## 2026-11-20（E7）：多带三格台账读数，好让"没有稿"能分两档

    `in_ledger` / `kind` / `origin`：被引命题在 `statements` 里那一行的三格。
    为什么要它们：`depsection.manuscript_uncitable_finding` 要把"这一条本来就不在
    可引池里"（`kind=concept`：等级链对它短路，名下不会有证明稿）与"该有稿而盘上
    没有"分成两个码 —— 而"是不是概念行"这件事只有台账那一行说得清（V 不猜）。
    读不到台账 / 没给 `store` ⇒ `in_ledger=False`（三格空串），判据退回"读不出来"
    那一档（fail-closed：不许凭没有的读数断言人家是概念行）。

    `signed` = :func:`vsigns.manuscript_sign_standing` 对这份稿现在这一份正文
    判出的 `signed`：可引门槛 `pre_theorem` 的口径就是"有 V 签"，所以这一格同时回答
    "够不够格被引"，不需要读 `statements.bits` 的等级。

    ## 2026-12-01（概念 / 定义是合法依赖）：三格可引资格读数

    `status` / `dependency_class` / `dependency_ok`：台账那一行的 `status`，以及
    :func:`depsection.non_proposition_dependency_ok`（它内部用
    :func:`depsection.dependency_entry_class`，与 F 的洗稿闸 / B 的登记入口 /
    收工门同一个判据）给出的"这一条是不是合法的定义 / 概念依赖"。

    为什么要它们：概念没有等级轴（`derive_grade` 短路成 `not_applicable`），名下
    永远不会有证明稿；拿"盘上没有稿"判 `inadmissible`，模型唯一能过的动作就是删引用。
    概念 / 定义在册且 `active` ⇒ `dependency_ok=True`，引用核按这一格放行；V 侧
    不自己写 "kind in (concept, definition)"（那会是第二份判据）。
    """
    from .. import depsection as _DS
    from .. import evidencebits as _EB
    from .. import statementledger as _SL
    from .. import vsigns as _VS

    wanted: list[str] = []
    for row in deps_rows:
        sid = str(row.get("stmt_id") or "").strip()
        if sid and sid not in wanted:
            wanted.append(sid)
    #: 整趟只读一次 `statements`（`by_id` 的 `rows=` 口子就是为这种快照开的）；读不成 ⇒
    #: `None`，下面逐条退回原读法（那一档的 `checked=False` 读数不变）。
    statement_rows: list[dict] | None = (
        _SL.rows_of(store)[0] if store is not None else None)
    out: dict[str, dict[str, Any]] = {}
    for sid in wanted:
        tried: list[str] = []
        hit: tuple[str, str] | None = None
        #: 被引命题行上记的稿号（读不到 ⇒ 空串，退回按命题号拼名）。
        row_mid = ""
        #: 台账那一行的三格（E7：`kind=concept` ⇒ 它不进可引池，不是"读不出等级"）。
        row_kind = ""
        row_origin = ""
        row_status = ""
        #: 概念 / 定义的可引资格（2026-12-01）：由 `depsection` 的唯一判据现算，
        #: 不在这里写第二套 "kind in …"。`dependency_class` 也留着给提示词印类别。
        dep_class = ""
        dep_ok = False
        in_ledger = False
        if store is not None:
            try:
                got = _SL.by_id(store, stmt_id=sid, rows=statement_rows)
            except Exception:  # noqa: BLE001 —— 读不成按"没有这一格"退回（下面读数照给）
                got = {"checked": False}
            if got.get("checked") and got.get("found"):
                _row = dict(got.get("row") or {})
                in_ledger = True
                row_mid = str(_row.get("manuscript_id") or "").strip()
                row_kind = str(_row.get("kind") or "").strip()
                row_origin = str(_row.get("origin") or "").strip()
                row_status = str(_row.get("status") or "").strip()
                _dep = _DS.non_proposition_dependency_ok(sid, index={sid: _row})
                dep_class = str(_dep.get("dep_class") or "")
                dep_ok = bool(_dep.get("ok"))
        # 2026-11-09（T2 收编）：拼名只走 `manuscriptfamily.relpath`（设计 3.2 第 11 处）。
        # 2026-11-10：行上稿号的 f/b 两族排在最前（稿号只说"哪一份"，不说"哪一族"）。
        cands: list[str] = []
        if row_mid:
            for _family in ("f-proof", "b-proof"):
                _rel = _MFAM.relpath(_family, row_mid)
                if _rel and _rel not in cands:
                    cands.append(_rel)
        for _family in ("f-proof", "b-proof"):
            _rel = _MFAM.relpath(_family, sid)
            if _rel and _rel not in cands:
                cands.append(_rel)
        for rel in cands:
            tried.append(rel)
            try:
                text = (Path(root) / rel).read_text(encoding="utf-8")
            except OSError:
                continue
            hit = (rel, text)
            break
        if hit is None:
            out[sid] = {
                "found": False, "manuscript": "", "statement_full": "",
                "statement_digest": "", "signed": False, "grade": "",
                "evidence_kind": "", "tried": tried,
                "row_manuscript_id": row_mid,
                "in_ledger": in_ledger, "kind": row_kind, "origin": row_origin,
                "status": row_status,
                "dependency_class": dep_class, "dependency_ok": dep_ok,
                "why": ("盘上没有这一条命题的手稿（找过 "
                        + " / ".join(f"`{one}`" for one in tried) + "）"),
            }
            continue
        rel, text = hit
        full = _DS.statement_body(text)
        #: 2026-11-09（D4）：被引稿的 `## 证明` 三态。缺节 ⇒ 正文是空串、这一份稿
        #: 不可能有盖住它的签（sha 对不上）；这里不拿 `## 依赖` / 全文顶替。
        proof_reading = _DS.proof_body_reading(text)
        block = _VS.manuscript_sign_standing(
            text, proof_sha=_PR.proof_sha(
                str(proof_reading.get("body") or "").strip("\n")),
            manuscript_path=rel, root=root)
        signed = str(block.get("state") or "") == "signed"
        out[sid] = {
            "found": True, "manuscript": rel, "statement_full": full,
            "statement_digest": _manuscript_digest(full),
            "signed": signed,
            "grade": ("pre_theorem" if signed else ""),
            "evidence_kind": (_EB.kind_from_grade("pre_theorem") if signed else ""),
            "proof_body_state": str(proof_reading.get("state") or ""),
            "row_manuscript_id": row_mid,
            "in_ledger": in_ledger, "kind": row_kind, "origin": row_origin,
            "status": row_status,
            "dependency_class": dep_class, "dependency_ok": dep_ok,
            "why": str(block.get("why") or ""), "tried": tried,
        }
    return out


def _citation_material(*, rel: str, deps: Mapping[str, Any],
                       cited: Mapping[str, Mapping[str, Any]],
                       proof_no: int = 1) -> tuple[list[dict[str, Any]], str]:
    """V 的引用核实材料：手稿 `## 依赖` 三列表 + 每条被引命题手稿的正文 / 签。

    与改前的键集合相同（`stmt_id` / `paths` / `path_groups` / `dep_ids` /
    `statement_full` / `statement_digest` / `statement_missing` / `statement_label` /
    `evidence_kind` / `admissible` / `grade`），只多两格读数
    `manuscript` / `manuscript_missing`。判据本体仍在 `verifications.reconcile_citation_checks`
    与 `citation_gate`，这里只换材料来源。

    2026-12-01（概念 / 定义是合法依赖）：再多三格 `dependency_class` / `dependency_ok` /
    `statement_status`。`admissible` 从"有 V 签"扩成"有 V 签 或 是合法的定义 / 概念
    依赖"—— 后者没有等级轴、永远不会有稿，`grade` 恒为空，不能拿命题门槛去判它。
    这两个布尔来自 `_cited_manuscripts` 里 `depsection` 的唯一判据，本函数不另判。

    三态：`statement_missing` 明确保持 `False` —— V 读不到台账，"不在册"是它没查过的话；
    读不到被引手稿由 `manuscript_missing=True` + `admissible=False` 表达（机械改判
    `inadmissible`，挡住这一签），不冒充"没有引用"。
    """
    grouped: dict[str, dict[str, Any]] = {}
    for row in (deps.get("rows") or []):
        sid = str(row.get("stmt_id") or "").strip()
        if not sid:
            continue
        info = dict(cited.get(sid) or {})
        item = grouped.setdefault(sid, {
            "stmt_id": sid, "paths": [], "path_groups": [],
            "dep_ids": [],
            "statement_full": str(info.get("statement_full") or ""),
            # 读不到稿时给一句实话：不许让提示词把它读成"被引命题的正文是空的"。
            # 概念 / 定义没有证明稿是结构（它们没有等级轴），不是"缺材料"：这一句
            # 必须与"合法依赖"同口径，否则 V 会照着"盘上找不到手稿"去判 inadmissible。
            "statement_digest": (
                (f"（这是 `{str(info.get('dependency_class') or '定义 / 概念')}` 类依赖："
                 "概念 / 定义与命题同级、没有等级轴；按「在册 ∧ active」核 —— "
                 "名下没有证明稿是结构，不是缺材料）")
                if bool(info.get("dependency_ok")) else
                ("（V 只读手稿：盘上找不到这一条命题的手稿，读不到它的正文与签）"
                 if not bool(info.get("found"))
                 else str(info.get("statement_digest") or ""))),
            "statement_missing": False, "statement_label": "",
            "evidence_kind": str(info.get("evidence_kind") or ""),
            #: 概念 / 定义是合法依赖（2026-12-01）：这一格由
            #: `depsection.non_proposition_dependency_ok` 现算（`_cited_manuscripts`
            #: 的 `dependency_ok`），不在 V 侧另写一套 kind 判据。
            "admissible": bool(info.get("signed")) or bool(info.get("dependency_ok")),
            "grade": str(info.get("grade") or ""),
            #: 依赖类（concept / definition / proposition / 空 = 判不了）；
            #: 提示词按它印"合法依赖、不按等级门槛"，引用核按它解释 inadmissible。
            "dependency_class": str(info.get("dependency_class") or ""),
            "dependency_ok": bool(info.get("dependency_ok")),
            "statement_status": str(info.get("status") or ""),
            #: 被引命题的手稿（V 读到的正文 / 签都在这一份上）；空串 = 盘上没有。
            "manuscript": str(info.get("manuscript") or ""),
            "manuscript_missing": not bool(info.get("found")),
        })
        line = int(row.get("line") or 0)
        group = int(row.get("path_group") or 1)
        locator = f"{rel}#L{line}" if rel and line else (rel or "手稿依赖段")
        item["paths"].append({
            "dep_id": locator,
            "used_by": f"stmt:{sid}#p{int(proof_no or 1)}",
            "path_group": group,
            "note": str(row.get("quote") or ""),
            "note_source": "## 依赖·引用",
            "status": "", "label": "",
            "quote": str(row.get("quote") or ""),
        })
        if group not in item["path_groups"]:
            item["path_groups"].append(group)
        item["dep_ids"].append(locator)
    out = list(grouped.values())
    for item in out:
        item["path_groups"] = sorted(item["path_groups"])
    out.sort(key=lambda it: (it["stmt_id"], it["path_groups"]))
    return out, ""


def _manuscript_facts(rel: str, raw: str, deps: Mapping[str, Any],
                      block: Mapping[str, Any] | None = None) -> str:
    """给 V 提示词的「只读读数」（2026-11-08：只剩手稿事实，不读命题台账）。

    I12 要求"对象 + 只读读数"；对象是一份手稿，所以读数也只说这份稿：
    哪些节读到了、依赖面几行、签块是什么状态。命题的 `kind` / `status` /
    `evidence_kind` 是 B 的登记口径（等级也是 B 现算的），V 判"这份证明对不对"
    不需要它们。
    """
    from .. import depsection as _DS

    lines: list[str] = []
    rel_text = str(rel or "").strip()
    lines.append(f"- 手稿：`{rel_text}`" if rel_text else "- 手稿：（这一趟没有给 proof_manuscript）")
    statement = _DS.statement_body(raw) if raw else ""
    lines.append("- `## 命题`：" + (f"读到（{len(statement)} 字）" if statement
                                   else "没读到（这一份稿没有命题页）"))
    body = _DS.proof_body_reading(raw) if raw else {
        "state": _DS.PROOF_ABSENT, "body": "", "chars": 0}
    #: 2026-11-09（D4）：读数是三态的一句话 —— "没有这一节"不许印成"0 字"（那会被读成
    #: "证明是空的"，而空证明与缺节在 V 的判据里是两件事）。
    if str(body.get("state") or "") == _DS.PROOF_PRESENT:
        lines.append(f"- `## 证明`：读到（{int(body.get('chars') or 0)} 字）")
    elif raw:
        lines.append("- `## 证明`：没有这一节（不拿 `## 依赖` 或整份全文顶替）")
    else:
        lines.append("- `## 证明`：这一趟没有给稿，读不到")
    rows = list(deps.get("rows") or [])
    groups = sorted({int(r.get("path_group") or 1) for r in rows})
    lines.append(f"- `## 依赖`：{len(rows)} 行"
                 + (f"（路径组 {'、'.join(str(g) for g in groups)}）" if groups else ""))
    sign = dict(block or {})
    state = str(sign.get("state") or "")
    if not sign:
        lines.append("- 签块：（这一趟没有读签块）")
    elif state == "signed":
        lines.append(f"- 签块：已签（正文 sha {str(sign.get('proof_sha256') or '')[:12]}…，"
                     f"连续 {sign.get('streak')}/{sign.get('need')}）")
    else:
        lines.append(f"- 签块：{state or 'unsigned'}（{sign.get('why') or '未签'}）")
    return "\n".join(lines)


def _ledger_row_for_sha(root: Any, statement_id: str, sha: str) -> dict[str, Any]:
    """V 自己台账里盖住这一份正文 sha 的最近一行（读不到 / 没有 ⇒ 空 dict）。

    2026-11-08：V 不再读命题行，但"这一份稿已经签过"的短接仍要把那一签当初读到的
    引用结论 / findings 回放出来（返回值不许比真身更空）。来源只能是 V 自己的台账
    （`verifications/<号>.jsonl`），按正文 sha 认，不按命题行的第 3 位认。

    这一口经 `list_verifications` 读，所以已认领给这条命题的 pending 行也在里面
    （合并视图）：它答的是"那一签当初读到了什么"，而读它的人要回放裁决。

    它答不了"这一版正文有没有编号台账行"——那一问走
    `VR.numbered_ledger_row_for_sha`（只读顶层那一份，不并 pending）。两者不可互换：
    2026-12-10 之前 `verify_proof` 的"按号记账"分支拿这一口当那一问的判据，
    于是"pending 已认领、编号台账一行没有"被读成"已有覆盖行"，补写被跳过。
    """
    sid = str(statement_id or "").strip()
    if not sid or not str(sha or "").strip():
        return {}
    try:
        rows, _bad = VR.list_verifications(root, statement_id=sid, limit=None)
    except (OSError, VR.VerificationError):
        return {}
    hit = [r for r in rows if str(r.get("proof_sha256") or "") == str(sha)]
    return dict(hit[-1]) if hit else {}


def claimed_sign_tickets(root: Any, *, sha: str, passes: Sequence[Mapping[str, Any]],
                         need: int) -> list[dict[str, Any]]:
    """从 pending 那一叠里挑出这一签的每一票（1..need，同一趟 `review_call`）。

    ## 为什么票数要按"那一签自己的 passes"数

    编号台账的读者口径是"这一版在编号台账里有几票"（`review_standing` 的
    `_hold_runs` / `sign_counting.count_ledger_file`）。只记一行、轮号写 3 ⇒ 同一趟缺
    1/2 轮，`count_rows` 判 `missing_pass`、连续数只有 1/3 ⇒ 一份真签在编号台账上读成
    `holding`。所以按那一签自己的 passes 逐票各记一行，轮号 / `review_call` 原样带过来。

    ## 记哪几票（签文件是唯一凭据）

    `out/vsigns/<sha>.json` 的 `passes` 就是签发那一刻数的几张真票（按 id 回 pending
    台账取整行）；签文件不在盘上时退回 pending 那一叠的原始行。两路都要求同一份 sha、
    行自己签得住（`row_signable`）、轮号恰好 1..need —— 票不齐 ⇒ 空列表，
    不凭稿上那一行字造 3/3。

    ## 为什么它是模块级函数

    两个调用方要的是同一个判定，不是一个方法的两份实现：V 的"按号记账"那一支
    （`AgentV._write_claimed_sign_rows`）与修复口
    （`claimledgerrepair.repair_claimed_sign`，处理"已认领但编号台账无覆盖行"的半状态）。
    修复口要在 dry-run 里报"会记几票"，用的就是这一口 —— 不是另写一套数法。
    """
    from .. import vsigns as _VS

    sha = str(sha or "").strip().lower()
    rows_in = [dict(r) for r in (passes or ()) if isinstance(r, Mapping)]
    by_vid = {str(r.get("verification_id") or ""): r for r in rows_in}
    sign_doc: dict[str, Any] = {}
    try:
        _read = dict(_VS.sign_of(root, sha))
        if _read.get("found") and not _read.get("withdrawn"):
            sign_doc = dict(_read.get("sign") or {})
    except Exception:  # noqa: BLE001 —— 签文件读不出来：退回 pending 那一叠
        sign_doc = {}
    tickets = [t for t in (sign_doc.get("passes") or ()) if isinstance(t, Mapping)]
    picked: list[dict[str, Any]] = []
    if tickets:
        for t in tickets:
            one = by_vid.get(str(t.get("verification_id") or ""))
            if one is not None:
                picked.append(one)
    else:
        picked = list(rows_in)
    picked = [r for r in picked
              if str(r.get("proof_sha256") or "").strip().lower() == sha
              and bool(VR.row_signable(r))
              and int(r.get("review_pass") or 0) >= 1]
    picked.sort(key=lambda r: int(r.get("review_pass") or 0))
    if ([int(r.get("review_pass") or 0) for r in picked[:need]]
            != list(range(1, need + 1))):
        return []
    picked = picked[:need]
    calls = {str(r.get("review_call") or "") for r in picked}
    if len(calls) != 1 or "" in calls:
        # 几票不是同一趟送审（或没有 review_call）：拼不成一张 3/3 的签。
        return []
    return picked


def write_claimed_sign_rows(root: Any, store: Any, actor: str, *,
                            sid: str, no: int, text: str, manuscript: str,
                            sha: str, block: Mapping[str, Any], defect_scope: str,
                            stack: Mapping[str, Any], ledger: str) -> dict[str, Any]:
    """把那一签的每一票按号记进编号台账（"按号记账"的写半，V 与修复口共用的唯一一处）。

    ## 它不是一次重判

    这几行的 `secretary_judge.axis` 是 clean、`decision` 是 `claim_pending_sign`、
    `review_scope` 是 `claimed_pending`：记的是"那一签当年判成立、现在把它归属到这条
    命题"，没有问模型、没有改签块（`refresh_sign_block=False`）、没有翻任何位
    （`flip=False`，位由 B 收录时按正文 sha 认领）。

    ## 原子性

    这几行要么都落、要么都不落：写前记下台账字节，中途任何一行没落地就恢复原样。
    返回 `{rows, verification_id, verdict}` / `{skipped: True}` / `{failed: {...}}`。

    ## 为什么它是模块级函数

    V 的 `verify_proof`（稿上已签、编号台账没有覆盖行那一档）与
    `repair --fix-claimed-sign`（同一个半状态的离线修复口）必须走同一条写路：
    两个写口各写一遍"按号记账"，就会有两套票数口径与两套原子性做法。
    """
    sha = str(sha or "").strip().lower()
    need = int(block.get("need") or VR.SIGN_STREAK_NEED)
    picked = claimed_sign_tickets(root, sha=sha,
                                  passes=stack.get("passes") or (), need=need)
    if not picked:
        return {"skipped": True}
    ledger_path = VR.verification_ledger_path(root, sid)
    before = ledger_path.read_bytes() if ledger_path.is_file() else None
    written: list[dict[str, Any]] = []
    try:
        for one in picked:
            one_verdict = str(VR.read_verdict(one) or block.get("verdict") or "成立")
            row = dict(VR.record_verification(
                root, statement_id=sid, proof_text=text,
                verdict={
                    "verdict": one_verdict,
                    "defect_step": one.get("defect_step"),
                    "why": ("这一版在稿上已经签过（连续 "
                            f"{int(block.get('streak') or 0)}/"
                            f"{int(block.get('need') or 0)}，正文 sha {sha[:12]}…）；"
                            "本行是按号记账的第 "
                            f"{int(one.get('review_pass') or 0)}/{need} 票：把那一签"
                            f"归属到本条命题（凭据 {ledger or '无'}），"
                            "不是这一趟新判的"),
                    "findings": list(one.get("findings") or []),
                    "citation_checks": list(one.get("citation_checks") or []),
                },
                verifier=actor, store=store, proof_no=no,
                object_sha256=str(one.get("object_sha256") or ""),
                object_path=str(one.get("object_path") or ""),
                manuscript=str(manuscript or ""),
                secretary_judge={
                    "checked": True, "axis": "clean",
                    "decision": "claim_pending_sign",
                    "reason": ("按号认领：稿上那一签的同一趟、同一轮号（pending "
                               "台账 + 签文件）归属到本条命题；不是这一趟的新判定"),
                    "defect_scope": defect_scope, "fault_kind": "",
                    "fault_cause": "", "report_gap": "",
                },
                review_pass=one.get("review_pass"),
                review_call=str(one.get("review_call") or ""),
                review_scope="claimed_pending",
                flip=False,
                refresh_sign_block=False))
            vid_one = str(row.get("verification_id") or "")
            if row.get("checked") is False or not vid_one:
                raise RuntimeError(
                    f"编号台账那一行没落地（{str(row.get('reason') or '没有理由')}）")
            written.append(row)
    except Exception as exc:  # noqa: BLE001 —— 这几行要么都在、要么都不在
        try:
            if before is None:
                ledger_path.unlink(missing_ok=True)
            else:
                ledger_path.write_bytes(before)
        except OSError:
            pass  # 恢复失败不改"没查成"的结论（下一次照样会重试）
        return {"failed": {
            "checked": False, "kind": "", "reason": "ledger_unwritable",
            "detail": (f"编号台账写不进去（{type(exc).__name__}: {exc}）⇒ "
                       "这一签按号记账没查成（几行一起写，失败已恢复原样；"
                       "pending 行已按号认领，重试即可）"),
        }}
    return {"rows": written,
            "verification_id": str(written[-1].get("verification_id") or ""),
            "verdict": str(VR.read_verdict(written[-1]) or "")}


def _retracting_scope(value: Any) -> str:
    """这一次送审自带的 `defect_scope` 里哪几档算「撤回命题层归类」（空串 = 不算）。

    判据本体只有一处：`v_defect.RETRACTING_SCOPES`（`proof` / `style`；`statement`
    不在里面 —— 它说的正是闸要挡的那一侧）。这里只做大小写 / 空白归一，不另立词表。
    """
    from .. import v_defect as _VD

    scope = str(value or "").strip().lower()
    return scope if scope in _VD.RETRACTING_SCOPES else ""


def _manuscript_bytes_sha(root: Any, rel: str) -> str:
    """那一份稿的字节 sha256（`rel` 读不出来 ⇒ 空串，不抛）。

    2026-11-17（业主：「是系统计数落签」）：pending 台账的行上要记"被审的是哪一份稿"
    的字节 sha（`object_sha256`）。为什么不是 `## 证明` 正文的 sha：正文那一格已经是
    `proof_sha256`；`object_sha256` 回答的是"盘上那一份文件"，签文件 / B 认领按它找。
    改前散文支调用点只给 `object_path`、不给这个 sha ⇒ 三行全空、文件名退成正文 sha。
    """
    text = str(rel or "").strip().replace("\\", "/")
    if not text:
        return ""
    try:
        data = (Path(str(root or "")) / text).read_bytes()
    except OSError:
        return ""
    return hashlib.sha256(data).hexdigest()


def _pending_ledger_ref(row: Mapping[str, Any]) -> str:
    """pending 台账行 ⇒ 锚点 `verifications/pending/<key>.jsonl#<verification_id>`。

    为什么单独一格（2026-11-05 晚）：没号先签那一档的"背书"就是这一串，签文件、签块、
    返回值三处都要指向同一行 —— 三处各拼一次，拼法迟早分家（文件名取哪一把 sha、
    `u-` 前缀带不带）。全仓只在这里拼。

    2026-11-28：文件名键改由 `verifications.pending_ledger_key` 一处给（新盘 = 正文 sha，
    老盘 = 载体 sha）—— 这一格不再自己决定"谁在前"。
    """
    key = VR.pending_ledger_key(row)
    vid = str(row.get("verification_id") or "").strip()
    if not key or not vid:
        return ""
    return f"{VR.VERIFICATIONS_DIR}/{VR.PENDING_DIR_NAME}/{key}.jsonl#{vid}"


def _passes_with_tickets(passes: list[dict[str, Any]],
                         rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """把每一转的读数与它刚落下的那一行 pending 台账并成一张真票。

    没号先签那一档的三票必须是 `verification_id` / `at` / `proof_sha256` 三格齐全
    （业主 2026-11-05 晚：「三票有空/不齐 ⇒ 拒」）。改前这一档的 `passes` 只有
    `pass` / `verdict` / `unresolved_errors` 三格，三格全空的占位一样的形状 ——
    `vsigns.sign_object_gate` 的 `passes_incomplete` 因此永远会拒它。
    这里按同一趟的第 i 转配第 i 行（`pending_rows` 的追加序 = 转序）。
    """
    out: list[dict[str, Any]] = []
    for i, one in enumerate(passes):
        ticket = dict(one)
        row = dict(rows[i]) if i < len(rows) and isinstance(rows[i], Mapping) else {}
        ticket["verification_id"] = str(row.get("verification_id") or "")
        ticket["at"] = str(row.get("at") or "")
        ticket["proof_sha256"] = str(row.get("proof_sha256") or "")
        # 2026-11-17（系统计数）：票上带这一轮自己的身份 —— 签文件据此能回答"这三票
        # 是不是同一趟、第几轮、签的是哪一份稿的字节"（改前三格都不存在，签文件只能
        # 回台账旁证）。
        ticket["review_call"] = str(row.get("review_call") or "")
        ticket["review_pass"] = row.get("review_pass")
        ticket["object_sha256"] = str(row.get("object_sha256") or "")
        ticket["object_path"] = str(row.get("object_path") or "")
        out.append(ticket)
    return out


def _unregistered_secretary_judge(got: Mapping[str, Any]) -> dict[str, Any]:
    """未在册那一支的轴读数：原样带到返回值顶层（与在册支同形）。

    为什么要有这一格（2026-11-06）：这一支的 `checked` / `axis` / `source` /
    `defect_step` / `reason` 此前只躺在 `review_passes` 与 pending 台账行上，调用方
    从返回值顶层拿不到"轴是什么、谁判的" —— 业主的规矩是「读数不许丢」。在册那一支
    的顶层早就有 `secretary_judge`（`verify_proof` 的初值里也有，键无条件存在）；
    这一格让两支同形，而不是让未在册那支的读者自己去翻明细。

    源只有一处：`_review_unregistered_prose` / `_review_unregistered_exhaustion`
    返回的 `secretary_judge`（它们与写进 pending 台账行的是同一份判定）。
    `passes` 那一支只是兜底：某条"没查成"的早退路径没有 judgment 时，至少把最后一转
    的轴与步号读出来；两者都没有 ⇒ 空字典（"这一趟没有轴可报"，不是 clean）。
    """
    judge = dict(got.get("secretary_judge") or {})
    if judge:
        return judge
    passes = [p for p in (got.get("passes") or []) if isinstance(p, Mapping)]
    last = dict(passes[-1]) if passes else {}
    if not last:
        return {}
    axis = str(last.get("axis") or "")
    return {
        "checked": bool(axis),
        "axis": axis,
        "decision": str(last.get("verdict") or ""),
        "reason": str(last.get("reason") or ""),
        "source": str(last.get("source") or ""),
        "defect_step": last.get("defect_step"),
    }


def _unregistered_writeback(block_write: Mapping[str, Any], *,
                            sign_issued: bool = False) -> dict[str, Any]:
    """未在册那一支的 `review_write`（与在册那一支同名同义：签落在稿上没有）。

    ## 为什么要有这一格（2026-11-10，读数与事实不符）

    未在册路径（F 的稿还没有命题号）三转干净之后，签块确实由收方秘书落回了稿
    （`vsigns.land` → `write_manuscript_sign`，块在 `## 证明` 之前那一行）；可
    `verify_proof` 的 `review_write` 一直是 `{}` —— 在册那一支早就有
    `manuscript_signed` 这一格，未在册这一支没有。读的人只能去读 `detail` 里的散文，
    或者在送审之前读了一眼手稿，读到"没有块"就以为没落。

    这一格把同一件事写成与在册那一支同形的三格：
    `manuscript_signed`（稿上有没有那一行块）/ `manuscript_write`（落点、行号、为什么）/
    `sign_issued`（签文件颁发了没有）。`written` 恒 False 是诚实的：没有命题行被这一趟
    翻（第 3 位由 B 收录时认领）。

    没落成时 `reason` 必须说得出"为什么"（没有收方秘书 / 没有载体 / 正文不符…），
    不许静默 —— 这就是「要么稿上有块、要么 issuance 读数里有一句说明」的落点。
    """
    mw = dict(block_write or {})
    signed = bool(mw.get("written") or mw.get("idempotent"))
    out: dict[str, Any] = {
        "manuscript_signed": signed,
        "manuscript_write": mw,
        "sign_issued": bool(sign_issued),
        "written": False,
        "filed": "not_read_by_v",
        "already_signed": False,
        "reason": "",
    }
    if signed:
        out["reason"] = (f"签块在 `{mw.get('path') or '（那一份稿）'}` 第 "
                         f"{int(mw.get('line') or 0)} 行（未在册那一档：块上命题号="
                         "未在册、手稿号=这一份稿的稿号）")
    else:
        out["reason"] = str(mw.get("why") or "签没有落成（没有收方秘书 / 没有手稿落点 / "
                                             "正文不是被签的那一份）")
    return out


def fail_closed_sign_issuance(*, statement_id: str = "",
                              reason: str = "") -> dict[str, Any]:
    """`verify_proof` 初值里 `sign_issuance` 那一格的 fail-closed 形状（键无条件存在）。

    ## 为什么要有它（2026-11-08，业主让核的那条）

    改前初值是 `{}`：`verify_proof` 的每一条早退路径（`bad_statement_id` /
    `bad_statement_id` / 手稿闸 / 未在册那几条闸…）都直接 `return out`，于是返回值里
    `sign_issuance` 是空字典 —— 而工具声明（`tools/verify_tools.py` 的 `returns=`）
    写着这一格的键无条件存在。按 `sign_issuance["checked"]` 读的调用方（V 自检就是
    这么读的：`clean["sign_issuance"]["checked"]`）当场 `KeyError`。

    修法只给初值一套完整的 fail-closed 键，不改声明那句话：键集合取两处实现的
    并集（`Secretary.decide_sign_issuance` 的初值 + `_terminal_issuance` 的返回），
    值全是"没走到签发"：`checked=False` / `issue=False` / `issued=False`，`reason`
    说清这是早退，不是"不签发"那一档。

    2026-11-11：`proof_no` 在 V 签侧退役 ⇒ 这一格的键集也不再带它（顶层读数同样不产出）。

    三态纪律：`checked=False` 不是"可以签"，也不是"判过、不签发" —— 它是"这一趟
    没走到签发那一步"。任何一条真路径仍会整格覆盖它（`out["sign_issuance"] = ...`），
    所以这里只影响早退。
    """
    return {
        "checked": False, "issue": False, "issued": False, "landed": False,
        "decision": "",
        "writeback": {}, "streak": 0, "need": int(VR.SIGN_STREAK_NEED),
        "streak_ok": False, "projected": 0, "same_sha": False, "state": "",
        "reason": (str(reason or "")
                   or "这一趟没走到签发那一步（早退）⇒ 没有发签：`checked=False` "
                      "不是「可以签」，也不是「不签发」这一档"),
        "within_call": None, "review_call": "", "ledger_streak": 0,
        "basis": [], "reading": {}, "cost": {}, "material": {},
        "statement_id": str(statement_id or ""),
    }


def fail_closed_manuscript_identity(*, statement_id: str = "",
                                    manuscript_id: str = "") -> dict[str, Any]:
    """`verify_proof` 初值里 `manuscript_identity` 那一格的 fail-closed 形状（键无条件存在）。

    ## 为什么要有它（2026-11-11，与 `fail_closed_sign_issuance` 同一条纪律）

    这一格是 2026-11-10 稿号口径新增的读数（「这一份稿是不是这一条命题的稿」），
    但它改前只在"载体在手"那一支里赋值 ⇒ 早退路径（`bad_statement_id` /
    `bad_statement_id` / 手稿闸 / 未在册那几支 / 没给稿）的返回值里根本没有这一格。
    于是工具声明（`tools/verify_tools.py` 的 `returns=`）只能二选一：要么不写它
    （模型不知道这一格存在 —— `test_verify_proof_declares_every_key_of_its_success_branch`
    与 `test_c_tool_entry_reports_keys_its_declaration_does_not_promise` 会红），
    要么写了它而"声明 ⊆ 实跑"在早退那一支假红。根因是键集合按分支不同，
    不是声明落后。

    修法与 `sign_issuance` 那一格逐字同形：键在初值里就存在，早退给一套"没读稿"的
    空值（`checked=False` / 空串 / `found=None`）；任何一条真路径仍会整格覆盖它
    （`out["manuscript_identity"] = dict(_ms.get("identity") or {})`），所以这里只影响早退。

    形状与 :meth:`AgentV._registered_manuscript_body` 里那个初值逐键相同 —— 两处都走
    本函数，免得同一个格子在两个地方各写一遍（`manuscript_id` 只有那个方法知道，
    由参数递进来）。
    """
    return {
        "checked": False, "statement_id": str(statement_id or ""),
        "manuscript_id": str(manuscript_id or ""),
        "row_manuscript_id": "", "matched_by": "", "fallback": False,
        "row_checked": False, "found": None, "problem": "",
        # 逐路径记录（`manuscriptpaths.path_reading`）的读数：2026-11-12 起它是
        # 「这一份稿是不是这条命题的稿」的第一来源，行上那一格是退路。
        "path_checked": False, "path_count": 0, "path_group": 0,
        "path_problem": "", "why": "",
    }


def _manuscript_path_membership(*, store: Any, root: Any, statement_id: str,
                                manuscript_id: str,
                                manuscript: str) -> dict[str, Any]:
    """这一份稿在不在某条「逐路径记录」上（只读 `manuscriptpaths.path_reading`）。

    2026-11-12（F1）：命题行上的 `manuscript_id` 只有一格，B 收录第 2 条路径时会
    覆写它 ⇒ 单看那一格，第 1 条路径在收录第 2 条之后永远判「不是这一条的稿」。
    逐路径的权威记录在 `manuscriptpaths`：每条路径有自己的 `path_group` 与
    `manuscript`（`verifications` 同号签行 / 命题行证明清单 join 出来的）。

    返回 `{checked, on_path, count, path_group, manuscript, problem, why}`：
    - `checked=False` ⇒ 逐路径记录没读成（不是「不在任何路径上」）；
    - `checked=True, on_path=False` ⇒ 查过了、这一份不在任何路径上；
    - `checked=True, on_path=True` ⇒ 这一份在某条路径上（`path_group` 是第几条）。

    ## 2026-12-09：有任何读数问题就先 fail-closed

    改前只在"找不到这一份"时才看 `path_reading.problems`；若同一批里另一条路径
    读得出来、而这一份恰好在它上面，就照样 `on_path=True` —— 一条坏掉的逐路径记录
    被另一条可读路径救活了。那正是 triage-38 #19 的现场：`statements.manuscripts`
    写成读不懂的形状，签前文件匹配闸一被摘掉，这一格又拿从签行拼出来的路径放行，
    `bad_manuscript_name` 永远走不到。现在先看 `problems`：只要逐路径记录里有任何
    一条读不出来，这一格就是"没查成"（`checked=False` + `problem`），不拿找到的
    那一条当"查过了"。
    """
    out: dict[str, Any] = {"checked": False, "on_path": False, "count": 0,
                           "path_group": 0, "manuscript": "", "problem": "",
                           "why": ""}
    try:
        from .. import manuscriptpaths as _MP

        got = _MP.path_reading(store, root, statement_id=statement_id)
    except Exception as exc:  # noqa: BLE001 —— 读不成要如实说，不许折成「不在」
        out["problem"] = f"读不出来（{type(exc).__name__}: {exc}）"
        return out
    out["count"] = int(got.get("count") or 0)
    if not got.get("checked"):
        out["problem"] = str(got.get("why") or "没有读数")
        return out
    problems = [str(x) for x in (got.get("problems") or ()) if str(x).strip()]
    if problems:
        out.update(checked=False,
                   problem=("只读出一部分：" + "；".join(problems)))
        return out
    out["checked"] = True
    want_mid = str(manuscript_id or "").strip()
    want_rel = str(manuscript or "").strip().replace("\\", "/")
    for one in got.get("paths") or ():
        one = dict(one or {})
        rel = str(one.get("manuscript") or "").strip().replace("\\", "/")
        mid = str(one.get("manuscript_id") or "").strip()
        if (want_mid and mid == want_mid) or (want_rel and rel == want_rel):
            group = int(one.get("path_group") or 0)
            out.update(on_path=True, path_group=group, manuscript=rel,
                       why=(f"稿号 {want_mid or '?'} 在第 {group} 条逐路径记录上"
                            + (f"（`{rel}`）" if rel else "")))
            return out
    out["why"] = (f"这条命题有 {out['count']} 条逐路径记录，这一份"
                  f"（{want_mid or want_rel or '没有稿号'}）不在其中")
    return out


def _decide_registered_manuscript_identity(*, statement_id: str,
                                           manuscript_id: str, manuscript: str,
                                           owner: Mapping[str, Any],
                                           paths: Mapping[str, Any]) -> dict[str, Any]:
    """在册闸的「这一份稿是不是这一条命题的稿」：逐路径记录 → 行上那一格。

    判据次序（2026-11-12 业主口径：多路径是要保留的设计）：

    ① 这一份稿的稿号在某条逐路径记录上 ⇒ 是（`matched_by="path_manuscript"`；
       若行上那一格也正好指它，仍报 `manuscript_id` —— 两个来源同向，读数不变）；
    ② 否则行上那一格指它 ⇒ 是（`matched_by="manuscript_id"`）；
    ③ 行上那一格是空的、而逐路径记录读得出来（确实没有这一份）⇒ 退回老口径
       「号名 == 命题号」（`fallback=True`），退回理由进 `why`；
    ④ 其余 ⇒ 受控拒（`ok=False`）。逐路径记录没读成也要拒 —— 行上那一格是空的
       也不许拿「老盘」的退路放行：`path_checked=False` + `path_problem` 说清
       「没读成」，不与「不在任何路径上」或「行上没有这一格」折平。

    返回 `{ok, identity, kind, reason, detail}`；`ok=True` 时后三格为空串。
    """
    sid = str(statement_id or "").strip()
    mid = str(manuscript_id or "").strip()
    rel = str(manuscript or "").strip().replace("\\", "/")
    identity: dict[str, Any] = fail_closed_manuscript_identity(
        statement_id=sid, manuscript_id=mid)
    identity.update(
        row_checked=bool(owner.get("checked")),
        found=owner.get("found"),
        row_manuscript_id=str(owner.get("manuscript_id") or ""),
        problem=str(owner.get("problem") or ""),
        path_checked=bool(paths.get("checked")),
        path_count=int(paths.get("count") or 0),
        path_group=int(paths.get("path_group") or 0),
        path_problem=str(paths.get("problem") or ""),
    )
    row_mid = str(identity["row_manuscript_id"])
    on_path = bool(paths.get("on_path"))
    if on_path:
        if row_mid and row_mid == mid:
            identity.update(
                checked=True, matched_by="manuscript_id", fallback=False,
                why=(f"稿号 {mid} == stmt:{sid} 行上的 `manuscript_id`，也在"
                     f"第 {identity['path_group']} 条逐路径记录上 ⇒ 这是这一条命题的稿"))
        else:
            identity.update(
                checked=True, matched_by="path_manuscript", fallback=False,
                why=(str(paths.get("why") or "")
                     + f" ⇒ 这是 stmt:{sid} 的稿（行上那一格"
                     + (f"是 {row_mid}，" if row_mid else "是空的，")
                     + "不影响逐路径记录）"))
        return {"ok": True, "identity": identity, "kind": "", "reason": "",
                "detail": ""}
    if row_mid and mid == row_mid:
        identity.update(
            checked=True, matched_by="manuscript_id", fallback=False,
            why=(f"稿号 {mid} == stmt:{sid} 行上的 `manuscript_id` ⇒ "
                 "这是这一条命题的稿"))
        return {"ok": True, "identity": identity, "kind": "", "reason": "",
                "detail": ""}
    #: 拒绝时对逐路径记录的那一句：三种形态分开说（没读成 / 查过不在 / 没有记录）。
    if identity["path_problem"]:
        path_note = f"逐路径记录没读成（{identity['path_problem']}）"
    elif identity["path_count"]:
        path_note = (f"逐路径记录里也没有它（这条命题有 {identity['path_count']} 条路径）")
    else:
        path_note = "这一条命题还没有逐路径记录（老盘 / 收录那一笔还没落路径）"
    if row_mid:
        identity.update(matched_by="manuscript_id", fallback=False)
        return {
            "ok": False, "identity": identity, "kind": "bad_manuscript_name",
            "reason": "bad_manuscript_name",
            "detail": (f"`{rel}` 的稿号是 {mid}，不是这一条命题的稿：stmt:{sid} "
                       f"那一行上记的 `manuscript_id` 是 {row_mid}；{path_note} ⇒ "
                       "不审、不落签：签盖的必须是这一条命题自己的那一份稿（行上记的"
                       "那一份稿号，或某条逐路径记录上的那一份稿）"),
        }
    if identity["path_problem"]:
        # 行上那一格是空的、逐路径记录又没读成 ⇒ 两种来源都不认。这一档不许拿
        # 「老盘 / 行上没有这一格」的退路放行：那是「查过了、确实没有」，不是「没查成」。
        identity.update(matched_by="statement_id", fallback=False,
                        why=("行上没有 `manuscript_id`，而逐路径记录没读成（"
                             + identity["path_problem"] + "）⇒ 判不了这一份属于哪条路径"))
        return {
            "ok": False, "identity": identity, "kind": "bad_manuscript_name",
            "reason": "bad_manuscript_name",
            "detail": (f"`{rel}` 的稿号是 {mid}，而 stmt:{sid} 行上没有 `manuscript_id`；"
                       f"{path_note} ⇒ 不审、不落签：这一份是不是这条命题的稿判不了"
                       "（没读成不是「没有」）"),
        }
    identity.update(fallback=True, checked=bool(identity["row_checked"]),
                    matched_by="statement_id",
                    why=("行上没有 `manuscript_id`（"
                         + (identity["problem"] or "这一格是空的")
                         + "）⇒ 退回老口径「稿名里的号 == 命题号」"))
    if mid != sid and not rel.startswith(f"{_MFAM.dir_of('e-proof')}/e-proof-"):
        return {
            "ok": False, "identity": identity, "kind": "bad_manuscript_name",
            "reason": "bad_manuscript_name",
            "detail": (f"`{rel}` 的稿号是 {mid}，而这一签要给 stmt:{sid} ⇒ "
                       "不审、不落签：签盖的必须是这一条命题自己的那一份稿"
                       f"（`{_MFAM.MANUSCRIPT_ROOT}/<角色>/{{f,b,e}}-proof-<命题号>.md`）。"
                       "这一条走的是退回口径："
                       f"行上没有 `manuscript_id`（{identity['problem'] or '这一格是空的'}）；"
                       f"{path_note}——收录那一笔要把它写上（B 收录时记 F 自己的稿号）"),
        }
    return {"ok": True, "identity": identity, "kind": "", "reason": "",
            "detail": ""}


def _verify_proof_out(statement_id: str = "") -> dict[str, Any]:
    """`verify_proof` 那一套「三条返回路径键集合相同」的初值。

    2026-12-09（probe-resubmit）：抽成模块级函数，供两处使用 —— 正常那一趟
    （`_verify_proof_locked`）与「同一 sha 已有一趟在飞」的受控拒
    （`verify_proof` 的入口 wrapper）。后者不能少给键：工具声明与调用方都按这一套
    读（`sign_issuance["checked"]` / `issued_sign` / `review_passes` …）。
    """
    return {
        "checked": False,
        "kind": "",          # 三条返回路径键集合一致（没查成时空串）
        "statement_id": str(statement_id or "").strip(),
        "verification_id": "",
        "verdict": "",
        "defect_step": None,
        "findings": [],
        "unresolved_errors": 0,
        "proof_sha256": "",
        "proof_chars": 0,
        "signed_bit3": False,
        "reviewed_by": {},
        "bits": {},
        # 写回读数（`statement_writeback`）：成功支与"台账那行没落地"那一支都会给，
        # 而"没查成"那几条路径改前没有这一格 ⇒ 三条返回路径的键集合不同，
        # 声明只能二选一（要么模型看不见这一格，要么声明里多一格永远不出现的）。
        # 三态纪律取法：键在这里就存在，`{}` = 这一趟没有写回可报。
        "review_write": {},
        "ledger": "",
        "reason": "",
        "detail": "",
        # 穷举型证据会审那一档的四格（普通逐行走查路径上它们是空的，但键要在：
        # "这一格没有读数"与"这一格是空字符串"必须由键的存在区分开）。
        "exhaustion_review": {},
        "signer": "",
        "proof_authors": [],
        "report_path": "",
        "checks": [],
        "missing": [],
        # 引用核实那一档（业主 2026-10-26）：材料（被引命题 + 正文摘要）/ 逐条结论 /
        # 签字前置读数。三条返回路径键集合相同 ⇒ 它们必须在初值里就存在。
        "citations": [],
        "citation_checks": [],
        "citation_gate": VR.citation_gate([]),
        # 业主 2026-10-29 的两格：秘书语义判定（B 段，两档）与发签决定（A 段）。
        # 键无条件存在（"没判成"由 `checked=False` 说，不靠少给键来表达）。
        "secretary_judge": {},
        #: 2026-11-08：初值是一套完整的 fail-closed 键，不是 `{}` —— 早退路径
        #: 直接 `return out`，空字典会让按 `sign_issuance["checked"]` 读的调用方
        #: 当场 KeyError（V 自检就是这么读的）。键集见 :func:`fail_closed_sign_issuance`。
        "sign_issuance": fail_closed_sign_issuance(
            statement_id=str(statement_id or "").strip()),
        # 业主 2026-10-30：这一趟自己连判了几次、每一转的判定档与连续次数。
        # 同理无条件存在（一次都没判成时是空数组 —— "没判过"与"判了 0 转"不靠少给键分）。
        "review_passes": [],
        #: 2026-11-11：「这一份稿是不是这一条命题的稿」的读数（稿号口径）。
        #: 与 `review_write` / `sign_issuance` 同一条纪律：键在初值里就存在 ——
        #: 早退路径没有身份读数，给的是 fail-closed 那一套空值，不是"少给键"。
        #: 形状见 :func:`fail_closed_manuscript_identity`。
        "manuscript_identity": fail_closed_manuscript_identity(
            statement_id=str(statement_id or "").strip()),
        #: 2026-11-15（D）：同一正文 sha 已有正式颁发的签时，那一签的指针读数
        #: （`verifications.issued_sign_short_circuit` 的返回值）。空表 = 这一趟
        #: 没有走那一格（没签过 / 签块已经由旧路短接 / 没给正文）。键无条件存在 ——
        #: 与 `review_write` 同一条纪律：读的人不必按分支猜这一格在不在。
        "issued_sign": {},
        #: CLAIM-INTEGRITY ②（2026-11-24）：重送闸的读数
        #: （`v_defect.statement_scope_gate`）。空表 = 这一趟没走到那一格
        #: （未在册 / 更早的早退）；键无条件存在 —— 同上一条纪律。
        "statement_scope_gate": {},
    }


class AgentV:
    """验证者。三个 handler 与 `specs/v.py` 的 `handler_name` 逐字同名。

    `llm` 是一个"能回答一段提示词的模型缝"：给 `LlmSeam`（有 `.ask`）、
    给一个 client（有 `.complete`）、或给一个可调用对象都行。不给就是没接线 ——
    `verify_proof` 会如实报 `judge_not_wired`，绝不用确定性文本假装审过
    （审校是一件只有模型能做的事，没有它就没有结论）。
    """

    def __init__(self, store: Any, *, workspace_root: str | Path | None = None,
                 llm: Any = None, config: Mapping[str, Any] | None = None,
                 log: Callable[[str], None] | None = None,
                 secretary: Any = None) -> None:
        self.store = store
        self.cfg: dict[str, Any] = dict(config or {})
        root = workspace_root or getattr(store, "root", None) or "."
        self.workspace_root = Path(root).resolve()
        self.llm = llm
        # ---- 装配期类型闸（`AGENTFLOW_STRICT_SEAM=1` 时生效；默认关）
        #
        # `llm=` 既收 `LlmSeam`、也收 client / 可调用对象（见类 docstring），所以这一道
        # 只在显式开了严格档时才拒 duck-type；默认档历史用法一个字不变。
        from ..llmseam import assert_real_seam

        assert_real_seam(llm, where="AgentV.__init__(llm=...)")
        self.actor = str(self.cfg.get("actor") or DEFAULT_VERIFIER)
        self.log = log
        #: V 自己的秘书（业主 2026-10-29：发不发签由它持有）。
        #:
        #: 为什么它有一个构造形参：`agent_loop.run_role` 那条路在装配期就已经造好了一名
        #: 秘书（并按名册绑了实例）—— 那一条应当原样交进来，而不是在这里另造一个
        #: （两个对象 = 两本台账）。不给 ⇒ 由 :meth:`_secretary` 惰性装配：
        #: `draft/125` §三点名的"工具路径造不出秘书"那个缺口，落点就在这一处
        #: （工具层 `tools/verify_tools.py` 是 FC-27，不许改；`AgentV` 不是）。
        self.secretary = secretary
        #: 惰性装配只试一次（并且试过就要记住）："没缝"不是一个每签都要重试的错误，
        #: 而"没试过"与"试了没成"必须在读数上分得开。
        self._secretary_tried = secretary is not None
        #: 装配读数（懒装配失败/没缝时的那一句为什么；空串 = 没出问题或还没试）。
        self.secretary_problem = ""
        self.logs: list[str] = []

    # ------------------------------------------------------------------ 内部

    def _emit(self, message: str) -> None:
        self.logs.append(message)
        if self.log is not None:
            self.log(message)

    def _seam(self) -> Any:
        """这次审校用哪个模型缝：显式注入 > 装配期登记的按角色缝 > 按 env 现造。

        三档各自对应一条真实的入口，优先级不是风格：

        1. 显式注入（`llm=`）：单条执行入口（`run-agent V` 经 `specs/v.py` 拿到的
           那条缝、`verify_tools._agent_v` 传来的 `role_seam("V")`）与判据的剧本缝
           都走这一档 —— 调用方明确说"用这个"，就不要再猜；
        2. 按角色缝（`llmseam.role_seam("V")`）：工具路径（M 派 `V.verify_proof`）
           拿不到 host 的装配上下文，只能读这一张表。host 装配期会把同一条
           带 `sid` / `meter` / `budget_of` 的缝登记进去（`host.wired_llm_conductor`）；
        3. env 现造：没有登记时才有的受控兜底（单测 / 离线脚本），与从前逐字同义。
           它不抛：`LlmSeam.for_role` 在没有 key 时给出 `wired=False` 的缝，而 `ask`
           会返回 `problem="judge_not_wired"` —— 三态纪律要的正是这个：
           "没接线"是一条读数，不是一次异常。

        ## 为什么要有第 2 档（RC2 现场，2026-11-15）

        改前这里只有 1 / 3 两档，而全仓没有一个 `set_role_seam("V", …)` ⇒ 工具路径
        永远落到第 3 档：那条缝没有 `sid`，`llm_call` 事件落进缺省会话（外带的一条
        审计面无主），也没有 `budget_of`（预算轴与本体那条缝不是同一个数）。
        真机有 key 时"照样能跑"，所以它只能从会话文件与账本行数读出来。
        """
        if self.llm is not None:
            return self.llm
        from ..llmseam import LlmSeam, role_seam

        registered = role_seam("V")
        if registered is not None:
            return registered
        from ..tokenmeter import TokenMeter

        return LlmSeam.for_role("V", session_root=self.workspace_root,
                                meter=TokenMeter(self.store) if self.store is not None else None)

    def _ask(self, prompt: str) -> tuple[str, str]:
        """问一次模型。返回 `(文本, 失败原因)`；失败原因空 = 拿到了文本。"""
        seam = self._seam()
        if seam is None:
            return "", "judge_not_wired"
        try:
            if hasattr(seam, "ask"):
                # 业主 2026-10-29：V 的审阅调用按正常对话的温度问（`REVIEW_TEMPERATURE`
                # = 1.0）；别的角色没有这一格，仍是 `modelgw.DEFAULT_TEMPERATURE`（0.2）。
                call = seam.ask(prompt, task_id="", temperature=REVIEW_TEMPERATURE)
                problem = str(getattr(call, "problem", "") or "")
                text = str(getattr(call, "text", "") or "")
                if problem and not text:
                    return "", problem
                return text, ("" if text else "empty_reply")
            if hasattr(seam, "complete"):
                reply = seam.complete(prompt)
                if isinstance(reply, Mapping):
                    return str(reply.get("text") or reply.get("content") or ""), ""
                return str(reply or ""), ""
        except Exception as exc:  # noqa: BLE001 —— 缝的异常是"没查成"，不是"有毛病"
            return "", f"{type(exc).__name__}: {exc}"
        return "", "judge_not_wired"

    # ---------------------------------------------------- 秘书（业主 2026-10-29）

    def _secretary(self) -> Any:
        """这一趟的 V 秘书（没有 ⇒ `None`，理由在 `self.secretary_problem`）。

        ## 为什么装配点在这里（`draft/125` §三的那个缺口）
        V 走循环时 `agent_loop.run_role` 已经装配好秘书并交进来；V 走工具路径
        （M 派 `V.verify_proof`）时，工具层 `tools/verify_tools.py:_agent_v` 只拿得到
        store 与工作区根 —— 它造不出秘书，而它是 FC-27（禁改区），不许为了接线改它。
        所以装配落在 `AgentV` 自己这一层：它是被那一处构造的，不是禁改区。

        ## 没缝 ≠ 有问题
        `secretary.for_role_wired` 在设置里没有秘书那一档 key 时不装空缝
        （那会把"从来没有判断面"写成"试过了、没成"）⇒ 这里的秘书 `seam is None`，
        `judge` / `decide_sign_issuance` 会如实报 `checked=False`。业主口径：
        装配没接上时秘书判定必须报 `checked=False`，且不发签（`draft/125` §三）。
        """
        if self.secretary is not None:
            return self.secretary
        if self._secretary_tried:
            return None
        self._secretary_tried = True
        try:
            from .. import secretary as _SEC

            got = _SEC.for_role_wired("V", root=self.workspace_root, store=self.store)
        except Exception as exc:  # noqa: BLE001 —— 造不出来是"没有秘书"，不是"没问题"
            self.secretary_problem = (f"V 的秘书装配失败（{type(exc).__name__}: {exc}）⇒ "
                                      "这一趟没有秘书：判定与发签都按 checked=False 读")
            self._emit(f"verify_proof：{self.secretary_problem}")
            return None
        self.secretary = got
        if not str(getattr(got, "seam", "")):
            self.secretary_problem = (f"V 的秘书没有判断面（{got.model_source or '没有模型缝'}）"
                                      "⇒ 判定与发签按 checked=False 读（不是「没问题」）")
        return got

    def _producer_context(self) -> tuple[str, str, str]:
        """`(父的角色, 父的绝对编码, 父的名册名)`：V 的父就是手稿产出方（业主 2026-11-11 裁定 ①）。

        只读：从 V 的秘书名册真身（`Secretary.parent_of`）取「父是谁」；读不到就
        空串（那两格仍由路径族给出，名册这一格只是对账）。不把它当事实来源 ——
        `verifications._producer_cells` 的 `producer_role` 永远取路径族。
        """
        try:
            from .. import conductor as _CND

            sec = self._secretary()
            tid = str(_CND.current_task_id() or "")
            if sec is None or not tid:
                return "", "", ""
            got = sec.parent_of(owner=tid)
            parent_task = str(got.get("task_id") or "")
            parent_role = str(got.get("role") or "")
            # 身份 = 父那一趟的实例级绝对编码（名册项出生号；同一 E/F 实例跨 summon
            # 不变）。`parent_of` 给出的是父的台账号（动作记录），这里把它解析成实例码；
            # 解析不出 ⇒ 空串（读侧 unknown，不拿动作号 / 名册名兜底）。
            code = ""
            try:
                from .. import identity as _ID
                code = str(_ID.absolute_identity(
                    self.store, parent_role, task_id=parent_task or None).get("code") or "")
            except Exception:  # noqa: BLE001 —— 读不成 = 这一格判不了
                code = ""
            return (parent_role, code, str(got.get("name") or ""))
        except Exception:  # noqa: BLE001 —— 名册读不到只少一格对账，不动路径族
            return "", "", ""

    def _judge_v_reply(self, reply: str, verdict: Mapping[str, Any],
                       no: int, *, statement_id: str = "") -> dict[str, Any]:
        """问秘书：V 这段回复有没有指出缺陷（业主 2026-10-29 的 B 段）。

        材料只给 V 的回复正文 + 这一签的 `verdict` / `defect_step`；不给 F 的证明
        （I12：V 的秘书读叙述本来就被 `may_read_narrative` 禁，这里不开那个口子）。

        轴只有两档（业主 2026-10-30 第三次裁定：「只要不是完全没毛病都叫有毛病」）：
        `clean` / `fault`。拿不准、只挑出一个小记号问题、只说"我没逐行验证"——都是 fault
        （`secretary.V_REPLY_AXIS` 只有两格：词表外的一律"不采信" ⇒ `checked=False`）。

        没有秘书 / 没判断面 ⇒ `checked=False` + `axis=""`：那是"没查成"，不是一种判定，
        更不是"没问题"（连续计数里既不算票、也不清零）。
        """
        sec = self._secretary()
        if sec is None:
            return {"checked": False, "axis": "", "unwired": True, "decision": "",
                    "reason": (self.secretary_problem
                               or "这一趟没有 V 的秘书 ⇒ 语义判定没查成（不是「没问题」）")}
        try:
            return sec.judge_v_reply(reply=str(reply or ""),
                                     verdict=str(verdict.get("verdict") or ""),
                                     defect_step=verdict.get("defect_step"),
                                     statement_id=str(statement_id or ""),
                                     proof_no=no,
                                     task_id=str(self.cfg.get("task_id") or ""))
        except Exception as exc:  # noqa: BLE001 —— p247：秘书抛异常不许回退成字面判
            return {"checked": False, "axis": "", "unwired": False, "decision": "",
                    "reason": (f"秘书这一问抛异常（{type(exc).__name__}: {exc}）⇒ "
                               "这一转的轴没查成（checked=False，不按 V 的判词字面补判）")}

    def _wash_v_reply(self, reply: str, verdict: Mapping[str, Any], no: int, *,
                      statement_id: str = "") -> dict[str, Any]:
        """问秘书：把这段意见洗成能转达给 F 的文本（业主 2026-10-29 的 C 段）。

        秘书不在场 ⇒ `checked=False, refused="secretary_unavailable"`，且不返回原文
        （`wash_v_reply` 的纪律：洗不出来就不输出原文）。
        """
        sec = self._secretary()
        if sec is None:
            return {"checked": False, "washed": False, "text": "", "findings": [],
                    "dropped": [], "refused": "secretary_unavailable",
                    "reason": (self.secretary_problem
                               or "这一趟没有 V 的秘书 ⇒ 洗不出来（不输出原文）")}
        return sec.wash_v_reply(reply=str(reply or ""),
                                verdict=str(verdict.get("verdict") or ""),
                                defect_step=verdict.get("defect_step"),
                                statement_id=str(statement_id or ""), proof_no=no,
                                task_id=str(self.cfg.get("task_id") or ""),
                                label=str(verdict.get("label") or ""))

    def _relay_unregistered_wash(self, *, wash: Mapping[str, Any],
                                 pending: Mapping[str, Any],
                                 verdict: Mapping[str, Any]) -> dict[str, Any]:
        """未在册那一支的"洗稿转达"：把洗过的文本递给送审者（F）。

        ## 为什么不是"写进 pending 行就够了"

        `record_pending_sign` 写的是 V 自己的账（`verifications/pending/<sha>.jsonl`）。
        F 的下一拍读不到它：F 看到 V 的结论只有两条路 —— 召唤结果里的 `final`
        （V 模型自己写的那句话）与 conductor 落的那条 notice（正文也是那个 final）。
        `v_rejections_digest` / `deliver_v_verdicts` 只读在册那一批 `statements` 的台账，
        pending 行不进去。所以只写 `washed_relay` 那一格，主路上仍然是
        "F 只拿 V 的 final/notice"，洗稿没有转达。

        ## 用的就是既有通道（不新造机制）

        `conductor.open_item` + `set_item_detail` 是"V 的意见递到 F 的板上"用的同一条
        通道（`agent_loop.deliver_v_verdicts` 也是这两步）。收件人读
        `conductor.current_parent()`（召唤这一趟 V 的那个任务），读不到就如实说
        "送审者读不到"——不拿"谁醒着"当收件人。没有主控（夹具 / 单点判据）⇒ 返回
        `checked=False` 并写明没转达，绝不为了发一条消息把会话的主控建歪。

        ## 为什么是普通 notice（`expects="ack"`，但 input_key 不带 `v-verdict@`）

        在册那一支的 `v-verdict@` 是"要 F 回执"的正式判决项（收口绑在登记项上；
        `conductor.ACK_REQUIRED_ITEM_PREFIXES` 只认那几个前缀）。未在册这一支的命题
        还没在册：F 没有一条登记项可以拿去收口，而板上多一条永远等不到 ack 的项会把
        "整树销号"的收工门锁死。所以这一条按信息型 notice 投递（`kind="notice"` /
        `expects="ack"`）—— 它进 F 的下一拍板摘要（`board_digest` 渲染 `detail`），
        渲染即收口（不在 `ACK_REQUIRED_ITEM_PREFIXES` 里 ⇒ 不要求一次真的 ack）；
        洗过的文本仍在 `detail` 里，F 读得到，但不必为一条"还没在册"的意见背回执义务。

        `via="secretary_fault"` 的语义照旧：V 自己的结论词可能是「成立」，而秘书判它
        指出了缺陷；投出去只放洗过的文本（V 的原文不转达）。
        """
        out: dict[str, Any] = {"checked": False, "item_id": "", "existing": False,
                               "problems": [], "reason": ""}
        text = str((wash or {}).get("text") or "").strip()
        if not bool((wash or {}).get("washed")) or not text:
            out["reason"] = "这一趟没有洗出可转达的文本 ⇒ 不转达（不输出 V 的原文）"
            return out
        if self.store is None:
            out["reason"] = "没有 store ⇒ 找不到主控 / 送审者，这一条没转达（不是「已送到」）"
            return out
        try:
            from .. import conductor as _CND
            from ..tools.conductor_tools import cached_conductor

            conductor = cached_conductor(self.store)
            if conductor is None:
                out["reason"] = ("这一趟没有已装配的主控 ⇒ 板项开不了，洗过的转达没有送出"
                                 "（不是「已经送到」）")
                return out
            parent_id, parent_role = _CND.current_parent()
            if not str(parent_id or ""):
                out["reason"] = ("这一趟调用不在任何召唤里（`current_parent` 是空）⇒ "
                                 "读不到送审者；不拿「谁醒着」当收件人")
                return out
            row = next((dict(r) for r in self.store.rows("tasks")
                        if str(r.get("task_id") or "") == str(parent_id)), {})
            if not row:
                out["reason"] = (f"送审者 {parent_id} 在台账里没有那一行 ⇒ "
                                 "洗过的转达没有落点（不猜）")
                return out
            sha = str((pending or {}).get("proof_sha256") or "")
            key = f"v-wash@{sha[:16] or '-'}@{parent_id}"
            try:
                board = [dict(r) for r in conductor._board_rows()]
            except Exception:  # noqa: BLE001 —— 读不成就不去重（宁多一条，不静默丢）
                board = []
            have = next((r for r in board if str(r.get("input_key") or "") == key), None)
            if have is not None:
                out.update(checked=True, existing=True,
                           item_id=str(have.get("task_id") or ""),
                           reason=(f"这一条洗过的转达已经在板上"
                                   f"（{have.get('task_id') or '（没读到编号）'}）⇒ 不重开"))
                return out
            step = (f"第 {verdict.get('defect_step')} 步"
                    if isinstance((verdict or {}).get("defect_step"), int) else "步号没读到")
            detail = (f"V 的意见（未在册，秘书洗过的转达；V 的原文不转达）：\n{text}\n"
                      f"下一步该补的就是{step}；补完把这一份重新送 V"
                      "（`verify.verify_proof`）重签 —— 不许绕开 V 直接当定理用。\n"
                      f"这一条判词落在 `verifications/pending/{sha[:12]}….jsonl`"
                      f"（{pending.get('verification_id') or '（没有编号）'}）。")
            item_id = conductor.open_item(
                kind="notice", role=str(parent_role or row.get("role") or "F"),
                expects="ack", action="notice",
                summary="V 的意见（未在册；秘书洗过的转达）",
                called_by=str(self.actor or "V"),
                parent_task_id=str(parent_id),
                depth=max(1, int(row.get("depth") or 1) + 1),
                input_key=key)
            got, problem = conductor.set_item_detail(item_id, detail)
            out.update(checked=bool(got), item_id=str(item_id),
                       problems=[str(problem)] if problem else [],
                       reason=(str(problem) if problem else
                               f"洗过的转达已投给 {parent_id} 的板项 {item_id}"))
        except Exception as exc:  # noqa: BLE001 —— 转达失败不许带走这一签
            out["reason"] = f"洗过的转达没送成（{type(exc).__name__}: {exc}）"
        return out


    def _decide_sign_issuance(self, statement_id: str, proof_text: str, no: int,                              verdict: Mapping[str, Any], *,
                              row: Mapping[str, Any] | None = None,
                              within_call: int | None = None,
                              review_call: str = "") -> dict[str, Any]:
        """问秘书：这一签发不发（业主 2026-10-29 的 A 段，追加口径：落盘也由它做）。

        `row` 是 `record_verification(flip=False)` 刚落下的台账那一行：秘书据此知道
        "这一签已经在台账上了"（连续次数不用再加一票），并在判发之后由它自己调
        `sign_statement(append_ledger=False)` 翻位。

        `within_call` 是调用方自报的读数（这一趟送审内的第几轮）：2026-11-17 起它不参与
        判定 —— 秘书那一侧的门槛由 `sign_counting` 从台账现数（同一 `review_call` 内
        `review_pass=1..need` 连续 clean），台账尾部的历史连续数只作历史读数。
        `review_call` 是这一趟的调用 id，随发签读数落到签文件的 `passes` 里
        （"三票同源"可读）。

        没有秘书 ⇒ `checked=False, issue=False, issued=False`：不放签。这一句是
        fail-closed 的那一半（`draft/125` §三：「装配没接上时，秘书判定必须报
        checked=False」；追加口径之后它是主路径：发签权在秘书手上，秘书不在场就等于
        不能发签）。
        """
        sec = self._secretary()
        if sec is None:
            return {"checked": False, "issue": False, "issued": False, "streak": 0,
                    "projected": 0, "need": VR.SIGN_STREAK_NEED, "streak_ok": False,
                    "decision": "", "writeback": {}, "landed": False,
                    "reason": (self.secretary_problem
                               or "这一趟没有 V 的秘书 ⇒ 没有人发这一签（不放签）")}
        return sec.decide_sign_issuance(statement_id=statement_id, proof_text=proof_text,
                                        proof_no=no, verdict=verdict, row=row,
                                        within_call=within_call,
                                        review_call=review_call,
                                        task_id=str(self.cfg.get("task_id") or ""))

    # ---------------------------------------------------- 引用核实（业主 2026-10-26）

    def _citation_admissibility(self, grade: str) -> bool:
        """被引命题的等级够不够格被引（2026-11-05：门槛读等级，`pre_theorem` 及以上）。

        为什么单独一个具名方法：这一格是"可引判据"的唯一落点，而它必须能被打桩 ——
        判据里的反真空就是把它打成恒放行 / 恒拒绝，看那两条是不是跟着红。
        真身只有一处（`verifications.citation_grade_admissible` → 转发
        `depsection.citation_level_allowed`，门槛字面量只在 `depsection.CITATION_MIN_LEVEL`
        一处），这里不抄第二份词表、也不读历史档位。
        """
        return VR.citation_grade_admissible(grade)

    def _citation_checks(self, checks: list[dict[str, Any]],
                         material: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """引用核实的定稿：模型给的那几档只是原料（覆盖 / 档位 / 不在册在这里定）。

        同样是可打桩的一格：把它打成恒 `consistent`，负控（引错、引强）必须跟着红 ——
        否则那几条判据量的就不是"引用真的被核过"，而是"模型说了什么"。
        """
        return VR.reconcile_citation_checks(checks, material)

    def _dependency_audit(self, manuscript_text: str,
                          cited: Mapping[str, Mapping[str, Any]] | None = None
                          ) -> dict[str, Any]:
        """依赖面的机械审计（六项逐条核）—— V 是第一道防线（业主 2026-11-06）。

        判据本体在 `depsection.dependency_review`（与 B 的登记入口、F 的可引池同源）；
        这里只负责"读一次手稿的 `## 依赖`"与"没有稿就跳过"。

        2026-11-08（V 只对手稿负责）：可引资格换成被引命题的手稿（盘上那一份稿、
        且稿上有盖住它现行正文的 V 签）—— `admissibility=manuscript_citation_resolver`。
        ①② 不再说"未在册"（V 读不到册，说那句话就是编），改成"盘上没有这一条命题的
        手稿 / 手稿上没有签"；④⑤⑦（表与正文一致 / 步号 / 引文归属）仍用被引手稿的
        `## 命题` 合成行来核。读不到稿 ⇒ 如实说 `checked=False`，不冒充"核过、没问题"。

        2026-12-01（概念 / 定义是合法依赖）：`cited` 现在带 `status` /
        `dependency_class` / `dependency_ok`（都来自 `_cited_manuscripts` 与
        `depsection` 的唯一判据）。定义 / 概念在册且 active ⇒
        `manuscript_uncitable_finding` 直接放行（它们没有等级轴、永远没有稿）；
        本方法不另判 kind，也不把它们折成"不在可引池"。
        """
        from .. import depsection as _DS

        if not str(manuscript_text or "").strip():
            return {"checked": False, "ok": True, "findings": [],
                    "defect_step": None, "why": "（这一趟没有手稿文本 ⇒ 依赖面不核）"}
        rows: list[dict[str, Any]] = []
        #: 被引手稿的正文行（供 ⑦ 引文归属 / ④⑤ 的集合核对用；只含读到的那些）。
        for sid, info in (cited or {}).items():
            if bool(dict(info).get("found")):
                rows.append({"stmt_id": str(sid),
                             "statement_full": str(dict(info).get("statement_full") or "")})
        #: 可引资格也走可打桩的那一格（`_citation_admissibility`）：材料那一侧与依赖面
        #: 审计必须同一个答案，否则"打桩恒放行"只会松开引用闸、松不开审计 ⇒ 判据两套。
        resolved = {str(sid): dict(info) for sid, info in (cited or {}).items()}
        for sid, info in resolved.items():
            info["signed"] = (bool(info.get("found"))
                              and bool(self._citation_admissibility(
                                  str(info.get("grade") or ""))))
        return _DS.dependency_review(
            manuscript_text, rows,
            admissibility=_DS.manuscript_citation_resolver(resolved))

    # ------------------------------------------------------------------ 三个动作

    def verify_proof(self, statement_id: str = "", proof_text: str = "",
                     readonly_facts: str = "",
                     proof_manuscript: str = "",
                     force_recheck: bool = False,
                     defect_scope: str = "",
                     **kw: Any) -> dict[str, Any]:
        """送审入口：按正文 sha 单飞，再交给 :meth:`_verify_proof_locked`。

        ## 为什么要有这一层（2026-12-09，probe-resubmit）

        同一份正文（同 sha）同时只允许一趟 `verify_proof` 在跑。改前产品里没有任何
        按 sha 的「一趟在飞」：`pending_write_lock` 只保编号不撞，两条 F 任务可以各送
        一次同一 sha，于是第一趟三转 clean 发签、第二趟在签之前进循环后判出 fault ——
        签与 fault 并存。这一层在入口按 sha 占位（进程内 + 跨进程两层），第二趟
        受控拒 `kind=reason="sha_in_flight"` 并点名 holder 的 `task=` / pid / 起跑时刻。

        占位覆盖整趟（含模型调用与落盘），在 `finally` 里释放；占不到位的那一趟
        零转、零写（返回值与正常早退同一套键）。没有可锁的 sha（既无正文也无
        手稿）⇒ 跳过错峰，交给下面原有的入口守卫受控拒。
        """
        if "proof_no" in kw:
            # proof_no 已在 V 审稿完全退场（只在台账有用）：不接收、不静默忽略。
            raise TypeError("verify_proof() got an unexpected keyword argument 'proof_no'")
        _sha = VR.submission_body_sha(
            self.workspace_root, proof_text=proof_text,
            manuscript_rel=proof_manuscript)
        _flight: dict[str, Any] = {}
        if _sha:
            _task = ""
            try:
                from ..conductor import current_task_id as _current_task_id

                _task = str(_current_task_id() or "")
            except Exception:  # noqa: BLE001 —— 读不到挂点不妨碍单飞（holder 少一格读数）
                _task = ""
            _flight = VR.claim_sha_in_flight(self.workspace_root, _sha, task_id=_task)
            if not _flight.get("ok") and not _flight.get("skipped"):
                _holder = dict(_flight.get("holder") or {})
                _who = (f"task={_holder.get('task_id') or '（没记任务号）'}"
                        f"，pid={_holder.get('pid') or '?'}，"
                        f"起于 {_holder.get('at') or '（没记时刻）'}")
                out = _verify_proof_out(statement_id)
                out.update(
                    checked=False,
                    kind="sha_in_flight",
                    reason="sha_in_flight",
                    proof_sha256=_sha,
                    review_passes=[],
                    detail=(
                        f"这一份正文（sha {_sha[:12]}…）已经有一趟 `verify.verify_proof` "
                        f"在审（{_who}；占位 "
                        f"`{_flight.get('path') or '（没有锁文件）'}`）⇒ 受控拒：同一份"
                        "正文同时只允许一趟在审（不重复买判定，也不让两趟各落一个终局）。"
                        "处置：等那一趟结束再送这一份；若那一趟的进程已经退出，"
                        "操作系统会释放它的锁，重试即可。"),
                )
                self._emit(f"verify_proof({out['statement_id'] or '未在册'})：这一份正文"
                           f"已有一趟在审（{_who}）—— 受控拒，零转、零写")
                return out
        try:
            return self._verify_proof_locked(
                statement_id=statement_id, proof_text=proof_text,
                readonly_facts=readonly_facts,
                proof_manuscript=proof_manuscript,
                force_recheck=force_recheck, defect_scope=defect_scope, **kw)
        finally:
            if _flight.get("ok"):
                VR.release_sha_in_flight(self.workspace_root, _sha)

    def _claim_signed_for_statement(self, *, sid: str, no: int, text: str,
                                    manuscript: str, block: Mapping[str, Any],
                                    defect_scope: str = "") -> dict[str, Any] | None:
        """把「稿上已签」的那一签按号记进编号台账（2026-12-09，069 的①）。

        ## 它修的是什么（`temp/paper-fix/REPORT.md` §3.1）

        稿上的签块说「已签=true；连续=3/3；正文sha=ab82ef…」，而这一签是命题还没在册
        时审出来的：三票住在 `verifications/pending/<sha>.jsonl`（u-…），签文件也指回
        那里；登记进来之后 `verifications/<号>.jsonl` 只有更早的两行。改前
        `verify_proof(statement_id=…)` 在「稿上已签」处直接回 `already_signed`
        （`verification_id=""`、`ledger=""`、零行）—— 编号台账永远拿不到"这一版 3/3"。

        ## 判据与落点（只在"能证明这一签是真的"时才写）

        1. 按正文 sha 去 pending 台账找这一签（`VR.pending_sign`）；找不到 ⇒ 返回
           `None`（退回 `already_signed`）。不凭稿上那一行字造台账行：块只是渲染
           视图（`vsigns.manuscript_sign_standing` 的注释），没有 pending 行 / 签文件
           的块在判据上不是签；
        2. 那一行必须自己签得住（`VR.row_signable`：成立、无未解决 error、引用不挡）；
        3. 走 B 收录用的同一个认领口 `vsigns.bind_pending_claim` 把 pending 那几行
           按号认领（回写 `statement_id` / `stmt_id`，同一份正文只认领一次）；
           认领被拒（已绑别的号 / 稿对不上 / 没写成）⇒ 返回 `None`，不写编号行；
        4. 认领成功之后才逐票落编号台账（`refresh_sign_block=False`：这些行是
           记账，不是重判，签块一个字节都不动）。每一行带原那一签的 `review_call` /
           `review_pass`（同一趟、同一轮号），所以 `sign_counting.count_rows` 数的是
           pending 那几票 + 编号台账这几行同一组，重复记账不增加票数（同号重放不计）。

        ## 幂等

        调用方在进来之前已经用 `VR.numbered_ledger_row_for_sha` 判过覆盖行（只读顶层
        编号台账那一份，不并 pending）⇒ 补写之后第二次送审一定走 `already_signed`，
        不会再进这里。这一格本身不是幂等入口，它是"编号台账没有覆盖行"那一档的唯一
        补写点。

        2026-12-10 之前这里判的是 `_ledger_row_for_sha`（合并视图：已认领的 pending
        行也算"有覆盖行"）⇒ "别处先认领了、编号台账一行没有"的半状态永远补不上：
        真机 063 的 pending 三票在 14:33:31 被认领给 000063，之后的送审一律回
        `already_signed`（`verification_id=u-000009`、零行），编号台账永远没有
        v-000003/4/5，B 的命题层闸照旧 blocked。认领回答"这一签归谁"，
        编号台账回答"这一版记没记进号下"—— 两个问题，不能拿一个当另一个的判据。

        ## 与 `defect_scope` 的关系

        调用方带了 `defect_scope=proof|style`（要求撤回命题层归类）时，这一行同时
        带那一格：它既补了签的编号台账，又是闸②认的撤回行（一次写落两件事，不写两行）。
        """
        from .. import vsigns as _VS

        sha = str(_PR.proof_sha(text) or "").strip().lower()
        if not sha:
            return None
        scope = _retracting_scope(defect_scope)
        try:
            got = VR.pending_sign(self.workspace_root, proof_shas=(sha,))
        except Exception as exc:  # noqa: BLE001 —— 读不成 = 这一格没查成，不猜
            return {
                "checked": False, "kind": "", "reason": "ledger_unwritable",
                "detail": (f"pending 台账读不出来（{type(exc).__name__}: {exc}）⇒ "
                           "这一签按号记账没查成（不落行、不猜）"),
                "sign_claim": {"checked": False, "why": f"{type(exc).__name__}: {exc}"},
            }
        if not got.get("found"):
            return None
        prow = dict(got.get("row") or {})
        if str(prow.get("proof_sha256") or "").strip().lower() != sha:
            return None
        if not bool(VR.row_signable(prow)):
            return None
        ledger = str(got.get("ledger") or "")
        claim = {
            "ledger": ledger,
            "verification_id": str(prow.get("verification_id") or ""),
            "proof_sha256": sha,
            "object_sha256": str(prow.get("object_sha256") or ""),
            "manuscript": str(prow.get("manuscript") or prow.get("object_path") or ""),
            "statement_manuscript": str(manuscript or ""),
            "bound_id": "", "bound": False,
        }
        try:
            bound = dict(_VS.bind_pending_claim(
                self.workspace_root, claim=claim, statement_id=sid,
                manuscript_path=str(manuscript or "")))
        except Exception as exc:  # noqa: BLE001 —— 认领写口坏了：不落编号行，如实说
            bound = {"checked": False, "bound": False,
                     "why": f"{type(exc).__name__}: {exc}"}
        if not bound.get("checked") or not bound.get("bound"):
            # 三态：没写成 / 已绑别的号 / 载体对不上 —— 都不是"可以记账"。
            self._emit(f"verify_proof({sid})：稿上那一签没能按号认领"
                       f"（{str(bound.get('why') or '没有理由')[:120]}）⇒ 不记编号台账行")
            return None
        # ---- 记哪几行：按那一签自己的每一票各记一行（写在下面那个方法里）----------
        wrote = self._write_claimed_sign_rows(
            sid=sid, no=no, text=text, manuscript=manuscript, sha=sha,
            block=block, defect_scope=scope, stack=got, ledger=ledger)
        if wrote.get("skipped"):
            return None
        if wrote.get("failed"):
            _failed = dict(wrote.get("failed") or {})
            _failed["sign_claim"] = dict(bound)
            return _failed
        written = list(wrote.get("rows") or [])
        vid = str(wrote.get("verification_id") or "")
        verdict = str(wrote.get("verdict") or "")
        post_gate = dict(VR.statement_scope_gate(
            self.workspace_root, statement_id=sid, store=self.store,
            incoming_scope=scope or defect_scope, audience="V"))
        issuance = fail_closed_sign_issuance(statement_id=sid)
        issuance["reason"] = ("这一趟没有新判、也没有发新签：签是早先已有的（稿上签块 + "
                              f"pending {len(written)} 票），这一趟只把它按号记进编号台账")
        return {
            "checked": True,
            "kind": "",
            "verification_id": vid,
            "verdict": verdict,
            "proof_sha256": sha,
            "proof_chars": len(text),
            "signed_bit3": False,
            "bits": {},
            "reviewed_by": {},
            "review_passes": [],
            "secretary_judge": dict(written[-1].get("secretary_judge") or {}),
            "ledger": f"{VR.VERIFICATIONS_DIR}/{sid}.jsonl#{vid}",
            "reason": "sign_claimed",
            "detail": (
                f"稿上那一签（连续 {int(block.get('streak') or 0)}/"
                f"{int(block.get('need') or 0)}，正文 sha {sha[:12]}…）原先只住在 "
                f"pending 台账；这一趟按号认领并把它那 {len(written)} 票记进 "
                f"`{VR.VERIFICATIONS_DIR}/{sid}.jsonl`（最后一行的号是 {vid}）。这是记账"
                "不是重判：没有问模型、没有改签块；票数按同一趟、同一轮号记，"
                "同号重放不重复计"
                + ("；同时按 `defect_scope` 记下撤回命题层归类" if scope else "") + "。"),
            "review_write": {
                "written": True, "rolled_back": False, "deferred_to": "filing:B",
                "manuscript_signed": True, "filed": "not_read_by_v",
                "already_signed": True, "ledger_row": True,
                "verification_rows": [str(r.get("verification_id") or "")
                                      for r in written],
                "reason": (f"按号记账：pending 那一签的 {len(written)} 票归属到 "
                           f"stmt:{sid}，编号台账按同一趟、同一轮号补了 {len(written)} 行"
                           "（不是重判、不是发新签）"),
            },
            "sign_issuance": issuance,
            "sign_claim": dict(bound),
            "statement_scope_gate": post_gate,
        }

    def _write_claimed_sign_rows(self, *, sid: str, no: int, text: str,
                                 manuscript: str, sha: str,
                                 block: Mapping[str, Any], defect_scope: str,
                                 stack: Mapping[str, Any],
                                 ledger: str) -> dict[str, Any]:
        """把稿上那一签的每一票按号记进编号台账（`_claim_signed_for_statement` 的写半）。

        实现只有一处：模块级 :func:`write_claimed_sign_rows`（票数判定在
        :func:`claimed_sign_tickets`）。这个方法只是把它绑到"这一趟的 V"身上
        （`self.workspace_root` / `self.store` / `self.actor`）—— 修复口
        （`claimledgerrepair.repair_claimed_sign`）走的是同一个模块级函数，
        免得"按号记账"长出第二份票数口径与第二套原子性做法。
        """
        return write_claimed_sign_rows(
            self.workspace_root, self.store, self.actor,
            sid=sid, no=no, text=text, manuscript=manuscript, sha=sha,
            block=block, defect_scope=defect_scope, stack=stack, ledger=ledger)

    def _retract_statement_scope(self, *, sid: str, no: int, text: str,
                                 manuscript: str, block: Mapping[str, Any],
                                 signed_row: Mapping[str, Any],
                                 defect_scope: str) -> dict[str, Any] | None:
        """稿上已签时，仍允许 `defect_scope=proof|style` 落一行「撤回命题层归类」。

        ## 为什么这一格必须绕过 `already_signed`（2026-12-09，069 的②）

        闸的 2b 出路写的是「这次送审自己带 `defect_scope=proof|style` 就是撤回信号」，
        而 V 侧唯一的送审入口 `verify_proof` 在「稿上已签」处先短接 ⇒ 这条出路在
        "命题已签"那一档根本不可达。真机 069 的 v-000002 判 `defect_scope=statement`
        之后没有任何 clean / proof 行撤回它，B 收录被 `statement_scope_fault_unamended`
        拒死。

        ## 这一行是什么、不是什么

        - 是：一行撤回声明（`secretary_judge.axis=""`、`decision="retract_statement_scope"`、
          `defect_scope=proof|style`、`review_scope="scope_retraction"`）。闸的判据②认它
          （`defect_scope ∈ {proof, style}` 即撤回），B 收录时 `incoming_scope=""` 那条
          读法也认它；
        - 不是：一次 clean / fault 判定 —— 轴留空（`_hold_runs` 里"没有轴"既不攒票也
          不清零），所以它不改变连续次数、不制造「签后 fault」病态；
        - 不刷签块（`refresh_sign_block=False`）：它的轴不是 clean，若照常刷
          `refresh_manuscript_sign` 会走进 `demoted` 分支，把一份真签降成未签。

        返回 `None` = 这一档不适用（`defect_scope` 不是撤回档 / 台账写不进去时由下面的
        `ledger_unwritable` 读数说明，不折成"没发生"）。
        """
        scope = _retracting_scope(defect_scope)
        if not scope:
            return None
        verdict = (str(VR.read_verdict(signed_row) or "")
                   or str(block.get("verdict") or "") or "成立")
        try:
            row = dict(VR.record_verification(
                self.workspace_root, statement_id=sid, proof_text=text,
                verdict={
                    "verdict": verdict,
                    "defect_step": signed_row.get("defect_step"),
                    "why": (f"撤回命题层归类：这一次送审显式声明 `defect_scope={scope}`"
                            "（V 说缺陷不在命题层）。这一行是撤回声明，不是一次新的"
                            "clean / fault 判定；稿上那一签不变"),
                    "findings": [],
                    "citation_checks": list(signed_row.get("citation_checks") or []),
                },
                verifier=self.actor, store=self.store, proof_no=no,
                manuscript=str(manuscript or ""),
                secretary_judge={
                    "checked": True, "axis": "",
                    "decision": "retract_statement_scope",
                    "reason": (f"这一次送审带 `defect_scope={scope}` ⇒ 上一次的命题层"
                               "归类算撤回（闸的 2b）；这一行只记撤回，不改签"),
                    "defect_scope": scope, "fault_kind": "", "fault_cause": "",
                    "report_gap": "",
                },
                review_scope="scope_retraction",
                flip=False,
                refresh_sign_block=False))
        except Exception as exc:  # noqa: BLE001 —— 台账写不进去 = 没查成，不冒充撤回
            return {
                "checked": False, "kind": "", "reason": "ledger_unwritable",
                "detail": (f"撤回那一行写不进台账（{type(exc).__name__}: {exc}）⇒ "
                           "这次撤回归类没查成（行没落，闸仍是关的）"),
            }
        vid = str(row.get("verification_id") or "")
        if row.get("checked") is False or not vid:
            return {
                "checked": False, "kind": "", "reason": "ledger_unwritable",
                "detail": ("撤回那一行没落地 ⇒ 这次撤回归类没查成"
                           f"（{str(row.get('reason') or '没有理由')}）"),
            }
        post_gate = dict(VR.statement_scope_gate(
            self.workspace_root, statement_id=sid, store=self.store,
            incoming_scope="", audience="V"))
        issuance = fail_closed_sign_issuance(statement_id=sid)
        issuance["reason"] = ("这一趟没有新判、也没有发新签：只记了一行「撤回命题层"
                              "归类」的声明；稿上那一签不变")
        return {
            "checked": True,
            "kind": "",
            "verification_id": vid,
            "verdict": verdict,
            "proof_sha256": str(block.get("proof_sha256") or _PR.proof_sha(text)),
            "proof_chars": len(text),
            "signed_bit3": False,
            "bits": {},
            "reviewed_by": {},
            "review_passes": [],
            "secretary_judge": dict(row.get("secretary_judge") or {}),
            "ledger": f"{VR.VERIFICATIONS_DIR}/{sid}.jsonl#{vid}",
            "reason": "statement_scope_retracted",
            "detail": (
                f"这一趟按 `defect_scope={scope}` 记了一行撤回（{vid}）：V 说缺陷不在"
                "命题层 ⇒ 闸的 2b 出路可达，B 收录不再被 "
                "`statement_scope_fault_unamended` 拒。没有问模型、没有改签块；"
                "这一行轴为空（它不是 clean / fault 判定，不改变连续次数）。"),
            "review_write": {
                "written": True, "rolled_back": False, "deferred_to": "filing:B",
                "manuscript_signed": True, "filed": "not_read_by_v",
                "already_signed": True, "ledger_row": True,
                "reason": (f"撤回归类：编号台账多了一行 `defect_scope={scope}` 的声明"
                           "（不是重判、不是发新签）"),
            },
            "sign_issuance": issuance,
            "statement_scope_gate": post_gate,
        }

    def _verify_proof_locked(self, statement_id: str = "", proof_text: str = "",
                             readonly_facts: str = "",
                             proof_manuscript: str = "",
                             force_recheck: bool = False,
                             defect_scope: str = "",
                             **kw: Any) -> dict[str, Any]:
        """把一份证明整体重读一遍，落一行验证台账（`v-NNNN`）。

        ## 不接收 proof_no（2026-12-20 业主裁定：V 审稿完全不管它）

        V 审稿只认 `statement_id` + `proof_manuscript`（稿路径 / 正文 sha）与
        `proof_text`（未在册档）；**没有 `proof_no` 参数，也不从它选正文、不产出它**。
        `proof_no` 只在台账里有用：需要落台账行时，本方法按稿路径从台账的
        `manuscripts` 槽反查这一份稿的证明号（`_ledger_proof_no_for_review`）；
        台账里还没有的新稿/未在册稿按无号处理（pending 行与签按正文 sha 认）。
        旧的 `bad_proof_no` / `no_such_proof` 拒因随参数一起退场。

        ## 台账那一行有没有落地（2026-10-22 审计第 1 条）

        写位失败可能整笔回滚，而回滚（`verifications._rollback_append`）会把台账那一行
        一起抹掉。改前返回值只看 `verdict` ⇒ 台账 0 字节而返回说"签住了第 3 位"。
        现在只看 `record_verification` 返回行上的 `checked`：没落地 ⇒ 本方法
        `checked=False`、`signed_bit3=False`、`reason` 逐字写明"台账那一行被撤回 /
        没写成"，调用方据此知道必须重签（`review_write.re_sign_required`）。

        ## 键集合在三条返回路径上完全相同（与 `verify.evidence_for` 同一纪律）

        "没查成"（`checked=False`）不是工具失败（同 `verify.check_formal` 的`no_backend`：那是没查成，不是查了没过）⇒ 照样
        `ok` 返回、键一个不少，由 `checked` / `reason` 说出真相。少给键会让下游把"这一格没有读数"读成"这一格是零"。

        ## 一次调用里连判几次：只有两种终局（业主 2026-10-30 的两次裁定）

        "连续 3 次没问题"是 V 判完接着再判，不是 F 交三次。所以本方法自己问模型最多
        :func:`review_pass_bound` 次（= 门槛现读，同一份稿的同一份正文 sha），每一转
        各落一行台账、各问一次秘书。终局只有两种：签上了（连续 `need` 转 clean ⇒ 秘书发签）
        或打回了（任一转判出 fault / 结论不是成立 ⇒ 那一转就是终局，立刻停）。
        "跑完而两头都没有"报内部不一致（`checked=False`），不当成一条终局。
        逐次读数在返回值的 `review_passes` 里（每项给 `pass` / `axis` / `decision` /
        `streak` / `need` / `streak_ok` / `issue` / `issued` / `verdict` /
        `verification_id` / `review_call` / `terminal`），而 `secretary_judge` /
        `sign_issuance` 仍是"最后一转"那两格。

        ## 2026-11-02 定稿：这一趟的轮数只在这一趟里数（跨送审绝不累计）
        每一趟都有一个新的 `review_call`；三行台账的 `review_pass` 是 1 / 2 / 3。
        发签门槛 = `sign_counting` 现数（系统计次，2026-11-17：同一 `review_call` 内
        `review_pass=1..need` 连续 clean 的轮数）；调用方自报的 `within_call` 只是读数。
        台账尾部历史连续数（旧台账的 `legacy_rows`）只作历史读数，不参与新签判断。于是
        "上一趟留了 2 行 clean、这一趟第 1 轮 clean"不再凑成一张签 —— 业主逐字：「不允许
        跨两次送审累计成功数」。

        ## 这一次送审自带的 `defect_scope`：重送闸出路 (ii) 的显式入口（2026-11-28）

        `defect_scope` ∈ `statement` / `proof` / `style`（词表 `v_vocab.DEFECT_SCOPES`；
        空串 = 没分类）。它只说一件事：这一次送审认为缺陷落在哪一层。

        在册那一档，`v_defect.statement_scope_gate` 会在问模型之前挡掉「上一次判成命题层、
        而命题之后没改过」的重送。改前它的出路 (ii) 写的是「V 后续判定的 defect_scope
        写成 proof / style 即视为撤回」—— 而"后续判定"要先落一行台账，落行又必须先过这道闸
        ⇒ 带号那一侧根本退不了归类（真机 `t-000303` 三次死在同一个码上）。
        现在 `defect_scope="proof"` / `"style"` 本身就是那条出路的撤回信号：闸放行，
        这一趟照常判（读数在 `statement_scope_gate.retraction.source == "this_submission"`）；
        `defect_scope="statement"` 或不给，闸照旧挡。词表外的值按「没分类」处理（fail-closed）。

        ## 已经签过的命题不再送审（2026-10-31）

        命题行上这一份证明的第 3 位已经为真 ⇒ 这一趟不进连判循环，直接返回
        `reason="already_signed"`（台账零行、模型零问）；改稿之后 sha 变了就不再短接、
        照常重审。现场见 `draft/142` §四；返回值为什么必须回放那一签的读数、以及短接
        为什么必须落在这个位置，见下面那一段注释。
        """
        del kw  # 声明层没有别的参数；多给的键在这里不静默生效
        #: 显式翻案通道（2026-11-28，A1）：调用方要求「不管台账上有没有同 sha 同判词，
        #: 这一趟都真判」时传 True。工具面（FC-27 的 `verify_tools.py`）没有这一格，
        #: 它是给内部调用方 / 判据用的显式意图；默认 False 不改变任何既有行为。
        force_recheck = bool(force_recheck)
        out = _verify_proof_out(statement_id)
        # ---- 2026-11-02 业主定稿：一次送审 = 同一次调用内连判三轮，跨调用绝不累计 ----
        #
        # 这一趟的调用 id：这一趟落下的每一行台账都带同一个 `review_call`，行上再带
        # `review_pass`（第几轮）。新签只认同一个 `review_call` 内 `review_pass=1..need`
        # 的那几行；旧台账没有这两个标记 ⇒ 历史形态（`legacy_rows`），不参与新签判断。
        # 只在内存里发，不改任何盘上格式；`round` 仍是全局台账行号，不动。
        review_call = uuid.uuid4().hex[:12]
        sid = out["statement_id"]
        # ---- 空号是合法的一种说法：「这一条还没在册」（2026-11-02）----
        #
        # 业主 2026-11-02（逐字）：「V 签不直接进台账，进手稿，随 B 侧将手稿中的定理或
        # 命题收录时读到」。改前空号一律 `bad_statement_id` ⇒ F 只能等 B 登记拿到号才
        # 送得成审 ⇒ F 的交差挂在 B 的动作上。现在空号走「未在册手稿」那一支：读
        # `proof_manuscript` 指的那一份稿、三转干净就把签块盖回稿里。
        # 非空却打不成合法号仍然是 `bad_statement_id`（调用方写错了，不许折成"未在册"）。
        if not S.is_valid_id(sid) and sid:
            out["reason"] = "bad_statement_id"
            out["detail"] = (f"命题号必须是 {S.ID_DIGITS} 位十进制（旧数据里的 4 位号仍可读），"
                             f"收到 {statement_id!r}")
            return out
        # V 没有 proof_no 参数：只按稿路径从台账反查（proof_no 只在台账里有意义）。
        # 台账里还没有这一份稿（新稿/未在册）⇒ 1 仅作台账侧的缺省槽读数，不对外产出、
        # 不写进签文件；旧 `bad_proof_no` / `no_such_proof` 拒因随参数退场。
        no = self._ledger_proof_no_for_review(sid, proof_manuscript)
        out["sign_issuance"]["statement_id"] = sid
        # ---- 2026-11-28（业主裁定）：发签前先核「号那一行的稿 == 这一份稿文件」-------
        #
        # 现场：`projects/ode-cdc` 的 `verify_proof(statement_id="000002",
        # proof_manuscript="manuscripts/F/f-proof-000002.md")` —— `000002` 是 concept 行
        # （无稿、proof_text 为空），而 `f-proof-000002.md` 是 `000070` 的稿；三连全成立
        # ⇒ 发出了一份 `statement_id=000002` 的签，账上 `000070` 却没有签。
        # 本闸只认「稿文件」：行上那一格记的路径必须逐字等于这一趟传的
        # `proof_manuscript`；号错了但稿路径对也拒（要钉死的是稿文件）。
        # 位置在已签短接、模型调用、任何台账写入之前 ⇒ 拒绝是零字节写。
        _ms_gate = self._statement_manuscript_gate(
            sid=sid, no=no, manuscript=str(proof_manuscript or ""))
        if _ms_gate is not None:
            out.update(_ms_gate)
            self._emit(f"verify_proof({sid})：号与稿不是同一份 —— 不审、不落签")
            return out
        # ---- 2026-11-15（D）：这个正文 sha 已经有正式颁发的签 ⇒ 不重复买同一份判定 ----
        #
        # 现场（`temp/analysis/10-concurrency-budget.md` §3/§4）：同一份 `f-proof-000001.md`
        # 被两条送审路径各判一遍 —— 2 趟 × 连判 3 转 = 6 条「成立」，签只有 1 个，第二趟
        # $0.030761 白花。旧路只认"稿上那块签"（`manuscript_sign_standing`），而正式颁发的
        # 证据是 `out/vsigns/<sha>.json`（RL1 的指针读的就是它）。
        #
        # 位置：命号/证明号判完之后、任何手稿闸与模型调用之前。`block_covers=True` 时
        # 不在这里返回 —— 那正是旧路自己会短接的那一档，读数形状一个字都不动。
        # fail-open：签文件缺失/读不出来 ⇒ found=False ⇒ 照常判（旧盘不许被当已签）。
        _short = VR.issued_sign_short_circuit(
            self.workspace_root, proof_text=str(proof_text or ""),
            manuscript_rel=str(proof_manuscript or ""))
        if _short.get("found") and not _short.get("block_covers"):
            _short_sign = dict(_short.get("sign") or {})
            out.update({
                "checked": True,
                "kind": "",
                "verdict": str(_short_sign.get("verdict") or ""),
                "proof_sha256": str(_short.get("sha") or ""),
                "signed_bit3": False,
                # 这一趟零转：没有模型调用、没有台账行。
                "review_passes": [],
                "ledger": str(_short.get("ledger") or ""),
                "verification_id": str(_short.get("verification_id") or ""),
                "issued_sign": dict(_short),
                "reason": "already_signed",
                "review_write": {
                    "written": False, "rolled_back": False,
                    "deferred_to": "filing:B", "manuscript_signed": False,
                    "filed": "not_read_by_v", "already_signed": True,
                    "reason": (str(_short.get("why") or "")
                               + " ⇒ 这一趟不重审、不调模型、不写任何东西"
                               "（稿上那一块没读到，但签文件就是正式颁发的那一份）"),
                },
                "detail": (str(_short.get("why") or "")
                           + "。这一签的载体是 `out/vsigns/<正文 sha>.json`，"
                           "不是这一趟重新判出来的结论；要重新审这一份，先改稿"
                           "（正文 sha 变了才会重新买判定）。"),
            })
            self._emit(f"verify_proof({sid or '未在册'})：这一份正文已经有签"
                       f"（{_short.get('ledger') or '签文件'}）—— 不重复判、不调模型")
            return out
        text = str(proof_text or "")
        #: 这一趟签的载体（工作区相对路径；空串 = 没有手稿）。在册那一支由参数给、
        #: 随台账行交给 `sign_statement`（签块落回同一份稿）；未在册那两支各自处理。
        manuscript_rel = ""
        #: 这一趟读到的手稿全文（六项依赖面审计要用 `## 依赖` 段；空串 = 没有稿）。
        manuscript_raw = ""
        statement_full = ""
        # ---- 2026-11-08（业主：「V 现在只对手稿负责，不该看台账了」）----------------
        #
        # 在册/未在册的分岔只看 `statement_id` 是否为空：空号走未在册四支（行为不变），
        # 非空号走手稿主路 —— 不查 `statements`。命题在不在册、第几份证明、现等级
        # 都不再是 V 的输入（业主：「第几份证明、什么等级都是 B 秘书录入时关心且需负责的」）。
        # 命题正文从稿的 `## 命题` 读，依赖面从 `## 依赖` 读，被引命题的正文与
        # 可引资格从它们各自的手稿读（`_cited_manuscripts`）。
        # ---- 2026-12-06（业主裁定 ③：「V 审接收稿文件而非文本」）----------------
        #
        # 在册那一支由 `_manuscript_gate` 挡（2026-11-04 甲）；未在册这一支改前只给
        # `proof_text` 也会去审 —— 审的是内存里一串字，签块 / 依赖面 / 按号寻址三样
        # 都没有落点，那一趟模型调用是白花的。真机里"签说 sha=… 在某份稿里、而那份稿
        # 的正文是另一段"的形状，就是这么长出来的。
        # 现在两支同一把尺：没有稿文件 ⇒ 受控拒绝，零模型调用、零台账行。
        if not str(proof_manuscript or "").strip():
            _no_ms = "proof_manuscript_required"
            out.update(checked=False, kind=_no_ms,
                       reason=V_REFUSAL_CODES[_no_ms]["reason"],
                       detail=("这一趟没有给手稿（`proof_manuscript`）"
                               + ("，只给了内联正文（`proof_text`）"
                                  if str(proof_text or "").strip() else "，也没有正文")
                               + " ⇒ 不审、不落签：V 审的是盘上那一份稿文件里的 `## 证明`，"
                                 "不审内存里的字符串。处置：把这一份正文落成按号命名的稿"
                                 "（`manuscripts/<角色>/{f,e,b}-proof-<号>.md`，三节 "
                                 "`## 命题` / `## 证明` / `## 依赖`），再带 "
                                 "`proof_manuscript=<那个路径>` 送审。"))
            self._emit(f"verify_proof({sid or '未在册'})：没有手稿文件 —— 不审、不落签")
            return out
        if not sid:
            # ---- D-34（2026-10-24）：命题还没在册时 V 的签不许丢 ------------------
            #
            # r34b 的真机现场：`statements` 0 行，V 审完判「成立」，而
            # `record_verification` 要一个合法命题号才写得出台账 ⇒ 那一签没有落点。
            # 业主的模型是"V 的签＝盖章"，盖章不该因为"那一页还没装订进册"而作废 ⇒
            # 这一档走 `verifications/pending/<sha>`，B 登记之后按同一个 sha 认领。
            # ---- 2026-11-03（业主：「E 在数值证明拿 V 签的时候流程和 F 一模一样」）----
            #
            # 未在册的穷举证明先走 E 那一支（三轮机械会审 + 收方秘书落签块），
            # 与下面 F 的散文那一支同一套（同一份手稿形状 / 同一次 `vsigns.issue` /
            # 同一个 `land_unregistered_sign`）。返回 None = 这一份不是穷举证据、
            # 或盘上没有 E 的手稿 ⇒ 退回下面两支（pending / 散文），一个字节不写。
            # 2026-11-04（业主裁定 A 甲）：B 的改写手稿若没带命题号（B 只交稿），
            # 也走「签在稿上」这一支。
            b_got = self._review_b_manuscript(
                text=text, manuscript=proof_manuscript, no=no,
                force_recheck=force_recheck)
            if b_got is not None:
                return self._finish_unregistered(out, no=no, got=b_got)
            exhaust = self._review_unregistered_exhaustion(
                text=text, manuscript=proof_manuscript, no=no)
            if exhaust is not None:
                return self._finish_unregistered(out, no=no, got=exhaust)
            pending = self._review_without_statement(text=text, no=no)
            if pending is not None:
                return self._finish_unsigned_review(out, statement_id=sid, no=no, got=pending)
            # ---- 2026-11-02 / 2026-11-05 晚（业主：「V 就不能假定有号，全签在稿上，
            #      B 侧录入时从稿拿签。这是已有口径」）----
            #
            # 未在册 + 给了手稿（或正文）⇒ 走「读稿审、签块盖回手稿」那一支。
            # 落点有两处、互不替代：签块在 `reports/(f|b|e)-proof-<数字>.md` 上，
            # 独立背书在 `verifications/pending/<正文 sha>.jsonl`（三转三行）。
            unregistered = self._review_unregistered_prose(
                text=text, manuscript=proof_manuscript, no=no,
                force_recheck=force_recheck)
            if unregistered is not None:
                return self._finish_unregistered(out, no=no, got=unregistered)
        else:
            # ---- 2026-11-04（业主裁定 甲）：命题的证明必须由一份手稿承载 ----------
            #
            # 业主逐字：「V 审在册命题时也必须给手稿（`proof_manuscript`），内联正文
            # 不再能单独过审。」签块、`## 依赖` 段、按号命名的稿这三样只在文件上有落点；
            # 内联正文是内存里的一串字，签了没有地方盖块，B 收稿时读不到依赖面。
            # 判据拆成一个具名方法 `_manuscript_gate`（反真空判据把它打桩成恒放行 ⇒
            # 老的内联那一支必须重新走通）。
            #
            # 穷举型证据（E 那一档）不走"内联正文"这条路：它的载体同样是手稿
            # （`reports/e-proof-<实验号>.md`），机械七项会审照跑，签块落回这份稿。
            manuscript_rel = str(proof_manuscript or "").strip().replace("\\", "/")
            from .. import depsection as _DS
            from .. import exhaustionreport as _ER

            _exp_rows: list = []
            try:
                if self.store is not None:
                    _exp_rows = list(self.store.rows("experiments"))
            except (StoreError, AttributeError, TypeError):
                _exp_rows = []
            if manuscript_rel:
                # 载体在手：正文以稿为准（穷举那一支的稿里 `## 证明` 就是证明栏）。
                _ms = self._registered_manuscript_body(
                    text=text, manuscript=manuscript_rel, statement_id=sid)
                #: 「这一份稿是不是这一条命题的稿」的读数（2026-11-10 稿号口径）：
                #: `matched_by=manuscript_id` = 认行上稿号；`matched_by=statement_id`
                #: + `fallback=True` = 行上没有 `manuscript_id`、退回老口径，`why` 里
                #: 写明退回理由（不许静默退回）。
                out["manuscript_identity"] = dict(_ms.get("identity") or {})
                if _ms.get("failed"):
                    out.update(checked=False,
                               kind=str(_ms.get("kind") or "manuscript_unreadable"),
                               reason=str(_ms.get("reason") or "manuscript_unreadable"),
                               detail=str(_ms.get("detail") or ""))
                    self._emit(f"verify_proof({sid})：手稿没读成 —— 不审")
                    return out
                # 2026-11-09（亲自跑通道时发现）：稿是正文的权威。改前只在
                # 调用方没给 `proof_text` 时才取稿里那一节 ⇒ 给了正文（哪怕内容
                # 一样、只差前后换行）时，台账那一行会记调用方那份的 sha，而签块 /
                # 签文件按稿那一节算 sha ⇒ 两者对不上：签落不到稿上、B 收录也拒
                # （实测 proof_sha256=d2e27457… 对 172e01fb…）。
                # 现在一律以稿里 `## 证明` 那一节为准；调用方给的正文只作内容核对
                # （`_manuscript_gate` 已经比过，内容不同在那一步就拒）。
                text = str(_ms.get("body") or "") or str(text or "")
                manuscript_raw = str(_ms.get("raw") or "")
                # 2026-11-08：命题正文只从稿的 `## 命题` 读（不再读 statements）。
                statement_full = _DS.statement_body(manuscript_raw)
            else:
                # 老路（内联）：参数给的正文。这一段只在 `_manuscript_gate` 被摘掉时
                # 才走得到（反真空判据打的就是它）：默认装配下 gate 立刻返回受控拒绝，
                # 一个字节都不落。
                _gate = self._manuscript_gate(
                    sid=sid, text=text, manuscript=manuscript_rel)
                if _gate is not None:
                    out.update(_gate)
                    self._emit(f"verify_proof({sid})：在册命题只给内联正文 —— 不审，不落签"
                               "（要先有手稿）")
                    return out
                if not text.strip():
                    out["reason"] = "no_proof_text"
                    out["detail"] = ("这一条没有可签的载体：既没有手稿（`proof_manuscript`），"
                                     "也没有可审的正文 ⇒ 先落一份稿再送")
                    return out
            # 2026-11-08：穷举判定只看稿里 `## 证明` 那一节的写法（V 不再看
            # statements 的证明栏，也不看稿名）。`reports/e-proof-*.md` 只说明这份稿
            # 是 E 那一族，不说明这一份正文已经是数值证据。
            _numeric = _ER.is_exhaustion_column({"proof_text": text}, _exp_rows)

            # ---- 2026-10-23 晚（业主：「E 写的报告要能落下来，且 V 也要会审这种东西」）
            #
            # 穷举型证据（证明栏第 ① 段是一份数值实验程序）不按"逐行读证明文本"审：
            # 要审的是那份程序与 E 写的 ②③ 对不对得上（程序在不在、搜索空间的数在代码里
            # 有没有着落、剪枝/对称性有没有解释、边界写没写、结论是不是穷尽、形式化那一格
            # 填的类别对不对）。判据本体只有一处：`exhaustionreport.review`；这里只负责
            # 把它的三格读数翻成一次审校（落台账、`成立` 才签第 3 位）。
            #
            # 三格里最要紧的一档是「缺材料」（会审自己的读数是
            # `checked=False`）：报告没落地（E 的 ②③ 没落成盘上那份读数）
            # 时不许判成立 —— 而业主 2026-11-01 的裁定把那一档整个取消了（V 不产出它），
            # 所以缺材料落的是没查成（`checked=False` + `reason="missing_material"`）：
            # 台账里不留行，缺哪一块逐条进 `detail`。它既不是"找到了缺陷"（不许打回 F），
            # 也不是"没找到缺陷"（不许判成立）—— 材料补齐之后重新送审。
            if _numeric:
                # ---- 2026-11-04（审计缺陷 ①）：会审对象必须是稿里那一份正文 ----------
                #
                # 改前这里 `_ER.review(statement=hit, ...)`：会审读的是 statements 上的
                # 证明栏，而签块盖的是稿里 `## 证明` 那一段 —— 真机读数（Q3b）是一份
                # 「1. 显然成立。」的稿拿到了 `已签=true`，会审的七项读的却是另一份 sha。
                # 现在会审对象显式取 `{"proof_text": text}`（与 `_review_without_statement`
                # / `_review_unregistered_exhaustion` 同一写法）：审的就是要签的那一份。
                # 稿里的正文与命题行上的那一版不同是合法的（改稿 / 第二阶段优化）——
                # 不同时审稿、签稿，命题行等 B 收录新正文时再按 sha 认领，绝不拿旧版
                # 的七项读数去给新版签字。
                _reviewed = _ER.review(workspace_root=self.workspace_root,
                                       statement={"proof_text": text},
                                       experiments=_exp_rows,
                                       # 2026-11-08：程序路径不在证明栏里了，会审要钉到
                                       # 这份稿自己那条实验（稿名里那个实验号）。
                                       experiment_id=_ER.experiment_id_of_manuscript(self.workspace_root, manuscript_rel))
                out["kind"] = "numeric_evidence"
                out["exhaustion_review"] = dict(_reviewed)
                out["signer"] = str(_reviewed.get("signed_by") or "")
                out["proof_authors"] = list(_reviewed.get("proof_authors") or [])
                out["report_path"] = str(_reviewed.get("report_path") or "")
                self._emit(
                    f"verify_proof({sid})：穷举型证据会审 ⇒ {_reviewed.get('verdict')}"
                    f"（{len(_reviewed.get('checks') or [])} 项检查，"
                    f"缺材料 {_reviewed.get('missing') or []}）")
                _text_for_ledger = text
                # 业主 2026-10-29：穷举型证据这一路也走同一对秘书判定（B 段 / A 段）。
                # 这一路的"回复"没有模型原文（会审是机械的七项核对）⇒ 材料给的是
                # 会审自己的结论那一句，而不是 F 的证明正文（I12 同一条纪律）。
                _n_verdict = _ER.verdict_of(_reviewed)
                _missing = [str(m) for m in (_reviewed.get("missing") or [])]
                _missing_detail = missing_material_detail(_n_verdict, _missing)
                if _missing_detail:
                    # ---- 缺材料 ⇒ 没查成（业主 2026-11-01：不存在「看不出来」这一档）----
                    #
                    # 会审本身跑完了（七项逐项有读数），但盘上缺了该有的那一块：这既不是
                    # "找到了缺陷"（不许打回 F），也不是"没找到缺陷"（不许判成立）。
                    # 诚实的那一格只有"没查成"：`checked=False` + 明确 reason，台账里不留行
                    # （留一行会把"没查成"冒充成"审过了"）。缺哪一块逐条进 detail。
                    #
                    # 判据与文案都在 `missing_material_detail` 里：未在册那一支
                    # （`_review_without_statement`）用同一处 —— 两支必须同一条，
                    # 否则其中一支漏掉时"缺材料 ⇒ 成立"就会从那一支漏出来（P0-1）。
                    out["checked"] = False
                    out["reason"] = MISSING_MATERIAL_REASON
                    out["detail"] = _missing_detail
                    self._emit(f"verify_proof({sid})：穷举会审缺材料 —— 没查成，不落台账行"
                               f"（{_missing}）")
                    return out
                # 业主 2026-10-29：穷举型证据这一路也走同一对秘书判定（B 段 / A 段）。
                # 这一路的"回复"没有模型原文（会审是机械的七项核对）⇒ 材料给的是
                # 会审自己的结论那一句，而不是 F 的证明正文（I12 同一条纪律）。
                _n_reply = (f"穷举型证据会审：结论 {_n_verdict.get('verdict')!r}"
                            f"（{len(_reviewed.get('checks') or [])} 项检查，"
                            f"缺材料 {_missing}）")
                #: p247：穷举这一档没有模型原文（会审是机械的七项核对）—— 轴由机械会审
                #: 自己的两态读数给（`VERDICT_OK` ⇒ clean / `VERDICT_BAD` ⇒ fault），
                #: 写成与秘书判定同形的 `secretary_judge`（`source=exhaustion_report`）。
                #: 这不是按 V 的判词字面定轴：这一格的 `verdict` 就是会审的机械结论本身。
                _n_word = str(_n_verdict.get("verdict") or "")
                _n_axis = ("clean" if _n_word == str(_ER.VERDICT_OK)
                           else ("fault" if _n_word == str(_ER.VERDICT_BAD) else ""))
                _n_judge = {
                    "checked": bool(_n_axis), "axis": _n_axis, "decision": _n_word,
                    "reason": str(_reviewed.get("why") or _reviewed.get("reason") or ""),
                    "basis": [f"exhaustion_report={_n_word}"],
                    "source": "exhaustion_report",
                    "defect_step": _n_verdict.get("defect_step"),
                }
                # D3 批 2：穷举这一支的轴由机械会审给（不经秘书），但它同样"每一行都写"
                # 四个类别格 —— 机械会审判 fault 时按 math 兜底（它是证明层面的缺陷）。
                # 不写这一格的新行会被读成老行（`legacy_*`），读数口径就分家了。
                _n_judge = _write_fault_cell(_n_judge, _n_verdict)
                out["secretary_judge"] = dict(_n_judge)
                _producer_hint, _producer_code, _producer_name = self._producer_context()
                # 2026-12-10（业主：「V 侧根据待审的稿件类型判断该怎么审、审几趟」）：
                # 在册穷举这一支的计划显式落在这一趟的台账行上（`reviewplan` 是唯一
                # 产生口）；签发与读侧都按这一格判"计划几趟 / 实际几趟"。
                _n_plan = _RP.plan(_RP.KIND_EXHAUSTION)
                try:
                    _row = VR.record_verification(
                        self.workspace_root, statement_id=sid,
                        proof_text=_text_for_ledger,
                        verdict=_n_verdict, verifier=self.actor,
                        submission_id=str(self.cfg.get("submission_id") or ""),
                        store=self.store, proof_no=no,
                        # D-34：这一签审的对象是 E 那份报告（它的字节 sha256 与相对路径）。
                        # 记进台账之后，B 的入库闸就能"按对象内容找签"（B 的报告是目录，
                        # 索引里那四格写的就是这一份），于是"谁先谁后"不再重要。
                        object_sha256=str(_reviewed.get("report_sha256") or ""),
                        object_path=str(_reviewed.get("report_path") or ""),
                        # 2026-11-04（甲）：签的载体是这份 e-proof 稿；`sign_statement`
                        # 从台账行上读它，把签块落回同一份稿（`vsigns.land`）。
                        manuscript=manuscript_rel,
                        # 甲（2026-11-11）：产出方只由路径族判；名册那只作对账。
                        producer_path=str(manuscript_rel or ""),
                        producer_code=_producer_code, roster_role=_producer_hint,
                        producer_name=_producer_name,
                        secretary_judge=_n_judge,
                        # 穷举型证据是机械七项核对（不走上文的散文连判）：这一格按
                        # "这一趟的第 1 轮"如实记；签发由系统计数现数（E 的 need=1）。
                        review_pass=1, review_call=review_call,
                        #: 2026-11-17（业主）：E 这一档的过审门槛是 1（实验侧报告不承重，
                        #: 承重的是程序），这一趟只判一轮是合法形态。显式登记
                        #: `review_scope=single_round`，读侧（`sign_counting`）据此按
                        #: E 的 need=1 数、并把机械行整组只算 1 轮 —— 它不会被读成
                        #: "三轮"，也不会被 legacy 尾数拼成三轮。
                        review_scope="single_round",
                        #: 2026-12-10：V 这一趟的计划（稿件类型 → 审法 / 趟数）随行落盘。
                        #: 读侧（`review_standing` / `sign_counting`）按它判"达成没有"，
                        #: 不再拿外层常数 3 去套一份计划 1 趟的签。
                        review_plan=_n_plan,
                        # 业主 2026-10-29 追加口径：V 只落台账，翻位交给秘书。
                        flip=False)
                except Exception as exc:  # noqa: BLE001 —— 台账写口的任何异常都落成红读数
                    # 2026-11-05（D4）：改前只收 `VerificationError` / `OSError`，别的异常
                    # 会「穿透 `verify_proof`」（真跑 `ws-vacuum2` 的 `RuntimeError`）—— 调用方
                    # 拿到的是一次崩溃而不是一条读数。三态纪律：写口自己坏了也是「这一格
                    # 没查成」，异常类型与原话必须能被人读到，不许穿透。
                    out["checked"] = False
                    out["reason"] = "ledger_unwritable"
                    out["detail"] = (f"台账写不进去（{type(exc).__name__}: {exc}）⇒ "
                                     "这一格没查成（不落台账、不改位、必须重签）")
                    self._emit(f"verify_proof({sid})：台账写不进去 —— 会审没落地")
                    return out
                _n_word = str(_n_verdict.get("verdict") or "")
                _n_axis = str(_n_judge.get("axis") or "")
                _n_judged = bool(_n_judge.get("checked"))
                if _n_word == "成立" and _n_judged and _n_axis == "clean":
                    # 只有"判过了、没问题、结论成立"这一档才问"这一签发不发"。
                    _n_issuance = self._decide_sign_issuance(sid, _text_for_ledger, no,
                                                             _n_verdict, row=_row,
                                                             review_call=review_call)
                else:
                    # 其余那一档一律不发签，读数由 `_terminal_issuance` 给（与逐行走查
                    # 那条链同一套判据：verdict 先行，其次 fault，最后才是没查成）。
                    _n_issuance = self._terminal_issuance(
                        sid, no, text=_text_for_ledger, row=_row,
                        judgment=_n_judge, verdict=_n_verdict)
                out["sign_issuance"] = dict(_n_issuance)
                # ---- 2026-11-16（SG1 ⑤⑥⑦）：穷举这一支也落 V 稿 / 交签好的稿 ----
                _n_v_review: dict[str, Any] = {}
                _n_signed: dict[str, Any] = {}
                if (self._v_review_should_be_written(_n_judge, _row)
                        and _row.get("checked") is not False):
                    _n_v_review = self._publish_v_review(
                        row=_row, manuscript=manuscript_rel, judgment=_n_judge,
                        verdict=_n_verdict, statement_id=sid)
                elif _n_issuance.get("issued"):
                    _n_signed = self._deliver_signed_manuscript(
                        issuance=_n_issuance, row=_row,
                        manuscript=manuscript_rel, statement_id=sid)
                if _n_word == "成立" and not _n_judged and not bool(_n_judge.get("unwired")):
                    # 秘书问不出来（这一问失败）⇒ 框架失败（业主 2026-10-30 第三次裁定
                    # 第 3 条）：终止 + checked=False + 明确 reason；不许当成 fault 打回，
                    # 也不许报"签住了"。装配缺口（unwired）不在这一支：那一档 V 的会审
                    # 确实做完了，只是没人能发这一签。
                    out["checked"] = False
                    out["reason"] = ("secretary_unjudged：会审这一转秘书问不出来"
                                     "（没查成，不是判定）")
                    out["detail"] = (
                        "穷举型证据的会审做完了、台账那一行也落了，但秘书的语义判定没查成"
                        f"（{str(_n_judge.get('reason') or '没有给理由')[:300]}）⇒ 这一签不发，"
                        "这一趟到此为止。处置：核对 V 的秘书装配与模型缝"
                        "（`secretary.for_role_wired(\"V\", ...)`），判定接上之后重签。"
                        "这一档不是「有毛病」——不许按缺陷打回 F。")
                    self._emit(f"verify_proof({sid})：会审这一转秘书没查成"
                               f"（{str(_n_judge.get('reason') or '没有给理由')[:120]}）")
                    return out
                return self._finish_numeric(out, statement_id=sid, no=no, row=_row,
                                            reviewed=_reviewed,
                                            v_review=_n_v_review,
                                            signed_delivery=_n_signed)
            # 走到这里：在册的散文证明。`text` 在更早处已经按载体归一（给了稿就是
            # 稿里 `## 证明` 那一节，`manuscript_rel` 非空；只有反真空判据 d 把
            # `_manuscript_gate` 摘掉时才是内联正文）。正文与稿的对 sha 也在那里做过，
            # 这里不再读第二遍、也不与 `statements` 上那一份比（手稿正是"新写/改后"
            # 的那一版，在册那一版可能还空着或不同）。
        if not text.strip():
            out["reason"] = "no_proof_text"
            out["detail"] = ("这一条没有可签的载体：既没有手稿（`proof_manuscript`），"
                             "也没有可审的正文 ⇒ 先落一份稿再送（`manuscripts/<角色>/…` 或 "
                             "`notes/…` 皆可，三节 `## 命题` / `## 证明` / `## 依赖`）")
            return out

        # ---- 2026-11-08：稿上已经签过的不再送审 ---------------------------------
        #
        # 判据只看手稿（`vsigns.manuscript_sign_standing`：签块盖住的就是这一份正文）。
        # 不再读命题行的第 3 位 —— V 不读台账之后，"已签"是稿上的事实，不是册里的缓存。
        # 三样读数照旧：`checked=True` / `review_passes=[]` / `reason="already_signed"`。
        # `signed_bit3` 在这里恒为 False：这一趟没有翻任何命题位（签在稿上，B 收录时认）。
        _sign_block: dict[str, Any] = {}
        if manuscript_raw:
            from .. import vsigns as _VS

            _sign_block = dict(_VS.manuscript_sign_standing(
                manuscript_raw, proof_sha=_PR.proof_sha(text),
                manuscript_path=manuscript_rel,
                root=self.workspace_root) or {})
        if str(_sign_block.get("state") or "") == "signed":
            # 这一趟没有新判任何事，但"那一签当时读到了什么"必须照得出来：引用材料
            # 从手稿现读，逐条引用结论 / findings / 引用闸回放签住的那一行台账。
            # 为什么必须回放：读者手上的返回值不许比真身更空 —— 空 `citation_checks`
            # 会让"核过、有一条 weaker"与"没有引用"在读数上长得一样。
            # 回放不是现造：来源只有盘上那一行，找不到就照实说找不到。
            from .. import depsection as _DS

            signed_row = _ledger_row_for_sha(self.workspace_root, sid, _PR.proof_sha(text))
            signed_id = str(signed_row.get("verification_id") or "")
            # ---- 2026-12-09（069）：稿上已签 ≠ 这一签已经记在这个号名下 -------------
            #
            # 现场：稿头写着「已签=true；连续=3/3；正文sha=ab82ef…」，而这一版的三票
            # 住在 `verifications/pending/<sha>.jsonl`（命题还没在册时审的），编号台账
            # 只有更早的两行。归前这里直接回 already_signed（零行、verification_id=""）
            # ⇒ 编号台账永远拿不到"这一版 3/3"的行。现在先按正文 sha 找 pending 那一签：
            # 找得到、认得领、签得住 ⇒ 按号记一行（不是重判）；找不到 ⇒ 仍 already_signed
            # （不凭稿上那一行字造台账行 —— 块只是渲染视图）。
            #
            # ---- 2026-12-10（063）：判据问的是编号台账，不是合并视图 ------------------
            #
            # 上面那个 `signed_id` 取自 `_ledger_row_for_sha`，而它经 `list_verifications`
            # 读、会把已认领给这条命题的 pending 行并进来。于是真机 063 的半状态被它
            # 读成"已覆盖"：pending 三票（u-000007/8/9）在 14:33:31 已被认领给 000063，
            # 编号台账仍只有 v-000001/000002 ⇒ `signed_id=u-000009` ⇒ 这一支被跳过 ⇒
            # 编号台账永远没有 v-000003/4/5 ⇒ B 的 `statement_scope_gate` 看到 v-000002
            # （命题层 fault）仍 blocked ⇒ 收录被拒。
            #
            # 认领回答"这一签归谁"，编号台账回答"这一版记没记进这个号下"：两个问题。
            # 所以这一支的判据是 `VR.numbered_ledger_row_for_sha`（只读顶层那一份，
            # 不并 pending）。合并视图那一口照旧留着 —— 它是下面回放那一签的读数来源，
            # 不是这一问的判据。
            _numbered_row = VR.numbered_ledger_row_for_sha(
                self.workspace_root, sid, _PR.proof_sha(text))
            if not _numbered_row:
                _claimed = self._claim_signed_for_statement(
                    sid=sid, no=no, text=text, manuscript=manuscript_rel,
                    block=_sign_block, defect_scope=defect_scope)
                if _claimed is not None:
                    out.update(_claimed)
                    self._emit(f"verify_proof({sid})：稿上那一签没有编号台账覆盖行 —— "
                               + ("按号记账并认领 pending 那一签"
                                  if _claimed.get("reason") == "sign_claimed"
                                  else str(_claimed.get("detail") or "没查成")[:120]))
                    return out
            # ---- 2026-12-09（069）：撤回命题层归类不被「稿上已签」挡住（闸的 2b）-----
            #
            # 闸的 2b 出路原文是「这次送审自己带 `defect_scope=proof|style` 就是撤回
            # 信号」，而 `verify_proof` 在稿上已签处先短接 ⇒ 命题已签那一档根本走不到
            # 闸。现在这一档照落一行撤回声明（轴留空：它不是 clean / fault 判定，不改
            # 连续次数、不制造签后 fault），签块一个字节都不动。
            _scope_here = _retracting_scope(defect_scope)
            if _scope_here:
                _retracted = self._retract_statement_scope(
                    sid=sid, no=no, text=text, manuscript=manuscript_rel,
                    block=_sign_block, signed_row=signed_row,
                    defect_scope=_scope_here)
                if _retracted is not None:
                    out.update(_retracted)
                    self._emit(f"verify_proof({sid})：稿上已签，按 defect_scope="
                               f"{_scope_here} 记一行撤回归类（闸的 2b）")
                    return out
            _deps = _DS.parse_dependency_section(manuscript_raw)
            _cited = _cited_manuscripts(self.workspace_root, _deps.get("rows") or [], store=self.store)
            citations, citations_problem = _citation_material(
                rel=manuscript_rel, deps=_deps, cited=_cited, proof_no=no)
            for item in citations:
                # 可引判据走可打桩的那一格（`_citation_admissibility`，与循环里同一处）。
                # 概念 / 定义已经由 `depsection` 的唯一判据判过（`dependency_ok`）：
                # 它们没有等级轴，不许拿 `grade` 空空如也再判一次。
                if not bool(item.get("dependency_ok")):
                    item["admissible"] = bool(
                        self._citation_admissibility(item.get("grade") or ""))
            # 引用闸也是纯函数（`citation_gate`）：台账只在"这一档没查成"时存那一格
            # （`problem` 非空，见 `record_verification`），其余情况按行上的逐条结论现算
            # —— 两处读法必须与循环里那一趟相同，否则回放出来的闸与那一签当时的闸不同。
            replayed_checks = list(signed_row.get("citation_checks") or [])
            stored_gate = signed_row.get("citation_gate")
            if isinstance(stored_gate, Mapping) and stored_gate:
                replayed_gate = dict(stored_gate)
            else:
                replayed_gate = VR.citation_gate(
                    replayed_checks,
                    problem=str(citations_problem if not signed_row else ""))
            out.update({
                "checked": True,
                "kind": "proof_manuscript_signed",
                "signed_bit3": False,
                # 稿上那一格是这一趟唯一可报的"签"；命题位没有翻（B 收录时认）。
                "review_write": {
                    "written": False, "rolled_back": False, "deferred_to": "filing:B",
                    "manuscript_signed": True,
                    "filed": "not_read_by_v",
                    "reason": ("这一份正文在稿上已经签过；命题行由 B 收录时按正文 sha 认领"
                               "（V 不读、也不写 statements）"),
                },
                "bits": {},
                "reviewed_by": {},
                "verification_id": signed_id,
                "verdict": (VR.read_verdict(signed_row)
                            or str(_sign_block.get("verdict") or "")),
                "defect_step": signed_row.get("defect_step"),
                "findings": list(signed_row.get("findings") or []),
                "unresolved_errors": int(signed_row.get("unresolved_errors") or 0),
                "proof_sha256": str(_sign_block.get("proof_sha256") or _PR.proof_sha(text)),
                "proof_chars": int(signed_row.get("proof_chars") or len(text)),
                "citations": citations,
                "citation_checks": replayed_checks,
                "citation_gate": replayed_gate,
                "ledger": (f"{VR.VERIFICATIONS_DIR}/{sid}.jsonl#{signed_id}"
                           if signed_id else ""),
                # 这一趟一转都没判：读侧不许把它读成"判过、没问题"，也不许读成"没判过
                # 所以还要再审"—— 短接这件事由 `reason` 说。
                "review_passes": [],
                "reason": "already_signed",
                "detail": (f"命题 {sid} 的 {VR.proof_label(sid, no)} 在稿"
                           f"`{manuscript_rel}` 上已经签过（连续 "
                           f"{_sign_block.get('streak')}/{_sign_block.get('need')} 成立，"
                           f"正文 sha {str(_sign_block.get('proof_sha256') or '')[:12]}…）"
                           "⇒ 这一趟没有可做的审校：不再重复审、不落新台账行、不问模型。"
                           "上面那些引用核实与 findings 是那一签留下的读数，不是这一趟新判的"
                           f"（台账那一行：{VR.VERIFICATIONS_DIR}/{sid}.jsonl"
                           f"#{signed_id or '?'}）。"
                           "这一份签已经落在稿上；命题行的第 3 位与等级由 B 收录时"
                           "按正文 sha 认领/现算（V 不写 statements）。"
                           + ("这一趟的依赖面读不出来，引用材料这一格没取成："
                              f"{citations_problem}；" if citations_problem else "")
                           + ("台账里没找到那一签的原文 ⇒ 逐条引用结论与 findings "
                              "取不到（那不是「核过、没有引用」）。"
                              if signed_id and not signed_row else "")
                           + (f"引用核实那一档的读数：{replayed_gate.get('why')}"
                              if replayed_gate.get("why") else "")
                           + "要重新审这一份已经签过的证明，先改稿（正文 sha 变了就不短接）。"),
            })
            self._emit(f"verify_proof({sid})：{VR.proof_label(sid, no)} 这一份正文在稿上已经"
                       f"签过了（连续 {_sign_block.get('streak')}/{_sign_block.get('need')}）"
                       "—— 不再重复审，不落新台账行、不问模型")
            return out

        # ---- 2026-11-06（业主裁定 3 的准确含义）：打回站住 —— 同一份正文不再起转 ------
        #
        # 业主逐字：「一次判有毛病时应该立即打回，不再起转，等下一次提交时重新从 0 转计数」。
        # 上一格管"已经签过的"，这一格管对称的那一档：这一份正文已经被打回过。
        #
        # 现场（`R-mk-infinite-94` 的 000034：v1 clean / v2 fault / v3–v5 clean 签上）与
        # 判据见 :func:`_rejection_stands` 的 docstring。
        #
        # 所以这里与 `already_signed` 同形：不问模型、不落台账行、不签发，把"打回站住"
        # 作为这一趟的结论报回去（`checked=True`：查过了，结论是这一份仍是打回状态）。
        # 下一次真正的提交是 F 改稿之后（正文 sha 变了）—— 那一趟从 0 起数，三转
        # clean 照旧发签（`agent_v.core` 的连判循环一个字都不用改）。
        #
        # 幂等与范围：判据只读台账（`review_standing` 只看这一份正文的覆盖集），
        # 命题不在册 / 台账没有这一份 ⇒ `unsigned`，这一格不触发；`unreadable`（台账读
        # 不出来）也不触发（那是"没查成"，不许折成"打回"）。
        standing = VR.review_standing(self.workspace_root, statement_id=sid,
                                      proof_text=text, proof_no=no)
        # D3 批 2：打回站住的判据按类别分叉 —— `procedural` / `style` 不锁 sha
        # （同一份正文可以原样再送），其余照旧。类别只从台账上那一行读，且只认
        # `source="row"` 的新行；旧行（`legacy_*`）默认不解锁（业主裁定 ⑤）。
        _stands_kind = _rejection_fault_kind(self.workspace_root, standing)
        if _rejection_stands(standing, fault_kind=_stands_kind):
            _obj_id = str(standing.get("verification_id") or "")
            _obj_ref = (f"{standing.get('ledger') or VR.VERIFICATIONS_DIR}#{_obj_id}"
                        if _obj_id else str(standing.get("ledger") or ""))
            _judge = {
                "checked": True, "axis": "fault", "decision": "",
                "reason": str(standing.get("why") or ""),
                "basis": [f"台账读数：{_obj_ref or '（没有定位）'}"],
                #: 这一格不是秘书这一次判的，是台账上那一次打回的读数（读侧口径）。
                "source": "ledger:rejected",
                #: D3 批 2：这一行自己的类别格也照写（可空）—— 读侧不分"哪一支写的"。
                "fault_kind": _stands_kind, "fault_cause": "", "report_gap": "",
            }
            out.update({
                "checked": True,
                "kind": "",
                "signed_bit3": False,
                "verdict": str(standing.get("verdict") or ""),
                "proof_sha256": str(standing.get("sha") or _PR.proof_sha(text)),
                "proof_chars": len(text),
                # 这一趟零转：一条模型调用都没花、一行台账都没落。
                "review_passes": [],
                "secretary_judge": _judge,
                "sign_issuance": self._terminal_issuance(
                    sid, no, text=text, row={}, judgment=_judge, verdict={}),
                "ledger": _obj_ref,
                "reason": f"{_obj_ref or '台账'}：打回站住（同一份正文不重复判）",
                "detail": (
                    "这一份正文已经被打回过 ⇒ 这一趟不问模型、不落台账行、不签发。"
                    "业主 2026-11-06（裁定 3）的口径：判有毛病就立刻打回、不再起新一轮，"
                    "等下一次提交时重新数 —— 同一份正文（同一个 sha）重送不会把门槛续上："
                    "那一份正文在发签之前出现过 fault，框架的累计里它仍然是终止符"
                    "（**fault 立即终止、跨送审也算**，2026-11-28 业主裁定），"
                    "所以「另一次送审攒够了门槛」不成立。"
                    f"台账读数：{str(standing.get('why') or '（没有理由）')}。"
                    "处置：按 findings / 洗过的转达改稿；改过字（正文 sha 变了）之后重送，"
                    "门槛由框架按那一份正文的秘书断言现数；签到位才算过。"
                    "这一条不是「没查成」，也不是「又签住了」：它是打回。" ),
            })
            self._emit(f"verify_proof({sid})：{VR.proof_label(sid, no)} 这一份正文已经被"
                       f"打回过（{_obj_ref or '台账里那一行'}）—— 不重复判、不落新行、"
                       "不问模型；改过字之后重送")
            return out

        # ---- CLAIM-INTEGRITY ②（2026-11-24）：命题层缺陷没改过 ⇒ 不受理这次重送 ------
        #
        # 位置在这里（「打回站住」之后、任何模型调用与台账写入之前）：
        # ① 同一份正文的重送由上面那一格先挡（它更具体：正文一个字没改）；
        # ② 这一格挡的是"改过证明、但台账上的命题原文一字不动"的重送 —— 真机现场是
        #    B 把稿里的命题句换成了更弱的一条（把坐标轴方向也算进「对角方向」），
        #    于是 V 下一趟审的是台账上没有的那条命题，而每格读数都合法；
        # ③ 判据本体在 `v_defect.statement_scope_gate`（纯读、零模型），这里只做返回形状
        #    与受控码。它读的是「最后一次把缺陷归到命题层的判定」之后、命题行有没有被
        #    真改过（`_statement_amend_history`）或 V 有没有把归类撤回（后续 clean /
        #    proof / style），或这一次送审自己带了 `defect_scope=proof|style`
        #    （2026-11-28 FIX3HOLES ②：改前那条"后续判定"的出路在带号这一侧走不通 ——
        #    落一行新判定要先过这道闸；现在 `defect_scope` 就是那条出路的显式入口）。
        if sid:
            _scope_gate = VR.statement_scope_gate(
                self.workspace_root, statement_id=sid, store=self.store,
                incoming_scope=defect_scope, audience="V")
            out["statement_scope_gate"] = dict(_scope_gate)
            if _scope_gate.get("blocked"):
                #: 两枚受控码按本文件既有写法写成字面量（`V_VERIFY_PROOF_REASONS` 的
                #: 声明由 `temp/probe_verify_tool_face.py` 从这个位置现算并双向对账）；
                #: 判据本体 `v_defect` 里另有同名常量，给判据与测试读 —— 同一对值、
                #: 一处产出点（这里）、一处声明（`V_VERIFY_PROOF_REASONS`）。
                out.update(
                    checked=False, kind="", signed_bit3=False,
                    reason=("statement_scope_ledger_unreadable"
                            if not _scope_gate.get("checked")
                            else "statement_scope_fault_unamended"),
                    detail=str(_scope_gate.get("why") or ""))
                #: 受控拒留痕（R5）：与闸-B 共用既有台账 `out/secretary/refusals.jsonl`
                #: （`refusals.record_refusal` 是唯一写口）。改前这一档只活在 V 的
                #: 本轮工具调用里，事后审计"拒了几次、哪条命题/哪份稿"要翻会话记录。
                try:
                    from .. import refusals as _RF

                    _task_id = ""
                    try:
                        from ..conductor import current_task_id as _current_task_id

                        _task_id = str(_current_task_id() or "")
                    except Exception:  # noqa: BLE001 —— 读不到挂点不妨碍留痕
                        _task_id = ""
                    _RF.record_refusal(
                        str(self.workspace_root or getattr(self.store, "root", "")
                            or ""),
                        kind=str(out.get("reason") or ""),
                        why=str(out.get("detail") or ""),
                        role="V", task_id=_task_id,
                        where="agent_v.verify_proof",
                        gate="statement_scope_gate",
                        statement_id=sid,
                        manuscript=str(manuscript_rel or ""),
                        refused_to="V")
                except Exception:  # noqa: BLE001 —— 留痕不是判据：写不进去不许改变处置
                    pass
                self._emit(f"verify_proof({sid})：上一次判定把缺陷归到命题层、而命题"
                           "之后没改过 —— 这一趟不受理（不调模型、不落台账行、不签发）")
                return out

        # ---- A1 的位置说明（2026-11-28，fixvidem）--------------------------------
        #
        # 在册这一支不需要新短路：同一份正文的「成立」由上面的 `already_signed` 挡、
        # 「有毛病」由 `_rejection_stands` 挡（`review_standing` 只对在册命题读台账）。
        # 缺的是「未在册」那一支：pending 台账按正文 sha 分文件，却没有任何一处拿它
        # 短路 —— 真机 35 次重复判里有 31 次落在这一档（`p12_novelty.py`）。所以 A1
        # 的入口在 `_review_unregistered_prose`（模型调用之前），不在这里。
        # 这样也保住了 `test_v_rejection_stands_for_the_same_body` 的反真空：把
        # `_rejection_stands` 摘掉时，在册那一支必须真的重新起转（不许被第二道短路
        # 悄悄接住，否则那条反真空就不再量它声称要量的东西）。

        # ---- 引用核实的材料（业主 2026-10-26：V 要核 F 的引用，而 F 的引用不是逐字引文）----
        #
        # 2026-11-08（V 只对手稿负责）：这一份材料从手稿的 `## 依赖` 与被引命题
        # 各自的手稿现读（`_cited_manuscripts`），不再读 `dependencies` / `statements`。
        # 每一条仍然给三样：F 在依赖段里写的那句原话、被引命题手稿的 `## 命题` 摘要、
        # 以及"那份稿上有没有盖住现行正文的 V 签"（可引资格；pre_theorem ⇔ 有 V 签）。
        # 不给编号了事：只给编号，V 核不出"F 是不是这么用的、这条够不够格被引"。
        #
        # 2026-10-30 起这一份材料是"三转共用"的：同一份正文 ⇒ 依赖行与被引命题摘要不会
        # 因为"第几次读"而变。每一转各自去读一遍盘只会多三次 IO，还会让三转的审阅对象
        # 有可能不同 —— 那正好把"同一份证明的连续三次判断"悄悄变成"三份不同东西的判断"。
        _deps = _DS.parse_dependency_section(manuscript_raw)
        _cited = _cited_manuscripts(self.workspace_root, _deps.get("rows") or [], store=self.store)
        citations, citations_problem = _citation_material(
            rel=manuscript_rel, deps=_deps, cited=_cited, proof_no=no)
        for item in citations:
            # 可引判据走可打桩的那一格（`_citation_admissibility`），材料里存的是它的答案。
            # 概念 / 定义已由 `depsection` 的唯一判据给出 `dependency_ok`：它们没有
            # 等级轴（`grade` 恒为空），不许在这里拿命题门槛再判一次（那正是 R1 的病理）。
            if not bool(item.get("dependency_ok")):
                item["admissible"] = bool(self._citation_admissibility(item.get("grade") or ""))
        out["citations"] = citations
        facts = str(readonly_facts or "") or _manuscript_facts(
            manuscript_rel, manuscript_raw, _deps, block=_sign_block)
        # 2026-12-18：概念/定义的良定义证明走专用审阅镜头（从台账只读 kind 作路由，
        # 不读等级/状态；V 仍只对手稿负责）。其余 kind 的提示词逐字不变。
        _review_kind = ""
        try:
            if self.store is not None and str(sid or ""):
                for _row_k in self.store.rows("statements"):
                    if str(_row_k.get("stmt_id") or "") == str(sid):
                        _k = str(_row_k.get("kind") or "")
                        _review_kind = _k if _k in ("concept", "definition") else ""
                        break
        except Exception:  # noqa: BLE001 —— 读不到 kind 只是少这一镜头，不挡审阅
            _review_kind = ""
        prompt = VR.cold_start_prompt(statement_full or f"（命题 {sid} 的正文没读到）",
                                      text, readonly_facts=facts, citations=citations,
                                      citations_problem=citations_problem,
                                      review_kind=_review_kind)

        # ---- 业主 2026-10-30 的两次裁定：一次调用里连着判，终局只有两种 ----
        #
        # 循环的每一转都是一次真的模型调用 + 一行台账 + 一次秘书判定，三件事一件都不许省：
        # 省了模型调用就成了"把同一份结论抄三遍"（那不是连续三次判断，是一次判断数三下）；
        # 省了台账行，连续次数就没有来源；省了秘书判定，就等于 V 自己发签（2026-10-29 已收回）。
        #
        # 停的两条（业主第二次裁定的逐字：「连判里面如果判出一回秘书
        # 语义分析认为是『有毛病』的，则直接打回了，连判终止」）：
        # ① 签上：秘书已经决定签发（`issue`）。"判了签发却没落盘"是装配问题，再判几转也变不
        #    出一张签 ⇒ 一并停，并让 `issued` 如实说没落地；
        # ② 打回：秘书判 fault（有毛病），或这一签的结论不是「成立」。
        #    那一转就是终局：缺陷已经点名，这一行的读数就是打回给 F 的那一条
        #    （fault 那一档随台账行带上洗过的转达）。
        #    不再多问一转 —— 多问等于"再给一次机会"，而业主的口径是"直接打回"。
        #
        # 上界动态等于门槛（`review_pass_bound()` 现读）：跑满门槛时 clean 那一档必然攒够
        # 门槛票，于是"要么签、要么打回"必然命中。跑完两头都没有 ⇒ 内部不一致（见下）。
        need = review_pass_bound()
        #: 这一趟是同一份稿、同一份正文的第几次送审（只加读数；读不到给 None）。
        #: 不参与任何判定：签不签仍只看秘书断言的连续计数。落点：每一行台账的
        #: `submission_round`（`v_ledger_write.record_verification` 条件写入）。
        submission_round = _submission_round_no(
            self.workspace_root, text=text, manuscript=manuscript_rel,
            current_call=review_call)
        #: 依赖面的机械审计（业主 2026-11-06：V 是第一道）：算一次、三转共用。
        dependency_audit = self._dependency_audit(manuscript_raw, _cited)
        passes: list[dict[str, Any]] = []
        last: dict[str, Any] = {}
        #: 终局是哪一种："" = 循环跑完还没命中终局（= 内部不一致）/ signed / rejected /
        #: gate（结论成立、但这一行自己签不住：引用核实挡签或还有未解决的 error）/
        #: unjudged（秘书这一问没查成）/ ledger（台账那一行没落地）。
        #:
        #: `rejected` 是"打回"那一个终局（2026-11-06 业主裁定 3）：秘书判 fault ⇒
        #: 这一转就是终局、立刻打回，不再起转。改前这个值叫 `fault`——同一种结局在
        #: 未在册两支里叫 `rejected`，在在册这一支叫 `fault`，读的人要按分支猜名字；
        #: 现在三支同一个词（`_review_unregistered_prose` / `_review_exhaustion_rounds`）。
        #:
        #: 判的次序（2026-11-01 修，`draft/165` 取证 D）：结局（rejected）→
        #: 签不签得动（gate）→ 签上了没有（signed）→ 没查成（unjudged）；台账那一档最先判。
        #: 别把 gate 移回结局之前：`row_signable` 蕴含"结论成立"，移回去就会再把
        #: "有毛病"吞成"成立但签不住"（`tests/test_v_terminal_says_what_happened.py` 的 s3c 钉着）。
        stopped = ""
        stop_why = ""
        #: 并发 fault 的时序读数（只在 `blocked_by_fault` 那一支写）：
        #: 这一转起跑在 fault 落盘之前 ⇒ 它在 fault 落盘时已经在飞，跑完才被发签闸拦住。
        #: 它不改判定（仍然不发签），只让"多花的这一转"可追溯。
        fault_in_flight: dict[str, Any] = {}
        #: 这一趟送审内的连续 clean 次数（2026-11-06 业主裁定 3 的准确含义：真计数）。
        #:
        #: 它不是轮号：只有"这一转的秘书轴是 clean 且这一行自己签得住"才 +1，任何别的
        #: 一转一律归零。改前这里是 `pass_no if axis == "clean" else 0`（= 拿轮号当连续数）
        #: —— 那个形状只在"fault 必然 break"的巧合下才是对的；一旦哪一转没断，
        #: 它会把"清零之后的第 3 轮"直接读成 3/3（正是业主否掉的"清零后接着攒"）。
        streak = 0
        for pass_no in range(1, need + 1):
            #: 这一转的起跑时刻（台账行 `at` 是它跑完落行的那一刻）：两格都在轮内，
            #: 与并发 fault 的 `at` 一比就能说清"fault 到的时候它已经起飞了没有"。
            pass_started_at = S.now_iso()
            once = self._review_pass(sid=sid, text=text, no=no, prompt=prompt,
                                     citations=citations,
                                     citations_problem=citations_problem,
                                     pass_no=pass_no, review_call=review_call,
                                     manuscript=manuscript_rel,
                                     submission_round=submission_round,
                                     dependency_audit=dependency_audit)
            if not once.get("ok"):
                # 这一转没查成（没接线 / 结论不合法 / 台账写不进去）。已经读到的读数
                # 照改前的顺序摊回返回值：秘书判定与引用核实在改前也是先落再写的，
                # 于是"没查成"那几条路上它们照样读得出来。
                if once.get("judgment"):
                    out["secretary_judge"] = dict(once["judgment"])
                if once.get("gate"):
                    out["citation_gate"] = dict(once["gate"])
                    out["citation_checks"] = [
                        {key: c.get(key) for key in VR.CITATION_CHECK_KEYS}
                        for c in (once.get("checks") or [])]
                if once.get("wash"):
                    out["wash_v_reply"] = dict(once["wash"])
                if str(once.get("emit") or ""):
                    self._emit(str(once["emit"]))
                out["reason"] = str(once.get("reason") or "")
                out["detail"] = str(once.get("detail") or "")
                out["review_passes"] = passes
                return out
            last = once
            axis = str(once["judgment"].get("axis") or "")
            # 这一转的 streak 是这一趟送审内连到几转 clean（2026-11-02 定稿 + 2026-11-06
            # 裁定 3）：真计数 —— 只在"轴是 clean 且这一行自己签得住"时才 +1，
            # 任何别的转（fault / 没判成 / 引用挡签）一律归零。不是台账尾部跨历史的连续数
            # （那正是"跨两次送审累计"的后门），也不是轮号（那会把"清零后接着攒"读成够了）。
            streak = (streak + 1) if (axis == "clean" and VR.row_signable(once["row"])) else 0
            #: D3 批 2：这一转的类别读数（台账那一行是正本，返回值只回放它）。
            #: `kind=""` 有两种含义：clean 行（含 report_gap），或没判成 —— 两者由
            #: `axis` 分开（`axis` 为空才是没判成）。四条后果都从这两格读得出。
            _kind_reading = VR.fault_kind_of(once["row"])
            #: 2026-11-28：连续次数的正本是框架从台账现数的那一格（同一份正文、按时间
            #: 跨送审累计）；本循环自己的 `streak` 只在秘书没给计数时作读数。
            _issuance = once.get("issuance") or {}
            _fw_count = (int(_issuance.get("streak") or 0)
                         if str(_issuance.get("decided_by") or "") else streak)
            passes.append({
                "pass": pass_no,
                "axis": axis,
                "fault_kind": str(_kind_reading.get("kind") or ""),
                "fault_cause": str(_kind_reading.get("cause") or ""),
                "decision": str(once["issuance"].get("decision") or ""),
                "streak": _fw_count,
                "need": int(need),
                "streak_ok": bool(_fw_count >= int(need)),
                "issue": bool(once["issuance"].get("issue")),
                "issued": bool(once["issuance"].get("issued")),
                "verdict": str(once["row"].get("verdict") or ""),
                "verification_id": str(once["row"].get("verification_id") or ""),
                #: 同一趟送审的调用 id（三转逐字相同）。签文件里的 `passes` 按它取行，
                #: 旧台账没有这一格 ⇒ 历史形态，不参与新签判断。
                "review_call": review_call,
                #: 这一转是不是终局、是哪一种（""=不是终局）。读侧不必再从"下一转还在不在"
                #: 反推"停在哪儿"，也不用把"打回"读成"次数没到"。
                "terminal": "",
            })
            out["review_passes"] = passes
            if once["row"].get("checked") is False:
                # 台账那一行没落地（追加失败 / 被撤回）⇒ 立刻停：再判几转也攒不出一票
                # （连续次数从台账派生）。收尾那一支会报 `ledger_row_lost`，不许报"签住了"。
                stopped = "ledger"
                passes[-1]["terminal"] = stopped
                stop_why = "台账那一行没落地（必须重签）"
                break
            # ---- 先判秘书给的轴，再判"这一签签不签得动"，最后判"签上了没有" ----
            #
            # p247（业主 2026-11-06 第三次收紧）：「V 的判词只是陈述」「每一转的轴
            # （clean / fault）一律由 V 秘书做语义分析后给出」「streak / 签发只看秘书
            # 给出的轴，不看 V 自己写的那两个字」。所以这里删掉了原来的
            # `read_verdict(row) != "成立"` 那一支（它会按 V 的字面直接打回，越过秘书的
            # 语义判定），也删掉了它的 `terminal="verdict"`。现在只有：
            #   ① 秘书判 fault ⇒ 打回（terminal=rejected）；
            #   ② 轴 clean 但行局部机械闸没过（引用挡签 / 未解决 error）⇒ gate；
            #   ③ 秘书判了签发 ⇒ signed；
            #   ④ 秘书这一问没查成 ⇒ unjudged（不按字面补判）。
            # 三条必须同时成立（`tests/test_v_terminal_says_what_happened.py` 的 s3c 用 AST
            # 钉住，别只信这段注释）：gate 在结局之后、gate 在 signed 之前。
            #
            # 2026-11-06（业主裁定 3）：「一次判有毛病时应该立即打回，不再起转，等下一次
            # 提交时重新从 0 转计数」。所以 fault 这一支一判出来就 break —— 这一转就是这次
            # 送审的最后一转；连续数归零（`streak` 上面已经算了），而同一次送审绝不会
            # 再起第 4、5 转。下一次送审是一条新的 `review_call`，从 0 起数。
            if axis == "fault":
                # ---- D3 批 2（业主裁定 ③④⑥）：按类别分叉终局 ---------------------
                #
                # 打回站住（terminal="rejected"）的语义是"这份正文被认定有缺陷、
                # 改好再来"。程序性（V 自己说没逐行验证）/ 文风（依据落在不归 V 判的
                # 面上）的认定是"这份报告没写清" ⇒ 当趟仍然提前停（再跑也到不了
                # 门槛，只烧模型调用），但终局是 `terminal="report"`：
                #   · 不锁 sha（`_rejection_stands` 按 kind 放行同一 sha 再送）；
                #   · 不算票（这一行不是 clean，`is_a_vote` 为假）；
                #   · 不洗稿、不递 F（见 `_review_pass` 的 C 段与回执那一侧）。
                # 老板裁定 ③ 的读法逐字：「不当这一份正文的终局」——当趟可以提前停，
                # 真正的重试 = 同 sha 新的一趟 `review_call`，从 0 起算。
                _fault_kind = str(_kind_reading.get("kind") or "")
                if _fault_kind in ("procedural", "style"):
                    stopped = "report"
                    passes[-1]["terminal"] = stopped
                    stop_why = (
                        f"秘书判 fault 但是 {_fault_kind}（报告/依据面，不是数学缺陷）："
                        "这一趟无有效判定，不锁 sha、不洗稿、不递 F —— 同一份正文可以"
                        "原样再送（新的一趟从 0 起算）")
                    break
                stopped = "rejected"
                passes[-1]["terminal"] = stopped
                stop_why = "秘书判 fault（有毛病）：这一转就是终局，立刻打回 F（不再起转）"
                break
            if not bool(once["judgment"].get("checked")):
                # 秘书这一问没查成（没缝 / 没答上来 / 词表外 / 抛异常）：那不是判定，
                # 更不是"有毛病"。p247：这一支排在 gate 之前 —— 没有轴就没有"签不签得动"
                # 可判（`row_signable` 也返回假），必须如实报 unjudged，不许把它读成
                # "结论成立但签不住"。立刻停，读数由收尾那一支分两档给。
                stopped = "unjudged"
                passes[-1]["terminal"] = stopped
                stop_why = ("秘书这一转没判成（checked=False）：没查成，不是有毛病，"
                            "也不是没问题")
                break
            if not VR.row_signable(once["row"]):
                # ---- 结论写「成立」，但这一行自己签不住（引用核实挡签 / 未解决的 error）----
                #
                # 2026-11-01 的两态裁定把这个终局露了出来：改前"引用判不了"被改判成第三态
                # `看不出来`，于是循环按"V 的结论不是成立"那一支停；两态之后结论仍是 `成立`
                # （它没找到缺陷），挡住这一签的是引用闸，而循环此前不读它 ⇒ 三转跑完既没签、
                # 也没打回，收尾报一条假的 `internal_inconsistency`。这一支补上那个终局：
                # 立刻停，由正常收尾路径如实报"结论成立、但这一签没落地，为什么"。
                #
                # 它只接"结论成立"的行（上面两支已经把"有毛病"接走了）⇒ 下面这句
                # "结论是「成立」"是这一支自己的前提，不是替别人写的。原来那句
                # "也不是没查成"删掉了：秘书这一问没查成与"签不住"可以同时成立，
                # 那句话会对读者撒谎；"没查成"由 `secretary_judge.checked` 自己说。
                stopped = "gate"
                passes[-1]["terminal"] = stopped
                stop_why = ("这一签的结论是「成立」，但它自己签不住"
                            f"（{VR.signing_gate_problem(once['row']) or '引用核实挡签'}"
                            f"；未解决 error {int(once['row'].get('unresolved_errors') or 0)} 条）"
                            "⇒ 不签第 3 位；连判到此为止（这不是有毛病）")
                break
            if bool(once["issuance"].get("issue")):
                stopped = "signed"
                passes[-1]["terminal"] = stopped
                stop_why = ("签上了" if once["issuance"].get("issued")
                            else "秘书判了签发，但翻位没落成（落地是秘书的事）")
                break
            _blocked = once["issuance"].get("blocked_by_fault")
            if isinstance(_blocked, Mapping) and _blocked:
                # ---- 2026-11-28（业主裁定）：同一份正文发签前出现过 fault ⇒ 打回 ----
                #
                # 这一转自己的秘书断言是 clean，但这一份正文（同一稿路径 + 同一正文
                # sha）在本趟之前已经被判过「有毛病」。`sign_counting` 把 fault 当终止符
                # （跨 `review_call` 也算），于是这里不发签，并把那一轮的 finding 交回
                # 作者。改前 fault 只终止它所在那个 `review_call` 那一组，别的组里的
                # fault 既不终止也不进分组 —— 真机 `ode-cdc` 14:06:04 那份签这么发出去的。
                stopped = "rejected"
                passes[-1]["terminal"] = stopped
                stop_why = (
                    "同一份正文在发签之前已经被秘书断言判过「有毛病」（"
                    f"{_blocked.get('ledger') or _blocked.get('path') or '（没有文件）'}"
                    f" @ {_blocked.get('at') or '（没记时刻）'}"
                    f"，defect_step={_blocked.get('defect_step')}）"
                    "⇒ streak 归零、不发签，把这一轮的 finding 交回作者（打回）")
                # ---- 并发时序读数（2026-12-09）：fault 在这一转已经在飞时落盘 ----
                #
                # 现场（probe-v-rounds，`5634271d`）：同一 sha 的并发 sibling 在第三转
                # 起跑之后落了一条 fault；这一转跑完才在 `vsigns.issue` 被
                # `sign_blocked_by_fault` 拦住。没有错签，但多花了一转。差别只在时序：
                # 若 fault 在起跑之前就到，第一转就会停（省掉后两转）；若在飞，那一转
                # 不能取消。两档在返回里必须分得开 —— 否则"漏洞"与"在飞不可取消"
                # 在读数上长得一样。
                _pass_finished_at = str(once["row"].get("at") or "")
                _fault_at = str(_blocked.get("at") or "")
                _in_flight = bool(
                    pass_started_at and _fault_at and _pass_finished_at
                    and pass_started_at <= _fault_at <= _pass_finished_at)
                fault_in_flight = {
                    "in_flight": _in_flight,
                    "pass": int(pass_no),
                    "pass_started_at": pass_started_at,
                    "fault_at": _fault_at,
                    "pass_finished_at": _pass_finished_at,
                    "why": ("这一转起跑时 fault 还没落盘，跑完才被 sign_blocked_by_fault "
                            "拦住：不是 fault 之后又主动起转，是在飞的调用不能取消"
                            if _in_flight else
                            "fault 在这一转起跑之前就已在盘上（这一转不是为它起跑的）"),
                }
                passes[-1]["fault_in_flight"] = dict(fault_in_flight)
                if _in_flight:
                    stop_why += (
                        f"；这一转（第 {pass_no} 转）在 fault 落盘时已经在飞"
                        f"（起跑 {pass_started_at}、fault {_fault_at}、"
                        f"跑完 {_pass_finished_at}）—— 不是 fault 之后又起转")
                break
        # 循环之后：这一趟的读数一律取"最后那一转"（前面的每一转都在 `review_passes` 里）。
        row = dict(last.get("row") or {})
        judgment = dict(last.get("judgment") or {})
        issuance = dict(last.get("issuance") or {})
        gate = dict(last.get("gate") or VR.citation_gate([]))
        out["secretary_judge"] = judgment
        out["sign_issuance"] = issuance
        out["citation_gate"] = gate
        out["citation_checks"] = [{key: c.get(key) for key in VR.CITATION_CHECK_KEYS}
                                  for c in (last.get("checks") or [])]
        if last.get("wash"):
            out["wash_v_reply"] = dict(last["wash"])
        if stopped == "":
            # 循环跑完而既没签也没打回 ⇒ 内部不一致，不是一条终局（业主 2026-10-30 否掉的
            # 就是"次数没到"这类收尾）。`checked=False` 是"没查成"，不是"审过了"。
            out["review_passes"] = passes
            out["reason"] = "internal_inconsistency：这一趟送审跑完既没签也没打回"
            out["detail"] = (
                f"这一趟送审自己数完了（判了 {len(passes)} 次），却既没有秘书发签、也没有任何"
                "一次被秘书判出毛病 ⇒ 这是一处内部不一致（不是一条合法的终局，"
                "也不是「再判一次就好」）。两种来路：① 门槛被改成 0 或负数（一次判定都跑不了）；"
                "② 秘书在门槛已经够的那一次既不发签、也没判出问题（秘书那一侧的装配或"
                "判定异常）。处置：把门槛改回正整数，并核对 V 的秘书装配"
                "（`secretary.for_role_wired(\"V\", ...)`）之后重签。")
            self._emit(f"verify_proof({sid})：连判跑完既没签也没打回 —— 内部不一致"
                       f"（门槛 {need}，判了 {len(passes)} 转）")
            return out
        if stopped == "unjudged" and not bool(judgment.get("unwired")):
            # "秘书问不出来"那一档（业主 2026-10-30 第三次裁定第 3 条）：框架失败 ⇒
            # 整笔 `checked=False` + 明确 reason；不许当成 fault 打回，也不许说"次数没到"。
            # 与"没有判断面"（装配缺口）分开：那一档台账照落、顶层 checked 仍为真
            # （V 的审阅确实做完了），这里报的是"这一问没查成"。
            out["review_passes"] = passes
            out["checked"] = False
            out["signed_bit3"] = False
            out["bits"] = {}
            out["reason"] = ("secretary_unjudged：这一转秘书问不出来（没查成，"
                             "不是判定）")
            out["detail"] = (
                "V 的审阅这一转做完了、台账那一行也落了，但秘书的语义判定没查成"
                f"（{str(judgment.get('reason') or '没有给理由')[:300]}）⇒ 这一签不发，"
                "这一趟到此为止。处置：核对 V 的秘书装配与模型缝（"
                "`secretary.for_role_wired(\"V\", ...)`），判定接上之后重签。"
                "这一档不是「有毛病」——不许按缺陷打回 F。")
            self._emit(f"verify_proof({sid})：秘书这一转没查成（"
                       f"{str(judgment.get('reason') or '没有给理由')[:120]}）—— 没查成")
            return out
        self._emit(f"verify_proof({sid})：这一趟自己连判 {len(passes)} 次"
                   f"（停在：{stop_why}）")
        self._emit(f"verify_proof({sid})：秘书语义判定 "
                   f"{'checked' if judgment.get('checked') else 'checked=False'}"
                   f"（{judgment.get('axis') or '没判'}）"
                   f"；发签 {'发' if issuance.get('issue') else '不发'}"
                   f"（连续 {issuance.get('projected')}/{issuance.get('need')}）"
                   + (f"；翻位 {'成' if issuance.get('issued') else '没成'}"
                      if issuance.get("issue") else ""))
        writeback = dict(issuance.get("writeback") or row.get("statement_writeback") or {})
        if row.get("checked") is False:
            # 台账那一行没落地（被撤回 / 追加失败）：不许报"签住了第 3 位"。
            # 改前这里照样 `checked=True, signed_bit3=True`，而盘上 0 字节（审计第 1 条）。
            out.update({
                "checked": False,
                "review_write": writeback,
                "reason": f"ledger_row_lost：{row.get('reason') or '台账那一行没写成'}",
                "detail": (f"V 的结论是 {row.get('verdict')!r}，但台账那一行"
                           + ("被撤回" if writeback.get("rolled_back") else "没写成")
                           + " ⇒ 这一签没有落地、命题行的第 3 位也没改；"
                             "必须重签（重新走一次 verify.verify_proof），"
                             "不许把它当成「审过了」"),
            })
            self._emit(f"verify_proof({sid})：{out['reason']} —— 台账里没有这一签")
            return out
        # 2026-11-08：V 不再翻命题位（`signed_bit3` 恒 False）。这一趟的"签"只回答
        # 两件事：签的侧文件颁发了没有（`issuance.issued`）、收方秘书把九格块落回
        # 手稿了没有（`writeback.manuscript_write.written`）。命题行的第 3 位与等级
        # 由 B 收录时按正文 sha 认领 / 现算。
        _ms_write = dict(writeback.get("manuscript_write") or {})
        _manuscript_signed = bool(_ms_write.get("written") or _ms_write.get("idempotent"))
        bits: dict[str, Any] = {}
        try:
            from .. import evidencebits as EB

            bits = EB.bits_of(proof=bool(str(text or "").strip()), proof_process=text)
        except Exception as exc:  # noqa: BLE001 —— 合成失败不影响台账那一行（它已经落盘）
            self._emit(f"verify_proof({sid})：五元位合成失败（{type(exc).__name__}: {exc}）")
        self._emit(f"verify_proof({sid})：{row['verification_id']} verdict={row['verdict']} "
                   f"signed_bit3=False（签在稿上：颁发={bool(issuance.get('issued'))}，"
                   f"落块={_manuscript_signed}）")
        if _manuscript_signed:
            self._emit(f"verify_proof({sid})：{VR.proof_label(sid, no)} 的签已由收方秘书"
                       f"落回手稿（{_ms_write.get('path') or manuscript_rel}）；"
                       "命题行等 B 收录")
        elif writeback:
            self._emit(f"verify_proof({sid})：{VR.proof_label(sid, no)} 的签没落成 —— "
                       f"{writeback.get('reason') or ''}")
        # ---- D3 批 2：这一行的类别读数与"程序性/文风"那一条终局的口径 ----------
        #
        # 四个类别格在台账那一行上是正本（`secretary_judge`），这里只把同一份读数
        # 回放到返回值顶层 —— 读侧不必再拆 cell、也不必猜"这一趟停在哪一档"。
        _row_kind_reading = VR.fault_kind_of(row)
        _row_kind = str(_row_kind_reading.get("kind") or "")
        _row_cause = str(_row_kind_reading.get("cause") or "")
        if stopped == "report":
            self._emit(f"verify_proof({sid})：本轮无有效判定（{_row_kind or _row_cause}）"
                       "—— 这一份正文没有被指出数学缺陷，可原样再送同一 sha")
        out.update({
            "checked": True,
            "verification_id": row["verification_id"],
            "verdict": row["verdict"],
            "defect_step": row["defect_step"],
            "findings": row["findings"],
            "unresolved_errors": row["unresolved_errors"],
            "proof_sha256": row["proof_sha256"],
            "proof_chars": row["proof_chars"],
            # 命题位没有翻（V 不写 statements）；"签在稿上"由 `review_write` 两格说。
            "signed_bit3": False,
            "reviewed_by": {},
            "bits": bits,
            "review_write": dict(
                writeback, manuscript_signed=_manuscript_signed,
                filed="not_read_by_v",
                #: 2026-11-16（SG1）：这一趟的 V 稿与交稿读数进这一格（不新增顶层键 ——
                #: `verify.verify_proof` 的 `returns=` 在 FC-27 禁改区里）。
                v_review=dict(last.get("v_review") or {}),
                signed_delivery=dict(last.get("signed_delivery") or {})),
            "ledger": f"verifications/{sid}.jsonl#{row['verification_id']}",
            # 台账那一行是这一档的正本：返回的 citation_checks 从盘上那一行读回来
            # （它已经过 `parse_verdict` 的同一套校验、只剩那几格）。
            "citation_checks": list(row.get("citation_checks") or []),
            "reason": f"{row['verification_id']}：{row['verdict']}"
                      + ("（签在稿上；命题行由 B 收录时认领）"
                         if _manuscript_signed else "（不签：签没落成）")
                      + ("；秘书判定没查成（这一趟没有判断面）⇒ 这一签不发"
                         if stopped == "unjudged" else "")
                      + (f"；本轮无有效判定（{_row_kind or _row_cause}）："
                         "这一份正文没有被指出数学缺陷，可原样再送同一 sha"
                         "（不锁 sha、不必改稿换 sha）" if stopped == "report" else "")
                      + (f"；同一份正文在发签前已被判过「有毛病」"
                         f"（{(issuance.get('blocked_by_fault') or {}).get('ledger') or '（没有文件）'}"
                         f" @ {(issuance.get('blocked_by_fault') or {}).get('at') or '（没记时刻）'}）"
                         "⇒ streak 归零、不发签，把那一轮的 finding 交回作者（打回）"
                         if isinstance(issuance.get("blocked_by_fault"), Mapping)
                         and issuance.get("blocked_by_fault") else "")
                      # 2026-12-09：fault 落盘时这一转已经在飞 ⇒ 说清"多花的这一转"
                      # 是在飞不可取消，不是 fault 之后又主动起转（probe-v-rounds
                      # 的 `5634271d`）。时序读数取自 `review_passes[-1]`。
                      + (f"；其中第 {int(fault_in_flight.get('pass') or 0)} 转在 fault "
                         f"落盘时已经在飞（起跑 {fault_in_flight.get('pass_started_at')}、"
                         f"fault {fault_in_flight.get('fault_at')}、"
                         f"跑完 {fault_in_flight.get('pass_finished_at')}）—— "
                         "不是 fault 之后又起转，是那一转不能取消"
                         if fault_in_flight.get("in_flight") else "")
                      + (f"；引用核实挡下 {len(gate.get('blocking') or [])} 条"
                         if gate.get("blocking") else ""),
            # 引用核实那一句原话（挡签时它点名哪一条、差在哪；只有弱形式时它点名那一条）。
            "detail": str(gate.get("why") or ""),
        })
        return out

    def _reused_verdict(self, *, sid: str, text: str, no: int,
                        manuscript: str = "", force: bool = False
                        ) -> dict[str, Any] | None:
        """A1 幂等短路：同一份正文已有终局判词 ⇒ 复用那一份（零模型调用、零新台账行）。

        ## 现场（`temp/vcost` §③ / `p12_novelty.py`）

        81 次首轮判定里 35 次是「同一份正文 sha、同一判词」的重复（43%，29 次跨趟）；
        最硬的一例 `t-000303` 同一份 `ae613602286a` 在一次送审里被判 3 遍（结论全同），
        成因是上一条判词转达被截断。复用的前提是「这一次没有新输入」：正文 sha 没变、
        上一次是终局判词、且判词不是「没查成」。

        ## 判据不在这一格（唯一读口在 `v_defect.previous_judgment`）

        本方法只做返回形状：把台账那一行的结论 / findings 原样搬回，`kind` 写
        `reused_verdict`、`reason` 写 `already_judged`，`review_passes=[]`。

        ## 翻案通道（一个都不封）

        - 正文 sha 变了 ⇒ `previous_judgment` 找不到那一行 ⇒ 照旧真判；
        - 调用方显式 `force_recheck=True` ⇒ 这里直接返回 `None`；
        - 上一次是「没查成」（`checked=False` / 非终局结论 / 没有秘书轴）⇒ 不复用；
        - 程序性 / 文风 fault ⇒ 不复用（那两类不是对正文的判定，可原样再送）；
        - 台账读不出来 ⇒ 不复用（三态：读不到 ≠ 没有新输入）。
        """
        if force:
            return None
        body = str(text or "")
        if not body.strip():
            return None
        from .. import v_defect as _VD      # 惰性：与 `statement_scope_gate` 同一处依赖

        sha = _PR.proof_sha(body)
        got = _VD.previous_judgment(
            self.workspace_root, proof_sha256=sha, statement_id=sid,
            proof_no=no, manuscript=manuscript)
        if not got.get("reusable"):
            return None
        row = dict(got.get("row") or {})
        vid = str(got.get("verification_id") or "")
        ledger = str(got.get("ledger") or "")
        return {
            "checked": True,
            "kind": "reused_verdict",
            "statement_id": sid,
            "verification_id": vid,
            "verdict": str(got.get("verdict") or ""),
            "defect_step": row.get("defect_step"),
            "findings": list(got.get("findings") or []),
            "unresolved_errors": int(row.get("unresolved_errors") or 0),
            "proof_sha256": sha,
            "proof_chars": len(body),
            "signed_bit3": False,
            #: 这一趟零转：没有模型调用、没有新台账行。
            "review_passes": [],
            "secretary_judge": dict(row.get("secretary_judge") or {}),
            "ledger": ledger,
            "reason": "already_judged",
            "detail": (str(got.get("why") or "") + "。这一趟不起模型调用、不落新台账行；"
                       "要翻案：改正文（sha 变了就不短接）或调用方显式 "
                       "`force_recheck=True`；上一次是「没查成」时也照旧真判。"),
            "review_write": {
                "written": False, "rolled_back": False,
                "reason": "复用上一次判词：这一次没有新输入 ⇒ 不写新行",
                "already_judged": True, "reused_from": f"{ledger}#{vid}",
            },
        }

    def _review_pass(self, *, sid: str, text: str, no: int, prompt: str,
                     citations: list[dict[str, Any]], citations_problem: str,
                     pass_no: int, review_call: str = "",
                     manuscript: str = "",
                     submission_round: int | None = None,
                     dependency_audit: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """一份证明的一次独立审阅（业主 2026-10-30 的"连续再判"里的那一转）。

        一转做五件事，一件都不许省：
        ① 真的问一次模型（第 2 转起在提问的末尾追加"第几次"，稳定前缀一个字不动）；
        ② 把回复解析成两态结论（不合法 ⇒ 这一格"没查成"，不落台账行；历史值「看不出来」
         按「成立」收，而「判不了 / 我无法判断」这一族按「有毛病」收 —— 见
         `verifications.parse_verdict`）；
        ③ 引用核实的定稿与签字前置（与改前同一套判据，唯一实现在 `verifications`）；
        ④ 秘书的语义两档判定（B 段）＋ 判了 fault 时那一次洗稿（C 段）；
        ⑤ `record_verification(flip=False)` 落一行台账；clean 且结论是「成立」才问秘书
        发不发签（A 段），其余几档已经是终局 —— 由 `_terminal_issuance` 给一个 fail-closed
        的读数（见那个方法：这一签不许在"打回"的同一条路径上翻上位）。

        为什么这一转必须单独是一个方法：它要在 `verify_proof` 里被转三次，而"每一转都走
        同一套纪律"这件事只能有一个实现 —— 抄三遍必然漂（而漂的那一处正好会是
        "第 2 转忘了落台账"或"第 3 转跳过了秘书"）。

        2026-11-02 定稿：`pass_no` 是这一趟送审内的第几轮，`review_call` 是这一趟的
        调用 id。两格一起落进台账（`review_pass` / `review_call`）—— 门槛由
        `sign_counting` 从台账现数（同一 `review_call` 内 `review_pass=1..need` 连续
        clean）；`pass_no` 作为 `within_call` 递给秘书只是调用方自报的读数。台账尾部
        历史连续数不再参与这一趟的签发判断（业主：「不允许跨两次送审累计成功数」）。

        返回 `{"ok": True, "row": 台账行, "judgment": 秘书判定, "wash": 洗稿读数,
        "issuance": 发签决定, "gate": 引用闸, "checks": 逐条引用结论}`；
        `ok=False` 那一支只带"没查成"的三样东西（`reason` / `detail` / `emit`），
        与改前逐字相同，另外把已经读到的 `judgment` / `gate` / `checks` / `wash` 带回去
        （改前那几条路上它们也是先落进返回值再报错的）。
        """
        asked = prompt if int(pass_no) <= 1 else prompt + REVIEW_PASS_NOTE.format(n=pass_no)
        reply, problem = self._ask(asked)
        if problem:
            return {"ok": False, "reason": problem,
                    "detail": ("这次审校没有拿到合法结论 ⇒ 台账里不留行"
                               "（留一行会把「没查成」冒充成「审过了」）"),
                    "emit": f"verify_proof({sid})：没查成（{problem}）—— 不落台账行"}
        try:
            verdict = VR.parse_verdict(reply)
        except VR.VerificationError as exc:
            return {"ok": False, "reason": "unparsable",
                    "detail": f"模型输出不是合法结论：{exc}",
                    "emit": f"verify_proof({sid})：结论不合法（{exc}）—— 不落台账行"}

        # ---- 引用核实的定稿与签字前置（业主 2026-10-26 两批裁定）----
        #
        # 三条判据在这里合成一个结论：① 每一条被引命题都要有结论（缺的按 unknown 算）；
        # ② 被引命题低于 `proof_review` ⇒ inadmissible（事实，不交给模型裁量）；
        # ③ 有一条挡签的档 ⇒ 结论从「成立」改判（stronger/unrelated/inadmissible →
        #    有毛病；只有 unknown ⇒ 结论不动（它没找到缺陷），由引用闸挡住这一签）。改判的
        #    每一条都落进 findings 并点名，
        #    于是"签不成"这件事在台账里逐字可读，而不是只在返回值里说一句。
        checks = self._citation_checks(list(verdict.get("citation_checks") or []), citations)
        gate = VR.citation_gate(checks, problem=citations_problem)
        verdict = VR.apply_citation_gate(dict(verdict, citation_checks=checks), gate)
        #: 依赖面六项审计（业主 2026-11-06：V 是第一道）：机械判据并进结论 ——
        #: 不在册 / 等级不够 / 表与正文不一致 / 步号对不上 ⇒ 判「有毛病」、点名。
        verdict = merge_dependency_audit(verdict, dependency_audit)
        self._emit(f"verify_proof({sid})：引用核实 {len(checks)} 条，"
                   f"挡签 {len(gate.get('blocking') or [])} 条"
                   + (f"，弱形式 {len(gate.get('weaker') or [])} 条"
                      if gate.get("weaker") else "")
                   + ("；依赖台账读不到（这一档没查成）" if gate.get("problem") else ""))

        # ---- 业主 2026-10-29：V 不再自己发签 ----
        #
        # 追加口径逐字：「V 不再自己发签。V 只产出审稿意见；由 V 的秘书判定并落盘
        # （`Secretary.decide_sign_issuance` → 满足"连续 3 次 clean"才调
        # `verifications.sign_statement` 翻 `bits.evidence`）」。
        #
        # 于是这一转的顺序是三步，写盘的位置与改前不同：
        # ① 秘书判这段回复是哪一档（B 段；材料只给回复 + 这一签的 verdict/defect_step）；
        # ② `record_verification(flip=False)` 只落台账（正本先落，签这个事实不依赖任何人
        #    的决定；`statement_writeback.deferred_to == "secretary"`）；
        # ③ 秘书读连续次数 + 判"发不发"，判发就由它自己调 `sign_statement` 翻位。
        # 秘书不在场 / 没缝 / 没判成 ⇒ ②照落、③不翻 ⇒ 第 3 位保持空（fail-closed）。
        judgment = self._judge_v_reply(reply, verdict, no, statement_id=sid)
        # ---- p247：判 fault 而 V 没给步号 ⇒ 用秘书定出的那一步 ------------------
        #
        # 业主 2026-11-06 第三次收紧：「判 fault 而 V 没给 defect_step ⇒ 秘书定出那一步」。
        # 机械解析仍然只负责取字段（V 给了就原样用）；秘书那一问给出步号时，这一行按它写。
        if (str(judgment.get("axis") or "") == "fault"
                and verdict.get("defect_step") is None):
            _sec_step = judgment.get("defect_step")
            if isinstance(_sec_step, int) and not isinstance(_sec_step, bool):
                verdict = dict(verdict, defect_step=_sec_step)
        # ---- D3 批 2：写行前的分类归一（四个类别格 + 业主裁定 ① 的落点） ----------
        #
        # 必须在 p247 的步号填充之后：秘书定出的那一步也是"数学证据"（护栏要看得见它）。
        # 归一之后 `judgment["axis"]` 可能从 fault 翻成 clean（只缺反例尝试记录那一档）——
        # 那是裁定 ① 要求的，不是"放宽"：翻的条件是 V 的结论词写「成立」且这一转没有
        # 任何数学证据（判据见 `_write_fault_cell`）。
        judgment = _write_fault_cell(judgment, verdict)
        # C 段：秘书判"有缺陷要指出"⇒ 立刻洗一遍，把洗过的文本随台账那一行落盘。
        # 为什么在落台账之前洗：台账是追加式文件，行写下去就不能改；洗过的转达文本
        # 必须与那一签一起落（`v_rejections_digest` 从那一格读给 F）。
        # 洗不出来 ⇒ 这一格不写（"没有这一格" = 没洗过，不许写空文本冒充洗过）。
        #
        # D3 批 2：只有 math / contract 洗。程序性 / 文风不是对证明的缺陷，洗成
        # "请补哪一步"会把它冒充成一条要 F 改的意见（业主裁定 ⑥：那一类不要求作者改稿）。
        wash: dict[str, Any] = {}
        if (str(judgment.get("axis") or "") == "fault"
                and str(judgment.get("fault_kind") or "") not in ("procedural", "style")):
            wash = self._wash_v_reply(reply, verdict, no, statement_id=sid)
        row, _failed = self._write_review_row(
            sid=sid, text=text, no=no, verdict=verdict, gate=gate,
            judgment=judgment, wash=wash, pass_no=pass_no,
            review_call=review_call, manuscript=manuscript,
            submission_round=submission_round)
        if _failed:
            return _failed
        axis = str(judgment.get("axis") or "")
        # ---- 2026-11-16（SG1 ⑤⑥⑦）：判出「有毛病」⇒ 落 V 稿并交给被审者 ----------
        #
        # 判据只有一处（`_v_review_should_be_written`）："这一行是对稿的否定判定"——
        # 秘书轴 fault，或台账行 verdict=有毛病（依赖面审计 / 引用闸把 clean 折出来的）。
        # 改前只认轴 ⇒ 真机 u-000001 / u-000005 两条「有毛病」零送达（STALLFIX ②）。
        # 这一转同时是终局（下面 `_terminal_issuance` 给 issue=False），
        # 所以"同一轮里既有签又有 V 稿"在结构上不可能发生。
        v_review = (self._publish_v_review(
            row=row, manuscript=manuscript, judgment=judgment, verdict=verdict,
            statement_id=sid)
            if self._v_review_should_be_written(judgment, row)
            and row.get("checked") is not False else {})
        # ---- 2026-11-16（V 回执层退场）：这一笔只维护"重送义务"，不投判词
        #
        # 判词送达由两条既有路承担（都不依赖收件人是否醒着）：
        # ① 上面 `_publish_v_review` 的 V 稿 notice —— 判定那一刻就开在送审者名下；
        # ② `agent_loop.deliver_v_verdicts` —— 收件人下一次起跑时按台账递送。
        # 任何一条板项 / 消息落进送审者名下，`agent_loop._deliver_mailbox` 都会唤醒
        # 它；计时器返回同样是一条消息。"收件人不醒"从来不是判词送不到的原因
        # （旧 `vreceipts` 的头部诊断错了；真因是 `v-wash@` 那个幂等键）。
        #
        # 这里只落义务：有毛病 ⇒ `v-resubmit@` 工作项；干净「成立」⇒ 收口同一份
        # 证明的重送项。判据打桩的是 `_record_obligations` —— 摘掉它必须让
        # "有毛病 ⇒ 有重送项"变红。这一格失败不许带走这一签：`_review_pass` 的
        # 返回值一个字都不变（下面的键集合是判据钉住的）。
        obligation = self._record_obligations(row)
        if obligation.get("state"):
            self._emit(f"verify_proof({sid})：义务 {obligation.get('state')}"
                       f"（{obligation.get('reason') or '没有读数'}）")
        signed_delivery: dict[str, Any] = {}
        if bool(judgment.get("checked")) and axis == "clean":
            # 只有"判过了、轴是 clean"这一档才问"这一签发不发"
            # （其余几档都是终局或没查成，见 `_terminal_issuance`）。
            # p247：这里不再看 `verdict == "成立"` —— 轴只由秘书给，V 的判词只是陈述。
            # 2026-11-17：门槛由 `sign_counting` 从台账现数 —— 前两轮数不满、第三轮
            # clean 才签；"这一趟的第几轮"（`pass_no`）递给秘书只作读数。台账历史行
            # 不参与（跨送审绝不累计）。
            issuance = self._decide_sign_issuance(sid, text, no, verdict, row=row,
                                                  within_call=pass_no,
                                                  review_call=review_call)
            # ---- 2026-11-16（SG1 ②/⑦）：第三轮签上了 ⇒ 把签好的稿交出去 -------
            if issuance.get("issued"):
                signed_delivery = self._deliver_signed_manuscript(
                    issuance=issuance, row=row,
                    manuscript=manuscript or str(row.get("manuscript") or ""),
                    statement_id=sid)
        else:
            issuance = self._terminal_issuance(sid, no, text=text, row=row,
                                               judgment=judgment, verdict=verdict)
        return {"ok": True, "row": row, "judgment": judgment, "wash": wash,
                "issuance": issuance, "gate": gate, "checks": checks,
                "v_review": v_review, "signed_delivery": signed_delivery,
                "verdict": verdict}

    def _write_review_row(self, *, sid: str, text: str, no: int,
                          verdict: Mapping[str, Any], gate: Mapping[str, Any],
                          judgment: Mapping[str, Any], wash: Mapping[str, Any],
                          pass_no: int, review_call: str,
                          manuscript: str,
                          submission_round: int | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
        """把这一转落成台账那一行（写不进去只落红读数，不改别的格）。

        保证的不变式：台账写口的任何异常都被收成「没查成」的读数（`checked=False` +
        `ledger_unwritable`），绝不穿透到工具层 —— 那一层读不到「这一签没落地」这句
        话。返回 `(行, 失败读数)`；失败读数非空时调用方原样返回它（不落行、不改位、
        必须重签）。
        """
        _producer_hint, _producer_code, _producer_name = self._producer_context()
        try:
            row = VR.record_verification(self.workspace_root, statement_id=sid, proof_text=text,
                                         verdict=verdict, verifier=self.actor,
                                         submission_id=str(self.cfg.get("submission_id") or ""),
                                         store=self.store, proof_no=no,
                                         # 甲（2026-11-11）：产出方只由路径族判；
                                         # 名册里的父角色只作对账（`roster_role`）。
                                         producer_path=str(manuscript or ""),
                                         producer_code=_producer_code,
                                         roster_role=_producer_hint,
                                         producer_name=_producer_name,
                                         # 2026-11-21（SIGNMAL）：在册这一支的台账行也要记
                                         # 「被审的是盘上哪一份文件」—— 与未在册那一支同一个
                                         # 值（那份稿的字节 sha，不是正文 sha）。改前这一格
                                         # 缺 ⇒ 签文件三票的 `object_sha256` 是空串，落出一份
                                         # 格式不合格的签（真机 lp-ball-15 的 2f77e321…）。
                                         # `_manuscript_bytes_sha` 读不出来给空串 ⇒
                                         # `record_verification` 条件写入、不写坏格。
                                         object_sha256=_manuscript_bytes_sha(
                                             self.workspace_root, str(manuscript or "")),
                                         object_path=str(manuscript or ""),
                                         # `problem` 非空（依赖台账读不出来）要随行落盘：
                                         # 否则读侧只看到空的 `citation_checks`，分不开
                                         # "没查成"与"核过、没有引用"。
                                         citation_gate=gate,
                                         # B 段：两档语义判定随台账那一行落盘。
                                         secretary_judge=judgment,
                                         # C 段：洗过的转达文本（只有真洗出来时才写）。
                                         washed_relay=wash,
                                         # A 段：发签权在秘书手上 ⇒ 这一次不翻位。
                                         flip=False,
                                         review_pass=pass_no,
                                         review_call=review_call,
                                         # 2026-12-10（业主）：「按稿件类型决定怎么审、审几趟」。
                                         # 散文证明稿这一档的计划 = 连判 `SIGN_STREAK_NEED` 转；
                                         # 显式落盘，读侧按它判达成，不按外层常数猜。
                                         review_plan=_RP.plan(_RP.KIND_PROOF),
                                         # 2026-12-09（B1）：同一份稿（稿路径 + 正文 sha）
                                         # 的第几次送审。只加读数，不参与任何判定；
                                         # 读不到时是 None（条件写入 ⇒ 不写这一格）。
                                         submission_round=submission_round,
                                         # 2026-11-04（甲）：这一签的载体。落进台账行，
                                         # 秘书翻位时 `sign_statement` 从行上读到它、
                                         # 让 `vsigns.land` 把签块盖回同一份稿。
                                         manuscript=manuscript)
        except Exception as exc:  # noqa: BLE001 —— 台账写口的任何异常都落成红读数（D4）
            # 台账写不进去（坏行 / 权限 / 磁盘 / 目录 / 写口自己抛的任何异常）⇒ 这是
            # "没查成"，不是"签住了"。不接住它会让异常穿透到工具层，而那一层读不到
            # "这一签没落地"这句话（2026-11-05 D4：改前只收 VerificationError / OSError）。
            self._emit(f"verify_proof({sid})：台账写不进去（{type(exc).__name__}: {exc}）—— 没查成")
            return {}, {"ok": False, "checked": False, "reason": "ledger_unwritable",
                    "detail": (f"台账写不进去（{type(exc).__name__}: {exc}）⇒ 这一格没查成"
                               "（不落台账、不改位、必须重签）"),
                    "emit": "", "judgment": judgment, "wash": wash,
                    "gate": gate, "checks": checks}
        return row, {}


    def _record_obligations(self, row: Mapping[str, Any]) -> dict[str, Any]:
        """把这一签落成义务（重送项的开 / 收口）；投递不在这里（V 回执层已退场）。

        ## 为什么单独一个方法

        判据要能把它打桩成空转（反真空：摘掉它 ⇒ "有毛病 ⇒ 有重送项"必须变红），
        而 `verify_proof` 的返回值键集合是三条返回路径 / `returns=` 声明钉住的
        （`tests/test_tools_returns_declaration.py`）—— 义务读数因此不进返回值，
        只进一条 `_emit`。

        ## 三态

        - `opened` / `existing` / `cleared` / `closed` / `unowned`：`obligations.ensure_resubmit`
          的读数原样带出；
        - `settled` / `skipped`：干净「成立」那一档把同一份证明的重送项收口；
        - `error`：义务没落成（异常已折成读数）—— 不许带走这一签，"义务没落成"
          不是"这一份证明没毛病"。
        """
        try:
            from .. import obligations as OBL

            return OBL.record_verdict(self.store, row, at=str(row.get("at") or ""))
        except Exception as exc:  # noqa: BLE001 —— 义务失败不许带走这一签
            return {"checked": False, "state": "error",
                    "reason": f"义务没落成（{type(exc).__name__}: {exc}）"}

    def _v_review_should_be_written(self, judgment: Mapping[str, Any],
                                    row: Mapping[str, Any] | None = None) -> bool:
        """这一转要不要落 V 稿（判据："这一行是不是对稿的否定判定"）。

        两条都算否定判定，缺一就会出现真机的"零送达"：

        1. 秘书给的轴是 `fault`（V 的报告被读出缺陷）；
        2. 台账行上的 `verdict` 是「有毛病」—— 依赖面审计
           （`merge_dependency_audit`，本文件 :2586 / :3419）与引用闸
           （`apply_citation_gate`）都会把秘书轴仍是 `clean` 的结论折成「有毛病」，
           而"台账上的结论才是对稿的判词"。真机 `projects/lp-ball-8` 的
           `46857051…#u-000001`（19:39:24）与 `…u-000005`（19:53:30）正是这一档：
           行上 verdict=有毛病、轴=clean ⇒ 改前一份 V 稿都没落、F 什么也没收到。

        `row` 缺省是刻意的（旧调用点只问秘书轴那一半）：两条件里的第二条只在拿得到
        台账行时判 —— 拿不到行时按第 1 条 fail-closed，不因为"没给 row"就放行。

        单独一个方法是为了反真空：把它打桩成恒假（或打回"只认 axis"）⇒
        `tests/test_stallfix_v_review_delivery.py` 的 e 必须变红（零份 V 稿）。
        """
        if str((judgment or {}).get("axis") or "") == "fault":
            return True
        return str((row or {}).get("verdict") or "") == "有毛病"

    def _v_review_ledger(self, row: Mapping[str, Any], statement_id: str) -> str:
        """这一签的台账锚点路径（在册 `verifications/<号>.jsonl`；未在册 pending）。"""
        vid = str(row.get("verification_id") or "")
        if vid.startswith(VR.PENDING_PREFIX):
            #: 文件名与 `_pending_ledger_ref` 同一把尺（`verifications.pending_ledger_key`：
            #: 新盘 = 正文 sha，老盘 = 载体 sha）。
            sha = VR.pending_ledger_key(row)
            return f"{VR.VERIFICATIONS_DIR}/{VR.PENDING_DIR_NAME}/{sha}.jsonl"
        return f"{VR.VERIFICATIONS_DIR}/{statement_id}.jsonl"

    def _publish_v_review(self, *, row: Mapping[str, Any], manuscript: str,
                          judgment: Mapping[str, Any], verdict: Mapping[str, Any],
                          statement_id: str = "") -> dict[str, Any]:
        """判出「有毛病」⇒ 落一份 V 稿给被审者，并把它作为 notice 交出去。

        内容（业主裁定 ⑤）：审的是哪份稿（族 + 号 + sha）/ 有毛病 / findings 与理由
        （含 warning 与程序性 fault）。不要求 ack；幂等键 = 台账锚点（裁定 ⑥）。

        这一格失败不许带走判定本身：返回读数里如实报 `checked=False` + 理由，
        判定与 V 稿是两件事（稿没落成不等于没判出毛病）。
        """
        if not self._v_review_should_be_written(judgment, row):
            return {}
        try:
            from .. import manuscriptfamily as _MFAM
            from .. import vreviews as _VRV

            rel = str(manuscript or row.get("manuscript")
                      or row.get("producer_path") or "").replace("\\", "/")
            info = _MFAM.classify_manuscript(rel) if rel else {}
            family = (str(info.get("name_family") or info.get("family") or "")
                      if info else "")
            mid = (str(info.get("manuscript_id") or info.get("id") or "")
                   if info else "")
            findings = [dict(f) for f in (row.get("findings")
                                          or verdict.get("findings") or [])
                        if isinstance(f, Mapping)]
            reading = VR.fault_kind_of(row)
            why = str(verdict.get("why") or "").strip()
            reason = str(judgment.get("reason") or "").strip()
            if why and why not in reason:
                reason = f"{reason}；{why}".strip("；")
            basis = [str(x) for x in (judgment.get("basis") or []) if str(x).strip()]
            if basis:
                reason = (reason + "（依据：" + "；".join(basis[:4]) + "）").strip()
            review = _VRV.record_review(
                self.workspace_root,
                statement_id=str(statement_id or row.get("statement_id") or ""),
                manuscript=rel, manuscript_family=family, manuscript_id=mid,
                proof_sha256=str(row.get("proof_sha256") or ""),
                verdict=str(row.get("verdict") or verdict.get("verdict") or ""),
                defect_step=row.get("defect_step", verdict.get("defect_step")),
                findings=findings, reason=reason,
                fault_kind=str(reading.get("kind") or ""),
                fault_cause=str(reading.get("cause") or ""),
                ledger=self._v_review_ledger(row, str(statement_id or "")),
                verification_id=str(row.get("verification_id") or ""),
                review_call=str(row.get("review_call") or ""),
                at=str(row.get("at") or ""), actor=str(self.actor or "agent-V"))
            delivery = _VRV.deliver_review(
                self.store, root=self.workspace_root, review=review,
                statement_id=str(statement_id or ""),
                actor=str(self.actor or "agent-V"))
            out = {
                "checked": bool(review.get("checked")), "review_id":
                str(review.get("review_id") or ""),
                "written": bool(review.get("written")),
                "idempotent": bool(review.get("idempotent")),
                "path": str(review.get("rel") or ""),
                "delivery": dict(delivery or {}),
                "reason": str(review.get("reason") or ""),
            }
            self._emit(f"verify_proof({statement_id or '未在册'})：V 稿 "
                       f"{out['review_id'] or '（没落成）'} {out['path']}；"
                       f"交付 {delivery.get('state') or '（没投）'}")
            return out
        except Exception as exc:  # noqa: BLE001 —— 稿没落成不许带走这一签
            return {"checked": False, "review_id": "", "written": False,
                    "idempotent": False, "path": "", "delivery": {},
                    "reason": f"V 稿没落成（{type(exc).__name__}: {exc}）"}

    def _deliver_signed_manuscript(self, *, issuance: Mapping[str, Any],
                                   row: Mapping[str, Any], manuscript: str,
                                   statement_id: str = "") -> dict[str, Any]:
        """签已经落进稿里 ⇒ 把签好的稿按 notice 交给送审者（裁定 ②/⑦，不要求 ack）。

        只在两件事都成立时才投：`issuance.issued`（签文件颁发了）与
        `manuscript_write.written|idempotent`（块真的在稿上）。决定与落地是两件事 ——
        只颁发没落块时，交出去的不能叫"签好的稿"。
        """
        wb = dict(issuance.get("writeback") or {})
        mw = dict(wb.get("manuscript_write") or {})
        if not (issuance.get("issued")
                and (mw.get("written") or mw.get("idempotent"))):
            return {}
        try:
            from .. import vreviews as _VRV

            sign = dict(wb.get("vsign") or {})
            land = dict(wb.get("land") or {})
            # 签文件那一份 doc（`vsign/1`）：签 id（路径）、签于、判词都从它读 ——
            # 不在这里另拼一份"签"。业主 2026-12-01：通知正文要带齐
            # 稿路径 / 正文 sha / 签 id 与时刻 / 判词「成立」/「无须再送审」。
            doc = dict(sign.get("sign") or {})
            got = _VRV.deliver_signed(
                self.store, root=self.workspace_root,
                manuscript=str(manuscript or row.get("manuscript") or ""),
                proof_sha256=str(row.get("proof_sha256") or ""),
                sign_rel=str(sign.get("path") or ""),
                ledger=self._v_review_ledger(row, str(statement_id or "")),
                verification_id=str(row.get("verification_id") or ""),
                streak=int(issuance.get("streak") or 0),
                need=int(issuance.get("need") or VR.SIGN_STREAK_NEED),
                by=str(land.get("by") or doc.get("written_by") or sign.get("by") or ""),
                review_call=str(issuance.get("review_call")
                                or row.get("review_call") or ""),
                sign_at=str(doc.get("at")
                            or (doc.get("envelope") or {}).get("at") or ""),
                verdict=str(doc.get("verdict") or row.get("verdict") or "成立"),
                label=str(row.get("label") or ""),
                actor=str(self.actor or "agent-V"))
            self._emit(f"verify_proof({statement_id or '未在册'})：签好的稿交付 "
                       f"{got.get('state') or '（没投）'}（{got.get('reason') or ''}）")
            return dict(got)
        except Exception as exc:  # noqa: BLE001 —— 投递失败不许带走这一签
            return {"checked": False, "state": "error", "item_id": "",
                    "reason": f"签好的稿没投出去（{type(exc).__name__}: {exc}）"}

    def _terminal_issuance(self, statement_id: str, proof_no: int, *, text: str,
                           row: Mapping[str, Any], judgment: Mapping[str, Any],
                           verdict: Mapping[str, Any]) -> dict[str, Any]:
        """这一转不是"判过了、没问题、成立"⇒ 不发签，读数逐字说清"为什么没签"。

        为什么不问 `decide_sign_issuance`：它读的是"连续次数够不够 + 是否同一份正文"。
        在这一转上那两条都可能已经满足（fault 之前攒的票还在），于是它会在"打回"的
        同一条路径上把第 3 位翻上去 —— 那一签与刚判出来的缺陷会同时成立，而业主的口径是
        这一转直接打回。所以这一格由 V 这一侧直接给一个 fail-closed 的读数：
        `issue=False`、`issued=False`（这一签没有发、也不该发）。

        `checked` 取秘书这一次判定自己的 `checked`：它判过（fault）⇒ True；
        它根本没判成（没有秘书 / 没缝 / 这一问没答上来）⇒ False ——"没查成"不许被读成
        "判过了"，更不许被读成"有毛病"。
        `streak` / `need` / `state` / `same_sha` 从台账现算（同一份读数来源，不另立判据）。
        """
        try:
            standing = VR.review_standing(self.workspace_root, statement_id=statement_id,
                                          proof_text=text, proof_no=proof_no)
        except Exception as exc:  # noqa: BLE001 —— 读不成是读数缺失，不是"发了签"
            self._emit(f"verify_proof({statement_id})：终局那一转的台账读数没读成"
                       f"（{type(exc).__name__}: {exc}）")
            standing = {}
        need = int(VR.SIGN_STREAK_NEED)
        streak = int(standing.get("streak") or 0)
        # 词表只有那一个来源（`secretary.SIGN_WITHHOLD`）：这里不抄第二份中文取值。
        from .. import secretary as _SEC

        axis = str(judgment.get("axis") or "")
        # ---- D3 批 2：不发签的第三种来路 ---------------------------------------
        #
        # `fault`（数学缺陷，打回）与 `unjudged`（没查成）之外，程序性 / 文风这一档
        # 也是"这一趟不发签"，但它的语义完全不同：不是打回，正文没有被指出缺陷。
        # 所以 `_terminal_reason` 要单独一档，`state` 也从台账的 `rejected` 改读成
        # `retry_report`（D268 的状态枚举里那一格）—— 两个读数不许折平。
        _kind_reading = VR.fault_kind_of(row) if row else {}
        _fk = str(_kind_reading.get("kind") or "")
        if axis == "fault" and _fk in ("procedural", "style"):
            kind = "report"
        elif axis == "fault":
            kind = "fault"
        else:
            kind = "unjudged"
        _state = str(standing.get("state") or "")
        if kind == "report" and _state == "rejected":
            _state = "retry_report"
        return {
            "checked": bool(judgment.get("checked")),
            "issue": False, "issued": False, "landed": False,
            "decision": _SEC.SIGN_WITHHOLD,
            "streak": streak, "need": need,
            "streak_ok": bool(streak >= need), "projected": streak,
            "same_sha": bool(str(standing.get("sha") or "")
                             and str(standing.get("sha")) == _PR.proof_sha(text)),
            "state": _state,
            "fault_kind": _fk,
            "reason": self._terminal_reason(kind=kind, judgment=judgment, verdict=verdict),
            "basis": [f"秘书判定 checked={bool(judgment.get('checked'))} "
                      f"axis={axis or '（没有轴）'}",
                      f"continuous={streak}/{need}",
                      f"row={row.get('verification_id') or '（没有编号）'}"],
            "reading": dict(standing), "cost": {}, "material": {},
            "writeback": {}, "statement_id": str(statement_id),
            # 2026-11-11 业主裁定：`proof_no` 在 V 签侧退役 —— 这一格的读数不再带它。
            # 参数仍收（`review_standing` 要按老行自己的号读，老盘兼容），只是不再
            # 往上层读数里写一格。
        }

    def _terminal_reason(self, *, kind: str, judgment: Mapping[str, Any],
                         verdict: Mapping[str, Any]) -> str:
        """不发签那一转的 `sign_issuance.reason`：说清"为什么不签"，不说"次数没到"。

        两档分开写（`fault` / `unjudged` —— 读的人据此知道下一步该干什么）：fault = 有毛病
        （按缺陷改）、unjudged = 这一问没查成（框架失败：不是判定，也不许当成"有毛病"打回）。
        p247：`verdict` 那一档删了 —— V 的判词只是陈述，不能拿它当"打回"的证据；
        打回只有秘书判 fault 这一条路。
        `kind` 由调用方按与循环同一套判据算好（`fault` / `unjudged`）。
        """
        if kind == "fault":
            return ("这一转秘书语义判定说「有毛病」（fault）⇒ 不发签；这一转就是终局："
                    "已按 fault 打回 F（错在第几步见洗过的转达与 findings）")
        if kind == "report":
            # D3 批 2（业主裁定 ③④⑥）：程序性 / 文风 —— 不是打回、不是没查成。
            return ("这一转秘书判 fault 的是程序性/文风（报告面或依据面错位），"
                    "不是数学缺陷 ⇒ 不发签；这一份正文没有被指出缺陷："
                    "同一份正文可以原样再送（不锁 sha、不必改稿换 sha），"
                    "这一趟只是没有有效判定。待改的是 V 的报告，不是这份证明。")
        return ("这一转秘书没判成（checked=False）⇒ 不发签；这是框架失败（没查成），"
                "既不是「有毛病」，也不是「没问题」："
                f"{str(judgment.get('reason') or '没有给理由')[:200]}")

    def _ledger_proof_no_for_review(self, sid: str, manuscript: str) -> int:
        """V 不接收 proof_no；落台账时按稿路径从台账反查这一份稿的槽号（纯读）。

        台账里还没有这一份稿（新稿 / 未在册）⇒ 返回 1（仅台账侧缺省槽；签文件不写
        proof_no，pending 行/签按正文 sha 认）。proof_no 只在台账有用：它不从审稿
        参数来，也不进 V 的签/顶层读数。
        """
        if not str(sid or "").strip() or self.store is None or not str(manuscript or "").strip():
            return 1
        try:
            from .. import statementledger as _SL
            from .. import vsigns as _VS

            got = _SL.by_id(self.store, stmt_id=str(sid))
            row = dict(got.get("row") or {}) if got.get("checked") and got.get("found") else {}
            mss = row.get("manuscripts") if isinstance(row.get("manuscripts"), Mapping) else {}
            want = _VS._norm_rel(manuscript)
            for k, v in mss.items():
                if _VS._norm_rel(v) == want:
                    return int(k) if str(k).isdigit() else 1
        except Exception:  # noqa: BLE001 —— 读不成按台账缺省槽处理；下游手稿闸仍会拦
            return 1
        return 1

    def _statement_manuscript_gate(self, *, sid: str, no: int,
                                   manuscript: str) -> dict[str, Any] | None:
        """发签前的「稿文件匹配闸」（2026-11-28 业主裁定）。

        ## 判据（只认稿文件，不认号）

        `statement_id` 那一行自己记着的、第 `no` 份稿必须是传入的 `proof_manuscript`
        这一条路径（逐字）。三种拒绝：

        - 行上有 `manuscripts`，但 `manuscripts[no]` 与传入路径不同 / 缺这一份；
        - 行上既没有 `manuscripts`、也没有 `manuscript_id`，而它是 concept 行（或
          `proof_text` 为空）—— 这一行没有稿；
        - 行上有（族, `manuscript_id`），而传入路径的族 / 号与它不同。

        号错了但稿路径对也拒：本闸要钉死的是稿文件，不是"号对不对"。行上什么都没
        记的老盘（theorem 行、有 `proof_text`）保持既有路径（`_registered_manuscript_body`
        的旧口径）—— 那是历史兼容，不是放行：它仍要过载体 / 正文 sha / 同一条稿的判据。

        返回 `None` = 放行；否则是一份受控拒读数（`checked=False`、`kind` / `reason`
        都是 `statement_manuscript_mismatch`）。这一档在任何模型调用 / 台账写入 /
        发签之前，所以是零字节写。
        """
        from .. import statementledger as _SL
        from .. import vsigns as _VS

        if not str(sid or "").strip():
            return None
        if self.store is None:
            # 没有 store 就读不到那一行：不凭空拒（未在册那一支本来就不走这里）。
            return None
        try:
            got = _SL.by_id(self.store, stmt_id=str(sid))
        except Exception:  # noqa: BLE001 —— 读不成不在这里拒（下游会如实报没查成）
            return None
        if not got.get("checked") or not got.get("found"):
            # 行不存在：旧口径允许「未在册 + 手稿」正常审；这里不改成拒。
            return None
        row = dict(got.get("row") or {})
        want = _VS._norm_rel(manuscript)
        if not want:
            return None  # 没给稿：`_manuscript_gate` 会按既有受控拒处理
        recorded = _VS.row_manuscript_paths(row)
        mss = row.get("manuscripts")
        picked = ""
        if isinstance(mss, Mapping):
            picked = str(mss.get(str(no)) or mss.get(no) or "").strip()
        # 2026-11-28：B 登记文献侧命题时落的是 b-proof（引文携带稿），而 V 要签的是
        # F 自己写的那份 f-proof（同一条命题、同一个稿号）—— 这一档是「引文稿 →
        # 证明稿」的正常交接，不是把另一族的同号稿借过来。放行条件三件都要成立：
        # 行上记的是 b-proof、传入的是 f-proof、两份的稿号都等于这一行的稿号。
        _parsed_want = _VS.parse_manuscript_name(want)
        _want_mid = str(_parsed_want.get("manuscript_id") or "")
        _row_mid = str(row.get("manuscript_id") or "").strip()
        _parsed_rec = _VS.parse_manuscript_name(picked or (recorded[0] if recorded else ""))
        _rec_mid = _row_mid or str(_parsed_rec.get("manuscript_id") or "")
        # 同一条命题的稿号 = 这一行 `manuscript_id`（F / B 各自那一族可以同号：
        # `f-proof-000000` 与 `b-proof-000000` 都是 stmt 的稿）；只要传入稿的稿号
        # 等于它，就是「这一条命题的另一份稿」（改稿 / B 改写 / 引文稿→证明稿）。
        # 稿号不同 ⇒ 不是这一行的稿（受控拒）。
        _same_mid = bool(_row_mid and _want_mid and _want_mid == _row_mid)
        if picked:
            if _VS._norm_rel(picked) != want and not _same_mid:
                return self._manuscript_mismatch_refusal(
                    sid=sid, no=no, want=want, recorded=picked)
            return None
        if recorded and not _same_mid:
            # 行上记了别的证明路径，但没有第 `no` 份 ⇒ 这一份不是这一行的稿。
            return self._manuscript_mismatch_refusal(
                sid=sid, no=no, want=want, recorded="、".join(recorded))
        kind = str(row.get("kind") or "")
        if kind == "concept" and not recorded and not _row_mid:
            # 概念行的正文只来自良定义证明（b-proof）；没有稿记录就是「这一行没有稿」。
            return self._manuscript_mismatch_refusal(
                sid=sid, no=no, want=want, recorded="（这一行没有稿：无 manuscripts / 无 manuscript_id）")
        if _row_mid:
            if not _same_mid:
                return self._manuscript_mismatch_refusal(
                    sid=sid, no=no, want=want,
                    recorded=f"稿号 {_row_mid}（{row.get('manuscript_family') or '?'}）")
        return None

    def _manuscript_mismatch_refusal(self, *, sid: str, no: int, want: str,
                                     recorded: str) -> dict[str, Any]:
        """受控拒读数的唯一拼法（`kind` / `reason` 同名，见 `V_REFUSAL_CODES` 纪律）。"""
        return {
            "checked": False,
            "kind": "statement_manuscript_mismatch",
            "reason": "statement_manuscript_mismatch",
            "detail": (
                f"stmt:{sid} 的第 {int(no)} 份稿按这一行记的是 {recorded!r}，"
                f"而这一趟传的 `proof_manuscript` 是 `{want}` ⇒ 不是同一份稿，"
                "不审、不落签（一个字节都不写）。V 签只能钉在稿文件上：号的归属是读数，"
                "签的对象必须是这一行自己记着的那一份稿（`statements.manuscripts[证明号]` "
                "或 `manuscript_id` + `manuscript_family`）。处置：① 如果送审的是另一条"
                "命题的稿，请用那一条的 `statement_id` 重送；② 如果这一行确实该收这份稿，"
                "先让 B 把这一份稿收录进这一行（写对它那一格）再送。"
                "不要拿稿号相同但族不同的另一份稿来签（`b-proof-000002` 与 "
                "`f-proof-000002` 是两个不同的号）。"),
        }

    def _manuscript_gate(self, *, sid: str, text: str, manuscript: str) -> dict[str, Any] | None:
        """在册命题的载体闸（业主 2026-11-04 裁定 甲）：没稿 ⇒ 受控拒绝。

        返回 `None` = 放行（这一趟有稿，或调用方是"未在册"那一档 —— 那个分支不走这里）；
        否则返回一份"没查成"的读数（键是 `verify_proof` 初始值那几格，调用方直接摊开）。

        ## 为什么单独一个方法

        反真空判据 d 要能把它打桩成恒放行，然后断言"同一笔调用回到会签"。若这条判据
        写死在 `verify_proof` 里，"a 是红的"就分不清是"闸在工作"还是"别处也恰好走不通"。
        现在老的内联那一支原样留在下面（`listed` / `on_disk` / `proof_text_mismatch`），
        只有这一道闸挡住它 —— 桩一摘，那条路就必须重新走通。

        ## 拒信要指路（不暗示"补个正文就行"）

        `proof_text` 不是缺的那一格：缺的是载体。所以 detail 说三件事 ——
        签块 / `## 依赖` / 按号寻址都只在文件上；落一份稿（只收
        `reports/{f,e,b}-proof-<号>.md`，按号命名是硬条件；`notes/…` 先走转正）；再来。
        一个字节都不审、不落。

        ## 返回里的两个码（D7，2026-11-05 走查）

        `kind` 是档、`reason` 是细则 —— 映射只在 `V_REFUSAL_CODES` 里写一次，
        这里从它取细则码（两格都留的理由见那张表）。
        """
        if str(manuscript or "").strip():
            return None
        if str(text or "").strip():
            why = "这一趟只给了内联正文（`proof_text`）"
        else:
            why = "这一趟既没有正文、也没有手稿（`proof_manuscript`）"
        _code = "proof_manuscript_required"
        return {
            "checked": False,
            "kind": _code,
            "reason": V_REFUSAL_CODES[_code]["reason"],
            "detail": (
                f"命题 {sid} 已登记，而{why} ⇒ 不审、不落签。在册命题也要手稿："
                "签要落在稿上（`- V 签：` 那一行签块）、依赖面从稿的 `## 依赖` 段读、"
                "稿要能被按号寻址（`manuscripts/<角色>/{f,e,b}-proof-<号>.md`）—— 内联正文这三样都"
                "做不到，所以它不能单独过审。处置：先落一份按号命名的稿（"
                "`manuscripts/F/f-proof-<号>.md`；`notes/…` 这种认不出裸稿号的稿先走转正，"
                "落成按号命名的那一份），三节按 `## 命题` / `## 证明` / `## 依赖` 写；"
                "写完再带 `proof_manuscript=<那个路径>` 送审。这一趟的正文不必再传："
                "V 从稿里取那一段（参数里同时给 `proof_text` 只作对 sha 的核对）。"
            ),
        }

    def _statement_manuscript_reading(self, statement_id: str) -> dict[str, Any]:
        """这一条命题行上记的稿号（`manuscript_id`）—— 「认稿号」要读的那一格。

        ## 为什么 V 要读这一格（业主 2026-11-10 裁定）

        稿号与命题号是两个号段：F 的稿用 F 自己发的号，命题号由 B 收录时现取。
        所以「这一份稿是不是这条命题的稿」不能再问「稿名里的号 == 命题号」——
        那一问在 F 的稿被收录之后恒假，V 的在册重签（改了证明再重签）因此结构上
        不可达。B 收录那笔把稿号写进 `statements` 行的 `manuscript_id`（
        `agent_b/register_statement.py::_attach_proofs`），这一格就是唯一权威。

        ## 边界（V 仍然不读台账）

        这里只读一行、只读一格：`manuscript_id`。命题正文、第几位、等级、
        证明清单一个都不读（业主 2026-11-08「V 只对手稿负责」的口径不动）。
        读不到（没有 store / 台账读失败 / 没有这一行）不是「行上没有这一格」：
        `checked` / `found` / `problem` 三格分开说，调用方据此决定退回老口径时
        怎么写理由，不许静默。

        返回 `{checked, statement_id, found, manuscript_id, problem}`；
        `manuscript_id` 是空串 = 这一行没有记稿号（老盘 / 收录那一笔还没写这一格）。
        """
        sid = str(statement_id or "").strip()
        out: dict[str, Any] = {
            "checked": False, "statement_id": sid, "found": None,
            "manuscript_id": "", "problem": ""}
        if not sid:
            out["problem"] = ("没有命题号 ⇒ 没有行可读（未在册那一档不走「认稿号」这一格）")
            return out
        if self.store is None:
            out["problem"] = ("这一趟没有 store ⇒ 读不出行上的 `manuscript_id`"
                              "（不是「行上没有这一格」）")
            return out
        from .. import statementledger as _SL

        try:
            got = _SL.by_id(self.store, stmt_id=sid)
        except Exception as exc:  # noqa: BLE001 —— 读不成要如实说，不许折成「没有这一格」
            out["problem"] = (f"读 `statements` 那一行失败（{type(exc).__name__}: {exc}）"
                              " ⇒ 这一格没查成（不是「行上没有这一格」）")
            return out
        if not got.get("checked"):
            out["problem"] = ("读 `statements` 那一行没查成"
                              f"（{got.get('reason') or got.get('why') or '?'}）"
                              " ⇒ 这一格没查成（不是「行上没有这一格」）")
            return out
        out["checked"] = True
        out["found"] = bool(got.get("found"))
        row = dict(got.get("row") or {})
        out["manuscript_id"] = str(row.get("manuscript_id") or "").strip()
        if not out["found"]:
            out["problem"] = (f"`statements` 里没有 stmt:{sid} 这一行"
                              " ⇒ 读不出稿号（不是「行上没有这一格」）")
        elif not out["manuscript_id"]:
            out["problem"] = ("这一行上没有 `manuscript_id`（老盘 / 收录那一笔还没记这一格）"
                              " ⇒ 退回老口径「稿名里的号 == 命题号」")
        return out

    def _registered_manuscript_body(self, *, text: str,
                                     manuscript: str, statement_id: str = "") -> dict[str, Any]:
        """在册命题点名的那一份手稿：读 `## 证明` 那一节（2026-11-04，业主裁定 甲）。

        为什么单独一个方法：在册的散文路与穷举路都要做同一件事 —— 认路径、读盘、
        取 `## 证明`、与参数给的正文对 sha。两处各写一遍必然漂，而漂的那一处正好会
        是"散文路读了稿、穷举路还在用内联正文"。

        ## 路径判据

        - 工作区相对、不含盘符 / 以 `/` 开头 / `..`；
        - 稿名必须能被 `vsigns.manuscript_id_of` 认出一个裸稿号
          （`reports/{f,e,b}-proof-<号>.md`）—— 按号命名是硬条件（业主 2026-11-04 裁定
          乙-2）：第 9 格 `手稿号` 与 B 的收录认签都按它；`notes/…` 这种认不出号的稿
          先走转正（`fd9a5e33` 的那一步），落成按号命名的那一份再来；
        - 必须是盘上那一份文件（不收目录、不收不存在的路径）；
        - 必须有一节 `## 证明` 且那一节非空 —— 没有可签的正文，签就没有对象。

        为什么"按号命名"从口味变成硬条件：认不出号的稿会写出第 9 格为空串的签块，
        而 B 的 `manuscript_sign_gate` 对 `manuscript_id_missing` 一律不认 ——
        V 签了、没人能认，等于白签。

        返回 `{"manuscript": 相对路径, "body": 正文}`；失败时
        `{"failed": True, "kind": ..., "reason": ..., "detail": ...}`（`reason` 是
        受控拒信的码，`kind` 给调用方摊进返回值）。
        """
        from .. import depsection as _DS

        rel = str(manuscript or "").strip().replace("\\", "/")
        if (not rel or rel.startswith("/") or ":" in rel
                or ".." in rel.split("/")):
            return {"failed": True, "kind": "bad_manuscript_path",
                    "reason": "bad_manuscript_path",
                    "detail": (f"`proof_manuscript` 要的是工作区相对路径（盘上那一份文件），"
                               f"收到 {manuscript!r} ⇒ 这一格没审、不落签")}
        from .. import vsigns as _VS
        _mid = _VS.manuscript_id_of(rel)
        _carrier = _VS.sign_carrier_reading(rel)
        if not _mid:
            # 2026-11-04（业主裁定 · 乙-2）：按号命名是硬条件。认不出号的稿会写出
            # 第 9 格为空串的签块，而 B 的 `manuscript_sign_gate` 对
            # `manuscript_id_missing` 一律不认 —— V 签了、没人能认。
            return {"failed": True, "kind": "bad_manuscript_name",
                    "reason": "bad_manuscript_name",
                    "detail": (f"`{rel}` 的稿名认不出裸稿号（只收 "
                               "`manuscripts/<角色>/{f,e,b}-proof-<号>.md`：第 9 格 `手稿号` 与 B 的"
                               "收录认签都按它）⇒ 这一格没审、不落签。处置：把这份稿"
                               "转正成按号命名的那一份（`manuscripts/F/f-proof-<稿号>.md`，"
                               "`notes/…` 稿走转正那一步）再来；认不出号的签块 B 不认，"
                               "签了也白签")}
        if not _carrier.get("ok"):
            # 2026-11-10（业主裁定「计划不拥有稿件」）：载体 = `reports/(f|b|e)-proof-<号>[-pN].md`
            # 的真文件名字（缺 `.md` 不算）；老盘的 `f-proof-plan-*` 与数字名同等（只读
            # 兼容），它仍不是命题号，第 8 格照旧「未在册」。判据只读表
            # （`manuscriptfamily.sign_carrier`）：`-v2` / `notes/` 手稿形名字 / `e-num` /
            # 认不出号的名字都在这里被拒。
            return {"failed": True, "kind": "bad_manuscript_name",
                    "reason": "bad_manuscript_name",
                    "detail": (f"`{rel}` 不是签的载体：{_carrier.get('reason')}"
                               " ⇒ 这一格没审、不落签")}
        # ---- 2026-11-10（业主裁定）：在册闸认「稿号」，不认「命题号」 -------------
        #
        # 稿号与命题号是两个号段（F 的稿自建号源；命题号由 B 收录时现取）。
        # 2026-11-12（F1）：命题行上的 `manuscript_id` 只有一格，B 收录第 2 条路径时
        # 会覆写成「最后一次收录的那份稿」⇒ 只看它会让第 1 条路径在收录第 2 条之后
        # 永远判「不是这一条的稿」。逐路径的权威记录在 `manuscriptpaths`：先认它，
        # 再退回行上那一格（老盘 / 没有逐路径记录）；两种都不认才受控拒。
        #
        # 保留不动的三样：正文 sha 与参数给的正文对得上（本方法末段；签与这一份正文
        # 的 sha 相符在调用方 `manuscript_sign_standing` 那一格）、载体合法（上面两道）、
        # 「不许借光」（`vsigns` 读签那一侧按命题号认凭据，别条命题的签不算）。
        _sid = str(statement_id or "").strip()
        identity: dict[str, Any] = fail_closed_manuscript_identity(
            statement_id=_sid, manuscript_id=_mid)
        if _sid:
            _decided = _decide_registered_manuscript_identity(
                statement_id=_sid, manuscript_id=_mid, manuscript=rel,
                owner=self._statement_manuscript_reading(_sid),
                paths=_manuscript_path_membership(
                    store=self.store, root=self.workspace_root,
                    statement_id=_sid, manuscript_id=_mid, manuscript=rel))
            identity = dict(_decided["identity"])
            if not _decided.get("ok"):
                return {"failed": True, "kind": str(_decided["kind"]),
                        "reason": str(_decided["reason"]),
                        "identity": identity, "detail": str(_decided["detail"])}
        path = Path(self.workspace_root) / rel
        if not path.is_file():
            return {"failed": True, "kind": "manuscript_missing",
                    "reason": "manuscript_missing",
                    "detail": (f"`{rel}` 不在盘上（或不是一份文件）⇒ 这一格没审、不落签："
                               "在册命题要签，签的对象必须是盘上那一份手稿")}
        try:
            raw = path.read_text(encoding="utf-8")
        except OSError as exc:
            return {"failed": True, "kind": "manuscript_unreadable",
                    "reason": "manuscript_unreadable",
                    "detail": (f"`{rel}` 读不出来（{type(exc).__name__}: {exc}）⇒ "
                               "这一格没审、不落签")}
        # 2026-11-09（D4）：`proof_body` 不再回退 —— 缺节 ⇒ `state=absent`，
        # 这一格受控拒 `manuscript_has_no_proof_section`（"没这一节"不是"正文为空"）。
        proof_reading = _DS.proof_body_reading(raw)
        body = str(proof_reading.get("body") or "").strip("\n")
        if not body.strip():
            _absent = str(proof_reading.get("state") or "") == _DS.PROOF_ABSENT
            return {"failed": True, "kind": "manuscript_has_no_proof_section",
                    "reason": "manuscript_has_no_proof_section",
                    "detail": (f"`{rel}` 里没有 `{_DS.SECTION_PROOF}` 那一节 ⇒ "
                               "没有可审、可签的正文：补上那一节再送审" if _absent else
                               f"`{rel}` 的 `{_DS.SECTION_PROOF}` 那一节是空的 ⇒ "
                               "没有可审、可签的正文：补上正文再送审")}
        # ---- 2026-11-04（审计缺陷 ③）：缺 `## 依赖` 段不许签 ------------------
        #
        # 业主点名的三样（签块 / 依赖面 / 按号命名）里，依赖面只能从稿的这一节读。
        # 只读 `## 证明` 会签出一份"没有依赖面"的稿，B 收稿时读到空表声明 —— 而那与
        # "作者根本没写"在读数上分不开。空表（三列表头在、0 行）是合法形态（自足证明），
        # 缺整节不是。判据：`temp/probe_manuscript_gate.py` 的 g 组。
        try:
            section = _DS.parse_dependency_section(raw)
        except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"，不是"没有依赖"
            return {"failed": True, "kind": "dependency_section_unreadable",
                    "reason": "dependency_section_unreadable",
                    "detail": (f"`{rel}` 的 `## 依赖` 段读不成（{type(exc).__name__}: {exc}）"
                               "⇒ 不审、不落签")}
        if not section.get("present"):
            return {"failed": True, "kind": "dependency_section_missing",
                    "reason": "dependency_section_missing",
                    "detail": (f"`{rel}` 里没有 `## 依赖` 那一节（三列表）⇒ 不审、不落签："
                               "依赖面只能从稿的这一节读；没有引用任何在册命题也要写一张"
                               "空表（表头在、0 行）—— 空表是声明，缺节不是")}
        if str(section.get("refused") or "").strip():
            return {"failed": True, "kind": "dependency_section_unreadable",
                    "reason": "dependency_section_unreadable",
                    "detail": (f"`{rel}` 的 `## 依赖` 段不合格（{section.get('refused')}）⇒ "
                               "不审、不落签：按三列表头（引用 / 命题号 / 用在哪一步）重写那一节再来")}
        # 2026-11-09（亲自跑通道时发现）：`body` 是"稿里那一节去首尾空行"的形态，
        # 而调用方给的 `proof_text` 往往带着自己那一份的换行习惯（照 `manuscripts.read`
        # 原样抄下来就带前后空行）。两侧用同一把尺比内容，不拿"末尾有几个换行"
        # 当"是不是同一份证明"：先各自去掉首尾换行再比 sha。
        given = str(text or "").strip("\n")
        if given.strip() and VR.text_sha(given) != VR.text_sha(body):
            return {"failed": True, "kind": "proof_text_mismatch",
                    "reason": "proof_text_mismatch",
                    "detail": (f"参数给的正文与 `{rel}` 的 `## 证明` 不是同一份"
                               f"（参数 sha {VR.text_sha(given)[:12]}…，盘上 "
                               f"{VR.text_sha(body)[:12]}…）⇒ 拒绝：签会盖错一份正文；"
                               "在册这一档正文以稿为准，参数里那份只作核对 —— "
                               "要么把 `proof_text` 换成稿里那一份，要么把 `proof_no` 指对")}
        return {"manuscript": rel, "body": body, "raw": raw,
                "identity": dict(identity)}

    def _review_b_manuscript(self, *, text: str, manuscript: str = "", no: int = 1,
                             statement_full: str = "",
                             force_recheck: bool = False) -> dict[str, Any] | None:
        """B 的改写手稿：与 F / E 同一条链（三轮成立 + 收方秘书落签块）。

        ## 业主裁定（逐字，2026-11-04）

            A 甲 —— B 的改写要有可签的载体：给 B 手稿签块（与 F/E 同形）

        ## 为什么单开一个入口

        B 的稿是在在册命题上改写的：`verify_proof` 若按在册那一支走，会写
        `verifications/<号>.jsonl`、并按台账认签 —— 而这一笔要签的是"B 改写后的
        那一版正文"，它的载体是 `reports/b-proof-<号>.md` 里那一行签块。所以这里
        只做一件事：认出 B 手稿的命名，把它交给与 F/E 完全相同的未在册散文那一支
        （三转 + `vsigns.issue` + `Secretary.land_unregistered_sign`）。收方是 V 的
        parent（B）⇒ `secretary:B` 落块；V 自己一处签写口都没有。

        返回 `None` = 这一份不是 B 的改写手稿（别的路径不在这里开口子）。
        """
        from .. import bmanuscript as _BM

        rel = str(manuscript or "").strip().replace("\\", "/")
        if not _BM.is_relpath(rel):
            return None
        return self._review_unregistered_prose(
            text=text, manuscript=rel, no=no, b_manuscript=True,
            statement_full=str(statement_full or ""),
            force_recheck=force_recheck)

    def _signed_since_start(self, *, rel: str, sha: str) -> dict[str, Any]:
        """循环内每转读一次「这一份正文是不是已经有签了」（2026-12-09，probe-resubmit）。

        改前「已签」只在每趟开头读一次盘（`verify_proof` 的
        `issued_sign_short_circuit` 与 `_review_unregistered_prose` 的
        `manuscript_sign_standing`）。两条 F 任务并发派活时，第二趟在签落盘之前
        就进了连判循环，于是签（第一趟终局）与 fault（第二趟终局）可以同时落在同一
        sha 上 —— 盘上没有任何一条路径把它折成撤签或 blocker。

        判据只有两处（都读盘，不缓存）：正式签文件（`issued_sign_short_circuit`）与
        稿上签块（`manuscript_sign_standing(root=...)`）。命中 ⇒ 返回非空 dict，
        调用方零转返回（与 `t-000450` / `t-000462` 同一形状：
        `review_passes=[]`、一个字节都不写）。返回空 dict = 还没签，照常判。

        为什么不是"把入口那次检查挪进循环"：入口那一次仍要保留 —— 已签在开头的
        那一趟必须零模型调用（`test_a_signed_sha_is_not_bought_twice` 钉着）。
        这一格补的是"循环跑到一半才出现签"的那一档。
        """
        if not str(sha or "").strip():
            return {}
        key = str(sha).strip().lower()
        short = VR.issued_sign_short_circuit(
            self.workspace_root, sha=key, manuscript_rel=str(rel or ""))
        if short.get("found"):
            return {"checked": True, "found": True, "sign_file": True,
                    "block": dict(short.get("sign") or {}), "short": dict(short),
                    "sha": key,
                    "why": (f"这一份正文（sha {key[:12]}…）在审的过程中已经有了正式颁发的签"
                            f"（`{short.get('ledger') or short.get('path') or '签文件'}`）"
                            "⇒ 这一趟零转返回：不重复审、不重复写、不调模型")}
        if not str(rel or "").strip():
            return {}
        from .. import vsigns as _VS

        try:
            raw = (Path(self.workspace_root) / str(rel)).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return {}
        block = _VS.manuscript_sign_standing(
            raw, proof_sha=key, manuscript_path=str(rel), root=self.workspace_root)
        if str(block.get("state") or "") == "signed":
            return {"checked": True, "found": True, "sign_file": False,
                    "block": dict(block), "sha": key,
                    "why": (f"`{rel}` 上已经有了盖住这一份正文（sha {key[:12]}…）的签块"
                            "⇒ 这一趟零转返回：不重复审、不重复写")}
        return {}

    def _withdraw_sign_after_fault(self, *, sha: str,
                                   row: Mapping[str, Any] | None) -> dict[str, Any]:
        """fault 落盘之后，若同 sha 已有签 ⇒ 把签标 `withdrawn`（留证、不物理删）。

        只在「站得住的 fault」（数学 / 命题 / 契约）上撤签；程序性 / 文风 fault 不是
        对正文的判定（`sign_rows.fault_stands` 的既有口径：同一份正文可原样再送），
        不撤。撤签失败不改变 fault 那一行已经落盘的事实，读数照给。
        """
        if not str(sha or "").strip() or not isinstance(row, Mapping):
            return {}
        from .. import sign_rows as _SRG
        from .. import vsigns as _VS

        if not _SRG.fault_stands(row):
            return {}
        got = _VS.withdraw_sign_for_fault(
            self.workspace_root, proof_sha=str(sha).strip().lower(), fault=dict(row))
        if got.get("written"):
            self._emit(f"verify_proof(未在册)：fault 落在签之后 —— 签已撤回"
                       f"（{got.get('reason') or '没有理由码'}；文件留在盘上作证据）")
        return got

    def _review_unregistered_prose(self, *, text: str, manuscript: str = "",
                                   no: int = 1, b_manuscript: bool = False,
                                   statement_full: str = "",
                                   force_recheck: bool = False) -> dict[str, Any] | None:
        """未在册的一份散文证明：三转判完把签块盖回它那一份手稿（2026-11-02 起）。

        业主 2026-11-05 晚逐字（这一版的口径）：
        「V 就不能假定有号，全签在稿上，B 侧录入时从稿拿签。这是已有口径」。

        所以这一支是正统主路，不是"未在册的例外"：

        - 签的载体是稿上那一行签块（`reports/(f|b|e)-proof-<数字>.md`）；
        - 独立背书的台账是 `verifications/pending/<正文 sha>.jsonl`（三转三行，
          `verification_id` / `at` / `proof_sha256` 三票齐全）；
        - 签块上的 `命题号=未在册` 是合法形态（真机 `f-proof-000019.md` 就是）；
        - B 收录时按正文 sha 从稿上拿签（`vsigns.bits_after_sign` → `sign_ledger_backing`：
          台账指得回 V 的行才算真签，指向稿自己的是假签）。

        ## 判据（与在册那一支同一把尺，判据本体都在 `verifications` / `vsigns`）

        - 三转（`review_pass_bound()` == `verifications.SIGN_STREAK_NEED`）都判「成立」、
          无未解决 error ⇒ 三转各落一行 pending 台账，再写签块（`已签=true；连续=need/need`）；
        - 任一转判出「有毛病」⇒ 立刻停；不写块（2026-11-03 甲口径：负判不是签，
          `draft/178`「V 不写手稿里的签块」），判词落
          `verifications/pending/<正文 sha>.jsonl`，F 的 `delivery_reading` 读成「未通过」；
        - 任一转拿不到合法结论（没缝 / 空回复 / 解析失败）⇒ `checked=False`、一个字节都
          不写（"没查成"不许冒充"审过了"，与 `no_proof_text` 同一条纪律）；
        - 已经签过（稿里已有 sha 相符的签块）⇒ 不重复审、不重复写（同一份正文不重复判）；
        - 载体只认 `reports/(f|b|e)-proof-<号>[-pN].md` 的真文件名字（缺 `.md` 不算）；
          老盘的 `f-proof-plan-*` 与数字名同等（只读兼容），它仍不是命题号，
          第 8 格照旧「未在册」。

        ## 为什么先判满三转再写块

        块是"第 need 转成立那一刻"的档（与 `vsigns.ARTIFACT_SHA_RULE` 同一条）。边判边写的话，
        第 2 转失败会留下第 1 转那一块"已签"——把一次没跑完的送审读成签过。

        返回 `{"block":…, "passes":…, "manuscript":…, "sha":…}`；
        没查成 / 路径不合法 / 稿不在盘上 ⇒ `{"reason","detail","passes"}`。
        """
        from .. import bmanuscript as _BM
        from .. import depsection as _DS
        from .. import vsigns as _VS

        rel = str(manuscript or "").strip().replace("\\", "/")
        body = str(text or "")
        raw_manuscript = ""
        if rel:
            # 入口只认约定命名（`reports/f-proof*.md` / `reports/e-proof-*.md`，以及
            # 2026-11-04 起的 `reports/b-proof-*.md`）：V 读什么由这里定死，
            # 不给"按任意路径读一盘"的口子。
            if b_manuscript:
                _ok_path = _BM.is_relpath(rel)
                _what = f"B 的改写手稿（`{_MFAM.MANUSCRIPT_ROOT}/B/b-proof-*.md`）"
            else:
                _ok_path = bool(
                    rel.startswith(f"{_DS.MANUSCRIPT_DIR}/{_DS.MANUSCRIPT_STMT_PREFIX}")
                    or rel.startswith(f"{_DS.MANUSCRIPT_DIR}/f-proof"))
                _what = f"F 的证明手稿（`{_DS.MANUSCRIPT_DIR}/f-proof*.md`）"
            if not _ok_path:
                return {"failed": True, "reason": "bad_manuscript_path",
                        "detail": (f"`proof_manuscript` 只收 {_what}，收到 {rel!r}")}
            try:
                raw_manuscript = (Path(self.workspace_root) / rel).read_text(encoding="utf-8")
            except OSError as exc:
                return {"failed": True, "reason": "manuscript_missing",
                        "detail": (f"`{rel}` 读不出来（{type(exc).__name__}: {exc}）⇒ "
                                   "这一份没审成（未在册送审要指向盘上那一份稿）")}
            # 签名对象必须与"登记时那一份正文"逐字相同：`proof_body` 取的是小节正文，
            # 带 markdown 的空行（首尾各一个 `\n`）；而 F 交给 B 的 `proof_text` 是逐行
            # join 的那一串（没有首尾空行）。所以这里只去掉首尾换行 —— 否则签块里的 sha
            # 与 B 登记时算的 sha 永远差一个换行，签永远认不上（这条链的静默断点）。
            #
            # 2026-11-09（D4）：缺节是三态里的一态，不是"正文短一点"：
            # `proof_body_reading` 说 absent 时，这一份稿没有可签的对象 —— 不许拿
            # 参数里那段内联正文顶上（那会把签盖到一份没有 `## 证明` 的稿上）。
            proof_reading = _DS.proof_body_reading(raw_manuscript)
            on_disk = str(proof_reading.get("body") or "").strip("\n")
            if not on_disk.strip():
                _absent = str(proof_reading.get("state") or "") == _DS.PROOF_ABSENT
                return {"failed": True,
                        "reason": ("manuscript_has_no_proof_section" if _absent
                                   else "manuscript_empty"),
                        "detail": (f"`{rel}` 里没有 `{_DS.SECTION_PROOF}` 那一节 ⇒ "
                                   "没有可审、可签的正文（缺节不等于「证明为空」；"
                                   "不拿 `## 依赖` 或整份全文顶替）" if _absent else
                                   f"`{rel}` 的 `{_DS.SECTION_PROOF}` 那一节没有正文 ⇒ "
                                   "没有可审、可签的正文"),
                        "passes": [], "manuscript": rel}
            if not body.strip():
                body = on_disk
            elif VR.text_sha(on_disk) != VR.text_sha(body):
                return {"failed": True, "reason": "proof_text_mismatch",
                        "detail": (f"参数给的正文与 `{rel}` 的「## 证明」不是同一份"
                                   f"（参数 sha {VR.text_sha(body)[:12]}…，盘上 "
                                   f"{VR.text_sha(on_disk)[:12]}…）⇒ 拒绝：签会盖错一份正文")}
            # 2026-11-04（审计缺陷 ③）：缺 `## 依赖` 段不许签（空表合法，见
            # `_registered_manuscript_body` 同一段注释）。三处读稿口同一把尺。
            _section = _DS.parse_dependency_section(raw_manuscript)
            if not _section.get("present"):
                return {"failed": True, "reason": "dependency_section_missing",
                        "detail": (f"`{rel}` 里没有 `## 依赖` 那一节（三列表）⇒ 不审、不落签："
                                   "依赖面只能从稿的这一节读；没有引用也要写一张空表"
                                   "（表头在、0 行）")}
            if str(_section.get("refused") or "").strip():
                return {"failed": True, "reason": "dependency_section_unreadable",
                        "detail": (f"`{rel}` 的 `## 依赖` 段不合格"
                                   f"（{_section.get('refused')}）⇒ 不审、不落签")}
        if not body.strip():
            return None
        #: 依赖面的机械审计（业主 2026-11-06：V 是第一道）：与在册那一支同一份判据，
        #: 2026-11-08 起可引资格也读被引命题的手稿（V 只对手稿负责）；没有稿
        #: （只有内联正文）时这一格不核。
        _deps = _section if raw_manuscript else {}  # 依赖段在上面认路径那一支已解析过，不再解析第二遍
        _cited = _cited_manuscripts(
            self.workspace_root, (_deps.get("rows") or []),
            store=self.store) if _deps else {}
        dependency_audit = self._dependency_audit(raw_manuscript, _cited)
        sha = _PR.proof_sha(body)
        if raw_manuscript:
            already = _VS.manuscript_sign_standing(raw_manuscript, proof_sha=sha,
                                                   manuscript_path=rel,
                                                   root=self.workspace_root)
            if str(already.get("state") or "") == "signed":
                return {"block": already, "passes": [], "manuscript": rel, "sha": sha,
                        "already": True,
                        "reason": (f"`{rel}` 里已经有盖住这一份正文的签块"
                                   f"（{already.get('why')}）⇒ 不重复审、不重复写")}
        # ---- A1（2026-11-28，fixvidem）：未在册这一支的幂等短路 ----------------
        #
        # pending 台账本来就是按正文 sha 分文件的（`verifications/pending/<sha>.jsonl`），
        # 同一份正文被判过几次是读得出来的；这一档原先没有任何「判过就不再判」的闸
        # （`review_standing` 只在有命题号的在册那一支调用）—— 真机 31/35 次重复判
        # 落在这里。已签那一档由上面 `manuscript_sign_standing` 先挡。
        _reuse = self._reused_verdict(sid="", text=body, no=no, manuscript=rel,
                                      force=force_recheck)
        if _reuse is not None:
            return {"reused": _reuse, "sha": sha, "manuscript": rel,
                    "verdict": _reuse.get("verdict"), "text": body}
        if b_manuscript:
            # B 的改写手稿：命题可能已经在册（改写就是在册那一版的替身），但被签的
            # 对象始终是这份稿里「## 证明」那一节 —— 审阅口径与 F/E 同一份提示词，
            # 只把"这是谁的稿、签往哪落"如实说清。
            _facts = (
                "这一份是 B 改写后的证明手稿"
                + (f"（在册命题的完整正文：{statement_full.strip()[:400]}）"
                   if str(statement_full or "").strip() else "（命题还没在册）")
                + "：你只按下面这份证明正文本身重读；审过之后签会落回这一份手稿"
                  f"（`{_MFAM.MANUSCRIPT_ROOT}/B/b-proof-<稿号>.md` 里的签块），B 带这份稿入库时读到它。")
        else:
            _facts = ("这一条命题还没给命题号（V 只读手稿，不查台账；命题正文读不到）："
                      "你只按下面这份证明正文本身重读；签会落进这一份手稿，"
                      "等 B 收录这条命题时随稿读到。")
        prompt = VR.cold_start_prompt(
            UNREGISTERED_STATEMENT_PAGE, body, readonly_facts=_facts)
        need = review_pass_bound()
        #: 2026-11-17（业主：「是系统计数落签」）：这一趟送审的调用 id。这一趟落下的
        #: 每一行 pending 台账都带它 + `review_pass`（第几轮）—— 于是"三次独立审阅"与
        #: "一次审阅、三行重述"在盘上分得开，签发那一步（`vsigns.issue`）只按这一组数。
        review_call = uuid.uuid4().hex[:12]
        #: 被审那一份稿的字节 sha（不是「## 证明」正文的 sha）：认领 / 签文件按它找。
        object_sha = _manuscript_bytes_sha(self.workspace_root, rel) if rel else ""
        judged: list[dict[str, Any]] = []
        passes: list[dict[str, Any]] = []
        stopped = ""
        for n in range(1, int(need) + 1):
            # 2026-12-09（probe-resubmit）：每转都重读一次「已签」—— 签可能在上一转的
            # 模型调用期间由并发的 sibling 落下；命中就零转返回（一个字节都不写）。
            _landed = self._signed_since_start(rel=rel, sha=sha)
            if _landed:
                return {"block": dict(_landed.get("block") or {}), "passes": [],
                        "manuscript": rel, "sha": sha, "already": True,
                        "reason": str(_landed.get("why") or
                                      "这一份正文已经有签 ⇒ 不重复审、不重复写")}
            asked = prompt if n <= 1 else prompt + REVIEW_PASS_NOTE.format(n=n)
            reply, problem = self._ask(asked)
            if problem:
                return {"failed": True,
                        "reason": f"judge_not_wired:{problem}" if not reply else problem,
                        "detail": (f"第 {n} 转没拿到审阅回复（{problem}）⇒ 这一份没查成："
                                   "一个字节都不写（缺材料不落签）"),
                        "passes": passes, "manuscript": rel}
            try:
                verdict = VR.parse_verdict(reply)
            except VR.VerificationError as exc:
                return {"failed": True, "reason": "unparsable",
                        "detail": (f"第 {n} 转的输出不是合法结论（{exc}）⇒ 这一份没查成："
                                   "一个字节都不写"),
                        "passes": passes, "manuscript": rel}
            #: 依赖面六项审计（业主 2026-11-06）：机械缺陷并进这一转的结论。
            verdict = merge_dependency_audit(verdict, dependency_audit)
            #: p247：轴由 V 的秘书语义判定（V 的判词只是陈述）。
            #: `source` 随这一份判定一起落账（pending 行与返回值顶层读的是同一格）：
            #: 散文支的轴来路就是这一问，不从别处推断。
            judgment = dict(self._judge_v_reply(reply, verdict, no))
            judgment.setdefault("source", "secretary:v_reply_defect")
            if (str(judgment.get("axis") or "") == "fault"
                    and verdict.get("defect_step") is None):
                _sec_step = judgment.get("defect_step")
                if isinstance(_sec_step, int) and not isinstance(_sec_step, bool):
                    verdict = dict(verdict, defect_step=_sec_step)
            # D3 批 2：未在册这一支也把四个类别格写进 pending 行（"每一行都写"），
            # 判据与在册那一支同一处（`_write_fault_cell`）。
            judgment = _write_fault_cell(judgment, verdict)
            axis = str(judgment.get("axis") or "")
            word = VR.read_verdict(verdict)
            unresolved = int(verdict.get("unresolved_errors") or 0)
            judged.append({"pass": n, "verdict": verdict, "judgment": judgment,
                           #: 这一轮判词落下的时刻（不是三行一起写下的时刻）。
                           "at": _now_iso()})
            passes.append({"pass": n, "axis": axis, "verdict": word,
                           "fault_kind": str(judgment.get("fault_kind") or ""),
                           "fault_cause": str(judgment.get("fault_cause") or ""),
                           "unresolved_errors": unresolved,
                           "defect_step": verdict.get("defect_step"),
                           "terminal": ""})
            self._emit(f"verify_proof(未在册)：第 {n} 转 {word}"
                       f"（秘书轴={axis or '没查成'}，未解决 error {unresolved} 条）")
            if not judgment.get("checked"):
                # 秘书这一问没查成 ⇒ 这一份不签（不是 fault，也不是 clean）。
                stopped = "unjudged"
                passes[-1]["terminal"] = stopped
                break
            # 未在册这一支的终局仍只有 rejected：它的读者是 pending 台账 /
            # `agent_f.vsign.delivery_reading`（D3 §8.3 批 3 的落点），本批只把类别格
            # 写进行上；"程序性不锁 sha"的后果分叉在在册那一支落地（98b 是那一支）。
            if axis == "fault" or unresolved != 0:
                stopped = "rejected"
                passes[-1]["terminal"] = stopped
                break
        else:
            stopped = "signed"
            if passes:
                passes[-1]["terminal"] = stopped
        # ---- 2026-11-04（甲）：没有手稿 ⇒ 只能"看过"，不能签 ---------------------
        #
        # 未在册 + 没给 `proof_manuscript` + 只给内联正文：这一趟仍然可以判（"允许
        # 临时核对"），但没有可落签的载体 —— 签块、`## 依赖` 段、按号命名的稿
        # 都只在文件上。所以判完把终局改成 `reviewed_unsigned`：不颁发签、不写 pending
        # 台账（那一行会被 B 当第三方签认领），只把"看过、没签"的读数带回去。
        # 负判照旧落 pending（那是打回的凭据，不是签）；正判而无稿这一档不许留签。
        if stopped == "signed" and not rel:
            stopped = "reviewed_unsigned"
            if passes:
                passes[-1]["terminal"] = stopped
        at = _now_iso()
        last = judged[-1]["verdict"] if judged else {}
        #: p247：V 的判词只是陈述 —— 签没签不代表它写成「成立」；原样回放。
        verdict_word = str(last.get("verdict") or "")
        streak = len(judged) if stopped == "signed" else 0
        # ---- 甲（2026-11-03）：负判不是签，不写手稿块 ----------------------------
        #
        # `draft/178` 的边界逐字：「V 不写手稿里的签块（`- V 签：` 那一行）」；
        # 手稿块只由收方秘书落（`written_by=secretary:F|B`）。改前这一支在
        # 「有毛病」那一转也调 `write_manuscript_sign(signed=False)`，把
        # `已签=false；判词=有毛病；签名者=agent-V` 写进 F 的稿（86 真机的现场）。
        # 负判不是签：块一旦出现，读侧就多一个「签过一次（没成）」的落点，
        # 而业主的口径是「负判直接打回、不是签」。
        #
        # 判词改落 `verifications/pending/<正文 sha>.jsonl`（D-34 的未在册台账）：
        # 那一行是 V 自己的账（不是手稿），`pending_sign` 的「最近一次审校说了算」
        # 会把它读成 rejected，F 的 `delivery_reading` 因此仍读得到「未通过」。
        #
        # 正判且给了手稿（2026-11-03 件一）：V 不直接写块，与在册那条路同形 ——
        # `vsigns.issue()` 出信封（`out/vsigns/<正文 sha>.json`），落签只经收方秘书的
        # `Secretary.land_unregistered_sign()`（件三：V 这边 0 处签写口）。收方 = V 的
        # parent 那一侧（送审者），身份由秘书从 `conductor.current_parent()` 读；读不到就
        # "能颁发、不能落块"，不猜一个 F/B。
        pending: dict[str, Any] = {}
        issued: dict[str, Any] = {}
        landed: dict[str, Any] = {}
        block_write: dict[str, Any] = {
            "written": False, "idempotent": False, "missing": False,
            "state": "not_attempted", "path": rel, "line": 0, "reading": {},
            "code": "", "body_mismatch": False, "body_sha256": "", "signed_sha256": "",
            "why": ("负判不写手稿块（甲：V 只颁发；块只由收方秘书落）"
                    if stopped != "signed" else "没有手稿落点"),
        }
        if stopped == "signed" and rel:
            # ---- 2026-11-10（业主裁定「计划不拥有稿件」）：载体的判据 --------------
            #
            # 载体 = `reports/(f|b|e)-proof-<号>[-pN].md` 的真文件名字（缺 `.md` 不算，
            # 见 `vsigns.sign_carrier_reading`）。老盘的 `f-proof-plan-*` 与数字名同等
            # （只读兼容：真机 `f-proof-plan-000011` 上那块 3/3 就是这一族）；它仍不是
            # 命题号，第 8 格照旧「未在册」。`-v2` / `notes/` / `e-num` / 认不出号的名字
            # 仍不是载体。判在写 pending 台账之前：盘上不留"永远认领不了"的行。
            # 三转读数照给（看过、没签），只是不构成签。
            _carrier = _VS.sign_carrier_reading(rel)
            if not _carrier.get("ok"):
                stopped = "reviewed_unsigned"
                block_write["code"] = str(_carrier.get("code") or "not_a_sign_carrier")
                block_write["why"] = (
                    f"`{rel}` 不是签的载体：{_carrier.get('reason') or ''}"
                    " ⇒ 看过、没签（判定读数照给，一个签字节都不落：不落 pending 台账、"
                    "不颁发签文件、稿上不写签块）")
        _producer_hint, _producer_code, _producer_name = self._producer_context()
        # ---- C 段（未在册）：与在册那一支同一条件才洗 ----------------------------
        #
        # 在册那一支（`_review_pass`）在落台账之前洗稿，条件逐字是
        # `axis == fault 且 fault_kind 不在 (procedural, style)`。未在册这一支此前
        # 不洗：判词只落 `secretary_judge`，F 拿到的是 V 的原话/notice。
        # 这里补上同一条件（业主裁定 ⑥：程序性 / 文风不是对证明的缺陷，洗成
        # "请补哪一步"会把它冒充成一条要 F 改的意见）。
        # 洗不出来 ⇒ `washed=False`、不写空文本、也不转达（洗稿纪律）。
        wash: dict[str, Any] = {}
        _last_judgment = dict(judged[-1].get("judgment") or {}) if judged else {}
        if (str(_last_judgment.get("axis") or "") == "fault"
                and str(_last_judgment.get("fault_kind") or "") not in ("procedural", "style")):
            wash = self._wash_v_reply(reply, last, no)
        relay: dict[str, Any] = {}
        if stopped == "signed" and rel:
            # ---- 2026-11-05 晚（业主）：没号先签是正统主路 --------------------
            #
            # 原话：「V 就不能假定有号，全签在稿上，B 侧录入时从稿拿签。这是已有口径」。
            # 所以这一档不是「被拒的未在册」，而是主路：
            #   ① 三转各落一行 `verifications/pending/<正文 sha>.jsonl`（一行一转 ⇒
            #      `verification_id` / `at` / `proof_sha256` 三票齐全，不是三个空对象）；
            #   ② 签照旧由收方秘书落回稿上（`reports/(f|b|e)-proof-<数字>.md` 的签块）；
            #   ③ 签文件里的 `ledger` 指最后一转那一行（pending 台账 = 这一签的独立背书）。
            # 改前这一档在 `vsigns.issue` 的 "没有命题号 ⇒ 不签" 那道闸上整条死掉：
            # 三转判完一个字节都不写（探针 `before.txt` ①：盘上连 `verifications/` 都没有）。
            try:
                pending_rows = [VR.record_pending_sign(
                    self.workspace_root, proof_text=body, verdict=judged[i]["verdict"],
                    verifier=self.actor, object_path=rel, object_sha256=object_sha,
                    #: 2026-12-13（R1 治本）：这一签盖的是哪一份稿（签的载体）= 这一趟审
                    #: 的那一份手稿 —— 与穷举那一支（`_finish_unregistered_exhaustion`）
                    #: 同一个写口、同一格。改前这一支只给 `object_path`、不给 `manuscript`，
                    #: 写口就静默落了一行 `manuscript=""`；B 的 intake 闸只收 `manuscript`
                    #: 非空的行 ⇒ 真机 `projects/my-research-4` 上 59 行「签在、载体空」，
                    #: 其中 10 条就是从这里来的。写口现在对这一格是必填（缺参数受控拒），
                    #: 所以这一行不是"补一个可选的字段"，是这一支必须声明的东西。
                    manuscript=rel,
                    producer_path=rel, producer_code=_producer_code,
                    roster_role=_producer_hint,
                    producer_name=_producer_name,
                    secretary_judge=judged[i].get("judgment"),
                    #: 2026-11-17（系统计数）：一轮一行、行行带自己的身份 ——
                    #: `review_call`（这一趟）/ `review_pass`（第几轮）/ `at`（这一轮判词
                    #: 的时刻）/ `object_sha256`（稿的字节 sha）。改前四格全缺（`at` 还是
                    #: 三行一起写下的那一个时刻），盘上分不出"三次独立审阅"与"一次三行"。
                    review_call=review_call, review_pass=int(judged[i]["pass"]),
                    #: 2026-12-10（业主）：散文证明稿的计划随行落盘（同 `record_verification`）。
                    review_plan=_RP.plan(_RP.KIND_PROOF),
                    at=judged[i].get("at"))
                    for i in range(len(judged))]
            except Exception as exc:  # noqa: BLE001 —— D4：写口抛什么都要落成红读数
                # 2026-11-05（D4）：改前只收 `VerificationError` / `OSError`，写口抛别的
                # 异常（反真空探针 `ws-vacuum2` 的 `RuntimeError`）会穿透 `verify_proof`。
                return {"failed": True, "checked": False, "reason": "ledger_unwritable",
                        "detail": (f"pending 台账写不进去（{type(exc).__name__}: {exc}）⇒ "
                                   "这一份没查成（签没有落点，必须重审）"),
                        "passes": passes, "manuscript": rel,
                        "secretary_judge": (dict(judged[-1].get("judgment") or {})
                                            if judged else {})}
            pending = pending_rows[-1] if pending_rows else {}
            passes = _passes_with_tickets(passes, pending_rows)
            block_write, issued, landed = self._issue_and_land_unregistered(
                rel=rel, sha=sha, streak=streak, need=need,
                passes=passes, at=at, block_write=block_write,
                ledger=_pending_ledger_ref(pending))
        elif stopped == "reviewed_unsigned":
            # 看过、没签：这一档一个字节都不写（没有稿 / 名字不是签的载体，都没有签的落点）。
            # 不落 pending：那一行按正文 sha 可认领，B 会把它当"有人签过"。
            # 载体被拒那一档的 `why` 已经在上面写好（`code` 非空）⇒ 不覆盖它。
            if not str(block_write.get("code") or "").strip():
                block_write["why"] = (
                    "没有手稿（`proof_manuscript`）⇒ 只能看过、不能签："
                    "签块 / `## 依赖` 段 / 按号命名这三样都只在文件上")
        else:
            # 负判：只落 pending 台账（不写块）；正判而没有手稿落点：签也只能落这里。
            try:
                pending = VR.record_pending_sign(
                    self.workspace_root, proof_text=body, verdict=last,
                    verifier=self.actor, object_path=rel, object_sha256=object_sha,
                    #: 2026-12-13：负判那一支也带上"这一趟审的是哪一份稿"（与穷举那一支
                    #: 同形）—— 负判不是签，载体可以是空串（没有手稿的那一档），有就照写。
                    manuscript=rel,
                    producer_path=rel, producer_code=_producer_code,
                    roster_role=_producer_hint,
                    producer_name=_producer_name,
                    secretary_judge=(judged[-1].get("judgment") if judged else None),
                    #: 2026-11-17（系统计数）：负判那一行同样带这一趟的身份 —— 它让"这一
                    #: 组到此终止"成为盘上可读的事实（下一组从 1 重新数，不借这一组的票）。
                    review_call=review_call,
                    review_pass=(int(judged[-1]["pass"]) if judged else None),
                    at=(judged[-1].get("at") if judged else ""),
                    # 与 `record_verification` 同形：洗过的那一份随这一行落盘
                    # （只有真洗出来时才写；"没有这一格" = 没洗过 / 洗不出来）。
                    washed_relay=wash)
            except Exception as exc:  # noqa: BLE001 —— D4：写口抛什么都要落成红读数
                # 同上一支：判词没有落点也是「这一份没查成」，不许把异常抛给调用方。
                return {"failed": True, "checked": False, "reason": "ledger_unwritable",
                        "detail": (f"pending 台账写不进去（{type(exc).__name__}: {exc}）⇒ "
                                   "这一份没查成（判词没有落点，必须重审）"),
                        "passes": passes, "manuscript": rel,
                        "secretary_judge": (dict(judged[-1].get("judgment") or {})
                                            if judged else {})}
            # 2026-12-09（probe-resubmit）：fault 落在签之后 ⇒ 同 sha 的签标 withdrawn。
            # 位置就在这一行落盘之后、返回之前：签文件还在盘上（留证），读侧不再短接。
            if stopped == "rejected" and pending:
                self._withdraw_sign_after_fault(sha=sha, row=pending)
            # 洗过的转达要递到送审者，不是只写进 V 自己的账（见
            # `_relay_unregistered_wash` 的 docstring：pending 行 F 读不到）。
            if wash and pending:
                relay = self._relay_unregistered_wash(wash=wash, pending=pending,
                                                      verdict=last)
        # ---- 2026-11-16（SG1 ⑤⑥⑦）：未在册这一支的 V 稿 ------------------------
        #
        # 判据与在册那一支同一处（`_v_review_should_be_written`）：这一行是对稿的
        # 否定判定就落（秘书轴 fault，或 pending 行 verdict=有毛病 —— 依赖面审计
        # 折出来的那一档，STALLFIX ②）。
        # 幂等键走 pending 台账锚点（`verifications/pending/<sha>.jsonl` +
        # verification_id）—— 未在册的行没有 `review_call`，不能拿它当键。
        v_review: dict[str, Any] = {}
        if (pending and pending.get("checked") is not False
                and self._v_review_should_be_written(_last_judgment, pending)):
            v_review = self._publish_v_review(
                row=pending, manuscript=rel, judgment=_last_judgment,
                verdict=last, statement_id="")
        reading = dict(block_write.get("reading") or {})
        return {"block": reading, "passes": passes, "manuscript": rel, "sha": sha,
                "stopped": stopped, "block_write": block_write,
                "issued": issued, "landed": landed,
                "pending": pending,
                #: C 段（未在册）：洗出来的那一段与"递到送审者没有"的读数。
                #: `_finish_unregistered` 不把它们放进工具返回值（`verify_tools` 的
                #: `returns` 没声明它们，多写一个键就是"声明 ⊆ 实跑"那条契约红）；
                #: 它们只供回路内部与判据读。
                "washed_relay": wash, "washed_relay_delivery": relay,
                #: 2026-11-06：轴那一格带到顶层（`_finish_unregistered` 原样搬到返回值）。
                "secretary_judge": (dict(judged[-1].get("judgment") or {})
                                    if judged else {}),
                "verdict": verdict_word, "findings": list(last.get("findings") or []),
                "defect_step": last.get("defect_step"),
                "unresolved_errors": int(last.get("unresolved_errors") or 0),
                #: 2026-11-16（SG1）：有毛病那一转落的 V 稿（未在册支）。
                "v_review": dict(v_review or {}),
                "reason": (("（未在册）" + (str(block_write.get("why") or "")
                                            or ("看过、没签：没有手稿（`proof_manuscript`）"
                                                "⇒ 这一签没有载体，签只能落在稿上")))
                           if stopped == "reviewed_unsigned"
                           else ("（未在册）"
                                 + (str(block_write.get("why") or "") if stopped == "signed"
                                    else (f"判「{verdict_word}」：负判不写手稿块，判词落 "
                                          f"`{VR.VERIFICATIONS_DIR}/{VR.PENDING_DIR_NAME}/`"
                                          f"（{pending.get('verification_id') or '没编号'}）"))))}

    def _review_unregistered_exhaustion(self, *, text: str, manuscript: str = "",
                                        no: int = 1) -> dict[str, Any] | None:
        """未在册的一份穷举证明：三轮会审 + 收方秘书落签块（2026-11-03）。

        ## 业主逐字（这是本方法存在的唯一理由）

        > 「E 在数值证明拿 V 签的时候流程和 F 一模一样，若未实现请先实现」

        ## 改前差在哪（三处，逐条对得上真机读数）

        1. E 没有「手稿」：穷举证据只有 `out/experiments/<实验号>/exhaustion.md`
           （②③ 的读数，没有 `## 证明` 那一节）⇒ `_review_unregistered_prose` 的入口
           守卫（只认 `reports/f-proof*.md`）把它拒成 `bad_manuscript_path`；
        2. 收方没有人：`vsigns.SECRETARY_OF` 只有 F / B ⇒ E 派 V 的那一签
           「能颁发、没人能落」（`not_a_secretary`），稿上永远没有签块；
        3. 签是自报的：`experiments.observations.e_signature.signed_by="V"` 是 E 在
           `build_experiment` 里自己写的（`numericproof.suspect_self_signed` 报的就是它）。

        改后这一支与 F 那条路同一套：同一份 `reports/*.md` 手稿形状、同一次
        `vsigns.issue()` 出信封、同一个收方秘书的落签方法（`land_unregistered_sign`，
        块的 9 格、`手稿号`、`正文sha` 全由 `vsigns` 那一侧判）、同一个系统计数落签
        （`sign_counting`：V 只裁不定不落，一次判定不发签，够不够由台账现数）。

        ## 与 F 的差别只有两点（都是业主裁定，不是残留）

        1. 判词从哪来：散文那一支问模型（冷启动逐行读），这一支走七项机械会审
           （`exhaustionreport.review`，2026-10-23 的既定口径：机械可核的事实不该让
           模型判）；
        2. 门槛是几次：E 这一档的 `need` 是 1（业主 2026-11-17：实验侧报告不承重、
           承重的是程序；从三次降成一次），F / B 仍是 `SIGN_STREAK_NEED`（3）。

        改前这一支把同一份确定性判词在一次调用里重跑 `need` 遍，再把结果当成"连续
        `need` 次过审"去发签 —— 那不是多次独立判定，是「一次判词复制多份」。现在
        `_review_exhaustion_rounds` 一次调用只跑一轮，够不够由计数层现数
        （机械行整组只算 1 轮；E 的 need=1 下够，F/B 的 need=3 下永远不够）。

        ## 为什么正判也要落一行 pending

        B 的入库闸（`numericproof.filing_problems`）认 E 这一路的第三方签字时读的是
        `verifications/pending/<对象 sha>.jsonl`（`latest_third_party_sign` 的第二路）。
        F 那一侧 B 读的是手稿块（`manuscript_sign_standing`），E 这一侧两条都读 ——
        所以正判时"手稿块"与"台账行"都要落：少前者，E 的稿上没有签；少后者，
        B 即使看到块也过不了 `proof` 档的第三方签字闸。

        返回 `None` = 这一份不是穷举型证据 / 找不到 E 的手稿（交给散文与 pending 那两支）；
        否则返回与 :meth:`_review_unregistered_prose` 同形的 dict（`_finish_unregistered` 读）。
        """
        ctx, early = self._read_unregistered_exhaustion_ctx(
            text=text, manuscript=manuscript)
        if ctx is None:
            return early
        # ---- 一次机械会审；够不够由 V 计划的那一趟数判（穷举档 = 1 趟，见业主 2026-11-17） ----
        _plan = _RP.plan(_RP.KIND_EXHAUSTION)
        need = int(_plan["rounds_planned"])
        failure, judged, passes, stopped, reviewed = self._review_exhaustion_rounds(
            body=ctx["body"], exp_rows=ctx["exp_rows"], row=ctx["row"],
            rel=ctx["rel"])
        if failure is not None:
            # 缺材料 ⇒ 没查成的那份读数原样返回（不是负判：这一份没审下来）；
            # 已判过的几转照旧带出去（轴读数不许丢），空表 = 一转都没判到。
            failure = dict(failure)
            failure["secretary_judge"] = (dict(judged[-1].get("judgment") or {})
                                          if judged else {})
            #: 会审七项读数不能丢（detail 里承诺了它在 `exhaustion_review` 里；缺材料
            #: 那一档同样是"会审跑完了、只是盘上缺一块"）。
            if reviewed:
                failure["exhaustion_review"] = dict(reviewed)
            return failure
        return self._finish_unregistered_exhaustion(
            body=ctx["body"], rel=ctx["rel"], sha=ctx["sha"], no=no, need=need,
            passes=passes, judged=judged, reviewed=reviewed, stopped=stopped,
            plan=_plan)

    def _read_unregistered_exhaustion_ctx(
        self, *, text: str, manuscript: str = "",
    ) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
        """未在册穷举证明的「读稿 / 比对」那一段（2026-11-09 从同名大函数拆出）。

        返回 `(ctx, early)`：

        - `ctx is None` ⇒ 原样返回 `early`（它可能是 `None`：这一份不是穷举型证据 /
          找不到稿 / 没有 `## 证明` 那一节 —— 交给散文与 pending 两支）；
        - 否则 `ctx` 是 `{"body", "rel", "sha", "exp_rows", "row"}`，交给三轮会审那一段。

        为什么单独一个方法：`_review_unregistered_exhaustion` 原来 206 行（repo survey
        的软判据按函数量体量），而这一段与后两段没有共享状态 —— 它只把"这一份稿是
        哪一份、正文是哪一份、属于哪条实验"钉住，后面两段只读它交出来的读数。
        行为逐字不变：搬的是整段（缩进与注释不动），早退只是把 `return X` 写成
        `return None, X`。
        """

        from .. import depsection as _DS
        from .. import exhaustionreport as _ER
        from .. import numericproof as _NP
        from .. import vsigns as _VS

        body = str(text or "")
        rel = str(manuscript or "").strip().replace("\\", "/")
        explicit = bool(rel)
        # ---- 只认参数给的那份手稿（与 F 那一支同一条入口守卫） -------------------
        #
        # 为什么不按证明栏自己去实验台账里反查一份稿：F 的落块那一路也只认
        # `proof_manuscript` 参数（`agent_v.core._review_unregistered_prose` 的入口守卫）——
        # "谁送审"由送审方点名，V 不替它去盘上猜一份（猜错就把签盖到别人那份稿上）。
        # 两条实验共用同一份程序时，"按 `code_path` 反查"还会挑到第一条（真机形态），
        # 签核的就会是别人那份报告的 sha。所以 E 要拿到手稿签块，就在送审时点名那份稿
        # （`E.run_experiment` 的返回值里 `proof_manuscript` 就是这一格）。
        if not rel or not _ER.is_manuscript_relpath(rel):
            return None, None
        # 这份稿属于哪条实验：稿名里那个实验号是唯一不会歧义的键（两条实验共用
        # 同一份程序时，按 `code_path` 反查会挑到第一条 —— 那样签核的是别人那份报告）。
        eid = _ER.experiment_id_of_manuscript(self.workspace_root, rel)
        read = _ER.read_proof_manuscript(self.workspace_root, rel)
        if not read.get("ok"):
            if not explicit:
                # 稿是"按证明栏反查出来的"、而盘上没有 ⇒ 这一档不是"送审指错了稿"，
                # 而是"这一条还没有那份手稿"（存量工作区就是这个形态）⇒ 退回 pending
                # 那一支（老行为：结论照样落盘，只是没有稿可签）。
                return None, None
            return None, {"failed": True, "reason": "manuscript_missing",
                          "detail": (f"`{rel}` 读不出来（{read.get('state')}："
                                     f"{'；'.join(str(p) for p in read.get('problems') or [])}）⇒ "
                                     "这一份没审成（未在册的穷举证明要指向盘上那一份稿）"),
                          "passes": [], "manuscript": rel}
        on_disk = str(read.get("proof_body") or "").strip("\n")
        if not on_disk.strip():
            # 2026-11-09（D4）：缺节与空节分开说；"文件在、但没有 `## 证明`"不许被读成
            # "证明正文是空的"（更不许拿 `## 依赖` 或整份全文顶替）。
            _proof_state = str(read.get("proof_state") or "")
            _absent = _proof_state == _DS.PROOF_ABSENT
            return None, {"failed": True,
                          "reason": ("manuscript_has_no_proof_section" if _absent
                                     else "manuscript_empty"),
                          "detail": (f"`{rel}` 里没有 `{_DS.SECTION_PROOF}` 那一节 ⇒ "
                                     "没有可审/可签的对象（缺节不等于「证明为空」）"
                                     if _absent else
                                     f"`{rel}` 的 `{_DS.SECTION_PROOF}` 那一节没有正文 ⇒ "
                                     "没有可审/可签的对象"),
                          "passes": [], "manuscript": rel}
        if not body.strip():
            body = on_disk
        elif VR.text_sha(on_disk) != VR.text_sha(body):
            return None, {"failed": True, "reason": "proof_text_mismatch",
                          "detail": (f"参数给的正文与 `{rel}` 的「## 证明」不是同一份"
                                     f"（参数 sha {VR.text_sha(body)[:12]}…，盘上 "
                                     f"{VR.text_sha(on_disk)[:12]}…）⇒ 拒绝：签会盖错一份正文"),
                          "passes": [], "manuscript": rel}
        # 实验表只在"这份稿确实要审"之后才读（上面几支早退的路根本不看它，读整表是白读）；
        # 这一行（稿属于哪条实验）与 `is_exhaustion_column` 都只用这一次读的结果。
        exp_rows: list = []
        try:
            if self.store is not None:
                exp_rows = list(self.store.rows("experiments"))
        except (StoreError, AttributeError, TypeError):
            exp_rows = []
        row = next((dict(r) for r in exp_rows
                    if str(r.get("experiment_id") or "") == eid), None)
        if not _ER.is_exhaustion_column({"proof_text": body}, exp_rows):
            return None, None
        # 2026-11-04（审计缺陷 ③）：缺 `## 依赖` 段不许签（空表合法）。
        _section = _DS.parse_dependency_section(read.get("text") or "")
        if not _section.get("present"):
            return None, {"failed": True, "reason": "dependency_section_missing",
                          "detail": (f"`{rel}` 里没有 `## 依赖` 那一节（三列表）⇒ 不审、不落签："
                                     "依赖面只能从稿的这一节读；没有引用也要写一张空表"
                                     "（表头在、0 行）"),
                          "passes": [], "manuscript": rel}
        if str(_section.get("refused") or "").strip():
            return None, {"failed": True, "reason": "dependency_section_unreadable",
                          "detail": (f"`{rel}` 的 `## 依赖` 段不合格"
                                     f"（{_section.get('refused')}）⇒ 不审、不落签"),
                          "passes": [], "manuscript": rel}
        sha = _PR.proof_sha(body)
        already = _VS.manuscript_sign_standing(read.get("text") or "", proof_sha=sha,
                                              manuscript_path=rel,
                                              root=self.workspace_root)
        if str(already.get("state") or "") == "signed":
            return None, {"block": already, "passes": [], "manuscript": rel, "sha": sha,
                          "already": True,
                          "reason": (f"`{rel}` 里已经有盖住这一份正文的签块"
                                     f"（{already.get('why')}）⇒ 不重复审、不重复写")}
        return {"body": body, "rel": rel, "sha": sha, "exp_rows": exp_rows,
                "row": row}, None

    def _finish_unregistered_exhaustion(
        self, *, body: str, rel: str, sha: str, no: int, need: int,
        passes: list[dict[str, Any]], judged: list[dict[str, Any]],
        reviewed: dict[str, Any], stopped: str,
        plan: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """未在册穷举证明的「判定分支」：落 pending 台账 + 颁发/落签 + 返回值。

        2026-11-09 从 `_review_unregistered_exhaustion` 拆出（同一笔拆函数）。搬的是
        整段（缩进与注释不动）：`stopped == "signed"` 时三转各落一行 pending、再把
        整份读数交给 `_issue_and_land_unregistered`（V 只颁发，块由收方秘书落）；
        负判只落判词那一行。返回值的形状与拆之前逐字相同。
        """

        at = _now_iso()
        last = judged[-1]["verdict"] if judged else {}
        verdict_word = "成立" if stopped == "signed" else VR.read_verdict(last)
        streak = len(judged) if stopped == "signed" else 0
        pending: dict[str, Any] = {}
        issued: dict[str, Any] = {}
        landed: dict[str, Any] = {}
        block_write: dict[str, Any] = {
            "written": False, "idempotent": False, "missing": False,
            "state": "not_attempted", "path": rel, "line": 0, "reading": {},
            "code": "", "body_mismatch": False, "body_sha256": "", "signed_sha256": "",
            "why": ("负判不写手稿块（V 只颁发；块只由收方秘书落）"
                    if stopped != "signed" else "没有手稿落点"),
        }
        # ---- 台账那一行：正判也要落（B 的第三方签字闸读的就是它） ----
        #
        # 2026-11-05 晚：正判那一档与散文那条路同一把尺 —— 一转一行，三转就是三张
        # 真票（`verification_id` / `at` / `proof_sha256` 齐全），签的 `passes` 直接从
        # 这三行取；负判只落判词那一行（负判不是签）。改前正判也只落一行、`passes` 三格
        # 是空的 ⇒ `sign_object_gate` 的 `passes_incomplete` 会拒它。
        _producer_hint, _producer_code, _producer_name = self._producer_context()
        #: 2026-11-17（系统计数）：穷举这一支同样是"一次送审 = 一趟 review_call"，
        #: 一轮一行、行行带号（与散文那一支同一把尺）。
        review_call = uuid.uuid4().hex[:12]
        try:
            if stopped == "signed":
                pending_rows = [VR.record_pending_sign(
                    self.workspace_root, proof_text=body, verdict=judged[i]["verdict"],
                    verifier=self.actor,
                    object_sha256=str(reviewed.get("report_sha256") or ""),
                    object_path=(str(reviewed.get("report_path") or "") or rel),
                    #: 这一签盖的是哪一份稿（签的载体）= 这一趟审的那一份手稿；
                    #: `object_path` 那一格是被审的对象（E 的穷举报告），认签的
                    #: （稿路径, 正文 sha）要用前者（2026-12-09）。
                    manuscript=rel,
                    producer_path=rel, producer_code=_producer_code,
                    roster_role=_producer_hint,
                    producer_name=_producer_name,
                    secretary_judge=judged[i].get("judgment"),
                    review_call=review_call, review_pass=int(judged[i]["pass"]),
                    #: 2026-12-10（业主）：V 的计划随行落盘（稿件类型 → 审法 / 趟数）。
                    #: 未在册这一支改前连 `review_scope` 都没写 ⇒ 盘上读不出"这一趟
                    #: 只判一轮"，读侧只能拿外层常数 3 去数（真机 000067/000068）。
                    review_plan=plan,
                    at=judged[i].get("at"))
                    for i in range(len(judged))]
                pending = pending_rows[-1] if pending_rows else {}
                passes = _passes_with_tickets(passes, pending_rows)
            else:
                pending = VR.record_pending_sign(
                    self.workspace_root, proof_text=body, verdict=last,
                    verifier=self.actor,
                    object_sha256=str(reviewed.get("report_sha256") or ""),
                    object_path=(str(reviewed.get("report_path") or "") or rel),
                    manuscript=rel,
                    producer_path=rel, producer_code=_producer_code,
                    roster_role=_producer_hint,
                    producer_name=_producer_name,
                    secretary_judge=(judged[-1].get("judgment") if judged else None),
                    review_call=review_call,
                    review_pass=(int(judged[-1]["pass"]) if judged else None),
                    review_plan=plan,
                    at=(judged[-1].get("at") if judged else ""))
        except Exception as exc:  # noqa: BLE001 —— D4：写口抛什么都要落成红读数
            # 穷举那一支的 pending 写口同理：改前只收 VerificationError / OSError。
            return {"failed": True, "checked": False, "reason": "ledger_unwritable",
                    "detail": (f"pending 台账写不进去（{type(exc).__name__}: {exc}）⇒ "
                               "这一份没查成（判词没有落点，必须重审）"),
                    "passes": passes, "manuscript": rel,
                    "secretary_judge": (dict(judged[-1].get("judgment") or {})
                                        if judged else {})}
        # 2026-12-15：未在册穷举这一支的判词也要落成义务。与在册散文分支同一处口径
        # （`_record_obligations`）：负判 ⇒ 开给 E 的改稿复送义务，正判 ⇒ 收口。
        # 判据打桩的仍是 `_record_obligations`：摘掉它必须让义务判据变红。
        obligation = self._record_obligations(pending) if pending else {}
        if obligation.get("state"):
            self._emit(f"verify_proof(未在册·穷举)：义务 {obligation.get('state')}"
                       f"（{obligation.get('reason') or '没有读数'}）")
        # 2026-12-09（probe-resubmit）：穷举这一支的负判同样要撤掉同 sha 的签。
        if stopped == "rejected" and pending:
            self._withdraw_sign_after_fault(sha=sha, row=pending)
        if stopped == "signed":
            block_write, issued, landed = self._issue_and_land_unregistered(
                rel=rel, sha=sha, streak=streak, need=need,
                passes=passes, at=at, block_write=block_write,
                ledger=_pending_ledger_ref(pending))
        reading = dict(block_write.get("reading") or {})
        return {"block": reading, "passes": passes, "manuscript": rel, "sha": sha,
                "stopped": stopped, "block_write": block_write,
                "issued": issued, "landed": landed, "pending": pending,
                #: 2026-11-06：轴那一格带到顶层（与散文那一支同形；穷举支的 source
                #: 是 `exhaustion_report`，不是秘书）。
                "secretary_judge": (dict(judged[-1].get("judgment") or {})
                                    if judged else {}),
                "verdict": verdict_word, "findings": list(last.get("findings") or []),
                "defect_step": last.get("defect_step"),
                "unresolved_errors": int(last.get("unresolved_errors") or 0),
                "reason": ("（未在册·穷举）"
                           + (str(block_write.get("why") or "") if stopped == "signed"
                              else (f"判「{verdict_word}」：负判不写手稿块，判词落 "
                                    f"`{VR.VERIFICATIONS_DIR}/{VR.PENDING_DIR_NAME}/`"
                                    f"（{pending.get('verification_id') or '没编号'}）")))}

    def _review_exhaustion_rounds(
        self, *, body: str, exp_rows: list, row: dict[str, Any] | None, rel: str,
    ) -> tuple[dict[str, Any] | None,
               list[dict[str, Any]], list[dict[str, Any]], str, dict[str, Any]]:
        """未在册穷举证明的机械会审：一次核对，够不够由系统计数判。

        ## 判词从哪来（2026-10-23 业主裁定仍然有效）
        穷举证据不按散文证明那样逐行问模型，而是重读盘上那一份报告
        （`out/experiments/<实验号>/exhaustion.md` 的 ②③ 读数）：程序在不在、
        搜索空间的数与代码对不对得上、剪枝/对称性有没有解释、边界写没写、结论是不是
        穷尽。它是确定性核对 —— 同一份输入跑几遍都是同一份判词，所以

        ## 2026-11-17（业主裁定）：这一支只判一轮
        E 这条路的过审门槛是 1（`verifications.EXHAUSTION_SIGN_STREAK_NEED`）：
        实验侧报告不承重（承重的是程序），不需要像 F / B 那样连判三次。
        改前这里 `for n in range(1, need + 1)` 把同一份判词重跑 `need` 遍、再当
        "三轮连续过审"去发签 —— 那不是三次独立判定，是「一次判词复制 need 份」。
        现在一次调用只跑一轮：`need` 只交给计数层（`sign_counting`）当门槛，
        不再决定这里跑几遍。

        ## 三态（第一个返回值）
        `None` = 这一趟审下来了，`stopped` 是 `"signed"` / `"rejected"`；
        非 `None` = 缺材料 ⇒ 调用方原样返回它，那是「没查成」
        （`reason=MISSING_MATERIAL_REASON`），不是负判 —— 负判是审了、结论不是成立。

        `judged` / `passes` 各一项（这一轮），`terminal` 只标在那一项上。
        """
        from .. import exhaustionreport as _ER

        judged: list[dict[str, Any]] = []
        passes: list[dict[str, Any]] = []
        stopped = ""
        reviewed = _ER.review(workspace_root=self.workspace_root,
                              statement={"proof_text": body}, experiments=exp_rows,
                              # 钉到这份稿自己那条实验（`experiment_row` 优先于按程序反查）
                              experiment_row=row)
        verdict = _ER.verdict_of(reviewed)
        word = str(verdict.get("verdict") or "")
        missing = [str(m) for m in (reviewed.get("missing") or [])]
        missing_detail = missing_material_detail(verdict, missing)
        if missing_detail:
            self._emit(f"verify_proof(未在册·穷举)：缺材料 —— 没查成（{missing}）")
            return ({"failed": True, "reason": MISSING_MATERIAL_REASON,
                     "detail": missing_detail, "passes": passes, "manuscript": rel},
                    judged, passes, stopped, reviewed)
        #: p247：穷举这一档没有 V 的散文回复 —— 轴由机械会审自己的两态读数给
        #: （`_ER.VERDICT_OK` ⇒ clean / `_ER.VERDICT_BAD` ⇒ fault），并写成与
        #: 秘书判定同形的 `secretary_judge`（`source=exhaustion_report`）。这不是
        #: 按 V 的 `verdict` 字面定轴：这一格的 `verdict` 就是会审的机械结论本身。
        _axis = ("clean" if word == str(_ER.VERDICT_OK)
                 else ("fault" if word == str(_ER.VERDICT_BAD) else ""))
        judgment = {
            "checked": bool(_axis), "axis": _axis, "decision": word,
            "reason": str(reviewed.get("why") or reviewed.get("reason") or ""),
            "basis": [f"exhaustion_report={word}"],
            "source": "exhaustion_report",
            "defect_step": verdict.get("defect_step"),
        }
        judged.append({"pass": 1, "verdict": verdict, "judgment": judgment,
                       "at": _now_iso()})
        passes.append({"pass": 1, "axis": _axis, "verdict": word,
                       "unresolved_errors": int(verdict.get("unresolved_errors") or 0),
                       "defect_step": verdict.get("defect_step"),
                       "terminal": ""})
        self._emit(f"verify_proof(未在册·穷举)：{word}"
                   f"（{len(reviewed.get('checks') or [])} 项检查）")
        stopped = "signed" if _axis == "clean" else "rejected"
        passes[-1]["terminal"] = stopped
        return None, judged, passes, stopped, reviewed

    def _issue_and_land_unregistered(self, *, rel: str, sha: str, streak: int,
                                     need: int,
                                     passes: list[dict[str, Any]], at: str,
                                     block_write: dict[str, Any],
                                     ledger: str = ""
                                     ) -> tuple[dict[str, Any], dict[str, Any],
                                                dict[str, Any]]:
        """未在册正判的那一笔：V 出信封，秘书落（2026-11-03 件三）。

        为什么单独一个方法：`_review_unregistered_prose` 已经接近 200 行（repo survey
        的软判据按函数量体量），把"颁发 + 落签"这一段抽出来，判据那一边一行不增。

        ## `ledger`：这一签的独立背书（2026-11-05 晚，业主）
        没号那一档的 `ledger` 必须是 `verifications/pending/<正文sha>.jsonl#u-<号>`
        （调用方给，:func:`_pending_ledger_ref` 是唯一的拼法）。改前这里写死
        `f"{rel}#V签"` —— 那正是「稿头自述当台账」的假签形状（真机
        `b-proof-000016` / `f-proof-plan-000011`），`vsigns.sign_object_gate` 现在会拒它。

        ## V 只做颁发这一半（结构判据，不靠约定）
        改前这里直接 `vsigns.land(by=<从 conductor 读来的角色>)` —— `by=` 只是 V 的代码
        写的一句话，"落签在秘书"是约定的。现在落签只经
        :meth:`Secretary.land_unregistered_sign`：V 把 `vsigns.issue()` 的整份返回交过去，
        块落哪一份稿、台账位翻不翻，都由秘书那一侧判（`agent_v/` 里 0 处签写口）。

        收方身份（`by=` 与信封的 `to`）也由秘书给（`Secretary.actor_label`）：它是
        "这一签该由谁落"的唯一来源；读不到 ⇒ 空串 ⇒ 能颁发、不能落块，不猜一个 F/B。

        返回 `(block_write, issued, landed)`：三格都是读数，`block_write` 是收尾
        （`_finish_unregistered`）读的那一格。
        """
        from .. import vsigns as _VS

        # ---- K6①：签发之前核版本（业主 2026-11-18：判词挂「V 读到的那一版」）----
        #
        # `sha` 是这一趟读到的正文 sha（台账行 / V 稿用的同一格）。V 读 v1 之后、
        # 签发之前盘上被改成 v2 ⇒ 不许把 v1 的判词签成 v2 的签；受控拒
        # `proof_changed_since_dispatch`，台帐行 / V 稿仍只挂 v1。
        from ..v_sign_flip import _proof_freshness_problem

        _freshness = _proof_freshness_problem(self.workspace_root, rel, sha)
        if _freshness:
            block_write.update(
                written=False, idempotent=False, missing=False, state="refused",
                path=str(rel),
                code=str(_freshness.get("code") or VR.PROOF_CHANGED_SINCE_DISPATCH),
                why=str(_freshness.get("why") or ""))
            return block_write, {}, {}
        sec = self._secretary()
        who = ""
        if sec is not None:
            try:
                who = str(getattr(sec, "actor_label", "") or "")
            except Exception:  # noqa: BLE001 —— 读不到收方不是失败：就是"没有收方秘书"
                who = ""
        issued: dict[str, Any] = {}
        landed: dict[str, Any] = {}
        try:
            issued = _VS.issue(
                self.workspace_root, artifact_sha=sha, streak=streak, need=need,
                artifact_path=rel, ledger=ledger, statement_id="",
                # `proof_no` 在写侧退役（业主 2026-11-11）：不再往签文件里传这一格。
                passes=passes, at=at, by=who,
                # VJ-07：签发者是这一个 V 实例（不是角色名 "V"）。
                issuer=self.actor,
                # 签成功那一刻顺手把稿置为已提交（甲，2026-11-11）：V 手里有 store 就接线。
                store=self.store)
        except Exception as exc:  # noqa: BLE001 —— 颁发抛了也要如实报
            issued = {"written": False, "reason": (
                f"颁发那一笔抛了（{type(exc).__name__}: {exc}）"), "path": ""}
        if issued.get("written") or issued.get("idempotent"):
            land_fn = getattr(sec, "land_unregistered_sign", None) if sec is not None else None
            if not callable(land_fn):
                # 反真空的那一档：方法被摘掉 / 这一趟没有秘书 ⇒ 签颁发了也没人落块。
                landed = {
                    "landed": False, "state": "refused", "code": "no_landing_method",
                    "reason": (f"{self.secretary_problem or '这一趟没有落签的秘书'}"
                               " ⇒ 签已颁发，但没有人落块：F 的读数仍是「待签」"),
                    "manuscript_write": {}, "ledger_bit": "not_attempted", "by": who}
            else:
                try:
                    landed = land_fn(issued)
                except Exception as exc:  # noqa: BLE001 —— 签已颁发，落签抛了要如实报
                    landed = {"landed": False, "state": "refused", "code": "land_raised",
                              "reason": f"落签那一笔抛了（{type(exc).__name__}: {exc}）",
                              "manuscript_write": {}, "ledger_bit": "not_attempted",
                              "by": who}
        mw = dict(landed.get("manuscript_write") or {})
        block_write.update(
            written=bool(mw.get("written")),
            idempotent=bool(mw.get("idempotent")),
            missing=bool(mw.get("missing")),
            state=str(mw.get("state") or (
                "failed" if (issued.get("written") or issued.get("idempotent"))
                else "not_attempted")),
            path=str(mw.get("path") or rel),
            line=int(mw.get("line") or 0),
            reading=dict(mw.get("reading") or {}),
            code=str(landed.get("code") or mw.get("code") or ""),
            body_mismatch=bool(landed.get("body_mismatch")),
            body_sha256=str(mw.get("body_sha256") or ""),
            signed_sha256=str(mw.get("signed_sha256") or ""),
        )
        if block_write["written"]:
            block_write["why"] = (
                f"签由收方秘书 {who or '（没有收方秘书）'} 落进 `{rel}`"
                f"（连续 {streak}/{need} 成立；V 只颁发，不写块）")
        elif issued.get("written") or issued.get("idempotent"):
            block_write["why"] = (
                f"签已颁发（`{issued.get('path') or '签文件'}`，信封→"
                f"{who or '（没有收方秘书）'}），但块没落："
                f"{landed.get('reason') or issued.get('reason') or '没有理由'}")
        elif str(issued.get("code") or "") == _VS.STATEMENT_ID_MISSING:
            # 2026-11-05（业主）：没有命题号就没有可签的对象。这一档不是"签发失败"
            # （那会让调用方去重试），是"这一份稿还不能签"：先登记拿到号，再带号送审。
            block_write.update(state="refused", why=str(issued.get("reason") or ""))
        else:
            block_write["why"] = (
                f"签发没成（`{issued.get('path') or '签文件'}`）："
                f"{issued.get('reason') or '没有理由'}；块没落")
        return block_write, issued, landed

    def _finish_unregistered(self, out: dict[str, Any], *, no: int,
                             got: Mapping[str, Any]) -> dict[str, Any]:
        """未在册手稿那一支的收尾（键集与另几条返回路径相同）。

        2026-11-06：轴那一格（`checked` / `axis` / `source` / `defect_step` / `reason`）
        由 :func:`_unregistered_secretary_judge` 带到返回值顶层 —— 与在册那一支的
        `secretary_judge` 同形。改前它只躺在 `review_passes` 与 pending 台账行上，
        调用方读返回值拿不到"轴是什么、谁判的"。
        """
        # ---- A1（2026-11-28，fixvidem）：未在册这一支的复用读数 ----------------
        #
        # `_review_unregistered_prose` 在模型调用之前返回 `reused`（同一份正文已判过、
        # 这次没有新输入）；这里把它原样交回，`kind=reused_verdict` / `reason=already_judged`。
        if bool(got.get("reused")):
            _r = dict(got.get("reused") or {})
            out.update(_r)
            self._emit(f"verify_proof(未在册)：复用 `{_r.get('ledger')}` 的判词"
                       "（这次没有新输入；不调模型、不落新行）")
            return out
        if bool(got.get("failed")):
            out.update(checked=False, reason=str(got.get("reason") or ""),
                       detail=str(got.get("detail") or ""),
                       review_passes=list(got.get("passes") or []),
                       secretary_judge=_unregistered_secretary_judge(got))
            #: 会审的七项读数照带（缺材料那一档也一样：读数是正本，不因没查成而丢）。
            review = dict(got.get("exhaustion_review") or {})
            if review:
                out["exhaustion_review"] = review
                out["checks"] = list(review.get("checks") or [])
                out["missing"] = list(review.get("missing") or [])
            self._emit(f"verify_proof(未在册)：没查成（{got.get('reason')}）")
            return out
        stopped = str(got.get("stopped") or "")
        block = dict(got.get("block") or {})
        pending = dict(got.get("pending") or {})
        # ---- 2026-11-04：同一份正文已经签过 ⇒ 不重复审、不重复写，读数按「已签」报 ----
        #
        # `_review_unregistered_prose` / `_review_unregistered_exhaustion` 的 already 支
        # 不给 `stopped`（它没判任何一转）；改前它落到下面"负判"那一支，于是返回值说
        # 「判「成立」：负判不写手稿块」—— 而盘上明明有一块盖住同一份正文的签。
        # 这一格不是一条终局判定，是"这一份已经签过"：kind 与 detail 都按已签说，
        # `review_passes=[]`（这一趟零转），一个字节都不写。
        if bool(got.get("already")):
            out.update({
                "checked": True,
                "kind": "proof_unregistered_signed",
                "verdict": str(block.get("verdict") or got.get("verdict") or ""),
                "proof_sha256": str(block.get("proof_sha256") or got.get("sha") or ""),
                "signed_bit3": False,
                "review_passes": [],
                "secretary_judge": _unregistered_secretary_judge(got),
                "ledger": str(got.get("manuscript") or "") or str(block.get("ledger") or ""),
                # 同一份稿已经盖着这一份正文的签块：`manuscript_signed=True` 是事实
                # （不是这一趟写的，`written=False` + `already_signed=True` 把两件事分开）。
                "review_write": {
                    "manuscript_signed": True,
                    "manuscript_write": dict(block),
                    "sign_issued": False,
                    "written": False,
                    "filed": "not_read_by_v",
                    "already_signed": True,
                    "reason": (f"`{got.get('manuscript') or '（这一份稿）'}` 里已经有盖住"
                               "这份正文的签块 ⇒ 这一趟不重写（块仍是一行）"),
                },
                "reason": str(got.get("reason") or ""),
                "detail": (f"`{got.get('manuscript') or '（这一份稿）'}` 里已经有盖住同一份"
                           "正文的签块 ⇒ 这一趟不重复审、不重复写（签块仍是一行）。"
                           "这里 `signed_bit3=False` 是诚实的：没有命题行可翻；B 收录时"
                           "从稿上的那一块读到它。"),
            })
            self._emit(f"verify_proof(未在册)：already_signed（{out['reason']}）")
            return out
        manuscript_write = dict(got.get("block_write") or {})
        issued = dict(got.get("issued") or {})
        landed = dict(got.get("landed") or {})
        #: 负判的判词仍在 pending；正判那一档的 pending 三行就是这一签的票（没有手稿
        #: 的那一档不落签，见 `_finish_unsigned_review`）。
        pending_ledger = _pending_ledger_ref(pending) if pending else ""
        # ---- SGN1（2026-11-17 真机 lp-ball-5）：未在册的签落地 ⇒ 义务 + 真叫醒 B ----
        #
        # 改前这一支（未在册正判）从来不接 `_registration_after_*`：在册那两条支路
        # （`land_sign_without_ledger` / `sign_statement`）都有，而"没号也能签"这一条
        # 主路没有。真机读数：`statements` 0 行、`b-register@` 0 条、`role=B` 台账号
        # 0 趟，而 `reports/f-proof-000002/3.md` 上的签已经落了 —— 签一枚枚落地，
        # 没有一条命题被收编，`acceptance` 必红。
        #
        # 位置与在册那两处一致：签块真的落成之后、同一个返回之前（事务之外 ——
        # 开板项 / 召唤都要拿 `tasks` 的锁，见 `_registration_after_vsign`）。
        _registration: dict[str, Any] = {}
        if (stopped == "signed" and manuscript_write.get("written")
                and (issued.get("written") or issued.get("idempotent"))):
            _registration = VR.registration_after_unregistered_sign(
                store=self.store, root=self.workspace_root,
                manuscript=str(got.get("manuscript") or ""),
                sha=str(got.get("sha") or ""),
                at=str(pending.get("at") or block.get("at") or ""))
        if stopped == "signed":
            if manuscript_write.get("written"):
                record = (f"签块由收方秘书落进了 `{got.get('manuscript')}`（"
                          f"连续 {block.get('streak')}/{block.get('need')} 成立；"
                          f"背书台账 `{pending_ledger or '（没有）'}`）——B 收录这条命题时"
                          "从稿上读到它、按正文 sha 认领；这里 `signed_bit3=False` 是诚实的："
                          "没有命题行可翻。没有命题号是这一档的常态（业主 2026-11-05："
                          "V 不假定有号，全签在稿上）。")
            elif issued.get("written") or issued.get("idempotent"):
                # 2026-11-03 件一：V 只颁发。颁发了而没有收方秘书（父角色读不到 / 直调）
                # ⇒ 块没落，F 的读数仍是「待签」；不许拿"签已颁发"冒充"稿上有块"。
                record = (f"签已颁发（`{issued.get('path') or '（签文件）'}`，信封→"
                          f"{issued.get('envelope', {}).get('to') or '（没有收方秘书）'}），"
                          f"但收方秘书没落块：{landed.get('reason') or '没有理由'}；"
                          f"背书台账已在 `{pending_ledger or '（没有）'}`，B 收录时按正文 sha "
                          "认领（F 的读数仍是「待签」：块没落 = 稿上没有那一行）。")
            else:
                record = (f"这一份的签落在 `{pending_ledger or '（没有落点）'}`（没有手稿落点，"
                          "签块未尝试）——B 登记之后按正文 sha 认领；这里 `signed_bit3=False` 是诚实的："
                          "没有命题行可翻。")
        elif stopped == "reviewed_unsigned":
            # 2026-11-04（甲）：没有稿 ⇒ 只能"看过"，不能签。这一档不落任何签、
            # 不落 pending 台账（按 sha 可认领的那一行会被当成第三方签）。
            # 2026-11-10：名字不是签的载体（老盘历史名 / `notes/` / `e-num` / 缺 `.md` /
            # 认不出号的坏名）也走这一档 —— 三转读数照给、不构成签；那一档的理由在
            # `block_write.why` 里，经 `review_write` 带出去（下面这句话说的是"没给稿"那一档）。
            # 改前的另一支以 `MANUSCRIPT_NAME_PLAN` 为条件：它永远不成立
            # （`sign_carrier_reading` 对计划名读 ok=True / code=""，见探针读数）⇒ 删。
            record = ("看过、没签：这一趟只给了内联正文、没给 `proof_manuscript` ⇒ "
                      "没有可落签的载体 —— 签块、`## 依赖` 段、按号命名的稿这三样都只在"
                      "文件上，内联正文一样都做不到，所以这一签不签发、台账里也不留 "
                      f"sign 行。要签就把这份正文落成一份稿（`{_MFAM.MANUSCRIPT_ROOT}/<角色>/…` 或 `notes/…` 皆可，"
                      "三节 `## 命题` / `## 证明` / `## 依赖`），再带 `proof_manuscript` 送审。"
                      f"这一趟的判定（{got.get('verdict') or '（无结论）'}，"
                      f"{len(list(got.get('passes') or []))} 转）只作读数，不构成签。")
        else:
            record = (f"这一份判「{got.get('verdict') or ''}」：负判不写手稿块"
                      "（甲口径：`draft/178`「V 不写手稿里的签块」，块只由收方秘书落；"
                      "负判不是签）。判词已落 "
                      f"`{pending_ledger or '（pending 台账）'}`，F 的读数是「未通过」；"
                      "按缺陷改稿后再送，不签第 3 位、也不写重复块。")
        # SGN1：签落地那一刻"义务开没开、B 叫没叫醒"写进同一句 detail（报告里可读）。
        _wake = dict(_registration.get("wake") or {})
        if _registration:
            record += (f" 收编义务：{_registration.get('state') or '（没读到）'}"
                       f"（{_registration.get('reason') or '没有理由'}）")
        if _wake:
            record += (f"；已召唤/叫醒 B：{_wake.get('state') or '（没读到）'}"
                       f" {_wake.get('task_id') or ''}"
                       f"（{_wake.get('at') or '时刻没读到'}）。{_wake.get('reason') or ''}")
        # ---- 2026-11-16（SG1 ②/⑦）：未在册签上了 ⇒ 把签好的稿交出去 -------------
        _signed_delivery: dict[str, Any] = {}
        if (stopped == "signed" and manuscript_write.get("written")
                and (issued.get("written") or issued.get("idempotent"))):
            _signed_delivery = self._deliver_signed_manuscript(
                issuance={
                    "issued": True,
                    "writeback": {"manuscript_write": manuscript_write,
                                  "vsign": issued, "land": landed},
                    "streak": int(block.get("streak") or 0),
                    "need": int(block.get("need") or VR.SIGN_STREAK_NEED),
                    "review_call": str(pending.get("review_call") or ""),
                },
                row=pending, manuscript=str(got.get("manuscript") or ""),
                statement_id="")
        out.update({
            "checked": True,
            "kind": ("proof_reviewed_not_signed"
                     if stopped == "reviewed_unsigned"
                     else "proof_unregistered_signed" if stopped == "signed"
                     else "proof_unregistered_rejected"),
            "verification_id": str(pending.get("verification_id") or ""),
            "verdict": str(got.get("verdict") or block.get("verdict") or ""),
            "defect_step": got.get("defect_step"),
            "findings": list(got.get("findings") or []),
            "unresolved_errors": int(got.get("unresolved_errors") or 0),
            "proof_sha256": str(got.get("sha") or ""),
            "proof_chars": 0,
            "signed_bit3": False,
            "review_passes": list(got.get("passes") or []),
            "secretary_judge": _unregistered_secretary_judge(got),
            "ledger": pending_ledger or str(got.get("manuscript") or ""),
            # 2026-11-10：与在册那一支同形的"签落在稿上没有"读数。块落了就是
            # `manuscript_signed=True` + 行号；没落就必须有一句为什么（不静默）。
            "review_write": dict(
                _unregistered_writeback(
                    manuscript_write,
                    sign_issued=bool(issued.get("written") or issued.get("idempotent"))),
                #: 2026-11-16（SG1）：有毛病那一转落的 V 稿与交稿读数进这一格
                #: （不新增顶层键：`verify_proof` 的 `returns=` 在 FC-27 禁改区里）。
                v_review=dict(got.get("v_review") or {}),
                #: 2026-11-17（SGN1）：未在册的签落地 ⇒ 收编义务 + 召唤 B 的读数。
                registration=dict(_registration),
                signed_delivery=_signed_delivery),
            "reason": str(got.get("reason") or ""),
            "detail": record,
        })
        self._emit(f"verify_proof(未在册)：{out['kind']}（{out['reason']}）")
        return out

    def _review_without_statement(self, *, text: str, no: int) -> dict[str, Any] | None:
        """命题还没在册时的一次穷举型证据会审（D-34）；不归这一档 ⇒ `None`。

        为什么只接穷举型证据：那一档的会审是机械的（七项可核的事实：
        程序在不在、报告落没落、数字对不对得上……），不需要命题正文就能判 ——
        而普通逐行走查要"按写成后的样子整体重读"，缺了命题那一页就无从审
        （那一档仍按原样报 `statement_missing`）。

        ## 2026-11-04（业主裁定 甲）：这一支不再签

        改前这里落 `verifications/pending/<对象 sha>.jsonl` —— 那一行按对象 sha
        可认领，B 登记之后就是第三方签。而它拿到签的输入只有内联的证明栏：稿上没有
        签块、`## 依赖` 段没人写、也没有按号命名的稿。甲口径把这一档收成"看过、
        没签"：机械七项照跑（读数照给），但一个签字节都不落。E 要签就走
        `proof_manuscript`（`reports/e-proof-<实验号>.md`，`_review_unregistered_exhaustion`）。

        返回 `{"reviewed": {...}, "unsigned": True}`；缺材料时返回
        `{"reason": "missing_material", "detail": ..., "reviewed": {...}}`（一行都不落）。
        """
        if not str(text or "").strip():
            return None
        from .. import exhaustionreport as _ER

        exp_rows: list = []
        try:
            if self.store is not None:
                exp_rows = list(self.store.rows("experiments"))
        except (StoreError, AttributeError, TypeError):
            exp_rows = []
        if not _ER.is_exhaustion_column({"proof_text": text}, exp_rows):
            return None
        # 认行（K12 / EX-04，2026-11-19）：把这份稿自己点名的实验号交下去 ——
        # `review` 从本批起不再按正文 / 程序路径在整张表里兜底挑一条。稿头上
        # `- 实验号：exp:<号>` 是写侧与读侧的同一个约定（`experiment_id_from_text`
        # 是这层读法的唯一实现）；读不出号就不传，让 `review` 如实报缺材料。
        reviewed = _ER.review(workspace_root=self.workspace_root,
                              statement={"proof_text": text}, experiments=exp_rows,
                              experiment_id=_ER.experiment_id_from_text(text))
        _verdict = _ER.verdict_of(reviewed)
        _missing = [str(m) for m in (reviewed.get("missing") or [])]
        _missing_detail = missing_material_detail(_verdict, _missing)
        if _missing_detail:
            # ---- 缺材料 ⇒ 没查成（与在册那一支同一判据、同一文案）----
            #
            # 审计现场（draft/172 §三 P0-1）：改前这里直接 `record_pending_sign(verdict=
            # verdict_of(reviewed))`，而 `record_pending_sign` 过 `parse_verdict` ⇒
            # 「看不出来」折成「成立」落进 pending 台账。V 的冷启动逐字禁止这么做
            # （缺材料 ⇒ 没查成、台账里不留行）。所以护栏放在落盘之前，一行都不写。
            self._emit(f"verify_proof(未在册)：穷举会审缺材料 —— 没查成，不落 pending 行"
                       f"（{_missing}）")
            return {"reason": MISSING_MATERIAL_REASON, "detail": _missing_detail,
                    "reviewed": reviewed}
        # 2026-11-04（甲）：机械会审照跑，但不落签。没有手稿就没有签的载体：
        # 落一行 pending 等于给 B 一个"可按 sha 认领的第三方签"，而那正是要堵的口子。
        self._emit(f"verify_proof(未在册)：穷举型证据会审 ⇒ {_verdict.get('verdict')}"
                   "（看过、没签：没有手稿就没有签的载体）")
        return {"reviewed": reviewed, "unsigned": True,
                "sha": _PR.proof_sha(text), "proof_chars": len(str(text or ""))}

    def _finish_unsigned_review(self, out: dict[str, Any], *, statement_id: str, no: int,
                                got: Mapping[str, Any]) -> dict[str, Any]:
        """`_review_without_statement` 的收尾：没手稿 ⇒ 只给“看过、没签”的读数。

        ## 这一格不落签（2026-11-04 业主裁定 甲）

        改前它叫 `_finish_pending`：那一支会把判定落进
        `verifications/pending/`，让 B 能把它当成第三方签。现在这一条路没有手稿
        （签的载体），所以机械会审照跑、读数照给，但
        `verification_id=""`、`ledger=""`、`signed_bit3=False` —— 一个签字节都不落。
        要签就让 E 带 `proof_manuscript=reports/e-proof-<实验号>.md` 走手稿那一支。

        缺材料那一档（`got["reason"]` 非空）仍原样摊开七项读数：那是“没查成”，
        不是“看过”。
        """
        if str(got.get("reason") or ""):
            out["reason"] = str(got.get("reason"))
            out["detail"] = str(got.get("detail") or "")
            reviewed = dict(got.get("reviewed") or {})
            if reviewed:
                # 缺材料那一档：会审跑完了、七项读数在手上，而 detail 里承诺了
                # 「会审的七项读数在 exhaustion_review 里」⇒ 不带出来那句话就是假话。
                out["exhaustion_review"] = reviewed
                out["signer"] = str(reviewed.get("signed_by") or "")
                out["proof_authors"] = list(reviewed.get("proof_authors") or [])
                out["report_path"] = str(reviewed.get("report_path") or "")
            return out
        reviewed = dict(got.get("reviewed") or {})
        from .. import exhaustionreport as _ER

        verdict = _ER.verdict_of(reviewed)
        out.update({
            "checked": True,
            "kind": "numeric_evidence_reviewed_not_signed",
            "verification_id": "",
            "verdict": str(verdict.get("verdict") or ""),
            "defect_step": verdict.get("defect_step"),
            "findings": list(verdict.get("findings") or []),
            "unresolved_errors": int(verdict.get("unresolved_errors") or 0),
            "proof_sha256": str(got.get("sha") or ""),
            "proof_chars": int(got.get("proof_chars") or 0),
            "signed_bit3": False,
            "exhaustion_review": reviewed,
            "signer": str(reviewed.get("signed_by") or ""),
            "proof_authors": list(reviewed.get("proof_authors") or []),
            "report_path": str(reviewed.get("report_path") or ""),
            "checks": list(reviewed.get("checks") or []),
            "missing": list(reviewed.get("missing") or []),
            "ledger": "",
            "reason": ("看过、没签：命题还没在册，而这一趟只给了内联证明栏、"
                       "没给 `proof_manuscript` ⇒ 没有可落签的载体；"
                       "机械会审的七项读数照给，但一个签字节都没落"),
            "detail": (f"命题 {statement_id or '（还没落号）'} 这一趟没有可签的载体"
                       "（V 只读手稿，不查 statements）："
                       "穷举型证据的会审跑完了（七项读数在 `exhaustion_review` / "
                       "`checks` / `missing` 里），判定只作读数、不构成签，"
                       "也不落任何 pending 台账行。要签就让 E 带 "
                       f"`proof_manuscript={_MFAM.relpath('e-proof', '<实验号>')}` 送审："
                       "签块由收方秘书落回那一份稿，B 收录时从稿上读到。"),
        })
        self._emit(f"verify_proof(未在册)：{out['kind']}（{out['reason']}）")
        return out

    def _finish_numeric(self, out: dict[str, Any], *, statement_id: str, no: int,
                        row: Mapping[str, Any], reviewed: Mapping[str, Any],
                        v_review: Mapping[str, Any] | None = None,
                        signed_delivery: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """穷举型证据会审的收尾：台账那一行落地没有、五元位、返回值。

        这一段与 `verify_proof` 的普通收尾是同一套纪律（只认 `row` 上的 `checked`）：
        台账没落地就不许报"签住了第 3 位"；`成立` 才签；`有毛病` 照样留一行
        （那是"看过、结论是没过"的证据）。结论按两态读（`VR.read_verdict`）：
        老行上那个已取消的档（2026-11-02：连历史兼容读也不留）读成 `成立`。
        """
        sid = statement_id
        # 翻位那一步在秘书那一侧（业主 2026-10-29 追加口径）：`row.statement_writeback`
        # 是 record_verification 的"deferred"读数，真正的写回在 `out["sign_issuance"]` 里。
        writeback = dict((out.get("sign_issuance") or {}).get("writeback")
                         or row.get("statement_writeback") or {})
        if row.get("checked") is False:
            out.update({
                "checked": False,
                "review_write": writeback,
                "reason": f"ledger_row_lost：{row.get('reason') or '台账那一行没写成'}",
                "detail": (f"V 的会审结论是 {row.get('verdict')!r}，但台账那一行没落地 ⇒ "
                           "这一签没有落地、命题行的第 3 位也没改；必须重签"),
            })
            self._emit(f"verify_proof({sid})：{out['reason']} —— 台账里没有这一签")
            return out
        # 2026-12-15：在册穷举这一支的判词也要落成义务（与未在册穷举 / 散文分支同一处
        # 口径 `_record_obligations`）：负判 ⇒ 开给 E 的改稿复送义务，正判 ⇒ 收口。
        obligation = self._record_obligations(row)
        if obligation.get("state"):
            self._emit(f"verify_proof({sid})：穷举义务 {obligation.get('state')}"
                       f"（{obligation.get('reason') or '没有读数'}）")
        # ---- 2026-11-08：穷举这一路也不翻命题位 --------------------------------
        #
        # 与散文那条路同一把尺：签只落在稿上（侧文件 + 九格块），命题行的第 3 位与
        # 等级由 B 收录时按正文 sha 认领 / 现算。`signed_bit3` 恒 False；"签落地了
        # 没有"由 `sign_issuance.issued` 与 `writeback.manuscript_write` 两格回答。
        _ms_write = dict(writeback.get("manuscript_write") or {})
        _manuscript_signed = bool(_ms_write.get("written") or _ms_write.get("idempotent"))
        bits: dict[str, Any] = {}
        try:
            from .. import evidencebits as EB

            bits = EB.bits_of(proof=bool(str(row.get("proof_text") or "").strip()),
                              proof_process=str(row.get("proof_text") or ""))
        except Exception as exc:  # noqa: BLE001 —— 合成失败不影响台账那一行（它已经落盘）
            self._emit(f"verify_proof({sid})：五元位合成失败（{type(exc).__name__}: {exc}）")
        self._emit(f"verify_proof({sid})：{row['verification_id']} verdict={row['verdict']} "
                   f"signed_bit3=False（穷举型证据；签在稿上：{_manuscript_signed}）")
        if _manuscript_signed:
            self._emit(f"verify_proof({sid})：{VR.proof_label(sid, no)} 的签已由收方秘书"
                       "落回手稿；命题行等 B 收录")
        out.update({
            "checked": True,
            "verification_id": row["verification_id"],
            "verdict": row["verdict"],
            "defect_step": row["defect_step"],
            "findings": row["findings"],
            "unresolved_errors": row["unresolved_errors"],
            "proof_sha256": row["proof_sha256"],
            "proof_chars": row["proof_chars"],
            "signed_bit3": False,
            "reviewed_by": {},
            "bits": bits,
            "review_write": dict(writeback, manuscript_signed=_manuscript_signed,
                                 filed="not_read_by_v",
                                 #: 2026-11-16（SG1）：V 稿与交稿读数（不新增顶层键）。
                                 v_review=dict(v_review or {}),
                                 signed_delivery=dict(signed_delivery or {})),
            "ledger": f"verifications/{sid}.jsonl#{row['verification_id']}",
            "reason": f"{row['verification_id']}：{row['verdict']}"
                      + ("（签在稿上；命题行由 B 收录时认领）"
                         if _manuscript_signed else "（不签：签没落成）"),
            "checks": list(reviewed.get("checks") or []),
            "missing": list(reviewed.get("missing") or []),
        })
        return out

    def list_verifications(self, statement_id: str = "", limit: Any = None, **kw: Any) -> dict[str, Any]:
        """列验证台账（可按命题过滤；`limit=None` = 全量，不是"零条"）。"""
        del kw
        lim = None if limit is None else max(0, int(limit))
        # 2026-12-16：先取全量再按 limit 截。`VR.list_verifications` 在给了 limit 时
        # 已经截断（v_rowread.py 的 `out[-limit:]`），若拿截断后的 rows 去算 total /
        # truncated，`total` 会变成截断后的条数、`truncated` 恒假（因为 len(rows)<=lim）。
        rows, problems = VR.list_verifications(self.workspace_root,
                                               statement_id=str(statement_id or "").strip(),
                                               limit=None)
        total = len(rows)
        items = rows if lim is None else (rows[-lim:] if lim > 0 else [])
        return {
            "checked": True,
            "total": total,
            "items": items,
            "problems": list(problems),
            "truncated": bool(lim is not None and total > lim),
            "reason": f"共 {total} 行验证台账"
                      + (f"，坏行 {len(problems)} 条（照实列出，不静默跳过）" if problems else ""),
        }

    def read_proof(self, statement_id: str, **kw: Any) -> dict[str, Any]:
        """按命题号读回被审的那份证明全文 + 它的 sha256 + 最近一次结论。

        与 `verify_proof` 同一纪律：三条返回路径的键集合完全相同
        （"没读到"由 `source="none"` 与 `reason` 说，不靠少给键来表达）。
        """
        del kw
        sid = str(statement_id or "").strip()
        out: dict[str, Any] = {
            "checked": False, "statement_id": sid, "proof_text": "", "source": "none",
            "sha256": "", "proof_chars": 0, "verifications": 0,
            "last_verdict": None, "last_verification_id": None,
            "problems": [], "reason": "",
        }
        if not S.is_valid_id(sid):
            out["reason"] = (f"命题号必须是 {S.ID_DIGITS} 位十进制（旧数据里的 4 位号仍可读），"
                             f"收到 {statement_id!r}")
            return out
        text, source = "", "none"
        # 2026-11-08（V 只对手稿负责）：被审的证明全文从手稿读（不再读 statements 的
        # 命题正文）。2026-12-16：稿号与命题号是两个号段，命题号 → 稿号只读
        # `statements.manuscript_id` 这一格（`_statement_manuscript_reading`，与在册
        # 重签认稿的那个读口同一份）；先按映射出的稿号找，再用同号旧口径兜底。
        from .. import depsection as _DS

        _tried: list[str] = []
        #: 2026-11-09（D4）：盘上那些稿里没有 `## 证明` 那一节（不是"没有这份稿"）。
        #: 读数必须分开写 —— 否则 `read_proof` 的 `source=none` 会把两者折成一句话。
        _no_section: list[str] = []
        _mapping_notes: list[str] = []
        _mapped_mid = ""
        _mapping = self._statement_manuscript_reading(sid)
        if not _mapping.get("checked"):
            _mapping_notes.append(
                "命题行上的 manuscript_id 没查成（"
                + str(_mapping.get("problem") or "没有理由")
                + "）⇒ 退回按命题号拼手稿名")
        else:
            _mapped_mid = str(_mapping.get("manuscript_id") or "").strip()
            if not _mapped_mid:
                _mapping_notes.append(
                    "读不出这一条的稿号（"
                    + str(_mapping.get("problem") or "行上没有 manuscript_id")
                    + "）⇒ 退回按命题号拼手稿名")
        _candidates: list[str] = []
        for _mid in ([_mapped_mid] if _mapped_mid else []) + [sid]:
            _rels: list[str] = []
            for _family in ("f-proof", "b-proof"):
                try:
                    _rel = _MFAM.relpath(_family, _mid)
                except (TypeError, ValueError) as _exc:
                    if _mid == _mapped_mid:
                        _mapping_notes.append(
                            f"命题行上记的稿号 {_mapped_mid!r} 拼不出手稿路径（{_exc}）")
                    continue
                if _rel:
                    _rels.append(_rel)
            for _rel in _rels:
                if _rel not in _candidates:
                    _candidates.append(_rel)
        for rel in _candidates:
            _tried.append(rel)
            try:
                raw = (Path(self.workspace_root) / rel).read_text(encoding="utf-8")
            except OSError:
                continue
            reading = _DS.proof_body_reading(raw)
            body = str(reading.get("body") or "").strip("\n")
            if body.strip():
                text, source = body, "manuscript"
                break
            if str(reading.get("state") or "") == _DS.PROOF_ABSENT:
                _no_section.append(rel)
        if source == "none":
            read_problems = list(_mapping_notes) + [
                f"盘上没有这一条命题的证明手稿（找过 {' / '.join(_tried)}）"]
            if _no_section:
                read_problems.append(
                    "盘上这些稿里没有 `## 证明` 那一节 ⇒ 没有可读的证明正文"
                    "（不拿 `## 依赖` 或整份全文顶替）：" + " / ".join(_no_section))
        else:
            read_problems = list(_mapping_notes)
        rows, problems = VR.list_verifications(self.workspace_root, statement_id=sid, limit=None)
        last = rows[-1] if rows else None
        out.update({
            "checked": True,
            "proof_text": text,
            "source": source,
            "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest() if text else "",
            "proof_chars": len(text),
            "verifications": len(rows),
            #: 结论按两态读（`verifications.read_verdict`）：老行上的那一档（2026-11-02 起
            #: 连历史兼容读也不留）在这里读成 `成立`，不冒充第三种结论。
            "last_verdict": VR.read_verdict(last or {}),
            "last_verification_id": (last or {}).get("verification_id"),
            "problems": read_problems + list(problems),
            "reason": ("从手稿读到了证明全文" if text else
                       "盘上没有这个命题的证明手稿（没读到 ≠ 没有毛病）"),
        })
        return out


class _ScriptedSeam:
    """自检用的替身缝：按调用次数返回事先写好的文本（只服务自检，不进产品路径）。"""

    def __init__(self, replies: list[str]) -> None:
        self._replies = list(replies)
        self.prompts: list[str] = []

    def ask(self, prompt: str, **_kw: Any) -> Any:
        """返回一个只有 `text` / `problem` 两个字段的替身结局。"""
        from types import SimpleNamespace

        self.prompts.append(prompt)
        text = self._replies.pop(0) if self._replies else ""
        return SimpleNamespace(text=text, problem="" if text else "judge_not_wired")


class _NoSecretary:
    """自检用的"没有秘书"替身：三件都如实报 `checked=False`（业主 2026-10-29）。

    为什么自检必须给它：`AgentV._secretary()` 会真的去装配一名秘书（工具路径那条缺口），
    而自检不该联网、也不该花钱。给了这个替身，"这一趟没有秘书"就是自检里的第一条读数
    —— 它同时是发签那条路径的反面（`signed_bit3` 必须为假）。
    """

    seam = ""
    model_source = "自检：这一趟没有秘书"

    def judge_v_reply(self, **_kw: Any) -> dict[str, Any]:
        """判定没查成（不是"没问题"）：没有轴（空串），不清零、也不计入。"""
        return {"checked": False, "axis": "", "unwired": True, "decision": "",
                "reason": "自检：没有秘书 ⇒ 判定没查成"}

    def decide_sign_issuance(self, **_kw: Any) -> dict[str, Any]:
        """没人发签 ⇒ 不签发。"""
        return {"checked": False, "issue": False, "issued": False, "streak": 0,
                "projected": 0, "need": VR.SIGN_STREAK_NEED, "streak_ok": False,
                "decision": "", "writeback": {}, "landed": False,
                "reason": "自检：没有秘书 ⇒ 没有人发这一签"}

    def wash_v_reply(self, **_kw: Any) -> dict[str, Any]:
        """洗不出来 ⇒ 不输出原文（自检不测洗稿，只核两态形状）。"""
        return {"checked": False, "washed": False, "text": "", "findings": [],
                "dropped": [], "refused": "secretary_unavailable",
                "reason": "自检：没有秘书"}


def selftest() -> int:
    """最小自检：冷启动的接口形态、两态、签位条件、追加式编号、没查成不落行。"""
    import tempfile

    checks: list[tuple[str, bool]] = []
    root = Path(tempfile.mkdtemp(prefix="agent_v_selftest_"))

    def _manuscript(stmt_id: str, proof: str) -> str:
        """落一份按号命名的稿，返回工作区相对路径（自检的送审载体）。

        2026-11-08 业主口径「V 只对手稿负责，不该看台账了」：签块 / `## 依赖` /
        按号寻址三样只在文件上，内联正文（`proof_text`）单独送审会被
        `proof_manuscript_required` 受控拒 —— 自检也必须走同一条正路，否则它量的
        是一条真机上不存在（也不许存在）的入口。三节 `## 命题` / `## 证明` /
        `## 依赖` 齐全；依赖段空表本身就是"这一份没有引用任何在册命题"的声明。
        """
        rel = _MFAM.relpath("f-proof", stmt_id)
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            "# F 的证明手稿（自检）\n\n"
            "## 命题\n\n（自检：这一份审的只是证明正文）\n\n"
            f"## 证明\n\n{proof}\n\n"
            "## 依赖\n\n"
            "| 引用（F 的原话） | 命题号（stmt:NNNNNN） | 用在哪一步 | 路径号（第几条证明） |\n"
            "|---|---|---|---|\n\n"
            "（这一份证明没有引用任何在册命题 —— 空表就是声明。）\n",
            encoding="utf-8", newline="\n")
        return rel

    agent = AgentV(None, workspace_root=root, secretary=_NoSecretary(), llm=_ScriptedSeam([
        '{"verdict": "成立", "findings": []}',
        '{"verdict": "有毛病", "defect_step": 2, "findings": '
        '[{"level": "error", "step": 2, "kind": "无依据", "detail": "第 2 步没有依据"}]}',
        "我不确定",
    ]))
    checks.append(("构造成功", agent.actor == DEFAULT_VERIFIER))

    clean = agent.verify_proof(
        "0007", proof_manuscript=_manuscript("0007", "1. 由定义直接得到。"))
    checks.append(("干净证明签成立", clean["checked"] and clean["verdict"] == "成立"))
    # 编号宽度「不许写死」：2026-10-14 业主裁定「所有四位编号改成六位」
    # （`schema.ID_DIGITS = 6`），发号点是 `verifications.next_verification_id`
    # 的 `f"v-{S.format_id(...)}"`；读侧仍认旧四位号（`schema.LEGACY_ID_PATTERN`）。
    # 旧断言把 `"v-0001"` 写死在两处 ⇒ 宽度一改它就红，而"红了"这件事没有任何
    # 东西看得见（自检只在手工敲命令时跑）。这是「断言过期」，不是行为退化：
    # 台账发的号是正确的六位（见下一条与 `tests/test_id_width.py`）。
    checks.append((f"编号从 v-{S.format_id(1)} 起（六位；旧四位号读侧兼容）",
                   clean["verification_id"] == f"v-{S.format_id(1)}"))
    # 业主 2026-10-29：V 只产意见，签由秘书发；而且连续 3 次成立才签。
    # 自检这一趟没有秘书 ⇒ 第 1 次成立既没有票数也没有人发签 ⇒ 第 3 位必须是空的。
    checks.append(("成立但第 1 次不签第 3 位（没有秘书、也没到第 3 票）",
                   clean["signed_bit3"] is False
                   and clean["sign_issuance"]["checked"] is False
                   and clean["sign_issuance"]["issue"] is False))
    # 第 3 位（审过）的 owner 是 V —— 这一格只能核静态那一半：
    # `evidencebits.BIT_OWNERS["reviewed"] == "V"`（位表里的 owner）。
    # "签名者是 V、凭据是本次这行"那一半要真的签成才看得到，自检没有秘书 ⇒ 不在这里核
    # （那一条在 `tests/test_v_sign_gate_streak.py` 的 a6/a8 里走真路径）。
    from .. import evidencebits as _EB

    checks.append(("五元位第 3 位 owner 是 V（位表那一格）",
                   _EB.BIT_OWNERS.get("reviewed") == "V"
                   and clean["reviewed_by"] == {}))

    bad = agent.verify_proof(
        "0007", proof_manuscript=_manuscript("0007", "1. 由定义直接得到。2. 易证。"))
    checks.append(("有毛病指到那一步", bad["verdict"] == "有毛病" and bad["defect_step"] == 2))
    checks.append(("有毛病不签第 3 位", bad["signed_bit3"] is False
                   and bad["bits"].get("reviewed") is False))

    unparsable = agent.verify_proof(
        "0007", proof_manuscript=_manuscript("0007", "1. 随便写。"))
    checks.append(("没查成不落行", unparsable["checked"] is False
                   and unparsable["reason"] == "unparsable"))

    rows = agent.list_verifications()
    checks.append(("追加式：两行（第三份没落）",
                   rows["checked"] and rows["total"] == 2))
    checks.append(("limit=None 是全量而不是零条", agent.list_verifications(limit=None)["total"] == 2))

    # I12 的接口形态：拼提示词的那一步只收字符串。
    import inspect as _inspect

    params = set(_inspect.signature(VR.cold_start_prompt).parameters)
    checks.append(("冷启动提示词没有句柄参数",
                   not (params & {"store", "conductor", "registry", "session_root"})))
    # 正控：提示词里真的有对象与硬禁令（否则上面那条"没有句柄"只是空集通过）。
    seam = _ScriptedSeam(['{"verdict": "看不出来", "findings": []}'])
    probe = AgentV(None, workspace_root=root, secretary=_NoSecretary(), llm=seam)
    probe.verify_proof("0008", proof_manuscript=_manuscript("0008", "1. 显然成立。"),
                       readonly_facts="- 只读读数：0 行")
    sent = seam.prompts[0] if seam.prompts else ""
    checks.append(("提示词里带证明全文与硬禁令", "1. 显然成立。" in sent and "易证" in sent))
    checks.append(("提示词里带只读读数", "只读读数：0 行" in sent))
    # p247：历史值「看不出来」原样落成陈述（不折档），没有秘书轴 ⇒ 不签第 3 位。
    _probe_rows = probe.list_verifications("0008")["items"]
    checks.append(("回「看不出来」⇒ 原样落行（不折档）",
                   probe.list_verifications("0008")["total"] == 1
                   and bool(_probe_rows) and _probe_rows[0]["verdict"] == "看不出来"
                   and VR.read_verdict(_probe_rows[0]) == "看不出来"
                   and VR.secretary_axis(_probe_rows[0]) == ""))
    checks.append(("没有秘书轴的陈述同样不签第 3 位",
                   bool(_probe_rows) and VR.bit3_payload(_probe_rows[0]) == {}))

    noproof_seam = _ScriptedSeam([])
    noproof = AgentV(None, workspace_root=root, secretary=_NoSecretary(), llm=noproof_seam)
    got = noproof.verify_proof("0007", proof_text="")
    # 2026-11-08 业主口径「V 只对手稿负责」之后，"没有可签的载体"挡在更前面那一格，
    # 拒信码从 `no_proof_text` 变成 `proof_text_needs_a_manuscript`。这条判据量的那件事
    # 一个字没变：没有载体就不问模型（`not noproof_seam.prompts`）、不落台账行。
    checks.append(("没有证明全文就不问模型", got["checked"] is False
                   and got["reason"] == "proof_text_needs_a_manuscript"
                   and not noproof_seam.prompts))
    bad_id = noproof.verify_proof("7", proof_text="x")
    # 标签写错过一次（"命题号必须 4 位"而 `schema.ID_DIGITS == 6`）：标签也是判据的
    # 一部分 —— 读者照着它去改数据，会得到"越改越不对"。所以除了 `reason` 码，
    # 这里还核一句「细节里报出的宽度」与 `schema.ID_DIGITS` 逐字一致。
    checks.append((f"命题号必须 {S.ID_DIGITS} 位（旧数据里的 4 位号仍可读）",
                   bad_id["reason"] == "bad_statement_id"
                   and f"{S.ID_DIGITS} 位" in bad_id["detail"]
                   and "4 位号仍可读" in bad_id["detail"]))
    # 反真空：上面那条只证明"坏号被拒"。若发号/收号两侧一起把六位号也拒了，
    # 它照样绿 ⇒ 这里正控地把一个「六位」命题号喂进去，必须被当成合法号：
    # 过了号闸才会走到载体闸，于是"拒信码是载体闸那个"就是"号被接受了"的读数。
    six_ok = noproof.verify_proof(S.format_id(7), proof_text="")
    checks.append((f"六位命题号被接受（{S.format_id(7)}；写侧的新形态）",
                   six_ok["reason"] == "proof_text_needs_a_manuscript"))

    for name, good in checks:
        print(f"  [{'PASS' if good else 'FAIL'}] {name}")
    passed = sum(1 for _, g in checks if g)
    # 汇总行与退出码同源（与 `agent_e` 的 F-4 同一纪律）：`[FAIL]` 是逐条读数，
    # 汇总行是可机械读出的那一个数；退出码只跟它走。
    print(f"  SELF-CHECK {'DONE' if passed == len(checks) else 'FAILED'}（agent_v）："
          f"{passed} 项通过 / {len(checks) - passed} 项失败")
    return 0 if passed == len(checks) else 1
