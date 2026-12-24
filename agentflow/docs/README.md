# agentflow 文档阅读指南

本文回答两个问题：拿到这套系统的人先读什么；要查某项机制时去哪里找。`agentflow/docs/` 下的文档都是按当前源码手写的事实说明（2026-12-24 定稿共 **64 份**：含叙述型角色深读、按情形组织的链、以及 ARCHITECTURE/ROSTER/COMMUNICATION/CLOCKS/MONITORING/MANUSCRIPT-NUMBERING/VOID/LEDGER/SYSTEM-CAPABILITIES 等深潜机制文档）；没有任何一份是脚本自动生成的，也没有一份把“别的文档或手稿”当作事实依据。每一条设计事实都能回到 `src/agentflow/` 的代码、命令输出或测试；文档与代码冲突时以代码为准。

## 一、先读哪几份

| 你是谁 | 建议顺序 | 读完能得到什么 |
|---|---|---|
| 第一次听说这套系统 | [`WHY-AGENTFLOW.md`](WHY-AGENTFLOW.md) → [`SYSTEM-INTRO.md`](SYSTEM-INTRO.md) → [`DEMO-READING.md`](DEMO-READING.md) | 它解决什么问题、四个落点靠什么机制、两个真实工作区里各做了什么 |
| 要安装并跑起来 | [`INSTALL-AND-FIRST-RUN.md`](INSTALL-AND-FIRST-RUN.md) → [`USER-GUIDE-CLI.md`](USER-GUIDE-CLI.md) → [`USER-GUIDE-WEB.md`](USER-GUIDE-WEB.md) | 从空工作区到第一次 `--dry-run`、起跑、看进度、插话/答问/叫停/续跑，以及网页端各页与写接口 |
| 想知道最近改了什么 | [`LATEST-DESIGN-2026-12.md`](LATEST-DESIGN-2026-12.md) → [`PROMPT-HISTORY.md`](PROMPT-HISTORY.md) | 2026-12-19 至 12-24 的新机制（p410/S-4、p411、D-1/D-4、F5/F7/F8、定义来源、MAPPING、自愈/优化/继承等）及其源码位置 |
| 要查设计是否合理 | [`DESIGN-BASELINE.md`](DESIGN-BASELINE.md) → [`PART-LEDGER-AND-STORE.md`](PART-LEDGER-AND-STORE.md) → [`PART-EVIDENCE-AND-SIGNS.md`](PART-EVIDENCE-AND-SIGNS.md) | 现行设计的不变式、台账与存储契约、证据与签名链 |
| 要改代码 | [`DEVELOPMENT-SPEC.md`](DEVELOPMENT-SPEC.md) → [`READING-MAP.md`](READING-MAP.md) → [`WORKSPACE-LAYOUT.md`](WORKSPACE-LAYOUT.md) → [`PAPER-WRITING-PLAYBOOK.md`](PAPER-WRITING-PLAYBOOK.md) | 改哪里、怎么验、六条硬纪律、Definition of Done、代码阅读地图、文件落点与论文写作门 |
| 要判断一个角色能做什么 | [`ROLE-GUIDE.md`](ROLE-GUIDE.md) → `ROLE-<角色>.md`（含关键工具逻辑与实现）→ [`ROLE-SPECS.md`](ROLE-SPECS.md) | 十一个角色的定位、能干什么、工作纪律、协作方式与关键工具实现 |
| 我遇到某个情形（缺文献/要证命题/论文待审/V 打回/停跑续跑/继承/优化） | [`CHAINS.md`](CHAINS.md) → 对应的 `CHAIN-*.md` | 按真实情形读：触发条件→步骤/分支→落点→门/拒信→结束与下一步 |
| 要读真机结果、复算或开网页看 demo | [`DEMO-READING.md`](DEMO-READING.md) → 根 `docs/DEMO.md` / `demo/README.md` | 两份 demo 各自做了什么、怎么复算（含现行门对 my-research-6 的差异）、怎么只读打开 |
| 要报缺陷或看限制 | [`LIMITS-AND-NON-GOALS.md`](LIMITS-AND-NON-GOALS.md) → [`KNOWN-UNWIRED.md`](KNOWN-UNWIRED.md) → [`GLOSSARY.md`](GLOSSARY.md) | 目前做不到什么、哪些属于不做的范围、术语各指什么 |
| 要读历史与复算证据 | [`PROMPT-HISTORY.md`](PROMPT-HISTORY.md)、[`PRESET-RETIREMENT.md`](PRESET-RETIREMENT.md)、[`USER-END-DSH-STYLE.md`](USER-END-DSH-STYLE.md)、[`REPRO-eval-results-no-producer.md`](REPRO-eval-results-no-producer.md) | 提示词版本沿革、预设退役后的现状、网页风格来源、退役表 `eval_results` 为何没有生产者 |

