# v14 / v14.1 / v14.2 / v14.3 / v14.4 第三轮批阅重做版 31 页（2026-12-17，最新交付）

> v14.4 只改 P20：右侧恢复文字，给出 Definitions 2.1–2.4 的白话翻译（左图仍为原文）。

> v14.3 只改 P16 右侧文字：不做证明步骤描述，只翻译 Theorem 3.5 本身（设定 + f/g 定义 + (i)(ii)(iii) + g(n) 闭式 + 一句话总结）；标题改“Theorem 3.5 主定理”。

> v14.2 只改 P15 右侧描述文字：由罗列 stmt 编号改为解释写作/证明思路（局部→全局→上界→下界→g(n)→成文顺序）；编号只留在 C 报告截图里。

> v14.1 只改 P14 图：重画为真正的三角定向（蓝 0→2→4→0、绿 0→2→5→0、紫 1→3→6→1，覆盖全部 7 个顶点），并同步图注。


> 本文件以 v14 为准；v10–v13.1 保留在 git 历史（旧资产目录已从 HEAD 移除）。v14 资产在 `v14/`。

- **批注来源**：`C:\Users\ysc20\Desktop\agentflow_系统功能与核心优势_对比实证.pdf`（第三轮，21:16）。核心是顺序与准确性：
- **顺序（P05–P13）**：稿号制度 → 文献库 → A 文献检索（原 B1 提前）→ F 证明稿 → E 实验（原 B2 提为正式 E 页）→ L 形式化（另开一页，V 不设页）→ G 论文 → 证据等级 → 继承。P05 末句改为“在后面的‘F 的证明稿’页…”。
- **封面**：蓝副题保持“从工作区、证据链，到一篇可回查的数学论文”；其下一行（红划线“很不准确”）改为“系统功能与核心优势：真实工作区、证据链与论文；古法工作区对照见附录 A1–A7。”
- **P14 研究问题**：改为准确表述“对固定的 n，k 至少取多大，才能使所有 n 顶点连通无桥 k-正则图都有全局三角定向（p(G)=3）？”；直接叙述三角定向定义（给每条边定向、每个顶点落在有向 3-圈里）；p(G) 定义保留；图不变（7 顶点 4-正则，0→2→4→0）。
- **新增 P15 证明思路（C→G）**：浅色 c-analysis-000008.md（7 条承重命题证明链表）+ 讲解：6 条到根、000400 断在 000061 自环；主定理 000368 的链 定义→000165→000171→000204→000064→000368；G 按链成文；旧 000368→改述 000402；然后才进主定理 P16。
- **P16**：删“旧表述 (ii)…”一段；其余 Theorem 3.5 + p.6 截图保留。
- **P17**：删 lede 废话，改“论文内容逐条有对应：正文里的每个定理、引理、定义，都在文末对照表中有一行。”
- **P19 摘要页**：右侧只留“摘要（译）”；截图换 paper_s_abstract_full（完整摘要到“remains open…”），放大到 7.45in。
- **P20 正文页**：删右侧小块；图换 paper_s_body2（去掉红框“We keep the convention…”段），放大到 6.4in。
- **P21 几处证明**：左 Lemma 3.2（陈述+完整证明，含“Next we record…”引子），右 Lemma 3.3（陈述+证明开头）；删重复的 Theorem 3.5 与底部说明。
- **古法 A2/A3/A4**：A2 换浅色 final_recheck（搜索高亮）并统一字阶（标题25/lede18/右栏17.5/正文16/图注14）；A3 改纯文字（旧稿 rank=2 vs 引理 rank m−1、自审“Yes, 2 on both sides”、11 份内审/393 意见/19 fatal/无外部评审/8 份哈希一致、P2 与书卷第五卷 √N 案例）；A4 改《指引》实战教训速查表 4 条致命/高频问题（#13 引理结论对≠证明正确；#33 大修后重跑完整审稿；#34 不可信任“已修复”表述；#28 禁“此处从略/见补充文档”）。
- **附录 B 取消**：B1 A→P07；B2 E→P09；B3 C/D 删（C 报告→P15 证明思路）；B4 G/H 删；B5 V/L 拆为 L 单页 P10（V 不设页）。
- **结构（31 页）**：P01 封面 · P02 一页看懂 · P03 问题诊断 · P04 角色树+落点表 · P05 稿号制度 · P06 文献库 · P07 A 文献检索 · P08 F 证明稿 · P09 E 实验 · P10 L 形式化 · P11 G 论文 · P12 证据等级 · P13 继承 · P14 研究问题 · P15 C 证明思路 · P16 主定理 · P17 回查① · P18 回查② B 稿 · P19 摘要 · P20 正文 · P21 几处证明（Lemma 3.2/3.3）· P22 附录页 · P23 四优势闭环 · P24 Thank you · P25–P31 附录 A1–A7（A2/A3/A4 如上；A5–A7 S14 论文三页）。
- **审计**：31 页、385 text run、min 14.0pt、0 <14pt、0 出界、36 图；WPS 打开最终 PPTX 导出 PDF 3.92MB/31 页 + 31 张 1600×900 PNG；`v14/review/all_pages_1..4` 总览、`v14_a..g` 逐页复核、`v14_check_14_28` 修订复核。构建 `v14/build_v14.py`，审计 `v14/audit_v14.py`，35 张源截图在 `v14/screens/`。

