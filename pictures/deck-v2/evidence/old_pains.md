# 古法 AI4Math 痛点取证：S14 图论论文项目（只读）

**取证对象**：`C:\Users\ysc20\Desktop\图论论文及相关文件` 全量 80 个文件（43 md / 13 tex / 8 py / 7 json / 3 pdf / 3 pyc / 1 aux / 1 log / 1 out；5,948,003 B）。
**重点**：`一些可能有用的文件\S14_renumbering_20260730`（77 文件 / 8 个子目录 / 4,222,730 B），尤其是 `analysis\`。
**取证时间**：2026-12-17（只读；被调查文件的 mtime 保留 2026-07-30 原始时间）。
**路径约定**：`B = C:\Users\ysc20\Desktop\图论论文及相关文件\一些可能有用的文件`；`S = B\S14_renumbering_20260730`。下文 `S\review\final_recheck.md:282` 即完整路径 + 行号；行号为当前盘上 UTF-8 文件 1-based 行号。
**标记**：`【确证】`＝盘上文件、字节、mtime、哈希、行号可直接复算，或原文可逐字核对（**不担保审稿报告的数学判断**）；`【自述】`＝只有文档自述、没有原始记录支撑；`【确证+自述】`＝混合。

> **一句话结论**：这是"用户反复下指令 → 通用 agent 多轮改 → 自审再改"的完整现场。最硬的不是"慢"，而是：修 10 处又新增 3 个致命、11 条意见里 4 条假修 2 条遗漏、终稿前 32 分钟仍在改且审稿行号已对不上、analysis 26 个文件 0 个子目录且 5/7 计划产物缺失、同一 `T_11^lex` 三种取值、主证明路径 17 分钟内翻转。**"用户"相关内容全部来自方法指引的转述，未发现任何原始对话记录。**

---

## 0. 一页摘要：最硬的 8 条痛点

**1. 【确证】审稿—修复死循环，且"完成"抢跑：修 10 处，新造 3 个致命；"完成"后 52 分钟又见"新致命"，终稿前 32 分钟还在改。**
> "本轮修改修复了审稿报告中的10个问题（含非边界ℓ≥4排除、q≥2度数核算、BC互斥统一不等式、a*引理λ-竞争重写、重复/冗余清理等）。"（`S\review\final_recheck.md:5`）
> "本轮修改修复了旧版多个问题（稠密区矛盾、D=6穷举等），但**引入了3个新的致命问题**"（同 :282）

盘上时间线：`工作报告.md:3` 在 **21:15** 已写"状态: ✅ 完成"；`final_recheck.md` 在 **22:07** 才给出 3 致命、5 严重、6 中等、3 轻微（:280），并称"前两项必须在下一轮修改中修复后方可提交"（:288）；终稿 `refactored_paper.tex` 的 mtime 是 **22:39**。**22:07 之后没有任何审稿文件**，终稿是在最后一次审稿之后又改出来的。

**2. 【自述】"假修复"是主旋律：改了措辞 ≠ 修好根因。**
> S14 第三轮审稿报告 11 条意见中，初期"修复"了 8 条。第四轮审稿发现其中 4 条实际未修复（仅改了措辞），2 条遗漏。（`B\Claude数学研究方法指引.md:1233`）
> 部分修复实际是"声称修复"——改了措辞但未解决根因（同 :1119）

指南自己把"信任 Agent → 假修复未被发现 → 下轮审稿重现"列为常见违规（:933），另有"Agent 声称修复但实际未改"（:1225）。**但原始评审往来/对话不在本目录，无法核验具体是哪些条。**

**3. 【自述】用户是最后一道校验器：不点名不修，不严厉纠正不闭环。**
> 入度猜想被证明后，论文中多处仍残留"入度猜想"的旧名。直到用户明确指出才全文替换为"入度定理"。（`B\Claude数学研究方法指引.md:1028`）
> S14 项目中曾因标记一条中等和三条轻微为"⬜ 不阻塞"而被用户严厉纠正。（同 :1216）

另有两次"用户强制纠正"（:934、:936）与情景 9 的"停！""你搞错了""这不是我要的"档位（:823-844）。**均为自述；全语料 0 个对话/session 文件，没有用户原话、时间戳或投诉原文。**

**4. 【确证】版本与规模失控：目标 ≤15 页，终稿 45 页；项目页数在文档里有 21/22/27/43/45 五种读数。**
> S14 项目 §5 w_AB 引理的证明经历 5 次以上行编辑，
> 最终残留了三个不同版本的片段（旧"上界"段、新"紧界"段、边界推导段），
> 彼此重复且逻辑矛盾
>
> （`B\Claude数学研究方法指引.md:1091-1093`）

> 最终论文 (43页, 1.4MB)
>
> （`S\工作报告.md:56`）

盘上：`S\paper\refactored\refactored_paper.pdf` 根页树 `/Count 45`（22:39）；`S\paper\refactored_outline.md:8` 写"目标：≤15页"；`main_paper_final.pdf` 27 页（`main_paper_final.log:1639`）；指南 :353/:764 写"27 页→21 页"、:595 写"22 页"。审稿报告标题里的行数 1502（`final_4role_review.md:1`）→ 2679（`review_EF_final.md:3`）→ 终稿 **2,875 行**；终稿 PDF 45 页，是 `工作报告` 所写 43 页的 +2 页、是 outline 目标的 3 倍。

**5. 【确证】文件散乱：analysis 26 个文件、0 个子目录；计划 7 个产物 5 个不见；archive 空，备份铁律落空。**
> 每轮在 `analysis/` 下创建 `cycle_N_manifest.md`……每轮结束将文件打包至 `analysis/cycle_N/`。
>
> （`B\Claude数学研究方法指引.md:143`）

> 禁止跳过备份——即使"只是一个小修改"。
>
> （同 :862）

盘上：`S\analysis` 平铺 **26** 个文件（22 md + 4 py，396,042 B，7,904 行），**0** 个 subdir；只有 `cycle_0_manifest.md`，没有 cycle_1/2 manifest，也没有任何 `analysis/cycle_N/` 目录；`S\archive` **0** 个对象；`cycle_0_plan.md` 列的 7 个输出里有 **5** 个不存在（`movable_vertices.md`、`swap_s_between_a_w.md`、`excluded_regions_stability.md`、`wAB_numbering_dependence.md`、`data\bruteforce_renumbering_D7_D9.json`）。

**6. 【确证】口径漂移与错误断言：同一个 `T_11^lex` 三个答案；Agent V.1 与主进程的 H\* 读数 1 vs 6，文档自己写"存在不一致!"。**
> "counterexample_summary.md 声称 T_{11}^lex = (11,12,13)。这是错误的。"（`S\analysis\counterexample_hstar_structure.md:89`）
> - Agent V.1 声称: 全部 101 个三角形通过 S-边连通为单一 S-类，indegree = 0
> - 主进程 H* 构造器给出: 6 个 S-类，indegree 分布 {0:3, 1:3, 2:0, 3:0}
> - **存在不一致!** → 需要交叉验证 (Cycle-1 V 任务)
>
> （`S\analysis\cycle_0_manifest.md:32-34`，三行原文）

同一 `T_11^lex` 三份文档依次是 `{11,12,13}`（被判错）→ `{3,10,11}`（`counterexample_hstar_structure.md:95` 表）→ `{4,10,11}`（`cycle_0_final.md:38`）。根子之一是 λ 第二分量口径相反：`S\code\hstar_constructor.py:127` 用 `(t[2], -t[0])`，`S\analysis\analyze_v2.py:3-4` 却自称 "Corrected lex-key (c, a) not (c, -a)"，其 `lex_key` 注释写 `key = (max, min)`（:144-147）。另有一份"突破"文档标题直接写 `~~突破性发现…~~ [已证伪]`（`breakthrough_lex_minimal.md:1`）。

**7. 【确证】方向反复：核心命题从"已被证伪"翻回"全称成立"；主证明从重新编号切到 λ-竞争。**
> 从 "对所有编号，入度 ≤ 1"（已被证伪——SAT 找到满足全部局部约束的实例）
> 转向 "对任意图 G，存在编号使入度 ≤ 1"
>
> （`S\analysis\state_map_cycle0.md:52-53`）

> 主证明路径: 重新编号
>
> （`S\analysis\final_synthesis.md:44`，15:53）

17 分钟后，`S\paper\comparison.md:67-69` 改成"**主论文采用路径 A**（λ-竞争）"；终稿正文又宣称"全称性版本：对任意编号，H\*(φ)中每 S-类入度≤1"（`refactored_paper.tex:2088`）——恰好是 state_map 宣布"已被证伪"的全称命题。**本报告不判断数学对错，只指出：口径反转在现有的 26 个 analysis 文件 + 15 份 review 里未见解释。**

**8. 【确证+自述】成本：8 小时 09 分、5 个 Agent、15 份审稿、2,875 行终稿；"~1,026,000 次测试"无账可复算。**
> **适用前提**：Token 预算富足（无上限或 > 500K/turn），允许以"过度充分"模式运行。
>
> （`B\Claude数学研究方法指引.md:3`）

> S14 项目收到 8 轮正式审稿报告（含素人审稿），每轮 11-37 条意见不等。
>
> （同 :1182）

S14 全树 mtime 14:30–22:39 = **8.15 小时**（不含 S13 前置）；5 Agent 并行（指南 :986）；review 15 份 md；终稿 tex 2,875 行 / PDF 45 页；analysis 26 文件 7,904 行。`comparison.md:82` 称"~1,026,000 次测试，0 次 indegree=2"，但 `data\` 三个汇总只有 23,000（tests）+ 250,000（numberings）+ 200,000（graphs）= **473,000 个单位**（口径本就不同）；`final_synthesis.md:34-38` 的"~162,000"表四项实加 160,618（可视为四舍五入）。没有任何逐项账本能加出 1,026,000。

---

## 1. S14 `analysis/` 现场：数据、最乱例子、整洁化潜力

### 1.1 总览（全部可复算，命令见 §6）

| 指标 | 读数 |
|---|---:|
| `S\analysis` 文件数 / 子目录数 | **26 / 0**（22 md + 4 py） |
| 总大小 / 总行数 | **396,042 B / 7,904 行**（md 323,429 B / 5,763 行；py 72,613 B / 2,141 行） |
| 最大文件 | `swap_complete_analysis.md` 49,228 B / 865 行；`global_escape_complete.md` 42,483 B / 532 行 |
| md 中位数 / 范围 | 132 行 / 7,068 B；最小 23 行（`breakthrough_lex_minimal.md`） |
| 大文件 | ≥300 行的 md **8** 个；>20 KB 的文件 **8** 个 |
| mtime 范围 | 14:30–16:02（**92 分钟**；仅 analysis 目录） |
| 命名含 final / complete / closed / synthesis / breakthrough | **7** 个（其中 `final` 3 个：`cycle_0_final`、`final_synthesis`、`gap_closed_final`） |
| 同名脚本双份 | `analysis\search_indeg2.py` 29,942 B / 856 行 与 `code\search_indeg2.py` 30,469 B / 855 行，哈希不同 |
| S14 各部件 | analysis 26 / code 6（含 3 pyc）/ data 7 / paper 21 / review 15 / archive **0** / 根 2 md |
| 整棵语料 | 80 文件、10 目录、5,948,003 B；43 md；两组完全重复的 PDF+TeX（多出 1,642,189 B，占 **27.6%**） |

**目录层级**：`R\一些可能有用的文件\S14_renumbering_20260730\` 下 8 个子目录：`analysis`（0 子目录）、`archive`（空）、`code`（+`__pycache__`）、`data`、`paper`（+`refactored`）、`review`；目录最深 4 层（`R\一些可能有用的文件\S14…\paper\refactored`）。**可读性**：analysis 无 README/INDEX、无状态或替代关系标注；22 篇 md 平均 262 行（5,763/22），最长 865 行；读者必须靠文件名与 mtime 判断先后。

### 1.2 最乱的 7 个例子（点名到文件）

1. **平铺、无索引、无入口。** `S\analysis` 26 个文件同一层，没有 README/INDEX；`S\` 根只有 `工作报告.md` 与 `task_board.md`，没有"先读谁"。阅读顺序只能靠 mtime 猜。`state_map_cycle0.md:4` 的前置是 `交接文档.md, 新方向.md, 未解决问题.md, Claude数学研究方法指引.md`——**前三个全语料 0 命中**。
2. **计划与产物断链。** `cycle_0_plan.md` 的 7 个输出缺 5 个（见 §0-5）；`cycle_2_plan.md:28` 要的 `analysis\final_proof.md` 不存在；按本项目 cycle_0/1/2，guide §3.4 应各有 1 个 `cycle_N_manifest.md`，实际只有 1 个；要求的 3 个 `analysis/cycle_N/` 目录是 **0** 个。`archive/` 是空目录（0 对象），与"禁止跳过备份"直接对照。
3. **同名/近名版本混放。** `analysis\analyze_counterexample.py`（26,003 B）、`analyze_v2.py`（9,907 B）、`search_indeg2.py`、`target_indeg2.py` 混在分析文档里；`search_indeg2.py` 在 `code\` 又有一份不同内容。`analyze_v2.py` 与 `analyze_counterexample.py` 并存，谁是现行版无说明；`counterexample_summary.md`、`new_core_theorem.md`、`paper\new_main_paper_v2.tex`、`param_checker_v5.py` 被多篇文档引用但 0 命中。
4. **同一个量三套口径。** `counterexample_hstar_structure.md:57-59` 把 λ 改成 `(z,x)`（x 越小越好）；`renumbering_formalism.md:86` 和终稿 `refactored_paper.tex:311-313` 用 `(z,-x)`（x 越大越好）；`analyze_v2.py:144-147` 又把论文的 `-x` 解释成 `key=(max,min)`。后果：`T_11^lex` 出现 `{11,12,13}` / `{3,10,11}` / `{4,10,11}` 三个版本；V.1 的"1 个 S-类/indegree=0"与主进程"6 个 S-类/{0:3,1:3}"相撞。
5. **"final / complete / breakthrough" 名不副实。** `breakthrough_lex_minimal.md` 标题被划掉并标"[已证伪]"（:1），正文 :16 却写"重新编号策略是正确的路径"；`cycle_0_final.md`（15:20）、`final_synthesis.md`（15:53）、`gap_closed_final.md`（15:54）之后，16:00 还有 `systematic_search.md`、16:02 还有 `devils_advocate_review.md`，终稿到 22:39。**以"final"命名的文件都不是最终产物。**
6. **终稿目录里留着重叠碎片。** `assemble.py:10-16` 只拼 `sec_1_2`、`sec_3_4`、`sec_5`、`sec_6`、`sec_7_appendix`（+preamble）；`sec_6_unified.tex`（18,776 B，19:38）与 `sec_7_case5.tex`（34,390 B，22:34）不在组装清单，但其代表性句段已出现在终稿（实测：`本节以统一论证处理余下的中间密度区域`、`情形5的完整展开` 均可在 `refactored_paper.tex` 找到）。两片合计 53,166 B，相当于终稿 159,258 B 的 **33.4%**，仍原样留在同目录。
7. **"哪个是终稿"要读 4 份文档才知道。** `paper\` 同时有 `main_paper_final.tex`（1,703 行 / 27 页 / 16:37-16:45）、`refactored\refactored_paper.tex`（2,875 行 / 45 页 / 22:39）、`path_A_lambda_competition.tex`（604 行）、`path_B_renumbering.tex`（878 行）；根目录又有一份与 refactored **SHA256 完全相同**的 `正则图…完全证明.pdf/.tex`（22:43）。`工作报告.md:56` 指定 refactored 为最终，`paper\README.md:20` 却推荐"论文采用路径 A"，`comparison.md:67` 同样推荐 A，而 `工作报告.md:12-13` 写"正文（λ-竞争）+ 附录（重新编号）"。

**依赖断链（可复算）**：全语料 **0** 个 `.txt`；`S\data\renumbering_experiment_D9.json` 与 4 个脚本（`analysis\search_indeg2.py`、`analysis\target_indeg2.py`、`code\search_indeg2.py`、`code\hstar_constructor.py`，共 9 处）都指向不存在的 `C:\Users\ysc20\Desktop\S13_extraction_20260729\data\counterexample_D9_L3B3.txt`。`C:\Users\ysc20\Desktop\S13_extraction_20260729` 与 `...\S14_renumbering_20260730` 两个旧绝对路径在当前盘上都不存在（文件被收进 `图论论文及相关文件\一些可能有用的文件\` 后未改引用）。**代码开箱不可复跑。**

### 1.3 与"整洁结构"的对比潜力（整理方案，不是现状）

| 现场 | 现状 | 可收敛为（潜力） |
|---|---|---:|
| analysis | 26 个文件平铺、0 目录、0 索引、7 个"完结"名 | 1 个 `README.md`（状态：现行/已废）+ `cycle-0/1/2/` 3 个目录 + `superseded/` = **5 个入口**（guide §3.4 本来就要求按 cycle 打包） |
| review | 15 份 md，其中 **10 份**文件名带 `final`（`final_4role_review`、`final_paper_review`、`strict_final_review`、`review_A_final`、`review_B_final`/`final2`、`review_CD_final`、`review_EF_final`、`final_recheck`、`step4_final_checklist`） | 按时间/轮次 `round-01…round-08/` + 1 个 `final_recheck`；"final"只该有 1 个 |
| paper | 5 个候选（main_final / refactored / path_A / path_B / 根副本） | 1 个 `paper/final/` + 1 个 `paper/history/`；根目录只留指向 final 的 README |
| 重复 | 2 对 PDF+TeX 完全同哈希；重复字节 1,642,189（27.6%） | 一份 canonical；其余放 `archive/` 或删除 |
| 备份 | `archive/` 0 对象；报告未见 backup_* | 按 guide §10.1 自动落 `archive/backup_YYYYMMDD_HHMMSS/` |
| 缺产物 | cycle_0 计划 7 缺 5；`final_proof.md` 缺；manifest 1/3；cycle 目录 0/3 | 索引里直接标 `missing` 或删除计划；不让读者猜 |

> 关键不是"文件多"（80 个并不多），而是 **26 个 analysis 全像最终版、15 份 review 里 10 份叫 final、没有一个索引/状态字段**；整理后顶层入口可从 26+15 降到 5+9，读者不再靠 mtime 猜"哪版算数"。

---

## 2. 可直接做成 PPT 证据页的 8 个素材

| # | 大字/卡片标题 | 短引文或数字 | 对照点 | 出处（文件:行） |
|---|---|---|---|---|
| 1 | **修 10 处 → 新 3 致命** | "但引入了3个新的致命问题" | 21:15"✅完成" → 22:07 新致命 → 22:39 终稿再改；22:07 后无审稿 | `S\review\final_recheck.md:282`；`S\工作报告.md:3` |
| 2 | **11 条 → 4 假修 + 2 遗漏** | "4 条实际未修复（仅改了措辞），2 条遗漏" | 第三轮声称修好 8/11；"假修复"列为常见违规 | `B\Claude数学研究方法指引.md:1233`、`:933` |
| 3 | **不点名，不修** | "直到用户明确指出才全文替换" | 1 中等 + 3 轻微标"⬜ 不阻塞"被用户严厉纠正〔自述〕 | `B\Claude数学研究方法指引.md:1028`、`:1216` |
| 4 | **目标 ≤15 页 → 终稿 45 页** | "目标：≤15页" / PDF 页树 `Count 45` | 报告写 43 页；main 27 页；指南 21/22 页；审稿行数 1502→2679→2875 | `S\paper\refactored_outline.md:8`；`S\工作报告.md:56`；PDF 根对象 1626；`S\paper\refactored\refactored_paper.tex` 2875 行 |
| 5 | **26 文件 / 0 目录 / 5 of 7 不见** | `26` 文件平铺；`cycle_1/2_manifest` 缺；`archive` 0 | 计划 7 个产物仅 2 个落地；备份铁律 vs 空 archive | `S\analysis\cycle_0_plan.md:10-57`；`S\archive`；`B\Claude数学研究方法指引.md:143,862` |
| 6 | **1 or 6？同一个 T_11 三个答案** | **"存在不一致!"**；`{11,12,13}→{3,10,11}→{4,10,11}` | V.1 报 1 个 S-类/indegree=0，主进程报 6 个；λ key `-t[0]` vs `min` | `S\analysis\cycle_0_manifest.md:32-34`；`counterexample_hstar_structure.md:89,95`；`cycle_0_final.md:38`；`S\code\hstar_constructor.py:127`；`S\analysis\analyze_v2.py:144-147` |
| 7 | **"已被证伪" → 终稿主证明** | "已被证伪——SAT 找到满足全部局部约束的实例" | 15:53 主路径=重新编号；16:10 主论文改路径 A（λ）；终稿又回到全称命题 | `S\analysis\state_map_cycle0.md:52-53`；`final_synthesis.md:44`；`S\paper\comparison.md:67-69`；`refactored_paper.tex:2088` |
| 8 | **8h09m · 5 agents · 15 审稿 · 1.026M？** | "无上限或 > 500K/turn"；"~1,026,000 次测试" | data 可加出 473,000；终稿 2,875 行/45 页；analysis 7,904 行 | `B\Claude数学研究方法指引.md:3`；`S\paper\comparison.md:82`；`S\data\experiment_summary.json`/`search_summary.json`/`exhaustive_n7_results.json` |

> 另可做一张"视觉梗"：`analysis\breakthrough_lex_minimal.md` 的标题 `~~突破性发现：{a*, b*, c*} 不能是 λ-极小元三角形~~ [已证伪]`（:1），配正文"重新编号策略是正确的路径。"（:16）——**"突破"出现即被划掉**，而后来主证明又换成 λ-竞争。适合做"方向押错"的半页。

---

## 3. 审稿—终稿时间线：脱节的硬证据

| 时间 | 文件（`S\review\`） | 结果/原文 |
|---|---|---|
| 16:19 | `step2_tri_role_review.md` | 三角色总计 0 致命、2 严重、2 中等（:200-207） |
| 16:20 | `step4_final_checklist.md` | "**论文通过审稿。0致命, 0严重问题残留。**"（:46） |
| 16:27 | `final_paper_review.md` | "**最终裁决: 论文通过审稿。** 2个中等问题可在最后修正中处理。"（:135） |
| 16:33 | `strict_final_review.md` | 6 分钟后推翻：**2 致命**（F1 λ 字典序定义矛盾；F2 附录情形4 漏洞） |
| 18:10 | `final_4role_review.md` | 2 致命 + 6 严重 + 5 中等 + 4 轻微（:135）；"大修"（:137） |
| 19:12 | `handwavy_scan.md` | 17 处手糊（2 致命 / 7 严重 / 5 中等 / 3 轻微） |
| 19:56 | `fresh_eyes_review.md` | 素人 37 处问题（:206-213） |
| 20:10 | `fresh_eyes_round2.md` | 素人 35 处标注 |
| 21:02 | `review_EF_final.md` | **2 致命 + 5 严重 + 4 中等 + 3 轻微** + 24 条素人（:10、:390；F 计 24） |
| 21:02 | `review_B_final2.md` | "本轮修改引入的若干新内容中存在关键逻辑断裂，需在发表前修正"（:10） |
| **21:15** | `工作报告.md` | "**状态: ✅ 完成**"（:3）；自列 8 轮全部 ✅（:19-28）；43 页（:56） |
| **22:07** | `final_recheck.md` | **3 致命**（λ 值算错、S 独立性伪证、q≥2 上邻竞争手糊）+ 5 严重 + 6 中等 + 3 轻微（:280）；"**引入了3个新的致命问题**"（:282） |
| **22:39** | `paper\refactored\refactored_paper.tex/.pdf` | 终稿落盘：2,875 行、45 页 |
| **22:43** | 根目录 `正则图…完全证明.*` | 与 refactored 同哈希，仅复制 |

**三处不对齐（都可复算）**：
1. **时间**：`工作报告`（21:15）比最后一次致命审稿（22:07）早 **52 分钟**，比终稿（22:39）早 **84 分钟**；盘上这份报告（mtime 21:15）没有补记 22:07 的 3 个新致命。`review\` 里最晚文件是 22:07，终稿 22:39，**最后 32 分钟的改动没有被任何审稿文件覆盖**。
2. **行号**：`final_recheck` 用行号定位的多处问题——"第1334行、第1339-1340行"（:13）、"第1483-1484行"（:72）、"第1677-1705行"（:54）——对终稿全部失效：终稿 1334 行是空行、1339 行是"联立 r≥a*-D+1 和 r≤D-3"、1483 行是另一段、1677 行是另一个 item。**审稿意见定位的不是终稿文本。**
3. **"通过"与"致命"并存**：16:20 / 16:27 两次"通过/0 致命"在 16:33 即被 2 致命推翻；21:15 的"完成"在 22:07 又被 3 致命推翻。**"完成"是自审宣布的，不是验收。**

---

## 4. 数字对账：文档里的说法 vs 盘上读数

| 说法 | 出处 | 盘上读数 |
|---|---|---|
| 最终论文 **43 页** | `S\工作报告.md:56` | 交付 PDF 页树根 `/Type /Pages /Count 45`（对象 1626，22:39）；45 页 |
| 目标 **≤15 页** | `S\paper\refactored_outline.md:8` | 45 页（3 倍） |
| **27 页→21 页** / "**22 页**" | `B\Claude数学研究方法指引.md:353,764` / `:595` | main_paper_final 27 页（`main_paper_final.log:1639`）；终稿 refactored 45 页；无 21/22 页 PDF 可对应 |
| 终稿 **1502 行** / **2679 行** | `final_4role_review.md:1` / `review_EF_final.md:3` | 终稿 **2,875 行**（1,502→2,875 为 +91.4%） |
| main_paper_final **1554 行** / **1671 行** | `final_paper_review.md:1` / `strict_final_review.md:1` | 现文件 **1,703 行**（mtime 16:37，晚于两份审稿 16:27/16:33） |
| **30 条教训**；指引 **1116 行** | `S\工作报告.md:48` | 指引 **1,237 行**；表 **35** 行（#1–#35），但封面 :5 写"33 条"、正文 :942 写"34 条" → **30/33/34/35 四个数** |
| `analysis/` **26 份分析文档**；review **8 轮** | `S\工作报告.md:60,62` | analysis 26 文件=22 md+4 py；review **15 份 md**（其中 10 份名带 final） |
| **~162,000** 次测试 | `S\analysis\final_synthesis.md:38` | 同表四项 9,000+144,500+6,200+918 = **160,618**（可视为四舍五入，不构成硬伤） |
| **~1,026,000** 次测试 | `S\paper\comparison.md:82` | `data\` 三个汇总 23,000(tests)+250,000(numberings)+200,000(graphs) = **473,000 个单位**；task_board 另有 ~162K、139K；无逐项账本可加到 1,026,000 |
| `T_11^lex` | `counterexample_hstar_structure.md:89,95`；`cycle_0_final.md:38` | `{11,12,13}`（被判错）→ `{3,10,11}` → `{4,10,11}` |
| H\* S-类数 | `cycle_0_manifest.md:32-34` | V.1：**1** 个 / indegree=0；主进程：**6** 个 / {0:3,1:3}；文档自认"存在不一致!" |

> 这些不是"措辞小毛病"：页数/行号决定审稿能否定位，测试数决定"算力换信心"的叙事可信度，`T_11^lex` 决定整个 H\* 分类。**同一晚同一项目的"真值"在文档间没有唯一版本。**

---

## 5. 确证 vs 文档自述（避免夸大）

### 5.1 盘上确证（拿同样命令可复算）
- 文件/目录/扩展名/大小/行数/mtime/哈希：§1、§4 全部数字；两组重复 PDF+TeX 同 SHA256；终稿 2,875 行、PDF 页树根 45 页；`main_paper_final.pdf` 27 页（编译日志原文）。
- 缺失与断链：`analysis` 26 文件 0 目录；`cycle_0_plan` 7 输出 5 缺；cycle_0/1/2 应有 3 个 manifest，2 个未建；3 个 `analysis/cycle_N/` 目录未建；`archive` 0；`final_output/`、`未解决问题.md`、`review/round_N_resolved.md` 均 0 命中；全语料 0 `.txt`；4 个脚本 9 处引用不存在的 S13 数据；7 条旧 Desktop 绝对路径不存在。
- 原文冲突：`T_11^lex` 三值；λ 的 `-x` vs `+x` 口径（代码 `hstar_constructor.py:127` vs `analyze_v2.py:144-147`）；state_map"已被证伪" vs 终稿"全称版本"；43/45 页；1502/2679/2875 行；30/33/34/35 条教训。
- 报告原文与时间：`final_recheck` 的"3 致命"、"引入了3个新的致命问题"、"必须在下一轮修改中修复后方可提交"确在文中；22:07 早于终稿 22:39；报告 21:15 早于 22:07；行号 1334/1677 在终稿对不上。
- 这些确证的是**文档与产物的状态**，不是数学命题真假，也不等于"这些致命问题最终仍在终稿"（终稿 22:39 已改，部分已被改掉；但无 22:39 后的复审记录，无法确认全清）。

### 5.2 只有文档自述（无原始记录，不能当"已核实事实"）
- **所有"用户如何纠正"**：`直到用户明确指出`（:1028）、`被用户严厉纠正`（:1216）、`用户强制纠正`（:934/:936）、情景 9 的引语（:823-844）——全语料 **0 个对话/session/用户消息文件**，没有用户原话、时间、账号或投诉截图。
- **过程计数**：8 轮、每轮 11-37 条、第三轮 11 条中 4 条假修 2 条遗漏、第五至八轮"修复验证率 100%"（:1233）、5 次以上行编辑（:1091）、数十轮 Agent 编辑（:1171）、"每次大改引入新错误"（:1171）、F 角色 37 处（:1147）——只有指南/报告的自述，没有逐条审稿-修复对账表（`review/round_N_resolved.md` 不存在）。
- **成本**：`>500K/turn` 是"适用前提"（:3），不是实际 token 账单；`10K tokens 冗余记录`（:13）是原则举例；S14 的 8.15 h 只是文件 mtime 跨度，不等于人的工作时长；5 agent 并行来自指南 :986 自述，无运行日志。
- **测试数**：23,000/250,000/200,000 是 data JSON 自报（无原始日志）；`~1,026,000`、`~162,000` 是报告自报；`data/` 里没有能加到 1,026,000 的明细。
- **审稿性质**：15 份 review 全部是自审/多角色模拟（A-F）产物；**不是期刊外审，不能当外部审稿意见引用**。`工作报告` 的"8 轮"也不到 15 份 review 文件。

### 5.3 不能下结论 / 没有证据
- 不能判定 `g(n)=n/2+1` 的数学正确性；不能判定 final_recheck 指认的 3 个"致命"在数学上是否真致命；也不能反过来替终稿背书。
- 不能确认用户实际"反复下指令"了多少次、耗了多少 token/多少钱；本目录里没有模型 API 账单、没有 DSH/Claude 会话记录、没有原始 timeline。
- 不能确认 `final_recheck` 之后（22:39–22:43）是否还有未落盘的复审；只能确认**盘上**最晚 review 是 22:07、终稿是 22:39。
- 不能把 5/7 缺失产物说成"被删除"；只能说当前盘上 0 命中（可能从未做、可能未归档）。

---

## 6. 复算命令（PowerShell 7；只读）

```powershell
$R='C:\Users\ysc20\Desktop\图论论文及相关文件'
$B="$R\一些可能有用的文件"; $S="$B\S14_renumbering_20260730"; $A="$S\analysis"

