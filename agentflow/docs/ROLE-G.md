# 角色 G：论文与手稿撰写

> 2026-12-24。一句话：G 是队伍的「落笔位」——它按论证结构把台账里的结论写成可审校的稿件与论文（`kind` 为 `paper`/`survey`/`note` 的 `documents` 行、`out/package/main.tex` 与 MAPPING 三份）。**G 不是 `documents` 的唯一写者**：D 的 `write_report` 也落 `kind="research"` 的 `documents` 行，H 改状态与审核轴。声明真身是 `specs/g.py::SPEC` 与 `specs/g.py::ACTIONS`，实现落在 `agent_g/`。

## 1. 定位：为什么需要 G

台账里有一行行的结论与证据，但「一行行」不是论文。要把它们变成读者能顺着读的文本，需要决定：哪条是主线、哪条是支撑、每条断言该用多强的语气、定义从哪来、文献怎么引、哪个实验只是交叉验证而不是证明。这件事如果交给写证明的人或做研究的人顺手做，最容易出的错是把「有一条数值支持」写成「这条已经成立」。G 的职责就是让**论证的结构**与**证据的强度**对齐。

G 与相邻角色的区别：D 负责研究本身，G 只汇编已有结论；H 审稿，G 不改 H 的发现内容、只改稿；V 判证明，G 不判数学、不发签、也不自报等级；B 管命题台账，G 只读。G 的典型误根写在 `specs/g.py::SPEC.brief.signature_error` 里：把「有一条数值/交叉验证支持」说成「这条断言已经成立」。

一句话记住 G：**它写的是「证据够不够写成这个强度」，不是「这个结论对不对」；该多强的断言，由证据说了算。**

## 2. 能干什么：三个真实场景

### 场景一：写一份研究/进展手稿（`compose_claim` → `build_document` → `revise`）

用户说「整理一下」「写份报告」，题面没说要论文时，G 的产出是 `documents` 里的研究或进展手稿（`kind` 取 `note` / `survey`，不是去动 `out/package/main.tex`）。一条断言一行：`compose_claim` 要 `text`、`citations`、`evidence_kind`、`section` 四样，`citations` 至少一项（`stmt:` / `lit:` / `exp:` 等），`kind` 从 `CLAIM_KINDS`（定义/定理/命题/引理/推论/例/注/反例）取，`status` 从 `CLAIM_STATUSES`（证/验/待精化/作废）取，`allowed_use` 从 `ALLOWED_USE_KINDS` 取；还需要证据档位、可选 `scope_caveat` 等。`build_document` 落一行 `documents`（带 `kind`、`title`、`claims`）并渲染 `manuscripts/G/<doc_id>.md`；`out_path` 只写渲染落点，既有且不属于任何 `documents` 行的文件拒绝覆盖。`render` 只返回文本不落盘，`refresh_markdown` 按库里当前数据重画。`revise` 按 H 的发现改稿：`fixed_findings[]` / `new_claims[]` / `note`，把稿推成 `revised`——删了哪段、并进谁、为什么，写进 `fixed_findings` 或 `note`，光在心里「说得出为什么」不算留痕。

### 场景二：成文阶段写论文（`main.tex` + `MAPPING` + `paper_compile`）

只有全部方向落定、且用户要论文时，M 才派 G 进入成文阶段。顺序是四步动作：先 `doc.build_document` 落一行 `documents`（H 审的对象；不落会被 `paper_not_registered` 挡），再派 C 把每条要用到的成果的依赖链拿来（`proof_chain` / `paths`，把 C 给的 `order` 交给 `doc.write_mapping(path_order=[…])`，保证表与正文同源），然后 `doc.write_mapping` 写 `MAPPING.json`、`MAPPING.md` 与正文附录（先出表再写正文；`write_mapping` 的 `rows` 每行六格必填：`kind`、`label`、`env_no`、`ledger_id`、`proof_no`、`file`，加条件必填如 `numeric_evidence` / `exhaustion_note` / `lean_file` / `lean_target` / 索引四格；`doc.mapping_cells` 只读现算），最后 `doc.paper_compile` 编出 `main.pdf`。论文正文由 G 用 `fs.write` / `fs.edit` 写在 `out/package/main.tex`，写前写后都要 `fs.read` 读回核。附录由唯一 `mapping-appendix.tex`（`\input`）与固定 `ai-disclosure.tex` 生成；AI / agentflow 声明由框架自动生成，不手写、不与它矛盾。

