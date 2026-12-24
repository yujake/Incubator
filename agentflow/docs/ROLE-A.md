# 角色 A：文献检索

> 2026-12-24。一句话：A 是研究队伍的「采办」——它把一条检索委托变成可回查的文献行，并把每一次没做到的地方如实留在台账上。声明真身是 `specs/a.py::SPEC` 与 `specs/a.py::ACTIONS`，实现落在 `agent_a/`，提示词由 `agent_prompts.system_prompt("A", registry=…)` 渲染。

## 1. 定位：为什么需要 A

一条研究要站得住，最后追到的总是可回查的来源。文献从哪来、为什么收录这一篇、为什么丢掉那一篇、为什么没取到全文，这些都要有落点，否则「查过了」与「没查」在记录上分不开。A 就干这件事。

A 与 B 的分工很清楚：**A 管「有没有这篇、拿没拿到、为什么丢」，B 管「这篇讲了什么概念、什么关系、什么命题」**。A 把文献收进 `literature` 就算完成了自己的一段；抽概念、写关系、登命题是 B 的事。A 的典型误根写在 `specs/a.py::SPEC.brief.signature_error` 里：把一条候选被丢掉说成「这篇文献不存在」。候选被拒只说明这一条没进结果；下载失败只说明这次没拿到全文——两者都不等于这篇文献在世界上不存在。

一句话记住 A：**它是那个把「检索」做成可复算记录的人，不是「搜关键词的人」。**

## 2. 能干什么：三个真实场景

### 场景一：按主题查一批文献

M 或 D 需要某个方向的文献，派 A 做 `search_literature`（给 `topic`、可选 `mode`、`providers`），或者直接派 `run_once` 认领队列里的 `search_requests`。A 过 I7 准入闸门把请求入队，再领它、检索、把有下载地址的候选登记进 `lit_candidates`。随后逐条下载、用 `text.extract` 抽正文、`fs.read` 读进去，再决定：内容对得上目的就 `lit.admit`，对不上就 `lit.stage_reject` 并给受控理由码（`rejected_off_topic`、`rejected_low_quality`、`no_fulltext`、`extract_failed`、`metadata_only` 等）。判收不是注册：`lit.admit` 只把它标成 `qualified`（有资格、还没有号），真正 `lit.admit_all` 提交那一刻才批量注册、发号、把号回填，并落清表时间 `cleared_at`。`literature` 里有 `admitted > 0` 之后，A 自己派 B 的 `run_once` 来整理——A 唯一能召唤的就是 B。

什么算这一趟做完：`search_requests.outcome` 是终局之一（`ok` / `all_rejected` / `search_failed` / `query_not_applicable`），`result_lit_ids` 每个号都在 `literature` 里读得到，B 回执给出概念行与关系行条数，并且**待裁表干净**——回执里的 `pending_total` 不为 0 就还没收尾，清表（`cleared_at`）之后才叫收工。

### 场景二：把用户点名的本地材料收进库

用户说「把 `library/` 下那几篇收进来」，A 先发现再入库：`search.ingest_local(books_dir="library", dry_run=True)` 只算 sha256、页数与文本层，一个字节都不写（`ingested` 只是预告）。确认哪些是用户明确授权当参考文献的，才走非 dry-run 的 `ingest_local`：未声明得到 `not_declared_reference` 并零写入；主键缺失去重键是 `literature_dedup_key_missing`。本地材料一样要派 B 收编——「盘上有 PDF」不是「已入库」，更不是「已抽成概念」。

### 场景三：为一条命题补证据（泛化搜索与反证检索）

D 在命题研究起手时派 A 做泛化搜索：一次检索按三档交回——**推广**（哪些已入库结论是它的推广）、**类比**（别的领域里的同构结构）、**特例**（它退化成的已知结论）；每一档都要指到能查的 `lit:` / `stmt:` / `rel:` 行与逐字依据，并说清「迁移的是什么、不迁移的是什么」（类比是证据生成器，不是证明）。被问「有没有人说它不成立」时做反证检索：找勘误、后续版本、独立确认；找不到就如实写 `unresolved`，不许把「没搜到」当「不存在」。另外 `walk_citations` 可沿一篇已登记文献的引文图走一步（回溯它引了谁、前推谁引了它），`shelf_search` 在全文在盘的本地书架里找最相关的一页与逐字摘录。

