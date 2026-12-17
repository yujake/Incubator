# -*- coding: utf-8 -*-
"""v10 — clean, screenshot-led deck (21 slides), styled after From_Finite_to_Infinite.pptx.

Rules applied: all text >= 14 pt; minimal rectangles (no cards); screenshots of Explorer folders and
real file contents carry the evidence; body text is plain and concise.
Build: python -B build_v10.py [--final]
"""
from __future__ import annotations

import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from deck_lib import *  # noqa: F401,F403
from PIL import Image as PILImage

BASE = pathlib.Path(r"D:\Incubator")
SCR = HERE / "screens"
OUT = BASE / "agentflow_系统功能与核心优势_对比实证.pptx"
DRAFT = HERE / "draft_v10.pptx"
TOTAL = 21

NAVY = "1B2A4A"
BLUE = "2E5AAC"
BLUE2 = "4A73C4"
TEXT = "2F3A48"
MUTED = "6A7385"
MUTED2 = "8B93A1"
RULE = "D9DEE8"
WHITE = "FFFFFF"
TINT = "F5F8FC"
FONTX = "Microsoft YaHei"


def P(t, size=17, color=TEXT, bold=False, italic=False, line=1.32, after=0, font=None,
      align="left", spc=None, before=None):
    d = {"text": t, "size": size, "color": color, "bold": bold, "italic": italic,
         "line": line, "after": after, "align": align}
    if font:
        d["font"] = font
    if spc is not None:
        d["spc"] = spc
    if before is not None:
        d["before"] = before
    return d


def T(s, x, y, w, h, paras, anchor="top"):
    if isinstance(paras, (str, dict)):
        paras = [paras]
    if isinstance(paras, str):
        paras = [P(paras)]
    return textbox(s, x, y, w, h, paras, anchor=anchor)


def frame(s, kicker, title, page, title_size=28.0, lede=None):
    T(s, 0.85, 0.46, 10.6, 0.68, [P(title, size=title_size, color=NAVY, bold=True, line=1.05)])
    T(s, 10.55, 0.60, 1.95, 0.32, [P(kicker, size=14, color=BLUE, bold=True, align="right")])
    line(s, 0.85, 1.22, 12.50, 1.22, color=RULE, width=1.1)
    T(s, 0.85, 7.13, 7.0, 0.24, [P("agentflow  ·  核心特点与真实证据", size=14, color=MUTED2)])
    T(s, 11.35, 7.13, 1.15, 0.24, [P("%02d / %02d" % (page, TOTAL), size=14, color=MUTED2, align="right")])
    if lede:
        T(s, 0.85, 1.42, 11.65, 0.48, [P(lede, size=18, color=TEXT, line=1.3)])


def img(s, name, x, y, w=None, h=None, border=True):
    path = SCR / name
    if w is not None and h is None:
        with PILImage.open(path) as im:
            iw, ih = im.size
        h = w * ih / iw
    if h is not None and w is None:
        with PILImage.open(path) as im:
            iw, ih = im.size
        w = h * iw / ih
    picture(s, path, x, y, w=w, h=h)
    if border:
        rrect(s, x - 0.015, y - 0.015, w + 0.03, h + 0.03, fill=None, line=RULE, lw=0.8, r=0.01)
    return w, h


def hline(s, y, x1=0.85, x2=12.5, color=RULE, width=0.9):
    line(s, x1, y, x2, y, color=color, width=width)


def numline(s, y, n, title, body, nsize=22, tsize=19, bsize=17, x=0.85, w=11.6):
    """numbered plain entry: blue numeral + bold title (inline) + body below."""
    T(s, x, y, 0.55, 0.45, [P(n, size=nsize, color=BLUE, bold=True, line=1.05)])
    T(s, x + 0.55, y - 0.02, w - 0.55, 0.38, [P(title, size=tsize, color=NAVY, bold=True, line=1.2)])
    if body:
        T(s, x + 0.55, y + 0.38, w - 0.55, 0.64, body if isinstance(body, list) else [P(body, size=bsize, color=TEXT, line=1.32)])


# ============================================================ 01 cover
def s01(prs):
    s = blank(prs, WHITE)
    T(s, 0.88, 0.78, 11.0, 0.36, [P("AGENTFLOW  ·  数学研究多智能体协作系统", size=16, color=BLUE, bold=True, spc=0.8)])
    T(s, 0.84, 1.52, 11.9, 0.86, [P("把 Vibe Mathing", size=44, color=NAVY, bold=True, line=1.08)])
    T(s, 0.84, 2.36, 11.9, 0.86, [P("做成可审计的科研流程", size=44, color=NAVY, bold=True, line=1.08)])
    rect(s, 0.88, 3.55, 2.8, 0.045, fill=BLUE)
    T(s, 0.86, 3.76, 11.7, 0.46, [P("四个核心特点  ·  真实工作区与文件内容证据", size=24, color=BLUE, bold=True)])
    T(s, 0.86, 4.42, 11.8, 0.4, [P("古法 AI4Math 对照：S14 图论论文工作区  ·  《投影度量论》", size=18, color=TEXT)])
    T(s, 0.86, 5.62, 7.6, 0.4, [P("汇报人：于家祺", size=20, color=NAVY, bold=True)])
    T(s, 0.86, 6.12, 9.6, 0.36, [P("项目仓库：https://github.com/yujake/Incubator", size=17, color=BLUE)])
    T(s, 0.86, 6.62, 11.0, 0.3, [P("2026.12  ·  截图取自盘上真实文件  ·  逐条报告见 temp/pptrework/evidence/", size=15, color=MUTED)])
    notes(s, """开场（约 30 秒）：这份 PPT 按四个核心特点组织：工作区干净、独立审稿、逻辑链自包含、全流程自动。每个特点 3 页：1 页结论 + 2 页证据。证据以 Windows 文件资源管理器与 VS Code 中真实文件的截图为主，数据只作必要说明。
古法对照：S14 图论论文工作区（桌面/图论论文及相关文件）与《投影度量论》（桌面/投影度量论）。所有截图均来自本机盘上真实窗口。""")
    return s


