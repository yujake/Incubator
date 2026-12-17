# 取证报告｜「工作区干净整洁、文件分类存放」

- 调查对象：`D:\Incubator\demo\my-research-6`（demo README 声称它是 `projects/my-research-7` 的完整导出；`projects/my-research-7` 本次未打开、未比对）
- 采集时间：2026-12-17 16:00–16:12（+08:00）
- 方式：只读。`Get-ChildItem -Force -Recurse`、`Get-FileHash -Algorithm SHA256`、`ConvertFrom-Json`。未改调查对象任何文件；唯一写入是本报告。
- 读法：**「实测」= 本次在盘上数出来/算出来的**；**「文档」= README / demo README 或文件自述**；查不到的写「未测/查不到」，不推断。
- 一句话：**1,204 个文件 / 158.37 MB / 12 个一级目录 + 6 个根系统文件；根目录 0 个散落工作文件、全盘 0 个 `.tmp/.bak/-copy/scratch/draft` 类残片；259 份手稿、110 份代码、21 篇文献、545 份 out 产物全部有固定落点。**

## 0. 可直接上页的数字（先给结论）

| # | 数字 | 实测出处 |
|---|---|---|
| 1 | 顶层 **12 目录 + 6 个系统文件**；**1,204 文件 / 158.37 MB**；根上 **0** 个散落工作文件；全盘 **0** 个 `.tmp/.bak/-copy/scratch/draft` 文件 | 递归清点 |
| 2 | 手稿 **259 份 = 6 个角色目录**：B 110 / E 119 / F 19 / C 9 / G 1 / D 1；`manuscripts/` 根下 0 个文件 | `manuscripts/` |
| 3 | 代码 **110 份 = 109 个 `.py` + 1 个 `.lean`**；120 条 experiments 行 → **110 条不同 code_path，0 个孤儿 `.py`** | `code/` + `data/experiments.json` |
| 4 | 文献 **21 行 ↔ 21 个号目录 ↔ 21 PDF + 21 TXT**；**21/21** PDF 的 sha256 与字节数都对得上台账；**62** 个去重键 | `data/literature.json` + `library/` |
| 5 | `out/` **545 文件 / 14 个子目录**：package 33 · vsigns 56（55 签 + issued.json 索引） · tasks 62 · exp-logs 119 · report 16 · experiments 49 … | `out/` |
| 6 | `data/` **16 张表 + events.jsonl（15,384 行）**；15 项可比 counter **15/15** 与表行数一致 | `data/` |
| 7 | `ARTIFACTS.jsonl` **168 行 / 97 条不同路径**；每条路径取最新一行，**97/97** 的 sha256 与今天盘上字节一致 | 根 `ARTIFACTS.jsonl` |
| 8 | 论文包自洽：`main.tex` sha `f24375cc…` = 编译回执 = documents 的 reviewed sha = H 第 28 轮 paper_sha；PDF sha `e4336c78…`、**10 页** | `out/package` + `data/documents.json` + H 台账 |

> 对照侧提醒：本次在 `D:\Incubator` 下只找到一个实体 `analysis` 目录——`projects\my-research-1\source\analysis`（旧流程 2026-07 同题历史材料；§6.4 实测）。它**不属于** `my-research-6`，也不是「官网 demo」，只是最可能的对照源；若你说的「一个 analysis 目录」不是它，请勿套用 §6.4 的数字。**不要凭空编对照侧数字。**

## 1. 顶层目录 / 文件清单与用途地图

### 1.1 顶层 12 个目录（实测，按文件数）

| 目录 | 文件数 | 大小 | 实测内容 / 用途（README 定义为文档口径） |
|---|---:|---:|---|
| `manuscripts/` | 259 | 0.83 MB | 各角色正文手稿：按角色 6 个目录、按稿族编号（README：按角色分目录，一族一套稿号） |
| `out/` | 545 | 4.64 MB | 框架产物区：package/report/vsigns/tasks/experiments/exp-logs/roster/secretary/steps/clock/sysguard/invalid/formal-logs/surfaces（14 子目录） |
| `code/` | 110 | 1.28 MB | 实验脚本 `exp/` 109 个 `.py` + 形式化 `formal/` 1 个 `.lean` |
| `data/` | 37 | 28.42 MB | 16 张 JSON 表 + `events.jsonl`（15,384 行，12,357,318 B ≈ 11.79 MB）+ counters + inherit-ledger；另有 `selfheal/17`、`.locks/1`（locktrace 5.17 MB） |
| `library/` | 42 | 10.06 MB | 文献书架：21 个号目录 `000000`–`000020`，每目录 PDF + TXT 各一 |
| `verifications/` | 60 | 0.67 MB | V 复核台账：按 `stmt_id` 23 个 `.jsonl` + `pending/` 32 个（按 proof sha 命名）+ `reviews/` 5 个 |
| `runs/` | 84 | 33.96 MB | 每趟入参出参/检查点：`<role>-<时间戳>-<序号>.json`；G 22 / H 21 / B 13 / V 8 / agent 7 / cache 6 … |
| `sessions/` | 6 | 52.01 MB | 会话事件流：`2026-12-17.jsonl` 5,895 行（41.2 MB）+ fix/fix2/perfect/perfect2/perfect3 五趟（113/162/249/446/317 行） |
| `doc-signatures/` | 5 | 0.43 MB | H 的文档签名快照，文件名 `<doc_id>-<content_sha前16>-<序号>.json`，最新 `000000-6228b4586409a358-005.json` |
| `work/` | 4 | 0.33 MB | 草稿与交接：`handoffs.jsonl`（341,325 B）+ `B/`、`F/`、`G/` 各 1 份底稿 |
| `notes/` | 7 | 0.02 MB | 逐实例短笔记：B-B1、B、D、G-g-results-refs、G、H-H1、M |
| `.miktex/` | 39 | 25.56 MB | 隐藏的 MiKTeX 编译缓存（fontconfig/tex 配置与缓存）；**运行副产物，不是研究资产** |

