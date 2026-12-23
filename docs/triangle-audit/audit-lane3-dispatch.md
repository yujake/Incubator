# triangle 收尾期审计 lane 3：dispatchpolicy / statementabandon / repair --supersede-exhaustion

- 审计时间：2026-12-23 02:10–02:32（+08:00）
- 仓库：`D:\Incubator\agentflow`（git 根 `D:\Incubator`，HEAD `837856ae`）
- 口径：**只读**；未改任何 tracked 文件、未跑全量测试/格式化；所有探针/副本都在 `D:\Incubator\temp\pptrework\`。
- 树是并发在改的：本报告结论以 **02:32 左右** 的树为准（关键文件 mtime：dispatchpolicy 02:01:35 / statementabandon 01:50:58 / secretary_statement_meta 01:56:43 / exhaustionrelinkrepair 02:02:04 / rowscope 01:50:37 / tools/table_tools 02:12:23）。
- 期间观察到一次**已由 audit-ownership 修掉**的回归：`table_tools._rows` 在 01:57–02:12 之间把 `if _RS.owned(table):` 误缩进进 `if table == "tasks":` 的 `return` 之后（读侧漏收窄）。我 02:10 单跑 `tests/test_k11_row_ownership.py::test_b_e2_cannot_see_e1_experiment_row` 实测 **1 failed**；02:12:23 后重跑整文件 **7 passed**，当前 `_rows` 已恢复（`table_tools.py:154-158`）。不计作当前缺陷，详见 §7。

## 0. 一句话结论

三处修复里：
- **dispatchpolicy**：机械边界确实挡住了 `b-proof-` / `stmt:` / `exp:` / `t-` / 64 位 sha / 结构化字段的一部分，但**只修了一半**——真机 4 次误拒中按当前树重放仍有 **2 次会被拒**（23:47:02 的 `experiments 表 000001`；01:20:49 的 `000004 = …` / `['1253','000005']`）；`_NON_NAMING_KEYS` 漏了真机实际用到的 `question_id`/`research_question_id`/`experiments`/`experiment_ids`/`obligation_key`/`statement` 等；`problem_key` 被误跳形成绕行；`summon_many` 的离线读法整类丢失（11 条）、运行时漏 `notify.body`/顶层 `why`；裸号仍漏 `000007.` / `No.000007` / `conj-000007`，仍误中 `stmt_id=000007`。
- **statementabandon / concept 行**：`given` 仍走闸这一改**方向正确、实测未误放行**（concept + math_error/difficulty/counterexample/space_too_large 在证据/判定面缺失时全部 fail-closed；no_longer_needed 的 marker 能由框架拼出）；但 `no_longer_needed` 对**所有 kind** 只要非空 `abandon_basis` 就放行（已实测 theorem 用 `"x"` 也能过，是否只授权给 concept 需业主确认）；`has_evidence` 对完整 `no_longer_needed` 行读成 `False`；D/F/M 的提示词正文仍写「四档之一」并漏教 `no_longer_needed`（渲染后的 prompt 实测自相矛盾）。
- **repair --supersede-exhaustion**：正常 dry-run/apply/幂等/快照/回读/ledger 的骨架能跑（02:02:15 探针副本上成功作废过 000004→000009、000006→000008，ledger 的 `after_sha256` 与盘上一致）；但**没有一条测试**，且存在可复现的实缺陷：**自取代**（`--ids 000008 --by 000008 --apply` 真的把有效且已签的 000008 作废成「被自己取代」）、**documents 引用保护读错字段**（只拼 `body`（Document 没有此列）+ `markdown_path` 字符串 + `sections`；不读 `claims[].citations` 也不读 markdown 文件；探针里论文 claims 与正文都写 `exp:000006` 仍判为“未引用”）、**归属/引用检查 fail-open**（owner task 查不到 / owner 字段空 / tasks 读失败 / documents 读失败 → 都放行）、重复 pair 静默去重造成 `changes`/`supersede`/ledger 不一致、事务内不重读目标行（与 relink 兄弟实现不一致）。真实 triangle 最终走的是 **E adopt + `void_experiment(no_longer_needed)`**（000004/000006 现在是 `voided/no_longer_needed`，真实项目没有 supersede ledger），这条维护命令在真机并未被使用。

## 1. 结论清单（严重性 / 真缺陷 / 证据 / 建议）

> 严重性：高 = 会导致真机误拒/误作废有效证据或核心保护失效；中 = 明确判据/读数错误或重要覆盖缺口；低 = 局部一致性/文档/测试缺口；信息 = 需口径确认或设计取舍。
> “需审批”= 改语义/权限面/数据口径，建议业主先确认。

| ID | 级别 | 真缺陷? | 结论 | 决定性证据 | 建议 |
|---|---|---|---|---|---|
| **D-1** | **高** | 是（修复不完整） | 新 BARE 边界仍把自然语言里的**真命题号/实验号**当成猜想号：按当前树重放 4 次真机拒绝，**23:47:02 仍有 000001 命中、01:20:49 仍有 000004/000005/000006 命中**（2/4 仍会拒） | `_l3_probe_replay.py` / `_l3_probe_paths2.py`；真机 `triangle-close.jsonl:370`（`experiments 表 000001`）、`:2912`（`000004 = …`、`第 92 行 000004 = …`、`['1253','000005']`）；旧/新命中数见 §2.1 | 根因是三张表共用 `000000` 号段，**裸号本身不可判**。建议改口径为“必须带猜想语境”（`conj:` 前缀或“猜想 N”），或至少不把已解析为 stmt/exp 的裸号当 conjecture；**需用户审批**（会改变判据射程）。短期可先加 `#p1`、`表 N`、`= sha` 等上下文排除，但治标 |
| **D-2** | **中** | 是 | `_NON_NAMING_KEYS` 漏掉真机 D 载荷里实际出现的结构化 id 键：`question_id`(3)、`research_question_id`(2)、`experiments`(2+2)、`experiment_ids`(1)、`obligation_key`(1)、`repair_items[].statement`(1)；这些值均为裸 6 位，按当前规则会误中（如 `000000`/`000002`/`000004`/`000006`） | `_l3_probe_keysurvey.py`、`_l3_probe_paths2.py` 的 path 列表（§2.2） | 补 `question_id`/`research_question_id`/`experiments`/`experiment_ids`/`stmt_ids`/`statement`/`obligation_key`/`target_stmt`/`stmt`/`ref`；**不要**补 `conj_id`/`conjecture_id`（那是点名） |
| **D-3** | **中** | 是（若承认 `problem_key` 可携带猜想号） | `problem_key` 被放进了 `_NON_NAMING_KEYS`，D 可只通过 `params.problem_key="000007"` 点名猜想而完全不红：探针 A 里 D 的 task 无号、plan.problem 无号、plan.problem_key=`000007`，`dispatches=1, violations=[]` | `_l3_probe_bypass.py` A 段；`table_tools.py:882-883` 注释「`attack_plans.problem_key` 就是它的 `conjecture_id`」；`conductor.py:9548-9550` 把 `problem_key` 与 `conjecture_id` 同列 `planned`；`specs/d.py:276` 明说不要拿猜想号当命令 | **从 skip 集合移除 `problem_key`**（它是标识键，不是自然语言）；如业主认定它永远不算点名，需在 policy 里明确写死。**建议审批** |
| **D-4** | **中** | 是 | `summon_many` 有双盲区：(a) 离线 `_dispatch_rows` 把 `shape="summon_many"` 整类丢掉——真机 11 条 D `summon_many` 一条没进 `d_dispatch_records`（`dispatches=31` vs 实际 31 summon + 11 summon_many）；(b) 运行时 `_dispatch_policy_reading` 只把 `targets` 拆成事件，`targets[].brief`/`params` 自然语言能抓，但**顶层 `notify.body`、顶层 `why` 里的 `conj:000007` 抓不到**（探针 `violations=[]`）；而 `summon` 形状的 `why` 是会查的 | `_l3_probe_offline.py`（`D agent_step shapes: summon_many 11 / summon 31`；`_dispatch_rows kept 31`；离线 violations 只来自 summon）；`_l3_probe_runtime.py`（`brief`/`params.problem` 红；`notify`/`why` 绿）；`agent_loop.py:17748-17757` 只取 `payload["targets"]`；`dispatchpolicy.py:123-130` 过滤不含 summon_many | 离线 `_dispatch_rows` 按 `targets` 展开 `summon_many`（或保留整条并标记）；运行时若 `why`/`notify.body` 属“派活文本”，把顶层字段并入同一批事件。补 summon_many 回归测试 |
| **D-5** | **中** | 是（两个方向都错） | 新正则仍有漏/误：漏 `000007.`（英文句末）、`No.000007`、`conj-000007`、`000007-000008`、`000007/000008`；误 `stmt_id=000007` / `stmt=000007` / `experiment_id=000007` / `ref=000007` / `path=000007` / `problem_key=000007`（`=` 不在 lookbehind 排除类；而代码注释 `dispatchpolicy.py:46-48` 明说 `stmt_id=000001` 是本次要修的现场） | `_l3_probe_regex.py` 全表（§2.3）；`dispatchpolicy.py:49`、`:45-48`；`BARE_ID_RE` 只排 `[\dA-Za-z_\-:/.]` | 把 `.` 从 lookbehind/lookahead 泛排除改成只排已知后缀（`.md/.json/.py/...`）；`=` 形式先按 `id_key=value` 归一/排除，或把 `conj-` 加入 `CONJECTURE_PREFIX_RE`；补参数化测试。注意 `conj:`/`：`、中文括号、全角标点、`（000007）`、`第000007号` 实测是抓到的（§2.3 绿/红表） |
| **D-6** | **低** | 是（测试缺口） | 新增回归测试只覆盖 **offline `summon`**：`task` 里的 `b-proof-`/`stmt:`/`exp:`/`t-` + `params` 的 `manuscript/proof_sha256` 等；SHA 只放在会被跳过的 `proof_sha256` 键里，等于**从未测过正则对 64 位 sha 的排除**；未测 `e-num`/`f-proof`/`r-`/`v-`/`u-`/`conj-`、`stmt_id=`、`summon_many`、`targets[].brief`、`why`/`notify`/`params` 自然语言、`problem_key`、真机 payload 重放 | `tests/test_d_gives_a_direction_not_a_conjecture_order.py:143-167`；`tests/test_d_dispatch_text_policy_is_live.py:78-86,99-118`（只 summon）；`_l3_probe_regex.py` | 把 §2.1–2.4 的真机形态做成参数化 + 重放夹具；加 summon_many 运行时/离线两条；加问题键 alias 清单 |
| **D-7** | **低** | 部分（文档/死代码） | `d_dispatch_records` docstring 仍说 `text` 是“全部字符串的拼接”（`:147-148`），现在只收自然语言；`_strings_for` **不存在**；`_strings_of` 仍被 `:277`（problem_key 归属）用，不是死代码；`dispatch_directions` 生产零调用（只有 `test_d_opens_one_f_per_direction.py` 用）；离线 row 的 `sid` 恒为 `""`（真机事件无 `sid` 键，`sessions.read_all_sessions` 不补） | `dispatchpolicy.py:99-110,147-148,277,358`；`_l3_probe_offline.py` 的 violations `sid=''`；grep 全仓调用点 | 改 docstring；若 offline 要用于“点名哪一次派活”，从会话文件名回填 `sid`；`dispatch_directions` 是否接生产由 lead 决定（目前死读口） |
| **S-1** | **中** | 是（提示词自相矛盾） | 渲染后的**模型实际 prompt** 仍把放弃理由教成四档并漏 `no_longer_needed`：M 的 prompt 同时含 `理由按四档之一说清`（`specs/m.py:574`）和 `五档之一`/`no_longer_needed`（工具面/新段）；D 的 prompt 含 `理由按四档之一` + `换号时把理由给清：四档`（`specs/d.py:389-392`；D 手册 `agent_skills.py:3709` 标题/①-④仍是四档，虽然后面追加了 no_longer_needed 条目）；F 的 prompt 仍 `理由按四档之一给`（`specs/f.py:296`），但 F 手册已经是五档；M 主 prompt `agent_prompts.py:1162-1163` 仍 `再按四档给…`；`agent_loop.py:5896` 的受控提示仍 `按四档给理由` | `_l3_probe_prompts.py`：渲染 B/D/F/M 后打印 `contains '四档之一'`/`换号时把理由给清：四档`/`五档之一`/`no_longer_needed` 与上下文（§3.2） | 同步 `specs/d.py:389-392`、`specs/f.py:296-303`、`specs/m.py:574-577`、`agent_prompts.py:1162-1163`、`agent_loop.py:5895-5896`、`agent_skills.py:3709-3715`（D 手册标题与 ①-④ 引语；正文已有第五条）。`tests/test_abandon_four_tiers_are_taught.py` 只按“档名是否出现在 prompt”（`missing_teachings`，`:66-70`）判，工具面 enum 把五档名字带进去就绿，**抓不到“四档”旧教学**；建议加“放弃段不得只列四档/必须出现 no_longer_needed 的教法句”断言 |
| **S-2** | **低-中** | 是（读数口径） | 完整的 `no_longer_needed` 放弃行在 `relabel_events` 的 `has_evidence` 读成 **False**：`has_evidence` 只看 `defect_ref/experiment_id/space/difficulty`，不看 `abandon_basis`/no_longer_needed；实测 concept/theorem 两条 `complete=True, structured=True, kind=no_longer_needed` 的 `has_evidence=False`；影响 `closing.relabeled.events[].has_evidence` 与登记回执 `supersedes[].has_evidence`（`secretary_statement_meta.py:600-607`） | `_l3_probe_abandon.py` 输出 `relabel ... [('000005','no_longer_needed',True,False)]`；`statementabandon.py:1193-1198` | `has_evidence` 增加 `abandon_kind == no_longer_needed and abandon_basis`（或把非空 `abandon_basis` 视为该档证据）；同步 `closing`/秘书读数测试 |
| **S-3** | **低** | 是（旧路/文档残留） | `check_abandon_reason` 的 docstring 仍写「换号理由的唯一判据（四档）」且表里没有 no_longer_needed 行（`:898-913`）；`_abandon_reason_gate` docstring 仍说 concept/definition “不受这道闸管”（`:114-118`，现仅 `not given` 时成立）；`apply_abandonment` **代码** `:1441` 仍无条件 `if not is_abandon_exempt(kind_now)`，故直接调它走 concept+given 仍跳过理由闸（现仅 `_abandon_reading` 在行已 abandoned 后收尾与测试调用，工具面不可利用，但与秘书写口不一致）；`closing.py:11480-11483,11494,11542` 仍四档/四键；`agent_e/void_experiment.py:99` 仍“其余四档”；`tests/test_abandon_four_tiers_are_taught.py`、`test_e_voids_experiment_through_its_own_write_path.py:273` 的标题/文档仍四档/五档（实际 5/6 档）；`docs/ROLE-GUIDE.md:129,441,585,1365` 等仍四档/五档旧枚举 | 上述行号；`_l3_probe_abandon.py` | 文档/注释一起改成五档（statement）/六档（experiment void）；`apply_abandonment` 若要保留旧直调兼容，明确注释“非生产工具面”；至少把 concept+given 也走 `check_abandon_reason`（与 secretary 对齐，需确认不影响旧测试） |
| **S-4** | **信息** | 需口径确认 | `no_longer_needed` 对**任意 kind**（theorem/lemma/concept/definition）只要 `abandon_basis` 非空就 `checked=True`，不要求语义判定/外部证据；实测 theorem + `abandon_basis="x"` 通过；`given` 是 `no_longer_needed` 时 concept/definition 也直接过。若业主只授权 concept/definition 或只授权“低价值”项，这是可被用来清 `statements_unsigned` 的口子；若就是业主 2026-12-23 的通用“不再需要”口径，则属设计 | `_l3_probe_abandon.py`（theorem `t-nln-short` ok=True；`no_longer_needed` 探针）；`statementabandon.py:993-997`；`specs/m.py:247-258`、`agent_skills.py:1105-1145`（新教法明确让 M 优先放弃低价值项）；`specs/b.py:577-584`（B 用） | 请业主确认射程：只 concept/definition，还是全 kind；若全 kind，建议至少要求 `abandon_basis` 非平凡且在 `abandon_kind` 上区分“价值判断”与“数学理由”；不拦门，但读数上单列 no_longer_needed 条数（现 `abandon_kinds` 已分档） |
| **S-5** | **低** | 是（测试缺口） | concept/definition 的新行为只测了 `no_longer_needed` 成功路径（`test_old_instance_adoption_and_no_longer_needed.py:130-148`）；未测 given 下四种旧理由对 concept/definition 的 fail-closed（我用探针确认目前都拒：math_error 缺 defect_ref、counterexample 缺 experiment_id、space 缺 space、difficulty 无判定面），未测 concept + 空 basis、未测 concept + 语义判定“不真难”、未测 `apply_abandonment` 直调与秘书写口的一致性 | `_l3_probe_abandon.py` 全输出；`tests/test_old_instance...` | 补表驱动用例：concept/definition × 5 档 × 正/负；特别锁“concept 不得仅因 given 就绕过证据要求” |
| **R-1** | **高** | 是 | **自取代**：`repair --supersede-exhaustion --ids 000008 --by 000008 --apply` 在探针副本上 `applied=true, changes=1`，把一条 active + V 签“成立”的有效穷举 proof 行 000008 写成 `status=voided, void_reason_code=superseded`，`obs.evidence_supersession.replaced_by_experiment_id="000008"`，ledger 也记了「由 exp:000008 取代」；代码只在 `experiment_is_voided` 等分支转，没有 `old_id == new_id` 守卫 | `_l3_probe_selfresult.py`（行/ledger/snapshot 读数）；`_l3_sup_ws_self`；`exhaustionrelinkrepair.py:376-452`、`cli.py:1769-1777` | 函数与 CLI 都拒 `old == new`（`refused: self_supersede`），加测试；补“新行必须不是旧行、created_at 不早于旧行（至少告警）”校验 |
| **R-2** | **中-高** | 是（保护条件读错字段） | `cited_by_document` 保护名不副实：`docs` 只拼 `body`（`Document` **没有 body 列**）、`markdown_path` **路径字符串**、`sections`；**不读** `claims[].citations`（schema 的规范 `exp:` 引用就在这里，`schema.py:2735-2742`）也**不读** markdown 文件正文。探针：在副本 documents 加论文行 `claims[0].citations=["exp:000006"]`、并在 `manuscripts/G/test-cite.md` 写 `exp:000006`，`--ids 000006 --by 000008` dry-run 仍 `待作废 1 行`（没有 `cited_by_document` 拒绝） | `_l3_probe_docsetup.py` + `_l3_probe_guards.py` baseline（`changes 1`）；`exhaustionrelinkrepair.py:367-373,414-417`；`schema.py:2725-2747`；真机 documents 只有 `markdown_path/sections/claims` 无 `body`（`_l3_probe_triangle_data.py`） | `docs` 文本纳入 `claims`（`json.dumps` 或逐 citation）并读取 `markdown_path` 指向文件（限制大小/防越界）；引用匹配同时认 `exp:`（全/半角冒号）与裸 `000006` 的边界形态；补“claims 引用/正文引用均拒”的测试 |
| **R-3** | **中** | 是（fail-open） | 归属/引用保护在“查不到”时放行：`tasks` 读失败→`tasks={}`，owner 检查跳过；owner task 行不存在→`owner_row={}`，放行；`owner_instance_code` 为空→放行；`documents` 读失败→`docs=""`，引用检查跳过。探针实测这四档全部 `changes=1` 放行；只有 owner task 行明确 `running` 才 `owner_still_active` 拒绝 | `_l3_probe_guards.py`（“owner task row absent / owner_instance_code empty / tasks unreadable / documents unreadable”四行）；`exhaustionrelinkrepair.py:363-373,407-413` | 读失败一律 `checked=False`/拒写（三态纪律，与 relink 一致）；owner 不明（空/不在 tasks）默认拒，除非显式 `--force`（审批）；`owner_instance_code` 空时回退 `owner_task` 或拒；补 fail-closed 测试 |
| **R-4** | **中** | 是（账目/输入校验） | 重复 pair 被接受且读数自相矛盾：`--ids 000008,000008 --by 000008,000008 --apply` 输出 `changes=1` 但 `supersede` 数组 2 条、`written` 1 条；若给冲突的 `--by`，后一条静默覆盖 `changes[str(old_id)]`（先到先得，`supersede` 列表却可能留两说）。CLI 只校验长度，不校验重复、不去空白后的 6 位形态；`--ids` 为 `000008, 000008` 也会进来 | `_l3_sup_ws_dup` 的 JSON 输出（`changes:1`, `supersede` 两条 `id:000008`）；`cli.py:1769-1773`；`exhaustionrelinkrepair.py:376-379,448-452` | 解析后对 `ids`/`by` 去重并拒重复（或要求唯一 old）；校验 `^\d{6}$`；`changes` 与 `supersede`/`written` 长度一致；加 CLI 单测 |
| **R-5** | **低** | 是（TOCTOU） | 计划在事务外算（`rows` 快照），`--apply` 时事务内**不重读**旧行、不重判 owner/docs/claim，直接 `tx.upsert(updated)`（`updated=dict(old)` 来自快照）；若并发期间 E 已作废/改过该行，会被覆盖。兄弟 `repair_relink_exhaustion_report` 在事务内 `live` 重读并校验 `report_sha`，失配就整笔不写（`:234-248`） | `exhaustionrelinkrepair.py:462-471` vs `:232-255` | 事务内按 `eid` 重读并重判：行仍 active 且仍是待作废状态、owner/docs/claim/新行 V 签仍满足；任一变化就整笔 abort（或该行 skip 并在 `problems` 点名） |
| **R-6** | **低** | 是（记账/整洁） | `_before_sha` 被接收后**未使用**（`_before_sha` 变量下划线表示有意）；`out` 无 `snapshot_sha256`，ledger 也无 `snapshot_sha256`——同类 `repair_relink`/`repair_downgrade` 的 ledger 都带 `snapshot_sha256`（`defectiveexhaustionrepair.py:488`）；函数内 `from .defectiveexhaustionrepair import _append_ledger, _sha256_file, _text` 与模块顶部 `:14-28` 重复；`workspace=Path(root)` 未 `expanduser().resolve()`（relink `:179` 有）；CLI docstring 没有同类退出码说明（行为与兄弟一致，已核对） | `exhaustionrelinkrepair.py:14-28,337-354,456-461,485-491`；`cli.py:1763-1788` | 写入 `out["snapshot_sha256"]` 与 ledger `snapshot_sha256`；删局部重复 import；统一 `workspace` resolve；CLI docstring 补 0/1/2 退出码 |
| **R-7** | **信息** | 设计取舍/流程 | **全仓 0 条测试**引用 `supersede_exhaustion` / `repair --supersede-exhaustion`（grep 只在 src 命中）；真机 triangle 最终没有用这条命令：`projects/triangle/data/experiments.json` 的 000004/000006 是 `voided/no_longer_needed`（experiments.json mtime 02:05:56），没有 `repair-supersede-exhaustion.jsonl`；只有 `temp/pptrework/triangle-supersede-probe` 副本在 02:02:15 用合成的新行 000008/000009 成功跑过（ledger 可读，after_sha 与实际一致）。E 的 adopt+void 路已经覆盖同一需求 | `_l3_probe_triangle_data.py`、`_l3_probe_supersede_rows.py`、`_l3_probe_ledger.py`；`triangle-supersede-probe/data/repair-supersede-exhaustion.jsonl`；grep `supersede_exhaustion` 全仓仅 `cli.py`/`exhaustionrelinkrepair.py` | 作为维护兜底**可以保留**（老实例无法 adopt/无活 E 时仍有用），但在加齐 R-1..R-5 测试与守卫前不建议在生产当常规路径用；E adopt 路是首选。至少补 6 条判据：正常 pair dry/apply、自取代拒、owner active 拒、claim mismatch 拒、documents 引用拒（claims/正文）、幂等 + 快照/ledger/回读 |
| **R-8** | **低** | 观察（未必缺陷） | `rowscope._claim_responsible` 只认 `holder.instance_code == code`，对只有 `task_id` 的老 claim 不认（`claim_for_write/_claim_relation` 有 legacy 解析分支）；直接 import 私有 `_MID._read_claims`；每行读一次 claims 文件；未校验 holder 角色/族（`adopt_claim` 已校验）；`store` 传 `Path` 时 `_claim_responsible` 返回 False（生产调用点都传 Store，已核对） | `rowscope.py:335-365`；`manuscriptids.py:257-276,302-344`；`manuscriptresponsibility.py:328-390,421-479`；调用点 grep（`table_tools._rows/table_get/table_update/table_delete`、`run_experiment`、`void_experiment`、`verify_tools.list_experiments` 均已传 `store=`） | 若要兼容老 claim，复用 `_claim_relation`/`claim_for_write` 的兼容判定；缓存 claims 读取；加 E 用老 claim（只有 task_id）的用例（若产品需支持） |
| **B-1** | **低** | 是（文案残留） | 新 M 技能正文 `agent_skills.py:1108` 标题仍「不看『前 20 项』」，但默认已是 200（`conductor.board`、`board_view`、`specs/m.py:247`、技能下文 `:1110` 都是 200）；纯文案 | `agent_skills.py:1108-1115`；`conductor.py:9446`；`tools/conductor_tools.py:2053,2065` | 标题改成「前 200 项」/「默认只列前 200 项」 |
| **B-2** | **低** | 是（旧文档残留） | `docs/ROLE-GUIDE.md:585` 仍写实验撤销“理由码五档”并逐条只列 5 个（缺 no_longer_needed）；`:441,:711,:1365` 等仍按四档教放弃并指旧标题；`agent_e/void_experiment.py:99` 「其余四档」；`tests/test_e_voids...:273` docstring「五档」（expected 已是 6）；`tests/test_abandon_four_tiers...` 文件名/注释/函数名仍 four/four；`docs/PROMPT-HISTORY.md` 是历史账，不应改 | grep 输出 §4；`schema.py:1541-1560` | 同步文档（若 ROLE-GUIDE 是自动生成的，重新生成）；测试名/docstring 改名可留到收尾提交，但别再写“五档”对应 6 值 |

