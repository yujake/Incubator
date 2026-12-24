# 用户指南：命令行（CLI）

命令行是这套研究框架的原始入口：建工作区、对主控 M 说一句话、看读数、答问、叫停、跑收工门，都在终端里完成。网页那一侧见 [`USER-GUIDE-WEB.md`](USER-GUIDE-WEB.md)，`--json` 的逐字段契约见 [`CLI-CONTRACT.md`](CLI-CONTRACT.md)。

## 1. 入口与全局约定

在仓库根安装（`pyproject.toml` 在 `agentflow/` 里）：`python -m pip install -e agentflow`。不想装也可以从源码树跑：设 `PYTHONPATH=D:\Incubator\agentflow\src`，再 `python -B -m agentflow --version`（`agentflow 1.0.0`）。`agentflow`、`python -m agentflow`、`python -m agentflow.cli` 是同一入口。

- **`--root` 是全局旗标，写在子命令前面**；缺省 = 当前工作目录。`agentflow --root <工作区> status` 正确，`agentflow status --root <工作区>` 会被判成未知参数（退出 `2`）。只有 `start` 自己也收 `--root`（两边同义）。缺省只有一处算法：`init` 建在哪，`status` 就读哪。
- **只开网页那一档例外**（`web`、不带任务的 `start --watch`）：找当前目录下最近的已初始化工作区。`doctor` 不读工作区。
- **projects 落点由 `--projects-dir` 定，`project` / `budget` 不看 `--root`**：显式旗标 > `AGENTFLOW_PROJECTS_DIR` > 设置文件 `workspace.projects_dir` > 包位置推出的 `projects/`。只有 `start` 在「给了 `--root` 而没给 `--projects-dir`」时改写成 `<root>/projects`。**两者都不给会写进仓库真实的 `projects/`**。
- 其它全局开关：`--config`（缺省 `<root>/config.yaml`）、`--no-color`、`--plain`（ASCII）、`--version`、`--help-legacy`（旧名→新路径全文对照）。

## 2. 命令总览：四组、三十条

`agentflow --help` 把命令归成四组。**组内地名就是旧名，旧名本身也仍可直接敲**（一个都没删）；分组名不是子命令：`agentflow inspect stats cost` 在解析前就折回 `agentflow stats cost`，旗标、缺省、退出码完全相同。

| 组 | 成员 | 用途 |
|---|---|---|
| `incubate` | `init` `start` `stop` `status` `answer` `inbox` `submit` `interject` | 把一趟研究开起来、管起来 |
| `inspect` | `status-report` `stats` `evidence` `artifacts` `analyze` `tools` `cache` `budget` `doctor` `verify` | 只读的读数与检查 |
| `run` | `topic` `pipeline` `run-a` `run-b` `run-agent` `repair` `rebuild` `project` `closing` `reconcile-orphans` | 流水线、角色循环与维护 |
| `serve` | `web` `demo` | 网页与离线演示（`demo` 已退役） |

最常用的形状：`agentflow init` 建工作区，`agentflow start --task "…"` 对 M 说话，`agentflow status` 看表，`agentflow stats gates` 看八格，`agentflow inbox` 看谁在等，`agentflow answer …` 作答，`agentflow interject …` 插话，`agentflow stop` 叫停，`agentflow closing --sid …` 跑收工门，`agentflow verify` 与 `agentflow doctor` 做体检，`agentflow status-report` 出报告，`agentflow artifacts` 看产物台账，`agentflow analyze` 跑关系分析，`agentflow tools` 看工具面，`agentflow cache` 看提示词缓存，`agentflow budget` 看钱，`agentflow evidence` 核证据，`agentflow project` 管项目，`agentflow run-agent` 真跑角色循环，`agentflow repair` 做存量修补，`agentflow web` 起只读网页，`agentflow demo` 已退役。每条的具体旗标看 `--help`。

## 3. 工作区与说话

### 3.1 `init`

工作区是任意目录：台账落 `<工作区>/data/`（16 张在用表；`eval_results` 已退役，只在旧盘可读），书架落 `library/`。

```powershell
$WS = "D:\Incubator\temp\my-ws"
python -B -m agentflow --root $WS init
```

