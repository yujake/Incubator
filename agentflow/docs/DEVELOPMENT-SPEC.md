# 开发规范：分层、纪律与交付判据

> 适用对象：`agentflow/` 下的源码、判据与文档；当前基线为提示词 `p411`（2026-12-24）。
> 规范里的每条约束尽量给源码符号或复跑命令；数字是量出来的，与代码冲突时以代码和实跑为准。

## [规范] §0 怎么读这份规范

这套系统是"声明在上、实现在下、判据各一份"：谁能让谁做什么写在声明层，真正执行写在实现层，约束由测试与门各自守一次。规范只讲"为什么这样分层、哪些纪律不能破、改完要交什么证据"，不重复源码细节。

读一份规范要分清三种句子：**规则**（必须这么做）、**理由**（为什么）、**现场读数**（带日期与命令的观测值，会过期）。会过期的数字尽量压到少数有命令可复算的位置，写成"当前"的都以当天复跑为准。

## [规范] §1 计数类数字的写法

一个数字进入文档，必须同时有**量法**（哪条命令或函数）、**口径**（量的是哪一集合）、**观测时刻**。缺一样，读者就无法判断它是否还在说今天的事。

本文保留的基线（2026-12-24 现算）是：动作总数 **68**（`capabilities.two_layer_reconciliation()["total"]`），可召唤动作数 **57**（`sum(len(capabilities.actions_for(r)) for r in ALLOWED_EDGES["M"])`），子命令数 **30**（`cli.build_parser()` 的子命令 choices）。工具注册面按含 `store` 的完整装配量：Lean 开 129 件 / 18 个模块，Lean 关 126 件 / 17 个模块，L 在关档不装配（`tools/verify_role_specs.py::live_tool_face`）。这四组数各有判据对拍（`tests/test_doc_code_consistency.py`、`tests/test_release_all.py`），改代码时要同步改格子或改口径，不能只改一边。行为描述优先写"读哪个符号、跑哪条命令"，少写行号：行号在并行开发下几十分钟就会漂。

## [规范] §2 系统分层：八层

系统按职责分八层，每层有自己的入口与契约，彼此只通过明确的接口相连。这样切是为了让"改一处会惊动谁"可判定。

| 层 | 名字 | 入口 | 主要职责 |
|---|---|---|---|
| ① | 数据面 | `schema.py`、`store.py`、`canonical.py`、`lifecycle.py` | 表结构、行级校验、事务、ID 分配、原子落盘、规范字节串 |
| ② | 声明面 | `specs/`、`agentspec.py`、`capabilities.py`、`interactions.py`、`policy.py` | 动作表、召唤边、写集、交互上限、派活判边 |
| ③ | 工具面 | `tools/__init__.py`、`tools/base.py`、各 `*_tools.py` | 原子工具声明、按角色裁面、调用期判据 |
| ④ | 角色面 | `agent_a/` … `agent_h/`、`agent_l/`、`agent_v/`、`conductor.py` | 每个角色的动作实现与自检；主控的派活与收敛 |
| ⑤ | 循环面 | `agent_loop.py`、`agent_prompts.py`、`agent_skills.py`、`llmseam.py` | 模型决策循环、提示词装配、手册、模型调用唯一缝 |
| ⑥ | 接线面 | `host.py`、`cli.py`、`projects.py`、`startup.py` | 角色/工具/主控装配，命令行与项目工作区入口 |
| ⑦ | 质量面 | `gates.py`、`verify.py`、`deliver.py`、`closing.py`、`scripts/`、`tools/` | H 的 G1–G15、全库不变量、收工门、发布检查 |
| ⑧ | Web / 用户端 | `webui/`、`web/`、`ui/` | 只读页面与受控写端点、SSE、静态外壳 |

贯穿分层的约束：

