# 读代码的入口：八层 + "想改什么 ⇒ 读哪几个文件"

> **这份文件回答一个问题：我现在要改的东西，代码在哪、判据在哪。**
>
> 起因（`draft/36` §3）：`src/agentflow` 里文件多、单文件大。**当次读数（2026-12-14 按现盘重算 `scripts/recompute_map_headline.py`；含同日并行路的未提交改动）：**
> 口径：`src/` 下全部 `*.py`（`__pycache__` 不在里面），逐文件 `read_text().splitlines()` 求和）：
> **526 个 `.py`、418,273 行**，**72 个文件超过 800 行**（**全仓最大的是 `agent_loop.py`，20,983 行**；§3 那张表里最大的一行同为 `agent_loop.py` —— 批 R40 把它补进了那张表）。
>
> **2026-11-29 MOVEENUM（E 侧落稿迁到 `manuscripts/E/`）：** `e-num` 的 canonical 目录改为
> `manuscripts/E/`（与 `e-proof` 同目录、靠前缀区分）；旧落点不做兼容读，旧盘文件由
> `temp/moveenum/migrate_enum_landing.py` 一次性迁移。`experiments` 行新增
> `manuscript` / `manuscript_sha256` 两格（行级可核指针）。判据
> `tests/test_moveenum_landing.py`。
> **2026-11-21 COL2 合稿路（p313 一次冻结，观测 19:4x）：三格 418 / 319,694 / 72。**
> `>800` 的 **73 → 72**：`specs/b.py` 821 → **798**（PA4 的方法学条与「同一条定理多种证明」
> 条**逐字搬进** `specs/b_ingest_policy.py` 的 `B_METHOD_POLICY` / `MULTI_PROOF_POLICY`，
> `specs/b.py` 在原位置用 `*…` 摊回，渲染顺序与逐字文本未动）—— `specs/b.py` 是这一格里唯一
> 跨线的那一个文件，搬完没有新文件越过 800。同批 `sysresidue.py`（442 行）与
> `sysguard.py`（215 行）两个模块在 §1.2 补了位置行。三格另两格不动（`>200` 行的函数
> 95、跨文件逐字重复段 2）。
> **2026-11-21 SKILLFIX（p314，观测 21:2x，本路）：** skills 侧修补（规矩 6 的落盘笔）。
> 删 `B/重抽取-什么时候提、怎么给依据`（15 个 lp-ball 工作区 `reprocess_requests` 全 0 行、
> 三个动作各 0 次、0 读 ⇒ 场景至今不存在），把 `V/假设轴-前提是否真被满足`（0 读）并进
> `V/复核`（77 读）；四处语义错（`C/结构` 的 `C.handle` 登记口、`V/自足` 写只读返回键
> `detail`、`D/一轮` 的「十五个动作」、`B/审美` 摘要里 2026-10-29 已废的判据）与三条
> 零读取的触发点（`M/唤醒` / `B/优化` / `shared/取数`）同一笔改。`agent_skills.py`
> 4948 → **4859** 行（52 → **50 条**；§3 那一行按现算改）。三格：`>800` 的 72、函数 95、
> 重复段 2 收口复跑全绿（21:2x 时函数那格曾读到 96 —— 并行路 `projects.py::run_project`
> 170 → 201 行；把本路三份 src 改前件换回去重跑仍是 96 ⇒ 不是本路抬的；那条路 21:28 收口
> 后复跑回 95，基线没动）。提示词 p313 → **p314**（十一格全换、`agent_surface`
> golden 重冻、`tool_surface` golden 0 行差异、`ROLE-GUIDE` 重生成、warm 两档真跑
> cap 0.10 合计 $0.056105）。
> **2026-11-21 FINALIZE（p315，观测 22:0x，本路）：** 三格按现盘重算 —— **418 个 `.py` /
> 320,319 行 / 72 个 >800**（比 SKILLFIX 那一格 -43 行：PA6 的两处技能正文压缩
> `产出-只产意见-签分两档` §一 340 → 221 字、`找文献-换招法而不是换说法` 1270 → 204 字；
> `agent_skills.py` 4,859 → **4,828**，条数仍 50 ⇒ §3 那一行按现算改）；另两格不动
> （`>200` 行的函数 95、跨文件逐字重复段 2）。本路两笔：① PA6 的规矩 7 精简 13 处
> （`--check` 13/13 anchored ⇒ `--apply` 13/13 命中、0 失败，源文件净 -1526 字）；
> ② PA6 报告 §4 的 stance 14 句逐句改写成可核说法（保留原意，落点换成条文格里真有的那一格：
> 草稿本行 / `lit.stage_add` 的 `relevance` / `statement_full` /
> `analysis.register_report` / `worth` + `confidence` / `research.write_note` /
> `result=refutes|supports|inconclusive` / `self_assessment.next_move` /
> `revise` 的 `fixed_findings` / `review.scan` 的 `file` + `line` + `ref` /
> `defect_step` + `findings`）。提示词 p314 → **p315**（十格换值、L 逐字未动；
> `agent_surface` golden 重冻只差 11 个 `prompt` 字段、`tool_surface` 0 行差异；
> `ROLE-GUIDE` 重生成 250,245 字符；warm 两档真跑 cap 0.10：关档 $0.062701 /
> 开档 $0.050772，合计 $0.113473）。判据侧两处由判据自己驱动：`_NON_TOOL_DOTTED_TOKENS`
> 补登记 `self_assessment.next_move`、摘掉随 P09 退役的 `v_signature.sha256`。
> **2026-11-21 SEEDREADME（观测 13:3x，本路）：** 行数 313,045 → **313,057**（本路 +12：
> `seedinject.py` 的 README 文案（同一真身四行 + 禁令）与 `locallib.py` 的声明读取/匹配
> （`RELIABLE-REFERENCES.json`）、`specs/m.py` / `specs/a.py` 的政策段、工具与动作那道
> 声明闸；差额与并行路的未提交改动一起算在现盘读数里）。`.py` 数 **394**、
> **72 个 >800**、`agent_loop.py` **16,125** 行三格不动（三格 72 / 95 / 2 未抬）。
> 提示词 p308 → **p309**（与 FACTSFIX 同一版号：A / M 两格；两份 golden 按现值重冻、
> `ROLE-GUIDE` / `SYSTEM-COMPONENTS` 重生成、warm 两档真跑 cap 0.10；两处 README 同一真身）。
> 另给 `seedinject.py` 补了 §6 的位置（SEEDCORPUS 留下的已知红），`RELIABLE-REFERENCES.json`
> / `SEED-README.md` 登记为运行时产物（`test_reading_map` 的豁免表）。
> **2026-11-20 RESTORE（观测 21:5x，本路）：** 三格与 `agent_loop.py` 按现盘重算（上一格
> BDUTY 是 310,195 行；差额来自并行路的未提交改动 —— 本路 `src/` 行数净变 0）。`.py` 数 **393**、
> **72 个 >800**、`agent_loop.py` **15,953** 行三格不动（三格 72 / 95 / 2 未抬）。
> 本路还原 `2ab3bbdb` 误清的 `agent_f/core.py` 65 处代码字符串字面量（69 对强调；逻辑与行数
> 一字未动）⇒ 提示词 p304 → **p305**（十一格 system 摘要逐字未动、两份 golden 重冻 0 行差异、
> `ROLE-GUIDE` / `SYSTEM-COMPONENTS` 重生成后逐字一致、warm 两档真跑，cap 0.10）。
> **2026-11-20 BCRETIRE（观测 12:5x，本路）：** 行数 309,165 → **309,278**（`agent_loop.py` 15,858 → **15,953**：
> 广播通道退场的写入口受控拒 `broadcast_retired`（`_broadcast_retired_refusal` + 两个写入口 + 发件钩子）
> 与几处注释；`agent_prompts.py` 3,618 行，只换段文本（`LOOP_PROTOCOL` / `HANDOFF_PROTOCOL` / 官能表），
> `.py` 数 **392** 与 **72 个 >800** 两格不动；三格 72 / 95 / 2 未抬）。提示词 p301 → **p302**
> （十一格全换、两份 golden 重冻、`ROLE-GUIDE` 重生成后逐字一致、warm 两档真跑，cap 0.10）。
> **2026-11-20 ALITER（观测 13:2x，本路）：** 行数 309,278 → **309,290**（本路 `specs/a.py` +6：
> A 的文献流水线改成无条件的下一步、引用闸那半句保留、deliverable 与 `search_literature` 的
> summary 同步；其余 +6 是 BCRETIRE 那一格观测之后同路的未提交增量）。`.py` 数 **392** 与
> **72 个 >800** 两格不动（三格 72 / 95 / 2 未抬；`agent_loop.py` 仍 15,953 行）。
> 提示词 p302 → **p303**（变化格 A / D / F / H / M、两份 golden 重冻、`ROLE-GUIDE` 重生成、
> warm 两档真跑，cap 0.10）。
> **2026-11-20 BDUTY（观测 13:3x，本路）：** 行数 309,290 → **310,195**（本路五处净增约 +150：
> `specs/b.py` 770 → **799**（职责档 / 边界三条 / 交付物与立场各一截；**仍在 800 线内**，
> 所以 `>800` 那一格不动）、`specs/b_ingest_policy.py` +20、`specs/b_sign_policy.py` +13、`specs/m.py` +12、
> `agent_skills.py` 新增一条 B 手册 +72；其余增量来自并行路的未提交改动）。`.py` 数 **392**、
> **72 个 >800**、`agent_loop.py` **15,953** 行三格不动（三格 72 / 95 / 2 未抬）。
> 提示词 p303 → **p304**（变化格 B / M、两份 golden 重冻、`ROLE-GUIDE` 重生成、warm 两档真跑，
> cap 0.10）。
> **2026-11-20 READMAP 追平（观测 11:1x）：** 三格与 `agent_loop.py` 按现盘重算（上一格是
> 2026-11-19 的 326 / 308,279 / 75 / 15,862）；§3 表六行按现算改（`agent_loop` / `providers` /
> `gates` / `schema` / `cli` / `claimanatomy`）；另给 2026-11-20 拆出来的 66 个模块补了位置
> （§1.1：12 个 `clock*` 在第 6 层、36 个 `secretary_*` 与 18 个 `v_*` 在第 4 层）。
> **2026-11-20 ROLECLEAN 多路收口（观测 08:3x，七路并行改动同树）：** 行数 306,616 → **308,292**
> （B/D/A 的提示词对齐与死入口清理、M/H/L/V 的旧路清扫、WEBUI/FINALAUTH/CLOCK 的增量一起落在这一格；
> `.py` 数 323 → **325**：`clockbase.py` / `clockrun.py` / `clockevents.py` / `clockbookindex.py`
> 是 CLOCK 路（SPLIT-1）新拆出来的模块，读图里的位置已由该路补进 §3（`clock.py` 那一行下面四行））；
> **2026-11-20 PROOFCHAN（观测 08:4x）：** 本路把 `agent_b` 下那个 `proof_research` 模块整个删掉
> （75 行 / 1 个模块：那个升级入口 src 0 调用、只有测试在调）、
> `agent_b/core.py` 少一行（mixin 的 import）、`proofreport.py` 少 22 行（B→D 那套
> 消息形态随入口一起退场）—— 本路净减 1 个 `.py`（删掉那 75 行）＋三处同族的几十行小改
> （同一刻别的路也在动这几棵树，三格读数一律按现算追平，不按本路的增量推）。三格 75 / 95 / 2 未动。
> **75 个 >800** 不动。**函数那一格是已知红**：现测 96、基线 95，
> 越过的一处是 `webui/readers.py::_closing_block`（187 → 221 行，WEBUI 路持有）——
> 按业主口径「三格不许抬」，要由持有方拆函数，**不抬基线**（`tests/test_repo_survey_does_not_get_worse.py`
> 此刻红的正是这一格）。
> **2026-11-20 追平（观测 2026-11-20 03:4x，收口提交 `aac0d363`/`cc2aadcc` 之后）：** 行数 305,959 → **306,007**
> （本轮的 closing/agent_loop/secretary/finalauth 增量）；`.py` 数 **323** 与 **75 个 >800** 两格不动。
> **2026-11-20 P6FIX（观测 2026-11-20 05:5x）：** 行数 306,007 → **306,330**（`closing.py` +323：
> 「攻（攻坚推进）」补「稿拿到 V 签 / 按稿在写计的」两条并列通路，逐轮 `why` 不再在 0 推进时丢掉）；
> `.py` 数 **323** 与 **75 个 >800** 两格不动（`tests/test_repo_survey_does_not_get_worse.py` 的
> `BASELINE` 一个字节没抬，三格 75 / 95 / 2 现测不动）。
> **2026-11-20 P6FIX2（观测 2026-11-20 07:36）：** 行数 306,330 → **306,616**（本路 `closing.py`
> 的增量 + 同刻并行路对 `closing.py` / `verifications.py` / `agent_v/core.py` 等的增量一起落在
> 这一格里 —— 并行还在写，收口时按现盘重算为准）。本路这一笔是「攻（攻坚推进）」的**轮级**
> 判据补第五档「自足证明」—— `action=proof` + 该轮 `## 依赖` 空表 + 稿已落地 ⇒ 逐轮
> `advanced_by="self_contained_proof"`，于是 lp-ball-12 的 27 轮 proof 里"有稿的 12 轮"
> 不再被记成"没推进"；`.py` 数 **323** 与 **75 个 >800** 两格不动（`BASELINE` 一个字节
> 没抬，三格 75 / 95 / 2 现测不动）。
> **2026-11-19 SPLITREAD（`readouts.py` 的三份表格实现收成一份；读数时刻 2026-11-19 23:06）：**
> 323 个 `.py` 不变；**305,800** 行（上一格 305,820；本笔 `readouts.py` 806 → **786**：
> 删掉 `_shown_width` / `_pad` / `_table` 那三处 `errorstats` 同名实现的逐行副本，
> 调用点改指 `ES._table_lines` 那一份）；**75 个 >800**（76 → 75：`readouts.py` 回到线内）。
> ⇒ **三格基线（75 / 95 / 2）一个字节没抬**：`tests/test_repo_survey_does_not_get_worse.py`
> 的 `BASELINE` 未动，5 passed；`tests/test_reading_map_counts.py` 与 `tests/test_reading_map.py` 合计 8 passed。
> 行为等价：`agentflow inspect stats {errors,flow,cost,gates,all}` 的 stdout 与改前**逐字节相等**
> （`temp/splitread/before.txt` 与 `temp/splitread/after.txt` 的 sha256 相同）。§3 表不动（`readouts.py`
> 不在那张表里；表内各行行数未变，`tests/test_reading_map.py` 的 §3 判据照旧绿）。
> **2026-11-19 BOOKKEEP（机械记账：三格 + §3 三行按现盘追平；读数时刻 2026-11-19 22:55）：**
> 323 个 `.py`（322 → 323：`autoretire.py` 199 行，ROOTGATE-③ 的新顶层模块，
> 已在 `tests/test_release_all.py::_AGENTFLOW_TOP_LEVEL_MODULES` 登记）、**305,801** 行
> （上一格 304,058；差 +1,762）、**76 个 >800**（75 → 76；第 76 个是 `readouts.py` 806 行 ——
> HEAD 799，越过 `>800` 线 6 行；按 ③ 的诊断拆/搬回 800 以内之后这一格回落到 75）。
> ⇒ **三格基线（75 / 95 / 2）一个字节没抬**：`tests/test_repo_survey_does_not_get_worse.py`
> 的 `BASELINE` 未动；76 是**读数**不是抬基线，它要由拆分消掉，不是由改基线消掉（`test_repo_survey`
> 此刻仍红，红的正是这一格）。§3 表三行：`agent_loop.py` 15,675 → **15,726**、
> `agent_skills.py` 4,743 → **4,746**、`cli.py` 6,191 → **6,223**。`readouts.py` 不在 §3 表里
> （那张表是逐个点名"为什么这么大"的策展清单，不是 `>800` 的完整名单），所以不补行。
> 全仓 `tests/test_release_all.py` 的计数类断言按现算追平：`docs/DEVELOPMENT-SPEC.md` 的
> `LIVE-READINGS` 块 `webui_routes` 34 → 35、`webui_routes_get` 26 → 27、
> `webui_test_files` 36 → 45（判据 `test_development_md_linter_readings_and_rule_range_match_the_repo`）。
> **2026-11-19 R10FIX（第十趟真机六条缺陷）：**
> 322 个 `.py` 与 75 个 `>800` 两格不变；**304,058** 行（上一格 303,655；本笔 src 净增 +403：
> `agent_loop.py` +164（信箱"读不成"只报一次 / 调用信封多包一层的受控拒 / H 判词按 open
> finding 回写）、`closing.py` +72（承重门改读 `proof_review_gap` + 门槛以下断言的读数 +
> 文献消化 unmet 文本收成一份）、`verifications.py` +96（`_issued_anchor_of_pending`：
> 尾行不是结论时认已发签锚在的那一行；票数按锚点那一叠数）、`jsonlfile.py` +58（行界只认
> `\n`；坏行按行号范围折）、`vsigns.py` +11（认领读数透传 + 两个 JSONL 读口的行界）、
> `sign_counting.py` +2（同上））。
> 动 schema/specs/golden 的条目：无 ⇒ 不重冻、不抬 `PROMPT_VERSION`（提示词一格未动）、
> 不重跑 warm。函数体量三格现盘复测 75 / 95 / 2 逐格未抬；`lint_rules --strict` error=0。
> > **2026-11-19 R9FIX（第九趟真机十条缺陷）：**
> 322 个 `.py` 与 75 个 `>800` 两格不变；**303,655** 行（上一格 303,184；本笔 src 净增 +471：
> `agent_loop.py` +269（收工前自动收尾 / 叫停归属 / 被掐断子的 run_end / H 裁决回写）、
> `closing.py` +57（文献消化队列的 `unprocessed_reason` 在它自己那一行读）、
> `conductor.py` +32（单件 summon 也扫待认领队列）、`stopctl.py` +29（开关负载的人话归属）、
> `vsigns.py` +53（「该发签却没发」的 appended 记录）、`verifications.py` +26、
> `tools/search_tools.py` +10（回填与终局同处）、`tools/conductor_tools.py` +9（义务对账的根）。
> 动 schema/specs/golden 的条目：无。十一格现算仍 `changed = []`。
> 复跑命令（三格一次打全）：
> `python -c "import pathlib;fs=sorted((pathlib.Path('src')).rglob('*.py'));L=[len(p.read_text(encoding='utf-8').splitlines()) for p in fs];print(len(fs), sum(L), sum(1 for n in L if n>800))"`
> **2026-11-19 CLOSE1 K1 收尾③（SH-02：循环配置表有实例轴）：**
> 322 个 `.py` 与 75 个 `>800` 两格不变；**303,016** 行（上一格 302,993；本笔 src 净增 +23：
> `agent_loop.py` 的 `LlmBackend._loop_cfg` 成为"这一趟的循环配置"的唯一入口 ——
> `(角色, 动作)` 那一格之后叠 `by_instance[<实例>]`；`call` 只调它一处）。
> 十一格现算仍 `changed = []`。函数体量三格现盘复测 75 / 95 / 2 逐格未抬。
> **2026-11-19 CLOSE1 口径两处（EM-09 的 ARTIFACTS 两格分工 + BR-01 的判重键）：**
> 322 个 `.py` 与 75 个 `>800` 两格不变；**302,993** 行（上一格 302,981；本笔 src 净增 +12：
> `exhaustionreport.py` 的 `land_report` 改成落 `instance` / `task_id` /
> `identity_conflict` 三格而 `producer` 保持角色标签（`artifacts.FIELDS` 的声明是
> producer = 哪个角色、instance = 哪一支笔）、`statementledger.duplicate_hits` 写明
> 「判重键按命题正文，归属按稿 + 写者」这条口径（键不动，K17 的 `claim_intake` 是
> 归属那一半））。十一格现算仍 `changed = []`。
> **2026-11-19 CLOSE1 K12/K16（台账行自己说得出「这一笔是谁的」）：**
> 322 个 `.py` 与 75 个 `>800` 两格不变；**302,981** 行（上一格 302,900；本笔 src 净增 +81：
> `litstage.py` +73（`claim_delegation`：委托认领落在候选行的 `claimed_by` /
> `lease_until` / `claimed_at` 上，租约语义与 `search_requests` 同一套）、
> `agent_a/run_once.py` +6（`_claim_pending` 逐委托过认领，认领不到的不写并写清谁持着）、
> `conjectureledger.py` +2（`updated_by` 每次写都更新）、`schema.py` +2（`Conjecture.updated_by`
> 与 `LitCandidate` 的三格认领列，都带默认值 ⇒ 老行照读，`SCHEMA_VERSION` 不动））。
> 十一格现算仍 `changed = []`。函数体量三格现盘复测 75 / 95 / 2 逐格未抬
> （`vsigns.issue` 与 `doc_tools.build_document` 各压回 200 行线内 —— 新注释写进同一处的
> docstring，不占函数体）。
> **2026-11-19 CLOSE1 既有红（test_a2：登记元信息清单手抄一份，K6④ 加两行时没跟上）：**
> 322 个 `.py` 与 75 个 `>800` 两格不变；**302,900** 行（上一格 302,893；本笔 src 净增 +7：
> `proofregistry.py` 把 `_rewrite_head` 里那份内联顺序提成 `HEAD_META_ORDER`，并作为
> 「哪些行属于登记元信息」的唯一来源）。判据侧不再手抄六行（改从 `HEAD_META_ORDER` +
> `LEGACY_KIND_MARK` 取），另加两条断言：B 的稿头那两行确实在、而且 `parse_entry` 读得回来。
> 函数体量三格现盘复测 75 / 95 / 2 逐格未抬。
> **2026-11-19 CLOSE1 K1 收尾②（V / G / A / E / F 的写者身份收到实例级）：**
> 322 个 `.py` 与 75 个 `>800` 两格不变；**302,893** 行（上一格 302,816 是收尾①的读数；
> 本笔 src 净增 +77：`tools/verify_tools.py` +17（`_agent_v` 按 `identity` 现算 actor，
> 与 `_agent_for` 同一把尺）、`tools/search_tools.py` +22（`_Ctx.actor` 从 dataclass 默认值
> 改成按 `identity` 现算的属性 + `bound_actor`，`register(actor="")`）、
> `tools/doc_tools.py` +5（`documents.created_by` 与 `owner_*` 同源）、
> `agent_a/shelf_search.py` +3、`exhaustionreport.py` +12（`land_report` 的
> `owner` / `instance` / `task_id` / `identity_conflict` 四格）、
> `verifications.py` +3（`issuer` 取判词行的 `verifier`）、`vsigns.py` +8（`issue(issuer=)`）、
> `agent_v/core.py` +2、`agent_f/core.py` +4（`submitted_instance`）、
> `schema.py` +5（`SearchRequest.submitted_instance`，带默认值 ⇒ 老行照读，
> `SCHEMA_VERSION` 不动）、`host.py` +2（`_ACTOR_IN_CONFIG` 收 V））。
> 十一格现算 `changed = []`（`temp/batch5/recompute_digests.py`）⇒ 提示词一格未动，
> 所以不抬 `PROMPT_VERSION`、不重冻 golden、不重跑 warm（动的是写盘面，不是提示词）。
> 函数体量三格现盘复测 75 / 95 / 2 逐格未抬。
> **2026-11-19 CLOSE1 K1 收尾①（会话事件 / 草稿本 / 进程登记 / 形态台账带实例）：**
> 322 个 `.py` 与 75 个 `>800` 两格不变（本笔没有新增模块；`sessions.py` 792→800 未过线）；
| `sessionscurrent.py` | 98 | 缺省会话号解析（按 runs 里活进程认正在跑的那一场） |
| `agent_c/proof_provenance.py` | 23 | 证明链报告两格的薄转发（依赖分类 / 文献） |
> **302,816** 行（上一格 302,758 是 BATCH6 的读数；本笔 src 净增 +58：
> `agent_loop.py` +34（`note_path` / `write_note` / `notebook_digest` 收实例标签，
> 草稿本按 `(角色, 实例)` 分文件、`ARTIFACTS.producer` 实例级；两个 `notebook_digest`
> 调用点与 `_do_note` 传 `self.instance`；pid 登记 / 注销同）、
> `stopctl.py` +10（`pid_path` / `register_pid` / `unregister_pid` 的 `instance=`，
> 文件名 `runs/<角色>-<实例>-<会话>.pid`、登记体带 `instance`）、
> `sessions.py` +8（`append` 从 `identity.current_instance()` 补 `instance`；读不到不写键）、
> `agent_e/run_experiment.py` +6（形态闸调用点递 `task_id=conductor.current_task_id()`））。
> 函数体量三格现盘复测 75 / 95 / 2 逐格未抬（新增代码都在既有函数里，没有新函数）。
> **2026-11-19 BATCH6 收两处既有红（webui 的 ArtifactRow 面 + H 的 selftest）：**
> 322 个 `.py` 与 75 个 `>800` 两格不变（本笔没有新增模块、也没有文件新过线）；
> **302,758** 行（上一格 302,735 是 BATCH6 K17 的读数；本笔 src 净增 +23：
> `webui/readers.py` +6（`ArtifactRow` 补 `instance` / `identity_conflict` / `family`
> 三格声明 + `artifacts.FIELDS` 补 `family`）、`agent_h/core.py` +17（selftest 的
> 写工具面先按 `side_effect` 筛，再要求 `_H_WRITABLE_TOOLS` 一件不少）。
> 函数体量三格现盘复测 75 / 95 / 2 逐格未抬（新增函数都在 200 行线内）。
> **2026-11-19 BATCH6 K17（B 收编一份稿登记占用：owner/instance + 稿身份）：**
> 322 个 `.py` 与 75 个 `>800` 两格不变（本笔没有新增模块、也没有文件新过线）；
> **302,735** 行（上一格 302,601 是 BATCH6 K16 的读数；本笔 src 净增 +134：
> `manuscriptids.py` +65（`claim_for_write` 的 `purpose` / `sha256` / `family` /
> `target` / `takeover` 五格 + `claim_intake` / `intake_claim` 两个收编口）、
> `agent_b/ingest_manuscript.py` +57（`_ingest_intake_register`：占用登记 + 回执
> `intake_claim`）、`agent_b/register_statement.py` +12（两个会写库的出口各调一次 ——
> `ingest_manuscript` 本体贴着 200 行线，不能把这段塞进它里面）。
> 函数体量三格现盘复测 75 / 95 / 2 逐格未抬（新增函数都在 200 行线内）。
> **2026-11-19 BATCH6 K16（A 的当前委托按实例 / 回读回执落盘带实例 / 报告写者按实例）：**
> 322 个 `.py` 与 75 个 `>800` 两格不变（本笔没有新增模块、也没有文件新过线）；
> **302,601** 行（上一格 302,415 是 BATCH6 K14 的读数；本笔 src 净增 +186，全在
> `litstage.py`：`_instance_request_ids` / `_current_request_id`（当前委托按实例）、
> 回执从进程内字典改成落盘台账（键 =（实例, 委托））、
> 报告头的写者两行 + `write_report` 的 `writer` / `previous_writer` 回执）。
> 函数体量三格现盘复测 75 / 95 / 2 逐格未抬（新增函数都在 200 行线内）。
> **2026-11-19 BATCH6 K14（取号与读-改-写进同一把跨进程锁 + 并发豁免按行级互斥判断）：**
> 322 个 `.py` 与 75 个 `>800` 两格不变（本笔没有新增模块、也没有文件新过线）；
> **302,415** 行（上一格 302,257 是 BATCH5 的读数；本笔 src 净增 +158：
> `verifications.py` +72（`pending_write_lock` 两层锁 + `record_pending_sign` 的
> 读-取号-追加罩进同一个临界区）、`tools/review_tools.py` +37（`_advance_review_round`
> 的读改写在事务内、`record_finding` 的判重与轮次在事务内重算）、
> `rowscope.py` +34（`ROW_MUTEX_ACTIONS` / `row_isolated`：并发豁免的唯一条件判据）、
> `policy.py` +15（`_same_role_other_instance` 增加"两边动作都有行级互斥"一条））。
> 函数体量三格现盘复测 75 / 95 / 2 逐格未抬（新增函数都在 200 行线内）。
> **2026-11-19 BATCH5 K11/K12/K13（行级归属 + E 台账按实例认行 + 实验号按角色分号段）：**
> 322 个 `.py`（BATCH3 那格 321 → 322：新增 `rowscope.py`，行级归属的唯一判据）、
> **302,257** 行（上一格 300,606 是 BATCH3 的读数；其后 K9 收尾两笔与本笔一起把总行数推到
> 现算值——本笔 src 净增 +832：`rowscope.py` +332、`schema.py` +116（归属两格 +
> `ID_SEGMENTS` / `counter_key` / `counter_bands` / `segment_of_id` / `segment_for_role`）、
> `tools/table_tools.py` +76（读侧收窄 / 三处写闸 / `meta.row_scope`）、`agent_e/run_experiment.py` +77
> （写者身份 + 三处台账读法收窄 + 归属两格）、`verify.py` +42（分号段的连续性与计数器）、
> `tools/verify_tools.py` +39（`list_experiments` 按实例 / `evidence_for` 显式全库 / `_agent_for` 带 actor）、
> `store.py` +39（`alloc_id(segment=)` + `raise_counter_to` + `set_counters` 的合法键）、
> `agent_prompts.py` +17（p298 版本账）、`specs/e.py` +6、`specs/g.py` +6（各一条行级归属的教法）、
> `agent_e/author_script.py` +16（落点名带计划号）、`numericproof.py` +12（认行要唯一）、
> `agent_l/record.py` +12（L 的号段 + 归属两格）、`tools/doc_tools.py` +9（`doc.build_document` 盖归属两格）、
> `agent_v/core.py` +5（会审带上稿自己的实验号）、`agent_f/core.py` +3、`exhaustionreport.py` +1）。
> 95 个 `>200` 行函数与 2 段重复 docstring 两格不变（新增函数都在 200 行线内；三格现盘复测 75 / 95 / 2）。
> 连带：十一格 E / G 两格换值（36668798→f1dbf365、88294e2d→46333999）、`_FROZEN_PROMPT_VERSION`
> p298、`_VOLATILE_FACT_SETS` 追加 p298 一格、两份 golden 按现值重冻（tool 面契约未变）、
> ROLE-GUIDE 重生成（234,316 字符）、warm 两档重跑。§3 表不动（本笔没动那几行）。
> **2026-11-18 BATCH2 K3/K4（计划归属按实例 + 写回锁内合并 + 预算读数）**：
> 321 个 `.py`、**300,202** 行（HEAD `b7e9548c` 现算 299,839 ⇒ 本笔 src 净增 +363：
> `agent_f/core.py` +224（`_plan_scope` / `_plan_owner_of` / `_require_own_plan` /
> `_merged_plan_round` / `_write_plan(base=)` / `_ledger_budget`）、`agent_f/step.py` +43
> （归属闸 + 事务内增量合并 + `_history_round`）、`agent_f/_support.py` +27、
> `agent_f/list_plans.py` +20（每条带 `created_by`）、`agent_f/abandon_plan.py` +17
> （归属闸 + 放弃行的 `round`）、`agent_f/status.py` +16、`agent_f/create_plan.py` +15
> （判重按 `(created_by, problem_key)`））。文件数那一格 319 → 321 与 `agent_loop.py`
> 15,057 → 15,071 都是 BATCH1 落的 `identity.py` / `lifecycle.py` 与那几笔没追平的读数
> —— 这两格在 HEAD 上就是红的（`tests/test_reading_map_counts.py`），本笔按现算追平。
> 三格 75 / 95 / 2 逐格未抬（本笔没有新增 `>200` 行函数）。
> **2026-11-18 BATCH3 K5/K6/K7（claim 带实例 + 重写支核占用 / 判词版本绑定 + statements 稿身份 (族,号) / 计票按 review_call）**：
> 321 个 `.py` 与 75 个 `>800` 两格不变；总行数 300,202 → **300,606**（本笔 src 净增 +404：
> `verifications.py` +73（K7 计票委托 `sign_counting` + pending vid 跨文件唯一 + 版本码）、
> `proofoutcomes.py` +68（`claim_guard` + 头部改写搬入，控 `proofregistry` 体量）、
> `manuscriptids.py` +64（claim 跨进程锁 + `identity_key` / `claim_refusal`）、
> `exhaustionreport.py` +63（E 落稿两处 claim）、`agent_loop.py` +35（FX-13 按实例收窄）、
> `statementledger.py` +35（`statement_manuscript_identity`）、`agent_b/register_statement.py` +22、
> `agent_v/core.py` +21（`proof_changed_since_dispatch`）、`agent_e/run_experiment.py` +14、
> `secretary.py` +10（`manuscript_family`）、`agent_prompts.py` +8（p297 版本账）、
> `agent_f/create_plan.py` +7（回执带 `created_by`）、`agent_f/core.py` +5、`artifacts.py` +4、
> `tools/attack_tools.py` +1；`proofregistry.py` -14 与 `agent_f/manuscript.py` -12 是把实现搬到
> `proofoutcomes` / `manuscriptids`（两文件原在 800 行顶格，搬完仍 ≤800）。
> 95 个 `>200` 行函数与 2 段重复 docstring 两格不变（`register_or_rewrite` 197 行；
> 三格现盘复测 75 / 95 / 2）。§3 表不动（本笔没动那几行）。
> **2026-11-18 PLANLIFE②（`specs/f.py` 的计划生命周期教法改成与实现一致；p295 → p296）**：
> 319 个 `.py` 与 75 个 `>800` 两格不变；总行数 299,134 → **299,158**（本笔 src 增量 +24：
> `agent_prompts.py` +15（p296 版本账）、`specs/f.py` +9（`abandon_plan` 摘要 / policy 的
> 「计划关不关由稿决定」+ `attack.step` returns 的 `finish_gate` / `plan_status_reopened`））。
> 95 个 `>200` 行函数与 2 段重复 docstring 两格不变（只改字符串字面量；三格现盘复测 75 / 95 / 2）。
> 连带：十一格 F 一格换值（e2e4d6a1→8cc88743）、`_FROZEN_PROMPT_VERSION` p296、
> `_VOLATILE_FACT_SETS` 追加 p296 一格、agent golden 重冻、ROLE-GUIDE 重生成、
> warm 两档重跑（0.028279 + 0.027157 美元）。§3 表不动（本笔没动那几行）。
> **2026-11-18 PLANLIFE①（计划生命周期：稿没完工，计划本身就关不掉）**：
> 319 个 `.py` 与 75 个 `>800` 两格不变；总行数 298,881（HEAD `cd072285` 现算）→ **299,134**
> （本笔 src 增量 +253：`agent_f/step.py` +104（四条进终态的路各过 `_finish_gate`）、
> `agent_f/delivery.py` +75（`unfinished_manuscripts`：只读稿级的签）、
> `agent_f/core.py` +63（`_finish_gate` + `_derive_status` 的闸）、
> `agent_f/create_plan.py` +11（名额与判重共用 `TERMINAL_STATUSES`））。
> 95 个 `>200` 行函数与 2 段重复 docstring 两格不变（三个新函数都在 200 行线内；
> 三格现盘复测 75 / 95 / 2）。§3 表不动（本笔没动那几行）。
> **2026-11-18 LAST2（`_quote_carrier_write` 的守卫：同一份载体同一遍不回写，标记的稿号 / 稿名只增不减）**：
> 319 个 `.py` 与 75 个 `>800` 两格不变；总行数 298,835 → **298,859**（本笔 src 增量 +24：
> `agent_b/register_statement.py` +24 —— 重复登记那一支不再把只换了 `at` 的同一份标记回写成
> 一笔"写了东西"（`duplicate_statement` 的产出点自此不再随秒边界时有时无），
> 且稿号 / 稿名缺的轴从既有标记补齐、不被空串覆盖）；
> 95 个 `>200` 行函数与 2 段重复 docstring 两格不变（守卫写在既有 `_quote_carrier_write` 里，
> 没有新增函数；三格现盘复测 75 / 95 / 2）。§3 表不动。
> **2026-11-18 Z3FIX1（全量第一遍 Z3 的 15 条红：F 的 `_landed` 未初始化、B 的重复登记读音、G 的 PAPER_PACK 主语笔误、attack.step 的 `proof_output_count` 声明）**：
> 319 个 `.py` 与 75 个 `>800` 两格不变；总行数 298,816 → **298,835**（本笔 src 增量 +19：
> `agent_prompts.py` +13（p295 版本账；正文只把 `B 可以直接派 B` 的第二个 `B` 改成 `V`）、
> `agent_f/core.py` +6（`_apply_round` 在四档分发之前把 `_landed` 钉成 `False`）；
> `tools/attack_tools.py` 0（声明补 `'proof_output_count'` 是同行改写）。
> 95 个 `>200` 行函数与 2 段重复 docstring 两格不变（`_apply_round` 仍 1 个函数、没有新增 >200 行函数；
> 三格现盘复测 75 / 95 / 2）。§3 表不动（本笔没动那两行）。
> **2026-11-18 TEACH1（把 GUIDE1 报告 §3/§4 的「写着但与实现相反」逐条钉回实现：PAPER_PACK 的派 V 有主语、F 两格证明读数、成果身份 `stmt:`/`mss:`、M 认 `manuscript_unsigned`、F 两道门分别命名、L4 补送审、park 的 why 进模型一拍、B 的引用侧第一遍例外、E 的返回带 `v_sign`/`next_action`）**：
> 319 个 `.py` 与 75 个 `>800` 两格不变；总行数 298,336 → **298,816**（本笔 src 增量 +155：
> `agent_loop.py` +43（`_manuscript_block` 与 `_park_gate` 的缓存/注入）、
> `agent_e/run_experiment.py` +34（`v_sign` / `v_sign_hint` / `next_action` 三格）、
> `agent_prompts.py` +29（p294 版本账与 PAPER_PACK 改写）、`agent_f/core.py` +21
> （§2.2 送审段抽成模块级 `PROOF_DISPATCH_SECTION`，`_attack_prompt` 仍在 200 行线内）、
> `agent_skills.py` +7（两格读数与 `mss:` 身份）、`specs/m.py` +6、`agent_f/delivery.py` +5、
> `specs/f.py` +4、`specs/b.py` +4、`specs/b_sign_policy.py` +2；另 +325 是 HEAD 之前没追平的欠账，本笔一并追平）。
> 95 个 `>200` 行函数与 2 段重复 docstring 两格不变（新落的 `_manuscript_block` 52 行；
> 三格现盘复测 75 / 95 / 2，逐格未抬）。§3 表 `agent_loop.py` 15005 → **15057**、
> `agent_skills.py` 4736 → **4743**；其余行按盘上逐格现算相等。
> **2026-11-18 MPATROL1（巡查读数补两格：`doing.last_rejection` 与 item `unconsumed`）**：
> 319 个 `.py` 与 75 个 `>800` 两格不变；总行数 297,898 → **298,336**（本笔 +438：
> `tools/conductor_tools.py` +392（两格读数 `_last_rejection_cell` / `_unconsumed_cell`、
> 成员判据 `_task_step_events` / `_settled_events`、消费判据 `_consumed_evidence`、巡查句
> `_cell_anomalies`，以及 `_doing_cell` / `_patrol_reading` 的接线）、`agenttrace.py` +46
> （`step_events` 原始事件入口；起趟窗口拆成 `_window_steps`，`_steps_for_task` 仍只投影））。
> 95 个 `>200` 行函数与 2 段重复 docstring 两格不变（`_patrol_reading` 拆出
> `_agent_cells` / `_cell_anomalies` 后回到 200 行线内，本笔没有新增 >200 行函数；
> 现盘复测 75 / 95 / 2）。§3 表不动（本笔没动那两行；`agent_loop.py` / `researchpending.py`
> 的 15,005 / 488 是上一笔 OWNER1 的读数）。
> **2026-11-18 OWNER1（业主裁定「谁写稿，谁就对稿负责」：送审责任从角色 F 泛化到产出者）**：
> 319 个 `.py` 与 75 个 `>800` 两格不变；总行数 297,633 → **297,898**（本笔 +265：
> `agent_f/pending.py` +241（`manuscript_producer` 读台账 `producer` 字段、一次读全
> 台账、三族 `scan_registered`）、`agent_loop.py` +32（`_manuscript_pending` 按产出者
> 读、收工门的 families 从 `manuscriptopen.ROLE_FAMILIES` 派生）、
> `agent_f/core.py` +3、`researchpending.py` −11（等待时长改由 `agent_f.pending` 给，
> 删掉第二份取时口与扫描后的重算））。95 个 `>200` 行函数与 2 段重复 docstring 两格
> 不变（新落的 `manuscript_producer` 70 行；fn200 仍 95 顶格）。三格（75 / 95 / 2）
> 逐格未抬。
> **2026-11-17 FIX11（R1：`b-register@` 义务的写侧键与读侧查找对齐两个号段；R2：`vsigns.issue` 幂等那一档也走「签触发提交」）**：
> 318 个 `.py`、75 个 `>800` 两格不变；总行数 296,709 → **297,050**（本批 +244：
> `obligations.py` +174（`settle_registration` / `_manuscript_owner_row`，以及
> `registration_gap` 的号段对账）、`agent_b/ingest_manuscript.py` +44（消账写点）、
> `vsigns.py` +17（幂等那一档补「签触发提交」）、`agent_b/register_statement.py` +2、
> `manuscriptretire.py` +7（反查的 `sign_rows` 收窄）；另 +97 是上一批没追平的欠账，
> 本笔一并追平）。95 个 `>200` 行函数与 2 段重复 docstring 两格不变：新落的两个函数
> 85 / 34 行，`vsigns.issue`（197）与 `agent_b/ingest_manuscript.ingest_manuscript`（198）
> 仍在 200 行线内。三格（75 / 95 / 2）逐格未抬。
> **2026-11-17 SYSCT1（系统计数落签：新增 `sign_counting.py`；业主 2026-11-17「是系统计数落签」）**：
> 317 个 `.py` → **318**（+`sign_counting.py`，纯读的计数层）、总行数 295397 → **296341**；
> 75 个 `>800` 与 95 个 `>200` 行函数两格不变（`vsigns.issue` 283 → 196 行：新增的两道
> 前置搬成 `_existing_sign_update` / `_system_count_update`，写签尾搬成 `_sign_submission`；
> 三格 75 / 95 / 2 逐格未抬）。
> **2026-11-17 BUD1（预算见底之前先把收工必需物落盘；p292 → p293）**：
> 317 个 `.py`、75 个 `>800` 都不变；总行数 294826 → **295397**（本笔 src 增量 +171：
> `budget.py` +71（`PAPERWORK_FIRST_RULE` / `PAPERWORK_RESERVE_USD` 与
> `paperwork_first_reading`）、`closing.py` +47（`_acceptance_budget_reading` 与验收表
> 缺失那一档的拒信）、`specs/m.py` +13（M 的 policy 两条）、`agent_skills.py` +11
> （M 手册收工那条加一节）、`agent_prompts.py` +29（p293 版本账）；另 +400 是 SGN1
> （`a30844ef`，`obligations.py` +303 / `agent_v/core.py` +29 / `verifications.py` +68）
> 没追平的欠账，本笔一并追平）。§3 表 `agent_skills.py` 4711 → **4735**，
> 其余行按盘上逐格现算相等。三格（75 / 95 / 2）逐格未抬（fn200 仍 95 顶格；
> 本笔没有新增 `>200` 行函数）。
> **2026-11-17 CMP1（清压缩批次说明回涨的累积债；p291 → p292）**：
> 317 个 `.py`、75 个 `>800` 都不变；总行数 294791 → **294826**（本笔 src 增量 +35：
> `tools/fs_tools.py` +17（`RESERVED_PATH_HINT` 与那段"矩阵为什么搬走"的注释）、
> `agent_prompts.py` +14（p292 版本账）、`tools/search_tools.py` +4（summary 拆行）；
> **2026-11-17 FX3（甲：`lit.admit_all` 按批提交 + 乙：落地页下载也算一次尝试；p290 → p291）**：
> 317 个 `.py`、75 个 `>800` 都不变；总行数 294012 → **294791**（本笔 src 增量 +139：
> `litstage.py` +89（批次作用域 `submission_slots` / 批内全判闸 / 分段清表 / `is_settled`
> 按 `cleared_at` 判）、`tools/search_tools.py` +38（`lit.admit_all` 的 `slots` 参数与声明、
> 落地页回执分支）、`agent_prompts.py` +12（p291 版本账）；另 +640 是 AL2 之后那几笔
> （PTR1 等）没追平的欠账，本笔一并追平）。§3 表 `agent_skills.py` 4708 → **4711**
> （+3 是同一批欠账；本笔没动它），其余行按盘上逐格现算相等。三格（75 / 95 / 5）逐格
> 未抬（fn200 仍 95 顶格；本笔没有新增 `>200` 行函数）。
> **2026-11-17 PA4（提示词对齐扫尾：p288 → p289；业主 2026-11-04 逐字「就说拿到 V 签，
> 不需要知道 V 内部会连续三次审」）**：317 个 `.py`、75 个 `>800` 都不变；总行数
> 293662 → **293675**（+13：`agent_prompts.py` +12（p289 版本账写明 B / F 两格）、
> `verifications.py` +1（holding 那句 why / bit3 措辞多一行）；`specs/b.py` /
> `secretary.py` / `agent_skills.py` 只换字符串不增行）。§3 表不动（三个文件都不在那张表里）。
> 三格（75 / 95 / 2）逐格未抬（上限 75 / 95 / 5；本笔只换字符串与注释，没有新增
> `>200` 行函数）。
> **2026-11-17 AL2（#3 受控拒台账 / #4 保留表补全 / #5 下载回执；三笔）**：317 个 `.py`、
> 75 个 `>800` 都不变；总行数 293675 → **294012**（本路三笔的 src 增量：
> `refusals.py` 受控拒原文台账、`secretary.py` 的留痕壳、`tools/fs_tools.py` 保留表与摘要、
> `tools/search_tools.py` 的 `cand` 与回执写点、`agent_prompts.py` 的 p290 版本账；另含并行路
> 已提交的 `agent_loop.py` 等增量）。§3 表 `agent_loop.py` 14877 → **14909**；
> 三格（75 / 95 / 2）逐格未抬（上限 75 / 95 / 5）。
> **2026-11-17 PA3（提示词对齐收尾两处；不抬提示词版本 —— `cold_start_prompt` 不进十一格
> 摘要，`lit.stage_list` 的 note 是运行时返回）**：317 个 `.py`、75 个 `>800` 都不变；总行数
> 293622 → **293662**（+40：`verifications.py` 6364 → **6388**（+24：V 的真实入口补「送审门槛
> 按这一趟算」一节）、`litstage.py` 2911 → **2927**（+16：`lit.stage_list` 的 note 抽成
> `_stage_list_note`，并把 `metadata_only` 改回真口径「必须先试一次抽取」））。§3 表不动
> （两个文件都不在那张表里）。三格（75 / 95 / 2）逐格未抬（上限 75 / 95 / 5；本笔只加注释
> 与字符串行，没有新增 `>200` 行函数）。
> **2026-11-17 P288（PA2·四类提示词对齐：p287 → p288；业主 2026-11-17 逐字「先apply」）**：
> 317 个 `.py`、75 个 `>800` 都不变；总行数 **293622**（本笔 src 增量 +104：`agent_prompts.py`
> +21（p288 版本账）、`agent_skills.py` 4654 → **4708**（+54：A / V / F 三本手册与 M 指派表）、
> `specs/a.py` +3、`specs/d.py` +1、`specs/f.py` +11、`specs/m.py` +3、`specs/v.py` +11；
> 另 +60 是 p287 之后那几笔（`d52b50e0` 等）没追平的欠账，本笔一并追平）。§3 表
> `agent_skills.py` 4654 → **4708**（其余行按盘上逐格现算相等）。三格（75 / 95 / 2）逐格未抬
> （上限 75 / 95 / 5；本批只加注释与字符串行，没有新增 `>200` 行函数）。
> **2026-11-17 P287（抬版本 p287：`conductor.closing` 摘要第八格 `literature_pending` 进 M 的
> `tools_lines`；业主 2026-11-17 逐字「先apply」）**：317 个 `.py`、75 个 `>800` 都不变；总行数
> 293423 → **293458**（+35：本笔 `agent_prompts.py` 的 p287 版本账 +14；另 +21 是上一笔
> `0bca1f84` 的 schema 增量 —— Q1 的 `qualified` 档把 `schema.py` 4046 → 4067，那张表此前没
> 追平）。§3 表 `schema.py` 4046 → **4067**（其余行按盘上逐格现算相等）。三格
> （75 / 95 / 2）逐格未抬（上限 75 / 95 / 5；本笔只加注释行，没有新增 `>200` 行函数）。
> **2026-11-16 VX1（V 稿的锁与号源；`vreviews.py` +124 行，判据
> `tests/test_v_review_ids_are_not_reused.py`）**：当次盘上读数 **317 个 `.py` / 293423 行 /
> 75 个 `>800`**，三格 75 / 94 / 2 一格未抬。这一格读数含同日 AR1（`9846c8d9`）已提交的
> +126 字节 —— 本笔只认领 `vreviews.py` 的 +124（合计与现算逐字相等，判据
> `tests/test_reading_map_counts.py`）。
> **2026-11-16 VR1（`vreceipts` 退场：只退投递那一半，义务留下）**：V 回执的投递层
> （原 2040 行：outbox 意图 / 投递 / 补投 / 读口）整层删除；义务那一半（重送 `v-resubmit@` +
> 收录 `b-register@`）搬到 `src/agentflow/obligations.py`（1511 行，判词投递不在这里）。
> 当次盘上读数 **317 个 `.py` / 292406 行 / 75 个 `>800`**（文件数与 `>800` 都不变：
> 删一个 2040 行的、加一个 1511 行的，两个都在线上）；三格 75 / 94 / 2 一格未抬。
> "V 判有毛病 ⇒ 送审者收到"改由既有三条板项路保证（V 稿 notice / 收件人下一次起跑的
> `deliver_v_verdicts` / 重送工作项），判据 `tests/test_vreceipts_retired_delivery_still_wakes.py`。
> **2026-11-16 AQ1（A 的逐条自审做实：回读回执 + 可读性四档 + 报告「可得性」栏）**：新增
> `src/agentflow/litavail.py`（候选期旁路台账，零 schema；四档词表与机器侧档位判定，约 265 行）
> 与 `tests/test_lit_audit_is_per_item.py`；`litstage.py` / `litread.py` / `tools/text_tools.py` /
> `agent_b/run_once.py` 在同一批里补齐（回读闸、可读性闸、第四档 `extract_failed`、报告那一栏）。
> 当次盘上读数（含并行 lane 未提交的部分）：**317 个 `.py` / 292378 行 / 75 个 `>800`**。
> 三格（75 / 94 / 2）逐格未抬（上限 75 / 95 / 5）。
> **2026-11-16 FC1（FC-27 三份补丁 apply + `conductor.broadcast` 工具退场 + 声明基线追账）**：
> 314 个 `.py`、75 个 `>800` 都不变；总行数 290662 → **290668**（+6：`agent_prompts.py` 的
> p286 版本账 +35、`conductor.py` 的退场注释 +2、`agent_loop.py` +2、`specs/m.py` +1，与
> `tools/conductor_tools.py` 删掉广播工具体 -34 相抵）。§3 表 `agent_loop.py` 14617 → **14876**；
> 同表 `gates.py` 2944 → **2923**（`d30f5c49` 的收工门改写在本表里一直没追平，本批按盘上一起追）。
> 三格（75 / 93 / 2）逐格未抬（上限 75 / 95 / 5）。
> **2026-11-16 CL1 / 18A+22B（研究型/有门项目未跑收工门就 final 受控拒；收工门在 M 面上的判据回归）**：
> 314 个 `.py`、75 个 `>800` 都不变；总行数 290502 → **290662**（+160，全在 `agent_loop.py`：
> `_closing_gate_readings` 的逐次记录、`closing_gate_consulted` / `no_gate_declaration` /
> `closing_gate_requirement` 三格读数、final 闸那一段）。全仓最大 `agent_loop.py` 14714 → **14874**。
> 三格（75 / 93 / 2）逐格未抬（上限 75 / 95 / 5）。
> **2026-11-16 CL2 / 5（`summon_consumption` 加软判据 `unknown`）**：314 个 `.py`、75 个 `>800`
> 都不变；总行数（按本笔开工时的当前树）290405 → **290502**（+97，全在 `agent_loop.py`：
> 受控词表 `SUMMON_WEAK_EVIDENCE` + 判决那一段 + 三处读数；`closing.py` 的汇总格随它一起进，
> 但那两处已被并行提交 `0e6b0e4c` 带走、不在本笔的行数里）。全仓最大
> `agent_loop.py` 14617 → **14714**。三格（75 / 93 / 2）逐格未抬（上限 75 / 95 / 5）。
> **2026-11-16 CL2 / 12A（`conductor.void_items` 摘要里两处别家工具名写明施事）**：314 个 `.py`、75 个 `>800`
> 都不变；总行数 290469 → **290485**（+16，全在 `agent_prompts.py` 的 p285 版本账；
> `tools/conductor_tools.py` 一行换一行、净 0）。§3 表不动（这一批没动表里那几行）。
> 三格（75 / 94 / 2）逐格未抬（上限 75 / 95 / 5）。
> **2026-11-16 FC-27 D 的 policy 一处（`attack.abandon_plan` 降成动作名 `abandon_plan`）**：314 个 `.py`、
> 75 个 `>800` 都不变；总行数 290454 → **290469**（+15，全在 `agent_prompts.py` 的 p284 版本账；
> `specs/d.py` 一行换一行、净 0）。§3 表不动（这一批没动表里那几行）。三格（75 / 94 / 2）逐格未抬（上限 75 / 95 / 5）。
> **2026-11-16 FC-27 批 apply 之后（`c2cead2b` 落地引起的读数漂移）**：314 个 `.py`、75 个 `>800`
> 都不变；总行数 290412 → **290454**（+42：`agent_prompts.py` +37、`tools/table_tools.py` +5、
> `specs/h.py` +4、`tools/verify_tools.py` +3、`capabilities.py` -7；`specs/d.py` / `specs/f.py` /
> `specs/m.py` 净 0）。§3 表 `capabilities.py` 3375 → 3368。三格（75 / 94 / 2）逐格未抬（上限 75 / 95 / 5）。
> **2026-11-16 EC3（`mss:` 提交记号带族）**：314 个 `.py`、75 个 `>800` 都不变；总行数
> 289,987 → **290,412**（+425：`agent_f/submission.py` +259、`manuscriptsubmission.py` +93、
> `manuscriptclosing.py` +35、`agent_d/write_report.py` +37、`agent_skills.py` +1 —— 记号头改
> `mss:<族>-<号>`、老记号 `mss:<号>` 三态兼容读（载体路径 / 上下文唯一确定才用，跨族同号不猜）、
> E 收工幂等按 (族, 稿号)；判据 `tests/test_submission_tokens_are_family_and_id.py`）。
> 三格（75 / 94 / 2）逐格未抬（上限 75 / 95 / 5）。
> **2026-11-16 EC2（携带单 `mss:` 键带族）**：314 个 `.py`、75 个 `>800` 都不变；总行数
> 289,825 → **289,987**（+162，全在 `src/agentflow/depsection.py`：携带单的 `mss:` 键从单号
> 改成 `(族, 稿号)`、老键三态兼容读、键与载体族对不上就整节拒 + 两处纯函数拆出；判据
> `tests/test_carried_sheet_keys_are_family_and_id.py`）。三格（75 / 94 / 2）逐格未抬
> （上限 75 / 95 / 5）。
> **2026-11-16 TR3（概念 + 未签稿的拒信排到判档之前）**：314 个 `.py`、75 个 `>800` 都不变；总行数
> 289,811 → **289,825**（+14，全部在 `agent_b/register_statement.py`：那道确定性闸从概念口径块
> 搬到 NT2 判档之前）。三格（75 / 94 / 2）逐格未抬（上限 75 / 95 / 5）。
> **2026-11-14 TR 收口（第二份证明的稿归属 / 台账查口收口 / 登记表补登，本批记账）**：312 个 `.py`、
> 75 个 `>800` 都不变；总行数 285,034 → **285,055**（+21：`agent_b/register_statement.py` +16、
> `dispatchpolicy.py` +3、`verifications.py` +2；`secretary.py` 只改注释、行数不变）。三格（75 / 94 / 2）
> 逐格未抬（上限 75 / 95 / 5）。
> **2026-11-14 CLI（`--project` 落点 / auto 台账 / 越档旗标拒收，本批记账）**：312 个 `.py` 不变
> （本笔不加模块）；总行数 284,836 → **285,034**（+198，全在 `cli.py`：`--project` 在
> `_spec_of_start` 里四档共用一次解析、`START_FLAG_MODES` 越档旗标拒收表、`_has_ledger`
> 改读 `data/tasks.json`、`budget --status` 只读守卫、`interject --sid`）；`>800 行` 的 **75**
> 不变（`cli.py` 5,938 → 6,136，仍在阈值下）；三格（75 / 94 / 2）逐格未抬（上限 75 / 95 / 5）。
> **2026-11-13 W1（F 的命题形态闸挪到写盘之前，本批记账）**：304 个 `.py` 不变（本笔不加模块）；
> 本笔动 `agent_f/core.py`（+213）与 `agent_f/manuscript.py`（+55），合计 **+268** 行；同一时点
> 已在册的另两笔（W2 的 `agent_b/register_statement.py` +117、R5 的
> `agent_f/core.py`/`agent_f/create_plan.py`/`agent_loop.py` +117）⇒ 合 **278,177**（按 `HEAD` 现算复核）。
> 尚在途的字节（`agent_f/abandon_plan.py` / `planabandon.py` / `specs/f.py` / `tools/attack_tools.py`）
> 不计入本读数，由它们自己那一笔认领并重记这一句。三格（75 / 92 / 2）
> 一格未抬：`>800 行` 仍 **75**、`>200 行` def 仍 **92**、重复 docstring 段仍 **2**（判据
> `tests/test_f_form_gate_precedes_the_write.py` 与 `tools/repo_survey.py`）。
> **2026-11-13 p281（四方合批收口，本批记账）**：304 → **307 个 `.py`**（新增
> `propositionrewrite.py`（W2 的原位重写写口）/ `dispatchpolicy.py`（X1 的派活判据）/
> `planabandon.py` 与 `agent_f/abandon_plan.py`（X1 的 plan 级放弃口）——W1 那一笔记的
> 「尚在途」字节与本批的其余模块自此全部入账）；总行数 278,177 → **279,504**。
> `>800 行` 仍 **75**、`>200 行` def 仍 **92**、重复 docstring 段仍 **2** —— 三格一格未抬；
> 全仓最大 `secretary.py` 15,124、`agent_loop.py` 14,585。
> **2026-11-13 p280（提示词批路 · 设计对齐最后一项，本批记账）**：304 个 `.py` 不变；
> 总行数 277,127 → **277,168**（净 +41：`agent_prompts.py` +32 的 p280 版本账、
> `agent_skills.py` +5 的教法文本、`specs/{b,b_sign_policy,e,f,l,m}.py` 合计 +4 同段改写）；
> `>800 行` 的 **75** 与全仓最大 `secretary.py` 14,839 都不变；三格（75 / 92 / 2）一格未抬。
> **2026-11-12 p279（G 的 revise 轮次教法，本批记账）**：304 个 `.py` 不变（没有新模块），
> 总行数 283,476 → **283,491**（+15，全在 `agent_prompts.py` 的 p279 版本说明一段；
> `specs/g.py` 是同一行内替换、行数不变）；`>800 行` 的 **75** 与全仓最大
> `agent_loop.py` 14,566 都不变。三格读数见上；本笔只认领这三格，不认领并行 lane 的字节。
>
> **2026-11-12 全库清扫（在途，本批只认领三格）**：`.py` 文件数 304 不变（清扫不改模块集合）；
> 总行数 283,491 → **281,811**（−1,680，全部是八条清扫 lane 删掉的过期注释与双倍行距空行，
> 代码与字符串常量零改动，每个文件都用「剥掉 docstring 后 AST 逐字相同」验过）；
> `>800 行` 仍 **75**、全仓最大 `secretary.py` **14,844**、`agent_loop.py`，19,472 行。
>
> **2026-11-12 全库清扫收口（364/364 已清理、103/364 已优化）**：`.py` 文件数 304 不变；
> 总行 **282,619**（较清扫前 283,491 少 872 行，其中清扫净删注释 ~2,300 行、优化新增的私有 helper
> 与等价说明又把一部分补回来）；`>800 行` **75**、最大文件换成 `secretary.py` 14,786。
> 三格基线（75 / 95 / 5）一格未抬；`>200 行函数` 仍 95、重复 docstring 段 2。
> **2026-11-11 甲/乙（轮次账跟着复审 / 同处旧判被覆盖，本批记账）**：304 个 `.py` 不变
> （没有新模块），总行数 283,277 → **283,476**（净 +199，全在既有文件里：
> `tools/review_tools.py` 甲+乙的轮次推进与覆盖规则、读数与注释；`schema.py` 的
> `superseded` 状态值与 `superseded_by` 指针（ReviewFinding，FC-27 已按业主放行登记）；
> `agent_g/revise.py` 的"改稿不再推进轮次"；`verify.py` 的 `accepted_with_open_error`
> 认 `superseded` 为已处置；`agent_skills.py` 的 G 手册那半句；`agent_h/core.py`
> 自检的变化点清单多 `review_rounds` 一格）；`>800 行` 的 **75** 与全仓最大
> `agent_loop.py` 14,566 都不变。三格读数见上；本笔只认领这三格，不认领并行 lane 的字节。
> **2026-11-11 乙（按签拦收工，本批记账）**：304 个 `.py` 不变（没有新模块），
> 总行数 283,051 → **283,277**（+226，全在 `agent_loop.py`：收工门从「送审后必须起
> `wait_for=V` 的计时器」改成业主追裁的「计划号/稿没有现行的 V 签、也没有被明确放弃
> 才拦」—— 三个角色的读法拆到类外四个 helper，方法本身只留三态与拒信）；
> `>800 行` 的 **75** 不变；全仓最大 `agent_loop.py` 14,340 → **14,566**。
> **2026-11-11 真机三裁定（甲 + 丙，本批记账）**：303 → **304** 个 `.py`（+1：
> `specs/b_sign_policy.py` 44 行 —— B 的「送审与交稿」两段从 `specs/b.py` 整段搬出，
> 因为 `specs/b.py` 在 HEAD 上正好 800 行、再写就顶过软基线）；总行数 282,537 → **283,051**
> （+514：`agent_loop.py` +102 的送审等签收工门、`tools/review_tools.py` +93 的
> `_open_findings_gate` 与读数、`manuscriptsubmission.py` +137 的签触发提交、
> `vsigns.py` +23 的 `issue(store=...)` 接线、三份 specs 的题面与其余接线）；
> `>800 行` 的 **75** 不变（`specs/b.py` 搬完回到 789，没有新文件越过 800）、
> 全仓最大 `agent_loop.py` 14,238 → **14,340**。
> **2026-11-11 甲/乙/丙 + webui 真回归四批（本批记账）**：303 个 `.py` 不变（没有新
> 模块），总行数 282,534 → **282,537**（+3，全在注释里：`capabilities.py` +2 的
> `two_layer_reconciliation` 沿革、`specs/g.py` +1 的判据出处；`ui/` 与入库的
> `web/static/` 不是 `.py`、不进这三格）；`>800 行` 的 **75** 与 `agent_loop.py`
> 14,238 都不变。
> **2026-11-11 B 收录的第二条入口也分配路径号（本批记账）**：文件数 303 不变（没有新
> 模块），总行数 282,310 → **282,534**（+224，全在本批改的两个既有文件里：
> `agent_b/register_statement.py` +213、`secretary.py` +11 —— ② 逐份 inline 登记也调
> `manuscriptpaths.assign_path_group`、三条读数同号、单段扫描认这个号）。`>800 行` 的
> **75** 不变（两个文件本来就过线）、全仓最大仍是 `agent_loop.py` 14,238。
> **2026-11-11 P1 七件一致化 + G/H 边集（本批记账）**：301 个 `.py` 不变（没有新模块），
> 总行数 281,304 → **282,221**（+917：B 的 `open_polish_copy` 动作声明与 `-pN` 退役、
> D→B 指针支的路径号、`manuscripts.submission_reading` 工具、F/V/D 题面那条禁令、
> 以及并行 lane 的 G/H/C 题面与 D 的向上汇报）；`>800 行` 的 75 不变；
> 全仓最大仍是 `agent_loop.py` 14,238。
> **2026-11-11 四块（体量拆回 / 工具登记 / 多证明判据 / webui 生成物）（本批记账）**：
> 301 → **303** 个 `.py`（+2：`agent_b/proof_receipt.py` 47 行、`agent_g/revise_gates.py`
> 80 行，都是甲从既有大函数里整段搬出来的新模块）；总行数按现盘重算 = **282,310**
> （相对上面那一格 282,221 的差值 = +89；本批自己的字节 = +74：甲两个新模块 127 行、
> 两个原函数净 -63 行，丁 `webui/readers.py` +8 —— 另外 15 行是这一批开工前盘上就已经
> 存在的差值）。`>800 行` 的 **75** 不变、全仓最大仍是 `agent_loop.py` 14,238。
> **2026-11-11 手稿产出侧 / 呈递侧退役 `proof_no`（本批记账）**：本批只改既有文件的字节
> （F 的稿头不再写 `- 证明号：`、登记条目不再写 `proof_no` / 版本段不再写 `p<N>@`、D 的
> 携带行与 `mss:` 记号不再带这一格；读侧对老盘两种格式照旧），没有新模块。三格按现盘
> 重算 279,785 → **281,183**：文件数 294 → 298（+4 个新模块）、`>800 行` 的 75 → 76
> （新增的 `manuscriptsubmission.py` 越过 800）—— 这两格增量来自并行 lane 的新模块，
> 本笔只认领三格读数、不认领它们的字节。
> **2026-11-11 三块（V 父编码 / E 收工自动提交 / B 收录置提交与多证明路径）**：按职责拆成
> `manuscriptsubmission.py`（统一读口 + B 收录记号）、`manuscriptclosing.py`（E 收工自动提交）、
> `manuscriptproducers.py`（路径族 ⇒ 产出方 + V 的父名单）、`manuscriptpaths.py`（多证明路径号）；
> `agent_b/autosubmit.py` / `agent_e/autosubmit.py` 只是薄转发，不各自实现一遍。
> **2026-11-11 甲/乙 两笔并入后按现盘重算（本批记账）**：279,436 → **279,531**（净 +95：
> 甲 `tools/fs_tools.py` +93 —— B 的窄豁免与那段理由注释；乙 `agent_f/delivery.py` +2 ——
> 未签稿扫描的前缀改从 `manuscriptfamily` 派生）。文件数 291、`>800 行` 的 77、
> 全仓最大 `secretary.py` 14,206 / `agent_loop.py` 14,189 都不变。
> **2026-11-11 拿签之后冻结 / 优化副本 / 每族一条稿号（本批记账）**：本批四块各一处落点 ——
> `manuscriptfreeze.py`（新，171 行：拿签之后"这一份只读"的唯一判据，数据只从 V 的颁发表读）
> 与 `agent_b/open_polish_copy.py`（新，297 行：B 的优化副本 = 取已拿签的稿 → 复制成 B 号 →
> 清签）；`manuscriptids.py` 泛化成"每族一条计数器"（F/B/E 证明/E 数值）；
> `vsigns.py` 的拿签稿表（`signed_table` / `signed_manuscripts`，复用颁发表、不新建账）；
> `tools/fs_tools.py` 四个写口共用一道冻结闸。文件数 290 → **291**（两个新模块）、
> `>800 行` 的 77 不变；全仓最大 `secretary.py` 14,206、`agent_loop.py` 14,189 都不变。
> **2026-11-11 V 签侧退役 `proof_no`（本批记账）**：本批只动 V 签侧的四个写侧文件
> （`vsigns.py` / `verifications.py` / V 回执的投递层（已退场） / `agent_v/core.py`）与一份新判据
> （`tests/test_v_sign_no_proof_no.py`，a–d 四格）。文件数 291 → **294**、行数
> 279,608 → **279,785**、`>800 行` 的 77 → **75**（按现盘重算；含并行 lane 的未提交文件）；
> 全仓最大 `secretary.py` 14,206 / `agent_loop.py` 14,189 都不变。
> **2026-11-11 补第 ④ 条证据（收录之后按行上 `manuscript_id` 找回那份已签的稿）**：279,531 → **279,608**
> （净 +77：`agent_b/open_polish_copy.py` 297 → 374 —— 第 ④ 条证据、`_statement_manuscript_id`
> 与两段解释；判据补在同一份 `tests/test_b_open_polish_copy.py`）。文件数 291、`>800 行` 的 77、
> 全仓最大 `secretary.py` 14,206 / `agent_loop.py` 14,189 都不变。
> **2026-11-11 拆模块后按现盘重算（本批记账）**：276,432 → **276,662**（净 +230：另一条 lane
> 两笔并入 +188 —— d3ba5285「V 的在册闸认稿号」+152 与 07d263bb「被引稿也认稿号」+36；
> 本批 +42 —— `agent_v/core.py` 把 `manuscript_identity` 移进 `verify_proof` 的初值
> （`fail_closed_manuscript_identity`）＋ `tools/verify_tools.py` 的 `returns=` 补这一格）。
> 文件数 289、`>800 行` 的 75、全仓最大 `secretary.py` 14,206 / `agent_loop.py` 14,189 都不变。
> **2026-11-11 p283（先签后收录：认领之后升 kind）**：276,662 → **276,749**（净 +87：
> `verifications._gap_from_pending` 把「已认领给本命题、载体稿号与行上一致」的 pending 签
> 读成 `pending=False / claimed=True`（未认领的仍是 pending）；`agent_b/register_statement.py`
> 在认领回写之后补一次 kind 重评（`_attach_proofs` → `allow_pending=False` 照样认它）；
> `evidencebits` 两条 docstring 跟着改口径。判据是新文件
> `tests/test_the_first_sign_before_registration_still_lifts_the_kind.py`）。
> 文件数 289、`>800 行` 的 75、全仓最大 `secretary.py` 14,206 / `agent_loop.py` 14,189 都不变。
> **2026-11-11 p284（认领只解除来路，不解除票数）**：276,749 → **276,877**（净 +128：
> `verifications._pending_claim_streak` 数一叠 pending 台账的尾部连续票数与"最新一票的
> sha 是不是本条正文"（计数仍复用 `_hold_run_lengths`），`pending_sign` 交回那一叠的
> 全部行（`passes`），`_gap_from_pending` 于是要求认领之后仍满 `SIGN_STREAK_NEED` 票、
> 同一份正文才 `ok=True`（一票 / 两票 / 票数够但 sha 不一 ⇒ `holding`）；
> `evidencebits.kind_following_grade` 把"还差门槛"与"一次都没签"分开说）。
> 文件数 289、`>800 行` 的 75、全仓最大 `secretary.py` 14,206 / `agent_loop.py` 14,189 都不变。
> **2026-11-11 F 的读数面列出已签概念（本批记账）**：276,877 → **276,950**（净 +73：
> `agent_f/manuscript.py` 把已签（`reviewed=true`）概念逐条列进 4.1 的可读面并说清
> "概念可读不可引（可引门只放命题）"，未签的仍只报条数；`agent_f/core.py` 的 4.1 段
> 跟着把"下面列出来的都是够格的"改成"命题都够格、概念可读不可引"）。
> 文件数 289、`>800 行` 的 75、全仓最大 `secretary.py` 14,206 / `agent_loop.py` 14,189 都不变。
> **2026-11-11 F 可以把写好的证明交进来（本批记账）**：276,950 → **277,425**（净 +475：
> `attackround.py` 新增 `HANDED_PRODUCT_SCHEMA` 与 `clean_proof_steps` / `clean_new_subgoals`
> 两份共用判据（`parse_round` 也改读它们）、`agent_f/core.py` 新增 `parse_handed_product` /
> `_handed_product_round` / `_foreign_cite_hits`、`agent_f/step.py` 的 `step(product=…)` 分支、
> `tools/attack_tools.py` 的 `attack.step(product=…)` 参数面与装配、`specs/f.py` 的动作表
> 与一条教法、`agent_prompts.py` 的 p275 版本账；新判据
> `tests/test_f_can_hand_in_its_own_proof.py` 不在 `src/` 里 ⇒ 不进这三格）。
> 文件数 289、`>800 行` 的 75（`attackround.py` 789）、全仓最大 `secretary.py` 14,206 /
> `agent_loop.py` 14,189 都不变。
> **2026-11-10 F 侧撤"按命题号写证明"（p274，本批）**：276,029 → **276,185**（净 +156：
> `specs/f.py` 的送审参数表删掉"在册后给号"那一格并改写四处按号教法、`agent_f/manuscript.py`
> 两个"兼容形参" `statement_id` 删掉、`agent_f/core.py` 的登记面改成交稿号 ＋ 正文、
> `agent_f/vsign.py` 的送审提示只点稿路径、`agent_skills.py` 的 F 手册按新口径重写；
> 另一条 lane 与判据文件的行数按现值并入）。文件数 286 不变、`>800 行` 的 78 不变；
> 全仓最大 `secretary.py` 14,206、`agent_loop.py` 14,189 不变。
> **2026-11-10 F 的空稿号补号（p275，本批）**：276,185 → **276,281**（净 +96：
> `agent_f/core.py` 的 `_hand_proof` 在空稿号时按「调用方给的 / 沿用子目标的 /
> 向 F 自己的号源新取」补号并回传 `manuscript_id_source`，于是 F 的新写路径不再
> 落在 `f-proof-plan-*` 那一支；`agent_f/step.py` 把这一格带进返回值）；
> 文件数 286 不变、`>800 行` 的 78 不变；全仓最大 `secretary.py` 14,206、
> `agent_loop.py` 14,189 不变。
> **2026-11-10 C 的关系推断：局部树的按需展开（p273，A + B 批）**：274,431 → **276,029**
> （本批新增 `ledgerindex.py`（只读索引 + 局部树，约 900 行）与 `tools/ledger_tools.py`
> （`ledger.resolve` / `ledger.expand` 两件），`specs/c.py` 的关系推断教法由"手算多跳"
> 改成"选根 → 按层展开 → 对 frontier 拼接"，`agent_prompts.py` 记 p273 的版本账；
> 其余增量是另一条 lane 在 p272 之后的改动按现值并入）。文件数 283 → **286**、
> `>800 行` 的 75 → **78**；全仓最大 `secretary.py` 14,206、`agent_loop.py` 14,189 不变。
> **2026-11-10 立项用计划号、入账才建命题行（p271）**：274,299 → **274,431**（净 +132：
> `specs/m.py` +33（policy 三句教法：立项不建在命题台账上 / 决定即立项 / 成果是收录的产物）、
> `agent_skills.py` +70（M 手册那一条的镜像，含计划稿三种落点那张表）、
> `agent_prompts.py` +29 的版本账；三处教法都只进题面 / 手册，入口闸、B 的收录闸与
> closing 的判定一个字没改）。文件数 283、`>800 行` 的 75 都不变；
> 全仓最大 `secretary.py` 14,205、`agent_loop.py` 14,189 不变（新判据
> `tests/test_registration_is_the_hard_sequence.py` 不在 `src/` 里 ⇒ 不进这三格）。
> **2026-11-10 体量：不抬基线，改搬（撤回 p268 那一抬）**：`specs/b.py` 824 → 773 行 ——
> policy 里「收录与识稿」九条逐字搬进同包的 `specs/b_ingest_policy.py`（新文件 78 行，同样登记在
> `.noai-paths`），`specs/b.py` 在原位置用 `*INGEST_POLICY` 摊回，渲染出来的提示词一个字没变。
> 文件数 +1（282 → 283）、`>800 行` 的 76 → 75（回到原值）；总行数见上面那句当次读数。
> **2026-11-10 递审只递框架手稿（p270）**：274,251 → **274,299**（净 +48：`specs/f.py` +4、
> `specs/v.py` +6、`specs/d.py` +3、`agent_skills.py` +18、`agent_prompts.py` +17 的版本账；
> 三处教法都只进题面 / 手册，入口闸一个字没改）。文件数 283、`>800 行` 的 75 都不变；
> 全仓最大 `secretary.py` 14,205、`agent_loop.py` 14,189 不变。
> **2026-11-10 自产概念在 B 的动作面有入口（p268）**：273,939 → **274,029**（净 +90：
> `agent_b/register_statement.py` +48（`self_authored` 参数与概念 origin 三档处置）、
> `specs/b.py` +24（参数面一格 + policy 一条教法；800 → 824 ⇒ **首次越过 800 行**）、
> `agent_prompts.py` +18（p268 版本那一段说明）。文件数 282 不变、`>800 行` 的 75 → **76**
> （多出来的就是 `specs/b.py`）；`agent_loop.py` 14,189 与全仓最大 `secretary.py` 14,205 都不变）。
> **2026-11-10 概念良定义证明有落点（业主裁定 甲）**：273,454 → **273,913**（净 +459：
> `conceptrows.py` 的良定义证明三态读数与构造口、`secretary.py` 的签判据与五元位委托、
> `agent_b/register_statement.py` 的 concept 证据重算与未签闸、`verify.py` 的审计改口径、
> `verifications.py` 的概念读侧分档（有签 ⇒ 良定义证明、无签 ⇒ 照旧点名）；
> 新判据 `tests/test_concept_well_definedness_has_a_landing.py` 不在 `src/` 里 ⇒ 不进文件数）。
> 文件数 282、`>800 行` 的 75 都不变（`specs/b.py` 净 +11 但停在 800 行整，未越过）。
> 全仓最大改为 `secretary.py` 14,190（本批 +61 行量级；`agent_loop.py` 14,189 紧随其后）。
> **2026-11-10 概念批体量收口（不抬基线，改拆 + 去重）**：273,913 → **273,939**（净 +26：
> `agent_b/register_statement.py::_ingest_apply_evidence` 211 → 157（概念分支搬到
> `_concept_evidence_replay`）、`secretary.py::write_concept_row` 211 → 171（新建 / 过渡同步的行
> 数据搬到 `_concept_row_payload`）；`conceptrows.py::concept_bits` 与 `secretary.py::_concept_bits`
> 那段逐字重复的 docstring 收成一处在 `conceptrows`、秘书那处改成引用 ⇒
> `dup_docstring_segments` 6 → 5、`src_functions_gt200_lines` 97 → 95、`>800 行` 仍 75；
> 全仓最大 `secretary.py` 14,190 → 14,205）。
> **2026-11-10 被引面读数（现盘读数并计同期 concept / 手稿切节两条 lane）**：273,014 → **273,454**（`statementledger.py` 加反向读数 `cited_by`：给定一条命题 ⇒
> `dependencies` 里 `source_stmt_id == 它` 的那些 `used_by`（逐条带 `kind` / `label` / `status` /
> `created_at`，另有 `by_status`）；`rows_of` 加 `table=` 让 `statements` / `dependencies` 走同一份
> try/except —— 被引面不自己再扫一遍依赖账。写侧一个字没改（B 登记先拿号、再按那个号写 `used_by`，
> 判据 `tests/test_the_cited_face_is_read_from_the_dependency_ledger.py`）。文件数 282、
> `>800 行` 的 75、`agent_loop.py` 14,189 都不变。
> **2026-11-10 体量：不抬基线，改拆函数**：272,930 → **273,014**（净 +84：`agent_b/register_statement.py`
> 把三条越过 200 行的函数各按内部自然分段拆开 —— `_ingest_apply` 239 → 160（numeric_evidence /
> dependencies 两格各搬成一个方法）、`_ingest_apply_evidence` 229 → 158（按现行事实重建证据面 /
> 按现行证据面双向落回 kind 各搬成一个方法）、`_attach_proofs._transition` 209 → 164（挂新证明清单 /
> 刷新已有 kind 留痕各搬成一个方法）；六个新函数 30–64 行，行为逐字不变。文件数 282、
> `>800 行` 的 75、`agent_loop.py` 14,189 都不变；`src_functions_gt200_lines` 仍 95。
> **2026-11-10 T1 kind 升档凭据收口**：272,859 → **272,930**（净 +71：`evidencebits.kind_following_grade`
> 加 `allow_pending`（B 的登记 / 收录路传 False：升档只认这一条命题自己的台账那一签；
> "命题还没在册时审的那一签"只够过准入闸）；`verifications.proof_review_gap` 多一格
> `pending` 的来路读数；`verifications.sign_statement` 把签发侧文件挪到判 kind 之前
> （签名那一笔的 `_kind_upgrade.basis` 才能点名 witness，与 B 那一支同一句）；
> 配套新判据 `test_d37_kind_follows_grade::test_criterion6_a_pending_sign_alone_does_not_lift_a_new_row`。
> 文件数 282、`>800 行` 的 75、`agent_loop.py` 14,189 都不变）。
> **2026-11-10 T1 拆包补课**：272,414 → **272,442**（净 +28：T1 把 `land_manuscript` /
> `ingest_manuscript` 两个动作写进了 `agent_b/register_statement.py`，违反 M6/M7 的
> 「一个动作一个文件」—— 本批把两个动作各自搬回 `agent_b/land_manuscript.py`（102 行）与
> `agent_b/ingest_manuscript.py`（213 行），`agent_b/_support.py` 收两个路径 helper（243 → 273 行），
> `agent_b/register_statement.py` 7,200 → 6,879 行；`capabilities.py` 的对账读数跟着 T1 改成 66 = 25 + 41 + 0）。
> 文件数 282（+2）、`>800 行` 的 75、`agent_loop.py` 14,189 都不变）。
> **2026-11-10 T1 收录证据补口**：272,442 → **272,859**（净 +417：`agent_b/register_statement.py`
> 把 D-37 的 `kind` 升档收进 `_attach_proofs`（判据仍是 `evidencebits.kind_following_grade`），
> 并让 `mode=apply` 写完正文之后走 `_ingest_apply_evidence` 与登记路同一份证据重算；
> 追加裁量 ①②③：重放双向重算、`_kind_upgrade` 统一措辞、kind 格 receipt。文件数 282、
> `>800 行` 的 75、`agent_loop.py` 14,189 都不变）。
> **2026-11-10 T1 收口再改一次**：271,341 → **272,414**（净 +1,073：`agent_b/register_statement.py`
> 新增 `land_manuscript` 的显式落稿参数与 `ingest_manuscript`（位置 + 格 + 逐格回执 + I1/I2）、
> `secretary.py` 新增提取口 `extract_manuscript`、`manuscriptintake.py` 新增 `INGEST_MODES`、
> `capabilities.py` 登记两个 `own.*` 动作；`specs/b.py` 净 +141 但仍在线下（789 行）。
> 文件数 280、`>800 行` 的 75、`agent_loop.py` 14,189 都不变）。
> **2026-11-10 D268 批 2 再改一次**：271,400 → **271,341**（净 -59：`bits_after_sign` /
> `sign_filing_reading` / `sign_reading` 改为只认可复算凭据，B 的两条旁路与秘书/收工/F
> 四个读点改读 `sign_reading`，网页新增 `recomputable_signs`；删掉 `closing` 的两个
> 块读数 helper。文件数 280、`>800 行` 的 75、`agent_loop.py` 14,189 都不变）。
> **2026-11-10 D268 批 1 再改一次**：269,889 → **270,572**（本批净 +683，且是纯新增：
> `vsigns.py` 只在文件末尾追加了签的唯一读口 `sign_reading` / `credential_reading` /
> `_recomputable`（只读、本批不接线），既有函数一个字节都没动；另加配套只读 CLI
> `scripts/sign_audit.py` 与 `tests/test_sign_reading.py`（都不在 `src/` 里，不影响文件数）。
> 文件数 280、`>800 行` 的 75、`agent_loop.py` 14,139 都不变）。
> **2026-11-10 D5 收口（`c2472c1a`）再改一次**：271,339 → **271,400**（`tools/fs_tools.py` 的
> A/B 写手稿形名字受控拒（notes/ 与 -v2 不再绕过唯一写口）+ 配套判据；文件数 280 与
> `>800 行` 的 75 都不变，`agent_loop.py` 14,189 不变）。
> **2026-11-10 D3 批 2 再改一次（与同期的 D1 收口两笔合并计入）**：270,572 → **271,339**
> （D3 批 2 净 +594：写侧分类三格 + 后果分叉的 `terminal="report"` / 类别读侧 +
> `report_fix_list` + 回执与义务；同期 D1 两笔净 +173。文件数 280 与 `>800 行` 的 75 都不变，
> `agent_loop.py` 14,139 → **14,189**）。
> **2026-11-10 D3 批 1 再改一次**：269,521 → **269,828**（本批净 +300：`verifications.py` 新增
> 只读的 `fault_kind_of` / `is_a_vote` / `vote_reading` 与 `FAULT_KINDS` / `FAULT_KIND_VALUES` /
> `FAULT_KIND_SOURCES`，另加配套只读 CLI `scripts/verify_audit.py`（不在 `src/` 里，不影响文件数）；
> 图上旧读数与 HEAD 之间另有 7 行是批前已落盘的漂移；文件数 280 与 `>800 行` 的 75 都不变，
> `agent_loop.py` 14,139 不变）。
> **2026-11-10 D3 批 1 收口再改一次**：269,828 → **269,889**（report_gap 从 kind 挪到 cause、
> `fault_kind` 按"键在不在"区分新老行；净 +61，文件数 280 与 `>800 行` 的 75 都不变，
> `agent_loop.py` 14,139 不变）。
> **2026-11-09 拆模块（D10 的 refvocab）再改一次**：269,322 → **269,377**（文件数 278 → **279**，
> `>800 行` 77 → **76**：`refvocab.py` 839 行拆成 `refvocab.py` 680 + `refspecs.py` 214 ——
> 词表/号形那一半整段搬走，解析与存在性留在原名下、按名字回引；`tools/repo_survey.py`
> 的软判据（`tests/test_repo_survey_does_not_get_worse.py`）量的是"不许多"，处置是拆、
> 不是抬基线。`agent_loop.py` 14,139 行不变）。
> **2026-11-09 拆模块（D12 的板项投影）再改一次**：269,377 → **269,417**（文件数 279 → **280**，
> `>800 行` 76 → **75**：`statusreport.py` 808 行拆出 `boardrows.py`（板项行的状态投影
> `tasks_row_reading` 与它的三个常量）—— 同一笔处置、同一条软判据；`statusreport.tasks_row_reading`
> 仍可用（按名字回引），`agent_loop.py` 行数不变）。
> **2026-11-09 拆函数（未在册穷举那一支）再改一次**：269,417 → **269,460**（文件数 280 与
> `>800 行` 75 都不变：`agent_v/core.py::_review_unregistered_exhaustion` 206 行拆成
> 编排层 + `_read_unregistered_exhaustion_ctx`（107）+ `_finish_unregistered_exhaustion`（80），
> 三段都 ≤200 —— 同一条软判据的函数那一格；行为逐字不变，读数见当时那支 scratch 探针（已随 scratch 清理））。
> 2026-11-09 再改一次：266,332 → **266,484**（两把尺统一：`textutil.py` 抽出唯一的关键词
> 命中判据、`tools/table_tools.py` 的 statements 搜索分支改调它（+128）；同日的声明面收口
> （`table.search` 的 summary 与 `query` / `fields` 说明改真口径、`PROMPT_VERSION` 抬到 p263）
> 再 +24 行；文件数 275 与 `>800 行` 的 75 都不变，`agent_loop.py` 行数也不变）。
> **2026-11-09 D11 收口再改一次**：268,334 → **268,340**（D11 ①②③ 的运行期文案、
> 进度标记与两处撤销注释改写；另把 12-K 的原文逐字照登并标时点；净增 6 行，全在
> `agent_loop.py` ⇒ 14,133 → **14,139**；文件数 277 与 `>800 行` 的 76 都不变）。
> **2026-11-09 T2 收口再改一次**：269,235 → **269,322**（净 +87：`manuscriptfamily.py` +5
> —— `classify` 改名 `classify_manuscript`，短名让路给 `projects.classify`；两把 sha 尺
> 拆开命名 —— `proofregistry.py` +21、`verifications.py` +21（签的对拍尺 vs 原样
> `text_sha`），`vsigns.py` +14、`evidencebits.py` +14 是惰性转发，`agent_v/core.py` +1
> 是三处 `given != body` 改用原样尺，其余 11 个模块各 +1 的 import；`manuscriptintake.py`
> / V 回执的投递层（已退场）净 0；文件数 278 与 `>800 行` 的 77 都不变，`agent_loop.py` 14,139 不变）。
> 新人打开任何一个文件都是一本小册子，
> 于是"从哪读起"本身成了一道门槛 —— 这份图就是为了把这道门槛拆掉。
> （本行原先写"188 个 `.py`、98,217 行、37 个文件超过 800 行"（观测 2026-10-06），
> 再原先写"77 个文件、77,391 行、38 个文件超过 800 行"，都过期了 ——
> 批 R27 按现算改正并把复跑命令写进这一行；**批 R46 又改了一次行数**：
> 123,924 → **123,931**（动的是 `agent_prompts.py` 的 `p95` 变更，净 +7 行 ——
> 这个数当时由一支不在 `tests/` 里的 scratch 探针的 ③ 抓住（那支探针已清理，现由 `tests/test_reading_map_counts.py` 现算钉住；见 `draft/108` §三 的常驻探针那一段）；
> **批 R47 再改一次**：123,931 → **123,991**（`llmseam.py` 补 `framework_handoff` /
> `framework_interrupt` 两个广告面与 `framework_final.blocked` 的透传，净 +60 行）；
> **批 R48 再改一次**：123,991 → **124,026**（`llmseam.py` 补派活那一栏的
> `DISPATCH_NOTIFY_JSON_SCHEMA` 并挂到 `framework_summon` / `framework_summon_many`，
> 净 +35 行）；**批 R52 再改一次**：124,026 → **124,044**（工具层改
> `doc.paper_render` 的摘要 + `agent_prompts.py` 的纸包两处，净 +18 行）；
> **批 R54 再改一次**：124,044 → **124,068**（CS-10 ② 的产出即登记 + 四处 `specs/` 的文本，
> 净 +24 行）；**批 R56 再改一次**：124,068 → **124,112**（纸包第六节的删减 + G/H 版的
> 第八节整块替换，净 +44 行）；**2026-10-13 再改一次**：125,256 → **124,829**
> （`paper_package` 整条退场：删 `renderanchor` / `paperbuild` / `agent_g/paper_package`
> 三个模块、加 `papercompile.py`，净 −427 行；三格里的文件数 213 → **211**，`>800 行` 仍是 44。
> **2026-10-13 R72 收尾再改一次**：124,829 → **124,841**（净 +12 行：改掉三条被全量套件抓出来的
> 陈旧读数 —— `capabilities.py` 里被 `test_r4_roles_surface` 逐字比对的那句对账读数、
> `tools/doc_tools.py` 的成功支从 `ok(body)` 改成字面量键表；文件数 211 与 `>800 行` 的 44 都不变。
> **2026-10-21 再改一次**：124,841 → **145,384**（文件数 211 → **218**，`>800 行` 44 → **50**；
> `agent_loop.py` 6,511 → **7,615** 行，新增 `litstage.py` / `promptstability.py` 等模块）。
> **2026-10-23 再改一次**：145,384 → **165,088**（文件数 218 → **241**，`>800 行` 50 → **58**；
> `agent_loop.py` 7,615 → **8,521** 行，新增 `agent_l/` 与 Lean 线那五个模块
> （`leanscope.py` / `leantoolchain.py` / `proofreport.py` / `quoteevidence.py` / `statementbody.py`）
> 与缓存那一排（`cachectl.py` / `tools/cache_tools.py` / `webui/cacheface.py`））。
> **2026-10-26 再改一次**：165,088 → **209,413**（文件数 241 → **255**，`>800 行` 58 → **69**；
> `agent_loop.py` 8,535 → **12,063** 行；同批新增的 `clock.py` / `agenttrace.py` /
> `depsection.py` / `errorstats.py` / `propositionkey.py` / `readouts.py` /
> `statementfission.py` / `stepdispatch.py` 与 `tools/clock_tools.py` 已在下面的分层表里各有一行）。
> **2026-11-03 再改一次**：209,413 → **223,941**（文件数 255 → **257**，`>800 行` 69 → **70**；
> `agent_loop.py` 12,063 → **12,760** 行）。同批把"谁抓这三个数"从一支不在 `tests/` 里的 scratch 探针
> 的 ③（**不在 `tests/` 里、CI 不跑**）搬成判据 `tests/test_reading_map_counts.py`：那三个数
> 上一次更新是 2026-10-26，之后漂了 8 天而没有任何东西会红 —— 探针抓得到、但没人跑它。
> 复算命令就是上面那一条）。
> **2026-11-03 第二批再改一次**：223,941 → **225,440**（文件数 257 与 `>800 行` 70 都不变；
> `agent_loop.py` 12,760 → **12,826** 行、`cli.py` 5,329 → **5,493** 行 —— 这一批加的是判据与源码，
> 没有新模块，所以只有行数漂）。
> **2026-11-01 再改一次**：225,440 → **227,823**（文件数 257 → **258**，`>800 行` 70 → **71**；
> `agent_loop.py` 12,826 → **12,959** 行）。本批新增 `vsigns.py`（1033 行，新增的单职责模块：
> 写签 / 认签 / 派生索引 / 回执与送达读口），另有 `closing.py` / `verifications.py` /
> `agent_b/register_statement.py` 的增行；`vsigns.py` 已在第 1 层的表里有一行。
> **2026-11-03 第三批再改一次**：227,823 → **229,901**（文件数 258 → **261**，`>800 行`
> 71 → **72**；`agent_loop.py` 12,959 → **12,973** 行）。本批新增 `proofauthors.py`
> （112 行：谁写的这份证明）与「V 回执的投递」那一层（840 行：outbox / 投递 / 补投 /
> 读口；2026-11-16 整层退场，义务那一半现在在 `obligations.py`）两个单职责模块 ——
> 后者在第 1 层的表里已换成 `obligations.py` 那一行；`>800 行` 那一格
> +1 只来自它（逐文件比对基线提交 `ddace7ae` 的 71 个过线文件：新过线的
> 只有它一个）。行数里还有它 `:163` 的 `json.dumps` 拆行补 `default=str`
> 净 +1 行（对纯 JSON 载荷不改变任何字节）。
> **2026-11-01 再改一次（扩面那一批）**：229,901 → **234,549**（文件数 261 → **262**，
> `>800 行` 72 → **73**；`agent_loop.py` 12,973 → **12,995** 行）。本批新增
> `statementabandon.py`（「放弃原命题」的标记与写口，已在第 1 层的表里有一行），
> 另有错误动作读数扩面（`errorstats.py` 2151 行 / 15 类新增）与
> `tools/conductor_tools.py` / `tools/table_tools.py` / `tools/text_tools.py` 的说明面压缩、
> `cli.py` 的增行。
> `>800 行` 那一格 +1 **不是**来自新模块（新模块 100 行级），而是 `webui/state.py`
> 785 → 857（跨线于 1328e94b）；逐提交量过，不是"顺手改了数"。
> **2026-11-02 再改一次（当次盘上）**：234,721 → **235,885**（文件数 262 → **263**，
> `>800 行` 仍是 **73**；`agent_loop.py` 12,995 → **13,198** 行）。逐文件比对基线提交
> `27e803c7` 的 blob 与当次盘上，三段来源都能点名：
> · **+199 行在 `agent_loop.py`** —— 编排那三笔：d6d7ba05（`conductor.summon_many`
>   工具入口并入同一条可抢占拼法，+56）、2984c2c8（顶趟落终态：收行包进 `try/finally`
>   + 三档映射 + `runs` 的 `end_ts`，+208/−105）、ea86a3db（单条 `own.*` 调用落
>   `agent_step_call`，+44/−4）；
> · **+284 行是新模块 `webui/facecache.py`**（dbc7c254：`/api/package` 与 `/api/artifacts`
>   按盘失效缓存 + cache 三格可观测）—— 文件数 262 → 263 就是它，`>800 行` 那一格不动；
> · 其余 **+667 行**是并发施工落在既有文件里的增行（`vsigns.py` +191、`verifications.py`
>   +132、`tools/table_tools.py` +98、`secretary.py` +65、`agent_v/core.py` +60 等），
>   同一次逐文件比对得出，没有一条是新过 800 行的文件。
> · 本批清账**自己**又 +14 行（`webui/readers.py` +5 = `CheckpointView` 类型声明三格、
>   `stop_reasons.py` +5 = `crashed` 登记、`agent_loop.py` +4 = `crashed` 的任务结局
>   补账）—— 所以这三格是按写完之后的盘上再抓一次的，不是抄前一次的数。
> 这一次不靠那支 scratch 探针的 ③（它不在 `tests/` 里、CI 不跑）：
> `tests/test_reading_map_counts.py` 现算钉住这三格 + 最大文件那一格。
> **2026-11-02 再改一次（裁定「甲」的收尾重抓）：235,885 → 236,722**（文件数
> 263 → 264；`>800 行` 73 与 `agent_loop.py` 13,198 行都不变）。本批自己的增行是
> `webui/readers.py` 的 `run_digest()`（趟次档案：从事件流现算、不读也不落索引）、
> `webui/server.py` 的 `handle_run_digest`（按盘失效缓存复用 `facecache`）、
> `webui/routes.py` 的一条自有端点，以及配套判据。文件数 +1 来自并行的 F 线
> （`agent_f/vsign.py`，不在本批改动面里；收尾时按同一份盘上现算，不抄前一次的数）。
> **退场的那三个模块名这里刻意不写 `.py` 扩展名**：本图自己的判据要求图里每个像文件名的
> token 都在盘上真的存在，写全名会让那条判据红 —— 而它们确实已经不在盘上了）。）
> **2026-11-03 收尾重抓**：240,210 → **240,333**（文件数 265、`>800 行` 73 与最大文件那一格都不变）。
> 240,210 是网页端那批收尾时的观测；此后盘上又有增行（V 线那两处改动当时尚未提交，净 +52 行），
> 本次按 `:10` 的复跑命令对**当次盘上**再抓一次，不是抄上一次的数。
> **2026-11-03 件一/件二收尾**：240,333 → **240,460**（同一份盘上现算；本批净 +127 行：
> 件一 `agent_v/core.py` / `vsigns.py` / `agent_f/vsign.py`，件二 `verifications.py`）。
> **2026-11-03 三条 lane 全落完后重抓**：240,460 → **240,475**（文件数 265、`>800 行` 73 与
> 最大文件那一格都不变；这是最后一路收尾提交（`7a2d69f0`）之后按 `:10` 的复跑命令对
> 当次盘上再算的一次，不是抄上一条的数）。
> **2026-11-04 p236 收口再抓**：245,449 → **245,470**（文件数 267、`>800 行` 74 与
> `agent_loop.py` 13,352 行都不变）。这 +21 行是 p236 的账本注（`agent_prompts.py` 的
> p236 段，只写注释、不改模型可见文本）与同批的两份 golden / 基线重冻之后按 `:10`
> 的复跑命令再算的一次；判据 `tests/test_reading_map_counts.py` 钉着。
> **2026-11-04 p237 收口再抓**：245,470 → **245,491**（文件数 267、`>800 行` 74 与
> `agent_loop.py` 13,352 行都不变）。这 +21 行是 p237 的账本注（`agent_prompts.py` 的
> p237 段，只写注释、不改模型可见文本 —— 段只动 B / G 两格）；golden（agent 面）与
> warm 读数重冻之后按 `:10` 的复跑命令再算的一次；判据 `tests/test_reading_map_counts.py` 钉着。
> **2026-11-04 p238 收口再抓**：245,491 → **245,521**（文件数 267、`>800 行` 74 与
> `agent_loop.py` 13,352 行都不变）。这 +30 行分两处：+22 是 p238 的账本注（`agent_prompts.py`
> 的 p238 段，只写注释、不改模型可见文本 —— 段只动 G 一格）；另 +8 是 `0ed46fb3` 在
> `specs/g.py` 的 `LEAN_FILE_ROW` 上方加的口径注（改的是三处字，注是解释为什么）。
> golden（agent 面）与 warm 读数重冻之后按 `:10` 的复跑命令再算的一次；判据
> `tests/test_reading_map_counts.py` 钉着。
> **2026-11-04 p241 收口再抓**：247,512 → **248,079**（文件数 267 → **268**，`>800 行`
> 75 → **74**；`agent_loop.py` 13,352 行不变）。文件数 +1 是新增模块 `manuscriptform.py`
> （743 行：证明手稿的唯一实现，F 的 `f-proof` 与 B 的 `b-proof` 共用；已在第 1 层的表里
> 补一行）；`>800 行` 少 1 是 `agent_f/manuscript.py` 改成转发壳之后 890 → 468 行
> （逐文件比对基线提交 `035b7365`）。本次由 `tests/test_reading_map.py` 的孤儿模块与
> `tests/test_reading_map_counts.py` 的开头三格同时点名，按 `:10` 的复跑命令对当次盘上重算。
> **2026-11-04 p235 收口重抓**：243,001 → **245,449**（文件数 266 → **267**，`>800 行`
> 73 → **74**；`agent_loop.py` 13,352 行不变）。逐文件对账基线提交 `74d7c646`：
> · 文件数 +1 是新增模块 `bmanuscript.py`（221 行：B 的改写手稿，`reports/b-proof-<命题号>.md`（旧布局）
>   的可签载体，与 F / E 同形；已在第 1 层的表里有一行）；
> · `>800 行` +1 只有一个新过线的文件：`agent_d/write_report.py`；
> · 其余 2,227 行落在既有文件里，最大的几笔是今晚收口的几处：`papermapping.py` +565
>   （`6fb014f5` 三条已知缝隙的通道判定统一）、`closing.py` +220、
>   `agent_f/manuscript.py` +169、`agent_skills.py` +159、`specs/g.py` +141、
>   `agent_d/write_report.py` +127（同一条 lane 的收口）。
> 本次是三条判据（`tests/test_reading_map.py` 的孤儿模块与 §3 行数、`tests/test_reading_map_counts.py`
> 的开头三格）同时点名的过期读数，按 `:10` 的复跑命令对当次盘上重算，不是抄上一次的数。
>
> **它自己也有判据**：`tests/test_reading_map.py` 会断言
> ①图里提到的每个文件名都真实存在；②`src/agentflow` 的每个模块至少在这张图里出现一次
> （不许有"孤儿文件"）。所以图不会烂成过期文档。

