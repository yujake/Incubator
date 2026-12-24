# 成文与映射：从依赖链到论文

## 一、总体思路

成文角色 G 写论文时，骨架不应该是“先写引言再补定义”，而是先由 C 算出一条证明链，再按链的顺序铺条目：C 给出依赖顺序与取舍理由，G 按顺序分章、编号，把文中每一条映射回台账与文件，拼装之后逐条对齐。

这条路径里，前三步已有实现：C 的 `agent_c/proof_path.py::plan_path` 算链，B 与台账提供依赖面与定义，G 用 `doc.build_document`、`doc.mapping_cells`、`doc.write_mapping` 等工具成文。难的不是算法，而是每一步都能被复算、能被别人读懂“为什么这条进正文、那条不进”。

## 二、算链：C 的 `plan_path`

`plan_path(targets, statements=…, dependencies=…, experiments=…, literature=…, root=…)` 是纯函数：零模型调用、不落库、不读表，返回带三态的一整份读数。除 `order`（逐位顺序）、`roots`（根与来源）、`excluded`（没进路径的节点及原因）、`choices`（候选路径的选择理由）、`checked` 外，还有 `targets`、`missing`、`bad_used_by`、`excluded_note`、`note` 与 `stats`。C 把这份结果登记成 `analysis_reports` 里的一条 `proof_chain` 报告，G 读它决定条目顺序。

几个读法上的要点：

- **`excluded` 必须读。** 它回答“为什么某条不进论文”。确认某条是兄弟分支、或只在别处被引用，比在正文里多写一条更有价值。
- **`order` 里的目标不一定在末尾。** 多目标按闭包大小排序，闭包小的目标可能排在前头；分章时 G 可以把它挪进自己的章，但章内相对顺序仍按路径。
- **深度是事实。** 链的深度由稿子里真的有没有引用决定，不由算法决定；不要为了让深度好看去伪造依赖边。
- **`checked=False` 时不要当“没有依赖”。** 这说明有节点读不到或不可判，必须逐条看 `missing`，补数据或如实报告。

## 三、定义从台账来

论文里的每个定义都要能追回台账里一条 active、可审的概念行。`definitioncoverage` 模块把“哪些定义是正文实际用到的、台账里有没有对应的 `kind="definition"` 行”做成写前门（`ledger_definition_coverage`、`blocking`、`statement_mapping_references`）：被映射证明正文引用到的 active 概念若没有定义行、引用了 abandoned / superseded / refuted 的概念、定义行指向非 active 行，或正文的定义节只有散文而没有 `\begin{definition}` 环境，都会阻断写入。缺定义时 G 应当召唤 D 去生产（D 派 F 起草、B 登记、V 审签），等台账里有了 active 的概念行再写。2026-12-23 之后还增加了 provenance 门：被 MAPPING 承载的定义行若已被废弃或缺独立来源，写口与放弃口都会拦（`abandon_reference_guard`、`abandon_while_mapped`）。

## 四、分章、编号与写前门

分章有自由度：章可以重排，长篇可以按主题合章，概念不必全堆在开头，但用到的概念要在第一次使用之前出现。硬边界只有两条：同章内的编号随叙述顺序严格递增；章内顺序遵守 C 的路径顺序（依赖在前、使用在后）。把某个目标挪进另一章是允许的，但要在映射里同时保留 `plan_index`（路径位次）与正文位置，说明这是分章自由度，不是偷偷改了 C 的结论。

`papermapping.write_mapping(project_root, rows, path_order=…)` 是映射的唯一写口，`rows` 由 `doc.mapping_cells` 生成。它把 C 的路径原样记入 `MAPPING.json` 的 `path_order`，读侧据此核对顺序。写盘前，`fill_ledger_cells`、`fill_evidence_cells`、`fill_experiment_cells` 会按台账现读并填上 `ledger_kind`、`reviewed`、`evidence_kind`、`evidence_path`、`evidence_sha256`、`v_signature` 等派生格：这些格是“台账说是什么”，不是提交方声称什么，G 手填的会被现读覆盖，填错了也不会静默通过。