- **表的唯一读写口**是 `store.Store` 的事务，其他模块不直接写盘。当前在用 16 张表（`schema.TABLES`），`eval_results` 已退役（`schema.RETIRED_TABLES`）；`data/events.jsonl` 是事件流。**权限真身**在 `specs/*.py` 的 `ACTIONS` 与 `SPEC`，`capabilities.py` 由它派生四张表；`M` 不在 `schema.ROLES` 里，它是 `schema.CONDUCTOR_ROLE`，由 `conductor.py` 承载，动作表为空，工具面 41 件。
- **工具的两根轴**：`side_effect ∈ SIDE_EFFECTS`（none/read/write_own/write_local）与 `external`（none/egress/exec）；能力层对应声明是 `effect ∈ {none,read,write_own,write_local}`，两层由 `capabilities.declaration_divergences()` 对账。只读角色 `C`/`H`/`V` 在结构上拿不到写工具，但有逐条登记的落库代理（`tools/base.py::READONLY_CALL_EXCEPTIONS`）；所以"只读角色泄漏清单"不必为空，要判的是有没有**未登记**的泄漏。
- `tools.build_registry` 是工具面唯一装配点；`agent_loop.AgentLoop.run` 是"问模型 → 执行工具 → 留痕"的循环；`llmseam.LlmSeam` 是模型调用唯一缝，由 `tokenmeter.TokenMeter.charge` 落 `usage_ledger`。Lean 默认关闭；打开时 `formal.*` 三件才装配。

## [规范] §3 目录与命名

```
agentflow/
  src/agentflow/          产品源码（交付物）
    agent_a/ … agent_h/   十个角色包（含 agent_l/、agent_v/）
    specs/                逐角色声明真身（ACTIONS / SPEC）
    tools/                工具模块（*_tools.py 与 base.py）
    webui/ web/ ui/       用户端服务端、静态产物与前端源码
    schema.py store.py capabilities.py agentspec.py agent_loop.py agent_prompts.py ...
  tests/                  本机开发判据（不随仓库交付，缺失时相关门记 unknown）
  tools/ scripts/         发布与检修工具
  docs/                   当前文档
```

命名沿用源码：角色用单字母（A–H、V、L、M），表用 snake_case 复数，工具名用 `域.动作`（`table.update`），派生列只由写口产生。注释三层（沿用 §0.3d 的称谓）用三种标签：`[契约]` 说明不变量与调用约定，`[为什么]` 解释设计取舍，`[踩过]` 记录真实踩过的坑并带日期或编号；标签只允许出现在注释与 docstring 里（判据用 `tokenize` 检查，见 `tests/test_comment_layers.py`）。

## [规范] §4 六条硬纪律

违反任何一条，改动都不算完成。每条都对应过"没有报错、结论看起来完全合理"的失效。

### [规范] §4.1 三态纪律

判定字段必须是 `True` / `False` / `None` 三态，带受控 `reason`，词表至少有一个"未执行"取值。`None` 不许与 `False` 合并，`unknown` 不许读成 `pass` 或 `fail`；统计输出分 `verified` / `failed` / `unknown` 三档。

收工门的状态是 `pass` / `fail` / `unknown` / `na` / `blocked_pending_fix`（`closing.CELL_STATUSES`）：`na` 不进分母、也不是 `pass`；有一格 `na` 时 `machine_pass` 为 `false`；`can_close` 允许 `na` 存在，但要求 `m_says_done`（`ClosingReport.m_says_done` 读 M 的 `m_verdict.met`）；`can_close` 由 `closing_verdict` 一处从八格 + m_says_done + retire/programs/blocker 算出，`tri_state_exit_code` 给 0/1/2。反例：`if not chk.verified:` 把"没查"和"查了不成立"并成一个分支。

### [规范] §4.2 单一来源

