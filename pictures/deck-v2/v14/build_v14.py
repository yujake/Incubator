# -*- coding: utf-8 -*-
"""v14 — 第三轮批阅：重排工作区（稿号→文献→A→F→E→L→G→证据→继承），C 证明思路在主定理前，论文截图重截，古法 A2–A4 重写。

31 slides: P01–24 main; P25–31 Appendix A1–A7 (古法工作区 1–5 + S14 论文 3 页); 无附录 B。
Style inherited from v10: white, thin rules, no cards, all text >= 14pt.
"""
from __future__ import annotations

import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_v10 as V  # noqa: E402
from deck_lib import blank, notes, rect, oval, line, textbox  # noqa: E402
from PIL import Image as PILImage  # noqa: E402

V.TOTAL = 31
TOTAL = 31
BASE = pathlib.Path(r"D:\Incubator")
OUT = BASE / "agentflow_系统功能与核心优势_对比实证.pptx"
DRAFT = HERE / "draft_v14.pptx"
SCR = HERE / "screens"

NAVY, BLUE, TEXT, MUTED, MUTED2, RULE, WHITE = (
    V.NAVY, V.BLUE, V.TEXT, V.MUTED, V.MUTED2, V.RULE, V.WHITE)


def P(*a, **k):
    return V.P(*a, **k)


def T(s, x, y, w, h, paras, anchor="top"):
    return V.T(s, x, y, w, h, paras, anchor=anchor)


def frame(s, kicker, title, page, title_size=28.0, lede=None):
    return V.frame(s, kicker, title, page, title_size=title_size, lede=lede)


def img(s, name, x, y, w=None, h=None, border=True):
    return V.img(s, name, x, y, w=w, h=h, border=border)


def hline(s, y, x1=0.85, x2=12.5, color=RULE, width=0.9):
    return V.hline(s, y, x1=x1, x2=x2, color=color, width=width)


# -*- coding: utf-8 -*-
# -*- coding: utf-8 -*-
# v14 new / rewritten slides (third-round review).

def p10_L(prs):
    s = blank(prs, WHITE)
    frame(s, "工作区｜形式化 · L", "L｜形式化：一个自包含的 Lean 4.7 文件", 10, 27,
          "L 只做机器可核的引理：code/formal/formal-000002.lean 对应 Lemma 3.2（stmt:000165）；exp:500000 机核 verified。")
    img(s, "crop_light_L_head_tight.png", 0.85, 1.84, w=8.0)
    T(s, 0.85, 5.56, 8.0, 0.3, [P("code/formal/formal-000002.lean 第 1–21 行：Lemma 3.2 的编码与三步映射（VS Code 浅色主题）。", size=14, color=MUTED)])
    T(s, 0.85, 6.06, 8.0, 0.8, [P("自包含 Lean 4.7（不 import Mathlib）；按定义级编码 vertices / adj / k-regular / N(x) / cardinality；把 Lemma 3.2 的三步论证映射到台账 proof_text；exp:500000 机核 verified。", size=15.5, color=TEXT, line=1.34)])
    x = 9.15
    T(s, x, 1.86, 3.4, 0.36, [P("L 的产出", size=17, color=BLUE, bold=True)])
    T(s, x, 2.32, 3.4, 3.9, [
        P("code/formal/formal-000002.lean：Lemma 3.2（stmt:000165）的自包含形式化。", size=15, color=TEXT, line=1.36, after=10),
        P("L 只写 code/formal/ 的 Lean 文件，只做机器可核的引理。", size=15, color=TEXT, line=1.36, after=10),
        P("主定理是 V 签的文本证明（pre_theorem），不是 Lean 定理。", size=15, color=NAVY, bold=True, line=1.36),
    ])
    notes(s, """按第三轮批注：L 自己一页；V 不设页。本页从旧 P8“code/ E 与 L”的 Lean 部分拆出（业主：P30 作为正式 E 页，L 另开一页接上），并用最大化的浅色 Lean 截图（crop_light_L_head_tight，8.0in 宽）。V 的签信封不再单设页（签的信息仍在正文/证据链里）。""")
    return s


def p14_problem(prs):
    s = blank(prs, WHITE)
    frame(s, "特点三｜研究问题", "研究问题：k 至少取多大，才保证有全局三角定向？", 14, 25,
          "对固定的 n：k 至少取多大，才能使所有 n 顶点连通无桥 k-正则图都有一个全局三角定向？")
    img(s, "graph_7v4reg.png", 0.85, 1.84, w=6.1)
    T(s, 0.85, 5.98, 6.1, 0.8, [P("例：7 个顶点、每个顶点 4 条边；有向 3-圈 0→2→4→0（蓝）、0→2→5→0（绿）、1→3→6→1（紫）覆盖全部 7 个顶点——这是一个三角定向。", size=14, color=MUTED, line=1.3)])
    x = 7.35
    T(s, x, 1.86, 5.15, 0.36, [P("三角定向（定义）", size=19, color=BLUE, bold=True)])
    T(s, x, 2.30, 5.15, 1.45, [
        P("给图 G 的每条边指定一个方向，若每个顶点都落在某个有向 3-圈（三角形）里，就称这个定向为 G 的一个三角定向。", size=16.5, color=TEXT, line=1.36, after=6),
        P("p(G)：最小的 m，使 G 有一个定向、每个顶点都落在长度 ≤m 的有向圈上。p(G)=3 就是存在三角定向。", size=16.5, color=TEXT, line=1.36),
    ])
    T(s, x, 4.78, 5.15, 0.36, [P("主问题", size=19, color=BLUE, bold=True)])
    T(s, x, 5.20, 5.15, 1.8, [
        P("对固定的 n：k 至少取多大，才能使所有 n 顶点连通无桥 k-正则图都有全局三角定向（p(G)=3）？", size=16.5, color=TEXT, line=1.36, after=8),
        P("等价地：阈值 k 在哪里？g(n) 如何随 n 增长？", size=16.5, color=TEXT, line=1.36),
    ])
    notes(s, """按第三轮批注重写：
- “主问题”改为准确表述：对于固定的 n，k 至少取多大，才能使所有 n 顶点连通无桥 k-正则图都有全局三角定向（p(G)=3）？等价地问阈值与 g(n)。
- 直接叙述“三角定向”的定义：给每条边定向，使每个顶点都落在某个有向 3-圈（三角形）里；p(G)=3 即存在三角定向；另保留 p(G) 定义。
- 图重画为真正的三角定向：7 顶点 4-正则图（14 边），有向 3-圈 0→2→4→0（蓝）、0→2→5→0（绿）、1→3→6→1（紫）覆盖全部 7 个顶点。""")
    return s


def p15_C_idea(prs):
    s = blank(prs, WHITE)
    frame(s, "特点三｜证明思路", "成文思路：C 给 G 的证明链参考", 15, 27,
          "C 的 proof_chain 报告核对承重命题的证明链；G 照这条链组织成文——先引理、再定理、最后主定理。")
    img(s, "crop_light_C_chain.png", 0.85, 1.84, w=7.4)
    T(s, 0.85, 6.10, 7.4, 0.3, [P("manuscripts/C/c-analysis-000008.md：7 条承重命题的证明链（proof_chain；VS Code 浅色主题）。", size=14, color=MUTED)])
    x = 8.45
    T(s, x, 1.86, 4.05, 0.36, [P("写作思路：先局部，再全局", size=17.5, color=BLUE, bold=True)])
    T(s, x, 2.32, 4.05, 4.5, [
        P("先局部：每条边都落在三角形里，相邻两点有足够多的共同邻点——这是数三角形、做覆盖的基础。", size=14.5, color=TEXT, line=1.34, after=7),
        P("再全局：取两两相容的三角形族，用极大性做交换论证——若还有顶点没被覆盖，就能接进外面的三角形，矛盾；于是每个顶点都落在有向三角形里，p(G)=3。", size=14.5, color=TEXT, line=1.34, after=7),
        P("下界：k≤n/2 时构造有独立邻域的 k-正则图，不含三角形，故 p(G)≥4——阈值卡在 k>n/2。", size=14.5, color=TEXT, line=1.34, after=7),
        P("最后算 g(n)：偶数 n 得 n/2+1，奇数 n 得 2⌈(n+1)/4⌉，n=3 得 2。", size=14.5, color=TEXT, line=1.34, after=7),
        P("成文顺序：局部计数 → 覆盖引理 → 上界 → 下界构造 → 主定理；每步只引用前面已签命题。", size=14.5, color=NAVY, bold=True, line=1.34),
    ])
    notes(s, """按第三轮批注：在进主定理之前，先附上 C 给 G 的成文思路（证明链）参考，并对照截图讲解证明思路。
- 图：浅色 VS Code 的 manuscripts/C/c-analysis-000008.md（proof_chain 报告）：7 条承重命题的证明链表（000368/000064/000165/000171/000204/000399 走到根；000400 断在 000061 自环）。
- 讲法：C 核链 → 主定理 000368 的依赖链（定义 → 000165 邻域交集 → 000171 极大相容部分定向覆盖 → 000204 2k>n ⇒ p(G)=3 → 000064 下界/奇偶 → 000368）；G 按链成文（先引理、再定理 3.4、最后主定理）；旧 000368 → 改述 000402。
- 下一页（P16）才是 Theorem 3.5 与 15 步证明。""")
    return s


