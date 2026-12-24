# 情形链总览：遇到什么情形，读哪一份

系统里有十一个角色、三十二条召唤边。这些是权限面，不是工作流程：真跑起来时，发生的事情是一件一件的——缺文献了去补、拿到一个猜想要把它做成定理、方向定了要写论文、被 V 打回要改稿、进程停了要续、旧工作区的资产要继承。按角色字母切链，会把同一件事拆到三四份文档里：一次补文献要经过 A、B、C、D，一次审稿要同时出现 G、H、V、B。

所以这里按**你现在遇到的情形**来组织：六份场景链，一份总览。每份场景链写清触发情形、实际步骤与分支、落点（表/文件）、门与失败读数、结束后的下一步，末尾给源码指针。读完总览按情形选一份即可，不必通读六份。

## 1. 我现在遇到什么情形

| 情形 | 读哪份 | 主要在动的人 | 先看的落点与门 |
|---|---|---|---|
| 缺文献、要补外部证据；用户给了本地材料；想从一篇在册文献往外走引文 | [`CHAIN-RETRIEVAL.md`](CHAIN-RETRIEVAL.md) | A 检索、B 抽取；D/C/M/F/H 发起 | `search_requests.outcome`、`lit_candidates`、`literature`；门 `literature_pending` |
| 有一个问题、猜想或要引入的定义，想把它做成可引用的定理（数值、穷举、证明、V 签、B 收录） | [`CHAIN-CONJECTURE-TO-THEOREM.md`](CHAIN-CONJECTURE-TO-THEOREM.md) | D 定方向、E 实验、F 证明、V 验证、B 收录、C 分析 | `research_questions`、`conjectures`、`experiments`、`statements.bits`、`verifications/` |
| 方向已落定，要写论文、送审、出 PDF、收工交差 | [`CHAIN-PAPER-AND-REVIEW.md`](CHAIN-PAPER-AND-REVIEW.md) | M 派 G；G 成文；H 审；D/C 补位 | `documents`、`review_findings`、`MAPPING.json`、`out/package/`、八格收工门 |
| 被 V 打回、H 有 finding、签之后又出 fault、写前缺定义、要放弃或撤销一条命题 | [`CHAIN-FAULT-REPAIR.md`](CHAIN-FAULT-REPAIR.md) | V→F/B；H→G；G→D→F/B；B 放弃 | `review_findings`、`obligations` 的 `fix-defect@` / `v-resubmit` / `h-resubmit`、`verifications/`、`statements.status` |
| 二阶段优化、成文阶段的点名优化、概念的良定义证明补证 | [`CHAIN-OPTIMIZE.md`](CHAIN-OPTIMIZE.md) | B 洗稿、V 重签、G 经 D 点名、E/F 补概念稿 | `stage_two.unwashed`、`bits.evidence.optimized_by_proof`、`b_optimization_pending` |
| 要停、停了要续、启动自愈、把旧工作区资产继承过来、实例收工后稿没人接 | [`CHAIN-STOP-RESUME-INHERIT.md`](CHAIN-STOP-RESUME-INHERIT.md) | M/conductor、`selfheal`、`inherit`、`manuscripthandover` | `data/selfheal-ledger.jsonl`、`data/inherit-ledger.json`、`runs/manuscript-claims.json`、板项 `block` 状态 |

如果只是想查“谁能派谁、谁写哪张表、每个角色有几件工具”，看 [`ROLE-SPECS.md`](ROLE-SPECS.md) 与 `ROLE-<角色>.md`；本页只回答“现在该走哪条情形”。

## 2. 角色与召唤边（权限面速查）

角色共 11 个：A 检索、B 整理与命题台账、C 只读图分析、D 研究主导、E 数值/穷举实验、F 多轮证明攻坚、G 成文、H 审校、V 证明验证与签发、L Lean 形式化、M 主控。`schema.ROLES` 是前十个专家（A–H、V、L），`schema.CONDUCTOR_ROLE` 是 `"M"`。