# ============================================================ 02 one-page map
def s02(prs):
    s = blank(prs, WHITE)
    frame(s, "一页看懂", "四个痛点，四个做法", 2, 30)
    T(s, 0.85, 1.45, 11.65, 0.44, [P("不是“更会聊天的数学家”，而是把研究过程做成有角色、有证据、可回查的流程。", size=19, color=TEXT)])
    rows = [
        ("文件散落在 analysis/ 里，版本与终稿难辨", "工作区按文献、手稿、代码、产物分类"),
        ("写完靠自审，修完又冒出新的致命问题", "V 独立验证 + H 独立审稿，逐轮留下意见"),
        ("结论、证明与引用对不上，读者难以回查", "每条结论都能经 MAPPING 查到原稿与 V 签"),
        ("用户要一直盯着，反复下指令纠正", "给一个研究方向，能连续自动运行数小时"),
    ]
    ys = [2.12, 3.07, 4.02, 4.97]
    for i, (pain, sol) in enumerate(rows):
        y = ys[i]
        T(s, 0.88, y - 0.02, 0.55, 0.46, [P("0%d" % (i + 1), size=22, color=BLUE, bold=True)])
        T(s, 1.55, y, 4.55, 0.76, [P(pain, size=17, color=TEXT, line=1.3)])
        T(s, 6.20, y - 0.02, 0.45, 0.42, [P("→", size=22, color=BLUE, bold=True)])
        T(s, 6.72, y - 0.02, 5.72, 0.76, [P(sol, size=18.5, color=NAVY, bold=True, line=1.28)])
        if i < 3:
            hline(s, y + 0.84)
    T(s, 0.85, 6.22, 11.65, 0.4, [P("每个特点 3 页：一页结论 + 两页盘上证据。诚实边界见第 20 页。", size=16, color=MUTED)])
    notes(s, """目录页也是论点：四个古法痛点，对应 agentflow 的四个做法，后面每个特点 3 页（1 页结论 + 2 页证据）。
证据形态以截图为主：Explorer 文件夹、VS Code 里的具体文件（含路径与行号）。数据只在必要处辅助。""")
    return s


# ============================================================ 03 old way
def s03(prs):
    s = blank(prs, WHITE)
    frame(s, "古法 AI4Math", "用户反复下指令，通用 agent 自审自改", 3, 28)
    T(s, 0.85, 1.45, 11.65, 0.46, [P("一个通用 agent 写证明、改论文，再写一份“审稿意见”说已经修好；用户发现问题后，再下指令。", size=18, color=TEXT)])
    steps = [("用户下指令", "改题 / 补证明 / 纠错"), ("通用 agent 改稿", "同一模型写与自审"),
             ("同一工作流自审", "REVIEW.md / 审稿意见"), ("用户发现不对", "再下指令或亲自纠正")]
    xs = [0.85, 3.65, 6.75, 10.05]
    for i, (h, sub) in enumerate(steps):
        oval(s, xs[i], 2.32, 0.44, 0.44, fill=BLUE)
        T(s, xs[i], 2.40, 0.44, 0.28, [P(str(i + 1), size=15, color=WHITE, bold=True, align="center")])
        T(s, xs[i] + 0.58, 2.36, 2.55, 0.36, [P(h, size=18.5, color=NAVY, bold=True)])
        T(s, xs[i] + 0.58, 2.80, 2.55, 0.62, [P(sub, size=15, color=MUTED, line=1.28)])
    for ax in (2.84, 6.30, 9.12):
        T(s, ax, 2.34, 0.40, 0.4, [P("→", size=20, color=BLUE, bold=True)])
    T(s, 10.55, 3.44, 1.8, 0.3, [P("↺  循环 N 轮", size=15, color=BLUE, bold=True)])
    rect(s, 0.90, 4.10, 0.045, 1.18, fill=BLUE)
    T(s, 1.18, 4.06, 11.2, 0.62, [P("“部分修复实际是‘声称修复’——改了措辞但未解决根因。”", size=24, color=NAVY, italic=True)])
    T(s, 1.20, 4.80, 10.8, 0.34, [P("—— S14《Claude 数学研究方法指引》（文档自述）", size=15, color=MUTED)])
    T(s, 0.85, 5.55, 11.65, 0.42, [P("旧流程不是没有审稿，而是审稿与生产同源、不绑定版本与台账；用户成了最后一道校验器。", size=19, color=NAVY, bold=True)])
    T(s, 0.85, 6.18, 11.65, 0.4, [P("对照样本：S14 图论论文工作区（80 个文件）、PC 上的《投影度量论》（3,844 个文件）。", size=15, color=MUTED)])
    notes(s, """古法 AI4Math 的工作流：用户下指令 → 通用 agent 改 → 同一工作流自审、写 REVIEW → 用户发现不对再下指令。
引用的原话来自 S14 的方法指引（文档自述）：部分修复是“声称修复”——改了措辞但未解决根因。
旧流程不是没有审稿，而是审稿与生产同源，没有版本与证据台账；用户成了最后一道校验器。""")
    return s


# ============================================================ 04 old files/versions
def s04(prs):
    s = blank(prs, WHITE)
    frame(s, "古法现场 ①", "文件散落，版本难辨", 4, 30)
    T(s, 0.85, 1.42, 11.65, 0.44, [P("同一道图论题，旧流程把分析文档、脚本与多套稿子混放在几个目录里。", size=18, color=TEXT)])
    w = 4.95
    img(s, "explorer_s14_analysis.png", 0.85, 1.95, w=w)
    img(s, "explorer_s14_paper.png", 6.50, 1.95, w=w)
    T(s, 0.85, 6.28, w, 0.62, [P("S14_renumbering_20260730/analysis/：26 个文件平铺、0 个子目录；md 与 py 混放，没有入口。", size=14, color=MUTED, line=1.3)])
    T(s, 6.50, 6.28, w, 0.62, [P("S14_renumbering_20260730/paper/：final、refactored、path_A、path_B 多套稿并存。", size=14, color=MUTED, line=1.3)])
    notes(s, """旧法现场 1/2：两张 Windows 文件资源管理器截图（原始窗口 2538×1504，裁剪到路径栏+文件列表）。
左：S14 analysis 26 个文件平铺在 0 个子目录里，22 个 md + 4 个 py；只有 cycle_0_manifest；无 README/INDEX；7 个计划产物缺 5 个；archive 空。
右：S14 paper 目录同时有 main_paper_final（27 页 PDF）、refactored/（45 页终稿）、path_A_lambda_competition.tex、path_B_renumbering.tex、comparison.md、README.md——哪个是终稿要读多份文档。""")
    return s


