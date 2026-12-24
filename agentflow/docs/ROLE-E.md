# 角色 E：数值与穷举实验

> 2026-12-24。一句话：E 是队伍里「把直觉变成可判的数值事实」的人——写脚本、跑脚本，让代码而不是模型来读结果，把「支持 / 反例 / 没结论」登记成可复跑的一行；穷举到覆盖全域时，它出的是一份要 V 会审的证明稿。声明真身是 `specs/e.py::SPEC` 与 `specs/e.py::ACTIONS`，实现落在 `agent_e/`。

## 1. 定位：为什么需要 E

数学里有很多断言能靠有限计算确认或推翻：在给定参数范围内枚举、算数值、构造小规模反例。这些计算如果不留脚本、不留退出码、不留日志，就只是「我跑了一下」，下一个人没法复现；而且模型很容易把「跑过了」写成「成立」。E 的职责就是让计算成为可复算的证据：程序是什么、跑出什么、退出码是什么、结论支持哪一档。

E 与相邻角色的区别：F 写的是自然语言证明（拿 V 的签）；E 写的是程序与实验（它的凭据是 `experiments` 行 + 代码哈希 + 真实退出码 + 检查器/脚本原话）；L 把命题搬进 Lean 做机器检查；B 把 E 的产物收录成台账行。E 的典型误根写在 `specs/e.py::SPEC.brief.signature_error` 里：把跑不过的代码块当成通过。

一句话记住 E：**结果由代码判，不由模型判；找不到反例才写 `supports`，读不出结论就写 `inconclusive`，跑没跑成另写 `failed`/`unknown`——这三档就是 E 交给别人的全部。**

## 2. 能干什么：三个真实场景

### 场景一：把一条断言变成一次数值实验（`run_experiment`）

D 或 F 派 E 做一次实验：给可判的 `claim`、可追踪的 `claim_key` 与盘上的 `script_path`（脚本必须先存在，不存在会被拒）。`method` 是 `numeric` / `symbolic` / `exhaustive_search`（`experiment_methods.COMPUTATIONAL_METHODS`；`formal` 不归 E，第一句就拒 `formal_not_in_e`）。E 把「对象、范围、判据」写进 `claim` 与 `params`，然后跑脚本；脚本在 stdout 打印**单独一行**、行首就是 `REPRO_RESULT: {"result": "supports" | "refutes" | "inconclusive", ...}`，E 用 `verify.run_experiment` 落一行 `experiments`（`result`、`exit_code`、`code_hash`、`observations`、`artifact_paths`），同时留下 `out/exp-logs/exp-<号>.log` 的原样输出；同事务里还会落一行 `conjectures`（「这条断言我提出过」）。`verify.evidence_for` 是三态查询（没查 / 查了没有 / 查到了什么），`verify.list_experiments` 只读列举，默认回本实例的行。`refutes` 必须带非空 `counterexample`，只写进 `certificate` 不算数；`supports` 是可复算的交叉验证，最多把证据抬到 `strong_conjecture`，要 `pre_theorem` 还得另有证明与 V 签。`inconclusive` 只是「跑过、没结论」，不抬任何档。

### 场景二：穷举证明（覆盖全域的穷举→`e-proof` 手稿→派 V）

业主口径：纯数值实验把整个命题穷尽验证掉时也算证明，理由是「穷举」，签名是那份程序。穷举按一份协议跑：活前先报三件套——搜索空间（多大、怎么算出来的）、穷尽的判据（`exhaustive` 要写成顶格布尔 `true`，并说清为什么不漏：用了哪些对称性/边界处理）、边界怎么处理；②③写进 `out/experiments/<实验号>/exhaustion.md`。跑完把这一档落成 `manuscripts/E/e-proof-<稿号>.md`（`## 命题` / `## 证明` / `## 依赖`；`## 证明` 只放穷举论证，程序地址去实验行的 `code_path` 读，程序设计住 `observations["design"]`），然后**自己派 V** 会审（`V.verify_proof`，带 `proof_manuscript`）。写侧只写 `signer_required="V"` 与 `review_state="pending_review"`、`signed_by` 留空；V 到底签没签，由读侧 `numericproof.exhaustion_backing` 读 V 的台账回答（`is_signed_exhaustion` 只是缺陷信号）。没有 V 会审签，B 整笔拒（`proof_needs_third_party_signature`）；签了才到 `theorem`。如果三件套不全，实验行只会落成 `cross_check`，不会冒充穷举证明。

