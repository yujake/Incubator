# ROLE-SPECS —— 十一个角色的规格（A B C D E F G H V L + 主控 M）

> 🧭 **导航 1/6 —— 本文件只放规格**：谁是哪个角色、职责与"明确不负责"、状态机、预算与终止、三态、不变式、接口。它是**判据**。
> 🧭 **导航 2/6 —— 实测附录** → [`ROLE-SPECS-APPENDIX.md`](ROLE-SPECS-APPENDIX.md)：§R0.1–R0.3、各角色 `.4` 工具面明细、全部 `.10` 自检实测、`M.4.2`/`M.4.3`、`M.8` 补核、S1–S3。**读数带日期、不构成判据**。
> 🧭 **导航 3/6 —— 权威地图** → [`INDEX.md`](INDEX.md)：哪份算数、哪份只作依据；**新增文档必须在那里登记一行**。
> 🧭 **导航 4/6 —— 三类内容分家**：**规格**（本文件，随代码同步改）／**实测附录**（带日期、会过期，冲突以代码为准）／**历史**（`draft/archive-docs/PROPOSALS.md`、`ROLE-SPECS-DRAFT-*.md` 等，只解释"为什么是现在这样"）。
> 🧭 **导航 5/6 —— 数字口径**：会变的**分份数不手抄**，一律写「现读：`python -m agentflow.cli tools --role X`」；本文件保留的每一个读数旁都带复跑命令。
> 🧭 **导航 6/6 —— 冲突与分层**：与代码冲突以**代码**为准，冲突本身是**本文的 bug**（见 `docs/DEVELOPMENT-SPEC.md` §12；`DEVELOPMENT.md` 已缩成入口指针，本文原先指的「§10」在那里已不存在）。系统分层 = **八层**，第 8 层是 **Web / 用户端**（见 §0.8）：它**不属于任何角色的权限面**。
> 📌 **现行设计基线** → [`DESIGN-BASELINE.md`](DESIGN-BASELINE.md)：现行 **51 条**（B01–B51）＋**六层权威序**（§1，业主逐字裁定 > 实现+判据 > `specs/` 声明 > 生成物 > 本文件 > 设计理由）。本文与它冲突时，先按那份 §2 判级（甲乙丙丁），再回来改本文。

---

## 0. 公共约定（所有角色共用，逐节不再重复）

### 0.0 秘书不是角色 —— 它是「判定通道 + 落库代理」

**秘书（`src/agentflow/secretary.py`）不是角色。** 判「是不是角色」只看四件事，秘书四件都不是：

- **不在 `schema.ROLES`**：`ROLES == ("A","B","C","D","E","F","G","H","V","L")`，没有它；
- **无可召唤**：`capabilities.NON_SUMMONABLE == {"M"}`；`ALLOWED_EDGES` 的键与值里都没有它，`conductor.summon` 也没有它这个目标；
- **不在边表**：它不占一条召唤边 —— 每个智能体自带一份秘书，那是**随员**，不是同级代理；
- **没有动作表 / 工具面**：`capabilities.CAPABILITIES` 里没有它，注册表里也没有它的工具。

它做两件事，两件都是**框架代写** —— 读的人必须知道「这一笔的施事是框架，不是某个角色」：

1. **判定通道**：B 收录命题时由秘书判 T0–T4（`Secretary.judge_statement` / `record_nontriviality`）；V 的签发由收方秘书判过再落（`decide_sign_issuance` / `land_unregistered_sign`）；命题形态、同题认定、难度理由也都走它（`judge_proposition_form` / `judge_same_proposition` / `judge_abandon_difficulty`）。
2. **落库代理**：`statements` 与 `dependencies` 的受控写入口在它（`record_statement` / `record_proof_deps` / `land_statement`）；V 的签由它落成 `out/vsigns/` 与稿上的签块。

它自己的写集是 ∅：不写任何数据表，只写 `out/secretary/<role>.jsonl`、手稿通道与上述受控代理落点。

**「框架代写」不等于「框架有权改权限面」**：秘书的写入只在两条受控路径上成立 —— `store.direct_write_refusal` 把 `statements` / `dependencies` 从通用写口关掉；`secretary.STATEMENT_WRITER_ROLES == ("B",)` 把「谁的内容能经这一格落」钉在 B 上（其余角色拿到 `not_statement_writer`）。所以秘书不是「隐藏的第十一个角色」，也不是绕过权限的后门：它是**同一套权限面的执行通道**。判据：`tests/test_secretary.py`、`tests/test_statement_write_is_the_secretarys_only.py`、`tests/test_au2b_docs_are_aligned.py::test_secretary_is_documented_as_a_channel_and_ledger_proxy`。

### 0.1 三态的四个位置

每个"查询/判定"类动作的返回都必须能回答三个问题，且**不许折叠**：

| 位置 | `checked` | `empty` / 值 | 含义 | 典型 `reason` |
|---|---|---|---|---|
| 没做 | `False` | 不给值 | **我们没查** | `not_wired` / `no_store` / `no_backend` / `caller_did_not_provide` |
| 做了，确实没有 | `True` | `empty=True`（或 `[]` + `empty`） | **查了，没有** | `no_hit` / `not_found` |
| 做了，有 | `True` | `empty=False` + 结果 | 查到了 | — |

判据（`schema.reason` FC-01）：`reason` 必须来自受控枚举，
且枚举里必须至少有一个"未执行"值。

### 0.2 工具面的公共事实：读数只有一个落点

> **本节不抄数。** 工具总数、逐角色条数、两根轴的分布、需审批数都是"会变的分份数"；
> 它们的当次值只住在 [`DEVELOPMENT-SPEC.md`](DEVELOPMENT-SPEC.md) §0.2 的 `LIVE-READINGS` 块里
> （键名 `cli_tools_total` / `cli_tools_modules` / `cli_tools_role_*`），
> 判据逐键现算：`tests/test_release_all.py::test_development_md_linter_readings_and_rule_range_match_the_repo`。
> 复跑：`python -m agentflow.cli tools`（命令与前置见 §0.3）。
>
> 仍然写在本文里的数字只有两类，各有自己的落点与判据：
> 1. **逐个工具的契约与三列事实**（`side_effect` / 审批 / `roles`）→ §R0 全表；判据按行对账注册表
>    （行集合不重不漏 + 三列逐行相等）。
> 2. **实测快照**（每角色五格 + 逐件清单 + 拿不到什么）→ 附录 §R0.1 / §R0.3 / §S3 / 各角色 §X.4，
>    每节第一行标着观测日期；判据 `tests/test_role_specs_appendix_is_live.py` 逐格现算。
>
> 旧版本在这里手抄过整张装配结果（含总数 55 那次），那份读数过期很多批且**没有判据盯着**——
> 它正是"同一个数字抄在几处，读者分不出哪一处是当次值"的样本。现在这一节只留指路。

**八角色共有面（A–H 的交集）** 的件数与逐件清单在附录 §R0.1 的"八角色共有"那一行（现算）。
它的复跑命令（与那一行同一条量法）：

```powershell
cd D:\Incubator\agentflow; $env:PYTHONPATH='src'; $env:PYTHONIOENCODING='utf-8'
python -c "import tempfile,pathlib;from agentflow.store import Store;from agentflow.tools import ROLES,build_registry;d=pathlib.Path(tempfile.mkdtemp());st=Store(d);st.init();reg=build_registry(store=st,workspace_root=d,roles=tuple(ROLES)).registry;f=[{s.name for s in reg.for_role(k)} for k in 'ABCDEFGH'];i=set.intersection(*f);print(len(i),sorted(i))"
```

> ⚠️ **`side_effect` 的受控词表现在有四个取值**：`("none","read","write_own","write_local")`（`agentspec.EFFECT` / `agentspec.SIDE_EFFECTS`）。
> `write_own`（2026-12-11，p374）是"只写自己的产出"那一档（落点仍是工作区，如 `analysis_reports` 一类），
> 它**不**进 `SIDE_EFFECTS_WRITE` ⇒ 只读角色的工具面不因这一档被剥；审批仍只由 `write_local` 触发。
> 旧的 `network` 已从两处词表删除 —— 联网/起进程那件事搬到**第二根轴** `external ∈ ("none","egress","exec")` 上。
> 所以"某工具是不是 `network`"这个问题已经**没有取值可答**；要问的是"它的 `external` 是什么"。
>
> ⚠️ **H 那 4 件写工具是"已登记的例外"，不是泄漏**：`tools/base.py` 的 `READONLY_CALL_EXCEPTIONS['H']`
> 逐条登记了这四个**该角色自己的落库代理**（`review.review_document` / `review.verify_fixes` /
> `review.report` / `review.record_finding`；写面钉死在 `review_findings` / `documents.status`）。
>
> ⚠️ **只读角色那另外 10 件写工具是"通用能力"，也不是泄漏**（业主 2026-10-26：「通用能力根本不该出现
> 谁能用这个说法」）：`clock.timer_start` / `clock.timer_cancel` / `clock.alarm_start` /
> `clock.periodic_start` / `clock.periodic_stop` / `clock.timer_purpose` / `clock.wait_any` /
> `conductor.ack` / `conductor.post_task` 都在 `tools/__init__.py` 的 `UNIVERSAL_TOOLS` 里，
> `roles` 是十一个角色全体（`conductor.post_task` 是 Q15 裁定之后进来的那一件）。
> 它们的硬约束（只许写通信与簿记类的东西，不碰知识表）由工具层与
> `tests/test_universal_tools_are_for_everyone.py` 判。
>
> `cli tools` 会把上面两族都打出来并标"!! 有泄漏"——那一行是**声明面的读数**，行为面已被 `for_role`
> 拦下：H 仍然拿不到任何 `fs.*` / `table.*` 写工具。**V 那一栏是 `verify.verify_proof` 一件自己的凭据写入面 + 那 9 件通用写工具；C 那一栏是
> `analysis.register_report` 一件落库代理 + 那 9 件通用写工具**（逐件清单见附录 §R0.3 的"只读角色泄漏"那一行）。

### 0.3 复跑命令（本文所有工具数字的出处）

```powershell
cd D:\Incubator\agentflow
$env:PYTHONPATH='src'; $env:PYTHONIOENCODING='utf-8'; $env:PYTHONUTF8='1'
python -m agentflow.cli tools              # 全部角色的条数 + 两根轴的分布 + 泄漏栏
python -m agentflow.cli tools --role H     # 单个角色的逐件清单
```

> **本节不再粘贴那次输出。** 粘贴块是同一个读数的第二份：它自己不会说"我过期了"，
> 而读者会把它当成当次值（旧版本这里粘过 `工具总数：111` 与那张逐角色表，进一件工具就全过期）。
> 要当次值：跑上面那条命令；要看带日期的实测快照：附录 §R0.1 / §R0.3 / §S3。
> 当次值唯一落点：`docs/DEVELOPMENT-SPEC.md` §0.2 的 `LIVE-READINGS`（有逐键判据）。
>
> **Lean 关着时**（`AGENTFLOW_LEAN_ENABLED` 未设 / 设为 0）少三件 `formal.*`（`formal_tools` 不装配），
> 且 `各角色工具数` 里没有 `L` 这一格（不是 0，是**不存在** —— `leanscope.LEAN_ONLY_ROLES` 决定它的存在性）。
> 两个口径的数都写在 §R0 标题与附录 §R0.1 的"B 口径"那一行（都由判据现算），本节不另抄。
>
> 2026-10-27：107/104 → **110/107**。差的那 3 件是 `clock.periodic_start` /
> `clock.periodic_stop` / `clock.timer_purpose`（D-53 晚班的时钟八件收口），
> 它们与旧的五件一样登记在 `UNIVERSAL_TOOLS` ⇒ 十一个角色的工具数**各加 3**。
>
> 2026-10-27 第二批：110/107 → **111/108**。多的是 `clock.wait_any`（业主 2026-10-27
> 第三条裁定的后半个动作：「直到它认为无事可做时，可启动计时器等待任意计时器返回」）——
> 它同样在 `UNIVERSAL_TOOLS` 里登记（写集空：只写 `out/clock/wait_any.json` 这份意图账）
> ⇒ 十一个角色的工具数**各加 1**，只读角色那三行的泄漏清单里也各多一件。
>
> 2026-10-26：111/108 → **112/109**。多的是 `conductor.post_task`（业主 2026-10-27 逐字：
> 「如果 message 是要求做事，智能体需自己写任务塞进 task_board」）—— 它的 `roles` 声明是
> 十一个角色全体，但只读角色 C/H/V 会按只读约束被剥掉 ⇒ 那三个角色的条数**不变**，
> 其余角色各加 1；`conductor.*` 一族从 19 件变 20 件。
> （本批读数按机器时间标 `2026-10-26（p210 待抬）`；上面那两笔是别人的留痕，日期与版本号照原样留着。）
>
> 2026-10-26（Q15 裁定，取 (a)）：工具总数不变（`conductor.post_task` 早就进册），变的是它的
> 可达性 —— 它登记进 `UNIVERSAL_TOOLS`（写集只有 `tasks`，簿记表）⇒ 只读角色 C/H/V 也拿得到
> 它，那三个角色的工具数各加 1（35→36 / 43→44 / 27→28）。上面那一段说"那三个角色的条数不变"
> 是 Q15 裁定之前的读数，此处更正。`L` 在 Lean 开时本来就有它，条数不变。

> **行尾（实测，不是约定）**：本文件与附录都是 **LF** ——
> `python -c "import pathlib;print(pathlib.Path('docs/ROLE-SPECS.md').read_bytes().count(b'\r\n'))"` ⇒ `0`。
> 2026-10-18 之前有文档把这里记成 CRLF，那是错的；**一律以 `raw.count(b"\r\n")` 的读数为准**。
>
> **两套口径必须写明是哪一条装配命令**（同一个包，同一个版本，差的是 `store`）：
>
> | 口径 | 命令 | 工具数 |
> |---|---|---:|
> | **A 口径（不含 store）** | `build_registry(store=None, workspace_root='.', roles=schema.ROLES)` | 见 `cli tools` 的注释；**本文一律用 B 口径** |
> | **B 口径（含 store 的完整装配）** | `python -m agentflow.cli tools`（= `build_registry(store=Store(ws), workspace_root=ws, roles=ROLES)`） | 见 §R0 标题（Lean 开 / 关两个数都在那里，由判据现算） |
>
> **引用工具条数时若不写口径，这个数字就是噪声**（`X-5` 同族）。
> 逐角色的 `.4` 小节不再手抄"29/41/22…"这类会变的分份数 —— 每节给出的都是
> **现读命令**，读数随代码走。

### 0.4 全库不变式检查项（`verify.py`，机械抽取 **105** 个去重 `Issue.code`、**132** 处调用点）

**任何角色**的产出都会被下面这些检查覆盖（`verify_all`，`verify.verify_all`）。

复跑（机械抽取：`Issue(level, table, id, code, msg)` 的第 4 个位置参数，去重）：

```powershell
cd D:\Incubator\agentflow; $env:PYTHONPATH='src'
python -c "import ast,pathlib,collections;c=collections.Counter();n=0
for p in sorted(pathlib.Path('src/agentflow').rglob('*.py')):
    t=ast.parse(p.read_text(encoding='utf-8'))
    for x in ast.walk(t):
        if isinstance(x,ast.Call) and getattr(x.func,'id','')=='Issue':
            n+=1
            if len(x.args)>3 and isinstance(x.args[3],ast.Constant) and isinstance(x.args[3].value,str): c[x.args[3].value]+=1
print('调用点',n,'字面量',sum(c.values()),'去重',len(c))"
```

| 检查码 | 级别 | 判什么 | 主要针对 |
|---|---|---|---|
| `schema_invalid` | error | 任一行的 `validate()` 失败 | 全体 |
| `duplicate_id` | error | 同表 ID 重复 | 全体 |
| `id_gap` | warning | 编号出现空洞（六位；旧四位数据按数值判） | 全体 |
| `counter_behind` / `counter_overflow` | error | counters 落后（会撞号）/ 超出编号空间上限（六位 = 999999） | 全体 |
| `dangling_lit_ref` / `unknown_request_ref` | error / warning | 请求 ↔ 文献双向可追溯 | A |
| `done_without_result` | error | `outcome is None` 且无文献无错误 | A |
| `inflight_over_limit` | warning | 在途请求超过 I7 上限（按提交方点名）。只报不拦：人工面（CLI `submit` / WebUI `/api/submit`）刻意不过闸门，人有权把队列排长，机器只把"谁排长的"记下来 | A |
| `unregistered_submitter` | warning | 在途行的提交方不在 `SUBMITTER_DEFAULT_PRIORITY` 里 ⇒ 过闸门的来源优先级会落到 low、理由串写成"陌生来源"（那对框架自己的角色是一句错话）。只读在途行 | A |
| `file_missing` / `ok_without_path` / `mismatch_without_evidence` | error / warning×2 | 文献文件与下载状态一致 | A |
| `unsorted_concepts` / `dangling_concept` / `stale_group_key` / `dangling_lit` / `bad_page_range` | error | 关系行自身的一致性 | B |
| `lit_not_processed` | error / warning | 关系引用的文献未处理：无续跑游标且无候选期抽读回执（关系写在读之前）⇒ error；来自合法写路（预算停止 / 候选期抽读）⇒ warning，读数看 `verify` 的 `unprocessed_literature` | B |
| `duplicate_quote` / `near_duplicate` | error / warning | 同概念组内引文重复 | B |
| `unsorted_related` / `self_related` / `dangling_related` / `related_drift` | error×3 / warning | 概念派生字段 | B |
| `dangling_concept_ref` / `dangling_relation_ref` / `dangling_lit_ref` / `dangling_request_ref` / `stale_waiting` | error×4 / warning | 研究问题的引用闭合 | D |
| `report_file_missing` | warning | C 报告的 markdown 不在了 | C |
| `dangling_question_ref` / `evidence_kind_overclaim` / `unhashed_experiment_code` / `refutation_without_counterexample` | error | 实验行的证据纪律 | E |
| `dangling_question_ref` / `dangling_plan_ref` / `dangling_experiment_ref` / `stalled_without_partial` | error | 攻坚计划 | F |
| `dangling_dep` / `dangling_dep_external` | error / warning | 依赖闭合（FC-23） | G |
| `refuted_dependency_in_use` / `disputed_dependency_in_use` | error / warning | 依赖被证否 / 有争议（`draft/37` §16 P1） | G/D |
| `proof_claim_rests_on_weaker_evidence` / `proof_claim_with_unclosed_dependency` / `closed_dep_on_inconclusive_experiment` / `proof_claim_on_refuted_dependency` / `proof_claim_on_disputed_dependency` | error | **过度声称**（FC-22） | G/H |
| `statements`: `dangling_lit_ref` / `dangling_doc_ref` / `dangling_stmt_ref` / `proof_stmt_on_unusable_stmt`（`disputed` 降 warning）/ `active_stmt_quote_unverified`（warning） | error×3 / warning×2 | 命题台账（`draft/37` §16 P1） | B/D |
| `mismatch_literature_processed` / `partial_match_processed` | error / warning | 命中校验（`draft/37` §2 R1b / §16 P2） | A |
| `unsupported_claim` / `dangling_citation` / `citation_to_retracted_relation` / `citation_to_suspect_relation` / `overclaim` / `unknown_citation_kind` | error×5 / warning | 稿件的断言与引用 | G/H |
| `question_based_on_retracted_relation` | warning | 研究问题建立在被否关系上 | D |
| `dangling_doc_ref` / `finding_without_evidence` / `accepted_with_open_error` | error | 审校发现自身必须带证据 | H |
| `dangling_parent_task` / `task_depth_discontinuous` / `task_without_input_key` / `task_still_running` / `dangling_task_artifact` / `unknown_artifact_kind` | error×4 / warning×2 | 召唤台账（I-1/I-3/I-4） | M |
| `dangling_usage_task` / `usage_task_total_mismatch` | error / warning | 花销台账与任务一致 | M |
| `eval_duplicate_conflicting` | error | 同 `claim_key` 同口径的两条数字冲突 | E/G |
| `undeclared_array_field` | error | 数组字段未在 `ARRAY_FIELD_KINDS` 声明集合/序列（FC-05） | 全体 |
| `ledger_corrupt` / `ledger_bad_row` / `ledger_dangling_question` / `ledger_dangling_request` / `ledger_drift` | error×4 / warning | `research_request_ledger.json` 的受控偏离 | D |
| `deep_unavailable` / `reextract_failed` / `quote_state_changed` / `quote_not_found` / `empty_quote` / `no_text_layer` / `not_found_page_unknown` | warning / error | `--deep` 引文复核（FC-15 的归因分离） | B（写入方）/ H（复核方） |
| `dangling_experiment` / `promotion_target_missing`（T1）· `proved_without_formal_proof` / `promoted_without_closed_dep` / `refuted_without_counterexample` / `supported_without_support` / `status_conflicts_with_experiment`（T2） | error | **猜想**：T1 判"它引的代号在不在"，T2 判"这个状态配不配它自己举出的证据"（状态是结论、不是声明）。依据 `draft/30` §T1/§T2；五条 T2 码各有正控 + 注入负控（`tests/test_conjectures_status.py`） | D（写入方）/ H（复核方） |

### 0.5 召唤边（`capabilities.ALLOWED_EDGES`）

| 召唤方 | 允许召唤 |
|---|---|
| `M`（主控） | `A B C D E G H` —— **只剩 `F` 与 `V` 不许直接控制**（2026-10-10 裁定要间接转达 B / F / V；`M→B` 2026-10-13「补 M 到 B」加回；`M→V` 2026-10-18 开、**2026-10-20 撤**：「派 V 只有 F（自产证明）与 B（文献侧内容）两个入口；M 不再直连 V」；F 走 `M→D→F`，V 走 `M→B→V` / `M→D→F→V`） |
| `A` | `B` |
| `B` | `C D H L V`（`H` 是 2026-10-14 加的：语义档的引文回验由 H 判；`L` 与 `D` 是 2026-10-22 同日加的：`B→L` 是 L 的唯一入口，`B→D` 是"形式化暴露的缺陷严重时 B 通知 D 开展研究"那条路） |
| `C` | **（无出边）** —— 2026-10-19 曾按「C 要能把"候选的更短路径"交给 D」加过一条 `C→D`，**2026-10-20 业主裁定撤回**（逐字：「把协作改成『D 唤起 C、C 向 D 汇报』，并保留 C 无出边的原始设定」）⇒ 今天 `ALLOWED_EDGES["C"] == frozenset()`；C 的"汇报"就是它的返回值。`read_only` / `write_set` 一个字没动 |
| `D` | `A B C E F` —— **不含 G**（2026-11-11 业主：「D 不能指向 G，G 是 D 的父，是向上汇报完成任务」） |
| `E` | `B D V` |
| `F` | **`A C D E V`**（2026-11-07 业主逐字：「为了落实口径，裁去F到B的直接出边，防止向下交稿，F只能向上通过D向B交稿。」＋「向上的意思是F向父代理D交稿」⇒ 删 `F→B`、加 `F→D`；2026-11-05 那句「取消出边 F→D」已被 11-07 这一笔取代。`D→F` 与回执/通信不受影响） |
| `G` | `C D H`（2026-11-11 业主裁定逐字：「更改 G 的出边集为 C,D,H，H 为 G 的下级不召唤 G」＋「G 想补内容都走 D」⇒ 去掉 `A`/`E`/`F`，补内容一律经 D） |
| `H` | `A E`（2026-11-11 去掉 `G`：H 是 G 的下级，不许召唤 G） |
| `V` | **（无出边）** —— 2026-11-05 业主裁定「V 不应该有出边」；入边 `F` / `E` / `B` 一条未动，退回是回执里的步号 |
| `L`（Lean 形式化者，**只在 Lean 开关打开时存在**） | **`C`**（唯一出边，用途只有一件：梳理证明链）。L 的唯一入边是 `B→L`；`M` 的出边里没有它 |

**边总数 = 32**（`sum(len(v) for v in capabilities.ALLOWED_EDGES.values())`；下面是每一次加减
的读数，最后一条就是今天的数。V 落地前是 29 —— 新增的三条是 `M→V`、`F→V`、`V→F`。
观测 2026-10-06（角色 V 落地）。
**2026-11-11 从 34 降到 32**：业主裁定「更改 G 的出边集为 C,D,H，H 为 G 的下级不召唤 G」
⇒ G 从 `A D E F` 改成 `C D H`（净 −1）、H 从 `A E G` 改成 `A E`（−1）；
D 的出边一个字没动（D 的汇报是"向上"，不是召唤 G）。
**2026-10-10 减回 29**：业主第 146 轮第 4 条裁定去掉 `M→B` / `M→F` / `M→V` 三条直接边
（B / F / V 改由父代理转达；见 §M.4.1 上面那段）。
**2026-10-13 再加一条 `M→B` 到 31**（业主裁定逐字「补 M 到 B」：B 是采信链第一环，无 Lean 的 T1 实测 M 够不着 B/V ⇒ `verifications` 目录压根没被创建）。
**2026-10-13 加一条 `B→V` 回到 30**：业主裁定逐字「允许 B 唤起 V。理由是 B 需要初步检验
收录的证明」—— 审校链（B / H / V）的第一环要能把**收录进台账的证明**直接交给 V 逐行走查，
否则它得转两次手才够得着 V。
**2026-10-14 加一条 `B→H` 到 32**：业主裁定逐字「允许 B 和 H 协作，B 唤起 H」，理由是
引文回验的口径改了 ——「回验不应该是十分呆板的逐字验证，而是保持语义相同即可」。
逐字那一档 B 自己走（`quoteverify.check_quote`，不花模型钱，先走它）；**逐字不中而语义相同**的
（作者自己改写、换记号、跨语言的引文）由 **H 判**（`H.judge_quote_semantics`），
B 拿 H 的判定回填 `quote_verified` + `quote_mode="semantic"` —— H 仍只读、落库代理仍钉死在
`review_findings` / `documents.status` 上（"判"与"落"分居两处）。读数：
`python -c "from agentflow import capabilities as C;print(sum(len(v) for v in C.ALLOWED_EDGES.values()))"`）。
**2026-10-18 加回 `M→V` 到 33**（后被 2026-10-20 的裁定撤掉，见下一条）。
**2026-10-20 撤掉那条 `C→D`，回到 33（改回原设定：C 无出边）**：业主裁定逐字「把协作改成
「D 唤起 C、C 向 D 汇报」，并保留 C 无出边的原始设定」—— 2026-10-19 加的那条 `C→D`（到 34）
撤回，链条是 **`D → C` 单向**：D 用 `conductor.summon` 派 C，**C 的"汇报"就是它的返回值**
（C 没有出边、也不许给它加一条把话送回去的通道）。复跑 ⇒ `33`。
判据：`tests/test_d_summons_c_and_c_reports_back.py`（正控：D 派 C、报告随返回值交回且
D 的下一步读得到它；反真空：`ALLOWED_EDGES["C"] == frozenset()`、边总数（**那一条判据里
写的是当次读数 32** —— 今天全表的读数是 32，见本节最后一条；判据里那个字面量要跟着改，
否则它会红）；两条负控：
把 `ALLOWED_EDGES["C"]` 塞成 `{"D"}` ⇒ 反真空红；把 D 的 `_do_summon` 改成"不读返回值
直接 final" ⇒ 正控红）。
**2026-10-20 再撤 `M→V`，回到 32**：业主裁定逐字「派 V 只有 F（自产证明）与 B（文献侧内容）
两个入口；M 不再直连 V」。V 的两个入口一条未少（`F→V` / `B→V`），两跳与三跳路都在
（`M→B→V` / `M→D→F→V`）。复跑：`python -c "from agentflow import capabilities as C;print(sum(len(v) for v in C.ALLOWED_EDGES.values()))"` ⇒ `32`。
判据：`tests/test_v_signing_belongs_to_b_e_f.py`（M 不含 V、V 的入口集合见上（`F` / `B`，2026-10-23 起另有 `E`）、
M 的其余七条一条没少、端到端 `M→V ⇒ forbidden_edge`、把 V 加回 M ⇒ 红）＋
`tests/test_policy.py`（M 的出边集合与 `forbidden_edge` 的指路）。
**2026-10-22 加三条（`B→L` / `L→C` / `B→D`），边总数 32 → 35**：业主当晚的最终裁定逐字
「只有 B 可以派 L，L 允许派 C 来梳理证明链，消费 B 的定理证明库，可向 B 汇报形式化过程中
遇到的困难、要求 B 完善证明并重新得到 V 签，若缺陷严重，B 应通知 D 开展研究处理证明难点」。
三条各自的落点：

- `B→L`：L 的**唯一**入口（`specs/b.py::SPEC.edges` 里有 `L`；`specs/l.py` 的
  `summonable=True` 只说"它可以被召唤"，**是谁**能召唤由 B 那一行的出边决定）；
- `L→C`：L 的**唯一**出口（`specs/l.py::SPEC.edges == ('C',)`），用途写进 L 的 `policy`
  （逐步摆成依赖链：谁依赖谁 / 哪一步是旁挂 / 哪一步是跳变 / 缺口在哪）—— C 只读分析，
  所以这条边不改任何写权限；
- `B→D`：形式化暴露的缺陷**在路线本身**时，由 B 通知 D 开展研究。它不是 `D→L`，也不是
  `L→D`：L 不自作主张找 D（`forbidden_edge`），D 也不直接派 L。

**「用户指定单条执行」是入口，不是边**：`run-agent L` 直接起 L，不经过 `ALLOWED_EDGES` ——
所以上面这张边表里**永远不会有它**，也**不许为它加边**（加边就等于把形式化挂成流水线的
一环，而业主的裁定把"该不该付形式化的成本"这个判断留给 B）。**`M→L` 不存在**（主控不许
直连 L，与 `M→F` / `M→V` 同一族：只走间接）；`F→L` / `E→L` / `D→L` 都评估过、都没开，
理由逐条登记在 `specs/l.py::LATER_EDGES`（那份表不被任何代码读，它是给人看的）。
复跑：`python -c "from agentflow import capabilities as C;print(sum(len(v) for v in C.ALLOWED_EDGES.values()))"` ⇒ `35`（当次读数；2026-10-23 加了 `E→V` 之后是 36，见下一条）。
判据：`tests/test_l_collab_surface_is_exactly_this.py`（逐角色断言"除 B 之外没有任何角色的
出边里有 L"、`L` 的出边恰好 `{C}`、`B` 的出边里有 L）。
**2026-10-23 加一条 `E→V`，边总数 35 → 36**：穷举证据跑完之后要把 E 的那份报告直接交 V 会审
（V 要签的是 E 报告的理论论证部分）⇒ E 的出边是 `B D V`，V 的入口从 `F` / `B` 两个变成
`F` / `B` / `E` 三个。复跑：同一命令 ⇒ `36`。
**2026-11-05 撤两条（`F→D` 与 `V→F`），边总数 36 → 34**：业主两条裁定逐字——
「我们最好不要出现双向边，所以让 F 作为 D 的严格下级，取消出边 F→D」＋「V 不应该有出边」；
他并澄清「边」指**"谁能唤起谁"**，不是通信方向 ⇒ 只撤这两条唤起边：
- `F→D`：F 不再能唤起 D。`D→F` 保留，回执 / 通信（`message` / 交接手稿）不受影响；
  F 的向上汇报走 `conductor.escalate`（收件人 = 召唤者 D），要人干活仍可派 A / B / C / E / V。
- `V→F`：V 不再能唤起任何人（`ALLOWED_EDGES["V"] == frozenset()`）；入边 `F` / `E` / `B`
  一条没少 —— 退回是在回执里点名第几步，由发件人自己按那一条改。
**2026-11-07 追加裁定推翻上面 `F→D` 那一半**：删 `F→B`、加回 `F→D`（一减一加，边总数仍是 32）
—— 今天 F 的出边是 **`A C D E V`**（见 §0.5 的 F 行）；上面那句「F 不再能唤起 D」只描述
11-05 到 11-07 之间，不是现口径。
复跑：同一命令 ⇒ `32`（2026-11-11 的边集收缩之后）。判据：`tests/test_agent_spec_reconciliation.py`
（`test_f_does_not_summon_d_and_v_summons_nobody`：声明层与派生层都读、V 的入边正控、
把 `D` / `F` 加回能力面 ⇒ 红）。
**Lean 关着时这条协作面整条看不见**：L 不在角色表里、`formal.*` 不装配、`B→L` 与 `L→C`
都被 `policy` 判成 `forbidden_edge`（理由串点名 `lean_off`，
`tests/test_l_is_isolated_when_lean_is_off.py`）。
**读数的连带**：`secretary.reach_fit` 对 C 的闭包又只剩它自己（`unreachable` 那一档在实表上
重新有对象）—— 那是闭包**读数**，不是权限：真正的闸门仍只看**直接**出边（`policy.check`）。

**没有任何角色能召唤 `M`**（`capabilities.NON_SUMMONABLE = {"M"}`，`capabilities.NON_SUMMONABLE`）。

### 0.6 写集（`capabilities.WRITE_SETS`）—— 并发轴，不是权限轴

**写集只回答一件事：两个任务会不会同时写同一张表。** 两张写集相交 ⇒ 两个任务**串行**（`policy.estimate_write_conflict` / `capabilities.write_sets_intersect`；`conductor.summon_many` 按它分波）。它**不是权限轴**：

- 谁能改哪张表，由**工具面**（`tools/base.py::for_role` 的结构性过滤）与**调用期角色判据**决定；
- 命题 / 依赖这两张表另有一道更硬的闸：`store.direct_write_refusal`（通用写口一律拒）＋ 秘书的 `not_statement_writer`（只有 B 能经那一格落）；
- 「L 绕过 V 签给命题升档」的真拦点是上面这两条，**不是** `WRITE_SETS["L"]` 里没有 `statements`。

**通用设计，不必精确到单个角色。** 写集是一张**粗粒度**的并发声明：按「角色的 Python 实现可能写哪些表」登记，允许条件性写，也允许比实际多一格或少一格（多登记一格只让并发变保守；少登记一格只影响分波，不影响任何人真的写不写得进去）。下面这张表是**读数**，不是「每个角色能写什么」的规格 —— 读到 B / E / F 的 `conjectures` 或 D 不含 `attack_plans` 这类差异时，不要据此判权限错；判权限去看工具面与上面那两条真拦点。

| 角色 | 写集（表级） |
|---|---|
| `A` | `search_requests`, `literature` |
| `B` | `conjectures`, `literature`, `statements`, `relations`, `reprocess_requests`（`conjectures` 是 2026-11-13「猜想台账唯一写点搬到产出侧」之后加的：B 收录成功之后把「这条命题已进命题台账」记进猜想台账；`concepts` 已退役，概念行住 `statements` 的 `kind="concept"`） |
| `C` | `analysis_reports`, `search_requests`（**两格都是只读角色的显式登记例外**：`analysis_reports` 是 `handle` 的产出登记口，`search_requests` 是 I3 直连那条通道；真身 `specs/c.py` 的 `write_set`，两条理由见 §C 的那张表与 `agent_c/core.py` 的注释） |
| `D` | `research_questions`, `search_requests`（**不含** `relations`，也**不含** `conjectures` / `attack_plans`：D 对关系与猜想台账都是**读**；`attack_plans` 由 F 的 `attack.*` 落。真身 `specs/d.py` 的 `write_set`） |
| `E` | `conjectures`, `experiments`（`conjectures`：`run_experiment` 落实验行的**同一个事务**里把这条命题记进猜想台账，`conjectureledger.register`；真身 `specs/e.py`） |
| `F` | `attack_plans`, `conjectures`, `search_requests`, `reprocess_requests`（**没有 `statements`，也没有 `dependencies`**：命题只经秘书 / B 登记（`secretary.STATEMENT_WRITER_ROLES = ("B",)`）；依赖边由 B 读 F 的证明手稿登记（`used_by="stmt:<命题号>#pN"` + `path_group`）。F 的活是把证明与手稿里那一节 `## 依赖` 的**三列必填表**写清楚（`quote` 引文 / `stmt_id` 命题号 / `step` 用在哪一步；`path_group` 路径号不进稿、由 B 收录时分配；`manuscripts/F/f-proof-<稿号>.md`；2026-11-13 起三列必填，老盘带路径号那一列的四列仍读得回、解析侧照收），登记由收方读稿产生；`conjectures` 是 F 落稿那一刻记「我提出过这条」；`evidence_kind` 由 V 在 `verifications/<命题号>.jsonl` 里的签名现算；真身 `specs/f.py` 的 `write_set`） |
| `G` | `documents`, `dependencies`, `review_findings` |
| `H` | `review_findings`, `documents`（只读角色的显式登记例外） |
| `V` | （空 ⇒ 不写任何**数据表**：它写的是自己维护的凭据台账 `verifications/<命题号>.jsonl`（工作区文件）与签的侧文件；`READ_ONLY_ROLES` 里的 `"V"` 与 `READONLY_CALL_EXCEPTIONS["V"]` 一起守它） |
| `L` | `experiments`（**只有这一格**：`record` 落一行 `method="formal"` 的机器核验行 —— `experiments` 的口径是「机器核验与实验台账」，E 写 `numeric` / `symbolic` / `exhaustive_search`，L 写 `formal`（Lean 核验），形式化行落这里不是数值实验。**「L 绕不过 V 签」不靠这一格**：真拦点是 `store.direct_write_refusal("statements")` ＋ 秘书的 `not_statement_writer`；写集只是并发读数。真身 `specs/l.py` 的 `write_set`） |
| `M` | （空 ⇒ 并发判据上按"整张表"处理，与任何人串行） |
| 编排器自有 | `CONDUCTOR_WRITE_SET = {tasks}` |

