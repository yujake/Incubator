# 现行设计基线（2026-12-24）

这份基线回答：代码、文档与约定各说一套时，**哪一条算数**。它把今天仍成立的机制、边界与不变量按可核对的形式列出，尽量给源码符号；基线之外的说明只是理由，不是行为规格。

## §1 权威序

从强到弱读，**上位吃掉下位**：

1. **当前代码与判据**（`src/agentflow/**` 的实现、`tests/**` 的判据）：行为是什么，以它们为准。
2. **声明层**（`specs/<角色>.py` 的 `ACTIONS`/`SPEC`；`capabilities.py` 的四张表全由它派生）：权限面的真身，两层一致由 `capabilities.assert_capabilities()` 守。
3. **保护面与纪律**（`AGENTS.md` 的 FC-27、`.noai-paths`、R1–R10）：改哪些路径要人审、怎么取证。
4. **手写规格与说明**（`docs/*.md`）：地图与讲解，不是规格；**读数**（行数、工具数、测试数）不是裁定，现算为准。

基线之外的一条「文档说 A、代码做 B」，先查它是不是读数或旧描述；代码与判据都指向 B 时，是文档过时，不是实现违约。

## §2 读法与判级

- **三态**：检查只有查过且好（pass）/ 查过且坏（fail）/ 没查成（unknown）；`unknown` 不折成 pass 或 fail；`na` 不进分母、不等于 pass；缺陷已判出但修复义务未修完是第五态 `blocked_pending_fix`。
- **读数与门分家**：`readings.*`、`warnings`、`delivery_risk` 是读数；只有进 `blockers` 或格状态才拦门。
- **fail-closed**：读不出、装配没接上、路径不对、格式不认识，都按没查成处理。
- **不一致分三类**：实现违反基线 ⇒ 真缺陷；声明层与实现不一致 ⇒ 缺一层；实现有、文档没写 ⇒ 交维护者定性。
- 散文不写死会漂的数字；`PROMPT_VERSION` 是提示词版本唯一读点。

## §3 现行基线（51 条）

### A. 角色面（B01–B06）

**B01 — 11 个角色：10 个专家 `A B C D E F G H V L` 加主控 `M`。** `schema.ROLES` 是 10 个专家、`CONDUCTOR_ROLE="M"`；M 的 0 个动作不在 `CAPABILITIES`，它的工具在 `tools/conductor_tools.py`。

**B02 — 只读角色是 C/H/V；口径是「对别人的产出只读，自己侧的产物可写」。** 工具面由 `tools.base.ToolRegistry.for_role` 结构性过滤；可调写工具是登记例外（`READONLY_CALL_EXCEPTIONS`）加 10 件通用簿记/通信写工具（`UNIVERSAL_TOOLS`）；未登记写工具必须 0。

**B03 — 没有角色能召唤 M（`NON_SUMMONABLE == {"M"}`）。** 10 个专家可被召唤；M 只由用户/命令行入口启动。

**B04 — V 独立：不写 `statements`、不写 `documents`。** V 只裁「成立/有毛病」；发不发签由 V 的秘书按系统计数决定；落稿、落台账由收方秘书（`secretary:F/B/E`）经 `vsigns.land` 完成；V 的工具面按结构剥掉写工具。

**B05 — L 只做形式化：写 `experiments`（`method="formal"`）与 Lean 源码，不抬命题等级。** L 的写集只有 `experiments`；`formal.record` 不改 `statements`；Lean 关时 L 不可见（`leanscope`）。

**B06 — 角色职责与实现边界由 `specs/<角色>.py` 的 `SPEC` 与 handler 定义；改 `specs/` 就是改权限面。** 角色已是包（`agent_a/` … `agent_v/`、`agent_b`、`agent_l` 等），顶层 `agent_<x>.py` 已不存在。

### B. 召唤边（B07–B10）

**B07 — 出边表（11 行，逐行为准；与 `capabilities.ALLOWED_EDGES` 逐字一致）**

