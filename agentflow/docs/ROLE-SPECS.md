# 角色规格（ROLE-SPECS）

> 2026-12-24。规格描述当前代码里的角色权限面：谁能做什么、能写哪张表、能把活派给谁、哪些事被结构挡住。声明真身是 `src/agentflow/specs/<角色>.py` 的 `ACTIONS` 与 `SPEC`，由 `capabilities.py` 派生成四张表，再由 `policy.check` 与 `conductor.Conductor._summon_preflight` 执行。文档与代码冲突时以代码为准。

## 1. 角色体系要解决的问题

一条研究意图要变成可复算的结果，需要多种互相牵制的能力：找文献、整理命题、分析关系、推进研究、做数值与穷举实验、打磨证明、写论文、审稿、验证签发、形式化。这些能力混在一个 agent 手上，就分不清「找证据的」与「下结论的」、「写证明的」与「判证明的」。系统把它们分给十一个角色：十个专家 A–H、V、L，加上主控 M。

约束不靠提示词里一句「你不许」，而靠三层结构：**声明**（`specs/<角色>.py`）→ **派生表**（`capabilities.CAPABILITIES`、`ALLOWED_EDGES`、`WRITE_SETS`、`NON_SUMMONABLE`）→ **运行时执行**（`policy.check` 判边与上限，`Conductor` 落 `tasks` 行，`ToolRegistry.for_role` 过滤只读工具面，`store.direct_write_refusal` 关闭受控表的通用写口）。导入期 `capabilities.assert_capabilities` 核对动作处理器、副作用轴与参数面；改权限面会被它或测试当场抓住。

`agent_prompts.system_prompt(role, registry=…)` 把声明渲染成模型读到的提示词；当前提示词版本为 `agent_prompts.PROMPT_VERSION == "p411"`。模型不读 Python 源码，看到的是提示词与 `tools.build_registry(store=…, workspace_root=…)` 完整装配出的工具面（等价 `agentflow --root data tools`；无参 `build_registry()` 只装配部分模块）；「代码里写着」与「模型看得到」要分别核对。

## 2. 角色、动作与权限面总览

`schema.ROLES == ("A", "B", "C", "D", "E", "F", "G", "H", "V", "L")` 是十个专家，`schema.CONDUCTOR_ROLE == "M"` 是主控。主控不占 `ROLES` 的一格，但在四张派生表里单列。秘书不是角色：不在 `ROLES`、没有动作表、不占召唤边（§3.5）。

| 角色 | 定位 | 动作数 | 只读 | 出边（能召唤谁） | 写集 |
|---|---|---:|---|---|---|
| A | 文献检索 | 6 | 否 | B | `literature`、`search_requests`、`lit_candidates` |
| B | 整理、命题台账与手稿 | 11 | 否 | C、D、H、L、V | `statements`、`relations`、`literature`、`conjectures`、`dependencies`、`reprocess_requests` |
| C | 只读图分析 | 10 | 是 | （无） | `analysis_reports`、`search_requests`（受控例外） |
| D | 研究侧主导 | 14 | 否 | A、B、C、E、F | `research_questions`、`search_requests`、`documents` |
| E | 数值与穷举实验 | 4 | 否 | B、D、V | `conjectures`、`experiments` |
| F | 多轮难题攻坚 | 5 | 否 | A、C、D、E、V | `attack_plans`、`conjectures`、`reprocess_requests`、`search_requests` |
| G | 论文与手稿撰写 | 7 | 否 | C、D、H | `dependencies`、`documents`、`review_findings` |
| H | 审校 | 5 | 是 | A、E | `documents`、`review_findings` |
| V | 证明级验证与签发 | 3 | 是 | （无） | （空；只写 `verifications/` 与 `out/vsigns/` 文件） |
| L | Lean 形式化（默认隐藏） | 3 | 否 | C | `experiments` |
| M | 主控调度 | 0 | — | A、B、C、D、E、G、H | 声明为空，并发上按全部表串行（§3.3） |

动作数由 `specs.action_table()` 逐角色现算，总和 68。主控没有动作（`specs/m.py::ACTIONS == ()`），不产出领域对象，只通过 `conductor.*` 派活；它能召唤的七个角色动作数之和为 57（6+11+10+14+4+7+5）。F、V、L 没有 `M→…` 直接边：F 走 `M→D→F`，V 走 `M→B→V` 或 `M→D→F→V`，L 的唯一入口是 `B→L`。