---

## §0 三条使用规则

1. **先看"谁是权威"再看实现**。这个仓库里同一件事的**声明**与**实现**常常分处两个文件
   （声明：`capabilities.py` / `schema.py` / `AGENTS.md`；实现：`agent_*.py` / `store.py`）。
   改之前先问："这条规则的权威定义在哪？"——§2 的表里"先读"那一列就是它。
2. **每个结论都要落到一条会红的判据上**。§4 给"哪一类判据在哪个测试文件"。
   找不到判据的改动 = 改完没人拦。
3. **禁改区先看 `AGENTS.md`**。清单在 `AGENTS.md` 与 `.noai-paths` 两处，必须逐条一致；
   命中就要 2 名 reviewer（`scripts/noai_gate.py` 是机器判据）。

---

### §0.1 已知欠账（可见地记着，不许静默）

- **`ocr.*` 三件（`ocr.detect_text_layer` / `ocr.backends` / `ocr.run`）—— 已接线（2026-10-07）。**
  **接线前的欠账**（2026-10-07 02:2x）：只有角色 B 的工具面拿得到这三件，而 `agent_b/core.py` 的抽取链撞到
  "无文本层"时直接放弃（`_load_doc_for` 里那句「无文本层（扫描版？）⇒ 无从逐字定位」），从不调它们
  ⇒ 文档在教一个生产面没人调的工具。
  **接线的落点**：`agent_b/core.py` 的 `_load_doc_for` ⇒ `_ocr_retry`（经**工具面**调 `ocr.backends` /
  `ocr.detect_text_layer` / `ocr.run`）—— 无文本层 ⇒ 先试 OCR ⇒ 重新抽取 ⇒ 仍空才回原来那句原因，
  且原因要能区分"没试 OCR"与"试了 OCR 还是没有"。
  **接线后的真机读数**（2026-10-07 的 scratch 记录，原文件已清理）：真机扫描件
  `projects/project5/library/扫描件.pdf`（6.5 MB）上 `_load_doc_for` 返回的不可用原因是
  「文献 0000 无文本层，**且本机没有可用的 OCR 后端（unavailable）**⇒ 无从逐字定位」——
  本机 `ocr.backends` 报 `available: []`（easyocr 因 torch/numpy 不兼容不可用、pytesseract 缺 tesseract
  可执行文件），`ocr.detect_text_layer` 报 `has_text_layer: False | source_kind: pdf | pages: 0 | chars: 0`。
  即：这条路径**真的被走到了**，且"没试过 OCR"与"试了、后端不可用"在原因里分得开。
  **两版读数并列**。**口径逐字写死**（免得下一个人按"出现处数"去数、数出第三种结果）：
  数的是**含 `ocr.` 的「行数」**（不是匹配总数 —— 同一行出现多次只算一行），
  `src` 递归 `-Recurse`、`docs` 只算顶层 `.md`。**在 `agentflow/` 目录下跑**（本文档所在目录）：
  ```powershell
  (Get-ChildItem src  -Recurse -File -Filter *.py | Select-String -Pattern 'ocr\.' | Measure-Object).Count
  (Get-ChildItem docs -File -Filter *.md          | Select-String -Pattern 'ocr\.' | Measure-Object).Count
  ```
  | 时刻 | `src/**/*.py` | `docs/*.md` 原始 | 本条自身 | `docs` 扣除本条 |
  |---|---:|---:|---:|---:|
  | 接线前（2026-10-07 02:2x） | 56 | 39 | 0（本条当时还没写） | 39 |
  | 接线后（2026-10-07，A 落地并复核后） | 68 | **47（测于 2026-10-07 02:47）** | **8（同刻）** | **39** |
  「原始」与「本条自身」两格是**自指**的（改这一条，它们自己就变）⇒ 它们各带**测量时刻**：
  上面那两个数是 **2026-10-07 02:47** 测的。**净数 `39` 是可复算的稳定量**（只要 `docs/` 别的文件不动），
  下一个读者按上面的命令数出别的数时，看时刻就知道那是本条改写前的读数。
  docs 明细（接线后，同一口径，测于 2026-10-07 02:47；后两份 2026-11-22 归档到 `draft/`，这里写现落点）：`ROLE-SPECS.md` 18 · `draft/archive-docs/PROPOSALS.md` 12 · `READING-MAP.md` 8 · `draft/archive-PROPOSAL-side-effect-axes.md` 7 · `draft/archive-TOOLBOX-DRAFT-roles.md` 2。
  **读这张表时要知道四件事**（否则会把数读歪）：
  ① 唯一干净的接线前后对比是 `src` 一列：**56 → 68**（+12 = 接线新增的引用；`agent_b/core.py` 里 `ocr.` 现为 14 行）；
  ② `docs` 侧的 **+8 全部是本条目自己**（这一条本身就在讲 `ocr.`）⇒ **扣除本条后 39 → 39，无净变化** ——
  所以 `docs` 那一列**不能当接线效果的读数**，它只证明"文档侧没有因此多出/少掉别的引用"；
  ③ 本条目自身的 8 行是**同一口径下的行数**；它还会随这条被改写而变（**这个数只在本条定稿的那一刻成立**），
  所以引用本表时请连口径与时刻一起引；要现值就用上面那两条命令重跑；
  ④ 旧记的「44 → 53 处」口径不明，**本条目一律以本口径为准**；历史读数**不改成现值**
  （按主控判例：带日期、带口径的历史读数保留原样）。

