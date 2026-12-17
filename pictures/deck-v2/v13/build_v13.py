# -*- coding: utf-8 -*-
"""v13 — 第二轮批阅：删重复/边界/流水页，分页展示工作区，继承页写清闭包与命令，F 命题+证明一图，研究问题+图，论文正文/证明/附录截图，S14 论文截图。

33 slides: P01–21 main; P22–28 Appendix A1–A7 (古法工作区 1–5 + S14 论文 3 页); P29–33 Appendix B1–B5.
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

V.TOTAL = 33
TOTAL = 33
BASE = pathlib.Path(r"D:\Incubator")
OUT = BASE / "agentflow_系统功能与核心优势_对比实证.pptx"
DRAFT = HERE / "draft_v13.pptx"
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
# New / rewritten slide functions for v13.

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


def p07_manuscripts(prs):
    s = blank(prs, WHITE)
    frame(s, "特点一｜工作区 ②", "各角色手稿 manuscripts/ —— 各角色写，B 收录", 7, 27,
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
        P("F 的 19 份证明稿在 manuscripts/F/；下一页打开带签的 000018，只看“命题 + 证明”。", size=17, color=NAVY, bold=True, line=1.38),
    ])
    notes(s, """按第二轮批注：这一页只讲“所有角色手稿按角色分文件夹 + 稿号制度”，不再放 F 的截图（f-proof-000018 蓝色选中已去掉）。
左：manuscripts/ 六个角色目录（B/C/D/E/F/G）内容区域。
右：稿号制度：目录按角色；文件名 = 角色前缀-稿类-6位序号.md；系统发号跨角色不重号；每份稿带产出者/正文sha/V签；B 收录有签稿；F 的 19 份在 manuscripts/F/，下一页（P11）展示其带签稿的命题+证明。""")
    return s


def p08_code(prs):
    s = blank(prs, WHITE)
    frame(s, "特点一｜工作区 ③", "代码库 code/ —— E（实验）与 L（形式化）负责", 8, 27,
          "每次实验一个编号脚本；形式化一个 Lean 文件；代码与实验报告成对。")
    img(s, "content_exp.png", 0.85, 1.86, w=2.85)
    T(s, 0.85, 5.22, 2.85, 0.6, [P("code/exp/：实验脚本 exp-000000.py 起（图示前 11 个）。", size=14, color=MUTED, line=1.3)])
    T(s, 0.85, 5.96, 2.85, 1.0, [P("E（实验）：写 code/exp/ 的编号脚本，并配套 manuscripts/E/e-num-XXXXXX.md 报告。", size=14.5, color=TEXT, line=1.35)])
    x = 4.05
    T(s, x, 1.86, 8.1, 0.34, [P("L（形式化）：code/formal/ 的 Lean 4.7 文件", size=18.5, color=BLUE, bold=True)])
    img(s, "crop_light_L_head_tight.png", x, 2.32, w=7.65)
    T(s, x, 5.94, 7.65, 0.3, [P("code/formal/formal-000002.lean：Lemma 3.2（stmt:000165）自包含形式化。", size=14, color=MUTED)])
    T(s, x, 6.42, 8.1, 0.7, [P("不 import Mathlib，按定义级编码把 Lemma 3.2 的三步论证映射到台账 proof_text；exp:500000 机核 verified。", size=15.5, color=TEXT, line=1.34)])
    notes(s, """按批注：Lean 截图右侧 30% 空白裁掉并放大（crop_light_L_head_tight：1050×480，比 v12 放大 1.5 倍）；代码库仍一页：左 code/exp 列表 + E 职责；右放大的 Lean 文件 + L 职责。""")
    return s


def p09_package(prs):
    s = blank(prs, WHITE)
    frame(s, "特点一｜工作区 ④", "论文包 out/package/ —— G（成文）负责", 9, 27,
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


def p10_inherit(prs):
    s = blank(prs, WHITE)
    frame(s, "继承功能（单开一页）", "继承：只带走台账引用闭包里的“好证据”", 10, 27,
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


def p11_fproof(prs):
    s = blank(prs, WHITE)
    frame(s, "特点二｜证据", "F 的证明稿：在 manuscripts/F/ 里打开带签稿", 11, 27,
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


def p12_problem(prs):
    s = blank(prs, WHITE)
    frame(s, "特点三｜研究问题", "研究问题：多大的 m 能让每个顶点都落在短有向圈上？", 12, 25,
          "设 G 是 n 个顶点的连通无桥 k-正则图；给每条边定向，让每个顶点都落在一个长度不超过 m 的有向圈上。")
    img(s, "graph_7v4reg.png", 0.85, 1.84, w=6.1)
    T(s, 0.85, 5.98, 6.1, 0.62, [P("例：7 个顶点、每个顶点 4 条边（14 条边）；蓝色 0→2→4→0 是一个有向 3-圈（三角定向）。", size=14, color=MUTED, line=1.3)])
    x = 7.35
    T(s, x, 1.86, 5.15, 0.36, [P("定义", size=19, color=BLUE, bold=True)])
    T(s, x, 2.30, 5.15, 2.05, [
        P("p(G)：最小的 m，使 G 有一个定向，每个顶点都落在长度 ≤ m 的有向圈上。", size=16.5, color=TEXT, line=1.36, after=8),
        P("p(G)=3 ⇔ 存在一个定向，使每个顶点都落在某个有向三角形（3-圈）里。", size=16.5, color=TEXT, line=1.36),
    ])
    T(s, x, 4.52, 5.15, 0.36, [P("主问题", size=19, color=BLUE, bold=True)])
    T(s, x, 4.96, 5.15, 1.8, [
        P("n 个顶点的连通无桥 k-正则图：什么时候 p(G)=3？阈值在哪里？", size=16.5, color=TEXT, line=1.36, after=8),
        P("为什么从小 m 开始：p(G)=3 是最小的非平凡值；三角形定向把图论与组合设计连起来。", size=16.5, color=TEXT, line=1.36),
    ])
    notes(s, """按批注：在讲 Theorem 3.5 的页面前，先介绍论文研究的主问题，并绘图。
