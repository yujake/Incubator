# 工作区布局与命名规范

工作区是一个自洽的目录：台账、会话、手稿、实验产物都在它下面，框架不往工作区之外写。目录和文件名分三档——**A 类系统固定**（代码按常量找它，改名就读不到）、**B 类系统生成名**（目录固定，名字由号 / sha / 时间生成，是框架认领产物的凭证）、**C 类有限自由**（模型可以起名，但必须落在指定目录、匹配模式、不新建层级）。另有两类不翻错误：未知条目与工具链缓存只记 `warning`，历史名 `-vN` 记 `legacy`（读得通、可列出、不可签）。

规范的执行体是 `src/agentflow/wellformed/naming.py`（类别 `workspace_layout`）与 `wellformed/layout.py`（旧布局）。检查命令：

```powershell
python -B scripts/check_wellformed.py --root <工作区> --kind workspace_layout
# 0 = 全 ok / 1 = 有畸形 / 2 = 没查成；--json 给机器读数
```

## 1. A 类：系统固定的顶层目录

| 目录 | 里面装什么 |
|---|---|
| `data/` | 16 张在用表的 JSON 快照、追加事件流 `events.jsonl`、计数器 `counters.json`、`data/.locks/`、`data/archive/lit_candidates/`、自愈写前快照 `data/selfheal/` 与清扫账 `data/selfheal-ledger.jsonl` |
| `sessions/` | 会话事件流 `<会话号>.jsonl`（每行带 `seq` / `ts` / `kind`） |
| `runs/` | 每趟运行记录、缓存档位、停历史；稿件写权占用 `runs/manuscript-claims.json` 与认领审计 `runs/manuscript-claim-adoptions.jsonl` |
| `library/` | 已登记书架（`<6位号>/<名>` 或扁平落点都认；未登记的 PDF 属结构异常） |
| `manuscripts/` | 正文手稿，按角色分目录 `manuscripts/<角色>/` |
| `work/` | 草稿区 `work/<角色>/` 与交接账本 `work/handoffs.jsonl` |
| `notes/` | 逐实例草稿本 `notes/<角色>[-<实例>].md` |
| `code/` | 实验脚本与 Lean 源码 |
| `out/` | 框架产物区，按子系统分 `out/<子系统>/` |
| `reference/` | 用户投放的可靠参考文献（种子区；文件由用户给） |
| `source/` | 用户给的论文源（如 `source/main.tex`） |
| `downloads/` | 下载中间态（文件名由下载层给，收编即搬走） |
| `verifications/` | V 的复核台账 |
| `doc-signatures/` | H 的文档签名快照 |
| `index/` | 派生索引（只 `run-index.json`） |
| `projects/` | 多项目根；`projects/<项目名>/` 是另一个工作区，本层不往下判 |

**不在表里的顶层目录不认**：`datas/`、`docs/`、`reports/`、`documents/` 等都不是系统落点；`reports/` 与 `documents/` 是已退役的旧布局，由 `wellformed/layout.py` 判 `error`。模型不得新建表外顶层目录。

### 1.1 `out/` 下的固定子系统

| 目录 | 关键文件 |
|---|---|
| `out/clock/` | `state.json`、`wake.json`、`waits.json`、`wait_any.json`、`handoffs.json` |
| `out/exp-logs/` | `<实验号>.log`（旧写法）或 `exp-<实验号>.log`（6 位号） |
| `out/formal-logs/` | `formal-<6位号>.steps.jsonl`（Lean 逐步对照表） |
| `out/experiments/` | `<实验号>/exhaustion.md` |
| `out/invalid/` | `<会话号>-<角色>-step<N>.txt` |
| `out/package/` | `main.tex`、`main.pdf`、`mapping-appendix.tex`、`MAPPING.json`、`MAPPING.md`、`ACCEPTANCE-TARGETS.json`、`COMPILE-RECEIPT.json`、`compile-<时间戳>.log`、`main.<引擎后缀>` 等 |
| `out/report/` | `REPORT.md`、`NO-GATE.json`、`REPORT-STYLE.json`、`m-verdicts.jsonl`、`STATUS-<YYYYMMDD-HHMM>.{md,json}`、`<文档号>-review.md` |
| `out/roster/` | `<父>.jsonl`、`<父>-index.jsonl`、`<父>-surfaces.jsonl`、`<父>-retired.jsonl`、`refusals/<父>.jsonl`（父 = `t-<6位>`） |
| `out/secretary/` | `<角色>.jsonl`、`<角色>-t-<6位>.jsonl`，以及 `relay.jsonl`、`nontriviality.jsonl`、`proposition_form.jsonl`、`proposition_verdicts.jsonl`、`statement_same.jsonl`、`dispatch_fit.jsonl`、`refusals.jsonl` |
| `out/steps/` | `<台账号>.jsonl`（`t-<6位>`，一行一步、追加） |
| `out/surfaces/` | `<父>/<槽位>/…` 与 `archive/…`（槽位形如 `S01`，子代理自己的根） |
| `out/sysguard/` | `write-readings.jsonl` |
| `out/tasks/` | `<台账号>.json` |
| `out/texts/` | `<名>.txt`（候选期 `cand-<槽位>.txt`） |
| `out/vsigns/` | `issued.json`、`<正文 sha>.json`（64 位小写 hex） |

