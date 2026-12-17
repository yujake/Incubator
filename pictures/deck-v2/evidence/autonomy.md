# 特点四取证：全流程自动 / 只需研究方向 / 持续数小时至收官或预算耗尽

> 只读调查。核心对象：`NEW = D:\Incubator\projects\my-research-7`（2026-12-17 真机；15:50 后冻结为 `demo/my-research-6`）。  
> 旧流程对照：`OLD1 = C:\Users\ysc20\Desktop\投影度量论`；`OLD2 = C:\Users\ysc20\Desktop\图论论文及相关文件\一些可能有用的文件`。  
> 复算脚本（只读）：`D:\Incubator\temp\pptrework\evidence\probes\autonomy_repro.py`、`autonomy_oldstats.py`。  
> 调查时点：2026-12-17 16:00–16:20，所有数字取自盘上台账，未运行任何模型。

## 0. 先说结论（给写 PPT 的边界）

1. **能说"数小时自主循环"**：raw M 趟 `00:01:35→08:58:15`，墙钟 **8h56m40s**、159 步、1,810 次模型调用、**$5.554081**；期间 H 自动审到第 **26 轮**、新增 V 签 **2** 份、有 90 条 clock 触发任务和 52 条 tier 义务任务。
2. **不能把 raw 这一趟说成"无人值守"**：业主在 05:47:13、05:52:12、06:21:43 **三次插话**，直接指定修复方案、要求"只留一个写者"、要求把主定理降级收口。最长的无用户输入区间是 **5h45m**，最后一次插话后仍自主跑了 **2h36m**。
3. **不能把本次说成"全自动收官"**：raw M 以 `final_refused` 结束，`final` 为空，M 六趟没有一趟以 `final` 收官；raw 结束后又有 **3 趟 B 重试 + 5 趟 operator 收口/完美化会话（fix、fix2、perfect、perfect2、perfect3）**，并穿插 operator 改产品代码。最终是 operator 的 `stop_file` 冻结，不是系统自主 final。
4. **本次并未"预算耗尽"或"到点停"**：全天 $7.6156 / $20（38.08%），raw 墙钟明确不限；唯一 `预算耗尽` 停止发生在 09:03:33，是 operator 把预算误设成 $1 造成的（5.554081 > 1.0），09:04:17 已恢复 $20。**真正的预算耗尽例子在旧会话 `lp-ball-5`/`lp-ball-7`**（72 字研究方向、约 1.5h、$5 花光、自动 `budget` 停）。
5. **"完美收口"有口径冲突**：`documents` 行是 `accepted / round 28 / 成立`（15:32:40），但 15:39:01 落盘的最终 `out/report/000000-review.md` 是 **round 29 `rejected`（G10：8 条历史 finding 的 line=null）**；`review_findings` 的 open 为 0，但审校格式门没有全绿。不要写"所有门全绿"。
6. **数字要分层**：V 签 55 个文件 = **52 份继承 + 3 份 2026-12-17 新签**（其中 1 份旧签已 `withdrawn`，未撤回 54 份）；H 28 轮 = **raw 1–26 + operator 27–28**；E 角色本次 **0 次**运行；任务 339 行里只有 63 行是真派活。

## 1. 本次真机时间线

基准：`runs/agent-M-2026-12-17*.json:6-7,29-30`、`runs/stop-closed.jsonl:1-3`、`data/usage_ledger.json`（按调用时间切窗）。

| 阶段 | 起–止（2026-12-17, +08） | 墙钟 | M 趟 | 结束方式 | 花费 | 关键事实 |
|---|---|---:|---|---|---:|---|
| raw 自主循环 | 00:01:35–08:58:15 | 8:56:40 | step 159 | `final_refused` | $5.554081 / 1,810 calls | H 1–26 轮；新 V 签 2 份；3 次业主插话 |
| raw 退出后的 B 重试 | 09:03:20–09:14:20 | 11:00 | B×3 | 2 次 `final_refused`；1 次 `budget` | $0.191248 / 32 calls | 09:03:19 预算误设 $1 → 09:03:33 自动停 |
| operator `fix` | 09:14:35–09:25:14 | 10:39 | step 21 | `final_refused`（M） | $0.217739 / 44 calls | 只派一个 B 去登记改述稿；B 仍被拒 |
| operator `fix2` | 10:15:18–10:32:52 | 17:34 | step 6 | `stop_file`（业主 10:31:59） | $0.355048 / 56 calls | 10:16:36 新 statements.000402；10:23:58 第 3 份新 V 签 |
| operator `perfect` | 13:22:45–14:40:42 | 1:17:57 | step 36 | `final_refused`（墙钟 1200s） | $0.354456 / 83 calls | 按 000402 把主定理写回论文；G 在 55 步被 deadline 取消 |
| operator `perfect2` | 14:41:11–15:24:36 | 0:43:25 | step 37 | `final_refused`（墙钟 1800s） | $0.551700 / 148 calls | H 第 27 轮；H 第 28 轮 summon 被 `deadline_exceeded` 拒 |
| operator `perfect3` | 15:24:57–15:40:15 | 0:15:18 | step 11 | `stop_file`（业主 15:38:00；15:40:55 消费） | $0.391338 / 102 calls | H 第 28 轮 `成立` 15:32:41；随后 review.report 仍 rejected |
| 冻结/收尾 | …–15:44:44 | — | — | — | — | 台账末事件 15:40:55；tasks.json mtime 15:44:44；demo 冻结约 15:50 |