- 图：graph_7v4reg.png：7 个顶点、4-正则（每个顶点度数 4）、14 条边；用 C7 的补图构造并做三角定向，蓝色 0→2→4→0 是有向 3-圈（cyclic triangle）。说明三角定向是 p(G)=3 的核心对象。
- 右：p(G) 的定义；p(G)=3 ⇔ 存在覆盖所有顶点的三角定向；主问题：何时 p(G)=3、阈值与 g(n)。
- 只做问题介绍，不写具体结论；结论与 15 步证明在下一页（P13）。""")
    return s


def p14_chain1(prs):
    s = blank(prs, WHITE)
    frame(s, "特点三｜回查 ①", "从论文正文的 stmt 号，到文末的对照表", 14, 27,
          "不用文字描述：两张截图对起来——正文定理后的括号编号，就是文末对照表的 Identifier。")
    img(s, "paper_theorem_stmt.png", 0.85, 1.82, w=5.9)
    T(s, 0.85, 5.04, 5.9, 0.62, [P("① main.pdf p.6：Theorem 3.5 的陈述与证明开头；陈述末尾标着 (stmt:000402)。", size=14, color=MUTED, line=1.3)])
    img(s, "paper_appendix_table.png", 6.95, 1.82, w=5.35)
    T(s, 6.95, 4.42, 5.35, 0.62, [P("② main.pdf p.9 文末对照表：Theorem 3.5 → stmt:000402#p2 → manuscripts/B/b-proof-000109.md。", size=14, color=MUTED, line=1.3)])
    T(s, 6.95, 5.35, 5.35, 1.0, [P("对照表由 statements 台账自动生成（agentflow.papermapping），不手抄。", size=15, color=TEXT, line=1.34)])
    notes(s, """按批注：给一串截图，不用文字描述。第一页：① main.pdf 正文 p.6 的 Theorem 3.5，末尾括号 (stmt:000402)；② main.pdf 文末（p.9）的对照表（Appendix B Proof manuscripts），Theorem 3.5 → stmt:000402#p2 → manuscripts/B/b-proof-000109.md。
