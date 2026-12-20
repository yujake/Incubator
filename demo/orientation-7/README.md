# 这是一个 agentflow 工作区

本目录是一个 agentflow 工作区（面向数学研究的多智能体协同框架）。根上的这份 `README.md` 由系统初始化时生成，介绍工作区里会出现的系统文件与目录。

怎么读：先看下面的目录，点一下跳到对应小节；每一节先说这个目录是干什么的，再列「初始化就会有的文件」与「跑起来之后会出现的文件」，每条写清名字、格式、谁写它、会不会被覆盖、能不能删。

不要手改：`data/` 下的 JSON 表、`data/counters.json`、`data/events.jsonl` 与 `.agentflow-workspace` 是系统台账与戳记，手改会让历史读数与台账对不上；要清空重来请用 `agentflow init --force`（那会覆盖表）。这份 `README.md` 自己可以改：初始化只在它缺失时补一份，已有就一个字节都不动。

## 目录

- [data/](#data) — 系统的台账区：JSON 行表、事件流、号段寄存器与写者锁。
- [sessions/](#sessions) — 按会话落的事件流：一趟研究里发生过什么，一行一条。
- [runs/](#runs) — 每趟运行的检查点、缓存档位与停止信号记录。
- [library/](#library) — 已登记的文献书架：一篇文献一个号目录。
- [manuscripts/](#manuscripts) — 正文手稿：按角色分目录，一族一套稿号。
- [work/](#work) — 草稿区：角色写的底稿与交接账本。
- [notes/](#notes) — 逐实例的草稿本：角色的短笔记。
- [code/](#code) — 脚本与 Lean 源码：实验脚本与形式化代码。
- [out/](#out) — 框架产物区：报告、论文包、时钟状态与各类运行期台账。
- [reference/](#reference) — 用户投放的可靠参考文献：原样放着，框架不解析、不改。
- [source/](#source) — 用户给的论文源：例如 source/main.tex。
- [downloads/](#downloads) — 下载中间态：检索阶段落下的文件，收编后搬走。
- [verifications/](#verifications) — V 的复核台账：命题一条流水、待签载体一份、审校稿。
- [doc-signatures/](#doc-signatures) — H 的文档签名快照：一份文档一次签名一条。
- [index/](#index) — 派生索引：index/run-index.json，可以随时重建。
- [projects/](#projects) — 多项目根：projects/<项目名>/ 下每一个都是独立工作区。
- [根目录上的文件](#根目录上的文件) — 工作区根上的固定文件：一份工作区标记（初始化时落），以及几份运行中按需出现的文件。

## data/

系统的台账区：JSON 行表、事件流、号段寄存器与写者锁。

### 初始化就会有的文件

- `data`（目录） — 系统数据根目录：JSON 行表、事件流、号段寄存器与写者锁都住在这里。覆盖：初始化只补缺；已存在的表一个字节都不覆盖；删除：不能单独删某一张表当没事：整个 data/ 删掉等于清空台账，下次 init 会补空表但历史没了；写者：store.Store 与各动作的表写入（store.tx）。
- `data/.locks`（目录） — 写者锁目录：表锁与写者锁的锁文件住在这里（点开头，不是表）。覆盖：锁文件由 filelock 就地更新；不是内容文件；删除：进程都退出时可以整个删（死锁文件是可安全删除的）；写者：store 的 _writer_lock / tx 的表锁。
- `data/counters.json` — 号段寄存器：schema_version 与各表已经发到几号。覆盖：初始化只补缺；事务提交按 max(盘上值, 缓存值) 合并，不回退；删除：不建议删：删了等于丢掉号段水位，下一次发号可能重用历史号；写者：store.set_counters / store.alloc_id / 事务提交。
- `data/events.jsonl` — store 事件流：每次提交的一批事件（只追加，不删行）；继承落盘在一批里追加 `inherit_baseline` 锚点（五表主键集 / 最终 counters / schema_version），`init --force` 旋转前旧日志封存到 `data/archive/reset/`。覆盖：只追加；已有行不覆盖（`init --force` 是显式旋转：旧日志封存后换 0 字节）；删除：不建议删：store.rebuild 靠它重建表；删了等于丢掉事务历史；继承工作区缺锚点会让 rebuild fail-closed；写者：store._append_events / inherit_land（锚点）/ store.init(force) 旋转。
- `data/search_requests.json` — 检索请求台账：一次检索请求一行。格式：JSON 行表（`{"schema_version": 2, "rows": [...]}`，一行一个对象）；表名 `search_requests`，行类型 `SearchRequest`，主键 `request_id`；关键键：`request_id`、`timestamp`、`topic`、`mode`、`content_description`、`done`、`submitted_by`、`claimed_by`。覆盖：初始化只补缺（已有不动），`init --force` 会清空重写；删除：整表可删（等于丢这张表的历史，下次初始化补一张空表）；写者：A 的检索编排与 M 的派活（store.tx）。
- `data/literature.json` — 已登记文献：一篇文献一行，带出处与去重键。格式：JSON 行表（`{"schema_version": 2, "rows": [...]}`，一行一个对象）；表名 `literature`，行类型 `Literature`，主键 `lit_id`；关键键：`lit_id`、`title`、`type`、`summary`、`path`、`processed`、`source_request_ids`、`dedup_key`。覆盖：初始化只补缺（已有不动），`init --force` 会清空重写；删除：整表可删（等于丢这张表的历史，下次初始化补一张空表）；写者：A 的收录动作（locallib / 检索入库）。
- `data/relations.json` — 概念之间的关系与逐字引文：一条关系一行。格式：JSON 行表（`{"schema_version": 2, "rows": [...]}`，一行一个对象）；表名 `relations`，行类型 `Relation`，主键 `relation_id`；关键键：`relation_id`、`concept_ids`、`description`、`lit_id`、`page_range`、`quote`、`quote_normalized`、`quote_verified`。覆盖：初始化只补缺（已有不动），`init --force` 会清空重写；删除：整表可删（等于丢这张表的历史，下次初始化补一张空表）；写者：B 的 run_once 与 D 的补充。
- `data/research_questions.json` — 研究问题台账：一个问题一行。格式：JSON 行表（`{"schema_version": 2, "rows": [...]}`，一行一个对象）；表名 `research_questions`，行类型 `ResearchQuestion`，主键 `question_id`；关键键：`question_id`、`question`、`origin`、`related_concept_ids`、`related_relation_ids`、`status`、`priority`、`evidence_lit_ids`。覆盖：初始化只补缺（已有不动），`init --force` 会清空重写；删除：整表可删（等于丢这张表的历史，下次初始化补一张空表）；写者：D 的研究循环。
- `data/conjectures.json` — 猜想台账：猜想是独立对象，一行一条。格式：JSON 行表（`{"schema_version": 2, "rows": [...]}`，一行一个对象）；表名 `conjectures`，行类型 `Conjecture`，主键 `conjecture_id`；关键键：`conjecture_id`、`statement`、`negation_statement`、`form`、`testable`、`origin`、`status`、`experiment_ids`。覆盖：初始化只补缺（已有不动），`init --force` 会清空重写；删除：整表可删（等于丢这张表的历史，下次初始化补一张空表）；写者：E/F/B 经 conjectureledger 登记。
- `data/analysis_reports.json` — C 的分析报告登记：一份报告一行。格式：JSON 行表（`{"schema_version": 2, "rows": [...]}`，一行一个对象）；表名 `analysis_reports`，行类型 `AnalysisReport`，主键 `report_id`；关键键：`report_id`、`kind`、`request`、`params`、`summary`、`payload`、`markdown_path`、`created_at`。覆盖：初始化只补缺（已有不动），`init --force` 会清空重写；删除：整表可删（等于丢这张表的历史，下次初始化补一张空表）；写者：C 的 analysis.register_report。
- `data/reprocess_requests.json` — 返工请求台账：一条请求一行。格式：JSON 行表（`{"schema_version": 2, "rows": [...]}`，一行一个对象）；表名 `reprocess_requests`，行类型 `ReprocessRequest`，主键 `reprocess_id`；关键键：`reprocess_id`、`timestamp`、`reason`、`submitted_by`、`relation_ids`、`lit_id`、`detail`、`status`。覆盖：初始化只补缺（已有不动），`init --force` 会清空重写；删除：整表可删（等于丢这张表的历史，下次初始化补一张空表）；写者：B/D 经秘书提出的返工。
- `data/experiments.json` — 实验与数值证据：一次实验一行。格式：JSON 行表（`{"schema_version": 2, "rows": [...]}`，一行一个对象）；表名 `experiments`，行类型 `Experiment`，主键 `experiment_id`；关键键：`experiment_id`、`claim`、`claim_key`、`method`、`evidence_kind`、`result`、`negation_kind`、`code_path`。覆盖：初始化只补缺（已有不动），`init --force` 会清空重写；删除：整表可删（等于丢这张表的历史，下次初始化补一张空表）；写者：E 的 run_experiment、F/L 的实验写口。
- `data/attack_plans.json` — F 的攻坚计划：一个计划一行。格式：JSON 行表（`{"schema_version": 2, "rows": [...]}`，一行一个对象）；表名 `attack_plans`，行类型 `AttackPlan`，主键 `plan_id`；关键键：`plan_id`、`problem`、`problem_key`、`for_question_id`、`status`、`rounds`、`budget`、`subgoals`。覆盖：初始化只补缺（已有不动），`init --force` 会清空重写；删除：整表可删（等于丢这张表的历史，下次初始化补一张空表）；写者：F 的攻坚计划写口。
- `data/documents.json` — 成文台账：论文/报告的成文与审校状态。格式：JSON 行表（`{"schema_version": 2, "rows": [...]}`，一行一个对象）；表名 `documents`，行类型 `Document`，主键 `doc_id`；关键键：`doc_id`、`kind`、`title`、`markdown_path`、`sections`、`claims`、`open_problems`、`status`。覆盖：初始化只补缺（已有不动），`init --force` 会清空重写；删除：整表可删（等于丢这张表的历史，下次初始化补一张空表）；写者：G 的 doc.build_document 与 H 的审校状态。
- `data/dependencies.json` — 命题的依赖边：一条依赖一行。格式：JSON 行表（`{"schema_version": 2, "rows": [...]}`，一行一个对象）；表名 `dependencies`，行类型 `Dependency`，主键 `dep_id`；关键键：`dep_id`、`used_by`、`kind`、`label`、`status`、`source_lit_id`、`source_experiment_id`、`page_range`。覆盖：初始化只补缺（已有不动），`init --force` 会清空重写；删除：整表可删（等于丢这张表的历史，下次初始化补一张空表）；写者：B 收录（秘书的命题写口）。
- `data/statements.json` — 命题与概念台账：一条命题（或概念）一行。格式：JSON 行表（`{"schema_version": 2, "rows": [...]}`，一行一个对象）；表名 `statements`，行类型 `Statement`，主键 `stmt_id`；关键键：`stmt_id`、`origin`、`kind`、`label`、`statement_text`、`statement_full`、`proof_text`、`source_lit_id`。覆盖：初始化只补缺（已有不动），`init --force` 会清空重写；删除：整表可删（等于丢这张表的历史，下次初始化补一张空表）；写者：B 经秘书（secretary_statement）。
- `data/review_findings.json` — H 的审校发现：一条发现一行。格式：JSON 行表（`{"schema_version": 2, "rows": [...]}`，一行一个对象）；表名 `review_findings`，行类型 `ReviewFinding`，主键 `finding_id`；关键键：`finding_id`、`doc_id`、`kind`、`level`、`target`、`evidence`、`message`、`round`。覆盖：初始化只补缺（已有不动），`init --force` 会清空重写；删除：整表可删（等于丢这张表的历史，下次初始化补一张空表）；写者：H 的 review.* 写口。
- `data/tasks.json` — 台账号与派活/回执行：一项任务一行。格式：JSON 行表（`{"schema_version": 2, "rows": [...]}`，一行一个对象）；表名 `tasks`，行类型 `Task`，主键 `task_id`；关键键：`task_id`、`role`、`action`、`called_by`、`parent_task_id`、`depth`、`input_key`、`status`。覆盖：初始化只补缺（已有不动），`init --force` 会清空重写；删除：整表可删（等于丢这张表的历史，下次初始化补一张空表）；写者：M/秘书/各角色（conductor）。
- `data/usage_ledger.json` — 每一笔模型花销：一次调用一行。格式：JSON 行表（`{"schema_version": 2, "rows": [...]}`，一行一个对象）；表名 `usage_ledger`，行类型 `UsageEntry`，主键 `usage_id`；关键键：`usage_id`、`scope`、`role`、`task_id`、`tokens_in`、`tokens_out`、`tokens_total`、`usd`。覆盖：初始化只补缺（已有不动），`init --force` 会清空重写；删除：整表可删（等于丢这张表的历史，下次初始化补一张空表）；写者：模型网关（tokenmeter）。
- `data/lit_candidates.json` — 检索候选：判收之前先落在这里。格式：JSON 行表（`{"schema_version": 2, "rows": [...]}`，一行一个对象）；表名 `lit_candidates`，行类型 `LitCandidate`，主键 `slot`；关键键：`slot`、`batch`、`status`、`title`、`request_id`、`doi`、`provider`、`year`。覆盖：初始化只补缺（已有不动），`init --force` 会清空重写；删除：整表可删（等于丢这张表的历史，下次初始化补一张空表）；写者：A 的 lit.stage_add。

### 跑起来之后会出现的文件与格式

| 文件形态 | 格式 | 谁写它 | 追加/覆盖 |
|---|---|---|---|
| 上列 16 份 `data/<表名>.json` 的 rows | 行表：`{"schema_version": 2, "rows": [...]}`，一行一个对象；每行的键见上列各表的那一条 | 各动作经 store.tx 写入；store.rebuild 可从 data/events.jsonl 重建 | 追加/更新单行，不整表重写；只有 init --force 才清空重写 |
| `data/events.jsonl` | JSONL：一行一个事件，键 `seq` / `ts` / `batch` / `op` / `table` / `row`（op 取 upsert / delete / commit / info / corrupt / inherit_baseline） | store._append_events / inherit_land 锚点 | 只追加，不删行；init --force 旋转：旧 events 先封存 data/archive/reset/<ts>-<pid>/ 再换 0 字节 |

## sessions/

按会话落的事件流：一趟研究里发生过什么，一行一条。

### 初始化就会有的文件

这个目录初始化时不建：第一次用到它时才会出现。

### 跑起来之后会出现的文件与格式

| 文件形态 | 格式 | 谁写它 | 追加/覆盖 |
|---|---|---|---|
| `sessions/<会话号>.jsonl` | JSONL：一行一个事件，必带 `kind` 与 `ts`，常带 `role` / `task_id` / `payload` / `ok` / `usd`；kind 由各写点给，带常量的是 `user_question` / `user_answer` / `agent_run_end`（sessions / userio）与 `agent_step`（clockbase.WORK_EVENT_KINDS）。时钟事件总线另有自己的 clockbase.EVENT_KINDS（`message` / `submit` / `reply` / `handoff` / `delivery`），那是喂时钟观测窗的事件，不是会话行 | sessions.append（agent_loop / conductor / userio 等写点） | 只追加；进程中断后仍可逐行读，坏行单独报出 |

## runs/

每趟运行的检查点、缓存档位与停止信号记录。

### 初始化就会有的文件

这个目录初始化时不建：第一次用到它时才会出现。

### 跑起来之后会出现的文件与格式

| 文件形态 | 格式 | 谁写它 | 追加/覆盖 |
|---|---|---|---|
| `runs/agent-<角色>-<会话号>.json` | JSON：这一趟的步检查点，键含 `role` / `task` / `step` / `stop_reason` / `spend` / `prompt_cache` / `started_at` / `end_ts` | agent_loop.save_run_checkpoint | 每步覆盖同一份检查点（续跑靠它） |
| `runs/<角色>-<时间戳>-<序号>.json` | JSON：被召唤那一趟的运行记录 | agent_loop._write_run_artifact | 一趟一份，不覆盖 |
| `runs/cache-active-<会话号>.json` | JSON：缓存档位记录 | cachectl.record_active_run | 按会话覆盖 |
| `runs/<pid>.pid`、`runs/interrupt-history.jsonl`、`runs/stop-closed.jsonl` | pid 是单个数字文本；两份 JSONL 一行一个停止事件 | stopctl | pid 随进程生灭；两份 JSONL 只追加 |

## library/

已登记的文献书架：一篇文献一个号目录。

### 初始化就会有的文件

- `library`（目录） — 已登记文献书架：一篇文献一个号目录（library/<文献号>/<原文件名>）。覆盖：只增不改：登记之后原来的文件不覆盖；删除：可以删，但等于丢掉那一份已登记文献；台账里那一行还在，读侧会报文件缺失；写者：A 的收录动作（locallib 落盘）。

### 跑起来之后会出现的文件与格式

| 文件形态 | 格式 | 谁写它 | 追加/覆盖 |
|---|---|---|---|
| `library/<文献号>/<原文件名>` | 原文文件原样保存（PDF / TeX / 文本等，后缀与登记时一致）；号目录名是文献号（6 位） | A 的收录动作（locallib） | 登记后不覆盖；删目录等于丢这一份，台账那一行会报文件缺失 |

## manuscripts/

正文手稿：按角色分目录，一族一套稿号。

### 初始化就会有的文件

这个目录初始化时不建：第一次用到它时才会出现。

### 跑起来之后会出现的文件与格式

| 文件形态 | 格式 | 谁写它 | 追加/覆盖 |
|---|---|---|---|
| `manuscripts/F/f-proof-000006.md` | Markdown 手稿（族 `f-proof`，前缀 `f-proof-`，号 4-6 位；要 V 签） | F 的手稿写口（族名到目录由 manuscriptfamily 定） | 稿号只增不复用；签名后的稿不覆盖 |
| `manuscripts/B/b-proof-000006.md` | Markdown 手稿（族 `b-proof`，前缀 `b-proof-`，号 4-6 位；要 V 签） | B 的手稿写口（族名到目录由 manuscriptfamily 定） | 稿号只增不复用；签名后的稿不覆盖 |
| `manuscripts/E/e-proof-000006.md` | Markdown 手稿（族 `e-proof`，前缀 `e-proof-`，号 4-6 位；要 V 签） | E 的手稿写口（族名到目录由 manuscriptfamily 定） | 稿号只增不复用；签名后的稿不覆盖 |
| `manuscripts/E/e-num-000006.md` | Markdown 手稿（族 `e-num`，前缀 `e-num-`，号 4-6 位；不参与 V 签） | E 的手稿写口（族名到目录由 manuscriptfamily 定） | 稿号只增不复用；签名后的稿不覆盖 |
| `manuscripts/A/a-report-000006.md` | Markdown 手稿（族 `a-report`，前缀 `a-report-`，号 4-6 位；不参与 V 签） | A 的手稿写口（族名到目录由 manuscriptfamily 定） | 稿号只增不复用；签名后的稿不覆盖 |
| `manuscripts/C/c-analysis-000006.md` | Markdown 手稿（族 `c-analysis`，前缀 `c-analysis-`，号 4-6 位；不参与 V 签） | C 的手稿写口（族名到目录由 manuscriptfamily 定） | 稿号只增不复用；签名后的稿不覆盖 |
| `manuscripts/D/d-research-000006.md` | Markdown 手稿（族 `d-research`，前缀 `d-research-`，号 4-6 位；不参与 V 签） | D 的手稿写口（族名到目录由 manuscriptfamily 定） | 稿号只增不复用；签名后的稿不覆盖 |
| `manuscripts/D/RESEARCH.md` 与 `manuscripts/D/<问题号>-research.md` | Markdown 研究稿（D 的跨趟报告与逐问题报告） | D 的研究循环 | 新报告另起名字；同名由写口拦 |

## work/

草稿区：角色写的底稿与交接账本。

### 初始化就会有的文件

- `work`（目录） — 草稿区：角色写的手稿底稿与交接账本（work/<角色>/）。覆盖：新稿另起名字；同名文件由写口自己拦，不会静默覆盖；删除：可以删（草稿不是台账），但别删 work/handoffs.jsonl 这类仍在用的账本；写者：各角色的写口（A/C/D/F 的草稿、agent_loop 的交接）。

### 跑起来之后会出现的文件与格式

| 文件形态 | 格式 | 谁写它 | 追加/覆盖 |
|---|---|---|---|
| `work/<角色>/<草稿名>` | Markdown 底稿（族名见 manuscripts 一节；这里放的是未定稿） | A/C/D/F 的草稿写口 | 新稿另起名字；同名由写口拦 |
| `work/handoffs.jsonl` | JSONL：一行一次交接 | agent_loop 的交接账 | 只追加 |

## notes/

逐实例的草稿本：角色的短笔记。

### 初始化就会有的文件

这个目录初始化时不建：第一次用到它时才会出现。

### 跑起来之后会出现的文件与格式

| 文件形态 | 格式 | 谁写它 | 追加/覆盖 |
|---|---|---|---|
| `notes/<角色>[-<实例>].md` | Markdown 短笔记：一行一条 | agent_loop.write_note | 追加；同一实例共用一份 |

## code/

脚本与 Lean 源码：实验脚本与形式化代码。

### 初始化就会有的文件

这个目录初始化时不建：第一次用到它时才会出现。

### 跑起来之后会出现的文件与格式

| 文件形态 | 格式 | 谁写它 | 追加/覆盖 |
|---|---|---|---|
| `code/<名>.py`、`code/<名>.lean` | 可执行脚本 / Lean 源码（文本） | E 的实验脚本、F/L 的源码写口 | 新文件按名落；同名由写口拦 |

## out/

框架产物区：报告、论文包、时钟状态与各类运行期台账。

### 初始化就会有的文件

这个目录初始化时不建：第一次用到它时才会出现。

### 跑起来之后会出现的文件与格式

| 文件形态 | 格式 | 谁写它 | 追加/覆盖 |
|---|---|---|---|
| `out/package/main.tex` | TeX 正文主件（G 一段段写；框架不代写） | G 的成文写口 | 定稿前可改；编 PDF 读它 |
| `out/package/main.pdf` | 编译出来的 PDF（与回执里的 `pdf_sha256` 对得上才算这一版） | papercompile.compile_paper | 每次编译整体重写 |
| `out/package/COMPILE-RECEIPT.json` | JSON 编译回执，键 `tex_sha256` / `pdf_sha256` / `engine` / `runs` / `exit_codes` / `pages` / `pdf_bytes` / `pdf_fresh` / `compiled_at` / `written_by` / `stderr_tail` / `compile_log` / `compile_stderr_log` | papercompile.compile_paper | 每次编译整体重写（旧回执不保留） |
| `out/package/MAPPING.json` | JSON 产出对应表：一行一条「正文里的哪个断言由哪条台账证据支撑」 | G 的 doc.write_mapping | 由 G 显式重写；下游的 md / 附录由它现算 |
| `out/package/MAPPING.md` | Markdown：MAPPING.json 的人读版 | papermapping 的渲染 | 由 MAPPING.json 现算，手改会被覆盖 |
| `out/package/mapping-appendix.tex` | TeX 附录：把产出对应表排进正文 | papermapping.render_appendix | 由 MAPPING.json 现算，手改会被覆盖 |
| `out/package/ai-disclosure.tex` | TeX 固定声明：AI / agentflow 使用声明（论文末尾，`main.tex` 以 `\input{ai-disclosure}` 引入） | papermapping.render_ai_disclosure | 固定文字，由 write_appendix 重写；手改会被覆盖 |
| `out/package/ACCEPTANCE-TARGETS.json` | JSON 验收目标：每行 `id` / `kind` / `min` 或 `max` 或 `na` / `note`；收工门按它逐行现算 | G（机器可判的那一份由收工门读） | 定稿时重写；名字不许改 |
| `out/package/ACCEPTANCE.md` | Markdown：验收目标的人读版 | G | 定稿时重写；名字不许改 |
| `out/clock/` / `out/exp-logs/` / `out/formal-logs/` / `out/experiments/` / `out/invalid/` / `out/package/` / `out/report/` / `out/roster/` / `out/secretary/` / `out/steps/` / `out/surfaces/` / `out/sysguard/` / `out/tasks/` / `out/texts/` / `out/vsigns/` | 各子系统的固定落点（每个子目录只装它自己那一族产物，文件格式由该子系统定） | 各子系统（clock / report / package / roster / secretary …） | 各写口按固定名字落；不要改名或搬目录 |

## reference/

用户投放的可靠参考文献：原样放着，框架不解析、不改。

### 初始化就会有的文件

这个目录初始化时不建：第一次用到它时才会出现。

### 跑起来之后会出现的文件与格式

| 文件形态 | 格式 | 谁写它 | 追加/覆盖 |
|---|---|---|---|
| `reference/<用户文件名>` | 用户给什么就是什么（PDF / TeX / 文本…），框架不解析、不改名 | 用户（或 --seed-literature 的种子投放） | 框架不动它；要收编进 library/ 得由 A 按声明另外落 |

## source/

用户给的论文源：例如 source/main.tex。

### 初始化就会有的文件

这个目录初始化时不建：第一次用到它时才会出现。

### 跑起来之后会出现的文件与格式

| 文件形态 | 格式 | 谁写它 | 追加/覆盖 |
|---|---|---|---|
| `source/main.tex` | TeX 源文（用户给的论文源） | 用户或 B 的读稿路径 | 只读使用，不在原地改 |

## downloads/

下载中间态：检索阶段落下的文件，收编后搬走。

### 初始化就会有的文件

这个目录初始化时不建：第一次用到它时才会出现。

### 跑起来之后会出现的文件与格式

| 文件形态 | 格式 | 谁写它 | 追加/覆盖 |
|---|---|---|---|
| `downloads/<名>` | 下载下来的原始字节（文件名由 fetch 层给） | fetch / search 的下载通道 | 中间态：收编之后搬走，可清理 |

## verifications/

V 的复核台账：命题一条流水、待签载体一份、审校稿。

### 初始化就会有的文件

这个目录初始化时不建：第一次用到它时才会出现。

### 跑起来之后会出现的文件与格式

| 文件形态 | 格式 | 谁写它 | 追加/覆盖 |
|---|---|---|---|
| `verifications/<命题号>.jsonl` | JSONL：一行一次审校，键含 `verification_id` / `verdict` / `proof_sha256` / `unresolved_errors` / `reviewed_by` / `at` | V 的 verify_proof | 只追加：一次审校一行，不覆盖历史 |
| `verifications/pending/<载体 sha>.jsonl` | JSONL：一行一次待签/已签的载体记录，键含 `verification_id` / `verdict` / `proof_sha256` / `issued_anchor` / `at` | V 的 record_pending_sign | 追加；同一载体的签按行序认最后一签 |
| `verifications/reviews/v-review-<6位号>.md` | Markdown 审校稿（V 的逐条判词） | vreviews | 一份审校稿一个号，不覆盖 |

## doc-signatures/

H 的文档签名快照：一份文档一次签名一条。

### 初始化就会有的文件

这个目录初始化时不建：第一次用到它时才会出现。

### 跑起来之后会出现的文件与格式

| 文件形态 | 格式 | 谁写它 | 追加/覆盖 |
|---|---|---|---|
| `doc-signatures/<文档号>-<16位hash>-<序号>.json` | JSON 快照：文档签名那一刻的正文 hash 与签名读数 | signatures | 一份签名一份快照，不覆盖 |

## index/

派生索引：index/run-index.json，可以随时重建。

### 初始化就会有的文件

这个目录初始化时不建：第一次用到它时才会出现。

### 跑起来之后会出现的文件与格式

| 文件形态 | 格式 | 谁写它 | 追加/覆盖 |
|---|---|---|---|
| `index/run-index.json` | JSON 派生索引（会话号 → 每趟读数）；版本不认识就重建 | sessions.rebuild_run_index / conductor.run_index_rebuild | 整体重写；可删可重建 |

## projects/

多项目根：projects/<项目名>/ 下每一个都是独立工作区。

### 初始化就会有的文件

这个目录初始化时不建：第一次用到它时才会出现。

### 跑起来之后会出现的文件与格式

| 文件形态 | 格式 | 谁写它 | 追加/覆盖 |
|---|---|---|---|
| `projects/<项目名>/` | 每个子目录都是一个独立工作区（根上同样有本 README 描述的那套文件） | projects.create_project / adopt_project | 只增不删；项目名只增不复用 |

## 根目录上的文件

工作区根上的固定文件：一份工作区标记（初始化时落），以及几份运行中按需出现的文件。

### 初始化就会有的文件

- `.agentflow-workspace` — 工作区标记：写了它就是按本框架初始化过的工作区。覆盖：初始化只在它缺失时写；已存在不改；删除：不建议删：删掉之后重名路径会被当成读不出是谁写的，下次初始化可能要你确认一次；写者：projects.ensure_initialized / startup.init_workspace。

### 跑起来之后会出现的文件与格式

根上还有这几份固定文件（初始化时不建，运行中按需出现）：

| 文件形态 | 格式 | 谁写它 | 追加/覆盖 |
|---|---|---|---|
| `ARTIFACTS.jsonl` | 产出归属台账：一行一份产物（路径 / sha256 / 字节数 / 生产者） | artifacts.record（各写口登记自己写的文件） | 覆盖：只追加；同一路径再登记会追加新行；删除：可以删，但等于丢掉产出来源；删除登记不会删产物本身 |
| `DOC-SIGNATURES.jsonl` | 文档签名台账：一行一次文档签名 | signatures | 覆盖：只追加；删除：不建议删：签名快照与它对不上，H 的签名历史就断了 |
| `RELIABLE-REFERENCES.json` | 用户声明的可靠参考文献清单：{"paths": [...], "verbatim": "用户原话"} | locallib 的声明写口（用户/主控记下用户点名） | 覆盖：由声明写口整体重写（写之前先读旧值）；删除：可以删，但删了等于没有声明：未声明的文件一份都不许入库 |
| `budget.json` | 预算寄存器：{"total_usd", "updated_at", "added": [...]}，added 里一笔是 {"kind", "usd", "by", "at", "note"} | budget.write_initial / budget.add_usd | 覆盖：显式设额度时整体重写；追加历史保留在 added 里；删除：可以删，但等于丢掉额度与追加历史；下一次按缺省额度跑 |
| `web-actions.jsonl` | 网页动作审计：一行一次用户动作（谁在哪个页面做了什么） | webui.audit | 覆盖：只追加；删除：可以删，但网页审计面会少一段历史 |
| `AGENT-PROFILES.md` | 角色配置快照（Markdown）：这一份是给人读的档案，不是台账 | agent_prompts（配置导出） | 覆盖：按当前配置整体重写；删除：可以删，下次用到时会按当前配置重新生成 |
| `.agentflow-stop` | 停止信号：文件在就表示用户要求停 | stopctl | 覆盖：停止/清除时创建或删除；删除：删掉等于撤销停止请求（正常恢复方式） |