### 需要用户审批的条目
- **D-1**：裸 6 位号到底还算不算点名？若继续“裸号即判”，三张表同号段必然继续误伤；建议改“需猜想语境”，但这是判据射程变更。
- **D-3**：`problem_key` 是否允许由 D 下发、且是否视为点名（历史 `table_tools.py:882` 说明它曾就是 conjecture_id）。
- **S-4**：`no_longer_needed` 是否仅限 concept/definition 或仅限“低价值”项；当前全 kind 无证据放行。
- **R-7**：是否保留 `--supersede-exhaustion` 作为常规维护路（E adopt 路已够用）；保留则需按 R-1..R-5 加固。
- **R-3** 若改成默认拒（unknown owner / tasks 读失败），可能影响老工作区批量维护，需确认是否加显式 `--force`。

## 2. dispatchpolicy 详细证据

### 2.1 真机 4 次误拒：当前树重放仍有 2 次会拒

真机 `triangle-close.jsonl` 中含 `dispatch_names_a_conjecture_id` 的行（历史旧正则读数）：

| 行 | 时刻 | shape/role | 旧命中数 | **按当前树重放** |
|---|---|---|---|---|
| 370 | 2026-12-22 23:47:02 | summon_many / F×2 | 7 个号（000001–000007） | **1 个：000001**（`（experiments 表 000001，…` in target[0].task）→ 仍拒 |
| 378 | 2026-12-22 23:47:20 | summon_many / F×2 | 4 个号 | 0 → 绿（`b-proof-000001`/`stmt:`/`exp:` 已挡） |
| 2912 | 2026-12-23 01:20:49 | summon / E | 5 个号 | **3 个：000004/000005/000006**（`现行 sha —— 000004 = …`、`第 92 行 000004 = …`、`['1253','000005']`）→ 仍拒 |
| 3133 | 2026-12-23 01:28:01 | summon / E | 2 个号 | 0 → 绿 |

