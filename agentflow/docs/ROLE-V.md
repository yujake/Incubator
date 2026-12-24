# 角色 V：证明级验证与签发

> 2026-12-24。一句话：V 是证明级的独立审阅者——它把交进来的证明按写成后的样子整体重读，逐条查硬禁令与同段依据，给「成立 / 有毛病」两态结论并指到步号；它只判、不改、不落签。声明真身是 `specs/v.py::SPEC` 与 `specs/v.py::ACTIONS`，实现落在 `agent_v/`。

## 1. 定位：为什么需要 V

H 审的是稿件「有没有说清楚」，V 判的是这份证明「站不站得住」——两个粒度、两套凭据、两个台账。把证明级判断塞进 H，会让一个人的两个判断面混在一起，读数也就分不开了。V 做三件事：

1. **冷启动**：每次审校开新会话，只给证明全文与只读读数——不给 F 的叙述、不给 store 句柄（`v_prompt.cold_start_prompt` 只收字符串）。独立性是结构给的，不是「约定只读」。
2. **硬禁令与同段依据**：逐条查无条件前提、无依据的步骤、「易证/显然」这类缝、引用的命题是否干净，每条问题指到步号（`defect_step`）。
3. **整篇重读**：把证明按写成后的样子当一次输入整体读——跨步骤的那一跳（前一步成立、后一步接不上）只能在整篇里看见。

V 的典型误根写在 `specs/v.py::SPEC.brief.signature_error` 里：把已看见的缺陷写成「成立」——漏报与通过是两件事，而台账上它们只差一个字。

一句话记住 V：**它读的是写成后的样子，不是作者想写的样子；默认这份证明有问题，任务是找出它错在哪一步；零 finding 才写「成立」。**

## 2. 能干什么：三个真实场景

### 场景一：审一份在册证明（F 的 `f-proof` / B 的 `b-proof`）

F 写完证明自己派 V，或 B 把要登记的证明送 V。V 的 `verify_proof` 收 `statement_id`、`proof_manuscript`（在册给稿；只给内联 `proof_text` 会拒 `proof_text_needs_a_manuscript`）与只读读数。它先读命题与证明：`## 命题` 是这一条定理的完整陈述，`## 证明` 是整份正文（三态：`present`/`absent`/`unreadable`；缺节不等于证明为空，按「稿不完整」受控拒），`## 依赖` 是被引用的在册命题。被引面由工具给出，不用去台账里翻：`verify.cited_surface` 一次回全这一份稿引到的每条命题（号、标签、命题正文一行、等级、F 在依赖行里的原话），不含证明全文。台账里等级在 `pre_theorem` 及以上的条目按既定事实采信，不必逐个复核它们的证明；要看全文再 `fs.read`。

V 逐条查：无条件前提、无依据的步骤、「易证/显然/trivial」这类缝、引用到一条不干净的命题（还是猜想 / 已作废 / 只是 assumption）；再走审查角度（前提是否真用到、有没有偷偷多用的假设；每一步是否从前提与前步推出；引用是否在册且干净；跨步的接续是否成立……）。每条 finding 落成「第几步 + 缺哪条依据」，用 `defect_step` 指到那一步。结论只有两态：**成立**（没找到要改的——不要求证明它正确；`findings` 必须为空）或**有毛病**（有一处要改的——含措辞建议与理由面错位，不只是数学错；每条 findings 都带步号且 `defect_step` 非空）。拿不准、说不清就在 findings 里写那一条并判有毛病。判完把一行写进 `verifications/<命题号>.jsonl`（`verification_id`、`verdict`、`findings`、`proof_sha256`、`review_call`、`review_pass`）。