初始化只有一条算法：**扫一遍盘 → 只有出现与系统默认同名的路径才提醒确认 → 只补缺**。没有重名（空目录、不存在的目录、只有你自己的文件）就静默初始化，原有文件一个字节都不覆盖；有重名时非交互或 `--no-ask` 按「未确认」退出 `2`、零写入，确认无误加 `--yes`（`--allow-foreign-entries` 同义）。`--force` 会覆盖已有数据，危险。`--seed-literature` 把种子 PDF 投进**输入区** `reference/`（只放文件、不写台账，不算证据）。`--inherit-from <源工作区>` 按引用闭包继承文献、命题、手稿与实验产物；`--preserve-ids` 保留源实体号/稿号（仅空目标单源首次继承），缺省按族压实重编号；`--dry-run`/`--json` 只算不写、给读数。

### 3.2 `start`：对主控 M 说一句话

`start` 是统一入口：**给一句话，就是你对主控 M 说的那句话**——先把工作区准备好（该补就补），再按「M 在不在跑」分两支：

- 台账里有 `status=running` 的主控 ⇒ 这句话投进它的收件箱（写进会话事件流，主控下一步读到），**不另起第二趟**；
- M 没在跑 ⇒ 用这句话起一趟（`run-agent M --task …`）。

网页的 `/api/run`、`/api/task` 与这条 `start` 共用同一个 `startup.speak`，所以「发话起真机」与「插话」没有区别。`--mode` 不写就是 `auto`：没给 `--project` ⇒ 在当前工作区跟 M 说话；给了 `--project` ⇒ 按落点推断（无台账走项目工作区那一趟，有台账走十角色循环）。

| `--mode` | 跑什么 | 缺省预算 |
|---|---|---|
| `auto`（缺省） | 按上文推断 | 看推断结果 |
| `research` | 十角色循环（M + `--subagents`） | 不限量 |
| `role` | 只跑一个角色循环（`--role` 必填） | 不限量 |
| `topic` | 端到端主题跑，不召唤角色 | 1.0 美元 |
| `project` / `cold` / `warm` | 项目工作区（冷/热启动） | 0.5 美元 |

`--dry-run` 只打印计划：不建目录、不写字节、不调模型、不起 Lean 自检子进程。`--json`：`--dry-run` 一档是 `START_PLAN_KEYS`（`mode / task / workspace / project / model / budget / lean / summons / writes / spend`）；`--watch` 不带任务一档是 `{url, root, sid, round}`；其余档透传对应路的运行记录。`--watch` 起网页并打印 URL / 工作区 / sid / 当前轮，可加 `--allow-writes`、`--token`、`--port`、`--open`。

`--resume` 从检查点续跑：`--task` 要给回原话（任务指纹不一致 ⇒ 退出 `2`）；`--rounds > 1` 只跑没做过的轮，单趟接着上一趟停下的那一步之后。停机开关还在盘上时，续跑第 0 步就收工——先 `stop --clear`。问用户时缺省一直等到有人答；`--user-wait-sec 0` 登记后立刻停下（退出 `3`）；`--no-ask` 把「要问用户」确定性拒掉、按最保守做法继续并写进结论，**不把没问当成默许**。`--rounds` / `--report-every` 是多轮自主跑；`--stop-file` 是外部停止开关。`start --help` 的完整说明如下——这就是 `start` 当前对外承诺的全部旗标。

