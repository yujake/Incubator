# 台账机制：写入、落盘、重建与读侧可见

16 张在用表的字段契约与文件清单见 `PART-LEDGER-AND-STORE.md`。这里往下走一层：一次写从工具调用到读侧看见，中间经过哪些锁、哪几次写盘、失败停在哪一档；事件日志与快照怎样配合；重建、校验、发号、幂等与租约各自守什么。

## 1. 三层模型

工作区的 `data/` 下有三类东西：

- **表快照** `data/<表名>.json`：`{"schema_version": 2, "rows": [...]}`。读侧（`Store.rows` / `Store.read`、Web、`verify`）读的是它。16 张在用表由 `schema.TABLES` 声明；`eval_results` 已退役（`schema.RETIRED_TABLES`），新工作区不建、写侧受控拒 `retired_table`，旧工作区的文件仍可读且带 `retired=true` 标记。
- **事件日志** `data/events.jsonl`：只追加。每次落盘同批追加整行 upsert（或 `delete` / `info` / `counters` / 继承锚点），末尾一条 `op="commit"` 标记。`Store.rebuild` 的唯一输入是它。
- **计数器** `data/counters.json`：`{"counters": {...}}`。它是发号的缓存，真源是各表里已用掉的号；`verify` 核两者是否一致。

外加 `data/.locks/`（表锁、写者锁与 `locktrace.jsonl`）、`data/.backup-*`、`data/archive/reset/<时间戳>-<pid>/`。正常提交下两者一致；崩在中间时日志是恢复依据，快照是读面缓存。

## 2. 一次写事务的完整路径

以 `doc.build_document` 为例（它是带发号、跨表校验与文件写的完整样本）：

1. **进事务**：`with store.tx("documents", "literature", "relations", "experiments", "eval_results", "statements", actor=…, note="build_document") as tx:`。`Store.tx` 先按 `LOCK_ORDER` 排好要取的表锁，**总是**并入 `counters`，滤掉已退役的表（`eval_results` 可以声明、用于读旧文件，但不取锁）。未知表在取锁前就报 `StoreError`。
2. **读**：`tx.rows(t)` 在表锁内从 `Store._load` 取一份行副本放进事务缓存；同一笔里多次读看到同一版。引用检查、`doc_id = tx.alloc_id("doc")`、`row.validate()` 都在事务体内完成；发号要求 `documents` 已声明，否则 `StoreError`。
3. **改**：`tx.upsert("documents", payload)` 按主键替换或追加内存里的行，记一条 `{op:"upsert", table, row, actor, note}` 事件；`tx.delete` 记 `op:"delete"` 并带被删整行与 `key`；`tx.info` 只记审计读数、不改状态；`tx.mark_dirty` 声明“就地改过 `tx.rows()` 的列表”。`Tx.alloc_id` 记一条 `table="counters"` 的事件：`{kind: 计数器键, allocated: 六位号}`。
4. **写文件（事务体内）**：`doc.build_document` 把 markdown 写到 `manuscripts/G/<doc_id>.md`，再读回字节 sha 记到产物台账。文件写失败抛错、整笔回滚；提交失败则可能留下“有文件、没行”的孤儿 md。
5. **提交前校验**：上下文退出后，按 `LOCK_ORDER` 遍历脏表，构造 `{schema_version, rows}` 并 `schema.validate_table`；再过写入期闸 `_refuse_fake_proof_review`（`evidence_kind="proof_review"` 必须有 V 那一签）与封野路（`note` 以 `tool:` 开头的事务不得对 `statements` / `dependencies` 做 `upsert`；只有纯 `delete` 放行）。校验失败时磁盘一字节未动。
6. **写者锁**：校验全过才拿 `_writer.lock`（提交阶段，默认等 30 秒）。`counters` 的内容在这里才定：`_merge_counters_for_commit` 读盘、按“不丢”合并、必要时往本批事件追加 `counters_commit_merged` 读数；继承锚点事件也在此时排到本批最后一条。
7. **追加事件**：`_append_events` 在写者锁内取新 `batch`（时间戳 + pid + 进程内序号）与 `seq`（日志最大 `seq` + 1），逐条写 `seq` / `ts` / `batch`，最后写 `op="commit"` 与 `rows` 计数，`flush` + `fsync`。事件先于快照，这是提交次序的核心。
8. **写快照**：逐张 `_atomic_write`（临时文件 → `fsync` → `os.replace`），`counters.json` 排最后；每成功替换一张，清空本进程的 `_load_cache`。`OSError` 被翻成 `StoreError`，报文说明“事务是否生效”。
9. **放锁**：逆序释放表锁；取过号的事务清掉 `_dirty_counters`。提交中途抛错时，日志里已有带 `commit` 的完整批次而部分快照可能还是旧的——`rebuild` 会按日志补齐（见 §3）。
10. **读侧可见**：另一个进程的 `Store.rows`/`read` 走 `_load`：`_stat_key` 现 `stat()` 取 `(mtime_ns, size)`，与缓存键不符就重读整份 JSON，并校验 `schema_version`；返回的行是逐行新建的 dict。`tx` 内的读则保证在前一笔提交落盘之后才取到这一版。