**「发签的判定与写盘是两件事」。** 签只由 V 这一侧颁发：未在册档由 V 写 `out/vsigns/<被审正文的 sha>.json` 把信封交给收方秘书；在册档够不够门槛由框架按这一趟的台账现数（`sign_counting` / `secretary_sign.decide_sign_issuance`），够数且轴 clean 就由收方秘书落签、把签块落回稿里。`signed` 要三条同时成立：这条命题有证明正文；签的 `proof_sha256` 与现行正文相符；门限票数够且没有未解决 error。F/B 需 3 票（`v_vocab.SIGN_STREAK_NEED`）、E 穷举需 1 票（`EXHAUSTION_SIGN_STREAK_NEED`）。`artifact_sha` 是 `proof_sha256`，不是 `.md` 字节 sha（`vsigns.ARTIFACT_SHA_RULE`）。

### 场景二：未在册的稿、先签后登记、重送与修复

E 的穷举手稿或 F 还没被 B 收录的稿，审的时候命题还没有号：V 审完落 `verifications/pending/<正文sha>.jsonl`（`statement_id` 为空），并写 `out/vsigns/<正文sha>.json` 信封；B 登记拿到号后按正文 sha 认领（`vsigns.pending_sign_covers` 会在 `state=="signed"` 后按同一签的 `review_call` 与 `proof_sha256` 补覆盖行；同正文已由另一稿登记的，由 `vsigns.registered_proof_slot_of_body` 让 `obligations.registration_gap` 回落为已收录）。V 的审稿**不接收 `proof_no`**：证明号只在 `statements` 台账，签靠正文 sha 认；同一条命的多份证明按稿号区分，V 审的是那一份 `proof_manuscript`。

如果 V 判「有毛病」且错误类别为 `math`，`obligations.ensure_fix_defect` 会开 `fix-defect@<命题号>@<正文sha>` 修复义务（`math`→F，`contract`/`style`→B），经 D 转派给 F 改稿；V 判出的 fault 与撤签、修复义务的正文都带可反查的锚点。F 改完重送 V，拿到干净的「成立」（`findings` 为空）后义务才收口；仅换 sha 的改稿也算，只要同一命题的修好版重签成立。命题本身被判错、且只改了证明没改命题原文就重送，会被 `statement_scope_fault_unamended` 挡。V 的判词、findings、步号就是 F 改稿的输入——F 按那一条补步骤，而不是重写整篇。

### 场景三：穷举型证据会审（E 的穷举证明）

E 的 `e-proof` 穷举手稿送 V 会审时，V 走的是穷举型证据会审：证明栏第 ① 段是程序（且不是 `.lean`）时，做七项机械检查（程序地址存在可读、退出码、代码哈希、②③ 报告与覆盖说明等）再加自然语言判断。V 判「成立」后，E 把带签的报告交 D，D 写进目录行、由 B 收录；穷举与 Lean 机核同档，凭据是 `experiments` 行 + V 的签，可以到 `theorem`。V 不判 Lean 的机器检查（那是 L 与检查器），也不判「这条命题值不值得做、下一步往哪走」（那是 D）。

## 3. 关键工具逻辑与实现

V 的实现集中在 `agent_v/core.py`、`v_prompt.py`（冷启动）、`v_ledger_write.py` / `v_pending_write.py`（台账落盘）、`v_sign.py` / `v_sign_flip.py` / `v_streak.py`（签）与 `vsigns.py` / `sign_counting.py` / `secretary_sign.py`（收方）。这一节拆开。

### 3.1 `verify_proof`：冷启动、读全篇、两态 + 步号

参数面：`statement_id`（4–6 位；在册档给）、`proof_manuscript`（在册档条件必填；只给内联 `proof_text` 会拒 `proof_text_needs_a_manuscript`；未在册档可内联 `proof_text`）、`readonly_facts`（调用方取好传进来的只读读数，字符串——V 不拿 store 句柄）、`proof_no` **不在参数里**（已退场）。`verify.cited_surface` 把被审稿引到的每条命题一次给全（号 / 标签 / 命题正文一行 / 等级 / F 在依赖行里的原话），不带证明全文；要看全文再 `fs.read`。`v_prompt.cold_start_prompt` 只收字符串，只给证明的 `## 命题` / `## 证明` 两段与只读读数、不给 F 的叙述——独立性是结构给的。

