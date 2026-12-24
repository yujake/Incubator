# 读代码的地图：想改什么，读哪些源文件

这份地图回答两个问题：系统的代码分成哪几块；要改某件事时，先从哪个模块、哪个符号读起。它不列行数（行号几十分钟就会漂），也不逐一点评每个文件——稳定的是职责边界和符号名。记住：**声明在 `specs/`，装配在 `host.py`，执行在 `agent_loop.py`，约束在判据。**

## §1 八层入口

| 层 | 先读这些 | 找什么 |
|---|---|---|
| 数据 | `schema.py`、`store.py`、`canonical.py`、`lifecycle.py` | 表与词表、`Store.tx()` 事务、原子写、生命周期状态 |
| 声明 | `specs/`、`agentspec.py`、`capabilities.py`、`interactions.py`、`policy.py` | `ACTIONS` / `SPEC`、四张派生表、交互判据、派活 `Refusal` |
| 工具 | `tools/__init__.py`、`tools/base.py`、各领域工具模块 | `build_registry`、`ToolSpec`、`for_role`、`ToolRegistry.call` |
| 角色 | `agent_a/`、`agent_b/`、`agent_c/`、`agent_d/`、`agent_e/`、`agent_f/`、`agent_g/`、`agent_h/`、`agent_l/`、`agent_v/`、`conductor.py` | 每个动作的落库、校验与拒信；主控 `summon` 与收口 |
| 循环 | `agent_loop.py`、`agent_prompts.py`、`agent_skills.py`、`llmseam.py` | 一拍怎么走、提示词怎么渲、手册在哪里、模型怎么调 |
| 接线 | `host.py`、`cli.py`、`startup.py`、`projects.py` | 角色与工具怎么装、命令行怎么进、工作区怎么建 |
| 质量 | `closing.py`、`gates.py`、`verify.py`、`deliver.py`、`scripts/lint_rules.py`、`tools/release_all.py` | 收工门、G1–G15、全库不变量、发布与 lint |
| 用户端 | `webui/readers.py`、`webui/writes.py`、`webui/routes.py`、`webui/server.py`、`webui/sse.py`、`webui/state.py`、`ui/src/api.ts`、`ui/src/main.tsx` | 只读页面、受控写端点、SSE 事件、前端路由 |

## §2 想改什么 ⇒ 读哪些源文件与符号

