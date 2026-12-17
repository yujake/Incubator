# -*- coding: utf-8 -*-
"""agentflow v9 — feature/evidence deck (20 slides): old AI4Math pain vs our system's 4 features.

Build:  python -B build_v9.py [--final]
Reads only local evidence reports under temp/pptrework/evidence (no network).
"""
from __future__ import annotations

import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from deck_lib import *  # noqa: F401,F403
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Inches, Pt

BASE = pathlib.Path(r"D:\Incubator")
K4 = HERE / "k4_deck.png"
COVER = HERE / "cover_bg.jpg"
OUT = BASE / "agentflow_系统功能与核心优势_对比实证.pptx"
DRAFT = HERE / "draft_v9.pptx"
TOTAL = 20
TAG = "agentflow  ·  核心特点与真实证据"


def _chrome(s, kicker, title, lede=None, page=2, title_size=23.0):
    chrome(s, kicker, title, lede, page=page, total=TOTAL, title_size=title_size)
    # custom footer tag
    textbox(s, 0.72, 7.10, 8.0, 0.22, [{"text": TAG, "size": 8, "color": MUTED2}])


def P(t, size=9.2, color=INK2, bold=False, line=1.32, after=0, font=None, align="left", spc=None):
    d = {"text": t, "size": size, "color": color, "bold": bold, "line": line,
         "after": after, "align": align}
    if font:
        d["font"] = font
    if spc is not None:
        d["spc"] = spc
    return d


def B(runs, size=8.8, color=INK2, line=1.32, after=2, accent=EMERALD):
    """bullet paragraph: first run is the em dash."""
    return {"runs": [("—  ", {"color": accent, "bold": True})] + list(runs),
            "size": size, "color": color, "line": line, "after": after}


def card(s, x, y, w, h, head, paras, accent=EMERALD, fill="FFFFFF", hs=10.0, tag=None,
         bsize=8.8, hcolor=INK, hline=1.25):
    rrect(s, x, y, w, h, fill=fill, line=LINE, r=0.1)
    rect(s, x, y + 0.16, 0.055, h - 0.32, fill=accent)
    yy = y + 0.14
    if tag:
        chip(s, x + 0.22, yy, 0.74, 0.24, tag, fill=accent, color="FFFFFF", size=8.2)
        yy += 0.32
    tb = textbox(s, x + 0.24, yy, w - 0.44, 0.34,
                 [P(head, size=hs, color=hcolor, bold=True, line=hline)])
    textbox(s, x + 0.24, yy + 0.36, w - 0.42, h - (yy - y) - 0.46,
            paras if isinstance(paras[0], dict) else [P(p, size=bsize) for p in paras])
    return tb


def kpi(s, x, y, w, h, big, lab, sub="", accent=EMERALD, fill=PAPER2, bigs=28):
    rrect(s, x, y, w, h, fill=fill, line=LINE, r=0.09)
    textbox(s, x + 0.18, y + 0.12, w - 0.3, 0.56,
            [P(big, size=bigs, color=accent, bold=True, line=1.0, font=SERIF)])
    textbox(s, x + 0.18, y + 0.64, w - 0.3, 0.26, [P(lab, size=9.4, color=INK, bold=True)])
    if sub:
        textbox(s, x + 0.18, y + 0.92, w - 0.3, h - 1.0,
                [P(sub, size=7.8, color=MUTED, line=1.25)])


def quote(s, x, y, w, h, text, src, accent=RUST, fill="FBF3EF", tsize=8.9, ssize=7.6):
    rrect(s, x, y, w, h, fill=fill, line=None, r=0.08)
    rect(s, x, y + 0.1, 0.05, h - 0.2, fill=accent)
    textbox(s, x + 0.18, y + 0.1, w - 0.32, h - 0.5,
            [{"text": text, "size": tsize, "color": INK2, "line": 1.32, "italic": True}])
    textbox(s, x + 0.18, y + h - 0.32, w - 0.32, 0.26, [P(src, size=ssize, color=MUTED, line=1.1)])


def fact_row(s, y, cols, widths, xs, heights=0.42, fill=None, fs=8.7, bold_first=True,
             colors=None):
    """one table-like row."""
    if fill:
        rrect(s, xs[0] - 0.04, y - 0.02, sum(widths) + 0.08, heights, fill=fill, r=0.04)
    for i, (txt, xx, ww) in enumerate(zip(cols, xs, widths)):
        col = colors[i] if colors else (INK if i == 0 else INK2)
        textbox(s, xx, y + 0.02, ww, heights - 0.04,
                [P(txt, size=fs, color=col, bold=(bold_first and i == 0), line=1.24)])


# ============================================================ 01 cover
def s01(prs):
    s = blank(prs, INK)
    picture(s, COVER, 0, 0, w=13.333, h=7.5)
    textbox(s, 0.92, 0.74, 6.0, 0.45,
            [{"text": "agentflow", "size": 21, "bold": True, "color": "93DCCB",
              "font": SERIF, "spc": 1.2}])
    rect(s, 0.94, 1.24, 0.52, 0.035, fill=GOLD2)
    textbox(s, 1.62, 1.10, 8.0, 0.34,
            [{"text": "数学研究多智能体协作系统  ·  核心特点与真实证据", "size": 12,
              "color": "C7D8D2", "spc": 0.5}])
    textbox(s, 0.9, 1.80, 7.8, 2.5,
            [{"text": "把 Vibe Mathing", "size": 46, "bold": True, "color": "F7F4EC", "line": 1.04},
             {"text": "做成可审计的科研生产系统", "size": 38, "bold": True, "color": "F7F4EC", "line": 1.12}])
    textbox(s, 0.94, 4.30, 8.6, 0.5,
            [{"text": "四个核心特点 × 逐条盘上证据  ·  古法 AI4Math 对照（S14 / 投影度量论）", "size": 14.5,
              "color": "D4E2DD", "line": 1.2}])
    rect(s, 0.95, 4.92, 1.45, 0.03, fill="5C8F82")
    textbox(s, 0.94, 5.10, 8.0, 0.34,
            [{"text": "工作区干净  ·  独立审稿  ·  逻辑链自包含  ·  全流程自动", "size": 12.5,
              "color": "E3C27C", "bold": True}])
    textbox(s, 0.94, 5.66, 7.5, 0.42,
            [{"runs": [("汇报人：", {"color": "9DB5AF"}),
                       ("于家祺", {"color": "F7F4EC", "bold": True, "size": 17})], "size": 13.5}])
    textbox(s, 0.94, 6.15, 7.6, 0.34,
            [{"runs": [("项目仓库：", {"color": "9DB5AF"}),
                       ("https://github.com/yujake/Incubator", {"color": "E3C27C", "bold": True})], "size": 12.5}])
    textbox(s, 0.94, 6.64, 7.5, 0.28,
            [{"text": "2026.12  ·  真实运行  ·  原始证据  ·  可复算  ·  证据报告见 temp/pptrework/evidence/", "size": 9.6,
              "color": "9DB5AF"}])
    notes(s, """开场（约 30 秒）：这份 PPT 不再按“功能清单”组织，而是按业主的四个核心特点组织：工作区干净、独立审稿、逻辑链自包含、全流程自动。每个特点给 3 页：1 页结论 + 2 页可复算证据（盘上文件、数字、逐字引文）。
对照物有两个：古法 S14 图论论文工作区（C:\\Users\\ysc20\\Desktop\\图论论文及相关文件）与古法《投影度量论》（C:\\Users\\ysc20\\Desktop\\投影度量论）。所有证据报告在 D:\\Incubator\\temp\\pptrework\\evidence\\，可逐条复算。
封面：汇报人于家祺；项目仓库 https://github.com/yujake/Incubator。""")
    return s


# ============================================================ 02 one-page map
def s02(prs):
    s = blank(prs)
    _chrome(s, "00 · 一页看懂", "一页看懂：古法的四个痛点 ↔ agentflow 的四个特点",
            "不是“更会聊天的数学家”：把想法 → 手稿 → 验证 → 审稿 → 成文，做成有角色、有证据、有门的流水线。", page=2)
    headers = ["古法 AI4Math 的真实痛点（盘上证据）", "agentflow 的核心特点", "证据页"]
    xs = [0.72, 4.85, 11.30]
    ws = [4.05, 6.38, 1.28]
    y = 2.00
    for h, x, w in zip(headers, xs, ws):
        textbox(s, x, y, w, 0.28, [P(h, size=9.2, color=MUTED, bold=True)])
    y += 0.34
    rows = [
        ("文件散乱、版本失控：S14 的 analysis 26 个文件平铺、0 子目录、7 个计划产物缺 5 个",
         "特点一｜工作区干净：文献库 / 各角色手稿 / code 代码库，各有唯一落点", "P07–09"),
        ("自审自改、假修复：投影度量论 11 份内部 AI 审稿 393 条意见 19 fatal，仍有假定理与 7 份残留文档",
         "特点二｜独立审稿：V 独立签 + H 28 轮闭环，拦下定义缺口、拒放行降级版", "P10–12"),
        ("逻辑链不清、引用不闭合：S14 45 页与 T_11 三口径；投影 P5 依赖 in-preparation companion",
         "特点三｜处处有手稿根据：MAPPING 10 行、五步回查、引用自包含", "P13–15"),
        ("用户要一直守盘指挥：S14 8h09m / 5 agents / 15 轮审稿；还曾押错方向、被幻觉带偏",
         "特点四｜全流程自动：给一个研究方向，raw 连续跑 8h57m、1,810 次调用、H 26 轮", "P16–18"),
    ]
    for i, (pain, feat, pg) in enumerate(rows):
        yy = y + i * 0.92
        rrect(s, 0.72, yy, 11.9, 0.82, fill=PAPER2 if i % 2 == 0 else "FFFFFF", line=LINE, r=0.07)
        textbox(s, 0.90, yy + 0.10, 3.95, 0.68, [P(pain, size=8.7, color=INK2, line=1.25)])
        rect(s, 4.84, yy + 0.12, 0.035, 0.58, fill=EMERALD)
        textbox(s, 5.02, yy + 0.10, 6.0, 0.68, [P(feat, size=8.9, color=INK, bold=True, line=1.25)])
        chip(s, 11.34, yy + 0.24, 1.10, 0.32, pg, fill=EMERALD, color="FFFFFF", size=8.6)
    y2 = 5.98
    rrect(s, 0.72, y2, 11.9, 0.84, fill=INK, r=0.1)
    textbox(s, 0.96, y2 + 0.10, 11.4, 0.66,
            [{"runs": [("阅读方式  ", {"color": GOLD2, "bold": True}),
                       ("每个特点 = 1 页结论 + 2 页证据；证据全部来自盘上台账/原文件，附路径与行号。", {"color": "E6EFEA"}),
                       ("  诚实边界见 P19：7 pass + 1 na 不是 8/8；raw 有 3 次人工插话、收口由 operator 完成；审校还有 G10 残留。", {"color": "E3C27C", "bold": True})],
              "size": 9.6, "line": 1.35}])
    notes(s, """这一页是目录，也是论点：四个痛点分别对应四个特点和 9 页证据（每个特点 3 页）。古法证据来自两份桌面材料：S14 图论论文工作区（80 文件/43 md/15 份 review/8h09m/45 页终稿）与《投影度量论》（3,844 文件/11 卷+11 论文/11 份内部 AI 审稿/393 条意见/19 fatal）。新系统证据来自 projects/my-research-7（已导出 demo/my-research-6）：10 页论文、H 28 轮 accepted、closing 7 pass+1na、8h57m raw 自主循环 + 后续收口。
提醒：P19 会把所有不利读数（raw exit5、operator 收口、G10 round29 rejected、mapping 残留）一次讲清，不把“能复算的证据”说成“零缺陷”。""")
    return s