# ============================================================ 05 old review new fatal
def s05(prs):
    s = blank(prs, WHITE)
    frame(s, "古法现场 ②", "修完，又引入新的致命问题", 5, 28)
    w, h = img(s, "vscode_s14_fatal.png", 0.85, 1.62, w=7.65)
    T(s, 0.85, 6.78, 7.65, 0.28, [P("S14/review/final_recheck.md  ·  VS Code Markdown 预览（搜索高亮）", size=14, color=MUTED2)])
    x = 8.90
    T(s, x, 1.62, 3.55, 0.62, [P("S14/review/\nfinal_recheck.md", size=15, color=BLUE, bold=True, line=1.25)])
    T(s, x, 2.34, 3.58, 0.86, [P("汇总：3 致命 · 5 严重\n6 中等 · 3 轻微", size=20, color=NAVY, bold=True, line=1.32)])
    T(s, x, 3.42, 3.58, 2.2, [P("总体意见原话：", size=16, color=MUTED),
                               P("“本轮修改修复了旧版多个问题……但引入了 3 个新的致命问题。”", size=19, color=NAVY, italic=True, line=1.36, before=4)])
    T(s, x, 5.82, 3.58, 0.9, [P("报告时间 22:07；终稿 22:39。最后一次审稿之后，论文又被改过。", size=15, color=MUTED, line=1.35)])
    notes(s, """旧法现场 2/2：VS Code 打开 S14/review/final_recheck.md，Ctrl+Shift+V 的 Markdown 预览；用 Ctrl+F 搜“新的致命问题”定位到“汇总”一节。
截图显示汇总表：3 致命 + 5 严重 + 6 中等 + 3 轻微；总体意见：“本轮修改修复了旧版多个问题……但引入了 3 个新的致命问题。”
报告 22:07，终稿 refactored_paper 22:39，之后没有新的审稿记录。""")
    return s


# ============================================================ 06 macro 1 roles
def s06(prs):
    s = blank(prs, WHITE)
    frame(s, "我们做的事（1/2）", "把科研流程拆成角色与固定落点", 6, 28)
    T(s, 0.85, 1.42, 11.65, 0.42, [P("系统有 11 个角色；权限由代码规定，每个角色只在自己的目录写文件。", size=18, color=TEXT)])
    groups = [("M", "主控", "派活 · 看树 · 收口"), ("D / F / E / C", "研究 · 证明 · 实验", "出稿、出数、报告"),
              ("B / V", "登记 · 验证", "入库 · 3/3 签"), ("G / H", "成文 · 审稿", "写论文 · 逐轮复审"), ("门", "收工门", "八格现算")]
    centers = [1.55, 3.87, 6.19, 8.51, 10.83]
    for i, (code, name, sub) in enumerate(groups):
        cx = centers[i]
        oval(s, cx - 0.22, 2.10, 0.44, 0.44, fill=BLUE)
        T(s, cx - 0.22, 2.18, 0.44, 0.28, [P(str(i + 1), size=15, color=WHITE, bold=True, align="center")])
        T(s, cx - 1.16, 2.66, 2.32, 0.34, [P(name, size=18, color=NAVY, bold=True, align="center")])
        T(s, cx - 1.16, 3.04, 2.32, 0.44, [P(sub, size=15, color=MUTED, align="center", line=1.22)])
    for cx in centers[:-1]:
        T(s, cx + 1.10, 2.15, 0.45, 0.38, [P("→", size=20, color=BLUE, bold=True)])
    hline(s, 3.72)
    T(s, 0.85, 3.93, 11.65, 0.38, [P("真实派活只走权限边", size=19, color=NAVY, bold=True)])
    T(s, 0.85, 4.40, 11.65, 0.42, [P("M → G / B / C / D / H       G → H       D → F / B       B、F → V", size=20, color=BLUE, bold=True)])
    T(s, 0.85, 4.92, 11.65, 0.82, [P("M 不直接召唤 F、V、E：F 由 D 派，V 由 B/F 派，H 由 G 派。E 本轮未运行（实验数据继承自上一个工作区）。", size=17, color=TEXT, line=1.35)])
    hline(s, 5.98)
    T(s, 0.85, 6.12, 11.65, 0.68, [P("论文、任务、事件、签信封、审稿意见各有固定落点：out/package · data/ · out/vsigns · out/report。", size=17, color=TEXT)])
    notes(s, """宏观 1/2：角色与权限边。
11 个角色：A 文献检索、B 登记、C 分析、D 研究、E 实验、F 攻坚、G 成文、H 审稿、V 验证、L 形式化、M 主控。
本次真实派活：M→G18/B11/H2/C1/D1；G→H19；D→F1/B2；B→V6；F→V2；E 0。M 不直接派 F/V/E；F 由 D 派、V 由 B/F 派、H 由 G 派。
每个角色只写自己的落点（manuscripts/<role>/、library/、code/、out/...），所有权限走固定的边。""")
    return s


# ============================================================ 07 macro 2 evidence mechanisms
def s07(prs):
    s = blank(prs, WHITE)
    frame(s, "我们做的事（2/2）", "每一步都留下可查的证据", 7, 28)
    T(s, 0.85, 1.42, 11.65, 0.42, [P("从“写完了”到“可复算”，靠四件事：证据分级、V 签、H 审稿、收工门。", size=18, color=TEXT)])
    items = [
        ("证据分级", "陈述分为 not_applicable / pre_theorem / theorem：有 V 签的文本证明记 pre_theorem；有 Lean 或穷举机核才记 theorem。"),
        ("V 签绑正文", "验证角色只读稿件；3/3 连续成立才发签。同一份稿先判成立、后发现定义缺口改判有毛病——签绑正文 sha。"),
        ("H 逐轮审稿", "审稿角色只读、不替作者改稿；每轮意见绑当前正文 sha；作者改完再重审，直到 accepted。"),
        ("八格收工门", "矛盾、承重、交付、验收、产物台账等八格从盘上现算；pass / fail / unknown / na 分开，未知不折成通过。"),
    ]
    pos = [(0.90, 2.02), (6.70, 2.02), (0.90, 3.86), (6.70, 3.86)]
    for i, (h, body) in enumerate(items):
        x, y = pos[i]
        T(s, x, y, 0.55, 0.46, [P("0%d" % (i + 1), size=22, color=BLUE, bold=True)])
        T(s, x + 0.55, y - 0.02, 4.9, 0.38, [P(h, size=20, color=NAVY, bold=True)])
        T(s, x + 0.55, y + 0.40, 4.85, 1.25, [P(body, size=16.5, color=TEXT, line=1.38)])
    hline(s, 5.78)
    T(s, 0.85, 5.95, 11.65, 0.72, [P("所有动作写进追加式事件流与 16 张台账表；换一台机器，也能重放同一个工作区。", size=18, color=NAVY, bold=True, line=1.3)])
    notes(s, """宏观 2/2：四道保险。
1) 证据分级：403 条 statements 中 376 not_applicable、24 pre_theorem、2 theorem；本轮主定理 pre_theorem（V 3/3 文本证明），Lemma 3.2 才是 Lean/穷举 theorem 级。
2) V 签：同一 sha 的同一份稿 v-000010 成立→v-000011 有毛病（2 分钟）；3/3 连续成立；55 签 = 52 继承 + 3 本次新签。
3) H 审稿：28 轮、43 行台账、28 findings（21 fixed/5 wontfix/2 superseded/0 open）；每轮绑 main.tex sha。
4) 八格收工门：7 pass + 1 na → pass（exit 0）。16 表由 15,384 行 events 重建；ARTIFACTS 168 行/97 路径 97/97 sha 对盘。""")
    return s


