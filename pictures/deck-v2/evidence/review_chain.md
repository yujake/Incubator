# review_chain.md — 独立审稿 / 逻辑链 / 引用自包含 取证

- 取证时间：2026-12-17 16:00–16:15（+08:00）；只读，未改项目文件。
- 主对象：`D:\Incubator\projects\my-research-7`（下称 **P7**）。旧轮次：`D:\Incubator\projects\my-research-6`（下称 **P6**）。
- 行号：`*.tex/*.md/*.jsonl` 为 1-based 物理行；`*.json` 给 `row 字段` 并附关键行号。
- 记号：V=证明级验证（verify_proof / 发签）；H=审校（只读，只判稿件有没有把自己说清楚）；G=论文撰写；F/B=证明稿产出。

> **先更正任务口述里四处会误上页之处（均盘上可复算）**
> 1. `MAPPING.json` 的 `thm:main` 行是 `stmt:000402#p2 → manuscripts/B/b-proof-000109.md → evidence_sha256 a7bddb8f…`，不是 `da9f…`。`da9f…` 是 `stmt:000402` 的 **proof 1**（`manuscripts/F/f-proof-000018.md`）的 V 签；10:16:36 建 000402 时先收它，10:26:01 起现行 `proof_no` 改为 2（`b-proof-000109`）。两条链都有 3/3 成立签，但属于两份稿（见 §B2）。
> 2. `rem:even` / `rem:odd` **不是 MAPPING 行**。MAPPING 10 行 = 4 definitions + prop:lower + lem:nbhd + lem:cover + thm:2kgtn + thm:main + exp:500000；两个 remark 只在正文/附录散文里指向 `stmt:000402`（H finding 000026 亦明说「MAPPING 里没有 thm:even/thm:odd 两行——remark 环境不入对应表」）。
> 3. `D:\Incubator\demo\my-research-6` **不是旧轮次**；其 `out/package/main.tex` 与 `data/documents.json` 逐字节等于 P7（sha `f24375cc…` / `d15fe3f7…`，documents 为 accepted/28 轮）。旧轮次请读 **P6**。
> 4. `MAPPING.json` 的 `thm:2kgtn` 行本身有一处残留错配（proof_no=1、evidence_sha `1e704d9e…` 实为 `b-proof-000038` 的签，路径却写 `b-proof-000039`）；`thm:2kgtn` 的干净五步链要用 statements 000204 的现行 `proof_no=4 / d8082496…`。详见 §B2 / §C1。

---

## 0. 结论速览（确证）

1. **V 与 H 是产出者之外的独立角色/独立记录，而且确实拦下过东西。** V 对同一份正文 sha `cc3e810b…` 先出 `v-000010 成立`（01:49:53），两转后 `v-000011 有毛病`（01:51:09，`defect_step=11`，`unresolved_errors=1`，`defect_scope=statement`）；V 的审校任务 `t-000094` 与稿作者 `F/t-000066` 分属不同任务。H 28 轮里 `有毛病` 20 轮、`成立` 7 轮，全程只落 findings / 改 documents 状态，不改稿。
2. **定义缺口被拦下后，主定理先被撤回、再被降为 conjecture，最后才由 000402 恢复；没有把缺口当已证。** `000368` 于 07:34:00 以 `math_error` 撤回，`defect_ref=verifications/000368.jsonl#v-000011`；06:21:43 业主插话 i-000003 要求「把 thm:main 及依赖它的 thm:even/thm:odd 从「已证定理」中撤下——降为 conjecture / 明确写成未证」；G 在 06:55:23 声明已改印为 conjecture（无证明）；H 第 18 轮仍判 `in_review`。000402 建行 + V 签（da9f 3/3；a7bddb8f 3/3）后，G 于 14:49:13 把 claims 改回 000402 定理并述；15:32:41 H 第 28 轮 `成立`，documents `accepted`。
3. **H 并非放水，但最后仍留体例残留。** 28 条 findings：error 15 / warning 12 / info 1；status：fixed 21 / wontfix 5 / superseded 2 / open 0。第 27 轮两条 warning（000026 label 与环境不符=fixed；000027 正文 7 处内部编号≠0=wontfix）后，第 28 轮 accepted（wontfix 的 000027 也带病放行，是 M 的裁定）。
4. **旧 P6 是「同一定义缺口在 10 轮 accepted 下未被记下」的对照。** P6 的 `stmt:000368` 与新 P7 继承的 000368 `statement_text` **逐字相同**（sha256 `c883615c…`）；旧论文 `main.tex:119` 只定义 `f` 当 `𝒢(n,k)≠∅`，`:317` 的 (ii) 却在 `2≤k≤n−1` 全称上写 `f(n,k)=3`；P6 `review_findings` 18 条、`000000-review.md`、H 第 10 轮均未提「未定义/定义域/空集」；P6 的 V 记录最后两签 `v-000006/7` 判 `成立`。**盘上能确证「未记」；「旧 H 漏审」是据此的强推断（不能说旧 H 曾想到但没写）。**
5. **逻辑链与引用总体可核，但不是无瑕。** 论文 10 页、517 行、thm:main 15 步（main.tex:347–409）；MAPPING 10 行、proof-manuscripts 5 行、`MAINPROOF-TBC` 0；**正文 `\cite`=3、`\bibitem`=3、literature=21 条（只用 3 条，20 条有 DOI，21 条全部 processed）**；无 URL/外部未登记引用。残留：thm:2kgtn 的 MAPPING 指针错配、documents.sections 旧读数、摘要 f=0 与正文「defined only when」并存、C 的依赖自环未修。见 §C。

---

## A. 独立审稿

### A1 角色、身份与只读边界

| 证据 | 读数 | 位置 |
|---|---|---|
| 论文作者 | `\author{G}`；documents `created_by=agent-G-G1`、`owner_task=t-000054` | main.tex:19；data/documents.json:135,132 |
| H 身份 | `reviewed_by=agent-H`；`reviewer_instance_code=t-000325`；`reviewer_task_id=t-000325`；`reviewed_at=2026-12-17T15:32:40+08:00` | data/documents.json:125–126,136 |
| V 是只读验证角色 | AGENT-PROFILES：V「证明级验证…对其它智能体的产出只读…签只由你（V 这一侧）颁发」 | AGENT-PROFILES.md:136,143 |
| H 是只读审校角色 | 「H：审校（只读）…对其它智能体的产出只读…**H 不许召唤 G**（G 是你的父）…改稿由 G 自己去做，你只判、只落发现」 | AGENT-PROFILES.md:98,102 |
| 稿作者/签者分离 | 000368 `proof_authors=["F"]`,`proof_author_codes=["t-000066"]`；v-000011 `verifier=agent-V-V1`,`reviewer_instance_code=t-000094` | data/statements.json:25443 起；verifications/000368.jsonl:11 |
| 改述稿/签者分离 | 000402 `proof_authors=["F"]`,`proof_author_codes=["t-000125"]`；a7bddb8f 签 `agent-V-V-polish-000402`,`t-000297` | data/statements.json:27386 起；verifications/000402.jsonl:1–3 |
| f-proof-000018 签者 | `agent-V-V2`,`t-000132`；同一 review_call `42c2389705d7` 连签 3 转 | verifications/pending/da9f…jsonl:u-000266/267/268 |