def p19_abstract(prs):
    s = blank(prs, WHITE)
    frame(s, "我们产出的论文 ①", "摘要与首页：p(G)=3 的阈值与 g(n) 的闭式", 19, 27)
    img(s, "paper_s_abstract_full.png", 0.85, 1.80, w=7.45)
    x = 8.60
    T(s, x, 1.86, 3.95, 0.36, [P("摘要（译）", size=17.5, color=BLUE, bold=True)])
    T(s, x, 2.36, 3.95, 4.2, [
        P("对有限简单图 G，p(G) 是使 G 有一个定向、每个顶点都落在长度 ≤ m 的有向圈上的最小 m；若不存在则 p(G)=∞。", size=15.5, color=TEXT, line=1.38, after=8),
        P("本文研究 n 顶点连通无桥 k-正则图类 G(n,k)：证明阈值 p(G)=3 恰为 k>n/2；并对 n≥3 给出 (i)(ii)(iii) 与 g(n) 的闭式：n 偶 n/2+1，n 奇 2⌈(n+1)/4⌉，g(3)=2。", size=15.5, color=TEXT, line=1.38),
    ])
    notes(s, """按第三轮批注：除了“翻译的那句摘要”，右侧其余展示文字全删；截图截完整并放大。
- 图：paper_s_abstract_full = main.pdf p.1 的标题、作者、完整摘要（到 “The exact value of f(n,k) for k≤n/2 remains open…” 为止），不再截断。
- 右侧只留“摘要（译）”：一段完整的中文摘要翻译。""")
    return s


def p20_body(prs):
    s = blank(prs, WHITE)
    frame(s, "我们产出的论文 ②", "正文页：定义与记号（main.pdf p.2）", 20, 27,
          "第 2 节 Definitions and notation：左边是原文，右边把四条定义简单翻成白话。")
    img(s, "paper_s_body2.png", 0.85, 1.82, w=6.4)
    T(s, 0.85, 6.90, 6.4, 0.3, [P("main.pdf p.2：Definitions 2.1–2.4。", size=14, color=MUTED)])
    x = 7.45
    T(s, x, 1.82, 4.95, 0.36, [P("四条定义的白话翻译", size=17, color=BLUE, bold=True)])
    T(s, x, 2.26, 4.95, 4.6, [
        P("2.1 定向图：给简单图每条边选一个方向（不能双向，也没有环）；得到的有向图记 D。", size=14.5, color=TEXT, line=1.34, after=5),
        P("2.2 三角 / 有向三角形：定向图中的三角形三条边组成有向 3-圈，即 x→y→z→x。顶点落在长度 ℓ 的有向圈上：圈是 v0→v1→…→vℓ−1→v0，顶点是其中某个 vi。", size=14.5, color=TEXT, line=1.34, after=5),
        P("2.3 k-正则、无桥、G(n,k)：每个顶点恰有 k 个邻居 = k-正则；每条边都落在某个圈里 = 无桥；G(n,k) 是 n 顶点连通无桥 k-正则简单图的全体。", size=14.5, color=TEXT, line=1.34, after=5),
        P("2.4 p、f、g：p(G) = 使 G 有定向、每个顶点落在长度 ≤m 的有向圈上的最小 m（无则 +∞）。f(n,k)=max p(G)（G(n,k)≠∅ 时）；g(n)=min{k≥1 : G(n,k)≠∅ 且 f(n,k)=3}。f 只在 G(n,k)≠∅ 时有定义；g(n) 对每个 n≥3 都有定义。", size=14.5, color=TEXT, line=1.34),
    ])
    notes(s, """按最新批注：第 20 页右侧也给出文字，对几条定义简单翻译（左图仍为 main.pdf p.2 原文，放大 6.4in；右栏为白话）：
2.1 定向图（每条边选一个方向、无环无双箭头）；2.2 有向三角形/顶点落在有向圈上；2.3 k-正则、无桥、G(n,k)；2.4 p(G)、f(n,k)、g(n) 与定义域约定（f 只在 G(n,k)≠∅ 时有定义，g 对每个 n≥3 有定义）。""")
    return s

def p21_proofs(prs):
    s = blank(prs, WHITE)
    frame(s, "我们产出的论文 ③", "几处证明：Lemma 3.2 与 Lemma 3.3", 21, 27,
          "论文里的两处引理证明：Lemma 3.2（邻域交集估计）与 Lemma 3.3（极大相容部分定向覆盖）。")
    img(s, "paper_s_lemma32.png", 0.85, 1.82, w=6.0)
    T(s, 0.85, 5.98, 6.0, 0.3, [P("main.pdf p.4：Lemma 3.2 的陈述与完整证明。", size=14, color=MUTED)])
    img(s, "paper_s_lemma33.png", 6.95, 1.82, w=6.0)
    T(s, 6.95, 4.62, 6.0, 0.3, [P("main.pdf p.4：Lemma 3.3 的陈述与证明开头。", size=14, color=MUTED)])
    notes(s, """按第三轮批注重做：左 Lemma 3.2（陈述 + 完整证明，p.4，crop 90,430..1180）；右 Lemma 3.3（陈述 + 证明开头，p.4，crop 90,1150..1650）；不再放与前面重复的 Theorem 3.5，底部说明文字删。
（注：Lemma 3.2 图从“Next we record…”一句开始，含完整 Lemma 3.2 标题、陈述与证明；Lemma 3.3 图不含 Lemma 3.2 正文。）""")
    return s


def p26_A2(prs):
    s = blank(prs, WHITE)
    frame(s, "附录 A2", "古法工作区 1（续）：审稿后又引入 3 个新致命问题", 26, 27,
          "S14 的审稿报告 review/final_recheck.md：本轮修完旧版问题，又引入 3 个新的致命问题。")
    img(s, "crop_light_A2_recheck.png", 0.85, 1.84, w=7.45)
    T(s, 0.85, 5.66, 7.45, 0.3, [P("S14/review/final_recheck.md：汇总表与 3 个新致命问题（VS Code 浅色主题，搜索高亮）。", size=14, color=MUTED)])
    x = 8.60
    T(s, x, 1.86, 3.95, 0.36, [P("审稿汇总", size=17.5, color=BLUE, bold=True)])
    T(s, x, 2.32, 3.95, 4.3, [
        P("致命 3 · 严重 5 · 中等 6 · 轻微 3", size=16, color=TEXT, line=1.36, after=8),
        P("总体意见：“本轮修改修复了旧版多个问题……但引入了 3 个新的致命问题。”", size=16, color=TEXT, line=1.36, after=8),
        P("3 个新致命问题：a* 引理 λ 值计算错误；非边界 m≥4 排除中 S 独立性伪证；qS2 排除中上邻竞争分析的手稿。", size=16, color=TEXT, line=1.36, after=8),
        P("报告时间 22:07；终稿 22:39 又被改过。", size=16, color=TEXT, line=1.36),
    ])
    notes(s, """按第三轮批注：本页文字大小/字体过于不统一 → 重写为统一字阶（标题 25、lede 18、右栏 heading 17.5、正文 16、图注 14）；截图换成浅色 VS Code 的 final_recheck.md（搜索“新的致命问题”高亮），宽 7.45in。""")
    return s