# v13 / v13.1 第二轮批阅重做版 33 页（2026-12-17，最新交付）

> v13.1 只改封面副标题为“从工作区、证据链，到一篇可回查的数学论文”（原“四个核心优势 · 真实数学产出与工作区证据”与主题不符）。

> 本文件以 v13 为准；v10–v12 保留在 git 历史（旧资产目录已从 HEAD 移除）。v13 资产在 `v13/`。

- **批注来源**：`C:\Users\ysc20\Desktop\agentflow_系统功能与核心优势_对比实证_加水印.pdf`（第二轮，33 页上的 FreeText）。逐条落实：
- **删页（按批注“本页删/重复”）**：原 P11 独立审稿结论（与 P5 重复）、原 P13 从被拦到放行、原 P16 五步回查、原 P17 全流程自动、原 P18 sessions/out report、原 P19 边界、原 P21 诚实边界、原 P30 B4 F/B（与正文重复，B 稿截图不完全）、原 P33 B7 M（M 无需展示落点）。
- **P03**：02 行补成 3 行（“审稿意见与正文也对不上号”），消除“这里空行不好看”。
- **P04**：上半完全重写为简单树（业主给的树）：M → A / D / G；D → B / E / F；F → V；G → H；下半“各类文件的固定落点”表保留（落点/谁写/放什么）。
- **P05**：证据等级按最弱→最强排序：not_applicable → heuristic → cross_check → pre_theorem → theorem；其余 V/H 职责不变。
- **P07**：不再放 F 截图/蓝选；只讲各角色手稿分文件夹 + 稿号制度（角色前缀-稿类-6 位序号；系统发号跨角色不重号；例 f-proof-000018 / b-proof-000109 / c-analysis-000000 / e-num-000002）。
- **P08**：Lean 截图裁掉右侧 30% 空白、放大 1.5 倍（1050×480 → 7.65in 宽）。
- **P09**：文件资源管理器视图含 main.pdf、main.tex、MAPPING.json（内容区，无 chrome，蓝底已去）；下面放产出论文 main.pdf 首页上半（标题/作者/摘要）。
- **P10 继承页重写**：继承什么 = 台账引用闭包（statements/literature/relations/experiments/dependencies 5 张表里被引用的行 + 指向的文献/手稿/程序/实验日志；未引稿与其他文件不继承）；只继承好的 = statements 只继承有真 V 签的（refuted/猜想/假签占位不继承），V 签正文保持原字节；怎么落 = 手稿按族重领号、台账同步、源缺表缺文件逐条点名；指令 `agentflow init 新工作区 --inherit-from 源工作区`（`--dry-run` 只算闭包不写盘）；图 = 源 my-research-6 与 新 my-research-7（继承后）两个文件资源管理器视图并排。读数为 402 statements、21 literature、378 relations、120 experiments、87 dependencies；旧 tasks/documents/审稿/时钟从零。
- **P11 F 稿**：左 manuscripts/F/ 列表（19 份，无蓝色选中）；右一张浅色 VS Code 图 = 完整“命题”+“证明”开头（crop_light_F_combo），删掉右侧数据文字。
- **P12 研究问题（新增）**：7 顶点 4-正则图（14 边）三角定向示意图（graph_7v4reg.png，蓝色 0→2→4→0）；定义 p(G)、p(G)=3 的含义、主问题与为何从小 m 开始。
- **P13 论文数学**：main.pdf p.6 的 Theorem 3.5 + 15 步证明节选；删掉“论文附录 B（p.9）自动生成…”一句。
- **P14–P15 回查截图链（新增两页）**：P14 = main.pdf p.6 定理末尾 (stmt:000402) + p.9 文末对照表（Theorem 3.5 → stmt:000402#p2 → manuscripts/B/b-proof-000109.md），不用文字描述；P15 = 打开 B 稿看命题+证明（一张图，浅色 VS Code）。
- **P16–P19 系统产出论文 4 页（新增）**：P16 摘要/首页（main.pdf p.1）；P17 正文页 Definitions 2.1–2.4（p.2）；P18 几处证明（p.6 Theorem 3.5 证明节选 + p.4 Lemma 3.2 证明）；P19 附录页（p.9 Proof manuscripts/Output Mapping 说明 + p.10 Output Mapping 表）。
- **P20 四优势闭环**（原 P20，重排为 20）；**P21 Thank you**（21/33）。
- **古法页改名/改内容**：A1 = 古法工作区 1（S14 analysis/paper 文件现场）；A2 = 古法工作区 1（续）：审稿后又引入 3 个新致命问题（“废话”句改成事故说明）；A3 = 古法工作区 2：《投影度量论》的假 rank 与自审背书；A4 = 记录的事故现场（浅色宽截图 12.3–12.5，多截 3 倍）；A5–A7 = 古法工作区 3/4/5：S14 论文——摘要页与正文页 / 几处证明 / 附录页（p.1+p.2；p.4+p.5；p.33+p.44，S14 refactored 45 页）。
- **角色附录（剩余）**：B1 A 文献（29）、B2 E 实验（30）、B3 C/D（31）、B4 G/H（32）、B5 V/L（33）。
- **格式审计**：33 页、399 text run、min 14.0pt、0 <14pt、0 出界、45 图；WPS 打开最终 PPTX 导出 PDF 4.53MB/33 页与 33 张 1600×900 PNG；总览 `v13/review/all_pages_1..5`，修订页复核 `v13b_a..c` 等。构建 `v13/build_v13.py`，审计 `v13/audit_v13.py`，43 张源截图在 `v13/screens/`。

