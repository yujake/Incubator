# 产物归属台账（`ARTIFACTS.jsonl`）

`tasks.artifacts` 记的是一次召唤引用了哪些产物，`documents.markdown_path` 记的是 G 交给成文的那份稿；两者都只回答单个对象自己的产出面。没有任何一处回答「这个路径归谁」——同一个路径可能被两个角色写过，「我要写的这个路径是不是别人的产物」事前也看不出来。产物归属台账补的就是这一层：它在工作区根下记一行一条的 `ARTIFACTS.jsonl`，说清谁在什么时候、以什么类别、产出了哪个路径的哪一份字节。

## 1. 它是什么，不是什么

| 面 | 16 张领域表 | `ARTIFACTS.jsonl` |
|---|---|---|
| 真身 | `schema.TABLES` 的 JSON 快照 | 工作区根的 JSONL 文件（`artifacts.LEDGER_NAME`） |
| 谁写 | `store.tx` 的提交块 | `artifacts.record` 直接追加（无锁、一行一条） |
| 事件流 | 每次写落一条 `events.jsonl` | **不进事件流** |
| 版本 | `schema_version` + 读期校验 | 没有版本号，读侧容忍缺字段 |
| 重建 | 可从事件流重建 | **不可重建**，盘上就是唯一真相 |

它不在 `schema.TABLES` 里，是刻意的：新表要人裁，而这一层要的只是工作区级台账，与 `DOC-SIGNATURES.jsonl`、`sessions/*.jsonl` 同一形态。代价也要说清：它不在 `rebuild` 的保护伞下；台账丢了没有重建手段，只能靠 `unowned()` 把「盘上有、台账里没有」的路径重新点出来。它也不是判据的执行者——只登记与核对，「这份产物该不该存在 / 可不可信」由各自的判据回答；`unowned()` 是它唯一的判断。

## 2. 一条记录

一条记录是一个 JSON 对象、一行。字段全集是 `artifacts.FIELDS`：

| 字段 | 填法 | 含义 |
|---|---|---|
| `at` | 框架现算 | 产出时刻（带本地时区偏移的 ISO） |
| `path` | 调用方给，框架归一 | **工作区相对**路径（posix 分隔符）；绝对路径或越界一律拒 |
| `sha256` | 框架现算 | 产出时磁盘内容的 sha256（字节级，不归一化） |
| `bytes` | 框架现算 | 字节数；与 `sha256` 同一次读盘得出，不允许各描述一版 |
| `producer` | 调用方给 | 生产者：角色名 / 实例级 actor / `M` / `tool:<名>` / 外部脚本名；空、含换行、超 120 字被拒 |
| `kind` | 调用方给 | 产物类别，受控词表 `ARTIFACT_KINDS`（`task-result`、`report`、`manuscript`、`f-proof-manuscript`、`experiment-log`、`script`、`file` 等） |
| `kind_unknown` | 框架现算 | 写侧用词表外的 `kind` 时允许照落，但记 `true` |
| `task_id` | 调用方给 | 属于哪一次召唤（可空） |
| `exit_code` | 调用方给 | 产生它的那次执行的退出码；「没跑过」就不许填 0 |
| `note` | 调用方给 | 人读的补充 |
| `instance_code` | 框架或调用方给 | **实例级绝对编码**（名册项出生号），归属判定的唯一键 |
| `instance` | 同上 | 与 `instance_code` 同值（兼容既有读者的格名） |
| `roster_name` | 框架给 | 名册名 / 召唤标签，只作展示 |
| `instance_why` | 框架给 | 没有 `instance_code` 时的原因（没有实例上下文 / 名册缺项 / 读不成）；有码时为空 |
| `identity_conflict` | 调用方/框架给 | 非空 = 这一笔没归因成功，要在读数里被看见 |
| `family` | 调用方给 | 稿的族（`f-proof` / `b-proof` / `e-proof` / `e-num`）；非稿产物为空串 |

`instance_code` 不能拿 `task_id` 或名册名顶：拿不到实例上下文时这一格留空，并在 `instance_why` 里说清是哪一种空。`summarize()` 会把「出现了没登记的生产者」报进 `unregistered`——未登记是**可见**，不是写入期否决（外部脚本的产出不许因为框架没登记这个名字就消失）。

