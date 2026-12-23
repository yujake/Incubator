# Triangle 真机根因修复与收尾报告（2026-12-23，最终版）

## Update — final state after user-reported follow-up defects (2026-12-23 13:35)

This report was first written for the 11:33 close (`triangle-repair11`). Two further user-reported
**system defects** were then fixed and the real machine was repaired in session **`triangle-repair12`**
(13:23:34 → 13:35:02, exit 0), which supersedes the readings in §0 and §2:

- **Concept/definition `File` in the paper appendix**: previously blank (`\texttt{}` for all 7 defs). Now
  definition rows get the stating tex file (`main.tex`) from `mapping_cells`/`write_mapping`, the appendix
  falls back to `main.tex` for legacy blanks; all 7 defs now `file=main.tex`; appendix note updated.
- **Reader-Lean-mode md drift**: `MAPPING.json` records `lean_enabled`; `mapping_reading`/`sync_markdown`
  use the recorded mode; legacy payloads accept either placeholder rendering. Verified `mapping_reading`
  pass under both Lean ON and OFF; hand-edit still trips `md_drifted`.

Final authoritative state (session `triangle-repair12`, H round 7 `成立` at 13:30:13, `documents.000002`
accepted, reviewed sha `06bc77f2…`):
- `main.tex` 39,941 B sha `06bc77f2…` (unchanged); `main.pdf` **10 pages / 254,085 B / sha `69b566be…`**;
  COMPILE-RECEIPT pages=10, pdf_bytes=254085, tex_sha256=06bc77f2…, pdf_sha256=69b566be…; ACCEPTANCE 7,333 B.
- MAPPING 12 rows, 7 definition rows `file=main.tex`, `lean_enabled: true`, MAPPING.md 7856 B, appendix 5783 B.
- closing `can_close=true`, `failed=[]`, `unknowns=[]`, 7 pass + 1 na (`load_bearing`), `machine_pass=false`
  (na only), mapping pass, H obligations pass, v-sign gate pass, delivery_risk ok, retire clean, programs
  stopped, exit 0; tasks 1222 (1220 done / 2 cancelled); statements 74 (34 active / 40 abandoned).
- tests: +4 regression tests → **16,692 collected**; new full B2 result appended below after the run.
- the earlier `triangle-repair11` close, PDF 253,796 B and H round 6 remain as history in `sessions/`/`out/`.



> 交付态：`projects/triangle` = `demo/orientation-7`；HEAD `5f20d118`（origin/master 同步）；工作树干净。
> 最终收工会话：`triangle-repair11`（11:28:27 → 11:33:52，exit 0）。前序 `triangle-close5` 与 `triangle-repair1..10` 全部留档。

## 0. 最终结论（先看读数）

- **`conductor.closing(goal_met=True)` 于 11:32:22 给出 `can_close=true`**：`failed=[]`、`unknowns=[]`、`blocker_count=0`、`m_says_done=true`、`retire` 干净、`programs` 已停、exit 0。
- 八格：**7 pass + 1 na**（`load_bearing=na`）。因此 **`machine_pass=false`**（`na` 不是 pass；`overrode` 已逐格点名）；这不等于门红，权威结论是 `can_close=true, failed=[]`。
- 论文：`main.tex` 39,941 B sha `06bc77f2cb1afb895168c63d2487341f0079572760b52a1cf0babe2a2817439e`；`main.pdf` 10 页 253,796 B sha `1a6dfe81c2b6526133ce09eb94d607340d3d5a85cb70706a38f0ae43bac3732f`；`COMPILE-RECEIPT.json` tex/pdf/pages/bytes 与盘上逐字一致；`ACCEPTANCE.md` 已刷新到本回执。
- H：**第 6 轮 `成立`**（11:12:25，对当前 `06bc77f2…`）；`documents.000002` = accepted / `review_verdict=成立` / `reviewed_paper_sha256=06bc77f2…`；7 条 findings 全 fixed、0 open（含 000004/000005/000006）。
- 台账：statements **74**（active 34 / abandoned 40）· experiments 11（active 8 / voided 3）· conjectures 17 · attack_plans 16 · dependencies 44 · documents 3（2 draft + 1 accepted）· literature 4 · review_findings 7/7 fixed · tasks 1213（done 1211 / cancelled 2）· usage_ledger 5570 行。MAPPING 12 行，`path_order` 12，行序与 `path_order` 同按 C 报告 `analysis_reports` 000009 正文序。
- **B2 全量**：**B2 run `b2-20261223-122514`（12:25:14 → 13:07:17）exit 0 全绿**：observed=expected=16688，passed=16671，failed=0，errors=0，skipped=17（项目策略跳过），8/8 分片 rc=0/ran，plan sha `198c41a519f851bc…`，树 pre==post==post2，HEAD `5f20d1183a43…`。
- **FC-27**：`scripts/noai_gate.py --git` 报 `requires_human`：**8 个受保护文件**（`agent_loop.py`、`closing.py`、`conductor.py`、`secretary_statement_meta.py`、`specs/b.py`、`specs/b_sign_policy.py`、`specs/m.py`、`tools/verify_tools.py`；auth-audit / eval-criteria / prover-bridge），**需 2 名 reviewer**；B2 绿不替代人审。

