# 提示词沿革（p377–p411）

提示词版本号 `agent_prompts.PROMPT_VERSION` 当前是 `p411`（2026-12-24）。它不是给提示词起名字用的装饰，而是模型可见面的合同号：角色 policy、动作行、手册、共用段或工具声明只要变了渲染结果，就要把版本号抬一格。每次抬版本同时做四件事：重算十一格摘要，重冻 `agent_surface_snapshot.json` 与 `f_prompt_literals.json`，落两档 warm 读数，并在本文末尾新增一节。`STEP_VOLATILE_FACTS` 的键集在 p377 到 p411 之间一直是 15 格，变的是段文本，不是事实键。

下面按阶段记关键变化，不逐字抄提示词。每段的版本号都有可复算的落点：`agent_prompts.PROMPT_VERSION` 是当前值，`tests/test_agent_prompts.py` 的 `_FROZEN_PROMPT_VERSION` 是冻结值，两者由判据钉住。

## p377–p381：责任链、环境与审稿环

- **p377**：`manuscripts.adopt_claim` 进入 B/E/F 的工具行（`roles=("B","E","F")`），其余八格只差版本行。它是后来"老实例认领"与"继承责任面"的接口起点。
- **p378**：H 的审稿环落在 `hreviews.py`：逐轮审校台账、现行论文正文 sha 三态、判词作为 `h-review@` 通知送达 G。M 的送 H 审 brief 与验收表两行（`reviewed_current_rows` / `review_files`）随这一笔记进模型面。
- **p379**：G 不再把台账 `kind` 绑定为环境，改为按行文逻辑在 theorem / lemma / proposition / corollary 中自选，但每个承重环境必须交代依据（更早环境的 `\ref` 或"首次给出"），也不能把在册定理改印成 Example / Definition 降档。
- **p380**：派 H 的人从 M 改为 G。M 的 brief 只写"要送 H 审、审哪份稿"，实际由 G 在那一趟里派 H；`h-resubmit@` 与 `h-review@` 的收件角色都是 G。
- **p381**：H 自己的声明里"主控派你审论文"改成"论文这侧由 G 派你审"，与 p380 对齐。

## p382–p391：形式化回执与交叉对齐

- **p382–p383**：B 新增"形式化验过之后再登记一次，第 4 位才同步"；p383 修正为"原样照抄在册那一行再交一次"，只给 `statement_id` 会被参数门拒，命中 already 路径的回执 `formal_synced` 才是同步的那一笔。
- **p384**：L 的 `formal.formalize` 收 `script_path`：改一版再验时把上一版返回的路径传回，原地覆写同一份 Lean 程序、沿用同一个号；已绑实验行的程序受控拒 `script_path_not_reusable`。程序身份挂在路径上，与 E 的 `run_experiment(script_path=…)` 同形。
- **p385–p386**：`formal.formalize` 摘要收进工具面 100 字预算，教法留在参数 description。
- **p387**：Lean 逐步对照表从 `code/formal/` 搬到 `out/formal-logs/`，与 E 的实验日志同族；旧落点读侧标 legacy，迁移与继承都带上被引 Lean 的 steps。
- **p388–p389**：交叉对齐批次。A 的报告落点改回 `manuscripts/A/a-report-<号>.md`，D 的研究稿缺省 `manuscripts/D/d-research-<号>.md`；F 手册不再教 `F→B` 直接边，交稿向上走 D；V 的入边是 B/E/F；论文读数改指 `readings.delivery.bodies.paper`；`faculties` 与 `READ_USAGE` 收字。
- **p390**：本地材料从 system 的静态段改成 `AgentLoop._prompt` 在每步 user 尾部按真实工作区现读；C 报告的 `suggestions` 增加只读读面，D 只做读数、不自动立项；C 的 `gaps` 提交检索请求默认关闭，CLI 用 `--submit-requests` 显式打开。
- **p391**：C 不再点名自己没有的 `conductor.state`；G 的 policy 压回字数线。

## p392–p396：数学问题的归口与证伪通道

- **p392**：G 遇到硬核数学问题（定义缺口、条件不足、命题不真、证明某步错）一律找 D，不自行抹平、不擅自降为猜想；D 知道 B 有证伪通道 `refute_by_sign`；M 的处置曾加第三条路，p393 按字数线回退。
- **p393–p394**：G 的数学归口收进 policy、手册不再加段；D 的三条路压实；G policy 再压 6 字节。
- **p395**：恢复 p392 误裁的 F 手册约 85 行（计划级 salvaged、两态退回、送审表、v-resubmit、未签闭环）；同时修正版本账段头里重复旧版号导致"末节"读错的问题。
- **p396**：G 手册把"长路径/长哈希"换成"排版与展示"（转写按论文阅读重排，不越出版心）；H 手册加"文本美观度：H 自己读、自己判"，不新增机械门；F/E 补玩具例子（`kind="example"`，只认 `e-proof` 穷举通道）；动作行加手册指针；L5/L6 加固定 AI 声明并摘掉第二渲染器，工具总数 130→129。

## p397–p401：概念定义、叫停与 V 的 proof_no

