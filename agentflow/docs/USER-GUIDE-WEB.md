# 用户指南：网页（Web）

网页是给人和运维者看的本地工作台：九页导航回答「主控在问什么、跑到哪了、证据到哪一步、能不能收工、花了多少钱」，另一条 `/run/<会话号>` 详情路由看某一趟的来龙去脉。它读盘现算、不缓存结论；写面默认关闭，只有显式开 `--allow-writes` 才能起跑、插话、答问、叫停、改设置、改预算。命令行那一侧见 [`USER-GUIDE-CLI.md`](USER-GUIDE-CLI.md)。

## 1. 起服务

```powershell
# 只读档（缺省）
python -B -m agentflow --root D:\path\to\ws serve web --port 8893
# 可写档
python -B -m agentflow --root D:\path\to\ws serve web --port 8893 --allow-writes
```

`serve` 是组名，成员是 `web` 与 `demo`；旧名 `web` 与 `serve web` 逐字等价（`agentflow --root <ws> web --port 0` 也行）。`--host / --port / --open / --json / --token / --allow-writes / --no-settings-write` 都是 `web` 的旗标，不是 `serve` 的。

| 旗标 | 行为 |
|---|---|
| `--host` | 缺省 `127.0.0.1`，只监听本机；`0.0.0.0` 才对外 |
| `--port N` | 用这个端口；被占则**不绑**、报错并指出占位者，提示换 `--port 0` 或别的号 |
| `--port 0` | 让系统挑一个空闲端口（不写端口登记） |
| 不给 `--port` | 从 `8700` 起挑第一个能绑的；被占就换下一个并说明 |
| `--json` | 只打印一行 `{"url": "http://127.0.0.1:<port>/", "root": "<绝对路径>"}`，适合后台任务取地址 |
| `--open` | 起来后用默认浏览器打开 |
| `--token` | 访问口令；也可用环境变量 `AGENTFLOW_WEB_TOKEN`。给了就必须带 |
| `--allow-writes` | 打开写面；缺省只读 |
| `--no-settings-write` | 只关 `POST /api/settings`，其余写面照旧 |

**工作区根在启动那一刻钉死**（`serve(root=…)`）。页面上没有切换工作区的入口；换工作区 = `Ctrl-C` 停服务，换 `--root` 重启。`--root` 是全局旗标，写在 `serve` 或 `web` 前面。`web` 不给 `--root` 时找**当前目录下最近的已初始化工作区**（与其它命令「缺省 = 当前目录」不同）；`--root` 与不带任务的 `start --watch` 同一条口径。`Ctrl-C` 是正常停止路径，退出码 0。

若给了口令，三条来路认同一个值：地址栏 `?token=<口令>`（200 并种下 `agentflow_web_token` cookie）、`Authorization: Bearer <口令>`、后续请求带该 cookie。不带口令时：页面 401 HTML，`/api/*` 是 `{"ok": false, "tri": "not_applicable", "reason": "口令不对或没给（?token= / Authorization: Bearer / 口令 cookie）"}`。

## 2. 只读缺省与写面开关

| 想做的事 | 只读档（缺省） | 可写档（`--allow-writes`） |
|---|---|---|
| 打开九页、看全部读数、订阅事件流 | 可以 | 可以 |
| 缓存试算 `POST /api/cache/warm` + `dry_run=1` | 200（不写盘、不花钱、不起进程） | 200 |
| 写端点（答问 / 插话 / 叫停 / 起跑 / 投放 / 改设置 / 改预算 / 收口 / 作废 / 撤叫停 / 真预热） | 一律 403 | 过闸后放行 |
| 写 `web-actions.jsonl` 审计台账 | **一个字节都不写**（被拒只进服务端 stderr） | 每一条到达写处理器的尝试追加一行（含被拒的） |
| 页面如何提示 | `/api/state` 的 `writes_allowed=false`、`writes_reason` 是一句中文；按钮禁用并带 `title` | `writes_allowed=true`、`writes_reason=""` |

`--allow-writes` 只开写面，不跳过来源与 CSRF 校验。`--no-settings-write` 是 `POST /api/settings` 的第四层开关。

## 3. 页面：九个导航页 + 一趟详情

页数按顶部导航计 **9 条**；`/run/<会话号>` 是详情路由，另计。客户端共 10 条路由，都由同一支单页外壳（`GET /`、`GET /index.html`、`GET /run/{sid}`）服务。

