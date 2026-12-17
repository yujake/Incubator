# -*- coding: utf-8 -*-
"""v12 — 按业主批阅意见重做前几页：论述/数学/角色产出保留；去禁用句式、去 chrome、浅色主题、工作区分页、继承单开一页。

33 slides: P01–22 main (含继承页 P10、工作区四类 P06–P09、F 稿命题+证明 P12); P23–26 Appendix A1–A4; P27–33 Appendix B1–B7.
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
DRAFT = HERE / "draft_v12.pptx"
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
# New / rewritten slide functions for v12 (appended into build_v12.py by _make_v12.py).

def p04_roles(prs):
    s = blank(prs, WHITE)
    frame(s, "我们做的事（1/2）", "把科研拆成有边界、有落点的角色", 4, 28,
          "11 个角色；权限由代码规定；每个角色只在自己的目录写文件。")
    groups = [("M", "主控", "派活 · 看树 · 收口"), ("D / F / E / C", "研究 · 证明 · 实验", "出稿、出数、报告"),
              ("B / V", "登记 · 验证", "入库 · 3/3 签"), ("G / H", "成文 · 审稿", "写论文 · 逐轮复审"), ("门", "收工门", "八格现算")]
    centers = [1.55, 3.87, 6.19, 8.51, 10.83]
    for i, (code, name, sub) in enumerate(groups):
        cx = centers[i]
        oval(s, cx - 0.22, 1.94, 0.44, 0.44, fill=BLUE)
        T(s, cx - 0.22, 2.02, 0.44, 0.28, [P(str(i + 1), size=15, color=WHITE, bold=True, align="center")])
        T(s, cx - 1.16, 2.50, 2.32, 0.34, [P(name, size=18, color=NAVY, bold=True, align="center")])
        T(s, cx - 1.16, 2.88, 2.32, 0.44, [P(sub, size=15, color=MUTED, align="center", line=1.22)])
    for cx in centers[:-1]:
        T(s, cx + 1.10, 1.99, 0.45, 0.38, [P("→", size=20, color=BLUE, bold=True)])
    hline(s, 3.38)
    T(s, 0.85, 3.48, 11.65, 0.38, [P("实际派活只走权限边（本次 63 条）", size=19, color=NAVY, bold=True)])
    T(s, 0.85, 3.90, 11.65, 0.4, [P("M → G / B / C / D / H       G → H       D → F / B       B、F → V", size=19.5, color=BLUE, bold=True)])
    T(s, 0.85, 4.38, 11.65, 0.4, [P("M 直接派 G/B/C/D/H；F 由 D 派，V 由 B/F 派，H 由 G 派；E 本轮未运行（实验数据继承自上一个工作区）。", size=16.5, color=TEXT)])
    hline(s, 4.84)
    T(s, 0.85, 4.92, 11.65, 0.34, [P("各类文件的固定落点", size=18, color=NAVY, bold=True)])
    cols = ["落点", "谁写", "放什么"]
    xs = [0.92, 3.05, 4.20]
    ws = [1.95, 1.0, 8.0]
    for c, x, w in zip(cols, xs, ws):
        T(s, x, 5.36, w, 0.26, [P(c, size=14, color=MUTED, bold=True)])
    hline(s, 5.64, 0.9, 12.45, color=RULE, width=0.7)
    rows = [
        ("out/package/", "G", "论文、PDF、MAPPING、编译回执"),
        ("out/vsigns/", "V", "签信封（绑正文 sha）"),
        ("out/report/", "H", "审稿台账、findings、各时刻 STATUS"),
        ("data/", "各角色", "statements、tasks、relations、literature…（manuscripts/ 稿件）"),
        ("sessions/", "M", "逐事件会话日志；out/tasks/ 任务回执"),
    ]
    for i, (a, b, c) in enumerate(rows):
        y = 5.72 + i * 0.27
        T(s, 0.92, y, 1.98, 0.24, [P(a, size=14, color=BLUE, bold=True)])
        T(s, 3.05, y, 1.0, 0.24, [P(b, size=14, color=NAVY, bold=True)])
        T(s, 4.20, y, 8.1, 0.24, [P(c, size=14, color=TEXT)])
    notes(s, """角色与落点：11 个角色（A 文献、B 登记、C 分析、D 研究、E 实验、F 攻坚、G 成文、H 审稿、V 验证、L 形式化、M 主控）。
本次派活只走权限边：M→G18/B11/H2/C1/D1；G→H19；D→F1/B2；B→V6；F→V2；E 0。M 直接派 G/B/C/D/H，F 由 D 派，V 由 B/F 派，H 由 G 派。
表：各类文件的固定落点与责任人；落点是代码规则，不是提示词里的称呼。""")
    return s


def p05_evidence(prs):
    s = blank(prs, WHITE)
    frame(s, "我们做的事（2/2）", "证据怎么分级、谁来验、谁来审", 5, 28,
          "三道检查：证据分级、V 验证、H 审稿。")
    T(s, 0.88, 1.94, 6.3, 0.36, [P("证据分级：什么等级能怎么用", size=19, color=NAVY, bold=True)])
    cols = ["等级", "含义", "能怎么用"]
    xs = [0.90, 2.42, 5.02]
    ws = [1.45, 2.52, 2.0]
    for c, x, w in zip(cols, xs, ws):
        T(s, x, 2.44, w, 0.28, [P(c, size=14.5, color=MUTED, bold=True)])
    hline(s, 2.74, 0.88, 7.05, color=RULE, width=0.8)
    rows = [
        ("not_applicable", "定义、背景，未给证据判断", "不能当定理用"),
        ("pre_theorem", "V 逐行审过的文本证明", "可写成论文定理"),
        ("theorem", "另有 Lean 机核或穷举证书", "可称机器可核定理"),
        ("cross_check", "数值交叉验证，可复算", "只作旁证，不算证明"),
        ("heuristic", "启发式探索", "只作线索，不算证明"),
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


def p07_manuscripts(prs):
    s = blank(prs, WHITE)
    frame(s, "特点一｜工作区 ②", "各角色手稿 manuscripts/ —— 各角色写，B 收录", 7, 27,
          "按角色分目录、按稿号命名；产出的手稿直接带产出者、正文 sha 与 V 签记录。")
    img(s, "content_manuscripts_roles.png", 0.85, 1.86, w=2.45)
    T(s, 0.85, 4.28, 2.45, 0.62, [P("manuscripts/：B、C、D、E、F、G 六个角色目录。", size=14, color=MUTED, line=1.3)])
    img(s, "content_F.png", 3.52, 1.86, w=2.55)
    T(s, 3.52, 5.86, 2.7, 0.62, [P("manuscripts/F/：19 份，图示 f-proof-000008–000018。", size=14, color=MUTED, line=1.3)])
    T(s, 6.35, 1.90, 6.15, 4.5, [
        P("谁写、谁收", size=17, color=BLUE, bold=True),
        P("B 登记、C 分析、D 研究、E 实验、F 攻坚、G 成文；各角色只写自己的 manuscripts/<角色>/。", size=16.5, color=TEXT, line=1.36, after=10),
        P("B 负责把有签的证明稿收录进 statements；V 的签与正文 sha 一起记在稿上。", size=16.5, color=TEXT, line=1.36, after=10),
        P("F 的 19 份证明稿：f-proof-000000 … f-proof-000018；000018 是本次改述版。", size=16.5, color=TEXT, line=1.36, after=10),
        P("F 稿的“命题 + 证明”内容见 P12；完整证明与附录见附录 B4。", size=16.5, color=NAVY, bold=True, line=1.36),
    ])
    notes(s, """按批阅意见：手稿单独一页，小标题写清“什么东西 + 谁管的”；左边两张内容图（裁掉资源管理器 chrome），右边简单说明。