## 1. 三条已认定真缺陷：根因 → 修法 → 真机验证

### ① MAPPING 承重定义指向 abandoned 000002/000053
- 根因：`definitioncoverage` 不检查「被 mapped 的定义行是否已 abandoned / 是否有独立来源」；放弃写口也不阻止放弃正被 mapped 的定义。
- 代码：`definitioncoverage.py`（`statement_mapping_references` / `abandon_reference_guard` + `ledger=` 入参）、`papermapping.py`（4 类 definition kind 进问题面、`mapping_reading` 重跑 coverage）、`agent_h/mapping_judge.py`（4 别名）、`statementabandon.py` / `secretary_statement_meta.py` 接挡板；新增 `tests/test_definition_provenance_gate.py`（13）。
- 真机：新建 V 签且 reviewed 的 active concepts **`stmt:000071`（oriented graph）**、**`stmt:000072`（regular graph）**；MAPPING 两行改指它们；旧 000002/000053 保持 abandoned（不重开）。新定理 **`stmt:000073`**（n≤10 连通无桥正则图三角定向，exp:000009 成立，reviewed）；`c000007 = 000073`。
- 终态：definition_coverage blocking=false、`abandoned_mapped=[]`、`blocked_referenced=[]`、order/env_basis/two_pointer 全清。

### ② block 残项 t-000294 / t-000349 / t-000350
- 根因：`handoff_gap` 把「部分源实验 void」当整条 moot；`settle_handoff` 未把全 void 义务收成 expired；`block→done` 仅允许极窄路径，ack 类 block 无出路。
- 代码：`obligations.handoff_gap` 三态 `source_voided`（只有所有源都 void 才 moot）；`settle_handoff` 全 void→expired；`conductor._set_item` 允许 `block→done` 仅 `by_evidence` 或 ack 项 `close="acked"`；新增/更新 handoff、block ack 等测试。
- 真机：`t-000294` 用 `conductor.ack(item_ids=["t-000294"], close="completed")` 按证据收口；`t-000349`/`t-000350` 收掉；终局 `retire` 干净、board 非终态 0（仅收尾后再 ack 的 t-001213 自身通知，已 ack，不改 closing 结论）。

### ③ 签后放弃 delivery_risk（F 000006/000007 vs stmt 000001；b-register t-000719/t-000784）
- 根因：pending 签不能覆盖后续登记；放弃可能丢掉已签证明；同正文登记槽识别有缺口。
- 代码：`vsigns.pending_sign_covers` / `registered_proof_slot_of_body`；`secretary_evidence` pending 覆盖门；`register_statement` 按号合并 reviewed 表并绑定 pending claim（canonical rewrite/history 时跳过，保反真空）；`statementabandon` signed-proof 挡板（no_longer_needed 不得丢已签证明）；`obligations.registration_gap` 同正文回落（放在两个正确分支并带路径守卫）。新增 `test_pending_sign_and_same_body_registration.py`、`test_no_longer_needed_cannot_drop_a_signed_proof.py` 等。
- 真机：`stmt:000001` 以理由重开 **active**；`F000006` 的 pending 签收进 000001（`pending_claim.bound=true`）；`F000006`/`F000007` 不再算 voided-after-sign；`t-000719`/`t-000784` settled；终局 `v_sign_obligations` gate pass（open_owed=0, sign_without_row=0, voided_after_sign=0）；`delivery_risk` state=ok/complete=true/named=[]。
- 同时：旧定义覆盖连锁导致 000064–68 的证明引用指向旧定义；新 F 稿（`F000009/14/13/12/16`）成为 canonical（`proof_no=1`，top `proof_text` 干净），MAPPING 五证明行重写并重编；详见 §2。