**全天：00:01:35–15:44:44 = 15h43m09s；2,275 calls / $7.61561；预算 $20；2,275 = 1,810(raw) + 32(B 重试) + 433(五趟 operator 会话)。** 五趟 operator M 会话合计 2h44m53s，B 重试 11m00s；其余时间是会话外的读盘、改代码、等待与空档（09:25–10:15、10:33–13:22 等）。

### 1.1 raw 趟关键节点（01:35–08:58）

- 00:01:04 `data/events.jsonl:2018` `inherit_baseline`，`source=my-research-6`；继承 **402 statements、21 literature、378 relations、120 experiments、87 dependencies**（5 表 1,008 个对象；该 inherit 批 `rows=2,018`）。00:01:32 `.agentflow-workspace` 建工作区；00:01:35 M 起；00:01:52 首条 session 事件（`sessions/2026-12-17.jsonl:1`）；00:02:00 首次 `llm_call`。
- 00:05:08 G（t-000054）与 C（t-000055）已开跑；M 的 targets 步记录在 00:08:08（第一条 `agent_clock` 也在 00:08:08，等了 393.4 秒）。00:38:35 G 派 H；00:46:21 H 第 1 轮判"有毛病"。
- 01:46:56 新 V 签 #1（`manuscripts/B/b-proof-000055.md`）；01:51:09 V `v-000011` 发现定义缺口：**(ii) 前提 `2≤k≤n−1` 不保证 𝒢(n,k)≠∅，而 f 只在非空时定义**（`NEW/verifications/000368.jsonl:11`，error、defect_scope=statement）；02:34:42 改述稿 `manuscripts/F/f-proof-000018.md` 拿到 3/3 `成立` 签（`out/vsigns/da9f…json:5,52`）。
- 02:13:32 M→D（t-000124）；02:19:48 D→F（t-000125）；02:22–02:34 V 审 F 的改述证明（t-000126/132）。之后 F、D、B、G、H 循环；B 多轮上报卡点（02:49、02:56、03:12、03:23，含 000368 命题层缺陷、登记被拒等）。
- **05:47:13 / 05:52:12 / 06:21:43 业主插话**（`sessions/2026-12-17.jsonl:3880,3980,4442`）；M 在 05:47:38、05:52:38、06:22:19 才读到（`agent_interjection_seen` step=131/133/143）。05:47 之前 M 已走 108 个 `agent_step`。
- 08:49:43 H 第 25 轮 `成立`、08:50:45 第 26 轮 `成立`（`out/report/h-review-ledger.jsonl:38-39`）；此时 `documents` 是"保守降级版"（主定理仍为 conjecture）。
- 08:52:25、08:53:31 两次 `conductor.closing` 都返回 `can_close=false`（`sessions/2026-12-17.jsonl:5717,5723`）：`acceptance: blocked_pending_fix`（待修 t-000106、t-000156）＋ `v_sign_obligations: 1 条签而无行`（t-000133→000018）。08:54:03 `final_refused`；08:58:15 M 退出；`agent_run_end`（`:5785`）final 为空。`stop_reason=final_refused` 在 CLI 退出码表里对应 **5**（`D:\Incubator\agentflow\src\agentflow\agent_loop.py:6014,12745` 注释"连拒满拍 ⇒ 退出码 5"）。09:14:20 最后一条 B 事件才结束（raw session 尾）。
- 因此 raw 不是"到点/预算停"，也不是"成功收官"：**它把可自动做的事做了 8h57m，最后卡在收工门**。

### 1.2 三个业主插话的原文要点（不是一般性目标）

1. 05:47:13 `业主插话·收口`："请让 G 用最简、可核的办法把这一行改一致后复送 H：方案 A（优先）…"（直接给 MAPPING 的修复方案）。
2. 05:52:12 `业主插话·收口2`："现在有两个 G 实例（t-000054 与 t-000203）同时在改 out/package/main.tex…请立刻只留一个写者…请把这一则当最后收口令执行。"
3. 06:21:43 `业主插话·收口3`："不要再修附录措辞或再换映射指针。立刻走诚实收口…撤下/降级承重声明…20 分钟为限。"

这三次插话把方向从"继续修主定理链"改成"保守降级、20 分钟内收口"；2026-12-17 下午 operator 又反过来把主定理 000402 写回。**方向的两次掉头是 operator 做的，不是自主循环做的。**

### 1.3 raw 之后：operator 做了什么