manuscripts/ 下按 B、C、D、E、F、G 六个角色分目录，共 259 份（B110 C9 D1 E119 F19 G1）；按稿号命名。
F 的 19 份证明稿 f-proof-000000…000018；000018 是改述版（V 3/3，da9f…）。正文内容见 P12。""")
    return s


def p08_code(prs):
    s = blank(prs, WHITE)
    frame(s, "特点一｜工作区 ③", "代码库 code/ —— E（实验）与 L（形式化）负责", 8, 27,
          "每次实验一个编号脚本；形式化一个 Lean 文件；代码与实验报告成对。")
    img(s, "content_exp.png", 0.85, 1.86, w=2.75)
    T(s, 0.85, 5.02, 2.75, 0.62, [P("code/exp/：实验脚本 exp-000000.py 起（图示前 11 个）。", size=14, color=MUTED, line=1.3)])
    img(s, "crop_light_L_head.png", 4.05, 1.86, w=4.95)
    T(s, 4.05, 3.66, 4.95, 0.58, [P("code/formal/formal-000002.lean：Lemma 3.2（stmt:000165）的 Lean 4.7 形式化。", size=14, color=MUTED, line=1.3)])
    T(s, 4.05, 4.42, 4.95, 1.7, [
        P("L 的 Lean 文件自包含（不 import Mathlib），把 Lemma 3.2 的三步论证映射到台账 proof_text；exp:500000 机核 verified。", size=15.5, color=TEXT, line=1.34),
    ])
    T(s, 9.30, 1.90, 3.2, 4.4, [
        P("谁负责", size=17, color=BLUE, bold=True),
        P("E（实验）：写 code/exp/ 的编号脚本，并配套 manuscripts/E/e-num-XXXXXX.md 报告。", size=15.5, color=TEXT, line=1.36, after=10),
        P("L（形式化）：写 code/formal/ 的 Lean 文件，只做机器可核的引理。", size=15.5, color=TEXT, line=1.36, after=10),
        P("代码与报告成对：报告写明程序路径、方法、参数与结果（示例见附录 B2）。", size=15.5, color=TEXT, line=1.36),
    ])
    notes(s, """按批阅意见：代码库单独一页；左侧 code/exp 文件列表（内容区域，无 chrome）+ 浅色主题 VS Code 里的 Lean 4.7 文件；右侧简单说明谁负责。
E 写 code/exp/（109 个 exp-*.py），每个实验配 e-num-*.md 报告；L 写 code/formal/formal-000002.lean（109? 实际 1 个 Lean），对应 stmt:000165 / Lemma 3.2；exp:500000 verified。
不再罗列“110份=109py+1lean、120实验→110 code_path”等批注认为没大用的统计。""")
    return s


def p09_package(prs):
    s = blank(prs, WHITE)
    frame(s, "特点一｜工作区 ④", "论文包 out/package/ —— G（成文）负责", 9, 27,
          "论文、PDF、映射与编译回执放在同一目录；附录与引用从台账生成。")
    img(s, "content_package.png", 0.85, 1.86, w=6.05)
    T(s, 0.85, 3.62, 6.05, 0.58, [P("out/package/：main.tex、main.pdf、MAPPING.json、COMPILE-RECEIPT.json（选中 MAPPING）。", size=14, color=MUTED, line=1.3)])
    T(s, 0.85, 4.32, 6.05, 2.1, [
        P("G 把有签结论写成论文：main.tex / main.pdf（10 页、517 行）；同时出 MAPPING.json（10 行）与编译回执。", size=16.5, color=TEXT, line=1.36, after=8),
        P("附录 A/B 由 statements 与 MAPPING 自动渲染；引用从 literature 台账取（正文 3 条 = 文献台账实际引用 3 条）。", size=16.5, color=TEXT, line=1.36),
    ])
    T(s, 7.25, 1.90, 5.2, 4.5, [
        P("谁写、谁审", size=17, color=BLUE, bold=True),
        P("G（成文）写论文包；H（审稿）只读逐轮审；V 只签证明稿。", size=16.5, color=TEXT, line=1.36, after=12),
        P("论文正文与附录的每一行，都由 MAPPING / statements 指回台账与手稿；谁改了什么会被重新审。", size=16.5, color=TEXT, line=1.36, after=12),
        P("G 的写作稿在 manuscripts/G/000000.md；最终 accepted 状态见 data/documents.json。", size=16.5, color=NAVY, bold=True, line=1.36),
    ])
    notes(s, """按批阅意见：论文包单独一页（out/package/，G 成文负责）。左：out/package 目录的内容区域（裁掉 chrome）：main.pdf、main.tex、MAPPING.json、COMPILE-RECEIPT.json（选中 MAPPING）。右：谁写/谁审，G 写论文包，H 只读审，V 只签证明稿；附录与引用从台账自动生成。
G 的工作稿 manuscripts/G/000000.md；最终 accepted 以 data/documents.json 为准。""")
    return s


def p10_inherit(prs):
    s = blank(prs, WHITE)
    frame(s, "继承功能（单开一页）", "继承：从旧工作区只带走有签的证据", 10, 27,
          "新工作区可继承旧工作区的文献、已签命题与手稿，从有签的结论继续。")
    T(s, 0.85, 1.95, 6.3, 0.36, [P("继承什么", size=19, color=BLUE, bold=True)])
    T(s, 0.85, 2.42, 6.2, 1.9, [
        P("带走：被引用的文献、已签命题对应的手稿与实验代码。", size=16.5, color=TEXT, line=1.36, after=6),
        P("本次 my-research-7 继承 my-research-6：402 statements、21 literature、378 relations、120 experiments、87 dependencies。", size=16.5, color=TEXT, line=1.36),
    ])
    T(s, 0.85, 4.42, 6.3, 0.36, [P("不继承什么", size=19, color=BLUE, bold=True)])
    T(s, 0.85, 4.88, 6.2, 1.7, [
        P("旧 tasks、documents、审稿记录、时钟与运行态从零开始；新一趟重新派活、重新审、重新签。", size=16.5, color=TEXT, line=1.36, after=6),
        P("结果：旧工作区的病态不会被新一趟继承；新工作区从有签的证据出发。", size=16.5, color=NAVY, bold=True, line=1.36),
    ])
    img(s, "crop_light_inherit.png", 7.25, 1.86, w=5.25)
    T(s, 7.25, 4.40, 5.25, 0.58, [P("data/inherit-ledger.json：记录来源 my-research-6 与继承的文件。", size=14, color=MUTED, line=1.3)])
    T(s, 7.25, 4.62, 5.25, 1.6, [
        P("继承由 init --inherit-from 完成；事件流里记 inherit_baseline。", size=15.5, color=TEXT, line=1.35, after=6),
        P("本次继承后：statements 402 → 403（新增 000402）；relations 378；experiments 120；dependencies 94。", size=15.5, color=TEXT, line=1.35),
    ])
    notes(s, """按批阅意见单开一页：继承功能。
