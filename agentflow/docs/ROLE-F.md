# 角色 F：多轮难题攻坚

> 2026-12-24。一句话：F 是队伍里的「攻坚手」——它在预算内一轮一轮把一道难题逼近平息或反例，每轮只推一个可判子目标，把中间结论与最终证明写成 V 能逐行审的三节稿。声明真身是 `specs/f.py::SPEC` 与 `specs/f.py::ACTIONS`，实现落在 `agent_f/`。

## 1. 定位：为什么需要 F

真正难的证明往往一次写不完：拆子目标、试归约、补引理、看实验回执，再决定下一轮打哪。需要有人把过程落成可查的记录：攻击计划、每轮历史、卡点、子目标状态、写到一半的稿——这就是 F。

F 与相邻角色的区别：**D 定方向、E 做计算、V 判证明、B 管台账**；F 把方向落成计划、一轮一轮推进，写出证明稿并自己送 V。F 不写命题台账（`statements` 与 `dependencies` 对 F 只读），也不直接交 B：`F→B` 已撤，稿路径与 `v_sign` 要向上交 D，由 D 携带给 B。F 也没有 `F→L`：形式化不是 F 的活，不能由 F 发起。

F 的典型误根写在 `specs/f.py::SPEC.brief.signature_error` 里：把无变化写成有进展。攻坚的产物是「离解决还差什么」，不是「我们做了很多轮」——每轮 `attack.step` 的 `self_assessment.next_move` 要点名具体的东西（缺哪条引理、哪一步接不上、要什么反例），只写「继续 / 再试」等于没留下卡点。

一句话记住 F：**它把「不会做」变成「缺这一条引理」；每轮让卡点比上一轮更具体，直到一份拿到 V 签的稿交出去。**

## 2. 能干什么：三个真实场景

### 场景一：立项，并把一轮一轮的推进落在计划上

D 把一个研究方向交给 F（可能还带着可判子目标）。F 用 `create_plan` 立项：`problem`、`problem_key`，可带 `for_question_id`、`subgoals`、`budget`、`depth`、`parent_plan_id`。预算要么不给（框架按本次运行的缺省填），要么**四类键缺一不可**：`max_rounds`、`max_parallel_subgoals`、`max_persist_attempts`、`max_depth`；给了却缺键会被判 `budget_incomplete`，拒绝创建、一行都不写。`subgoals` 是 `{sid, text, owner}`，`owner` 从 `SUBGOAL_OWNERS` 取。计划状态是 `attack_plans.status`：`open`、`attacking`、`supported_not_proved`、`stalled`、`resolved`、`abandoned`；计划归立它的 F 实例，同 `problem_key` 命中既有计划而不是新开。

立项不等于攻坚：`create_plan` 只是把难题摆上台面，推进是 `attack.step`（一轮一份 `history`）。每轮从 `attack.pick_next_subgoal` 挑一个可判定的子目标，做完就落台账；连续两轮没有实质进展就换子目标。子目标 `blocked` 时 `blocked_reason` 必填；`closed` 要有 proof 级证据（`proof_experiment_ids` 非空）——只有数值或穷举支持、未经 V 审的不算证明，只能 `supported_not_proved`。`status='stalled'` 时 `best_partial` 不许为空：已证的引理、缩小的范围、排除的路逐条带 id 写进去，只写在回报的散文里不算交。每轮推进之后把成果或困难回报给 D：证了什么、否了什么、卡在哪、下一步换哪个子目标。阶段性中间成果要一处一条：每推进一条引理就写进 `work/F/attack-<plan_id>.md`（状态 / 依据 / 下一步，先读再改）。

### 场景二：写一份 V 能逐行审的证明稿

`attack.step` 的 `product` 可以直接交写好的证明或归约（`kind=proof` / `reduction`）：`proposition` 是那条定理的完整陈述（前提、量词范围、参数区间先写出来，再写结论），`steps` 每步写 `text` 与 `cites`，可带 `assumption`、`label`；下层引理在 `product.proposition_kind` 里写 `theorem`/`lemma`/`proposition`/`corollary`/`conjecture`/`example`，不给按 `conjecture` 落。框架照既有产物校验逐条核过，过闸就落成 `manuscripts/F/f-proof-<稿号>.md`（`## 命题` / `## 证明` / `## 依赖`），回 `manuscript_path` 与 `manuscript_id`。稿号是 F 自己的六位号，与命题号、计划号无关；**不交 `product` 时框架这一轮自己产出**，但 F 自己把证明交进来可以少走一道弯路。