跨模块的字符串集合（角色名、表名、字段名、受控词表、ID 前缀）只能一处定义，其他位置只 import。`tools.ROLES is schema.ROLES` 必须是同一个对象；`TABLES`、`ID_COUNTERS`、`SIDE_EFFECTS`、`EFFECT` 同理。后果最隐蔽的形态是"少了一点东西"却不报错：schema 认的角色工具层不认，夹具自己抄名单后新增 kind 就漏测。所以夹具从 `schema.ID_COUNTERS` 反查，CLI 的角色 choices 由 `list(S.ROLES)` 生成。

### [规范] §4.3 fail-closed

依赖缺失、读不到、没接线、上游给 `None` 时，必须返回结构化失败（`ok=False` 加受控 `kind`，或 `refused/not_wired`），不许返回空列表、空字典、0 或 `ok=True`。拿不准时宁可拒绝，也不要把"没做"写成"没查到"；判断一个分支是否 fail-closed，要能指出它在什么输入下返回哪个受控码。

### [规范] §4.4 证据等级

数值或计算产出必须带 `evidence_kind`（`schema.EVIDENCE_KINDS`：`proof` / `proof_review` / `cross_check` / `heuristic`）。数值、符号、穷举类方法默认不能标 `proof`；要标 `proof` 必须让整个论域被穷尽验证，四件证据齐备（搜索空间、`exhaustive`、覆盖说明、程序路径），判据在 `numericproof.exhaustion_problems`，由 `schema.Experiment.validate` 硬约束；形式化那一档另需 `verifier_subject_key`。只有普通数值实验支撑的结论停在 `strong_conjecture`，报告由 `CROSS_CHECK_DISCLAIMER` 自动附"不构成证明"。

`experiments` 同时记录 E 的数值/符号/穷举实验与 L 的 `method="formal"` 形式化核验。穷举与 Lean 同级都能到 `theorem`，但凭据不同；主定理通常是 V 签的文本证明（`pre_theorem`），要 `theorem` 再给穷举证书或 Lean 机核。V 审稿不接收也不写 `proof_no`；证明号只在台账里，由 V 按 `proof_manuscript` 反查。

### [规范] §4.5 拒绝 ≠ 失败

框架按规则说"不"（越权、超预算、超深度、循环、未接线）是一次**成功执行**：记 `status="done", outcome="refused"` 并带受控 `refusal_reason`，不记 `failed`；拒绝也必须落台账。`schema.Task.validate` 硬拦 `outcome="refused"` 与 `status` / `refusal_reason` 不一致的行；`SummonResult.ok` 只认 `status=="done" and outcome=="ok"`。

### [规范] §4.6 派生态不许当输入

可从别的字段算出来的派生字段，下游读时要么就地推导，要么在装配期断言它存在，没有第三种。`Related_concepts` 由关系表派生、`verify` 重算比对，就是为了让漏更新能自愈。读不到派生列时不许静默当空值——那会得到"恒返回空且没有告警"的假结论。

## [规范] §5 Definition of Done

每次改动按对象类型过清单；任何一项无法勾选就不算 Done。

**改表或字段**：`schema.TABLES` 登记 `{file, row, id_field, id_kind}`；行 dataclass 的 `validate()` 覆盖每个受控字段；`row_from_dict` 有分支；数组字段在 `ARRAY_FIELD_KINDS` 声明集合或序列；`Store.init()` 建文件、`rebuild()` 能重放；`verify` 加引用闭合检查；配合法行与违规行两条测试；`rebuild` 前后诊断字段相等且幂等；`WRITE_SETS` 同步。

**改工具**：`ToolSpec` 六件套齐全（`name / summary / params / returns / side_effect / roles`）；两根轴如实声明，R010 逐工具核对三个方向；只读角色拿不到写工具；参数是 JSON Schema 的 object 根；handler 只收关键字参数；非法参数返回结构化失败；未知工具名返回 `kind="unknown_tool"`；依赖缺失 fail-closed；返回结构有契约测试；新增工具要在 `tests/` 里被逐个点名。

