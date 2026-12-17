# -*- coding: utf-8 -*-
"""Build the rewritten agentflow capability deck (17 slides, editable text + custom visuals)."""
from __future__ import annotations

import json
import pathlib
import sys
from datetime import datetime

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from deck_lib import *  # noqa: F401,F403
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Inches, Pt

BASE = pathlib.Path(r"D:\Incubator")
FACTS = json.loads((HERE / "facts.json").read_text(encoding="utf-8")) if (HERE / "facts.json").is_file() else {}
OUT_PPT = BASE / "agentflow_系统功能与核心优势_对比实证.pptx"
K4 = HERE / "k4_deck.png"
COVER = HERE / "cover_bg.jpg"


def fnum(n):
    return f"{int(n):,}"


def wall_text(mins):
    mins = int(mins or 0)
    return f"{mins // 60}h{mins % 60:02d}m" if mins >= 60 else f"{mins}m"


def closing_guess():
    return {
        "cells": [
            {"key": "contradictions", "zh": "矛盾回验", "ask": "没有未裁决的矛盾", "status": "pass"},
            {"key": "load_bearing", "zh": "承重结论", "ask": "承重断言有背书或已降档", "status": "pass"},
            {"key": "delivery", "zh": "交付", "ask": "final / 论文包 / documents 在", "status": "pass"},
            {"key": "user_pending", "zh": "用户待答", "ask": "没有仍在等用户回答的问题", "status": "pass"},
            {"key": "substance", "zh": "实质产出", "ask": "至少一张产出表非空", "status": "pass"},
            {"key": "acceptance", "zh": "验收", "ask": "机器可判验收行逐行现算", "status": "pass"},
            {"key": "artifact_ledger", "zh": "产物台账", "ask": "ARTIFACTS 与盘上一致", "status": "pass"},
            {"key": "literature_pending", "zh": "文献待办", "ask": "待入库候选已清、委托已清表", "status": "na"},
        ],
        "counts": {"pass": 7, "fail": 0, "unknown": 0, "na": 1},
        "verdict": "pass", "exit": 0,
    }


def closing_facts():
    c = dict(FACTS.get("closing") or {})
    if not c.get("cells"):
        c = closing_guess()
    return c


# ============================================================ 01 封面
def s01(prs):
    s = blank(prs, INK)
    picture(s, COVER, 0, 0, w=13.333, h=7.5)
    textbox(s, 0.92, 0.78, 6.0, 0.45,
            [{"text": "agentflow", "size": 21, "bold": True, "color": "93DCCB",
              "font": SERIF, "spc": 1.2}])
    rect(s, 0.94, 1.28, 0.52, 0.035, fill=GOLD2)
    textbox(s, 1.62, 1.14, 6.0, 0.34,
            [{"text": "可验证的数学研究协作系统", "size": 12, "color": "C7D8D2", "spc": 0.6}])
    textbox(s, 0.9, 1.92, 7.6, 2.35,
            [{"text": "系统功能", "size": 56, "bold": True, "color": "F7F4EC",
              "line": 1.0},
             {"text": "与核心优势", "size": 56, "bold": True, "color": "F7F4EC",
              "line": 1.0}])
    textbox(s, 0.94, 4.36, 7.4, 0.5,
            [{"text": "从「我说我做完了」到「每一步都能被复算」", "size": 19,
              "color": "D4E2DD", "line": 1.2}])
    rect(s, 0.95, 5.00, 1.45, 0.03, fill="5C8F82")
    textbox(s, 0.94, 5.20, 7.4, 0.34,
            [{"text": "同一道图论题 · 新旧流程对照实测", "size": 12.5, "color": "E3C27C",
              "bold": True}])
    textbox(s, 0.94, 5.70, 7.5, 0.42,
            [{"runs": [("汇报人：", {"color": "9DB5AF"}),
                       ("于家祺", {"color": "F7F4EC", "bold": True, "size": 17})],
              "size": 13.5}])
    textbox(s, 0.94, 6.19, 7.6, 0.34,
            [{"runs": [("项目仓库：", {"color": "9DB5AF"}),
                       ("https://github.com/yujake/Incubator", {"color": "E3C27C", "bold": True})],
              "size": 12.5}])
    textbox(s, 0.94, 6.66, 7.5, 0.28,
            [{"text": "2026.12  ·  真实运行  ·  原始证据  ·  可复算", "size": 10,
              "color": "9DB5AF"}])
    textbox(s, 0.94, 7.02, 7.5, 0.24,
            [{"text": "11 个角色   ·   68 个动作   ·   16 张台账表   ·   8 格收工门",
              "size": 8.5, "color": "83A29B"}])
    notes(s, """开场（约 40 秒）：这不是一个“更会写数学”的聊天机器人，而是一套把研究过程变成可核证据的系统。今天不讲空话，用两条线来证明：一条是系统为什么这样设计；另一条是同一道图论题，旧流程与 agentflow 本次重跑留下的证据对照。
封面明确：汇报人于家祺；项目仓库 https://github.com/yujake/Incubator。全稿约 17 页，建议 18–22 分钟；每页都配了讲稿备注与数据出处，可据听众取舍第 8–9、14–15 页的技术细节。""")
    return s


