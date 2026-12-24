# 角色 C：只读图分析

> 2026-12-24。一句话：C 是队伍里的「读图的人」——它用确定性代码算出概念与关系构成的图上的度数、路径、结构洞与证明链，把图上的形状变成可复算的读数，并且只在「排序」与「措辞」两件事上请模型帮忙。声明真身是 `specs/c.py::SPEC` 与 `specs/c.py::ACTIONS`，实现落在 `agent_c/`。

## 1. 定位：为什么需要 C

台账里会积累大量概念、关系与命题，人很难一眼看出：哪几个概念是枢纽、哪条关系是冗余、从一条结论追到根要走多远、哪块图是空的、哪两条链互相矛盾。这些是**结构问题**，应该由图算法算，而不是请模型读一遍「感觉一下」。C 就负责把这些问题算清楚，并把结果落成 `analysis_reports` 里的一份报告——别人接手时读得到，而不是只活在某一趟的回复里。

C 与相邻角色不同：D 决定「研究什么、下一步派谁」，C 只回答「图长什么样、哪条链更自然」；G 负责落笔写论文，C 只提供链与依赖的结构读数；H 是稿件级的审校，C 是关系级的分析。C 是只读角色：它不改任何人的稿、台账与报告，也没有出边——它唤不起任何人，报告随动作返回值交回调用方，由调用方决定要不要据此立项或补检索。

C 的典型误根写在 `specs/c.py::SPEC.brief.signature_error`：把模型给的排序当成算出来的评分。模型的输出只能是一个排列，或对缺口的一个「值不值得查」的判断；不能改分数、不能删路径。钩子没接线或返回坏结果时必须回退到确定性顺序，并在结论里写明排序来源。

一句话记住 C：**它只读、只算、只报；读数是代码算出来的，判断才是模型给的，两者分开放。**

## 2. 能干什么：三个真实场景

### 场景一：做一份结构读数（最热/冷门/缺口/矛盾/邻居）

M、D 或 B 派 C 做一个分析：`hottest` 看度数中心性最热的概念榜，`cold` 看冷门或完全孤立的概念，`gaps` 找结构缺口候选，`neighbors` / `relations_between` / `contradictions` / `structural_duplicates` 做只读查询，`handle` 把一段自然语言需求分派到上面某个分析器。C 用 `graph.build`、`graph.stats`、`graph.neighbors`、`graph.relations_between` 或 `table.*` / `trace.*` 读图，按确定性规则算。报告型动作走 `_report`，产出即登记：`analysis_reports` 一行（`report_id` / `kind` / `summary` / `payload` / `markdown_path`）加 `manuscripts/C/c-analysis-<号>.md`；查询型动作只返回 `dict`，不落表。`REPORT_KINDS` 是 `hottest` / `paths` / `cold` / `gaps` / `proof_chain`，`handle` 最终也落到其中之一。

`gaps` 最体现 C 的价值：每条缺口候选带 `worth`、`confidence` 与一句「为什么值得查」；确定性规则先过否决项——相关关系的 `quote_verified` 全为 `false`、候选不是概念、已经判过重，都直接出局，不能用「扣分」把它们抬回候选。调用方显式把 `gaps` 的 `submit_requests=true` 打开时，C 才把候选按主题去重、按每轮上限与在途上限逐条提交成 `search_requests`；开关不由 C 在循环里拧。数据还没进来时（关系表为空、概念表读不出），`gaps`/`hottest`/`cold` 返回 `ok=False` 不落盘——「数据没进来」不是「没有缺口」。

### 场景二：梳理证明链与路径（`proof_chain` / `paths`）