### 1.2 工作区根上的固定文件

`ARTIFACTS.jsonl`（产物归属台账）、`DOC-SIGNATURES.jsonl`（文档签台账）、`RELIABLE-REFERENCES.json`（文献可靠性声明）、`budget.json`（预算寄存器）、`web-actions.jsonl`（网页写操作审计）、`AGENT-PROFILES.md`、`README.md`（初始化只在缺失时落一份）、`.agentflow-workspace`（工作区标记）、`.agentflow-stop`（停机信号）。`data/` 下的账本名还包括 `events.jsonl`、`counters.json`、`lit_availability.jsonl`、`lit_reads.jsonl`、`lit_readbacks.jsonl`、`lit_url_origins.jsonl`、`research_request_ledger.json`、`inherit-ledger.json`、`usage_pending.jsonl`。

**这些名字不要改**：读侧按常量找，改名后读不到，而读不到常被读成「没有」。

## 2. B 类：系统生成名

目录固定，名字由框架按号 / sha / 时间生成；名字对齐了，产物才进得了认领那条链。

| 模式 | 例 |
|---|---|
| `sessions/<会话号>.jsonl` | `sessions/2026-12-24.jsonl` |
| `out/exp-logs/exp-<6位>.log`、`<4-6位>.log` | `out/exp-logs/exp-000000.log` |
| `out/formal-logs/formal-<6位>.steps.jsonl` | `out/formal-logs/formal-000002.steps.jsonl` |
| `out/experiments/<6位>/exhaustion.md` | `out/experiments/000004/exhaustion.md` |
| `out/invalid/<会话号>-<角色>-step<N>.txt` | `out/invalid/probe-B-step20.txt` |
| `out/roster/t-<6位>[-index\|-surfaces\|-retired].jsonl` | `out/roster/t-000001-retired.jsonl` |
| `out/secretary/<角色>-t-<6位>.jsonl`、`<角色>.jsonl` | `out/secretary/B-t-000004.jsonl` |
| `out/steps/t-<6位>.jsonl`、`out/tasks/t-<6位>.json` | `out/steps/t-000001.jsonl` |
| `out/report/STATUS-<YYYYMMDD-HHMM>.{md,json}` | `out/report/STATUS-20261224-161024.md` |
| `out/report/<文档号>-review.md` | `out/report/000001-review.md` |
| `out/package/compile-<YYYYMMDD-HHMMSS>.log` | `out/package/compile-20261223-152840.log` |
| `out/vsigns/<64位 sha>.json`、`issued.json` | `out/vsigns/099eb3….json` |
| `out/texts/<名>.txt`、`cand-<槽位>.txt` | `out/texts/cand-000000.txt` |
| `doc-signatures/<文档号>-<16位hash>-<序号>.json` | `doc-signatures/000001-66c671e9a0e7361f-002.json` |
| `verifications/<命题号>.jsonl`、`verifications/pending/<载体 sha>.jsonl`、`verifications/reviews/v-review-<6位>.md` | `verifications/000034.jsonl` |
| `data/archive/lit_candidates/archive-r-<6位>.jsonl` | `data/archive/lit_candidates/archive-r-000001.jsonl` |
| `code/formal/formal-<6位>[__p<n>].lean` | `code/formal/formal-000004.lean` |

手稿族由 `manuscriptfamily.FAMILIES` 定义，写侧与读侧都按它拼名/认名：