<!-- START-HELP:BEGIN -->
```text
usage: agentflow start [-h] [--task TASK] [--mode {auto,topic,role,research,project,cold,warm}]
[--role {A,B,C,D,E,F,G,H,V,L,M}] [--project NAME] [--root ROOT] [--projects-dir PROJECTS_DIR]
[--start {auto,cold,warm}] [--out OUT] [--books BOOKS] [--books-limit BOOKS_LIMIT] [--text-store-dir
TEXT_STORE_DIR] [--seed-literature] [--budget-usd BUDGET_USD] [--lean [{on,off,auto}]] [--watch]
[--dry-run] [--json] [--host HOST] [--port PORT] [--open] [--token TOKEN] [--allow-writes]
[--no-settings-write] [--max-calls MAX_CALLS] [--prompt-version {v1,v2-lean}] [--fulltext]
[--no-fulltext] [--retrieval-limit RETRIEVAL_LIMIT] [--extract] [--extract-rounds EXTRACT_ROUNDS]
[--model MODEL] [--drive DRIVE] [--subagents] [--semantic-review] [--experiment-reasoning] [--yes]
[--allow-foreign-entries] [--provider PROVIDER] [--max-steps MAX_STEPS] [--wall-clock-sec
WALL_CLOCK_SEC] [--rounds ROUNDS] [--report-every REPORT_EVERY] [--sid SID] [--resume] [--selfheal]
[--apply] [--no-selfheal] [--user-wait-sec USER_WAIT_SEC] [--no-ask] [--stop-file STOP_FILE]
统一入口：给一句话，就是你对主控 M 说的那句话 —— 先把工作区准备好（该 init 就 init），再把它投给 M。`--mode` 不写时：没给 --task 且给了 --watch ⇒
只开网页；给了 --project 则按该项目推断（没有台账 ⇒ 项目工作区那一趟，有台账 ⇒ 十角色循环）；没给 --project ⇒ 在当前工作区里跟 M 说话。 M 已经在跑（台账里有
status=running 的主控）⇒ 这句话投进它的收件箱，不另起第二趟；M 没在跑 ⇒ 用这句话起一趟（run-agent M --task …）。网页的 /api/run 与
/api/task、CLI 的这条 start 走同一个实现（startup.speak），所以「发话起真机」与「插话」没有区别。 工作区准备好 =
一律扫一遍盘：没有与系统默认同名的路径就静默初始化（只补缺，原有文件一个字节都不覆盖；空文件夹 /
没有文件夹是这一类里的特例）；有重名就先提醒确认，确认后只补缺。--allow-foreign-entries 与 --yes 同义，只在重名确认那一步表示「已确认」——
它不是「能不能用这个目录」的开关。 缺参数时报的是人话并点名该给哪个旗标（不是 argparse 那句 the following arguments are required）。 --dry-run
只打印将要发生的一切：不建目录、不写字节、一次模型都不调、也不起 Lean 自检子进程。 --watch 起网页并打印 URL / 工作区 / sid / 当前轮；不带 --task
时只开网页（一直开着，Ctrl-C 停），带 --task 时先投或起、再边跑边可监督。 --json 的键集合：--dry-run 那一档逐字等于 cli.START_PLAN_KEYS（mode
/ task / workspace / project / model / budget / lean / summons / writes / spend）；--watch 不带任务那一档是
{url, root, sid, round}；其余档透传给对应那条路自己的 JSON（run 的运行记录 / run-agent 的运行记录）。 options: -h, --help show
this help message and exit 要跑什么: --task TASK 这次要做的事（一句话）—— 就是你这次要对 M 说的那句话。不给就得给 --watch（只开网页）
--mode {auto,topic,role,research,project,cold,warm} auto（缺省：没给 --project ⇒ 在当前工作区里把 --task 投给 M；给了
--project ⇒ 按项目推断）/ research（十角色循环，角色缺省 M）/ topic（端到端主题跑）/ role（只跑一个角色循环）/ project / cold /
warm（项目工作区） --role {A,B,C,D,E,F,G,H,V,L,M} 角色（--mode role 必填；--mode research 缺省 M） --project NAME
项目名（落在 <projects-dir>/<名字>；给了它就把这一趟放进该项目并沿用项目推断；不给就在 --root 这个工作区里跟 M 说话） 在哪干: --root ROOT 工作区根（与顶层
--root 同义：缺省 = 当前工作目录；本进程此刻是 D:\Incubator\agentflow） --projects-dir PROJECTS_DIR projects 落点。给了
`--root` 而没给本旗标 ⇒ `<root>/projects`；两处都不给 ⇒ D:\Incubator\projects（由本包位置推出的工作区根下的
projects/，不是当前目录）。顺序：显式旗标 > 环境变量 AGENTFLOW_PROJECTS_DIR > 设置文件的 workspace.projects_dir > 上面那个缺省
--start {auto,cold,warm} 项目冷/热启动（--mode cold/warm 也表达同一件事） --out OUT 产物目录（只对 topic 那一档有意义） --books
BOOKS 本地书架目录（项目那一档：里面的 PDF 会被登记） --books-limit BOOKS_LIMIT 本次最多登记几本 --text-store-dir TEXT_STORE_DIR
逐页正文的内容寻址落点（不给就按各模式的缺省） --seed-literature 新建工作区时把历史真机下载的种子文献投进输入区 reference/（只放文件，不写台账；默认关。只对
project / research 两档有意义） 花多少钱 / 开不开 Lean / 要不要盯: --budget-usd BUDGET_USD 美元上限。显式给了就落盘到
<工作区>/budget.json（C4）；不给就按各模式的缺省（topic 1.0 / project 0.5 / role 不限） --lean [{on,off,auto}] on / off
/ auto（裸写 --lean 等于 --lean on）。auto = 先跑一次自检，usable 才开；不是 usable 就照常跑，但一切形式化结论记 unknown 并在读数里点名原因
--watch 起网页并打印 URL / 工作区 / sid / 当前轮 --dry-run 只说、不做：打印将要发生的一切，不写字节、不调模型 --json 机器可读的那一份（见
description） --host HOST --watch 的监听地址 --port PORT --watch 的端口（0 = 让系统挑） --open --watch 起来之后用浏览器打开
--token TOKEN --watch 的访问口令 --allow-writes --watch 允许写面（起一趟 / 插话 / 答问 / 叫停 / 改设置 / 改预算）
--no-settings-write --watch 关掉设置写面（只关 POST /api/settings） 透传下去的老旗标（与同名子命令同义）: --max-calls MAX_CALLS
最多调用几次模型（topic / project 两档用） --prompt-version {v1,v2-lean} prompt 模板版本（缺省 v1，与 run 同口径） --fulltext
取开放全文（topic 那一档） --no-fulltext 不取全文（project 那一档） --retrieval-limit RETRIEVAL_LIMIT
最多取几条本地来源进材料段（project 那一档） --extract 先让模型把库里没抽过的书读一遍 --extract-rounds EXTRACT_ROUNDS
模型抽取最多跑几轮（一轮至多一本书） --model MODEL 只覆盖模型名（key/base_url 一律来自环境变量） --drive DRIVE 把某个 (角色.动作) 交给模型驱动（role
那一档，可重复） --subagents 把所有已声明的角色动作都交给模型驱动（research 缺省就是它） --semantic-review 给 H 接上语义判据
--experiment-reasoning 给 E 接上写脚本的推理 --yes 重名确认：盘上已有与系统默认同名的路径时，表示「确认无误」、继续只补缺（已存在的一律不覆盖、不改写）
--allow-foreign-entries 重名确认的另一个名字（与 --yes 同义）：只在「盘上已有与系统默认同名的路径、这次又要补缺」那一步表示「 已确认」。它不是「能不能用这个目录」的开关
—— 目录非空但没有重名时本来就静默收编（只补缺、不覆盖） --provider PROVIDER A 的检索后端（逗号分隔） --max-steps MAX_STEPS
每满几步向父代理报一次步数账（不是闸；0 = 不上报，闸本来就没有） --wall-clock-sec WALL_CLOCK_SEC 墙钟上限（秒）；不给 = 不设上限 --rounds ROUNDS
跑几轮 --report-every REPORT_EVERY 每几轮汇报一次 --sid SID 会话号（缺省当天；投递那一支就写进这一段） --resume 从检查点续跑（给闲着的那一段用；M
正在跑时不许 resume —— 要说话就不带它再发一次，会投进它的收件箱） --selfheal 只跑启动自愈清扫、不起跑（缺省 dry-run；真写要再加 --apply） --apply 只与
--selfheal 连用：真写盘（不写就只出清单） --no-selfheal 这一趟起跑前不做启动自愈清扫（一个字节都不写） --user-wait-sec USER_WAIT_SEC
问用户时等多久（秒） --no-ask 无人值守档：问用户被确定性拒绝 --stop-file STOP_FILE 停止开关文件
```
<!-- START-HELP:END -->

