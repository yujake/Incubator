# 诊断读数：收工与运行输出里「只报不拦」的那些格

收工读数里有两类格子。一类是八格（`contradictions` / `load_bearing` / `delivery` / `user_pending` / `substance` / `acceptance` / `artifact_ledger` / `literature_pending`），它们进 `status`、能拦门、决定退出码；另一类只落 `readings.*`，不改八格、不产生 blocker、不动退出码，是给 M 与排障人看的。这份清单登记的是后者：**生产代码没有按它做通过与否的判断，但它对人的分诊有信息量**。

本表是说明清单，不是机器门。读法的底线与全仓一致：`checked=false` 是「没查成」，不是「没问题」；计数为 0 要看旁边有没有 `checked` / `reason`，不能把「没读到」读成「没有」。一个读数一旦被接进页面告警、`gate` 或 blocker，它就不再属于这里，应从本表删除。

## 1. 收工读数（`closing` 的 `readings.*`）

| 读数键 | 它回答什么 | 写点 | 给谁看 / 何时看 | 为什么不进闸门 |
|---|---|---|---|---|
| `statements_abandoned` | 放弃了几条命题、各按什么类 | `closing.statements_abandoned_reading` | M / 收工前 | 放弃是合法动作；有签/被映射/被引用的不得放弃、必要性判定，这些由放弃动作自身的挡板与 `abandonnecessity` 管，不靠这一格的计数 |
| `statement_grade` | 声明成定理、现算只是猜想的那些行 | `closing.type_ahead_of_grade_rows` | B / V | 分级门在 `depsection`；这一格只是覆盖统计 |
| `acceptance_numbers` | 验收表上的数字与盘上现值差在哪 | `closing.acceptance_numbers_reading` | G / M | 只报不改；改写入口是 `refresh_acceptance_numbers`，门不写盘 |
| `document_versions` | 同一份论文是否多行并存、版本是否打架 | `closing.document_versions_reading` | M / 排障 | 版本漂移是过程事实，不是交付真假；拦它会误伤正常改稿 |
| `document_status` | 盘上写的稿件状态与由事实推的状态是否一致 | `closing.document_status_reading` | M / G | 状态是给人读的交付读数，由读数点名、不静默改写 |
| `sign_without_statement` | 签了但台账没有对应行的差集 | `closing._sign_without_statement_reading` | V / B / M | 与 `v_sign_obligations` 的 blocker 重叠；后者才是门，这一格列明细 |
| `proposition_form` | 命题表述被拒了几条、是什么码、合法样本长什么样 | `closing.proposition_form_reading` | B / M | 登记闸在写侧；这一格是全台账的覆盖面快照 |
| `proposition_judgment` | 同一性判定有没有真的发生（判定台账 vs 登记动作） | `closing.proposition_judgment_reading` | M | 没发生是 warning（接线/可见性读数），不是「判过不过」 |
| `proof_revisions` | 同一命题登记过几次、挂过几次证明、改过几版 | `closing.proof_revisions_reading` | B / M | 重复登记已有 `statements` 唯一性闸；这一格只报历史 |
| `literature_intake` | 哪些 `literature` 行没走候选链（直登） | `litstage.intake_provenance` | A / M | 来源路径是审计信息；入库与否由 A 的动作与 `literature` 行判 |
| `suspected_splits` | 疑似把一条定理拆成多条独立命题 | `closing.suspected_split_reading` | M | 拆分可能是合法写法；只报不拦 |
| `verification_ledger` | 验证台账文件与派生表是否一致 | `verifications.ledger_reading` | V / M | 对账硬判据在 `verify`；这一格在两面分家时给一条 warning |
| `verdict_escalation` | M 说「干不了 / 没做完」却没有上行 | `closing._check_run_evidence` | M | 上行缺口是提醒，不是交付真假；M 的判断仍归 M |
| `statements_missing_fields` | 缺必填字段的命题明细（含缺页码） | `reviewaccept` 的内容级验收 | H / M | 同一份清单已驱动 `review_acceptance` 的 fail；这一格只是明细 |
| `dep_classes` | 哪类非命题依赖（定义/概念）被放行 | `depsection` 的依赖判据 | B | 分类门在 `depsection` 自身；这一格是放行留痕，不是独立判据 |