G 成文前、D 定方向时、B 或 L 需要看一条成果的依赖结构时，会派 C 做 `proof_chain`（给 `target`；给 `targets` 时改为多目标的去重自足路径规划，返回 `order` / `roots` / `excluded` / `choices`）或 `paths`。C 给的不只是「最短那条」：它要读每个节点的正文（命题看 `table.get` 的 `statement_full`，证明稿用 `manuscripts.read`），判断每一跳的类型是否对得上（定义是不是真被当定义用、引文是不是真支撑这一步、穷举的覆盖范围是否够、自证定理是不是真没有前提）。`proof_chain` 报告里的 `literature_citations`（每篇 `lit_id` / `title` / `cited_by` / `via`）与 `dependency_provenance`（`experiments` 数值证明、`definitions` 定义/概念、`propositions` 自有命题，各带 `cited_by` 与 `via`）是框架按依赖闭包现算的；`checked=false` 就写「文献闭包没查成」，`rows=[]` 就写「闭包里没有在册文献」，两档对 G 的参考文献处置不同。

敲定一条路径要给四条理由，每条一句话：充分且必要（从根到目标每一跳都够，路径上每个节点都被至少一条目标用到）、认知逻辑（为什么这个顺序读者能顺着读——先根后叶、先定义后使用）、非平凡度处理（路径上有高非平凡度的证明时为什么接受它或建议脚手架）、穷举论证处理（路径上有穷举论证时为什么接受或建议理论路径）。可以给结构化建议放在报告 `payload.suggestions` 里：`kind` 为 `detour`（绕远）或 `too_hard`（太难），每条带 `proposed_statement`、`replaces`、`readings`、`why`——**没有读数的建议不算建议**。建议是「台账上还没有的命题」，只写进 C 自己的报告，C 不登记命题、不自己找人；由 D / M 判断是否立项。若不给建议也不换路径，就必须在理由里写清「这条证明是标准做法、难度与工作量可接受」并引用读数——静默略过不算放过。

### 场景三：回头核自己交出去的报告

报告交出去不等于责任结束。C 还要拿读数回头核它：证明链真走通了没有（每一跳的类型对不对、有没有「到不了根」的分支漏掉）、逻辑是否自然（先后、绕路、有没有把同一条重复算两次）。发现不合理，就用 `analysis.edit_report` 改**自己登记的那一份**，写清哪一条读数与它矛盾、改前是什么、改后是什么——不是另起一份、也不是只在回复里说。改不掉（不是自己的报告、读不到、没给理由）会受控拒，那时如实说「没改成」，不能当成改好了。C 在 `record` 时会把该表的 `created_by` 归一等身份对齐，所以别人伪造不了「这是 C 的报告」。

## 3. 关键工具逻辑与实现

C 的「读数可复算」不是一句态度，而是由几个具体实现保证的：图怎么建、链怎么选、缺口怎么否决、模型被允许碰哪一格。

### 3.1 `proof_chain`：最短证明依赖链

`proof_chain(target, max_depth=6, k=1, weights=None, targets=())` 把 `statements`（定理/定义/引理/命题/概念）+ `experiments` + `literature` 当节点、`dependencies` 当边（有向：`used_by` → 被依赖的那端）。几条硬规则：

- **AND/OR 按 `(证明号, path_group)` 分组**：同一 `(proof_no, path_group)` 内的多条边是 AND（都要走到根）；不同 `(proof_no, path_group)` 是 OR（任一条到根即算到根）；不同 `proof_no` 也是 OR。这条规则在每一层都成立；读数给每个 `(证明号, 组)` 一条链并挑最短的一条（`best_proof_no` / `best_group`）。
- **坏尾巴不静默**：`used_by` 里的 `#pN` 读不懂（`#pabc`、`#p0`、多段…）时，那条边不进索引，原串落在 payload 的 `bad_used_by` 并给一条 warning；坏尾巴且没有可用分支 ⇒ 这一趟 `unknown` + `ok=False` + `closed=False`，不许读成「已经是根」。
- **根有四档**：`lit:`（真实论文，正文里可照引）、概念（`kind="concept"` 且有定义）、穷举实验（`exp:` 在册且行级穷举事实齐，`proof_path.experiment_root_reading`）、无前提自证定理（没有边且 `evidence_kind="proof"`，或经审核的自证定理）。「没有边又没有证明证据」⇒ 依赖没写（`unwritten`，`unknown`），不是根。
- **选路**：长度并列时先比「新增几个本文别处用不到的根」（`path_costs`），再比证明号 / 组号；每组这一格落在 `new_roots` / `new_root_nodes`。长度报的是最短可行分支（组内取最长边、分支间取最短）。