| 召唤方 | 允许召唤 | 说明 |
|---|---|---|
| `A` | `B` | 检索完交 B 登记 |
| `B` | `C D H L V` | 派 C 分析、D 研究、H 审、L 形式化、V 送审 |
| `C` | （无） | 只读分析 |
| `D` | `A B C E F` | 研究向检索、登记、分析、实验、攻坚派活 |
| `E` | `B D V` | 实验后回 D、交 B 收、送 V 签 |
| `F` | `A C D E V` | 攻坚可要检索/分析/实验并送 V；修复义务经 D |
| `G` | `C D H` | 成文要分析、研究、审稿 |
| `H` | `A E` | 审稿可要检索与补实验 |
| `L` | `C` | 形式化只派 C 梳证明链 |
| `M` | `A B C D E G H` | 主控直接出边；没有到 F、V、L 的直接边 |
| `V` | （无） | 验证只裁 |

**B08 — 边总数 = 32。** 现算 `sum(len(v) for v in capabilities.ALLOWED_EDGES.values())`；可召唤 10 个，不可召唤 1 个（M）。

**B09 — 一条边是一张授权。** 每次召唤过 `policy.Policy.check_edge` 与 `conductor.check_action`；M 没有到 F 的边，修复义务要走 D（`obligations._wake_fixer_via_dispatcher`）。

**B10 — 动作总数 68，M 可直接派出的动作 57。** 57 = M 的 7 条直接出边覆盖的动作（A6+B11+C10+D14+E4+G7+H5）；V 的 3 个与 L 的 3 个由 B/E/F 唤起；`specs.action_table()` 是逐角色清单。

### C. 写集（B11–B14）

**B11 — 角色写集（`capabilities.WRITE_SETS`）：** A：`lit_candidates`/`search_requests`/`literature`；B：`statements`/`relations`/`dependencies`/`literature`/`reprocess_requests`/`conjectures`；C：`analysis_reports`/`search_requests`；D：`documents`/`research_questions`/`search_requests`；E：`conjectures`/`experiments`；F：`attack_plans`/`reprocess_requests`/`conjectures`/`search_requests`；G：`review_findings`/`documents`/`dependencies`；H：`review_findings`/`documents`；L：`experiments`；V、M 为 ∅。

**B12 — M 不写领域表、V 不写台账。** M 的写都在 `tasks` 与通信；V 的签由 `vsigns.issue` 写 `out/vsigns/`，再由收方秘书落稿与台账。

**B13 — 并发按写集分波：同表的活串行，写集不相交的活并发。** `conductor.summon_many` 与 `scheduler.start_waves` 现判分波；同角色多实例给不同 `instance` 标签才同波。

**B14 — 通用表写口封野路：`statements`/`dependencies` 不许由裸事务建行改行。** `store.direct_write_refusal` 对 `note` 以 `tool:` 开头的写入拒 upsert（只许 delete）；`secretary_statement.record_statement` 是命题登记唯一写者，只认 B。

### D. 动作与工具面（B15–B19）

**B15 — 动作计数（`specs.action_table()`）：** A6、B11、C10、D14、E4、F5、G7、H5、V3、L3、M0，合计 68。

**B16 — `side_effect` 是四档受控词表**：`side_effect ∈ ("none","read","write_own","write_local")`（`agentspec.SIDE_EFFECTS` 与 `tools.base.SIDE_EFFECTS` 同一份）；`external` 另一根轴（`none`/`egress`/`exec`）；声明与实现逐条对齐。

**B17 — 工具面：Lean 开 129 件 / Lean 关 126 件（18 / 17 个模块；关时少 `formal.*` 3 件）。** 逐角色（Lean 开）：A54 B40 C42 D58 E42 F49 G55 H46 V30 L32 M41；只读角色未登记写工具 0 件。现算 `python -m agentflow.cli --root data tools`。

**B18 — 工具是动作的真实入口，动作面与工具面两层必须同改。** 调用期角色判据、`_callable_for` 与 `READONLY_CALL_EXCEPTIONS` 共用同一谓词（`tools.base._role_surface`）。

**B19 — `policy` 是授权的唯一产品执行点。** `Policy.check_action`/`check_edge`/`max_tasks_per_run` 与 `conductor.check`/`assert_policy_complete`；`scheduler` 的 `max_concurrency` 与信号量是并发执行体。

