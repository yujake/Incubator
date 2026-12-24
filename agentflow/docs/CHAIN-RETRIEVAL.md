# 情形链：缺文献、补外部证据与候选收录

研究做到一半发现库里没有支撑、用户点名了几篇本地材料、想从一篇在册文献往外走一步引文，都会落到同一条链上：A 检索并判收，把候选变成 `literature` 行，再派 B 抽成概念与关系；B 抽出的东西由 C 做结构分析或由 D 立项；关系有没有原文由 `relations.quote_verified` 回答。终点不是“查到了”，而是“收进 `literature` 且被 B 消化”，否则收工门 `literature_pending` 会拦。

## 1. 触发

- **D 判出证据缺口。** `assess` 返回 `insufficient` 后，`submit_gaps` 把缺口写成 `search_requests` 行并把请求号记进问题的 `waiting_request_ids`；`poll` 看新到的文献是否答上了在等的问题。
- **C 判出结构缺口。** `gaps(submit_requests=true)` 把通过否决、confidence 达到 medium 的候选直接写成检索请求；调用方不开这个开关时 C 只出报告、不写 `search_requests`。
- **M / D / F / H 点名要查。** M 可派 A 的 `search_literature(topic)`；D 为在等的问题补检索；F 缺依赖面证据时派 A；H 核引文原文时也可派 A。
- **用户给了本地材料。** 只有用户点名的本地文件才可 `ingest_local`；`walk_citations` 从已登记文献走一步引文图、`shelf_search` 在本地书架上找全文与逐字摘录，两者只读。

## 2. A 的入口：请求怎么入队、怎么终结

`search_literature(topic, mode="precise", description="", providers=None)` 按主题现查一次：先过 I7 准入闸门（`interactions.admit_search_request`，与用户 `submit` 同一路径）入队，再走 `run_once` 的领取 / 租约 / 退避 / 判重 / 下载链。`mode` 取 `schema.SEARCH_MODES` 的 `broad`/`topical`/`precise`（缺省 `precise`）；`providers` 给不认识的名字得 `unknown_provider`。

`run_once` 至多处理一条待办；`run` 是有界循环。队列里没有可领时 `skipped_reason` 逐个点名：`no_pending_request`、`pending_requests_all_leased`、`pending_requests_all_in_backoff`、`no_claimable_request`——这是“没领到”，不是“没文献”。

请求终局是 `schema.SEARCH_OUTCOMES`：`ok`、`all_rejected`、`search_failed`、`query_not_applicable`。`search_failed` 指源侧拿不到文件（限流 / HTTP 错误 / 超时 / 404 / 只有题录没有可下载地址），是“下载不到”，不是“查无此文”；`query_not_applicable` 指题面抽不出英文关键词（`query_not_applicable_cjk`），入队前返回、零写入。旧 `no_results` / `gave_up` 只作兼容读。调用不成立时受控拒：`bad_topic`（空主题）、`bad_mode`、`unknown_provider`、`no_provider`（机器上没接检索后端）——`no_provider` 绝不能读成“这个主题没有文献”。下载失败按 `fetch.py` 的失败档记 `download.status=failed` 与 `last_kind`（如 `http_{状态码}`、`tls_cert`、`network_error`）；限流冷却秒数写进 `last_error`，冷却期内同一来源的行自动跳过。

## 3. 候选暂存与判收：`lit_candidates`

宽检索命中的题录先进 `lit_candidates`（`lit.stage_add` 落 `pending`），经判收才进 `literature`：判收用 `lit.admit` / `lit.admit_all`，判拒用 `lit.stage_reject`（带 `schema.CANDIDATE_REASON_CODES` 理由码），也可 `lit.stage_withdraw`；`lit.stage_list`、`lit.overlap_check` 供查看与查重。

- **判收前必须读过正文。** `lit.admit` 只接受有回读证据的候选（`content_read` 由框架现算）；只有题录、摘要或抽取失败的只能判拒并给理由码（`no_fulltext`、`extract_failed`、`metadata_only`、`rejected_off_topic`、`duplicate_doi`、`overlap_without_new_content` 等）。
- **配额与重叠由 `litstage.admission_plan` 判。** 单次与单委托入库上限各 10 篇（`litstage.MAX_ADMIT_PER_CALL`、`MAX_ADMIT_PER_DELEGATION`）；超配额的候选落 `rejected` + `over_cap`，不物理删除。状态取 `schema.CANDIDATE_STATUSES`：`pending`、`withdrawn`、`rejected`、`qualified`、`admitted`、`cleared`；历史 `cleared` 在读侧折成 `rejected` + `over_cap`。
- **每条候选判完要有 `cleared_at`。** `lit.admit_all` 会批量注册、回填、归档并清表，清表作用域是“这一次提交覆盖的槽”。A 在 `run_once` 每个出口由 `agent_a/clear_stage.py::_finish` 自驱收尾：已判完但还没清表的委托自己补齐；`drive_at_run_exit` 还覆盖“一次 `run_once` 都没调、只用 `lit.*` 判收”的那一趟。它不替模型判收，也不动 `literature.processed`。

## 4. 登记进 `literature`，以及本地材料

判收通过的行由 A 登记成 `literature` 行（下载落 `library/<文献号>/`，`literature.path` 指向盘上原件）；去重键缺失记 `literature_dedup_key_missing`。本地材料有一条单独的声明闸：非 dry-run 的 `ingest_local` 与自动登记链都过 `locallib.declaration_verdict`，未声明的得 `not_declared_reference`、零写入。`ingest_local` 按 sha256 幂等、不联网，可 `dry_run`。