## 2. 论文 / H / MAPPING 的最终修订
- H 第 5 轮记录 000004（proof 首句过程元话语）、000005（def:sct 首句未定义术语/记号 + 未用 `\Kcyc`/`\Nbd`/`openproblem`）、000006（ACCEPTANCE pdf_bytes 旧值）。
- G 修订 `main.tex`：删两句 first-stated-here；def:sct 首句改「A directed 3-cycle is a directed cycle on three vertices (the strongly connected tournament on three vertices).」；删未用宏；在 prop:WT / lem:density 补两处自然 `\ref`（def:triangle / def:regular），清 `mapping_env_basis_missing` 而不恢复过程元话语；重编 → 10 页 / 253,796 B / sha `06bc77f2…`；ACCEPTANCE 刷新到 receipt。H 复核 000004/5/6 全 fixed（round 5），round 6（11:12:25）`成立`；`review_document` 把 documents.000002 的 verdict 与 reviewed sha 落到当前值。
- MAPPING：C 报告 000009 正文序 = `[000071,000003,000005,000022,000047,000049,000072,000064,000065,000066,000067,000068]`；rows 与 `path_order` 都按此序；defs 71/72；五证明行 proof_no=1 + 新 F evidence path；`MAPPING.json`/`MAPPING.md`/`mapping-appendix.tex` 同步；`mapping_reading`（Lean ON）= pass/problems=[]。
- **Lean-on 口径（重要）**：`MAPPING.md` 必须在 `AGENTFLOW_LEAN_ENABLED=1` 下生成（7863 B）；Lean-off 读侧列不同，会报 `md_drifted`。收工与 H 全程 Lean-on；README 的 re-derive 命令已注明。这是本轮最后的 blocker 根因，不是放宽判据。

## 3. 用户新裁定缺陷（D-1/D-4/S-4/F5/F7/F8；F6 按「旧工作区不必理会」跳过）
- **D-1/D-4**（`def-dispatch-d1d4`）：删 `BARE_ID_RE`，裸 6 位号须带猜想语境（conj:/猜想/conjecture N、conj_id= 等）；`_dispatch_rows` 识别 `shape=summon_many` 并按 target 拆行；`agent_loop._dispatch_policy_reading` 统一走 `_dispatch_rows`；4 条真机误拒重放 4/4 不再拒；新增 38 测试 + 夹具 `d_dispatch_real_rejections.json`。
- **S-4**（`def-s4-semantic`）：新 `abandonnecessity.py`（141 行，已登记）；命题类 `no_longer_needed` 必须过独立必要性判定 `Secretary.judge_abandon_necessity`（复用既有 seam.ask_json，三态 fail-closed；replacement 必须 active 非自身）；新拒码 `abandon_necessity_not_judged` / `_not_genuine` / `_replacement_invalid`；concept/definition 保留低风险出口；两写口同闸；新增 22 测试；顺带修复先前 lane 留下的 dict 合并与 `root` 未定义 bug。
- **F5/F7/F8**（`def-f5-f7-f8`）：`closing.py` self-signed retired 文案中性真实、五档注释一致；`agent_e/void_experiment.py` 新增 `evidence_supersession`（replaced_by_experiment_id/at/by/reason_code/why），`verify.list_experiments` 返回替换链；+8 测试。
- **F6**：核实仅旧工作区（sylow-3 / lp-ball）有旧引用，triangle 0 引用、retired/stale、无 signed_by；按用户「缺陷只发生在旧工作区则不必理会」**跳过并披露**，未伪装修复。
- 提示词：p409 → **p410**（S-4 教法：B/M/D/F 手册 + specs/b.py、specs/m.py；M 手册压缩守字数）；重算 digests/golden/F 字面/ROLE-GUIDE/warm/pins/facts；新模块入 `_AGENTFLOW_TOP_LEVEL_MODULES`、cleanup registry、READING-MAP；`abandonnecessity.py` R009 清零。