**工具面**。完整装配（`tools.build_registry(store=…, workspace_root=…)`，等价 `agentflow --root data tools`；无参 `build_registry()` 为 Lean 开 116 / 关 113 件）现算：Lean 关 126 件，Lean 开 129 件（多 `formal.formalize`、`formal.check_formal`、`formal.record`）。逐角色（Lean 关）：A 54、B 40、C 42、D 58、E 42、F 49、G 55、H 46、V 30、M 41、L 0；Lean 开时 L 32 件（29 件通用加 3 件 `formal.*`），其余不变。工具面是「能调用的口」，动作是领域声明，两者由 `agentspec.ActionSpec.handler_name` 与 `capabilities.matching_tool_name` 对账。

**只读角色**。C、H、V 的 `SPEC.read_only` 为真，工具面由 `tools.READ_ONLY_ROLES` 与 `ToolRegistry.for_role` 结构性过滤。例外表逐条登记在 `tools.base.READONLY_CALL_EXCEPTIONS`：C 是 `analysis.register_report`/`analysis.edit_report` 与自己的分析稿 `fs.write`/`fs.edit`；H 是 `review.review_document`/`verify_fixes`/`record_finding`/`report`；V 是 `verify.verify_proof`。

**副作用与外部性。** 每个动作与工具都声明 `side_effect` 的受控词表 `("none","read","write_own","write_local")` 与 `external` 的取值 `("none","egress","exec")`。`write_own` 只写自己的产出，`write_local` 才碰数据并触发审批；出网与起进程记在 `external` 轴。两根轴由 `agentspec.SIDE_EFFECTS`/`EXTERNAL` 与 `tools.base` 的同名副本对齐。

## 3. 声明怎样变成权限面

**3.1 一处声明，四张派生表。** `specs.action_table()` 把各角色 `ACTIONS` 收成 `{角色: (ActionSpec, …)}`，`capabilities.CAPABILITIES` 是派生视图；`specs.edges()`、`specs.write_sets()`、`specs.non_summonable()` 分别派生 `ALLOWED_EDGES`、`WRITE_SETS`、`NON_SUMMONABLE == frozenset({"M"})`。动作参数面从工具声明逐键对拍，不手抄第二份。

**3.2 召唤、边与运行时闸门。** 派活只有 `conductor.summon` 与 `conductor.summon_many`，共用 `Conductor._summon_preflight`：取消/停机 → 可召唤性与动作存在 → 参数 → `policy.check` 判边、链长、循环、扇出、并发、总量、预算与墙钟。派给不存在的角色得 `unknown_role`；派给 M 或不在出边里的角色得 `forbidden_edge`，拒信会现算绕路。工具面 `conductor.summon_many` 的 `targets` 上限是 8（schema 的 `maxItems`）；循环形状 `summon_many` 没有写死 8，按 policy 的扇出上限与写集分波；同角色不同 `instance` 才能并发，`waves` 与 `concurrent_peak` 是「真的并发了没有」的读数。

**3.3 写集是并发轴，不是权限轴。** `capabilities.WRITE_SETS` 回答「谁会和谁同时写同一张表」，相交就串行；它不是权限闸，真正拦写入的是 `store.direct_write_refusal`、`tools/table_tools.py` 的表级闸与 `secretary` 的写者判据。写集是通用设计，不必精确到单个角色：框架代落的行按写者记入写集（如 B 的 `dependencies` 经秘书落，仍记 B）。两个空写集要分开读：`WRITE_SETS["V"] == frozenset()` 是真·空集（只写文件，与任何人都不冲突）；`WRITE_SETS["M"] == frozenset()` 但 `capabilities.EMPTY_WRITE_SETS["M"].concurrent is False`，`write_set_of("M")` 返回全部 16 张在用表（子任务可能写任何表，故与所有人串行）。`write_sets_intersect(a, b)` 是唯一判断入口。

**3.4 只读角色与受控例外。** 「只读」是相互的：C、H、V 不改别人的稿、台账与报告，自己的产出与簿记（板项、计时器）仍可写。C 的 `search_requests` 只在调用方显式开 `gaps(submit_requests=true)` 时写；H 的 `documents` 只改状态与审核轴（`review_verdict`、`reviewed_at`、`reviewed_by`、`reviewed_paper_sha256`、`review_rounds`）；V 只写 `verifications/<号>.jsonl`、`verifications/pending/<sha>.jsonl` 与 `out/vsigns/<sha>.json`。

