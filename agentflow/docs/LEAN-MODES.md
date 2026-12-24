# 有 Lean 与无 Lean：两种模式下的行为差异

## 一、先分清两个开关

系统里有两个名字相近、彼此独立的开关，最容易混淆。

| 开关 | 位置 | 缺省 | 管什么 |
|---|---|---|---|
| CLI `--lean` | `cli.py` 的 `start` 与 `run topic` / `project` 等运行入口，取 `on` / `off` / `auto` | 关 | 只管 runflow 的 Lean 段：找答复里的 ```` ```lean ```` 代码块并调 `check_lean` 核一遍，只有 `verified` 才算 proof |
| `toolchain.lean_enabled`（或环境变量 `AGENTFLOW_LEAN_ENABLED`） | `settings.py` | 关（`DEFAULT_LEAN_ENABLED = False`；读不懂按关，fail-closed） | 管 L 这个角色是否存在、`formal.*` 是否装配、提示词是否改写、E 与 L 的动作面、收工门 `load_bearing` 的判法 |

两者没有耦合关系。`--lean` 在 `topic`、`role`/`research`、`project` 三档有效（这三档都经过 runflow）；只跑单个角色的 `run-agent` 不接受它。要给智能体循环开 Lean，必须走设置开关 `AGENTFLOW_LEAN_ENABLED=1` 或 `settings.json` 的 `toolchain.lean_enabled`。四种组合的结果是：关与关 → 无 Lean 模式（当前默认）；`--lean` 开而设置关 → runflow 要核代码但形式化入口不可用，读数记 `lean_disabled`（“开启=是、跑过=否”）；`--lean` 关而设置开 → L 与形式化工具可用，但 runflow 的代码块那一段不跑；两者都开 → 真 Lean 模式，此时 runflow 用 `--prompt-version v2-lean` 才会走带形式化教法的提示词，`v1` 加 `--lean` 跑出来的仍可能是“没有可检查的代码”。

## 二、提示词面看到什么

`toolchain_facts_text()` 生成所有角色都读的 `TOOLCHAIN_FACTS`，它的第一行就是开关状态：关闭时写“Lean 形式化已关闭，本会话不做形式化验证（系统做不了）”，开启时写“已开启，本会话可以走形式化这条路”。`TOOLCHAIN_FORMAL` 那一段只发给手上有 `formal.*` 入口的角色（今天只有 L）；关着时 L 不存在，这段也不装配。`_apply_no_lean_variant` 在关档时对提示词做替换：删去讲形式化的行与整段说明；开档时逐字返回原文。

同一条开关还改写另外几处：`profiles_markdown` 的 E 那一行在关档时变成“数值实验与证明审阅……（本会话不做形式化验证）”；技能索引 `index_block` 在末尾加一句“本会话 Lean 形式化关闭”；`FACULTY_LOCAL` 与 `specs/h.py` 的措辞中性，两档相同。这些改写都会进入提示词摘要，所以改了任何一处都要抬 `PROMPT_VERSION`（见 [`TEACHING-VERSION-BUMP.md`](TEACHING-VERSION-BUMP.md)）。

## 三、角色与动作面

Lean 关闭时，L（`leanscope.LEAN_ONLY_ROLES`）被`is_hidden` 判定为不存在：不在角色表里，`formal.*` 不装配（`RegistryBuild.lean_off` 记 `formal_tools`），按名取角色的入口受控拒 `lean_off`，提示词里也不出现它。Lean 打开时，L 有三件工具：`formal.formalize`（写源码，`write_local` 且起检查器）、`formal.check_formal`（只读、起检查器，默认超时 600 秒）、`formal.record`（把一次形式化检查记成 `experiments` 行）。

`E.run_experiment(method="formal")` 在两种模式下都以受控理由码 `formal_not_in_e` 在第一句拒绝：形式化不属于 E，要走 L 的 `formal.formalize` / `formal.record`。`verify.detect_verifier` 在两种模式下都返回完整的键集合，其中 `can_do_formal = available ∧ lean_enabled`；关闭时 `note` 说明“那是许可问题，不是环境问题”，`note` 这一格只要写进 `returns` 就任何模式下都存在。

与 Lean 相关的失败分类有：`lean_disabled`（开关关着或读不懂，应改设置而不是重试）、`no_backend`（开着但机器上没有检查器）、`tool_crashed`（配置指了不存在的路径）、`import_unavailable`（`error: unknown package`，要装库或换 import）、`timeout`（默认 600 秒）、`compile_error`（真编译失败，记真实非零退出码）、`source_unreadable` / `decl_mismatch` / `uses_sorry` / `extra_axioms`（受控拒收，按消息改）。`timeout`、`import_unavailable`、`no_backend` 一类“没查成”不得写成 `failed`；“没查成”与“查了没通过”处置相反。

## 四、证据上限与等级

命题等级由五元位现算（见 [`TWO-AXES-GRADE-AND-KIND.md`](TWO-AXES-GRADE-AND-KIND.md)）。Lean 开关影响的是“第 4 位 `formal` 能不能落 `verified`”：关着时 L 不可用，`formal` 只能是 `pending`，没有 Lean 形式化证明。`theorem` 的另一条机器通道是 V 签下的穷举证书（`numeric` 位 `verified` 且被 `numericproof` 判为穷举证书），它与 Lean 同级，不依赖 Lean 开关；普通数值实验只把等级抬到 `strong_conjecture`，V 的逐行成立签只到 `pre_theorem`。

实验行的词表是 `EXPERIMENT_EVIDENCE_KINDS = (proof, cross_check, heuristic)`；`proof` 只给 `method="formal"` 且 `verified` 的实验，要求 `verifier_output` 非空且 `verifier_subject_key == claim_key`，结果 `refutes` 时禁止 `proof`。非 `verified` 的 formal 实验落 `heuristic`。`proof_review` 是命题等级 `pre_theorem` 对应的历史档位名，不是实验表的档位。

## 五、收工门 `load_bearing`

两种模式下 `load_bearing` 都会判，且都有 blocker；差别在于承重断言（正文里 `evidence_kind="proof"` 的断言）可以拿什么作背书。

- **Lean 关**：背书可以是“它引用的命题现行版有 V 的成立签”，也可以是 V 签下的穷举证书；找不出背书时是 blocker `load_bearing_without_backing`，处置是让 V 签下这条断言引用的命题，或把措辞如实降档成 `cross_check` / `heuristic`。
- **Lean 开**：按 T3 口径，每条承重断言都要有形式化或穷举证书背书（`method=formal` 且 `evidence_kind=proof`、`verifier_output` 非空），否则是 blocker `load_bearing_without_t3`。

八格中没有可判对象时，`load_bearing` 记 `na` 并给 `state="not_applicable"`；`na` 不进分母，不是通过。只把 Lean 关着却把验收表里 `proof_experiment_rows` 的最低要求写成 1，这一行无法满足——关着时 `method=formal` 的实验结构性为 0，要么打开 Lean，要么把该验收行改成 `na` 加理由。

## 六、H 的采信标准

H 采信一条命题的标准不随开关变：正文与台账逐字一致，且命题等级到 `theorem`（凭据来自机器核验或穷举证书加上 V 签）。Lean 开着但机器上没有检查器时，不能把“没查”读成“不成立”，也不能在报告里写“已形式化验证”；应当按环境缺口写 finding。H 的审校扫描用 `review.scan(kinds=["proofs", "ledger_match"], project=…)` 读取 proof 环境数、台账命题数与映射行等读数，不手工数 `\begin{proof}`。

## 七、已知边界与复算

两处台账可复核性的缺口仍然存在：`lean_version` 没有落进台账；`source_sha256` 只到工具层 meta，落行的只有 `code_hash`（且仅在有 `code_path` 时记 sha256 前 16 位）。因此“哪个 Lean 版本核的哪一版源码”目前读不出来；补这两格要动 `schema.py`，属于禁改区。

复算方式：关档与开档各跑一次 `python -B -c "…"` 调 `agent_prompts.system_prompt(role, registry=…)` 比对提示词里 `TOOLCHAIN_FACTS` 第一行；用完整装配数工具（`tools.build_registry(store=…, workspace_root=…)`，等价 `agentflow --root data tools`：Lean 关 126 件 / 17 模块，开 129 件 / 18 模块；无参 `build_registry()` 只有 Lean 关 113 / 开 116 件）；用 `leanscope.visible_roles(S.ROLES)` 看关档时 L 是否被隐藏。可执行差异由 `tests/test_lean_modes_matrix.py` 覆盖，`tests/test_lean_switch.py`、`tests/test_load_bearing_without_lean.py`、`tests/test_e_has_no_lean_side.py` 也各有断言。

## 八、一句话总结

无 Lean 时，一切照常，知识生产的上限是 V 逐行签下的 `pre_theorem` 与穷举证书撑起的 `theorem`，形式化路径不可用；有 Lean 时，L 这名角色存在并承担形式化义务，M 派 B、由 B 安排 L，收工门 `load_bearing` 按 T3 口径要形式化或穷举证书，但受环境约束（`no_backend`、`tool_crashed`、`import_unavailable`），开着却没有检查器时 H 必须按“没查”处置。