**「V 签」字段的读法**：手稿签块里的 `签名者=secretary:F` / `secretary:B` 是**收方秘书**把签落进稿的人，不是 V；发签者要看 `verifications/…` 行的 `verifier` 与 `out/vsigns/<sha>.json`。例：f-proof-000018 头部写 `签名者=secretary:F`，但 3 转实际 `verifier=agent-V-V2`（u-000266…268）。这不是矛盾，是「V 判定 → 收方秘书落签」两段式（AGENT-PROFILES.md:136）。

### A2 V 的 v-000011：原主定理的定义缺口（硬证据）

`verifications/000368.jsonl` **第 11 行**（1-based）：

| 字段 | 值 |
|---|---|
| `verification_id` / `at` | `v-000011` / `2026-12-17T01:51:09+08:00` |
| `verdict` | **有毛病** |
| `verifier` / `reviewer_instance_code` | `agent-V-V1` / `t-000094`（t-000094 01:39:47–01:51:29，called_by B） |
| `defect_step` / `unresolved_errors` | **11** / **1** |
| `proof_sha256` / `manuscript` / `stmt_id` | `cc3e810b96e9…` / `manuscripts/B/b-proof-000059.md` / `000368` |
| `review_call` / `review_pass` | `d1087991a99d` / 2（第 1 转 v-000010 判 `成立`，同 call） |
| `secretary_judge.defect_scope` / `fault_kind` | `statement` / `math` |

`findings[0].detail` 原文（节录，档在第 11 行）：
> 「命题只约定 f(n,k)=max{…}（当 𝒢(n,k)≠∅），却没有为 𝒢(n,k)=∅ 约定 f 的值；然而 (ii) 的前提只要求 2≤k≤n−1，并不保证非空。例如 n=5,k=3 满足 2≤3≤4，但 nk=15 为奇数，k-正则简单图不存在，故 𝒢(5,3)=∅，此时句子中的 f(5,3)=3 未定义。……这是改命题而非改某一步推导。」

`why` 原文：「……这是命题表述/定义层的缺口，改推导补不掉。」

时间线（同一串可复算）：
- 01:49:53 `v-000010` **成立**（同一 sha `cc3e810b…`，`review_call` 同 `d1087991a99d`）→ 01:51:09 `v-000011` **有毛病**：两转之间翻案，不是一路盖章。
- 01:51:10 系统生成修复义务 `fix-defect@000368@cc3e810b…`（tasks t-000106）；01:51:09 生成重送义务 `v-resubmit@000368@…`（t-000105）。
- 07:34:00 `statements 000368` → `status=abandoned`；`quote_reason` 内嵌 JSON：`abandon_kind="math_error"`, `defect_ref="verifications/000368.jsonl#v-000011"`，`abandon_basis` 复述 n=5,k=3。事件 `data/events.jsonl` seq **11286**（同日 03:03:10 曾撤、03:16:55 曾复，07:34:00 再撤并保持）。
- 原文表述见 `data/statements.json:25443` 起：`(ii) 若整数 k 满足 2 ≤ k ≤ n−1，则 f(n,k) = 3 当且仅当 k > n/2 且 𝒢(n,k) ≠ ∅`；同 `statement_text` 的旧 P6 行 sha256 `c883615c…`，与 P7 继承文本逐字相同（脚本比对 `==` 为 True）。

### A3 改述版 000402 与 3/3 签：恢复过程

| 时点 | 事实 | 证据 |
|---|---|---|
| 02:21:53 | F 落 f-proof-000018（改述命题：(ii) 前提补 `𝒢(n,k)≠∅`）；稿面 16,013 字节，文件 sha `c9639502…`，正文 sha `da9f0463…` | manuscripts/F/f-proof-000018.md:1–15、命题段 |
| 02:33:11 / 02:33:54 / 02:34:42 | V2 连续 3 转 `成立`（同一 review_call `42c2389705d7`，findings 0）→ vsign `da9f…`：`streak=3/need=3,count=3,verdict=成立` | verifications/pending/da9f…jsonl:u-000266/267/268；out/vsigns/da9f…json |
| 10:16:36 | `record_statement` 建 **stmt:000402**（active，proof_no=1=da9f，manuscript 000018） | events seq 13217、13229；statements 000402 |
| 10:17:45 | `open_polish_copy:path:000402` 加入 b-proof-000109 为 proof 2 | events seq 13258 |
| 10:22:00 / 10:22:47 / 10:23:58 | V-polish-000402 对 `a7bddb8f…` 3/3 `成立`（call `253ff0cfaff9`） | verifications/000402.jsonl:1–3；out/vsigns/a7bddb8f…json |
| 10:26:01 / 10:26:02 | `proof_no=2, proof_sha256=a7bddb8f…, manuscript_id=000109` 落定；`proofs` 只列 #2 的正文 | events seq 13427/13429；statements 000402 |
| 14:49:13 | G 把 claims 5/6/7 从 conjecture 改为 000402 定理并述 + thm:even/odd 两条 Remark | events seq 14206 |
| 15:32:41 | H 第 28 轮 `成立`，documents accepted | h-review-ledger.jsonl:43；documents |

**为什么「先降级」**：06:21:43 用户插话 i-000003（tasks 事件 seq 10292，input_key `message@用户:i-000003->t-000001`），全文保存在 `out/secretary/M-t-000001.jsonl:121` 的 `after/task` 字段：
> 「改走诚实收口 方案 A（业主首选）：① 把 Theorem thm:main 以及依赖它的结论（Theorem thm:even、Theorem thm:odd）从论文的「已证定理」中撤下 —— 降为 conjecture / 明确写成未证（正文里写清：这些陈述所依赖的证明链路尚未通过审阅，此处以猜想形式提出，不给证明）。……③ 保留证据链干净、有真签/可机核的结论：Theorem thm:2kgtn（stmt:000204）……不确定的一律降级不许留结论。」

G 的执行回执（`data/events.jsonl` seq 10581，06:55:23）：**「方案A：thm:main / thm:even / thm:odd 已从正文撤下、改印为 conjecture（无证明）」**；seq 10592（06:55:52）documents revise 把 claim-5/6/7 改成「以猜想形式提出、本稿未建立」。H 第 18 轮（06:58:00，`verify_fixes`）仍判 `有毛病`、documents 置 `in_review`；finding 000019（review_findings.json:404）引 `main.tex:85 / :345` 的「have not passed review」；000021（:446）记「现行正文已把这三条改印为 conjecture（无证明）」。**这证明「定义缺口没有被说成已证」：稿面一度把主定理降为猜想，直到 000402 + V 签齐了才恢复。**

### A4 H 的 28 轮：可复算读数

`out/report/h-review-ledger.jsonl` = **43 行**（合法 JSONL 43 条），`round` 覆盖 **1–28**（28 个不同值）：