**3.5 秘书不是角色。** 秘书（`secretary.py` 与各 `secretary_*` 模块）是**判定通道 + 落库代理**，由框架代写。它做判定（非平凡档位、命题形态、同题认定、签发计数、`no_longer_needed` 必要性）与落库（`record_statement` 是 `statements`/`dependencies` 的受控写入通道，`land_unregistered_sign` 落未在册签）。框架代写不等于绕过权限：`secretary.STATEMENT_WRITER_ROLES == ("B",)` 把能经秘书写命题的身份钉在 B，其余角色得到 `not_statement_writer`；`store.direct_write_refusal` 把这两张表从通用写口关掉。判据面见 `tests/test_secretary.py` 与 `tests/test_statement_write_is_the_secretarys_only.py`。

**3.6 三态与受控拒。** 查询类与判定类返回值带 `checked`：`checked=False` 是「没查成」（没 store、读不出、没有模型缝、超时），`checked=True` 且空是「查过了，确实没有」，`checked=True` 且有值才是「查到了」。三档不许折叠。受控拒是带机器可读 `reason` 的 `ToolResult`（`ok=False`），如 `forbidden_edge`、`not_statement_writer`、`abandon_necessity_not_judged`、`manuscript_frozen`；模型应读拒信里的下一步。

**3.7 时钟、监控与上报。** 等待只走时钟：`clock.timer_start`（等一段时间，或等某个名册名/任务）、`clock.periodic_start`、`clock.wait_any`（手上没活时记一条「谁先回来都行」的意图）。各角色都能用 `trace.children` 看自己直接下级一层；要看更深或请父代理帮忙，用 `conductor.escalate` 把 `need` 与 `kind` 交给直接父，成功即 `stop_reason=escalated`、退出码 5。父角色用 `conductor.retire_child` 销号、`conductor.void_items` 撤销自己孩子名下的板项（`why` 必填）。

**3.8 收工门与交付。** 主控在 `final` 前必须在本趟调用 `conductor.closing`。八格是 `closing.DEFAULT_CHECKS`：`contradictions`、`load_bearing`、`delivery`、`user_pending`、`substance`、`acceptance`、`artifact_ledger`、`literature_pending`。每格五态之一：pass / fail / unknown / na / blocked_pending_fix；`na` 不进分母、也不是 pass；有 `na` 时 `machine_pass=false`，但只要没有 fail 且其余读数支持，`can_close=true` 仍可成立。`closing.closing_verdict` 由八格、M 的 `goal_met`、名册销号、程序停止与 blocker 合成，退出码 0/1/2。交付文案必须忠实：不把 `na` 写成 pass、不虚报完成、不写没有依据的完成语。

## 4. 召唤边全表（`capabilities.ALLOWED_EDGES`，共 32 条）

| 召唤方 | 出边（允许召唤） | 说明 |
|---|---|---|
| `M` | `A B C D E G H` | 主派活；不直连 F、V、L（绕路见 §2） |
| `A` | `B` | `admitted>0` 的文献交 B 整理 |
| `B` | `C D H L V` | 命题整理、送签、语义引文回验、形式化、升级研究 |
| `C` | （无出边） | 只读分析，产出随返回值交回；唤不起任何人 |
| `D` | `A B C E F` | 补检索、派 F 攻坚、派 E 实验、请 C 分析、把稿交 B |
| `E` | `B D V` | 实验读数回 D、稿交 B、穷举档送 V 会审 |
| `F` | `A C D E V` | 补库、结构读数、向 D 交稿、要 E 实验、自己派 V 审稿；**没有 `F→B`** |
| `G` | `C D H` | 请 C 梳理链、请 D 补定义/逻辑、请 H 审稿；不直连 B/E/F |
| `H` | `A E` | 引文对不上找 A、实验读数有疑找 E；不召唤 G（G 是上级） |
| `V` | （无出边） | 判完写自己的台账，不改别人、不往上派活 |
| `L` | `C` | 只为梳理证明链；唯一入边是 `B→L`；Lean 关时该角色与它的边都不存在 |