**改动作或交互**：`specs/<角色>.py` 的 `ACTIONS` 与 `Agent<Role>` 的方法两边都在，`capabilities.assert_capabilities` 能核到 `handler_name` 可调用；`params` 是 object 根且有 `properties`；写集有值；边表双向想清楚；交互判据在 `interactions.py` 写成纯函数（签名里没有 `store`）；有配额上限且用尽时逐条留理由。

**改角色**：角色名进 `schema.ROLES`（只此一处）；`agent_<role>` 包有自检入口且退出码 0；配专属测试；只读角色登记进 `READ_ONLY_ROLES` 并有负向权限测试；`docs/ROLE-SPECS.md` 增加完整一节（必备子节由 `tools/verify_role_specs.py` 读）。

**改验证门**：门有明确级别（error / warning / info）并写在 docstring；正控与负控成对存在，负控命名可辨认；校验器与写入方共用同一配置来源；脚本有 0/1/2 三档退出码；输出三档计数。

## [规范] §6 测试规范

**一问正控，一问负控。** 每道门至少有一条"注入已知坏数据必须报错"的用例，同时有一条"好数据必须通过"的防误伤用例。只有绿灯不能证明门在工作。

**断言打在判据上。** 用具体的分布与计数，而不是 `assert count >= 1`；用段落级解析，而不是整段子串否定。新增断言时先问：它会不会把合法的正确实现判错？

**夹具不抄名单。** 计数器同步按 `schema.ID_COUNTERS` 反查，角色名单来自 `ROLES`，表名来自 `schema.TABLES`，时间戳写死为常量。测试代码也是代码，写死第二份名单同样会漂。

**离线确定性。** 日常套件由 `pyproject.toml` 的 `addopts = "-m 'not network'"` 保证离线；联网用例标 `@pytest.mark.network`，用 `python -m pytest -q -m network` 单独跑。

**时间与进程状态。** 判先后用注入时钟或忙等到真的过线，不拿裸 `time.sleep(小数字)` 当时钟。动全局状态的用例要"进"（钉档）、"断"（断言生效）、"出"（还原进来那一档），只动自己那一格。

## [规范] §8 ⭐ 禁止模式清单（静态可查）

下列十八种模式来自真实事故。多数已落成 `scripts/lint_rules.py` 的 R001–R012（R004 与 R006 已退休，判据分别下沉到注册期断言与 R010 的逐工具判定，编号保留；R011 的普查在 `tools/vocab_census.py`）；其余靠评审与反真空判据守。

| 规则 | 禁止模式 | 替代写法 |
|---|---|---|
| R001 / P1 | `except Exception: pass` 或 `except:` 后无解释 | 让它抛；写清理由；或 `# noqa: R001` |
| R002 / P2 | `if x is None: return []` / `{}` / `0` | 结构化失败，或带回伴生原因 |
| R003 / P6 | 同名不同契约的重复实现 | 保留一份，另一处 import；或显式登记 |
| R004 / P5 | 在 `tools/__init__.py` 之外直接构造 `ToolRegistry` | 走 `build_registry` 或同一份校验（注册期已下沉） |
| R005 / P3 | 写死角色、表名、kind、字段名单的第二份副本 | 从 `schema` / `ROLES` import |
| R006 / P7 | 读工具碰网络（已并入 R010） | 如实声明 `side_effect` / `external` |
| R007 / P9 | 公开函数没有 docstring | 补 docstring，含"为什么" |
| R008 / P8 | 检查脚本没有退出码，或把"未报错"当"无问题" | 三档退出码 0/1/2 |
| R009 / P17 | 注释、docstring 里的 Markdown 强调、残留星号、emoji | 把强调写进句子；粗体写进文档 |
| R010 / P7 | `side_effect` / `external` 声明与代码不符 | 如实写 `none/read/write_own/write_local` 与 `none/egress/exec` |
| R011 | 受控词表里登记了却无产出点的死取值 | 补产出、删词表或登记为预留（`tools/vocab_census.py`） |
| R012 / P18 | 写盘不控行尾（`Path.write_text` 缺 `newline=`） | `newline="\n"`、`write_bytes` 或 `tools/write_lf.py` |