### 1.2 根目录只有 6 个系统文件（实测）

| 文件 | 字节 | 用途 / 实测 |
|---|---:|---|
| `README.md` | 30,029 | 工作区说明书（通用模板：介绍 data/manuscripts/library/code/out…） |
| `AGENT-PROFILES.md` | 45,284 | 角色画像，122 行；开头自述“每次运行开始时重新生成” |
| `ARTIFACTS.jsonl` | 84,402 | 产物清单 **168 行**：out 125 / manuscripts 26 / notes 17；字段含 `path` `bytes` `sha256` `kind` `producer` `task_id` |
| `budget.json` | 1,781 | 预算记录：`total_usd=20.0`，10 条 set 记录（最后 2026-12-17T15:24:55） |
| `DOC-SIGNATURES.jsonl` | 8,445 | H 文档签名 5 行（content_sha 由 fa30d4b2 → 997f7e5f → 6228b458） |
| `.agentflow-workspace` | 182 | 工作区戳记：`created_by=projects.ensure_initialized`；`accepted_entries=ARTIFACTS.jsonl, code, out, verifications` |

### 1.3 三个主类别的实际路径（点名）

- **文献库** = `library/`（**原文**：21 号目录、21 PDF + 21 TXT）+ `data/literature.json`（**台账/主键**：21 行）；引用关系在 `data/relations.json`（378 行）。
- **各角色手稿** = `manuscripts/<B|C|D|E|F|G>/`，共 **259** 份；没有 `manuscripts/A/`——A 的产出是文献台账与 `library/`，不是手稿。
- **code 代码库** = `code/exp/`（109 个 `exp-*.py`）+ `code/formal/`（`formal-000002.lean`），共 **110** 份。

### 1.4 角色 → 落点（由目录名、文件头、README 读出；非正式规范，只作地图）

| 角色 | 主要落点（实测文件数） |
|---|---|
| A 文献检索 | `library/` 21 目录 / 42 文件；`data/literature.json` 21 行；`data/lit_candidates.json` 0 行 |
| B 命题/证明收录 | `manuscripts/B/` 110；`data/statements.json` 403、`relations.json` 378、`dependencies.json` 94 |
| C 分析 | `manuscripts/C/` 9；`data/analysis_reports.json` 9 |
| D 研究 | `manuscripts/D/RESEARCH.md` 1；`data/research_questions.json` 0 行 |
| E 数值实验 | `manuscripts/E/` 119；`code/exp/` 109；`out/exp-logs/` 119；`out/experiments/` 49 目录 |
| F 攻坚 | `manuscripts/F/` 19；`data/attack_plans.json` 1 |
| G 成文 | `manuscripts/G/000000.md` 1；`out/package/` 33；`data/documents.json` 1 |
| H 审校 | `out/report/` 16；`data/review_findings.json` 28；`doc-signatures/` 5 |
| V 验证 | `verifications/` 60；`out/vsigns/` 56 文件 = 55 个签信封 + `issued.json` 索引 |
| M / 流程 | `data/tasks.json` 339；`out/tasks/` 62、`out/roster/` 71、`out/secretary/` 63、`out/steps/` 66；`runs/` 84、`sessions/` 6 |

## 2. 各角色手稿：数量、命名、样例、可追溯性

### 2.1 目录 × 稿族 × 号段（实测；与 `data/counters.json` 对账）

| 目录 | 稿族前缀 | 文件数 | 号段 | 目录字节 | counter 对账 |
|---|---|---:|---|---:|---|
| `B/` | `b-proof-` | 110 | 000000–000109（连号） | 349,535 | `bmanuscript=110` ✓ |
| `E/` | `e-num-` | 73 | 000000–000072（连号） | 306,589（与 e-proof 合计） | `enummanuscript=73` ✓ |
| `E/` | `e-proof-` | 46 | 000000–000045（连号） | ↑ | `emanuscript=46` ✓ |
| `F/` | `f-proof-` | 19 | 000000–000018（连号） | 160,379 | `manuscript=19` ✓ |
| `C/` | `c-analysis-` | 9 | 000000–000008（连号） | 40,093 | `cmanuscript=9` ✓ |
| `G/` | `000000.md`（doc 号） | 1 | `doc:000000` | 5,904 | `doc=1` ✓ |
| `D/` | `RESEARCH.md`（无号） | 1 | — | 4,475 | 无对应 counter |
| **合计** | 5 个编号族 + 2 个单件 | **259** | — | **0.83 MB** | 6 项手稿/文档 counter 全中（B/E×2/C/F/G）；D 无 counter |

命名规则（README 文档 + 实测一致）：`manuscripts/<角色>/<稿族>-<6 位稿号>.md`；同族号只增不复用、每族独立发号；`manuscripts/` 根下没有任何散文件。**G 用 doc 号、D 用固定文件名**，不是“全部按同一规则”。

### 2.2 样例（含编号 / 正文 sha / 大小 / 追溯指针）

