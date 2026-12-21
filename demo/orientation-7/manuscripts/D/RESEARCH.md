# 四种极值刻画：缺口盘点与攻坚推进（RESEARCH）

> 本轮（2026-12-21，D / t-000127，上级 M）· 来源：手稿 000003（缺口盘点）与 000004（有稿无签）。
> 读数：statements=34、experiments=24、research_questions=0→2、attack_plans=0→2。

## 1. 成果概述

- **立题两条**：`research_questions` 000000（四种极值对每个 n 是否都被在册命题唯一确定或显式取空值）与 000001（T_强 与 K_min^强 跨极值关系 ＋ n≥15 覆盖 ＋ 定义域闭合）。均 `status=open`、`waiting_request_ids=[]`。
- **缺口盘点**：对照 stmt:000023 / 000027 / 000024 / 000012＋000025 / 000026 与 24 条 experiments 逐条清点，见 §2 与 §3 —— 五条极值命题 `grade` 全为 `pre_theorem`（V 签在盘），24 条 experiments 无一条构成定理级证据；**未闭合的主缺口是**：n∈{1,2} 的定义域闭合（强侧 stmt:000033 / 000035 只写到 n≥3）；3∤n 时 T_强(n)=n−1 的空真退化（(a) 量大词域为空）；以及 T_强 与 K_min^强 的跨极值关系无任何命题落行。
- **攻坚**：派 F（t-000133）落成 `attack_plans` **000001**（problem_key=`strong-extremes-degeneracy-cross`，5 轮，status=attacking，3 个子目标全带 `testable`）。其中 s1 已产出证明稿 `manuscripts/F/f-proof-000017.md`（正文 sha `63de903a…`）并被 V 判「成立」（u-000169 / u-000170，零 finding），现算等级 `pre_theorem`；B 已收录为 **stmt:000062**「强三角定向阈值 T_强 与强最小度 K_min^强 的比较定理」。
- **副线闭环**：手稿 000004 点名的有稿无签 `manuscripts/F/f-proof-000011.md` 已由 F 侧按 v-000004 两条缺陷改净（去掉不存在的 (A)(B) 编号、去掉重复自引 stmt:000020，改引在册概念 stmt:000028 / stmt:000029），拿到干净 V 签「成立」u-000172，见交接手稿 000011（F→D）。
- **经验**：（i）plan 000001 的 s1 显示 blocked，理由不是数学难，而是「这一份已拿签、只读，要改须开 B 的优化副本」——**已签产物只读，另一条路是另立新命题**，不是改旧稿；（ii）对本项目自有成果做缺口判定时，`D.assess` 的关键词命中口径（关系/概念表）天然为 0（这些成果不在文献关系里），这一读数**不能**读成「这个题目没有证据」，只能读成「需要的是 F 的证明与 E 的数值，不是文献检索」。

## 2. 定义与已知

- **概念行**（`grade=not_applicable`，概念不需签）：stmt:000028 K_3-因子、stmt:000029 全局三角定向、stmt:000030 弱三角定向、stmt:000031 可行度集 K_n={k∈Z : 2≤k≤n−1 且 nk 偶}、stmt:000032 k_min、stmt:000033 T_强(n)、stmt:000034 T_弱(n)、stmt:000035 K_min^强(n)、stmt:000036 K_min^弱(n)。
- **在册极值命题**（均 `status=active`、`grade=pre_theorem`）：
  - T_强：stmt:000023（3∤n 支，给 T_强(n)=n−1）、stmt:000027（3|n 支，给 T_强(n)=max{k∈K_n : k<2n/3}，n≡0 mod 6 为 2n/3−1、n≡3 mod 6 为 2n/3−2；n=3 取空值）。
  - T_弱：stmt:000024（n≥4 时 T_弱(n)=max{k∈K_n : k≤n/2} = n/2（n 偶）、(n−1)/2（n≡1 mod 4）、(n−3)/2（n≡3 mod 4）；n=3 与 n≤2 空值），由 stmt:000016（k>n/2 ⇒ 弱三角定向存在）与 stmt:000017（k≤n/2 ⇒ 存在图使每一定向漏点）夹出。
  - K_min^强：stmt:000012 ＋ stmt:000025（3|n 时等于 k_min(n)：n=3 为 2、n≡0 mod 6 为 3、n≡3 mod 6 为 4；3∤n 时 S(n)=∅ ⇒ 取空值）。
  - K_min^弱：stmt:000026（n=3 为 2、n≥4 偶为 3、n≥5 奇为 4、n≤2 空值）。
- **支撑命题**：stmt:000000（对一切有限简单图，全局三角定向 ⇔ K_3-因子）、stmt:000001（k<2n/3 存在无 K_3-因子的连通无桥 k-正则图）、stmt:000013（δ(G)≥2n/3 ⇒ K_3-因子）、stmt:000020（每顶点恰落在一个有向 3-圈 ⇒ K_3-因子）。

