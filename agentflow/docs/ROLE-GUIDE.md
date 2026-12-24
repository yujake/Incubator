# 角色速览：十个专家与主控

系统有十一个角色：十个专家由 `schema.ROLES` 定义，主控 M 是 `schema.CONDUCTOR_ROLE`，由 `conductor.py` 承载。专家产出知识，主控只决定派谁、按什么顺序做、何时收口；角色能做什么看 `specs/<角色>.py` 的 `ACTIONS` 与 `SPEC`。工具面件数是 2026-12-24 在 Lean 开档、含 `store` 的装配读数（`tools/verify_role_specs.py::live_tool_face`）；Lean 关闭时 L 不装配。只读角色 C、H、V 拿不到**未登记**的写工具（`READONLY_CALL_EXCEPTIONS` 逐条登记 C 4 / H 4 / V 1 件；其余是通用簿记写口）；M 无领域动作，靠 `summon` 驱动七个岗位。

这一页只是速览。每个角色是谁、能干什么、守什么规矩、怎样配合、以及**重要工具的真实逻辑与实现**，见逐角色的叙述（每份含「关键工具逻辑与实现」一节）：`ROLE-A.md`、`ROLE-B.md`、`ROLE-C.md`、`ROLE-D.md`、`ROLE-E.md`、`ROLE-F.md`、`ROLE-G.md`、`ROLE-H.md`、`ROLE-V.md`、`ROLE-L.md`、`ROLE-M.md`。

## 角色 A

**职责**：文献检索。把搜索请求变成已登记的文献行，如实报告每一次失败；在正文里定位命题时回报 `exact / partial / none` 与出处。候选先进 `lit_candidates`，读正文后才判收、清表。

**产物**：`data/search_requests.json`、`data/literature.json`、`data/lit_candidates.json`；`library/<6位号>/<名>.pdf` 与 `.txt`（每号一目录，原文件名）。

**边界**：不建概念网，不代替 B 抽取；入库后交 B 整理；下载失败、读不到正文不能写成找到。

**工具面**：共 **54** 件。

## 角色 B

**职责**：文献整理与命题台账。先快录 E/F 的成果（连同 V 签），再自驱优化 → 重拿 V 签 → 精准替换。B 是 `statements` 的唯一写者。

**产物**：`statements`、`relations`、`dependencies`、`conjectures`、`literature`、`reprocess_requests` 六张台账；`manuscripts/B/b-proof-<B稿号>.md`；收录 F 的 `f-proof-*`、E 的 `e-num-*` / `e-proof-*`。

**边界**：没有逐字引文支撑的关系不产出；缺模型、缺正文、抽取失败不许假装整理；签—收录纪律是"先拿签再入库、已签稿不许就地改、要洗先开副本"；判错命题走 `refute_by_sign`；`no_longer_needed` 需独立必要性判定。

**工具面**：共 **40** 件；出边 B→C、D、H、L、V。

## 角色 C

**职责**：关系分析。用确定性代码算图、路径、计数与缺口，只在排序与措辞上动用模型；钩子坏了回退到确定性顺序并写明来源。

**产物**：`analysis_reports`（`analysis.register_report`，报告落 `manuscripts/C/c-analysis-<号>.md`）；调用方开 `submit_requests=true` 时 `gaps` 可写 `search_requests`。

**边界**：只读角色，对别人的稿与台账零写入，无出边。报告不登记等于台账上没发生；计数、索引、图搜索、去重由代码算。

**工具面**：共 **42** 件；无出边。

## 角色 D

**职责**：研究循环。把研究方向收敛成有证据支撑的结论，或如实说证据不足；把缺口变成检索请求（交 A）或实验请求（交 E）。G 的硬核数学问题（定义缺口、条件不足、命题不真、证明某步错）也找 D。

**产物**：`research_questions`、`documents`、`search_requests`；`manuscripts/D/d-research-<号>.md`；`out/proofs/*.md` 是攻坚过程记录，只供 F 参考，证明稿必须派 F 落 `manuscripts/F/f-proof-*.md`。

**边界**：只用证据包里出现过的关系与引文；置信度不高于确定性口径；证据不足要落 `needs_evidence` 或如实放弃并写理由。被 V 判错、错在某一步的两条路：派 F 补齐后重送 V，或明确放弃；若判词指到命题本身且是实质数学错误，走证伪通道（B 发起证伪论证稿 → 证伪形态 V 签 → `refute_by_sign`），不是改述另立。

**工具面**：共 **58** 件；出边 D→A、B、C、E、F。

## 角色 E

**职责**：数值实验。把断言变成可复现的实验或反例，落 `experiments` 台账；`method` 三档为 `numeric` / `symbolic` / `exhaustive_search`。穷举可到 `proof`，但必须三件套齐备（搜索空间、`exhaustive`、覆盖与边界说明）并经 V 会审签。