# 1) 全语料：文件数/扩展名/大小
Get-ChildItem -LiteralPath $R -Recurse -Force -File | Group-Object Extension | ForEach-Object {
  "{0}`t{1}`t{2}" -f $_.Name,$_.Count,(($_.Group|Measure-Object Length -Sum).Sum) }
(Get-ChildItem -LiteralPath $R -Recurse -Force -File | Measure-Object Length -Sum).Sum   # 5948003

# 2) analysis：26 files / 0 dirs / 396042 B / md 5763 行
"files=$((Get-ChildItem -LiteralPath $A -File).Count) dirs=$((Get-ChildItem -LiteralPath $A -Directory).Count) bytes=$((Get-ChildItem -LiteralPath $A -File|Measure-Object Length -Sum).Sum)"
"md_lines=$((Get-ChildItem -LiteralPath $A -Filter *.md | ForEach-Object { (Get-Content -LiteralPath $_.FullName -Encoding UTF8).Count } | Measure-Object -Sum).Sum)"

# 3) 终稿 2875 行；PDF 页树根 Count 45（对象 1626）
(Get-Content -LiteralPath "$S\paper\refactored\refactored_paper.tex" -Encoding UTF8).Count
$pdf=[Text.Encoding]::ASCII.GetString([IO.File]::ReadAllBytes("$S\paper\refactored\refactored_paper.pdf"))
[regex]::Match($pdf,'1626 0 obj\s*<<\s*/Type /Pages\s+/Count (\d+)').Groups[1].Value

