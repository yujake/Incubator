# SYSTEM-INTRO —— agentflow 系统总览（2026-12-24）

## 一、这是什么、给谁

`agentflow` 是面向数学研究的多智能体协同框架。用户给一句研究意图，主控 M 把活派给职责互不重叠的角色（检索、登记、分析、研究、实验、攻坚、成文、审稿、验证、形式化），每一步落进**追加式台账**，结论要带**可回验的证据与签名**，最后由**收工门**判「能不能交」。

它不是「一个模型一口气答完」的聊天壳，而是一个**持久工作区**：同一个 `<ws>/` 里同时有数据表、事件流、会话、手稿、产物与签；换一趟、换一个实例、换一个进程，账都还在。系统做三件事：把数学工作拆给可问责的角色、把每条结论钉到可复算的证据上、把「做完了」与「能交」分开判。

当前口径（2026-12-24 现算）：`PROMPT_VERSION = "p411"`；**11 个角色**（10 个专家 `A B C D E F G H V L` 加主控 `M`）；**16 张在用表**（另一张 `eval_results` 已退役）＋ `data/events.jsonl`；**68 个动作**（M 可直接派出 57 个）；**8 格收工门**、格有五态；Lean 默认关。

读者与入口：

| 读者 | 建议从哪读 |
|---|---|
| 第一次拿到仓库的人 | 本节 → 第二、三节 → `docs/INDEX.md`（文档地图） |
| 要跑一次的人 | 第二、六、七节；命令细节见 [USER-GUIDE-CLI.md](USER-GUIDE-CLI.md) 与 [USER-GUIDE-WEB.md](USER-GUIDE-WEB.md) |
| 要改代码的人 | 仓库根 `AGENTS.md`（工作方式 R1–R10）→ [DESIGN-BASELINE.md](DESIGN-BASELINE.md) → [DEVELOPMENT-SPEC.md](DEVELOPMENT-SPEC.md) |
| 要判断「结论能不能信」的人 | 第七、八节；细读 [PART-EVIDENCE-AND-SIGNS.md](PART-EVIDENCE-AND-SIGNS.md) |
| 想知道最近改了什么的人 | 第十节 → [LATEST-DESIGN-2026-12.md](LATEST-DESIGN-2026-12.md) |

**权威次序**：当前代码与判据 > 声明层（`specs/`）> 手写规格与说明。文档是地图，不是规格；表行数、工具数、测试数都是读数，需要时现算。

## 二、运行形态与入口

一次运行在 `agentflow/` 产品根下（或安装后的 console script `agentflow`）：

| 形态 | 典型命令 | 做什么 |
|---|---|---|
| 多角色研究 | `python -m agentflow --root <ws> start --task "…"` | 缺省 `--mode auto`；给 `--project` 按项目推断，否则把任务交给 M 跑多角色循环；`--mode research` 仍有效 |
| 单角色一趟 | `… run run-agent B --task "…"`（`--mode role`；角色是位置参数） | 只跑一个角色，补一趟或调试 |
| 主题管线 | `… start --mode topic` / `… run topic` | 检索→抽取→跑题的小闭环 |
| 只读网页 | `… serve web --port 0`（或旧名 `… web`） | 看会话、台账、证据、预算；缺省只读，`--allow-writes` 才开写 |
| 离线自检 | `… inspect doctor --selfcheck`、`… inspect verify`、`… run closing` | 零模型，验证本机与记录链路 |