### 场景三：作废一个实验、记下替换链（`verify.void_experiment`）

实验行不能物理删。发现脚本错、参数错或有更新的实验替代了它时，E 用 `verify.void_experiment` 撤销这一行：只给 `experiment_id` 与一句 `why`，谁撤的、何时、换成的 64 位 sha、理由与理由码由框架现算并留痕。若同时给出 `replaced_by_experiment_id`，同一事务会在 `experiments.observations["evidence_supersession"]` 落一条结构化链：`replaced_by_experiment_id`、`at`、`by`、`reason_code`、`why`（有身份再加 `by_instance_code` / `by_task`）。目标必须存在、不得是自身；`verify.list_experiments` 会回投 `replaced_by_experiment_id` 与 `evidence_supersession`（F8）——审计者能从读数直接看出一条作废实验被哪条替代。老实例留下的实验行若原主已终态，E 用 `manuscripts.adopt_claim`（同族、无活主才可）接过来，之后才归它改。

## 3. 关键工具逻辑与实现

E 的证据链只有一条：**脚本原话 → 日志 → `experiments` 行 → 手稿（两族）→ V 会审（穷举档）**。这一节按这条链拆开。

### 3.1 `run_experiment`：一次实验怎么跑、怎么判、落什么

入参：`claim`、`claim_key`、`script_path`（必填，脚本必须先在盘上，不在会被拒）、`method`（`numeric` / `symbolic` / `exhaustive_search`；`formal` 第一句拒 `formal_not_in_e`）、`params`、`timeout`、`for_question_id`，以及穷举相关的 `certificate`、`search_bound`、`design`、`enumeration`、`exhaustive`、`search_space`、`kind`。

跑法：脚本在 stdout 打印**单独一行**、行首就是 `REPRO_RESULT: {"result": "supports" | "refutes" | "inconclusive", ...}`，后面直接跟一个 JSON 对象；E 用 `verify.run_experiment` 落一行 `experiments` 并写 `out/exp-logs/exp-<实验号>.log` 的原样输出。`result` 只能取 `schema.EXPERIMENT_RESULTS` 三值；`refutes` 必须带非空 `counterexample`，只写进 `certificate` 不算数；`exit_code` 是进程真实退出码（没跑成是 `None`，不许拿 0 冒充）。`code_hash` 是脚本内容的哈希（E 取前 16 位）；`artifact_paths` 记报告/日志位置；`observations` 存 `method` / `result` / `design` / `scaling` 等读数。同事务还会落一行 `conjectures`（「这条断言我提出过」）。`verify.evidence_for` 是三态查询（没查 / 查了没有 / 查到了什么），`verify.list_experiments` 只读列举（默认回本实例的行）；`verify.code_hash` 现算文件哈希。

读数的「可复算三样」：`REPRO_RESULT` 里除 `result` 外还要 `bound`（这次搜到哪个界）、`strategy`（枚举策略名）、`scaling`（成本曲线）；`data` 里写清这次核的对象（如 `{"n": 30, "degrees": [3]}`）。缺了这三样，读的人只看得到一个结论词。

### 3.2 两族手稿与穷举三件套

