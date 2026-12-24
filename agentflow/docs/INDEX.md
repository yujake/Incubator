# agentflow/docs/INDEX —— 文档索引

本索引列出 `agentflow/docs/` 下全部 Markdown 文档，说明每份讲什么、按什么定位阅读。所有文档均按当前源码手写，事实以 `src/agentflow/` 的代码、命令输出与测试为准；文档不是规格的第二来源，也不是脚本自动生成的。

**维护规则**：新增、改名或删除一份 `docs/*.md` 时，同时更新本表与 [`README.md`](README.md) 的路线；`MIN_DOCS = 45` 是文档覆盖测试的反真空下限，不是文档数量的目标。当前实际份数以 `(Get-ChildItem agentflow/docs/*.md).Count` 为准（2026-12-24 定稿：**64 份**）。

## 一、总览与设计

| 文档 | 讲什么 | 定位 |
|---|---|---|
| [`README.md`](README.md) | 文档阅读指南：不同读者先读什么、文档地图、读前须知 | 入口 |
| [`INDEX.md`](INDEX.md) | 本索引：每份文档的一句话与定位 | 索引 |
| [`WHY-AGENTFLOW.md`](WHY-AGENTFLOW.md) | 为什么做它：三个问题、四个落点（机制/盘上证据/边界）、设计目标 vs 已实现、人在哪介入、成本与 10 分钟路线 | 当前 |
| [`DEMO-READING.md`](DEMO-READING.md) | 两个真机 demo 的中文读法：triangle / my-research-6、证据链例子、开网页与复算命令、读者陷阱 | 当前 |
| [`SYSTEM-INTRO.md`](SYSTEM-INTRO.md) | 系统总览：目标、八层架构、十一角色、16 张表、运行生命周期、收工门、证据与签名链、边界 | 当前 |
| [`LATEST-DESIGN-2026-12.md`](LATEST-DESIGN-2026-12.md) | 2026-12-19 至 12-24 的最新设计：p410/S-4、p411、D-1/D-4、F5/F7/F8、定义来源、MAPPING、自愈/优化/继承等；每条给源码位置与用户影响 | 当前 |
| [`DESIGN-BASELINE.md`](DESIGN-BASELINE.md) | 现行设计原则与不变式：角色边界、写权、证据与签、收工门、上限、禁改区 | 当前 |
| [`SYSTEM-COMPONENTS.md`](SYSTEM-COMPONENTS.md) | 组件总览：一次运行里各组件负责什么、核心实现模块与符号 | 当前 |
| [`DEVELOPMENT-SPEC.md`](DEVELOPMENT-SPEC.md) | 开发规范：分层、六条硬纪律、Definition of Done、测试规范、禁改区、提交与评审 | 当前 |
| [`SYSTEM-CAPABILITIES.md`](SYSTEM-CAPABILITIES.md) | 系统机制总览：按机制域盘点系统实际有什么、怎么运转、谁来接触、边界与深读文档 | 当前 |
| [`ARCHITECTURE.md`](ARCHITECTURE.md) | 多智能体运行架构：host/CLI→AgentLoop→Conductor→子代理实例→scheduler→store/tools→closing/webui；确定性代码与 LLM 判断的分工、并发/深度/失败回传 | 当前 |
| [`ROSTER-AND-DISPATCH.md`](ROSTER-AND-DISPATCH.md) | 名册与派发：roster 文件/`instance_code`、tasks/board、summon/summon_many/preflight/policy/waves、D-1/D-4、p411 多开子智能体与按写集分波 | 当前 |
| [`COMMUNICATION-AND-HANDOFF.md`](COMMUNICATION-AND-HANDOFF.md) | 通信与交接：用户↔M、父↔子 inbox/mailbox/ack/stop notice、板项与义务、handoffs、adopt_claim/孤儿、秘书转签、未处理读数 | 当前 |
| [`CLOCKS-AND-TIMERS.md`](CLOCKS-AND-TIMERS.md) | 时钟与计时器：clock.* 工具、状态文件、等待/超时/醒来、lifeline、预算与墙钟、patrol 周期 | 当前 |
| [`MONITORING.md`](MONITORING.md) | 监视与巡检：conductor.patrol/patrol_verdict、监控回合、watch/state/board、pendingheal/selfheal、verify/doctor/stats gates 与读侧投影 | 当前 |
| [`MANUSCRIPT-NUMBERING.md`](MANUSCRIPT-NUMBERING.md) | 稿号/程序号体系：manuscriptfamily 族、发号与六位号、work vs manuscripts、多稿/多证明、proof_no 退场、继承重编号 | 当前 |
| [`VOID-AND-RETIRE.md`](VOID-AND-RETIRE.md) | 销号/作废/放弃/取消/退场：void_items、void_experiment+evidence_supersession、五档放弃+S-4、证伪、retire/stop/cancel/status | 当前 |
| [`LEDGER-MECHANICS.md`](LEDGER-MECHANICS.md) | 台账机制深潜：行/事件模型、Tx 提交/锁/原子写、ID/counters/幂等、claim/lease、verify/rebuild、读侧可见路径 | 当前 |
| [`READING-MAP.md`](READING-MAP.md) | 代码阅读地图：想改什么就读哪些源文件/符号，按主题而不是行号组织 | 当前 |
| [`GLOSSARY.md`](GLOSSARY.md) | 术语表：角色、板项、交接、台账、三态、收工门八格、等级/档位、教法、提示词版本等 | 参考 |
| [`LIMITS-AND-NON-GOALS.md`](LIMITS-AND-NON-GOALS.md) | 已知限制、不做清单、可证伪条件，以及真实运行的成本与边界 | 当前 |