- CLI 是四组 30 个子命令：`incubate`（init/start/stop/status/answer/inbox/submit/interject）、`inspect`（status-report/stats/evidence/artifacts/analyze/tools/cache/budget/doctor/verify）、`run`（topic/pipeline/run-a/run-b/run-agent/repair/rebuild/project/closing/reconcile-orphans）、`serve`（web/demo）。旧命令名仍可直接敲，`--help-legacy` 给对照。`demo` 子命令已退役，只给替代指引并以 exit 2 退出（与仓库根的 `demo/` 工作区无关）。
- `start --dry-run` 只出计划、不调模型、不写盘；`--resume` 续跑；`--no-selfheal` 关掉启动自愈；`--root` 要在命令/组名之前。
- 运行期强依赖只有 `filelock` 与 `PyYAML`（Python ≥ 3.11）；PDF 解析、OCR、浏览器端到端是可选依赖。**没有模型 key 也能** `init` 工作区、`doctor --selfcheck`、读台账、跑 `verify`／`closing`；真跑模型没有 key 会以退出码 2 明说。
- **Lean 默认关**：关时 `formal.*` 三个工具不装配、角色 L 不可见（`leanscope`）；开时工具 129 件，关时 126 件。

## 三、八层架构

| 层 | 真身（源码） | 它保证什么 | 关键入口 |
|---|---|---|---|
| 数据层 | `schema.py`、`store.py`、`data/` | 表结构、原子落盘、多表事务、事件重放、ID 分配 | `Store.init` / `Store.tx` / `Store.rebuild` |
| 声明层 | `specs/*.py`、`capabilities.py`、`agentspec.py` | 谁能做什么、谁能叫谁、写哪些表——一份声明派生四张表 | `specs.action_table` / `edges` / `write_sets` / `non_summonable` |
| 工具层 | `tools/*.py`、`tools/base.py` | 模型可见工具面、只读角色结构性过滤、参数门、副作用/外部性两根轴 | `ToolRegistry.for_role`、`ToolRegistry.call` |
| 角色层 | `agent_a/` … `agent_v/`、`agent_l/` 等包 | 每个角色的确定性 handler 与动作 | `specs/<role>.py` 的 `SPEC.class_path` |
| 循环层 | `agent_loop.py`、`llmseam.py`、`modelgw.py`、`modelclient.py` | 一个角色的 ReAct 循环、模型缝、预算与计量、插话/挂机/停止 | `agent_loop.run_role`、`AgentLoop.run` |
| 编排层 | `conductor.py`、`scheduler.py`、`host.py`、`cli.py`、`runflow.py` | 派活/收行/名册/板项/秘书/并发/收工 | `Conductor.summon`、`summon_many`、`conductor.closing` |
| 质量层 | `closing.py`、`verify.py`、`gates.py`、`obligations.py`、`definitioncoverage.py`、`papermapping.py`、`scripts/` | 收工八格、一致性审计、义务闭环、定义覆盖、论文对应表、发布/禁改区门 | `closing.check_closing`、`verify.verify_all` |
| 用户面 | `cli.py`、`webui/`、`ui/`（Preact + Vite，产物在 `web/static/`） | 命令行四组入口与只读网页；9 个导航页 + 1 条 `/run/:sid` 详情路由，40 条 API（29 GET / 11 POST） | `python -m agentflow --help` |

**「声明只有一份」**：`specs/<角色>.py` 的 `ACTIONS` 与 `SPEC` 是权限面真身；`capabilities.CAPABILITIES` / `ALLOWED_EDGES` / `WRITE_SETS` / `NON_SUMMONABLE` 全由它派生。改 `specs/` 就是改权限面（属 FC-27 禁改区，要人审）；两层是否一致由 `capabilities.assert_capabilities()` 守。

## 四、11 个角色与协作