| 族 | 名字 | 说明 |
|---|---|---|
| `f-proof` | `manuscripts/F/f-proof-<4-6位或 plan-N>.md` | F 的证明稿，V 签载体 |
| `b-proof` | `manuscripts/B/b-proof-<4-6位>.md` | B 的证明/定义稿，V 签载体 |
| `e-proof` | `manuscripts/E/e-proof-<4-6位>.md` | E 的证明稿，V 签载体 |
| `e-num` | `manuscripts/E/e-num-<4-6位>.md` | E 的数值稿，不参与签与收录 |
| `a-report` | `manuscripts/A/a-report-<4-6位>.md` | A 的入库汇报稿 |
| `c-analysis` | `manuscripts/C/c-analysis-<4-6位>.md` | C 的分析报告稿 |
| `d-research` | `manuscripts/D/d-research-<4-6位>.md`、`manuscripts/D/RESEARCH.md`、`manuscripts/D/<问题号>-research.md` | D 的研究稿 |
| G 论文 | `manuscripts/G/<文档号>.md` | G 成文的主稿 |

历史名 `*-proof-<号>-vN.md` 记 `legacy`：读得通、可列出、不可签、不可收录；新写不再产出。

> 现行缺口（2026-12-24）：名称校验器 `wellformed/naming.py` 的 `MANUSCRIPT_PATTERNS` 仍只覆盖 `b-proof` / `f-proof` / `e-proof` / D 的 `RESEARCH|NNNN-research` / G；对 `e-num`、`a-report`、`c-analysis`、`d-research` 这几族会报 `naming_c_bad_pattern`。规范名以 `manuscriptfamily.FAMILIES` 为准，是校验器的镜像没跟上，不是这些名字不合法。

## 3. C 类：有限自由

模型可以起名，但必须落在指定目录、匹配模式、不越层：

| 自由档 | 允许的形态 | 允许的例 | 违规的例 |
|---|---|---|---|
| 实验脚本 / Lean 源码 | `code/<名>.py`、`code/<名>.lean`、`code/<一层目录>/<名>`；目录名 `[A-Za-z0-9_][A-Za-z0-9_.-]{0,39}`；叶子名以非空白/非点开头，后缀 `.py` / `.lean` / `.steps.jsonl` | `code/exp/lpsec_validate.py`、`code/formal/add_zero.lean` | `code/a/b/c.py`、`code/exp/x.txt` |
| 草稿本 | `notes/<角色>.md` 或 `notes/<角色>-<实例>.md`，实例标签 `[A-Za-z0-9._-]{1,40}` | `notes/A.md`、`notes/A-A1.md` | `notes/probe.md`（不以角色开头）、`notes/A/sub/x.md` |
| 草稿区 | `work/<角色>/<名>.md`，名字 `[A-Za-z0-9][A-Za-z0-9._-]{0,119}`、一层 | `work/E/lp3-section-report.md`、`work/A/draft.md` | `work/A/sub/x.md`、`work/A/x.json` |
| 面池槽位 | `out/surfaces/<父>/S<两位>/…` | `out/surfaces/t-000001/S01/` | `out/surfaces/t-000001/scratch/` |

三条硬约束：**必须落在指定目录**（脚本不许写到 `notes/` 或工作区根）；**必须匹配模式**（后缀、前缀、字符集）；**不许新建目录层级**（`code/<一层>/<名>` 是上限；`work/<角色>/<名>` 与 `notes/<名>` 只有一层）。`out/surfaces/<父>/S01/` 里面归子代理自己用，本层不往下判。

## 4. 本层不判的地方

`library/**` 的具体文件名归 `wellformed/literature.py`（本层只判它像书架）；`reference/`、`source/`、`downloads/` 的文件名由用户或下载器给，本层只判层级；`projects/<项目名>/` 以下由那个工作区自己的检查判；`.miktex/`、`__pycache__/`、`.lake/` 等工具链缓存只记一条 `warning` 点到目录为止；各文件的内容（行/列/签块/证明稿）归各自的规则。

## 5. 判定与读法

- `error`：系统固定的那一格被改名/顶替，或自由档越界。`warning`：盘上多了系统不认识的条目，或工具链缓存落进工作区。两者都翻 `malformed`（退出码 1），但分列——前者是「该改回来」，后者是「该删或该登记」，折平就分不清处置。
- `legacy`：历史 `-vN` 名，读得通但不可签；不翻 `malformed`。
- 检查是只读的：`scripts/check_wellformed.py` 不改任何文件；`--kind workspace_layout` 只查这一类。整棵工作区读不出来、路径不成立时退出 `2`（没查成），不是 `0`。
- 当前两份完整导出在仓库根 `demo/my-research-6/` 与 `demo/triangle/`，可以当只读样本复跑这条命令；新工作区先 `agentflow init` 再用同一命令检查。系统固定目录里只允许出现规范表里的名字——这是「钉住固定的、放开自由的、卡住层级」三件事的分工。