## 3. 已确定的结论（目录行）

| # | 结论（一句话） | evidence_kind | evidence_path | evidence_sha256 | v_signature |
|---|---|---|---|---|---|
| C1 | 对 n≥6 且 3\|n：T_强(n) ≥ K_min^强(n)，等号成立当且仅当 n∈{6,9}（stmt:000062） | proof | `manuscripts/F/f-proof-000017.md` | `b73808bfe338bf751003a3e8463776610eea2a0f85c6932bec0b817172b85746` | `{"verdict":"成立","sha256":"63de903aced3806dfcdaed67a63789f98cf05aeb4f28fc94b214d7a6c0103e6a"}`（verifications/pending/63de….jsonl#u-000170，本轮逐字读过） |
| C2 | 3∤n 时对一切 n≥3，T_强(n)=n−1（(a) 空真成立），且修正 (a′) 下取空值（stmt:000023） | proof | `manuscripts/F/f-proof-000012.md` | `776f93581b0f81a368b79a5a462e0b32d9ef2b87c98767d62b01074d62f3c271` | `{"verdict":"成立","sha256":"88aeea0b4b2e57124c6e78362162c914545491645b5e27a95a4387e58b6cbe6e"}`（basis verifications/pending/88ae….jsonl#u-000113；判词本轮未逐字重读，grade 现算 pre_theorem） |
| C3 | 3\|n 时 T_强(n)=max{k∈K_n : k<2n/3}，n=3 取空值（stmt:000027） | proof | `manuscripts/B/b-proof-000066.md` | `0ca8ce9c61c760a6268fd55e857f30f35ea3ed408b710608da29f153e5d8aaae`（file_sha） | `{"verdict":"成立","sha256":"d44758d22a77d5f0e8b04f67ba8b49ad93fbe66f8c073b55f51d3353c9c3a30a"}`（submission_reading sign_sha，signed=true、via=ingested_to_ledger，body_sha `c9f6c47c…`） |
| C4 | n≥4 时 T_弱(n)=max{k∈K_n : k≤n/2}（分 n 偶 / n≡1 / n≡3 mod 4），n=3 与 n≤2 空值（stmt:000024） | proof | `manuscripts/F/f-proof-000013.md` | `3286e1f97cd0339aa49ae2062025d9c49f1dc05b5f30edade5eb8404e555ea98` | `{"basis":"verifications/000013.jsonl"}`（该档在盘；判词 sha 本轮未逐字重读，grade 现算 pre_theorem） |
| C5 | 3\|n 时 K_min^强(n)=k_min(n)∈{2,3,4}，3∤n 时取空值（stmt:000025＋stmt:000012） | proof | `manuscripts/F/f-proof-000014.md` | `f17d557c0dc6cd0dff37ff539153941957dc9e4a6aaefef44ef005a686c34ae8` | `{"basis":"verifications/000014.jsonl"}`（同上，判词未逐字重读） |
| C6 | K_min^弱(n)：n=3 → 2、n≥4 偶 → 3、n≥5 奇 → 4、n≤2 空值（stmt:000026） | proof | `manuscripts/F/f-proof-000015.md` | `146c2a446462d9f3b114de4547a34efeb3d080cd2f0300b9b8e4b870f92d4655` | `{"basis":"verifications/000015.jsonl"}`（同上，判词未逐字重读） |

**未闭合格（本轮判定为「未闭合」）**：
- (U1) n<3 时 T_强(n) 与 K_min^强(n)：stmt:000033 / 000035 的定义域只写 n≥3，无一条命题明写 n∈{1,2} 取空值；对照 T_弱 / K_min^弱 在 stmt:000024(3) / stmt:000026(4) 已明写 —— **定义域闭合不一致**。
- (U2) 3∤n 时 T_强(n)=n−1 是空真支（(a) 的无 k>t 可用），它不含障碍信息；stmt:000023(5) 已给修正版取空值，但没有一条独立命题把「退化支」写成一句。
- (U3) T_强 与 K_min^强 的跨极值关系在 C1（本轮 F 产物 stmt:000062）落行之前**零落行**；现已由 C1 补上 n≥6 且 3|n 一支。
- (U4) n≥15 的常规 (n,k) 在 24 条 experiments 中零覆盖（只有 H2(15,·) 构造族 exp:000010–000013）。

**experiments 24 条的性质分档**（本轮逐条读 `experiment_id / claim_key / method / result / evidence_kind`）：
- `result=supports` 且有 `evidence_kind=proof` 的：exp:000001、000005、000006、000014、000016、000019 —— 数值/穷举支撑，**不是**定理级证据（等级由五元位现算，不由 experiment 行给）。
- `result=refutes` 的：exp:000003、000004、000007、000010、000011、000012、000020、000022、000023 —— 都是反例行，不构成对极值命题的背书。
- `result=inconclusive` 的：exp:000000、000015。
- 其余为 `cross_check / numeric` 支撑行（exp:000002、000008、000009、000013、000017、000018、000021）与重建核查行 exp:000017。