def p27_A3(prs):
    s = blank(prs, WHITE)
    frame(s, "附录 A3", "古法工作区 2：一个被内部审稿放过的假引理", 27, 27,
          "《投影度量论》的旧稿、旧自审与旧论文：同一文件里引理与用法对不上，内部 AI 审稿却给自己盖了章。")
    T(s, 0.88, 1.92, 5.6, 0.36, [P("旧稿与引理对不上", size=18.5, color=BLUE, bold=True)])
    T(s, 0.88, 2.42, 5.65, 3.4, [
        P("旧稿 analysis/style/snapshots/p4_identity_of_periodic_graphs.pre.tex 第 432 行写：“Both have periodic rank 2, by Lemma 3.5.”", size=16.5, color=TEXT, line=1.38, after=10),
        P("同一文件第 439 行的引理却写 rank m−1：m=3 得 2，m=6 得 5。引理与用法对不上。", size=16.5, color=TEXT, line=1.38, after=10),
        P("自审 REVIEW.md 面对 “Does the pair have the same periodic rank?” 回答 “Yes, 2 on both sides (Lemma 3.5).” ——用错误引理给自己盖章。", size=16.5, color=TEXT, line=1.38),
    ])
    T(s, 7.05, 1.92, 5.45, 0.36, [P("内部 AI 审稿 ≠ 独立闭环审稿", size=18.5, color=BLUE, bold=True)])
    T(s, 7.05, 2.42, 5.45, 4.0, [
        P("《投影度量论》有 11 份内部 AI 审稿、393 条意见（19 fatal），没有外部独立评审；11 份报告只有 8 份与留存稿哈希一致。", size=16.5, color=TEXT, line=1.38, after=10),
        P("P2 与书卷第五卷共有的紧性证明被审稿人判 “false by a factor √N”；论文改了，书卷仍保留旧证明。", size=16.5, color=TEXT, line=1.38, after=10),
        P("论文后来改了，7 份支撑文档仍保留旧说法。", size=16.5, color=TEXT, line=1.38, after=10),
        P("结论：审稿必须绑版本、能回填、能改到过。", size=16.5, color=NAVY, bold=True, line=1.38),
    ])
    notes(s, """按第三轮批注（原 A3 截图文字太小、深色代码截图）：改为纯文字描述这个案例，不再放深色小截图；两栏、统一字阶（17–18 标题 / 16.5 正文）。内容：旧稿 pre.tex 第 432 行写 rank=2 并引 Lemma 3.5，但同一文件第 439 行引理写 rank m−1（m=3→2，m=6→5）；REVIEW.md 回答 “Yes, 2 on both sides (Lemma 3.5)”；11 份内部 AI 审稿/393 意见/19 fatal、无外部独立评审、仅 8 份与留存稿哈希一致；P2 与书卷第五卷共有紧性证明判 false by factor √N，论文改了书卷未改；7 份支撑文档仍留旧说法。""")
    return s


def p28_A4(prs):
    s = blank(prs, WHITE)
    frame(s, "附录 A4", "古法工作区的典型问题与教训（节选）", 28, 27,
          "从《指引》的“实战教训速查表”里挑 4 条致命/高频问题——每条都对应一次被审稿发现的错误。")
    items = [
        ("01", "引理结论对 ≠ 证明正确（#13）", "“已验证的引理结论 ≠ 正确证明——必须逐行检查推导逻辑本身。”", "例：引理写 rank m−1，正文却引用成 rank 2（古法工作区 2，A3）。"),
        ("02", "大修后必须重跑完整审稿（#33）", "“大幅修改引入新错误的概率与初次写作相当。”", "例：S14 修完旧版问题，又引入 3 个新的致命问题（古法工作区 1，A2）。"),
        ("03", "不可信任 Agent 的“已修复”声称（#34）", "“审稿报告处理四步法：解析分级 → 分派修复 → 验证修复 → 对账收尾。”", "例：审稿报告必须逐条对账，不可信任“已修复”口头声称。"),
        ("04", "“此处从略 / 见补充文档”不可接受（#28）", "“要么给出完整证明，要么删去声称。”", "例：正式论文里的省写与“可逐一核算”是审稿重点。"),
    ]
    ys = [2.04, 3.19, 4.34, 5.49]
    for (num, head, quote, example), y in zip(items, ys):
        T(s, 0.88, y - 0.02, 0.55, 0.36, [P(num, size=19, color=BLUE, bold=True)])
        T(s, 1.48, y - 0.04, 11.0, 0.36, [P(head, size=18.5, color=NAVY, bold=True)])
        T(s, 1.48, y + 0.36, 11.0, 0.34, [P(quote, size=16.5, color=TEXT, line=1.34)])
        T(s, 1.48, y + 0.72, 11.0, 0.34, [P(example, size=15, color=MUTED, line=1.32)])
        if num != "04":
            hline(s, y + 1.10)
    T(s, 0.88, 6.66, 11.5, 0.34, [P("出处：《Claude 数学研究方法指引》§十一 实战教训速查表（35 条里的 #13 / #28 / #33 / #34）。", size=14, color=MUTED2)])
    notes(s, """按第三轮批注：古法页“展示的几个不致命”→ 换成《指引》实战教训速查表里真正的致命/高频问题：
#13 已验证的引理结论 ≠ 正确证明——必须逐行检查推导逻辑本身（例：投影度量论引理写 rank m−1、正文引成 rank 2）；
#33 大修后必须重跑完整审稿——大修引入新错误的概率与初写相当（例：S14 修完又引入 3 个新致命问题）；
#34 不可信任 Agent 的“已修复”声称——审稿报告四步法：解析分级→分派修复→验证修复→对账收尾；
#28 “此处从略/见补充文档”不可接受——要么完整证明，要么删去声称。
纯文字、统一字阶（标题 18.5、引用 16.5、例 15）；不再展示 12.3–12.5 的术语/改名等非致命条目。""")
    return s


def p01(prs):
    s = blank(prs, WHITE)
    T(s, 0.88, 0.78, 11.0, 0.36, [P("AGENTFLOW  ·  数学研究多智能体协作系统", size=16, color=BLUE, bold=True, spc=0.8)])
    T(s, 0.84, 1.52, 11.9, 0.86, [P("把 Vibe Mathing", size=44, color=NAVY, bold=True, line=1.08)])
    T(s, 0.84, 2.36, 11.9, 0.86, [P("做成可审计的科研流程", size=44, color=NAVY, bold=True, line=1.08)])
    rect(s, 0.88, 3.55, 2.8, 0.045, fill=BLUE)
    T(s, 0.86, 3.76, 11.9, 0.46, [P("从工作区、证据链，到一篇可回查的数学论文", size=24, color=BLUE, bold=True)])
    T(s, 0.86, 4.42, 11.8, 0.4, [P("系统功能与核心优势：真实工作区、证据链与论文；古法工作区对照见附录 A1–A7。", size=18, color=TEXT)])
    T(s, 0.86, 5.62, 7.6, 0.4, [P("汇报人：于家祺", size=20, color=NAVY, bold=True)])
    T(s, 0.86, 6.12, 9.6, 0.36, [P("项目仓库：https://github.com/yujake/Incubator", size=17, color=BLUE)])
    T(s, 0.86, 6.62, 11.5, 0.3, [P("2026.12", size=15, color=MUTED)])
    notes(s, """开场：这份 PPT 按四个核心优势组织：工作区干净、独立审稿、逻辑链自包含、全流程自动。正文用完整的论述说明每个优势是什么、怎么做、为什么重要，并用真实数学产出（主定理 15 步证明、F/B 证明稿、论文页）作为证据。
古法 AI4Math 的证据截图统一移到最后的附录 A1–A7，不再喧宾夺主。""")
    return s

def p02(prs):
    s = blank(prs, WHITE)
    frame(s, "一页看懂", "四个核心改进：从“反复下指令”到可审计的科研流程", 2, 28,
          "把 Vibe Mathing 变成有分工、有审查、有证据、能连续运行的科研系统。")
    items = [
        ("工作区干净", "文献、手稿、代码、产物按角色与编号归档；每个文件有身份、有台账，任何人接手都能定位与重放。"),
        ("独立审稿", "V 逐行验证并签发，H 只读逐轮审稿；产出者不能给自己盖章，错误先被拦下、再改写结论。"),
        ("逻辑链自包含", "论文每条定理经 MAPPING 指回台账、手稿、正文 sha 与 V 签；引用与附录从台账生成。"),
        ("全流程自动", "给研究方向与预算，M 按权限边调度角色与时钟自动推进；人从逐轮指挥变为定方向与验收。"),
    ]
    ys = [2.08, 3.08, 4.08, 5.08]
    for i, (head, body) in enumerate(items):
        y = ys[i]
        T(s, 0.88, y - 0.04, 0.62, 0.46, [P("0%d" % (i + 1), size=23, color=BLUE, bold=True)])
        T(s, 1.58, y - 0.05, 2.35, 0.4, [P(head, size=20.5, color=NAVY, bold=True)])
        T(s, 4.05, y - 0.02, 8.45, 0.86, [P(body, size=18, color=TEXT, line=1.36)])
        if i < 3:
            hline(s, y + 0.84)
    notes(s, """一页看懂四个核心改进，全部用完整句子表述，不再用痛点对照表。
本次的数学产出：10 页论文、Theorem 3.5（thm:main ← stmt:000402）15 步证明、F 改述稿 f-proof-000018（V 3/3，da9f…）与 B 载体稿 b-proof-000109（V 3/3，a7bddb8f…）。
古法 AI4Math 证据截图统一放附录 A1–A7。""")
    return s