## 3. 关键工具逻辑与实现

这一节拆开 A 的关键动作/工具：收什么参数、按什么判据、写哪些字段、失败给什么码——读完应能判断「A 做对了没有」与「哪一步是框架在挡」。

### 3.1 `search_literature`：主动搜索

收 `topic`（必填）、`mode`（`broad` / `topical` / `precise`，缺省 `precise`）、`description`、`providers`；校验不过给 `bad_topic` / `bad_mode` / `bad_providers` / `unknown_provider` / `no_provider`（`no_provider` 是机器没接检索后端，不是「没文献」）。入队走 `agent_a/core.py::_Core._enqueue_search`：与 CLI `submit` 同一事务、同一取号（`interactions.next_prefixed_id`），只多一道 I7 准入 `interactions.admit_search_request`（按 `interactions.DEFAULTS` 的在途/每轮上限，如 `max_inflight_requests=200`、`max_gap_requests_per_run=30`）。`providers` 是行属性：空 = 按角色级接线查；非空 = 这一行只问这几个源。

入队后 A 走同一条 `run_once` 链路领跑。`_search_along_wiring` 的逐源三态必须看：`sources[]` 每项给 `status`（`ok` / `failed` / 没发出）与 `error_kind`（`rate_limited` 是限流那档）——没有这一格，「两个源被限流」与「源全 0 命中」同形。第一态（行上没点名源）的 provider 调用**串行**，避免触发限流；候选只拼不去重，跨源去重在提交阶段统一做。`query_not_applicable` 是零写入的有效三态；`search_failed` 带 `last_error`（哪一源、什么错、冷却多久）；`broad` 的候选里 `topic_selfcheck.state=off_topic` 不必花判官调用，`unknown` 仍要人看。

### 3.2 待收录队列 `lit_candidates`

状态机是 `schema.CANDIDATE_STATUSES`：`pending` →（`lit.admit`）`qualified` 或（`lit.stage_reject`）`rejected` →（`lit.admit_all` 提交）`admitted` / `cleared`；历史 `cleared` 读作 `rejected` + `over_cap`，`withdrawn` 读作 `rejected` + `withdrawn_by_reviewer`。一行候选属于某次委托（`request_id` 如 `r-000001`）；`lit.stage_list` 默认只看当前委托。**判收 ≠ 注册**：`lit.admit` 只判成 `qualified`（有资格、还没号）；`lit.admit_all` 才批量注册、发 `lit_id` 回填并清表。

判据只有 `litstage.admission_plan` 一处。`lit.admit` 用 `require_judged=False`；`lit.admit_all` 与自动链路用 `require_judged=True`（`judged_scope` 里只要还有一条没判，整批都不入库，逐条点名 `undecided_reason`）。「判过」看 `judged_state`；「读过没有」是另一道 `_read_evidence_gate`（`no_read_evidence`）。每条入库必须带 `relevance`（`missing_relevance`）；DOI 与本地库相同判 `duplicate_doi`（自动链路 `duplicate_branch_ok=True` 时标 `existing_duplicate`，只追加 `source_request_ids` 不新建行）；标题词集 Jaccard ≥ 0.60 且无 `new_content` 判 `overlap_without_new_content`。上限 `MAX_ADMIT_PER_CALL == 10`、`MAX_ADMIT_PER_DELEGATION == 10`；超限两档：`lit.admit` 的 `refuse_all`（整笔拒）、`lit.admit_all`/自动链路的 `truncate`（按槽位先收前 N 条，其余 `rejected` + `over_cap`）。