正文的定理/引理/命题结构以 B 台账登记的命题为准：一条命题对一个定理类环境，证明用那一行的 `proof_text`；L 的形式化产物只作「这一条命题的形式化已验证」的凭据，其内部的 lemma/step 分解不进正文。数值实验定理的证明栏有三块、作者是 E（穷举那一档）。语言是硬线：这批论文写英文就整份英文（正文、标题、页眉、定理与证明抬头都同一种语言）；正文里不出现内部编号 `stmt:` / `exp:` / `lit:` / `rel:` / `eval:` / `doc:`——它们只在 MAPPING 与附录；计算证据只进 `Appendix A: Computational evidence`；长路径、长哈希要可断行。定义必须来自台账 active 的 `concept`/`definition` 行：`definition` 行要挂 `kind="definition"` 的映射、在正文里写成 `\begin{definition}` 环境；被映射命题的现行证明引用到的 active 概念必须有定义行覆盖，否则 `DefinitionCoverageError`。缺定义时 G 通过 `G→D` 召 D 去生产（D 可派 F 起草、B 登记 / V 签），等台账 active 再写；G 不自造、不拿 theorem 顶替。写前门 `papermapping.paper_quality_problems` 会拦：定义排在第一个定理类环境之后、完整论文形态下引理从未被 `\ref` 引用、label 重复、同一 proof 内近似重复的步骤、正文出现台账/审计元话语（如「first stated here」「registered elsewhere」）——只在完整论文形态下生效。

### 场景三：接 H 的 findings 改稿，再送 H 复审

G 写稿后派 H 审（`G→H`）：`H.review` 落 `review_findings` 并写 `documents.status` 与 `review_verdict`（`成立`/`有毛病`）。G 读 findings，逐条 `revise`；H 的 finding 的 `kind`/`level`/`target`/`evidence`/`message` 一个字都不许动，G 只能改 `status` 与 `resolution_note`——那是 H 的判断依据。改完必须送回 H 复审（`verify_fixes` 或重审），未复审不许交差：收工门 `reviewed_current_rows` 数的是现行版本被审校记录钉住的稿件份数，`accepted` 还须一条签名钉住那一版（`CODE_ACCEPT_WITHOUT_PIN`）。H 若显式给 `close_as="unresolved_review"`，稿子置 `unresolved_review` 交人复核；G 不能自己把「有毛病」改写成通过。

## 3. 关键工具逻辑与实现

G 的工具面（55 件）里真正落库/落盘的就几件：`doc.compose_claim`、`doc.build_document`、`doc.register_dependency`、`doc.write_mapping`、`doc.mapping_cells`、`doc.paper_compile`、`doc.scan_claim` 与 `fs.write`/`fs.edit`。这一节按「一条断言 → 一份稿 → 一张表 → 一篇论文」的顺序拆。

### 3.1 `compose_claim` / `scan_claim`：一条断言要过什么

`doc.scan_claim` 是唯一判据（G 与 H 共用），`compose_claim` 构造时就走它：① `citations` 非空（FC-02，一条断言至少一条引用）；② `evidence_kind="cross_check"` 的断言必须自带 `disclaimer`（「数值交叉验证，不构成证明」）——由结构强制、构造期自动补，不靠人记得写（FC-22）；③ 否定型断言必须给 `negation_kind`（FC-25，「未证明」≠「已证否」）；④ 过度声称（如非 proof 断言里写「已证明」）在构造时抛错。`compose_claim` 还收 `status`（`证`/`验`/`待精化`/`作废`）、`allowed_use`（`主结果`/`Remark only`/`移入 open`）、`section`、`evidence_kind` 与 `scope_caveat`。`evidence_kind` 是历史列；等级由 `evidencebits.derive_grade` 按证据位现算——G 要写对的是「等级 + 引用」，不是自己挑一个档。