# ============================================================ 08 feature 1 overview
def s08(prs):
    s = blank(prs, WHITE)
    frame(s, "特点一｜工作区干净", "三类文件，各有归处", 8, 30)
    T(s, 0.85, 1.42, 11.65, 0.46, [P("打开工作区，文献、手稿、代码和产物都在固定目录里。", size=18, color=TEXT)])
    blocks = [
        ("文献库", "library/  ·  data/literature.json", "每条文献一个编号目录，PDF 与文本并放。"),
        ("各角色手稿", "manuscripts/B … G/", "按角色分目录，按稿号命名。"),
        ("代码库", "code/exp/  ·  code/formal/", "数值实验与形式化证明的脚本。"),
        ("论文包", "out/package/", "正文、PDF、MAPPING、编译回执。"),
    ]
    ys = [2.02, 2.99, 3.96, 4.93]
    for i, (h, path, desc) in enumerate(blocks):
        y = ys[i]
        T(s, 0.90, y, 5.2, 0.34, [P(h, size=21, color=NAVY, bold=True)])
        T(s, 0.90, y + 0.38, 5.2, 0.3, [P(path, size=16, color=BLUE, bold=True)])
        T(s, 0.90, y + 0.68, 5.2, 0.3, [P(desc, size=15.5, color=MUTED)])
    T(s, 0.85, 6.14, 5.4, 0.62, [P("根目录只有 12 个文件夹与 6 个系统文件，没有散落的临时稿。", size=17, color=TEXT)])
    img(s, "explorer_new_root.png", 6.85, 1.88, w=5.55)
    T(s, 6.85, 6.62, 5.55, 0.28, [P("demo/my-research-6 根目录（Windows 文件资源管理器）", size=14, color=MUTED2)])
    notes(s, """特点一结论页：新工作区根目录 Explorer 截图（demo/my-research-6，即 projects/my-research-7 完美工作区导出）。
盘上实测：1,204 文件 / 158.37MB；12 个一级目录 + 6 个根系统文件；根上 0 散落；全盘 0 个 .tmp/.bak/-copy/scratch/draft。
- 文献库：library/ 21 号目录、21 PDF + 21 TXT；data/literature.json 21 行，21/21 sha 对台账。
- 各角色手稿：manuscripts/B110 · E119 · F19 · C9 · G1 · D1 = 259 份；根下 0 散落。
- 代码库：code/exp 109 py + code/formal 1 lean = 110；120 实验→110 条 code_path，0 孤儿。
- 论文包：out/package 33 文件（main.tex 10 页 517 行、main.pdf、MAPPING.json 10 行、COMPILE-RECEIPT.json）。
注意：截图中 .miktex 是编译缓存（隐藏式目录显示出来了）；不是研究资产。""")
    return s


# ============================================================ 09 feature 1 evidence 1 library + manuscripts
def s09(prs):
    s = blank(prs, WHITE)
    frame(s, "特点一｜证据 ①", "文献库与各角色手稿", 9, 28)
    T(s, 0.85, 1.42, 11.65, 0.42, [P("左边是 library/：每条文献一个编号目录；右边是 manuscripts/F/：按稿号命名的证明手稿。", size=18, color=TEXT)])
    w = 5.15
    img(s, "explorer_new_library.png", 0.85, 1.92, w=w)
    img(s, "explorer_new_F.png", 6.55, 1.92, w=w)
    T(s, 0.85, 6.32, w, 0.62, [P("library/：000000–000020，共 21 个文献目录；每个目录里 PDF 与 TXT 并放。", size=14, color=MUTED, line=1.3)])
    T(s, 6.55, 6.32, w, 0.62, [P("manuscripts/F/：f-proof-000000 … 000018；正文含稿号、证明 sha 与 V 签记录。", size=14, color=MUTED, line=1.3)])
    notes(s, """特点一证据 1/2：两张 Explorer 截图。
左：library/ 21 个编号目录（000000–000020）；每个目录一份 PDF + 一份 TXT；台账 data/literature.json 21 行、62 个去重键；21/21 PDF sha与字节对台账；引用关系 378 条。
右：manuscripts/F/ 19 份证明稿，f-proof-000000 … f-proof-000018；含改述版主定理的 f-proof-000018（da9f…，V 3/3 成立）。manuscripts/ 根下还有 B110、E119、C9、G1、D1。
结论：三类资产不是“多写几个文件夹”，是每个文件有角色归属、有稿号、有 sha/签。""")
    return s


# ============================================================ 10 feature 1 evidence 2 code + package
def s10(prs):
    s = blank(prs, WHITE)
    frame(s, "特点一｜证据 ②", "代码库与论文包", 10, 28)
    T(s, 0.85, 1.42, 11.65, 0.42, [P("左边是 code/exp/：每次数值实验一个编号脚本；右边是 out/package/：正文、PDF、映射与回执同放。", size=18, color=TEXT)])
    w = 5.15
    img(s, "explorer_new_exp.png", 0.85, 1.92, w=w)
    img(s, "explorer_new_package2.png", 6.55, 1.92, w=w)
    T(s, 0.85, 6.32, w, 0.62, [P("code/exp/：exp-000000.py 起；脚本编号与实验、日志一一对应。", size=14, color=MUTED, line=1.3)])
    T(s, 6.55, 6.32, w, 0.62, [P("out/package/：main.tex、main.pdf、MAPPING.json、编译回执（选中 MAPPING）。", size=14, color=MUTED, line=1.3)])
    notes(s, """特点一证据 2/2：两张 Explorer 截图。
左：code/exp/，109 个 exp-xxxxxx.py 脚本；120 条 experiments → 110 条不同 code_path，0 个孤儿 py；另有 code/formal/1 个 Lean 文件。
右：out/package/，main.tex / main.pdf / MAPPING.json / COMPILE-RECEIPT.json 等；图中 MAPPING.json 被选中。
对照 S14：analysis 里 md、py 混放；paper 里 main_paper_final、refactored、path_A/B 多套并存。""")
    return s