- 继承自 my-research-6（上一个已 accepted 的工作区）；继承基线读数来自事件流 inherit_baseline 与 data/inherit-ledger.json：402 statements、21 literature、378 relations、120 experiments、87 dependencies（5 表 1,008 个对象）；tasks=0、documents=0，旧运行态不继承。
- 本轮 my-research-7 继承后新增 000402，statements 到 403；dependencies 到 94；其余沿用。
- 图：浅色 VS Code 打开 data/inherit-ledger.json 顶部：sources → my-research-6 → files（code/exp/exp-*.py 等）。
- 价值：新一趟从有签的证据出发；旧工作区的病态不带过来；继承不是拷贝运行态。""")
    return s


def p11_review(prs):
    s = blank(prs, WHITE)
    frame(s, "特点二｜独立审稿", "独立审稿：谁验谁，验什么；谁审谁，审什么", 11, 27,
          "作者只写；V 验证证明与实验，H 审论文；两组角色与被审者分开。")
    T(s, 0.88, 1.95, 5.7, 0.4, [P("V 验证｜对象：F/B 的证明、E 的实验", size=19.5, color=BLUE, bold=True)])
    T(s, 0.88, 2.50, 5.7, 3.1, [
        P("验哪些方面：每一步推导是否成立；定义、记号与前提条件是否齐全；引用的命题是否成立。", size=16.5, color=TEXT, line=1.38, after=10),
        P("怎么签：3/3 连续成立才发签；签信封绑正文 sha，不绑标题。", size=16.5, color=TEXT, line=1.38, after=10),
        P("发现错误：退回产出方修改；改完重新验证，重新计 3/3。", size=16.5, color=TEXT, line=1.38),
    ])
    T(s, 7.10, 1.95, 5.4, 0.4, [P("H 审稿｜对象：G 的论文", size=19.5, color=BLUE, bold=True)])
    T(s, 7.10, 2.50, 5.4, 3.1, [
        P("审哪些方面：结论与证明是否对齐；引用与正文、台账是否一致；体例与表述是否自洽；有没有把猜想写成定理。", size=16.5, color=TEXT, line=1.38, after=10),
        P("怎么审：只读；每轮意见绑当前正文 sha；作者改完再送审，直到 accepted。", size=16.5, color=TEXT, line=1.38, after=10),
        P("H 不替作者改稿，也不审实验程序。", size=16.5, color=TEXT, line=1.38),
    ])
    hline(s, 5.90)
    T(s, 0.85, 6.05, 11.65, 0.72, [P("作者不能给自己发签；V/H 的判词与任务记录分开保存，任何一轮都可以回查。", size=18.5, color=NAVY, bold=True, line=1.34)])
    notes(s, """按批阅意见重写：写清楚谁负责验谁的产出、验哪些方面，不堆历史记录/细节。
- V 验证：对象 F/B 的证明稿、E 的数值实验；验推导步骤、定义与条件、引用是否成立；3/3 连续成立才发签，签绑正文 sha；发现错误退回产出方修改，改完重新验证。
- H 审稿：对象 G 的论文；审四方面（结论与证明对齐、引用与正文/台账一致、体例与表述自洽、猜想不写成定理）；只读，每轮意见绑当前 main.tex sha，作者改完再送审。
- 历史案例（v-000011、26 轮、28 轮）放在后面的证据页，不在本页糊弄。""")
    return s


def p12_fproof(prs):
    s = blank(prs, WHITE)
    frame(s, "特点二｜证据 ①", "F 的证明稿：打开 md，看“命题”和“证明”", 12, 26,
          "manuscripts/F/f-proof-000018.md：命题写明 (i)(ii)(iii)；证明逐步展开，共 15 步。")
    img(s, "crop_light_F_statement.png", 0.85, 1.82, w=7.55)
    T(s, 0.85, 3.14, 7.55, 0.3, [P("命题：设 n≥3；p(G)、f(n,k)、g(n) 的定义与 (i)(ii)(iii) 三条结论。", size=14, color=MUTED)])
    img(s, "crop_light_F_proof.png", 0.85, 3.60, w=7.55)
    T(s, 0.85, 6.86, 7.55, 0.3, [P("证明：第 1 步记号；第 2–5 步构造 Cay(Z_n,S)，验证 k-正则、连通、无桥。", size=14, color=MUTED)])
    x = 8.95
    T(s, x, 1.84, 3.55, 0.36, [P("这是系统产出的证明稿", size=17, color=BLUE, bold=True)])
    T(s, x, 2.34, 3.55, 4.2, [
        P("f-proof-000018.md：F 产出，V 签 3/3、正文 sha da9f…。", size=15.5, color=TEXT, line=1.36, after=10),
        P("命题 (ii) 补上了“若 𝒢(n,k)≠∅”的条件；旧 000368 在 𝒢=∅ 时 f 未定义，已 abandoned。", size=15.5, color=TEXT, line=1.36, after=10),
        P("另一份 B 载体稿 b-proof-000109（V 3/3、a7bddb8f…）是同一命题的第二条证明路径，MAPPING 的 thm:main 行指它。", size=15.5, color=TEXT, line=1.36, after=10),
        P("完整 15 步证明与依赖表见 P15；手稿全文在 manuscripts/F/ 与 manuscripts/B/。", size=15.5, color=NAVY, bold=True, line=1.36),
    ])
    notes(s, """按批阅意见：F 稿展示“命题+证明”内容，不截稿头参数（正文页用浅色主题 VS Code 的 Markdown 预览）。
- 上图：f-proof-000018.md 的“命题”段：n≥3；G(n,k) 连通无桥 k-正则；p(G)、f(n,k)、g(n) 定义；(i)(ii)(iii) 三条结论。
- 下图：同稿“证明”开头：第 1 步固定记号；第 2–5 步构造 Cay(Z_n,S) 并验证简单/k-正则/连通/无桥。
- 右：F 稿 V 3/3、da9f…；(ii) 补上 G≠∅；旧 000368 abandoned；B 稿 a7bddb8f… 是第二路径。
- 稿头参数（计划、产出者、登记时间、标签、版本等）不在正文页展示；如需查在 manuscript 文件里。""")
    return s


def p16_mapping(prs):
    s = blank(prs, WHITE)
    frame(s, "特点三｜证据 ②", "从论文到证明稿：五步回查", 16, 27,
          "MAPPING 的 thm:main 行把论文、台账、手稿与 V 签接起来；每一步都给出盘上的字段。")
    img(s, "crop_light_mapping.png", 0.85, 1.80, w=7.55)
    T(s, 0.85, 4.48, 7.55, 0.3, [P("out/package/MAPPING.json 第 198–217 行：thm:main 块（VS Code，浅色主题）。", size=14, color=MUTED)])
    img(s, "crop_light_B_top.png", 0.85, 4.92, w=7.55)
    T(s, 0.85, 6.40, 7.55, 0.3, [P("manuscripts/B/b-proof-000109.md：MAPPING 的 proof#2 指向的 B 稿；V 3/3、命题 (i)(ii)(iii)。", size=14, color=MUTED)])
    x = 8.80
    T(s, x, 1.82, 3.7, 0.36, [P("五步回查", size=18, color=BLUE, bold=True)])
    T(s, x, 2.30, 3.7, 4.4, [
        P("① 论文：Theorem 3.5 · thm:main（main.pdf p.6 / main.tex 347–409）", size=15, color=TEXT, line=1.32, after=8),
        P("② MAPPING：thm:main → stmt:000402#p2；evidence_sha256 a7bddb8f…", size=15, color=TEXT, line=1.32, after=8),
        P("③ 台账 / 手稿：statements 000402（pre_theorem）→ manuscripts/B/b-proof-000109.md", size=15, color=TEXT, line=1.32, after=8),
        P("④ V 签：verifications/000402.jsonl 3 行成立；out/vsigns/a7bddb8f….json 3/3", size=15, color=TEXT, line=1.32, after=8),
        P("⑤ 另一份稿：F/f-proof-000018.md（da9f…）也 3/3 成立。", size=15, color=TEXT, line=1.32),
    ])
    notes(s, """特点三证据 2/2：五步回查（浅色主题 VS Code 截图）。
