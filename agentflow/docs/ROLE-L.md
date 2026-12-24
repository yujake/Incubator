# 角色 L：Lean 形式化

> 2026-12-24。一句话：L 是队伍的「形式化者」——它只在 Lean 开关打开时存在，把 B 已登记的那一条命题与其证明链路**忠实**搬进 Lean 源码，交给检查器真跑，并如实报 `verified` / `failed` / `unknown`。声明真身是 `specs/l.py::SPEC` 与 `specs/l.py::ACTIONS`，实现落在 `agent_l/`。

## 1. 定位：为什么需要 L

数学论文里有些关键命题值得让机器核一遍：检查器会把你写下的每一步当真的去验，不给「显然」面子。但机器只核你**写下的那条**——如果你把定理加强了、把假设改严了、把接不上的一步用 `sorry` 堵住，机器通过也不说明原文那条成立了。所以需要一个人把「自然语言证明」一步一步译成 Lean，同时负责「译得是不是原文」，并把检查器的原话与真实退出码原样交回来。这就是 L。

L 默认不存在：Lean 关着时 `leanscope.is_hidden("L")` 为真，按名取角色抛 `RoleHidden`，`B→L`、`L→C` 判 `forbidden_edge`（`lean_off` / `lean_unreadable`）；关着时 L 的提示词根本渲染不出来，所以「关着时的说法」由 B 的 `PROOF_CHANNEL_NO_LEAN` 与 G 的 `WRITING_SCOPE_NO_LEAN` 承担。Lean 开着时用户仍可用 `run-agent L` 单条执行（那是入口，不是边）；关着时 `run-agent L` 以退出码 2 拒绝（`cli` 检查 `leanscope.is_hidden`），不会跑。

L 与相邻角色的区别：E 做数值/穷举，不碰 Lean（`formal_not_in_e` 第一句拒）；V 是证明级审阅、给人签；B 是唯一入口（只有 B 能派 L）；C 只被 L 召来梳理证明链。L 的典型误根写在 `specs/l.py::SPEC.brief.signature_error` 里：把没跑成的检查写成 `verified` 或 `failed`（`unknown` 被折进另外两档，读者分不出命题可疑还是我们没验）。

一句话记住 L：**忠实比漂亮重要；机器说通过只说明它核了你写下的那条，写下的是不是原文那条是你的责任；检查器跑不过就说跑不过，检查器不存在就说不知道。**

## 2. 能干什么：三个真实场景

### 场景一：`formalize`——把一条在册命题译成 Lean 并真跑

B 判断某条命题值得付检查器成本，就用 **`summon` 形状**（底层 `Conductor.summon`；`conductor.summon` 这个工具名只在 M 的工具面上）派 L，给 `stmt_id`、要验的证明链（`proof_text` 逐字；同一命题有多份证明时点明那一份 `proof_no`）与库里已核过的依赖。用户点名「这一条要形式化」是许可的唯一来源；没人指定就不做。L 用 `formalize`：必填 `claim`、`source`、`declaration_name`，可带 `statement_id`（钉住被形式化的那一条）、`proof_no`、`path_source`、`imports`、`timeout_sec`。它先把 B 的 `statement_full` 与 `proof_text` 逐句读一遍，把每一步与打算写的 Lean 声明/策略一一对上；然后写源码，`-- step <k>` 独占一行标出每一步的落点，`-- assume <文本>` 标出补的假设；源码、逐步对照 `out/formal-logs/formal-<6位号>.steps.jsonl` 与 sha 由 `formalize` 同一笔落盘（手写或改 `.lean` 会让对照表与源码脱钩，所以 L 没有通用 `fs.write`/`fs.edit`，盘上写东西只有 `formalize` 这条路）。源码落 `code/formal/formal-<6位号>.lean`；同一条命有多份证明时，第 1 份走 `formal-<6位号>.lean`，其余走 `formal-<6位号>__p<n>.lean`。

任何 Lean 调用之前先过自检（`leantoolchain` 的五步：解析 / 版本 / 正样例 / 反控 / Mathlib 与图论）；自检不过就如实回 `unknown` 并给原因，不起检查器、不抛栈。`formalize` 返回 `coverage`：`steps_total` / `steps_mapped` / `unmapped` / `sorry_lines`——漏一步或有 `sorry` ⇒ 结论只能是 `unknown`（含 `sorry` 的文件会正常编译通过，那不是证明）。结论三态：`verified` / `failed` / `unknown`；`unknown` 一定带原因（自检不是 usable / 检查器不存在 / 超时）。`path_source` 记这个号是谁选的（B 指定 / 照 C 的建议 / L 自己决定），空 = 没交代，不许替调用方编来源。改一版再验时把上一版返回的 `path` 以 `script_path` 传回来：原地覆写同一份 Lean 程序、沿用同一个号（与 E 的 `run_experiment(script_path=…)` 同一口径）；已绑实验行的程序不许原地改（`script_path_not_reusable`）。