# v12 按批阅意见重做的 33 页（2026-12-17，最新交付）

> 本文件以 v12 为准；v10/v11 保留在 git 历史（旧资产目录已从 HEAD 移除）。

- **业主批注来源**：`C:\Users\ysc20\Desktop\agentflow_系统功能与核心优势_对比实证_加水印.pdf`（对前 9 页的 FreeText + Ink 批注）。逐条落实见下。
- **删减**：封面底部“证据截图…temp/pptrework/evidence/”脚注；P02 底部“本次实际产出…”（红圈划掉）；P03“审稿在 22:07 结束，终稿 22:39 又被改过…”（红线）；P05 八格收工门（红框，批注“当前不能当亮点说，不要讲这个”）与“追加式事件流/16 张台账”技术性底注（“太技术性…删”）；P08“110 份=109 py+1 lean / 120 实验→110 code_path”统计（“这些数据没啥大用”）。
- **句式**：全稿可见文本去掉“不是……而是……”（构建后扫描 0 处）；P04 直说“M 直接派 G/B/C/D/H…”。
- **P04**：固定落点画成表格：out/package/（G，论文/PDF/MAPPING/编译回执）、out/vsigns/（V，签信封）、out/report/（H，审稿台账/findings/STATUS）、data/（各角色，statements/tasks/relations/literature…）、sessions/（M，逐事件日志；out/tasks/ 任务回执）。
- **P05**：证据分级表（等级/含义/能怎么用：not_applicable、pre_theorem、theorem、cross_check、heuristic）；V 验证对象 F/B 证明 + E 实验，验推导、定义与条件、引用；H 审 G 论文，审结论与证明对齐/引用与正文台账一致/体例自洽/猜想不写成定理；不写 H 工作纪律，不讲收工门。
- **P06–P09 工作区四页**（标题即“什么东西+谁管的”，左图只有文件列表内容，右侧简单说明）：P06 library/ — A（文献检索）；P07 manuscripts/ — 各角色写、B 收录；P08 code/ — E（实验）与 L（形式化）；P09 out/package/ — G（成文）。所有 Explorer 截图裁掉标题栏/路径栏/工具栏。
- **P10 继承单开一页**：继承 my-research-6 的 402 statements、21 literature、378 relations、120 experiments、87 dependencies 与对应文件；不继承旧 tasks/documents/审稿/时钟运行态；图：浅色 VS Code 的 data/inherit-ledger.json 顶部。
- **P11 独立审稿结论**：写清谁验谁/验什么、谁审谁/审什么，不堆历史；历史案例放 P13。
- **P12 F 证明稿**：浅色 VS Code 打开 f-proof-000018.md 的“命题 + 证明”第 1–5 步；不截稿头参数（计划/产出者/登记时间/标签/版本）。
- **浅色主题**：全部 VS Code 截图重拍为 Default Light Modern（F/B 稿、F 证明、documents、MAPPING、V 签、Lean、H 台账、G 稿、C/D 报告、E 程序/报告、literature/TXT、M 名册、inherit-ledger）。
- **页码/结构（33 页）**：P01–P22 正文（P01 封面 · P02 一页看懂 · P03 问题诊断 · P04 角色与落点表 · P05 证据分级/V/H · P06–P09 工作区四页 · P10 继承 · P11 独立审稿结论 · P12 F 命题+证明 · P13 被拦到放行 documents accepted · P14 特点三结论 · P15 论文 Theorem 3.5+15 步 · P16 MAPPING 五步回查 + B 稿 · P17 特点四结论 · P18 sessions/out report · P19 边界 · P20 四优势闭环 · P21 诚实边界 · P22 Thank you）；P23–P26 附录 A1–A4（旧法证据）；P27–P33 附录 B1–B7（A 文献、E 实验、C/D、F/B、G/H、V/L、M 全角色产出）。
- **格式审计**：33 页、447 text run、min 14.0pt、0 <14pt、0 出界、36 图；WPS 打开最终 PPTX 导出 PDF 2.75MB/33 页与 33 张 1600×900 PNG；`v12/review/all_pages_1..5` 为逐页总览，`v12c_check`/`v12d_1..2`/`v12b_*` 为修订页复核。构建脚本 `v12/build_v12.py`（依赖 `build_v10.py`、`deck_lib.py`），审计 `v12/audit_v12.py`，源截图 32 张在 `v12/screens/`。