### 3.3 答问、插话、叫停、投放

`inbox [--sid …] [--json]` 列出该工作区所有会话的待答问题与最近一趟的停止理由。`answer <qid> [text]` 作答：`--select` 可重复、`--custom` 给补充或覆盖、位置参数等价于 `--custom`、`--sid` 指明问题所在会话；不存在的号、已答过的号都是受控拒绝（退出 `2`）。`interject --text … [--subject …] [--sid …]` 是纯投递口：只写会话事件，不起一趟（要「没人跑就起」用 `start --task`）。`stop` 写停机开关（优雅停，做完当前这一步就收工）：`--force` 连子孙进程一起杀、`--status` 只看状态、`--clear` 撤开关（续跑前必须撤）、`--reason` 记理由、`--sid` 记会话。`submit --topic … [--mode broad|topical|precise] [--content …] [--by …] [--file <json>]` 往 `search_requests` 入队检索请求。

### 继承：`init --inherit-from <源工作区>`（只把引用闭包里的好证据带过来）

新工作区不想从零开始，可以用 `--inherit-from <源工作区>` 继承旧工作区的**引用闭包**：`INHERIT_TABLES = (statements, literature, relations, experiments, dependencies)` 里被引用的行，以及它们指向的文献全文、手稿、程序与实验产物（`inherit_closure.py`、`inherit_assets.py`）；未被引用的手稿与其它文件不继承，旧的 `documents`/审稿记录/`tasks`/时钟运行态从零开始。