### E. 门与收工（B20–B26）

**B20 — 一次收工只有一个权威结论：`closing.closing_verdict(rep)`。** `can_close`、`machine_pass`、`tri_state_exit_code` 全由它派生；`check_closing` 读八格、跑读数、给 `ClosingReport`。

**B21 — 一格只有五态：`pass`/`fail`/`unknown`/`na`/`blocked_pending_fix`（`closing.CELL_STATUSES`）。** `na` 没有可判对象（不进分母、不是 pass）；`blocked_pending_fix` 缺陷已判出、修复义务未修完。

**B22 — 收工门是 8 格：`contradictions`、`load_bearing`、`delivery`、`user_pending`、`substance`、`acceptance`、`artifact_ledger`、`literature_pending`（`closing.DEFAULT_CHECKS`）。** `paper` 不在格内（`RETIRED_CHECKS`，显式点名时给退役读数并出 `check_retired` blocker）。

**B23 — `machine_pass` 与 `can_close` 不是一回事。** `machine_pass` 是旧口径读数（八格全 pass 且无 blocker；有 `na` 必为假）；`can_close` 是权威三态出口（pass→True、fail→False、unknown→None）；正式收工看 `can_close`。

**B24 — 退出码三态：0/1/2。** `tri_state_exit_code`：pass→0、fail→1、unknown→2。运行级 `cli.EXIT_CODE_BY_STOP`：0 正常、1 异常或收工判不过、2 启动失败或没查成、3 等用户、4 被叫停/预算、5 自行停止无 final；未登记落 1。

**B25 — `na` 不进分母，但「全是 na」不是通过。** `verdict=pass` 要求无 fail/unknown、至少一格 pass、`m_says_done`、`retire.complete`、`programs_ok`、无 blocker；八格全 `na` ⇒ `unknown`；`verdict=pass` 与 `machine_pass=false` 可并存（有 na 时）。

**B26 — 收工硬条件包括 `m_says_done`、`retire.complete`、`programs.ok`、无 blocker；四道读数闸（`dependency_face`/`review_verdict`/`v_sign_obligations`/`review_acceptance`）任一没查成 ⇒ 结论 `unknown`。** `closing_final_authority` 与 `closing_machine_gate` 只读权威那份结论。

### F. 上限与预算（B27–B31）

**B27 — F 计划必须给全四类预算：`max_rounds`/`max_parallel_subgoals`/`max_persist_attempts`/`max_depth`。** `F.create_plan` 缺项即拒、不写库；计划是否终态由稿有没有 V 签决定，不能靠判 `stalled` 提前收场（要收只能 `abandon_plan`）。

**B28 — 并发与扇出有上限：** `Policy.max_tasks_per_run`、`max_concurrency`；`scheduler` 的 `WaveHandle` 与信号量；`F` 并行计划上限 `PARALLEL_PLANS_LIMIT = 2`；同角色顶趟互斥（一个进程一趟）。

**B29 — 检索/重抽取请求走准入配额**（`interactions.admit_search_request`/`admit_reprocess_request`）；预算（token/USD/墙钟）由 `budget`/`tokenmeter` 计，耗尽走 stop 码 4。预算是安全阀，不是停止真研究的理由。

**B30 — 停的三条正路：用户叫停（`conductor.stop`/stop file）、预算耗尽、`no_progress_limit`。** `stopctl.request_interrupt` 只停当前一轮不递归；父停子走子树作用面；被叫停的项转 `block`，由证据或 ack 收口。

**B31 — 树有深度与父子约束：** 子任务必须有 `parent_task_id`；`depth` 受 plan 的 `max_depth` 与 policy 约束；`conductor.CHAIN_MAX_HOPS = 64` 防环；M 顶趟由 `open_top_level_run` 开，同角色顶趟互斥。

### G. 稿、签与流程先后（B32–B46）

**B32 — 五元位：`numeric`（E）/`proof`（F）/`reviewed`（V）/`formal`（L）/`audited`（H），各有固定 owner。** `evidencebits.bits_of` 组装、`bits_from_row` 读回；写侧写状态、读侧现算；角色不许自报等级。