硬禁令逐条查：无条件前提、无依据的步骤、「易证/显然/trivial」这类缝、引用到一条不干净的命题（还是猜想/已作废/只是 assumption）。`## 证明` 按三态读：`present`（有这一节，可能为空）/ `absent` / `unreadable`；缺节或不完整按受控拒处理（`no_proof_text` / `statement_missing`）。`verify_proof` 先过前置读闸再判：没有可审正文或题在台账里读不到时如实说没查成（`checked=False`），不是「成立」。

结论两态：`v_vocab.VERDICTS == ("有毛病", "成立")`；**`成立` 的唯一判据是零 finding**；每条 finding 带步号（`defect_step` 非空）与依据（引用哪一条在册 id，或同段哪一步推出它）。`verify_proof` 把一行写进 `verifications/<命题号>.jsonl`（`verification_id` 如 `v-000001`、`verdict`、`findings`、`proof_sha256`、`review_call`、`review_pass`）；未在册档写 `verifications/pending/<正文sha>.jsonl`（`statement_id` 为空）。`verify.list_verifications` / `verify.read_proof` 只读。若 V 判的是命题层（proposition-level）的错、而命题原文没改就重送，会被 `statement_scope_fault_unamended` 挡（挡的是「只改证明、命题原文一字不动」的重送）。

### 3.2 签的三条腿、门槛与两处落点

`signed` 要三条同时成立：① 这条命题有 `proof_text`（没有被审的那份证明，「审过」无从谈起）；② 签的 `proof_sha256` 与现行正文的 sha 一致；③ 同一份正文上框架判满它的门槛且没有未解决 error。门槛：`v_vocab.SIGN_STREAK_NEED == 3`（F/B 自产证明需 3 票）、`v_vocab.EXHAUSTION_SIGN_STREAK_NEED == 1`（E 穷举会审 1 票）。数票与发签判定由收方秘书做：`sign_counting.count_registered` / `secretary_sign.SignMixin.decide_sign_issuance` 按 `verifications/<命题号>.jsonl` 里同一份正文（稿路径 + 正文 sha）的签行现数；**在册档由收方秘书落签**，把 `- V 签：` 签块写回送审手稿。**未在册档由 V 这一侧颁发**：`vsigns.issue` 写 `out/vsigns/<被审正文的 sha>.json` 的信封，交收方秘书；`artifact_sha` 是 `proof_sha256`，不是 `.md` 字节 sha（`vsigns.ARTIFACT_SHA_RULE`）。先签后登记时签行留在 pending；`vsigns.pending_sign_covers` 在 `state=="signed"` 后按同一签的 `review_call` 与 `proof_sha256` 把覆盖行补足（少于 `need` 不补）；`vsigns.registered_proof_slot_of_body` 按正文 sha 找唯一登记槽。**`proof_no` 退场**：`verify_proof` 不接收、签文件不写、签块不读它；同一条命的多份证明按稿号与台账槽位区分，V 只认那一份 `proof_manuscript` 的正文 sha。

### 3.3 判「有毛病」之后：fault 与修复义务

`v_vocab.FAULT_KINDS` 是 `math` / `procedural` / `style` / `contract`。V 的判词写进验证台账；`verifications/reviews/v-review-<六位号>.md` 审阅报告由秘书落并投给被审者（H 不跑这一步，F/E/B 读它）。V 判「有毛病」且类别为 `math` 时，`obligations.ensure_fix_defect` 开 `fix-defect@<命题号>@<正文sha>` 修复义务：`FIX_ROLE_BY_KIND` 把 `math` 归 F、`contract`/`style` 归 B；收口只认干净「成立」或命题终态（`settle_fix_defect` / `reconcile_fixes` 按盘上事实判，不由收件人自报）；被无证据收口的项由 `fix-reopen@` 重开；目标已换下/放弃/取代时记 `skipped`。`sign_then_fault`（先签后又落站得住的 fault）会被撤签、不算审过；`voided_after_sign` 进交付风险。

### 3.4 穷举型证据会审