- 09:03:19 operator 误用 `run-agent --budget-usd 1` 把预算改成 1；09:03:33 `stop-closed.jsonl:1` 记 `预算耗尽（上限 1.000000）`；B t-000278 09:03:20–09:04:08 无模型调用、结束 `no_result`，detail 原话"全局已用 5.554081 / 上限 1.000000…没有继续调用模型"（`data/tasks.json` t-000278）。09:04:17 `budget.json:23` 由 owner 恢复 $20，并注明"恢复原预算（操作员误用…）"。
- 09:04:20–09:14:20 operator 又直接跑了 B 两次（t-000280、t-000282，均 `final_refused`）；09:14:35 起是 `fix`、10:15:18 起是 `fix2`。五趟 operator M 会话的 task 原文都明确写到"只做这一件收口遗留义务 / 不要做别的 / 不要跑 closing（我来重读）"。
- 会话外 operator 还改了产品：`git log` 当日 00:00–16:00 至少 **15 个提交**；其中 01:24 `aac3c1dc`、02:12 `88af0ddf` 发生在 raw 运行期间（涉及 `agent_b/register_statement.py`、`agent_f/core.py`、prompt 等；是否被 00:01 启动的进程加载，盘上不能证明）。raw 之后的关键提交：
  - 09:35 `e5669c85`："待修义务：已明确放弃的命题不再欠修复/重送义务（my-research-7 收口修复）"；
  - 10:48 `1c6b18f4`："写路两修：换载体不得把 V 签对错 + abandoned 旧行的改述版另立新行（my-research-7 收口）"；
  - 10:49 `b12fbc01` 提示词 p392；10:51 `55b08951` "演示文稿 v8 终稿回填：收口门转 pass + 改述版正确定理 000402 入账"；
  - 12:16 `708c656d` / `59d01eca`；13:20 `d901bfcb`；15:49 `3f107a43`；15:56 `d49cbb89` / `749f292c`（demo 冻结、deck 终稿）。
- `runs/agent-M-2026-12-17-fix2.json:4` 自己写着"**我刚修了两处口径**：① 秘书判 same 点名的旧行已 abandoned…；② 带 proof_manuscript 登记时不再把 abandoned 旧行当 redelivery…"。也就是说，"签而无行"的收口是**先改产品、再重跑**才通过的。
- 结果：10:16:36 `statements.000402` 落账（`data/statements.json:27386`），10:23:58 V 为 `b-proof-000109.md` 签 `成立`（第 3 份新签），10:31:59 业主写 stop file "000402 已登记，停止二阶段清理"，10:33:30 消费（`stop-closed.jsonl:2`）。13:22 起 operator 用 perfect 会话按 000402 重写论文；H 第 27 轮（14:58:58）后 G 修 finding 000026；H 第 28 轮 summon 因 1800s 墙钟 `deadline_exceeded` 被拒（`perfect2` 的 G 15:18:57、`m-verdicts.jsonl:17`）；perfect3 15:24:57 起补上 H 第 28 轮，15:32:40–41 得到 `成立`，15:38:00 业主动手 `stop_file` "H 已 accepted（round 28），停止收口专趟，冻结完美工作区"，15:40:55 消费（`stop-closed.jsonl:3`）。
- 6 趟 M 的 `stop_reason`：`final_refused` 4 次（raw、fix、perfect、perfect2），`stop_file` 2 次（fix2、perfect3）；**没有任何一趟 final 被接受**。

### 1.4 "完美"的最后一个口径冲突（必须知道）

- `data/documents.json:121-126`：`status=accepted`、`review_rounds=28`、`review_verdict=成立`、`reviewed_at=2026-12-17T15:32:40+08:00`、`reviewed_paper_sha256=f24375cc…`；`out/report/h-review-ledger.jsonl:43` 15:32:41 `round=28, verdict=成立`。
- 但 `out/report/000000-review.md`（mtime 15:39:01）是 **round 29 `rejected`**，`pass=11 / fail=1 / unknown=0 / na=3`，唯一失败门 **G10**：8 条历史 finding（000008、000010、000013、000014、000017、000018、000021、000027）`line=null`；`review_findings` 状态分布是 fixed 21 / wontfix 5 / superseded 2，**open=0**（`NEW/data/review_findings.json`）。H 在 `sessions/2026-12-17-perfect3.jsonl:248,267,285` 的三次 `review.report`（15:33:58、15:37:17、15:39:01）都是 rejected，并自述"本轮没有把 verdict 从 rejected 翻成 accepted…仍为 rejected"（`000000-review.md:16`）。
- 同时 `out/report/STATUS-20261217-1540.md:12` 与 stop 文案都说 accepted。**这是 `review.review_document`（15:32 推 accepted）与 `review.report`（G10 拒）两个口径的不一致**；可以写"documents 已 accepted、H 第 28 轮成立、open findings=0"，不能写"审校全门通过/最终 report accepted"。

## 2. 总账（339 tasks / 6 sessions / 15,384 events / 55 V 签）

### 2.1 预算与花费

- `budget.json:2` `total_usd=20.0`；首次 00:01:34 设 20（`:9`）；`09:03:19` 设 1（`:16`）；`09:04:17` 业主恢复 20（`:23`），此后多次 `run-agent --budget-usd 20` 重置（09:04:19/09:09:27/09:14:29/10:15:16/13:22:43/14:41:09/15:24:55）。
- `data/usage_ledger.json` 2,275 行，合计 **$7.61561**（与 `tasks.json` 的 usd 合计一致）。按角色：H $1.9493、G $1.9280、B $1.8524、M $0.8412、V $0.6259、D $0.1808、C $0.0939、F $0.0733、秘书 0.0710。剩余 $12.3844（38.08% 已用）。
- 按阶段：raw $5.554081；B 重试 $0.191248；fix $0.217739；fix2 $0.355048；perfect $0.354456；perfect2 $0.551700；perfect3 $0.391338。
- 09:03:33 的"预算耗尽"是**误设 $1**导致（`stop-closed.jsonl:1`、`budget.json:16,23`、t-000278 detail）；不是花完 $20。raw 运行 opening facts 明写 `wall_clock_sec=None`、"这一次不限"，见 `sessions/2026-12-17.jsonl:1` 的 system_dynamic_facts。

### 2.2 tasks 339 行的真实构成（别把 notice 当派活）