**B33 — 等级由 `evidencebits.derive_grade` 派生：`conjecture` < `strong_conjecture` < `pre_theorem` < `theorem`。** `pre_theorem` = 证明 ∧ V 签；`theorem` = 证明 ∧（Lean 任一形式化路径 verified ∨ 穷举证书 verified）；`concept` 短路 `not_applicable`；证伪凭据直接「错误」压过任何签；其它作废清零回猜想。

**B34 — 引文回验三态五档：** 写侧 `check_quote` 返 True/False/None；读侧 `quote_state` 有 `verbatim`/`semantic`/`mismatch`/`unchecked`/`no_evidence`；说通过却拿不出 `quote_span`（语义档还要 `quote_call_sha256`）⇒ `no_evidence`、不算通过。

**B35 — V 一次 `verify_proof` 连判 `SIGN_STREAK_NEED` 转（`review_pass_bound()` 现读），任一转 fault 立即终止打回。** 计数单位是同一份正文（稿路径 + 正文 sha），按时间跨送审累计；fault 后同正文后续 clean 行作废；F/B 缺省 3、可经 `settings.sign_streak_need` 设 1/2/3（改后重开进程）；E 穷举 `need=1`。

**B36 — 发签权在 V 的秘书：`sign_counting` 从台账现数 clean 断言，达到门槛且轴 clean 才发，不再问模型。** 没有秘书、台账读不成、坏 JSON ⇒ `checked=False` 且不发签；V 的 `verdict` 字面不是发签依据。

**B37 — 签的身份是正文 sha 与稿路径；签文件不写 `proof_no`，`proof_no` 只在台账；一稿一签。** `out/vsigns/<sha>.json`（`vsign/1`）加派生 `issued.json`；同正文已签且相同 ⇒ `idempotent`，不同 ⇒ `conflict` 不覆盖；旧签里的 `statement_id`/`proof_no` 只作读数。

**B38 — 颁发与落签分两半：`vsigns.issue` 写签文件与信封，收方秘书 `secretary:F/B/E` 只能经 `vsigns.land` 落稿头签块与台账位。** 稿头 `- V 签：` 块须与签文件、正文 sha 相符；签成触发 `manuscriptsubmission.mark_sign_submitted`。

**B39 — 签后出站得住的 fault ⇒ 签被撤（`vsigns.withdraw_sign_for_fault`），该签不计为审过；`sign_then_fault` 进收工门 blocker。** 签后放弃（`voided_after_sign`）列交付风险；签早于放弃（`sign_after_abandon`）与义务未清即被作废（`voided_while_owed`）是 hard blocker。

**B40 — 有有效 V 签的命题不得按 `no_longer_needed` 放弃；仍被 MAPPING/`path_order`/正文/在册证明引用的也不得放弃（`abandon_while_mapped`）。** 定义必须来自 active 台账概念（`definitioncoverage.ledger_definition_coverage`），缺定义让 G 召 D 生产；写口与读侧（`mapping_definition_*`）同判据。

**B41 — `no_longer_needed` 对命题类须过独立必要性判定（`Secretary.judge_abandon_necessity`）。** 判否/没判成/缺判定面/替代命题无效分别受控拒（`abandon_necessity_not_genuine`/`not_judged`/`replacement_invalid`）；概念与定义免问；放弃落 `abandoned@<ISO8601>@<理由>`，五档词表 `statementabandon.ABANDON_KINDS`。

**B42 — 论文对应表只有一条写口：`papermapping.write_mapping` 由同一批 rows 生成 `MAPPING.json` 与 `MAPPING.md`，正文附录由唯一 `render_appendix` 渲染（`mapping-appendix.tex` + `ai-disclosure.tex`）。** `mapping_reading` 核 json ↔ md ↔ 附录逐字一致（`md_drifted`/`mapping_paper_mismatch`/`mapping_orphan` 等）；定义行 `File` 为定义所在正文（通常 `main.tex`）；`MAPPING.json` 顶层记 `lean_enabled`，读侧按记录档渲染。