# ============================================================ 03 old method workflow
def s03(prs):
    s = blank(prs)
    _chrome(s, "01 · 古法 AI4Math", "古法 AI4Math：用户对着通用 agent 反复下指令，改稿靠自审",
            "S14 图论论文工作区 +《投影度量论》：两个真实旧工作区，共 3,924 个文件。", page=3)
    # loop diagram
    steps = [("用户下指令", "改题/改稿/补证明/点名错误"), ("通用 agent 改稿", "同一模型写 + 同一模型自审"),
             ("自审称『已修复』", "REVIEW.md / 审稿报告"), ("用户发现不对", "再下指令 / 亲自纠正")]
    xs = [0.72, 3.78, 6.84, 9.90]
    y = 2.05
    for i, (h, sub) in enumerate(steps):
        rrect(s, xs[i], y, 2.62, 0.82, fill="FBF3EF" if i != 2 else "FFFFFF", line=LINE, r=0.09)
        textbox(s, xs[i] + 0.18, y + 0.10, 2.3, 0.3, [P(h, size=10.0, color=INK, bold=True)])
        textbox(s, xs[i] + 0.18, y + 0.42, 2.3, 0.32, [P(sub, size=8.0, color=MUTED, line=1.2)])
        if i < 3:
            textbox(s, xs[i] + 2.66, y + 0.22, 0.36, 0.32, [P("→", size=17, color=RUST, bold=True)])
    textbox(s, 9.90, y + 0.92, 2.62, 0.28, [P("↺ 回到第一步，循环 N 轮", size=8.4, color=RUST, bold=True)])
    # stats band
    stats = [("80", "S14 文件 / 43 md", "15 份 review · 5 agents · 8h09m · 45 页终稿"),
             ("3,844", "投影度量论文件", "11 卷 + 11 篇论文 · 11 份内部 AI 审稿"),
             ("0", "原始对话记录", "旧法“用户如何指挥”只有文档自述，无 session 原话")]
    for i, (b, l, sub) in enumerate(stats):
        kpi(s, 0.72 + i * 4.06, 3.22, 3.84, 1.32, b, l, sub, accent=RUST if i < 2 else GOLD, bigs=26, fill="FBF3EF")
    # quotes
    quote(s, 0.72, 4.82, 5.82, 1.42,
          "“部分修复实际是‘声称修复’——改了措辞但未解决根因。”", "B\\Claude数学研究方法指引.md:1119（自述）", tsize=9.2)
    quote(s, 6.78, 4.82, 5.84, 1.42,
          "“本轮修改修复了旧版多个问题……但引入了 3 个新的致命问题。”", "S\\review\\final_recheck.md:282（确证）", tsize=9.2)
    textbox(s, 0.72, 6.40, 11.9, 0.46,
            [{"runs": [("一句话  ", {"color": RUST, "bold": True}),
                       ("古法不是不努力——它的“复审”与产出者同源、且没有可核的版本/证据台账；用户成了最后一道校验器，只能反复下指令。", {"color": INK})],
              "size": 9.4}])
    notes(s, """古法 AI4Math 的工作流：用户反复下指令 → 通用 agent 改 → 同一工作流自审/写 REVIEW → 用户发现不对再下指令。S14 全树 80 文件 5.95MB，其中 43 md、15 份 review、5 个 agent 并行，8h09m；目标 ≤15 页最后做成 45 页。投影度量论 3,844 文件、11 卷 + 11 篇论文、11 份内部 AI 审稿。
诚实说明：旧法的“用户纠正/用户守盘”内容全部来自方法指引的转述（0 个原始对话/session 文件），PPT 里凡属自述的都标注（自述）；盘上可复算的（文件数、mtime、页数、哈希、审稿报告原文）标（确证）。""")
    return s