| 手稿（相对 `manuscripts/`） | 字节 | 文件字节 sha256 前16 | 头里的「正文sha」前16 | 头部追溯指针（照录） |
|---|---:|---|---|---|
| `B/b-proof-000000.md` | 6,735 | `025D833DE027A3E8` | `55f1e57739de8982` | 稿族 b-proof；产出者 `agent-B-B1`；V 签 `verifications/000062.jsonl#v-000008`；手稿号 000000 |
| `F/f-proof-000018.md` | 16,013 | `C963950261F27853` | `da9f046377f69e14` | V 签 `verifications/pending/da9f…f989.jsonl#u-000268`；3/3 成立；稿族 f-proof；手稿号 000018（主定理修正稿） |
| `E/e-proof-000000.md` | 2,077 | `C8E9E487CA169A2F` | 头内无“正文sha”（有实验号/程序 sha） | `实验号：exp:000022`；`程序：code/exp/exp-000025.py（sha256 e9acdb113c793e99）`；结论 refutes / cross_check |
| `C/c-analysis-000000.md` | 3,778 | `3FF8D324B23290D9` | — | 产出者 `agent-C`；报告号 000000；种类 `proof_chain`；`ARTIFACTS.jsonl` 登记同 sha（前16 `3ff8d324b23290d9`） |
| `G/000000.md` | 5,904 | `27BA4F96558F1CCD` | — | `doc:000000`；type=paper；头标“状态 revised、审校轮次 27”；对应 `data/documents.json` 的 `status=accepted`、`review_rounds=28` |
| `D/RESEARCH.md` | 4,475 | `1B0D6B9A39EDBFD0` | — | 更新 2026-12-17；依据 `verifications/000368.jsonl#v-000011`、`manuscripts/F/f-proof-000018.md`、`work/handoffs.jsonl#000018` |

### 2.3 实测的“可追溯”硬证据

1. **「正文sha」可复算**：`agentflow/src/agentflow/proofregistry.py:148` 的 `proof_sha()` 定义为 `## 证明` 一节正文的 sha256。我对 `B/b-proof-000000.md`、`F/f-proof-000018.md` 实算该节，分别得 `55f1e577…`、`da9f0463…`，与文件头逐字相同。**注意：它是“证明节正文”的 sha，不是整份 `.md` 的字节 sha**（`out/vsigns` 的 `artifact_sha_rule` 也自述“不是盘上那份 .md 的字节 sha”）。
2. **内容寻址的 join**：`F/f-proof-000018.md` 的正文 sha = `da9f0463…`；盘上同时存在 `verifications/pending/da9f0463…f989.jsonl`（3 行，末行 verdict=成立，u-000268）与 `out/vsigns/da9f0463…f989.json`——文件名就是这把 sha，头里还写着同一路径。
3. **V 签链样例（000402）**：`verifications/000402.jsonl` 3 行全为 `成立`，对象 `manuscripts/B/b-proof-000109.md`；`out/vsigns/a7bddb8f98a24d74…json` 的 `artifact_path` 正是该稿、`count=3`、`verdict=成立`；`statements` 000402 的 `proof_sha256` 前16 也是 `a7bddb8f98a24d74`。
4. **counter 对账**：`data/counters.json` 的 `bmanuscript=110`、`emanuscript=46`、`enummanuscript=73`、`cmanuscript=9`、`manuscript=19`、`lit=21`、`relation=378`、`stmt=403`、`usage=2275`、`report=9`、`doc=1`、`finding=28`、`plan=1`、`conjecture=1`、`dep=94` 与实测行/文件数逐项相等。
5. **清单覆盖**：`ARTIFACTS.jsonl` 168 行里 manuscripts 26 行（B 6、F 5、C 9、G 6 等）；**它只管登记过的产物，不等于 259 份全覆盖**——不要用“168 条”冒充“259 份都有 artifact 行”。

### 2.4 手稿区实测到的毛边（不要写进“全对得上”）

- `experiments` 行上的 `manuscript_sha256` 与今天文件字节 sha：119 条有手稿的行路径 **119/119 存在**，但仅 **20/119** 相等、**99/119** 不同。原因是登记之后又写了 V 签头/版本行（文件头比登记时多一行）；它是**登记时快照**，不是今日字节 sha。要复算请用「正文sha」或说明“登记时点”。
- `documents[000000].content_sha256=6228b458…` 不等于 `manuscripts/G/000000.md` 的字节 sha（`27BA4F96…`）；`doc-signatures/000000-6228b4586409a358-005.json` 用的是前者。不要把 `content_sha256` 当 `.md` 文件哈希。
- `F/f-proof-000018.md` 的文件头同时出现“稿族 f-proof / 手稿号 000018”与 `verifications/pending/…`（按 sha 的待签载体）；而 `verifications/000402.jsonl` 签的是 `b-proof-000109.md`。同一 stmt 有 F 稿与 B 载体两条线，**不是一份文件一一对应**；引用时写清是哪一份。
- `G/000000.md` 头里“审校轮次 27”是成文时的旧读数；`documents` 行已是 28 轮 accepted（15:32:40）。以行和最新快照为准。

## 3. code 代码库：结构、样例、与 experiments/out 的对应

### 3.1 结构与数量（实测）

```
code/
├─ exp/       109 × exp-NNNNNN.py   (1,332,852 B；序号 000000–000177，非连号)
└─ formal/      1 × formal-000002.lean (10,892 B)
合计 110 文件 / 1.28 MB；无 README、无其它扩展名
```

样例：`code/exp/exp-000000.py` 1,986 B（环境探测，头注释写明“不是数学断言…输出 REPRO_RESULT(result=inconclusive)”）；`exp-000001.py` 9,882 B；`exp-000025.py` 对应 exp:000022；`exp-000156.py` 对应 exp:000110；`exp-000177.py` 5,195 B 对应 exp:000118；`code/formal/formal-000002.lean` 10,892 B 对应 L 的 `experiment 500000`（仅此 1 个 `.lean`）。

### 3.2 与 `experiments` / `out` 的对应（实测）