证明栏第 ① 段是程序（且不是 `.lean`）时，V 走穷举型证据会审：七项机械检查（程序地址存在可读、退出码、代码哈希、②③ 落盘与三块齐、覆盖与边界说明等）加自然语言判断；判「成立」后 E 才能拿它交 D 写目录行、由 B 收录到 `theorem`。V 不判 Lean 的机器检查（那是 L 与检查器），也不判「这条命题值不值得做、下一步往哪走」（那是 D）；穷举与 Lean 机核同级，凭据都是 `experiments` 行 + V 的签。

## 4. 工作纪律

**必须先做的。** 每次冷启动，从证明全文与只读读数出发，不向作者追问意图；把整篇读完再下结论；每条 finding 指到步号并给依据（引用哪一条在册 id，或同段内哪一步推出它）。沿审查角度逐条过一遍；`成立` 的唯一判据是零 finding。`## 证明` 那一节按三态读；被审必须是 `manuscripts/F/f-proof-*.md` / `B/b-proof-*.md` / `E/e-proof-*.md` 这三族之一。审「成立」时才轮到发签那一步；在册档的门槛由框架按同一份正文（稿路径 + 正文 sha）的签行现数，V 不需要推断它，也别在回复里写「再来一轮就到了」。

**绝不能做的。** 不改证明、不写证明（那是 F 的活）；不写 `statements`、不改别人的命题/文献/实验/五元位台账；不判方向；不做稿件级正式审查（那是 H 的活）；不拿 `proof_no` 参数、不在签文件里写 `proof_no`；不在有 finding 时写「成立」；不把「看不出错」以外的犹豫折成通过；不靠「再问他一句」补足判断所需信息（那会绕过冷启动）；不把自己的判词当发签——发签判定在秘书、落签在收方秘书，V 只在未在册档颁信封；不变更 `concept` / `definition` 的等级（概念不按命题等级走，但良定义证明仍可送 V 审）。

**失败、三态与留痕。** 缺材料/读不到/没查成要如实说没查成（`checked=False` 加理由），不能折成「成立」或「有毛病」。在册命题没给稿是 `proof_text_needs_a_manuscript`；没有正文是 `no_proof_text`；命题读不到是 `statement_missing`。V 判「成立」必须零 finding；判「有毛病」时每条 findings 都要有 `defect_step`。`verifications/<号>.jsonl` 一行一次审校；审阅报告 `verifications/reviews/v-review-<号>.md` 由秘书落并投给被审者，V 不用另写一份。`sign_then_fault`（先签后又落站得住的 fault）会被撤签、不算审过；`voided_after_sign` 进交付风险。

**等待、取消与预算。** 要等材料或等调用方的输入时挂 `clock.timer_start`，不空转；`trace.children` 看直接下级一层（V 没有子代理时它正常为空，空 ≠ 没查成）；要请父代理帮忙用 `conductor.escalate`；`conductor.ack` / `post_task` 是 V 自己的簿记。V 不设预算谈判：门槛与轮次由框架按同一份正文的签行现数，V 不替它算。

## 5. 协作方式

V 的入边只有 **B、E、F**：B 自产证明或用户点名形式化的稿送审，E 的穷举手稿送审，F 自产证明送审。V 没有出边：判完写验证台账与签发信封；签的落盘由收方秘书完成；B 收录时按正文 sha 认签，把命题行的第 3 位翻真；H 把 V 的签当作采信 `pre_theorem` 的凭据；M 不能直召 V（`M→V` 没有边），只能经 `M→B→V` 或 `M→D→F→V` 两跳。

一个按情形的交接故事：F 写完一条引理 → F 派 V 审 `f-proof` 稿 → V 冷启动重读，发现第 5 步没有依据，判「有毛病」并落 findings + `defect_step=5` → V 的判词落成 `fix-defect@…` 义务，经 D 回到 F → F 补第 5 步、重送 V → V 判「成立」（findings 为空）→ 收方秘书按同一份正文的签行现数、够数落签，签块回稿 → F 把稿路径与 `v_sign` 交 D → D 携带给 B → B 认签、收录、翻第 3 位，回执。若是未在册的 E 穷举手稿：E 送 V → V 七项会审后判成立、写 pending 签与 `out/vsigns/` 信封 → E 报 D → D 携带给 B → B 登记后按 sha 认签。V 在这条链上不可替代的地方：**它是唯一给出「证明级」两态结论的人**；没有 V 的签，命题就抬不到 `pre_theorem`，H 也不能把文字证明当已审过的凭据。

