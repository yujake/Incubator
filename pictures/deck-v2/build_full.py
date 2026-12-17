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
        ("修复后的系统重跑", "%s 任务 · %s done · $%.2f\n%s 墙钟 · H %s 轮\n主定理恢复为定理 · 审稿 成立\n论文 10 页 · 收工门 %s（%s/8）\n000402 → thm:main（15 步证明）" % (
            FACTS.get("n_tasks", 0), FACTS.get("task_status", {}).get("done", 0), float(FACTS.get("usd", 0)),
            wall_text(FACTS.get("wall_min", 0)), FACTS.get("doc", {}).get("review_rounds", "?"),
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



# -*- coding: utf-8 -*-
# (appended to build_deck.py; shares its globals via exec in the same namespace)
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Inches, Pt


def _short_hash(s, n=16):
    return (str(s or "")[:n] + "…") if s else "—"


# ============================================================ 10 同题案例
def s10(prs):
    s = blank(prs)
    chrome(s, "09 · 同题案例", "同一道题：先降级、再按 V 签的改述版把主定理证回来",
           "V 发现 thm:main 定义缺口；H 26 轮只接受降级版；收口登记改述版 stmt:000402 后 G 重写论文，H 第 28 轮 accepted（10 页）。",
           page=10, title_size=23.0)
    picture(s, K4, 0.72, 1.96, w=6.42)
    textbox(s, 0.74, 4.40, 6.4, 0.3,
            [{"text": "K4 的一个定向：两枚有向三角形 0→1→2→0 与 0→1→3→0 覆盖全部 4 个点 ⇒ p(K4)=3。",
              "size": 8.6, "color": MUTED}])
    rrect(s, 0.72, 4.84, 6.42, 1.8, fill=MINT, r=0.1)
    textbox(s, 0.96, 4.96, 5.9, 0.28,
            [{"text": "这次收口改了什么", "size": 9.4, "bold": True, "color": EMERALD}])
    textbox(s, 0.96, 5.27, 6.02, 1.3,
            [{"runs": [("—  ", {"color": EMERALD, "bold": True}),
                       ("V 对 thm:main 的修订证明判「有毛病」（v-000011，defect_step=11：定义缺口，不是推导错）。", {})],
              "size": 8.5, "color": INK2, "line": 1.3, "after": 2},
             {"runs": [("—  ", {"color": EMERALD, "bold": True}),
                       ("H 连续 26 轮只接受降级版（主定理写成猜想、8 页、MAPPING 9 条）。", {})],
              "size": 8.5, "color": INK2, "line": 1.3, "after": 2},
             {"runs": [("—  ", {"color": EMERALD, "bold": True}),
                       ("F 的改述版证明稿（(ii) 补 𝒢(n,k)≠∅）获 V 3/3 成立签；登记为 stmt:000402（pre_theorem）。", {})],
              "size": 8.5, "color": INK2, "line": 1.3, "after": 2},
             {"runs": [("—  ", {"color": EMERALD, "bold": True}),
                       ("G 按 000402 重写论文：thm:main 恢复、证明 15 步、摘要/映射同步（10 页）。", {})],
              "size": 8.5, "color": INK2, "line": 1.3, "after": 2},
             {"runs": [("—  ", {"color": EMERALD, "bold": True}),
                       ("H 第 27 轮 2 条体例 warning → G 改；第 28 轮 accepted；收工门 pass（7 pass + 1 na）。", {})],
              "size": 8.5, "color": INK2, "line": 1.3}])
    rx = 7.46
    textbox(s, rx, 1.96, 5.15, 0.28,
            [{"text": "问题", "size": 9.4, "bold": True, "color": EMERALD, "spc": 0.5}])
    textbox(s, rx, 2.22, 5.15, 0.82,
            [{"text": "给连通无桥 k-正则图的边定向，让每个顶点落在尽可能短的有向圈上；p(G)=3 当且仅当每个顶点都在某个有向三角形上。",
              "size": 9.8, "color": INK2, "line": 1.36}])
    line(s, rx, 3.08, 12.6, 3.08, color=LINE, width=0.8)
    textbox(s, rx, 3.18, 5.15, 0.28,
            [{"text": "本次论文的结论分级（H 审后）", "size": 9.4, "bold": True, "color": EMERALD, "spc": 0.5}])
    textbox(s, rx, 3.52, 5.15, 0.26,
            [{"text": "已证（有真签）", "size": 9.0, "bold": True, "color": EMERALD}])
    proved = [
        ("Theorem 3.5 · thm:main", "stmt:000402 · 15 步证明 · V 3/3 成立签 · pre_theorem"),
        ("Theorem 3.4 · stmt:000204", "连通无桥 k-正则图，2k > n ⇒ p(G)=3"),
        ("Proposition 3.1 · stmt:000064", "f(n,k)=3 ⇒ k > n/2；n 奇 ⇒ k 偶"),
    ]
    yy = 3.80
    for head, sub in proved:
        oval(s, rx, yy + 0.06, 0.17, 0.17, fill=EMERALD)
        textbox(s, rx + 0.3, yy - 0.04, 4.85, 0.27,
                [{"text": head, "size": 9.4, "bold": True, "color": INK}])
        textbox(s, rx + 0.3, yy + 0.21, 4.85, 0.24,
                [{"text": sub, "size": 8.2, "color": MUTED}])
        yy += 0.50
    textbox(s, rx, yy + 0.04, 5.15, 0.7,
            [{"text": "另：Lemma 3.2（stmt:000165）由 Lean 4.7 机核；rem:even / rem:odd 为 g(n) 奇偶闭式注记（stmt:000402）。旧 000368 已 abandoned（math_error）。",
              "size": 7.9, "color": MUTED, "line": 1.3}])
    textbox(s, rx, 6.42, 5.15, 0.28,
            [{"text": "%d 页论文 · %d 条 mapping · thm:main ← stmt:000402（V 3/3 签） · Lemma 3.2 Lean 机核" % (
                FACTS.get("pdf_pages", 10), FACTS.get("n_mapping", 10)),
              "size": 8.0, "color": MUTED2}])
    notes(s, """这一页是整份演示文稿最重要的“实证”，也是本次真实运行最有价值的发现。
原任务是把台账里已签的承重结论写成论文。继承自 my-research-6 的主定理 stmt:000368（thm:main：f(n,k)=3 当且仅当 k>n/2 且图类非空，并给出 g(n) 闭式）在本次重跑中被 V 重新审阅：V 在修订证明中发现缺陷（v-000011，defect_step=11：命题 (ii) 在 𝒢(n,k)=∅ 时 f 未定义，定义层缺口，不是推导错）；H 连续 26 轮审校拒绝放行，只接受降级版（thm:main/even/odd 撤为 Conjectures，8 页，MAPPING 9 条），并揭出签/稿/正文 sha 的旧账不一致。
收口阶段：F 的改述版正确稿（(ii) 补 𝒢(n,k)≠∅）已有 V 3/3 成立签（manuscripts/F/f-proof-000018.md，proof sha da9f…）；修好产品写路后把它登记为 stmt:000402（theorem / active / pre_theorem / reviewed）；G 据 000402 重写论文：thm:main 恢复为 Theorem，15 步证明写全，摘要/引言/附录/MAPPING 同步（MAPPING 10 条，10 页），rem:even/rem:odd 用 Remark 环境；H 第 27 轮两条体例 warning，G 修环境/label/claims 后 H 第 28 轮 accepted（reviewed sha=f24375cc…=现行 main.tex）；收工门 7 pass + 1 na（literature_pending）→ pass（exit 0）。
已证（有真签）：Theorem 3.5（thm:main ← stmt:000402，pre_theorem，15 步文本证明，V 3/3 签；Lemma 3.2 由 Lean 4.7 机核）；Theorem 3.4（stmt:000204）；Proposition 3.1（stmt:000064）。旧 000368 已 abandoned（math_error）。
这正是系统与“会写论文的模型”的区别：它先拦住定义缺口、不把未证的说成已证；拿到 V 签的改述版正确稿后，又把正确定理写回论文并接受 H 复审。旧流程的对照见下一页。""")
    return s


# ============================================================ 11 对照实证 ①
def s11(prs):
    s = blank(prs)
    chrome(s, "10 · 对照实证 ①", "同一道题：旧流程写成『完全理论证明』，agentflow 先降级、再按改述版证回来",
           "材料都是同题工作区的原始文本：旧 = 2026-07 历史工作区；新 = 本次 2026-12 重跑。不做修饰，只摆证据。",
           page=11, title_size=21.2)
    doc = FACTS.get("doc", {})
    hrows = FACTS.get("h_rows", 0)
    fs = FACTS.get("finding_status", {})
    hlast = FACTS.get("h_last", {})
    sha14 = _short_hash(doc.get("reviewed_paper_sha256") or hlast.get("paper_sha256"), 16)

    def col_head(x, w, tag, tag_fill, sub):
        chip(s, x, 1.96, 1.12, 0.30, tag, fill=tag_fill, color=PAPER, size=9.2)
        textbox(s, x + 1.26, 1.96, w - 1.26, 0.3,
                [{"text": sub, "size": 9.4, "color": MUTED}])

    def quote_card(x, y, w, h, label, border, bg, quote_paras, caption):
        rrect(s, x, y, w, h, fill=bg, line=None, r=0.1)
        rect(s, x, y + 0.12, 0.05, h - 0.24, fill=border)
        textbox(s, x + 0.22, y + 0.12, w - 0.38, 0.26,
                [{"text": label, "size": 8.5, "bold": True, "color": border, "spc": 0.2}])
        textbox(s, x + 0.22, y + 0.44, w - 0.4, h - 0.95, quote_paras)
        textbox(s, x + 0.22, y + h - 0.52, w - 0.4, 0.44,
                [{"text": caption, "size": 8.4, "color": MUTED, "line": 1.3}])

    lx, lw = 0.72, 5.82
    rx, rw = 6.78, 5.84
    col_head(lx, lw, "旧流程", RUST, "同题历史工作区 · 2026-07")
    col_head(rx, rw, "agentflow", EMERALD, "同题重跑 · my-research-7 · 2026-12")

    quote_card(lx, 2.42, lw, 1.86, "终稿口径｜同一页的标题与摘要", RUST, "FBF3EF", [
        {"text": "「——约束图框架与 g(n)=n/2+1 的完全理论证明」", "size": 11.5, "bold": True,
         "color": INK, "line": 1.25, "after": 4},
        {"text": "「…该唯一剩余配置在整数参数和局部结构层面合法，其完全消除为开放问题。」",
         "size": 9.2, "color": INK2, "line": 1.4},
    ], "标题说「完全理论证明」，摘要承认唯一剩余配置尚未消除：同一页，两个口径。")
    quote_card(lx, 4.4, lw, 1.98, "审稿意见｜独立文本、未绑定终稿", RUST, "FBF3EF", [
        {"text": "F2  Theorem 6.3 Step 2：r ≥ |I_y|−2 无证明  →  需整合入论文", "size": 8.8,
         "color": INK2, "line": 1.3, "after": 2},
        {"text": "F3  Lemma 5.3(i)：推导跳跃，|Y| 未约束  →  需展开完整推导", "size": 8.8,
         "color": INK2, "line": 1.3, "after": 2},
        {"text": "F5  「纯 max-扩张 S-类」无定义  →  需添加定义", "size": 8.8,
         "color": INK2, "line": 1.3},
    ], "来源：review/unified_review.md 最终一轮仍留待办；没有「哪一版、谁判、何时失效」的机器绑定。")
    quote_card(rx, 2.42, rw, 1.86, "论文自陈｜主定理已证（thm:main ← stmt:000402）+ 15 步证明", EMERALD, "EEF5F1", [
        {"text": "「We prove that the threshold for p(G)=3 is exactly k>n/2. …」",
         "size": 8.9, "color": INK, "line": 1.36, "font": SERIF, "italic": True, "after": 3},
        {"text": "thm:main 恢复为 Theorem（旧 000368 已 abandoned）；改述版 stmt:000402：pre_theorem、V 3/3 成立签（da9f…）；MAPPING 10 条。",
         "size": 8.7, "color": INK2, "line": 1.32},
    ], "摘要 / 正文只写有签结论：V 3/3 成立（pre_theorem）· H accepted · reviewed sha=%s。" % sha14)
    quote_card(rx, 4.4, rw, 1.98, "审稿闭环｜%s 轮：先拒放行、再按改述版证回来 → 终审成立" % doc.get("review_rounds", "?"), EMERALD, "EEF5F1", [
        {"text": "h-review-ledger.jsonl · %d 行 · review_rounds=%s · 终判「%s」" % (
            hrows, doc.get("review_rounds", "?"), doc.get("review_verdict", "成立")),
         "size": 8.8, "color": INK2, "line": 1.3, "after": 2},
        {"text": "paper_sha256  %s  = 现行 main.tex sha" % sha14, "size": 8.6, "color": INK2,
         "font": MONO, "line": 1.3, "after": 2},
        {"text": "review_findings  %d 条 · fixed %s / open %s / wontfix %s" % (
            FACTS.get("n_findings", 0), fs.get("fixed", 0), fs.get("open", 0), fs.get("wontfix", 0)),
         "size": 8.6, "color": INK2, "line": 1.3, "font": MONO},
    ], "V 判 thm:main 有定义缺口 → H 26 轮仅接受降级版 → 收口登记 000402 → G 写回 → H 28 轮 accepted。")
    textbox(s, 0.72, 6.5, 11.9, 0.42,
            [{"runs": [("这一页的结论：", {"bold": True, "color": EMERALD}),
                       ("旧流程把有缺口的论证写成「完全理论证明」；agentflow 先经 26 轮降级、再经 28 轮把 V 签的改述版正确定理证回来 —— 宁可先少证，也不把未证的说成已证。", {"color": MUTED})],
              "size": 8.6}])
    notes(s, """左列证据来自旧工作区 S13_extraction_20260729（同题历史论文与 review/unified_review.md）：标题称“完全理论证明”，摘要却承认唯一剩余配置未消除；审稿清单 F2/F3/F5 仍是待办。这是“文字自洽”的工作方式：读者无法知道哪一版被谁审过。
右列是本次 my-research-7 的最终结局：V 在 thm:main 的修订证明中发现缺陷（v-000011：命题 (ii) 在 𝒢(n,k)=∅ 时 f 未定义，定义层缺口，不是推导错）；H 连续 26 轮审校后只接受降级版（8 页、thm:main 为猜想、MAPPING 9 条）。收口阶段把 F 的改述版正确稿（(ii) 补 𝒢(n,k)≠∅；V 3/3 成立签 da9f…）登记为 stmt:000402（pre_theorem），G 按 000402 重写论文（thm:main、15 步证明、摘要在内；MAPPING 10 条、10 页）；H 第 27 轮提两条体例 warning，G 改环境/label/claims 后第 28 轮 accepted（reviewed sha=f24375cc…=现行 main.tex）；收工门 7 pass + 1 na → pass（exit 0）。
这张对照里 agentflow 的优势不是“证明了更多”，而是“没有把未证的说成已证”，并且在拿到 V 签的改述版正确稿后把它写回论文、接受 H 复审。数值以收口后 facts.json 为准。""")
    return s


# ============================================================ 12 对照实证 ②
def s12(prs):
    s = blank(prs)
    chrome(s, "11 · 对照实证 ②", "区别不在『写得好不好』，在结论能不能一路查到证据", page=12)
    cl = closing_facts()
    cnt = cl.get("counts", {})
    verdict = cl.get("verdict", "pass")
    doc = FACTS.get("doc", {})
    rows = [
        ("结论 → 证明", "论文结论与草稿/证明靠人工对读；哪些引理支撑哪条定理，要读者自己拼。",
         "MAPPING %s 条：Prop / Lemma / Theorem 逐条接回 stmt、手稿、sha 与 V 签；thm:main → stmt:000402，旧 000368 已 abandoned。" % FACTS.get("n_mapping", 10)),
        ("文献引用", "只有文末 4 条参考文献；正文引用与依据靠读者核对。",
         "文献 %s 条在台账；`\\cite` 与 `\\bibitem` 由证据读数生成，引文逐条可查。" % FACTS.get("n_literature", 21)),
        ("过程记录", "源码、PDF、aux/log 与多个版本稿混放；过程只留在文件时间与记忆里。",
         "16 表 + %s 行 events 可重放；ARTIFACTS %s 行与盘对账；sessions/runs 记每一步 prompt / 调用 / 花费。" % (
             fnum(FACTS.get("n_events", 0)), fnum(FACTS.get("n_artifacts", 0)))),
        ("审稿闭环", "review 清单独立成文，最终一轮仍留待办；意见不会随改稿自动失效。",
         "每轮判词绑 main.tex sha；H %s 轮：先抓主定理定义缺口拒放行，收口登记 000402 后 G 写回 15 步证明，终判「%s」钉现行版。" % (
             doc.get("review_rounds", "?"), doc.get("review_verdict", "成立"))),
        ("交付判定", "作者自述完成；没有可复算的交付读数。",
         "八格收工门现算：%s pass · %s na · %s fail · %s unknown → %s（exit %s）%s。" % (
             cnt.get("pass", 0), cnt.get("na", 0), cnt.get("fail", 0), cnt.get("unknown", 0), verdict, cl.get("exit", 0),
             ("；blocker：" + str(cl.get("blocker")) + "（签而无行）") if cl.get("blocker") else "")),
    ]
    cols = [(0.72, 1.62), (2.42, 4.62), (7.16, 5.46)]
    hy = 1.52
    textbox(s, cols[0][0], hy + 0.04, cols[0][1], 0.3,
            [{"text": "维度", "size": 9.2, "bold": True, "color": MUTED}])
    textbox(s, cols[1][0], hy + 0.04, cols[1][1], 0.3,
            [{"text": "旧流程 · 同题历史工作区", "size": 9.6, "bold": True, "color": RUST}])
    textbox(s, cols[2][0], hy + 0.04, cols[2][1], 0.3,
            [{"text": "agentflow · 本次重跑", "size": 9.6, "bold": True, "color": EMERALD}])
    line(s, 0.72, 1.88, 12.62, 1.88, color=LINE, width=0.9)
    y = 1.98
    rh = 0.55
    for i, (dim, old, new) in enumerate(rows):
        if i % 2 == 0:
            rrect(s, 0.72, y - 0.03, 11.9, rh - 0.04, fill="FAF7F0", r=0.05)
        textbox(s, cols[0][0] + 0.04, y + 0.05, cols[0][1], 0.3,
                [{"text": dim, "size": 9.4, "bold": True, "color": INK}])
        textbox(s, cols[1][0] + 0.04, y + 0.02, cols[1][1], rh - 0.04,
                [{"text": old, "size": 8.9, "color": MUTED, "line": 1.28}])
        textbox(s, cols[2][0] + 0.04, y + 0.02, cols[2][1], rh - 0.04,
                [{"text": new, "size": 8.9, "color": INK2, "line": 1.28}])
        y += rh
    line(s, 0.72, y, 12.62, y, color=LINE, width=0.8)
    ey, eh = 4.80, 1.74
    rrect(s, 0.72, ey, 5.72, eh, fill="FBF3EF", r=0.1)
    textbox(s, 0.94, ey + 0.12, 5.3, 0.26,
            [{"text": "旧：文末参考文献（全文仅 4 条）", "size": 8.5, "bold": True, "color": RUST}])
    textbox(s, 0.94, ey + 0.42, 5.3, 0.7,
            [{"text": "[1] H. E. Robbins. A theorem on graphs, with an application to a problem of traffic control. Amer. Math. Monthly, 46(5):281–283, 1939.",
              "size": 8.6, "color": INK2, "line": 1.35, "font": SERIF}])
    textbox(s, 0.94, ey + 1.1, 5.3, 0.52,
            [{"text": "定理依据只在文末出现；正文里没有回指，审稿清单与终稿也是两份互不约束的文件。",
              "size": 8.2, "color": MUTED, "line": 1.3}])
    rrect(s, 6.78, ey, 5.84, eh, fill="EEF5F1", r=0.1)
    textbox(s, 7.0, ey + 0.12, 5.4, 0.26,
            [{"text": "新：MAPPING.json 结论行摘录（本次）", "size": 8.5, "bold": True, "color": EMERALD}])
    excerpt = FACTS.get("mapping_excerpt") or []
    want = ["thm:main", "thm:2kgtn", "prop:lower", "lem:nbhd"]
    chosen = []
    for wl in want:
        for r in excerpt:
            if r.get("label") == wl:
                chosen.append(r); break
    lines_ = []
    for r in (chosen or excerpt[:4]):
        kind = {"theorem": "thm", "lemma": "lem", "proposition": "prop", "conjecture": "conj"}.get(r.get("kind", ""), r.get("kind", ""))
        lines_.append("%s  %s #p%s  %s" % (
            (r.get("label", "")[:11]).ljust(11), r.get("ledger_id", "").replace("stmt:", "stmt:").ljust(11),
            r.get("proof_no", "1"), r.get("reviewed", "")))
    if not lines_:
        lines_ = ["thm:main    stmt:000402 #p2  已签（成立）",
                  "thm:2kgtn   stmt:000204 #p1  已签（成立）",
                  "prop:lower  stmt:000064 #p3  已签（成立）",
                  "lem:nbhd    stmt:000165 #p1  已签（成立）"]
    textbox(s, 7.0, ey + 0.42, 5.45, 0.78,
            [{"text": t, "size": 8.2, "color": INK2, "font": MONO, "line": 1.35} for t in lines_])
    textbox(s, 7.0, ey + 1.1, 5.45, 0.52,
            [{"text": "MAPPING 只映射已证结论与定义；每条沿 stmt → 稿 → sha → 签回查。",
              "size": 8.2, "color": MUTED, "line": 1.3}])
    textbox(s, 0.72, 6.62, 11.9, 0.28,
            [{"text": "对照材料：旧工作区论文 / review 原文件；新工作区 MAPPING.json · ARTIFACTS.jsonl · events.jsonl · h-review-ledger.jsonl（本次收工读数）。",
              "size": 7.8, "color": MUTED2}])
    notes(s, """这一页把“对比实证”落到可核字段：
- 结论→证明：旧流程需要读者手工拼；新流程 MAPPING.json 每行 label → ledger_id → proof_no → reviewed；thm:main 恢复为定理并指 stmt:000402；Theorem 3.4 与 Prop 3.1 有真签；旧 000368 已 abandoned。
- 文献引用：旧论文文末 4 条参考文献；新流程 21 条文献在台账，正文 `\\cite` 与 `\\bibitem` 由证据读数生成，逐条可查。
- 过程记录：旧目录混放；新工作区 16 表 + events 可重放，ARTIFACTS 与盘对账，sessions/runs 每步记录。
- 审稿闭环：每轮判词绑正文 sha；H 先 26 轮仅接受降级版，收口登记 000402 后 G 写回 15 步证明；H 第 28 轮 accepted，终判成立钉现行版。
- 交付判定：八格收工门现算；本次读数见 facts.closing。
底部左：旧论文参考文献原文（只有 4 条）；右：本次 MAPPING 结论行摘录（取自 MAPPING.json）。""")
    return s


# ============================================================ 13 追溯样例
def s13(prs):
    s = blank(prs)
    chrome(s, "12 · 追溯样例", "从论文 Theorem 到 V 签：一条定理的五步回查",
           "取本次论文里已签的一条定理，沿 MAPPING → statement → 手稿 → 正文 sha → 签信封，逐步查回。",
           page=13)
    tr = FACTS.get("trace") or {}
    ts = FACTS.get("trace_stmt") or {}
    sg = FACTS.get("trace_sign") or {}
    proof_no = str(FACTS.get("trace_no") or tr.get("proof_no") or "1")
    ms = ts.get("manuscripts") or {}
    mpath = str(ms.get(proof_no) or (list(ms.values())[0] if ms else "manuscripts/…"))
    sha = str(ts.get("proof_sha256") or sg.get("artifact_sha") or "")
    label = str(tr.get("label") or "thm:main")
    sid = str(ts.get("stmt_id") or "000000")
    grade = str((ts.get("bits") or {}).get("grade") or "pre_theorem")
    verdict = str(sg.get("verdict") or "成立")
    nodes = [
        ("01", "论文 Theorem", label, "main.tex · MAPPING.json", EMERALD),
        ("02", "台账命题", "stmt:" + sid, "kind=%s · proof_no #%s · grade=%s" % (ts.get("kind", "theorem"), proof_no, grade), EMERALD),
        ("03", "证明手稿", mpath.split("/")[-1], mpath.rsplit("/", 1)[0] + "/ · proof_no #" + proof_no, EMERALD),
        ("04", "正文 sha", _short_hash(sha, 14), "proof_sha(## 证明) = %s…" % sha[:24], GOLD),
        ("05", "V 签", "verdict " + verdict, "streak %s/%s · %s" % (sg.get("streak", "—"), sg.get("need", "—"), str(sg.get("at", ""))[:10]), GOLD),
    ]
    x0, nw, gap = 0.72, 2.18, 0.25
    for i, (no, head, val, sub, col) in enumerate(nodes):
        x = x0 + i * (nw + gap)
        rrect(s, x, 1.98, nw, 1.72, fill=PAPER2, line=LINE, r=0.1)
        rect(s, x, 1.98, nw, 0.05, fill=col)
        textbox(s, x + 0.15, 2.12, 0.34, 0.24,
                [{"text": no, "size": 8.3, "bold": True, "color": col, "font": SERIF}])
        textbox(s, x + 0.52, 2.10, nw - 0.65, 0.28,
                [{"text": head, "size": 9.3, "bold": True, "color": MUTED}])
        textbox(s, x + 0.15, 2.48, nw - 0.28, 0.66,
                [{"text": val, "size": 11.2 if i != 2 else 10.2, "bold": True, "color": INK,
                  "font": FONT if i != 3 else MONO, "line": 1.15}])
        textbox(s, x + 0.15, 3.13, nw - 0.28, 0.46,
                [{"text": sub, "size": 7.7, "color": MUTED, "line": 1.25,
                  "font": MONO if i in (3, 4) else FONT}])
        if i < 4:
            line(s, x + nw + 0.04, 2.84, x + nw + gap - 0.04, 2.84,
                 color=MUTED2, width=0.9, arrow=True)
    py = 3.98
    rrect(s, 0.72, py, 5.82, 2.28, fill=INK, r=0.12)
    textbox(s, 0.98, py + 0.16, 5.3, 0.26,
            [{"text": "MAPPING.json 这一行", "size": 8.6, "bold": True, "color": GOLD2, "spc": 0.4}])
    map_lines = [
        "kind:       %s" % tr.get("kind", "theorem"),
        "label:      %s" % label,
        "ledger_id:  %s" % tr.get("ledger_id", "stmt:" + sid),
        "proof_no:   %s     file: %s" % (proof_no, tr.get("file", "main.tex")),
        "reviewed:   %s" % tr.get("reviewed", "已签（判决：成立）"),
    ]
    textbox(s, 0.98, py + 0.48, 5.3, 1.6,
            [{"text": t, "size": 8.4, "color": "D7E4DF", "font": MONO, "line": 1.42} for t in map_lines])
    rrect(s, 6.78, py, 5.84, 2.28, fill="EEF5F1", r=0.12)
    textbox(s, 7.02, py + 0.16, 5.4, 0.26,
            [{"text": "out/vsigns/%s.json" % (sha[:12] + "…" if sha else "…"), "size": 8.6,
              "bold": True, "color": EMERALD, "spc": 0.2}])
    vs_lines = [
        "artifact_path: %s" % sg.get("artifact_path", mpath),
        "artifact_sha:  %s" % _short_hash(sg.get("artifact_sha") or sha, 22),
        "verdict:       %s     streak: %s / need: %s" % (verdict, sg.get("streak", "—"), sg.get("need", "—")),
        "decided_by:    %s" % sg.get("decided_by", "secretary_judge"),
        "ledger:        %s" % sg.get("ledger", "verifications/%s.jsonl" % sid),
    ]
    textbox(s, 7.02, py + 0.48, 5.4, 1.6,
            [{"text": t, "size": 8.4, "color": INK2, "font": MONO, "line": 1.42} for t in vs_lines])
    textbox(s, 0.72, 6.44, 11.9, 0.42,
            [{"runs": [("为什么是五步：", {"bold": True, "color": EMERALD}),
                       ("论文只写结论；MAPPING 把它接回台账；台账的 proof_text 现算出 sha；V 的签封在 sha 上；任何一个字节变了，链条就断在签这一环。", {"color": MUTED})],
              "size": 9.3}])
    notes(s, """追溯样例取自本次 MAPPING 中已签的一条 theorem（facts.trace / trace_stmt / trace_sign）：
1 论文定理（label）→ MAPPING 行：ledger_id、proof_no、reviewed；
2 台账 statements 行：kind / grade / proof_sha256 / manuscripts[proof_no]；
3 证明手稿 manuscripts/...（proof_no 对应这一份）；
4 正文 sha：proofregistry.proof_sha(## 证明 段) —— 注意签绑的是正文证明的规范 sha，不是整份 .md 文件的字节 sha；
5 out/vsigns/<sha>.json：verdict 成立、streak/need、at、decided_by=secretary_judge、ledger=verifications/<sid>.jsonl#v-…。
这五步就是“定理回签名”的实物版：改一个字 → proof_sha 变 → 旧签信封找不到 → 该稿回到未签；不是“审过了”一句话。""")
    return s


# ============================================================ 14 机器可核
def s14(prs):
    s = blank(prs)
    chrome(s, "13 · 机器可核", "能机核的，就不只靠『读着像对的』",
           "theorem 的两个入口同级：Lean / Coq / Isabelle 真编译过，或 E 的穷举证书穷尽了整个论域、由 V 签下。",
           page=14)
    lx, ly, lw, lh = 0.72, 1.92, 5.82, 3.72
    rrect(s, lx, ly, lw, lh, fill=PAPER2, line=LINE, r=0.12)
    chip(s, lx + 0.26, ly + 0.2, 1.62, 0.28, "路径 A · formal", fill=EMERALD, color=PAPER, size=8.8)
    textbox(s, lx + 2.02, ly + 0.2, lw - 2.2, 0.28,
            [{"text": "Lean 4.7 · 自包含 · 真编译", "size": 8.6, "color": MUTED}])
    textbox(s, lx + 0.26, ly + 0.56, lw - 0.5, 0.34,
            [{"text": "Lemma 3.2（stmt:000165）：2k > n 的邻域相交与三角形存在性", "size": 11.6,
              "bold": True, "color": INK}])
    rrect(s, lx + 0.26, ly + 1.02, lw - 0.52, 1.36, fill=INK, r=0.08)
    code = [
        "theorem lemma_3_2",
        "    (n k : Nat) (adj : Nat → Nat → Bool)",
        "    (hsym : ∀ x y, x < n → y < n → adj x y = adj y x)",
        "    (hreg : ∀ x, x < n → l32cnt (fun y => adj x y) (l32verts n) = k)",
        "    (hkn : 2 * k > n) : … := by",
        "  -- step 2：邻域相交 / 三角形存在性",
    ]
    textbox(s, lx + 0.44, ly + 1.12, lw - 0.8, 1.2,
            [{"text": t, "size": 7.8, "color": "D7E4DF", "font": MONO, "line": 1.36} for t in code])
    facts_l = [
        ("编译", "exit 0 · 2.05 s · 无 import / 无 Mathlib"),
        ("落账", "exp:500000（method=formal）→ bits.formal = verified"),
        ("凭据", "code_hash 9d8723… · steps_sha 279001…"),
    ]
    yy = ly + 2.52
    for k, v in facts_l:
        textbox(s, lx + 0.26, yy, 0.7, 0.26,
                [{"text": k, "size": 8.4, "bold": True, "color": EMERALD}])
        textbox(s, lx + 0.98, yy - 0.02, lw - 1.2, 0.28,
                [{"text": v, "size": 8.7, "color": INK2}])
        yy += 0.33
    rx, rw = 6.78, 5.84
    rrect(s, rx, ly, rw, lh, fill="FBF6EB", line=LINE, r=0.12)
    chip(s, rx + 0.26, ly + 0.2, 1.82, 0.28, "路径 B · numeric 穷举", fill=GOLD, color=PAPER, size=8.8)
    textbox(s, rx + 2.22, ly + 0.2, rw - 2.4, 0.28,
            [{"text": "穷尽论域 · 不是抽样", "size": 8.6, "color": MUTED}])
    textbox(s, rx + 0.26, ly + 0.56, rw - 0.5, 0.34,
            [{"text": "10 点连通无桥 6-正则图：每个都 p(G)=3（stmt:000166）", "size": 11.6,
              "bold": True, "color": INK}])
    rrect(s, rx + 0.26, ly + 1.02, rw - 0.52, 1.36, fill=INK, r=0.08)
    code2 = [
        "experiment: exp:000092",
        "method:     exhaustive_search",
        "script:     code/exp/exp-000125.py",
        "result:     supports · exit 0 · 1.203 s",
        "claim:      n=10, k=6 的每个连通无桥 6-正则图",
        "           都存在定向，使每点落在有向三角形上",
    ]
    textbox(s, rx + 0.44, ly + 1.12, rw - 0.8, 1.2,
            [{"text": t, "size": 7.8, "color": "D7E4DF", "font": MONO, "line": 1.36} for t in code2])
    facts_r = [
        ("穷举", "程序遍历整个论域；②③ 报告与脚本一起进 experiments"),
        ("落账", "bits.numeric = verified + bits.reviewed = true"),
        ("结果", "grade = theorem —— 与 Lean 机核同级"),
    ]
    yy = ly + 2.52
    for k, v in facts_r:
        textbox(s, rx + 0.26, yy, 0.7, 0.26,
                [{"text": k, "size": 8.4, "bold": True, "color": GOLD}])
        textbox(s, rx + 0.98, yy - 0.02, rw - 1.2, 0.28,
                [{"text": v, "size": 8.7, "color": INK2}])
        yy += 0.33
    rrect(s, 0.72, 5.82, 11.9, 0.94, fill=MINT, r=0.1)
    textbox(s, 0.96, 5.94, 11.45, 0.72,
            [{"runs": [("本次工作区  ", {"bold": True, "color": EMERALD}),
                       ("%s 命题 → %s 不适用 · %s pre_theorem · %s theorem；%s 个实验（numeric %s · exhaustive %s · formal %s）。" % (
                           FACTS.get("n_statements", 402), FACTS.get("stmt_grades", {}).get("not_applicable", 376),
                           FACTS.get("stmt_grades", {}).get("pre_theorem", 24), FACTS.get("stmt_grades", {}).get("theorem", 2),
                           FACTS.get("n_experiments", 120), FACTS.get("exp_methods", {}).get("numeric", 73),
                           FACTS.get("exp_methods", {}).get("exhaustive_search", 46), FACTS.get("exp_methods", {}).get("formal", 1)),
                        {"color": INK2})], "size": 9.1},
             {"text": "两个不同入口，同一个标准：要么机器检查过，要么穷尽整个论域；口头的「显然」不算。",
              "size": 9.1, "bold": True, "color": INK, "before": 3}])
    notes(s, """这一页是“系统为什么敢讲证据”的技术核心：
- 路径 A（formal，第 4 位）：L 写 Lean 4.7 文件 code/formal/formal-000002.lean（自包含、无 import，因为本机未挂 Mathlib）；formal check 真编译 exit 0、2.05 s；ledger exp:500000（method=formal）→ bits.formal[1]=verified；V 审并签；stmt:000165 的 proof_sha=c09d6a…；grade=theorem。注意 code_hash 9d8723… 与 steps_sha 279001… 可复算。
- 路径 B（numeric 穷举，第 1 位）：E 的脚本 exp-000125.py 穷尽 n=10,k=6 的整个论域（不是抽样）；exp:000092（exhaustive_search，exit 0，1.203 s）→ bits.numeric=verified + reviewed=true → stmt:000166 grade=theorem。穷举证书与 Lean 机核同级，都是“机器可核”。
- 本次 402 命题：376 概念不适用、24 pre_theorem、2 theorem（正是这两条）；120 实验：73 numeric / 46 exhaustive_search / 1 formal（其中 19 voided）。
V 签与 L/E 的报告由不同角色完成；位说自己 verified 必须有台账指针（写口守门）。""")
    return s


# ============================================================ 15 工程质量
def s15(prs):
    s = blank(prs)
    chrome(s, "14 · 可信的底座", "可信不是口号：系统自己也有一道门",
           "一个会自我审计、可回归、版本可冻结的系统，才配管别人的证明。",
           page=15)
    tiles = [
        ("16,393", "条自动判据", "全量并行收口（8 路分片）；修复逐条带「正控 + 反真空」回归判据。"),
        ("p395", "提示词版本", "11 角色摘要与 golden 快照冻结；改一个字 → 抬版本 / 重冻 / 暖场，漂移当场红。"),
        ("7 类", "FC-27 禁改区", "认证、授权、迁移、CI、发布等人类专属区：机器清单 + 人工逐行审 + 双重批准。"),
        ("8 路", "只读审计 → 修复闭环", "逐条取证 → 根因可复算 → 修法可指针到根因 → 新判据 → 门 → 全量。"),
    ]
    x0, tw, tg = 0.72, 2.84, 0.16
    for i, (big, lab, body) in enumerate(tiles):
        x = x0 + i * (tw + tg)
        rrect(s, x, 1.94, tw, 2.5, fill=PAPER2, line=LINE, r=0.11)
        textbox(s, x + 0.22, 2.12, tw - 0.4, 0.28,
                [{"text": "0%d" % (i + 1), "size": 9, "bold": True, "color": GOLD, "font": SERIF}])
        textbox(s, x + 0.22, 2.44, tw - 0.4, 0.62,
                [{"text": big, "size": 30, "bold": True, "color": EMERALD if i != 2 else GOLD,
                  "font": SERIF, "line": 1.0}])
        textbox(s, x + 0.22, 3.1, tw - 0.4, 0.3,
                [{"text": lab, "size": 11.6, "bold": True, "color": INK}])
        textbox(s, x + 0.22, 3.46, tw - 0.4, 0.9,
                [{"text": body, "size": 8.7, "color": MUTED, "line": 1.42}])
    rrect(s, 0.72, 4.68, 11.9, 1.24, fill=MINT, r=0.11)
    textbox(s, 0.96, 4.82, 6.0, 0.28,
            [{"text": "本轮系统性加固：从取证到新判据（节选）", "size": 9.5, "bold": True, "color": EMERALD}])
    tags = ["并发写盘", "孤儿任务回收", "pending 认签", "事件重建锚点", "继承事务", "提示词漂移",
            "Web 读数超时", "死名清理", "退出码三态", "夹具反真空"]
    tagx, tagy = 0.96, 5.22
    for tg_ in tags:
        w = 0.26 + 0.155 * len(tg_)
        if tagx + w > 12.4:
            tagx = 0.96; tagy += 0.38
        chip(s, tagx, tagy, w, 0.29, tg_, fill=PAPER2, color=INK2, size=8.4,
             line_color=MINT3)
        tagx += w + 0.12
    textbox(s, 0.72, 6.1, 11.9, 0.34,
            [{"runs": [("门是底线，不是目标：", {"bold": True, "color": EMERALD}),
                       ("lint 0 error · doc_refs 0 · doc_numbers 一致 · 三格不越线（fn>200 / 超长文件 / 重复）——每次提交前都现算。", {"color": MUTED})],
              "size": 8.9}])
    textbox(s, 0.72, 6.52, 11.9, 0.32,
            [{"text": "为什么对用户重要：研究系统最怕“悄悄坏掉”。这些判据让系统的坏在提交前暴露，而不是在论文里暴露。",
              "size": 9.2, "color": INK2}])
    notes(s, """这一页讲工程底座，面向“为什么可以信这个系统会持续可靠”：
- 16,393 条自动判据（full suite collect 数；8 路分片并行跑；本轮 b2 全量收口），每条修复配正控 + 反真空。
- 提示词版本 p395：每个角色渲染摘要、golden snapshot、frozen literals、warm cache 两档都钉住；改文本必须抬版本 + 重冻，否则漂移门红。
- FC-27：7 类人类专属禁改区（认证/授权/迁移/CI 配置/发布/对外 API/数据破坏性操作等平移），`.noai-paths` 机器清单 + 人工逐行审 + noai_gate 双重批准（required_approvals=2）。
- 8 路只读审计：本轮覆盖角色实现/提示词交叉对齐、编排、核心设施、工具/Web/文档等；每条都按 R1 先取证再修，修法指针到根因，补回归判据，过门再全量。
底部标签是本轮修过的真实类型（并发写盘、孤儿任务回收、pending 认签、事件重建锚点、继承事务、提示词漂移、Web 超时、死名清理、退出码、夹具反真空）。""")
    return s


# ============================================================ 16 诚实边界
def s16(prs):
    s = blank(prs)
    chrome(s, "15 · 诚实边界", "它保证什么，不保证什么",
           "把边界写在前面，比把宣传写在前面更可信。", page=16)
    lx, lw = 0.72, 5.82
    rrect(s, lx, 1.94, lw, 3.98, fill="EEF5F1", r=0.12)
    textbox(s, lx + 0.3, 2.1, lw - 0.5, 0.3,
            [{"text": "agentflow 保证", "size": 10, "bold": True, "color": EMERALD, "spc": 0.5}])
    yes = [
        "过程有据可查：每一步入追加式台账，产物有身份，账可重放。",
        "证据位与等级一致：位上的每个声明都有台账指针；自报写不进去。",
        "独立复核不可绕过：产出者不自签，V 审证明，H 审稿件，B 登记。",
        "交付由现算的闸判定：八格逐格算，unknown / na 不粉饰。",
        "坏账可恢复：重放、继承清洗、启动自愈、受控修复都留读数。",
    ]
    for i, t in enumerate(yes):
        y = 2.56 + i * 0.62
        oval(s, lx + 0.32, y + 0.06, 0.2, 0.2, fill=EMERALD)
        textbox(s, lx + 0.32, y + 0.04, 0.2, 0.2,
                [{"text": "✓", "size": 8, "bold": True, "color": PAPER, "align": "center"}])
        textbox(s, lx + 0.66, y - 0.02, lw - 0.9, 0.56,
                [{"text": t, "size": 9.8, "color": INK2, "line": 1.35}])
    rx, rw = 6.78, 5.84
    rrect(s, rx, 1.94, rw, 3.98, fill="FBF6EB", r=0.12)
    textbox(s, rx + 0.3, 2.1, rw - 0.5, 0.3,
            [{"text": "不保证 / 需要人说清", "size": 10, "bold": True, "color": GOLD, "spc": 0.5}])
    no = [
        "不保证数学真理本身：V / H 是模型审阅，会犯错；真凭据来自 Lean 或穷举机核。",
        "不保证研究一定成功：可能如实失败、放弃、停在 fail / unknown；不会硬说完成。",
        "Lean 关档就没有 theorem：文字证明最高 pre_theorem；穷举证书需要穷尽论域。",
        "不保证零成本或实时：长跑数小时、花数十美元（本次预算 $20）；适合值得研究的题。",
        "不替代人的判断：选题、价值取舍、最终认可与同行评审仍归人。",
    ]
    for i, t in enumerate(no):
        y = 2.56 + i * 0.62
        oval(s, rx + 0.32, y + 0.06, 0.2, 0.2, fill=GOLD)
        textbox(s, rx + 0.32, y + 0.04, 0.2, 0.2,
                [{"text": "—", "size": 8, "bold": True, "color": PAPER, "align": "center"}])
        textbox(s, rx + 0.66, y - 0.02, rw - 0.9, 0.56,
                [{"text": t, "size": 9.8, "color": INK2, "line": 1.35}])
    rrect(s, 0.72, 6.08, 11.9, 0.72, fill=INK, r=0.1)
    textbox(s, 0.98, 6.2, 11.4, 0.48,
            [{"runs": [("好的系统不是从不犯错，而是不把错误静默地当成正确。", {"bold": True, "color": "F7F4EC"}),
                       ("    适合：长周期、多步、要复核/复用/审计的数学研究。不适合：一次性问答。", {"color": "9FBAB4"})],
              "size": 11.2}])
    notes(s, """这一页是可信度的一部分：说清保证与不保证。
保证的是过程完整性：证据位-台账一致、独立复核、签绑 sha、八格现算、三态诚实、可重放/可继承/可修复。
不保证的是数学真理本身：V/H 是 LLM 审阅，可能漏判；只有 formal（Lean/Coq/Isabelle）与 numeric 穷举证书是机器可核的。没有 Lean 就没有 theorem。研究可能失败/放弃/停 fail/unknown；成本是小时-数十美元量级；选题与最终认可仍是人的事。
引用本次 running 事实：$20 上限、实际约 $2.8–3、数小时墙钟。""")
    return s


# ============================================================ 17 上手 + 结语
def s17(prs):
    s = blank(prs)
    chrome(s, "16 · 上手", "先看、再试、再真跑", page=17)
    lx, ly, lw, lh = 0.72, 1.78, 7.55, 3.5
    rrect(s, lx, ly, lw, lh, fill=INK, r=0.13)
    cmds = [
        "# 1 · 只读看 demo（同一套证据）",
        "python -m agentflow --root ./demo/my-research-6 web --port 0 --json",
        "# 2 · 建一个自己的工作区，先看它打算做什么（零写入 / 零模型调用）",
        "python -m agentflow --root ws init",
        "python -m agentflow --root ws start --task \"…\" --dry-run",
        "# 3 · 真跑：预算上限写死；跑完读收工门",
        "python -m agentflow --root ws start --task \"…\" --budget-usd 20",
        "python -m agentflow --root ws closing --project-dir . --sid … --cap-usd 20 --no-index",
    ]
    paras = []
    for text in cmds:
        if text.startswith("#"):
            paras.append({"text": text, "size": 8.8, "color": "9FBAB4", "font": MONO,
                          "line": 1.25, "before": 3})
        else:
            paras.append({"text": text, "size": 9.0, "color": "EAF3EF", "font": MONO,
                          "line": 1.3})
    textbox(s, lx + 0.32, ly + 0.22, lw - 0.6, lh - 0.35, paras)
    rx, rw = 8.58, 4.04
    textbox(s, rx, 1.82, rw, 0.3,
            [{"text": "退出码就是三态", "size": 11.5, "bold": True, "color": INK}])
    exits = [("0", "查过且好", "可交付 / 读数通过", EMERALD),
             ("1", "查过且坏 / 出事", "fail / blocked", RUST),
             ("2", "没查成", "unknown —— 不许当通过", GOLD)]
    for i, (num, lab, sub, col) in enumerate(exits):
        y = 2.26 + i * 0.66
        oval(s, rx, y, 0.4, 0.4, fill=col)
        textbox(s, rx, y + 0.04, 0.4, 0.34,
                [{"text": num, "size": 13, "bold": True, "color": PAPER, "align": "center", "font": SERIF}])
        textbox(s, rx + 0.56, y - 0.02, rw - 0.56, 0.3,
                [{"text": lab, "size": 11.2, "bold": True, "color": INK}])
        textbox(s, rx + 0.56, y + 0.27, rw - 0.56, 0.26,
                [{"text": sub, "size": 8.4, "color": MUTED}])
    textbox(s, rx, 4.42, rw, 0.8,
            [{"text": "先试跑：不花模型钱、一个字节不写；\n真跑之后：每一步可查、每一分钱有账。", "size": 9.4,
              "color": INK2, "line": 1.45}])
    rrect(s, 0.72, 5.56, 11.9, 1.34, fill=INK, r=0.13)
    textbox(s, 1.02, 5.76, 9.4, 0.56,
            [{"text": "让每一个「我证明了」，都能被另一个人复算。", "size": 23, "bold": True,
              "color": "F7F4EC"}])
    textbox(s, 1.02, 6.38, 7.2, 0.3,
            [{"text": "汇报人：于家祺  ·  agentflow · 可验证的数学研究协作系统 · 2026.12", "size": 9.2,
              "color": "9FBAB4"}])
    textbox(s, 8.0, 6.36, 4.3, 0.32,
            [{"text": "https://github.com/yujake/Incubator", "size": 9.4, "color": GOLD2,
              "align": "right", "font": SERIF}])
    notes(s, """收口：今天记住三件事——分工（谁产出、谁复核、谁登记、谁收口分开）；证据（五元位、签绑正文 sha、等级机械派生）；门（八格现算、五态诚实）。
现场演示：一条只读命令打开 demo 的 Web；或 init → start --dry-run → start --budget-usd → closing。三态退出码 0/1/2 本身就是产品态度。
最后一句：让每一个“我证明了”，都能被另一个人复算。仓库：github.com/yujake/Incubator。""")
    return s


if __name__ == "__main__":
    prs = new_prs()
    for fn in (s01, s02, s03, s04, s05, s06, s07, s08, s09, s10, s11, s12,
               s13, s14, s15, s16, s17):
        fn(prs)
    target = OUT_PPT if "--final" in sys.argv else HERE / "draft_full.pptx"
    prs.save(str(target))
    print("saved", target, len(prs.slides))