- `data/experiments.json` **120 行 = 119 条 E（000000–000118）+ 1 条 L（500000）**；`counters.experiment=119`、`experiment:L=500001` 正好对上。
- 120 行引用 **110 条不同 code_path**（109 `.py` + 1 `.lean`），**120/120 路径存在**，**109 个 `.py` 全部被至少一行引用（0 孤儿）**。
- **日志也对得上**：119 条 E 行的 `artifact_paths` 指向 **119 个互不相同的 `out/exp-logs/exp-*.log`**；119/119 存在，且 `out/exp-logs/` 里 **0 个日志没被引用**。
- **程序号 ≠ 实验号**：稿号/行号/程序号是三套号、由台账字段连起来。例：
  - `exp:000022` → `code/exp/exp-000025.py` → 稿 `manuscripts/E/e-proof-000000.md` → `out/exp-logs/exp-000025.log` → `out/experiments/000022/exhaustion.md`（该文件题头写 `# exp:000025 的数值实验读数`，题头用程序号、目录用实验号）。
  - 完整链样例 `exp:000110`：`code/exp/exp-000156.py`（`code_hash=8b5a06ea…`，与当前文件 sha 相同）→ `manuscripts/E/e-proof-000041.md` → `out/exp-logs/exp-000156.log` → `out/experiments/000110/exhaustion.md`（题头 `# exp:000156`）；`result=supports`、`evidence_kind=proof`、`status=active`。
- 一个程序可被多条实验行复用：8 个 code_path 被多行引用（`exp-000054.py` ×3：000039/000044/000066；`exp-000103.py` ×3：000076/000083/000084；`exp-000163.py` ×2：000114/000116；等）。因此“109 个脚本 ↔ 120 条实验”不是一一对应，是**多对一可查**。

### 3.3 code 区实测到的毛边

- `code_hash` 与当前文件 sha256 前16 相等 **111/120**；不等 **9 条**（7 条 voided + 2 条 active：000075、000076）。这 9 条只能按“登记时哈希/复用程序”理解，**不能宣称 120/120 哈希全中**。
- `out/experiments/` 49 个目录：47 个 `exhaustion.md` + 2 个 `report.md`（000073、000074）。47 份 exhaustion 里 **44** 份题头程序号 = 该实验行 `code_path` 的程序号；**3** 份不同：`000044` 题头 exp:000061、`000100` 题头 exp:000138、`000112` 题头 exp:000161（这三个程序号在 `code/exp/` 里不存在）。**不要写“49/49 题头都能对上程序号”**。
- `counters.formal=3` 但 `code/formal/` 只有 1 个 `.lean`：`formal` 不是“现存文件数”，别拿它当文件数上页。

## 4. 文献库：数据存哪、多少条、字段、全文与引用键

### 4.1 分工（两份都在，各司其职）

| 位置 | 是什么 | 实测 |
|---|---|---|
| `data/literature.json` | **台账**（一行一篇；主键 `lit_id`；去重键/摘要/来源/下载回执） | 21 行，`schema_version=2`，35,533 B |
| `library/<lit_id>/<slug>.pdf` + `.txt` | **原文书架 + 抽取全文**（README：一篇文献一个号目录） | 21 个目录 `000000`–`000020`；21 PDF（合计 9,087,824 B）+ 21 TXT = 42 文件 / 10.06 MB |
| `data/relations.json` | **引文/关系台账**（`lit_id` `page_range` `quote` `quote_verified`） | 378 行；378/378 有 `lit_id` 与 `quote`；378/378 `quote_verified=true`；覆盖 18 篇 |
| `data/statements.json` | 命题的文献来源（`source_lit_id`） | 376/403 有来源；15 篇 |
| `out/package/LIT.md` + `main.tex` 参考文献 | 论文包里的文献清单/引用 | LIT.md 6,758 B；`main.tex` 36,039 B |

**一句话**：`data/literature.json` 是“身份证 + 下载回执”，`library/` 是“原文 PDF + 可回验全文 txt”，`relations.json` 是“逐字引文台账”。`data/lit_candidates.json` 0 行（无待处理候选），与 demo README 的 `literature_pending=na` 相符。

### 4.2 台账字段（21 行样本的键）

`lit_id, title, type, summary, path, processed, source_request_ids, dedup_key, doi, year, authors, venue, language, added_at, download{status,http_status,bytes,sha256,error,fulltext,note}, pages, matched, claimed_by, lease_until, mine_attempts, last_mine_error, _keys`

### 4.3 实测的“齐”与“不齐”

- **齐**：21/21 `processed=true`；21/21 `download.status=ok`、`download.fulltext=ok`；21/21 `path` 在盘上存在；**21/21** PDF 的 `download.sha256` 与 `download.bytes` 同盘上文件逐一对上（0 坏）；20 篇有 DOI；类型 J 17 / EB 4；年份 2007–2026；`_keys` 合计 **62** 条（20 篇 ×3 + 1 篇 ×2；如 000000：`doi:10.37236/7759`、`title:cyclic triangle factors in regular tournaments|2019`、`title:…|*`）。
- **不齐（诚实说）**：`authors` 21/21 为空数组、`venue`/`language` 21/21 为 null、`summary` 仅 8/21 非空。**能支撑“有全文 + 有身份键 + 有引文台账”，不能支撑“著录字段完备”**。
- 样例：`000000`《Cyclic Triangle Factors in Regular Tournaments》DOI `10.37236/7759`，2019，PDF 362,975 B / TXT 53,474 B；`000020`《A Proof of Nash-Williams' Conjecture》PDF 1,279,224 B / TXT 395,020 B（EB，DOI 10.48550/arxiv.2606.11178）。

## 5. `out/` 产物分类、样例与 events/data 一致性

### 5.1 `out/` 14 子目录（实测 545 文件 / 4.64 MB）