写前还有一道质量门 `papermapping.paper_quality_problems`（抛出 `PaperQualityError`）：定义必须先于第一个 `theorem` / `lemma` / `proposition` / `corollary` 环境出现；在完整论文形态下，每个引理至少被一处 `\ref` 引用、label 唯一；同一证明内两步若长度不少于 120 且相似度达到 0.72，视为重复论证；正文里不许出现 “is not invoked in the proofs”“registered elsewhere in this project” 这类关于内部台账的元话语。这些规则只在完整论文形态生效，不抢旧顺序或映射夹具。

## 五、映射表与对齐

`MAPPING.json` 的每一行对应论文中的一个条目：环境种类（`ENV_KINDS` 含 `theorem`、`lemma`、`proposition`、`corollary`、`example`、`experiment`、`definition`）、编号、`ledger_id`、`proof_no`、`file`、可选的形式化列与实验列等。定义行没有证明稿，但必须有 `ledger_id`，`file` 指向定义所在的正文文件（通常是 `main.tex`）；定理行要指到稿路径与正文 sha。`MAPPING.md` 与附录按 `MAPPING.json` 渲染，并在顶层记录生成时的 `lean_enabled`；`mapping_reading` 按记录下的档位对拍，不再随读者当前的 Lean 档位漂移。旧包没有这一格时接受两档占位，手改一个字符仍会 `md_drifted`。

映射的真实性由对齐四查保证，每一行都要过：映射写的 `file` 必须等于台账里登记的路径；那份文件必须在盘上；证明正文的 sha256 必须等于映射里记的 `evidence_sha256`（与 V 签的正文 sha 是同一把尺）；那段证明正文必须真的出现在 `.tex` 里（子串命中，防止“表里写了、正文没拼”）。任何一条对不上，都要先修表或修正文，不能留着。`mapping_reading` 还会报 `mapping_paper_mismatch`、`mapping_package_missing`、`mapping_not_in_paper` 等，含义都是“映射与论文包对不上”。

## 六、拼装时容易踩的坑

把台账里的纯文本直接拼进 `.tex` 会遇到三层问题：第一，LaTeX 特殊字符，如 `X_P`、`|S|%` 里的 `_`、`%`、`&`、`#` 必须转义，但 `$...$` 里的不能转，否则破坏数学；第二，Unicode 数学符号（`⊆`、`∩`、`∪`、`≥` 等）要映射成宏，且映射要区分数学内外，在 `$...$` 里塞 `$\subseteq$` 会嵌套失败；第三，中文需要 `ctex` 或 xelatex 加 fontspec，否则中文与中文标点会报错。现实中的写作是 G 自己写 LaTeX，拼装只是辅助；编译问题由 `doc.paper_compile` 的 `problems`（含 `main.log` 的 overfull / underfull 与未定义引用）和 `texaudit` 的结构判据兜住。

## 七、给 G 的自检清单

动笔前读 C 的 `proof_chain` 报告，用 `order` 决定条目先后，用 `excluded` 确认哪些不进正文；分章可以重排，但章内顺序照路径，重排要留下 `plan_index` 与正文位置两列；每条定理在映射里指到稿路径与 sha，定义行指到 `ledger_id`；引定义时用正文里的编号，并保证从映射能追回库号；交稿前跑一遍对齐四查。写了但没被用到的条目不要放进正文，除非它是目标；论文明细里不出现内部台账编号与元话语，台账引用只在 MAPPING 与附录里出现。

## 八、已知边界

机械拼装出来的 tex 在早期彩排中生成正确、对齐正确，但尚未编译通过；这条路径没有被产品化为自动成文入口。依赖链的深度取决于稿件真的引用了什么，人工把链“做深”没有意义。`paper_quality_problems` 只在完整论文形态生效；`ENV_KINDS` 虽包含 `definition`，但编号是否由路径驱动、正文顺序是否为拓扑序，仍要靠 G 的写作纪律与映射读数共同保证。相关判据包括 `tests/test_paper_quality_gate.py`、`tests/test_mapping_is_the_only_ledger_citation_site.py`、`tests/test_gmap_order_follows_the_path.py` 与 `tests/test_mapping_names_the_lean_artifact.py`。