---

## §1 八层与它们各自的文件

> **层号怎么对**：本文第 0 层是"入口"（`cli.py` / `webui/` / `web/` / `ui/` 等），第 1–7 层与
> [`DEVELOPMENT-SPEC.md`](DEVELOPMENT-SPEC.md) §2 的 ①–⑦ 逐层对应；那份规范里的第 ⑧ 层
> **Web / 用户端**就是本文第 0 层那三行（`webui/` / `web/` / `ui/`）。层数是 **八层**
> （`DEVELOPMENT-SPEC.md` §2 由 `draft/35` 的"七层"改为八层，那一份的分层表多出第 ⑧ 层）。

层与层之间是**单向**的：上层可以读下层，下层不反向 import 上层。
括号里是这个文件存在的理由（取自它自己的模块 docstring）。

### 第 0 层 · 入口

| 文件 | 是什么 |
|---|---|
| `cli.py` | 命令行入口（30 个子命令；`project`/`run`/`run-agent`/`verify`/`tools`/`web`/`doctor`/`cache`…） |
| `stop_reasons.py` | 停止理由的单一真身（Q23，2026-10-26）：`reason → (退出码, 徽标 class, 徽标文案, live)`。`cli.EXIT_CODE_BY_STOP` 只投影 `live=True`，`webui.server._STOP_BADGES` 投影全部（含只有徽标的旧读数 `max_steps`）；改前两张表各写一份，`final_refused` 只进了退出码表、`max_steps` 只在徽标表，两处错误恰好被 `len()` 比较抵消。判据 `tests/test_loop_liveness.py` |
| `webui/` | 用户端网页（包；2026-10-07 的 W0 从单文件模块一次拆到位）：`webui/state.py` 是**读模型**（`snapshot()`：全局待回答面板 + 运行态 + 一趟的事件回放，只读投影；待答与选项按裁定 L1 转发到 `userio`）、`webui/readers.py` 是**只读面**（`/api/state` · `/api/run/{sid}` · `/api/run/{sid}/events`（题 T2-a 的逐条事件：`index` 与 `run_view` 的 `start_index`/`end_index` 同一套编号，`since_index`/`limit` 游标分页） · `/api/evidence` · `/api/artifacts` · `/api/acceptance` · `/api/machine`，各带三态头）、`webui/sse.py` 是 `GET /api/stream` 的广播器 + 写路径钩子（`attach`/`detach`，谁开的代谁接 —— 生产路径在 `server.serve()`）、`webui/writes.py` 是唯一写路径（`POST /answer` → `userio.answer_question`）与它的写面、`webui/cacheface.py` 是两档提示词缓存的两条端点（`GET /api/cache` 只读读数 + `POST /api/cache/warm` 写：走同一套回环来源 / CSRF / `--allow-writes` / `confirm=1` 闸门，真预热起 detached 子进程）、`webui/routes.py` 是路由表 `ROUTES`（= `_OWN` + `readers.ROUTES` + `writes.ROUTES`）、`webui/server.py` 是 http.server + 静态路由 + 两条页面入口（`/` 与 `/run/{sid}`）的 SPA 外壳 + SPA 回退 + 服务器自己写的那几张错误页；服务端渲染的旧壳已在 W5 清仓（裁定 P1 的两面都迁到 SPA 外壳，那个文件整件退场）；公开面由 `webui/__init__.py` re-export（W5 收窄：旧壳的两个渲染入口随之退场） |
| `settings.py` | **机器级设置的一处定义**（2026-10-07 起）：落点（默认是 `agentflow/` 下的那份，被 git 忽略；`AGENTFLOW_SETTINGS` 指到别处）、键名（`toolchain.*` / `model.*` / `workspace.projects_dir`）与**唯一口径的优先级**（环境变量 > 设置文件 > 内置默认/自动探测，唯一实现 `env_or_setting`）。为什么要有它：本机路径与模型 key 此前散在"代码里的字面量 + 环境变量"两处 —— 换一台机器就有一句假话。判据 `tests/test_settings.py`（含"源码里 0 条死地址"与三道 key 安全阀） |
| `budget.py` | 可追加的总预算：盘上寄存器（工作区根下那一个 JSON）+ 每次花钱前现读的口子 —— 花销不在这里（唯一权威账是 `usage_ledger`） |
| `toolchain.py` | 这台机器上的证明工具链（一处定义）：显式配置（`AGENTFLOW_LEAN_BIN` 等）→ `AGENTFLOW_PROVER_PATH`（两者都是环境变量）→ **设置文件的 `toolchain.*`** → PATH 四档查找 + 三态探测 + Mathlib 那一轴；探测（禁改区的 `verify_tools.detect_verifier`）与调用（`formalgw.find_lean`）共用这一个答案，`agentflow doctor` 把读数打给人看（打的是"从哪一档找到的"） |
| `leantoolchain.py` | **Lean 工具链的开机自检**（业主 2026-10-22「防止用户提供虚构的lean环境」）：四步 —— 解析解释器（`--lean` > `AGENTFLOW_LEAN_BIN` > 设置文件 > `config.yaml` 的 `lean_path` > PATH）→ `lean --version` 要解析出 4.x 且与钉住的一致 → 最小正样例（`1 = 1`）必须过 → **反控（`1 = 2`）必须失败**。四档状态 `off` / `unknown` / `unusable` / `usable` 互不混；只读读数走 `lean_selfcheck_reading()`，`formal_evidence_state()` 是"防虚构环境"的落点（只有 `usable` 才允许把形式化证据记成 verified）。判据 `tests/test_lean_selfcheck_catches_a_fake_environment.py` |
| `web/` | 网页的样式与令牌：DSH 的令牌整份照搬（来源与 MIT 见 `docs/USER-END-DSH-STYLE.md`）；`web/assets.py` 是令牌的唯一真身（**我们自己的组件样式在 W5 随旧壳退场，搬到了前端工程的 `ui/src/theme/app.css`**）、`web/emit_theme.py` 把它生成到前端；`web/static/` 是**前端构建产物**（裁定 B1：入库；`index.html` + `assets/*.js|css`，`GET /` 与 `GET /run/{sid}` 吐的就是它） |
| `ui/` | 用户端前端工程（Preact + Vite，裁定 A2）：源码在 `ui/src/`（九页 `pages/*.tsx` · 九组件 `components/*.tsx`（2026-10-23 加 `PromptCache.tsx`：两档缓存面板 + 换 key 横幅）· `main.tsx` 路由 · `api.ts` 端点表 · `sse.ts` 订阅 · `live.tsx` 一次订阅分发给九页 · `theme/app.css`），其中 `ui/src/types.ts` 与 `ui/src/theme/generated/theme.css` 是生成物（`python -m agentflow.web.emit_types` / `python -m agentflow.web.emit_theme`，手改必红）；构建产物落到 `src/agentflow/web/static/` 并按裁定 B1 入库；开发说明见 `ui/README-DEV.md` |
| `__main__.py` | `python -m agentflow` 的入口 |
| `__init__.py` | 包说明与公开面 |
| `console.py` | 把 CLI 的输出编码钉在 UTF-8 上 —— 这一件事只有一份实现 |
| `tty.py` | 终端呈现层（统一、好看、在任何终端都不崩） |
| `userio.py` | 用户频道：向用户提问、等回答、"没答"这一档三态 |