## 3. 提交次序与失败停在哪一档

校验失败（§2 第 5 步）：尚未拿写者锁、尚未写任何东西，整笔不生效。

`_append_events` 中途崩溃：这一批可能只写了前几行、没有 `commit` 标记，或最后一行是半截 JSON。`read_events` 把坏行换成 `{op:"corrupt", raw}` 占位；`rebuild` 只重放带 `commit` 的完整批次，无标记的整批跳过并记 `batches_incomplete`。此时快照尚未动，读侧看到的是旧状态。

`commit` 标记已落、快照写到一半失败：日志里这一批是完整的；已替换的表是新版，未替换的还是旧版。`rebuild` 重放这批后所有快照回到同一版。这也是为什么事件在前：反过来（先快照后事件）崩一次会留下“快照有、日志无”的行，`rebuild` 会把它静默丢掉。

`_atomic_write` 失败（磁盘满、只读盘、`os.replace` 被读者句柄挡住超过预算）抛 `StoreError`；若在提交块里，结论同上一段。`_REPLACE_BUDGET_S = 6.0` 秒、退避 0.02 秒起翻倍封顶 0.25 秒；`manuscriptids` / `programpaths` 复用同一个 `replace_file_with_retry`。

`Store.tx` 的提交块无条件拿写者锁，即便没有脏表或事件；`timeout` 同时约束表锁与写者锁。

## 4. 锁：固定顺序、等待有账

`LOCK_ORDER` 是死锁避免的唯一顺序：`search_requests → literature → lit_candidates → relations → analysis_reports → research_questions → conjectures → reprocess_requests → experiments → attack_plans → documents → statements → dependencies → review_findings → tasks → usage_ledger → counters`。`counters` 永远最后一把——任何取号都要它。事务按该顺序取齐它声明的表锁；多表事务若自己另取锁、顺序与之相反，就会与另一笔事务互等。

两类锁：

- **表锁** `data/.locks/<table>.lock`：`store.tx` 在进入上下文前按序取、退出后逆序放。持有期覆盖整笔事务（读、改、提交）。
- **写者锁** `data/.locks/_writer.lock`：`tx` 的提交阶段取；`init` / `rebuild` 不取表锁、只取这一把；`set_counters` 也取它。规则是“先全部表锁、再写者锁”，任何地方不许反过来。`init`/`rebuild` 只拿写者锁，因此它们与 `tx` 的提交互斥。