| 角色 | 做什么 | 动作 | M 可直接召唤 | 主要写表 |
|---|---|---|---|---|
| **A** 检索 | 检索、下载、抽取、待入库候选的裁决与入库 | 6 | 是 | `search_requests`、`literature`、`lit_candidates` |
| **B** 登记与手稿 | 命题登记/收录、概念与关系、手稿（B 稿）、待裁候选、优化副本 | 11 | 是 | `statements`、`relations`、`dependencies`、`literature` 等 |
| **C** 分析 | 概念图上的热点/路径/冷门/缺口/矛盾/证明链分析 | 10 | 是 | `analysis_reports`、`search_requests` |
| **D** 研究 | 立研究问题、消化报告、向 A 提缺口、把方向交给 E/F 并领回结果 | 14 | 是 | `documents`、`research_questions`、`search_requests` |
| **E** 数值/穷举实验 | 跑脚本实验、登记证据、穷举证书 | 4 | 是 | `experiments`、`conjectures` |
| **F** 攻坚 | 立项、一轮轮推进证明/归约、交证明稿 | 5 | 否（M→D→F） | `attack_plans`、`reprocess_requests` 等 |
| **G** 成文 | 写论文与对应表、编译 PDF、按 H 意见修订 | 7 | 是 | `documents`、`dependencies`、`review_findings` |
| **H** 审稿 | 审稿落发现、复审判 fixed/open、审引文语义、审定义覆盖 | 5 | 是 | `documents`、`review_findings` |
| **V** 验证 | 对一份证明连判数转、出签/打回 | 3 | 否（由 B/E/F 送审） | 无角色写集（签由秘书落） |
| **L** 形式化 | 写 Lean、跑检查、登记形式化实验行 | 3 | 否（由 B 唤起） | `experiments` |
| **M** 主控 | 派活、看板、收工判据、拆树、人机问答 | 0（工具 41 件） | 不可召唤 | 不写领域表（板项/任务/通信） |

**边（32 条）与召唤关系**：M 的直接出边是 `A B C D E G H`，没有到 F、V、L 的直接边——F 由 D 派（修复义务也经 D），V 由送审的 B/E/F 唤起，L 由 B 唤起。其余关键边：A→B；B→C/D/H/L/V；D→A/B/C/E/F；E→B/D/V；F→A/C/D/E/V；G→C/D/H；H→A/E；L→C；C、V 无出边。完整 11 行表见 [DESIGN-BASELINE.md](DESIGN-BASELINE.md) B07。

**写集**（`capabilities.WRITE_SETS`）决定谁能改哪张表：A 三张、B 六张、C 两张、D 三张、E 两张、F 四张、G 三张、H 两张、L 一张；V 与 M 为空。`statements` / `dependencies` 只经 B 的秘书写口，通用表工具不许直写（`store.direct_write_refusal`）。**并发按写集分波**：同一张表的活串行，写集不相交的活并发；`conductor.summon_many` 与 `scheduler.start_waves` 现判分波，同角色多实例要给不同 `instance` 标签。

**工具面**（Lean 开）：逐角色 A54、B40、C42、D58、E42、F49、G55、H46、V30、L32、M41；只读角色 C/H/V 拿不到未登记的写工具，已登记例外 9 件、通用簿记写工具 10 件。现算：`python -m agentflow.cli --root data tools`。

**一条典型协作链**：A 检索入库 → B 登记命题/概念并消化文献 → C 找缺口与证明链 → D 立问题、派 E 做数值/穷举、派 F 攻坚 → F 出证明稿 → V 三转审签 → B 收录进命题台账 → G 成文并写对应表 → H 审稿 → V 复审 → M 用收工门判定能否交。

## 五、数据与文件契约

**16 张在用表**（`schema.TABLES`；另有退役表 `eval_results`，新工作区不建、写侧拒写、旧文件只读）：

