# 台账与存储：一个工作区的数据契约

## 0. 目的与两条真源

agentflow 把「一次研究」的全部事实落在工作区 `<ws>/` 里。换一趟、换一个进程、换一个实例，账都还在；任何结论要能追到一行台账、一份正文和一次签。存储层做三件事：**表**（可读快照）、**事件**（只追加的写账）、**文件**（稿件、签、实验日志、对应表）。

表与事件不是两份真源：表是事件的快照，事件是重建的唯一输入；写入走同一笔事务，事件先落、快照后落。读的人直接读表（`Store.rows` / `Store.read`），灾难恢复与核对走 `Store.rebuild`（从事件重放）与 `verify.verify_all`（跨表不变量）。

## 1. 工作区布局

| 落点 | 内容 | 维护者 |
|---|---|---|
| `data/<表名>.json` | 16 张在用表的快照：`{"schema_version": 2, "rows": [...]}` | `Store._atomic_write` |
| `data/events.jsonl` | 只追加的事件日志（`seq` / `ts` / `batch` / `op` / `table` / `row` / `actor` / `note`） | `Store._append_events`（写者锁内） |
| `data/counters.json` | 发号计数器（`counters` 对象，键是 `schema.id_counter_key` 的形态） | 事务提交块（`_merge_counters_for_commit`） |
| `data/.locks/` | 表锁 `<table>.lock` 与写者锁 `_writer.lock`（`filelock`，OS 锁；进程死掉后文件可安全删除） | `store.tx` / `_writer_lock` |
| `data/.backup-*` | `rebuild`/`init` 前的整表备份 | `Store._new_backup_dir` |
| `data/archive/reset/<时间戳>-<pid>` | `init(force=True)` 旧纪元的归档（旧表 + 旧日志 + rotation 读数） | `_archive_reset_state_locked` |
| `data/selfheal/<stamp>/`、`data/selfheal-ledger.jsonl` | 启动自愈的写前快照与账 | `selfheal.sweep` |
| `data/inherit-ledger.json` | 继承落盘账（`inherit_baseline` 锚点之外的旁证） | `inherit*.py` |
| `library/`、`manuscripts/<角色>/`、`work/` | 文献正文、手稿（`f-proof-*` / `b-proof-*` / `e-proof-*` / `e-num-*`）、交接与工作文件 | 各角色写口 |
| `verifications/<命题号>.jsonl`、`verifications/pending/<sha>.jsonl` | V 的逐转验证台账（在册 / 未在册） | `AgentV`、`verifications` |
| `out/vsigns/<sha>.json`、`out/vsigns/issued.json` | 签正本（vsign/1）与派生索引 | `vsigns.issue` / `rebuild_index` |
| `out/package/` | 论文包：`main.tex`、`main.pdf`、`MAPPING.json`、`MAPPING.md`、`mapping-appendix.tex`、`ai-disclosure.tex`、验收表 | G、`papermapping`、`doc_tools` |
| `out/clock/`、`sessions/`、`runs/`、`out/experiments/`、`out/report/` | 时钟账、会话事件流、单趟运行记录、实验日志、报告 | 时钟、`agent_loop`、`runflow`/`cli`、E、H |
| `work/handoffs.jsonl` | **交接手稿**（每行 `to` / `summary` / `body`；读数是 `handoff_rows`） | `conductor` 交接写口 |

### 两个 handoffs

- `out/clock/handoffs.json` 是**交差账**：`clockwaitany.record_handoff` 的落点，语义是「这一趟没活可干、也没有计时器，先记一次交差」。它当前**未启用**：唯一写它的意图在零计时器时被 `no_timers_to_wait` 受控拒绝，所以盘上不会出现；机器读的标记是 `clock.HANDOFF_LEDGER_STATE == "unused"`（与 `clockwaitany` 同一值），读数是 `clock.handoff_ledger_reading()`。父侧判断一个代理是否**静默**，读的是 `conductor.agent_state`（台账终态 + 零计时器），不是这份账。
- `work/handoffs.jsonl` 是**交接手稿**（`to` / `summary` / `body` 齐全才算一行），它表达「谁把什么交给了谁」，是既有读数 `handoff_rows` 的对象。两者同名不同物：一份未启用的交差账，一份在用的交接手稿。