`filelock` 是 OS 锁，锁文件不含内容；进程死后残留的锁文件可安全删除。取锁经 `locktrace.acquire_lock`：同线程重入立即报；等不到时按退避重试（单次获取上限 10 秒、退避基数 0.1 秒、封顶 4 秒、总预算 90 秒，实际受 `tx` 的 `timeout` 夹住）；失败抛 `StoreError`，报文带次数与最后持有者。等待/持有过久、超时、重入才逐条落 `locktrace.jsonl`（`AGENTFLOW_LOCK_TRACE=full` 记全部）；锁等待走 `clock.await_io` 进主时钟的等待账。

`rebuild` 的写者锁超时 120 秒；`tx` 缺省 30 秒。等写者锁超时与等某张表锁超时的报文是分开的。

## 5. 原子写、读缓存与共享边界

`_atomic_write` 的形态固定：临时名 `<file>.<pid>-<tid>.tmp`（同目录）→ 写 → `flush` + `fsync` → `os.replace`。临时名带 pid 与线程号，两个并发写者不会抢同一个临时文件；替换按 §3 的预算重试；失败在 `finally` 清掉临时文件。

读侧不加锁，靠两件事把“读坏”缩到最小：单次落盘是整文件原子替换，读到的永远是某个完整版本；`_read_text_share_retry` 在 Windows 上遇到共享冲突时在 0.05 秒预算内自旋重试 40 次，耗尽仍如实抛。

`Store._load_cache` 是进程内缓存，键是表名，值存路径、`st_mtime_ns`、`size` 与解析好的 doc。命中前现 `stat()`；别的进程一写，mtime/size 变了就重读；本进程自己 `_atomic_write` 成功则整份清空。代价与边界：`read()`/`rows()` 出口只复制顶层，行里嵌套的 list/dict 仍与缓存共享——要改嵌套值请整格赋新对象，不要就地 `append`。缓存没有锁；最坏是同一份文件并发解析两次，不会读到半份。

`Store.read` / `rows` 在取数前会跑 `read_hooks`。目前唯一注册者是 tokenmeter 的 chargebatch：把攒着的 `tasks.tokens/usd` 写回先落下来，读的人不该看见记账窗口。钩子抛错不打断读，但记进 `_read_hook_errors`。

## 6. 发号与计数器

编号宽度 `schema.ID_DIGITS = 6`（`000000`–`999999`）。`schema.ID_COUNTERS` 覆盖 13 类主键字段（`lit`、`relation`、`question`、`conjecture`、`report`、`experiment`、`plan`、`doc`、`dep`、`stmt`、`finding`、`usage`、`candidate`）。`r-` / `p-` / `t-` 开头的检索请求、重抽取请求、任务行是过程记录，不走发号器。手稿七族与 `formal` 程序号是另一套键，住在同一个 `counters.json` 里（见 `MANUSCRIPT-NUMBERING.md`）。

`experiment` 分角色号段：`schema.ID_SEGMENTS = {"experiment": {"": 0, "L": 500000}}`，`ROLE_SEGMENTS` 把 E 映射到空段、L 映射到 `"L"`。计数器键由 `schema.id_counter_key(kind, segment)` 生成：`experiment` 与 `experiment:L`。带号段的类别，分配器只在本人那一段里找号，越段抛 `IdExhausted`，不静默跨段。

`Tx.alloc_id(kind, segment="")` 的步骤（以 `stmt` 为例）：

1. 要求 `counters`（`Store.tx` 总会并入）与目标表都已声明；否则 `StoreError`，不跳过占用检查。
2. 取本事务私有的 counters 副本：优先 `_dirty_counters`（同事务连续分配看到自己的推进），否则 `_load_for_write("counters")` 读盘且不进缓存。记下基线 `_alloc_base`。
3. 从 `counters[key]` 起在目标表已用主键里查占用；占用就往后跳（记 `alloc_id_skipped_occupied`）；越段抛 `IdExhausted`。
4. 把 `counters[key]` 写成 `发出的号 + 1`，记一条 `counters` 事件，返回六位号。目标行由调用方随后 `upsert`，与发号同一笔事务。