## 二、台账、证据与工具链

| 文档 | 讲什么 | 定位 |
|---|---|---|
| [`PART-LEDGER-AND-STORE.md`](PART-LEDGER-AND-STORE.md) | 16 张在用表的契约、文件落点、原子写、事务/锁、ID 分配、事件重放 | 当前 |
| [`PART-EVIDENCE-AND-SIGNS.md`](PART-EVIDENCE-AND-SIGNS.md) | 证据五元位与等级、V 三转与签名、穷举/Lean 两条机器核验路径、引文回验、秘书与审稿修复轴、签后风险 | 当前 |
| [`PART-ARTIFACTS-LEDGER.md`](PART-ARTIFACTS-LEDGER.md) | 产物台账 `ARTIFACTS.jsonl`：谁写、写什么、与磁盘如何对账 | 当前 |
| [`TWO-AXES-GRADE-AND-KIND.md`](TWO-AXES-GRADE-AND-KIND.md) | 等级是唯一的轴：五元位→等级（`derive_grade`），`evidence_kind` 只是历史反算名；词表、换算、典型样例与误区 | 当前 |
| [`LEAN-MODES.md`](LEAN-MODES.md) | Lean 开/关两档：各角色可用动作面、证据上限、收工门读数差异、`lean_disabled` 与 `no_backend` 区别 | 当前 |
| [`FORMAL-TOOLCHAIN.md`](FORMAL-TOOLCHAIN.md) | Lean 4.7 工具链桥接：检查器路径、安装/自检、验证结果分类与失败处理 | 当前 |
| [`GUARDS.md`](GUARDS.md) | 护栏：产物畸形判据、系统自动写点、种子投放、实验写闸与落点闸各自做什么与入口 | 当前 |
| [`NOAI-GOVERNANCE.md`](NOAI-GOVERNANCE.md) | FC-27 禁改区治理：哪些路径受保护、谁能批、需要几名 reviewer、台账与门语义 | 当前 |
| [`KNOWN-UNWIRED.md`](KNOWN-UNWIRED.md) | 已登记未接线的工具模块（如 `cache_tools`），机器可读区块与盘上集合对拍 | 当前 |
| [`WORKSPACE-LAYOUT.md`](WORKSPACE-LAYOUT.md) | 工作区目录与文件命名规范：系统固定、系统生成、有限自由三类；稿号/编号规则 | 当前 |
| [`DIAGNOSTIC-READINGS.md`](DIAGNOSTIC-READINGS.md) | 诊断读数：`doctor`、`verify`、`stats gates`、`closing` 等读数的含义与三态解释 | 参考 |

## 三、角色与协作

