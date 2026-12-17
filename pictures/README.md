# pictures —— PPT 的证据索引与截图说明

本目录是根仓库演示文稿的证据素材与历史索引。

## 当前交付：v8（17 页，2026-12-17 重写）

- 交付物：根仓库 `agentflow_系统功能与核心优势_对比实证.pptx` / `.pdf`。
- **v14.4（2026-12-17，P20 右侧加定义的翻译）** 业主指出第 20 页右侧也给出文字，对几条定义简单翻译 → 右栏新增“四条定义的白话翻译”：2.1 定向图（每条边选一个方向、不能双向无环）；2.2 有向三角形与顶点落在长度 ℓ 的有向圈上；2.3 k-正则、无桥、G(n,k)；2.4 p(G)、f(n,k)、g(n) 及定义域约定（f 只在 G(n,k)≠∅ 时有定义；g(n) 对每个 n≥3 有定义）。左图仍为 main.pdf p.2 原文、6.4in 宽；lede 改“左边是原文，右边把四条定义简单翻成白话”。31 页、395 runs、min 14pt、0 出界、36 图。
- v14.3（31 页，改 P16 文字，上一版）： 业主指出 P16 文字不要描述证明步骤，只简单翻译 Theorem 3.5 本身 → 右侧删掉“证明 15 步分三段…”等，改为白话翻译：设定（n≥3、k、G(n,k)、p(G) 定义）→ f(n,k)、g(n) 定义 → (i)(ii)(iii) 与 g(n) 闭式 → 一句话总结“阈值 p(G)=3 ⇔ k>n/2”；标题改“论文里的数学：Theorem 3.5 主定理”，kicker“特点三｜主定理”，lede“第 6 页：Theorem 3.5 的陈述；右侧把定理本身翻成白话（不写证明步骤）”；左图仍是 main.pdf p.6 原文截图（陈述与证明开头，caption 说明原文）。31 页、390 runs、min 14pt、0 出界、36 图。
- v14.2（31 页，改 P15 描述文字，上一版）： 业主指出 P15 描述性文字罗列大量编号 → 右侧改为解释写作思路（纯文字、不再出现 stmt 编号）：先局部（每条边在三角形里、共同邻点足够多）→ 再全局（两两相容三角形族 + 极大性交换论证，得每个顶点落在有向三角形里的定向，p(G)=3）→ 下界（k≤n/2 构造独立邻域 k-正则图，不含三角形，p(G)≥4，阈值卡在 k>n/2）→ 最后算 g(n)（偶 n/2+1、奇 2⌈(n+1)/4⌉、n=3 得 2）→ 成文顺序（局部计数→覆盖引理→上界→下界构造→主定理）；编号只在左侧 C 报告的截图里作为出处。其余 30 页不变（31 页、386 runs、min 14pt、0 出界、36 图）。
- v14.1（31 页，修 P14 图，上一版）： 业主指出 P14 图的箭头不是三角定向（只有 0→2→4→0 一个有向 3-圈，其余顶点不在有向 3-圈里）→ 重画 graph_7v4reg.png：同一 7 顶点 4-正则图改为真正的三角定向，三个有向 3-圈 **0→2→4→0（蓝）、0→2→5→0（绿）、1→3→6→1（紫）** 覆盖全部 7 个顶点（0、2 共享蓝/绿；4 蓝；5 绿；1、3、6 紫；其余边灰并全部定向）；图注同步说明；其余 30 页不变（31 页、min 14pt、0 出界、385 runs、36 图）。
- v14（31 页，第三轮批阅重做，上一版）： 逐条落实 Desktop/agentflow_系统功能与核心优势_对比实证.pdf 第三轮批注：① 封面副题下那行改为“系统功能与核心优势：真实工作区、证据链与论文；古法工作区对照见附录 A1–A7。”（批注“很不准确，改”）；② 工作区顺序按批注重排：P05 稿号制度 → P06 文献库 → P07 A 文献检索（原 B1 提前到文献库后）→ P08 F 证明稿 → P09 E 实验（原 B2 提为正式 E 页）→ P10 L 形式化（另开一页，V 不设页）→ P11 G 论文 → P12 证据等级 → P13 继承；③ P05 末句改“在后面的‘F 的证明稿’页…”，与顺序衔接；④ P14 研究问题按批注改准确：对固定 n，k 至少取多大才保证所有 n 顶点连通无桥 k-正则图都有全局三角定向；直接叙述“三角定向”定义；⑤ 新增 P15“成文思路：C 给 G 的证明链参考”（c-analysis-000008.md 浅色截图 + 读链：定义→000165→000171→000204→000064→000368/000402），然后 P16 主定理；⑥ P16 删“旧表述…”一段；P17 回查① 删“不用文字描述…”废话，改“论文内容逐条有对应：正文里的每个定理、引理、定义，都在文末对照表中有一行”；P18 回查② B 稿不变；⑦ P19 摘要页：右侧只留“摘要（译）”，删其余展示文字，截图换成完整摘要并放大；P20 正文页：删右侧小块、图放大并去掉红框的 convention 段；P21 几处证明：左 Lemma 3.2（陈述+完整证明）、右 Lemma 3.3（陈述+证明开头），删 Theorem 3.5 重复与底部文字；⑧ 古法：A2 用浅色 final_recheck 截图、统一字阶；A3 改纯文字（假引理/自审背书/内部审稿≠独立闭环）；A4 换成《指引》实战教训速查表 4 条致命/高频问题（#13/#28/#33/#34：引理结论对≠证明正确、大修后重跑完整审稿、不可信任“已修复”、禁“此处从略”）；⑨ 按批注：B3 C/D 页删（C 报告移到研究问题后作证明思路 P15）、B4 G/H 页删、B5 V/L 换为 L 单独一页（P10）、V 不设页；B1 A→P07、B2 E→P09；附录 B 整体取消。总计 31 页：正文 P01–P24，附录 A1–A7 P25–P31。审计：31 页、385 text run、min=14.0pt、0 出界、36 图；WPS 导出 PDF 3.92MB/31 页 + 31 张 PNG；`deck-v2/v14/` 有 build_v14.py、audit、35 张源截图、31 页幻灯片。
- v13.1（33 页，上一版；封面副标题曾改，随后按第三轮批注重做为 v14，保留在 git 历史） 封面副标题从“四个核心优势 · 真实数学产出与工作区证据”改为“**从工作区、证据链，到一篇可回查的数学论文**”，与主标题“把 Vibe Mathing 做成可审计的科研流程”及全稿结构（工作区 P06–P10 → 证据链 P11–P15 → 论文 P16–P19）一致；其余页面与 v13 相同（33 页、min 14pt、0 出界）。
- v13（33 页，按第二轮批阅重做，上一版）： 逐条落实《…_加水印.pdf》第二轮批注：① P03 把“02 文件与版本失控”补成 3 行，消除批注“这里空行不好看”；② P04 上半完全重写为简单树（M→A,D,G；D→B,E,F；F→V；G→H），下半“各类文件的固定落点”表保留；③ P05 证据等级按“最弱→最强”重排（not_applicable → heuristic → cross_check → pre_theorem → theorem）；④ P07 不再放 F 截图/蓝色选中，只讲“各角色手稿分文件夹 + 稿号制度”；⑤ P08 Lean 截图裁掉右侧 30% 空白并放大 1.5 倍；⑥ P09 展示包含 main.pdf/main.tex/MAPPING.json 的文件资源管理器列表 + 产出论文 PDF 首页上半；⑦ P10 重写继承：写明“台账引用闭包（5 张表被引用的行及文献/手稿/程序/实验日志）”“只继承有真 V 签的（refuted/猜想/假签不继承；签绑正文原字节）”“agentflow init 新工作区 --inherit-from 源工作区（--dry-run 只算闭包）”，并排展示源 my-research-6 与新 my-research-7 两个文件资源管理器视图；⑧ P11 F 稿：左 manuscripts/F/ 文件列表（19 份、无蓝色选中）+ 右一张图（完整命题 + 证明开头，浅色 VS Code），删掉右侧“展示数据”文字；⑨ 新增 P12 研究问题页 + 7 顶点 4-正则图三角定向示意图（0→2→4→0 蓝色有向 3-圈）；P13 论文 Theorem 3.5 与 15 步证明（删“论文附录 B…”一句）；⑩ P14–P15 两张截图链：main.pdf p.6 定理后的 (stmt:000402) → p.9 文末对照表（Theorem 3.5 → stmt:000402#p2 → manuscripts/B/b-proof-000109.md）→ 打开 B 稿看命题+证明；⑪ 新增系统论文 4 页（P16 摘要/首页、P17 定义正文、P18 几处证明 Lemma 3.2+Theorem 3.5、P19 附录 Proof manuscripts/Output Mapping）；⑫ 按批注删页：独立审稿结论页、被拦到放行页、五步回查页、全流程自动页、sessions/out report 页、边界页、诚实边界页、附录 B4 F/B 页（与正文重复）、附录 B7 M 页（M 无需展示落点）；⑬ 古法改名/改说明：A1 叫“古法工作区 1”、A2 为“古法工作区 1（续）”、A3 叫“古法工作区 2”、A4 改为“记录的事故现场”并换浅色宽截图（12.3–12.5，多截 3 倍）；新增 A5–A7 三页 S14 论文截图（摘要页+正文页 / 几处证明 / 附录页）；⑭ 剩余角色附录：B1 A、B2 E、B3 C/D、B4 G/H、B5 V/L。审计：33 页、399 text run、min=14.0pt、0 <14pt、0 出界、45 图；WPS 导出 PDF 4.53MB/33 页 + 33 张 PNG；`deck-v2/v13/` 有 build_v13.py、audit、43 张源截图与 33 页幻灯片。
- v12（33 页，上一版；按第二轮批注重做为 v13，保留在 git 历史） 按业主在《…_加水印.pdf》上对前 9 页的逐条批注修改：① 删除封面底部技术性注脚、P02 底部“本次实际产出…”长注、P03 的“22:07/22:39”细节、P05 的八格收工门与“追加式事件流/16 张台账”技术性底注；② 全稿去掉“不是……而是……”句式（可见文本 0 处）；③ P04 角色页：派活直说（M 直接派 G/B/C/D/H…），并把“固定落点”画成表格（落点/谁写/放什么）；④ P05 重写：证据等级做成表格（等级/含义/能怎么用），V 验谁/验哪些、H 审谁/审哪些写清楚，不再讲 H 的工作纪律与收工门；⑤ 工作区按“什么东西+谁管的”分 4 页（P06 文献库 library/ — A；P07 各角色手稿 manuscripts/ — 各角色写、B 收录；P08 代码库 code/ — E 与 L；P09 论文包 out/package/ — G）；P10 继承功能单开一页；⑥ 独立审稿结论页（P11）只讲 V/H 的职责与审查方面，不堆历史；P12 打开 f-proof-000018.md 展示“命题 + 证明”第 1–5 步（不截稿头参数）；⑦ 所有 VS Code 截图改浅色主题（F/B 稿、F 证明、documents、MAPPING、V 签、Lean、H 台账、G 稿、C/D 报告、E 程序/报告、literature/TXT、M 名册）；所有 Explorer 截图只保留文件列表内容（裁掉标题栏/路径栏/工具栏，批注“这截不要保留/丑”）；⑧ 去掉“110 份=109 py+1 lean、120 实验→110 code_path”等批注“没大用”的统计。P13–P22 为特点二至四证据与总结/边界/致谢（页码重排），P23–P26 为旧法附录 A1–A4，P27–P33 为逐角色附录 B1–B7（保持全角色产出展示）。审计：33 页、447 text run、min=14.0pt、0 出界、0 处“而是”句式；WPS 导出 PDF（2.75MB/33 页）与 33 张 PNG；`deck-v2/v12/` 含 build_v12.py、audit、32 张源截图、33 页幻灯片、review 总览。
- v11（31 页，上一版；按第一轮批注重做为 v12，保留在 git 历史） 按业主两轮意见再重做：① 正文改回“完整论述 + 数学内容”为主——四个优势各 3 页（结论页用完整段落论证，证据页展示主定理 15 步证明、F/B 两份 V 3/3 证明稿、MAPPING 回查、documents accepted、会话/审稿记录）；② 古法 AI4Math 的现场截图全部移到附录 A1–A4（S14 analysis/paper、final_recheck、投影度量论 pre.tex/REVIEW、旧法方法指引）；③ 新增附录 B1–B7 逐角色产出展示：A 文献检索（library/000000 的 PDF+TXT、抽取文本、literature.json 记录）、E 数值实验（exp-000002.py 程序 + e-num-000002.md 报告 supports）、C proof_chain 分析报告与 D 研究手稿、F/B 证明稿（F 第 14–15 步与依赖表、B 签稿）、G 论文稿与 H 审稿台账（round 27–28）、V 签信封与 L Lean 4.7 文件、M 派活名册与收口；④ 截图改为合理裁剪后放大（只取关键内容与行号/选中项），不再展示一堆文件前缀；⑤ 仍满足所有文字 ≥14pt（31 页、380 个 text run，min=14.0pt，0 出界）；在 WPS 中打开并导出 PDF（2.85MB / 31 页）与 31 张 1600×900 PNG，逐页审察（`deck-v2/v11/`：build_v11.py、screens/ 32 张源截图、wps_slides/ 31 页、review/ 4 张总览）。
- v10（21 页，上一版；截图为主、古法内容偏多，已按业主意见重做为 v11；保留在 git 历史）： 按业主格式意见重做：所有文字 ≥14pt（正文多为 16–19pt、标题 28–30pt）；正文以真实截图为主（Windows 资源管理器文件夹 + VS Code 中具体文件内容/行号 + main.pdf 页面）；去掉 KPI 卡片与大面积矩形分割，采用白底、细线、少色的简洁版式（参照 From_Finite_to_Infinite.pptx）；已用 WPS 打开并导出 PDF/21 页 PNG，逐页截图审察（contact sheets 与 21 张 1600×900 PNG 在 `deck-v2/v10/`）。结构：P01 封面 · P02 一页看懂 · P03–05 古法 AI4Math（工作流 / S14 analysis 与 paper 文件夹 / final_recheck 预览）· P06–07 系统宏观 2 页 · **P08–10 特点一 工作区干净（根目录 Explorer、library/ 与 manuscripts/F/、code/exp/ 与 out/package/）** · **P11–13 特点二 独立审稿（投影度量论 research_papers 文件夹 + 旧稿 pre.tex 与自审 REVIEW.md 预览 + 我们 documents.json accepted）** · **P14–16 特点三 逻辑链自包含（旧法断链 / MAPPING.json 文件内容 / main.pdf p.6 与 p.9 附录）** · **P17–19 特点四 全流程自动（旧法方法指引预览 / sessions/ 与 out/report/ 文件夹 / 边界）** · P20 诚实边界 · P21 Thank you。构建与审察资产：`pictures/deck-v2/v10/`（`build_v10.py`、`screens/` 18 张原始截图、`wps_slides/` 21 张 WPS 导出页、`review/` 7 张审察拼图）；PDF 由 WPS 导出（2.28 MB）。
- v9（20 页，上一版；保留在 git 历史与 `deck-v2/` 旧构建脚本）： 按业主指定的四特点重排：古法 AI4Math 2 页（S14 痛点 + 现场）→ 系统宏观 2 页 → 四个特点各 3 页（结论 + 2 页盘上证据）→ 诚实边界 → 结语。构建脚本 `deck-v2/build_v9.py`；逐条证据报告在 `deck-v2/evidence/`（old_pains / projection_case / workspace_clean / review_chain / autonomy）。
- v8（17 页历史版，保留在 git 历史）：以「对系统的理解」重写：11 角色权限边界、五元位→四级证据、V 签绑正文 sha、H 审稿闭环、八格五态收工门、16 表 + 追加式事件流、重放/继承/自愈、同题案例与新旧流程证据对照、Lean 4 与穷举证书两条 theorem 入口、本轮工程质量与诚实边界。
- v8 是**原生可编辑**的演示文稿（标题、正文、表格、卡片、代码块均为 PowerPoint 文本/形状；仅封面底图 `deck-v2/cover_bg.jpg` 与 K4 图 `deck-v2/k4_deck.png` 为自绘位图），不再把内容画成整页图片。
- v8 的素材、生成脚本与数据口径见 [`deck-v2/README.md`](deck-v2/README.md) 与 `deck-v2/`；本次实证数据来自 `projects/my-research-7` 完美工作区（00:01–08:58 初始重跑 + 收口 + 完美化至 15:44，$7.62 / 15h39m、339 任务）。**H 第 28 轮 accepted** 恢复主定理的 10 页论文（`thm:main ← stmt:000402`，pre_theorem，V 3/3 成立签，15 步证明；旧 000368 abandoned；MAPPING 10 条）；收工门 **7 pass + 1 na（literature_pending）→ pass（exit 0）**，`can_close=True`、retire 干净、programs 已停。**`demo/my-research-6` 已替换为该完美工作区**；证据强度与两处收盘簿记修正在 `demo/README.md` 披露。
- v8 的「旧流程」对照只引用同题历史工作区（2026-07）的原始文本：论文标题/摘要、`review/unified_review.md` 待办清单、文末参考文献、目录快照（见 `10_…`–`13_…`、`19_…`、`20_…` 与 `_derived/v4/c2_old_title_vs_abstract.png` 等）；不再使用「古法」称呼。