- `round` 最大 28；`source`：review 15 / verify_fixes 13 / open_findings 10 / review_report 5。
- `verdict` 出现：`有毛病` 25、`成立` 7、空 11；**按每轮最后一条非空 verdict 归并：有毛病 20 轮、成立 7 轮、无裁决 1 轮（20）**。
- 时间范围 00:46:01 → 15:32:41；**16 个不同 paper_sha256**（审校期间多次换版，H 还专门落过 000013/000014 两条「审校期间换版」的 error finding，见 §A5）。
- 「repair rounds」盘上**没有**这个命名字段；可复算的替代读数：H `verify_fixes` 13 条；`documents` 表的 `revise` 事件 **5 次**（events seq 3154=01:01:23、10581=06:55:23、10592=06:55:52、14206=14:49:13、14653=15:18:50）。

`data/review_findings.json`（28 条，pretty 594 行）：
- level：error 15 / warning 12 / info 1；kind：inconsistent_number 13 / garbled 12 / overclaim 2 / dangling_dep 1。
- **status：fixed 21 / wontfix 5 / superseded 2 / open 0**。wontfix 5 条 = 000002、000005、000021、000022、000027。
- findings 分布轮：1(5)、4(2)、6(2)、7、9、10、12(2)、13、15、16(2)、17、18(4)、22(3)、27(2)。round 28 无新 finding，只裁决。

**第 27 轮两条体例 warning**（均 `axis="体例"`, `level="warning"`, `created_by=agent-H`）：
- **000026**（data/review_findings.json:551；round 27，`fixed`）：message「thm:even / thm:486 的两个环境是 remark、label 前缀却是 thm:、正文 4 处称 Corollary/Corollaries —— 读者按「Corollaries~\ref{thm:even}」读到的是 Corollary 3.x，而排印出来的对象是 Remark 3.x；三处叫法不一」。`verbatim_quote`=「\begin{remark}[Even $n$: the value of $g$]\label{thm:even}」。G 于 15:18:50 改 `thm:even/odd`→`rem:even/odd` 并同步 8 处 `\ref` + 散文名词（events seq 14653）；现行 main.tex:412/423 确为 `rem:even/rem:odd`。
- **000027**（data/review_findings.json:572；round 27，`wontfix`）：「正文（\appendix 之前）内部台账编号现为 7 处（上一轮 4 处）：164/221/254/297/343/414/425；其中 343（thm:main）、414（thm:even）、425（thm:odd）三处为本轮新增的 stmt:000402 括注……按审稿清单 B① 计数 7 ≠ 0」。H 复核后沿用 M 第 5 轮「保留、不回退」裁定，以 wontfix 离场（resolution_note）。**计数 7≠0 的偏离仍在**（现行 main.tex 164/221/254/297/343/414/425 七处 `\texttt{stmt:…}`）。
- 第 27 轮 ledger：line 40 (`review`, 空, 14:56:40)、line 41 (`open_findings`, **有毛病**, 14:58:58)；第 28 轮：line 42 (`review_report`, 有毛病, 15:27:28)、**line 43 (`review`, 成立, 15:32:41)**。

**documents.000000 与现行 main.tex 逐字相等**：
- `data/documents.json`:121–126：`status=accepted`、`review_rounds=28`、`review_verdict=成立`、`reviewed_at=2026-12-17T15:32:40+08:00`、`reviewed_by=agent-H`、`reviewed_paper_sha256=f24375cc00be0b9ebed7858df0cffd17f4c33ee50c1bc977ff38519f141dda3e`、`reviewed_paper_path=out/package/main.tex`。
- 现行 `out/package/main.tex` 实测 sha256 = **`f24375cc00be0b9ebed7858df0cffd17f4c33ee50c1bc977ff38519f141dda3e`**（36,039 字节 / 517 行）；`COMPILE-RECEIPT.json` 的 `tex_sha256` 同值。**完全相等。**
- H 的落盘签名 `DOC-SIGNATURES.jsonl` 最后一条：`at=15:32:40`, `name=agent-H`, `verdict=accepted`, `basis.rounds=28`, `basis.finding_ids=000000…000027`, `content_sha256=6228b458…`（=documents.content_sha256）, `evidence_path=doc-signatures/000000-6228b4586409a358-005.json`。

**必须知道的 15:39 报告**：`out/report/000000-review.md`（mtime 15:39:01）是**第 29 轮 G10 格式复检**，不是第 28 轮报告；其总体结论 `rejected`（pass=11/fail=1(G10)/na=3），原因仅是 **8 条历史 finding 的 `line` 为 null**（000008/000010/000013/000014/000017/000018/000021/000027；该文件自报「不合格式=8」）。它**没有**改 documents.status（仍 accepted）；但这是真实未闭合项，PPT 若说「H 全绿」须限定为「第 28 轮 acceptance 已落，随后 15:39 的 G10 格式复检仍 rejected」。

### A5 H 拦下了什么：可引用的 finding 原文

| finding | 轮/级/状态 | 可引原文（message） | 位置 |
|---|---|---|---|
| 000000 | r1 error fixed | 「附录 A 的散文说『所有证明都经审稿人逐行阅读』，而同一节里渲染出来的对应表把 Proposition 1（cor:lower）标成 signed (verdict: (unread)) —— 附录 A 自己跟自己对不上」 | review_findings.json:5 |
| 000003 | r1 warning fixed | 「定理 thm:main 的证明里直接用了记号 Cay(ℤ_n,S) 与术语 connection set……第 2 节没有定义 Cayley 图这一记号：不在场的读者在这里会停住。」 | review_findings.json:68 |
| 000007 | r6 **error fixed** | 「定理 thm:main 的 (ii)（main.tex:324）在 2≤k≤n−1 的全称范围上写 f(n,k)=3，而第 2 节 def:params（main.tex:118）只把 f(n,k) 定义在 𝒢(n,k)≠∅ 的情形 ⇒ 这些 k 上记号未定义、等价式无真值；V 对 stmt:000368 的最新签 v-000011 判『有毛病』并指同一点。」 | review_findings.json:152 |
| 000013 | r12 error fixed | 「审校期间正文被换版：派活钉的 …sha=13518bab… 在我审到中途变成 6730a898…」 | review_findings.json:278 |
| 000014 | r15 error fixed | 第二轮 sha drift（6730a898 → 5984916f） | review_findings.json:299 |
| 000025 | r22 error fixed | 「三条 conjecture 的括注指向的台账行与论文自己的说法自相矛盾：conj:main 括注 stmt:000368，该行现行 status=abandoned（abandon_kind=math_error，2026-12-17T07:34 撤回）；conj:even/conj:odd 括注 stmt:000399/stmt:000400……而附录 A 说三条猜想『no proof record attaches to them』」 | review_findings.json:530 |
| 000026 | r27 warning fixed | 见 §A4（label 环境不一致） | review_findings.json:551 |
| 000027 | r27 warning wontfix | 见 §A4（正文 7 处内部编号） | review_findings.json:572 |