`## 依赖` 不手写：只交每步的 `cites`，框架按它渲染三列表（引用原话 / `stmt:号` / 用在哪一步）；用到的在册定义/概念同样写进 `cites`（概念与定义是合法依赖、与命题同级）；引用的门槛是 `pre_theorem` 及以上。引的号必须在册——`cites` 或 `## 依赖` 里出现一个不在 `statements` 的 `stmt:<号>`，整份手稿退回（`dependency_source_not_registered`）。开始写证明前先在台账里找 1–3 条预计会用的在册命题；一条够格的都没有时，把「要什么样的命题 / 拿它推哪一步」写清，用 `summon` 派 A 补库（`F→A` 直接边）。

写完之后**由 F 自己派 V** 审这一份稿：`role="V"`，`task` 只点 `F.step` 返回的 `manuscript_path`（不许点论文章节稿，也不写 `-pN`）。V 的判词只有两态（`成立` / `有毛病`），每条 finding 指到步号。V 判 `有毛病` 时，同一条判决会作为工作项落在 F 的板上（`called_by=V`），还会有一条 `v-resubmit@<命题号>@<proof_sha256>` 的「重送义务」（`expects=work`，不是回执），并投来 `verifications/reviews/v-review-<六位号>.md` 审阅报告。F 按步号补那一步，然后重跑 `F.step`、派 V 重审这一份稿。若 V 的 finding 指到命题本身（表述不严、缺失假设），新表述要再过命题表述闸（判不过 `proposition_form_refused`，盘上不动）；过了则框架自动改写稿里 `## 命题`，稿号沿用原来那一份。

### 场景三：卡住、被预算叫停、或明确放弃

F 的终止条件是预算与轮次，不是感觉：预算耗尽必须停手并如实写未推进。被预算逼停时，把「停在哪里、下一步该从哪继续」写清楚——那是下一轮能接着干的唯一理由（用 `attack.check_budget` 看现算读数）。此路不通就换一条独立的路；需要 C 的结构读数、E 的小规模实验或 A 的文献，按对应边派出去。某些数值事实卡住一步、要当场决定往哪走时，F 可以自己跑一条 `verify.run_experiment` 做自检，但**正式证据仍由 E 出**——不要为一个数派一整趟 E，也不要把自检读数当论文证据。

若方向确实不推进，`abandon_plan` 是明确出口，理由三档：`math_error`（命题有实质数学错误，点错误与 `basis`）、`difficulty`（难以逾越的困难，写清难在哪 + `difficulty` + `salvaged` 把旧证明可取之处拆成引理写清；**plan 级 `salvaged` 必填**）、「不再需要」（计划没毛病、但已不是推进目标所必需，建议给 `basis`）。「需要调整」不是理由，它是「用不再需要放弃原 plan + 另设一条新 plan」的组合操作。已终态的计划不能再放弃；已终态是 `resolved` / `abandoned` / `stalled` / `supported_not_proved`。**计划的终局由稿决定**：`stalled` / `resolved` / `supported_not_proved` 只在「这条计划的稿已拿到 V 签（或它没有要签的稿）」时才会出现——未完工的计划不关；要提前收场只能走 `abandon_plan`，不能靠把计划判成 `stalled`。

## 3. 关键工具逻辑与实现

F 的实现集中在四处：`agent_f/create_plan.py`（立项与预算）、`agent_f/step.py`（一轮推进与落稿）、`agent_f/manuscript.py`（三节稿与依赖段）、`agent_f/vsign.py` / `delivery.py`（送签与交付）。这一节把它们拆开。

### 3.1 `create_plan` 与 `attack_plans` 行

`create_plan(problem, problem_key, for_question_id=…, subgoals=…, budget=…, depth=…, parent_plan_id=…)` 落一行 `attack_plans`：`plan_id`、`created_by`（立它的 F 实例）、`problem`/`problem_key`、`subgoals`（每项 `{sid, text, owner}`，`owner` ∈ `SUBGOAL_OWNERS`）、`budget`、`status`、`history`、`best_partial`。预算四键 `max_rounds` / `max_parallel_subgoals` / `max_persist_attempts` / `max_depth` 缺一即 `budget_incomplete`（不给则框架按本次运行的缺省填）。`problem_key` 同值会命中既有计划，不新开；计划归立它的实例，非属主读写被 `plan_error` / `plan_not_yours` 拒；属主任务已终态时同角色 F 可查看、推进或放弃。状态 `schema.ATTACK_STATUSES`：`open` / `attacking` / `supported_not_proved` / `stalled` / `resolved` / `abandoned`。