`data/tasks.json`：`notice` 246 + `action=""` 63 + `message` 26 + `run` 4 = 339；`status`: done 120 / pending 219；`outcome`: None 219 / voided 53 / ok 49 / no_result 11 / cancelled 6 / cut_off_by_parent 1。

| 角色 | 行数 | done | pending | outcome（done 内） |
|---|---:|---:|---:|---|
| G | 97 | 18 | 79 | ok 15、cancelled 3 |
| B | 94 | 69 | 25 | voided 53、ok 4、no_result 11、cancelled 1 |
| M | 86 | 1 | 85 | cancelled 1（t-000001 当前行是最后一趟） |
| H | 22 | 21 | 1 | ok 19、cancelled 1、cut_off 1 |
| F | 14 | 1 | 13 | ok 1 |
| C | 10 | 1 | 9 | ok 1 |
| V | 8 | 8 | 0 | ok 8 |
| D | 8 | 1 | 7 | ok 1 |
| **E** | **0** | — | — | 本次无 E/A/L |
| **合计** | **339** | **120** | **219** | |

- 63 条真派活（`action=""`）全部 done：G 18、H 21、B 13、V 8、C 1、D 1、F 1；其中 ok 49 / no_result 8 / cancelled 5 / cut_off 1。其余 276 行 = notice 246 + message 26 + run 4。53 条 `voided` 全是 B 的 `obligations.tier` 自动通知（例 t-000002），不是人工派活失败。
- **派活链**（按 63 条工作任务的 `called_by`）：M→G 18、B 11、C 1、D 1、H 2（33）；G→H 19；D→F 1、B 2；B→V 6；F→V 2；另有 `user` 直接起的 B 重试 3。**M 没有直接派 F/V/E**；F 由 D 派、V 由 B/F 派、H 主要（19/21）由 G 派。若 PPT 写"M 派 D/F/E/H/V/B/G"，本工作区不成立（E=0）。
- 会话/运行规模：6 个 `sessions/*.jsonl`（raw 5,895 行，其余 113/162/249/446/317 行），76 次 `agent_run_start`（M 6、G 22、H 21、B 16、V 8、C 1、D 1、F 1）；`runs/` 84 个文件 = 67 份角色 run 检查点（G22/H21/B13/V8/C1/D1/F1）+ 6 份 agent-M + 6 cache-active + 2 stop + 3 其他。`data/events.jsonl` 恰 **15,384** 行（seq 1–15384）。`STATUS-20261217-1540.md:11`：`tasks` 339；`:12` documents accepted；`:16` review_findings 28；`:43` 集体插话发出 3/读 3。

### 2.3 H 28 轮与 V 55（含"新/继承"拆分）

- H：`out/report/h-review-ledger.jsonl` 43 行覆盖 round 1–28。raw 到 round 26（round 25 08:49:43 `成立`，round 26 08:50:45 `成立`）；round 27（14:58:58 `有毛病`）在 perfect2；round 28（15:27:28 `有毛病` → 15:32:41 `成立`）在 perfect3。**raw 26 轮 + operator 2 轮**。
- `review_findings` 28 行：fixed 21 / wontfix 5 / superseded 2；8 行 `line=null`（见 1.4）。`documents.review_rounds=28`。
- V：`out/vsigns/*.json` 除 `issued.json` 共 **55** 份；其中 **52 份带 `inherit_origin`（继承）**，**3 份 2026-12-17 新签**；55 份中 1 份旧签 `01f0cafa…`（2026-12-12，`manuscripts/F/f-proof-000010.md`）带 `withdrawn`/`contested` 标记 ⇒ 未撤回 54 份。3 份新签：
  - 01:46:56 `manuscripts/B/b-proof-000055.md`（`fa2e…json`）；
  - 02:34:42 `manuscripts/F/f-proof-000018.md`（`da9f…json`，3/3 `成立`；对应上面的定义缺口改述稿）；
  - 10:23:58 `manuscripts/B/b-proof-000109.md`（`a7bdd…json`，对应 stmt 000402；operator fix2 会话中产生）。
- V 共 96 calls / 8 次 run；raw 内 V 7 次 run、2 张新签。

## 3. "持续自主推进"的硬证据与它的边界

### 3.1 输入面：本次不是"只给研究方向"

- `runs/agent-M-2026-12-17.json:4` 的 task 共 **320 字**、1 行，开头："在这里成文：把台账里已签的承重结论写成论文正文，出完整论文包…最后跑收工门、能交就交 final。" 这是**成文/收工任务**，不是研究方向。
- 研究方向与素材来自继承：`data/events.jsonl:2018` 的 `inherit_baseline` 给出 source `projects/my-research-6`、402 statements/21 lit/378 relations/120 experiments/87 dependencies；论文题目见 `out/package/main.tex:18`："Short Directed Cycles in Orientations of Regular Graphs: the Threshold for $p(G)=3$"；`data/documents.json:1-2` 标题一致。`README.md` 只是系统生成的工作区说明，不含本题研究方向。
- 因此，**本次 8h57m 证明的是"在已继承的 402 条命题和写作目标上，系统能自主迭代 8 小时"**；不是"从一句研究方向冷启动 8 小时"。更接近"一句话方向→数小时"的旁证见 §4.3（旧会话 lp-ball-7）与 §5 的旧人工对照。
- 上游同主题会话（仅作 lineage，不计入本次 7.6156）：`projects/my-research-3/runs/agent-M-2026-12-12.json:4` 的 task 仅 73 字："在既有成果基础上继续研究这个问题的上界：把 g(n) ≤ ⌈2n/3⌉ 压向 g(n) = n/2+1。能推进就推进；推进不了就给出可复算的结论。" 该趟 11:01:20–17:37:43 = **6h36m23s**、81 步、3,547 calls、**$10.4182**、`final_refused`；会话有 1 次无正文 interrupt（14:43:20）和 1 次 17:35:39 业主叫停（"本次研究到此结束"），没有中途改方向的插话。