## 历史记录（v7 及更早，2026-12-16/17 早先版本）

以下保留上一版（v7 简化大字浅色版，14 页整页图版）的素材说明与证据收集记录。v7 的 `_derived/v7/`、`_derived/v6/`、`_derived/v4/`、`_derived/v3/` 与 `temp/ppt-shots/` 仍留在盘上作历史证据；其中的旧 my-research-6 数字、方向判断与「古法」措辞**不代表 v8 的口径**。
---

以下为上一版记录（已被v7取代）

**上一版 v6 图版密集版（16 页，已被v7回简取代）**。由 `temp/ppt-shots/build_deck_v6.py` 与 `make_v6_boards_*.py` 生成。本版另读并引用了 `agentflow/docs/` 的 SYSTEM-INTRO、SYSTEM-COMPONENTS、WORKSPACE-LAYOUT、DESIGN-BASELINE、CHAIN/ROLE 文档的设计事实。
- **原生可编辑文字每页30–70字**：第1–16页实测 `[54,41,39,61,52,49,54,51,69,68,65,68,35,66,35,45]`，最小35、最大69；全部是有信息量的页题、图注或结论，没有占位/空洞口号式重复。
- **正文字号**：全稿最低原生字号14pt（96dpi 18.67px；110dpi 21.39px，且在≥16px、≤22px区间）；p2–p16页题统一15.5pt（96dpi20.67px；110dpi23.68px≤24px）；封面仅品牌34pt与主标题62pt是展示大字，其余说明14–16pt。图表位图为真实设计图版，源字号≥29px，按最终投放约0.5x→约14.5px以上。
- **版面空白率（按承载内容的对象框/图版覆盖面积，栅格化形状包围盒并集）**：实测 p1=0%，p7=20.1%，其余各页约17.3–17.4%空白；**全稿最大20.1%≤40%**。每个图版都是实际设计/案例信息，不是为占面积而铺的纯色块。
- **v6结构（16页）**：p1 全幅可核路线封面；**p2–p6连续5页系统核心框架与设计**＝八层架构、权限边表（真实ALLOWED_EDGES矩阵）、产物身份（真实ARTIFACTS.jsonl字段与对账流程）、证据等级与V签、八格收工门实际读数；**p7–p8共同数学问题**＝K4定向实图＋记号/阈值/证明路线图；**p9–p14案例分析**＝目录整洁度对照、Theorem3.5原文、论文首页边界、审稿闭环、追溯链（新增实际ID与签字段板）、引文→手稿映射；p15优势机制→证据总矩阵；p16真实CLI实测流程图（三步+八条命令退出码）。
- **图表类型（合理利用）**：分层架构图、权限邻接矩阵热图、数据契约表、证据等级阶梯图、八格状态表、数学定义卡+定理依赖路径图、目录/原文对照图、优势证据矩阵、终端流程时序板。全部为真实设计或真实盘上读数；无装饰轨道、无荧光标注、无占位图标。
- **前端展示**：v6不再放任何Web界面截图；p4改用真实ARTIFACTS记录+字段表，更符合“不必过多展示前端”。
- 备份：v5 `temp/ppt-shots/v5_framework_case_backup.pptx`；v3 `temp/ppt-shots/v3_content_first_backup.pptx`；v1深色 `temp/ppt-shots/v1_dark_deck_backup.pptx`。