> **`statements`（命题台账，`draft/37` §16 P1）的现状（批 R27 按代码改正）**：这张表**已经**在
> `B` 的写集里 —— 见上面 `B` 那一行末尾的 `statements`，真身是 `specs/b.py` 的 `write_set`，
> 那里的注释逐字记着加它的理由："`draft/37` §46：`register_statement` 让'B 登记命题台账'
> 第一次有了实现 —— 而写集原先没有这张表（声明落后于边界里那句'三件套缺一不可'）"。
> 这一段此前写的是"为什么不在上面任何一行的写集里…到今天为止没有任何角色的实现写这张表…
> 等 P2 的提示词落地、`specs/b.py` 的写集必须同步加上 `statements`" ——
> **那句话与它上面三行之内的表格自相矛盾**（`B` 那一行已经写着它了），按代码为准改正。
> 写集登记的口径不变：它是"**角色的 Python 实现**会 `store.tx()` 哪些表"（并发判据的输入），
> **不是**权限闸；权限错请按本节开头那两条真拦点判。

### 0.7 动作表（`capabilities.CAPABILITIES`，68 个动作）

| 角色 | 动作数 | 动作名 |
|---|---:|---|
| A | 6 | `run_once` `run` `search_literature` `walk_citations` `ingest_local` `shelf_search` |
| B | 11 | `run_once` `reprocess_once` `run_reprocess` `decide_structural_duplicate` `resolve_structural_duplicate` `run` `register_statement` `land_manuscript` `ingest_manuscript` `open_polish_copy` `refute_by_sign` |
| C | 10 | `hottest` `paths` `cold` `gaps` `neighbors` `relations_between` `contradictions` `structural_duplicates` `handle` `proof_chain` |
| D | 14 | `probe_c` `ingest` `ingest_detailed` `trace_question` `trace_l3` `assess` `submit_gaps` `consider` `poll` `adjudicate` `research` `run_round` `write_report` `propose_question` |
| E | 4 | `run_experiment` `evidence_for` `list_experiments` `run_script_experiment` |
| F | 5 | `create_plan` `step` `status` `list_plans` `abandon_plan` |
| G | 7 | `compose_claim` `register_dependency` `build_document` `render` `refresh_markdown` `revise` `write_mapping` |
| H | 5 | `review` `verify_fixes` `list_findings` `judge_quote_semantics` `review_report` |
| V | 3 | `verify_proof` `list_verifications` `read_proof` |
| L | 3 | `formalize` `check_formal` `record`（逐条契约见 §L.2；**只在 Lean 开关打开时存在**） |
| M | **0** | `CAPABILITIES["M"] == ()`（可断言的事实） |

> 十一行加起来是 **68**（6+11+10+14+4+5+7+5+3+3+0），与标题那个 68 同源：标题读的是
> `sum(len(v) for v in CAPABILITIES.values())`，不是"这张表里解析出来几行"。
> 复跑：`python -c "from agentflow import capabilities as C;print(sum(len(v) for v in C.CAPABILITIES.values()))"` ⇒ `68`。
> **`L` 那 3 个动作在 Lean 关着时也在这张表里**（`capabilities` 是声明面的派生，它不看开关；
> 现读见上一句的复跑命令，Lean 关着跑同样是 `68`）。开关管的是另外两件事：**能不能派到它**
> （`policy` 判 `forbidden_edge`，理由串点名 `lean_off`）与**它的工具面装不装**
> （`formal_tools` 不装配 ⇒ `for_role("L")` 是空集）。"声明面不看开关、行为面看"这两根轴
> 不许折成一句"Lean 关时 L 不存在"。

> 装配期由 `capabilities.assert_capabilities()`（**导入期执行**）逐条核：
> ① 键集合 == `schema.ROLES`（+`M`）；② 每个 `handler_name` 在
> `agent_<role>.Agent<Role>` 上**真的可调用**；③ 同角色动作不重复；
> ④ 只读角色的写集例外必须显式登记；⑤ `SIDE_EFFECTS` 与 `tools.base.SIDE_EFFECTS` 逐字一致。

### 0.8 八层与"角色面之外"的那一层（Web / 用户端）

> 本层**不属于任何角色的权限面**：它不增加任何一个 `ToolSpec`，也不在 `capabilities.ALLOWED_EDGES` 里。
> 所以**不要**把它写进 §A–§M 任何一节的工具面。它的权威描述见 `INDEX.md` 与 `src/agentflow/webui/`。

| 事实 | 现读数 | 复跑命令 |
|---|---|---|
| CLI 入口 | `agentflow ... web`（帮助逐字：「起用户端网页（本地小服务：待回答面板 / 运行态 / 事件回放）」） | `python -m agentflow.cli web --help` |
| 服务端模块 | `src/agentflow/webui/` **10** 个 `.py` | `(Get-ChildItem src/agentflow/webui/*.py).Count` |
| 端点 | `webui/routes.py` 的 `ROUTES` **31** 条（`GET 23` + `POST 8`） | `python -c "from agentflow.webui.routes import ROUTES;import collections;print(len(ROUTES),collections.Counter(r[0] for r in ROUTES))"` |
| 静态产物（**已构建，运行期不需要 `node_modules`**） | `src/agentflow/web/static/`：`index.html` 0.9 KB、`assets/index.*.js` 133.1 KB（136294 B）、`assets/index.*.css` 22.5 KB（23080 B） | `Get-ChildItem -Recurse src/agentflow/web/static` |
| 前端源码 | `agentflow/ui/`（`api.ts` 端点、`sse.ts` 事件 kind、`types.ts` 字段、`main.tsx` 路由） | `Get-ChildItem agentflow/ui/src`（相对仓库根） |
| 判据 | `tests/test_webui{,_contracts,_help_is_current,_ledger_counts_writes,_live_names_the_host_process,_pages,_pending_is_one_list,_readers,_readings_format,_roster_panel,_settings_write,_sse,_static,_writes,_browser}.py`，**15** 个文件 | `(Get-ChildItem tests/test_webui*.py).Count` |
| 已知边界 | 原始七层出处的 `draft/35` **没有这一层**（后加）；`draft/114` 记的是"九页 / 十条只读面 / 五条写端点"（**当次读数，未复跑**） | — |

### 0.9 官能轻重：`specs/<角色>.py::SPEC.emphasis` 是唯一真身

十项官能在每个角色上的轻重（`core` 主战 / `minor` 有但不主战 / `denied` 结构上不许）只在
`src/agentflow/specs/<角色>.py` 的 `SPEC.emphasis` 里写一次。同值的还有两份，**都不是真身**：
`agent_prompts.FACULTY_EMPHASIS` 是发布副本（`tests/test_agent_spec_reconciliation.py` 逐格
比对），`docs/ROLE-GUIDE.md` 是 `tools/write_system_docs.py` 的生成物。三处说法不一致时，
**以 `specs/` 为准**，改其余两处。

「手」这一档量的是「这一岗的主战场是不是自己动手产出」，**不是**「工具面上有几件
`write_local`」—— 官能档位与工具面件数是两根轴，不能拿来互相反推。E 与 L 是 `core`
（E 落实验与脚本、L 落 Lean 源码），H 是 `denied`（**数据面**写是结构禁止的；它自己侧那
四件登记的落库代理与簿记不在这一档里，见 §H.8），V 是 `minor`（产物是一份文件而不是一张表，
见 §V.8）。E / H / L 三家的档位本身没有不一致 —— 复跑：

```powershell
python -c "import sys;sys.path.insert(0,'src');from agentflow import agent_prompts as AP;from agentflow.specs import builtin_specs as B;sp=B();print({r:{k:(dict(sp[r].emphasis)[k],AP.FACULTY_EMPHASIS[r][k]) for k in sp[r].emphasis if dict(sp[r].emphasis)[k]!=AP.FACULTY_EMPHASIS[r][k]} for r in sp})"
```

每一格都是空字典 ⇒ 两处逐格相同。

---

## R0. 全局工具总表（130 个，逐条；Lean 关着时 127 个 —— 三件 `formal.*` 不装配）

> **本表是 §R0 的权威落点**，`tests/test_role_specs_complete.py` 逐行对账三列
> （`side_effect` / 审批 / `roles`）与实时注册表是否一致；工具名集合也必须**不重不漏**。
> `#` 列是**历史行号**（`paper_package` 退场、`search.walk_citations` 落地、以及第 61 号
> `verify.check_formal` 整条删除都刻意**不补位**：本文别处按行号引用过旧号，补位会让那些引用
> 静默指到别的工具上）⇒ `#` 不连续，行数以本表实际行数为准（不是最大的那个编号）。
>
> 第 61 号 `verify.check_formal` 已**整条删除**（不是把 `roles` 收成 `()`）：形式化入口归 L 的
> `formal.*`，桥接层只剩同名纯函数（`src/agentflow/tools/verify_tools.py` 顶部逐字记着这件事）。
> 这一行退场时没有补位 ⇒ 表里没有 61 号（第 9 / 11 / 15 / 16 号同理，都是退场的旧行）；
> 编号只增不补位 ⇒ 最大编号与行数差着"五个空号（9 / 11 / 15 / 16 / 61）再减一次重号"那么多。
> 那一处重号是 81 号被 `text.extract` 与 `conductor.status_report` 共用 —— 同样是"不补位"纪律
> 的产物，不是笔误的漏改（改它会挪动本文别处的旧引用）。
>
> **标题里的那两个数由 `tools/verify_role_specs.py --write` 现算重写**（Lean 开 / 关两档），
> 本表只负责"逐条"：新增一件工具要人写的就是**这里的一行** —— 条数、附录五格、LIVE-READINGS
> 的键值全部自动跟上（判据 `tests/test_role_specs_complete.py::test_adding_one_tool_costs_exactly_one_row`）。