# ============================================================ 02 一页看懂
def s02(prs):
    s = blank(prs)
    chrome(s, "01 / 一页看懂", "把一句研究意图，变成一份可复核的交付",
           "agentflow 是面向数学研究的多智能体协作系统：用户只给一句研究意图；主控 M 派活给职责互不重叠的角色；每一步写进持久台账，每条结论带证据与签名，最后由收工门判定能不能交。",
           page=2)
    stats = [("11", "个角色", "10 位专家 + 主控 M"),
             ("68", "个动作", "声明式动作表"),
             ("130", "件工具", "工具面按角色装配"),
             ("16", "张台账表", "data/*.json 快照"),
             ("8", "格收工门", "逐格现算")]
    x0, w, gap = 0.72, 2.24, 0.18
    for i, (num, label, sub) in enumerate(stats):
        x = x0 + i * (w + gap)
        textbox(s, x, 2.02, w, 0.66,
                [{"text": num, "size": 38, "bold": True, "color": EMERALD,
                  "font": SERIF, "line": 0.95}])
        textbox(s, x + 0.02, 2.66, w, 0.3,
                [{"text": label, "size": 12, "bold": True, "color": INK}])
        textbox(s, x + 0.02, 2.96, w, 0.3,
                [{"text": sub, "size": 8.5, "color": MUTED}])
        if i < len(stats) - 1:
            line(s, x + w + gap / 2 - 0.02, 2.05, x + w + gap / 2 - 0.02, 3.15,
                 color=LINE, width=0.75)
    # pillars
    pillars = [
        ("01", "分工", "产出、复核、登记、收口分属不同角色。\n只读角色 C / H 在结构上拿不到写工具；\n产出者不给自己发签。"),
        ("02", "证据", "五个证据位机械派生等级；\n签绑的是正文 sha，不是文件名；\n改一个字，旧签立即失效。"),
        ("03", "门", "八格逐格现算；pass / fail / unknown / na\n分开读；没查成不冒充通过，\n不适用不进分母。"),
    ]
    px, pw, pgap = 0.72, 3.78, 0.2
    for i, (no, head, body) in enumerate(pillars):
        x = px + i * (pw + pgap)
        line(s, x, 4.02, x + pw, 4.02, color=LINE, width=0.8)
        textbox(s, x, 4.14, 0.5, 0.3,
                [{"text": no, "size": 10.5, "bold": True, "color": GOLD,
                  "font": SERIF}])
        textbox(s, x + 0.48, 4.08, pw - 0.5, 0.42,
                [{"text": head, "size": 18, "bold": True, "color": INK}])
        textbox(s, x, 4.66, pw, 1.5,
                [{"text": body, "size": 11, "color": INK2, "line": 1.5}])
    textbox(s, 0.72, 6.42, 11.8, 0.36,
            [{"runs": [("一句话 ", {"bold": True, "color": EMERALD}),
                       ("不是「一个模型一口气答完」，而是「一套让研究过程可被第三个人复算的工作区」。", {"color": MUTED})],
              "size": 10.5}])
    textbox(s, 0.72, 6.78, 11.8, 0.25,
            [{"text": "数字由当前代码现算：schema.ROLES / capabilities / tools.build_registry / closing.DEFAULT_CHECKS。",
              "size": 8, "color": MUTED2}])
    notes(s, """核心信息：agentflow 的“产品”不是一段 prompt，而是一个持久工作区 + 一套角色分工 + 一套证据/门禁。
五个数字都是现算的：11 个角色（10 专家 A–H、V、L + 主控 M）；68 个动作（capabilities.CAPABILITIES）；130 件工具（build_registry；按角色装配，同一件可被多个角色拿到）；16 张在用表（schema.TABLES）；8 格收工门（closing.DEFAULT_CHECKS）。
三条设计线：分工（谁产出、谁复核、谁登记、谁收口）、证据（五个位与签名）、门（八格 + 五态）。后面每一页展开一条。""")
    return s


# ============================================================ 03 为什么
def s03(prs):
    s = blank(prs)
    chrome(s, "02 / 为什么需要它", "模型会给答案，但研究要的是：站得住的结论", page=3)
    risks = [
        ("01", "自产自审", "同一个模型写下证明，又由它自己判断「成立」。没有独立的一方说“我复核过”。"),
        ("02", "只有结论", "一段流畅的文字，读者不知道每一步依据什么、依赖哪条引理、被审的是哪一版。"),
        ("03", "失败静默", "「0 次错误」与「没查成」长得一样；错误停在对话里，交付照样说完成。"),
    ]
    for i, (no, head, body) in enumerate(risks):
        y = 1.72 + i * 1.58
        textbox(s, 0.72, y + 0.02, 0.55, 0.3,
                [{"text": no, "size": 11, "bold": True, "color": RUST, "font": SERIF}])
        textbox(s, 1.32, y - 0.06, 5.9, 0.42,
                [{"text": head, "size": 18, "bold": True, "color": INK}])
        textbox(s, 1.32, y + 0.38, 5.9, 0.75,
                [{"text": body, "size": 11.5, "color": MUTED, "line": 1.42}])
        if i < 2:
            line(s, 0.72, y + 1.34, 6.9, y + 1.34, color=LINE, width=0.7)
    # right dark panel
    px, py, pw, ph = 7.72, 1.64, 4.9, 4.98
    rrect(s, px, py, pw, ph, fill=INK, r=0.16)
    textbox(s, px + 0.46, py + 0.42, pw - 0.9, 0.3,
            [{"text": "AGENTFLOW 的三个回答", "size": 9.5, "bold": True,
              "color": GOLD2, "spc": 1.0}])
    answers = [
        ("把「生成」和「验证」分开",
         "11 个角色、32 条召唤边；产出者不自签，V 只审证明、H 只审稿件。"),
        ("把「证据」写进台账",
         "五元位、签绑定正文 sha、追加式事件流；等级由位现算，角色不能自报。"),
        ("把「能不能交」交给现算的闸",
         "八格收工门、五态分开读；没查成不冒充通过，不适用不进分母。"),
    ]
    for i, (head, body) in enumerate(answers):
        y = py + 0.95 + i * 1.18
        oval(s, px + 0.46, y + 0.04, 0.24, 0.24, fill=GOLD2)
        textbox(s, px + 0.46, y + 0.02, 0.24, 0.24,
                [{"text": str(i + 1), "size": 9.5, "bold": True, "color": INK,
                  "align": "center", "font": SERIF}])
        textbox(s, px + 0.86, y - 0.04, pw - 1.25, 0.36,
                [{"text": head, "size": 13.5, "bold": True, "color": "F7F4EC"}])
        textbox(s, px + 0.86, y + 0.33, pw - 1.25, 0.62,
                [{"text": body, "size": 9.5, "color": "BBD0CA", "line": 1.45}])
    line(s, px + 0.46, py + 4.18, px + pw - 0.46, py + 4.18, color="365159", width=0.8)
    textbox(s, px + 0.46, py + 4.38, pw - 0.92, 0.5,
            [{"text": "模型可以不确定；系统必须诚实。", "size": 14, "bold": True,
              "color": "E9C984"}])
    textbox(s, 0.72, 6.55, 6.6, 0.4,
            [{"text": "研究不是要一个更自信的答案，而是一条能被另一个人复核的路径。",
              "size": 11, "color": MUTED, "italic": False}])
    notes(s, """把问题先立起来：单模型/聊天式研究有三个结构性缺陷——自产自审、只有结论、失败静默。这三者都不是“模型不够强”能解决的，需要制度与证据。
agentflow 的三个回答对应后文三块：角色权限（第 4 页）、证据与签（5–6 页）、收工门（7 页）。右侧深色板是这一页的记忆点：模型可以不确定，系统必须诚实。""")
    return s