### 第 1 层 · 数据面（磁盘契约）

| 文件 | 是什么 |
|---|---|
| `schema.py` | 数据模型与校验（**表的权威定义**；禁改区） |
| `store.py` | 共享存储：跨进程锁、原子写、事务、事件日志、ID 分配、重建（禁改区） |
| `canonical.py` | 规范 JSON 字节串 —— 唯一实现（判定"同一份数据"的前提） |
| `jsonlfile.py` | JSONL 文件的读法 —— 唯一实现（`draft/36` T-6：三处曾各写一份） |
| `sessions.py` | 按项目存放的会话记录 |
| `fulltextstore.py` | 抽取正文的内容寻址库：整本书的正文只存一份 |
| `signatures.py` | 稿件内容的规范哈希 |
| `vsigns.py` | V 签的侧文件（一稿一签）：`out/vsigns/<artifact_sha>.json` 按被签正文的 sha 命名，未达门槛一个字节都不写、已有就不覆盖；`issued.json` 是派生归档（原子 tmp+replace、`sort_keys`、按 `at` 排序 —— 只给人看，谁都不许拿它下结论）；回执与送达不落文件（读台账那一行）。D268 批 1（2026-11-10，只读、零行为翻转）在文件末尾追加了签的唯一读口：`sign_reading()`（八档 + `retry_report` + `body_state ∈ present|absent|unreadable`；正文取 `proof_text` / 手稿，**不**取 `statements.proof_text`）、`credential_reading()` / `_recomputable()`（文件在不算签：`passes` 必须在锚点那本台账上点出 `need` 行、同 `review_call`、`review_pass` 1..need、sha 相符、`row_signable`；老形态按锚点往前数）、票只数 `verifications.is_a_vote`；配套只读 CLI `scripts/sign_audit.py`（signed / unissued / unbacked / borrowed / view_conflict / legacy_clean_only / 不可复算签文件七张表，不写盘）。D268 批 2 已接线：`bits_after_sign` / `sign_filing_reading` / B 的两条旁路 / 秘书门 / 收工门 / F 的交付读数全部改读它；网页新增 `recomputable_signs`（`sign_files` 原名保留一个批次）。判据 `tests/test_sign_reading.py` 与 `tests/test_signing_never_lies.py` 的第 7 条（N1） |
| `proofauthors.py` | **「谁写的这份证明」的唯一读数**（业主 2026-11-01 裁定）：`author_reading` 三态（`checked` / `author` / `source` / `reason`）—— 先认调用方显式交的 `proof_authors`，再按登记时读到的来源路径推（`manuscripts/F|B|E/` 的稿族目录 ⇒ F/B/E、`manuscripts/D/` ⇒ D、旧 D 研究稿目录 `manuscripts/G/` ⇒ G、`out/package/` ⇒ G；退役的 `reports/` / `documents/` 不再认）；读不出来就记「作者未记录」，不许默认成 B、也不许默认成送审者。`recorded` 把读数变成写进 `statements` 行的 `proof_authors`（只加数据：不改 `bits`、不改收录行为、不改 `created_by`）；运行期的 `statement_author_of` 按命题号从那一行读回来（`vsigns.receipt_digest` 用它）。**谁用**：登记口 `secretary.record_statement`（B 的写入代理）写它，读侧按号读它（"F 写的证明 F 送审、B 侧收录"）。判据 `tests/test_b_records_the_proof_author.py` |
| `obligations.py` | **两族板项义务的唯一实现**（2026-11-16 业主裁定「vreceipts 退场」之后义务那一半的家）：重送 `v-resubmit@<命题>@<sha>` 与收录 `b-register@<命题>@<sha>`，都复用 `conductor.open_item` / `close_item_by_evidence`（不新造第二套板项）。`record_verdict` 在判定那一笔落义务（有毛病 ⇒ 开/续，干净「成立」⇒ 收口 `settle_resubmitted`）；`ensure_resubmit` / `close_resubmits_for` / `ensure_registration` / `sweep_registrations` / `registration_gap` 逐条给三态；`reconcile` 是收工前的补开 + 对账。收口条件只有盘上的事实（更新的干净「成立」行 / 正文 + `reviewed=true`），不是 ack。**投递不在这里**：V 判词的送达走 `vreviews.deliver_review`（判定那一刻的 V 稿 notice）与 `agent_loop.deliver_v_verdicts`（收件人下一次起跑），两条都经板项 / 信箱唤醒收件人。判据 `tests/test_statements_unsigned_and_resubmit.py`、`tests/test_b_signed_proof_must_be_registered.py`、`tests/test_vreceipts_retired_delivery_still_wakes.py` |
| `proofloc.py` | `dependencies.used_by` 里那个 `#pN` 尾巴的**唯一解析点**（业主 2026-10-22 多证明模型）：`used_by_of` 造尾巴、`parse_used_by` / `parse_used_by_checked` 拆尾巴、`proof_nos_of` 取一组。全仓别的模块要拆这个尾巴就调它 —— 两份解析意味着"台账上是第 2 条、读出来是第 1 条"这种错没有任何东西会报（口径由 `tests/test_proofloc_parses_proof_positions.py` 逐条钉住） |
| `dependency_use.py` | **`dependencies.used_by` 的「使用点在不在册」的唯一读数**（2026-12-02 读数审计 R16）：`parse_use_point` 按命名空间拆（`stmt:` / 裸号 → `statements`、`doc:`（可带 `#claim`）→ `documents`、`experiment:` / `relation:`），`used_by_reading` 给 `ok` / `dangling` / `unknown` / `unparsed` 四档，`used_by` 与 `source_stmt_id` 分开数；`verify_all` 的 `dangling_dependency_used_by` 只读这一份，不另写第二套解析。判据 `tests/test_dependency_used_by_is_judged.py` |
| `statementbody.py` | **命题正文的唯一真身**（D2，业主 2026-10-22）：`statement_full` 是真身、`statement_text` 是派生的短版 —— 改前 13 条命题的 `statement_text` 全是 0 长度而 `statement_full` 有正文，于是 `closing` / `agent_v` / `webui` 三处各读一格、给出三种答案。取值理由（`Statement.validate` 要求真身非空 / 写入侧只有它必填 / 下游靠它做事 / 老数据只有它）写在模块 docstring 里；本模块是"读哪一格"这一句话的唯一定义点 |
| `statementabandon.py` | **「放弃原命题」的那条标记的唯一实现**（业主 2026-11-01：「每个命题和证明的产出最终必须以 V 签收尾，拿不到 V 签就得一直改，或者放弃原命题」）：`abandon_marker` 拼 `abandoned@<ISO8601>@<理由>`、`parse_abandon` 解析（三态：没标 / 标了读得懂 / 标了读不懂）、`apply_abandonment` 是写口（改状态 + 落理由与时间 + 作废重送义务）。标记住在 `quote_reason` 而不新增列（新增列就是改磁盘契约，属 FC-27 的 schema 迁移）；`schema.Statement.validate` 与 `closing` 的两格读数都从这里取 —— 两份正则会让"什么算明确放弃"在两个出口长出两种答案。判据 `tests/test_statements_unsigned_and_resubmit.py`（③ 明确放弃 ⇒ 进 `statements_abandoned`、不出现在 `statements_unsigned`） |
| `abandonnecessity.py` | `no_longer_needed` 的独立必要性判定（2026-12-23，S-4 根因修复）：命题类放弃前由秘书复用既有 `seam.ask_json` 做一次独立于主人的语义判定（concept/definition 低风险出口免判）；本模块只有稳定题面 `NECESSITY_SYSTEM`、材料形状 `necessity_material` 与回复归一 `normalize_necessity_reply`，三态 fail-closed；`Secretary.judge_abandon_necessity` 与 `statementabandon` / `secretary_statement_meta` 两写口共用同一判据。判据 `tests/test_no_longer_needed_requires_independent_necessity.py` |

### 第 2 层 · 声明面（"谁能做什么"的权威定义）

| 文件 | 是什么 |
|---|---|
| `capabilities.py` | 角色能力表 + 写集 + 允许的召唤边（**A–H 调用矩阵的权威定义**；禁改区） |
| `agentspec.py` | **一个 agent 的声明**（`AgentSpec`/`AgentBrief` + 注册表）：职责与门面、官能轻重、只读与否、能召唤谁、写集、实现类。每个角色在自己的模块里写一份 `SPEC`；装配面正在从它读（`goal-7f5116c1` 的 M2/M3/M4，对账判据见 `tests/test_agent_spec_reconciliation.py`） |
| `leanscope.py` | **Lean 开关下 L 的可见性唯一判定入口**（业主 2026-10-22「在Lean开关没开时隔绝L」）：`lean_reading()` 读 `settings.lean_enabled()`（开关梯子只有那一份），`is_hidden` / `visible_roles` / `require_visible` / `hidden_refusal` 是其余每一处（角色表 / 工具装配 / 提示词 / 按名取角色）唯一允许的调法 —— 关着时 L 不是"跑不动"，是"不存在"（按名取它的入口给受控拒绝 `lean_off`）。`LEAN_ONLY_ROLES` / `LEAN_ONLY_TOOL_MODULES` 是"这一档下没有谁"的规则本身（判据 `tests/test_lean_switch.py`） |
| `specs/<角色>.py` | **角色动作表的真身**（`goal-7f5116c1` M3）：一个角色一个文件，`ACTIONS`（动作表，逐条 `ActionSpec`）+ `SPEC`（职责与门面、官能轻重、边、写集、实现类）。`capabilities.py` 的四张表**从它派生**，`agent_<角色>.py` 只是再导出 —— 这一包在 `.noai-paths` 里受保护（改它等于改权限面） |
| `policy.py` | 策略层：允许哪些召唤、四类上限 |
| `interactions.py` | 跨智能体交互的冻结契约（I1–I7）（禁改区） |
| `verify.py` | 全局不变量校验（表与表之间的一致性；禁改区） |
| `gates.py` | H 的 G1–G15 门引擎 —— 15 道独立、有名字、可单独查询的检查器 |
| `stopctl.py` | 停机的唯一实现（`draft/37` §128）：停机开关（`.agentflow-stop`）+ 子进程登记（`runs/<role>-<sid>.pid`）+ 优雅停止与强制停止（`taskkill /T /F` 连子孙）。为什么要它："用户叫停"这条通道此前只在多轮路径存在 —— 单趟 `run-agent` 里叫停之后它继续跑到第 123 步；而 E 的实验子进程会把 600 s 跑满（开关落盘后 0.2 s 内被终止） |
| `stopsurvey.py` | **停一支之前的受控结算**（2026-12-12，修真机 `my-research-3` 的「停了但产出没入账」）：`settle_before_stop(conductor, scope_task_id=…)` 在 `conductor.stop` 的 `dispose` 之前跑一次 —— `exit_code=None` 的实验行按 `run_failed` 撤销（五格留痕用 `agent_e.void_experiment.void_trail_for` 现算，缺 64 位 `code_hash` 就记 unknown 不撤）；`tasks.artifacts` 的 `mss:` 记号逐条与 V 的颁发表对账（`manuscriptsubmission.submission_reading`，`signed` / `unsigned` / `unknown` 三态，自称 `sign_issued` 却对不上单列 `mismatch`）；盘上有稿而产物台账没有它的行 ⇒ `artifacts.record_or_problem` 补一条归属登记。反真空：这一支没有可结算条目就一个字节不写。判据 `tests/test_stop_settles_outputs_before_dispose.py` |
| `refusals.py` | 角色动作的「拒绝」只有一个形态（`draft/37` §88）：`refuse(kind, error, **extra)` 造出 `ok=False` + 受控 `refusal_reason` 的那一笔。为什么要它：终态映射原先只看"handler 有没有返回 dict"，于是 `ok=False` 被记成 `outcome=ok`（T1 第 2 趟真机：8 次拒绝在台账上像 8 次成功，而 `statements` 是 0 行）—— 现在声明了受控理由的落 `refused`，没声明的落 `failed`，两者不再同形 |
| `manuscripts.py` | **交接手稿**的唯一实现（`draft/37` §134 用户口径 + `draft/39` §C1 存储改追加式）：账本 `work/handoffs.jsonl`（工作区根 `work/` 下；旧布局 `manuscripts/handoffs.jsonl` 不再支持）**一行一份交接**（`to`/`summary`/`body` 必填），编号从 `0000` 起**由脚本在锁内分配**（只扫账本行），并发写不撞号不覆盖；旧格式 `<编号>-<谁>to<谁>.md`（给所有人写 `toALL`）与旧布局都不再读（2026-11-22 裁定）。为什么要它：交接的"派活依据"与"溯源"此前只活在对话里 —— 写了手稿之后每一跳都能被第三方从盘上复核。写走循环形状 `handoff`（要知道"我是谁"，而工具层拿不到 per-call 身份），收工时的强制 `notify` 表也走它；读/列走 `tools/manuscript_tools.py`（A–H 八面，M 用 `fs.*` 白名单读同一批文件），按编号/收发/时间/引用检索走 `scripts/manuscripts_query.py`（顺手打被引用命题的五元位快照） |
| `bmanuscript.py` | **B 的改写手稿：可签的载体**（业主 2026-11-04 裁定 A 甲「B 的改写要有可签的载体」）：B 改写在册证明时，正文与在册那一版不同 ⇒ 旧签读成 stale、台账行也盖不住新正文；`AgentB.register_statement` 把 B 交上来的正文渲染成 `manuscripts/B/b-proof-<B稿号>.md`（与 F / E 同形：`## 命题` / `## 证明` / `## 依赖` 三节），V 读这一份、三转成立后由收方秘书（`secretary:B`）把签块落回稿里，B 再带这份稿入库 ⇒ `vsigns.manuscript_sign_standing` 读到「签到位」。写侧读数三档：`written` / `preserved+signed`（目标稿已是同一份正文的已签版，一个字节都不动）/ `problem`（目标稿已签而这一笔是另一份正文 ⇒ 不覆盖、把冲突留在读数里）。B 没有文件写口，稿由框架在登记入口落盘。判据 `tests/test_b_rewrite_manuscript_gets_signed.py` |
| `manuscriptform.py` | **证明手稿的唯一实现（F 的 `manuscripts/F/f-proof-<号>.md` 与 B 的 `manuscripts/B/b-proof-<号>.md` 共用）**（业主 2026-11-04「两族在形式上必须完全统一」）：命名（`<prefix>-proof-<号>[-p<N>].md`，解析只走 `vsigns.parse_manuscript_name`）、渲染（`## 命题` / `## 证明` / `## 依赖` 三节同一段代码，前缀与角色名只是参数）、搬签块（`carry_sign_block` 按 sha 相符才搬、第 9 格手稿号按新名重算）、落盘事务（写稿 + `## 依赖` 段 + `dependencies` 边同成功同失败，落边失败把刚写的稿回滚）、拒信码（`multiple_propositions` / `not_washed` / `bad_manuscript_name` / `no_proof_section` / `dependency_section_missing`）全部只在这里定义一次。两个转发壳：`agent_f/manuscript.py`（F 侧）与 `bmanuscript.py`（B 侧）不另写一份；落盘事务那三件零件 2026-11-11 搬到 `manuscriptwrite.py`（本行讲的"落盘事务"仍是它调的那一段）。判据 `tests/test_f_and_b_manuscripts_are_one_implementation.py` |
| `manuscriptwrite.py` | **手稿落盘事务的三件零件**（2026-11-11 从 `manuscriptform.py` 拆出，体量软基线不抬）：`_atomic_write`（同目录临时文件 + `os.replace`，读侧要么看到旧文件、要么看到新文件）、`_refusal`（落盘事务受控拒绝的返回形状：`ok=False` + `refused` + `problem{kind, stage, why}`）、`_signed_version_reading`（目标名上签住的是不是另一份正文；读不出来时 `checked=False, blocked=True` —— 「没查成」不折成「没签」）。三件都只被 `manuscriptform.commit_manuscript` 调用；`manuscriptform` 回引它们，所以 `manuscriptform._atomic_write` 这个既有名字（`proofregistry` 也在用）照旧可读。判据 `tests/test_f_and_b_manuscripts_are_one_implementation.py` |
| `proofregistry.py` | **手稿登记与重写的唯一入口**（业主 2026-11-07：「要让注册命题和写证明两件事解耦，不然无法做到只一遍又一遍修改证明」）：`register_or_rewrite` 决定"新命题登记一次 / 同一条命题只换 `## 证明`"（新命题过 F 秘书形态闸、`proof_no` 递增、正文 sha 重算、版本 append-only）；`parse_entry` 读稿头登记元信息（命题号 / 正文 sha / 命题指纹 / 命题类型 / 登记时间 / `- 版本：`）—— 「命题类型」那一行 2026-11-14 前叫 `- 证据种类：`（名字借了**证据档位**那根轴的词），老盘旧名照读、写侧只写 `- 命题类型：`（字面量与交叉核对的口径在 `manuscriptkind.py`，本模块只回引 `kind_crosscheck` 这个名字）；`same_slot_reading` 是"这一笔是不是同一条命题的槽"的判据（命题号 → 计划+子目标 → 标签，且必须有登记元信息 —— 手写带 `- 标签：` 的头不算）；`entries_on_disk` / `proof_revisions` 是收工读数（2026-11-11 搬到 `proofrevisions.py`）。路径由 `manuscriptform.name_reading` 定，身份由本模块定，合起来是「一份命题只住一份稿」的全部实现。判据 `tests/test_proof_registration_is_decoupled.py` |
| `manuscriptkind.py` | **命题类型那一轴（2026-11-14 解耦）**：`PROPOSITION_KIND_MARK`（`- 命题类型：`）与 `LEGACY_PROPOSITION_KIND_MARK`（老盘 `- 证据种类：`，只读兼容）是稿头那一行字面量的唯一权威来源（写侧与两个读侧都从这里取）；`kind_crosscheck` 是「台账 `statements.kind` 为准、稿头声明只作交叉核对」的唯一实现（`agree` / `mismatch` / `manuscript_absent` / `ledger_absent` 四档，不一致给 `kind_crosscheck_mismatch` 读数，不静默取其一）；`extract_kind` / `plan_kind` / `KIND_RANK` 是收录那一格的两个纯函数与词表（2026-11-14 为不抬 `manuscriptintake.py` 的 800 行软基线整块搬出；`manuscriptintake` 仍转调同一份实现）。判据 `tests/test_kind_and_grade_axes_are_decoupled.py` |
| `proofrevisions.py` | **手稿登记条目的收工读数**（2026-11-11 从 `proofregistry.py` 拆出，体量软基线不抬；本模块不写盘）：`entries_on_disk`（扫 `manuscripts/F|B/` 下两族的稿，逐份给 `parse_entry` 的登记条目）、`proof_revisions`（「登记几次 / 证明几版」：`registrations` / `proof_versions` / 逐条的 `versions` 与形态闸拒收数；读不出来 `checked=False` 且 `reason` 说「没查成」，不折成零）、`registration_note`（提示词里「登记新命题 / 重写证明」那一句的唯一出处）。写入口仍住 `proofregistry`，两处共用同一份 `parse_entry`（不重写第二套解析）；`proofregistry` 回引它们，既有名字照旧可读。判据 `tests/test_proof_registration_is_decoupled.py` |
| `proofoutcomes.py` | **登记 / 重写两档的结局读数**（2026-11-11 从 `proofregistry.py` 拆出，体量软基线不抬；本模块不碰稿件字节、不写盘）：`form_gate_reading`（新命题登记前跑一次 F 秘书的形态闸：放行 / 受控拒 / 闸自己炸了 fail-closed —— 三态同一形状）/ `preserved_reading`（同一份正文再挂一次 ⇒ 一个字节不动、`preserved=True`）/ `REFUSED_*` 六个受控码也在这里定义。`proofregistry` 顶层回引它们（公开名与受控码字符串一个字没变）。判据 `tests/test_proof_registration_is_decoupled.py` |
| `manuscriptfamily.py` | **手稿族 / 号 / 后缀的唯一判定表**（T2，2026-11-09，纯函数零 I/O）：`FAMILY_ORDER` 四族（`f-proof` / `b-proof` / `e-proof` / `e-num`）、每族的目录 / 号形 / 证明号后缀 / 要不要签 / 允许格 / 派生列 / `evidence_kind` / `kind` 缺省 / 出处收成一张表；`tier` 把"这是哪一族"读成 `family` / `legacy` / `bad_name` / `unrecognized` 四档（`-v2` 一类历史后缀只读成 `legacy`、`proof_no` 恒 0）。**2026-11-09 收编后**：`vsigns` 的名字解析与签载体、`manuscriptform` 的前缀、`depsection` 的族前缀、`exhaustionreport` 的两个前缀、`obligations` 的载体表、`closing` 与 `agent_v` 的拼名、B 登记口的族判定都从它派生，不再各写一份字面量。判据 `tests/test_manuscript_family_is_one_table.py` |
| `manuscriptown.py` | 372 | 稿的归属（读稿头 `产出者`、判这一笔写允不允许） | 三条写路共用一处判据（A 的汇报稿 / C 的报告 / 将来的族），放进角色包会互相 import |
| `manuscriptids.py` | **F 的稿号分配器**（p272，2026-11-10，业主裁定「F 的稿自己维护一套号源，不依赖命题号和计划号」）：`next_manuscript_id(root)` 从 `data/counters.json` 的 `manuscript` 号段取下一个号、在 `manuscripts/F/f-proof-<号>.md` 上核占用（已存在 ⇒ 推进，绝不覆盖）、同一进程内串行、六位用尽受控抛 `ManuscriptIdError`。三个号各管一件事：稿号是**签的单位**（F 自己发）、计划号管去留、命题号 B 收录时现取。判据 `tests/test_f_manuscript_ids_are_its_own_source.py` |
| `manuscriptintake.py` | **手稿的逐格提取**（T1 的提取侧，2026-11-09，纯函数零 I/O）：输入（稿正文 + 族 + 要填的格），输出逐格 `{outcome, source{section,lines,sha}, value, why}`；三态 `present` / `absent` / `unreadable` 与 D4 同一口径（缺节不拿别的节顶替）；`plan_cells` 是逐格冲突矩阵（`filled` / `unchanged` / `kept` / `refused` / `not_applicable`）外加 `diff`（请求了没填 / 填了没请求）与 `derived_write`。写台账与认签不在这一层（接线后归 `Secretary.extract_manuscript` / `own.ingest_manuscript`）。判据 `tests/test_manuscript_intake_extracts_by_cell.py` |
| `conjectureledger.py` | **猜想台账的唯一写点**（业主 2026-11-13 裁定「D 不该立项临时命题」）：`register()`（D13 判重 / `None`=没提 / `Conjecture.validate` / 跨对象存在性）由 E 的 `run_experiment`、F 的 `_open_manuscript`、B 的 `register_statement` / `ingest_manuscript` 三处各调一次；另三个读数 `status_for_experiment` / `mark_refuted` / `promoted_to_statement`。D 侧没有写口（只读） |
| `errorstate.py` | **台账命题「错误」与等级「错误」的唯一读口**（业主 2026-11-13 裁定「两处读法必须恒等」）：`statement_refuted`（台账命题三态：是 / 不是 / 读不出来）与 `conjecture_refuted`（临时命题三态），外加双读过渡的两个常量 —— `status=错误 ⇔ 等级=错误` 这句判据只在这里变成机器读数 |
| `statementrefute.py` | **命题的另外两个终态**（业主 2026-11-13 裁定）：`refuted`（标记为错误：三选一证据 + 名下那份稿一并作废）与「优化栏 = 难以自证」（status 不动、只写 `hard_to_prove`、稿不动）。已有的作废载荷在 `evidencebits`，本模块是它唯一的合法生产调用者 |
| `refutation.py` | **证伪通道（库层）**：把一份 V 签过的「证伪论证」翻译成被证伪命题的「证伪签」—— 输入只有两样（锁定命题号的证伪稿 + 它的 V 签），error 等级由证伪签算、证伪签在则否决其它等级 |
| `manuscriptopen.py` | **开稿口（三族共用）**（业主 2026-11-13 裁定「统一 B、E、F 注册稿和写稿的流程」）：写命题 → 命题形式过审（`Secretary.judge_proposition_form`，按正文 sha 缓存）→ 拿稿号 → 写稿（`ROLE_FAMILIES` 定族，稿允许慢慢 edit）四步的唯一入口 |
| `manuscriptretire.py` | **「命题退休 ⇒ 它名下那份稿一并作废」的唯一判据**（业主 2026-11-13 裁定）：1:1 是每族各自的 1:1（f-稿 / e-稿 / b-稿三族稿号可互不相同，与 `manuscriptopen.ROLE_FAMILIES` 同一条角色-族绑定） |

### 第 3 层 · 工具面（角色手上的"手与眼"）