复算命令：`python D:\Incubator\temp\pptrework\_l3_probe_replay.py`（逐条构造 `_dispatch_policy_reading` 同形 events 调 `DP.dispatch_text_problems`；`_l3_probe_sessions2.py` 为旧/新正则逐号对照）。另见 §2.4 的全量扫描：当前 conjectures 000000–000014 下，31 个 summon 有 2 条、11 个 summon_many 的 targets 有 10 个 target 项（9 次派活）会被判违规。

根因不是“前缀漏了一个”，而是：`conjectures` / `statements` / `experiments` 的主键都形如 `000001`；D 在正常派活里必然要写 statement id、experiment id、题号；只要这些号出现在 `task/brief/why` 的自然语言里，`BARE_ID_RE` 就会与 `conjectures` 台账撞号。旧注释里的 `b-proof-`/`stmt:`/`exp:` 只是最显眼的一层。**只改正则无法同时做到“抓所有裸号点名”和“不误伤所有裸号引证”。**

补充现场（`_l3_probe_paths2.py`）：
- `23:47:02 target[0].task` → `供你参考：exp:000001 行存在（experiments 表 000001，method=numeric…`
- `01:20:49 payload.task` → `已知事实（现读）：现行 sha —— 000004 = 47e36acb…`、`第 92 行 000004 = ebf06e33…`、`V 的 defect_step=3 说报告里的数字 ['1253','000005'] 在 code/exp/exp-000001.py 里找不到对应循环`
- `19:35:10 target[1].brief` → `F：修复 b-proof-000001（000001#p1）V 判有毛病处并重送 V`；`task` → `（命题 000001#p1）`；`params.obligation_key = fix-awake@000001@26d3a2…`
- `19:35:34 target[1].params.repair_items.[0].statement = "000001#p1"`

