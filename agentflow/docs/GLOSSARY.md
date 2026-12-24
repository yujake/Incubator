# 术语表（GLOSSARY）

读文档卡在某个词上时先来这里。每条只给**一句话定义 + 权威落点**；落点是当前代码的模块或符号，文档链接只是延伸阅读。这套系统自己造的词、或在仓库里有专门含义的词才收；普通编程词不收。同义/旧名放在末尾。

## 一、运行与工作区

| 词 | 一句话 | 落点 |
|---|---|---|
| 工作区（workspace） | 任意目录都能当工作区：台账落 `<ws>/data/`，书架 `library/`，手稿 `manuscripts/`，产物 `out/`；框架不往工作区外写 | `store.Store`、`wellformed/naming.py`；[`WORKSPACE-LAYOUT.md`](WORKSPACE-LAYOUT.md) |
| 工作区根（`--root`） | 全局旗标，写在子命令前；缺省 = 当前目录；`web` 与不带任务的 `start --watch` 例外（找最近的已初始化工作区） | `cli.default_workspace_root`、`cli._nearest_workspace` |
| 冷 / 热 / 收编 | 落点不存在或空 = 冷启动；已是工作区 = 热启动；非空但不是工作区的目录 = 收编（只写标记与项目卡，不覆盖原文件） | `projects.classify`、`projects.ensure_initialized` |
| 一趟 / 运行（run，`sid`） | 从 `start` / `run-agent` 起到结束的一段；会话事件流落 `sessions/<sid>.jsonl`，每行带 `seq` / `ts` / `kind` | `sessions`、`agent_loop` |
| `final` | 这一趟最后交回给派活方的交代；收工门不看 `final` 写得好不好 | `closing._check_delivery` |
| 收工（closing） | 判「这一趟能不能交」的那道门；结论是 `pass` / `fail` / `unknown`，对应退出码 `0` / `1` / `2` | `closing.DEFAULT_CHECKS`、`closing.closing_verdict` |
| 启动自愈（self-heal） | 起跑前清存量病态：S1 死父未消项、S2 终态写权占用、S3 缺陷未开义务、S4 空载体签、S5 继承未签概念补证，另有优化续跑与注销号复位；`--no-selfheal` 才关 | `selfheal.sweep`、`selfheal_concept`、`open_polish_read` |
| 认领 / 转交（adopt / handover） | 稿件写权占用随实例收工转交同族活实例，没有才记 `orphaned`；活实例可 `adopt_claim` 接手 | `manuscripthandover`、`manuscriptids` |

## 二、角色与协作

| 词 | 一句话 | 落点 |
|---|---|---|
| 角色（role） | 十一个：A 检索、B 登记/手稿、C 分析、D 研究、E 数值/实验、F 证明、G 成文、H 审稿、V 验证签发、L Lean 形式化，加主控 M。`schema.ROLES` 是 10 个专家，`CONDUCTOR_ROLE="M"` 另算 | `schema.ROLES`、`schema.CONDUCTOR_ROLE`、`specs/<角色>.py` |
| 主控 M（conductor） | 派活的人：能召唤 M 的出边覆盖的角色、看树、收工；不可被召唤 | `capabilities.ALLOWED_EDGES`、`capabilities.NON_SUMMONABLE` |
| 边 / 可召唤（edge / summonable） | 谁允许叫谁。当前 32 条边；M 的出边是 A/B/C/D/E/G/H；F 由 D 唤起，V 由 B/E/F 唤起，L 由 B 唤起；10 个可召唤、1 个不可召唤（M） | `capabilities.ALLOWED_EDGES`、`NON_SUMMONABLE` |
| 动作（action） | 一个角色能做的动作条目。全部 68 条（A6 B11 C10 D14 E4 F5 G7 H5 V3 L3 M0）；M 的直接出边覆盖 57 条 | `specs.action_table`、`capabilities.CAPABILITIES` |
| 可派活数 | 57 = M 出边覆盖的动作之和；不要把 68 都叫「可派活」（68 含 V/L 等 M 不直接召唤的动作） | 同上 |
| 名册（roster） | 一趟里谁在、谁是谁的父与子；寻址按名册名 / 绝对编号，不按角色代号 | `conductor` 名册、`out/roster/` |
| 绝对编号（task id） | `tasks` 表里的 `t-NNNNNN`；寻址与追责都用它 | `schema.Task`、`tasks` |
| 召唤（summon） / `summon_many` | 派一趟活；`summon_many` 按每个 target 拆成独立 dispatch 行、多实例并发。派活文本里点到猜想要用带语境的写法（`conj:` / 猜想 N / `conj_id=`），裸 6 位号不当猜想引用（D-1）；按 `target` 拆行审计（D-4） | `conductor.summon`、`dispatchpolicy._dispatch_rows` |
| 写集（write set） | 一个角色允许写哪张表；它是**并发轴的读数，不是权限闸** | `capabilities.WRITE_SETS`、`specs.write_sets` |
| 板项（board item） | 挂在板上的待办，落在 `tasks` 行上（`item_state` / `item_close` / `expects`）。收口走 `conductor.close_item`（或证据收口）；作废走 `conductor.void_items`（记 `expired`，不可逆） | `conductor.ITEM_MOVES`、`close_item`、`void_items` |
| 交接（handoff） | 两个同名物：① 交接手稿（有正文，`work/handoffs.jsonl`）；② 交差账（没有正文的静默信号，`out/clock/handoffs.json`） | `work/handoffs.jsonl`、`clockwaitany` |