上：out/package/MAPPING.json 第 198–217 行：thm:main → stmt:000402#p2；proof_no 2；file main.tex；reviewed 已签（判决：成立）；evidence_path manuscripts/B/b-proof-000109.md；evidence_sha256 a7bddb8f…。
下：manuscripts/B/b-proof-000109.md 的“命题”（不展开稿头参数）：n≥3、G(n,k)、p(G)、f(n,k)、g(n) 与 (i)(ii)(iii)；V 3/3、a7bddb8f…。
五步：论文→MAPPING→台账/手稿→V 签；另一份 F 稿（da9f…）同为 3/3。
残留：thm:2kgtn mapping 行历史错配、000402 无新 proof_chain 等见 P21 诚实边界。""")
    return s


def p18_logs(prs):
    s = blank(prs, WHITE)
    frame(s, "特点四｜证据 ①", "自动推进留下的记录：sessions/ 与 out/report/", 18, 26,
          "一次启动，主会话连续运行约 9 小时（H 自动审到第 26 轮）；逐事件日志与每轮审稿都留在盘上。")
    img(s, "content_sessions.png", 0.85, 1.86, w=5.7)
    T(s, 0.85, 3.75, 5.7, 0.65, [P("sessions/：主会话 2026-12-17.jsonl（41 MB）+ fix / fix2 / perfect / perfect2 / perfect3，共 6 份。", size=14, color=MUTED, line=1.3)])
    img(s, "content_report.png", 6.85, 1.86, w=5.3)
    T(s, 6.85, 4.08, 5.3, 0.65, [P("out/report/：000000-review.md、h-review-ledger.jsonl 与各时刻 STATUS 报告。", size=14, color=MUTED, line=1.3)])
    T(s, 0.85, 4.55, 5.7, 2.0, [
        P("sessions/：每趟会话的逐事件日志；主会话约 41 MB，另有收口/完美化 5 份。", size=16.5, color=TEXT, line=1.36, after=8),
        P("out/report/：H 的审稿台账、000000-review.md、各时刻 STATUS 报告。", size=16.5, color=TEXT, line=1.36, after=8),
        P("每一趟跑了什么、审到第几轮、当时收工门什么状态，都能重放。", size=16.5, color=NAVY, bold=True, line=1.36),
    ])
    T(s, 6.85, 5.05, 5.3, 1.6, [
        P("H 28 轮、43 行审稿台账、28 条 findings；每条意见绑定当时正文的 sha。", size=16.5, color=TEXT, line=1.36, after=8),
        P("不是只留最终论文：过程记录本身是可回查的证据。", size=16.5, color=NAVY, bold=True, line=1.36),
    ])
    notes(s, """特点四证据 1/2：sessions/ 与 out/report/（只保留文件列表内容，裁掉资源管理器 chrome）。
- sessions/ 6 份：主会话 2026-12-17.jsonl（41.2MB）、-fix、-fix2、-perfect、-perfect2、-perfect3；对应 raw 8h56m40s + B 重试 3 + operator 5 趟收口/完美化。
- out/report/：000000-review.md、ASSET-BASIS.json、h-review-ledger.jsonl、m-verdicts.jsonl、STATUS-20261217-0858/0925/1033/1440…；H 28 轮、43 行台账、28 findings。
- 不是只留最终论文：过程可重放。""")
    return s


def p30_fb(prs):
    s = blank(prs, WHITE)
    frame(s, "附录 B4", "F / B｜证明稿：15 步证明与两份 V 3/3 签稿", 30, 27,
          "F 的 f-proof-000018 与 B 的 b-proof-000109 是同一命题的两条证明路径，均带 V 3/3 签。")
    img(s, "crop_light_F_proof.png", 0.85, 1.80, w=6.3)
    T(s, 0.85, 4.55, 6.3, 0.55, [P("manuscripts/F/f-proof-000018.md：证明第 1–5 步（构造 Cay(Z_n,S)、验证 k-正则/连通/无桥）。", size=14, color=MUTED, line=1.3)])
    img(s, "crop_light_B_top.png", 7.25, 1.80, w=5.2)
    T(s, 7.25, 2.78, 5.2, 0.55, [P("manuscripts/B/b-proof-000109.md：命题 (i)(ii)(iii)，V 3/3、a7bddb8f…。", size=14, color=MUTED, line=1.3)])
    T(s, 7.25, 3.42, 5.2, 3.2, [
        P("F：15 步证明；第 14–15 步与依赖表见本稿后半；依赖 stmt:000059/000002/000006/000204/000063。", size=15.5, color=TEXT, line=1.34, after=10),
        P("B：同一命题的另一条路径，MAPPING 的 thm:main 行指它（stmt:000402#p2）；V 3/3。", size=15.5, color=TEXT, line=1.34, after=10),
        P("两份稿在 manuscripts/F/ 与 manuscripts/B/；正文页的 F 稿展示见 P12。", size=15.5, color=NAVY, bold=True, line=1.34),
    ])
    notes(s, """附录 B4：F/B 证明稿（浅色 VS Code 预览）。
- 左：f-proof-000018.md 证明第 1–5 步；第 14–15 步与依赖表在稿后半（旧截图可查 temp/pptrework/screens/crop_F_bottom.png，或直接开稿）。
- 右：b-proof-000109.md 的命题 (i)(ii)(iii)；V 签 3/3、a7bddb8f…。
- 两份稿是同一命题的两条证明路径；F 稿 V 3/3 da9f…；B 稿被 MAPPING thm:main 行指向（proof_no=2）。""")
    return s


def p32_vl(prs):
    s = blank(prs, WHITE)
    frame(s, "附录 B6", "V / L｜签信封与 Lean 4.7 文件", 32, 27,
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


def p01(prs):
    s = blank(prs, WHITE)
    T(s, 0.88, 0.78, 11.0, 0.36, [P("AGENTFLOW  ·  数学研究多智能体协作系统", size=16, color=BLUE, bold=True, spc=0.8)])
    T(s, 0.84, 1.52, 11.9, 0.86, [P("把 Vibe Mathing", size=44, color=NAVY, bold=True, line=1.08)])
    T(s, 0.84, 2.36, 11.9, 0.86, [P("做成可审计的科研流程", size=44, color=NAVY, bold=True, line=1.08)])
    rect(s, 0.88, 3.55, 2.8, 0.045, fill=BLUE)
    T(s, 0.86, 3.76, 11.9, 0.46, [P("四个核心优势  ·  真实数学产出与工作区证据", size=24, color=BLUE, bold=True)])
    T(s, 0.86, 4.42, 11.8, 0.4, [P("从问题诊断、系统机制，到主定理的 15 步证明与回查链；古法对照见附录 A1–A4。", size=18, color=TEXT)])
    T(s, 0.86, 5.62, 7.6, 0.4, [P("汇报人：于家祺", size=20, color=NAVY, bold=True)])
    T(s, 0.86, 6.12, 9.6, 0.36, [P("项目仓库：https://github.com/yujake/Incubator", size=17, color=BLUE)])
    T(s, 0.86, 6.62, 11.5, 0.3, [P("2026.12", size=15, color=MUTED)])
    notes(s, """开场：这份 PPT 按四个核心优势组织：工作区干净、独立审稿、逻辑链自包含、全流程自动。正文用完整的论述说明每个优势是什么、怎么做、为什么重要，并用真实数学产出（主定理 15 步证明、F/B 证明稿、论文页）作为证据。