**B43 — 论文写前门：`papermapping.paper_quality_problems` 拦定义晚于定理、未用引理、重复证明步骤、台账元话语，只在完整论文形态生效。** 台账引用只在 MAPPING 与附录：正文零 `stmt:` 不拒，正文只写数学。

**B44 — 签与稿的登记义务闭环：** 签了而 B 未收录（`sign_without_row`/`open_owed`）拦门；同正文已由另一稿登记在唯一槽时 `registration_gap` 回落为已收录（`same_body_registered`）；pending 签由 `pending_sign_covers` 认领；新版本干净成立自动清旧重送/修复义务（`resubmit_cleared`），作废行不算清账，已放弃命题义务作废。

**B45 — 二阶段优化：自动只给没有真 V 签的稿；已有真 V 签的不自动、不拦 B 收工，改为点名优化。** 点名只看是否已优化；优化中状态 fail-closed；副本不当源稿；已有副本不重复开；优化稿归属提交者 B；续跑 S6 与继承复位在 `open_polish_read`。

**B46 — 继承与路径：** `--inherit-from … --preserve-ids` 保留源号并抬 counters；未继承旧引用撞新号受控拒；只带已签路径与好概念；`proof_no` 重排同步证据位；未继承稿上的旧 fault 不把继承签判成 `sign_then_fault`；稿号路径不回跳；孤儿稿按占用终态、同实例在飞、同族多活实例与同实例接回处理。

### H. 审计与保护面纪律（B47–B51）

**B47 — 三态与 fail-closed 是底线。** 「读不出来 ⇒ 当通过」「没查 ⇒ 当没问题」都是缺陷；`checked=False` 要向上传播成 `unknown`。

**B48 — FC-27 禁改区（`.noai-paths` 与 `AGENTS.md` 副本逐条一致）：** 覆盖求解器核心算法、证明检查器桥接、来源解析去重、schema 迁移（`schema.py`/`store.py`）、评测口径（`closing.py` 八格）、发布部署脚本、权限与审计七类（清单见 `.noai-paths`）。命中即停：由人编写或逐行走查，需 2 名 reviewer 批准；`scripts/noai_gate.py` 退出码 0/1/2 是三态。

**B49 — 判据底线：不 `skip`/`xfail`、不放宽断言、不抬「三格」。** `tests/` 是本机开发门、不随仓库交付；公共文档不承诺测试数，除非写明读数日期。

**B50 — 体量软基线：`specs/*.py` 每份不超过 800 行。** 只许拆小不许抬基线；新模块登记进顶层模块表与读图；探针与证据放 `temp/`。

**B51 — 审计面只追加：`events.jsonl` 是重建的唯一输入，写口不许绕过 `store.tx` 改快照；删除经 `Tx.delete` 落整行；`verify.verify_all` 与 `rebuild` 是两条独立核对。** 收工前用 `agentflow --root <ws> verify`；不把读数当规格。

## §4 已退场或不再成立

- `eval_results` 表已退役；`concepts` 已并进 `statements`（`kind="concept"`）；`paper` 收工格已退役。
- 旧顶层 `agent_e.py` 等已是 `agent_<x>/` 包；L 形式化归 L，E 不签 formal 位。
- `proof_no` 不再写进 V 签；旧式继承曾截断日志的，走 `repair --backfill-inherit-baseline`。
- 「已签稿也要自动进二阶段」与「M 可为清 pending 劝退真研究」已撤（p411）。
- 未启用的 `out/clock/handoffs.json` 交差账不是父侧静默判据（父侧看 `conductor.agent_state`）；见 `PART-LEDGER-AND-STORE.md`。
- `draft/` 与 `temp/` 下的旧审计、旧报告、旧草稿不是现行依据。

## §5 维护规则

1. 改行为先改实现与判据，再改基线；只改文档去「追认」代码是把基线变成事后记录。
2. 依据写符号（`file.py::symbol`）或现算命令，不抄行号与随窗口漂的数字。
3. 写集、边、动作、工具数现算；大改后跑 `python -B scripts/check_doc_refs.py` 与 `python -B scripts/check_doc_numbers.py`。
4. 条款编号（B01–B51）保持稳定：新增走追加，不把旧编号移作他用。