| 我想… | 先读（权威） | 再读（实现与入口） | 验证 |
|---|---|---|---|
| 加一个新工具 | `tools/base.py`（`ToolSpec`、`ToolRegistry.register`） | 对应 `tools/` 下的 `*_tools` 模块；`tools/__init__.py` 的 `_MODULES` 与 `build_registry` | `tests/test_tools_base.py`、`tests/test_tools_returns_declaration.py` |
| 改一个角色的动作或职责 | `specs/<角色>.py` 的 `ACTIONS`、`SPEC` | `agent_<x>/` 包里的动作实现；`capabilities.CAPABILITIES` 由它派生 | `tests/test_capabilities_two_layer.py`、`tests/test_policy.py` |
| 改谁能叫谁、谁能写哪张表 | `specs/*.py` 的 `SPEC.edges` 与 `write_set` | `capabilities.ALLOWED_EDGES`、`WRITE_SETS`；`policy.check_edge`；`conductor.summon` | `tests/test_policy.py` |
| 加或改一张表、一个字段 | `schema.py`（`TABLES`、`validate()`、受控词表） | `store.py`、`verify.py`、`lifecycle.py` | `tests/test_schema.py`、`tests/test_rebuild.py` |
| 改事务、加锁、原子写或重放 | `store.py`（`Store.tx`、`_atomic_write`、`LOCK_ORDER`、`rebuild`） | `canonical.py`、`jsonlfile.py` | `tests/test_store_concurrency.py`、`tests/test_rebuild.py` |
| 改角色循环或每步提示词 | `agent_loop.py`（`AgentLoop.run`、`_prompt`、`_do_tool`） | `agent_prompts.py`（`role_prompt_registry`）、`agent_skills.py`、`llmseam.py` | `tests/test_agent_loop.py`、`tests/test_agent_prompts.py` |
| 往提示词里加一句话 | `specs/<角色>.py`、`agent_prompts.py`、`agent_skills.py` | 渲染来源：`capabilities`、`tools.build_registry`、`prompt_facts` | `tests/test_agent_prompts.py`、`tests/test_prompt_stability.py` |
| 改模型调用、超时或花销 | `llmseam.py`（`LlmSeam.ask` / `ask_json`）、`modelgw.py`（`ModelGateway._payload`） | `modelclient.py`、`tokenmeter.py`、`modelcost.py`、`contextbudget.py` | `tests/test_modelgw.py`、`tests/test_tokenmeter.py` |
| 改主控派活、并发与分波 | `conductor.py`（`summon`、`summon_many`、`retire_ready`） | `policy.py`（`check_edge`、`waves_of`）、`scheduler.py`、`tools/conductor_tools.py` | `tests/test_conductor.py`、`tests/test_scheduler.py` |
| 改等待、计时器或程序生命周期 | `clock.py`（`TimerBook`、`start_program`、`stop_program`） | `clockbase.py`、`clocktimer.py`、`clockwaitany.py`、`tools/clock_tools.py` | `tests/test_clock_governs_all_timed_work.py` |
| 改秘书、板项、转发或名册 | `secretary.py`（`Secretary`、`for_role`） | `secretary_roster_read.py`、`secretary_relay.py`、`secretary_statement_tx.py`、`secretary_judge.py` | `tests/test_secretary.py` |
| 改 A 的检索、下载或入库 | `agent_a/run_once.py`、`agent_a/core.py` | `litstage.py`、`providers.py`、`fetch.py`、`dedup.py`、`tools/search_tools.py`、`quoteverify.py` | `tests/test_agent_a.py` |
| 改 B 的登记、收录或优化 | `agent_b/register_statement.py`、`agent_b/ingest_manuscript.py` | `agent_b/land_manuscript.py`、`agent_b/open_polish_copy.py`、`agent_b/stage_two.py`、`bmanuscript.py`、`depsection.py` | `tests/test_agent_b.py` |
| 改 C 的图分析或证明链 | `agent_c/core.py`、`agent_c/proof_chain.py` | `agent_c/paths.py`、`agent_c/gaps.py`、`agent_c/contradictions.py`、`tools/graph_tools.py`、`tools/trace_tools.py` | `tests/test_agent_c.py` |
| 改 D 的研究循环或提问 | `agent_d/core.py`、`agent_d/run_round.py`、`agent_d/write_report.py` | `agent_d/assess.py`、`agent_d/ingest.py`、`agent_d/poll.py`、`claimanatomy.py`、`researchbase.py`、`researchpending.py` | `tests/test_agent_d.py` |
| 改 E 的实验、反例或穷举 | `agent_e/run_experiment.py`、`agent_e/author_script.py` | `agent_e/void_experiment.py`、`numericproof.py`、`exhaustionreport.py`、`programpaths.py`、`tools/verify_tools.py` | `tests/test_agent_e.py`、`tests/test_exhaustion_signature_is_not_self_declared.py` |
| 改 F 的攻坚流程 | `agent_f/core.py`、`agent_f/step.py`、`agent_f/create_plan.py` | `agent_f/abandon_plan.py`、`attackround.py`、`attackledger.py`、`tools/attack_tools.py` | `tests/test_agent_f.py` |
| 改 G 的成文或论文包 | `agent_g/core.py`、`agent_g/revise.py`、`agent_g/build_document.py` | `papermapping.py`、`depsection.py`、`papercompile.py`、`texaudit.py`、`tools/doc_tools.py` | `tests/test_agent_g.py`、`tests/test_paper_pack.py` |
| 改 H 的审校或 G1–G15 | `agent_h/core.py`、`agent_h/review_report.py` | `gates.py`（`GATE_IDS`、`run_all_gates`）、`hreviews.py`、`tools/review_tools.py` | `tests/test_gates.py`、`tests/test_agent_h.py` |
| 改 V 的验证或签 | `agent_v/core.py`、`v_sign.py`、`v_sign_flip.py` | `verifications.py`、`v_grades.py`、`v_ledger_write.py`、`v_gap_read.py`、`v_pending_read.py`、`vsigns.py` | `tests/test_verifier_role.py`、`tests/test_v_sign_gate_streak.py` |
| 改 L 的形式化 | `agent_l/formalize.py`、`agent_l/record.py`、`agent_l/core.py` | `formalgw.py`、`leantoolchain.py`、`tools/formal_tools.py`、`programpaths.py`、`leanscope.py` | `tests/test_l_report_and_seam_matrix.py`、`tests/test_l_reuses_the_formal_script_path_on_retry.py` |
| 改收工门或收工结论 | `closing.py`（`DEFAULT_CHECKS`、`check_closing`、`closing_verdict`） | `gates.py`、`lifecycle.py`、`tools/conductor_tools.py` 的 closing | `tests/test_closing_gate.py` |
| 改继承、碰撞审计或签反查 | `inherit.py`、`inherit_land.py`、`inherit_renumber.py` | `inherit_filter.py`、`inherit_closure.py`、`inherit_signers.py`、`manuscriptids.py` | `tests/test_inherit_baseline_replays.py` |
| 改启动自愈或孤儿清扫 | `selfheal.py`（`sweep`）、`selfheal_concept.py` | `startup.py`、`staleboard.py`、`pendingheal.py`、`manuscripthandover.py` | `tests/test_selfheal_sweep.py` |
| 改放弃、证伪或必要性判定 | `abandonnecessity.py`、`statementabandon.py`、`refutation.py` | `specs/b.py`、`specs/m.py`、`statementrefute.py`、`agent_b/refute_by_sign.py` | `tests/test_no_longer_needed_requires_independent_necessity.py` |
| 改定义来源或论文覆盖 | `definitioncoverage.py`、`conceptusage.py` | `agent_g/revise.py`、`agent_h/core.py`、`closing.py` | `tests/test_definition_provenance_gate.py` |
| 改 Web 页面、端点或 SSE | `webui/readers.py`、`webui/writes.py` | `webui/routes.py`、`webui/server.py`、`webui/sse.py`、`webui/state.py`、`ui/src/api.ts`、`ui/src/main.tsx` | `tests/test_webui.py` |
| 加一个子命令或改 CLI 行为 | `cli.py`（`build_parser`、`cmd_*`） | `startup.py`、`runflow.py`、`projects.py` | `tests/test_cli_run.py`、`tests/test_cli_grouped_entry_points.py` |
| 查一趟运行做了什么 | `readouts.py`、`sessions.py`、`errorstats.py` | `cli.py` 的 stats / status-report；`webui/readers.py` | `tests/test_readouts_are_the_single_shape.py` |
| 改发布门、lint 或行尾检查 | `tools/release_all.py`、`scripts/release_check.py`、`scripts/lint_rules.py` | `tools/coverage_zero_test.py`、`tools/eol_gate.py`、`tools/write_lf.py`、`scripts/noai_gate.py` | `tests/test_release_all.py`、`tests/test_lint_rules.py` |
| 改禁改区规则 | `AGENTS.md`、`.noai-paths` | `scripts/noai_gate.py`（`check_manifest_consistency`） | `tests/test_noai_gate.py` |