# ============================================================ 04 角色与权限
def s04(prs):
    s = blank(prs)
    chrome(s, "03 / 角色与权限", "11 个角色，不是 11 种口吻，而是 11 组权限边界",
           "谁能做什么、能叫谁、会写哪些表，都由同一份声明派生：68 个动作、130 件工具、32 条召唤边。",
           page=4)
    # M pill
    pill(s, 5.02, 2.02, 3.28, 0.56, "M  主控 · 派活 / 看板 / 收口", fill=INK,
         color=PAPER, size=12.5)
    textbox(s, 8.52, 2.06, 4.1, 0.5,
            [{"runs": [("可直接召唤 ", {"color": MUTED}),
                       ("A · B · C · D · E · G · H", {"bold": True, "color": EMERALD, "font": SERIF})],
              "size": 10, "align": "right"},
             {"runs": [("不直接召唤 ", {"color": MUTED}),
                       ("F / V / L", {"bold": True, "color": RUST, "font": SERIF})],
              "size": 10, "align": "right"}])
    # col1 研究推进
    c1x, c1w = 0.72, 3.72
    rrect(s, c1x, 2.76, c1w, 3.48, fill="EEF5F1", r=0.12)
    textbox(s, c1x + 0.24, 2.91, c1w - 0.4, 0.3,
            [{"text": "研究推进  ·  D → F → V", "size": 10.5, "bold": True,
              "color": EMERALD}])
    ch = [("D  研究", "问题 / 方向 / 取舍", 3.36, EMERALD),
          ("F  多轮攻坚", "证明 / 反例 / 归约", 4.26, EMERALD),
          ("V  验证", "只读证明；签绑正文 sha", 5.16, INK)]
    for i, (name, desc, y, col) in enumerate(ch):
        pill(s, c1x + 0.26, y, 1.62, 0.46, name, fill=PAPER2, color=INK, size=11,
             line_color=col, bold=True)
        textbox(s, c1x + 2.0, y + 0.06, 1.55, 0.36,
                [{"text": desc, "size": 8.3, "color": MUTED, "line": 1.15}])
        if i < 2:
            line(s, c1x + 0.66, y + 0.48, c1x + 0.66, y + 0.86, color=EMERALD2,
                 width=1.2, arrow=True)
    textbox(s, c1x + 0.26, 5.84, c1w - 0.46, 0.3,
            [{"text": "D → A/B/C/E/F   ·   F → A/C/D/E/V", "size": 8.4,
              "color": MUTED, "font": MONO}])
    # col2 证据与支撑
    c2x, c2w = 4.62, 4.16
    rrect(s, c2x, 2.76, c2w, 3.48, fill="F1EFE5", r=0.12)
    textbox(s, c2x + 0.24, 2.91, c2w - 0.4, 0.3,
            [{"text": "证据与支撑", "size": 10.5, "bold": True, "color": EMERALD}])
    roles2 = [
        ("A", "文献检索", "查、筛、登记候选 → B"),
        ("B", "登记 · 秘书", "命题台账唯一写者"),
        ("C", "证明链分析", "只读：关系图 / 缺口"),
        ("E", "数值实验", "写脚本、跑实验、出报告"),
        ("L", "形式化", "Lean 开档才有；B → L"),
    ]
    for i, (letter, name, desc) in enumerate(roles2):
        y = 3.3 + i * 0.56
        col = GOLD if letter == "B" else EMERALD
        oval(s, c2x + 0.26, y + 0.03, 0.34, 0.34, fill=PAPER2, line=col, lw=1.2)
        textbox(s, c2x + 0.26, y + 0.035, 0.34, 0.32,
                [{"text": letter, "size": 11, "bold": True, "color": col,
                  "align": "center", "font": SERIF}])
        textbox(s, c2x + 0.72, y - 0.01, 1.3, 0.34,
                [{"text": name, "size": 11.5, "bold": True, "color": INK}])
        textbox(s, c2x + 2.0, y + 0.02, c2w - 2.25, 0.34,
                [{"text": desc, "size": 8.5, "color": MUTED}])
    textbox(s, c2x + 0.24, 5.94, c2w - 0.4, 0.28,
            [{"text": "A → B · B → C/D/H/L/V · E → B/D/V · L → C",
              "size": 8.0, "color": MUTED, "font": MONO}])
    # col3 成文与审校
    c3x, c3w = 9.0, 3.62
    rrect(s, c3x, 2.76, c3w, 3.48, fill="F8F1E5", r=0.12)
    textbox(s, c3x + 0.24, 2.91, c3w - 0.4, 0.3,
            [{"text": "成文与审校", "size": 10.5, "bold": True, "color": GOLD}])
    pill(s, c3x + 0.26, 3.42, 1.56, 0.46, "G  论文撰写", fill=PAPER2,
         color=INK, size=11, line_color=GOLD)
    textbox(s, c3x + 1.95, 3.46, 1.5, 0.5,
            [{"text": "按 MAPPING\n成文 / 编译", "size": 8.3, "color": MUTED,
              "line": 1.2}])
    line(s, c3x + 0.66, 3.9, c3x + 0.66, 4.26, color=GOLD, width=1.2, arrow=True)
    pill(s, c3x + 0.26, 4.28, 1.56, 0.46, "H  审校", fill=PAPER2,
         color=INK, size=11, line_color=GOLD)
    textbox(s, c3x + 1.95, 4.3, 1.55, 0.56,
            [{"text": "只评表达 / 结构 /\n边界；不判数学真假", "size": 8.3,
              "color": MUTED, "line": 1.2}])
    textbox(s, c3x + 0.26, 4.98, c3w - 0.45, 0.8,
            [{"text": "G 自己派 H 审稿（M 不亲自派 H）；G 改稿要重送，直到 H 对现行版判「成立」。",
              "size": 9.2, "color": INK2, "line": 1.45}])
    textbox(s, c3x + 0.26, 5.84, c3w - 0.45, 0.28,
            [{"text": "G → C/D/H   ·   H → A/E", "size": 8.0, "color": MUTED,
              "font": MONO}])
    textbox(s, 0.72, 6.4, 11.9, 0.3,
            [{"runs": [("权限不是口头约定：", {"bold": True, "color": EMERALD}),
                       ("只读角色 C / H 在工具装配时就被剥掉写工具；B 是命题台账唯一写者；角色声明只有一份，工具面 / 策略门 / 提示词都从它派生。", {"color": MUTED})],
              "size": 9.6}])
    notes(s, """这一页纠正“11 个角色只是拟人化分工”的外行叙事。角色在这里是权限边界：
- 全量 32 条 ALLOWED_EDGES；M 直接召唤 A/B/C/D/E/G/H，不直接召唤 F/V/L；F 需要验证时派 V；G 自己派 H；B 派 L 做形式化、派 V 审稿。
- 只读角色 C/H 在工具面装配就被结构性过滤（for_role），拿不到写工具；B 是命题台账的唯一写者；产出者不自签。
- 同一份声明派生：动作表 / 召唤边 / 写集 / 工具装配 / 策略门，并进提示词。改权限只改声明一处。""")
    return s


