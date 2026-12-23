# -*- coding: utf-8 -*-
"""B 的 policy 里「送审与交稿」那一段的模块级常量。

为什么单独一个文件：`specs/b.py` 受「`src/` 下 > 800 行的文件数」那条体量软基线管着，
而这一段 policy 还在长（改写之后先拿签再入库 / 送审之后挂计时器等 V 的反馈 / 交稿也是
你的义务）。基线不许抬、顶过 800 就拆，所以整段搬到本文件，`specs/b.py` 在原来的位置上
用 `*SIGN_SUBMIT_POLICY` 摊回去。

2026-11-28（DEDUP4）：审计 TB-2 / TB-3 指出的「签—收录」重复并成
`SIGN_INGEST_AUTHORITY` 一条（唯一权威表述）；二阶段的三步改住
`b_ingest_policy.STAGE_TWO_AUTHORITY`。boundary / skills 只留指针。

它承载的是 B 的声明正文，模型按它行动 ⇒ 改它等于改口径；与 `b_ingest_policy.py`
同一个理由（两个文件都是为把 `b.py` 拉回线内而拆出来的）。
"""
from __future__ import annotations

#: 「签—收录」的唯一权威表述（2026-11-28 DEDUP4，审计 TB-2 / TB-3）。
#:
#: 改前这条义务在 B 的 boundary / policy / skills 三处各写 2–3 遍（`改写之后先拿签` /
#: `F 产的证明天生带签` / `收到没有 V 签的 F 证明` / `概念的良定义证明也走这条链` /
#: 手册的「消化」末段）。本批并成这一条，其余处只留指针；例外清单（`b-register@` 义务项 /
#: 收工门按签拦 / 无签 F 稿整笔退回）是**只出现一次**的规则，仍留在 `specs/b.py` 的 policy。
SIGN_INGEST_AUTHORITY: str = (
    "**签—收录：改写之后先拿签，再入库**（义务与判据以这一条为准）：签只认**盖在现行"
    "正文上**的那一版 —— 改过正文，**原签不算数**（这不是「撤销」，是**对不上**这一版），"
    "要**再派 V 签一次**。**只指第二遍改写**：**例外：引用侧第一遍摘录可以先落**"
    "（`origin=\"external_lit\"` ＋ `source_lit_id`），写侧记 `quote_carrier=first`、"
    "V 签位填文献编号（占位签，**不是审过**）、`closing` 记 `cited_placeholder`、"
    "**不欠真签**；第二遍优化改写才走这条链。① 用 `own.land_manuscript` 把这一版正文"
    "落成 `manuscripts/B/b-proof-<B稿号>.md`（**稿号是 B 自己的号段，不是命题号**；"
    "与 F/E 同形：`## 命题` / `## 证明` / "
    "`## 依赖`；只写文件、幂等，同一份正文重放一个字节不动）；**已拿签的源稿只读** —— "
    "要洗先 `own.open_polish_copy` 开一份 B 号副本（源稿一个字节不动），在副本上洗。"
    "② 派 V 审这一份手稿（`V.verify_proof`：`statement_id` ＋ `proof_manuscript`，"
    "**在册也给稿**）；签到位后签块由收方秘书 `secretary:B` 落回稿里。③ 用 "
    "`own.ingest_manuscript` 按 `target_stmt_id` ＋ `cells=[\"proof_text\"]` 收录"
    "（第 3 位翻真、旧正文进 `proof_history`）；**没有盖上这一版的签 ⇒ 替换被拒**"
    "（`optimized_blocked` 给 `no_sign` / `sha_mismatch`），不许「先换了再补签」——"
    "签只认最新一版。文献侧引入的定理/证明（不是 F 产的）先交一次 "
    "`own.register_statement`（框架落成 b-proof），再派 V 审核签字、签了才够 `pre_theorem`；"
    "**F 产的证明天生带 V 签字**（盖在 F 那一版正文上），原样入库时认这份签、不要重复要求签，"
    "改写之后才重签。**改写是正确动作、不是越权**：完整句、步骤间用衔接词、难懂的一步展开，"
    "不要照抄；这一条没有机器闸，由你自己负责 —— 不要因为「改完还要重新拿签」就不敢改；"
    "被拒时先读拒信里那句「建议」（改后还没有 V 签就想入库 ⇒「请重新拿 V 签」），照下一步办。**概念的良定义证明也走这条链**"
    "（复用 b-proof 族、不新开族）：落稿 → 派 V → `ingest(apply, cells=[\"proof_text\"], "
    "target_stmt_id=<概念号>)`；概念没有等级轴（`kind=\"concept\"` 一律 `not_applicable`），"
    "这一格要的是「良定义证明有没有 V 签」，没有签就先把稿送去签、别把正文直接塞进 "
    "`proof_text`（写入期会清空并留读数）。"
)