提交时 `_merge_counters_for_commit` 只处理本事务取过号的类别：取 `max(盘上值, 缓存值)`；没取过号的类别用盘上的值。若盘上值不等于本事务的基线，说明窗口里有别的写者（例如 `set_counters`），写一条 `counters_commit_merged` 事件（带方向与 `disk` / `cache` / `baseline` / `merged` 读数）。`set_counters` 拿写者锁直接写文件并同步进程内 `_dirty_counters`，但不写事件；`rebuild` 的 counters 由日志里的 `counters` 事件折叠（继承工作区再由 `inherit_baseline` 锚点定案），因此“拨低后重建”会回到日志值。`Tx.raise_counter_to(kind, used_id)` 只抬不降、不发号不烧号，给继承补号用；同样记 `counters` 事件。

`verify` 对编号的核对：`duplicate_id`（error）；`id_gap`（warning，不连续、缺哪几个）；`counter_behind`（error，计数器小于 `max(已用)+1`，继续分配会撞号）；`counter_overflow`（error）；`counter_table_missing`（warning，没查成）。

## 7. 幂等键、终态与租约

表里没有通用的 `row_version` 或 CAS；并发控制靠文件锁加应用层的幂等与“先到先得”。`documents.revision` 是审稿内容版本，不是并发令牌。

- **板项的幂等键**：`tasks.input_key` 是“同一件事只开一项”的键。义务型板项用带内容的键：`v-resubmit@<命题号>@<proof_sha256>`、`b-register@<命题号>@<被签正文 sha>`、`d-handoff@<猜想号>`、`tier@<命题号>` 等；开项前按 `input_key` 查已有行，重放不重复开。
- **唯一插入**：`Tx.insert_unique(table, row, key_field, id_kind=…)` 等价 `ON CONFLICT DO NOTHING`：先查后写同一把表锁内；冲突返回 `False` 且不 `alloc_id`（不烧号）；空键抛错；必须在 `store.tx` 内用。
- **终态先到先得**：`tasks` 的 `finish` 幂等；`Task.validate` 拒“pending/running 却已有 ended_at”，终态一旦写下不能回改；`void_items` 对已 `done` 的项零写入。
- **认领与租约**：`search_requests`、`reprocess_requests` 带 `claimed_by` / `lease_until` / `attempts`，`lit_candidates` 带 `claimed_by` / `lease_until` / `claimed_at`。`store.make_lease(sec)` 生成 UTC 到期时刻，`store.lease_expired(until)` 判过期；认领在 `store.tx` 里读行、核“持有者是否别人且租约未到期”，通过后写 `claimed_by` 与新 `lease_until`；过期即可被重新认领。这是行上的应用层字段，不是数据库锁。
- **稿文件的认领**在 `runs/manuscript-claims.json`，由 `manuscriptids.claim_for_write` 维护，互斥键 `(instance_code, 稿路径)`，跨进程文件锁（见 `MANUSCRIPT-NUMBERING.md`）；与表锁无关，也不在事件日志里。

## 8. 校验（verify）与重建（rebuild）

`verify.verify_all(store, deep=False, …)` 分 14 段（`_check_1`…`_check_14`），每段写 `rep.checked[名] = 条数`，读不成写 `None`（三态）。`Issue` 分 `error` / `warning`，`rep.ok` 只看有没有 error。覆盖逐表 schema 与 `duplicate_id`、编号连续与 counters、跨表引用（文献/关系/问题/依赖/稿件）、引文回查（`--deep` 重开文献）、`statements` 的出处/`derived_from`/`proof_review`、命题的 `manuscript_id` 能在盘上找到（`statement_manuscript_missing`）、报告里的字段级引用（warning）、旧 `reports/` 布局警告。`agentflow --root <ws> verify` 的退出码：0 无 error；1 查过有 error（`--strict` 时 warning 也算）；2 没查成（`StoreError`）。`verify` 读表不加锁、逐表读，若恰好跨过一次提交，可能看到“旧表 A + 新表 B”的跨表错位；单张表文件总是完整版本。