---

以下为上一版记录（已被v6取代）

**上一版 v5（17 页，2026-12-16 23:47 重排）**：由 `temp/ppt-shots/build_deck_v5.py` 自动校验。每页可编辑可见文字 **30–70字**（第1–17页实测 `[59,70,68,68,65,58,69,69,70,69,68,65,68,70,66,63,68]`，最小58、最大70）。
**字号**：仅封面主标题/品牌（62/34pt）与第2页唯一页题（22pt）使用展示大字；第3–17页页题统一 **15.5pt**（96dpi约20.7px；110dpi约23.7px，≤24px）；所有正文、图注、标签统一 **13–14pt**（96dpi约17.3–18.7px；110dpi约19.9–21.4px，完整落在 **16–22px** 区间）；封面辅助说明为13–16pt。仍为零填充矩形衬底、无装饰性轨道/印章等无意义插图。
**v5 结构（17页）**：
- p1 封面；
- **p2–p6 连续5页＝系统核心框架与设计**：p2 设计主张（代码办杂务、模型做研究）；p3 角色分工图（M主控、A–D研究/整理、E/F/V证据验证、G/H/L成文审校形式化；注明M不能直接唤V/F/L）；p4 产物治理与台账（全稿唯一一页前端界面紧裁）；p5 审校与验证“两把尺”；p6 八格收工门与诚实边界；
- **p7起进入案例分析**：p7–p9 新旧工作区共同数学问题（K4定向示意、p/C/f/g记号、阈值与两条证明腿）；**p10 第一组重点＝文件夹/目录快照对比产物整洁度**（旧目录平铺混放 vs 新工作区按职责分层）；随后按优势分点并配图：p11 优势②表达清晰—Theorem3.5结果陈述；p12 优势②—论文首页边界新旧对照；p13 优势③审校可信—意见闭环对照；p14 优势④追溯到底—定理回签名链；p15 优势⑤引文有据—参考文献 vs Result→Proof manuscript映射表；
- p16 六个系统优势关键词总结；p17 三步上手实测。
**对照与证据**：v5继续使用 `pictures/_derived/v4/` 中干净的裁剪（未新增涂色）。所有论文/PDF派生图均为无荧光带、无彩色外框的300dpi原文紧裁；c3为真实字段渲染文本证据（非UI截图）；c1为真实目录清单渲染。前端界面仅保留p4产物台账一张紧裁截图，避免“过多展示前端”。roles/教学参考仍为中期汇报与PAPER-WALKTHROUGH。上一版v3（21页）备份 `temp/ppt-shots/v3_content_first_backup.pptx`；v1深色备份 `temp/ppt-shots/v1_dark_deck_backup.pptx`。