## 三、文献、命题与证据

| 词 | 一句话 | 落点 |
|---|---|---|
| 阶段 / 候选槽（stage / slot） | 文献入库前的候选流水；`lit_candidates` 是待入库候选表，`literature_pending` 收工格问它清没清 | `litstage`、`closing._check_literature_pending` |
| 收编（admit） | 候选 → `literature` 行的判收；没有可读正文会被整批受控拒 | `litstage`、`search_tools` 的 `lit.admit` |
| 断言 / 命题（statement） | 一条可判真假的结论，由 B 的秘书登记；有 `grade`（强度）与 `kind`（档位）两根轴 | `statementledger`、`secretary_statement` |
| 定义来源（definition provenance） | 定义必须来自台账 active 的概念/定义行；被映射的定义行被放弃或无独立来源会被写口与放弃口拦；缺定义时 G 召 D 生产、H 审覆盖 | `definitioncoverage.ledger_definition_coverage`、`abandon_reference_guard` |
| 关系（relation） | 两条断言/概念之间的一条边（支撑、推翻、推广…）；引文闸认它的 `kind` 与 `quote` | `relations`、`quoteverify` |
| 发签 / 签（sign） | V 对命题或手稿的签发；没有签不许升档。签不写 `proof_no`（号只在台账的 `statement.proof_no`，读侧按稿路径/正文 sha 反查） | `vsigns`、`agent_v` |
| 等级（grade） / 档位（kind） | 等级由五元位现算：`conjecture < strong_conjecture < pre_theorem < theorem`（另有 `not_applicable`/「错误」/`unjudged`）；`evidence_kind` 是历史反算列（`GRADE_TO_KIND`），判定面不读它，**不是第二根轴** | `evidencebits.derive_grade`、`TWO-AXES-GRADE-AND-KIND.md` |
| 引文回验（quote verify） | 断言与来源逐字比对；`quote_verified` 是三态，不是布尔 | `quoteverify`、`quoteevidence` |
| 形式化 / Lean 档 | 交给 Lean 检查器验的那一路归 L；**默认关**，关着时 L 不存在、`formal_tools` 不装配。`theorem` 的 `proof` 级证据需 Lean 机核或穷举证书；主定理通常走 V 签的文本证明 `pre_theorem` | `leanscope`、`tools/formal_tools.py`、`leanscope.is_hidden` |
| 穷举签（exhaustion signature） | E 的穷举证明行不自称 V 已签：写侧只写 `signer_required="V"` 与 `review_state="pending_review"`；真签由 V 的台账回答 | `numericproof`、`vsigns` |
| MAPPING | 论文正文与台账的对应表（`out/package/MAPPING.json` / `MAPPING.md` / `mapping-appendix.tex`）；概念/定义行 `file=main.tex`；`MAPPING.json` 顶层记 `lean_enabled`，`MAPPING.md` 按该档渲染，不随读者 Lean 开关漂移；只有 MAPPING 与附录放台账引用 | `papermapping`、`doc_tools` |
| 放弃 / `no_longer_needed` | 命题没错但不再需要时的放弃档；有有效 V 签、仍被 MAPPING/路径/正文/在册证明引用的不得放弃；必须过秘书的独立必要性判定（`abandonnecessity`），三态 fail-closed。只有重复劳动可放弃，不得拿放弃清 pending、掩盖数学错误或困难 | `statementabandon`、`abandonnecessity`、`secretary_statement_meta` |
| 独立性判定（abandon necessity） | 对 `no_longer_needed` 的一次独立语义审查；判否、没判成、缺判定面、替代命题非 active 或指自身都受控拒 | `abandonnecessity.py`、`Secretary.judge_abandon_necessity` |
| 产物台账（`ARTIFACTS.jsonl`） | 工作区根下的产物归属流水：谁在何时、以什么类别产出了哪个路径的哪份字节；可核 sha、可问归属，不可由 `rebuild` 重建 | `artifacts`；[`PART-ARTIFACTS-LEDGER.md`](PART-ARTIFACTS-LEDGER.md) |

## 四、三态、五态与门