其余靠评审守的模式：P4 校验器与写入方各持一套判据；P10 `except` 里改变量后静默继续；P11 用错误信息前缀充当跨模块状态；P12 空字符串或空列表当"通过"；P13 按后缀名或 HTTP 200 判断拿到的是对的；P14 只改代码不补"防止用错方式修好"的断言；P15 让告警噪音化；P16 让判据真空通过（受检对象解析为空却算通过）。

## [规范] §9 提交与评审

一次改动要带得出证据，而不是"我跑过了"。改 `src/` 时贴全量测试末行（本机开发门；`tests/` 不随仓库交付，缺目录时如实写"该证据未取"）；改角色贴自检退出码；改工具贴 `python -m agentflow.cli tools` 三组读数；改表贴 `verify` 的 error=0；改禁改区贴 `noai_gate` 判定；新增验证门贴正控与负控两条测试；修缺陷同时提交"防止用错方式修好"的断言。一个提交一个主题，证据和改动一起提交。

**评审者说"这里有问题"不是判据，证据才是。** 实现者要用命令与输出检验评审结论；若评审错了，必须用证据反驳，不能靠放宽断言把树修绿；反驳成功后，被证伪的旧断言要按更强形态重写。

**禁改区（FC-27）。** 清单在 `.noai-paths`，说明在 `AGENTS.md` 的 `NOAI-MANIFEST` 区块，两者由 `scripts/noai_gate.py --check-consistency` 逐条对账；批准台账 `.noai-approvals.json` 用 `sha256` 钉住被批准的那一版。命中禁改区的改动必须由人编写或逐行走查，并取得 2 名 reviewer 批准；登记不等于批准。判定退出码 `0=clean / 1=requires_human / 2=unknown`，`unknown` 不等于 `clean`。`schema.py`、`store.py`、`closing.py`、`verify.py`、`capabilities.py`、`specs/`、发布脚本等都属于需要人看的区域。

## [规范] §10 发布检查

正式入口是 `python tools/release_all.py`（`scripts/release_check.py` 是其中一步）。步骤集合由 `tools.release_all.build_steps` 现算，当前是 `release-check / acceptance / repro / role-specs / coverage / per-file / frontend / eol`；缺少本机 `tests/` 的步骤记 `unknown`，不算通过。总判定：任一 `fail` 则 `fail`，否则任一 `unknown` 则 `unknown`，全 `pass` 才 `pass`，退出码 0/1/2。`--skip` 掉的步骤不会变成 `pass`；超时或起不来的步骤先判 `timed_out` 再谈退出码。

`python -B scripts/lint_rules.py` 的 error 必须为 0；`python -B tools/verify_role_specs.py` 的 0/1/2 分别是完整 / 有缺失 / 没查成；`python -B tools/coverage_zero_test.py --level 2` 检查零直接测试的公开函数风险分档。发布脚本本身也在禁改区，绿灯不自动等于发布许可。

## [规范] §13 提示词与判据的分工

**提示词管"想让它这么做"，判据管"不许它不这么做"。**（2026-10-19 业主裁定）

动手前先问：这条要求能不能被机器判？能判就写进判据并配负控；不能判但希望模型遵守，就写进提示词并注明它是嘱托不是门；两者都要时，提示词给方向、判据卡下限。判不了却写成判据是最坏的一种：要么永远绿，要么大面积误伤。

提示词里的每条义务都要有**能力锚点**：靠该角色的哪个动作或工具真的能做到？做不到就改写成"如实报告缺什么"。没有负控的判据不算判据。往提示词里加字前，先读 `capabilities.CAPABILITIES[role]` 确认角色做得到，再算它是否让提示词变重。

## [规范] §14 提示词缓存