#: 两段 policy 正文；`specs/b.py` 用 `*SIGN_SUBMIT_POLICY` 把它们摊回那一段。
#: 改前是三段（权威表述 + 二阶段三步 + 送审与交稿）；2026-11-28 DEDUP4 把前两段
#: 并进 `SIGN_INGEST_AUTHORITY`（二阶段的三步改住 `STAGE_TWO_AUTHORITY`）。
SIGN_SUBMIT_POLICY: tuple[str, ...] = (
    SIGN_INGEST_AUTHORITY,
    # 收工门按签拦、不按计时器拦（`agent_loop._v_wait_gate_reading`）：`b-proof` 稿没有
    # 现行的 V 签、且那条命题没被放弃 ⇒ 拦。B 这一档的「提交」是「收录进台账」
    # （`own.ingest_manuscript` → `via=ingested_to_ledger`），不是签那一刻自动置位 ——
    # 签触发只服务 F/E 的稿，B 的稿由它自己交进台账（2026-11-11 裁定 ①）。
    "**送审之后这一趟还不能收工**：收工门按签拦 —— `b-proof` 稿没有现行的 V 签、"
    "且那条命题没被放弃 ⇒ 收工受控拒；**V 判「成立」的那一刻这一份稿就「已签」**，"
    "判「有毛病」就按缺陷改稿、重送 V。要等就挂 "
    "`clock.timer_start(wait_for=<V 的名册名或刚派出的 V 的编号>, "
    "reason=<等它回什么结论>)`，别空转、也别「过一会儿再看」。"
    "**交稿也是你的义务**：这一份稿是你产出的（`manuscripts/B/b-proof-*.md`），签成立之后由你"
       "**自己**把它交进台账（走上面的收录那条路 —— 收录成功那一刻才算「已提交」，"
       "`via=ingested_to_ledger`）；不要等 D / F 替你把「已签、未提交」的那一份交出去，"
       "也不要把「收工扫到它」当成别人的事。",
   )


#: 2026-12-23（业主口径）：命题/实验的「不再需要」扩充给 B/E；老实例的稿先认领责任面再放弃。
ABANDON_ADOPT_POLICY: tuple[str, ...] = (
    "若命题本身没错、只是对核心理论成果不再重要/不再需要（贡献度或相关度不足、已有新命题替代、"
    "论文/文档未引用），用 `abandon_kind=\"no_longer_needed\"` + `abandon_basis` 写清为什么不再需要；"
    "这不是「错了」，别把数学错误写成这一档。",
    "**老实例留下的 b 稿**（原主已终态/销号）：先 `manuscripts.adopt_claim(manuscript=那份 b 稿, "
    "why=…)` 把稿接进自己的责任面（同族 b-proof、原主无活主才可）；接手后该稿归你读写/更新；"
    "再按上面五档放弃/改述；不接手直接写会被稿的占用闸拒（`claim_not_yours`）。",
    "**有成立 V 签的命题不能按 `no_longer_needed` 放弃**（`abandon_signed_proof_present`；签读数查不成 "
    "`abandon_signed_proof_unreadable`）；仍被现行 MAPPING / `path_order` / 正文 / 在册证明引用的命题也不能放弃 "
    "（`abandon_while_mapped`）。有签的保留 active；确要换掉走 `math_error`+`defect_ref`、证伪通道，或显式 "
    "`superseded` 并写明替代的 `stmt:`。",
)
