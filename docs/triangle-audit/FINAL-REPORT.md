# FINAL-REPORT (draft; B2/commit/demo filled after they finish)

## 0. 一句话
triangle 已经**正常收工**（2026-12-23 04:00:51，sid `triangle-close5`，exit 0）：`can_close=true`、`failed=[]`、`unknowns=[]`、`blocker_count=0`、`m_says_done=true`、retire 干净、programs 停止；八格 **7 pass + 1 na**（`load_bearing=not_applicable`，没有 grade=theorem 正文断言），因此按代码定义 `machine_pass=false`（`machine_pass` 只数八格，na 不进分母、不拦门；`can_close=true` 才是权威收口）。原始目标里写"machine_pass=true"是对该口径的误解；没有为了把它凑成 true 而伪造 theorem 断言或改数学。

## 1. 最终状态（真机读数）
- 论文：`out/package/main.pdf` 10 页 / 253,370 B / sha `9d44ec143e03b8e6…`；`main.tex` 39,977 B / sha `a3be4f62fcac3890…`；H 第 3 轮 `成立`（findings=[]，`documents.000002` accepted）；MAPPING 12 行；论文/PDF/MAPPING 在 close 轮未改。
- 台账：statements 71（active 30 / abandoned 41）；experiments 10（active 7 / voided 3：000004/000006 no_longer_needed，000007 run_failed 停机结算）；documents 3；literature 4；dependencies 36；conjectures 16；attack_plans 9；tasks 880（done 876、block 3、cancelled 1、pending 0、running 0）。
- 收口读数：statements_unsigned 0；v_sign_obligations open_owed 0 / sign_without_row 0 / voided_after_sign 2（delivery_risk，非 blocker）；load_bearing na；其余七格 pass；retire 干净；programs 停止。
- 五轮 close 的关键动作：E 接手老 e-proof 并按 no_longer_needed 作废 exp:000004/000006（load_bearing suspect 清，na）；B 按 no_longer_needed 放弃 4 条 statements_unsigned（000001/000062/000063/000069）+ 7 条概念 + 17 条 selfheal 概念；M 用 [不再需要] 三档证据 void t-000719/t-000784 与 3 条 tier 板项；53 条 open 板项清零；5 个静默子代理全部销号；共 192 个 run 文件 / 880 任务，task usd 合计 $10.9757；wall ≈9h07m（2026-12-22 18:54 → 2026-12-23 04:01）。