### 3.2 自动机制：clock / timer / 义务档

- `agent_clock` 事件全天 **120** 条（raw **104**）；`agent_step` 中 clock 工具：`wait_any` 33 + `clock_wait_any` 11 + `timer_start` 29 + `now` 12 + `timer_list` 2。raw 的 M 自己：`clock.wait_any` 29 + `clock_wait_any` 4 + `clock.timer_start` 9 = 42 次。
- 由 `clock` 触发的任务 **90** 条（M 51 / G 26 / B 6 / F 4 / D 3）；由 `obligations.tier` 自动生成的 B 任务 **52** 条（全部 B；就是那 53 条 voided 的来源）。这些是"没有用户在敲指令也在继续"的台账痕迹。
- 例：`sessions/2026-12-17.jsonl:133` 00:08:08 的 `agent_clock`：M 的 `tm-000001` 等了 393.427 秒后自己醒来；`out/clock/state.json` 有 8,000+ 行 timer/wake 状态（读取时未逐行审计，仅作辅助）。

### 3.3 五段连续时间线（可直接做成 PPT 时间轴）

1. **00:01:35→02:34:42（2h33m07s）** — M 起 → 00:05:08 G/C 开跑 → 00:38:35 G 派 H、H 第 1 轮 00:46:21 → 01:13–01:51 V 复查原 stmt 000368 → 01:51:09 V 发现定义缺口（v-000011） → 02:13 D→02:19 F → 02:34:42 改述稿拿 3/3 `成立`。期间**无用户消息**。
2. **02:34:42→05:47:13（3h12m31s）** — F/D/B/G/H 自动循环，B 反复回报卡点（含"签而无行"、登记被拒）；H 从第 5 轮（01:41）审到第 12 轮（05:50）；**无用户消息**。至 05:47 前 M 已有 108 个 `agent_step`。
3. **05:47:13→06:21:43（34m30s）** — 3 次业主插话（05:47:13、05:52:12、06:21:43）；H 的第 12/13 轮发现"两个 G 同时在改 main.tex"（review_finding 000013/000014）；业主把方向改成"诚实降级"。这一段**不是自主**。
4. **06:21:43→08:58:15（2h36m32s）** — 在"20 分钟为限"的业主口令下，G/B/H 自主完成 round 18–26；08:49:43/08:50:45 H 接受降级版；08:52/08:53 `conductor.closing` 因 acceptance + 签而无行拒；08:54 `final_refused`；08:58 M 退出。期间**无用户消息**，但目标被业主锁死。
5. **09:03:20→15:44:44（operator 收口/完美化）** — 预算误设与恢复 → 3 趟 B 重试 → fix/fix2 → 000402 登记 + V 签 → perfect/perfect2/perfect3 写回主定理并审到 round 28 → 业主 stop_file 冻结；中间穿插产品 hotfix、deck facts 修改、多次 STATUS 快照（08:58、09:25、10:33、14:40、15:24、15:40 六份）。**这一段的"成功"不能算给自主循环。**

### 3.4 "自动"的准确定义

- 自动的是：**在既定目标下** M 的派活/回收、G 写稿、H 逐轮审校、V 审证明、D/F 打缺口、clock 等待与唤醒、tier 义务自动生成；以及 `final_refused` 这条"不够格就拒交"的门。
- 不自动的是：**选方向/纠偏/收口**——3 次现场插话、5 趟 operator 会话、约 15 个产品提交、最终 stop_file，都是人。M 的 raw 循环在 08:58 拒绝交卷，正好说明"不能自动完成收官"。

## 4. 预算 / 墙钟 / 停止

### 4.1 本次（my-research-7）

- 上限 $20、已花 $7.61561，未触顶；raw 墙钟 `None` 不限；结束原因是 `final_refused`（08:54:03/08:58:15）。
- 唯一"预算耗尽"事件：09:03:19 设 $1（operator 误操作）→ 09:03:33 `by=budget` 停；`t-000278` 09:03:20–09:04:08 无模型调用；09:04:17 恢复 $20。**它是闸门有效性的证据，不是"自动花到预算"的证据。**
- 09:14 后五趟 operator 会话分别设墙钟 **420s（fix）、420s（fix2）、1200s（perfect）、1800s（perfect2）、720s（perfect3）**（各 `sessions/*.jsonl` 首条 `agent_run_start` 的 system_dynamic_facts；任务里也写"墙钟 20/30/12 分钟"）。到点例子：
  - perfect：`m-verdicts.jsonl:16` "墙钟 1200s 已过，新召唤被 deadline 取消"；G5(t-000307) 在完成前被 deadline 取消；M 14:40:42 final_refused。
  - perfect2：`m-verdicts.jsonl:17` "elapsed 2327s > 1800s，summon H 被框架拒 deadline_exceeded"；`sessions/2026-12-17-perfect2.jsonl:385` 15:18:57 G→H 的 `refusal_reason=deadline_exceeded`；M 15:24:36 final_refused。
  - perfect3 在 720s 内拿到 H `成立`，但业主 15:38 的 stop_file 先于"自然完成"；仍属人工叫停。