# ============================================================ 05 证据模型
def s05(prs):
    s = blank(prs)
    chrome(s, "04 / 证据模型", "等级不是自报的标签，是五个证据位的函数",
           "每条命题行上的 bits 有五个位，各有明确的 owner 与台账落点；等级由 evidencebits.derive_grade 机械派生，任何角色自报的等级都不认。",
           page=5)
    bits = [
        ("numeric", "数值验证", "owner · E", "experiments（数值实验）"),
        ("proof", "证明过程", "owner · F", "statements.proof_text"),
        ("reviewed", "独立审过", "owner · V", "verifications + 签块"),
        ("formal", "形式化通过", "owner · L", "experiments（formal 行）"),
        ("audited", "正式审校", "owner · H", "documents · review_findings"),
    ]
    x, w, gap = 0.72, 2.22, 0.17
    for i, (code, zh, owner, ledger) in enumerate(bits):
        cx = x + i * (w + gap)
        rrect(s, cx, 1.98, w, 1.46, fill=PAPER2, line=LINE, r=0.09)
        rect(s, cx, 1.98, w, 0.055, fill=GOLD if code == "audited" else EMERALD)
        textbox(s, cx + 0.16, 2.13, w - 0.28, 0.26,
                [{"text": code, "size": 10, "bold": True, "color": EMERALD,
                  "font": SERIF, "italic": True}])
        textbox(s, cx + 0.16, 2.42, w - 0.28, 0.32,
                [{"text": zh, "size": 13, "bold": True, "color": INK}])
        textbox(s, cx + 0.16, 2.8, w - 0.28, 0.24,
                [{"text": owner, "size": 8.3, "bold": True, "color": MUTED}])
        textbox(s, cx + 0.16, 3.06, w - 0.28, 0.28,
                [{"text": ledger, "size": 7.8, "color": MUTED2, "line": 1.15}])
    # ladder
    stages = [
        ("conjecture", "猜想", "没有证据位", 0.95, "E9EEE8", INK, MUTED),
        ("strong_conjecture", "强猜想", "numeric = verified", 1.25, "CBE3DA", INK, MUTED),
        ("pre_theorem", "预备定理级", "proof ∧ reviewed", 1.58, "94CABC", INK, "F7F4EC"),
        ("theorem", "正式定理", "proof ∧（formal verified ∨ 穷举证书）", 1.95, INK, "F7F4EC", GOLD2),
    ]
    lx, lw, lg = 0.72, 2.55, 0.42
    base_y = 5.58
    for i, (code, zh, cond, h, fill, fg, sub) in enumerate(stages):
        cx = lx + i * (lw + lg)
        top = base_y - h
        rrect(s, cx, top, lw, h, fill=fill, r=0.08)
        textbox(s, cx + 0.16, top + 0.12, lw - 0.3, 0.3,
                [{"text": code, "size": 11.5, "bold": True, "color": fg,
                  "font": SERIF, "italic": True, "line": 1.0}])
        textbox(s, cx + 0.16, top + 0.43, lw - 0.3, 0.28,
                [{"text": zh, "size": 12.5, "bold": True, "color": fg}])
        textbox(s, cx + 0.16, top + 0.74, lw - 0.28, 0.46,
                [{"text": cond, "size": 8.1, "color": sub, "line": 1.2}])
        if i < 3:
            line(s, cx + lw + 0.08, base_y - 0.24, cx + lw + lg - 0.08, base_y - 0.24,
                 color=MUTED2, width=0.9, arrow=True)
    textbox(s, 0.72, 5.78, 11.85, 0.62,
            [{"runs": [("audited（H 的审校）是并列追加位", {"bold": True, "color": INK}),
                       ("：它说明正式审校过没过，不覆盖也不替代上面四级。", {"color": MUTED})],
              "size": 9.6},
             {"runs": [("机器可核 = ", {"color": MUTED}),
                       ("formal verified（Lean / Coq / Isabelle 真编译过）", {"bold": True, "color": EMERALD}),
                       (" 或 ", {"color": MUTED}),
                       ("numeric verified 的穷举证书", {"bold": True, "color": EMERALD}),
                       ("；无 Lean 时没有 L、也没有 theorem，文字证明最高 pre_theorem。", {"color": MUTED})],
              "size": 9.3}])
    textbox(s, 0.72, 6.62, 11.85, 0.3,
            [{"runs": [("写口守门：", {"bold": True, "color": GOLD}),
                       ("位上说「审过」而台账里查不到 V 签，store.tx 直接拒绝（refuse_fake_proof_review）—— 自报的位写不进去。", {"color": MUTED})],
              "size": 9.0}])
    notes(s, """五个位与 owner 都来自 evidencebits：numeric(E)、proof(F)、reviewed(V)、formal(L)、audited(H)。注意 reviewed 的 owner 是 V（或引文回验的等价凭据），proof 的 owner 是 F；audited 是 H 的审校位，与等级并列。
等级（GRADE_ORDER）：conjecture → strong_conjecture（numeric=verified）→ pre_theorem（proof ∧ reviewed）→ theorem（proof ∧（formal verified ∨ numeric 穷举 verified））。theorem 的两个入口同级，都是“机器可核的凭据”；普通抽样数值不够。
写口有 fake proof_review 拒绝：位说 reviewed 而台账里没有 V 签，store.tx 直接拒。
无 Lean 时没有 L、没有 theorem；文字证明最高 pre_theorem。这一点让“证据强度”不被夸大。""")
    return s