## 2. 16 张在用表

`schema.TABLES` 是表的真身（16 张），另有 1 张退役表 `eval_results`（`schema.RETIRED_TABLES`：新工作区不建、写侧受控拒 `retired_table`，旧工作区文件仍可读）。每张表有主键字段、ID 类别与行 dataclass（`schema.<Row>`，`validate()` 在写前与重建时都跑）。

| 表（文件） | 主键 / 号形 | 记什么 | 角色写集 |
|---|---|---|---|
| `search_requests` | `request_id`（`r-` 前缀） | 检索请求、认领、结果与失败 | A、C、D、F |
| `literature` | `lit_id`（6 位） | 入库文献（题名、DOI、路径、`processed` 位） | A、B |
| `lit_candidates` | `slot`（6 位） | 待入库候选（A 抽出、待裁） | A |
| `relations` | `relation_id`（6 位） | 概念间关系（`active` / `suspect` / `rejected`） | B |
| `research_questions` | `question_id`（6 位） | 研究问题（`open` / `needs_evidence` / `researching` / `answered` / `dropped`） | D |
| `conjectures` | `conjecture_id`（6 位） | 可检验猜想（`statement` + `testable`） | B、E、F |
| `analysis_reports` | `report_id`（6 位） | C 的分析报告（`kind` 为 hottest / paths / cold / gaps / proof_chain 等） | C |
| `reprocess_requests` | `reprocess_id`（`p-` 前缀） | 重抽取请求 | B、F |
| `experiments` | `experiment_id`（6 位；E 与 L 分号段） | 数值 / 符号 / 穷举 / 形式化实验；`status` 有 `active` / `voided`；含 `code_hash`、`exit_code`、`certificate`、`search_bound` | E、L |
| `attack_plans` | `plan_id`（6 位） | F 的攻坚计划（子目标、预算、history） | F |
| `documents` | `doc_id`（6 位） | 稿件行（`kind`、`sections` / `claims`、`status`、`review_verdict`、`review_rounds`） | D、G、H |
| `dependencies` | `dep_id`（6 位） | 依赖边（`used_by` ↔ `source_lit_id` / `source_experiment_id` / `source_stmt_id`；`status` 五档） | G |
| `statements` | `stmt_id`（6 位） | 命题台账（命题与概念行；`kind`、`origin`、`status`、`proof_text` / `proofs`、`bits`、`manuscripts`） | B |
| `review_findings` | `finding_id`（6 位） | H 的审校发现（`status` open/fixed/wontfix/…） | G、H |
| `tasks` | `task_id`（`t-` 前缀） | 任务与板项（`role`、`status`、`outcome`、`parent_task_id`、`item_state`、`input_key`、`artifacts`） | 主控/框架（无角色写集） |
| `usage_ledger` | `usage_id`（6 位） | 模型用量与费用账 | 计量层（无角色写集） |

`statements.status` 的受控值：`active` / `disputed` / `refuted` / `superseded` / `pending_definition` / `abandoned`；`STATEMENT_UNUSABLE_STATUSES` 是不许当依据的那几档（含 `abandoned`）。`kind` 的受控词表（`STATEMENT_KINDS`）分命题类（theorem/lemma/proposition/corollary/conjecture/example）与非命题类（concept/definition）；`grade` 不落盘，由 `evidencebits.derive_grade` 现算。

## 3. 一次写事务

所有写经 `store.tx(*tables, actor=…, note=…)`（`store.py::Store.tx`），上下文里拿 `Tx`：