| 子目录 | 文件数 | 内容 / 样例 |
|---|---:|---|
| `package/` | 33 | 论文包：`main.tex` 36,039 B、`main.pdf` 244,965 B、`COMPILE-RECEIPT.json`、`MAPPING.json` 10 行 / `MAPPING.md`、`mapping-appendix.tex`、`proof-manuscripts.tex`、`LIT.md`、`ACCEPTANCE-TARGETS.json`、`main.aux`、`main.log`、**22 份 `compile-*.log`** |
| `report/` | 16 | `000000-review.md` 19,818 B；`h-review-ledger.jsonl` 43 行；`m-verdicts.jsonl`；`ASSET-BASIS.json`；6 对 `STATUS-*.json/.md`（最新 `STATUS-20261217-1540`，12 文件） |
| `vsigns/` | 56（55 封 + 1 索引） | V 签 JSON，文件名 = artifact_sha（proof_sha）；字段 `artifact_path` `artifact_sha` `count` `verdict` `ledger` `counted_by` …；样例 `a7bddb8f…json`：`manuscripts/B/b-proof-000109.md`、count 3、成立。`issued.json` 是索引（`schema=vsigns-issued/1`、`signs=55`、`updated_at=10:23:58`），**不是签信封** |
| `tasks/` | 62 | 每任务一份 `t-NNNNNN.json`；键 `task_id role action at detail outcome status payload_bytes payload_keys payload_preview payload_sha256 readings`；样例 `t-000054.json` |
| `experiments/` | 49 目录 / 49 文件 | 47 `exhaustion.md`（E 的数值读书/穷举论证）+ 2 `report.md`（000073、000074）；例 `000110/exhaustion.md` 对应程序 exp-000156 |
| `exp-logs/` | 119 | `exp-000000.log` … `exp-000177.log`（按程序号，与 E 的 119 条实验对应；样例 `exp-000025.log`） |
| `roster/` | 71 | 名册台账 `t-*.jsonl`、`-index.jsonl`、`-surfaces.jsonl`；样例 `t-000054.jsonl`（H1 的 add 记录） |
| `secretary/` | 63 | 秘书落盘 `B-t-000074.jsonl` 等（含 before/after 调用）；样例 8,852 B |
| `steps/` | 66 | 每任务步进 `t-*.jsonl`（`at role sid step task_id`）；样例 `t-000054.jsonl` 15,038 B |
| `clock/` | 4 | `state.json` 418,522 B、`waits.json`、`wake.json`、`wait_any.json` |
| `sysguard/` | 1 | `write-readings.jsonl` 13,357 B（系统自检读数，如 `spend_usd_unreconciled`） |
| `formal-logs/` | 1 | `formal-000002.steps.jsonl` 593 B |
| `invalid/` | 4 | 4 个 **0 字节** 占位 `.txt`（`…-G-step51.txt` 等） |
| `surfaces/` | 0 | 空目录 |

> README 通用模板还列了 `out/texts/`、`out/package/ACCEPTANCE.md`，**本实例没有**：`out/texts` 不存在、`ACCEPTANCE.md` 不存在。不要照 README 说“全套都在”。

### 5.2 论文包自洽样例（全部实测）

| 检查 | 读数 |
|---|---|
| `sha256(out/package/main.tex)` | `f24375cc00be0b9e…`；`COMPILE-RECEIPT.tex_sha256` 同；`documents[000000].reviewed_paper_sha256` 同；H 台账 round 28 的 `paper_sha256` 同 |
| `sha256(out/package/main.pdf)` | `e4336c7868f9ec7d…`；`COMPILE-RECEIPT.pdf_sha256` 同；`pdf_bytes=244,965` 同盘上大小 |
| 编译回执 | `engine=pdflatex`，`runs=2`，`exit_codes=[0,0]`，`pages=10`，`pdf_fresh=true`，`compiled_at=2026-12-17T15:16:40+08:00` |
| `MAPPING.json` | 10 行：definition 4 / experiment 1 / lemma 2 / proposition 1 / theorem 2；`MAPPING.md` 7,310 B、`mapping-appendix.tex` 5,529 B 同源渲染 |
| `documents[000000]` | `kind=paper`、`status=accepted`、`review_verdict=成立`、`review_rounds=28`、`reviewed_at=15:32:40`、`markdown_path=manuscripts/G/000000.md`、`claims=7` |
| `h-review-ledger.jsonl` | 43 行，覆盖 round 1–28；末行 `round=28 verdict=成立 at=15:32:41 paper_sha256=f24375cc…`（同轮 15:27:28 还有一条 `有毛病`） |
| `doc-signatures/` | 5 份；最后 `000000-6228b4586409a358-005.json`，`at=15:32:40`、`content_sha256=6228b458…`、`findings=28`；`DOC-SIGNATURES.jsonl` 也 5 行（同一序列） |
| `out/report/000000-review.md` | 19,818 B，mtime 15:39:01（晚于 15:32:40 的 accepted）；头写“轮次 29”、总体结论 `rejected`（G10 fail，pass=11/fail=1/na=3）。**与 documents 行的 accepted 并存**；引用时点名文件 |

### 5.3 events ↔ data ↔ 盘 一致性（实测）