| 表（文件） | 记什么 | 主要写者 |
|---|---|---|
| `search_requests` | 检索请求、认领、结果/失败 | A、C、D、F |
| `literature` | 入库文献（题名、路径、`processed` 位） | A、B |
| `lit_candidates` | 待入库候选 | A |
| `relations` | 概念间关系 | B |
| `research_questions` | 研究问题（open/needs_evidence/researching/answered/dropped） | D |
| `conjectures` | 可检验猜想 | B、E、F |
| `analysis_reports` | C 的分析报告 | C |
| `reprocess_requests` | 重抽取请求 | B、F |
| `experiments` | 数值/符号/穷举/形式化实验（`status` active/voided） | E、L |
| `attack_plans` | F 的攻坚计划 | F |
| `documents` | 稿件行（`sections`/`claims`、`status`、`review_verdict`） | D、G、H |
| `dependencies` | 依赖边（`used_by` ↔ 来源） | G |
| `statements` | 命题台账（命题/概念行；`kind`、`status`、`proofs`、`bits`、`manuscripts`） | B |
| `review_findings` | H 的审校发现 | G、H |
| `tasks` | 任务与板项（`status`、`item_state`、`input_key`、`artifacts`） | 主控/框架 |
| `usage_ledger` | 模型用量与费用账 | 计量层 |

**文件契约**（工作区 `<ws>/`）：

- `data/<表名>.json`：`{"schema_version": 2, "rows": [...]}`；`data/events.jsonl`：只追加事件（`seq`/`ts`/`batch`/`op`/`table`/`row`/`actor`/`note`）；`data/counters.json`；`data/.locks/`；`data/.backup-*`。表是快照、事件是重建的唯一输入；事务先写事件（末尾带 `op="commit"`）再写快照。
- `manuscripts/<角色>/`：`f-proof-<稿号>.md`（F）、`b-proof-…`（B）、`e-proof-…` / `e-num-…`（E）；稿号是各自角色的一套号。稿头有命题号、命题类型、依赖段等元信息；正文规范名之外的名字多为 legacy。
- `out/vsigns/<正文sha>.json`：签正本（`schema="vsign/1"`，身份是正文 sha 与稿路径，**不写 `proof_no`**），另 `issued.json` 派生索引；`verifications/<命题号>.jsonl` 与 `verifications/pending/<sha>.jsonl` 是 V 的逐转台账。
- `out/package/`：论文包（`main.tex`、`main.pdf`、`MAPPING.json`、`MAPPING.md`、`mapping-appendix.tex`、`ai-disclosure.tex`、验收表）。MAPPING 由 `papermapping.write_mapping` 一次生成，md 与附录都由同一批行渲染；`MAPPING.json` 顶层记 `lean_enabled`。
- `work/handoffs.jsonl`：交接手稿（`to`/`summary`/`body`）；`out/clock/handoffs.json` 是**未启用**的交差账（`HANDOFF_LEDGER_STATE="unused"`），父侧看的是 `conductor.agent_state`。两者同名不同物，详见 [PART-LEDGER-AND-STORE.md](PART-LEDGER-AND-STORE.md)。
- `sessions/*.jsonl`（会话事件流）、`runs/*.json`（每趟运行记录）、`out/clock/`、`out/report/`、`out/experiments/`、`library/`。

**事务、锁、原子写**：多表事务经 `store.tx`；按 `LOCK_ORDER` 取表锁（`counters` 最后），再取写者锁 `_writer.lock`；提交块合并 counters → 追加事件 → 逐表原子写（唯一临时名 + `fsync` + 带 6 秒预算重试的 `os.replace`）。任一表校验失败或写失败 ⇒ 整笔不生效。`events.jsonl` 的坏行不中断重建；`rebuild` 只重放完整批并核对 `inherit_baseline` 锚点。详见 [PART-LEDGER-AND-STORE.md](PART-LEDGER-AND-STORE.md)。

## 六、一次运行的生命周期