### 3.2 `build_document`：四闸、一行、一份 markdown

`doc.build_document` 依次过四道闸：① 成文门 `researchbase.writing_gate`（与 `doc.write_mapping` 同一处判据——稿/论文的签与地基）；② 逐条 `scan_claim`；③ 核 citations 指得到台账已有的号；④ 核 proof 证据锚。四闸都过才写库：`documents` 一行（`doc_id`、`kind` ∈ `DOC_KINDS`、`title`、`claims`、`sections`、`open_problems`、`owner_task`/`owner_instance`）并渲染 `manuscripts/G/<doc_id>.md`。`claims` 至少 1 条；`out_path` 只写渲染落点，既有且不属于任何 `documents` 行的文件拒绝覆盖（防止把别处的稿覆盖掉）。`render` / `refresh_markdown` 只读式渲染或按库里当前数据重画，不改数据行。`register_dependency` 的 `closed` 必须核到已入库来源（否则 `dangling_dep`）；`source_stmt_id == 当前命题号` 的自环被拒。

### 3.3 `write_mapping` / `mapping_cells` / `paper_compile`

`doc.write_mapping` 是 MAPPING 三份的唯一写口（转发 `papermapping.write_package`）：先出 `MAPPING.json`、`MAPPING.md` 与正文附录（`mapping-appendix.tex`，由 `\input` 引入），再写正文、最后 `doc.paper_compile` 编 `main.pdf`——顺序不能倒。每行六格必填 `kind` / `label` / `env_no` / `ledger_id` / `proof_no` / `file`，条件必填 `numeric_evidence` / `exhaustion_note` / `lean_file` / `lean_target` 与索引四格（`evidence_kind` / `evidence_path` / `evidence_sha256` / `v_signature`）；数值实验定理行的证明栏三块、作者 E。`doc.mapping_cells` 是只读现算：给它 `project` 与命题号（`statement_id="000004"` 或 `"stmt:000004"`，多证明带 `proof_no`），直接取该行的对应表格子，不自己拼；值以 `cells` 为准，取不到按 `problems` 缺口报。`doc.paper_compile` 产 `out/package/main.pdf` 与编译回执；AI/agentflow 声明由 `write_mapping` 自动落 `ai-disclosure.tex` 并补 `\input{ai-disclosure}`，不手写。

**三份同源与档位**：`MAPPING.json` 顶层记录生成时的 `lean_enabled`（`papermapping.LEAN_MODE_FIELD`）；`MAPPING.md` 与附录按生成档渲染，读侧 `mapping_reading` 按 json 记录的档位对拍，不随读者当下的 Lean 档漂移。旧包缺字段时接受两种占位渲染任一种；手改仍判 `md_drifted`；正文附录与 json 渲染不一致判 `mapping_paper_mismatch`。附录英文说明限 600 字（现 588）、中文 288 字；`_appendix_file_cell` 让定义行 `file` 取 `main.tex`（`write_mapping` 对空 `file` 补 `PC.TEX_NAME`），数值定理行的 `file` / `numeric_evidence` / `exhaustion_note` 按通道核。`lean_file`/`lean_target` 只在 formal 通道填，空通道时两格必须为空。

### 3.4 定义覆盖与论文写前门

