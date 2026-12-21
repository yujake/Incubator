# D 初步研究报告

- 生成时间：2026-12-21T18:54:26+08:00
- 智能体：`agent-D-d-gap`；问题总数：2
- 产出者：t-000127
- 稿号：000000（族 d-research）
- 置信度分布：（本轮尚未形成任何结论）（**低就是低，不因篇幅或措辞调整**；括号内为受控词表取值）
- 溯源模式：外部 trace_tools

## 0. 阅读须知

1. 每条问题都带**代号溯源**（`origin` + 概念/关系代号）：任何一句结论都能回到
   关系表里对应的 `quote` 去核对，这是「完全引用参考文献」要求的延续。
2. 置信度由**可核实的证据量**算出（通过引文校验的条数、度数、矛盾对数），
   LLM 只能调低、不能调高。
3. 「知识不足」由三条可核实判据触发（关键词零命中 / 度数低且无可核验引文 / 表述互相矛盾），
   不使用「感觉不够」这类无法反驳的判据。
4. 每个问题都列出**对 C 的按需查询**（I1）：查了就写拿到什么，没查到就写无 C 侧证据，并且那一节的结论不作确定语气。
5. 矛盾驱动的问题（I2）走**裁决闭环**：追问有轮数上限与全局配额，用尽即标 `persistent`（交人复核），不会无限追问。

## 1. 问题台账总览

| 状态 | 数量 |
|---|---|
| open | 2 |

| 问题 | 类型 | 优先级 | 状态 | 来源（代号溯源） | 等待中的请求 |
|---|---|---|---|---|---|
| 000000 | gap | high | open | `agent-D-d-gap` | - |
| 000001 | gap | high | open | `agent-D-d-gap` | - |

## 2. 逐个问题

### 000000. 对每个整数 n≥1，四种极值 T_强(n)、T_弱(n)、K_min^强(n)、K_min^弱(n)（定义见 stmt:000033–000036）是否都已被在册命题（stmt:000023、000027、000024、000012+000025、000026）唯一确定或显式取空值？判定口径：对给定 (n, 极值)，若存在一条以该 n 为前提、给出唯一取值或显式取空值的在册命题，则该格记「闭合」，否则记「未闭合」。待判的具体格：(i) n∈{1,2} 时四个极值取空值；(ii) 3∤n 时 T_强(n)=n−1 的退化支（(a) 空洞成立）；(iii) 3|n 时 T_强(n) 与 K_min^强(n) 之间是否存在闭式关系。

- **优先级**：high；**状态**：open
- **结论置信度**：**低（low）**
- **代号溯源**：`origin=agent-D-d-gap`；
  相关概念 `-`；相关关系 `-`

**为什么值得研究（引用 C 的证据）**

- C 的证据：来源 `agent-D-d-gap`（无法解析出报告号）

**现有证据（L1/L2 逐字引用 + 代号链）**

- 本问题本轮**未进入研究步骤**（状态 open）；此处证据为报告期补取的溯源结果：trace_mode=external，L1/L2 均为空。

**C 侧按需查询（I1）**

- 本轮**未对 C 发起按需查询**（该问题未进入研究/评估步骤，`evidence.c_queries` 为空）⇒ 本节无 C 侧证据：下面的判断未经 C 的图查询核对。

**缺口与已提交的查询**

- 尚未提交查询请求（证据已足够，或受预算限制；详见审计一节）。

**初步分析**

（本轮未运行到研究步骤：该问题未进入 `researching`，因此没有分析。上一节给出的是报告期补取的溯源证据，不是研究结论。）

**结论与置信度**

**本轮未形成结论**：该问题还没进入研究步骤（无 `research()` 记录），因此不给出置信度 —— 没有可评估的证据时，任何档位都是编出来的。

**后续建议**

- （无）

<details><summary>研究笔记（原始记录）</summary>