**普通数值稿**：`manuscripts/E/e-num-<E稿号>.md`，只有 `## 命题` 与 `## 数值结果`，`proof_text` 留空、`evidence_kind=cross_check`、等级 `strong_conjecture`，不送 V，由 D 交 B 走绿色通道收录（收录时仍过命题形态闸 `proposition_form_refused`）。**穷举稿**：`manuscripts/E/e-proof-<稿号>.md`，三节 `## 命题` / `## 证明` / `## 依赖`；`## 证明` 只放穷举论证（③），程序地址去实验行的 `code_path` 读（①），`exhaustion.md`（②）写进 `out/experiments/<实验号>/exhaustion.md`。②③ 的落点是 `exhaustionreport.landing_problems` 唯一判据（三块齐不齐的读写都从这里取），`numericproof.exhaustion_problems` 是「这一档算不算穷举证明」的唯一入口：搜索空间（`search_space`：多大、怎么算出来的）、穷尽的判据（`exhaustive` 顶格布尔 `true`，说清为什么不漏——对称性/边界处理）、覆盖与边界说明（②③ 报告），缺任何一条（包括「说不清」那档）就只能落 `strong_conjecture`（`SUPPORTED_ONLY_KIND` 即 `cross_check`）。`numericproof` 里 `PROOF_SIGNER` 只能是 V、E 是 `NUMERIC_AUTHOR`（写进 `proof_authors`）；写侧只写 `signer_required="V"` 与 `review_state="pending_review"`、`signed_by` 留空；V 到底签没签，由读侧 `numericproof.exhaustion_backing` 读 V 的台账回答（`is_signed_exhaustion` 只是缺陷信号，不是凭据）。

**穷举 → V 会审 → 收录**：穷举按协议跑（先报三件套，跑完把 ②③ 落 `exhaustion.md`、把论证落 `e-proof` 稿）→ E 自己派 V（`E→V`，`verify_proof` 带 `proof_manuscript`）→ V 走穷举型证据会审（程序地址可读、退出码、代码哈希、②③ 与覆盖说明等七项机械检查 + 自然语言判断）→ V 判「成立」后，E 把带签的报告交 D（`E→D`）→ D 写目录行四格、携带给 B → B 收录到 `theorem`。没有 V 会审签，B 整笔拒（`proof_needs_third_party_signature`）。

### 3.3 `void_experiment` 与 `evidence_supersession`

实验行不能物理删。`verify.void_experiment(experiment_id, why, …)` 只收「哪一行 + 一句为什么」，其余五格由 `void_trail_for` 现算：`voided_by`（本趟 actor）、`voided_at`（事务内 `S.now_iso()`）、`voided_code_to`（换成的 64 位 sha）、`void_reason`、`void_reason_code`（受控理由码）。若给出 `replaced_by_experiment_id`，同一事务在 `experiments.observations["evidence_supersession"]` 落结构化链：`replaced_by_experiment_id`、`at`、`by`、`reason_code`、`why`（有身份再加 `by_instance_code`/`by_task`）；`supersession_for` 校验目标存在、不得自身、理由码在受控表；`verify.list_experiments` 回投 `replaced_by_experiment_id` 与 `evidence_supersession`（F8）。`schema.EXPERIMENT_STATUSES` 是 `active`/`voided`；作废后行还在、留痕可核。E 自己那一族（`e-proof`/`e-num`）的旧稿由原主终态/销号时，E 用 `manuscripts.adopt_claim`（同族、无活主才可）接过来再改；`run_experiment` 的自动撤销也走同一把 `void_trail_for`。

### 3.4 中止与读数

收到叫停（`.agentflow-stop` 落盘）时，框架会在约 0.2 秒内终止正在跑的实验脚本，并把这一条记成「用户叫停」而不是「超时」——那是两件事。`program.stop` 可停自己的子进程。读不到代价读数是常态，如实说读不到；`method` 不是 `numeric`/`symbolic`/`exhaustive_search` 时是 `formal_not_in_e`；改/删别人的实验行是 `row_not_yours`。E 的读数一律是「文件 + 哈希 + 退出码」，不是一句「跑过了」。