1. **`init`**：建 16 张空表、counters、空事件日志；`--inherit-from …` 可从旧工作区继承（`--preserve-ids` 保留源号，碰撞受控拒）。
2. **`start`**：装配 `Store`、工具注册表、模型缝与主控；缺省先跑启动自愈（S1 死父项、S2 写权占用/孤儿、S3 缺修复义务、S4 空签载体、S5 未签概念补证、S6 优化续跑；`--no-selfheal` 可关）。M 的顶趟由 `open_top_level_run` 开，落 `tasks` 一行（`role=M`），与其它运行同一套事件流。
3. **派活**：M 在工具/形状面 `summon` 或 `summon_many`；`conductor.check_action`/`check_edge` 过权限与上限，写子任务行（`parent_task_id` 链），按写集分波并发执行；需要等待/提醒时开板项（`tasks` 里的 `kind` 行）与计时器。
4. **各角色循环**：每个角色的 `AgentLoop.run` 读提示词 + 当前盘面，按步调用工具或形状（`tool` / `summon` / `summon_many`）；产物落手稿、台账、实验、分析报告；消息经邮箱/板项传递。`conductor.patrol` 可在监控回合巡检全树；`ack` 消项；停止通知由框架在读到时代 ack。
5. **证据与签**：F 出稿 → V `verify_proof` 三转；干净且够票 ⇒ 秘书发签，收方秘书落稿头签块与台账位 → B 收录进 `statements`。E 的穷举走机械会审与 `need=1`；L 的 Lean 走 `formal.record`。
6. **收工**：M 在交 final 前必须跑权威的 `conductor.closing`（完整八格 + 项目根/报告路径）；`closing_verdict` 给 `pass/fail/unknown`。M 的 `final` 只有在 `closing_final_authority` 放行后才成立：门判不过或没查成会改写 `stop_reason`（`closing_failed` / `closing_unknown`），不许拿「做完了」冒充「能交」。
7. **停止与续跑**：用户 `stop`（强停/优雅停）、预算耗尽、无进展、`request_interrupt`、父停子（子树作用面）各有 stop 码；未完成板项转 `block`，靠证据或 ack 收口；`--resume` 续跑；`repair` 处理修复/重建/对账（`reconcile-orphans`）。退出码见下节。

## 七、收工八格、五态与退出码

八格（`closing.DEFAULT_CHECKS`，顺序固定）：

| 格 | 判什么 |
|---|---|
| `contradictions` | 没有未裁决的矛盾：`dependencies.status` 为 disputed/refuted、命题 disputed、稿件 unresolved_review 等都要清 |
| `load_bearing` | 承重结论（正文里 `evidence_kind="proof"` 的断言）必须有机器核验凭据或已降档 |
| `delivery` | M 的 `final` 有收件人与投递/已读读数，且交付本体在既有落点（final / documents / 论文包 / 工作报告） |
| `user_pending` | 没有还在等用户回答的问题 |
| `substance` | 实质产出：`documents`/`relations`/`experiments`/`review_findings`/`statements` 至少一张非空 |
| `acceptance` | 验收表的机器可判行逐行现算（含被引定义覆盖、待消化文献等）；读不懂的行记 unreadable、整格 unknown |
| `artifact_ledger` | `ARTIFACTS.jsonl` 与盘上一致：`missing`/`unreadable` 判 fail，只有 `changed` 记 pass + warning |
| `literature_pending` | 待入库候选表 `lit_candidates` 没有 pending，且当前委托已清表；表读不到 ⇒ unknown |

**五态**（`closing.CELL_STATUSES`）：`pass`（查过且好）、`fail`（查过且坏）、`unknown`（没查成）、`na`（没有可判对象）、`blocked_pending_fix`（缺陷已判出、修复义务未修完，确定的不能交）。`na` 不进分母，也不是 pass。收工门另有四道读数里的闸（`dependency_face`、`review_verdict`、`v_sign_obligations`、`review_acceptance`）：其中任一没查成，整份结论落 `unknown`，退出码 2。

**一份权威结论**（`closing.closing_verdict`）：`verdict=pass` 要求没有 fail/unknown 格、至少一格 pass、`m_says_done` 为真、`retire.complete`、`programs.ok`、无 blocker、四道闸都查成；八格全 `na` ⇒ `unknown`。`machine_pass` 是八格轴读数（八格全 pass 且无 blocker；有 `na` 必为 false），**不参与**权威判定；`can_close` 由 verdict 派生：pass→True、fail→False、unknown→None。退出码：`tri_state_exit_code` = 0/1/2。