```
来源：M 派活（手稿 000003）。前置读数：research_questions=0、attack_plans=0、statements=34（五条极值命题 grade 均为 pre_theorem）、experiments=24。
[2026-12-21T18:42:08+08:00] 第 1 轮缺口盘点（D，来源：M 派活手稿 000003；读数 statements=34 / experiments=24 / research_questions=0→1 / attack_plans=0）。逐条对照五条极值命题（grade 全为 pre_theorem，evidence_kind 历史列为 heuristic）：(A) stmt:000023「强三角定向与无桥 k-正则图的阈值定理」T_强 3∤n 支：已签（V 签 basis verifications/pending/88aeea0b4b2e57124c6e78362162c914545491645b5e27a95a4387e58b6cbe6e.jsonl#u-000113，proof_no=1，reviewed_by_proof={1:true}，稿 manuscripts/F/f-proof-000012.md），结论 T_强(n)=n−1（(4)），但为退化支：(a) 空洞成立（K_n 中无 k>n−1）。(B) stmt:000027「正则图强三角定向阈值定理」T_强 3|n 支：grade pre_theorem，稿 manuscripts/F/f-proof-000066.md，verifications/000027.jsonl 在盘；给出 T_强(n)=max{k∈K_n:k<2n/3}，n=3 取空值（(1)）。(C) stmt:000024「正则图弱三角定向阈值定理」T_弱：grade pre_theorem，稿 000013，由 stmt:000016（k>n/2 充分）+ stmt:000017（k≤n/2 反例）夹出；n≥4 唯一 t*=max{k∈K_n:k≤n/2}，n=3 与 n≤2 明写空值（(2)(3)）。(D) stmt:000012（k_min(n)：n=3→2；n≡0 mod 6→3；n≡3 mod 6→4）+ stmt:000025（K_min^强(n)=k_min(n) 当 3|n；3∤n 时 S(n)=∅ ⇒ 取空值）：两行 grade 均 pre_theorem，稿 000118/000014。(E) stmt:000026「K_min^弱(n) 分情形」：grade pre_theorem，稿 000015；n=3→2，n≥4 偶数→3，n≥5 奇数→4，n≤2 空值。缺口逐条：(1) 定义域未闭合：stmt:000033（T_强）与 stmt:000035（K_min^强）的定义只写到 n≥3，n∈{1,2} 无显式取空值条款，而 stmt:000024(3)/000026(4) 对弱侧明写 n≤2 空值 —— 强侧两格的 n≤2 分支未闭合；(2) 跨极值关系无落行：T_强(n) 与 K_min^强(n) 的关系（3|n 时 T_强(n)≥K_min^强(n)，数值上等号仅 n∈{6,9}）没有任何在册命题说过 —— 属「四种极值刻画」里唯一缺的交叉格；(3) n≥15 数值覆盖空白：24 条 experiments 中 n 只取 6/9/12（000000–000009、000014–000016），n=15 只有 H2(15,·) 构造族四条（000010–000013），没有任何 n≥15 的常规 (n,k) 对；(4) 五条极值命题的 evidence_kind 历史列仍是 heuristic（grade 现算为 pre_theorem）—— 读数口径不一致，属登记面不是数学缺口。判定：最承重的一条是 (2)（T_强 与 K_min^强 的跨极值关系无命题落行，且它直接决定「强侧两值是否已被完整刻画」这一问的答案），次承重是 (1) 定义域闭合。
```
</details>

### 000001. 对每个整数 n ≥ 6 且 3 | n：是否有 T_强(n) ≥ K_min^强(n)，其中 T_强(n)=max{k ∈ K_n : k < 2n/3}（stmt:000027(2)）、K_min^强(n)=k_min(n)（stmt:000012(b)(c) + stmt:000025(2)），且等号成立当且仅当 n ∈ {6,9}？另判定：24 条 experiments 中是否有任一行覆盖 n ≥ 15 且非 H2(15,·) 构造族的 k-正则无桥图？可判形式：对给定 n 代入两式数值比较（n≡0 mod 6 取 k_min=3，n≡3 mod 6 取 k_min=4），并逐行读 experiments.params 的 n 值。

- **优先级**：high；**状态**：open
- **结论置信度**：**低（low）**
- **代号溯源**：`origin=agent-D-d-gap`；
  相关概念 `-`；相关关系 `-`

**为什么值得研究（引用 C 的证据）**

- C 的证据：来源 `agent-D-d-gap`（无法解析出报告号）

**现有证据（L1/L2 逐字引用 + 代号链）**

- 本问题本轮**未进入研究步骤**（状态 open）；此处证据为报告期补取的溯源结果：trace_mode=external，L1/L2 均为空。

**C 侧按需查询（I1）**

- 本轮**未对 C 发起按需查询**（该问题未进入研究/评估步骤，`evidence.c_queries` 为空）⇒ 本节无 C 侧证据：下面的判断未经 C 的图查询核对。

**缺口与已提交的查询**

- 尚未提交查询请求（证据已足够，或受预算限制；详见审计一节）。

**初步分析**

（本轮未运行到研究步骤：该问题未进入 `researching`，因此没有分析。上一节给出的是报告期补取的溯源证据，不是研究结论。）

**结论与置信度**

**本轮未形成结论**：该问题还没进入研究步骤（无 `research()` 记录），因此不给出置信度 —— 没有可评估的证据时，任何档位都是编出来的。

**后续建议**

- （无）

<details><summary>研究笔记（原始记录）</summary>

```
来源：M 派活（手稿 000003）第 (2)(3) 步。前置读数：research_questions=0→1（已立 000000）、attack_plans=0、statements=34（五条极值命题 grade=pre_theorem）、experiments=24。
```
</details>

## 3. 审计信息（结论可复核性）