- 古法工作区（代号）＝ `D:\新乱七八糟\S13_extraction_20260729` —— 古法 vibe mathing 的最终一轮产出（文件时间 2026-07-29～30）。
- agentflow 工作区（代号）＝ `D:\Incubator\demo\my-research-6` —— agentflow 真机导出一趟（2026-12-15 23:24 → 2026-12-16 03:31）。

---

## 1. 原始 Web UI 截图（9 张）

**实际服务命令**（只读缺省档，未加 `--allow-writes`）：

```powershell
python -u -m agentflow --root D:\Incubator\demo\my-research-6 web --port 8765 --json
# -> {"url": "http://127.0.0.1:8765/", "root": "D:\\Incubator\\demo\\my-research-6"}
```

**采集方式**：用 CUA 启动的 Microsoft Edge，通过 DevTools Protocol 在真实 `http://127.0.0.1:8765` 页面抓取视口截图。PNG 均为 **2400 × 1500 px**（1600×1000 CSS，deviceScaleFactor 1.5），不含浏览器 chrome。每张图旁边同名的 `.txt` 页面正文在 `temp/ppt-shots/ui-*.txt`（工作副本），文件名保持对应。

| 文件 | 页面 | 说明 / 读数 |
|---|---|---|
| `01_agentflow_web_首页.png` | `/` | 项目 my-research-6、钉死的工作区根、会话 2026-12-15、预算 20.00/已花 2.41/剩余 17.59、对话 65 条来回；九个导航项。 |
| `02_agentflow_web_在飞.png` | `/live` | 在飞（tasks.running）=0；未收尾循环=2（仍在跑0 / 已不在跑2，G/H 两行，1149 分钟前心跳）。页面明写“未收尾≠在跑”。 |
| `03_agentflow_web_证据链.png` | `/evidence` | 十一栏 · 已回 11/11 栏；命题台账 20 条 · 共 402 条；页面是只读实时读数。 |
| `04_agentflow_web_产物对账.png` | `/artifacts` | 9 张卡；产物台账首屏 20/共59行；每行有 producer/task/字节/类别/一致标识。 |
| `05_agentflow_web_预算.png` | `/budget` | 总额度20.00、已花2.41、剩余17.59；账本840行、106,098,944 tokens、前缀缓存命中率96.97%；只读档追加/重设禁用。 |
| `06_agentflow_web_本机_Lean关闭.png` | `/machine` | 检出 Lean 4.7.0，但 `lean_enabled=false`、`can_do_formal=false`、`formal_mode=prose_review`；“就绪 ≠ 可形式化”。 |
| `07_agentflow_web_使用说明.png` | `/help` | 内嵌的使用说明：第一次用 / 页面地图 / 角色与派活 / 三态语义 / 退出码 / 常见误解。 |
| `08_agentflow_web_验收_无sid视图.png` | `/acceptance` | **保留的原始透明性**：Web 页面没有会话身份（NO_SESSION），所以显示的计数与带 `--sid` 的 CLI closing 不同，并有1条 content-level 判据 unknown。它**不是**最终收工门结论；最终证据是 `cli_logs/02_closing.txt`（带 `--sid 2026-12-15`，exit 0）。 |
| `09_agentflow_web_错误动作_读取超时.png` | `/errors` | 本次大工作区扫描超过页面 15s 时限，页面显示“读不到：请求超时（15000毫秒没有响应）——这一份读数没查成，不是没有数据”，不画 0 错误矩阵。**真实失败也保留**。 |