运行级退出码（`cli.EXIT_CODE_BY_STOP`）：0 正常完成（给了 final）；1 = 行为异常或收工门判不过（如 `closing_failed`；`final_refused` 归 5）；2 研究启动失败或收工没查成（`closing_unknown`）；3 等用户；4 被用户/父/预算叫停；5 自行停止但没有 final（`no_progress_limit`、`escalated`、`final_refused`）。未登记的 `stop_reason` 安全侧记 1。

收工门与本节的对应由 `tests/test_the_gate_table_lists_every_cell.py` 钉住（`closing` 模块文档里的表行必须与 `DEFAULT_CHECKS` 逐条对应）；「一份权威结论」由 `tests/test_rootgate_verdict_is_the_single_conclusion.py` 钉住。真机示例：`demo/triangle` 最终 `7 pass + 1 na(load_bearing)` ⇒ `can_close=true`、`machine_pass=false`（仅因 na）、`failed=[]`、exit 0——na 不是失败，也不是 pass。

## 八、证据与签名链

一条断言要走到「可当依据」，大约经过：

1. **五元位**（`evidencebits.BIT_NAMES`）：`numeric`（E：数值/穷举）、`proof`（F：证明过程）、`reviewed`（V：真签）、`formal`（L：Lean，逐路径）、`audited`（H：审校徽标）。每位有固定 owner，读侧现算，角色不许自报。
2. **等级**（`derive_grade`）：`conjecture < strong_conjecture < pre_theorem < theorem`；`pre_theorem` = 证明 ∧ V 签；`theorem` = 证明 ∧（Lean 验证 ∨ 穷举证书）；`concept` 短路 `not_applicable`；证伪签/反例直接「错误」并否决其他等级；`evidence_kind` 只是等级反算的历史列。
3. **引文回验**：写侧 `check_quote`（True/False/None），读侧 `quote_state` 五档（`verbatim`/`semantic`/`mismatch`/`unchecked`/`no_evidence`）；「语义相同」由 H 的 `judge_quote_semantics` 判；说通过却拿不出区间 ⇒ `no_evidence`，不算通过。
4. **V 三转**：一次 `verify_proof` 对同一份正文连判 `SIGN_STREAK_NEED` 转（缺省 3，可设 1/2/3；E 穷举 `need=1`）；任一转 fault 立即打回；同一份正文按时间跨送审累计，fault 后不再攒票。
5. **签**：发签权在 V 的秘书（`sign_counting` 从台账现数，不问模型）；`out/vsigns/<sha>.json` 记 `artifact_sha`、`artifact_path`、`verdict="成立"`、`streak`/`need`、`counted_by`、`passes`、`written_by`、`envelope`；一稿一签，不覆盖。
6. **落**：收方秘书（`secretary:F/B/E`）把签块写回手稿、把 `reviewed_by_proof` 落进台账；B 收录后命题行的五元位翻真、等级抬档。
7. **链**：正文 sha 是唯一定位——稿改了 sha 变，旧签即“过期”；签后出 fault 撤签（`sign_then_fault`）；有签证明不得放弃；签后放弃只列交付风险并留痕。

完整规则（五元位、等级、三转、穷举/Lean、引文、秘书、签后风险）见 [PART-EVIDENCE-AND-SIGNS.md](PART-EVIDENCE-AND-SIGNS.md)。

## 九、判据与本机门