| 文件 | 是什么 |
|---|---|
| `tools/__init__.py` | 工具层装配（按角色组装 `ToolRegistry`；禁改区） |
| `tools/base.py` | 工具层基座：`ToolSpec`/`ToolResult`/`ToolRegistry`/参数校验（禁改区） |
| `tools/table_tools.py` | 表 CRUD（共用数据面原子动作） |
| `tools/fs_tools.py` | 文件 CRUD（共用，沙箱在工作区内） |
| `tools/search_tools.py` | A 专用：provider 探测 / 检索 / 下载 / 判重检查 / 文献登记 |
| `litstage.py` | **待新增文献列表的判据真身**（业主 2026-10-20；不在 `tools/` 下，但工具层是它的手）：条数上限（`MAX_ADMIT_PER_CALL` / `MAX_ADMIT_PER_DELEGATION`）、重叠口径（`OVERLAP_HIGH_JACCARD` / `OVERLAP_KINDS`）、状态机（`schema.CANDIDATE_STATUSES`）、筛选理由码、报告两块结构只有这一处；`tools/search_tools.py` 的四件 `lit.*` 只把它的结论翻成 `ToolResult`（不重新判一遍） |
| `tools/ocr_tools.py` | B 专用：后端探测 / 文本层判断 / 按页 OCR |
| `tools/graph_tools.py` | 图索引与查询（纯读） |
| `tools/trace_tools.py` | 代号溯源（纯读） |
| `agenttrace.py` | **父子链的只读追踪**（业主 2026-10-24：「普通代理能追一层，M能想追几层追几层」）：`children_with_facts` 给"我直接下级"的行为读数（非 M 角色的深度由 `clamp_depth` 钉成 1，返回值里带 `deeper` 逐字写"更深要看请向 M 请求"）、`watch_rows` 沿 `parent_task_id` 向下走全树给 M、`node_facts` 汇四格读数（状态 / 最近 N 步 / 被拒类目 / 产出是否落盘）。一层工具 `trace.children` 与全树工具 `conductor.watch` 共用这一份读侧；本模块不注册工具、不写盘 |
| `tools/clock_tools.py` | **时钟的原生工具面**（D-53，业主 2026-10-24/25）：`clock.*` 九件 —— 读数 `clock.now`、一次性计时 `clock.timer_start`、闹钟 `clock.alarm_start`、补目的 `clock.timer_purpose`、看表 / 等谁 / 记等待 / 取消各一件；所有角色都能用，到点同时落 mailbox 项与唤醒标记。申请形状只认两半：`after_sec`（或 `at`）与 `wait_for` 二选一 + 一句目的（目的缺了只追问、不打回）。实现全在 `clock.py`，本文件只做工具面；判据 `tests/test_clock_governs_all_timed_work.py` |
| `tools/text_tools.py` | A 专用：`text.extract`（读 PDF 自带的文字层、写 `library/<编号>.txt`；2026-10-17 新增，原 PDF 原样保留、写盘前核质量） |
| `tools/analysis_tools.py` | C 的**产出登记通道**（业主 2026-10-18 裁定「只读角色的产出要能进台账」）：唯一一件工具 `analysis.register_report`，`roles=("C",)` —— 把这一趟 C **自己算出来的**分析经 `agent_c._support.AnalysisReport.persist` 落成 `analysis_reports` 一行（存盘顺序、发号、文件名都还是那一份实现，这里不重写），`kind` 取 `schema.REPORT_KINDS`，`markdown` 写正文与边界。**为什么要有它**：C 的十个动作（`gaps`/`handle`/`paths`/`cold`/`hottest`/`neighbors`/`relations_between`/`contradictions`/`structural_duplicates`/`proof_chain`）只能由父代理 `summon` 唤起，空动作的自由任务里 C 手上一件写工具都没有 ⇒ `analysis_reports` 恒 0、图读数只活在回复里（`projects/mp3` 末节第 5 条）。**边界**：只写 `analysis_reports`（`capabilities.TOOL_WRITE_SETS` 与实现 AST 逐格比对，不碰 `claims`/`literature`/`relations`；`_not_wired` 如实失败、绝不返回假 `report_id`）。**谁读它**：D 的 `write_report` 路径按 `report_id` 回读（`agent_d/core.py`）、`pipeline.py` 的 replay 分支、`closing.py` 的 `analysis_report_rows` 那一档、`verify.py` 的 `report_file_missing`。判据 `tests/test_readonly_output_channel.py` + `tests/test_tools_returns_declaration.py` |
| `ledgerindex.py` | **C 的关系推断索引**（`draft/181` 的 A 批，2026-11-10）：只读快照一次建好、**不进上下文** —— 节点表（`stmt_id → kind/status/grade/label/statement_full/proof_no`）+ 正邻接（`source_stmt_id → used_by`，依赖面）+ 反邻接（`used_by → source_stmt_id`，被引面）+ 外部根读数（`doc:` / `relation:` / `experiment:` 与 `source_lit_id` / `source_experiment_id` / `source_doc_id` 三种来源不入节点）。`expand` 给局部树（七样字段、依赖面全路径按证明路径分组、被引面一层、有界 `truncated` / `budget_used`、无句柄增量 `added_nodes` / `already_known`）；概念行与命题**平权**（不读 `relations` 表、不开特例分支）；`LedgerHolder` 与 `_GraphHolder` 同形（可外部传入已建索引）。按面读的那一半（`dependency_face` / `cited_face` / `expand`）2026-11-11 搬到 `ledgerface.py`，索引与邻接仍只在这里建。判据 `tests/test_the_ledger_tree_is_expanded_on_demand.py` |
| `ledgerface.py` | **台账索引的三种读法**（2026-11-11 从 `ledgerindex.py` 拆出，体量软基线不抬）：`dependency_face`（依赖面全路径、按证明路径分组）、`cited_face`（被引面一层）、`expand`（`ledger.expand` 的局部树：七样字段、有界 `truncated` / `budget_used`、无句柄增量 `added_nodes` / `already_known`）。入参是一个已建好的 `ledgerindex.LedgerIndex` —— 索引与双向邻接仍只建一份；`LedgerIndex.dependency_face` / `cited_face` / `expand` 转发到这里。判据 `tests/test_the_ledger_tree_is_expanded_on_demand.py` |
| `tools/ledger_tools.py` | C 的两件关系推断工具（`draft/181` 的 B 批）：`ledger.resolve`（选根：候选五格，**不是树**；按号 / 按标签走 `statementledger` 既有的两条口径）与 `ledger.expand`（`depth` **必填**、由 C 决定 —— 不填 ⇒ 缺参数提示并给可照抄例子；`direction` up / down / both；`roles=("C",)`）。工具体只做参数判据，索引与树在 `ledgerindex.py` |
| `tools/research_tools.py` | D 专用：研究问题台账 + 知识缺口提问 |
| `tools/verify_tools.py` | E 的工具：数值实验与形式化验证（禁改区） |
| `tools/attack_tools.py` | F 的工具：多轮难题攻坚 |
| `tools/doc_tools.py` | G 的工具：论文撰写 |
| `tools/review_tools.py` | H 的工具：审校（`review.scan` 的工具体在这里；判据与口径在 `texaudit.py`） |
| `texaudit.py` | **论文正文的机械扫描**（业主 2026-11-01「将 H 的所有机械扫描工具统一成一个」）：`scan_tex()` 是七类（`text_integrity` / `cites` / `inputs` / `refs` / `proofs` / `duplicates` / `ledger_match`）的唯一实现，返回八键（`checked` / `kinds` / `findings` / `counts` / `bad` / `detail` / `scanned` / `reason`）；`findings[]` 九键恒定（不适用给如实空值），逐类三态在 `detail[]`。口径从这里只能读出一份：引用命令是六个（只认 `\ref` 会静默漏报悬空 `\eqref`），没被引用过的标签只进 `facts.unused_labels`（真稿 703 个标签里 229 个没被引，报出来就是 229 条假阳性），`ledger_match` 只回五个数 + `statement_surplus` 而不发明"proof 环境数 == 台账定理类数"。判据 `tests/test_texaudit.py` |
| `tools/conductor_tools.py` | 主控工具：给 M 配手与眼（派活 / 台账 / 停止 / 状态） |
| `tools/cache_tools.py` | **两档提示词缓存的两件工具**（业主 2026-10-23）：`cache.status`（只读：两档 × 四格读数 + 换 key 提醒）与 `cache.warm`（写 + 起子进程：真预热一档，`dry_run` 缺省）—— `roles=("M",)`，A–H/V/L 一个都拿不到。实现转发到 `cachectl.py`（本文件不另算一份）；没挂进 `tools._MODULES` 是合并点的交代，见该文件 docstring 与施工报告 |
| `tools/formal_tools.py` | **L 的三件工具**（业主 2026-10-22）：`formal.formalize` / `formal.check_formal` / `formal.record`，`roles` 只有 L（`_ROLES_L`），副作用与外部性两根轴逐条声明；handler 惰性构造 `agent_l.AgentL`（与 E 的 `verify_tools` 同一个形状）。它是 L 的**写权限面落点之一**（`record` 会写 `experiments` 一行）—— 少一个字母就等于把形式化入口漏给别的角色，而工具层不会报错，它只会"成功"。判据 `tests/test_l_formalizes_what_b_says.py` |

### 第 4 层 · 角色面（十个角色各自的一本账）

| 文件 | 是什么 |
|---|---|
| `agent_a/`（包） | A：文献搜索（唯一带网络副作用的角色）；`goal-7f5116c1` M7 起：一个动作一个文件 |
| `agent_b/`（包） | B：文献整理（抽取概念与关系，引文逐字回验）；M7 起同上 |
| `agent_c/`（包） | C：关系分析（程序做分析，LLM 只做排序与措辞） |
| `agent_d/`（包） | D：研究循环（**最大的角色**，见 §3） |
| `agent_e/`（包） | E：数值实验与形式化验证 |
| `agent_f/`（包） | F：多轮难题攻坚 |
| `agent_g/`（包） | G：论文撰写 |
| `agent_h/`（包） | H：审校（只读） |
| `agent_v/`（包） | V：**证明级验证**（只读，`draft/39` §3.21 一/五/六）：把 F 交回来的证明按写成后的样子整体重读，给三态结论（`成立`/`有毛病`/`看不出来`）并签五元位第 3 位；`agent_v/core.py` 的 `AgentV`（三个动作：`verify_proof`/`list_verifications`/`read_proof`）+ `agent_v/__main__.py` 的自检入口（`python -m agentflow.agent_v`，17 条 `[PASS]`）。声明真身在 `specs/v.py`，读写在 `verifications.py`。未在册穷举那一支（2026-11-09 拆函数）：`_review_unregistered_exhaustion` 只做编排，读稿/比对在 `_read_unregistered_exhaustion_ctx`、判定分支（pending + 颁发/落签 + 返回值）在 `_finish_unregistered_exhaustion`，三轮机械会审在 `_review_exhaustion_rounds` |
| `agent_l/`（包） | L：**Lean 形式化者**（2026-10-22 新设，照 E 的 Lean 面复制出来的可运行角色）：三个动作 `formalize` / `check_formal` / `record` 各一个文件 + `agent_l/report.py`（L→B 的受控汇报）+ core + _support + `__main__`。E 的代码一行没删、行为没改（复用它的 `_CheckFormal` 与 `verify.check_formal` 桥接层），L 只在前者前面加一道 Lean 自检闸；协作面只有 `B → L` 入边与 `L → C` 出边，声明真身在 `specs/l.py`。开关关着时它整条不存在（见 `leanscope.py`）。判据 `tests/test_l_formalizes_what_b_says.py`、`tests/test_l_collab_and_secretary.py` |

> 十个角色（除主控 M；2026-10-22 起的 L 与它们同形）的包形状是一样的（`goal-7f5116c1` M6/M7 + F-02 的 V）：入口 `__init__.py`、
> 其余成员与 mixin 组装在 `agent_a/core.py` 这样的 core 模块里、模块级 helper 与常量在
> `agent_a/_support.py`、一个动作一个文件（如 `agent_a/search_literature.py`）、
> `python -m agentflow.agent_a` 的自检入口在同目录的 `agent_a/__main__.py`。
| `agents` 的公共零件：`claimanatomy.py` | 断言解剖学 —— `documents.claims` 每个元素的唯一判据来源 |
| `claims.py` | 原子断言拆分（把一段答复切成可逐条回验的断言） |
| `statementledger.py` | **命题台账的查口**（只读、零模型、不写盘、不开事务）：两种口径分开 —— `by_id`（按编号：主键逐字相等、不过滤 status/kind；0 命中 = 确定性事实）与 `by_keywords`（按内容：`label`/`statement_full` 经 `textutil.normalize` 后包含任一关键词；0 命中 ≠ 不在册）；底座 `rows_of`/`pool`/`index_by_id`/`duplicate_hits` 各一份，池与常量由调用方传（命题池与概念行池过滤条件不同，不焊死在查里）。2026-11-09 把全仓 62 处"自己扫全表拿一行/建索引"收成这 5 个入口（判据 `tests/test_the_statement_ledger_has_two_ways_to_be_asked.py`）；同日晚第 4 步把 C/L/V 的三个库模块/B/D/F 的台账读点也接到这组入口（角色侧 `rows("statements")` 27 → 0，判据 `tests/test_each_role_queries_the_statement_ledger.py` 的「只给一种输入 + 反真空」）；`table.get` 仍是通用按号取行；`table.search` 在 `statements` 上已与这里**同一把尺**（2026-11-09 起：只搜 `label` / `statement_full`，判据是同一份 `textutil.matched_keywords`），其它表仍是通用列文本搜（`casefold`、全部标量字符串字段）—— 判据 `tests/test_the_two_rulers_agree_on_the_ledger.py`。**2026-11-10 加被引面读数 `cited_by`**（业主：「在命题台账加被引面读数…把命题号打进各依赖面的被引面，是自动维护」）：它不是第三种"在 `statements` 里找行"的口径，而是 `dependencies` 的反向投影 —— `source_stmt_id == 这一条` 的那些行，逐条给 `used_by` / `citer_stmt_id` / `proof_no` / `kind` / `label` / `status` / `created_at` / `path_group`，外加 `by_status`（依赖行状态计数）与 `citers`（`used_by` 去重集合）；`found` 是三态（int / 0 / `None`，读不到 ≠ 没人引）。`rows_of` 加 `table=`（默认 `statements`）让依赖账走同一份取数口；写侧一个字没动（B 登记先拿号、再按那个号写 `used_by`）。判据 `tests/test_the_cited_face_is_read_from_the_dependency_ledger.py`（正控 / 多引用 / 三态 / 两条反真空 / concept 负控） |
| `statementamend.py` | **由 V 的 finding 触发的命题表述改动**（MST1，2026-11-16 裁定 6，受控写口）：只放行 finding 触发的表述改动、必须再过命题表述闸、沿用原稿号与稿并自动改稿中 `## 命题`；命题本身有大问题走 `math_error` 放弃。判据 `tests/test_a_finding_amends_the_proposition_statement.py` |
| `propositionkey.py` | **命题同一性与同种证明的判据**（纯函数、确定性、零模型调用；2026-10-24 业主改口径：「不用机械判据，让秘书洗定理名，让秘书判」+ 准绳「定理描述一致（什么条件推出什么结论），就是一个定理」）：本模块只在终判的上游做两件事 —— `judgeable`（够不够格当一条命题）与 `proposition_key` / `prose_similarity`（同一性的候选读数）；终判在 `secretary.Secretary.adjudicate_proposition`（一次模型调用，二档 same / different，判不了 = 没判成，按正文 sha256 缓存） |
| `propositionrewrite.py` | **未入册命题的 `## 命题` 原位重写的唯一写口**（W2·甲，2026-11-13，业主问 2 选 a）：`rewrite_proposition` 三条边界缺一不许 —— ① 只在"这份稿还没被收进 statements"时允许（按稿号 / 逐路径记录 / 命题指纹三处判，任一命中即拒 `proposition_already_registered`）；② 改后必须过语义同一性判定（复用 `proposition_identity` 轴，判不了 ⇒ `proposition_identity_unjudged`，没有文字相似度兜底）；③ 受控写口不开冻结面的洞：只换 `## 命题` 与稿头命题指纹，`## 证明` 的正文 sha 落盘前先核一次（变了整笔不写），三句声明进读数。判据 `tests/test_f_proposition_rewrite_port.py`（a–f） |
| `jobobject.py` | 进程树治理（`draft/39` §3.21 五 I13，D03 的根因修法）：Windows **作业对象**（`KILL_ON_JOB_CLOSE`）—— `create_job`/`assign`/`assign_tree`（根 + 现有后代；作业归属**不向前追溯**）/ `grace_then_kill`（先宽限再 `TerminateJobObject`）/ `reap`/`close`；后代枚举走 Toolhelp 快照。`stopctl` 的强制停止优先走它（`via="job"`），`taskkill` 只作退路 |
| `attackround.py` | F 的**一轮真推理**形态（`draft/39` §3.16）：四种产物 `reduction`/`proof`/`counterexample_request`/`dead_end`（**没有 `no_change`**）、策略工具箱（每轮必填方法与理由）、#5 缝的两条合法出口（写出来 / 声明成前提）、花钱前的确定性闸门（I9）、缺陷继承（I11）、超预算的 `too_large`（I16） |
| `statusreport.py` | M 的**状态报告**（`draft/39` §4）：`collect()` **只读**四类读数（台账增量 / 交接链 / 在飞与卡点 / 拒绝与超时），`render_status_markdown()` 渲染成人读四节，`write_status_report()` 落 `out/report/STATUS-<ts>.{md,json}` —— 用户侧入口是 `agentflow status-report`（零模型调用、不打断任何循环；不是去问 M 一句）。板项行的"状态"投影不在本文件里（见下一行） |
| `boardrows.py` | **板项行的状态投影**（D12，2026-11-09 从 `statusreport.py` 整段搬出来）：`tasks` 表里 `kind` 非空那一行的 `status` 恒为 `pending`（类型标记，不是"还没收口"），真正的收口状态在 `item_state` / `item_close` ⇒ `tasks_row_reading` 按三档投影（板项已收口 / 板项还开着 / 代理行照旧 `<status>/<outcome>`），三个 `BOARD_ITEM_*` 常量是那三档的措辞。两个调用方（`statusreport._hint_of` 与 `webui.readers` 的 `TaskRow.status_reading`）必须是同一处口径 —— `statusreport.tasks_row_reading` 按名字回引本模块 |
| `statusreading.py` | 状态报告里**产物畸形**那一格的接线与措辞（MALFORM 路，2026-11-21 从 `statusreport.py` 搬出，只为把那一个文件拉回 800 行线内）：`wellformed_reading()` 惰性转发 `wellformed.workspace_reading`（只读、零模型调用、不改盘），`wellformed_line()` 把三态渲染成人读一行（`info` 不进「要处置」那个数）。两个入口（`statusreport.collect` / `render_status_markdown`）都只按名转发它 —— 畸形被看见，但不构成任何闸门（业主口径：畸形要看得见，而不是再拦一道） |
| `wellformed/__init__.py` | **产物畸形统一判据**（MALFORM 路，2026-11-21；原来那份 2057 行的单文件按产物类型拆成包）：`check_workspace` / `check_kind` / `RULES` / `Finding` 的对外面在这里汇总，13 类产物各一个规则模块（`signs` / `literature` / `relations` / `statements` / `candidates` / `tasks` / `ledger` / `sessions` / `manuscripts` / `proofs` / `acceptance` / `artifacts` / `roster`），类框架（`states` / `predicates` / `registry` / `reader` / `driver`）各自独立。规则登记靠 `__init__` 一次性导入全部规则模块 —— 少导入一个，那一类就一条规则都没接上，而输出上与「规则存在」完全一样 |
| `verifications.py` | 验证者 **V** 的证明级审校台账（`draft/39` §3.21）：`verifications/<命题号>.jsonl` 追加式一行一次审校（三态结论 `成立/有毛病/看不出来`、`defect_step`、逐条 findings 带步号、输入证明 sha）；`cold_start_prompt()` 是纯函数（签名里没有 store/conductor/registry ⇒ 冷启动是结构性质）；`signs_bit3()`/`bit3_payload()` 决定并产出五元位第 3 位的凭据。D3 批 1（2026-11-09，只读、零行为翻转）新增缺陷类别读数：`fault_kind_of()`（`kind` ∈ `math` / `procedural` / `style` / `contract`；`report_gap` 不是 kind，落在 `cause` 上；老行按 `legacy_math_evidence` / `legacy_shape` / `legacy_default` 推定；新老行按 `secretary_judge` 里有没有 `fault_kind` 这个键区分）、`is_a_vote()`（D268 的 `sign_reading.votes` 唯一允许数的行局部谓词，只看 `kind==""`，带 report_gap 的 clean 行照常算票）、`vote_reading()`（人读的 why）；配套只读 CLI `scripts/verify_audit.py`（票数 / report_gap / legacy_* / clean→fault 四张表，不写盘） |
| `vreviews.py` | **V 稿**（SG1，2026-11-16；VX1 同日补两道真缺陷）：秘书判「有毛病」时给被审者（F / E / B）的审阅报告 —— 审的是哪份稿（族 + 号 + sha）/ 有毛病 / findings 与理由；落 `verifications/reviews/` 目录（一份审阅报告 + 一份追加式索引；号源 = 索引 max 与盘上 `v-review-<号>.md` **两边取大** + 1，到 `MAX_ID` 受控抛 `ReviewIdExhausted`，幂等键 = 台账锚点；写临界区 = 进程内 `threading.Lock` + `<索引>.lock` 一把 `FileLock`，取号在锁内），交付 = `conductor.open_item` 的 notice（不要求 ack）。判据 `tests/test_sg1_v_review_and_auto_sign.py`、`tests/test_v_review_ids_are_not_reused.py` |
| `proofreport.py` | **形式化困难的受控汇报形态**（业主 2026-10-22 晚的协作面裁定）：**只有 L→B 一跳**，落点是既有的 `agent_message` 收件箱（`agent_loop.send_message` 写 / `read_messages` 读），本模块只把"这一条汇报说的是什么"压成受控形态 —— `FAILURE_TYPES`（失败类型词表）/ `SEVERITIES`（`normal` 与 `research` 两档，**是 L 的建议读数不是闸**：`research` = 路线可能不成立 ⇒ B 该派 D；B 自己判）/ `SUGGESTIONS`（失败类型 → B 该补什么）/ `payload` / `violations` / `deliver`。自由文本没法被下游按类分派，而"漏了一步"与"命题本身不对"该做的事完全不同。**B→D 那一跳不在这里**：它走 `summon` 形状派 D（`specs/b.py` 的 `PROOF_CHANNEL` 第⑥步）；改前那套"研究请求"消息形态与 `AgentB.escalate_proof_research` 入口已于 2026-11-20 退场（判据 `tests/test_proofchan_upgrade_is_the_summon_path.py`） |
| `secretary.py` | **「秘书」**：每个智能体自带的随员（`draft/53` v3 定位 · `draft/55` 接口规范 · `draft/54 §2`）。它**不是一个同级角色**：不占 `schema.ROLES`、不加注册工具、不改权限面声明 ⇒ 一个计数都不变。四条职责（格式与内容优化 / 委派评估 / 委托加工 / 闭环提醒）+ 手稿通道的增改查（`handoff_add`/`handoff_revise`/`handoff_query`）+ **命题写入代理**（`wash_statement`/`record_statement`，业主 2026-10-09：B 交内容、秘书落盘——洗格式 / 拿编号 / 查重 / 改表四件，写集只有 `statements` 与 `dependencies`）+ **名册**（S1k，业主 2026-10-19/20：「名册 = 父 + 子 + 绝对编号」）：落点 `out/roster/<父编号>.jsonl`（append-only，`_fold_roster` 折叠 `add`/`bind`/`retire`/`keep_alive`，另有 `<父编号>-index.jsonl` 对照表与 `<父编号>-retired.jsonl` 销号名单），`roster_view` / `parent_of` 答"我的父是谁、我的子是谁"（行里带绝对编号 `task_id` 与名册名 `name`），`brief_source` 记简介是父给的原话（`parent`）还是秘书代写（`secretary`）；两条实质红线（格式补不全、或加工后发现实质缺陷）走 `negotiate()`（≤2 轮）+ 台账留痕 —— **它从不替本体表态**（"委托秘书洗一遍格式"是**两段式**：`wash_proposed` 请示 ⇒ 父用 `accept_proposal`/`reject_proposal` 定） |
| `evidencebits.py` | 命题的**五元证据位**与派生等级（`draft/39` §3.14）：哪位角色欠哪一位（数值验证/有证明/审过/形式化通过/正式审查）、`na` 与"还没做"分得开的四态、等级**机械派生**（数值封顶在"强猜想"）、引用命题凭文献代号进第 2+3 位、作废四条缺一不可。另加**位 ⇒ 台账的映射**（`BIT_LEDGERS`：哪一位去哪张表查；`bit_evidence_gaps`：位上说有、表里要查得到）——业主 2026-10-09 点名的那一条。纯函数层：不读盘、不写盘，读入口是 `bits_from_row()`（收工门的 `reviewed_proof_rows` 与状态报告都走它） |
| `quoteverify.py` | 引文校验：引文级回验（禁改区） |
| `quoteevidence.py` | 引文回验的**证据叶子**（D1 的落点）：`verify_quote_evidence` 用禁改区那一个 `quoteverify.check_quote` 判，再把 `quote_mode` / `quote_span` / `quote_reason` / `quote_call_sha256` 逐栏落到命题行上 —— 改前 8 条命题写着"逐字回验通过"而三栏全是空串（核了哪一段、在第几页、花没花模型钱一条都读不出来）。判决本身仍只有 `quoteverify` 一份，本模块补的是"调动方"那一半 |
| `refvocab.py` | **受控引用词表的唯一真身**（D10 B1，2026-11-09，纯模块零 `agentflow` 依赖）：`parse_ref` 只判形状（命名空间 / 地址 / legacy），`ref_problem` / `ref_reading` 在工作区根下判存在性，三态 `ok` / `legacy_ok` / `missing` / `unchecked` / `bad` / `ambiguous` 不许折平。改前 refs 有四套写法（`manuscripts.OBJECT_REFS` / `schema.CITATION_PREFIXES` / `depsection.CARRIED_KEYS` / 提示词），同一个字符串在两张表里结论相反（`doc:` 在 citations 合法、在 refs 非法）—— 真机已因此丢过一整份交接。判据 `tests/test_ref_vocabulary_is_one_table.py`。2026-11-09 拆成两个模块（repo survey 的 `>800 行` 软判据，不抬基线）：**本文件只留解析与存在性**（`parse_ref` / `ref_reading` / `explain`），词表与号形在下一行 |
| `refspecs.py` | **受控引用词表的规格那一半**（2026-11-09 从 `refvocab.py` 整段搬出来，纯数据、零读盘、零 `agentflow` 依赖）：三态/受控码词表（`STATE_*` / `CODE_*`）、三类目标（`KIND_*`）、`RefSpec` 与唯一词表 `REF_NAMESPACES` / `REF_SPECS`、手稿族名与文件名正则、以及"一个号有几种写法"（`_id_forms` / `_anchor_forms` / `_manuscript_from_name`）。`refvocab` 按名字回引它，`refvocab.parse_ref` / `refvocab.REF_SPECS` 等公开名照旧可用（re-export，不是第二份实现） |
| `dedup.py` | 判重：文献 / 概念 / 关系（禁改区） |
| `experiment_methods.py` | E 收得下的三种计算法（`numeric` / `symbolic` / `exhaustive_search`）的唯一来源 `COMPUTATIONAL_METHODS`：动作面 `specs/e.py` 与工具面 `verify.run_experiment` 的 `method.enum` 都从它取（`formal` 不在这里 —— 形式化归 L，`schema.EXPERIMENT_METHODS` 仍含它）。中立模块、不属于任何 `agent_*` 包：常量先落地，`specs/e.py` 才不会与 `agent_e/_support.py` 成环 |

### 第 5 层 · 循环面（模型自己决定调什么）

| 文件 | 是什么 |
|---|---|
| `agent_loop.py` | LLM 驱动的角色循环：模型决定调哪个工具、唤起谁、给谁留言，框架负责执行与留痕 |
| `reconnect.py` | **连接类失败的有界退避闸**（2026-11-03，从 DSH 的 `ClientBridgeLifecycle` 逐条移植）：`agent_loop._ask_step_with_reconnect` 在 `judge_no_reply:<kind>`（"没连上"那一族）之后按 `cap = min(max, base * 2 ** attempt)` 在 `[cap/2, cap]` 里等一段再问同一轮 —— 单飞（`pending` 非 None 就不再排）、成功即归零（`connected`）、抖动可注入（`rng`）、总等待上限（`total_wait_sec`；超了就 `model_unreachable` 并说清"等过 N 秒"）；三个数走 `settings` 梯子（`AGENTFLOW_RECONNECT_*` / `reconnect.base_sec|max_sec|total_sec` / 默认 5·60·300），业务代码不写死。等待本身走 `clock.await_io`（真耗墙钟、进主时钟的账，不在账外的裸 `time.sleep`）。判据 `tests/test_reconnect_backoff.py` |
| `stepdispatch.py` | **一步一条的入口层**（角色无关的公共层；业主裁定「multi_call 应该让系统自动整理拆分」）：`catch_step_request` 先把"这一步模型要求做什么"整包接住，`StepRequest` / `StepItem` / `StepDispatch` 再拆成有序条目、交给循环逐条执行（每条走完整的准入 / 预算 / 记账），最后汇总成一份读数回给模型。改前的形态是解析层取 `tool_call_list[0]`、其余静默丢弃（真机三趟共 76 个多调用步、被丢 107 条）—— 本层就是那个缺口的落点 |
| `agent_prompts.py` | A–H + V（含 M）的前置提示词：身份、边界、政策、工具、伙伴、契约、三态、循环协议 |
| `agent_skills.py` | 各智能体的 skills（2026-11-22 业主裁定「skills 应该在系统内而非在工作区」）：目录 / 正文只有 `CATALOG` 一处定义，正文由 `index_block(role)` 随前置提示词渲染（不再落工作区）；`materialize` 只留作自检 / 导出，生产路径不调用；`validate()` 逐条核"动作真实存在且够得到、工具在该角色自己的面上、描述无歧义"（`draft/120` §②） |
| `llm.py` | 抽取层：`Extractor` 协议 + 离线基线 + 可插拔 `LLMExtractor` |
| `llmseam.py` | 统一的模型缝：一次模型调用 = 一条可审计的记录 |
| `judge.py` | LLM 判定的唯一缝协议 |
| `judges.py` | 语义判据的接入方式：注册表 + 三态 + 引用落地过滤 |
| `promptkit.py` | 提示词装配：有序段 + 变量 + 作用域遮蔽 + 动态上下文（快照那一类） |
| `promptstability.py` | **system 提示词的前缀稳定性**（2026-10-19/21）：静态 / 动态分离（`STEP_VOLATILE_FACTS` 登记表 + `SYSTEM_PLACEHOLDERS` 静态替身）、逐字节判据、缓存读数汇总 —— 上游前缀缓存要求前缀**逐字节相同**，而 system 过去每一步都在重算（`budget_left` 一变整条前缀作废）；登记表现已扩成"**跨 run 会变**"的事实，它们改在 user 消息里现读（判据 `tests/test_cross_run_prefix_is_reused.py`） |
| `cachectl.py` | **两档提示词缓存的用户面**（业主 2026-10-23）：`status()`（两档 × 四格：是否落地 / 是否新鲜 / 覆盖几个 / 缺谁，三态带理由）、`plan()`（要预热几个目标、预计花费、已新鲜可跳过）、`warm()`（真预热；发请求前先打印 key 来源与模型，不打印 key）、`fingerprint()` / `key_reading()`（`sha256(key)[:16]` + 模型 + `base_url`，换 key 后比出 `stale` 并点名受影响智能体）、`annotate_run()`（把指纹补进刚写下的那一趟读数）。渲染与新鲜度的唯一真身仍是 `scripts/warm_prompt_cache.py`（按路径加载），命令行 `agentflow cache status|warm` 与网页那两个按钮都从这里取数 |
| `persona.py` | 身份的两个具名槽位 + 唯一注册入口：部署那一份无条件注册、角色那一份靠同名遮蔽、`scope` 必填（学 DSH 的 `dsh-persona`；`draft/101` §3） |
| `instructions.py` | 工作区指令通道：AGENTS.md 一类文件的发现 / 去重 / maxBytes 降级 / 转义 / 追加式状态（学 DSH 的 `dsh-agent-instructions`；`draft/101` §4） |
| `contextbudget.py` | 上下文预算：压缩 / 剪枝 / spill |
| `tokenestimate.py` | 固定密度估值器（S-B/12-H：DSH 常数 + `chars_per_token` 配置项） |
| `tool_timeout.py` | 逐工具超时：协作式截止 + 一张限时表（S-E/12-D/12-G） |
| `fs_observation.py` | 文件"读后写"的观测闸门（S-A/9甲：没读过就不许改） |
| `autonomy.py` | 自主轮次 + 周期汇报 |

### 第 6 层 · 编排与接线面