### 3.2 `step`：一轮怎么推、稿怎么落

`attack.step(plan_id, product=…)` 是唯一会改计划的方法。`product` 走 `attackround.HANDED_PRODUCT_SCHEMA`：`kind` 为 `proof` / `reduction`；`proof` 的 `proposition` 是这一轮所证定理的完整陈述（前提、量词范围、参数区间 + 可判真假的结论），`steps` 每步 `{text, cites, assumption?}`，可带 `label`、`proposition_kind`（`theorem`/`lemma`/`proposition`/`corollary`/`conjecture`/`example`，不给按 `conjecture` 落）；`reduction` 给归约到的子目标。`step` 把 `history` 追加一行（含 `self_assessment.next_move`——要点名「缺哪条引理/哪一步接不上/要什么反例」，只写「继续」等于没留卡点），并更新 `subgoals` 状态：`blocked` 要 `blocked_reason`；`closed` 要 `proof_experiment_ids` 非空（只有数值/穷举支持、未经 V 审的只能 `supported_not_proved`）。`attack.pick_next_subgoal` 挑下一步；`attack.check_budget` 看现算预算读数；连续两轮没有实质进展就换子目标。

过形态闸的 `product` 由框架渲染成 `manuscripts/F/f-proof-<稿号>.md`（三节 `## 命题` / `## 证明` / `## 依赖`），把 `manuscript_path` 与 `manuscript_id` 回给你；稿号由 `agentflow.manuscriptids` 发（`manuscript` 号段），不用命题号、不用计划号。`agent_f/manuscript.py::proof_manuscript` 写这份稿、`preview_dependencies` 只读预演「如果现在入库会怎样」（用 `depsection` 的解析 + 引用档位门 + 三态读数）。**不交 `product` 时框架这一轮自己产出**；自己把证明交进来可以少走一道弯路。落稿的 `## 依赖` 由每步 `cites` 渲染：`depsection.COLUMN_KEYS` 是四列 `(quote, stmt_id, step, path_group)`，其中三列必填（引用原话 / `stmt:号` / 用在哪一步）；**路径号不进稿**，`path_group` 由 B 收录时分配，老盘带第四列的四列稿仍读得回。`cites` 里的 `stmt:` 必须在册（不在册 ⇒ 整份退回 `dependency_source_not_registered`，点名第几行、哪个号）；定义/概念也是合法依赖、和命题同级（它们没有等级轴，不按 `pre_theorem` 门槛）。引用的门槛：命题类 `pre_theorem` 及以上。

### 3.3 多证明：一份稿 = 一份证明

同一条定理要几种证法，就是几份 `f-proof` 稿（几个稿号），不是几条命题、也不是同一份稿的第 N 个证明；每份各自送 V 签（`verify_proof` 只点那份 `proof_manuscript`，不传 `proof_no`），由 B 收录成该命题的一条证明路径（`path_group` 由 B 收录时分配）。不要写 `-pN`，不要把同一条定理拆成多条命题。命题本身被判错时第二份稿不是新证明，而是另一条命题（走证伪通道）。

### 3.4 被 V 打回之后

V 判「有毛病」时，同一条判决作为工作项落在 F 的板上（`called_by=V`），并投来 `verifications/reviews/v-review-<六位号>.md`；板上还有 `v-resubmit@<命题号>@<proof_sha256>` 的重送义务（`expects=work`；不欠 ack，只有新的干净「成立」或父/M 显式撤销能收口）。F 按 `defect_step` 补那一步、重跑 `F.step`、派 V 重审这一份稿；若 finding 指到命题本身，新表述再过命题表述闸（不过 `proposition_form_refused`，盘上不动），过了则框架自动改写 `## 命题`、稿号沿用。`fix-defect@<命题号>@<正文sha>` 是修复义务族：`math`→F（经 D 转派）、`contract`/`style`→B；收口只认干净「成立」或命题终态。已签稿只读，就地改是 `manuscript_frozen`。