三十二条出边是“谁可以召谁”：`M→A B C D E G H`；`A→B`；`B→C D H L V`；`D→A B C E F`；`E→B D V`；`F→A C D E V`；`G→C D H`；`H→A E`；`L→C`；C 与 V 没有出边。几条最容易走错的边界：

- M 不直连 F、V、L。要 F 攻坚就派 D，由 D 召 F；要 V 就由 B/E/F 自己送审；L 只从 B 进。
- F 没有 `F→B`：F 的稿交 D 携带给 B；F 自己派 V。
- G 没有到 A/B/E/F 的边：缺文献、缺定义、缺实验都召 D；H 不召唤 G，H 只落 findings，由 G 改稿后再送审。
- C 与 V 都没有出边。C 的报告随返回值交回（唯一写 `search_requests` 的例外是调用方显式打开 `gaps(submit_requests=true)`）；V 判完写自己的验证台账与签发信封，不落签、不改稿。
- `M` 不可被召唤（`NON_SUMMONABLE={"M"}`）。

权限与写集不是一回事。`capabilities.WRITE_SETS` 是并发分波的依据；真正的表级写入还受 `store.direct_write_refusal` 与秘书角色判据约束——`statements` 与 `dependencies` 只有 B 能经 `secretary.record_statement` 写（`STATEMENT_WRITER_ROLES == ("B",)`），别的角色写会得到 `not_statement_writer`。M 没有表写集（`WRITE_SETS["M"]` 为空）。

M 用 `conductor.summon` / `conductor.summon_many` 两个工具派活（只在 M 的工具面）；非 M 角色在循环里用 `summon` / `summon_many` 形状，框架以 `by=<本角色>` 调 `Conductor.summon`，同样过 `Conductor._summon_preflight`。批量派活按每个 target 拆成独立行、按写集分波；同角色只有不同 `instance` 才能并发；`summon_many` 工具的 `targets` schema 上限是 8 个。M 的 p411 教法：pending 多不是坏读数，不得为减 pending 终止真研究，能放弃的只有重复劳动，算力充足时按写集分波多开子实例。

D 派活时点自己登记的猜想号必须带“猜想语境”（`conj:`、`猜想 N`、`conjecture N`、`conj_id=` 等），裸六位号不算——`dispatchpolicy.CONJECTURE_PREFIX_RE` 与 `dispatchpolicy.dispatch_text_problems` 判这件事，`summon_many` 的每个 target 单独受检（`dispatchpolicy._dispatch_rows`）。

## 3. 贯穿六种情形的几条纪律

**三态不折平。** 判不出来是 `unknown` / `checked=False`，不是 `pass`，也不是“没有”。收工门八格每格有五态：`pass`、`fail`、`unknown`、`na`、`blocked_pending_fix`；`na` 不进分母、也不是 pass（有 `na` 时 `machine_pass=false`，但 `can_close` 仍可为真）。八格全 `na` 记 `unknown`。

**等级由凭据现算。** `evidencebits.derive_grade` 从五元证据位派生等级；任何角色都不自报等级。`pre_theorem` 只认盖住现行正文的 `signed` 签；`theorem` 还要 Lean 机核或穷举证书。

**签只由 V 侧作出，门槛由收方秘书现数。** V 给出两态判词（`成立`/`有毛病`）；在册命题的签由收方秘书 `SignMixin.decide_sign_issuance` 按同一份正文累计 clean 断言到门槛后签发（F/B 的 `v_vocab.SIGN_STREAK_NEED` 默认 3，可由设置改为 1/2/3；E 穷举 `EXHAUSTION_SIGN_STREAK_NEED` 为 1）；未在册档由 V 侧写 `out/vsigns/<正文sha>.json`。V 的 `verify_proof` 不接收也不写 `proof_no`——证明号只在 `statements` 台账上，读侧按稿路径与正文 sha 反查。

**写归属固定。** 来源角色写自己的表与稿；D 给 B 只递指针（`proof_manuscript` / 命题号 / 实验号 / 出处），传正文会被拒 `d_gives_manuscript_pointers_only`。B 是 `statements`/`dependencies` 的唯一写者；G 写 `documents` 与论文包；H 只改 `documents` 的状态与审核轴、写 `review_findings`。