`definitioncoverage.ledger_definition_coverage` + `blocking` 是定义覆盖的唯一判据（写前门与读侧 `mapping_reading` 共用）：① `definition` 映射行必须指向 active 的 `concept`/`definition`（`invalid_definition_rows` ⇒ `mapping_definition_invalid_row`）；② 论文有定义节而节内 0 个 `\begin{definition}` 环境 ⇒ `mapping_definitions_not_envs`；③ 被映射命题的现行证明引用到的 active 概念没被 `definition` 行覆盖 ⇒ `mapping_definition_uncovered`；④ 被引用的概念不是 active ⇒ `mapping_definition_blocked_referenced`（补 definition 行也不行）。写口在落盘那一刻查，`DefinitionCoverageError` 整笔拒；`definitioncoverage.abandon_reference_guard` 是放弃之前的读侧一问（仍被 MAPPING/`path_order`/正文/在册证明引用的不能放弃）。

`papermapping.paper_quality_problems` 在写 MAPPING 前查体例红线：定义排在第一个定理类环境之后（`definitions_not_envs` + 定义顺序）、完整论文形态下引理从未被 `\ref` 引用、label 重复、同一 proof 内近似重复的步骤、正文出现台账/审计元话语；只在完整论文形态（≥3 个定理类环境 + 有 theorem + `\begin{proof}`）时生效（不抢旧顺序夹具）。`PaperQualityError` 是写前门整笔拒。正文的定理/引理/命题结构以 B 台账为准（`WRITING_SCOPE` / 关档 `WRITING_SCOPE_NO_LEAN`）：一条命题对一个定理类环境、证明用该行 `proof_text`；L 的形式化产物只作「这一条形式化已验证」的凭据，内部 lemma/step 不进正文；正文不写内部编号（`stmt:`/`exp:`/`lit:`/`rel:`/`eval:`/`doc:` 只在 MAPPING 与附录）；计算证据只进 `Appendix A`；英文论文整份英文、长路径与长哈希可断行。

### 3.5 `revise`：按 H 的 findings 改，改完送复审

`doc.revise` 收 `fixed_findings[]` / `new_claims[]` / `note`，把稿推成 `revised`，并把 `review_verdict` 与 `reviewed_paper_sha256` 清空、`review_rounds` 取 `max(旧, 1)`——所以改完不重送 H，审核轴就是「未审」，不是还钉着旧版；对 `review_findings` 只能改 `status` 与 `resolution_note`（H 的判断依据 `kind`/`level`/`target`/`evidence`/`message` 一个字都不许动），改法写进 `fixed_findings`/`note`；`revise_gates` 是修订前的闸（新断言同样过 `scan_claim` 与引用核；只标 `fixed`、正文一个字没改会拒 `finding_target_not_revised`）。改完必须送回 H（`verify_fixes` 或重审）：`reviewed_current_rows` 数的是现行版本被审校记录钉住的稿件份数，`accepted` 还须一条签名钉住那一版（`CODE_ACCEPT_WITHOUT_PIN`）。`hreviews` 的版本身份按论文正文 sha 判：`unreviewed`（无裁决；`revise` 后回到这里）/ `current` / `stale`（若 G 用 `fs.edit` 直接改了正文而没重送 H，旧裁决还钉在旧 sha 上）/ `unknown`。

## 4. 工作纪律

**必须先做的。** 每条断言至少一条引用；引用必须指得到台账已有的号；断言只能声称它所引实验的 `result` 支持的东西（引 `inconclusive` 的实验就写成「没得出结论」并给 `is_negative`/`negation_kind`，或者先派 D 安排 E 跑出真给出 `REPRO_RESULT:` 的实验）；引用一条方向相反的 `refutes` 实验比不引更坏。研究型手稿要引它据以立论的那几篇文献（`lit:`）；核一条引文是否真支撑，是 H 与判据的事，G 不自认通过。写论文前先派 C 把 `proof_chain` 拿来；`write_mapping` 之前把表与正文对齐；定义必须来自 active 台账；写稿后必须派 H。