**`formalize` 不写 `experiments`**：它落源码、逐步对照与检查器原话，副作用只在工作区（文件）与 exec，不落表。要落 `method="formal"` 的实验行用 `record`：按 `statement_id` 读台账正文、对 `code_path` 的 `.lean` 现跑一次，把 `status`/`verified`/`checker`/`output_sha256` 写进 `experiments`；调用方给的读数只用于对账，与现跑不一致受控拒 `reading_mismatch`，一行不写；`code_path` 不是 `.lean` 拒 `artifact_not_lean`；`proof_no` 号不在册 / 多路径未给号受控拒；`proof_sha256` 是这一份正文的指纹（读侧拿它与现行正文比，不符就是「验过、过期了」）。`record` 刻意不碰 `statements`：形式化不等于审过，命题升档仍要 V 的签。

### 场景二：`check_formal`——只跑一次检查，不落台账

想把一段 Lean 源码或工作区里已有的 `.lean` 文件交给检查器跑一次，用 `check_formal`：`source` 与 `script_path` 二选一（`claim` 必填）。前置自检不是 usable 时如实回 `unknown` 并给原因；查了没通过（`compile_error` / `uses_sorry` / `extra_axioms` / `decl_mismatch`）与没查成（`unknown`）是两件事。`check_formal` 是 `read` 动作，不写文件、不落台账——它是 L 的试探口，正式凭据仍是 `formalize`/`record` 落的 `experiments` 行。失败要分类，且试错要有代价意识：只改检查器原话指出的那一处，别整篇重写。

### 场景三：失败或对不上时，把诊断交回 B

`formalize` 判出「失败或对不上」（例如 `failed`、或 `unmapped` 非空、或命题与台账对不上）时，L 按受控形态把汇报投进 B 的收件箱：命题号、失败类型（`unfaithful_step` 漏一步 / `missing_hypothesis` 缺假设 / `sorry_needed` 只能 sorry / `statement_mismatch` 与台账对不上）、具体第几步、建议 B 补什么。B 按它改证明，再走 `B→V` 重签；若判断缺陷在证明路线本身，B 可派 D 开展研究（`B→D`）。L 不直接给 V 签，也不改 B 的稿；`formalize` 判出的结论只对「这一份源码 + 这一版正文」负责——正文换了 sha，旧的形式化结论就不自动成立，要再验。需要梳理证明链时，L 可派 C（`L→C`，唯一出边）；C 只读分析，不改变任何写权限。

## 3. 关键工具逻辑与实现

L 的工具面（Lean 开时 32 件）里属于它的只有 `formal.formalize` / `formal.check_formal` / `formal.record` 三件，外加只读的 `fs.*`、`table.*`、`manuscripts.*` 与通用时钟/监控；另有两个只读事实入口：`TOOLCHAIN_FACTS` 与 `leantoolchain` 的五步自检。这一节拆开。

### 3.1 `formalize`：把一条在册命题译成 Lean 并真跑

`formalize` 必填 `claim`、`source`、`declaration_name`；可带 `statement_id`（钉住被形式化的那一条）、`proof_no`（同一条命有多份证明时指明验哪一份）、`path_source`（这个号是谁选的：B 指定 / 照 C 的建议 / L 自己决定）、`imports`、`timeout_sec`、`script_path`（上一版返回的 `path`，原地覆写同一份 Lean 程序并沿用同一个号；已绑实验行的程序受控拒 `script_path_not_reusable`）。候选号由 `proof_no` 解析（`proof_path_not_found` 号不在册；`proof_path_unspecified` 多份而不给号，一个字节都不写），`path_id` 是第几条证明、`proof_sha256` 是现行正文指纹。