## 二、文档地图

| 分组 | 文档 | 一句话 |
|---|---|---|
| 总览 | `SYSTEM-INTRO.md` | 系统是什么、八层架构、十一角色、16 张表、一次运行的生命周期、收工门与证据链、真实边界 |
| 最新设计 | `LATEST-DESIGN-2026-12.md` | 2026-12-19 至 12-24 的十六项设计变更：改了什么、为什么、用户能感知到什么、源码在哪 |
| 设计基线 | `DESIGN-BASELINE.md`、`SYSTEM-COMPONENTS.md` | 现行设计原则/不变式；组件职责与对应源码模块 |
| 台账与证据 | `PART-LEDGER-AND-STORE.md`、`PART-EVIDENCE-AND-SIGNS.md`、`PART-ARTIFACTS-LEDGER.md`、`TWO-AXES-GRADE-AND-KIND.md`、`LEAN-MODES.md`、`FORMAL-TOOLCHAIN.md` | 表与存储、证据与签名链、产物台账、等级的唯一轴与历史档位、Lean 开关矩阵与工具链 |
| 角色 | `ROLE-SPECS.md`、`ROLE-GUIDE.md`、`ROLE-SPECS-APPENDIX.md`、`ROLE-A.md` … `ROLE-M.md` | 十一角色的规范、速览、动作/工具面核对表、逐角色深读（定位/能力/纪律/协作/关键工具实现） |
| 情形链 | `CHAINS.md`、`CHAIN-RETRIEVAL.md`、`CHAIN-CONJECTURE-TO-THEOREM.md`、`CHAIN-PAPER-AND-REVIEW.md`、`CHAIN-FAULT-REPAIR.md`、`CHAIN-OPTIMIZE.md`、`CHAIN-STOP-RESUME-INHERIT.md` | 按情形而非角色分组组织的真实流程 |
| 深潜机制 | `ARCHITECTURE.md`、`ROSTER-AND-DISPATCH.md`、`COMMUNICATION-AND-HANDOFF.md`、`CLOCKS-AND-TIMERS.md`、`MONITORING.md`、`MANUSCRIPT-NUMBERING.md`、`VOID-AND-RETIRE.md`、`LEDGER-MECHANICS.md`、`SYSTEM-CAPABILITIES.md` | 多智能体架构、名册/派发、通信交接、时钟、监视、稿号、销号、台账机制与系统机制总览 |
| 用户与运维 | `INSTALL-AND-FIRST-RUN.md`、`USER-GUIDE-CLI.md`、`USER-GUIDE-WEB.md`、`CLI-CONTRACT.md`、`USER-TEST.md`、`WORKSPACE-LAYOUT.md`、`GLOSSARY.md`、`DIAGNOSTIC-READINGS.md`、`LIMITS-AND-NON-GOALS.md` | 安装、CLI/Web 手册、JSON 契约、验收剧本、工作区规范、术语、读数、限制 |
| 开发 | `DEVELOPMENT-SPEC.md`、`READING-MAP.md`、`TEACHING-VERSION-BUMP.md`、`PROMPT-HISTORY.md`、`PAPER-WRITING-PLAYBOOK.md`、`GUARDS.md`、`NOAI-GOVERNANCE.md`、`KNOWN-UNWIRED.md` | 开发规范、代码阅读地图、抬提示词版本清单、提示词沿革、成文与映射路线、五类护栏、禁改区治理、未接线登记 |
| 历史与证据 | `PRESET-RETIREMENT.md`、`USER-END-DSH-STYLE.md`、`REPRO-eval-results-no-producer.md` | 预设退役后的现状、网页样式来源、`eval_results` 无生产者的复算证据 |

每一份文档的一句话说明、当前/历史定位见 [`INDEX.md`](INDEX.md)。新增、改名或删除文档时，要同时更新 `INDEX.md` 与本文的路线；判据 `tests/test_docs_index_covers_every_doc.py` 会检查每份 `docs/*.md` 是否有落点。

## 三、读之前该知道的三件事

1. **代码与运行结果是最终事实来源。** 文档只做提炼与解释；读数会随代码变化，涉及数量、路径、命令时请用文中的现算命令或直接读源码确认。
2. **文档不互相担保。** 每份文档的设计陈述都直接来自当前代码，不以另一份文档、旧报告或论文稿作为依据；“另见”只用于延伸阅读。发现两份文档说法不同，以代码和复算结果为准并修正文档。
3. **本地资料不入库。** `projects/`、`draft/`、`temp/`、`test/` 是本地运行与草稿目录，不在仓库交付内容中；文档中提到它们时指本地材料，不是克隆后必然存在的文件。`tests/` 是本机开发门，也不随仓库交付；干净 clone 里能运行的是产品自身的门（`closing`、`verify`、lint、FC-27 门）。