## 4. 工作纪律

**必须先做的。** 数值结果的判读必须是确定性的：脚本输出的数字由代码判，不许过模型。跑之前先估规模——枚举类先算状态数，超预算就换构造、随机加精确核验，别硬跑。每条实验留两样原话：`exit_code`（进程真实退出码；没跑成是 `None`，不许拿 0 冒充）与脚本原样输出。数值脚本要在 `REPRO_RESULT` 里报 `bound`（这次搜到哪个界）、`strategy`（枚举策略名）、`scaling`（成本曲线）——「搜到哪儿、花了多少、用什么策略」；`data` 里写清这次核的对象。每条要引用的结论，写清它的适用域；撞见的反例/玩具例先落 `experiments`（`result=refutes` + 非空 `counterexample`），再交 D 写进研究手稿的「例子与反例」那一节（`E→D` 是直接边）——撞见的例子不落下来就等于没发现。引文无法核实的关系退回 B；反例的结论交回 D，不自己改别人的结论。

**绝不能做的。** 不自己把等级报到 `theorem`；不替脚本自报的「proof 级证据」背书（一律按凭据降级：计算类最多 `strong_conjecture`）；不把 `refutes` 写成没有反例的证否；不为了「补证据」造一个反例；不替 B 入库；不通过通用写口改/删别人的实验行（`row_not_yours`）；不把 `formal` 当自己的方法。改别人的结论、写 `statements`、写学术断言都不归 E。

**失败、三态与留痕。** 实验失败、代码跑不过、读数不存在，如实落 `failed` 或 `unknown`，不补写结论；脚本自报 `proof` 按凭据降级；`inconclusive` 不是失败但也不抬档。穷举缺三件套（搜索空间 / 布尔 `exhaustive` / 覆盖与边界）只落 `cross_check`，不会变成 proof；`artifact_not_lean` 是 L 那一侧的事。实验行的 `exit_code=None` 是没跑成，不是 0。`verify.void_experiment` 的替换目标不合法、`refutes` 缺反例，都是当场受控拒——照拒信补齐或改档，不要换个 `table.update` 绕过去。

**被中止与预算。** 收到叫停（`.agentflow-stop` 落盘）时，框架会在约 0.2 秒内终止正在跑的实验脚本，并把这一条记成「用户叫停」而不是「超时」——那是两件事。先估规模再跑；读不到代价读数是常态，别当停摆，如实说读不到。要等就挂 `clock.timer_start`；看直接下级一层用 `trace.children`；请父代理帮忙用 `conductor.escalate`。预算耗尽时停手，把已经拿到的 `bound` / `strategy` / 读数写清楚，不硬撑。

## 5. 协作方式

E 的入边是 **M**（M 自己写的核验脚本或 G8 复跑；研究执行归 D）、**D**（派实验）、**F**（要证否的具体断言）、**H**（对实验读数有疑时请 E 核）；出边是 **B**（交稿供收录）、**D**（读数回 D）、**V**（穷举档送审）。E 不写 `statements`，也不替 B 登记。

一个按情形的交接故事：D 让 E 验一个「小规模上有没有反例」的断言 → E 写脚本、跑、`verify.run_experiment` 落实验行，得到 `result=refutes` 与非空 `counterexample` → E 把结论交回 D，D 写进研究手稿的「例子与反例」，并据此改方向或立新问题。若是 `supports`，E 落 `manuscripts/E/e-num-<稿号>.md`（`## 命题` + `## 数值结果`），由 D 转 B 收录：绿色通道，`strong_conjecture`、`proof_text` 留空、不送 V，收录时仍过一次命题形态闸（`proposition_form_refused`）。若是穷举，E 落 `e-proof` 稿并自己派 V；V 判 `成立` 后，E 把带签的穷举报告交 D，D 的目录行写四格，再由 D 携带给 B 收录到 `theorem`。H 读稿时若对实验读数有疑，会派 E 核；M 需要复跑验收时也可派 E 跑核验脚本。