上游的服务端前缀缓存是自动的，本仓没有"写缓存"的开关；唯一能控制的是让前缀**逐字节稳定**。`promptstability.split_facts` 把每步会变的事实（预算余额、台账读数等）移出 system，改由 user 消息承载；`DYNAMIC_SECTION_WHITELIST` 是允许在 system 里变的段白名单，初始为空。请求体由 `modelgw.ModelGateway._payload` 组装，`tools` 不参与缓存前缀。

缓存读数从上游 `prompt_cache_hit_tokens` / `prompt_cache_miss_tokens` 读入 `ModelReply`，经 `llmseam.SeamCall`、`promptstability.prompt_cache_record` 落到每步、每趟与收工记录；上游没给时记 `unknown` 而不是 0，`write = miss` 是推导量。预热用两档（先关后开）：

```powershell
python -B scripts/warm_prompt_cache.py --roles A,B,C,D,E,F,G,H,V,M,L,secretary --hit-sample M,C --cap-usd 0.10
python -B scripts/warm_prompt_cache.py --lean on --roles A,B,C,D,E,F,G,H,V,M,L,secretary --hit-sample M,C,L --cap-usd 0.10
```

提示词文本或工具面变了，`PROMPT_VERSION` 要抬一格；抬版本与更新冻结面、重落 warm 读数、写 `PROMPT-HISTORY.md` 末节必须在同一笔里完成。

## [规范] §15 优先级：读数让位于能力，最小改法让位于治本

能力是目的，读数是能力的证据。两者冲突时让读数重新对准能力，而不是删掉读数。缺陷若是被破坏的不变量，最小改法只是把症状按下去；修完之后如果"同一条事实仍有两个来源、两个答案"，那就不是治本。

四条禁令：不把缺陷冻成受保护期望值；不自己批准自己（冻结快照的改动与它保护的声明不在同一个提交里重冻，重冻要单独一次并带理由）；不写"两处都能解释同一份数据"的兼容垫片；不用最小改法掩盖语义变化。治本时可以先让树红着，全部修完再做唯一一次重算（golden、基线、文档数字），单独一个提交并附逐格 diff。

## [规范] §16 当前设计要点（2026-12-19 至 2026-12-24）

**16.1 放弃必须独立判定必要性。** `no_longer_needed` 不是产出者自说自话的出口。命题类放弃除了有签挡板（`abandon_signed_proof_present`）与 MAPPING 引用挡板（`abandon_while_mapped`），还必须由秘书经 `abandonnecessity` 做独立于主人的语义判定；判否、判不成、缺判定面一律 fail-closed，拒绝码 `abandon_necessity_not_judged` / `abandon_necessity_not_genuine` / `abandon_necessity_replacement_invalid`。概念与定义仍可走低风险出口。

**16.2 M 的 p411 教法。** pending 多不是坏读数；不可轻举妄动，不得终止真研究。未决命题、开放方向、未完成证明、探索性计划必须保留并推进或如实交接；能放弃或撤销的只有重复劳动（重复稿、重复登记、重复实验、过时副本、可合并的重复板项），且须写清 `basis`。算力充足，有独立方向就按写集分波，用 `summon_many` 并发。判据见 `tests/test_m_prompt_protects_real_research.py`。

**16.3 调度与并发。** D 的召唤按猜想语境展开，裸号或猜想引用须带语境，不能只报一个编号；`summon_many` 按 target 拆行、多实例并发；写集相交的任务分波避免同表冲突（`policy.waves_of`）。同一角色的不同实例允许并行。

**16.4 收工与交付文案要忠实。** closing 汇总与交付文案不得把 `na` 写成 `pass`、不得虚报完成、不得无依据地使用完成语；收工门（八格）是 `contradictions / load_bearing / delivery / user_pending / substance / acceptance / artifact_ledger / literature_pending`（`closing.DEFAULT_CHECKS` 八格），`paper` 不在门里。`can_close` 读 `m_verdict`，`machine_pass` 读机器八格轴，二者都从 `closing_verdict` 派生。