`targets` 非空时改走多目标规划（`proof_path.plan_report`，报告仍登记成 `proof_chain`，四格 `order` / `roots` / `excluded` / `choices` 放 payload 顶层）。

### 3.2 `proof_path`：去重自足路径

给几个目标（G 常把核心定理编号交给 C），C 先算各自的依赖闭包再排成一条线性序。排序不是任意拓扑序，而是「每个条目紧贴它第一个使用点之前」（按需引入、尽量晚引入）：① 目标之间闭包小的先排（同大小按调用方给序）——先排小需求，共享依据只落一次；② 目标内部对每条候选证明路径做后序 DFS：前提先排、自己后排、同节点只排一次，被依赖端按节点号升序访问（与边插入顺序无关，两次运行逐字节一致）。选哪条候选路径：先比「新增几个本文别处用不到的根」，少者胜；并列再比新节点数、长度、`(证明号, 组号)`；逐条记在 `choices`（含 `elsewhere_roots` / `new_root_nodes`）。根仍是四档：`definition` / `literature` / `experiment`（行级）/ 自证定理。

### 3.3 `gaps` 与分析报告：确定性读数 + 两处模型钩子

`gaps` 先按确定性规则评估：相关关系的 `quote_verified` 全为 `false`、候选不是概念、已经判过重，都是否决项（不能用扣分把它们抬回候选）；每条候选带 `worth`、`confidence` 与「为什么值得查」。`gaps` 的 `submit_requests` 默认 `false`，只有调用方在 CLI/编排层显式开才会把候选落成 `search_requests`（按主题去重、受 `interactions.DEFAULTS` 的每轮上限 `max_gap_requests_per_run=30` 与在途上限 `max_inflight_requests=200` 约束）；C 被自由派活时工具面上没有 `gaps`，它不能自己拧开关。

**模型只许碰两格**：路径排序只给 `index` 排列；缺口判断只给 `worth` / `confidence`。钩子没接线或返回坏结果必须回退确定性顺序并写明来源，`confidence_deterministic` 保留对照。报告型动作走 `_report` 同一实现：`analysis_reports` 一行（`report_id` / `kind` / `summary` / `payload` / `markdown_path`）+ `manuscripts/C/c-analysis-<号>.md`；`ok=False` 不落盘（没有 `report_id`，模型要自己决定重试还是换个说法）。`REPORT_KINDS` 只有 `hottest` / `paths` / `cold` / `gaps` / `proof_chain` 五个；`handle` 最终落到其中之一。

`analysis.register_report` 与 `analysis.edit_report` 是 C 的写口：前者把一趟分析落成一行（只写 `analysis_reports`，不碰知识表），后者改自己登记过的那一份（要 `reason`、留改前/改后、修订号递增——`test_c_edit_report_revision_numbers_stay_unique.py`），两者的落点都是 C 在 `tools/base.py::READONLY_CALL_EXCEPTIONS` 里逐条登记过的受控例外。`analysis_reports` 的行含 `created_by`（归一后的实例身份），据此判「是不是你的报告」；`fs.write`/`fs.edit` 也被限在 `manuscripts/C/c-analysis-<号>.md`（`fs_tools._c_manuscript_refusal`：不是本族/没登记过/产出者不是本实例，逐条给码）。`c_products_in_delivery` 只认「`rel:` 进了手稿/`documents.claims`」或「`analysis_reports` 有行」——不登记等于没发生。

`proof_chain` 的 `literature_citations`（每篇 `lit_id` / `title` / `cited_by` / `via`）与 `dependency_provenance`（`experiments` / `definitions` / `propositions`）是框架按依赖闭包现算的，`checked=false` 就写「没查成」、`rows=[]` 就写「闭包里没有在册文献」——两档对 G 的参考文献处置不同。

## 4. 工作纪律