def p03(prs):
    s = blank(prs, WHITE)
    frame(s, "问题诊断", "为什么通用 agent 做数学研究，容易越做越乱", 3, 28,
          "古法并不缺模型能力；缺的是把研究过程组织起来的制度。")
    blocks = [
        ("产出与自审同源", "同一个通用 agent 写证明、改论文，再自己写一份“审稿意见”。所谓“修好了”，常常只是改了措辞；旧稿修 10 处又引入 3 个新的致命问题。"),
        ("文件与版本失控", "分析文档、脚本与多套稿子混放；没有统一台账与 sha 绑定，改到哪一版说不清；审稿意见与正文也对不上号。"),
        ("用户成了最后校验器", "用户要不断发现问题、点名纠正；方向偏了也靠用户拉回。研究越久，盯盘越久——这正是我们想用系统解决的问题。"),
    ]
    ys = [2.02, 3.28, 4.54]
    for i, (head, body) in enumerate(blocks):
        y = ys[i]
        T(s, 0.88, y, 0.6, 0.42, [P("0%d" % (i + 1), size=22, color=BLUE, bold=True)])
        T(s, 1.55, y - 0.03, 4.0, 0.4, [P(head, size=20.5, color=NAVY, bold=True)])
        T(s, 5.65, y - 0.02, 6.85, 0.96, [P(body, size=17.5, color=TEXT, line=1.38)])
    hline(s, 5.88)
    T(s, 0.85, 5.98, 11.65, 0.72,
      [P("后果：论文可以写得很长，但读者不知道哪一句被谁、哪一版审过；“完全理论证明”甚至可能建立在未定义对象上。", size=17.5, color=NAVY, bold=True, line=1.32)])
    T(s, 0.85, 6.82, 11.65, 0.28, [P("旧法现场截图与逐字引文统一见附录 A1–A7。", size=14, color=MUTED)])
    notes(s, """背景只讲一页，不放旧法截图（截图全部移到附录）：
1) 产出与自审同源：S14 旧法里部分修复只是改措辞；修 10 处又引入 3 个新致命问题（附录 A2）。
2) 文件与版本失控：analysis 26 文件/0 子目录；终稿 22:39 晚于最后审稿 22:07（附录 A1–A2）。
3) 用户成为最后校验器：方法指引自述“直到用户明确指出才全文替换”（附录 A4）。
结果：读者无法判断哪一版被谁审过；所谓“完全理论证明”可能建立在未定义对象上（附录 A3 的假 rank 例子）。""")
    return s

def p04_roles(prs):
    s = blank(prs, WHITE)
    frame(s, "我们做的事（1/2）", "把科研拆成有边界、有落点的角色", 4, 28,
          "角色之间只按权限边派活：M 主控 → A / D / G；D → B / E / F；F → V；G → H。")
    # simple tree (lines only)
    def node(cx, y, head, sub, color=BLUE):
        T(s, cx - 1.38, y, 2.76, 0.36, [P(head, size=19.5, color=color, bold=True, align="center")])
        T(s, cx - 1.38, y + 0.36, 2.76, 0.3, [P(sub, size=14, color=MUTED, align="center")])
    def vline(cx, y1, y2):
        line(s, cx, y1, cx, y2, color=RULE, width=0.9)
    node(5.55, 1.78, "M｜主控", "派活 · 看树 · 收口", NAVY)
    vline(5.55, 2.44, 2.56)
    line(s, 1.55, 2.56, 9.75, 2.56, color=RULE, width=0.9)
    for cx in (1.55, 5.55, 9.75):
        vline(cx, 2.56, 2.70)
    node(1.55, 2.70, "A｜文献检索", "找文献、抽文本、登记题录")
    node(5.55, 2.70, "D｜研究", "读文献、找缺口、写研究稿")
    node(9.75, 2.70, "G｜成文", "把有签结论写成论文")
    vline(5.55, 3.40, 3.50)
    line(s, 3.55, 3.50, 7.55, 3.50, color=RULE, width=0.9)
    for cx in (3.55, 5.55, 7.55):
        vline(cx, 3.50, 3.64)
    node(3.55, 3.66, "B｜登记", "收有签稿、登记台账")
    node(5.55, 3.66, "E｜实验", "跑数值实验、写报告")
    node(7.55, 3.66, "F｜证明", "写证明稿、回应 V")
    vline(7.55, 4.36, 4.54)
    vline(9.75, 4.36, 4.54)
    node(7.55, 4.56, "V｜验证", "逐行审证明、3/3 发签")
    node(9.75, 4.56, "H｜审稿", "只读逐轮审论文")
    hline(s, 5.28)
    T(s, 0.85, 5.34, 11.65, 0.34, [P("各类文件的固定落点", size=18, color=NAVY, bold=True)])
    cols = ["落点", "谁写", "放什么"]
    xs = [0.92, 3.05, 4.20]; ws = [1.95, 1.0, 8.0]
    for c, x, w in zip(cols, xs, ws):
        T(s, x, 5.70, w, 0.26, [P(c, size=14, color=MUTED, bold=True)])
    hline(s, 5.97, 0.9, 12.45, color=RULE, width=0.7)
    rows = [
        ("out/package/", "G", "论文、PDF、MAPPING、编译回执"),
        ("out/vsigns/", "V", "签信封（绑正文 sha）"),
        ("out/report/", "H", "审稿台账、findings、各时刻 STATUS"),
        ("data/", "各角色", "statements、tasks、relations、literature…（manuscripts/ 稿件）"),
        ("sessions/", "M", "逐事件会话日志；out/tasks/ 任务回执"),
    ]
    for i, (a, b, c) in enumerate(rows):
        y = 6.02 + i * 0.20
        T(s, 0.92, y, 1.98, 0.24, [P(a, size=14, color=BLUE, bold=True)])
        T(s, 3.05, y, 1.0, 0.24, [P(b, size=14, color=NAVY, bold=True)])
        T(s, 4.20, y, 8.1, 0.24, [P(c, size=14, color=TEXT)])
    notes(s, """按第二轮批注重写上半部分：删掉五步圆点图与“实际派活只走权限边”等文字，改成一棵简单树（业主给的树）：
M → A, D, G；D → B, E, F；F → V；G → H。
下半“各类文件的固定落点”表保留（落点 / 谁写 / 放什么）。""")
    return s

def p05_manuscripts(prs):
    s = blank(prs, WHITE)
    frame(s, "特点一｜工作区 ①", "各角色手稿 manuscripts/ —— 各角色写，B 收录", 5, 27,
          "按角色分目录、按稿号命名；稿号由系统发号，跨角色不重号。")
    img(s, "content_manuscripts_roles.png", 0.85, 1.86, w=3.15)
    T(s, 0.85, 5.08, 3.15, 0.65, [P("manuscripts/：B、C、D、E、F、G 六个角色目录。", size=14, color=MUTED, line=1.3)])
    T(s, 0.85, 5.82, 3.15, 0.8, [P("各角色只写自己的目录；B 负责把有签的证明稿收录进 statements。", size=14.5, color=TEXT, line=1.35)])
    x = 4.35
    T(s, x, 1.90, 8.15, 0.36, [P("稿号制度：角色前缀 + 稿类 + 6 位序号", size=19, color=BLUE, bold=True)])
    T(s, x, 2.42, 8.15, 4.3, [
        P("一个角色一个目录：manuscripts/B、C、D、E、F、G；各角色只写自己的目录。", size=17, color=TEXT, line=1.38, after=10),
        P("文件名 = 角色前缀-稿类-6 位序号.md；序号由系统发号，跨角色不重号。", size=17, color=TEXT, line=1.38, after=10),
        P("例：f-proof-000018 是 F 的第 18 号证明稿；b-proof-000109 是 B 的第 109 号证明稿；c-analysis-000000 是 C 的分析报告；e-num-000002 是 E 的实验报告。", size=17, color=TEXT, line=1.38, after=10),
        P("每份稿带产出者、正文 sha 与 V 签记录；B 收录有签的证明稿。", size=17, color=TEXT, line=1.38, after=10),
        P("F 的 19 份证明稿在 manuscripts/F/；在后面的“F 的证明稿”页打开带签的 000018，只看“命题 + 证明”。", size=17, color=NAVY, bold=True, line=1.38),
    ])
    notes(s, """按第二轮批注：这一页只讲“所有角色手稿按角色分文件夹 + 稿号制度”，不再放 F 的截图（f-proof-000018 蓝色选中已去掉）。
左：manuscripts/ 六个角色目录（B/C/D/E/F/G）内容区域。
右：稿号制度：目录按角色；文件名 = 角色前缀-稿类-6位序号.md；系统发号跨角色不重号；每份稿带产出者/正文sha/V签；B 收录有签稿；F 的 19 份在 manuscripts/F/，下一页（P11）展示其带签稿的命题+证明。""")
    return s