下一张（P15）打开对照表指的 B 稿，展示该稿的命题与证明开头。""")
    return s


def p15_chain2(prs):
    s = blank(prs, WHITE)
    frame(s, "特点三｜回查 ②", "对照表指到 B 稿：打开看它的命题与证明", 15, 27,
          "main.pdf p.9 的对照表写 manuscripts/B/b-proof-000109.md；打开这一份，看命题与证明。")
    img(s, "crop_light_B_combo.png", 0.85, 1.82, w=10.4)
    T(s, 0.85, 5.76, 10.4, 0.32, [P("manuscripts/B/b-proof-000109.md：命题（完整）与证明的开头（VS Code 浅色主题）。", size=14, color=MUTED)])
    T(s, 0.85, 6.24, 10.4, 0.6, [P("B 稿 V 3/3、正文 sha a7bddb8f…；MAPPING 的 thm:main 行指它（proof_no=2）；另一份 F 稿 f-proof-000018 也 V 3/3。", size=15, color=NAVY, bold=True, line=1.34)])
    notes(s, """按批注：第三张截图——对照表指到的 B 稿。打开 manuscripts/B/b-proof-000109.md（浅色 VS Code），一张图展示完整的命题 + 证明开头（crop_light_B_combo）。与 P12 的 F 稿形成两份证明路径；不用文字堆叠。""")
    return s


def p16_paper_s1(prs):
    s = blank(prs, WHITE)
    frame(s, "我们产出的论文 ①", "摘要与首页：p(G)=3 的阈值与 g(n) 的闭式", 16, 27,
          "main.pdf p.1：标题、作者、摘要；摘要写明 p(G)=3 恰为 k>n/2，以及 g(n) 的闭式。")
    img(s, "paper_s_abstract.png", 0.85, 1.84, w=8.6)
    T(s, 0.85, 6.16, 8.6, 0.3, [P("main.pdf p.1：标题、作者、摘要（摘要页上半）。", size=14, color=MUTED)])
    x = 9.75
    T(s, x, 1.86, 3.05, 0.36, [P("这页有什么", size=17, color=BLUE, bold=True)])
    T(s, x, 2.32, 3.05, 3.4, [
        P("标题、作者与摘要。", size=15, color=TEXT, line=1.36, after=8),
        P("摘要：p(G)=3 恰为 k>n/2；g(n)=n/2+1（偶 n≥4）、2⌈(n+1)/4⌉（奇 n≥5）、g(3)=2。", size=15, color=TEXT, line=1.36, after=8),
        P("论文共 10 页、517 行；正文 8 页 + 附录 A/B。", size=15, color=TEXT, line=1.36),
    ])
    notes(s, """按批注补系统产出论文的 4 页之①：摘要页 main.pdf p.1（paper_s_abstract；标题/作者/摘要）。右侧仅一句话说明本页内容，不堆统计。""")
    return s


def p17_paper_s2(prs):
    s = blank(prs, WHITE)
    frame(s, "我们产出的论文 ②", "正文页：定义与记号（main.pdf p.2）", 17, 27,
          "第 2 节 Definitions and notation：定向图、有向三角形、k-正则、p/f/g 参数。")
    img(s, "paper_s_body.png", 0.85, 1.82, w=5.2)
    T(s, 0.85, 6.50, 5.2, 0.3, [P("p.2：Definitions 2.1–2.4（正文页）。", size=14, color=MUTED)])
    x = 6.65
    T(s, x, 1.86, 6.0, 0.36, [P("正文页里定义了什么", size=18, color=BLUE, bold=True)])
    T(s, x, 2.36, 6.0, 3.8, [
        P("Definition 2.1：定向图（每条边选一个方向）。", size=16.5, color=TEXT, line=1.36, after=8),
        P("Definition 2.2：有向三角形（3-圈）与顶点落在有向圈上的含义。", size=16.5, color=TEXT, line=1.36, after=8),
        P("Definition 2.3：k-正则图、无桥图、G(n,k) 类。", size=16.5, color=TEXT, line=1.36, after=8),
        P("Definition 2.4：p(G)、f(n,k)、g(n) 三个参数与约定。", size=16.5, color=TEXT, line=1.36),
    ])
    notes(s, """按批注补系统产出论文 4 页之②：正文页 main.pdf p.2（paper_s_body：第 2 节 Definitions and notation，Definition 2.1–2.4）。右侧简述本页定义，便于对照。""")
    return s


def p18_paper_s3(prs):
    s = blank(prs, WHITE)
    frame(s, "我们产出的论文 ③", "几处证明：Lemma 3.2 与 Theorem 3.5", 18, 27,
          "不只看结论：论文里有逐步证明。左：Theorem 3.5 的证明（第 1–5 步节选）；右：Lemma 3.2 的证明。")
    img(s, "paper_s_proof1_short.png", 0.85, 1.82, w=5.4)
    T(s, 0.85, 6.10, 5.4, 0.3, [P("p.6：Theorem 3.5 证明（第 1–5 步）。", size=14, color=MUTED)])
    x = 6.90
    img(s, "paper_s_proof2.png", x, 1.82, w=5.4)
    T(s, x, 5.38, 5.4, 0.3, [P("p.4：Lemma 3.2 的证明。", size=14, color=MUTED)])
    T(s, x, 5.84, 5.4, 1.2, [P("证明共 15 步（构造 2–6 → 上下界与刻画 7–11 → g(n) 12–15）；Lemma 3.2 的证明用容斥给出 |N(u)∩N(v)| ≥ 2k−n。", size=15, color=TEXT, line=1.34)])
    notes(s, """按批注补系统产出论文 4 页之③：几处证明。左：main.pdf p.6 Theorem 3.5 陈述+证明第1–5步（paper_s_proof1_short）；右：main.pdf p.4 Lemma 3.2 的证明（paper_s_proof2）。""")
    return s


def p19_paper_s4(prs):
    s = blank(prs, WHITE)
    frame(s, "我们产出的论文 ④", "附录页：Proof manuscripts 与 Output Mapping", 19, 27,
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


def p25_A4(prs):
    s = blank(prs, WHITE)
    frame(s, "附录 A4", "记录的事故现场：术语混用、改名、交叉引用", 25, 27,
          "旧法工作区记录的一些事故现场：多处直到用户指出才改，引文属文档自述、无原始对话记录。")
    img(s, "crop_light_guide.png", 0.85, 1.84, w=7.75)
    T(s, 0.85, 6.74, 7.75, 0.3, [P("S14《Claude 数学研究方法指引》12.3–12.5（浅色 VS Code，截取更多上下文）。", size=14, color=MUTED)])
    x = 8.95
    T(s, x, 1.88, 3.55, 0.36, [P("旧法里的用户", size=17, color=BLUE, bold=True)])
    T(s, x, 2.34, 3.55, 3.9, [
        P("要不断发现问题、下指令纠正；方向偏了也靠用户拉回。", size=15, color=TEXT, line=1.36, after=10),
        P("指引 12.4：入度猜想被证明后，论文里多处仍残留旧名，直到用户明确指出才全文替换。", size=15, color=TEXT, line=1.36, after=10),
        P("文献与界面规范写“用户明确否定后才改”——反过来也说明：默认的修复并不可靠。", size=15, color=TEXT, line=1.36, after=10),
        P("所以把“审稿”与“验证”做成系统角色：不让用户当最后一道校验器。", size=15, color=NAVY, bold=True, line=1.36),
    ])
    notes(s, """按批注：这页应说明是“旧法工作区记录的事故现场”，并“多截取一点”。改用浅色 VS Code 的 crop_light_guide：一段里同时看到 12.3 术语混用（标号 vs 标签、字典序最小 vs λ-极小元）、12.4 猜想→定理改名（直到用户明确指出才全文替换）、12.5 交叉引用自动化检查；比 v12 的 330px 高截图多截了 3 倍上下文。""")
    return s


def p26_A5(prs):
    s = blank(prs, WHITE)
    frame(s, "附录 A5", "古法工作区 3：S14 论文——摘要页与正文页", 26, 27,
          "旧法工作区 paper/refactored/refactored_paper.pdf（45 页）：先看摘要页，再看引言与定义页。")
    img(s, "paper_o_abstract.png", 0.85, 1.82, w=4.65)
    T(s, 0.85, 6.72, 5.1, 0.3, [P("p.1：标题、摘要、关键词（S14 论文摘要页）。", size=14, color=MUTED)])
    img(s, "paper_o_body.png", 6.85, 1.82, w=4.55)
    T(s, 6.85, 6.80, 5.2, 0.3, [P("p.2：引言、定义 1.1、定理 1.2（S14 论文正文页）。", size=14, color=MUTED)])
    notes(s, """按批注补古法 S14 工作区论文截图，分 3 页之①：摘要页 + 正文页。来源：S14_renumbering_20260730/paper/refactored/refactored_paper.pdf（45 页）。左 p.1 标题/摘要/关键词；右 p.2 引言、定义 1.1、定理 1.2。""")
    return s


def p27_A6(prs):
    s = blank(prs, WHITE)
    frame(s, "附录 A6", "古法工作区 4：S14 论文——几处证明", 27, 27,
          "旧法论文的证明页：p.4 引理 2.2/2.3 的证明；p.5 推论 3.3 的证明与第 4 节开头。")
    img(s, "paper_o_proof1.png", 0.85, 1.82, w=5.3)
    T(s, 0.85, 6.70, 5.4, 0.3, [P("p.4：Lemma 2.2 与引理 2.3（无桥性）的证明。", size=14, color=MUTED)])
    img(s, "paper_o_proof2.png", 6.90, 1.82, w=5.3)
    T(s, 6.90, 6.70, 5.4, 0.3, [P("p.5：推论 3.3 的证明；第 4 节 H* 约束图框架。", size=14, color=MUTED)])
    notes(s, """按批注补古法 S14 论文截图 3 页之②：几处证明。左 p.4（Lemma 2.2 + 引理 2.3 证明）；右 p.5（推论 3.3 证明 + 第 4 节）。""")
    return s


def p28_A7(prs):
    s = blank(prs, WHITE)
    frame(s, "附录 A7", "古法工作区 5：S14 论文——附录页", 28, 27,
          "旧法论文的附录：p.33 第 8 节“重新编号——构造性替代证明”；p.44 主定理的重新编号证明。")
    img(s, "paper_o_appendix.png", 0.85, 1.82, w=5.1)
    T(s, 0.85, 6.72, 5.2, 0.3, [P("p.33：第 8 节附录“重新编号——构造性替代证明”开头。", size=14, color=MUTED)])
    img(s, "paper_o_appendix2.png", 6.90, 1.82, w=5.2)
    T(s, 6.90, 5.90, 5.2, 0.3, [P("p.44：第 8.4 节主定理的重新编号证明。", size=14, color=MUTED)])
    T(s, 6.90, 6.32, 5.2, 0.7, [P("附录共 13 页（p.33–45）；正文 8 节 + 附录，45 页。", size=15, color=TEXT, line=1.34)])
    notes(s, """按批注补古法 S14 论文截图 3 页之③：附录页。左 p.33 第 8 节附录开头（重新编号——构造性替代证明）；右 p.44 第 8.4 节主定理的重新编号证明。S14 refactored 论文共 45 页。""")
    return s


def p01(prs):
    s = blank(prs, WHITE)
    T(s, 0.88, 0.78, 11.0, 0.36, [P("AGENTFLOW  ·  数学研究多智能体协作系统", size=16, color=BLUE, bold=True, spc=0.8)])
    T(s, 0.84, 1.52, 11.9, 0.86, [P("把 Vibe Mathing", size=44, color=NAVY, bold=True, line=1.08)])
    T(s, 0.84, 2.36, 11.9, 0.86, [P("做成可审计的科研流程", size=44, color=NAVY, bold=True, line=1.08)])
    rect(s, 0.88, 3.55, 2.8, 0.045, fill=BLUE)
    T(s, 0.86, 3.76, 11.9, 0.46, [P("四个核心优势  ·  真实数学产出与工作区证据", size=24, color=BLUE, bold=True)])
    T(s, 0.86, 4.42, 11.8, 0.4, [P("从问题诊断、系统机制，到主定理的 15 步证明与回查链；古法对照见附录 A1–A7。", size=18, color=TEXT)])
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

def p05_evidence(prs):
    s = blank(prs, WHITE)
    frame(s, "我们做的事（2/2）", "证据怎么分级、谁来验、谁来审", 5, 28,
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

def p06_library(prs):
    s = blank(prs, WHITE)
    frame(s, "特点一｜工作区 ①", "文献库 library/ —— A（文献检索）负责", 6, 27,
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

def p13_theorem(prs):
    s = blank(prs, WHITE)
    frame(s, "特点三｜证据 ①", "论文里的数学：Theorem 3.5 与 15 步证明", 13, 27,
          "第 6 页：主定理陈述与证明（节选）。")
    img(s, "crop_p6_theorem.png", 0.85, 1.82, w=6.35)
    T(s, 0.85, 6.78, 6.35, 0.3, [P("main.pdf p.6：Theorem 3.5 与证明（节选：陈述 + 第 1–8 步）", size=14, color=MUTED)])
    x = 7.55
    T(s, x, 1.82, 4.95, 0.38, [P("Theorem 3.5（thm:main ← stmt:000402）", size=17, color=BLUE, bold=True)])
    T(s, x, 2.28, 4.95, 3.7, [
        P("主定理：阈值 p(G)=3 恰为 k>n/2；并给出 g(n)=n/2+1（偶 n≥4）、2⌈(n+1)/4⌉（奇 n≥5）、g(3)=2。", size=16.5, color=TEXT, line=1.38, after=12),
        P("证明 15 步分三段：构造（2–6）→ 上下界与刻画（7–11）→ g(n)（12–15）。", size=16.5, color=TEXT, line=1.38, after=12),
        P("旧表述 (ii) 在 𝒢=∅ 时 f 未定义，已撤回；改述版补上 𝒢≠∅，才是现在印出的 Theorem 3.5。", size=16.5, color=TEXT, line=1.38, after=12),
    ])
    notes(s, """特点三证据 1/2：论文里的数学（poppler 160dpi 渲染 main.pdf 后裁剪放大）。
