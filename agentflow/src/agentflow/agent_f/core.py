"""角色 F 的实现核心：其余成员 + 把动作 mixin 装起来。

动作方法一个都没留在这里 —— 它们各自在 `agent_f/<动作>.py`。
这一层与各动作文件共用 `_support.py`（模块级 helper 与常量）。
"""
from __future__ import annotations

from ._support import AT, Any, IX, Mapping, NO_PROGRESS_NOTE, PLAN_NOT_YOURS, Path, PlanError, S, Sequence, Store, ToolRegistry, UNWIRED_OWNERS, _short, _subgoal, install_f_tools
from .. import identity as _IDENTITY
from .. import statementledger as SL   # 命题台账的查口（按号 / 按关键词，只读、零模型）
from .. import vsigns as _VS_NAME    # 稿名 ⇒ 稿号（只读解析；`_resolve_manuscript_id` 用）
from .abandon_plan import _AbandonPlan
from .create_plan import _CreatePlan
from .manuscript import (
    _Manuscript,
    PROPOSITION_MISSING,
    proof_body_text,
    proposition_missing_why,
    proposition_text,
)
from . import signedprecheck as _SP
from . import awaiting as _AW
from .step import _Step
from .status import _Status
from .list_plans import _ListPlans


#: 工具层那条路要用的模型缝（`draft/39` §6.33 的 D42c）。
#:
#: 为什么需要它：真机里 M 派 `F.step` 走的是工具层（`attack.step` →
#: `attack_tools._agent_for(store)` → `AgentF(store)`），而不是 host 那条角色工厂 ——
#: 于是 host 那一侧接好的缝到不了这个对象上（T2 第 14 趟 `p6p`：当时那个装配开关开着，
#: `F.step` 仍然连续 5 次 `no_change`）。工具层拿不到 host 的装配上下文，
#: 所以由装配方在装配期登记一次；默认 None（与"默认确定性"同一条纪律：
#: 不登记就没有缝，`attack.step` 照旧落 `dead_end(缺工具)` 并如实说未接线）。
#:
#: 单一来源在 `llmseam`（按角色索引的 `set_role_seam` / `role_seam`）：
#: V 的 `verify_proof` 工具路径需要完全相同的一件事，所以那件事只实现一份，
#: 本文件只把角色 `"F"` 绑上去。两个下划线助手是纯粹的角色绑定（没有自己的状态），
#: 它们用惰性 import 取单一来源 —— `llmseam` 在 import 期会拉起 `agent_prompts`
#: → `capabilities` → 本模块，模块级 import 会成环。
def _f_role_seam() -> Any:
    from ..llmseam import role_seam

    return role_seam("F")


def _f_set_role_seam(llm: Any) -> None:
    from ..llmseam import set_role_seam

    return set_role_seam("F", llm)


#: `default_llm()` / `set_default_llm(llm)`：F 在工具层那条路上的缝。
default_llm = _f_role_seam
set_default_llm = _f_set_role_seam


#: 一条证据正文在提示词里最多占多少字（超出截断，并在提示词里写明"截断了"）。
_EVIDENCE_ITEM_CHARS = 200
#: 整块证据正文的上限（防止一个子目标挂了几十条证据把提示词撑爆）。
_EVIDENCE_BLOCK_CHARS = 2000
#: 回灌几轮 history（`draft/44` P2-4：只给 id / 不给上一轮，模型会逐字重复）。
_HISTORY_ROUNDS = 3
#: 一轮 history 里 `detail` 摘要的字数上限。
_HISTORY_DETAIL_CHARS = 160
#: 回灌提示词时最多列几条"秘书打回 / 已洗"的逐条说明（超出只列前几条 —— 那一块
#: 不是证据正文，列全了会把这一轮真正要看的东西挤掉）。
_HISTORY_FINDINGS = 5


def _clip(text: str, limit: int) -> str:
    """按字数截断，并把"截断了、原长多少"写在结果里（不许静默截断）。"""
    s = " ".join(str(text or "").split())
    if len(s) <= limit:
        return s
    return s[: limit - 1] + f"…（已截断，原长 {len(s)} 字）"


# ---------------------------------------------------------------- 拒绝报文的"下一步"
#
# 2026-11-05 现场（`projects/R-mk-infinite-90` 的 plan 000013..000016，逐字见
# `data/attack_plans.json` 的 history）：B 的 `manuscript_not_washed` 只说
# 「请让 F 用 proof 动作重写」—— 而 F 的动作表里没有 `proof`（`specs/f.py` 只有
# `create_plan` / `step` / `status` / `list_plans`；`proof` 只是 `step` 的一种产物）。
# 拿到那句话的人没有任何可执行的动作，于是同一种形状一轮一轮重交。
# 这一节把那句话换成"点名动作 + 参数形状"，并把同形重试数出来（落进 history，
# `attack.status` 的 `history_tail` 上看得见）。

def not_washed_next_step(plan_id: Any = "") -> str:
    """缺洗稿元信息时唯一能收口的下一步（点名动作与参数形状）。

    `plan_id` 给了就填进形状里（F 这一层知道这一轮的计划号；B 那一层不知道，
    所以 `depsection.NOT_WASHED_NEXT_STEP` 留的是占位符）。
    """
    from .. import depsection as _DS

    pid = str(plan_id or "").strip()
    if not pid:
        return _DS.NOT_WASHED_NEXT_STEP
    return _DS.NOT_WASHED_NEXT_STEP.replace("<这一轮的计划号>", pid)


def proof_refusal_streak(plans: Any, *, problem_key: Any, kind: Any) -> int:
    """同一个 `problem_key` 下、同一种 `kind` 的同形拒绝已经发生过几次。

    数的是每一份计划的 `history[*].refusal.kind`（每轮一条，随计划落盘、在
    `attack.status` 的 `history_tail` 里可见）。为什么按 `problem_key` 跨计划数：
    真机里 D 每重试一次就新立一份计划（`000013` → `000016`），只数"当前这一份计划"
    永远数到 1，而空转恰恰发生在计划之间。
    """
    want_key = str(problem_key or "")
    want_kind = str(kind or "")
    if not want_key or not want_kind:
        return 0
    total = 0
    for row in plans or ():
        if not isinstance(row, Mapping):
            continue
        if str(row.get("problem_key") or "") != want_key:
            continue
        for item in (row.get("history") or ()):
            if not isinstance(item, Mapping):
                continue
            got = item.get("refusal")
            if isinstance(got, Mapping) and str(got.get("kind") or "") == want_kind:
                total += 1
    return total



# ---------------------------------------------------------------- 形式化那一档的落点
#
# 这一节的三个名字是同一件事的三块：判定（`_is_formal_subgoal`）、落点读数
# （`_formal_dispatch_facts`）、受控码（`FORMAL_EDGE_MISSING_REASON`）。
# 它们解决的是"实现与裁定打架"：形式化已经划归 L（业主 2026-10-23 晚：「E 侧与 Lean
# 相关的工具和动作都该清干净」），E 的入口 `run_experiment` 对 `method="formal"` 以受控
# 理由码 `formal_not_in_e` 拒绝；而 F 这一侧改前根本没有 formal 判定，仍按 owner=E 把
# formal 子目标派给 E ⇒ 真机上那条子目标必被拒，而读数长得像"实验执行失败"。

#: 形式化那一岗（Lean 形式化者）。形式化的子目标归它 —— 不归 E（2026-10-23 晚的裁定），
#: 也不归 F（F 手里没有通往它的边，见 :func:`_formal_dispatch_facts`）。
FORMAL_OWNER = "L"

#: 形式化子目标派不出去时给的那一个受控理由码。
#:
#: 为什么不沿用 E 的 `formal_not_in_e`：那一句话说的是"这件事不在 E 身上"，而 F 这一侧
#: 要说的是另一件事 —— "F 手里没有通往 L 的边，所以这条子目标派不出去"。两条混用，
#: 读数就会退化成"E 又不做形式化"，于是没有人去找那条缺的边。
FORMAL_EDGE_MISSING_REASON = "formal_edge_missing"

#: 能交给 E 的实验方法：`schema.EXPERIMENT_METHODS` 的四档去掉 `formal`。
#:
#: 为什么要有这一格：`_deploy_e` 改前把子目标的 `method` 原样往下传
#: （`method=str(sg.get("method") or "numeric")`），于是"F 把 method=formal 交给 E"
#: 在代码上一直是通的 —— 它没出事只因为 `_deploy` 先一步把形式化子目标摘走了。
#: 用一处上游判据兜住一处下游透传，是"换一个派活入口就漏"的形状；这一格把那条路变成
#: 结构上的不可能：不在这几档里的取值（含 formal）一律不传，E 用她自己的缺省。
#: 判据：`tests/test_f_has_no_formal_entry.py`。
E_METHODS = tuple(str(m) for m in S.EXPERIMENT_METHODS if str(m) != "formal")

#: 「出了稿就要送审」那一段（L4 每轮提示词的 §2.2）。
#:
#: 为什么抽成模块级常量：`_attack_prompt` 已经在 200 行线内，这一段直接写进函数体
#: 会把它推过线（repo survey 的 `fn200=95` 顶格、不许新增 >200 行函数）。文本本身
#: 只有一份，函数里用 `*PROOF_DISPATCH_SECTION` 摊回原位 —— 渲染出来的字一个不变。
#: 2026-11-18 业主「谁写稿，谁就对稿负责」：送审此前只写在 L1 policy 与 L3 手册里，
#: 而 L4（本函数拼的这份提示词）是 F 每一轮都必读的那一份 ⇒ 出稿动作与送审动作
#: 在它眼前不连着，F 就会把「稿落了」当成交差。
PROOF_DISPATCH_SECTION: tuple[str, ...] = (
    "",
    "## 2.2 这一轮落了 `manuscript_path` ⇒ 下一轮开头先派 V 审它",
    "`F.step` 返回 `manuscript_path` / `manuscript_id` 的那一刻，这一份稿就已经在等 V 的签"
    "—— **送审是你自己的动作，`F.step` 不替你送**（`F → V` 是直接边）：下一轮开头用 "
    "`framework_summon` 唤起 `role=\"V\"`，`task` 写「审这一份证明稿 <manuscript_path>」；"
    "V 用 `verify_proof`，**`proof_manuscript` 就点这一份稿**（在册也给稿，不给命题号）。"
    "返回里的 `still_unsubmitted[].next_action` 就是这一句的机器形状；`v_sign` 读成"
    "「待签」或 `delivery.unfinished` 里还有它 ⇒ 这一拍就派，别等下一轮、"
    "也别改去写第二份稿。",
    "",
)


def _is_formal_subgoal(sg: Mapping[str, Any]) -> bool:
    """这条子目标是不是形式化那一档（判据只有这一处）。

    ## 哪两种写法算形式化

    ① `method="formal"` —— `schema.EXPERIMENT_METHODS` 的四档之一（另外三档是
       numeric / symbolic / exhaustive_search）。它不在 `schema.SUBGOAL_OWNERS` 的检查面里，
       所以 `create_plan` 会把它原样落库：手写的计划与 F 自己的模型都写得进来。
    ② `owner="L"` —— 形式化那一岗本人。`schema.SUBGOAL_OWNERS` 今天还没有 L，于是这一格
       经 `create_plan` 写不进来；留着它是因为 `_deploy` 读的是台账里的行，一行被别的路径
       （人手改盘、或将来 schema 放宽）写成 owner=L 的子目标必须同样落"F 派不出去"，
       而不是掉进 `_deploy` 末尾那句"owner 不在 SUBGOAL_OWNERS 里"的 PlanError。

    ## 为什么 `name` / `imports` 不算（这一格是刻意收窄的）

    它们是 E 的 formal 路径才有的参数，"给了它们却没写 `method`"是一种形状错误，
    该由 E 那一侧用她自己的理由码原话拒绝（`run_experiment` 对 `name is not None`
    无条件拒绝）。在这里把它判成"形式化"，等于把一条形状错误改写成一条口径结论。

    ## 为什么判据落在派活入口（`_deploy`）而不是 `_deploy_e` 里

    `_deploy` 是按 owner 分派的唯一入口，"这条子目标该派给谁"正是在那里决定的 ——
    而改前那里只有 `owner == "E"` 一条判据，`method` 那一格从头到尾没有被读过。
    判据放在分派之前，于是"formal 子目标不进 E"（本节）与"E 收到 formal 会受控拒绝"
    （`agent_e/run_experiment.py` 的第一句）是两处各自成立的守卫，而不是"靠下游兜"。
    """
    if str(sg.get("method") or "").strip().lower() == "formal":
        return True
    return str(sg.get("owner") or "").strip().upper() == FORMAL_OWNER


def _formal_dispatch_facts() -> dict[str, Any]:
    """F 这一侧"形式化该派给谁、那条边在不在"的现算读数。

    ## 为什么现算而不是在文案里写死一句话

    权限面的真身是 `capabilities.ALLOWED_EDGES`（`specs/<角色>.py` 的 `edges` 派生出来
    的那张表）。如果哪天 F->L 被裁定开出来，这条读数会自己翻成 `edge_exists=True`、
    `dispatchable_by` 会把 F 算进去 —— 于是"派不出去"这句话不会僵在那里说着旧话。
    写死一句"F 没有到 L 的边"在改裁定那天就成了一句静默的假话。

    ## 为什么 `dispatchable_by` 读的是入边

    只报"派不出去"是半个读数：调用方（D / M / 人）接下来要知道该找谁。L 的入边就是
    "今天谁真的能派 L" —— 本函数把那一列一起给出来，于是"这条边不存在，需要谁派"
    与"这条边存在"在同一格里分得开。

    ## 为什么这里还要报 owner 词表（`owner_vocab` / `owner_writable`）

    形式化那一档在台账里有两个写法：`method="formal"` 与 `owner="L"`（`_is_formal_subgoal`
    的 ①②）。前者今天写得进去，后者写不进去 —— 因为 `schema.SUBGOAL_OWNERS` 里还没有 L。
    这件事此前只活在那段 docstring 里：读数说"该派 L"，而读的人不知道"想写 owner=L
    也写不出来"。现在它与 `edge_exists` 同一口径现算（真身是 `schema.SUBGOAL_OWNERS`），
    于是那条词表哪天被裁定放宽，这一格会自己翻面，不用回来改一句文案。

    实测（2026-10-27）：人手改盘能造出 owner="L" 的那一行，`F.status` 也读得到它，
    但 `F.step` 会在回写那一步被 schema 硬拒（`PlanError`，一行都不写）—— 因为回写
    校验的是整行，包括那一格没被这一轮碰过的 owner。所以"把 L 加进词表"不是文案活，
    它是让 owner="L" 这一整条路可用的前置条件。

    返回 `{"role", "edge_from_f", "edge_exists", "dispatchable_by", "inbound_edges",
    "owner_vocab", "owner_writable", "note", "code"}`。
    """
    from .. import capabilities as CAP  # 惰性：capabilities 在 import 期会拉起本模块

    edges = {str(role): {str(x) for x in (out or ())} for role, out in CAP.ALLOWED_EDGES.items()}
    inbound = sorted(role for role, out in edges.items() if FORMAL_OWNER in out)
    exists = FORMAL_OWNER in edges.get("F", set())
    if exists:
        note = f"F->{FORMAL_OWNER} 这条边在册"
    elif inbound:
        note = (f"F->{FORMAL_OWNER} 这条边不存在（F 的出边里没有 {FORMAL_OWNER}）⇒ "
                f"需要 {' / '.join(inbound)} 派 {FORMAL_OWNER}"
                f"（今天入 {FORMAL_OWNER} 的边只有 {' / '.join(f'{r}->{FORMAL_OWNER}' for r in inbound)}）")
    else:
        note = (f"F->{FORMAL_OWNER} 这条边不存在，而且今天没有任何角色有入 {FORMAL_OWNER} 的边 "
                f"⇒ 这条子目标谁都派不出去")
    owner_vocab = [str(x) for x in (getattr(S, "SUBGOAL_OWNERS", ()) or ())]
    writable = FORMAL_OWNER in owner_vocab
    if writable:
        owner_note = (f"`{FORMAL_OWNER}` 在 `schema.SUBGOAL_OWNERS` 里 ⇒ "
                      f"`owner=\"{FORMAL_OWNER}\"` 的子目标经 `create_plan` 写得进来")
    else:
        owner_note = (f"`{FORMAL_OWNER}` 不在 `schema.SUBGOAL_OWNERS`（{owner_vocab}）里 ⇒ "
                      f"`owner=\"{FORMAL_OWNER}\"` 的子目标经 `create_plan` 写不进来"
                      f"（人手改盘造出的那一行读得到，但每轮回写都会在同一格上被 schema 拒；"
                      f"要让它整条路可用，得由人改那个词表）")
    note = f"{note}；{owner_note}"
    return {
        "role": FORMAL_OWNER,
        "edge_from_f": f"F->{FORMAL_OWNER}",
        "edge_exists": exists,
        "dispatchable_by": inbound,
        "inbound_edges": [f"{r}->{FORMAL_OWNER}" for r in inbound],
        "owner_vocab": owner_vocab,
        "owner_writable": writable,
        "note": note,
        "code": FORMAL_EDGE_MISSING_REASON,
    }


def product_kind(product: Mapping[str, Any]) -> str:
    """这一轮 `proof` 产物自己声明的命题种类标签（可选；认不出 ⇒ 空串，不猜）。

    业主 2026-11-07（`_canon_F_manuscript_protocol.md` 第六节）：「example 只是给人看的
    标签，处理与普通命题一致」。F 是作者，能表达「这一条是玩具例子」的唯一既有落点是
    这一轮产物里的一个可选字段 —— 不新增动作参数、不改 `attack_plans` 的行形状：
    读到了就交给手稿登记（`- 命题类型：` 那一行，B 收录时按它落 `statements.kind`；
    没读到就照旧由 `sg` / 在册那一行决定。

    ## 读哪一格（2026-12-01 R9 入口）

    先读 `proposition_kind`（`attackround.HANDED_PROPOSITION_KIND_KEY`）—— 那是
    `attack.step(product=…)` 里声明命题种类的那一格（另一个键，不与产物类别 `kind`
    混用）。再退回 `kind`：框架自己那一轮的原样 JSON 里没有"产物类别"这一格
    （类别写的是 `product`），所以历史/老写法把命题种类写在 `kind` 上；那一格照读，
    但只在词表内（`kind=proof` / `reduction` 这类产物类别值天然不在词表里）。

    只认 `attackround.HANDED_PROPOSITION_KINDS`（唯一来源是
    `schema.STATEMENT_PROPOSITION_KINDS`：theorem / lemma / proposition / corollary /
    conjecture / example）：词表外的值一律读成"没声明"，不拿作者写错的字节去落 kind。
    """
    if not isinstance(product, Mapping):
        return ""
    from .. import attackround as _AR
    raw = str(product.get(_AR.HANDED_PROPOSITION_KIND_KEY)
              or product.get("kind") or "").strip().lower()
    if not raw:
        return ""
    try:
        vocab = _AR.HANDED_PROPOSITION_KINDS
    except Exception:  # noqa: BLE001 —— 词表读不到 ⇒ 不据此落 kind（不猜）
        return ""
    return raw if raw in vocab else ""


def parse_handed_product(product: Any) -> dict[str, Any]:
    """F 通过 `attack.step(product=…)` 交进来的那一份 ⇒ `_apply_round` 要的那一份。

    ## 为什么要有这一层（真机第三轮，2026-11-11）

    `attack.step` 改前只有 `plan_id` 一格（`additionalProperties=False`）⇒ F 写出来
    的证明没有"交进来"的入口，它只能把整篇草稿落到 `reports/P1-*.md`（那份文件
    自己头一句就写着"不是框架手稿"）。这一层把"它交的那一份"接进来，但仍然走
    既有的产物校验：`clean_proof_steps`（每一步：正文非空 / 不许「易证/显然」/
    推导步要么给 `cites` 要么显式声明成前提）与 `clean_new_subgoals`（1–3 条、
    每条 `goal` + `testable` 都非空）—— 判据一条都没放宽，只是把入口补上。

    ## 三态（空问题表 = 通过）

    返回 `{checked, ok, kind, product, problems, label}`：

    - `ok=True`：`product` 是 `_apply_round` 能直接吃的那一份（键名从
      `parse_round` 的输出读齐：`product` / `steps` / `new_subgoals` / `reason`）；
    - `ok=False`：`problems` 逐条列出不容的地方（`_clean_step` 的原话在里面，
      第几步 / 哪一格都点得到），调用方据此落受控拒、不落稿、不登记；
    - `checked=False`：`product` 整个不是对象 ⇒ 连"有没有某一格"都判不了。

    `label` / `strategy` / `why_strategy` / `manuscript_id` 是可选读数：
    `label` 只进台账（不参与命名），`strategy` 给了就必须在九招里，
    `manuscript_id` 给了就必须是六位稿号（否则 `proof_manuscript` 会在写盘那一步
    才拒，而那时这一轮已经动过盘了 —— 前移到入口拒，盘上一个字节都没写）。

    `proposition_kind`（2026-12-01 R9 入口）是另一个键：`kind` 是产物类别
    （proof / reduction），这一条命题的种类（theorem / lemma / …）写在
    `proposition_kind`。只在 `proof` 那一支有意义；受控词表见
    `attackround.HANDED_PROPOSITION_KINDS`，词表外受控拒。它落进 `product` 后由
    `product_kind` 读成 `- 命题类型：` 那一行。
    """
    from .. import manuscriptids as _MID
    from .. import attackround as AR

    out: dict[str, Any] = {"checked": True, "ok": False, "kind": "",
                           "product": {}, "problems": [], "label": ""}
    if not isinstance(product, Mapping):
        out["checked"] = False
        out["problems"] = [f"`product` 必须是对象，收到 {type(product).__name__}"]
        return out

    # ---- 声明面：多给的键不静默吞掉（工具层有 schema 门，直调 `AgentF.step` 没有）
    allowed = set((AR.HANDED_PRODUCT_SCHEMA.get("properties") or {}))
    problems: list[str] = []
    extra = sorted(str(k) for k in product if str(k) not in allowed)
    if extra:
        problems.append(f"出现未声明的键：{extra}（这一格只收 {sorted(allowed)}）")

    kind = str(product.get("kind") or "").strip()
    if kind not in AR.HANDED_PRODUCT_KINDS:
        problems.append(
            f"`kind` 只能是 {' / '.join(f'`{k}`' for k in AR.HANDED_PRODUCT_KINDS)} 之一，"
            f"收到 {kind!r}；`counterexample_request` / `dead_end` 不走这个入口"
            "（它们是框架那一轮自己产出的，不是一份可以交进来的手稿）")

    # ---- 命题种类（2026-12-01 R9 入口）：另一个键，不复用 `kind` ----------------
    #
    # `kind` 已经是产物类别（proof / reduction）；这一条命题的种类（theorem / lemma /
    # …）写在 `proposition_kind`。判据与 `parse_round` 同源
    # （`attackround.proposition_kind_problem`）—— 两处各写一份名单必然漂，而漂了的
    # 那天正是"教法说能写、工具门按另一个名单拒"。词表外的值受控拒，不静默吞掉。
    raw_prop_kind = product.get(AR.HANDED_PROPOSITION_KIND_KEY)
    prop_kind_problem = AR.proposition_kind_problem(raw_prop_kind)
    if prop_kind_problem:
        problems.append(prop_kind_problem)
    proposition_kind = (str(raw_prop_kind).strip().lower()
                        if isinstance(raw_prop_kind, str) else str())

    label_raw = product.get("label")
    if label_raw is not None and not isinstance(label_raw, str):
        problems.append(f"`label` 必须是字符串，收到 {type(label_raw).__name__}")
    label = str(label_raw or "").strip()

    # ---- 2026-11-13（业主裁定 B）：proof 档没有 `proposition` ⇒ 受控拒 -------------
    proposition_raw = product.get("proposition")
    if proposition_raw is not None and not isinstance(proposition_raw, str):
        problems.append(
            f"`proposition` 必须是字符串，收到 {type(proposition_raw).__name__}")
    proposition = str(proposition_raw or "").strip()
    if kind == "proof" and not proposition:
        problems.append(proposition_missing_why())

    strategy = str(product.get("strategy") or "").strip()
    if strategy and strategy not in AR.STRATEGIES:
        problems.append(
            f"strategy 必须是通用工具箱里的一个 {AR.STRATEGIES}，收到 {strategy!r}")
    why_strategy = str(product.get("why_strategy") or "").strip()

    mid = str(product.get("manuscript_id") or "").strip()
    if mid and not _MID.is_manuscript_id(mid):
        problems.append(
            "`manuscript_id` 必须是六位稿号（`manuscriptids` 发的那一个号），"
            f"收到 {mid!r}")

    # ---- INV7：F 自己的留痕（三条自判 + next_move / why）也走这个入口 ----------
    # 真机 step 5 的现场：F 想写「下一轮派 V 审 reports/f-proof-000000.md」，被封闭
    # 参数表拒掉 ⇒ 送审计划没有落进任何台账。这一格不再吞掉；形状由
    # `delivery.normalize_self_assessment` 读（写坏了如实标 `unreadable`，不猜）。
    raw_assessment = product.get("self_assessment")
    if raw_assessment is not None and not isinstance(raw_assessment, Mapping):
        problems.append(
            "`self_assessment` 必须是对象（三条自判各一档 + next_move / why），"
            f"收到 {type(raw_assessment).__name__}")

    clean: dict[str, Any] = {"product": kind, "label": label}
    if strategy:
        clean["strategy"] = strategy
    if why_strategy:
        clean["why_strategy"] = why_strategy
    if mid:
        clean["manuscript_id"] = mid
    if isinstance(raw_assessment, Mapping):
        clean["self_assessment"] = dict(raw_assessment)
    if kind == "proof":
        # 2026-11-13（B）：`## 命题` 只从这一格渲染（`proposition_text`）。
        clean["proposition"] = proposition
        steps, step_problems = AR.clean_proof_steps(product.get("steps"))
        problems.extend(step_problems)
        clean["steps"] = steps
        # 读数（不是判据）：与 `parse_round` 同一格 —— "推导步被声明成前提"在交进来
        # 的那一份上同样要看得见（下一轮读 history 的人据此知道哪一步被读成了没做）。
        clean["problems"] = [str(s.get("problem") or "") for s in steps if s.get("problem")]
        # 命题种类：只在 `proof` 这一支有落点（`_proof_outlet` 写进手稿头的
        # `- 命题类型：`；B 收 V 签之后按它落 `statements.kind`）。空串 = 没声明，
        # 不往 clean 里塞一格空值（与 `strategy` / `manuscript_id` 同一写法）。
        if proposition_kind:
            clean[AR.HANDED_PROPOSITION_KIND_KEY] = proposition_kind
    elif kind == "reduction":
        goals, goal_problems = AR.clean_new_subgoals(product.get("new_subgoals"))
        problems.extend(goal_problems)
        clean["new_subgoals"] = goals
        clean["reason"] = str(product.get("reason") or "").strip()

    # 受控码：只在这一格缺的时候给 `proposition_missing`（别的校验问题沿用调用方那一档）。
    refused = PROPOSITION_MISSING if (kind == "proof" and not proposition) else ""
    out.update(kind=kind, label=label, problems=problems, refused=refused,
               product=({} if problems else clean), ok=not problems)
    return out


def _attack_prompt(*, plan: Mapping[str, Any], sg: Mapping[str, Any], owner: str,
                   tried: Sequence[str], evidence: Sequence[str] = (),
                   history: Sequence[str] = (), retry_note: str = "",
                   citable_ids: Sequence[str] = (), statements: Sequence[str] = (),
                   statements_note: str = "") -> str:
    """F 自己推理那一轮的提示词（D42）。
    受控值从 `attackround` 现取，不在这里手抄一遍：四种产物、九招工具箱、`dead_end` 的七个受控理由、`#5` 的禁用标记、引用纪律 —— 抄一遍就多一处会漂的地方，而这一处的漂移形态恰好是"模型按提示词写、判据按常量拒"。
    受控词表在最前面（2026-10-19，mp4-6 的真机读数）真机原文（`projects/mp4/data/attack_plans.json`，计划 `000002` / `000001` 第 1 轮）：重问 3 次仍然交 
    `{"outcome": "no_change"}`。根因不在判据（它每次都对），而在提示词的次序：改前这一段是本函数的最后一块（上下文 → 证据正文 → history → 重问原因 → 才轮到"四档之一"），模型读到的顺序是"先看一堆事实、
    最后才被告知只能交四档之一"，而重问那一段（`retry_note`）又不复述四档、也不给它看自己写了什么。
    1. 四档与反例（"`no_change` 不是产物、`ok`/`success`/`done` 也不是"）在第 1–8 行，每档的必填字段紧接其后（第 9 行起）； 2. `retry_note` 由 
    `attackround.retry_note` 造：复述四档 + 逐字引用上一次原文+ "把 `<上一个非法取值>` 换成上述四个之一"； 3. 非法取值时 `attackround.parse_round` 的错误消息里就列着四个合法值与"
    你给的是 X"（调用方与模型都不用猜）。
    引用纪律紧挨着 id 列表（R-03 的第二半，同一趟真机）真机原文（计划 `000001` 第 1 轮）：`proof` 的一步引了 `reports/attack-000000.md §A5`—— 台账里没有这条（`reports/…md`
    是产物文件，不是台账 id），判据当场拒收。拒收拦得住，但那句"不在册"只是 `_evidence_digest` 里的一条旁注，提示词从没把"能引的 id 就这些"摆到它眼前 ⇒ 现在第 4 段就是引用纪律 + 当轮 id 列表（由 
    `_evidence_digest` 现算，不是编的），两者紧挨着。
    「每轮一批（≥3 条）新事实」是嘱托，不是门（业主 2026-10-19 裁定）它只改提示词：不做解析层拦截、不改 `closing._round_advanced` 的阈值、不新增判据、不去动存量验收表 —— 业主的裁定原话是"阈值保持现状，
    不许提到 ≥3"。
    为什么证据要带正文、history 要回灌（`draft/44` 的 P2-3 / P2-4）改前这一格只印 id 列表（`已跑实验：['000001']`）—— 模型拿不到"那条证据说了什么"，于是它每一轮都在同一个盲点上重说一遍同一句话（真
    机 mp3 `000001`：r1/r3/r4 逐字相同）。
    参数----evidence : 已经渲染好的证据正文行（`id（类型）：正文摘要`），由`_Core._evidence_digest` 现算 —— 这一层拿不到 store。 history : 已经渲染好的"上一轮/前几轮"行，由 
    `_Core._history_digest` 现算。 retry_note : 上一次交的产物为什么不成形（P3-5 的重问）； citable_ids : 这一轮可引用的 id（同样由 `_evidence_digest` 现算）—— 它是
    "只许引下面列出的 id"那句纪律的落点，与拒收消息里的"合法 id 有：…"同源。statements / statements_note : 本轮可读可引的在册命题（B 已收录）的行与一句说明，由 `_Dependency.citable_statements` 现算 ——
    已签概念也进 statements 那一份行（可读），但不进 citable_ids（可引门只放命题）：读得到与引得成是两张表，混一张就会让人照着引一条注定被拒的号。
    业主 2026-10-24「它写证明时允许读 B 侧已收录的定理，可引用，如此产生依赖面」：读得到的前提是提示词里有它们。
    """
    from .. import attackround as AR

    # ---- 第 0/1 段：受控词表在最前面（mp4-6：词表在末尾时重问三次仍交 `no_change`）
    lines = [
        "你是 F：多轮难题攻坚。这一轮只做一件事 —— 推进下面这一条子目标，"
        "并按受控形状交出**一件产物**。",
        "",
        "## 0. 受控词表（先读这一段，再读别的）",
        f"你这一轮**只能**输出四种产物之一（填在 `product` 字段里）：{AR.PRODUCT_MENU}。",
        "反例（写了这些词这一轮就判**不成形**、当场打回）："
        "`no_change` 不是产物、`ok` / `success` / `done` 也不是。",
        "什么都做不了 ⇒ 落 `dead_end`（受控理由 + 证据 + `best_partial`）——"
        "**不要**写 `no_change`。",
        "",
        "## 1. 每种的必填字段（`product` 选哪一档，就按那一档给全）",
    ]
    lines += [f"{i}. `{name}`：{spec}"
              for i, (name, spec) in enumerate(AR.PRODUCT_SPECS.items(), 1)]
    lines += [
        "",
        f"每一档都要给 `strategy`（通用工具箱里的一招：{'、'.join(AR.STRATEGIES)}）与 "
        "`why_strategy`（这一轮为什么用这一招）—— 只写方法名等于没交代。",
        f"不许出现这些词：{'、'.join(AR.F_BANNED_MARKERS)} —— 写了会被判不成形打回。",
        "",
        # ---- 「推进」的定义：每轮一批（≥3 条）新事实
        #
        # 业主 2026-10-19 裁定：这一条只是提示词里的嘱托，不是判据（门）。
        # 为什么必须写进提示词（真机 mp4 那趟）：F 的轮次里有大量"复述已知 / 换个措辞 /
        # 把文献结论重排"的产物 —— 收工门按 `plan_progress_rows` 收紧了，但提示词
        # 从未要求"这一轮必须带来新东西"，于是模型把"整理"当成了"推进"。
        # 为什么不做成判据：阈值（≥3）是编排口径，不是形态判据；做成门会改
        # `closing._round_advanced` 的读数口径、并追溯性地打红存量验收表 ——
        # 业主明确要求"阈值保持现状"。所以这一段只改提示词，别在解析层拦它
        # （下一批人若要把它做成门，先按 FC-27 之外的裁定流程走，别顺手加）。
        "## 2. 这一轮必须产出一批新事实（至少 3 条）—— 这就是「推进」的定义",
        "这一轮**必须产出一批新事实：至少 3 条**，可以跨类型组合（不必四条路都走），"
        "四条路是：",
        "① 一条**新的引理 / 命题陈述**（台账里还没出现过的断言）；",
        "② 一个**新的反例或反例族**（带具体参数与检验方式）；",
        "③ 一个**新的数值界 / 不等式**（带可复现的算法与参数域）；",
        "④ 一步**新的归约**（把当前目标化归到一个更小的、可判的子目标，并说明为什么它更小）。",
        "这 ≥3 条要能**逐条点名**（每条一句话 + 它算哪一类），并落进这一轮的产物里 ——"
        "`new_subgoals` / `statements` / `experiments` / `cites` 任一处查得到。",
        "**只整理不算推进**：复述已知结论、把文献结论换个措辞、重排章节、"
        "罗列「还需要什么」、把同一脚本再跑一遍 —— 这些一条都不算那 3 条里的任何一条。",
        "只给 1 条（或 0 条）也不算推进；确实产不出这一批 ⇒ **落 `dead_end`**，"
        "并在受控理由里写清「卡在哪一步、缺什么才能产出这一批」。",
        "",
        # ---- 第 2.1 段：proof 档的明确出口（2026-10-26，死结 3 的修法）
        #
        # 真机读数（sylow3–sylow6）：10 个计划各 1 轮、每轮都是 dead_end，
        # `F.step` 的 action=proof 一次都没有。其中一层是提示词只列了四档、
        # 没有一条话说清"论证到什么程度就该交 proof"，而第 2 段（每轮至少 3 条新事实）
        # 在措辞上只点名 reduction 那一类动作 ⇒ 模型读到的是"交论证不算推进"。
        # 判据的正文只写一份（`attackround.PROOF_EXIT_CRITERIA`），这里只负责摆出来。
        "## 2.1 什么时候该交 `proof`（这一节的判据是可判定的，照着判就行）",
        "论证已经写到能收尾时，这一轮就该交 `proof` —— 三条判据：",
        *[f"{i}. {line}" for i, line in enumerate(AR.PROOF_EXIT_CRITERIA, 1)],
        "反过来：还缺一条中间引理 / 需要一个新的反例族 / 需要一个新的数值界 ⇒ 交 "
        "`reduction` 或 `counterexample_request` 或 `dead_end`，不要硬把半截论证写成 `proof`"
        "（`steps` 里那一步会当场被 `assumption` / 缝的判据拦下）。",
        *PROOF_DISPATCH_SECTION,
        # ---- 第 3 段：上下文（事实，不是形状 —— 所以排在词表之后）
        "## 3. 这一轮的上下文（已知事实，不是提示）",
        f"难题：{plan.get('problem')}",
        f"难题键：{plan.get('problem_key')}（第 {int(plan.get('rounds') or 0) + 1} 轮，"
        f"预算上限 {dict(plan.get('budget') or {}).get('max_rounds')} 轮）",
        f"子目标 {sg.get('sid')}（owner={owner}）：{sg.get('text')}",
        f"它的可检验形式：{sg.get('testable') or '（没写 —— 这一轮的空缺就是它）'}",
        f"这条子目标已有证据：{list(sg.get('evidence_ids') or []) or '（无）'}；"
        f"已跑实验：{list(sg.get('experiment_ids') or []) or '（无）'}；"
        f"已试过的招：{list(tried) or '（无）'}",
        "",
        # ---- 第 4 段：引用纪律 + 当轮可引用 id（R-03：mp4-6 计划 000001 编了一条 §A5）
        "## 4. 引用纪律（`cites` / `best_partial[].ids` 里能写什么）",
        AR.CITE_DISCIPLINE,
        f"本轮可引用作命题依据的 id（现算自台账，命题依据只许从这里挑；"
        f"概念 / 定义按 §4.1 那条走依赖面，它们不是命题依据）：{AR.citable_ids_line(citable_ids)}",
        "（上面那一列是命题依据；已签概念 / 定义见 §4.1：可作定义类依赖写进 `cites` 与 `## 依赖` 表，不作命题依据，也不由这一列限制。）",
        "",
        # ---- 第 4.1 段：写证明时可读可引的在册命题（业主 2026-10-24：「依赖由 F 写」）
        #
        # 为什么必须把命题清单摆进提示词：改前这一块只列子目标自己攒的那几条证据，
        # 模型根本不知道台账里有哪些命题可引 ⇒ "引用在册定理"在真机里没有发生的机会，
        # 依赖面于是恒 0 行。清单由 `_Dependency.citable_statements` 现算（不手工抄），
        # 与本轮 citable id 同源。
        "### 4.1 写证明时可以读、也可以引用的在册命题（B 已收录；已签概念可读、可作定义类依赖写进 `cites`，不可当命题依据；依赖按下面那张表写）",
        "业主 2026-10-24 的最终形态：作者只写内容，登记由收方读稿产生（与 V 读你的手稿再签字"
        "同一个逻辑）。所以两件事分开：① 把 `stmt:<号>` 写进那一步的 `cites`（引用在产物里的"
        "机器可读落点）；② 手稿里写一节固定格式的 `## 依赖`（三列必填），**B 读这一节落依赖"
        "台账** —— 你不写依赖表。",
        "格式逐字：`| 引用（F 的原话） | 命题号（stmt:NNNNNN） | 用在哪一步 |`；一行一条引用。"
        "路径号不进稿（它是第四列，由 B 的秘书在收录事务里分配 —— 第 2 条证明的依赖因此"
        "落 `stmt:<命题号>#p2` 那一组）。",
        "**引用门槛是 proof_review 级及以上**（业主同一天加码裁定，逐字："
        "「proof_review级及以上才可引用」）：下面列出来的**命题**都是够格的；标着 "
        "`kind=concept` 的那几条是**已签概念**——**可读，也可以作为依赖写进 `cites`**"
        "（概念 / 定义是合法依赖，和命题同级；它们没有等级轴），但它**不可当命题引**："
        "可引门只放命题（概念不在可引池里），它顶替不了一条命题依据。档位更低的"
        "（cross_check / heuristic）或档位读不到的，B 读稿时会整笔拒收并点名。**命题的依赖面应当含必要概念**：只从上面这些**已签且正文确实用到**的相关概念里选，写进用到它们那一步的 `cites`；**没有相关的已签概念就不写**（不拿未签概念或无关概念凑数）。",
        "**引了却不写进 `cites`、也不写依赖段，B 会整笔拒收**：手稿没有 `## 依赖` 那一节而正文里"
        "引用了在册命题时，B 的受控码是 `dependency_section_missing`（补上那一节再交）；"
        "**正文每一次「根据 / 由」都要落一行引用；空表只在正文确实一次在册引用都没有时才是"
        "合法声明**（框架按正文核过才这么读 —— 概念 / 定义也算引用）。",
    ]
    if statements:
        lines += [f"- {line}" for line in statements]
        if statements_note:
            lines.append(statements_note)
    elif statements_note:
        lines.append(statements_note)
    lines.append("")
    # ---- P2-3：证据正文（不只是 id）
    if evidence:
        lines += [
            "这些证据**已经在本台账里了**，正文摘要如下（不要当成没做过、也不要再引一个"
            f"台账里没有的 id）：每条最多 {_EVIDENCE_ITEM_CHARS} 字、整块最多 "
            f"{_EVIDENCE_BLOCK_CHARS} 字，超出即截断（截断处会写明原长）——",
        ]
        lines += [f"- {line}" for line in evidence]
        lines.append("")
    else:
        lines += ["这条子目标**还没有任何证据正文可读**（`evidence_ids` 是空的）—— "
                  "这一轮的产物要么造出新东西（新子目标 / 实验判据），要么如实 `dead_end`。", ""]
    # ---- P2-4：上一轮/前几轮发生了什么（history 回灌）
    if history:
        lines += [
            "## 5. 此前几轮**已经发生过**的事（按轮给；别把它们当成没做过，也别逐字重说一遍）",
        ]
        lines += [f"- {line}" for line in history]
        lines.append("")
    # ---- P3-5：上一次交的产物为什么不成形（带原因重问；`retry_note` 由 attackround 造，
    # 它自己复述四档并逐字引用上一次的原文 —— 这里只负责把它摆出来）
    if retry_note:
        lines += [
            "## 6. 上一次的产物不成形 ⇒ 带着原因重说一次",
            "⚠️ 你上一次的产物**不成形**；按下面这几条重说一次"
            "（只改不成形的地方，别把已经想对的部分丢掉）：",
        ]
        lines += [f"- {seg}" for seg in str(retry_note).splitlines() if seg.strip()]
        lines.append("")
    # ---- 第 7 段：交差自评（业主 2026-11-02：「F具体是否收工靠它自己评判」）
    #
    # 为什么写进提示词：三条自评判据是"F 自己判"的，框架不替它判 —— 它没写时
    # `agent_f/delivery.py` 只能如实标 `source="derived"`（按盘上证据推的，不是自评）。
    # 为什么它不是"收工开关"：这一段只要求每轮顺带写一格自评；收不收工仍看逐条读数
    # （`delivery` 那一格）与三条判据，一条签到手不等于交差。
    lines += [
        "",
        "## 7. 交差自评（每一轮都顺带写一格 `self_assessment`；它不是收工开关）",
        "一个任务可以产出多条成果，**不要因为一条拿到签就收工**。你的交差读数按条读"
        "（`F.step` 的 `delivery`：`signed_count` / `pending_count` / `unsigned_count` / "
        "`coverage` / `self_assessment`）。收不收工由你自己判，三条各给一档：",
        "1. `comprehensive`：是否全面研究了 D 交给你的攻坚任务 —— `comprehensive`"
        "（每条子目标都研究过）/ `partial`（只研究了一部分）/ `not_comprehensive`（还没开始）；",
        "2. `enough_output`：是否尽力做出了足够多的成果（**也可以是没成果**）—— "
        "`enough_output`（成果都签了）/ `some_output`（有成果、还没全签）/ `no_output`"
        "（研究了、尽力了、0 条成果 —— 这是**合法的收工理由**）；",
        "3. `partial_output`：即使没完成原定任务，是否产出了一些小的阶段性成果 —— "
        "`partial_output`（归约 / 反例族 / 排除的路 / 部分引理）/ `none`（没有）。",
        "还有两类要一起写（交差读数会逐条点名还没签的成果，并要你留痕）：",
        "- `next_move`：还没签的那些你打算怎么办 —— **由你定**，举例（不是枚举）："
        "换一条证明路线重做那一步 / 把命题拆成几条更弱的引理 / 去补缺的工具或引理 / "
        "减弱自己的断言（定理→条件性结论/猜想）/ 明确放弃该命题 / 判断是 V 的误判、"
        "带理由再送一次（代价由你承担）；",
        "- `why`：为什么这么选（一句你自己的话）。",
        "写法：与产物同一个 JSON 对象，平级一格 —— "
        '`"self_assessment": {"comprehensive": "...", "enough_output": "...", '
        '"partial_output": "...", "next_move": "...", "why": "你自己的话"}`。',
    ]
    lines += [
        "只输出一个 JSON 对象，不要写解释、不要写 Markdown 围栏。",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------- K4：写回的增量合并
#
# 为什么需要这一格：`step` / `abandon_plan` 的读-改-写改前是「事务外读到整行 → 改 → 事务里
# 整行 upsert」。两个实例并发各推一轮时，后提交的那一笔把先提交的那一行整段覆盖掉 ——
# rounds 少一轮、history 少一行、子目标状态回退。锁本身（`store.tx`）早就跨进程有效，错的是
# 「在锁外读、在锁内整行盖」。所以写回改成：事务里重读那一行，只把我这一轮的增量并上去。


def _merged_plan_round(fresh: Mapping[str, Any], base: Mapping[str, Any],
                       mine: Mapping[str, Any]) -> dict[str, Any]:
    """把「我这一轮的改动」并到事务内重读到的那一行上（K4 的唯一合并点）。

    `base` 是我开工时读到的快照，`mine` 是我改完的那一行，`fresh` 是事务内刚重读的
    那一行（别的实例可能已经提交过一轮）。三格按「增量」合并：

    - `history`：只追加「我新落的那几行」（`mine` 比 `base` 多出来的尾巴）；重读那一行
      已有的行一行不动 —— 整行 upsert 丢的正是别人的这一截。
    - `rounds`：只加「我这一轮加的增量」（`mine - base`），不是把我的绝对值写上去。
    - `subgoals`：按 `sid` 合并 —— 我改过的那几条用我的，我没动过的用重读到的（别人这一轮
      推进的子目标状态不许被我覆盖），我新增的（`sid` 不在 `base` 里）追加在后面。

    `status` / `best_partial` / `updated_at` 仍是计划级的单格（K4 剩下的那一半）：取我这一轮
    算出来的值 —— 它们回答的是「这条计划现在怎么样」，不是「哪一轮发生了什么」。
    `history` 里两轮同号是合法的（并发两轮各记自己那一轮）：`rounds` 才是权威计数，
    schema 对 `history[*].round` 的要求是单调不减，同号满足。
    """
    merged: dict[str, Any] = {**dict(fresh), **dict(mine)}
    # `report_path`（A-0c-1）不是"这一轮的增量"，是「盘上真有一份台账」的地址：
    # 我方这一轮没落稿（空串/缺格）而事务内重读到的那一行已经有地址 ⇒ 保留那个地址。
    # 否则并发下"后提交的那一轮没落稿"会把别人已经落过的回指抹掉 ——
    # 症状正是本路要治的那一个：盘上有稿、台账里又没有了。
    if (not str(mine.get("report_path") or "").strip()
            and str(fresh.get("report_path") or "").strip()):
        merged["report_path"] = str(fresh.get("report_path") or "")
    base_h = [dict(h) for h in (base.get("history") or [])]
    mine_h = [dict(h) for h in (mine.get("history") or [])]
    fresh_h = [dict(h) for h in (fresh.get("history") or [])]
    if mine_h[: len(base_h)] == base_h:
        merged["history"] = fresh_h + mine_h[len(base_h):]
    else:
        # 不是「在工时那份 history 上追加」的形态（老调用点 / 整行重写）：按我这份写。
        merged["history"] = mine_h
    delta = int(mine.get("rounds") or 0) - int(base.get("rounds") or 0)
    merged["rounds"] = int(fresh.get("rounds") or 0) + max(0, delta)
    base_sg = {str(s.get("sid") or ""): dict(s) for s in (base.get("subgoals") or [])}
    mine_sg = {str(s.get("sid") or ""): dict(s) for s in (mine.get("subgoals") or [])}
    out_sg: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw in (fresh.get("subgoals") or []):
        got = dict(raw)
        sid = str(got.get("sid") or "")
        seen.add(sid)
        if sid in mine_sg and (sid not in base_sg or mine_sg[sid] != base_sg[sid]):
            out_sg.append(dict(mine_sg[sid]))
        else:
            out_sg.append(got)
    for sid, got in mine_sg.items():
        if sid not in seen:
            out_sg.append(dict(got))
    merged["subgoals"] = out_sg
    return merged


class _Core:
    def __init__(
        self,
        store: Store,
        *,
        config: Mapping[str, Any] | None = None,
        log: Any | None = None,
        e: Any | None = None,
        tools: ToolRegistry | None = None,
        actor: str = "agent-F",
        #: 这一趟的实例身份读数（`identity.resolve_identity` 的形状）。工具路径
        #: （`attack_tools._agent_for`）把解析好的那一份传进来；装配期只给 actor 的
        #: 调用点留空 ⇒ 由 `identity.from_actor` / `identity.resolve_identity` 现场补一份。
        #: 它只回答「这一笔是谁写的」，不改变任何动作的判据。
        identity: Mapping[str, Any] | None = None,
        # LLM 判定缝（`draft/30` §T0-8）：默认 None = 不接线 ⇒ 本角色一个 LLM 调用都不发。
        # 判定必须走 `judge.judge_json`（唯一缝协议），失败落 `judge_*` 词表，
        # 绝不许折成"没找到"。本批只插插座，接线在各条目的伪代码下进行。
        llm: Any | None = None,
        # 预算读数的注入点（P-09 的代码那一半，`draft/44:60`）：默认 `None` =
        # 调用方没有注入 ⇒ 这一轮读不到（三态里的"没查成"），而读不到
        # 不据此否决花钱 —— 不把"读数缺失"变成全局停摆；钱仍由全局预算
        # 守卫管（file:line 证据在 `attackround.BUDGET_GUARD_NOTE`）。
        # 形状只认一种：`{"status": "known"|"unknown", "left_usd": float|None,
        # "spent_usd": float|None, "why": str, "source": str}` —— 归一化在
        # :meth:`budget_of_round` 里，读不到时 `why` 写全（口径 / 谁在管钱 / 缺口）。
        # 真源为什么还没接上：`attackround.BUDGET_GAP_NOTE`（工具路径拿不到 task_id）。
        budget_reading: Mapping[str, Any] | None = None,
    ) -> None:
        self.store = store
        self.cfg: dict[str, Any] = dict(config or {})
        # ---- 实例身份（K1/K2）：一个对象一份读数，claims / ARTIFACTS / 事件 / created_by
        # 全从它取。`_agent_for` 传进来的是完整解析结果；直调用点没传 ⇒ 现场解析
        # （有台账号就退到 task_id，连台账号都没有才留角色桶 + `conflict`）。
        self.identity: dict[str, Any] = (
            dict(identity) if identity is not None
            else _IDENTITY.resolve_identity(store, "F", actor=actor))
        # 构造期只给了角色级 actor、而身份解析读到了实例 ⇒ 把 actor 一并折成实例级的那个：
        # 否则「装配时叫 agent-F、落盘时叫 agent-F-F1」又成了两份身份。解析不到时
        # 原样保留 actor（单实例直调的兼容值），冲突读数在 `self.identity` 里。
        if self.identity.get("attributed") and str(self.identity.get("actor") or ""):
            actor = str(self.identity["actor"])
        self.actor = actor
        self.llm = llm
        # ---- 装配期类型闸（`AGENTFLOW_STRICT_SEAM=1` 时生效；默认关）
        #
        # `llm=` 是 F 的判定缝插座（见形参注释）；严格档下它必须是产品那个 `LlmSeam`
        # —— `_FakeF(complete)` 那一类替身会把「判过」与「判不了」折叠成同一个读数。
        from ..llmseam import assert_real_seam

        assert_real_seam(llm, where="AgentF.__init__(llm=...)")
        self.budget_reading = budget_reading
        self.log = log

        # ---- 阈值全部来自 config（与 A–E 的既有做法一致）
        #: A 的检索请求默认 mode（`broad`/`topical`/`precise`）。
        #: 攻坚里的检索请求面向某个具体子目标，因此默认 `precise`
        #: —— 但 `precise` 在 schema 里要求非空 `content_description`，
        #: 所以本模块一定会把子目标文本作为描述带上（见 `_deploy_a`）。
        self.search_mode = str(self.cfg.get("search_mode", "precise"))
        #: 检索请求的优先级。默认 None = 交给冻结契约查表
        #: （`interactions.resolve_priority`，见 `schema.SUBMITTER_DEFAULT_PRIORITY`）。
        #: 查表结果可能是 `"low"`：`"agent-F"` 不在那张表里，于是走
        #: "未登记的提交方一律 low"这条规则。这是契约规定的保守默认，
        #: 不是缺陷；要让 F 的请求排在前面，就在 config 里显式给一个优先级
        #: （那是一个有意的决定，而不是替框架猜）。
        self.search_priority = self.cfg.get("search_priority")
        #: 提交方身份（决定默认优先级）。不用 `actor`：`actor` 是"这次运行的标签"，
        #: `submitted_by` 是"提交方身份"，混用会让运行标签落到"未登记提交方"上，
        #: 默认优先级静默从 medium 掉到 low（C 那边踩过同一个坑）。
        self.submitter = str(self.cfg.get("submitter", "agent-F"))

        #: E 的实例（惰性构造）。注入点存在是有意的：验收测试可以塞一个假的 E，
        #: 而生产路径用真的。`None` 表示"还没构造"，不是"禁用 E"。
        self._e = e

        self.tools = tools if tools is not None else install_f_tools(self.store)
        # ---- 绑定角色（`P-14`）：注入的注册表同样要绑（`AgentD` 那条注释同族）。
        if self.tools.bound_role is None:
            self.tools.bound_role = "F"
    def _log(self, message: str, **extra: Any) -> None:
        if self.log is not None:
            try:
                self.log(message, **extra)
            except Exception:  # noqa: BLE001 - 日志失败不该打断攻坚
                pass

    # ---- 预算读数（P-09 的代码那一半，`draft/44:60`）

    def budget_of_round(self) -> dict[str, Any]:
        """本轮"还剩多少可花 / 已经花了多少"的读数（两态：读得到 / 读不到）。

        为什么要有这个注入点：这一支此前只从 `config` 的四个键
        （`round_budget_usd` / `round_cost_usd` / `round_cost_cap_usd` / `spent_usd`）
        取数，而那四个键在工具路径上没有赋值点（`draft/44` J-07 实测）——
        于是"闸门读到的预算"与"账上真实的预算"是两回事，且没有任何地方会红。
        现在读数由一个显式入口注入，读不到时如实标 `unknown`。

        三态纪律：`status="unknown"`（读不到）与 `left_usd=0.0`（读到了、是零）
        是两件事，绝不许折成同一个值 —— 前者不是事实，不许当否决面用；
        后者是事实，仍然否决（见 :func:`attackround.pre_spend_gate`）。
        """
        from .. import attackround as AR

        raw = self.budget_reading
        if raw is None:
            # K3 的 ④：改前这里只有"注入"一条路，而工具路径上没有任何注入点
            # （`grep budget_reading=` 全仓零命中）⇒ 每一轮 step 都是 `unknown`
            # （清单：22/22 趟 `budget_known=False`）。现在退到盘上的两个真源现读：
            # 已花（`usage_ledger`，经 `modelcost.reconcile_usage` 唯一那份求和）与
            # 总额（`budget.json`，经 `budget.limit_usd` 唯一那个取值口）。
            return self._ledger_budget()
        if not isinstance(raw, Mapping) or str(raw.get("status") or "") not in ("known", "unknown"):
            shape = (dict(raw) if isinstance(raw, Mapping) else repr(raw))
            return self._unreadable_budget(
                f"注入的预算读数不成形（{type(raw).__name__}: {shape}）—— 只认 "
                '{"status": "known"|"unknown", "left_usd": …, "spent_usd": …, '
                '"why": …, "source": …} 这一种形状')
        if str(raw.get("status")) == "known" and raw.get("left_usd") is not None:
            return {
                "status": "known",
                "left_usd": float(raw["left_usd"]),
                "spent_usd": (None if raw.get("spent_usd") is None
                              else float(raw["spent_usd"])),
                "source": str(raw.get("source") or "注入（未写 source）"),
                "why": "",
            }
        return self._unreadable_budget(
            str(raw.get("why") or "注入的读数自称读不到，但没写为什么"))

    @staticmethod
    def _unreadable_budget(why: str) -> dict[str, Any]:
        """读不到时的统一读数：`why` 里必须同时写全三件事，一句都不能省。

        三件事分别是：① 口径（`BUDGET_UNREADABLE_NOTE`：如实说读不到，且不据此
        把路堵死）② 谁还在管钱（`BUDGET_GUARD_NOTE`，带 file:line）
        ③ 缺口在哪（`BUDGET_GAP_NOTE`，带 file:line）。
        只写①会留下一个"永远 unknown 但没人说为什么"的静默洞；
        只写③会让读的人以为"没人管钱了"。
        """
        from .. import attackround as AR

        return {
            "status": "unknown",
            "left_usd": None,
            "spent_usd": None,
            "source": "无（读不到）",
            "why": (f"{why} ⇒ {AR.BUDGET_UNREADABLE_NOTE}。"
                    f"{AR.BUDGET_GUARD_NOTE}。{AR.BUDGET_GAP_NOTE}。"),
        }

    def _ledger_budget(self) -> dict[str, Any]:
        """没有注入读数时，现读盘上的两个真源：已花（`usage_ledger`）与总额（`budget.json`）。

        K3 的 ④（真机清单：22/22 趟 `step` 的 `budget_known=False`）：改前这一格只有
        "调用方注入"一条路，而工具路径上没有任何注入点 ⇒ 花钱之前的闸门（I9）与模型看到的
        读数永远是"读不到"。这一档把它接回既有的两个单一来源，不新造账：

        - 已花 = `modelcost.reconcile_usage(store)["ledger_usd"]` —— 权威账那一份求和
          （`usage_ledger`；不在这里再写一份 `sum(row["usd"])`）；
        - 总额 = `budget.limit_usd(root)` —— 预算寄存器那个唯一取值口（没设过 ⇒ `None`）。

        三态纪律：两格都读得到才 `known`；任一读不到 ⇒ `unknown` 并写清缺哪一格
        （「读不到」不是「还剩 0」，也不是「还剩很多」）。
        """
        root = str(getattr(self.store, "root", "") or self.cfg.get("workspace_root") or "")
        try:
            from .. import modelcost as _MC

            spent = float(_MC.reconcile_usage(self.store)["ledger_usd"])
        except Exception as exc:  # noqa: BLE001 —— 账本读不出来 = 没查成
            return self._unreadable_budget(
                f"已花多少读不出来（`usage_ledger` / `tasks`：{type(exc).__name__}: {exc}）")
        if not root:
            return self._unreadable_budget("没有工作区根 ⇒ 预算寄存器读不到")
        try:
            from .. import budget as _B

            total = _B.limit_usd(root)
        except Exception as exc:  # noqa: BLE001 —— 寄存器读不出来 = 没查成
            return self._unreadable_budget(
                f"预算寄存器读不出来（{type(exc).__name__}: {exc}）")
        if total is None:
            return self._unreadable_budget(
                f"盘上没有预算寄存器、调用方也没给上限 ⇒ 剩余算不出来"
                f"（已花 ${spent:.6f} 读得到）")
        return {
            "status": "known",
            "left_usd": round(float(total) - spent, 6),
            "spent_usd": spent,
            "source": "budget.json（总额）+ usage_ledger（已花）",
            "why": "",
        }

    @staticmethod
    def _with_checks(out: dict, checks: Mapping[str, Any]) -> dict:
        """把这一轮的预算读数放进返回值（键名固定：`budget_known` / `budget_reading`）。

        为什么必须进返回值而不是只写在注释或日志里：读数是给调用方
        （M/D 与台账）用的。产出而不被消费正是本项目记过的 P4 那一档。
        """
        out["checks"] = dict(checks)
        return out

    def _stamp(self) -> str:
        return S.now_iso()

    #: 未归因的 actor（`host._actor_for` 在没给实例标签时给的就是这个）。计划归属
    #: 只在 `self.actor` 恰好是它时才去补全 —— 否则装配期已经折进来的实例标签优先。
    DEFAULT_ACTOR: str = "agent-F"

    def _refresh_identity(self) -> dict[str, Any]:
        """写盘前把实例身份补一次（每次都现解析：绝对编码不许用构造期的快照）。

        为什么需要「补一次」：`AgentF` 可能在 `calling_as(...)` 之外构造（直调、
        夹具、装配期），构造期读不到台账号/名册；而真正写盘发生在上下文里。此时按
        构造期的角色级 actor 落盘，就是 K1 的病因（盘上只剩 `agent-F`）。所以每个写口
        在动手之前问一次；读不到就保留角色桶，并把 `conflict` 留在 `self.identity` 里。

        2026-12-09（业主口径「凡是要识别产物归属哪个实例的地方都要用绝对编码」）：
        这里不再"已归因就原样返回" —— 构造期那份读数即使有实例名，也可能没有台账号
        （`from_actor` 只给 `task_id=""`），而 claims / ARTIFACTS / `mss:` 的归属键
        必须带 `task_id`。空号被当成"已解析"的后果是整份稿记不到任何一条 task 上。

        读数是对象级的一份：一旦解析到实例名，`self.actor` 也跟着折成实例级，
        于是展示格用的是同一个字符串；判据键只认实例级绝对编码
        （`instance_code`，`identity.same_task` 比它），`task_id` 只作记录格。
        """
        prev_task = str(self.identity.get("task_id") or "").strip()
        got = _IDENTITY.owner_for(self.store, "F", actor=str(self.actor or ""))
        # 台账号也是"这一趟是谁"的一部分：`owner_for` 只从 conductor 挂点读号，直调 /
        # 夹具没有挂点时读不到。构造期显式给过的号在这一层保住 —— 否则写盘面会把它
        # 丢掉，`created_by_task` 就成了空串（缺号 ⇒ unknown，不是"退回名字"）。
        if not str(got.get("task_id") or "").strip() and prev_task:
            got = _IDENTITY.owner_for(self.store, "F", actor=str(self.actor or ""),
                                      task_id=prev_task)
        # 现读不该把已经解析到的实例名降级成台账号：`resolve_identity` 的最后一道兜底
        # 是拿 `task_id` 当标签，而展示格（ARTIFACTS.instance / claims.instance）要的是
        # 名册名。只在"新读数没有实例名、或实例名就是台账号"时保留上一次的实例名。
        prev_instance = str(self.identity.get("instance") or "").strip()
        if prev_instance and prev_instance != str(got.get("instance") or "").strip():
            fresh = str(got.get("instance") or "").strip()
            if not fresh or fresh == str(got.get("task_id") or "").strip():
                got["instance"] = prev_instance
                got["actor"] = _IDENTITY.actor_for("F", prev_instance)
        if got.get("attributed") and str(got.get("actor") or ""):
            self.actor = str(got["actor"])
        # 实例级绝对编码（2026-12-10）：出生即定、跨 summon 不变 ⇒ 构造期快照里有
        # 就保留那一格（直调 / 夹具的显式码优先；生产路径的快照本身来自现读）。
        # 快照没有才用这一次现读的结果。
        prev_code = str(self.identity.get("instance_code") or "").strip()
        # 现读那一格也要读一次：快照没有码时用它（两处读法同一个键，不另写）。
        fresh_code = str(got.get("instance_code") or "").strip()
        if prev_code:
            got = dict(got)
            got["instance_code"] = prev_code
            got["instance_checked"] = True
            got["instance_source"] = "snapshot"
        elif fresh_code:
            # 现读已经有码：保留它（实例码出生即定，两处读法同值）。
            pass
        self.identity = dict(got)
        return dict(got)

    def _plan_owner(self) -> str:
        """这一笔计划该记在哪个 F 名下（`attack_plans.created_by`，也是并发上限的分桶键）。

        ## 为什么不能直接把 `self.actor` 写进 `created_by`
        业主 2026-11-13 的口径是"一个 F 同时推进的 plan 不超过 2 条"。而 `self.actor`
        在真机路径上有两种取值：装配期由 `host._actor_for(role, instance)` 生成
        `agent-<role>-<instance>`（给了实例标签时），或者退回默认的 `agent-F`
        （没给时）。默认那一档下，所有 F 实例的计划都写同一个 `created_by`
        ⇒ "一个 F 开了几条"在盘上分不开，上限就只能按全体计数（那会把"按研究方向
        开多个 F"判成超限 —— 与业主同一批裁定的 R1 直接打架）。

        ## 补全只做一件事：拿当前召唤号问名册名（读不到就不编）
        判据与冲突读数现在只有一份：:func:`identity.owner_for`（本方法只转发）。
        它按「名册名 > 召唤标签 > tasks.instance > 台账号」取规范标签，四套键不一致
        时把 `conflict` 写进 `self.identity` —— 不再像改前那样把「读不到」悄悄
        折成 `agent-F` 而不留话。
        """
        return str(self._refresh_identity().get("actor") or self.actor or "")

    def _plan_owner_code(self) -> str:
        """这一笔计划的实例级绝对编码（`attack_plans.instance_code`，归属判据的唯一键）。

        2026-12-10 业主口径「所有说绝对编码的地方都不是任务号，而应该是实例级绝对
        编码」：同一实例跨 summon / 唤醒拿到的是同一个码（名册项自己的号，
        `identity.INSTANCE_CODE_SOURCE`），两个同名不同实例取值不同。

        `created_by` 是 `agent-F-<名册名>` 展示键，`created_by_task` 是"哪一趟写的"
        记录格 —— 两者都不参与判定。

        读不到码（直调 / 夹具 / 老工作区）⇒ 空串。空串不是"没有归属"，而是"判不了"：
        读侧按 `identity.same_task` 的三态落 `unknown`，不拿 `created_by` / `task_id` 兜底。
        """
        return str(self._refresh_identity().get("instance_code") or "").strip()

    def _plan_writer_task(self) -> str:
        """这一趟动作的台账号（`created_by_task` 记录格：这一行是哪一趟写的）。

        它不是归属判据键（见 :meth:`_plan_owner_code`）；只用于留痕与审计。
        """
        return str(self._refresh_identity().get("task_id") or "").strip()

    # ---- 计划归属（K3）：谁能推 / 谁在看 / 上限按谁算
    #
    # 改前的形态：`created_by` 只在 `create_plan` 的分桶里被读；`step` / `abandon_plan` /
    # `status` / `list_plans` / 判重全不看它 —— 于是"这条计划属于哪个 F"在盘上有读数、
    # 在判据上没有消费者（AUDIT-F：plan 000001 属 t-000026，六轮里属主只拿 3 轮，
    # 20:19:22 由 t-000049 推到 stalled，seq 4150）。下面这三个方法是它的唯一判据：
    # `_plan_scope`（这一笔要不要按归属过滤）、`_plan_owner_of`（这一行归谁）、
    # `_require_own_plan`（不是我的就受控拒）。四个入口都只调这三个，不各写一份。

    #: 「别的角色在读」的那几个（`attack_tools._READ_ROLES` 去掉 F）：D/G/H 按
    #: `specs/d.py:254-267` 的裁定可以查 F 的 plan（「你可以查 F 的 plan，也可以就 plan
    #: 提建议」）⇒ 归属过滤只落在 F 自己的调用上，读口不替他们收窄。
    PLAN_READER_ROLES: tuple[str, ...] = ("D", "G", "H")

    def _plan_scope(self) -> dict[str, Any]:
        """这一笔调用要不要按归属过滤（K3 的唯一分桶读数）。

        返回 `{scoped, mine, owner_code, role, attributed, why}`：

        - 调用方是别的只读角色（D/G/H）⇒ 不过滤：他们要看的是"有哪些计划"，
          不是"我的计划"（`specs/d.py` 逐字授权）；`role` 从 `conductor.calling_as`
          那条挂点读（工具路径上每一笔都在那个上下文里）；
        - 这一笔没有实例级绝对编码（直调 / 脚本 / 单测）⇒ 不过滤，`why` 写明为什么 ——
          与 `identity` 的三态同一口径：读不到实例时不许假装自己是某一个；
        - 其余（F 的实例调用）⇒ 按 `mine` 过滤：推进 / 放弃 / 查看别人的计划一律受控拒。
        """
        role = ""
        try:
            from .. import conductor as _C

            role = str(_C.current_role() or "")
        except Exception:  # noqa: BLE001 —— 读不到调用方角色 ⇒ 按"没有角色挂点"处理
            role = ""
        code = self._plan_owner_code()
        attributed = bool(self.identity.get("attributed")) and bool(code)
        mine = code or str(self.actor or self.identity.get("actor") or "")
        if role and role in self.PLAN_READER_ROLES:
            return {"scoped": False, "mine": mine, "owner_code": code, "role": role,
                    "attributed": attributed,
                    "why": (f"调用方是 {role}：只读角色可以查 F 的 plan"
                            "（`specs/d.py:254-267`），归属过滤不落在读口上")}
        if not attributed:
            return {"scoped": False, "mine": mine, "owner_code": code, "role": role,
                    "attributed": False,
                    "why": ("这一笔没有实例级绝对编码（直调 / 脚本 / 单测）⇒ 不按归属过滤；"
                            "写口仍受判据，归属读数在 `identity.instance_why` 里")}
        return {"scoped": True, "mine": mine, "owner_code": code, "role": role,
                "attributed": True,
                "why": f"按实例归属过滤：mine={mine!r}（实例级绝对编码）"}

    def _plan_owner_of(self, row: Any) -> dict[str, Any]:
        """这一行计划归谁：`{checked, mine, owner_code, owner_task, state, owned,
        foreign, unowned, why}`。

        判据只有一条（2026-12-10 业主口径「所有说绝对编码的地方都不是任务号，而应该是
        实例级绝对编码」）：读 `attack_plans.instance_code` 与这一笔的 `instance_code`，
        两边都有码才判 `same` / `foreign`。`created_by` 是展示格，`created_by_task`
        是"哪一趟写的"记录格 —— 两者都不参与判定。

        老行没有 `instance_code`（本次口径之前落的行，包括只带 `created_by_task` 的
        行）⇒ `state="unknown"`：`owned=False, foreign=False`，`why` 明写"不拿
        created_by / created_by_task 兜底"。这一档既不是"我的"也不是"别人的"：
        `_require_own_plan` 只在 `foreign` 时受控拒（老计划仍推得动），但读数不会把
        "判不了"说成"就是我的"。

        角色桶 / 空 `created_by` 同理：没有实例级绝对编码就没有归属判据，不退回去比名字。
        """
        row_d = dict(row) if isinstance(row, Mapping) else {}
        owner_display = str(row_d.get("created_by") or "").strip()
        owner_code = str(row_d.get("instance_code") or "").strip()
        owner_task = str(row_d.get("created_by_task") or "").strip()
        mine_code = self._plan_owner_code()
        state = _IDENTITY.same_task(owner_code, mine_code)
        foreign = state == "foreign"
        unknown = state == "unknown"
        if unknown:
            why = (f"instance_code={owner_code!r}、我={mine_code!r}：有一边没有"
                   f"实例级绝对编码 ⇒ 归属判不了（unknown）；不拿 "
                   f"created_by={owner_display!r} / created_by_task={owner_task!r} 兜底")
        elif foreign:
            why = f"instance_code={owner_code!r}，我={mine_code!r} ⇒ 别人的计划"
        else:
            why = f"instance_code={owner_code!r} 就是我的实例编码"
        return {"checked": True, "mine": mine_code, "owner": owner_code,
                "owner_code": owner_code, "owner_task": owner_task,
                "owner_display": owner_display,
                "state": state, "owned": state == "same", "foreign": foreign,
                "unowned": unknown, "unknown": unknown, "why": why}

    def _require_own_plan(self, row: Any, *, action: str) -> dict[str, Any]:
        """推进 / 放弃 / 查看一条计划之前：不是自己的就受控拒（K3）。

        `kind` 落在既有那一档（工具层是 `plan_error`），细码 `PLAN_NOT_YOURS` 逐字在正文里
        —— 与 `abandon_plan` 那五条拒信同一处置（`_guard` 的契约只认 `plan_error` /
        `validation_error`，见 `_support.PLAN_NOT_YOURS`）。

        返回值是这一行的归属读数（加上 `scope` 那一格），供调用方把"为什么放行"也写进读数。
        """
        got = self._plan_owner_of(row)
        scope = self._plan_scope()
        orphaned = bool(scope["scoped"] and got["foreign"]
                        and self._plan_owner_task_ended(row))
        if scope["scoped"] and got["foreign"] and not orphaned:
            pid = str((dict(row) if isinstance(row, Mapping) else {}).get("plan_id") or "")
            raise PlanError(
                f"拒绝{action}（{PLAN_NOT_YOURS}）：计划 {pid!r} 不属于你 —— "
                f"instance_code={got['owner_code']!r}"
                f"（created_by={got['owner_display']!r}，"
                f"created_by_task={got['owner_task']!r}），你是 {scope['mine']!r}。"
                "计划归立它的那个 F 实例：非属主推一轮会让它的 rounds / history / 子目标"
                "状态与属主的读数打架（K3）；请推进自己的计划，或把建议交回属主 / 父 D"
            )
        got["scope"] = scope
        got["owner_task_ended"] = orphaned
        if orphaned:
            got["why"] = (str(got.get("why") or "")
                          + f"；原属主任务 {got.get('owner_task')!r} 已终态 ⇒ "
                            "按孤儿计划接管口径允许同角色 F 接手")
        return got

    def _plan_owner_task_ended(self, row: Any) -> bool:
        """计划的 created_by_task 是否已终态（2026-12-19：孤儿计划不能永远无人能收）。

        真机 projects/orientation：15 条 attack_plans 的 created_by_task 全是 done
        （t-000006/7/8/9/455/...），但 14 条仍 attacking；新 F 实例反复
        `plan_not_yours`（8 次）——旧属主已退场，没有 transfer 口，计划推不动也放不下。
        只有「任务行确实在册且已离活档」才放行（读不到 / 无行 / 仍 pending|running
        ⇒ 仍按原归属拒绝，不把 unknown 当 orphaned）。
        """
        try:
            owner_task = str((dict(row) if isinstance(row, Mapping) else {})
                             .get("created_by_task") or "").strip()
        except Exception:  # noqa: BLE001
            return False
        if not owner_task:
            return False
        try:
            tasks = self.store.rows("tasks")
        except Exception:  # noqa: BLE001 —— 读不成按 unknown，不猜
            return False
        owner = next((t for t in tasks if str(t.get("task_id") or "") == owner_task), None)
        if owner is None:
            return False
        status = str(owner.get("status") or "")
        if status in ("pending", "running"):
            return False
        return bool(str(owner.get("ended_at") or "").strip()
                    or status in ("done", "failed", "blocked", "cancelled"))

    @property
    def e(self) -> Any:
        """E 的惰性实例。

        为什么惰性：E 与 F 是并行开发的两个模块，F 必须能在 E 缺席时被导入、
        自检、跑测试。真正需要时（要跑实验的子目标）才构造 ——
        而如果那时 E 不可用，必须显式失败（见 `_deploy_e`），
        不允许静默跳过（FC-08）。
        """
        if self._e is None:
            from ..agent_e import AgentE  # 惰性：agent_e 反过来 import agent_f 的话也不成环
            from ..llmseam import role_seam

            sub = self.cfg.get("agent_e")
            self._e = AgentE(
                self.store,
                config=dict(sub) if isinstance(sub, Mapping) else {},
                workspace_root=self.cfg.get("workspace_root"),
                log=self.log,
                # S-10(a)：F 建 E 的时候把 E 自己的那条缝接上 —— 只用于
                # `author_script` 写脚本（判读一个字不改，FC-16）。
                # 为什么由 F 来取：`role_seam` 是按角色索引的单一来源，而这里是
                # 全仓唯一构造 AgentE 的地方；F 的缝与 E 的缝互不借用
                # （各是各的表项，`llmseam` 的注释把这条写死了）。
                # 没登记就是 `None` ⇒ `author_script` 如实回 `no_seam`
                # （"没接线"必须是显式事实，不许静默降级成一份空脚本）。
                llm=role_seam("E"),
            )
        return self._e
    def _call(self, name: str, **params: Any) -> Any:
        """调工具并解开 `ToolResult`；失败返回 None（本层不留错误账本 —— F 侧零读者）。"""
        res = self.tools.call(name, **params)
        if not res.ok:
            return None
        return res.data
    def _plan_row(self, plan_id: str) -> dict | None:
        return next(
            (r for r in self.store.rows("attack_plans") if str(r.get("plan_id")) == str(plan_id)),
            None,
        )
    def _default_budget(self) -> dict:
        """本次运行的默认预算。

        默认值是 `tools/attack_tools.DEFAULT_BUDGET`，但构造时可以按维度覆盖
        （例如 cfg 里给 `max_rounds=3`）。

        为什么要留这个口子：如果 cfg 被悄悄忽略，调用方写 `AgentF(st, config=
        {"max_rounds": 3})` 会得到一个 6 轮的计划 —— 而没有任何地方会报错，
        只是"预算比你说的多了一倍"。这类"配置被静默忽略"是最难发现的一类缺陷，
        所以这里既读 cfg，也在返回值里让调用方看得见实际用了什么。
        """
        out = dict(AT.DEFAULT_BUDGET)
        for k in AT._REQUIRED_BUDGET_KEYS:  # noqa: SLF001 - 同一层内部约定，不另抄一份键名
            if k in self.cfg:
                out[k] = int(self.cfg[k])
        return out
    @staticmethod
    def _normalize_subgoal(raw: Mapping[str, Any], index: int) -> dict:
        """把一个子目标规整成 `AttackPlan.subgoals` 要求的形状。

        `sid` / `text` / `owner` 缺失时当场抛（带下标），而不是交给 schema
        报一个"subgoals[i] 缺少 sid" —— 两者信息量差不多，但这里的错误可以
        带上调用方给的原始下标，便于定位。
        """
        if not isinstance(raw, Mapping):
            raise PlanError(f"subgoals[{index}] 必须是对象，收到 {type(raw).__name__}")
        sid = str(raw.get("sid") or "").strip()
        text = str(raw.get("text") or "").strip()
        owner = str(raw.get("owner") or "").strip()
        # ---- 2026-10-16（亲测 F 的 `attack.create_plan` 时改的）：一次把缺的说齐 ----
        # 这里原本是三条顺序抛（`sid` → `text` → `owner`）⇒ 实测要走三轮才凑齐一个子目标的
        # 字段。业主口径："真实智能体也会在这里困惑并浪费 token" ⇒ 只有一条缺时原文案一字不动，
        # 多于一条时补一行整份清单（与 B 的 `register_statement` 同一套写法）。
        _why = {"sid": "", "text": "（子目标必须说清要做什么）",
                "owner": "（owner 是权限面的一部分，不能默认）"}
        _missing = [name for name, value in (("sid", sid), ("text", text), ("owner", owner))
                    if not value]
        if _missing:
            _head = f"subgoals[{index}] 缺少 {_missing[0]}{_why[_missing[0]]}"
            raise PlanError(
                _head
                + (f" **这一个子目标还缺**：{'、'.join(_missing)} —— 一次给齐就不用再来回问。"
                   if len(_missing) > 1 else "")
            )
        # ---- 可检验形式这一格（2026-10-26，死结 3 的第二层） ------------------------
        #
        # 改前这里不认 `testable`：`create_plan` 的声明面写着子目标是 `{sid, text, owner}`，
        # 于是模型照声明写、把"这一步凭什么算做完"塞在别的键上（真机 sylow6 用的是
        # `check`），落库后子目标的 `testable` 是空的。而 `_reason_self` 花钱之前的那道
        # 闸（`attackround.pre_spend_gate`）把"子目标没有可检验形式"判成不许花钱 ⇒
        # 每一轮都落 `dead_end(缺定义)`，模型永远不会被问、也就永远不会交 `proof`。
        # 现在按四种写法认（`testable` 优先，其余是模型真用过的同义键），规整后
        # 落进子目标自己的 `testable` 那一格 —— 判据仍然只有一处（`pre_spend_gate`），
        # 这里只保证它读得到那份判据该读的东西。
        testable = ""
        for key in ("testable", "check", "criterion", "acceptance"):
            candidate = str(raw.get(key) or "").strip()
            if candidate:
                testable = candidate
                break
        # 这几个键只作为别名存在：留着它们会让下游两处读同一个意思却读两个键
        # （"判据读不到"的形态），所以归一之后不再透传。
        drop_keys = {"check", "criterion", "acceptance", "testable"}
        return _subgoal(
            sid,
            text,
            owner,
            status=str(raw.get("status") or "todo"),
            evidence_ids=list(raw.get("evidence_ids") or []),
            experiment_ids=list(raw.get("experiment_ids") or []),
            proof_experiment_ids=list(raw.get("proof_experiment_ids") or []),
            blocked_reason=str(raw.get("blocked_reason") or ""),
            attempts=int(raw.get("attempts") or 0),
            negation_kind=raw.get("negation_kind"),
            # 只透传已经规范化过的那九个字段之外的键。
            # 曾经这里是 `{k: v for k, v in raw.items() if k not in {"sid", "text", "owner"}}`
            # —— 于是调用方给的 `status` / `evidence_ids` / `attempts` 覆盖了上面
            # 那几个规范化参数（`_subgoal` 最后才 update extra）。后果是
            # "调用方给什么状态就是什么状态"，`status="todo"` 的默认值形同虚设，
            # 而且缺 `status` 的子目标会原样带着 `None` 落库。这类"参数被后写覆盖"
            # 是纯粹的静默错误：没有异常、没有告警，只有一条形状不对的子目标。
            extra={
                **{k: v for k, v in raw.items()
                   if k not in {
                       "sid", "text", "owner", "status", "evidence_ids", "experiment_ids",
                       "proof_experiment_ids", "blocked_reason", "attempts", "negation_kind",
                   } and k not in drop_keys},
                # 四种写法归一成同一个键：下游（`pre_spend_gate` / 提示词 / 手稿）只读它。
                **({"testable": testable} if testable else {}),
            },
        )
    def _unwired_partial(self, sg: Mapping[str, Any]) -> list[dict[str, Any]]:
        """`dead_end` 的 `best_partial`（§3.19 第 8 条：部分结果必须进台账，不许只写在散文里）。

        从这条子目标现有的读数里取（证据 id、实验 id、已记下的否定分类、尝试次数），
        逐条带 id —— 于是"这一条子目标已经攒下了什么"在 `history` 里是可复核的，
        而不是"我们试过了"这么一句。
        """
        out: list[dict[str, Any]] = []
        ev = list(sg.get("evidence_ids") or [])
        exps = list(sg.get("experiment_ids") or []) + list(sg.get("proof_experiment_ids") or [])
        if ev:
            out.append({"what": "这条子目标已有的证据行", "ids": [str(x) for x in ev],
                        "why_partial": "证据不足以定论，但它已经落台账"})
        if exps:
            out.append({"what": "这条子目标已经跑过的实验", "ids": [str(x) for x in exps],
                        "why_partial": "实验有读数，但还不能判定子目标"})
        if sg.get("negation_kind") is not None:
            out.append({"what": f"否定分类已定：{sg.get('negation_kind')}", "ids": [],
                        "why_partial": "「没证出来」与「已证否」已经分开了"})
        if not out:
            out.append({"what": f"子目标原文：{str(sg.get('text') or '')[:80]}", "ids": [],
                        "why_partial": "还没有任何证据行 —— 这一条是原文本身，不是进展"})
        return out

    def _deploy(self, sg: Mapping[str, Any], *, plan: Mapping[str, Any]) -> dict:
        """按 `owner` 分派一个动作。只做框架内真实存在的事。

        返回统一的动作描述 ``{action, outcome, detail, evidence, status?,
        experiment_ids?, proof_experiment_ids?, negation_kind?, blocked_reason?,
        count_attempt}``，由 `step` 负责写回子目标与 history。
        """
        owner = str(sg.get("owner") or "")
        sid = str(sg.get("sid") or "")
        text = str(sg.get("text") or "")

        # ---- 形式化那一档先摘出来，再按 owner 派（2026-10-26 的账：实现与裁定冲突）
        #
        # 改前的形态：这里只认 owner。于是 `owner="E"` + `method="formal"` 的子目标一路走到
        # `AgentE.run_experiment`，而 E 已经在第一句以受控理由码 `formal_not_in_e` 拒绝形式化
        # ⇒ 真机上那条子目标必被拒，且读数落成 `experiment_failed`（看上去像"实验跑失败了"，
        # 其实是"这条路根本不在 E 身上"）。更要紧的是另一条：同一条子目标若没给脚本，
        # 改前会让 F 问 E 的缝去"照判据写个脚本" —— 那正是把形式化悄悄降级成数值检查，
        # 而形式化一旦被当验证糊过去，报告上的强度声明就假了。
        #
        # 现在：判据只一处（`_is_formal_subgoal`），命中就落 `_formal_not_in_f_round`
        # （受控码 `formal_edge_missing` + 点名"需要谁派"），绝不退回 E 做数值检查。
        if _is_formal_subgoal(sg):
            return self._formal_not_in_f_round(sg, plan=plan)

        if owner == "E":
            return self._deploy_e(sg, plan=plan)
        if owner == "A":
            return self._deploy_a(sg, plan=plan)
        if owner == "B":
            return self._deploy_b(sg, plan=plan)
        if owner == "F":
            # F 的推理是它的工作方式（业主 2026-10-26 晚：「没有默认开，这个就是F的
            # 工作方式，没有开关的说法」）⇒ 装配层无条件给它缝，这一支在运行形态里
            # 恒走"真推一轮"。`self.llm is None` 只可能出现在负控测试的打桩里 ——
            # 那时必须明确报"缺缝"（`_seam_missing_round`），不许退化成静默的
            # `no_change`：那正是改前真机 10 个计划共有的形态。
            if self.llm is None:
                return self._seam_missing_round(sg, plan=plan)
            return self._reason_self(sg, plan=plan, owner=owner)
        if owner in UNWIRED_OWNERS and self.llm is not None:
            # 插座接上了（`draft/39` §6.31 的 D42）：这一支此前无论有没有模型都落
            # `dead_end(缺工具)` —— 于是真机里 `F.step` 永远回 `no_change`（T2 第 11 趟：
            # "F 的自动推理未接线，攻坚这条路走不通"）。现在：有缝就走推理那一支。
            return self._reason_self(sg, plan=plan, owner=owner)
        if owner in UNWIRED_OWNERS:
            # 不允许把"没做"写成"做了但没结果"。
            #
            # `draft/39` §3.16/§6.14：这一条收尾必须交一件产物 —— 它是
            # `dead_end`（受控理由 + 证据 + `best_partial`），而不是只有一个
            # `outcome="no_change"`（"没有新事实"是步级读数，不是产物）。
            # 产物由 `attackround.dead_end_row` 造（同一套判据，不手搓 dict）：
            # 于是 `attack_plans.history` 里每一轮都能回答"它到底交了什么"。
            #
            # 这一档从 2026-10-26 晚起只覆盖 C/D（`UNWIRED_OWNERS` 的注释）：
            # 它们没有可自动调用的推理入口是结构事实，与任何开关无关。
            from .. import attackround as AR

            partial = self._unwired_partial(sg)
            product = AR.dead_end_row(
                strategy="套用已知定理",
                reason="缺工具",
                evidence=(f"子目标 {sid}（{text}）的 owner={owner} 侧没有可自动调用的推理入口"
                          f"（本框架里 {list(UNWIRED_OWNERS)} 没有推理动作，这是结构事实，"
                          "不是某个开关没打开）；这一轮据此判定走不下去，而不是假装推进"),
                best_partial=partial,
                why_strategy="没有可调用的推理入口时，唯一诚实的产物是 dead_end（换子目标/等人接线）",
            )
            return {
                "action": "no_change",
                "outcome": "no_change",
                "product": product,
                "detail": (
                    f"子目标 {sid}（{text}）需要 {owner} 的推理，而本框架里 {owner} 侧"
                    f"没有可自动调用的推理入口（未接线）⇒ 未推进（这一轮什么都没做，"
                    f"不是'做了但没结果'）；"
                    f"已按 §3.16 落成产物 `dead_end`（reason={product['reason']}，"
                    f"best_partial {len(product['best_partial'])} 条）。"
                    f"要把 owner={owner} 的子目标真正推起来，需要 {owner} 侧先接上可调用的推理入口。"
                    "在此之前 F 只如实记账，绝不用空证据冒充进展"
                ),
                "evidence": [],
                # 标 `blocked` 而不是 `in_progress` 是刻意的：`in_progress` 会被
                # `pick_next_subgoal` 排在最前，于是接下来每一轮都会重新选中它、
                # 每一轮都记一次"未推进"，把 history 灌满。`blocked` 排在最后，
                # 且必须给出 blocked_reason —— 这正是"不许静默卡住"要求的形态。
                "status": "blocked",
                "blocked_reason": f"没有推理入口：本框架里 {owner} 侧没有可自动调用的推理动作",
                # `in_flight` = "这一轮之后没有新事情可做，别再自动重试它"。
                # 它与 `status="blocked"` 是两件事：schema 的 blocked 说的是
                # "卡住了，必须有人来解"（必须留在表里、必须能被人看见），
                # 而 `in_flight` 只是 `step` 的选目标过滤器：没有它，下一轮
                # 又会选中同一个子目标、又记一次"未推进"，history 会被灌满
                # 而同一条事实重复 N 遍。
                "in_flight": True,
                "count_attempt": False,
            }
        raise PlanError(
            f"子目标 {sid} 的 owner={owner!r} 不在 {S.SUBGOAL_OWNERS} 里。"
            "owner 是权限面的一部分，拼错会让子目标派给不存在的人"
        )

    # ---------------------------------------------------------------- 自己推理那一支（D42）

    @staticmethod
    def _next_sid(existing: Sequence[Mapping[str, Any]], taken: Sequence[str] = ()) -> str:
        """下一个可用的子目标号（`s1`、`s2`…）：归约产生的新子目标要用它。

        为什么不让模型自己号：同一批归约里它会给两个 `s1`，而 schema 对重复 sid
        是硬拒（`subgoals 出现重复 sid`）—— 号由框架发，模型只负责说清要证什么。
        """
        used = {str(s.get("sid") or "") for s in existing} | {str(x) for x in taken}
        i = 1
        while f"s{i}" in used:
            i += 1
        return f"s{i}"

    # ---------------------------------------------------------- 提示词里的"已知事实"（P2-3/4）

    #: 证据 id 的落点：前缀 ⇒ `(表, 主键列, 正文列们)`。
    #:
    #: 与 `_CITE_ID_SOURCES` 同一套前缀（那是"这个 id 在不在册"的判据，这一处是
    #: "它说了什么"的渲染）—— 两张表共用同一份前缀词表是因为它们是同一件事的两个
    #: 用途；分开写会漂，漂的后果是"判据说在册的证据，提示词里取不到正文"。
    _EVIDENCE_SOURCES: tuple[tuple[str, str, str, tuple[str, ...]], ...] = (
        ("req", "search_requests", "request_id",
         ("topic", "content_description", "outcome", "result_lit_ids")),
        ("exp", "experiments", "experiment_id",
         ("claim", "result", "evidence_kind", "verdict_reason")),
        ("stmt", "statements", "stmt_id", ("statement_text", "evidence_kind", "status")),
        ("rel", "relations", "relation_id", ("description", "negation_kind")),
        ("lit", "literature", "lit_id", ("title", "abstract", "doi")),
        ("doc", "documents", "doc_id", ("title", "summary")),
        ("conj", "conjectures", "conjecture_id", ("statement", "status")),
        ("plan", "attack_plans", "plan_id", ("problem", "status")),
    )

    #: 没有前缀的证据 id（`_deploy_e` 落的是裸号 `000001`）按这张顺序试。
    _EVIDENCE_BARE_ORDER: tuple[str, ...] = (
        "experiments", "statements", "relations", "literature", "search_requests")

    def _evidence_rows(self) -> tuple[dict[str, dict[str, dict[str, Any]]], list[str]]:
        """把"可能被引到的"那几张表读成 `{表: {主键: 行}}`，并如实记下读不到的表。

        读不到不许折成"没有这条证据"（三态纪律）：读失败的表进第二个返回值，
        提示词里会写明"这几张读不到 ⇒ 那几条证据的正文没取到，不是它们不存在"。
        """
        index: dict[str, dict[str, dict[str, Any]]] = {}
        unreadable: list[str] = []
        columns = {t: c for _, t, c, _ in _AW.evidence_sources(self._EVIDENCE_SOURCES)}
        for table in sorted(columns.keys()
                            | set(_AW.evidence_bare_order(self._EVIDENCE_BARE_ORDER))):
            column = columns.get(table, "")
            if not column:
                continue
            try:
                rows = list(self.store.rows(table))
            except Exception as exc:  # noqa: BLE001 - 读不到要如实记，不许静默当成空
                unreadable.append(f"{table}（{type(exc).__name__}: {exc}）")
                continue
            index[table] = {str(r.get(column) or r.get("id") or "").strip(): dict(r)
                            for r in rows if str(r.get(column) or r.get("id") or "").strip()}
        return index, unreadable

    @staticmethod
    def _evidence_body(table: str, row: Mapping[str, Any],
                       fields: Sequence[str]) -> str:
        """取一行里"说了什么"的那几格（跳过空值），拼成一句可读的摘要。"""
        bits: list[str] = []
        for key in fields:
            value = row.get(key)
            if value in (None, "", [], {}):
                continue
            if isinstance(value, (list, tuple)):
                value = "、".join(str(x) for x in list(value)[:6])
            elif isinstance(value, Mapping):
                value = "；".join(f"{k}={v}" for k, v in list(value.items())[:4])
            bits.append(f"{key}={str(value).strip()}")
        if not bits:
            bits = [f"{table} 里这一行的正文是空的（只有 id）"]
        return "；".join(bits)

    #: "不在册"那一档要说的禁令（两处正文共用一句 —— 从前它们是两条旁注）。
    #:
    #: 真机读数（mp4-6 计划 `000001` 第 1 轮）：模型把 `reports/attack-000000.md §A5`
    #: 当 id 引了。改前这里写的是"（台账里没有这个 id ⇒ 引它算伪造引用，会被拒收）"——
    #: 读起来像一条旁注，而不是"不许这么做"。现在：显式禁令 + 正确做法二选一
    #: （改用列出的真实 id／显式写 `assumption: true`）。字数控制在证据行 200 字上限内
    #: （`_EVIDENCE_ITEM_CHARS`），否则 `_clip` 会把后半句截掉。
    _NOT_ON_LEDGER_NOTE = (
        "**这一条不在册**（台账里没有这个 id）⇒ **禁止**引它：引了算伪造引用（R-03），"
        "这一轮当场拒收。正确做法二选一：改成「本轮可引用的 id」里真的那条，"
        "或把这一步写成 `assumption: true`")

    def _evidence_digest(self, sg: Mapping[str, Any],
                         plan: Mapping[str, Any]) -> tuple[list[str], list[str]]:
        """这条子目标已有的证据 ⇒ `(提示词里的正文行, 本轮可引用的 id)`。
        `draft/44` 的 P2-3：改前提示词里只有 `['000001']` 这样的 id 列表，模型拿不到"那条证据说了什么" ⇒ 每一轮都在同一个盲点上重说同一句话（真
        机 mp3 `000001`的 r1/r3/r4 逐字相同）。这里的判据是：能读出正文的就读出来，读不到的（表读不了 / id 不在册）如实写"读不到 / 不在册"，绝不静
        默丢掉。
        第二个返回值是 R-03 的第二半（2026-10-19，mp4-6 计划 `000001`）：提示词里那句"只许引用下面列出的 id"需要一份现算的清单，而拒收消息里那句
        "本轮的合法 id 有：…"必须是同一份清单 —— 两处各编一份就会漂，漂的后果是模型照着拒收消息改、下一轮又被拒。所以只在这里算一次。
        进清单的只有"真的解析到台账行"的那几个 id：- 带前缀且行在表里 ⇒ 在册，进清单；- 带前缀但这一类不落 `store` 的表（例如 V 的 `v:`）⇒ 这一层判不
        了，仍算可引（三态：判不了 ≠ 假引用）；- 裸号且在某张表里解析到 ⇒ 在册，进清单；- "不在册" ⇒ 不进清单（它本来就是被禁的那一档）；- 子目标号（`s1` 这种）
        ⇒ 不进清单（它不是台账 id，引它也过不了存在性判据）。
        """
        raw_ids: list[str] = []
        for key in ("evidence_ids", "experiment_ids", "proof_experiment_ids"):
            raw_ids += [str(x) for x in (sg.get(key) or [])]
        ids = [x for x in dict.fromkeys(x for x in raw_ids if x.strip())]
        subgoals = {str(s.get("sid") or ""): s for s in (plan.get("subgoals") or [])}
        index, unreadable = self._evidence_rows()
        #: 前缀 ⇒ 那一条来源声明：逐 id 现扫 `_EVIDENCE_SOURCES` 与现建前缀集合都可以省掉。
        sources = {s[0]: s for s in _AW.evidence_sources(self._EVIDENCE_SOURCES)}
        out: list[str] = []
        citable: list[str] = []
        left = _EVIDENCE_BLOCK_CHARS
        skipped = 0
        for raw in ids:
            head, _, tail = raw.partition(":")
            prefix, key = (head.strip(), tail.strip()) if tail else ("", raw.strip())
            body = ""
            label = ""
            source = sources.get(prefix)
            if prefix and source is not None:
                _, table, _column, fields = source
                row = (index.get(table) or {}).get(key.split("#", 1)[0].strip())
                label = f"{table}"
                if row is not None:
                    body = self._evidence_body(table, row, fields)
                    citable.append(raw)
                else:
                    body = self._NOT_ON_LEDGER_NOTE
            elif prefix and prefix not in sources:
                label = f"{prefix}:（这一类不落表）"
                body = "（这一类证据不在 `store` 的表里，只有 id —— 它算可引，本层判不了它）"
                # `_foreign_cites` 明确跳过这一类（`_CITE_PREFIXES_NOT_VERIFIABLE`）⇒ 可引。
                citable.append(raw)
            elif key in subgoals:
                sg_row = subgoals[key]
                label = "子目标"
                body = (f"text={sg_row.get('text')}；owner={sg_row.get('owner')}；"
                        f"status={sg_row.get('status')}；testable={sg_row.get('testable') or '（无）'}")
            else:
                for table in _AW.evidence_bare_order(self._EVIDENCE_BARE_ORDER):
                    row = (index.get(table) or {}).get(key.split("#", 1)[0].strip())
                    if row is not None:
                        _, _, _column, fields = next(s for s in _AW.evidence_sources(
                                                     self._EVIDENCE_SOURCES)
                                                     if s[1] == table)
                        label = table
                        body = self._evidence_body(table, row, fields)
                        citable.append(raw)
                        break
                else:
                    label = "不在册"
                    body = self._NOT_ON_LEDGER_NOTE
            line = _clip(f"{raw}（{label}）：{body}", _EVIDENCE_ITEM_CHARS)
            if len(line) > left:
                skipped += 1
                continue
            left -= len(line)
            out.append(line)
        if unreadable:
            out.append("（这几张表这一次读不到，所以它们的正文没取到 —— 那是「读不到」，"
                       "不是「没有这条证据」：" + "；".join(unreadable) + "）")
        if skipped:
            out.append(f"（另有 {skipped} 条证据没列出来：这一块的字数上限是 "
                       f"{_EVIDENCE_BLOCK_CHARS} 字 —— 它们**在册**，只是没进这一轮的提示词）")
        return out, citable

    def _history_digest(self, plan: Mapping[str, Any],
                        tried: Sequence[str] = ()) -> tuple[list[str], str]:
        """前几轮发生过什么 ⇒ `(提示词里的行, 换招提示)`。

        `draft/44` 的 P2-4：改前 history 一个字都不回灌，模型看不见自己上一轮交了
        什么、用了哪一招 ⇒ 同一招连续用三遍、产出逐字重复（mp3 `000001` 的 r1/r3/r4）。
        这里把最近 `_HISTORY_ROUNDS` 轮的 `outcome / 产物 / 招 / 结论摘要 / 产物要点`
        摆出来；同一招连续出现时另外给一句"换个招"（要求的形态是显式，不是暗示）。

        `tried` 是子目标上累计的"已试过的招"（`step` 写回的那一格）：它比最近三轮更全，
        所以"还没试过的那几招"按它算 —— 只按最近三轮算会把早先试过的招又推荐一遍。
        """
        from .. import attackround as AR

        hist = [dict(h) for h in (plan.get("history") or []) if isinstance(h, Mapping)]
        recent = hist[-_HISTORY_ROUNDS:]
        tried_set = set(str(x) for x in tried) | {
            str(h.get("strategy") or "") for h in hist if str(h.get("strategy") or "").strip()}
        lines: list[str] = []
        strategies: list[str] = []
        for h in recent:
            head = (f"第 {int(h.get('round') or 0)} 轮 · 子目标 {h.get('sid')} · "
                    f"action={h.get('action')} · outcome={h.get('outcome')}")
            if str(h.get("product") or "").strip():
                head += f" · 产物={h.get('product')}"
            if str(h.get("strategy") or "").strip():
                head += f" · 招={h.get('strategy')}"
                strategies.append(str(h["strategy"]))
            lines.append(head + f"；结论摘要：{_clip(str(h.get('detail') or ''), _HISTORY_DETAIL_CHARS)}")
            product = dict(h["product_detail"]) if isinstance(h.get("product_detail"), Mapping) else {}
            if product:
                if product.get("new_subgoals"):
                    goals = [str(g.get("goal") or "") for g in product["new_subgoals"]
                             if isinstance(g, Mapping)]
                    lines.append("  · 这一轮归约出的子目标：" + _clip("／".join(goals),
                                                               _HISTORY_DETAIL_CHARS))
                steps = [s for s in (product.get("steps") or []) if isinstance(s, Mapping)]
                if steps:
                    cites = [str(c) for s in steps for c in (s.get("cites") or [])]
                    lines.append(f"  · 这一轮的论证 {len(steps)} 步，引到 {cites[:6] or ['（无）']}；"
                                 "首步：" + _clip(str(steps[0].get("text") or ""), 120))
                # 读数回灌（业主 2026-11-05）：`attackround.parse_round` 把"推导步被声明成前提"
                # 之类的读数写进 `problems`（照旧收下这一轮，不改判据强度）—— 但改前这一格
                # 只念 `steps` / `cites`，`problems` 只进台账 ⇒ F 下一轮读不到自己上一轮被读出
                # 的那条问题（「教 + 读数但不拦」里最弱的一环：读数没有任何读者）。
                # 逐条原文回灌，不加摘要、不合并（problem 自带"第 N 步"，合并就丢了步号）；
                # 没有 problems 的轮次一行都不加 —— 空就是空，补一句"没有发现问题"会让
                # "这一轮没报"与"这一轮报了但被吞了"再次同形（三态纪律）。
                for raw_problem in (product.get("problems") or []):
                    problem = str(raw_problem or "").strip()
                    if problem:
                        lines.append("  · 这一轮的问题读数（不拒收）：" + problem)
                if product.get("script_spec"):
                    lines.append("  · 这一轮派给 E 的判据：" + _clip(str(product["script_spec"]), 160))
            if h.get("best_partial"):
                what = [str(x.get("what") or "") for x in (h.get("best_partial") or [])
                        if isinstance(x, Mapping)]
                lines.append("  · best_partial：" + _clip("／".join(what), _HISTORY_DETAIL_CHARS))
            if str(h.get("dead_end_reason") or "").strip():
                lines.append(f"  · 这一轮被判死路的受控理由：{h.get('dead_end_reason')}")
            # 秘书打回重写那一档：逐条给 F 看（哪一行 / 写的是哪个号 / 怎么改）。
            # 只把 detail 摘要回灌是不够的 —— 摘要会截断，而"怎么改"正是下一轮要照着做的。
            for f in (h.get("deps_refused_findings") or [])[:_HISTORY_FINDINGS]:
                if not isinstance(f, Mapping):
                    continue
                lines.append(
                    f"  · 秘书打回（第 {f.get('line')} 行）：{_clip(str(f.get('got') or ''), 60)}"
                    f" → {_clip(str(f.get('expected') or '（无法确定）'), 60)}；"
                    f"理由 {_clip(str(f.get('why') or ''), 100)}；"
                    f"怎么改 {_clip(str(f.get('how_to_fix') or ''), 140)}")
            for w in (h.get("deps_washing") or [])[:_HISTORY_FINDINGS]:
                if not isinstance(w, Mapping):
                    continue
                lines.append(
                    f"  · 秘书已洗（第 {w.get('line')} 行）：{w.get('from')} → {w.get('to')}"
                    f"；{_clip(str(w.get('why') or ''), 100)}")

        switch = ""
        if strategies:
            last = strategies[-1]
            run = 0
            for name in reversed(strategies):
                if name == last:
                    run += 1
                else:
                    break
            fresh = [s for s in AR.STRATEGIES if s not in tried_set]
            if run >= 2:
                switch = (f"⚠️ 同一招「{last}」已经**连续 {run} 轮**了 ⇒ 这一轮**换一招**："
                          f"还没试过的有 {fresh or '（九招都用过了：那就换子目标或交 dead_end）'}。"
                          "把同一招做得更用力不是换路（`draft/44` P2-4 要的正是这一句显式的话）。")
            elif len(strategies) != len(set(strategies)):
                dup = sorted({s for s in strategies if strategies.count(s) > 1})
                switch = (f"「{'、'.join(dup)}」在这几轮里用过不止一次 ⇒ 这一轮优先换一招："
                          f"还没试过的有 {fresh or '（九招都用过了）'}。")
        return lines, switch

    def _reason_self(self, sg: Mapping[str, Any], *, plan: Mapping[str, Any],
                     owner: str) -> dict:
        """owner 属于"要自己推理"的那一类、而模型缝已接线 ⇒ 真的推一轮。
        `draft/39` §6.31 的 D42 修的就是这一支：此前 `self.llm` 有没有接线，返回值都一样（`dead_end(缺工具)`）—— 插座插着，线没接。
        真机读数（T2 第 11 趟`p6m`）：`F.step` 回 `no_change`，M 据此写下"F 的自动推理未接线，攻坚这条路走不通"。
        三轮"先花钱之前的确定性闸门"都在这一支里落地：`pre_spend_gate`（I9）与`budget_decision`（I16）在发模型调用之前判；产物一律走 
        `attackround`的受控四档（`reduction`/`proof`/`counterexample_request`/`dead_end`），不成形就如实落 
        `no_change` 并把原话带回给调用方。
        预算读数（P-09）走一个显式注入点（见 :meth:`budget_of_round`）：读得到就用它（`left_usd` 进 I9、`spent_usd` 进 I16），
        读不到就如实标 `unknown` 并不据此否决 —— 每一条返回路径都带`checks={"budget_known", "budget_reading"}`（键名固定，
        供调用方与台账读）。
        """
        import json as _json

        from .. import attackround as AR
        from .. import judge as J

        goal = str(sg.get("text") or "")
        testable = str(sg.get("testable") or "")
        tried = [str(x) for x in (sg.get("tried_strategies") or [])]
        # ---- 预算读数（P-09）：有注入就用注入的，没有就如实标 `unknown` 且不据此否决。
        reading = self.budget_of_round()
        known = reading["status"] == "known"
        checks = {"budget_known": known, "budget_reading": reading}
        # 读数读不到时，框架自己写的那句 `why_strategy` 要把口径写出来（模型自己写
        # `why_strategy` 的那几条路不动它的字 —— 那句话是它的裁量留痕）。
        unreadable = "" if known else f"；{AR.BUDGET_UNREADABLE_NOTE}（这一轮不据此否决）"
        gate = AR.pre_spend_gate(goal=goal, testable=testable, tried_strategies=tried,
                                 budget_left_usd=(reading["left_usd"] if known else None))
        if not gate["spend"]:
            return self._with_checks(self._self_dead_end(
                sg, owner=owner,
                reason="缺定义" if not testable.strip() else "方法不适用",
                evidence="花钱之前的闸门没过：" + "；".join(gate["reasons"]),
                why_strategy=("I9：闸门说不许花钱时，这一轮的产物只能是 `dead_end`（说清缺什么）"
                              + unreadable),
                blocked_reason="；".join(gate["reasons"]),
            ), checks)
        # I16 的 `spent_usd`：注入的读数里有就用它（一处口径），否则照旧取 config 的
        # 那一份 —— 默认路径与加注入点之前逐字同形。
        spent_usd = (reading["spent_usd"] if known and reading["spent_usd"] is not None
                     else float(self.cfg.get("spent_usd", 0.0)))
        decision = AR.budget_decision(cost_usd=float(self.cfg.get("round_cost_usd", 0.02)),
                                      cap_usd=self.cfg.get("round_cost_cap_usd"),
                                      spent_usd=spent_usd)
        if decision["status"] == "too_large":
            return self._with_checks(self._self_dead_end(
                sg, owner=owner, reason="超出本轮预算", evidence=str(decision["note"]),
                why_strategy="I16：超上限的一轮要显式阻塞，不许静默截断" + unreadable,
                blocked_reason=str(decision["note"]),
            ), checks)

        # ---- P2（`draft/44`）：把"已知的事实"摆进提示词
        #
        # 证据正文（不是只有 id）与前几轮发生过什么（不是从头开始）。
        # 改前这两样都不进提示词 ⇒ 模型每一轮都在同一个盲点上重说同一句话
        # （真机 mp3 `000001`：r1/r3/r4 逐字相同，因为它在提示词里看不到 r1/r3）。
        evidence_lines, citable_ids = self._evidence_digest(sg, plan)
        # ---- 业主 2026-10-24（「依赖由 F 写。它写证明时允许读 B 侧已收录的定理，可引用」）：
        # 台账里在册的命题要摆进提示词，而且它们必须同时进"本轮可引用的 id"那一份清单 ——
        # 两处各编一份就会漂，漂的后果是提示词让人引、拒收消息说不在册（R-03 那一族）。
        statement_lines, statement_ids, statement_note = self.citable_statements()
        citable_ids = list(dict.fromkeys([*citable_ids, *statement_ids]))
        history_lines, switch_note = self._history_digest(plan, tried=tried)
        if switch_note:
            history_lines = [*history_lines, switch_note]
        # ---- P3-5（`draft/44`）：不成形就带着原因重问，问到 `max_persist_attempts` 为止
        #
        # 改前 `max_persist_attempts` 在 F 侧零消费者：`RoundError` 一次就把子目标标成
        # `blocked` + `in_flight=True`，而 `step` 的选目标过滤会摘掉 `in_flight` 的子目标
        # ⇒ 一次不成形的回答 = 这条路永久封存（下轮永不再选，`step.py:383-389`）。
        # 预算里明明写着"同一个子目标最多尝试几次"，那个数却没人读。
        #
        # 现在：不成形 ⇒ 把 `exc` 的原话带回提示词重问（同一轮里，不额外占预算轮次），
        # 问到上限才 `blocked`；而且 `blocked` 时不再 `in_flight=True` ——
        # "卡住了"与"不许再碰"是两件事（`in_flight` 的语义是"这一轮之后没有新事情可做"，
        # 而"模型这次没说成形"恰恰是下一次可以再问的）。
        persist = max(1, int(dict(plan.get("budget") or {}).get("max_persist_attempts") or 1))
        retry_note = ""
        last_error: Any = None
        product: dict[str, Any] = {}
        for _attempt in range(1, persist + 1):
            prompt = _attack_prompt(plan=plan, sg=sg, owner=owner, tried=tried,
                                    evidence=evidence_lines, history=history_lines,
                                    retry_note=retry_note, citable_ids=citable_ids,
                                    statements=statement_lines,
                                    statements_note=statement_note)
            data, problem = J.judge_json(self.llm, prompt, point="F.step")
            if problem or not data:
                # 缝没答上来不是"这一轮想错了"：重问一次还是同一句话（同一台网关），
                # 所以不重试 —— 如实记 `judge_*`，别把"没查成"折成"这条路死了"。
                return self._with_checks({
                    "action": "no_change",
                    "outcome": "no_change",
                    "detail": (f"子目标 {sg.get('sid')}（owner={owner}）的推理缝没查成："
                               f"{J.reason_of(problem, point='F.step')} ⇒ **未推进**"
                               "（不是'做了但没结果'，也不是'这条路死了'）"),
                    "evidence": [],
                    "status": "blocked",
                    "blocked_reason": J.reason_of(problem, point="F.step"),
                    "in_flight": True,
                    "count_attempt": False,
                }, checks)
            try:
                product = AR.parse_round(_json.dumps(data, ensure_ascii=False))
                # 自评那一格（业主 2026-11-02）：`parse_round` 只认受控四档，会把这一格
                # 丢掉 —— 所以在这里从模型原样交回的 JSON 里取出、挂回产物。
                # 它缺席时 `agent_f/delivery.py` 会如实标 `source="derived"`（不冒充自评）；
                # 写成受控档位之外的词时那一格读成 `unreadable`（逐条列出哪一格错）。
                if isinstance(data, Mapping) and data.get("self_assessment") is not None:
                    product["self_assessment"] = data.get("self_assessment")
                # 命题种类标签（可选；业主 2026-11-07：玩具例子 `kind=example` 只是
                # 给人看的标签）。与自评同一手法：`parse_round` 只认受控四档、会把它
                # 丢掉 ⇒ 在这里从模型原样交回的 JSON 里取出；`product_kind` 负责只认
                # `PROPOSITION_KINDS`，认不出就当没声明（不猜）。它只在 `proof` 那一支
                # 有落点（`_proof_outlet` 写进手稿头的 `- 命题类型：`）。
                _declared_kind = product_kind(data)
                if _declared_kind:
                    product["kind"] = _declared_kind
                break
            except AR.RoundError as exc:
                # 不成形 ≠ 没做：模型确实说了话，只是没按受控形状说 —— 把它的原话
                # 带回去重问（下一圈的提示词里带 `retry_note`）。
                #
                # 2026-10-19（mp4-6 真机：重问 3 次仍交 `{"outcome": "no_change"}`）：
                # 改前这里只放 `str(exc)`（一句判据原话）。模型看得见"不成形"这三个字，
                # 却看不见自己写了什么、也没人复述四档 ⇒ 它下一轮照原样再写一遍。
                # 现在 `retry_note` 由 `attackround.retry_note` 造：复述四档 +
                # 逐字引用上一次的原文 + "把 `<上一个非法取值>` 换成上述四个之一"。
                # `illegal` 是解析现场记下的那个值（`RoundError.illegal`），不是回头猜的。
                last_error = exc
                retry_note = AR.retry_note(str(_json.dumps(data, ensure_ascii=False)),
                                           str(exc), illegal=getattr(exc, "illegal", ""))
                product = {}
        if not product:
            # 重试用尽：如实 blocked，且不留 in_flight（下一次还有人可以再问它）。
            return self._with_checks({
                "action": "no_change",
                "outcome": "no_change",
                "detail": (f"子目标 {sg.get('sid')} 的这一轮不成形（{last_error}）⇒ **未推进**；"
                           f"已按预算里的 `max_persist_attempts={persist}` 带着原因重问了 "
                           f"{persist} 次，四种产物与九招工具箱的受控值写在提示词里 —— "
                           "**这一条没有被永久封存**（下一次仍会重试它），但重问次数已到上限"),
                "evidence": [],
                "status": "blocked",
                "blocked_reason": f"这一轮不成形（已重问 {persist} 次）：{last_error}",
                "in_flight": False,
                "count_attempt": False,
            }, checks)
        # ---- R-03（`draft/44`）：伪造引用当场拒收。
        #
        # 真机读数（`p8f` 计划 0002）：`proof` 的一步 `cites` 写着 `lit:Frey1986/…`，而那个
        # 工作区的 literature id 是 `0000-0007` —— 一个不存在的 id，那一轮照样记 `progress`。
        # `attackround._clean_step` 只能要求"cites 非空"（那一层是纯判定层、拿不到 store），
        # 存在性只有拿到台账的这一层判得了。拒收与"不成形"同一档（`count_attempt=False`）：
        # 产物不合格 ⇒ 不记成"对这条子目标的一次尝试"。
        #
        # 2026-10-19（mp4-6 计划 `000001` 第 1 轮：引了 `reports/attack-000000.md §A5`）：
        # 拒收的话已经很好（点名是哪个 id、点明 R-03、给两条出口），但缺一条可动作的
        # 信息 —— "那到底能引哪些"。只说"不许"的拒信在下一轮只会被同样地猜一遍，
        # 所以这里把本轮提示词里那份合法 id 清单（`citable_ids`，与提示词同源、
        # 不是现编的）连同四档一起念出来。
        foreign = self._foreign_cites(product)
        if foreign:
            legal_note = ("本轮的合法 id 有："
                          + AR.citable_ids_line(citable_ids))
            return self._with_checks({
                "action": "no_change",
                "outcome": "no_change",
                "detail": (f"子目标 {sg.get('sid')} 的这一轮**拒收**：它引了台账里不存在的 id "
                           f"{foreign[:4]} ⇒ 未推进。伪造引用是不可逆损失（R-03）："
                           f"{legal_note}—— 要么把 id 改成这些里真的那条，要么显式把它声明成前提"
                           "（`assumption: true`）。拒收的是**引用**，不是产物形态："
                           f"四种产物仍是 {AR.PRODUCT_MENU}，按其中一档重交即可"),
                "evidence": [],
                "status": "blocked",
                "blocked_reason": (f"引用了不存在的 id：{foreign[:4]}；{legal_note}"),
                "in_flight": True,
                "count_attempt": False,
            }, checks)
        return self._with_checks(self._apply_round(product, sg, plan=plan, owner=owner), checks)

    #: `cites`/`best_partial[].ids` 里的 id 分别住在哪张台账里（`(表, 主键列, 允许的前缀)`）。
    #:
    #: 这一层只判"这个 id 在不在台账里"（R-03 的现场：`lit:Frey1986/…` vs `0000-0007`）；
    #: "前缀与表的严格对应"不在本层 —— 今天没有那一层，别在这里假装有
    #: （`lit:` 指到一条实验 id 这种错配，本判据看不见）。
    _CITE_ID_SOURCES: tuple[tuple[str, str, str], ...] = (
        ("literature", "lit_id", "lit"),
        ("statements", "stmt_id", "stmt"),
        ("experiments", "experiment_id", "exp"),
        ("relations", "rel_id", "rel"),
        ("documents", "doc_id", "doc"),
        ("conjectures", "conjecture_id", "conj"),
        ("attack_plans", "plan_id", "plan"),
        ("search_requests", "request_id", "req"),
    )

    #: 有前缀、但不在 `schema.TABLES` 里的引用（本判据查不了，如实不判）。
    #:
    #: `v:` —— V 的 `verifications/` 是文件账本（`verifications/*.jsonl`），不是一张表
    #: ⇒ 拿 `store.rows` 去读会抛 `StoreError`。这里刻意跳过而不拒收：
    #: "这一层查不了"与"这个 id 是假的"是两件事（三态纪律），不许把前者折成后者。
    _CITE_PREFIXES_NOT_VERIFIABLE: frozenset[str] = frozenset({"v"})

    def _foreign_cite_hits(self, product: Mapping[str, Any]) -> list[dict[str, Any]]:
        """产物里引到台账之外的 id ⇒ 逐条 `{step, id}`（空列表 = 都真的存在）。

        判据与 :meth:`_foreign_cites` 是同一处（后者由它派生），多出来的只是步号：
        F 把写好的证明交进来时没有"带原因重问"那一层，拒信必须点名"第几步不容"，
        否则交的人只能把整份稿从头猜到尾。

        读台账失败不吞（"没查成"不许折成"都合法" —— 那正是伪造引用的绿色通道）。
        `#` 之后的部分（页码/锚点）按同一个 id 算（与 `closing` 的 `lit:0003#p.4` 同口径）。
        `best_partial[].ids` 没有步号，按 `step=0` 记（它不属于任何一步）。
        """
        pairs: list[tuple[int, str]] = []
        for i, step in enumerate(product.get("steps") or [], 1):
            if not isinstance(step, Mapping):
                continue
            n = int(step.get("n") or i)
            pairs += [(n, str(x)) for x in (step.get("cites") or [])]
        for item in (product.get("best_partial") or []):
            if not isinstance(item, Mapping):
                continue
            pairs += [(0, str(x)) for x in (item.get("ids") or [])]
        pairs = [(n, c) for n, c in pairs
                 if c.split(":", 1)[0].strip() not in self._CITE_PREFIXES_NOT_VERIFIABLE]
        if not pairs:
            return []
        known: set[str] = set()
        for table, column, prefix in _AW.cite_sources(self._CITE_ID_SOURCES):
            for row in self.store.rows(table):
                rid = str(row.get(column) or row.get("id") or "").strip()
                if rid:
                    known.add(rid)
                    known.add(f"{prefix}:{rid}")
        hits: list[dict[str, Any]] = []
        seen: set[tuple[int, str]] = set()
        for n, c in pairs:
            if c.split("#", 1)[0].strip() in known:
                continue
            key = (n, c)
            if key in seen:
                continue
            seen.add(key)
            hits.append({"step": n, "id": c})
        return hits

    def _foreign_cites(self, product: Mapping[str, Any]) -> list[str]:
        """这一轮的产物引到的 id 里有哪几个台账里根本没有（空列表 = 都真的存在）。

        判据只有一处（:meth:`_foreign_cite_hits`）—— 这里只把逐条命中收成去重的 id 表，
        于是"老路"（框架自己那一轮）的拒信与"F 交进来的那一份"的拒信同源。
        """
        return sorted({str(h["id"]) for h in self._foreign_cite_hits(product)})

    #: F 交进来的那一份被拒时，`history[*].refusal.kind` 的那一个受控码。
    #:
    #: 为什么与"模型那一轮不成形"分开：那一档会带着原因重问（同一轮里换一次说法），
    #: 而交进来的这一份没有重问 —— 它要的是一条能让人按步号改的拒信。两者混成一个码，
    #: 读台账的人就分不出"模型没按形状说"与"人交的稿没过闸"。
    HANDED_PRODUCT_REFUSED = "handed_product_refused"

    def _handed_product_round(self, handed: Any, sg: Mapping[str, Any], *,
                              plan: Mapping[str, Any], owner: str) -> dict:
        """用 F 交进来的那一份跑既有的产物校验，过了就交给 `_apply_round` 落稿。

        三条次序是刻意的：

        ① 形状与逐步判据（`parse_handed_product`）—— 不过 ⇒ 受控拒，逐条点名；
        ② 引用存在性（`_foreign_cite_hits`）—— R-03 的那道闸，不过 ⇒ 受控拒，
           逐条点名"第几步引了哪个不在册的 id"，并给出本轮合法 id 清单；
        ③ 过了才 `_apply_round`（写稿 → 秘书洗依赖面 → 登记 → 回读 V 签）。

        受控拒的两支都不写盘：`_apply_round` 一步都没进，`manuscripts/F/f-proof-*` 不出现，
        `statements` / `attack_plans` 的 history 只留这一轮的拒绝读数（`refusal`）。
        """
        from .. import attackround as AR

        sid = str(sg.get("sid") or "")
        got = parse_handed_product(handed)
        label = str(got.get("label") or "")
        if not got.get("ok"):
            problems = [str(x) for x in (got.get("problems") or [])]
            refused_kind = str(got.get("refused") or self.HANDED_PRODUCT_REFUSED)
            if refused_kind == PROPOSITION_MISSING:
                # 2026-11-13（业主裁定 B）：缺命题是"没给够一格"，不是"形状写错了"——
                # 拒信点名要给哪一格，而不是让他从头猜。
                next_step = ("给 `product.proposition`（那条定理的完整陈述：前提 → 结论）——"
                             " 子目标正文不是命题；改法说明写进 `steps` 或 `label`，"
                             "再把同一份 `product` 交一次")
                detail = (
                    f"子目标 {sid} 的这一轮**拒收**：你用 `attack.step(product=…)` 交进来的"
                    "这一份没有 `proposition`（proof 档必填）——\n"
                    + "\n".join(f"- {p}" for p in problems)
                    + f"\n下一步：{next_step}。这一轮**没有落稿、没有登记**，"
                    "也没有花推理的那一笔")
            else:
                next_step = ("按上面逐条改那几步 / 那几格，再把同一份 `product` "
                             "交一次（`attack.step(plan_id=…, product=…)`）")
                detail = (
                    f"子目标 {sid} 的这一轮**拒收**：你用 `attack.step(product=…)` 交进来的"
                    "这一份没通过**既有的产物校验**（一条闸都没有放宽）。逐条如下：\n"
                    + "\n".join(f"- {p}" for p in problems)
                    + "\n改这几处，再把同一份交一次（这一轮**没有落稿、没有登记**，"
                    "也没有花推理的那一笔）")
            return {
                "action": "no_change",
                "outcome": "no_change",
                "detail": detail,
                "evidence": [],
                "status": "blocked",
                "blocked_reason": (f"交进来的产物没过既有校验（{len(problems)} 条）："
                                   + "；".join(problems)),
                # 不是"这一轮之后没有新事情可做"：同一份改完就能再交 ⇒ 不封存它。
                "in_flight": False,
                "count_attempt": False,
                "refusal": {
                    "kind": refused_kind,
                    "problems": problems,
                    "next_step": next_step,
                    "label": label,
                },
            }

        product = dict(got.get("product") or {})
        # ---- 2026-12-02（业主裁定）：出手前的「已签就不要再送」预检 --------------
        #
        # 位置刻意在引用存在性（R-03）与 `_apply_round` 之前：这一格是"这一份还要
        # 不要送"的判断，与"这一份引的 id 对不对"是两件事；先问前者能省掉后面所有
        # 工作（含命题形态闸那一次秘书调用）。
        #
        # 判据只在 `signedprecheck.precheck` 一处（它自己调
        # `manuscriptsubmission.sign_state_of` 的三态）。这里只负责：
        #   ① 这一轮会不会落成一份稿（proof 档 + 已有稿号）；
        #   ② 这一轮要交的正文 sha 由 `proof_body_text` 现算（与写盘同一段字节）；
        #   ③ 受控拒 `already_signed` 的拒信与读数。
        signed_pre = None
        if str(product.get("product") or "") == "proof":
            _mid_pre = self._known_manuscript_id(plan=plan, sid=sid, product=product)
            if _mid_pre:
                from .. import proofregistry as _PR_PRE

                _root_pre = (self.cfg.get("workspace_root")
                             or getattr(self.store, "root", "") or ".")
                _body_pre = _PR_PRE.proof_sha(proof_body_text(product))
                signed_pre = _SP.precheck(
                    store=self.store, root=_root_pre, manuscript_id=_mid_pre,
                    manuscript_path=self.manuscript_path(_mid_pre),
                    body_sha=_body_pre)
                if signed_pre.get("verdict") == "refuse":
                    return self._already_signed_round(
                        pre=signed_pre, sid=sid, label=label)
        hits = self._foreign_cite_hits(product)
        if hits:
            # 合法 id 清单与提示词同源（`_evidence_digest` + `citable_statements`），
            # 不在这一支另编一份 —— 两份清单漂开，改的人照着改还会被拒。
            _evidence_lines, citable_ids = self._evidence_digest(sg, plan)
            _statement_lines, statement_ids, _note = self.citable_statements()
            citable_ids = list(dict.fromkeys([*citable_ids, *statement_ids]))
            legal_note = "本轮的合法 id 有：" + AR.citable_ids_line(citable_ids)
            lines = [
                (f"第 {h['step']} 步引了 `{h['id']}` —— 台账里没有这个 id"
                 if int(h.get("step") or 0) > 0
                 else f"`best_partial` 引了 `{h['id']}` —— 台账里没有这个 id")
                for h in hits
            ]
            detail = (
                f"子目标 {sid} 的这一轮**拒收**：你用 `attack.step(product=…)` 交进来的"
                "这一份引了台账里不存在的 id（R-03：伪造引用是不可逆损失）。逐条点名：\n"
                + "\n".join(f"- {line}" for line in lines)
                + f"\n{legal_note} —— 要么把 id 改成这些里真的那条，要么显式把这一步"
                "声明成前提（`assumption: true`）。这一轮**没有落稿、没有登记**")
            return {
                "action": "no_change",
                "outcome": "no_change",
                "detail": detail,
                "evidence": [],
                "status": "blocked",
                "blocked_reason": (f"引用了不存在的 id（逐条）："
                                   + "；".join(f"{h['step'] or '—'}:{h['id']}" for h in hits)
                                   + f"；{legal_note}"),
                "in_flight": False,
                "count_attempt": False,
                "refusal": {
                    "kind": self.HANDED_PRODUCT_REFUSED,
                    "problems": [f"第 {h['step']} 步引了不在册的 {h['id']}" for h in hits],
                    "next_step": ("把不在册的那几个 id 改成合法清单里真的那条，"
                                  "或把那一步写成 `assumption: true`，再交一次"),
                    "label": label,
                },
            }

        out = self._apply_round(product, sg, plan=plan, owner=owner)
        # 「没查成」也要进读数（业主 2026-12-02）：unknown 不拒，但必须留下
        # `checked=False` + `state=unknown`，免得"预检没跑"与"预检说没签"同形。
        if signed_pre is not None:
            out["signed_precheck"] = dict(signed_pre)
        note = ("这一轮用的是你通过 `attack.step(product=…)` 交进来的那一份"
                + (f"（label={label}）" if label else ""))
        out["detail"] = (str(out.get("detail") or "").rstrip()
                         + ("" if str(out.get("detail") or "").endswith("。") else "。")
                         + note)
        return out

    def _already_signed_round(self, *, pre: Mapping[str, Any], sid: str,
                              label: str) -> dict:
        """已签 + 正文 sha 未变 ⇒ 这一轮受控拒（`already_signed`）。

        拒信必须能让人按图索骥：签 id / 签于何时 / 这一份无须再送审。三样都来自
        `signedprecheck.precheck` 的读数（它从 `manuscriptsubmission.submission_reading`
        的签状态与签文件里现读，不在这里另拼一份身份）。
        """
        from . import signedprecheck as _SP_REFUSE

        sign_id = str(pre.get("sign_id") or "（签文件）")
        sign_at = str(pre.get("sign_at") or "（未记录）")
        signed_sha = str(pre.get("signed_sha") or "")
        rel = str(pre.get("manuscript_path") or "")
        mid = str(pre.get("manuscript_id") or "")
        next_step = ("换下一个子目标；要改这一份稿就先 `B.open_polish_copy("
                     "statement_id=…)` 开一份新的优化副本，不要在已签稿上重交")
        detail = (
            f"子目标 {sid} 的这一轮**拒收**：这一份正文已经拿签（已有的 V 签）——\n"
            f"- 签 id：{sign_id}\n"
            f"- 签于：{sign_at}\n"
            f"- 正文 sha：{signed_sha or '（没读到）'}\n"
            f"- 手稿：{rel or '（没读到）'}\n"
            "同一份正文**无须再送审**（再送只会拿到同一条结论、多花一笔）；"
            "这一轮**没有落稿、没有登记、没有送审**。\n"
            f"下一步：{next_step}。"
        )
        problem = (f"这一份正文已签（签 id {sign_id}，签于 {sign_at}）⇒ "
                   "同一份正文无须再送审")
        return {
            "action": "no_change",
            "outcome": "no_change",
            "detail": detail,
            "evidence": [],
            "status": "blocked",
            "blocked_reason": problem,
            # 不是"这一轮之后没有新事情可做"：换一个子目标 / 开副本就能接着做。
            "in_flight": False,
            "count_attempt": False,
            "refusal": {
                "kind": _SP_REFUSE.ALREADY_SIGNED,
                "problems": [problem],
                "next_step": next_step,
                "label": label,
                "manuscript_id": mid,
                "manuscript_path": rel,
                "sign_id": sign_id,
                "sign_at": sign_at,
            },
            "manuscript_id": mid,
            "manuscript_path": rel,
            "signed_precheck": dict(pre),
        }

    def _self_dead_end(self, sg: Mapping[str, Any], *, owner: str, reason: str,
                       evidence: str, why_strategy: str, blocked_reason: str) -> dict:
        """把"这一轮走不下去"落成受控的 `dead_end` 产物（四档之一），而不是空手而归。"""
        from .. import attackround as AR

        product = AR.dead_end_row(
            strategy="套用已知定理", reason=reason, evidence=evidence,
            best_partial=self._unwired_partial(sg), why_strategy=why_strategy,
        )
        return {
            "action": "dead_end",
            "outcome": "no_change",
            "product": product,
            "detail": f"子目标 {sg.get('sid')}（owner={owner}）：{evidence}",
            "evidence": [],
            "status": "blocked",
            "blocked_reason": blocked_reason,
            "in_flight": True,
            "count_attempt": True,
        }

    def _seam_missing_round(self, sg: Mapping[str, Any], *,
                            plan: Mapping[str, Any]) -> dict:
        """F 的推理缝被打桩成 None（只允许出现在负控测试里）⇒ 明确报"缺缝"。

        为什么单列一支（而不是沿用 `UNWIRED_OWNERS` 那一支）：F 的推理是它的工作方式，
        装配层无条件给它缝（`host.wired_llm_conductor`），`UNWIRED_OWNERS` 里也没有 F。
        所以"F 没有缝"在运行形态里不可达；它只可能是负控把缝打桩成 None。那种情形
        必须说清缺的是缝（`missing_seam=True` + detail 第一句就是"缺缝"），
        不许退化成静默的 `no_change` —— 那正是改前真机 10 个计划共有的形态。
        """
        from .. import attackround as AR

        sid = str(sg.get("sid") or "")
        text = str(sg.get("text") or "")
        product = AR.dead_end_row(
            strategy="套用已知定理",
            reason=self.SEAM_MISSING_REASON,
            evidence=(f"缺缝：子目标 {sid}（{text}）的 owner=F，而这一趟 `AgentF.llm` 是 None"
                      "（`agent_f.default_llm()` 没有登记缝）。运行形态里 F 出场就有缝"
                      "（装配层无条件接），所以这一档只可能是负控把缝打桩成 None ⇒ "
                      "这一轮据此判定走不下去，而不是假装推了一轮"),
            best_partial=self._unwired_partial(sg),
            why_strategy="缺缝时唯一诚实的产物是 dead_end（补齐缝再来，而不是假装推进）",
        )
        return {
            "action": "no_change",
            "outcome": "no_change",
            "product": product,
            "detail": (f"缺缝：子目标 {sid}（owner=F）需要 F 的推理，而这一趟没有登记推理缝"
                       f"（`AgentF.llm` 是 None）⇒ 未推进；已落产物 `dead_end`"
                       f"（reason={product['reason']}，best_partial "
                       f"{len(product['best_partial'])} 条）。运行形态里 F 出场就有缝"
                       "（业主 2026-10-26：「这个就是F的工作方式，没有开关的说法」），"
                       "所以这一档只可能出现在负控测试里"),
            "evidence": [],
            "status": "blocked",
            "blocked_reason": "缺缝：这一趟 F 没有推理缝（AgentF.llm 是 None）",
            "in_flight": True,
            "count_attempt": False,
            #: 负控专用读数：让"缺缝"这件事在返回值里可机械判读。
            "missing_seam": True,
        }

    # ------------------------------------------------- E 没有缝（`no_seam`）那一档

    #: `dead_end` 里"缺的是缝"这一档用的受控理由（`attackround.DEAD_END_REASONS` 之一）。
    #:
    #: 为什么是 `缺工具`：缝就是"E 手里那把写脚本的工具"，缺了它这一轮什么都交不出来。
    #: 另外六个受控值（反例 / 方法不适用 / 缺定义 / 缺文献 / 超出本轮预算 /
    #: 需要先证别的命题）一个都不对 —— 不许为了"看起来更精确"去加新取值
    #: （受控词表是 `attackround` 的声明面，加一个取值是另一条裁定）。
    SEAM_MISSING_REASON = "缺工具"

    #: 形式化子目标那一档的 `dead_end` 受控理由 —— 同样落在 `attackround.DEAD_END_REASONS`
    #: 的 `缺工具` 这一格（七格里没有"缺一条边"这一档，而加一个取值是另一条裁定，
    #: 见 `SEAM_MISSING_REASON` 的注释）。
    #:
    #: 为什么不直接复用 `SEAM_MISSING_REASON`：两件事不同 —— 一个缺的是 E 的模型缝，
    #: 一个缺的是 F 到 L 的那条边。共用同一个常量，将来"缝"那一档若换值，形式化这一档
    #: 会跟着静默改口，而它的判据本该只由 `_formal_not_in_f_round` 决定。
    FORMAL_MISSING_REASON = "缺工具"

    def _missing_seam_round(self, sg: Mapping[str, Any], *, plan: Mapping[str, Any],
                            note: str, spec_line: str) -> dict:
        """E 没有模型缝 ⇒ 这一轮落 `dead_end(缺工具)` 并「向召唤者上报」（不再静默 `no_change`）。
        改前是什么形态（真机读数，`projects/mp4/data/attack_plans.json` 计划 000003 r1/r2）逐字：
        `子目标 sg1 有判据但没有脚本，而 E 没能把它写出来（no_seam）⇒ 未推进`，`action="script_not_authored"`、
        `outcome="no_change"`、「没有产物」。于是这一轮在 `attack_plans.history` 上与"跑了但没结果"同形，而真正缺的东西（E 的缝）只
        活在一句散文里 —— 没有任何上行通道把它送到召唤者手上，下一轮再撞一次同一句话，直到计划 `stalled`。
        ① 「产物」：`attackround.dead_end_row`（四档之一，`reason="缺工具"`），于是 history 上读得出来"这一轮交的是死路"，
        `dead_end_reason` 也在；② 「上行」：`conductor.escalate(kind="missing_input")`（业主 2026-10-19 的
        父子双向通道）—— `need` 写"需要 E 的缝"、`evidence` 带子目标名，父代理下一趟在收件箱里就看得见要动哪一处。上报的结果（成功 / 受控拒绝的理由码）
        逐字进`detail` 与 `blocked_reason`：「"上报了"与"没上报成"必须分得开」（三态）。
        `status="blocked"`（卡住了、要人来解，必须留在表里看得见）＋ `in_flight=True`（这一轮之后没有新事情可做：再选一次还是同一句话）。
        `count_attempt=False`：`no_seam` 是环境事实，不是"对这条子目标的一次尝试"—— 既有口径一个字没改。
        """
        from .. import attackround as AR

        sid = str(sg.get("sid") or "")
        # 这一档缺的是 E 的模型缝 ⇒ 理由串由这里写（`_escalate_missing_input` 只管送到）。
        esc = self._escalate_missing_input(
            sg, plan=plan,
            need=(f"E 没有接模型缝（llm=None）⇒ 写不出子目标 {sid} 的核验脚本。"
                  "请给 E 接上缝：run-agent --experiment-reasoning"
                  "（或装配期 llmseam.set_role_seam(\"E\", …)）—— 这里缺的是缝，不是脚本"))
        if esc["state"] == "escalated":
            esc_line = (f"；已用 `conductor.escalate(kind=\"missing_input\")` 向召唤者上报"
                        f"（留言 {esc['msg_id']} ⇒ {esc['to']}，会话根 {esc['session_root']}）")
            esc_short = f"已上报 missing_input（{esc['msg_id']} ⇒ {esc['to']}）"
        elif esc["attempted"]:
            esc_line = (f"；已尝试 `conductor.escalate(kind=\"missing_input\")`，被受控拒绝 "
                        f"`{esc['reason']}`（{esc['why']}）—— 这条上报没有送出去，"
                        "别把这一行读成「父已经收到」")
            esc_short = f"上报被拒（{esc['reason']}）"
        else:
            esc_line = (f"；这一层没有可用的主控（{esc['why']}）⇒ 上报没发出去，"
                        "缺缝这件事只落在本行读数里")
            esc_short = "没有可用的主控，未上报"
        detail = (f"子目标 {sid} 有判据但没有脚本，而 E 没能把它写出来（no_seam）⇒ "
                  f"**缺的是 E 的模型缝，不是脚本**（没有脚本就没有实验可跑；"
                  f"这不是'跑了但没结果'）。{note}{spec_line}"
                  f"；要打开的是 `--experiment-reasoning`（给 E 接缝）{esc_line}")
        product = AR.dead_end_row(
            strategy="套用已知定理",
            reason=self.SEAM_MISSING_REASON,
            evidence=(f"子目标 {sid}（{sg.get('text')}）的判据要写成一份能跑的脚本，"
                      "而 E 这一次没有接模型缝（`llm=None` ⇒ `author_script` 受控拒绝 "
                      "`no_seam`）⇒ 缺的是缝；接线开关是 `--experiment-reasoning`"),
            best_partial=self._unwired_partial(sg),
            why_strategy=("缺的是外部输入（E 的模型缝），不是数学上的死路 ⇒ 受控产物只有 "
                          "`dead_end(缺工具)`，并把它上报给召唤者"),
        )
        return {
            "action": "dead_end",
            "outcome": "no_change",
            "product": product,
            "detail": detail,
            "evidence": [],
            "status": "blocked",
            "blocked_reason": (f"E 写不出脚本：no_seam｜{note}｜"
                               f"缺的是 E 的模型缝（要打开 `--experiment-reasoning`）；"
                               f"{esc_short}"),
            "in_flight": True,
            "count_attempt": False,
            # 机器可读的那一份（`step` 不透传它，直接调 `_deploy_e` 的调用方读得到）：
            # 上报成功与否必须与那句散文分开可查。
            "escalation": esc,
        }

    def _escalate_missing_input(self, sg: Mapping[str, Any], *, plan: Mapping[str, Any],
                               need: str) -> dict[str, Any]:
        """用既有 `Conductor.escalate` 把"缺的是一件外部输入"写进父的收件箱（`kind="missing_input"`）。
        今天有两个调用点，`need` 由调用方逐字给（这一格不许由本函数猜）：① E 没有模型缝
        （`_missing_seam_round`：写不出核验脚本）；② 形式化子目标派不出去（`_formal_not_in_f_round`：
        F 手里没有通往 L 的边，得由 B 派 L）。两件事都"缺一件不在本轮手上的东西"，而收件人
        与后续动作不同 —— 所以理由串必须由知道那件事的那一侧写，本函数只负责把它送到。
        业主 2026-10-19 裁定"父子天然双向"：孩子跟召唤它的人说话「不是」一条权限边、不需要在 `edges` 里登记。`conductor.escalate` 就是那个入口，它已经把「谁是我的召唤者」「留言落进哪个会话」「收件箱怎么登记已
        读」三件事做完了（`conductor.py` 的 docstring 逐字写着）。| 需要什么 | 优先取 | 退路（并留痕） ||---|---|---|| 我的召唤号 | `conductor.current_task_id()` | 空
        ⇒ 照旧传空（`escalate` 会拒 `not_caller`） || 我的父| `conductor.current_parent()`（工具路径由 `calling_as` 挂上） | 空而我有召唤号 ⇒ 读 `tasks` 那一行的 
        `parent_task_id` / `called_by` || 会话根 / 会话号 | `conductor.current_session()` | 根空 ⇒ `store.root`（`run-agent` 的会话根就是工作区根）；为什
        么父要从台账读（这一条不读就没有第二条路）：「只有工具路径」会挂`calling_as(parent_…)`（`AgentLoop._do_tool`）；而 F 也可能由`Conductor.summon` →
        `LocalBackend.call` 直接跑，那条路只挂召唤号（`conductor.py` 的 `LocalBackend.call`）。返回 
        `{"attempted", "state", "reason", "why", "msg_id", "to", "need","session_root", "sid"}`（成功与否只由 `state` 表达，不用布尔 `ok` ——一个布尔
        会把"没上报成"的几种原因折成一档）：- `attempted=False, state="no_conductor"`：这一层没有已装配的主控；- `attempted=True, state="escalated"`：留言真的写进了父的收件
        箱（`msg_id` 可查）；-`attempted=True, state="refused"`：`escalate` 的受控拒绝（`not_caller` /`no_session` / `invalid_params` / 
        `inbox_write_failed`），理由码原样带回。「绝不把"没上报"写成"上报了"」：三种结果在返回值里占三种 `state`。
        """
        from .. import conductor as CX

        sid = str(sg.get("sid") or "")
        mine = str(CX.current_task_id() or "")
        pid, prole = CX.current_parent()
        why_parent = "运行期上下文（`calling_as`）里挂着的"
        if mine and not pid:
            row = next((r for r in self.store.rows("tasks")
                        if str(r.get("task_id")) == mine), None)
            pid = str((row or {}).get("parent_task_id") or "")
            prole = str((row or {}).get("called_by") or "")
            why_parent = f"`tasks` 里 {mine} 那一行读到的"
        root, csid = CX.current_session()
        root = str(root or "") or str(getattr(self.store, "root", "") or "")
        base: dict[str, Any] = {
            "attempted": False, "state": "no_conductor", "reason": "",
            "why": "", "msg_id": "", "to": "", "need": need,
            "session_root": root, "sid": str(csid or ""),
        }
        try:
            from ..tools.conductor_tools import cached_conductor

            conductor = cached_conductor(self.store)
        except Exception as exc:  # noqa: BLE001 —— 取不到主控是"没上报"，不是崩溃
            return {**base, "why": f"取主控失败（{type(exc).__name__}: {exc}）"}
        if conductor is None:
            return {**base,
                    "why": "`conductor_tools.conductor_for` 的缓存里没有这个工作区的主控"
                           "（这一层没有被装配过）"}
        evidence = [f"子目标 {sid}", f"plan:{plan.get('plan_id')}"]
        evidence += [f"exp:{x}" for x in (sg.get("experiment_ids") or [])]
        try:
            got = conductor.escalate(
                need=need, kind="missing_input", evidence=evidence,
                by="F", my_task_id=mine, parent_task_id=pid, parent_role=prole,
                session_root=root, sid=str(csid or ""),
            )
        except Exception as exc:  # noqa: BLE001 —— 上报失败不许打断攻坚（FC-21）
            return {**base, "attempted": True, "state": "failed",
                    "why": f"{type(exc).__name__}: {exc}"}
        got = dict(got or {})
        return {
            **base,
            "attempted": True,
            # 三态只用 `state` 表达（`escalated` / `refused` / `no_conductor` / `failed`）：
            # 一个布尔 `ok` 会把"没上报成"的三种原因折成一档，而这一格正是要分开它们的地方。
            "state": str(got.get("state") or ("escalated" if got.get("ok") else "refused")),
            "reason": str(got.get("reason") or ""),
            "why": str(got.get("error") or "") or (
                f"父 = {pid or '（没有召唤号）'}（{why_parent}）"),
            "msg_id": str(got.get("msg_id") or ""),
            "to": str(got.get("to") or ""),
        }

    # ---------------------------------------------------------------- 产物出口（P3-6）

    #: 攻坚台账的落点（工作区相对）。与 `specs/f.py` 的 policy 逐字一致
    #: （"每推进一条引理就写进 `work/F/attack-<plan_id>.md`（一条一行：状态 / 依据 / 下一步）"）。
    REPORT_DIR = "work/F"

    def report_path(self, plan: Mapping[str, Any]) -> str:
        """这一份计划的攻坚台账路径（工作区相对）。"""
        return f"{self.REPORT_DIR}/attack-{plan.get('plan_id')}.md"

    def _report_header(self, plan: Mapping[str, Any]) -> str:
        return (
            f"# 攻坚台账：{plan.get('problem')}\n\n"
            f"- plan_id：`{plan.get('plan_id')}`；problem_key：`{plan.get('problem_key')}`\n"
            "- 一条一行：**轮次 · 状态 · 依据 · 下一步**。\n"
            "- 这一份是**给人读的推进台账**；可复核的那一份在 `statements`（行里写着 `stmt:` 编号）。\n"
            "- 状态口径：`progress` = 这一轮产出了新东西；`no_change` = 这一轮没有新事实"
            "（卡点见「状态」那一格）。\n\n"
        )

    def _report_append(self, plan: Mapping[str, Any], line: str) -> dict:
        """往攻坚台账追加一行（不存在就带上表头）。

        为什么由 F 自己写（而不是"交给 M 汇总"）：`specs/f.py` 的 policy 第 2 条
        （业主 2026-10-14 裁定）要求阶段性中间成果落一处一条，而 `step` 这一层
        此前只把产物写进 `history` 的一个字段 —— 盘上一个字节都没有
        （`product_detail` 只写不读：`step.py` 里那一行是全仓唯一出现点）。
        写失败不许静默：返回 `{"ok": False, "kind": "report_write_failed", "why": …}`，
        由调用方写进 `detail`。`kind` 那一格是给 `tests/test_refusals.py` 的登记表用的
        （那一族"手写 `ok=False`"必须逐条登记；这一处不是拒绝，见那张表里的理由）。
        """
        rel = self.report_path(plan)
        root = self.cfg.get("workspace_root") or getattr(self.store, "root", "") or "."
        try:
            path = Path(root) / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            fresh = (not path.exists()) or path.stat().st_size == 0
            with path.open("a", encoding="utf-8", newline="\n") as fh:
                if fresh:
                    fh.write(self._report_header(plan))
                fh.write(line.rstrip() + "\n")
        except Exception as exc:  # noqa: BLE001 - 台账写不成不该让整轮崩掉，但必须如实说
            return {"ok": False, "kind": "report_write_failed",
                    "path": rel, "why": f"{type(exc).__name__}: {exc}"}
        return {"ok": True, "path": rel, "why": ""}

    def _proof_tier(self, stmt_id: str, proof_text: str) -> dict:
        """这一行该落哪一档 —— 「按 V 那一签现算」，不许自报（2026-10-19 晚）。
        
        改前这里写死 `evidence_kind="heuristic"`，理由是"本批没有接 V 的回路"。那句理由「现在已经不成立」（`F→V` 的边在 
        `specs/f.py` 的 `edges` 里，M 也会按`specs/m.py` 在同轮派 V 走查），而写死弱档的后果是实测到的：`projects/mp2` 的 
        `stmt:000003`（`proof_text` 1909 字、V 的 `v-000001` 签「成立」、`proof_sha256` 与现行正文相符）在盘上是 
        `heuristic` —— 一条够格的`proof_review` 被登记成弱档，论文的强度声明随之虚低。
        
        判据只有一处（`verifications.proof_review_gap`，与写入期那道闸同一个口径）：`proof_text` 非空 ＋ 最近一签「成立」且 
        `unresolved_errors==0` ＋`proof_sha256` 等于现文本 ⇒ 就是 `proof_review`；「否则」才退到 `heuristic`（降
        档是安全方向，只要有理由串）。返回 `{"kind", "why", "checked", "gap"}`。

        ## 判的是整行，不是三格探针（2026-10-22 审计的最后一处小账）
        改前交给 `proof_review_gap` 的是一张只有 `stmt_id` / `proof_text` / `evidence_kind`
        的探针行：它没有行 JSON 里的 `proofs` 清单一格，于是读侧只看得见 canonical 那一份。
        结果是"canonical 未签、#p2 已签"这一形态在 F 这一侧仍然只落 `heuristic` —— 而
        `proof_review_gaps` 的命题级判据、收工门 R10、逐条读数早就按"任一份 signed"算
        （见 `verifications.proof_review_gap` 的"任一份证明签住即放行"）。同一条命题于是
        有两个答案，而差的那一个正好是"论文的强度声明"那一格。
        现在从 `store` 取整行再判，判据仍然只有那一处："任一份 signed"的读法住在
        `verifications.statement_review_reading`，F 这里不复制第二份判定。
        正文仍用调用方给的那一份（问的是"要落盘 / 要升档的这一版"），清单用盘上那一行的。
        """
        from .. import verifications as VR

        probe: dict[str, Any] = {
            "stmt_id": str(stmt_id or ""),
            "proof_text": str(proof_text or ""),
            "evidence_kind": VR.PROOF_REVIEW_KIND,
        }
        # 盘上那一行的整份（`proofs` 清单在它身上）。读不到就当"还没有这一行"
        # （新行那一支：`_proof_outlet` 在事务里刚取的号，盘上确实还没有），
        # 但读失败要说出来 —— 静默退回"只看 canonical"正是这一条缺陷本身。
        note = ""
        # 按号定位走查口（口径一）；读不到整行不让这一步崩掉，但必须如实说。
        by_id = SL.by_id(self.store, stmt_id=probe["stmt_id"])
        if not by_id["checked"]:
            stored = None
            err = by_id.get("error") or {}
            note = (f"；`statements` 读不到整行（{err.get('type', '?')}: "
                    f"{err.get('message', '?')}）⇒ 按探针行判（只看 canonical 那一份）")
        else:
            stored = by_id["row"] if by_id["found"] else None
        if isinstance(stored, Mapping):
            probe = dict(stored)
            probe["stmt_id"] = str(stmt_id or "")
            probe["proof_text"] = str(proof_text or "")
            probe["evidence_kind"] = VR.PROOF_REVIEW_KIND
        try:
            gap = VR.proof_review_gap(self.store.root, probe)
        except Exception as exc:  # noqa: BLE001 —— 查不成 ⇒ 不许自报强档（fail-closed）
            return {"kind": "heuristic", "checked": False, "gap": {},
                    "why": f"凭据查不成（{type(exc).__name__}: {exc}）⇒ 只落 heuristic"}
        if gap.get("ok"):
            return {"kind": VR.PROOF_REVIEW_KIND, "checked": True, "gap": gap,
                    "why": (f"{gap.get('verification_id')} 签「成立」且 proof_sha256 与现行正文相符"
                            f"（{gap.get('ledger')}）")}
        return {"kind": "heuristic", "checked": bool(gap.get("checked")), "gap": gap,
                "why": str(gap.get("why") or "凭据不足 ⇒ heuristic") + note}

    def _secretary(self) -> Any:
        """F 自己的秘书（洗稿那一步的执行者）；拿不到就 `None`（调用方必须 fail-closed）。

        为什么在 F 这一层派生：`_apply_round` 的 proof 分支要调"秘书洗一遍"，
        而这条路在工具层（`attack.step`）与角色工厂两条路上都会走到。派生失败不抛
        （环境问题），但"没有秘书"会让这一轮不提交给 V，并如实写进读数 ——
        "没核成"绝不许写成"核过了"。
        """
        if getattr(self, "f_secretary", None) is None:
            try:
                from ..secretary import for_role_wired

                root = self.cfg.get("workspace_root") or getattr(self.store, "root", "") or "."
                # 带缝的那一支：`for_role` 不传 `seam=`，于是这一位秘书的 `judge()` 永远
                # 走"没有判断面"那一支（真机 sylow5 的死链形态）。洗稿今天不判命题，
                # 但"这一位秘书将来要判东西"时结构上必须先有缝。
                self.f_secretary = for_role_wired("F", root=root, store=self.store)
            except Exception as exc:  # noqa: BLE001 —— 派生失败 ⇒ 洗稿这一格关闭，但不许静默
                self.f_secretary_problem = f"{type(exc).__name__}: {exc}"
                self.f_secretary = None
        return self.f_secretary

    def _wash_manuscript(self, manuscript: Mapping[str, Any]) -> dict[str, Any]:
        """F 的秘书在"提交给 V 之前"洗一遍依赖面（业主 2026-10-26 晚的裁定）。

        位置是结构性的：本方法由 `_apply_round` 的 proof 分支在 `_proof_outlet` 之前调，
        于是"打回"的那一份不会进 V 的审查队列、不花 V 那一次调用。
        三态：
        - `submittable=True`：洗过了（或本来就合规）；`text` 是要交出去的那一份；
        - `submittable=False` + `deps_refused`：核出问题 ⇒ 打回重写（`deps_refused_findings`
          逐条：哪一行、原话、写的是哪个号、应该是什么、为什么、怎么改）；
        - `submittable=False` + 其它：没核成（没有秘书 / `statements` 读不到 / 稿没写成）
          —— 同样是"不许提交"，但读数与"核出问题"分开（`wash_reason` 说清是哪一种）。
        """
        from .. import depsection as _DS

        text = str(manuscript.get("text") or "")
        out: dict[str, Any] = {
            "checked": False, "washed": False, "submittable": False, "text": text,
            "deps_section_filled": "", "deps_washing": [], "deps_refused": "",
            "deps_refused_findings": [], "reason": "", "actor": "",
        }
        if not text.strip():
            out["reason"] = ("手上没有手稿正文 ⇒ 秘书没有可洗的依赖面（这一轮不提交给 V："
                             "没有稿就没有依赖面可登记）")
            return out
        sec = self._secretary()
        if sec is None:
            out["reason"] = ("F 的秘书派生不出来"
                             f"（{getattr(self, 'f_secretary_problem', '未知原因')}）⇒ "
                             "这一遍没核成（没核成不等于没问题）：这一份先别提交给 V")
            return out
        got = dict(sec.wash_dependency_face(text) or {})
        out.update(actor=str(got.get("actor") or ""), checked=bool(got.get("checked")))
        if not got.get("checked"):
            out["reason"] = str(got.get("reason") or "秘书没核成（详细原因缺失）")
            return out
        if str(got.get("deps_refused") or ""):
            out.update(deps_refused=str(got.get("deps_refused") or ""),
                       deps_refused_findings=[dict(x) for x in
                                              (got.get("deps_refused_findings") or [])],
                       reason=str(got.get("reason") or ""))
            return out
        new_text = str(got.get("text") or text)
        # 洗过的那一份要落回盘上：D 携带、B 读的都是那份文件，读数必须跟着文件走。
        # 注意"没改动"也要盖那一行：业主的口径是"提交给 V 的必须是秘书洗过的那一版"，
        # 而 `manuscript_washed` 说的是"它过了秘书这一道"，不是"它被改过几个字"。
        new_text = _DS.mark_washed(
            new_text, actor=str(got.get("actor") or ""),
            filled=str(got.get("deps_section_filled") or ""))
        rel = str(manuscript.get("path") or "")
        root = self.cfg.get("workspace_root") or getattr(self.store, "root", "") or "."
        if not rel:
            out["reason"] = ("秘书核过了，而这一份手稿没有落点（`path` 是空的）⇒ "
                             "洗过的那一份没写回盘，不许提交给 V")
            return out
        # 只把"原本写成功了"的那一份写回盘：原写失败时盘上没有稿，
        # 这里凭空造一个文件会把"手稿没写成"这条读数抹掉（而它是要如实报出去的）。
        if not manuscript.get("ok"):
            out.update(checked=True, submittable=True, text=new_text,
                       washed=True, changed=bool(got.get("washed")),
                       deps_section_filled=str(got.get("deps_section_filled") or ""),
                       deps_washing=[dict(x) for x in (got.get("deps_washing") or [])],
                       reason=("这一份手稿原本没写成功 ⇒ 秘书这一遍没有写回盘"
                               "（盘上没有稿这件事仍然如实留在读数里）"))
            return out
        try:
            path = Path(root) / rel
            # ---- A1：洗过的那一份写回盘时，也不许擦掉已登记的那一条 ---------------
            #
            # `rel` 就是手稿登记的规范路径（`manuscripts/F/f-proof-<稿号>.md`；2026-11-10 起
            # 它只由 F 自己的稿号决定，命题号 / 计划号都不进这个名字）⇒ 直接
            # `write_text` 会把上一轮写进去的登记元信息（正文 sha / 命题指纹 / 版本）
            # 连同 `- 标签：` 一起盖掉，于是下一笔 `register_or_rewrite` 又读成"新命题"
            # —— 解耦在默认路径上失效的第二个现场（第一个在 `proof_manuscript`）。
            # 已经有一条登记条目时：洗过的正文留在 `out["text"]` 里交给登记那一笔
            # （`template`），盘上那一份留给 `register_or_rewrite` 就地重写 `## 证明`。
            kept = self._registered_entry_text(root, rel)
            if kept is None:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(new_text, encoding="utf-8", newline="\n")
            else:
                out["entry_preserved"] = True
        except OSError as exc:
            out["reason"] = (f"洗过的那一份没写回盘（{type(exc).__name__}: {exc}）⇒ "
                             "不许提交给 V（盘上那一份不是洗过的版本）")
            return out
        out.update(checked=True, submittable=True, text=new_text,
                   # `washed=True` 说的是"提交出去的这一份过了秘书那一遍"（所以它带着
                   # 洗稿元信息）；改动过几个字另有一格 `changed`（三态不折平）。
                   washed=True,
                   changed=bool(got.get("washed")),
                   deps_section_filled=str(got.get("deps_section_filled") or ""),
                   deps_washing=[dict(x) for x in (got.get("deps_washing") or [])],
                   reason=str(got.get("reason") or ""))
        return out

    def _proof_outlet(self, product: Mapping[str, Any], sg: Mapping[str, Any], *,
                      plan: Mapping[str, Any], proof_manuscript: str = "",
                      manuscript_id: str = "",
                      form_reading: Mapping[str, Any] | None = None) -> dict:
        """把这一轮的 `proof` 落成 / 更新 F 自己的手稿登记条目（不是交给 B 登记）。

        2026-10-26（D8）：改前这一格在 F 进程里直接开一笔 `statements` 事务，落下来的行
        `created_by=agent-F`、`bits={}`、依赖 0 行、非平凡度台账不存在、定理名还是派活
        工作名。原因是那笔事务的 `note` 是 `f.step:proof:<sid>`（不是 `tool:` 记号），
        绕过了通用写口那道闸。现在 F 不再持有 `statements` 的写权限 —— 但它也不再把
        「命题 + 证明」交给 B 登记（改前那个说法在 2026-11-07 裁掉 `F -> B` 直连边之后
        就不成立了）：这一格收口到 :meth:`_hand_proof`，只调 `proofregistry` 落 F 自己的
        手稿（`manuscripts/F/f-proof-<稿号>.md`），`statements` 那一行由 B 在 V 签之后读稿收录
        （F 只向上走 D，D 携带给 B）。五元位、依赖边、非平凡度、洗定理名都在 B 那一笔里完成。

        等级怎么定（2026-10-19 晚改：改前写死 `heuristic`）按 `_proof_tier` 现算：
        「V 那一签在盘上且盖的正是这一版正文 ⇒ `proof_review`；否则 `heuristic`」。
        这不是"自报"：判据读的是 `verifications/<命题号>.jsonl`（V 的账本），F 写不了
        那里一个字节。新的一行还没有命题号 ⇒ 这一格按 `heuristic` 交（V 的签如果已经落在
        `verifications/pending/<正文 sha>.jsonl` 上，`_proof_tier` 会读到它并升档 ——
        第一阶段不依赖命题已在册）。

        幂等：同一条子目标交出逐字相同的论证（真机 mp3 `000001` 的 r1/r3/r4 就是这样），
        不再登记第二行 —— B 的查重会判"已在册"，这一格只如实回报复用。

        ## `proof_manuscript` 这一格（2026-10-26，死结 1 / 死结 2 的接线）

        调用方（`_apply_round` 的 proof 分支）现在先把稿写成、再把正文递进来，于是
        "登记那一刻手上就有稿"是结构上的事实，而不是一次抢时序的运气：
        `manuscript_source=param` 说稿是参数来的（不是回头去盘上补读的），
        `manuscript_section_rows` 是登记那一刻那节依赖段读出来的行数。
        这一笔不写 `dependencies`：业主 2026-10-24 的最终形态是"作者只写内容，登记由
        收方读稿产生"，F 是作者 —— 依赖边由收方（B 读这一份手稿）落，与 V 读稿签字同构。
        这一步的用处是：稿在登记时已经在手上，而登记不再改它的名（2026-11-10：
        稿名只按 F 自己的稿号，`manuscripts/F/f-proof-<稿号>.md`；命题号由 B 收录时现取）。
        改前这一句还写着"登记拿到命题号之后由 `publish_manuscript` 把它改名为
        `reports/f-proof-<命题号>.md`"—— 那是被停掉的旧口径，收方现在按稿号读盘。
        """
        from .. import depsection as _DS

        steps = [s for s in (product.get("steps") or []) if isinstance(s, Mapping)]
        sid = str(sg.get("sid") or "")
        # ---- 这一轮产物自己声明的命题种类标签（可选 `kind`；业主 2026-11-07）----
        # 只在给了的时候盖过 `sg` 里的那一格：它随后进 `_hand_proof` 的登记条目
        # （手稿头 `- 命题类型：`）与形态闸的 `kind`；没给就照旧由 `sg` / 在册那一行定。
        _declared_kind = product_kind(product)
        if _declared_kind:
            sg = {**dict(sg), "kind": _declared_kind}
        # ---- 登记那一刻手上的稿（三态：参数给了 / 参数空）—— 只读，不写盘、不写台账
        manuscript_text = str(proof_manuscript or "")
        manuscript_received: dict[str, Any] = {
            "source": _DS.SOURCE_PARAM if manuscript_text.strip() else _DS.SOURCE_NONE,
            "chars": len(manuscript_text.strip()),
            "section_rows": 0,
            "refs_in_proof": 0,
            "preview_ok": False,
            "refused": "",
            "why": "",
        }
        if manuscript_text.strip():
            section = _DS.parse_dependency_section(manuscript_text)
            # 2026-11-09（D4）：缺 `## 证明` ⇒ 不数引用（不回退到别的块），
            # `proof_body_state` 如实说 present / absent。
            proof_reading = _DS.proof_body_reading(manuscript_text)
            refs = _DS.stmt_refs(str(proof_reading.get("body") or ""))
            manuscript_received.update(
                section_rows=len(section.get("rows") or []),
                refs_in_proof=len(refs),
                proof_body_state=str(proof_reading.get("state") or ""),
                preview_ok=not section.get("refused"),
                refused=str(section.get("refused") or ""),
                why=str(section.get("reason") or ""))
        else:
            manuscript_received["why"] = (
                "调用方没有把手稿正文递进来 ⇒ 这一笔登记手上没有稿（收方仍可按约定路径去盘上找）")
        cites = [str(c) for s in steps for c in (s.get("cites") or [])]
        body = "\n".join(
            f"{int(s.get('n') or i)}. {s.get('text')}"
            + (f"（依据：{'、'.join(str(c) for c in (s.get('cites') or []))}）"
               if s.get("cites") else "（前提）")
            for i, s in enumerate(steps, 1))
        text = str(sg.get("text") or "").strip()
        # ---- 2026-11-13（业主裁定 B）：`## 命题` 只认 `product.proposition` -------------
        #
        # 改前 `full` = 子目标正文 + 可检验形式 + 显式前提，而子目标正文是派给 F 的活
        # （真机 000002 就是一段修订说明）⇒ 那段作业话被当成命题写进稿、被 V 签、被 B 拒。
        # 现在 `full` 与 `## 命题` 都只取 `product.proposition`；没有它 ⇒ 受控拒
        # `proposition_missing`（`_proposition_form_precheck` 在写盘之前就拒）。
        declared = proposition_text(product.get("proposition"))
        full = declared
        # 取数走查口的唯一取数口；读不到就当"没有可复用的"，但要说出来（不当成 0 行）。
        existing, problem, error = SL.rows_of(self.store)
        if problem:
            existing = []
            self._log(f"statements 读不到：{error.get('type') or '?'}: "
                      f"{error.get('message') or problem}")
        existing_row: dict[str, Any] = {}
        exact_match = False
        #: 只在"同一条命题"这一层命中、但证明正文与盘上那一行不同（或那一行还没有正文）。
        #: 这一档不是"新建一条命题"：向 B 交的命题正文要换成盘上那一行的 canonical 版，
        #: 否则每一轮重跑都会多一条号（"同一子目标交第二次"在真机里很常见：步骤文字会变、
        #: assumption 后缀会变），号在变 ⇒ 稿的名字也跟着变，正好是这次要消灭的不稳定。
        same_proposition: dict[str, Any] = {}
        plan_id = str(plan.get("plan_id") or "")
        label_for_sid = f"F 攻坚 {plan_id} 子目标 {sid}"
        #: 三条认法原先各扫一遍 statements，这里一趟分完（优先级与改前同序：逐字相同 >
        #: 同一命题不同正文 > 同一子目标的弱认法 > 槽冲突）。
        # 弱一档的认法：同一个子目标交出来的命题（`statement_text` + 派活标签）。
        # 为什么需要它：`full` 里带着"可检验形式"与"显式前提"两段，而这两段会随
        # 这一轮的产物变（同一子目标第二轮多写了一句前提，`full` 就不同了）。
        # 没有这一档，重跑一轮就会多一条命题 —— 号在变，稿的名字也跟着变。
        weak_row: dict[str, Any] = {}
        slot_conflict: dict[str, Any] = {}
        full_stripped = full.strip()
        body_stripped = body.strip()
        for row in existing:
            if str(row.get("statement_full") or "").strip() == full_stripped:
                if str(row.get("proof_text") or "").strip() == body_stripped:
                    existing_row = dict(row)
                    exact_match = True
                    break
                if not same_proposition:
                    same_proposition = dict(row)
                continue
            if str(row.get("label") or "").strip() != label_for_sid:
                continue
            if str(row.get("statement_text") or "").strip() == text:
                if not weak_row:
                    weak_row = dict(row)
            elif not slot_conflict:
                slot_conflict = dict(row)
        if not existing_row:
            existing_row = same_proposition or weak_row
        weak_match = bool(existing_row) and not exact_match
        if not existing_row and slot_conflict:
            # ---- 2026-11-07（业主裁定）：同一个登记槽里换了命题 ⇒ 受控拒 --------------
            #
            # 判据是"同 label 的一条在册命题，而命题正文不同"。它不再是"重跑漂移"，
            # 而是另一条命题占了同一个槽：静默换掉命题正文正是这次要消灭的形态
            # （改证明不能顺手改命题）。处置方向是把新命题登记一条新的（换号），
            # 或者明确放弃旧的（`abandon_kind`）—— 两条都不在这条路上。
            row = slot_conflict
            from .. import refusals as _R_SLOT

            return _R_SLOT.refuse(
                "proposition_text_changed",
                ("同一 label（" + label_for_sid + "）下已经登记的是另一条命题（"
                 f"stmt:{row.get('stmt_id')}），而这一轮的命题正文不同 ⇒ 受控拒。"
                 "这是**新命题**（把它登记成新的一条），或者走「放弃 + 换号」；"
                 "**不要用挂证明改命题正文** —— 改证明只动 `## 证明` 那一节"),
                refused_kind="proposition_text_changed",
                statement_id=str(row.get("stmt_id") or ""), reused=True,
                promoted=False, manuscript_received=manuscript_received,
                proof_text=body, proof_attached=False,
                proposition_form={"checked": False, "well_formed": False,
                                  "submittable": False,
                                  "refused": "proposition_text_changed",
                                  "reason": "命题正文与在册那一条不一致"},
                why="命题正文与在册那一条不一致", cites=cites,
                manuscript_path=str(self.manuscript_path(manuscript_id)),
                proof_no=0)
        if weak_match and existing_row:
            # 同一条命题的重跑：交给登记条目的命题正文必须是盘上那一行（canonical），
            # 这一轮漂移过的 `full` / `text` 只用于渲染稿，不用来造新号。
            full = str(existing_row.get("statement_full") or full)
            text = str(existing_row.get("statement_text") or text)
            if not declared:
                # 2026-11-13（B）：重写证明那一档不需要产物再报一次命题 —— 盘上那一行
                # 的 `statement_full` 就是 canonical（读它，不是拿子目标正文回退）。
                # 新命题那一档不走这里：`declared` 为空 ⇒ `_proposition_form_precheck`
                # 在写盘之前就受控拒 `proposition_missing`。
                declared = str(existing_row.get("statement_full") or "").strip()
                full = declared
        if existing_row:
            tier = self._proof_tier(str(existing_row.get("stmt_id") or ""), body)
        else:
            tier = {"kind": "heuristic",
                    "why": "这一条还没有命题号 ⇒ V 的 `verifications/<号>.jsonl` 读不到，"
                           "按最弱一档登记（V 签完之后再交一次会升档）"}
        return self._hand_proof(
            full=full, text=text, body=body, sid=sid, plan=plan, sg=sg,
            manuscript_id=str(manuscript_id or ""),
            manuscript_text=manuscript_text, manuscript_received=manuscript_received,
            cites=cites, tier=tier,
            dependency_rows=self.dependency_rows(product),
            existing_row=existing_row, form_reading=form_reading,
            proposition=declared)

    def _proposition_form_gate(self, *, full: str, kind: str, body: str,
                               label: str, task_id: str = "") -> dict[str, Any]:
        """登记一条新命题之前过一道命题形态闸（业主 2026-11-07 裁定；判据的唯一实现）。

        业主原话（逐字）：

        > 「命题登记时需过 F 秘书闸，审查命题描述是否规范，是否明确了从什么条件导出什么结论」

        ## 闸的位置（2026-11-07 业主最终口径，逐字整理）

        > 「就是F侧登记新命题F秘书闸拦的那块」

        就是手稿登记这一步（`proofregistry.register_or_rewrite` 的
        `MODE_REGISTERED` 分支）：新命题 + 它那份证明首次落成手稿条目时判一次。
        已有命题的证明重写不过这道闸 —— 改证明不需要重新登记。

        2026-11-13（W1 真机缺陷）之后位置往前挪了一格：同一个判据还要在
        写盘之前问一次（`_proposition_form_precheck` —— 真机上闸判过不合格、
        稿还是落了盘并被送 V）。调用点因此有两处，判据仍只有这一处实现：
        写前闸（判过就复用读数）与登记那一笔（`_registration_form_gate`）。

        ## 三态（fail-closed，全部落进形态台账）

        - `submittable=True`：判定做了、`well_formed=True` ⇒ 登记；
        - `submittable=False` + `checked=True, well_formed=False`：判过了、不合格 ⇒ 受控拒；
        - `submittable=False` + `checked=False`：没判成（没有秘书 / 超时 / 坏 JSON /
          词表外 / 判定那一问自己抛了）⇒ 同样受控拒。

        三档都要落进 `out/secretary/proposition_form.jsonl`（`append_proposition_form`）：
        否则 `judged=0` 与"没跑过闸"不可分 —— 那是"没查成"冒充"没毛病"的同一形态。
        判定那一问自己抛异常时，这里接住并记账（改前 `TimeoutError` 直接穿透整轮）。

        `kind` 落在 `concept`/`definition` 那一档时不受这道闸管（概念不是命题）。
        """
        out: dict[str, Any] = {
            "checked": False, "well_formed": False, "submittable": False,
            "conditions": "", "conclusion": "", "problems": [], "decision": "",
            "refused": "", "reason": "", "actor": "",
        }
        try:
            from ..secretary import append_proposition_form, NOT_APPLICABLE_KINDS, \
                PROPOSITION_FORM_REFUSED
        except Exception as exc:  # noqa: BLE001 —— 模块拿不到就是"没判成"（fail-closed）
            out.update(refused="proposition_form_unavailable",
                       reason=f"形态闸那一格没接上（{type(exc).__name__}: {exc}）⇒ 没判成")
            return out

        def _note(reason: str) -> None:
            """把"没判成"也写进形态台账（写不进去只影响读数，不改受控拒的结论）。"""
            root = (self.cfg.get("workspace_root")
                    or getattr(self.store, "root", "") or "")
            if not root:
                return
            try:
                append_proposition_form(
                    root, statement_full=str(full or ""), checked=False,
                    well_formed=False, conditions="", conclusion="",
                    problems=[str(reason)[:200]], decision="没判成",
                    refused=PROPOSITION_FORM_REFUSED, reason=str(reason),
                    label=str(label or ""), kind=str(kind or ""), stmt_id="",
                    role="F", task_id=task_id)
            except Exception as exc:  # noqa: BLE001 - 台账写不进去要看得见，不改判定
                out["ledger_error"] = f"{type(exc).__name__}: {exc}"

        if str(kind or "").strip().lower() in NOT_APPLICABLE_KINDS:
            out.update(checked=True, well_formed=True, submittable=True,
                       reason=(f"kind={kind!r} 落在 concept/definition 那一档：它不是命题"
                               "（没有「条件 → 结论」）⇒ 不受这道闸管"))
            return out
        sec = self._secretary()
        if sec is None:
            why = ("F 的秘书派生不出来"
                   f"（{getattr(self, 'f_secretary_problem', '未知原因')}）⇒ "
                   "这一问没判成：受控拒（没判成不等于没毛病）")
            out.update(refused=PROPOSITION_FORM_REFUSED, reason=why)
            _note(why)
            return out
        try:
            got = dict(sec.judge_proposition_form(
                statement_full=str(full or ""), label=str(label or ""),
                kind=str(kind or ""), proof_text=str(body or ""), task_id=task_id) or {})
        except Exception as exc:  # noqa: BLE001 —— 判定那一问炸了 = 没判成（受控拒）
            why = (f"形态判定调用失败（{type(exc).__name__}: {exc}）⇒ "
                   "没判成：受控拒（没判成不等于没毛病）")
            out.update(checked=False, well_formed=False, submittable=False,
                       refused=PROPOSITION_FORM_REFUSED, reason=why,
                       problems=[str(exc)[:200]])
            _note(why)
            return out
        out.update(
            checked=bool(got.get("checked")), well_formed=bool(got.get("well_formed")),
            conditions=str(got.get("conditions") or ""),
            conclusion=str(got.get("conclusion") or ""),
            problems=[str(x) for x in (got.get("problems") or [])],
            decision=str(got.get("decision") or ""),
            actor=f"secretary-{getattr(sec, 'role', 'F')}",
            refused=str(got.get("refused") or ""),
            reason=str(got.get("reason") or ""))
        out["submittable"] = bool(out["checked"] and out["well_formed"])
        if not out["checked"]:
            out["refused"] = out["refused"] or PROPOSITION_FORM_REFUSED
            if not got.get("ledger"):
                # 秘书那一层没写成台账（例如没有 store）⇒ 这一层补一条"没判成"。
                _note(str(out.get("reason") or "没判成"))
        return out

    def _proposition_form_precheck(self, *, product: Mapping[str, Any],
                                   sg: Mapping[str, Any], plan: Mapping[str, Any],
                                   manuscript_id: str
                                   ) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
        """写盘之前的命题形态闸：`(登记要复用的读数, 受控拒读数)`。

        - `(None, None)`：这一格没问（已有登记条目 / 已拿签 / 拼不出落点）⇒ 登记那一步
          照旧自己问；
        - `(读数, None)`：问过、放行 ⇒ 登记那一步复用这一份读数，不再问第二次模型；
        - `(读数, 受控拒读数)`：问过、判不过（或没判成）⇒ 这一轮到此为止。

        ## 为什么闸在这里（2026-11-13，W1 真机缺陷）

        真机 `projects/octahedron-20261113`：`reports/f-proof-000002.md` 的 `## 命题`
        是修订说明，F 自己的秘书判过、判的是「不是命题」
        （`out/secretary/proposition_form.jsonl` 12:28:39 那一行
        `checked=True / well_formed=False`），可稿还是落了盘、被送 V、拿到「成立」的签；
        B 收录时按 `## 命题` 取 `statement_full` ⇒ 拒收「未登记」。签了却永远入不了
        台账，F 再落一版、白花钱。

        根因是位置：改前这道闸只在 `proofregistry.register_or_rewrite`（登记那一步）跑，
        而手稿在那一步之前已经由 `proof_manuscript` 写进盘（死结 1 的修法：先写稿、
        后登记）。闸拦得住登记，拦不住稿 —— 稿在盘上，F 下一步就是把它送 V。所以这一格
        在写稿之前问。

        ## 三档（与 `_proposition_form_gate` 同一份判据，不在这里另判）

        - 已经有登记条目（`_registered_entry_text` 非 `None`）⇒ 这一轮只重写 `## 证明`，
          业主 2026-11-07 的口径是「重写证明不过这道闸」⇒ 放行、不问模型；
        - 稿已经拿签（`freeze_reading` 为真）⇒ 放行给写口去受控拒 `manuscript_frozen`
          （那一档的受控码与拒信由写口给，这里只让开，不抢它的判据顺序）；
        - 其余（= 这一轮会写一份还没登记的新稿，即 `register_or_rewrite` 的
          `MODE_REGISTERED` 那一档）⇒ 先看有没有 `product.proposition`（业主裁定 B：
          硬必填，缺 ⇒ 受控拒 `proposition_missing`），有才问形态闸；判不过 / 没判成
          ⇒ 受控拒。

        判的字节是 `proposition_text(product.proposition)` —— 也就是稿上 `## 命题`
        那一节的逐字字节（真机 000002 那一段作业话就是这么被拒的）。判过之后这一份
        读数经 `_proof_outlet` 递给登记那一步（`form_reading=`）：同一段字节不重复判，
        登记那一笔一个模型钱都不再花。

        ## 受控拒的读数（`_refused_round` 一处构造）

        `refusal.kind` 是 `proposition_missing` 或 `proposition_form_refused`，并把
        「改哪一格、怎么改」写成可粘的下一步；这一轮 `outcome=no_change`、不登记、
        不送审、`manuscript_path` 留空（一个字节都没写，不许留一个"稿在哪"的假地址）。
        """
        from .. import proofoutcomes as _PO
        from .manuscript import proof_body_text

        sid = str(sg.get("sid") or "")
        root = self.cfg.get("workspace_root") or getattr(self.store, "root", "") or ""
        mid = str(manuscript_id or "").strip()
        rel = self.manuscript_path(mid) if mid else ""
        # 2026-11-13（统一开稿四步）：这一轮是新稿（还没有号）时，`rel` 是空的 ——
        # 那不是"拼不出落点"，而是"号还没发"（发号在闸之后）。所以这里不再早退：
        # 新命题照样要过闸，只是它没有登记条目 / 冻结面可查（两个 if 都带 rel 条件）。
        if rel and self._registered_entry_text(root, rel) is not None:
            # 已有登记条目 ⇒ 这一轮只重写 `## 证明`（业主 2026-11-07：重写不过这道闸）。
            return (None, None)
        if rel:
            try:
                from .. import manuscriptfreeze as _FZ

                if _FZ.freeze_reading(root, rel).get("frozen"):
                    # 已拿签那一档由写口受控拒（`manuscript_frozen`）；这里不花那一次模型钱。
                    return (None, None)
            except Exception:  # noqa: BLE001 —— 冻结读数读不出来时照常问闸（fail-closed）
                pass
        # ---- 2026-11-13（业主裁定 B）：proof 档没有 `product.proposition` ⇒ 受控拒 ----
        #
        # 只在"这一轮会写一份还没登记的新稿"时立这条规矩：重写证明那一档不动 `## 命题`
        # （已有登记条目，上面已经让开），盘上那一行的 `statement_full` 是 canonical。
        proposition = proposition_text(product.get("proposition"))
        if not proposition:
            why = proposition_missing_why()
            return (None, self._refused_round(
                kind=PROPOSITION_MISSING,
                detail=("命题缺一格 ⇒ 这一份稿一个字节都没写、没有登记、也没有送审："
                        + why + "。没签 ⇒ 这一趟不算交差"),
                problems=[why],
                next_step=("给 `product.proposition`（前提 → 结论）再跑一轮 —— "
                           "子目标正文不是命题；改法说明写进步骤或 `label`"),
                hint=("先把 `product.proposition` 写成定理陈述再送审 —— "
                      "没有命题就没有可送的对象"),
                manuscript_id=mid, intended_path=rel,
                form={"checked": False, "well_formed": False, "submittable": False,
                      "refused": PROPOSITION_MISSING, "reason": why, "problems": []},
                plan=plan, product=product, root=root))
        form = dict(self._proposition_form_gate(
            full=proposition,
            kind=(product_kind(product) or str(sg.get("kind") or "").strip()
                  or "conjecture"),
            body=proof_body_text(product),
            label=f"F 攻坚 {str(plan.get('plan_id') or '')} 子目标 {sid}") or {})
        if form.get("submittable"):
            return (form, None)
        problems = [str(x) for x in (form.get("problems") or []) if str(x).strip()]
        detail = (
            "命题形态闸没放行 ⇒ 这一份稿一个字节都没写（闸判的就是要写进 `## 命题` 的"
            "那段文字）、没有登记、也没有送审："
            + str(form.get("reason") or "形态不合规")
            + (("；逐条缺什么：" + "；".join(problems[:6])) if problems else "")
            + "。`## 命题` 那一节就是 B 收录时的命题正文（B 按它登记 `statement_full`，"
            "V 也按它读这一份稿）⇒ 改的是 `product.proposition` 那一格：把它写成那条"
            "定理的完整陈述（前提 → 结论）；改法说明 / 作业要求（改哪一步、重送谁、"
            "签怎么读）写进 `steps` 或 `label`，不许塞进 `## 命题`。没签 ⇒ 这一趟不算交差")
        return (form, self._refused_round(
            kind=_PO.REFUSED_GATE, detail=detail, problems=problems,
            next_step=("把 `product.proposition` 改成那条定理的完整陈述（前提 → 结论）"
                       "再跑一轮；改法说明写进 `steps` 或 `label`"),
            hint=("先把 `product.proposition` 写成定理陈述再送审 —— "
                  "形态闸没放行的稿没有可送的对象"),
            manuscript_id=mid, intended_path=rel, form=form,
            plan=plan, product=product, root=root))

    def _open_gate(self, **kw: Any) -> Mapping[str, Any]:
        """开稿口的形态闸适配（把 `manuscriptopen` 的入参翻译成本方法的同义形参）。

        判据仍是 `_proposition_form_gate` → `Secretary.judge_proposition_form`；这一层
        只补 `body`（骨架里 `## 证明` 是空的 ⇒ 递空串，材料摘要的 `proof_chars` 就是 0）。
        """
        return self._proposition_form_gate(
            full=str(kw.get("full") or ""), kind=str(kw.get("kind") or ""),
            body="", label=str(kw.get("label") or ""),
            task_id=str(kw.get("task_id") or ""))

    def _open_manuscript(self, *, product: Mapping[str, Any],
                         sg: Mapping[str, Any], plan: Mapping[str, Any],
                         mid: str, form_reading: Mapping[str, Any] | None) -> dict:
        """落骨架：命题一过审就在盘上有身份（正文之后一次次填）。

        位置：`_apply_round` 的 proof 档，闸之后、`proof_manuscript` 之前。F 的稿号
        这时已经发出来（发号也在闸之后），所以骨架的稿头写着这一轮的计划 / 子目标，
        命题那一节是 `product.proposition` 的逐字字节。

        `form_reading` 是写前闸刚判过的那份读数：传进去复用，开稿口不再问第二次
        （同一段字节不重复花钱）。新命题这一档 `_proposition_form_precheck` 一定会
        给读数；「已有登记条目 / 已拿签」那两档它给 `None`，这时开稿口要么发现稿已
        在盘上（一个字节不写），要么按 `judge=_open_gate` 现问（命中台账缓存）。
        """
        from .. import manuscriptopen as _MO
        from .manuscript import proposition_text

        root = self.cfg.get("workspace_root") or getattr(self.store, "root", "") or "."
        plan_id = str(plan.get("plan_id") or "")
        sid = str(sg.get("sid") or "")
        label = f"F 攻坚 {plan_id} 子目标 {sid}"
        # 实例身份（K1/K2）：骨架那一条 `ARTIFACTS.jsonl` 的 producer 也按实例落，
        # 与正文那一笔（`commit_manuscript`）同一个 actor / instance / task_id。
        ident = self._refresh_identity()
        header: list[str] = []
        if plan_id or sid:
            header.append(f"- 计划：{plan_id} · 子目标：{sid}")
        header.append(f"- 标签：{label}")
        got = _MO.open_manuscript(
            root, role="F", family="f-proof",
            proposition=proposition_text(product.get("proposition")),
            judge=self._open_gate, form_reading=form_reading,
            kind=(product_kind(product) or str(sg.get("kind") or "").strip()
                  or "conjecture"),
            label=label, title=str(sg.get("text") or ""),
            header_lines=tuple(header), manuscript_id=str(mid or ""),
            task_id=str(ident.get("task_id") or ""),
            producer=str(self.actor or ""),
            instance=str(ident.get("instance") or ""),
            instance_code=str(ident.get("instance_code") or ""),
            store=self.store)
        return self._ledger_open_manuscript(got, product=product, plan=plan, sid=sid)

    def _ledger_open_manuscript(self, got: Mapping[str, Any], *,
                               product: Mapping[str, Any], plan: Mapping[str, Any],
                               sid: str) -> dict:
        """开稿那一刻把这条命题记进猜想台账（业主 2026-11-13 裁定甲）。

        ## 为什么是这一格，而不是"派活"或"立项"

        命题这时才第一次可被引用：形态闸已经判过（`_proposition_form_precheck`），
        稿也已经在盘上有身份。派活那一刻命题还只是方向（业主同一轮裁定：D 派活只带方向、
        不点名任何猜想号），立项那一刻 F 手里只有计划、还没有命题正文。

        ## 起手状态：`proposed` 还是 `needs_evidence`

        `schema.Conjecture` 的硬条件：`proposed` 必须带 `testable`（可检验形式），给不出
        就只能落 `needs_evidence`，而那一档必须写清"为什么还提不出"。F 的 `product` 通常
        只有 `proposition` 一段正文 ⇒ 默认落 `needs_evidence` + 一句说明；产品里真带了
        `testable` 时才落 `proposed`。不许为了凑 `proposed` 编一个 `testable`。

        ## 记账失败不改变开稿结果

        稿真的开了（那是这一轮的主产物）。失败如实进 `conjecture_ledger` 读数
        （`ok=False` + 受控 `kind`）—— "没记上"与"没有这条命题"是两件事（三态纪律）。
        """

        out = dict(got)
        text = str(out.get("proposition") or "").strip()
        if not out.get("ok") or not text:
            return out            # 受控拒 / 没有正文 ⇒ 没有可记的命题（一个字节都不写）
        from .. import conjectureledger as CL

        rel = str(out.get("path") or "").strip()
        testable = product.get("testable") if isinstance(product, Mapping) else None
        status = "proposed" if isinstance(testable, Mapping) and testable else "needs_evidence"
        note = (f"F 的稿命题（{rel or '稿路径未回传'}）开稿时自动记账："
                + ("这一条还没有可检验形式（缺 testable）—— 等 E 的实验或 B 的收录。"
                   if status == "needs_evidence" else "可检验形式取自 `product.testable`。"))
        try:
            ledger = CL.register(
                store=self.store, statement=text,
                origin=(f"f-manuscript:{rel}" if rel else f"f-plan:{plan.get('plan_id') or ''}#{sid}"),
                status=status,
                testable=(dict(testable) if status == "proposed" else None),
                defaults={"notes": note}, actor=self.actor)
            ledger["ok"] = True
        except Exception as exc:  # noqa: BLE001 —— 记账失败不许把一次开稿变成失败
            ledger = {"ok": False, "kind": CL.store_error_kind(exc), "error": str(exc)}
        out["conjecture_ledger"] = dict(ledger)
        return out

    def _refused_round(self, *, kind: str, detail: str, problems: list[str],
                       next_step: str, hint: str, manuscript_id: str,
                       intended_path: str, form: Mapping[str, Any],
                       plan: Mapping[str, Any], product: Mapping[str, Any],
                       root: str) -> dict:
        """写前闸的受控拒读数（缺命题 / 形态判不过共用这一处）。

        三态纪律：这一轮 `outcome=no_change`；`manuscript_path` 是「盘上真有这一份
        稿」才写（见下），不许留一个「稿在哪」的假地址；`refusal.manuscript_path` 是
        「本来要落在哪」（可读，不是已写）；`delivered=False`、`statement_id=""`。

        ## 2026-11-13（统一开稿四步）：分「没稿」与「有稿未登记」两档

        开稿口可能已经把骨架落盘（上一轮过审、写正文那一步失败 / 这一轮闸判不过），
        这时「一个字节都没写」是假话：盘上有一份未登记的稿，`manuscript_path` 必须
        如实指它（`draft=True`），否则模型会去别处找自己的稿、或者以为要重开。
        没有骨架那一档才留空（`draft=False`）。
        """
        from . import vsign as _VS_GATE

        sign = _VS_GATE.delivery_reading(root, statement_id="", proof_text="")
        delivery = self._delivery_reading(
            plan, assessment=(product.get("self_assessment")
                              if isinstance(product, Mapping) else None))
        rel = str(intended_path or "")
        draft = ""
        if rel:
            try:
                path = Path(str(root or ".")) / rel
                if path.is_file():
                    draft = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                draft = ""
        on_disk = bool(rel) and bool(draft)
        return {
            "action": "no_change",
            "outcome": "no_change",
            "detail": (detail
                       + ("；盘上那一份骨架还在（`" + rel + "`，未登记、可继续改）"
                          if on_disk else "")
                       + "；V 签：" + str(sign.get("label"))
                       + f"（{sign.get('why')}）"
                       + "；交差（逐条）：已签 "
                       + str(delivery.get("coverage_reading") or "0/0")
                       + f"（待签 {delivery.get('pending_count')} 条、未签 "
                       + f"{delivery.get('unsigned_count')} 条）"),
            "evidence": [],
            "status": "in_progress",
            "blocked_reason": "",
            "in_flight": False,
            "count_attempt": True,
            "statement_id": "",
            "manuscript_id": manuscript_id,
            "v_sign": {"reading": sign, "hint": hint},
            "delivered": bool(delivery.get("delivered")),
            "delivery": delivery,
            "signed_count": delivery.get("signed_count"),
            "pending_count": delivery.get("pending_count"),
            "unsigned_count": delivery.get("unsigned_count"),
            "coverage": delivery.get("coverage"),
            "proof_count": delivery.get("proof_count"),
            "draft_count": delivery.get("draft_count"),
            "proof_statements": list(delivery.get("proof_statements") or []),
            "self_assessment": dict(delivery.get("self_assessment") or {}),
            "self_assessment_raw": (product.get("self_assessment")
                                    if isinstance(product, Mapping) else None),
            "delivery_state": str(sign.get("state") or ""),
            "delivery_label": str(sign.get("label") or ""),
            "report_path": "",
            # ---- 两档：没稿 ⇒ 空串；有稿未登记 ⇒ 如实指它 + 带回正文 ------------
            "manuscript_path": rel if on_disk else "",
            "manuscript": draft if on_disk else "",
            "draft": on_disk,
            "manuscript_source": "draft" if on_disk else "",
            "manuscript_received": {},
            "manuscript_published": False,
            "manuscript_renamed_from": "",
            "manuscript_retitled": False,
            "manuscript_sign_moved": False,
            "manuscript_publish_problem": {},
            "manuscript_sign_step": {},
            "manuscript_washed": False,
            "deps_preview": {},
            "deps_section_filled": "",
            "deps_washing": [],
            "deps_refused": "",
            "deps_refused_findings": [],
            "wash_checked": False,
            "wash_reason": "",
            "wash_actor": "",
            "proof_mode": "",
            "proof_registered": False,
            "proof_rewritten": False,
            "proof_sha256": "",
            "proof_label": "",
            "proof_section_hashes": {},
            "manuscript_migrated": False,
            "refusal": {
                "kind": kind,
                "streak": 1,
                "problems": list(problems),
                "next_step": next_step,
                "manuscript_id": manuscript_id,
                "manuscript_path": rel,
                "on_disk": on_disk,
                "proposition_form": dict(form),
            },
            "waiting_on": [],
            "new_subgoals": [],
        }


    def _registration_form_gate(self, *, proposition: str, kind: str, body: str,
                                label: str,
                                form_reading: Mapping[str, Any] | None = None,
                                ) -> Mapping[str, Any]:
        """登记那一步的形态闸回调（判据只有一处：`Secretary.judge_proposition_form`）。

        ## 递哪一段字节（2026-11-13，W1 真机缺陷）

        递的是 `proposition` —— 也就是稿上 `## 命题` 那一节的逐字字节，不是 `full`。
        改前递 `full`（= 命题 + 可检验形式 + 「显式声明的前提：…」），于是闸判的、
        B 收录时读的、F 写进盘的是两段不同的文字（真机 000002：判 977 字、写 311 字）
        ⇒ "判过了"证明不了"写下去的那一段合格"。

        ## 已经判过就复用（不重复花钱）

        `form_reading` 非空 ⇒ 这一轮的闸已经在写盘之前判过
        （`_proposition_form_precheck`）：登记用同一份读数，不再问第二次模型。
        判据仍是同一处实现；这一格只是"同一段字节不重复判"。
        """
        if form_reading is not None:
            return form_reading
        return self._proposition_form_gate(
            full=proposition, kind=kind, body=body, label=label)

    def _missing_proposition_refusal(self, *, row_now: Mapping[str, Any],
                                     manuscript_id: str,
                                     manuscript_received: Mapping[str, Any],
                                     body: str, cites: list[str]) -> dict:
        """写口 / 登记那一层的兜底：没有 `product.proposition` ⇒ 受控拒，一个字节不写。

        正常路径由 `_proposition_form_precheck` 在写盘之前拒（连模型都不问）；
        这里兜的是直调 `_hand_proof` 的那条路（测试 / 内部复用）。
        """
        from .. import refusals as _R

        return _R.refuse(
            PROPOSITION_MISSING, proposition_missing_why(),
            refused_kind=PROPOSITION_MISSING,
            statement_id=str(row_now.get("stmt_id") or ""), reused=False,
            promoted=False, manuscript_id=str(manuscript_id or ""),
            manuscript_received=dict(manuscript_received), proof_text=body,
            proof_attached=False,
            proposition_form={"checked": False, "well_formed": False,
                              "submittable": False,
                              "refused": PROPOSITION_MISSING,
                              "reason": proposition_missing_why(),
                              "problems": []},
            why=proposition_missing_why(), cites=cites, manuscript_path="")

    def _hand_proof(self, *, full: str, text: str, body: str, sid: str,
                    plan: Mapping[str, Any], manuscript_id: str = "",
                    sg: Mapping[str, Any] | None = None,
                    manuscript_text: str, manuscript_received: dict[str, Any],
                    cites: list[str], tier: Mapping[str, Any],
                    dependency_rows: list | None = None,
                    existing_row: Mapping[str, Any] | None = None,
                    form_reading: Mapping[str, Any] | None = None,
                    proposition: str = "") -> dict:
        """把这一轮的「命题 + 证明」落成 / 更新 F 的手稿登记条目（不再交给 B 登记）。

        ## 业主 2026-11-07 的裁定（这就是本方法的全部职责）

        > 「要让注册命题和写证明两件事解耦，不然无法做到只一遍又一遍修改证明」
        > 「F侧反复修改一个命题的证明时要直接动那个命题所指手稿的 proof 板块」

        - 手稿登记里没有这个稿号的条目 ⇒ 登记：过 F 秘书的形态闸一次（写前闸已经判过的
          那一档复用 `form_reading`，同一段字节不重复判），
          落 `manuscripts/F/f-proof-<稿号>.md`（稿号由 `manuscriptids` 发，与命题号/计划号无关）；
        - 已有同 label 的条目 ⇒ 重写：只换 `## 证明` 那一节（顺手按 cites 重渲
          `## 依赖`），不涨 `proof_no`、正文 sha256 重算；不过闸、不登记、不新增
          statements 行（`## 命题` 那一节逐字节不动）；
        - 命题正文与登记条目不一致 ⇒ 受控拒 `proposition_text_changed`：这是新命题，
          或走「放弃 + 换号」—— 不许用挂证明改命题正文。

        ## 为什么不再调 `B.register_statement`（改前的形态）

        改前每一轮证明都走 B 的登记正路：形态闸 + 查重 + 洗定理名 + 五元位 + 依赖边，
        全是"登记"该做的事。于是"改一次证明"必然带上"再登记一次"——正是业主说的耦合。
        现在 statements 那一行仍由 B 在 V 签之后收录（既有认领路径），F 这一侧只做手稿登记。

        `kind` 按内容如实落（`sg.kind` 优先，其次在册那一行，最后 `conjecture`）：
        F 登记一条引理 ⇒ 手稿头 `- 命题类型：lemma` ⇒ B 收录时按它落 `kind=lemma`
        （否则"引理"永远当不成 `salvaged` 引用的那一档）。
        """
        from .. import proofregistry as _PR
        from .. import manuscriptform as _MF
        from .. import refusals as _R

        row_now = dict(existing_row or {})
        plan_id = str(plan.get("plan_id") or "")
        label = f"F 攻坚 {plan_id} 子目标 {sid}"
        subgoal = dict(sg or {})
        #: 稿上 `## 命题` 那一节的字节 —— 唯一算式在 `agent_f/manuscript.py::proposition_text`
        #: （2026-11-13 业主裁定 B：只认 `product.proposition`，没有回退算式）。
        proposition = proposition_text(proposition)
        if not proposition:
            return self._missing_proposition_refusal(
                row_now=row_now, manuscript_id=manuscript_id,
                manuscript_received=manuscript_received, body=body, cites=cites)
        kind_now = str(subgoal.get("kind") or row_now.get("kind") or "conjecture") or "conjecture"
        stmt_id = str(row_now.get("stmt_id") or "")
        root = self.cfg.get("workspace_root") or getattr(self.store, "root", "") or "."
        # 写盘前把实例身份补一次（这条路的 ARTIFACTS 行由 `author=self.actor` 落）。
        self._refresh_identity()

        # ---- 空稿号必须在这里补上（2026-11-10 第三刀，判据 a/b）---------------------
        #
        # 现场：`_hand_proof(..., manuscript_id="")` 把空号原样递给
        # `proofregistry.register_or_rewrite(manuscript_id="")`，而后者保留着老盘的读兼容
        # 分支（`manuscriptform.name_reading` 在"没有稿号、有 plan_id"时拼
        # `f-proof-plan-<计划号>.md`）⇒ F 的新写路径落成的是计划名。
        # 那是读老盘的兼容面，不是 F 的新写口径（业主 2026-11-10：「F 的稿自己维护一套
        # 号源，不依赖命题号和计划号」）。
        #
        # 所以 F 这一侧在这里就把号补上，三个来源按次序取（读数是 `manuscript_id_source`）：
        # ① 调用方给了号 ⇒ 原样用（"given"）；
        # ② 这个子目标已经有稿 ⇒ 沿用同一个号（"subgoal"）：先看 B 收录时记在
        #    `statements` 行上的 `manuscript_id`，再看计划 history 里上一轮落稿的路径
        #    （与 `_resolve_manuscript_id` 同一个判据；改证明不换稿）；
        # ③ 都没有 ⇒ 向 F 自己的号源要一个（"allocated"）。
        # 补完之后递给 `register_or_rewrite` 的 `manuscript_id` 永远非空 ⇒ 路径只由
        # `manuscriptids.canonical_rel` 决定（`manuscripts/F/f-proof-<稿号>.md`），
        # 计划名那一支在 F 的新写路径上不可达。
        from .. import manuscriptids as _MID_HAND

        mid = str(manuscript_id or "").strip()
        if mid:
            mid_source = "given"
        else:
            mid_source = ""
            _row_mid = str(row_now.get("manuscript_id") or "").strip()
            if _MID_HAND.is_manuscript_id(_row_mid):
                mid, mid_source = _row_mid, "subgoal"
            else:
                mid = self._subgoal_manuscript_id(plan=plan, sid=sid)
                if mid:
                    mid_source = "subgoal"
            if not mid:
                mid = _MID_HAND.next_manuscript_id(root)
                # 号源理论上受控抛 / 给号；给不出号就不谎称"这次新取的"（读数要能
                # 分开"发了号"与"号没发出来"）。
                mid_source = "allocated" if mid else ""

        # ---- 2026-11-11（业主裁定 ②）：已拿签的那一份只读 -------------------------
        #
        # 这一格就是"`attack.step(product=…)` 重交同一稿号"那条写口：①②③ 里第 ② 档
        # （subgoal）会沿用子目标已有的稿号，于是这一笔是在就地重写那份稿。若那份
        # 稿已经拿签（V 的颁发表里有它），这一笔就是"改一份只读的稿"⇒ 受控拒，
        # 拒信与 `fs.write` / `fs.edit` 那一侧同源（`manuscriptfreeze`，逐字同一句）。
        if mid:
            from .. import manuscriptfreeze as _FZ

            _frozen_rel = _MID_HAND.canonical_rel(mid)
            _frozen = _FZ.freeze_reading(root, _frozen_rel)
            if _frozen.get("frozen"):
                return _R.refuse(
                    _FZ.MANUSCRIPT_FROZEN, str(_frozen.get("message") or ""),
                    refused_kind=_FZ.MANUSCRIPT_FROZEN,
                    manuscript_id=mid, manuscript_path=_frozen_rel,
                    manuscript_received=manuscript_received,
                    proof_text=body, proof_attached=False,
                    freeze=dict(_frozen))

        def _gate(**_kw: Any) -> Mapping[str, Any]:
            return self._registration_form_gate(
                proposition=proposition, kind=kind_now, body=body, label=label,
                form_reading=form_reading)

        # ---- 交接面只有两样：F 的稿号 ＋ 正文（2026-11-10 第二刀，业主裁定）--------
        #
        # 裁定逐字：「对于 F 侧，在实现方面彻底通畅（你亲自拿着跑跑通）后，撤去所有有关
        # 对某个给定命题号进行攻坚或写证明的逻辑。」
        #
        # 改前这一笔还递 `statement_id=stmt_id`：它只在"同一命题的第二版证明"那一档有值
        # （`row_now` 命中一条在册行时），作用是让 `proofregistry` 把稿头的
        # `- 命题号：` 那行改写成真号。于是 F 的写证明路径上又出现了一个"命题号输入"——
        # 而稿名、归属、签的落点都已经只认稿号了，这一个输入只剩"把号写进别人的稿头"。
        # 现在不递：`manuscript_id` 是这一份稿的身份，正文 sha 由 `register_or_rewrite`
        # 自己按 `proof_text` 现算（它返回的 `sha256` 就是交接面另一半）。
        # 稿头那一行于是如实写「还没落号」—— F 的稿本来就没有命题号（B 收录时现取）。
        # ---- 2026-11-13（统一开稿四步）：第一次登记只读盘上那一份，不重渲正文 --------
        #
        # 业主裁定：「拿到稿号以后慢慢 edit」。第一次登记若拿"现渲的那一份"当底稿，
        # 就会把模型用 `fs.edit` 改过的 `## 证明` / `## 依赖` 覆盖回渲染结果 —— 那是
        # 「一次成稿」的最后一条后门。所以这一档先读盘：`template` 与 `proof_text` 都取
        # 盘上那一份（`## 证明` 逐字），登记只补头部元信息（正文 sha / 命题指纹 / 版本），
        # 正文一个字节不动。
        #
        # 只对「第一次登记」生效（`read_entry` 说还没有登记条目）：
        #   · 已有登记条目 ⇒ 这一笔是重写证明（`mode=rewritten`），换 `## 证明` 那一节
        #     是它的职责（业主 2026-11-07「反复修改证明时直接动那个命题所指手稿的
        #     proof 板块」）；拿盘上那份去"重写"会让产品里的新正文永远落不了盘；
        #   · 盘上没有 / 读不出来 ⇒ 沿用调用方给的那一份（直调 `_hand_proof` 的旧路）；
        #   · 盘上有、但 `## 命题` 与这一轮判过的那一段不同 ⇒ 受控拒
        #     `proposition_text_changed`（改命题等于换一条定理，要重新过形态闸 / 换号）；
        #   · 盘上有、命题一致、`## 证明` 还空 ⇒ 受控拒 `proof_manuscript_empty`
        #     （骨架还没写正文：登记不是"替它把正文写完"）。
        from .. import depsection as _DS_REG

        _entry_now = _PR.read_entry(root, family=_MF.FAMILY_F, manuscript_id=mid) if mid \
            else {"checked": True, "entry": {}}
        _first_registration = not bool((_entry_now.get("entry") or {}).get("checked"))
        disk_text = ""
        disk_rel = _MID_HAND.canonical_rel(mid) if mid else ""
        if _first_registration and disk_rel:
            try:
                disk_text = (Path(str(root or ".")) / disk_rel).read_text(
                    encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                disk_text = ""
        if _first_registration and disk_text.strip():
            disk_prop = _DS_REG.statement_body(disk_text).strip()
            if disk_prop and disk_prop != str(proposition or "").strip():
                return _R.refuse(
                    "proposition_text_changed",
                    ("盘上那一份的 `## 命题` 与这一轮判过的那一段不同 ⇒ 受控拒："
                     "改命题不是改证明（它要重新过形态闸、也换一份稿），"
                     "不要用 edit 把命题换掉再登记"),
                    refused_kind="proposition_text_changed",
                    statement_id=stmt_id, reused=bool(row_now), promoted=False,
                    manuscript_id=mid, manuscript_received=manuscript_received,
                    proof_text=body, proof_attached=False,
                    proposition_form=dict(form_reading or {}),
                    why="盘上 `## 命题` 与判过的那一段不同",
                    cites=cites, manuscript_path=disk_rel)
            template_now = disk_text
            proof_now = _DS_REG.proof_body(disk_text).strip("\n")
            if not proof_now.strip():
                # 盘上那一份还没有证明正文（骨架）⇒ 这一笔没有可登记的正文。
                return _R.refuse(
                    "proof_manuscript_empty",
                    ("盘上那一份的 `## 证明` 还是空的（骨架）⇒ 先写证明再登记；"
                     "这一笔没有登记，也没有送审"),
                    refused_kind="proof_manuscript_empty",
                    statement_id=stmt_id, reused=bool(row_now), promoted=False,
                    manuscript_id=mid, manuscript_received=manuscript_received,
                    proof_text="", proof_attached=False,
                    proposition_form=dict(form_reading or {}),
                    why="盘上 `## 证明` 为空", cites=cites, manuscript_path=disk_rel)
        else:
            template_now = str(manuscript_text or "")
            proof_now = str(body or "")
        _ident_now = self._refresh_identity()
        got = _PR.register_or_rewrite(
            root, family=_MF.FAMILY_F, label=label, proposition=proposition,
            proof_text=proof_now, dependency_rows=list(dependency_rows or []),
            plan_id=plan_id, sid=sid, title=text,
            manuscript_id=mid,
            kind=kind_now, template=template_now, gate=_gate,
            # `author` 是既有形参（此前无人用）：`register_or_rewrite` 拿它当
            # `ARTIFACTS.jsonl` 的 producer（K1/K2），不再新增形参、不抬体量基线。
            author=str(self.actor or ""),
            # K5：占用登记要带实例与台账号（重写支按它核"是不是我的稿"）。
            task_id=str(_ident_now.get("task_id") or ""),
            instance=str(_ident_now.get("instance") or ""),
            instance_code=str(_ident_now.get("instance_code") or ""),
            store=self.store,
            identity=_ident_now)
        refused_kind = str(got.get("refused") or "")
        if not got.get("ok"):
            why = str(got.get("why") or "手稿登记没成")
            return _R.refuse(
                refused_kind or "proof_manuscript_refused", why,
                refused_kind=refused_kind or "proof_manuscript_refused",
                statement_id=stmt_id, reused=bool(row_now), promoted=False,
                manuscript_received=manuscript_received, proof_text=body,
                proof_attached=False, proposition_form=dict(got.get("gate") or {}),
                proof_manuscript_gate=dict(got.get("gate") or {}), why=why, cites=cites,
                manuscript_path=str(got.get("manuscript_path") or ""))

        reused = bool(row_now)
        mode = str(got.get("mode") or "")
        landed: dict[str, Any] = dict(row_now)
        if stmt_id:
            # 按号定位走查口（口径一）；读不到就用传进来那一份（`row_now`）。
            by_id = SL.by_id(self.store, stmt_id=stmt_id)
            if by_id["checked"] and by_id["found"]:
                landed = dict(by_id["row"])
            else:
                landed = dict(row_now)
        judge_note = ""
        if stmt_id and not reused:
            # 非平凡度：与 B 的循环在 `own.register_statement` 那一笔做的同一步
            # （`Secretary.judge_statement`，NT2 判/落拆段）。
            judge_note = self._judge_nontriviality(
                full=full, text=text, body=body, stmt_id=stmt_id)
        form = dict(got.get("gate") or {})
        if not form:
            # 重写那一档：闸一次都没跑，读数必须说清"没跑"而不是留空（空 = 没查成）。
            form = {"ran": False, "checked": False, "submittable": True,
                    "refused": "", "problems": [],
                    "reason": ("这一条已经在手稿登记里 ⇒ 重写证明不过形态闸"
                               "（改证明不需要重新登记）")}
        return {"ok": True, "statement_id": stmt_id, "reused": reused, "promoted": False,
                "evidence_kind": str(landed.get("evidence_kind") or tier.get("kind") or ""),
                "tier_why": str(tier.get("why") or ""), "row": landed,
                "handoff_reading": {}, "nontriviality_note": judge_note,
                "manuscript_received": manuscript_received, "why": "", "cites": cites,
                "proof_text": body, "proof_attached": True, "proof_refusal": {},
                "proposition_form": form,
                # ---- 手稿登记那一笔的读数（判据 a/c/d/i 就照这几格读） --------------
                "proof_registered": mode == "registered",
                "proof_rewritten": mode == "rewritten",
                "proof_mode": mode,
                "proof_label": label,
                "manuscript_id": str(got.get("manuscript_id") or mid),
                #: 这个稿号是这一笔从哪来的（判据 a/b 的读数）：
                #: `given` = 调用方给的 / `subgoal` = 沿用这个子目标已有的稿 /
                #: `allocated` = 这次向 F 自己的号源新取的。空号在这里已经被补上，
                #: 所以 F 的新写路径不会落到 `f-proof-plan-*` 那一支（老盘只读兼容）。
                "manuscript_id_source": mid_source,
                "manuscript_id_source_reading": (
                    "调用方给的" if mid_source == "given"
                    else "沿用子目标的" if mid_source == "subgoal"
                    else "这次新取的" if mid_source == "allocated" else ""),
                # 2026-11-11 业主裁定：`proof_no` 在手稿产出侧退役 —— 这一笔的读数不再带
                # 它（一个稿号一份文件，身份是稿号 + `proof_sha256`）。
                "proof_sha256": str(got.get("sha256") or ""),
                "manuscript_path": str(got.get("manuscript_path") or ""),
                "manuscript_migrated": bool(got.get("migrated")),
                "deps_rows": [dict(x) for x in (got.get("deps_rows") or [])],
                "section_hashes": dict(got.get("section_hashes") or {})}

    # ------------------------------------------------------ 送审与「V 签」读数
    #
    # 业主 2026-11-02（逐字）：「重点是要F侧拿V签，拿到V签F才能交差」。
    #
    # 改前这一层没有「签」这一格：`_proof_outlet` 交完 B 的登记就结束了，
    # `next_step` 那句「交 V 复核这一段论证」只是台账上的一句话 —— 83 的定格读数
    # 就是现场（F 写的五份证明一份都没签，而每一趟都照样回 progress）。
    # 现在这一方法只做一件事：回读签（四档：已签 / 待签 / 未通过 / 没查成），
    # 判据全部在 `verifications` / `vsigns` 那一层，本方法一个字节都不写盘。
    #
    # ---- 2026-11-02 第二版：送审不在这里做（业主：「F 不是直接能派 V 吗」）----
    #
    # 改前一版这一格是「进程内调 `AgentV.verify_proof` 代送」—— 那绕开了派活面
    # （`framework_summon`，`F -> V` 的边在，83 真机派过 17 次）。业主否掉了那种做法：
    # 送审是 F 自己的动作（下一步 `next_step_hint` 明写怎么派），这一层只负责
    # "现在有没有签"这一个读数。
    def _read_sign(self, *, statement_id: str, proof_text: str,
                   proof_no: Any = 1, manuscript_path: str = "") -> dict:
        """回读这一份证明的 V 签（纯读）；返回 `{reading, hint}`。

        ## `statement_id` 在这里只是「读哪一本台账」的定位，不是送审输入

        2026-11-10 第二刀（业主裁定「撤去所有有关对某个给定命题号进行攻坚或写证明的
        逻辑」）：这一层仍然要号 —— 因为已收录之后的签落在
        `verifications/<命题号>.jsonl` 里（那是 V 的台账，读它必须点名问哪一条）。
        但它不进交出去的那一份：`next_step_hint` 不再收它，F 派 V 时点的只有
        手稿路径（下面那一句），所以"送审时偷偷带号"在结构上没有入口。
        判据：`tests/test_f_does_not_work_for_a_statement_number.py` 的 b。
        """
        from . import vsign as _VS

        plan_paths: list[str] = []
        try:
            from .. import depsection as _DS

            # 2026-11-28（业主裁定）：不再按命题号拼 `f-proof-<命题号>.md` ——
            # 命题号与稿号是两套号。调用方点名的稿路径（F 自己的稿号）优先；
            # 计划名那一档是历史兼容（计划不拥有稿件）。
            plan_paths = list(_DS.manuscript_relpaths(
                plan_id=str(self.cfg.get("plan_id") or "")))
        except Exception:  # noqa: BLE001 - 定位不到手稿 ⇒ 只少读一处，不许带走这一轮
            plan_paths = []
        #: 这一轮自己那一份稿（F 的稿号）必须是候选之一：它不按命题号也不按计划号命名，
        #: 只靠上面的约定名找不到它。
        _mp = str(manuscript_path or "")
        if not _mp and statement_id:
            # 2026-11-28（业主裁定）：没点名时从这一条命题行自己记着的稿找
            # （`manuscript_id` → `manuscripts/F/f-proof-<稿号>.md`），不按命题号拼。
            try:
                _mp = str(self._output_body(
                    str(statement_id),
                    plan_id=str(self.cfg.get("plan_id") or "")).get("manuscript") or "")
            except Exception:  # noqa: BLE001 —— 找不到只是少一处候选
                _mp = ""
        if _mp and _mp not in plan_paths:
            plan_paths.insert(0, _mp)
        try:
            reading = _VS.delivery_reading(
                self.store.root, statement_id=statement_id, proof_text=proof_text,
                proof_no=proof_no, manuscript_paths=tuple(plan_paths))
        except Exception as exc:  # noqa: BLE001 - 读签这一格坏了不许带走这一轮
            reading = {"state": _VS.STATE_UNKNOWN, "label": "没查成",
                       "delivered": False, "checked": False,
                       "why": f"读签这一格没跑成（{type(exc).__name__}: {exc}）"}
        return {"reading": reading,
                "hint": _VS.next_step_hint(reading,
                                           manuscript_paths=tuple(plan_paths))}

    # ------------------------------------------------------ 交差读数：按条，不是按这一轮
    #
    # 业主 2026-11-02（逐字，`draft/179` §二之三）：
    #   「一个F可以产出多条成果，不要暗示它一拿到一条定理的证明就交差。
    #     F具体是否收工靠它自己评判：是否全面研究了D交给它的攻坚任务、是否尽力做出了
    #     足够多的成果（也可以是没成果）、即使没完成原定任务，是否产出了一些小的阶段性成果」
    #
    # 改前这一层只有 `_read_sign`：它读的是「这一轮那一份」证明的签。于是三条成果只签了
    # 一条也读成 `delivered=True`（"有一个签"被读成交差完成），而"研究了、0 条成果"
    # 根本没有能读的格。逐条的判据在 `agent_f/delivery.py`（纯函数，不读盘）；
    # 这里只负责"每一条成果的现行正文与签"这一层读盘，再把两者接起来。
    def _statement_row(self, statement_id: str) -> dict:
        """`statements` 里那一行（读不到 ⇒ 空表 + 一句实话，不当成"没有这条"）。"""
        sid = str(statement_id or "").strip()
        if not sid:
            return {}
        # 按号定位走查口（口径一）；读不到就如实说，不据此判"没签"。
        by_id = SL.by_id(self.store, stmt_id=sid)
        if not by_id["checked"]:
            err = by_id.get("error") or {}
            self._log(f"statements 读不到（找 stmt:{sid}）："
                      f"{err.get('type', '?')}: {err.get('message', '?')}")
            return {}
        return by_id["row"] if by_id["found"] else {}

    def _output_body(self, statement_id: str, plan_id: str = "") -> dict:
        """这一条成果的「现行正文」（签盖的就是它）与手稿落点。

        次序：① `statements.manuscript_id` 指的那份手稿（`manuscripts/F/f-proof-<稿号>.md`，框架发布的那一份）
        → ② `statements` 行的 `proof_text` → ③ 行里 `proofs` 清单的最后一份。
        三条都读不到 ⇒ `text=""`，签那一格会读成「没查成」（不是「待签」）。
        """
        from .. import depsection as _DS

        sid = str(statement_id or "").strip()
        ids = (sid,) if sid else ()
        row = self._statement_row(sid)
        #: 这一行记着它属于哪一份稿（`manuscript_id`，F 自己的稿号）：稿名与命题号不再
        #: 绑定 ⇒ 按命题号拼出来的 `f-proof-<号>.md` 指不到它。这一格是唯一回找口。
        from .. import manuscriptids as _MID_BODY

        _mid_path = _MID_BODY.canonical_rel(str(row.get("manuscript_id") or "")) if row else ""
        paths = tuple(_DS.manuscript_relpaths(statement_ids=ids,
                                              plan_id=str(plan_id or "")))
        try:
            got = _DS.read_manuscript(self.store.root, statement_ids=ids,
                                      plan_id=str(plan_id or ""),
                                      manuscript_paths=((_mid_path,) if _mid_path else ()))
        except Exception as exc:  # noqa: BLE001 - 找稿这一层坏了 ⇒ 退到台账，不带走这一趟
            got = {"checked": False, "source": _DS.SOURCE_NONE, "text": "", "path": "",
                   "why": f"按约定路径找手稿没跑成（{type(exc).__name__}: {exc}）"}
        text = ""
        #: 2026-11-09（D4）：稿里 `## 证明` 的三态读数（present / absent）跟着返回值走。
        #: 缺节时下面按既有优先级退到台账（那是另一个来源，不是拿稿里别的块顶替）；
        #: 但"稿在盘上、缺这一节"这件事必须看得见，不许被读成"稿的证明正文是空的"。
        manuscript_proof: dict = {}
        if str(got.get("source") or "") == _DS.SOURCE_DISK and got.get("text"):
            # 与 V 签字时用的是同一把尺（`vsigns.manuscript_proof_body`：
            # `proof_body` 去掉首尾换行）—— 自己另写一遍 `.strip()` 就会让 sha 对不上，
            # 于是"签在盘上、读数说没签"（正是这一批要防的那种假读数）。
            from .. import vsigns as _VS

            manuscript_proof = _DS.proof_body_reading(str(got.get("text") or ""))
            text = _VS.manuscript_proof_body(str(got.get("text") or ""))
        if not text.strip():
            text = str(row.get("proof_text") or "")
        if not text.strip():
            proofs = row.get("proofs") or []
            if proofs:
                text = str((dict(proofs[-1]) or {}).get("text") or "")
        return {"text": text, "paths": paths,
                "source": str(got.get("source") or ""),
                "manuscript": str(got.get("path") or ""),
                "manuscript_proof": dict(manuscript_proof),
                "statement": row,
                "why": str(got.get("why") or "")}

    def _manuscript_outputs_reading(self, plan: Mapping[str, Any], *,
                                    current: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """稿产出读数的三态版：`{checked, outputs, why}`。

        2026-12-16（role-fghv #5）：`scan_registered` 有 `checked=False` 档（目录列不出 /
        产物台账读不出），而「没查成」不许折成「没有这种成果」。读不成时 `checked=False`
        + `why`，由 `_delivery_reading` 把交差读数标成没查成，让 `_finish_gate` 走
        `delivery.py::unfinished_manuscripts` 的「说不出完工 ⇒ 不许关计划」既有分支。
        """
        from . import delivery as _DL
        from . import pending as _FP

        row = dict(plan or {})
        history = [dict(h) for h in (row.get("history") or ())
                   if isinstance(h, Mapping)]
        wanted: list[dict[str, Any]] = []
        for h in history:
            if str(h.get("statement_id") or "").strip():
                continue          # 有命题号 ⇒ 已经由 `outputs_of` 那一支读
            rel = str(h.get("manuscript_path") or "").strip()
            mid = str(h.get("manuscript_id") or "").strip()
            if not rel and not mid:
                continue
            wanted.append({"manuscript_path": rel, "manuscript_id": mid,
                           "round": h.get("round"), "subgoal": h.get("sid")})
        cur = dict(current or {})
        cur_rel = str(cur.get("manuscript") or "").strip()
        cur_mid = str(cur.get("manuscript_id") or "").strip()
        if (cur_rel or cur_mid) and not str(cur.get("statement_id") or "").strip():
            wanted.append({"manuscript_path": cur_rel, "manuscript_id": cur_mid,
                           "round": cur.get("round"), "subgoal": cur.get("subgoal"),
                           "reading": cur.get("reading")})
        if not wanted:
            return {"checked": True, "outputs": [], "why": ""}
        root = self.cfg.get("workspace_root") or getattr(self.store, "root", "") or "."
        try:
            # 只扫 F 自己那一族：`scan_registered` 的缺省面是三族（F / E / B），而这一支
            # 要回答的是"这一条计划写的稿登记了没有"—— 别的族的稿由各自的产出者自己
            # 负责（业主 2026-11-18「谁写稿，谁就对稿负责」）。
            scan = dict(_FP.scan_registered(root, family="f-proof"))
        except Exception as exc:  # noqa: BLE001 —— 扫不成是「没查成」，不是「没有这种成果」
            return {"checked": False, "outputs": [], "why": (
                f"已登记稿扫描没查成（{type(exc).__name__}: {exc}）"
                " ⇒ 这一支有没有已登记未签的稿没查出来（不是「没有」）")}
        if not scan.get("checked"):
            return {"checked": False, "outputs": [], "why": (
                "已登记稿扫描没查成（"
                + str(scan.get("why") or "没有理由")
                + "）⇒ 这一支有没有已登记未签的稿没查出来（不是「没有」）")}
        by_path = {str(r.get("manuscript") or ""): r for r in (scan.get("rows") or [])}
        by_mid = {str(r.get("manuscript_id") or ""): r for r in (scan.get("rows") or [])}
        out: list[dict[str, Any]] = []
        seen: set[str] = set()
        for item in wanted:
            rel = str(item.get("manuscript_path") or "")
            mid = str(item.get("manuscript_id") or "")
            hit = by_path.get(rel) or by_mid.get(mid)
            if hit is None:
                continue          # 盘上不是登记条目（草稿）⇒ 不算「等签的成果」
            key = str(hit.get("manuscript") or "")
            if key in seen:
                continue
            seen.add(key)
            got = _FP.manuscript_reading(root, hit, reading=item.get("reading"))
            abandoned = _DL.abandoned_of({})
            out.append({
                "statement_id": "", "manuscript_id": str(got.get("manuscript_id") or ""),
                "output_id": (f"mss:{got.get('manuscript_id')!s}"
                              if got.get("manuscript_id")
                              else str(got.get("manuscript") or "")),
                "manuscript": str(got.get("manuscript") or ""),
                "manuscript_id_source": "history",
                "round": item.get("round"), "subgoal": str(item.get("subgoal") or ""),
                "action": "proof", "submissions": 1,
                "statement": {}, "abandoned": abandoned,
                "abandoned_at": "", "abandoned_why": "",
                "abandoned_problems": [],
                "state": str(got.get("state") or ""),
                "label": str(got.get("state_label") or got.get("label") or ""),
                "signed": bool(got.get("signed")),
                "channel": "", "sha": str(got.get("sha") or ""),
                "why": str(got.get("why") or ""),
                "next_action": dict(got.get("next_action") or {}),
            })
        return {"checked": True, "outputs": out, "why": ""}

    def _delivery_reading(self, plan: Mapping[str, Any], *, current: Mapping[str, Any] | None = None,
                          assessment: Any = None) -> dict:
        """逐条交差读数（读盘：每一条成果各自读一次签，再交给 `delivery.delivery_summary` 汇总）。

        `current` 是"这一轮刚产出的那一条"（`_apply_round` 在 `step` 把它追加进 history
        之前就要读数）：`{statement_id, reading, proof_text, manuscript, round, subgoal}`。
        同一号在 history 里已有旧读数时，以 `current` 这一份为准（它是最新的签）。

        「成果」不只认 `statement_id`：history 里没有命题号、但稿已登记的那一份由
        :meth:`_manuscript_outputs_reading` 补进来（INV7：B 的收录在 V 签之后）。
        """
        from . import delivery as _DL

        row = dict(plan or {})
        history = [dict(h) for h in (row.get("history") or []) if isinstance(h, Mapping)]
        plan_id = str(row.get("plan_id") or self.cfg.get("plan_id") or "")
        found = _DL.outputs_of(history)
        cur = dict(current or {})
        cur_sid = str(cur.get("statement_id") or "").strip()
        if cur_sid and not any(str(o.get("statement_id")) == cur_sid for o in found):
            found.append({"statement_id": cur_sid,
                          "round": int(cur.get("round") or 0),
                          "subgoal": str(cur.get("subgoal") or ""),
                          "action": str(cur.get("action") or ""), "submissions": 1})
        outputs: list[dict[str, Any]] = []
        represented: set[str] = set()
        for out in found:
            sid = str(out.get("statement_id") or "")
            if cur_sid and sid == cur_sid and cur.get("reading") is not None:
                reading = dict(cur.get("reading") or {})
                manuscript = str(cur.get("manuscript") or "")
                statement = self._statement_row(sid)
            else:
                body = self._output_body(sid, plan_id=plan_id)
                manuscript = str(body.get("manuscript") or "")
                got = self._read_sign(statement_id=sid,
                                      proof_text=str(body.get("text") or ""),
                                      manuscript_path=manuscript)
                reading = dict(got.get("reading") or {})
                statement = dict(body.get("statement") or {})
            # 明确放弃的那一条不再算「未签」（业主：也可以选择放弃那些命题）。
            abandoned = _DL.abandoned_of(statement)
            outputs.append({**out, "statement_id": sid, "manuscript": manuscript,
                            "statement": statement,
                            "abandoned": abandoned,
                            "abandoned_at": str(abandoned.get("at") or ""),
                            "abandoned_why": str(abandoned.get("why") or ""),
                            "abandoned_problems": list(abandoned.get("problems") or []),
                            "state": str(reading.get("state") or ""),
                            "label": str(reading.get("label") or ""),
                            "signed": bool(reading.get("delivered")),
                            "channel": str(reading.get("channel") or ""),
                            "sha": str(reading.get("sha") or ""),
                            "why": str(reading.get("why") or "")})
            if manuscript:
                represented.add(str(manuscript))
        # ---- INV7：已登记、还没有命题号的稿也是一份成果（同一份稿不许数两遍）。
        _manuscripts = self._manuscript_outputs_reading(plan, current=cur)
        for one in _manuscripts.get("outputs") or []:
            if str(one.get("manuscript") or "") in represented:
                continue
            outputs.append(one)
        if assessment is None:
            # 没有新的一轮时（`F.status` / 收工门读它）：取最近一轮 F 自己写的自评。
            for h in reversed(history):
                if h.get("self_assessment"):
                    assessment = h.get("self_assessment")
                    break
        summary = _DL.delivery_summary(outputs=outputs, history=history,
                           subgoals=[dict(s) for s in (row.get("subgoals") or [])],
                           rounds=int(row.get("rounds") or 0),
                           self_assessment=assessment)
        if not _manuscripts.get("checked"):
            # 三态：这一支没查成 ⇒ 整份交差读数不许冒充「查过了没有」。
            # `_finish_gate` / `unfinished_manuscripts` 只认 `checked`（delivery.py）。
            _why = str(_manuscripts.get("why") or "已登记稿那一支没查成")
            summary["checked"] = False
            summary["coverage_why"] = (
                (str(summary.get("coverage_why") or "") + "；" + _why).strip("；"))
            summary["why"] = (
                (str(summary.get("why") or "") + "；" + _why).strip("；"))
            summary["close_problems"] = list(summary.get("close_problems") or []) + [
                f"⚠️ {_why}（这份交差读数不是「查过了没有」）"]
        return summary

    def delivery_reading(self, plan: str | Mapping[str, Any]) -> dict:
        """一个计划的逐条交差读数（`plan` 可以是 `plan_id`，也可以是那一行）。

        这是 F 的"交没交差"的唯一机器读数：键与判据见 `agent_f/delivery.py`。
        读不到计划 ⇒ `checked=False`（「没查成」，不是"没有成果"）。
        """
        from . import delivery as _DL

        if isinstance(plan, Mapping):
            return self._delivery_reading(plan)
        pid = str(plan or "").strip()
        row = self._plan_row(pid) if pid else None
        if row is None:
            return _DL.empty_reading(
                f"计划 {pid!r} 不在册 ⇒ 交差读数没查成（不是「没有成果」）")
        return self._delivery_reading(row)

    def _judge_nontriviality(self, *, full: str, text: str, body: str,
                             stmt_id: str = "", path_group: int = 1) -> str:
        """让 B 的秘书判一次非平凡度并落行；返回空串 = 判了，非空 = 没落成的原因。

        这一步不能省：`out/secretary/nontriviality.jsonl` 的那一行要由
        `Secretary.record_nontriviality` 追加 —— 判/落拆段（NT2，2026-11-15）之后
        `judge_statement` 只判、不写盘，所以这里必须显式落。

        `stmt_id` 是刚登记下来的号（2026-10-26，D16）。`path_group`：F 这条路上
        `stmt_id and not reused` ⇒ 这是一条刚落的新命题，路径号必然是 1
        （`_record_statement_tx` 的新建档只可能分到 1；这里不是"猜"，是那一档的定义）。
        拿不到号的那一笔不落行，并如实回原因（不静默）。
        """
        try:
            from ..secretary import for_role_wired, _judged_body_sha

            sec = for_role_wired("B", root=self.store.root, store=self.store)
            if sec is None:
                return "B 的秘书不可达 ⇒ 非平凡度没判（账本里不会有这一行）"
            reading = sec.judge_statement(statement_full=full, statement=text,
                                          proof_text=body, stmt_id=stmt_id, task_id="")
            rec = sec.record_nontriviality(
                reading, stmt_id=stmt_id, path_group=int(path_group or 0),
                statement_full=full, judged_body_sha256=_judged_body_sha(full, body))
            tri = str(rec.get("tri") or "")
            if tri.startswith("unrecorded"):
                return (f"非平凡度判过但没落成（{rec.get('reason') or tri}）"
                        "—— 档位台账里不会有这一行")
        except Exception as exc:  # noqa: BLE001 - 判不了要说出来，不许静默当作判过了
            return f"非平凡度没判成（{type(exc).__name__}: {exc}）"
        return ""

    def _round_line(self, *, plan: Mapping[str, Any], round_no: int, kind: str,
                    product: Mapping[str, Any], status: str, basis: str,
                    next_step: str) -> str:
        """攻坚台账的一行（状态 / 依据 / 下一步 —— 与 policy 第 2 条同一个三段）。"""
        # 交进来的那一份可以不声明 `strategy`（那是框架那一轮的叙述栏，不是产物判据）；
        # 没声明就如实写"未声明"，不替它从九招里挑一个。
        return (f"- 第 {round_no} 轮（`{kind}`，{product.get('strategy') or '（未声明）'}）"
                f"状态：{status}｜依据：{basis}｜下一步：{next_step}")

    def _subgoal_manuscript_id(self, *, plan: Mapping[str, Any], sid: str) -> str:
        """这个子目标已经写过的那份稿的号（读计划 history；没有 ⇒ 空串）。

        判据只有一处：上一轮落稿时写进 history 的 `manuscript_path` 能被
        `vsigns.manuscript_id_of` 认出六位稿号。那是 F 自己的工作留痕（不是"计划拥有稿"），
        计划号不进稿名、也不决定稿号。

        调用点两处：`_resolve_manuscript_id`（proof 档先定这一轮写哪一份）与
        `_hand_proof`（登记 / 改写入口拿到空号时沿用子目标的号，而不是另发一个新号）。
        """
        from .. import manuscriptids as _MID

        want = str(sid or "").strip()
        for row in reversed([dict(h) for h in (plan.get("history") or [])
                             if isinstance(h, Mapping)]):
            if str(row.get("sid") or "") != want:
                continue
            rel = str(row.get("manuscript_path") or "")
            got = _VS_NAME.manuscript_id_of(rel) if rel else ""
            if _MID.is_manuscript_id(got):
                return str(got)
        return ""

    def _known_manuscript_id(self, *, plan: Mapping[str, Any], sid: str,
                             product: Mapping[str, Any]) -> str:
        """这一轮「已经有」的稿号（只读，绝不动号源）。

        次序：① 产物显式给了 `manuscript_id` ⇒ 用它；② 这个子目标在 history 里已经
        写过一份稿 ⇒ 沿用同一个稿号（改稿不换号）；③ 都没有 ⇒ 空串（这一轮是新稿；
        号要等形态闸放行之后才发）。

        ## 为什么把「发号」从这一格里拆出去（2026-11-13，统一开稿四步）

        业主裁定：「写命题 → 命题形式过审 → 拿稿号 → 写稿」。改前本方法在
        `_apply_round` 的 proof 档一开始就被调用，于是先发号、后过闸：闸判不过时号
        已经被消耗掉（`data/counters.json` 往前走了、盘上一份稿都没有）。新的生产
        路径用本方法 ＋ `_open_manuscript`：判过之后才向号源要号。
        """
        mid = str(product.get("manuscript_id") or "").strip()
        if mid:
            return mid
        return self._subgoal_manuscript_id(plan=plan, sid=sid)

    def _resolve_manuscript_id(self, *, plan: Mapping[str, Any], sid: str,
                               product: Mapping[str, Any]) -> str:
        """这一轮该写哪一份稿：F 自己的稿号（业主 2026-11-10：不靠命题号/计划号）。

        ①② 见 :meth:`_known_manuscript_id`（产物显式给的号 / 子目标已经写过的号）；
        ③ 都没有 ⇒ 向 :func:`manuscriptids.next_manuscript_id` 要一个新号。

        生产路径（`_apply_round` 的 proof 档）已改为「先问 `_known_manuscript_id`、
        过闸之后再发号」；本方法留着给直调方与既有判据，签名与返回值逐字不变。

        为什么能沿用 history：那条记录是 F 自己的工作留痕（`manuscript_path` 是上一轮
        落稿的路径），不是"计划拥有稿"—— 计划号不进稿名，也不决定稿号。
        """
        from .. import manuscriptids as _MID

        got = self._known_manuscript_id(plan=plan, sid=sid, product=product)
        if got:
            return got
        root = self.cfg.get("workspace_root") or getattr(self.store, "root", "") or "."
        return _MID.next_manuscript_id(root)

    def _apply_round(self, product: Mapping[str, Any], sg: Mapping[str, Any], *,
                     plan: Mapping[str, Any], owner: str) -> dict:
        """把一轮成形产物落成"这一轮做了什么"（受控四档 → 动作/状态/新子目标）。

        四档的落法逐条说清（`draft/39` §3.16）：
        - `reduction`：把新子目标挂进计划（号由框架发，见 `_next_sid`）⇒ `progress`；
        - `proof`：这一轮的论证进 `history` 的 `product_detail` ⇒ `progress`，
          但子目标不许因此 `closed`（FC-22：关闭要有 proof 级实验）；
        - `counterexample_request`：把 `script_spec` 变成一条 owner=E 的新子目标
          （下一轮 `_deploy_e` 会照它去跑实验）⇒ `progress`；
        - `dead_end`：如实 `blocked`（带受控理由）并 `in_flight`，不再自动重试它。
        """
        kind = str(product.get("product") or "")
        sid = str(sg.get("sid") or "")
        round_no = int(plan.get("rounds") or 0) + 1
        new_goals: list[dict[str, Any]] = []
        statement_id = ""
        #: 这一轮写的是 F 的哪一份稿（稿号；只有 `proof` 那一支有内容）。
        manuscript_id = ""
        outlet_note = ""
        #: 这一轮送审与 V 签的读数（只有 `proof` 那一支有内容）：见 `_read_sign`。
        v_sign: dict[str, Any] = {}
        #: 这一轮交给 B 登记的那一笔（只有 `proof` 那一支有内容）。
        outlet: dict[str, Any] = {}
        #: 这一轮的证明手稿（只有 `proof` 那一支有内容）：见 `_Manuscript.proof_manuscript`。
        #: 依赖台账不在这里写 —— 业主 2026-10-24 最终形态是"作者只写内容，B 读稿登记"。
        manuscript: dict[str, Any] = {}
        #: 这一轮是否真把稿登记 / 重写进了台账（只有 `proof` 那一支会把它置真）。
        #: 必须先钉成 False 再进四档分发：下面交差读数那一格（`_current` 的
        #: `elif (_landed and ...)`）在外面，而 reduction / counterexample_request /
        #: dead_end 三档根本不进 proof 分支 —— 不先钉就会 `UnboundLocalError`
        #: （Z3 全量实测：这一处把 F 的 12 条判据全打成红）。
        _landed = False
        #: 登记那一刻手上的稿（`_proof_outlet` 的读数；其它三档没有这一格）。
        received: dict[str, Any] = {}
        #: 秘书洗稿那一遍的读数（只有 `proof` 那一支有内容；打回那一档提前 return）。
        wash: dict[str, Any] = {}
        #: 这一轮被受控拒绝时的机器读数（`kind` / `streak` / `next_step`）——
        #: 它会随 history 落盘（`agent_f/step.py`），在 `attack.status` 的 `history_tail`
        #: 上看得见（2026-11-05：不许无声重试）。
        refusal: dict[str, Any] = {}
        if kind == "reduction":
            existing = list(plan.get("subgoals") or [])
            taken: list[str] = []
            for item in product.get("new_subgoals") or []:
                new_sid = self._next_sid(existing, taken)
                taken.append(new_sid)
                new_goals.append({"sid": new_sid, "text": str(item.get("goal") or ""),
                                  "owner": owner, "testable": str(item.get("testable") or ""),
                                  "status": "todo",
                                  # B 的归约子目标要继承父目标的 relation_ids/reason，
                                  # 否则 `_deploy_b` 会以「没有给 relation_ids」永久 no-op。
                                  **_AW.reduction_extra(sg, owner)})
            detail = (f"归约（{product.get('strategy') or '（未声明）'}）："
                      f"{product.get('why_strategy') or '（未声明）'}；"
                      f"新子目标 {[g['sid'] for g in new_goals]}（每条都带可检验形式）")
            evidence: list[str] = [g["sid"] for g in new_goals]
            status = "in_progress"
        elif kind == "proof":
            steps = product.get("steps") or []
            # ---- 死结 1 的修法（2026-10-26）：先写稿，后登记。
            #
            # 改前的次序是 `_proof_outlet` 在前、`proof_manuscript` 在后，而手稿按"已登记
            # 的命题号"命名 ⇒ 登记那一刻稿还没写 ⇒ 收方（B 读稿登记依赖面）永远读不到东西，
            # 那一份旧落点的 `reports/f-proof-*.md` 在真机上 0 份。现在两段：
            #   ① 先按 F 自己的稿号写一份（`manuscripts/F/f-proof-<稿号>.md`）：稿在盘上、
            #      正文在手上；改同一份稿沿用同一个稿号（`_resolve_manuscript_id`）；
            #   ② 收录拿到命题号时不改稿名（`publish_manuscript` 已停用改名）——
            #      命题号只落在 statements 行上。
            # 登记那一笔（`_proof_outlet`）收到的 `proof_manuscript` 就是①的正文 —— 于是
            # "登记那一刻手上有稿"是结构上的事实，不是时序上撞运气。
            #
            # 依赖台账仍不在这里写：业主 2026-10-24 最终形态是"作者只写内容，登记由收方
            # 读稿产生"（F 是作者，B 是收方），写盘失败不许静默（FC-21）。
            # 2026-11-13（统一开稿四步）：先只问「这一轮已经有哪份稿」，不发号。
            root = self.cfg.get("workspace_root") or getattr(self.store, "root", "") or "."
            manuscript_id = self._known_manuscript_id(plan=plan, sid=sid, product=product)
            # ---- 2026-11-13（W1 真机缺陷）：命题形态闸在写盘之前（唯一生产调用点）------
            #
            # 现场（`projects/octahedron-20261113`）：`reports/f-proof-000002.md` 的
            # `## 命题` 是修订说明；F 自己的秘书判过、判的是「不是命题」（台账
            # 12:28:39 那一行 `checked=True / well_formed=False`），可稿还是落了盘、
            # V 还是签了、B 收录时拒 ⇒ 签了却永远入不了台账，F 再落一版、白花钱。
            #
            # 根因是位置：改前这道闸只在登记那一步（`register_or_rewrite`）跑，而手稿在
            # 那一步之前已经由 `proof_manuscript` 写进盘（先写稿、后登记的既有次序）。
            # 现在同一道闸在写稿之前问一次：判不过 ⇒ 一个字节都不写、不登记、没有稿可送 V。
            # 判据本体没有第二份（`_proposition_form_precheck` → `_proposition_form_gate`
            # → `Secretary.judge_proposition_form`）；登记那一步会用同一段字节再问一次，
            # 命中秘书台账的缓存 ⇒ 不重复花钱。
            _form_reading, _refused_round = self._proposition_form_precheck(
                product=product, sg=sg, plan=plan, manuscript_id=manuscript_id)
            if _refused_round is not None:
                return _refused_round
            # ---- 2026-11-13（统一开稿四步）：过审之后才发号，并且只先落骨架 ----------
            #
            # 「写命题 → 命题形式过审 → 拿稿号 → 写稿（稿允许慢慢 edit，不必一次成稿）」。
            # 发号在闸之后 ⇒ 判不过时号源一个字节都不动（判据 `peek_manuscript_counter`
            # 不变）；落骨架在写正文之前 ⇒ 命题一过审就在盘上有身份，正文可以后来一次次
            # 填（`manuscriptopen.write_section` / `fs.edit`）。
            if not manuscript_id:
                try:
                    from .. import manuscriptids as _MID_OPEN

                    manuscript_id = str(_MID_OPEN.next_manuscript_id(root) or "")
                except Exception as exc:  # noqa: BLE001 —— 号发不出来要受控报，不是没号可用
                    return self._refused_round(
                        kind="manuscript_id_unavailable",
                        detail=("这一族的稿号发不出来（" + type(exc).__name__ + ": "
                                + str(exc) + "）⇒ 这一轮一个字节都没写、没有登记、"
                                "也没有送审；修好 `data/counters.json` 再跑一轮"),
                        problems=[f"{type(exc).__name__}: {exc}"],
                        next_step="修好 `data/counters.json`（号源）再跑一轮",
                        hint="号源坏了：先修计数器，再送审",
                        manuscript_id="", intended_path="",
                        form=dict(_form_reading or {}),
                        plan=plan, product=product, root=root)
            # 已拿签那一档不在开稿口判：它由写口受控拒（`manuscript_frozen`，那一段
            # 还要读 `statements.manuscript_id` 才能说清「这是哪一条命题的稿」）。
            # 开稿口只负责「还没有稿 / 稿还没签」的骨架。
            _skip_open = False
            if manuscript_id:
                try:
                    from .. import manuscriptfreeze as _FZ_OPEN

                    _skip_open = bool(_FZ_OPEN.freeze_reading(
                        root, self.manuscript_path(manuscript_id)).get("frozen"))
                except Exception:  # noqa: BLE001 —— 冻结读数读不出来时照常开（写口会拦）
                    _skip_open = False
            _opened: dict[str, Any] = {}
            if not _skip_open:
                _opened = self._open_manuscript(product=product, sg=sg, plan=plan,
                                                mid=manuscript_id,
                                                form_reading=_form_reading)
            if _opened and not _opened.get("ok"):
                return self._refused_round(
                    kind=str(_opened.get("refused")
                             or "manuscript_open_refused"),
                    detail=("开稿口没放行（" + str(_opened.get("refused") or "") + "）："
                            + str(_opened.get("why") or "")
                            + "。这一轮没有登记、也没有送审"),
                    problems=[str(x) for x in (_opened.get("problems") or [])
                              if str(x).strip()],
                    next_step=str(_opened.get("next_step")
                                  or "改好之后重跑一轮，再由你派 V 审这一份"),
                    hint="开稿口没放行：先改命题 / 修号源",
                    manuscript_id=str(_opened.get("manuscript_id") or manuscript_id),
                    intended_path=str(_opened.get("path") or ""),
                    form=dict(_opened.get("form") or {}),
                    plan=plan, product=product, root=root)
            try:
                manuscript = self.proof_manuscript(
                    product, sg=sg, plan=plan, manuscript_id=manuscript_id)
            except Exception as exc:  # noqa: BLE001 - 手稿没写成不该让这一轮崩掉
                manuscript = {"ok": False, "path": "", "text": "", "rows": [],
                              "preview": {}, "named_by": "manuscript",
                              "manuscript_id": manuscript_id,
                              "why": f"手稿没写成（{type(exc).__name__}: {exc}）"}
            # ---- 2026-11-11（业主裁定 ②）：已拿签的那一份只读 ⇒ 这一轮受控拒 --------
            #
            # `proof_manuscript` 是写口，它在稿已经拿签时一字节不写（`refused`）；
            # 这里把那一格变成这一轮的受控拒（而不是"写没成、但这一轮算推进"）——
            # 否则 `attack.step(product=…)` 重交同一稿号会在台账上记成 `progress`，
            # 而盘上一个字都没变（"做了什么"与"什么都没做"同形）。
            #
            # 受控拒，但"交差读数照给"（与秘书打回那一支同一个做法）：这一轮没有新
            # 成果，之前已经交出去的成果仍要逐条读 —— 于是"这一轮那一份有签"与
            # "整个任务 1/3"两件事在同一份读数里分得开（判据
            # `test_f_delivery_is_per_output.py::test_e_*`）。
            if str(manuscript.get("refused") or "") == "manuscript_frozen":
                from . import vsign as _VS_FROZEN

                _frozen_msg = str(manuscript.get("why") or "")
                # 这一份稿是谁的稿：`statements` 那一行上记的 `manuscript_id`（B 收录时写的
                # 那一格）。读不到就留空串 —— 不拿"命题号 == 稿号"去猜。
                _mid_now = str(manuscript.get("manuscript_id") or "")
                _rel_now = str(manuscript.get("path") or "")
                _text_now = str(manuscript.get("text") or "")
                if not _text_now and _rel_now:
                    # 冻结那一支不带正文（一个字节都没写）⇒ 签这一格读盘上那一份
                    # （它才是"这一轮那一份"的真实状态；不拿空串读成"没签"）。
                    try:
                        from pathlib import Path as _Path

                        _text_now = (_Path(str(self.store.root)) / _rel_now).read_text(
                            encoding="utf-8")
                    except (OSError, UnicodeDecodeError):
                        _text_now = ""
                _owner_stmt = ""
                if _mid_now:
                    _rows_sl, _p_sl, _e_sl = SL.rows_of(self.store)
                    _owner_stmt = next(
                        (str(r.get("stmt_id") or "") for r in _rows_sl
                         if str(r.get("manuscript_id") or "") == _mid_now), "")
                _refused_sign = _VS_FROZEN.delivery_reading(
                    self.store.root, statement_id="", proof_text=_text_now,
                    # 2026-12-09（triage-38 F24/F26）：这一份稿的路径就在手上
                    # （`_rel_now` 是冻结的那一份）；不交给认签判据 ⇒ 目标稿认不出
                    # ⇒ 读成"没查成"（旧读数是 borrowed），签与交差两格都错。
                    manuscript_paths=((_rel_now,) if _rel_now else ()))
                _delivery_frozen = self._delivery_reading(
                    plan,
                    # 2026-11-28（签钉在稿文件上）：这一轮没写成（稿已拿签、只读），
                    # 但那一份稿本身就是一条已签成果 ⇒ 交差读数要把它算进来，
                    # 否则「已签 0/0」会被读成「这一份没交差」。
                    current={"statement_id": _owner_stmt, "reading": _refused_sign,
                             "manuscript": _rel_now,
                             "round": int(plan.get("rounds") or 0) + 1,
                             "subgoal": str(sg.get("sid") or ""),
                             "action": "proof"},
                    assessment=(product.get("self_assessment")
                                if isinstance(product, Mapping) else None))
                _frozen_detail = (
                    f"{_frozen_msg}；这一轮没有落稿、没有登记、没有送审"
                    f"；V 签：{_refused_sign.get('label')}"
                    f"（{_refused_sign.get('why')}）"
                    f"；交差（逐条）：已签 "
                    f"{_delivery_frozen.get('coverage_reading') or '0/0'}"
                    f"（待签 {_delivery_frozen.get('pending_count')} 条、未签 "
                    f"{_delivery_frozen.get('unsigned_count')} 条）")
                return {
                    "action": "no_change",
                    "outcome": "no_change",
                    "detail": _frozen_detail,
                    "evidence": [],
                    "status": "blocked",
                    "blocked_reason": _frozen_msg,
                    # 不是"这一轮之后没新事情可做"：开一份优化副本就能接着改。
                    "in_flight": False,
                    "count_attempt": False,
                    "statement_id": _owner_stmt,
                    "manuscript_id": _mid_now,
                    "v_sign": {"reading": _refused_sign,
                               "hint": ("这一份已拿签、只读；要改先 `B.open_polish_copy("
                                        "statement_id=…)` 复制成新的 B 号稿")},
                    "delivered": bool(_delivery_frozen.get("delivered")),
                    "delivery": _delivery_frozen,
                    "delivery_state": str(_delivery_frozen.get("state") or ""),
                    "delivery_label": str(_refused_sign.get("label")
                                          or _delivery_frozen.get("label") or ""),
                    "signed_count": _delivery_frozen.get("signed_count"),
                    "pending_count": _delivery_frozen.get("pending_count"),
                    "unsigned_count": _delivery_frozen.get("unsigned_count"),
                    "coverage": _delivery_frozen.get("coverage"),
                    "proof_count": _delivery_frozen.get("proof_count"),
                    "proof_statements": list(_delivery_frozen.get("proof_statements") or []),
                    "draft_count": _delivery_frozen.get("draft_count"),
                    "manuscript_path": _rel_now,
                    "manuscript_washed": False,
                    "refusal": {
                        "kind": "manuscript_frozen",
                        "problems": [_frozen_msg],
                        "next_step": ("这一份已经拿签 ⇒ 先 `B.open_polish_copy("
                                      "statement_id=…)` 复制成新的 B 号稿，在副本上改"),
                        "manuscript_id": _mid_now,
                        "manuscript_path": _rel_now,
                    },
                }
            # ---- F 的秘书在"提交给 V 之前"洗一遍依赖面（业主 2026-10-26 晚） -----------
            #
            # 业主原话：「F的秘书工作的时候是F写好了，提交证明给V前」「秘书若核出问题，
            # 要提前打回并说明」。所以这一步的位置是结构性的：它必须在 `_proof_outlet`
            # （提交给 V / 登记）之前 —— 打回的那一份不进 V 的审查队列、不花 V 那次调用。
            # 洗过的那一份才写回盘、才递给 `_proof_outlet`（于是 D 携带、B 读的都是它）。
            wash = self._wash_manuscript(manuscript)
            if not wash.get("submittable"):
                # 打回重写：这一轮不提交、不登记、不交给 V。读数逐条进 detail，
                # 于是 F 的下一步材料（下一轮提示词里的 history）看得到"哪一行怎么改"。
                findings = [dict(x) for x in (wash.get("deps_refused_findings") or [])]
                detail = (f"打回重写：依赖面这一遍核不过（{wash.get('deps_refused')}）⇒ "
                          f"这一份**没有提交给 V**、也没有登记；共 {len(findings)} 条："
                          + ("；".join(
                              f"第 {f.get('line')} 行「{_clip(str(f.get('quote') or ''), 40)}」"
                              f"写的是 {f.get('got')}，{f.get('why')} ⇒ 怎么改：{f.get('how_to_fix')}"
                              for f in findings) or str(wash.get("reason") or "")))
                # 这一轮没有送审（打回的那一份不进 V 的审查队列）⇒ 签这一格照旧回读：
                # 四档里它是「待签 / 没查成」，绝不是「已签」。`delivered` 因此为假。
                from . import vsign as _VS_REFUSED

                _refused = _VS_REFUSED.delivery_reading(
                    self.store.root, statement_id="",
                    proof_text=str(wash.get("text") or manuscript.get("text") or ""))
                detail += (f"；V 签：{_refused.get('label')}"
                           f"（{_refused.get('why')}）—— 没签 ⇒ 这一趟不算交差"
                           "；下一步：改完稿再跑一轮、由你派 V 审这一份")
                # 这一轮没有新成果，但「交差读数照给」：之前已经交出去的成果仍要逐条读。
                _delivery_refused = self._delivery_reading(
                    plan, assessment=(product.get("self_assessment")
                                      if isinstance(product, Mapping) else None))
                detail += (f"；交差（逐条）：已签 "
                           f"{_delivery_refused.get('coverage_reading') or '0/0'}"
                           f"（待签 {_delivery_refused.get('pending_count')} 条、未签 "
                           f"{_delivery_refused.get('unsigned_count')} 条）")
                return {
                    "action": "no_change",
                    "outcome": "no_change",
                    "detail": detail,
                    "evidence": [],
                    "status": "in_progress",
                    "blocked_reason": "",
                    "in_flight": False,
                    # 它确实是一次尝试（F 交了稿），只是被秘书打回 ⇒ 计数不隐瞒。
                    "count_attempt": True,
                    "statement_id": "",
                    "v_sign": {"reading": _refused, "hint": "改完稿再跑一轮、由你派 V 审这一份"},
                    "delivered": bool(_delivery_refused.get("delivered")),
                    "delivery": _delivery_refused,
                    "signed_count": _delivery_refused.get("signed_count"),
                    "pending_count": _delivery_refused.get("pending_count"),
                    "unsigned_count": _delivery_refused.get("unsigned_count"),
                    "coverage": _delivery_refused.get("coverage"),
                    "proof_count": _delivery_refused.get("proof_count"),
                    "draft_count": _delivery_refused.get("draft_count"),
                    "proof_statements": list(_delivery_refused.get("proof_statements") or []),
                    "self_assessment": dict(_delivery_refused.get("self_assessment") or {}),
                    "self_assessment_raw": (product.get("self_assessment")
                                            if isinstance(product, Mapping) else None),
                    "delivery_state": str(_refused.get("state") or ""),
                    "delivery_label": str(_refused.get("label") or ""),
                    "report_path": "",
                    "manuscript_path": str(manuscript.get("path") or ""),
                    "manuscript": str(wash.get("text") or manuscript.get("text") or ""),
                    "manuscript_washed": False,
                    "deps_section_filled": "",
                    "deps_washing": [],
                    "deps_refused": str(wash.get("deps_refused") or ""),
                    "deps_refused_findings": findings,
                    "wash_checked": bool(wash.get("checked")),
                    "wash_reason": str(wash.get("reason") or ""),
                    "wash_actor": str(wash.get("actor") or ""),
                }
            # 洗过的那一份才是"提交给 V 的证明"：把它换回手上这一份字典（否则盘上
            # 那一份会是没盖洗稿元信息的旧正文）。
            manuscript = {**dict(manuscript), "text": str(wash.get("text") or "")}
            outlet = self._proof_outlet(
                product, sg, plan=plan,
                proof_manuscript=str(manuscript.get("text") or ""),
                manuscript_id=str(manuscript.get("manuscript_id") or manuscript_id),
                form_reading=_form_reading)
            statement_id = str(outlet.get("statement_id") or "")
            received = dict(outlet.get("manuscript_received") or {})
            _landed = bool(outlet.get("proof_registered") or outlet.get("proof_rewritten"))
            if outlet.get("ok") and _landed:
                # ---- 2026-11-07（业主裁定）：这一轮只做「登记新命题」或「重写证明」 ----
                #
                # 改前这里说的是"已落 stmt:<号>（statements）"，因为每一轮都走 B 的登记；
                # 现在登记与写证明解耦：登记只有新命题那一次，之后每一轮只换手稿的
                # `## 证明`。所以读数必须能分开这两档（`proof_registered` / `proof_rewritten`），
                # 否则"又登记了一次"与"只改了证明"在台账上长得一样。
                _sha = str(outlet.get("proof_sha256") or "")
                outlet_note = (
                    ("手稿登记" if outlet.get("proof_registered") else "证明重写")
                    + f"：`{outlet.get('manuscript_path')}`（一稿一份，正文 sha "
                    + f"{_sha[:12]}…）"
                    + (f"；在册 `stmt:{statement_id}`（档位 `{outlet.get('evidence_kind')}`）"
                       if statement_id else
                       "；这一条还没有 statements 行 —— 等 B 在 V 签之后收录（既有认领路径）"))
                if outlet.get("proof_rewritten"):
                    outlet_note += "；只换了 `## 证明` 那一节（命题正文逐字节未动、没再登记）"
                if outlet.get("manuscript_migrated"):
                    outlet_note += "；旧稿这一次补上了登记元信息（指纹 / 版本）"
                evidence = [f"stmt:{statement_id}"] if statement_id else []
            elif outlet.get("ok"):
                outlet_note = "手稿既没登记也没重写（也没有受控拒）—— 那是没做成，不是做过了"
                evidence = []
            else:
                outlet_note = f"论证没能落进 statements（{outlet.get('why')}）—— 那是没做成，不是做过了"
                evidence = []
                # ---- 2026-11-05（缺陷乙）：拒绝必须给出可执行的下一步，并把同形重试数出来
                #
                # 改前这一支只有上面那半句：D 收到的下一步是"派 V 审这一份"（见下面的
                # v_sign），而这一份连号都没有 —— 送审也签不下来；拒信本身点的是
                # 「F 用 proof 动作重写」，可 F 没有 `proof` 这个动作。于是它只能原地
                # 重交同一形状（真机：`000013`→`000016`，15 轮）。
                _refused_kind = str(outlet.get("refused_kind") or "")
                from .. import depsection as _DS_REFUSAL

                if _refused_kind == _DS_REFUSAL.REFUSED_NOT_WASHED:
                    _prior = 0
                    try:
                        _prior = proof_refusal_streak(
                            self.store.rows("attack_plans"),
                            problem_key=plan.get("problem_key"),
                            kind=_refused_kind)
                    except Exception:  # noqa: BLE001 - 读不到就只数这一轮（不猜）
                        _prior = 0
                    refusal = {
                        "kind": _refused_kind,
                        "streak": int(_prior) + 1,
                        "next_step": not_washed_next_step(plan.get("plan_id")),
                        "manuscript_path": str(manuscript.get("path") or ""),
                        "manuscript_source": str(manuscript.get("source") or ""),
                    }
                    outlet_note += "。" + str(refusal["next_step"])
                    outlet_note += f"；同形拒绝第 {refusal['streak']} 次（同一个 problem_key 下累计）"
                    if int(refusal["streak"]) >= 2:
                        outlet_note += (
                            " —— 这一形态已被证明走不出去：别再重交同一份稿或同一条路径，"
                            "按上面那条动作换一条递送路径")
                    if wash.get("washed"):
                        # F 这一侧说"洗过了"，而 B 说"缺元信息" —— 两边对同一份字节给出
                        # 相反的读数。这不由调用方原地重试能解决，必须当缺陷上报。
                        outlet_note += (
                            "；⚠️ 读数打架：F 这一侧 `manuscript_washed=true`"
                            f"（执行者={wash.get('actor') or '（空）'}），而 B 那一侧说缺"
                            f" `{_DS_REFUSAL.WASH_MARK.rstrip()}` 那一行（路径 "
                            f"{refusal['manuscript_path'] or '（空）'}）⇒ 把这一条当缺陷上报，"
                            "不要原地重试")
            # ---- 2026-11-10：稿名只按 F 自己的稿号（收录不改名）--------------------
            #
            # 旧口径按 `statement_id` 把计划名下的稿改名成 `f-proof-<号>.md`。现在
            # `_hand_proof` 的登记条目直接写在稿号上（`f-proof-<稿号>.md`），收录
            # 拿到命题号也不改名 ⇒ 这里只把登记条目说的落点写回读数。
            # 2026-11-10 第二刀：这一笔也不再向 `register_or_rewrite` 递命题号
            # （`statement_id` 在这一层只剩"这个子目标命中过哪一条在册行"这个读数）。
            if _landed:
                _old_rel = str(manuscript.get("path") or "")
                _new_rel = str(outlet.get("manuscript_path") or "")
                manuscript = {**dict(manuscript), "path": _new_rel or _old_rel}
                outlet_note += (
                    f"；登记那一刻手上的稿：`manuscript_source={received.get('source')}`"
                    + (f"、{int(received.get('chars') or 0)} 字、依赖段 "
                       f"{int(received.get('section_rows') or 0)} 行"
                       + (f"、正文引用 {int(received.get('refs_in_proof') or 0)} 条"
                          if received.get("refs_in_proof") else "")
                       if received.get("source") == "param" else
                       "（参数是空的）"))
            else:
                outlet_note += (f"；手稿仍在 `{manuscript.get('path') or '（空）'}`"
                                "（这份稿按 F 自己的稿号命名；收录不改名，"
                                "命题号由 B 收录时现取）")
            # ---- 回读 V 签（业主 2026-11-02：「拿到V签F才能交差」）-----------------
            #
            # 不在这里送审：送审是 F 自己的动作（`framework_summon`，`F -> V` 的边在）。
            # 这一格只回答"这一份现在有没有签"，并把下一步（派 V）写进 detail。
            # 还没有在册行（`statement_id` 空）也照样回读：那一格的读数是「待签 + 为什么
            # 送不了」，不许因为没送成就不给读数。`statement_id` 传下去只是「读哪一本
            # 台账」的定位（已收录的签在 `verifications/<号>.jsonl` 里），它不进
            # 交出去的那一句 —— 见 `_read_sign` 的 docstring。
            v_sign = self._read_sign(
                statement_id=statement_id,
                proof_text=str(outlet.get("proof_text") or ""),
                manuscript_path=str(manuscript.get("path") or ""))
            _reading = dict(v_sign.get("reading") or {})
            outlet_note += (f"；V 签：{_reading.get('label') or '没查成'}"
                            f"（{_reading.get('why') or '没有读数'}）"
                            + ("" if _reading.get("delivered")
                               else " —— 没签 ⇒ 这一趟不算交差"
                               f"；下一步：{v_sign.get('hint') or '派 V 审这一份'}"))
            detail = (f"论证（{product.get('strategy') or '（未声明）'}）：{len(steps)} 步；"
                      f"这一轮是论证不是机器核验 ⇒ 子目标不关闭（FC-22）；{outlet_note}")
            if wash.get("changed"):
                detail += (f"；秘书洗稿（{wash.get('actor')}）：依赖面被改过"
                           f"（补节={wash.get('deps_section_filled') or '无'}"
                           f"，洗了 {len(wash.get('deps_washing') or [])} 条命题号）"
                           " —— 交出去的是洗过的那一份")
            else:
                detail += (f"；秘书洗稿（{wash.get('actor')}）：依赖面本来就合规（未改动）"
                           " —— 交出去的是这一份")
            status = "in_progress"
        elif kind == "counterexample_request":
            spec = dict(product.get("script_spec") or {})
            new_sid = self._next_sid(list(plan.get("subgoals") or []))
            text = (f"按判据「{spec.get('criterion')}」跑实验：参数 {spec.get('params')}，"
                    f"期望界 {spec.get('expected_bound')} —— {product.get('why_it_decides')}")
            new_goals.append({"sid": new_sid, "text": text, "owner": "E",
                              "testable": str(spec.get("expected_bound") or ""),
                              # S-10：判据要跟着子目标走 —— 下一轮 `_deploy_e` 缺 `script_path` 时
                              # 会把这份判据念出来（否则"缺脚本"是一句没人能执行的话）。
                              "script_spec": spec,
                              "status": "todo"})
            detail = (f"把这一轮的实验判据交给 E（新子目标 {new_sid}）："
                      f"{product.get('why_it_decides')}")
            evidence = [new_sid]
            status = "in_progress"
        else:  # dead_end
            reason = str(product.get("reason") or "")
            detail = (f"这一轮走不下去（{reason}）：{product.get('evidence')}；"
                      f"已交 best_partial {len(product.get('best_partial') or [])} 条")
            evidence = []
            status = "blocked"
        # ---- P3-6 的第二半：这一段进 `work/F/attack-<plan_id>.md`（一条一行），
        # 并把落点写进 `detail` —— M 读 `attack.status` 就看得见"产物在哪"。
        if kind == "counterexample_request":
            basis = (f"新子目标 {evidence[0]}"
                     f"（判据 {dict(product.get('script_spec') or {}).get('criterion')}）")
            next_step = f"等 E 子目标 {evidence[0]} 跑出实验读数"
        elif kind == "reduction":
            basis = f"归约出 {evidence}"
            next_step = f"下一轮推进 {evidence[0]}（新子目标优先于父目标）"
        elif kind == "proof":
            basis = f"论证 {len(product.get('steps') or [])} 步" + (
                f"；`stmt:{statement_id}`" if statement_id else "")
            # 2026-11-02（业主：「F 不是直接能派 V 吗」）：下一步就是 F 自己去派 V ——
            # 台账上这一句必须可执行（点号 / 点手稿路径），不再是一句"交 V 复核"。
            next_step = str((v_sign or {}).get("hint") or "派 V 审这一份（`framework_summon`）")
        else:
            basis = (f"受控理由 {product.get('reason')}；"
                     f"best_partial {len(product.get('best_partial') or [])} 条")
            next_step = "换一个子目标（这一条已标 blocked）"
        written = self._report_append(plan, self._round_line(
            plan=plan, round_no=round_no, kind=kind, product=product,
            status=f"{status}（outcome={'no_change' if kind == 'dead_end' else 'progress'}）",
            basis=basis, next_step=next_step))
        report_note = (f"台账 `{written['path']}`" if written["ok"]
                       else f"⚠️ 台账没写成（{written['path']}：{written['why']}）")
        detail = f"{detail}；{report_note}"
        # ---- 逐条交差读数（业主 2026-11-02：「一个F可以产出多条成果」）-------------
        #
        # 这一格「不是」这一轮那一份的签（那是 `v_sign`），而是"这个任务到目前为止
        # 交出去的每一条成果各自签没签"的汇总。为什么必须在这里读一遍：
        # 一条签到手不等于交差 —— 旧的单一 `delivered` 恰好把这两件事混成了一件。
        # `current` 让这一轮刚产出的那一条用刚读到的签（不必再读一次盘）。
        # 例外：号是从既有行复用的、而这一轮手上的正文没进台账（`proof_attached=False`）
        # ⇒ 不能拿这一轮的草稿顶掉盘上那一份（它可能已经签住）。交给 `_delivery_reading`
        # 按号回读 canonical，否则"重跑一轮"会把已签读成未签。
        _current: dict[str, Any] | None = None
        if statement_id and (outlet.get("proof_attached", True)
                             or not outlet.get("reused")):
            _current = {"statement_id": statement_id,
                        "reading": dict(v_sign.get("reading") or {}),
                        "proof_text": str(outlet.get("proof_text") or ""),
                        "manuscript": str(manuscript.get("path") or ""),
                        "manuscript_id": str(manuscript.get("manuscript_id")
                                             or manuscript_id),
                        "round": round_no, "subgoal": sid}
        elif (_landed and str(manuscript.get("path") or "").strip()):
            # ---- INV7：这一轮登记了稿、但还没有命题号（B 的收录在 V 签之后）------
            # 把它作为 `current` 递给交差读数：否则「刚写出的那一份」要等下一拍
            # 从 history 里读，而`_apply_round` 的这一次返回就是 F 当下看到的读数。
            _current = {"statement_id": "",
                        "reading": dict(v_sign.get("reading") or {}),
                        "proof_text": str(outlet.get("proof_text") or ""),
                        "manuscript": str(manuscript.get("path") or ""),
                        "manuscript_id": str(manuscript.get("manuscript_id")
                                             or manuscript_id),
                        "round": round_no, "subgoal": sid}
        delivery = self._delivery_reading(
            plan, current=_current,
            assessment=(product.get("self_assessment")
                        if isinstance(product, Mapping) else None))
        detail += (f"；交差（逐条）：已签 {delivery.get('coverage_reading') or '0/0'}"
                   f"（待签 {delivery.get('pending_count')} 条、未签 "
                   f"{delivery.get('unsigned_count')} 条）"
                   + ("" if delivery.get("delivered")
                      else " —— 不是「有一条签了」就算交差"))
        # 未签的逐条点名（业主 2026-11-02：「收工的判据拦着说你还有哪些命题未签」）。
        # 出路只举例、不替它选；它自己的选择要留痕（`self_assessment.next_move`）。
        _open = [dict(x) for x in (delivery.get("unfinished") or [])]
        if _open:
            detail += ("；还没签的成果（逐条）："
                       + "、".join(
                           str(o.get("output_id") or f"stmt:{o.get('statement_id')}")
                           + (f"（手稿 {o.get('manuscript')}）" if o.get("manuscript") else "")
                           + f"[{o.get('claim_label')}]" for o in _open[:8])
                       + f" 共 {len(_open)} 条；怎么办由你定（举例："
                       + "、".join(list(delivery.get("legal_exits") or [])[:4])
                       + "），并把选择与理由写进 self_assessment.next_move / why")
        return {
            "action": kind,
            "outcome": "no_change" if kind == "dead_end" else "progress",
            "product": dict(product),
            "detail": detail,
            "evidence": evidence,
            "status": status,
            "blocked_reason": (str(product.get("evidence") or "") if kind == "dead_end" else ""),
            "in_flight": kind == "dead_end",
            "count_attempt": True,
            "statement_id": statement_id,
            # ---- 送审与 V 签（业主 2026-11-02）：这一格进返回值与 detail 两处。
            # `v_sign` 是「这一轮这一份」的四档（已签 / 待签 / 未通过 / 没查成）。
            "v_sign": dict(v_sign),
            # `delivered` 自本批起的语义是「逐条」的：有成果、且每一条都已签
            # （见 `agent_f/delivery.py::DELIVERED_MEANS`）—— 不是"这一轮那一份签了"。
            "delivered": bool(delivery.get("delivered")),
            "delivery": delivery,
            "signed_count": delivery.get("signed_count"),
            "pending_count": delivery.get("pending_count"),
            "unsigned_count": delivery.get("unsigned_count"),
            "coverage": delivery.get("coverage"),
            # 产出统计：只有拿到 V 签的那几条能叫「证明」（业主：无 V 签不许叫证明）。
            "proof_count": delivery.get("proof_count"),
            "draft_count": delivery.get("draft_count"),
            "proof_statements": list(delivery.get("proof_statements") or []),
            "self_assessment": dict(delivery.get("self_assessment") or {}),
            "self_assessment_raw": (product.get("self_assessment")
                                    if isinstance(product, Mapping) else None),
            # 这一轮那一份的四档（`delivery_state` / `delivery_label` 仍是「当轮」的读数）。
            "delivery_state": str((v_sign.get("reading") or {}).get("state") or ""),
            "delivery_label": str((v_sign.get("reading") or {}).get("label") or ""),
            # 只有真写成才有地址：写失败时盘上没有那一份，给一个路径就是假地址。
            # 这一格有两个消费者：`step.py` 把它抄进 `history[*]`、并经同一事务写进
            # 计划行上的 `report_path`（A-0c-1 的回指面）。两个消费者读的是同一个读数 ——
            # 写侧若在这里给假地址，"台账说稿在哪"与"稿真在不在"就分家了。
            "report_path": str(written["path"]) if written.get("ok") else "",
            # 2026-11-05（缺陷乙）：被受控拒绝时的那几格（空 dict = 这一轮没被拒）。
            # `next_step` 是可粘贴的下一步（点名动作与参数形状），`streak` 是
            # 同一个 `problem_key` 下同形拒绝的累计次数 —— 两者都会随 history 落盘。
            "refusal": dict(refusal),
            # P4-7：这一轮派出去的活由谁接 —— 父目标因此不再"每轮都压住子目标"
            # （`attack_tools.pick_next_subgoal` 按它排次序，见那里的 docstring）。
            "waiting_on": [str(g["sid"]) for g in new_goals],
            "new_subgoals": new_goals,
            # ---- 证明手稿（业主 2026-10-24 最终形态）：只有 `proof` 那一支有内容。
            # `manuscript_path` 是落点（F 自己的稿号：`manuscripts/F/f-proof-<稿号>.md`），
            # `manuscript` 是全文（D/B 可以直接把它交给
            # `B.register_statement(proof_manuscript=...)`，不必再读盘）；
            # `deps_preview` 是只读预览（依赖段解析、档位门与三态读数，一行都不写盘）；
            # `manuscript_source` 说登记那一刻手上的稿是从哪来的（param / none）。
            "manuscript_id": str(manuscript.get("manuscript_id") or manuscript_id or ""),
            #: 稿号从哪来（`given` / `subgoal` / `allocated`）：`_hand_proof` 的读数字段
            #: 原样带出来 —— 空号补号那一刀的结果必须在这一层看得见。
            "manuscript_id_source": str(outlet.get("manuscript_id_source") or ""),
            "manuscript_path": str(manuscript.get("path") or ""),
            "manuscript": str(manuscript.get("text") or ""),
            "deps_preview": dict(manuscript.get("preview") or {}),
            "manuscript_source": str(received.get("source") or ""),
            "manuscript_received": received,
            # 2026-11-10：收录不改稿名 ⇒ `published` 恒 False；三格保留给老读数。
            "manuscript_published": bool(manuscript.get("published")),
            "manuscript_renamed_from": str(manuscript.get("renamed_from") or ""),
            # 2026-11-04（改名与签拆开）：三格分开给 —— 名字改了没有、稿头重写了没有、
            # 签块搬了没有。任何半改名都落在 `publish_problem` 里（受控 kind/stage/why），
            # 不许靠"published=True"一句话把"改到哪一步"盖过去。
            "manuscript_retitled": bool(manuscript.get("retitled")),
            "manuscript_sign_moved": bool(manuscript.get("sign_moved")),
            "manuscript_publish_problem": dict(manuscript.get("publish_problem") or {}),
            "manuscript_sign_step": dict(manuscript.get("sign_step") or {}),
            # ---- 2026-11-07（业主裁定）：手稿登记条目的身份（登记一次 / 重写 N 次） ----
            #
            # 这几格进 history（`step.py` 照抄）与 `attack.step` 的返回值：于是
            # "这一轮是登记新命题还是重写证明"在计划台账上直接读得出来，不必去比对
            # 手稿的字节。`proof_revisions` 读数读的也是这一批格。
            "proof_mode": str(outlet.get("proof_mode") or ""),
            "proof_registered": bool(outlet.get("proof_registered")),
            "proof_rewritten": bool(outlet.get("proof_rewritten")),
            "proof_sha256": str(outlet.get("proof_sha256") or ""),
            "proof_label": str(outlet.get("proof_label") or ""),
            "proof_section_hashes": dict(outlet.get("section_hashes") or {}),
            "manuscript_migrated": bool(outlet.get("manuscript_migrated")),
            # ---- 秘书那一遍洗稿的读数（业主 2026-10-26 晚）：这一份交出去之前被
            # 改过没有、补了什么、洗了哪几条命题号。打回那一档走上面那条提前 return
            # （同样的键，`manuscript_washed=False` + `deps_refused*`）。
            "manuscript_washed": bool(wash.get("washed")),
            "deps_section_filled": str(wash.get("deps_section_filled") or ""),
            "deps_washing": [dict(x) for x in (wash.get("deps_washing") or [])],
            "deps_refused": "",
            "deps_refused_findings": [],
            "wash_checked": bool(wash.get("checked")),
            "wash_reason": str(wash.get("reason") or ""),
            "wash_actor": str(wash.get("actor") or ""),
        }

    def _spec_from_testable(self, sg: Mapping[str, Any], *,
                            plan: Mapping[str, Any]) -> dict:
        """把子目标那句 `testable` 变成一次实验的三件套判据（P4-8 的第二半）。
        ## 改前为什么"手写的 E 子目标必然缺 `script_path`"
        `create_plan` 收的子目标通常只带 `testable`（"怎么判它成立/不成立"一句话），而 `_deploy_e` 只认 `script_path` / 
        `script_spec` ⇒ 每一轮都落"缺 `script_path` ⇒ 未推进"，直到计划 `stalled`。那句 `testable` 于是成了一句永远没人执行
        的话。
        ## 为什么由模型给，而不是框架按模板编
        从 `testable="n<=18"` 凭空造出 `params`/`expected_bound`，等于把"不知道该判什么"伪装成"有实验在跑" —— 那正是
        `tests/test_agent_e_author_script.py::test_deploy_e_writes_nothing_without_a_spec`这条反负
        控守的东西（它必须继续绿）。所以这里只做一件事：问 F 自己。判据仍然只有一份（`attackround.parse_round` 校验三件套），本函数不抄第二份。
        返回 `{"spec": {...}|{}, "why": str}`：`why` 是给人读的那句话，会进 `detail`与 `blocked_reason` —— "没
        做成"必须说清缺什么，不是一句"未推进"。
        """
        from .. import attackround as AR
        from .. import judge as J

        testable = str(sg.get("testable") or "").strip()
        if not testable:
            # 没有可检验形式 ⇒ 这一条不是"问一句就能补"的：照旧走"缺 script_path"那一条。
            return {"spec": {}, "why": ""}
        if self.llm is None:
            return {"spec": {}, "why": (
                "；这条子目标只有 `testable`（" + _clip(testable, 120) + "）、没有三件套判据"
                "（判据 / 参数 / 期望界），而 F 这一次没有接推理缝 ⇒ 没法把它变成能跑的判据")}
        prompt = "\n".join([
            "你在给一条**攻坚子目标**造一次能判决它的实验判据（只造判据，不写脚本）。",
            "",
            f"难题：{plan.get('problem')}",
            f"子目标：{sg.get('text')}",
            f"它的可检验形式（人写的那一句）：{testable}",
            "",
            "把它变成一次可执行的实验判据，按 `counterexample_request` 这一档交出：",
            "- `script_spec`：{criterion（判什么）, params（参数取值）, expected_bound（期望界）}"
            "三项都非空、都要具体到能照着写脚本；",
            "- `why_it_decides`：这个实验凭什么能判这条命题；",
            f"- `strategy`：{list(AR.STRATEGIES)} 之一；`why_strategy`：这一招为什么合适。",
            "只输出一个 JSON 对象（`product` 必须是 `counterexample_request`），"
            "不要写解释、不要写 Markdown 围栏。",
        ])
        data, problem = J.judge_json(self.llm, prompt, point="F.step")
        if problem or not data:
            return {"spec": {}, "why": (
                "；想把 `testable` 变成判据，但推理缝没查成："
                + J.reason_of(problem, point="F.step"))}
        import json as _json

        try:
            product = AR.parse_round(_json.dumps(data, ensure_ascii=False))
        except AR.RoundError as exc:
            return {"spec": {}, "why": f"；`testable` 没能变成成形判据（{exc}）"}
        if str(product.get("product") or "") != "counterexample_request":
            return {"spec": {}, "why": (
                f"；`testable` 没能变成判据（模型交的是 `{product.get('product')}`，"
                "不是一次实验请求）")}
        spec = dict(product.get("script_spec") or {})
        return {"spec": spec, "why": (
            "；判据是本轮由 F 从 `testable` 推出来的（"
            f"判据「{spec.get('criterion')}」/ 参数 {spec.get('params')} / "
            f"期望界 {spec.get('expected_bound')}）—— 已写回子目标，下一轮直接用")}

    # ------------------------------------ 形式化那一档：F 派不出去（受控拒绝，不降级）

    def _formal_not_in_f_round(self, sg: Mapping[str, Any], *,
                               plan: Mapping[str, Any]) -> dict:
        """形式化子目标 ⇒ 受控拒绝：不派 E，也不把形式化降级成数值检查。

        ## 这条账改前长什么样（"实现与裁定冲突"的现场）

        裁定（业主 2026-10-23 晚，逐字）：「E 侧与 Lean 相关的工具和动作都该清干净」。
        实现那一侧已经执行了：`agent_e/run_experiment.py` 的第一句就按 `method == "formal"`
        以受控理由码 `formal_not_in_e` 拒绝，E 也不再起检查器。
        而 F 这一侧没有跟着改：`_deploy` 只看 owner，于是 `owner="E"` + `method="formal"`
        的子目标照样派给 E。真机后果不是"被拒了、很吵"，而是两层静默：
          ① E 抛的 `ExperimentError` 被 `_deploy_e` 的"任何 E 侧失败都降级为 blocked"接住
             ⇒ 落 `action="experiment_failed"`，读数长得像"实验跑失败了"，而真正发生的是
             "这条路根本不在 E 身上"；
          ② 同一条子目标若没给 `script_path`，改前会更早拐弯：`_spec_from_testable` 让 E 的缝
             照 `testable` 写一份脚本 —— 那就是把形式化悄悄降级成数值检查。形式化一旦被
             当验证糊过去，论文里的强度声明与台账上的 `proof_experiment_ids` 就都虚了。

        ## 改成什么

        形式化归 L（业主同日裁定的另一句：形式化那一支由 L 承担）。但 F 派不出去：F 的出边里
        没有 L（`specs/f.py::SPEC.edges` 逐字写着「F 依然不派 L。别在这里加 'L'」——
        2026-10-22 开过一条又撤回，业主 B-5 的口径是「要一条才做一条」；L 的唯一入边给了 B）。
        所以 F 这一侧能做的诚实动作只有一件：把"我手上没有这条边"变成一条受控产物 + 一句
        点名"需要谁派"的上行，而不是派 E 去糊一个数值结果。

        落点三件（缺一件这条账就又糊了）：
          ① 产物：`attackround.dead_end_row`（受控理由 `缺工具`），于是 history 上读得出
             "这一轮交的是死路"，`dead_end_reason` 也在；
          ② 读数：返回值里带 `formal_dispatch`（`_formal_dispatch_facts` 现算的落点账：
             该派谁、那条边在不在、今天谁能派），与那句散文分开可查；
          ③ 上行：`_escalate_missing_input` 把"请 B 派 L"送进召唤者的收件箱（三态：
             `escalated` / `refused` / `no_conductor`，绝不把"没上报成"写成"上报了"）。

        状态取 `blocked` + `in_flight=True`：卡点必须留在表里被人看见（`blocked_reason` 非空
        是 schema 的硬条件），而 `in_flight` 让它别每轮重选一次、把 history 灌满。
        `count_attempt=False`：这是环境事实（那条边不存在），不是"对这条子目标的一次尝试"——
        与 `no_seam` 那一档同一条口径。
        """
        from .. import attackround as AR

        sid = str(sg.get("sid") or "")
        text = str(sg.get("text") or "")
        facts = _formal_dispatch_facts()
        dispatch = str(facts.get("note") or "")
        esc = self._escalate_missing_input(
            sg, plan=plan,
            need=(f"子目标 {sid} 是形式化那一档（method={sg.get('method')!r}）：形式化归 "
                  f"{FORMAL_OWNER}，而 F 没有到 {FORMAL_OWNER} 的边 —— {dispatch}。"
                  f"请让 {' / '.join(facts.get('dispatchable_by') or ['（没有谁能派）'])} 派 "
                  f"{FORMAL_OWNER} 做这条子目标的形式化。不要退回 E 做数值检查："
                  "那会把形式化当成验证糊过去"))
        if esc["state"] == "escalated":
            esc_line = (f"；已用 `conductor.escalate(kind=\"missing_input\")` 向召唤者上报"
                        f"（留言 {esc['msg_id']} ⇒ {esc['to']}，会话根 {esc['session_root']}）")
            esc_short = f"已上报 missing_input（{esc['msg_id']} ⇒ {esc['to']}）"
        elif esc["attempted"]:
            esc_line = (f"；已尝试 `conductor.escalate(kind=\"missing_input\")`，被受控拒绝 "
                        f"`{esc['reason']}`（{esc['why']}）—— 这条上报没有送出去，"
                        "别把这一行读成「召唤者已经收到」")
            esc_short = f"上报被拒（{esc['reason']}）"
        else:
            esc_line = (f"；这一层没有可用的主控（{esc['why']}）⇒ 上报没发出去，"
                        "这条缺边的读数只落在本行")
            esc_short = "没有可用的主控，未上报"
        detail = (
            f"子目标 {sid}（{text}）是形式化那一档（method={sg.get('method')!r}）⇒ "
            f"形式化归 {FORMAL_OWNER}，F 不派 E 做形式化（E 的实验入口对 method='formal' 以"
            "受控理由码 formal_not_in_e 拒绝，本框架也不许把形式化降级成数值检查）。"
            f"而 F 派不出去：{dispatch}。"
            f"⇒ 这一轮据此落 dead_end（受控码 {FORMAL_EDGE_MISSING_REASON}），"
            f"没有派 E、没有写实验行。要真正推进它，得由 "
            f"{' / '.join(facts.get('dispatchable_by') or ['（今天没有谁能派）'])} 派 {FORMAL_OWNER}"
            f"（形式化不挂在流水线上：业主 B-5「要一条才做一条」，用户指定才开）{esc_line}")
        product = AR.dead_end_row(
            strategy="套用已知定理",
            reason=self.FORMAL_MISSING_REASON,
            evidence=(f"子目标 {sid}（{text}）的 method={sg.get('method')!r} 是形式化那一档；"
                      f"形式化归 {FORMAL_OWNER}，而 {dispatch}。缺的不是 Lean（检查器在 "
                      f"{FORMAL_OWNER} 手里），缺的是 F 到 {FORMAL_OWNER} 的这条边 ⇒ "
                      f"这一轮唯一的诚实产物是 dead_end(缺工具)，受控码 "
                      f"{FORMAL_EDGE_MISSING_REASON}"),
            best_partial=self._unwired_partial(sg),
            why_strategy=("形式化子目标在 F 这一侧没有可派的人（F 的出边里没有 L）："
                          "派 E 会被受控拒绝，退回数值检查等于把形式化当验证糊过去 ⇒ "
                          "受控产物只有 dead_end，并把它上报给召唤者"),
        )
        return {
            "action": "dead_end",
            "outcome": "no_change",
            "product": product,
            "detail": detail,
            "evidence": [],
            "status": "blocked",
            "blocked_reason": (
                f"形式化子目标派不出去：受控码 {FORMAL_EDGE_MISSING_REASON}｜{dispatch}｜"
                f"需要 {' / '.join(facts.get('dispatchable_by') or ['（没有谁能派）'])} 派 "
                f"{FORMAL_OWNER}；不退回 E 做数值检查｜{esc_short}"),
            "in_flight": True,
            "count_attempt": False,
            # 机器可读的那一份（`step` 会把它放进返回值）：落点账与那句散文分得开。
            "formal_dispatch": facts,
            # 上报成功与否必须与那句散文分开可查（与 `_missing_seam_round` 同一条纪律）。
            "escalation": esc,
        }

    def _deploy_e(self, sg: Mapping[str, Any], *, plan: Mapping[str, Any]) -> dict:
        """E 的子目标：跑实验并登记。

        幂等：如果这个子目标已经跑过实验（`experiment_ids` 非空），不重跑。
        为什么必须幂等：每一轮重跑同一个脚本会让 experiments 表堆满重复记录、
        `attempts` 虚高，而"这条子目标到底试过几次"就再也答不上来了。
        要重跑必须由人显式清空 `experiment_ids`（那是一个有意的动作）。

        ## 形式化子目标在这一层也派不出去（2026-10-27）

        `_deploy` 已经在按 owner 分派之前把形式化子目标摘走了，所以这一支在运行形态里收不到
        它。留着开头那一句判据，是因为"靠一处上游判据兜住一处下游透传"正是改前的形状：
        谁绕过 `_deploy` 直接调这一层（打桩、新派活入口、将来别的调用方），形式化就会从这里
        流向 E。受控产物与 `_formal_not_in_f_round` 是同一份，不另造一套说法。

        ## 方法那一格：formal 从不经过这里

        改前这一支把子目标的 `method` 原样传给 E（`method=str(sg.get("method") or "numeric")`），
        于是"F 把 method=formal 交给 E"在代码上一直是通的。现在只传 `E_METHODS`
        （`schema.EXPERIMENT_METHODS` 去掉 formal）里的取值，其余不传 —— E 用她自己的缺省，
        formal 连"被传下去"这个动作都不会发生。判据：`tests/test_f_has_no_formal_entry.py`。
        """
        # 形式化子目标：与 `_deploy` 同一处判据、同一份受控产物（不派 E、不落实验行）。
        if _is_formal_subgoal(sg):
            return self._formal_not_in_f_round(sg, plan=plan)
        sid = str(sg.get("sid") or "")
        claimed = sorted(set(list(sg.get("experiment_ids") or []) + list(sg.get("proof_experiment_ids") or [])))
        if claimed:
            return {
                "action": "no_change",
                "outcome": "no_change",
                "detail": (
                    f"子目标 {sid} 已有实验记录 {claimed} ⇒ 本轮**不重复执行**"
                    "（重复登记会让 experiments 表堆满同一件事，attempts 虚高）"
                ),
                "evidence": claimed,
                "status": None,
                "count_attempt": False,
            }

        script_path = str(sg.get("script_path") or "").strip()
        spec = dict(sg.get("script_spec") or {})
        # ---- P4-8（`draft/44`）：手写的 E 子目标只带 `testable` ⇒ 现在由 F 把它变成判据
        #
        # 改前：手写子目标通常只带 `testable`（"怎么判它成立/不成立"那一句），而这里只认
        # `script_path` / `script_spec` ⇒ 必然落"缺 `script_path`"，一步都动不了。
        # 现在：有 `testable` 就先让 F 的模型把那一句变成三件套判据
        # （criterion / params / expected_bound）。为什么必须由模型给而不是框架编：
        # 从 `testable="n<=18"` 凭空造一个 `params` 出来，正是
        # `test_agent_e_author_script.py::test_deploy_e_writes_nothing_without_a_spec`
        # 守的那条反负控（"没有判据 ⇒ 一份脚本都不许写"）—— 框架替它编就是把
        # "不知道该判什么"伪装成"有实验在跑"。F 没有缝时照旧如实拒绝。
        derived_note = ""
        derived_spec: dict[str, Any] = {}
        if not script_path and not spec:
            made = self._spec_from_testable(sg, plan=plan)
            derived_note = str(made.get("why") or "")
            if made.get("spec"):
                spec = dict(made["spec"])
                derived_spec = dict(spec)
        if not script_path and not spec:
            # 这不是失败，是我没法做：缺执行参数。如实记，并让子目标保持在
            # 可重试位置（下一次有人补上 script_path 就能跑）。
            #
            # S-10（`draft/44`）：F 的 `counterexample_request` 造出来的 E 子目标带着判据
            # （`script_spec`：criterion/params/expected_bound），这里要把那份判据念出来 ——
            # 否则"缺 script_path"是一句没人能执行的话（下一轮照旧缺，直到计划 stalled）。
            #
            # S-10(a)：带判据的那一支不再停在这里 —— 下面先让 E 按判据把脚本写出来
            # （`author_script`）。没判据的这一支逐字不变：这既是行为上的最小改动，
            # 也是"没判据 ⇒ 不写脚本"那条反负控的落点（凭空生成脚本会把"不知道该判什么"
            # 伪装成"有实验在跑"）。
            return {
                "action": "no_change",
                "outcome": "no_change",
                "detail": (
                    f"子目标 {sid} 派给 E，但没有给 `script_path` ⇒ **未推进**"
                    "（没有脚本就没有实验可跑；这不是'跑了但没结果'）" + derived_note
                ),
                "evidence": [],
                "status": "todo",
                "blocked_reason": "缺 `script_path`（E 要先写脚本）" + derived_note,
                "count_attempt": False,
            }

        try:
            agent_e = self.e
        except Exception as ex:  # noqa: BLE001 - E 不可用时必须显式失败，不许静默跳过
            return {
                "action": "no_change",
                "outcome": "no_change",
                "detail": (
                    f"子目标 {sid} 派给 E，但 E **不可用**（{type(ex).__name__}: {ex}）⇒ **未推进**。"
                    "未接线/不可用必须是显式事实，不许静默降级为空"
                ),
                "evidence": [],
                "status": "in_progress",
                "blocked_reason": f"E 不可用：{type(ex).__name__}: {ex}",
                "count_attempt": False,
            }

        # ---- S-10(a)：有判据、没脚本 ⇒ 让 E 按判据把脚本写出来，然后照常跑它。
        #
        # 为什么必须在这里写（而不是让模型自己用 `fs.write` 写）：`counterexample_request`
        # 造出的子目标必然没有 `script_path`，而"下一轮有人补上它"从来不会发生 ——
        # 真机里这一跳是"造出的子目标必然停住直到计划 stalled"（`draft/44` S-10）。
        # 现在补它的就是 E 自己（`author_script`：缝只用于生成，判读一个字不改）。
        authored: dict[str, Any] = {}
        if not script_path:
            # K12（EE-06）：落点绑这份计划 —— 子目标号只在计划内唯一，两份计划的 s1
            # 不能共用 `code/attack_s1.py`（否则后写的那份会改掉前一份的实验脚本）。
            authored = agent_e.author_script(
                spec, sid=sid, plan_id=str(plan.get("plan_id") or ""))
            if not authored.get("ok"):
                code = str(authored.get("reason") or "")
                # 人读的那句话两种形状都要接：走 `refusals.refuse` 的档给的是 `error`
                # （框架统一的拒绝字段），不走它的档给的是 `note`（本方法自己的读数字段）。
                # 少读一种，`blocked_reason` 里就会出现一个 `None` —— 而"没做成"的理由
                # 恰恰是这条子目标最需要的那条信息。
                note = str(authored.get("note") or authored.get("error") or "")
                spec_line = (f"；这一条子目标带的判据是：criterion={spec.get('criterion')!r}、"
                             f"params={spec.get('params')!r}、期望界={spec.get('expected_bound')!r} —— "
                             "E 要先把脚本写进工作区（`script_path`）再跑")
                if code == "no_seam":
                    # ---- 缺的是缝（环境事实），不是"这一轮想错了"
                    #
                    # 这一支为什么要单独一条路（业主裁定，真机依据见
                    # `_missing_seam_round` 的 docstring）：改前它和"跑了但没结果"
                    # 在 `history` 上同形（`outcome="no_change"`、没有产物、没有上行），
                    # 于是 F 每一轮都撞同一句"有判据但没有脚本"，直到计划 `stalled`。
                    # 现在落 `dead_end(缺工具)` + `conductor.escalate(missing_input)`。
                    return self._missing_seam_round(sg, plan=plan, note=note,
                                                    spec_line=spec_line)
                return {
                    "action": "script_not_authored",
                    "outcome": "no_change",
                    "detail": (
                        f"子目标 {sid} 有判据但没有脚本，而 E 没能把它写出来"
                        f"（{code}）⇒ **未推进**（没有脚本就没有实验可跑；"
                        f"这不是'跑了但没结果'）。{note}{spec_line}"
                    ),
                    "evidence": [],
                    "status": "todo",
                    "blocked_reason": f"E 写不出脚本：{code}｜{note}",
                    # `no_seam` 是环境事实（再试一次还是同一句话，要去接线）⇒ 不计尝试；
                    # 其余（`bad_source` / `bad_spec` / `write_failed` / `judge_*`）都要计 ——
                    # 它们是"真的试过一次"，重试要有读数。
                    # （`no_seam` 现在走上面 `_missing_seam_round` 那一支，所以这一格
                    # 对它恒为 True；表达式原样留着是纵深防御：将来若有人把那一支并回来，
                    # "环境事实不计尝试"这条口径不会跟着丢。）
                    "count_attempt": code != "no_seam",
                }
            script_path = str(authored.get("script_path") or "")

        # ---- 方法那一格：只传 E 能做的（`E_METHODS`），formal 一行都不许从这里下去
        #
        # 改前这里是 `method=str(sg.get("method") or "numeric")`：子目标写什么就往下传什么。
        # 于是"F 把 method=formal 交给 E"在代码上一直是通的 —— 上游判据一被绕过，形式化就
        # 会以"一次数值检查"的形状落进 experiments。现在只有 `E_METHODS` 里的取值会被传，
        # 其余一律不传（E 用她自己的缺省）。这是"不传"那一半；"拒"那一半在方法开头那一句。
        method = str(sg.get("method") or "").strip().lower()
        e_kwargs: dict[str, Any] = {"method": method} if method in E_METHODS else {}
        # E 执行失败必须被降级成"这一轮卡住了"，而不是让整个攻坚炸掉。
        #
        # 实测过这个缺口：子目标引用的脚本不存在时，`run_experiment` 抛
        # `ExperimentError`，它一路穿过 `_deploy_e` → `step` → 调用方，
        # 于是一个缺失的脚本文件会中止整个攻坚循环，连其它子目标都没机会跑。
        # 这与 FC-21（部分失败语义）冲突：子任务可以降级，但整体绝不谎报成功。
        #
        # 所以这里把它记成 `outcome="blocked"` + `status="blocked"` + `blocked_reason`：
        # 事实完整保留（E 的原始错误文本在 detail 里），子目标留在表里等人来解，
        # 而其它子目标继续跑。注意这不是"成功降级为无害" ——
        # `blocked` 会让计划永远无法标 `resolved`（除非有人把 proof 级证据补上）。
        try:
            res = agent_e.run_experiment(
                str(sg.get("claim") or sg.get("text") or ""),
                str(sg.get("claim_key") or f"{plan.get('problem_key')}#{sid}"),
                script_path,
                params=dict(sg.get("params") or {}) or None,
                for_question_id=plan.get("for_question_id"),
                timeout=int(sg.get("timeout") or self.cfg.get("timeout", 600)),
                # `P-8`（历史口径，2026-10-26 起这一支到不了形式化子目标）：那两个键原先
                # 是为了让形式化子目标把"核哪个声明、加载哪些库"传给检查器。裁定之后形式化
                # 子目标在 `_deploy` 就被摘走了（`_is_formal_subgoal`），于是这里只可能收到
                # 一条"没写 method、却写了 name / imports"的形状错误 —— 继续透传是刻意的：
                # 让 E 用她自己的理由码原话拒绝（`name is not None` 那一句），而不是由 F
                # 把这两个键悄悄吞掉（"我传了但它没看"正是本仓反复拒收的静默成功）。
                name=sg.get("name"),
                imports=sg.get("imports"),
                # 方法那一格：只有 `E_METHODS` 里的取值在这里（见上面那一段）。
                **e_kwargs,
            )
        except Exception as ex:  # noqa: BLE001 - 任何 E 侧失败都降级为 blocked，不中止攻坚
            return {
                "action": "experiment_failed",
                "outcome": "blocked",
                "detail": (
                    f"子目标 {sid} 的实验**执行失败**：{type(ex).__name__}: {ex}"
                    f"（脚本 {script_path!r}）。已如实记为 blocked 并保留错误原文；"
                    "**其它子目标继续推进**，但本计划在这一点解决前不可能标记为 resolved"
                ),
                "evidence": [],
                "status": "blocked",
                "blocked_reason": f"实验执行失败：{type(ex).__name__}: {ex}",
                # 脚本是这一轮写的 ⇒ 即便跑失败也要留落点（复核时要看的就是它）
                "script_path": script_path,
                "script_spec": derived_spec,
                "count_attempt": True,
            }
        eid = str(res.get("experiment_id"))
        kind = str(res.get("evidence_kind"))
        result = str(res.get("result"))
        if kind == "proof":
            # 这一档的判据是"什么才算证明"（FC-22：只有 proof 级证据才允许关闭子目标），
            # 它读的是 E 回执里的等级，不看是哪条路挣来的。
            #
            # 2026-10-26 记一笔（改前这里写的是"E 只有在 method=formal 且拿到检查器输出时
            # 才会给出这个等级"，那句话在裁定之后已经不对了）：形式化不在 E 身上
            # （`agent_e/run_experiment.py` 对 method='formal' 以受控码 `formal_not_in_e`
            # 拒绝，`_derive` 也不给 formal 推等级），所以运行形态里 E 不会回 proof ——
            # 这一支靠的是①穷举证明经 V 会审那一档（`proof_experiment_ids` 由那条路进），
            # ②替身 E（测试夹具）。它留着不是死代码：它是"什么才算证明"的判据本身，
            # 删掉它等于让"E 回了一个 proof 级读数"变成静默的 supported_not_proved。
            return {
                "action": "run_experiment",
                "outcome": "progress",
                "detail": (
                    f"实验 {eid}：result={result}，evidence_kind=proof ⇒ 子目标 {sid} 可关闭"
                ),
                "evidence": [eid],
                "experiment_ids": [eid],
                "proof_experiment_ids": [eid],
                "status": "closed",
                "negation_kind": res.get("negation_kind"),
                # S-10(a)：脚本是这一轮才写出来的 ⇒ 把落点写回子目标（下一轮要重跑/复核
                # 时得知道跑的是哪一份），否则"它到底写了哪个脚本"只活在 history 的一句话里。
                "script_path": script_path,
                "script_spec": derived_spec,
                "count_attempt": True,
            }
        if result == "supports":
            # 数值/穷举支持只能标 supported_not_proved，不能标 closed。
            return {
                "action": "run_experiment",
                "outcome": "progress",
                "detail": (
                    f"实验 {eid}：result=supports，evidence_kind={kind} ⇒ 子目标 {sid} 标 "
                    "supported_not_proved（**数值支持不是证明**，FC-22）"
                ),
                "evidence": [eid],
                "experiment_ids": [eid],
                "status": "supported_not_proved",
                "negation_kind": res.get("negation_kind") or "not_proved",
                "script_path": script_path,
                "script_spec": derived_spec,
                "count_attempt": True,
            }
        return {
            "action": "run_experiment",
            "outcome": "no_change",
            "detail": (
                f"实验 {eid}：result={result}（negation_kind={res.get('negation_kind')}，"
                f"exit_code={res.get('exit_code')}）⇒ 子目标 {sid} **未取得可判定结论**，"
                "保持 in_progress（崩溃/无结论不得被写成支持）"
            ),
            "evidence": [eid],
            "experiment_ids": [eid],
            "status": "in_progress",
            "negation_kind": res.get("negation_kind") or "no_local_evidence",
            "script_path": script_path,
            "script_spec": derived_spec,
            "count_attempt": True,
        }
    def _deploy_a(self, sg: Mapping[str, Any], *, plan: Mapping[str, Any]) -> dict:
        """A 的子目标：过 I7 闸门后提交一条 `search_requests`（同一事务）。"""
        # 幂等/恢复（DECISIONS 4）：已有请求号 ⇒ 先看它终结没有，绝不重发；
        # 这一支全部落在 `awaiting.py`（其中 ended 分支转 `_reason_self` 消费回报）。
        # 新增的文字/字段都住在 awaiting.py，core.py 的字面量快照一字未动。
        handled = _AW.existing_request_round(self, sg, plan=plan, kind=_AW.SEARCH)
        if handled is not None:
            return handled
        sid = str(sg.get("sid") or "")
        text = str(sg.get("text") or "")
        topic = str(sg.get("topic") or text).strip()
        mode = str(sg.get("mode") or self.search_mode)
        if mode not in S.SEARCH_MODES:
            raise PlanError(f"子目标 {sid} 的 mode={mode!r} 不在 {S.SEARCH_MODES} 里")
        if mode == "precise" and not text:
            raise PlanError(f"子目标 {sid} 是 precise 检索但没有文本可作 content_description")
        if not topic:
            raise PlanError(f"子目标 {sid} 没有 topic（空 topic 会让检索无从构造）")

        with self.store.tx("search_requests", actor=self.actor, note="f.step:submit_search") as tx:
            rows = tx.rows("search_requests")
            gate = IX.admit_search_request(
                rows,
                submitted_by=self.submitter,
                explicit_priority=self.search_priority,
                for_question_id=plan.get("for_question_id"),
                max_inflight=self.cfg.get("max_inflight_requests"),
            )
            if not gate["admitted"]:
                # 闸门拒绝 ⇒ 不产生任何写入（这是 I7 的全部意义：显式拒绝把压力
                # 传导回提交方，而不是无限排队把 A 的产能摊薄）
                return {
                    "action": "submit_search_request",
                    "outcome": "no_change",
                    "detail": f"检索请求被闸门拒绝（**未提交任何请求**）：{gate['reason']}",
                    "evidence": [],
                    "status": "blocked",
                    "blocked_reason": gate["reason"],
                    # 闸门拒绝也标 in_flight：再试一次会得到同一个答案
                    # （在途数没有变），重复提交只会重复消耗同一份拒绝理由。
                    "in_flight": True,
                    "count_attempt": False,
                }
            # `prefix` 只给 `"r"`：`IX.next_prefixed_id` 自己会补上连接号
            # （`f"{prefix}-{n:04d}"`）。传 `"r-"` 会得到 `"r--0001"` —— 而它
            # 恰好还能通过 `SearchRequest.validate`（那条只查非空），
            # 于是会静默写进表里、下一轮取号又认不出来（前缀匹配不上），
            # 每次都重新从 1 开始找，很快撞上已占用的号。属"看起来能用"的静默缺陷。
            req_id = IX.next_prefixed_id(rows, "request_id", "r")
            req = S.SearchRequest(
                request_id=req_id,
                timestamp=self._stamp(),
                topic=topic,
                mode=mode,  # type: ignore[arg-type]
                content_description=text,
                done=False,
                submitted_by=self.submitter,
                # FX-14（2026-11-19）：`submitted_by` 是 I7 的契约键（优先级查表按它认），
                # 实例标签另存一格 —— 两个 F 实例交的请求在台账上分得开。
                submitted_instance=str(
                    self._refresh_identity().get("instance") or ""),
                priority=gate["priority"],
                for_question_id=plan.get("for_question_id"),
                submit_note=f"agent-F 攻坚计划 {plan.get('plan_id')} 子目标 {sid}：{text}",
            )
            req.validate()
            tx.upsert("search_requests", req.to_dict(), note=f"f.step:{sid}")
        return {
            "action": "submit_search_request",
            "outcome": "progress",
            "detail": (
                f"已向 A 提交检索请求 {req_id}（priority={gate['priority']}，mode={mode}）"
                f"⇒ 子目标 {sid} 转 in_progress 并等 A 的回填（**在这一轮里它还没有证据**）"
            ),
            "evidence": [req_id],
            # `evidence` 与 `evidence_ids` 是两个不同的落点，不能省掉任何一个：
            # `evidence` 进 history 的当轮记录（"这一轮依据/产生了什么"），
            # `evidence_ids` 进子目标（"这条子目标攒到了哪些证据"）。
            # 只写前者会让子目标看起来"一条证据都没有过" —— 而复用同一个键
            # 又会让两处的语义漂移。
            "evidence_ids": [req_id],
            "status": "in_progress",
            "blocked_reason": f"等 A 完成检索请求 {req_id}",
            # 派给 A 之后这一轮就没别的事可做了：请求在 A 手里，结果不会
            # 在同一个 step 里回来。不标 in_flight 的话，下一轮会再次选中同一个
            # 子目标、再提交一条请求 —— 那是把"等回填"变成了"每轮重发"。
            "in_flight": True,
            "count_attempt": True,
        }
    def _deploy_b(self, sg: Mapping[str, Any], *, plan: Mapping[str, Any]) -> dict:
        """B 的子目标：过 I4 闸门后提交一条 `reprocess_requests`。"""
        # 同 `_deploy_a`：已有 `p-` 请求 ⇒ 先判其状态（pending/unknown 只回不重发，
        # ended 转 `_reason_self` 消费回报）；没有既有请求才走下面的 I4 闸门与提交。
        handled = _AW.existing_request_round(self, sg, plan=plan, kind=_AW.REPROCESS)
        if handled is not None:
            return handled
        sid = str(sg.get("sid") or "")
        text = str(sg.get("text") or "")
        rids = sorted({str(x) for x in (sg.get("relation_ids") or []) if x})
        reason = str(sg.get("reason") or self.cfg.get("reprocess_reason") or "need_context")
        if not rids:
            # 无目标的重抽取会退化成全量重抽（I4 的幂等陷阱），所以这里必须拦住。
            return {
                "action": "submit_reprocess_request",
                "outcome": "no_change",
                "detail": (
                    f"子目标 {sid} 派给 B，但没有给 `relation_ids` ⇒ **未推进**"
                    "（无目标的重抽取会退化成全量重抽，是 I4 明令禁止的）"
                ),
                "evidence": [],
                "status": "todo",
                "count_attempt": False,
            }
        with self.store.tx("reprocess_requests", actor=self.actor, note="f.step:submit_reprocess") as tx:
            rows = tx.rows("reprocess_requests")
            gate = IX.admit_reprocess_request(
                rows,
                relation_ids=rids,
                reason=reason,
                max_per_relation=self.cfg.get("max_reprocess_per_relation"),
            )
            if not gate["admitted"]:
                return {
                    "action": "submit_reprocess_request",
                    "outcome": "no_change",
                    "detail": f"重抽取请求被闸门拒绝（**未提交**）：{gate['reason']}",
                    "evidence": [],
                    "status": "blocked",
                    "blocked_reason": gate["reason"],
                    "in_flight": True,
                    "count_attempt": False,
                }
            # 同 A：prefix 只给 `"p"`（函数自己补连接号）
            rid = IX.next_prefixed_id(rows, "reprocess_id", "p")
            req = S.ReprocessRequest(
                reprocess_id=rid,
                timestamp=self._stamp(),
                reason=reason,
                submitted_by=self.submitter,
                relation_ids=rids,
                detail=f"agent-F 攻坚计划 {plan.get('plan_id')} 子目标 {sid}：{text}",
                status="pending",
            )
            req.validate()
            tx.upsert("reprocess_requests", req.to_dict(), note=f"f.step:{sid}")
        return {
            "action": "submit_reprocess_request",
            "outcome": "progress",
            "detail": (
                f"已提交重抽取请求 {rid}（reason={reason}，目标关系 {rids}）"
                f"⇒ 子目标 {sid} 转 in_progress 并等 B 处理"
            ),
            "evidence": [rid],
            "evidence_ids": [rid],  # 见 `_deploy_a` 里对这两个键的说明
            "status": "in_progress",
            "blocked_reason": f"等 B 处理重抽取请求 {rid}",
            # 同 A：请求已经交出去了，本轮到此为止（见 `_deploy_a` 的说明）。
            "in_flight": True,
            "count_attempt": True,
        }
    def _finish_gate(self, plan: Mapping[str, Any]) -> dict:
        """这一条计划的稿「完工了没有」—— 计划进终态的唯一闸（业主 2026-11-18）。

        业主逐字：「逻辑反了。稿没完工，计划本身就关不掉」。改前 `stalled` /
        `resolved` / `supported_not_proved` 三条路都只读计划自己的字段
        （`history` 的 `outcome` / `rounds` / 子目标状态），一条都不读 V 签；
        而计划一进终态，`step` 的终态早退就把 `attack.step(product=…)` 这个唯一写口
        也关掉了（F 没有 `fs.write` 自己那份稿的权限）⇒ 未签稿被实质锁死。

        这里的判据只有一个：`agent_f/delivery.py::unfinished_manuscripts` ——
        它读「稿级」的签（`vsigns` 的颁发表），不读计划状态。返回
        `{checked, finished, unfinished, count, items, why}`：

        - `finished=True` ⇒ 计划可以进终态（稿都拿到 V 签，或这条计划没有要签的稿）；
        - `finished=False` ⇒ 不许进终态（含"没查成"：说不出完工就不许关）；
        - `items` 逐份点名还没签的稿（稿路径 / 稿号 / 签的档位），让下一步可执行。

        为什么把这一格放在 `AgentF` 上、而不是每个调用点各读一次：`step` 的四处
        （终态早退 / 连续无进展 / 轮数用尽 / 子目标全关）与 `_derive_status` 都要问
        同一句话，各写一份就会漂成"这一处按签、那一处按计划状态"。
        """
        from . import delivery as _DL

        row = dict(plan or {})
        out: dict = {"checked": False, "finished": False, "unfinished": True,
                     "count": None, "items": [], "why": ""}
        try:
            reading = self._delivery_reading(row)
        except Exception as exc:  # noqa: BLE001 —— 读不成是「说不出完工」，不是「已完工」
            out["why"] = (
                "交差读数没跑成（"
                f"{type(exc).__name__}: {exc}）⇒ 说不出「稿已完工」，按不会完处理")
            return out
        got = _DL.unfinished_manuscripts(reading)
        out.update(checked=bool(got.get("checked")),
                   finished=bool(got.get("finished")),
                   unfinished=bool(got.get("unfinished")),
                   count=got.get("count"),
                   unfinished_count=got.get("count"),
                   items=list(got.get("items") or []),
                   why=str(got.get("why") or ""),
                   delivery_state=str(reading.get("state") or ""))
        return out

    def _derive_status(self, subgoals: Sequence[Mapping[str, Any]],
                       row: Mapping[str, Any], *,
                       finish_gate: Mapping[str, Any] | None = None) -> str:
        """按子目标的状态推导计划状态（FC-22 / FC-25 的落地）。

        ## 2026-11-18：`resolved` / `supported_not_proved` 也要过「稿已完工」这道闸

        改前这里只看子目标状态：三条子目标全 `closed` 就直接 `resolved` ——
        而子目标"关"与"稿拿到 V 签"是两件事（`closed` 的凭据是 proof 级实验 /
        穷举；稿的签由 V 的颁发表给）。计划一 `resolved`，`step` 的终态早退就关掉了
        它唯一的写口 ⇒ 稿还没签也改不动。业主 2026-11-18：「稿没完工，计划本身就关不掉」。

        所以 `resolved` / `supported_not_proved` 现在都要先问
        :meth:`_finish_gate`；`finished=False` ⇒ 保持 `attacking`（推进态），
        让 `step` 继续把稿写下去。`finish_gate` 可以由调用方传入（`step` 已经算过一次，
        避免同一拍读两遍盘）；不传就在这里现算。
        """
        if not subgoals:
            # 空计划：没有待办也没有证据。这与"全部 closed"在字面上true，
            # 但在语义上是"这个计划什么都没做" —— 所以不当成 resolved。
            return str(row.get("status") or "open")

        statuses = [str(s.get("status") or "") for s in subgoals]
        candidate = ""
        if all(st == "closed" for st in statuses):
            candidate = "resolved"
        elif all(st in ("closed", "supported_not_proved") for st in statuses):
            # 关键一分：子目标都有数值支持，但一条 proof 级证据都没有。
            # 这时若返回 resolved 就是把 cross_check 当成了证明（FC-22 要防的正是这件事）。
            candidate = ("resolved" if any(s.get("proof_experiment_ids") for s in subgoals)
                         else "supported_not_proved")
        if not candidate:
            return "attacking"
        gate = dict(finish_gate) if finish_gate is not None else self._finish_gate(row)
        if gate.get("finished"):
            return candidate
        return "attacking"
    def _compose_best_partial(self, subgoals: Sequence[Mapping[str, Any]], rounds: int) -> str:
        """由各子目标的实际进展合成一段 `best_partial`。

        它必须如实：有进展就写清进展落在哪个子目标上（带实验/请求代号），
        什么都还没有就写 :data:`NO_PROGRESS_NOTE`。编一句听起来像成果的话，
        比留空更坏 —— 因为留空至少 schema 会拦，编的话没人拦得住。
        """
        if not subgoals:
            return NO_PROGRESS_NOTE

        def brief(s: Mapping[str, Any]) -> str:
            bits = [f"{s.get('sid')}（owner={s.get('owner')}，status={s.get('status')}）: {s.get('text')}"]
            if s.get("proof_experiment_ids"):
                bits.append(f"proof 级实验 {s['proof_experiment_ids']}")
            elif s.get("experiment_ids"):
                bits.append(f"实验 {s['experiment_ids']}（**仅交叉验证，不构成证明**）")
            if s.get("evidence_ids"):
                bits.append(f"证据 {s['evidence_ids']}")
            if s.get("blocked_reason"):
                bits.append(f"卡点：{s['blocked_reason']}")
            return "；".join(bits)

        ranked = sorted(
            subgoals,
            key=lambda s: (
                {"closed": 0, "supported_not_proved": 1, "in_progress": 2, "todo": 3, "blocked": 4, "dropped": 5}.get(
                    str(s.get("status") or ""), 9
                ),
                str(s.get("sid") or ""),
            ),
        )
        parts = [f"已进行 {rounds} 轮。子目标进展（按'离终结有多近'排序）："]
        parts += [f"- {brief(s)}" for s in ranked]
        parts.append("**以上均为过程记录**：标了 supported_not_proved 或只有 experiment_ids 的条目都还不是证明。")
        return "\n".join(parts)
    @staticmethod
    def _validated_plan(row: Mapping[str, Any]) -> Any:
        """把一行待写回的计划过一遍 schema（非法即炸，不吞异常）。

        `schema` 抛的 `ValueError` 在这里被换成语义正确的 `PlanError`（`ToolError` 子类）
        —— 见 `PlanError` 的 docstring：这不是"吞掉"，是让工具层拿到 `kind="plan_error"`
        与具体原因，而不是无声的 `kind="unexpected"`。异常照旧冒泡，写入照旧不发生。
        """
        try:
            obj = S.row_from_dict("attack_plans", dict(row))
            if obj.status == "stalled" and not str(obj.best_partial).strip():
                obj.best_partial = NO_PROGRESS_NOTE
            obj.validate()
            return obj
        except ValueError as e:
            raise PlanError(
                f"计划 {row.get('plan_id')!r} 的写回内容不合 schema 硬约束 ⇒ **未写回**：{e}"
            ) from e

    def _write_plan(self, row: Mapping[str, Any], *, note: str,
                    base: Mapping[str, Any] | None = None) -> None:
        """写回计划（一个事务）。

        `base` 给了 ⇒ 读-改-写都在同一个 `store.tx` 里（K4）：事务里重读那一行，把我
        这一轮的增量并上去（:func:`_merged_plan_round`）。改前是「事务外读到整行 → 改 →
        事务里整行 upsert」—— 两个实例并发各推一轮时，后提交的把那一段整行覆盖掉
        （rounds 少一轮、history 少一行）。锁本身一直有效，错的是在锁外读。

        `base` 不给 ⇒ 整行写回（老调用点；`create_plan` 走自己的事务，不经过这里）。
        `base` 给了但那一行在事务外被删掉（不该发生）⇒ 按整行写回，让 schema 兜住形状。
        """
        if base is None:
            obj = self._validated_plan(row)
            payload = obj.to_dict()
            # `instance_code` / `created_by_task` 不是 `AttackPlan` 的 schema 字段（见
            # create_plan 的落盘注释）；`to_dict()` 会把它们丢掉 ⇒ 写回时从原行原样
            # 带回，否则推一轮计划就把归属判据键抹掉，下一次读成 unknown。
            for key in ("instance_code", "created_by_task"):
                if key in row:
                    payload[key] = row[key]
            with self.store.tx("attack_plans", actor=self.actor, note=note) as tx:
                tx.upsert("attack_plans", payload, note=note)
            return
        with self.store.tx("attack_plans", actor=self.actor, note=note) as tx:
            fresh = next((dict(r) for r in tx.rows("attack_plans")
                          if str(r.get("plan_id")) == str(row.get("plan_id"))), None)
            target = (dict(row) if fresh is None
                      else _merged_plan_round(fresh, dict(base), dict(row)))
            obj = self._validated_plan(target)
            payload = obj.to_dict()
            for key in ("instance_code", "created_by_task"):
                if key in target:
                    payload[key] = target[key]
            tx.upsert("attack_plans", payload, note=note)


class AgentF(_CreatePlan, _AbandonPlan, _Step, _Status, _ListPlans, _Manuscript, _Core):
    """多轮难题攻坚智能体。

    每个方法都可以被独立调用与单测：

    - :meth:`create_plan` —— 立项（预算不完整即拒绝，不写库）；
    - :meth:`step` —— 推进一轮（唯一会改计划的方法）；
    - :meth:`status` / :meth:`list_plans` —— 只读视图；
    - :meth:`proof_manuscript` / :meth:`preview_dependencies` —— 写自己的证明手稿（含那一节
      固定格式的 `## 依赖`）与只读预览它交给 B 之后会怎样（业主 2026-10-24 最终形态：
      作者只写内容，依赖台账由 B 读稿登记）。判据与理由见 `agent_f/manuscript.py`。

    构造签名刻意比 A–E 简单（没有 `workspace_root`）：F 自己不跑脚本，
    实验执行是 E 的职责；F 只持有 store 与配置。
    """



def selftest() -> int:
    """离线自检：不联网、不依赖仓库里的任何外部文件，返回失败数。
    运行方式::
    cd test/test1/src        # 工作区根相对
    $env:PYTHONIOENCODING='utf-8'; python -m agentflow.agent_f
    覆盖的核心性质（每一条都对应一个"如果错了会很安静"的失败模式）：
    1. 立项：预算完整才成功；缺键不写库； 2. 同一 problem_key 第二次不新建（避免同一难题被并行攻两遍）； 3. 分派：E 真的跑实验、A 真的写检索请求、
    C/D/F 如实记 no_change； 4. 终止性：轮数用尽即 stalled + best_partial 非空，且恰好 max_rounds 轮； 5. FC-22：
    数值证据不得关闭子目标； 6. 工具层的 `attack.*` 与 `AgentF` 方法口径一致。
    """
    import sys as _sys
    import tempfile

    try:
        _sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # 有些 stdout 替身没有 reconfigure；切编码失败不该让自检本身挂掉
        pass

    failures = 0

    def check(label: str, cond: bool, extra: str = "") -> None:
        nonlocal failures
        okk = bool(cond)
        if not okk:
            failures += 1
        print(f"    [{'PASS' if okk else 'FAIL'}] {label}" + (f"  {extra}" if extra else ""))

    print("=" * 72)
    root = Path(tempfile.mkdtemp(prefix="agentflow-agentf-"))
    st = Store(root)
    st.init()
    print(f"[0] 临时工作区：{root}")

    # 一个"总是给出数值支持"的脚本：
    (root / "probe.py").write_text(
        "import json\n"
        "print('REPRO_RESULT: ' + json.dumps({'result':'supports','evidence_kind':'cross_check',"
        "'observations':{'n':10},'counterexample':None,'negation_kind':'not_proved'}))\n",
        encoding="utf-8", newline="\n",
    )

    # 自检里的"工具层建计划"那一格用另一个 F 桶（`actor=`）：本自检在前面已经立了
    # 两条计划（主计划 + [8b] 的"预算烧干"路径），而业主 2026-11-13 的并发上限按
    # `created_by` 分桶（一个 F 在推的 plan ≤2 条，`stalled` 也计入）。自检要测的是
    # "工具层与 AgentF 口径一致"，不是"一个 F 能不能开第三条"（那是
    # `tests/test_f_parallel_plan_cap.py` 的事）——两个桶各自都没超限。
    f = AgentF(st, config={"workspace_root": root}, actor="agent-F-selftest")
    print(f"[1] 工具栏：{f.tools.names()}")

    # ---- 1. 预算不完整 ⇒ 不创建
    bad = dict(AT.DEFAULT_BUDGET)
    bad.pop("max_depth")
    r_bad = f.create_plan("难题甲", "P-bad", budget=bad)
    print(f"[2] 缺 max_depth 的预算 ⇒ created={r_bad['created']} missing={r_bad.get('missing')}")
    check("预算缺键 ⇒ created=False", r_bad["created"] is False)
    check("预算缺键 ⇒ 一行都没写", st.rows("attack_plans") == [])

    # ---- 2. 正向立项
    r1 = f.create_plan(
        "证明 Spec K(m)=[-m,m]",
        "P-1",
        subgoals=[
            {"sid": "s1", "text": "数值验证 m<=32", "owner": "E", "script_path": "probe.py",
             "claim": "SpecK(m)=[-m,m]", "claim_key": "P-1#s1", "testable": "判据夹具：这一步做完能一句话判它成立或不成立"},
            {"sid": "s2", "text": "查文献中的谱刻画", "owner": "A", "topic": "spectrum of K(m)", "testable": "判据夹具：这一步做完能一句话判它成立或不成立"},
            {"sid": "s3", "text": "需要 D 做结构化推理", "owner": "D", "testable": "判据夹具：这一步做完能一句话判它成立或不成立"},
        ],
    )
    print(f"[3] 立项 ⇒ {r1}")
    check("完整预算 ⇒ created=True", r1["created"] is True)
    check("plan_id 是当前宽度的十进制号", len(str(r1["plan_id"])) == S.ID_DIGITS
          and str(r1["plan_id"]).isdigit())

    r_dup = f.create_plan("同一个难题再来一次", "P-1")
    print(f"[4] 同 problem_key 再立项 ⇒ {r_dup['reason']}")
    check("同 problem_key ⇒ 不新建，返回已有 plan_id",
          r_dup["created"] is False and r_dup["plan_id"] == r1["plan_id"])
    check("attack_plans 仍只有一行", len(st.rows("attack_plans")) == 1)

    # ---- 3. 分派
    pid = r1["plan_id"]
    s1 = f.step(pid)
    print(f"[5] step#1 ⇒ action={s1['action']} outcome={s1['outcome']} sid={s1['sid']} status={s1['status']}")
    check("第一轮派给 E 并跑出实验", s1["action"] == "run_experiment" and s1["outcome"] == "progress")
    row = f.status(pid)
    s1sg = next(s for s in row["subgoals"] if s["sid"] == "s1")
    check("E 子目标拿到 experiment_id", bool(s1sg["experiment_ids"]))
    check("数值实验不许关闭子目标（FC-22）",
          s1sg["status"] == "supported_not_proved" and s1sg["proof_experiment_ids"] == [])
    check("计划状态随之变成 supported_not_proved（无任何 proof）", row["status"] == "attacking")

    s2 = f.step(pid)
    print(f"[6] step#2 ⇒ action={s2['action']} outcome={s2['outcome']} sid={s2['sid']}")
    check("第二轮派给 A 并写出检索请求",
          s2["action"] == "submit_search_request" and len(st.rows("search_requests")) == 1)

    s3 = f.step(pid)
    print(f"[7] step#3 ⇒ action={s3['action']} outcome={s3['outcome']} sid={s3['sid']}")
    check("D 的子目标如实记 no_change", s3["action"] == "no_change" and s3["outcome"] == "no_change")
    check("detail 明说'未推进'", "未推进" in s3["reason"])
    _s3 = next(s for s in f.status(pid)["subgoals"] if s["sid"] == "s3")
    check("没有伪造任何证据", _s3["evidence_ids"] == [])
    check("卡点写进 blocked_reason（不许静默卡住）", bool(str(_s3["blocked_reason"]).strip()))
    check("同一未接线子目标不会被反复重选（in_flight 过滤）", f.step(pid)["sid"] is None)

    # ---- 4. 终止性：两条路径都要能到 stalled
    #
    # (a) 预算内出现连续无进展 ⇒ 提前停止（新加，来自对本地先例 dsh 数学模式的观摩：
    #     那个模式要求"连续 N 轮无进展就终止"。我们此前只按 `max_rounds` 停，
    #     而 `history[i]["outcome"]=="no_change"` 这个信号已经生产出来却无人消费，
    #     正是本项目自己总结的 P4「检测到了却没有消费」的又一处实例）。
    # (b) 轮数用尽 ⇒ 强制停止。
    #
    # 这里不再断言 "rounds 恰好 == max_rounds"：那等于把"一定要把预算烧完"
    # 写成不变量，而"烧完预算"恰恰是 (a) 要避免的事。改成断言"停下来了 + 停在哪条路径上写清楚了"。
    max_rounds = AT.DEFAULT_BUDGET["max_rounds"]
    for _ in range(max_rounds + 2):
        last = f.step(pid)
        if last["status"] == "stalled":
            break
    st_row = f.status(pid)
    print(f"[8] 终止 ⇒ status={st_row['status']} rounds={st_row['rounds']} "
          f"best_partial={_short(st_row['best_partial'])}")
    check("终止 ⇒ stalled", st_row["status"] == "stalled")
    check("轮数不超过 max_rounds", st_row["rounds"] <= max_rounds)
    check("best_partial 非空（且如实）", bool(st_row["best_partial"].strip()))
    check(
        "停止路径写清楚了（提前停止 或 轮数用尽）",
        ("提前停止" in st_row["best_partial"]) or st_row["rounds"] == max_rounds,
    )
    after = f.step(pid)
    check("stalled 后不再推进（终态不可重入）",
          after["status"] == "stalled" and after["round"] == st_row["rounds"])

    # ---- 4b. 另一条终止路径：把"连续无进展提前停止"关掉，验证轮数用尽那一支
    killed = AgentF(st, config={"stall_after_no_progress_rounds": 0})
    pid2 = killed.create_plan("预算烧干路径", "selftest:burn", subgoals=[
        {"sid": "t1", "text": "未接线的子目标", "owner": "D", "status": "todo", "testable": "判据夹具：这一步做完能一句话判它成立或不成立"},
    ])["plan_id"]
    for _ in range(max_rounds + 3):
        if killed.step(pid2)["status"] == "stalled":
            break
    row2 = killed.status(pid2)
    print(f"[8b] 提前停止关闭后 ⇒ status={row2['status']} rounds={row2['rounds']}")
    check("提前停止关闭时，轮数真的跑到 max_rounds（两个方向都测到）",
          row2["status"] == "stalled" and row2["rounds"] == max_rounds)

    # ---- 5. FC-22 负控：数值证据不得关闭子目标
    rejected = False
    try:
        S.AttackPlan(
            plan_id="0000", problem="p", problem_key="k",
            budget=dict(AT.DEFAULT_BUDGET), rounds=0, status="open",
            subgoals=[{"sid": "s", "text": "t", "owner": "E", "status": "closed",
                       "experiment_ids": ["0000"], "proof_experiment_ids": []}],
        ).validate()
    except ValueError as ex:
        rejected = "proof" in str(ex)
    check("只有数值证据却标 closed ⇒ schema 抛（FC-22）", rejected)

    # ---- 6. 工具层与 AgentF 口径一致
    print(f"[9] 工具 attack.*：{f.tools.names()}")
    t = f.tools.call("attack.status", plan_id=pid)
    check("attack.status 可用且返回同一计划", t.ok and t.data["plan_id"] == pid)
    t2 = f.tools.call("attack.create_plan", problem="工具建的", problem_key="P-tool")
    check("attack.create_plan 可用", t2.ok and t2.data["created"] is True)
    t3 = f.tools.call("attack.list_plans")
    # 到这一步库里应当有 3 个计划：主计划 + [8b] 的"预算烧干"路径 + 上面工具建的这一个。
    # 断言写成"至少 3 且包含刚建的那个"，而不是写死 `== 2`：
    # 写死数字会让"新增一条覆盖率更高的自检"变成一次失败 —— 而测试应当对行为
    # 断言，不该对"我数了几个对象"断言。
    check("attack.list_plans 可用",
          t3.ok and t3.data["total"] >= 3
          and any(p.get("problem_key") == "P-tool" for p in t3.data["plans"]))

    print("=" * 72)
    print(f"SELF-CHECK {'DONE' if failures == 0 else 'FAILED'}（agent_f）：失败 {failures} 项")
    return failures