**绝不能做的。** 不判真假、不自报等级、不发签；不新增没有证据的论断——想说的话没证据，回头要证据或删掉，不把话说软到没人能反驳；不自己造定义，也不把定义挂到已 abandoned 的概念上；不在论文正文里写内部台账号；不手写 AI 声明；不跳过 H 就交差；不动 H 的 finding 内容；不自己去找 A/E/F——`ALLOWED_EDGES["G"]` 只有 `C / D / H`，直接召唤会被判 `forbidden_edge`；缺材料要走 D，不是绕过 D；形式化要不要做由用户指定，指定后由 B 逐条安排，G 按回执取用那一条结论。题目没说「整理成论文/交付论文/稿件」时，不写 `out/package/main.tex`。

**失败、三态与留痕。** `compose_claim` 的 `citations` 少于 1、claim 的字段不合词表会被受控拒；`register_dependency` 的 `closed` 必须核到已入库来源（否则 `dangling_dep`），`source_stmt_id == 当前命题号` 的自环被拒；`build_document` 的 `claims` 至少 1 条，`out_path` 覆盖既有且不属于任何 `documents` 行的文件会被拒；`write_mapping` 缺必填格或表与正文对不上，会落成 `mapping_*` / `md_*` / `mapping_paper_mismatch` 的读数（附录与 json 渲染不一致是 `mapping_paper_mismatch`，手改是 `md_drifted`）；定义缺口折成 `mapping_definition_uncovered` / `mapping_definition_blocked_referenced` / `mapping_definition_invalid_row` / `mapping_definitions_not_envs`；`PaperQualityError` 与 `DefinitionCoverageError` 都是写前门整笔拒，不是警告。`evidence_kind` 只是历史列，等级由 `evidencebits.derive_grade` 现算——G 要写对的是等级与引用，不是自己挑一个 `evidence_kind`。没有证据的判断不写进稿件；确要写就进待办或缺口。

**等待、取消与预算。** 等 H 的审阅或复审结果不要用 `fs.read` 反复猜，挂 `clock.timer_start`（等一段时间或等某个名册名 / 任务）；`trace.children` 看自己直接下级一层；要请父代理帮忙用 `conductor.escalate`；不再需要的孩子板项用 `conductor.void_items(item_ids=…, why=…)` 撤销。预算或墙钟到点时，把已经完成的稿、表格与证据留下，把未完成的缺口如实写进交付，不补写没有的结论。

## 5. 协作方式

G 的入边只有 **M**（全部方向落定后统一派 G 成文）；出边是 **C、D、H**：请 C 梳理证明链、请 D 补定义/补逻辑/要证据、请 H 审稿。G 不直连 B/E/F，相关缺口都经 D 转达。

一个按情形的交接小故事：M 认为方向已经落定，派 G 写论文 → G 先派 C 拿 `proof_chain`（`order` 与依赖链、文献闭包、`dependency_provenance`）→ G 写 `out/package/main.tex`，发现正文要用一个台账里还没有的定义 → 暂停那一段，用 **`summon` 形状**召 D 去生产（D 派 F 起草、B 登记、V 签）→ 拿到 `stmt:<号>` 与 active 概念后写成 `\begin{definition}`，并加 `kind="definition"` 的映射行 → 写 MAPPING 三份并 `doc.paper_compile` → 派 H 审 → H 落 findings（`overclaim`、缺定义、`mapping_*`、体例问题等）→ G `revise` 逐条改并把改法写进 `fixed_findings`/`note` → 再送 H `verify_fixes` → H 判 `成立` 并写审核轴与 `documents.status` → 收工门 `reviewed_current_rows` 与环境读数由 M 的 `conductor.closing` 统一读。若 H 发现实验号在台账里查不到，G 召 D 补 E 的读数；G 不自己改别人的实验或证明。

G 在这条链上不可替代的地方：**它是 `paper`/`survey`/`note` 这三类 `documents` 正文行、`out/package/main.tex` 与 `MAPPING` 三份的主要写者**（`kind="research"` 的 `documents` 行归 D 的 `write_report`，状态与审核轴归 H）。D 有结论，H 有判断，V 有签；把它们按论证结构组织成一篇可读、可审、每条断言有来路的论文，是 G 的活。

## 6. 关键边界与常见误读