| 文件 | 是什么 |
|---|---|
| `conductor.py` | 主控编队：把"一次召唤"做成可审计、可拒绝、可取消、可重建的台账行 |
| `clock.py` | **系统时钟**（D-53；业主原话「把时钟做成系统原生工具……时钟只有一个，依附于其上的计时进程可以很多」）：全系统唯一的取时口 —— `Reading`（墙钟 + 单调计数，三态 `ok`/`partial`/`unknown`）、`RealClock` / `FakeClock`、`Timer` / `TimerBook`（落盘在 `out/clock/` 下的那一个 state 文件），以及 `now` / `start_timer` / `start_alarm` / `cancel_timer` / `timers` / `due_timers` / `fire_due` / `record_wake` / `read_wakes` / `pending_wakes` / `consume_wakes` / `await_io` / `note_wait`。工具面在 `tools/clock_tools.py`，框架内部的每一处等待也进同一本账（判据 `tests/test_clock_governs_all_timed_work.py`）。2026-11-20 起它同时是**门面**：下面四个模块由它再导出，依赖方向单向（`clockbase` ← `clockrun` ← `clockevents` / `clockbookindex` ← `clock`） |
| `clockbase.py` | 时钟的**底座**（2026-11-20 从 `clock.py` 拆出，601 → 593 行）：状态词表与落盘位置（`READING_STATES` / `TIMER_STATES` / `STATE_REL` / `SCHEMA`）、时钟异常族、三态读数 `Reading` 与时间往返（`_iso` / `_parse_iso` / `human_sec` / `near_seconds`）、`parse_wait_for`、巡查文案常量、事件总线原语（`ObservedEvent` / `_EVENTS` / `_EVENT_LOCK`）。**它不 import 本包内任何时钟模块** —— 要看"三态纪律怎么落成代码"，从它读起 |
| `clockrun.py` | 时钟的**取时口与进程内簿记**（2026-11-20 从 `clock.py` 拆出）：`RealClock` / `_CLOCK` / `current` / `use` / `now` / `advance` / `state_path` / `process_started`、簿记容器 `_BOOKS` / `_PROGRAM_UNBOOKED` / `_RESOLVED_ROOTS` / `_PROBE_CALLS`、工作区与身份注入（`current_workspace` / `using_workspace` / `run_as`）、复位三条（`reset` / `reset_books` / `reset_programs`）、到点消息的唯一拼句 `due_message`。**可变量的全部读写点与它同处一个模块** —— 跨模块 `global` 只改本模块那一份（2026-11-20 踩过 split-brain，见 cff86fe6） |
| `clockevents.py` | 时钟的**观测窗与消账**（2026-11-20 从 `clock.py` 拆出）：`EVENT_BUFFER` / `_EVENT_SEQ` / `_event_seq` / `_event_hits`、`observe_event` / `observe_message` / `observe_work` / `observed_events` / `reset_observed_events`、挂机表 `_PARKED` 那一族、`_close_waiters_for_event`（事件落地就把在等它的计时器叫醒）与两份消账读数。`_EVENT_SEQ` 的两个赋值点与两个读点都在这里 |
| `clockbookindex.py` | 计时器簿记的**索引面**（2026-11-20 从 `clock.py` 抽出，混入类 `_BookIndexMixin`）：堆 / 热集 / 到点读法 / 对账（`_heap_due` / `pop_due` / `needs_full_scan` / `can_early_exit` / `mark_hot` …）共 24 个方法，加 `Periodic`（周期记录）与 `_target_key`。为什么是"抽混入"而不是"搬顶层块"：`Timer` / `TimerBook` / `book()` / `target_state()` 是运行期成环的整体，拆两个模块必有环 |
| `scheduler.py` | 调度：按写集互斥分波并发 |
| `host.py` | 主控接线：把 A–H 接到 `LocalBackend` |
| `runflow.py` | 端到端一条命令：给一个主题、一个美元上限，产出可复核的完整运行记录 |
| `pipeline.py` | 编排：把 A→B→C→D 串成可中断、可续跑、可审计的流水线 |
| `projects.py` | 项目工作区：一个项目一个文件夹，冷/热启动按"文件夹在不在"判定 |
| `locallib.py` | 把本地目录里的 PDF 灌进项目库（按内容 hash 幂等）；另含用户声明白名单 `RELIABLE-REFERENCES.json` 的读取/匹配（`read_declaration` / `is_declared` / `undeclared_workspace_books`）—— 非 dry 档只收「用户点名」的文件 |
| `seedinject.py` | 把历史真机下载的文献种子投进新工作区的**输入区 `reference/`**（`SEED-README.md` 也在里面；不进已登记书架 `library/`），绝不写 `data/literature.json`；开关默认关、幂等；另含书架卫生判据 `unregistered_library_files`（`library/` 里不得有未被 `literature` 行引用的文件）。README 写清正确收编链（`dry_run=True` 只发现 → `lit.stage_add` 建候选 → `text.extract`/`fs.read`/`lit.admit`/`lit.admit_all`）、「非 dry 档跳过判收、不要用」与用户声明白名单；种子包由 `scripts/seed_corpus.py` 生成与复算 |
| `cancellation.py` | 取消语义（四条纪律） |
| `faculty_checks.py` | 十项官能里"可机械判的那一半" |
| `deliver.py` | 交付前的判据闸门：逐项判据 + 机械半 → 结论、报告、派回去的工作项 |
| `closing.py` | 收工门（`draft/37` §16 P3）：**八格**各自一个三态读数（`closing.DEFAULT_CHECKS` 是权威清单）—— 无未裁决矛盾 / 承重结论有 T3 或已降档 / 报告九节齐全 / 没有还在等用户回答的问题 / 实质产出（`documents`/`relations`/`experiments`/`review_findings`/`statements` 至少一张非空）/ 验收表的机器可判行 / 产物台账与盘上一致（`ARTIFACTS.jsonl` 逐条重算）/ 待入库文献表已清空（`literature_pending`：全表没有 `pending`、当前委托每一行都带 `cleared_at`；Q1 业主口径「清空待入库文献表及文献 ⇒ 真正收工」）。**工具 `conductor.closing` 与 CLI `agentflow closing` 都调 `closing.check_closing`（同一份实现、两个入口）**；`unknown` 不是通过。论文那一格（回执里的 `tex_sha256` 与盘上那份 `main.tex` 的摘要对得上；没有 `main.tex` ⇒ 不适用，回执读不到 ⇒ 没查成）已退出这门（业主裁定：出不出 paper 由 M 判断时机）：它落 `readings["delivery"]["bodies"]["paper"]`，不进 `status` / `machine_pass` |
| `reviewaccept.py` | 审稿场景的**内容级**验收（`draft/37` §17.3）：报告九节且每栏有读数 / 定理台账每条有完整假设与出处页码 / 三态分支落盘可查 / 在成本上限内 / 每跳留下可读输入。**判据与辅助读数分栏** —— `sha`/页数/锚/行数那五种"容易拿到"的读数照原样给出，但**一个都不参与 `passed`** |
| `migrate_concepts.py` | `concepts` 并进 `statements` 的折叠内核与**迁移计划**（`draft/97` §10/§14/§15.2）：`plan_migration`（计划 = 折叠 + 关系改号 + 逐条落账 + 边界读数，真跑的那一笔照抄它）、`counter_alloc`（确定性发号替身，让预演与真跑的号逐条对得上）、`ledger_lines`（改号台账的行形状：`out/` 下那份 `migrate-map` 记录）、`fold_concepts` / `remap_concept_ids`（内核：概念号走同一分配器重发、定义待补标记、别名带过）。纯函数，不碰盘 |
| `conceptrows.py` | 并表**过渡期**概念行的唯一读写口（`draft/97` §10.3）：写的时候新标准（`statements`）先写、老表（`concepts`）照旧镜像且**两处同号**；读的时候合成一个视图（新标准优先，逐行标 `via="statements"/"legacy"`）；`legacy_present` 三态（表已退役而老文件还在 ⇒ `stale_file` 点名）；四个计数分开给（`merged` / `legacy_only` / `definition_only_in_legacy` / `statements`）—— 有了它，读侧可以一个一个搬到新标准，而"两边不同步"永远看得见 |
| `paperledger.py` | S1q **正文重建**（`draft/97` §9.5 + §16.1）：台账里的定理搬进论文正文时，逐字（①）、重写论文号（②）、带 `stmt:` 引用（③）、映射落 `dependencies`（④，字段组合照 §9.5 —— 只挂**手稿**那一端，"四选一"是硬闸），以及 `check_paper_ledger` 的五条判据（逐字 / 引用在 / 映射唯一 / **两个方向都判**：正文有而映射缺、映射有而正文没有、`\ref` 悬空 / 论文里不许引 `doc:`）。正文排版仍归人/模型 —— 这一层只判"搬进来的对不对得上台账" |
| `papermapping.py` | **论文对应表**（业主 2026-10-22）：G 写正文之前先有这张表、H 依据它逐行核，三个落点一份内容（论文包里的 `MAPPING.json` 是唯一真身，`MAPPING.md` 与 `mapping-appendix.tex` 都由它渲染）。逐行给 `kind` / `label` / `env_no` / `ledger_id` / `proof_no` / `file`（包内相对路径）/ `citation_loc` / `lean_file` 这些格的口径与校验；`write_mapping` 是唯一写口（"手写第二份"在结构上不可能发生），`sync_markdown` 是改了 json 之后唯一合法的修法；论文里只印 `mapping-appendix.tex` 这一张表（2026-12-18 L6 单表整合：`proof-manuscripts` 第二渲染器已删），`write_appendix` 同时落固定 `ai-disclosure.tex` 并把 `\input{mapping-appendix}`、`\input{ai-disclosure}` 两条补进正文（2026-12-18 L5）。数值实验定理那一行另有 `numeric_evidence` / `exhaustion_note` 两格（业主 2026-10-23，E-1）：那一行的 `file` 是程序的相对仓库路径，判据见 `numerictheorem.py` |
| `numericproof.py` | **穷举 proof 与"有数值实验支持"的分界**（业主 2026-10-23，E-1）：`exhaustion_problems`（搜索空间 + 布尔 `exhaustive` + ②③）、`compose_proof_column` / `parse_proof_column`（证明栏三段：`程序：` / `程序设计：` / `穷举论证：`）、`is_signed_exhaustion`（V 签字、E 作 ②③）、`sign_experiment`（写侧升档）、`filing_problems`（B 的入库闸：own_result 的 proof 不许自签）、`formal_slot`（"形式化"那一格：数值实验定理填程序、理论定理填 `.lean`） |
| `exhaustionreport.py` | **E 那两块读数的落盘**（业主 2026-10-23）：`compose_report` / `write_report` 把 ②③ 落成一份读数（落点由 `exhaustionreport.report_relpath` 算：按实验号分目录；三块标题、文件名与署名都是固定字面量，抬头写 `exp:` 编号），`read_report` / `blocks_of` / `disk_problems` 是"这份读数在不在、三块齐不齐"的唯一实现，`review` 是读稿人视角的逐条判据（搜索空间数字与代码里的循环/参数对不对得上、对称性理由成不成立） |
| `numerictheorem.py` | **数值实验定理怎么读**（业主 2026-10-23，E-1 的 G 侧）：三块与署名的记号（取自 `exhaustionreport` 与 `numericproof`，不另抄一份）、`blocks_missing`（"三块齐全"的唯一判定）、`corpus_problems`（E 那份读数在不在、缺哪一块、有没有那条 `exp:` 编号）、`program_state`（证明栏那份程序在不在盘上）、`citation_present`（正文那一段有没有指回 E 的读数）、以及那一组拦门的问题类别 `NUMERIC_KINDS`（接线在 `papermapping.ALL_PROBLEM_KINDS`） |
| `researchbase.py` | **G 能依赖的研究成果池**（业主 2026-10-28 逐字：「G写论文时能依赖的只有系统侧的研究成果…如果产出不足不可杜撰，应上报父代理要求扩大研究面」）：`research_base` 读一次 `statements`，三态回答 `ready` / `insufficient` / `unreadable`（读不到**不**等于"没有成果"）。算"成果"的判据只有两条：`proof_text` 非空（B 收进来的证明正文）或 `quote_verified is True`（逐字引文回验通过）—— 只登记了标题的命题行不算。顺着它们往外看的是"B 有引用记录"的那一侧：`source_lit_id`（文献）与 `doc_id`（手稿）。闸门在 `tools/doc_tools.py::_doc_write_mapping`（成文门，`kind=no_evidence_chain` / `ledger_unreadable`，**一个字节都不写**）；判据 `tests/test_g_cannot_write_a_paper_on_an_empty_research_base.py` |

### 第 7 层 · 质量与产物面

| 文件 | 是什么 |
|---|---|
| `evidence.py` | 证据层：先检索、再逐字回验 —— 每条结论都落在某段真实原文上 |
| `researchpending.py` | 534 | 把「研究还没做完」读成一份可判的清单（批 M96，2026-11-06）：概念面缺（`concept_missing`，动作对象是 B 不是 C：概念行只由 B 经 `Secretary.write_concept_row` 写，C 的动作面只产 `AnalysisReport`）/ 有确定性结论却没命题（`candidate_unfiled`）/ 命题未签（`statements_unsigned`）/ 已登记未送审的稿（`manuscript_unsigned`，INV7 第 ⑤ 条：复用 `agent_f.pending` 的同一份扫描，逐份点名稿路径 + sha + 等待时长；2026-11-18 起覆盖 F / E / B 三族的产出者，产出者从台账 `producer` 字段读、缺台账行才退回稿族；与 `statements_unsigned` 分开量 —— 那量命题台账行，这量盘上的稿）/ 已签未收录 / 开着的题 / 无稿 —— 七档里每档都只读既有台账（零模型），`conductor.patrol` 的异常清单与 M 的挂机判据共用同一份 | M 原来「板上没活就挂机等 20 分钟」会把研究停在这里：D 交出可核验结论后没人立命题；INV7 里还多一格：F 的稿已登记、V 签没到，而 M 的读数只有 `statements_unsigned=0`（E / B 的稿同理）。这张清单是那一步的判据来源 |
| `artifacts.py` | 产物登记：谁在哪个路径产出了什么 |
| `depsection.py` | **F 手稿依赖段的唯一解析点 + 引用档位的唯一判据**（业主 2026-10-24：「作者只写内容，登记由收方读稿产生」）：`SECTION_HEADING` 那一节按三列表格（路径号不进稿，第四列只在老盘材料里读回）读成 `dependencies`（`used_by="stmt:<命题号>#pN"` + `path_group` + `source_stmt_id`），`citation_levels` / `citation_level_allowed` 是引用档位本身，`read_manuscript` 按命题号找 F 的手稿。`## 证明` 那一格是**三态**（2026-11-09，D4）：`proof_body` 严格（缺节 ⇒ 空串，不再退到 `## 依赖` / 整份全文）、`proof_body_reading` 给 `present` / `absent`、`read_proof_body` 多一个文件侧的 `unreadable`；只有"入参本来就是一段无标题证明正文"的两处（`read_manuscript` 按正文认稿的指纹、`proofregistry.proof_sha`）才走显式命名的 `proof_body_or_whole`（返回值带 `fell_back=True`）。2026-11-10 切节口径（真机 DCT 彩排）：`SECTION_TITLES`（手稿"节"的标题闭集）/ `heading_level`（行首 `#` 的个数）/ `is_section_heading`（这一行是不是一节）三格是唯一来源 —— `## 证明` 到下一个同级且是手稿一节的标题（或更高级标题）为止，`## 记号与约定` 这类同级自由小标题与 `###` 小标题留作正文；`manuscriptintake` 与 `proofregistry` 的切节都从这三格取同一份口径（判据 `tests/test_proof_body_is_three_state.py`）。F 自己不写依赖台账、也没有写台账的工具；`secretary`、B 的入库、D 的汇报、F 的手稿四处都读这一份（与 V 读 F 的手稿再签字同构） |
| `papercompile.py` | 把智能体写好的 `out/package/main.tex` 编成 `main.pdf`，并写框架自己的编译回执：判"这份 PDF 是不是盘上这份 tex 编的"（`receipt_matches_tex`） |
| `litread.py` | 文献本地字节的**唯一解析点**（2026-11-05 加）：`resolve_literature_path` 按「先 library 基准、再 workspace 基准」两处解析并存下 `path_base` 读数（同一个 `literature.path` 曾被两个坐标系读，真机上出现过 `library/library/…` 的 file_missing）；`fulltext_tier` / `with_fulltext` 是 `download.fulltext` 三档（ok / no_text_layer / no_fulltext）的**唯一写点与清除点** |
| `modelgw.py` | 模型网关：全仓唯一读 API key 的地方 |
| `modelclient.py` | 把 `modelgw` 适配成抽取层要的 `.complete(prompt) -> str` |
| `modelcost.py` | 模型花销入账适配器 |
| `tokenmeter.py` | token / 花销记账（`usage_ledger` 的唯一写入方）：**硬约束只剩钱那一轴**（2026-10-15 撤掉 token 预算，token 只是读数），重试也计入 |
| `tokenmeter_cache.py` | token / 花销记账（`usage_ledger` 的唯一写入方）：**硬约束只剩钱那一轴**（79-10-15 撤掉 token 预算，token 只是读数），重试也计入 |
| `providers.py` | 文献检索 provider 层（禁改区） |
| `fetch.py` | 下载层：流式下载、原子落盘、限速重试、镜像回退 |
| `extract.py` | 文本抽取层：`extract_text(path) -> DocumentText`（禁改区） |
| `extractbudget.py` | **B 抽取面的协作式预算**（2026-11-24，真机 lp-ball-21）：`Budget` / `BudgetStop` / `make_budget` / `note_progress` / `stamp_step_beat` / `stop_reading` —— 到点在安全点（块 / 页边界）停、已完成的产物原样交回；进度落会话事件与步轨迹（`conductor.step_beats` 只读后者），缺省 240 秒、显式 0 才是无限。判据 `tests/test_b_run_once_stops_at_its_budget.py` |
| `formalgw.py` | Lean 形式化验证后端 |
| `textutil.py` | 文本规范化、相似度、slug、页码解析 |
| `errorstats.py` | **按角色 × 类目的「错误动作计数」**（业主口径逐字在模块 docstring：统计"被各种判据拦下或被秘书拦下"的行为，按角色细分多类）：只读事件流与会话记录，一份都不写（不建表、不改行、不追加事件、不落报告）；`ERROR_CATEGORIES` / `CODE_TABLE`（码→类目→`file:line` 出处）/ `primary_code`（一条记录只算一次的主码规则）/ `error_action_stats`（三态 `checked` + `state` + `reason`）/ `render_text` / `stats_json`。人看 `agentflow stats errors`，程序看 `as_dict()` |
| `readouts.py` | **四个只读读数的统一外层**（`draft/145`，业主 2026-10-24 的 B/F 两格）：`errors_readout` / `flow_readout` / `cost_readout` / `gates_readout` 共用同一个外层五键（`checked` / `state` / `reason` / `data` / `problems`）—— 同一份口径同时供 CLI 与网页读，"没读到"不折成 0。判据 `tests/test_readouts_are_the_single_shape.py` |
| `dispatchpolicy.py` | **D 派活文本的机械判据**（块乙，业主 2026-11-08 逐字：「那条猜想只是参考意见，D不能直接把自己的猜想登记到命题台账，也不能命令E或F必须把它做出来，这只是研究方向参考」）：`d_dispatch_records` 从 `sessions/*.jsonl` 的 `agent_step` 事件里取 D 真的交给 E/F 的那一段（`role="D"`、`shape="summon"` 的 `payload`，三态 `checked`）；`dispatch_text_problems` 判两半 —— ① 派活文本里出现 D 自己登记的某条 `conjecture_id`（`conj:NNNNNN` 或裸 6 位，且那个号真在 `conjectures` 台账里）⇒ `violations` 逐条点名 sid / index / 猜想号；② 归属到某段派活文本的 `attack_plans`（`problem` 是那段文本的子串，或 `problem_key` 就是它给的值）同样点名；认不出归属的计划记 `self_authored_plans`、不算违规（F 自己想证不算 D 的命令）。只写研究方向（不提号）⇒ 绿；会话记录读不出来 ⇒ `checked=False`（没查成 ≠ 没有违规）。纯函数、不注册工具、零模型调用、不写盘；判据 `tests/test_d_gives_a_direction_not_a_conjecture_order.py` |
| `statementfission.py` | **形态读数：一条定理有没有被拆成多条独立命题**（D-54，只报不拦；业主 2026-10-24 在 `projects/sylow3` 看到同一条 Sylow 定理被登记成三条、第 2 份证明一份没用）：`suspected_splits` 用并查集把"表述不同、其实是同一条"的候选并起来，`describe` / `summary` 出人读读数；判重仍归 `secretary` 的 `_same_proposition_candidate`，本模块只出读数、不改台账 |
| `ledgerassets.py` | **台账资产读数**（2026-11-28 业主裁定：「M 有责任根据命题台账的资产情况设定研究方向派人研究，直至认为资产足够再派 G 成文」）：`ledger_assets(store, root)` 逐条给出命题行的 `kind` / 有无稿 / 有无签（按（稿路径, 正文 sha）认，索引搬用 `closing._signed_manuscript_index`，本模块不写第二份认签判据）/ 等级，并与「论文计划要写什么」对照（`asset_basis_of` 读 M 自己写在 `out/report/` 下的成文依据 `ASSET-BASIS`，`paper_plan` 读它 + 论文包里的论文对应表 `MAPPING.json` 并给两向差集）。**只给资产与缺口、不给结论**（没有 `ready` / `sufficient` 这类键 —— 「够不够」是 M 的判断），三态：`statements` / 签台账 / 论文计划任一处读不到 ⇒ `checked=false` + `gaps` 里一条对应码，绝不折成「没有缺口」。挂载点是 `conductor.state` 的 `ledger_assets` 那一格（M 的读数面）。判据 `tests/test_m_asset_reading.py`、`tests/test_m_dispatch_asset_basis.py` |

**仓库根还有四处不属于 `src/`，但改代码时会碰到**：
`agentflow/tests/`（判据）、`agentflow/tools/`（发布门）、`agentflow/scripts/`（lint 与 FC-27 门）、
`agentflow/docs/`（角色规格 `ROLE-SPECS.md`、提案 `draft/archive-docs/PROPOSALS.md`、治理 `NOAI-GOVERNANCE.md`）。

### §1.1 2026-11-20 拆出 / 新建的 67 个模块（新模块在这里有位置）

> 这些是 2026-11-20（`5d28929c` 收口检查点）从三个超大文件里**逐字搬出**的模块：
> `clock.py` → 12 个 `clock*`（第 6 层 · 编排面）、`secretary.py` → 36 个 `secretary_*`
> （第 4 层 · 公共零件）、`verifications.py` → 18 个 `v_*`（第 4 层 · V 的台账零件）。
> 宿主文件仍在原层当门面（`clock.py` / `secretary.py` / `verifications.py`），对外名字
> 一个字没改；搬出的块逐字未动，等价性各自在 `temp/` 的对应目录里可复算。
> **行数一律现算**：这张表的行与 §3 同形，`tests/test_reading_map.py` 的 §3 行数判据
> 顺带盯着它们 —— 手抄的数不许漂。
> 表末另有一行 `refusalfault.py`：它是同日 **GUARDFIX** 路**新建**的（不是从大文件里搬出来的），
> 职责是"一次拒绝的回执该说什么"，所以落在第 3 层 · 工具面；行数同样现算。

| 模块 | 行数 | 一句话职责 | 它在哪一层 |
|---|---:|---|---|
| `clockcost.py` | 160 | 到点判定的成本读数：最近一拍花了多少、下一拍该在多少秒后醒 | 第 6 层 · 时钟零件（`clock.py` 拆出） |
| `clockfire.py` | 791 | 到点那一整层：`_DUE_HANDLER` / `fire_due` / 投递 / 周期补拍 / 成本读数 / 假时钟 | 第 6 层 · 时钟零件（`clock.py` 拆出；2026-11-29 收口 I 把 `_rearm_deferred` 搬到 `clockrearm.py`，825 → 796） |
| `clockmem.py` | 396 | 计时器 / 闹钟 / 周期巡查的申请面：起表、补目的、取消、读清单 | 第 6 层 · 时钟零件（`clock.py` 拆出） |
| `clockpatrol.py` | 454 | 巡查文案与异常清单：`patrol_*` 那一整层 | 第 6 层 · 时钟零件（`clock.py` 拆出） |
| `clockprobe.py` | 148 | 「等谁」的探针与判定：把外部读口折成三态的那一层 | 第 6 层 · 时钟零件（`clock.py` 拆出） |
| `clockprogram.py` | 463 | 程序计时器：起程序、挂 pid、收口、读程序账、`program_span` 上下文 | 第 6 层 · 时钟零件（`clock.py` 拆出） |
| `clockpublic.py` | 180 | 公开面清单：`clock.__all__` 的那 150 个名字 | 第 6 层 · 时钟零件（`clock.py` 拆出） |
| `clockstop.py` | 537 | 停程序那一层：探活、两刀（温和 / 强制）、收口、唤醒等它的人 | 第 6 层 · 时钟零件（`clock.py` 拆出） |
| `clocktimer.py` | 797 | 计时器与簿记的环核：`Timer` / `TimerBook` / `book()` / `target_state()` | 第 6 层 · 时钟零件（`clock.py` 拆出） |
| `clockwaitany.py` | 513 | `wait_any` 与交差账：等任意计时器返回的意图账 + 交接（handoff）的读写 | 第 6 层 · 时钟零件（`clock.py` 拆出） |
| `clockwaits.py` | 723 | 等待账（`out/clock/` 下那一个 waits 文件）与两把普查：原始等待 / 起进程 | 第 6 层 · 时钟零件（`clock.py` 拆出） |
| `clockwakes.py` | 611 | 唤醒标记与兜底计时器（lifeline）：到点之后「叫醒谁」的那一层 | 第 6 层 · 时钟零件（`clock.py` 拆出） |
| `secretary_addressing.py` | 575 | 秘书的寻址与父子计数（U08 前半） | 第 4 层 · 秘书零件（`secretary.py` 拆出） |
| `secretary_axes.py` | 316 | 秘书的四本判定旁支台账：append / rows / of / path（U30） | 第 4 层 · 秘书零件（`secretary.py` 拆出） |
| `secretary_axis.py` | 237 | 秘书的行轴与活口（唯一判据，U08 尾段） | 第 4 层 · 秘书零件（`secretary.py` 拆出） |
| `secretary_concept.py` | 663 | 秘书的概念行：一个概念一行（U24） | 第 4 层 · 秘书零件（`secretary.py` 拆出） |
| `secretary_decl.py` | 144 | 秘书的共享声明面：命题 / 档位 / 证明 / 概念几个轴共用的键与形状 | 第 4 层 · 秘书零件（`secretary.py` 拆出） |
| `secretary_deps.py` | 791 | 秘书的依赖面：不少一环（U23） | 第 4 层 · 秘书零件（`secretary.py` 拆出） |
| `pendingheal.py` | 88 | 假 pending / 假 block 自愈：`item_state=done` 而 status 未 done 的板项行统一补终态（stopctl 与起跑共用） | 第 4 层 · 收口/板项零件 |
| `secretary_evidence.py` | 800 | 秘书的证据升档与正文签闸（U22 证据侧） | 第 4 层 · 秘书零件（`secretary.py` 拆出） |
| `secretary_handoff.py` | 730 | 秘书的交接稿与稿通道（U11） | 第 4 层 · 秘书零件（`secretary.py` 拆出） |
| `secretary_identity.py` | 683 | 秘书的命题同一性判定：判不了不许新建 / 合并（U21 前半） | 第 4 层 · 秘书零件（`secretary.py` 拆出） |
| `secretary_identity_side.py` | 500 | 秘书的挑词、形态闸与修稿同一性（U21 后半） | 第 4 层 · 秘书零件（`secretary.py` 拆出） |
| `secretary_inbox.py` | 482 | 秘书的收件箱与闭环提醒：两栏不混（U10+U28+U29） | 第 4 层 · 秘书零件（`secretary.py` 拆出） |
| `secretary_judge.py` | 612 | 秘书的判断内核：一次模型判断的整条链（U15+U14） | 第 4 层 · 秘书零件（`secretary.py` 拆出） |
| `secretary_label.py` | 192 | 秘书的标签洗：内部工作名 → 名字（U20） | 第 4 层 · 秘书零件（`secretary.py` 拆出） |
| `secretary_ledger.py` | 428 | 秘书的台账底座：落点、追加口、发号、名册写临界区（U01+U02+U03） | 第 4 层 · 秘书零件（`secretary.py` 拆出） |
| `secretary_merge.py` | 794 | 秘书的并进在册：同一命题 / 第 N 份证明（U22 合并侧） | 第 4 层 · 秘书零件（`secretary.py` 拆出） |
| `secretary_outbound.py` | 751 | 秘书的发件口：不替本体表态（U17） | 第 4 层 · 秘书零件（`secretary.py` 拆出） |
| `secretary_port.py` | 53 | 秘书的装配口：造一名 `Secretary` 只经这一处（混入模块那一侧） | 第 4 层 · 秘书零件（`secretary.py` 拆出） |
| `secretary_prompts.py` | 364 | 秘书的判断提示词：system 段逐字节稳定（U16） | 第 4 层 · 秘书零件（`secretary.py` 拆出） |
| `secretary_proofkind.py` | 343 | 秘书的同种证明判定（U22 证明种侧） | 第 4 层 · 秘书零件（`secretary.py` 拆出） |
| `secretary_relay.py` | 286 | 秘书的转发链：正文只在链尾（U12） | 第 4 层 · 秘书零件（`secretary.py` 拆出） |
| `secretary_retire.py` | 597 | 秘书的销号：静默闸 + 级联 + 台账落终态（U09） | 第 4 层 · 秘书零件（`secretary.py` 拆出） |
| `secretary_roster_read.py` | 668 | 秘书的名册读侧与视图：事件流折叠与三态读数（U04） | 第 4 层 · 秘书零件（`secretary.py` 拆出） |
| `secretary_roster_write.py` | 771 | 秘书的名册写口与名字身份（U06+U05） | 第 4 层 · 秘书零件（`secretary.py` 拆出） |
| `secretary_session.py` | 303 | 秘书的实例台账读写：一实例一片（U13） | 第 4 层 · 秘书零件（`secretary.py` 拆出） |
| `secretary_sign.py` | 787 | 秘书的签：决定 ≠ 落地（U26） | 第 4 层 · 秘书零件（`secretary.py` 拆出） |
| `secretary_statement.py` | 593 | 秘书的登记外壳与形状闸（U22 外壳） | 第 4 层 · 秘书零件（`secretary.py` 拆出） |
| `secretary_statement_meta.py` | 712 | 秘书的元数据改写与两个新终态（U22 元数据侧） | 第 4 层 · 秘书零件（`secretary.py` 拆出） |
| `secretary_statement_tx.py` | 800 | 秘书的登记事务：一笔全落或一字节不落（U22 事务侧） | 第 4 层 · 秘书零件（`secretary.py` 拆出） |
| `secretary_surface.py` | 489 | 秘书的读写面池：一槽一主（U07） | 第 4 层 · 秘书零件（`secretary.py` 拆出） |
| `secretary_tier_judge.py` | 607 | 秘书的档位判据：力气读数 + 指路（U25 前半） | 第 4 层 · 秘书零件（`secretary.py` 拆出） |
| `secretary_tier_ledger.py` | 800 | 秘书的档位读侧：折叠与三态（U25 中段） | 第 4 层 · 秘书零件（`secretary.py` 拆出） |
| `secretary_tier_record.py` | 280 | 秘书的档位落行：一个路径一行（U25 后半） | 第 4 层 · 秘书零件（`secretary.py` 拆出） |
| `secretary_time.py` | 61 | 秘书台账的时间戳口径（U29） | 第 4 层 · 秘书零件（`secretary.py` 拆出） |
| `secretary_vacant.py` | 265 | 秘书的空号替换：四样一起换（U22 空号侧） | 第 4 层 · 秘书零件（`secretary.py` 拆出） |
| `secretary_vocab.py` | 493 | 秘书的受控词表：一个词只有一个定义（U15/U17/U18/U25/U26 等单元的常量） | 第 4 层 · 秘书零件（`secretary.py` 拆出） |
| `secretary_wash.py` | 776 | 秘书的两段式洗 / 请示 / 确认（U18+U19+U23 洗侧） | 第 4 层 · 秘书零件（`secretary.py` 拆出） |
| `v_citation.py` | 333 | 引用核实：V 核 F 在 `dependencies` 上登记的引用，够不够格被引 | 第 4 层 · V 的台账零件（`verifications.py` 拆出） |
| `v_defect.py` | 665 | 缺陷分类与投票（纯读） | 第 4 层 · V 的台账零件（`verifications.py` 拆出） |
| `v_evidence.py` | 175 | 证据同一性：同一份读数只算一份 | 第 4 层 · V 的台账零件（`verifications.py` 拆出） |
| `v_gap_read.py` | 791 | 凭据缺口读数（pending / 短回路）；pending 那一支的实现半在 `v_gap_pending.py`，这里末尾回引 | 第 4 层 · V 的台账零件（`verifications.py` 拆出） |
| `v_grades.py` | 282 | 等级反算（apply 才写盘） | 第 4 层 · V 的台账零件（`verifications.py` 拆出） |
| `v_ledger_write.py` | 705 | 台账写口：追加 + 可撤回 | 第 4 层 · V 的台账零件（`verifications.py` 拆出） |
| `v_paths.py` | 396 | 台账路径 + 证明号 / 哈希 / 判词解析 | 第 4 层 · V 的台账零件（`verifications.py` 拆出） |
| `v_pending_read.py` | 682 | pending 读侧：哪一行算那一签 | 第 4 层 · V 的台账零件（`verifications.py` 拆出） |
| `v_pending_write.py` | 404 | pending 写口：两层锁 + 跨文件发号 | 第 4 层 · V 的台账零件（`verifications.py` 拆出） |
| `v_prompt.py` | 428 | 冷启动提示词：只有对象，没有句柄 | 第 4 层 · V 的台账零件（`verifications.py` 拆出） |
| `v_rowread.py` | 751 | 行轴与签资格：轴只由秘书给 | 第 4 层 · V 的台账零件（`verifications.py` 拆出） |
| `v_selftest.py` | 102 | 自检 | 第 4 层 · V 的台账零件（`verifications.py` 拆出） |
| `v_sign.py` | 639 | 签落位：台账与 statements 同一次写 | 第 4 层 · V 的台账零件（`verifications.py` 拆出） |
| `v_sign_flip.py` | 800 | 签落位：翻位 / 降级 / 义务 | 第 4 层 · V 的台账零件（`verifications.py` 拆出） |
| `v_standing.py` | 796 | 第 3 位读数：签的是哪一份 | 第 4 层 · V 的台账零件（`verifications.py` 拆出） |
| `v_streak.py` | 723 | 连续票与打回：同一份正文才算数 | 第 4 层 · V 的台账零件（`verifications.py` 拆出） |
| `v_surface.py` | 169 | 被引面：一份证明手稿引到的命题（号 / 标签 / 一行正文 / 等级 / F 的原话），纯函数、不含任何证明全文 | 第 4 层 · V 的审查面（`tools/verify_tools.py` 的 `verify.cited_surface` 只做路径闸、读盘与读台账；审计 `temp/audit-ghv/REPORT.md` §2.3 的 ②） |
| `v_unverified.py` | 476 | 未审命题：在册 / pending 两路 | 第 4 层 · V 的台账零件（`verifications.py` 拆出） |
| `v_vocab.py` | 475 | 词表与常量 | 第 4 层 · V 的台账零件（`verifications.py` 拆出） |
| `refusalfault.py` | 413 | 拒信必须说真话：框架内部错误的分档、落库事实、诊断不丢、审计痕迹 | 第 3 层 · 工具面（GUARDFIX 新建；`tools/attack_tools.py` 的 `_guard` 与 `agent_f/step.py` 两处共用） |
| `shared_policy.py` | 159 | 三条共用政策（时钟 / 看直接下级 / 撤板项）的唯一渲染来源；正文真身仍在 `specs/*.py`，本模块只把同一段取出来印一次 | 第 4 层 · 公共零件（`agent_prompts` 的 `SHARED_POLICY` 段；判据 `tests/test_shared_policy_blocks_are_rendered_once.py`） |
| `read_usage.py` | 296 | 28 件 △ 里读数 / 自查 / 写口的用法唯一渲染来源（什么时候用 · 落到哪 · 被什么拒；同组只留一个主入口） | 第 3 层 · 工具面（`agent_prompts` 的 `READ_USAGE` 段，受众从 `registry.for_role` 现算） |

### §1.2 2026-11-21 新建的两个模块（新模块在这里有位置）

> 这两件是 2026-11-21 两路（SYSGUARD / SYSRESIDUE）**新建**的，不是从大文件里搬出来的；
> 行数一律现算 —— 这张表的行与 §3 同形，`tests/test_reading_map.py` 的行数判据顺带盯着它们。

| 模块 | 行数 | 一句话职责 | 它在哪一层 |
|---|---:|---|---|
| `sysguard.py` | 216 | 系统自动产物的写点读数形状（`refused` / `derived` / `unchecked`，读不到不折成 ok）：写点拒了或补了要在世界里留得下痕迹，且不当门 | 第 7 层 · 质量与产物面（SYSGUARD 新建；`sysresidue` 与各写口共用同一形状） |
| `sysresidue.py` | 440 | SYSGUARD 剩下四处写点的校验：`literature.processed` / `optimized_by_proof` / `runs.spend` 自报对账 / `dedup_key` 三写点 —— 写点自己判（受控拒或同处补值），不靠读侧宽容 | 第 7 层 · 质量与产物面（SYSRESIDUE 新建） |