## 5. 交给 B：抽取概念与关系

文献收进 `literature`（`admitted > 0`）后，下一步就是派 B 的 `run_once` 整理——A 的职责面写明“只检索不收编是浪费预算”；A 唯一能派的角色就是 B（`A→B`）。B 的 `run_once` 领取 `literature` 里 `processed` 不为真的行，抽概念行（`statements`，`kind="concept"`）与关系行（`relations`），回执带概念/关系条数与未消化原因。

关系行必须有 `quote` 与 `page_range`；引文逐字回验由 `quoteverify.check_quote` 做，三态写进 `relations.quote_verified`（True / False / None），同时落 `quote_span`、`quote_reason`、`quote_mode`。不是 `True` 时必须写 `quote_reason`；`quote_mode` 说明逐字或语义，语义由 H 的 `judge_quote_semantics` 判、由 B 回填。概念同一性判不了是 `concept_identity_unjudged`；概念 `origin` 只有 `external_lit`/`own_result`，自造要 `self_authored=True`，否则 `concept_origin_refused`。B 用 `table.create` 手工登记、没走 `run_once` 时，`processed` 可能仍是假——A 的收尾自驱会给“确实消化过”的行补 `unprocessed_reason`（带 statements / relations 条数），但**不翻** `processed`（那是 B 的证据位）。

`quote_verified` 是这条链承重的一格：C 的缺口判断会否决“相关关系的 `quote_verified` 全为 false”的候选；收工读数也按 `evidencebits.quote_state` 把 `statements` 与 `relations` 合起来数。

## 6. 抽完之后：进 C 还是进 D

- **B → C**：B 可派 C 梳理链或做结构读数。C 只读；报告型动作落 `analysis_reports` 一行与 `manuscripts/C/c-analysis-<号>.md`，查询型动作只返回、不落表。`gaps` 先按确定性规则算否决项与候选，`submit_requests=true` 时才提交成 `search_requests`（`submitted_by="agent-C"`、`mode="topical"`、按净分降序、按主题与已有未完成请求去重；单次上限 `interactions.DEFAULTS["max_gap_requests_per_run"]` = 30，全局在途上限 `max_inflight_requests` = 200，超限拒绝而不是排队）。
- **B → D**：B 认为缺陷在路线本身时可派 D 立项；D 也可把 C 的报告经 `ingest`/`ingest_detailed` 消化成 `research_questions` 行，读 `analysis_reports.summary` 作第一入口。D 的 `poll` / `consider` 决定继续 `research` 还是 `submit_gaps` 补下一轮。文献不会自动变成研究结论，要经 D 的判断与 B 的登记。

## 7. 门、失败读数与清表

收工门 `literature_pending`：`lit_candidates` 全表还有 `pending`（跨委托，旧委托残留也算）⇒ `fail` + blocker；当前委托提交后每一行没有 `cleared_at` ⇒ `fail` + blocker；表读不到 ⇒ `unknown`。读数点名表名、委托与 ids，出口是 A 的 `lit.admit` / `lit.stage_reject` / `lit.admit_all`。

`acceptance` 格里还有 `literature_unprocessed`，数的是 `literature` 里 `processed` 不为真的行——那是 B 的消化面，与 `literature_pending` 不是同一件事。常见断点：`search_requests.outcome` 与 `attempts`；`lit_candidates.status` + `reason_code`；`literature.processed` 与 `unprocessed_reason`；`relations.status` 与 `quote_verified`；`download.status` / `last_kind`。空表不是“没有缺口”：关系数据为空时 C 的 `gaps` 返回 `ok=False`、不登记；A 的 `no_provider` 是“没接后端”；`checked=False` 是没查成。

## 8. 结束与下一步

`outcome="ok"` 且候选判完、清表完成、B 抽出了概念与关系：文献进入资产库。D 的等待问题可由 `poll` 拉回 `researching`；后续命题化走 `CHAIN-CONJECTURE-TO-THEOREM.md`。全是 `all_rejected`：看 `reason_code` 决定换主题、换源还是放宽。`search_failed`：等冷却、换源或换术语再问，不要当“没有这篇”。仍有 `pending` 候选或行没 `cleared_at`：`literature_pending` 会挡住收工，先让 A 判完并清表。用户给的材料没被声明：`not_declared_reference` 在 `ingest_local` 处受控拒。中断、停机或换工作区见 `CHAIN-STOP-RESUME-INHERIT.md`。

## 9. 源码

- 动作与词表：`specs/a.py::ACTIONS`、`specs/a.py::SPEC`、`specs/b.py::ACTIONS`、`schema.py::SEARCH_OUTCOMES`、`schema.py::CANDIDATE_STATUSES`、`schema.py::CANDIDATE_REASON_CODES`
- 候选与配额：`litstage.py::admission_plan`、`litstage.py::MAX_ADMIT_PER_CALL`、`litstage.py::MAX_ADMIT_PER_DELEGATION`、`litstage.py::clear_delegation`
- 请求与本地：`interactions.py::admit_search_request`、`interactions.py::DEFAULTS`、`locallib.py::declaration_verdict`、`agent_a/clear_stage.py::_finish`
- 引文与门：`quoteverify.py::check_quote`、`evidencebits.py::quote_state`、`closing.py::_check_literature_pending`