| # | 工具 | summary | `side_effect` | 审批 | roles | 参数 | 返回结构 | 测试 | 已知问题 |
|---:|---|---|---|---|---|---|---|---|---|
| 1 | `attack.check_budget` | 检查攻坚预算是否完整、是否还允许再开一轮（四类键缺一不可） | `none` | 否 | F D G H | **budget**；depth, rounds_done | `{checked,complete,missing,allowed,reason,blocked_by}` | `test_agent_f.py` | INVENTORY 4.3(b)：`budget={"max_rounds":null}` 过校验 → `int(None)` `TypeError` |
| 2 | `attack.create_plan` | 为一个难题立项（预算四类键缺一不可，不完整就拒绝创建）；同 `problem_key` 已有未终结计划时不新建 | `write_local` | **是** | F | **problem**,**problem_key**；budget, depth, for_question_id, parent_plan_id, subgoals | `{created,plan_id,reason,plan?}` | `test_agent_f.py` | INVENTORY 4.3(b)：`PlanError`/`ValueError`/`StoreError` 逃逸成 `unexpected` |
| 3 | `attack.list_plans` | 列出全部攻坚计划（可按 `problem_key` 过滤） | `read` | 否 | F D G H | include_terminal, problem_key | `{checked,total,plans}` | `test_agent_f.py` | INVENTORY 4.5#13：handler 默认 `include_terminal=True`，显式传 `null` 被当 `False`（静默反转默认值） |
| 4 | `attack.pick_next_subgoal` | 按确定性次序选出下一个要推进的子目标（开始过的优先，卡住的最后） | `none` | 否 | F D G H | **subgoals** | `{picked,subgoal,reason}` | `test_agent_f.py` | INVENTORY 4.3(b)：`subgoals=null` 过校验 → `TypeError` |
| 5 | `attack.status` | 读一个攻坚计划的完整可读视图（子目标状态计数、预算余量、history 尾部） | `read` | 否 | F D G H | **plan_id** | `{checked,plan_id,status,rounds,subgoal_counts,history_tail,…,stale_blocked}` | `test_agent_f.py` | INVENTORY 4.3(c)：计划不存在时 `ok=True` + `checked=False`（**必须看 `checked` 而不是 `ok`**） |
| 6 | `attack.step` | 推进攻坚计划一轮：按 owner 分派（E 做实验/A 提检索/B 提重抽取；F 走它自己的推理、每轮交四件产物之一）；C/D 没有可自动调用的推理入口 ⇒ 落 `dead_end` 产物并记 `no_change`（步级读数，不是产物） | `write_local` | **是** | F | **plan_id** | `{plan_id,round,sid,action,outcome,status,budget_left,reason,budget_known,budget_reading}` | `test_agent_f.py` | INVENTORY 4.4：经 `_deploy_e` 跑 E 的脚本子进程（**声明里没有"执行进程"这一档**）；`budget_known`/`budget_reading` 是 P-09 的预算读数（读不到时 `status="unknown"` + `why`，**不据此否决**花钱） |
| 8 | `doc.build_document` | 写一行 documents 并渲染 markdown 到工作区内（逐条机械检查后再落库；`out_path` 越界即拒绝） | `write_local` | **是** | G | **kind**,**title**,**claims**；open_problems, out_path, sections | 落库后的 documents 行（12 个字段，含 `doc_id`/`markdown_path`/`content_sha256`/`revision`） | `test_agent_g.py` | INVENTORY 4.3(a)②：`citations:["lit:9999"]` 可通过全部闸门并落库（**引用存在性不核**）；4.3(b) `StoreError` 逃逸 |
| 9 | `doc.compose_claim` | 构造一条合规断言：`cross_check` 自动补"不构成证明"；无引用/否定未分类/过度声称在构造时就抛错 | `none` | 否 | G H D | **text**,**citations**,**evidence_kind**,**section**；claim_id, is_negative, negation_kind | 合规的 claim dict（含 `claim_id`/`disclaimer`/`revision_hash`/`scope_caveat`） | `test_agent_g.py` | INVENTORY 总表：三态位 **无**（据 INVENTORY，未在代码中核实） |
| 10 | `doc.list_documents` | 只读列举稿件（代号/类型/标题/状态/审校轮次/断言数与 markdown 路径） | `read` | 否 | G H D | kind, status | `{count,documents:[{doc_id,kind,title,status,review_rounds,claim_count,markdown_path}]}` | `test_agent_g.py` | INVENTORY 4.3(b)：`StoreError` 逃逸 |
| 11 | `doc.register_dependency` | 登记外部依赖（FC-23）：`status="closed"` 会先用真实数据核 `lit_id`/`experiment_id`；`dangling`/`external_unavailable` 必须写 `status_reason` | `write_local` | **是** | G | **used_by**,**kind**,**label**；page_range, quote, source_experiment_id, source_lit_id, status, status_reason | 落库后的 dependencies 行（含 `dep_id`/`status`/`source_claim_id`/`source_doc_id`） | `test_agent_g.py` | — |
| 12 | `doc.paper_compile` | 把 `<项目根>/out/package/main.tex`（**正文由智能体自己写**）编成 `main.pdf`，并写**框架自己产**的编译回执 `COMPILE-RECEIPT.json`；**不跑项目脚本**（LaTeX 引擎由框架直接起） | `write_local` | **是** | G | **project**；timeout_sec | `{tri,ok,reason,tex,pdf,engine,exit_codes,runs,pages,pdf_bytes,receipt_path,pdf_fresh,engine_stderr_tail,engine_stdout_tail,problems}`（`tri` ∈ `not_applicable` / `unknown` / `computed`） | `tests/test_papercompile.py` | **2026-10-13 重写**（业主裁定逐字「paper_package 里那些东西都是古早废案了，我们要智能体写文章」+ `draft/117`）：旧行跑项目里的 `code/compile_paper.py`，那条通道整条退场；`external=exec`（真的起 LaTeX 引擎）⇒ 审批列是；失败 kind ∈ `bad_project` / `paper_no_source` / `paper_compile_failed`；本机 MiKTeX 写完 PDF 却以 0xC0000409 退出 ⇒ 产物与退出码分两栏如实带回 |
| 13 | `doc.scan_claim` | 对一条断言做机械检查：有无引用、证据等级是否被夸大、否定是否分类 | `none` | 否 | G H D | **claim** | `{checked,claim_id,ok,findings,error_count,warning_count,checked_fields,decided,revision_hash,status_axis,undecided_reason}` | `test_agent_g.py` | INVENTORY 4.5#10：与 `review.scan_document` 重复检查**且已漂移** |
| 14 | `fs.delete` | 删除文件；删目录必须显式 `recursive=true`（且不允许删工作区根） | `write_local` | **是** | A B D E F G | **path**；recursive | `data`=是否真的删掉；`meta.found` 区分本来就没有 | `test_tools_table_fs.py` | — |
| 15 | `fs.edit` | 定点替换文件里的一段文本（`old_string`→`new_string`）：默认要求唯一匹配、可要求前置 `sha256` 一致、`new_string` 有上限 —— 整文件覆盖之外的唯一正路 | `write_local` | **是** | A B C D E F G **M**（§57：大文件只能靠它改；报告角色只能改自己登记过的那一份稿） | **path**,**old_string**,**new_string**；sha256, allow_multiple, note | `{path,sha256_before,sha256_after,replacements,bytes_before,bytes_after,note}` | `tests/test_tools_fs_edit.py` | — |
| 16 | `fs.list` | 列出工作区内某目录（或单个文件）的条目；`recursive=true` 时递归 | `read` | 否 | A B C D E F G H **L** **M**（§38） **V** | limit, path, recursive | `{entries:[{name,path,is_dir,is_file,is_symlink,size,mtime}],total,returned,truncated}` | **零提及** | INVENTORY 4.1：`limit`/`truncated` 分页逻辑无断言 |
| 17 | `fs.move` | 移动或重命名（目标已存在时拒绝，不静默覆盖） | `write_local` | **是** | A B D E F G | **src**,**dst** | `{src,dst}` | `test_tools_table_fs.py` | — |
| 18 | `fs.read` | 读文本文件；二进制与超限会如实说明（二进制直接拒绝，超限返回截断内容并标注） | `read` | 否 | A B C D E F G H **L** **M**（§38） **V** | **path**；max_bytes | `data`=文本；`meta` 给 `encoding`/`bytes_read`/`total_bytes`/`truncated`/`had_errors` | `test_tools_table_fs.py` | — |
| 19 | `fs.search` | 在工作区文本文件里按 ripgrep 风格正则搜内容，返回「文件:行号: 行内容」 | `read` | 否 | A B C D E F G H **L** **M**（§38） **V** | **pattern**；include, limit, path | `{matches:[{path,line,text}],lines,total,truncated,scanned,skipped}` | `test_tools_table_fs.py` | — |
| 20 | `fs.stat` | 查看路径的大小/类型/修改时间；文件另给 sha256 | `read` | 否 | A B C D E F G H **L** **M**（§38） **V** | **path** | `{path,exists,is_dir,is_file,is_symlink,size,mtime,sha256,link_target}` | `test_tools_table_fs.py` | — |
| 21 | `fs.write` | 写文本文件（原子落盘；默认不覆盖已有文件）；A/B 在 `manuscripts/<角色>/` 与旧落点 `reports/` 下拒 `f-proof-` / `b-proof-` / `e-proof-` / `e-num-` 四族 | `write_local` | **是** | A B C D E F G **M**（§38：主控自己交报告；报告角色只能写自己登记过的那一份稿） | **path**,**content**；overwrite | `{path,bytes,sha256,created}` | `test_tools_table_fs.py` | — |
| 22 | `graph.build` | 从 store 的三张表构建概念图索引，返回图规模摘要 | `read` | 否 | C D | （无） | `{concept_count,relation_count,pair_count,isolated_concepts,degree_top,…}` | `test_tools_graph_trace.py` | INVENTORY 总表：三态位 **无** |
| 23 | `graph.neighbors` | 返回某概念的邻居概念代号（升序）及其连接的度数信息；**邻居数有上限**，截断时如实报出 | `read` | 否 | C D | **concept_id**；max_neighbors | `{'concept_id','name','degree','total_neighbors','returned_neighbors','truncated','reasons','neighbors':[{'concept_id','name','relation_count','relation_ids'}]}` | `test_tools_graph_trace.py` / `test_tools_attack_graph_fixes.py` | ✅ **已修**（本轮）：原先 `neighbors` 是**不可截断的裸列表**，上下文预算的剪枝在它上面不生效（实测 300 邻居 = 27046 字符、`prune_tool_result` 后一条没少）。现在有界层在**工具层**（`max_neighbors` 默认 200），`RelationGraph.neighbors` **保持裸 list**（4 个调用点按 list 语义用它） |
| 24 | `graph.relations_between` | 返回同时包含两个概念的全部关系（按 `quote_verified`/`status`/信息量确定性排序） | `read` | 否 | C D | **a**,**b** | `{a,b,count,relations:[{relation_id,description,status,quote_verified,lit_id,page_range}]}` | `test_tools_graph_trace.py` | — |
| 25 | `graph.stats` | 返回当前图的统计摘要与热度前列（不重建索引；未建图时按需构建一次） | `read` | 否 | C D | top_n | `{…summary…,hot:[…]}` | `test_tools_graph_trace.py` | INVENTORY 6.4：`summary().degree_top` 取前 5 而 `hot` 用 `top_n`（**未判断是否有意**） |
| 26 | `manuscripts.list` | 列交接手稿（可按收件人/发件人过滤；默认最近 50 份） | `read` | 否 | A B C D E F G H **L** **V** | to, sender, limit | `{'count','items':[{id,sender,recipient,title,summary,path,created_at}]}` | `test_manuscript_handoff.py` | — |
| 27 | `manuscripts.read` | 按编号读一份交接手稿的全文（编号不存在时如实说没有，而不是返回空文本） | `read` | 否 | A B C D E F G H **L** **V** | **id** | `{'id','path','sender','to','summary','text','sha256','bytes','body','created_at','format','note','refs','sid','task_id'}` | `test_manuscript_handoff.py` | — |
| 28 | `manuscripts.submission_reading` | 读一份**证明稿**的提交状态（产出方 / 已签 / 已提交 / 时刻 / `via`）：E/F 的稿走收工自动提交、B 的稿走收录 | `read` | 否 | A B C D E F G H **L** **V** | manuscript, manuscript_id | `{'checked','manuscript','manuscript_id','producer_role','producer_code','state','submitted_at','via','signed','signed_sha','sign_sha','sign_at','token','task_id','task_role','problems','why'}` | `test_p1_seven_fixes.py` | — |
| 29 | `ocr.backends` | **真实探测** OCR 后端（easyocr / pytesseract / none）是否可用；探测阶段**不会**下载 easyocr 模型 | `write_local` | **是** | B | refresh | `backends[]` + `any_ocr_backend_available`/`selected_for_auto`/`verdict` | `test_tools_search_ocr.py` | ✅ **已修**：原先声明 `read`（= 不需审批）却在**工作区外 mkdir**（`~/.EasyOCR/model`）并起进程 ⇒ 改为 `write_local`（如实声明） |
| 30 | `ocr.detect_text_layer` | 判断 PDF 有没有文本层；无文本层时说明这是「无法校验」而不是「校验失败」 | `read` | 否 | B | **path** | `has_text_layer`/`pages`/`page_count`/`pages_with_text`/`chars`/`source_kind`/`reason`/`suggested_next`/`page_count_known`/`page_count_source`/`failed_pages` | `test_tools_search_ocr.py` | INVENTORY 4.3(b)：`page_count(p)` 在 `try` 之外，异常逃逸 |
| 31 | `ocr.run` | 对指定页（缺省全部页）做 OCR；`auto` 按 easyocr→pytesseract 选第一个可用者，都不可用时 **fail** 并给安装建议（绝不返回空文本假装成功） | `write_local` | **是** | B | **path**；backend, dpi, languages, max_pages, pages | `pages[]` + `backend`/`elapsed_s`/`warnings`/`truncated_pages`/`total_chars` | `test_tools_search_ocr.py` | ✅ **已修两次**：原先声明 `read`，实际 easyocr 首次用**下载 ~100MB 模型** ⇒ 先改为遗留取值 `network`；B3 收官把它迁到两根轴上的确定值 —— `write_local`（下模型 + mkdir 模型目录 ⇒ 写我们拥有的东西）+ `declared_external="egress"`（真的下） |
| 32 | `research.list_gaps` | 列出研究问题台账（D 的工作台）。按 `priority`（high>medium>low）、`question_id` 稳定排序 | `read` | 否 | D | limit, status | `{questions:[…],count}`；每题带 `waiting_request_ids` | `test_agent_d.py` | — |
| 33 | `research.poll_waiting` | 复查等待中的查询请求：每条请求是否结束？其 `result_lit_ids` 是否都已被 B 消化？ | `read` | 否 | D | （无） | `{ready,waiting,counts}` | `test_agent_d.py` | — |
| 34 | `research.set_status` | 改研究问题的状态（按 schema 状态机校验，非法迁移与非法状态一律 fail） | `write_local` | **是** | D | **question_id**,**status**；notes | `{question_id,from,to,waiting_request_ids}` | `test_agent_d.py` | — |
| 35 | `research.submit_gap` | 把某研究问题的知识缺口提交给 A（在 `search_requests` 建一行，并把 `request_id` 追加进该问题的等待集） | `write_local` | **是** | D | **question_id**,**topic**,**mode**；description | `{request_id,question_id,duplicated,waiting_request_ids}` | `test_agent_d.py` | INVENTORY 4.7①：与 `table_tools._next_request_id` 的 `r-NNNN` 策略不同（**max+1 且无上限保护**） |
| 36 | `research.write_note` | 向某研究问题追加一条研究笔记（追加而非覆盖，保留研究过程） | `write_local` | **是** | D | **question_id**,**note** | `{question_id,notes_length,appended}` | `test_agent_d.py` | — |
| 37 | `review.list_findings` | 只读列举审校发现（可按稿件/状态/级别过滤），含每条发现的 `evidence` | `read` | 否 | H G D | doc_id, level, status | `{count,findings:[{finding_id,doc_id,kind,level,target,message,evidence,status}]}` | `test_agent_h.py` | INVENTORY 4.3(b)：`StoreError` 逃逸 |
| 38 | `review.review_document` | 落审校发现（写 `review_findings` 并改 `documents.status`）—— 业主裁定「方案 1」后**对 H 可见**（写面钉死在 `READONLY_CALL_EXCEPTIONS`） | `write_local` | **是** | H | doc_id | — |
| 39 | `review.verify_fixes` | 复审：重跑检查判 fixed / 仍 open（写 `review_findings` 与 `documents.status`） | `write_local` | **是** | H | doc_id | — |
| 40 | `review.report` | 产出完整审校报告（markdown 落盘，不碰任何数据表） | `write_local` | **是** | H | doc_id | — |
| 41 | `review.scan_document` | 对一份稿件做全量机械审校（引用/证据等级/否定分类/依赖闭合），每条发现都带 `evidence` | `none` | 否 | H G D | **doc**；dependencies | `{checked,doc_id,findings,error_count,warning_count,info_count,verdict,dep_check,reason,coverage,semantic_check}` | `test_agent_h.py` | INVENTORY 4.3(a)①：**依赖闭合没查却给出 `verdict="accepted"`**（`dep_check.checked=False` 与 `verdict` 矛盾）；4.5#10 与 `doc.scan_claim` 重复且漂移 |
| 42 | `search.dedup_check` | **不联网**：按三级硬键说明"这条会不会被判成已有的某篇"，并给出会命中的键 | `read` | 否 | A | **title**；doi, year | `would_be_duplicate`/`matched_key`/`keys`/`existing`/`near_misses` | `test_agent_a*.py` | INVENTORY 4.3(a)③：`_literature_rows` 的 `except Exception: return []` 静默报"不是重复"（**与 `store is None` 的严格 fail-closed 相反**） |
| 43 | `search.ingest_local` | **不联网**：把一个本地目录里的书登记进书架（按 sha256 幂等；dry_run 只算不写）。provenance 如实写「由 agent-A 登记」 | `write_local` | **是** | A | **books_dir**；pattern, limit, max_bytes, dry_run | `{root,dry_run,limit,books,count,counts,ingested,already_present,unreadable,skipped,provenance}` | `tests/test_search_offline.py` | **本轮新增**（§191）；借「人直接提供」会写出假 provenance，此工具明确写 `submitted_by=unknown` |
| 44 | `search.download` | 把候选的 `pdf_url` 下到工作区 `downloads/`（不覆盖同名文件） | `write_local` | **是** | A | **url**；hint, max_bytes | `ok`/`bytes`/`sha256`/`path`/`rel_path`/`filename`/`http_status`/`content_warning`/`warnings` | **零提及** | B3 收官：遗留取值 `network` ⇒ `write_local`（它下到 `downloads/`，**写我们拥有的东西** —— 这正是旧词表丢掉的那个事实）+ `declared_external="egress"`。INVENTORY 4.1：离线套件零断言 |
| 45 | `search.literature` | 按 topic/mode 检索文献候选；每条候选都带 `dedup_key` 与 `is_new`。`mode=precise` 时必须给 `description` | `read` | **是** | A | **topic**；description, limit, mode, provider | `candidates[]` + 计数与 `diagnostics` | `test_tools_search_ocr.py` | B3 收官：遗留取值 `network` ⇒ `read` + `declared_external="egress"`。INVENTORY 4.2：`providers.py` 8 个联网用例默认 deselect |
| 46 | `search.local` | **不联网**：在本地书架的全文里按主题取**最相关的一页**与逐字摘录（带 `lit_id`/页码/`score`） | `read` | 否 | A C H | **query**；limit, max_chars, lit_id, max_books | `{query,searched,count,candidates,scanned,skipped_no_file,unreadable,no_text_layer,hits,elapsed_s,note}`（`hits[]` 每项含 `lit_id/title/path/sha256_12/page/excerpt/pages/score`） | `test_search_offline.py` | **本轮新增**（`draft/28` §187）；`skipped_no_file` / `unreadable` / `no_text_layer` 三个『这一本没查到』的理由分开报；没有跨进程正文缓存 |
| 47 | `search.providers` | 列出可用检索源，并**真实探测**各自是否可用（`ABFLOW_SKIP_NETWORK=1` 时标为未探测而不是猜） | `read` | **是** | A | （无） | `providers[]` + `available`/`unavailable`/`unverified` 三个名单 | `test_tools_search_ocr.py` | ✅ **已修两次**：原先声明 `read`（= **不需要审批**）却**发真实 HTTP 请求** ⇒ 先改为遗留取值 `network`；B3 收官迁到两根轴上的确定值 —— `read`（不写我们的东西）+ `declared_external="egress"`（真的发出去）。审批面在当前环境下不变（沙箱未声明 ⇒ `external != "none"` 仍要签字） |
| 48 | `search.register` | 登记一条文献（`processed=false`）：先判重，命中则复用既有 `lit_id`；未命中则 `alloc_id('lit')` 并把文件收编进 `library/<lit_id>/` | `write_local` | **是** | A | **title**,**type_code**,**summary**；doi, path, request_id, year | `created`/`lit_id`/`path`/`dedup_key`/`download` | **零提及** | INVENTORY 4.1：**副作用最大、覆盖最少**；4.3(b) `row.validate()` 未包 guard，`ValueError` 逃逸 |
| 49 | `search.shelf` | **不联网**：列出库里全文在盘上的文献（本地书架），`origin` 分 `local_ingest`/`downloaded` 两档 | `read` | 否 | A C H | limit, lit_id | `{count,rows_total,have_path,missing_files,local_ingest,downloaded,truncated,books,note}` | `test_search_offline.py` | **本轮新增**（§187）；`pages` 对网络下载进来的行是 `null`（下载时没记页数） |
| 50 | `search.walk_citations` | 由一篇**已登记**的文献出发走一步引文图（`backward`=它引了谁 / `forward`=谁引了它）；**刻意不按热度排序** | `read` | **是** | A | **lit_id**；direction, limit | `{lit_id,doi,openalex_id,direction,count,candidates,note}` | `test_walk_citations.py` | 2026-10-15 新增（业主裁定「引文图是用新动作的方式落」）；**审批**：声明 `read`（不写我们的东西）＋ `external="egress"`（真的发出去）⇒ 与 `search.providers` 同一条口径，**要签字**；候选**不带判重标注**（不复制判重实现），登记走 `search.dedup_check`/`search.register`；出网在 provider 对象的方法里 ⇒ `walk_citations` 已补进 `scripts/lint_rules.py` 的 `_R010_NETWORK_MARKERS`（R010-b 与 R010-c 两个方向都盖住） |
| 51 | `table.count` | 统计行数（可用 `filter` 做等值过滤） | `read` | 否 | A B C D E F G H **L** **V** | **table**；filter | `data`=整数行数 | **零提及** | INVENTORY 4.1：docstring 承诺「计数不该受 `limit` 影响」，**这个不变量没被测** |
| 52 | `table.create` | 新建一行：自动分配主键（`search_requests` 用 `r-NNNN`），校验通过才落盘，返回新 ID | `write_local` | **是** | A B D E F G | **table**,**row** | `data`=新主键**字符串**；`meta.row` 是实际落盘的整行 | `test_tools_table_fs.py` | INVENTORY 4.7①：`_next_request_id` 取**最小可用号**（与 `research_tools` 的 max+1 冲突） |
| 53 | `table.delete` | 删除一行；被引用的 `statements`/`literature` 会被拒绝并列出引用者 | `write_local` | **是** | A B D E F G | **table**,**id** | `data`=是否真的删掉；`meta.references` 列出引用者 | `test_tools_table_fs.py` | — |
| 54 | `table.get` | 按主键取一行；不存在时返回 `ok=True` 且 `data=None`（用 `meta.found=False` 说明） | `read` | 否 | A B C D E F G H **L** **V** | **table**,**id** | `data`=行对象或 `None`；`meta.found` | `test_tools_table_fs.py` | — |
| 55 | `table.list` | 列出某张表的行（支持等值过滤与分页），并给出过滤后的总数 | `read` | 否 | A B C D E F G H **L** **V** | **table**；filter, limit, offset | `{rows,total,returned,limit,offset,table}` | **零提及** | INVENTORY 4.1：`total` 是**过滤后**总数，是分页正确性的唯一依据，**没有一条断言** |
| 56 | `table.schema` | 返回表的字段名/类型/是否必填/默认值，以及全部受控词表 | `read` | 否 | A B C D E F G H **L** **V** | （无） | `{tables:{表名:{fields,primary_key,vocabularies}},vocabularies}` | **零提及** | INVENTORY 4.1：反射出全部受控词表，**是 LLM 写参数的唯一依据**；4.5#9 `L3_STATUSES` 声称受控词表但无成员校验 |
| 57 | `table.search` | 子串匹配；statements 按内容面（label/statement_full），其余按全部标量字符串字段 | `read` | 否 | A B C D E F G H **L** **V** | **table**,**query**；fields, limit | `{rows,total,matched_fields:{主键:[命中的字段]}}` | **零提及** | INVENTORY 4.1：`truncated` 语义无断言（旧文案那半句 `casefold()` 承诺已在 2026-11-09 的两把尺统一里换成真口径） |
| 58 | `table.update` | 部分更新一行：只覆盖 `patch` 里给出的字段，其余字段（含诊断字段）原样保留；不允许改主键 | `write_local` | **是** | A B D E F G | **table**,**id**,**patch** | `data`=主键；`meta.row` 是合并后实际落盘的整行 | `test_tools_table_fs.py` | — |
| 59 | `trace.chain` | 把一条关系代号链的每一步表述串起来（D 写报告可直接引用），缺号如实列出 | `read` | 否 | C D | **relation_ids** | `{level:'chain',relation_ids,steps,chain_text,missing}` | `test_tools_graph_trace.py` | INVENTORY 4.3(a)④：无 store/无 graph 时**静默返回 `ok` + `step_count=0`**（唯一一个"成功"的静默空结果）；4.5#4 `returns=` 与 6 条错误分支不符 |
| 60 | `trace.concept` | L2 溯源：由概念代号取回定义 + 它参与的全部关系的表述（不下钻文献正文） | `read` | 否 | C D | **concept_id**；with_relations | `{level:'L2',concept,relation_count,relations,contains_fulltext:false}` | `test_tools_graph_trace.py` | INVENTORY 4.3(a)⑤：空图回退把「没查」报成「查了、没有」 |
| 61 | `trace.literature` | L3 溯源（按需、贵）：文献元数据 + 本地文件是否存在 + 正文片段；无文本层会如实报告而不是返回空串 | `read` | 否 | C D | **lit_id**；max_chars, pages | `{level:'L3',status,file_exists,has_text_layer,pages_returned,text,truncated,source_kind,abs_path,chars_returned,encoding,page_count}` | `test_tools_graph_trace.py` | INVENTORY 4.3(a)⑥：`store=None` 时**诚实的 fail 被前置检查遮蔽**；4.5#4 六条错误分支缺 `pages_returned`/`truncated` |
| 62 | `trace.relation` | L1 溯源：由关系代号取回引文/描述/陈述/页码/状态/引文校验三态，并翻译概念名、附文献元数据 | `read` | 否 | C D | **relation_id** | `{level:'L1',relation_id,quote,description,statement,page_range,status,quote_verified,concepts,literature}` | `test_tools_graph_trace.py` | INVENTORY 4.5#7：`returns=` 少列 2 个实际键，且多一个写死的 `contains_fulltext: False`（**看起来像检查结论**） |
| 63 | `verify.code_hash` | 计算工作区内一个脚本文件的 sha256（前 16 位），用于实验记录的可复现性绑定 | `read` | 否 | E F G H | **path** | `{path,code_hash}` | `test_agent_e.py` | INVENTORY 4.3(b)：`open()` 的 `OSError`/`PermissionError` 逃逸 |
| 64 | `verify.detect_verifier` | 探测环境里可用的证明检查器（Lean/Coq/Isabelle）。返回的是事实，不是猜测 | `read` | 否 | F G H | （无） | `{'checked','available','available_names','reason','probe_errors','looked_in','sources'}` | `test_agent_e.py` | ✅ **已修**：原先声明 `none` 却 `shutil.which` + `subprocess.run` ⇒ 改为 `read`；`checked` 不再硬编码 `True`（探测失败 ⇒ `False` + `probe_errors`）；`returns=` 补齐（**注意** `read` 与 `none` **都不需审批**，所以这次修正不影响审批面，只影响"审计口径"） |
| 65 | `verify.evidence_for` | 查一条命题（`claim_key`）或一个研究问题（`for_question_id`）已有的实验证据。两个参数都不给 ⇒ `checked=False` | `read` | 否 | E F G H | claim_key, for_question_id | `{checked,experiments,best_evidence_kind,proved,reason}` | `test_agent_e.py` | INVENTORY 4.3(b)：`StoreError` 逃逸；4.7⑪ 排序键与 `list_experiments` 逐字重复 |
| 66 | `verify.list_experiments` | 按登记顺序列出实验记录（只读）：没有它就无法回答"这件事到底做过没有" | `read` | 否 | E F G H | claim_key, limit | `{checked,total,returned,truncated,experiments}` | `test_agent_e.py` | 同上 4.7⑪ |
| 67 | `verify.run_experiment` | 在独立进程里跑一个工作区内的脚本并登记一条 Experiment 行。脚本自报 `evidence_kind='proof'` 会被**降级**为 `cross_check`；崩溃一律记 `inconclusive` | `write_local` | **是** | E F G | **claim**,**claim_key**,**script_path**；for_question_id, method, params, timeout | `{experiment_id,recorded,result,evidence_kind,negation_kind,exit_code,reason,code_hash,runtime_sec,notes}` | `test_agent_e.py` | INVENTORY 4.4：跑工作区脚本子进程，**子进程继承完整环境（可联网）**；4.3(b) `ExperimentError`/`ValueError` 全部逃逸；4.5#8 `returns=` 漏 FC-10 的 `count`/`result_counts`/`negation_counts` |
| 68 | `verify.verify_proof` | 把一份证明按写成后的样子整体重读一遍（V 的唯一主动作）：三态结论 + 每条问题指到步号，并写一行 `verifications/<命题号>.jsonl`。`side_effect=write_local` 是据实的（2026-11-05 改真）：V 不写任何**数据表**，但它写**自己维护的凭据台账**（`verifications/<命题号>.jsonl`，工作区文件）与它颁的签（`out/vsigns/*.json`、收方秘书落回送审手稿的签块）—— 三者都是工作区写。V 仍拿得到它，走 `tools/base.py::READONLY_CALL_EXCEPTIONS["V"]` 的逐条例外 | `write_local` | **是** | V | **statement_id**,**proof_text**；readonly_facts | `{'checked','statement_id','verification_id','verdict','defect_step','findings','unresolved_errors','proof_sha256','proof_chars','signed_bit3','reviewed_by','bits','ledger','reason','detail'}`（三条返回路径键集合相同；`checked=False` = 没查成：`reason ∈ judge_not_wired / unparsable / no_proof_text / bad_statement_id` —— 此时**不落台账行**，绝不拿「看不出来」冒充「审过了」） | `test_verifier_role.py` | **本轮新增**（F-02，`draft/54` §1.1）；2026-11-05 改真：这条工具写的是 V **自己维护的那张表**（凭据台账）与签的侧文件，所以 `side_effect=write_local`；它能留在 V 的面上是 `READONLY_CALL_EXCEPTIONS["V"]` 的逐条例外，不是「只读角色不能有副作用」。只读约束的是**不能改别人的东西**（判据 `tests/test_v_writes_only_its_own_ledger.py`） |
| 69 | `verify.list_verifications` | 列验证台账（只读，可按命题过滤）：没有它就无法回答『这份证明到底审过没有』 | `read` | 否 | V | statement_id, limit | `{'checked','total','items','problems','truncated','reason'}`（`problems` 是坏行说明 —— 照实列出，不静默跳过） | `test_verifier_role.py` | **本轮新增**（F-02）：`limit=None` 是全量、`limit=0` 是零条（`out[-0:]` 那个"零条 == 全量"的运算符巧合已修，见 `verifications.list_verifications` 的 docstring） |
| 70 | `verify.read_proof` | 按命题号读回被审的那份证明全文 + 它的 sha256 + 最近一次结论（只读） | `read` | 否 | V | **statement_id** | `{'checked','statement_id','proof_text','source','sha256','proof_chars','verifications','last_verdict','last_verification_id','problems','reason'}`（三条返回路径键集合相同；`source` 为空 = 台账里没有这个命题的证明全文） | `test_verifier_role.py` | **本轮新增**（F-02）："没读到"由 `source` 与 `reason` 说出，不靠少给键来表达（三态纪律） |
| 70.1 | `verify.cited_surface` | 列出一份证明手稿引到的命题（号 / 标签 / 命题正文一行 / 等级 / F 在依赖行里的原话），且不含任何证明全文：被引面由它的 `## 依赖` 段与 `## 证明` 里的 `stmt:` 引用现读；读不到 ⇒ `checked=False` + `why` | `read` | 否 | V | **proof_manuscript** | `{'checked','proof_manuscript','surface','surface_n','not_in_ledger','why','problems'}`；`surface[]` 每项五键 `{stmt_id,label,statement_text,grade,dep_quote}` | `tests/test_v_cited_surface_and_grade.py` | 2026-11-28 新增（审计 `temp/audit-ghv/REPORT.md` §2.3 的 ②）：p341 的「其它命题只读被引面」在工具面上没有落点（`fs.read` 只吃路径；`table.get` 取整行、带 `proof_text`，真机 4266 B / 34 键）⇒ 按工具面补这一件。等级按五位现算（`depsection.statement_grade`），与 `table.get` 的 `grade` 派生列同源 |
| 70.2 | `verify.void_experiment` | 撤销一行实验：只给实验行与一句为什么，五格留痕（谁 / 何时 / 64 位 sha / 理由 / 码）由框架现算；不要用 `table.update` 手填 | `write_local` | **是** | E | **experiment_id**,**why**；reason_code, replaced_by_experiment_id | `{'experiment_id','status','void_reason_code','void_reason','voided_code_to','voided_at','voided_by','reason'}`；失败时 `data=None`，`meta.kind=void_refused` 并给拒信 | `tests/test_e_voids_experiment_through_its_own_write_path.py` | 2026-12-09 新增（`13090cd6`）：E 撤销专用写口，五格现算、理由码分档、sha 统一 64 位的一支笔；转写不进 `table.update` |
| 71 | `conductor.summon` | 派活：召唤某角色做某动作；闸门在主控内部（允许的边 / 动作表 / 参数接缝 / 四类上限 / 预算），被拒也落台账并给 `refusal_reason` | `write_local` | **是** | M | **target_role**,**action**,params,input_key | `{task_id,role,action,status,outcome,refusal_reason,detail,error,tokens,usd,depth,elapsed_sec,children,checked}` | `tests/test_conductor_tools.py` | 形参刻意不叫 `role`/`name`：那是 `ToolRegistry.call` 自己的形参（撞名会让调用方身份被当成目标角色） |
| 72 | `conductor.ledger` | 看台账四个视图：tree / stats / issues / verify（给主控判断用的事实，不含建议） | `read` | 否 | M | view,root_task_id | `{view,rows,stats,issues,verify,task_count}` | `tests/test_conductor_tools.py` | 无 |
| 73 | `conductor.stop` | 优雅停止：不再新开任务 → 等在飞收尾（有界）→ 给剩下的合成终态（不留僵尸、结果记未知、不自动重试）→ 落续跑简报；幂等（第二次不改第一次的理由） | `write_local` | **是** | M | reason,drain_sec | `{reason,reason_mapped_from,detail,inflight_at_stop,drained_sec,disposed,resume_brief,verify,…,blocked_remaining}` | `tests/test_conductor_tools.py` | `reason` 回报**首次生效**的那个（FC-20 终态先到先得） |
| 74 | `conductor.resume_brief` | 读上一次优雅停止留下的续跑简报（做了什么 / 剩什么 / 从哪继续）；没有简报时如实说没有，未终态行逐条报出（不自动续跑） | `read` | 否 | M | （无） | `{present,brief,unfinished_now,path}` | `tests/test_conductor_tools.py` | 简报是工作区根下的文件，不是领域表 |
| 75 | `conductor.cancel` | 硬取消（协作式）：立刻置共享停止信号，不等在飞收尾；与 `conductor.stop` 的区别是 stop 先尝试收尾 | `write_local` | **是** | M | reason,detail | `{reason,reason_mapped_from,detail,inflight}` | `tests/test_conductor_tools.py` | 无 |
| 76 | `conductor.acceptance` | 只读：读某个项目的验收表（默认 `out/package/ACCEPTANCE.md`），逐行解析出 P1–P11 的判据名 / 结论 / 读数 —— 交付说明必须逐条与它对齐 | `read` | 否 | M | project_dir, rel_path | `{found,path,title,conclusion,rows,row_count,ok_count,not_ok_count,problems,documents}`（`rows[]` 每项 `{id,name,ok,reading}`）| `tests/test_paper_pack.py` | **本轮新增**（`draft/28` §189）；解析不出来时 `rows` 空而 `problems` 非空（空表 ≠ 解析失败） |
| 77 | `conductor.ensure_project` | 冷/热/初始化由主控决定：给 start=auto / cold / warm，返回四态与最终 mode。初始化只有一条算法（扫一遍 → 重名则确认 → 只补缺）：auto 落到已有目录时，盘上没有重名就静默补缺、有重名先提醒（未确认/答「有问题」⇒ 零写入退出）；cold 才要求落点不存在；warm 必须已有系统文件。已存在的一律不覆盖、不改写（绝不替人删） | `write_local` | **是** | M | project_name,start,books_dir,books_limit | `{name,path,mode,requested,state,why,created,ingested}` | `tests/test_conductor_tools.py` | 无 |
| 78 | `conductor.state` | 只读状态视图：各表计数 + 猜想按状态计数（有这张表时）+ 台账规模 | `read` | 否 | M | （无） | `{root,tables,conjectures,tasks}` | `tests/test_conductor_tools.py` | 表读不了记 -1，不编 0 |
| 79 | `conductor.role_spec` | 某角色的动作与各自参数、以及它今天有哪些工具（派活前确认「这个角色能不能做这件事」；与 `capabilities` 同源） | `read` | 否 | M | role_name | `{role,actions,tools,summonable,duty,boundary,policy,signature_error,deliverable,stance}` | `tests/test_conductor_tools.py` | 无 |
| 80 | `conductor.summon_many` | 一次派**一批**活并真的并发：按写集分波（`policy.waves_of`），同波用线程池跑（上限 `max_concurrency`；缺省 `None` = 不设限）。同角色要多实例时给每个 target 一个不同的 `instance`（同角色不同实例允许同波并发）；返回里带 `waves` / `concurrent_peak` —— "到底并发了没有"看这两个数 | `write_local` | **是** | M | **targets**,why | `{count,ok_count,refused_count,failed_count,waves,max_wave,concurrent_peak,elapsed_sec,why,results}`（`results[]` 每项 `{role,action,instance,task_id,status,outcome,refusal_reason,detail,error,tokens,usd,elapsed_sec,checked,children}`） | `tests/test_conductor_tools.py` | **本轮新增**（`draft/28` §198）：并发引擎 `run_plan`/`run_waves` 早就有，但生产路径上零调用 ⇒ 主控只能一次派一个、同角色多实例被角色级写集排成 N 波串行 |
| 81 | `conductor.closing` | 只读：跑**收工门**（`closing.DEFAULT_CHECKS` 的 **8 格**：`contradictions` / `load_bearing` / `delivery` / `user_pending` / `substance` / `acceptance` / `artifact_ledger` / `literature_pending`）。**`paper` 不在门里**：出不出论文由 M 判断时机（2026-11-14 裁定），它只落 `readings.delivery.bodies.paper`（`receipt_matches_tex`；不进 `status`）；`literature_pending` 是 2026-11-16 Q1 加的第 8 格（待入库列表还有 `pending`、或当前委托提交后没清表 ⇒ 拦）。**每条各自一个五态读数（`pass` / `fail` / `unknown` / `na` / `blocked_pending_fix`），`unknown` 不是通过；`blocked_pending_fix` 是查过了、有没修完的缺陷义务（带义务号与下一步），与 `fail` 同组（exit 1），不是 `unknown`；`can_close` 只在 8 格没有 `fail` / `unknown` / `blocked_pending_fix` 等条件成立时为真**。`final` 之前必须在本趟（这一次进程 / 续跑）成功调用过它；调用账只在本趟内存里，`--resume` / 重启清零（`closing_not_run_before_final`） | `read` | 否 | M | project_dir,report_path | `{can_close,status,failed,unknowns,findings,readings,summary}`；`status` 的键是 8 格检查、值是五态之一；`findings[]` 每项 `{check,code,level,detail}` | `tests/test_closing_gate.py` | **本轮新增**（`draft/37` §16 P3）：判据本体在 `agentflow/closing.py`，工具与 CLI（`agentflow closing`）都调**同一个**函数；不给 `project_dir` 时验收那格是"没查成"；`delivery` 那一格要的是会话身份（`report_path` 只是可选本体里的一件） |
| 82 | `text.extract` | **A 负责把一篇 PDF 转成纯文字稿入库**（业主口径）：读 PDF 自带的文字层、页间插 `===== page N =====`、写 `library/<编号>.txt`；**原 PDF 原样保留**；写盘前核质量（NUL/替换字符/控制字符占比超标 ⇒ kind=garbled_text，**不写盘**）；纯文本文件直通入库（幂等） | `write_local` | **是** | A | lit_id 或 path | out_dir, pages, max_pages |
| 83 | `conductor.status_report` | 读现状并落盘：收**项目状态报告**（`draft/39` §4）——四类读数（逐表计数与最近几条 / 交接账本（含模型填 vs 框架派生）/ 在飞与卡点 / 拒绝与插话）并落 `out/report/STATUS-<ts>.{md,json}`。**旁路观测**：零模型调用、不停任何人的循环（用户侧入口是 `agentflow status-report`；入口②就是本工具） | `write_local` | 是 | M | since,out_dir | `{ok,md,json,tables,manuscripts,in_flight,attack_rounds,interjections,next_steps,note}` | `tests/test_status_report.py` | **本轮新增**（`draft/39` §4）：实现在 `agentflow/statusreport.py`，两个入口共用同一份 `collect()`；它存在的理由是「问 M 一句」会让 M 停下来等人（与「不打断协作」相反）。2026-11-10：`side_effect` 由 `read` 改 `write_local`（它落两份报告文件，与 `review.report` 同类） |
| 84 | `conductor.board` | 只读：板上还挂着什么（工作项 + 它走到哪一档 + 谁读的）。一行 = 一个工作项（`tasks` 里 `kind` 非空的行）；`expects=ack` 的项只要收件人确认读过就算完，`expects=work` 的项要交付才算完。不含建议，也不替你决定要不要重派 | `read` | 否 | M | limit | `{checked,open_items,open_count,readings}`（**读不成 ⇒ 报错**，不回一个空板：`checked=False` 是"没查成"、`open_count==0` 才是"板上没事"，折平就是本仓最忌的形态） | `tests/test_board_items.py`、`tests/test_conductor_tools.py` | **本轮新增**（业主 2026-10-08 裁 A1=甲、T16）：A–H 的那一半在 `manuscript_tools`（`manuscripts.items` / `manuscripts.ack`）—— M 不进 `manuscripts.*` 是既有判据钉着的（`test_m_tool_surface_is_orchestration_only`） |
| 86 | `analysis.register_report` | C 的**产出登记通道**（业主 2026-10-18：「只读角色的产出要能进台账」）：把这一趟 C 自己算出来的图读数 / 结构洞 / 候选缺口落成 `analysis_reports` 一行（复用 `agent_c._support.AnalysisReport.persist` —— 存盘顺序、号段、文件名规则都还是那一份实现）。只写这张表：`claims` / `literature` / `relations` 零写入点 | `write_local` | **是** | C | kind, summary, markdown；request, payload, params, warnings | `{checked,report_id,markdown_path,kind,summary,created_by}` | `tests/test_readonly_output_channel.py` | 根因读数（`projects/mp3` 末节第 5 条）：`analysis_reports` = 0，而 C 的图读数只活在回复与手稿里；同趟 run 记录（`projects/mp3/runs/C-20261018-201536-001.json`）里它两次尝试 `gaps` / `handle` 都拿到「没有名为 … 的工具」⇒ 它必须在**只读角色的例外表**（`READONLY_CALL_EXCEPTIONS["C"]`）里，否则 `_role_surface` 会把写工具整类剥掉 |
| 87 | `review.record_finding` | H 把**自己读出来的**那一条发现落成 `review_findings` 行（机械扫描 `review_document` 覆盖不到的那一类）；不改 `documents.status`、不碰知识表；去重键仍是 `(kind,target,message)`（与 `review_document` 同一份） | `write_local` | **是** | H | doc_id, kind, target, message, evidence；level, axis, suggestion, round_no, verbatim_quote, line, line_unavailable_reason | `{checked,created,duplicate_skipped,finding_id,doc_id,kind,level,round,status}` | `tests/test_readonly_output_channel.py` | 与 `review_document` 的分工：后者落机器算得出的那批，这一件落角色自己读出来的那一条（「G8 回执没给退出码」「正文引用的材料盘上没有」）；`evidence` 必填且非空 —— 审校者的判断也要有依据 |
| 88 | `lit.stage_add` | 把广搜结果**追加**进本次委托的待新增列表（一次任意条，超过 10 条也允许）：槽位号自动分配、只增不复用；入库是另一件事（`lit.admit_all`） | `write_local` | **是** | A | **request_id**,**entries**；batch | `{request_id,batch,count,staged}`；失败：`ok=False` + `kind`（no_store / no_delegation / bad_delegation / empty_batch / bad_batch / bad_entry / store_error） | `tests/test_search_tools_stage_admit.py` | 2026-10-20 新增（业主裁定「方案 1」的**待新增列表**：候选先进列表、逐条筛，筛完才迁进 `literature`） |
| 89 | `lit.stage_list` | 查待新增列表：默认**只看当前委托**（列表按委托重置）；status 五态（pending / withdrawn / rejected / admitted / cleared），**撤掉的空槽位照样在列表里并带理由** | `read` | 否 | A | request_id, batch, status | `{request_id,current_request_id,batch,status,count,counts,gaps,rows,total_all_delegations,note}`（`counts` 是五个状态的计数） | `tests/test_search_tools_stage_admit.py` | 同上；`request_id="*"` 是"全部委托"，不给就是当前委托 |
| 90 | `lit.stage_withdraw` | 撤掉某一槽：**序号不变、不物理删除**，写受控理由码（`withdrawn_by_reviewer`）+ 一句说明；撤掉后可再 `stage_add` 补位（新条进**新**序号） | `write_local` | **是** | A | **slot**,**reason_code**；note | `{slot,status,reason_code,reason,title,request_id,batch}`；失败 `kind`（no_store / bad_reason_code / unknown_slot / not_pending / store_error） | `tests/test_search_tools_stage_admit.py` | 同上；"撤掉"与"拒收"是两条通道（`lit.stage_reject` 是审完内容后拒收） |
| 91 | `lit.stage_reject` | 审内容后**拒收**某一槽：写受控理由码（`rejected_off_topic` / `rejected_low_quality` / `overlap_without_new_content` / `duplicate_doi`）+ 一句说明；行保留、不物理删除 | `write_local` | **是** | A | **slot**,**reason_code**；note | `{slot,status,reason_code,reason,title,request_id,batch}`；失败 `kind` 同 `lit.stage_withdraw` | `tests/test_search_tools_stage_admit.py` | 同上 |
| 92 | `lit.overlap_check` | **不联网**：这一条与本地库重叠多少？DOI 完全相同 ⇒ 视为重复；否则标题词集 Jaccard（阈值 0.60）≥ 阈值 ⇒ 必须给 `new_content` 才许入库 | `read` | 否 | A | **title**；doi | `{title,doi,checked,duplicate,overlap_score,overlap_kind,overlap_with,requires_new_content,reason}`；失败 `ok=False` + `kind` + `checked=False`（**重叠没查**，不是「没有重叠」） | `tests/test_search_tools_stage_admit.py` | 同上；三态口径与 `search.dedup_check` 逐字一致（`checked` 是"查没查"，不是"重不重"） |
| 93 | `lit.admit` | 正式入库（逐条）：条数上限（单次 ≤10、单委托累计 ≤10）与重叠检查都过了才走现有登记路径；超限**整笔拒绝**。**不清空列表**（清空属于 `lit.admit_all`） | `write_local` | **是** | A | slots, items；request_id, batch, new_content, overlap_ok | `{ok,kind,whole_call_refused,reason,request_id,batch,call_size,call_limit,delegation_admitted,delegation_limit,admitted,refused,cleared,registered,report,report_path}` | `tests/test_search_tools_stage_admit.py` | 同上；"整笔拒绝"与"逐条拒收"是两个读数（`whole_call_refused` vs `refused[]`） |
| 94 | `lit.admit_all` | **一键迁移**：本委托待审且过筛（重叠检查）的行一次性迁进 `literature`（≤10 条），然后结算清空本委托的列表（全终态、不物理删），并写委托报告 `manuscripts/A/a-report-<号>.md`（**已入库 + 未入库含受控理由，两块都要有**） | `write_local` | **是** | A | request_id, new_content | `{ok,kind,whole_call_refused,reason,request_id,call_size,call_limit,delegation_admitted,delegation_limit,admitted,refused,cleared,registered,report,report_path}` | `tests/test_search_tools_stage_admit.py` | 同上；这是 `specs/a.py` 的 `boundary` 那条 97 字口径（"一次检索至多入库10篇 … 筛完一键迁移并清空列表；报告写清已入库与未入库"）的机器落点 |
| 95 | `conductor.escalate` | 把「我需要召唤者做什么」写进**父代理的收件箱**并让本趟以 `stop_reason=escalated` 收工（子代理跑到一半卡住时用它，别靠返回值等下一轮、也别借别人的边绕）；收件人 = 运行期解析出的**召唤者**，**不要求**在 `edges` 里登记；顶层（没有召唤者）受控拒绝 `not_caller`，一行都不写 | `write_local` | **是** | A B C D E F G H L M V | **need**,**kind**；evidence | `{to,to_task_id,need,kind,evidence,msg_id,state,note}`；受控拒绝：`ok=False` + `kind`（`not_caller` / …） | `tests/test_escalate_goes_up_and_stops.py` | 2026-10-20 新增（业主裁定「子代理卡住要能往上抛」）：它的 `roles` 是**十一个角色全体**（Lean 关着时那 11 个里没有 `L`） ⇒ 它同时进了 §0.2 那张"共有工具"表；`side_effect=write_local`（2026-11-05 业主裁定「乙」：它往**父代理的收件箱**与会话事件流追加 `agent_message` / `agent_escalation` 两条事件 —— 通信事件也是工作区写，`tools/base.py::EFFECT` 的两根轴是「数据表 / 工作区」，所以「不写任何表」推不出「只读」）；`external=none`（不进网络） |
| 96 | `doc.write_mapping` | 写论文对应表三份（`out/package/MAPPING.json` + `MAPPING.md` + `mapping-appendix.tex`，并把 `\input` 一行放进正文）：三份全由 `papermapping.write_package` 从同一批行渲染，**不许手抄**；行读不懂时一行都不写（半张表比没有表更坏），写完立刻按读侧判据 `mapping_reading` 现读一遍 | `write_local` | **是** | G | **project**,**rows** | `{project,json,md,appendix,rows,state,md_state,appendix_state,problems,reason}`；`state` ∈ `pass` / `fail` / `unknown`；失败 kind ∈ `mapping_unresolvable` / `mapping_empty` / `mapping_not_clean` / `io_error` / `bad_project` | `tests/test_the_three_half_breaks_are_fixed.py` | 2026-10-22 新增（业主逐字「G加动作」）：`papermapping.write_package` 此前在 `src/` 下零调用方 ⇒ 手抄的 md 与附录必然与渲染器逐字对不上（`md_drifted`）；`external=none`（不起子进程）；只写论文包、不入库 |
| 97 | `doc.mapping_cells` | 取对应表那一行该填的每一格（值 + 每格来源 + 逐格问题）：G 不必再从台账里翻"这一行该填什么"，先调它，拿不到的格才按通道手填 | `read` | 否 | G | **project**；statement_id, claim_key, proof_no | `{ok,cells,sources,problems,channel,checked}`；`cells` 的键 = `file` / `lean_file` / `lean_target` / `numeric_evidence` / `exhaustion_note` / 索引四格 `evidence_kind` / `evidence_path` / `evidence_sha256` / `v_signature`（只给拿得到的格；空串 = 通道为空、这一格不适用）；`sources[格]` 指回「哪张表哪一行哪一格」或「现算」；`problems` = `[{'cell','why'}]`（`cell='*'` 是整表/整行那一档）；`channel` ∈ numeric / formal / ''；`checked=False` = 没查成；失败 kind ∈ `mapping_cells_incomplete`（逐格读数仍在 `cells` / `problems` 里）/ `bad_project` | `tests/test_doc_mapping_cells_tool.py` | 2026-11-04 新增（业主逐字「如果数据位置都知道，要给 G 开发辅助工具直接拿到」）：判据一条都不在工具里 —— 通道与"该填哪几格"调 `numericproof.proof_channel` / `formal_slot`，逐格问题转发 `papermapping._lean_problems` / `numerictheorem.evidence_index_problems`；只读（`data/` 下零写调用、不写对应表、不起子进程）；`evidence_sha256` 与 `v_signature.sha256` 一律现算，不抄表里旧值 |
| 98 | `formal.formalize` | 把一条命题写成 Lean 源码、落盘到 `code/formal/<声明名>.lean`，再交给检查器真跑一次。结论三态：verified（检查器说通过）/ failed（检查器说不通过）/ unknown（没查成，带原因：开关关着 / 自检不过 / 没有检查器 / 超时）。返回里带 `path` / `sha256` / `exit_code` / `verifier_output` —— 只写「通过」而没有这三样的不算数 | `write_local` | **是** | **L** | **claim**,**source**；declaration_name, statement_id, proof_no, path_source, imports, timeout_sec | `{'checked','verified','claim','reason','detail','verifier_output','missing_imports','verifier_status','exit_code','status','problems','lean','lean_path','path','sha256','bytes','declaration_name','written','proof_no','proof_sha256','path_id','path_source','statement_id','statement_source','coverage','faithfulness','steps_path','refused','checker_status','checker_reason','b_library','report'}`；失败（未接线）：`ok=False` + `kind(not_wired)` | `tests/test_l_every_tool_and_action.py` | 2026-10-22 新增（业主施工单「照 E 的 Lean 面复制出 L」）：本件与 `formal.check_formal` / `formal.record` 三件只挂给 L（`formal_tools._ROLES_L == ("L",)`）；`external=exec`（真起检查器子进程）⇒ 审批是；`coverage` 的 `steps_total`/`steps_mapped`/`unmapped`/`sorry_lines` 是"忠实复述"的机器读数，漏一步或有 sorry ⇒ 结论只能是 `unknown` |
| 99 | `formal.check_formal` | 把一段 Lean 源码（`source`）或工作区里的 `.lean`（`script_path`）交给检查器真跑一次。前置自检不是 usable 时如实回 unknown 并给原因：不起检查器、不抛栈。查了没通过（compile_error / uses_sorry / extra_axioms / decl_mismatch）与没查成是两件事 | `read` | **是** | **L** | **claim**；script_path, source, declaration_name, imports, timeout_sec | `{'checked','verified','claim','reason','detail','verifier_output','missing_imports','verifier_status','exit_code','status','problems','lean','lean_path'}`；受控拒绝那一支（路径越界 / 桥接层受控失败）：data 上多出 `refused` / `refusal_reason` 两格、`status` 落 `unknown`；失败（未接线）：`ok=False` + `kind(not_wired)` | `tests/test_l_wiring_and_isolation_matrix.py` | 2026-10-22 新增：与 E 那个同名工具同一份桥接层实现（`verify.check_formal`），差别只有前置自检闸；`side_effect=read` + `external=exec` ⇒ 审批列是 `是`（"不写我们的东西"与"起子进程"分居两根轴） |
| 100 | `formal.record` | 把一次形式化检查登记成 `experiments` 表的一行（`method="formal"`）：先按 `statement_id` 读台账里那条命题的正文，再对 `code_path` 的 `.lean` **现跑一次**检查器，把现跑得到的 status / verified / checker / output_sha256 写进那一行。调用方给的读数只用于对账：与现跑不一致 ⇒ 受控拒绝 `reading_mismatch`，一行都不写。它**不动** `statements`：形式化 ≠ 审过，命题升档仍然要 V 的那一签 | `write_local` | **是** | **L** | **statement_id**,**code_path**；declaration_name, proof_no, path_id, path_source, imports, timeout_sec, status, verified, checker, verifier_output, exit_code, for_question_id, notes | `{'recorded','experiment_id','statement_id','method','claim','claim_key','status','verified','checker','output_sha256','code_hash','path','evidence_kind','result','negation_kind','exit_code','verifier_output','statement_evidence_kind_before','statement_evidence_kind_after','verification_required','detail','problems','reason','proof_no','path_id','proof_sha256','path_source','refused','refusal_reason'}`；失败（未接线）：`ok=False` + `kind(not_wired)` | `tests/test_l_faithfulness_is_measurable.py` | 2026-10-22 新增：`status` / `verified` / `checker` / `verifier_output` 是"调用方看到的读数"，**只用于对账、不采信**（采信它们等于让 `evidence_kind="proof"` 变成可随手搬运的标签）；`path_id` 只做标记、**不当键**（五元位第 4 位的键只能是证明号）；受控拒绝码见 `agent_l._support.RECORD_REASONS`（8 个） |
| 101 | `trace.children` | 看**我自己直接下级**此刻在做什么：每个子任务给状态 / 最近 N 步（`agent_step`）/ 被拒次数与类目 / 产出是否真落盘 / 最近一次交接手稿摘要。非主控角色只给一层（传 `depth` 更大也按一层处理），返回值里逐字写明「更深要看请向 M 请求」以及那条上行调用的原文 | `read` | 否 | A B C D E F G H L V | task_id, depth, window | `{checked,me,depth_requested,depth_granted,one_layer_only,children,count,deeper,session}`；每个子任务里有 `{task_id,role,status,outcome,recent_steps,subtask_refusals,products,last_handoff}` | `tests/test_parent_can_trace_children.py` | 2026-10-24 新增（业主裁定「普通代理能追一层，M能想追几层追几层」）：`roles` 是十个可召唤角色，**主控不在里面**（主控看全树走 `conductor.watch`）；非主控传别人的台账号会被受控拒绝（`not_mine`）—— 一层不是换一个 `task_id` 就绕得过的；`external=none`（只读台账与盘上产物，不进网络） |
| 102 | `conductor.watch` | 看**任意一支任务树**：从 `task_id`（或某个角色在台账里的实例行）沿 `parent_task_id` 向下走，每个节点给状态 / 最近 N 步（`agent_step`）/ 被拒次数与类目 / 产出是否真落盘 / 最近一次交接手稿摘要。`depth` 缺省（或 0）= 整棵树 | `read` | 否 | M | task_id, role_name, depth, window | `{checked,roots,depth_requested,depth_reached,window,rows,count,truncated,session}`；每个节点里有 `{task_id,role,level,status,outcome,recent_steps,subtask_refusals,products,last_handoff}` | `tests/test_parent_can_trace_children.py` | 2026-10-24 新增（同一条业主裁定）：只声明 `roles=("M",)`；`depth=0` 表示不额外截断（上界交给台账里真实的树深，不写死一个会过期的数字）；`external=none` |
| 103 | `conductor.guide` | 把主控的一句话**沿绝对编号链逐级由秘书转发到链尾那一个代理**：收件人写整条链（绝对编号 `t-000001->t-000005->t-000012` 或名册名混写 `M->D1->F2->V1`）或只写链尾都认，内部一律先解析成绝对编号链并逐跳校验；**每一跳只转发、不读正文**，只有链尾那一跳开一条 `notice`/`ack` 板项 | `write_local` | **是** | M | **to**,**text** | `{checked,ok,status,to,chain,chain_text,names,roles,to_role,delivered_to,hops,item_id,relay_id,refused,error,skipped,text,note}`；`status` ∈ `delivered` / `refused` / `unknown` | `tests/test_guide_goes_down_the_secretary_chain.py` | 2026-10-24 新增、**2026-10-27 改口径**（业主 2026-10-26 逐字：「我取消我之前说的要让各级父代理知道该消息的说法」）：`notify_parents` 参数与 `ancestors` 读数**整条删除**（留着就是一个能把旧行为改回来的开关），正文不落到任何被转发的代理的板项上；它不新造一条边（上行请求仍走 `conductor.escalate`）；`external=none`（只写台账，不进网络） |
| 104 | `clock.now` | 读系统时钟：现在几点（墙钟 + 单调计数）、这一趟跑了多久、有没有等我消费的唤醒标记、等待账与"主时钟控制了所有计时类工作没有"的机器读数（`waits_outside_clock`）、挂机读数（`waiters` / `parked`）。读不到时 `status=unknown`、`wall`/`monotonic` 都是 `null`（**绝不折成 0**） | `read` | 否 | A B C D E F G H V L M | include_wakes, include_waits | `{clock,status,wall,monotonic,source,reason,task_id,role,elapsed_sec,elapsed_from,pending_wakes,wakes_checked,wakes_reason,waits_checked,waits_reason,waits_outside_clock,waits_outside_where,waits_exempt,waits_exempt_count,waits_master_clock_count,waits_on_primitives,waits_on_primitives_ungoverned,waits_recorded,waits_recorded_sec,covers_all_timed_work,purpose_pending,parked,parked_sec,parked_steps,parked_calls,waiters,waiters_checked,running,active,observed_events,observed_total}` | `tests/test_clock_is_a_native_tool.py` | 2026-10-26 新增（业主：「智能体要有个钟」）：三态在最前 —— 读不到时钟与「才刚开始、经过 0 秒」在本表里必须分得开（前者 `null`，后者 `0.0`）；`roles` 是十一个角色全体（`UNIVERSAL_TOOLS`）。2026-10-27 读数扩容：等待账 / 挂机（`park_*`、`waiters`）/ 观测事件那几格随八件收口一并进 `returns=` |
| 105 | `clock.timer_start` | 起一个一次性计时器：`after_sec` 秒后到点。到点后自动落一条 `notice` 板项给收件人（`parent_task_id` 是收件人台账号），并同时置一条唤醒标记。**不自动重排**：还要再等就再起一次 | `write_local` | **是** | A B C D E F G H V L M | `after_sec` **或** `wait_for`（二选一）+ `reason`；max_wait_sec, to | `{timer_id,kind,state,to,task_id,role,reason,after_sec,due_at,at,remaining_sec,created_at,clock_status,wait_for,wait_for_resolved,wait_state,max_wait_sec,park_state,parked_at,parked_sec,parked_steps,parked_calls,purpose,purpose_missing,purpose_prompt}` | `tests/test_clock_is_a_native_tool.py` | 2026-10-26 新增：到点动作是「板项 + 唤醒标记」两件（不是"模型自己会醒"）；`to` 缺省 = 自己；`roles` 十一个角色全体（`UNIVERSAL_TOOLS`，写只落在通信/簿记类的东西上）。2026-10-27（业主 2026-10-25 裁定）申请形状改成「等待时间 `after_sec` 或等待谁 `wait_for` 二选一 + 目的 `reason`」：两个都不给/都给 ⇒ 受控拒绝；目的漏填不报错（受理 + `purpose_missing=true` 追问，补一句走 `clock.timer_purpose`） |
| 106 | `clock.timer_list` | 列出计时器：待发 / 已到点 / 已取消，各带 `due_at`、`remaining_sec`（读不到时钟时为 `null`）与到点项编号；同时给唤醒标记、周期性巡查与挂机中的等待（`waiters`）读数 | `read` | 否 | A B C D E F G H V L M | include_done | `{checked,clock,status,wall,monotonic,timers,count,periodics,periodic_count,waiters,waiters_parked,pending_count,fired_count,cancelled_count,pending_wakes,wakes_checked,observed_events,reason}` | `tests/test_clock_is_a_native_tool.py` | 2026-10-26 新增：三档计数分开给（`pending_count` / `fired_count` / `cancelled_count`），折成一个"还有几个"会让"到过点但没被读"与"还没到点"同形 |
| 107 | `clock.timer_cancel` | 取消一条**还没到点**的计时器/闹钟（到点后不再触发）。已到点或已取消的返回 `cancelled=false` + 它当前的状态（**查过了**，不是第二次取消） | `write_local` | **是** | A B C D E F G H V L M | **timer_id** | `{checked,timer_id,cancelled,state,reason,timer,pending_count,clock_status}` | `tests/test_clock_is_a_native_tool.py` | 2026-10-26 新增：「取消成功」与「它早就到点了」不许折成一个 `ok=false`：前者 `cancelled=true`，后者 `checked=true` + `cancelled=false` + `state` |
| 108 | `clock.alarm_start` | 定一个一次性闹钟：到 `at`（ISO 时刻）时叫醒收件人。到点动作与 `clock.timer_start` 相同（一条 `notice` 板项 + 一条唤醒标记），**差别只在时间怎么给**（绝对时刻 vs 相对秒数） | `write_local` | **是** | A B C D E F G H V L M | **at**,**reason**；wait_for, max_wait_sec, to | `{timer_id,kind,state,to,task_id,role,reason,after_sec,due_at,at,remaining_sec,created_at,clock_status,wait_for,wait_for_resolved,wait_state,max_wait_sec,park_state,parked_at,parked_sec,parked_steps,parked_calls,purpose,purpose_missing,purpose_prompt}` | `tests/test_clock_is_a_native_tool.py` | 2026-10-26 新增：`at` 是绝对时刻，过去时刻即受控拒绝（不静默改成"立刻响"）；`kind` 在本件里是 `alarm`。2026-10-27：可另给 `wait_for` —— 到点或等到谁，**先到者报醒** |
| 109 | `clock.periodic_start` | 起一条**周期性巡查**：每 `every_sec` 秒报醒一次，直到 `clock.periodic_stop`、`until_sec` 到、或被等对象收口。M 的巡视就是这一类（`every_sec=1200` + `purpose="周期性巡查"`）；到点消息逐字是「巡查时间到：目的｜每 20 分钟一次（第 N 次）」 | `write_local` | **是** | A B C D E F G H V L M | **every_sec**,**purpose**；until_sec, wait_for, to | `{periodic_id,every_sec,purpose,fires,next_at,stopped_reason,purpose_missing,purpose_prompt,state,to,task_id,role,created_at,last_fired_at,remaining_sec,until_sec,wait_for,wait_for_resolved,wait_state,stopped_at,last_message,clock_status}` | `tests/test_clock_governs_all_timed_work.py` | 2026-10-27 新增（D-53 收口：八件对全部角色发）：**「等 20 分钟 + 周期性巡查」只有这一种写法** —— 旧的一次性计时器不自动重排，写成"睡 20 分钟"会让巡视断在第一次；`purpose` 漏填不报错（`purpose_missing=true` + 追问）；`external=none`（只写 `out/clock` 的状态与到点通知） |
| 110 | `clock.periodic_stop` | 停一条周期性巡查（到点后不再报醒）。已停的返回 `stopped=false` + 它当前的状态（**查过了**，不是"第二次停成功"） | `write_local` | **是** | A B C D E F G H V L M | **periodic_id**；reason | `{checked,periodic_id,stopped,state,stopped_reason,reason,periodic,running_count,clock_status}` | `tests/test_clock_governs_all_timed_work.py` | 2026-10-27 新增：三态 —— `stopped=true`（这一次停的）/ `stopped=false` + `state="already_stopped"`（早就停了）/ `state="not_found"`（没有这一条）；三种都在 `ok(...)` 里，因为"停"这件事的反面是"它本来就不在跑"，不是失败 |
| 111 | `clock.timer_purpose` | 给一条**已经受理**的等待补上目的（**同一个编号，不是新建一条**）：补上之后到点那条报醒里就有目的可念，`purpose_missing` 转 `false`。计时器（`tm-…`）与周期性巡查（`pd-…`）都认 | `write_local` | **是** | A B C D E F G H V L M | **entry_id**,**purpose** | `{checked,entry_id,filled,state,purpose,purpose_missing,reason,entry,clock_status}` | `tests/test_clock_governs_all_timed_work.py` | 2026-10-27 新增：业主 2026-10-25「当智能体忘填目的时不报错，只是让它追加目的」的落点 —— 不覆盖已有那句目的（`state="already_filled"`），到点/已停的补不上（`state="not_pending"`），找不到就说没有这一条（**不新建**） |
| 112 | `conductor.retire_child` | 给一个**已交差、此刻静默**的子代理销号（退役）：判定与落盘都在秘书那一侧（`Secretary.retire`），本工具只做「父发起 → 秘书落实」。**只有静默可销**（业主 2026-10-26：「销号可以也只可针对静默子代理」）—— 静默 = 无工作 ∧ 无任何计时器 ∧ 无活跃子代理；**在飞 / 待机 / 读不到**三档一律拒（在飞 ⇒ 它还在干活，销号等于把它手上的活扔掉；待机 ⇒ 它挂的计时器还会把它叫醒；读不到 ⇒ 判不了，不许读成"它不在飞"），拒信带 `refusal_code=target_not_silent` 与逐条 `blocking`（`kind=working` / `waiting` / `unknown`）。**销号前置**：它名下的板项必须已清干净（`queued` / `seen` 都算没清），不清就拒。级联：它名下那一支从最深的开始一起销（先叶子后父），子树里只要有任一节点非静默 ⇒ 整笔受控拒绝并在 `active_nodes` / `busy_task_ids` 里点名是谁卡在哪件任务上。销号 ≠ 停止（要它立刻停下来用叫停 / 停止） | `write_local` | **是** | A B D E F G L M | child_name, reason, task_id | `{checked,state,retired,task_id,name,parent_task_id,branch,task_id_compat,addressed_by,open_items,missing,reason,note,retired_path,roster_retired,subtree,subtree_size,order,cascade,retired_count,unrostered,active_nodes,busy_task_ids,readings,child_count,active_child_count,target_state,target_state_label,blocking,refusal_code}`；`state` 是 `retired` / `refused` / `unknown` 之一，`target_state` 是三态（`flying` / `standby` / `silent` / `unknown`） | `tests/test_a_parent_retires_its_finished_child.py`、`tests/test_retire_only_for_the_silent.py` | 2026-10-26 新增（D-59：名册只增不减 —— `Secretary.retire` 早写好了，父代理没有任何动作叫它）：三态都在 `ok(...)` 里（`fail` 会把 `data` 整个丢掉，于是"为什么不能销"就没了）；`child_name` 是名册名，`task_id` 只收绝对编号（旧写法，读数里标 `task_id_compat`）；`roles` 从**边表**派生（能当父的那几个），不是手写名单；`conductor.ack` 是它的前置。2026-10-27 改口径：旧文案只有"还在飞 ⇒ 拒"这一档，把**待机**与**读不到**折进了同一个拒绝 ⇒ "它还会醒过来"与"我不知道"在拒信上长得一样；现在三档分开说，各给一条不同的下一步，并各自在 `target_state` / `blocking` / `refusal_code` 上留读数 |
| 113 | `conductor.ack` | 把自己名下**已经读过、已经办完**的板项确认掉（消项）：逐条从 `seen` 或 `queued` 推到 `done`，落 `by_task_id` 与步号，并 append-only 记一条事件。只许 ack **收件人是自己的**项（别人的项 ⇒ 受控拒绝 `not_yours`，一条都不写） | `write_local` | **是** | A B C D E F G H V L M | **item_ids**；note | `{checked,ok,state,acked,already_done,refused,unknown,missing,not_yours,refusal_codes,results,count,requested,by_task_id,note,reason}`；`state` 是 `acked` / `partial` / `refused` / `nothing` / `unknown` 之一 | `tests/test_ack_is_the_hand_and_retire_needs_a_clean_board.py` | 2026-10-26 新增（D-68 业主：「就做手，不兜底。在销号时，如果 task_board 没清，发提醒，不准直接销号」）：**"我是谁"不在工具形状里** —— 收件人 = 这一趟的台账号（做成参数等于让模型自己声明"这些项归我"，那正是本件唯一要挡住的事）；`partial` 与 `refused` 必须分得开（下一步该做的事相反）；`roles` 十一个角色全体（`UNIVERSAL_TOOLS`） |
| 114 | `clock.wait_any` | 记一条「等待任意计时器返回」的意图（业主 2026-10-27 第三条裁定的后半个动作，逐字：「直到它认为无事可做时，可启动计时器"等待任意计时器返回"」）：手上没事了、谁先回来都行 ⇒ 记下之后这一拍不调模型；到任一计时器返回、或等的那个人说了话，时钟把「目的 + 现场等了多久 + 时间到 + 对方说的话」发给你。它是**显式意图**，不是"有计时器"这件事实本身；手上有活要接着做就别起这个意图（计时器不阻塞动作）。已无事可做且一条计时器都没有时起它，等于交差（框架向父代理报告） | `write_local` | **是** | A B C D E F G H V L M | purpose | `{'checked','task_id','role','wait_id','purpose','requested','waiting','pending','pending_count','woke','woke_count','intents','reason','clock_status'}` | `tests/test_clock_governs_all_timed_work.py` | 2026-10-27 第二批新增（第九件 `clock.*`）：改前只有框架内部入口 `clock.request_wait_any`、模型面上没有这一格 ⇒ 模型没法表达"我等一等"这个意图；写集空（只写 `out/clock/wait_any.json` 这份意图账，不写任何表）；没有台账号 ⇒ 受控拒绝 `no_task`（不是"没有计时器"），账读不成 / 写不成 ⇒ `checked=false` + 原话（三态纪律） |
| 115 | `conductor.post_task` | 给自己落一条「要办的活」板项（`kind="delegation"` + `expects="work"`）：把"这条消息要求做事"变成板上一条可追踪的 work 项，办完用 `conductor.ack`（`close="completed"`）收口，没办完它一直在板上、销号门也看得见它 | `write_local` | **是** | A B C D E F G H V L M | **summary**；detail, key | `{checked,ok,state,item_id,task_id,role,depth,kind,expects,called_by,input_key,existing,summary,reason}`；`state` 是 `posted` / `existing` / `refused` / `unknown` 之一，`existing` 非空 = 这个 `key` 已经落过项 | `tests/test_a_message_that_asks_for_work_becomes_a_work_item.py` | 2026-10-26 新增（业主 2026-10-27 逐字：「如果 message 是要求做事，智能体需自己写任务塞进 task_board，这样就消费了真正有信息的 message」）：**"我是谁"不在工具形状里** —— 收件人只能是调用者自己（要让别人办一件事走 `conductor.summon`），`key` 是幂等键（同一件事给同一个 key ⇒ 不再开第二条）；Q15 的裁定（2026-10-26，取 (a)）：`roles` 声明是十一个角色全体，而它只写 `tasks` 的一行板项（簿记表）⇒ 登记进 `tools/__init__.py` 的 `UNIVERSAL_TOOLS`，对十一个角色都发（含只读角色 C/H/V —— 它们同样会收到"要求做事"的消息，而"给自己落一条 work 项"是那条口径下唯一合法的落项手）。改前只发给 A B D E F G M：C/H/V 被只读约束剥掉、L 被 Lean 开关藏起来，而注释声称"由 `UNIVERSAL_TOOLS` 放行"是一句事实错误。逐角色条数因此 +1（C 36 / H 44 / V 28；L 在 Lean 开时不变）；判据 `tests/test_universal_tools_are_for_everyone.py::test_f_post_task_is_a_universal_tool_so_the_declaration_matches_the_surface` |
| 116 | `program.list` | 列出我这一趟起的程序（缺省只列还在跑的）：`program` / `pid` / `argv` 摘要 / 起于何时 / 已跑多久 / 它那条计时器 id / 那条表的目的，外加 `alive`（pid 现在还在不在）。空归属的旧账单列在 `unowned` 里 —— 它们不归任何人，既不算我的、也不会被我停掉。这是交差/销号之前的自查口：`retire_ready=false` 就说明我还有程序在跑，先 `program.stop` | `read` | 否 | A B C D E F G H V L M | 无必填；`include_done` | `{checked,task_id,role,programs,count,running,unowned,unowned_count,unowned_shown,unowned_running,others,others_running,include_done,retire_ready,note,reason}` | `tests/test_a_program_i_started_is_a_program_i_can_stop.py` | 2026-10-26 新增（G1，业主 2026-10-26 逐字：「重点完善子代理杀自己发出去的程序进程的工具（由于计时器监控着那些程序，我想实现起来不会太难），以及注销前检测的能力」）：两件的分工就是这句话的两半 —— 这一件是「注销前检测」；**不叫 `clock.program_list`**：`clock.*` 恰好九件那条判据（`CLOCK_NINE`）原样成立，程序两件的轴是「我起的进程」而不是「计时」；空归属那一桶只点名 —— 它既不算我的，也不会被 `program.stop` 停掉（三态：簿记读不成 ⇒ `checked=false`，不是「没有程序在跑」） |
| 117 | `program.stop` | 停掉我这一趟起的程序：先给它一个宽限窗口让它自己收尾，过了窗口才真杀；然后把那条程序计时器按 `outcome="killed"` 收口，并唤醒正在等它的人。只许碰自己起的（别人的与账上没有归属的旧行 ⇒ `not_mine`，一个进程都不碰）；已经结束的 ⇒ `already_exited`（幂等）；杀不动的 ⇒ `timeout` 并点名还在跑的 pid（账上那条保持 `pending`）；编号不存在 ⇒ `not_found`。给 `timer_id` 停一条，给 `all_programs=true` 停我名下全部 | `write_local` | **是** | A B D E F G L M | 无必填；`timer_id`, `all_programs`, `reason` | `{checked,task_id,role,mode,requested,stopped,killed,already_exited,timeout,not_mine,not_found,count,items,still_alive,woken,note,session_event,reason,clock_status}`；`mode` 是 `one`（停一条）/ `all`（停全部），逐条结果在 `items[].result` 里（受控词表 `clock.PROGRAM_STOP_RESULTS`） | `tests/test_a_program_i_started_is_a_program_i_can_stop.py`、`tests/test_a_running_program_is_not_left_behind.py`、`tests/test_stop_switch_kills_programs.py` | 2026-10-26 新增（G1 的另一半：「杀自己发出去的那个进程」）：**都不抛异常**，五档读数逐条给；`roles` 声明是十一个角色，而只读角色按副作用被剥掉 ⇒ 面上是 A/B/D/E/F/G/L/M（`conductor.post_task` 改前同形，Q15 之后它走 (a) 进了 `UNIVERSAL_TOOLS`；本件仍是声明面十一个、实际面八个）；`program.stop` 只管「我起的」，停机（`conductor.stop` / 强停）是另一个授权面（G4），两者刻意不合并 |
| 118 | `conductor.patrol` | 一次拿全每个活跃子代理（在飞 / 待机 / 未读到）的状态，按名册深度优先排好：绝对编码、按名册的绝对编码链、在执行的任务、任务看板（未做完的逐条 + 现在在做哪一项）、计时器（目的 / 等谁 / 已等多久 / 还剩多久）、最近一次指导，外加异常清单。看完对每一个只说「过」或给指导意见（`conductor.patrol_verdict`）；要盯某一个用 `conductor.review_child`。读不成时 `checked=false`（不会折成『没有活跃子代理』）。 | `read` | 否 | M | （无） | {'checked','root','count','order','by_state','items','anomalies','clock','reason'}；items 里每一项是 {code, chain, chain_text, name, role, state, state_label, state_reason, status, doing, board, timers, last_guidance, notes}；doing 是 {task, action, step, step_at, stalled_sec, source}；board 是 {checked, in_progress_id, in_progress_reason, open_count, items}；timers 是 {checked, count, rows, reason}，rows 每项 {timer_id, kind, purpose, purpose_missing, waiting_on_text, wait_for, waited_sec, due_in_sec, state, park_state, to}；last_guidance 是 {checked, relay_id, at, text, hops, delivered_to, item_id, reason} | `tests/test_m_patrol_reads_every_active_child.py` | 业主口径 ①：轮查是**规范动作**（`draft/168` §六：20 分钟轮查计时 → 到点立刻 `conductor.patrol` → 逐个给 `pass`/`guide` → 结完再自由行动 → 要挂机等时才挂下一个轮查计时），本工具是那四步的**第一步**（到点唤醒正文由 L2 那条 lane 落成 SOP，不是一句提醒）；② 三态：台账读不成 ⇒ `checked=false` + 原因（不折成「没有活跃子代理」），时钟读不成 ⇒ 该列的一条不少、每条 `state=unknown`；③ 板项行没有创建时刻列 ⇒ `age_sec=null` 并写明为什么 |
| 119 | `conductor.void_items` | 把**不再需要做**的板项撤销（`item_close=expired`）：权限决定（业主 2026-11-06 裁定 ①）—— 收件人的**直接父代理**、或**主控 M**（可撤任意代理的板项）可撤，`expects=work` 也收；越权（兄弟 / 祖父 / 更远层 / 板项行）⇒ `not_authorized`，一格都不改。`item_ids`、`why` 两格必填、逐字进留痕；撤销后 `expects` 清空、原值进 `expects_was`，六格留痕（`by`/`owner`/`reason`/`from`/`to`/`at`）落行 `inputs` 与事件 note；提醒**不落新行**（2026-11-09 D13：正文记在被撤那一行的 `inputs`，收件人从 `revoked_recent` 读到）。旧口径「只作废叫不醒者的 ack 通知」是 `revoke=False` 那一档（工具面走不到），那一档才要「收件人叫不醒」这道证明；`revoke` 档的正当性是权限，不看叫不醒。block 板项的出路仍是 `conductor.wake_blocked`（唤醒解除的是「叫不醒」，不是「挡住销号」） | `write_local` | 不需要（写的是板项状态） | `A` `B` `D` `E` `F` `G` `L` `M` |
| 120 | `conductor.wake_blocked` | 把被优雅停止的板项逐条审批唤回（业主 2026-10-29）：读 `item_state=="block"` 的行，逐条跑审计给三档结论（`resume` / `review` / `skip`），默认只预览（`dry_run=true`），只有 `approve="yes"` 才逐条直写并叫醒 owner。 | `write_local` | **是** | M | ids, approve, dry_run | {'checked','state','items','count','requested','approve_present','dry_run','reason'}；state 是 `woken` / `refused` / `nothing` / `unknown`；items 每项 {item_id, task_id, owner, verdict, started, refusal_code, why, mark}（verdict 是 `resume` / `review` / `skip`） | `tests/test_the_block_table_wakes_one_by_one.py` | ① 直写绕过状态机（`block` 在 `ITEM_MOVES` 里没有出边），所以自己复校 `S.Task.validate()`：只翻 `item_state`（`status` 留给执行侧 `resume_dispatched`，先写 `running` 会让唤醒闸门判 `in_flight`，业主自查实测过）；② 唤醒只走 `wake_on_lifeline`（带"已销号 / 在飞"双闸），owner 在飞 ⇒ `skip`/`in_flight`，不另起同号循环；③ 唤醒解除的是"叫不醒"，不是"挡住销号"——板项仍在板上，收口要收件人自己 ack；④ 读不成 ⇒ `checked=false` + `unknown`，不折成"一条都没有" |
| 121 | `conductor.review_child` | 细看一个活跃子代理：给它的绝对编码，返回 `conductor.patrol` 里那一项的全部信息（同一份实现），外加整棵名册树（带绝对编码，从里面挑号）。号不合法时受控拒绝并点名哪些号合法（`legal_codes` 上限 20 条 + `legal_total` 总数）：台账里没有 ⇒ `not_in_roster`；有但不活跃（已收工 / 已销号）⇒ `not_active` 并点明它在哪一档。 | `read` | 否 | M | **code** | {'checked','ok','legal','code','item','tree','refused','reason','legal_codes','legal_total','target_state','target_state_label'}；item 的形状与 `conductor.patrol` 的 items 里那一项逐键相同（不合法时是空表） | `tests/test_m_patrol_reads_every_active_child.py` | 与 `conductor.patrol` **同一份实现**（`_patrol_reading`）：`item` 与 patrol 的那一项逐键相同；非法号受控拒绝（`not_in_roster` / `not_active`）并点名 `legal_codes`（上限 `LEGAL_CODES_LIMIT=20`）与 `legal_total` |
| 122 | `conductor.patrol_verdict` | 对一个活跃子代理下结论：`verdict="pass"`（过）或 `verdict="guide"`（指导意见，`text` 必填）。`guide` 走的就是 `conductor.guide` 那条沿秘书链逐级转发的路（正文只到链尾），回执原样带出（`relay_id` / `delivered_to` / `hops`）；`pass` 在转发台账所在的那同一本账里落一条痕。号不合法或它此刻不活跃 ⇒ 受控拒绝并点名合法号与它在哪一档；被拒的结论不落成「巡过了」。 | `write_local` | **是** | M | **code**,**verdict**；text | {'checked','ok','status','verdict','code','state','target_state','target_state_label','refused','reason','error','chain','chain_text','delivered_to','hops','item_id','relay_id','trace','trace_problem','legal_codes','legal_total','text'}；status 是 passed / delivered / refused / unknown 之一；guide 的回执（relay_id / delivered_to / hops / item_id）原样带出 | `tests/test_m_patrol_reads_every_active_child.py` | 业主口径 ①：`guide` 走的就是 `conductor.guide` 那条**既有秘书链**（同一个 handler `conductor_guide`：`Conductor.resolve_chain` 逐跳校验 + 逐级转发 + 只有链尾开板项，回执原样带出 `relay_id`/`delivered_to`/`hops`），**不是第二份投递路**；② 轮查是规范动作（见上一条），本工具是那四步里的「逐个给 `pass`/`guide`」；③ `pass` 在 `out/secretary/relay.jsonl` 落痕（`kind=patrol_verdict`，与转发同一本账）；对不活跃的号受控拒绝并点名它在哪一档 |
| 123 | `search.retry_pending` | 把「有元数据、没全文」的文献逐条再取一次（每行一次、按源冷却退避）：四结局 got / failed / no_location / cooled_down。**下载失败 ≠ 这篇不存在**；行上没有可重取地址的如实记 no_location（没去取），冷却中的源跳过而不判失败 | `write_local` | **是** | A | （无）；limit, lit_id | `{checked,scanned,attempted,counts,rows,stopped,coverage_before,coverage_after,note}`；counts 是 `{got,failed,no_location,cooled_down}`；rows[] 每项是 `{lit_id,outcome,source,url,kind,http_status,path,bytes,sha256,error,cooldown_left_sec,note}`；coverage_before / coverage_after 与 `search.shelf` 的 coverage 同形 | `tests/test_the_retry_pending_path_is_honest.py` | 阶段 ③ 2B（2026-10-28，`draft/173` §3 方案 B）：真机那趟 `literature` 32 行里 27 行只有元数据（`download.url` 记着定位链接、note 逐字「要全文请按它重取」），而 A 当时只能一条条手工 `search.download` + `search.register`，10 次里 404/429/400 各两次 ⇒ 四种结局各是一种**处置**：got = 现在可离线引用；failed = 试过没拿到（`kind` 记受控档）；no_location = 没地址 ⇒ 没去取；cooled_down = 源在冷却 ⇒ 跳过（下次还能取）。`failed` 是刻意加的第四档：把 404 折进 no_location 就是把「下载失败」写成「这篇不存在」。冷却表与 `providers` 共用，键是主机归一的源（如 `wiley.com`）或行上记的 provider |
| 125 | `review.scan` | 把一份稿件的机械读数一次拿全（七类 `kinds` 任选）：异常字符 / `\cite` 对 `\bibitem` / `\input` 目标 / `\ref` 对 `\label` / theorem 对 proof / 重复声明 / 正文与台账的数。只读、只给读数；七类各自的三态在 `detail[]`，没查成的在 `bad[]` | `read` | 否 | H | `kinds`；paths；project；limit | `{'checked','kinds','findings','counts','bad','detail','scanned','reason'}`；findings[] 每项九键 `{kind,severity,file,line,column,text,why,ref,codepoint}`；detail[] 每项 `{kind,checked,reason,scanned,counts,returned}`；counts 是 `{files,findings,by_kind,by_severity,facts}` | `tests/test_h_scan_is_one_entry.py`、`tests/test_texaudit.py` | 2026-11-01 新增（业主逐字「继续，且将H的所有机械扫描工具统一成一个方便H使用（注意调整工具和提示词）」）：① 它是 H 的**唯一**统一入口，七类的判据与口径全在 `texaudit.py`（同一份正文只数一遍）；② 旧 7 件**一件不删**：`review.scan_text_integrity` 是 `tests/test_paper_language_english.py` 的第二把尺子（动返回形状就拆了那条对拍）、`review.scan_document` 是写路径 `review_document` 的判据实现；③ `findings[]` 九键恒定（不适用给如实空值）—— `test_tools_returns_declaration.py` 的「同一数组元素顶层键不一致」那条会抓；④ 这七类**不落 finding 台账**：`schema.FINDING_KINDS` 里没有它们（实测 7/7 被 `review.record_finding` 的参数门拒），所以读数只进 `review.report` 的 markdown —— 要落库得先扩词表（FC-27，另立项）；⑤ 口径两条实测教训：引用命令是六个（只认 `\ref` 会静默漏报悬空 `\eqref`）、没被引用过的标签只进 `facts.unused_labels`（真稿 703 个标签里 229 个没被引，报出来就是 229 条假阳性）；⑥ `ledger_match` 只回五个数 + `statement_surplus`，不发明「proof 环境数 == 台账定理类数」（真稿上那两个数是 18 与 7，而真问题是 5 个孤儿环境） |
| 126 | `ledger.resolve` | 按号 / 按标签关键字查命题台账，返回**候选节点**（命题号 / 类别 / 状态 / 等级 / 标签），**不是树**；找不到时明确说「没有这个号 / 没有命中」（空列表会被读成「还没查」）。按号走 `statementledger.by_id`、按标签走 `by_keywords`（既有两条口径，不另写一套）；概念行就是 `statements` 里的一行，同一套口径 | `read` | 否 | C | **query** | `{'query','checked','mode','found','hits_total','scanned','candidates':[{'stmt_id','kind','status','grade','label'}],'why','reason'}` | `tests/test_the_ledger_tree_is_expanded_on_demand.py` | 2026-11-10 新增（`draft/181` 的 B 批，业主「C 的建树不是全建，是选定一个节点……按某层数展开」）：选根与展开是两件事，所以它**不返回树**；候选不含证明正文（与展开节点的七样分开）。`roles=("C",)`；工具体在 `tools/ledger_tools.py`，索引与两条邻接在 `ledgerindex.py` |
| 127 | `ledger.expand` | 从选定节点起按 `depth` 层上下展开**局部树**：每个节点带七样（相对关系 / 命题号 / **类别** / 内容（不含证明）/ 等级 / 依赖面（**全路径**按证明路径分组、断链标 broken）/ 被引面（**一层**）），另有 `edges` / `frontier` / `truncated` / `budget_used`；同一问第二次只给增量（`added_nodes` / `already_known`）。`depth` **必填、由调用方决定**（不填 ⇒ 缺参数提示 + 可照抄例子，不静默用默认值） | `read` | 否 | C | **node**；depth（必填）、direction | `{'checked','node','depth','direction','nodes':[{'stmt_id','kind','status','grade','label','statement_full','proof_no','proof_nos','relation','dependency_face','cited_face'}],'edges':[{'from','to','dir','dep_id','path_no','path_group','used_at','used_at_known','status','to_is_statement','external_root'}],'frontier':[{'stmt_id','kind','label','distance','directions'}],'truncated','reasons','budget_used':{'nodes','added','edges','chars','node_budget','char_budget','depth_max'},'added_nodes','already_known','why'}` | `tests/test_the_ledger_tree_is_expanded_on_demand.py` | 2026-11-10 新增（同上）：「污染面」是一种查询模式（`direction="down"` 从被判错的命题往下看），**不是一件工具**；`doc:` / `relation:` / `experiment:` 与三种 `source_*` 是外部根、不建节点；概念与命题平权（不读 `relations` 表、不开特例分支）；同一 `node` + 同一 `depth` 的第二次调用只给增量（无句柄） |
| 129 | `analysis.edit_report` | C 改自己那份分析报告：必须带理由、留痕追加式、别人的报告受控拒，kind 与 report_id 不可改 | `write_local` | 是 | C | **report_id**, **reason**；summary, markdown, payload, params, request | `analysis_reports` |
| 128 | `attack.abandon_plan` | 明确放弃一条计划（理由三档：`math_error` / `difficulty` / `不再需要`；「需要调整」不是理由，是组合操作）：`status`→`abandoned` ＋ `history` 落一行；`math_error` 要给 `basis` 点出错误，`difficulty` 另给 `difficulty` ＋ `salvaged`；已终态（finish / 已放弃 / stalled / 有支持未证）的不许再放弃。 | `write_local` | **是** | F | **plan_id**,**reason**；basis, difficulty, salvaged | `{'ok','kind','error','refusal_reason','plan_id','status','reason','abandoned','history_len','at'}` | `tests/test_f_plan_abandon.py`、`tests/test_abandon_reason_is_structured.py` | 2026-11-13 新增（业主 Q2）：plan 级放弃口；`roles=("F",)` —— 放弃由 F 动手；拒绝一律 `PlanError` ⇒ 工具层受控 `plan_error`（不在 `returns` 里）；已终态的计划再放弃受控拒绝（不是静默成功） |
| 130 | `doc.proof_manuscripts_table` | 从台账生成附录「Proof manuscripts」三列表（第三列是证明稿的完整相对路径，不是只写号），并把正文里手写的那张表换成 `\input{proof-manuscripts}` | `write_local` | **是** | G | **project**；language, lean_enabled | `{'state','rows','file','main','written','body_action','body_changed','problems','missing','why','lean_enabled','input'}` | `tests/test_paper_tables_are_generated_from_the_ledger.py` | 2026-12-02 新增（业主：「按口径完善好后做成 G 一键调用的工具」）：表从 `statements` 台账 + `MAPPING.json` 的 `label → ledger_id` 现读现渲染；三态 `pass` / `incomplete`（缺稿逐条点名、行不少）/ `unreadable`（读不到就一个字节不写）；正文只留 `\input{proof-manuscripts}` |
| 131 | `manuscripts.adopt_claim` | 接手一份原主已经不干了的证明稿；只在任务确实要你继续、完善或收录它时才用。合法 / 真实 / 同族 / 无活主四条都在写口里判：活主仍在 ⇒ `adopt_held_by_live_owner`，跨族 ⇒ `adopt_family_forbidden`，非真实或非规范名 ⇒ `adopt_manuscript_not_real`；拒信四件事齐（码 / 为什么 / 下一步 / 读数） | `write_local` | **是** | B E F | **manuscript**,**why**；evidence | {'checked','ok','state','rel','family','manuscript_id','sha256','holder','adopted_from','chain','audit','audit_problem','refused','why'} | `tests/test_manuscript_responsibility_chain.py` | — |