边是「派活」不是「回执」：V 的签落文件、由收方（B/F/E）收录；L 把失败或对不上的诊断投回 B 的收件箱；D 的报告随返回值或文件交回。这三样都不算边。`L` 受 `leanscope.LEAN_ONLY_ROLES == ("L",)` 管：Lean 关时 `is_hidden("L")` 为真，按名取角色抛 `RoleHidden`，`B→L`、`L→C` 判 `forbidden_edge`。

## 5. 写集全表（`capabilities.WRITE_SETS`）

| 角色 | 写集 | 备注 |
|---|---|---|
| A | `literature`、`search_requests`、`lit_candidates` | 候选表也随 `run_once` 的提交事务写 |
| B | `literature`、`relations`、`reprocess_requests`、`statements`、`conjectures`、`dependencies` | `statements`/`dependencies` 经秘书落行 |
| C | `analysis_reports`、`search_requests` | 后者仅在 `gaps(submit_requests=true)` 时 |
| D | `research_questions`、`search_requests`、`documents` | `write_report` 同时把研究报告落成 `documents` 的 `kind=research` 行 |
| E | `conjectures`、`experiments` | 实验行与它提出的猜想 |
| F | `attack_plans`、`conjectures`、`reprocess_requests`、`search_requests` | 不含 `statements`/`dependencies` |
| G | `dependencies`、`documents`、`review_findings` | 只改 finding 的 `status` 与 `resolution_note` |
| H | `documents`、`review_findings` | `documents` 只改状态与审核轴 |
| V | （空） | 写 `verifications/<号>.jsonl`、`verifications/pending/<sha>.jsonl`、`out/vsigns/<sha>.json` |
| L | `experiments` | 只写 `method="formal"` 的形式化实验行 |
| M | （空） | `write_set_of("M")` 返回全部 16 张在用表，并发串行 |

## 6. 逐角色职责与关键不变量

**A（检索）。** 把检索请求变成 `literature` 里可被 B 抽取的行，并如实区分 `schema.SEARCH_OUTCOMES` 的 `ok`/`all_rejected`/`search_failed`/`query_not_applicable`。候选先落 `lit_candidates`，经 `lit.stage_add`/`lit.admit`/`lit.stage_reject` 筛选；判收需读过正文，单次与单委托入库上限各 10 篇（`litstage.MAX_ADMIT_PER_CALL`/`MAX_ADMIT_PER_DELEGATION`）。只有用户点名的本地材料才可 `ingest_local`。出边只有 B。

**B（整理与手稿）。** 第一阶段快录：把 A 的文献抽成概念行与关系行，把 E/F 的证明稿收入 `statements`；第二阶段逐个优化是 B 的主职、自驱。B 是 `statements` 与 `dependencies` 的唯一写者（经秘书）。等级按凭据定，`pre_theorem` 只认盖在现行正文上的 `signed` 签。已拿签的稿只读，要改先 `open_polish_copy` 开 B 号副本，洗 → 重签 → `ingest_manuscript` 精准替换。出边 C、D、H、L、V。

**C（只读图分析）。** 用确定性代码在 `statements`/`relations` 上算度数、路径、结构洞、证明链；模型只允许在「路径排序」与「缺口值不值得查」上给判断。报告型动作（`hottest`/`paths`/`cold`/`gaps`/`handle`/`proof_chain`）登记 `analysis_reports` 与 `manuscripts/C/c-analysis-<号>.md`；查询型动作（`neighbors`/`relations_between`/`contradictions`/`structural_duplicates`）不落表。出边为空，报告随返回值交回；`gaps(submit_requests=true)` 是唯一写 `search_requests` 的受控例外；`analysis.edit_report` 可修订自己交出的那一份并留痕。

**D（研究侧主导）。** 把研究方向收敛成有证据支撑的结论，或如实说证据不足。D 管 `research_questions` 状态机（`tools/research_tools.py::LEGAL_TRANSITIONS`：open→needs_evidence/researching/dropped；needs_evidence→researching/dropped；researching→needs_evidence/answered/dropped；answered、dropped 终态），决定派 C/E/F 与请 B 收稿。D 不写证明，给的是「证明思路 + 依赖面参考」；向 B 只递稿指针（`d_gives_manuscript_pointers_only`）。`write_report` 同时把研究报告落成 `documents` 的 `kind=research` 行。出边 A、B、C、E、F。