| 页面 | 地址 | 它回答什么 | 主要读数端点 |
|---|---|---|---|
| 对话 | `/` | 主控在问什么、这一句会走到哪 | `/api/state` `/api/chat` `/api/live` `/api/budget` |
| 在飞 | `/live` | 谁在跑、有没有停机开关、谁没人收 | `/api/live` `/api/roster` `/api/obligations` `/api/usage` `/api/status-reports` |
| 预算 | `/budget` | 总额度、已花、剩余、追加历史 | `/api/budget` |
| 证据链 | `/evidence` | 每条命题的证据位到哪、各台账覆盖 | `/api/evidence` |
| 产物 | `/artifacts` | 产物台账、对账、文献库、任务台账 | `/api/artifacts` `/api/literature` `/api/state` |
| 验收 | `/acceptance` | 论文包三块与内容级验收五条 | `/api/package` `/api/source` `/api/acceptance` |
| 本机 | `/machine` | 这台机器能做什么、设置、网页操作历史 | `/api/machine` `/api/actions` |
| 错误动作 | `/errors` | 角色 × 类目的错误动作计数 | `/api/errors` `/api/errors/categories` |
| 使用说明 | `/help` | 九页分工、三态语义、码表（静态文案） | 不调端点 |

**对话页**的「说一句」是唯一输入框，按状态自动选路：有待答 ⇒ `POST /answer`；有循环在跑 ⇒ `POST /api/task`；没有在跑但读得到原任务 ⇒ 续跑（`/api/task` + `/api/run?resume=1`）；否则起一趟（`POST /api/run`）。会花钱的起跑/续跑走两次确认（第一次点击只「上膛」并说明影响）；答问与插话不花钱，直接提交。

**在飞页**要分开读两个数：`tasks_running` 只数 `tasks` 里 `status=running` 的行；`unclosed_loops` 是有 `agent_run_start` 没有 `agent_run_end` 的循环记录，并拆成 `unclosed_running`（还在写步）、`unclosed_inactive`（进程在但这一趟已无活动）、`unclosed_stale`（宿主已退出或顶趟已收尾）。`unclosed_loops` 非 0 不等于「还有人在跑」。`*_tri != computed` 时那一格是没查成，不是 0。停机卡有「叫停这一趟」「强制停（连子孙进程）」「撤销叫停」；名册卡里每条收件箱项的「收口」「作废」分别是 `/api/ack`、`/api/void`。

**预算页**给出 `total_usd` / `spent_usd` / `remaining_usd` / `entries` / `added` / `unattributed_usd` / `below_reserve` / `exceeded`。`spent_unknown_usd_calls > 0` 或 `spent_tri != computed` 时，已花是**下界**（有调用没记到钱）；`unattributed_usd` 是花掉但归不到哪一趟的钱，与 `spent_usd` 分开看。

**证据链页**：每条命题的五元位（numeric / proof / reviewed / formal / audited）各自是 `pending`（这一位还没发生过）、`not_applicable`（不适用）或已发生；各栏的 `*_tri` 才说明这一栏读没读到。`?summary=1` 取摘要，`?full=1` 取全字段。

**产物页**：`ledger` 是 `ARTIFACTS.jsonl` 的登记行，每行另有 `sha_consistency`（`match` / `mismatch` / `unknown`）；`ledger_verify` 逐行给 `ok` / `changed` / `missing` / `unreadable` / `not_a_file`。`changed` 不等于被偷改：带 `reason` 与 `explained`，只有 `rewritten_after_registration`（`explained=false`）才要人看，另两档是正常追加登记或登记后盖章。`exists=false` 且 `bytes=null` 是「还没生成」，不是 0 字节。类别列有 `canonical` / `legacy`（词表生效前的老行，照读）/ `unknown`（新写却用了词表外的值）三态。文献库卡会单列 `reference/` 的种子份数与 `library/` 里未登记的 PDF。

**验收页**：A 证明完整吗、B 结构合规吗、C 能不能收工（`GET /api/package` 三块），每格原文走 `GET /api/source`；内容级五条（`attachment_is_honest`、`hops_have_readable_prompts`、`statements_have_assumptions_and_source`、`triage_branch_recorded`、`within_cost_cap`）走 `GET /api/acceptance`，`pass` / `fail` / `unknown` 分列，`failed` 与 `unchecked` 是两张清单，**不许折平**。所谓「结构合规」就在本页 B 块，没有 `/compliance` 路由。