| 词 | 一句话 | 落点 |
|---|---|---|
| 三态（0 / 1 / 2） | 命令与脚本的退出码：`0` 查过且一致、`1` 查过且有问题、`2` **没查成**。`2` 不是 `0` | `stop_reasons.EXIT_CODE_UNIFIED` |
| 五态（`pass` / `fail` / `unknown` / `na` / `blocked_pending_fix`） | 收工门每一格的取值。`na` 不是 `pass`，`unknown` 也不是 `pass`；`blocked_pending_fix` 是查过了、有没修完的缺陷义务，按不能交（exit 1） | `closing.CELL_STATUSES`、`BLOCKED_PENDING_FIX` |
| 收工门 / 八格 | 一次运行能不能收工的八项：`contradictions`、`load_bearing`、`delivery`、`user_pending`、`substance`、`acceptance`、`artifact_ledger`、`literature_pending`。`paper` 已退役，不是一格 | `closing.DEFAULT_CHECKS`、`closing.RETIRED_CHECKS` |
| `can_close` / `machine_pass` | `can_close` 是能不能交的权威三态（`true` / `false` / `null`）；`machine_pass` 是「八格全 pass」的旧口径，有 `na` 格时为假。`can_close=true` 可以与 `machine_pass=false` 并存 | `closing.closing_verdict`、`ClosingReport.can_close` |
| 运行退出码六档 | `run-agent`：`0` 完成并给 `final`、`1` 行为异常、`2` 启动失败/门没查成、`3` 等用户回答、`4` 正常且中途停止（用户/父/预算）、`5` 正常自行停止但没 `final`；未登记的停止理由一律归 `1` | `cli.EXIT_CODE_BY_STOP`、`stop_reasons.STOP_REASONS` |
| 待答问题 / `pending` | `inbox` 列出的、还没有人回答的问题；`pending` 多不是坏读数，真研究要保留并推进；只有重复劳动可放弃 | `userio`、`agent_loop` 的 `ask_user` |
| 三态纪律 | 把「查过了没问题 / 查过了有问题 / 没查成」分开；同一件事的报告里不许把 `unknown`、`na` 读成 `pass`，也不许把空的合法初态读成「没有」 | 全仓通行；见各读数模块 |

## 五、提示词、工具面与版本

| 词 | 一句话 | 落点 |
|---|---|---|
| 教法 | 角色「该怎么干」的那半正文（policy / 手册 / 工具摘要）；进提示词，改它要抬版本 | `agent_prompts`、`specs/*` |
| 提示词版本（`PROMPT_VERSION`） | 教法与工具面的版本号（当前 **p411**）；改教法或工具面就抬一格 | `agent_prompts.PROMPT_VERSION` |
| 工具面 / 工具注册 | 装配给角色的一件件工具。当前 Lean 关 126 件 / 17 模块、Lean 开 129 件 / 18 模块（带工作区实跑口径）；逐角色数量以 `agentflow inspect tools` 现算 | `tools.build_registry`、`tools/__init__.py` |
| 只读角色 | C、H、V：`for_role` 结构性剥离写工具，只保留逐条登记的例外（C 4 件、H 4 件、V 1 件）；泄漏为 0 | `tools.base.READONLY_CALL_EXCEPTIONS` |
| 预设（presets） | 已退役；正文归声明面 `specs/` | [`PRESET-RETIREMENT.md`](PRESET-RETIREMENT.md) |
| 收工门五态 / 八格 | 同第四节；说「门」时默认指收工门 | `closing.DEFAULT_CHECKS` |
| 门（gate） | 本仓有三种，别混：收工门（产品内，判一趟运行）、禁改区门（FC-27，判一次改动）、发布门（本机，判一份交付） | `closing`、`scripts/noai_gate.py`、`tools/release_all.py` |

## 六、同义词与旧名

| 会看到的写法 | 今天叫什么 / 怎么说 |
|---|---|
| 证据等级 | 等级（`grade`）是唯一的轴，由五元位现算；`evidence_kind` 只是历史反算名 |
| `manuscript_rows`（旧键） | `handoff_rows`（交接账本的行数，不是论文份数；旧键仍同值） |
| 「预设」 | 已退役；见 `specs/` |
| 「演示 / demo」 | `demo` 命令已退役（退出 `2`）；离线演示是仓库根 `demo/` 下的 `my-research-6` 与 `triangle` 两份完整导出，另有 `README.md` 与 `PAPER-WALKTHROUGH.pptx` |
| 旧布局 | `reports/`、`documents/`、`manuscripts/handoffs.jsonl` 不再支持，新代码报「旧布局（不再支持）」；`out/experiments/` 是现行落点，`out/paper` 是旧验收落点（现为 `out/package/ACCEPTANCE-TARGETS.json`）；`library/<6位号>/<名>` 现行，旧 `<4位号>/<名>` 与扁平名记 legacy（可读不报错） |
| 「七格 / 六格」 | 旧版收工门的历史读数；今天的组成以 `closing.DEFAULT_CHECKS` 现读为准（八格） |
| `final` 与收工 | 两件事：`final` 是交付交代，收工门是机器判据；`final` 写得好不等于门过 |