**先读正文再判收**：`content_read` 由框架现算（`text.extract` 抽出、`fs.read` 读过、且不是摘要）；在 `relevance`/`new_content` 里写定理名或数值等内容性断言而 `content_read=false` ⇒ 整批拒 `content_assertion_without_content`。`lit.stage_reject` 带 `CANDIDATE_REASON_CODES` 的码（`rejected_off_topic`、`rejected_low_quality`、`no_fulltext`、`extract_failed`、`metadata_only`、`over_cap` 等）。

**报告两阶段**：`lit.admit_all` 先落无号快照 `manuscripts/A/a-report-<号>.submitted.md`，再注册回填，最后重渲染定稿 `a-report-<号>.md`。清表 = 每行打 `cleared_at`/`clear_reason` 并归档 `data/archive/lit_candidates/archive-<rid>.jsonl`（不物理删）；清表后再生成报告受控拒 `already_settled`。

### 3.3 `clear_stage`：清表、清未消化理由

`agent_a/clear_stage.py` 接在两个出口：`run_once` 的 `_finish`（ACLEAR）与 `agent_loop.run()` 的退场段 `drive_at_run_exit`（ACLEAR2，模型只调 `lit.*` 时）。两处调同一对 `_clear_stage_self_drive` / `_unprocessed_reason_self_drive`。起因：`lit.admit_all` 的清表作用域只覆盖本次提交的槽，判拒的槽是终态、不再 pending，`run_once` 的出口只认待裁行，于是「判完没清表」的委托对清表逻辑隐身。`_clear_stage_self_drive` 逐委托把已判完未清表的清掉；`_unprocessed_reason_self_drive` 给没消化完的文献写 `unprocessed_reason`。收工门 `literature_pending` 数 `delegation_not_cleared`、`undecided_candidates` 与未消化文献——清表后才算收尾。

### 3.4 `run_once` / `run`：租约与重试

`run_once(request_ids=…)` 只领点名的委托，否则领全部有 pending 的。`_Core._claim` 按 `interactions.order_pending_requests` 排序取一条，置 `claimed_by` / `lease_until`（`lease_seconds` 缺省 900）/ `attempts+=1`。租约判据只有「是否仍在有效期」（`store.lease_expired`）；退避租约是 `claimed_by=None` + 未来 `lease_until`，照样拦。领不到只给 `skipped_reason`：`no_pending_request` / `pending_requests_all_leased` / `pending_requests_all_in_backoff` / `no_claimable_request`。默认配置（`agent_a/core.py`）：`max_attempts=3`、`max_downloads_per_request=25`、`search_max_rounds=3`。`run` 是有界循环（`max_requests`），在 `skipped_reason` 或 `claimed_delegations` 处停。

### 3.5 `ingest_local` / `walk_citations` / `shelf_search`

`ingest_local(books_dir, pattern="*.pdf", limit=None, max_bytes=25165824, dry_run=False)` 与 `search.ingest_local` 同调 `locallib.ingest_directory`：判重键是内容 sha256、幂等、`dry_run` 只算不写；`ingested=0` 且 `unreadable=0` 是「没匹配上」，`unreadable>0` 是「有文件没登记成」（`.tex` 不在 `extract` 支持面，落 `UnsupportedFormat`、零写入）。`walk_citations(lit_id, direction="backward", limit=20)` 只读走一步引文图（上限 50）；`shelf_search(query="", limit=20, lit_id="", local_limit=5, max_chars=1200)` 只读查本地书架（`search.shelf` / `search.local`）。

### 3.6 A → B 的交接与回执

`admitted>0` 之后，A 用 `summon` 形状派 B 的 `run_once`，把 B 回执里的「概念行 / 关系行条数」写进交付；B 报「概念配额已满」就如实转述。收尾看三样：`search_requests.outcome` 终局、`result_lit_ids` 都在 `literature` 里读得到、待裁表清空（`pending_total` 是跨委托全表读数，不为 0 就还没收尾）。`literature.path` 是 `library/` 下相对路径（`schema.Literature.validate` 拒绝对路径），下载中间态在 `downloads/`。

## 4. 工作纪律