### 2.2 `_NON_NAMING_KEYS` 漏键（真机 payload 实际出现）

`_l3_probe_keysurvey.py` / `_l3_probe_paths2.py` 扫描 triangle 全部 D `summon`+`summon_many` 载荷（用当前 conjectures 000000–000014 作 id 集）；以下 key 的叶子值带**裸 6 位**且不在 `_NON_NAMING_KEYS`：
- `targets[].params.question_id` = `"000000"`（18:49:00，3 个 target）
- `targets[].params.research_question_id` = `"000002"`（19:20:18，2 个 target）
- `targets[].params.experiments` = `["000004","000006"]`（20:24:55、21:11:55；另 01:20:49 顶层 `params.experiments`）——键名 `experiments` 不在 skip 集
- `targets[].params.experiment_ids` = `["000004","000006"]`（22:16:25）
- `targets[].params.repair_items[].statement` = `"000001#p1"`（19:35:34）
- `targets[].params.obligation_key` = `"fix-awake@000001@…"`（19:35:10）
- 另有 `params.stmt_ids`、`params.experiment_ids`、`classify_unsigned_statements` 等（`_l3_probe_keysurvey.py`；部分派给非 E/F 角色，未进本次 runtime 命中统计）

`conj_id` / `conjecture_id` **不应**加入 skip（D 用结构化字段点名猜想正是要抓的）；`stmt` / `target_stmt` / `ref` / `dep_stmt` / `cited_definition` / `verification_pointer` / `experiment_row` 这些“非猜想 id”键建议加入（即便值经常带 `stmt:`/`exp:` 前缀，带裸值时当前会误中）。`path` 已在集合里（lead 提示的 alias 中它没漏）。`refs`/`verification`/`to`/`from` 等被跳的自然语言风险：真机 `notify.refs` 都是 `stmt:`/`exp:`/`t-`，未见自然语言；`refs` 若写 `conj:000007` 会被跳（但 summon_many 的 notify 本就不进运行时判据，见 D-4）。

### 2.3 正则边界实测（`_l3_probe_regex.py`，ids={000007}）

