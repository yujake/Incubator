# 用户端界面与协作纪律：DSH 风格视觉与自有规则

## 一、边界与目标

用户端指的是 Web 界面：`src/agentflow/webui/` 起的本地 HTTP 服务，加上 `ui/` 下的单页应用（SPA）。它要回答的是“这一趟研究现在到了哪里、卡在等谁、用户能不能当场回答、结果能不能复核”，因此页面上的每一栏都应能指回磁盘上的一行真实数据。

视觉与界面形态参考 DeepSeek Harness（DSH）：它的令牌层（两层色板、明暗两套、字体与运动、圆角签名）与若干界面纪律被搬到本系统，令牌文本在 `src/agentflow/web/assets.py` 的 `THEME_CSS` 里，逐字保留 `--dsw-*` / `--ds-*` 名字；DSH 采用 MIT 许可，照搬处保留版权与来源声明。这里抄的是“皮”，也就是视觉与交互形态；智能体之间的协作纪律不抄 DSH，全部以本系统的代码与规则为准（第五节）。

## 二、令牌体系与组件样式

令牌分两层。第一层是原始色板 `--dsw-static-*`，只描述颜色本身，不含用途；第二层是语义别名 `--dsw-alias-*`，按用途命名，如 `bg-*`、`border-*`、`label-*`、`button-*`、`interactive-*`、`state-*`、`markdown-*`、`scrollbar-*`。组件样式写在 `ui/src/theme/app.css`，只准使用语义层令牌，不写死颜色值；三态读数（通过、失败、未查成）分别落到 `state-success-*`、`state-error-*`、`state-warn-*` 上。判据 `tests/test_webui.py::test_app_css_uses_only_tokens` 守住“只用令牌”这条约束。

字体、运动与圆角也来自同一套令牌：等宽字体 `--ds-font-family-code` 用于读数、编号与路径，`--ds-ease-in-out` / `--ds-transition-duration` 统一过渡节奏，`--dsw-corner-shape` 在支持的浏览器上给出超椭圆圆角。令牌与组件分开，是为了将来 DSH 更新时只替换令牌层而不动版式；`assets.py` 是令牌的唯一真身，前端样式由 `python -m agentflow.web.emit_theme` 同步。

## 三、页面结构与数据面

导航页共 9 个：`/`（对话与总览）、`/errors`（错误动作）、`/live`（在飞与监控）、`/budget`（预算）、`/evidence`（证据链）、`/artifacts`（产物）、`/acceptance`（验收）、`/machine`（本机与设置）、`/help`（使用说明）。`/run/:sid` 是一趟运行的详情路由，不计入导航页；客户端路由合计 10 条。`GET /`、`GET /index.html`、`GET /run/{sid}` 以及“未知路径但客户端要 HTML”的回退，都返回同一支 SPA 外壳，由服务端注入本进程的 CSRF 令牌。

后端路由表在 `webui/routes.py` 的 `ROUTES` 里，共 40 条：GET 29 条、POST 11 条；其中只读读数路由 19 条、写面路由 12 条，其余 9 条是页面外壳、静态资源、健康检查与若干只读端点。页面用到的数据都来自这些端点，例如 `GET /api/state`（全局待答、会话概览、台账写入笔数）、`GET /api/run/{sid}` 与 `GET /api/run/{sid}/events`（一趟运行的读数与逐条事件）、`GET /api/evidence`、`GET /api/artifacts`、`GET /api/acceptance`、`GET /api/machine`、`GET /api/budget`、`GET /api/live`、`GET /api/roster`、`GET /api/errors`。实时刷新走 `GET /api/stream`，事件种类为 `state`、`question`、`answered`、`checkpoint`、`stop`、`heartbeat` 六种。

## 四、读数纪律：投影、三态与全局可达

页面不做自己的状态缓存，每次请求都从盘上派生读数；同一份数据渲染两次应逐字节相同（`tests/test_webui.py::test_rendering_is_a_projection_not_a_cache`）。运行详情页回放会话事件，不另存一份展示用的副本；运行态那一行同时给出“盘上最后一条事件是什么”和“这一页读到了多少条事件”两个独立事实，不折成一个数。

“空”和“没查成”必须分开。读侧用两套三态词表：数据面的 `computed` / `unreadable` / `not_applicable`，报告面的 `ok` / `missing` / `unknown`，在 `components/TriState.tsx` 的 `visualOf()` 一处映射成三种视觉态。读不到时页面显示“没查成”及理由，不画成空表或 0；`not_applicable` 表示没有可判对象，不当作通过。收工门一侧的五态是 `pass` / `fail` / `unknown` / `na` / `blocked_pending_fix`，同样不把 `unknown` 或 `na` 读成 `pass`。

