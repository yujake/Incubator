# CLI 契约：`inspect` 组的 `--json` 输出

本文只讲机器可读的那一份输出：脚本怎样判断「这次查成了没有」、每张读数里有哪些字段、哪些命令仍保留旧形状。人读用法见 [`USER-GUIDE-CLI.md`](USER-GUIDE-CLI.md)，网页那一侧见 [`USER-GUIDE-WEB.md`](USER-GUIDE-WEB.md)。

## 1. 为什么要有统一外壳

本系统的读数守三态纪律：查过了没问题、查过了有问题、没查成，三件事不许用同一个值表示。命令行的退出码是 `0 / 1 / 2`；在 `--json` 这一面，`inspect` 组统一用同一层外壳：

| 键 | 类型 | 含义 |
|---|---|---|
| `ok` | bool | 这一趟做成了没有；恒等于 `退出码 == 0` |
| `state` | str | `checked` / `failed` / `unknown`，与 `0 / 1 / 2` 一一对应 |
| `data` | object | 这条命令自己的读数（逐条见第 5 节） |
| `problems` | list[str] | 要人看见的条目：stderr 原话、读数层的问题码，每条一行文本 |

`state` 与退出码由同一处换算（`0 → checked`、`1 → failed`、`2 → unknown`），外壳不另作判断。没有通过时 `problems` 必定非空：命令自己没把原因打到 stderr 的（例如 `doctor`、`cache`），外壳会补一句指路，让读者去 `data` 里看逐项原因。

读一份输出时，先看 `state`，再看 `data`。`state="unknown"` 时 `data` 里的 `0` 不是「没有」，而是「没读到」。

## 2. 两条路径：哪些命令套外壳，哪些保持旧形状

同一条命令可以按组名写（`agentflow inspect stats gates --json`），也可以按旧名写（`agentflow stats gates --json`）。分组名只是别名，旗标、缺省与退出码完全相同；差别只在 `--json` 要不要套外壳。

| 路径 | `--json` 形状 | 说明 |
|---|---|---|
| 从 `inspect` 组走 | 外层四格（`ok` / `state` / `data` / `problems`） | 组内十条一律套壳，这是新入口的契约 |
| 旧名 `status-report` / `evidence` / `artifacts` / `analyze` | 外层四格 | 这四条的 `--json` 与本轮一起加入，没有旧形状可保留 |
| 旧名 `stats errors`（不带 `--readout`） | 读数层五键：`checked` / `state` / `reason` / `data` / `problems` | 旧消费者逐字钉着的老形状 |
| 旧名 `stats errors --readout` | 读数层五键（`data` 换成新键集，含 `categories`） | 与 `flow` / `cost` / `gates` 同一形状 |
| 旧名 `stats flow|cost|gates|all` | 读数层五键 | 与 `inspect stats …` 的 `data` 同值，只是没被翻成四格 |
| 旧名 `tools` / `cache` / `budget` / `doctor` / `verify` | 各命令原生的那份 JSON | 已经有消费者，旧路径一个字节都不改 |

`inspect <成员> --json` 的做法是：让原命令照常打印，把 stdout 收起来装进 `data`（已经是读数层五键的，就把它的 `data` 摊进外层、把 `reason` 等并入 `problems`；已经是四格的幂等放行），stderr 的每一行原样进 `problems`，最后把退出码原样返回。所以外壳与退出码不会分家。

## 3. `data` 的三种来源

- 结构化读数：`tools` / `budget` / `verify` / `doctor` / `cache` / `stats`。`data` 就是这条命令原来那份 JSON 对象。
- 读数层：`stats` 的四张表（`errors` / `flow` / `cost` / `gates`）。键集写在 `readouts.READOUT_DATA_KEYS`。
- 尚未结构化输出：`status-report` / `evidence` / `artifacts` / `analyze`。`data = {"text": "<原始输出>"}`；这不是结构化，但也没有丢掉原文。要结构化结果，看原文点名的落盘文件（例如 `status-report` 的 `out/report/STATUS-<ts>.json`）。