- `data/events.jsonl`：**15,384 行 / 12,357,318 B**；op 分布 `upsert=10,319`、`commit=5,057`、`info=7`、`inherit_baseline=1`；表分布（upsert 计数）`tasks=3,511`、`counters=3,331`、`usage_ledger=2,275`、`statements=432`、`relations=378`、`experiments=120`、`dependencies=94`、`review_findings=74`、`documents=59`、`literature=21`、`conjectures=12`、`analysis_reports=9`、`attack_plans=3`。
- **重放等价样例**：events 中 `experiments/000000` 的最后一条 upsert 的 `row` 与 `data/experiments.json` 的该行，`ConvertTo-Json -Depth 20` 后**逐字相同**（含 `manuscript_sha256=c1830b65…`）。`documents` 最后事件 `status=accepted / review_rounds=28 / reviewed_paper_sha=f24375cc…` 与 data 行同；`statements/000402` 的事件行 `label` 与 data 行同（`proof_sha256=a7bddb8f…`）。
- **data → 盘**：`literature[000000].download.sha256` = 盘上 `library/000000/*.pdf` 的 sha256；`experiments[000110].code_hash` = 盘上 `code/exp/exp-000156.py` 的 sha256（全 64 位）；`documents[000000].reviewed_paper_sha256` = main.tex；上述已逐项复算。
- **清单 → 盘**：`ARTIFACTS.jsonl` 168 行去重得 97 条路径；按 `at` 取每路径最新一行，**97/97** 的 sha256 与今天文件一致（0 缺、0 不符）。历史行 sha 不同是正常版本更迭（如 `000000-review.md` 记了 26 次）。
- **数量对账**：counters 15/15 与表/文件数一致（见 §2.3-4）；`experiments` 120 行 = 119 E + 1 L 与两格 counter 一致。

### 5.4 与“干净”有关的毛边（可上页的“有秩序的副产品”，不是零副产物）

- `.miktex/` 占 25.56 MB（39 文件）在顶层；`data/.locks/locktrace.jsonl` 5.17 MB；`data/selfheal/` 17 文件 5.23 MB（时间戳快照）；`out/invalid/` 4 个 0 字节占位；`out/surfaces/` 空目录。
- `out/` 的 `compile-*.log` 22 份、`STATUS-*` 6 对、`h-review-ledger` 43 行（含同轮先“有毛病”后“成立”）、`out/experiments` 49 目录——是**按子系统/按号可回溯的历史**，不是“每个版本只剩最终版”。上页宜用“分类归位、可追溯”，避免“只剩最干净的一份”。

## 6. 可上页的 8 个数字 / 短引文 / 树片段（对照图素材）

### 6.1 文件树片段（实测数字，一屏可读）

```
my-research-6/                         1,204 files · 158.37 MB · 12 dirs + 6 root files
├─ manuscripts/    259   B110 · E119(73 num + 46 proof) · F19 · C9 · G1 · D1
├─ library/         42   21 号目录 = 21 PDF + 21 TXT · 10.06 MB
├─ code/           110   exp/109 .py + formal/1 .lean · 1.28 MB
├─ data/            37   16 表 + events.jsonl(15,384 行) + counters + inherit-ledger
├─ out/            545   14 子目录: package33 · vsigns55签+1索引 · tasks62 · exp-logs119 · report16 · exp49
├─ verifications/   60   23 命题流水 + 32 pending + 5 reviews
├─ runs/  84 · sessions/ 6 · doc-signatures/ 5 · work/ 4 · notes/ 7 · .miktex/ 39(缓存)
└─ 根: README · AGENT-PROFILES · ARTIFACTS.jsonl · budget.json · DOC-SIGNATURES.jsonl · .agentflow-workspace
```

### 6.2 八张“数字卡”（对照侧留白，不编数）

1. **“259 份手稿不是一堆文件”**：B 110 / E 119 / F 19 / C 9 / G 1 / D 1 六个角色目录；每族独立稿号，`manuscripts/` 根下 0 散文件。
2. **“110 份代码不是随手命名”**：109 个 `exp-NNNNNN.py` + 1 个 `formal-000002.lean`；120 条实验行 → 110 条 code_path，0 孤儿；119 份 exp-logs 对 119 条 E 实验。
3. **“21 篇文献三件套”**：21 台账行 ↔ 21 号目录 ↔ 21 PDF + 21 TXT；21/21 PDF sha 对盘；62 个去重键；378 条带 `lit_id` 的引文关系。
4. **“out 不是垃圾桶”**：545 文件分 14 个子目录；论文包 33 文件（22 份 compile 日志 + main.tex/main.pdf + 9 件回执/映射/附录），vsigns 55 签 + 1 索引、tasks 62、exp-logs 119、report 16。
5. **“台账对得上”**：16 表 + 15,384 事件；15/15 counter 与行数一致；168 条 artifact 最新快照 97/97 sha 对盘。
6. **“稿号 → 内容 sha → 签”**：`F/f-proof-000018.md` → 正文 sha `da9f0463…`（实算 `## 证明` 节吻合）→ `verifications/pending/da9f…jsonl` 3/3 成立 → `out/vsigns/da9f…json`。
7. **“论文 sha 一条链”**：`main.tex f24375cc…` = 回执 `tex_sha256` = `documents.reviewed_paper_sha256` = H round 28 `paper_sha256`；`main.pdf e4336c78…` 与回执同；10 页、exit `[0,0]`。
8. **“根目录干净”**：1,204 个文件里根上只有 6 个系统文件；全盘 0 个 `.tmp/.bak/-copy/scratch/draft`；最大的一级目录是 `sessions/`（6 文件 52.01 MB，事件流）与 `runs/`（84 文件 33.96 MB，每趟入参出参）。

### 6.3 可照录的短引文（都来自盘上文件）