H 对自己的口径写得很清楚（000007 的 evidence 末句）：「此条 H 不判数学对错，只判『记号在量化范围内没有定义』这一表述缺口，并且它已在 V 的台账里落成 verdict。」——**V 判缺陷、H 判稿件没把定义讲圆 / 没把指针讲对**，两者是不同层的拦截。

### A6 旧 P6：同一定义缺口在 10 轮 accepted 下未被记下

| 项 | P6 读数 | P7 对照 |
|---|---|---|
| documents | status accepted、review_rounds **10**、review_verdict 成立、reviewed_paper_sha256 `47b669115f93…`（=P6 盘上 main.tex sha，31,193 字节 / 489 行） | accepted/28；`f24375cc…` |
| H 台账 | 13 行，round 2…10；line 13 = round 10 `review` `成立` @2026-12-16T03:12:49 | 43 行、28 轮 |
| H findings | 18 条（fixed 12 / superseded 5 / wontfix 1）；全表无「未定义」「定义域」「f(n,k)=0」「空集」「n=5」 | 28 条；000007 明指同一缺口 |
| 旧论文 (ii) | `main.tex:317`「\\(ii) If $2\le k\le n-1$, then $f(n,k)=3$ if and only if $k>n/2$ and $\cG(n,k)\neq\emptyset$.」；`:119` 又写 `defined when 𝒢(n,k)≠∅` | P7 原 000368 同文；000402 改为 guarded |
| 旧 statements 000368 | active、proof_no 1、sha `5cdd09a9…`、manuscript 000060；`statement_text` sha256 `c883615c…` | P7 继承同 sha；07:34 abandoned（math_error） |
| 旧 V 记录 | `verifications/000368.jsonl` 7 行：v-000001…5 有毛病、v-000006/7 成立；最后两签盖 `5cdd09a9…` | 本轮 v-000010 成立 → v-000011 有毛病 |
| 旧 review 报告 | `000000-review.md` 为第 8 轮 G10 报告（rejected，fail=G10）；documents 仍 accepted/10 | 同类 15:39 第 29 轮 G10 报告 |

**能说的**：旧 P6 把与 P7 改述前逐字相同的 (ii) 在 10 轮 review 后 accepted，18 条 findings 与旧 review 报告均未记录「f 在空类未定义」；旧 V 最后两签成立；P7 盘上把这个缺口落成判词的是 v-000011（`verifications/000368.jsonl:11`，01:51:09）。**不能说的**：不能说旧 H「故意放行」或「明知故犯」；盘上只证明未记录。也不能说 P7 的 000402 已做机器验证：它只有 V 的 3/3 逐转审阅签 + H acceptance，没有 Lean 覆盖。

---

## B. 逻辑链与自包含引用

### B1 MAPPING.json 10 行（`out/package/MAPPING.json`，247 行）

`rows=10`；`doc.write_mapping` 回执 state=pass（events 14653 回执、round 27 亦记 rows=10）。**定义行未审（`reviewed=未审`）不是「已证」；它们只是概念行。**

| # | label（env） | ledger_id | proof_no | File / evidence_path | proof sha（v_signature/evidence_sha256） | V 签 |
|---|---|---|---|---|---|---|
| 1 | def:oriented（definition 1） | stmt:000002 | 1 | `""` | — | 未审 |
| 2 | def:cyt（definition 2） | stmt:000006 | 1 | `""` | — | 未审 |
| 3 | def:kreg（definition 3） | stmt:000059 | 1 | `""` | — | 未审 |
| 4 | def:params（definition 4） | stmt:000401 | 1 | `""` | — | 未审 |
| 5 | prop:lower（proposition 1，:85） | stmt:000064#p3 | 3 | B/b-proof-000086.md | `3ab908d7…` | 成立 2/2（vsign 3ab908d7…，2026-12-16T01:23:41） |
| 6 | lem:nbhd（lemma 1，:113） | stmt:000165 | 1 | F/f-proof-000008.md | `c09d6aeb…` | 成立 2/2（vsign 同 sha；artifact 写 b-proof-000032，见 §C2） |
| 7 | lem:cover（lemma 2，:143） | stmt:000171 | 1 | B/b-proof-000033.md | `25efa806…` | 成立 2/2（vsign 25efa806…） |
| 8 | thm:2kgtn（theorem 1，:171） | stmt:000204 | **1** | B/b-proof-000039.md | **`1e704d9e…`** | 成立 2/2，但该签 artifact=**B/b-proof-000038.md**；**§C1 错配** |
| 9 | thm:main（theorem 2，:199） | stmt:000402#p2 | 2 | B/b-proof-000109.md | `a7bddb8f…` | 成立 **3/3**（vsign a7bddb8f…，2026-12-17T10:23:58） |
| 10 | exp:500000（experiment，:227） | exp:500000 | 1 | code/formal/formal-000002.lean | code sha `9d872326…` | 实验行，不适用 V 签 |

- 4 个 definition 的 `citation_loc` 均在 main.tex:92–127（逐行：def:oriented 92–97、def:cyt 99–105、def:kreg 107–111、def:params 113–127）。
- 5 个定理类行的 `citation_loc`：prop:lower 158–165、lem:nbhd 213–222、lem:cover 245–255、thm:2kgtn 294–298、thm:main 329–344——与 `main.tex` 的 `\label` 行逐项对得上。
- **rem:even / rem:odd 不在表内**；正文 main.tex:412–432 两个 remark 各带一个 proof，并在 414/425 行写 `stmt:000402`；附录 main.tex:502–503 明说它们「point to the same entry stmt:000402」。MAPPING 无行、`proof-manuscripts.tex` 无行，与 H finding 000026 的 resolution_note 一致。
- `proof-manuscripts.tex` 5 行：000064#p3→b-proof-000086；000165→f-proof-000008；000171→b-proof-000033；000204→b-proof-000039；000402#p2→b-proof-000109。

### B2 五步追溯（逐份可核）

**A. 主定理现行链（干净，建议上页用这条）**
1. `main.tex:329` `\begin{theorem}[The threshold for $p(G)=3$]\label{thm:main}`；正文 329–344；附录 501 行写 `stmt:000402` + `manuscripts/B/b-proof-000109.md`；MAPPING 第 199 行 `ledger_id="stmt:000402#p2"`, `proof_no=2`, `evidence_path=manuscripts/B/b-proof-000109.md`, `evidence_sha256=a7bddb8f98a24d74a839dd4d6fa7122a3faba439a2c749ff467caa35cf0d5132`。
2. `data/statements.json:27386` 起：`stmt_id=000402`, `status=active`, `proof_no=2`, `proof_sha256=a7bddb8f…`, `manuscript_id=000109`, `manuscripts["2"]="manuscripts/B/b-proof-000109.md"`, `manuscript_sha256["2"]="54067739…"`；`derived_from=["000002","000006","000059","000063","000204"]`；`created_at=2026-12-17T10:16:36`。
3. `manuscripts/B/b-proof-000109.md`：头部「产出者 agent-B-B5」「正文sha a7bddb8f…」「V 签 … 连续=3/3 … 时间=2026-12-17T10:23:58；台账=verifications/000402.jsonl#v-000003」「手稿号=000109」；文件字节 sha `54067739e6101e49977d99ca1e259052300d148fa4521c8f934a0ceb98cbe696`（与 statement 的 manuscript_sha256[2] 一致）。
4. `verifications/000402.jsonl:1–3`：v-000001/2/3 均 `verdict=成立`, `proof_no=2`, `proof_sha256=a7bddb8f…`, `manuscript=manuscripts/B/b-proof-000109.md`, `review_pass=1/2/3`, 同一 `review_call=253ff0cfaff9`, `verifier=agent-V-V-polish-000402`, `reviewer_task_id=t-000297`, `defect_step=null`, `unresolved_errors=0`, findings=0。
5. `out/vsigns/a7bddb8f98a24d74a839dd4d6fa7122a3faba439a2c749ff467caa35cf0d5132.json`：`artifact_path=manuscripts/B/b-proof-000109.md`, `count=3,need=3,streak=3,verdict=成立`, `at=10:23:58`, `ledger=verifications/000402.jsonl#v-000003`。