def p06_library(prs):
    s = blank(prs, WHITE)
    frame(s, "特点一｜工作区 ②", "文献库 library/ —— A（文献检索）负责", 6, 27,
          "每条文献一个编号目录；原文与抽取文本放固定位置，方便后来的人直接读、直接引。")
    img(s, "content_library.png", 0.85, 1.86, w=2.85)
    T(s, 0.85, 5.48, 2.85, 0.62, [P("library/：000000–000020，共 21 个编号目录（图示前 15 个）。", size=14, color=MUTED, line=1.3)])
    img(s, "content_lib000000.png", 4.05, 1.86, w=4.85)
    T(s, 4.05, 2.78, 4.85, 0.5, [P("library/000000/：原版 PDF + 抽取 TXT 两份文件。", size=14, color=MUTED)])
    T(s, 4.05, 3.42, 4.85, 2.7, [
        P("每个文献目录结构相同：一份原版 PDF，一份按页抽取的 TXT。", size=16.5, color=TEXT, line=1.36, after=8),
        P("A 的检索结果先入台账，再由下载动作落盘；data/literature.json 记标题、摘要、DOI、下载 sha 与 processed 状态。", size=16.5, color=TEXT, line=1.36, after=8),
        P("21 条文献全部落库并 processed；题录与原文能一一对上。", size=16.5, color=NAVY, bold=True, line=1.36),
    ])
    T(s, 9.10, 1.90, 3.4, 2.0, [
        P("谁负责", size=17, color=BLUE, bold=True),
        P("A（文献检索）：找文献、下载原文、抽取文本、登记题录。", size=15.5, color=TEXT, line=1.36),
    ])
    T(s, 9.10, 4.00, 3.4, 2.4, [
        P("里面有什么", size=17, color=BLUE, bold=True),
        P("library/<文献号>/ 下：原版 PDF + 抽取 TXT。", size=15.5, color=TEXT, line=1.36, after=6),
        P("台账：标题、摘要、DOI、下载 sha、processed。", size=15.5, color=TEXT, line=1.36),
    ])
    notes(s, """按批阅意见：删掉“第6页总说”，直接分页展示“什么东西 + 谁管的”；左图只保留文件列表内容（裁掉资源管理器标题栏/路径栏/工具栏），右边简单说明。
本页：文献库 library/（A 文献检索负责）。每条文献一个编号目录 000000–000020（21 个）；library/000000 内是原版 PDF + 抽取 TXT；data/literature.json 记标题、摘要、DOI、下载 sha 与 processed；21/21 PDF sha 与台账一致、21 条全部 processed。""")
    return s

def p07_A_lit(prs):
    s = blank(prs, WHITE)
    frame(s, "工作区｜文献检索 · A", "A｜文献检索：一个文献号，一个完整目录", 7, 27,
          "每个文献目录 = 原版 PDF + 抽取 TXT；台账记标题、摘要、DOI、下载 sha 与 processed。")
    img(s, "content_lib000000.png", 0.85, 1.82, w=4.9)
    T(s, 0.85, 2.78, 4.9, 0.45, [P("library/000000/：原版 PDF + 抽取 TXT 两份文件。", size=14, color=MUTED, line=1.25)])
    img(s, "crop_light_litjson.png", 0.85, 3.34, w=4.9)
    T(s, 0.85, 5.52, 4.9, 0.3, [P("data/literature.json：lit_id 000000 的记录（行 4–39）。", size=14, color=MUTED)])
    img(s, "crop_light_lit_txt.png", 6.10, 1.82, w=6.2)
    T(s, 6.10, 3.72, 6.2, 0.3, [P("library/000000/*.txt：论文标题、作者、摘要与正文（可检索文本）。", size=14, color=MUTED)])
    T(s, 6.10, 4.28, 6.2, 2.6, [
        P("每个文献目录结构相同：一份原版 PDF、一份按页抽取的 TXT。A 的检索结果先入台账，再由下载动作落盘。", size=16, color=TEXT, line=1.36, after=8),
        P("library/ 共 21 个编号目录（000000–000020）；21/21 PDF 的 sha 与字节数对台账；21 条全部 processed。", size=16, color=TEXT, line=1.36, after=8),
        P("看一条文献，能看到原文，也能直接读到标题、作者、摘要与 DOI。", size=16, color=NAVY, bold=True, line=1.36),
    ])
    notes(s, """附录 B1：角色 A（文献检索）的产出。
- library/000000/ 内两份文件：原版 PDF（362,975 B）与抽取文本 TXT（53,474 B）；每个文献号目录同构。
- 图左：crop_lib000000（Explorer 路径+两项）；左下：data/literature.json 的 lit_id 000000 记录（title、summary、path、processed、dedup_key、doi、download.sha256 等）。
- 图右：library/000000/cyclic-triangle-factors-in-regular-tournaments.txt 的内容：标题、作者、单位、摘要；证明“每个文件夹里是什么”。
- 台账：library/ 21 个目录 ↔ literature.json 21 行；21/21 PDF sha 与字节对账；21 条全部 processed（20 条有 DOI）。""")
    return s

def p08_fproof(prs):
    s = blank(prs, WHITE)
    frame(s, "特点一｜工作区 ④", "F 的证明稿：在 manuscripts/F/ 里打开带签稿", 8, 27,
          "在 manuscripts/F/ 打开带签的 f-proof-000018.md：一张图看完整的“命题”与“证明”上半。")
    img(s, "content_F_clean.png", 0.85, 1.82, w=2.35)
    T(s, 0.85, 4.22, 2.55, 0.55, [P("manuscripts/F/：19 份证明稿；带签稿 f-proof-000018。", size=14, color=MUTED, line=1.3)])
    T(s, 0.85, 4.92, 2.55, 0.9, [P("f-proof-000018：V 3/3、正文 sha da9f…；命题 (ii) 补上“若 𝒢(n,k)≠∅”。", size=14, color=TEXT, line=1.34)])
    img(s, "crop_light_F_combo.png", 3.55, 1.82, w=9.3)
    T(s, 3.55, 5.32, 9.3, 0.3, [P("f-proof-000018.md：完整的“命题”（(i)(ii)(iii)）与“证明”开头（第 1 步起；证明向下展开，共 15 步）。", size=14, color=MUTED)])
    T(s, 3.55, 5.86, 9.3, 0.6, [P("一张截图同时保留命题与证明上半；不再展示稿头参数，也不在右侧堆展示数据。", size=14, color=MUTED2)])
    notes(s, """按第二轮批注重做：
- 左：manuscripts/F/ 文件列表（content_F_clean，19 份，无蓝色选中）；说明这是带签稿所在的目录。
- 右：一张图 = f-proof-000018.md 的“命题”完整 + “证明”开头（crop_light_F_combo，浅色 VS Code；裁掉稿头参数）。证明不必截全。
- 右侧原来的“这是系统产出的证明稿 / 正文 sha / 另一份 B 稿 / 完整证明见 P15”等展示数据删掉；只在图下留一句截图说明。
- 证明完整内容与依赖表在附录/论文里；本页只做一件事：展示带签稿的命题+证明。""")
    return s

def p09_E(prs):
    s = blank(prs, WHITE)
    frame(s, "工作区｜实验 · E", "E｜数值实验：程序与报告成对，结果可复现", 9, 27,
          "每条实验：一个编号程序 + 一份报告；报告写清命题、方法、参数、结果与环境。")
    img(s, "crop_light_E_script.png", 0.85, 1.82, w=6.15)
    T(s, 0.85, 5.72, 6.15, 0.55, [P("code/exp/exp-000002.py：构造定义与检查项 C1–C5（节选，完整 294 行）。", size=14, color=MUTED, line=1.3)])
    img(s, "crop_light_E_report.png", 7.30, 1.82, w=5.15)
    T(s, 7.30, 4.78, 5.15, 0.3, [P("manuscripts/E/e-num-000002.md：结果 supports（cross_check）。", size=14, color=MUTED)])
    T(s, 7.30, 5.30, 5.15, 1.55, [
        P("示例 exp:000002：按定义确定性建图，在全部可行 (n,k)（n∈[4,60]）上逐项检查 C1 简单、C2 k-正则、C3 连通、C4 无桥、C5 邻域见证。", size=15, color=TEXT, line=1.32, after=6),
        P("结果 supports；退出码 0，耗时 12.469 秒。程序只做暴力核查，不引用图论库、不把待检命题当前提。", size=15, color=TEXT, line=1.32),
    ])
    notes(s, """附录 B2：角色 E（数值/穷举实验）的产出。
- 左：code/exp/exp-000002.py（294 行）前 38 行：情形 A/B 的构造定义与检查项 C1–C5；只做暴力核查，不引用图论库。
- 右：manuscripts/E/e-num-000002.md 预览：实验号 exp:000002；命题；结论 supports（档位 cross_check）；方法 numeric；参数与覆盖范围；结果 supports、退出码 0、耗时 12.469 秒。
- E 共 119 份手稿、109 个实验脚本、119 份 exp-logs；120 条 experiments → 110 条不同 code_path，0 孤儿。""")
    return s