落盘：源码落 `code/formal/formal-<6位号>.lean`（同一条多证明时第 1 份走主名，其余 `__p<n>.lean`），逐步对照落 `out/formal-logs/formal-<6位号>.steps.jsonl`，源码、对照与 sha **同一笔**落盘。源码里每一步用独占一行的 `-- step <k>` 标出落点，补的假设用 `-- assume <文本>` 标出；`coverage` 返回 `steps_total` / `steps_mapped` / `unmapped` / `sorry_lines`；漏一步或有 `sorry` 只能是 `unknown`（含 `sorry` 的文件会正常编译通过，那不是证明）。这是 L 唯一的盘上写口：没有 `fs.write`/`fs.edit`，要改版就再 `formalize`。**`formalize` 不写 `experiments`**：副作用只有工作区文件与 exec，不落表。

### 3.2 `check_formal` 与 `record`：只跑一次 vs 落实验行

`check_formal`：`source` 与 `script_path` 二选一（`claim` 必填）；只跑一次检查，不写文件不落台账（`read` + exec）。前置自检不是 usable 时如实回 `unknown` 并给原因；查了没通过（`compile_error` / `uses_sorry` / `extra_axioms` / `decl_mismatch`）与没查成（`no_backend` / `timeout` / `import_unavailable` / 自检不过 ⇒ `unknown`）是两件事。试错要有代价意识：只改检查器原话指出的那一处。

`record(statement_id, code_path, …)`：按 `statement_id` 读台账正文，对 `code_path` 的 `.lean` 现跑一次，落一行 `experiments`（`method="formal"`、`code_path`、`code_hash`（全长）、`exit_code`、`verifier_output`、`status`/`verified`/`checker`、`proof_no`、`path_id`、`proof_sha256`）；调用方给的 `status`/`verified`/`checker` 只用于对账——与现跑不一致受控拒 `reading_mismatch`，一行不写；`code_path` 不是 `.lean` 拒 `artifact_not_lean`；`proof_no` 号不在册 / 多路径未给号同样受控拒。写集只有 `experiments` 这一格；`record` 刻意不碰 `statements`：形式化不等于审过，命题升档仍要 V 的签。

### 3.3 Lean 工具链与自检

任何 Lean 调用前先过 `leantoolchain` 的五步自检：**解析 / 版本 / 正样例 / 反控 / Mathlib 与图论**；自检不过就如实回 `unknown` 并给原因，不起检查器、不抛栈。`TOOLCHAIN_FACTS` 给现算的检查器与 Mathlib 读数：`import` 只写自己用到的那几行，Mathlib 不可用时写不依赖 Mathlib 的自足文件——缺库导致的编译失败是缺库，不是命题不成立。源码检查仍走唯一桥接层 `verify.check_formal`（`agent_l._CheckFormalL` 继承 E 的实现、最终调到同一个函数）；两条入口的差别（自检闸、三态形状）要看得见，所以工具挂在自己的组 `formal.*` 下，不把 L 塞进 `verify_tools` 的 roles。

### 3.4 Lean 关着时：不存在，不是「跑不动」

`leanscope.LEAN_ONLY_ROLES == ("L",)`，`lean_reading` 按「环境变量 `AGENTFLOW_LEAN_ENABLED` > 设置文件 `toolchain.lean_enabled` > 缺省 `False`」判档。关着时 `is_hidden("L")` 为真、`require_visible` 抛 `RoleHidden`、`B→L` 与 `L→C` 判 `forbidden_edge`（`lean_off` / `lean_unreadable`）；完整装配（`build_registry(store=…, workspace_root=…)`，等价 `agentflow --root data tools`）在 Lean 关时不装配 L（工具 0 件、角色缺席）；Lean 开时 L 32 件。无参 `build_registry()` 不装 `formal_tools`、也不含 L（Lean 开 116 件 / 关 113 件）。L 的提示词在关档时渲染不出来。用户入口 `run-agent L` 在关着时**以退出码 2 拒绝**（`cli` 报「角色 L 只在 Lean 形式化开关打开时存在」），不是运行失败的 1；开着时它是入口（不经过 `ALLOWED_EDGES`，也不因此给 L 加边）。Lean 开关本身由 `TOOLCHAIN_FACTS` 第一行反映；`H` 采信时也按那一行判。

### 3.5 失败分类与三态