**修与弃各有凭据。** V 判 `math` 类 fault 开 `fix-defect@…` 义务（`obligations.ensure_fix_defect`）；M 不能直召 F，由 `obligations._wake_fixer_via_dispatcher` 交给活的 D 或召 D（`FIX_ROLE_BY_KIND`：math→F、contract/style→B）。放弃命题的 `no_longer_needed` 是 `statementabandon.ABANDON_KINDS` 五档之一，命题类必须过 `abandonnecessity.py` 的独立必要性判定；有成立签的不能放弃（`abandon_signed_proof_present`），仍被 MAPPING / 正文 / 在册证明引用的不能放弃（`abandon_while_mapped`）。

**收工门是唯一结论。** M 在 `final` 前必须在本趟调 `conductor.closing`。八格是 `contradictions`、`load_bearing`、`delivery`、`user_pending`、`substance`、`acceptance`、`artifact_ledger`、`literature_pending`（`closing.DEFAULT_CHECKS`）。`closing.closing_verdict` 把八格、`m_says_done`、名册是否销干净、程序是否停干净与 blocker 合成 `verdict`、`can_close`、`machine_pass` 与退出码 0/1/2；`paper` 已是退役格（`closing.RETIRED_CHECKS`），不是八格之一。

## 4. 落点与常用读法

台账在 `data/`：`search_requests`、`literature`、`lit_candidates`、`relations`、`research_questions`、`conjectures`、`analysis_reports`、`experiments`、`attack_plans`、`documents`、`dependencies`、`statements`、`review_findings`、`tasks`、`usage_ledger`、`reprocess_requests` 共 16 张在用表，另有 `data/events.jsonl`；`eval_results` 已退役，只在旧工作区可读。稿与账在 `manuscripts/<角色>/`、`verifications/`、`out/vsigns/`、`out/exp-logs/`、`out/package/`、`out/report/`，运行记录在 `runs/`。

查状态常用：`agentflow --root <工作区> inspect status-report`、`agentflow --root <工作区> tools --role <角色>`、`agentflow --root <工作区> run closing`。各场景链的“源码”一节给到具体文件与符号，可逐条回到当前代码核对。

## 5. 源码与复算

- `capabilities.py::ALLOWED_EDGES`、`capabilities.py::WRITE_SETS`、`capabilities.py::NON_SUMMONABLE`
- `specs/__init__.py::builtin_specs`、`specs/__init__.py::action_table`
- `schema.py::ROLES`、`schema.py::CONDUCTOR_ROLE`、`schema.py::TABLES`、`schema.py::RETIRED_TABLES`
- `closing.py::DEFAULT_CHECKS`、`closing.py::closing_verdict`、`closing.py::RETIRED_CHECKS`
- `dispatchpolicy.py::dispatch_text_problems`、`dispatchpolicy.py::_dispatch_rows`、`dispatchpolicy.py::CONJECTURE_PREFIX_RE`
- `agent_prompts.py::PROMPT_VERSION`
- `evidencebits.py::derive_grade`、`v_vocab.py::SIGN_STREAK_NEED`、`v_vocab.py::EXHAUSTION_SIGN_STREAK_NEED`
- `obligations.py::ensure_fix_defect`、`obligations.py::_wake_fixer_via_dispatcher`、`obligations.py::FIX_ROLE_BY_KIND`
- `statementabandon.py::ABANDON_KINDS`、`abandonnecessity.py::NECESSITY_SYSTEM`

```powershell
cd D:\Incubator\agentflow
$env:PYTHONPATH='src'; $env:PYTHONUTF8='1'
python -c "from agentflow import capabilities as C;print(sum(len(v) for v in C.ALLOWED_EDGES.values()),{r:sorted(C.ALLOWED_EDGES[r]) for r in sorted(C.ALLOWED_EDGES)})"
python -c "import agentflow.closing as CL;print(CL.DEFAULT_CHECKS)"
```
