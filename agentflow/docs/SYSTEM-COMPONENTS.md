# 组件总览

系统是一条流水线：入口把角色、工具、模型缝与主控装到一起，循环层一拍一拍地问模型并执行工具，领域组件把结果写进十六张台账表，收工门判断能否完成。

```
用户 -> cli.py / startup.py / host.py（装配）
        -> agent_loop.py（循环：问模型 -> 调工具 -> 留痕）
           |- llmseam.py（模型调用唯一缝）
           |- tools/（带 calling_as 身份）
           |    |- store.py + schema.py（事务写、行级校验）
           |    |- conductor.py（派活 / 销号 / 指导）-> policy.py + scheduler.py
           |    |- clock*（等待与程序生命周期）
           |    +- secretary*（名册、板项、转达）
           +- closing.py（收工门：八格）-> gates.py
事后：readouts.py / sessions.py / webui/
```

当前 16 张在用表（`schema.TABLES`），磁盘格式版本 `schema.SCHEMA_VERSION`；`data/events.jsonl` 是事件流，`eval_results` 退役。

## 组件逐个说

| 组件 | 核心源码 | 职责 |
|---|---|---|
| **装配与入口** | `host.py`、`cli.py`、`startup.py`、`projects.py` | `build_registry` 造工具面并按角色裁面；`cli.build_parser` 给 incubate / inspect / run / serve 四组、30 个子命令 |
| **角色循环** | `agent_loop.py` | `AgentLoop.run`：收信箱、泵时钟、问模型、执行工具（带角色身份）、落事件写会话；每步 `_prompt` 现读工作区 |
| **编排与调度** | `conductor.py`、`scheduler.py`、`obligations.py`、`policy.py` | `summon` / `summon_many` 按能力表与写集派活；`policy.check_edge` / `waves_of` 判边与分波，`scheduler` 控并发；`obligations` 记修复与唤醒 |
| **秘书** | `secretary.py`、`secretary_*.py` | 名册三态（在飞 / 待机 / 静默）、逐跳转发（链尾读正文）、板项与回执、命题登记与终态闸、判档与结算 |
| **时钟** | `clock.py`、`clock*.py` | 等事件、等时间、到点处置与子进程生命周期；状态落 `out/clock/state.json`，到点判定用最小堆加每拍早退 |
| **存储与表结构** | `store.py`、`schema.py`、`canonical.py`、`lifecycle.py` | `Store.tx()` 一笔事务（`alloc_id` / `upsert` / `delete`，提交追加事件）；`_atomic_write` 临时文件加改名；`schema.validate()` 不过整笔回滚 |
| **声明与能力面** | `specs/`、`agentspec.py`、`capabilities.py`、`interactions.py` | `specs/<角色>.py` 的 `ACTIONS` / `SPEC` 收成动作表、边表、写集；`assert_capabilities` 对账；`interactions.py` 是纯函数的交互判据 |
| **工具层** | `tools/__init__.py`、`tools/base.py`、各 `*_tools.py` | `ToolSpec` 声明名字、摘要、参数、returns、两根轴与 roles；`for_role` 结构裁面，`call` 做调用期角色判据；只读角色的落库代理由 `READONLY_CALL_EXCEPTIONS` 登记 |
| **提示词与手册** | `agent_prompts.py`、`agent_skills.py`、`promptkit.py`、`promptstability.py` | `role_prompt_registry` 渲十一格；`PROMPT_VERSION` 是模型面合同号；手册随提示词渲染；`promptstability` 分开稳定前缀与每步事实 |
| **模型缝与计费** | `llmseam.py`、`modelgw.py`、`modelclient.py`、`tokenmeter.py`、`modelcost.py` | `LlmSeam.ask` / `ask_json` 是一次模型调用的唯一入口；`ModelGateway` 组请求体；`TokenMeter.charge` 是 `usage_ledger` 唯一写入方 |
| **验证与签** | `verifications.py`、`vsigns.py`、`verify.py`、`v_*.py`、`sign*.py` | V 的两态判决、`signs_bit3`、引用核实与签门槛；签侧文件 `out/vsigns/<sha>.json` 与验证台账 `verifications/<号>.jsonl`；`verify_all` 跑全库不变量 |
| **数值与穷举** | `numericproof.py`、`exhaustionreport.py`、`exhaustion*.py` | E 的证据档位；`numericproof.exhaustion_problems` 判穷举四件证据；`exhaustion_backing` 给 V 是否真签过的多种结局 |
| **收工门** | `closing.py`、`gates.py` | 收工门八格（DEFAULT_CHECKS 八格：contradictions、load_bearing、delivery、user_pending、substance、acceptance、artifact_ledger、literature_pending）；五态（含 `na` 与 `blocked_pending_fix`），`na` 不进分母；`can_close` 由 `closing_verdict` 一处从八格 + `m_says_done` + retire/programs/blocker 算出（pass→true / fail→false / unknown→null）；`m_says_done` 读 M 的 `m_verdict.met`；`gates.py` 是 H 的 G1–G15 |
| **手稿与论文** | `manuscripts.py`、`manuscriptfamily.py`、`manuscriptpaths.py`、`papermapping.py`、`depsection.py` | 手稿落盘、族表、编号与交接；依赖段三列必填（路径号由 B 收录时分配，不进稿）；`papermapping` 写 MAPPING.json / MAPPING.md 与附录 |
| **文献与检索链** | `litstage.py`、`providers.py`、`fetch.py`、`dedup.py`、`quoteverify.py` | 检索、下载、抽取与入库；`lit.admit` / `admit_all` 判收与清表；`dedup` 管去重键；`quoteverify` 回验引文 |
| **继承与自愈** | `inherit*.py`、`selfheal.py`、`selfheal_concept.py` | 继承保留源号、碰撞审计、签按稿路径反查现行 proof_no；启动自愈 S1–S6 清扫孤儿稿、板项与优化续跑 |
| **读数与网页** | `readouts.py`、`sessions.py`、`errorstats.py`、`webui/`、`web/`、`ui/` | `readouts` 把台账读成 stats / status-report / 证据 / 预算等读数；`sessions` 是唯一会话读口；`webui/readers.py` / `writes.py` 给页面与受控写（默认只读）；`web/static/` 是前端构建输出 |
| **发布与质量** | `gates.py`、`verify.py`、`deliver.py`、`tools/release_all.py`、`scripts/lint_rules.py` | 发布门、全库校验、lint 与 EOL；门有 0/1/2 三态退出码 |

## 三条贯穿全局的设计

1. **三态**：每个读数区分"查过了没问题"与"没查成"；`unknown`、`na`、`True` / `False` / `None` 各有处置。
2. **单一真身**：调用矩阵在 `capabilities`，判决词在 `verifications`，写口在 `store.tx`，边表在 `specs/`；其余位置要么转发，要么由判据钉住相同。
3. **检测面交机器，判断面留人**：机器算差（缺哪一行、处数从几变几、from/to 编辑），"这处算拒绝、失败还是读数"由人决定；门可以红，豁免不能自证。