## 4. 尝试与失败

- **F#2（t-000134）送 f-proof-000011 送 V 被拒**：`manuscript_not_mine`（写稿实例是 F1 / t-000130）；`adopt_claim` 被拒 `adopt_held_by_live_owner`（F1 在飞）。**处置**：不改走别的路，活主 F1 自行改净后送 V 拿签 —— 目标已达成；这一档属**结构性**（归属闸），不是数学问题。
- **F#1（t-000133）被 conductor 叫停**：`.agentflow-stop`，`by=conductor`、`reason=义务 t-000178 已凭盘上证据收口 ⇒ 旧修复/重送链停手`。**后果**：plan 000001 停在 5 轮 —— s1 已出稿拿签（C1），s2 停在 in_progress、s3 仍 todo ⇒ **本轮该方向只推进了一步，尚未做完**（如实记，不写成做完了）。
- **s1 的 blocked 属结构性**：`blocked_reason`=「这一份已拿签（签 sha=63de903a…），只读；要改就开 B 的优化副本（B.open_polish_copy → 新 B 号稿 → 重新送 V）」。—— 结论：**已签产物不可改，要换表述就另立新命题**。
- **F 步数报告**：F 第 1 次报告已用 30 步（阈值 30，不是上限）。

## 5. 例子与反例

- 支撑 stmt:000027(3) 的具体反例：`K_{3,3}` —— 6 顶点简单、连通、2-边连通 3-正则图，无三角形、无 K_3-因子，从而无强三角定向（故 t=2 在 k=3 处违反 (a)）；出处 stmt:000027 的 (3)。
- experiments 端反例族：`H1(12,7)` 构造（exp:000008、exp:000007 `refutes`）；`H2(15,8)` 无 K_3-因子（exp:000010 `refutes`）；`H2(15,9)` 成员不存在（exp:000011 `refutes`）；`H2(15,8)` 并非每个成员含 K_3-因子（exp:000012 `refutes`）；`n=6,k=3,4,5` 强三角定向全称反例（exp:000020 `refutes`）；`n=9,k=4` / `n=12,k=7` 全称 K_3-因子反例（exp:000022、exp:000023 `refutes`）。
- **例子落点纪律**：以上例子来自 experiments 行与 stmt:000027 正文，未自行编造例子；若要 F 造的例子入册，由 F 写成命题—证明格式。

## 6. 未解问题

- `research_questions` **000000**（status=open）：四种极值对每个 n 是否都被在册命题唯一确定或显式取空值 —— 待判格 (i) n∈{1,2}、(ii) 3∤n 退化支、(iii) T_强 vs K_min^强 关系。本轮已闭合 (iii) 的 n≥6 且 3|n 一支（C1），(i)(ii) 未闭合。
- `research_questions` **000001**（status=open）：跨极值关系与 n≥15 覆盖。`D.assess` 读数：`sufficient=false`、`insufficient=true`、`a_no_keyword_hit`（40 个关键词在 0 条关系里命中 0）、`b_low_degree_unverified`（度数 0 < 阈值 2，0 条 quote_verified 关系）。**这一读数要按口径读**：它判的是「文献/关系表里的证据」，而本题的证据是**自有命题与实验**（不进文献关系），所以它**不等于**「这题没证据」，也不构成向 A 提检索请求的理由。
- 因此 `waiting_request_ids` 保持为空、两条问题保持 `open`（状态与现场一致：已立题、未收口）；不硬造一条检索请求去填等待集。

## 7. 下一步

1. **续攻 plan 000001 的 s3**（n∈{1,2} 定义域闭合）：把 `K_n=∅`（n=1,2）求值写成一条独立命题并送 V 签 — 这是本轮未做完、最便宜的一格。
2. **续攻 s2**（3∤n 的退化支）：把「(a) 真空成立 ⇒ T_强(n)=n−1 不含障碍信息」独立立成命题；引用 stmt:000023(5) 与 stmt:000025(3)。
3. **n≥15 的常规 (n,k) 覆盖**：交 E 做数值实验（`exp:000010–000013` 只覆盖 H2(15,·) 构造族）；这是 U4 的可判路线。
4. **泛化搜索（交 A）**：对「正则图 K_3-因子阈值 2n/3」做推广 / 类比 / 特例三档检索 —— 这是目前在册地图上的空白，不是本题自有成果；A 的检索请求待下趟单独立行（本轮未提，理由见 §6）。
5. **不要改批已签稿**：stmt:000062 / 000023 / 000027 等均已签，要改只能另立新命题或走 B 的优化副本。