左：main.pdf 第 6 页，Theorem 3.5 的完整陈述 + Proof 第 1–8 步（节选；完整 15 步到第 7 页）。
右：摘要式要点（阈值 k>n/2；g(n) 闭式）；并说明旧表述的定义缺口与改述版补上的条件；下：main.pdf 第 9 页 Appendix B Proof manuscripts，Theorem 3.5 → stmt:000402#p2 → manuscripts/B/b-proof-000109.md；上方还列 Prop 3.1→000064#p3、Lemma 3.2→000165、Lemma 3.3→000171、Theorem 3.4→000204#p4。
论文 10 页 517 行；thm:main 15 步证明（main.tex 347–409）；COMPILE-RECEIPT tex_sha=f24375cc…=documents reviewed sha。""")
    return s

def p19_synthesis(prs):
    s = blank(prs, WHITE)
    frame(s, "总结", "四个优势如何合成一篇可信的数学论文", 20, 28,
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

def p20_thanks(prs):
    s = blank(prs, WHITE)
    T(s, 0.88, 0.82, 9.0, 0.36, [P("QUESTIONS & DISCUSSION", size=15, color=BLUE, bold=True, spc=0.8)])
    T(s, 0.84, 1.48, 10.5, 0.9, [P("Thank you", size=50, color=NAVY, bold=True, line=1.05)])
    T(s, 0.86, 2.58, 10.0, 0.46, [P("四个优势，一条闭环", size=24, color=BLUE, bold=True)])
    rect(s, 0.88, 3.22, 2.8, 0.045, fill=BLUE)
    T(s, 0.86, 3.44, 11.0, 0.42, [P("工作区干净  ·  独立审稿  ·  逻辑链自包含  ·  全流程自动", size=19, color=TEXT)])
    T(s, 0.86, 5.25, 7.0, 0.4, [P("汇报人：于家祺", size=19, color=NAVY, bold=True)])
    T(s, 0.86, 5.75, 9.6, 0.4, [P("项目仓库：https://github.com/yujake/Incubator", size=17, color=BLUE)])
    T(s, 0.86, 6.48, 11.5, 0.6, [P("证据截图来自真实工作区与 main.pdf；旧法 AI4Math 现场见附录 A1–A7；各角色产出示例见附录 B1–B5。", size=14, color=MUTED, line=1.3)])
    T(s, 11.35, 7.13, 1.15, 0.24, [P("21 / 33", size=14, color=MUTED2, align="right")])
    notes(s, """收尾：四个优势合起来是“档案→审查→成文→推进”的闭环；正文展示了主定理 15 步证明、F/B 证明稿与 MAPPING 回查链；古法现场证据在附录 A1–A7；未做到的事列在诚实边界（已按批注删除）。""")
    return s

def p21_A1(prs):
    s = blank(prs, WHITE)
    frame(s, "附录 A1", "古法工作区 1：S14 的 analysis 与 paper", 22, 27,
          "古法工作区 1（旧法）：S14 的 analysis 与 paper 文件现场；用于对照“文件散落、版本难辨”。")
    w1, _ = img(s, "crop_s14_analysis.png", 0.85, 1.92, w=5.15)
    w2, _ = img(s, "crop_s14_paper.png", 6.65, 1.92, w=5.15)
    T(s, 0.85, 6.55, w1, 0.5, [P("S14_renumbering_20260730/analysis/：26 个文件平铺、0 个子目录；md 与 py 混放，没有入口。", size=14, color=MUTED, line=1.3)])
    T(s, 6.65, 6.32, w2, 0.62, [P("S14_renumbering_20260730/paper/：main_paper_final、refactored、path_A、path_B 多套稿并存。", size=14, color=MUTED, line=1.3)])
    notes(s, """附录 A1：旧法现场 1/2。两张裁剪后的 Windows Explorer 截图（原始窗口 2538×1504）。