## 3. 写侧：先核文件，再写台账

`record(root, path=…, producer=…, kind=…, …)` 的顺序是：查 `producer` 是否畸形 → 归一路径并查越界 → 查是不是目录 → 查文件是否存在 → 一次读盘算 `sha256` 与 `bytes` → 校验派生格 → 以追加模式写一行。任何一步不过都抛 `ArtifactError`，**一个字节都不写**：

- `producer` 空、含换行或超过 `PRODUCER_MAX_CHARS=120`；
- 路径越出工作区（相对路径 `..` / 绝对路径在根外）；
- 目标是目录（目录的 sha256 没有意义）；
- 文件不存在（钉不住内容的登记不是弱证据，是假证据）；
- `sha256` / `bytes` / `path` / `at` 这几个框架自算的派生格不成形（这档先记一条 `sysguard` 拒收读数，再拒）。

调用方有两个入口：`record`（失败抛异常，用在失败必须让这一笔整体失败的地方）与 `record_or_problem`（返回 `({}, 问题)`，用在「产物已经落盘后补记归属」的调用点——把失败收成读数，不许读成「产物没写成」）。

## 4. 读侧：五种状态与三种「为什么变了」

`verify_entries` 逐条把台账的 `sha256` 与盘上现版对拍，返回 `{path, status, sha256, sha256_now, producer, at, reason, explained}`：

| `status` | 判据 | 处置 |
|---|---|---|
| `ok` | 盘上 sha == 台账 sha | —— |
| `changed` | 文件在、读得出来，但 sha 不同 | 看 `reason` 与 `explained` |
| `missing` | 文件不在了 | 产物被删或搬走 |
| `not_a_file` | 路径现在是目录 | 形态变了 |
| `unreadable` | 读文件本身失败（`OSError`） | **没查成**，不是「不在了」 |

`changed` 再分三档（`CHANGE_REASONS`）：

| `reason` | 出现条件 | `explained` | 读法 |
|---|---|---|---|
| `superseded_by_later_registration` | 台账里后面还有一条同路径登记，且它钉的就是盘上现版 | `True` | 正常的追加登记，不用管 |
| `signed_after_registration` | 登记之后这份稿被盖了签块（签块改了字节） | `True` | 不用管 |
| `rewritten_after_registration` | 分不出上面两档 | `False` | 登记之后有人改了内容，要人看 |

`explained=False` 的语义是「**没找到解释**」，不是「确认被改」。`kind` 的读侧三态是另一根轴：取值在 `ARTIFACT_KINDS` 里记 `canonical`；不在词表里且行上没有 `kind_unknown` 记 `legacy`（词表生效前的老行，照读）；不在词表里且带 `kind_unknown` 记 `unknown`（新写却用了词表外的值，要人看）。`kind_flag_mismatch` 专数「行上写了 `kind_unknown=false`、取值却不在词表里」的那几行。`kind` 永远是盘上的原值，读侧不改写历史。

`summarize()` 给出 `entries` / `bad_lines` / `by_producer` / `unregistered` / `by_kind` / `kind_states` / `unknown_kinds` / `kind_flag_mismatch` / `status` / `changed_reasons` / `problems`。`owners_of(root, path)` 返回该路径的**全部**归属记录（按时间序）——同一路径被两个生产者登记过本身就是发现，只给最后一条会抹掉它。`unowned(root, paths)` 给定一组路径，返回没有归属登记的那些（工作区相对路径，排序）。`list_artifacts` 按 `producer` / `task_id` / `kind` 精确筛。`read_ledger` 返回 `(记录, 坏行说明)`，坏行不静默跳过。

## 5. 命令行入口（`inspect artifacts`）