### R0.1 工具面的公共事实（逐格现读见附录 §R0.1）

- `params_validated_by_layer = true`：`ToolRegistry.call` 在调 handler 之前**一定**跑 `validate_params`，非法即 `fail(kind="param_error")`，**不会进 handler**。
- `roles_consistent_with_side_effect = true`：**写工具声明 C 或 V 会被剥掉**（两道防线：注册期 `_effective_roles` 剥 `READ_ONLY_ROLES` + `for_role` 的结构性拦截）。今天的登记例外只有两处：`READONLY_CALL_EXCEPTIONS['C']`（1 件：`analysis.register_report`）与 `READONLY_CALL_EXCEPTIONS['H']`（4 件落库代理，见 §H.4）；通用能力另走一档（`UNIVERSAL_TOOLS` 里那批写工具，十一个角色全体都有，见 §0.2 下面第二条注记）。
- handler 形态：逐个数（partial / lambda / 具名闭包 / 共几件）见附录 §R0.1 那一句 —— 那里现算，本节不抄。要点不变：`lambda` 那几个工具的**唯一**文档是 `ToolSpec.summary`（lambda 无法携带 docstring）。
- 两套口径不许互换：A 口径 `build_registry(store=None, …)` 比 B 口径 `cli tools` 少"需要 store 才能注册"的那一族；**本文一律用 B 口径**（两个口径的数见 §R0 标题与附录 §R0.1）。
- **V 的 13 件公共只读**（`fs.*` 4 + `table.*` 5 + `manuscripts.*` 3 + `program.list` 1）来自装配器注入的实时角色表 `tools.TOOL_ROLES`；V 自己那 4 件声明里 `roles=("V",)`。此外 V 还拿到 `trace.children`、9 件 `clock.*`、`conductor.ack`、`conductor.escalate` 与 `conductor.post_task`（后 13 件是通用能力，其中 `conductor.escalate` 2026-11-05 起是 `write_local`，见 §0.2；旧句把它算进"公共只读"是错的）。三档相加（4 + 13 + 13 = 30）就是 V 的全部工具面（逐件与总数见附录 §V.4，那里现算）。

复跑：`python -m agentflow.cli tools`（条数 + 两根轴）与 `python tools/verify_role_specs.py`（逐角色对账）。

### R0.2 不在 `build_registry` 装配里的 **9** 个工具（**必须单列**）

| 来源 | 数量 | 工具 | `side_effect` | 是否过角色校验 |
|---|---:|---|---|---|
| `agent_c.register_tools` | 9 | `graph.hottest` `paths` `cold` `gaps` `svc_neighbors` `svc_relations_between` `contradictions` `structural_duplicates` `check_conflict` | 全 `read` | **否** |

> 这 9 件**不在 `cli tools` 的装配里** ⇒ 别把它们加进"某角色的工具数"。
> 另两处"自注册面"**不另算条数**（它们的名字已经在装配面里）：`agent_d._fallback_trace_tools` 的
> 3 个替身只在 D 自己构造的注册表里生效，而装配面里的 `trace.relation`/`trace.concept`/`trace.literature`
> 来自 `tools/trace_tools.py` 的正常注册（`roles=("C","D")`）；`review_tools` 的 4 件写侧
> 自 2026-10-17（业主裁定「方案 1」）起由装配器自动 `include_writers=True` 装进主表
> （`roles=("H",)`，见 §H.4）。
> ⚠️ 那 3 个替身的 `roles` **现读是 `("C","D")`**（`agent_d/_support.py::_fallback_trace_tools`，与 `schema.ROLES` 逐字一致）。历史（2026-10-18）：它们曾写成带 `agent-` 前缀的 `("agent-C","agent-D")`，而 `install_d_tools` 自建注册表、当时不过角色断言 ⇒ 那时 `for_role("C")`/`for_role("D")` 过滤不出它们。**2026-11-20 现读已改对**：角色名就是 `"C"`/`"D"`，`install_d_tools` 末尾调 `validate_tool_roles`（并把 `bound_role` 绑成 `"D"`），所以这条路今天拿得到那 3 件；`build_registry` 那条断言是同一判据的另一处执行点。
> `AgentH.install_h_tools` **不是新工具**：它复制 H 子集并用 `filter_readonly_h_surface` 再拒一次 + 留痕（`refused_write_tools`）。

## A —— 文献检索

### A.1 一句话定位

**A 是联网副作用最重的角色**（4 件 `external="egress"`；全系统另有 `B` 的 `ocr.run` 一件 `egress`，`E`/`F`/`G` 那几件是 `exec`）：它把 `search_requests` 里的一条待办变成"本地有全文的文献行"。
它回答的问题是：**"这条需求，外面有没有对应的文献，我拿得到吗？"**

### A.2 职责

| # | 职责 | 判据（可判定） |
|---|---|---|
| A-1 | 领取一条待办检索请求（租约内，幂等） | `agent_a.AgentA.run_once`；`search_requests` 的 `claimed_by`/`lease_until` |
| A-2 | 按 `mode` 检索候选 | `search.literature`（**`effect=read` + `external=egress`**；B3 前写作 `side_effect=network`）；`mode ∈ SEARCH_MODES`（`schema.mode`） |
| A-3 | 判重后登记文献行（命中则复用既有 `lit_id`） | `search.register`；`dedup.literature_keys` 三级硬键 |
| A-4 | 下载全文到 `library/<lit_id>/`，记 `sha256` 与 `download.status` | `search.download`；`schema.DOWNLOAD_STATUSES` |
| A-5 | 把请求标 `done` 并写 `result_lit_ids` / `outcome` | `schema.SEARCH_OUTCOMES` |
| A-6 | 自己**不抽概念**；检索完请 `B` | `A → B`（`capabilities.ALLOWED_EDGES`） |
| A-7 | 按**召唤方给的主题**现查一次：入队（过 I7 准入闸门）→ 领跑 → 把来源交回对方 | `AgentA.search_literature`（2026-09-30 加）：落 `search_requests` 一行（`submitted_by=agent-A`）后走既有的 `run_once` 链路；缺省 `mode=precise` |
| A-8 | 把**盘上已有的**外部文件登记成 `literature` 行（不联网） | `AgentA.ingest_local`（2026-10-02 加，`draft/37` §46）：走 `locallib.ingest_directory`，与工具 `search.ingest_local` **同一口径**（sha256 幂等 + 同一份 provenance）；`external="none"` —— 真机那趟的断点正是"盘上有论文、动作表里没有登记它的入口" |

### A.3 明确不负责

| 不做什么 | 为什么不由 A 做 | 该由谁做 |
|---|---|---|
| 抽取概念与关系 | 抽取是**知识生产**，A 的产出是**来源**；混在一起会让"来源对不对"与"抽得对不对"无法分别归因 | **B** |
| 写 `statements`（含概念行）/ `relations` | A 的写集是 `{search_requests, literature}`（`capabilities.WRITE_SETS`），**不含**知识表 | **B** |
| 判断一篇文献"有没有用" | 相关性判断需要图上的结构信息（度数、路径），A 拿到的是候选元数据 | **C**（分析）/ **D**（决策） |
| 逐字引文回验 | 回验需要**文献正文 + 关系断言**，断言由 B 产出 | **B**（`quoteverify`） |
| 决定研究问题该不该问 | A 只消费 `search_requests`；"该不该问"是研究判断 | **D**（`research.submit_gap` / `AgentD.submit_gaps`） |
| 发起第二次检索（"我再多找几篇"） | A 的 `run_once` / `run` 只**消费**队列（`capabilities.CAPABILITIES`）；`search_literature` 也只在**被召唤方点名主题**时才查一次 —— "该不该再找、找什么"这个决定不在 A 手里 | **D**（`D → A`）/ **F**（`F → A`），或任何有到 A 的边的角色直接 `summon(A.search_literature, topic=…)` |