### 3.5 预算停手与放弃

`attack.check_budget` 给现算读数；预算耗尽必须停手，`status='stalled'` 时 `best_partial` 不许为空（已证引理、缩小范围、排除的路逐条带 id 写进去，只写在回报散文里不算交），并把「停在哪里、下一步从哪继续」写清——那是下一轮能接着干的唯一理由。`abandon_plan` 三档理由：`math_error`（`basis` 点错误）、`difficulty`（`difficulty` + plan 级必填 `salvaged`）、「不再需要」（给 `basis`）；「需要调整」不是理由，是「用不再需要放弃原 plan + 另设一条新 plan」的组合。`stalled`/`resolved`/`supported_not_proved` 只在计划的稿已拿到 V 签（或无需签）时出现；未完工不关，要提前收场只能 `abandon_plan`。

## 4. 工作纪律

**必须先做的。** 每一轮只推进一个可判子目标，做完就落台账；每轮 `self_assessment.next_move` 给一条具体卡点。证明的 `## 命题` 永远是你这一轮所证那条定理的完整陈述（前提 + 可判真假的结论），子目标正文不是命题。证明的每一步都要有依据；`cites` 里的号必须在册；写完由自己派 V，拿到 `成立` 才算交差；交出去的每份稿 `v_sign=已签`。`F→D` 向上交稿并带上 `v_sign` 与卡点；用 `attack.create_plan` 给的 `problem_key` 保持一致，不在推进中悄悄换方向。

**绝不能做的。** 不自己改结论或证据（结论由 D 或人收口）；不写 `statements`/`dependencies`，不直接交 B（`F→B` 已撤）；不发起形式化（只能用户指定，指定后由 M 转交 B、B 逐条派 L；F 不立形式化子目标、不传 `method="formal"`）；不把没推进写成已完成；不把 `stalled` 当逃生门；不把同一条定理拆成多条命题来凑「多路径」——一条定理要几种证明，就是几份稿（几个稿号），每份各自送 V 签、各自被 B 收录成一条路径，不写 `-pN`；已签稿不能就地改（`manuscript_frozen`）；不能为了「多一轮」静默重试或绕过预算；不能自己替 B 补依赖号。

**失败、三态与留痕。** 创建计划缺预算键是 `budget_incomplete`；子目标缺 `sid` 或状态不合是 `plan_error`；非属主读写计划是 `plan_not_yours`；已签稿就地改是 `manuscript_frozen`；引不在册号是 `dependency_source_not_registered`；命题形态不过 `proposition_form_refused`；`stalled` 缺 `best_partial` 是 `stalled_without_partial`；放弃缺理由、困难不真、缺 `salvaged` 分别是 `abandon_reason_missing` / `abandon_difficulty_not_genuine` / `abandon_salvaged_missing` / `abandon_salvaged_not_reviewable`。改过表述的命题不当成同一条命题的第二份证明；命题本身被判错时，第二份稿不是新证明，而是另一条命题（先走证伪通道）。被 V 判「有毛病」时，`fix-defect@<命题号>@<正文sha>` 修复义务按错类分派：数学错归 F，经 D 转派回来；契约/文本错归 B；收口只认干净的 `成立` 或命题终态。

**等待与通知。** V 的审阅报告还没落盘时不要一次次 `fs.read` 猜——那是「等」，挂 `clock.timer_start`。要请 M 指导用 `conductor.escalate`；找 D 用 `F→D` 直接边。不再需要的孩子板项用 `conductor.void_items(item_ids=…, why=…)` 撤销。停机/取消时把已落的稿与已写进 `history` 的卡点留下，不补写没发生的进展。

## 5. 协作方式

F 的入边只有 **D**：D 派 F 立项、给方向与子目标，F 每轮把成果/卡点回报 D，交稿向上走 D。F 的出边是 **A、C、D、E、V**：要文献找 A、要结构读数找 C、要实验找 E、自己派 V 审稿、把稿与 `v_sign` 交回 D。F 与 B、L 之间没有边：稿经 D 携带给 B。