### 4.2 历史旁证：真正的"预算耗尽 / 到点"（2026-11，旧 agentflow 会话，不属于本次数字）

| 会话 | 任务（字数） | 起–止 | 墙钟 | calls / 花费 | 停止 | 用户插话 |
|---|---|---|---|---:|---|---:|
| `lp-ball-7` | 72 字"研究 3 维 lp 球的最大截面…" | 11-18 09:06:14–10:44:35 | 1:38:21 | 934 / $5.0023 | `budget`（预算 5；`stop-closed:1` 10:44:30 "预算耗尽（上限 5.000000）"） | 0 |
| `lp-ball-5` | 同上 72 字 | 11-17 15:44:30–17:17:01 | 1:32:31 | 731 / $5.0057 | `budget`（17:16:52 同句） | 1（17:03:35 无正文 interrupt） |
| `sunflower-digest-2` | 85 字"…参考它的思路，给出完整详细的证明，并整理成论文" | 11-25 21:20:13–11-26 01:23:55 | 4:03:42 | 885 / $2.5055 | `final`（收官） | 0 |
| `lp-ball-10` | 72 字 | 11-19 12:21:19–14:32:07 | 2:10:48 | 1,255 / $3.6763 | `final` | 0 |
| `lp-ball-11` | 72 字 | 11-19 16:28:38–18:20:43 | 1:52:05 | 522 / $2.5438 | `final` | 0 |
| `lp-ball-2` | 72 字 | 11-16 07:25:16–09:15:07 | 1:49:51 | 1,039 / $4.6130 | `final` | 0 |

出处：`D:\Incubator\projects\<会话>\runs\agent-M-*.json:4,6-7,29-30`；`budget.json:2`；`runs\stop-closed.jsonl:1`；usage 合计与插话数由 `autonomy_oldstats.py` 复算。  
**这两类（约 1.5h 花光 $5 自动停；约 2–4h 交 final）才是"一句话方向→数小时→收官/预算耗尽"的最干净样本；它们在 11 月，且不是 my-research-7。**

## 5. 旧流程负担（人工盯盘 / 反复纠错 / 被带偏）

### 5.1 量化：`投影度量论`（2026-09-02→09-21，19 天 19h53m）

- 全部 3,844 个文件；**md 1,203 个 / 14.2 MB**；py 1,995；txt 501；tex 24。`analysis/` 下 256 份 md，其中 **218 份 cycle 报告**；文件名/任务板里最大轮号 **76**。
- 归档旧版本：`archive_v1_20260907` 69 份 md、`archive_v2_20260917` 114 份 md；另有 `draft` 74、`drafts` 32、`draft_v11` 29、`draft_更早草稿` 13 份（同一书的多代草稿并存）。
- 全 md 出现次数：**用户 428**、round 1473、勘误 1637、错误 714、作废 155、旧稿 136、重做 29、版本 319、审稿 30。任务板 `task_board.md` 单文件 2,245 行、280 KB；`state_map.md` 862 行；`最终交付说明.md` 513 行。
- 目录内**没有原始对话 transcript**（无 jsonl/聊天记录）；"对话轮次"只能用 218 份 cycle 报告 + round 号 76 近似，不能声称精确用户消息数。这是重要缺口。

### 5.2 用户不得不反复下指令 / 纠错 / 返工（逐字）

| 类型 | 逐字（节选） | 文件+行 |
|---|---|---|
| 方向由用户定 | "用户 2026-09-05 方向：m、k 独立，发展'杂交'表达任意 m 度 k 环图" | `OLD1\第七卷_真实意图.md:54` |
| 用户给原始任务 | 用户："把这个伪图**对应到真正的 m 度 k 环无向图**" | 同上 `:18` |
| 用户再纠偏 | "用户（研究反馈）：'目前的证据告诉我们——做**高维坐标化**需要对**一般的 m 和 k** 来做…'" | 同上 `:76-77` |
| 用户改定义 | "k 环 = 围长 = k，且每条边至少落在 2 条不同的 k-环中"（用户裁定 2026-09-05："加'每条边至少落在 2 条 k-环中'"） | 同上 `:36-38` |
| 用户叫停 AI 乱改 | "**被 AI 偷换成'黑箱识别唯一性'问题并自我扩张**；识别理论不是本卷主线" | 同上 `:21-22` |
| 用户禁止底层瞎写 | "底层重写蓝图（**未采纳草案——勿作为行动依据**；用户 2026-09-05 指示'底层别瞎写'）" | `OLD1\analysis\evidence_v7\底层重写蓝图.md:1` |
| 用户指出总纲伪命题 | "## 0.5 伪命题诊断（**用户指出**；总纲层面的问题）" | `OLD1\analysis\evidence_v7\问题书_m度k环图.md:6` |
| 用户抽查发现大量错误 | "**全面自检修缮**（用户抽查发现错误后）：逐章重读重算，修 **20+ 处**内容级错误…" | `OLD1\task_board.md:466` |
| 用户再次看到错 | "**触发**：用户指出'还是看到了一些章节的错误'。机械校验立刻定位到**第 1 章定理编号系统性错乱**。" | `OLD1\analysis\cycle_v10_report32_20260916_004000.md:5`（同 `cycle_v10_report36…:5,102`） |
| 用户连续要求展开证明 | "**用户指令**：'将所有你之前验证困难的事实在正文里补充证明或注记'。"；"**用户指令**：'识别所有'验'，将其证明展开或在卷内引用里展开。'"; "**触发**：用户指令「把那处存疑解决掉」" | `OLD1\analysis\cycle_72_report_20260918_095410.md:4`、`cycle_73_report_20260918_100144.md:4`、`cycle_74_report_20260918_115147.md:5` |
| 用户抱怨只给骨架 | "用户反馈'第十章很多证明只给了框架'——补全定理 10.1 的框架证明为完整链。" | `OLD1\analysis\evidence_v7\cycle_报告_第10章证明补全_20260906.md:4` |
| 用户发现章节未同步 | "承接'第 13 章未同步最新结果'的用户反馈" | `OLD1\analysis\cycle_v11报告_正文期09_20260917_165502.md:4` |
| 用户限定只许草稿 | "用户此前明令'只允许写草稿'"；"用户 2026-09-16 明令'只允许写草稿，不能写正文'" | `OLD1\task_board.md:319-320` |
| 用户质询后改稿 | "$(3,5)$ 是'引用'而非'开放'（2026-09-20 用户质询后澄清并改稿）" | `OLD1\task_board.md:164` |
| 用户多次指方向 | "用户指示'深入研究有限群'"；"用户指令'先修订第六卷'"；"用户指令'开始正式写论文'"；"用户指示把三处论文侧缺陷彻底落实（不再只是登记）" | `OLD1\task_board.md:401,290,3,2212` |
| 用户叫停合并版 | "**合并版按用户指示停手**…保持现状（未编译、无 NOTES/EVIDENCE/REVIEW/LIT/SUBMISSION）" | `OLD1\task_board.md:2040` |