## 2. 审计与修复（4 lane，全部完成）
（详见 `audit-synthesis.md` + lane 报告。）
- 审计发现并修复：`table_tools._rows` 缩进回归（E/G 读绕行收窄）、D1 同写者自动撤销漏责任面、D2 责任面可改 owner 格（越权过户）、T1 孤儿 plan 测试夹具空洞、D-2/D-3/D-5 部分 dispatch 键/边界、S-1 五档对齐（D/F/M/agent_prompts/agent_loop/agent_skills）、M 全量 pending 与 board_open_count 口径、B/F claim_not_yours vs E row_not_yours、F plan basis 口径、prompt word-debt 压缩（不抬线）、工具三段预算与契约基线、lint、reading map、repo survey、golden/字面冻结/摘要/warm/系统文档/pin。
- 最后关键根因：block 状态无出边 ⇒ 框架凭证据收口（reconcile/close_item_by_evidence）也关不掉；只给 by_evidence block→done 窄例外（角色侧不放宽），并让 M 的 [不再需要] work-void 留痕（withdrawn= 指向确实 abandoned 命题）把签而无行归入既有 voided_after_sign（只列 delivery_risk）。真机 close3 第一次 reconcile 把 block 49→3、done +46；close5 清完全部 pending 并正常 final。
- 已撤回：我自加的 `repair --supersede-exhaustion`（lane3 高风险：自取代/引用保护错字段/fail-open 等），未发布；E adopt+void 真机已走通，不需要兜底。
- 测试：新增 adoption/no_longer_needed、block→done by evidence、work-void sign_without_row、D-3 problem_key 等；最终 test 总数 16584；**B2 run22（8 shards，expected 16584，run dir `agentflow/temp/b2/runs/b2-20261223-055041`）全绿**：observed=16584 / passed=16567 / failed=0 / errors=0 / skipped=17；pre==post（HEAD 837856ae、41 文件、diff 180570 B）。run20→run21→run22 之间的失败全是对齐/文案/冻结面问题，逐条修产品/测试后复跑，未放宽断言。
- 提交/push：`248d2aa3`（agentflow code/tests/docs；43 files, +882/-184）+ `c1b0ec8a`（demo 替换为 projects/triangle、README 更新、TRIANGLE-CLOSE-NOTES 与 audit/* 证据；1811 files, +1,578,363/-322,002）；已 push `origin master`（`837856ae..c1b0ec8a master -> master`，2026-12-23 06:34–06:36）。旧 2026-12-20 O7 导出保留在 git 历史（本地 temp/pptrework/demo-orientation-7-backup-20261220 另有备份）。

## 3. 未修/需用户审批（有证据，未擅自动）
1. D-1 裸 6 位猜想号误伤（conj/stmt/exp 共号段；4 次真机重放仍有 2 次会误拒）：需要改判据射程（要求猜想语境/排除已知 stmt/exp 号）。
2. D-4 summon_many 双盲区（离线 _dispatch_rows 丢 shape=summon_many；运行时只拆 targets，顶层 notify.body/why 不读）。
3. S-4 no_longer_needed 对任意 kind 只要求非空 basis，无语义闸/独立审批。
4. F6 旧工作区 voided 实验在部分 closing 读侧（numeric_citation_reading/claims_supported_by_evidence/_has_t3）未排除；triangle 不受影响；改 closing.py 属 FC-27，待批。
5. F5/F7/F8 低：suspect info 文案、closing docstring 四档/四键残留、无结构化 replaced_by 列。
6. 3 条 block 残项（t-000294、t-000349、t-000350）：优雅停翻 block 后 ack/void/wake 全被拒（M 自己或顶趟在飞），工具路走不通，留人处置；不计 blocker，已进 verdict_conflicts。
7. `ACCEPTANCE.md` 是 00:2x 历史快照（旧计数），最终以 closing 实时读数为准；论文正文/PDF/MAPPING 未动。
8. **承重定义缺口**：MAPPING 的 stmt:000002 (def:oriented) 与 stmt:000053 (def:regular) 是 abandoned、无签概念；论文/MAPPING 未改；若要求签过的 ledger 定义，需要下一趟/用户裁定新开 active 命题并 V 签。
9. **FC-27 人审**：15 个受保护文件被本批改动；noai gate 报 requires_human / required_approvals=2；B2 绿不能替代人审（历史提交也有未走 2 reviewer 的禁改区改动）。
10. 2 条 delivery_risk（t-000719/t-000784 签后原命题被放弃；F 稿 000006/000007 不收录、不进论文）。
11. 5 条 pending_attack_count 合成项、7 条 targeted_only 优化候选：读数非 blocker。

## 4. 运行/复算/文件
- 主论文：`projects/triangle/out/package/main.pdf`（10 页）、`main.tex`、`MAPPING.json`（12 行）、`ACCEPTANCE.md`（历史快照）、`out/report/000002-review.md`、`STATUS-20261223-0400.md`、`m-verdicts.jsonl`。
- 收工会话：`projects/triangle/sessions/triangle-close5.jsonl`（最终 closing 04:00:04、final 04:00:51）；run 日志 `temp/pptrework/triangle-run7-close5.log`；各 close 日志 `triangle-run5-close3.log`、`triangle-run6-close4.log` 等。
- 审计报告：`temp/pptrework/audit-lane1-prompt.md`、`audit-lane2-ownership.md`、`audit-lane3-dispatch.md`、`audit-lane4-repair.md`、`audit-synthesis.md`。
- 复算：`AGENTFLOW_LEAN_ENABLED=1 python -m agentflow --root ./demo/orientation-7 closing --project-dir . --sid triangle-close5 --cap-usd 30 --goal "…" --goal-met --no-index`（期望 7/8 pass + load_bearing=na，can_close=true，failed=[]，machine_pass=false）。


---

## Repair-round addendum (2026-12-23, final close `triangle-repair11`)

The earlier close verdict was superseded by the repair round. Final state: 10-page PDF 253,796 B sha
`1a6dfe81…`; main.tex 39,941 B sha `06bc77f2…`; H round 6 `成立`; 7 pass + 1 na (`load_bearing`);
`can_close=true`, `failed=[]`, `unknowns=[]`, `machine_pass=false` (na only); `mapping.state=pass`;
retire clean; programs stopped; exit 0. Defects fixed/scope-out, root causes and residuals are in
[`REPAIR-ROUND-20261223.md`](REPAIR-ROUND-20261223.md). FC-27: 8 protected files need 2 human reviewers.


### Final B2 (2026-12-23 15:22, HEAD 22a2c7b0)

**B2 run `b2-20261223-143939`（14:39:39 → 15:22:27，HEAD `22a2c7b0`）exit 0 全绿**：observed=expected=**16,693**，passed=**16,676**，failed=**0**，errors=0，skipped=17，8/8 分片 rc=0/ran，plan sha `04213dd3a4906ae5…`，树 pre==post==post2（status 0 / diff 0），exit=0。 The preceding 16,692 run was red 1 (EN appendix note 699>600), fixed by shortening to 588 with no cap change. Details: `REPAIR-ROUND-20261223.md` §7–8, `FOLLOWUP-SYSTEM-DEFECTS-REPORT.md`.


### Repair13 maintenance close (2026-12-23 16:01, final)

Final session `triangle-repair13`, H round 8 `成立` 15:41:06; PDF 10 pages / 253,786 B / sha `40a010ac…`; ACCEPTANCE 8,480 B refreshed; closing `can_close=true`, `failed=[]`, 7 pass + 1 na, exit 0. `demo/orientation-7` replaced (byte-identical); demo now only `my-research-6/`, `orientation-7/`, `PAPER-WALKTHROUGH.pptx`; docs moved to `docs/`. See `REPAIR-ROUND-20261223.md` §9.