**B. `thm:2kgtn` 样例（题目点名；按现行 statement 走，但 MAPPING 行是旧的）**
1. `main.tex:294` `\begin{theorem}[$p(G)=3$ when $2k>n$]\label{thm:2kgtn}`（294–298；MAPPING citation_loc [294,298]；ledger_id `stmt:000204`）。
2. `data/statements.json:14838`：`stmt:000204`, active, `proof_no=4`, `proof_sha256=d8082496884ac8bcf21973416511f40ba3539733ce8a055e1b4b44a2351aae77`, `manuscript_id=000039`, `manuscripts["4"]=manuscripts/B/b-proof-000039.md`, `manuscript_sha256["4"]=0d34aac8…`.
3. `manuscripts/B/b-proof-000039.md`：正文sha `d8082496…`；V 签「已签=true；判词=成立；连续=2/2；时间=2026-12-12T14:40:15」；文件 sha `0d34aac8…`。
4. `out/vsigns/d8082496…json`：`artifact_path=b-proof-000039.md`, `streak=2/need=2`, `verdict=成立`, `ledger=verifications/000204.jsonl#v-000006`, passes v-000005 (14:37:57) + v-000006 (14:40:15)，均成立，verifier `source-workspace:my-research-3`。
5. `verifications/000204.jsonl:5–6` 复核同一 sha/稿。**注意**：MAPPING 第 171 行的 `proof_no=1 / evidence_sha=1e704d9e… / v_signature.sha256=1e704d9e…` 是旧的：`out/vsigns/1e704d9e…json` 的 `artifact_path=b-proof-000038.md`（且 v-000002 14:20:54 成立），而 `b-proof-000038.md` 文件 sha `af4f0db4…`；`b-proof-000039.md` 的签从来是 `d8082496…`。因此**不要照 MAPPING 第 171 行做五步追溯**；上页只用「thm:2kgtn→stmt:000204(#p4)→b-proof-000039→d8082496→2/2 签」。`mapping-appendix.tex:27–28` 只写「signed (verdict: holds) / Proof 1 / b-proof-000039」，静态结论碰巧为真（因为 b-proof-000039 另有 d8082496 真签），但 MAPPING JSON 的 proof_no/sha 与 statement 现行 pointer 不一致。

**C. `da9f…` 的 3/3 签（题目点名）**：`out/vsigns/da9f0463…json`：`artifact_path=manuscripts/F/f-proof-000018.md`, `count=3,need=3,streak=3,verdict=成立,at=2026-12-17T02:34:42`；passes = `u-000266/267/268`（`verifications/pending/da9f…jsonl`：`agent-V-V2`、`reviewer_instance_code=t-000132`、同一 `review_call=42c2389705d7`、findings=0）。这是 000402 的 **proof 1**（10:16:37 收进 000402；10:26:01 起 proof_no 切 2），不是 MAPPING 的 thm:main 行。

### B3 论文 10 页结构与「证明—台账」对应

- 文件：`out/package/main.tex` 36,039 B / 517 行，sha `f24375cc…`；`main.pdf` 244,965 B / **10 页**，sha `e4336c78…`，COMPILE-RECEIPT：`pages=10, exit_codes=[0,0], pdf_fresh=true, compiled_at=2026-12-17T15:16:40+08:00`。PyMuPDF 独立读页数 = 10。
- 页分布（PyMuPDF 抽文本）：p1 标题+Abstract；p2 §1 余下 + §2 Definitions（2.1–2.4）；p3 §3 Prop 3.1；p4 Lemma 3.2、Lemma 3.3；p5 Thm 3.4；p6 Thm 3.5；p7 Thm 3.5 结尾 + Remark 3.6/3.7 + §4；p8 §4 结尾 + References + Appendix A 开头；p9 Proof manuscripts + Appendix: Output Mapping 开头；p10 Output Mapping 表。
- 结构行号：Title 18 / Abstract 24–37 / §1 39 / §2 86 / 定义 92–127 / §3 152 / Prop 158–208 / Lem 213–238 / Lem 245–292 / Thm 294–324 / Thm 329–410 / Rem 412–432 / §4 436–466 / thebibliography 468–477 / `\appendix` 479 / Appendix A 480–515；`\input{proof-manuscripts}` 505，`\input{mapping-appendix}` 515。

| 环境 | main.tex | 证明行 / 步数 | 正文/附录台账指针 | MAPPING 行 |
|---|---|---|---|---|
| Proposition 3.1 `prop:lower` | 158–165 | 167–208 / 4 步（168/177/188/204） | :164 `stmt:000064`；附录 :499 | stmt:000064#p3 / b-proof-000086 / 3ab908d7 / 2-of-2 |
| Lemma 3.2 `lem:nbhd` | 213–222 | 224–238 / 3 步（225/228/234） | :221 `stmt:000165`；附录 :499 | stmt:000165 / f-proof-000008 / c09d6aeb / 2-of-2＋Lean |
| Lemma 3.3 `lem:cover` | 245–255 | 257–292 / 5 步（258/265/276/284/289） | :254 `stmt:000171`；附录 :500 | stmt:000171 / b-proof-000033 / 25efa806 / 2-of-2 |
| Theorem 3.4 `thm:2kgtn` | 294–298 | 300–324 / 5 步（301/308/316/319/323） | :297 `stmt:000204`；附录 :500 | stmt:000204 / b-proof-000039 / **见 §C1** |
| Theorem 3.5 `thm:main` | 329–344 | **346–410 / 15 步**（347/348/349/354/359/365/369/372/380/383/394/395/396/400/407；末步结于 409） | :343 `stmt:000402`；附录 :501 写 `stmt:000402`+b-proof-000109 | stmt:000402#p2 / b-proof-000109 / a7bddb8f / 3-of-3 |
| Remark 3.6 `rem:even` | 412–415 | 417–421 / 1 步 | :414 `stmt:000402`；附录 :502–503 | 无行（remark） |
| Remark 3.7 `rem:odd` | 423–426 | 428–432 / 1 步 | :425 `stmt:000402`；附录 :502–503 | 无行（remark） |
| 4 definitions | 92–127 | — | 附录 :497–498 | 4 行，unreviewed |

- thm:main 15 步的分块即正文自述（:347）：「construction (steps 2–6) assumes only 2≤k≤n−1 and nk even；characterisation (steps 7–11) assumes 𝒢(n,k)≠∅ or f(n,k)=3；values of g(n) (steps 12–15) use both」；步骤 (1) 记法约定。正文的 (1)–(15) 与 V 签下的 000402 proof_text 同序；**此处只核了步号与结构，未做逐句对译比对**。
- 附录 A（:482–515）：:482–483「No numerical experiment and no exhaustive search enters any argument of this paper: every proof above is a human-written argument.」；:487–491 仅 Lemma 3.2 带 Lean 记录；:493–503 逐条列 stmt 号；:507–509 三条 references 对应 lit 000000–000002；:511–515 指 MAPPING.json。

### B4 MAINPROOF-TBC / Lean / 穷举 000166

- **MAINPROOF-TBC = 0**：现行 `main.tex` 及 `out/package/*.tex|*.json|*.md` 内 `MAINPROOF` 命中 0。它曾是 G 的逐步插入锚：`sessions/2026-12-17-perfect.jsonl` 9 行含该串（首 105、末 145）。第 **145** 行的 `fs.edit`：`old_string="% MAINPROOF-TBC"`，`new_string` 为第 (13)(14)(15) 步且**不含**占位符——这就是清零那一步（14:16:12，task t-000307）。第 105–145 行逐块拼成 15 步。
- **Lean 3.2（stmt:000165）**（`data/experiments.json` exp:500000 行；`data/statements.json:11708`）：`method=formal`、`result=supports`、`exit_code=0`、`runtime_sec=2.047`；`code_path=code/formal/formal-000002.lean`，`code_hash=9d8723263e282c8d2328cbba68c4b89c5fdf599b096b8ccc3e8690f15f272ad9`（10,892 B / 270 行；**0 个 import、0 个 sorry**；theorem 声明 `lemma_3_2`）；`observations.verifier_status="verified"`, `tri_state="verified"`, `lean_version="4.7.0"`；`verifier_output` 有 6 条 unused-variable warning，无 error，末行「'lemma_3_2' depends on axioms: [propext, Classical.choice, Quot.sound]」。`notes` 自述「覆盖 steps_mapped=3/3，sorry_lines=[]」，并记「补了一条原文隐含假设：(ii) 的两顶点 u≠v（K4 反例）」。
  - exp 创建 `2026-12-16T07:53:02`，owner t-000164 / L1。
  - MAPPING 的 lem:nbhd 行同时挂 `lean_file=code/formal/formal-000002.lean`, `lean_target=lemma_3_2`；论文正文只披露「Lemma 3.2 has in addition been verified by a machine proof checker (Lean 4)」，未夸大为「全文形式化」。
- **穷举 000166**（`data/statements.json:11845`）：theorem、active、`proof_no=1`、`proof_sha256=d13f6c6d…`、`manuscript=E/e-proof-000029.md`、V 签 v-000001 成立（`verifications/000166.jsonl` 11:54:22）；`bits.evidence.numeric.experiment_id="000092"`。exp:000092：`result=supports`, exit 0, 1.203 s, code `code/exp/exp-000125.py`；`observations`：`iso_classes_enumerated=21`, `connected=21`, `connected_and_bridgeless=21`, `decided_p3=21`, `decided_not_p3=0`, `undecided=0`；外部对照 `connected_cubic_found=19=expected`；runtime 1.203s。
  - **但 000166 不进论文**：main.tex 对 `000166`/`10-vertex`/`10 vertices`/`enumeration` 均 0 命中；附录 :482–483 明说无论文数值/穷举。故上页只能把它当「另有 V 签的穷举结论」，不能当 thm:main 的证据；论文自己的机器证据只有 Lemma 3.2 的 Lean。

### B5 引用自包含（literature ↔ \cite ↔ \bibitem）

- `data/literature.json` = **21 行（lit:000000–000020）**：`processed=True` 21/21；`download.status=ok` 21/21；有 DOI 20 行（仅 lit:000013 无 DOI）；**authors=[] 21/21**；type J 17 / EB 4。`out/package/LIT.md:4`（框架渲染）「共 21 行；其中落盘哈希 21 行、有 DOI 20 行」。
- `main.tex` 引用面：`\cite` **3 次**（:58 `ctf`、:59 `orientk`、:60 `counttri`）；`\bibitem` **3 次**（:469 `ctf`、:472 `orientk`、:475 `counttri`）；`\begin{thebibliography}` :468–477；**3 个 cite key = 3 个 bibitem key，全部有正文引用（无 uncited、无 missing）**。
- 键↔ledger 对应（由 main.tex:507–509 的显式声明 + 标题/年份/DOI 三元组逐项相等核过；盘上 literature 行不存 cite key 字段）：

| cite key | \bibitem 内容（main.tex:469–476） | lit | literature 字段 |
|---|---|---|---|
| `ctf` | Cyclic Triangle Factors in Regular Tournaments, 2019, DOI 10.37236/7759 | 000000（literature.json:5） | title/year 2019/doi 10.37236/7759 全等 |
| `orientk` | Orientations Making $k$-Cycles Cyclic, 2016, DOI 10.1007/s00373-016-1715-x | 000001（:41） | 2016 / 10.1007/s00373-016-1715-x 全等 |
| `counttri` | Counting Triangles in Regular Graphs, 2024, DOI 10.1002/jgt.23156 | 000002（:77） | 2024 / 10.1002/jgt.23156 全等 |

- 外部未登记引用：`main.tex` 扫描 `\url`=0、`http(s)://`=0、`\includegraphics`=0、`arxiv`=0；`\input` 只 2 个本地文件（`proof-manuscripts`、`mapping-appendix`）；除 thebibliography 外无其他参考文献入口。**结论：没有外部未登记引用。**
- 反向：21 条 literature 中只有 3 条被论文引用；其余 18 条只在 LIT.md/台账，不进参考文献。**盘上没有任何要求 21 条都必须被引用**；但 PPT 若写「21 条文献全部进了论文」是错的，应写「台账 21 条，论文自包含引用 3 条（键 3=3，DOI 全对上）」。
- 附录 A :507–509 主动披露 authors 缺失：「Their author metadata is absent from those entries, so the bibliography gives title, year and DOI only.」与 literature 的 `authors=[]` 一致。

### B6 依赖链（C 的 proof_chain / dependencies 94 条）

- `data/dependencies.json` **94 行**：kind = definition 72 / theorem 11 / lemma 9 / proposition 2；**status 全 `closed`（94/94）**；`source_stmt_id` 94/94 非空；`source_lit_id`/`source_experiment_id` 全空（依赖只连命题，不连文献/实验）；所有 `used_by` 都能在 statements 找到。高入度：stmt:000402 5、stmt:000064 5、stmt:000204 5、stmt:000171 4。
- 直接依赖（`dependencies`）：000402→{000059,000002,000006,000204,000063}（dep 000089–93，10:16:36 建）；000063→{000002,000006,000013,000049,000061}；000204→{000002,000006,000035,000059,000165,000171}；000171→{000002,000006,000059,000165}；000165→{000059}。
- C 的 proof_chain 报告：`data/analysis_reports.json` 9 份（000000–000008，00:05–00:11，**早于 000402 的 10:16 建行**）。`manuscripts/C/c-analysis-000008.md` / `analysis_reports` payload：
  - 「7 条承重命题里 **6 条的链走到根**（000368/000064/000165/000171/000204/000399），**000400 的唯一候选路径断在 stmt:000061**（dep 000033 自环）」；当时 dependencies 87 行全 closed。
  - 主链：`000368→000204→000171→000165→000059`（4 跳；报告 000000，closed=是）；000204 组 1/3/4 均 reached（报告 000006，3 跳）；000165 1 跳；000171 2 跳。
  - **当前仍是同一自环**：`data/dependencies.json:731` dep 000033：`used_by=stmt:000061, source_stmt_id=000061`（quote 是「记号与约定…」而 000061 是「真值表冒烟」，C 判为抽取错配）；dep 000034（:753）000063→000061。`000402` 的闭包含 000061（路径 000402→000063→000061），**因此「000402 的 proof_chain 已到根」盘上没有报告支持**：C 没在 000402 建行后重跑。能说的是：000204 以上那截「上界脊」干净；含 000063 的下界支在登记图里撞 000061 自环。属**登记缺陷**（与数学无关）。
  - C 的文献闭包（只对 000165/000171 读到，其余 5 条在其报告里标「截断未核到」，报告 §8）：000165 ← lit:000002（经 000059 引）；000171 ← lit:000000（经 000006/000002）+ lit:000002（经 000059）。**这是「引理依赖链也接回文献」的正面读数，但只覆盖两条，不能扩大到全表。**
  - **登记空缺**：000064 的现行 proof 是 #3（b-proof-000086），但 dependencies 里只有 `stmt:000064`（p1，5 行）与 `stmt:000064#p2`（p2，3 行），**无 #p3 行**；b-proof-000086 的 `## 依赖` 是空表（稿面自述「正文里一条 stmt: 引用都没有」）。这说明 94 行 dependencies 不等于「现行每份 proof 的依赖」。

---

## C. 仍未闭合 / 不能写成「全部对齐」的读数（均为盘上可复算）

1. **MAPPING `thm:2kgtn` 行错配（最重要）**：`MAPPING.json:171` 起 `proof_no=1, evidence_path=b-proof-000039.md, evidence_sha256=1e704d9e…, evidence_file_sha256=0d34aac8…, v_signature.sha256=1e704d9e…`。`out/vsigns/1e704d9e…json` 的 `artifact_path=b-proof-000038.md`（passes 亦为 000038），而 statement 000204 现行 `proof_no=4, proof_sha=d8082496…, manuscript=000039`（`data/statements.json:14838`）。验 `b-proof-000039.md` 文件 sha=`0d34aac8…`；`out/vsigns/d8082496…json` 是它自己的 2/2 成立签。**错配只在 MAPPING JSON 的 proof_no / evidence_sha / v_signature 三格；附录渲染的 File=000039 与 `signed` 静态读法仍为真**（因为 000039 另有 d8082496 真签）。28 条 findings 中没有一条点 000204 行的 proof_no/sha 错配（检索 `1e704d9e`/`d8082496` 在 findings、H ledger、review.md 均 0 命中；000204 只出现在内部编号/括注类 finding 的正文里；H ledger 本身不存 finding 明细）。**PPT 若引用 MAPPING 的「逐行 sha 对得上」需避开 thm:2kgtn 行，或用现行 statement 的 #p4/d8082496。**
2. **lem:nbhd 的 vsign artifact 是另一份稿**：MAPPING 的 `evidence_path=F/f-proof-000008.md`、`evidence_sha256=c09d6aeb…`，与 statement 000165（proof_no 1 / c09d6aeb / f-proof-000008）完全一致；`out/vsigns/c09d6aeb…json` 的 `artifact_path` 却写 `B/b-proof-000032.md`（同正文 sha），`ledger=verifications/000165.jsonl#v-000002`（11:45:23）。F 稿自己的两转签在 `verifications/pending/c09d6aeb….jsonl#u-000161/162`（11:32:49/11:33:12，manuscript=f-proof-000008，成立）。同一 proof_sha 挂在两份稿上，vsign 侧只显示 b-proof-000032。**「已签/成立」结论成立，但 artifact 路径不可拿来当「F 稿 × 该 vsign 文件」的一一对应。**
3. **documents.sections 旧读数**：`data/documents.json` sections 仍是「Proposition cor:lower」「Theorem thm:even and Theorem thm:odd」（旧 label/旧环境），与现行 main.tex（`prop:lower`、`rem:even/rem:odd`）不一致；H 000021 判 wontfix，H 000026 的 resolution_note 也明说「残留一处：documents.sections[1].body 里仍写 Theorem thm:even… G 侧无改 sections 的写口」。documents.claims 已改对（claim-5/6/7 都指 000402；claim-5 kind=定理，claim-6/7 kind=注）。**上页引 claims 可以，引 sections 会踩旧词。**
4. **摘要 f=0 vs 正文 defined only when**：`main.tex:29` 摘要写 `f(n,k)=max{…} (with f(n,k)=0 when G(n,k)=∅)`；但 `:118` 定义写 `defined when G(n,k)≠∅`，`:129–133` 又说「f(n,k) is defined only when G(n,k)≠∅; every occurrence of f(n,k) in a statement of this paper is guarded by that hypothesis」。`:338–339` 的 (ii) 确已 guard。**定理本身不依赖 f(空类) 的约定，故不是数学缺口；但同一稿对 f 的空类约定并存两种写法**，28 条 finding 中无一条点名此句（000007 是旧版本把 f=0 当修补；后来 000402 改成 guard 写法，摘要那半句留下）。这是读稿可见的 residual，不是我的推断。
5. **H 第 29 轮 G10 仍 rejected**：见 §A4；8 条 finding `line` 为 null（000008/10/13/14/17/18/21/27）。documents 仍是 28 轮 accepted；两者是不同事。
6. **C 依赖自环 + 000402 无新 proof_chain 报告**（§B6）；000064 的 #p3 无 dependencies 行；000204 `proofs` 只列 #3/#4。
7. **000027（wontfix）计数 7≠0**：正文仍 7 处 `stmt:`（164/221/254/297/343/414/425）；H 接受，M 裁定。PPT 若说「正文零内部编号」是错的。
8. **形式化 / 陈述的 u≠v 差异**：Lean notes 说补了 `(ii)` 的 `u≠v`（K4 边界）；论文和 statements 000165 现文写「any two non-adjacent vertices u,v」，未写 distinct。是否算缺口取决于「two vertices」是否默认互异；H/V 未记为 finding。**不应当作已核实的缺陷，仅列为读法风险。**

---

## D. 可上页的 12 条短引文 / 数字 / 对照（每条注来源）

1. **V 翻案**：同一 sha `cc3e810b…`，`v-000010` 01:49:53「成立」→ `v-000011` 01:51:09「有毛病」（`defect_step=11, unresolved_errors=1, defect_scope=statement`）。—— `verifications/000368.jsonl:10–11`；`h-review-ledger` 不涉及。
2. **V 原话（定义缺口）**：「命题只约定 f(n,k)=max{…}（当 𝒢(n,k)≠∅），却没有为 𝒢(n,k)=∅ 约定 f 的值……例如 n=5,k=3……𝒢(5,3)=∅，此时句子中的 f(5,3)=3 未定义。……这是改命题而非改某一步推导。」—— `verifications/000368.jsonl:11` `findings[0].detail` / `why`。
3. **撤回**：`000368` `status=abandoned`，`abandon_kind=math_error`，`defect_ref=verifications/000368.jsonl#v-000011`，`abandon_basis` 复述 n=5,k=3 无定义；07:34:00。—— `data/statements.json:25443`（`quote_reason` 内嵌 JSON）；events seq 11286。
4. **业主指令（先降级）**：「把 Theorem thm:main 以及依赖它的结论（Theorem thm:even、Theorem thm:odd）从论文的『已证定理』中撤下 —— 降为 conjecture / 明确写成未证」；「保留证据链干净、有真签/可机核的结论……不确定的一律降级不许留结论」。—— 用户插话 i-000003 @06:21:43；全文 `out/secretary/M-t-000001.jsonl:121`（`after/task`）；events seq 10292。
5. **G 执行降级**：「方案A：thm:main / thm:even / thm:odd 已从正文撤下、改印为 conjecture（无证明）」@06:55:23；claims 5/6/7 改「以猜想形式提出、本稿未建立」@06:55:52。—— `data/events.jsonl` seq 10581、10592（documents 表）。
6. **H 独立复述同一缺口**：000007（r6, error, fixed）：「……这些 k 上记号未定义、等价式无真值；V 对 stmt:000368 的最新签 v-000011 判『有毛病』并指同一点」；H 自述「不判数学对错，只判记号在量化范围内没有定义这一表述缺口」。—— `data/review_findings.json:152`。
7. **恢复凭证**：`000402` 建行 10:16:36；proof 1 `f-proof-000018` `da9f…` 3/3（V2，02:34:42）；proof 2 `b-proof-000109` `a7bddb8f…` 3/3（V-polish，10:23:58）；现行 `proof_no=2`；MAPPING thm:main `stmt:000402#p2 → b-proof-000109 → a7bddb8f…`。—— statements.json:27386；verifications/000402.jsonl:1–3；MAPPING.json:199；out/vsigns/a7bddb8f….json。
8. **H 28 轮体量**：43 条 ledger、28 轮、16 个不同 paper sha、有毛病 20 轮 / 成立 7 轮 / 无裁决 1 轮；findings 28（15 error, 12 warning, 1 info；21 fixed, 5 wontfix, 2 superseded, 0 open）。—— `out/report/h-review-ledger.jsonl`（43 行）；`data/review_findings.json`。
9. **H 的放行条件（28 轮）**：round 27 两条 warning：000026「remark 环境 label 前缀却是 thm:、正文 4 处称 Corollary」→ fixed；000027「正文内部台账编号 7 处……7 ≠ 0」→ wontfix；round 28 `成立` @15:32:41；`documents`：accepted/28/成立/`f24375cc…` = 现行 main.tex sha。另：15:39 第 29 轮 G10 复检 `rejected`（8 条 finding 无 line），不改 documents。—— ledger:40–43；documents.json:121–126；000000-review.md:1–7。
10. **旧 P6 漏记对照**：P6 accepted / `review_rounds=10` / paper sha `47b66911…`；旧论文 :317 `If 2≤k≤n−1, then f(n,k)=3 iff k>n/2 and G(n,k)≠∅` 与 :119 `defined when G(n,k)≠∅`；旧 000368 与新继承文本逐字相同（`c883615c…`）；旧 findings 18 条无「未定义/空集」；旧 V v-000006/7 成立。—— P6 `data/documents.json:151–156`、`out/package/main.tex:119,317`、`data/statements.json:25286`、`out/report/h-review-ledger.jsonl:13`、`verifications/000368.jsonl:6–7`。
11. **逻辑链/自包含**：MAPPING 10 行（4 def + 5 定理类 + 1 exp）；`\cite` 3 = `\bibitem` 3 = lit 000000/1/2（标题/年/DOI 全等）；literature 21 条全部 processed、20 条有 DOI、只有 3 条进参考文献；无 URL / 外链 / 未登记引用；附录 A 逐条列 stmt。—— MAPPING.json；main.tex:58–60,468–477,497–509；data/literature.json:5/41/77；LIT.md。
12. **机器证据的边界**：Lean 4.7.0 跑 `lemma_3_2`（stmt:000165）exit 0、`verified`、2.047 s、270 行、0 import、0 sorry、axioms `[propext, Classical.choice, Quot.sound]`；仅 Lemma 3.2 有机核，正文 :488–491 明说「No other statement…machine-checked」；另有 V 签穷举 000166（21/21 同构类 p(G)=3，exp:000092，exit 0，1.203 s），但 **不进论文**（main.tex 无 000166/10-vertex；附录 :482「No numerical experiment and no exhaustive search enters any argument」）。—— experiments.json exp:500000/000092；statements.json:11708,11845；main.tex:482–491。

---

## E. 复算入口（最短路径）

- 现稿 hash：`Get-FileHash out/package/main.tex -Algorithm SHA256` → `f24375cc…`；`COMPILE-RECEIPT.json:2–13`（tex_sha256/pages=10/exit_codes/pdf_sha）。
- V 关键行：`Get-Content verifications/000368.jsonl | Select-Object -Index 9,10`（v-000010/11）；`verifications/000402.jsonl`（3 行）；`out/vsigns/{da9f…,a7bddb8f…}.json`。
- 撤回：`data/statements.json` 搜 `"stmt_id": "000368"`（:25443），看 `status` 与 `quote_reason`；事件 `data/events.jsonl` seq 11286。
- H：`out/report/h-review-ledger.jsonl` 全 43 行；`data/review_findings.json`（28 行）；`data/documents.json:121–126`。
- MAPPING：`out/package/MAPPING.json`（10 行，thm:2kgtn :171、thm:main :199）；`out/package/mapping-appendix.tex`（10 MAPPING-ROW + :27–30 为 thm:2kgtn/thm:main）；`proof-manuscripts.tex`（5 行）。
- 旧轮：P6 的 `data/documents.json:151–156`、`out/report/h-review-ledger.jsonl`（13 行）、`out/package/main.tex:119,317`、`data/statements.json:25286`。
- 不要用 `D:\Incubator\demo\my-research-6` 作旧轮证据（=P7 的导出；main.tex/documents 逐字节相等）。