- README：「**正文手稿：按角色分目录，一族一套稿号。**」
- README（out 子目录）：「**每个子目录只装它自己那一族产物，文件格式由该子系统定。**」
- README（library）：「**一篇文献一个号目录（library/<文献号>/<原文件名>）。**」
- README（code）：「**脚本与 Lean 源码：实验脚本与形式化代码。**」
- `manuscripts/F/f-proof-000018.md` 头：「**V 签：已签=true；判词=成立；连续=3/3；正文sha=da9f0463…；…；手稿号=000018**」
- `out/vsigns/01f0cafa…json` 的 `artifact_sha_rule`：「**不是盘上那份 `.md` 的字节 sha**」（防止把“正文sha”说成整文件哈希）
- 根 `.agentflow-workspace`：「**created_by=projects.ensure_initialized；accepted_entries=ARTIFACTS.jsonl, code, out, verifications**」

### 6.4 对照侧实测：旧流程 `analysis/` 目录（`projects\my-research-1\source\analysis`，2026-07-30）

**身份判定（请 lead 确认）**：`D:\Incubator` 下唯一名为 `analysis` 的目录；它位于 `projects\my-research-1\source\`，`source\工作报告.md` 自述「`analysis/` | 26份分析文档」，`source\paper\main_paper_final.tex` 的题名与旧流程同题（“约束图框架与 g(n)=n/2+1 的证明”）；`source` 的 mtime 为 2026-07-30，对应旧 deck 的「2026-07 历史工作区」。**它是旧流程的用户投放材料，不是 agentflow 工作区、不是 `my-research-6` 的子目录。**

| 对照项（实测，2026-07-30） | 读数 |
|---|---|
| 目录 | 26 文件 / **0 子目录** / 396,042 B（0.38 MB）；`analysis/` 内全平铺 |
| 类型 | **22 个 `.md`（5,763 行）+ 4 个 `.py`**（`analyze_v2.py` `search_indeg2.py` `target_indeg2.py` `analyze_counterexample.py`）；脚本与分析/计划同目录 |
| 命名 | 无稿号、无角色前缀；7 个文件名是收尾口吻（`final`/`complete`/`synthesis`/`breakthrough`：`final_synthesis`、`gap_closed_final`、`cycle_0_final`、`proof_synthesis`、`swap_complete_analysis`、`global_escape_complete`、`breakthrough_lex_minimal`）；4 个 plan/manifest；3 个 state/intermediate；1 个 review |
| 时间 | 文件 mtime 集中在 **2026-07-30 14:30–16:02**（同一午） |
| 索引/签/台账 | 目录内 **0** 个 README/index/ledger/sha 文件（只有 `cycle_0_manifest.md` 一个内容层面的 manifest）；全文 grep `sha256`/`vsign`/`V 签` = **0 个文件命中** |
| 旧 `source/` 整体 | **77 文件 / 4.03 MB / 6 目录**：analysis 26、code 6（3 py + 3 pyc）、data 7 json、paper **21**（**12 个 `.tex` + 2 个 `.pdf` + aux/log/out/3 md/1 py**）、review 15 md、archive 0；另有 `工作报告.md`、`task_board.md` |
| 新 `my-research-6` 同项 | 1,204 文件 / 158.37 MB / 12 目录 + 6 根系统文件；259 手稿分 6 角色目录、110 代码分 exp/formal、21 文献两件套、16 表 + 15,384 events + 168 artifact 清单 |

**可画成 4 行对照图（左旧右新，全部实测）**：

| 维度 | 旧流程 `source/analysis/`（2026-07） | 本次 `my-research-6`（2026-12） |
|---|---|---|
| 手稿/分析的落位 | 26 文件平铺 1 个目录、0 子目录；22 md + 4 py 混放 | 259 手稿分 **6 个角色目录**（B110/E119/F19/C9/G1/D1）；`manuscripts/` 根下 0 散文件 |
| 版本与编号 | 7 个 `final`/`complete`/`synthesis` 文件名并存，无稿号；哪版是终版靠文件名/时间 | 5 个编号族连号（B 000000–000109、F 000000–000018、C 000000–000008、E 73+46）；counters 水位与文件数 15/15 对账 |
| 证据/签名 | analysis 内 0 个 sha/V签/台账文件；旧 paper 里 12 tex + 2 pdf + aux/log 混放 | 110 稿头带「正文sha」并实算可复现；`verifications/` 60 + `out/vsigns/` 55 签 + 1 索引；`main.tex` sha 在回执/documents/H 台账 4 处相同；10 页 |
| 过程与清单 | 旧 `source/` 77 文件 / 4.03 MB，无事件流/清单/号段寄存器 | 16 表 + 15,384 事件 + 168 条 artifact（97/97 最新 sha 对盘）+ 84 runs + 6 sessions；1,204 文件但**有索引** |

**诚实边界**：旧 `source/` 也不是「只有一个 analysis 目录」——它另有 `paper/review/code/data`；所以 PPT 若写「旧流程所有东西都堆在 analysis/ 一个目录」会不准确。更稳的说法是：「**旧流程的 `analysis/` 里 26 份分析/脚本平铺，没有稿号、签和台账；`paper/` 里 12 个 `.tex`、2 个 `.pdf` 与 aux/log 混放**」——这是本次实测能坐实的。

## 7. 实测 vs 文档声称 / 不能说的话

| 文档说（出处） | 实测 | 结论 |
|---|---|---|
| demo README：statements 403 / experiments 120 / literature 21 / relations 378 / dependencies 94 / documents 1 / review_findings 28 | 逐项相等 | ✓ 可用 |
| demo README：论文 10 页、MAPPING 10 行、`main.pdf` 244,965 B | 10 页、MAPPING 10 行、10/10 sha 链吻合、244,965 B | ✓ 可用 |
| demo README：`h-review-ledger` 是 H 的 28 轮审校 | 台账 43 行，覆盖 round 1–28；`documents.review_rounds=28`；第 28 轮先一条有毛病后有成立 | 说“28 轮”要限定为 `documents` 字段；不要说“台账 28 行” |
| demo README：最新 status 在 15:24 | 盘上还有 `STATUS-20261217-1540`（15:40） | 文档滞后；最新是 15:40 |
| demo README / 简报：H 28 轮 accepted | `documents` 行 `accepted / 成立 / rounds=28`，H 台账末行 round 28 `成立`；但 `000000-review.md`（15:39:01）另写“轮次 29 / rejected（G10 fail）” | accepted 可用；**不要写成“所有 H 报告都通过”** |
| README：out 有 `texts/`、package 有 `ACCEPTANCE.md` | 本实例两者都不存在 | 通用模板；不要照抄“全套存在” |
| README：manuscripts 按角色分目录、library 一篇一号目录、code 是脚本与 Lean | 与实测结构一致 | ✓ 可用（结构），具体数字以本报告实测为准 |
| demo README：`my-research-6` = `projects/my-research-7` 的完整导出 | 只查了 demo 副本；未打开源目录比对 | **未验证**，引用时写“demo README 称” |
| demo README：closing 7 pass + 1 na、exit 0、$7.62 | 本次未复核（不属本主题） | 不要在本页引用为实测 |
| （文档未说）| 168 条 ARTIFACTS 仅覆盖 26 份手稿，不是 259 份全覆盖 | 不要说“每份手稿都有 artifact 行” |
| （文档未说）| `code_hash` 111/120 吻合，9 条不吻合；`manuscript_sha256` 20/119 与今日字节同 | 不要说“哈希全中” |
| （文档未说）| `out/experiments` 47 份 exhaustion 中 44 份题头程序号对得上，3 份对不上 | 不要说“49/49 对得上” |
| 旧 deck：`out/vsigns` 55 个 V 签信封 | 实测 `out/vsigns/` = **56 个文件 = 55 个签信封 + `issued.json` 索引**（`signs_count=55`）；55 个信封都有 `artifact_path`/`artifact_sha`/`count`/`verdict` | ✓ 与旧 deck 一致：**信封数写 55，文件数写 56**，别把 56 当签数 |

**不能上页的句子（已证伪或未证）**：
- “手稿和台账的 sha256 完全一致”——只有「正文sha（`## 证明` 节）」可复算；整文件字节 sha 与台账 `manuscript_sha256` 多已不同。
- “所有产物都有清单条目”——`ARTIFACTS.jsonl` 只记 26 份手稿/17 份笔记/125 份 out，不是 1,204 份全覆盖。
- “工作区零副产物、零缓存”——`.miktex` 25.56 MB、`data/.locks` 5.17 MB、`selfheal` 5.23 MB、`out/invalid` 4 个 0 字节占位、`out/surfaces` 空目录都在。
- “对照的 analysis 目录里有 N 个文件”——如果指 `my-research-1/source/analysis`，实测 **26 文件 / 22 md + 4 py / 0 子目录 / 0.38 MB**（§6.4）；若指别的 `analysis` 目录，不要套这组数。