### 5.3 文件/版本/审校混乱与"假通过"（旧流程自己的记录）

- "**另一路 agent 正在同一工作区推进**（round 60–70，含全系列跨卷引用核对、README 字数核对…）"；"本报告已被回补：D-1、D-2 的状态按**两路结论合并**后的实际情况更新"（`OLD1\逐卷勘误核验_问题报告.md:12-14`）。同一工作区两路 agent 并行，靠报告回补对齐。
- 该报告结论表：**"A 勘误自称已改、正文实际未改 5 条"**、"状态栏写 ✅，正文一字未动"；A-4 "改数字时留下了**两份相反的'解读'段**"（`OLD1\逐卷勘误核验_问题报告.md:24,38-40,86`）。
- "而'✅ 通过'是**假通过**"（`OLD1\第十卷_商格环面与周期图\勘误记录.md:57`）。
- "**我方误判的撤回**，不是书中错误的修正"：cycle 73 因有限盒 BFS 复算误判第六卷球壳数字；用户要求"解决掉"后确认"书中数字正确；错的是我的复算方法"（`cycle_74_report_20260918_115147.md:5,7`）。这是"听信自己幻觉、押错方向"的直接记录（虽然最后由用户指令纠正）。
- `归档说明_20260907.md:9-16,36`：每卷 `archive_v1_20260907`；v2 重写后"旧稿(15 章 + drafts 等)全部并入 archive_v1_20260907/"；`:33-34` 记录 v1 的"语义/编排/叙述灾难"。
- 旧方法指引一边写"**不等待人类指令**"（`OLD2\Claude数学研究方法指引.md:7`，2026-07-30 版），一边必须有"**用户指令优先级高于一切自动化流程**"（`:825`）和"用户指令到达时：**立即暂停自动化操作**→更新 Task Board→处理用户指令→…"（`:878`）。说明旧流程的自动化目标始终要靠人发指令/打断来纠偏。

### 5.4 图论旧项目 S14（2026-07-30，同题的另一条人工/多审稿路线）