**抓到（红）**：`conj:000007`、`conj：000007`、`conj: 000007`、`conj： 000007`、`conj 000007`（裸号）、`（000007）`、`第000007号`、`000007。`、`000007、`、`000007,`、`"000007"`、`#000007`、`[000007]`、`000007:`、`000007;`、`000007)`、`000007）`、`000007…`、`000007——`、`000007 的否定`。
**漏（绿，但像点名）**：`000007.`（ASCII 句末）、`No.000007`、`编号.000007`、`conj-000007`、`000007-000008`、`000007/000008`、`000007.md`、`000007abc`（后接字母——合理不算）。
**误（红，但明显不是猜想号）**：`stmt_id=000007`、`stmt=000007`、`target_stmt=000007`、`ref=000007`、`path=000007`、`experiment_id=000007`、`exp=000007`、`task_id=000007`、`problem_key=000007`、`conj_id=000007`、`conjecture_id=000007`（`=` 不在 lookbehind；`stmt_id:000007` 则因 `:` 被排而绿）。
**已挡（绿，符合预期）**：`b-proof-000007.md`、`e-num-000007.md`、`f-proof-000007.md`、`f-proof-000007`、`r-/v-/u-/t-000007`、含 64 位 sha（`26d3a2…` 与全 0 的 64 位串）、`exp:000007`、`stmt:000007`。

说明：`_NON_NAMING_KEYS` 的注释（`:47-48`）把 `stmt_id=000001` 列为本次现场，但 `=` 不在排除类，实测仍红；`stmt:000001`（冒号）已绿。这是代码与注释/rca 的直接不一致。

### 2.4 离线与运行时读法不一致（summon_many）

`_l3_probe_offline.py`（`sessions.read_all_sessions(root)`，triangle 三个会话）：
- D 的 `agent_step` 形状计数：`tool 376 / summon_many 11 / summon 31 / note 11 / ...`
- `_dispatch_rows(events)` 只保留 31 条（全部是 `summon`）；`d_dispatch_records` → `dispatches=31`
- `dispatch_text_problems(root)`（offline）违规仅来自 summon 的 idx 24（01:20:49）与 idx 29（22:16:25）
- 11 条 `summon_many` 一条没进 offline 读数（`_dispatch_rows` 条件 `shape != "summon" and not ("role" in payload and "task" in payload)`，而 `summon_many` 的 payload 是 `{notify,targets,why}`，无顶层 role/task）。

运行时 `_dispatch_policy_reading`（`agent_loop.py:17748-17757`）对 `summon_many` 只取 `payload["targets"]`，所以：
- `targets[].task` / `targets[].brief` / `targets[].params` 的自然语言能抓（`_l3_probe_runtime.py`：`brief="请攻 conj:000007"` → 红，`params.problem` → 红）
- `notify.body` / 顶层 `why` 里的 `conj:000007` → **绿**（`violations=[]`）；同一段放进 `summon` 的 `why` 则会被 offline 读取到（`summon` 运行时仍走整份 payload，所以也能抓）。
- 离线再用 `dispatch_text_problems(root)` 也抓不到：整个 summon_many 事件都被 `_dispatch_rows` 丢掉。

### 2.5 `problem_key` 绕行（`_l3_probe_bypass.py` A 段）

构型：`conjectures` 里有 000001/000002/000007；D 一条 `summon`（F）：`task="沿计数增长阶方向找可判定命题，先算小情形。"`，`params={"problem_key":"000007","problem":task,"subgoals":[...]}`；F 的 plan：`problem=task, problem_key="000007"`。结果：
`checked=True dispatches=1 violations=[] self_authored=0 named=[]`
即 D 只用 `problem_key` 点名 000007，运行时/离线都不红；plan 归属通过 `_strings_of(payload)` 认到了（因为 `_strings_of` 不跳键），但 `match(plan.problem)` 只扫 `problem` 文本（无号），故 plan 也不红。
反证：`_strings_of`（旧函数）仍被 `:277` 用，且正因为它不跳键才能做 problem_key 归属；这与 `_naming_strings` 的 skip 集不一致，是 double-edged。

### 2.6 真机 payload 重放全量（参考）

`_l3_probe_replay_all.py` 用当前 conjectures 重放，9 次派活 / 12 个 target 项命中当前规则（包含 23:47:02 与 01:20:49 两次真机拒绝；其余 7 次为历史成功事件，当时 conjectures 可能尚未包含同号，但形态在当前仍会误伤）：`question_id`/`research_question_id` 的裸值、`experiments`/`experiment_ids` 数组、`brief` 的 `（000001#p1）`、`obligation_key`、`repair_items[].statement`、`task` 的 `000001#p1` / `000004 =` / `['1253','000005']` 等。**不要**把该 12 条当成“当前 12 次会失败”的承诺——它是“同一形态重放会命中”的上界；确定会复现的是 4 次真机拒绝里的 2 次。

## 3. statementabandon / secretary_statement_meta 详细证据

### 3.1 `given` 仍走闸：行为探针（`_l3_probe_abandon.py`）

对 `concept` / `definition` / `theorem` 行通过 `table.update`（B 角色、真实 ToolRegistry）逐档试：
- `concept + no_longer_needed + 空 basis` → `ok=False`，`abandon_reason_missing`（`abandon_basis` 空拒）。
- `concept + math_error`（无 defect_ref）→ `abandon_defect_ref_required`，status 仍 active，未落盘。
- `concept + counterexample`（无 experiment_id）→ `abandon_counterexample_required`。
- `concept + space_too_large`（无 space）→ `abandon_space_required`。
- `concept + difficulty`（无判定面）→ `abandon_difficulty_not_judged`（fail-closed）。
- `concept + no_longer_needed + basis` → ok；`parsed` `structured=True, complete=True`，`abandon_kind=no_longer_needed`（同时 `test_old_instance...::test_b_concept_abandon...` 通过）。
- `definition + no_longer_needed` → ok。
- `theorem + no_longer_needed + basis="x"` → **ok**，`complete=True`（S-4 的口径问题）。
结论：**没发现 concept 走 given 后被四档旧理由误放行**；`is_abandon_exempt(kind_now) and not given` 的语义对生产 `table.update` 路径成立。`given` = `abandon_given`（patch 里出现的 `STATEMENT_ABANDON_PATCH_KEYS`）；只给 `quote_reason` 自由文本时 `given` 为空，concept 仍走旧豁免（有意保留 legacy）。

旧语义/其它调用方：
- `is_abandon_exempt` 只被 `secretary_statement_meta._kind_on_disk`、`_abandon_reason_gate`、`statementabandon.apply_abandonment`、`statementrefute`（hard_to_prove 拒概念）使用。`statementrefute` 的用法未受影响（仍按 kind 拒）。
- `apply_abandonment`（`:1441`）仍是 `if not is_abandon_exempt(kind_now):`，未同步 `and not given`；但当前生产里只有 `table_tools._abandon_reading`（行已是 abandoned，用 marker 重放）和测试调用。见 S-3。
- `closing.statements_abandoned.abandon_kinds` 由 `ABANDON_KINDS` 派生成 5 键；`test_e_side_abandon_reasons.py` 已更新 expected；`test_abandon_four_tiers_are_taught.py` 改为 `len==5`；`table.update` enum 与 `ABANDON_PARAM_KEYS` 由常量派生；`_ABANDON_TOKEN` 测试不枚举档数，只查标识符存在。**功能面没有漏键**；漏的是文案/教学（S-1/S-3）。

### 3.2 渲染后的 prompt（`_l3_probe_prompts.py`）

用真实 `build_registry` + `system_prompt(role)` 渲染（空工作区，strict）：

| 角色 | `四档之一` | `换号时把理由给清：四档` | `五档之一` | `no_longer_needed` |
|---|---|---|---|---|
| B | 否 | 否 | 否(以“五档”文字出现) | 是 |
| D | **是** | **是** | 否 | 是（手册新增条目/工具面） |
| F | **是**（`理由按四档之一给`） | 否 | 是（F 手册） | 是 |
| M | **是**（`理由按四档之一`；另 `再按四档给…`） | 否 | 是（`五档之一`） | 是 |