### §1.3 2026-11-22 新建 / 拆出的两个模块（新模块在这里有位置）

> 这两件都是 2026-11-22 落到 `src/agentflow/` 顶层的：`eguard.py` 由 B2f **新建**、
> `sessionnames.py` 由 B2b-2 从 `sessions.py` **拆出**（判据：`tests/test_reading_map.py`
> 的"每个模块都要在图里有位置"，以及 `tests/test_release_all.py` 的顶层模块注册表）。
> `sessionnames.py` 那一行的 70 行是**现盘量于 2026-11-22 17:35**（该文件 16:25 之后未再动）；
> `eguard.py` 的 160 行是**现盘量于 2026-11-23 03:3x**（B2f 15:24 建行时是 150；B2f 17:33
> 的最后一改之后复量，与表行一致 —— 原先那一格"待时"已收口）。

| 模块 | 行数 | 一句话职责 | 它在哪一层 |
|---|---:|---|---|
| `eguard.py` | 161 | 实验脚本的数据目录守卫（B2f 路）：`sys.addaudithook` 拦写 `data/` 的 `open` 与 `os.rename`/`os.replace`/`os.remove`/`os.unlink`；读放行、解析失败放行、`install` 幂等 | 第 6 层 · 编排与接线面（由 `_experiment_guard/sitecustomize.py` 在实验子进程装；理由见 `docs/GUARDS.md` §4） |
| `sessionnames.py` | 108 | 会话号的写法与落点（`sessions/` 目录、`<sid>.jsonl` 文件名）：写侧只认 ISO 一种写法（`session_id` / `session_path`），旧紧凑名只**点名**不读（`is_legacy_sid` / `legacy_session_files`）—— "旧布局"是读数，不折成"盘上没有这个文件" | 第 1 层 · 数据面（B2b-2 从 `sessions.py` 拆出：读侧只往它要「号长什么样、文件在哪」，事件 / 索引 / 锁仍归 `sessions.py`） |

### §1.4 2026-11-22 拆出 / 新建的四个模块（新模块在这里有位置）

> 这四件都是 2026-11-22 落到 `src/agentflow/` 顶层的：`attackledger.py`（从 `refvocab.py` 搬出）、
> `statussteps.py`（从 `statusreport.py` 搬出）、`texcorpus.py`（从 `texaudit.py` 搬出）三件是
> 为把宿主文件拉回 800 行软基线而**逐字搬出**的（宿主文件在原位按名字回引，公开名照旧可读）；
> `toolface.py` 是业主同日「角色只需要知道工具能干什么、怎么用」那条指令**新建**的渲染口径。
> 行数一律现算 —— 这张表的行与 §3 同形，`tests/test_reading_map.py` 的行数判据顺带盯着它们。

| 模块 | 行数 | 一句话职责 | 它在哪一层 |
|---|---:|---|---|
| `attackledger.py` | 259 | F 的攻坚台账（`work/F/attack-<plan_id>.md`）在 `attack_plans` 里的回指读数：认族（路径 / 计划号）与"台账认不认它"的纯函数判定；`refvocab` 与 `manuscriptretire.attack_ledger_of` 两个读侧共用同一份 | 第 4 层 · 角色面（`refvocab.py` 拆出，体量软基线不抬；与 `refspecs.py` 同族） |
| `statussteps.py` | 102 | 状态报告的「下一步」派生（`_next_steps` 的真身）：把 `collect` 的读数折成"哪张表 0 行 / 哪一格没查成 / 哪一轮没交产物"的具体空格，纯函数、零模型 | 第 4 层 · 角色面（`statusreport.py` 拆出；后者在原位按名字回引） |
| `texcorpus.py` | 324 | `texaudit` 的读盘与展开层：`_read_text` / `_rel` / `_Corpus` —— 把 `main.tex` 递归 `\input` 展开成带文件与起始行号的片段，"读不成"如实记 `problems`、不拿空串冒充空文件 | 第 3 层 · 工具面（`texaudit.py` 拆出；判据仍是 `tests/test_texaudit.py`） |
| `toolface.py` | 144 | 工具面的三段（能力 / 场景 / 案例）唯一渲染口径：三段都不许出现实现细节，字数上限与固定标签只在这里定义一次 | 第 3 层 · 工具面（新建；`tools/base.py` / `agent_prompts.tools_lines` / `llmseam.build_tool_face` 三层共用） |

### §1.5 2026-11-29 收口 E 拆出的七个模块（新模块在这里有位置）

> 这七件都是**从越过 800 行软基线的宿主里逐字搬出**的实现半（业主铁律：不许抬基线），
> 不是新能力、也不是新层级。宿主在原位按名字回引，`dir(宿主)` 的公开面一个字没变；
> 同一笔里七个越过 200 行的函数也各自抽了一块成局部纯函数（`agent_loop.closing_machine_gate`
> → `_closing_machine_verdict`、`agent_loop._do_summon` → `_carry_roster_reading`、
> `conductor.ack_items` → `_ack_pre_checks`、`papermapping.load_bearing_gaps` →
> `_load_bearing_why`、`secretary_handoff.record_manuscript_dependency_face` →
> `_dependency_path_group`、`tools/verify_tools.register` → `_cited_surface_of`、
> `vsigns._recomputable` → `_recomputable_legacy`）。行数一律现算（2026-11-29 05:5x）——
> 这张表的行与 §3 同形，`tests/test_reading_map.py` 的行数判据顺带盯着它们。

| 模块 | 行数 | 一句话职责 | 它在哪一层 |
|---|---:|---|---|
| `cancellation_token.py` | 701 | 取消令牌本体：`CancelRequested` / `CancelReason` / `CancelToken` / `CANCEL_CODES` / `CANCEL_BY_VALUES` / `detail_of` —— 入口只留 ContextVar 读写口与 `run_cancellable` | 第 2 层 · 编排零件（`cancellation.py` 329 行拆出；宿主按名字回引） |
| `manuscriptintake_text.py` | 69 | 手稿切节的五个纯函数：`_normalise` / `_section` / `_head_lines` / `_span` / `_sha` | 第 4 层 · B 的抽取零件（`manuscriptintake.py` 761 行拆出） |
| `proofversions.py` | 87 | 登记条目的版本段与证明号：`render_version` / `_versions_block` / `_legacy_proof_no_of` / `_VERSION_SEP` | 第 5 层 · 稿面（`proofregistry.py` 787 行拆出） |
| `secretary_reach.py` | 92 | 能力面的闭包判定 `reach_fit`：被派人连同出边伙伴做不做得到 | 第 4 层 · 秘书零件（`secretary_outbound.py` 751 行拆出） |
| `secretary_signreply.py` | 85 | V 回复那一问的写侧四格 `v_reply_fault_reading`：`decision` / `defect_kind` / `report_gap` → `axis` / `fault_kind` / `fault_cause` / `report_gap` | 第 4 层 · 秘书零件（`secretary_sign.py` 778 行拆出） |
| `sign_rows.py` | 177 | 签计数的行词汇与空壳：`row_call` / `row_pass` / `row_sha` / `fault_stands` / `mechanical_judgment` / `ticket` / `_out` 等 | 第 4 层 · V 的计数零件（`sign_counting.py` 696 行拆出） |
| `sign_rounds.py` | 133 | 送审轮数：同一份稿、同一份正文（稿路径 + 正文 sha）送过几次、每一轮什么性质（`submission_rounds`，纯读；签不签仍只看 `sign_counting` 的秘书断言计数） | 第 4 层 · V 的计数零件（`sign_counting.py` 696 行拆出） |
| `v_defect_prior.py` | 368 | V 判词的复用与派活前预判：`previous_judgment` / `findings_fingerprint` / `statement_id_in_dispatch` / `dispatch_precheck` | 第 4 层 · V 的台账零件（`v_defect.py` 733 行拆出） |

### §1.6 2026-11-29 收口 I 拆出的一个模块（新模块在这里有位置）

> 从越过 800 行软基线的宿主里逐字搬出的实现半（业主铁律：不许抬基线），不是新能力、
> 也不是新层级。宿主在原导入处按名字回引，`dir(宿主)` 的公开面一个字没变；
> 行数现算（2026-11-29 10:5x）—— 与 §3 同形，`tests/test_reading_map.py` 的行数判据
> 顺带盯着这一行。

| 模块 | 行数 | 一句话职责 | 它在哪一层 |
|---|---:|---|---|
| `clockrearm.py` | 58 | 延后重挂 `_rearm_deferred`：全表对账清完热表之后，把「到点了但没投成」的那几条逐条 `mark_hot` 放回热表（与堆路径同一处置） | 第 6 层 · 时钟零件（`clockfire.py` 796 行拆出；宿主按名字回引） |

### §1.7 2026-11-30 经验继承的模块（新模块在这里有位置）

> 业主 2026-11-30 的需求：空工作区初始化时可选择一个现有工作区，把它**被台账引用**的
> 文献库 / 命题台账 / 手稿 / 程序复制过来，剔除未被引的手稿与其它文件。`inherit` 几件是
> 这一层新能力（不是拆分）；`v_defect_faultkind.py` 是从顶在 800 行软基线上的
> `v_defect.py` 逐字搬出的实现半（宿主末尾按名字回引，公开面不变）。行数现算
> （2026-12-02，多源追加与筛选口径落地后重算）—— 与 §3 同形，
> `tests/test_reading_map.py` 的行数判据顺带盯着这些行。

| 模块 | 行数 | 一句话职责 | 它在哪一层 |
|---|---:|---|---|
| `inherit.py` | 300 | 经验继承的入口与编排：`inherit_workspace` 按引用闭包把源工作区里被台账引用的文献 / 命题 / 手稿 / 程序复制进空工作区；追加注册（多源）与筛选口径都在这里编排，细节在实现半 | 第 1 层 · 数据面（2026-11-30 新建；判据 `tests/test_inherit_multi_source.py` 等） |
| `inherit_assets.py` | 206 | 逐族资产清点读数 `on_disk / cited / signed / uncited`（给 M 的 `conductor.state` 用；三态：读不到给 null，不折成 0） | 第 1 层 · 数据面（`inherit` 的实现半） |
| `inherit_closure.py` | 800 | 引用闭包：从台账的路径格与编号格出发决定哪些文件要复制（只读）；`_read_tables` / `_build_closure` 拆开，供"筛选之后的行"复用同一段闭包；留存 proof 实验行的 V 凭据显式随行 | 第 1 层 · 数据面（`inherit` 的实现半） |
| `inherit_filter.py` | 799 | 继承的筛选口径（唯一入口）：只继承有真 V 签的命题（问 `vsigns.sign_reading`）；refuted / 猜想 / 假 V 签占位各有拒因；非命题行随行；拒因落进继承台账；实验行筛选由 `inherit_experiment_filter` 接入 | 第 1 层 · 数据面（2026-12-02 新建；判据 `tests/test_inherit_multi_source.py`） |
| `inherit_proofpaths.py` | 179 | 命题证明路径口径：`keep_signed_proof_paths` 只保留自己的已签路径与手稿（state=signed；现行 signed_other_copy 保留），剔除 unsigned/借签/读不成路径；剩余 proof_no 重编 1..N 并同步 proofs / proof_history / reviewed_by / _grade_recomputed | 第 1 层 · 数据面（2026-12-19 新建；判据 `tests/test_inherit_keeps_only_signed_proof_paths.py`） |
| `inherit_experiment_filter.py` | 387 | 实验行筛选：非 formal 的 proof 只认 `exhaustion_backing.state == signed`，formal 按 `verifier_output` 非空，cross_check / heuristic 照旧；V 凭据显式随行；悬空 `exp:` 引用裁剪与 `dangling_exp_refs` 读数 | 第 1 层 · 数据面（2026-12-15 新建；判据 `tests/test_inherit_proof_experiments_need_backing.py`） |
| `litrefs.py` | 176 | 依赖闭包里实际用到的在册文献（`cited_by` / `via`）：参考文献的唯一机器来源 |
| `signcarrier.py` | 107 | V 拿正文审出来的签：按 `## 证明` 正文在 `manuscripts/` 里现算载体（三态）|
| `inherit_land.py` | 789 | 落盘半：七张表的行重写、稿头签块改写、签凭据 / 复核台账的路径同步、签索引从侧文件重建、`counters` 写口与文件两阶段落盘；②③ 报告目录随实验重编号改路径 | 第 1 层 · 数据面（`inherit` 的实现半） |
| `inheritbaseline.py` | 549 | 继承基线（决策 11/12）：`inherit_baseline` 锚点落盘辅助（五表主键集 / 提交前旁支 / 失败回滚 / 已提交判定）+ 旧继承工作区一次性补录（`repair --backfill-inherit-baseline`，与重放共用预演） | 第 1 层 · 数据面（`inherit` 的实现半） |
| `inherit_renumber.py` | 774 | 族内压实重编号：先算 `{族: {旧号: 新号}}` 与 `rel_map`，文本 / 行的重写帮手（单趟替换，避免重编号链被连改两次）；`relations.concept_ids[]` 与组键 / 去重键同源重算 | 第 1 层 · 数据面（`inherit` 的实现半） |
| `inherit_preserve.py` | 119 | 继承的源号保护与旧引用审计：`preserve_manuscripts` / `preserve_tables` 保留源号并抬计数器、`stale_stmt_ref_collisions` 重编号碰撞受控拒、`proof_dep_text` 概念/定义只扫证明正文 | 第 1 层 · 数据面（`inherit` 的实现半） |
| `v_defect_faultkind.py` | 254 | 缺陷类别的读侧归类：`fault_kind_of` 与它要的形状谓词（从 `v_defect.py` 逐字搬出；宿主末尾按名字回引，公开面不变） | 第 4 层 · V 的台账零件（`v_defect.py` 733 行拆出） |

### §1.8 2026-11-30 收口补登的四个模块（新模块在这里有位置）

> 收口（登记缺口）开工时，`src/agentflow/` 顶层有三个模块从没过任何登记：`programmigrate.py` /
> `programpaths.py`（"程序命名六位编号"那一路）与 `statementrowcells.py`（"行内两格修复"那一路）——
> 顶层模块注册表、这张读图、以及"每个模块都要在图里有位置"那条判据，三处都没有它们的名字。
> `inherit_guard.py` 是并发 inherit 路卡在本路收口中间（2026-11-30 08:47 落盘、08:5x 仍在改）
> 新落的；同一形状（未登记）会让注册表那条判据红 ⇒ 一并在这里给位置，不替它写实现说明。
> 行数一律现算（与 §3 同形，`tests/test_reading_map.py` 的行数判据顺带盯着这四行；
> 收口判据 `tests/test_cleanup_registry_gaps.py` 钉住三个新模块必须有这一格）。

| 模块 | 行数 | 一句话职责 | 它在哪一层 |
|---|---:|---|---|
| `programpaths.py` | 540 | 程序文件命名的唯一实现：`exp_path` / `formal_path` / `steps_path` / `log_path` 拼 `code/exp/exp-<6位>.py`、`code/formal/formal-<6位>.lean`（带同号的 steps 对照文件与 `__p<n>` 后缀）、`out/exp-logs/exp-<6位>.log`；L 的 `formal` 号段在 `data/counters.json` 里发号（六位用尽受控抛错，不静默升位宽） | 第 1 层 · 数据面（`webui.readers` / `wellformed.naming` / `inherit` 三处读口共用这一份形状，不各拼一遍） |
| `programmigrate.py` | 430 | 程序命名迁移（`repair --fix-program-names`，幂等、缺省干跑）：旧描述式名 → 六位号形状，搬程序与日志、按同一张映射改七张表的路径格；两个阶段都先记 `undo`，任一步抛错按它搬回去 | 第 1 层 · 数据面（工作区级迁移动作，不是模型的动作；改台账路径格复用 `inherit_renumber.rewrite_obj`，不另写一份） |
| `statementrowcells.py` | 538 | `statements` 行内两格的自洽判据与修复（`repair --fix-proof-text` / `--fix-manuscript-id`）：`proof_text` 的正文 sha 对 `proof_sha256`、`manuscript_id` 对 `proof_no` 指向的那份稿的号（号从路径取）；两把尺（正文 sha / 整文件字节 sha）并列进读数，缺省干跑、`--apply` 一行一笔事务、修完逐格回读 | 第 1 层 · 数据面（两把尺都来自数据面；`v_vocab.PROOFS_KEY` 只是键名常量，不引入角色依赖） |
| `inherit_guard.py` | 511 | 经验继承的前置守卫（纯读）：`preflight` 三档 —— 空目标 / 非空但每一行都归到已登记来源（追加注册放行）/ 其余受控拒 `target_not_empty`；另逐表比 `schema_version`（不等 ⇒ `schema_version_mismatch`） | 第 1 层 · 数据面（要在 `inherit` 入口 import 它之前就能判；不写盘、不发号、不改一行） |

### §1.9 2026-12-09 补登的三个模块（新模块在这里有位置）

> 2026-12-09 的一批修复各落了一个新顶层模块（绝对编码归属 / 路径类拒信 / 读快照），
> 三处登记都没有跟着走：顶层模块注册表、这张读图、以及「每个模块都要在图里有位置」那条判据。
> 它们各自是**一个**语义入口（不是角色包里的零件），所以只能是顶层模块；行数一律现算。

| 模块 | 行数 | 一句话职责 | 它在哪一层 |
|---|---:|---|---|
| `ownership.py` | 223 | 产物归属的唯一入口（业主 2026-12-09 口径「凡是要识别产物归属哪个实例的地方都要用绝对编码」）：`same_bucket` / `row_cells` / `CODE_KEYS` —— 计划、待签稿、审校三处交接只比台账号，展示名与判据键分开 | 第 1 层 · 数据面（判据 `tests/test_identity_handovers_use_absolute_codes.py`） |
| `pathhints.py` | 114 | 路径类拒信共用的一行「盘上这一层现在有什么」：`nearest_existing` / `list_dir` —— 拒信给出可照抄的真实条目名，而不是只说「不存在」 | 第 1 层 · 数据面（拒信面；判据 `tests/test_e_script_hallucination_lists_the_program_dir.py`） |
| `readscope.py` | 88 | 一次调用内的读快照（`snapshot`）：同一次读里全工作区级的扫描只做一遍 —— `pending_reading` / `signed_table` / `pending_rows` 共用这一份，避免「230 份稿 × 86 份台账」的平方级重读 | 第 1 层 · 数据面（判据 `tests/test_m_research_reading_scans_each_ledger_once.py`） |

---

### §1.9 2026-11-30 从 `v_gap_read.py` 拆出的一个模块（新模块在这里有位置）

> `v_gap_read.py` 到 840 行，越过 800 行软基线（业主铁律：体量基线一格不许抬 ⇒ 只能拆）。
> 把"pending 台账认到签之后摊开读数"那一支两块**逐字搬出**；宿主末尾按名字回引，
> `verifications` 门面的公开面一个字不变。行数现算（与 §3 同形；
> `tests/test_reading_map.py` 的行数判据与 `tests/test_fixbase2_survey_closure_pins.py`
> 都盯着这两行）。

| 模块 | 行数 | 一句话职责 | 它在哪一层 |
|---|---:|---|---|
| `v_gap_pending.py` | 230 | 凭据缺口的 pending 实现半：`_gap_from_pending`（认到那一签之后摊开读数，含认领与票数口径）与 `_bit3_blockers`（签不住时逐条说清挡在哪）——从 `v_gap_read.py` 逐字搬出 | 第 4 层 · V 的台账零件（`v_gap_read.py` 拆出；`verifications` 门面再导出） |

---

### §1.10 2026-12-01 从四个越过 800 行的文件拆出的四个模块（新模块在这里有位置）

> `reviewaccept.py`（843）/ `attackround.py`（859）/ `bmanuscript.py`（872）/
> `agent_b/open_polish_copy.py`（876）四件都越过 800 行软基线（业主铁律：体量基线
> 一格不许抬 ⇒ 只能拆）。这四件都是**逐字搬出**的实现半，不是新能力、也不是新层级；
> 宿主末尾按名字回引，`dir(宿主)` 的公开面一个字没变。宿主拆后行数：
> 843 → 733 / 859 → 755 / 872 → 666 / 876 → 680。
> 行数一律现算（2026-12-01）—— 与 §3 同形，`tests/test_reading_map.py` 的行数判据
> 顺带盯着这四行。

| 模块 | 行数 | 一句话职责 | 它在哪一层 |
|---|---:|---|---|
| `reviewaccept_cost.py` | 167 | 审稿验收的「成本上限」实现半：会话事件里的花销读数与 `_c_cost`（账本 / 会话两头看的上限判据，含三态处置）——从 `reviewaccept.py` 逐字搬出 | 第 4 层 · 收工判据零件（`reviewaccept.py` 拆出；宿主末尾按名字回引） |
| `attackround_budget.py` | 137 | F 一轮推理的「预算与花钱前闸门」实现半：三句代价读数口径 + `pre_spend_gate`（I9）/ `budget_decision`（I16）/ `pick_parallel_routes`（第 6 条）——从 `attackround.py` 逐字搬出 | 第 4 层 · F 的推理零件（`attackround.py` 拆出；宿主末尾按名字回引） |
| `bmanuscript_read.py` | 249 | B 改写手稿的「来源稿与依赖面」纯读侧：`source_manuscript_reading` 的四种读数 / `dependency_rows` 与 `dependency_rows_param` / `header_reading` / 路径形状谓词——从 `bmanuscript.py` 逐字搬出 | 第 5 层 · 稿面零件（`bmanuscript.py` 拆出；只读、不写盘） |
| `open_polish_read.py` | 595 | B 优化副本来源记录的读侧：`_polish_tokens` 唯一解析口与三个读口（`polish_copies_of_statement` / `polish_source_reading` / `opened_polish_sources`）——从 `agent_b/open_polish_copy.py` 逐字搬出 | 第 4 层 · B 的优化零件（`agent_b/open_polish_copy.py` 拆出；只读 `tasks.artifacts` 与 `statements`） |

---

### §1.11 2026-12-02 收口机械路登记 / 拆出的四个模块（新模块在这里有位置）

> `writemenu.py` / `conceptusage.py` 是 2026-12-02 两条并行路新落的读数模块；
> `workspacereadme.py` 到 890 行，越过 800 行软基线（业主铁律：体量基线一格不许抬 ⇒
> 只能拆），文案表逐字搬进 `workspacereadme_text.py`，宿主只做渲染 / 自检 / 写盘
> （拆前 / 拆后同一工作区渲染的 README sha256 相同：`24e24f27…8ff7`）。
> 行数一律现算（2026-12-02）—— 与 §3 同形，`tests/test_reading_map.py` 的行数判据
> 顺带盯着这四行。

| 模块 | 行数 | 一句话职责 | 它在哪一层 |
|---|---:|---|---|
| `writemenu.py` | 466 | M 的行动菜单读数：`task_wants_paper` / `package_reading` / `write_menu` / `render_write_menu` —— 「派 G 成文」是不是下一步的默认动作、还缺什么才能收工（纯读，不注册工具、不写盘） | 第 6 层 · 编排与接线面（`agent_loop._write_menu_block` 每拍调；判据 `tests/test_m_write_menu_offers_dispatch_g.py`） |
| `conceptusage.py` | 169 | 零引用概念的收工读数：`orphan_ids` / `concept_usage` / `render_concept_block` —— `external_lit` 概念里没在 `dependencies` 两头（used_by / source_stmt_id）出现过的那一批（纯读） | 第 1 层 · 数据面（`agent_loop._concept_block` 每拍调；判据 `tests/test_b_orphan_concepts_are_named.py`） |
| `workspacereadme.py` | 565 | 工作区根 `README.md` 的现算与落盘：`build` / `check_references` / `link_problems` / `seed_workspace_readme` —— 系统清单里的每个路径逐条成文，写盘前按真身自检（表名 / 列名 / 论文包文件名） | 第 0 层 · 入口（`projects.ensure_initialized` / `startup.init_workspace` 共用；判据 `tests/test_workspace_readme_seed.py`） |
| `workspacereadme_text.py` | 369 | README 的文案表（`workspacereadme.py` 拆出）：`SYSTEM_NOTES` / `TABLE_PURPOSE` / `TABLE_WRITER` / `DIR_INTROS` / `RUNTIME_ROWS` / `ROOT_FILE_NOTES` 与 `Entry` / `RuntimeRow` 两个形状 —— 只放「写什么」，不读盘 | 第 0 层 · 入口（`workspacereadme.py` 拆出；宿主按名字回引） |

---

### §1.12 2026-12-02 另两条并行路新落的两个模块（新模块在这里有位置）

> `docstatus.py` 与 `litmd.py` 是同一天另外两条并行路新落的读数模块，开工时只登记进了
> 顶层模块表，读图里没有位置 —— 本轮（收口路 B，`#105b` 全量 32 red 的登记簇）按
> `tests/test_reading_map.py` 的失败信息补上这两行。两件都是**只读口径**：
> `docstatus.py` 把 `documents.status` 从"模型自己填一个值"改成"由三样事实推"，
> `litmd.py` 把论文包 `LIT.md` 的渲染 / 落盘 / 陈旧比对收成一处。
> 行数一律现算（2026-12-02）—— 与 §3 同形，`tests/test_reading_map.py` 的行数判据
> 顺带盯着这两行。

| 模块 | 行数 | 一句话职责 | 它在哪一层 |
|---|---:|---|---|
| `docstatus.py` | 198 | **`documents.status` 的唯一现算口径**（业主 2026-12-02 的 `finish` 范例）：`derive_document_status` 由三样事实（未关闭的 error findings / 当前正文版本有没有签 / 这一份审校是否被明确放弃）推出受控词表里的 `status` 与语义档 `state`（`STATES`：abandoned / open_findings / signed / not_signed / unreadable），`status_of` 是单行读口；三态纪律：读不到事实给 `None` 而不是"没通过"，也不许拿它改盘 | 第 4 层 · 角色面（H 的写口 `tools/review_tools._set_doc_status` 只把它的结论写进那一行；收工读侧是 `closing.document_status_reading`） |
| `litmd.py` | 183 | **论文包 `out/package/LIT.md` 的渲染 / 落盘 / 陈旧比对**：`render_lit_md` 按 `literature` 台账逐行现渲染（有 DOI 才写「含 DOI」、落盘哈希按行给），`write_lit_md` 是唯一写口（台账 0 行 / `out/package` 不在都不落空文件），`lit_md_reading` 给盘上那份与现渲染逐字一致的三态读数（present / drifted / missing） | 第 7 层 · 质量与产物面（`closing` 的收工读数调 `write_lit_md`；判据 `tests/test_lit_md_is_generated_from_the_literature_ledger.py`） |

### §1.13 2026-12-10 补登的模块（新模块在这里有位置）

> 2026-12-10 新落的顶层模块（两条修复命令 + V 的审法 / 趟数计划 + 派活闸拒的留痕）；行数现算。

| 模块 | 行数 | 一句话职责 | 它在哪一层 |
|---|---:|---|---|
| `proofhistoryrepair.py` | 610 | `proof_history[*].text` 按条目自己记的 sha 修回原字节（`repair --fix-proof-history`）：源历史 → 源稿 → 本工作区稿三路取回，候选必须用 `proofregistry.proof_sha` 算回条目 sha，找不到就记 `unrecoverable`；缺省干跑，`--apply` 先快照再一笔事务，写后逐条回读并记账 | 第 1 层 · 数据面（工作区级修复动作，不是模型的动作；取回口径与 `statementrowcells.py` 的两格修复同族） |
| `claimledgerrepair.py` | 403 | 「已认领、但编号台账没有覆盖行」的补记账（`repair --fix-claimed-ledger`）：按 pending 那一叠的每一票落 `verifications/<号>.jsonl` 行（不新判、不问模型、不动签块），票数走 `agent_v.core.claimed_sign_tickets`、写入走 `write_claimed_sign_rows`（与 V 那一支同一个函数）；缺省干跑，`--apply` 先快照再逐组写后回读并记账；没有可补的组记 `nothing_to_do` | 第 1 层 · 数据面（V 台账的离线修复动作；认领与编号台账是两个物理落点，缺一半时这条命令补那一半） |
| `reviewplan.py` | 290 | **V 按待审稿件的类型决定怎么审、审几趟**（业主 2026-12-10 裁定）：`kind_of_manuscript` 按稿路径分档（证明稿 / E 的穷举报告 / 同版副本 / 证伪稿，判不出给空串、不猜），`plan` / `plan_for_manuscript` 把「稿件类型 → 审法 + 计划趟数」变成可落盘的计划，`row_fields` 只写台账行那三个键（`manuscript_kind` / `review_mode` / `rounds_planned`）；读侧 `plan_of_row` / `standing_need` 只认 V 记下的计划，老行没有计划格 ⇒ `checked=False` / `unknown`，不拿外层常数 3 去猜；`decide_covering` 把「计划 3、实跑 1」记成 `holding` 并点名差额 | 第 4 层 · 角色面（写侧 `v_ledger_write.py` / `v_pending_write.py`，读侧 `sign_counting.py` / `v_standing.py` / `v_pending_read.py` 都只经它取计划；判据 `tests/test_v_plan_accounts_the_rounds_v_decided.py`） |
| `dispatchrefusals.py` | 128 | 闸拒的留痕流水（业主 2026-12-10「闸拒就不会出实例，不会出实例就不会进台账」）：`record` 只做一件事 —— 按父追加一行 `dispatch_refused` 到 `out/roster/refusals/dispatch/<父>.jsonl`（`owner` / `parent` / `by` / `role` / `action` / `reason` / `detail` / `input_key` / `instance` / `depth` / `at`），刻意没有 `task_id` 键（拒绝发生在取号之前，没有号可写）；写失败不改拒绝的结论 | 第 3 层 · 工具面（`Conductor._refuse` 的留痕承担者；与 `out/roster/refusals/*.jsonl` 那一叠「名册写口拒过的号」分目录，因为派活闸拒根本没有号；判据 `tests/test_a_gate_refusal_never_reaches_the_ledger.py`） |

### §1.14 2026-12-11 新落的模块（新模块在这里有位置）

> `tiernotapplicablerepair.py` 是 2026-12-11 新落的顶层模块（`repair --fix-tier-not-applicable`
> 的实现体），开工时只登记进了顶层模块表，读图里没有位置 —— 本轮按
> `tests/test_reading_map.py` 的失败信息补上这一行。行数现算（与 §3 同形）。

| 模块 | 行数 | 一句话职责 | 它在哪一层 |
|---|---:|---|---|
| `tiernotapplicablerepair.py` | 517 | `repair --fix-tier-not-applicable` 的实现体（缺省干跑、零模型调用）：给存量概念 / 定义行就地把「不适用」补进档位台账（`nontriviality`），只补缺行 / 缺 `applicable` 格，读不懂的行不硬补；`--apply` 先快照再一笔写，写后回读并记账 | 第 1 层 · 数据面（工作区级修复动作，不是模型的动作；与 `programmigrate.py` / `claimledgerrepair.py` 同族） |

### §1.15 2026-12-12 新落的九个模块（新模块在这里有位置）

> 2026-12-12 并行三路新落的顶层模块：记账攒批与兜底（`chargebatch.py` / `chargefallback.py`）、
> 表锁埋点（`locktrace.py`）、继承链读出与签者格（`inheritchain.py` / `inherit_signers.py`），
> 以及存量修复四条命令（`danglingquestionrepair.py` / `duplicatemarkrepair.py` /
> `voidedtaskbackfill.py` / `voidexperimentsrepair.py`）。开工时只落了模块，顶层登记表与
> 这张图都没跟上 —— 本轮按 `tests/test_release_all.py` 与 `tests/test_reading_map.py`
> 的失败读数补登。行数现算（与 §3 同形）。

| 模块 | 行数 | 一句话职责 | 它在哪一层 |
|---|---:|---|---|
| `chargebatch.py` | 286 | `tasks` 的 tokens/usd 回写攒批：账本行照旧一笔一落、攒的只有可重建的那一侧，读 `tasks` 之前先刷（`flush_pending`）；`merge_stats` 给「合并前 / 合并后」的读数，`AGENTFLOW_CHARGE_MERGE=off` 关掉合并 | 第 1 层 · 数据面（框架级记账，不是角色写点；`tokenmeter` 与 `conductor` 两处共用） |
| `chargefallback.py` | 423 | 记账失败的兜底三层：重试用尽 ⇒ 先在 `usage_ledger` 落一行带 `pending_writeback` 记号的账，连那一行都写不进去 ⇒ 追加一行到账外日志（`usage_pending` 那一份，自带私有锁），下一次 flush 用同一个 `idem_key` 补记、不重复扣费 | 第 1 层 · 数据面（`llmseam` 的记账主通道与 `modelcost` 的对账共用同一份兜底口径） |
| `locktrace.py` | 800 | 表锁取用的埋点与退避重试：每一次取/放锁进进程内聚合，只有慢等 / 慢持 / 超时 / 重入与显式 `flush()` 才落锁那一层目录下的 `locktrace` 流水；判死时 `describe_failure` 给出试了几次、等了多久、谁持着 | 第 1 层 · 数据面（`store.tx` 底下那一层；`store` 不能 import 角色包或工具包） |
| `inheritchain.py` | 83 | 继承链读出：沿继承台账的 `sources` 往上走，遇到没有事件日志的一代就不再往上（判不了不是「这一代没有撤销」）；只读、不写盘 | 第 1 层 · 数据面（两条修复命令共用的「去哪一份盘上找」） |
| `inherit_signers.py` | 772 | 继承落盘时把签者格改写成 `source-workspace:<源工作区名>`：演员标签与实例码移进 `inherit_origin`；另带 `repair --fix-inherited-signers` 的判定与快照 / 账 | 第 1 层 · 数据面（`inherit_land` 落盘与 `signercell` 读侧共用同一份写法） |
| `danglingquestionrepair.py` | 263 | `repair --fix-dangling-question-ref` 的实现体：把指向「没继承进来的表」的 `for_question_id` 清空，只清「非空且目标表里没有这个号」的那一格，旧值进快照与修复账（不丢） | 第 1 层 · 数据面（工作区级修复动作，不是任何角色的动作） |
| `duplicatemarkrepair.py` | 264 | `repair --mark-duplicate` 的实现体：把「同一引理登记了两遍」的那一条经秘书唯一白名单写口（`amend_statement_meta`，role=B）标成 `superseded`，只动 `status` / `quote_reason` 两格、不加 `duplicate_of` 指针 | 第 1 层 · 数据面（工作区级修复动作；写权限面仍由秘书的角色判据守） |
| `voidedtaskbackfill.py` | 439 | `repair --backfill-voided-by-task` 的实现体：给缺 `voided_by_task` 的 voided 行补撤销那一趟的台账号 —— 撤销时刻逐字相等才算同一次撤销，那一刻恰好一趟才写，0 或 ≥2 候选记 `unrepairable`（不猜） | 第 1 层 · 数据面（工作区级修复动作；读的是继承链上好几代的盘） |
| `voidexperimentsrepair.py` | 481 | `repair --void-experiments` 的实现体：按源会话流里 `verify.void_experiment` 的原话把「模型判过、撤销没落库」的实验行补落成 `voided`，理由码与那一句「为什么」逐字取原文；调用者身份取行上的 `owner_instance_code` | 第 1 层 · 数据面（工作区级修复动作；进的仍是 `experiments` 这张角色表，所以单独登记而不进角色写集） |