def p11_G_paper(prs):
    s = blank(prs, WHITE)
    frame(s, "工作区｜论文 · G", "论文包 out/package/ —— G（成文）负责", 11, 27,
          "文件资源管理器里的 main.tex、main.pdf、MAPPING.json；以及论文 PDF 首页上半。")
    img(s, "content_package_clean.png", 0.85, 1.86, w=6.5)
    T(s, 0.85, 3.00, 6.5, 0.3, [P("out/package/：main.pdf、main.tex、MAPPING.json 等（文件列表）。", size=14, color=MUTED)])
    img(s, "paper_s_abstract.png", 0.85, 3.42, w=6.5)
    T(s, 0.85, 6.72, 6.5, 0.3, [P("main.pdf 首页上半：标题、作者、摘要（main.pdf p.1）。", size=14, color=MUTED)])
    x = 7.70
    T(s, x, 1.90, 4.7, 0.36, [P("G（成文）负责什么", size=18, color=BLUE, bold=True)])
    T(s, x, 2.42, 4.7, 4.2, [
        P("G 写论文包：main.tex、main.pdf（10 页、517 行）、MAPPING.json 与编译回执。", size=15.5, color=TEXT, line=1.36, after=10),
        P("同一目录还放 MAPPING.json（10 行）、COMPILE-RECEIPT.json；附录 A/B 从台账自动渲染。", size=15.5, color=TEXT, line=1.36, after=10),
        P("H（审稿）只读逐轮审；V 只签证明稿；正文、附录与引用都能回到台账。", size=15.5, color=TEXT, line=1.36, after=10),
        P("左下图：产出论文 main.pdf 的首页上半（标题、作者、摘要）。", size=15.5, color=NAVY, bold=True, line=1.36),
    ])
    notes(s, """按批注重做：G 应当展示①文件资源管理器中包含 main.tex、main.pdf、MAPPING.json 的部分（content_package_clean，选中蓝底已去掉）；②产出论文 PDF 首页上半部分（paper_s_abstract：main.pdf p.1 标题、作者、摘要）。
原文“谁写谁审 / 论文正文与附录……”等长说明缩短；不再展示被批为没用的统计。""")
    return s

def p12_evidence(prs):
    s = blank(prs, WHITE)
    frame(s, "工作区｜证据等级", "证据怎么分级、谁来验、谁来审", 12, 28,
          "三道检查：证据分级、V 验证、H 审稿。")
    T(s, 0.88, 1.94, 6.3, 0.36, [P("证据分级（从最弱到最强）", size=19, color=NAVY, bold=True)])
    cols = ["等级", "含义", "能怎么用"]
    xs = [0.90, 2.42, 5.02]
    ws = [1.45, 2.52, 2.0]
    for c, x, w in zip(cols, xs, ws):
        T(s, x, 2.44, w, 0.28, [P(c, size=14.5, color=MUTED, bold=True)])
    hline(s, 2.74, 0.88, 7.05, color=RULE, width=0.8)
    rows = [
        ("not_applicable", "定义、背景，未给证据判断", "不能当定理用"),
        ("heuristic", "启发式探索", "只作线索，不算证明"),
        ("cross_check", "数值交叉验证，可复算", "只作旁证，不算证明"),
        ("pre_theorem", "V 逐行审过的文本证明", "可写成论文定理"),
        ("theorem", "另有 Lean 机核或穷举证书", "可称机器可核定理"),
    ]
    for i, (a, b, c) in enumerate(rows):
        y = 2.84 + i * 0.60
        T(s, 0.90, y, 1.48, 0.5, [P(a, size=14, color=BLUE, bold=True, line=1.2)])
        T(s, 2.42, y, 2.55, 0.52, [P(b, size=14.5, color=TEXT, line=1.25)])
        T(s, 5.02, y, 2.0, 0.52, [P(c, size=14.5, color=TEXT, line=1.25)])
    T(s, 0.88, 5.98, 6.3, 0.56, [P("签与机核都记在台账；引用别的命题要写 stmt 号，才进得了证明链。", size=14.5, color=MUTED, line=1.3)])
    x = 7.42
    T(s, x, 1.94, 5.1, 0.36, [P("V 验证｜F/B 的证明、E 的实验", size=18.5, color=BLUE, bold=True)])
    T(s, x, 2.42, 5.1, 1.42, [P("V 只对正文 sha 发签：逐行核对推导、定义与条件是否齐全、引用的命题是否成立；3/3 连续成立才签。发现错误就退回产出方修改，改完重新验证。", size=16, color=TEXT, line=1.38)])
    T(s, x, 4.04, 5.1, 0.36, [P("H 审稿｜G 的论文", size=18.5, color=BLUE, bold=True)])
    T(s, x, 4.52, 5.1, 1.72, [P("H 审四方面：结论与证明是否对齐；引用与正文、台账是否一致；体例与表述是否自洽；有没有把猜想写成定理。每轮意见绑当前正文 sha——G 改完再送审。", size=16, color=TEXT, line=1.38)])
    hline(s, 6.38)
    T(s, 0.85, 6.50, 11.65, 0.36, [P("作者不能给自己发签；V/H 的判词与任务记录分开保存，可以回查。", size=17.5, color=NAVY, bold=True)])
    notes(s, """这一页按批阅意见重写：① 证据等级用表格（等级/含义/能怎么用），涵盖 statements 的 not_applicable/pre_theorem/theorem 与实验结论的 cross_check/heuristic；② V 验谁：F/B 的证明稿、E 的数值实验；验哪些：推导步骤、定义与条件、引用是否成立；3/3 发签，错就退回改；③ H 审谁：G 的论文；审四方面：结论与证明对齐、引用与正文/台账一致、体例自洽、猜想不写成定理；④ 删掉八格收工门（不作为亮点）与“追加式事件流/16 张台账”这行技术性底部说明。""")
    return s

def p13_inherit(prs):
    s = blank(prs, WHITE)
    frame(s, "工作区｜继承", "继承：只带走台账引用闭包里的“好证据”", 13, 27,
          "继承指令：agentflow init 新工作区 --inherit-from 源工作区。")
    T(s, 0.85, 1.80, 2.55, 0.28, [P("源工作区 my-research-6", size=14, color=MUTED, bold=True)])
    T(s, 3.65, 1.80, 2.55, 0.28, [P("新工作区 my-research-7（继承后）", size=14, color=MUTED, bold=True)])
    img(s, "content_source_root.png", 0.85, 2.12, w=2.4)
    img(s, "content_target_root.png", 3.65, 2.12, w=2.4)
    T(s, 3.24, 3.05, 0.4, 0.4, [P("→", size=22, color=BLUE, bold=True)])
    T(s, 0.85, 4.62, 5.2, 0.5, [P("两个工作区的文件资源管理器视图（只截文件列表内容）", size=14, color=MUTED)])
    T(s, 0.85, 5.16, 5.35, 0.65, [P("agentflow init my-research-7 --inherit-from my-research-6", size=15, color=BLUE, bold=True, line=1.3)])
    T(s, 0.85, 5.86, 5.2, 0.9, [P("继承前可先 --dry-run 预览闭包、映射与读数；不写一个字节。", size=14.5, color=MUTED, line=1.34)])
    x = 6.80
    T(s, x, 1.82, 5.6, 0.32, [P("继承什么：台账引用闭包", size=17, color=BLUE, bold=True)])
    T(s, x, 2.22, 5.6, 1.25, [P("5 张表（statements、literature、relations、experiments、dependencies）里被引用的行，以及它们指向的文献、手稿、程序与实验日志。未引用的手稿与其他文件不继承。", size=14.5, color=TEXT, line=1.34)])
    T(s, x, 3.52, 5.6, 0.32, [P("只继承好的", size=17, color=BLUE, bold=True)])
    T(s, x, 3.92, 5.6, 0.95, [P("statements 只继承有真 V 签的；refuted、猜想、假签占位不继承。V 签绑定的正文保持原字节，继承没有签发权。", size=14.5, color=TEXT, line=1.34)])
    T(s, x, 4.96, 5.6, 0.32, [P("怎么落、带走了什么", size=17, color=BLUE, bold=True)])
    T(s, x, 5.36, 5.6, 1.55, [P("手稿按族重新领号、台账同步；源缺表/缺文件逐条点名。本次 my-research-6 → my-research-7：402 statements、21 literature、378 relations、120 experiments、87 dependencies；旧 tasks、documents、审稿记录、时钟运行态从零开始。", size=14.5, color=TEXT, line=1.34)])
    notes(s, """按第二轮批注重做继承页：
- 写明究竟继承什么：台账引用闭包——5 张表（statements/literature/relations/experiments/dependencies）被引用的行及指向的文献、手稿、程序、实验日志；未引稿与其他文件不继承（inherit.py / cli.py --inherit-from help）。
- 只继承好的：statements 只继承有真 V 签的（refuted/猜想/假签占位不继承）；V 签绑定正文保持原字节；手稿按族重领号、台账同步；源缺表/缺文件逐条点名。
- 继承指令：agentflow init my-research-7 --inherit-from my-research-6（--dry-run 只算闭包不写盘）。
- 截图：源工作区 my-research-6 的文件资源管理器视图 + 新工作区 my-research-7（继承后）的视图，两个并排；都是文件列表内容区，无 chrome。
- 读数：402 statements、21 literature、378 relations、120 experiments、87 dependencies；旧 tasks/documents/审稿/时钟从零。""")
    return s

