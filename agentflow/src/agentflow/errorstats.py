# -*- coding: utf-8 -*-
"""按角色统计「错误动作计数」的只读测试工具。

## 这个量回答什么

业主口径（逐字）：「做一个统计量作为测试工具：对每种角色，统计"错误动作计数"
（注意是按照每种角色来记），包括所有被各种判据拦下或被秘书拦下的行为，细分多类计数。」

它只读盘上已有的记录（事件流 / 会话记录），一份都不写：不建表、不改行、不追加事件、
不落报告文件。人看 `python -m agentflow stats errors --root <工作区>`，
程序看 `error_action_stats(target).as_dict()`。

## 三个口径（不写下来，这个数就没有可比性）

1. 谁是"错的那一方"（角色归属）。事件流里一条 `tasks` 行的 `role` 是"被召唤的角色"、
   `called_by` 是"发起这次召唤的角色"。越权/禁边是发起方把这条边派错了，算发起方的错；
   而"这条边被拒"这件事记在被召唤的那一行上。例（`role=B`、`called_by=G`）：
   拒信逐字是 "G → B 不在策略允许的边里"。所以归属按码分流：
   - `CALLER_ATTRIBUTED_CODES`（召唤期结构判据，产出见 `policy.check`）⇒ 记 `called_by`；
   - 其余（写入期判据 / 判据层 / 角色自己的回执）⇒ 记 `role`；
   - 会话记录 `agent_step` / `llm_call` ⇒ 记记录里的 `role`；
   - 代唤请示（`agent_message` 的 `请代唤`）⇒ 记记录里的 `from`。
   为什么必须显式写：若一律把 `role` 当 actor，"G 派 B 被拒"这件事就记到 B 头上 ——
   而"一方的错不算到另一方头上"正是判据 `tests/test_error_action_stats.py` 钉的第一条。

2. 一条记录只算一次（主码规则）。同一条记录里常常命中好几个码（工具结果既有
   `参数错误：` 又有 `缺少必填参数`；一条被拒的召唤行 detail 里可能同时出现
   `forbidden_edge` 与写入期判据的原话）。取值规则只有一条：类目表里靠前的类目优先，
   同类目里字数长的码优先（同长按 `CODE_TABLE` 的顺序）。于是判据是确定的：
   一条记录只给它的角色增加 1，且只加在一个类目上。
   为什么不是纯按字数：`refusal_reason=invalid_params`（粗：这次调用不成立）与 detail 里的
   `行校验失败`（细：写库那一刻被 schema 拦住）会同时命中，纯按字数会永远让粗码赢，
   写入期判据那一类就收不到数。为什么同类目里要看字数：`judge_not_wired` 含 `not_wired`，
   取长的那个才记得准（两者本来同类目，只影响 `sources.hits` 里记下的码名）。

3. 三态。`checked=True` 才谈得上"几个"；读不到就是 `unknown`，不折成 0：
   - 工作区不存在 / `data/events.jsonl` 不存在或读不明白 ⇒ `checked=False`；
   - `sessions/` 存在但一个文件都读不明白 ⇒ `checked=False`；
   - `sessions/` 根本不存在 ⇒ 这是"这个工作区没有会话记录"的正常形态，按 0 读
     （`checked=True`，与 `statusreport._rows` 把"读不到"和"是 0 行"分开同一个理由）。
   "空工作区 ⇒ 全 0 且 checked=True"是正控：0 不是 unknown。

## 数据源（三处，都是盘上已有的记录）

- `data/events.jsonl`：`tasks` 表的事件，取每个 `task_id` 的最后一行（后写覆盖先写，
  与 `Store.rebuild` 的重放口径一致）。拒绝落在 `outcome=refused` + `refusal_reason` 上。
- `sessions/*.jsonl`：
  - `llm_call` 的 `problem`（判据层的 `judge_bad_json` / `judge_bad_args` /
    `judge_no_reply:*` / `judge_failed:*`）；
  - `agent_step` 的 `result.error` 与 `result.warn`（工具层与收工门的拒信原话）；
    多调用那一族不从这里数（理由见下面"拆分是能力"那一段）；
  - `agent_step_call` 的逐条记录（`stepdispatch` 拆分出来的每一条调用一条）：执行了的
    进过程读数 `multi_call_executed_calls`，没执行的按它自己的结局原话进三个真失败类目；
  - `agent_message` 的 `subject`（`请代唤` = 越权被拒之后的转投）。
  刻意不读 `payload`：那是模型自己写的原话，"提到一个码"不等于"撞上那个码"。
  也刻意不读 `runs/*.json`：它与 `agent_step` 是同一批步的两份落盘，两份都读会把同一步
  算两次（`runs/B-*.json` 与 `sessions/*.jsonl` 的 `agent_step` 逐条对应）。

## 拆分是能力，不是错（D-65：multi_call 不是错误）

一步给多条调用是正常能力：`stepdispatch` 把它整包接住、按原顺序拆成条目、逐条执行与记账。
所以"这一步被拆开逐条执行了"这件事不是错误动作，它是"系统在按设计工作"的证据 ——
把它算进错误总数，等于把正常行为记成错误。

因此类目分成两张表，`by_role` / `role_total` / `total` 只数错误那一张：

- `ERROR_CATEGORIES`（错误，计入 `total`）：多调用这一族只留三档真失败——
  `multi_call_discarded`（拆的时候这一条解码不出来 ⇒ 丢了，少做一条）/
  `multi_call_unexecuted`（拆出来了、这一趟没执行成）/ `multi_call_out_of_limit`
  （超上限：这一趟还剩的步数/花销不够，那几条没执行）。三档全 0 才是绿。
- `PROCESS_CATEGORIES`（过程读数，单独一栏、不计错）：`steps_split`（被拆分的步数）与
  `multi_call_executed_calls`（拆出来并真的执行了的调用条数），外加
  `direct_write_routed`（直写请求被系统转交正路并办成的条数）。

## 路由成功也是过程读数，不是错误

直写兜底那一档（`routed_to_backstop`）若把三件不同的事混在一个类目里：路由办成了 /
兜底方拒了 / 兜底方不可达。前一件是"系统按设计接管"，后两件才是"这一笔没落成" ——
混在一起的后果是"系统替模型办成了"照样进错误总数（与 multi_call 当初的形态一模一样）。
所以按同一手法拆开：办成的进过程读数 `direct_write_routed`，拒的 / 不可达的留在错误表
（类目名仍是 `routed_to_backstop`，含义收窄成"兜底方没接住"）。
判据 `tests/test_routed_success_is_a_process_reading.py` 钉住"成功的一条只进过程读数、
被拒的才进 total"，并带一条反真空（把路由表清空 ⇒ 同一笔读成 `direct_write`）。

## 内容质量读数也不是错误动作（2026-12-08 业主裁定）

`proof_defect_found`（V 判「有毛病」或 `unresolved_errors > 0`）原先在错误表里。它记的是
"这一份证明被挑出真缺陷"——那是内容质量读数，不是"命题作者做错了什么动作"；记进
`role_total` 就会把"内容质量"读成"乱操作"（真机里它曾给 B 记 6 条、F 记 2 条，
读起来像"这两个角色乱操作"）。所以它搬进过程读数那一栏：
复用同一张 `PROCESS_CATEGORIES` / 同一个 `process` 桶，不另造第二套读数 ——
仍按命题作者归角色、仍读得到（`process` / `process_by_role` / `by_class` 的 `bucket="process"`）、
仍有三态；但不进 `by_role` / `role_total` / `total`。
判据 `tests/test_proof_defects_are_quality_not_error_actions.py` 钉住"换栏不丢读数"，
并带反真空（把它的归宿改回 error ⇒ 必红）。

## 受控拒绝是模型试错，不是产品缺陷（2026-12-11 业主口径）

判定标准（错误面只按这一句分档）：

> 一次受控拒绝发生在角色侧、且撞的是设计内的那道闸（越权边 / 撞名 / 参数门 /
> 受控理由码 / 被拒之后的合法转投）⇒ 属于模型试错，不是产品缺陷 ⇒ 仍读得到
> （`kind="trial"`），但错误面默认折叠；过程读数（`kind="process"`）是过程事实，
> 同样默认折叠；其余"需要人看 / 需要修"的（编工具名、绕写口、系统没判、判据自己失败、
> 低报缺陷、板项没人收口……）才是真错误，默认展示。

所以 `by_class()` 的每一行多一格 `kind`：它就是这条口径的机器可读落点 ——
`kind` 默认等于 `bucket`（`error` / `system` / `state` / `process`），
只有落进 `TRIAL_CATEGORIES` 的角色侧类目写成 `trial`。页面据 `kind` 分默认视图与折叠区，
不按类目名写死（类目表会变，写死的名单改名那一天会静默把试错重新混回错误面）。

为什么这只是一格"呈现分档"而不是改计数：`total` / `role_total` / `by_role` 仍是
`ERROR_CATEGORIES` 的全集 —— 试错也是真的发生过、真的被拒了，"错误动作计数"这个历史量
不能追溯性变小（那会让老报告里的数字改义）。变的只是"错误面默认先给人看哪一批"。

两处读数各有唯一来源，都不读"步的那段文字"：`steps_split` 取 `result` 里的结构字段
`multi_call`（取 `call_index == 0` 的那一条 ⇒ 一步正好一次），逐条结局取 `agent_step_call`
记录。为什么不扫 `warn` 里那句"这一步给了 N 条调用，已按顺序逐条"：
1. 那句话只挂在回合最后一条上，而最后一条解码不出时 `agent_loop._record_undecodable_item`
   根本不挂汇总 ⇒ 按文案数会漏掉那些步；
2. 那句话与"最后一条被拒"的错误原话同处一段文字，主码规则会让错误赢 ⇒ "被拆分的步数"少记；
3. 汇总本身是拿每一条的 `line` 拼出来的（`stepdispatch.StepDispatch.summary`），
   于是"因预算未执行"这类逐条结局原话又出现在步的 `warn` 里 —— 按文案再数一遍就是同一件事数两次。

判据 `tests/test_multi_call_is_a_capability_not_an_error.py` 把上面每一条都钉住
（含"改前红"与"把拆分打桩成没拆分 ⇒ 必红"的反真空）。

## 覆盖面：新类只从字段取

盘上"出错 / 被拒 / 被挡"的结构化信号远多于按文案类目数到的量。漏的原因不是数错，
是入口只有一条：每个类目都靠"文案里出现某个码"命中，于是三种漏法同时成立：

1. 真相在字段里，文案里没有码：`ok=False`、`item_state="seen"`、`target.judge`、
   `outcome="cut_off_by_parent"` —— 这些字段一个都不带码名；
2. 有些源整个没被读：`verifications/`、`out/roster/`、`out/secretary/` 三个目录；
3. 有些码恒为 0：`tasks.outcome="refused"` 可以是 0 行 —— 真正的拒绝全
   发生在工具层（`ok=false`）与名册层（写口拒绝）。于是 `STATUS-*.json` 的
   `action_refusals.total` 也恒为 0：监控在盯一个恒为 0 的字段。

### 一、新 15 类全部是结构化类目，不进 `_MATCH_ORDER`

这是唯一一条硬口径，理由是文案判据的假阳性：

- `judge_bad_json` 这个字符串大多出现在 `result.data`（`table.describe` 打印的码表清单）、
  `reasoning`、`payload` 里，真正的坏 JSON 极少。按文案数会十倍级虚高。
- `timeout` / `重试` / `回滚` / `cancelled` 多数是提示词原文，真的超时 / 重试 / 回滚极少。
- `warn` 里的多调用汇总逐条复述"第 2 条 fs.read 被拒：. 是目录" —— 按文案数会把同一件事
  数两遍（与 D-65 那条纪律正面冲突）。

所以新 15 类只从字段取，`_MATCH_ORDER` 里一个都没有；`CODE_TABLE` 里仍逐条登记它们的
码与出处（`test_every_category_has_a_code_that_really_exists_in_the_source` 靠它，人读
出处也靠它）。结构判据在读侧独立成函数（`_tool_refusal_family` 等），每个都写明读哪一格。

### 二、三个桶，不许相加

| 桶 | 装什么 | 进不进"错误动作"总数 |
|---|---|---|
| `by_role` / `role_total` / `total` | 角色侧：这一方自己的动作做错了 / 被拦了 | 进（唯一的总数） |
| `system` / `system_total` | 系统侧：判据自己没判成、外部面掉了、收工门拦下 | 不进（单位不同：一边是"谁做错了"，一边是"系统哪里坏了"） |
| `state_readings` | 状态读数：板项没被 ack（快照，会回落） | 不进（它是"现在积着什么"，不是"发生过几次"） |
| `process` | 过程读数（拆步 / 转交办成 / 被叫停 / 自愈补登记 / 内容质量：证明被挑出缺陷） | 不进（已有的纪律） |

页面顶部那三个数（角色侧 X / 系统侧 Y / 状态读数 Z）刻意不相加：把"谁做错了"与"系统
哪里坏了"加起来得不到任何一个有名字的量。

### 三、六档归属

归属原本只有两档（`CALLER_ATTRIBUTED_CODES` 记 `called_by`，其余记 `role`）。新类里有四种
"错的那一方不是记录里那个人"的形态，所以扩成六档，逐档写明理由：

| 档 | 什么时候 | 记谁 |
|---|---|---|
| `actor` | 这条记录就是它自己的动作回执（默认） | 记录里的 `role` |
| `caller` | 结构判据说"这次派活派错了"：召唤期六条 + 送审时命题没登记 + 父退场切断 | `called_by`（或送审方） |
| `author` | 证明本身有毛病 ⇒ 记写出这条证明的那一方 | `statements.proof_authors` → 退回 `created_by` |
| `recipient` | 板项没被 ack ⇒ 记该 ack 的那一方 | 板项行的 `role`（收件人） |
| `roster` | 名册写口拒了一个名字 | 要这个名字的那一方（`owner` 的 `role`） |
| `system` | 判据没判成 / 外部面掉了 / 收工门拦下 | `（系统）`，进 `system` 桶 |

`author` 那一档是最要紧的一条：V 判「有毛病」而命题的 `proof_authors` 是 `["F"]` 时，
记到 V 头上就等于"复核的人替写证明的人背锅"，那正是判据
`test_error_action_stats.py` 钉的第一条（"一方的错不算到另一方头上"）的反面。

### 四、去重：三对必须点名（否则一扩面就翻倍）

主码规则管的是"同一段文字里多个码"；新类会撞的是"同一件事落在两条记录上"。下面三对
是逐条核过会撞的，已在读侧显式登记：

| 对 | 为什么撞 | 怎么去重 |
|---|---|---|
| `agent_step` ↔ `agent_step_call` | 一步给多条调用时，步与逐条记录都在盘上；`warn` 的汇总还逐条复述结局 | 步只数 `result.ok is False` 那一档；逐条记录只数 `not_executed`，两者不重叠 |
| `verifications/<号>.jsonl` ↔ V 的 `agent_step` | V 的回执把同一句判词又说了一遍 | 只从 `verifications/` 数，V 的步只在没有台账行时兜底（`verdict_missing`） |
| `out/roster/refusals/*.jsonl` ↔ 秘书的证据流水 | 写口拒一次，两处各落一条 | 只从 `refusals/` 数，秘书行只提供"谁要的这个名字" |

### 五、明确不算错误动作（不写死这一条，一扩面就一定报警疲劳）

四条主排除（记进去就会把真信号淹掉）：

| # | 事件 | 为什么不算 | 归到哪 |
|---|---|---|---|
| ① | `item_close="acked"`（正常 ack） | 占板项的绝大多数 | 不记 |
| ② | `retire`（正常销号） | 收口的正常形态 | 不记 |
| ③ | `cancelled` 当且仅当停机流水里有解释（用户 `/stop` 的 `runs/stop-history.jsonl`，或父叫停的 `runs/interrupts/interrupt-history.jsonl`） | 人叫停 / 父收口都不是错误 | 单列读数 `task_stopped` |
| ④ | `roster_repair` 成功补登记 | 自愈成功 ⇒ 与 `direct_write_routed` 同一手法：办成了不算错 | 单列读数 `roster_repaired` |

四条同族排除（同一理由，只是量小）：

| 事件 | 为什么不算 | 归到哪 |
|---|---|---|
| `outcome ∈ {ok, no_result, not_applicable}` | 做了 / 查了没有 / 不适用 | 不记 |
| `vsigns.index_drift` 的 `not_applicable` | `out/vsigns/` 不在 = 这个工作区还没签（合法初态） | 不记 |
| 秘书 `decision ∈ {可派, 合格, 已优化, 建议不派, 建议重排, 已执笔, 已洗稿, 已提醒}` | 正常工作 | 不记 |
| `multi_call` 拆步 / `direct_write_routed` | 已有裁定（D-65） | 已在 `process` |

`cancelled` 那一条是本表最容易改坏的一格：它现在是"先看停机流水、再决定算不算"。谁把
这一步改成"看到 cancelled 就记一条错误"，用户自己按的停止键就会变成假错误。

### 六、本模块读十个源

| 源 | 路径 | 三态口径 |
|---|---|---|
| `events` | `data/events.jsonl` | 不存在 ⇒ `checked=False` |
| `sessions` | `sessions/*.jsonl` | 目录不存在 ⇒ 正常形态（0 条，`checked=True`） |
| `verifications` | `verifications/*.jsonl` | 同上（没有签名就是 0 条） |
| `roster` | `out/roster/*.jsonl` + `refusals/` | 同上 |
| `secretary` | `out/secretary/*.jsonl`（含 `refusals.jsonl` / `proposition_form.jsonl`） | 同上 |
| `statements` | `data/statements.json`（只取 `proof_authors`） | 读不出来 ⇒ `author` 那一档记 `（未记作者）`，不猜 |
| `stop_history` | `runs/stop-history.jsonl` + `runs/interrupts/interrupt-history.jsonl` | 两个都不在 ⇒ 0 条；在却读不出来 ⇒ `checked=False` |
| `run_log` | `$AGENTFLOW_RUN_LOG` 指的路径，没给 ⇒ 工作区根的 `run.log` | 不在 ⇒ 0 条、`checked=True`（正常形态）；在却读不出来 ⇒ `checked=False` |
| `write_readings` | `out/sysguard/write-readings.jsonl` | 文件不存在 ⇒ 0 条 |
| `closing` | 现算 `closing.check_closing` | 没有 `out/` ⇒ `not_applicable`（收工门没有对象）；算不出来 ⇒ `unknown` |

2026-12-09 补的三个源（真机读数缺口）：

- `out/secretary/refusals.jsonl`：送审 / 收稿前置闸按 `kind` 拒了这一笔 —— 归
  `controlled_refusal`。与会话里同一次步配对去重；真机有 9 行是同一次步的两处落盘。
  两处的码不是同一个：会话侧是兜底路由结局码（`routed_to_backstop.<兜底方>_refused`），
  秘书台账是兜底方自己的受控码（例如 `empty_statement`）。所以配对主键是
  `(task_id, ts±10 秒, 目标对象)`，码只作辅助 —— 同码照旧直接配，异码只允许
  「一侧外层路由拒、另一侧内层受控拒」这一对（见 `_same_refusal_event`）。
- `out/secretary/proposition_form.jsonl`：命题形态闸拒收（`refused` 非空）—— 同样归
  `controlled_refusal`，记在提交那一方头上。
- `run.log`：`[store 错误]`（`cli.main` 的唯一生产者）归系统侧 `store_error`。
  工作区里没有 `run.log` 是正常形态（启动日志常落在工作区外）—— 那时这一格是 0，
  `sources.run_log.path` 会说清它找的是哪一份。启动日志落在工作区外时，用
  `AGENTFLOW_RUN_LOG` 指出它在哪（`sources.run_log.path_source` 记 `env`）。

`run.log` 是唯一"不在工作区数据面里"的源：缺省只认工作区根的 `run.log`，不向上级目录找
（读工作区之外的文件会让"这个读数到底读了什么"不可复算）。要读工作区外那一份，
必须显式给 `AGENTFLOW_RUN_LOG` —— 于是"读了什么"仍可复算：`sources.run_log` 里逐字
记着 `path_source`（`env` / `workspace`）与解析后的绝对路径。

`closing` 是唯一"现算"的源，也是唯一可能慢的：它的读数与 Acceptance 页同一处
（`closing.check_closing`），不在本模块重算一份口径。

## 码 → 类目这张表从哪来

`CODE_TABLE` 每行是（码, 类目, 出处）。出处写符号名而不写行号（行号在并行开发下会漂）。
判据 `tests/test_error_action_stats.py` 会扫源码断言表里每个码真的出现
在 `src/agentflow/` 的某个文件里（扫的时候排除本文件，否则这张表会自己证明自己）。
类目本身逐类写过一行含义（`ERROR_CATEGORIES`）。
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Mapping

from . import schema as S
from . import sessions as SS
from .canonical import json_default

#: 没有记下角色时用的名字。空串不许静默并进某个角色（那会把一个未知算到已知头上）。
UNKNOWN_ROLE = "（未记角色）"

#: 类目表（顺序即优先级：主码同长时按它取）。每类一行含义，逐类来自仓库里真实存在的拒绝形态。
#:
#: 这一张表就是"错误动作"的全部类目：只有这张表里的类目会进 `by_role` / `role_total` /
#: `total`。多调用那一族（拆分）不在这里 —— 拆分是正常能力，它的读数在
#: `PROCESS_CATEGORIES` 里；它真正的三档失败才是下面那三行（口径见模块 docstring
#: "拆分是能力，不是错"）。
ERROR_CATEGORIES: tuple[tuple[str, str], ...] = (
    ("forbidden_edge",
     "越权/禁边：这条召唤边不在 ALLOWED_EDGES 里（含 Lean 关着时的隐藏角色、不可召唤的主控）"),
    ("not_in_roster",
     "名册外的对象：按角色名发给一个不在自己名册里的人（只有父与子能通话）"),
    ("unknown_tool",
     "名字不存在：工具面没有这件工具 / 该角色没有这个动作 / 角色名不存在"),
    ("routed_to_backstop",
     "直写兜底没接住：通用写口把请求转交正路，而兜底方拒了（*_refused）或不可达"
     "（*_unavailable）—— 都没落成。转交并办成的那些不在这里，它们是过程读数 "
     "`direct_write_routed`（2026-10-26 拆开：办成 ≠ 出错）"),
    ("direct_write",
     "写库野路：绕开正路直写 statements / dependencies / lit_candidates（通用写口被拒）"),
    ("readonly_role_write",
     "只读角色拿写工具：调用期角色判据拒绝这次调用（权限面，不是参数问题）"),
    ("not_wired",
     "没接线：该角色的该动作尚未接线（框架欠的东西，不是模型做错的事）"),
    ("capacity_refused",
     "配额/时限拒绝：深度、扇出、并发、预算、墙钟截止、同链重复（policy 的六条容量判据）"),
    ("schema_invalid",
     "写入期 schema 校验失败：行不满足表契约（行校验失败，写库那一刻被拒）"),
    ("param_invalid",
     "参数不合法：必填缺失 / 类型或枚举不对（工具层参数门；必填缺失是其中最常见的一档）"),
    ("duplicate_conflict",
     "重复/幂等冲突：同一件东西已经在库或已登记过（duplicate_* 一族）"),
    ("controlled_refusal",
     "受控拒绝：秘书与各动作以受控理由码拒收（refused 那一档，理由可枚举、可统计）"),
    ("judge_bad_json",
     "判据层：模型回的不是合法 JSON（坏形状，不是坏参数）"),
    ("judge_bad_args",
     "判据层：模型给的参数写坏了（与坏 JSON 分开计，纠正话术不同）"),
    ("judge_no_reply",
     "判据层：没拿到可用的回复（超时 / 输出预算被思考吃光 / judge_no_reply:<kind>）"),
    ("judge_failed",
     "判据层：判据本身失败（judge_failed:<kind>，如网络断；不是模型的错，但要看得见）"),
    ("multi_call_discarded",
     "拆分丢弃：一步给的多条调用里、这一条在拆的时候就解码不出来 ⇒ 它被丢掉，"
     "真的少做了一条（这是失败；步被拆开不是失败）"),
    ("multi_call_unexecuted",
     "拆分未执行：拆出来的这一条这一趟没执行成（本回合已收工）⇒ 真的少做了一条"
     "（这是失败；步被拆开不是失败）"),
    ("multi_call_out_of_limit",
     "拆分超上限：拆出来的条目超过了这一趟还剩的步数/花销上限（stepdispatch 的 budget "
     "那一档）⇒ 那几条没执行（这是失败；步被拆开不是失败）"),
    ("unreadable",
     "读不明白：台账/回执/上下文图读不出来或解析失败（不许读成 0 的那一档）"),
    ("closing_blocked",
     "收工门拦下：mapping_not_written / run_evidence_unbacked / quote_verified_without_span"),
    ("paper_mapping_gap",
     "论文对应表的逐行缺口（mapping_* 一族：孤立行、引文定位缺、文件缺、程序缺…）"),
    ("relay_after_refusal",
     "流程层：被禁边拒掉之后发起的代唤请示（转投，不是重试同一条边）"),
    # ---- 以下 11 类是结构化类目扩面追加的。
    #
    # 一律追加在末尾，一条都不许插到上面去：`_MATCH_ORDER` 的优先级是"类目表靠前优先"，
    # 插在中间会让老例子的主码换类目 —— 而 `test_error_action_stats.py` 把六个老例子
    # 逐条钉住了。判据 `test_the_primary_code_rule_is_pinned` 就是这条纪律的机器读数。
    #
    # 这 11 类都不进 `_MATCH_ORDER`（结构化类目，见模块 docstring 第一节）。
    ("roster_write_refused",
     "名册写口拒绝：要一个已经被用掉的名字 / reuse 与 want_name 同时给 ⇒ 这次派活没成立"
     "（记'要这个名字的那一方'，不是秘书；只有 refusal_code 时按码分，没有码时按原话点名）"),
    ("tool_refused_path",
     "工具层路径判据：文件 / 路径不存在、目标是目录、这一行没有全文路径 ⇒ 模型对着盘上"
     "不存在的东西干活（幻觉操作的最早信号；判据读 `result.ok is False` + `result.error`）"),
    ("tool_refused_reserved",
     "保留产物闸：手写框架渲染的证明 / 研究手稿 ⇒ 模型想绕过渲染正路"
     "（判据读 `result.error` 的 `框架渲染的产物` 原话，产出点 `tools/fs_tools.py`）"),
    ("tool_refused_edit_window",
     "定点替换闸：old_string 找不到 / 出现了多次 / 一次改动超过单次上限 ⇒ 没读盘就改盘"
     "（判据读 `result.error` 的 `old_string 在` / `单次定点替换上限`）"),
    ("experiment_failed",
     "实验失败：脚本跑了、给出不可复核的结论（result=refutes 却没有 counterexample）或崩了"
     "（判据读 `result.error` 的 `实验执行失败`；产出点 `tools/verify_tools.py`）"),
    ("experiment_refused",
     "实验跑之前就被拒：参数不合格 / 脚本不在盘上 / 命题形态闸没过 ⇒ 白派一次活"
     "（判据读 `result.error` 的 `跑脚本之前`；与 experiment_failed 分开计：一个没跑，"
     "一个跑了。2026-12-08 起跑前的每一种拒都在拒信里带 `跑脚本之前就拒` 这个记号 ——"
     "`agent_e/run_experiment.py::_before_run`；形态闸也前移到跑脚本之前，"
     "所以『打算走数值证明路线』的实验不会再先把脚本跑完才拒）"),
    ("reply_shape_rejected",
     "回复形状被拒：一句话里同时给两件事（`一次只能说一件事`）/ 计划结构缺字段"
     "（`攻坚计划被拒绝`）⇒ 不是参数坏、也不是 JSON 坏，是这次回话的形状不成立"),
    ("child_cut_off",
     "被父退场切断：父代理退场时它还在跑，这一行由父的退场结算写成终态、结果未知"
     "（判据读 `tasks.outcome == 'cut_off_by_parent'`，记发起方 `called_by`）"),
    ("verdict_missing",
     "没审成：命题还没登记就送审（`statement_missing`），台账不留行 ⇒ 这一次复核空转"
     "（判据读 V 的 `result.data.kind`；不留行是有意的：留一行会把'没查成'冒充成'审过了'。"
     "归属记送审方 `called_by`；查不到送审方时退回动作方 —— 真机 82 的 `agent_step` 不带 "
     "`task_id`，落到的就是这一档，读数上看得见）"),
    ("verdict_understated",
     "低报缺陷：V 的回复判`没问题`，而台账那一行本来已记着毛病（verdict≠成立 或 defect_step 非空）⇒ 该说没说"
     "（判据读 `out/secretary/*.jsonl` 的 `target.judge == 'v_reply_defect'` + `decision`）"),
    # 2026-12-08 业主裁定：`proof_defect_found`（证明有毛病）不是错误动作，是内容质量读数 ——
    # 它搬进了 `PROCESS_CATEGORIES`（同一份 `process` 读数，不另造第二套）。
    # 受控拒绝（`conductor_tools._out` 的最后一句把 `data` 的每一格都当 meta 再交给
    # `ok(...)`）：一次"拒绝"在工具层是 `ok=True`，拒因住在 `data.state == "refused"` /
    # `data.refusal_code` 里。只认 `ok is False` 会让真形受控拒绝 total 0。有
    # `data.refusal_code` 的按那个码登记的类目记（`target_not_silent` 等）；只有
    # `state=="refused"` 而没有码的落这一类 —— 码位留空：状态不是码，不把
    # `data.state` 的状态值登记成假码（那是"状态≠码"的折平）。
    ("tool_refused_controlled",
     "工具层受控拒绝（无码那一档）：`result.ok is True` 而 `data.state == 'refused'`、"
     "且 `data.refusal_code` 为空 ⇒ 框架按受控理由拒了这次调用，工具层却把它记成成功"
     "（判据读结构字段，不读 `data` 的自由文本；码位留空 —— 这一笔只有状态、没有受控码。"
     "有受控码的那一档按码表登记的类目记，例如 `target_not_silent`）"),
    # ---- 2026-11-20（GUARDFIX）：框架内部错误单独一档。
    #
    # 为什么必须自成一类（业主口径「门和读数都要看得见」）：真机
    # `projects/lp-ball-13` 里 `attack.step` 15 次全拒（`TypeError: unhashable type:
    # 'dict'`，框架自己的 bug）、5 连拒之后 `no_progress_limit` 收工，而 errorstats 里
    # 一个字都读不到"框架 bug"这件事 —— 它被折进 `validation_error`，与"模型的输入
    # 不合格"同档。两类折成一档的代价不是难看，是没人会去修那一行。
    #
    # 追加在 ERROR_CATEGORIES 末尾（不是插在中间）：`_MATCH_ORDER` 的优先级是"类目表
    # 靠前优先"，插中间会让老例子的主码换类目。
    ("framework_error",
     "框架内部错误：框架自己抛 TypeError / AttributeError / KeyError 那一族 ⇒ 这一笔的"
     "失败不是模型交的东西不合格（换措辞重试没有用）；工具层按受控码 `framework_error`"
     "报出去，拒信带落库事实与校验器逐条读数（判据读 `_guard` 的分档与 `CODE_TABLE`）"),
    # ---- 2026-12-09（读数补口）：`ok=False` 的工具拒信里，族表一条都不认的那些。
    #
    # 改前它们落 `sources.unclassified["tool"]`（真机 229 条），而 `unclassified` 不进
    # 任何一栏 —— 于是 `total` 与"这一趟实际被拒了多少次"之间永远隔着一块看不见的数。
    # 单独成类而不是并进 `param_invalid`：它只回答"确实被拒了"，不猜是哪一族；猜错
    # 族比"other"更坏（`parameter` 与 `path` 的改法完全不同）。
    ("tool_refused_other",
     "工具层拒信（族未登记）：`result.ok is False`，拒信原话不在 "
     "`_TOOL_REFUSAL_FAMILIES` 任何一族里 ⇒ 这一笔真的被拒了，只是还没登记成具体族。"
     "单列、进 `total`，不再留在 `unclassified` 里（后者是'认不出且不进任何一栏'，"
     "于是合计会少一头；`unclassified` 只留给连形状都读不出来的那几条）"),
)

#: 扩面追加的 12 个结构化类目（11 个角色侧 + `tool_refused_controlled`）。
#: （全部是结构化类目，判据读字段不读文案）。
#: 其中 `proof_defect_found` 自 2026-12-08 起是内容质量读数（住在 `PROCESS_CATEGORIES`），
#: 仍留在本表里：本表管的是"不进 `_MATCH_ORDER`"，与它落在哪个桶无关（`有毛病` 这个词
#: 在 payload 里满天飞，按文案数一定会假阳性）。
#: 显式列出而不是拿 `ERROR_CATEGORIES[-11:]` 切片：切片会在有人再追加一类时静默变形，
#: 而这张表是"哪些类目不参与文案匹配"的唯一依据。
EXPANDED_ROLE_CATEGORIES: frozenset[str] = frozenset({
    "roster_write_refused", "tool_refused_path", "tool_refused_reserved",
    "tool_refused_edit_window", "experiment_failed", "experiment_refused",
    "reply_shape_rejected", "child_cut_off", "verdict_missing",
    "verdict_understated", "proof_defect_found", "tool_refused_controlled",
})

#: 系统侧类目：这些不是"哪个角色做错了"，是"系统哪里坏了"。它们不进
#: `by_role` / `role_total` / `total`，单独进 `system` 桶。为什么不混进去：把"谁做错了"
#: 与"系统哪里坏了"加起来的那个数没有名字（与 process 分桶同一个理由）。
SYSTEM_CATEGORIES: tuple[tuple[str, str], ...] = (
    ("external_unavailable",
     "外部面掉了：检索 provider 每一路都失败（ProviderError / HTTP 429）⇒ 这一次没有查成"
     "（不是'没有结果'；两者在读数上必须分得开，否则'查无此文'会被它顶掉）"),
    ("hook_undecided",
     "hook 没判成：`fail_open=True` 或秘书 `decision=判不了` ⇒ 判据自己没给出结论"
     "（fail-open 是设计好的降级，但它必须看得见：看不见就等于'判过了、没事'）"),
    ("closing_blocker",
     "收工门拦下（现算预演）：`closing.check_closing` 的 blocker 逐条（如 "
     "`contradiction_disputed_source` / `acceptance_missing_for_research`）⇒ 这一趟交不出去。"
     "这是现算预演 —— 以此刻盘面看、现在收工会被什么拦；不是发生过的动作，"
     "不计入错误动作的发生次数（每读一次现算一次，不累加；判据与 Acceptance 页同一处，"
     "不另算）"),
    # ---- 2026-12-09（读数补口）：落盘层自己的失败。真机 08:13 那一笔
    # `tasks.json` 原子替换 6 次失败、整趟 exit 2，而 events / sessions / tasks 三份读数
    # 的最后一笔都停在"正常收工"；唯一一条记录在工作区外的 `run.log` 里。
    # 归系统侧：这不是哪个角色做错了，是"落盘没做成"。
    ("store_error",
     "写盘失败：`store._atomic_write` 耗尽重试后抛出 ⇒ 这一笔没落成"
     "（读工作区根的 `run.log`：`[store 错误]` 那一行由 `cli.main` 打印。"
     "它不进角色表；工作区里没有 `run.log` 是正常形态 —— 本趟的启动日志落在工作区外时，"
     "这一格仍是 0，`sources.run_log.path` 会说清它找的是哪一份）"),
)

#: 状态读数类目：它是快照（"现在积着什么"），不是"发生过几次" —— 所以既不进
#: `total` 也不进 `system`，单独一栏，并且会随 ack 回落。
STATE_CATEGORIES: tuple[tuple[str, str], ...] = (
    ("item_not_acked",
     "板项没被 ack：`item_state ∈ {seen, queued}` 且不是停机通知 ⇒ 通知发了没人收口"
     "（`seen` = 读进提示词了、缺那个 ack；`queued` = 连读都没读到。停机相关的几类不算："
     "82 的 17 条里有 4 条是停止通知 / 用户叫停，那是叫停的下游形态）"),
)

#: 过程读数类目：这些数说的是"系统在做什么"，不是"哪里做错了"，所以不进
#: `total` / `role_total` / `by_role`（业主 D-65：「修，且不再认为 multi_call 有问题」）。
#: 呈现时它们单独一栏、用中性/正向的说法（`render_text` 的"拆分读数"那一段）。
PROCESS_CATEGORIES: tuple[tuple[str, str], ...] = (
    ("steps_split",
     "被拆分的步数：模型一步给了 2 条及以上调用、被接住层接住并拆开逐条执行"
     "（过程读数，不计错；判据读 `result.multi_call.call_index == 0` 的那一条）"),
    ("multi_call_executed_calls",
     "拆分执行：多调用步里拆出来的、真的执行了的调用条数（过程读数，不计错；"
     "判据读 `agent_step_call` 的逐条记录）"),
    ("direct_write_routed",
     "直写被转交正路并办成：通用写口碰到'只能经正路写'的表时，系统把这一笔交给兜底方，"
     "兜底方按它自己的判据跑完、行真的落了盘（过程读数，不计错；判据读结局码 "
     "routed_to_backstop.<兜底方>，拒的 / 不可达的在错误表里那一档）"),
    # ---- 扩面加的两条：它们都是"发生了、但不是错误动作"，
    # 与 `direct_write_routed`（转交办成）同一手法 —— 办成了 / 叫停了都不进错误表，
    # 但必须有一个地方能看见它，否则"没有错误"与"没有人干活"分不开。
    ("task_stopped",
     "被叫停：`tasks.outcome == cancelled` 且停机流水里有它的解释 —— 用户 `/stop`"
     "（`runs/stop-history.jsonl` 的 `by=user`）或父叫停（`runs/interrupts/"
     "interrupt-history.jsonl` 的 `target_task_id`）。过程读数，不计错；两处都没有"
     "解释的那些才算可疑，所以 `sources.events.cancelled_unexplained` 单独给一个数"
     "（2026-12-09：改前只读第一处，而真机那一趟只有第二处）"),
    ("roster_repaired",
     "名册自愈：收口兜底 `Secretary.roster_repair` 把漏登记的号补上，或派子撞名时"
     "就地更名并报告（`renamed_to` 非空，2026-12-09 新机制）——两种都是'派活照常成立'，"
     "过程读数，不计错；判据读 `out/roster/*.jsonl` 的 `repaired=True` 与拒绝流水的 "
     "`renamed_to`。82 是 2 条补登记，恰好对应 2 条写口拒绝"),
    ("write_point_guarded",
     "写点自保：框架自己在写口受控拒收或补值的次数（`out/sysguard/write-readings.jsonl`："
     "`state=refused` 是这一笔没按原样写下去、`state=derived` 是写点在同一处补了一格）。"
     "过程读数，不计错：它记的是'框架自己拦住了自己'，不是模型做错了什么；"
     "某一项从来没出现过时是 0（文件不存在是'没有'），文件在却读不出来时才记 unknown"),
    # ---- 2026-12-08 业主裁定「内容质量读数不属于错误动作」：`proof_defect_found` 从
    # `ERROR_CATEGORIES` 搬到这里。复用同一个 `process` 桶（不另造第二套读数）：
    # 仍按命题作者归角色、仍读得到、仍有三态，只是不再进 `by_role` / `role_total` / `total`。
    ("proof_defect_found",
     "证明有毛病：V 判`有毛病`或 `unresolved_errors > 0` ⇒ 这一份证明被挑出真缺陷 ——"
     "内容质量，不计入错误动作（判据读 `verifications/<号>.jsonl`；记命题作者 "
     "`proof_authors`，不是记 V。2026-12-08 业主裁定：内容质量读数不是'谁做错了'）"),
)

#: 全部类目（错误 ＋ 系统侧 ＋ 状态读数 ＋ 过程读数）。`primary_code` 的优先级按这一张表
#: 的顺序取：错误类目全排在前面 —— 于是"同一段文字既像过程读数又像错误"时算错误那一档
#: （宁严不宽）。系统侧 / 状态读数排在错误之后：它们不进 `_MATCH_ORDER`（见下一条）。
ALL_CATEGORIES: tuple[tuple[str, str], ...] = (
    ERROR_CATEGORIES + SYSTEM_CATEGORIES + STATE_CATEGORIES + PROCESS_CATEGORIES)

#: 哪些类目算"角色侧错误动作"（计入 `total` / `role_total`）。分桶只认这一张表，不认调用点。
ERROR_CATEGORY_NAMES: frozenset[str] = frozenset(cat for cat, _why in ERROR_CATEGORIES)

#: "模型试错"：角色侧、且撞的是设计内的那道闸 —— 拒信给了正路，模型改一版就能重来。
#:
#: 判定标准（2026-12-11 业主口径，逐字见模块 docstring 那一节）：受控拒绝发生在角色侧、
#: 且撞的是设计内的闸 ⇒ 模型试错，不是产品缺陷。仍留在 `ERROR_CATEGORIES` 里（`total` /
#: 历史读数不追溯变小），只是 `by_class()` 的行上 `kind="trial"`，错误面默认折叠。
#:
#: 为什么逐个点名、不按 `controlled_refusal` 一类横扫：`unknown_tool` 也是"改一版就能重来"，
#: 但它是模型编了一个不存在的名字 —— 幻觉与试错在读数上必须分得开（前者要人看工具面 /
#: 提示词为什么没广告到，后者只要看拒信够不够清楚）。反过来 `tool_refused_path` 是对着
#: 盘上不存在的东西干活，也不是"设计内的闸在正常拦"。
#:
#: 刻意不在这一张表里的（都算真错误）：`not_in_roster`（喊错收件人）、`capacity_refused`
#: （超深度 / 扇出 / 预算）、`tool_refused_path`（幻觉路径）、`tool_refused_reserved`
#: （手写框架产物）、`tool_refused_edit_window`（没读盘就改）、`schema_invalid` /
#: `duplicate_conflict`（写入期）、`experiment_refused` / `reply_shape_rejected` 等。
TRIAL_CATEGORIES: tuple[tuple[str, str], ...] = (
    ("forbidden_edge",
     "越权边是结构闸：换参数、换动作都还是同一条边，拒信点名正路 —— 模型试错"),
    ("roster_write_refused",
     "撞名 / reuse 与 want_name 同时给：这次派活没成立，换一个名字就能重来 —— 模型试错"),
    ("param_invalid",
     "参数门：必填缺失 / 类型或枚举不对，拒信给可照抄的形态 —— 模型试错"),
    ("controlled_refusal",
     "受控理由码拒收：码可枚举、拒信带正路 —— 模型试错"),
    ("tool_refused_controlled",
     "工具层受控拒（只有 state=refused、没有码）：框架按设计拒了这一笔 —— 模型试错"),
    ("relay_after_refusal",
     "被禁边拒掉之后的代唤请示：转投是设计里的正路，不是重试同一条边 —— 模型试错"),
)

#: 模型试错的类目名（`by_class()` 的 `kind="trial"` 只从这一张表来）。
TRIAL_CATEGORY_NAMES: frozenset[str] = frozenset(cat for cat, _why in TRIAL_CATEGORIES)

#: 哪些类目是系统侧（进 `system` 桶，不进角色合计）。
SYSTEM_CATEGORY_NAMES: frozenset[str] = frozenset(cat for cat, _why in SYSTEM_CATEGORIES)

#: 现算预演类目：这些数的单位不是"动作发生过几次"，而是"以此刻盘面看，现在收工会被什么拦"。
#: `_read_closing` 每读一次现算一次（`closing.check_closing`），不累加、不随历史增长 ——
#: 所以它与"发生次数"分不开时，页面会把 3 条 blocker 读成"M 想收工 3 次"（真机实读的误读）。
#: 机器可读标记有两个落点，同出这一张表：`by_class()` 的行上带 `computed: true`
#: （只有这一类带；其它类连这个键都没有），页面据它单独成组。不许只靠改文案：文案可以
#: 被改写，而"这一栏能不能与发生次数混排"必须是网页与脚本都读得出来的一格。
PREVIEW_CATEGORIES: frozenset[str] = frozenset({"closing_blocker"})

#: 哪些类目是状态读数（进 `state_readings`，是快照、不进任何总数）。
STATE_CATEGORY_NAMES: frozenset[str] = frozenset(cat for cat, _why in STATE_CATEGORIES)

#: 哪些类目是过程读数（不计错，单独一栏）。
PROCESS_CATEGORY_NAMES: frozenset[str] = frozenset(cat for cat, _why in PROCESS_CATEGORIES)

#: 结构化类目：它们的判据只读字段，不进 `_MATCH_ORDER`（模块 docstring 第一节）。
#: 为什么必须显式排除：三条假阳性 ——
#: ① `warn` 里的多调用汇总逐条复述"第 2 条 fs.read 被拒：. 是目录"，按文案数会把一次
#:    被拒的调用数成两次（与 D-65 正面冲突）；
#: ② `item_state` 这个词在 `table.describe` 的输出里满天飞，按文案数会把"打印了一张表结构"
#:    数成"有一条板项没被 ack"；
#: ③ `ProviderError` / `有毛病` 这类词在 payload 与 result.data 里出现，而它们不是"撞上"。
#: 所以这 15 类一律由读侧的显式函数产出（`_tool_refusal_family` 等），一个都不靠找字。
STRUCTURAL_ONLY_CATEGORIES: frozenset[str] = frozenset(
    EXPANDED_ROLE_CATEGORIES | SYSTEM_CATEGORY_NAMES | STATE_CATEGORY_NAMES)


#: 系统侧那一档的"角色"名。它不是一个角色（`schema.ROLES` 里没有），所以
#: `_known_role` 对它一律回 False —— 于是它永远不会被当成 `called_by` 命中。
SYSTEM_ACTOR = "（系统）"

#: 命题作者查不到时的名字（与 `UNKNOWN_ROLE` 同一条纪律：不猜）。
UNKNOWN_AUTHOR = "（未记作者）"

#: 每一类留几条明细样本（页面"展开到每条的 source"那一栏）。刻意不是全部：
#: 这一栏回答"这一类的一条长什么样、去哪个文件哪一条看"，不是把台账搬进 JSON。
_SAMPLE_CAP = 20


#: 多调用这一族的类目：它们的读数只从结构化字段与逐条记录取，不扫"步的那段文字"。
#: 为什么必须显式排除文案：`stepdispatch.StepDispatch.summary` 是拿每一条的 `line` 拼出来的，
#: 于是那句汇总里就带着逐条结局的原话（"因预算未执行"之类） —— 按汇总再数一遍就是同一件事
#: 数两次。判据 `tests/test_multi_call_is_a_capability_not_an_error.py` 的 b 把两处一起钉住。
MULTI_CALL_CATEGORIES: frozenset[str] = frozenset({
    "steps_split", "multi_call_executed_calls",
    "multi_call_discarded", "multi_call_unexecuted", "multi_call_out_of_limit",
})

#: 召唤期结构判据：这些码说的是"发起方把这次召唤派错了"，所以记 called_by 而不是被召唤的
#: 那个角色。成员口径 = `policy.check` 在派出之前就下结论的那六条 + 角色/动作存在性
#: （`policy.check_action`）与非召唤目标。`not_wired` 不在其中：那是被召唤角色自己的动作缺口。
CALLER_ATTRIBUTED_CODES: frozenset[str] = frozenset({
    "forbidden_edge", "unknown_role", "unknown_action", "not_in_roster",
    "depth_exceeded", "fanout_exceeded", "concurrency_exceeded",
    "budget_exceeded", "deadline_exceeded", "cycle_detected",
})

#: 码 → 类目 → 出处。出处写的是符号名（`src/agentflow/x.py::函数或常量`），不是行号。
#:
#: 为什么不再写行号（`R-BE4`，业主批准）：行号在并行开发下几十分钟就漂，而没有任何判据
#: 会红 —— "出处"于是变成一句没人验的空话。口径改成符号名之后，判据
#: `tests/test_errorstats_provenance_symbols_exist.py` 可以逐条断言
#: "那个符号真的在那个文件里"（与 `.noai-paths` / `AGENTS.md` 的同一条纪律：
#: 理由里写符号名，行号易失）。
CODE_TABLE: tuple[tuple[str, str, str], ...] = (
    # ---- 结构性拒绝
    ("forbidden_edge", "forbidden_edge",
     "src/agentflow/schema.py::REFUSAL_REASONS（词表）/ src/agentflow/policy.py::check（产出）"),
    ("not_in_roster", "not_in_roster",
     "src/agentflow/agent_loop.py::_refusal_key（roster_probe 的受控拒绝码）"),
    ("不在你的名册里", "not_in_roster",
     "src/agentflow/agent_loop.py::roster_addresses（roster_probe 的拒信原文）"),
    ("unknown_tool", "unknown_tool", "src/agentflow/tools/base.py::ToolRegistry.get（kind）"),
    ("没有名为", "unknown_tool", "src/agentflow/tools/base.py::ToolRegistry.get（ToolError 原文）"),
    ("unknown_action", "unknown_tool",
     "src/agentflow/schema.py::REFUSAL_REASONS（词表）/ src/agentflow/policy.py::check_action（产出）"),
    ("unknown_role", "unknown_tool",
     "src/agentflow/schema.py::REFUSAL_REASONS（词表）/ src/agentflow/policy.py::check_action（产出）"),
    ("direct_write_refused", "direct_write", "src/agentflow/store.py::DIRECT_WRITE_REFUSED（常量定义点；拒信由 `direct_write_refusal()` 拼）"),
    # ---- 时钟的两条"前置条件不成立"
    #
    # 归 `not_in_roster`：`waiter_not_resolvable` 的语义就是"这一句 wait_for 在名册
    # （或程序簿记）里解析不到唯一一台账号"—— 与"不在你的名册里"是同一类东西，
    # 只是被拒的是"等"而不是"说"。单独成码是为了让"散文式 wait_for 又出现了"
    # 在读数上数得出来。
    ("waiter_not_resolvable", "not_in_roster",
     "src/agentflow/clockbase.py::WAITER_NOT_RESOLVABLE（WAITER_NOT_RESOLVABLE / `_new_timer` 的等谁核对；"
     "拒信由 `waiter_refusal()` 拼）"),
    # 归 `controlled_refusal`：它不是"没查成"也不是"查无此人"，是"现在没有可等的东西"
    # （业主：「这个需要存在的计时器数大于等于1」）。与 `invalid_params` 同族：这次调用
    # 不成立，重写一次就能过（先起一条表，或按交差收工）。
    ("no_timers_to_wait", "controlled_refusal",
     "src/agentflow/clockbase.py::no_timers_refusal（NO_TIMERS_TO_WAIT / `request_wait_any` 的前置判据；"
     "拒信由 `no_timers_refusal()` 拼）"),
    # ---- 直写兜底（口径：「不应该是提醒智能体要走秘书，而是自动将直写请求路由到
    # 秘书接管」）。路由不再计入 `direct_write`：那一档只留"兜底方也接不住"的野路。
    # 结局码逐条登记在 `ROUTED_CODES`（字面量），拼装只允许拼出那张表里的东西。
    # 与 multi_call 同一手法：办成的两档进过程读数 `direct_write_routed`
    # —— "系统替模型办成了"不是错误动作；只有拒的 / 不可达的留在错误表上。
    ("routed_to_backstop.secretary", "direct_write_routed",
     "src/agentflow/tools/table_tools.py::ROUTED_CODES（登记表；拼装见 `_route_code`）"),
    ("routed_to_backstop.literal", "direct_write_routed",
     "src/agentflow/tools/table_tools.py::ROUTED_CODES（登记表；拼装见 `_route_code`）"),
    ("routed_to_backstop.secretary_refused", "routed_to_backstop",
     "src/agentflow/tools/table_tools.py::ROUTED_CODES（ROUTED_CODES；兜底方拒，原话见 refused_by_backstop）"),
    ("routed_to_backstop.literal_refused", "routed_to_backstop",
     "src/agentflow/tools/table_tools.py::ROUTED_CODES（ROUTED_CODES；兜底方拒，原话见 refused_by_backstop）"),
    ("routed_to_backstop.secretary_unavailable", "routed_to_backstop",
     "src/agentflow/tools/table_tools.py::ROUTED_CODES（ROUTED_CODES；兜底方不可达 ⇒ unknown，不折成成功）"),
    ("routed_to_backstop.literal_unavailable", "routed_to_backstop",
     "src/agentflow/tools/table_tools.py::ROUTED_CODES（ROUTED_CODES；同上）"),
    ("role_denied", "readonly_role_write",
     "src/agentflow/tools/base.py::ToolRegistry.call（call 的调用期角色判据）"),
    # 2026-12-09（GAP-GREVISE）：顶层叫本角色的角色级动作（own.* 那一族）时的受控拒。
    # 归 controlled_refusal：名字是认识的，缺的是"被 M 派活"这一格；拒信带出口。
    ("action_needs_a_summoned_child", "controlled_refusal",
     "src/agentflow/capabilities.py::TOP_LEVEL_ACTION_REFUSAL_KIND"
     " / src/agentflow/agent_loop.py::AgentLoop._top_level_own_action_refusal（产出）"),
    ("not_wired", "not_wired",
     "src/agentflow/schema.py::REFUSAL_REASONS（词表）/ src/agentflow/conductor.py::LocalBackend（产出）"),
    ("depth_exceeded", "capacity_refused", "src/agentflow/schema.py::REFUSAL_REASONS / src/agentflow/policy.py::check"),
    ("fanout_exceeded", "capacity_refused", "src/agentflow/schema.py::REFUSAL_REASONS / src/agentflow/policy.py::check"),
    ("concurrency_exceeded", "capacity_refused",
     "src/agentflow/schema.py::REFUSAL_REASONS / src/agentflow/policy.py::check"),
    ("budget_exceeded", "capacity_refused",
     "src/agentflow/schema.py::REFUSAL_REASONS / src/agentflow/policy.py::check"),
    ("deadline_exceeded", "capacity_refused",
     "src/agentflow/schema.py::REFUSAL_REASONS / src/agentflow/policy.py::check"),
    ("cycle_detected", "capacity_refused", "src/agentflow/schema.py::REFUSAL_REASONS / src/agentflow/policy.py::check"),
    # ---- 写入期判据
    ("行校验失败", "schema_invalid", "src/agentflow/tools/table_tools.py::_build_row（ToolError 原文）"),
    ("缺少必填参数", "param_invalid", "src/agentflow/tools/base.py::validate_params（ParamError 原文）"),
    ("参数错误：", "param_invalid", "src/agentflow/tools/base.py::ToolRegistry.call（ToolResult.fail 原文）"),
    ("param_error", "param_invalid", "src/agentflow/tools/base.py::ToolRegistry.call（kind）"),
    # 2026-12-09：对着不存在的列投影（`table.list` / `table.search` / `table.get` 的
    # 未知字段档）。归 `param_invalid`：改法就在拒信里（先 `table.describe`，或按列出的
    # 可投影键重写），与"参数形状不成立"同一族。真机 97 条一直落兜底，因为它既不
    # 出现在 `_TOOL_REFUSAL_FAMILIES` 里，也不在 `CODE_TABLE` 里。
    ("没有字段", "param_invalid",
     "src/agentflow/tools/table_tools.py::_projection_problem"
     "（`{table} 没有字段 {…}；可投影的字段：…` 的原话；`_build_row` 同族）"),
    # 模型按前缀直觉手填了本该由台账分配的主键
    # （`rel-000001` / `stmt-1` / `p-000001`）。归 `param_invalid`：这次调用不成立的原因是
    # "多给了一格本不该给的参数"，不是行内容不合法。单独成码是为了让"同一个坑连踩几次"
    # 在读数上数得出来 —— 折进 `param_error` 就数不出来了。
    ("hand_filled_id", "param_invalid",
     "src/agentflow/tools/table_tools.py::_hand_typed_id_refusal（kind；判据 `_hand_typed_id_refusal`）"),
    ("missing_source", "param_invalid", "src/agentflow/agent_b/register_statement.py::_RegisterStatement.register_statement"),
    ("missing_own_source", "param_invalid", "src/agentflow/agent_b/register_statement.py::_RegisterStatement.register_statement"),
    ("missing_quote_reason", "param_invalid", "src/agentflow/agent_b/register_statement.py::_RegisterStatement.register_statement"),
    ("missing_page_range", "param_invalid", "src/agentflow/agent_b/register_statement.py::_RegisterStatement.register_statement"),
    ("duplicate_doi", "duplicate_conflict",
     "src/agentflow/schema.py::CANDIDATE_REASON_CODES（词表）/ src/agentflow/litstage.py::admission_plan（产出）"),
    ("duplicate_statement", "duplicate_conflict", "src/agentflow/agent_b/register_statement.py::_RegisterStatement._attach_proofs"),
    ("duplicate_paper_number", "duplicate_conflict", "src/agentflow/paperledger.py::check_paper_ledger"),
    ("duplicate_claim_id", "duplicate_conflict", "src/agentflow/claimanatomy.py::validate_document_claims"),
    ("duplicate_id", "duplicate_conflict", "src/agentflow/verify.py::_check_1"),
    ("invalid_params", "controlled_refusal", "src/agentflow/schema.py::REFUSAL_REASONS（词表）/ src/agentflow/refusals.py::PRECONDITION_REASON"),
    # ---- 空正文的两档（裁定 B2 的第 1 条）：写侧与判档位那一侧共用一个字面量
    # （真身在 `refusals.py`）。`bad_statement` 是它们的前身："0 字"与"只有短版"混在
    # 那一个码里，于是同一种输入在写侧与判档位侧拿到两个名字。
    ("empty_statement_text", "controlled_refusal",
     "src/agentflow/refusals.py::EMPTY_STATEMENT_TEXT（真身）/ src/agentflow/agent_b/register_statement.py::_RegisterStatement.register_statement（写侧产出）"
     " / src/agentflow/secretary_tier_judge.py::TierJudgeMixin.judge_statement（判档位那一侧的受控拒绝）"),
    ("empty_proof_text", "controlled_refusal",
     "src/agentflow/refusals.py::EMPTY_PROOF_TEXT（真身）/ "
     "src/agentflow/agent_b/register_statement.py::_RegisterStatement._attach_proofs"
     "（两个写入口；那里引用的是常量 `_R.EMPTY_PROOF_TEXT`，不是码的字面量）"),
    ("bad_statement", "controlled_refusal", "src/agentflow/agent_b/register_statement.py::_RegisterStatement.register_statement"),
    ("bad_origin", "controlled_refusal", "src/agentflow/agent_b/register_statement.py::_RegisterStatement.register_statement"),
    ("bad_evidence_kind", "controlled_refusal", "src/agentflow/agent_b/register_statement.py::_RegisterStatement.register_statement"),
    ("bad_id", "controlled_refusal", "src/agentflow/agent_b/register_statement.py::_RegisterStatement.register_statement"),
    ("bad_line_range", "controlled_refusal", "src/agentflow/agent_b/register_statement.py::_RegisterStatement.register_statement"),
    ("bad_page_range", "controlled_refusal", "src/agentflow/agent_b/register_statement.py::_RegisterStatement.register_statement"),
    ("proofs_not_attached", "controlled_refusal",
     "src/agentflow/agent_b/register_statement.py::_RegisterStatement.register_statement"),
    ("proof_needs_third_party_signature", "controlled_refusal",
     "src/agentflow/agent_b/register_statement.py::_RegisterStatement.register_statement"),
    ("canonical_not_written", "controlled_refusal", "src/agentflow/agent_b/register_statement.py::_RegisterStatement._attach_proofs"),
    ("secretary_unavailable", "controlled_refusal", "src/agentflow/agent_b/register_statement.py::_RegisterStatement.register_statement"),
    # ---- 判据层
    ("judge_bad_json", "judge_bad_json", "src/agentflow/judge.py::JUDGE_PROBLEMS（problem 码）"),
    # 原生工具调用面里"点了一个没广告过的函数名"折成 `judge_bad_json`
    # （`llmseam.ToolFace.to_shape`），而文本协议下同一个动作记的是 `unknown_tool` ——
    # 同一件事两个类目，于是"名字不存在"这一类在两种协议下各数一半。现在它归到一个类目
    # （`unknown_tool`：名字不存在），码保留判据层自己的名字 —— 与 `judge_not_wired`
    # 归 `not_wired` 是同一手法：码说"哪一层看出来的"，类目说"这是个什么错"。
    # `judge_bad_json` 从此只留给"真的不是 JSON"。
    ("judge_unknown_tool", "unknown_tool",
     "src/agentflow/judge.py::JUDGE_PROBLEMS（词表）/ src/agentflow/llmseam.py::ToolFace.to_shape（产出：没广告过的函数名）"),
    ("judge_bad_args", "judge_bad_args", "src/agentflow/agent_loop.py::_invalid_correction"),
    ("judge_no_reply:", "judge_no_reply", "src/agentflow/agent_loop.py::_is_no_reply（带后缀那一族）"),
    ("judge_timeout", "judge_no_reply", "src/agentflow/agent_loop.py::_NO_REPLY_NAMED（_NO_REPLY_NAMED）"),
    ("judge_output_limit", "judge_no_reply", "src/agentflow/agent_loop.py::_NO_REPLY_NAMED"),
    ("judge_failed:", "judge_failed", "src/agentflow/agent_loop.py::LoopRun（真机 judge_failed:ModelReplyNotOk）"),
    ("judge_not_wired", "not_wired", "src/agentflow/judge.py::JUDGE_PROBLEMS（没接线那一档）"),
    # 拆分口径（D-65：multi_call 不是错误）：
    # 一步给多条调用是正常能力，所以这一步的读数进过程读数表：
    #   `steps_split` 数被拆分的步数 —— 它从 `result` 里的结构字段取（键名就是
    #   `multi_call`，`agent_loop` 写在回合的每一条上，取 `call_index == 0` 的那一条）；
    #   注意 `multi_call` 在这里是结构字段名，不是类目名（类目名是 `steps_split`）。
    #   `multi_call_executed_calls` 数真的执行了的条目（逐条记录 `agent_step_call`）。
    # 真的做错了才进错误类目：丢了几条 / 没执行成 / 超上限（下面那五行）。
    ("multi_call", "steps_split",
     "src/agentflow/agent_loop.py::AgentLoop.run（`result` 里的结构字段名，一个回合一条）"),
    ("agent_step_call", "multi_call_executed_calls",
     "src/agentflow/stepdispatch.py::STEP_CALL_EVENT（STEP_CALL_EVENT 的定义）"),
    ("未执行（解码不出", "multi_call_discarded",
     "src/agentflow/agent_loop.py::AgentLoop._record_undecodable_item（_record_undecodable_item 的结局原话）"),
    ("这一条解码不出来", "multi_call_discarded",
     "src/agentflow/stepdispatch.py::StepDispatch.mark_not_executed（mark_not_executed 对解码不出那一档的原话）"),
    ("因本回合已收工未执行", "multi_call_unexecuted",
     "src/agentflow/stepdispatch.py::StepDispatch.mark_not_executed（mark_not_executed 的收工那一档）"),
    ("因预算未执行", "multi_call_out_of_limit",
     "src/agentflow/stepdispatch.py::StepDispatch.mark_not_executed（mark_not_executed 的预算那一档）"),
    ("not_executed", "multi_call_unexecuted",
     "src/agentflow/stepdispatch.py::StepDispatch.mark_not_executed（mark_not_executed 的定义；没写理由时的兜底码）"),
    ("run_evidence_unreadable", "unreadable", "src/agentflow/closing.py::RUN_EVIDENCE_UNREADABLE_CODE（RUN_EVIDENCE_UNREADABLE_CODE）"),
    ("context_graph_unreadable", "unreadable", "src/agentflow/agent_b/register_statement.py::_RegisterStatement.register_statement"),
    # ---- 流程层
    ("mapping_not_written", "closing_blocked", "src/agentflow/closing.py::_check_mapping（MAPPING_NOT_WRITTEN_CODE）"),
    ("run_evidence_unbacked", "closing_blocked", "src/agentflow/closing.py::RUN_EVIDENCE_UNBACKED_CODE（RUN_EVIDENCE_UNBACKED_CODE）"),
    ("quote_verified_without_span", "closing_blocked", "src/agentflow/closing.py::check_closing（收工门 quote_evidence 格）"),
    ("mapping_orphan", "paper_mapping_gap", "src/agentflow/papermapping.py::MAPPING_KINDS"),
    ("mapping_file_missing", "paper_mapping_gap", "src/agentflow/papermapping.py::MAPPING_KINDS"),
    ("mapping_unresolvable", "paper_mapping_gap", "src/agentflow/papermapping.py::MAPPING_KINDS"),
    ("mapping_citation_loc_missing", "paper_mapping_gap", "src/agentflow/papermapping.py::CITATION_KINDS"),
    ("mapping_citation_file_missing", "paper_mapping_gap", "src/agentflow/papermapping.py::CITATION_KINDS"),
    ("mapping_proof_program_missing", "paper_mapping_gap", "src/agentflow/papermapping.py::_numeric_problems"),
    ("mapping_package_missing", "paper_mapping_gap", "src/agentflow/papermapping.py::PAPER_KINDS"),
    ("mapping_lean_missing", "paper_mapping_gap", "src/agentflow/papermapping.py::LEAN_KINDS"),
    ("请代唤", "relay_after_refusal", "src/agentflow/agent_loop.py::RELAY_SUBJECT（RELAY_SUBJECT）"),
    # ---- 扩面的 15 类（出处一律写符号名，不写行号）。
    #
    # 这些码不进 `_MATCH_ORDER`（`STRUCTURAL_ONLY_CATEGORIES`）：它们的码登记在这里是
    # 为了两件事 —— ① 判据 `test_every_category_has_a_code_that_really_exists_in_the_source`
    # 能逐条断言"这个码真的在源码里"；② 人读出处时知道去哪一格看。判定本身读字段，
    # 不找字（理由见模块 docstring 第一节的三条假阳性）。
    ("name_taken", "roster_write_refused",
     "src/agentflow/secretary_roster_write.py::RosterWriteMixin._roster_add"
     "（写口拒绝流水由 `secretary_ledger.refusals_path` 落盘；`name_taken` 由这里产出）"),
    ("文件不存在：", "tool_refused_path",
     "src/agentflow/tools/fs_tools.py::fs_read（ToolError 原文）"),
    ("路径不存在：", "tool_refused_path",
     "src/agentflow/tools/fs_tools.py::fs_list（ToolError 原文）"),
    ("是目录（要列出内容请用", "tool_refused_path",
     "src/agentflow/tools/fs_tools.py::fs_read（ToolError 原文）"),
    ("没有全文路径", "tool_refused_path",
     "src/agentflow/tools/ocr_tools.py::_target_path（前置条件拒信原文）"),
    ("框架渲染的产物", "tool_refused_reserved",
     "src/agentflow/tools/fs_tools.py::fs_write（保留产物闸的原话）"),
    ("单次定点替换上限", "tool_refused_edit_window",
     "src/agentflow/tools/fs_tools.py::fs_edit（MAX_EDIT_BYTES 那一档的拒信原文）"),
    ("old_string 在", "tool_refused_edit_window",
     "src/agentflow/tools/fs_tools.py::fs_edit（找不到 / 出现多次两档的拒信原文）"),
    ("实验执行失败", "experiment_failed",
     "src/agentflow/tools/verify_tools.py::register._run_experiment_tool"
     "（ExperimentError 的包装原话）"),
    ("跑脚本之前", "experiment_refused",
     "src/agentflow/agent_e/run_experiment.py::_before_run"
     "（跑前那一族的稳定记号：参数不合格 / 脚本不在盘上 / 形态闸前移；"
     "`PREFLIGHT_REFUSAL` 逐字以这四个字开头）"),
    ("一次只能说一件事", "reply_shape_rejected",
     "src/agentflow/agent_loop.py::_decode_shape（一回合给两件事的拒信原话）"),
    ("攻坚计划被拒绝", "reply_shape_rejected",
     "src/agentflow/tools/attack_tools.py::_guard（计划结构缺字段的拒信原文）"),
    ("cut_off_by_parent", "child_cut_off",
     "src/agentflow/schema.py::TASK_OUTCOMES（父退场结算写下的终态）"),
    ("statement_missing", "verdict_missing",
     "src/agentflow/agent_v/core.py::AgentV.verify_proof"
     "（`kind=statement_missing`：没审、不留台账行）"),
    ("有缺陷要指出", "verdict_understated",
     "src/agentflow/secretary_session.py::SessionMixin.note_decision"
     "（`target.judge=v_reply_defect` 的判词档）/ "
     "src/agentflow/secretary_prompts.py::_judge_system（v_reply_defect 档的判词题面）"),
    ("有毛病", "proof_defect_found",
     "src/agentflow/v_vocab.py::VERDICTS（两态判词之一；行上 `unresolved_errors` 同族）"),
    ("ProviderError", "external_unavailable",
     "src/agentflow/providers.py::ProviderError（检索 provider 每一路都失败时抛的那一个）"),
    ("fail_open", "hook_undecided",
     "src/agentflow/secretary_session.py::SessionMixin.note_decision"
     "（`fail_open` 那一格的唯一写点；hook 没判成 / 收录前判档炸了都经它留痕）"),
    ("判不了", "hook_undecided",
     "src/agentflow/secretary_session.py::SessionMixin.note_decision（记录点）/ "
     "src/agentflow/secretary_prompts.py::_judge_system（「判不了」在那里被定义成不成立的结论）"),
    ("contradiction_disputed_source", "closing_blocker",
     "src/agentflow/closing.py::_check_contradictions（blocker 的 code）"),
    ("acceptance_missing_for_research", "closing_blocker",
     "src/agentflow/closing.py::_check_acceptance（blocker 的 code）"),
    # 状态读数：`item_state` 是结构字段名（与 `multi_call` 那一行的用法同形 ——
    # 码这一格记的是"判据读的那一格的字段名"，不是一段会被扫到的文案）。
    ("item_state", "item_not_acked",
     "src/agentflow/schema.py::Task.item_state（`seen` = 读了没 ack；`queued` = 连读都没读到）"),
    # 过程读数那两格：`cancelled` 是 `TASK_OUTCOMES` 里的终态，算不算错由停机流水决定；
    # `repaired` 是自愈补登记行的标记（与 `direct_write_routed` 同一手法：办成了不算错）。
    ("cancelled", "task_stopped",
     "src/agentflow/schema.py::TASK_OUTCOMES（被叫停的终态；算不算错看 runs/stop-history.jsonl）"),
    ("repaired", "roster_repaired",
     "src/agentflow/secretary_roster_write.py::RosterWriteMixin.roster_repair（补登记行的标记）"),
    # ---- 12 个「模型面拒因码」（受控拒绝的码）。
    #
    # 它们都是"框架按受控理由拒了模型这一次操作"的码：有的写在工具结果的
    # `data.refusal_code` 里（`target_not_silent`），有的写在写入口的结论里
    # （`proof_review_without_evidence`），有的写在词表里（`formal_moved_to_l`）。
    # 统一归 `tool_refused_controlled`：与"参数形状坏"（`param_invalid`）分开 ——
    # 那两件事混在一个类目里，参数错误那一族的读数就会说谎。
    #
    # 码名一个都不新造：这里只登记已经在源码里产出的那些字面量（判据走 AST 核
    # 字面量与符号，注释里提过不算）。出处仍写符号名，不写行号。
    ("target_not_silent", "tool_refused_controlled",
     "src/agentflow/conductor.py::RETIRE_REFUSAL_TARGET_NOT_SILENT"
     "（`retire_refusal` 的码；工具层把它写进 `data.refusal_code`）"),
    ("not_yours", "tool_refused_controlled",
     "src/agentflow/conductor.py::Conductor.ack_items"
     "（别人的板项 ⇒ 逐条 `code=\"not_yours\"`；`conductor.ack` 的工具结果里）"),
    ("not_mine", "tool_refused_controlled",
     "src/agentflow/agent_loop.py::AgentLoop._do_interrupt（打断别人那一档的受控码）"),
    ("not_conductor", "tool_refused_controlled",
     "src/agentflow/userio.py::ASK_NOT_CONDUCTOR（非主控提未决问题 ⇒ 挡回）"),
    ("not_caller", "tool_refused_controlled",
     "src/agentflow/conductor.py::Conductor.escalate（没有召唤者的顶层调用）"),
    ("public_is_not_a_conversation", "tool_refused_controlled",
     "src/agentflow/agent_loop.py::AgentLoop._public_face_refusal"
     "（公告栏点名某个代理 ⇒ 那不是一次对话）"),
    ("broadcast_retired", "tool_refused_controlled",
     "src/agentflow/agent_loop.py::_broadcast_retired_refusal"
     "（广播通道退场：`message` / `handoff` 的写入口不再接受 `to=ALL`）"),
    ("formal_moved_to_l", "tool_refused_controlled",
     "src/agentflow/agent_e/_support.py::FORMAL_REASONS"
     "（历史理由码；E 不再产出它，但词表里留着，历史台账仍带着）"),
    ("formal_not_in_e", "tool_refused_controlled",
     "src/agentflow/agent_e/_support.py::E_NO_FORMAL_REASON"
     "（E 的动作面拒绝 `method=\"formal\"` 的唯一字面量）"),
    ("missing_relevance", "tool_refused_controlled",
     "src/agentflow/litstage.py::admission_plan"
     "（这一条没写「为什么与本次检索相关」⇒ 逐条拒收）"),
    ("dependency_section_missing", "tool_refused_controlled",
     "src/agentflow/depsection.py::REFUSED_SECTION_MISSING"
     "（手稿没有 `## 依赖` 段而正文引用了在册命题 ⇒ 整笔拒收）"),
    ("dependency_section_unreadable", "tool_refused_controlled",
     "src/agentflow/depsection.py::REFUSED_SECTION（依赖段解析失败 ⇒ 整笔拒收）"),
    ("proof_review_without_evidence", "tool_refused_controlled",
     "src/agentflow/v_vocab.py::CODE_WRITE"
     "（写入期闸：声称 `proof_review` 却没有证据 ⇒ 当场拒收）"),
    # 2026-12-13（责任链）：认领 / 转交的四类受控拒。码名说清是哪一类；出处指写口
    # 的产出符号（不是注释），拒信正文必须四件事齐（码 / 为什么 / 下一步 / 一字节不写）。
    ("adopt_family_forbidden", "tool_refused_controlled",
     "src/agentflow/manuscriptresponsibility.py::adopt_claim"
     "（跨族认领：B 只能接 b-proof，F 只能接 f-proof，E 接 e-proof / e-num）"),
    ("adopt_held_by_live_owner", "tool_refused_controlled",
     "src/agentflow/manuscriptresponsibility.py::adopt_claim"
     "（占用人还活着：点名实例出生号 / 名册名 / 状态，不许抢）"),
    ("adopt_manuscript_not_real", "tool_refused_controlled",
     "src/agentflow/manuscriptresponsibility.py::adopt_claim"
     "（路径不存在 / 正文读不出 / 号不合法 / 非规范名 ⇒ 不是一份真实存在的稿）"),
    ("handover_no_same_family_peer", "tool_refused_controlled",
     "src/agentflow/manuscripthandover.py::hand_over_claims_for"
     "（收工转交找不到同族活实例 ⇒ 标 orphaned 并开义务，不跨族塞）"),
    # ---- 2026-11-20（GUARDFIX）：框架内部错误那一档。
    #
    # 为什么它必须进这张码表（业主口径「门和读数都要看得见」）：真机
    # `projects/lp-ball-13` 里 `attack.step` 15 次全拒、5 连拒之后
    # `no_progress_limit` 收工，而 errorstats 的类目里一个字都读不到"框架 bug"这件事 ——
    # 它被折进 `validation_error`，与"模型的输入不合格"同档。码名就是工具层
    # `meta.kind` 的字面量（`_guard` 的分档，`refusalfault.FRAMEWORK_ERROR_KIND`；
    # `attack_tools` 只转发这个名字、真身在新模块），
    # 所以 `_step_text` 扫得到它、`_refusal_key` 也据此另立一个新键（连击不再与
    # 校验失败混着数）。
    ("framework_error", "framework_error",
     "src/agentflow/refusalfault.py::FRAMEWORK_ERROR_KIND"
     "（`_guard` 的分档：TypeError / AttributeError / KeyError 一族 ⇒ 受控码，"
     "拒信明说「这是框架侧的问题、换措辞重试没有用」并带落库事实与校验器的逐条读数）"),
    ("tool_refused_other", "tool_refused_other",
     "src/agentflow/refusals.py::TOOL_REFUSED_OTHER"
     "（族表没登记的工具拒信兜底码；读侧由 `_tool_refusal_family` 认不出时产出）"),
    ("store 错误", "store_error",
     "src/agentflow/cli.py::main（`[store 错误]` 是 `run.log` 那一行的唯一生产者；"
     "`store._atomic_write` 耗尽重试后由它打印）"),
    # ---- 2026-11-21（SYSGUARD）：系统自动产物的写点自保。
    #
    # 这一族码由各写点自己产出（受理侧拒收 / 同处补值），落 `out/sysguard/write-readings.jsonl`，
    # 由本文件的写点自保那一支读取。判据读的是那一行的 `code` 列（结构字段），
    # 不找文案 —— 与"扩面的 15 类"同一手法。
    ("artifact_entry_bad", "write_point_guarded",
     "src/agentflow/artifacts.py::entry_problems"
     "（`record` 落盘前判框架自己算的三格：sha256 / bytes / at）"),
    ("clear_cells_incomplete", "write_point_guarded",
     "src/agentflow/litstage.py::_cleared_cells_problems"
     "（清表写点：`cleared_at` / `clear_reason` 必填，缺一格整笔不落）"),
    ("clear_archive_mismatch", "write_point_guarded",
     "src/agentflow/litstage.py::clear_delegation"
     "（归档必须覆盖本委托整份行，少一行整笔不落）"),
    ("retired_reason_derived", "write_point_guarded",
     "src/agentflow/secretary_retire.py::retire_reason"
     "（销号行的 `reason`：调用方没给时由写点按就绪分支补一句）"),
    ("relation_derived_cell_stale", "write_point_guarded",
     "src/agentflow/agent_b/core.py::_relation_derived_cells_problems"
     "（reprocess 写回：`quote_normalized` / `dedup_key` 必须与 `quote` 同源）"),
    ("call_index_missing", "write_point_guarded",
     "src/agentflow/modelcost.py::resolve_call_index"
     "（`charge_reply` 的序号：账上已有账时省略 ⇒ 受控拒，不补 0）"),
    ("call_index_derived", "write_point_guarded",
     "src/agentflow/modelcost.py::resolve_call_index"
     "（`charge_reply` 的序号：该命名空间第一笔时补 0，并记一条读数）"),
)

#: 码 → 类目（由 `CODE_TABLE` 派生，只有这一处真身）。
CODE_TO_CATEGORY: dict[str, str] = {code: cat for code, cat, _ in CODE_TABLE}

#: 码 → 出处（file:line，人读用）。
CODE_PROVENANCE: dict[str, str] = {code: where for code, _cat, where in CODE_TABLE}

_CATEGORY_INDEX: dict[str, int] = {cat: i for i, (cat, _why) in enumerate(ALL_CATEGORIES)}
_CODE_INDEX: dict[str, int] = {code: i for i, (code, _c, _w) in enumerate(CODE_TABLE)}

#: 匹配顺序：类目表顺序优先，同类目里字数长的先试。这就是主码规则的唯一实现。
#:
#: 为什么类目顺序优先而不是纯按字数：一条被拒的行常常同时带着两层码 ——
#: `refusal_reason=invalid_params`（粗：这次调用不成立）与 detail 里的
#: `行校验失败`（细：写库那一刻被 schema 拦住）。纯按字数会让 `invalid_params`
#: （14 字）压过 `行校验失败`（5 字），于是写入期判据那一类永远收不到数。
#: 类目顺序把结构性判据排在前面（根因先看），同类目里再让长码胜出 ——
#: 于是 `judge_not_wired` 不会被 `not_wired` 抢先（两者同类目，长的那个更准）。
#:
#: `STRUCTURAL_ONLY_CATEGORIES` 那一批不进来（模块 docstring 第一节）。
#: 它们由读侧的显式函数产出，一个都不靠找字 —— 所以这里过滤掉之后，`primary_code`
#: 的行为与不加这些类目时逐字相同（老的六个例子仍然逐条成立）。
_MATCH_ORDER: tuple[tuple[str, str], ...] = tuple(
    (code, cat)
    for code, cat, _where in sorted(
        (row for row in CODE_TABLE if row[1] not in STRUCTURAL_ONLY_CATEGORIES),
        key=lambda t: (_CATEGORY_INDEX[t[1]], -len(t[0]), _CODE_INDEX[t[0]]))
)

#: 事件流里带拒绝语义的两档 `tasks.outcome`。
_REFUSAL_OUTCOME = "refused"
_FAILED_OUTCOME = "failed"

#: 父退场结算写下的终态（`schema.TASK_OUTCOMES` 之一）：孩子还在跑、父先退了。
_CUT_OFF_OUTCOME = "cut_off_by_parent"

#: 被叫停的终态。它算不算错先看停机流水（模块 docstring 第五节）。
_CANCELLED_OUTCOME = "cancelled"

#: 板项（`kind` 非空）的那两个词（`schema`：`message` 一条消息 / `notice` 一条通知）。
_BOARD_KINDS: frozenset[str] = frozenset({"notice", "message"})

#: 停机相关的板项：它们没被 ack 是"叫停的下游形态"，不算"通知发了没人收口"。
#: 判据是 detail 的开头（两句都是框架自己写的固定前缀，不是模型的话）。
_STOP_ITEM_PREFIXES: tuple[str, ...] = ("停止通知", "用户叫停（开关文件")


# ---------------------------------------------------------------- 主码


def primary_code(*texts: Any) -> tuple[str, str] | None:
    """这段文字命中的主码：(码, 类目)。没有命中 ⇒ None。

    口径见模块 docstring 第 2 条：类目表靠前的类目优先，同类目里字数长的码优先
    （同长按 `CODE_TABLE` 的顺序）；顺序的唯一实现在 `_MATCH_ORDER` 里。
    `texts` 里空值与非字符串一律先折成空串，于是"字段缺失"与"字段是空串"同形 ——
    这两件事在统计上本来就该同形（都等于"这条记录没留下这句话"）。
    """
    blob = " ".join(str(t) for t in texts if t)
    if not blob:
        return None
    for code, cat in _MATCH_ORDER:
        if code in blob:
            return (code, cat)
    return None


# ---------------------------------------------------------------- 结果形状


def _error_category(category: str) -> str:
    """确认这是一个角色侧错误类目，原样返回；传过程读数 / 系统侧 / 状态读数就抛。

    为什么抛而不是回 0：0 会把"这不是一个角色侧类目"读成"这一类没有"，而这两件事的处置
    完全不同（前者是口径错用，后者是读数）。同一个理由见模块 docstring 的三态那一条。
    系统侧与状态读数各有自己的取数函数（`system_category_total` / `state_category_total`），
    因为它们不进 `total`（模块 docstring 第二节）。
    """
    if category in PROCESS_CATEGORY_NAMES:
        raise ValueError(
            f"{category} 是过程读数（拆分 / 内容质量），不是错误类目 —— 请用 "
            "process_category_total / process_count；它不进 total 是有意的（业主 D-65 与 "
            "2026-12-08『内容质量读数不属于错误动作』那条裁定）")
    if category in SYSTEM_CATEGORY_NAMES:
        raise ValueError(
            f"{category} 是系统侧类目（不进角色合计）—— 请用 system_category_total / "
            "system_count；它不进 total 是有意的：把'谁做错了'与'系统哪里坏了'相加得不到"
            "任何一个有名字的量（模块 docstring 第二节）")
    if category in STATE_CATEGORY_NAMES:
        raise ValueError(
            f"{category} 是状态读数（快照，会回落）—— 请用 state_category_total；"
            "它既不进 total 也不进 system（模块 docstring 第二节）")
    return category


@dataclass(frozen=True)
class ErrorStats:
    """按角色的错误动作计数。`by_role[role][category]` 就是业主问的那张表。

    `by_role` / `role_total` / `total` 只数错误类目（`ERROR_CATEGORIES`）；
    过程读数（拆分 / 转交办成 / 内容质量：证明被挑出缺陷）在 `process` 里，单独一栏、
    不进任何"错误动作"总数 —— 业主 D-65 的口径：「不再认为 multi_call 有问题」，
    2026-12-08 又裁定「内容质量读数不属于错误动作」。两个桶分开是这份读数的
    结构事实，不是每个调用点自己记得"这个不计错"。

    三态三件套（`checked` / `state` / `reason`）与计数并排返回，而不是藏在异常里：
    读不到事件流时 `total` 是 0 但 `checked=False`，于是"0 次错误"与"没读到"不会
    被同一个数字表示。`sources` 是逐源的读数，人排查时先看它。
    """

    by_role: dict[str, dict[str, int]] = field(default_factory=dict)
    role_total: dict[str, int] = field(default_factory=dict)
    total: int = 0
    #: 角色 → 过程读数类目 → 条数（拆分生效的正读数；不计错，见 `PROCESS_CATEGORIES`）。
    process: dict[str, dict[str, int]] = field(default_factory=dict)
    #: 系统侧：类目 → 条数（不进 `by_role` / `total`，见模块 docstring 第二节）。
    system: dict[str, int] = field(default_factory=dict)
    system_total: int = 0
    #: 状态读数：角色 → 类目 → 条数（快照；不进任何总数）。
    state_readings: dict[str, dict[str, int]] = field(default_factory=dict)
    state_readings_total: int = 0
    #: 类目 → 三态（`checked` / `state` / `reason` / `rows`）。新 15 类每一类都有自己的三态：
    #: 一个源读不到时只有那一类变 `unknown`，不许把整页拖成 0，也不许把 0 当成读数。
    class_state: dict[str, dict[str, Any]] = field(default_factory=dict)
    #: 类目 → 前 `_SAMPLE_CAP` 条明细（`{role, code, source, ref, ts, detail}`）。
    #: 页面"展开到每条的 source"靠它；计数与它无关（样本只为看一条长什么样）。
    samples: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    #: 类目 → `{first, last, this_run, earlier, no_ts}`（时间那一栏：首条 / 末条 /
    #: 这一趟几条 / 更早几条 / 没记时间的几条）。
    spans: dict[str, dict[str, Any]] = field(default_factory=dict)
    #: "这一趟"的边界（最后一处 `agent_run_start` 的 ts）。空串 = 边界读不到。
    run_boundary: str = ""
    checked: bool = False
    state: str = "unknown"
    reason: str = ""
    sources: dict[str, dict[str, Any]] = field(default_factory=dict)

    def count(self, role: str, category: str) -> int:
        """某角色在某错误类目上的条数。过程读数请用 `process_count`（传错类目会抛）。"""
        _error_category(category)
        return int(self.by_role.get(role, {}).get(category, 0))

    def category_total(self, category: str) -> int:
        """某错误类目的全角色合计。过程读数请用 `process_category_total`。"""
        _error_category(category)
        return sum(int(c.get(category, 0)) for c in self.by_role.values())

    def system_count(self, category: str) -> int:
        """某系统侧类目的条数（不进角色合计）。"""
        if category not in SYSTEM_CATEGORY_NAMES:
            raise ValueError(f"{category} 不是系统侧类目 —— 系统侧见 SYSTEM_CATEGORIES")
        return int(self.system.get(category, 0))

    def state_category_total(self, category: str) -> int:
        """某状态读数类目的全角色合计（快照，不进任何总数）。"""
        if category not in STATE_CATEGORY_NAMES:
            raise ValueError(f"{category} 不是状态读数类目 —— 见 STATE_CATEGORIES")
        return sum(int(c.get(category, 0)) for c in self.state_readings.values())

    def process_count(self, role: str, category: str) -> int:
        """某角色在某过程读数类目上的条数（不计错的那些读数走这一格）。"""
        return int(self.process.get(role, {}).get(category, 0))

    def process_category_total(self, category: str) -> int:
        """某过程读数类目的全角色合计。

        刻意不给"过程读数总计"：两个读数的单位不同（步 / 条），加起来没有意义 ——
        一个"38"既可能是 38 步也可能是 38 条，那种数字不该存在。
        """
        return sum(int(c.get(category, 0)) for c in self.process.values())

    def categories(self) -> dict[str, int]:
        """错误类目 → 全角色合计（按 `ERROR_CATEGORIES` 的顺序，只留非 0 的）。"""
        out: dict[str, int] = {}
        for cat, _why in ERROR_CATEGORIES:
            n = self.category_total(cat)
            if n:
                out[cat] = n
        return out

    def true_error_categories(self) -> dict[str, int]:
        """真错误类目 → 全角色合计（`ERROR_CATEGORIES` 去掉 `TRIAL_CATEGORIES`，只留非 0）。

        与 `categories()` 的关系：后者是"错误动作计数"的全集（含模型试错）；这一格是
        错误面默认要给人看的那一批。两者都不改 `total` —— 差别只在呈现分档
        （模块 docstring 的"受控拒绝是模型试错"那一节）。
        """
        return {cat: n for cat, n in self.categories().items()
                if cat not in TRIAL_CATEGORY_NAMES}

    def trial_categories(self) -> dict[str, int]:
        """模型试错类目 → 全角色合计（按 `TRIAL_CATEGORIES` 的顺序，只留非 0）。

        它们不进 `total` 之外的任何新数：这一格只是把"错误动作"里属于试错的那一批
        单独摊开，让页面折起来时仍报得出"另有 N 条试错读数"。
        """
        out: dict[str, int] = {}
        for cat, _why in TRIAL_CATEGORIES:
            n = self.category_total(cat)
            if n:
                out[cat] = n
        return out

    def system_categories(self) -> dict[str, int]:
        """系统侧类目 → 条数（按 `SYSTEM_CATEGORIES` 的顺序，只留非 0 的）。"""
        return {cat: int(self.system.get(cat, 0)) for cat, _why in SYSTEM_CATEGORIES
                if int(self.system.get(cat, 0))}

    def state_categories(self) -> dict[str, int]:
        """状态读数类目 → 条数（按 `STATE_CATEGORIES` 的顺序，只留非 0 的）。"""
        out: dict[str, int] = {}
        for cat, _why in STATE_CATEGORIES:
            n = self.state_category_total(cat)
            if n:
                out[cat] = n
        return out

    def process_categories(self) -> dict[str, int]:
        """过程读数类目 → 全角色合计（按 `PROCESS_CATEGORIES` 的顺序，只留非 0 的）。"""
        out: dict[str, int] = {}
        for cat, _why in PROCESS_CATEGORIES:
            n = self.process_category_total(cat)
            if n:
                out[cat] = n
        return out

    def by_class(self) -> list[dict[str, Any]]:
        """按类的一行一条（页面"按类"那一段与 CLI 都用这一份）。

        一条 = `{category, bucket, kind, count, meaning, state, checked, reason, by_role}`；
        现算预演那几类（`PREVIEW_CATEGORIES`）多一格 `computed: true` —— 它们的 `count`
        是"以此刻盘面看，现在收工会被几条拦"，不是"动作发生过几次"，所以不许与
        "发生次数"混排；这一格是网页与脚本分开它们的唯一机器可读标记（其它类不带这个键）。
        `bucket ∈ {error, system, state, process}` —— 页面上分栏、排序时也只在自己那一栏
        里排：把三种单位混在一个降序表里，第一条永远是单位最大的那个，读的人会以为它最严重。
        `kind` 是"错误面默认给不给看"的那一格：默认等于 `bucket`，角色侧里落进
        `TRIAL_CATEGORIES` 的写成 `trial`（模型试错，折叠）。页面只认这一格，不按类目名写死
        （口径见模块 docstring 的"受控拒绝是模型试错"那一节）。

        为什么计数为 0 的类目也出现（而 `categories()` 只留非 0）：这一页的价值是
        "一眼看出哪里在漏"，而"这一类这一趟 0 条"与"这一类根本没接上"必须分得开 ——
        前者是绿，后者是 `unknown`（`state` 那一格）。
        """
        meaning = dict(ALL_CATEGORIES)
        order = ("error", "system", "state", "process")
        rows: list[dict[str, Any]] = []
        for bucket, cats in (("error", ERROR_CATEGORIES), ("system", SYSTEM_CATEGORIES),
                             ("state", STATE_CATEGORIES), ("process", PROCESS_CATEGORIES)):
            for cat, _why in cats:
                if bucket == "system":
                    n = int(self.system.get(cat, 0))
                    per_role = {SYSTEM_ACTOR: n} if n else {}
                else:
                    cells = (self.by_role if bucket == "error"
                             else self.state_readings if bucket == "state"
                             else self.process)
                    per_role = {r: int(c.get(cat, 0)) for r, c in sorted(cells.items())
                                if int(c.get(cat, 0))}
                    n = sum(per_role.values())
                tri = dict(self.class_state.get(cat) or {})
                span = dict(self.spans.get(cat) or {})
                # 呈现分档：桶是"这个数是什么"，kind 是"错误面默认给不给看"。
                # 只有角色侧里落进 TRIAL_CATEGORIES 的那几类才改档；系统侧 / 状态读数 /
                # 过程读数各自保留桶名，页面据桶与 kind 一起画。
                kind = ("trial" if bucket == "error" and cat in TRIAL_CATEGORY_NAMES
                        else bucket)
                row: dict[str, Any] = {
                    "category": cat, "bucket": bucket, "kind": kind, "count": int(n),
                    "meaning": meaning.get(cat, ""), "by_role": per_role,
                    "checked": bool(tri.get("checked", self.checked)),
                    "state": str(tri.get("state") or ("checked" if self.checked
                                                      else "unknown")),
                    "reason": str(tri.get("reason") or ""),
                    "first_ts": str(span.get("first") or ""),
                    "last_ts": str(span.get("last") or ""),
                    "this_run": int(span.get("this_run") or 0),
                    "earlier": int(span.get("earlier") or 0),
                    "no_ts": int(span.get("no_ts") or 0),
                    "samples": [dict(s) for s in (self.samples.get(cat) or ())]}
                if cat in PREVIEW_CATEGORIES:
                    # 现算预演：不是"动作发生了 N 次"（见 PREVIEW_CATEGORIES 的注释）。
                    # 只给这一类加这一格：其它类连键都不带，脚本才能凭"键在不在"分档。
                    row["computed"] = True
                rows.append(row)
        rows.sort(key=lambda r: (order.index(str(r["bucket"])), -int(r["count"]),
                                 str(r["category"])))
        return rows

    def as_dict(self) -> dict[str, Any]:
        """机器可读形态（CLI 的 `--json` 直接印它）。

        `by_role` / `role_total` / `total` 只含角色侧错误类目；`process` / `process_by_role`
        是过程读数（拆分 / 转交办成 / 内容质量：证明被挑出缺陷）；`system` 是系统侧；
        `state_readings` 是状态读数（快照）。
        四组键刻意不合并：合并之后 `total` 又不等于"错误动作总数"了，而"角色侧 48 /
        系统侧 8 / 状态读数 13"这三个数本来就不该相加（模块 docstring 第二节）。
        """
        return {
            "by_role": {r: dict(sorted(c.items())) for r, c in sorted(self.by_role.items())},
            "role_total": dict(sorted(self.role_total.items())),
            "total": int(self.total),
            "system": dict(sorted(self.system.items())),
            "system_total": int(self.system_total),
            "state_readings": {r: dict(sorted(c.items()))
                               for r, c in sorted(self.state_readings.items())},
            "state_readings_total": int(self.state_readings_total),
            "process_by_role": {r: dict(sorted(c.items()))
                                for r, c in sorted(self.process.items())},
            "process": dict(self.process_categories()),
            "classes": self.by_class(),
            "class_state": {k: dict(v) for k, v in sorted(self.class_state.items())},
            "samples": {k: [dict(s) for s in v] for k, v in sorted(self.samples.items())},
            "spans": {k: dict(v) for k, v in sorted(self.spans.items())},
            "run_boundary": self.run_boundary,
            "checked": bool(self.checked),
            "state": self.state,
            "reason": self.reason,
            "sources": {k: dict(v) for k, v in self.sources.items()},
        }



# ---------------------------------------------------------------- 读盘（只读）


def _resolve_target(target: Any) -> tuple[Path, Any]:
    """`target` 可以是工作区根路径，也可以是 `Store`（用它自己的 `root`）。"""
    if hasattr(target, "read_events") and hasattr(target, "root"):
        root = Path(str(getattr(target, "root") or "."))
        return (root, target)
    return (Path(str(target)), None)


def _read_events(root: Path, store: Any) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """读事件流。返回（事件列表, 读数）。读不到 ⇒ 读数里 `checked=False` 且给出原因。"""
    reading: dict[str, Any] = {"checked": False, "events": 0, "bad_lines": 0,
                              "table": "tasks", "reason": ""}
    if store is not None:
        try:
            rows = [dict(e) for e in store.read_events()]
        except Exception as e:  # noqa: BLE001 读不到与"是 0 条"必须分得开
            reading["reason"] = f"事件流读不到（{type(e).__name__}: {e}）"
            return ([], reading)
        reading.update(checked=True, events=len(rows), reason="")
        return (rows, reading)

    path = root / "data" / "events.jsonl"
    if not root.exists() or not root.is_dir():
        reading["reason"] = f"工作区不存在：{root}"
        return ([], reading)
    if not path.exists():
        reading["reason"] = f"事件流不存在：{path}"
        return ([], reading)
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        reading["reason"] = f"事件流读不到（{type(e).__name__}: {e}）"
        return ([], reading)
    rows = []
    bad = 0
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            bad += 1
            continue
        if isinstance(obj, dict):
            rows.append(obj)
        else:
            bad += 1
    reading.update(checked=True, events=len(rows), bad_lines=bad,
                   reason="" if rows or not bad else "事件流每一行都读不明白")
    if not rows and bad:
        reading["checked"] = False
    return (rows, reading)


def _read_sessions(root: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """读会话记录 —— 转发 `sessions.read_all_sessions`（真身在那里）。

    这一支曾经是本文件里的第二份实现（自己 glob + splitlines + json.loads），与
    `sessions.read_session` 对"读不明白"各有一套判定 —— 同一份坏目录，一处说"坏行 3 条"、
    另一处说"文件读不出来"。现在只有 `sessions` 一处实现；本函数保留名字与返回形状，因为 `sources["sessions"]` 的那几个键
    是既有输出面的一部分（`readouts.errors_readout` 的 `data.sources` 逐字带着它们）。
    """
    return SS.read_all_sessions(root)


def _latest_task_rows(events: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """事件流里 `tasks` 表每个 `task_id` 的最后一行（后写覆盖先写）。"""
    latest: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for event in events:
        if str(event.get("table") or "") != "tasks":
            continue
        if str(event.get("op") or "") not in ("upsert", "append"):
            continue
        row = event.get("row")
        if not isinstance(row, Mapping):
            continue
        tid = str(row.get("task_id") or "")
        if not tid:
            continue
        if tid not in latest:
            order.append(tid)
        latest[tid] = dict(row)
        #: 事件自己的 `ts`（行上没有这一格）：样本的"什么时候"靠它。只加在副本上，
        #: 不进台账行、不写回任何地方。
        latest[tid].setdefault("_ts", str(event.get("ts") or ""))
    return [latest[tid] for tid in order]


def _role_name(value: Any) -> str:
    name = str(value or "").strip()
    return name or UNKNOWN_ROLE


def _known_role(value: Any) -> bool:
    name = str(value or "").strip()
    return bool(name) and (name in S.ROLES or name == S.CONDUCTOR_ROLE)


def _step_text(record: Mapping[str, Any]) -> str:
    """一条 `agent_step` 的拒信原话（可扫的那一段）。

    只取 `result.error` / `result.warn` / `result.problem` / `result.kind` 与记录自己的
    `problem`，不取 `payload`（理由见模块 docstring：模型"提到一个码"不等于"撞上那个码"）。

    受控拒绝补一档：`result.data` 里 `refusal_code` / `reason` 两格也进
    可扫段 —— 前提是这一条是受控拒绝形状（`ok=True` + `data.state=="refused"`，或
    `data.refusal_code` 非空）。理由：这两格是受控码 / 受控理由，不是模型自由文本
    （与 `table.describe` 把 schema 词表铺进 `data` 那一档严格分开：形状不对时 `data`
    一个字都不读）。

    2026-12-09：形状判定扩到五种码位（`_refusal_codes`），所以这里把所有受控码
    都拼进来（`refusal_codes` / `refused[0].code` / `refused` 字符串 / `refusal_reason`）。
    只拼码、不拼 `reason` 的自由文本 —— 码表匹配只该撞上码。
    """
    parts: list[str] = []
    problem = record.get("problem")
    if problem:
        parts.append(str(problem))
    result = record.get("result")
    if isinstance(result, Mapping):
        for key in ("error", "warn", "problem", "kind"):
            value = result.get(key)
            if value:
                parts.append(str(value))
        data = result.get("data")
        if isinstance(data, Mapping) and _controlled_refusal_shape(result):
            for key in ("refusal_code", "reason"):
                value = data.get(key)
                if value:
                    parts.append(str(value))
            parts.extend(_refusal_codes(data))
    elif isinstance(result, str):
        parts.append(result)
    return " ".join(parts)


def _record_detail(record: Mapping[str, Any]) -> str:
    """一条会话记录「那一句原话」（样本里人读的那一格）。

    为什么不能只读 `result.error`（2026-12-08 真机）：`shape="invalid"` 的 `agent_step`
    把原因写在 `result.problem` / `result.detail` 里（`result.error` 根本没有），
    而改前写成 `str(result.get("error"))` ⇒ `str(None)` 是字面量 `"None"`，它还是
    真值 ⇒ `or` 后面的回退永远走不到。于是 `unknown_tool` 那条样本只有 `"None"`，
    读的人看不出模型点了一个叫 `tool` 的函数。顺序：`result.error` >
    `result.detail` > `result.problem` > 记录自己的 `detail` / `problem` / `subject`
    （先人话、后码名；不读 `payload` / `data`：模型自由文本不算"撞上"）。
    """
    result = record.get("result")
    parts: list[str] = []
    if isinstance(result, Mapping):
        for key in ("error", "detail", "problem"):
            value = result.get(key)
            if value:
                parts.append(str(value))
        data = result.get("data")
        if isinstance(data, Mapping) and _controlled_refusal_shape(result):
            # 2026-12-09：受控拒绝的原话（`reason` / `why` / `refused[0].reason`）。
            # 改前这一格没有它，5 条受控拒绝的样本 `code="" detail=""` —— 读的人
            # 看得到"有一类被拒"，看不到"它当时在干什么"。
            original = _refusal_original_text(data)
            if original:
                parts.append(original)
    for key in ("detail", "problem", "subject"):
        value = record.get(key)
        if value:
            parts.append(str(value))
    return next((part for part in parts if part), "")


# ---------------------------------------------------------------- 核心函数


def _call_text(record: Mapping[str, Any]) -> str:
    """一条 `agent_step_call` 的可扫那段文字：只有它自己的结局原话（`outcome`）。

    刻意不拼工具名、不拼 `reason`、不拼条号：这段文字只回答"这一条为什么没执行"，
    拼进去的东西越多，撞上不相干的码的机会越大（"一条记录只算一次"那条纪律的前提）。
    """
    return str(record.get("outcome") or "")


def _is_split_step(record: Mapping[str, Any]) -> bool:
    """这一步是不是"被拆开的那一步"（结构判据，不读文案）。

    判据是 `agent_loop` 写进 `result` 的那个结构字段：`multi_call` = 这一条属于哪个回合、
    第几条、这一回合共几条（`stepdispatch.StepDispatch.provenance`）。取 `call_index == 0`
    的那一条 ⇒ 一个被拆分的回合正好记一次。

    为什么不按 `result.warn` 里那句"这一步给了 N 条调用，已按顺序逐条"数：三条理由逐条写在
    模块 docstring 的"拆分是能力，不是错"那一段（漏记 / 被错误原话抢先 / 与逐条结局重复）。
    判据 `tests/test_multi_call_is_a_capability_not_an_error.py` 的 d 把这一处打桩成
    "没拆分" ⇒ a 必红（证明 a 数的就是这件事，不是别的什么）。
    """
    result = record.get("result")
    if not isinstance(result, Mapping):
        return False
    batch = result.get("multi_call")
    if not isinstance(batch, Mapping):
        return False
    try:
        return int(batch.get("call_index", -1)) == 0
    except (TypeError, ValueError):
        return False


# ---------------------------------------------------------------- 辅助源（只读）
#
# 扩面新加的四个目录 + 两个只取一格的源。每个都是独立的读函数：
# `test_stats_all_reads_disk_once` 数的是 `_read_events` / `_read_sessions` 那两个口，
# 所以这里不会把那条判据带动；而 `readouts` 每条读数只调一次 `_read_aux`。


def _read_jsonl_dir(root: Path, sub: str, pattern: str = "*.jsonl",
                    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """读 `<root>/<sub>/<pattern>` 下的 jsonl（坏行单独计数，不静默跳过）。

    目录不存在 ⇒ `checked=True` + 0 条（"这个工作区没有这一类记录"是正常形态，
    与 `sessions` 那一支同一条口径）；目录在而每一行都读不明白 ⇒ `checked=False`。
    """
    reading: dict[str, Any] = {"checked": True, "dir": sub, "files": 0, "records": 0,
                               "bad_lines": 0, "reason": ""}
    folder = root / sub
    if not folder.is_dir():
        return ([], reading)
    rows: list[dict[str, Any]] = []
    bad = 0
    files = 0
    for path in sorted(folder.glob(pattern)):
        if not path.is_file():
            continue
        files += 1
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            bad += 1
            continue
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                bad += 1
                continue
            if isinstance(obj, dict):
                obj["_file"] = path.name
                rows.append(obj)
            else:
                bad += 1
    reading.update(files=files, records=len(rows), bad_lines=bad)
    if not rows and bad:
        reading["checked"] = False
        reading["reason"] = f"{sub} 里每一行都读不明白（{bad} 行）"
    return (rows, reading)


def _read_json_table(root: Path, rel: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """读一张表文件（`data/<表>.json`）的行。形状是 `{"schema_version":…, "rows":[…]}`。

    只给"取一格"的用途（`statements` 的 `proof_authors`）：读不出来 ⇒ `checked=False`，
    调用方把归属记成 `（未记作者）`，不猜一个角色。
    """
    reading: dict[str, Any] = {"checked": True, "path": rel, "records": 0,
                               "bad_lines": 0, "reason": ""}
    path = root / rel
    if not path.is_file():
        return ([], reading)
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
        reading.update(checked=False, reason=f"{rel} 读不出来（{type(e).__name__}: {e}）")
        return ([], reading)
    rows = doc.get("rows") if isinstance(doc, Mapping) else None
    if isinstance(rows, Mapping):
        rows = list(rows.values())
    if not isinstance(rows, list):
        reading.update(checked=False, reason=f"{rel} 里没有 rows 列表")
        return ([], reading)
    good = [dict(r) for r in rows if isinstance(r, Mapping)]
    reading.update(records=len(good), bad_lines=len(rows) - len(good))
    return (good, reading)


#: 停机流水的两处落盘（2026-12-09）：用户 `/stop` 与父叫停是两件事，落在两个文件。
#: 改前只读第一处，而真机那一趟 `runs/stop-history.jsonl` 根本不存在 —— 5 条
#: `cancelled` 的解释全在 `runs/interrupts/interrupt-history.jsonl`，读数却把它们记成
#: `cancelled_unexplained=5`。两处一起读、逐条认 target，才算读对源。
_STOP_HISTORY_PATHS: tuple[tuple[str, str], ...] = (
    ("runs/stop-history.jsonl", "stop-history"),
    ("runs/interrupts/interrupt-history.jsonl", "interrupt-history"),
)


def _ts_seconds(when: str) -> float | None:
    """ISO 时间戳 → 秒；读不出来 ⇒ None（不猜一个 0，那会把"没时间"当成 1970）。"""
    try:
        return datetime.fromisoformat(when).timestamp()
    except (TypeError, ValueError):
        return None


#: 同一条受控拒在会话与秘书台账两处落盘时，两边的时刻可能差 1 秒（真机实测
#: `23:36:13` vs `23:36:12`）。去重窗口按 10 秒：足够吸收落盘耗时，又远小于
#: 同一个人对同一份稿连送两次的间隔（真机最小重送间隔 > 1 分钟）。
_REFUSAL_DEDUPE_SECONDS = 10.0


#: 外层路由结局码的前缀 / 后缀：`routed_to_backstop.<兜底方>_refused` 是
#: "兜底方拒了这一笔"的外层写法。它和内层受控码（`empty_statement` 一类）说的是
#: 同一件事，所以跨源配对不能拿码相等当主键。
_ROUTED_REFUSAL_PREFIX = "routed_to_backstop."
_ROUTED_REFUSAL_SUFFIX = "_refused"


def _is_routed_refusal_code(code: str) -> bool:
    """这一格码是不是"兜底方拒了这一笔"的外层结局码。"""
    text = str(code or "")
    return text.startswith(_ROUTED_REFUSAL_PREFIX) and text.endswith(_ROUTED_REFUSAL_SUFFIX)


def _refusal_target(source: Mapping[str, Any] | None) -> str:
    """这一笔受控拒指向的对象（跨源配对的第三个主键）。

    只读结构字段，不读自由文本。会话那侧从 `result.data` 取（`requested_id` /
    `statement_id` / 行里的 `id`）；秘书台账那侧从行本身取（`statement_id` /
    `stmt_id` / `manuscript`）。两处都取不到 ⇒ 空串：这时时间窗是唯一的配对信号，
    空串不参与"不同"判定，否则旧盘上没记对象的历史行会一条都配不上。
    """
    if not isinstance(source, Mapping):
        return ""
    for key in ("requested_id", "statement_id", "stmt_id", "manuscript", "id"):
        value = source.get(key)
        if value:
            return str(value)
    row = source.get("row")
    if isinstance(row, Mapping):
        for key in ("statement_id", "stmt_id", "id"):
            value = row.get(key)
            if value:
                return str(value)
    return ""


def _same_refusal_moment(got: float | None, when: str, old_when: str) -> bool:
    """两个时刻是不是"同一次落盘"（逐字相同，或差在去重窗口内）。"""
    if when and when == old_when:
        return True
    old = _ts_seconds(old_when)
    return got is not None and old is not None and abs(got - old) <= _REFUSAL_DEDUPE_SECONDS


def _same_refusal_event(task_id: str, code: str, when: str,
                        counted: Iterable[tuple[str, ...]], *,
                        target: str = "") -> bool:
    """这一笔受控拒绝是不是已经在会话侧计过（跨"外层码 / 内层码"配对）。

    同一笔受控拒在两处落盘时码不同：会话侧是 `routed_to_backstop.<兜底方>_refused`，
    秘书台账是兜底方自己的受控码。所以判据分两档：

    - 同码：任务 + 时间窗（老口径，逐字保留）；
    - 异码：仅当一侧是外层路由拒码、另一侧不是，且任务 + 时间窗吻合时配对；
      目标对象两侧都读得到且不同 ⇒ 不是同一笔（防止同任务、同窗口里的两笔误合并）。

    会话侧先读、秘书台账后读，所以被配对的那一条总是"后到的内层码"；这里两侧都试，
    不依赖调用顺序。
    """
    if not task_id or not code:
        return False
    got = _ts_seconds(when)
    for entry in counted:
        old_tid, old_code, old_when = entry[0], entry[1], entry[2]
        old_target = str(entry[3]) if len(entry) > 3 else ""
        if old_tid != task_id:
            continue
        if old_code == code:
            if _same_refusal_moment(got, when, old_when):
                return True
            continue
        if _is_routed_refusal_code(old_code) == _is_routed_refusal_code(code):
            continue
        if not _same_refusal_moment(got, when, old_when):
            continue
        if old_target and target and old_target != target:
            continue
        return True
    return False


def _read_stop_history(root: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """读停机流水（两处：用户叫停 + 父叫停）。

    没有文件 ⇒ 0 条，不是"读不到"（这个工作区没有停机记录是正常形态）；
    文件在却读不出来 ⇒ `checked=False`（三态纪律）。
    每行打一个 `_source` 标记，调用方据此区分"用户叫停"与"父叫停"。
    """
    reading: dict[str, Any] = {"checked": True, "path": "runs/stop-history.jsonl",
                               "paths": [rel for rel, _s in _STOP_HISTORY_PATHS],
                               "records": 0, "bad_lines": 0, "by_user": 0,
                               "interrupted_by_parent": 0, "unexplained": 0,
                               "reason": ""}
    rows: list[dict[str, Any]] = []
    bad = 0
    for rel, source in _STOP_HISTORY_PATHS:
        path = root / rel
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as e:
            reading.update(checked=False,
                           reason=f"停机流水读不出来（{type(e).__name__}: {e}）")
            continue
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                bad += 1
                continue
            if isinstance(obj, dict):
                obj["_source"] = source
                rows.append(obj)
            else:
                bad += 1
    by_user = sum(1 for r in rows
                  if str(r.get("by") or "") == "user"
                  and str(r.get("_source") or "") != "interrupt-history")
    interrupted = sum(1 for r in rows
                      if str(r.get("level") or "") == "interrupted_by_parent"
                      or str(r.get("_source") or "") == "interrupt-history")
    reading.update(records=len(rows), bad_lines=bad, by_user=by_user,
                   interrupted_by_parent=interrupted)
    return (rows, reading)


#: 运行日志的显式入口：指出工作区之外的那一份启动日志在哪。
#:
#: 为什么要有它：`[store 错误]` 是整趟崩掉的唯一落点，而启动日志常被启动器重定向到
#: 工作区之外（真机 2026-12-08 那一趟在 `agentflow/temp/myresearch/run.log`）。只认
#: 工作区根会让"崩了"与"没有日志"在读数上同形 —— 而三态纪律要求 0 必须是"查过了、没有"。
RUN_LOG_ENV = "AGENTFLOW_RUN_LOG"


def run_log_path(root: Path) -> tuple[Path, str]:
    """解析运行日志路径 ⇒ `(路径, 来源)`；来源 ∈ `{"env", "workspace"}`。

    绝对路径原样用；相对路径按当前目录（启动器自己 cwd）解析。
    没给变量 / 给了空白 ⇒ 工作区根的 `run.log`（缺省口径不变，不向上级目录找）。
    """
    raw = (os.environ.get(RUN_LOG_ENV) or "").strip()
    if raw:
        path = Path(raw).expanduser()
        if not path.is_absolute():
            path = Path.cwd() / path
        return (path, "env")
    return (Path(root) / "run.log", "workspace")


def _read_run_log(root: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """读运行日志（启动/崩溃日志）—— 路径由 `run_log_path` 决定。

    真机 2026-12-09 08:13 那一笔 `tasks.json` 原子替换 6 次失败、整趟 exit 2，
    而事件流 / 会话 / 台账三份读数都停在"正常收工"—— 唯一一条记录在 `run.log` 的
    `[store 错误]` 行。所以这一格必须被错误读数读到，否则"崩了"与"正常收工"在读数上
    同形（模块 docstring 三态纪律）。

    三态语义不变：那一份不存在（含 `AGENTFLOW_RUN_LOG` 指到不存在的路径）⇒ 0 条、
    `checked=True`（"没有启动日志"是正常形态，不是"读不到"）；文件在却读不出来 ⇒
    `checked=False`。只认两种行：
    - `[store 错误]` ⇒ 系统侧 `store_error`（`cli.main` 的唯一生产者）；
    - 含"受控拒"的行 ⇒ `controlled_refusal`（角色不明，记 `UNKNOWN_ROLE`，不猜）。

    `sources.run_log` 逐字记 `path` / `path_source` / `resolved`：读了哪一份必须可复算。
    """
    path, source = run_log_path(root)
    reading: dict[str, Any] = {"checked": True,
                               "path": (str(path) if source == "env" else "run.log"),
                               "path_source": source, "env_var": RUN_LOG_ENV,
                               "resolved": str(path),
                               "records": 0, "store_errors": 0, "controlled_refusals": 0,
                               "bad_lines": 0, "note": "", "reason": ""}
    if not path.is_file():
        if source == "env":
            reading["note"] = (f"{RUN_LOG_ENV} 指的那一份不存在 —— 按'没有启动日志'记 0 条"
                               "（三态仍是 checked；不是读不到）")
        return ([], reading)
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        reading.update(checked=False,
                       reason=f"run.log 读不出来（{path}；{type(e).__name__}: {e}）")
        return ([], reading)
    rows: list[dict[str, Any]] = []
    store_errors = 0
    controlled = 0
    for index, line in enumerate(text.splitlines(), 1):
        if "[store 错误]" in line:
            store_errors += 1
            rows.append({"kind": "store_error", "detail": line.strip(),
                         "_file": "run.log", "_line": index, "at": ""})
        elif "受控拒" in line:
            controlled += 1
            rows.append({"kind": "controlled_refusal", "detail": line.strip(),
                         "_file": "run.log", "_line": index, "at": ""})
    reading.update(records=len(rows), store_errors=store_errors,
                   controlled_refusals=controlled, reason="")
    return (rows, reading)


def _read_closing(root: Path) -> dict[str, Any]:
    """现算收工门（`closing.check_closing`）—— 与 Acceptance 页同一处，不另算一份。

    三态：没有 `out/` ⇒ `not_applicable`（这个工作区还没有可交的东西，收工门没有对象）；
    算不出来 ⇒ `unknown`（不是"没有 blocker"）。这一支是本模块唯一"现算"的源，也是唯一
    可能慢的；所以它只读一次、只给 `closing_blocker` 一类用。
    """
    reading: dict[str, Any] = {"checked": False, "state": "unknown", "reason": "",
                               "blockers": [], "status": {}, "machine_pass": False,
                               "can_close": None, "can_close_reason": "",
                               "closing_verdict": None, "source": "closing.check_closing"}
    if not (root / "out").is_dir():
        reading.update(checked=True, state="not_applicable",
                       reason="这个工作区没有 out/ ⇒ 收工门没有对象（不是'通过了'）")
        return reading
    try:
        from . import closing as CL
        from .store import Store

        # 必须绝对路径：`check_closing` 按 store 的 root 解析 `data/` 与 `statements`，
        # 给一个相对路径会让它读不到表，多出一条 blocker
        # `statements_unsigned_without_v_or_abandon`。读数会因此
        # 静默变成"另一个工作区"的结论，所以这里显式 resolve。
        store = Store(Path(root).resolve())
        rep = CL.check_closing(store, project_dir=".", report_path="out/report/REPORT.md")
    except Exception as e:  # noqa: BLE001 读不出来与"没有 blocker"必须分得开
        reading.update(reason=f"收工门算不出来（{type(e).__name__}: {e}）")
        return reading
    blockers = []
    for one in (getattr(rep, "blockers", None) or ()):
        code = str(getattr(one, "code", "") or "")
        check = str(getattr(one, "check", "") or "")
        level = str(getattr(one, "level", "") or "")
        blockers.append({"code": code, "check": check, "level": level})
    reading.update(checked=True, state="checked", reason="", blockers=blockers,
                   status={str(k): str(v) for k, v in (getattr(rep, "status", None) or {}).items()},
                   machine_pass=bool(getattr(rep, "machine_pass", False)),
                   can_close=getattr(rep, "can_close", None),
                   can_close_reason=str(getattr(rep, "can_close_reason", "") or ""),
                   # 一份权威结论（ROOTGATE-②）：错误动作页也要能读到"为什么不算完成"。
                   closing_verdict=dict(getattr(rep, "verdict", {}) or {}))
    return reading


def _read_aux(root: Path) -> dict[str, Any]:
    """一次读完扩面要用的全部辅助源，供 `error_action_stats_from` 用。

    为什么单列一个函数（而不塞进 `readouts.scan`）：这四个源只有错误动作读数要，
    塞进共用扫描会让 `flow` / `cost` / `gates` 白读它们；而"每条读数自己读一遍"
    又会把同目录读多次。单列一次是这两头之间的那个点（父裁第 ② 条）。

    返回的每个源都是 `{"rows" 或 "reading"}` 形状；`reading` 逐源带 `checked` / `reason`，
    于是"这一类没查成"能落到具体那一类上，不把整页拖成 0。
    """
    verifications, ver_reading = _read_jsonl_dir(root, "verifications")
    refusals, ref_reading = _read_jsonl_dir(root, "out/roster/refusals")
    secretary, sec_reading = _read_jsonl_dir(root, "out/secretary")
    sys_readings, sys_reading = _read_jsonl_dir(root, "out/sysguard")
    roster_rows, roster_reading = _read_jsonl_dir(root, "out/roster")
    statements, st_reading = _read_json_table(root, "data/statements.json")
    stop_rows, stop_reading = _read_stop_history(root)
    run_log_rows, run_log_reading = _read_run_log(root)
    closing_reading = _read_closing(root)

    # 名册折叠：`*-index.jsonl` 是 append-only 流水（bind / retire），不是状态 ——
    # 直接数会把"B1 重开 10 次"读成"10 个重名"。折叠口径与 `secretary.child_counts` 一致。
    #
    # 只折 `-index.jsonl`：主册（`<owner>.jsonl`）与索引记的是同一批名字（`add` 与 `bind`
    # 一一对应），两份一起折会让每个名字都变成"同名多开"的假数。
    live: dict[str, dict[str, list[str]]] = {}
    repaired: list[dict[str, Any]] = []
    for row in roster_rows:
        if not str(row.get("_file") or "").endswith("-index.jsonl"):
            if row.get("repaired"):
                repaired.append(row)
            continue
        name = str(row.get("name") or "")
        owner = str(row.get("owner") or "")
        if not name or not owner:
            continue
        slot = live.setdefault(owner, {})
        if str(row.get("kind") or "") == "retire":
            slot.pop(name, None)
        else:
            slot.setdefault(name, []).append(str(row.get("task_id") or ""))
    collisions = {f"{owner}:{name}": len(ids)
                  for owner, names in live.items() for name, ids in names.items() if len(ids) > 1}
    # 会话文件名（只 glob 名字，不读内容）：样本的 `source` 要指到具体哪个文件，
    # 而 `sessions.read_all_sessions` 刻意不回文件名（它是"记录"不是"文件"）。
    sess_folder = root / "sessions"
    session_names = (sorted(p.name for p in sess_folder.glob("*.jsonl") if p.is_file())
                     if sess_folder.is_dir() else [])
    roster_reading = dict(roster_reading)
    roster_reading.update(
        children_unretired=sum(len(names) for names in live.values()),
        name_collisions=len(collisions),
        collisions=dict(sorted(collisions.items())),
        repaired=len(repaired),
    )

    return {
        "verifications": {"rows": verifications, "reading": ver_reading},
        # 名册这一格只带它自己的行；拒绝流水单列成 `roster_refusals`（下一行）。
        # 拒绝流水的 `refusals` 不许再塞进名册那一格一次 ⇒ 同一个量
        # 两个裸键名（三义那条判据点名要治的形态）。读侧只走 `roster_refusals`。
        "roster": {"rows": roster_rows, "repaired": repaired, "reading": roster_reading},
        "roster_refusals": {"rows": refusals, "reading": ref_reading},
        "secretary": {"rows": secretary, "reading": sec_reading},
        "write_readings": {"rows": sys_readings, "reading": sys_reading},
        "statements": {"rows": statements, "reading": st_reading},
        "stop_history": {"rows": stop_rows, "reading": stop_reading},
        "run_log": {"rows": run_log_rows, "reading": run_log_reading},
        "session_files": {"rows": [], "reading": {"checked": True, "names": session_names,
                                                  "reason": ""}},
        "closing": {"rows": [], "reading": closing_reading},
    }


def _no_aux(reason: str) -> dict[str, Any]:
    """没传辅助源时的替身：每个源都 `checked=False`，理由是同一句。

    为什么是 `unknown` 而不是空：这四个源里藏着 7 个类目。把它们折成 0 会让
    "这一类这一趟没有"与"这一类根本没查"长得一模一样（三态纪律）。
    """
    reading = {"checked": False, "reason": reason}
    return {name: {"rows": [], "reading": dict(reading)}
            for name in ("verifications", "roster", "roster_refusals", "secretary",
                         "write_readings", "statements", "stop_history", "run_log",
                         "closing")}


#: 工具层拒因的族表（`(类目, 认得它的原话)`）。顺序即优先级：同一段文字同时命中两族时
#: 上面那族赢（例如"实验参数在跑脚本之前就不合格"只归 `experiment_refused`）。
#: 每一族的原话都在源码里逐条 grep 过（见 `CODE_TABLE` 的出处列）。
_TOOL_REFUSAL_FAMILIES: tuple[tuple[str, tuple[str, ...]], ...] = (
    # 2026-12-08 补两条旧拒信的原话（这一族在真机 `my-research-1` 之后加的）：
    # 那之前的跑前拒信只带 `实验执行失败（…）`，相位没写出来，于是 5 条一次脚本都
    # 没跑的拒信落进了 `experiment_failed`。这两句是跑前拒里唯一无歧义的两档
    # （`certificate` 与 `method` 的组合在起子进程之前判；`脚本不存在：` 只在
    # `agent_e/run_experiment.py::_before_run` 产出），补进来之后历史读数也读得对，
    # 而新拒信带 `跑脚本之前就拒`、本来就被第一条 needle 收住。
    ("experiment_refused", ("跑脚本之前", "certificate / search_bound 只对穷举",
                            "脚本不存在：")),
    ("experiment_failed", ("实验执行失败",)),
    ("tool_refused_reserved", ("框架渲染的产物",)),
    ("tool_refused_edit_window", ("单次定点替换上限", "old_string 在")),
    ("reply_shape_rejected", ("一次只能说一件事", "攻坚计划被拒绝")),
    ("tool_refused_path", ("文件不存在：", "路径不存在：", "是目录（要列出内容请用",
                           "没有全文路径")),
    ("external_unavailable", ("ProviderError",)),
    # 2026-12-09（真机 97 条）：对着不存在的列投影。原话 `{table} 没有字段 [...]；可投影
    # 的字段：…` —— 它是"参数/模式不成立"那一族（改法就在拒信里），不是"路径不对"。
    ("param_invalid", ("没有字段",)),
    # 2026-12-09：秘书前置闸（送审 / 收稿）的受控拒也写进 `result.error`，与 `data` 里
    # 那条同源。归 `controlled_refusal`：它有受控码、是秘书按理由拒的，不是模型交的
    # 东西形状坏。同一件事的另两条落法（`data.refusal_codes` / `data.refused[0].code`）
    # 由 `_controlled_refusal_shape` 认。
    ("controlled_refusal", ("statement_scope_fault_unamended",)),
)


def _reply_shape_family(result: Mapping[str, Any]) -> tuple[str, str] | None:
    """一步 `shape="invalid"` 里"这次回话的形状不成立"的那一档：`(码, 类目)` 或 None。

    读 `result.problem` / `result.error` / `result.detail` 三格 —— 形状被拒的原话在
    `problem` 里（`agent_loop` 把它当成"这一步是什么形状"的理由），与 `ok=False` 那一族
    走的是不同字段，所以不能共用 `_tool_refusal_family`。
    """
    text = " ".join(str(result.get(k) or "") for k in ("problem", "error", "detail"))
    for needle in ("一次只能说一件事", "攻坚计划被拒绝"):
        if needle in text:
            return (needle, "reply_shape_rejected")
    return None


def _tool_refusal_family(result: Mapping[str, Any]) -> tuple[str, str] | None:
    """一条 `ok=False` 的工具结果属于哪一族：`(码, 类目)`；认不出 ⇒ None。

    只读 `result.error` 与 `result.detail`，不读 `warn`：`warn` 里的多调用汇总逐条
    复述"第 2 条 fs.read 被拒：. 是目录"，读它会把一次被拒的调用数成两次（D-65 那条纪律
    的反面）。也不读 `result.data`：那里是工具输出，`table.describe` 打印的 schema 里
    满地都是 `item_state` 这种词。
    """
    text = " ".join(str(result.get(k) or "") for k in ("error", "detail"))
    if not text.strip():
        return None
    for category, needles in _TOOL_REFUSAL_FAMILIES:
        for needle in needles:
            if needle in text:
                return (needle, category)
    return None


def _refusal_codes(data: Mapping[str, Any]) -> tuple[str, ...]:
    """`result.data` 里那一笔受控拒绝的码（同一件事有五种落法，逐个认）。

    真机盘上的五种（2026-12-09 逐条核过）：

    - `data.refusal_code`（单数键，最早的一种）；
    - `data.refusal_codes`（列表：`conductor.ack` 的逐条 `not_yours` 等）；
    - `data.refused[0].code`（列表里的 dict：`conductor.void_items` 等）；
    - `data.refused`（字符串：`own.ingest_manuscript` 这一族把码直接写在里面）；
    - `data.refusal_reason`（`table.update` / `own.register_statement` 的 `meta` 码）。

    五种都是结构字段，不是模型自由文本；所以这里只读键、不猜类目。返回按出现
    顺序去重 —— 列表里同一条码重复两次也只算一个（"一条记录只算一次"那条纪律的前置）。
    """
    found: list[str] = []

    def _add(value: Any) -> None:
        code = str(value or "").strip()
        if code and code not in found:
            found.append(code)

    _add(data.get("refusal_code"))
    many = data.get("refusal_codes")
    if isinstance(many, (list, tuple)):
        for one in many:
            _add(one if not isinstance(one, Mapping) else one.get("code"))
    refused = data.get("refused")
    if isinstance(refused, (list, tuple)):
        for one in refused:
            if isinstance(one, Mapping):
                _add(one.get("code"))
    else:
        _add(refused)
    _add(data.get("refusal_reason"))
    return tuple(found)


def _refusal_original_text(data: Mapping[str, Any]) -> str:
    """一笔受控拒绝的原话（样本 `detail` 那一格）：`reason` / `why` / `refused[0].*`。

    为什么必须带上：改前设备只读了码，样本的 `detail` 全是空串 —— 读的人看得到一个码，
    看不到"它当时在干什么"。原话只在受控拒绝形状成立时才读（`_step_text` 不扫这段
    自由文本，见模块 docstring），所以不会把 `table.describe` 打印的词表读成拒因。
    """
    parts: list[str] = []
    for key in ("reason", "why"):
        value = data.get(key)
        if value:
            parts.append(str(value))
    refused = data.get("refused")
    if isinstance(refused, (list, tuple)):
        for one in refused:
            if isinstance(one, Mapping):
                for key in ("reason", "why"):
                    value = one.get(key)
                    if value:
                        parts.append(str(value))
    return " ".join(parts)


def _controlled_refusal_shape(result: Mapping[str, Any]) -> bool:
    """这一条结果是不是"工具层受控拒绝"（结构判据，不读文案）。

    形状（`conductor_tools._out` 那一族）：拒因写在 `data.state == "refused"` 或
    `_refusal_codes(data)` 任一非空里 —— 工具把"拒了"当成"成功"返回（`ok=True`），
    于是 `ok is False` 那条老路一条都数不到；也有一族（`own.ingest_manuscript` /
    `own.register_statement`）把 `ok=False` 与 `data.refused` / `data.refusal_reason`
    同时写出来，所以这里不要求 `ok is True`：形状看的是"拒因有没有结构落点"，
    不是"工具把 ok 写成什么"。
    """
    data = result.get("data")
    if not isinstance(data, Mapping):
        return False
    if str(data.get("state") or "") == "refused":
        return True
    return bool(_refusal_codes(data))


def _controlled_refusal_family(result: Mapping[str, Any]) -> tuple[str, str] | None:
    """一条受控拒绝属于哪一类：`(码, 类目)`；认不出形状 ⇒ None。

    - 有受控码：码表里登记了就用它登记的类目；没登记过 ⇒ `controlled_refusal`。
      为什么不是 `unclassified`：形状已经确认是受控拒绝（有码、有原话），只是这个码
      还没登记细类 —— 那是"读数没登记"，不是"认不出这件事"，把它留在 `unclassified`
      会让真机 56 条受控拒绝继续不存在（`unclassified` 不进任何一栏）。
      为什么不是 `tool_refused_controlled`：那个类目的语义是"只有状态、没有码"，
      码位留空是它的定义；有码的挤进去会让"码没登记"与"本来就没有码"折平。
    - 只有 `data.state == "refused"`、没有码 ⇒ `tool_refused_controlled`，码位留空。
    """
    if not _controlled_refusal_shape(result):
        return None
    data = result["data"]
    codes = _refusal_codes(data)
    if not codes:
        return ("", "tool_refused_controlled")
    code = codes[0]
    return (code, CODE_TO_CATEGORY.get(code) or "controlled_refusal")


def _role_of(value: Any) -> str:
    """从 `created_by` / `proof_authors` 这种"带前缀的角色名"里取角色。

    `secretary-B` → `B`；`B` → `B`；认不出 ⇒ 原样（由调用方决定记 `（未记作者）` 还是记它）。
    """
    name = str(value or "").strip()
    if not name:
        return ""
    if name in S.ROLES or name == S.CONDUCTOR_ROLE:
        return name
    tail = name.rsplit("-", 1)[-1].strip()
    if tail in S.ROLES or tail == S.CONDUCTOR_ROLE:
        return tail
    return name


def _author_of(row: Mapping[str, Any], authors: Mapping[str, str]) -> str:
    """一条 `verifications` 行的命题作者：`statements.proof_authors` → `created_by`。

    为什么不去看 `verifier`：那是 V。把"证明有毛病"记到 V 头上，等于让复核的人替写证明的
    人背锅 —— 而"一方的错不算到另一方头上"是这个模块钉的第一条。
    """
    sid = str(row.get("stmt_id") or row.get("statement_id") or "")
    if sid and sid in authors:
        return authors[sid]
    return UNKNOWN_AUTHOR


def error_action_stats(target: Any) -> ErrorStats:
    """按角色统计错误动作计数。`target` 可以是工作区根路径，也可以是 `Store`。

    纯读：不写库、不写盘、不建目录、不加锁（`Store.read_events` 本身只读文件；
    `closing.check_closing` 也只读，跑完工作区的 mtime 一个都没动）。
    三态见模块 docstring 第 3 条：读不到 ⇒ `checked=False` / `state="unknown"`，
    不把"没读到"折成 0。
    """
    root, store = _resolve_target(target)
    events, ev_reading = _read_events(root, store)
    records, ss_reading = _read_sessions(root)
    aux = _read_aux(root) if root.is_dir() else _no_aux(f"工作区不存在：{root}")
    return error_action_stats_from(events, ev_reading, records, ss_reading, aux=aux)


def error_action_stats_from(events: Iterable[Mapping[str, Any]] | None,
                            ev_reading: Mapping[str, Any] | None,
                            records: Iterable[Mapping[str, Any]] | None,
                            ss_reading: Mapping[str, Any] | None,
                            *,
                            aux: Mapping[str, Any] | None = None) -> ErrorStats:
    """同一份计数，但输入是已经读好的记录（不再读事件流与会话记录）。

    为什么要这一支：`stats all` 那四条读数各读一遍盘（`events.jsonl` 与
    `sessions/*.jsonl` 各被读、解析四遍）。`readouts` 把它自己那份扫描交给这里，计数口径仍然只有这一处 ——
    在这里复制一份分类逻辑就是第二套口径，而那正是 `readouts` 这一层存在的理由。

    `aux`（扩面）：新读的四个目录 + 两个只取一格的源，由
    `_read_aux(root)` 一次读好传进来。不传 ⇒ 那 7 个类目一律 `unknown`，不是 0
    （它们藏在辅助源里，"没查"与"没有"必须分得开）。`readouts.errors_readout` 传它；
    判据 `tests/test_stats_all_reads_disk_once.py` 拿同一夹具对拍两条路的 `as_dict()`。

    三态：三个 `*_reading` 原样带出去（`checked` / `reason` / `unreadable_files`），
    本函数不重判"读没读到"。两个 reading 会先复制成本地 dict，于是 `unclassified`
    那一格的累加不会写回调用方手里的那份扫描读数。
    """
    events = list(events or ())
    records = list(records or ())
    ev_reading: dict[str, Any] = dict(ev_reading or {})
    ss_reading: dict[str, Any] = dict(ss_reading or {})
    aux_in: Mapping[str, Any] = aux if isinstance(aux, Mapping) else _no_aux(
        "这条路径没传辅助源（只读了事件流与会话记录）⇒ 这一类的 7 个读数没查成")

    def _aux_rows(name: str) -> list[dict[str, Any]]:
        got = aux_in.get(name)
        rows = got.get("rows") if isinstance(got, Mapping) else None
        return [dict(r) for r in (rows or ()) if isinstance(r, Mapping)]

    def _aux_reading(name: str) -> dict[str, Any]:
        got = aux_in.get(name)
        reading = got.get("reading") if isinstance(got, Mapping) else None
        return dict(reading or {"checked": False, "reason": "这个源没读到"})

    counts: dict[str, dict[str, int]] = {}
    process: dict[str, dict[str, int]] = {}
    state: dict[str, dict[str, int]] = {}
    system: dict[str, int] = {}
    hits: dict[str, dict[str, int]] = {}
    #: 每一类的前 `_SAMPLE_CAP` 条明细：页面上"展开到每条的 source"靠它。
    #: 只留前 N 条是刻意的：这一栏是"点开看一条长什么样"，不是把台账搬进 JSON。
    samples: dict[str, list[dict[str, Any]]] = {}
    #: 结构判据认不出的那些：不猜一个类目，但必须看得见（与 `events.unclassified` 同族）。
    unclassified: dict[str, int] = {"tool": 0, "verdict": 0, "roster": 0, "secretary": 0}

    #: 当前这条记录的出处（`source` / `ref` / `ts` / `detail`）。每个循环在取到一条记录时
    #: 就地更新它，`_bump` 用它在"头 N 条"时留样本 —— 于是"每条样本的 source"只在一处拼，
    #: 不必在十几个 `_bump` 调用点各写一遍（那种写法一定会漏掉几处，而漏了没人看得出）。
    ctx: dict[str, str] = {"source": "", "ref": "", "ts": "", "detail": ""}
    #: 类目 → `{first, last, this_run, earlier, no_ts}`：时间那一栏的读数。
    #: "这一趟"的边界不是拍出来的一个数：`run_boundary` = 最后一处 `agent_run_start` 的 ts
    #: （这一趟从哪一刻起）。边界拿不到（没有 `agent_run_start`）⇒ 全部记 `earlier` 并把
    #: `run_boundary` 留空，页面上那一栏就显示"边界读不到"，不假装分了趟。
    spans: dict[str, dict[str, Any]] = {}
    run_boundary = ""
    for record in records:
        if str(record.get("kind") or "") != "agent_run_start":
            continue
        one = str(record.get("ts") or "")
        if one and one > run_boundary:
            run_boundary = one

    def _span(cat: str, when: str) -> None:
        slot = spans.setdefault(cat, {"first": "", "last": "", "this_run": 0,
                                      "earlier": 0, "no_ts": 0})
        if not when:
            slot["no_ts"] = int(slot["no_ts"]) + 1
            return
        if not slot["first"] or when < slot["first"]:
            slot["first"] = when
        if not slot["last"] or when > slot["last"]:
            slot["last"] = when
        key = "this_run" if run_boundary and when >= run_boundary else "earlier"
        slot[key] = int(slot[key]) + 1

    def _mark(role: str, code: str) -> None:
        seen = hits.setdefault(role, {})
        seen[code] = int(seen.get(code, 0)) + 1

    def _bump(role: str, code: str, cat: str, **where: str) -> None:
        """记一条命中。落哪个桶由类目决定，不由调用点决定。

        为什么把分桶放在这里：于是"过程读数 / 系统侧 / 状态读数"在结构上进不了
        `total` / `role_total` —— 任何一条路径把它们当错误记，它都会落进另一个桶。
        而不是靠每个调用点自己记得"这个不计错"（那种纪律一定会漏，而漏了不会有任何地方报错）。

        `source` / `ref` / `ts` / `detail` 是"这一条从哪来"的四个格子（页面展开用）：
        `source` 是文件（或现算入口），`ref` 是文件里的记录身份（`task_id` / `verification_id` /
        `seq`），`detail` 是那一句原话的截断。计数不受它们影响 —— 只在头 N 条时留样本。
        不传就用当前 `ctx`（每个循环在取到一条记录时就地更新它）。
        """
        where = {k: str(v) for k, v in where.items()}
        get = lambda name: where.get(name) or ctx.get(name, "")  # noqa: E731
        if cat in SYSTEM_CATEGORY_NAMES:
            system[cat] = int(system.get(cat, 0)) + 1
            _mark(SYSTEM_ACTOR, code)
            bucket_role = SYSTEM_ACTOR
        elif cat in STATE_CATEGORY_NAMES:
            cells = state.setdefault(role, {})
            cells[cat] = int(cells.get(cat, 0)) + 1
            _mark(role, code)
            bucket_role = role
        else:
            bucket = process if cat in PROCESS_CATEGORY_NAMES else counts
            cells = bucket.setdefault(role, {})
            cells[cat] = int(cells.get(cat, 0)) + 1
            _mark(role, code)
            bucket_role = role
        source, ref = get("source"), get("ref")
        _span(cat, get("ts"))
        if (source or ref) and len(samples.setdefault(cat, [])) < _SAMPLE_CAP:
            samples[cat].append({"role": bucket_role, "code": str(code),
                                 "source": source, "ref": ref,
                                 "ts": get("ts"), "detail": get("detail")[:160]})

    def _bump_system(code: str, cat: str) -> None:
        _bump(SYSTEM_ACTOR, code, cat)


    task_rows = _latest_task_rows(events)
    task_role: dict[str, str] = {}
    task_caller: dict[str, str] = {}
    for row in task_rows:
        tid = str(row.get("task_id") or "")
        if tid:
            task_role[tid] = str(row.get("role") or "")
            task_caller[tid] = str(row.get("called_by") or "")

    def _caller_or_actor(record: Mapping[str, Any], role: str) -> str:
        """送审 / 父退场那一档：能查到 `called_by` 就记它，查不到退回动作方。"""
        tid = str(record.get("task_id") or "")
        caller = task_caller.get(tid) or ""
        if _known_role(caller):
            return _role_name(caller)
        return role

    session_names = list(_aux_reading("session_files").get("names") or ())
    roster_reading = _aux_reading("roster")
    statements_reading = _aux_reading("statements")
    stop_reading = _aux_reading("stop_history")

    def _where(record: Mapping[str, Any]) -> tuple[str, str, str]:
        """一条会话记录的 `(source, ref, ts)`：页面展开时"去哪看这一条"。

        `source` 指到具体文件：记录自带 `sid` 就用它；否则这个工作区只有一个会话文件时
        用那个文件名；多个文件又没有 `sid` ⇒ 只给目录（不猜是哪一个 —— 猜错比指不到更坏）。
        `ref` 是记录身份（`kind#index`），配 `ts` 足以 `grep` 定位。
        """
        sid = str(record.get("sid") or "")
        name = f"{sid}.jsonl" if sid else (session_names[0] if len(session_names) == 1 else "")
        kind = str(record.get("kind") or "")
        idx = record.get("index")
        ref = f"{kind}#{idx}" if idx is not None else kind
        return (f"sessions/{name}" if name else "sessions/", ref,
                str(record.get("ts") or ""))

    stop_rows = _aux_rows("stop_history")
    stopped_by_user = any(str(r.get("by") or "") == "user" for r in stop_rows)
    #: 每一条 `cancelled` 的解释：`{task_id: 原话}`。两个来源 —— 用户 `/stop`
    #: 与父叫停（`interrupt-history` 的 `target_task_id`）。改前只读第一处，
    #: 而真机那一趟 `runs/stop-history.jsonl` 不存在，5 条解释全在第二处。
    cancel_explained: dict[str, str] = {}
    for one in stop_rows:
        tid = str(one.get("target_task_id") or one.get("task_id") or one.get("id") or "")
        if not tid:
            continue
        if (str(one.get("level") or "") == "interrupted_by_parent"
                or str(one.get("_source") or "") == "interrupt-history"):
            cancel_explained[tid] = (
                f"被父叫停（by={one.get('by') or ''}，父任务 {one.get('by_task_id') or ''}）")
        elif str(one.get("by") or "") == "user":
            cancel_explained[tid] = "用户叫停（stop-history 里有 by=user 的记录）"

    #: 会话侧已经计过的受控拒绝：`(task_id, 码, ts, 目标对象)`。秘书台账 / 命题形态
    #: 台账里同一件事会再落一条（真机 60 行里 9 行与会话里的步同源），所以两侧一起
    #: 读时必须配对去重；只按行数相加会把同一笔数两次。配对主键见
    #: :func:`_same_refusal_event`（任务 + 时间窗 + 目标对象，码只作辅助）。
    counted_refusals: list[tuple[str, str, str, str]] = []

    def _already_counted_refusal(task_id: str, code: str, when: str,
                                 *, target: str = "") -> bool:
        """这一笔受控拒绝是不是已经在会话侧计过（跨外层码 / 内层码配对）。"""
        return _same_refusal_event(task_id, code, when, counted_refusals, target=target)

    def _remember_refusal(record: Mapping[str, Any], code: str) -> None:
        tid = str(record.get("task_id") or "")
        when = str(record.get("ts") or "")
        if tid and code and when:
            result = record.get("result")
            data = result.get("data") if isinstance(result, Mapping) else None
            counted_refusals.append((tid, str(code), when, _refusal_target(data)))

    # ---- 事件流：tasks 行的被拒 / 没做成 / 板项 / 被叫停
    if ev_reading.get("checked"):
        board_items = 0
        board_open = 0
        for row in task_rows:
            ctx.update(source="data/events.jsonl", ref=str(row.get("task_id") or ""),
                       ts=str(row.get("_ts") or ""),
                       detail=str(row.get("detail") or ""))
            outcome = str(row.get("outcome") or "")
            if outcome in (_REFUSAL_OUTCOME, _FAILED_OUTCOME):
                found = primary_code(row.get("refusal_reason"), row.get("error"),
                                     row.get("detail"))
                if found is None:
                    # 被拒但理由码不在码表里（历史行 / 新码没登记）：不猜一个类目出来，
                    # 也不静默丢掉 —— 记进 `sources.events.unclassified`，人读的呈现里会点名。
                    # 这条纪律与"没读到不许折成 0"同族：没见过的东西不许编，但必须看得见。
                    if outcome == _REFUSAL_OUTCOME:
                        ev_reading["unclassified"] = int(
                            ev_reading.get("unclassified") or 0) + 1
                else:
                    code, cat = found
                    if code in CALLER_ATTRIBUTED_CODES and _known_role(row.get("called_by")):
                        role = _role_name(row.get("called_by"))
                    else:
                        role = _role_name(row.get("role"))
                    _bump(role, code, cat)
            elif outcome == _CUT_OFF_OUTCOME:
                # 父退场切割：孩子还在跑、父先退了 ⇒ 这一行由父的退场结算写成终态。
                # 记发起方（`called_by`）：活是它派出去的，它先走了。
                _bump(_caller_or_actor(row, _role_name(row.get("role"))),
                      "cut_off_by_parent", "child_cut_off")
            elif outcome == _CANCELLED_OUTCOME:
                # 叫停算不算错，先看停机流水（模块 docstring 第五节那条最容易改坏的格子）。
                # 逐条认 target：用户 /stop 与父叫停都算"有解释"（2026-12-09 起读
                # `runs/interrupts/interrupt-history.jsonl`）；只有两处都没有它才叫
                # `cancelled_unexplained`。
                tid = str(row.get("task_id") or "")
                why = cancel_explained.get(tid) or (
                    "用户叫停（stop-history 里有 by=user 的记录）"
                    if stopped_by_user and not cancel_explained else "")
                if why:
                    _bump(_role_name(row.get("role")), "cancelled", "task_stopped",
                          detail=why)
                else:
                    # 两处停机流水都没有它 ⇒ 不记错误，但要看得见：
                    # 记进 `sources.events.cancelled_unexplained`。
                    ev_reading["cancelled_unexplained"] = int(
                        ev_reading.get("cancelled_unexplained") or 0) + 1
            # ---- 板项（状态读数）：`item_state != done` 且不是停机通知
            if str(row.get("kind") or "") not in _BOARD_KINDS:
                continue
            board_items += 1
            if str(row.get("item_state") or "") == "done":
                continue
            board_open += 1
            detail = str(row.get("detail") or "").lstrip()
            if detail.startswith(_STOP_ITEM_PREFIXES):
                # 停机相关的那 4 条：它们是叫停的下游形态，不是"通知发了没人收口"。
                ev_reading["stop_items_open"] = int(ev_reading.get("stop_items_open") or 0) + 1
                continue
            _bump(_role_name(row.get("role")), "item_state", "item_not_acked")
        # 板项是快照：`tasks` 读不到时那个 0 也得说成"没查成"，所以单独一格的读数
        ev_reading["board_items"] = board_items
        ev_reading["board_open"] = board_open

    # ---- 会话记录：判据层的 problem、工具层的拒信、代唤请示
    if ss_reading.get("checked"):
        # 同一次失败在会话里落两条记录：`llm_call`（带网关原话）与它的 `agent_step`
        # （`shape="invalid"`，正文只有一句码名）。两处都数会把一次断网关数成两次 ——
        # 去重键取"同 ts + 同角色 + 同类目"：那是这两条记录共享的全部身份，
        # 并且只在这一格生效（不同失败照旧各算各的，见判据的反真空那一条）。
        counted_from_llm: set[tuple[str, str, str]] = set()
        for record in records:
            if str(record.get("kind") or "") != "llm_call":
                continue
            found = primary_code(record.get("problem"), record.get("detail"))
            if found is not None:
                counted_from_llm.add((str(record.get("ts") or ""),
                                      _role_name(record.get("role")), found[1]))
        for record in records:
            kind = str(record.get("kind") or "")
            role = _role_name(record.get("role"))
            src, ref, when = _where(record)
            ctx.update(source=src, ref=ref, ts=when,
                       detail=_record_detail(record))
            if kind == "llm_call":
                found = primary_code(record.get("problem"), record.get("detail"))
                if found is not None:
                    _bump(role, *found)
                continue
            if kind == "agent_step":
                # 这一段文字只数错误类目：多调用那一族不从这里数（`MULTI_CALL_CATEGORIES`）。
                # 理由：那句汇总（"这一步给了 N 条调用，已按顺序逐条…"）与"被拆分的步数"
                # 是同一件事，且它本身是逐条结局原话的拼串 —— 扫它会把同一件事数两遍。
                found = primary_code(_step_text(record))
                if found is not None and found[1] not in MULTI_CALL_CATEGORIES:
                    key = (str(record.get("ts") or ""), role, found[1])
                    if key in counted_from_llm:
                        # 同一次失败：`llm_call` 已经记过（它带着网关的原话）⇒ 不再计
                        counted_from_llm.discard(key)
                    else:
                        _bump(role, *found)
                        _remember_refusal(record, found[0])
                # ---- 结构判据：只在主码没认出任何类目时才走（于是老的六类逐条不变）
                if found is None:
                    result = record.get("result")
                    if isinstance(result, Mapping):
                        data = result.get("data")
                        if (isinstance(data, Mapping)
                                and str(data.get("kind") or "") == "statement_missing"):
                            # 没审成：命题还没登记就送审 ⇒ 记送审方（它是这次送审的发起方）
                            _bump(_caller_or_actor(record, role), "statement_missing",
                                  "verdict_missing")
                        elif _controlled_refusal_shape(result):
                            # 受控拒绝：工具把"拒了"写在 `data` 里（`ok` 位可能仍是 True，
                            # 也可能同时写 `ok=False`）。五种码位由 `_refusal_codes` 认；
                            # 有码但没登记细类 ⇒ `controlled_refusal`（不是 unclassified）；
                            # 只有 `state=="refused"` 没有码 ⇒ `tool_refused_controlled`。
                            family = _controlled_refusal_family(result)
                            if family is None:
                                unclassified["tool"] += 1
                            else:
                                _bump(role, *family)
                                _remember_refusal(record, family[0])
                        elif result.get("ok") is False:
                            if str(result.get("outcome") or "") == _CANCELLED_OUTCOME:
                                # 与 `tasks` 行那个 `cancelled` 是同一件事（召唤被叫停）：
                                # 只从台账数一次，这里不重计（去重对 ① 的另一半）。
                                pass
                            else:
                                family = _tool_refusal_family(result)
                                if family is None:
                                    # ok=False 但哪一族都不认 ⇒ 单列 `tool_refused_other`。
                                    # 改前记 `unclassified["tool"]`（不进任何一栏）：
                                    # 真机 229 条里绝大多数是"确实被拒了、只是族没登记"，
                                    # 留在那里等于合计少一头（模块 docstring 第二节）。
                                    _bump(role, "tool_refused_other", "tool_refused_other")
                                else:
                                    _bump(role, *family)
                                    _remember_refusal(record, family[0])
                        elif str(record.get("shape") or "") == "invalid":
                            # 形状被拒（"一次只能说一件事"）：原话在 `result.problem` 里，
                            # 与 ok=False 那一族不同字段，所以单独一支。
                            shape_family = _reply_shape_family(result)
                            if shape_family is None:
                                unclassified["verdict"] += 1
                            else:
                                _bump(role, *shape_family)
                # 拆分这件事的读数从结构字段取：一个被拆分的回合正好记一次。
                if _is_split_step(record):
                    _bump(role, "multi_call", "steps_split")
                continue
            if kind == "agent_step_call":
                # 逐条记录：一条一个结局，三档互斥。
                # 执行了 ⇒ 过程读数 `multi_call_executed_calls`（拆分生效的正读数）；
                # 没执行 ⇒ 按它自己的结局原话进三个真失败类目之一（`_call_text`）。
                # "一条记录只算一次"在这里成立：本记录只往一个桶里记一次。
                # 与 `agent_step` 不重叠：步只数 `ok=False` 那一步的结局，这里只数
                # `not_executed`（那一条在步上没有对应记录）。
                if not bool(record.get("not_executed")):
                    _bump(role, "agent_step_call", "multi_call_executed_calls")
                    continue
                found = primary_code(_call_text(record))
                if found is None or found[1] not in MULTI_CALL_CATEGORIES:
                    # 结局原话不在码表里（老记录 / 新理由没登记）：不猜，记进兜底那一档
                    # —— 它至少说明"这一条拆出来了但没执行成"，那是真的少做了一条。
                    found = ("not_executed", "multi_call_unexecuted")
                _bump(role, *found)
                continue
            if kind == "agent_message":
                subject = str(record.get("subject") or "")
                found = primary_code(subject)
                if found is not None and CODE_TO_CATEGORY.get(found[0]) == "relay_after_refusal":
                    _bump(_role_name(record.get("from")), *found)
                continue

    # ---- 校验台账：V 判「有毛病」/ 有未解决 error ⇒ 记命题作者
    ver_reading = _aux_reading("verifications")
    if ver_reading.get("checked"):
        st_rows = _aux_rows("statements")
        authors: dict[str, str] = {}
        for row in st_rows:
            sid = str(row.get("stmt_id") or "")
            if not sid:
                continue
            who = row.get("proof_authors")
            first = ""
            if isinstance(who, (list, tuple)) and who:
                first = str(who[0] or "")
            elif isinstance(who, str):
                first = who
            name = _role_of(first) or _role_of(row.get("created_by"))
            if name:
                authors[sid] = name
        for row in _aux_rows("verifications"):
            sid = str(row.get("stmt_id") or row.get("statement_id") or "")
            ctx.update(source=f"verifications/{sid}.jsonl" if sid else "verifications/",
                       ref=str(row.get("verification_id") or ""),
                       ts=str(row.get("at") or ""),
                       detail=str(row.get("why") or row.get("defect_step") or ""))
            verdict = str(row.get("verdict") or "")
            unresolved = int(row.get("unresolved_errors") or 0)
            if verdict != "有毛病" and unresolved <= 0:
                continue
            _bump(_author_of(row, authors), "有毛病", "proof_defect_found")

    # ---- 名册写口拒绝：记"要这个名字的那一方"
    ref_reading = _aux_reading("roster_refusals")
    if ref_reading.get("checked"):
        renamed = 0
        for row in _aux_rows("roster_refusals"):
            owner = str(row.get("owner") or "")
            ctx.update(source=f"out/roster/refusals/{row.get('_file') or ''}",
                       ref=f"{owner}#{row.get('seq')}", ts=str(row.get("at") or ""),
                       detail=str(row.get("problem") or ""))
            role = _role_of(task_role.get(owner) or "")
            if not role:
                unclassified["roster"] += 1
                role = UNKNOWN_ROLE
            renamed_to = str(row.get("renamed_to") or "")
            if renamed_to:
                # 2026-12-09 业主新裁定：派子撞名时就地更名、派活照常成立。写侧
                # 仍会落一条 `kind=refused` 的流水（它记的是"这个名字被占过"），
                # 但这次派活并没有失败 —— 记过程读数 `roster_repaired`（自愈成功），
                # 不计进 `roster_write_refused`。改前这一行会多报一条"派活没成立"。
                renamed += 1
                _bump(role, "renamed_to", "roster_repaired")
                continue
            code = str(row.get("refusal_code") or "")
            if not code:
                # 没有码的那一条（`reuse`/`want_name` 同时给）：码这一格记原话的前 24 字，
                # 它只影响 `sources.hits`，不影响类目。
                code = str(row.get("problem") or "")[:24] or "name_taken"
            _bump(role, code, "roster_write_refused")
        # 自愈更名单独给一格：它不进错误表，但人读 `sources.roster_refusals` 时要看得见。
        ref_reading["renamed"] = renamed
        for row in _aux_rows("roster"):
            if row.get("repaired") and not str(row.get("_file") or "").endswith("-index.jsonl"):
                owner = str(row.get("owner") or "")
                ctx.update(source=f"out/roster/{row.get('_file') or ''}",
                           ref=str(row.get("name") or ""), ts=str(row.get("at") or ""),
                           detail=str(row.get("brief") or ""))
                _bump(_role_of(task_role.get(owner) or "") or UNKNOWN_ROLE,
                      "repaired", "roster_repaired")

    # ---- 秘书判词：V 低报缺陷（记 V）与 hook 没判成（系统侧）
    sec_reading = _aux_reading("secretary")
    if sec_reading.get("checked"):
        for row in _aux_rows("secretary"):
            target = row.get("target")
            judge_axis = str(target.get("judge") or "") if isinstance(target, Mapping) else ""
            decision = str(row.get("decision") or "")
            ctx.update(source=f"out/secretary/{row.get('_file') or ''}",
                       ref=f"seq={row.get('seq')}", ts=str(row.get("at") or ""),
                       detail=str(row.get("reason") or ""))
            # 2026-12-08（业主裁定：把判据改对）：这一格的语义是"V 说没问题、而缺陷本来就记在
            # 台账上"——`有缺陷要指出` 恰恰是"这段回复指出了缺陷"（题面 `secretary_prompts`
            # 问的就是"它到底有没有指出缺陷"），按它计等于把 V 干对的事记成错。
            # 反过来：只有"回复判没问题"且"台账那一行已记着毛病（verdict != 成立 或 defect_step 非空）"
            # 才算低报 —— 那是有据可查的"该说没说"。
            if judge_axis == "v_reply_defect":
                ledger = {}
                before = row.get("before")
                if isinstance(before, str):
                    try:
                        ledger = (json.loads(before) or {}).get("ledger_row") or {}
                    except (ValueError, TypeError):
                        ledger = {}
                elif isinstance(before, Mapping):
                    ledger = before.get("ledger_row") or {}
                ledger_verdict = str(ledger.get("verdict") or "").strip()
                ledger_faulty = bool(ledger_verdict and ledger_verdict != "成立") or (
                    ledger.get("defect_step") not in (None, "", 0))
                if decision == "没问题" and ledger_faulty:
                    _bump(_role_name(row.get("role")), "有缺陷要指出", "verdict_understated")
                    continue
            if row.get("fail_open") or decision == "判不了":
                _bump_system("fail_open" if row.get("fail_open") else "判不了",
                             "hook_undecided")
            # ---- 2026-12-09：秘书台账里那两份"受控拒"的落盘（改前只被读、没被归类）。
            #
            # `refusals.jsonl`：送审 / 收稿前置闸按 gate 拒了这一笔（不问模型、不落行、
            # 不签发）。`proposition_form.jsonl`：命题形态闸拒收（`refused` 非空）。
            # 两者都是"秘书按受控理由拒的"，归 `controlled_refusal`（有码，但码是
            # 闸名 / refusal code，不是新的一族）；与会话侧同一次步按
            # `_already_counted_refusal` 去重（真机有 9 行是同一笔）。
            row_file = str(row.get("_file") or "")
            if row_file == "refusals.jsonl":
                kind = str(row.get("kind") or "")
                tid = str(row.get("task_id") or "")
                at = str(row.get("at") or "")
                if kind and not _already_counted_refusal(
                        tid, kind, at, target=_refusal_target(row)):
                    ctx.update(source="out/secretary/refusals.jsonl",
                               ref=f"{tid}#{row.get('statement_id') or ''}",
                               ts=at, detail=str(row.get("why") or ""))
                    _bump(_role_name(row.get("role")), kind, "controlled_refusal")
                continue
            if row_file == "proposition_form.jsonl":
                code = str(row.get("refused") or "")
                tid = str(row.get("task_id") or "")
                at = str(row.get("at") or "")
                if code and not _already_counted_refusal(
                        tid, code, at, target=_refusal_target(row)):
                    ctx.update(source="out/secretary/proposition_form.jsonl",
                               ref=f"{tid}#{row.get('kind') or ''}",
                               ts=at, detail=str(row.get("reason") or ""))
                    _bump(_role_name(row.get("role")), code, "controlled_refusal")
                continue

    # ---- `run.log`：落盘层自己的失败（`[store 错误]`）与受控拒。
    # 改前这一份日志根本不是错误读数的一个源，于是真机 exit 2 在三份读数里
    # 表现为"正常收工"（模块 docstring 三态纪律）。
    run_log_reading = _aux_reading("run_log")
    if run_log_reading.get("checked"):
        for row in _aux_rows("run_log"):
            ctx.update(source="run.log", ref=f"line:{row.get('_line') or ''}",
                       ts=str(row.get("at") or ""), detail=str(row.get("detail") or ""))
            if str(row.get("kind") or "") == "store_error":
                _bump_system("store 错误", "store_error")
            elif str(row.get("kind") or "") == "controlled_refusal":
                _bump(UNKNOWN_ROLE, "受控拒", "controlled_refusal")

    # ---- 写点自保：框架自己在写口拒收 / 补值的次数（sysguard）
    wr_reading = _aux_reading("write_readings")
    if wr_reading.get("checked"):
        for row in _aux_rows("write_readings"):
            one_state = str(row.get("state") or "")
            if one_state not in ("refused", "derived"):
                continue
            ctx.update(source=f"out/sysguard/{row.get('_file') or ''}",
                       ref=str(row.get("point") or ""), ts=str(row.get("at") or ""),
                       detail=str(row.get("detail") or ""))
            _bump_system(str(row.get("code") or "write_point_guarded"),
                         "write_point_guarded")

    # ---- 收工门（现算）：blocker 逐条
    cls_reading = _aux_reading("closing")
    for one in (cls_reading.get("blockers") or ()):
        code = str((one or {}).get("code") or "") if isinstance(one, Mapping) else ""
        ctx.update(source="closing.check_closing",
                   ref=str((one or {}).get("check") or "") if isinstance(one, Mapping) else "",
                   ts=str(cls_reading.get("at") or ""),
                   detail=str((one or {}).get("level") or "") if isinstance(one, Mapping) else "")
        if not code:
            unclassified["verdict"] += 1
            code = "closing_blocker"
        _bump_system(code, "closing_blocker")

    role_total = {role: sum(cats.values()) for role, cats in counts.items()}
    total = sum(role_total.values())
    state_total = sum(sum(cats.values()) for cats in state.values())
    system_total = sum(system.values())

    checked = bool(ev_reading.get("checked")) and bool(ss_reading.get("checked"))
    reasons: list[str] = []
    if not ev_reading.get("checked"):
        reasons.append(str(ev_reading.get("reason") or "事件流读不到"))
    if not ss_reading.get("checked"):
        reasons.append(str(ss_reading.get("reason") or "会话记录读不到"))

    # ---- 逐类三态：一个源读不到只让那一类变 unknown，不把整页拖成 0
    base_state = "checked" if checked else "unknown"
    base_reason = "；".join(reasons)
    class_state: dict[str, dict[str, Any]] = {
        cat: {"checked": checked, "state": base_state, "reason": base_reason}
        for cat, _why in ALL_CATEGORIES}

    def _apply(categories: frozenset[str] | set[str] | tuple[str, ...],
               reading: Mapping[str, Any]) -> None:
        got = bool(reading.get("checked"))
        tri = str(reading.get("state") or ("checked" if got else "unknown"))
        why = str(reading.get("reason") or "")
        for cat in categories:
            class_state[cat] = {"checked": got, "state": tri, "reason": why}

    _apply({"proof_defect_found"}, ver_reading)
    _apply({"roster_write_refused"}, ref_reading)
    _apply({"verdict_understated", "hook_undecided"}, sec_reading)
    _apply({"closing_blocker"}, cls_reading)
    _apply({"task_stopped"}, stop_reading)
    _apply({"roster_repaired"}, roster_reading)
    _apply({"write_point_guarded"}, wr_reading)
    _apply({"store_error"}, run_log_reading)
    _apply({"tool_refused_other"}, {
        "checked": bool(ss_reading.get("checked")),
        "state": "checked" if ss_reading.get("checked") else "unknown",
        "reason": str(ss_reading.get("reason") or "")})
    # `statements` 读不出来只影响归属（退回 `（未记作者）`），不影响计数 —— 所以
    # `proof_defect_found` 的三态仍由 `verifications` 决定，这一格在 `sources.statements` 里
    # 单独看得见（不把"作者没记"折成"这一类没查成"）。

    sources: dict[str, dict[str, Any]] = {
        "events": ev_reading,
        "sessions": ss_reading,
        "verifications": ver_reading,
        "roster": roster_reading,
        "roster_refusals": ref_reading,
        "secretary": sec_reading,
        "write_readings": wr_reading,
        "statements": statements_reading,
        "stop_history": stop_reading,
        "run_log": run_log_reading,
        "closing": cls_reading,
        "unclassified": unclassified,
        "hits": {"checked": checked,
                 "codes": {r: dict(sorted(c.items())) for r, c in sorted(hits.items())}},
    }
    return ErrorStats(
        by_role={r: dict(sorted(c.items())) for r, c in sorted(counts.items())},
        role_total=dict(sorted(role_total.items())),
        total=total,
        process={r: dict(sorted(c.items())) for r, c in sorted(process.items())},
        system=dict(sorted(system.items())),
        system_total=system_total,
        state_readings={r: dict(sorted(c.items())) for r, c in sorted(state.items())},
        state_readings_total=state_total,
        class_state=class_state,
        samples={k: [dict(s) for s in v] for k, v in sorted(samples.items())},
        spans={k: dict(v) for k, v in sorted(spans.items())},
        run_boundary=run_boundary,
        checked=checked,
        state="checked" if checked else "unknown",
        reason="；".join(reasons),
        sources=sources,
    )



# ---------------------------------------------------------------- 人读的呈现


def _shown_width(text: str) -> int:
    """显示宽度（CJK 占两格）。表格对齐只靠它，靠 `len` 会把中文表头错开一格。"""
    shown = 0
    for ch in text:
        shown += 2 if ord(ch) > 0x2E7F else 1
    return shown


def _pad(text: str, width: int) -> str:
    """按显示宽度补空格。"""
    return text + " " * max(0, width - _shown_width(text))


def _table_lines(head: list[str], rows: list[list[str]]) -> list[str]:
    """一张按显示宽度对齐的小表（表头 + 分隔线 + 各行）。错误表与拆分读数表共用这一份。

    `rows=[]` 是合法输入：返回「表头 + 分隔线」两行，不抛。这不是防御性代码，
    而是搬走前 readouts 那张小表的既有行为（SPLITREAD 的已知边界；那份实现已并入本函数）—— 四个调用点
    都先判过非空，所以它走不到；但"走不到"不等于"不会炸"：将来新增一个空表调用点，
    旧写法 `max(x, *())` 会把 int 当可迭代抛 TypeError，而不是画一张只有表头的表。
    """
    # 宽度取「表头 + 每一行」的最大值。必须把表头放进可迭代里再 `max`：
    # `max(表头, *别的)` 在 rows 为空时只剩一个参数（int），Python 会试着把它当可迭代。
    widths = [max([_shown_width(head[i])]
                  + [_shown_width(r[i]) for r in rows])
              for i in range(len(head))]
    widths = [max(w, 4) for w in widths]
    out = ["  ".join(_pad(head[i], widths[i]) for i in range(len(head))).rstrip(),
           "  ".join("-" * widths[i] for i in range(len(head)))]
    for row in rows:
        out.append("  ".join(_pad(row[i], widths[i]) for i in range(len(head))).rstrip())
    return out


def render_text(stats: ErrorStats) -> list[str]:
    """渲染成四张表：三个总数、角色侧错误、系统侧、状态读数、过程读数。

    CLI 与非 CLI 调用共用这一份。几张表分开是有意的：把拆分那几格混进错误表，
    读的人会把"系统拆了一步"看成"出错了" —— 而业主 D-65 的口径正好相反；
    "系统侧"与"状态读数"混进角色表则会把三种单位加成一个没有名字的数
    （模块 docstring 第二节）。
    """
    lines: list[str] = []
    events = stats.sources.get("events") or {}
    sessions = stats.sources.get("sessions") or {}
    lines.append("错误动作计数（角色侧 / 系统侧 / 状态读数分栏；只读，零模型调用）")
    lines.append(f"三态    checked={stats.checked}  state={stats.state}"
                 f"  逐类 读到 {_count_classes(stats, 'checked')} / "
                 f"没查成 {_count_classes(stats, 'unknown')} / "
                 f"不适用 {_count_classes(stats, 'not_applicable')}")
    if stats.reason:
        lines.append(f"原因    {stats.reason}")
    lines.append(
        "读数    事件流 {ev} 条（{evbad} 行读不明白）/ 会话记录 {ss} 条（{files} 个文件，"
        "{ssbad} 行读不明白）".format(
            ev=events.get("events", 0), evbad=events.get("bad_lines", 0),
            ss=sessions.get("records", 0), files=sessions.get("files", 0),
            ssbad=sessions.get("bad_lines", 0)))
    lines.append(
        "三个数  角色侧 {t} / 系统侧 {s} / 状态读数 {z}"
        "   ← 刻意不相加：三种单位（谁做错了 / 系统哪里坏了 / 现在积着什么）".format(
            t=stats.total, s=stats.system_total, z=stats.state_readings_total))
    if not stats.checked:
        lines.append("")
        lines.append("没有读到该读的东西 ⇒ 这里的 0 不是『没有错误动作』，是『没查成』。")
    unclassified = int(events.get("unclassified") or 0)
    if unclassified:
        lines.append(f"未归类  {unclassified} 条被拒的理由码不在码表里（不是合计的一部分："
                     "未计入任何类目；要收进来就把它登记进 CODE_TABLE）")
    loose = {k: int(v or 0) for k, v in (stats.sources.get("unclassified") or {}).items()
             if int(v or 0)}
    if loose:
        lines.append(f"未归类（结构判据）  {loose} —— 认不出族的那几条没有猜类目，"
                     "既不是合计的一部分、也没有在任何一栏里加数；只在 "
                     "sources.unclassified 里留着（2026-12-09 起 `ok=False` 且族表"
                     "没登记的落 `tool_refused_other`，不再留在这里）")

    cats = list(stats.categories().items())
    lines.append("")
    lines.append("角色侧错误动作（角色 × 类目；只有这张表进 total）：")
    if not cats:
        lines.append("  全 0（错误类目一条都没命中）" if stats.checked else "  无可报读数")
    else:
        head = ["角色"] + [cat for cat, _n in cats] + ["合计"]
        rows: list[list[str]] = []
        for role in sorted(stats.role_total):
            rows.append([role] + [str(stats.count(role, cat)) for cat, _n in cats]
                        + [str(stats.role_total.get(role, 0))])
        rows.append(["合计"] + [str(n) for _cat, n in cats] + [str(stats.total)])
        lines += _table_lines(head, rows)
        lines.append("")
        lines.append("类目释义：")
        meanings = dict(ERROR_CATEGORIES)
        for cat, _n in cats:
            lines.append(f"  {cat}: {meanings.get(cat, '')}")

    # ---- 系统侧（不进角色合计）
    sys_cats = list(stats.system_categories().items())
    lines.append("")
    lines.append("系统侧异常（不是哪个角色做错了；不进 total）：")
    if not sys_cats:
        tri = _count_classes(stats, "unknown")
        lines.append("  0 条" + ("（但有类目没查成 —— 见下面逐类三态）" if tri else ""))
    else:
        smean = dict(SYSTEM_CATEGORIES)
        for cat, n in sorted(sys_cats, key=lambda kv: -kv[1]):
            lines.append(f"  {cat}: {n} —— {smean.get(cat, '')}")

    # ---- 状态读数（快照）
    st_cats = list(stats.state_categories().items())
    lines.append("")
    lines.append("状态读数（快照，会随 ack 回落；既不进 total 也不进系统侧）：")
    if not st_cats:
        lines.append("  0 条")
    else:
        stmean = dict(STATE_CATEGORIES)
        for cat, n in st_cats:
            per = {r: c.get(cat, 0) for r, c in sorted(stats.state_readings.items())
                   if c.get(cat)}
            lines.append(f"  {cat}: {n}（按角色 {per}）—— {stmean.get(cat, '')}")

    # ---- 过程读数（不是错误，单独一栏）
    proc = list(stats.process_categories().items())
    lines.append("")
    lines.append("过程读数 / 内容质量读数（都不是错误动作：步被拆开逐条执行是正常能力，"
                 "直写被转交正路办成也是，人叫停与自愈补登记也是；"
                 "V 挑出证明缺陷是内容质量 —— 这一栏照读，只是不计入错误动作）：")
    if not proc:
        lines.append("  没有任何过程 / 内容质量读数（被拆分的步数 0 / 拆出来的调用 0 / "
                     "转交办成 0 / 证明被挑出缺陷 0）")
    else:
        phead = ["角色"] + [cat for cat, _n in proc]
        prows: list[list[str]] = []
        for role in sorted(stats.process):
            prows.append([role] + [str(stats.process_count(role, cat)) for cat, _n in proc])
        prows.append(["合计"] + [str(n) for _cat, n in proc])
        lines += _table_lines(phead, prows)
        lines.append("  （合计按类目给，不按角色求和：两个读数的单位不同 —— 步 / 条）")
        pmeanings = dict(PROCESS_CATEGORIES)
        for cat, _n in proc:
            lines.append(f"  {cat}: {pmeanings.get(cat, '')}")
    stop = stats.sources.get("stop_history") or {}
    if stop.get("records"):
        lines.append(f"  被叫停的解释：停机流水 {stop.get('records')} 条（用户叫停 "
                     f"{stop.get('by_user')} 条 / 父叫停 "
                     f"{stop.get('interrupted_by_parent')} 条）；没有解释的 cancelled "
                     f"{int((stats.sources.get('events') or {}).get('cancelled_unexplained') or 0)} 条")
    run_log = stats.sources.get("run_log") or {}
    if run_log.get("records"):
        # 读了哪一份要写出来：`AGENTFLOW_RUN_LOG` 指到工作区之外时，"0 条"与"读了别人的日志"
        # 必须分得开（否则这一行会让人以为读的是本工作区那一份）。
        source_note = (f"；读的是 {run_log.get('resolved')}"
                       if run_log.get("path_source") == "env" else "")
        lines.append(f"  run.log：{run_log.get('records')} 条（写盘失败 "
                     f"{run_log.get('store_errors')} / 受控拒 "
                     f"{run_log.get('controlled_refusals')}{source_note}）")
    lines.append(
        "  真失败长在错误表上：多调用那三档（"
        f"multi_call_discarded={stats.category_total('multi_call_discarded')} / "
        f"multi_call_unexecuted={stats.category_total('multi_call_unexecuted')} / "
        f"multi_call_out_of_limit={stats.category_total('multi_call_out_of_limit')}"
        "）与兜底方没接住那一档（routed_to_backstop="
        f"{stats.category_total('routed_to_backstop')}）全 0 才是绿；"
        "『步被拆分』与『转交办成』本身都不是失败。")

    lines.append("")
    lines.append("口径：角色归属见 errorstats 模块 docstring（六档归属："
                 "召唤期结构判据记 called_by、证明有毛病记命题作者、板项没 ack 记收件人、"
                 "名册写口拒绝记要名字的那一方、系统侧不进角色表）；"
                 "一条记录只算一次，主码 = 类目表靠前的类目优先、同类目里长码优先。"
                 "新 15 类全部是结构化类目（不进主码、不扫文案）。"
                 "过程读数 / 系统侧 / 状态读数都不进 total（业主 D-65 与 2026-11-01 扩面口径）；"
                 "证明被挑出缺陷（proof_defect_found）是内容质量读数，在过程那一栏、不计错误"
                 "（业主 2026-12-08 裁定）。")
    return lines


def _count_classes(stats: ErrorStats, state: str) -> int:
    """逐类三态里某一档有几个类目（页面顶部那一行"15 类里 X 类读到 / Y 类没查成 / Z 类不适用"）。"""
    return sum(1 for one in (stats.class_state or {}).values()
               if str(one.get("state") or "") == state)


def stats_json(stats: ErrorStats) -> str:
    """机器可读一行（`--json` 用）。

    `default=json_default`：`as_dict()` 今天全是纯 JSON 值，但它是 `--json` 那条出口的
    唯一形态 —— 这一格一旦有非原生值（`sources` 里塞进一个 `Path` 就会），没有它是
    `TypeError` 而不是读数。纯 JSON 载荷不走 `default`，既有输出逐字不变。
    """
    return json.dumps(stats.as_dict(), ensure_ascii=False, indent=2, default=json_default)
