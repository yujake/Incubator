# 用户端人实测清单

这份清单给人照着敲：先跑不花钱的那一半（不需要模型 key），再按需跑要花钱的真机一趟。每一步都写「该看到什么」；凡是当前代码的读数，都注明对应命令——请你在自己的机器上复算，而不是信任某一次历史记录。旧的真机数字如果与今天代码不符，以你眼前这次输出为准。

## 0. 准备

- 新开终端，设绝对路径的 `PYTHONPATH`（相对路径一旦 `cd` 进工作区就找不到包，报错会是 `ModuleNotFoundError: No module named 'agentflow'`）与 UTF-8：

```powershell
$env:PYTHONPATH = "D:\Incubator\agentflow\src"
$env:PYTHONUTF8 = "1"; $env:PYTHONIOENCODING = "utf-8"
$WS = "D:\Incubator\temp\user-test-ws"
```

- 用 `temp/` 下的临时工作区做实验，不要拿真实项目或 `demo/` 下的两份导出去写。仓库根 `demo/my-research-6/` 与 `demo/triangle/` 是只读样本；想看只能读的读数时用它们，或者先整目录复制一份再动。
- 要跑真机，先确认 `agentflow doctor` 的模型 key 一档是 `ok`，并准备一笔 `--budget-usd`。没有 key 时，下面的零成本部分仍能验证通道、读数与网页。

## 1. 零成本自检（不调模型、不花钱）

```powershell
python -B -m agentflow --root $WS init
python -B -m agentflow --root $WS status
python -B -m agentflow --root $WS stats gates
python -B -m agentflow --root $WS verify
python -B -m agentflow --root $WS doctor
python -B -m agentflow --root $WS inbox
python -B -m agentflow --root $WS closing
python -B -m agentflow --root $WS inspect stats gates --json
```

该看到：

- `init` 建出 `data/`（16 张在用表，外加 `events.jsonl`）、`library/` 等，退出 `0`；输出说「新增 N 个系统文件/目录」「已存在 0 个，一个字节都没覆盖」。
- `status` 逐表列出 16 张表与 `events`，空工作区全是 0；退出 `0`。`stats gates` 打出八格与五态计数（`pass / fail / unknown / na / blocked_pending_fix`）；空工作区上不会有 `pass`。`verify` 回「✓ ok 校验完成 错误 0 / 警告 0」，退出 `0`。
- `doctor` 在没有 Lean 的机器上会因 Lean 关着回退出 `1`（「查过了、有可选/环境项未配」；**Lean 关是受支持档位，不是缺陷**），不是崩；每项带 `fix_hint`。模型 key 那项是 `fail` 时，真机跑不了。
- `inbox` 说没有待回答的问题、最近一趟停止理由读不到（空工作区没有 `agent_run_end`）；退出 `0`。
- `closing` 不带 `--sid`：`delivery`、`user_pending` 没查成，`acceptance`、`artifact_ledger` 没给项目根也没查成，`substance` 拦（没有实质产出），结论 `unknown`，退出 `2`。这是「没查成」，不是「门不过」。
- `closing --sid nosuch`：受控拒绝「没有会话 'nosuch'」，退出 `2`，门不跑，也不出一份八格全空的读数。
- `inspect stats gates --json`：外层四格 `ok / state / data / problems`；`data.counts` 有五档计数，`ok` 与退出码一致（这份是 `ok=false`、`state="unknown"` 的一档时也对得上 `state` 的含义）。

再做「只说不做」的起跑预演：

```powershell
python -B -m agentflow --root $WS start --task "验证最小回路" --dry-run
python -B -m agentflow --root $WS start --mode research --project demo-run --sid guide-s1 --budget-usd 1 --task "验证最小回路" --dry-run --json
```