`verified` / `failed` / `unknown` 是三档，不许折：`failed` 是查了没通过（`compile_error` / `uses_sorry` / `extra_axioms` / `decl_mismatch`）；`unknown` 是没查成（`no_backend` / `timeout` / `import_unavailable` / 自检不是 usable / `coverage.unmapped` 非空 / 有 `sorry_lines`）。工具调用成功（`ok(...)`）与结论通过不是一回事：`compile_error` 是一次成功的工具调用，`data.status="failed"`；只有没接线、参数非法到起不来才 `fail(...)`（`not_wired` / `param_error`）。失败诊断按受控形态投回 B（命题号 + 失败类型 `unfaithful_step` / `missing_hypothesis` / `sorry_needed` / `statement_mismatch` + 第几步 + 建议补什么），不进 `verifications`；重签由 B 走 `B→V`，严重缺陷由 B 通知 D。L 的 `formalize` 结论只对「这一份源码 + 这一版正文」负责；正文换了 sha，旧结论不自动成立。

## 4. 工作纪律

**必须先做的。** 只形式化 B 已登记的那一条：假设、量词、定义、命题的名字都不许改写。忠实复述是逐条义务：B 的 `proof_text` 里每一步都要在 Lean 源码里找得到一个落点（一行、一个策略、或一个被显式命名的中间引理）；接不上的那一步如实记成缺口，不许用 `sorry`/`admit` 把它堵住。检查器原话（`verifier_output`）与真实退出码（`exit_code`）是形式化证据的唯一凭据：没跑成就是没跑成，退出码绝不用 0 冒充跑过。任何 Lean 调用前先过自检；`import` 只写自己用到的那几行（Mathlib 能不能用看 `TOOLCHAIN_FACTS` 的现算读数，读数说不可用时写不依赖 Mathlib 的自足文件——缺库导致的编译失败是缺库，不是命题不成立）。

**绝不能做的。** 不加强假设、不弱化结论、不改写命题来让它好证；不用 sorry/admit 填缺口；不把没跑成的检查写成 `verified`/`failed`；不拿模型的话代替检查器的原话；不改台账里的命题与证明（B 的登记是唯一来源）；不自己动 `statements`（写集只有 `experiments`，且只有 `record` 落这一行；`record` 明写不动 `statements`）；不手写/手改 `.lean`（没有通用写口，只有 `formalize` 一条路）；不发起形式化（那不是 L 的事，L 只被 B 唤起）；不判「这条命题值不值得做」；不自己找 V 要签。

**失败、三态与留痕。** `verified` / `failed` / `unknown` 三态不许折：`compile_error` / `uses_sorry` / `extra_axioms` / `decl_mismatch` 是查了没通过（`failed`）；`no_backend` / `timeout` / `import_unavailable` / 自检不过是没查成（`unknown`）。`proof_path_not_found`（号不在册）、`proof_path_unspecified`（有多份证明没给 `proof_no`，一个字节都不写）、`script_path_not_reusable`、`artifact_not_lean`、`reading_mismatch` 都是受控拒——照拒信补齐，不绕过。`coverage` 里 `unmapped` 非空或有 `sorry_lines` 时，只能 `unknown`。

**等待、取消与预算。** 等检查器、等 B 回信时挂 `clock.timer_start`，不空转；`trace.children` 看直接下级一层；要请父代理帮忙用 `conductor.escalate`。L 也有 `conductor.retire_child` / `void_items`（通用/父角色工具），但协作面只有 `B → L → C`。被取消或停机时，把已落盘的源码、步骤对照与已得的三态结论留下；没有跑完就如实说没跑完。

## 5. 协作方式

L 的入边只有 **B**（`B→L`，唯一入口）；出边只有 **C**（`L→C`，只为梳理证明链）。A、E、F、G、H、M、V、D 都不能直接派 L：`M` 不直连 L，`F→L`、`E→L`、`D→L` 都没有边；Lean 开着时用户 `run-agent L` 是入口不是边（关着时该命令退 2）。L 的工作回执交回 B；失败诊断也投 B；重签由 B 走 `B→V`；严重缺陷由 B 通知 D。

一个按情形的交接故事：用户点名某条命题要形式化 → M 把这个要求交给 B → B 逐条派 L，给 `stmt_id`、要验的证明链、多证明时的 `proof_no` 与已核依赖 → L 读 B 的 `statement_full`/`proof_text`、写 Lean 源码、过自检、交检查器跑 → 得到 `verified`（`coverage` 全覆盖、零 sorry）或 `unknown`（缺库/超时/自检不过）或 `failed`（`compile_error` 等）→ L 把检查器原话、真实退出码、三态结论与 `coverage` 交回 B；要落 `method="formal"` 的 `experiments` 行时走 `record`（现跑对账；`formalize` 本身不写表）。B 若还要它验另一份证明（另一个稿号或另一个 `proof_no`），另派一条；验完的结果由 B 决定要不要 V 签、要不要进论文。若 `failed` 是「漏一步/缺假设/与台账对不上」，B 改证明 → `B→V` 重签，再回到 L 重验。