# v11 论述 + 数学 + 角色产出型 31 页（2026-12-17 最终交付）

> 本文件以 v11 为准；v10 与更早版本保留在 git 历史（v10 的资产目录已从 HEAD 移除，避免重复占空间）。

- **按业主第二轮意见的改动**：① 正文以完整论述为主：P02 一页看懂（四核心改进完整句）→ P03 问题诊断（纯文字）→ P04–P05 系统机制 → **P06–P08 特点一（结论页为完整段落 + 根目录/library/、manuscripts/F/ 与 code/exp/ 的可读截图）** → **P09–P11 特点二（完整论证 + F/B 证明稿 V 签截图 + 被拦到放行的 documents accepted 时间线）** → **P12–P14 特点三（完整论证 + main.pdf p.6 的 Theorem 3.5 与 15 步证明节选 + F 证明第 1 步 + MAPPING.json 回查）** → **P15–P17 特点四（完整论证 + sessions/out/report 截图 + 边界）** → P18 四个优势如何合成闭环 → P19 诚实边界 → P20 Thank you。② 古法 AI4Math 截图全部移到附录：P21–P24 A1 S14 analysis/paper、A2 final_recheck（3 致命/5 严重…引入 3 新致命）、A3 投影度量论 pre.tex 假 rank + REVIEW “Yes, 2 on both sides”、A4 旧法方法指引“直到用户明确指出才全文替换”。③ **P25–P31 附录 B1–B7 逐角色产出**：A 文献（library/000000 内 PDF+TXT、TXT 标题/作者/摘要、literature.json 000000 记录）、E 实验（exp-000002.py 检查 C1–C5 程序 + e-num-000002.md supports 报告）、C/D（c-analysis-000000 proof_chain + RESEARCH.md）、F/B（f-proof-000018 第 14–15 步与依赖表 + b-proof-000109 V 签稿）、G/H（manuscripts/G/000000.md + h-review-ledger round 27–28）、V/L（vsign a7bddb8f… verdict/streak + formal-000002.lean Lemma 3.2）、M（out/roster/t-000001-index.jsonl 派活 + 收口读数）。
- **截图可读性**：所有截图均裁剪到关键内容（路径栏 + 关键文件行/正文行/搜索高亮/选中行），如 S14 analysis 仅取前 15 行、library 仅取前 10 个编号、F 手稿取 f-proof-000008–000018、package 取 main.*/MAPPING 选中处、投影旧稿取 428–441 行、MAPPING 取 198–217 行、documents 取 121–127 行、V 签取 verdict 块；并在 1600×900 WPS 渲染下逐页审察。
- **格式**：白底、细线、少色，不用卡片/图表；正文 16–19pt、标题 25–30pt、截图说明 14pt；全稿 380 个 text run，最小 14.0pt，0 个 <14pt、0 出界（`v11/audit_v11.py`）。WPS 打开最终 PPTX，通过 `KWPP.Application` 导出 PDF（2.85MB / 31 页）与 31 张 PNG；总览审察图在 `v11/review/all_pages_1..4.png`。
- **事实口径**：主定理 Theorem 3.5（thm:main ← stmt:000402，pre_theorem）15 步证明；F/f-proof-000018（V 3/3 da9f…）与 B/b-proof-000109（V 3/3 a7bddb8f…，MAPPING 指 #p2）；H 28 轮 accepted、documents accepted/28/reviewed sha f24375cc…；closing 7 pass+1na exit0；局限（7 pass+1na 非 8/8、pre_theorem 非 Lean、G10 round29 rejected、thm:2kgtn mapping 残留、非全自动收官等）见 P19；旧法截图均标出处，旧法用户纠正属文档自述。