**E（数值与穷举实验）。** 把断言变成可复现的实验或反例：脚本输出 `REPRO_RESULT: {…}`，结论由代码判并登记 `experiments` 一行；`supports`/`refutes`/`inconclusive` 分别对应交叉验证、反例、无结论。穷举档要有搜索空间、`exhaustive=true` 与覆盖说明，`refutes` 必须带非空 `counterexample`。普通数值手稿 `e-num-*` 过绿色通道（`strong_conjecture`、不送 V）；穷举手稿 `e-proof-*` 要 V 会审签。E 不报到 `theorem`，不自己入库；作废实验可用 `evidence_supersession` 记替代链（§7.11）。

**F（多轮难题攻坚）。** 在预算内一轮一轮逼近平息或反例：`create_plan` 立项须带完整四类预算，`step` 是唯一推进会改计划的方法，写好的证明或归约经 `product` 过校验后落成 `manuscripts/F/f-proof-<稿号>.md`。计划归立它的 F 实例；`stalled`/`resolved`/`supported_not_proved` 只在计划的稿已拿到 V 签（或无需签的稿）时出现，未完工的计划不关。F 自己派 V 审稿（`proof_manuscript`），交稿向上走 D；`F→B` 已撤。V 判数学错会开修复义务，经 D 转派给 F（§7.6）。

**G（论文与手稿撰写）。** 把台账里的结论汇编成可审校的稿件：`compose_claim` 至少一条引用，`build_document` 落 `documents` 行与 markdown，`write_mapping` 写 `MAPPING.json`/`MAPPING.md`/正文附录，`doc.paper_compile` 出 PDF。G 不判真假、不自报等级、不发签。定义只能来自台账里 active 的 `concept`/`definition` 行（`definitioncoverage`），缺定义时 G 召 D 去生产，不能自己编。论文体例红线由 `papermapping.paper_quality_problems` 在写前门检查。出边 C、D、H。

**H（审校）。** 只判「稿件有没有把自己说清楚」，不判数学对错；只读别人的产出，可写 `review_findings` 与 `documents` 的状态/审核轴，改稿永远归 G。审校裁决写 `documents.review_verdict`（`成立`/`有毛病`）与 `documents.status`；机械分档由 `review.review_document` 给（有 error→`rejected`；依赖没查→`unverified`；仅 warning→`accepted_with_warnings`；干净→`accepted`，且须有签名钉住那一版）。`verify_fixes` 重跑检查判 fixed/open，`status` 不变时也把正向审核轴落下来；`close_as="unresolved_review"` 才是显式收尾。H 还审 MAPPING 与定义覆盖（`agent_h/mapping_judge.py` 的 `DEFINITION_OBJECTIVE_KINDS`）。出边 A、E。

**V（证明级验证与签发）。** 把交进来的证明按写成后的样子整体重读，给两态结论（`成立`/`有毛病`）并指到步号。V 只判、不改、不落签：在册档的签由收方秘书按台账计数决定（F/B 需 3 票、E 穷举需 1 票，`v_vocab.SIGN_STREAK_NEED`/`EXHAUSTION_SIGN_STREAK_NEED`），未在册档由 V 侧签发信封到 `out/vsigns/<正文sha>.json`。发签的判定与写盘是两件事。V 审稿不接收 `proof_no`：号只在台账，不随签走。出边为空。

**L（Lean 形式化）。** 只在 Lean 开关打开时存在。把 B 已登记的命题与证明链路忠实搬进 Lean、交检查器真跑，三态 `verified`/`failed`/`unknown`；`unknown` 必须带原因，不许折进另两档。每一步用 `-- step <k>`、补的假设用 `-- assume <文本>` 标出，逐步对照写入 `out/formal-logs/formal-<6位号>.steps.jsonl`；漏一步或有 sorry 只能 `unknown`。L 不写 `statements`：形式化不等于审过，命题升档仍要 V 的签。唯一入边 `B→L`，唯一出边 `L→C`；写集只有 `experiments`。