**16.5 实验替换链。** `agent_e/void_experiment.py` 在作废或替代实验时写 `observations.evidence_supersession`（"被谁取代"链），`verify.list_experiments` 把 `replaced_by_experiment_id` 与这条链一并读出；旧读数不会因为换了程序就冒充现行证据。

**16.6 定义来源。** 论文中的定义必须来自台账里 `kind=concept` / `definition` 的 active 概念，覆盖读数在 `definitioncoverage`；缺定义时 G 召 D 生产，H 审定义覆盖。旧概念被 abandoned 后不能继续充当定义来源。

**16.7 论文对应表。** 概念与定义行在 MAPPING 里 `file=main.tex`（`papermapping.mapping_cells` / `_appendix_file_cell`）；`MAPPING.json` 顶层记录 `lean_enabled`，`MAPPING.md` 按生成档渲染，`mapping_reading` 不随读者 Lean 档漂移；旧包两档占位都接受，手改仍记 `md_drifted`。附录英文说明压到 600 字符内，`mapping_paper_mismatch` 核对附录与 json 渲染一致。台账引用只放在 MAPPING 和附录，正文不再强塞 `stmt:` 号。

**16.8 残项与签流程。** block 残项三态收口（证据 / acked / 交接）；pending-sign 与 same-body 登记回落；signed 之后放弃挡板（`sign_then_fault` / delivery risk）；同一命题新版本的清洁成立可清掉旧的重复送审或修复义务；F 的修复义务经 D 派单，不再直呼 F。V 审稿只认 `proof_manuscript`，不写、不读 `proof_no`；号只在台账，由稿路径反查。

**16.9 自愈、优化与继承。** `selfheal` 的 S5/S6 负责优化续跑与板项唤醒；点名优化只看未优化状态，读不出来时 fail-closed；优化稿归属提交者 B。继承保留源号并做碰撞审计；继承签按稿路径反查现行 `proof_no`；旧 fault 不污染继承签；继承剔除 unsigned / 借签的坏路径并重编剩余路径号。

**16.10 审稿与写前门。** `review.verify_fixes` 的审核轴在文档 status 不变时也要落；论文写前门检查定义顺序、未用引理、重复步骤、台账元话语；`conductor.ack` 写停止通知并自动 ack；监控回合允许 `conductor.patrol` / `patrol_verdict`；F→D 的唤醒走 obligations；孤儿稿按归属、同实例在飞与同族 peer 接回。

## [规范] §17 声明层与实现的分工：检测面交机器，判断面留人

实现变了、声明没跟上，机器能算的只有"差在哪"，算不出"这处该算哪一种"。所以把差算成可直接粘贴的账（缺哪一行、处数从几变几、from/to 编辑清单），判断由人写；判据照旧红，变的只是红的可操作性。

人只需回答三问：这处是拒绝、真失败，还是读数？这次契约演进是否合法、理由是什么？这份文档算当前规格、历史证据，还是显式不入册？答案都是判断而不是数。把判断也交给机器，等于让实现成为规格、让豁免表自证——`returns` 基线只能自动 diff、自动填 edits，不能自动重冻；重冻永远是单独一笔、人逐格看过、带 `reason`。

## [规范] §18 写盘纪律（LF）

仓库里的文本产物一律用 LF。`Path.write_text(text)` 在 Windows 上缺省 `newline=None` 会把 `\n` 翻成 `\r\n`；行尾一变，`sha256` 跟着变，而禁改区批准台账钉住的就是 `sha256`。写仓库文件用显式 `newline="\n"`、`write_bytes`，脚本或探针用 `tools/write_lf.py::write_lf`；收口前用 `python tools/eol_gate.py --root .` 读一次漂移，`exit 2` 表示没查成而不是干净。R012 同时守写盘 API 与盘面 EOL 两面。