**产物**：`experiments`、`conjectures`；`code/exp/exp-<6位>.py`、`out/exp-logs/exp-<6位>.log`；`manuscripts/E/e-num-*.md`（数值稿）与 `e-proof-*.md`（穷举证明稿）。

**边界**：判读必须确定性，脚本自报的 `proof` 按凭据降级；失败、跑不过、读数不存在落 `failed` / `unknown`；反例交回 D；形式化归 L。

**工具面**：共 **42** 件。

## 角色 F

**职责**：多轮难题攻坚。在预算内一轮轮逼近平息或反例；把写好的证明或归约放进 `attack.step(product=…)`，过形态闸后落成 F 稿。

**产物**：`attack_plans`、`conjectures`、`reprocess_requests`、`search_requests`；`manuscripts/F/f-proof-<F稿号>.md`；停下时交 `best_partial`。

**边界**：终止条件是预算与轮次，不是感觉；没推进不许写成完成；不自己改结论或证据（结论由 D 或人收口）；子目标 `closed` 硬条件是 `proof_experiment_ids` 非空（凭据两类并列：机器核过的回执，或已由 V 会审成立的穷举证明）；F 不直接派 B，交稿向上走 D 携带给 B。

**工具面**：共 **49** 件。

## 角色 G

**职责**：论文撰写。把台账里的结论汇编成可审校的稿件并给每条断言附来路；论文由 G 写正文、排版、对应表与附录，也由 G 在回合里派 H 审稿。

**产物**：`documents`、`dependencies`、`review_findings`；`out/package/main.tex` 与 `main.pdf`、`MAPPING.json` / `.md`。

**边界**：不做语义判定（引文是否逐字可达、断言强度是否超引文，归判据与 H）；没有证据的话写进待办或缺口；数学问题找 D；定义必须来自台账 active 概念，缺定义召 D 生产；台账引用只放 MAPPING 和附录。

**工具面**：共 **55** 件；出边 G→C、D、H。

## 角色 H

**职责**：稿件审校。只判稿件有没有把自己说清楚（引用、依赖闭合、表述与验收表），不判数学对不对；审过与通过是两件事。H 的判词自动送达 G。

**产物**：`review_findings` 与稿件审校状态；`out/report/<doc_id>-review.md`。

**边界**：只读角色，不改稿与台账；发现问题落 findings，按性质找 A 核实、E 补证据；不能召唤 G；数学错误不归 H；不得把没查成写成通过。

**工具面**：共 **46** 件；出边 H→A、E。

## 角色 V

**职责**：证明级验证。把交进来的证明按写成后的样子整体重读，逐条查硬禁令与同段依据，给两态结论（成立 / 有毛病）；穷举证据由 V 会审。签只由 V 这一侧颁发：未在册档写 `out/vsigns/` 信封，在册档够不够门槛由框架现数、收方秘书落签。

**产物**：`verifications/<命题号>.jsonl`；未在册稿的签 `out/vsigns/<正文 sha>.json` 与归档；在册稿的签落在稿上，由收方秘书落盘。

**边界**：不写、不改证明；不判方向（D），不做稿件级审校（H）；对别人的表一张都不写。V 只认 `proof_manuscript`，不写、不读 `proof_no`。

**工具面**：共 **30** 件；无出边。

## 角色 L

**职责**：Lean 形式化。把 B 登记的那条命题与证明链路忠实搬进 Lean 源码，交检查器真跑，如实报 `verified` / `failed` / `unknown`；是否做由用户指定、B 逐条安排。

**产物**：`experiments` 的 `method="formal"` 行（`formal.record`）；`code/formal/formal-<6位>.lean` 与 `out/formal-logs/formal-<6位>.steps.jsonl`。

**边界**：假设、量词、定义、名字不许改写；每一步要有 Lean 落点，漏一步或有 `sorry` 只能判 `unknown`；没有通用写口，改版只能用 `script_path` 复用。

**工具面**：共 **32** 件，只在 Lean 开档装配。

## 角色 M

**职责**：主控。决定派谁、按什么顺序做，并把结果收敛成可读交付。M 不产出领域对象，动作表为空，工具面是编排面与文件白名单。

**产物**：`data/tasks.json`（板项也是 `tasks` 行，没有独立的 `board.jsonl`）；`out/roster/<父>.jsonl` 与 `<父>-retired.jsonl`；`out/secretary/relay.jsonl` 等秘书账；`out/clock/state.json`、`wake.json`；`out/report/STATUS-*.md`。

**边界**：派活走能力表与策略，越权、超深度、超预算会被拒并留痕；`ALLOWED_EDGES["M"]` 是 A、B、C、D、E、G、H（57 个可召唤动作；F 与 V 不经 M 直呼，形式化由 B 安排 L）。p411：pending 多不是坏读数，不得为清 pending 终止真研究，能放弃的只有重复劳动；算力充足，按写集分波、`summon_many` 并发。

**工具面**：共 **41** 件。