- **只带好的**：`statements` 只继承有真 V 签的；refuted、猜想、假签占位不继承（`inherit_filter.py` 逐类给拒因）；被签绑定的正文保持原字节；继承没有签发权。
- **编号**：*缺省* 按族压实重编号并同步台账里的引用（`inherit_renumber.py`、`manuscriptids.next_manuscript_id`）；`--preserve-ids` 只在「空目标、单源、首次继承」时保留源实体号/稿号，新实体从当前最大号后续发（`inherit_preserve.py`、`inherit_guard.py` 做碰撞审计；撞到未继承旧号会被 `InheritStaleReferences` 受控拒，零写入）。
- **幂等与读数**：同源→同目标只继承一次（`data/inherit-ledger.json`）；先 `--dry-run` 看闭包/映射/读数（零写入），`--json` 出机器读数；源缺表/缺文件会逐条点名。
- **继承后怎么验**：用 `python -B -m agentflow --root <新工作区> verify`、`closing --no-index` 看读数；`--preserve-ids` 时注意签绑定正文里的旧引用；默认重编号时检查引用是否同步（`inherit_vsigns.py`、`inherit_proofpaths.py`）。继承的是证据与资产，不是一次可交付的新论文。

## 4. 读数、检查与收工门

`inspect` 组只读、不花钱、零模型调用（`cache warm` 真预热除外）。逐条要点：

- `status` 看每张表行数；`--json` 给 `root` 与各表一份。
- `stats errors|flow|cost|gates|all` 看四张读数：错误动作、动作分布、花费、收工门八格。`gates`/`all` 可加 `--project-dir`、`--report`；**这一层没有 `--sid`**，不给运行号时依赖会话的两格如实记 `unknown`。退出码只有 `0` / `2`。
- `status-report [--since …] [--out …] [--json]` 只读台账与手稿，落 `out/report/STATUS-<ts>.{md,json}`，不打断循环。`--out` 要落在工作区内，越界会因产物归属登记失败而退出 `2`。
- `verify [--deep] [--strict]`：`0` 无 error / `1` 有 error（`--strict` 时 warning 也算）/ `2` 没查成。
- `doctor [--json] [--selfcheck]`：体检模型 key、证明检查器、Lean 与 Mathlib，不花钱。`0` 全齐 / `1` 有可选/环境项未配（Lean 关着就是这一档——受支持档位，不是缺陷）/ `2` 没查成；`--selfcheck` 只逐文件 compile 包内源码。
- `evidence verify <运行目录>` 核 `out/run-N/evidence.json` 的全文引用（`0` / `1` 有坏引用 / `2`）；`evidence store <项目目录>` 盘 `.fulltext` 正文库。`migrate` 已退场（退出 `2` 并给替代指引）。
- `artifacts <record|list|verify|owners|unowned|report>` 管产物台账（`ARTIFACTS.jsonl`）：`record` 要 `--producer`，`--exit-code` 不许拿 0 冒充没跑过；`verify` 对不上回 `1`；`owners` 无登记回 `1`；`unowned` 找出未登记路径回 `1`、全有归属回 `0`。详见 [`PART-ARTIFACTS-LEDGER.md`](PART-ARTIFACTS-LEDGER.md)。
- `analyze [--kind hottest|cold|gaps|paths] [--a … --b …] [--top-n …]` 做 C 的关系分析，关系表为空等「数据还没进来」记 `1`。`--help` 还列了 `proof_chain`，但当前分派没有实现这一支（回「未知 kind」，退出 `2`）。
- `tools [--role …]` 现算工具层装配（Lean 开/关不同；2026-12-24 本机带工作区实跑：关 126 件、开 129 件）。`cache status` 与 `cache warm --lean on|off|both [--dry-run]` 看/预热两档提示词缓存（真预热会花钱，`--lean` 必给）。`budget --status|--set <usd>|--add <usd> [--project …] [--projects-dir …] [--by …] [--note …]` 看/设/追加预算，`--add` 运行期生效。