“待答清单”全局可达，不按会话过滤：提问正阻塞着某一趟运行，而用户只对主控说话，人需要一个不挑会话的入口（`tests/test_webui.py::test_pending_list_is_never_filtered_by_session`）。问题的形状是 `{id, question, header, options:[{label, description}], multiSelect}`，回答是 `{id, selected, custom}`，推荐项置首位并在 label 末尾标 `(Recommended)`；推荐是可读的事实，不是默认选中状态。

## 五、写面与授权

Web 缺省只读：没有 `--allow-writes` 时，写端点一律返回 403，页面如实显示回执。写请求按“来源 ⇒ CSRF ⇒ `allow_writes`”三层检查：只接受回环来源，写请求必须带 `X-CSRF-Token`（值来自页面注入的每进程令牌），并且服务进程以 `--allow-writes` 启动。写端点共有 11 条，覆盖回答提问（`/answer`）、停止与清除停止（`/api/stop`、`/api/stop/clear`）、提交（`/api/submit`）、设置（`/api/settings`）、预算（`/api/budget`）、起跑（`/api/run`）、插话（`/api/task`）、确认（`/api/ack`）、作废（`/api/void`）与缓存预热（`/api/cache/warm`，其 dry-run 试算在只读档也返回 200）。

`--allow-writes` 档下，每一条到达写处理器的写尝试（含被拒的）追加一行 `<工作区>/web-actions.jsonl`（实现见 `webui/audit.py`）；**只读档不写该文件**，被拒只进 stderr。`--root <工作区>` 是全局旗标，写在子命令之前；只开网页时缺省取当前目录最近的已初始化工作区。写权限属于运维入口，不是角色工具面：角色要改数据仍须走自己的动作与秘书。

## 六、运行时的协作纪律

协作纪律全部来自本系统自身，与 DSH 的提问、审批机制无关。

第一，用户只对主控说话。只有 `schema.CONDUCTOR_ROLE`（`M`）可以面对用户提问；其他角色把未决问题写进结果交回召唤者。落点是 `agent_loop._do_ask_user`（`role != CONDUCTOR_ROLE` 时受控拒 `not_conductor`）；`agentflow run-agent D` 这类单角色直跑是运维与测试路径，不是用户通道。主控的产出只有召唤与给用户的汇总；它不产出知识、不写关系、不改稿件。

第二，主控在策略之内，且不可被召唤：`capabilities.NON_SUMMONABLE = {"M"}`，`ALLOWED_EDGES` 中 `M` 的直接出边是 `{A,B,C,D,E,G,H}`，不直接连 `F` 与 `V`（`F` 走 `M→D→F`，`V` 走 `B→V`、`D→F→V`、`E→V` 等路径）；`B→{C,D,H,L,V}`、`D→{A,B,C,E,F}`、`E→{B,D,V}`、`F→{A,C,D,E,V}`、`G→{C,D,H}`、`H→{A,E}`、`L→{C}`、`A→{B}`、`C` 与 `V` 无出边。边表共 32 条，可召唤角色 10 个（A–H、V、L）。

第三，委派链有长度上限：`policy.Policy.max_chain_depth` 缺省 6，对应链上最多 7 个代理（`policy.max_agents_on_chain` 做“跳数差一”的换算）；同一 `(role, action, input_key)` 不得在祖先链上重复。

第四，并发是策略而不是常量：可并发的判据是“会不会写同一张表的同一批行”，写集由 `capabilities.WRITE_SETS` 定义。只读角色 `C`、`H`、`V` 拿不到写工具，它们的落库入口逐条登记在 `tools.base.READONLY_CALL_EXCEPTIONS`（C 4 件、H 4 件、V 1 件）；未登记写工具为 0。

第五，交互契约在 `interactions.py`：矛盾闭环、写入期一致性闸门、检索与重抽取准入都在事务内完成，签名里不带 `store`，三态位（checked / admitted）把“没查”和“查过了没问题”分开。

## 七、与 DSH 的差异及开发纪律

三处刻意不同。其一，DSH 的草稿只活在页面生命周期里，我们的会话记录是追加式审计面：问题与回答都落盘（`user_question` / `user_answer`），因为判据要读它；迟到的回答保留但不立即生效，只在下一次运行被读到。其二，DSH 的审批词表是一次性的允许或拒绝，我们用的是三态加“停在等待用户”（`waiting_for_user`）等运行态读数。其三，界面与提示词以中文为主，用户输入原样显示。

改动本仓时另有开发纪律（不是运行时协作纪律）：命中 FC-27 禁改区要停下来由人走查并取得 2 名 reviewer（见 [`NOAI-GOVERNANCE.md`](NOAI-GOVERNANCE.md)）；脚本遵守三态退出码 0/1/2；动行为要补判据与负控；改动教法或工具面要让提示词版本账与摘要同步（见 [`TEACHING-VERSION-BUMP.md`](TEACHING-VERSION-BUMP.md)）。