该看到：第一次打印「模式 / 模型 / 预算 / Lean / 会召唤 / 会写这些 / 任务」的计划，退出 `0`，不建目录、不写字节、不调模型。第二次输出 `START_PLAN_KEYS` 那十格（`mode / task / workspace / project / model / budget / lean / summons / writes / spend`）；`workspace` 落在 `$WS\projects\demo-run`（因为给了 `--root` 与 `--project`）。注意：带 `--dry-run` 只打印计划、**不会**建 `$WS\projects\demo-run`（实测 `will_create=true` 但目录未创建）；**去掉 `--dry-run`** 再跑这一条才会建工作区并花预算。

## 2. 网页：只读档（建议先看这一档）

```powershell
python -B -m agentflow --root $WS serve web --port 0 --json
```

该看到：一行 `{"url": "http://127.0.0.1:<端口>/", "root": "…\\user-test-ws"}`，进程留在前台。浏览器打开该 URL：

- 顶部导航 9 条：对话、在飞、预算、证据链、产物、验收、本机、错误动作、使用说明；另有一条 `/run/<会话号>` 详情路由，只能从会话行进入。
- 只读档下写按钮被禁用，并在按钮旁写出 `writes_reason` 那句中文（`/api/state` 的 `writes_allowed=false`）；其余页全是读数。
- 在空工作区上，各页应显示合法初态（例如「还没有会话」「台账还没有」），而不是报错；`/api/state` 的 `writes_allowed=false`、`writes_reason` 是一句中文说明。
- 打开 `/api/state`、`/api/live`、`/api/evidence?summary=1`、`/api/artifacts?summary=1`、`/api/acceptance`、`/api/machine`、`/api/budget`、`/api/errors`、`/api/actions` 应回 200 JSON；`/api/stream` 是一直推送的 SSE（连上不回完是正常的）。`/api/nope` 是 404 JSON。
- 不打开写面时，写端点应当 403：页面按钮禁用，或脚本直接 POST 也拿不到 200。唯一例外是 `POST /api/cache/warm` 带 `dry_run=1`（同时带 `confirm=1`）：它在只读档也回 200，只算计划、不写盘、不花钱、不起进程。检查工作区里**没有** `web-actions.jsonl`——只读档连审计都不落。

如果起了 `--token <口令>`：不带口令打开页面或 `/api/*` 是 401；地址栏带一次 `?token=<口令>` 会种 cookie，脚本可用 `Authorization: Bearer <口令>`。给了 `--allow-writes` 后，同一份 `/api/state` 变成 `writes_allowed=true`、`writes_reason=""`；这时页面上的写按钮才可用，试一次答问/起跑/改预算后，`web-actions.jsonl` 会多出对应的审计行。

## 3. 要花钱的一趟：停在等你回答

需要模型 key 与预算。挑一个只有你能定的取舍写进任务，例如：

```powershell
$task = "先用一句话说明你打算怎么做；如果遇到只有用户能定的取舍，就用 ask_user 问一次并停下等回答。"
python -B -m agentflow --root $WS start --mode role --role M --sid user1 --budget-usd 2 `
  --wall-clock-sec 3600 --task $task