上下文：
- D：`**明确放弃**：派 B … 理由按四档之一说清（abandon_kind ＋ abandon_basis）—— math_error…space_too_large…；逐档填法见手册「换号时把理由给清：四档」`；渲染出的 D 手册 `### 换号时把理由给清：四档（业主 2026-11-07）` + `业主口径：…①…②…③…④…`，但后面追加了 no_longer_needed 条目。
- F：`（B 走 table.update：status=abandoned，理由按四档之一给 —— math_error…`；F 手册已是 `五档`。
- M：policy `理由按四档之一说清…`；工具面/新段有 `五档之一`；主 prompt `agent_prompts.py:1162-1163` `再按四档给 defect_ref / difficulty + salvaged / experiment_id / space`。
- `agent_loop.py:5895-5896`（b-proof 无签的 problem 文本）`…quote_reason=abandoned@… 按四档给理由`。

`tests/test_abandon_four_tiers_are_taught.py` 的 `missing_teachings` 只检查 `SA.ABANDON_KINDS` 每个档名是否 `in` prompt；`no_longer_needed` 因工具面 `abandon_kind.enum` 出现在 prompt 中而通过——**不能证明教法正文一致**。`_l3_probe_prompts.py` 的输出可直接作为回归夹具。

### 3.3 旧「四档」残留清单（实证）
- 源码/prompt：`specs/d.py:389,392`；`specs/f.py:296`；`specs/m.py:574`；`agent_prompts.py:1162-1163`；`agent_loop.py:5895-5896`；`agent_skills.py:3709-3715`（D 手册标题/引语；正文已有第五条）；`agent_skills.py:1108`（board 前 20）。
- 注释/docstring：`statementabandon.py:898,904-910`（四档表缺 fifth）；`secretary_statement_meta.py:114-126`（concept 豁免旧话；现在 `not given` 才豁免）；`statementabandon.py:1357-1362`（apply 旧话）；`closing.py:11480-11483,11494,11542`；`agent_e/void_experiment.py:99`；`agent_f/abandon_plan.py:84` 是 plan 级三档，**不是**命题五档，不要改。
- 测试：`tests/test_abandon_four_tiers_are_taught.py`（文件名、模块 docstring `:2,27`、函数名 `test_a_every_teaching_role_names_all_four_tiers...`、`:91` docstring「四档」）；`tests/test_e_side_abandon_reasons.py` 里 expected 已含 no_longer_needed；`tests/test_e_voids_experiment_through_its_own_write_path.py:271-275`（docstring「五档」但 expected 六项）。
- docs：`docs/ROLE-GUIDE.md:129,275,441,548,664,711,812,957,1365`（四档放弃/“换号…四档”指针）；`:585`（实验撤销“理由码五档”，缺 no_longer_needed）；`docs/PROMPT-HISTORY.md` 是历史记录，不改。
- `statementabandon` 的 `ABANDON_KINDS` 已 5 档、`VOID_REASON_CODES` 已 6 档；无源码硬编码 4/5 元组（已 grep `math_error`/`code_changed`；`test_e_voids` expected 是唯一手写 6 元组并已更新）。

### 3.4 `has_evidence` 读数（S-2）
`statementabandon.relabel_events`（`:1193-1198`）：
`has_evidence = bool(defect_ref or experiment_id or space or difficulty)`。
对 `no_longer_needed`（只有 `abandon_basis` 必填，且 `abandon_basis` 是所有档共有）→ 恒 False。探针：
```
relabel t-nln-short [('000005', 'no_longer_needed', True, False)]
relabel d-nln       [('000006', 'no_longer_needed', True, False)]
```
`secretary_statement_meta.py:600-607` 把 `has_evidence` 原样放进 `supersedes[]`；`closing.py:11564-11566` 放进 `relabeled.events[]`。建议至少对 `no_longer_needed` 视为 `bool(abandon_basis)`（其“证据”就是理由正文），并把该档单列说明。

## 4. repair --supersede-exhaustion 详细证据

函数：`agentflow/src/agentflow/exhaustionrelinkrepair.py:337-492`；CLI：`cli.py:1763-1788`、参数 `:7286-7298`/`--ids` 帮助 `:7304-7305`、族选择 `:1233,1253,1282-1296,1324-1325`。

### 4.1 保护条件与实测矩阵（`_l3_probe_guards.py`，在 `_l3_sup_ws_docs` 副本上；old=000006, by=000008）

| 场景 | 结果 |
|---|---|
| 基线（owner t-000311 done；文件 claims 与 md 都引用 exp:000006） | `changes=1, refused=[]` —— 引用保护没拦住（R-2） |
| owner task 行 `status=running` | `changes=0, refused=[owner_still_active]`（这个保护**有效**） |
| owner task 行不存在 | `changes=1` 放行（R-3） |
| `owner_instance_code=""` | `changes=1` 放行（R-3） |
| `tasks` 读抛异常（模拟读失败） | `changes=1` 放行（R-3） |
| `documents` 读抛异常 | `changes=1` 放行（R-3） |
| old `result="inconclusive"` | `schema_refused`（因 `exhaustive_search` + proof 的 schema 约束；所以 docstring 写 `result=supports` 不是实际缺口——测试后**排除**） |
| old 已 `superseded`（000004→000009, 000006→000008） | `already=2, changes=0, exit=0`（幂等 OK） |
| 正常 pair 在探针副本（02:02:15） | 000004→000009、000006→000008 成功；ledger after_sha 2:02:15 与当时文件一致（该副本随后被我复制到 `_l3_sup_ws`；ledger 在 `triangle-supersede-probe/data/repair-supersede-exhaustion.jsonl`） |
| 自取代 000008→000008 `--apply` | **`applied=true, changes=1`**，行 000008 → voided/superseded，`obs.evidence_supersession.replaced_by_experiment_id="000008"`，ledger 记由 000008 取代（R-1） |
| 重复 pair 000008,000008→000008,000008 `--apply` | `changes=1`，`supersede` 2 条，`written=1`，ledger `superseded` 2 条（R-4） |

自取代后的行/ledger（`_l3_probe_selfresult.py`）：
```
experiment_id = 000008
status = voided
voided_by = repair:supersede-exhaustion
void_reason_code = superseded
voided_code_to = 0a7566b3…（与它自己的 code_hash 相同）
obs.evidence_supersession = {'replaced_by_experiment_id': '000008', ...}
ledger: {"superseded": [{"by":"000008","id":"000008","void_reason_code":"superseded",...}]}
```
`_l3_probe_ledger.py`：当前 `experiments.json` sha 与 ledger `after_sha256` 一致（`3cb12660…`）；ledger 无 `snapshot_sha256`；快照文件确实存在且是写前状态（000008 active）。

### 4.2 documents 引用保护（R-2）
源码（`:367-373`）：
```python
docs = "\n".join(str((d or {}).get("body") or "") + "\n"
                 + str((d or {}).get("markdown_path") or "")
                 + "\n" + json.dumps((d or {}).get("sections") or [], ensure_ascii=False)
                 for d in store.rows("documents"))
```
- `Document` dataclass 字段（`schema.py:2725-2747`）：没有 `body`；`sections` 是 `[{"heading","body"}]`；`claims` 是 `[{...,"citations":[...]}]`，docstring 明确 citations 形如 `"exp:0002"`（`:2735-2742`）。所以 `body` 永远空；`markdown_path` 只是路径文本；**claims 完全不进 docs**，markdown 文件正文也不读。
- 探针 `_l3_probe_docsetup.py` 在 `_l3_sup_ws_docs` 加：`documents` 行 `000099` `claims[0].citations=["exp:000006"]`，并写 `manuscripts/G/test-cite.md` 内容 `We rely on exp:000006 ...`；`docs` 表达式里只有 sections（无 exp），然后 dry-run `--ids 000006 --by 000008` 输出 `待作废 1 行`，没有 `cited_by_document`。
- 真机 `triangle` 的 docs：`sections` 有文字、`claims` 目前无 `exp:` 引用；research doc 的 markdown 里出现裸 `000004` 但无 `exp:000004`——即当前保护靠的是 `sections`，不是 claims/文件。若论文将来在 claims 里引 `exp:旧号`，这道保护会漏。
- 另有匹配形态：只查 `f"exp:{old_id}"` 全字面；`exp：`（全角）、`exp: 000004`、裸 `000004` 均不认；建议统一 normalize + 词边界。

