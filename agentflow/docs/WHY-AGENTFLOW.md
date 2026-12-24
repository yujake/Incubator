# 为什么做 agentflow：三个问题、四个落点与真实边界

> 2026-12-24。本文回答新读者最先会问的两个问题：这套系统为什么存在、它到底靠什么机制兑现「可审计的数学研究」；以及哪些已经做到、哪些还没有。所有机制以当前源码为准，文中给出可回查的模块/符号；运行读数来自仓库里的两份真实工作区导出（`demo/my-research-6`、`demo/triangle`）。

## 一、它要解决什么

直接用通用 agent 做数学研究，常见三种失控：

1. **产出与自审同源。** 同一个模型写证明、改论文、再给自己写审稿意见；「已修复」往往只是改了措辞，旧稿里的漏洞仍在，甚至改一处又引入新问题。
2. **文件与版本失控。** 分析报告、脚本、多套稿子混放；没有统一台账与 sha 绑定，说不清哪一版被谁审过；审稿意见和正文对不上号。
3. **用户成了最后校验器。** 用户不断发现问题、点名纠正、把方向拉回来；研究越久，盯得越紧。

后果不是「写得慢」，而是：**读者不知道哪一句被谁、哪一版审过；「完整证明」可能建立在未定义对象上**。agentflow 的出发点是把研究过程拆成有边界、有落点、可检查的步骤，让「谁做了什么、凭什么、能不能交」在盘上留下可复核的痕迹。

## 二、四个落点，各自靠什么机制

| 主张 | 靠什么机制 | 用户在盘上能看到 | 真实边界 |
|---|---|---|---|
| **工作区干净、可回放** | 16 张在用表 + 追加式 `events.jsonl`（`schema.TABLES`、`store.py`）；角色手稿按族编号落 `manuscripts/<角色>/` 或 `work/<角色>/`（`manuscriptfamily.py`/`manuscriptids.py`）；产物台账 `ARTIFACTS.jsonl` 与 `verify` 对账；`status`/`artifacts`/`evidence` 从同一账读 | `data/`、`manuscripts/`、`out/`、`sessions/`、`runs/`；`python -m agentflow --root <ws> status|verify|artifacts`；triangle 一例是 1,875 个文件 / 222 个目录 / ≈320 MiB | 「干净」指**有固定落点、有账可查**，不是零瑕疵：旧导出里仍有不符合现行命名规范的 `work/E/enum.json` 等文件（2026-12-24 只读命名检查：triangle 84 条、my-research-6 144 条 `workspace_layout` 错误），`WORKSPACE-LAYOUT.md` 记录了这些历史缺口；新写口按现行规范把关。 |
| **独立审稿** | 角色写集/权限边（`capabilities`、`specs/*.py`）；秘书是命题/签块的写口（`secretary_*.py`）；V 逐行审证明，F/B 三连「成立」才签（`vsigns.py`，E 的穷举走 V 会审）；H 只读审稿并把每条 finding 绑到被审 `main.tex` 的 sha（`review_findings.paper_sha256`）；C 做确定性的证明链/定义覆盖读数 | `out/vsigns/<sha>.json`、`verifications/`、`out/report/*-review.md`、`review_findings`；`python -m agentflow --root <ws> verify` 与 `closing` | V/H 是受规则约束的 LLM 审校者，不是形式证明器或同行评审；`pre_theorem` 只是「V 签过的文本证明」（合法档位，不是缺陷）。旧代 my-research-6 在 round 28 accepted，而之后的 round 29 报告被 G10 格式门判 `rejected`；该历史残差在 `docs/DEMO.md` 披露，不构成当前 blocker。 |
| **逻辑链自包含、可回查** | `papermapping.write_mapping` 把论文环境 ↔ `MAPPING.json`（ledger_id/proof/evidence_path/evidence_sha256/v_signature/file 等）↔ 附录渲染连起来；`mapping_reading` 检查 `mapping_paper_mismatch` 与 `md_drifted`；定义必须来自台账 active 概念（`definitioncoverage.py`）；`lean_enabled` 记在 MAPPING 顶层使 md 对拍不随读者 Lean 档漂移 | 一条真实例子：`demo/my-research-6/out/package/MAPPING.json` 的 `thm:main` 行：`ledger_id=stmt:000402#p2`、`evidence_path=manuscripts/B/b-proof-000109.md`、`evidence_sha256=a7bddb8f…`、`v_signature.verdict=成立` → 对应 V 签与手稿正文 sha 都可在盘上对上；附录表由同一份行渲染 | 不是每一行都天然干净：my-research-6 仍披露 `thm:2kgtn` 历史行的 evidence-sha 错配、`000402` 缺刷新过的 proof_chain 报告、旧 `000061` 自环依赖；my-research-6 是**旧代工作区 demo**（归档读数，仅供历史阅读），不按现行门重跑作验收；它的现行重跑差异见 `DEMO-READING.md`，不是当前 blocker、也不是系统缺陷。 |
| **全流程自动、有硬闸** | M 按权限边派活（`conductor.summon/summon_many`、`policy`、`scheduler`）；tasks/板项/义务与时钟计时器驱动多轮；启动自愈 S1–S6（`selfheal.sweep`）收拾死父项、终态占用、无义务缺陷、空载体待签、未签概念补证、优化续跑；`conductor.patrol` 巡检；`conductor.closing` 计算八格/五态并给 `can_close` | `sessions/`、`runs/`、`out/report/STATUS-*.md`、`data/tasks.json`、`out/clock/`；`start --dry-run` 可先看将发生什么 | **不是无人值守**：两份真机都在操作者定向、答问、收口/修复参与下完成；`my-research-6` 是初跑（00:01–08:58）+ 收口/完美化，`triangle` 是初跑 + 五轮收口 + repair1–13；p411 之后没有新真机。系统的「自动」指调度、留痕、门禁与自愈，不是自动替你决定数学方向。 |