# v10 截图型 21 页（2026-12-17 最终交付，按业主格式意见重做）

> 最终交付以 v10 为准；v9 及更早记录保留为历史。

- **格式要求落实**：① 所有文字 ≥14pt（python-pptx 自动审：286 个 text run，min=14.0pt，0 个 <14pt）；② 每页在 WPS 中打开并导出 1600×900 PNG、逐页审察：文字/图片重心均衡、字体样式统一（Microsoft YaHei，深蓝/亮蓝/灰三色系）、0 个元素出界（audit_final_v10.py：0 off-slide）；③ 以真实截图为主——Windows 文件资源管理器文件夹内容 10 张、VS Code 中具体文件内容 6 张（含路径/行号/搜索高亮）、main.pdf 页面 2 张；④ 平实介绍，删掉 KPI 卡片、柱状图、数据墙；⑤ 几乎不用矩形框分割（白底 + 细横线/细竖线 + 少量蓝色圆点，参照 `C:/Users/ysc20/Desktop/2/From_Finite_to_Infinite.pptx`）；⑥ 21 页，每特点 3 页（1 页结论 + 2 页证据）。
- **页面地图**：P01 封面 · P02 一页看懂（4 痛点→4 做法）· P03–05 古法 AI4Math（用户反复下指令的循环 + 方法指引引文；S14 analysis/ 与 paper/ Explorer 截图；VS Code 打开 review/final_recheck.md 的 Markdown 预览：“3 致命/5 严重/6 中等/3 轻微”“引入了 3 个新的致命问题”）· P06–07 系统宏观（11 角色/权限边/落点；证据分级/V 签/H 审稿/八格门）· P08–10 特点一（根目录 Explorer；library/ 000000–000020 与 manuscripts/F/ f-proof-000000…000018；code/exp/ 与 out/package/ 含 main.pdf/main.tex/MAPPING.json）· P11–13 特点二（投影度量论 research_papers/；旧稿 pre.tex 第 432 行“Both have periodic rank 2”与第 439 行引理 rank m−1；自审 REVIEW.md “Yes, 2 on both sides”；data/documents.json accepted/28 轮/成立/reviewed sha f24375cc…）· P14–16 特点三（旧法断链对照；MAPPING.json 第 198–217 行 thm:main→stmt:000402#p2→manuscripts/B/b-proof-000109.md→a7bddb8f…；main.pdf p.6 的 Theorem 3.5 与 p.9 Appendix B）· P17–19 特点四（旧法方法指引“直到用户明确指出才全文替换”预览；sessions/ 6 份日志 + out/report/ 审稿台账与 STATUS；边界：raw 8h57m/3 次插话/exit5、5 趟 operator 收口、lp-ball 预算自动停）· P20 诚实边界（7 pass+1na 非 8/8；pre_theorem 非 Lean；G10 round29 rejected；thm:2kgtn mapping 残留等）· P21 Thank you。
- **WPS 实测**：用 `KWPP.Application` 打开最终 PPTX，`SaveAs(...,32)` 导出 PDF（2.28 MB / 21 页），`Slides.Item(i).Export(...,'PNG',1600,900)` 导出 21 页；审察拼图在 `v10/review/`（3 张总览 + 4 张细节），全部 21 页在 `v10/wps_slides/`。截图源文件在 `v10/screens/`（18 张）；构建脚本 `v10/build_v10.py`；字体/边界审计 `v10/audit_final_v10.py`。
- **事实口径**：与 v9 相同（000402 双证明路径：proof#1 F/f-proof-000018.md da9f…、proof#2 B/b-proof-000109.md a7bddb8f…；MAPPING thm:main 指 #p2；documents accepted/28 与 review.report round 29 G10 rejected 同时披露；thm:2kgtn 历史 mapping 错配；主定理 pre_theorem 非 Lean；投影度量论有内部 AI 审稿、无外部独立评审）。