**M（主控）。** 读台账、决定派谁做什么、把结果收敛成可读的交付。M 没有动作表，不产出领域对象；它的手是 `conductor.*`（24 件，含 `summon`/`summon_many`/`state`/`ledger`/`board`/`watch`/`patrol`/`closing`/`stop`/`retire_child` 等），另有 9 件时钟、6 件 `fs.*`、2 件 `program.*`。M 不直写知识表，也不直召 F、V、L；`conductor.post_task`、`conductor.ack`、`conductor.escalate` 是公共工具。M 的近期口径见 §7.8。

## 7. 跨角色的关键不变量

1. **等级机械派生。** `evidencebits.derive_grade` 由证据位现算，任何角色不自报等级；`pre_theorem` 只认 `signed`（签盖现行正文 sha、票数够、无未解决 error），`theorem` 还要 Lean 机核或穷举证书；`evidence_kind` 是历史列。

2. **签与号。** V 判两态「成立/有毛病」；发签判定由收方秘书按 `sign_counting` 现数（`decide_sign_issuance`），在册档由收方秘书落签，未在册档由 V 颁 `out/vsigns/<正文sha>.json`。V 的 `verify_proof` 不接收 `proof_no`，签不写 `proof_no`；多证明按稿号与台账槽位区分。

3. **待签与签后保护。** 先签后登记的签行在 `verifications/pending/<正文sha>.jsonl`、`statement_id` 为空；`vsigns.pending_sign_covers` 在 `state=="signed"` 后按同一签的 `review_call` 与 `proof_sha256` 补覆盖，`vsigns.registered_proof_slot_of_body` 按正文 sha 找唯一登记槽；读不出即 `checked=False`，调用方 fail-closed（`registration_gap` 不拿它清义务）。有成立签的命题不得按 `no_longer_needed` 放弃（`abandon_signed_proof_present`），仍被 MAPPING/`path_order`/正文/在册证明引用的不得放弃（`abandon_while_mapped`）；`sign_then_fault`、`voided_after_sign` 进交付风险。

4. **放弃要独立判定。** 命题按 `no_longer_needed` 放弃须过独立必要性判定（`abandonnecessity.py`，经 `Secretary.judge_abandon_necessity`）；拒码 `abandon_necessity_not_genuine` / `abandon_necessity_not_judged` / `abandon_necessity_replacement_invalid`；`concept`/`definition` 不走这一问。只有重复劳动可放弃；数学错误走 `math_error` 加证伪通道，困难走 `difficulty` 加 `salvaged`。

5. **优化与续签。** 自动二阶段只留无真 V 签的稿；已有真 V 签的自产稿不自动、不拦收工。G 经 D 点名 B 优化；点名只看 `optimized`，已 true 跳过。顺序：`open_polish_copy` → 派 V 重签 → `ingest_manuscript(mode="apply", cells=["proof_text"], conflict="overwrite")`；旧正文进 `proof_history`，`optimized_by_proof` 记 true；final 门有 `b_optimization_pending`。自愈 S5（未签概念补良定义证明工作项）、S6（优化中 token 续跑或复位 `unoptimized`）负责重启后的续跑。

6. **F 的修复义务经 D。** V 判「有毛病」→ `obligations.ensure_fix_defect` 开 `fix-defect@<命题号>@<正文sha>`；`FIX_ROLE_BY_KIND`：math→F、contract/style→B；M 不能直召 F，`obligations._wake_fixer_via_dispatcher` 找活 D 投递或召 D 由它派 F；收口只认干净「成立」或命题终态，不由收件人自报；被无证据收口的项由 `fix-reopen@` 重开；目标失效时 `_fix_target_live` 记 `skipped`。

7. **定义来源与对应表。** `definition` 行只指向 active `concept`/`definition`，被映射命题证明引用的概念要被定义行覆盖；缺定义由 G 召 D，G 不自造。写前门与 `mapping_reading` 共用 `definitioncoverage.ledger_definition_coverage`/`blocking`；缺口码 `mapping_definition_uncovered` / `mapping_definition_blocked_referenced` / `mapping_definition_invalid_row` / `mapping_definitions_not_envs`。`MAPPING.json` 记 `lean_enabled`，`MAPPING.md` 按生成档渲染，`mapping_reading` 不随读者 Lean 档漂移；旧包两种占位都接受，手改仍 `md_drifted`；附录与 json 不一致判 `mapping_paper_mismatch`；定义行 `file` 取 `main.tex`（`papermapping._appendix_file_cell`）；附录 EN 600 字上限（现 588）、ZH 288。