`Store.rebuild(backup=True)` 在写者锁内从 `events.jsonl` 重建全部快照，先备份到 `data/.backup-*`：

1. 读全部事件；坏行标成 `op="corrupt"` 并计入 `corrupt_events`；无 `batch` 的历史事件按完整批处理。
2. 只重放带 `op="commit"` 的批次；半批整批跳过，计 `batches_incomplete`。
3. 折叠：`upsert` 按主键 last-write-wins；`delete` 按 `key` 删；`info` 不改状态；`counters` 事件把 `allocated` 折成 `max(当前, allocated+1)`；`inherit_baseline` 是校验点。
4. 遇到 `inherit_baseline`：核对版本、逐表主键集 == 锚点声明、counters（重放值不得大于锚点、锚点不得漏键）；通过后 counters 以锚点为准（手稿族与 `formal` 号段只能由锚点带回）；不符即抛 `StoreError`，不写快照。
5. 重放结束，比对盘上快照：`snapshot_rows_not_in_log` / `snapshot_ahead` 报“快照有、日志从未有过”的行数与主键（**只报不拒**）；`applied` / `skipped` / `events_replayed` / `batches_applied` / `baselines_applied` 等一并返回。
6. 写快照（`_atomic_write`）。旧式继承曾截断日志：这类工作区若有 `data/inherit-ledger.json`、日志无锚点、快照/counters 重放不出，则拒绝重建（快照不动），报文指向 `agentflow repair --backfill-inherit-baseline` 或重新继承。

重建的唯一输入是事件：只在快照里、从未进过事件的手改行或诊断字段，重建后会消失；`snapshot_rows_not_in_log` 会让它可见但不会让重建失败。`rebuild` 不跑写入期闸（`_refuse_fake_proof_review`、封野路），那是写路径的职责；历史缺陷由审计期 `verify` 点名。`rebuild` 是灾难恢复与对账工具，不是校验器。

## 9. 迁移与修复

- **版本拒读**：`_check_version` 在读 `counters.json` 与每张表时比对 `schema_version`（现版 2），不符抛 `StoreError`（fail-closed）。
- **v1 概念并表**：`concepts` 老表已并入 `statements`（`kind="concept"`）。`rebuild` 的 `_fold_moved_tables` 把 v1 事件/快照里的老表行折进新家、重发号并改写引用，映射落 `out/migrate-map.jsonl`；`store.rows("concepts")` 给带指路的受控错（“已并走”），不是“未知表”。
- **重置与修复**：`init(force=True)` 先把旧表、旧日志与 counters 归档到 `data/archive/reset/<时间戳>-<pid>/`，再建空表空日志。`agentflow repair --backfill-inherit-baseline` 补旧继承锚点；`agentflow repair --fix-void-sha` 修历史 16 位 sha（缺省 dry-run）。程序命名迁移在 `programmigrate.py`；`eval_results` 只读兼容、不再写。

## 10. 复算与边界清单

在 `agentflow/` 下：

```powershell
$env:PYTHONIOENCODING='utf-8'
python -B -c "import sys;sys.path.insert(0,'src');from agentflow import schema as S;print(len(S.TABLES), sorted(S.TABLES));print(S.SCHEMA_VERSION, len(S.ID_COUNTERS), S.ID_SEGMENTS)"
python -B -m agentflow --root <工作区> verify
```

需要记住的边界：表锁只护写者，读侧不加锁；`_load_cache` 不跨进程、嵌套值共享；`counters.json` 是缓存，手改或 `set_counters` 后以 `verify`/`rebuild` 为准；派生读数（`bits.grade` 由 `evidencebits.derive_grade` 现算，`closing` 八格与 `verify` 每次重算）不另建物化表；事件日志不含手改快照与 `set_counters`；`verify` 的 `checked=None` 是“没查成”，不是“查过没问题”。表字段与 16 表清单另见 `PART-LEDGER-AND-STORE.md`；稿号与程序号另见 `MANUSCRIPT-NUMBERING.md`。