## 6. 关键边界与常见误读

1. **「V 能改证明」——不能。** V 只读只判；改稿是 F/B 的活，退回时说明哪一步、缺什么依据。
2. **「V 判数学对错之外还管方向」——不。** 「这条命题值不值得做、下一步往哪走」是 D 的活。
3. **「V 落签」——判定与写盘是两件事。** 未在册档由 V 颁签信封；在册档由收方秘书按台账计数落签；稿上的签块由秘书落，V 手上没有落签口。
4. **「成立 = 数学上正确」——不是。** 成立是「沿要查的角度没找到要改的、findings 为空」；V 不声称证明它正确。
5. **「V 也审稿件/判格式」——不。** 那是 H 的活；V 不判体例、不判五元位过了哪几位。
6. **「未在册的稿不能签」——不对。** 先签后登记是正路：V 落 pending 签行与 `out/vsigns/` 信封，B 登记后按正文 sha 认领，`pending_sign_covers` 补覆盖。
7. **「V 审稿可以带 `proof_no`」——已退场。** `verify_proof` 不接收 `proof_no`；号只在台账，签认的是稿路径与正文 sha。

## 7. 源码与复算指针

- 声明与动作：`specs/v.py::SPEC`、`specs/v.py::ACTIONS`（3 个：`verify_proof`、`list_verifications`、`read_proof`）。
- 实现：`agent_v/core.py`、`v_prompt.py::cold_start_prompt`、`v_ledger_write.py::record_verification`、`v_pending_write.py::record_pending_sign`、`v_defect.py`、`v_defect_faultkind.py`、`v_sign.py`、`v_sign_flip.py`、`v_grades.py`、`v_standing.py`、`v_streak.py`、`v_surface.py`、`v_unverified.py`、`v_gap_pending.py`。
- 判据与词表：`v_vocab.VERDICTS`（`有毛病`、`成立`）、`v_vocab.FAULT_KINDS`（`math`、`procedural`、`style`、`contract`）、`v_vocab.SIGN_STREAK_NEED` / `EXHAUSTION_SIGN_STREAK_NEED`、`sign_counting.py`、`secretary_sign.py::SignMixin.decide_sign_issuance`、`vsigns.py::issue` / `pending_sign_covers` / `registered_proof_slot_of_body`、`obligations.ensure_fix_defect`、`verifications/pending/<正文sha>.jsonl`、`out/vsigns/<正文sha>.json`。
- 提示词与技能：`agent_prompts.system_prompt("V", registry=…)`；`agent_skills` 的「你只产审稿意见：签的判定与写盘是两件事」「复核一份证明：两态结论 + 指到那一步」「复核对象必须是自足的命题；三轴逐轴看，任一轴不过整条不过」。
- 关键测试：`tests/test_v_verdict_is_two_states.py`、`tests/test_v_sign_gate_streak.py`、`tests/test_v_axis_comes_from_the_secretary.py`、`tests/test_v_prompt_points_at_exhaustion_review.py`、`tests/test_v_verification_carries_producer_role.py`、`tests/test_v_sign_reading_keeps_last_verdict.py`、`tests/test_pending_sign_and_same_body_registration.py`、`tests/test_no_longer_needed_cannot_drop_a_signed_proof.py`、`tests/test_f_reads_vs_two_states.py`。

复算（`agentflow/` 下，`$env:PYTHONPATH='src'`）：

```powershell
python -c "from agentflow import specs,capabilities as C;print([a.action for a in specs.action_table()['V']]);print(sorted(C.WRITE_SETS['V']),sorted(C.ALLOWED_EDGES['V']))"
python -c "import agentflow.v_vocab as V;print(V.VERDICTS,V.FAULT_KINDS,V.SIGN_STREAK_NEED,V.EXHAUSTION_SIGN_STREAK_NEED)"
```