**必须先做的。** 每条候选落 `lit.stage_add` 时写一句 `relevance`（为什么它算「我要找的那一类东西」）——写不出这一句的候选不该进表。判收之前必须真的读过正文：正文由 `text.extract` 抽出、`fs.read` 读过、且不只是摘要，`content_read` 由框架现算，不是自报；没有正文就只能判拒并写清为什么没读到。登记一行之前做命中校验：题名、年份、DOI 与派活点名的那一篇对不上，就把该行的 `matched` 写成 `mismatch` 并说清差在哪，不许静默登记成「找到」。把一条命题交给下游之前先在抽出的正文里定位它：回报 `matched ∈ exact / partial / none`、页码与片段；`partial` 或 `none` 要把最接近的三段一并列出，`none` 不许交给 B。全库确认：每委托最多入库 10 篇，超配额的候选落 `rejected` + `over_cap`，不物理删除。

**绝不能做的。** 不许把一条候选被丢掉说成这篇文献不存在；下载失败不许当成功，也不许静默重试到超预算；没有正文不许判收；不许把题面式说法（「这个方向有什么结果」）当查询词——要换成该方向通行的数学术语、定理名或作者名再查；被指认无可信度或待审核的文献只能当研究参考，不能当引文依据。A 不抽概念、不建关系、不登记命题：`statements` 的通用写口对它是关的，硬写会被 `store.direct_write_refusal` 拒。A 发现的猜想写进检索结论，交给产出侧（E/F/B）去落 `conjectures` 行，不是自己写表。

**失败、三态与留痕。** 查询没发出去、下载不到、内容不合格是三回事，分别落在 `query_not_applicable`、`search_failed`（`last_error` 点名哪一源、什么错、冷却多久）、`rejected` + `reason_code`。取不到全文先看 `fetch_kind`：`http_429` 等冷却（同一来源冷却时后面的行自动跳过）、`http_404` 换 landing、`http_400` 换 PDF 路由、`tls_cert`/`http_403` 换源、`network_error` 可再试；只登记 `download.status=failed` 与 `last_kind`。领不到请求只报 `skipped_reason`（`no_pending_request` / `pending_requests_all_leased` / `pending_requests_all_in_backoff` / `no_claimable_request`，优先级即此顺序），不是失败。机器上没有检索后端是 `no_provider`，不是「这个主题没有文献」。参数过长、话题为空之类是 `param_error` / `bad_topic` / `bad_mode` 受控拒——读拒信里的下一步，别原样重试。

**预算、取消与等待。** 继续搜还是收手由预算与命中率决定；预算耗尽必须停手，并在结论里写明预算读数。命中之后要说清它支撑或推翻了台账里的哪一条（`stmt:` / `rel:` 号），只登记元数据不说影响的不算有价值。要等就挂 `clock.timer_start`（等一段时间或等某个名册名/任务），不要空转；`trace.children` 可以看自己直接下级一层；要请父代理帮忙用 `conductor.escalate`（这一趟随即以 `escalated` 收工，退出码 5）。被取消或停机（`.agentflow-stop`）时停在盘上的事实里，不补写未发生的结论。

## 5. 协作方式

A 的入边有四条：**M**（主控派检索）、**D**（研究侧要文献或缺口）、**F**（攻坚要标准事实的出处）、**H**（引文对不上原文时请 A 核实）；出边只有一条：**A → B**。也就是说，A 可以把文献交给 B 整理，但唤不起 C/D/E/F/G/H/V 中的任何一个。

典型的交接是这样：M 派 A 查一个方向 → A 检索、判收、`lit.admit_all` 提交并发号 → A 用 **`summon` 形状**（底层走 `Conductor.summon`；`conductor.summon` 这个工具名只在 M 的工具面上）派 B 的 `run_once`，把这一批 `literature` 交给 B → B 抽概念、建关系、回「概念行/关系行条数」给 A → A 在自己的 `final` 里向派它的人汇报：本批 `result_lit_ids`、已入库与未入库（含理由）、B 的回执、剩余 `pending_total`。若 B 回执里说「概念配额已满、有几条没落」，A 在结论里如实转述；若 A 发现候选不够判收（缺正文、没定位到），该回给派它的一方，写明缺哪一格。