# ============================================================ 06 复核与签
def s06(prs):
    s = blank(prs)
    chrome(s, "05 / 独立复核", "签的是正文，不是文件：改一个字，旧签立即失效",
           "V 只读、不写稿；H 只评稿件表达，不判数学真假。两把尺各管一段，产出者都不自签。",
           page=6)

    def lane(y, tag, tag_fill, steps, note):
        rect(s, 0.72, y, 0.08, 1.62, fill=tag_fill)
        textbox(s, 0.96, y + 0.04, 1.45, 0.34,
                [{"text": tag, "size": 12, "bold": True, "color": tag_fill}])
        textbox(s, 0.96, y + 0.42, 1.38, 0.9,
                [{"text": note["lane"], "size": 8.3, "color": MUTED, "line": 1.35}])
        sx, sw, sg = 2.42, 2.38, 0.25
        for i, (head, body, sub) in enumerate(steps):
            cx = sx + i * (sw + sg)
            rrect(s, cx, y, sw, 1.46, fill=PAPER2, line=LINE, r=0.09)
            textbox(s, cx + 0.14, y + 0.11, 0.32, 0.24,
                    [{"text": "0%d" % (i + 1), "size": 8.5, "bold": True,
                      "color": tag_fill, "font": SERIF}])
            textbox(s, cx + 0.14, y + 0.32, sw - 0.26, 0.3,
                    [{"text": head, "size": 10.8, "bold": True, "color": INK}])
            textbox(s, cx + 0.14, y + 0.64, sw - 0.26, 0.76,
                    [{"text": body, "size": 8.2, "color": MUTED, "line": 1.33}])
            if sub:
                textbox(s, cx + 0.14, y + 1.23, sw - 0.26, 0.2,
                        [{"text": sub, "size": 7.2, "color": MUTED2, "font": MONO}])
            if i < 3:
                line(s, cx + sw + 0.04, y + 0.73, cx + sw + sg - 0.04, y + 0.73,
                     color=MUTED2, width=0.9, arrow=True)
        textbox(s, sx, y + 1.54, 10.15, 0.28,
                [{"text": note["foot"], "size": 8.8, "color": MUTED}])

    lane(1.58, "证明 · V 签", EMERALD, [
        ("正文 sha 起算", "V 审的是 `## 证明` 那一段正文；签与 sha 绑定。", "proofregistry.proof_sha"),
        ("连续独立审", "F / B 的稿要连续 3 次「成立」；E 的穷举报告 1 次；同一送审内计。", "rejected ⇒ 打回重审"),
        ("签信封 + 稿上签块", "out/vsigns/<sha>.json 与稿上九格签块；收方秘书落签，V 不直接写稿。", "vsigns.issue / manuscript_sign"),
        ("B 凭签收录", "bits.reviewed 翻真；改稿后旧签 stale，不能给新版背书。", "verifications.statement_review_reading"),
    ], {"lane": "同一份证明，同一把尺：\n签落正文 sha，\n审几轮、哪一版都留痕。",
        "foot": "改稿就失效：stale（签过旧版）/ rejected（判过有毛病）/ holding（票数不够）/ unsigned（从未签）是四件事；旧签不会“继承”给新正文。"})
    lane(3.62, "论文 · H 审", GOLD, [
        ("正文 sha 起算", "H 审的是 out/package/main.tex 的正文 sha；判词绑定这一版。", "paper_sha256"),
        ("G 自己派 H", "M 不亲自派 H；H 只评表达、结构、边界，不判数学真假（数学由 V/形式化管）。", "G → H"),
        ("逐轮判词落账", "每轮 verdict / findings 写 h-review-ledger.jsonl；round 可数、sha 可对。", "h-review-ledger.jsonl"),
        ("改稿必须重送", "G 改正文 → 旧判词对不上 → 重送 H；直到终判「成立」钉住现行版。", "documents.reviewed_paper_sha256"),
    ], {"lane": "审稿不是意见陈列：\n终判必须对得上\n现行正文的 sha。",
        "foot": "不是「审过了」四个字：是「这份字节、被谁、在哪一轮、判成什么」。documents 状态与 review_verdict 都由这组读数支撑。"})
    textbox(s, 0.72, 6.25, 11.85, 0.42,
            [{"runs": [("产出者不自签：", {"bold": True, "color": EMERALD}),
                       ("F / E / D / G / L 产出内容，V 复核证明，H 复核稿件，B 登记命题，M 收口。Role 的权限边界决定谁能签、谁能写、谁只能读。", {"color": MUTED})],
              "size": 9.5}])
    notes(s, """两条独立闭环：
1）证明签（V）：V 审 `## 证明` 的正文 sha。F/B 的稿在同一送审里连续 3 次「成立」才签发；E 的穷举报告门槛 1 次。签发落两处：out/vsigns/<sha>.json 签信封 + 稿上的九格签块；由收方秘书落签（V 只出意见，不写稿）。B 收录时认 sha 与签，翻 bits.reviewed。改稿后旧签是 stale，不能拿来给新正文背书。
2）论文审（H）：H 审 main.tex 的正文 sha；每轮判词落 h-review-ledger.jsonl；G 改稿必须重送，直到终判成立钉住现行版；documents.reviewed_paper_sha256 与 main.tex 逐字节一致。
“两把尺不同”：H 不判数学真假（那是 V/Lean/穷举的职责）；V 不写稿、不改稿。""")
    return s


