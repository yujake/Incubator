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