- `tx.rows(t)` 读该表（事务内缓存）；`tx.upsert(t,row)` / `tx.append` / `tx.delete(key)` / `tx.insert_unique(key_field=…)` / `tx.mark_dirty` / `tx.info(message, **extra)` / `tx.alloc_id(kind)` / `tx.raise_counter_to(kind, used_id)` / `tx.declare_baseline(...)`。
- 提交顺序固定：**先全部校验，再在写者锁内落事件与快照**。校验含 `schema.validate_table`、写入期闸 `_refuse_fake_proof_review`（`evidence_kind="proof_review"` 必须有 V 那一签）、封野路 `direct_write_refusal`（`note` 以 `tool:` 开头的通用表写口不许 upsert `statements` / `dependencies`，只许 delete）。
- 拿锁顺序：先按 `LOCK_ORDER` 依次拿表锁（`search_requests → literature → lit_candidates → relations → analysis_reports → research_questions → conjectures → reprocess_requests → experiments → attack_plans → documents → statements → dependencies → review_findings → tasks → usage_ledger → counters`），拿到全部表锁后再拿写者锁 `_writer.lock`。`counters` 永远最后一把。
- 写者锁内：合并 counters（`_merge_counters_for_commit`：只改本事务取过号的类别，盘上被别的事务抬高的值不覆盖）、追加本批事件（`_append_events`，末尾带 `op="commit"` 标记）、逐张快照 `_atomic_write`。
- 提交前失败 ⇒ 事务不生效（原快照未改、临时文件清理）；`StoreError` 带原因。事件先于快照，所以 `commit` 已落、快照写到一半失败这一类崩溃窗口会留下「日志有、快照半新/未改」，由 `rebuild` 的 `batches_incomplete` 等读数显形并恢复（详见 LEDGER-MECHANICS.md §3）；没有「任意一步失败都自动回滚」的保证。

## 4. 锁、原子写与读缓存

- **锁**：`filelock` 文件锁；`locktrace.acquire_lock` 量等待/持有、同线程重入立即报、总预算用尽判死；拿不到抛 `StoreError`。锁文件不含内容，进程死掉后可安全删除。`init` / `rebuild` 不拿表锁，只拿写者锁；任何地方不许先写者锁、再表锁。
- **原子写**（`Store._atomic_write`）：临时名带 `pid` 与线程号（`<file>.<pid>-<tid>.tmp`）→ 写 → `fsync` → `os.replace`；替换遇 `WinError 32/5` 按 0.02s 起指数退避、封顶 0.25s、总预算 6 秒重试，耗尽抛 `StoreError`（带尝试次数与最后错误），并清理临时文件。它只保证单次落盘原子，不保证并发写同一张表不丢更新——那由表锁与写者锁保证。
- **读缓存**（`Store._load_cache`）：键为路径 + `st_mtime_ns` + `size`，每次命中前 `stat`；本进程某次 `_atomic_write` 后整份清空。因此别的进程一写，下一次读就重读。读路径不做文件锁；`tx` 在锁内读到的保证是「前一个提交已落盘」。
- **`init(force=True)`**：先把旧表、旧日志与 counters 归档到 `data/archive/reset/<stamp>-<pid>`，再建新 16 表与空日志；不无声毁历史。`rebuild(backup=True)` 先把旧快照备份到 `data/.backup-*`。

## 5. ID 与计数器

- 编号宽度 `schema.ID_DIGITS = 6`（`000000`–`999999`），旧 4 位号读侧仍兼容。`schema.ID_COUNTERS` 的每一类对应一个主键字段：`lit`、`relation`、`question`、`conjecture`、`report`、`experiment`、`plan`、`doc`、`dep`、`stmt`、`finding`、`usage`、`candidate`。过程记录 `r-` / `p-` / `t-` 走自己的号，不吃编号空间。
- `experiment` 分角色号段（`schema.ID_SEGMENTS`：E 用 `""` 从 0 起，L 用 `"L"` 从 500000 起；`ROLE_SEGMENTS`），两者互不穿插。
- `Tx.alloc_id(kind, segment=…)`：在事务声明的表里检查该号是否已占用，占用则往后跳；跳完把 counters 推到最终号 + 1；越过号段上界抛 `IdExhausted`（不静默升位）。计数器是缓存，真源是表里已用掉的号；`verify` 会报 `counter_behind` / `id_gap`。
- `counters.json` 在提交块由写者锁内合并，不在锁外按旧缓存整份写回；`raise_counter_to` 用于继承补号场景。
- 稿号是另一套：`manuscriptids.next_manuscript_id` 按族在 `data/counters.json` 的计数器上发号（键 `manuscript`、`bmanuscript`、`emanuscript`、`enummanuscript`、`amanuscript`、`cmanuscript`、`dmanuscript`；族为 f/b/e-proof、e-num、a-report、c-analysis、d-research，另兼容 legacy 读档），与命题号、计划号无关；L 的 Lean 程序用独立号段（`formal-<id>.lean`），不是手稿族。

## 6. 事件与重放