左：S14 analysis 26 文件平铺/0 子目录（22 md + 4 py，396KB/7,904 行）；无 README/INDEX；7 个计划产物缺 5；archive 空。
右：S14 paper 目录同时有 main_paper_final（27 页 PDF）、refactored/（45 页终稿）、path_A_lambda_competition.tex、path_B_renumbering.tex、comparison.md、README.md；哪个是终稿要读多份文档。""")
    return s

def p22_A2(prs):
    s = blank(prs, WHITE)
    frame(s, "附录 A2", "古法工作区 1（续）：审稿后又引入 3 个新致命问题", 23, 27,
          "S14 的审稿报告 review/final_recheck.md：本轮修完旧版问题，又引入 3 个新的致命问题。")
    img(s, "crop_s14_fatal.png", 0.85, 1.80, w=8.1)
    T(s, 0.85, 6.58, 8.1, 0.3, [P("S14/review/final_recheck.md · VS Code Markdown 预览（搜索高亮）", size=14, color=MUTED2)])
    x = 9.25
    T(s, x, 1.82, 3.25, 0.9, [P("汇总：3 致命\n5 严重 · 6 中等\n3 轻微", size=18, color=NAVY, bold=True, line=1.32)])
    T(s, x, 3.02, 3.25, 1.8, [P("总体意见原话：", size=15, color=MUTED),
                               P("“本轮修改修复了旧版多个问题……但引入了 3 个新的致命问题。”", size=17, color=NAVY, italic=True, line=1.36, before=4)])
    T(s, x, 5.12, 3.25, 1.3, [P("报告时间 22:07；终稿 22:39。最后一次审稿之后，论文又被改过。", size=15, color=MUTED, line=1.35)])
    notes(s, """附录 A2：旧法现场 2/2。VS Code 打开 S14/review/final_recheck.md，Ctrl+Shift+V 的 Markdown 预览；Ctrl+F 搜“新的致命问题”定位到“汇总”。