# ============================================================ 11 feature 2 overview + projection folder
def s11(prs):
    s = blank(prs, WHITE)
    frame(s, "特点二｜独立审稿", "每份产出，都有人独立审", 11, 30)
    T(s, 0.85, 1.42, 11.65, 0.42, [P("论文不是作者说“证完了”就交付：V 逐行验证并签发，H 只读审稿；两者都不是作者。", size=18, color=TEXT)])
    T(s, 0.90, 2.02, 5.45, 0.36, [P("旧法也审——仍然会出事", size=21, color=NAVY, bold=True)])
    T(s, 0.90, 2.52, 5.35, 2.5, [
        P("《投影度量论》有 11 份内部 AI 审稿、393 条意见（19 条 fatal）。", size=17, color=TEXT, line=1.36, after=7),
        P("审稿人与作者共享同一工作流；11 份报告只有 8 份的哈希与留存稿一致。", size=17, color=TEXT, line=1.36, after=7),
        P("没有外部编辑或人类审稿记录；正文改过之后，仍有 7 份支撑文档保留旧结论。", size=17, color=TEXT, line=1.36),
    ])
    T(s, 0.90, 5.46, 5.4, 0.42, [P("内部 AI 审稿  ≠  独立审稿", size=20, color=BLUE, bold=True)])
    T(s, 0.90, 6.02, 5.4, 0.62, [P("我们的做法：V 与 H 是独立角色，判词写在盘上、绑正文 sha。", size=17, color=NAVY, bold=True, line=1.3)])
    img(s, "explorer_proj_papers.png", 6.80, 1.92, w=5.35)
    T(s, 6.80, 6.52, 5.35, 0.3, [P("投影度量论/research_papers/：11 篇论文与内部审稿报告同放一个工作区。", size=14, color=MUTED2)])
    notes(s, """特点二结论页：《投影度量论》的旧法事实。
- 3,844 文件、11 卷 + 11 篇论文；11 份内部 AI 审稿、393 条意见（19 fatal / 97 severe）；有作者自审 + 内部独立审稿代理；无外部编辑/人类审稿/投稿决定记录。
- 11 份报告都带 SHA；仅 8/11 与留存快照精确匹配（P1a 无旧快照；P2 报告 904 行 vs 留存 915 行）。准确口径：有内部 AI 审稿、无外部独立审稿。
- 修完正文不回填支撑文档：P4 假 rank 正文已改，7 份现用支撑文档仍写同秩 2；书卷第五卷保留 P2 已否定的证明。
结论：内部 AI 审稿 ≠ 独立审稿。我们的做法：V/H 是独立角色，签/审稿记录绑正文 sha。""")
    return s


# ============================================================ 12 feature 2 evidence 1 projection contradiction
def s12(prs):
    s = blank(prs, WHITE)
    frame(s, "特点二｜证据 ①", "投影度量论：同一份稿，引理与结论互相矛盾", 12, 27)
    w1, _ = img(s, "vscode_p4_pre.png", 0.85, 1.68, w=5.78)
    w2, _ = img(s, "vscode_p4_review.png", 6.95, 1.68, w=5.32)
    T(s, 0.85, 5.32, w1, 0.86, [P("旧稿 p4_identity_of_periodic_graphs.pre.tex 第 432 行：“Both have periodic rank 2, by Lemma 3.5.” 同一文件第 439 行引理却写 rank m−1。", size=14, color=MUTED, line=1.32)])
    T(s, 6.95, 5.32, w2, 0.86, [P("同一篇的自审 REVIEW.md：“Does the pair have the same periodic rank? Yes, 2 on both sides (Lemma 3.5).”", size=14, color=MUTED, line=1.32)])
    T(s, 0.85, 6.40, 11.65, 0.5, [P("不是“没审”：自审复述了同一条错误引理并盖章；正文后来改了，7 份支撑文档仍保留旧说法。", size=17, color=NAVY, bold=True, line=1.28)])
    notes(s, """特点二证据 1/2：《投影度量论》P4 的假 rank 断言。
- 左图：VS Code 打开旧稿快照 analysis/style/snapshots/p4_identity_of_periodic_graphs.pre.tex，行 432 写“Both have periodic rank 2, by Lemma~\\ref{lem:ranks}.”；同一文件行 439 的引理写“Cl(m;a) has periodic rank m-1 ... K(m) ... m-1”，m=3（Cl(3;2)）得 2、m=6（K(6)）得 5，并不相等。
- 右图：同一篇论文的六角色自审 REVIEW.md 的 C2：“Does the pair have the same periodic rank? Yes, `2` on both sides (Lemma 3.5)”——用错误引理自我背书。
- 后续：内部审稿 REFEREE.md 列 4 条 fatal，指出该 rank 句 contradicts the paper's own Lemma；终稿已改 2/5，但 7 份当前支撑文档（p4/p4n1 的 SUBMISSION/EVIDENCE/REVIEW/NOTES/LIT）仍写同秩 2。""")
    return s


# ============================================================ 13 feature 2 evidence 2 our V/H caught gap
def s13(prs):
    s = blank(prs, WHITE)
    frame(s, "特点二｜证据 ②", "V 拦下定义缺口，H 拒放行；改述后才 accepted", 13, 27)
    items = [
        ("V 先判“成立”，复核后改判", "thm:main 的证明里，(ii) 在 𝒢(n,k)=∅ 时 f 未定义；缺陷步骤 11——是命题问题，不是某步推导。", 1.66),
        ("H 26 轮只接受保守版", "主定理被降为猜想、8 页、MAPPING 9 条——不放行，也不把未证的说成已证。", 3.12),
        ("改述版写回 → 第 28 轮 accepted", "F 补上非空条件 → V 3/3 签 → 登记 stmt:000402 → G 写回 15 步证明。", 4.58),
    ]
    for i, (h, body, y) in enumerate(items):
        oval(s, 0.90, y + 0.03, 0.38, 0.38, fill=BLUE)
        T(s, 0.90, y + 0.10, 0.38, 0.26, [P(str(i + 1), size=14, color=WHITE, bold=True, align="center")])
        T(s, 1.42, y - 0.02, 4.12, 0.38, [P(h, size=17.5, color=NAVY, bold=True, line=1.2)])
        T(s, 1.42, y + 0.38, 4.12, 0.86, [P(body, size=16, color=TEXT, line=1.34)])
    T(s, 0.90, 5.98, 4.5, 0.86, [P("H 也留了 5 条 wontfix；15:39 的 review.report 仍因格式门 G10 判 rejected（见第 20 页）。", size=14, color=MUTED, line=1.32)])
    img(s, "vscode_documents.png", 5.70, 1.66, w=6.80)
    T(s, 5.70, 5.92, 6.80, 0.62, [P("data/documents.json：accepted · review_rounds=28 · review_verdict=成立 · reviewed_by=agent-H · reviewed sha=f24375cc…（= main.tex）", size=14, color=MUTED2, line=1.3)])
    notes(s, """特点二证据 2/2：我们怎么拦住并修正。
- V：同一份稿 sha cc3e810b… 在 01:49:53 v-000010 成立；01:51:09 v-000011 有毛病（defect_step=11、defect_scope=statement、unresolved_errors=1）：f 只在 𝒢≠∅ 定义，(ii) 前提 2≤k≤n−1 不保证非空，n=5,k=3 时 f 未定义；是改命题，不是改某步推导。
- 旧 000368 于 07:34 abandoned（math_error，defect_ref v-000011）；H 26 轮只接受降级版（thm:main 为 Conjecture、8 页、MAPPING 9 条）；旧 my-research-6 的 H 10 轮 accepted 漏了同一句。
- F 改述稿 f-proof-000018（(ii) 补 𝒢≠∅）02:34 V 3/3 成立 da9f…；10:16 登记 stmt:000402；B 载体 b-proof-000109 为 proof#2，10:23 V 3/3 成立 a7bddb8f…；G 按 000402 重写论文（10 页、15 步证明）；H 第 27 轮 2 条体例 warning → G 修 → 第 28 轮 15:32:41 accepted；documents accepted/28/成立/reviewed_by agent-H/reviewed sha f24375cc…=main.tex。
- 右图 VS Code 打开 data/documents.json 第 121–127 行。""")
    return s