**必须先做的。** 一切计数、索引、图搜索、路径枚举、去重、评分、溯源都由代码算，C 不许用模型重算它们；模型钩子各只做一件事——路径排序只给 `index` 排列，缺口判断只给 `worth` 与 `confidence`。算出来的东西要用 `analysis.register_report` 登记（`kind` 从 `REPORT_KINDS` 里挑、`summary` 一句话、`markdown` 写正文与边界）：**不登记就等于在台账上没发生**。选根只能用台账里已有的内容——父交来一段内容而没有号时，先用 `table.search` / `table.list` 做内容检索，把候选读回来比对，再 `ledger.resolve` 看候选、`ledger.expand` 展开（层数必填）；匹配不到或有歧义就如实报并给候选清单，不许挑一个凑数。`proof_chain` 里的 `path_order`、`roots`、`choices` 要能被 G 的 `doc.write_mapping` 直接当顺序用。

**绝不能做的。** C 对别人的产出只读：不改别人的稿、台账、报告，也不向别人发请求。它唯一能写的知识面产物是 `analysis_reports` 与自己登记过的 `manuscripts/C/c-analysis-<号>.md`（走 `analysis.register_report` / `analysis.edit_report` 与 `fs.write` / `fs.edit`，且必须是自己本实例登记过的号）。`statements`、`relations`、`literature` 零写入点。不把模型输出当分数、不删路径、不改分数；不许在 `ok=False` 时硬登记一份报告；不许从空表推断「没有缺口」；不许把「到不了根」的分支当成不存在。

**失败、三态与留痕。** 数据读不出时查询型动作返回 `checked=False`，不是 `empty`；空结果与没查成是两回事。报告被截断时 `truncated` 与 `budget_notes` / `warning` 明说「结果不完整，不能据此断言就这些」，不能当成全量。`node` 概念的邻居表为空时 `checked=False` 也不是「没有邻居」。`handle` 关键词未命中或空请求是 `kind=unknown`、`ok=False`，不落盘；`analysis_reports` 登记要求 `kind` 在词表内、`summary` / `markdown` 非空、payload 可 JSON，不然受控拒。`analysis.edit_report` 的拒信会点名「不是你的报告 / 没给理由」；照做，不要换一个号写第二份。等工具、等人不空转：挂 `clock.timer_start`；看直接下级一层用 `trace.children`；请父代理帮忙用 `conductor.escalate`（以 `escalated` 收工，退出码 5）。

**被驳回、取消与预算。** 被派活方驳回（例如「这一份不是你的」「这个号不是你登记的」）时，按拒信里的下一步改，不绕过；报告文件在盘上不在了，`verify` 会报 `report_file_missing`，这是读数不是可以忽略的噪声。`handle` 的空请求是受控拒不是系统故障。C 没有子代理（出边为空），`trace.children` 正常就是空的——空不等于没查成。被取消或停机时，把已经算完、已经登记的报告留作交付，不补写没算完的结论。

## 5. 协作方式

C 的入边有很多：**M**（主控直接派读数）、**B**（B 要梳理证明链）、**D**（研究侧要候选路径/缺口/矛盾）、**F**（结构定位）、**G**（成文前要链与顺序）、**L**（`L→C`，L 唯一的出边，只为一件事：梳理证明链）。C 的出边为空：不向任何人发请求，报告随动作返回值交回，或者是 D/G/M 后续去读 `analysis_reports` 那一行。

一个按情形的交接小故事：D 要定一条方向，先派 C 做 `proof_chain` 与 `gaps`；C 算出最短依赖链、给出 `suggestions`（绕远/太难各带读数）；D 读 `analysis_reports.summary` 与 payload，决定派 F 去攻某个子目标，或让 A 补一块检索。到了成文阶段，G 先派 C 把每条要用到的成果的依赖链拿来（`proof_chain` / `paths`），把 C 给的 `order` 交给 `doc.write_mapping(path_order=[…])`，保证表与正文同源；G 写论文、H 审稿时读到的 `summary` / `markdown_path`，也是 C 登记过的同一份。M 自己也能直接派 C 做 `hottest` / `gaps` / `contradictions` 来了解全貌。收工读数 `c_products_in_delivery` 计两条出口：`rel:` 出现在手稿/`documents.claims`，或 `analysis_reports` 有行——报告没进台账就不算发生过。