## 2. 运行末读数（`agent_run_end` 的计数副本）

这些写在 `agent_run_end` 事件里，与事件流 / `out/clock/` 里的真值同源，供人快速定位；没有任何一格翻转退出码。

| 字段 | 它回答什么 | 何时看 |
|---|---|---|
| `monitor_turns` | 这一趟跑了几个监控回合 | 怀疑监控回合没有发生、或异常地多 |
| `wake_events` / `wake_ids` | 唤醒链发生过什么 | 怀疑子代理被叫醒却没接上、或反复被唤醒 |
| `notify_rejections` | 收工通知被打回了几次 | 收工总被拒、M 反复补救时；同组还有 `final_refused_beats` |
| `silent_children_asked` | 问过几次静默的子代理 | 子代理长时间不出声时 |

它们的真值在 `sessions/<sid>.jsonl`、`out/clock/` 与 `out/steps/`；读不到时按「没读到」处理，不按 0。

## 3. 哪些读数已经不是「诊断」

判断口径是「它能不能改变结论」，不是「它看起来像不像读数」。下面这些虽然也放在 `readings` 里，但已经接线，**不在本表**：

- `dependency_face`：依赖面零行或自相矛盾会拦（`fail` 出 blocker，`unknown` 把结论折成 `unknown`）；
- `review_verdict`：审稿轴「成立/有毛病」会进 blocker 判定；
- `review_acceptance`：内容级验收五条计入 `can_close`，`failed` 与 `unchecked` 分列；
- `v_sign_obligations`：未完成的 V 签义务是 blocker；
- `pending_fix`：有未修完的缺陷义务时该格记 `blocked_pending_fix`，按不能交（exit 1）；
- 八格本身以及 `retire`、`programs`、`gates` 的读法。

一个 `readings.*` 只有 `checked=true` 时才有「查过了」的资格；`checked=false` 一律按「没查成」讲，不许折成通过。

## 4. 分诊时怎么用这些读数

- **pending 多不是坏读数。** 未决的命题、开放的研究方向、没写完的证明、探索计划要保留并推进，或如实交接；能放弃/撤销的只有重复劳动。`statements_abandoned` 或 `suspected_splits` 之类的读数变大，不是「该清 pending」的信号。
- **只有重复劳动可放弃。** `no_longer_needed` 之外还有数学错误、困难、被证伪等档；`no_longer_needed` 必须过秘书的独立必要性判定（`abandonnecessity`），有有效 V 签或被 MAPPING/路径/正文/在册证明引用的不得放弃。不得用放弃清 pending，也不得拿放弃掩盖数学错误。
- **优化看「没有真 V 签」的稿。** 自动二阶段只给未签 / 占位签 / 缺良定义证明的概念空白稿；已有真 V 签的自产稿不自动、不拦收工。点名优化只看是否已优化，不看 V 签或提交者归属。`statements_unoptimized` / `statements_optimization_candidates` 这类读数用于排优先级，不是「欠债」清单。
- **先看 `checked`，再看数。** 「没查成」的读数不要拿来下判断；要复算就按写点模块的入口跑同一份数据，不要从网页缓存或历史日志里抄一个数当今天的事实。

## 5. 维护

- 新增一条须同时写清「给谁看 / 什么时候看 / 为什么不进闸门」；缺一格不入表。
- 某条被接进页面告警或门 ⇒ 从本表删除，并在对应模块的注释里写明它已接线。
- 某条被删 ⇒ 从本表删除并说明影响面。
- 本表没有自动化的一致性判据；工具的读数口径以 `closing`、`agent_loop`、`reviewaccept`、`depsection`、`litstage`、`verifications` 的当前源码为准。