# ============================================================ 14 feature 3 overview
def s14(prs):
    s = blank(prs, WHITE)
    frame(s, "特点三｜逻辑链自包含", "论文逻辑链清晰：每条结论都能回查原稿", 14, 28)
    T(s, 0.85, 1.42, 11.65, 0.42, [P("不是“写得像论文”，而是定理 → 台账 → 手稿 → 正文 sha → V 签，每一跳都有落点。", size=18, color=TEXT)])
    line(s, 6.72, 2.02, 6.72, 5.72, color=RULE, width=1.0)
    T(s, 0.90, 2.00, 5.4, 0.38, [P("旧法：链断在哪里", size=21, color=NAVY, bold=True)])
    T(s, 0.90, 2.55, 5.45, 3.1, [
        P("投影 P5 的计数主定理：证明只写 “formal part”，核心文献是 “Companion (in preparation)”。", size=16.5, color=TEXT, line=1.36, after=9),
        P("投影 P1a 的标题定理：旧稿从未证明；终稿改为 “quoted from the companion volumes”。", size=16.5, color=TEXT, line=1.36, after=9),
        P("S14 的论文：45 页、2,875 行；同一量三个口径；定理依据只在文末参考文献里出现。", size=16.5, color=TEXT, line=1.36),
    ])
    T(s, 7.05, 2.00, 5.4, 0.38, [P("新法：把根据做成表与稿", size=21, color=NAVY, bold=True)])
    T(s, 7.05, 2.55, 5.45, 3.1, [
        P("MAPPING.json 10 行：4 个定义、3 个引理/命题、2 个定理、1 个 Lean 实验；附录 A/B 由同一份 MAPPING 与 statements 渲染。", size=16.5, color=TEXT, line=1.36, after=9),
        P("每条定理、引理在 mapping 里有 ledger_id，正文旁注 stmt 号；Theorem 3.5 → stmt:000402#p2 → b-proof-000109.md。", size=16.5, color=TEXT, line=1.36, after=9),
        P("引用自包含：正文 \\cite 3 条 = \\bibitem 3 条 = 台账实际引用 3 条；literature 21 条全部 processed，无未登记外部引用。", size=16.5, color=TEXT, line=1.36),
    ])
    T(s, 0.85, 6.08, 11.65, 0.42, [P("回查实例与原始文件截图见下两页。", size=16, color=MUTED)])
    notes(s, """特点三结论页：新旧对照。
旧法断链：投影 P5 计数主定理 proof 只有 formal part、核心文献 Companion (in preparation)；P1a Theorem 1.2 旧稿从未证明，终稿改 quoted from companion volumes；P7 凸包顶点证明用错泛函、P3 推论与自身 thm:rigid 矛盾（gap list empty 后回填才发现）；S14 45 页/2875 行（目标≤15），T_11^lex 三口径，参考文献只在文末 4 条。
新法：MAPPING 10 行（4 definitions + prop:lower + lem:nbhd + lem:cover + thm:2kgtn + thm:main + exp:500000）；10 页 517 行；thm:main 15 步证明；引用 \\cite 3 = \\bibitem 3 = 实际用 literature 3 条（000000/1/2）；literature 21 条全部 processed（20 条 DOI）；无 URL/未登记引用；依赖 94 条，C 报告 9 份；Lean 机核 Lemma 3.2（000165），穷举 000166。""")
    return s


# ============================================================ 15 feature 3 evidence 1 MAPPING
def s15(prs):
    s = blank(prs, WHITE)
    frame(s, "特点三｜证据 ①", "以 thm:main 为例：从论文走到 V 签", 15, 28)
    img(s, "vscode_mapping.png", 0.85, 1.62, w=7.55)
    T(s, 0.85, 6.34, 7.55, 0.3, [P("out/package/MAPPING.json 第 198–217 行（VS Code）", size=14, color=MUTED2)])
    x = 8.80
    T(s, x, 1.62, 3.65, 0.34, [P("四步回查", size=18, color=BLUE, bold=True)])
    steps = [
        ("① 论文", "Theorem 3.5 · thm:main", 2.04),
        ("② MAPPING", "thm:main → stmt:000402#p2", 2.82),
        ("③ 台账 / 手稿", "statements 000402 →\nmanuscripts/B/b-proof-000109.md", 3.56),
        ("④ V 签", "a7bddb8f… · 3/3 成立", 5.10),
    ]
    for i, (lab, val, yy) in enumerate(steps):
        T(s, x, yy, 3.65, 0.26, [P(lab, size=14, color=BLUE, bold=True)])
        # allow newline -> separate paras
        parts = val.split("\n")
        T(s, x, yy + 0.26, 3.72, 0.7, [P(p, size=15.5, color=NAVY, bold=True, line=1.24, after=1) for p in parts])
        if i < 3:
            T(s, x, yy + 0.66, 0.4, 0.2, [P("↓", size=14, color=BLUE, bold=True)])
    T(s, x, 6.10, 3.68, 0.7, [P("另一份稿 F/f-proof-000018.md（da9f…）同样 V 3/3 成立。", size=14, color=MUTED, line=1.3)])
    notes(s, """特点三证据 1/2：MAPPING 文件内容 + 五步回查。
- 右图：VS Code 打开 out/package/MAPPING.json 第 198–217 行：label thm:main；ledger_id stmt:000402#p2；proof_no=2；file main.tex；reviewed 已签（判决：成立）；citation_loc 329–344；evidence_path manuscripts/B/b-proof-000109.md；evidence_sha256 a7bddb8f98a2…；v_signature verdict 成立。
- statements 000402：status active、grade pre_theorem、proof_no=2、proof_sha256 a7bddb8f…；proof#1 = F/f-proof-000018.md（da9f…），V2 3/3 成立。
- V：verifications/000402.jsonl 3 行成立（v-000001..3）；out/vsigns/a7bddb8f….json streak=3/need=3。
- 诚实边界：MAPPING 的 thm:2kgtn 行有历史错配（evidence_sha 1e704d9e 属 b-proof-000038；干净五步链用 statements 000204 #p4 d8082496）；rem:even/rem:odd 是正文注记，不在 MAPPING 行里；见 P20。""")
    return s