> 注：页面截图中的部分指示性文案（例如“非 Lean 版缓存”）来自被测工作区/当前产品版本；幻灯片正文只引用与证据相关的读数。

---

## 2. PDF 真实页面渲染（9 张）

用 MiKTeX `pdftoppm` 渲染；不是排版示意图。`10`、`14` 是 150dpi，`15–18` 是 130dpi，`11–13` 是 110dpi。颜色仅作原始 PDF 的真实呈现；PPT 中的裁剪另存在 `_derived/`。

| 文件 | 源文件 · 页 | 为什么保留 |
|---|---|---|
| `10_古法工作区_主论文第1页.png` | 旧 `paper/new_main_paper_v2.pdf` p.1 / 共23页 | 标题“…的完全理论证明”与同页摘要“…其完全消除为开放问题”并存。 |
| `11_古法工作区_主论文第22页_开放缺口.png` | 旧主论文 p.22 | 正文自述唯一开放缺口、结论条件化。 |
| `12_古法工作区_主论文第23页_参考文献.png` | 旧主论文 p.23 | 参考文献只有 4 条，位于文末。 |
| `13_古法工作区_算法论文第1页.png` | 旧 `paper/algorithm_paper.pdf` p.1 / 共12页 | 与 `algorithm_paper.log` 的 15 条 `\Hstar` 未定义 / 2 条 `Missing $` 对照：PDF 可见“商图。”“若 的底图”等处符号缺失。 |
| `14_agentflow工作区_论文第1页.png` | 新 `out/package/main.pdf` p.1 / 共9页 | 标题、摘要、证据强度和未解范围同页写清。 |
| `15_agentflow工作区_论文第5页_主定理.png` | 新 main.pdf p.5 | Theorem 3.4 与 Theorem 3.5（含 (i)(ii)(iii) 与 `(stmt:000368)`）；证明可定位。 |
| `16_agentflow工作区_论文第7页_讨论与开放问题.png` | 新 main.pdf p.7 | §4 Discussion and open problems，明确不声称什么。 |
| `17_agentflow工作区_论文第8页_证明手稿映射.png` | 新 main.pdf p.8 | Appendix A 台账指认 + B proof manuscripts 表（Result of Section 3 / Identifier / Proof manuscript）。 |
| `18_agentflow工作区_论文第9页_附录映射表.png` | 新 main.pdf p.9 | Appendix Output Mapping 表（由 MAPPING.json 渲染）。 |

---

## 3. CLI 实测原文（`cli_logs/`）

`_commands.txt` 是实际执行过的两条流程命令清单（PowerShell）；`_summary.tsv` 是 8 条 quickstart 与 4 条 demo 复跑的退出码/耗时。每个 `NN_*.txt` 是对应命令的完整 stdout+stderr 原文（UTF-8）。

### A. USER-GUIDE-CLI.md §7「最小可复现流程」— 零花费

工作区：**全新空目录** `D:\Incubator\temp\ppt-userguide\ws`；环境 Python 3.11.4 / agentflow 1.0.0 / Windows。**没有调用付费模型**。

| 步骤 / 文件 | exit | 关键读数 |
|---|---:|---|
| `01_init.txt` | 0 | 新增 23 个系统文件/目录；生成 README 29,587 B。 |
| `02_start_dryrun.txt` | 0 | 打印模式 research、模型、预算、会写什么；“不花钱（试运行一次模型都不调）”。 |
| `03_project_run.txt` | 0 | `project run --name guide-proj --start cold`；没给 `--topic` ⇒ 只登记冷启动，不跑模型，不建 out。 |
| `04_project_list.txt` | 0 | `guide-proj ✓ ok · cold`。 |
| `05_status.txt` | 0 | 16 张表 + events 日志，全0行。 |
| `06_stats_gates.txt` | 0 | pass=0 · fail=1 · unknown=4 · na=3（substance=fail 如实拦住）。 |
| `07_closing.txt` | **2** | unknown；m_says_done=False；“M 没提交自己的判据 ⇒ 没查成，不是可以交”。 |
| `08_doctor.txt` | **1** | 检出 Lean/模型 key 已配置；Lean 开关关着 ⇒ 有缺。 |

8 条合计约 **10.1 s**（1.13+2.12+2.22+0.73+0.77+0.96+1.14+1.05）。

### B. `demo/my-research-6` 只读复跑

| 文件 | exit | 关键读数 |
|---|---:|---|
| `01_verify.txt` | 1 | **未全绿**：21 error + 10 warning。21 error 全是 `task_depth_discontinuous`；warning = 8 `task_still_running` + 1 `active_stmt_quote_unverified` + 1 `proof_stmt_without_formal_backing`。见 PPT 边界页。 |
| `02_closing.txt` | 0 | 收工结论 pass（exit0）· 八格 6/8 pass（acceptance/artifact_ledger/contradictions/delivery/substance/user_pending）· load_bearing & literature_pending = NA · failed=[] · can_close=True · 15.5 s。 |
| `03_stats_cost.txt` | 0 | 合计 2.407238 USD / 106,098,944 token / 840 行；按角色：B .847340, G .531440, H .403485, M .229016, V .198814, F .099837, C .059884, D .023472, secretary:B .008287, secretary:V .005663。 |
| `04_stats_gates.txt` | 0 | 无会话身份时若干格为 unknown；带 sid 的最终判定看 `02_closing.txt`。 |