| 文档 | 讲什么 | 定位 |
|---|---|---|
| [`ROLE-SPECS.md`](ROLE-SPECS.md) | 十一角色的规范：职责、不负责什么、动作表、召唤边、写集、状态机与关键不变量 | 当前 |
| [`ROLE-GUIDE.md`](ROLE-GUIDE.md) | 角色速览：每个角色一句话职责、主要产物、协作对象与关键边界 | 当前 |
| [`ROLE-SPECS-APPENDIX.md`](ROLE-SPECS-APPENDIX.md) | 动作/工具面核对表：按当前代码现算各角色动作数、工具数、只读例外与核对要点 | 当前 |
| [`ROLE-A.md`](ROLE-A.md) · [`ROLE-B.md`](ROLE-B.md) · [`ROLE-C.md`](ROLE-C.md) · [`ROLE-D.md`](ROLE-D.md) | A 文献检索、B 登记/手稿、C 确定性分析、D 研究 | 当前 |
| [`ROLE-E.md`](ROLE-E.md) · [`ROLE-F.md`](ROLE-F.md) · [`ROLE-G.md`](ROLE-G.md) · [`ROLE-H.md`](ROLE-H.md) | E 实验、F 证明、G 成文、H 审稿 | 当前 |
| [`ROLE-V.md`](ROLE-V.md) · [`ROLE-L.md`](ROLE-L.md) · [`ROLE-M.md`](ROLE-M.md) | V 验证签发、L Lean 形式化、M 主控 | 当前 |
| [`CHAINS.md`](CHAINS.md) | 情形总览：遇到什么情形读哪份、谁参与、看哪些表/门；替代旧的角色分组链 | 当前 |
| [`CHAIN-RETRIEVAL.md`](CHAIN-RETRIEVAL.md) | 情形：研究缺文献/要补外部证据——A 检索、候选判收/登记、B 抽取整理、清表与失败读数 | 当前 |
| [`CHAIN-CONJECTURE-TO-THEOREM.md`](CHAIN-CONJECTURE-TO-THEOREM.md) | 情形：从问题/猜想/定义到可引用定理——D 立题、E 实验、F 证明、V 签、B 收录升档、C 分析 | 当前 |
| [`CHAIN-PAPER-AND-REVIEW.md`](CHAIN-PAPER-AND-REVIEW.md) | 情形：从已签结论到可交论文——M/G/H、MAPPING 与写前门、复审、论文编译、收工门 | 当前 |
| [`CHAIN-FAULT-REPAIR.md`](CHAIN-FAULT-REPAIR.md) | 情形：V 打回、H finding、签后 fault、定义缺失/放弃——修复、重签、复审 | 当前 |
| [`CHAIN-OPTIMIZE.md`](CHAIN-OPTIMIZE.md) | 情形：二阶段优化/点名优化/概念良定义补证——谁开稿、谁重签、何时不要求 | 当前 |
| [`CHAIN-STOP-RESUME-INHERIT.md`](CHAIN-STOP-RESUME-INHERIT.md) | 情形：停跑、续跑、自愈 S1–S6、继承/转交/认领、孤儿稿 | 当前 |

## 四、用户、运维与验收

| 文档 | 讲什么 | 定位 |
|---|---|---|
| [`INSTALL-AND-FIRST-RUN.md`](INSTALL-AND-FIRST-RUN.md) | 从 clone 到第一次 `--dry-run`：安装、建工作区、预览、读记录；零模型、零花费 | 当前 |
| [`USER-GUIDE-CLI.md`](USER-GUIDE-CLI.md) | CLI 手册：四组命令、init/start、`--dry-run`/`--json`、看进度、插话/答问/叫停/续跑、常见错误与退出码 | 当前 |
| [`USER-GUIDE-WEB.md`](USER-GUIDE-WEB.md) | Web 手册：起服务、只读/`--allow-writes`、九个导航页、40 条 API、CSRF、状态码与限制 | 当前 |
| [`CLI-CONTRACT.md`](CLI-CONTRACT.md) | `inspect` 组 `--json` 的机器可读契约：外层四格、`data` 字段、三态语义 | 当前 |
| [`USER-TEST.md`](USER-TEST.md) | 人读的上手验收剧本：离线步骤与一次付费真机的检查点 | 当前 |
| [`PAPER-WRITING-PLAYBOOK.md`](PAPER-WRITING-PLAYBOOK.md) | 从台账到论文的写作路线与写前门：定义顺序、引理使用、重复步骤、MAPPING 与附录、AI 声明等 | 当前 |
| [`TEACHING-VERSION-BUMP.md`](TEACHING-VERSION-BUMP.md) | 抬提示词版本时要同步更新的位置：版本号、十一格摘要、两份 golden、PROMPT-HISTORY、缓存预热与相应测试 | 当前 |
| [`PROMPT-HISTORY.md`](PROMPT-HISTORY.md) | 提示词与教法版本沿革：从 p377 到 p411 的关键变化（末节 p411） | 历史（沿革） |
| [`PRESET-RETIREMENT.md`](PRESET-RETIREMENT.md) | 预设机制退役后的现状：A 的检索正文住在 `specs/a.py`，运行时值走 settings/config | 历史说明 |
| [`USER-END-DSH-STYLE.md`](USER-END-DSH-STYLE.md) | 用户端界面风格与协作纪律：DSH 视觉令牌、九页/十路由/40 接口、写面授权、样式边界与开发纪律 | 参考 |
| [`REPRO-eval-results-no-producer.md`](REPRO-eval-results-no-producer.md) | 退役表 `eval_results` 没有生产者的复算证据 | 证据 |

## 五、怎么用这些文档

- **先看当前，再看沿革。** 当前行为读总览/设计/角色/用户指南；`PROMPT-HISTORY`、`PRESET-RETIREMENT` 等解释来源与旧口径，不能用它们判断今天怎么做。
- **数量与路径要现算。** 文中的数量、路径、命令是可复核读数；请使用 `agentflow --help`、`python -m agentflow tools`、`python -B -m pytest --collect-only -q tests` 或直接读源码确认。
- **不要依据文档写文档。** 文档的事实基础是当前代码；如需修改文档，请按 `DEVELOPMENT-SPEC.md` 的验证方式核对源码并同步更新本索引。