- 模型三态：这一趟还没有任何 `research` 记录 ⇒ 没有可判的调用（不是「都用了」，也不是「都没接线」）

- 工具调用错误 / 降级记录：
  - 无

- 本轮 ingest 情况：
  - 报告 `None`（kind=None）：候选 0 个，新建 0 个
  - §3.1 等价类：命中已有问题而**未新建** 0 个；内容键合并 0 个

- I1 C 服务接线：
  - mode=injected：使用调用方注入的 C 服务：AgentC
- I2 本轮矛盾裁决：
  - 本轮没有可裁决的矛盾问题（没有 kind=contradiction 的问题，或都还有在途请求）
  - 全局矛盾检索配额：0/100（用尽后不再追问，一律标 persistent 交人复核）

- poll 复检：
  - 就绪 []；未就绪 []；拉回 researching []

- 每条判据的中间值（命中数 / 度数 / 校验分布）见各问题的「触发判据」一节；
  完整数值由 `AgentD.last_assessment` 保留在内存中，可另行落盘。

## 携带的证明手稿

D 交研究手稿给 B 入库时把证明手稿一并带过来（「是通过D传吗」）：
下表每一行是 `命题号 → 手稿路径 → 那份文件字节的 sha256 → 第几份证明`，
B 读稿登记依赖面。第四列留空 ⇒ 第 1 份（老行没有这一列，读数相同）。
E 的穷举证明手稿用 `exp:<实验号>` 做键：那条链里命题可能还没进台账；
F 的稿还没拿到命题号（登记条目先落、号由 B 在 V 签之后发）⇒ 用 `mss:<族>-<号>`（四族各有号段，同号跨族是常态 ⇒ 单号做键会把两族的稿折成一行）。

| 命题号（stmt:NNNNNN / exp:NNNNNN / mss:<族>-<号>） | 手稿路径 | sha256 | 证明号（#pN，可空） |
|---|---|---|---|
| stmt:000019 | manuscripts/F/f-proof-000010.md | 05629359a7fd7d22568c1f1446fe0e23bed910cdabef480fecea54830985c180 |  |
| stmt:000023 | manuscripts/F/f-proof-000012.md | 776f93581b0f81a368b79a5a462e0b32d9ef2b87c98767d62b01074d62f3c271 |  |
| stmt:000024 | manuscripts/F/f-proof-000013.md | 3286e1f97cd0339aa49ae2062025d9c49f1dc05b5f30edade5eb8404e555ea98 |  |
| stmt:000025 | manuscripts/F/f-proof-000014.md | f17d557c0dc6cd0dff37ff539153941957dc9e4a6aaefef44ef005a686c34ae8 |  |
| stmt:000026 | manuscripts/F/f-proof-000015.md | 146c2a446462d9f3b114de4547a34efeb3d080cd2f0300b9b8e4b870f92d4655 |  |
| stmt:000062 | manuscripts/F/f-proof-000017.md | 1a366a3929ea0092e8d63847aed07982f3d5c0e7d8fc908cb51e812461c7b4f9 |  |
| mss:f-proof-000000 | manuscripts/F/f-proof-000000.md | 98a65123bf3ceb493e166b93aa2c80822f57e72d79a9a0ddb422b06f3e3c5416 |  |
| mss:f-proof-000001 | manuscripts/F/f-proof-000001.md | 8b98be9747a40bd87b9c6f3cb5d76f7f4239a0c708035b24aab5875c98c80884 |  |
| mss:f-proof-000002 | manuscripts/F/f-proof-000002.md | 84b1b0af79b63c022c2b523f4e0854962e2e5001aebdd77ca1e4210a91b4f0ce |  |
| mss:f-proof-000003 | manuscripts/F/f-proof-000003.md | beef84c5505a71ab4f81ed6137678669332d9067056b3be22fc0fa08ef8c629b |  |
| mss:f-proof-000004 | manuscripts/F/f-proof-000004.md | a2a2f8ca84b49058238997318fbea23227206981581cdbca56bc03033418d748 |  |
| mss:f-proof-000005 | manuscripts/F/f-proof-000005.md | f58ee97e8510b7600ef9f948441e40899e0e159ddc20cc40ea5c3fd1e162814d |  |
| mss:f-proof-000006 | manuscripts/F/f-proof-000006.md | d3fbe28ff4e367c8c48831cf7595d0ff82b5c9fdeb8bd45573c4f51a967f4769 |  |
| mss:f-proof-000007 | manuscripts/F/f-proof-000007.md | 7f714816f92f69175348d26aa045df4002f2d95857118c3ea572edb13b25a74a |  |
| mss:f-proof-000008 | manuscripts/F/f-proof-000008.md | 55bbbf0f0337b024e402d7e40ff60e3f7ced8edde9061b0add62fe918beee14c |  |
| mss:f-proof-000009 | manuscripts/F/f-proof-000009.md | 9566acb4cc971f82ae36c7a513e2793e8a9eeabf14433e388da318b647142769 |  |
| mss:f-proof-000011 | manuscripts/F/f-proof-000011.md | e90d65904e24eab86e08b8fdb6df8b2fb0e5cbe9f36e885855577275bdb72b9f |  |
| mss:f-proof-000016 | manuscripts/F/f-proof-000016.md | 1426a22e861a4514b50dfd56c735364ee47e0fb29c5673ea4969cc4bbeb24fa5 |  |
| mss:f-proof-000018 | manuscripts/F/f-proof-000018.md | 9a6afb23016583c919fb931512eeda9ad443154655b8f90fd43fe8957d6ca620 |  |
| exp:000001 | manuscripts/E/e-proof-000001.md | b42997cf1e01afb986013cac1b6111952c3946bf063da194c8d7e8286164145e |  |
| exp:000005 | manuscripts/E/e-proof-000003.md | 96da77c1b3670116efce068e3a8728f20ff84089f15e3fe120e31d916326e858 |  |
| exp:000006 | manuscripts/E/e-proof-000004.md | 27c503a074962394d3f700920ba72d67a16a1792900f67a0c61fb99d03c1c78e |  |
| exp:000014 | manuscripts/E/e-proof-000006.md | f0c83ca1f461fa56f584c799dc18f8178f83e4b18204dcfd1b0f50f6a007ce70 |  |
| exp:000016 | manuscripts/E/e-proof-000008.md | 5e0cf784278ec9613590aa7e28bd9139c3581905a454568186a4cc845c313bf4 |  |
| exp:000019 | manuscripts/E/e-proof-000010.md | 8aea5a67f96f55bc505176509408fc753b3414915bc807954f728996641b1f9d |  |