E 在这条链上不可替代的地方：**它是唯一产出「代码哈希 + 真实退出码 + 可复跑日志」型证据的角色**。F 的证明由 V 签，L 的机器检查由检查器原话背书，而「在某个范围内枚举过/算出过」这件事只有 E 的实验行能提供。

## 6. 关键边界与常见误读

1. **「E 能定 theorem」——不能。** 数值支持最多 `strong_conjecture`；穷举要三件套齐、`e-proof` 稿经 V 会审签，才可能到 `theorem`。
2. **「形式化也是 E 的活」——不是。** `method="formal"` 归 L；E 第一句拒 `formal_not_in_e`。E 与 L 共用同一个检查器桥接层，但入口不同。
3. **「脚本说 proof 就算 proof」——不算。** 脚本自报一律按凭据降级；凭据是 `experiments` 行的 `method` / `result` / `code_hash` / `exit_code` 与（穷举时）V 的签。
4. **「实验跑坏了就删掉」——不能删。** 用 `verify.void_experiment` 作废并留五格留痕；被替代的写 `evidence_supersession`。通用写口不能改/删别人的实验行。
5. **「数值手稿要送 V」——看是哪一族。** `e-num-*` 走绿色通道不送 V；`e-proof-*` 是签载体，必须 V 会审。
6. **「跑一次就算证据」——不够。** 要有 `REPRO_RESULT:` 协议行、日志、真实 `exit_code`、`bound` / `strategy` / `scaling` 与适用范围；只有 `inconclusive` 的读数不抬档。

## 7. 源码与复算指针

- 声明与动作：`specs/e.py::SPEC`、`specs/e.py::ACTIONS`（4 个：`run_experiment`、`evidence_for`、`list_experiments`、`run_script_experiment`）。
- 实现：`agent_e/core.py`、`agent_e/run_experiment.py`、`agent_e/evidence_for.py`、`agent_e/list_experiments.py`、`agent_e/void_experiment.py`（`evidence_supersession`）、`agent_e/check_formal.py`（接口复用）。
- 判据与词表：`experiment_methods.COMPUTATIONAL_METHODS`、`schema.EXPERIMENT_RESULTS` / `EXPERIMENT_METHODS` / `EXPERIMENT_EVIDENCE_KINDS` / `EXPERIMENT_STATUSES`、`numericproof.py`（`exhaustion_problems` / `exhaustion_backing` / `is_exhaustion_proof`）、`schema.Experiment.validate`、`agent_e/void_experiment.py::supersession_for`、`tools/verify_tools.py`（`verify.run_experiment` / `evidence_for` / `list_experiments` / `void_experiment` / `code_hash`）。
- 提示词与技能：`agent_prompts.system_prompt("E", registry=…)`；`agent_skills` 的「穷举证明：手稿 → 派 V 审 → 签到位 → 收方落签 → 上报 D」「先试能不能造出反例，再动手证」「小例先行：最小情形先跑通，再谈一般性」。
- 关键测试：`tests/test_e_dedup_exhaustion_and_code_hash.py`、`tests/test_e_voids_experiment_through_its_own_write_path.py`、`tests/test_f8_void_experiment_replacement_chain.py`、`tests/test_e_has_no_lean_side.py`、`tests/test_e_has_no_lean_memory_left.py`、`tests/test_example_is_taught_at_the_producing_action.py`、`tests/test_c_zone_e_prompt_names_the_true_credential.py`。

复算（`agentflow/` 下，`$env:PYTHONPATH='src'`）：

```powershell
python -c "from agentflow import specs,capabilities as C;print([a.action for a in specs.action_table()['E']]);print(sorted(C.WRITE_SETS['E']),sorted(C.ALLOWED_EDGES['E']))"
python -m agentflow.cli tools --role E
```
