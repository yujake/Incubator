# 验收表 — orientation-7：从继承的在册命题重新成文（四极值）

- 工作区：`D:\Incubator\projects\orientation-7`
- 机器可读版：`out/package/ACCEPTANCE-TARGETS.json`（收工门按它逐行现算；状态不在本文件里，以 `conductor.closing` 读数与 `conductor.acceptance` 为准）
- 本轮范围：从继承的在册 28 条 statements（24 条非概念，grade=pre_theorem，bits.reviewed=true；4 条概念）**重新成文** → claims / MAPPING 按台账现读生成 → 重编 → H 审当前 `main.tex` sha → 收工门 → 交付论文包。**不重新证明、不重跑 E 的实验、不改 statements / verifications / vsigns。**

| 行 | 名称 | 结论 | 读数 |
|---|---|---|---|
| C1 | 论文落一行 documents | 在册 | documents 表 1 行：编号 000000，kind=paper，status 以 H 审当前 sha 后的 accepted 为准 |
| C2 | 正文断言条数（claims） | 在册 | documents 000000 的 claims 覆盖四条核心与支撑命题（含 stmt:000027） |
| C3 | 正文每节有正文 | 在册 | 摘要 / 引言 / 定义 / §3.1–3.5 主定理 / Discussion / 附录 / Ledger identifiers + 四极值汇总表 |
| C4 | 论文对应表 | 在册 | `out/package/MAPPING.json` 由 `doc.write_mapping` 从台账现读生成（reviewed / v_signature 不手填） |
| C5 | H 审校报告落盘 | 在册 | `out/report/000000-review.md`（H 的 review_report 落点） |
| C6 | 现行版本被审校钉住 | 在册 | H 审的是当前 `out/package/main.tex` 的 sha 并 accepted |
| C7 | 在册 reviewed 命题（算或造） | 在册 | 24 条非概念命题 grade=pre_theorem，bits.reviewed=true（本轮不新证） |
| C8 | 在册命题（想） | 在册 | 28 条 statements（24 非概念 + 4 concept） |
| C9 | 未闭环请求（闭） | 在册 | search_requests 队列 0 行；literature.unprocessed = 0 |
| N1 | 立题（继承） | na | 本工作区为干净继承：research_questions 表 0 行，本轮不新立题 |
| N2 | 检索（继承） | na | literature 16 行随工作区继承，search_requests 表 0 行 ⇒ 本轮不做检索 |
| N5 | C 关系分析（继承） | na | analysis_reports 0 行：本轮重新成文，不新做关系分析 |
| N6 | 攻坚推进（继承） | na | attack_plans 2 行：全部证明已在册且 reviewed，本轮不新开攻坚 |

## 四条核心（本工作区 statement 号）

1. **T_强(n)**：3∤n — 字面定义唯一位 n−1（条件 (a) 空真），非空读法 (a′) 下无值、取空值（stmt:000023）；**3|n** — n=3 取空值，n≥6 时 T_强(n)=max{k∈F_n : k<2n/3}，分情形 2n/3−1（n≡0 mod 6）与 2n/3−2（n≡3 mod 6，n≥9）（stmt:000027）。写明：不是 2；候选 max{k∈F_n : k<k_min(n)}（=2）是错的（如 n=6 时 T_强=3）。
2. **K_min^强(n)**：n=3→2；n≡0 mod 6→3；n≡3 mod 6（n≥9）→4；3∤n→空；n=1,2→空（stmt:000012 的 k_min + stmt:000025 的 S(n) 向上闭）。
3. **T_弱(n)**：n≥4 时 t*=max{k∈F_n : k≤n/2}，即 n 偶→n/2，n≡1 mod 4→(n−1)/2，n≡3 mod 4→(n−3)/2；n=3 与 n≤2 取空值（stmt:000024，由 stmt:000016 与 stmt:000017 两半夹出）。
4. **K_min^弱(n)**：n=3→2；偶数 n≥4→3；奇数 n≥5→4；n≤2→空（stmt:000026）。

## 记号与 related work 口径

- 可行度集统一记作 `F_n = {k ∈ Z : 2 ≤ k ≤ n−1, nk even}`；不混用 `K_n` 作可行度集。
- lit 000057 / RT26（Ramsey–Turán 型，不同对象）只作 related work，明确声明不使用、不依赖，不写成己证。