## 三、设计目标 vs 已实现（截至 2026-12-24）

| 目标 | 当前实现程度 | 证据/读数 | 仍未做到 |
|---|---|---|---|
| 固定落点的工作区与可回放台账 | 已实现（有历史命名残留） | 16 表 + `events.jsonl`；`verify`；两份 demo 完整导出；旧工作区命名缺口见 `WORKSPACE-LAYOUT.md` | 不保证所有旧导出符合现行命名；不同代工作区不自动迁移 |
| 作者不能自己签、审稿独立 | 已实现（文本/规则级） | `WRITE_SETS`、只读例外表 9 件、V 三转 3/3 或 E 1/1、H findings 绑 sha；triangle H round 8 `成立`、my-research-6 28 轮 | V 签是文本/规则级审校，不是外部同行评审，审校者仍可能遗漏；Lean 是可选的机器核验通道（缺省关，不是缺陷） |
| 论文结论可回查 | 已实现 | `MAPPING.json`、`mapping_reading`、定义覆盖门；triangle 修复后 12 行、7 定义行 File=main.tex；`mapping_reading` Lean 开/关均 pass | 旧代 my-research-6 的历史行有已披露错配，仅作归档；`mapping` 是出处核对，不等于数学真值 |
| 全流程自动 | 部分实现 | M 主控/派发/时钟/巡检/自愈/收工门；tasks 1235（triangle）、339（my-research-6）；dry-run 可预览 | 需要人给方向/预算/答问/验收；两份真机都经人工干预与修复轮；p411 后无新真机 |
| 主定理的证据档位（如实分级，非缺陷） | 两篇主定理均为 `pre_theorem`（V 签文本证明）；my-research-6 另用 Lean 4.7 核了 Lemma 3.2；triangle 未启用机器核 | 两 demo 主定理都是 `pre_theorem`；`derive_grade` 的 `theorem` 需 Lean 机核或穷举证书，两篇主定理未到该档 | 这是按证据口径如实标注的档位；**Lean 是可选通道、缺省关，不启用 Lean 不是缺陷**；穷举证书与 Lean 同档 |
| 当前验收 demo 可复算 | 已实现（triangle） | 当前代码只读 `closing`：triangle `pass exit 0，7/8 pass + 1 na` | my-research-6 是旧代工作区 demo（归档读数，2026-12-17 当时收口 `7 pass+1 na`），不按现行门重跑作验收；这是代际差异，不是当前 blocker |
| 无人值守产出论文/生产级服务 | 未达 | 需要模型 key、预算、人工参与；本地单用户、JSON 台账、无数据库；Windows 为参考平台 | 不承诺云端/多租户/高可用 |