（F 已提交但这一趟没带上，逐条：mss:f-proof-000011：`manuscripts/F/f-proof-000011.md` 在提交之后字节变了（提交时 c27ffb4ef994… / 现在 e90d65904e24…）⇒ 不按「已提交的那一版」带；mss:f-proof-000018：`manuscripts/F/f-proof-000018.md` 在提交之后字节变了（提交时 ee4b4581900e… / 现在 9a6afb230165…）⇒ 不按「已提交的那一版」带）

## D 交给 B 的登记回执（D→B）

D 的这一笔代码调用（`AgentB.register_statement`）覆盖 25 条携带行，B 收下 20 条。
- 依赖边 17 条（其中命题→命题 17 条）—— 按 `dependencies` 台账现算（`used_by="stmt:<号>#pN"`；命题→命题 = `source_stmt_id` 非空）

| 命题号 / 实验号 | B 的结果 | 依赖边（台账：全部 / 其中命题→命题） | 稿的来源 | 秘书洗过 | 拒因 |
|---|---|---|---|---|---|
| stmt:000019 | 拒收 | 0 / 0 | - | 否 | - |
| stmt:000023 | 收下 | 4 / 4 | param | 是 | - |
| stmt:000024 | 收下 | 1 / 1 | carried_by_D | 是 | - |
| stmt:000025 | 收下 | 7 / 7 | param | 是 | - |
| stmt:000026 | 收下 | 0 / 0 | carried_by_D | 是 | - |
| stmt:000062 | 收下 | 5 / 5 | param | 是 | - |
| exp:None | 收下 | - | carried_by_D | 是 | - |
| exp:None | 收下 | - | carried_by_D | 是 | - |
| exp:None | 收下 | - | carried_by_D | 是 | - |
| exp:None | 收下 | - | carried_by_D | 是 | - |
| exp:None | 收下 | - | carried_by_D | 是 | - |
| exp:None | 拒收 | - | - | 否 | - |
| exp:None | 收下 | - | param | 是 | - |
| exp:None | 收下 | - | carried_by_D | 是 | - |
| exp:None | 收下 | - | carried_by_D | 是 | - |
| exp:None | 收下 | - | param | 是 | - |
| exp:None | 收下 | - | carried_by_D | 是 | - |
| exp:None | 拒收 | - | - | 否 | - |
| exp:None | 收下 | - | param | 是 | - |
| exp:000001 | 收下 | - | param | 否 | - |
| exp:000005 | 收下 | - | param | 否 | - |
| exp:000006 | 拒收 | - | - | 否 | - |
| exp:000014 | 收下 | - | carried_by_D | 否 | - |
| exp:000016 | 收下 | - | carried_by_D | 否 | - |
| exp:000019 | 拒收 | - | - | 否 | - |
## 8. 向上汇报（子→父；只带指针，不带正文）

- **没查成 / 没发**：判不出父是谁：tasks[t-000127].called_by='M'（不是角色父） ⇒ 这条汇报没发（不猜收件人）