L 在这条链上不可替代的地方：**它是唯一能把命题真正写进 Lean 并让检查器跑的人**。E 的数值/穷举证据与 V 的文本审阅都不能替代机器核；而机器核的凭据又必须由 L 忠实复述、逐条对照、如实报告三态。

## 6. 关键边界与常见误读

1. **「L 能给命题升档、能改台账」——不能。** 写集只有 `experiments`，`record` 不动 `statements`；通用写口拒 `statements`；就算走到秘书，`STATEMENT_WRITER_ROLES == ("B",)` 只让 B 写；没有 V 的签，命题也抬不到 `pre_theorem`。
2. **「Lean 关着时 L 只是跑不动」——不。** 关着时 L 不存在：`is_hidden("L")`、`RoleHidden`、`B→L`/`L→C` 判 `forbidden_edge`；L 的提示词不渲染。
3. **「L 可以手写/手改 `.lean` 文件」——不能。** 它没有 `fs.write`/`fs.edit`；盘上写东西只有 `formal.formalize`，它把源码、步骤对照与 sha 同一笔落盘。
4. **「`verified` 说明原文那条命题成立」——不。** `verified` 只说明检查器核过 L 写下的那条；写下的还是不是原文那条，是 L 的责任（忠实复述、`coverage`、`-- step` 标记）。漏一步或有 sorry 只能 `unknown`。
5. **「形式化是 E 的活，或是 F 可以发起的」——都不是。** `formal` 不归 E（`formal_not_in_e`）；F 不发起形式化；只有用户指定、经 B 派 L。
6. **「L 审稿时用 V 的 `proof_no`」——不同角色的参数别混。** V 的 `verify_proof` 不接收 `proof_no`；L 在多证明时用 `proof_no` 指明验的是哪一份，号只在台账。

## 7. 源码与复算指针

- 声明与动作：`specs/l.py::SPEC`、`specs/l.py::ACTIONS`（3 个：`formalize`、`check_formal`、`record`）；协作面常量与理由在 `specs/l.py::LATER_EDGES`。
- 实现：`agent_l/core.py`、`agent_l/formalize.py`、`agent_l/check_formal.py`、`agent_l/record.py`、`agent_l/report.py`（失败诊断投 B）。
- 判据与词表：`leanscope.py::LEAN_ONLY_ROLES == ("L",)`、`leanscope.is_hidden` / `require_visible` / `lean_reading`、`settings.lean_enabled`（环境变量 `AGENTFLOW_LEAN_ENABLED` 优先）、`tools/formal_tools.py`（`formal.formalize` / `check_formal` / `record`，`_ROLES_L == ("L",)`）、`leantoolchain.py`（五步自检）、`tools/verify_tools.py::check_formal`（唯一桥接层）、`schema.EXPERIMENT_METHODS` 含 `formal`、`specs/b.py::PROOF_CHANNEL` / `PROOF_CHANNEL_NO_LEAN`。
- 提示词与技能：`agent_prompts.system_prompt("L", registry=…)`；`agent_skills` 的「形式化：忠实复述 B 的证明链路，能机器核的才算数」。
- 关键测试：`tests/test_l_collab_surface_is_exactly_this.py`、`tests/test_l_collab_surface_is_respected_everywhere.py`、`tests/test_l_formal_role_reading.py`、`tests/test_l_is_isolated_when_lean_is_off.py`、`tests/test_l_prompt_names_the_graph_import.py`、`tests/test_l_wiring_and_isolation_matrix.py`、`tests/test_lean_switch_points_at_l.py`、`tests/test_lean_file_is_taught_by_channel.py`、`tests/test_f_has_no_formal_entry.py`、`tests/test_e_has_no_lean_side.py`。

复算（`agentflow/` 下，`$env:PYTHONPATH='src'; $env:AGENTFLOW_LEAN_ENABLED='1'`）：

```powershell
python -c "from agentflow import specs,capabilities as C;print([a.action for a in specs.action_table()['L']]);print(sorted(C.WRITE_SETS['L']),sorted(C.ALLOWED_EDGES['L']))"
python -c "from agentflow import leanscope as LS;print(LS.LEAN_ONLY_ROLES)"
python -m agentflow.cli tools --role L
```