```

也可以直接：`python -B -m agentflow --root $WS run-agent M --task $task --sid user1 --budget-usd 2`。该看到：

- 终端跑到该问用户的地方停下，提示 `停在等待用户：q0001 …`，并给下一步要敲的三条命令（`inbox` / `answer` / 恢复）。退出码是 **3**（`$LASTEXITCODE`）。
- 停下之后不再有模型调用（`llm_call` 事件不再增加，不烧钱）；`inbox`（不带 `--sid` 也看得到）会列出那条问题并标出会话号；网页「对话」页的待答面板也出现它。
- 问用户时缺省一直等到有人答（不产生 token 开销）；`--user-wait-sec 0` 表示登记问题后立刻停下、退出 `3`；`--no-ask` 表示无人值守——把「要问用户」确定性拒掉，按最保守做法继续，把这件事写进结论，**不把没问当成默许**。

## 4. 你回答，然后接着跑

先看问题：`python -B -m agentflow --root $WS inbox --sid user1`。然后二选一（也可以都试）：

```powershell
# 抄 inbox 打出来的选项原文
python -B -m agentflow --root $WS answer q0001 --sid user1 --select "<选项原文>"
# 或者自己写一句（位置参数等价于 --custom）
python -B -m agentflow --root $WS answer q0001 "三处都保留，但第三处改成……" --sid user1
```

该看到：`已回答 q0001：…`，随后 `inbox` 里没有待答。答不存在的问题号、再答已经答过的号，都是受控拒绝（退出 `2`）并说清原因，不静默，也不重复写。

接着跑有两种情形：**那一趟还停着**（终端没关）⇒ 你一回答，同一个进程自己接着跑，最后打印结论，退出码变 `0`；**那一趟已经退出了** ⇒ 用同一份任务与 `--sid` 续跑：

```powershell
python -B -m agentflow --root $WS run-agent M --task $task --sid user1 --resume --budget-usd 2
```

该看到：不从头重推（会话事件里带 `resumed_from`），并读得到你刚写的回答。三种「没接着跑」都是明确报错：没答就 `--resume` ⇒ 退出 `3` + 还在等 q0001，且不再发模型请求；换了任务去 `--resume` ⇒ 退出 `2`（任务指纹不一致）；上一趟已收工 ⇒ 退出 `2`，续跑没有意义。停机开关还在就续跑，第 0 步会收工——先 `stop --clear`。

## 5. 跑完看门：能不能交

```powershell
python -B -m agentflow --root $WS inbox --sid user1
python -B -m agentflow --root $WS closing --sid user1 --project-dir $WS
```

该看到：`inbox` 没有待答；`closing` 逐格打印八格（`contradictions`、`load_bearing`、`delivery`、`user_pending`、`substance`、`acceptance`、`artifact_ledger`、`literature_pending`）的取值与理由，五态（`pass` / `fail` / `unknown` / `na` / `blocked_pending_fix`），然后是一行结论与退出码。现在的门仍是八格（`paper` 已退役，不再是一格）。读的时候：

- `na` 不是 `pass`（依赖的表整张不存在或零行时记 `na`）；`unknown` 是没查成；`blocked_pending_fix` 是有没修完的缺陷义务，按不能交。八格全 `na` 是 `unknown`，不是可以交。
- `can_close` 才是「能不能交」的权威（`true` / `false` / `null`）；`machine_pass` 是「八格全 pass」的旧口径，存在 `na` 格时为假。二者可以同时出现 `can_close=true, machine_pass=false`——`demo/triangle` 的最终状态正是 7 pass + 1 na（`load_bearing`）、`can_close=true`、`failed=[]`、退出 `0`。
- `closing` 不带 `--sid` 时至少两格是 `unknown`，退出码不可能是 0；`--goal-met` 也不能压过机器八格。`--no-index` 只看门、不写趟次索引。
- 收工读数里 pending 多不是坏读数：未决的真研究要保留并推进或如实交接；只有重复劳动可以放弃，`no_longer_needed` 还要过独立必要性判定。不要为了把 pending 清零而丢掉真研究。

用只读样本复算门读数（不改样本时可加 `--no-index`）：`python -B -m agentflow --root D:\Incubator\demo\triangle closing --sid triangle-repair13 --acceptance-sid triangle-repair13 --project-dir . --no-index`（`--root` 指向案例目录后 `--project-dir .` 即可；省略 `--acceptance-sid` 会在内容级审稿验收里报 `triage_branch_recorded` 没查成，不是交付不合格）。

## 6. 出问题时要交的三样读数

1. 那个终端的完整输出与 `$LASTEXITCODE`（尤其「停在等待用户」那一行、`closing` 的结论行）。
2. `python -B -m agentflow --root <工作区> inbox --json`，以及 `sessions/<sid>.jsonl` 的最后几行（看回答/插话/结束有没有落盘、落成什么形状）。
3. 网页那一屏的截图，或 `/api/state`、`/api/live` 的 JSON 片段。

三样齐了，才能判断问题出在「通道语义」「界面读数」还是「模型自己」。另外，`--json` 先看外层 `state` 再看 `data`：`unknown` 时 `data` 里的 0 是「没读到」，不是「没有」。