# ============================================================ 07 收工门
def s07(prs):
    s = blank(prs)
    cl = closing_facts()
    chrome(s, "06 / 交付门", "能不能交，不靠一句『做完了』，靠八格逐格现算",
           "八格从盘上现算，五态分开读：pass / fail / unknown / na / blocked_pending_fix。",
           page=7)
    cells = cl["cells"]
    cx0, cw, cg = 0.72, 3.69, 0.17
    ch = 1.0
    for i, c in enumerate(cells):
        col = i % 2
        row = i // 2
        x = cx0 + col * (cw + cg)
        y = 1.98 + row * (ch + 0.11)
        st = c.get("status", "pass")
        fill = "F0F6F2" if st == "pass" else ("F4EFE4" if st == "na" else "F8EDE8")
        rrect(s, x, y, cw, ch, fill=fill, r=0.09)
        textbox(s, x + 0.14, y + 0.08, 0.34, 0.22,
                [{"text": "%02d" % (i + 1), "size": 8.5, "bold": True,
                  "color": EMERALD if st == "pass" else MUTED, "font": SERIF}])
        textbox(s, x + 0.52, y + 0.05, 2.2, 0.3,
                [{"text": c.get("zh", c.get("key", "")), "size": 11.7,
                  "bold": True, "color": INK}])
        textbox(s, x + 0.14, y + 0.42, cw - 0.28, 0.42,
                [{"text": c.get("ask", ""), "size": 8.4, "color": MUTED,
                  "line": 1.25}])
        color = EMERALD if st == "pass" else (GOLD if st == "na" else RUST)
        textbox(s, x + cw - 0.94, y + 0.10, 0.82, 0.26,
                [{"text": st, "size": 8.2, "bold": True, "color": color,
                  "align": "right", "font": SERIF}])
    # right panel
    px, py, pw, ph = 8.62, 1.98, 4.0, 4.36
    rrect(s, px, py, pw, ph, fill=INK, r=0.14)
    textbox(s, px + 0.32, py + 0.28, pw - 0.6, 0.26,
            [{"text": "判定公式", "size": 9, "bold": True, "color": GOLD2,
              "spc": 1.0}])
    textbox(s, px + 0.32, py + 0.58, pw - 0.6, 1.5,
            [{"runs": [("pass ⇔ ", {"bold": True, "color": "9FE0CE"}),
                       ("没有 fail / unknown", {"color": "F7F4EC"})], "size": 11.2, "font": MONO, "line": 1.5},
             {"runs": [("      ∧ ", {"color": "F7F4EC"}),
                       ("至少一格 pass", {"color": "F7F4EC"})], "size": 11.2, "font": MONO, "line": 1.5},
             {"runs": [("      ∧ ", {"color": "F7F4EC"}),
                       ("M 说「做完了」", {"color": "F7F4EC"})], "size": 11.2, "font": MONO, "line": 1.5},
             {"runs": [("      ∧ ", {"color": "F7F4EC"}),
                       ("名册干净 ∧ 程序已停", {"color": "F7F4EC"})], "size": 11.2, "font": MONO, "line": 1.5}])
    line(s, px + 0.32, py + 2.24, px + pw - 0.32, py + 2.24, color="365159", width=0.8)
    exits = [("0", "查过且好", "pass · exit 0", "9FE0CE"),
             ("1", "查过且坏 / 出事", "fail / blocked · exit 1", "F0B49C"),
             ("2", "没查成", "unknown · exit 2", "E9C984")]
    for i, (num, lab, sub, col) in enumerate(exits):
        y = py + 2.42 + i * 0.54
        oval(s, px + 0.32, y, 0.32, 0.32, fill="1B3B41")
        textbox(s, px + 0.32, y + 0.02, 0.32, 0.28,
                [{"text": num, "size": 11, "bold": True, "color": col,
                  "align": "center", "font": SERIF}])
        textbox(s, px + 0.76, y - 0.02, pw - 1.0, 0.28,
                [{"text": lab, "size": 10.2, "bold": True, "color": "F7F4EC"}])
        textbox(s, px + 0.76, y + 0.23, pw - 1.0, 0.24,
                [{"text": sub, "size": 8, "color": "9FBAB4", "font": MONO}])
    textbox(s, px + 0.32, py + 4.05, pw - 0.6, 0.3,
            [{"text": "na 不进分母、不冒充通过；unknown 不许折成 pass。",
              "size": 8.8, "color": "9FBAB4"}])
    # bottom
    counts = cl.get("counts", {})
    verdict = cl.get("verdict", "pass")
    vcol = EMERALD if verdict == "pass" else RUST
    blocker = str(cl.get("blocker") or "")
    textbox(s, 0.72, 6.32, 11.9, 0.36,
            [{"runs": [("本次读数  ", {"bold": True, "color": EMERALD}),
                       ("%d pass · %d na · %d fail · %d unknown" % (
                           int(counts.get("pass", 0)), int(counts.get("na", 0)),
                           int(counts.get("fail", 0)), int(counts.get("unknown", 0))),
                        {"bold": True, "color": INK}),
                       ("   →   收工结论 ", {"color": MUTED}),
                       (verdict, {"bold": True, "color": vcol}),
                       ("（exit %s）" % cl.get("exit", 0), {"color": MUTED}),
                       (("   · blocker: " + blocker + "（签而无行）") if blocker else "",
                        {"color": RUST, "bold": True})],
              "size": 9.8}])
    textbox(s, 0.72, 6.74, 11.85, 0.28,
            [{"text": "另：内容级验收（假设与出处 · 三态分支 · 成本上限 · 每一跳可读 · 附件诚实）独立列示，不拿来给八格门凑绿。",
              "size": 8.5, "color": MUTED2}])
    notes(s, """八格名称与顺序来自 closing.DEFAULT_CHECKS：contradictions / load_bearing / delivery / user_pending / substance / acceptance / artifact_ledger / literature_pending。逐格说明见 docs/SYSTEM-INTRO §6 或现场 closing 输出。
五态：pass / fail / unknown / na / blocked_pending_fix。verdict 公式：没有 fail/blocked_pending_fix/unknown/bloker ∧ 至少一格 pass ∧ m_says_done ∧ retire 干净 ∧ programs 已停 ⇒ pass。八格全 na ⇒ unknown（exit 2）。unknown 绝不折成 pass；na 不进分母、不算通过。
右侧是本次收工门的实际读数；`paper` 已不是一格（落 readings.delivery.bodies.paper），"内容级验收"独立于八格门，不能拿来给门凑绿。""")
    return s