# v9 证据型 20 页：四特点 × 盘上证据（2026-12-17 最终交付）

> 本文件上方的 v8 记录保留为历史；最终交付以 v9 为准。

- **结构**：P01 封面（汇报人于家祺 + 仓库 URL）· P02 一页看懂（古法四痛点↔四特点↔证据页索引）· P03–04 古法 AI4Math（工作流 + S14 六类痛点/投影度量论桥）· P05–06 系统宏观（流水线角色/边/落点；四道保险）· **P07–09 特点一 工作区干净（结论 + S14 analysis 26 文件/0 子目录 + 新工作区 1,204 文件地图与可核性）** · **P10–12 特点二 独立审稿（投影度量论内部 AI 审稿/假定理残留 + V v-000010→v-000011 拦下定义缺口 + 000402 写回/H 28 轮 accepted）** · **P13–15 特点三 逻辑链自包含（旧法断链 + 五步回查 thm:main→000402#p2→b-proof-000109→a7bddb8f→V 3/3 + 10 页 517 行/15 步/引用 3=3=3）** · **P16–18 特点四 全流程自动（旧法守盘 + raw 8h57m/159 步/1,810 calls/3 次插话 + operator 收口与真实预算自动停 lp-ball-5/7）** · P19 诚实边界（7 pass+1na 非 8/8、pre_theorem 非 Lean、非全自动收官、G10 round29 rejected、mapping 残留等）· P20 结语。
- **证据入口**：`evidence/old_pains.md`（S14：80 文件/43 md/15 审稿/8h09m/45 页；修 10 新 3 致命；analysis 26/0；T_11 三口径）、`evidence/projection_case.md`（3,844 文件/11 卷+11 篇/11 份内部 AI 审稿/393 条/19 fatal；P4 假 rank 自审背书；P2/书卷第五卷 √N；7 份残留）、`evidence/workspace_clean.md`（1,204 文件/12 目录/259 手稿/110 代码/21 文献；15/15 counter、97/97 artifact sha）、`evidence/review_chain.md`（V v-000011、H 28 轮、documents accepted/28、MAPPING 10 行、引用 3=3=3；残留 thm:2kgtn 1e704d9e 属 b-proof-000038 等）、`evidence/autonomy.md`（raw 8h56m40s/1,810 calls/$5.554；3 次插话；5 趟 operator；lp-ball-5/7 72 字→$5 自动停；G10 round29 rejected）。
- **事实口径更正**（已写入 v9 与 README）：MAPPING 的 thm:main 行是 `stmt:000402#p2 → manuscripts/B/b-proof-000109.md → evidence_sha a7bddb8f…`；`da9f…` 是 proof#1 `manuscripts/F/f-proof-000018.md` 的 V 签（同为 3/3）。rem:even/odd 不是 MAPPING 行。文档 accepted/28 与 15:39 review.report round 29 rejected（G10: 8 条历史 finding line=null）口径冲突；thm:2kgtn 行历史错配（1e704d9e 属 b-proof-000038；干净链用 000204 #p4 d8082496）；均已在 v9 P19 披露。
- **构建**：`python -B build_v9.py --final`（20 页，0.76 MB）→ PDF 20 页（2.74 MB）；旧 v8 构建脚本（build_full.py/slides_tail.py 等）仍在同目录作历史。