- **p397**：H 的声明去掉自己没有的工具名；D 的动作指针收敛；E 的 example 教学压缩。
- **p398**：B 手册新增"概念/定义先写完整定义，再交良定义证明"四件教法，覆盖 `register_statement` / `land_manuscript` / `open_polish_copy` / `ingest_manuscript` 全流程；明确占位句不是论证；`path_group` 随 opened 记录落盘。
- **p399**：删掉"别等全部研究落定才第一次派 G"的早派口径，改为研究没落定不派 G、全部方向落定且都已签后一次成文。
- **p400**：M 新增"叫停-优雅停"：用户说停先走 `conductor.stop`（缺省优雅停，`stop_file→4`），不要用 `closing` 或 `final` 硬收（`final_refused→5`）。
- **p401**：V 审稿与 `proof_no` 完全脱钩：`verify.verify_proof` 删除参数，V 只按 `proof_manuscript` 从手稿槽反查台账里的号；签文件不写、`land` 不读、legacy 复盘只从台账锚点取号。同笔清理源码注释里的 Markdown 粗体。

## p402–p408：台账引用、优化与放弃

- **p402–p403**：台账引用只出现在 MAPPING 与附录，G 不再被逼着把 `stmt:` 号塞进正文；closing 的 T3 与 `doc_tools.paper_body_gate` 的旧反真空随之退役；G/H 提示词口径收敛。
- **p404–p405**：自动二阶段只对**没有真 V 签**的稿保留（未签、占位稿、缺良定义证明的概念空白稿）；已有真 V 签的自产稿不自动进入、不拦 B 收工；点名优化只看 `optimized` 未为真的命题，不看 V 签或提交者。自愈侧 `manuscript-orphan` 不再作为需清义务，`_fix_target_live` 给修复义务加目标 liveness，旧稿被换下/放弃/取代就 `skipped`；S5 良定义义务保留。
- **p406**：放弃扩为五档，新增 `no_longer_needed`（命题没错但对核心理论成果不再需要，须写 `abandon_basis` / `why`）；B/E/F 的未完成稿先 `manuscripts.adopt_claim` 接进责任面，否则写入按 `claim_not_yours` / `row_not_yours` 拒；M 的 `conductor.board` 默认 limit 20→200，交差前全量看 pending 并按价值分诊。
- **p407**：M 手册不点名自己没有的工具；恢复 `v-resubmit@<命题号>@<proof_sha256>` 不欠 ack 的教法（只有新的干净"成立"或父/M 显式撤销能收口）；closing 的 work-void 读侧改调 `lifecycle.state_of_statement`。
- **p408**：放弃闸加有签挡板 `abandon_signed_proof_present` 与 MAPPING 引用挡板 `abandon_while_mapped`；B 手册补"已登记命题追加无号先签（pending）F 稿"的 `ingest_manuscript(mode="apply", cells=["proof_text"], conflict="append")` 路径。

## p409–p410：清洁与独立必要性

- **p409**：B 手册去掉真机 sha 与槽号示例，改成"同 sha 的唯一登记槽"，按 R6 清洁模型面。
- **p410**：命题类 `no_longer_needed` 必须有独立于主人的必要性判定：秘书经 `abandonnecessity` 复用既有 seam 判一次，概念/定义仍走低风险出口；判否、判不成、缺判定面一律 fail-closed。新增拒绝码 `abandon_necessity_not_judged` / `abandon_necessity_not_genuine` / `abandon_necessity_replacement_invalid`。

## p411

用户裁定：M 不可为清 pending 轻举妄动。M 技能"收工-一份权威结论"里原本"边角概念 / 旧证据 / 凑数项优先放弃"的导向，改为"只有重复劳动可撤，真研究保留"。

- **pending 多不是坏读数。** 它是待办存量，不是债、污点或 KPI；价值只用来排先做哪件，不许以"pending 太多 / 要清零 / 读数好看 / 快收工"为理由放弃或终止真研究。
- **不可轻举妄动，不得终止真研究。** 未决命题、开放方向、未完成证明、探索性计划哪怕难、慢、久无进展，也必须保留并推进，或如实交接；不许用 `no_longer_needed`、`difficulty`、`void_items` 或叫停关掉它们。
- **能放弃或撤销的只有重复劳动。** 已被成立 V 签或等价路线覆盖的重复推导/重复稿、重复登记/重复实验、过时副本、可安全合并的重复板项；仍要如实写 `basis`，不得把数学错误或困难写成不再需要。
- **算力充足，不要害怕多开子智能体。** 有独立方向或可并行的活，就按写集分波，用 `summon_many` 多实例并发；不为省预算、怕多发或怕 pending 变多而串行。预算与墙钟是安全阀，不是不派活的理由。
- **原有工具纪律全部保留。** 同族认领 `adopt_claim`、`no_longer_needed` 独立必要性判定、重送/销号口径、closing 的 `can_close` / `machine_pass` 口径都不变。

这一版只改 M 技能正文；冻结摘要、golden、F 字面、warm 两档、钉表与 facts 账本随版本一起重落，`M_policy` 未动且仍在字数线内。判据见 `tests/test_m_prompt_protects_real_research.py`。