**本机页**：`lean_ready=true` 只说明盘上有可执行文件；会不会用由 `lean_enabled`（开关）与 `can_do_formal` / `formal_mode` 决定。`mathlib` 里「没查（原因）」是读数，不是失败。`serving` 那一格说明这个服务钉在哪个工作区、页面换不了。设置按 `段.键` 提交；`api_key` 只写不读，回执恒为 `***`。该页「操作历史」读 `GET /api/actions`（缺省 `limit=20`、`order=newest_first`；`limit` 上限 200，越界静默截到上限；`limit=0`、非整数、`offset<0` 都是 400）。台账文件不存在是 `tri=computed` + `rows=[]` + `total=0`（合法初态）；读不出来是 `tri=unreadable` + `rows=[]`（「没读到」，不是「没有操作」）。`params` 不含关键值，只有 `params_sha256`。

**错误动作页**：`/errors` 就是错误动作面（没有 `/role-errors` 独立页）。它是一次只读快照，盘上一变按「重新读」。`state != checked` 时整栏只画读不到与理由，一个矩阵格都不画；`problems` 里的 `unclassified_signal` 是「有信号但没归到类」，不代表那几次没被计数。

**使用说明页**：`/help` 是静态文案，不调端点；其中写死的码表与本文和代码为准。

**一趟详情 `/run/<会话号>`**：汇总 `/api/run/{sid}`、`/api/run/{sid}/events`、`/api/run-index`、`/api/run-digest` 与 `/api/live`。`/api/run-index` 的 `tri=unreadable` 只表示索引还没建（合法初态），页面回退到从事件流现算的 `/api/run-digest`；`drift` 非空才是索引与事件对不上的信号。

**单页外壳的回退**：浏览器导航（带 `Accept: text/html`）打未知路径会拿到外壳，再由客户端渲染「没有这一页」；脚本不带这个头时同一路径是诚实的 404。`/api/*` 的未知路径始终是 JSON 404（`kind=unknown_endpoint`）。`/compliance` 没有路由：外壳 200 只说明回退了，不代表这一页存在。

## 4. 接口清单：40 条（GET 29 / POST 11）

总表由三张子表拼成：自有 9 条、只读面 19 条、写面 12 条（其中 `GET /api/cache` 是只读状态，不属写动作；11 条 POST 才是写）。现算命令：`python -m agentflow.webui --list-routes`（逐行给 `method / path / handler / kind`）。

| 组 | 条数 | 路径 |
|---|---|---|
| 自有（页面 + 静态 + 读数） | 9 | `GET /`、`GET /index.html`、`GET /run/{sid}`、`GET /api/ping`、`GET /api/run-index`、`GET /api/run-digest`、`GET /api/errors`、`GET /api/errors/categories`、`GET /static/{file...}` |
| 只读面 `readers.ROUTES` | 19 | `GET /api/state`、`GET /api/run/{sid}`、`GET /api/run/{sid}/events`、`GET /api/evidence`、`GET /api/artifacts`、`GET /api/acceptance`、`GET /api/package`、`GET /api/source`、`GET /api/machine`、`GET /api/budget`、`GET /api/live`、`GET /api/usage`、`GET /api/status-reports`、`GET /api/chat`、`GET /api/roster`、`GET /api/obligations`、`GET /api/stream`、`GET /api/literature`、`GET /api/actions` |
| 写面 `writes.ROUTES` | 12 | `POST /answer`、`POST /api/stop`、`POST /api/submit`、`POST /api/settings`、`POST /api/budget`、`POST /api/run`、`POST /api/task`、`POST /api/ack`、`POST /api/void`、`POST /api/stop/clear`、`POST /api/cache/warm`、`GET /api/cache` |

`GET /api/stream` 是 SSE（`text/event-stream`），连上就一直推，不能用「读完即返」的普通 GET 断言。它推六类事件：`state`、`question`、`answered`、`checkpoint`、`stop`、`heartbeat`。`GET /api/ping` 是只回答本进程 root 与 pid 的存活探针，不做重读取。`GET /api/cache` 是两档缓存状态；`POST /api/cache/warm` 负责预热。

## 5. 写端点