# ============================================================ 04 old pain panorama
def s04(prs):
    s = blank(prs)
    _chrome(s, "01 · 古法 AI4Math", "古法痛点全景：修-审死循环、完成抢跑、版本与方向失控",
            "每一个数字都来自 S14 盘上原文或《投影度量论》审稿/修订记录；引文逐字。", page=4)
    items = [
        ("完成抢跑", "21:15", "“状态：✅ 完成”", "22:07 终审：3 致命 + 5 严重 + 6 中等", "22:39 终稿之后无复审；审稿行号 1334/1677 对不上终稿", "工作报告.md:3；final_recheck.md:280-288", RUST),
        ("假修复", "11→4+2", "第三轮审稿 11 条，初期“修”8 条", "第四轮：4 条仅改措辞、2 条遗漏", "“声称修复但实际未改”", "方法指引.md:1233,1225", RUST),
        ("文件散乱", "26 / 0", "analysis 26 个文件、0 个子目录", "7 个计划产物缺 5；archive 空", "无 README/INDEX；前置文档全语料 0 命中", "cycle_0_plan.md; state_map_cycle0.md:4", RUST),
        ("口径漂移", "3 个值", "T_11^lex：{11,12,13}→{3,10,11}→{4,10,11}", "S-类 1 个 vs 6 个，文档自写“存在不一致!”", "λ 第二分量三处口径相反", "counterexample_hstar_structure.md:89-95; cycle_0_manifest.md:32-34", RUST),
        ("方向反复", "17 min", "15:53 主证明路径=“重新编号”", "16:10 comparison=“λ-竞争”", "全称命题从“已被证伪”又回终稿", "final_synthesis.md:44; comparison.md:67-69", RUST),
        ("规模失控", "≤15→45", "目标 ≤15 页", "终稿 45 页 / 2,875 行；页数读数 21/22/27/43/45", "8h09m · 5 agents · 15 份 review", "refactored_paper.pdf /Count 45; 工作报告.md:56", RUST),
    ]
    for i, (tag, big, l1, l2, l3, src, col) in enumerate(items):
        colx = 0.72 + (i % 3) * 4.03
        rowy = 1.98 + (i // 3) * 2.22
        rrect(s, colx, rowy, 3.84, 2.05, fill="FBF3EF" if i % 2 == 0 else "FFFFFF", line=LINE, r=0.09)
        chip(s, colx + 0.18, rowy + 0.14, 0.82, 0.25, tag, fill=col, color="FFFFFF", size=8.0)
        textbox(s, colx + 0.18, rowy + 0.44, 3.4, 0.42, [P(big, size=19, color=col, bold=True, font=SERIF, line=1.0)])
        textbox(s, colx + 0.18, rowy + 0.88, 3.48, 0.86,
                [P(l1, size=8.5, color=INK, bold=True, line=1.25, after=2),
                 P(l2, size=8.3, color=INK2, line=1.25, after=2),
                 P(l3, size=8.1, color=MUTED, line=1.22)])
        textbox(s, colx + 0.18, rowy + 1.74, 3.48, 0.24, [P(src, size=6.8, color=MUTED2, font=MONO)])
    textbox(s, 0.72, 6.58, 11.9, 0.4,
            [{"runs": [("再看《投影度量论》", {"color": RUST, "bold": True}),
                       ("：11 卷 + 11 篇论文、3,844 文件；11 份内部 AI 审稿 393 条意见（19 fatal / 97 severe），仍有假定理、假证明与 7 份残留文档——不是“没人审”，是“内部审、无外部独立审、未闭环”。详见 P10。", {"color": INK2})],
              "size": 8.7}])
    notes(s, """六格痛点，盘上都有原文：
1) 完成抢跑：工作报告 21:15 已写完成，final_recheck 22:07 才给 3 致命+5 严重，终稿 22:39，之后再无审稿。
2) 假修复：第三轮 11 条，初期修 8 条；第四轮发现 4 条仅改措辞、2 条遗漏（方法指引自述）。
3) 文件散乱：analysis 26 文件/0 子目录、7 个计划产物缺 5、archive 0，无 README/INDEX。
4) 口径漂移：同一 T_11^lex 三个值；S-类 1 vs 6，文档自己写“存在不一致!”。
5) 方向反复：主证明路径 15:53→16:10 从重新编号翻 λ-竞争；全称命题曾被宣布证伪，终稿又写回。
6) 规模：目标≤15页→45页；行数 1502→2675/2875；8h09m/5 agents/15 份 review。
最后一行桥到《投影度量论》：内部 AI 审稿不是外部独立审稿，报告有 sha 但 8/11 与留存快照一致，且有假定理残留。""")
    return s


# ============================================================ 05 macro 1
def s05(prs):
    s = blank(prs)
    _chrome(s, "02 · 我们做了什么（1/2）", "把 Vibe Mathing 规范化、自动化：一条有角色、有边、有账的科研流水线",
            "11 个角色 · 68 个动作 · 16 张表 · 追加式事件流 15,384 行；所有权限走固定的边，所有产出落固定的账。", page=5)
    # pipeline band
    flow = [("M", "主控", "派活 / 看树 / 收工"), ("D / F / E / C", "研究·证明·实验·分析", "出稿、出数、出报告"),
            ("B / V", "登记·验证", "入库 · 3/3 签"), ("G / H", "成文·审稿", "写论文 · 逐轮复审"), ("门", "收工门", "七格现算 + 1 na")]
    fw = 2.28
    for i, (a, b, c) in enumerate(flow):
        x = 0.72 + i * 2.42
        rrect(s, x, 1.98, 2.22, 0.86, fill=INK if i in (0, 4) else MINT, line=None, r=0.09)
        textbox(s, x + 0.14, 2.06, 1.98, 0.3, [P(a, size=10.4, color=GOLD2 if i in (0, 4) else EMERALD, bold=True)])
        textbox(s, x + 0.14, 2.34, 1.98, 0.26, [P(b, size=8.2, color="E6EFEA" if i in (0, 4) else INK, bold=True)])
        textbox(s, x + 0.14, 2.58, 1.98, 0.24, [P(c, size=7.4, color="C7D8D2" if i in (0, 4) else MUTED)])
        if i < 4:
            textbox(s, x + 2.22, 2.22, 0.22, 0.26, [P("→", size=13, color=EMERALD, bold=True)])
    # left role table
    rrect(s, 0.72, 3.04, 6.05, 2.86, fill="FFFFFF", line=LINE, r=0.1)
    textbox(s, 0.94, 3.14, 5.6, 0.28, [P("角色与固定落点（实际工作区命名）", size=9.6, color=EMERALD, bold=True)])
    roles = [
        ("A 文献检索", "library/ 21 号目录 · data/literature.json 21 行"),
        ("B 登记 / 收录", "manuscripts/B 110 份 · statements 403 · relations 378"),
        ("C 关系分析", "manuscripts/C 9 份 · analysis_reports 9"),
        ("D 研究 / F 攻坚", "manuscripts/D 1 · manuscripts/F 19 · attack_plans 1"),
        ("E 数值 / 穷举实验", "manuscripts/E 119 · code/exp 109 · experiments 120"),
        ("G 成文 / H 审稿", "manuscripts/G 1 · out/package 33 · review_findings 28"),
        ("V 验证 / L 形式化", "verifications 60 · out/vsigns 55 签 · code/formal 1 Lean"),
        ("M 主控", "tasks 339 · runs 84 · sessions 6 · events 15,384"),
    ]
    for i, (a, b) in enumerate(roles):
        yy = 3.44 + i * 0.295
        textbox(s, 0.94, yy, 1.66, 0.26, [P(a, size=8.4, color=INK, bold=True)])
        textbox(s, 2.64, yy, 4.0, 0.26, [P(b, size=8.2, color=INK2)])
    # right: real dispatch chain
    rrect(s, 6.98, 3.04, 5.64, 2.86, fill="EEF5F1", line=LINE, r=0.1)
    textbox(s, 7.2, 3.14, 5.2, 0.28, [P("本次 63 条真实派活：只走权限边（不是想叫谁叫谁）", size=9.6, color=EMERALD, bold=True)])
    textbox(s, 7.2, 3.46, 5.2, 0.25, [P("盘上 63 条 action=\"\" 的工作任务，按 called_by 统计：", size=8.2, color=MUTED)])
    chains = [("M", "→ G ×18 · B ×11 · H ×2 · C ×1 · D ×1", 2.9),
              ("G", "→ H ×19（写稿的父自己送审）", 6.0),
              ("D", "→ F ×1 · B ×2（研究侧派证明/登记）", 0.9),
              ("B / F", "→ V ×6 / ×2（送审由产出侧发起）", 0.9),
              ("E", "本次 0 次（无新数值实验；继承 120 条实验）", 0.9)]
    # simple stacked bars
    bx, by, bw = 7.2, 3.82, 5.16
    rows = [("M → G", 18, EMERALD), ("G → H", 19, EMERALD), ("M → B", 11, GOLD), ("B → V", 6, GOLD),
            ("M→H/C/D", 4, MUTED2), ("D→F/B", 3, MUTED2), ("F → V", 2, MUTED2)]
    for i, (lab, n, col) in enumerate(rows):
        yy = by + i * 0.255
        textbox(s, bx, yy, 0.82, 0.22, [P(lab, size=7.8, color=INK2, font=MONO)])
        rect(s, bx + 0.86, yy + 0.05, 0.30 + n * 0.115, 0.14, fill=col)
        textbox(s, bx + 0.86 + 0.34 + n * 0.115, yy, 0.36, 0.22, [P(str(n), size=7.8, color=INK, bold=True)])
    textbox(s, 7.2, 5.62, 5.2, 0.24, [P("M 不直接派 F/V/E；F 由 D 派、V 由 B/F 派、H 由 G 派 —— 边是代码表，不是习惯。", size=7.8, color=MUTED)])
    # bottom band
    rrect(s, 0.72, 6.06, 11.9, 0.68, fill=PAPER2, line=LINE, r=0.08)
    textbox(s, 0.94, 6.15, 11.4, 0.52,
            [{"runs": [("可复算  ", {"color": EMERALD, "bold": True}),
                       ("每个角色只在自己的落点写文件；每条任务有 task_id / parent / outcome；每步 prompt、调用、花费、产出都进 events/sessions/runs——下一轮不是从“记忆”恢复，而是从台账重放。", {"color": INK2})], "size": 8.9}])
    notes(s, """宏观第一页：系统不是“一个提示词+一堆角色名”，而是有固定边和固定落点的流水线。11 个角色（A 文献、B 登记、C 分析、D 研究、E 实验、F 攻坚、G 成文、H 审稿、V 验证、L 形式化、M 主控）、68 个动作、16 张表。
本次真实派活 63 条：M→G18/B11/H2/C1/D1；G→H19；D→F1/B2；B→V6；F→V2；E 本次 0 次（继承 120 条实验）。M 并不直接派 F/V/E。这一点与 PPT 的“多角色”印象相反但盘上如此，如实展示。
所有数字可在 demo/my-research-6 的 data/tasks.json、events.jsonl、out/task* 复算。""")
    return s


# ============================================================ 06 macro 2
def s06(prs):
    s = blank(prs)
    _chrome(s, "02 · 我们做了什么（2/2）", "四道保险：把“我说我做完了”变成“每一步都能被复算”",
            "证据五元位 → 四级；V 签绑正文 sha；H 审稿闭环；八格五态收工门 + 可重放的工作区。", page=6)
    cards = [
        ("01", "证据分级：五元位 → 四级", "来源 / 陈述 / 证明 / 复核 / 机器",
         ["403 条 statements：376 not_applicable · 24 pre_theorem · 2 theorem",
          "pre_theorem = V 逐行审过的文本证明；theorem = 另有 Lean 或穷举证书",
          "不能自动升级：没有签/没有机核就不许写 theorem"], EMERALD),
        ("02", "V 签：绑正文 sha，不绑“标题”", "独立验证角色，只读稿件",
         ["3/3 连续「成立」才发签；签信封 out/vsigns/<sha>.json",
          "同一份稿 2 分钟翻案：v-000010 成立 → v-000011 有毛病（同 sha）",
          "55 签 = 52 继承 + 3 本次新签；1 份旧签 withdrawn"], EMERALD),
        ("03", "H 审稿：独立角色 + 逐轮绑版", "只读审校，不许自己改稿",
         ["本轮 H 28 轮 / 审稿台账 43 行 / 28 findings（21 fixed·5 wontfix·2 superseded·0 open）",
          "每轮判词绑 main.tex sha；审校期间换版会另开 finding",
          "第 27 轮 2 条 warning → G 改 → 第 28 轮 accepted"], EMERALD),
        ("04", "收工门 + 事件重建", "八格 · 五态 · 可重放",
         ["pass / fail / unknown / na / blocked_pending_fix；exit 0/1/2",
          "本次 7 pass + 1 na（literature_pending）→ pass（exit 0）",
          "16 表由 15,384 行 events 重建；ARTIFACTS 168 行 / 97 路径，97/97 sha 对盘"], EMERALD),
    ]
    for i, (num, head, sub, lines, col) in enumerate(cards):
        x = 0.72 + (i % 2) * 6.01
        y = 1.98 + (i // 2) * 2.06
        rrect(s, x, y, 5.84, 1.9, fill="FFFFFF", line=LINE, r=0.09)
        textbox(s, x + 0.2, y + 0.12, 0.5, 0.3, [P(num, size=12.5, color=GOLD, bold=True, font=SERIF)])
        textbox(s, x + 0.78, y + 0.12, 4.9, 0.3, [P(head, size=10.4, color=INK, bold=True)])
        textbox(s, x + 0.78, y + 0.42, 4.9, 0.26, [P(sub, size=8.2, color=EMERALD, bold=True)])
        textbox(s, x + 0.24, y + 0.76, 5.36, 1.05,
                [B([(t, {})], size=8.25, line=1.28, after=2) for t in lines])
    textbox(s, 0.72, 6.16, 11.9, 0.72,
            [{"runs": [("边界先行  ", {"color": RUST, "bold": True}),
                       ("这些机制能保证“每一步有记录、能回查、能被推翻后改写”，不保证“AI 永不出错”。本轮 H 留了 5 条 wontfix；documents 是 accepted/28 轮，但 15:39 的 review.report（round 29）仍因 8 条历史 finding 缺 line 字段被判 rejected——P19 披露，不写成“审校全绿”。", {"color": INK2})],
              "size": 8.8, "line": 1.35}])
    notes(s, """宏观第二页：四道保险。
1) 五元位→四级：403 条里 376 not_applicable、24 pre_theorem、2 theorem；本次主定理是 pre_theorem（V 3/3 文本证明），不是 Lean 定理；Lemma 3.2 才是 Lean/穷举 theorem 级。
2) V 签绑正文 sha：v-000010 与 v-000011 针对同一 sha cc3e810b 的同一份稿，2 分钟内从成立翻有毛病——签不是盖在标题上；签只由 V 发，产出者 F 只管写。
3) H 独立审稿：H 是只读角色，不能自己改稿；28 轮、43 行台账、28 findings（21 fixed/5 wontfix/2 superseded/0 open）。本轮有 5 条 wontfix，不是每条意见都改。
4) 八格+事件重建：7 pass + 1 na → pass exit0；16 表由 events 重建；ARTIFACTS 168 行/97 路径 97/97 对盘。
诚实边界：documents accepted(round 28) 与 review.report(round 29, rejected/G10: 8 条历史 finding line=null) 口径冲突；报告里如实列出，不称审校全绿。""")
    return s


# ============================================================ 07 feature 1 overview
def s07(prs):
    s = blank(prs)
    _chrome(s, "03 · 特点一｜工作区干净", "特点一｜工作区干净整洁：三类资产，各有唯一落点",
            "文献库 library/ · 各角色手稿 manuscripts/<角色>/ · code 代码库 code/；外加 out/data/verifications/runs/sessions 的固定分区。", page=7)
    cats = [
        ("文献库", "library/ + data/literature.json",
         ["21 条文献 ↔ 21 个号目录 ↔ 21 PDF + 21 TXT",
          "21/21 PDF 的 sha256 与字节数对得上台账；62 个去重键",
          "引用关系 378 条；A 只往 library/ 与文献台账写"], EMERALD),
        ("各角色手稿", "manuscripts/<B|C|D|E|F|G>/",
         ["259 份 = B110 · E119 · F19 · C9 · G1 · D1",
          "按角色分目录、按稿族编号；manuscripts/ 根下 0 个文件",
          "正文 sha / 签块 / 血缘都在稿上，B 收录、V 签认稿"], GOLD),
        ("code 代码库", "code/exp/ + code/formal/",
         ["110 份 = 109 个 .py + 1 个 .lean",
          "120 条 experiments → 110 条不同 code_path，0 个孤儿 .py",
          "脚本、参数、读数、日志按 exp 编号对应"], EMERALD),
    ]
    for i, (head, path, lines, col) in enumerate(cats):
        x = 0.72 + i * 4.03
        rrect(s, x, 1.98, 3.84, 2.22, fill="FFFFFF", line=LINE, r=0.1)
        rect(s, x, 1.98, 3.84, 0.06, fill=col)
        textbox(s, x + 0.22, 2.14, 3.4, 0.32, [P(head, size=12.0, color=INK, bold=True)])
        textbox(s, x + 0.22, 2.48, 3.4, 0.26, [P(path, size=7.8, color=MUTED, font=MONO)])
        textbox(s, x + 0.22, 2.84, 3.42, 1.25,
                [B([(t, {})], size=8.4, line=1.3, after=3) for t in lines])
    # numbers band
    nums = [("1,204", "文件 / 158.37 MB"), ("12", "一级目录 + 6 个根系统文件"), ("0", "根目录散落工作文件"),
            ("0", ".tmp/.bak/-copy/scratch/draft"), ("545", "out/ 产物文件 / 14 子目录"), ("168", "ARTIFACTS 行 / 97 路径")]
    for i, (b, l) in enumerate(nums):
        x = 0.72 + i * 2.0
        rrect(s, x, 4.36, 1.88, 0.88, fill=PAPER2, line=LINE, r=0.08)
        textbox(s, x + 0.14, 4.43, 1.6, 0.4, [P(b, size=19, color=EMERALD, bold=True, font=SERIF, line=1.0)])
        textbox(s, x + 0.14, 4.84, 1.64, 0.34, [P(l, size=7.2, color=MUTED, line=1.15)])
    textbox(s, 0.72, 5.38, 11.9, 0.5,
            [{"runs": [("对照  ", {"color": RUST, "bold": True}),
                       ("S14 的 analysis 是一个 26 个文件平铺、0 子目录、无 README/INDEX、7 个计划产物缺 5 个的目录（P08 现场）。", {"color": INK}),
                       ("  新工作区不是“多写几个文件”，而是每个文件有主人、有编号、有 sha、有台账。", {"color": EMERALD, "bold": True})],
              "size": 9.2}])
    textbox(s, 0.72, 5.86, 11.9, 0.55,
            [P("可核口径：以上为 demo/my-research-6 盘上实测（1,204 文件 / 12 一级目录 / 根 6 个系统文件）；15/15 计数器与表行数一致；ARTIFACTS 168 行取每路径最新一行共 97/97 sha 对盘。", size=8.2, color=MUTED)])
    notes(s, """特点一结论页：工作区干净，三类资产有唯一落点。
- 文献库 = library/（21 号目录，21 PDF + 21 TXT）+ data/literature.json（21 行）；21/21 PDF sha/字节对台账。
- 各角色手稿 = manuscripts/B110 · E119 · F19 · C9 · G1 · D1 = 259 份；根下 0 文件。
- 代码库 = code/exp 109 py + code/formal 1 lean；120 实验→110 条 code_path，0 孤儿。
外部：out 545 文件/14 子目录；data 16 表 + events 15,384；verifications 60；runs 84；sessions 6。全盘 1,204 文件、158.37MB；根上 6 个系统文件，0 散落，0 tmp/bak/draft。
对照 S14 analysis：26 文件/0 子目录，一个 analysis 里一团糟（下页现场）。""")
    return s


# ============================================================ 08 S14 analysis mess
def s08(prs):
    s = blank(prs)
    _chrome(s, "03 · 特点一｜证据 1/2", "证据｜S14 analysis：26 个文件平铺、0 个子目录、7 个计划缺 5 个",
            "同一道图论题，旧流程把所有分析文档与脚本都堆在 analysis/ 一层，没有入口也没有索引。", page=8)
    for i, (b, l, sub) in enumerate([
            ("26 / 0", "文件 / 子目录", "22 md + 4 py · 396 KB · 7,904 行"),
            ("7 → 5", "计划产物 → 缺失", "cycle_0_plan 列的 7 个输出，5 个不存在"),
            ("7", "带 final/complete 的名字", "cycle_0_final · final_synthesis · gap_closed_final …"),
            ("1 / 3", "manifest / 应有 cycle 目录", "只有 cycle_0_manifest；cycle_1/2 的 manifest 与目录均为 0")]):
        kpi(s, 0.72 + i * 3.05, 1.98, 2.86, 1.34, b, l, sub, accent=RUST, fill="FBF3EF", bigs=25)
    # tree box
    rrect(s, 0.72, 3.50, 7.0, 2.98, fill=INK, r=0.1)
    tree = [
        "S14_renumbering_20260730/",
        "├─ analysis/   ← 26 files, 0 subdirs (22 md + 4 py, 396 KB)",
        "│   ├─ cycle_0_manifest.md        ← 唯一 manifest；cycle_1/2 缺",
        "│   ├─ cycle_0_final.md · final_synthesis.md · gap_closed_final.md",
        "│   ├─ swap_complete_analysis.md  (49 KB / 865 行)",
        "│   ├─ analyze_counterexample.py  (26 KB)  ·  analyze_v2.py (10 KB)",
        "│   └─ search_indeg2.py           (30 KB；code/ 另有不同版)",
        "├─ code/ 6 (含 3 pyc) · data/ 7 · review/ 15 份 md",
        "├─ archive/   ← 0 个对象（备份铁律落空）",
        "└─ paper/     main_paper_final (27 页) / refactored (45 页) / path_A / path_B",
    ]
    textbox(s, 0.96, 3.66, 6.6, 2.7,
            [{"text": t, "size": 8.0, "color": "D7E4DF", "font": MONO, "line": 1.34} for t in tree])
    # right quotes
    quote(s, 7.94, 3.50, 4.70, 1.34,
          "“state_map_cycle0.md:4 的前置文档…前三个全语料 0 命中”", "证据报告 old_pains.md §1.2（实测 grep 0 命中）", tsize=8.7)
    quote(s, 7.94, 4.96, 4.70, 1.10,
          "“哪个是终稿？要读 4 份文档才知道。”", "S14 paper/ 同时 4 套稿（27/45 页等）", tsize=8.9)
    quote(s, 7.94, 6.12, 4.70, 0.72,
          "T_11^lex：{11,12,13} → {3,10,11} → {4,10,11}", "同一量三份文档三个值（确证）", tsize=8.0)
    notes(s, """特点一证据页 1/2：旧法 S14 analysis 现场。
- 26 个文件平铺、0 个子目录（22 md + 4 py，396 KB / 7,904 行）；无 README/INDEX。
- cycle_0_plan 7 个输出缺 5；archive 空；只有 cycle_0 manifest，没有 cycle_1/2 的 manifest 或 cycle_N 目录。
- 7 个名字带 final/complete/breakthrough；同一 T_11^lex 三个值；search_indeg2.py 在 analysis 与 code 各一份且哈希不同。
- 论文目录并存 main_paper_final(27页)、refactored(45页)、path_A、path_B；终稿之后 16:00 还有新搜索。
这不是审美，是读的人不知道先读谁、哪版最新、哪条能信。""")
    return s


# ============================================================ 09 new workspace tree + verifiability
def s09(prs):
    s = blank(prs)
    _chrome(s, "03 · 特点一｜证据 2/2", "证据｜新工作区：12 个一级目录各归其位，根上 0 个散落文件",
            "demo/my-research-6（= projects/my-research-7 完美工作区导出）盘上实测：1,204 文件 / 158.37 MB；15/15 计数器一致、97/97 产物 sha 对盘。", page=9)
    rrect(s, 0.72, 1.98, 6.12, 4.42, fill=INK, r=0.1)
    tree = [
        "demo/my-research-6/",
        "├─ README.md · AGENT-PROFILES.md · ARTIFACTS.jsonl",
        "├─ budget.json · DOC-SIGNATURES.jsonl · .agentflow-workspace  (6 系统文件)",
        "├─ library/        21 号目录 = 21 PDF + 21 TXT  (10.1 MB)",
        "├─ manuscripts/    B110 E119 F19 C9 G1 D1 = 259 份  (0.83 MB)",
        "│   └─ 按角色分目录、按稿族编号；根下 0 散落",
        "├─ code/           exp/ 109 .py + formal/ 1 .lean = 110  (1.28 MB)",
        "├─ out/            package 33 · vsigns 56 · tasks 62 · exp-logs 119 …",
        "│                  545 files / 14 subdirs  (4.64 MB)",
        "├─ data/           16 张表 + events.jsonl (15,384 行) + counters",
        "├─ verifications/  23 stmt 台账 + pending 32 + reviews 5 = 60",
        "├─ runs/ 84 · sessions/ 6 · work/ 4 · notes/ 7 · doc-signatures/ 5",
        "├─ out/package/    main.tex (sha f24375cc…, 10 页) · main.pdf",
        "│                  MAPPING.json (10 行) · COMPILE-RECEIPT.json",
        "└─ .miktex/        39 files（编译缓存，非研究资产；隐藏）",
    ]
    textbox(s, 0.96, 2.14, 5.72, 4.12,
            [{"text": t, "size": 7.9, "color": "D7E4DF" if i else "F7F4EC", "font": MONO, "line": 1.33,
              "bold": i == 0} for i, t in enumerate(tree)])
    # right comparison table
    textbox(s, 7.02, 1.98, 5.6, 0.28, [P("对照：S14 乱在哪里 ↔ 新工作区怎么收", size=9.6, color=EMERALD, bold=True)])
    cols = ["维度", "S14 旧工作区", "新工作区（实测）"]
    xs = [7.02, 8.30, 10.42]
    ws = [1.22, 2.08, 2.2]
    yy = 2.34
    for c, x, w in zip(cols, xs, ws):
        textbox(s, x, yy, w, 0.25, [P(c, size=8.0, color=MUTED, bold=True)])
    yy += 0.28
    rows = [
        ("入口", "无 README/INDEX；前置文档 0 命中", "README 30 KB + ARTIFACTS 168 行"),
        ("手稿", "md/tex/py 混放；4 套终稿并存", "259 份按 6 角色；稿号命名"),
        ("代码", "search_indeg2.py 两份不同", "110 份；120 实验=110 code_path，0 孤儿"),
        ("文献", "无文献台账；引用靠文末 4 条", "21↔21↔42；21/21 sha 对台账"),
        ("产物", "无 sha 台账；版本靠 mtime", "168 行/97 路径；97/97 sha 对盘"),
        ("统计", "无计数器；页数 5 种读数", "15/15 计数器一致；15,384 events 可重放"),
    ]
    for i, (a, b, c) in enumerate(rows):
        if i % 2 == 0:
            rrect(s, 6.98, yy - 0.01, 5.64, 0.55, fill=PAPER2, r=0.04)
        textbox(s, 7.04, yy + 0.03, 1.18, 0.48, [P(a, size=8.2, color=INK, bold=True)])
        textbox(s, 8.30, yy + 0.03, 2.0, 0.5, [P(b, size=7.7, color=RUST, line=1.2)])
        textbox(s, 10.42, yy + 0.03, 2.16, 0.5, [P(c, size=7.7, color=EMERALD, line=1.2, bold=True)])
        yy += 0.57
    textbox(s, 7.02, yy + 0.08, 5.6, 0.5,
            [P("可复算：python -B temp/pptrework/evidence/_verify_counts.py（见证据报告 workspace_clean.md §6）", size=7.2, color=MUTED2, font=MONO)])
    textbox(s, 0.72, 6.52, 11.9, 0.3,
            [{"runs": [("结论  ", {"color": EMERALD, "bold": True}),
                       ("旧法缺的不是“多一个文件夹”，而是每个文件的唯一归属、版本身份与台账对账；新工作区把这三件事变成目录规则。", {"color": INK})], "size": 9.0}])
    notes(s, """特点一证据页 2/2：新工作区地图 + 对照。
实测（evidence/workspace_clean.md）：1,204 文件 / 158.37MB；12 个一级目录 + 6 个根系统文件；根上 0 散落，全盘 0 个 .tmp/.bak/-copy/scratch/draft。
- library/: 21 号目录、21 PDF + 21 TXT；data/literature.json 21 行、62 去重键；21/21 PDF sha 与字节对得上。
- manuscripts/: 259 份 = B110 E119 F19 C9 G1 D1；无 manuscripts/A（A 产出是文献与 library）。
- code/: 110 = 109 py + 1 lean；120 实验→110 条不同 code_path，0 孤儿 py。
- out/: 545 files/14 subdirs；ARTIFACTS 168 行 / 97 路径，97/97 sha 对盘；15/15 计数器与表行数一致。
- 毛边（报告 §5）：code_hash 111/120、稿 sha 20/119、exhaustion 44/47 是子集读数；不把 120/120 说过头。""")
    return s


# ============================================================ 10 feature 2 overview + projection case
def s10(prs):
    s = blank(prs)
    _chrome(s, "04 · 特点二｜独立审稿", "特点二｜产出有独立审稿：先看旧法的“内部审稿”为什么不够",
            "《投影度量论》：不是没人审——有 11 份内部 AI 审稿、393 条意见（19 fatal / 97 severe），却没有外部独立评审，也没有闭环。", page=10)
    for i, (b, l, sub) in enumerate([
            ("3,844", "文件 / 11 卷 + 11 篇论文", "32.96 MB；最后修改 2026-09-21 23:16"),
            ("11", "份内部 AI 审稿报告", "393 条意见：19 fatal / 97 severe；8/11 报告哈希与留存快照一致"),
            ("0", "外部编辑/人类审稿记录", "全部定位 arXiv preprint；无投稿决定/外部审稿人"),
            ("7", "份现用文档仍留假断言", "P4/P4N1 的“Both have periodic rank 2”在正文已改，支撑文档没改")]):
        kpi(s, 0.72 + i * 3.05, 1.98, 2.86, 1.34, b, l, sub, accent=RUST, fill="FBF3EF", bigs=24)
    # case cards
    cases = [
        ("E1 · P4/P4N1：假 rank 断言，自审还背书", [
            "旧稿：“Both have periodic rank 2, by Lemma~\\ref{lem:ranks}.”——同文件引理却写 rank = m−1。",
            "自审 REVIEW.md 写：“Yes, `2` on both sides (Lemma 3.5)”——同一工作流给自己盖章。",
            "终稿已改 2/5，但 7 份现用支撑文档仍写“同秩 2”。"], RUST),
        ("E2 · P2 与书卷第五卷：紧性界差 √N", [
            "审稿人：旧证明 |Y_N(t)−Y_N(s)|≤2√2(|t−s|+1/N) “false by a factor √N”；Arzelà–Ascoli 不成立。",
            "P2 论文改二阶矩路线；但书卷第五卷现行正文仍保留被否定的原证明。",
            "论文修了，source 没修——修复没有回流。"], RUST),
        ("E5/E8/E9 · “gap list empty”之后还发现实质错误", [
            "P7 凸包顶点证明用错排列泛函；P3 推论与自身 thm:rigid 矛盾；P1b “smallest” 按印出有理式为假。",
            "P1a 标题定理 Theorem 1.2 从未证明 → 终稿降为 “quoted from companion volumes / granting…”。",
            "P5 计数主定理证明只写 “formal part”，唯一核心文献是 “Companion (in preparation)”。"], RUST),
    ]
    for i, (head, lines, col) in enumerate(cases):
        x = 0.72 + i * 4.03
        rrect(s, x, 3.50, 3.84, 2.50, fill="FFFFFF", line=LINE, r=0.09)
        rect(s, x, 3.50, 3.84, 0.055, fill=col)
        textbox(s, x + 0.2, 3.62, 3.46, 0.42, [P(head, size=9.3, color=INK, bold=True, line=1.2)])
        textbox(s, x + 0.2, 4.08, 3.46, 1.82,
                [B([(t, {})], size=8.0, line=1.28, after=3) for t in lines])
    textbox(s, 0.72, 6.14, 11.9, 0.68,
            [{"runs": [("结论  ", {"color": RUST, "bold": True}),
                       ("古法有内部自审 + 内部 AI 审稿，但没有外部独立审稿；审稿报告有 sha，却只有 8/11 对得上留存快照，修完正文也不回收支撑文档。", {"color": INK}),
                       ("  这不是“无审稿”，是“审稿与生产同源、缺独立记录与闭环”。", {"color": RUST, "bold": True})],
              "size": 8.9, "line": 1.35}])
    notes(s, """特点二结论页，先摆旧法投影度量论：3,844 文件、11 卷 + 11 篇论文、11 份内部 AI 审稿 393 条意见（19 fatal/97 severe）、8/11 报告 sha 与快照一致、无外部评审记录。
三组硬案例：
E1 P4/P4N1：旧稿写“Both have periodic rank 2, by Lemma”，同一文件引理却是 rank=m−1；自审 REVIEW 还写“Yes, 2 on both sides”；正文后来改了，7 份现用支撑文档仍留假句。
E2 P2 与书卷第五卷：紧性界 2√2(|t−s|+1/N) 被审稿人判 false by √N；论文改二阶矩，书卷仍保留旧证明。
E5/E8/E9：gap list empty 之后回填又发现 P7/P3/P1b 的实质错误；P1a Theorem 1.2 从未证明，终稿改 quoted conditional；P5 counting theorem 核心依赖 in-preparation companion。
准确口径：有内部 AI 审稿、无外部独立审稿、整体未闭环。不是“完全无人审稿”。""")
    return s


# ============================================================ 11 V catches definition gap
def s11(prs):
    s = blank(prs)
    _chrome(s, "04 · 特点二｜证据 1/2", "证据｜V 拦下定义缺口：同一份稿 2 分钟从『成立』翻『有毛病』",
            "V 是只读验证角色，与作者 F 分属不同任务；它的判词绑正文 sha，不绑标题或人情。", page=11)
    # left timeline
    rrect(s, 0.72, 1.98, 5.94, 2.64, fill=INK, r=0.1)
    tl = [("01:49:53", "v-000010 成立", "同一份稿 sha cc3e810b…；verifier=agent-V-V1"),
          ("01:51:09", "v-000011 有毛病", "defect_step=11 · defect_scope=statement · unresolved_errors=1"),
          ("07:34:00", "000368 → abandoned", "abandon_kind=math_error · defect_ref=verifications/000368.jsonl#v-000011")]
    for i, (t, h, sub) in enumerate(tl):
        yy = 2.18 + i * 0.80
        oval(s, 0.98, yy + 0.06, 0.16, 0.16, fill=GOLD2 if i != 1 else RUST)
        if i < 2:
            rect(s, 1.055, yy + 0.22, 0.012, 0.66, fill="5C8F82")
        textbox(s, 1.24, yy - 0.02, 1.0, 0.26, [P(t, size=9.0, color=GOLD2, bold=True, font=MONO)])
        textbox(s, 2.34, yy - 0.04, 4.1, 0.28, [P(h, size=10.4, color="F7F4EC", bold=True)])
        textbox(s, 2.34, yy + 0.24, 4.1, 0.42, [P(sub, size=7.6, color="C7D8D2", line=1.2)])
    # quote
    quote(s, 0.72, 4.80, 5.94, 1.78,
          "“命题只约定 f(n,k)=max{…}（当 G≠∅），却没有为 G=∅ 约定 f 的值；而 (ii) 的前提只要求 2≤k≤n−1……例如 n=5,k=3……此时 f(5,3)=3 未定义。……这是改命题而非改某一步推导。”",
          "v-000011 findings[0].detail（verifications/000368.jsonl 第 11 行）", tsize=8.0, ssize=7.0)
    # right
    textbox(s, 6.94, 1.98, 5.68, 0.28, [P("这不是“挑格式毛病”——它改变了论文的结论分级", size=9.6, color=EMERALD, bold=True)])
    blocks = [
        ("独立角色 / 独立记录", "F 的稿（proof_authors=[\"F\"], t-000066）由 V（t-000094）审；签只由 V 发，签信封绑正文 sha。"),
        ("旧 P6 漏了同一句", "旧 my-research-6 的 H 10 轮 accepted，18 findings 未记此缺口；statement 文本 sha c883615c… 与新 P7 继承的 000368 逐字相同。"),
        ("H 26 轮拒放行", "H 不把有定义缺口的稿当已证：最终只接受降级版——thm:main/even/odd 变 Conjectures，8 页、MAPPING 9 条；不把未证说成已证。"),
        ("收工门也拦下", "08:52 closing：acceptance blocked_pending_fix + v_sign_obligations「签而无行」；M final_refused（exit 5）。"),
    ]
    for i, (h, t) in enumerate(blocks):
        yy = 2.36 + i * 1.02
        rrect(s, 6.94, yy, 5.68, 0.92, fill="FBF3EF" if i == 0 else "FFFFFF", line=LINE, r=0.07)
        textbox(s, 7.10, yy + 0.08, 5.34, 0.26, [P(h, size=9.0, color=RUST, bold=True)])
        textbox(s, 7.10, yy + 0.34, 5.38, 0.54, [P(t, size=8.0, color=INK2, line=1.25)])
    notes(s, """特点二证据页 1/2：V 拦下定义缺口。
- v-000010 01:49:53 成立（sha cc3e810b…）→ v-000011 01:51:09 有毛病（同一 sha，review_call d1087991a99d 第2转）。defect_step=11、scope=statement、unresolved_errors=1。
- 原文：f 只在 G≠∅ 时定义，而 (ii) 前提 2≤k≤n−1 不保证非空；n=5,k=3 时 G=∅，f(5,3) 未定义；“这是改命题而非改某一步推导”。
- F 的稿（t-000066）与 V 的审（t-000094）不同任务；V 是只读验证角色。
- 旧 P6（H 10 轮 accepted）的 statement 文本 sha 与 P7 继承的 000368 同为 c883615c…；旧 H 没记此缺口（18 findings 无此条）。
- 000368 07:34 abandoned math_error defect_ref v-000011；H 26 轮后只接受降级版（8 页、9 mapping、thm:main 为 Conjecture）；08:52 closing 两个 blocker、M final_refused exit5。
这一页让“独立审稿”从口号变成有代价的事实：它让论文先少证、先降级。""")
    return s


# ============================================================ 12 repaired theorem written back, H28 accepted
def s12(prs):
    s = blank(prs)
    _chrome(s, "04 · 特点二｜证据 2/2", "证据｜不是一否了之：改述版 000402 写回 15 步证明，H 第 28 轮 accepted",
            "V 拦住定义缺口；F 写改述版；V 给改述版 3/3 成立签；G 重写论文；H 再逐轮审到 accepted。", page=12)
    flow = [("V 判", "有毛病", "v-000011 定义缺口", RUST), ("000368", "abandoned", "math_error · 07:34", RUST),
            ("F 改述稿", "f-proof-000018", "补 𝒢(n,k)≠∅；V 3/3 签 da9f…", EMERALD),
            ("stmt:000402", "pre_theorem", "B 载体 b-proof-000109；V 3/3 签 a7bddb8f…", EMERALD),
            ("G 重写", "10 页 · 15 步证明", "thm:main 恢复；MAPPING 10 条", EMERALD),
            ("H 第 28 轮", "accepted", "15:32:41 · reviewed sha f24375cc…", EMERALD)]
    for i, (a, b, c, col) in enumerate(flow):
        x = 0.72 + i * 2.03
        rrect(s, x, 1.98, 1.88, 1.22, fill=MINT if col == EMERALD else "FBF3EF", line=None, r=0.08)
        textbox(s, x + 0.12, 2.06, 1.66, 0.24, [P(a, size=8.0, color=col, bold=True)])
        textbox(s, x + 0.12, 2.32, 1.66, 0.32, [P(b, size=10.2, color=INK, bold=True)])
        textbox(s, x + 0.12, 2.68, 1.68, 0.46, [P(c, size=6.9, color=MUTED, line=1.2)])
        if i < len(flow) - 1:
            textbox(s, x + 1.88, 2.38, 0.16, 0.24, [P("→", size=11, color=EMERALD, bold=True)])
    # left: what H did
    rrect(s, 0.72, 3.40, 5.84, 2.72, fill="FFFFFF", line=LINE, r=0.09)
    textbox(s, 0.94, 3.52, 5.4, 0.28, [P("H 不是盖章：28 轮、28 findings、两次拒收改述版", size=9.5, color=EMERALD, bold=True)])
    lines = [
        "第 27 轮（14:58）判有毛病：000026 warning（thm:even/odd 环境 remark 但正文写 Corollary、label 前缀 thm:）→ G 修环境/label/claims；000027 wontfix（正文 7 处内部编号）。",
        "第 28 轮先 review_report 有毛病（15:27）→ G 改完 → 15:32:41 review 成立；documents：accepted · review_rounds=28 · reviewed_by=agent-H · reviewed sha=f24375cc…=现行 main.tex。",
        "findings 28 条：fixed 21 · wontfix 5 · superseded 2 · open 0；level：error 15 / warning 12 / info 1；审校 ledger 43 行覆盖 round 1–28。",
    ]
    textbox(s, 0.94, 3.84, 5.42, 2.15, [B([(t, {})], size=7.9, line=1.26, after=3) for t in lines])
    # right: evidence/limits
    rrect(s, 6.78, 3.40, 5.84, 2.72, fill="FBF3EF", line=LINE, r=0.09)
    textbox(s, 7.0, 3.52, 5.4, 0.28, [P("也要如实说：审校不是“全绿”", size=9.5, color=RUST, bold=True)])
    lim = [
        "documents 是 accepted / round 28 / 成立；但 15:39 的 out/report/000000-review.md 是 round 29 rejected：G10 因 8 条历史 finding 的 line=null 判失败（pass 11 / fail 1 / na 3）。",
        "H 留 5 条 wontfix：内部编号/旧 finding 字段等，不是全部改完；“accepted” 不等于“零瑕疵”。",
        "但 V/H 确实拦下了会改写结论的东西：000368 的定义缺口先被降级；000402 的 15 步证明与 10 页论文后才被接受。",
    ]
    textbox(s, 7.0, 3.84, 5.42, 2.15, [B([(t, {})], size=7.9, line=1.26, after=3) for t in lim])
    textbox(s, 0.72, 6.30, 11.9, 0.5,
            [{"runs": [("独立审稿的价值  ", {"color": EMERALD, "bold": True}),
                       ("不是“每次都判对”，而是：判词绑版本、可被推翻、推翻后要改到能过；V 的 3/3 签和 H 的 28 轮记录都留在盘上，谁都能复算。", {"color": INK})],
              "size": 9.2}])
    notes(s, """特点二证据页 2/2：从拦下到写回。
- 000368 07:34 abandoned（math_error，defect_ref v-000011）；F 的改述稿 f-proof-000018（(ii) 补 𝒢(n,k)≠∅）02:33–02:34 V 3/3 成立签 da9f…；10:16 登 000402（proof#1 da9f）；10:17 加入 B 载体 b-proof-000109 为 proof#2；10:22–10:23 V 3/3 成立签 a7bddb8f…；10:26 000402 proof_sha=a7bddb8f，proof_no=2。
- G 据 000402 重写论文（10 页 517 行、thm:main 15 步证明、MAPPING 10 行、摘要改回主定理）；H 第 27 轮两条体例 warning（000026 fixed / 000027 wontfix），G 修后 H 第 28 轮 15:32:41 成立，documents accepted/28/reviewed_by agent-H/reviewed sha f24375cc…=main.tex。
- findings 28=21 fixed+5 wontfix+2 superseded+0 open；error15/warning12/info1；H ledger 43 行覆盖 1–28 轮；raw 1–26 + operator 27–28。
- 但：15:39 review.report（round 29）仍是 rejected/G10（8 条历史 finding line=null；pass11 fail1 na3）；不要写“审校全绿”。""")
    return s


# ============================================================ 13 feature 3 overview + old contrast
def s13(prs):
    s = blank(prs)
    _chrome(s, "05 · 特点三｜逻辑链自包含", "特点三｜论文逻辑链清晰：处处有手稿根据，引用自包含",
            "不是“写得像论文”，是每一条结论都能沿 MAPPING → stmt → 手稿 → 正文 sha → V 签回查；旧法恰恰在这条链上断。", page=13)
    # left old
    rrect(s, 0.72, 1.98, 5.84, 3.28, fill="FBF3EF", line=LINE, r=0.09)
    textbox(s, 0.94, 2.10, 5.4, 0.3, [P("旧法：链断在哪（投影度量论 + S14）", size=9.6, color=RUST, bold=True)])
    old = [
        ("投影 P5 计数主定理", "证明只写 “formal part”；唯一核心文献是 “Companion (in preparation)”；读者无法核。"),
        ("投影 P1a 标题定理", "旧稿 Theorem 1.2 从未证明；终稿改成 “quoted from the companion volumes / granting…”——诚实，但仍是外部依赖。"),
        ("S14 论文", "45 页 / 2,875 行，目标 ≤15 页；同一 T_11^lex 三口径；定理依据只在文末 4 条参考文献里出现，正文无回指。"),
        ("引用与版本", "终稿 mtime 22:39 晚于最后一次审稿 22:07；审稿行号 1334/1677 对不上终稿；哪个是终稿要读 4 份文档。"),
    ]
    yy = 2.48
    for h, t in old:
        textbox(s, 0.94, yy, 5.4, 0.24, [P(h, size=8.6, color=RUST, bold=True)])
        textbox(s, 0.94, yy + 0.24, 5.42, 0.5, [P(t, size=7.9, color=INK2, line=1.25)])
        yy += 0.68
    # right new
    rrect(s, 6.78, 1.98, 5.84, 3.28, fill="EEF5F1", line=LINE, r=0.09)
    textbox(s, 7.0, 2.10, 5.4, 0.3, [P("新法：把“根据”做成可查的表与稿", size=9.6, color=EMERALD, bold=True)])
    new = [
        ("MAPPING 10 行", "label → stmt → proof_no → 手稿 → 正文 sha → V 判词；附录 A 由 MAPPING 唯一渲染（不手改）。"),
        ("10 页 / 517 行", "thm:main 15 步证明；每条定理/引理/定义指回台账；旧 000368 已 abandoned，新 000402 是唯一主定理行。"),
        ("引用自包含", "正文 \\cite 3 = \\bibitem 3 = 台账实际引用 3 条；literature 21 条全部 processed（20 条 DOI）；无 URL/未登记外部引用。"),
        ("手稿与签", "主定理 000402 → 论文 MAPPING 行 #p2 → b-proof-000109 → a7bddb8f… → V 3/3 成立；F 稿 #p1 da9f… 同为 3/3。"),
    ]
    yy = 2.48
    for h, t in new:
        textbox(s, 7.0, yy, 5.4, 0.24, [P(h, size=8.6, color=EMERALD, bold=True)])
        textbox(s, 7.0, yy + 0.24, 5.42, 0.5, [P(t, size=7.9, color=INK2, line=1.25)])
        yy += 0.68
    # bottom claim
    rrect(s, 0.72, 5.46, 11.9, 1.08, fill=INK, r=0.1)
    textbox(s, 0.96, 5.58, 11.4, 0.86,
            [{"runs": [("证据链公式  ", {"color": GOLD2, "bold": True}),
                       ("论文里的定理 → MAPPING 行 → stmt:号#pN → 手稿路径 → 正文 sha → V 签（verifications + out/vsigns）。", {"color": "F7F4EC", "bold": True})],
              "size": 10.0, "after": 3},
             {"text": "下面两页给出：五步回查的逐字段读数（P14）、10 页论文的证明与引用结构（P15）。", "size": 8.4, "color": "C7D8D2"}])
    notes(s, """特点三结论页：新旧对照。
旧法断链：
- 投影 P5 计数主定理 proof 只有 formal part，唯一核心文献 Companion (in preparation)；P1a Theorem 1.2 从未证明，终稿降为 quoted from companion volumes；P7 凸包顶点证明用错泛函、P3 推论与自身定理矛盾（gap list empty 后回填才发现）。
- S14 45 页/2875 行（目标≤15），T_11^lex 三口径；引用只在文末 4 条参考文献，无正文回指；终稿 22:39 晚于最后一次审稿 22:07。
新法：MAPPING 10 行；10 页 517 行；thm:main 15 步；引用 3=3=3；literature 21 全 processed；主定理 000402 的 proof#2 a7bddb8f 与 proof#1 da9f 都有 3/3 V 签。
公式：论文定理 → MAPPING 行 → stmt:号#pN → 手稿路径 → 正文 sha → V 签。""")
    return s


# ============================================================ 14 five-step trace
def s14(prs):
    s = blank(prs)
    _chrome(s, "05 · 特点三｜证据 1/2", "证据｜五步回查：从论文 Theorem 3.5（thm:main）一路查到 V 签",
            "以本次恢复的主定理为例，每一步都给出盘上字段；不是“相信我说有签”，是“按字段查得到签”。", page=14)
    chain = [
        ("01", "论文", "Theorem 3.5 · thm:main", "out/package/main.tex:347–409（15 步证明）", EMERALD),
        ("02", "MAPPING", "thm:main → stmt:000402#p2", "out/package/MAPPING.json：proof_no=2；evidence_sha256=a7bddb8f…", EMERALD),
        ("03", "台账", "statements 000402 · pre_theorem", "status=active；proof_no=2；proof_sha256=a7bddb8f…；manuscripts[\"2\"]=manuscripts/B/b-proof-000109.md", EMERALD),
        ("04", "手稿", "b-proof-000109.md", "B 载体稿（正文 sha a7bddb8f…）；同命题 proof#1 = manuscripts/F/f-proof-000018.md（da9f…）", GOLD),
        ("05", "V 签", "verifications/000402.jsonl 3 行成立", "out/vsigns/a7bddb8f….json：streak=3 / need=3 / verdict=成立；proof#1 da9f 同样 3/3", EMERALD),
    ]
    for i, (n, stage, big, sub, col) in enumerate(chain):
        yy = 1.98 + i * 0.86
        rrect(s, 0.72, yy, 7.6, 0.76, fill="FFFFFF" if i % 2 == 0 else PAPER2, line=LINE, r=0.07)
        oval(s, 0.88, yy + 0.17, 0.38, 0.38, fill=col)
        textbox(s, 0.88, yy + 0.23, 0.38, 0.24, [P(n, size=8.2, color="FFFFFF", bold=True, align="center")])
        textbox(s, 1.40, yy + 0.09, 0.92, 0.24, [P(stage, size=8.0, color=MUTED, bold=True)])
        textbox(s, 2.34, yy + 0.07, 5.8, 0.28, [P(big, size=9.6, color=INK, bold=True)])
        textbox(s, 2.34, yy + 0.38, 5.8, 0.32, [P(sub, size=7.6, color=INK2, line=1.2)])
    # right mapping summary
    rrect(s, 8.48, 1.98, 4.14, 2.20, fill=MINT, line=LINE, r=0.09)
    textbox(s, 8.68, 2.08, 3.8, 0.28, [P("MAPPING 10 行构成", size=9.2, color=EMERALD, bold=True)])
    textbox(s, 8.68, 2.40, 3.76, 1.68,
            [P("4 行定义（concept）", size=8.4, color=INK2, after=2),
             P("prop:lower ← 000064 · lem:nbhd ← 000165 · lem:cover ← 000171", size=8.1, color=INK2, after=2),
             P("thm:2kgtn ← 000204 · thm:main ← 000402", size=8.4, color=INK, bold=True, after=2),
             P("exp:500000（Lean 形式化：Lemma 3.2）", size=8.1, color=INK2, after=2),
             P("rem:even / rem:odd 是正文注记，不是 mapping 行（H 000026 已说明）", size=7.6, color=MUTED)])
    # caveat
    rrect(s, 8.48, 4.32, 4.14, 1.62, fill="FBF3EF", line=LINE, r=0.09)
    textbox(s, 8.68, 4.42, 3.8, 0.28, [P("诚实边界：一条历史 mapping 行有残留", size=8.8, color=RUST, bold=True)])
    textbox(s, 8.68, 4.72, 3.8, 1.14,
            [P("MAPPING 的 thm:2kgtn 行写 proof_no=1 / evidence_sha 1e704d9e…，该 sha 实属 b-proof-000038（路径却写 000039）。", size=7.8, color=INK2, line=1.26, after=2),
             P("干净的 thm:2kgtn 五步链要用 statements 000204 的现行 #p4 / d8082496…。H accepted 没有抹掉这条错配，P19 披露。", size=7.8, color=INK2, line=1.26)])
    textbox(s, 0.72, 6.30, 11.9, 0.5,
            [{"runs": [("怎么复算  ", {"color": EMERALD, "bold": True}),
                       ("读 out/package/MAPPING.json 的 thm:main 行 → table.get statements 000402 → manuscripts/B/b-proof-000109.md → out/vsigns/a7bddb8f….json → verifications/000402.jsonl。", {"color": INK})],
              "size": 8.8}])
    notes(s, """特点三证据页 1/2：五步回查。
- thm:main 在 main.tex:347–409（Theorem 3.5，15 步证明）。
- MAPPING 行：thm:main → stmt:000402#p2；proof_no=2；evidence_path manuscripts/B/b-proof-000109.md；evidence_sha256 a7bddb8f…；reviewed 已签（成立）。
- statements 000402：status active、grade pre_theorem、proof_no=2、proof_sha256 a7bddb8f…、manuscripts[\"2\"]=B/b-proof-000109.md；proof#1=F/f-proof-000018.md（da9f…）。
- V：verifications/000402.jsonl 3 行成立（v-000001..3），out/vsigns/a7bddb8f….json streak=3/need=3；proof#1 da9f 也有 V2 3/3 成立。
- MAPPING 10 行：4 definitions + prop:lower + lem:nbhd + lem:cover + thm:2kgtn + thm:main + exp:500000；rem:even/rem:odd 不在表里。
- 残留：thm:2kgtn 行的 evidence_sha 1e704d9e 属 b-proof-000038，现行干净链是 statements 000204 #p4 d8082496；这条如实放 P19。""")
    return s


# ============================================================ 15 paper proof / citations
def s15(prs):
    s = blank(prs)
    _chrome(s, "05 · 特点三｜证据 2/2", "证据｜10 页 517 行、主定理 15 步证明；引用 3 = 3 = 3 自包含",
            "论文不是“把台账贴上去”：正文只写有签结论；附录 A 由 MAPPING 渲染；引用键从 literature 台账取。", page=15)
    for i, (b, l, sub) in enumerate([
            ("10", "页 · 517 行", "main.tex sha f24375cc… = 编译回执 = reviewed sha"),
            ("15", "步证明（thm:main）", "main.tex:347–409；MAINPROOF-TBC=0；摘要/引言/附录三源一致"),
            ("10", "行 MAPPING", "4 定义 + prop/2 lemma/thm:2kgtn/thm:main + exp:500000"),
            ("3 = 3", "\\cite = \\bibitem = 实际引用", "literature 21 条全部 processed（20 条 DOI）；无 URL 外部引用")]):
        kpi(s, 0.72 + i * 3.05, 1.98, 2.86, 1.34, b, l, sub, accent=EMERALD, bigs=26)
    # left: proof structure
    rrect(s, 0.72, 3.50, 5.84, 2.56, fill="FFFFFF", line=LINE, r=0.09)
    textbox(s, 0.94, 3.60, 5.4, 0.28, [P("论文里的证明结构（10 页）", size=9.6, color=EMERALD, bold=True)])
    struct = [
        "§1–2  问题、定义与记号（def:params；f=0 when 𝒢=∅；g(n)）",
        "§3  Proposition 3.1（prop:lower，stmt:000064）— 有 V 签",
        "    Lemma 3.2–3.3（lem:nbhd 000165 / lem:cover 000171）",
        "    Theorem 3.4（thm:2kgtn，stmt:000204）— 有 V 签",
        "    Theorem 3.5（thm:main，stmt:000402）— 15 步证明，V 3/3",
        "    Remarks 3.6/3.7（rem:even / rem:odd）— g(n) 奇偶闭式注记",
        "    附录 A：mapping-appendix / proof-manuscripts（doc.write_mapping 渲染）",
    ]
    textbox(s, 0.94, 3.94, 5.42, 1.9,
            [{"text": t, "size": 8.2, "color": INK2, "font": MONO, "line": 1.33} for t in struct])
    # right: citations & evidence
    rrect(s, 6.78, 3.50, 5.84, 2.56, fill="EEF5F1", line=LINE, r=0.09)
    textbox(s, 7.0, 3.60, 5.4, 0.28, [P("引用与机器证据：读得出来源，也读得出边界", size=9.6, color=EMERALD, bold=True)])
    ev = [
        ("引用自包含", "\\cite 3 = \\bibitem 3 = 实际用到 literature 3 条（000000/1/2）；literature 21 条全部 processed、20 条有 DOI；没有未登记的 URL/外部引用。"),
        ("依赖与报告", "dependencies 94 条；C 的 analysis_reports 9 份；每条定理/引理在 MAPPING 有 ledger_id；附录由唯一 renderer 生成。"),
        ("机器证据边界", "Lean 4.7 机核 Lemma 3.2（stmt:000165，exp:500000，verified）；穷举证书 000166 同 theorem 级；主定理是 V 3/3 文本证明 pre_theorem，不是 Lean。"),
        ("审计残留", "000402 无新 proof_chain 报告；000061 自环仍在——H 已接受正文，但这些是盘上仍存的边，不隐藏。"),
    ]
    yy = 3.94
    for h, t in ev:
        textbox(s, 7.0, yy, 5.4, 0.24, [P(h, size=8.4, color=EMERALD, bold=True)])
        textbox(s, 7.0, yy + 0.21, 5.42, 0.44, [P(t, size=7.7, color=INK2, line=1.22)])
        yy += 0.52
    textbox(s, 0.72, 6.28, 11.9, 0.5,
            [{"runs": [("对照旧法  ", {"color": RUST, "bold": True}),
                       ("投影 P5 的 proof 只有 formal part、核心文献是 in-preparation companion；S14 的定理依据只在文末 4 条参考文献里。新法的“自包含”是可核的：cite=bibitem=台账，且附录映射由同一份 MAPPING 渲染。", {"color": INK})],
              "size": 8.8}])
    notes(s, """特点三证据页 2/2：证明与引用。
- 10 页 517 行，main.tex sha f24375cc… = COMPILE-RECEIPT tex_sha = documents reviewed sha；main.pdf 10 页。
- 论文结构：Prop 3.1（000064）; Lemma 3.2–3.3（000165/000171）; Thm 3.4（000204）; Thm 3.5（000402，15 步，347–409）; Remarks rem:even/odd（g(n) 奇偶闭式注记，不另占 mapping 行）；附录 A mapping-appendix/proof-manuscripts 由 doc.write_mapping 渲染。
- 引用：正文 \\cite 3 = \\bibitem 3 = 实际使用 literature 3 条；literature 台账 21 条全 processed，20 条 DOI；无未登记 URL。
- 依赖 94 条、C 报告 9 份；Lean 4.7 机核 Lemma 3.2（exp:500000 verified）；穷举 000166 同 theorem 档；主定理是 pre_theorem（V 3/3 文本证明，不是 Lean 定理）。
- 残留：000402 无新 proof_chain；000061 自环仍在；审计如实记录。""")
    return s


# ============================================================ 16 feature 4 overview + old user burden
def s16(prs):
    s = blank(prs)
    _chrome(s, "06 · 特点四｜全流程自动", "特点四｜全流程自动：给一个研究方向，机器连续跑 8 小时 57 分",
            "raw 自主循环 00:01:35–08:58:15：159 步、1,810 次调用、H 26 轮、V 2 新签——但中间有 3 次业主插话，收口由 operator 完成，如实拆开。", page=16)
    # old burden
    rrect(s, 0.72, 1.98, 5.84, 2.58, fill="FBF3EF", line=LINE, r=0.09)
    textbox(s, 0.94, 2.08, 5.4, 0.3, [P("旧法：用户几乎要守在电脑前，还容易被带偏", size=9.6, color=RUST, bold=True)])
    old = [
        ("S14：8h09m · 5 agents · 15 份审稿", "用户反复下指令/纠正（方法指引自述：入度旧名直到用户点名才全文替换；曾因标“不阻塞”被严厉纠正）。"),
        ("投影度量论：3,844 文件 · 11 卷 + 11 篇", "11 份内部 AI 审稿 393 条意见；仍要靠后续审计回合发现 P7/P3 等实质错误；无外部评审。"),
        ("方向被带偏的风险", "S14 主证明路径 17 分钟从“重新编号”翻“λ-竞争”；全称命题曾被宣布“已证伪”后又回到终稿。"),
    ]
    yy = 2.44
    for h, t in old:
        textbox(s, 0.94, yy, 5.42, 0.24, [P(h, size=8.6, color=RUST, bold=True)])
        textbox(s, 0.94, yy + 0.24, 5.42, 0.5, [P(t, size=7.8, color=INK2, line=1.24)])
        yy += 0.68
    # new autonomy
    rrect(s, 6.78, 1.98, 5.84, 2.58, fill="EEF5F1", line=LINE, r=0.09)
    textbox(s, 7.0, 2.08, 5.4, 0.3, [P("新法：给一个研究方向，M 按权限边自动调度", size=9.6, color=EMERALD, bold=True)])
    new = [
        ("raw 8h56m40s：159 步 / 1,810 calls / $5.554", "00:01:35 启动，08:58:15 停；H 自动审到第 26 轮；期间新增 V 签 2 份。"),
        ("63 条真实派活 + 90 条 clock + 52 条 tier 义务", "M→G18/B11/H2/C1/D1；G→H19；D→F1/B2；B→V6；F→V2；E 本次 0 次。"),
        ("用户输入很少：最长无输入 5h45m", "3 次插话在 05:47 / 05:52 / 06:21；最后一次后仍自主跑 2h36m。"),
    ]
    yy = 2.44
    for h, t in new:
        textbox(s, 7.0, yy, 5.42, 0.24, [P(h, size=8.6, color=EMERALD, bold=True)])
        textbox(s, 7.0, yy + 0.24, 5.42, 0.5, [P(t, size=7.8, color=INK2, line=1.24)])
        yy += 0.68
    # bottom
    rrect(s, 0.72, 4.76, 11.9, 1.5, fill=INK, r=0.1)
    texts = [
        ("能说的", "给一个研究方向后，自主循环连续跑数小时：8h57m、159 步、1,810 calls；H 26 轮、V 2 新签；期间 90 条 clock 触发与 52 条 tier 义务自动推进。"),
        ("不能夸大的", "raw 有 3 次业主插话（直接改方案/只留一个写者/要求降级收口）；raw 以 final_refused 结束（exit 5）；此后的 fix/fix2/perfect/perfect2/perfect3 五趟是 operator 会话，产品修复也由 operator 完成。"),
        ("自动停的真实例子", "旧会话 lp-ball-5 / lp-ball-7：72 字研究方向、约 1.5h、$5 预算花光 → 自动 budget 停。本次预算未耗尽（$7.6156 / $20，38.08%）。"),
    ]
    for i, (h, t) in enumerate(texts):
        col = GOLD2 if i == 0 else ("E3C27C" if i == 2 else "F0C7B8")
        textbox(s, 0.96, 4.90 + i * 0.42, 1.55, 0.26, [P(h, size=8.4, color=col, bold=True)])
        textbox(s, 2.46, 4.90 + i * 0.42, 9.9, 0.36, [P(t, size=8.2, color="E6EFEA", line=1.22)])
    notes(s, """特点四结论页：能给方向自动跑数小时，但别把它说成全自动无人值守。
- 旧法：S14 8h09m/5 agents/15 份 review，用户反复指挥、纠正（仅文档自述、0 原始对话）；投影度量论 3,844 文件/11卷+11篇/11份内部AI审稿 393 意见；方向反复、押错风险（T_11 三口径、主证明路径 17 分钟翻转）。
- 新法 raw：00:01:35–08:58:15 = 8h56m40s；159 步；1,810 calls；$5.554081；H 1–26 轮；V 2 新签；90 条 clock 触发任务 + 52 条 tier 义务；63 条真实派活（M→G18/B11/H2/C1/D1；G→H19；D→F1/B2；B→V6；F→V2；E 0）。
- 3 次业主插话（05:47/05:52/06:21）；最长无用户输入 5h45m；最后插话后仍自主 2h36m。
- raw 以 final_refused 结束；之后 B 重试 3 次 + operator 5 趟（fix/fix2/perfect/perfect2/perfect3）。
- 本次预算没耗尽；真实预算自动停例子：lp-ball-5/7（72 字研究方向、~1.5h、$5 花光、自动 budget 停）。""")
    return s


# ============================================================ 17 raw timeline evidence
def s17(prs):
    s = blank(prs)
    _chrome(s, "06 · 特点四｜证据 1/2", "证据｜raw 自主循环 8h57m：H 26 轮、V 2 新签、1,810 次模型调用",
            "从 00:01 继承启动到 08:58 exit 5：机器自己跑完了 H 26 轮与两轮 V 签，最后卡在收工门，不是卡在“不会做”。", page=17)
    # timeline vertical
    ev = [("00:01:35", "启动 / 继承基线", "继承 402 statements · 120 experiments · 1 Lean · 0 tasks/0 docs；M steps=159"),
          ("00:38 → 00:46", "G 派 H；H 第 1 轮", "H 审稿闭环自动开始；raw 内共 26 轮"),
          ("01:49 → 01:51", "V：成立 → 有毛病", "v-000010 → v-000011；defect_step=11 定义缺口；02:34 改述稿 V 3/3 签 da9f…"),
          ("05:47 / 05:52 / 06:21", "3 次业主插话", "指定修复方案 / 只留一个写者 / 要求诚实降级 20 分钟收口"),
          ("06:55", "降级执行", "thm:main/even/odd 改 Conjecture；8 页、MAPPING 9 条"),
          ("08:49 / 08:50", "H 第 25/26 轮成立", "documents accepted(26)，但主定理是猜想版"),
          ("08:52", "closing → can_close=false", "acceptance blocked_pending_fix + v_sign_obligations 签而无行"),
          ("08:54:03 → 08:58:15", "final_refused → exit 5", "不是到点、不是预算耗尽；卡在收工门")]
    for i, (t, h, sub) in enumerate(ev):
        yy = 1.98 + i * 0.50
        oval(s, 0.86, yy + 0.07, 0.16, 0.16, fill=EMERALD if i not in (3, 6, 7) else (GOLD2 if i == 3 else RUST))
        if i < len(ev) - 1:
            rect(s, 0.935, yy + 0.23, 0.012, 0.36, fill=LINE)
        textbox(s, 1.12, yy - 0.02, 1.78, 0.24, [P(t, size=8.4, color=INK, bold=True, font=MONO)])
        textbox(s, 2.98, yy - 0.03, 2.0, 0.26, [P(h, size=8.8, color=INK, bold=True)])
        textbox(s, 5.02, yy - 0.02, 7.0, 0.44, [P(sub, size=7.9, color=INK2, line=1.2)])
    # right stats band (stacked kpi under timeline? use right column top? timeline uses width all; add bottom band)
    stats = [("159", "M steps", "raw 一趟"), ("1,810", "模型调用", "raw 一趟"), ("$5.55", "花费（raw）", "预算 $20 的 27.8%"),
             ("26", "H 轮次", "raw 1–26；operator 27–28"), ("2", "V 新签", "b-proof-000055 + f-proof-000018")]
    for i, (b, l, sub) in enumerate(stats):
        x = 0.72 + i * 2.4
        rrect(s, x, 6.18, 2.26, 0.68, fill=PAPER2, line=LINE, r=0.07)
        textbox(s, x + 0.12, 6.22, 0.75, 0.36, [P(b, size=16, color=EMERALD, bold=True, font=SERIF, line=1.0)])
        textbox(s, x + 0.88, 6.24, 1.3, 0.24, [P(l, size=7.8, color=INK, bold=True)])
        textbox(s, x + 0.88, 6.47, 1.32, 0.24, [P(sub, size=6.6, color=MUTED, line=1.1)])
    notes(s, """特点四证据页 1/2：raw 自主时间线。
00:01:35 启动（继承 my-research-6 基线：402 stmts/120 exps/1 Lean/0 tasks/0 docs）；00:38 G 派 H，00:46 H 第 1 轮；01:49:53 v-000010 成立 → 01:51:09 v-000011 有毛病；02:34 改述稿 f-proof-000018 V 3/3 签；05:47/05:52/06:21 三次业主插话；06:55 降级执行（8 页/9 mapping）；08:49 H25 成立、08:50 H26 成立；08:52 closing can_close=false（acceptance blocked_pending_fix + v_sign_obligations）；08:54:03 final_refused；08:58:15 exit5。
stats：159 步、1,810 calls、$5.554、H 26 轮、V 2 新签；90 clock-triggered + 52 tier 义务；63 条真实派活。
结论：raw 自己跑了 8h57m；不是到点/预算停，也不是成功收工——它把能自动做的做完，最后卡在门。""")
    return s


# ============================================================ 18 boundary / operator closure + real auto stop
def s18(prs):
    s = blank(prs)
    _chrome(s, "06 · 特点四｜证据 2/2", "证据｜“自动收官”还没到：raw exit 5，收口与完美化由 operator 完成",
            "能说的是“连续自主数小时”；不能说“本次全自动无人值守收官”。下面把 operator 段落与真实预算自动停例子都摊开。", page=18)
    # left operator timeline
    rrect(s, 0.72, 1.98, 6.8, 3.72, fill="FFFFFF", line=LINE, r=0.09)
    textbox(s, 0.94, 2.08, 6.3, 0.28, [P("raw 之后：operator 的 5 趟会话 + 产品修复", size=9.6, color=EMERALD, bold=True)])
    ops = [
        ("09:03–09:14", "预算误设 $1 → 自动停；恢复 $20；B 重试 ×3", "唯一一次“预算耗尽（上限1）”是 operator 误设（09:03:33）；不是 $20 花完", RUST),
        ("09:14–09:25", "fix：只派一个 B 去登记改述稿", "B 仍被拒（owner mismatch / same_statement_unjudged）", GOLD),
        ("10:15–10:32", "fix2：000402 落账 / 第 3 份新签 / stop_file", "先改产品（换载体 sha 守卫 + 改述版另立新行），M 派 B 后入账", EMERALD),
        ("13:22–14:40", "perfect：G 按 000402 写回主定理（15 步）", "墙钟 1200s；G 被 deadline 取消，M final_refused", GOLD),
        ("14:41–15:24", "perfect2：H 第 27 轮两条 warning", "H 第 28 轮 summon 被 deadline_exceeded 拒", GOLD),
        ("15:24–15:40", "perfect3：H 第 28 轮 15:32 成立 → stop_file", "documents accepted/28；15:39 review.report 仍 rejected/G10（line=null）", EMERALD),
    ]
    yy = 2.44
    for t, h, sub, col in ops:
        textbox(s, 0.94, yy, 1.22, 0.24, [P(t, size=7.8, color=col, bold=True, font=MONO)])
        textbox(s, 2.22, yy - 0.02, 5.1, 0.26, [P(h, size=8.5, color=INK, bold=True)])
        textbox(s, 2.22, yy + 0.22, 5.12, 0.36, [P(sub, size=7.4, color=INK2, line=1.2)])
        yy += 0.55
    # right: totals
    rrect(s, 7.66, 1.98, 4.96, 3.72, fill="FBF3EF", line=LINE, r=0.09)
    textbox(s, 7.88, 2.08, 4.5, 0.28, [P("把“全天”与“raw”分开算", size=9.6, color=RUST, bold=True)])
    tot = [
        ("raw", "8h56m40s · 159 步 · 1,810 calls · $5.554"),
        ("B 重试 + 5 趟 operator", "2h55m · 465 calls · $2.062"),
        ("全天", "15h43m · 2,275 calls · $7.61561 / $20（38.08%）"),
        ("6 趟 M 的结束方式", "final_refused ×4（raw/fix/perfect/perfect2）；stop_file ×2（fix2/perfect3）"),
        ("自动归档", "没有任何一趟 M 以 final 被接受；完美工作区由 stop_file 冻结后 operator 导出"),
    ]
    yy = 2.44
    for h, t in tot:
        textbox(s, 7.88, yy, 4.46, 0.24, [P(h, size=8.2, color=INK, bold=True)])
        textbox(s, 7.88, yy + 0.22, 4.46, 0.38, [P(t, size=7.6, color=INK2, line=1.22)])
        yy += 0.58
    # bottom: real budget stop
    rrect(s, 0.72, 5.86, 11.9, 0.98, fill=INK, r=0.1)
    textbox(s, 0.96, 5.96, 11.4, 0.8,
            [{"runs": [("真正的“全自动停”证据（旧会话）  ", {"color": GOLD2, "bold": True}),
                       ("lp-ball-5 / lp-ball-7：72 字研究方向 → 自主跑约 1.5h → $5 预算花光 → 自动 budget 停止；说明“给方向→跑到预算耗尽”的机制存在、也被实测过。", {"color": "F7F4EC"})],
              "size": 9.0, "after": 3},
             {"text": "本次完美收口不是这条路径：它是 raw 8h57m 自主循环 + 3 次人工插话 + operator 5 趟收口 + 产品修复 + 手工数据 repair 的结果——P19 汇总披露。",
              "size": 8.2, "color": "C7D8D2"}])
    notes(s, """特点四证据页 2/2：边界。
raw 之后：09:03 预算误设 $1 触发自动停（09:04 恢复 $20）；09:14 fix；10:15 fix2（000402 落账/第3新签/stop_file）；13:22 perfect（G 写回 15 步，墙钟 1200s 取消）；14:41 perfect2（H27，H28 summon deadline_exceeded）；15:24 perfect3（H28 15:32 成立；15:39 review.report rejected/G10；stop_file）。
全天 00:01:35–15:44:44 = 15h43m；2,275 calls；$7.61561 / $20（38.08%）；raw 8h56m40s/1,810 calls/$5.554；6 趟 M：final_refused×4，stop_file×2；没有任何 final 被接受。
真正预算自动停的旧例：lp-ball-5/7：72 字方向、~1.5h、$5 花光自动停。
结论：能说“机器能连续自主跑数小时”；不能说“本次完美工作区是全自动收官”。""")
    return s


# ============================================================ 19 honest limits
def s19(prs):
    s = blank(prs)
    _chrome(s, "07 · 诚实边界", "诚实边界：哪些成立、哪些还没做到（一页说完）",
            "这份材料按“证据可复算”组织，所以也必须把不利读数放在同一页；不把 7 pass + 1 na 写成 8/8，不把 operator 收口写成全自动。", page=19)
    # left done
    rrect(s, 0.72, 1.98, 5.84, 4.42, fill="EEF5F1", line=LINE, r=0.09)
    textbox(s, 0.94, 2.08, 5.4, 0.28, [P("已成立（有盘上证据）", size=9.8, color=EMERALD, bold=True)])
    good = [
        "工作区：1,204 文件 / 12 一级目录 / 259 手稿 / 110 代码 / 21 文献 / 根 0 散落；15/15 counter、97/97 artifact sha 对盘。",
        "独立审稿真的拦过：V 同一 sha 2 分钟翻案（v-000010→v-000011），000368 abandoned math_error；H 26 轮只接受降级版、不把未证说成已证。",
        "改述版写回：000402（pre_theorem、V 3/3）→ G 15 步证明 → 10 页；H 第 28 轮 accepted；documents accepted/28/reviewed sha f24375cc…=main.tex。",
        "收工门重读：7 pass + 1 na（literature_pending）· 0 fail · 0 unknown → pass（exit 0）；can_close=True、retire 干净、programs 已停。",
        "逻辑链：thm:main → 000402#p2 → b-proof-000109 → a7bddb8f… → V 3/3；引用 3=3=3、literature 21 全 processed。",
        "自主循环：raw 8h57m / 159 步 / 1,810 calls / $5.554；H 26 轮、V 2 新签；旧会话 lp-ball-5/7 有真实预算自动停。",
    ]
    textbox(s, 0.94, 2.44, 5.42, 3.82,
            [{"runs": [("✓  ", {"color": EMERALD, "bold": True}), (t, {})], "size": 8.4, "color": INK2, "line": 1.28, "after": 4} for t in good])
    # right not done
    rrect(s, 6.78, 1.98, 5.84, 4.42, fill="FBF3EF", line=LINE, r=0.09)
    textbox(s, 7.0, 2.08, 5.4, 0.28, [P("未做到 / 受限（不隐藏）", size=9.8, color=RUST, bold=True)])
    bad = [
        "收工门是 7 pass + 1 na，不是 8/8；literature_pending=na 不计入分母，也不是“判过”。",
        "主定理（thm:main / 000402）是 V 3/3 的文本证明 pre_theorem，不是 Lean 机核；Lean 4.7 只机核了 Lemma 3.2（000165）；穷举 000166 同 theorem 级。",
        "不是单趟全自动：raw 00:01–08:58 exit 5（final_refused）；3 次业主插话；后续 5 趟 operator 会话 + 产品修复 + 手工 clock/tasks repair；没有任何 M 的 final 被接受。",
        "审校口径冲突：documents accepted/28，但 15:39 review.report（round 29）仍 rejected（G10：8 条历史 finding line=null）；H 留 5 条 wontfix。",
        "MAPPING 残留：thm:2kgtn 行 evidence_sha 1e704d9e 属 b-proof-000038（路径写 000039）；干净链用 statements 000204 #p4 d8082496。",
        "审计残留：000402 无新 proof_chain 报告；000061 自环仍在；旧法“用户守盘/纠正”多为文档自述（0 原始对话）。",
        "旧法《投影度量论》有内部 AI 审稿、无外部独立评审；不能把“内部 AI 审稿”说成“外部同行评审”。",
    ]
    textbox(s, 7.0, 2.44, 5.42, 3.86,
            [{"runs": [("!  ", {"color": RUST, "bold": True}), (t, {})], "size": 8.05, "color": INK2, "line": 1.26, "after": 4} for t in bad])
    textbox(s, 0.72, 6.52, 11.9, 0.36,
            [{"runs": [("结论  ", {"color": EMERALD, "bold": True}),
                       ("这套系统值得展示的不是“零错误”，而是：错误会被拦住、被记录、被改述修复，最后能复算；下一步是把 G10 口径与历史 mapping 残留收干净，让“自动收口”也闭环。", {"color": INK})],
              "size": 8.8}])
    notes(s, """诚实边界页：先念右栏，再念左栏。
右栏（不利读数）：
- 7 pass + 1 na 不是 8/8；na 不计分母但也非判过。
- 主定理是 pre_theorem 文本证明（V 3/3），不是 Lean；只有 Lemma 3.2 机核（000165），穷举 000166 同 theorem 档。
- 非单趟全自动：raw exit5/final_refused，3 次插话，5 趟 operator 会话，产品修复（obligations/register/secretary/clock import/prompts）与手工 repair（clock state tm-000374、三条 notice ack）；没有任何 M final 被接受。
- documents accepted/28 vs review.report round29 rejected（G10：8 条历史 finding line=null）；5 条 wontfix。
- MAPPING thm:2kgtn 历史错配（1e704d9e→b-proof-000038；干净链 000204 #p4 d8082496）；000402 无新 proof_chain；000061 自环。
- 投影度量论只有内部 AI 审稿，无外部评审；旧法用户纠正仅自述，0 原始对话。
左栏（成立的）：分类清晰与可核性；V/H 真拦截；000402 写回 H28 accepted；closing pass；五步回查；raw 8h57m 自主循环 + 真实预算停旧例。""")
    return s


# ============================================================ 20 closing
def s20(prs):
    s = blank(prs, INK)
    picture(s, COVER, 0, 0, w=13.333, h=7.5)
    textbox(s, 0.92, 0.82, 8.0, 0.4, [P("结语", size=14, color="93DCCB", bold=True, spc=1.0)])
    textbox(s, 0.90, 1.42, 10.8, 1.9,
            [{"text": "让数学研究的每一步", "size": 40, "bold": True, "color": "F7F4EC", "line": 1.05},
             {"text": "都留下可复算的证据", "size": 40, "bold": True, "color": "F7F4EC", "line": 1.05}])
    rect(s, 0.95, 3.42, 1.45, 0.03, fill="5C8F82")
    lines = [
        ("四个特点，一条主线", "工作区干净 → 独立审稿 → 逻辑链自包含 → 全流程自动；每个点都给盘上证据，不只给主张。"),
        ("系统不是“零错误”", "它会拦下定义缺口、先降级、再按 V 签的改述版写回；也会留下 G10 口径与历史 mapping 的残余，清单在 P19。"),
        ("可复算入口", "demo/my-research-6（完美工作区导出）：closing 7 pass+1na → exit0；证据报告 temp/pptrework/evidence/。"),
    ]
    yy = 3.72
    for h, t in lines:
        textbox(s, 0.94, yy, 2.35, 0.3, [P(h, size=11.0, color="E3C27C", bold=True)])
        textbox(s, 3.36, yy, 8.6, 0.52, [P(t, size=10.2, color="D4E2DD", line=1.3)])
        yy += 0.66
    textbox(s, 0.94, 5.96, 7.5, 0.42,
            [{"runs": [("汇报人：", {"color": "9DB5AF"}),
                       ("于家祺", {"color": "F7F4EC", "bold": True, "size": 17})], "size": 13.5}])
    textbox(s, 0.94, 6.42, 8.6, 0.34,
            [{"runs": [("项目仓库：", {"color": "9DB5AF"}),
                       ("https://github.com/yujake/Incubator", {"color": "E3C27C", "bold": True})], "size": 12.5}])
    textbox(s, 0.94, 6.86, 9.5, 0.28,
            [{"text": "谢谢  ·  数据与证据均可复算  ·  demo/my-research-6 + temp/pptrework/evidence/", "size": 9.0, "color": "83A29B"}])
    notes(s, """收尾（约 20 秒）：四个特点不是口号，每个都配了 2 页证据（P07–18）；盘上能复算的入口是 demo/my-research-6 与 temp/pptrework/evidence/。最后再次点题：系统的价值不是“不出错”，而是把错误拦住、记录、修复并留下可复算的证据；同时把所有未做到的事（P19）如实交给下一轮。
汇报人于家祺；项目仓库 https://github.com/yujake/Incubator。""")
    return s


BUILDERS = [s01, s02, s03, s04, s05, s06, s07, s08, s09, s10,
            s11, s12, s13, s14, s15, s16, s17, s18, s19, s20]


def main():
    prs = new_prs()
    for fn in BUILDERS:
        fn(prs)
    out = DRAFT
    if "--final" in sys.argv:
        out = OUT
    prs.save(str(out))
    print("saved", out, len(prs.slides))


if __name__ == "__main__":
    main()