- 事件形态：`{seq, ts, batch, op, table?, row?, actor, note, …}`；`op` 有 `upsert`（整行 last-write-wins）、`delete`（带 `key` 与被删整行，供审计）、`info`（只留审计读数，不改状态）、`commit`（批次标记）、`inherit_baseline`（继承基线锚点）。`seq` 从日志里最大 `seq` + 1（不从行数数），读尾与追加在写者锁内一步完成；批内本地 `+1`，批末写 `commit`。`batch` 是 `时间戳-pid-序号`，也是 `rebuild` 认批的依据。
- `Store.read_events` 遇坏行不中断，换成 `{op:"corrupt", raw}` 占位；`rebuild` 把坏行数记进 `corrupt_events`。`rebuild` 只重放带 `commit` 标记的完整批（历史无 `batch` 的事件按完整批处理）；半批整批跳过并计数 `batches_incomplete`。
- 重放：按主键 last-wins 折叠 `upsert`，按 `key` 删 `delete`，`inherit_baseline` 锚点到的批次要逐表核对「此刻主键集 == 锚点名册」与 counters（重放值不得大于锚点、锚点不得漏键）；通过后 counters 以锚点为准（手稿族/formal 等不在事件里的号段只能从锚点恢复）。对不上 ⇒ `StoreError`、不写任何快照。
- 返回读数：`applied` / `skipped` / `counters`、`batches_applied` / `batches_incomplete` / `events_replayed`、`corrupt_events`、`legacy_events_without_version`、`snapshot_rows_not_in_log` / `snapshot_ahead`、`baselines_applied` / `baselines`。
- **边界**：重建的唯一输入是事件。只在快照里、从未进事件的手改键/行会在重建后消失（`snapshot_rows_not_in_log` 会报数量与主键，但不会让重建失败）；`rebuild` 是灾难恢复手段，不是校验器。旧式继承曾截断日志，这类工作区若缺锚点且快照/计数器重放不出 ⇒ 拒绝重建（快照不动），要走 `agentflow repair --backfill-inherit-baseline`。

## 7. JSONL 与 JSON 的分工

- **表**用 JSON（可原子替换、可整表校验）；**事件、验证台账、交接手稿、产物台账、会话**用追加式 JSONL（逐行、可留审计、坏行可跳过）。
- 签用「一签一文件」`out/vsigns/<sha>.json` + 派生索引 `issued.json`（可重算）；V 的逐转验证行写 `verifications/<stmt_id>.jsonl`（在册）或 `verifications/pending/<sha>.jsonl`（未在册）。
- 产物台账 `ARTIFACTS.jsonl` 记 `sha256` 与 `kind`，收工门 `artifact_ledger` 会逐条重算：`missing` / `unreadable` 判 fail，仅 `changed` 记 pass + warning。

## 8. 一致性校验与复算

- `verify.verify_all(store)`：`_check_1` 起的一组跨表不变量（编号连续与号段、计数器、文献 ↔ 关系 ↔ 问题、实验 ↔ 依赖、稿 ↔ 依赖 ↔ 发现、引用前缀、引文回查、命题行与手稿载体、`proof_review` 无验证行等）；`--deep` 另开文献做引文复核。`agentflow --root <ws> verify` 以 0/1/2 三态退出。
- 复算命令（在 `agentflow/` 下，`$env:PYTHONIOENCODING='utf-8'`）：

```powershell
python -B -c "import sys;sys.path.insert(0,'src');from agentflow import schema as S;print(len(S.TABLES), sorted(S.TABLES))"
python -B -c "import sys;sys.path.insert(0,'src');from agentflow.store import Store;from pathlib import Path;s=Store(Path('D:/some/ws'));print(s.stats())"
python -B -m agentflow --root <ws> verify            # 0/1/2
python -B -m agentflow --root <ws> status            # 表行数与计数（status 看表；inspect stats 看错误动作计数）
python -B -c "from agentflow.store import Store; Store(__import__('pathlib').Path('<ws>')).rebuild()"  # 从 events.jsonl 重建快照（先备份；run rebuild 已退场）
```

一句话：表给人读与快速判定，事件给机器留底与重建；正常提交路径下两者一致，崩溃/坏行/只改快照会在 `rebuild` 的读数里显形，`verify` 报是哪一格。