## §3 哪些文件很大，读的时候怎么切

有几个模块职责本身就宽，适合按节读而不是从头读到尾：

- `agent_loop.py`：一次循环要管收信箱、泵时钟、调模型、执行工具、写事件、续跑检查点、长产出落盘与用户插话；按 `AgentLoop.run` 的段落顺序读，别把它当成一个普通类。
- `conductor.py`：主控的派活、树视图、指导、收口、状态报告与板项都在这里；先看 `summon` / `summon_many` / `retire_ready` / `closing` 几个入口，再看辅助块。
- `closing.py`：八格读数、五态判定、`closing_verdict` 与证据链检查各自成段；先看 `DEFAULT_CHECKS` 与 `closing_verdict`，再按格找对应函数。
- `papermapping.py`：论文对应表的每一格都有来路与拒绝码，另有覆盖读数与附录渲染；先看 `write_mapping` 与 `mapping_cells`，再按格找校验。
- `agent_b/register_statement.py`、`agent_v/core.py`、`vsigns.py`、`obligations.py`、`depsection.py`：这几个是登记、验证、签、义务与依赖解析的主体；找行为时先搜 `def ` 与拒绝码字符串，再读相邻段落。
- `agent_skills.py`：各角色的操作手册（正文直接进模型面）；改手册前先看 `validate()` 检查的约束。

想知道一个模块被谁调用，可以 `grep` 符号名，或看 `tests/` 里哪个用例构造了它；测试比注释更接近真实调用方式。

## §4 改完拿什么证明没改坏

| 你改了什么 | 至少跑这些 |
|---|---|
| 任何东西 | `python -B -m pytest -q -p no:cacheprovider`（本机开发门，全量较慢）；`python -B scripts/lint_rules.py` |
| 工具面或角色面 | `python -B tools/verify_role_specs.py`；`python -B -m pytest -q tests/test_capabilities_two_layer.py` |
| 表结构、字段或事务 | `python -B -m agentflow.cli verify`；`tests/test_schema.py`、`tests/test_rebuild.py` |
| 提示词或工具声明 | `tests/test_agent_prompts.py`、`tests/test_prompt_stability.py`、`tests/test_tool_descriptions_are_compressed.py` |
| 收工门 | `python -B -m pytest -q tests/test_closing_gate.py` |
| 禁改区 | `python -B scripts/noai_gate.py --git --since <ref>`；退出码 1 表示需要 2 名 reviewer |
| 发布相关 | `python -B tools/release_all.py`；`python -B tools/coverage_zero_test.py --level 2` |

## §5 这张地图的边界

地图只负责"从哪儿读起"，不替代源码。符号名比行号稳定，所以只写模块名与入口符号；入口里再按函数名、拒绝码或注释标签定位。新增模块时给它清楚的责任归属：只服务一个角色就放进 `agent_<x>/`；跨角色的判据或读写口放顶层，并在 §1 补一笔。读图里的文件名都应能在盘上找到；找不到说明地图过期，应修地图而不是绕过去。