# ============================================================ 16 feature 3 evidence 2 paper
def s16(prs):
    s = blank(prs, WHITE)
    frame(s, "特点三｜证据 ②", "15 步证明，附录逐条指回手稿", 16, 28)
    img(s, "pdf_main_p6.png", 0.85, 1.66, h=4.10)
    img(s, "pdf_main_p9.png", 4.02, 1.66, h=4.10)
    T(s, 0.85, 5.86, 6.30, 0.62, [P("main.pdf p.6：Theorem 3.5 的证明（15 步）  ·  p.9：Appendix B → stmt:000402#p2 / B/b-proof-000109.md", size=14, color=MUTED, line=1.3)])
    x = 7.35
    T(s, x, 1.62, 5.15, 0.36, [P("论文自陈（摘要与正文一致）", size=18, color=BLUE, bold=True)])
    T(s, x, 2.04, 5.15, 0.86, [P("“We prove that the threshold for p(G)=3 is exactly k>n/2.”", size=19, color=NAVY, italic=True, line=1.32)])
    T(s, x, 2.98, 5.15, 2.9, [
        P("10 页、517 行；摘要、引言、附录都指向同一个 stmt:000402。", size=16, color=TEXT, line=1.32, after=7),
        P("Theorem 3.5 的证明从定义出发，共 15 步；旧 000368 已 abandoned。", size=16, color=TEXT, line=1.32, after=7),
        P("引用 3 条 = 文献台账实际使用 3 条；21 条文献全部 processed，20 条带 DOI。", size=16, color=TEXT, line=1.32, after=7),
        P("Lemma 3.2 由 Lean 4.7 机核；主定理本身是 V 签的文本证明（pre_theorem）。", size=16, color=TEXT, line=1.32),
    ])
    T(s, 0.85, 6.62, 11.65, 0.3, [P("对照旧法：S14 45 页论文，定理依据只在文末 4 条参考文献；投影 P5 的证明依赖 in-preparation companion。", size=14, color=MUTED2)])
    notes(s, """特点三证据 2/2：论文正文与附录截图（poppler 渲染 main.pdf 第 6、9 页）。
- p.6：Theorem 3.5（The threshold for p(G)=3）正文，证明 15 步，紧跟定理；stmt:000402 括注。
- p.9：Appendix B Proof manuscripts（由 statements 自动渲染）：Theorem 3.5 → stmt:000402#p2 → manuscripts/B/b-proof-000109.md；上方还列 Proposition 3.1 → 000064#p3、Lemma 3.2 → 000165#p1、Lemma 3.3 → 000171#p1、Theorem 3.4 → 000204#p4。
- 引用：正文 \\cite 3 = \\bibitem 3 = 台账实际引用 3 条（000000/1/2）；literature 21 条全 processed、20 条 DOI；无 URL/未登记外部引用。
- 主定理是 pre_theorem（V 3/3 文本证明）；只有 Lemma 3.2 由 Lean 4.7 机核（stmt:000165，exp:500000）。""")
    return s


# ============================================================ 17 feature 4 overview
def s17(prs):
    s = blank(prs, WHITE)
    frame(s, "特点四｜全流程自动", "给一个研究方向，能连续自动运行数小时", 17, 28)
    img(s, "vscode_guide.png", 0.85, 1.68, w=6.20)
    T(s, 0.85, 5.92, 6.20, 0.62, [P("旧法方法指引（自述）：入度猜想被证明后，旧名直到用户明确指出才全文替换。", size=14, color=MUTED, line=1.32)])
    x = 7.45
    T(s, x, 1.68, 5.05, 0.38, [P("旧法：用户是最后一道校验器", size=20, color=NAVY, bold=True)])
    T(s, x, 2.18, 5.05, 1.1, [P("用户要不断发现问题、下指令纠正；方向偏了，往往也靠用户拉回。研究越久，盯盘越久。", size=17.5, color=TEXT, line=1.36)])
    T(s, x, 3.62, 5.05, 0.38, [P("新法：只需给方向与预算", size=20, color=NAVY, bold=True)])
    T(s, x, 4.12, 5.05, 1.8, [
        P("主控 M 自动拆任务、派角色、等结果、推进到收工门；中间不需要逐步指挥。", size=17.5, color=TEXT, line=1.36, after=8),
        P("本次一次启动，连续运行约 9 小时；期间自动完成 26 轮审稿——也有 3 次人工插话，见下页。", size=17.5, color=TEXT, line=1.36),
    ])
    notes(s, """特点四结论页：旧法 vs 新法。
左图：VS Code 打开《Claude 数学研究方法指引.md》Markdown 预览（12.4 猜想→定理的命名更新）：“入度猜想被证明后，论文中多处仍残留‘入度猜想’的旧名。直到用户明确指出才全文替换为‘入度定理’。”——说明旧法里用户要亲自发现与点名。
右：新法给方向与预算，M 自动派活（本次真实派活 63 条）；一次启动 raw 连续 8h57m，H 自动审到第 26 轮；也有 3 次人工插话，如实见 P19。
旧法用户纠正的内容多为文档自述，原始对话 0 份；本页只作对照，不把它当唯一证据。""")
    return s