---

## 4. `_derived/` 裁剪（仅做 PPT 排版用；原始图不动）

| 文件 | 来源 | 用途 |
|---|---|---|
| `s06_artifacts_top.png` | 04 页截图裁 2400×1320 | v2 slide 04 产物台账 |
| `s07_home_top.png` | 01 首页（全图） | v1 留档；v2 slide 06 直接用原图 01 |
| `s14_budget_top.png` | 05 预算截图（上 1050px） | v1 留档；v2 slide 12 改用完整原图 05 |
| `s12_evidence_top.png` | 03 证据链截图（上 1120px） | v2 slide 10 证据规模 |
| `s10_oldalgo_bottom.png` | 13 旧算法论文 p1 局部（y820–1287） | v1 留档；v2 不再放此局部（结论细节移入备注） |
| `s11_mapping_table.png` | 17 新论文 p8 局部（y70–1000） | v2 slide 09 追溯链 |
| `s16_live_top.png` | 02 在飞截图（上 1120px） | v2 slide 14 可观测性/边界 |

---

## 4e. `_derived/v7/`（当前 v7：简化大字圆/线图＋实际Explorer截图）

| 文件 | 页 | 内容/口径 |
|---|---:|---|
| `cover_board.png` | p1 | 浅色渐变；右为6个圆形节点的可核路线，左下设计主张；仅圆/线/文字，无卡片 |
| `p02_model_vs_code.png` | p2 | 两个大圆：模型负责（提猜想/判取舍/写清楚）与代码操办（取文献/跑实验/记账/调度/排版/收口） |
| `p03_roles_map.png` | p3 | 11角色仅为带字母的圆形节点+中文名，分研究/证据/成文三组色；不画权限矩阵 |
| `p04_artifact_identity.png` | p4 | 写盘→登记→对账→收工门四圆；一行真实样例字段（C/t-000055/path/1006B/sha…）；无JSON长表/UI |
| `p05_two_rulers.png` | p5 | 两个大圆H审校/V验证，各4句重点；“产出者不给自己发签” |
| `p06_gate_ring.png` | p6 | 中心“八格收工门”+8个环形节点：6实心=本次通过，2空心=不适用；无表格框 |
| `p07_k4_question.png` | p7 | 纸底K4合法定向：两个有向三角形覆盖全部4点（p(G)=3） |
| `p08_threshold_simple.png` | p8 | 极简阈值结果：主结果+上界链+下界链+g(n)三段公式+边界公开问题；仅大字/线/小圆，无卡片 |
| `p09_explorer_old_paper.png`、`p09_explorer_new_root.png` | p9 | **真实Explorer窗口截图裁剪**：旧`S13_extraction\paper`（13项混放）vs新`my-research-6`根（19项分层） |
| `p12_trace_chain.png` | p12 | 5大圆环链：主定理Theorem3.5→stmt:000368→b-proof-000060.md→正文sha5cdd09a9…→V签成立；含真实MAPPING/签written_by、改字失效、稿件sha一致 |
| `p14_quickstart.png` | p14 | 浅底大字：init / start --dry-run / web --port8765三步+退出码0/1/2及“先试跑不花模型钱” |

实际Explorer原始截图：`pictures/19_explorer_古法工作区根目录.png`、`20_explorer_古法工作区_paper混放.png`、`21_explorer_agentflow工作区根目录.png`（屏幕1974×836，实际打开路径后截取，未改字）。v7 p9用的是20/21的裁图，只裁掉左侧导航残边，保留完整地址栏与文件列表。

---

## 4d. `_derived/v6/`（上一版v6密集图版；v7仅沿用干净的c2/c3/c4原文裁剪）

> 全部为信息图或真实证据板，不是装饰。内容取自 agentflow/docs 的现行设计以及 `D:\Incubator\demo\my-research-6` 的真实字段/读数。2400×1120 px（封面2400×1350），在幻灯片上约12.52in宽。

| 文件 | 页 | 真实内容/来源 |
|---|---:|---|
| `cover_board.png` | p1 | 一条研究的可核路线（SYSTEM-INTRO §2.3/§5主干）+设计主张（中期汇报/文档：代码办杂务，模型做研究） |
| `p02_architecture_8layers.png` | p2 | SYSTEM-INTRO §2.1 八层架构：数据/声明/工具/角色/循环/编排/质量/用户面，每层真身+保证 |
| `p03_permission_matrix.png` | p3 | ALLOWED_EDGES逐格邻接矩阵（M→A B C D E G H；A→B；B→C D H L V；D→A B C E F；E→B D V；F→A C D E V；G→C D H；H→A E；L→C；C/V空出边）+结构事实 |
| `p04_artifact_identity.png` | p4 | 真实 `ARTIFACTS.jsonl` 第一条记录（C分析报告c-analysis-000000，sha 49870c04…c17b，bytes1006，task t-000055）+schema字段+对账四步 |
| `p05_evidence_grades.png` | p5 | SYSTEM-INTRO §7 证据五元位(owner E/F/V/L/H)→等级阶梯(conjecture/strong_conjecture/pre_theorem/theorem)+V签3轮/绑正文sha+三态/六种签读数 |
| `p06_eight_gate_report.png` | p6 | SYSTEM-INTRO §6 八格各自判什么+本工作区closing只读复跑真实状态（6 pass: contradictions,delivery,user_pending,substance,acceptance,artifact_ledger；2 na: load_bearing,literature_pending）+五态口径 |
| `p07_k4_question.png` | p7 |  K4具体合法定向：青三角0→1→2→0、金三角0→1→3→0共享深色边0→1，覆盖全部4点⇒p(K4)=3；灰边2→3不参与 |
| `p08_problem_roadmap.png` | p8 | 共同问题四定义p/C/f/g、主结果f(n,k)=3当且仅当k>n/2且C非空、上界Lemma3.2→3.3→Thm3.4→Thm3.5、下界Prop3.1→f≠3、非空性及g(n)三段公式、边界公开问题；参考PAPER-WALKTHROUGH p2–p5,p14–p18 |
| `p13_trace_evidence_board.png` | p13 | 真实链条：Theorem3.5→stmt:000368→b-proof-000060.md(18489B)→正文sha5cdd09a9…→V sign成立；另列MAPPING字段、vsign证据、正文sha与.md文件sha区别(9582ed8c…)、main.tex sha47b669…与COMPILE-RECEIPT/H round10/documents四处一致 |
| `p15_advantage_matrix.png` | p15 | 六优势×真实机制×实证页索引：组织有序/表达清晰/审校可信/追溯到底/引文有据/交付有门 |
| `p16_cli_tested_flow.png` | p16 | 真实CLI实测：init→start --dry-run→web --port 8765三步行为；8条完整命令退出码(init0/dryrun0/project run0/list0/status0/stats gates0/closing2/doctor1)；来源 pictures/cli_logs、USER-GUIDE-CLI §7 |
| `evidence_plate.png` | p9–14 | 统一浅薄荷证据图版（实际承载原文/目录对照截图） |