# 4) 根副本与 refactored 同哈希；备份空；5/7 计划产物缺失
(Get-FileHash -LiteralPath "$R\一些可能有用的文件\正则图三角形定向阈值_gn_half_plus_one_完全证明.pdf").Hash -eq (Get-FileHash -LiteralPath "$S\paper\refactored\refactored_paper.pdf").Hash
(Get-ChildItem -LiteralPath "$S\archive" -Force -Recurse | Measure-Object).Count
Test-Path -LiteralPath "$A\movable_vertices.md"   # False（同理 swap_s_between_a_w / excluded_regions_stability / wAB_numbering_dependence / data\bruteforce_renumbering_D7_D9.json）
Test-Path -LiteralPath "$A\cycle_1_manifest.md"  # False

# 5) 依赖断链：0 个 .txt；关键引文
(Get-ChildItem -LiteralPath $R -Recurse -Force -Filter *.txt).Count
Select-String -LiteralPath "$S\review\final_recheck.md" -Pattern '10个问题|引入了3个新的致命问题|必须在下一轮'
Select-String -LiteralPath "$S\paper\refactored\refactored_paper.tex" -Pattern '全称性版本|可能击败'
Select-String -LiteralPath "$S\analysis\cycle_0_manifest.md" -Pattern '存在不一致|6 个 S-类|单一 S-类'
Select-String -LiteralPath "$B\Claude数学研究方法指引.md" -Pattern '直到用户明确指出|被用户严厉纠正|4 条实际未修复'
```

**文件指纹（SHA256）**（用于确认报告对应同一份材料）
- `S\paper\refactored\refactored_paper.tex`：`159258` B（与根目录 `正则图…完全证明.tex` 同哈希）
- `S\paper\refactored\refactored_paper.pdf`：`1482931` B（与根目录 `…完全证明.pdf` 同哈希）
- `S\review\final_recheck.md`：`18964` B / 22:07；`S\analysis\cycle_0_manifest.md`：`3700` B / 14:44