def p16_theorem(prs):
    s = blank(prs, WHITE)
    frame(s, "特点三｜主定理", "论文里的数学：Theorem 3.5 主定理", 16, 27,
          "第 6 页：Theorem 3.5 的陈述；右侧把定理本身翻成白话（不写证明步骤）。")
    img(s, "crop_p6_theorem.png", 0.85, 1.82, w=6.35)
    T(s, 0.85, 6.78, 6.35, 0.3, [P("main.pdf p.6：Theorem 3.5 的陈述与证明开头（原文）。", size=14, color=MUTED)])
    x = 7.55
    T(s, x, 1.82, 4.95, 0.38, [P("Theorem 3.5 说的是什么", size=17, color=BLUE, bold=True)])
    T(s, x, 2.26, 4.95, 4.7, [
        P("设 n≥3，k 为整数；G(n,k) 是 n 个顶点、连通、无桥、k-正则的简单图类。对简单图 G，p(G) 是使 G 有一个定向、每个顶点都落在长度 ≤m 的有向圈上的最小 m（不存在记 ∞）。", size=15, color=TEXT, line=1.34, after=5),
        P("记 f(n,k)=max{p(G): G∈G(n,k)}（G(n,k)≠∅ 时），g(n)=min{k≥1 : G(n,k)≠∅ 且 f(n,k)=3}。", size=15, color=TEXT, line=1.34, after=5),
        P("(i) 2≤k≤n−1 且 nk 为偶数 ⇒ G(n,k)≠∅。", size=15, color=TEXT, line=1.34, after=3),
        P("(ii) 2≤k≤n−1 且 G(n,k)≠∅ 时，f(n,k)=3 ⇔ k>n/2。", size=15, color=TEXT, line=1.34, after=3),
        P("(iii) g(n) 有定义，且 g(n)=min{k>n/2 : G(n,k)≠∅}：n 偶（n≥4）→ n/2+1；n 奇（n≥5）→ 2⌈(n+1)/4⌉；n=3 → 2。", size=15, color=TEXT, line=1.34, after=5),
        P("一句话：阈值 p(G)=3 恰为 k>n/2；g(n) 取上面的闭式。", size=15.5, color=NAVY, bold=True, line=1.34),
    ])
    notes(s, """按最新批注：P16 右侧只简单翻译 Theorem 3.5 本身的意思，不描述证明步骤（删“证明 15 步分三段…”等）；标题改为“Theorem 3.5 主定理”，kicker“特点三｜主定理”。
右栏：设定（n≥3、k、G(n,k)、p(G) 定义）→ f(n,k)、g(n) 定义 → (i)(ii)(iii) 三条断言与 g(n) 闭式 → 一句话总结“阈值 p(G)=3 ⇔ k>n/2；g(n) 取闭式”。
左图仍为 main.pdf p.6 的 Theorem 3.5 陈述与证明开头（原文截图，caption 说明）。""")
    return s

def p17_chain1(prs):
    s = blank(prs, WHITE)
    frame(s, "特点三｜回查 ①", "从论文正文的 stmt 号，到文末的对照表", 17, 27,
          "论文内容逐条有对应：正文里的每个定理、引理、定义，都在文末对照表中有一行。")
    img(s, "paper_theorem_stmt.png", 0.85, 1.82, w=5.9)
    T(s, 0.85, 5.04, 5.9, 0.62, [P("① main.pdf p.6：Theorem 3.5 的陈述与证明开头；陈述末尾标着 (stmt:000402)。", size=14, color=MUTED, line=1.3)])
    img(s, "paper_appendix_table.png", 6.95, 1.82, w=5.35)
    T(s, 6.95, 4.42, 5.35, 0.62, [P("② main.pdf p.9 文末对照表：Theorem 3.5 → stmt:000402#p2 → manuscripts/B/b-proof-000109.md。", size=14, color=MUTED, line=1.3)])
    T(s, 6.95, 5.35, 5.35, 1.0, [P("对照表由 statements 台账自动生成（agentflow.papermapping），不手抄。", size=15, color=TEXT, line=1.34)])
    notes(s, """按批注：给一串截图，不用文字描述。第一页：① main.pdf 正文 p.6 的 Theorem 3.5，末尾括号 (stmt:000402)；② main.pdf 文末（p.9）的对照表（Appendix B Proof manuscripts），Theorem 3.5 → stmt:000402#p2 → manuscripts/B/b-proof-000109.md。
下一张（P15）打开对照表指的 B 稿，展示该稿的命题与证明开头。""")
    return s

def p18_chain2(prs):
    s = blank(prs, WHITE)
    frame(s, "特点三｜回查 ②", "对照表指到 B 稿：打开看它的命题与证明", 18, 27,
          "main.pdf p.9 的对照表写 manuscripts/B/b-proof-000109.md；打开这一份，看命题与证明。")
    img(s, "crop_light_B_combo.png", 0.85, 1.82, w=10.4)
    T(s, 0.85, 5.76, 10.4, 0.32, [P("manuscripts/B/b-proof-000109.md：命题（完整）与证明的开头（VS Code 浅色主题）。", size=14, color=MUTED)])
    T(s, 0.85, 6.24, 10.4, 0.6, [P("B 稿 V 3/3、正文 sha a7bddb8f…；MAPPING 的 thm:main 行指它（proof_no=2）；另一份 F 稿 f-proof-000018 也 V 3/3。", size=15, color=NAVY, bold=True, line=1.34)])
    notes(s, """按批注：第三张截图——对照表指到的 B 稿。打开 manuscripts/B/b-proof-000109.md（浅色 VS Code），一张图展示完整的命题 + 证明开头（crop_light_B_combo）。与 P12 的 F 稿形成两份证明路径；不用文字堆叠。""")
    return s

def p22_appendix(prs):
    s = blank(prs, WHITE)
    frame(s, "我们产出的论文 ④", "附录页：Proof manuscripts 与 Output Mapping", 22, 27,
          "main.pdf p.9–p.10：附录 B 的对照表与 Output Mapping 表，均由台账自动渲染。")
    img(s, "paper_s_appendix_short.png", 0.85, 1.82, w=5.55)
    T(s, 0.85, 5.52, 5.55, 0.55, [P("main.pdf p.9：附录 B Proof manuscripts（Theorem 3.5 → stmt:000402#p2 → B 稿）与 Output Mapping 说明。", size=14, color=MUTED, line=1.3)])
    x = 6.85
    img(s, "paper_s_mapping_table.png", x, 1.82, w=5.4)
    T(s, x, 3.44, 5.4, 0.55, [P("main.pdf p.10：Output Mapping 表（10 行；label / ledger row / V sign-off / proof / file）。", size=14, color=MUTED, line=1.3)])
    T(s, x, 4.28, 5.4, 2.1, [
        P("附录 B 由 statements 台账自动生成；Output Mapping 由 MAPPING.json 渲染。", size=16, color=TEXT, line=1.36, after=8),
        P("每一行都能回查到：正文定理 → stmt 号 → 手稿 → V 签；不手抄。", size=16, color=NAVY, bold=True, line=1.36),
    ])
    notes(s, """按批注补系统产出论文 4 页之④：附录页。左 main.pdf p.9（Appendix B Proof manuscripts 表 + Output Mapping 说明）；右 main.pdf p.10（Output Mapping 表）。""")
    return s