## 4. 逐条契约（`inspect` 组十条）

以下每一条都只写当前的实现口径；字段为 `data` 的键，除注明外均恒在。

### 4.1 `inspect status-report`

- 用途：只读台账与手稿，生成项目状态报告；零模型调用。
- 参数：`--since <ISO 前缀>`、`--out <目录>`、`--json`。缺省落 `<工作区>/out/report/STATUS-<ts>.{md,json}`。
- `data`：`{"text": "<报告原文>"}`；结构化那一份在它落盘的 `.json` 里。
- 三态：`0` 报告已落盘；`2` 工作区不在盘上、打不开，或落盘后产物归属登记失败。`--out` 应在工作区内：越界路径会被产物台账拒收，命令按失败报（退出码 2）。
- 实现：`statusreport.write_status_report` 收集并落盘，`cli.cmd_status_report` 打印。

### 4.2 `inspect stats`

- 用途：四张只读读数与一张合计。`errors` 是错误动作计数，`flow` 是动作分布，`cost` 是花费与 token，`gates` 是收工门八格。
- 参数：`stats <errors|flow|cost|gates|all> [--root <工作区>] [--json]`；`gates` / `all` 另收 `--project-dir`、`--report`（不给，依赖它们的那几格记 `unknown`）；`errors` 另收 `--readout`（切到新五键形状，`data` 含 `categories`）。
- `data`（外层摊平之后）：
  - `errors`：默认是老形状的 `by_role` / `role_total` / `total` / `system` / `system_total` / `state_readings` / `state_readings_total` / `process` / `process_by_role` / `classes` / `class_state` / `samples` / `spans` / `run_boundary` / `checked` / `state` / `reason` / `sources`；加 `--readout` 后是 `readouts.ERRORS_DATA_KEYS` 那一份（把 `categories` 带上）。
  - `flow`：`roles` / `totals`。
  - `cost`：`by_role` / `by_scope` / `total`。
  - `gates`：`cells` / `counts` / `machine_pass` / `m_says_done` / `can_close` / `closable` / `verdict` / `closing_verdict` / `refusal`。
  - `all`：`errors` / `flow` / `cost` / `gates` 四栏。
- 三态：`0` 查过了（全 0 也算）；`2` 没查成；没有 `1`。这一层不是判据，不判「错误太多」。
- 会话身份：`gates` 没有 `--sid`。不给运行号 ⇒ `delivery`、`user_pending` 如实记 `unknown`，`problems` 点名 `no_session`。要看某一趟的收工门用 `agentflow run closing --sid <号>`；要看整个工作区在等什么用 `agentflow incubate inbox`。
- 实现：`readouts.READOUTS` 的表（`stats` 只选呈现与翻退出码）；`gates` 与 `closing` 共用同一个 `closing_verdict`。

### 4.3 `inspect evidence`

- 用途：证据面两件只读检查，外加一条已退场的旧路。`verify <运行目录>` 核对 `out/run-N/evidence.json` 的全文引用；`store <项目目录>` 盘点 `.fulltext` 正文库。
- 参数：`evidence <verify|store|migrate> <目标> [--apply] [--json]`。`--apply` 是 `migrate` 退场前的开关，今天不起作用。
- `data`：`{"text": "<读数原文>"}`。
- 三态：`0` 查过、都对得上；`1` 查过了、有坏引用或页号不符（`verify`）；`2` 没查成（目标不在、读不了、没有 `evidence.json`）。`migrate` 是受控退场：打印替代指引并以 `2` 结束，不是静默消失，也不是成功。
- 实现：`_evidence_verify` / `_evidence_store` 调 `fulltextstore.verify_ref` / `inventory`；`migrate` 直接走受控退场。

### 4.4 `inspect artifacts`