## 四、人在哪里介入

1. **定题与预算**：`start --task "…" --budget-usd N`（或 `serve web` 里的发话）；`--dry-run` 只看计划，零写入零模型调用。`--model` 只覆盖模型名，key/base_url 来自环境或 `settings.json`（见 `INSTALL-AND-FIRST-RUN.md`）。
2. **答问与纠偏**：M 遇需用户决定的事会发问（`answer`）；用户可 `interject` 插话（只来自用户明确意思）；`inbox` 看待答。不要用插话豁免数学欠账（AGENTS R10）。
3. **看进度与验收**：`serve web` 的九个导航页、`status`/`stats gates`/`closing --no-index`/`verify`/`evidence`/`artifacts`。
4. **停、续与收口**：`stop`（或网页）优雅停、`--resume` 续跑；M 决定 `conductor.closing(goal_met=True)`；收工门八格（`contradictions`、`load_bearing`、`delivery`、`user_pending`、`substance`、`acceptance`、`artifact_ledger`、`literature_pending`）→ `can_close`。`na` 不进分母也不是 pass；`machine_pass=false` 可能只是因为 `na`（triangle 即如此）。

## 五、角色与权限，一句话版

11 个角色 = 10 个专家（A–H、V、L）+ 主控 M；**M 不可被召唤**，**C、V 没有出边**，**B 是唯一枢纽**（4 入 5 出），**L 只在 Lean 开且仅 B 可召回**，**G 找 H 审稿**（反向不成立）；作者不签自己的稿，签与收录由 V/秘书/B 完成。完整的职责、工具逻辑与实现见 `ROLE-*.md`、`ROLE-SPECS.md` 与 `ROSTER-AND-DISPATCH.md`。

## 六、成本、时间与「不能从 demo 推出什么」

- 两份真机：my-research-6 **$7.62 / 15 h 39 min**（预算 $20）；triangle **$17.90 / ≈21 h 20 min**（初跑 + 五轮收口 + 修复轮；budget.json $40）。预算/墙钟是安全阀，不是活干完的保证；`research`/`role` 模式未给 `--budget-usd` 时没有缺省上限，`topic`/`project` 等模式有各自缺省（以 `start --dry-run` 打印为准），真跑请显式给预算。
- 两 demo **不是受控 benchmark**：不能证明「比强单 agent 写出更好的论文」；没有与其它系统的盲评对比；p411 之后没有新真机；两份工作区均为历史导出（导出时 Lean 开着；Lean 缺省关是受支持档位，不是缺陷）；**my-research-6 是旧代工作区 demo，归档读数，不按现行门重跑作验收**。
- 能说的：**机制确实在两份完整真机上留下了可回查的论文、签、finding、台账与成本；收工门确实会拒绝不诚实/未收口的状态。** 两篇主定理是 V 签文本证明（`pre_theorem`，合法档位）；旧 demo 有已披露的历史残差；这些都不构成当前交付 blocker。

## 七、10 分钟路线

1. 本文 + [`SYSTEM-INTRO.md`](SYSTEM-INTRO.md) 前四节（是什么、11 角色、16 表、运行形态）；
2. [`DEMO-READING.md`](DEMO-READING.md) 的 triangle 一页（真结果长什么样）；
3. [`INSTALL-AND-FIRST-RUN.md`](INSTALL-AND-FIRST-RUN.md) 的五条零花费命令（装、init、dry-run、读记录）；
4. 按情形查 [`CHAINS.md`](CHAINS.md)，按角色查 `ROLE-*.md`；要硬核机制读 [`ARCHITECTURE.md`](ARCHITECTURE.md)、[`ROSTER-AND-DISPATCH.md`](ROSTER-AND-DISPATCH.md)、[`COMMUNICATION-AND-HANDOFF.md`](COMMUNICATION-AND-HANDOFF.md)、[`LEDGER-MECHANICS.md`](LEDGER-MECHANICS.md)、[`CLOCKS-AND-TIMERS.md`](CLOCKS-AND-TIMERS.md)。