# deck-v2 — 《系统功能与核心优势》演示文稿（v8，17 页）

2026-12-17 重写，对应仓库交付的 `agentflow_系统功能与核心优势_对比实证.pptx` / `.pdf`。

## 与上一版（v7）的区别
- v7 是"把内容画成整页图片、幻灯片只留 30–70 字"的图版式；v8 回到**原生可编辑的演示文稿**：标题、正文、表格、卡片、代码块都是 PowerPoint 文本/形状，可直接改。
- 内容以当前系统实现与本次真实运行为准：11 角色 / 68 动作 / 130 工具 / 16 表 / 8 格门；五元位与等级；V 签绑正文 sha；H 审稿闭环；八格五态；事件重放/继承/自愈；Lean 4 与穷举证书两个 theorem 入口；本轮 16,381 条判据与 p391。
- 对照从"古法 vs 新法"的口吻改为**同题两次真实工作区的证据对照**：旧流程（2026-07 历史工作区，论文标题/摘要口径、review 待办、文末参考文献）vs agentflow 本次 my-research-7 重跑（MAPPING、V 签、H 轮次、八格门读数）。
- 每页附讲稿备注（含数据出处、可复算命令与口径说明）。

## 文件
- `cover_bg.jpg` — 封面深色「证据星座」底图（3200×1800，Pillow 生成）
- `k4_deck.png` — 同题案例的 K4 定向示意图（Pillow 生成，透明底）
- `deck_lib.py` — 主题与 python-pptx 工具层
- `build_deck.py` + `slides_tail.py` → `build_full.py` — 17 页生成脚本（合并版）
- `collect_facts.py` — 从 `projects/my-research-7` 收集本次收工读数并写 `facts.json`；`build_full.py --final` 覆盖仓库根的 pptx