- 用途：工作区级产物归属台账 `ARTIFACTS.jsonl`。`record` 登记、`list` 列出、`verify` 核哈希、`owners` 问归属、`unowned` 找没归属的、`report` 渲染成 markdown。
- 参数：`artifacts <action> [目标…] [--producer/--kind/--task-id/--exit-code/--note/--out] [--json]`。`unowned` 的目标可重复、目录会被展开；`report --out` 不给就打到 stdout。
- `data`：`{"text": "<台账渲染原文>"}`。
- 三态：`0` 做成了 / 核对都一致 / `unowned` 一个都不缺；`1` 查过了、有 `changed` / `missing` / `unreadable` / `not_a_file` 或台账坏行（`verify`），`owners` 没有归属登记，`unowned` 找出未登记路径；`2` 没查成（空台账上的 `verify`、给了坏目标、登记被拒）。`record` 的 `--exit-code` 用来说明产生它的那次执行结果，「没跑过」就别给。
- 实现：`cli.cmd_artifacts` 按 action 分派到 `artifacts` 模块。

### 4.5 `inspect analyze`

- 用途：C 的关系分析，零模型调用。已实现的四类：`hottest`（最热概念）、`cold`（最冷概念）、`gaps`（缺口）、`paths`（两概念间的路径）。此外 `--text` 走 `C.handle()` 分派。`--help` 的 choices 里还列了 `proof_chain`，但当前分派没有这一支，会以「未知 kind」退出码 2 报错。
- 参数：`--kind`、`--a` / `--b`（`paths` 必给）、`--top-n`、`--max-paths`、`--max-len`、`--request`、`--text`、`--submit-requests`（只对 `--kind gaps` 生效）、`--json`。`--root` 写在组名或成员之前。
- `data`：`{"text": "<分析报告原文>"}`；有结构的报告由 `agent_c` 落 `analysis_reports`。
- 三态：`0` 给出了结论；`1` 查过了、报告里有阻断（典型是关系表为空，统计不出热度）；`2` 没查成（未知 kind、概念解析不到、`paths` 缺 `--a/--b`、`--submit-requests` 用错档）。
- 实现：`cli.cmd_analyze` → `agent_c` 的对应分析入口。

### 4.6 `inspect tools`

- 用途：列出工具层按角色装配的结果（「角色即权限面」的可打印事实），并顺带给出只读角色写面的核对。
- 参数：`--role <A–H/V/L/M>`、`--json`。缺省看总数与逐角色工具数。
- `data`：`tools` / `count` / `loaded_modules` / `skipped_modules` / `lean_off_modules` / `params_checked` / `context_budget`。
- 三态：`0` 装配与读数成立；`2` 没查成（工具层装配失败）。Lean 开关只影响 `formal_tools` 是否装配：2026-12-24 本机带工作区实跑为 Lean 关 126 件 / 17 模块、Lean 开 129 件 / 18 模块；同一天裸 `tools.build_registry()`（不带 store）是 113 / 116。以当次命令输出为准。
- 实现：`tools.build_registry()` 装配，`cli.cmd_tools` 呈现；与运行期装配同一份实现。

### 4.7 `inspect cache`

- 用途：两档提示词缓存（Lean 开 / 关）。`status` 只读，报落盘、新鲜、覆盖与缺段；`warm --lean on|off|both [--dry-run]` 真预热会花钱，`--lean` 必给。
- 参数：`cache <status|warm> [--lean …] [--dry-run] [--cap-usd …] [--model …] [--readings …] [--json]`。
- `data`：`schema` / `at` / `readings` / `lean_now` / `prompt_version` / `key` / `workspace` / `tiers` / `active` / `reminder` / `verdict`。`tiers` 逐档给落盘、新鲜、覆盖与缺谁；`verdict` 是总判词。
- 三态：`0` 新鲜且覆盖齐；`1` 查过了、缓存不新鲜或缺段（`verdict` 与 `tiers` 点名）；`2` 没查成。
- 实现：`cachectl`（命令行与网页按钮读同一份实现）。

### 4.8 `inspect budget`