### 4.1 收工门：八格、五态、三结论

`closing` 判「这一趟能不能交」。八格：`contradictions`、`load_bearing`、`delivery`、`user_pending`、`substance`、`acceptance`、`artifact_ledger`、`literature_pending`。每格取五态之一：`pass` / `fail` / `unknown` / `na` / `blocked_pending_fix`。`na` 是「没有可判对象」（依赖的表整张不存在或零行），**不是 pass**；`unknown` 是没查成；`blocked_pending_fix` 是查过了、有没修完的缺陷义务，按不能交处理。

结论三态：`pass`（没有 fail / unknown、至少一格 pass、M 说做完了、名册收尾干净、程序已停、无 blocker；`na` 不拦）、`fail`（查过了不能交）、`unknown`（没人判过或某格没查成），退出码 `0 / 1 / 2` 一一对应。`machine_pass` 是「八格全 pass」的旧口径，有 `na` 格时为假，**不是**通过与否的权威；权威是 `can_close` 与退出码。八格全 `na` 记 `unknown`，不许当可以交。

`closing` 要带 `--sid <这一趟>`：不给 ⇒ 没有会话身份，`delivery` / `user_pending` 记 `unknown`、退出码不可能是 0；给了不存在的号 ⇒ 受控拒绝、退出 `2`、门不跑。常用旗标：`--project-dir <项目根>`、`--report <可选报告>`、`--cap-usd`、`--acceptance-sid`、`--no-review-acceptance`、`--no-index`（只看门、不建索引）、`--goal … --basis … --goal-met|--goal-not-met`；`--goal-met` 不是「我说了算」，机器格不过照样 `fail`。

读收工读数时：`na` 不是 `pass`；pending 多也不是坏读数——未决的真研究要保留并推进或如实交接，**只有重复劳动可放弃**，且 `no_longer_needed` 必须过独立必要性判定（`abandonnecessity`），不得拿放弃清 pending。所以 `can_close=true` 可以与 `machine_pass=false` 同时成立（`demo/triangle` 最终就是 7 pass + 1 na）。

## 5. 运行、维护与网页