### A.4 工具面（54 个，实测）

**现读**：`python -m agentflow.cli tools --role A`；五格（总数 / `side_effect` / `external` / 需审批）与逐件清单、拿不到什么都见附录 §A.4 —— 那里逐格现算，本节不抄会变的分份数。

> A 拿不到的组：`research.*`（D 的决策）、`ocr.*`（B 的解析）、`graph.*` 全部与
> `trace.*` 里 C/D 的检索那三件（`trace.relation` / `trace.concept` / `trace.literature`）、
> `verify.*`（E/F/G/H/V）、`doc.*`/`review.*`、`attack.*`、`conductor.*` 的编排面。
> A 手里有的那几件不在这些组里：`conductor.escalate`、通用能力的 `conductor.ack` /
> `conductor.post_task` / `conductor.retire_child` / `conductor.void_items` 与那批 `clock.*`、
> 以及 `trace.children`（看自己的一层下级，十个可召唤角色全体都有，见 §R0 第 102 行）。

### A.5 状态机（**只留主转移表**；状态/约束/反例表与其余状态机见附录 §A.5）

A 产出的行有**两个**状态机。

**(a) `search_requests`（A 的输入队列）**

| 迁移 | 允许？ | 谁拦 |
|---|---|---|
| `done=False → True` | ✅ | — |
| `True → False` | ❌ **不许** | `verify.done_without_result`（`verify.verify_all`）与 schema 的追溯字段共同保证；A-7 的先写实体后置标志纪律（`DESIGN.md`） |
| `done=True` 且 `outcome is None` 且无 `result_lit_ids` 且无 `last_error` | ❌ | `verify.done_without_result`（error） |
| `outcome="no_results"`（搜了确实没命中）且无文献无错误 | ✅ | `schema` 明确允许（`verify.py` 的 `done_without_result` 注释逐字记录曾把它误报为 error，已修；见该函数里 `SEARCH_OUTCOMES` 那段） |

### A.6 预算与终止条件

| 循环 | 上限 | 出处 | 上限用尽时 |
|---|---|---|---|
| `AgentA.run(max_requests=…)` | 调用方给；CLI `--max` 默认 1 | `cli.build_parser`；`agent_a.AgentA` | 正常返回，**已处理数**是可读的 |
| 单条请求的尝试次数 | `agent_a.max_attempts = 3` | `config.yaml:46` | 显式放弃（`outcome="gave_up"`）+ 写 `last_error`；**不静默丢弃** |
| 租约时长 | `agent_a.lease_seconds = 900` | `config.yaml:44` | 超时后其他实例可重新领取 |
| 单请求下载数 | `agent_a.max_downloads_per_request = 25` | `config.yaml:39` | 停止下载（**注意：`ARunResult.downloaded` 会小于候选数，这是截断，不是"没有找到"**） |
| 单次检索返回条数 | `broad=20 / topical=15 / precise=10` | `config.yaml:34-36` | 返回前 N 条 |
| 全局在途请求 | `interactions.DEFAULTS["max_inflight_requests"] = 200` | `interactions.DEFAULTS` | `admit_search_request` 拒绝新请求（**这就是 D 向 A 提问的刹车**，FC-19 判据③） |

> ⚠️ **FC-19 未落地**：**D 向 A 的总提问预算未定值**。现有的只有
> "在途条数 ≤ 20"（瞬时）与 `agent_d.max_total_requests = 20`
> （`agent_d.AgentD.max_total_requests`，每 run）。**按"这条关系问了几次"计的 token 预算没有**：
> 全库的 token / 花销计量在 `tokenmeter.TokenMeter`（`(scope, task)` 一维），
> 写 `usage_ledger` 的入口在 `tokenmeter.TokenMeter`（`charge()` 与它的幂等形态 `charge_once()`），由模型缝 `llmseam` 每次调用记一笔 ——
> **检索路径自己不写它**（本次仍未在 A/B/C 的任何代码里核到写 `usage_ledger` 的调用）。
> 旧文那句"`token_meter` / `token_budget` 在 `src/agentflow/**` 里 0 命中"已按代码改正：
> `tokenmeter.py` 就在盘上，`Policy` 的 `token_budget` 一格已于 2026-10-15 撤掉。

### A.7 三态与失败模式（“已知会犯的错”明细见附录 §A.7）

A 的"没有结果"逐个列：

| 场景 | 三态形态（实测/代码依据） | 判据 |
|---|---|---|
| **检索源没有命中** | `outcome="no_results"`，`result_lit_ids=[]`，**不是错误** | `schema.SEARCH_OUTCOMES` |
| **检索源报错（HTTP 4xx/5xx、超时）** | `outcome="search_failed"` + `last_error` 非空 | 同上；`verify.done_without_result` 只在**无** `outcome` 时才报 |
| **尝试用尽** | `outcome="gave_up"` + `last_error` | `lease.max_attempts` |
| **下载失败** | `literature.download = {status:"failed", …}` | `DOWNLOAD_STATUSES` |
| **下载到的东西不是 PDF** | `status="content_mismatch"` + **保留字节** | `verify.mismatch_without_evidence` 保证"有 mismatch 必有证据" |
| **下回来的不是派活点名的那一篇** | `literature.matched`（`exact` / `partial` / `mismatch` / `""`=还没核） | `verify.mismatch_literature_processed`（`mismatch` + 已消化 ⇒ error）；`partial` + 已消化 ⇒ warning |
| **这篇里没有那条定理** | A 的**定位结论**（`matched ∈ exact / partial / none` + 页码 + 片段 + 最接近的三段），落在回报里 | §2 R14：`none` 不许交给 B。⚠️ 与上一行的 `matched` **同形不同问**（见 `schema.LIT_MATCH_STATES` 的长注） |
| **没下载（配置关闭）** | `status="skipped"` | 与 `failed` **分开** —— 这是"没做"不是"做了没成" |
| **`search.dedup_check` 读不到文献表** | ❌ **已知缺陷**：`_literature_rows` 的 `except Exception: return []`（`tools.search_tools._literature_rows`）⇒ `would_be_duplicate=False`、`existing_table_size=0`、**没有任何 warning** | INVENTORY 4.3(a)③；**这是"把没做折叠成没有"的教科书例子** |

### A.8 不变式（`verify` 检查项名）

- 请求的 `result_lit_ids` 都真实存在。
- 文献的 `source_request_ids` 指向真实请求。
- `done=True` 必须能说清"跑出了什么"。
- 文献文件真的在盘上。
- `download.status="ok"` 必须有 `path`。
- `content_mismatch` 必须有证据。
- 命中校验为 `mismatch` 的文献不许被消化（§2 R1b / §16 P2）。
- `partial` 停在中间态要被看见。
- ID 唯一、无空洞、counters 不落后。
- 路径不逃逸工作区。

### A.9 接口

- **能被谁召唤**：`M`（`capabilities.ALLOWED_EDGES`）、`D`（§D.9）、`F`（§F.9）、
  `H`（§H.9）—— `H→A` 是「向 A 核引文」。**`G` 不能召唤 A**（2026-11-11 裁定把 G 的出边收成
  `C D H`；旧文多写一个 `G` 是丁类过时）。
  **A 能被 B/C/E 召唤吗？不能** —— 边表里没有这些来源。
- **A 能召唤谁**：只有 `B`（`capabilities.ALLOWED_EDGES`）。
- **入参从哪来**：`search_requests` 表的待办行（由 CLI `submit`、D 的
  `research.submit_gap`、C 的 `gaps(submit_requests=True)`、F 的 `attack.step` 的
  `_deploy_a` 写入）。**待办是唯一入口** —— A 不会被"直接调一个函数"而绕过。
  **例外是 `shelf_search`**（2026-10-06 加，J-53 / 裁决 2 族 1）：它是 A 唯一的
  **只读**动作（不写表、不联网），入参由召唤方直接给（`query` 可选；不给就只列书架清单）
  —— 它不消费 `search_requests`，也不产生新的待办。
- **产出被谁消费**：
  - `literature` 行 → **B**（抽取）、**D**（溯源到 L3）、**C**（图的节点来源经 B）
  - `library/<lit_id>/*` → **B**（`extract_text`）、`trace.literature`
  - `download.status` → **B**（跳过 `content_mismatch`）、`verify`

### A.10 自检入口

**命令**：`$env:PYTHONPATH='src'; python -m agentflow.agent_a`。**当次（2026-10-18）**：`[agent_a 自检] 24/24 项通过`；**退出码 0**。
明细（覆盖/未覆盖对照、失败项）见附录「A.10–M.10」与 `draft/archive-SELF-CHECK-FINDINGS.md`（2026-11-22 已退役）。

## B —— 文献整理

### B.1 一句话定位

**B 是全系统唯一能自动发现"幻觉引文"的地方**（`tools/__init__.py` 的模块 docstring 逐字）。
它回答：**"这篇文献里到底说了什么？这句话逐字在不在里面？"**

### B.2 职责

| # | 职责 | 判据 |
|---|---|---|
| B-1 | 取未处理文献（`processed=false`） | `agent_b.AgentB.run_once` |
| B-2 | 抽取概念与关系（`RuleExtractor` 离线基线 / `LLMExtractor` 可插拔）。⚠️ **`R-56`（2026-09-29）之后 `RuleExtractor` 是"框架的回退"而 `AgentB` 默认拒抽**：无 LLM 时不把它的产出灌进概念图（跳过时行上留 `last_mine_error="no_llm_extractor"`、返回值里 `skipped_no_extractor` 计数）。要显式用离线基线请换 `llm.OfflineFixtureExtractor`（同实现、声明自己不是回退），演示与单测走的就是它 | `llm.py`；`extract_text` |
| B-3 | **逐字引文回验**：回到原文找一遍，定位成功则**存回原文的确切切片** | `quoteverify.py`；`agent_b.AgentB.run_once` |
| B-4 | 关系判重（三级键 + 相似度档） | `dedup.decide_relation`；阈值 `dup_strong=0.92` / `dup_review=0.72`（`config.yaml:30-31`） |
| B-5 | 写入期一致性闸门（I6）：问 C 这条新关系与已有关系是否矛盾 | `interactions.check_conflict`；**纯函数、签名里没有 store** |
| B-6 | 定向重抽取（I4）：处理 `reprocess_requests` | `agent_b.AgentB.reprocess_once`；同关系上限 2（`interactions.DEFAULTS`） |
| B-7 | 结构重复概念的**合并决定权**（I5） | `decide_structural_duplicate` / `agent_b.resolve_structural_duplicate` |
| B-8 | 把一条命题登记进**命题台账**（含完整假设 + 逐字证明摘录 + 出处） | `AgentB.register_statement`（2026-10-02 加，`draft/37` §46）：写库前核 `literature` 行存在（坏引用不许进库）、`quote_verified` 三态且非 `True` 必带 `quote_reason`；`statements` 因此第一次进了 `WRITE_SETS["B"]` |

### B.3 明确不负责

| 不做什么 | 为什么不由 B 做 | 该由谁做 |
|---|---|---|
| 检索/下载文献 | 网络副作用只归 A（`search.*` 的 `roles=("A",)`） | **A** |
| 判断一条关系"值不值得研究" | B 抽的是**表述**，不是**价值**；价值判断需要图上结构 | **C** → **D** |
| 决定两个概念该不该合并（当只有**结构**证据时） | 结构重复只是**候选**；`proposal="review"` 是"不得据此合并" | **C** 提候选，**B** 决定，**人**在只有结构证据时确认 |
| 改自己的历史产物（把 `relations` 行删掉） | 关系行一旦落库就有下游引用（`documents` 的 `rel:` 引用）；删除会让引用悬空 | 只能 `status ∈ {active, suspect, rejected}`（`schema.status`），**不许删** |
| 发检索请求（"这里缺证据，帮我再找"） | B 的动作里没有"提交请求"；它只能**接受** `reprocess_requests` | **D**（`submit_gaps`）/ **C**（`gaps(submit_requests=True)`，由编排层调） |
| 审校自己的抽取质量 | 自己审自己无法区分"发现"与"掩盖" | **H**（只读） |

### B.4 工具面（40 个，实测）

**现读**：`python -m agentflow.cli tools --role B`；五格（总数 / `side_effect` / `external` / 需审批）与逐件清单、拿不到什么都见附录 §B.4 —— 那里逐格现算，本节不抄会变的分份数。

### B.5 状态机（**只留主转移表**；其余约束表/反例表/第二三个状态机见附录 §B.5）

**(a) `literature.processed`**

| 迁移 | 允许？ | 谁拦 |
|---|---|---|
| `False → True`（整篇抽完） | ✅ | B 的 `run_once` 领取路径（续跑完成时同一笔事务翻真并清游标） |
| 被关系引用的文献保持 `False` | ✅（合法写路）/ ❌（无机器证据） | 未处理也可以有关系，条件是来自合法写路：预算停止的 `extract_resume` 游标 / 候选期抽读的 `download.note` 回执。两条都没有 ⇒ `verify.lit_not_processed`（error，关系写在读之前）；有 ⇒ warning（不是坏数据），读数看 `unprocessed_literature` |

### B.6 预算与终止条件

| 循环 | 上限 | 出处 | 用尽时 |
|---|---|---|---|
| `AgentB.run(max_docs=…)` | 调用方给；CLI `--max` 默认 1 | `cli.build_parser` | 正常返回 |
| `run_reprocess(max_requests=…)` | 调用方给 | `agent_b.run_reprocess` | 正常返回 |
| 单关系重抽取 | `max_reprocess_per_relation = 2` | `interactions.DEFAULTS` | `admit_reprocess_request` 拒绝（**返回理由，不静默**） |
| 关系判重：强重复 | `dup_strong = 0.92` | `config.yaml:30` | ≥ 阈值 → **拒绝写入** |
| 关系判重：复核档 | `dup_review = 0.72` | `config.yaml:31` | `[0.72, 0.92)` → 写入但标 `suspect` |
| 引文回验放宽 | `quote_widen_pages = 1` | `config.yaml:33` | 超出即 `quote_not_found`（**不许全文兜底**：`allow_fulltext_quote_fallback=false`，`config.yaml:36`） |
| 单关系概念数 | ≥ 2（`too_few_concepts`） | `verify.verify_all` | error |

> **硬纪律（FC-11）**：`quote_widen_pages` / `allow_fulltext_quote_fallback`
> **必须由写入方（B）与复核方（`verify --deep`）共用同一份配置**。
> CLI 的 `cmd_verify` 逐字实现了这条（`cli.cmd_verify`）。
> **但 `QuotePolicy` 统一配置对象仍不存在**（实测 0 命中）——
> 现在的保证靠"两处都从 `config.yaml` 取"，不是靠类型强制。

### B.7 三态与失败模式（“已知会犯的错”明细见附录 §B.7）

B 的"没有结果"逐个列：

| 场景 | 三态形态 | 依据 |
|---|---|---|
| **引文逐字找到了** | `quote_verified=True` | `schema.quote_verified` |
| **引文逐字找不到（在声明的页码里）** | `quote_verified=False`，`quote_check.reason="quote_not_found"` | `quote_not_found` |
| **页码未知** | 不做全文兜底（除非显式允许）；`reason="not_found_page_unknown"` | `LESSONS.md` E2 / N7 |
| **空引文** | **不许因为"没得比"判通过**（`"" in "abc"` 是 `True` ⇒ 必须显式挡） | `LESSONS.md` E3 / N6；`reason="empty_quote"` |
| **文献无文本层（扫描版）** | `quote_verified=None`，`reason="no_text_layer"` | `README.md:177-178` |
| **重新抽取失败** | `verify.reextract_failed`（warning）；B 侧记 `unreadable` + `last_mine_error` | `verify.verify_all` |
| **文件不存在 / path 为 null** | 记 `unreadable`，**不是** `quote_verified=False` | `agent_b.AgentB.run_once` |
| **`tools=None`（未接线）** | ❌ **历史最尖锐缺陷**：D 曾走"无工具"降级并**静默返回空**，报告写成"未能取到任何关系表述——这本身就是一个重要事实" | `LESSONS.md` P3 / P10；`draft/13` §8 |
| **矛盾闸门没跑** | `conflict_checks_skipped` 单独计数；`checked=False` | `agent_b.BRunResult` |

### B.8 不变式

- `concept_ids` 升序去重且 ≥ 2 个。
- 概念代号真实存在。
- `concept_group_key` 与 `concept_ids` 一致。
- `lit_id` 存在；该文献 `processed=false` 时，关系必须来自合法写路（预算停止的续跑游标 / 候选期抽读回执）——两条机器证据都没有 ⇒ `lit_not_processed`（error），有 ⇒ warning 且读数 `unprocessed_literature` 点名。
- 页码 `start ≤ end`。
- 同概念组内无逐字重复引文。
- `related_concepts` 与从关系表重算一致。
- `related_concepts` 升序、不含自身、不悬空。
- 数组字段已声明集合/序列（FC-05）。
- `--deep`：每条引文回到原文逐字核。

### B.9 接口

- **能被谁召唤**：`M`（`capabilities.ALLOWED_EDGES`）、`A`（§A.9）、`D`（§D.9）、
  `E`（§E.9）。**`F` 不能召唤 B**（2026-11-07 裁定删 `F→B`；旧文多写一个 `F` 是丁类过时）。
- **B 能召唤谁**：`C D H L V`（`capabilities.ALLOWED_EDGES`）—— "整理完请 C 看图的形状"；`H` 是 2026-10-14 加的（语义档引文回验由 H 判），`V` 是 2026-10-13 加的（采信链第一环把收录进台账的证明直接交给 V 逐行走查），`D` / `L` 是 2026-10-22 加的（`B→D`：形式化暴露的缺陷严重时 B 通知 D 开展研究；`B→L`：L 的唯一入口）。
- **入参从哪来**：
  - `literature` 的 `processed=false` 行（A 写入）
  - `reprocess_requests` 的 `pending` 行（C 的 `structural_duplicates` → D/E/F 提交；
    `REPROCESS_REASONS` 受控）
  - `config.yaml` 的 `agent_b.*` 阈值（`dup_strong` / `dup_review` / `quote_widen_pages` /
    `allow_fulltext_quote_fallback`）
- **产出被谁消费**：
  - `statements`（含 `kind="concept"` 的概念行）/ `relations` → **C**（图）、**D**（研究问题）、**E**（断言）、**G**（引用）、**H**（审校）
  - `relations.quote_verified` → **C** 的路径评分（`score_breakdown` 里 `quote_verified` 是最强信号，`DESIGN-ROLES.md` §5.4）
  - `suspect` → **D** 的矛盾裁决（I2）

### B.10 自检入口

**命令**：`$env:PYTHONPATH='src'; python -m agentflow.agent_b`。**当次（2026-10-18）**：`[agent_b 自检] 19/19 项通过`；**退出码 0**。
明细（覆盖/未覆盖对照、失败项）见附录「A.10–M.10」与 `draft/archive-SELF-CHECK-FINDINGS.md`（2026-11-22 已退役）。

## C —— 只读图分析

### C.1 一句话定位

**C 把三张知识表变成可读的结构结论**，且**对其它智能体的产出全量只读**（自己的产出照写，见下）。
它回答：**"这张关系图长什么样？哪里是热点、哪里是空洞、哪两条路径最值得下钻？"**

**C 是只读角色 —— 口径是「对其它智能体的产出只读；自己侧的产物可写」**（业主 2026-11-01 的定义；同一口径写在 `specs/c.py` 的 `boundary` 与 `docs/ROLE-GUIDE.md`）：`capabilities.WRITE_SETS["C"] = {"analysis_reports", "search_requests"}` —— `analysis_reports` 是 C 写**它自己说过什么**（`AnalysisReport.persist`，`agent_c.AnalysisReport.persist`）；`search_requests` 是 I3 直连那条通道（`handle` 分派需求时直接建检索请求行）—— **两条都是只读角色的显式登记例外**（`capabilities.READ_ONLY_WRITE_EXCEPTIONS["C"]`），真身是 `specs/c.py` 的 `write_set`；
它**一行 `statements`/`relations` 都不碰**。工具面上的写工具也全部落在自己侧的产物与簿记上（逐件见 §C.8）。

### C.2 职责

| # | 职责 | 判据 |
|---|---|---|
| C-1 | 最热概念榜（度数中心性） | `agent_c.AgentC.hottest` |
| C-2 | 两概念之间的路径 + **逐项信息量评分**（7 项 `score_breakdown`） | `agent_c.AgentC.paths` |
| C-3 | 冷门概念（`degree==0` **单独归一类「完全孤立」**） | `agent_c.AgentC.cold` |
| C-4 | 结构缺口候选（`veto` 与 `score` **分离**） | `agent_c.AgentC.gaps` |
| C-5 | I1 服务面：`neighbors` / `relations_between`（**三态 + 有界**） | `agent_c.AgentC.neighbors` / `agent_c.AgentC.relations_between` |
| C-6 | 矛盾检测（`method="literal"`，`strong`/`weak` 分档） | `agent_c.AgentC.contradictions` |
| C-7 | 结构重复候选（`proposal ∈ {merge, review}`） | `agent_c.AgentC.structural_duplicates` |
| C-8 | 自然语言需求分派（`kind` 可能是 `unknown`，**不可落库**） | `agent_c.AgentC.handle` |

### C.3 明确不负责

| 不做什么 | 为什么不由 C 做 | 该由谁做 |
|---|---|---|
| **写任何知识表** | **这是全系统最硬的一条**：C 一旦能写，它就成了"绕过 B 引文逐字回验"的写入路径 —— 而那是全系统**唯一**能自动发现幻觉引文的地方 | **B** |
| **发起任何召唤**（`ALLOWED_EDGES["C"] = frozenset()`） | 同上：能发起动作 = 能间接产生写入。且工具面里 `graph.gaps` **刻意不暴露 `submit_requests`**（`agent_c.AgentC.register_tools`） | **D** / 编排层 |
| 决定两个结构重复概念**是否合并** | 只有结构证据时 `proposal="review"` —— "**不得据此合并**" | **B**（`decide_structural_duplicate`） |
| 判一条矛盾"谁对" | 字面判据只能给线索；`weak` 档假阳性极高 | **D**（`adjudicate`）/ **人** |
| 决定要不要把缺口变成检索请求 | 候选缺口是**产出**，不是**决定** | **D**（`submit_gaps`）/ 编排层（`gaps(submit_requests=True)`） |
| 写报告以外的东西 | C 的写集只有 `analysis_reports` | — |

### C.4 工具面（42 个，实测）

**现读**：`python -m agentflow.cli tools --role C`；五格（总数 / `side_effect` / `external` / 需审批）与逐件清单、拿不到什么都见附录 §C.4 —— 那里逐格现算，本节不抄会变的分份数。

### C.5 状态机（**只留主转移表**；状态/约束/反例表与其余状态机见附录 §C.5）

C 的产出有两类，状态语义完全不同。

**(a) `analysis_reports`（C 的产出登记行）**

| 迁移 | 允许？ | 谁拦 |
|---|---|---|
| 新建一行 | ✅ | — |
| 改已有报告行 | ❌ | C 的能力表里**没有** update 类动作（`capabilities.CAPABILITIES`） |
| 落库 `kind="unknown"` | ❌ | `schema.REPORT_KINDS` 校验 + docstring 明写 |

### C.6 预算与终止条件

| 循环/上限 | 值 | 出处 | 用尽时 |
|---|---|---|---|
| 路径条数 | `max_paths=5`（默认） | `agent_c.AgentC.paths`；CLI `--max-paths` 默认 5 | 截断并置 `truncated=True` |
| 路径最大跳数 | `max_len=4` | `agent_c.AgentC.paths`；CLI `--max-len` 默认 4 | 更长的路径不枚举 |
| 路径重合度 | `max_overlap=0.5` | `agent_c.AgentC.paths` | 高重合路径被过滤（"低重合度路径"是需求） |
| 服务面 BFS 深度 | `SERVICE_MAX_DEPTH`（schema 上限） | `agent_c.SERVICE_MAX_DEPTH` | 参数校验拒绝更大值 |
| 服务面节点数 | `max_nodes` | `agent_c.AgentC.register_tools` | `truncated=True`（**不静默截断**） |
| 结构重复枚举 | `structural_duplicate_max_pairs = 200` | `interactions.DEFAULTS` | 到上限给 `truncation_notice` |
| 缺口直连 A（I3） | `max_gap_requests_per_run = 3` | `interactions.DEFAULTS` | 逐条拒绝并**留理由**（自检实测："被拒=1 条，示例理由=本次 gaps 已达每轮上限 max_gap_requests_per_run=3 ⇒ 未提交。"） |
| 全局在途请求 | `max_inflight_requests = 20` | `interactions.DEFAULTS` | 在途到上限 ⇒ 新增=0、被拒=4（自检实测） |
| 评分阈值 | `threshold_high=3.0` / `threshold_medium=1.5` | `agent_c.DEFAULT_THRESHOLD_HIGH` / `agent_c.DEFAULT_THRESHOLD_MEDIUM` | 分档为 high/medium/low |
| **缓存** | 无 | — | C 每次重新构建图索引（`graph.build` docstring：可自行构建） |

> ⚠️ **C 的"预算截断"是全项目三态纪律的四个动机之一**（`DESIGN-CONDUCTOR.md:116-118` 逐字）：
> "本项目在**引文校验、OCR、D 溯源、C 预算截断**四处都踩过'把没做与做了没结果折叠成同一个值'的坑"。
> 现在 `truncated` 是显式字段，自检也断言它（"另有 23 条中等以上置信度候选超出 limit=6 未展开（已在统计中计数）"）。

### C.7 三态与失败模式（“已知会犯的错”明细见附录 §C.7）

| 场景 | 三态形态 | 依据 |
|---|---|---|
| **必须给 `truncated=True` + "另有多少条未展开"** | 实测自检输出逐字："另有 23 条中等以上置信度候选超出 limit=6 未展开（已在统计中计数）" | `LESSONS.md` P3(d) |
| 一条 high 都没有 | 报告**必须明说**"没有找到高信息量路径"，**不许硬凑** | `LESSONS.md` M9；`DESIGN-ROLES.md` §5.3(2) |
| 概念代号不存在 | `checked=True` + `reason="该代号不在概念表里"`（**不是 `checked=False`**） | 自检实测通过 |
| 邻域超 `max_nodes` | `truncated=True`，**不静默截断** | 自检实测通过 |
| 无边 | `checked=True, empty=True` | 自检实测通过 |
| **`graph.gaps` 的 `veto` v.s. `score`** | 引文校验全失败的候选**必须被 veto 剔除**，不许靠正向分抬回 medium | FC-26；`DESIGN-ROLES.md` §5.3(4) |
| `graph.build` / `graph.stats` 没查到 | ❌ **无 `checked` 位**（INVENTORY 总表"三态位=无"） | ⚠️ 未落地 |
| 矛盾 false positive | `strong`/`weak` 两档；**只有 `strong` 允许驱动 `status="suspect"`** | `draft/13` §8.1（旧版 24% 假报警率） |

### C.8 不变式

- 报告 markdown 文件存在。
- 报告行 ID 唯一。
- 数组字段已声明。
- **C 不能写知识表**（`statements` / `relations` / `literature` 零写入点）。
- **C 对其它智能体的产出只读；自己侧的产物可写**（业主 2026-11-01 的定义）：工具面上的
  `write_local` 全部是自己侧的产物与簿记 —— `analysis.register_report`
  （`tools/base.py` 的 `READONLY_CALL_EXCEPTIONS['C']`，写面钉死在 `analysis_reports`
  一张表）+ 7 件 `clock.*` + `conductor.ack` / `conductor.post_task`（`UNIVERSAL_TOOLS`，
  只写通信与簿记）；另有一条登记例外：调用方开 `submit_requests=true` 时 `graph.gaps` 写
  `search_requests`（那件声明 `read`，不在 `write_local` 里）。
  > 旧文写"1 个写工具 / 拿不到任何 `write_local`"是**通用写工具（`UNIVERSAL_TOOLS`）进册
  > 之前**的读数（那之后那两句按字面就不成立了）。自己侧的逐件清单以附录 §C.8 的现读为准。
- **C 不召唤任何角色**（`ALLOWED_EDGES["C"] = frozenset()`，2026-10-20 业主裁定：
  改回 C 无出边、由 D 唤起 C）—— 它的报告随返回值交给派它的人，不需要一条出边。

### C.9 接口

- **能被谁召唤**：`M`（`capabilities.ALLOWED_EDGES`）、`B`（§B.9）、`D`（§D.9）、
  `F`（§F.9）、`G`（§G.9）、`L`（§L.9，形式化的缺陷梳理那条边）。**C 也能被 `A`/`E`/`H` 召唤吗？不能。**
- **C 能召唤谁**：**没有人**（`ALLOWED_EDGES["C"] = frozenset()`，2026-10-20 业主裁定：
  改回 C 无出边、由 D 唤起 C —— 候选更短路径由 D 自己派 C 来要，C 的汇报就是它的返回值；
  **写面一个字没动**，只读身份不变）。2026-10-19 那一版曾写着"只有 `D`"，已撤回。
- **入参从哪来**：`statements`（含概念行）/ `relations` 表（B 写入）；`request` 原文（人/编排层给的）。
- **产出被谁消费**：
  - `analysis_reports` 行 + `manuscripts/C/c-analysis-*.md` → **D**（`ingest` 把它消化成研究问题）
  - `candidate_gaps` → **D** / 编排层 → `search_requests`（I3）
  - `structural_duplicates` 候选 → **B**（`decide_structural_duplicate`）
  - `contradictions` → **D**（I2 裁决）

### C.10 自检入口

**命令**：`$env:PYTHONPATH='src'; python -m agentflow.agent_c`。**当次（2026-10-18，F-1/F-2/F-3/F-7 修后复跑）**：`自检断言：46/46 通过` + `SELF-CHECK DONE（agent_c）：46 项通过 / 0 项失败`；**退出码 0**。
汇总行与退出码**同源**（任一 `[FAIL]` ⇒ `SELF-CHECK FAILED` ⇒ 退出码 1）；判据在 `tests/test_selfcheck_exit_codes.py`（子进程 + 注入失败负控）。
明细（覆盖/未覆盖对照、失败项）见附录「A.10–M.10」与 `draft/archive-SELF-CHECK-FINDINGS.md`（2026-11-22 已退役）。

## D —— 研究

### D.1 一句话定位

**D 把 C 的分析结论变成"研究问题"，并在证据就绪时给出带置信度的回答**。
它回答：**"这个结构缺口值不值得研究？现在证据够不够？不够的话该问谁？"**

### D.2 职责

| # | 职责 | 判据 |
|---|---|---|
| D-1 | 把 C 报告消化成研究问题（**内容键去重**） | `ingest` / `agent_d.ingest_detailed`；去重键 `(kind, 排序后的 related_relation_ids)` |
| D-2 | 用**可核实判据**判断"知识不足" | 三条：`a_no_keyword_hit` / `b_low_degree_unverified` / 矛盾（`DESIGN-INTERACTIONS.md` §6.4） |
| D-3 | 向 A 提问（把缺口变成 `search_requests` 行） | `agent_d.submit_gaps`；配额 `max_requests_per_question=2`、`max_total_requests=20` |
| D-4 | 复查在途请求与文献消化进度 | `agent_d.AgentD.poll`；`poll_waiting` 纯只读 |
| D-5 | 溯源（L1/L2/L3） | `agent_d/trace_question.py` / `agent_d/trace_l3.py`（M7 起一个动作一个文件） |
| D-6 | 裁决矛盾（I2 闭环） | `agent_d/adjudicate.py`；`max_rounds_per_contradiction=2` |
| D-7 | 对证据就绪的问题写出带**置信度**的结论 | `agent_d/research.py`；置信度**不许拔高** |
| D-8 | 渲染研究报告 | `agent_d/write_report.py` |
| D-9 | 按问题向 C 点菜 | `agent_d/probe_c.py`；`max_c_neighbor_queries=2` / `max_c_pair_queries=2` |

### D.3 明确不负责

| 不做什么 | 为什么不由 D 做 | 该由谁做 |
|---|---|---|
| 检索/下载 | 网络副作用只归 A | **A** |
| 抽概念/关系 | 知识生产归 B；D 只读关系表 | **B** |
| 改关系的 `status`（把 `suspect` 改 `active`） | D 的写集是 `{research_questions, search_requests}` —— **`relations` 不在里面**（真身 `specs/d.py` 的 `write_set`；`capabilities.py` 的注释逐字写着"D 的 `relations` 是读"）⇒ 这一步 D 做不了 | 写者是 **B**（重抽取；裁决只把关系当输入读） |
| 做实验/形式化 | 实验需要子进程与脚本，是 E 的职责 | **E**（`D → E`） |
| 立项攻坚 | 攻坚有独立的三维预算与终止条件，必须唯一主人 | **F**（`D → F`，I10 升级） |
| 写稿件 | 稿件有话术/引用格式/降级规则 | **G** |
| 审校自己的结论 | D 是产出者 | **H** |

> ✅ **批 R27 按代码改正（原文与它上面那一行都写着"D 的写集包含 `relations`"，现算不是）**：
> 现算 `capabilities.WRITE_SETS["D"] = {research_questions, search_requests}`
> （真身 `specs/d.py` 的 `write_set`），而 `capabilities.py` 的注释逐字写着
> "**D 的 `relations` 是读**"；`agent_d/core.py` 里唯一写 `relations` 的地方是
> `_selftest`（自检夹具，不在生产路径上）；`agent_d/adjudicate.py` 只把关系当**输入**读。
> ⇒ "研究角色能改知识表"这条**越界面今天不存在**，改关系状态的仍是 B
> （与上面那张表里"改关系的 `status`"那一行的口径一致）。
> 原文还写着"本次**未逐行核实** `agent_d.AgentD.adjudicate` 改了什么字段" ——
> 本批核实的结果是它**什么都不改**。这一处与 `draft/108` §四 CS-14 同族：
> 文档里的旧结论比代码慢了一步，而没有任何判据看着它。

### D.4 工具面（58 个，实测）

**现读**：`python -m agentflow.cli tools --role D`；五格（总数 / `side_effect` / `external` / 需审批）与逐件清单、拿不到什么都见附录 §D.4 —— 那里逐格现算，本节不抄会变的分份数。

### D.5 状态机（**全项目唯一在代码里有显式迁移表的状态机** —— `tools/research_tools.py` 的 `LEGAL_TRANSITIONS`）（**只留主转移表**；其余约束表/反例表/第二三个状态机见附录 §D.5）

`tools.research_tools.LEGAL_TRANSITIONS` 的 `LEGAL_TRANSITIONS` **本身就是文档**：

| 从 | 允许到 | 谁拦 |
|---|---|---|
| `open` | `needs_evidence`, `researching`, `dropped` | `research.set_status`（`tools.research_tools.research_set_status`）+ `schema.ResearchQuestion.validate` |
| `needs_evidence` | `researching`, `dropped` | 同上 |
| `researching` | `needs_evidence`, `answered`, `dropped` | 同上 |
| `answered` | **（空）终态** | 同上 |
| `dropped` | **（空）终态**（且**必须写明理由**） | `schema.ResearchQuestion.validate` |

### D.6 预算与终止条件

| 循环/上限 | 值 | 出处 | 用尽时 |
|---|---|---|---|
| 一次 ingest 建多少问题 | `max_questions = 5` | `agent_d.AgentD.max_questions` | 只建前 5 个（**超出部分是否留痕：未核实**） |
| 冷门判据阈值 | `degree_threshold = 2` | `agent_d.AgentD.degree_threshold` | 度数 < 2 且未验证 ⇒ `b_low_degree_unverified` |
| 单问题提问数 | `max_requests_per_question = 2` | `agent_d.AgentD.max_requests_per_question` | 不再提问 |
| 单 run 总提问数 | `max_total_requests = 20` | `agent_d.AgentD.max_total_requests` | 不再提问 |
| L3 下钻文献数 | `max_l3_lits = 3` | `agent_d.AgentD.max_l3_lits` | 截断（**应留痕 —— 未核实**） |
| L2 上下文条数 | `max_l2_context = 6` | `agent_d.AgentD.max_l2_context` | 截断 |
| 矛盾追问轮数 | `max_rounds_per_contradiction = 2` | `interactions.DEFAULTS`；`agent_d.AgentD.max_rounds_per_contradiction` | `adjudicate_contradiction` 返回 `persistent` |
| 矛盾检索请求总数 | `max_contradiction_requests = 10` | `interactions.DEFAULTS`；`agent_d.AgentD.max_contradiction_requests` | 拒绝新请求 |
| 单轮 C 邻居查询 | `max_c_neighbor_queries = 2` | `agent_d.AgentD.max_c_neighbor_queries` | 不再点菜 |
| 单轮 C 成对查询 | `max_c_pair_queries = 2` | `agent_d.AgentD.max_c_pair_queries` | 不再点菜 |
| 单轮 C 矛盾扫描上限 | `max_c_contradictions = 20` | `agent_d.AgentD.max_c_contradictions` | 截断 |
| 单轮裁决数 | `max_adjudications_per_round = 10` | `agent_d.AgentD.max_adjudications_per_round` | 停止裁决 |
| 问题等价类阈值 | `question_jaccard_threshold = 0.6` | `interactions.DEFAULTS` | `find_equivalent_question` 判"这是新研究点" |
| 全局在途请求 | `max_inflight_requests = 20` | `interactions.DEFAULTS` | `admit_search_request` 拒绝 |
| `run_round` 轮数 | CLI `--gap-rounds` 默认 2 | `cli.build_parser` | 正常返回 |