1. **「G 能自己写定义」——不能。** 定义只能来自 active 的 `concept`/`definition` 行；缺定义召 D 生产。G 能写的是 `\begin{definition}` 环境与映射行，不是概念本身。
2. **「G 判数学对错、自己定等级」——不。** 数学对错由 V 的签与证据位现算；G 写的是等级与引用，不是判真假。H 审稿、V 签证明。
3. **「G 可以先写论文、证据后补」——不行。** 论文只在成文阶段写（全部方向落定、用户要论文）；缺证据、缺定义、缺实验就把缺口交给 D，不把话写软。
4. **「正文里可以写 stmt:/exp: 号」——不可以。** 内部编号只出现在 MAPPING 与附录；正文只写数学。计算证据只进 `Appendix A`。
5. **「G 可以改 H 的 finding、自己宣布修好了」——不行。** G 只能改 `status` 与 `resolution_note`；修没修好由 H 重跑 `verify_fixes` 判。
6. **「写完就算完」——不。** 要经 H 审到 `accepted`（或明确的 `unresolved_review` 交人复核），并落 `documents` 行、MAPPING 三份与 PDF。

## 7. 源码与复算指针

- 声明与动作：`specs/g.py::SPEC`、`specs/g.py::ACTIONS`（7 个：`compose_claim`、`register_dependency`、`build_document`、`render`、`refresh_markdown`、`revise`、`write_mapping`）；写作范围在 `specs/g.py::WRITING_SCOPE` 与 `WRITING_SCOPE_NO_LEAN`。
- 实现：`agent_g/compose_claim.py`、`agent_g/build_document.py`、`agent_g/register_dependency.py`、`agent_g/write_mapping.py`、`agent_g/revise.py`、`agent_g/revise_gates.py`、`agent_g/render.py`、`agent_g/refresh_markdown.py`、`agent_g/hard_to_prove.py`。
- 判据与词表：`papermapping.py`（`paper_quality_problems`、`PaperQualityError`、`DefinitionCoverageError`、`write_package`、`mapping_reading`、`LEAN_MODE_FIELD`、`_appendix_file_cell`、`mapping_paper_mismatch`、`md_drifted`）、`definitioncoverage.py::ledger_definition_coverage` / `blocking`、`schema.DOC_KINDS` / `CLAIM_KINDS` / `CLAIM_STATUSES` / `ALLOWED_USE_KINDS` / `EVIDENCE_KINDS` / `DEP_STATUSES`、`tools/doc_tools.py`（`doc.build_document` / `write_mapping` / `paper_compile` / `mapping_cells`）、`tools/base.py::READONLY_CALL_EXCEPTIONS`（H 侧）。
- 提示词与技能：`agent_prompts.system_prompt("G", registry=…)`；`agent_skills` 的「成稿：正文由你写，编译只负责编」「修订：按 H 的发现逐条改，改完留痕」。
- 关键测试：`tests/test_g_h_paper_layout_prompt.py`、`tests/test_gmap_order_follows_the_path.py`、`tests/test_paper_quality_gate.py`、`tests/test_mapping_is_the_only_ledger_citation_site.py`、`tests/test_paper_tables_are_generated_from_the_ledger.py`、`tests/test_d38_mapping_is_not_silently_missing.py`、`tests/test_d40_paper_follows_the_b_registry_not_the_lean_split.py`、`tests/test_ai_disclosure_in_paper.py`、`tests/test_g_asks_d_not_b_for_registration.py`、`tests/test_numeric_theorem_writing_spec.py`、`tests/test_g_h_v_l_prompt_has_no_stale_design.py`。

复算（`agentflow/` 下，`$env:PYTHONPATH='src'`）：

```powershell
python -c "from agentflow import specs,capabilities as C;print([a.action for a in specs.action_table()['G']]);print(sorted(C.WRITE_SETS['G']),sorted(C.ALLOWED_EDGES['G']))"
python -m agentflow.cli tools --role G
```