- `OLD2\S14_renumbering_20260730\`：80 个文件、43 md、13 tex；`review/` 15 份 md、3,104 行、211 KB；`工作报告.md:17-28` 记录 **8 轮审稿**（1：5致命+2严重；2：2致命+6严重；3：3致命；5：37处；6：35处；7：4高+4中+3表述；8：2致命+5严重+24素人）。
- `工作报告.md:34-42` 列"**老论文修复的关键错误**"7 条（R∩B 漏洞、O-边方向反复搞反、λ字典序矛盾、w_AB 循环论证、b* 邻居计数、**非边界对验证未实际执行（承诺但未交付）**…），并标明致命。
- `review/review_EF_final.md:12-30`：附录 §6.3 "**大量 LaTeX 命令损坏**"，"整个附录无法正常渲染…由上一轮批量替换（全局替换 `\\noindent`、`\\ref`、`\\textbf`）时反斜杠被意外剥离造成"（至少 10 处 LaTeX 错误）。
- `工作报告.md:56,62`：最终 43 页/1.4MB 论文、8 轮审稿报告。旧流程的"完稿"代价是 8 轮审稿 + 7 条致命错误 + 人工清理 LaTeX 损坏。

## 6. 适合上页的 12 条（短引文/数字/对照）

**本次新流程（2026-12-17，my-research-7）**

1. **8h56m40s**：raw M 连续自动循环，00:01:35–08:58:15；step 159、1,810 calls、$5.5541。（`runs/agent-M-2026-12-17.json:6-7,29-30`）
2. **5h45m / 2h36m**：最长两段无人插话窗口；整段 raw 共 **3 次**业主插话（05:47、05:52、06:21）。（`sessions/2026-12-17.jsonl:3880,3980,4442`）
3. **26 轮 H 审校 + 2 份新 V 签**：raw 内 H round 1–26、V 01:46/02:34 新签；不需要人逐轮催。（`h-review-ledger.jsonl:1-39`；`out/vsigns`）
4. **339 行任务 / 76 次 run / 67 份 run 检查点 / 6 个 session / 15,384 events**：多智能体协同的总量。（`data/tasks.json`、`runs/`、`data/events.jsonl`）
5. **90 条 clock 触发 + 52 条 tier 自动义务**：无用户输入时系统自己派活/唤醒（M 42 次 clock.*）。（`data/tasks.json`；`autonomy_repro.py`）
6. **$7.6156 / $20（38.1%）**：本次没花完，也没"自然到点停"；raw 墙钟不限，结束是 `final_refused`。（`budget.json`、`usage_ledger.json`）
7. **5 趟 operator 收口/完美化 + 3 趟 B 重试 + 约 15 个 git 提交（含产品 hotfix 与 deck/facts）**：才把 000402 写回、拿到 H 28 `accepted`；M 六趟 0 final。**别写"全自动收官"**。（`agent-M-*.json`、`stop-closed.jsonl`、git log）
8. **15:32 accepted / 15:39 rejected**：documents accepted round 28，但最终 `000000-review.md` 是 round 29 rejected（G10 8 行 line=null）。**"完美"有争议**。（`documents.json:121-126`；`000000-review.md:5,16,31`）

**历史旁证：一句话方向 → 数小时 → 自动停/收官（不是本次）**

9. **72 字 → 1h38m → 预算 $5 自动停**：`lp-ball-7` 09:06:14–10:44:35、934 calls、$5.0023、0 插话、`stop=budget`；`lp-ball-5` 72 字、1h32m、$5.0057 同样自动停。（`projects/lp-ball-7/runs/agent-M-2026-11-18.json:4,6-7,29-30`；`stop-closed.jsonl:1`）
10. **85 字 → 4h04m → 收官**：`sunflower-digest-2` 885 calls、$2.5055、0 插话、`stop=final`；`lp-ball-10/11/2` 各 1h50–2h11 同样 `final`。**这些才是"只需方向、数小时、直至收官/预算耗尽"的最干净旧样本。**

**旧流程对照（人工盯盘/反复返工）**

11. **1203 份 md / 428 次"用户" / 218 份 cycle 报告 / 76 轮 / 183 份归档旧版（19 天 19h53m）**：用户一直在场。（`autonomy_oldstats.py`；`OLD1`）
12. **"被 AI 偷换成'黑箱识别唯一性'并自我扩张"（`第七卷_真实意图.md:21-22`）；"底层别瞎写"（`底层重写蓝图.md:1`）；"用户抽查发现错误后…修 20+ 处"（`task_board.md:466`）；"状态栏写 ✅、正文一字未动"（`逐卷勘误…:40`）；旧 S14：8 轮审稿、7 条致命错误、LaTeX 损坏 10+ 处（`OLD2/S14…/工作报告.md:17-42`、`review_EF_final.md:12-30`）**。

## 7. 不能写进 PPT 的 6 句（红线）

1. "本次全流程自动收官" —— raw `final_refused`、M 0 final；3 次插话 + 5 趟 operator + 产品 hotfix + stop_file 才冻结。
2. "本次预算耗尽自动停" —— 只花了 $7.6156/$20；唯一的"预算耗尽"是 operator 误设 $1（09:03:33），是闸门测试不是自然耗尽。
3. "H 28 轮 accepted、所有门都绿" —— documents accepted 与最终 H review report rejected（G10）冲突；`review_findings` open=0 不等于 G10 通过。
4. "V 55 签全是本次成果" —— 52/55 继承，只有 3 份是 2026-12-17 新签。
5. "M 派了 D/F/E/H/V/B/G" —— 本工作区 E=0；M 亲派为 G 18/B 11/C 1/D 1/H 2；F 由 D 派、V 由 B/F 派、H 19/21 由 G 派。
6. "只给了一句研究方向就从零跑 8 小时" —— 本次 task 是 320 字成文/收口任务 + 继承 402 条命题；"只给方向"的证据请用 11 月 lp-ball/sunflower 的旧会话（且它们也不是由本次证明）。

## 8. 缺口 / 未查

- 旧目录无原始对话 transcript；`用户` 428 次是 md 中词频，不等于 428 条用户消息；"轮次"是 cycle 报告/round 号（最大 76）的近似，不是逐条对话。
- `out/clock/state.json`（8,000+ 行）未逐行审计，timer 只取 `agent_clock` 事件与 `agent_step` 工具计数。
- git 提交发生在 raw 期间的 01:24、02:12 是否被 00:01 起跑的模型进程热加载，盘上没有直接读数；只能证明"当天工作区外有源码改动"。
- `tasks.json` 的 t-000001 行是最后一趟覆盖后的；各趟 M 的 start/end/step 请以 6 份 `runs/agent-M-2026-12-17*.json` 为准。
- 未验证 `demo/my-research-6` 与 `my-research-7` 的字节级一致性；两者文件时间显示 demo 在 15:50 左右由 my-research-7 复制（`git d49cbb89` 15:56 "demo 替换为完美工作区"）。