- `run topic --topic … [--budget-usd …] [--out …] [--max-calls …] [--model …] [--fulltext] [--lean on|off|auto] [--text-store-dir …]`：端到端主题跑（检索→作答→逐字回验→记账→六件产物），不召唤角色。`run pipeline --request … [--gap-rounds …] [--no-search]` 是分析流水线。`run-a [--once] [--max …] [--provider …]` 与 `run-b [--once] [--max …]` 是检索/文献整理的批处理口。
- `run-agent <A..H|V|L|M> [--task … | --task-file …] [--sid …] [--resume] [--rounds …] [--budget-usd …] [--max-steps …] [--wall-clock-sec …] [--user-wait-sec …] [--no-ask] [--stop-file …] [--selfheal|--no-selfheal] [--json]`：真跑一次角色循环。多行中文任务用 `--task-file`。退出码六档见第 6 节。
- `run repair [修补旗标…] [--apply|--dry-run] [--json]`：存量修补（回填 grade、对齐 proof 正文/稿号、修程序名、修继承签者、穷举降档、mark-duplicate、`--selfheal` 等）；**缺省 dry-run，一个字节都不写**，`--apply` 才写盘（写入前快照）。`--related` 已退场；不带任何修补旗标时整条命令按退场处理（退出 `2`）。`run rebuild` 已退场（退出 `2`）：实现删了，名字留着。
- `run project <list|plan|run|create|rebuild-run-index>`：`list` 列项目，`plan` 只说怎么做（不写字节），`run` 真跑（不给 `--topic` 只做登记与冷/热启动、不调模型），`create` 只建工作区，`rebuild-run-index` 建网页的趟次索引（幂等）。`--start auto|cold|warm` 决定冷热或收编；非空但不是工作区的文件夹会被收编（写标记与项目卡，不覆盖原条目）。`run reconcile-orphans [--role …] [--task-id …] [--dry-run] [--json]` 对账无活主的手稿占用。
- `serve web` 起只读网页（旧名 `web` 等价）；`serve demo` 已退场（退出 `2`）。离线演示数据在仓库根 `demo/`（`my-research-6` 与 `triangle` 两份完整导出，另有 `README.md` 与 `PAPER-WALKTHROUGH.pptx`），不经由命令启动。

## 6. 退出码与常见错误

三态是底线：`0` 查过了（含「全 0」）、`1` 查过了且有问题、`2` 没查成。`2` 绝不是 `0`。`run-agent` 是唯一的六档：`0` 正常完成并给了 `final`；`1` 行为异常（真出事，含未登记的停止理由）；`2` 研究启动失败或收工门没查成；`3` 停在等用户回答（答完 `--resume` 接着跑）；`4` 系统行为正常且中途停止（用户 / 父 / 预算叫停）；`5` 系统行为正常且自行停止但没有 `final`。

| 症状 | 原因与做法 |
|---|---|
| `unrecognized arguments: --root …`（退出 2） | `--root` 写在了子命令后面；挪到前面，或改用 `start --root` |
| `[init] 没查成：…已经有 N 个与系统默认同名的路径`（退出 2） | 盘上有同名路径且这次没确认；先看被点名的路径，确认无误再加 `--yes` |
| `closing` 全是 `unknown`（退出 2） | 没带 `--sid`，或没给 `--project-dir`；这正是「没查成」，不是「门不过」 |
| `answer` 回「没有这个问题」或「已经答过了」（退出 2） | 先 `inbox` 看会话号与 `qid`；已答的号不重复写 |
| `demo` / `rebuild` / 不带旗标的 `repair` / `evidence migrate` 退出 2 | 已退场的命令，按原文给替代路；`2` 表示这条路已不存在 |
| `verify` / `doctor` 退出 1 | 查过了、有问题或有缺；看逐条读数与 `fix_hint`，不是没查成 |

`--json` 的读法：`inspect` 组一律外层四格（`ok` / `state` / `data` / `problems`），先看 `state`，再看 `data`；旧路径的 `tools` / `cache` / `budget` / `doctor` / `verify` / `stats` 保留各自原生形状。逐字段契约见 [`CLI-CONTRACT.md`](CLI-CONTRACT.md)。

## 7. 一次零花费的最小流程

```powershell
$WS = "D:\Incubator\temp\my-ws"
python -B -m agentflow --root $WS init
python -B -m agentflow --root $WS start --task "验证最小回路" --dry-run
python -B -m agentflow --root $WS status
python -B -m agentflow --root $WS stats gates
python -B -m agentflow --root $WS verify
python -B -m agentflow --root $WS doctor
python -B -m agentflow --root $WS closing
python -B -m agentflow --root $WS serve web --port 0 --json
```

前六条都不调模型、不花钱：`start --dry-run` 只打印计划；`status` / `stats` / `verify` 读盘；`doctor` 探测环境；`closing` 在空工作区如实给「没查成」（退出 `2`）。最后一条只读起网页，拿到 URL 后按 [`USER-GUIDE-WEB.md`](USER-GUIDE-WEB.md) 使用。