### §1.16 2026-12-13 收口批新落的两个模块（新模块在这里有位置）

> 2026-12-13 收口批新落的顶层模块：写权占用的释放（`manuscriptclaims.py`）与 pending 签的
> 存量载体修复（`signcarrierrepair.py`）。它们开工时只登记进了顶层模块表，这张图还没跟上 ——
> 本轮按 `tests/test_reading_map.py` 的失败读数补上这两行。行数现算（与 §3 同形）。

| 模块 | 行数 | 一句话职责 | 它在哪一层 |
|---|---:|---|---|
| `manuscriptclaims.py` | 304 | 写权占用的释放（D2）：`release_claims_for` 与 `claim_for_write` 同一把锁、同一份 `runs/` 下的占用登记（条目留墓碑 `released_at/by/why/task_id` + 释放审计台账），`effective_holder` 把墓碑读成 `mine` / `free`，另给 `write_claim_conflicts`；从 `manuscriptids` 原样再导出，拆出只为 `gt800` 基线不抬 | 第 2 层 · 声明面（与 `manuscriptids.py` 同一份占用登记文件的两件事；判据 `tests/test_f_manuscript_ids_are_its_own_source.py`） |
| `signcarrierrepair.py` | 662 | `repair --fix-pending-carrier` 的实现体（缺省 dry-run）：给 `verdict=成立` 而 `manuscript` 空的 pending 行按记录载体 / 唯一稿回填、只补这一格；多稿且记录不一致 / 零稿 / 无 sha 进 `unrepairable`，写前快照、写后逐行回读并落修复账 | 第 1 层 · 数据面（工作区级存量修复动作，不是模型的动作；V 没有 pending 写面，只能由运维面补 —— 与 `danglingquestionrepair.py` 那一批同族） |

### §1.17 2026-12-13 第二波治本新落的两个模块（新模块在这里有位置）

> 2026-12-13 第二波治本（业主：「系统要能自我修复所有病态」）新落的顶层模块：载体配对的
> 唯一判据（`v_carrier.py`）与继承的签凭据半（`inherit_vsigns.py`）。前者补的是「签钉的是
> 文件、同一份正文不是同一份稿」这条判据（短路口 / 病态口 / 撤签三处共用）；后者是从
> `inherit_land.py` 拆出的搬签半 —— 那份文件当时 798 行，再放三件事就越过 800 行软基线
> （业主铁律：一格不许抬），拆法与 §1.15 那一批 policy 拆法同源。行数现算（与 §3 同形）。

| 模块 | 行数 | 一句话职责 | 它在哪一层 |
|---|---:|---|---|
| `v_carrier.py` | 125 | 载体配对的唯一判据：`norm_rel` / `sign_carrier` / `row_carrier` / `pairing`（三态 `same` / `different` / `unknown`；不知道不等于「不同」，fail-closed）——签钉的是文件，同一份正文不是同一份稿 | 第 4 层 · V 的台账零件（`v_streak.sign_then_fault_scar` / `v_gap_read.issued_sign_short_circuit` / `vsigns.withdraw_sign_for_fault` 三处共用；判据 `tests/test_the_carrier_decides_the_pathology_pair.py`） |
| `inherit_vsigns.py` | 222 | 继承的签凭据：签文件的载体路径与字节 sha 重写、签者格盖章、以及源盘 fault 扫描（命中 ⇒ 目标签文件写 `known_defect`「待修」并保持撤签标记） | 第 1 层 · 数据面（`inherit_land` 的搬签半拆出；宿主留 `_rewrite_sign` 同名门面；判据 `tests/test_d_inherit_does_not_wash_a_faulted_sign.py`） |

### §1.18 2026-12-13 第三波治本新落的模块：启动自愈清扫

> 2026-12-13 第三波治本（业主：「系统有能力将所有病态自我修复」）：`start` / `--resume`
> 开局自动清四类存量病态。四类各自复用一条既有写口，这一层只负责「先快照、写后回读、
> 四类三态读数、幂等、记账」。行数现算（与 §3 同形）。

| 模块 | 行数 | 一句话职责 | 它在哪一层 |
|---|---:|---|---|
| `selfheal.py` | 800 | 启动自愈清扫：S1 死父未消项转交最近存活祖先（`Conductor.reparent_item` + 叫醒项）/ S2 终态占用**转交**同族活实例（`manuscripthandover.hand_over_claims_for`），没有同族活实例才标 `orphaned` 并开义务（不是静默释放）/ S3 缺陷补开修复义务（`obligations.ensure_fix_defect`）/ S4 空载体签（显式入口回填 `signcarrierrepair.repair_pending_carrier`；自动钩子只报告，记 `report_only` + 逐条 `planned`）；S2/S4 另带只读的 `adoptable` 一格（rel + 家族 + 正文 sha），S1–S3 逐条 `healed` / `unrepairable` / `nothing`（S2 另有 `orphaned`），写前快照、写后回读、`selfheal-ledger.jsonl`（工作区 `data/` 下）记账，第二遍不重复写 | 第 1 层 · 数据面（启动钩在 `agent_loop.run_role` 的 M 顶趟认下之后；人工入口 `repair --selfheal` 与 `start --selfheal`；判据 `tests/test_selfheal_sweep.py`） |
| `selfheal_concept.py` | 120 | 启动自愈 S5：继承依赖面里的未签概念（active 且 bits.reviewed 不为真）逐条开 `selfheal:concept-proof@<stmt>` 工作项给唯一 M 顶趟（kind=notice / expects=work，派 D/F 补良定义证明送 V）；每次启动都跑、幂等；dry-run 只读 | 第 1 层 · 数据面（启动钩在 `agent_loop.run_role` 的 M 顶趟认下之后；与 `selfheal.py` 共用三态读数；判据 `tests/test_selfheal_dispatches_unsigned_inherited_concepts.py`） |
| `staleboard.py` | 310 | 按盘上证据收口已失效的旧板项：orphan 稿已签、废弃命题的通知、已满足的收录义务；只认 detail 稿路径/命题号，不把 b-register 编号当命题；逐条给 reason/收口清单（不删 raw 行） | 第 1 层 · 数据面（`obligations.reconcile` 第 ⑧ 件调用；判据 `tests/test_stale_board_items_are_reconciled.py`） |

### §1.19 2026-12-13 责任链新落的两个模块（收工转交 / 活实例认领）

> 业主口径（逐字）：「真机上出现的那些问题是坏的，如果角色各自负责，不会出现无主的稿」
> 与「B 只能增加 B 稿进责任面，F 只能追加 F 稿进责任面等等，不能乱掉」。收工不再把稿
> 释放成无主，先转交给同族活实例；确实没有同族活实例才标 `orphaned` 并开义务。活实例
> 认领（`adopt_claim`）只在收到的任务确实需要时用。角色⇒族的唯一表在
> `manuscriptproducers.ROLE_FAMILIES`（全角色），`manuscriptopen.ROLE_FAMILIES` 是它
> 对 B/E/F 的投影。行数现算（与 §3 同形）。

| 模块 | 行数 | 一句话职责 | 它在哪一层 |
|---|---:|---|---|
| `manuscriptresponsibility.py` | 521 | 写权责任链的认领半：`adopt_claim`（合法 / 真实 / 同族 / 无活主四条在写口里判；记 `adopted_from` + `chain` + `runs/` 下的认领审计台账）/ `adoptable_readings`（S2/S4 的 `adoptable` 一格，只读）；与 `claim_for_write` 同一份占用登记、同一把锁 | 第 2 层 · 声明面（B/E/F 经 `manuscripts.adopt_claim` 用；判据 `tests/test_manuscript_responsibility_chain.py`） |
| `manuscripthandover.py` | 656 | 写权责任链的收工转交半：`hand_over_claims_for`（同族活实例唯一才转；写 `handed_over_from` + `chain` 并叫醒接盘者；没有同族活实例才标 `orphaned` 并开义务，跨族不许） | 第 1 层 · 数据面（`agent_loop._settle_items_at_exit` 与 `selfheal` 的 S2 共用；判据同上） |

### §1.20 2026-12-14 新落的模块：回合类型判据

> 2026-12-14 真机 `my-research-4`（只读取证）：「被唤醒」不再等于「监控回合」。那条判据
> 原先只是 `agent_loop._monitor_block` 里的一个布尔表达式，真机把它判错了一整回合 ——
> G7 的 `t-000559` 正在写论文正文，M 沿链下发的 `t-000560`（`input_key=relay@`）把它叫醒，
> 于是那一回合被开成监控回合，`monitor_turn_restricted` 把 `fs.edit` / `doc.paper_compile` /
> `doc.build_document` / `doc.write_mapping` 四件全拒（四件交付 0/4）。判据搬成独立顶层
> 模块，`autonomy` 的轮边界与循环读同一份。行数现算（与 §3 同形）。

| 模块 | 行数 | 一句话职责 | 它在哪一层 |
|---|---:|---|---|
| `workdemand.py` | 179 | 回合类型的唯一判据：`incoming_item_evidence` 给「这条投递要不要它干活」的证据串（`expects=work` / `kind=message` / `input_key=relay@`，纯通报回空串），`fresh_work_demand` 按 `FRESH_STEP_WINDOW` 只看最近几拍投到板上的项，`monitor_turn_verdict` 折成 `woke` / `monitor` / `checked` 三态读数（空表不等于没查成） | 第 5 层 · 循环面（`agent_loop._monitor_block` 与 `_open_item_rows` 读它；判据 `tests/test_wake_demands_work_is_an_execution_turn.py`） |

### §1.21 2026-12-14 新落的模块：V 判「有毛病」的穷举证明降档

> 2026-12-14 真机 `my-research-4`（只读复核）：28 条仍活着的老穷举行，V 已逐条判
> 「有毛病」，但 `verify.void_experiment` 因老行没有 `owner_instance_code`（或实例码
> 不是这一支的）0/28 受控拒。判据（行级归属）不放宽；这一步由框架按 V 的判词把
> `evidence_kind` 如实降成 cross_check。行数现算（与 §3 同形）。

| 模块 | 行数 | 一句话职责 | 它在哪一层 |
|---|---:|---|---|
| `defectiveexhaustionrepair.py` | 755 | `repair --downgrade-defective-exhaustion` / `--restore-defective-exhaustion` 的实现体（都缺省 dry-run）：降档按 `numericproof.exhaustion_backing` 逐条问 V 的台账（只把 V 判「有毛病」且仍活着的穷举证明行降成 `cross_check`，每行 `observations.evidence_downgrade` 留痕）；恢复只碰带降档留痕的行，用修复后的 `exhaustionreport.review` 重读它签的那份 `## 证明`（成立的回 proof 并标「已复审恢复」，仍判有毛病/材料不一致的保持降档）；两份各自写前快照、写后逐行回读、账追加一行 | 第 1 层 · 数据面（工作区级修复动作，不是模型的动作；与 `voidexperimentsrepair.py` / `signcarrierrepair.py` 同族） |

### §1.22 2026-12-15 新落的模块：H 的论文审校台账与判词送达

> 2026-12-15 业主裁定「G↔H 同型于 F↔V」：H 审的是论文正文本体，而 `documents.content_sha256`
> 不含正文字节 ⇒ 「H 审过哪一版」另有一把尺（论文正文 sha256）。逐轮审校台账落
> 工作区 `out/report/` 下的 H 逐轮审校台账（文件名以 h-review-ledger 开头），H 的判词由框架作为 `h-review@` notice 自动送达 G（与
> `h-resubmit@` 义务分开）；`closing` 读现行版三态按这一份。行数现算（与 §3 同形）。

| 模块 | 行数 | 一句话职责 | 它在哪一层 |
|---|---:|---|---|
| `hreviews.py` | 317 | H 的论文审校台账与判词送达：`record_round` / `read_rounds`（逐轮一行，三态 `checked` 不折平）、`current_paper`（tex 优先 / pdf 退路的现行正文 sha256）、`review_standing`（判词钉的是不是现行版：`unreviewed` / `current` / `stale` / `unknown`，老行显式标 `unpinned`）、`deliver_verdict`（判词作为 `h-review@` notice 交 G，幂等键带轮次） | 第 4 层 · 角色面（`review_tools._set_doc_status` / `obligations.record_h_verdict` / `closing` / `agent_loop` 共用；判据 `tests/test_h_review_loop_is_f_pair.py`） |
| `exhaustionrestorerepair.py` | 440 | `repair --restore-defective-exhaustion` 的实现体（`repair_restore_defective_exhaustion`）：按修复后的 V 会审把被误降成 cross_check 的穷举证明行恢复成 proof，并把重审判定落成一条可追溯的 V 台账行 | 第 4 层 · 系统面（`repair` 的 `--restore-defective-exhaustion` / `--relink-exhaustion-report`；与 `defectiveexhaustionrepair.py` 同族；判据 `tests/test_e_exhaustion_repair_lands_verdict.py` / `tests/test_e_exhaustion_report_relink.py`） |
| `exhaustionrelinkrepair.py` | 328 | `repair --relink-exhaustion-report` 的实现体（`repair_relink_exhaustion_report`）：E 改了报告之后，把行上记的报告 sha 重落到盘上当前版（只碰 E 穷举族、有 V 负判、盘上已换版的行） | 第 4 层 · 系统面（`repair` 的 `--restore-defective-exhaustion` / `--relink-exhaustion-report`；与 `defectiveexhaustionrepair.py` 同族；判据 `tests/test_e_exhaustion_repair_lands_verdict.py` / `tests/test_e_exhaustion_report_relink.py`） |

### §1.23 2026-12-20 新落的两个模块：G 的台账定义覆盖门 / 收口后旧链清理

> 2026-12-20 真机 `orientation-7` 取证：G 成文没用任何台账定义（12 行 MAPPING 全
> theorem/lemma、sec:def 无 definition 环境）；V fix-defect 在无活 F 时无人接（M→F
> 无直接边）、义务被旁路满足后旧 timer/F 不停。`definitioncoverage.py` 是 G 的写前
> 定义覆盖判据（定义必须来自 active 台账概念；缺定义让 G 召 D 生产）；`fixreap.py` 是
> 义务收口后的旁支清理（从 `conductor.py` 收口路径移出，避免改 FC-27 禁改区）。
> 行数现算（与 §3 同形）。

| 模块 | 行数 | 一句话职责 | 它在哪一层 |
|---|---:|---|---|
| `definitioncoverage.py` | 512 | 对应表的台账定义覆盖读数 + 写前门：definition 行须指向 active 的 `statements.kind=concept|definition` 行；被映射证明引用的概念须有 definition 行；非 active 引用 / 无效 definition 行 / 定义节 0 个 definition 环境都拦；拒信让 G `conductor.summon` D 去生产缺失定义（G 不得自造） | 第 2 层 · 声明/写作面（`papermapping.write_package` 写前调用；判据 `tests/test_mapping_requires_used_ledger_definitions.py`） |
| `fixreap.py` | 117 | 义务凭证据收口后的旁支清理：取消 reason 点名板项或 `wait_for` 指向 seen_by 子树的 pending 计时器，并对 fix-defect/fix-reopen/v-resubmit 的旧 seen_by 发当前轮 interrupt（不递归、不碰无关 timer） | 第 1 层 · 数据面（`obligations._close_by_evidence` 调；判据 `tests/test_closed_fix_obligation_cancels_stale_wait_timers.py`） |

---

## §2 想改什么 ⇒ 读哪几个文件（3 跳以内）

| 我想… | 先读（权威） | 再读（实现） | 判据 / 副作用 |
|---|---|---|---|
| 加一个新的**工具** | `tools/base.py`（`ToolSpec`/`register`） | `tools/<模块>.py` | `tests/test_tools_returns_declaration.py`（`TOOL_COUNT`）、`docs/ROLE-SPECS.md` §R0、`tests/test_role_specs_complete.py` |
| 加一个**角色动作** | `specs/<角色>.py` 的 `ACTIONS` + `SPEC`（**声明真身**；禁改区）→ `capabilities.py`（`CAPABILITIES` 由它派生；禁改区） | `agent_<x>/<动作>.py` 的方法 | `tests/test_coverage_policy.py`、`tests/test_capabilities_two_layer.py`、`capabilities._KNOWN_UNMATCHED_ACTIONS` |
| 改**谁能叫谁**（召唤边） | `specs/<角色>.py` 的 `SPEC.edges`（**声明真身**；禁改区）→ `capabilities.py`（`ALLOWED_EDGES` 由它派生；禁改区） | `policy.py`、`conductor.py` | `tests/test_policy.py`、`tests/test_v_signing_belongs_to_b_e_f.py`、`.noai-approvals.json`（登记 ≠ 批准） |
| 改**表结构 / 字段** | `schema.py`（禁改区） | `store.py`、`verify.py` | `tests/test_schema.py`、`tests/test_verify*.py` |
| 跑一次**端到端** | `cli.py`（`cmd_run`） | `runflow.py`（`run_topic`）→ `evidence.py` / `claims.py` | `tests/test_r5_orchestration_cost.py` |
| 动**项目工作区 / 本地书架** | `cli.py`（`cmd_project`） | `projects.py` → `locallib.py` | `tests/test_projects.py`、`tests/test_user_quickstart.py` |
| 动 **A 的检索** | `agent_a/`（包） | `providers.py` → `fetch.py` → `tools/search_tools.py` | `tests/test_agent_a.py`、`tests/test_providers_online.py` |
| 动 **B 的抽取** | `agent_b/`（包） | `llm.py` → `extract.py` → `dedup.py` | `tests/test_agent_b*.py`、`tests/test_quoteverify.py` |
| 动 **C 的图分析** | `agent_c/`（包） | `tools/graph_tools.py`、`tools/trace_tools.py` | `tests/test_agent_c*.py` |
| 动 **D 的研究循环** | `agent_d/`（包） | `claimanatomy.py`、`tools/research_tools.py` | `tests/test_agent_d*.py`、`tests/test_claimanatomy.py` |
| 动 **E 的实验 / 形式化** | `agent_e/`（包） | `formalgw.py`、`tools/verify_tools.py`（禁改区） | `tests/test_agent_e*.py` |
| 动 **F 的攻坚** | `agent_f/`（包） | `tools/attack_tools.py` | `tests/test_agent_f.py` |
| 动 **G 的写作** | `agent_g/`（包） | `gates.py`、`tools/doc_tools.py`、`papercompile.py` | `tests/test_agent_g.py`、`tests/test_papercompile.py` |
| 动 **H 的审校** | `agent_h/`（包） | `gates.py`、`tools/review_tools.py` | `tests/test_agent_h.py`、`tests/test_gates.py` |
| 动 **V 的证明级验证** | `agent_v/`（包）、`specs/v.py`（禁改区：边与写集在那里） | `verifications.py`（台账 / 冷启动提示词 / 签位）、`tools/verify_tools.py`（禁改区：三件工具） | `tests/test_verifier_role.py`、`tests/test_capabilities_two_layer.py` |
| 动**主控编队 / 并发** | `conductor.py` | `scheduler.py` → `host.py` → `tools/conductor_tools.py` | `tests/test_conductor.py`、`tests/test_scheduler.py`、`tests/test_host_wiring.py` |
| 动**角色循环**（模型自己决定） | `agent_loop.py` | `agent_prompts.py` → `host.py` → `llmseam.py` | `tests/test_agent_loop.py`、`tests/test_agent_prompts.py` |
| 动**启动自愈清扫**（四类存量病态） | `selfheal.py`（`sweep` 的判定与三态读数） | 四条既有写口：`conductor.reparent_item` / `manuscripthandover.sweep_terminal_claims`（内部 `adopt_claim`）/ `obligations.ensure_fix_defect` / `signcarrierrepair.repair_pending_carrier` | `tests/test_selfheal_sweep.py`（每类正控 + 反真空 + 幂等 + dry-run 不写） |
| 动**连接类失败的等待 / 重试**（"没连上"之后等多久、要不要停） | `reconnect.py`（`BackoffGate`：单飞 / 指数退避 / 抖动 / 成功归零 / 总等待上限；配置走 `settings` 梯子） | `agent_loop.py` 的 `_ask_step_with_reconnect`（唯一调用方）→ `clock.await_io`（等待记账） | `tests/test_reconnect_backoff.py`（a–e 五条，含反真空"摘掉闸"）、`tests/test_clock_governs_all_timed_work.py::test_e_waits_outside_clock_is_zero_and_a_raw_sleep_turns_it_red`（裸 `time.sleep` 会被它抓） |
| 往**提示词**里加一句话 | `agent_prompts.py` | 它引用的现算来源：`capabilities.py` / `tools.build_registry` | `tests/test_agent_prompts.py`（每条都要与现算一致） |
| 动**模型调用与花销** | `modelgw.py`（key 的**唯一入口**：环境变量 → 设置文件 → 默认，见 `settings.py`） | `modelclient.py` → `tokenmeter.py` → `modelcost.py` → `llmseam.py` | `tests/test_modelgw.py`、`tests/test_tokenmeter.py` |
| 换一台机器 / 改**本机的工具链落点与模型 key** | 设置文件的示例 `settings.example.json`（真正那份被 git 忽略，本机键名与优先级见 `settings.py` 的模块 docstring） | `docs/FORMAL-TOOLCHAIN.md` §6（落点表 / 键名表 / 安全阀） | `tests/test_settings.py`（含"真正那份既不在索引里、也确被忽略"与"示例里没有真 key"） |
| 动**判据 / 质量门** | `verify.py`（禁改区） | `gates.py`、`deliver.py`、`faculty_checks.py` | `tests/test_verify*.py`、`tests/test_gates.py` |
| 动**发布门** | `tools/release_all.py`（禁改区） | `tools/coverage_zero_test.py`、`tools/run_each_test_file.py` | `tests/test_release_all.py`、`README.md` §6 |
| 动**lint 规则** | `scripts/lint_rules.py`（禁改区） | `tools/vocab_census.py`（禁改区） | `tests/test_lint_rules*.py` |
| 改**禁改区规则本身** | `AGENTS.md` + `.noai-paths`（两处必须逐条一致） | `scripts/noai_gate.py`（禁改区） | `tests/test_noai_gate.py`、`--check-consistency` |
| 改**用户端网页**（页面 / 端点 / SSE） | `ui/src/api.ts` 的 `ENDPOINTS`（端点的唯一出口）+ `webui/routes.py`（`ROUTES`） | `ui/src/pages/*.tsx`（九页）· `ui/src/live.tsx`（一次订阅分发给九页）· `webui/readers.py`（只读面：`readers.ROUTES` **现读 14** 条，含 2026-10-13 加的预算/在飞/用量/状态报告与后加的 `/api/chat`、`/api/roster`）· `webui/sse.py`（流与钩子）· `webui/server.py`（`/` 的外壳与静态路由） | `tests/test_webui_contracts.py`（A–D 四条名字层 + 新鲜度）、`tests/test_webui_pages.py`（每页真读数/空态/三态）、`tests/test_webui_readers.py`（各面正控/负控 + 逐条事件的分页与编号口径）、`tests/test_webui_sse.py`（流）、`tests/test_webui_static.py`（`/` 与静态）、`ui/README-DEV.md` |
| 加一个**子命令** | `cli.py`（`build_parser`） | 对应 `cmd_*` | `tests/test_cli_run.py`、`tests/test_user_quickstart.py` |
| 查**一次运行到底做了什么** | 产物目录 `out/run-N/`（六件） | `runflow.py`、`evidence.py` | `report.md` / `run-manifest.json` |
| 查**谁在什么时候说了什么** | `sessions.py` 的会话记录 | `agent_loop.py`（事件种类） | `tests/test_sessions.py` |

---

## §3 这些文件为什么这么大（读之前先知道边界）

| 文件 | 行数 | 它的边界 | 为什么大（不是"没整理"，是职责本身宽） |
|---|---:|---|---|
| `agent_d/core.py` | 1756 | D 的全部动作（14 个，**拆包**：一个动作一个文件；`agent_d/core.py` 是其余成员（含 core 自身共 1707 行）；`agent_d/_support.py` 是模块级 helper 与常量，867 行）：摄入 / 溯源 / 评估 / 提问（`propose_question`）/ 裁决 / 研究 / 汇报（批 R22 把两处请求账本收成一处 `_d_requests`，1702 → 1772 行） | 每个动作都自带"数据面前置检查 + 落库 + 三态"三段，15 个叠起来就是几千行 |
| `agent_loop.py` | 20,584 | 角色循环：模型决定调哪个工具 / 唤起谁 / 给谁留言，框架负责执行与留痕（**批 R40 补进本表** —— 它此前只在 §2 的用途表里；2026-11-16 读数：全仓最大的是 `secretary.py`，本表里最大的一行仍是它）。批 R62：`max_output_tokens` 8,192 → 32,768（严格口径 T1 的 `ModelReplyNotOk` 与 2026-10-03 第八趟的整份重写被截断，是同一格）。批 R68：新增一档 `no_reply`（"没拿到可用的回复"：超时与"思考吃光输出预算"分开计数、分开收场，各配一句只对它说的纠正）。批 R105：新增 `_registry_with_own_action`（把"我这一趟被派的那个动作"包成 `own.<动作>` 交给循环 —— `--subagents` 那一档的收尾）。批 R119：新增 B 入库前的秘书判档（只在那件动作**真在注册表里**时才问）；NT2（2026-11-15）判/落拆段之后，判在 `Secretary.judge_statement`、落行在 `Secretary.record_nontriviality`（拿到命题号与路径号之后），本文件只把回执抬成 `out["tier"]` | 一次循环要管八种形状、每一步的提醒/闸门/读数与续跑重建 |
| `papermapping.py` | 9095 | **论文对应表 + 三条覆盖读数 + 固定 AI 声明**：逐行给 `kind` / `label` / `env_no` / `ledger_id` / `proof_no` / `file` / `citation_loc` / `lean_file` 各格的口径与校验，`write_mapping` 是唯一写口；数值实验定理那一行另有 `numeric_evidence` / `exhaustion_note` 两格（判据在 `numerictheorem.py`）；`ledger_paper_coverage` 给 G 成文前的三条读数（`in_paper_not_in_ledger` / `in_ledger_not_in_paper` / `in_paper_not_backed`）；`write_appendix` 落唯一 `mapping-appendix` 表 + 固定 `ai-disclosure.tex`（`render_ai_disclosure` 中英常量），并把两条 `\input` 补到 `\end{document}` 前 | 一张表的每一格都要有来路与拒信码，另加三条覆盖读数各自的取数链（2026-11-28 BEARINGJUDGE 新增，已按 ≤200 行拆成五个 helper）；2026-12-18 L6 单表整合删掉 `proof-manuscripts` 第二渲染器/工具，L5 同批加固定 AI 声明 |
| `agent_c/core.py` | 1173 | C 的 10 个纯读分析动作（**拆包**：一个动作一个文件；`agent_c/core.py` 是其余成员（含 core 自身共 1087 行）（批 R54 的 CS-10 ② 加了 `_report` 的产出即登记）；`agent_c/_support.py` 是模块级 helper 与常量，268 行）（批 R22 把 payload 里那句取不到的 `graph.*` 换成 `detail_reading`） | 分析类动作的**输出形状**很宽（每条都要给人读的措辞 + 给机器读的结构） |
| `capabilities.py` | 3993 | 动作表 + 写集 + 边表 + 导入期交叉断言（批 R21 加了空写集的并发含义表 `EMPTY_WRITE_SETS` 与它的两条反真空断言：2490 → 2569 行；2026-10-15 加 `A.walk_citations` 之后两层对账的读数更新为 61 = 22 + 39 + 0；2026-11-09 T1 加 B 的两条动作之后两层对账读数更新为 66 = 25 + 41 + 0；2026-11-11 `open_polish_copy` 进 unmatched 之后现算 67 = 25 + 42 + 0，只动注释、+2 行；2026-11-22 PROMPTFIX 把 L 补进 `_INDIRECT_FROM_M`，+6 行） | 声明本身不长，长的是**逐条理由**与断言（禁改区，必须写清为什么） |
| `agent_skills.py` | 5057 | 各智能体的 skills（2026-11-22 业主裁定「skills 应该在系统内而非在工作区」）：**50 条**操作手册的**目录 + 正文**（一处定义）、`SURVEY`（38 个来源 skill 的调研记录）、`validate()`（动作可达 + 工具在**本角色**的面上 + **正文里点名**的动作/工具也算 + **落点必须在登记过的根下** + slug 可当文件名，配一张具名的"指到别人"豁免表）与导出用的 `materialize()`（2026-10-15：A/C/B/D 各补手册 + A 一条讲引文图，38 → 40；同日再加 `shared/取数-编号一律从台账读`，40 → 41 条 shared→**44 条**；2026-10-16：第 10 趟 T5 真机读数驱动 D 的攻坚口径更正；2026-10-30：F 的两份手册从三态收成两态；2026-11-21 SKILLFIX：删 `B/重抽取`（场景不存在）、并 `V/假设轴` 进 `V/复核` ⇒ 52 → **50 条**，四处语义错与三条零读取的触发点同笔改；2026-11-21 FINALIZE p315：PA6 的规矩 7 两处技能正文压缩 —— `产出-只产意见-签分两档` §一 340 → 221 字、`找文献-换招法而不是换说法` 1270 → 204 字 ⇒ 4,859 → **4,828** 行，条数仍 50；2026-11-22 PROMPTFIX：正文改由 `index_block` 随提示词渲染、工作区不再落 `skills/`；关档提示词另走 `PROMPT_ONLY_NO_LEAN_REPLACEMENTS`，导出件保留 D-40 原话） | 正文是**给人（模型）读的操作手册**，一条一大段；2026-11-22 起它随提示词渲染（手册就在模型面前），不再靠工作区文件"现做现读" |
| `providers.py` | 3567 | 每个数据源一个 `_parse_*` + 查询编排 + 限速重试（2026-10-15 两件：① `_europepmc_urls` 不再把 Europe PMC 报来的 `?pdf=render` 网站页当下载直链 —— 它永远 403；有 `pmcid` 且 `isOpenAccess=Y` 时走 EBI 的 OA 全文路由，T5 的可读语料 6 → 11 篇；② 新增 `walk_citations` / `_fetch_one_work` 给新动作 `A.walk_citations`，`SELECT_FIELDS` 加 `referenced_works`；**取不到源记录时抛错而不是返回空表**） | 上游越多、字段越脏，解析越长（禁改区） |
| `gates.py` | 2914 | G1–G15 十五道独立检查器 | 一道门一个函数，每道门都带判据说明与负控 |
| `schema.py` | 5086 | 16 张在用表的 dataclass（另有 1 张退役表 `eval_results`，见 `RETIRED_TABLES`）+ 词表 + 校验 | 字段多、每个字段都带契约注释（禁改区）。S1r 并表（2026-10-10）：`concepts` 从 `TABLES` 退役、`SCHEMA_VERSION=2`；2026-11-22：`eval_results` 退役（无产出方） |
| `runflow.py` | 1740 | 一次 `run` 的全流程（取材料 → 跑模型 → 落六件产物） | 主路径把每个阶段的失败分支都写全了；`run_topic` 已按 `T-7` 拆成 6 个 `_phase_*`（最长 228 行）+ 130 行编排层。批 R113：单价改成按**这一趟自己的时间戳**取（`price_of(cfg, at=stamp)`），不再读结账时的墙钟 |
| `evidence.py` | 1909 | 检索 + 逐字回验 + 来源登记 | 三档回验级别各一套路径 |
| `cli.py` | 8203 | 30 个子命令的入口与打印 | 每个子命令的 `--help`、三态 / 六档退出码（门是三态 `0/1/2`；`run-agent` 是六档 `0/1/2/3/4/5`，见 `cli.EXIT_CODE_BY_STOP`）、卡片式输出 |
| `claimanatomy.py` | 1881 | 断言解剖学（每条断言的可判定性）；批 R71 加了第 5 族的第二个码 `uncontrolled_disclaimer`（自造免责声明不再过关，见 `draft/116`） | 判据多且互相独立 |
| `agent_b/core.py` | 1558 | B 的 10 个动作（**拆包**：一个动作一个文件；`agent_b/core.py` 是其余成员（含 core 自身共 1525 行）；`agent_b/_support.py` 是模块级 helper 与常量，273 行）：入库 / 重抽取 / 结构重复裁决 / 登记命题 / 显式落稿 / 按位置与格收录 | 回验是"每条关系都要过"，代码密度高 |
| `verify.py` | 2625 | 全局不变量审计（`verify_all` 已按 `T-5` 拆成 14 个 `_check_*` + 30 行编排层；批 R19 在 `_check_2` 里加了 I7 在途上限的两条读数；2026-12-02 把「使用点在不在册」那段抽成 `_check_dependency_use_points`，`_check_5` 回到 200 行内） | 40 多条不变量平铺（禁改区，见 T-5） |
| `tools/text_tools.py` | 566 | 文字层抽取 `text.extract`（2026-10-17 新增；业主口径：**A 负责搜索/下载/转纯文字稿入库**，其它角色只读那份纯文字稿；**原 PDF 原样保留**）—— 读 PDF 自带文字层、页间插 `===== page N =====`、写 `library/<编号>.txt`；**写盘前核质量**（NUL/替换字符/控制字符占比超标 ⇒ `garbled_text`，不写盘） | 不读写任何表 |
| `startup.py` | 498 | 唯一入口 `speak`（用户对 M 说话） | 2026-11-25 新建：CLI 与网页共用同一条投递/起跑路径，两侧差异收在 `launch` 参数里 |
| `manuscriptpaths_sign.py` | 251 | 「这一签盖的是不是这一份稿」与「逐路径记录只补组、不造组」两条判据（从 `manuscriptpaths` 搬出，为守住 800 行软基线） | 第 1 层 · 数据面 |

---

## §4 判据在哪（改完拿什么证明没改坏）

| 你改的是 | 至少跑这些 | 说明 |
|---|---|---|
| 任何东西 | `python -m pytest -q -p no:cacheprovider` | 全量（约 20 分钟） |
| 任何东西 | `python -B scripts/lint_rules.py` | error 必须 0（warning/info 有基线读数） |
| 工具面 / 角色面 | `python -B tools/verify_role_specs.py`、`tests/test_role_specs_complete.py` | 工具条数与文档一致 |
| 禁改区 | `python -B scripts/noai_gate.py --git --since <ref>` | 退出码 1 = 需要 2 名 reviewer |
| 发布相关 | `python -B tools/release_all.py`、`python -B tools/coverage_zero_test.py --level 2` | 发布门与覆盖门 |
| 文档里写了数字 | 先看 `docs/DEVELOPMENT-SPEC.md` §1.2 的"手抄数字清单" | 哪些数字有判据、哪些要人同步 |

---

## §5 这张图自己的判据

`tests/test_reading_map.py` 钉两件事（这条判据本身也是"文档不许烂"的一部分）：

1. **图里出现的每个文件名都真实存在**（相对 `agentflow/` 或仓库根解析得到）；
2. **`src/agentflow` 的每个模块都被这张图提到过**（不许有"孤儿文件"）——
   新增一个模块却忘了在这张图上给它位置，判据会红。