所有 POST 的请求体都是 `application/x-www-form-urlencoded`（不是 JSON），并带 `X-CSRF-Token`。不可逆动作除 `confirm=1` 外没有别的确认方式；缺它回 400，盘上零改动。

| 端点 | 字段 | 成功 | 关键边界 |
|---|---|---|---|
| `POST /answer` | `qid` `sid` `selected`（可重复）`custom` | 303 `Location: /` | `(sid, qid)` 成对匹配；已答 / 不存在都是 409 HTML；这是页面跳转，不是 JSON |
| `POST /api/task` | `sid`（必填）`body` `subject` `confirm=1` `dry_run=1` | 200 `id=i-000001` | 缺 `sid` 或 `body` ⇒ 400；M 在跑就投进收件箱；M 没在跑就用这句话起一趟；已落会话但无主控 ⇒ 409 |
| `POST /api/run` | `task` `confirm=1` `resume=1` `sid` `dry_run=1` | 200；真跑给 `extra.pid` 与 `extra.log`，M 已在跑时给 `interjection_id` | `resume=1` 必须配 `sid`，缺了 400；`dry_run=1` 只回 argv 不起进程；真跑是 detached 子进程，关标签页不杀 |
| `POST /api/stop` | `reason` `force=1` `confirm=1` | 200，`extra.outcome` 为 `created` / `upgraded` / 已存在未改动 | 缺 `confirm` ⇒ 400；`force` 额外杀在册进程并回 `extra.killed` |
| `POST /api/stop/clear` | `confirm=1` | 200；`extra.cleared=true` 撤掉了，`false` 本来就没有 | 只撤盘上开关，不改「上一趟已经停下」 |
| `POST /api/submit` | `topic` `mode` `content` `providers` `confirm=1` | 200 `id=r-000001` | 空 `topic` 或未初始化且非空的工作区 ⇒ 400；事务失败整批不写 |
| `POST /api/settings` | 表单键 `段.键`（如 `toolchain.lean_bin`、`models.<角色>.<键>`）`confirm=1` | 200，回执列出真正改了的键 | 写的是**机器级** `settings.json`，不是工作区；`api_key` 只写不读；`--no-settings-write` 另有 403；与盘上同值或掩码占位不落盘 |
| `POST /api/budget` | `action=add|set` `usd` `note` `confirm=1` | 200，`extra.total_usd` | 缺 `confirm` 或 `usd` 读不成数 ⇒ 400；`add` 运行期生效，不用重启 |
| `POST /api/cache/warm` | `lean=on|off`（缺省 off）`confirm=1` `dry_run=1` | 200；`dry_run` 回 `state=plan`，真跑回 `state=running` | 试算只要求同源（只读档也 200）；两档都要 `confirm=1`；真跑要 CSRF 与 `--allow-writes` 并起 detached 子进程 |
| `POST /api/ack` | `task_id` `close=acked|completed`（缺省 acked）`confirm=1` | 200，`item_state=done`、`item_close=acked` | 只推已 `seen` 的板项；`block`（无出边）、`queued`（空口 ack）、不是板项、没这个号都是 409；重复 ack 是幂等 200 |
| `POST /api/void` | `task_id` `why`（必填）`confirm=1` | 200；`voided=[…]` 刚做成，`already_closed=true` 是本来已终态 | 不可逆：记 `item_close=expired`，留 `by=user` / `authority=human` 痕迹；缺 `why` / `task_id` / `confirm` 是 400；没这个号是 409；读不成台账是 500 |

`/api/run` 与 `/api/task` 说到底是同一个动作（`startup.speak`）：**M 在跑 ⇒ 这句话投进它的收件箱，不另起一趟；M 没在跑 ⇒ 用这句话起一趟**。两条端点的区别只在表单字段与页面用途（`task` 对 `run`，`body`+`sid` 对 `task`）；`/api/run` 的 `resume=1` 走续跑那一支。插话成功时主控在下一步开头读到，当前这一步不被打断，并写进会话事件流（`agent_interjection`）；提交回执里的 `extra.inbox_state` 说清是「进了收件箱」还是「没人收」。

**收口与作废不是一回事。** `block` 类板项在状态机里没有出边，`/api/ack` 永远 409 是正确行为；这类项走 `/api/void`。作废「必须收录」一类义务项等于放弃那件事；只有重复劳动才可放弃，不要为清 pending 随手作废真研究。作废是人的决定，代理走工具路冒用 `user` 会受控拒绝。

