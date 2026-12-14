# 诊断读数登记表（单一清单）

> **状态**：2026-12-02 `temp/audit-silent` 审计提议稿。业主裁定后，本表就是「哪些静默读数是给人查故障的」的唯一登记面。
> **判据**：`tests/test_diagnostic_readings_registry.py` **尚不存在**（本表是提议，未接线）。在它存在之前，本表不是机器门，只是人读的清单。
>
> 收录条件（三条同时满足）：
> 1. 生产代码没有按它做任何判断（不是门、不进 `can_close`）；
> 2. 网页/CLI 不渲染它（或只在一份排障输出里）；
> 3. 它对人查故障有信息量（不是「为了形状稳定」而留的空格）。
>
> **不在这里的**：`delivery_risk`、`dead_loop_stopped`、`unwrapped`、`signed_precheck` ——
> 它们要么该接进门/页面（见 `REPORT.md` §4），要么该删；登记成「诊断」等于把门该做的事降级成看的。

| 读数键 | 写点 | 给谁看 | 什么时候看 | 为什么不进闸门 |
|---|---|---|---|---|
| `readings.document_versions` | `closing.py::document_versions_reading` | M / 排障人 | 收工读数与 `agentflow closing` 落档后，怀疑「同一稿多版本」时 | 版本漂移是过程事实，不是交付真假；拦它会误伤正常改稿 |
| `readings.literature_intake` | `closing.py::_check_substance` | A / M | 文献入库路径可疑（直登 vs 候选）时 | 来源路径是审计信息；入库与否由 A 的动作与 `literature` 行判 |
| `readings.proof_revisions` | `closing.py::_check_substance` | B / M | 怀疑重复登记、版本错位时 | 重复登记已有 `statements` 唯一性闸；这一格只报历史 |
| `readings.proposition_form` | `closing.py:13072` | B / M | 怀疑命题表述不合法却被放过时 | B 的登记闸 `proposition_form_refused` 才是门；这一格是全台账的覆盖面快照 |
| `readings.sign_without_statement` | `closing.py:13065` | V / B / M | 签了但台账没有对应行时 | 与 `v_sign_obligations` 的 blocker 重叠；后者才是门 |
| `readings.statements_abandoned` | `closing.py:13053` | M | 收工前看「放弃了几条、按什么类」 | 放弃是合法动作；拦它会逼模型把没证的写成证了 |
| `readings.statement_grade` | `closing.py::_check_sign_then_fault` | B / V | 分级覆盖异常时 | 分级门在 `depsection`，这一格只是覆盖统计 |
| `readings.suspected_splits` | `closing.py:13180` | M | 怀疑一条定理被拆成多条时 | 拆分可能是合法写法；只报不拦（与 `D-54 ③` 同档） |
| `readings.verification_ledger` | `closing.py:13363` | V / M | 验证台账与 `statements` 对不上时 | 对账的硬判据在 `verify_all`；这一格是收工时的快照 |
| `readings.verdict_escalation` | `closing.py::_check_run_evidence` | M | M 说「干不了/没做完」却没上行时 | 上行缺口是提醒，不是交付真假；M 的判断仍归 M |
| `readings.acceptance_numbers` | `closing.py::acceptance_numbers_reading` | G / M | 交付前核对验收表上的数字与盘上是否一致 | 改写入口是 `refresh_acceptance_numbers`；门只报不改 |
| `reviewaccept.readings.statements_missing_fields` | `reviewaccept.py:267` | H / M | 内容级验收有缺口时 | 同一份清单已驱动 `review_acceptance` 的 fail；键只是明细 |
| `readings.dep_classes` | `depsection.py:2666` | B | 依赖里出现概念/定义、想确认分类时 | 分类门在 `depsection` 的 `DEP_CLASSES_NOT_PROPOSITION`；键只是回执 |
| `agent_run_end.monitor_turns` | `agent_loop.py:13769` | 排障人 | 守卫回合异常时 | 与 `steps` 不同轴；只用于人工复核 |
| `agent_run_end.notify_rejections` | `agent_loop.py:13793` | 排障人 | 收工通知被拒时 | 拒因已在 `notes`；这一格是计数 |
| `agent_run_end.wake_events` | `agent_loop.py:13772` | 排障人 | 唤醒链错乱时 | 唤醒真值在 `out/clock` 与事件流；这一格是副本 |
| `agent_run_end.silent_children_asked` | `agent_loop.py:13785` | 排障人 | 静默子代理被问过几次 | 处置已在 `silent_children` 清单；这一格是计数 |

## 维护

- 新增一条：必须同时写「给谁看 / 什么时候看 / 为什么不进闸门」三格，缺一格不入表。
- 某条被接进页面或门 ⇒ 从本表删除（它不再是「静默」）。
- 某条被删 ⇒ 从本表删除，并在 `temp/audit-silent/REPORT.md` 留下日期与影响面。