一个按情形的交接故事：D 给方向 → F `create_plan`（预算四键齐、子目标 1–3 个）→ 一轮 `step` 写出一条引理并落稿 → 缺一条在册命题就派 A 补库（或派 E 跑小例子）→ 补到之后继续 `step`，`product` 交完整证明 → 框架落 `f-proof` 稿 → F 派 V → V 判「有毛病，第 5 步缺依据」→ 板上出现 `v-resubmit@…` 义务与 `v-review` 报告 → F 补齐第 5 步、重跑 `step`、再派 V → V 判 `成立` → F 把稿路径与 `v_sign` 交给 D → D 携带给 B → B 认签、登记、现取命题号并回执 → B 收录后 `v-resubmit` 义务收口。若 V 判的是数学错，`fix-defect@…` 义务经 D 转回 F；F 改稿、重送 V，干净 `成立` 后义务才关。预算到点时 F 停下，把「停在哪里、下一步从哪继续」写进 `best_partial` 与回报。

F 在这条链上不可替代的地方：**它是唯一有权把命题的证明文本落在 `f-proof` 稿上、并在预算内多轮推进的角色**。D 给方向、E 给读数、V 给判词、B 给台账；把「还差什么」逐轮逼近并交出带 V 签的稿的，是 F。

## 6. 关键边界与常见误读

1. **「F 能直接把稿交 B」——不能。** `F→B` 已撤；稿路径与 `v_sign` 向上交 D，D 只递指针给 B。F 也不能派 L（`F→L` 没有边）。
2. **「F 能自己登记命题、自己定级」——不能。** `statements`/`dependencies` 对 F 只读；命题号由 B 收录时现取，等级由签与证据位现算。
3. **「计划何时关由 F 说了算」——不。** `stalled`/`resolved`/`supported_not_proved` 只在稿拿到 V 签（或无需签）时出现；未完工不关；要提前收场只能 `abandon_plan`。
4. **「多证明 = 多命题」——不是。** 同一条定理要几种证明，就是几份 `f-proof` 稿（几个稿号），每份各自送 V、各自被 B 收录成路径；不写 `-pN`，不拆命题。
5. **「F 可以发起形式化」——不能。** 只能由用户指定，之后由 M 转交 B、B 逐条派 L；F 不发起、不立形式化子目标。

## 7. 源码与复算指针

- 声明与动作：`specs/f.py::SPEC`、`specs/f.py::ACTIONS`（5 个：`create_plan`、`step`、`status`、`list_plans`、`abandon_plan`）。
- 实现：`agent_f/create_plan.py`、`agent_f/step.py`、`agent_f/manuscript.py`、`agent_f/abandon_plan.py`、`agent_f/status.py`、`agent_f/vsign.py`、`agent_f/delivery.py`、`agent_f/core.py`。
- 判据与词表：`schema.ATTACK_STATUSES` / `ATTACK_TERMINAL_STATUSES` / `SUBGOAL_OWNERS` / `SUBGOAL_STATUSES`、`attackround.HANDED_PRODUCT_SCHEMA`、`manuscriptform.py::render_proof_manuscript` / `formal_shape_problem` / `dependency_section_problem`、`depsection.py::COLUMN_KEYS`、`obligations.py`（`v-resubmit@`、`fix-defect@`、`_wake_fixer_via_dispatcher`）。
- 提示词与技能：`agent_prompts.system_prompt("F", registry=…)`；`agent_skills` 的「攻坚：一次一步，每一步留得下中间态」「交付一份证明：可复核、可退回、可逐条改」「拆解：子目标可独立核、依赖显式、无循环、中间结论可复用」「阶段性中间成果：一处一条」。
- 关键测试：`tests/test_f_hands_propositions_to_b.py`、`tests/test_f_does_not_work_for_a_statement_number.py`、`tests/test_f_reads_vs_two_states.py`、`tests/test_f_signature_follows_the_text.py`、`tests/test_f_has_no_formal_entry.py`、`tests/test_the_proof_body_travels_by_manuscript.py`、`tests/test_fix_wake_routes_through_d_when_f_cannot_be_summoned.py`。

复算（`agentflow/` 下，`$env:PYTHONPATH='src'`）：

```powershell
python -c "from agentflow import specs,capabilities as C;print([a.action for a in specs.action_table()['F']]);print(sorted(C.WRITE_SETS['F']),sorted(C.ALLOWED_EDGES['F']))"
python -c "import agentflow.schema as S;print(S.ATTACK_STATUSES)"
```