原始设计依据：`D:\Incubator\agentflow\docs\SYSTEM-INTRO.md`、`SYSTEM-COMPONENTS.md`、`WORKSPACE-LAYOUT.md`、`DESIGN-BASELINE.md`、`CHAIN-*.md`、`ROLE-*.md`；以及参考 `中期汇报-AI-for-Math-多智能体研究系统.pptx`、`demo/PAPER-WALKTHROUGH.pptx`。工作区原件只读，脚本与派生图片只在 `temp/ppt-shots`、`pictures/_derived/v6`。

---

## 4c. `_derived/v4/`（上一版干净证据图；v6继续使用的原文/目录裁剪）

> 用户反馈“截图中荧光标注多处不准确”。v4 的做法不是重调颜色，而是**完全去掉荧光标注**：所有论文/PDF截图只保留原页面紧裁与留白，不加任何半透明色带、外框或手绘箭头；强调靠页面上的图外标题与图注。

| 文件 | 尺寸 | v5放在哪页 / 内容 | 干净图片口径 |
|---|---:|---|---|
| `k4_orientation_explainer.png` | 2000×900 | **v5 p7** 共同问题：左无向K4；右一个合法定向，青三角0→1→2→0 + 金三角0→1→3→0，共享深色边0→1，灰边2→3；两枚有向三角形覆盖全部4点，故p(K4)=3 | 为本稿重画的数学示意图（非装饰）；箭头逐边校验；投放宽6.94in，图内文字≥约14px@96dpi |
| `ui_artifacts_focus.png` | 1700×610 | **v5 p4** 产物台账（全稿唯一前端截图）：表头+四行，路径/谁产出/绝对编码/类别/与盘上这一份/字节/任务/登记时间 | 原截图(330,730)–(2030,1340)紧裁，未改字；投放宽12.0in |
| `c1_old_directory.png`、`c1_new_directory.png` | 各2200×360 | p10 对照①旧/新工作区目录快照 | 由真实文件清单渲染；投放宽11.86in；小字≥约22px@1467 |
| `p5_theorem_focus.png` | 2000×423 | p11 Theorem3.5完整陈述（含三结论与stmt:000368） | **v4无荧光带**；300dpi main.pdf p5紧裁；投放宽12.0in |
| `c2_old_title_vs_abstract.png` | 2000×543 | p12 旧主论文p1标题+同页摘要 | **v4无琥珀高亮带/无框**；300dpi原PDF紧裁；投放宽10.2in |
| `c2_new_abstract_scope.png` | 1900×324 | p12 新main.pdf p1 Abstract结尾（自陈无机器核验/无计算搜索/未定k≤n/2） | **v4无青色高亮带**；300dpi原PDF紧裁；投放宽10.2in |
| `c3_old_review_status.png` | 2000×360 | p13 旧审稿清单F2/F3/F5原待办状态 | **文本证据渲染图（非UI截图）**：逐字据 `review/unified_review.md`；去掉emoji；无荧光标注 |
| `c3_new_review_verdict.png` | 2000×360 | p13 新终审round10 verdict成立+paper_sha256 | 据 `out/report/h-review-ledger.jsonl` 末行字段；**文本证据图**；无荧光标注 |
| `c4_old_references.png` | 2000×367 | p15 旧主论文p23参考文献标题+[1] | **v4无外框**；300dpi原PDF紧裁；投放宽10.0in |
| `c4_new_mapping_table.png` | 2000×482 | p15 新main.pdf p8 Result→Identifier→Proof manuscript表（含Theorem3.5→stmt:000368→b-proof-000060.md） | **v4无绿色高亮带**；需要按行人工对读；300dpi原PDF紧裁；投放宽10.0in |

`ui_home_focus.png` 与 `ui_budget_focus.png` 也留在v4目录作归档；v5按“不必过多展示前端”只保留p4一张产物台账界面，不再展示首页/预算前端；预算与用量口径保留在备注。

---

## 4b. `_derived/v3/`（上一版 v3 的紧裁图片与对照图，已被v4取代）

| 文件 | 尺寸 | 放在哪页 / 干什么 | 裁剪与字级 |
|---|---:|---|---|
| `ui_artifacts_focus.png` | 1700×610 | p7 产物台账：保留表头+四行，显示“谁产出的/类别/与盘上这一份/任务/登记时间” | 原图(330,730)–(2030,1340)紧裁，未改字；投放宽12.0in |
| `ui_home_focus.png` | 1350×544 | p10 一个入口：上块品牌/工作区根/九个导航 + 下块工作区与花费 | 原图两块紧裁拼为一张；投放宽10.8in；去掉了右侧被截断的缓存说明 |
| `ui_budget_focus.png` | 700×185 | p18 预算：标题+总预算/已花/剩余+储备线 | 原图(330,440)–(1030,625)紧裁；投放宽8.8in |
| `c1_old_directory.png` | 2200×360 | p9 对照①旧工作区目录快照 | 由实际目录清单渲染的图片（非UI截图）；投放宽11.86in；小字≥约22px |
| `c1_new_directory.png` | 2200×360 | p9 对照①新工作区按职责分层 | 同上；小字≥约22px |
| `c2_old_title_vs_abstract.png` | 2000×543 | p12 对照②旧主论文首页：标题“完全证明”vs 摘要“开放问题” | 300dpi原PDF两处原文紧裁+浅琥珀高亮带；投放宽10.2in；正文≥约24px |
| `c2_new_abstract_scope.png` | 1900×324 | p12 对照②新论文Abstract结尾：证据强度与未解范围 | 300dpi原PDF紧裁+浅青高亮带；投放宽10.2in；≥约24px |
| `c3_old_review_status.png` | 2000×360 | p14 对照③旧审稿清单：F2/F3/F5原待办状态 | 逐字据 `review/unified_review.md` 渲染；去掉emoji；投放宽10.4in；字级33–37px→≥18px |
| `c3_new_review_verdict.png` | 2000×360 | p14 对照③新终审：round10 verdict成立 + paper_sha256 | 字段据 `out/report/h-review-ledger.jsonl` 末行；投放宽10.4in；≥18px |
| `c4_old_references.png` | 2000×367 | p16 对照④旧主论文p23：参考文献标题+第[1]条 | 300dpi原PDF紧裁；投放宽10.0in；≥约22px |
| `c4_new_mapping_table.png` | 2000×482 | p16 对照④新main.pdf p8：Result→Identifier→Proof manuscript 表，高亮Theorem3.5行 | 300dpi原PDF紧裁；投放宽10.0in；表内正文≥约18px |
| `p5_theorem_focus.png` | 2000×423 | p11 论文把结果说清楚：Theorem3.5完整陈述+(stmt:000368) | 300dpi main.pdf p5紧裁+浅青高亮；投放宽12.0in；≥约24px |