- `tests/` 是本机开发门，**不随仓库交付**；干净 clone 中跑不了。发布/交付面上可跑的是 `scripts/` 与 `tools/` 里的检查（`noai_gate.py`、`lint_rules.py`、`check_doc_numbers.py`、`check_doc_refs.py`）以及各只读命令。测试数随文档/测试改写增删而变，**以当次 `python -B -m pytest --collect-only -q tests` 为准**（2026-12-24 文档整理后一轮：16,502/16,532 collected，30 deselected（旧读图行数判据退役 2 条；本地夹具缺失的继承判据记为 skip，仍在 collect 内）；2026-12-23 HEAD `22a2c7b0` 的 B2 终轮 16,676 passed / 17 skipped / 0 failed 是旧读数，不能当今天的 collect）。
- **三态退出码**贯穿 CLI 与检查脚本：0 查过且好 / 1 查过且坏 / 2 没查成。`noai_gate.py` 对禁改区（FC-27）命中给 1（需人审），`--git` 不给基线时空改动集判 2。`.noai-paths` 清单现有 **71** 条 glob / **68** 条唯一路径 / **7** 个分组（solver-core、prover-bridge、provenance-dedup、schema-migration、eval-criteria、release-deploy、auth-audit），与仓库根 `AGENTS.md` 里的副本逐条一致。
- **判据的生产点与读数点**：`closing` 产出八格与 `verdict`，`verify` 产出跨表不变量，`webui/readers.py` 与 `readout` 只读投影；同一事实不许在两处各算一套。运行内与运行外读同一份盘。
- 与本节机制对应的本机判据示例（盘上都存在）：`tests/test_the_gate_table_lists_every_cell.py`、`tests/test_rootgate_verdict_is_the_single_conclusion.py`、`tests/test_store_r3_commit_order.py`、`tests/test_definition_provenance_gate.py`、`tests/test_mapping_requires_used_ledger_definitions.py`、`tests/test_optimization_resume_and_inherit.py`、`tests/test_paper_quality_gate.py`、`tests/test_m_prompt_protects_real_research.py`、`tests/test_d_conjecture_context_and_summon_many.py`。

## 十、最新设计摘要（2026-12-19 → 24）

这一窗外发生的设计变更集中为六组，细目、原因与源码符号见 [LATEST-DESIGN-2026-12.md](LATEST-DESIGN-2026-12.md)：

- **数学来源更硬**：定义只能来自台账 active 概念（`definitioncoverage`，缺定义 G 召 D），被引定义/命题不得随意放弃；`no_longer_needed` 对命题类须过独立必要性判定（`abandonnecessity`，S-4）；继承保留源号并做碰撞审计、只带已签路径与好概念、旧 fault 不污染继承签；V 的 `proof_no` 退场（签只认正文 sha 与稿路径）。
- **收口更诚实**：停机残项 `block` 只按证据或 ack 收口（`close_item_by_evidence`）；「有签证明不得放弃」；新版本干净成立自动清旧重送/修复义务；F 的修复义务经 D 派单；实验作废落 `evidence_supersession` 取代链（F8）；收工文案按盘上事实说（F5/F7）。
- **调度更贴真实研究**：p411 重写 M 的收工教法——pending 多不是坏读数、不得终止真研究、只清重复劳动、算力充足按写集多开子智能体；D 的派活必须带猜想语境才认猜想（D-1）；`summon_many` 按 target 拆行并并发（D-4）。
- **优化与自愈**：自动二阶段只给无真 V 签的稿、点名优化只看未优化、已有副本不重复开；S6 续跑把在册 B 的优化义务送回、销号则复位未优化；继承复位 polish 记号；S5 给未签概念开补证项。
- **论文面**：定义行的 File 指向 `main.tex`；`MAPPING.json` 记 `lean_enabled`，MAPPING.md 不再随读者 Lean 档漂移；附录说明压缩（EN 588 字 / ZH 288 字）；论文写前门（定义先于定理、未用引理、重复步骤、台账元话语）；台账引用只在 MAPPING/附录；审稿正轴在 status 不变时也落 `review_verdict`；停止通知读到即 ack、监控回合放行 `conductor.patrol`/`patrol_verdict`。
- **边界**：F6 未修（只命中旧工作区）；旧作废实验未回填取代链；p411 之后没有新真机；自愈 S5 仍对全表未签概念开项。