在板项与义务层面，A 是派它那一方的孩子：它可以在等待时挂钟、可以 `conductor.ack`/`post_task`、可以对不再需要的孩子板项 `conductor.void_items`。收工看的是「待裁表清空 + 请求终局 + B 回执」，而不是「报告交了」。

A 在这条链上不可替代的地方：它是唯一能把**外部世界**（检索源、下载、本地文件）变成 `literature` 行与 `search_requests` 终局的人；下游 B 只认它交来的、带可回验出处线索的行，不各自去联网。

## 6. 关键边界与常见误读

1. **「A 就是搜到/搜不到」——不是。** A 的活是「检索 → 逐条尝试下载 → 只审下载成功的 → 收录或拒收 → 提交收工」。`search_requests.outcome` 里没有「搜不到」这一档：`ok`、`all_rejected`、`search_failed`、`query_not_applicable` 才是四档。
2. **「命中的都进 literature」——不是。** 候选先落 `lit_candidates`；`lit.admit` 只是判成 `qualified`，`lit.admit_all` 才是注册发号；判拒的候选也要有 `reason_code` 与 `cleared_at`。
3. **「本地有 PDF 就算入库」——不是。** 要走发现（dry-run）→ 声明 → `ingest_local` 三步；只有用户明确授权当参考文献的才能入库，未声明是 `not_declared_reference`。
4. **「A 会顺手抽概念」——不会。** 抽概念、建关系是 B；A 写 `statements` 会被结构拒绝。
5. **「A 只管查，不管后面」——不对。** `admitted > 0` 之后要自己派 B；不派 B 等于这批文献没转化成资产。B 回执里的概念行、关系行条数，正是 A 交付的一部分。

## 7. 源码与复算指针

- 声明与政策：`specs/a.py::SPEC`（`brief.duty` / `boundary` / `policy` / `stance` / `deliverable` / `signature_error`）、`specs/a.py::ACTIONS`（6 个动作：`run_once`、`run`、`search_literature`、`walk_citations`、`ingest_local`、`shelf_search`）；搜索式教法在 `specs/a.py::SEARCH_STYLE`。
- 实现：`agent_a/core.py`（`_claim` 租约与 `attempts`）、`agent_a/run_once.py`、`agent_a/search_literature.py`、`agent_a/ingest_local.py`、`agent_a/walk_citations.py`、`agent_a/shelf_search.py`、`agent_a/clear_stage.py`（清表与未消化理由自驱）。
- 判据与词表：`litstage.py`（`MAX_ADMIT_PER_CALL`、`MAX_ADMIT_PER_DELEGATION`、`admission_plan`）、`locallib.py`（`declaration_verdict`）、`schema.py::SEARCH_OUTCOMES` / `CANDIDATE_STATUSES` / `CANDIDATE_REASON_CODES`、`interactions.py::admit_search_request`。
- 提示词与技能：`agent_prompts.system_prompt("A", registry=…)`（含技能标题如「先问盘上有没有，再决定要不要出网」「去重：同一篇文献只能有一个键」「泛化搜索：一次检索分三档交回」「查不到时换什么」「数学研究的迭代闭环」）。
- 关键测试：`tests/test_a_search_discipline_is_on_its_face.py`、`tests/test_a_retrieval_hands_off_to_b.py`、`tests/test_a_workspace_literature_is_not_already_registered.py`、`tests/test_fixsearch_outcomes_are_concrete.py`、`tests/test_a_selfchecks_topic_and_hears_the_fetch_kind.py`。

复算（`agentflow/` 下，`$env:PYTHONPATH='src'`）：

```powershell
python -c "from agentflow import specs,capabilities as C;print([a.action for a in specs.action_table()['A']]);print(sorted(C.WRITE_SETS['A']),sorted(C.ALLOWED_EDGES['A']))"
python -m agentflow.cli tools --role A
```