# ============================================================ 18 feature 4 evidence 1 sessions/report
def s18(prs):
    s = blank(prs, WHITE)
    frame(s, "特点四｜证据 ①", "自动推进的现场：会话日志与审稿记录", 18, 27)
    T(s, 0.85, 1.42, 11.65, 0.42, [P("一次启动，主会话连续运行约 9 小时（H 自动审到第 26 轮）；逐事件日志与每轮审稿都在盘上。", size=18, color=TEXT)])
    w = 5.05
    img(s, "explorer_new_sessions.png", 0.85, 1.95, w=w)
    img(s, "explorer_new_report.png", 6.55, 1.95, w=w)
    T(s, 0.85, 6.25, w, 0.62, [P("sessions/：主会话 + 收口/完美化会话，共 6 份日志；主日志约 41 MB。", size=14, color=MUTED, line=1.3)])
    T(s, 6.55, 6.25, w, 0.62, [P("out/report/：000000-review.md、h-review-ledger.jsonl 与各时刻 STATUS 报告。", size=14, color=MUTED, line=1.3)])
    notes(s, """特点四证据 1/2：两张 Explorer 截图。
- sessions/：2026-12-17.jsonl（主会话，41.2MB）、2026-12-17-fix.jsonl、-fix2.jsonl、-perfect.jsonl、-perfect2.jsonl、-perfect3.jsonl；对应 raw 8h56m40s 主趟 + B 重试 3 + operator 5 趟收口/完美化。
- out/report/：000000-review.md（15:39）、h-review-ledger.jsonl（43 行，round 1–28）、多个 STATUS-20261217-*.md 时刻报告、ASSET-BASIS.json 等。
- 自动推进的量化读数：raw 159 步、1,810 次模型调用、$5.554、H 26 轮、V 2 新签、90 条 clock 触发、52 条 tier 义务；长时间无用户输入 5h45m。
- 如实：raw 有 3 次业主插话、final_refused；详见 P19。""")
    return s


# ============================================================ 19 feature 4 evidence 2 boundary
def s19(prs):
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
已做到：raw 00:01:35–08:58:15 = 8h56m40s；159 步；1,810 calls；$5.554081；H 1–26 轮；V 2 新签；90 条 clock 触发 + 52 条 tier 义务；63 条真实派活；最长无用户输入 5h45m；最后插话后仍自主 2h36m。旧会话 lp-ball-5/7：72 字方向、~1.5h、$5 花光、自动 budget 停（0 插话）。
未做到：3 次业主插话（05:47/05:52/06:21）；raw final_refused exit5；之后 5 趟 operator 会话（fix/fix2/perfect/perfect2/perfect3）+ 3 趟 B 重试；没有任何 M 的 final 被接受；全天 15h43m、2,275 calls、$7.61561/$20（38.08%），预算未耗尽；fix2/perfect3 由 stop_file 冻结。
所以准确口径：给方向后能连续自主跑数小时；不能称“全自动无人值守收官”。""")
    return s


# ============================================================ 20 honest boundary
def s20(prs):
    s = blank(prs, WHITE)
    frame(s, "诚实边界", "哪些成立，哪些还没做到", 20, 30,
          lede="值得展示的不是“零错误”，而是错误会被拦住、记录、改述修复，最后能复算；未做到的事同样列出。")
    line(s, 6.72, 1.98, 6.72, 6.86, color=RULE, width=1.0)
    T(s, 0.90, 1.94, 5.4, 0.36, [P("成立（有盘上证据）", size=20, color=NAVY, bold=True)])
    T(s, 0.90, 2.44, 5.45, 4.35, [
        P("✓  工作区分类干净：文献库、各角色手稿、代码库各有固定落点（P08–10）。", size=15, color=TEXT, line=1.3, after=6),
        P("✓  V 真拦下定义缺口：同一份稿先判成立、后判有毛病；旧表述撤回（P13）。", size=15, color=TEXT, line=1.3, after=6),
        P("✓  H 26 轮拒放行，改述版写回后第 28 轮 accepted；documents accepted，reviewed sha = 现行 main.tex（P13）。", size=15, color=TEXT, line=1.3, after=6),
        P("✓  收工门 pass：7 pass + 1 na（literature_pending）、0 fail / 0 unknown、exit 0；retire 干净、程序已停。", size=15, color=TEXT, line=1.3, after=6),
        P("✓  论文、MAPPING、附录、台账一致：thm:main → 000402#p2 → b-proof-000109 → a7bddb8f → V 3/3（P14–16）。", size=15, color=TEXT, line=1.3),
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


# ============================================================ 21 thank you
def s21(prs):
    s = blank(prs, WHITE)
    T(s, 0.88, 0.82, 9.0, 0.36, [P("QUESTIONS & DISCUSSION", size=15, color=BLUE, bold=True, spc=0.8)])
    T(s, 0.84, 1.48, 10.5, 0.9, [P("Thank you", size=50, color=NAVY, bold=True, line=1.05)])
    T(s, 0.86, 2.58, 10.0, 0.46, [P("四个特点，一条主线", size=24, color=BLUE, bold=True)])
    rect(s, 0.88, 3.22, 2.8, 0.045, fill=BLUE)
    T(s, 0.86, 3.44, 11.0, 0.42, [P("工作区干净  ·  独立审稿  ·  逻辑链自包含  ·  全流程自动", size=19, color=TEXT)])
    T(s, 0.86, 5.25, 7.0, 0.4, [P("汇报人：于家祺", size=19, color=NAVY, bold=True)])
    T(s, 0.86, 5.75, 9.6, 0.4, [P("项目仓库：https://github.com/yujake/Incubator", size=17, color=BLUE)])
    T(s, 0.86, 6.48, 11.5, 0.6, [P("证据截图来自真实工作区：demo/my-research-6、S14 图论论文工作区与《投影度量论》；逐条报告在 temp/pptrework/evidence/。", size=14, color=MUTED, line=1.3)])
    T(s, 11.35, 7.13, 1.15, 0.24, [P("21 / 21", size=14, color=MUTED2, align="right")])
    notes(s, """收尾（约 20 秒）：四个特点各 3 页，证据以文件资源管理器与 VS Code 真实截图为主；逐条报告在 temp/pptrework/evidence/。系统的价值不是“零错误”，而是把错误拦住、记录、修复并留下可复算的证据；未做到的事已列在第 20 页。
汇报人于家祺；项目仓库 https://github.com/yujake/Incubator。""")
    return s


BUILDERS = [s01, s02, s03, s04, s05, s06, s07, s08, s09, s10, s11,
            s12, s13, s14, s15, s16, s17, s18, s19, s20, s21]


def main():
    prs = new_prs()
    for fn in BUILDERS:
        fn(prs)
    out = OUT if "--final" in sys.argv else DRAFT
    prs.save(str(out))
    print("saved", out, len(prs.slides))


if __name__ == "__main__":
    main()