汇总表：3 致命 + 5 严重 + 6 中等 + 3 轻微；总体意见：“本轮修改修复了旧版多个问题……但引入了 3 个新的致命问题。”
报告 22:07，终稿 refactored_paper 22:39，之后没有新的审稿记录。""")
    return s

def p23_A3(prs):
    s = blank(prs, WHITE)
    frame(s, "附录 A3", "古法工作区 2：《投影度量论》的假 rank 与自审背书", 24, 27,
          "旧稿说 rank=2，同一文件的引理却写 rank=m−1；自审还回答 “Yes, 2 on both sides”。")
    img(s, "crop_p4_pre.png", 0.85, 1.82, w=7.05)
    T(s, 0.85, 3.88, 7.05, 0.62, [P("旧稿 p4_identity_of_periodic_graphs.pre.tex 第 432 行：“Both have periodic rank 2, by Lemma 3.5.” 同一文件第 439 行引理却写 rank m−1（m=3 得 2、m=6 得 5）。", size=14, color=MUTED, line=1.3)])
    img(s, "crop_p4_review.png", 0.85, 4.62, w=7.05)
    T(s, 0.85, 6.32, 7.05, 0.72, [P("自审 REVIEW.md：“Does the pair have the same periodic rank? Yes, 2 on both sides (Lemma 3.5).”——用错误引理给自己盖章；正文后来改了，7 份支撑文档仍保留旧说法。", size=14, color=MUTED, line=1.3)])
    x = 8.25
    T(s, x, 1.84, 4.25, 4.6, [
        P("旧法不是“没审”", size=17, color=BLUE, bold=True),
        P("《投影度量论》有 11 份内部 AI 审稿、393 条意见（19 fatal），但无外部独立评审；11 份报告仅 8 份与留存稿哈希一致。", size=14.5, color=TEXT, line=1.34, after=10),
        P("P2 与书卷第五卷共有的紧性证明被审稿人判 “false by a factor √N”；论文改了，书卷仍保留旧证明。", size=14.5, color=TEXT, line=1.34, after=10),
        P("结论：内部 AI 审稿 ≠ 独立闭环审稿；审稿必须绑版本、能回填、能改到过。", size=14.5, color=TEXT, line=1.34),
    ])
    notes(s, """附录 A3：投影度量论案例。