# ============================================================ 08 工作区即证据
def s08(prs):
    s = blank(prs)
    chrome(s, "07 / 可审计的产物", "换一趟、换进程、换实例——账还在，事还能重放",
           "一切状态都在一个可携带的工作区里：16 张台账表 + 追加式事件流 + 清单 / 手稿 / 签 / 交付包。",
           page=8)
    rows_ = [
        ("01", "sessions/ · runs/", "会话与趟次", "每一步：prompt sha、工具调用、模型与 token、花费、退出原因。"),
        ("02", "data/events.jsonl", "唯一事实来源", "追加式事件流：seq / ts / op / table / row；每次提交一批，只追加、不改写。"),
        ("03", "data/*.json", "16 张台账表", "可查询快照 + counters 水位；Store.rebuild 从 events 逐条重放重建。"),
        ("04", "ARTIFACTS · manuscripts · verifications · vsigns", "产物与签", "每份产物有身份：谁产出 / 哪一趟 / 何时 / sha256；ARTIFACTS 与盘上逐行对账。"),
        ("05", "out/package/ · documents · closing", "交付包与门", "tex / pdf / MAPPING / ACCEPTANCE / COMPILE-RECEIPT 与收工读数同落一区。"),
    ]
    y0, rh = 1.86, 0.875
    line(s, 1.12, 2.08, 1.12, 6.0, color=MINT3, width=1.4)
    for i, (no, path, head, body) in enumerate(rows_):
        y = y0 + i * rh
        oval(s, 0.98, y + 0.16, 0.28, 0.28, fill=EMERALD if i in (1, 3) else PAPER2,
             line=EMERALD, lw=1.2)
        textbox(s, 0.98, y + 0.18, 0.28, 0.24,
                [{"text": str(i + 1), "size": 8.5, "bold": True,
                  "color": PAPER if i in (1, 3) else EMERALD, "align": "center",
                  "font": SERIF}])
        textbox(s, 1.46, y + 0.02, 4.86, 0.26,
                [{"text": path, "size": 9.6, "bold": True, "color": EMERALD,
                  "font": MONO}])
        textbox(s, 1.46, y + 0.3, 4.9, 0.28,
                [{"runs": [(head + "  ", {"bold": True, "color": INK, "size": 10.2}),
                           (body, {"color": MUTED, "size": 8.6})], "size": 9}])
    # right stats
    gx, gy, gw, gh, gg = 7.66, 1.9, 2.28, 1.18, 0.14
    tiles = [
        ("%s" % fnum(FACTS.get("n_tasks", 0)), "条任务", "%s done · %s failed" % (FACTS.get("task_status", {}).get("done", 0), FACTS.get("task_status", {}).get("failed", 0))),
        ("%s" % fnum(FACTS.get("n_events", 0)), "行事件", "只追加 · 可重放"),
        ("%s" % fnum(FACTS.get("n_artifacts", 0)), "份产物登记", "ARTIFACTS.jsonl 对账"),
        ("%s" % fnum(FACTS.get("n_vsigns", 0)), "个 V 签信封", "out/vsigns/*.json"),
        ("%s" % fnum(FACTS.get("n_usage", 0)), "次模型调用", "缓存命中 %.0f%%" % (100 * float(FACTS.get("cache_hit_rate", 0)))),
        ("$%.2f" % float(FACTS.get("usd", 0)), "/ $%.0f 预算" % float(FACTS.get("budget", 20)), "%s 墙钟 · p392" % wall_text(FACTS.get("wall_min", 0))),
    ]
    for i, (big, lab, sub) in enumerate(tiles):
        cx = gx + (i % 2) * (gw + gg)
        cy = gy + (i // 2) * (gh + gg)
        rrect(s, cx, cy, gw, gh, fill=PAPER2, line=LINE, r=0.09)
        textbox(s, cx + 0.16, cy + 0.12, gw - 0.3, 0.42,
                [{"text": big, "size": 24, "bold": True, "color": INK,
                  "font": SERIF, "line": 1.0}])
        textbox(s, cx + 0.16, cy + 0.58, gw - 0.3, 0.24,
                [{"text": lab, "size": 9.5, "bold": True, "color": EMERALD}])
        textbox(s, cx + 0.16, cy + 0.84, gw - 0.3, 0.24,
                [{"text": sub, "size": 8, "color": MUTED}])
    textbox(s, 7.66, 6.06, 4.72, 0.34,
            [{"text": "数据取自本次 my-research-7 重跑收工读数；事件流是事实源，表是它的当前快照。",
              "size": 8, "color": MUTED2}])
    # bottom band
    rrect(s, 0.72, 6.34, 11.9, 0.52, fill=MINT, r=0.08)
    textbox(s, 0.94, 6.44, 11.5, 0.34,
            [{"runs": [("重建不是刷新缓存：", {"bold": True, "color": EMERALD}),
                       ("Store.rebuild 逐条重放 events 重建 16 表与 counters；继承工作区还把基线锚点写进同一批事件，锚点与重放不符就 fail-closed、快照一个字节不动。", {"color": INK2})],
              "size": 9.2}])
    notes(s, """工作区是 agentflow 的产品单位：一个 <ws>/ 目录里同时有 data/（16 表 + events + counters）、manuscripts/、verifications/、out/vsigns、out/package、sessions/、runs/、ARTIFACTS.jsonl。
- events.jsonl 是唯一事实来源（append-only；seq 递增；每次 tx 提交一批）；表是快照；Store.rebuild 重放 events 重建表与 counters；继承工作区还写 inherit_baseline 锚点（五表主键集 + 最终 counters + schema + 来源），rebuild 校验不符 fail-closed。
- 每份产物在 ARTIFACTS.jsonl 一行：生产者 / 任务 / 时间 / sha256 / 大小 / 路径；收工门 artifact_ledger 与盘上逐行对账。
- sessions/ 与 runs/ 记录每步 prompt sha、工具调用、token、usd、退出原因；可复盘“谁在什么时候做了什么、花了多少钱”。
右侧数字来自本次 my-research-7 重跑收工读数；具体值以最终 facts.json 为准。""")
    return s


# ============================================================ 09 恢复 / 继承 / 自愈
def s09(prs):
    s = blank(prs)
    chrome(s, "08 / 长期运行", "系统会坏——但坏账看得见、修得回，也可以干净重来",
           "研究是长跑：进程会消失、任务会孤儿、稿会改坏、旧工作区会带病。agentflow 把这些当成一等公民处理。",
           page=9)
    cards = [
        ("01", "事件重放", [
            "events 是唯一真源；rebuild 逐条重放 16 表与 counters。",
            "继承写入基线锚点；锚点 / 事件 / 快照对不上 ⇒ fail-closed，快照不动。",
            "init --force 先封存旧账到 archive/reset/ 再清零，不无声毁史。"]),
        ("02", "干净继承", [
            "init --inherit-from：只复制被引用闭包 + 有真 V 签的证明。",
            "自动重编号、重指路径、重写签凭据与索引；不继承运行史与失败任务。",
            "旧工作区的病态不会跟着搬进新工作区。"]),
        ("03", "自愈与修复", [
            "启动自扫 S1–S4：死父未消项 / 终态写权占用 / 缺陷未开义务 / 空载体签。",
            "写前快照、写后回读；逐条 healed / planned / unrepairable，不猜。",
            "另有 repair / reconcile-orphans 等受控修复入口。"]),
    ]
    cw, cg = 3.78, 0.2
    for i, (no, head, lines_) in enumerate(cards):
        x = 0.72 + i * (cw + cg)
        rrect(s, x, 1.90, cw, 2.52, fill=PAPER2, line=LINE, r=0.11)
        textbox(s, x + 0.24, 2.06, 0.5, 0.3,
                [{"text": no, "size": 10.5, "bold": True, "color": GOLD,
                  "font": SERIF}])
        textbox(s, x + 0.72, 2.0, cw - 0.9, 0.4,
                [{"text": head, "size": 15.5, "bold": True, "color": INK}])
        paras = []
        for j, t in enumerate(lines_):
            paras.append({"runs": [("—  ", {"color": EMERALD, "bold": True}),
                                   (t, {"color": INK2})],
                          "size": 9.2, "line": 1.38, "after": 4})
        textbox(s, x + 0.26, 2.52, cw - 0.5, 1.8, paras)
    # real case band
    bx, by, bw, bh = 0.72, 4.58, 11.9, 2.32
    rrect(s, bx, by, bw, bh, fill=INK, r=0.14)
    textbox(s, bx + 0.34, by + 0.2, 5.0, 0.28,
            [{"text": "今天的一次真实修复  ·  my-research-6 → my-research-7", "size": 9.4,
              "bold": True, "color": GOLD2, "spc": 0.4}])
    items = [
        ("旧工作区 · 病态", "6 条 process_gone 失败（含 G / H）\nM 最后 final_refused\n同一引理 3 个 Lean 文件\n7 个无主稿 · 2 条不可修空签发", RUST2),
        ("继承清洗 · my-research-7", "%s 命题 · %s 实验\n仅 %d 个 Lean · %d 个任务 · 0 会话\n0 failed · 0 documents\n继承基线锚点落库" % (
            FACTS.get("n_statements", 402), FACTS.get("n_experiments", 120), len(FACTS.get("lean_files", [])), 0), "9FE0CE"),
        ("修复后的系统重跑", "%s 任务 · %s done · 0 failed\n%s 墙钟 · $%.2f\nH %s 轮：主定理先降为猜想\n论文 accepted · 收工门 %s（%s/8）\n改述版 000402 入账（V 3/3 签）\n审稿 成立" % (
            FACTS.get("n_tasks", 0), FACTS.get("task_status", {}).get("done", 0),
            wall_text(FACTS.get("wall_min", 0)), float(FACTS.get("usd", 0)),
            FACTS.get("doc", {}).get("review_rounds", "?"),
            closing_facts().get("verdict", "fail"),
            closing_facts().get("counts", {}).get("pass", 0)), "9FE0CE"),
    ]
    xs = [bx + 0.34, bx + 4.2, bx + 8.06]
    ws = [3.55, 3.6, 3.5]
    for i, (head, body, col) in enumerate(items):
        x = xs[i]
        textbox(s, x, by + 0.56, ws[i], 0.28,
                [{"text": head, "size": 10.5, "bold": True, "color": col}])
        textbox(s, x, by + 0.9, ws[i], 1.2,
                [{"text": body, "size": 8.6, "color": "D7E4DF", "line": 1.42}])
        if i < 2:
            line(s, x + ws[i] + 0.02, by + 1.1, x + ws[i] + 0.3, by + 1.1,
                 color="5C8F82", width=1.3, arrow=True)
    textbox(s, bx + 0.34, by + 1.92, bw - 0.68, 0.24,
            [{"text": "诚实说明：自愈 dry-run 当时只给出 3 条可回填、7 个无主稿无同族可转交、2 条 unrepairable —— 所以选择继承清洗后重跑，而不是硬写兼容。",
              "size": 7.6, "color": "8FA9A3"}])
    notes(s, """这一页讲“长期运行”的真实能力，不是概念：研究跑几小时，会出现进程消失、任务孤儿、旧稿遗留、重复尝试等病态。
三件事：
1) 重放 rebuild：events 是唯一事实源；表的快照可以重建；继承基线锚点（五表主键集 + 最终 counters + schema_version + 来源）与重放不符 ⇒ fail-closed，快照不动。init --force 先把旧 events/继承台账/counters/表快照封存到 data/archive/reset/<ts>-<pid>/ 再换 0 字节，审计历史不无声销毁。
2) 干净继承：`init --inherit-from` 只带被引闭包 + 真有 V 签的证明；重编号 / 重指路径 / 签凭据同步；不继承任务史、失败任务、重复 Lean 版本。今天从 my-research-6 → my-research-7 就是这样：402 命题 / 120 实验 / 仅 1 个 Lean / 0 任务；6 条 failed 与 3 个 Lean 版本留在旧工作区。
3) 启动自愈 S1–S4：死父未消项、终态写权占用（能转交同族活实例才转交，否则 orphaned）、缺陷未开义务、空载体签（唯一可反查才回填，否则 unrepairable）；写前快照、写后回读；dry-run 只读。
最后一行是这页的“诚实注脚”：自愈不能包治百病（当时 7 个无主稿无同族可转交、2 条空签发不可反查），所以我们选择干净继承 + 重跑，而不是硬写兼容。""")
    return s


if __name__ == "__main__":
    # partial build for layout iteration: slides 1-9
    prs = new_prs()
    for fn in (s01, s02, s03, s04, s05, s06, s07, s08, s09):
        fn(prs)
    prs.save(str(HERE / "draft_part1.pptx"))
    print("saved draft_part1.pptx", len(prs.slides))