### 4.3 其它实现细节
- `tasks` 读异常 `except Exception: tasks = {}`（`:363-366`）；`docs` 读异常 `except Exception: docs = ""`（`:367-373`）；都是把“没查成”折成“没这回事”的放行（R-3），与 repo 三态纪律不符。
- owner 检查（`:407-413`）只查 `tasks[owner_instance_code].status in (running,pending,queued,waiting,blocked,in_progress,assigned)`；`owner_instance_code` 是名册出生号，若同一实例跨 summon 复用（出生 task done、当前 task running），只查出生 task 行会读成“已终态”；这是保护面未覆盖实例复用，建议按实例身份/live claim 判断（与 adopt 的 `_holder_state` 同口径）。`owner_task` 不参与，故 legacy 行（只有 owner_task）也会跳过；R-3 里已含。
- 事务（`:462-471`）无 `tx.rows` 重读、无 owner/docs/claim 复核（R-5）。
- `out["supersede"]` 与 `changes` 在重复 pair 下不一致（R-4）；`already`/`retired` 列表可重复 id；`--by` 没要求新的不同/更晚（R-1）。
- `_before_sha` 未用/ledger 缺 `snapshot_sha256`、局部重复 import（R-6）。
- `json` import **有用**（`:370` 的 `json.dumps(sections)`）；不是未用 import。`_SUPERSEDE_COMMAND` 用在 trail/ledger；`S.VOID_REASON_CODE_SUPERSEDED` 用于写码；`voided_by_instance_code`/`voided_by_task` 写空（schema 允许；维护命令无实例身份；与 E 的 void 留痕不同，但可接受）。
- CLI 互斥：`chosen` 多族拒绝（`:1261-1266`）；`--ids` 仅 voidexp/supersede（`:1282-1286`）；`--by` 仅 supersede（`:1293-1296`）；`--supersede-exhaustion` 必须同时给 ids+by（`:1287-1292`）；`--by` 与 voidexp 同给会被 `--by` 检查拒；`--ids` 与 voidexp 既有行为未被破坏（`:1282-1286` 只在 voidexp/supersede 放行）。退出码与兄弟一致（0=无待改，1=dry-run 有待改或回读问题，2=没查成）；`cmd_repair_supersede_exhaustion` docstring 未写退出码（R-6）。`--dry-run` 缺省不写盘（`:454-455`）；`--apply` 与 `--dry-run` 互斥（`:1267-1271`）。**既有 `--ids`/`--void-experiments`/`--apply` 未见回归**；重复/自取代是新增面（R-1/R-4）。
- 没有测试：全仓 `supersede_exhaustion|supersede-exhaustion|repair-supersede` 只命中 `cli.py` 与 `exhaustionrelinkrepair.py`；测试目录 0 命中。R-7。

### 4.4 与 E adopt 路的关系（必要性）
- 真实 triangle：旧行 000004/000006 已经由 E 侧通过 `manuscripts.adopt_claim` + `verify.void_experiment(reason_code="no_longer_needed")` 作废（`projects/triangle/data/experiments.json` 现读：status=voided, void_reason_code=no_longer_needed, owner t-000180/t-000311 done；mtime 02:05:56）。真实 `data/` 没有 `repair-supersede-exhaustion.jsonl`、没有 `repairs/supersede-exhaustion`。
- 只有在“原行主已不在、E 侧无法 adopt/没有活 E、且已有新签行”时，才需要维护命令；作为兜底设计**合理**，但它当前是新增的第二条写路，没测试、守卫弱于 E 路（self/重复/fail-open/引用读错字段）。建议：默认优先走 E adopt 路；保留命令则先补 §4.1 的测试与 R-1..R-5 修复；否则可不启用/回退。

## 5. 其他核查（全仓 grep / 责任面 / board 默认）

### 5.1 rowscope 责任面（`_claim_responsible`）
- `rowscope.py:335-365` 新 helper；`visible`（`:383`）与 `write_refusal`（`:497-499`）先于其它判据调用；只对 `table=="experiments" && role=="E"` 且行有 `manuscript`、claim 文件里同一 `instance_code` 且未 `released_at` 生效。
- 生产调用点已逐个核对传 `store=`：`table_tools._rows`（**02:12 修复后** `:154-158`）、`table_get`（`:2915-2918`）、`table_update`（`:3487-3491`）、`table_delete`（`:3625-3629`）、`run_experiment._rows`（`:292-297`）/`_existing_experiment_rows`（`:139`，`:785` 调用传 `store=self.store`）、`void_experiment`（`:195-198`）、`verify_tools.list_experiments`（`:678-680`）。其它 `voidexperimentsrepair.py:228` 是维护命令自己的判据（不传 store 合理）；无新的漏传。
- 新测试 `test_old_instance_adoption_and_no_longer_needed.py` 三条（E adopt→void/未 adopt 拒；B concept no_longer_needed；B/F adopt + F orphan plan）**当前通过**（我 02:18 跑 35 个相关测试全绿）。
- 观察（R-8）：`_claim_responsible` 只认 `instance_code`，不认 legacy `task_id` claim；`Path` 作 store 时返回 False（生产传 Store）；每行读一次 claims JSON；`_read_claims` 是私有跨模块调用。均非当前确认缺陷，记录供后续。
- `verify_tools.py:678-680` 缩进是 11 空格（合法但风格异常），且该文件 mtime 01:52；功能测试通过；纯格式问题。

### 5.2 E void 理由 `no_longer_needed`（六档）
- `schema.py:1541-1560`：新增 `VOID_REASON_CODE_NO_LONGER_NEEDED` 与 `VOID_REASON_CODES`（位置在 `superseded` 后、`run_failed` 前）；`Experiment.validate` 词表/`code_changed` 拒信已加；`agent_e/void_experiment.py:57-58` 关键词、`:225-227` 拒信列全；`verify_tools.py:1446-1453` 工具 enum/description 由 `VOID_REASON_CODES` 派生；`table_tools.py:1070` schema 映射由常量派生；`specs/e.py:181-195` 教法六档 + adopt；`test_e_voids...:274-276` expected 六项；`test_e_voids...:271` docstring 仍“五档”、`void_experiment.py:99` 仍“其余四档”（B-2）。**无源码 5 元组硬编码漏面**（grep 证实）；`docs/ROLE-GUIDE.md:585` 是旧文档。
- `infer_reason_code`：关键词表把 `no_longer_needed` 放在 `run_failed` 之前；若 `why` 同时出现“不再需要”和“失败”，会先判 no_longer_needed（低风险，未在真机遇到；若需要可调整优先级/要求显式 reason_code）。

### 5.3 board 默认值
- `conductor.board_view(limit=200)`（`conductor.py:9446`）、`conductor_board(limit=200)`（`conductor_tools.py:2065`）、tool face 默认说明 `:2053`、`specs/m.py:247-251`、新技能正文 `agent_skills.py:1110` 都是 200；`agent_skills.py:1108` 标题仍“前 20 项”（B-1）；测试里显式传 limit 的不受影响；`test_tasks_pending_excludes_acked_notices` 等使用默认值的断言只看 `board_open_count`，未发现因 200 变红（本次未跑全量，由 B2 覆盖）。`limit: int = 20` 的其它命中（`secretary_inbox`/`roster_read`/`shelf_search`/`providers` 等）是不同接口，**不应**一起改。

### 5.4 `_NON_NAMING_KEYS` / 新 `no_longer_needed` 的漏面复核
- `table.schema`：`table.update` 的 `abandon_kind.enum` 由 `ABANDON_KINDS`；`experiments.void_reason_code.enum` 由 `VOID_REASON_CODES`；测试 `test_abandon_four_tiers...:175` 与 `test_e_voids...:292` 已锁“声明=真身”。`table.update` 参数 `ABANDON_PARAM_KEYS` 未变（no_longer_needed 无需新字段）。
- `closing`: `abandon_kinds`/`relabeled.kinds` 由 `ABANDON_KINDS` 派生 5 键；`test_e_side_abandon_reasons` 已更新；`closing.py` docstring 仍四档（S-3）。
- `webui/readers.py`：只列 `void_reason_code` 为 string 字段（`:11673`），未硬编码枚举；`abandon_kind` 未在 readers 白名单（读原始 payload 者有其它路径）；无漏面证据。
- `export`/`CLI`：`voidexperimentsrepair.py:209` 用 `S.VOID_REASON_CODES`；无 5 元组；`repair --void-experiments` 未硬编码 `no_longer_needed`（它从会话原话取码；若原话码是 no_longer_needed 现在会被接受）。
- prompt/skill/tests：见 S-1/S-3/B-2。
- `README` 根 / `README-PRODUCT.md`：未发现放弃档枚举；`docs/ROLE-GUIDE.md` 见 B-2。