> ⚠️ **FC-19 未落地**（`DESIGN-CONDUCTOR.md` 与 `LESSONS.md` 都点名）：
> **按"D 向 A 问了几次"计的 token 预算没有** —— 全库的 token / 花销计量在
> `tokenmeter.TokenMeter`（`(scope, task)` 一维），写 `usage_ledger` 的入口是
> `TokenMeter.charge()` / `charge_once()`（模型缝 `llmseam` 走后者，每次调用记一笔）。
> `schema.UsageEntry` + `usage_ledger` 表**已有**，`verify` 已有
> `dangling_usage_task` / `usage_task_total_mismatch` 两条检查，
> 但**没有 D/A/B 路径自己往里写**（本次仍未在 `agent_*.py` 里核到写 `usage_ledger` 的调用；
> 旧文那句"`token_meter` / `token_budget` 在 `src/agentflow/**` 里 0 命中"已过期，按代码改正）。

### D.7 三态与失败模式（“已知会犯的错”明细见附录 §D.7）

| 场景 | 三态形态 | 依据 |
|---|---|---|
| **两个参数都不给** | `checked=False`（"**没查 ≠ 查了没有**"） | `verify.evidence_for` 的 `returns`（工具 #53） |
| 给了参数但没命中 | `checked=True` + `experiments=[]` | 自检实测（`agent_e` 自检第 [7] 项逐字："给了参数但没有 ⇒ `checked=True` 且 `experiments=[]`"） |
| 请求已结束但 B 未消化 | `waiting`，reason 逐字："请求已结束，但结果文献还没被 B 消化完（`processed=false`）" | 自检实测 |
| 请求未结束 | `waiting`，reason 逐字："仍有查询请求未结束（A 还没跑完 / 还没跑到）" | 自检实测 |
| **证据足够** | 走 `consider()` → `researching`（**不许什么都不做**）；`research()` 跑完按同一批判据现算收口 —— 判据没触发 ⇒ `answered` 并清空等待集（`research_tools.LEGAL_TRANSITIONS` 里 `researching → answered` 那条边，批 R20 / CS-5） | `LESSONS.md` P2；`tools/research_tools.py` 的状态机表 |
| **置信度不许拔高** | 自检实测：确定性 `medium` + LLM 声称 `high` ⇒ **强制 `medium`** | `DESIGN-ROLES.md` §6.6；自检第 [10] 项 |
| 一致但样本有限 | `medium` + 判据 `a_no_keyword_hit`，结论逐字"证据方向一致但样本有限（且部分引文未通过校验），结论应视为待复核的假设" | 自检实测 |
| 证据不足 | `low` + 逐字"本节的措辞刻意停在「可能存在/尚未证实」，**不作为可引用的判断**" | 自检实测 |
| 内容重复的问题 | 按内容键去重，**已存在时不新建行，把新 `origin` 追加留痕**；实测问题数 4 → 2 | `LESSONS.md` P10 (#8) |
| 记录工具失败 | `last_tool_errors` 必须**可在任何路径上被写入**（曾因惰性创建使"记录失败的代码自己炸掉"） | `draft/13` §8.5；`agent_d.AgentD.last_tool_errors` |

### D.8 不变式

- 概念/关系/文献/请求引用闭合。
- 终态不留等待集。
- 研究问题不建立在被否关系上。
- `research_request_ledger.json` 一致性。
- 实验/计划的 `for_question_id` 真实存在。

### D.9 接口

- **能被谁召唤**：`M`（`capabilities.ALLOWED_EDGES`）、`B`（§B.9）、`F`（§F.9）、`G`（§G.9，**"写稿时发现缺证据 → 回去要"**）。
  `D` 也能被 `E` 召唤（`E → D`，反例回流，§E.9）。入边是 `M` / `B` / `E` / `F` / `G` 五条。
- **D 能召唤谁**：`A B C E F`（`capabilities.ALLOWED_EDGES`）。**不能召唤 G/H。**
- **入参从哪来**：
  - `analysis_reports`（C 的产出）
  - `relations` / `literature`（B 的产出）
  - `config.yaml` 的 `agent_d.*`（**当前 `config.yaml` 里没有 `agent_d` 段** —— 全部走代码默认值）
  - CLI `research --report-id --gap-rounds`（`cli.build_parser`）
- **产出被谁消费**：
  - `research_questions` → **C**（图上对应位置）、**F**（升级立项）、**E**（`for_question_id`）
  - `search_requests` → **A**
  - `manuscripts/D/d-research-*.md` → **G**（写稿的证据）、**H**（审校）
  - 置信度 → **G**（`documents.claims` 的证据等级）

### D.10 自检入口

**命令**：`$env:PYTHONPATH='src'; python -m agentflow.agent_d`。**当次（2026-10-18）**：`SELF-CHECK DONE（agent_d）`；**退出码 0**。
明细（覆盖/未覆盖对照、失败项）见附录「A.10–M.10」与 `draft/archive-SELF-CHECK-FINDINGS.md`（2026-11-22 已退役）。

## E —— 数值实验

### E.1 一句话定位

**E 产出"证据"，且必须标注证据等级**。它回答：**"这条命题，跑一遍算不算支持它？穷举是不是把全域跑完了？"**

### E.2 职责

| # | 职责 | 判据 |
|---|---|---|
| E-1 | 在**独立进程**里跑工作区脚本，登记 `Experiment` 行 | `agent_e.AgentE.run_experiment`；`verify.run_experiment` 工具 |
| E-2 | **计算类方法拿不到 `proof`**：脚本自报 `proof` 会被**降级**为 `cross_check` | 自检实测："脚本自报 proof 被降级为 cross_check"+"notes 里记下了这次越权" |
| E-3 | 崩溃一律记 `inconclusive` + `no_local_evidence` | 自检实测："崩溃 ⇒ inconclusive"、"崩溃 ⇒ no_local_evidence" |
| E-4 | 超时同样记 `inconclusive` + `exit=None` | 自检实测 |
| E-5 | 查已有证据（**三态**） | `agent_e.AgentE.evidence_for` |
| E-6 | **没有形式化这条路径**：`run_experiment(method="formal")` 由动作面第一句以受控理由码 `formal_not_in_e` 拒绝（`AgentE` 上没有形式化方法）；形式化入口归 L | `agent_e/_support.py` 的 `E_NO_FORMAL_REASON`；`specs/e.py` 的动作表 |
| E-7 | 绑定脚本的可复现性（`code_hash`） | `verify.code_hash`；`Experiment.code_hash` |

### E.3 明确不负责

| 不做什么 | 为什么不由 E 做 | 该由谁做 |
|---|---|---|
| 说"命题被证明了" | E 不签命题档：穷举证据可以作为 `proof` 级背书，但成立靠 **V 对 E 报告的真签**（`object_sha256` == 现行那份 `exhaustion.md`）；写侧只写 `signer_required="V"` + `review_state="pending_review"`，`signed_by` 留空，真签只由 `numericproof.exhaustion_backing` 读 V 的台账回答；欠签开 `v-review@` 义务，收工门对活欠账是 blocker；形式化那一路归 **L** | **V**（签 E 的报告）/ **L**（形式化）/ **人** |
| 把 `supports` 当成 `closed` | 实测断言："只有数值证据却标 closed ⇒ schema 抛（FC-22）" | **F** / **G** 的写入被 schema 硬拦 |
| 写稿件/断言 | 断言的话术、引用、降级规则是 G 的 | **G** |
| 决定要不要再跑一个实验 | E 的动作只有 4 个（`capabilities.CAPABILITIES`），**没有"自己决定再跑"** | **F**（`attack.step` 的 owner 分派）/ **D**（`D → E`） |
| 改关系/概念 | E 的写集只有 `{experiments}` | **B** |
| 判断"这条实验的结论值不值得写进报告" | 价值判断在 G/H | **G** / **H** |

### E.4 工具面（42 个，实测）

**现读**：`python -m agentflow.cli tools --role E`；五格（总数 / `side_effect` / `external` / 需审批）与逐件清单、拿不到什么都见附录 §E.4 —— 那里逐格现算，本节不抄会变的分份数。

### E.5 状态机（**只留主转移表**；状态/约束/反例表与其余状态机见附录 §E.5）

**(a) `Experiment` 的二维状态（结果 × 证据等级 × 否定分类）**

| 从 → 到 | 允许？ | 谁拦 |
|---|---|---|
| `supports` + `evidence_kind="cross_check"` → 计划 `closed` | ❌ | `verify.proof_claim_rests_on_weaker_evidence`（error）；自检实测："只有数值证据却标 closed ⇒ schema 抛（FC-22）" |
| `supports` ⇒ `negation_kind="not_proved"` | ✅ | 自检实测通过（"result=supports ⇒ negation_kind=not_proved"） |
| `refutes` ⇒ `negation_kind="disproved"` | ✅ | 但必须给 `counterexample` |
| `inconclusive` ⇒ `negation_kind="no_local_evidence"` | ✅ | 自检实测（崩溃/超时/无结论行三条路径） |
| `evidence_kind="proof"` 但无 `verifier_subject_key` | ❌ | `schema.verifier_subject_key` 抛 |
| 依赖 `status="closed"` 而 `experiment.result="inconclusive"` | ❌ | `verify.closed_dep_on_inconclusive_experiment`（error） |

### E.6 预算与终止条件

| 循环/上限 | 值 | 出处 | 用尽时 |
|---|---|---|---|
| 脚本超时 | `agent_e.timeout` 默认 **600s** | `agent_e.AgentE.__init__`；工具参数 `timeout` | 自检实测："超时 ⇒ inconclusive / exit=None / notes='[run] exit_code=None，**超时**（timeout=1s），runtime=1.031s，脚本 slow_probe.…'" |
| 一次 `run_experiment` 写几行 | **恰好 1 行** | 自检实测："事务性：experiments 5 -> 6"、"一次 run_experiment 只多一行" | — |
| 路径越界 | 必须来自工作区内相对路径 | 自检实测："路径越界被拒绝" | 拒绝 |
| 脚本自报 `proof` | **降级为 `cross_check`** | `verify.run_experiment` 的 `summary` 逐字；自检实测 | `notes` 记下这次越权 |
| 超时/崩溃的退出码 | 崩溃 `exit=3`；超时 `exit=None` | 自检实测 | 记 `inconclusive` |
| 子进程环境 | `env = dict(os.environ)`（**继承完整环境，可联网**） | INVENTORY 4.4（`agent_e.AgentE._run_script`） | ⚠️ **未隔离**（FC-07 的"执行进程"档缺失） |

### E.7 三态与失败模式（“已知会犯的错”明细见附录 §E.7）

**E 是全项目三态纪律**做得最完整**的角色** —— 自检逐条断言了它们：

| 场景 | 三态形态（自检逐字） |
|---|---|
| 两个参数都不给（`evidence_for`） | `checked=False`（没查） |
| 给了参数且命中 | `checked=True` |
| 命中但没有 `proof` | `proved=False` |
| 给了参数但没有 | `checked=True` 且 `experiments=[]` |
| 崩溃 | `result=inconclusive` / `negation_kind=no_local_evidence` / `exit_code=3` |
| 超时 | `result=inconclusive` / `exit=None` / notes 写明"**超时**" |
| 脚本没有结构化结论行 | `inconclusive` / `no_local_evidence` / notes 逐字"脚本未给出结构化结论" |
| 脚本自报 `proof` | `evidence_kind=cross_check` + notes 记下越权 |
| **"查了没有"与"没查"的 reason 不同** | 自检**专门断言**了这一条 |

### E.8 不变式

- `for_question_id` 存在。
- 证据等级不许过度声称（FC-22）。
- 脚本必须有 `code_hash`。
- `refutes` 必须给反例。
- 稿件不得把 `cross_check` 当 `proof`。
- `closed` 的依赖不得指向 `inconclusive` 实验。
- 同 `claim_key` 同口径的数字不许冲突。
- 路径不逃逸工作区。

### E.9 接口

- **能被谁召唤**：`M`（`capabilities.ALLOWED_EDGES`）、`D`（§D.9）、`F`（§F.9）、
  `H`（§H.9：请求核实；形式化归 L，H 没有到 L 的边）。**不是 `G`** —— G 的出边是 `C D H`，
  没有 `E`（2026-11-11 裁定；旧文多写一个 `G` 是丁类过时）。
- **E 能召唤谁**：`B`（"引文不可核实 → 请 B 重抽取"）、`D`（"发现反例 → 回 D"）与 **`V`**
  （穷举证据交 V 会审：V 对 E 的报告真签，`object_sha256`）—— 三条边都在
  `capabilities.ALLOWED_EDGES`。
- **入参从哪来**：`claim` / `claim_key` / `script_path`（调用方给的）；
  `capabilities.CAPABILITIES` 的 params schema 是**唯一**的机器可读契约。
- **产出被谁消费**：
  - `experiments` 行 → **F**（`attack_plans.experiment_ids` / `proof_experiment_ids`）、
    **G**（`documents.claims` 的 `exp:` 引用）、**H**（审校证据）、**D**（`for_question_id`）
  - `evidence_kind` → **G**（断言等级）/ **H**（`overclaim` 检查）

### E.10 自检入口

**命令**：`$env:PYTHONPATH='src'; python -m agentflow.agent_e`。**当次（2026-10-18，F-4 修后复跑）**：汇总行**始终打印**、退出码与它同源 ——
出厂默认（`toolchain.lean_enabled` 关闭）下：`SELF-CHECK DONE（agent_e）：25 项通过 / 0 项失败 / 未查 1 段`，**退出码 0**；
把开关打开（`AGENTFLOW_LEAN_ENABLED=1`，形式化路径真的走检查器）后：`SELF-CHECK DONE（agent_e）：27 项通过 / 0 项失败`，**退出码 0**。
「未查 1 段」是形式化路径在开关关闭时**没走检查器**：那一段改判"当场拒绝、不留行、理由给出 V 的替代路线"，记成"未查"（没查 ≠ 通过 ≠ 失败）。
判据：`tests/test_selfcheck_exit_codes.py`（子进程 + 注入失败负控）。
明细（覆盖/未覆盖对照、失败项）见附录「A.10–M.10」与 `draft/archive-SELF-CHECK-FINDINGS.md`（2026-11-22 已退役）。

## F —— 多轮难题攻坚

### F.1 一句话定位

**F 产出"过程"，且必须有三维预算与终止条件**。
它回答：**"这个难题，我能在有限预算内推进到哪一步？推不动时我如实说什么？"**

### F.2 职责

| # | 职责 | 判据 |
|---|---|---|
| F-1 | 立项（**预算四类键缺一不可，不完整就拒绝创建**） | `agent_f.AgentF.create_plan`；`attack.check_budget` |
| F-2 | 按确定性次序选下一个子目标 | `attack.pick_next_subgoal`（"开始过的优先，卡住的最后"） |
| F-3 | 推进一轮：按 `owner` 分派（E 做实验 / A 提检索 / B 提重抽取） | `agent_f.AgentF.step` |
| F-4 | **C/D 没有可自动调用的推理入口时如实落 `dead_end` + 记 `no_change`，绝不假装做了**（F 不在这一档：推理就是它的工作方式，每轮交四件产物之一） | `attack.step` 的 `summary` 逐字 |
| F-5 | 到终止条件时交 `best_partial`：**不是失败，也不是成功** | `status="stalled"` |
| F-6 | 数值实验**不许关闭子目标**（FC-22） | 自检实测："数值实验**不许**关闭子目标（FC-22）" |
| F-7 | **写证明手稿**（`manuscripts/F/f-proof-<稿号>.md`），末尾带 `## 依赖` 三列必填表（引文 / 命题号 / 第几步；路径号不进稿、由 B 收录时分配；老盘带路径号那一列的四列仍读得回）；手稿要过秘书洗稿才算可交（缺那一节就补空的、有引用的核号、洗不干净打回）（2026-10-27 口径） | `agent_f.manuscript.proof_manuscript` / `depsection.render_dependency_section`；`tests/test_dependency_face_is_read_from_f_manuscript.py`、`tests/test_f_secretary_washes_dependencies.py` |

### F.3 明确不负责

| 不做什么 | 为什么不由 F 做 | 该由谁做 |
|---|---|---|
| 自己"想数学" | **（2026-10-27 口径）推理就是 F 的工作方式，不是开关** —— 业主 2026-10-26 裁定逐字：「没有默认开，这个就是F的工作方式，没有开关的说法。」旧文字那句"本轮的 F 是**确定性调度器**，不是推理者"已作废；缺缝时 F 要**明说缺缝**，不许落回"未接线"的死胡同 | **F 自己**（`agent_f.core._seam_missing_round`；`tests/test_f_reasoning_is_its_working_mode.py`） |
| 写知识表 | F 的写集是 `{attack_plans, search_requests, reprocess_requests}` —— `statements` 与 `dependencies` **都不在**（2026-10-26 收口批：命题只经秘书 / B 登记；依赖边由 B 读 F 的证明手稿落），概念 / 关系 / 命题一张都不碰 | **B**（概念 / 关系 / 命题的常规登记） |
| 把 `supported_not_proved` 说成 `resolved` | FC-22：无任何 `proof` 时计划状态**只能**是 `supported_not_proved` | schema 硬拦（自检实测："计划状态随之变成 `supported_not_proved`（无任何 proof）"） |
| 无限重试 | `TERMINAL_STATUSES` 含 `stalled`；`stalled` 不可重入 | `tools.attack_tools.TERMINAL_STATUSES` |
| 决定难题值不值得攻坚 | 立项是**D 的升级决定**（I10） | **D**（`D → F`） |
| 审校自己的攻坚过程 | F 是产出者 | **H** |

> ⚠️ **`AgentF._deploy_e` 曾没有降级路径**（`draft/13` §8.6），现已是
> `blocked` + `blocked_reason` 并继续（FC-21 部分落地）。**无
> `run_best_effort` / `run_all_or_nothing` 两种显式 API**（实测 0 命中）。

### F.4 工具面（49 个，实测）

**现读**：`python -m agentflow.cli tools --role F`；五格（总数 / `side_effect` / `external` / 需审批）与逐件清单、拿不到什么都见附录 §F.4 —— 那里逐格现算，本节不抄会变的分份数。

### F.5 状态机（**只留主转移表**；状态/约束/反例表与其余状态机见附录 §F.5）

**(a) `attack_plans.status`**

`ATTACK_STATUSES = ("open","attacking","supported_not_proved","stalled","resolved","abandoned")`（`schema.ATTACK_STATUSES`）。

| 迁移 | 允许？ | 谁拦 |
|---|---|---|
| `todo → in_progress` | ✅ | — |
| `in_progress → closed` | ✅ **仅当有 `proof` 级证据** | FC-22；自检实测 |
| `in_progress → supported_not_proved` | ✅（只有 `cross_check` 时唯一合法终点） | `agent_f._subgoal` |
| `in_progress → blocked` | ✅（**必须写 `blocked_reason`**） | `schema`；自检实测："卡点写进 `blocked_reason`（不许静默卡住）" |
| `closed → in_progress` | ❌（终态不可重入，自检实测） | `agent_f._subgoal` |
| `blocked → in_progress` | ✅（若卡点解除） | — |

### F.6 预算与终止条件（**FC-18 的落地核心**）

`tools.attack_tools.DEFAULT_BUDGET`—— **四类键必须都在**：

| 键 | 默认值 | 维度 | 缺了会怎样（`tools.attack_tools.check_budget` 逐字） |
|---|---:|---|---|
| `max_rounds` | **6** | 生命周期总量 | "只有轮数上限则单轮可无限扇出" |
| `max_parallel_subgoals` | **2** | 单批规模 | 单轮可无限开子目标 |
| `max_persist_attempts` | **2** | 重试 | 落库可无限重试 |
| `max_depth` | **2** | 嵌套深度 | 可无限派生子计划 |

`check_budget` 的三态（`tools.attack_tools.check_budget`）：

| 输入 | `checked` | `complete` | `allowed` | `reason` |
|---|---|---|---|---|
| `budget=None` | **`False`** | `False` | **`None`** | "没有提供预算 ⇒ **没检查**。注意这与'预算用尽'是两件事" |
| 缺键 | `True` | `False` | `False` | 列出 `missing` |
| 完整 | `True` | `True` | `True` | 回显四类键 |

`tools.attack_tools.can_round`：`rounds_done >= mr` ⇒ `allowed=False, blocked_by="rounds"`；
`depth >= md` ⇒ `allowed=False, blocked_by="depth"`；
**`allowed=False` 可能来自两个不同维度 ⇒ 调用方必须看 `blocked_by`**。

`can_derive` 与 `can_round` **刻意分开**："一个计划'自己还能跑'与'还能再分子问题'是两个独立的问题，
共用一个布尔会让深度到顶的计划被误判成'该停了'。"

**上限用尽时会发生什么**（自检实测）：
1. 先试**提前停止**：连续 3 轮 `no_change` ⇒ `stalled`，`rounds=5 < max_rounds=6`；
2. 关闭提前停止后 ⇒ 真的跑到 `max_rounds`（`rounds=6`）；
3. **两个方向都有测试**（"[PASS] 提前停止关闭时，轮数真的跑到 `max_rounds`（两个方向都测到）"）；
4. `best_partial` **必须非空且如实**；
5. `stalled` 后**不再推进**。

### F.7 三态与失败模式（“已知会犯的错”明细见附录 §F.7）

| 场景 | 三态形态 | 依据 |
|---|---|---|
| 预算没给 | `checked=False` / `allowed=None` / `blocked_by="not_checked"` | `tools.attack_tools.check_budget` |
| 预算不完整 | `checked=True` / `complete=False` / `allowed=False` / `blocked_by="incomplete"` | `tools.attack_tools.check_budget` |
| **`can_derive` 在 `checked is False` 时返回 `blocked_by="incomplete"`** | ❌ **已知折叠**：用"不完整"这个标签表示"没检查"，**正是模块 docstring 自己警告的那种折叠** | INVENTORY 4.5#12 |
| 子目标未接线 | `action="no_change"` / `outcome="no_change"` / detail 明说"未推进" | 自检实测 |
| 同一未接线子目标 | `in_flight` 过滤 ⇒ **不会被反复重选** | 自检实测 |
| 计划不存在 | `ok({"checked": False, "reason": "计划 … 不存在 ⇒ **没查**"})` —— 信息诚实但 `res.ok is True` | INVENTORY 4.3(c) |
| 数值实验想关子目标 | ❌ schema 抛 | 自检实测 |
| 只有数值证据却标 `closed` | ❌ schema 抛 | 自检实测 |

### F.8 不变式

- `for_question_id` 存在。
- `parent_plan_id` 存在。
- `experiment_ids` 存在。
- `stalled` 必须写 `best_partial`。
- `blocked` 子目标必须写 `blocked_reason`。
- `history` 轮次单调不减。
- 预算四类键齐全。

### F.9 接口

- **能被谁召唤**：`D`（§D.9，I10 升级）—— `M` 不直连 F（走 `M→D→F`），`G` 也到不了它；入边只有 `D`。
- **F 能召唤谁**：**`A C D E V`**（`capabilities.ALLOWED_EDGES`）—— "攻坚需要一切"；`V` 那一格是
  **F 交出证明时由 V 签字**（2026-10-06 加的 `F→V`；2026-10-23 加 `E→V` ⇒ 今天 V 的入口是 `F` / `B` / `E` 三个）。
  **2026-11-07 业主裁定**（逐字：「裁去F到B的直接出边，防止向下交稿，F只能向上通过D向B交稿」＋
  「向上的意思是F向父代理D交稿」）⇒ 删 `F→B`、加 `F→D`；2026-11-05 那句「取消出边 F→D」已被这一笔取代。
  **不能召唤 G/H。**
- **入参从哪来**：`attack_plans` 行（F 自己写）+ `capabilities.CAPABILITIES` 的 4 个动作 schema。
- **产出被谁消费**：
  - `attack_plans` → **D**（`attack.status`）、**G**（写稿读攻坚结论）、**H**（核对 `stalled` 有没有谎报成 `resolved`）
  - `search_requests` / `reprocess_requests`（F 提交的）→ **A** / **B**
  - `experiments`（经 E）→ **G** / **H**
- **已知缺口（2026-11-02 查证，本轮不改）**：`agent_f.manuscript.dependency_rows` 的
  `path_group` **恒为 `1`** —— 这不是算错，是口径缺口：F 的产物 schema
  （`attackround.PRODUCT_SPECS["proof"]`）只有 `steps[{text, cites, assumption}]`，没有
  「第几条证明」这一维，`agent_f` 里也 0 处 `proof_no` ⇒ 这个数在 F 这一侧**没有来源**；
  要修得给产物与提示词加一维（改结构），不是改一行。手写的三列表那一侧是好的：B 读
  `depsection.parse_dependency_section` 时按路径号 1..N 落 `used_by="stmt:<号>#pN"`，
  多证明机制在 B / C 那一侧照常成立。

### F.10 自检入口

**命令**：`$env:PYTHONPATH='src'; python -m agentflow.agent_f`。**当次（2026-10-18）**：`SELF-CHECK DONE（agent_f）：失败 0 项`；**退出码 0**。
明细（覆盖/未覆盖对照、失败项）见附录「A.10–M.10」与 `draft/archive-SELF-CHECK-FINDINGS.md`（2026-11-22 已退役）。

## G —— 论文撰写

### G.1 一句话定位

**G 产出"稿件"，每条断言必须带引用**。
它回答：**"这些结论怎么写进一份可审的稿子里？哪些结论只能降级成 Remark？"**

### G.2 职责

| # | 职责 | 判据 |
|---|---|---|
| G-1 | 构造合规断言（**`cross_check` 自动补"不构成证明"**） | `agent_g.compose_claim`；`CROSS_CHECK_DISCLAIMER` |
| G-2 | 登记外部依赖（FC-23）：`closed` 时**先用真实数据核来源** | `agent_g.register_dependency` |
| G-3 | 写 `documents` 行并渲染 markdown | `agent_g.build_document` |
| G-4 | 渲染（不写库、不落盘） | `agent_g.render` |
| G-5 | 按库里当前数据重画 markdown（**不改数据行，只改文件**） | `agent_g.refresh_markdown` |
| G-6 | 按 H 的发现修订稿件 | `agent_g.revise`；改稿开启/推进这一轮（`status=revised`）；「复审收过几次」看 `review_rounds` |
| G-7 | **按体例写正文**（2026-10-18 起；2026-10-24 按 D-40 改口径）：骨架顺序固定、第 3 节每个定理类环境各带分步 `proof`（环境数量由 `statements` 里 kind 是定理类的那几条定：**一条命题对一个环境，不凑数、不拆细**；**不写死下限**）、正文禁令六项、内部编号与计算证据只进附录 A | `specs/g.py::SPEC.brief.policy` 里 2026-10-18 与 2026-10-24 那几条；`papermapping` / `texaudit` 按台账与正文现算；`tests/test_agent_prompts.py` 的冻结摘要 |
| G-8 | **写论文对应表三份**（2026-10-22 业主逐字「G加动作」）：`MAPPING.json` + `MAPPING.md` + 正文附录，先出表、再写正文。参数：`project`（必填，项目根）与 `rows`（必填，对应表的行，正文里每个定理类环境各占一行、多证明每条各占一行）；返回：那一次"写完再读"的读数（`state` / `md_state` / `appendix_state` / `problems`）；副作用：`write_local`（只写 `<项目根>/out/package/` 下三份并把 `\input` 一行放进正文，不入库、不起子进程） | `agent_g/write_mapping.py`；工具 `doc.write_mapping`（内部只调 `papermapping.parse_rows` + `write_package`，写完再 `mapping_reading` 现读） |

> **2026-10-18 起**：论文正文的体例（骨架 / 第 3 节证明线 / 正文禁令 / 附录 A 落点）不再只活在 G 的手感里 —— 它是 `specs/g.py::SPEC.brief.policy` 的四条硬条目，并由 H 的审稿清单逐条对拍（H-8）。G 原有的六条动作职责（G-1…G-6）不变。

> **2026-10-22 起**：G 的第 7 个动作 `write_mapping`（G-8）把"先出对应表、再写正文"那条顺序变成主控能按动作名派的一件。它只加动作面：写集（`documents` / `dependencies` / `review_findings`）、边、`emphasis`、`local_notes` 与 `policy` 一个字都没动；两格参数（`project` / `rows`）的真身在工具层（`tools/doc_tools.py` 的 `doc.write_mapping`：`project.minLength=1 / maxLength=300`、`rows.minItems=1` 且每行必填 `kind/label/env_no/ledger_id/proof_no/file`），动作面只镜像它的约束键，由 `capabilities.assert_capabilities()` 逐键对拍 —— 改工具层的 `minItems` 而不改动作面 ⇒ 导入期当场红（不是「两份抄得一样」，是「一份派生自另一份」）⇒ 反向参数缺口表（`_KNOWN_TOOL_ONLY_PARAMS`）与动作面独有参数表（`_KNOWN_ACTION_ONLY_PARAMS`）都不需要新增登记。

### G.3 明确不负责

| 不做什么 | 为什么不由 G 做 | 该由谁做 |
|---|---|---|
| 审自己的稿 | 自己审自己无法区分"发现"与"掩盖" | **H** |
| 判一条断言是否被证明 | 证明要求 `proof` 级证据：穷举由 E 出、**V 对 E 的报告真签**；形式化由 **L** 跑检查器、V 签 | **E** / **L** + **V** |
| 编造引文 | 该链路已被 schema 硬拦（"没有引用的断言不允许进入稿件"，见自检逐字） | — |
| 把只有数值支撑的结论放进主结果 | 硬性降级规则（`draft/17` §8.3 的 `allowed_use`） —— ⚠️ **该字段在当前 schema 里不存在**（实测 `allowed_use` 0 命中） | 现在只有"自动附加免责声明"这一层保障 |
| 改知识表 | G 的写集是 `{documents, dependencies, review_findings}` | **B** |
| 检索/实验 | 网络副作用归 A；子进程归 E | **A** / **E** |
| 决定依赖"够不够闭" | G 只能**登记**，闭合检查在 `verify` 与 H | `verify.dangling_dep` / **H** |

### G.4 工具面（56 个，实测）

**现读**：`python -m agentflow.cli tools --role G`；五格（总数 / `side_effect` / `external` / 需审批）与逐件清单、拿不到什么都见附录 §G.4 —— 那里逐格现算，本节不抄会变的分份数。

**逐个工具的契约（本批新增的那一件，按实跑如实写）**

- **`doc.write_mapping`**（2026-10-22 新增；`side_effect=write_local`；`external=none`；`roles=G`；需审批）
  - **参数**：`project`（必填，项目根，必须落在工作区内，否则 `bad_project`）与
    `rows`（必填，`minItems=1`；每行必填 `kind` / `label` / `env_no` / `ledger_id` / `proof_no` / `file`，
    可选 `page_or_section` / `citation_loc` / `citation_loc_reason`）。
  - **返回**：`{project,json,md,appendix,rows,state,md_state,appendix_state,problems,reason}`；
    `state` ∈ `pass`（三份与正文逐一对上）/ `fail`（写出了，但逐条 `problems`）/ `unknown`（没有正文，
    表没有可对的东西）。失败：`ok=False` + `kind ∈ mapping_unresolvable`（行读不懂，一行都没写）/
    `mapping_empty`（空表）/ `mapping_not_clean`（写了但现读判不过）/ `io_error` / `bad_project`。
  - **副作用**：只写 `<项目根>/out/package/` 下三份（`MAPPING.json` / `MAPPING.md` / `mapping-appendix.tex`），
    并把 `\input{mapping-appendix}` 一行放进正文；三份全由 `papermapping.write_package` 从同一批行渲染
    （手抄的 md 与附录必然与渲染器逐字对不上）；不入库、不起子进程。

### G.5 状态机（**只留主转移表**；其余约束表/反例表/第二三个状态机见附录 §G.5）

**(a) `documents.status`**

`DOC_STATUSES = ("draft","in_review","revised","accepted","rejected","unresolved_review")`（`schema.DOC_STATUSES`）。

| 迁移 | 触发者 | 允许？ |
|---|---|---|
| `draft → in_review` | H 审校（`review.review_document`，写侧） | ✅ |
| `in_review → revised` | **G** 的 `revise()` | ✅ |
| `in_review → accepted` | H（仅在 `error_count == 0` **且** `dep_checked` 时；由 `review_document` 判并**当场签名**） | ✅ |
| `in_review → unresolved_review` | H 到轮数上限 | ✅ |
| `accepted` → 任何 | — | ❌（`verify.accepted_with_open_error` 会抓"accepted 但有 open error"） |
| `revised → in_review` | H 复审（`verify_fixes`；**复审通过也不再直接回 `accepted`** —— 见下） | ✅ |

### G.6 预算与终止条件

| 循环/上限 | 值 | 出处 | 用尽时 |
|---|---|---|---|
| 审校轮数 | `review_rounds` 上限（H 侧，`review_findings` 的 `verify_fixes` 轮数） | `tools.review_tools.verify_fixes` | `unresolved_review`（**并列出未解决项**） |
| 一次 `build_document` 的断言数 | 无显式上限（`maxItems` 未设） | `capabilities.CAPABILITIES` 的 params | ⚠️ **无上限**（**未核实是否有间接约束**） |
| 依赖登记数 | 无显式上限 | `capabilities.CAPABILITIES` | ⚠️ 无上限 |
| `out_path` | 必须是工作区内相对路径 | `doc.build_document` 的 `summary`："`out_path` 越界即拒绝" | 拒绝 |

> ⚠️ **G 的循环最少**：G 的动作里没有"重试/循环"（`capabilities.CAPABILITIES`），
> 它的终止由**调用方**决定。这与 F（有三维预算）形成对比。

### G.7 三态与失败模式（“已知会犯的错”明细见附录 §G.7）

| 场景 | 三态形态 | 依据 |
|---|---|---|
| `cross_check` 断言 | **自动**补 `CROSS_CHECK_DISCLAIMER`（"不构成证明"），**不靠人写** | `doc.compose_claim` 的 `summary` 逐字 |
| 无引用 | **构造时就抛错**（"不等写库"） | `doc.compose_claim` 的 `summary` |
| 否定未分类 | **构造时就抛错** | 同上 |
| 过度声称 | **构造时就抛错** | 同上 |
| 断言引用不存在的文献 | ✅ **会被拦（已修）**：写入前跑 `check_citations`，坏引用整笔不写、`kind="dangling_citation"`（`scan_claim` 那一层不再是把关者） | `tools/doc_tools.py`（FC-02 第二道闸）；`review_findings` 的 `dangling_citation` |
| 依赖 `closed` 但来源不存在 | ✅ **会被拦**（`register_dependency` 真去核表） | INVENTORY 4.3(a)② 的对比 |
| 文档状态更新失败 | **如实记录而不是假装成功** | `agent_h` 自检逐字："（状态未更新，**如实记录**而不是假装成功：`ValueError: documents.rows[2] 校验失败：claims[claim-9] 没有 citations`）" |

### G.8 不变式

- 断言必须有引用。
- 引用必须能解析（`rel:` / `lit:` / `exp:` / `eval:`）。
- 未知引用种类。
- 不得引用被否关系。
- 引用 `suspect` 关系。
- 不得过度声称（FC-22）。
- `proof` 断言的所有依赖必须闭合。
- `proof` 断言不得挂在被证否的依赖上（§9）。
- `proof` 断言不得挂在尚未裁决的依赖上（§8）。
- 依赖悬空。
- 依赖本身被证否 / 有争议。
- 命题的出处（文献 / 稿件）必须存在。
- 承重链不得缺环（`derived_from`）。
- `proof` 级命题不得压在不可用的命题上。
- `active` 的文献命题必须逐字回验过。
- `closed` 依赖不得指向 `inconclusive`。
- 依赖的 `used_by` 指向的稿件存在。
- 数组字段已声明。

### G.9 接口

- **能被谁召唤**：只有 `M`（`capabilities.ALLOWED_EDGES`）。**`H` 不能召唤 G**（2026-11-11 裁定把
  H 的出边收成 `A E`；旧文多写一个 `H` 是丁类过时）。G 不能被 A/B/C/D/E/F 召唤。
- **G 能召唤谁**：`C D H`（`capabilities.ALLOWED_EDGES`，2026-11-11 业主逐字：「更改 G 的出边集为
  C,D,H，H 为 G 的下级不召唤 G」＋「G 想补内容都走 D」）—— 旧文写 `A D E F` 是 11-11 之前的读数。
- **入参从哪来**：`relations` / `experiments` / `analysis_reports`（别人的产出）；
  `capabilities.CAPABILITIES` 的 7 个动作 schema。
- **产出被谁消费**：
  - `documents` 行 + `manuscripts/G/<doc_id>.md` → **H**（审校）、人
  - `dependencies` → **verify**（闭合检查）
  - `revise()` 消费 **H 的 `review_findings`**

### G.10 自检入口

**命令**：`$env:PYTHONPATH='src'; python -m agentflow.agent_g`。**当次（2026-10-18）**：`SELF-CHECK DONE（agent_g）`；**退出码 0**。
明细（覆盖/未覆盖对照、失败项）见附录「A.10–M.10」与 `draft/archive-SELF-CHECK-FINDINGS.md`（2026-11-22 已退役）。

## H —— 审校（只读）

### H.1 一句话定位

**H 产出"发现"，且发现本身必须有证据**，并且**对其它智能体的产出只读**。
它回答：**"这份稿件有没有不合格的地方？改过之后真的改好了吗？"**

**H 是只读角色 —— 口径是「对其它智能体的产出只读；自己侧的产物可写」**（业主 2026-11-01 的定义；同一口径写在 `specs/h.py` 的 `boundary` 与 `docs/ROLE-GUIDE.md`）：自己侧的产物是 `review_findings`（自己的发现）
与 `documents.status`（只改状态，**改不了任何一句断言**），落库走四件**登记过的代理**
（`review.review_document` / `review.verify_fixes` / `review.report` / `review.record_finding`）。
表级例外由 `capabilities.READ_ONLY_WRITE_EXCEPTIONS["H"]` 逐字登记，工具级由
`tools/base.py` 的 `READONLY_CALL_EXCEPTIONS["H"]` 逐条登记。

### H.2 职责

| # | 职责 | 判据 |
|---|---|---|
| H-1 | 对一份稿件做全量机械审校 | `review.scan_document`（工具，`none`） |
| H-2 | 落发现 + 更新文档状态（**必须在被钉死的 `writers` 注册表里**） | `agent_h.AgentH.review`；`review.review_document`（写侧） |
| H-3 | 复审：重跑检查判 `fixed` / 仍 `open`；到上限则 `unresolved_review` | `agent_h.AgentH.verify_fixes`；`review.verify_fixes`（写侧） |
| H-4 | 只读列举发现 | `agent_h.AgentH.list_findings` |
| H-5 | **依赖分级**（FC-13）：`external_unavailable`=warning，`dangling`=error | `tools.review_tools.scan_document`；自检实测逐字 |
| H-6 | 请 G 修订 / 向 A 核引文；**形式化归 L，H 没有到 L 的边** —— 这件事由 B 判断与安排（`B→L`） | `H → G`、`H → A`（`capabilities.ALLOWED_EDGES`）；`H → E` 只用于请求核实，不是形式化入口；`specs/h.py` 的 boundary（「断言能不能形式化由 B 判断」） |
| H-7 | **采信规则**（`draft/37` §16 P2）：采信一条命题只有两条路 —— 正文与 B 的台账**逐字一致**（`statements.quote_verified is True` 且文本可比对）+ E 的背书（`experiments.evidence_kind="proof"`）；两条都不在只能说"这条我采信不了" | 提示词口径（`ROLE_BRIEFS["H"].boundary`）；`tests/test_review_line_prompts.py` 的 H 组事实 |
| H-8 | **按体例逐条打勾**（2026-10-18 起；2026-11-01 改口径）：四条 —— ① 定理那一档**先取读数再判**（`review.scan(kinds=["proofs","ledger_match"], project=…)` 给五个数 + `statement_surplus`；不再拿「proof 环境数 == 台账定理类命题数」当判据，也不再有「≥6」那个数）/ ② 正文内部编号 ==0（**没有机器读数**，自己数并写行号）/ ③ 正文无「数值实验」类小节（**没有机器读数**）/ ④ 有 Abstract＋`\bibitem`（`\cite` 对 `\bibitem` 走 `review.scan(kinds=["cites"])`）＋Appendix A；＋正文禁令六项＋骨架与证明粒度；发现稿子是研究报告 ⇒ 落 error 级 finding、裁决 `rejected`，**不许 `accepted`**。机械读数**不进 finding 台账**（词表里没有那七类）⇒ **`review.scan` 的读数本身就是凭据**（`findings[]` 每条都带 `file` / `line` / `ref`，`scanned` 记这一趟扫了哪些文件）：把读数原样写进你的交付与回报；`review.report` 的 markdown 是 G1–G15 门表，**不含这批读数**，不要指望在那里再落一份 | `specs/h.py::SPEC.brief.policy` 里 2026-10-18 那五条与 2026-11-01 那一条；`review.record_finding` |

> **2026-10-18 起**：H 判的不再只是「说清楚没有」这一档 —— 论文体例的机器可判四条与正文禁令成为**可逐条打勾的审稿清单**（`specs/h.py::SPEC.brief.policy`），任何一条不合格都落 finding；「稿子读起来是研究报告」这一形态的裁决不许 `accepted`（error 级 ⇒ `rejected`，只报 warning 也只能是 `accepted_with_warnings`）。采信规则（H-7）不变。

> **2026-09-30（`draft/28` §199，人批准）**：H 的出边由 `{G}` 扩到 `{A, E, G}`。
> 原状的理由是"审校者若能让别人改数据，它就同时是发现者与修正者" —— 那条理由
> 针对的是**改数据**；而 A 的检索与 E 的数值实验都**不改 H 正在审的那份稿**
> （A 写 `literature`/`search_requests`，E 写 `experiments`）。原来的实际后果是：
> 审校时发现"这条引文对不上"，H 唯一的动作是把问题退回给写稿的 G ——
> 而 G 也未必拿得到那份原文。**H 仍然是只读角色**（`READ_ONLY_ROLES` 未动、
> 工具面未动）：新边只让它"请求核实"，不让它"自己改"。

### H.3 明确不负责

| 不做什么 | 为什么不由 H 做 | 该由谁做 |
|---|---|---|
| **改稿件的任何一句断言** | "若审校者能直接改稿，它就同时是'发现者'与'修正者'，于是**'发现问题'与'掩盖问题'在结构上无法区分**"（`tools/__init__.py` 的模块 docstring 逐字） | **G**（`revise`） |
| 写知识表 | H 的写集只有 `{review_findings, documents}` | **B** |
| 召唤除 A / E / G 以外的任何人 | "审校者若能让别人改数据，它就同时是发现者与修正者"（`capabilities.ALLOWED_EDGES` 逐字）—— 该理由针对"改数据"；A/E 不改 H 审的那份稿（`draft/28` §199） | — |
| 决定一条发现要不要修 | H 只**报**；修与不修是 G/人的决定（`wontfix` 是**人**的判断） | **G** / 人 |
| 判数学对错 | H 的工具只有机械判据（引用/等级/否定/依赖闭合）；**数学正确性不在机械判据的射程内** | 形式化检查器 / 人 |
| 自己造证据 | 每条发现必须带 `evidence`；没有证据的发现是 error | `verify.finding_without_evidence`（error） |

### H.4 工具面（46 个，实测）

**现读**：`python -m agentflow.cli tools --role H`；五格（总数 / `side_effect` / `external` / 需审批）与逐件清单、拿不到什么都见附录 §H.4 —— 那里逐格现算，本节不抄会变的分份数。

### H.5 状态机（**只留主转移表**；其余约束表/反例表/第二三个状态机见附录 §H.5）

**(a) `review_findings.status`**

`FINDING_STATUSES = ("open","fixed","wontfix","disputed")`（`schema.FINDING_STATUSES`）。

| 迁移 | 触发 | 允许？ |
|---|---|---|
| `open → fixed` | `verify_fixes` 重跑检查，**发现消失** | ✅ |
| `open → open` | 重跑发现仍在（自检实测："未解决：✗ 0000 overclaim @claim-1 level=error"） | ✅（复发） |
| `open → disputed` | 人/G 明确不认同 | ✅（`disputed` 也算终结） |
| `open → wontfix` | 人决定不修 | ✅ |
| `fixed → open` | ❌（终态；实测"复审：error 一直不修 ⇒ 到轮数上限必须置 `unresolved_review`"） | `tools.review_tools.verify_fixes` |

### H.6 预算与终止条件

| 循环/上限 | 值 | 出处 | 用尽时 |
|---|---|---|---|
| 审校轮数 | `review_rounds` 上限 | `tools.review_tools.verify_fixes` | `unresolved_review` + **列出未解决项**（自检实测："`verdict=unresolved_review resolved=0 still_open=4 未解决(error)=3`"） |
| 同稿重复审 | **去重**（同一发现不重复落行） | 自检实测："去重：同一份坏稿件再审一次 ⇒ 新增=0 重复跳过=4 finding 行数 5 → 5" | — |
| 每条发现的信息量 | 必须带 `evidence`（含**实际值**） | 自检实测逐字："`unsupported_claim` 的 evidence（必须含实际值）：'`claim_id=claim-9` 的 `citations=[]`（空）'" | `verify.finding_without_evidence`（error） |

> ⚠️ **`review_rounds` 的具体上限值**：本次**未在代码中核到显式常量**
> （`tools.review_tools.verify_fixes` 是"到轮数上限时"的分支，上限来自调用方传入的 `round_no`
> 与稿件行的 `review_rounds`）。**标 `（未核实具体数值）`**。

### H.7 三态与失败模式（“已知会犯的错”明细见附录 §H.7）

| 场景 | 三态形态（自检逐字） |
|---|---|
| **明确传 `dependencies=None`** | `dep_check.checked=False` / `verdict=unverified` / reason 逐字"依赖闭合**没查**（调用方未提供 `dependencies` ⇒ **没查依赖闭合**（不得读成'依赖都闭合'））⇒ 不能判 `accepted`" |
| 未解决发现 | `verdict=unresolved_review` + `unresolved_findings` 列表 |
| 修好后复审 | 逐字"修好后 → 复审 `verdict=accepted resolved=1 still_open=0` 库中状态=`accepted`" |
| **依赖分级** | 逐字"依赖分级（FC-13）：`external_unavailable`=warning（应为 warning）、`dangling`=error（应为 error）" |
| **文档状态更新失败** | 逐字"状态未更新，**如实记录**而不是假装成功" |
| `review.scan_document` 的 `dep_check` 与 `verdict` 矛盾 | ❌ **已知缺陷**（INVENTORY 4.3(a)①） |

### H.8 不变式

- 发现指向的稿件存在。
- 发现必须带证据。
- `accepted` 稿件不得有 open error。
- `proof` 断言的依赖闭合（H 是复核方）。
- 证据等级不得过度声称。
- **H 对其它智能体的产出只读；自己侧的产物可写**（业主 2026-11-01 的定义）：自己侧的产物是
  那 4 件已登记的落库代理（`review.review_document` / `review.verify_fixes` /
  `review.report` / `review.record_finding`），簿记是 7 件 `clock.*` +
  `conductor.ack` / `conductor.post_task` —— 工具面上的 `write_local` 全在这两侧，
  `fs.*` / `table.*` 写工具一件都没有（逐件清单见附录 §H.8 的现读）。
- **H 只召唤 `A E G`**。

### H.9 接口

- **能被谁召唤**：`M`、`B` 与 `G`（`capabilities.ALLOWED_EDGES`；`G→H` 是 2026-11-11 裁定的
  `C D H` 之一）。`D`/`E`/`F` 都不能召唤 H
  —— **"产出者不能指挥审校者"这条一般规则不变**；`B→H`（2026-10-14 业主裁定）是它最早登记的例外
  （`G→H` 是 2026-11-11 的父子边，不是产出者指挥审校者）：
  「回验不应该是十分呆板的逐字验证，而是保持语义相同即可」⇒ **逐字那一档 B 自己走**
  （`quoteverify.check_quote`，不花模型钱，先走它），**逐字不中而语义相同**的由 **H 判**
  （`judge_quote_semantics`），B 拿判定回填 `quote_verified` + `quote_mode="semantic"`
  —— H 仍只读，落库代理仍钉死在 `review_findings` / `documents.status` 上（"判"与"落"分居两处）。
- **H 能召唤谁**：`A E`（`capabilities.ALLOWED_EDGES`；2026-11-11 去掉 `G`，H 是 G 的下级，不许召唤 G）。
- **入参从哪来**：`documents` 行 + `dependencies`（**必须由调用方显式提供**，
  不提供就 `checked=False`）；`capabilities.CAPABILITIES` 的 5 个动作 schema。
- **产出被谁消费**：
  - `review_findings` → **G**（`revise` 按 `fixed_findings` 修改）、人
  - `documents.status` → **G**（`revise` 前要读到 `in_review`）、**verify**

### H.10 自检入口

**命令**：`$env:PYTHONPATH='src'; python -m agentflow.agent_h`。**当次（2026-10-18）**：`SELF-CHECK DONE（agent_h）`；**退出码 0**。
明细（覆盖/未覆盖对照、失败项）见附录「A.10–M.10」与 `draft/archive-SELF-CHECK-FINDINGS.md`（2026-11-22 已退役）。

## V —— 证明级验证（只读）

### V.1 一句话定位

**V 把一份证明按写成后的样子整体重读一遍，给两态结论（成立 / 有毛病）**，并且**对别人的产出只读**。
**签不在 V 手上**：在册档的发签由它的秘书判定并落盘（`out/vsigns/<被审正文的 sha>.json`，一稿一签）；未在册档（命题还没在册）走明文例外 —— 签信封由 V 自己调 `vsigns.issue` 颁发（同一个侧文件），并把三转的判词各写一行 `verifications/pending/<正文 sha>.jsonl`，收方秘书只负责把手稿签块落回去。V 的结论只写进台账（在册是 `verifications/<命题号>.jsonl`，未在册是上面那份 pending 台账）。
它回答：**"这份证明站不站得住？站不住的是哪一步？"**

**V 是只读角色 —— 口径是「对其它智能体的产出只读；自己侧的产物可写」**（业主 2026-11-01 的定义；同一口径写在 `specs/v.py` 的 `boundary` 与 `docs/ROLE-GUIDE.md`）。自己侧的产物是 `verifications/<命题号>.jsonl`（追加式，一行 = 一次审校）与签的侧文件
`out/vsigns/<被审正文的 sha>.json`；它们都是**工作区文件**，所以 `verify.verify_proof` 据实声明
`side_effect=write_local`（2026-11-05 改真），V 拿得到它走 `READONLY_CALL_EXCEPTIONS["V"]` 的逐条例外。
面上其余 9 件 `write_local` 是通用簿记：7 件 `clock.*` + `conductor.ack` / `conductor.post_task`。
`capabilities.WRITE_SETS["V"] == frozenset()`（空集）与 `tools.READ_ONLY_ROLES = ("C","H","V")`
一起说这件事：**在"会写哪几张数据表"这根轴上是只读的，而它确实要落一样东西** ——
两者不矛盾，只是分处两根轴（`schema.TABLES` 是 **17** 张，V 一张都没加；只读约束的是
"不能改别人的东西"，不是"不能有副作用"）。

### V.2 职责

| # | 职责 | 判据 |
|---|---|---|
| V-1 | **I12 冷启动**：每次审校开新会话，只给对象（证明全文）与只读读数；**不给 F 的叙述、不给 store 句柄** | `verifications.cold_start_prompt`（纯函数：签名里没有 `store`/`conductor`/`registry`/`session_root`）；`verify.verify_proof`（工具） |
| V-2 | **I10 硬禁令 + 同段依据**：逐条查无条件前提 / 无依据的步骤 / `易证`·`显然`·`trivial` 这类缝 / 引用的命题是否干净；**每条问题指到那一步** | `verifications.HARD_BAN_MARKERS` / `banned_markers_in`；`verifications.parse_verdict`（`verdict="有毛病"` 必须给 `defect_step`，否则抛 `VerificationError`） |
| V-3 | **I17 整篇重读**：把证明当**一次输入**整体读（"缝正是正确的事实变成错误证明的地方"），不只逐单元核对 | `verifications.cold_start_prompt` 把证明全文整段放进一次调用；`agent_v.AgentV.verify_proof` 一轮一次模型调用 |
| V-4 | 给两态结论并落台账：一行 = 一次审校（`v-NNNN` + 两态结论 + 逐条 findings 带步号 + 被审证明的 `sha256`） | `verifications.record_verification`；`verifications.VERDICTS` |
| V-5 | **签五元位第 3 位**：**只有 `verdict="成立"` 且 findings 里没有未解决的 `error`** 才签；签不了就让它空着 | `verifications.signs_bit3` / `bit3_payload`；`evidencebits.bits_of` |
| V-6 | 只读侧：读回被审的证明全文、列验证台账（回答"这份证明到底审过没有"） | `verify.read_proof`、`verify.list_verifications` |
| V-7 | **退回写在回执里**：把"有毛病"说成可操作的信息（哪一步、缺什么依据、补上之后能不能过），由发件人（F / E / B）自己按那一条改 | 回执（`message` / 判词）；**V 没有出边**（`capabilities.ALLOWED_EDGES["V"] == frozenset()`，2026-11-05 业主裁定「V 不应该有出边」） |

### V.3 明确不负责

| 不做什么 | 为什么不由 V 做 | 该由谁做 |
|---|---|---|
| **写、改证明的任何一句** | V 是判定者："你是判定者，你的产出只有一个两态结论与逐条 findings"（`specs/v.py` 的 `local_notes['敢创新']` 逐字）；能改稿的人不能同时是判它过没过的人 | **F** |
| 判"这条命题值不值得做、下一步往哪儿走" | 那是**方向判断**，不是证明判断；V 的官能表里 `敢创新` 是 `denied` | **D** |
| 稿件级正式审查（体例 / 引用是否得当 / 依赖闭合） | 那是**五元位第 5 位**，owner 是 H；V 只看证明本身 | **H** |
| 写任何一张**数据表**（改别人的东西） | `capabilities.WRITE_SETS["V"] == frozenset()`；`for_role("V")` 把 `fs.*` / `table.*` 一类写工具剥掉。面上的 11 件 `write_local` 全是自己侧或簿记：10 件通用能力（7 件 `clock.*` + `conductor.ack` / `conductor.escalate` / `conductor.post_task`）+ `verify.verify_proof`（V 自己维护的凭据台账与签，逐条登记在 `READONLY_CALL_EXCEPTIONS["V"]`） | **B / D / E / G**（各自的写面） |
| 自己补证据、自己提新方向 | 引用到"不干净的命题"时，缺陷**沿依赖边上溯**并如实报出 —— 修是 F/D 的事 | **F**（改证明）/ **D**（改方向） |
| 拿"看不出来"冒充"审过了" | 它不是两态之外的第三个结论：判不出来 = 没找到缺陷 ⇒ 按「成立」收；缺材料那一档是**没查成**（不落行、如实报），两件事不许折平 | —（结构性禁止） |
| 靠"再问 F 一句"补齐判断所需的信息 | 那会把冷启动绕过去；判不出来就是没找到缺陷 ⇒ 按「成立」收（没有第三个词可以拿来当退路） | — |

### V.4 工具面（30 个，实测）

**现读**：`python -m agentflow.cli tools --role V`；五格（总数 / `side_effect` / `external` / 需审批）与逐件清单、拿不到什么都见附录 §V.4 —— 那里逐格现算，本节不抄会变的分份数。

### V.5 状态机（**只留主转移表**；其余约束表/反例表/第二三个状态机见附录 §V.5）

**(a) 一次审校的迁移（台账里的一行）**

`收到提交 → 冷启动读整篇 → 出 findings → 给两态结论 → 落台账一行（v-NNNN）→
[`成立` 且无未解决 error ⇒ 签第 3 位] → 交回 F`

| 迁移 | 触发 | 允许？ |
|---|---|---|
| `收到提交 → 落台账`（`成立`） | 证明站得住、findings 里没有 `error` | ✅（**并签第 3 位**） |
| `收到提交 → 落台账`（`有毛病`） | 命中硬禁令 / 缺依据 / 引到不干净的命题，且给了 `defect_step` | ✅（**不签**；退回写在回执里、指到 `defect_step` —— 不是唤起 F） |
| `收到提交 → 不落台账`（缺材料） | 报告没落地 / 实验行没有 / ②③ 缺一块 ⇒ **没查成**（业主 2026-11-01：不存在「看不出来」这一档） | ❌ **没查成**（`checked=False` + 理由，台账里不留行） |
| `收到提交 → 不落台账` | 输出不合法 / 取值不在词表 / `有毛病` 没给 `defect_step` | ❌ **没查成**（`VerificationError`） |
| `有毛病 → 收到提交` | F 改过（或没改）再交一次 | ✅（**新的一行**，不覆盖旧行 —— 台账只追加） |

### V.6 预算与终止条件

| 循环/上限 | 值 | 出处 | 用尽时 |
|---|---|---|---|
| 一轮审校的模型调用 | **1 次**（I17：整篇一次读，不逐单元往返） | `agent_v.AgentV.verify_proof` | 没有模型缝 ⇒ `checked=False` + `reason="judge_not_wired"`（**如实报"没查成"**，绝不拿确定性文本假装审过） |
| 同一命题的台账行数 | **不设上限**（只追加；每一轮审校一行） | `verifications.record_verification` | 新的一行，旧行原样保留 |
| 台账读取的条数 | `limit=None` ⇒ 全量；`limit=0` ⇒ **零条**；`limit=n>0` ⇒ 末尾 n 条 | `verifications.list_verifications` | 三态语义（"要零条"与"要全部"是两件事） |
| 终止条件 | 两态结论落台账即终止；**"没查成"不是终止** —— 它不落行、如实报出来 | `verifications.parse_verdict` | 不落行 |
| 命题号 | 必须 **六位十进制**（旧数据里的四位仍可读） | `verifications.verification_ledger_path` | 抛 `VerificationError`（`verify.verify_proof` 回报 `reason="bad_statement_id"`） |

### V.7 三态与失败模式（业主要求的子节名；今天对证明只剩两态，「判不了」那一档已退场）

**两态（对证明的结论，都不是"没查成"）**：

| 结论 | 含义 | 落台账？ | 签第 3 位？ |
|---|---|---|---|
| `成立` | 站得住（findings 为空或只有 `info`/`warning`） | ✅ | ✅（**且** `unresolved_errors == 0`） |
| `有毛病` | 至少一处站不住；**必须**给 `defect_step` | ✅ | ❌ |

（第三档已退场：业主 2026-10-30 逐字「不应该有『看不出来』，『看不出错』就是没毛病」。模型若回那一族措辞，`verifications.parse_verdict` 按「成立（没找到缺陷）」收；缺材料是**没查成**，不落行。）

### V.8 不变式

- **V 对其它智能体的产出只读；自己侧的产物可写**（业主 2026-11-01 的定义）：别人的数据表一张都不写；自己侧的产物是 `verifications/<号>.jsonl` 与签的侧文件（工作区文件）。工具面共 11 件 `write_local`：10 件通用簿记（7 件 `clock.*` + `conductor.ack` / `conductor.escalate` / `conductor.post_task`）+ `verify.verify_proof`（自己的凭据台账与签，`READONLY_CALL_EXCEPTIONS["V"]` 逐条例外）。
- **输出不合法绝不落台账行**。
- **台账只追加、编号由脚本发**。
- **第 3 位只在 `成立` 且无未解决 error 时被签**。
- **冷启动没有句柄**。
- **命题号必须是六位十进制（旧四位可读）**。
- **`limit=0` 是零条**。
- **V 不写任何数据表**（它写自己维护的凭据台账与签：`verifications/<号>.jsonl` / `out/vsigns/*.json`，以及收方秘书落回送审手稿的签块）。
- **V 只能召唤 F**。
- **V 只能被 `B` / `F` 召唤**。
- **V 的只读读数由调用方取好传进来**。

### V.9 接口

- **能被谁召唤**：`B` / `E` / `F`（`capabilities.ALLOWED_EDGES`；`E→V` 是 2026-10-23 加的，`M` 不在里面）；`D` / `G` / `H` / `M` 都不能直接召唤 V。
  V 的**入边**是 `F` / `B` / `E` 三条：F 提交时由 V 签，退回写在回执里（指到第几步、
  缺什么依据），由发件人自己改 —— **2026-11-05 业主裁定「V 不应该有出边」之后不存在
  `V→F` 那条唤回边**；而 `B→V` 是 2026-10-13 加的那条
  （业主逐字：「允许 B 唤起 V。理由是 B 需要初步检验收录的证明」）；`M→V` 曾是 2026-10-18
  加的那条，**2026-10-20 已被业主撤掉**（逐字「派 V 只有 F（自产证明）与 B（文献侧内容）
  两个入口；M 不再直连 V」）。那一句是 2026-10-20 当次裁定的口径；**2026-10-23 又加了 `E→V`**
  ⇒ 今天 V 的入口是三个：`F` / `B` / `E`（矩阵实测，见本节表格）。
  复跑：`python -c "from agentflow import capabilities as C;print(sorted(C.ALLOWED_EDGES['M']))"` ⇒ 不含 `V`。
- **V 能召唤谁**：**没有人**（`capabilities.ALLOWED_EDGES["V"] == frozenset()` —— 2026-11-05
  业主裁定「V 不应该有出边」；它仍可被 `F` / `E` / `B` 唤起）。
- **入参从哪来**：`statements` 行（命题全文与完整假设）+ `proof_text`（不给时从 `statements` 取）
  + 调用方取好的 `readonly_facts`（只读读数：命题现状 / 文献与实验台账摘要 ——
  传字符串而不是传 `store`，是为了让"它能碰什么"在接口上就固定下来，I12 的结构形态）。
- **产出被谁消费**：
  - `verifications/<命题号>.jsonl` 那一行 → **F**（退回时的可操作依据）、
    **收工门**（`reviewed_proof_rows`）、**`evidencebits`**（五元位第 3 位那份凭据）
  - `verify.list_verifications` / `verify.read_proof` → 任何需要回答"审过没有"的只读面
- **动作 schema**：三个动作的 `params`/`returns`/`side_effect`/`handler_name` 见
  `capabilities.CAPABILITIES` 与 `specs/v.py`；`§R0` 的 #67–#69 是它们的逐个契约。

### V.10 自检入口

**命令**：`$env:PYTHONPATH='src'; python -m agentflow.agent_v`。**当次（2026-10-18，F-5/F-6 修后复跑）**：`SELF-CHECK DONE（agent_v）：17 项通过 / 0 项失败`；**退出码 0**。
台账编号是**六位**（`v-000001`；发号点 `verifications.next_verification_id` 走 `schema.format_id`，旧四位号读侧兼容）；五元位第 3 位的 owner **就是 V**（`evidencebits.BIT_OWNERS["reviewed"] == "V"`，实际签名者 `reviewed_by.verifier == "agent-V"`）。
明细（覆盖/未覆盖对照、失败项）见附录「A.10–M.10」与 `draft/archive-SELF-CHECK-FINDINGS.md`（2026-11-22 已退役）。

## L —— Lean 形式化者（只在 Lean 开关打开时存在）

### L.1 一句话定位

**L 把 B 登记的那条命题与它的证明链路忠实搬进 Lean 源码，交给检查器真跑一次，如实报 `verified` / `failed` / `unknown`**，并把这一趟登记成一行 `experiments`（`method="formal"`）。
它回答：**"这条命题写下来还是不是原文那条？机器核过没有？"**

**L 的存在性由 Lean 开关决定**（`leanscope.LEAN_ONLY_ROLES == ("L",)`）：开关关着时它不在角色表里、`formal.*` 一件都不装配、按名取它的每一个入口给受控拒绝（`reason=lean_off`，配置读不懂时是 `lean_unreadable`）、提示词里一个字都不提它，`B→L` 与 `L→C` 都被判 `forbidden_edge`。
**它不是"跑不动的 E"**：E 那条侧路已经不存在 —— `agent_e._support` 的受控拒绝码是 `formal_not_in_e`（`E_NO_FORMAL_REASON`；`formal_moved_to_l` 只是词表里的历史码，E 不再产出它），`AgentE` 上没有形式化方法。桥接层仍然只有一份（`agent_l._CheckFormalL` 继承 E 的 `_CheckFormal`，最终调到 `verify.check_formal` → `formalgw.check_lean`）；L 与 E 的差别只有两处 —— **前置自检闸**，以及"写盘 + 检查 + 三态"收成一个动作。

**产物三样**：盘上的 `code/formal/<声明名>.lean`（带 sha256）与逐步对照 `out/formal-logs/<声明名>.steps.jsonl`（与 E 的实验日志 `out/exp-logs/` 同族，2026-12-16 起；旧落点 `code/formal/` 仍读得懂）、检查器原话与真实退出码、`experiments` 的一行（`method="formal"`）。
前两样不是表行，第三样是 —— 所以写集只有 `experiments` 一格。
那一格的口径是「机器核验与实验台账」：E 写 `numeric` / `symbolic` / `exhaustive_search`，L 写 `formal`（Lean 核验）—— 形式化行落在这张表里不是把它当成数值实验。

### L.2 职责

| # | 职责 | 判据（实现位置） |
|---|---|---|
| L-1 | **忠实形式化**：把 B 的 `statement_full` + `proof_text` 逐句搬进 Lean；每一步在源码里要有一个落点（独占一行的 `-- step <k>`），补的假设用 `-- assume <文本>` 标出，逐步对照写进 `out/formal-logs/<名字>.steps.jsonl`；漏一步或有 `sorry` ⇒ 结论只能是 `unknown` | `agent_l/formalize.py`；`specs/l.py` 的 `formalize` 摘要逐字；`coverage` 的 `steps_total` / `steps_mapped` / `unmapped` / `sorry_lines` |
| L-2 | **真跑检查器**：把源码交给桥接层（唯一实现 `verify.check_formal`）真跑一次，按检查器原话与真实退出码下判；模型的话不许代替检查器 | `agent_l/_support.FORMAL_REASON_BY_TOOL_REASON`；`verifier_output` / `exit_code` |
| L-3 | **三态结论，`unknown` 必带原因**：`unknown` 不许折进另外两档 | `agent_l/_support.THREE_STATES == ("verified","failed","unknown")`；受控理由表 `FORMAL_REASONS_L`（28 个取值） |
| L-4 | **落盘 + 指纹 + 路径守卫**：写 `code/formal/<声明名>.lean`，给 `sha256`；任何越出工作区的路径先拒（`path_outside_workspace`） | `agent_l/core.py` 的 `_resolve`；`FORMAL_DIR`；`DECLARATION_NAME_RX`（声明名同时是文件名，`../` 在写盘之前被拒） |
| L-5 | **自检闸**：任何 Lean 调用之前先过 `leantoolchain` 的五步（解析 / 版本 / 正样例 / 反控 / Mathlib 与图论）；不是 `usable` 时这一趟的全部形式化结论记 `unknown`、不写盘、不起检查器、不连撞同一条错误 | `agent_l/core.py::_lean_selfcheck`；三档理由码 `lean_selfcheck_off` / `lean_selfcheck_unusable` / `lean_selfcheck_unknown`（`SELFCHECK_REASONS`） |
| L-6 | **登记一行实验**（`record`）：按 `statement_id` 读台账正文，再对 `code_path` 的 `.lean` **现跑一次**，把现跑得到的 status / verified / checker / `output_sha256` 写进那一行；调用方给的读数只用于对账 | `agent_l/record.py`；拒绝码 8 个（`RECORD_REASONS`） |
| L-7 | **第 4 位的逐路径凭据**：落 `proof_no` / `proof_sha256` / `path_id` / `path_source`，读侧现算 `{证明号: 状态}` | `evidencebits.formal_by_proof` / `FORMAL_PATH_STATES`；§L.7 的"二维口径"那一段 |
| L-8 | **协作面（只有两条）**：只被 `B` 派；只派 `C` 梳理证明链；形式化失败或对不上时按受控形态汇报给 B（`report` 那一格为 `reported` 才算 B 真的收到了） | `specs/l.py::SPEC.edges == ('C',)`；`agent_l/report.py` + `proofreport.py` |

**(a) 三个动作的契约**（`specs/l.py::ACTIONS` 是真身；工具面 `formal.*` 的同名工具在 §R0 的第 99–101 行）

| 动作 | 参数（**必填**；其余可选） | `side_effect` / `external` | 动作面的 `returns`（`specs/l.py` 原文） |
|---|---|---|---|
| `formalize` | **`claim`**,**`source`**；`declaration_name`, `statement_id`, `proof_no`（`minimum: 1`）, `path_source`（`enum: B / C / L`）, `imports`（string[]）, `timeout_sec` | `write_local` / `exec`（写盘 + 起检查器，审批＝是） | `dict（status / path / sha256 / claim / reason / detail / verifier_output / exit_code / problems / statement_id / statement_source / coverage / faithfulness / steps_path / refused / checker_status / checker_reason / proof_no / proof_sha256 / path_id / path_source）` |
| `check_formal` | **`claim`**；`script_path`（工作区里的 `.lean`，与 `source` 二选一）, `source`（源码全文）, `declaration_name`, `imports`, `timeout_sec` | `read` / `exec`（只读 + 起检查器，审批＝是） | `dict（checked / verified / reason / detail / verifier_output / status / exit_code）` |
| `record` | **`statement_id`**,**`code_path`**；`declaration_name`, `proof_no`, `path_id`, `path_source`, `imports`, `timeout_sec`, `status`, `verified`, `checker`, `verifier_output`, `exit_code`, `for_question_id`, `notes` | `write_local` / `exec`（写一行 `experiments` + 自己再跑一次检查器，审批＝是） | `dict（recorded / experiment_id / statement_id / status / verified / checker / output_sha256 / evidence_kind / statement_evidence_kind_before / statement_evidence_kind_after / verification_required / detail / reason / proof_no / path_id / proof_sha256 / path_source）` |

**工具面的返回声明是逐键清单，动作面那句是给人看的一句话** —— 两者不是同一份东西：`formal.formalize` 的 `returns=` 逐键列出
`{'checked','verified','claim','reason','detail','verifier_output','missing_imports','verifier_status','exit_code','status','problems','lean','lean_path','path','sha256','bytes','declaration_name','written','proof_no','proof_sha256','path_id','path_source','statement_id','statement_source','coverage','faithfulness','steps_path','refused','checker_status','checker_reason','b_library','report'}`（失败时 `ok=False` + `kind(not_wired)`），
`formal.check_formal` 列 `{'checked','verified','claim','reason','detail','verifier_output','missing_imports','verifier_status','exit_code','status','problems','lean','lean_path'}`（受控拒绝那一支多 `refused` / `refusal_reason`，`status` 落 `unknown`），
`formal.record` 列 `{'recorded','experiment_id','statement_id','method','claim','claim_key','status','verified','checker','output_sha256','code_hash','path','evidence_kind','result','negation_kind','exit_code','verifier_output','statement_evidence_kind_before','statement_evidence_kind_after','verification_required','detail','problems','reason','proof_no','path_id','proof_sha256','path_source','refused','refusal_reason'}`。
`capabilities` 的导入期两层对账逐 **property** 比的是**参数**（工具面那三件的 `params.required` 分别是 `["claim","source"]` / `["claim"]` / `["statement_id","code_path"]`，`additionalProperties: false`），返回串两处各自表述 —— 那不是两份实现，是两层各自的声明口径。

### L.3 明确不负责

| 不做什么 | 为什么不由 L 做 | 该由谁做 |
|---|---|---|
| **改写命题的任何一处**（假设、量词、定义、命题的名字） | `specs/l.py` 的 `boundary` 逐字："被改写过的定理即使机器核过，也不是原文那条" —— 加强假设是最容易混过去的一种走偏 | **B**（`statements` 的唯一登记方） |
| 给命题**升档**（改 `statements` 的 `evidence_kind`） | 形式化 ≠ 审过；真拦点是 `store.direct_write_refusal("statements")`（通用写口一律拒）＋ 秘书的 `not_statement_writer`（只有 B 能经那一格落），不是写集 —— 写集只是并发读数 | **V**（签第 3 位）+ **F / B**（登记） |
| 判"这条命题值不值得做、下一步往哪儿走" | 那是**方向判断**，不是形式化判断；L 的官能表里 `敢创新` 是 `minor` | **D** |
| 稿件级正式审查（体例 / 引用 / 依赖闭合） | 那是**五元位第 5 位**，owner 是 H；L 只看这条命题写对了没有、机器核过没有 | **H** |
| 用 `sorry` / `admit` 把接不上的那一步堵住 | 含 `sorry` 的文件会**正常编译通过**，那不是证明；`uses_sorry` 是"查了没通过"，漏一步则连"通过"都没有对象 | —（结构性禁止：漏一步或有 sorry ⇒ `unknown`） |
| 把没跑成的检查写成 `verified` 或 `failed` | 三态纪律：`unknown` 被折进另外两档，读者就分不出"命题可疑"与"我们没验"（`SPEC.brief.signature_error` 逐字） | —（结构性禁止） |
| 自己改台账里的命题、越级找 D 或 V | `specs/l.py` 的 `boundary`：发现命题本身站不住就交回 B（登记）或 D（方向），别自己改别人的结论；越级那两条边不存在（`forbidden_edge`） | **B** |
| 在 Lean 关着时"照样形式化" | 开关关着时 `formal.*` 都不存在；要审一份证明就走**逐行审阅**，并把结论如实记成 `unknown` | **V**（`verify.verify_proof`，逐行走查） |
| 替调用方编一个"这个证明号是谁选的" | `path_source` 只收 `B` / `C` / `L` 三值，空 = 没交代；"谁选的路径"与"谁验的"必须分开 | **B / C / L**（三选一，但必须写明） |
| 决定"验的是哪一份证明"却不给号 | 一个定理有多条证明路径时，不给号就一个字节都不写（`proof_path_unspecified`） | 调用方（`proof_no`） |

### L.4 工具面（Lean 开时 32 个 / 关时 0 个，实测）

**现读**（`AGENTFLOW_LEAN_ENABLED=1`）：`python -m agentflow.cli tools --role L`；五格（总数 / `side_effect` / `external` / 需审批）与逐件清单见附录 §L.4 —— 那里逐格现算，本节不抄会变的分份数。

**构成**（逐件复跑同一命令）：

- **3 件 `formal.*`**：`formal.formalize`（`write_local`）/ `formal.check_formal`（`read`）/ `formal.record`（`write_local`）—— 三件都带 `external="exec"`，`roles=("L",)` 只挂给 L；
- **A–H 共有面那一批**（与附录 §R0.1 的"八角色共有"那一行逐件相同）：通用时钟与 `conductor.ack`/`conductor.escalate`、只读族 `fs.*` / `table.*` / `manuscripts.*` 与 `trace.children` —— 逐件清单只在附录 §R0.1 有一份。
- **共用写工具那一批**：`fs.delete` / `fs.edit` / `fs.move` / `fs.write` / `table.create` / `table.delete` / `table.update` / `conductor.retire_child` / `conductor.void_items` / `conductor.post_task`（逐件见附录 §L.4）。

**工具面比协作面宽，这是事实、不是权限泄漏。** L 名下可以有 `fs.*` / `table.*` / `conductor.retire_child` / `conductor.void_items` 这些通用件（它们与「谁能召唤 L」分处两根轴）；但它的**协作面只有 `B → L → C`**：入边只有 `B`，出边只有 `C`，`M` / `F` / `E` / `D` 都到不了它。`conductor.broadcast` 已于 2026-11-16 全面退场（不再进任何角色面）；`retire_child` / `void_items` 仍在 L 的面里（父子通用工具，不构成新的边）。**不要为了「看起来干净」删这些工具** —— 删工具是改权限面，不是改文档。

**Lean 关着时是 0 件**：`AGENTFLOW_LEAN_ENABLED=0` 下同一个命令给出 `for_role("L") == []` —— 不是"能拿到 0 个工具"，而是"L 不存在"（`leanscope.is_hidden`）。
复跑：`python -m agentflow.cli tools --role L`（Lean 开档；Lean 关档 L 这一格不存在，不是 0）。

> ⚠️ **写集与工具面是两根轴，不许互相冒充**：`write_set == {"experiments"}` 是**并发判据**的输入，不是权限闸 —— 「L 不碰 `statements`」的真拦点是 `store.direct_write_refusal` ＋ 秘书的 `not_statement_writer`（见 §0.6）。`for_role` 的结构性拦截**只针对只读角色**（C / H / V），所以 L 真的拿得到写工具：`fs.*` 4 + `table.*` 3 + 父子通用的 `conductor.post_task` / `conductor.retire_child` / `conductor.void_items` + `formal.*` 2，另加通用能力的 `clock.*`、`conductor.ack` 与 `conductor.escalate`（逐件见附录 §L.4，那里现算）。
> 「L 只写 `experiments`」这件事由**动作面**（`record` 是它唯一的落表动作）与写集读数一起说明，**不由工具层承担** —— E 今天就是同一个口径，把它写成"L 拿不到写工具"是一句假话。

**L 拿不到**：`verify.*` 一件都拿不到（L 不在任何 `verify.*` 的 `roles` 声明里；桥接层那个工具入口
`verify.check_formal` 更是不在册 —— 它已整条删除，只剩同名的纯函数，见 §R0 那条注）、
`graph.*` / `trace.*`（C / D 的图面）、`research.*`（D 的问题台账）、`attack.*`（F 的攻坚）、
`doc.*` / `review.*`（G / H 的稿件与审校）、`search.*` / `ocr.*` / `text.extract`（A / B 的取材与解析）、
`analysis.register_report`、`lit.*`、`conductor.summon`（派活是主控独有的那件）。

### L.5 状态机（**只留主转移表**；L 今天没有下沉到附录的约束表/反例表）

**(a) 一次形式化的迁移**

`收到（B 派 / 用户单条）→ 取台账那一行 → 自检闸 → 写盘 → 起检查器 → 三态 →
[`verified` 且要对账 ⇒ record 落一行] → 交回 B（或派 C 梳理证明链）`

| 迁移 | 触发 | 允许？ |
|---|---|---|
| `收到 → 取台账` | 给了 `statement_id`（按号读 `statement_full` + `proof_text`） | ✅ |
| `收到 → 取台账` | 没给号，但 `claim` 与台账某一行正文**逐字相同且唯一** | ✅（`statement_source` 如实说明用的是哪一条来源；转述过的 `claim` 认不出来 ⇒ 受控拒绝） |
| `收到 → 拒绝` | 号不在册 / 那一行没有正文 | ✅ 受控拒绝（`statement_not_found` / `statement_body_empty`），一行都不写 |
| `取台账 → 自检闸` | 每次调用都过一遍（同一实例只问一次自检读数） | ✅ |
| `自检闸 → 拒绝` | 自检不是 `usable` | ✅ `unknown` + `lean_selfcheck_off` / `lean_selfcheck_unusable` / `lean_selfcheck_unknown`；**不写盘、不起检查器** |
| `自检闸 → 写盘` | 声明名合法（`DECLARATION_NAME_RX`）且路径在工作区内 | ✅（`code/formal/<名字>.lean`，多路径时 `#p2` 起落 `..._p<n>.lean`） |
| `写盘 → 检查器` | 落盘成功 | ✅（真跑；`exit_code` 与 `verifier_output` 原样带回） |
| `检查器 → verified` | 检查器说通过且没有 `sorry`、没有多余公理、声明名对得上 | ✅ |
| `检查器 → failed` | `compile_error` / `uses_sorry` / `extra_axioms` / `decl_mismatch` | ✅（**查了没通过**，是结论不是故障） |
| `检查器 → unknown` | `timeout` / `no_backend` / `tool_crashed` / `import_unavailable` / `source_unreadable` | ✅（**没查成**，必带原因） |
| 三态任一 → record 落行 | 现跑一次对账，与调用方读数一致（`verified` / `failed` 都能落行；`unknown` 没有一次真的检查可登记） | ✅（`experiments` 一行，`method="formal"`） |
| `record → 拒绝` | 读数对不上 / 号不在册 / 多路径未给号 / 产物名与号不符 / `path_source` 非法 | ❌ **一行都不写**（8 个拒绝码见 §L.7） |
| `failed / unknown → 汇报 B` | `formalize` 判出那几档时自己投递（`report.reported` 才是 B 真的收到了） | ✅（B 改证明后重过 V 的签；缺陷严重时 B 通知 D） |
| `verified → 派 C` | 需要把证明摆成依赖链时 | ✅（唯一出边；C 只读，不落库） |

### L.6 预算与终止条件

| 循环/上限 | 值 | 出处 | 用尽时 |
|---|---|---|---|
| 形式化这一路的**模型调用** | **0 次**（形式化是"给源码 + 起检查器"，不是"问模型"） | `agent_l/core.py` 的构造期注释逐字："与 E 同一条纪律：形式化这一路一次模型调用都没有" | — |
| 单次检查器超时 | `timeout_sec` 缺省 **600 s**（`cfg["timeout"]` 可覆盖；每次调用也可显式给） | `agent_l/core.py::_Core.__init__`（`self.default_timeout`） | ⇒ `timeout`（**`unknown`**，不是 `failed`） |
| 自检 | 五步（解析 / 版本 / 正样例 / 反控 / Mathlib 与图论）；同一实例只问一次（`_lean_reading_now` 缓存） | `leantoolchain.selfcheck`；`agent_l/core.py` | 不是 `usable` ⇒ 整趟 `unknown`；同一条失败**只报一行** |
| 失败说明的长度 | 压成一行，上限 400 字符 | `agent_l/_support.one_line` | 真机读数（8 次 `check_formal` 全撞同一件事）就是这条的来历：理由太长时模型每次只读到开头 |
| 终止条件 | 三态之一落地即终止；**`unknown` 也是终止** —— 不重试同一条错误 | `agent_l/_support.THREE_STATES` | 不重试 |
| 同一命题的形式化次数 | **不设上限**（每份证明各自一格：`#p1` / `#p2` / …） | `evidencebits.FORMAL_PATH_STATES` | 新的一格，旧的不覆盖 |
| `experiments` 的行数 | **不设上限**（一次 `record` 一行；`evidence_kind` 由读侧现算） | `agent_l/record.py` | 只追加 |

### L.7 三态与失败模式

**三态（对一次形式化的结论，都不是"没查成"）**：

| 结论 | 含义 | 理由码（`FORMAL_REASONS_L` 的子集） | 落盘？ | 能登记？ |
|---|---|---|---|---|
| `verified` | 检查器说通过，且没有 `sorry` / 多余公理 / 声明名不符 | `verified` | ✅ | ✅（`record` 才落 `experiments` 行） |
| `failed` | 检查器**说了**不通过 | `compile_error` / `uses_sorry` / `extra_axioms` / `decl_mismatch` | ✅（源码在盘上，原话带回） | ✅（那一行会记 `status="failed"`） |
| `unknown` | **检查器没说话**：开关关着 / 自检不过 / 没有检查器 / 超时 / 缺库 | `lean_selfcheck_off` / `lean_selfcheck_unusable` / `lean_selfcheck_unknown` / `no_backend` / `timeout` / `tool_crashed` / `import_unavailable` / `source_unreadable` | 自检闸挡下的**不写盘** | ❌（没有一次真的检查可登记） |

**第四档：受控拒绝（`record` 的 8 个码）** —— 拒绝不是三态之一，它是"这次登记不成立"：

| 理由码 | 触发 |
|---|---|
| `statement_not_found` / `statement_body_empty` | 号不在台账里 / 那一行没有正文 |
| `reading_mismatch` | 调用方口述的 `status` / `verified` / `checker` / `verifier_output` 与刚才现跑的不一致（**不采信**） |
| `artifact_not_lean` | `code_path` 不是工作区里的 `.lean` |
| `proof_path_not_found` | `proof_no` 不在册 |
| `proof_path_unspecified` | 这条命题有两条以上证明而没给号（`formalize` 同样适用：**一个字节都不写**） |
| `proof_path_artifact_mismatch` | 产物名与号对不上（`#p2` 的产物必须是 `..._p2.lean`，否则登记进去的是另一条路径的源码） |
| `bad_path_source` | `path_source` 不在 `B` / `C` / `L` 三值里 |

**(a) 第 4 位（形式化通过）是二维的：`{证明号: 状态}`**

业主 2026-10-22 的裁定逐字：
> 「一个定理有多种证明路径，lean 形式化需指明对哪个路径做了形式化验证，即五元判据有关形式化的那一位也要改成二维列表。但关于一个定理的正确性，但凡任意一个路径通过核验，它就是对的」

四条硬口径：

1. **一条证明一格**：`bits.formal` 的写侧形状是 `{证明号: 状态}`（`bits.evidence.formal_by_proof` 是逐条凭据的口袋），状态取 `FORMAL_PATH_STATES = ("pending","na","failed","verified","stale")`；
2. **汇总按 OR**：任一路径 `verified` ⇒ 汇总那一位是 `verified`（"但凡任意一个路径通过核验，它就是对的"）；**写侧只写四态，`stale` 是读侧产物**（`proof_sha256` 与现行正文不符 ⇒ 那一路径"验过、过期了"）—— 写侧写 `stale` 会被 `evidencebits` 判成越界；
3. **多路径未指明 ⇒ 拒**：`proof_no` 是"验的是第几份证明"（1 = canonical，2 起在同一行的 `proofs` 清单里）；**有两条以上而不给号 ⇒ `proof_path_unspecified`，一个字节都不写**（不替调用方挑一条）；号不在册 ⇒ `proof_path_not_found`。`path_id`（C 给这条路径的显示名，`p<证明号>g<组号>`）只做标记、**不当键**：第 4 位的键只能是证明号。
4. **不借光**：`#p1` 拿到 `verified` 不会让 `#p2` 变成 `theorem` —— 逐条 `(命题, 证明号)` 读的是它自己那一格（判据 `tests/test_formal_bit_is_two_dimensional.py` 的 ②③）。

**(b) 形式化 ≠ 审过：V 的那一签仍然必需**

`record` 只写 `experiments` 一行，**不动 `statements`**。命题的 `evidence_kind` 升到 `proof` 需要两件事同时成立：
L 的形式化（第 4 位）**与** V 的逐行走查签字（`evidencebits.BIT_OWNERS["reviewed"] == "V"`，第 3 位）。
「L 自己把命题写成熟定理」在结构上不成立，但**不是靠写集**：真拦点是 `store.direct_write_refusal("statements")`（通用写口一律拒）与秘书的 `not_statement_writer`（只有 B 能经那一格落）；写集只是并发读数。
**已知不一致（如实记在这里，不靠改文档掩盖）**：`evidencebits.py::BIT_OWNERS` 的 `BIT_OWNERS["formal"]` 今天**仍写着 `E`**，而实际写者是 L（`record` 落的那一行）；
这一格是"第 4 位归谁"的声明，它与 `specs/l.py` / `formal_tools._ROLES_L` 的真身不一致 —— 该由人裁定改哪一处，本文只报读数。

### L.8 不变式

- **L 只在 Lean 开关打开时存在**：关着时角色表里没有它、`formal.*` 不装配、按名取它受控拒绝。
- **入边只有 `B→L`**；**出边只有 `L→C`**；除 B 之外没有任何角色的出边里有 L。
- **「用户指定单条执行」是入口不是边**：`run-agent L` 不经过 `ALLOWED_EDGES`，边表里永远不会有它。
- **写集只有 `experiments`**（并发轴的读数）；「形式化升不了档」的真拦点是 `store.direct_write_refusal` 与秘书的 `not_statement_writer`，不是写集。
- **三态不许折叠**：`unknown` 永远带原因，永远不许写成 `verified` 或 `failed`。
- **检查器原话 + 真实退出码**是形式化证据的唯一凭据（没跑成时 `exit_code` 是 `None`，绝不用 0 冒充"跑过"）。
- **`sorry` 即不通过**：含 `sorry` 的文件会编译通过，但那不是证明。
- **多路径未指明就拒**，不替调用方挑一条；`path_id` 不当键。
- **`record` 不采信调用方读数**（只对账）；不一致 ⇒ `reading_mismatch`，一行都不写。
- **`record` 不写 `statements`**：形式化 ≠ 审过。
- **路径守卫在 `open()` 之前**：越出工作区就拒，不会"成功"。
- **自检不过 ⇒ 不写盘、不起检查器、不连撞同一条错误**（同一条失败只报一行）。
- **两处清单一致**：`specs/l.py` 已登记进 `.noai-paths`（`[category: auth-audit]`），两处必须逐条一致。

### L.9 接口

- **能被谁召唤**：**只有 `B`**（`capabilities.ALLOWED_EDGES["B"]` 里有 `L`；`specs/l.py` 的 `summonable=True` 只说"它可以被召唤"）。
  `A` / `C` / `D` / `E` / `F` / `G` / `H` / `M` / `V` 的出边里都没有 L —— 逐角色判据
  `tests/test_l_collab_surface_is_exactly_this.py`。
  复跑：`python -c "from agentflow import capabilities as C;print(sorted(C.ALLOWED_EDGES['B']), sorted(C.ALLOWED_EDGES['M']))"` ⇒ B 含 `L`、M 不含。
- **L 能召唤谁**：**只有 `C`**（`capabilities.ALLOWED_EDGES["L"] == {"C"}`），用途只有一件：把 B 登记的那条证明逐步摆成依赖链（谁依赖谁 / 哪一步是旁挂 / 哪一步是跳变 / 缺口在哪）。C 只读分析，不落库。
- **「用户指定单条执行」是入口，不是边**：用户用 `run-agent L`（CLI）直接起一个 L，不经过 `ALLOWED_EDGES` —— 所以它**不进边表**，也**不许为它加边**（加边等于把形式化挂成流水线的一环）。这一句与 §0.5 的那一段是同一件事的两个落点。
- **入参从哪来**：`statements` 行（`statement_full` + `proof_text`，按 `statement_id` 取；不给号时只认"`claim` 与台账正文逐字相同且唯一"这一种来源）+ `proof_no` + `path_source`（谁选的路径：B 指定 / 照 C 的建议 / L 自己决定）。
- **产出被谁消费**：
  - `code/formal/<声明名>.lean` + `out/formal-logs/<声明名>.steps.jsonl` → 人复核、`formal.record` 的 `code_path`；
  - `experiments` 那一行（`method="formal"`、`claim_key="stmt:<命题号>"`）→ `evidencebits` 的第 4 位（`formal_by_proof`）、
    `closing` 的收工门、`verify` 的不变式检查；
  - 汇报（`agent_l/report.py`）→ **B 的收件箱**；B 改证明后重过 V 的签，缺陷严重时 B 通知 D（`B→D`）。
- **动作 schema**：三个动作的 `params` / `returns` / `side_effect` / `handler_name` 见
  `capabilities.CAPABILITIES` 与 `specs/l.py`；工具面那三件的逐键契约见 §R0 的第 99–101 行。

### L.10 自检入口

**L 今天没有自己的 `__main__`**（如实写在这里，不伪装成一个能跑的入口）：
`python -m agentflow.agent_l` ⇒ `No module named agentflow.agent_l.__main__; 'agentflow.agent_l' is a package and cannot be directly executed`，**退出码 1**。
它的"自检"分成两件真事，各自有命令：

1. **自检闸本体（`leantoolchain` 的五步）**：
   `$env:PYTHONPATH='src'; $env:AGENTFLOW_LEAN_ENABLED='1'; python -c "from agentflow.leantoolchain import selfcheck; r=selfcheck(); print(r['state'], r['checked'], r['problems'])"`。
   当次读数（2026-10-23，本机）：**没设 `AGENTFLOW_LEAN_BIN` 时** ⇒ `unusable True [...]`（五档都没找到 lean）；
   **把 `AGENTFLOW_LEAN_BIN` 指到本机那一版**（本机那个 `bin` 目录由 `AGENTFLOW_LEAN_BIN` 指定，不在文档里写死绝对路径）⇒ `usable True []`，
   版本 `4.7.0`、`version_ok True`、`ok True`。
   这正是 L 的 `lean_selfcheck_unusable` 与 `usable` 两档的真机读数 —— 关着（`off`）是第三档。
2. **判据矩阵（形式化面 + 协作面 + 隔离面）**：
   `$env:PYTHONPATH='src'; python -m pytest tests/test_l_is_isolated_when_lean_is_off.py tests/test_l_collab_surface_is_exactly_this.py -q`。
   当次读数（2026-10-23）：**`22 passed in 23.66s`，退出码 0**。
   全套 L 判据是 **10 个** `tests/test_l_*.py`：`test_l_action_dispatch`（动作派发）/ `test_l_collab_and_secretary`（协作面与秘书台账）/
   `test_l_collab_surface_is_exactly_this`（入边只有 B、出边只有 C）/ `test_l_every_tool_and_action`（每个工具与每个动作）/
   `test_l_faithfulness_and_library_matrix`（忠实复述与 B 的库矩阵）/ `test_l_faithfulness_is_measurable`（忠实复述是机器读数）/
   `test_l_formalizes_what_b_says`（只形式化 B 登记的那条）/ `test_l_is_isolated_when_lean_is_off`（关掉时整条看不见）/
   `test_l_report_and_seam_matrix`（汇报与接缝）/ `test_l_wiring_and_isolation_matrix`（接线与隔离）；
   另有两件跨角色判据也守 L：`tests/test_formal_bit_is_two_dimensional.py`（第 4 位的二维口径）与 `tests/test_lean_switch_points_at_l.py`（开关的指路）。

## M —— 主控（Conductor）

### M.1 一句话定位

**用户唯一面对的东西**。它回答：**"为了这个目标，该召唤谁、按什么顺序、花多少预算、被拦住时说什么？"**

**M 不是一个额外的"智能层"**：它**不做 LLM 推理**（`conductor.py` 的模块 docstring 逐字：
"本模块里**没有**任何 LLM 调用 —— 真 LLM 主控由 `SubagentBackend` 承担（本轮显式未接线）"）。
它**确定性地执行调用方给的 plan**。这让 M 可测试：M 的"正确性" =
它发出的召唤序列是否满足策略与预算，而不是"它聪不聪明"。

### M.2 职责

| # | 职责 | 判据（实现位置） |
|---|---|---|
| M-1 | **单件召唤的入口**：`summon(role, action, params, by, parent_task_id, input_key, budget, token, lineage)`（批量的那条是 `conductor.summon_many`，见 §R0 的第 79 行与 §M 的"批量入口"） | `conductor.summon` |
| M-2 | 过策略：角色/动作存在性、边、深度、扇出、循环、并发、总量、预算、墙钟 | `policy.check_action` / `policy.check` |
| M-3 | 写台账（**每个 start 恰好一个 end**） | `conductor.finish` |
| M-4 | 派给 backend（`LocalBackend` / `SubagentBackend`） | `conductor.SubagentBackend` |
| M-5 | **拒绝也落台账**（`status="done", outcome="refused"`） | `conductor.Conductor._refuse` |
| M-6 | 波浪调度（写集不相交的并发） | `Conductor.run_plan` → `scheduler.run_waves`（`conductor.Conductor.run_plan`） |
| M-7 | 协作式取消（一个共享 signal 覆盖在飞与待启动） | `Conductor.cancel` / `conductor.dispose` |
| M-8 | 幂等销毁，合成 `cancelled` 的 end | 同上 |
| M-9 | 台账的可读视图与统计 | `Conductor.tree` / `conductor.stats` |
| M-10 | **自己的不变式自检** | `conductor.Conductor.verify_tasks` |
| M-11 | 汇总给用户，并把**交付说明落盘**（`out/report/REPORT.md`，用 `fs.write` 写） | `conductor.state`/`ledger` + `fs.write`（`draft/37` §38/§41 的用户裁定；这一格在 2026-10-02 之前写的是"M 本身**不产出报告文件**"—— 那是那条裁定之前的实情） |

### M.3 明确不负责

| 不做什么 | 为什么不由 M 做 | 该由谁做 |
|---|---|---|
| 产出知识（概念/关系/文献） | "它不产出知识、不写关系、不改稿件"（`DESIGN-CONDUCTOR.md:37`）；`WRITE_SETS["M"] = frozenset()` | **A** / **B** |
| 写任何领域表 | 同上；M 只写 `tasks`（`CONDUCTOR_WRITE_SET`，`capabilities.CONDUCTOR_WRITE_SET`）+ 交付说明文件 `out/report/REPORT.md`（文件面白名单，不是表） | 各角色 |
| 把外部论文当成我方稿件 | 外部论文走 `literature` + `statements`（A / B），我方修订稿才由 G `build_document` 另起一行 `documents`（`draft/37` §41 的方案 A；`Document.validate()` 要求 claims 非空） | **A** / **B** / **G** |
| 有领域动作 | `CAPABILITIES["M"] == ()` —— **可断言的事实**，不是一个约定 | 各角色 |
| 用 LLM 决定"想做什么" | 本轮 M 是**确定性策略执行者**；plan 由调用方给 | `SubagentBackend`（**未接线**） |
| 成为"谁能召唤谁"的特权路径 | M 也在角色空间里（`schema.CONDUCTOR_ROLE`）："特例化会是权限模型最容易漏的地方"（`DESIGN-CONDUCTOR.md:40`） | — |
| 被召唤 | `NON_SUMMONABLE = {"M"}`："**没人能召唤主控**"（没有"召唤 M"这件事） | — |
| 自动重试被取消的任务 | FC-20 第 4 条："取消后不自动重试，并把结果记成**unknown outcome**" | — |

### M.4 工具面（41 个，实测）= 编排面 24 个 + 通用时钟 9 个 + 文件面白名单 6 个

**现读**（`build_registry(...).for_role("M")`：`cli tools --role` 的 choices 里没有 M）⇒ 五格与逐件清单见附录 §M.4 —— 那里逐格现算，本节不抄会变的分份数。

#### M.4.1 M 能召唤的 7 个角色 × 它们的动作（57 个可召唤动作）

> 这张表与 §0.7 是**同一份数据的第二个落点**（都从 `capabilities.CAPABILITIES` 读）。
> 两处都由 `tests/test_role_specs_action_table.py` 逐角色比对。
> **`M` 的出边今天只剩 `F` 与 `V` 不在里面**（2026-10-10 裁定要间接转达的那三个角色，B 与 V
> 后来被业主逐个加回，V 又在 2026-10-20 被撤掉）：`B` 于 2026-10-13 加回（逐字「补 M 到 B」：
> 采信链第一环要够得到）；`V` 于 2026-10-18 开、**2026-10-20 撤**（业主裁定逐字「派 V 只有
> F（自产证明）与 B（文献侧内容）两个入口；M 不再直连 V」⇒ 边总数 33 → 32）。
> 今天 `F` 走 `M→D→F`；V 走 `M→B→V`（入库文献侧内容时签）或 `M→D→F→V`（F 交出证明时
> 那签已由 F 办好）。
> 被拒时的理由码是 `forbidden_edge`（"这条边不存在"，不是故障）。

| 角色 | 可召唤动作数 | 动作名 |
|---|---:|---|
| A | 6 | `run_once` `run` `search_literature` `walk_citations` `ingest_local` `shelf_search` |
| B | 11 | `run_once` `reprocess_once` `run_reprocess` `decide_structural_duplicate` `resolve_structural_duplicate` `run` `register_statement` `land_manuscript` `ingest_manuscript` `open_polish_copy` `refute_by_sign` |
| C | 10 | `hottest` `paths` `cold` `gaps` `neighbors` `relations_between` `contradictions` `structural_duplicates` `handle` `proof_chain` |
| D | 14 | `probe_c` `ingest` `ingest_detailed` `trace_question` `trace_l3` `assess` `submit_gaps` `consider` `poll` `adjudicate` `research` `run_round` `write_report` `propose_question` |
| E | 4 | `run_experiment` `evidence_for` `list_experiments` `run_script_experiment` |
| G | 7 | `compose_claim` `register_dependency` `build_document` `render` `refresh_markdown` `revise` `write_mapping` |
| H | 5 | `review` `verify_fixes` `list_findings` `judge_quote_semantics` `review_report` |

> **`M.4.2`（召唤面的 9 道策略判定）与 `M.4.3`（写集相交 ⇒ 串行的并发判据）已移入附录**，
> 因为这两节的主体是**读数**（`REFUSAL_REASONS` 的取值表、波次划分的实测）：
> [`ROLE-SPECS-APPENDIX.md`](ROLE-SPECS-APPENDIX.md) §M.4.2 / §M.4.3。
> 规格侧的硬事实留在 §0.5（边）、§0.6（写集）、§M.6（Policy）与 §M.8（不变式）。

### M.5 状态机（`tasks` 表）（**只留主转移表**；其余约束表/反例表/第二三个状态机见附录 §M.5）

**(a) `status`**

`TASK_STATUSES = ("pending","running","done","cancelled","failed")`（`schema.TASK_STATUSES`）。

| 从 → 到 | 允许？ | 谁拦 | 出处 |
|---|---|---|---|
| `pending → running` | ✅（写 `started_at`） | — | — |
| `running → done` | ✅（**必须给 `outcome` 与 `detail`**） | `schema.Task.validate` | `schema.Task.validate` |
| `running → failed` | ✅（**必须写 `error`**，且 `outcome` 必须 `"failed"`） | 同上 | `schema.Task.validate` |
| `running → cancelled` | ✅（`outcome ∈ {cancelled, refused}`） | 同上 | `schema.outcome` |
| `done/cancelled/failed → 任何` | ❌ **终态先到先得** | `finish` 重读磁盘后**什么都不做**（幂等）；`schema` 的 "pending/running 却已有 `ended_at` ⇒ 拒" 从数据层再兜一次 | `conductor.Conductor.finish`；`schema.ended_at` |
| `running` 但无 `started_at` | ❌ | `schema.started_at` | — |
| `done` 但无 `outcome` | ❌ | `schema.outcome`（"'跑完了'与'跑完了有没有结果'是两件事"） | — |
| `done` 但 `detail` 为空 | ❌ | `schema.detail` | — |
| `outcome="refused"` 但 `status != "done"` | ❌ | `schema.status`（"**拒绝是一次成功执行**"） | — |
| `outcome="refused"` 但 `refusal_reason` 不在词表 | ❌ | `schema.refusal_reason` | — |
| `refusal_reason` 非空但 `outcome != "refused"` | ❌ | `schema.outcome` | — |
| `parent_task_id` 指向自身 | ❌ | `schema.parent_task_id` | — |
| `parent_task_id` 不存在 | ❌ | `verify.dangling_parent_task`（error） | `verify.verify_all` |
| 子 `depth ≠ 父 depth + 1` | ❌ | `verify.task_depth_discontinuous`（error）；`_depth_of` 也抛 | `verify.verify_all`；`conductor._depth_of` |
| `depth < 1` | ❌ | `schema.depth` | — |
| 无父但 `depth ≠ 1` | ❌ | `conductor.Conductor.verify_tasks` | — |
| `artifacts` 含空元素 | ❌ | `schema.artifacts` | — |
| `artifacts` 指向不存在的行 | ❌ | `verify.dangling_task_artifact`（error） | `verify.verify_all` |

### M.6 预算与终止条件（`policy.Policy` 的 dataclass 默认值，现读）

| 键 | 默认 | 维度 | 缺了会怎样（`policy.Policy` 逐字） |
|---|---:|---|---|
| `max_chain_depth` | **6**（台账跳数 = 链上 **7** 个代理） | 委派链长（业主数法：M 是第 1 个、第 7 个是能干活的最末一个；台账数法：`Task.depth` 是跳数，主控的直接子 = 1。等式：`max_chain_depth = N` ⇒ 台账 depth 1..N 放行、depth N+1 拒） | "链可以**无限深**（每次只派生 1 个，但派生 10000 层）"。数法仍是业主 2026-10-24 原话「深度5的意思是假如M-W-X-Y-Z，Z就不能再派子代理」；**值**由业主 2026-11-05 抬到 6：「将深度锁调到6，不然 M->D->F->A->B->V 是做不到的（F派A补文献，A派B录入，B派V拿V签）」⇒ 那条 6 代理链（台账 depth 1..5）放行。结构闸门，不是成本闸门；两种数法差一，换算只在 `policy.max_agents_on_chain` |
| `max_direct_children` | **25** | 一个父**此刻在飞**的**直接子**数（只数直接子，不管隔着几层的子） | "每一层都能**无限宽**（委派链 7 层，每层 9999 个直接子）"。业主 2026-10-24：「12是只管直接子，不管隔着几层的子」 |
| `max_concurrency` | **不设限**（`None`；业主 2026-11-05 裁定「丙：全局不设限」） | 瞬时并发 | "扇出可以**无限持续**：每秒 4 个，跑一天"（显式给正整数时这一档仍然判） |
| `max_tasks_per_run` | **5000** | 生命周期总量 | "**瞬时**把并发打爆：总量对了，但 200 个任务同时开跑" |
| `wall_clock_sec` | **14400** | 墙钟（FC-20） | `None` = 不限 |
| ~~`token_budget`~~ | **该字段已不存在** | token（FC-19） | `Policy` 的 dataclass 只有上面五个 + `usd_budget`（复跑：`python -c "import dataclasses;from agentflow.policy import Policy;print([f.name for f in dataclasses.fields(Policy)])"`） |
| `usd_budget` | `None` | 花销 | `None` = 不限 |

**其余三道上限必须同时存在**（FC-18）：`Policy.validate()` 要求深度 / 扇出 / 总量 / 墙钟都是正数
（`max_concurrency` 自 2026-11-05 起允许 `None` = 不设限，它不是"缺一类"）
（`policy.assert_policy_complete`），且 `run_plan` 启动时调 `assert_policy_complete(policy)`
（`conductor.Conductor.run_plan`；`policy.assert_policy_complete`）—— **缺任一类即 fail-closed**。

**上限用尽时的行为**：

| 用尽 | 行为 |
|---|---|
| `max_chain_depth` | 新召唤 `refused/depth_exceeded`（到第 7 个代理之后派活；台账 6 跳，结构闸门不是成本闸门） |
| `max_direct_children` | 新召唤 `refused/fanout_exceeded`（上限按发起方角色取：默认档 = `max_direct_children`（25），主控 `M` 一档 = 100（`DIRECT_CHILDREN_LIMIT_BY_ROLE`）；读的是**此刻在飞**的**直接子**数 —— 只数直接子，不管隔着几层的子；直接子返回即腾出名额） |
| `max_concurrency`（**仅显式设正整数时**；缺省 `None` = 不设限 ⇒ 这一行不发生） | 新召唤 `refused/concurrency_exceeded` |
| `max_tasks_per_run` | 新召唤 `refused/...`（`total = _started_total + _cancelled_total`） |
| `wall_clock_sec` | 新召唤 `refused/deadline_exceeded`，**并 `_signal_stop("deadline", …)` 协作式取消在跑的** |
| `usd_budget`（`token_budget` 这一轴已于 2026-10-15 撤掉：**只判钱**） | `refused/budget_exceeded` |
| `dispose()` | **合成 `cancelled` 的 end**（`detail` 写"结果未知"），**不自动重试** |

> ⚠️ **一个易被绕过的细节**（`conductor.Conductor.__init__` 逐字）：
> **被取消而没有落台账的召唤数必须计入总量** —— "否则'取消了就不限次'会成为绕过
> `max_tasks_per_run` 的路径（取消一次不算数 ⇒ 取消一百万次也不算数）"。
> 它与 `_started_total` **分开记**。

### M.7 三态与失败模式（“已知会犯的错”明细见附录 §M.7）

**`conductor.py` 的模块 docstring「三态纪律在本模块的落点」表 的三态表（逐字）**：

| 场景 | 禁止 | 本模块的做法 |
|---|---|---|
| 角色没有这个动作 | 只写一句人话 | `refusal_reason="unknown_action"` |
| 动作没接线 | 抛异常 / 返回空 | `refusal_reason="not_wired"`（`backend=subagent` 亦然） |
| handler 返回 `None` | 当成 `ok` | `outcome="no_result"` |
| 查询没法做 | `checked=True, empty=True` | 原样透传 `checked=False` + `reason` |
| 被 dispose 砍掉 | 记成 `failed` | `status=cancelled` + detail 写"结果未知" |

### M.8 不变式（I-1…I-10，都有实现或测试）

`DESIGN-CONDUCTOR.md:254-265` 的 10 条 + 实现位置：

- **I-1**：每个 `started_at` 有且仅有一个 `ended_at`
- **I-2**：终态不可改写
- **I-3**：深度单调不减
- **I-4**：拒绝必须带受控理由
- **I-5**：并发度不超上限
- **I-6**：写集相交不并发
- **I-7**：预算耗尽后不再新开任务
- **I-8**：取消是协作式且不自动重试
- **I-9**：台账可重建
- **I-10**：结果合并顺序确定

**另外**：`verify.py` 对 `tasks` 表的独立检查
（`dangling_parent_task` / `task_depth_discontinuous` / `task_without_input_key` /
`task_still_running` / `dangling_task_artifact` / `unknown_artifact_kind`）
与 `conductor.Conductor.verify_tasks`**判据一致但实现两份**
（`conductor.Conductor.verify_tasks` 逐字承认这一点并给出理由："`verify_all` 是**全库**审计、
由 CLI 跑；而'我刚跑完一次 run，台账是否自洽'是**即时**问题"）。
⇒ ⚠️ **这是"两套判据"的一个受控例外，但仍是 FC-11 的风险面**（两处会漂移）。

### M.9 接口

- **能被谁召唤**：**没人**（`NON_SUMMONABLE = {"M"}`，`capabilities.NON_SUMMONABLE`；
  `policy.check` 在 `d.to in NON_SUMMONABLE` 时返回 `forbidden_edge`，`policy.check`）。
- **M 能召唤谁**：`A B C D E G H`（**7 个**；`capabilities.ALLOWED_EDGES` 的 `M` 那一行**不含 `F` 与 `V`** ——
  F 走 `M→D→F`；V 按 2026-10-20 的裁定 M 不再直连，而 V 的入口是 `F` / `B` / `E` 三个
  （`E→V` 2026-10-23 加））。
- **入参从哪来**：
  - `plan: Sequence[TaskCall]`（`scheduler.TaskCall`，`scheduler.py::TaskCall`）—— **由调用方给**；
  - `Policy`（人 + 调用方配）；
  - `registry: Mapping[str, Any]`（`LocalBackend` 的接线；**必须显式给**，
    不给 ⇒ `not_wired`）；
  - `CancelToken`（共享 signal）。
- **产出被谁消费**：
  - `tasks` 行 → **`verify`**（6 类检查）、**人**（审计"谁召唤了谁、为了什么"）
  - `SummonResult` → 调用方（**永远不抛业务异常**）
  - `stats()` / `tree()` → 给用户的汇总
  - `usage_ledger` 行（`UsageEntry`）→ **M 的 `budget.spend()` 只写内存**
    （`scheduler.MemoryBudgetTracker`，按符号定位）；**`usage_ledger` 的写入方是模型缝**
    （`llmseam` 每次调用 → `tokenmeter.TokenMeter.charge_once()`，`charge()` 的幂等形态），`tasks.tokens`/`usd`
    （`finish(..., tokens=, usd=)`）由那本账派生 —— 两处口径的一致性由 `verify` 的
    `usage_task_total_mismatch` 盯。旧文写"`usage_ledger` 表没有写入方"已按代码改正。

### M.10 自检入口

当次（2026-10-18）：**无 CLI 自检入口**（`conductor.py` 是模块，不是包）。入口是两个方法 `Conductor.verify_tasks()` / `Conductor.stats()` + 测试文件（`test_conductor_tools.py` / `test_scheduler.py` / `test_fc05_contract.py`）。明细见附录「A.10–M.10」。