**最稳的三句总结（可直接给口播）**：
1. “这个工作区 1,204 个文件，但根目录只有 6 个系统文件；所有研究产物按 **角色 / 稿号 / 子系统** 落进 12 个目录。”
2. “259 份手稿按 6 个角色分：B 110、E 119、F 19、C 9、G 1、D 1；每一份手稿头里都有稿族、稿号、产出者、正文 sha 和 V 签台账路径。”
3. “120 条实验不是 120 个散脚本：109 个编号脚本 + 1 个 Lean，119 份日志、49 份读数、259 份手稿、16 张台账表，靠稿号与 sha 能一行行对回去。”

## 附：复算命令（PowerShell，只读；在 `D:\Incubator` 下）

```powershell
$r='D:\Incubator\demo\my-research-6'
(Get-ChildItem -Recurse -Force -File $r | Measure-Object -Sum Length)   # 1204 files / 158.37 MB
Get-ChildItem -File "$r\manuscripts" -Directory | % { "$($_.Name) $((Get-ChildItem -File $_.FullName).Count)" }
Get-ChildItem -File "$r\code\exp" -Filter 'exp-*.py' | Measure-Object          # 109
Get-ChildItem -File "$r\code\formal" | Measure-Object                          # 1
$e=(Get-Content "$r\data\experiments.json" -Raw | ConvertFrom-Json).rows
($e | % code_path | Sort-Object -Unique).Count                                  # 110
$l=(Get-Content "$r\data\literature.json" -Raw | ConvertFrom-Json).rows
$l | % { (Get-FileHash -Algorithm SHA256 -LiteralPath "$r\library\$($_.path)").Hash.ToLower() -eq $_.download.sha256 } | Group-Object
Get-ChildItem -Recurse -File "$r\out" | Group-Object { $_.Directory.Name } | Sort-Object Count -Descending
(Get-Content "$r\data\events.jsonl" | Measure-Object -Line).Lines               # 15384
(Get-Content "$r\out\report\h-review-ledger.jsonl" | Measure-Object -Line).Lines # 43
# 正文sha 复算（F/f-proof-000018 应得 da9f046377f69e14…）：
$t=Get-Content -Raw "$r\manuscripts\F\f-proof-000018.md"; $i=$t.IndexOf('## 证明')
$b=$t.Substring($i+5); if(($j=$b.IndexOf("`n## ")) -ge 0){$b=$b.Substring(0,$j)}
[Convert]::ToHexString([Security.Cryptography.SHA256]::HashData([Text.Encoding]::UTF8.GetBytes($b.Trim("`r","`n")))).ToLower()
```

（采集端：workspace-clean，2026-12-17 16:12 +08:00；只读；报告路径 `D:\Incubator\temp\pptrework\evidence\workspace_clean.md`）