- 用途：这一趟的总预算：看、设、追加。`--set` 覆盖式设总额，`--add` 追加一笔，追加在运行期生效（下一个花钱闸门就读到新上限）。
- 参数：`--status`、`--set <usd>`、`--add <usd>`、`--project <名字>`、`--projects-dir <目录>`、`--by`、`--note`、`--fallback-usd`、`--json`。
- `data`：`tri` / `reason` / `path` / `exists` / `source` / `total_usd` / `spent_usd` / `remaining_usd` / `exceeded` / `added` / `problem`。
- 三态：`0` 读到了（没设预算也是 0，`source` 说明「不限量」）；`2` 没查成。
- 实现：`budget` 模块的寄存器读写；`budget.json` 落在 `--root`（或 `--project` 指向的项目根）。
- 注意：`budget` 与 `project` 不看顶层 `--root` 来推 projects 落点。`--projects-dir` 的优先级是：显式旗标 > `AGENTFLOW_PROJECTS_DIR` > 设置文件 `workspace.projects_dir` > 包位置推出的 `projects/`。

### 4.9 `inspect doctor`

- 用途：体检这台机器能做哪些事，不调模型、不花钱。检查项是 `model_key`、`lean_enabled`、`prover`、`lean_selfcheck`、`mathlib_root`。
- 参数：`--json`、`--selfcheck`。`--selfcheck` 只做包内源码自检：逐文件 compile，不探测工具链、不编译 Mathlib、不花钱。
- `data`（普通体检）：`model` / `provers` / `lean_enabled` / `lean_enabled_source` / `formal_mode` / `lean_ready` / `can_do_formal` / `lean_path` / `lean_version` / `mathlib` / `lean_selfcheck` / `checks`。`checks` 是逐项读数 `[{"name", "state", "detail", "fix_hint"}]`，`state` 取 `ok` / `fail` / `unknown` / `off`；没通过且可修项带 `fix_hint`。
- `data`（`--selfcheck`）：`checked` / `files` / `scanned` / `reused` / `problems` / `ms` / `root` / `unreadable` / `checks`。
- 三态：`0` 所有检查项都 `ok`；`1` 查过了、有可选/环境项未配（Lean 关着就是这一档：`lean_enabled=off`；这是**受支持档位，不是缺陷**）；`2` 没查成（探测本身不成立）。`--selfcheck` 是 `0` 干净 / `1` 有坏文件 / `2` 没查成。
- 实现：`toolchain.toolchain_report` + `leantoolchain.lean_selfcheck_reading`，判定在 `cli.doctor_checks` 一次做完，人读与 JSON 同源。

### 4.10 `inspect verify`

- 用途：校验全局不变量（关系、引文、台账一致性）。`--deep` 会重新打开文献复核引文（慢）；`--strict` 把警告也算失败。
- 参数：`--deep`、`--strict`、`--json`。
- `data`：`ok` / `deep` / `checked` / `errors` / `warnings` / `error_count` / `warning_count` / `unprocessed_literature`。
- 三态：`0` 没有 error；`1` 有 error（`--strict` 时 warning 也算）；`2` 没查成。
- 实现：`verify.verify_all`；判定逻辑不在 CLI 里。

## 5. 三条使用规矩

1. 先看 `state`，再看 `data`。`unknown` 时 `data` 里的 0 不是「没有」，是「没读到」。
2. `problems` 是逐行文本（外壳里不做结构化）；要机读的细节看 `data`。
3. 别按 `--help` 猜字段：本文每一节就是那张表。改 `data` 键集时，契约、测试与这份文档要一起改。

## 6. 退出码速查

| 命令 | `0` | `1` | `2` |
|---|---|---|---|
| 大多数 `inspect` 成员 | 读到了 / 做成了 | 查过了、有问题（`analyze` 有阻断、`verify` 有 error、`artifacts` 对不上、`cache` 不新鲜、`doctor` 有缺） | 没查成 |
| `inspect stats` | 查到了（含全 0） | —（不判） | 没查成 |
| `inspect doctor --selfcheck` | 干净 | 有坏文件 | 没查成 |

`state` 恒为 `checked / failed / unknown` 之一，分别对应 `0 / 1 / 2`。`unknown` 绝不是通过。