上：VS Code 打开旧稿快照 analysis/style/snapshots/p4_identity_of_periodic_graphs.pre.tex，行 432 写“Both have periodic rank 2, by Lemma~\\ref{lem:ranks}.”；同一文件行 439 引理写 rank m-1（m=3 时 Cl(3;2) 得 2，m=6 时 K(6) 得 5）。
下：自审 REVIEW.md 的 C2：“Does the pair have the same periodic rank? Yes, `2` on both sides (Lemma 3.5)”——同一工作流用错误引理自我背书。
后果：正文后已改 2/5，但 7 份当前支撑文档仍写同秩 2；书卷第五卷保留 P2 已否定的证明。
事实边界：有内部 AI 审稿、无外部独立评审；不得称“完全无人审稿”。""")
    return s

def p29_B1(prs):
    s = blank(prs, WHITE)
    frame(s, "附录 B1", "A｜文献检索：一个文献号，一个完整目录", 29, 27,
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

def p30_B2(prs):
    s = blank(prs, WHITE)
    frame(s, "附录 B2", "E｜数值实验：程序与报告成对，结果可复现", 30, 27,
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

def p31_B3(prs):
    s = blank(prs, WHITE)
    frame(s, "附录 B3", "C / D｜分析报告与研究手稿：先定位缺陷，再写修复路线", 31, 25,
          "C 的 proof_chain 报告逐跳核查证明链；D 的研究手稿把缺陷写成可执行的修复路线。")
    img(s, "crop_light_C_report.png", 0.85, 1.82, w=5.75)
    T(s, 0.85, 4.34, 5.75, 0.3, [P("manuscripts/C/c-analysis-000000.md（proof_chain）。", size=14, color=MUTED)])
    T(s, 0.85, 4.88, 5.75, 1.9, [
        P("C：9 份分析报告之一。目标 stmt:000368；1 组候选路径、最短 4 跳；“走到根（closed）：是”。它把“证明还差哪一跳”写成可读的结论。", size=16, color=TEXT, line=1.36),
    ])
    img(s, "crop_light_D_research.png", 6.65, 1.82, w=5.75)
    T(s, 6.65, 5.28, 5.75, 0.3, [P("manuscripts/D/RESEARCH.md：缺陷修订路线。", size=14, color=MUTED)])
    T(s, 6.65, 5.80, 5.75, 1.25, [
        P("D：针对 V v-000011 指出的 stmt:000368 第 11 步缺陷，记录已产出 F 稿 f-proof-000018（V 3/3）、B 收录未落地项与下一步。", size=15.5, color=TEXT, line=1.34),
    ])
    notes(s, """附录 B3：角色 C、D 的产出。