8. **D-1/D-4 与 M p411。** D 点名自己要登记的猜想须带语境（`conj:`/`猜想`/`conjecture N`/`conj_id=`/`problem_key`），裸六位号不算（`dispatchpolicy.dispatch_text_problems`）；`summon_many` 每个 target 单独受检（`d_dispatch_records` 按 target 拆行，`agent_loop._dispatch_policy_reading` 统一走它）。M 的 p411：「pending 多不是坏读数；不可轻举妄动、不得终止真研究；能放弃或撤销的只有重复劳动；算力充足，不要害怕多开子智能体」，按写集分波、同角色不同 `instance`。

9. **继承。** `--inherit-from` 加 `--preserve-ids` 保留源号并抬计数器；重编号时 `inherit_preserve._stale_stmt_ref_collisions` 拦旧引用撞新号（`inherit_stale_references`）；继承签按稿反查现行号；未继承稿上的旧 fault 不污染继承签；继承落盘把优化中 token 复位 `unoptimized`；不继承 refuted、猜想与假签占位。

10. **体例与引用。** `papermapping.paper_quality_problems` 写前门查定义顺序、未用引理、重复步骤、重复 label、台账元话语（仅完整论文形态）；正文只写数学，台账号引用放 MAPPING 与附录。

11. **交付忠实与替换链。** 不把 `na` 写成 pass、不虚报完成；`voided_after_sign` 进交付风险；E 的 `void_experiment` 带 `replaced_by_experiment_id` 时写 `evidence_supersession`（`replaced_by_experiment_id`/`at`/`by`/`reason_code`/`why`），`verify.list_experiments` 回投替换链。

12. **写权归属。** 证明稿占用随实例收工转交同族活实例，无主才标 orphaned；活实例接手同族无活主稿只经 `manuscripts.adopt_claim`；新证明号按分配器续发，不造旧式别名。

## 8. 近期设计对各角色的影响（2026-12-19 至 2026-12-24）

- **B / D / F / M**：S-4 独立必要性判定与五档放弃；p411 让 M 不轻弃真研究；D-1/D-4 的猜想语境点名与 `summon_many` 按 target 拆分；F 的修复义务经 D 派单；待签覆盖与同正文登记回落；自动二阶段只留无真 V 签的稿，点名优化只看 `optimized`；继承保留源号、审碰撞、清优化中 token。
- **G / H / V**：定义只能来自 active 台账（缺则 G 召 D）、H 审 MAPPING 与定义覆盖（`agent_h/mapping_judge.py` 的 `DEFINITION_OBJECTIVE_KINDS`）；`MAPPING.json` 记 `lean_enabled`，`MAPPING.md` 按生成档渲染；论文写前门；台账号引用只在 MAPPING/附录；`verify_fixes` 在状态不变时也落正向审核轴（`hreviews.record_round` 逐轮记账）；V 的签不写 `proof_no`。
- **A / C / E / L**：A 的 `SEARCH_OUTCOMES`（旧名只作兼容读）；C 的 `analysis.edit_report`；E 的 `evidence_supersession`；L 的 `formal.*` 与逐步覆盖。

## 9. 复算命令

```powershell
cd D:\Incubator\agentflow
$env:PYTHONPATH='src'; $env:PYTHONIOENCODING='utf-8'; $env:PYTHONUTF8='1'
python -c "from agentflow import specs,capabilities as C;t=specs.action_table();print({r:len(v) for r,v in t.items()},sum(len(v) for v in t.values()));print({r:sorted(C.ALLOWED_EDGES[r]) for r in C.ALLOWED_EDGES});print({r:sorted(C.WRITE_SETS[r]) for r in C.WRITE_SETS})"
python -m agentflow.cli tools
python -c "from agentflow import agent_prompts as AP;print(AP.PROMPT_VERSION)"
```

另见逐角色深读（`ROLE-A.md` … `ROLE-M.md`）与按情形组织的链说明（[`CHAINS.md`](CHAINS.md) 及 `CHAIN-RETRIEVAL.md`、`CHAIN-CONJECTURE-TO-THEOREM.md`、`CHAIN-PAPER-AND-REVIEW.md`、`CHAIN-FAULT-REPAIR.md`、`CHAIN-OPTIMIZE.md`、`CHAIN-STOP-RESUME-INHERIT.md`）。