## 十一、真实边界

- **Lean 缺省关（受支持档位，不是缺陷）**：主定理通常是 V 签的文本证明（`pre_theorem`）；`theorem` 还要 Lean 机核或穷举证书，二者同级。没有 Lean 不等于不能做研究，只是按证据口径拿不到 `theorem` 那一档。
- **模型判断不是数学证明**：V 的 clean/fault、秘书的必要性/同一性判词、H 的语义审稿都是模型判断；它们被放在可复核的位置（有台账、有 sha、有门槛），但不等于形式化证明。
- **三态不许折平**：读不出来就是 `unknown`，不是 pass；`na` 不是 pass；`machine_pass` 不是权威；`can_close=true` 只在 `verdict=pass` 时成立。
- **测试不随仓库交付**：没有本机 `tests/` 的 clone 只能跑运行门（`scripts/`、`tools/`、CLI 只读命令）；发布检查以当次 `scripts/noai_gate.py`、`scripts/lint_rules.py` 与 `tools/release_all.py` 为准。
- **真机状态只在当次读数里**：`demo/triangle`（导出 `projects/triangle`，最终 repair13）的 `7 pass + 1 na(load_bearing)`、`can_close=true`、`failed=[]`、exit 0、PDF 10 页 / 253,786 B 是 2026-12-23 的读数；`demo/my-research-6` 是更早一例。它们不是可泛化设计。
- **已知残留**：F6（旧工作区 voided 实验的读侧口径）、旧作废实验行缺 `evidence_supersession`、旧工作区的历史孤儿/优化板项、S5 对全表未签概念开项；都不冒充已清。`temp/` 下的旧报告、旧审计与 `draft/` 下的旧草稿不是现行依据。
- **成本与时间**：真机是真实模型调用，花 token、花墙钟；`budget` 是安全阀。系统不承诺「一定出论文」，只承诺「出没出、能不能交，按盘上事实判」。

## 十二、延伸阅读

| 文档 | 讲什么 |
|---|---|
| [DESIGN-BASELINE.md](DESIGN-BASELINE.md) | 现行设计基线与 51 条不变式（角色/边/写集/门/签/上限/保护面） |
| [LATEST-DESIGN-2026-12.md](LATEST-DESIGN-2026-12.md) | 2026-12-19→24 每项设计变更：改了什么/为什么/用户可感知/源码符号 |
| [PART-LEDGER-AND-STORE.md](PART-LEDGER-AND-STORE.md) | 16 张表、落点、事务/锁/原子写/ID/事件重放、两个 handoffs |
| [PART-EVIDENCE-AND-SIGNS.md](PART-EVIDENCE-AND-SIGNS.md) | 五元位与等级、V 三转与签、引文、穷举/Lean、秘书、verify_fixes、签后风险 |
| [ROLE-SPECS.md](ROLE-SPECS.md)、`ROLE-*.md` | 各角色的职责、边、写集与动作面 |
| [USER-GUIDE-CLI.md](USER-GUIDE-CLI.md)、[USER-GUIDE-WEB.md](USER-GUIDE-WEB.md) | 命令与参数、网页页面与接口 |
| [DEVELOPMENT-SPEC.md](DEVELOPMENT-SPEC.md)、[GUARDS.md](GUARDS.md)、[LIMITS-AND-NON-GOALS.md](LIMITS-AND-NON-GOALS.md) | 开发规范、护栏、限制与非目标 |
| [GLOSSARY.md](GLOSSARY.md)、[INDEX.md](INDEX.md) | 术语与文档地图 |
| 仓库根 `docs/DEMO.md`、`demo/` | 真机演示工作区（`my-research-6`、`triangle`） |