## 重跑（在本仓库根，需 python-pptx / Pillow / pypdf 的 Python 环境）
```
python temp/pptrework/collect_facts.py        # 事实源（若保留 temp 工作目录）
python temp/pptrework/build_full.py --final
```
本次使用 DSH 自带 Python（3.11 环境，含 python-pptx 1.0.2 / Pillow 12 / pypdf）；所有文字与数据来自工作区现算，未使用旧 deck 的 v7 图版。

## 2026-12-17 最终读数与状态（与 v8 成稿同批）

- 论文：H 第 26 轮终审「成立」；documents.status=accepted；reviewed sha `2fcdc7d7…`；8 页。
- 论文结论：Theorem 3.4（stmt:000204）与 Proposition 3.1（stmt:000064）为已证（V 签）；原 thm:main / even / odd 撤为 Conjectures；3 个猜想在论文中明示未证。
- 完美工作区（最终，2026-12-17 15:44）：H 第 28 轮对**恢复主定理**的 10 页论文 accepted（`reviewed_paper_sha256=f24375cc…`=现行 main.tex）；`thm:main ← stmt:000402`（pre_theorem，V 3/3 成立签 da9f…，15 步证明），旧 000368 abandoned（math_error，v-000011 定义缺口）；MAPPING 10 条；`rem:even`/`rem:odd` 为 g(n) 奇偶闭式注记；Lemma 3.2 由 Lean 4.7 机核（stmt:000165）；28 findings（fixed 21 / wontfix 5 / superseded 2 / open 0）。
- 收工门最终读数：**7 pass + 1 na（literature_pending）· 0 fail · 0 unknown → pass（exit 0）**，`can_close=True`、retire 干净、programs 已停；预算 $7.6156 / $20，墙钟 15h39m（含收口 + 完美化），339 任务 / 120 done，403 命题 / 120 实验 / 378 关系 / 94 依赖；15,384 events / 168 artifacts / 55 vsigns / 1 Lean 文件。
- **`demo/my-research-6` 已替换为该完美工作区**；`demo/README.md` 与根 README 同批更新。两处收盘簿记修正（out/clock/state.json 的 tm-000374 `triggered_by` 由 `target_event,cap` 修为 `target_event`；三条停机会话遗留 notice 手工 ack）与证据强度在 demo/README.md 披露。
- 收口/完美化期间产品修复：`e5669c85`（弃题清修复义务）、`1c6b18f4`+`708c656d`（换载体 sha 守卫 + 改述版另立新行，6 条新判据）、`b12fbc01`→`59d01eca`→`d901bfcb`（p392→p395 教法：G 找 D、D 知道 B 的 refute_by_sign 证伪通道，F 手册恢复）、`3f107a43`（clockbookindex 补 ClockStateError 导入 + 2 条判据）。b2 全量在 d901bfcb（16,391 条）全绿；后续 clock 修复后最终全量另见 b2 日志。
- 收口期间产品修复：提交 `e5669c85`（弃题清修复义务）、`1c6b18f4`（换载体 sha 守卫 + 改述版另立新行，含 6 条新判据）、`b12fbc01`（p392：G→D 数学归口、D 手册 B 证伪通道、M 三条处置路）；原盘 `projects/my-research-7` 保留。