def p23_synthesis(prs):
    s = blank(prs, WHITE)
    frame(s, "总结", "四个优势如何合成一篇可信的数学论文", 23, 28,
          "四个优势合成一条闭环：档案 → 审查 → 成文 → 推进。")
    rows = [
        ("档案", "工作区把每次研究变成可读的档案：文献、手稿、代码、产物有归属、有编号、有 sha 与台账。"),
        ("审查", "独立审稿在档案里留下判词：V 签与 H 审稿让错误在写入论文前被拦下、改写；产出者不能自己盖章。"),
        ("成文", "自包含证明链把通过的结论固定成论文：每条定理都能回查原稿与签署；附录与引用从台账生成。"),
        ("推进", "自动推进让闭环自己转起来：M 按权限边调度，按预算与收工门停；人只在定方向与验收两个点介入。"),
    ]
    ys = [2.02, 2.98, 3.94, 4.90]
    for i, (h, body) in enumerate(rows):
        y = ys[i]
        T(s, 0.88, y - 0.02, 1.05, 0.36, [P(h, size=19, color=BLUE, bold=True)])
        T(s, 1.95, y - 0.03, 10.55, 0.82, [P(body, size=17.5, color=TEXT, line=1.36)])
        if i < 3:
            hline(s, y + 0.78)
    T(s, 0.85, 5.95, 11.65, 0.75, [P("本次闭环的结果：10 页论文、Theorem 3.5 + 15 步证明、H 28 轮 accepted、documents accepted、收工门 7 pass + 1 na → exit 0。", size=16.5, color=NAVY, bold=True, line=1.32)])
    T(s, 0.85, 6.72, 11.65, 0.28, [P("局限：主定理是 V 签的文本证明（pre_theorem），非 Lean；完美收口有 operator 参与。", size=14, color=MUTED)])
    notes(s, """总结页：把四个优势串成完整论证（闭环）。
档案（工作区干净）→ 审查（独立审稿）→ 成文（逻辑链自包含）→ 推进（全流程自动）。四者缺一不可：没有档案，审稿与证明无处挂靠；没有独立审稿，档案只是漂亮草稿；没有自包含链，论文无法从档案生成；没有自动推进，闭环只能靠人盯。
本次结果：10 页论文、Theorem 3.5 + 15 步证明、H 28 轮 accepted、documents accepted、closing 7 pass+1na exit0。
局限：pre_theorem 非 Lean；完美收口有 operator 参与；G10 等见 P21。""")
    return s

def p24_thanks(prs):
    s = blank(prs, WHITE)
    T(s, 0.88, 0.82, 9.0, 0.36, [P("QUESTIONS & DISCUSSION", size=15, color=BLUE, bold=True, spc=0.8)])
    T(s, 0.84, 1.48, 10.5, 0.9, [P("Thank you", size=50, color=NAVY, bold=True, line=1.05)])
    T(s, 0.86, 2.58, 10.0, 0.46, [P("四个优势，一条闭环", size=24, color=BLUE, bold=True)])
    rect(s, 0.88, 3.22, 2.8, 0.045, fill=BLUE)
    T(s, 0.86, 3.44, 11.0, 0.42, [P("工作区干净  ·  独立审稿  ·  逻辑链自包含  ·  全流程自动", size=19, color=TEXT)])
    T(s, 0.86, 5.25, 7.0, 0.4, [P("汇报人：于家祺", size=19, color=NAVY, bold=True)])
    T(s, 0.86, 5.75, 9.6, 0.4, [P("项目仓库：https://github.com/yujake/Incubator", size=17, color=BLUE)])
    T(s, 0.86, 6.48, 11.5, 0.6, [P("证据截图来自真实工作区与 main.pdf；旧法 AI4Math 现场见附录 A1–A7。", size=14, color=MUTED, line=1.3)])
    T(s, 11.35, 7.13, 1.15, 0.24, [P("24 / 31", size=14, color=MUTED2, align="right")])
    notes(s, """收尾：四个优势合起来是“档案→审查→成文→推进”的闭环；正文展示了主定理 15 步证明、F/B 证明稿与 MAPPING 回查链；古法现场证据在附录 A1–A7；未做到的事列在诚实边界（已按批注删除）。""")
    return s

def p25_A1(prs):
    s = blank(prs, WHITE)
    frame(s, "附录 A1", "古法工作区 1：S14 的 analysis 与 paper", 25, 27,
          "古法工作区 1（旧法）：S14 的 analysis 与 paper 文件现场；用于对照“文件散落、版本难辨”。")
    w1, _ = img(s, "crop_s14_analysis.png", 0.85, 1.92, w=5.15)
    w2, _ = img(s, "crop_s14_paper.png", 6.65, 1.92, w=5.15)
    T(s, 0.85, 6.55, w1, 0.5, [P("S14_renumbering_20260730/analysis/：26 个文件平铺、0 个子目录；md 与 py 混放，没有入口。", size=14, color=MUTED, line=1.3)])
    T(s, 6.65, 6.32, w2, 0.62, [P("S14_renumbering_20260730/paper/：main_paper_final、refactored、path_A、path_B 多套稿并存。", size=14, color=MUTED, line=1.3)])
    notes(s, """附录 A1：旧法现场 1/2。两张裁剪后的 Windows Explorer 截图（原始窗口 2538×1504）。
左：S14 analysis 26 文件平铺/0 子目录（22 md + 4 py，396KB/7,904 行）；无 README/INDEX；7 个计划产物缺 5；archive 空。
右：S14 paper 目录同时有 main_paper_final（27 页 PDF）、refactored/（45 页终稿）、path_A_lambda_competition.tex、path_B_renumbering.tex、comparison.md、README.md；哪个是终稿要读多份文档。""")
    return s

def p29_A5(prs):
    s = blank(prs, WHITE)
    frame(s, "附录 A5", "古法工作区 3：S14 论文——摘要页与正文页", 29, 27,
          "旧法工作区 paper/refactored/refactored_paper.pdf（45 页）：先看摘要页，再看引言与定义页。")
    img(s, "paper_o_abstract.png", 0.85, 1.82, w=4.65)
    T(s, 0.85, 6.72, 5.1, 0.3, [P("p.1：标题、摘要、关键词（S14 论文摘要页）。", size=14, color=MUTED)])
    img(s, "paper_o_body.png", 6.85, 1.82, w=4.55)
    T(s, 6.85, 6.80, 5.2, 0.3, [P("p.2：引言、定义 1.1、定理 1.2（S14 论文正文页）。", size=14, color=MUTED)])
    notes(s, """按批注补古法 S14 工作区论文截图，分 3 页之①：摘要页 + 正文页。来源：S14_renumbering_20260730/paper/refactored/refactored_paper.pdf（45 页）。左 p.1 标题/摘要/关键词；右 p.2 引言、定义 1.1、定理 1.2。""")
    return s

def p30_A6(prs):
    s = blank(prs, WHITE)
    frame(s, "附录 A6", "古法工作区 4：S14 论文——几处证明", 30, 27,
          "旧法论文的证明页：p.4 引理 2.2/2.3 的证明；p.5 推论 3.3 的证明与第 4 节开头。")
    img(s, "paper_o_proof1.png", 0.85, 1.82, w=5.3)
    T(s, 0.85, 6.70, 5.4, 0.3, [P("p.4：Lemma 2.2 与引理 2.3（无桥性）的证明。", size=14, color=MUTED)])
    img(s, "paper_o_proof2.png", 6.90, 1.82, w=5.3)
    T(s, 6.90, 6.70, 5.4, 0.3, [P("p.5：推论 3.3 的证明；第 4 节 H* 约束图框架。", size=14, color=MUTED)])
    notes(s, """按批注补古法 S14 论文截图 3 页之②：几处证明。左 p.4（Lemma 2.2 + 引理 2.3 证明）；右 p.5（推论 3.3 证明 + 第 4 节）。""")
    return s

def p31_A7(prs):
    s = blank(prs, WHITE)
    frame(s, "附录 A7", "古法工作区 5：S14 论文——附录页", 31, 27,
          "旧法论文的附录：p.33 第 8 节“重新编号——构造性替代证明”；p.44 主定理的重新编号证明。")
    img(s, "paper_o_appendix.png", 0.85, 1.82, w=5.1)
    T(s, 0.85, 6.72, 5.2, 0.3, [P("p.33：第 8 节附录“重新编号——构造性替代证明”开头。", size=14, color=MUTED)])
    img(s, "paper_o_appendix2.png", 6.90, 1.82, w=5.2)
    T(s, 6.90, 5.90, 5.2, 0.3, [P("p.44：第 8.4 节主定理的重新编号证明。", size=14, color=MUTED)])
    T(s, 6.90, 6.32, 5.2, 0.7, [P("附录共 13 页（p.33–45）；正文 8 节 + 附录，45 页。", size=15, color=TEXT, line=1.34)])
    notes(s, """按批注补古法 S14 论文截图 3 页之③：附录页。左 p.33 第 8 节附录开头（重新编号——构造性替代证明）；右 p.44 第 8.4 节主定理的重新编号证明。S14 refactored 论文共 45 页。""")
    return s


BUILDERS = [p01, p02, p03, p04_roles, p05_manuscripts, p06_library, p07_A_lit, p08_fproof, p09_E, p10_L,
            p11_G_paper, p12_evidence, p13_inherit, p14_problem, p15_C_idea, p16_theorem, p17_chain1, p18_chain2,
            p19_abstract, p20_body, p21_proofs, p22_appendix, p23_synthesis, p24_thanks,
            p25_A1, p26_A2, p27_A3, p28_A4, p29_A5, p30_A6, p31_A7]


def main():
    prs = V.new_prs() if hasattr(V, "new_prs") else None
    from deck_lib import new_prs
    prs = new_prs()
    for fn in BUILDERS:
        fn(prs)
    out = OUT if "--final" in sys.argv else DRAFT
    prs.save(str(out))
    print("saved", out, len(prs.slides))


if __name__ == "__main__":
    main()