- 左：manuscripts/C/c-analysis-000000.md（Proof_chain 分析报告）：产出者 agent-C；报告号 000000；目标 stmt:000368（连通无桥 k-正则图的短有向圈参数定理）；1 组候选路径、最短 4 跳；走到根 closed=是。C 共 9 份 c-analysis。
- 右：manuscripts/D/RESEARCH.md：标题“stmt:000368 命题层缺陷修订（v-000011 / t-000106）”；成果概述记录 V 的 defect_step=11、类别 math、scope=statement；已产出 F1 f-proof-000018（V 3/3 da9f…）；未落地 B1（被 manuscript_owner_mismatch/proposition_locked/statement_scope_fault_unamended 三道门挡）；下一步待 M 裁定。""")
    return s

def p32_B4(prs):
    s = blank(prs, WHITE)
    frame(s, "附录 B4", "G / H｜成文与审稿：从 27 轮修改到第 28 轮 accepted", 32, 25,
          "G 的论文稿写明每条断言的引用与证据档位；H 的审稿台账逐轮绑正文 sha。")
    img(s, "crop_light_G.png", 0.85, 1.80, w=5.75)
    T(s, 0.85, 4.92, 5.75, 0.3, [P("manuscripts/G/000000.md（doc:000000，工作中版本）。", size=14, color=MUTED)])
    T(s, 0.85, 5.42, 5.75, 1.25, [
        P("G：写作稿含阅读须知、证据档位统计（proof 1 / proof_review 6 / cross_check 等）与逐条引用；最终版 10 页 517 行由 H 第 28 轮 accepted（documents.json）。", size=14.5, color=TEXT, line=1.34),
    ])
    img(s, "crop_light_H_round28.png", 6.85, 1.80, w=5.7)
    T(s, 6.85, 3.06, 5.7, 0.3, [P("out/report/h-review-ledger.jsonl：round 27–28（第 40–43 行）。", size=14, color=MUTED)])
    T(s, 6.85, 3.58, 5.7, 2.6, [
        P("H：台账 43 行覆盖 round 1–28；round 28 对 f24375cc… 先 15:27 有毛病、15:32 成立；28 条 findings（21 fixed / 5 wontfix / 2 superseded / 0 open）。", size=15, color=TEXT, line=1.36, after=8),
        P("审稿不是盖章：round 27 提 2 条体例 warning，G 修环境/label/claims 后 round 28 才成立。", size=15, color=TEXT, line=1.36),
    ])
    notes(s, """附录 B5：角色 G、H 的产出。
- 左：manuscripts/G/000000.md 预览：标题；doc:000000、paper、revised、审校轮次 27（这是工作中版本）；断言数 7；阅读须知（每条断言带引用、证据四档、cross_check 不是证明）；证据档位统计表。
- 右：out/report/h-review-ledger.jsonl 尾部（word wrap）：round 27 有毛病/成立；round 28 15:27 review_report 有毛病、15:32 review 成立，paper_sha256 f24375cc…。
- 最终 accepted 以 data/documents.json 为准：review_rounds=28、review_verdict=成立；review.report round29 的 G10 残留。""")
    return s

def p33_B5(prs):
    s = blank(prs, WHITE)
    frame(s, "附录 B5", "V / L｜签信封与 Lean 4.7 文件", 33, 27,
          "V 的签绑正文 sha、3/3 才成立；L 的 Lean 文件自包含，对应 Lemma 3.2（stmt:000165）。")
    img(s, "crop_light_V_verdict.png", 0.85, 1.78, w=7.8)
    T(s, 0.85, 3.50, 8.1, 0.3, [P("out/vsigns/a7bddb8f….json：need=3、streak=3、verdict=成立；签的是正文 sha。", size=14, color=MUTED)])
    img(s, "crop_light_L_head.png", 0.85, 3.92, w=7.8)
    T(s, 0.85, 6.64, 8.1, 0.3, [P("code/formal/formal-000002.lean：Lemma 3.2（stmt:000165）自包含形式化。", size=14, color=MUTED)])
    x = 9.25
    T(s, x, 1.78, 3.25, 4.9, [
        P("V 的签信封", size=16.5, color=BLUE, bold=True),
        P("artifact_path manuscripts/B/b-proof-000109.md；need=3、streak=3、verdict=成立；签块写进稿第 4 行；ledger verifications/000402.jsonl#v-000003。", size=14.5, color=TEXT, line=1.34, after=12),
        P("L 的 Lean 文件", size=16.5, color=BLUE, bold=True),
        P("不 import Mathlib，按定义级编码把 Lemma 3.2 的三步论证形式化；exp:500000 机核 verified。", size=14.5, color=TEXT, line=1.34, after=12),
        P("主定理是 V 签文本证明（pre_theorem），Lean 机核的是 Lemma 3.2。", size=14.5, color=NAVY, bold=True, line=1.34),
    ])
    notes(s, """附录 B6：V、L 产出（浅色主题 VS Code 截图）。
- 上：out/vsigns/a7bddb8f….json verdict/streak 块：need=3、streak=3、verdict=成立、signed=true、signer=secretary:B；签块写进稿第 4 行；ledger verifications/000402.jsonl#v-000003。
- 下：code/formal/formal-000002.lean 头部：Lemma 3.2 (stmt:000165) 的自包含 Lean 4.7 编码与三步映射；exp:500000 verified。
- 主定理是 pre_theorem 文本证明；Lean 只机核 Lemma 3.2。""")
    return s


BUILDERS = [p01, p02, p03, p04_roles, p05_evidence, p06_library, p07_manuscripts, p08_code, p09_package, p10_inherit,
            p11_fproof, p12_problem, p13_theorem, p14_chain1, p15_chain2, p16_paper_s1, p17_paper_s2, p18_paper_s3, p19_paper_s4,
            p19_synthesis, p20_thanks, p21_A1, p22_A2, p23_A3, p25_A4, p26_A5, p27_A6, p28_A7, p29_B1, p30_B2, p31_B3, p32_B4, p33_B5]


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