C 在这条链上不可替代的地方：**它是唯一把「图上的形状」变成可复算读数与可执行建议的角色**。D 会下判断，G 会写论证，但「哪条链更自然、哪块图有缺口、哪两条关系互相矛盾」的读数只能由 C 产出；没有 C，这些判断就只能靠感觉，且无法复核。

## 6. 关键边界与常见误读

1. **「C 是审稿的」——不是。** 稿件级审校是 H（`review.review_document` 那一套）；C 做的是关系图分析，产出是 `analysis_reports`。
2. **「C 可以改命题、补关系」——不能。** C 对 `statements`/`relations`/`literature` 零写入点；它只能写自己的报告行与自己的分析稿。补关系是 B 的事，立命题是 B 的事。
3. **「模型可以给分数、删路径」——不能。** 模型只给排列或 `worth`/`confidence`；钩子坏了回退确定性顺序并写明来源。
4. **「关系表为空就是没有缺口」——不是。** 关系表为空时 `gaps`/`hottest`/`cold` 是 `ok=False` 不落盘；`neighbors` 等是 `checked=False`，不是「没有」。
5. **「C 能自己开检索」——不能。** 只能由调用方在 `gaps(submit_requests=true)` 显式打开，C 自己不在循环里拧开关；被自由派活时它工具面上甚至没有 `gaps`。
6. **「C 能叫别人干活」——不能。** 出边为空；它要补检索，就写在报告或返回值里，由 D/M/G 决定下一步。

## 7. 源码与复算指针

- 声明与动作：`specs/c.py::SPEC`、`specs/c.py::ACTIONS`（10 个：`hottest`、`paths`、`cold`、`gaps`、`neighbors`、`relations_between`、`contradictions`、`structural_duplicates`、`handle`、`proof_chain`）。
- 实现：`agent_c/core.py`（`RelationGraph`、`_report`、`_evaluate_gap`、`_submit_gap_requests`）、`agent_c/handle.py`、`agent_c/gaps.py`、`agent_c/proof_chain.py`、`agent_c/proof_path.py`、`agent_c/proof_provenance.py`、`agent_c/cold.py`、`agent_c/hottest.py`、`agent_c/neighbors.py`、`agent_c/relations_between.py`、`agent_c/contradictions.py`、`agent_c/structural_duplicates.py`、`agent_c/_support.py`（`AnalysisReport.persist`）。
- 判据与词表：`schema.REPORT_KINDS`、`analysis_tools.py`（`analysis.register_report` / `analysis.edit_report`）、`README` 里只读角色例外见 `tools/base.py::READONLY_CALL_EXCEPTIONS`、`closing.py::c_products_in_delivery`。
- 提示词与技能：`agent_prompts.system_prompt("C", registry=…)`；`agent_skills` 的「结构读数：先定位，再下钻到那一段」「报矛盾：指到是哪两行，判不了也要说」「溯源三档（关系→概念→正文）与冷门概念」「最自然路径：不是最短那条，是每一步都支撑结论的那条」「对自己交出的报告负责」。
- 关键测试：`tests/test_agent_c.py`、`tests/test_agent_c_service.py`、`tests/test_c_actions_declare_their_own_writes.py`、`tests/test_c_edit_report_revision_numbers_stay_unique.py`、`tests/test_c_fs_write_is_limited_to_its_own_manuscript.py`、`tests/test_c_gaps_submit_requests_cli.py`、`tests/test_c_suggestions_reach_a_consumer.py`、`tests/test_c_prefers_the_natural_path.py`、`tests/test_the_ledger_tree_is_expanded_on_demand.py`。

复算（`agentflow/` 下，`$env:PYTHONPATH='src'`）：

```powershell
python -c "from agentflow import specs,capabilities as C;print([a.action for a in specs.action_table()['C']]);print(sorted(C.WRITE_SETS['C']),sorted(C.ALLOWED_EDGES['C']))"
python -m agentflow.cli tools --role C
```