## 4. 测试 / 构建验证
- collect：**16,688**（30 deselected；原 16,620，+68 = D 38 + S-4 22 + F 8；提交文案里的「+74」是笔误，以 16,688 读数为准）。
- 定向集成批（所有 root-fix lane + 新缺陷 + prompt/golden/registry/READING-MAP/cleanup/release/survey）：**629 passed, 0 failed**；`test_settings` + `test_f` 的 demo 残渣/旧字面：**43 passed**（commit 后 B2 抓到 26 条新 tracked 残渣 → 已补登记并复跑 43 passed）。
- lint：0 error；reading map/cleanup/release/survey 更新后过；prompt 缓存 warm（Lean off + on）过。
- **B2 细节**：第一次 run `b2-20261223-114028`（HEAD 680208cf）16688 条 1 failed（见上）；修复并 commit `5f20d118` 后，run `b2-20261223-122514`（HEAD 5f20d118）**exit 0 全绿**：observed=expected=16688、passed 16671、failed 0、errors 0、skipped 17、8 分片全部 rc=0/ran、tree pre==post==post2、plan sha 198c41a519f851bc…、verdict.json exit=0。
- 第一次 B2（run `b2-20261223-114028`，HEAD 680208cf）**red 1**：`test_settings.py::test_the_remaining_occurrences_are_registered_and_cannot_grow` —— 原因：demo commit 后新 sessions/runs/STATUS 变成 tracked，残渣扫描多 26 条；修：在 `_RESIDUE_REGISTER` 如实登记 26 条历史 settings 路径（未改任何判据），commit `5f20d118`；第二次 B2（run `b2-20261223-122514`，HEAD 5f20d118）见上。

## 5. 残余与必须如实披露
- `machine_pass=false`：仅因 `load_bearing=na`（主结论是 pre_theorem/V 签文本证明，不是 grade=theorem）；八格 7 pass + 1 na；`can_close=true, failed=[]` 是权威结论。
- `statements_unsigned=2`（`unreadable` 类；非 blocker）+ 4 份有稿无签草稿；`statements_abandoned=40`（32 no_longer_needed、1 math_error、其余类别）。
- acceptance 表 4 处数字与台账不符（open_findings/review_rounds 等，非门）；4 条 synthetic pending_attack（conjectures 000010/000013/000014/000015 未立项）；`t-001213` 为收尾后 M 自身通知，已 ack，不影响 11:32:22 的 closing 结论。
- F6 仅旧工作区未修；三份 `#3` B 优化副本（B/b-proof-000097..101）是旧 selfheal B 任务留下的额外路径，未进 MAPPING（canonical 用新 F 稿），相关陈旧 b-optimize-resume 义务已 `[不再需要]` void；不冒充已清理。
- **FC-27 人审未走**：8 个受保护文件需要 2 名 reviewer 逐行审；本报告不声称已人审。另有若干新 helper/tests 不在受保护清单，但受保护文件改动已如实列出。
- 本轮没有改任何 gate 判据、没有改测试断言放宽、没有手改 MAPPING.json/MAPPING.md/main.tex/回执（全部走产品写口：B `ingest_manuscript(path_group=1)` / G `write_mapping` + `sync_markdown` Lean-on / `doc.paper_compile` / H `review_document` / M `conductor.closing`）。操作者对 canonical 的 5 条重规范均用 B 自己的写口，不是手改 JSON。

## 6. 交付物 / 复算入口
- 真机工作区：`projects/triangle`（= `demo/orientation-7`，文件逐字节复制，含全部 sessions/runs/out/TASK-REPAIR*）。
- 报告：`docs/DEMO.md`（最终读数 + Lean-on + re-derive）、`docs/triangle-audit/REPAIR-ROUND-20261223.md`（逐缺陷证据）、`docs/TRIANGLE-CLOSE-NOTES.md`、`docs/triangle-audit/FINAL-REPORT.md`、`temp/pptrework/FINAL-REPORT.md`、`temp/pptrework/b2_run24_final.log` / `b2_run25_final2.log`、`temp/pptrework/REPAIR-ROUND-20261223.md`。
- 复算：
  `AGENTFLOW_LEAN_ENABLED=1 python -m agentflow --root ./demo/orientation-7 closing --project-dir . --sid triangle-repair11 --cap-usd 35 --goal "triangle 最终收工：八格全过、can_close=true" --goal-met --no-index`
  期望 `pass (exit 0)`、7 pass + 1 na、`failed=[]`、`can_close=true`、`machine_pass=false`、mapping pass、retire clean、programs stopped。