| 动作 | 用法与读数 |
|---|---|
| `record <路径>` | `--producer <谁>` 必填，`--kind`、`--task-id`、`--exit-code`、`--note` 可选；成功 `0`，被拒 `2`（回 `ArtifactError` 原文） |
| `list` | 可加 `--producer` / `--kind` / `--task-id` 过滤；空台账也是 `0`，但会明说「还没登记过，不是登记过、没问题」 |
| `verify` | 逐条对账。`0` 全一致；`1` 有 `changed` / `missing` / `unreadable` / `not_a_file` 或台账坏行；`2` 台账空或读不成（空台账不是绿灯） |
| `owners <路径>` | 该路径的全部归属记录；`0` 有；`1` 台账里没有归属登记（「没人登记过」不是「没人产过」） |
| `unowned <目录或文件…>` | 目录会展开成文件；`0` 全有归属；`1` 有未登记路径；`2` 目标不成立 |
| `report [--out <文件>]` | 把台账渲染成 markdown；不给 `--out` 打到 stdout；给 `--out` 写到工作区相对或绝对路径 |

`--json` 对 `inspect` 组一律外层四格，`data.text` 是读数原文，逐字段契约见 [`CLI-CONTRACT.md`](CLI-CONTRACT.md)。

## 6. 与另外两个产出面的分工

| 问题 | 谁回答 |
|---|---|
| 这次召唤产出了哪些引用？ | `tasks.artifacts`（`table:id` 或 `file:<相对路径>`） |
| G 渲染的那份稿在哪？ | `documents.markdown_path` |
| 这个路径归谁？有没有人登记过？ | `ARTIFACTS.jsonl` + `owners_of` / `unowned` |
| 这份稿的内容被改过吗？ | `documents.content_sha256` + 签台账 |
| 盘上这份字节和登记时一样吗？ | `ARTIFACTS.jsonl` 的 `sha256` 对拍（`verify_entries`） |

前两个各答单个对象自己的产出面；「同一个路径可能被两个角色产出」正是这一层补的。

## 7. 当前样本（2026-12-24 现算）

对仓库根两份完整导出直接算（只读）：

| 工作区 | 条数 | 坏行 | 对账 | `changed` 理由 | `kind` 三态 |
|---|---|---|---|---|---|
| `demo/triangle` | 544 | 0 | ok 378 / changed 166 | 164 被后一条登记顶替、**2 条 `rewritten_after_registration`** | canonical 544 |
| `demo/my-research-6` | 168 | 0 | ok 97 / changed 71 | 71 被后一条登记顶替 | canonical 168 |

`triangle` 的 2 条 `rewritten_after_registration` 是 `explained=false`：登记之后有人改了内容、又找不到「后一条同路径登记」或「登记后盖章」的解释。它不是「确认被改」，是「没有找到解释」——要人看。未登记生产者读数：`triangle` 有 `D-strong` 1 条、`D-D#1` 1 条、`C-C1` 6 条；`my-research-6` 有 `G-G1` 4 条。这些名字不是角色名也不是 `tool:` 形态，写入期放行、读侧照实点名。

复算：

```powershell
python -B -m agentflow --root D:\Incubator\demo\triangle inspect artifacts verify
python -B -m agentflow --root D:\Incubator\demo\triangle inspect artifacts list --producer D-strong --kind research-report
```

## 8. 边界与已知限制

1. **追加没有 `fsync`，也没有跨进程锁**：同一工作区两个进程同时登记没有互斥声明；崩在缓冲未落盘时产物在盘上、台账里没有那一行——这正是 `unowned()` 能点出来的形态，所以它可发现，但值得在下一次动存储层时一起看。
2. **`rebuild` 不重建它**：台账是唯一真相。表文件被重建覆盖时，一份错的台账不会被纠正；台账丢了也没有重建手段。
3. **不判断产物该不该存在**：不查内容、不查签、不查验收；「该不该」归 `closing` 的 `artifact_ledger` 格与各自的判据。
4. **`exit_code` 是调用方给的**：`record` 只把它收成整数，不替调用方验证那次执行是否真的跑到；「没跑过就别填 0」是写侧纪律，不是它能自动判的。
5. `owners` / `unowned` 的「没有登记」是台账事实，不等于「没人产过」，也不等于「产出非法」。

常见故障的读法：`ArtifactError` 的文本里有相对路径与解析后的绝对路径（先让文件真的落盘再登记，不要手写一行台账糊过去）；`verify_entries` 的 `unreadable` 按 `OSError` 查盘，不当「文件没了」；`changed` 且 `explained=False` 先查是谁改了，正当修订就补一条新登记；`unowned()` 报出的路径要么补 `record`，要么确认它本来就是临时件。