## 6. 排除项（查过，不是缺陷）

1. **`apply_abandonment` 旧 concept 豁免**：`:1441` 仍无条件跳过；但生产工具面不走它（`table.update` → `Secretary.amend_statement_meta` 走 `_abandon_reason_gate`）。仅当有人直接调用它且给 concept 结构化理由时行为与秘书不同——低风险/文档不一致（S-3），不是可被模型利用的旁路。
2. **`result=supports` 未检查**：实测把 old 行改成 `result=inconclusive` 会被 schema 拒（`exhaustive_search` + `evidence_kind=proof` 只允许 supports），所以 docstring 与实现的差异不是可绕过缺陷；建议只修 docstring。
3. **`same_claim` 的 claim 文本 fallback**：`claim_key`/`claim` 在 schema 里都必填（`schema.py:2240-2243`），空串相等不会发生；不同 key 但同 claim 文本是否会误判“同一 claim”属于设计口径（docstring 明说 `claim_key 或 claim 相同`），本次未列为缺陷；如要更严，可要求 key 相等（需确认）。
4. **`conj_id`/`conjecture_id` 未进 `_NON_NAMING_KEYS`**：这是**正确**的（结构化字段点名猜想也应红）；不要把这两个键加进 skip。
5. **`_strings_of`**：仍被 `dispatchpolicy.py:277` 用于 problem_key 归属，不是死代码；`_strings_for` 在仓库不存在（lead 记忆里的名字）；`dispatch_directions` 仅测试调用（D-7）。
6. **`problem_key` 归属读法**：用 `_strings_of`（不 skip）把 plan 归到 D 的派活是既有正确行为；与 `_naming_strings` 的不一致正是 D-3 的绕行根因。
7. **`filelock`/schema 修改不在本 lane**：未改任何 tracked 文件；本 lane 只读。`agentflow/AGENTS.md` 禁改区未触碰。
8. **`docs/PROMPT-HISTORY.md` 旧四档记录**：历史账，保留；不改。
9. **`conductor.board` 默认 200 本身**：无测试/调用方因默认值变化被破坏的证据（有明确 limit 的调用照旧；默认调用只看 total）；B2 全量会覆盖。仅技能标题旧“前 20”。
10. **`_claim_responsible` 的 `store` 类型/legacy claim/每行读文件**：生产调用点已核对全传 Store；legacy claim 兼容不是本次真机路径；无当前确认缺陷（R-8 观察）。
11. **`summon_many` 运行时不含 `notify.body`/`why` 是否算缺陷**：取决于“派活文本”定义——它们是给 M 的通知/理由，不是交给 F 的 `target`；但 `summon` 形状的 `why` 又确实进判据，且 lead 指令把 `notify.body`/`why` 列入期望形态；因此按“不一致/盲区”列 D-4（中），建议由 lead 确认射程后统一。
12. **E void 的 `no_longer_needed` 关键词优先级**：仅潜在歧义，未在真机出现；不单列。

## 7. 已修/过程事项

- **table_tools._rows 回归（已由 audit-ownership 修）**：01:57:05 的改动把 `if _RS.owned(table):` 块缩进到 `if table == "tasks": ... return _visible_tasks(...)` 之后；`table.list/search/count/get` 对 `experiments`/`documents` 不再按实例收窄。02:10 我单跑 `tests/test_k11_row_ownership.py::test_b_e2_cannot_see_e1_experiment_row` → `1 failed`（E-2 `total=1` 看到 E-1 行）；02:12:23 后重跑整文件 `7 passed`；当前 `table_tools.py:154-159` 已恢复（`who = _RS.caller(ctx.store)` / `store=ctx.store`）。**不计当前缺陷**；B2 暂停重跑是必要的。
- 相关测试复跑（当前树，02:18）：`test_d_gives...`、`test_old_instance_adoption_and_no_longer_needed`、`test_abandon_four_tiers_are_taught`、`test_e_side_abandon_reasons`、`test_d_dispatch_text_policy_is_live` → **35 passed**（不是全量）。
- 新测试文件 `agentflow/tests/test_old_instance_adoption_and_no_longer_needed.py` 被 `.gitignore:352`（`/agentflow/tests/`，业主 2026-11-21 裁定 tests 不随仓库交付）忽略；`git status` 里不显示，`b2_run17.log` 按文件系统计入了它。若要随本次提交带判据，需和既有新测试一样 `git add -f`（流程提醒，不是产品缺陷）。
- 当前树 tracked 修改 25 个文件；本 lane 未改 tracked。

## 8. 复算材料（均在 `D:\Incubator\temp\pptrework\`）

| 探针 | 用途 |
|---|---|
| `_l3_probe_sessions2.py` | 真机 4 次拒绝的旧/新正则逐号命中与上下文 |
| `_l3_probe_replay.py` | 用当前 `dispatch_text_problems` 重放 4 次拒绝（按运行时 items 构造 events） |
| `_l3_probe_replay_all.py` | 全量 D summon/summon_many 重放（当前规则命中 12 个 target 项 / 9 次派活） |
| `_l3_probe_offline.py` | offline `_dispatch_rows` 丢 11 条 summon_many；`d_dispatch_records`=31 |
| `_l3_probe_paths2.py` | 逐 leaf path 精确匹配上下文（question_id/research_question_id/experiments/…） |
| `_l3_probe_keysurvey.py` | D 载荷里带 6 位 token 的 key 频次 |
| `_l3_probe_regex.py` | BARE/前缀边界全表 + `_naming_strings` 按 key 收集/跳过表 |
| `_l3_probe_bypass.py` | problem_key 绕行、`stmt_id=` 自然文本、summon_many notify/why/brief |
| `_l3_probe_runtime.py` | 直接调 `AgentLoop._dispatch_policy_reading`（brief/params.problem 红，notify/why 绿） |
| `_l3_probe_prompts.py` | 渲染 B/D/F/M system prompt 的“四档/五档/no_longer_needed”实测 |
| `_l3_probe_abandon.py` | concept/definition × 5 档、`no_longer_needed` theorem、relabel `has_evidence` |
| `_l3_probe_triangle_data.py` / `_l3_probe_supersede_rows.py` / `_l3_probe_backing.py` | 真机/探针 experiments、tasks、documents、V 签读数 |
| `_l3_probe_guards.py` | owner/docs/tasks fail-open 矩阵 |
| `_l3_probe_selfresult.py` / `_l3_probe_ledger.py` | 自取代后的行/ledger/快照/after_sha 核对 |
| `_l3_probe_docsetup.py` | 构造 claims+markdown 引用 `exp:000006` 的 docs 副本 |
| `_l3_probe_docs.py` | 真机 documents 的 citations/claims/markdown 检查 |
| `_l3_probe_promptctx.py` / `_l3_probe_skillroles.py` | prompt 残留行号与技能所属角色 |
| `_l3_probe_offline2.py` | 当前 offline 违规逐事件（01:20:49、22:16:25） |

副本/临时目录：`_l3_sup_ws`（probe 副本）、`_l3_sup_ws_self`（自取代 apply）、`_l3_sup_ws_dup`（重复 pair apply）、`_l3_sup_ws_docs`（claims 引用）、`_l3_ws_abandon`（放弃探针）、`_l3_ws1*`（bypass 探针）、`_l3_promptws`（prompt 渲染）、`_l3_pytest_tmp*`（pytest basetemp）。均为 `temp\pptrework` 下，可删。

---
*报告完。本 lane 只读；未运行全量 pytest/格式化；所有结论可按 §8 探针复算。*