- commits：`2d116852`（agentflow 根因+新缺陷修复，51 files）→ `680208cf`（demo 最终导出 + README/audit，547 files）→ `5f20d118`（B2 后补 demo 残渣登记）；`origin/master` 已同步到 `5f20d118`（B2 通过后如再改文档将追加一笔 docs-only commit 并 push）。


## Follow-up 2 — M prompt p411 (anti-reckless-abandonment; user concern, 2026-12-23 afternoon)

User: worried M might recklessly abandon tasks to reduce pending; prompt must say: 不可轻举妄动；不得终止真研究；
不得认为 pending 数量多就是坏的；能放弃的只有重复劳动；算力充足，不要害怕多开子智能体。

M skill “交差之前：全量看 pending” rewritten (agent_skills.py): pending 多不是坏读数 (work in flight,
not debt/KPI; triage only prioritises); 不可轻举妄动；不得终止真研究 (open propositions/directions/unfinished
proofs/exploratory plans kept and advanced or honestly handed over; no abandonment/void/stop to kill them);
能放弃/撤销的只有重复劳动 (duplicate derivations/manuscripts covered by a signed proof or equivalent route,
duplicate registrations/experiments, stale copies, safely mergeable duplicate board items — with honest
basis; never disguise math error/difficulty as no_longer_needed); 算力充足，不要害怕多开子智能体 (split by
write-set, summon_many multi-instance; don't serialise/under-dispatch to save budget or avoid pending
growth). Old “边角概念、旧证据、论文未引用的旧稿、凑数项 ⇒ 优先放弃” removed; adopt_claim / necessity
judgement / can_close/machine_pass discipline kept. Prompt p410 → **p411**; digests/goldens/HISTORY/
ROLE-GUIDE/F literals/warm/pins/facts re-frozen; M_policy untouched; M_prompt caps pass; keyset 15.
New test `test_m_prompt_protects_real_research.py` guards rendered M prompt (1 test). Teaching-only; all
real-machine runs above executed on p410.

B2 follow-up: run `b2-20261223-134626` (HEAD fa76c85d, 16,692) was red 1 — English appendix note length
699 > 600 after File clarification; EN note shortened to 588 (ZH 288 unchanged); final full B2 at 16,693: **exit 0 全绿** — **B2 run `b2-20261223-143939`（14:39:39 → 15:22:27，HEAD `22a2c7b0`）exit 0 全绿**：observed=expected=**16,693**，passed=**16,676**，failed=**0**，errors=0，skipped=17，8/8 分片 rc=0/ran，plan sha `04213dd3a4906ae5…`，树 pre==post==post2（status 0 / diff 0），exit=0。



## FINAL UPDATE — repair13 maintenance close (2026-12-23 16:01, supersedes earlier readings)

Final session **`triangle-repair13`** (15:26:33 → 16:01:41, exit 0), H **round 8 `成立`** 15:41:06; final PDF
**10 pages / 253,786 B / sha `40a010ac47c5abe9da9900dca33069976936445bee515955b1303937f8ae288f`**; receipt
tex_sha256=06bc77f2…, pdf_sha256=40a010ac…, pages=10, pdf_bytes=253786; main.tex unchanged 39,941 B /
06bc77f2…; MAPPING 12 rows, 7 defs File=main.tex, lean_enabled true, MAPPING.md 7856 B, appendix 5,672 B
(short EN note 588 chars); ACCEPTANCE 8,480 B refreshed at 15:59:29 (P3/P4/P6/P9/P11/欠账 from live
ledger); closing `can_close=true`, `failed=[]`, `unknowns=[]`, 7 pass + 1 na, `machine_pass=false` (na
only), exit 0; tasks 1235 (1233 done / 2 cancelled); spend $17.90; `mapping_reading` pass under Lean ON
and OFF. `demo/orientation-7` is the byte-identical final export; demo now holds only `my-research-6/`,
`orientation-7/`, `PAPER-WALKTHROUGH.pptx`; docs moved to `docs/`. Full B2 16,693 green ran at HEAD
22a2c7b0 before these docs/demo-only changes; after the relocation the repo-scan tests were rerun.