## 6. 授权、CSRF 与错误码

写面授权按固定次序判定，次序就是失败理由：

1. **回环来源**：`Origin`、`Host`、socket 对端地址三处都看；跨站一律拒 ⇒ 403 `kind=foreign_origin`。绑 `0.0.0.0` 时用 `http://0.0.0.0:<port>` 打开不会被误拒。
2. **CSRF 令牌**：写请求必须带 `X-CSRF-Token`，值与每进程随机生成的 32 位十六进制令牌做常量时间比对；不带/不对 ⇒ 403 `kind=csrf_token`。
3. **`--allow-writes`**：没开 ⇒ 403 `kind=writes_off`。
4. 只有 `/api/settings` 多看一层 `--no-settings-write` ⇒ 403 `kind=settings_off`。

之后才轮到 `confirm=1`：缺它 ⇒ 400 `kind=confirm_required`（不写任何字节）。`/api/cache/warm` 的试算档只保留来源层；但 `confirm=1` 两档都要。

**CSRF 令牌的来源**：服务端在吐外壳时把它填进 `<meta name="csrf-token" content="…">`；盘上构建产物里只是占位符，所以刷新页面拿到同一个，重启服务换一个。响应头里没有它。脚本取法：先 `GET /`，从 HTML 的 meta 里抠出来；重启后要重新抠。

| 状态码 | 含义 | 典型 `kind` 与处理 |
|---|---|---|
| 400 | 参数不合法或缺确认 | `confirm_required` / `bad_request`；读 `reason` 改参数，不重试原样 |
| 401 | 需要口令 | 页面 HTML；`/api/*` JSON。地址栏带一次 `?token=` 或脚本用 `Bearer` |
| 403 | 授权不过 | `foreign_origin` / `csrf_token` / `writes_off` / `settings_off`；按 `how_to_fix` 修 |
| 404 | 没有这条端点 | `unknown_endpoint`；核 `--list-routes`，或刷新/重启 |
| 409 | 状态机不认这一下 | `/answer` 已答/无号（HTML）；`/api/ack`、`/api/void` 的冲突 JSON，带 `extra.item_state`，重试同样 409 |
| 500 | 结局说不清 | `tri=unreadable`；看 `reason` 并报维护者，不重试猜 |

写失败回执统带 `kind` 与 `how_to_fix`（可直接照做的人话）。只读档的被拒尝试只进 stderr，回执里 `extra.audit.tri=not_applicable` 并说明不落盘；可写档每一条到达写处理器的尝试都在 `web-actions.jsonl` 留一行。

## 7. 读数纪律与安全

三件事不能折成一个 0：查过了确实是零（`0` / `[]`）；没查成或这一位不适用（`unknown` / `unchecked` / `not_applicable`）；读不出来（`unreadable`）。页面上的具体落点：`/api/state.problems` 非空时「没有待答」只能算下界；`/api/acceptance` 的 `failed` 与 `unchecked` 分列；`/api/artifacts.ledger_verify` 有 `changed` 等五档；`/api/run-index` 的 `tri=unreadable` 是「没建索引，走现算」；`/api/actions` 文件不在盘上是 `computed` + 0，读不出是 `unreadable`；`/api/ack` 的 409 是 `not_applicable`（状态机拒），不是 `unreadable`；`/api/void` 的 `already_closed=true`（200）与 `voided=[…]`（200）与 409 与 500 四档各是各的；`/api/stop/clear` 的 `cleared=false` 是「本来就没有」，`true` 才是「这一下撤掉了」。

安全边界：这是**本机单用户**的信任模型，别暴露到公网。写面只对回环来源开，CSRF 只防跨站，不是账号体系；`--token` 的 cookie 是明文，`SameSite=Strict` 挡不住拿到 cookie 的人。`web-actions.jsonl` 记「谁在什么时候试过什么」，分享工作区前想一下。只读档真的只读——连审计台账都不建；要审计就别开只读档。作废是人的决定，别人不要代按。

页面上没有、也不必找：页面内切换工作区（换 `--root` 重启）、`/compliance` 独立页（在 `/acceptance` 的 B 块）、`/role-errors`（就是 `/errors`）、`/board` 独立板项页（在 `/live` 名册卡与 `/artifacts` 任务台账）。