> 图内文字口径：以上为按 1467×826 整页渲染比例从源字级换算的最小可见字级；在1920全屏会更大。截图/PDF原图像本身不重排；v3仅做紧裁、少量浅色高亮带、拼合（home上/下两块）与目录快照渲染。所有原始图片仍在 `pictures/` 顶层不改动。

---

## 5. 关键数字的口径（避免误读）

- **30 / 911 个文件**：`Get-ChildItem -Recurse -File`。旧总字节 3,358,078；新 102,410,164（其中 `.miktex` 工具链缓存 37 个文件，是隔离的缓存，不当作论文/证据产物计数）。旧 35 页 = 主论文 23 + 算法论文 12；新 main.pdf 9 页。
- **40 / 40 sha 一致**：`ARTIFACTS.jsonl` **59 条追加式登记** → 按 path 取最新一条 → **40 个唯一最终路径**逐一用 `hashlib.sha256` 复算，与登记的 sha256 完全一致、无缺失。直接拿每条历史行比会有19个 mismatch，因为旧版本/旧编译登记被保留了下来（追加式历史）；不能把它误读成最终产物被改。`main.pdf` 的 paper-pdf 类登记有8条。
- **收工门 vs verify**：`closing --sid 2026-12-15` 通过（收工八格 6 PASS + 2 NA，exit 0）**不等于** `verify` 全绿；只读验证 exit1，残留见 `cli_logs/01_verify.txt`。两者检查对象/用途不同，PPT 边界页都写明。
- **审校**：`data/documents.json` 的 `000000.review_rounds=10`、`review_verdict=成立`、`reviewed_paper_sha256=47b669115f93b0f9f58bd5a73fe23e4d4494db70ada11812ae5d50de3ac4dd70`，与盘上 `main.tex` 的 sha256 一致。`h-review-ledger.jsonl` 共13行，覆盖 round 2–10；最终 round 10 verdict=成立。**注意**：`out/report/000000-review.md` 文件本身是第8轮的 `rejected` 快照（历史保留），不是最终报告；最终 accepted 的证据是第10轮 ledger 行 + `DOC-SIGNATURES.jsonl` 的 verdict=accepted。H 的 accepted 只覆盖机械可判档（`claims_semantically_judged=0`），不判数学真假；V 的逐行证明审阅是另一把尺。
- **378 / 378 引文**：是 `data/relations.json` 的 378 条关系均有 `quote`/`quote_span` 且 `quote_verified=true`。**不是**论文正文有378条引文：论文正文10条 claims 全是自产结果，3篇文献仅背景引用，`quote_verified_rows=0`（P10/P11 如实标 N/A）。
- **7/7 V签**：`MAPPING.md` 11行中7个结果环境（1 proposition +2 lemmas+4 theorems）标注 `已签（判决：成立）`；4个定义行标 `未审`（定义无需证明签）。Theorem 3.5 的完整链：`main.tex (stmt:000368)` → `MAPPING.json thm:main` → `statements 000368` → `manuscripts/B/b-proof-000060.md`（正文 sha 5cdd09a9…，整个文件 sha 9582ed8c…）→ `out/vsigns/5cdd09a9….json`（verdict=成立）。不要把“正文 sha”和“文件 sha”混为一个。
- **COMPILE-RECEIPT**：tex_sha256 & pdf_sha256 均与盘上 `out/package/main.tex`/`main.pdf` 重算一致；新 main.log 0 error、0 undefined refs/cites、1 overfull；pdflatex 2 次 exit0。旧算法论文 `algorithm_paper.log`：17条 `!` 错误 = 15条 `Undefined control sequence`（`\Hstar` 未定义）+ 2条 `Missing $ inserted`；overfull 17；旧主论文 log 0 error但 overfull15。旧主论文137处 `\ref`/61 `\label`；新47 `\ref`/12 `\label`。
- **旧工作区互相对不上**：旧 `交接文档.md` 点名的 `code/param_enumerator_s13.py`、`code/conflict_analyzer.py`、`data/pilot_results.json` 在目录内不存在；另有包外 `C:\Users\ysc20\Desktop\Claude数学研究方法指引.md`；`paper/README.md` 指向不存在的 `archive/` 且称 PDF 已移入其中（PDF 仍在 `paper/`）；旧 tex 第24行标题“完全理论证明” vs 第63行摘要“其完全消除为开放问题”。旧审查表 `review/unified_review.md` 还留有 F2/F3/F5 的“需整合/展开/添加”标记（无稿件 sha 绑定，不能从目录判定最后状态）。
- **两边都没有修改**：仅只读盘点、只读 Web、只读 CLI 复跑；`git diff -- demo/my-research-6/data/events.jsonl` 无内容差异（该文件 mtime 仅被只读访问刷新，字节数仍为 4,191,004 与初始一致）。

---

## 6. 工作副本（未放进 pictures）

`temp/ppt-shots/` 有探针脚本 `probe.py`/`probe2.py`、CDP 截图辅助脚本、原始捕获的页面正文 `ui-*.txt`、探针结果 `probe.json`、幻灯片生成脚本 `build_deck.py`；`temp/ppt-userguide/ws` 是实测 init 的全新空工作区。它们是复算留档，不属于正式交付图片。