古法 AI4Math 的证据截图统一移到最后的附录 A1–A4，不再喧宾夺主。""")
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
古法 AI4Math 证据截图统一放附录 A1–A4。""")
    return s


def p03(prs):
    s = blank(prs, WHITE)
    frame(s, "问题诊断", "为什么通用 agent 做数学研究，容易越做越乱", 3, 28,
          "古法并不缺模型能力；缺的是把研究过程组织起来的制度。")
    blocks = [
        ("产出与自审同源", "同一个通用 agent 写证明、改论文，再自己写一份“审稿意见”。所谓“修好了”，常常只是改了措辞；旧稿修 10 处又引入 3 个新的致命问题。"),
        ("文件与版本失控", "分析文档、脚本与多套稿子混放；没有统一台账与 sha 绑定，改到哪一版说不清。"),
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
    T(s, 0.85, 6.82, 11.65, 0.28, [P("旧法现场截图与逐字引文统一见附录 A1–A4。", size=14, color=MUTED)])
    notes(s, """背景只讲一页，不放旧法截图（截图全部移到附录）：
1) 产出与自审同源：S14 旧法里部分修复只是改措辞；修 10 处又引入 3 个新致命问题（附录 A2）。
2) 文件与版本失控：analysis 26 文件/0 子目录；终稿 22:39 晚于最后审稿 22:07（附录 A1–A2）。
3) 用户成为最后校验器：方法指引自述“直到用户明确指出才全文替换”（附录 A4）。
结果：读者无法判断哪一版被谁审过；所谓“完全理论证明”可能建立在未定义对象上（附录 A3 的假 rank 例子）。""")
    return s


def p13(prs):
    s = blank(prs, WHITE)
    frame(s, "特点二｜证据 ②", "从被拦到放行：H 的 28 轮与 documents accepted", 13, 27,
          "V 改判让旧表述撤回；H 不放行，直到改述版写回才 accepted。")
    img(s, "crop_light_docs.png", 0.85, 1.78, w=8.15)
    T(s, 0.85, 3.30, 8.15, 0.3, [P("data/documents.json 第 121–127 行：accepted · 28 轮 · 成立 · agent-H · reviewed sha f24375cc…（= main.tex）", size=14, color=MUTED)])
    steps = [
        ("01", "V 判有毛病，旧表述撤回", "01:51 v-000011 指出 (ii) 在 𝒢=∅ 时 f 未定义；000368 以 math_error 撤回（defect_ref=v-000011）。"),
        ("02", "H 连续 26 轮只接受保守版", "主定理降为猜想、8 页、MAPPING 9 条；08:52 收工门被 acceptance 与 v_sign_obligations 两个 blocker 拦下（exit 5）。"),
        ("03", "改述版与两份 V 签", "02:34 F 改述稿 V 3/3（da9f…）；10:16 登记 stmt:000402；10:23 B 载体稿 V 3/3（a7bddb8f…）。"),
        ("04", "G 写回，H 第 28 轮 accepted", "10 页、15 步证明、MAPPING 10 条；H 第 27 轮 2 条体例 warning → G 修 → 第 28 轮 15:32 成立。"),
    ]
    ys = [4.02, 4.62, 5.22, 5.82]
    for (num, head, body), y in zip(steps, ys):
        T(s, 0.90, y - 0.03, 0.48, 0.3, [P(num, size=15, color=BLUE, bold=True)])
        T(s, 1.42, y - 0.04, 3.5, 0.3, [P(head, size=16.5, color=NAVY, bold=True)])
        T(s, 5.05, y - 0.05, 7.45, 0.54, [P(body, size=15.0, color=TEXT, line=1.28)])
    T(s, 0.88, 6.55, 11.65, 0.5, [P("如实说：H 留了 5 条 wontfix；15:39 review.report（round 29）仍因 G10 格式门 rejected（8 条历史 finding 缺 line 字段）——见 P21。", size=14, color=MUTED, line=1.3)])
    notes(s, """特点二证据 2/2：从拦下到放行。
右图：VS Code 打开 data/documents.json 第 121–127 行：status accepted、review_rounds 28、review_verdict 成立、reviewed_at 15:32:40、reviewed_by agent-H、reviewed_paper_sha256 f24375cc…、path out/package/main.tex；reviewer_task t-000325，created_by agent-G-G1。
时间线：V 01:49:53 成立 → 01:51:09 有毛病（defect_step=11、scope=statement）→ 000368 07:34 abandoned math_error defect_ref v-000011；H 26 轮只接受降级版（8 页/9 mapping）；08:52 closing can_close=false（acceptance blocked_pending_fix + v_sign_obligations）exit5。
02:34 F 改述稿 f-proof-000018 V 3/3 da9f…；10:16:36 stmt:000402；10:22–10:23 B 载体稿 b-proof-000109 V 3/3 a7bddb8f…；G 写回 10 页/15 步/10 mapping；H27 两条体例 warning（000026 fixed、000027 wontfix）；H28 15:32:41 成立。
如实：documents accepted/28，但 15:39 review.report（round29）仍 rejected/G10（8 条历史 finding line=null）；5 条 wontfix。P21 披露。""")
    return s


def p14(prs):
    s = blank(prs, WHITE)
    frame(s, "特点三｜逻辑链自包含", "每条结论都能回到原稿与 V 签", 14, 27,
          "定理 → 台账 → 手稿 → 正文 sha → V 签，每一跳都有落点。")
    T(s, 0.88, 1.98, 11.6, 4.4, [
        P("论文中每个定理、引理、定义在 MAPPING.json 有一行：label → stmt 号#pN → 手稿路径 → 正文 sha → V 判词；附录 A/B 由 MAPPING 与 statements 自动渲染，不手抄。", size=17.5, color=TEXT, line=1.4, after=12),
        P("本次主定理的链：Theorem 3.5（thm:main）→ stmt:000402#p2 → manuscripts/B/b-proof-000109.md → a7bddb8f… → V 3/3 成立；10 页正文写出 15 步证明，旧 000368 已 abandoned。", size=17.5, color=TEXT, line=1.4, after=12),
        P("引用同样自包含：正文 \\cite 3 条 = \\bibitem 3 条 = 台账实际引用 3 条；literature 21 条全部 processed；没有未登记的外部引用。", size=17.5, color=TEXT, line=1.4, after=12),
        P("对比旧法：投影 P5 的计数主定理核心依赖 “Companion (in preparation)”；S14 的定理依据只在文末 4 条参考文献里（附录 A1–A3）。", size=17.5, color=TEXT, line=1.4),
    ])
    T(s, 0.85, 6.48, 11.65, 0.36, [P("下面两页：正文里的主定理与 15 步证明（P15）；手稿与 MAPPING 的五步回查（P16）。", size=15, color=MUTED)])
    notes(s, """特点三结论页：完整论述逻辑链自包含。
MAPPING 10 行：4 definitions + prop:lower(000064) + lem:nbhd(000165) + lem:cover(000171) + thm:2kgtn(000204) + thm:main(000402) + exp:500000（Lean Lemma 3.2）。
thm:main → stmt:000402#p2 → B/b-proof-000109.md → a7bddb8f… → V 3/3 成立；另有 proof#1 F/f-proof-000018.md（da9f…）同为 V 3/3。
论文 10 页/517 行；thm:main 15 步证明（main.tex 347–409）；附录 A/B 由 doc.write_mapping/render_proof_manuscripts 渲染；MAINPROOF-TBC=0。
引用：正文 \\cite 3 = \\bibitem 3 = 实际用 literature 3 条（000000/1/2）；literature 21 条全部 processed（20 条 DOI）；无 URL/未登记外部引用。依赖 94 条、C 报告 9 份。
旧法：投影 P5 依赖 in-preparation companion；P1a 旧稿 Theorem 1.2 从未证明后改 quoted；S14 45 页/2875 行，定理依据只在文末参考文献。""")
    return s


def p15(prs):
    s = blank(prs, WHITE)
    frame(s, "特点三｜证据 ①", "论文里的数学：Theorem 3.5 与 15 步证明", 15, 27,
          "第 6 页：主定理陈述与证明（节选）；第 9 页：附录 B 自动列出手稿来源。")
    img(s, "crop_p6_theorem.png", 0.85, 1.82, w=6.35)
    T(s, 0.85, 6.78, 6.35, 0.3, [P("main.pdf p.6：Theorem 3.5 与证明（节选：陈述 + 第 1–8 步）", size=14, color=MUTED)])
    x = 7.55
    T(s, x, 1.82, 4.95, 0.38, [P("Theorem 3.5（thm:main ← stmt:000402）", size=17, color=BLUE, bold=True)])
    T(s, x, 2.28, 4.95, 3.7, [
        P("主定理：阈值 p(G)=3 恰为 k>n/2；并给出 g(n)=n/2+1（偶 n≥4）、2⌈(n+1)/4⌉（奇 n≥5）、g(3)=2。", size=16.5, color=TEXT, line=1.38, after=12),
        P("证明 15 步分三段：构造（2–6）→ 上下界与刻画（7–11）→ g(n)（12–15）。", size=16.5, color=TEXT, line=1.38, after=12),
        P("旧表述 (ii) 在 𝒢=∅ 时 f 未定义，已撤回；改述版补上 𝒢≠∅，才是现在印出的 Theorem 3.5。", size=16.5, color=TEXT, line=1.38, after=12),
        P("论文附录 B（p.9）自动生成：Theorem 3.5 → stmt:000402#p2 → manuscripts/B/b-proof-000109.md；附录 A 由 MAPPING 渲染。", size=16.5, color=TEXT, line=1.38),
    ])
    notes(s, """特点三证据 1/2：论文里的数学（poppler 160dpi 渲染 main.pdf 后裁剪放大）。
左：main.pdf 第 6 页，Theorem 3.5 的完整陈述 + Proof 第 1–8 步（节选；完整 15 步到第 7 页）。
右：摘要式要点（阈值 k>n/2；g(n) 闭式）；并说明旧表述的定义缺口与改述版补上的条件；下：main.pdf 第 9 页 Appendix B Proof manuscripts，Theorem 3.5 → stmt:000402#p2 → manuscripts/B/b-proof-000109.md；上方还列 Prop 3.1→000064#p3、Lemma 3.2→000165、Lemma 3.3→000171、Theorem 3.4→000204#p4。
论文 10 页 517 行；thm:main 15 步证明（main.tex 347–409）；COMPILE-RECEIPT tex_sha=f24375cc…=documents reviewed sha。""")
    return s


def p17(prs):
    s = blank(prs, WHITE)
    frame(s, "特点四｜全流程自动", "把人的角色从“逐轮指挥”改成“定方向与验收”", 17, 27,
          "给方向与预算，M 主控按权限边派活，角色按时钟与收件箱衔接，直到收工门或预算停。")
    T(s, 0.88, 1.98, 11.6, 4.5, [
        P("本次 raw 一趟从 00:01 运行到 08:58，连续 8 小时 57 分：159 步、1,810 次模型调用；H 自动审到第 26 轮；期间只有 3 次业主插话，最长 5 小时 45 分没有用户输入。", size=17.5, color=TEXT, line=1.4, after=12),
        P("自动停机制存在：旧会话 lp-ball 用 72 字方向、约 1.5 小时花完 $5 预算自动停；本次完美工作区预算未耗尽（$7.62 / $20），收工门是最后一道闸。", size=17.5, color=TEXT, line=1.4, after=12),
        P("如实说边界：raw 以 final_refused 结束（exit 5）；之后 5 趟收口/完美化是 operator 会话，由产品修复与手工收口完成；没有任何一趟 M 的 final 被接受。全自动收官还没有做到。", size=17.5, color=TEXT, line=1.4, after=12),
        P("所以能准确地说：给方向，能连续自主跑数小时；还不能说：本次无人值守全自动收官。", size=18, color=NAVY, bold=True, line=1.38),
    ])
    notes(s, """特点四结论页：完整论述“全流程自动”与边界。
能做到：raw 00:01:35–08:58:15 = 8h56m40s；159 步；1,810 calls；$5.554081；H 1–26 轮；V 2 新签；90 条 clock 触发 + 52 条 tier 义务；63 条真实派活；最长无用户输入 5h45m；最后插话后仍自主 2h36m。旧会话 lp-ball-5/7：72 字方向、~1.5h、$5 花光、自动 budget 停（0 插话）。
不能夸大：3 次业主插话（05:47/05:52/06:21）；raw final_refused exit5；之后 5 趟 operator 会话（fix/fix2/perfect/perfect2/perfect3）+ 3 趟 B 重试；没有任何 M 的 final 被接受；全天 15h43m、2,275 calls、$7.61561/$20（38.08%），预算未耗尽；完美工作区由 stop_file 冻结后导出。""")
    return s


def p19(prs):
    s = blank(prs, WHITE)
    frame(s, "特点四｜证据 ②", "边界：能连续跑，但还不是无人值守收官", 19, 27)
    line(s, 6.72, 1.92, 6.72, 5.92, color=RULE, width=1.0)
    T(s, 0.90, 1.88, 5.4, 0.38, [P("已经实测能做到", size=21, color=NAVY, bold=True)])
    T(s, 0.90, 2.44, 5.45, 3.3, [
        P("给一个研究方向后，M 自动派活与等待：raw 一趟连续 8h57m、1,810 次模型调用，H 自动审到第 26 轮。", size=16.5, color=TEXT, line=1.36, after=10),
        P("中途不要求逐步指令：最长 5 小时 45 分没有用户输入；最后一次插话后又自主跑了 2 小时 36 分。", size=16.5, color=TEXT, line=1.36, after=10),
        P("停机制存在：旧会话给 72 字方向、约 1.5 小时花完 $5，自动按预算停止。", size=16.5, color=TEXT, line=1.36),
    ])
    T(s, 7.05, 1.88, 5.4, 0.38, [P("还没做到 / 不能夸大", size=21, color=NAVY, bold=True)])
    T(s, 7.05, 2.44, 5.45, 3.5, [
        P("raw 期间仍有 3 次人工插话（05:47 / 05:52 / 06:21）：改方案、要求只留一个写者、要求降级收口。", size=16.5, color=TEXT, line=1.36, after=10),
        P("raw 以 final_refused 结束（exit 5）；之后 5 趟收口/完美化是 operator 会话，产品修复也由 operator 完成。", size=16.5, color=TEXT, line=1.36, after=10),
        P("没有任何一趟 M 的 final 被接受；本次预算未耗尽（$7.62 / $20），完美工作区由 stop_file 冻结后导出。", size=16.5, color=TEXT, line=1.36),
    ])
    T(s, 0.85, 6.22, 11.65, 0.48, [P("准确的表述：给方向能连续自主跑数小时；全自动收官还没有做到。", size=19.5, color=BLUE, bold=True)])
    notes(s, """特点四证据 2/2：边界，先讲右栏。
已做到：raw 8h56m40s；159 步；1,810 calls；$5.554081；H 1–26 轮；V 2 新签；90 条 clock + 52 条 tier 义务；63 条真实派活；最长无用户输入 5h45m；最后插话后仍自主 2h36m。旧会话 lp-ball-5/7：72 字方向、~1.5h、$5 花光、自动 budget 停。
未做到：3 次业主插话；raw final_refused exit5；之后 5 趟 operator 会话 + 3 趟 B 重试；没有任何 M 的 final 被接受；全天 15h43m、2,275 calls、$7.61561/$20（38.08%）；fix2/perfect3 由 stop_file 冻结。
准确口径：给方向后能连续自主跑数小时；不能称“全自动无人值守收官”。""")
    return s


def p20(prs):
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
    T(s, 0.85, 6.72, 11.65, 0.28, [P("局限：主定理是 V 签的文本证明（pre_theorem），非 Lean；完美收口有 operator 参与；详见 P21。", size=14, color=MUTED)])
    notes(s, """总结页：把四个优势串成完整论证（闭环）。
档案（工作区干净）→ 审查（独立审稿）→ 成文（逻辑链自包含）→ 推进（全流程自动）。四者缺一不可：没有档案，审稿与证明无处挂靠；没有独立审稿，档案只是漂亮草稿；没有自包含链，论文无法从档案生成；没有自动推进，闭环只能靠人盯。
本次结果：10 页论文、Theorem 3.5 + 15 步证明、H 28 轮 accepted、documents accepted、closing 7 pass+1na exit0。
局限：pre_theorem 非 Lean；完美收口有 operator 参与；G10 等见 P21。""")
    return s


def p21(prs):
    s = blank(prs, WHITE)
    frame(s, "诚实边界", "哪些成立，哪些还没做到", 21, 30,
          "这套系统不能保证零错误；它让错误被拦住、记录、改述修复，最后能复算。未做到的事同样列出。")
    line(s, 6.72, 1.98, 6.72, 6.86, color=RULE, width=1.0)
    T(s, 0.90, 1.94, 5.4, 0.36, [P("成立（有盘上证据）", size=20, color=NAVY, bold=True)])
    T(s, 0.90, 2.44, 5.45, 4.35, [
        P("✓  工作区分类干净：文献库、各角色手稿、代码库各有固定落点（P06–P09）。", size=15, color=TEXT, line=1.3, after=6),
        P("✓  V 真拦下定义缺口：同一份稿先判成立、后判有毛病；旧表述撤回（P11–P13）。", size=15, color=TEXT, line=1.3, after=6),
        P("✓  H 26 轮拒放行，改述版写回后第 28 轮 accepted；documents accepted，reviewed sha = 现行 main.tex（P13）。", size=15, color=TEXT, line=1.3, after=6),
        P("✓  收工门 pass：7 pass + 1 na（literature_pending）、0 fail / 0 unknown、exit 0；retire 干净、程序已停。", size=15, color=TEXT, line=1.3, after=6),
        P("✓  论文、MAPPING、附录、台账一致：thm:main → 000402#p2 → b-proof-000109 → a7bddb8f → V 3/3（P15–P16）。", size=15, color=TEXT, line=1.3),
    ])
    T(s, 7.05, 1.94, 5.4, 0.36, [P("受限 / 未做到", size=20, color=NAVY, bold=True)])
    T(s, 7.05, 2.44, 5.45, 4.35, [
        P("!  不是 8/8：1 格 na（literature_pending）不计入分母，也不是“判过”。", size=14.5, color=TEXT, line=1.26, after=5),
        P("!  主定理是 V 3/3 的文本证明 pre_theorem，不是 Lean 机核；Lean 4.7 只机核 Lemma 3.2。", size=14.5, color=TEXT, line=1.26, after=5),
        P("!  不是单趟全自动：raw exit 5、3 次插话、5 趟 operator 收口 + 产品修复 + 两处手工台账 repair。", size=14.5, color=TEXT, line=1.26, after=5),
        P("!  审校口径冲突：documents accepted/28，但 15:39 review.report（round 29）仍 rejected——G10 格式门（8 条历史 finding 缺 line 字段）。", size=14.5, color=TEXT, line=1.26, after=5),
        P("!  MAPPING 残留：thm:2kgtn 行 evidence_sha 仍指旧路径（干净链用 statements 000204 #p4 d8082496）；000402 无新 proof_chain；000061 自环仍在。", size=14.5, color=TEXT, line=1.26, after=5),
        P("!  《投影度量论》有内部 AI 审稿、无外部独立评审；旧法“用户守盘/纠正”多为文档自述（0 原始对话）。", size=14.5, color=TEXT, line=1.26),
    ])
    notes(s, """诚实边界：先念右栏，再念左栏。
右栏：7 pass + 1 na 非 8/8；主定理 pre_theorem 非 Lean（仅 Lemma 3.2 机核）；非单趟全自动（raw exit5、3 次插话、5 趟 operator 收口、产品修复与两处手工 repair）；documents accepted/28 vs review.report round29 rejected（G10：8 条历史 finding line=null）；MAPPING thm:2kgtn 历史错配（1e704d9e→b-proof-000038；干净链 000204 #p4 d8082496）；000402 无新 proof_chain；000061 自环；投影度量论仅内部 AI 审稿无外部评审；旧法用户纠正仅文档自述、0 原始对话。
左栏：分类干净与可核性；V/H 真拦截；000402 写回 H28 accepted；closing pass；五步回查。""")
    return s


def p22(prs):
    s = blank(prs, WHITE)
    T(s, 0.88, 0.82, 9.0, 0.36, [P("QUESTIONS & DISCUSSION", size=15, color=BLUE, bold=True, spc=0.8)])
    T(s, 0.84, 1.48, 10.5, 0.9, [P("Thank you", size=50, color=NAVY, bold=True, line=1.05)])
    T(s, 0.86, 2.58, 10.0, 0.46, [P("四个优势，一条闭环", size=24, color=BLUE, bold=True)])
    rect(s, 0.88, 3.22, 2.8, 0.045, fill=BLUE)
    T(s, 0.86, 3.44, 11.0, 0.42, [P("工作区干净  ·  独立审稿  ·  逻辑链自包含  ·  全流程自动", size=19, color=TEXT)])
    T(s, 0.86, 5.25, 7.0, 0.4, [P("汇报人：于家祺", size=19, color=NAVY, bold=True)])
    T(s, 0.86, 5.75, 9.6, 0.4, [P("项目仓库：https://github.com/yujake/Incubator", size=17, color=BLUE)])
    T(s, 0.86, 6.48, 11.5, 0.6, [P("证据截图来自真实工作区与 main.pdf；旧法 AI4Math 现场见附录 A1–A4；各角色产出示例见附录 B1–B7。", size=14, color=MUTED, line=1.3)])
    T(s, 11.35, 7.13, 1.15, 0.24, [P("22 / 33", size=14, color=MUTED2, align="right")])
    notes(s, """收尾：四个优势合起来是“档案→审查→成文→推进”的闭环；正文展示了主定理 15 步证明、F/B 证明稿与 MAPPING 回查链；古法现场证据在附录 A1–A4；未做到的事列在 P21。""")
    return s


def p23(prs):
    s = blank(prs, WHITE)
    frame(s, "附录 A1 · 古法证据", "S14 工作区：analysis 与 paper 的文件现场", 23, 27,
          "附加页：旧法工作区截图，用于对照“文件散落、版本难辨”；正文不再展开。")
    w1, _ = img(s, "crop_s14_analysis.png", 0.85, 1.92, w=5.15)
    w2, _ = img(s, "crop_s14_paper.png", 6.65, 1.92, w=5.15)
    T(s, 0.85, 6.55, w1, 0.5, [P("S14_renumbering_20260730/analysis/：26 个文件平铺、0 个子目录；md 与 py 混放，没有入口。", size=14, color=MUTED, line=1.3)])
    T(s, 6.65, 6.32, w2, 0.62, [P("S14_renumbering_20260730/paper/：main_paper_final、refactored、path_A、path_B 多套稿并存。", size=14, color=MUTED, line=1.3)])
    notes(s, """附录 A1：旧法现场 1/2。两张裁剪后的 Windows Explorer 截图（原始窗口 2538×1504）。
左：S14 analysis 26 文件平铺/0 子目录（22 md + 4 py，396KB/7,904 行）；无 README/INDEX；7 个计划产物缺 5；archive 空。
右：S14 paper 目录同时有 main_paper_final（27 页 PDF）、refactored/（45 页终稿）、path_A_lambda_competition.tex、path_B_renumbering.tex、comparison.md、README.md；哪个是终稿要读多份文档。""")
    return s


def p24(prs):
    s = blank(prs, WHITE)
    frame(s, "附录 A2 · 古法证据", "S14 审稿现场：修完，又引入新的致命问题", 24, 27,
          "附加页：VS Code 打开 review/final_recheck.md 的 Markdown 预览，搜索高亮“新的致命问题”。")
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


def p25(prs):
    s = blank(prs, WHITE)
    frame(s, "附录 A3 · 古法证据", "《投影度量论》：假 rank 断言与自审背书", 25, 27,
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


def p26(prs):
    s = blank(prs, WHITE)
    frame(s, "附录 A4 · 古法证据", "用户成了最后一道校验器：直到明确指出，才改", 26, 27,
          "附加页：旧法方法指引的原话——很多问题直到用户点名才改；引文属文档自述，无原始对话记录。")
    img(s, "crop_guide.png", 0.85, 1.86, w=8.75)
    T(s, 0.85, 4.50, 8.75, 0.62, [P("S14《Claude 数学研究方法指引》12.4：“入度猜想被证明后，论文中多处仍残留‘入度猜想’的旧名。直到用户明确指出才全文替换为‘入度定理’。”", size=14, color=MUTED, line=1.3)])
    x = 9.85
    T(s, x, 1.88, 2.65, 4.6, [
        P("旧法里的用户", size=17, color=BLUE, bold=True),
        P("要不断发现问题、下指令纠正；方向偏了也往往靠用户拉回。研究越久，盯盘越久。", size=15, color=TEXT, line=1.34, after=12),
        P("文献与界面规范里写“用户明确否定后才改”的规矩，反过来也说明：默认的修复并不可靠。", size=15, color=TEXT, line=1.34, after=12),
        P("这正是我们把“审稿”与“验证”做成系统角色的原因——不让用户当最后一道校验器。", size=15, color=TEXT, line=1.34),
    ])
    notes(s, """附录 A4：旧法方法指引（VS Code Markdown 预览截图裁剪）。
12.4 猜想→定理的命名更新：“入度猜想被证明后，论文中多处仍残留‘入度猜想’的旧名。直到用户明确指出才全文替换为‘入度定理’。”
这类“用户纠正”的内容全部来自文档自述（全语料 0 个原始对话/session 文件）；PPT 里标注（自述），不当作唯一证据。
结论：这正是我们把 V/H 做成独立角色的原因——不让用户当最后一道校验器。""")
    return s




def p27(prs):
    s = blank(prs, WHITE)
    frame(s, "附录 B1", "A｜文献检索：一个文献号，一个完整目录", 27, 27,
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


def p28(prs):
    s = blank(prs, WHITE)
    frame(s, "附录 B2", "E｜数值实验：程序与报告成对，结果可复现", 28, 27,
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


def p29(prs):
    s = blank(prs, WHITE)
    frame(s, "附录 B3", "C / D｜分析报告与研究手稿：先定位缺陷，再写修复路线", 29, 25,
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


def p31(prs):
    s = blank(prs, WHITE)
    frame(s, "附录 B5", "G / H｜成文与审稿：从 27 轮修改到第 28 轮 accepted", 31, 25,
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
- 最终 accepted 以 data/documents.json 为准（P13 有截图）：review_rounds=28、review_verdict=成立；review.report round29 的 G10 残留见 P21。""")
    return s


def p33(prs):
    s = blank(prs, WHITE)
    frame(s, "附录 B7", "M 主控：把研究方向拆成派活、等待、收口", 33, 27,
          "M 的产出不只是一段总结：名册记录派给谁、做什么、task_id；日志保留每一步与花费。")
    img(s, "crop_light_M_roster.png", 0.85, 1.80, w=6.8)
    T(s, 0.85, 3.98, 6.8, 0.55, [P("out/roster/t-000001-index.jsonl：G1/C1/G1/B1/G1… 逐条 bind 的派活名册（brief / role / task_id）。", size=14, color=MUTED, line=1.3)])
    T(s, 0.85, 4.72, 6.8, 1.8, [
        P("名册覆盖整趟调度：成文 G1→t-000054、证明链核查 C1→t-000055、无签稿处置 B1→t-000074、缺陷修复 D1→t-000124；后续派活与 retire 也记在同一份索引里。", size=16, color=TEXT, line=1.36, after=8),
        P("另有 out/tasks/ 62 份任务回执、out/secretary/ 63 份收发件、sessions/ 6 份会话日志、out/report/ 16 份审稿与状态报告。", size=16, color=TEXT, line=1.36),
    ])
    T(s, 7.95, 1.85, 4.45, 4.5, [
        P("M 的其他落点", size=16.5, color=BLUE, bold=True),
        P("sessions/：6 份逐事件日志；out/report/：审稿台账与各时刻 STATUS 报告；out/tasks/：任务回执；out/secretary/：收发件。", size=14.5, color=TEXT, line=1.34, after=12),
        P("收工门：7 pass + 1 na（literature_pending）、0 fail / 0 unknown → pass exit 0；can_close=True、retire 干净、程序已停。", size=14.5, color=TEXT, line=1.34, after=12),
        P("角色产出示例到此：A 文献 · B/F 证明 · C 分析 · D 研究 · E 实验 · G 成文 · H 审稿 · V 验证 · L 形式化 · M 主控。", size=14.5, color=NAVY, bold=True, line=1.34),
    ])
    notes(s, """附录 B7：角色 M（主控）的产出。
- 左：out/roster/t-000001-index.jsonl（word wrap）前若干行：M 的 bind 记录——G1→t-000054（成文：把已签承重结论写成论文包）、C1→t-000055（proof_chain）、B1→t-000074（处置 4 条无签命题与 6 份 B 族无签稿）、D1→t-000124（修复义务 t-000106）等，逐条含 role、task_id、owner、brief。
- 右：M 的其他落点：out/tasks 62、out/secretary 63、sessions 6、out/report 16；收工门 7 pass+1na exit0、retire 干净、programs 已停。
- 至此各角色产出均有展示：A（B1）、B/F（B4、P12/P16）、C/D（B3）、E（B2）、G/H（B5）、V/L（B6）、M（B7）。""")
    return s



BUILDERS = [p01, p02, p03, p04_roles, p05_evidence, p06_library, p07_manuscripts, p08_code, p09_package, p10_inherit,
            p11_review, p12_fproof, p13, p14, p15, p16_mapping, p17, p18_logs, p19, p20, p21, p22,
            p23, p24, p25, p26, p27, p28, p29, p30_fb, p31, p32_vl, p33]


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
